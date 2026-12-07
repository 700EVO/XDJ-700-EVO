"""DSP stage: patch the C6747 program embedded in the XDJ-700 MAIN app.

The DSP program is a byte-identical copy of DDR 0xc0000000.. inside the app image at offset DSP_BLOB (verified against the
emulator's DDR snapshot for 0x5f000 bytes), uploaded by FUN_08c3777c at boot, so every patch here ships inside the UPD and the stock
UPD reverts it. The emulator's C66x JIT validates code bytes per region and runs modified packets interpreted, so patched code is
exercised faithfully there.

The patch list comes from src/port8.py (the 4-slot -> 9-slot port of the engine, see docs/DSP_FINDINGS.md "8-slot port");
EXTRA holds any hand patches on top. Each entry is (ddr_address, expected_bytes, new_bytes); the build refuses to run when the
expected bytes are not found.

usage: dsp_patch.py <in app (8 hot cues build)> <out app> [report file]
"""
import os, sys, struct, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port8
import sh4_midmgr

DSP_BLOB = 0xe770                   # app offset of DDR 0xc0000000
DSP_DDR = 0xc0000000
DSP_LEN = 0x5f000                   # bytes known to match the DDR snapshot (cdj-nxs2/extract/dsp-module-xdj700/profile/ram_2.bin)

EXTRA = [
    # (0xc00349ec, b'\x92\xd5', b'....'),   # example: hand patch on top of the port (none)
]

# SH4 side of the status-block move (port8.NEW_BANK). The MAIN app reads the per-slot blocks in three ways (census with
# CDJ_C6747_HPIRWATCH + caller addresses, static scan of every function that loads the shared base, docs/DSP_FINDINGS.md):
#  1. block literals: field literal + bank-relative index * 0x84 (FUN_08bf3c74/08bf3d0a/08befb76/08beffb0/08c11d52);
#  2. regions that load the shared base 0x11837ba0 only to address block fields (base + 0x1a0..0x1c0 or 0x3b0/0x3d0 + idx * 0x84):
#     their pool word is shifted by the block-0 (bank 1) or block-N (bank 2) displacement;
#  3. FUN_08c11d52 keeps the shared base on its stack for the +300/+304 status words too, so its two state-word reads
#     (`mov #0x70,rN ; shll2 rN` = +0x1c0) are re-encoded as `mov #k,rN ; shll8 rN` = +k * 0x100 (NEW_BANK is chosen so that
#     the bank-1 state words sit at shared + k * 0x100 + idx * 0x84; k = 0x32).
SH4_BANK_LITERALS = [0x11837d00, 0x11837d40, 0x11837d60, 0x11837f10, 0x11837f50]
SH4_BASE_POOLS_BANK1 = [0x08bed75c, 0x08bed9e8, 0x08bedd70, 0x08c1110c, 0x08c1d760]   # FUN_08bebbe6 x3, FUN_08c103ba, FUN_08c1d5f0
SH4_BASE_POOLS_BANK2 = [0x08bee2c0]                                                   # FUN_08bebbe6 (bank-2 state / +96 fields)
SH4_STATE_SITES = [(0x08c12ca8, 2, 0x08c12cb4), (0x08c13a5e, 6, 0x08c13a60)]           # (mov #0x70,rN pc, N, shll2 rN pc)
SH4_APP_BASE = 0x08000000
SH4_DSP_IMAGE = (0x1000, 0x6d770)        # app offsets of the embedded DSP segments (never touched by the SH4 patches)


def sh4_bank_patches(app):
    """[(app offset, old bytes, new bytes, note)] for the SH4 side of the status-block move."""
    out = []
    sb = port8.SHARED_BASE
    for val in SH4_BANK_LITERALS:
        nv = sb + port8.bank_offset(val - sb)
        old, new = struct.pack('<I', val), struct.pack('<I', nv)
        hits = [o for o in range(0, len(app) - 3, 4) if app[o:o + 4] == old and not SH4_DSP_IMAGE[0] <= o < SH4_DSP_IMAGE[1]]
        assert hits, 'SH4 literal %#x not found' % val
        out += [(o, old, new, 'block literal %08x -> %08x' % (val, nv)) for o in hits]
    d1 = port8.bank_offset(port8.ARRAY_OFF) - port8.ARRAY_OFF                                   # bank 1 block 0
    d2 = port8.bank_offset(port8.ARRAY_OFF + port8.N_OLD * port8.BLOCK) - (port8.ARRAY_OFF + port8.N_OLD * port8.BLOCK)   # bank 2
    for pools, d in ((SH4_BASE_POOLS_BANK1, d1), (SH4_BASE_POOLS_BANK2, d2)):
        for a in pools:
            o = a - SH4_APP_BASE
            assert app[o:o + 4] == struct.pack('<I', sb), 'pool %#x is not the shared base' % a
            out.append((o, struct.pack('<I', sb), struct.pack('<I', sb + d), 'base pool %08x: %08x -> %08x' % (a, sb, sb + d)))
    state_off = port8.bank_offset(port8.ARRAY_OFF + 128)
    k = state_off >> 8
    assert state_off & 0xff == 0 and 0 < k < 0x80, \
        'NEW_BANK must put the bank-1 state words at shared + k * 0x100 (mov #k ; shll8): %#x' % state_off
    for mov_pc, n, shl_pc in SH4_STATE_SITES:
        for pc, old, new in ((mov_pc, 0xe070 | n << 8, 0xe000 | n << 8 | k), (shl_pc, 0x4008 | n << 8, 0x4018 | n << 8)):
            o = pc - SH4_APP_BASE
            assert app[o:o + 2] == struct.pack('<H', old), 'SH4 %#x: %s' % (pc, app[o:o + 2].hex())
            out.append((o, struct.pack('<H', old), struct.pack('<H', new), 'state read %08x: %04x -> %04x' % (pc, old, new)))
    return out


def dsp_off(addr):
    assert DSP_DDR <= addr < DSP_DDR + DSP_LEN, hex(addr)
    return DSP_BLOB + (addr - DSP_DDR)


def main():
    app = bytearray(open(sys.argv[1], 'rb').read())
    patches, report = port8.build_patches(bytes(app))
    if len(sys.argv) > 3:
        open(sys.argv[3], 'w').write('\n'.join(report) + '\n')
    for o, old, new, addr in patches:
        assert app[o:o + 4] == old, f"unexpected bytes at DSP {addr:#x}: {app[o:o + 4].hex()}"
        app[o:o + 4] = new
    for addr, old, new in EXTRA:
        o = dsp_off(addr)
        assert app[o:o + len(old)] == old, f"unexpected bytes at DSP {addr:#x}: {app[o:o + len(old)].hex()}"
        assert len(new) == len(old)
        app[o:o + len(new)] = new
    parts = os.environ.get('PORT8_PARTS', 'banks')
    sh4 = sh4_bank_patches(bytes(app)) if 'banks' in parts else []
    sh4 += sh4_midmgr.patches(bytes(app), parts)
    for o, old, new, note in sh4:
        assert app[o:o + len(old)] == old
        app[o:o + len(new)] = new
    if len(sys.argv) > 3:
        with open(sys.argv[3], 'a') as f:
            f.write(''.join('SH4     %08x  %s\n' % (SH4_APP_BASE + o, note) for o, old, new, note in sh4))
    open(sys.argv[2], 'wb').write(app)
    print(f"dsp_patch: {len(patches)} port words + {len(EXTRA)} extra, {len(sh4)} SH4 words, "
          f"sha256 {hashlib.sha256(app).hexdigest()}")


if __name__ == '__main__':
    main()
