#!/usr/bin/env python3
"""Verify the patched XDJ-700 app image produced by build_mod.py.

usage: verify_mod.py <orig_app.bin> <mk2_app.bin> <patched_app.bin> [unused]

1. rebuilds and compares (determinism), disassembles the new code with capstone
2. runs the three routines in the SH-4 emulator against scripted scenarios
(the GUI side is checked by verify_loader.py)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_mod as bm  # noqa: E402
from sh4emu import CPU, EmuError  # noqa: E402

B = bm.BASE
FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def u32(b, a):
    return int.from_bytes(b[a - B:a - B + 4], 'little')


def u16(b, a):
    return int.from_bytes(b[a - B:a - B + 2], 'little')


# ------------------------------------------------------------------ 1. code
def disasm_check(info):
    import capstone as cs
    md = cs.Cs(cs.CS_ARCH_SH, cs.CS_MODE_SH4A | cs.CS_MODE_LITTLE_ENDIAN)
    print("[1] capstone cross-check of assembled instructions")
    bad = 0
    norm = lambda s: re.sub(r'\s+', '', s.lower())
    for pc, data, line in info['listing']:
        mn = line.split(None, 1)[0].lower()
        if mn.startswith('.'):
            continue
        ins = next(md.disasm(data, pc, 1), None)
        if mn in ('sts', 'lds') and 'fpscr' in line:
            ok = ins is None or 'fpscr' in (ins.op_str or '')
            want = 0x006A if mn == 'sts' else 0x406A
            ok = ok and (int.from_bytes(data, 'little') & 0xF0FF) == want
        elif ins is None:
            ok = False
        else:
            ok = ins.mnemonic.split('/')[0].split('.')[0] == mn.split('/')[0].split('.')[0]
        if not ok:
            bad += 1
            print(f"    mismatch {pc:#x}: {data.hex()} src='{line}' cs='{ins.mnemonic + ' ' + ins.op_str if ins else None}'")
    check(bad == 0, f"{len(info['listing'])} lines assembled, mnemonic mismatches: {bad}")


# ------------------------------------------------------------------ 2. emulation
SCREEN_OBJ = 0x0c400000          # fake screen object
NODE_BASE = 0x0c500000           # fake node objects (index*16)
VT_BASE = 0x0c600000             # fake vtable (SetVisible at +0x14)
STUB_SETVIS = 0x0c700000


def make_cpu(img):
    cpu = CPU(bytearray(img))
    cpu.r[15] = 0x0fff0000
    # emulate the startup copy of initialized data (ROM image -> RAM), as FUN_08000800 does
    lo, hi = bm.DATA_ROM - B, bm.DATA_ROM_END - B
    cpu.ram.update({bm.DATA_RAM + i: v for i, v in enumerate(img[lo:hi])})
    return cpu


def emu_lookup(img, info):
    print("[2a] image lookup (stock + extended ids)")
    L = info['labels']
    last_ext = bm.N_IMG_700 + 34 - 1   # 24 pad states (6 x 4) + 6 faded + 4 toggles = 34 images
    for img_id, expect in [(5, 'stock'), (368, 'stock'), (1018, 'stock'), (1019, 'ext'),
                           (last_ext, 'ext'), (last_ext + 1, None), (-1, None), (4000, None)]:
        cpu = make_cpu(img)
        r = cpu.call(bm.LOOKUP_FN, [img_id & 0xffffffff], max_steps=400000)
        if expect is None:
            check(r == 0, f"id {img_id}: rejected (r0=0)")
            continue
        if expect == 'stock':
            rec = bm.IMGDIR_700 + img_id * 44
        else:
            rec = bm.EXTDIR + (img_id - bm.N_IMG_700) * 44
        w, h = u16(cpu.img, rec + 4), u16(cpu.img, rec + 6)
        data = cpu.peek32(rec + 12)
        pitch = int.from_bytes(bytes(cpu.rb(rec + 16 + i) for i in range(2)), 'little')
        ok = (r == rec and pitch == w * 2 and B <= data < B + len(img))
        if expect == 'ext':
            k = img_id - bm.N_IMG_700
            w0, h0, px, name = info['imgs'][k]
            ok = ok and (w, h) == (w0, h0) and data == info['syms']['SLOT'] and \
                bytes(cpu.img[data - B:data - B + len(px)]) == px      # what the lookup unpacked
        else:
            o = bm.IMGDIR_700 + u32(img, rec + 32)
            ok = ok and data == o
        check(ok, f"id {img_id}: record {r:#x} {w}x{h} pitch {pitch} data {data:#x}")


def emu_unpack(img, info):
    """the compressed images (img_lz.py): every id unpacked by the lookup into SLOT equals its composed image, another
    id only is unpacked again, nothing else is written, and the lines written go back to RAM (ocbp, then synco) before
    LAST names the image (the 2D engine reads SLOT from RAM; the operand cache is copy-back)"""
    print("[2a+] compressed images, unpacked by the lookup")
    S = info['syms']
    SLOT, SLOT_SZ, LAST = S['SLOT'], S['SLOT_SZ'], S['LAST']
    first = bm.N_IMG_700
    cpu = make_cpu(img)
    bad, late, stray, nwrites = [], [], [], {}
    order = list(range(len(info['imgs']))) + [3, 3, 12, 2, 12, 33, 0]
    for k in order:
        cpu.writes.clear(); cpu.cacheops.clear(); cpu.steps = 0
        r = cpu.call(bm.LOOKUP_FN, [first + k], max_steps=400000)
        w, h, px, name = info['imgs'][k]
        if bytes(cpu.img[SLOT - B:SLOT - B + len(px)]) != px or cpu.peek32(LAST) != k or r != bm.EXTDIR + 44 * k:
            bad.append(name)
        mine = [w_ for w_ in cpu.writes if w_[0] < 0x0f000000]      # (not the stack)
        nslot = sum(SLOT <= a < SLOT + SLOT_SZ for a, n, v in mine)
        nwrites.setdefault(k, []).append(nslot)
        stray += [hex(a) for a, n, v in mine if not (SLOT <= a <= SLOT + SLOT_SZ - n or a == LAST or
                                                     bm.EXTDIR <= a < bm.EXTDIR + 44 * len(info['imgs']))]
        if nslot:
            last_wr, purged = {}, {}
            for i, (a, n, v) in enumerate(cpu.writes):
                if SLOT <= a < SLOT + SLOT_SZ:
                    last_wr[a & ~31] = i
            for kind, a, i in cpu.cacheops:
                if kind == 'ocbp':
                    purged[a & ~31] = i
            syn = [i for kind, a, i in cpu.cacheops if kind == 'synco']
            i_last = max(i for i, (a, n, v) in enumerate(cpu.writes) if a == LAST)
            if any(purged.get(l, -1) <= i for l, i in last_wr.items()) or not syn or \
                    not max(purged.values()) <= syn[-1] <= i_last:
                late.append(name)
    check(not bad, f"all {len(info['imgs'])} images unpacked exactly (the deltas on their base pads too)"
                   f"{'' if not bad else ' bad ' + str(bad[:4])}")
    check(nwrites[3][-1] == 0 and min(nwrites[3][:2] + nwrites[12]) > 100,
          f"the same id again writes nothing ({nwrites[3]}), another id unpacks ({nwrites[12]})")
    check(not stray, f"the lookup writes only SLOT {SLOT:#x}+{SLOT_SZ:#x}, LAST and the records' runtime fields"
                     f"{'' if not stray else ' ' + str(stray[:4])}")
    check(not late, f"every unpack purges its lines after their last write, then synco, before LAST"
                    f"{'' if not late else ' late ' + str(late[:4])}")
    check(S['LZ_BYTES'] < S['RAW_BYTES'] // 5, f"stored compressed: {S['RAW_BYTES']} B as {S['LZ_BYTES']} B")


def emu_lookup_equivalence(orig, img):
    print("[2a'] stock lookup equivalence for all 1019 stock ids")
    diffs = 0
    for i in range(bm.N_IMG_700):
        res = []
        for image in (orig, img):
            cpu = make_cpu(image)
            r = cpu.call(bm.LOOKUP_FN, [i])
            res.append((r, bytes(cpu.rb(r + k) for k in range(44)), cpu.r[15]))
        if res[0] != res[1]:
            diffs += 1
    check(diffs == 0, f"original vs patched lookup differ for {diffs} ids")


def emu_touch(img, info):
    print("[2b] touch wrapper scenarios")
    L = info['labels']
    calls = []

    def run(touching, x, y, region, bj, mode=7, buf_init=None):
        cpu = make_cpu(img)
        cpu.poke32(bm.REGION_VAR, region)
        cpu.poke32(bm.MODE_VAR, mode)
        cpu.poke32(bm.VAR_BJ, bj)
        buf = 0x0b6c7a28
        for i in range(0x34, 0x60):
            cpu.wb(buf + i, 0)
        calls.clear()
        cpu.stubs[bm.TOUCH_FN] = lambda c: calls.append((c.r[4], c.r[5], c.r[6], c.r[7]))
        cpu.call(L['touch_wrapper'], [touching, x, y, buf])
        keys = {i: cpu.rb(buf + i) for i in range(0x34, 0x60) if cpu.rb(buf + i)}
        return cpu.peek32(bm.REGION_VAR), cpu.peek32(bm.VAR_BJ), keys, list(calls)

    # (desc, args, expect)
    pads = [(150, {0x5e: 0x04}), (230, {0x5d: 0x80}), (320, {0x5e: 0x02}),
            (400, {0x5d: 0x40}), (500, {0x5e: 0x01}), (580, {0x5d: 0x20})]
    # release always goes to stock handler
    reg, bj, keys, c = run(0, 0, 0, 0x22, 1)
    check(c and c[0][0] == 0 and not keys, "release -> stock handler")
    # toggle press flips mode in both directions
    reg, bj, keys, c = run(1, 40, 260, 0x1e, 0)
    check(reg == 0x20 and bj == 1 and not c and not keys, "toggle press in HOT CUE mode -> BEAT JUMP")
    reg, bj, keys, c = run(1, 85, 233, 0x1e, 1)
    check(reg == 0x20 and bj == 0 and not c, "toggle press (edge) in BEAT JUMP mode -> HOT CUE")
    reg, bj, keys, c = run(1, 40, 260, 0x20, 1)
    check(reg == 0x20 and bj == 1 and not c and not keys, "toggle held: no repeat flip")
    # toggle outside perform screen -> stock
    reg, bj, keys, c = run(1, 40, 260, 0x1e, 0, mode=1)
    check(bj == 0 and c, "toggle area on other screen modes -> stock handler")
    # pads in BJ mode, edges of each pad
    edges = [(115, 192, 0), (193, 270, 1), (288, 365, 2), (366, 443, 3), (461, 538, 4), (539, 616, 5)]
    for lo, hi, p in edges:
        for x in (lo, hi):
            for y in (232, 294):
                reg, bj, keys, c = run(1, x, y, 0x1e, 1)
                check(reg == 0x21 + p and keys == pads[p][1] and not c,
                      f"pad {p} press x={x} y={y} -> region {reg:#x} keys {keys}")
    # held frames keep the key asserted
    for p in range(6):
        reg, bj, keys, c = run(1, 999, 999, 0x21 + p, 1)
        check(reg == 0x21 + p and keys == pads[p][1] and not c, f"pad {p} held -> key re-asserted")
    # gaps -> dead
    for x in (271, 287, 444, 460):
        reg, bj, keys, c = run(1, x, 260, 0x1e, 1)
        check(reg == 0x1d and not keys and not c, f"gap x={x} -> dead region")
    # outside row / left of pads / right buttons -> stock
    for x, y in ((100, 260), (617, 260), (650, 250), (750, 250), (300, 231), (300, 295), (300, 180)):
        reg, bj, keys, c = run(1, x, y, 0x1e, 1)
        check(c and reg == 0x1e and not keys, f"BJ mode x={x} y={y} -> stock handler")
    # HOT CUE mode: pad row goes to stock handler
    for x in (150, 320, 580):
        reg, bj, keys, c = run(1, x, 260, 0x1e, 0)
        check(c and not keys and bj == 0, f"HOT CUE mode x={x} -> stock handler")
    # held on stock region -> stock
    reg, bj, keys, c = run(1, 150, 260, 0x17, 1)
    check(c and c[0][1:3] == (150, 260), "held on stock region -> stock handler with args intact")


if __name__ == '__main__':
    orig = open(sys.argv[1], 'rb').read()
    mk2 = open(sys.argv[2], 'rb').read()
    patched = open(sys.argv[3], 'rb').read()
    rebuilt, info = bm.build(orig, mk2)
    check(bytes(rebuilt) == patched, "rebuild is byte-identical to the patched image")
    disasm_check(info)
    emu_lookup(patched, info)
    emu_unpack(patched, info)
    emu_lookup_equivalence(orig, patched)
    emu_touch(patched, info)
    print("RESULT:", "ALL CHECKS PASSED" if not FAILS else f"{len(FAILS)} FAILED")
    sys.exit(1 if FAILS else 0)
