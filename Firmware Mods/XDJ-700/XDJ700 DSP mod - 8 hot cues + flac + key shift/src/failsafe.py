#!/usr/bin/env python3
"""failsafe.py: a DSP that does not start does not brick the player.

usage: failsafe.py <original.UPD> <in.bin> <out.bin> [cave]

Stock startup (0x08000800): the DSP upload (literal 0x080009f0 -> uploader 0x08c3777c, or a stage's wrapper of it)
returns 0 once the DSP acknowledges, 1 after three timed-out attempts; on 1 the startup spins in an endless LED loop
before the OS, the screen, the front panel and the update mode (IN + RELOOP/EXIT) exist.  The bootloader checks no
keys: it starts its emergency updater (flash 0x10000, red "MAIN CPU ERROR / Connect USB storage device" screen,
reinstalls an XDJ700.UPD from USB) only when the main image's checksum is wrong.

This stage points the literal at `fs_wrap`: it calls the previous target; on 1 it checks the emergency updater image
in flash (u32 length, LZSS stream, u16 byte sum: the bootloader's format) and, if sound, enters it the way the
bootloader does when a checksum fails:
  * through the uncached alias: SR as the bootloader leaves it (MD, BL; RB and IMASK 0), MMU off, both caches
    invalidated and off (CCR 0x808), DMAC0's DMAOR error flags cleared (the unpacker copies by DMA and waits for it);
  * the copy area 0x0F0FD000 gets length 0 and stored sum 0xFFFF, so the unpacker's sum check fails;
  * the bootloader's unpacker (flash 0x900..0xC40, taken from the original UPD and asserted) is copied to 0x0FFFD000,
    SP 0xB0000000, r4 = r5 = 0, jump to its entry 0x0FFFD1AA - from there it is Pioneer's own code: it copies the
    emergency image (flash 0x10000, 0x30000 bytes) to 0x0F0FD000, unpacks it to 0x08000000 and starts it.
If the emergency image does not check out, the wrapper returns 1 and the stock loop runs (no worse than without it).

cave: where the code goes (it must be zero in <in.bin>); default for the mk2core compact layout = after the second
beat-grid buffer (<in.bin>.syms.json).  FAILSAFE_TEST=1 builds a test image whose wrapper ignores the upload result
and always takes the emergency path (emulator test only, never for a player).
Writes <out.bin> and <out.bin>.syms.json (input symbols + failsafe, failsafe_end, failsafe_orig)."""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'mk2core'))
from sh4asm import Asm

class _Pin:
    """expected stock bytes kept as length + SHA-256 only: equal to exactly those bytes"""
    def __init__(self, n, h): self.n, self.h = n, h
    def __len__(self): return self.n
    def __eq__(self, o):
        import hashlib as _h
        return isinstance(o, (bytes, bytearray, memoryview)) and len(o) == self.n and _h.sha256(bytes(o)).hexdigest() == self.h
    __hash__ = None



B = 0x08000000
UPLOAD_CALL_LIT = 0x080009f0
UPLOADER = 0x08c3777c
# the startup around the call: mov.l @(0x80009f0),r6 ... jsr @r6 ... cmp/eq #1,r0 ; bf/s 0x800092c ; (the LED loop)
STARTUP_AT, STARTUP = 0x080008da, _Pin(30, '402e29f942080ce2493760875b6ffca7449c2fb09180b21df728673d70c83ae8')
LOOP_AT, LOOP = 0x080008f8, _Pin(6, 'b4c0c1d78f039ee5783d9a5381518f1b7321bc9d8fb0852a89e9a6c8a2374323')            # mov #125,r13 ; shll2 r13 ; mov r13,r6
EMER, EMER_WIN = 0xa0010000, 0x30000          # emergency image in flash; the unpacker always copies 0x30000 bytes
UNP_SRC, UNP_LEN = 0x900, 0x340               # the unpacker's code + pools in flash (rest of its 0x1000: LZ window)
# bootloader words the handoff mirrors (flash offsets): copy src / dst / unpacker entry pointer / image copy area
BOOT_WORDS = {0x7d0: 0xa0000900, 0x7cc: 0xafffd000, 0x7d4: 0xa00007d8, 0x7d8: 0x0fffd1aa, 0x7c4: 0xaf0fd000}
UNP_WORDS = {0x308: 0xfe008060, 0x318: 0xaf0fd000, 0x334: 0xa8000800, 0x338: 0xa8000800}   # in the unpacker copy


def upd_low(upd):
    """the MAIN section's flash bytes below 0x40000 (bootloader + emergency updater), erased = 0xff"""
    d = open(upd, 'rb').read()
    pos, sizes = 0, []
    while True:
        nl = d.index(b'\r\n', pos)
        tok = d[pos:nl]
        if not tok.isdigit():
            break
        sizes.append(int(tok))
        pos = nl + 2
    sec = d[pos:pos + sizes[0]]
    fl = bytearray(b'\xff' * 0x40000)
    for ln in sec[32:-2].split(b'\r\n'):
        if ln[:2] != b'S2':
            continue
        raw = bytes.fromhex(ln[2:].decode())
        a = int.from_bytes(raw[1:4], 'big')
        if a < 0x40000:
            fl[a:a + len(raw) - 5] = raw[4:-1]
    return bytes(fl)


def source(orig, test):
    return f"""
fs_wrap:
    sts.l   pr,@-r15
    mov.l   L_orig,r0
    jsr     @r0
    nop
    {'mov #1,r0' if test else 'nop'}
    cmp/eq  #1,r0               ; 1 = the DSP never acknowledged (stock: endless LED loop)
    bt      fs_fail
    lds.l   @r15+,pr
    rts
    nop
fs_fail:
    mov.l   L_emer,r4           ; the emergency updater image in flash
    mov.l   @r4,r5              ; its compressed length
    mov.l   L_emax,r1
    cmp/hs  r1,r5
    bt      fs_keep
    tst     r5,r5
    bt      fs_keep
    add     #4,r5               ; byte sum over the length word and the stream
    mov     #0,r7
fs_sum:
    mov.b   @r4+,r1
    extu.b  r1,r1
    dt      r5
    bf/s    fs_sum
    add     r1,r7
    mov.b   @r4+,r1             ; the stored sum, u16 little-endian right after the stream
    extu.b  r1,r1
    mov.b   @r4,r2
    extu.b  r2,r2
    shll8   r2
    or      r2,r1
    extu.w  r7,r7
    cmp/eq  r1,r7
    bf      fs_keep
    mov.l   L_go,r0             ; on through the uncached alias
    jmp     @r0
    nop
fs_keep:
    mov     #1,r0
    lds.l   @r15+,pr
    rts
    nop
fs_go:
    .word   0x0002              ; stc sr,r0
    mov.l   L_srand,r1
    and     r1,r0
    mov.l   L_srbl,r1
    or      r1,r0
    .word   0x400e              ; ldc r0,sr: MD, BL; RB and IMASK 0 (as the bootloader leaves it)
    mov.l   L_mmucr,r1
    mov     #0,r0
    mov.l   r0,@r1              ; MMU off (reset value)
    mov.l   L_ccr,r1
    mov.l   L_ccrv,r0
    mov.l   r0,@r1              ; invalidate both caches, caches off (as the bootloader runs)
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    mov.l   L_dmaor,r1
    mov.w   @r1,r0              ; read the error flags so the write below clears them
    mov     #0,r0
    mov.w   r0,@r1
    mov.l   @(44,r1),r0         ; the unpacker's channel: CHCR read, then 0 (clears TE / DE)
    mov     #0,r0
    mov.l   r0,@(44,r1)
    mov.l   L_copy,r1           ; image copy area: length 0, stored sum 0xffff -> the sum check fails
    mov     #0,r0
    mov.l   r0,@r1
    mov     #-1,r0
    mov.l   r0,@(4,r1)
    mov.l   L_unp,r2            ; the bootloader's unpacker -> 0x0fffd000
    mov.l   L_dst,r3
    mov.w   L_n,r4
fs_cp:
    mov.l   @r2+,r1
    mov.l   r1,@r3
    dt      r4
    bf/s    fs_cp
    add     #4,r3
    mov.l   L_sp,r15
    mov     #0,r4
    mov     #0,r5
    mov.l   L_ent,r0
    jmp     @r0
    nop
    .align  4
L_orig:
    .long {orig:#x}
L_emer:
    .long {EMER:#x}
L_emax:
    .long {EMER_WIN - 6:#x}
L_go:
    .long fs_go + 0xa0000000
L_srand:
    .long 0xdfffff0f
L_srbl:
    .long 0x10000000
L_mmucr:
    .long 0xff000010
L_ccr:
    .long 0xff00001c
L_ccrv:
    .long 0x00000808
L_dmaor:
    .long 0xfe008060
L_copy:
    .long 0xaf0fd000
L_unp:
    .long fs_unp + 0xa0000000
L_dst:
    .long 0xafffd000
L_sp:
    .long 0xb0000000
L_ent:
    .long 0x0fffd1aa
L_n:
    .word {UNP_LEN // 4:#x}
    .align  4
fs_unp:
"""


def build(upd, app, cave, test=False):
    fl = upd_low(upd)
    u = lambda o: struct.unpack('<I', fl[o:o + 4])[0]
    for o, v in BOOT_WORDS.items():
        assert u(o) == v, 'bootloader word %#x is %#x, expected %#x' % (o, u(o), v)
    unp = fl[UNP_SRC:UNP_SRC + UNP_LEN]
    for o, v in UNP_WORDS.items():
        assert struct.unpack('<I', unp[o:o + 4])[0] == v, 'unpacker word +%#x' % o
    assert set(fl[UNP_SRC + UNP_LEN:UNP_SRC + 0x1000]) == {0xff}, 'the unpacker copy holds more than its code'
    n = u(0x10000)
    assert 0 < n <= EMER_WIN - 6 and sum(fl[0x10000:0x10004 + n]) & 0xffff == fl[0x10004 + n] | fl[0x10005 + n] << 8
    out = bytearray(app)
    assert out[STARTUP_AT - B:STARTUP_AT - B + len(STARTUP)] == STARTUP, 'startup call site differs from stock'
    assert out[LOOP_AT - B:LOOP_AT - B + len(LOOP)] == LOOP, 'startup LED loop differs from stock'
    orig = struct.unpack('<I', out[UPLOAD_CALL_LIT - B:UPLOAD_CALL_LIT - B + 4])[0]
    asm = Asm(cave)
    asm.src(source(orig, test))
    code = asm.assemble() + unp
    lab = asm.labels
    assert lab['fs_unp'] == cave + len(code) - UNP_LEN
    end = cave + len(code)
    assert not any(out[cave - B:end - B]), 'cave %#x..%#x is not free' % (cave, end)
    out[cave - B:end - B] = code
    out[UPLOAD_CALL_LIT - B:UPLOAD_CALL_LIT - B + 4] = struct.pack('<I', lab['fs_wrap'])
    return out, {'failsafe': lab['fs_wrap'], 'failsafe_end': end, 'failsafe_orig': orig, 'failsafe_go': lab['fs_go'],
                 'failsafe_test': bool(test)}


def default_cave(syms):
    if syms.get('failsafe_cave'):                         # a stage reserved one (flacdsp/flac_sh4.py)
        return syms['failsafe_cave']
    if syms.get('layout') == 'compact' and syms.get('grid_buf') and syms['grid_buf'][1] == 'pool':
        return (syms['code_used'] + 0xff) & ~0xff         # (MK2CORE_GRID_POOL: grid buffer 1 is in an OS pool)
    if syms.get('layout') == 'compact' and syms.get('grid_buf'):
        grid_sz = 0x1c + 4096 * 20 + 16                    # transplant.py GRID_SZ
        return (syms['grid_buf'][1] + grid_sz + 0xff) & ~0xff
    raise SystemExit('no default cave for this input: pass one')


def main():
    upd, src, dst = sys.argv[1:4]
    app = open(src, 'rb').read()
    sp = src + '.syms.json'
    syms = json.load(open(sp)) if os.path.exists(sp) else {}
    cave = int(sys.argv[4], 16) if len(sys.argv) > 4 else default_cave(syms)
    test = os.environ.get('FAILSAFE_TEST') == '1'
    out, s = build(upd, app, cave, test)
    open(dst, 'wb').write(out)
    syms.update(s)
    json.dump(syms, open(dst + '.syms.json', 'w'), indent=1)
    print('failsafe %#x..%#x (upload literal %#x: %#x -> %#x)%s' % (
        s['failsafe'], s['failsafe_end'], UPLOAD_CALL_LIT, s['failsafe_orig'], s['failsafe'],
        '  TEST: always takes the emergency path' if test else ''))


if __name__ == '__main__':
    main()
