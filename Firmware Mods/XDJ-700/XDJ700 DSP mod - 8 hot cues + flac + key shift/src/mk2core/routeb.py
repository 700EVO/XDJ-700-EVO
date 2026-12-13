#!/usr/bin/env python3
"""routeb.py: route B - the MK2 DJcont engine (transplant.py) on the 700's OWN DSP program enlarged to 9 cue slots
(port8, ../port8.py) instead of the MK2's DSP program.

usage: routeb.py <transplant output.bin> <port8 app.bin> <out.bin>

Why: the MK2 DSP program's start-up code sets the DSP's SDRAM up for the MK2 board (32-bit bus, refresh 882, its pin
mux); the 700 has one 16-bit SDRAM (ESMT M12L2561616A, IC302), so the MK2 program does not start on the player (README).  The 700's own
program keeps the 700's start-up code; port8 only enlarges its slot tables.

What changes against the transplant output:
1. DSP program: the appended MK2 program -> the port8 build's DSP area (0x08001000..0x0806dc30: L2 header + blob, DDR
   header + blob); the uploader's pool words, the two size literals and the version getter go back to the 700 layout;
   dsp_up's clear range follows the new length; the image ends after it.  dsp_up also clears
   DUMMY (below) through the host port once the DSP has acknowledged its start (L_dza / L_dzn).
2. Shared-memory layout (docs/ROUTE_B.md): the SH4 reaches the DSP only through the host-port address register
   0xb8040000, written by the MK2 HPI accessor module (0x0931a840..0x0931e1a0) and two DMA transfer routines.
   * fixed-field accessors: every DSP literal moves by the delta of the region its accesses fall in (xmap below), so
     offsets added in code still land on the 700 field; the one dormant word the 700 places elsewhere follows the 700.
   * word read / word write (0x0931a840 / 0x0931a8a4, address in r4, called through 110 pool words): the pool words
     point at xl_rd / xl_wr, which translate r4 and jump on.
   * DMA transfers 0x0934db8c / 0x0934e318 (address in r6, reached by bsr): their first 12 bytes (six pushes) become a
     jump to xl_dma1 / xl_dma2 (translate r6, the pushes, jump back).
   * the two block transfers 0x0931a906 / 0x0931a9c0 have no callers (asserted).
Writes <out.bin>, <out.bin>.syms.json (+ routeb), <out.bin>.report.txt."""
import json, os, struct, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fw import FW, B, COPY
from sh4asm import Asm
from sh4emu import CPU, EmuError

MK2_BASE, P7_BASE = 0x11837620, 0x11837ba0
NEW_BANK = 0x1183ad20                       # port8.py: 18 blocks x 0x84, bank 2 from block 9 (same as the MK2's)
DUMMY = 0x1183aa00                          # 0x70 bytes in the shared region port8 leaves unused (above port8.PCM16_END)
DUMMY_LEN = 0x70                            # cleared by dsp_up once the DSP has started
ARRAY_MK2 = MK2_BASE + 0x168
# MK2 shared-block offset ranges -> constant address delta (end exclusive); unmapped MK2-only words go to DUMMY
XMAP = [(0x0fc, 0x580),                                 # header, same offsets
        (0x110, DUMMY + 0x00 - (MK2_BASE + 0x0fc)),     # MK2-only
        (0x124, 0x56c),                                 # set-cue command + 4 parameters (700 +0xfc..)
        (0x130, DUMMY + 0x14 - (MK2_BASE + 0x124)),     # MK2-only
        (0x148, 0x560),                                 # second channel (700 +0x110..)
        (0x150, DUMMY + 0x20 - (MK2_BASE + 0x148)),     # MK2-only
        (0x168, 0x558),                                 # status words (700 +0x128..)
        (0xab0, NEW_BANK - ARRAY_MK2),                  # per-slot blocks -> port8's array
        (0x8994, 0x30),                                 # tail: parameters, doorbell, input buffers (700 +0x560..)
        (0x89c4, DUMMY + 0x28 - (MK2_BASE + 0x8994)),   # MK2-only (its tail is 0x30 longer)
        (0x89e0, 0),                                    # top words 0x1183ffe4.. (same address)
        (0xffffffff, 0)]
MK2_ONLY = (0x110, 0x130, 0x150, 0x89c4)      # the XMAP regions (by their end) that go to DUMMY
OVERRIDE = {0x118386a0: 0x11838c20}         # 0x0931e17c's dormant mode word: where the 700 twin puts it
# The input end: after the last chunk (doorbell 2) the MK2's feeder (0x0932295a) reads +0xb14 through the word reader
# until its DSP sets it to 1, re-sending its input command meanwhile; then it sends the final 0x03000100.  The 700 DSP
# has no such word: its own flag is the input state's "ended" (B14 + 728, set when it takes a chunk marked 2 or 3).
# Without this the feeder spins at the input end (a track's last ~30 s) and starves the UI task.
INPUT_END = (MK2_BASE + 0xb14, 0x11806900 + 728)    # word reader only (xl_rd)
# MK2-only descriptor words: the data store goes (the address-register write before it is then harmless).  MP3 and
# AAC requests (reqs 3 / 4): +0x4 (stream +0x1bc) and +0x14 (stream +0x1c0) - the 700 writes neither and its DSP
# hangs on the MK2's +0x4; the compressed-input descriptor (0x0931cbb2): +0xb10 (700 +0x5c0), never written by the 700
NOPS = [(0x0931c032, 0x24c2), (0x0931c05a, 0x24b2), (0x0931c1f0, None), (0x0931c218, None), (0x0931ccc0, None)]
# The servicer's active memory loop block (FUN_09312f76, request flag 4) copies the MK2's 100-byte loop entry to its frame
# and sends entry words +0x2c / +0x34 / +0x3c / +0x44 / +0x4c / +0x50 to the DSP.  The 700's entry is 0x38 bytes (its
# load handler 0x08d8dc90 copies 0x38; MK2 +0x00..+0x24 = 700 +0x00..+0x24, MK2 +0x54 = 700 +0x28) and its own servicer
# sends none of them: in the copy they are 700 words of another meaning or, from +0x38, the next 700 structure
# (0x0ba2bcf8, a 400-entry table).  The MK2 holds 0 there for a rekordbox memory loop: the reads load 0 instead.
# {MK2 insn: (old, new)}: mov.l @(0x2c,r15),r9 / @r1,r10 (r1 = r15+0x3c) / @(0x34,r15),r9 / @(r0,r15),r8 (r0 = 0x4c) /
# @r10,r11 (r10 = r15+0x44) / @(r0,r15),r1 (r0 = 0x50) -> mov #0
REQ_ZERO = {0x093134c6: (0x59fb, 0xe900), 0x093134ca: (0x6a12, 0xea00), 0x093134e4: (0x59fd, 0xe900),
            0x093134f2: (0x08fe, 0xe800), 0x093134f8: (0x6ba2, 0xeb00), 0x0931350a: (0x01fe, 0xe100)}
# accessors that share their base literal with others in another region: the offset immediate moves instead
# {accessor: (literal delta it gets, [(insn address, old halfword, new halfword)])}
IMM = {0x0931b28c: (0x580, [(0x0931b2aa, 0xe545, 0xe540)])}   # set-cue parameters: base + 0x114 -> base + 0x100
# Address-only helpers of the accessor module: they return a DSP address and
# never write the address register, so accessors() does not list them and their literal would stay the MK2's.  0x0931e168 =
# the USB-audio BRDY path's buffer address (FUN_08ddf360's pool word 0x08ddf460 -> api_08bf5d44 -> its copy), MK2
# 0x11837670 + n * 0x830: without the move up to a packet of PC audio goes over the host port 0x580 bytes below the 700's buffer (n = 0
# below the shared block, n = 1 inside it at +0x300..).  xmap gives the 700 twin 0x08bf5d44's 0x11837bf0 + n * 0x830.
# {helper: (its 700 twin, the helper's literal word, its one reader)}
ADDR_FNS = {0x0931e168: (0x08bf5d44, 0x0931e1e4, 0x0931e16c)}

GEN = {0x0931a840: 'xl_rd', 0x0931a8a4: 'xl_wr'}
DEAD = (0x0931a906, 0x0931a9c0)
DMA = {0x0934db8c: 'xl_dma1', 0x0934e318: 'xl_dma2'}
ACC_RANGE = (0x0931a6b0, 0x0931e300)
LOCKS = (0x0931a6bc, 0x0931a77e)
HPIA = 0x18040000                            # phys of 0xb8040000
# the DSP program (as transplant.py)
DSP700 = (0x08001000, 0x0806dc30)
UPL_POOL = {0x08c378f8: 0x08001000, 0x08c37904: 0x08001010, 0x08c3790c: 0x0800e760, 0x08c37918: 0x0800e770}
SIZE_LITS = {0x08d78ac4: 0xd750, 0x08d78ac8: 0x5f4c0}
DSP_VER_LIT = 0x08c37604
CODE_AT = 0x0806c000                         # route B code: end of the free dead-DSP area (failsafe uses 0x08064200..)
CODE_AT_FLAC = 0x0806d800                    # the flac variant (input syms carry 'flac', MK2CORE_FLAC=1):
                                             # the MK2 FLAC / ALAC code fills the area up to 0x0806ac88, so route B's
                                             # 0x120 B go to the area's end and failsafe + cpudec (0x2300 B) fit before


def _check_dummy():
    sys.path.insert(0, os.path.join(HERE, '..'))
    import port8
    for name, (old, osz, new, nsz, mk2) in port8.layout().items():
        assert DUMMY + DUMMY_LEN <= new or new + nsz <= DUMMY, 'DUMMY overlaps port8 table %s' % name
    assert DUMMY + DUMMY_LEN <= NEW_BANK or NEW_BANK + 18 * 0x84 <= DUMMY
    assert NEW_BANK == port8.NEW_BANK, 'routeb NEW_BANK %#x != port8 %#x' % (NEW_BANK, port8.NEW_BANK)
    assert port8.PCM16_END <= DUMMY and (DUMMY + DUMMY_LEN <= 0x1183aca8 or 0x1183acb0 <= DUMMY) and \
        DUMMY + DUMMY_LEN <= 0x1183bde0
    # every MK2-only region of the map lands inside DUMMY..+DUMMY_LEN (the range dsp_up clears).  (The tail region's
    # input buffer spans DUMMY too: only chunks over PCM16_END reach it, and 24-bit PCM never goes to the DSP here.)
    prev, only = 0, []
    for end, d in XMAP[:-1]:
        lo, hi = (MK2_BASE + prev + d) & 0xffffffff, (MK2_BASE + end + d) & 0xffffffff
        if end in MK2_ONLY:
            assert DUMMY <= lo and hi <= DUMMY + DUMMY_LEN, 'MK2-only words %#x..%#x outside DUMMY' % (lo, hi)
            only.append(end)
        prev = end
    assert sorted(only) == sorted(MK2_ONLY)


def xmap(a):
    if a in OVERRIDE:
        return OVERRIDE[a]
    rel = (a - MK2_BASE) & 0xffffffff
    for end, d in XMAP:
        if rel < end:
            return (a + d) & 0xffffffff
    return a


def delta_of(a):
    return (xmap(a) - a) & 0xffffffff


def accessors(fm):
    """entries of the functions in the accessor module that write the address register"""
    h = fm.u16
    ents = set()
    for a in range(ACC_RANGE[0], ACC_RANGE[1], 2):
        w = h(a)
        if (w & 0xf0ff) == 0xe0b8:
            n = (w >> 8) & 15
            nxt = [h(b) for b in range(a + 2, a + 30, 2)]
            if (0x4028 | n << 8) in nxt and (0x7004 | n << 8) in nxt:
                e = fm.owner(a)
                if e is None:
                    b = a
                    while b > a - 0x200 and h(b - 4) != 0x000b:
                        b -= 2
                    e = b
                ents.add(e)
    return sorted(ents)


def probe(img, base, e, stub_fns, args=(0, 0, 2, 0), effective=False):
    """run accessor e on the interpreter, every call outside the module stubbed (stack arguments 0x50, 0x51, ..);
    -> the address-register values, or with effective=True the data accesses [('w', address, value) / ('r', address)]
    (HPID 0xb80c0000 at the current address, HPID+ 0xb8080000 then +4)"""
    cpu = CPU(bytearray(img), base)
    for f in stub_fns:
        cpu.stubs[f & 0x1fffffff] = lambda c: c.r.__setitem__(0, 0)
    cpu.r[4:8] = list(args)
    cpu.r[15] = 0x0fff0000
    for i in range(10):
        cpu.poke32(0x0fff0000 + 4 * i, 0x50 + i)
    acc, cur = [], [None]
    w0, r0 = cpu.write, cpu.read
    def w(a, n, v):
        p = a & 0x1fffffff
        if p == HPIA:
            cur[0] = v
        elif p in (0x180c0000, 0x18080000):
            acc.append(('w', cur[0], v))
            if p == 0x18080000 and cur[0] is not None:
                cur[0] += 4
        w0(a, n, v)
    def r(a, n):
        p = a & 0x1fffffff
        if p in (0x180c0000, 0x18080000):
            acc.append(('r', cur[0]))
            if p == 0x18080000 and cur[0] is not None:
                cur[0] += 4
        return r0(a, n)
    cpu.write, cpu.read = w, r
    try:
        cpu.call(e, (), max_steps=20000)
    except EmuError:
        pass
    if effective:
        return acc
    return [v for a, n, v in cpu.writes if a == HPIA]


def xlate_src(reg, p):
    """inline: translate the MK2 shared-memory address in `reg` (r0..r3 scratch)"""
    return ['mov.l L_xbase,r0', 'mov %s,r1' % reg, 'sub r0,r1', 'mov.l L_xtab,r2',
            '%s_loop:' % p, 'mov.l @r2+,r3', 'cmp/hs r3,r1', 'bt/s %s_next' % p, 'mov.l @r2+,r3',
            'bra %s_done' % p, 'add r3,%s' % reg, '%s_next:' % p, 'bra %s_loop' % p, 'nop', '%s_done:' % p]


def main():
    src, port8_app, dst = sys.argv[1:4]
    _check_dummy()
    out = bytearray(open(src, 'rb').read())
    S = json.load(open(src + '.syms.json'))
    p8 = open(port8_app, 'rb').read()
    spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in S['spans'].items()}

    def C(a):
        for (lo, hi), nlo in spans.items():
            if lo <= a < hi:
                return nlo + (a - lo)
        return None
    u32 = lambda a: struct.unpack_from('<I', out, a - B)[0]
    def p32(a, v):
        struct.pack_into('<I', out, a - B, v & 0xffffffff)
    rep = []
    R = rep.append
    fm = FW('mk2')

    # ------------------------------------------------------------------ 1. the DSP program
    dsp_base, old_end = S['dsp_base'], S['end']
    prog = p8[DSP700[0] - B:DSP700[1] - B]
    assert prog[:16] == bytes.fromhex('0000401000000000a01d8011a01df0ff'), 'port8 L2 header'
    out[dsp_base - B:old_end - B] = bytes(old_end - dsp_base)
    out[dsp_base - B:dsp_base - B + len(prog)] = prog
    new_end = (dsp_base + len(prog) + 15) & ~15
    del out[new_end - B:]
    for a, o in UPL_POOL.items():
        p32(a, 0xa0000000 | (dsp_base + o - DSP700[0]))
    for a, v in SIZE_LITS.items():
        p32(a, v)
    p32(DSP_VER_LIT, 0xa0000000 | dsp_base)
    if 'L_dhi' in S['labels']:
        p32(S['labels']['L_dhi'], 0xa0000000 | ((dsp_base + len(prog) + 3) & ~3))
    # the MK2-only shared words (DUMMY) are written by nothing but the MK2 engine's own word
    # writes: zero in QEMU, the DSP RAM's leftovers on the player.  dsp_up clears them through the host port right after
    # a good upload (the DSP has acknowledged its start), before the OS and any engine task run.
    LB = S['labels']
    assert 'L_dzn' in LB and 'L_dza' in LB, 'transplant output without dsp_up\'s DSP-word clear (L_dzn / L_dza)'
    assert u32(LB['L_dzn']) == 0 and u32(LB['L_dza']) == 0, 'dsp_up\'s DSP-word clear already set'
    p32(LB['L_dza'], DUMMY)
    p32(LB['L_dzn'], DUMMY_LEN // 4)
    R('dsp_up: after a good upload, DUMMY %#x..%#x (%d words) cleared through the host port' % (
        DUMMY, DUMMY + DUMMY_LEN, DUMMY_LEN // 4))
    R('DSP program: port8 700 program (%#x bytes) at %#x, image ends %#x (was %#x)' % (len(prog), dsp_base, new_end, old_end))

    # ------------------------------------------------------------------ 2a. fixed-field accessors: literals
    ents = accessors(fm)
    for d in DEAD:
        assert d in ents
        refs = [a for a in range(B, B + len(fm.d) - 3, 4) if fm.u32(a) & 0x1fffffff == d]
        assert not refs, 'block transfer %#x is referenced' % d
    stub_fns = [f for f in fm.fn if not (ACC_RANGE[0] <= f < ACC_RANGE[1])] + list(LOCKS)
    field = [e for e in ents if e not in GEN and e not in DEAD and e not in DMA]
    pool_delta = collections.defaultdict(set)
    orig_targets = {}
    for e in field:
        t = probe(fm.d, B, e, stub_fns)
        assert t, 'accessor %#x: no address-register write on the probe path' % e
        orig_targets[e] = t
        ds = {delta_of(a) for a in t}
        assert len(ds) == 1, 'accessor %#x spans regions: %s' % (e, [hex(a) for a in t])
        d = ds.pop()
        if e in IMM:
            d = IMM[e][0]
            for ia, old, new in IMM[e][1]:
                assert fm.u16(ia) == old and struct.unpack_from('<H', out, C(ia) - B)[0] == old, 'imm site %#x' % ia
                struct.pack_into('<H', out, C(ia) - B, new)
                R('  immediate %#x (copy %#x): %04x -> %04x' % (ia, C(ia), old, new))
        lits = [(pc, pa, v) for pc, pa, sz, v in fm.fn.get(e, {'l': []})['l'] if sz == 4 and 0x11800000 <= v < 0x11900000]
        if e not in fm.fn:                     # undefined function (no Ghidra entry): scan its mov.l @(disp,pc)
            lits = []
            for k in range(0, 0x140, 2):
                w = fm.u16(e + k)
                if (w & 0xf000) == 0xd000:
                    pa = ((e + k) & ~3) + 4 + (w & 0xff) * 4
                    v = fm.u32(pa)
                    if 0x11800000 <= v < 0x11900000:
                        lits.append((e + k, pa, v))
                if w == 0x000b:
                    break
        assert lits, 'accessor %#x has no DSP literal' % e
        for pc, pa, v in lits:
            pool_delta[pa].add((d, e))
    for pa, s in sorted(pool_delta.items()):
        ds = {d for d, e in s}
        assert len(ds) == 1, 'pool word %#x shared by accessors needing different deltas: %s' % (pa, s)
        v = fm.u32(pa)
        nv = (v + ds.pop()) & 0xffffffff
        if v in OVERRIDE:
            nv = OVERRIDE[v]
        assert u32(C(pa)) == v, 'pool %#x (copy %#x) is %#x' % (pa, C(pa), u32(C(pa)))
        p32(C(pa), nv)
        R('  literal %#x (copy %#x): %#x -> %#x  [%s]' % (pa, C(pa), v, nv, ' '.join(hex(e) for d, e in sorted(s))))
    R('fixed-field accessors: %d, DSP literal words moved: %d' % (len(field), len(pool_delta)))
    # the address-only helpers (ADDR_FNS): opcode for opcode their 700 twin's
    # up to rts + delay slot, one literal read only by the helper, translated by xmap to exactly the twin's literal
    s7 = FW('700')
    addr_fns = {}
    for e, (t7, pa, rd) in sorted(ADDR_FNS.items()):
        assert e not in ents and pa not in pool_delta, 'helper %#x is a listed accessor / its literal already moved' % e
        n = next(i for i in range(0, 0x40, 2) if fm.u16(e + i) == 0x000b) + 4
        for i in range(0, n, 2):
            hm, h7 = fm.u16(e + i), s7.u16(t7 + i)
            assert hm == h7 if hm >> 12 != 0xd else (hm >> 8 == h7 >> 8 and e + i == rd), \
                'helper %#x / 700 twin %#x differ at +%#x: %04x / %04x' % (e, t7, i, hm, h7)
        h = fm.u16(rd)
        l7 = s7.u32((t7 + rd - e & ~3) + 4 + (s7.u16(t7 + rd - e) & 0xff) * 4)
        rds = [pc for pc in range(pa - 0x400 & ~1, pa, 2) if (fm.u16(pc) >> 12 == 0xd or fm.u16(pc) >> 8 == 0xc7) and
               (pc & ~3) + 4 + (fm.u16(pc) & 0xff) * 4 == pa]
        v = fm.u32(pa)
        nv = xmap(v)
        assert rds == [rd] and h >> 12 == 0xd, 'helper literal %#x: readers %s' % (pa, [hex(x) for x in rds])
        assert nv == l7 and nv != v and u32(C(pa)) == v, 'helper literal %#x: %#x -> %#x, the 700 twin\'s %#x' % (pa, v, nv, l7)
        p32(C(pa), nv)
        addr_fns['%#x' % e] = [C(e), C(pa), v, nv]
        R('  address-only helper %#x (copy %#x, 700 twin %#x): literal %#x (copy %#x) %#x -> %#x' % (e, C(e), t7, pa, C(pa),
                                                                                                    v, nv))

    for a, old in NOPS:
        h = struct.unpack_from('<H', out, C(a) - B)[0]
        assert h == fm.u16(a) and (h & 0xf00f) == 0x2002 and (old is None or h == old), 'store %#x is %04x' % (a, h)
        struct.pack_into('<H', out, C(a) - B, 0x0009)
        R('  data store %#x (copy %#x) %04x -> nop' % (a, C(a), h))

    for a, (old, new) in sorted(REQ_ZERO.items()):
        h = struct.unpack_from('<H', out, C(a) - B)[0]
        assert h == fm.u16(a) == old, 'active loop entry read %#x is %04x' % (a, h)
        struct.pack_into('<H', out, C(a) - B, new)
        R('  active loop entry read %#x (copy %#x) %04x -> %04x' % (a, C(a), h, new))

    # ------------------------------------------------------------------ 2b/2c. wrappers
    lines = ['.align 4']
    for g, name in sorted(GEN.items()):
        pre = []
        if name == 'xl_rd':                    # the input-end word -> the 700 DSP's "ended" flag (INPUT_END)
            pre = ['mov.l L_ie_mk2,r0', 'cmp/eq r4,r0', 'bf xl_rd_tab', 'mov.l L_ie_700,r4', 'bra xl_rd_go', 'nop',
                   '.align 4', 'L_ie_mk2:', '.long %#x' % INPUT_END[0], 'L_ie_700:', '.long %#x' % INPUT_END[1],
                   'xl_rd_tab:']
        lines += [name + ':'] + pre + xlate_src('r4', name) + (['xl_rd_go:'] if name == 'xl_rd' else []) + [
            'mov.l L_to_%s,r0' % name, 'jmp @r0', 'nop', '.align 4', 'L_to_%s:' % name, '.long %#x' % C(g)]
    hooks = {}
    for f, name in sorted(DMA.items()):
        e = C(f)
        assert e & 3 == 0, 'DMA routine %#x not 4-aligned in the copy' % e
        pro = [fm.u16(f + 2 * i) for i in range(6)]
        assert pro == [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6], 'DMA routine %#x prologue %s' % (f, pro)
        lines += [name + ':'] + xlate_src('r6', name) + [
            'mov.l r8,@-r15', 'mov.l r9,@-r15', 'mov.l r10,@-r15', 'mov.l r11,@-r15', 'mov.l r12,@-r15',
            'mov.l r13,@-r15', 'mov.l L_back_%s,r0' % name, 'jmp @r0', 'nop', '.align 4',
            'L_back_%s:' % name, '.long %#x' % (e + 12)]
        hooks[e] = name
    lines += ['.align 4', 'L_xbase:', '.long %#x' % MK2_BASE, 'L_xtab:', '.long xtab', 'xtab:']
    for end, d in XMAP:
        lines += ['.long %#x' % end, '.long %#x' % (d & 0xffffffff)]
    CODE_AT = CODE_AT_FLAC if S.get('flac') else globals()['CODE_AT']
    asm = Asm(CODE_AT)
    for l in lines:
        asm.src(l)
    code = asm.assemble()
    L = asm.labels
    assert not any(out[CODE_AT - B:CODE_AT - B + len(code)]), 'route B code area %#x not free' % CODE_AT
    assert CODE_AT + len(code) <= DSP700[1]
    out[CODE_AT - B:CODE_AT - B + len(code)] = code
    # the pool words of the word read / write -> the wrappers (only inside the copied code)
    n_gen = collections.Counter()
    for (lo, hi), nlo in spans.items():
        for a in range(nlo, nlo + (hi - lo) - 3, 4):
            v = u32(a)
            for g, name in GEN.items():
                # C(g): relocated by the transplant.  This includes the word 0x093250bc in dead MK2
                # code that the tracer never reaches: transplant.py relocates it with
                # fw.DEAD_LITS, so it is caught as C(g) and counted: 93 live + 1 dead xl_rd words.  If DEAD_LITS
                # lost it, the count below would drop to 93 and the build stops.
                if v == C(g):
                    p32(a, L[name]); n_gen[name] += 1
    assert n_gen['xl_rd'] == 94 and n_gen['xl_wr'] == 16, n_gen
    for e, name in hooks.items():
        out[e - B:e - B + 12] = bytes.fromhex('01d02b4009000900') + struct.pack('<I', L[name])
    R('word read / write: %d / %d pool words -> xl_rd %#x / xl_wr %#x; DMA hooks %s; code %#x..%#x' % (
        n_gen['xl_rd'], n_gen['xl_wr'], L['xl_rd'], L['xl_wr'],
        ', '.join('%#x -> %#x' % (e, L[n]) for e, n in hooks.items()), CODE_AT, CODE_AT + len(code)))

    # ------------------------------------------------------------------ check: every fixed-field accessor, re-run
    bad = []
    stub_new = [C(f) or f for f in stub_fns]
    f7 = FW('700')
    stub_new = [s for s in stub_new if not (C(ACC_RANGE[0]) <= s < C(ACC_RANGE[1]))] + [C(x) for x in LOCKS] + list(f7.fn)
    for e in field:
        t2 = probe(out, B, C(e), stub_new)
        want = [xmap(a) for a in orig_targets[e]]
        if t2 != want:
            bad.append((hex(e), [hex(a) for a in t2], [hex(a) for a in want]))
    assert not bad, 'translated accessors disagree: %s' % bad[:4]
    R('re-run: all %d fixed-field accessors address the translated fields' % len(field))

    open(dst, 'wb').write(out)
    S.update({'routeb': {'code': CODE_AT, 'code_end': CODE_AT + len(code), 'labels': L, 'new_bank': NEW_BANK,
                         'dummy': DUMMY, 'xmap': XMAP,
                         # {helper: [copy, literal word copy, MK2 value, new value]}
                         'addr_fns': addr_fns}, 'end': new_end, 'dsp_prog': '700port8'})
    json.dump(S, open(dst + '.syms.json', 'w'), indent=0)
    open(dst + '.report.txt', 'w').write('\n'.join(rep) + '\n')
    print('route B: %d fixed-field accessors, %d literals, %d address-only helper literal(s), %d+%d generic pool words, 2 DMA '
          'hooks, DSP %#x bytes, end %#x' % (len(field), len(pool_delta), len(addr_fns), n_gen['xl_rd'], n_gen['xl_wr'],
                                             len(prog), new_end))


if __name__ == '__main__':
    main()
