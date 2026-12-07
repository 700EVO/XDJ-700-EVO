"""The XDJ-1000MK2's button caption font (11-px capitals: BLUE, RGB, TYPE 1, HOT CUE / BEAT JUMP, DELETE, BANK, ...) as
glyphs cut from its pre-rendered button images. Neither the MK2 nor the 700 app embeds a font file (no TrueType / PFR /
BDF data): every button caption is an image. The shortcut screen uses this font for the captions it adds.
GLYPHS[letter] = (app, image, cap top row, first column, last column):
  C, E, T from the HOT CUE / BEAT JUMP toggle's HOT CUE; N, A from BANK; R from RGB; L, B from BLUE; D from DELETE;
  2 from TYPE 2; M, O from MEMORY (image 0x4e4: the WAVEFORM COLOR tile's MONO caption). S from SETTINGS (0x560), K from
  BANK (the PHASE METER tile STACKED). Built from these strokes, as neither firmware has them in this font: F = E without its bottom arm;
  3 = the 2's round top and left terminal, B's junction and lower bowl, and the 2's top arc mirrored (one column
  wider) below (the 700's and MK2's 1/3, 3/4 are 14..17 px; the "Ruby" MK2's 3BAND caption is another, lighter font).
V and W (the PHASE METER third tile's caption WAVEFORM):
  no MK2 / "Ruby" MK2 caption in this font has either (every 10..12-row caption in both apps checked). V is the stock
  XDJ-700 app's, from VINYL (image 0x388 of the 700's own image directory 0x08100000, cap top row 16, columns 17..23,
  the same letter shapes as BANK / MEMORY), cut by glyph() and kept here as data (EMBEDDED: the build hands this module
  the MK2 app only); W = two copies of V narrowed by one column (narrow()), the second 4 columns right, their inner
  strokes meeting in the middle peak (10 wide); no firmware has a W in this font.
  WAVEFORM is wider than a 72-px tile's 62 free columns at the MK2's letter widths (W + 67 px): its caption is set
  condensed - word(condense=7): every letter 7 or more columns wide loses one interior column (narrow()), and
  word(tight=...) sets chosen letter pairs with no blank column between them.
A glyph is coverage: each pixel against its own image's background (the row's colour at column 3) and text colour
(the caption's farthest pixel from it), so dark-on-light and light-on-dark sources mix."""
import struct

B, IMGDIR = 0x08000000, 0x08120000
CAP = 11
GLYPHS = {
    'C': ('mk2', 0x262, 8, 37, 43), 'E': ('mk2', 0x262, 8, 53, 58), 'T': ('mk2', 0x262, 8, 26, 33),
    'N': ('mk2', 0x22b, 21, 34, 40), 'A': ('mk2', 0x22b, 21, 25, 32), 'R': ('mk2', 0x58e, 31, 23, 29),
    'L': ('mk2', 0x588, 31, 28, 33), 'B': ('mk2', 0x588, 31, 20, 26), 'D': ('mk2', 0x25f, 21, 13, 19),
    '2': ('mk2', 0x568, 34, 47, 52),
    'M': ('mk2', 0x4e4, 21, 9, 17), 'O': ('mk2', 0x4e4, 21, 36, 43),      # MEMORY's M and O
    'S': ('mk2', 0x560, 35, 6, 13), 'K': ('mk2', 0x22b, 21, 43, 49)}      # SETTINGS' S, BANK's K
# glyphs kept as coverage data (hex, 255 = full): rows = the row above the caps, the CAP cap rows, the row below
EMBEDDED = {
    # V: the stock XDJ-700 app's VINYL (image 0x388, cap top row 16, columns 17..23), cut by glyph()
    'V': ('00000000000000', 'ff8a000000c9e8', 'f4be000000f6bb', 'bbf4000042ff7a', '8fff2b007bff2b', '42ff7b00aef500',
          '00f6af00e4c000', '00bcda10ff7b00', '0092ff82ff3100', '003fffd6e80000', '0000f5ffad0000', '0000ceff6f0000',
          '00000000000000')}
W_STEP = 4                                      # W: the second (narrowed) V this many columns right of the first
GAP = 1                                         # blank columns between letters, as in the MK2's captions
EXTRA = {'C': 1}                                # C's open terminals reach its last column: one more after it


def image(app, i):
    r = IMGDIR + 44 * i - B
    w, h = struct.unpack_from('<HH', app, r + 4)
    assert app[r + 24] == 2, f"image {i:#x}: RGB565"
    return w, h, list(struct.unpack_from(f'<{w * h}H', app, IMGDIR + struct.unpack_from('<I', app, r + 32)[0] - B))


def to888(v):
    r, g, b = v >> 11 & 31, v >> 5 & 63, v & 31
    return r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2


def to565(c):
    r, g, b = (min(255, max(0, round(v))) for v in c)
    return round(r * 31 / 255) << 11 | round(g * 63 / 255) << 5 | round(b * 31 / 255)


def lum(v):
    r, g, b = to888(v)
    return 0.299 * r + 0.587 * g + 0.114 * b


def narrow(w, rows):
    """the glyph one column narrower: the adjacent interior column pair (neither the first nor the last column) that
    differs least merged into one column (the larger coverage of the two), so no stroke breaks or thins"""
    c = min(range(1, w - 2), key=lambda c: (sum(abs(r[c] - r[c + 1]) for r in rows), c))
    return w - 1, [r[:c] + [max(r[c], r[c + 1])] + r[c + 2:] for r in rows]


def glyph(apps, letter):
    """(width, CAP + 2 coverage rows, the row above the caps first)"""
    if letter in EMBEDDED:
        rows = [[int(r[i:i + 2], 16) / 255 for i in range(0, len(r), 2)] for r in EMBEDDED[letter]]
        assert len(rows) == CAP + 2 and len({len(r) for r in rows}) == 1
        return len(rows[0]), rows
    if letter == 'W':                           # two narrowed V's, the second W_STEP columns right: one middle peak
        vw, v = narrow(*glyph(apps, 'V'))
        w = W_STEP + vw
        rows = [[0.0] * w for _ in range(CAP + 2)]
        for x0 in (0, W_STEP):
            for y in range(CAP + 2):
                for x in range(vw):
                    rows[y][x0 + x] = max(rows[y][x0 + x], v[y][x])
        return w, rows
    if letter == 'F':                           # E without its bottom arm (and the arm's smoothing row above it):
        w, rows = glyph(apps, 'E')              # those 2 cap rows = a plain stem row (cap row 2)
        return w, rows[:CAP - 1] + [rows[3], rows[3]] + rows[CAP + 1:]
    if letter == '3':                           # 7 wide; t(i) / b(i) = cap row i of the 2 (6 wide) / of B (7 wide)
        _, two = glyph(apps, '2')
        _, bee = glyph(apps, 'B')
        t, b, z = (lambda i: two[i + 1]), (lambda i: bee[i + 1]), [0.0] * 7
        return 7, [z,
                   t(0) + [0.0], t(1) + [0.0], t(2) + [0.0],          # the 2's round top and left terminal
                   [0.0] * 4 + t(3)[4:] + [0.0],                      # its right side only: the upper opening
                   [0.0] * 2 + b(4)[2:], [0.0] * 2 + b(5)[2:], [0.0] * 2 + b(6)[2:],   # B's junction, no stem
                   [0.0] * 5 + b(7)[5:],                              # B's lower bowl, right side
                   t(2)[:2] + [0.0] * 3 + b(8)[5:],                   # + the 2's terminal, mirrored
                   t(1)[:3] + [(t(1)[2] + b(9)[4]) / 2] + b(9)[4:],   # the 2's arc, mirrored and one column wider
                   t(0)[:3] + [1.0] + t(0)[3:],
                   z]
    app, i, top, c0, c1 = GLYPHS[letter]
    w, h, px = image(apps[app], i)
    ys = range(top - 1, top + CAP + 1)
    bg = {y: lum(px[y * w + 3]) for y in ys}
    fg = max((lum(px[y * w + x]) for y in ys for x in range(c0, c1 + 1)), key=lambda l: abs(l - bg[top + 5]))
    rows = []
    for y in ys:
        row = []
        for x in range(c0, c1 + 1):
            a = (lum(px[y * w + x]) - bg[y]) / (fg - bg[y])
            row.append(0.0 if a < 0.06 else min(1.0, a))
        rows.append(row)
    return c1 - c0 + 1, rows


def word(apps, text, condense=None, tight=()):
    """(width, CAP + 2 coverage rows) of a word; condense = n: every letter n or more columns wide narrowed by one
    (narrow()); tight = letter pairs (e.g. 'WA') set with no blank column between them"""
    gs = []
    for ch in text:
        w, g = glyph(apps, ch)
        if condense is not None and w >= condense:
            w, g = narrow(w, g)
        gs.append((ch, w, g))
    gaps = [0 if a + b in tight else GAP + EXTRA.get(a, 0) for (a, _, _), (b, _, _) in zip(gs, gs[1:])] + [0]
    width = sum(w for _, w, _ in gs) + sum(gaps)
    rows = [[0.0] * width for _ in range(CAP + 2)]
    x = 0
    for (ch, w, g), gap in zip(gs, gaps):
        for y in range(CAP + 2):
            for c in range(w):
                rows[y][x + c] = max(rows[y][x + c], g[y][c])
        x += w + gap
    return width, rows


def letter(px, W, text, apps, cx, top, fg, **kw):
    """blend `text` into the W-wide image px (in place): centred on column cx, cap top on row `top`, colour fg (888);
    kw: word()'s condense / tight"""
    ww, cov = word(apps, text, **kw)
    left = cx - ww // 2
    for yy in range(CAP + 2):
        for xx in range(ww):
            a = cov[yy][xx]
            if a:
                i = (top - 1 + yy) * W + left + xx
                b = to888(px[i])
                px[i] = to565([q + (p - q) * a for p, q in zip(fg, b)])
    return left, ww
