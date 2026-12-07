#!/usr/bin/env python3
"""Run the firmware's own GUI tree loader (FUN_08d29634) in the SH-4 emulator on the original
and the patched image, compare every GUI object by its global index, then drive the mod's
refresh and touch code through the real GUI and touch code.
usage: verify_loader.py <orig_app.bin> <patched_app.bin>"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import build_mod as bm
B = bm.BASE
ROOT = 0x0c800000
POOL, POOLSZ = 0x0b1f8a48, 0x100000
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


def load(path):
    img = bytearray(open(path, 'rb').read())
    cpu = CPU(img)
    lo, hi = bm.DATA_ROM - B, bm.DATA_ROM_END - B
    cpu.ram.update({bm.DATA_RAM + i: v for i, v in enumerate(img[lo:hi])})
    cpu.r[15] = 0x0fff0000
    cpu.call(0x08d290e6, [0, POOL, POOLSZ])          # node pool, as FUN_08d1e022 does
    cpu.call(0x08dfc96c, [ROOT])                      # root window constructor
    ok = cpu.call(0x08d29634, [ROOT], max_steps=50_000_000)
    total = cpu.read(ROOT + 0x34, 2)
    arr = cpu.peek32(ROOT + 0x30)
    objs = [cpu.peek32(arr + 4 * i) for i in range(total)]
    return cpu, ok, total, objs


def snap(cpu, o):
    t = cpu.rb(o + 4)
    s = dict(t=t, vis=cpu.peek32(o + 0xc), parent_t=cpu.rb(cpu.peek32(o + 8) + 4) if cpu.peek32(o + 8) else None,
             box=tuple(cpu.read(o + k, 2) for k in (0x18, 0x1a, 0x1c, 0x1e)))
    if t == 10:
        s['img'] = cpu.peek32(o + 0x44); s['key'] = cpu.peek32(o + 0x48)
    if t in (0x0b, 0x0e):
        s['nkids'] = cpu.read(o + 0x2a, 2)
    if t == 0x0b:
        s['sel'] = cpu.rb(o + 0x2c)
    if t in (0x17, 0x18):
        s['ndesc'] = cpu.read(o + 0x34, 2)
    return s


c0, ok0, t0, objs0 = load(sys.argv[1])
c1, ok1, t1, objs1 = load(sys.argv[2])
check(ok0 == 1 and ok1 == 1, f"loader returned {ok0} (orig) / {ok1} (patched)")
check(t0 == t1 == 601 and all(objs0) and all(objs1), f"root totals {t0} / {t1}, no NULL object slots")
print(f"  steps orig {c0.steps}, patched {c1.steps}; pool used {c0.peek32(0x0e733868):#x} / {c1.peek32(0x0e733868):#x}")


def perform(cpu, objs):
    """The perform panel: the panel object whose node array holds the stock label node layout."""
    for o in objs:
        if o and cpu.rb(o + 4) in (0x17, 0x18) and cpu.read(o + 0x34, 2) == bm.PERF_COUNT:
            return o
    raise SystemExit("perform panel not found")


p0, p1 = perform(c0, objs0), perform(c1, objs1)
check(objs0.index(p0) == objs1.index(p1) == 0x13f,
      f"perform panel at global index {objs1.index(p1):#x} (the GUI looks it up as 0x13f)")
b1 = c1.peek32(p1 + 0x30)
local = {c1.peek32(b1 + 4 * i): i for i in range(bm.PERF_COUNT)}
pad_imgs = {i for g in bm.BJ_GROUPS for i in range(g - 6, g)}
allowed = {bm.IDX_LABEL} | pad_imgs
diff = [local.get(b, ('global', gi)) for gi, (a, b) in enumerate(zip(objs0, objs1)) if snap(c0, a) != snap(c1, b)]
check(sorted(diff, key=str) == sorted(allowed, key=str),
      f"all 601 objects identical by global index except the toggle and the 36 pad images ({len(diff)} differ)")
node = lambda i: snap(c1, c1.peek32(b1 + 4 * i))
T0 = bm.N_IMG_700 + len(bm.PAD_ART) * 5   # toggle images follow the 6 pads x 5 states
tog = node(bm.IDX_LABEL)
check(tog['t'] == 10 and tog['img'] == T0 and tog['box'] == (14, 228, 110, 291), f"toggle node 145: {tog}")
row = node(bm.IDX_BJROW)
check(row['t'] == 0x0e and row['vis'] == 0 and row['nkids'] == 6, f"beat jump row (container 140) hidden, 6 groups")
for p, g in enumerate(bm.BJ_GROUPS):
    kids = [node(i) for i in range(g - 1, g - 7, -1)]
    imgs = [k['img'] for k in kids]
    want_w = 104 if bm.PAD_CONN[p] else 80   # connector pads padded to a multiple of 8 px
    ok = all(k['box'][:2] == (bm.PAD_X[p], 228) and k['box'][2] - k['box'][0] == want_w for k in kids)
    check(ok and imgs == [1019 + 5 * p + s for s in (0, 1, 2, 3, 4, 4)], f"pad group {g}: x {bm.PAD_X[p]}, images {imgs}")

# ---- the refresh wrapper against the real object graph with the real GUI API
ui = c1.peek32(bm.MODETAB_PTR)
c1.stubs[bm.REFRESH_FN] = lambda c: None          # stock refresh needs live player state
c1.poke32(bm.SCREEN_VAR, p1)
for bj, region, loop, slip, exp_tog, exp_pads in ((1, 0x23, 0, 0, T0 + 2, [0, 0, 1, 0, 0, 0]),
                                                  (1, 0x26, 7, 0, T0 + 2, [2, 2, 2, 2, 2, 3]),
                                                  (1, 0x26, 7, 1, T0 + 2, [4, 4, 4, 4, 4, 5]),  # SLIP+loop: faded
                                                  (1, 0x23, 0, 1, T0 + 2, [0, 0, 1, 0, 0, 0]),  # SLIP, no loop: normal
                                                  (1, 0x20, 0, 0, T0 + 3, None),
                                                  (0, 0x20, 0, 0, T0 + 1, None),
                                                  (0, 0x1e, 0, 0, T0, None)):
    c1.poke32(bm.VAR_BJ, bj); c1.poke32(bm.REGION_VAR, region); c1.poke32(bm.LOOP_VAR, loop)
    c1.poke32(bm.SLIP_FLAG, slip)
    c1.call(ui, [0x13f], max_steps=5_000_000)
    hc = [node(i)['vis'] for i in bm.HC_ITEMS]
    pads = [node(g)['sel'] for g in bm.BJ_GROUPS]
    ok = (hc == [1 - bj] * 8 and node(bm.IDX_BJROW)['vis'] == bj and node(bm.IDX_LABEL)['img'] == exp_tog
          and node(216)['vis'] == 1 and (exp_pads is None or pads == exp_pads))
    check(ok, f"bj={bj} region={region:#x} loop={loop} slip={slip}: hot cue items {hc}, pad row "
              f"{node(bm.IDX_BJROW)['vis']}, toggle img {node(bm.IDX_LABEL)['img']}, pads {pads}")
c1.poke32(bm.SLIP_FLAG, 0)

# ---- slip beat-loop value swap: node 97 is forced visible and shows node 140's slip values
# (1/8,1/4,1/2,1,1/3,3/4) when the slip flag is set, reverting when it clears.
import struct  # noqa: E402
tab = [struct.unpack_from('<HHH', c1.img, bm.SWAPTAB - bm.BASE + 6 * i) for i in range(36)]
imgs97 = lambda: [node(idx)['img'] for idx, _, _ in tab]
c1.poke32(bm.VAR_BJ, 0); c1.poke32(bm.REGION_VAR, 0x1e)
c1.poke32(bm.SLIP_PREV, 0); c1.poke32(bm.SLIP_FLAG, 1)        # transition into slip
c1.call(ui, [0x13f], max_steps=5_000_000)
check(imgs97() == [s for _, _, s in tab] and node(bm.IDX_BLOOP)['vis'] == 1,
      f"slip on: node 97 forced visible and shows the 6 slip values on all 36 state images")
c1.poke32(bm.SLIP_FLAG, 0)                                    # transition out of slip
c1.call(ui, [0x13f], max_steps=5_000_000)
check(imgs97() == [n for _, n, _ in tab],
      "slip off: node 97 reverts to the normal beat-loop values")

# ---- slip beat-loop highlight: node 97's group highlight indices are copied from node 140
# (which the stock refresh highlights with the slip-row logic) while slip is active, and left
# alone in normal mode. n140 group = 104+7*col, n97 group = 96-7*col (both left->right).
n140g = [104 + 7 * c for c in range(6)]
n97g = [96 - 7 * c for c in range(6)]
setsel = lambda idx, v: c1.wb(c1.peek32(b1 + 4 * idx) + 0x2c, v)
getsel = lambda idx: c1.rb(c1.peek32(b1 + 4 * idx) + 0x2c)
pat = [0, 2, 3, 4, 0, 3]                                      # a stock-style highlight pattern
c1.poke32(bm.VAR_BJ, 0); c1.poke32(bm.REGION_VAR, 0x1e); c1.poke32(bm.SLIP_FLAG, 1)
for g, v in zip(n140g, pat): setsel(g, v)
for g in n97g: setsel(g, 1)
c1.call(ui, [0x13f], max_steps=5_000_000)
check([getsel(g) for g in n97g] == pat, "slip: node 97 highlight copied from node 140")
c1.poke32(bm.SLIP_FLAG, 0)                                    # normal mode: must NOT copy
for g in n97g: setsel(g, 1)
for g, v in zip(n140g, pat): setsel(g, v)
c1.call(ui, [0x13f], max_steps=5_000_000)
check([getsel(g) for g in n97g] == [1] * 6, "normal: node 97 highlight left untouched")

# ---- touch pass-through into the real stock handler
tw = c1.peek32(bm.TOUCH_LIT)
BUF = 0x0b6c7a28


def touch(touching, x, y, bj, region):
    c1.poke32(bm.VAR_BJ, bj); c1.poke32(bm.REGION_VAR, region); c1.poke32(bm.MODE_VAR, 7)
    for i in range(0x34, 0x60):
        c1.wb(BUF + i, 0)
    c1.call(tw, [touching, x, y, BUF], max_steps=2_000_000)
    return c1.peek32(bm.REGION_VAR), {i: c1.rb(BUF + i) for i in range(0x34, 0x60) if c1.rb(BUF + i)}


r, k = touch(1, 150, 260, 0, 0x1e)
check(r == 0x17 and k == {0x56: 0x40}, f"HOT CUE mode, touch A -> stock region {r:#x}, keys {k} (HotCueA)")
r, k = touch(0, 0, 0, 0, 0x17)
check(r == 0x1e and not k, f"release -> region {r:#x}")
r, k = touch(1, 750, 255, 1, 0x1e)
check(r == 0x11, f"BEAT JUMP mode, MEMORY/DELETE -> stock region {r:#x}, keys {k}")
r, k = touch(1, 150, 180, 1, 0x1e)
check(r == 0x16 and 0x50 in k, f"BEAT JUMP mode, beat loop row -> stock region {r:#x}, keys {k}")
r, k = touch(1, 150, 260, 1, 0x1e)
check(r == 0x21 and k == {0x5e: 0x04}, f"BEAT JUMP mode, pad << 1 -> region {r:#x}, keys {k}")
print("RESULT:", "LOADER OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
