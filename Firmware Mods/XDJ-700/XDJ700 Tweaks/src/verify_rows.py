"""Check the UTILITY rows stage (build_rows.py, Tweaks stage 11) on its output.

  * only image 0x357's pixel bytes changed against the input; its directory record is the same;
  * its header strip (rows 0..29) is the input's, rows 30..242 are the MK2's 0x59a rows 34..246;
  * the 7 rows alternate (49,48,49) / (24,28,24), first row light, as measured on the MK2's UTILITY screen;
  * the app's image lookup (FUN_08b29708, with the earlier stages' hook in front) hands out that image;
  * the cursor / edit row cells 0x3df / 0x3e0 are the MK2's 0x620 / 0x621 byte for byte (flat
    (222,222,230) label / (148,161,172) value cells, divider column 389, column 671 transparent), records unchanged.
usage: verify_rows.py <out app> <in app> <MK2 app>
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
OUT, IN, MK2 = (open(p, 'rb').read() for p in sys.argv[1:4])
SY = json.load(open(sys.argv[1] + '.syms.json'))
W, H = 688, 243
LOOKUP, DIRBASE_VAR, IMGDIR_700, IMGDIR_MK2 = 0x08b29708, 0x0e709f28, 0x08100000, 0x08120000
total = fails = 0


def check(c, m):
    global total, fails
    total += 1
    if not c:
        fails += 1
        print("  FAIL:", m)
    else:
        print("  ok  ", m)


c565 = lambda r, g, b: (r >> 3) << 11 | (g >> 2) << 5 | b >> 3
LIGHT, DARK, LINE = c565(49, 48, 49), c565(24, 28, 24), c565(65, 68, 65)
P, PE = SY['PIX'], SY['PIX_END']
print("bytes")
diff = [i for i in range(min(len(IN), len(OUT))) if IN[i] != OUT[i]]
CELLS = SY['CELLS']
SPANS = [(P, PE)] + [(c_['PIX'], c_['PIX_END']) for c_ in CELLS]
check(len(OUT) == len(IN) and diff and all(any(lo <= B + i < hi for lo, hi in SPANS) for i in diff) and
      all(any(lo <= B + i < hi for i in diff) for lo, hi in SPANS),
      f"{len(diff)} changed bytes, all inside image {SY['ID']:#x}'s pixels {P:#x}..{PE:#x} and the cells "
      + ", ".join(f"{c_['ID']:#x} {c_['PIX']:#x}..{c_['PIX_END']:#x}" for c_ in CELLS) + "; same size")
r = IMGDIR_700 + 44 * SY['ID'] - B
check(OUT[r:r + 44] == IN[r:r + 44] and PE - P == W * H * 2, "directory record unchanged (688 x 243, same pixel offset)")
print("pixels")
row = lambda app, p, y: app[p - B + 2 * W * y:p - B + 2 * W * (y + 1)]
mr = IMGDIR_MK2 + 44 * SY['MK2_ID'] - B
PM = IMGDIR_MK2 + struct.unpack_from('<I', MK2, mr + 32)[0]
check(all(row(OUT, P, y) == row(IN, P, y) for y in range(SY['TOP'])), "header strip (rows 0..29): the input's")
check(all(row(OUT, P, y) == row(MK2, PM, y + SY['MK2_TOP'] - SY['TOP']) for y in range(SY['TOP'], H)),
      "rows 30..242: the MK2's 0x59a rows 34..246")
px = lambda y, x: struct.unpack_from('<H', OUT, P - B + 2 * (y * W + x))[0]
bands = [(31, 58)] + [(60 + 30 * k, 88 + 30 * k) for k in range(6)]
for k, (y0, y1) in enumerate(bands):
    want = LIGHT if k % 2 == 0 else DARK
    vals = {px(y, x) for y in range(y0, y1 + 1) for x in (20, 200, 600)}
    check(vals == {want}, f"row {k} (y {y0}..{y1}): {'(49,48,49)' if want == LIGHT else '(24,28,24)'}")
check({px(y, 400) for y in (59, 89, 119, 149, 179, 209)} == {LINE}, "lines between the rows: (65,68,65), the MK2's")
print("cursor / edit row cells (T3vis #9)")
CW, CH = 672, 30
check([(c_['ID'], c_['MK2_ID']) for c_ in CELLS] == [(0x3df, 0x620), (0x3e0, 0x621)], "cells: 0x3df <- MK2 0x620, 0x3e0 <- MK2 0x621")
for c_ in CELLS:
    r7, rm = IMGDIR_700 + 44 * c_['ID'] - B, IMGDIR_MK2 + 44 * c_['MK2_ID'] - B
    q7 = IMGDIR_700 + struct.unpack_from('<I', IN, r7 + 32)[0]
    qm = IMGDIR_MK2 + struct.unpack_from('<I', MK2, rm + 32)[0]
    dims = lambda app, r_: (struct.unpack_from('<HH', app, r_ + 4), app[r_ + 24])
    check(OUT[r7:r7 + 44] == IN[r7:r7 + 44] and dims(OUT, r7) == dims(MK2, rm) == ((CW, CH), 2) and q7 == c_['PIX'] and
          c_['PIX_END'] - c_['PIX'] == CW * CH * 2, f"{c_['ID']:#x}: record unchanged, 672 x 30 RGB565 as the MK2's {c_['MK2_ID']:#x}")
    check(OUT[q7 - B:q7 - B + CW * CH * 2] == MK2[qm - B:qm - B + CW * CH * 2] and
          IN[q7 - B:q7 - B + CW * CH * 2] != OUT[q7 - B:q7 - B + CW * CH * 2],
          f"{c_['ID']:#x}: the MK2's {c_['MK2_ID']:#x} pixels, byte for byte (was the 700's art)")
    cp = lambda y, x: struct.unpack_from('<H', OUT, q7 - B + 2 * (y * CW + x))[0]
    lbl, val = (c565(222, 222, 230), c565(148, 161, 172)) if c_['ID'] == 0x3df else (c565(148, 161, 172), c565(222, 222, 230))
    check({cp(y, x) for y in (0, 1, 28, 29) for x in range(389)} == {lbl} and
          {cp(y, x) for y in (0, 1, 28, 29) for x in range(390, 671)} == {val} and
          {cp(y, 389) for y in range(CH)} == {c565(65, 68, 65)} and {cp(y, 671) for y in range(CH)} == {c565(248, 0, 248)},
          f"{c_['ID']:#x}: flat cells (no rims), divider at column 389, column 671 transparent (the MK2's look)")
print("lookup")
c = CPU(bytearray(OUT))
c.poke32(DIRBASE_VAR, IMGDIR_700)
c.r[15] = 0x0fff0000
rr = c.call(LOOKUP, [SY['ID']], max_steps=400000)
ok = rr and (c.read(rr + 4, 2), c.read(rr + 6, 2)) == (W, H)
pix = c.peek32(rr + 12) if ok else 0
check(ok and bytes(c.rb(pix + k) for k in range(0, 2 * W * H, 997)) == OUT[P - B:PE - B:997],
      f"the image lookup returns 0x357 with these pixels (record {rr:#x}, pixels {pix:#x})")
print(f"{total - fails}/{total} checks passed" if not fails else f"{fails} of {total} checks FAILED")
sys.exit(1 if fails else 0)
