"""The rekordbox source button with a "- SHORTCUT" secondary label: its long press opens the shortcut
screen, and the 700 / MK2 mark a long-press action with a smaller secondary label starting with "-" (BROWSE "- SEARCH",
MENU "- UTILITY", INFO "- LINK INFO").
The 700's four rekordbox button images (0x35c / 0x35d with the lit source bar, 0x35e / 0x35f without; normal / pressed),
72 x 81, 68 art columns: logo rows 19..49, wordmark "rekordbox" rows 58..66, the source bar at columns 4..8. Every
interior row is one 4-px pattern (a dithered vertical gradient).
* The logo and the wordmark move up SHIFT rows: every interior pixel is taken as its difference from its row's
  background (per 4-px phase: the row's most common colour where no art or its shadow is, else the nearest row's) and
  added to the background of the row it moves to, on an interior first filled with background. The white art and
  its faint dark shadow move together.
* "- SHORTCUT" in the 700's own secondary-label font, glyphs from its top bar's "- SEARCH" (the dash, S, R, C, H),
  "- UTILITY" (U, T) and "- LINK INFO" (O), the dash 3 columns before the word as in "- SEARCH", letters 1 column
  apart. At the font's 9-px size that is 72 px, wider than the 57 between the source bar and the border, so the word
  is scaled to SIZE (about 7-px capitals), centred under the wordmark, its top
  at row TOP.
* Its colour is the secondary labels' (BROWSE's "- SEARCH": normal / pressed)."""
import struct
from collections import Counter
from PIL import Image

B, IMGDIR, KEY = 0x08000000, 0x08100000, 0xf81f
IDS = (0x35c, 0x35d, 0x35e, 0x35f)
PRESSED = (0x35d, 0x35f)
W, H, ART_W = 72, 81, 68
X0, X1, Y0, Y1 = 9, 67, 6, 79                   # the interior right of the source bar (exclusive ends)
CLEAN = (9, 10)                                 # columns no art ever touches (the row's background reference)
TOL = 4                                         # a pixel within TOL (luminance) of the row's clean colour is background
SHIFT = 6
GLYPHS = {'-': (0x364, 37, 42), 'S': (0x364, 46, 51), 'R': (0x364, 68, 73), 'C': (0x364, 75, 81),
          'H': (0x364, 83, 89), 'U': (0x36c, 49, 55), 'T': (0x36c, 56, 62), 'O': (0x368, 86, 94)}
GLYPH_ROWS = range(39, 50)                      # the row above the caps, caps 40..48, the row below
TEXT, DASH_GAP, LETTER_GAP = '-SHORTCUT', 3, 1
SIZE, CX, TOP = (52, 9), 38, 64                 # scaled size, centre column (the wordmark's), top row
COLOUR = {False: (222, 223, 222), True: (239, 239, 239)}   # "- SEARCH" on BROWSE, normal / pressed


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


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def label(app):
    """(coverage mask of TEXT scaled to SIZE (PIL 'F'), its width at the font's own size)"""
    gs = []
    for ch in TEXT:
        i, c0, c1 = GLYPHS[ch]
        w, h, px = image(app, i)
        fg = lum(COLOUR[False])
        rows = []
        for y in GLYPH_ROWS:
            bg = lum(to888(px[y * w + 8]))
            rows.append([max(0.0, min(1.0, (lum(to888(px[y * w + x])) - bg) / (fg - bg))) for x in range(c0, c1 + 1)])
        gs.append((c1 - c0 + 1, rows))
    gaps = [DASH_GAP] + [LETTER_GAP] * (len(gs) - 2)
    own = sum(w for w, _ in gs) + sum(gaps)
    cov = [[0.0] * own for _ in GLYPH_ROWS]
    x = 0
    for k, (w, rows) in enumerate(gs):
        for y in range(len(GLYPH_ROWS)):
            for c in range(w):
                cov[y][x + c] = max(cov[y][x + c], rows[y][c])
        x += w + (gaps[k] if k < len(gaps) else 0)
    m = Image.new('F', (own, len(GLYPH_ROWS)))
    m.putdata([a for row in cov for a in row])
    return m.resize(SIZE, Image.LANCZOS), own


def background(c, w):
    """(row, 4-px phase) -> the row's background colour there"""
    found = {}
    for y in range(Y0, Y1):
        ref = sum(lum(c[y * w + x]) for x in CLEAN) / len(CLEAN)
        for ph in range(4):
            near = [c[y * w + x] for x in range(X0, X1) if x % 4 == ph and abs(lum(c[y * w + x]) - ref) <= TOL]
            if near:
                found[y, ph] = Counter(near).most_common(1)[0][0]
    return {(y, ph): found[min((abs(yy - y), yy) for yy in range(Y0, Y1) if (yy, ph) in found)[1], ph]
            for y in range(Y0, Y1) for ph in range(4)}           # (a dense wordmark row: the nearest row's)


def button(app, i, mask):
    w, h, px = image(app, i)
    assert (w, h) == (W, H) and all(px[y * w + x] == KEY for y in range(h) for x in range(ART_W, w))
    c = [to888(v) if v != KEY else None for v in px]
    bg = background(c, w)
    out = list(c)
    for y in range(Y0, Y1):                     # the interior: background ...
        for x in range(X0, X1):
            out[y * w + x] = bg[y, x % 4]
    for y in range(Y0 + SHIFT, Y1):             # ... + the art (and its shadow), SHIFT rows up
        for x in range(X0, X1):
            d = [p - q for p, q in zip(c[y * w + x], bg[y, x % 4])]
            if max(map(abs, d)) > 2:
                out[(y - SHIFT) * w + x] = tuple(q + e for q, e in zip(bg[y - SHIFT, x % 4], d))
    fg, m = COLOUR[i in PRESSED], mask.load()
    left = CX - SIZE[0] // 2
    for yy in range(SIZE[1]):
        for xx in range(SIZE[0]):
            a = min(1.0, max(0.0, m[xx, yy]))
            if a > 0.02:
                j = (TOP + yy) * w + left + xx
                out[j] = tuple(q + (f - q) * a for q, f in zip(out[j], fg))
    return [KEY if v is None else (px[k] if v == c[k] else to565(v)) for k, v in enumerate(out)]


def compose(app):
    """{image id: 72 x 81 pixels} for the 4 rekordbox source button images of the 700 app `app`"""
    mask, own = label(app)
    left = CX - SIZE[0] // 2
    assert own > X1 - X0 and X0 < left and left + SIZE[0] < X1 and TOP + SIZE[1] <= Y1, "the label inside the button"
    return {i: button(app, i, mask) for i in IDS}
