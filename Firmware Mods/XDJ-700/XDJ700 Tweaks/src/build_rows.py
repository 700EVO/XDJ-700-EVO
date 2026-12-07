"""XDJ-700 v1.15: the UTILITY list's rows in two alternating greys, as on the XDJ-1000MK2 (Tweaks stage 11).

Built on the output of the earlier stages (chainable).

How the lists are drawn
-----------------------
* A list screen's background is one image, 688 x 243 on the 700: the header strip, then 7 rows of 30 px (28 px first
  row; lines between the rows and between the two columns). The images 0x34f..0x357 are the list backgrounds; the browse
  lists (0x34f..) alternate (49,48,49) / (24,28,24) rows. The UTILITY list's, 0x357 (the image lookup asks for it on
  every UTILITY redraw), has all rows (24,28,24), its lines (49,48,49).
* The XDJ-1000MK2 has the same nine images, 0x592..0x59a, 688 x 247 (its header 4 px taller). Its UTILITY background
  0x59a alternates the rows, first row (49,48,49), then (24,28,24), and so on, with its lines (65,68,65) (lines of
  (49,48,49) would vanish in the lighter rows) and a black left edge. Below its header, 0x59a is 0x357 with exactly
  these three differences (checked pixel by pixel here).

What this patch does
--------------------
* The MK2 has two alternating shades of grey in the UTILITY menu; the 700 gets the same.
* Image 0x357's rows 30..242 are replaced, in place, by the MK2's 0x59a rows 34..246; the 700's header strip (rows 0..29,
  its own gradient under the "UTILITY" title) stays. The image keeps its size, format and place: only pixels change,
  nothing is added. The stripes are part of the background, so they stay with the screen rows when the list scrolls, as
  on the MK2.
* The UTILITY cursor row's and edit row's cells: the 700's images 0x3df (cursor row: label cell
  (238,234,238) with (238,238,238) / (246,242,246) rims, value cell (148,161,172) with stepped (156,161,172) / (156,165,172)
  rims) and 0x3e0 (edit row: the same two cells swapped) get the MK2's 0x620 / 0x621 pixels (flat (222,222,230) /
  (148,161,172), the same 672 x 30 RGB565 size), in place, column for column. Both players draw the cell at the same screen
  x (110 on the UTILITY screen, measured on captures), so the MK2's divider column 389 (screen 499) and its
  transparent last column 671 (the background's right line shows) come along as the MK2 has them. The cell's height and its
  y (the 700 puts it 1 row lower against the row lines than the MK2) are the drawing code's, not image data: unchanged.

usage: build_rows.py <in app (previous stage)> <out app> <MK2 app>
"""
import sys, struct, hashlib, json
from collections import Counter

B = 0x08000000
IMGDIR_700, IMGDIR_MK2 = 0x08100000, 0x08120000
ID_700, ID_MK2 = 0x357, 0x59a
W, H700, HMK2 = 688, 243, 247
TOP700, TOPMK2 = 30, 34                       # the first row below the header (its top line) in each image

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
mk2 = open(sys.argv[3], 'rb').read()


def rec(app, d, i):
    r = d + 44 * i - B
    return struct.unpack_from('<H', app, r + 4)[0], struct.unpack_from('<H', app, r + 6)[0], app[r + 24], \
        struct.unpack_from('<I', app, r + 32)[0]


w7, h7, f7, o7 = rec(img, IMGDIR_700, ID_700)
wm, hm, fm, om = rec(mk2, IMGDIR_MK2, ID_MK2)
assert (w7, h7, f7) == (W, H700, 2) and (wm, hm, fm) == (W, HMK2, 2), "list background images (688 x 243 / 688 x 247, RGB565)"
P7 = IMGDIR_700 + o7 - B
PM = IMGDIR_MK2 + om - B
px7 = struct.unpack_from(f'<{W * H700}H', img, P7)
pxm = struct.unpack_from(f'<{W * HMK2}H', mk2, PM)
c565 = lambda r, g, b: (r >> 3) << 11 | (g >> 2) << 5 | b >> 3
DARK, LIGHT, LINE, LINE_MK2, BLACK = c565(24, 28, 24), c565(49, 48, 49), c565(49, 48, 49), c565(65, 68, 65), 0
# the input must be the stock image (all rows dark) and the MK2's must differ from it only in the known ways
assert Counter(px7[y * W + 400] for y in range(TOP700 + 1, TOP700 + 29)) == Counter({DARK: 28}), "0x357: the stock rows"
kinds = Counter((px7[y * W + x], pxm[(y + TOPMK2 - TOP700) * W + x]) for y in range(TOP700, H700) for x in range(W)
                if px7[y * W + x] != pxm[(y + TOPMK2 - TOP700) * W + x])
assert set(kinds) == {(DARK, LIGHT), (LINE, LINE_MK2), (LINE, BLACK), (DARK, LINE_MK2)}, \
    f"MK2 0x59a below its header = 0x357 but for the stripes and lines: {kinds}"
new = bytearray(img[P7:P7 + W * H700 * 2])
for y in range(TOP700, H700):
    ym = y + TOPMK2 - TOP700
    new[2 * W * y:2 * W * (y + 1)] = mk2[PM + 2 * W * ym:PM + 2 * W * (ym + 1)]
img[P7:P7 + W * H700 * 2] = new
stripes = [struct.unpack_from('<H', img, P7 + 2 * (y * W + 400))[0] for y in (45, 75, 105, 135, 165, 195, 225)]
assert stripes == [LIGHT, DARK] * 3 + [LIGHT], [hex(s) for s in stripes]

# the cursor / edit row cells: 700 0x3df <- MK2 0x620, 0x3e0 <- MK2 0x621 (672 x 30 RGB565, in place)
CELLS = ((0x3df, 0x620), (0x3e0, 0x621))
CW, CH = 672, 30
KEY = c565(248, 0, 248)
LBL7, VAL7, LBLM, VALM = c565(232, 232, 232), c565(144, 160, 168), c565(216, 220, 224), c565(144, 160, 168)
cells = []
for k, (i7, im) in enumerate(CELLS):
    cw7, ch7, cf7, co7 = rec(img, IMGDIR_700, i7)
    cwm, chm, cfm, com = rec(mk2, IMGDIR_MK2, im)
    assert (cw7, ch7, cf7) == (cwm, chm, cfm) == (CW, CH, 2), f"cell images {i7:#x} / {im:#x}: 672 x 30 RGB565"
    q7, qm = IMGDIR_700 + co7 - B, IMGDIR_MK2 + com - B
    c7 = struct.unpack_from(f'<{CW * CH}H', img, q7)
    cm = struct.unpack_from(f'<{CW * CH}H', mk2, qm)
    # the input must be the stock 700 art: label / value cores and the stepped rims (row 14, the cursor arrow's row, aside)
    lbl, val, corner = (LBL7, VAL7, c565(240, 240, 240)) if k == 0 else (VAL7, LBL7, c565(152, 164, 168))
    assert c7[14 * CW + 200] == lbl and c7[14 * CW + 600] == val and c7[CW + 390] == c7[2 * CW + 390] == c565(64, 68, 64) and \
        c7[0] == corner, f"{i7:#x}: the stock 700 cell art"
    # the MK2's: flat label / value cells, its divider at column 389, column 671 transparent, the same arrow glyph rows
    lm, vm = (LBLM, VALM) if k == 0 else (VALM, LBLM)
    assert all(cm[y * CW + 671] == KEY and cm[y * CW + 389] == c565(64, 68, 64) for y in range(CH)), f"{im:#x}: MK2 divider / key"
    assert {cm[y * CW + x] for y in (0, 1, 2, 27, 28, 29) for x in range(389)} == {lm} and \
        {cm[y * CW + x] for y in (0, 1, 2, 27, 28, 29) for x in range(390, 671)} == {vm}, f"{im:#x}: MK2 flat cells"
    img[q7:q7 + CW * CH * 2] = mk2[qm:qm + CW * CH * 2]
    cells.append({'ID': i7, 'MK2_ID': im, 'PIX': IMGDIR_700 + co7, 'PIX_END': IMGDIR_700 + co7 + CW * CH * 2,
                  'MK2_PIX': IMGDIR_MK2 + com})

open(sys.argv[2], 'wb').write(img)
json.dump({'ID': ID_700, 'PIX': IMGDIR_700 + o7, 'PIX_END': IMGDIR_700 + o7 + W * H700 * 2, 'TOP': TOP700,
           'MK2_ID': ID_MK2, 'MK2_TOP': TOPMK2, 'CELLS': cells}, open(sys.argv[2] + '.syms.json', 'w'))
print(f"rows: image {ID_700:#x} ({W} x {H700}) rows {TOP700}..{H700 - 1} = MK2 {ID_MK2:#x} rows {TOPMK2}..{HMK2 - 1}, pixels "
      f"{IMGDIR_700 + o7:#x}..{IMGDIR_700 + o7 + W * H700 * 2:#x} in place; changed {sum(kinds.values())} px "
      f"({kinds[(DARK, LIGHT)]} row, {sum(kinds.values()) - kinds[(DARK, LIGHT)]} line); cursor / edit cells "
      + ", ".join(f"{c_['ID']:#x} = MK2 {c_['MK2_ID']:#x}" for c_ in cells))
print("sha256", hashlib.sha256(img).hexdigest())
