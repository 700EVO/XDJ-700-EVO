"""ks_art.py : the KEY SHIFT images, cut from the stock XDJ-700's own images and the XDJ-1000MK2's system font (the
design of the approved mockup). Every picture is RGB565 (lists of 16-bit pixels); no screenshot is used.

* PERFORM in PERFORM mode: its own stock images (the Filter's default top bar keeps PERFORM stock); for a Combined built
  with FILTER_PERFORM=narrow, the Combined style at the stock width (lit bar on top, no minimize icon): the Filter
  project's nav_art.compose with PERFORM 140 wide (its own narrowing code, at the stock width).
* nav_art is the Filter project's own src/nav_art.py, loaded from there (a shim of lib/xdjtools). Used here: compose
  (the narrow PERFORM), rgb / pack (colours), LB / RB / P0 (the top bar art's caption area).
* TRANSPORT / KEY SHIFT: one block 140 x 44 like HOT CUE / BEAT JUMP: a light frame, the selected half light with dark
  text, the other half the MK2 toggle's dark gradient (MK2 image 610, column 1, its lower half) with grey text; captions
  in the top bar's 9-row secondary font ("- SEARCH", "- LINK INFO", "- UTILITY": BROWSE / INFO / MENU, rows 40..48),
  P = that font's R without its leg.
* node 8's two images per kind: PERFORM + 3 black rows + the toggle (102 rows, screen y 10..111), and in the KEY SHIFT
  view the same continued in black down to screen y 236 (227 rows): it covers the right column's CUE / LOOP CALL label,
  its arrows and its line (an image hides what is behind it).
* SHIFT label (node 145, 96 x 63): "SHIFT" in the stock PERFORM row labels' own face (8 rows, 2 px stems, (106, 133,
  156) with its darker edge pixels, not the top bar's 9-row secondary font) on HOT CUE's
  text rows and right edge, and HOT CUE's connector line (700 image 0x170, columns 64..95). The face's letters exist
  only in 0x170 (HOT CUE), 0x16d (BEAT JUMP), 0x16e (BEAT LOOP) and 0x16f (CUE/LOOP CALL): H and T are HOT CUE's own
  pixels, F is HOT CUE's E without its bottom bar, I is H's left stem; no row label has an S, so S is HOT CUE's C for
  its upper bowl and the same C turned half round for its lower bowl, with the middle stroke of the S of "SINGLE"
  (0x281, the same 8-row size and stem) in the label palette (row_label_glyphs).
* MASTER TEMPO (72 x 53, MEMORY - DELETE's place): REV's art (0x165 off, 0x166 off + pressed, 0x163 on, 0x164 on +
  pressed: off = dark bar, on = QUANTIZE's red look), "REV" removed, MASTER / TEMPO on VINYL BRAKE's two caption lines
  in the info bar buttons' font (MASTER from the MASTER button 0x37c, P from SLIP 0x380, O from MEMORY 0x118).
* the key shift row (504 x 63, the hot cue row; CDJ-3000 layout in the 700's style): '-' button 109 (key one semitone
  down, light tab with the minus), 12 level bars, RESET block 107 (current key | light field with the shift | grey
  strip with RESET in the button font), 12 bars, '+' button 109 (light tab, key one up). Plain buttons = the CALL
  button's art (0x111 normal / 0x112 pressed, 63 rows: the hot cue pads' height), caption removed, widened.
  The base row (normal) and the three pressed pieces are stored; the key names, the shift and the lit bars are drawn
  at run time (render_row here = the model of the SH-4 renderer, same integer arithmetic).
* MK2 system font: the MK2 app's Latin table + font 0 (2 bits per pixel), fixed edge colours (white on dark 255 / 197 /
  131, black on light 0 / 90 / 180), ink-centred in a box; the minus = the '+' glyph's bar."""
import struct
import os
import importlib.util

NAV_ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'XDJ700 Filter', 'src',
                                        'nav_art.py'))
_spec = importlib.util.spec_from_file_location('nav_art', NAV_ART)
nav_art = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nav_art)

B, IMGDIR, IMGDIR_MK2 = 0x08000000, 0x08100000, 0x08120000
KEY = 0xf81f
LIGHT, LABEL = (156, 170, 172), (107, 134, 156)
BARDIM, BARLIT = (41, 56, 74), (0, 132, 255)
STRIP_COL = (82, 93, 106)
ON_DARK = {3: (255, 255, 255), 2: (197, 198, 197), 1: (131, 133, 131)}
ON_LIGHT = {3: (0, 0, 0), 2: (90, 89, 90), 1: (180, 182, 189)}
# the row's text is blended with what is under it (the MK2's fixed edge colours look rough on the light
# field): level v -> coverage A[v] / 256, from the MK2's own edge colours (white on black 131 / 197, black on white
# 255 - 180 / 255 - 90); {ink r, g, b (RGB565 fields), a1, a2, a3}, the SH-4 renderer's table
PAL_WHITE = (31, 63, 31, 131, 197, 256)
PAL_BLACK = (0, 0, 0, 75, 165, 256)
INK_ON, INK_OFF = (16, 22, 28), (150, 160, 170)              # the toggle's captions (selected / not)
# geometry (row-local; the row's node sits at screen x 116, y 232)
ROW_W, ROW_H = 504, 63
WB, WR, GAP, TW = 109, 105, 89, 34       # (RESET 105, every space beside the bars 4 px)
XL, XR, XP = 0, WB + GAP, WB + GAP + WR + GAP                # 0, 197, 392
BAR_W, BAR_P, BAR_H = 4, 7, 30
SPAN = 12 * BAR_P - (BAR_P - BAR_W)
LBX0, RBX0, BARY = XL + WB + (GAP - SPAN) // 2, XR + WR + (GAP - SPAN) // 2, ROW_H // 2 - BAR_H // 2
# the RESET block: sharp corners; the grey RESET strip up to the border (x 1..104, y 45..61), the
# light field (shift) up to the top and right border and down to the strip (x 55..104, y 1..44); the key at its left
# (its text box ends at row 43 as before, so the shift's digits keep their place)
FIELD_X0, PAD = WR // 2 + 2, 1                        # (inside the 1 px border)
STRIP_Y0, STRIP_Y1 = 45, ROW_H - 1 - PAD               # 45..61
FIELD_Y1 = STRIP_Y0 - 2                                # 43
# text boxes (x0, y0, x1, y1), exclusive ends as mk2font.draw
BOX_LO = (XL + 2, 2, XL + WB - TW - 12, ROW_H - 3)
BOX_HI = (XP + TW + 12, 2, XP + WB - 2, ROW_H - 3)
BOX_CUR = (XR + PAD, PAD, XR + FIELD_X0, FIELD_Y1 + 1)
BOX_SH = (XR + FIELD_X0, PAD, XR + WR - PAD, FIELD_Y1 + 1)
TOG_W, TOG_H = 140, 44
N8_W, N8_HT, N8_HK = 144, 102, 227                           # node 8: TRANSPORT / KEY SHIFT image heights
MT_W, MT_H = 72, 53
LBL_W, LBL_H = 96, 63


def rgb(v):
    return tuple(nav_art.rgb(v))


def pack(c):
    return nav_art.pack(c)


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


class Pic:
    def __init__(self, w, h, px=None, fill=(0, 0, 0)):
        self.w, self.h = w, h
        self.px = list(px) if px is not None else [fill] * (w * h)

    def get(self, x, y):
        return self.px[y * self.w + x]

    def put(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y * self.w + x] = c

    def rect(self, x0, y0, x1, y1, c):               # inclusive, as PIL's rectangle
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.put(x, y, c)

    def paste(self, o, x, y):
        for yy in range(o.h):
            for xx in range(o.w):
                v = o.px[yy * o.w + xx]
                if v is not None:
                    self.put(x + xx, y + yy, v)

    def crop(self, x0, y0, x1, y1):                  # exclusive
        return Pic(x1 - x0, y1 - y0, [self.get(x, y) for y in range(y0, y1) for x in range(x0, x1)])

    def r565(self):
        return [KEY if v is None else pack(v) for v in self.px]


def load(app, i, dirbase=IMGDIR):
    r = dirbase + 44 * i - B
    w, h = struct.unpack_from('<HH', app, r + 4)
    assert app[r + 24] == 2, f"image {i:#x}: not RGB565"
    off = dirbase + struct.unpack_from('<I', app, r + 32)[0] - B
    raw = struct.unpack_from(f'<{w * h}H', app, off)
    return Pic(w, h, [None if v == KEY else rgb(v) for v in raw])


# ---------------------------------------------------------------- glyphs as coverage masks (cut from button images)
def coverage(p, rows, cols, bg, full=245.0):
    """rows x cols of coverage 0..1: (lum - lum(bg(x, y))) / (full - lum(bg)), bg = the background colour there"""
    out = []
    for y in rows:
        out.append([max(0.0, min(1.0, (lum(p.get(x, y)) - lum(bg(x, y))) / max(1.0, full - lum(bg(x, y)))))
                    for x in cols])
    return out


def pattern_bg(p, p0):
    """the button's own row pattern: 4 columns from p0 repeat (the 700's dithered button backgrounds)"""
    return lambda x, y: p.get(p0 + (x - p0) % 4, y)


def split(m, thr):
    w = len(m[0])
    blank = [max(r[j] for r in m) < thr for j in range(w)]
    out, j = [], 0
    while j < w:
        if blank[j]:
            j += 1
            continue
        k = j
        while k < w and not blank[k]:
            k += 1
        out.append([r[j:k] for r in m])
        j = k
    return out


def split_n(m, n, thr=0.12):
    """n letters: `split` at a low threshold (each letter keeps its faint edge columns), then the widest part cut at
    its faintest inner column (touching letters share an anti-aliased column: it goes with the left one) until n"""
    ls = split(m, thr)
    while len(ls) < n:
        k = max(range(len(ls)), key=lambda i: len(ls[i][0]))
        part = ls[k]
        w = len(part[0])
        j = min(range(2, w - 2), key=lambda c: sum(r[c] for r in part))
        ls[k:k + 1] = [[r[:j + 1] for r in part], [r[j + 1:] for r in part]]
    assert len(ls) == n, (len(ls), n)
    return ls


def bands(m, thr=0.25):
    """the row bands with ink: [(first, last)]"""
    ink = [max(r) > thr for r in m]
    out, y = [], 0
    while y < len(ink):
        if not ink[y]:
            y += 1
            continue
        k = y
        while k < len(ink) and ink[k]:
            k += 1
        out.append((y, k - 1))
        y = k
    return out


def join(ls, gap=1, space=3):
    h = max(len(l) for l in ls if l is not None)
    w = sum(space if l is None else len(l[0]) for l in ls) + gap * (len(ls) - 1)
    m = [[0.0] * w for _ in range(h)]
    x = 0
    for l in ls:
        if l is None:
            x += space + gap
            continue
        for yy, r in enumerate(l):
            for j, v in enumerate(r):
                m[yy][x + j] = v
        x += len(l[0]) + gap
    return m


def stamp(p, mask, x, y, colour):
    for yy, r in enumerate(mask):
        for xx, a in enumerate(r):
            if a > 0.02 and 0 <= x + xx < p.w and 0 <= y + yy < p.h:
                b = p.get(x + xx, y + yy)
                p.put(x + xx, y + yy, tuple(round(b[i] * (1 - a) + colour[i] * a) for i in range(3)))


def stamp_centred(p, mask, box, colour):
    x0, y0, x1, y1 = box
    stamp(p, mask, round((x0 + x1 - len(mask[0])) / 2), round((y0 + y1 - len(mask)) / 2), colour)


class Fonts:
    """the 700's secondary font (9 rows) and its info bar button font (11 rows), letter masks"""

    def __init__(self, app):
        self.app = app
        self.sec = {}
        sec_rows = range(40, 49)
        for iid, chars, thr in ((0x366, "-SEARCH", 0.6), (0x36a, "-LINKI.NFO", 0.45), (0x36e, "-UTILI.TY", 0.45)):
            p = load(app, iid)
            m = coverage(p, sec_rows, range(nav_art.LB, 134 - nav_art.RB - 3), pattern_bg(p, nav_art.P0))
            ls = split(m, thr)
            chars = chars.replace('.', '')
            want = list(chars) if iid != 0x36e else ['-', 'U', 'T', 'I', 'L', 'I', 'TY']
            assert len(ls) == len(want), f"{iid:#x}: {len(ls)} letters for {want}: {[len(l[0]) for l in ls]}"
            for c, l in zip(want, ls):
                self.sec.setdefault(c, l)
        self.sec['Y'] = [r[-7:] for r in self.sec['TY']]                # T and Y touch in UTILITY
        r = self.sec['R']
        widths = [sum(1 for v in row if v > 0.4) for row in r]
        full = max(widths)
        close = max(yy for yy in range(1, int(len(r) * 0.7) + 1) if widths[yy] >= full - 1)
        self.sec['P'] = [row[:] if yy <= close else [v if j < 2 else 0.0 for j, v in enumerate(row)]
                         for yy, row in enumerate(r)]
        # the info bar buttons' font: MASTER (0x37c), SLIP (0x380), MEMORY (0x118, its first line); their rows repeat a
        # 4-column pattern at columns 60..63 (clear of every caption)
        self.btn = {}

        def word(iid, n, band=0):
            p = load(app, iid)
            m = coverage(p, range(p.h), range(3, 60), pattern_bg(p, 60), 250.0)
            y0, y1 = bands(m)[band]
            m = m[y0:y1 + 1]
            cols = [j for j in range(len(m[0])) if max(r[j] for r in m) > 0.12]
            m = [r[cols[0]:cols[-1] + 1] for r in m]
            return m, split_n(m, n)
        self.master, ma = word(0x37c, 6)
        _, sl = word(0x380, 4)
        _, me = word(0x118, 6)
        for c, l in zip("MASTER", ma):
            self.btn.setdefault(c, l)
        self.btn['P'], self.btn['O'] = sl[3], me[3]
        assert len(set(len(l) for l in self.btn.values())) == 1, "button font letters of one height"

    def sec_word(self, s):
        return join([None if c == ' ' else self.sec[c] for c in s])

    def btn_word(self, s):
        return join([self.btn[c] for c in s])


# ---------------------------------------------------------------- the PERFORM row labels' face
ROWLBL_IMG, ROWLBL_ROWS = 0x170, (27, 34)                   # HOT CUE: its text rows (screen y 259..266 at node 145)
ROWLBL_CUTS = {'H': (14, 19), 'T': (28, 34), 'E': (52, 57), 'C': (37, 43)}   # HOT CUE's letters (columns, inclusive)
SINGLE_IMG, SINGLE_S, SINGLE_SPINE = 0x281, (3, 9), (6, 7)  # "SINGLE": its S (columns) and the S's middle rows


def row_label_glyphs(app):
    """{letter: rows of RGB / None} for S, H, I, F, T in the row labels' face, from the stock 700's own images; every
    pixel one of HOT CUE's text colours (the face's palette: the label colour and its darker edge steps)"""
    src = load(app, ROWLBL_IMG)
    y0, y1 = ROWLBL_ROWS
    ink_rows = sorted({y for y in range(src.h) for x in range(64) if src.get(x, y) is not None})
    assert (ink_rows[0], ink_rows[-1]) == (y0, y1), f"{ROWLBL_IMG:#x}: text rows {ink_rows}"
    pal = sorted({src.get(x, y) for y in range(y0, y1 + 1) for x in range(64)} - {None}, key=lambda c: c[1])
    full = pal[-1]
    assert full == (107, 134, 156) == LABEL and len(pal) == 14, f"{ROWLBL_IMG:#x}: the label palette {pal}"

    def cut(x0, x1):
        assert all(src.get(x, y) is None for y in range(y0, y1 + 1) for x in (x0 - 1, x1 + 1) if x not in (27, 44)), \
            f"{ROWLBL_IMG:#x}: columns {x0}..{x1} are not one letter"
        return [[src.get(x, y) for x in range(x0, x1 + 1)] for y in range(y0, y1 + 1)]
    g = {c: cut(*xs) for c, xs in ROWLBL_CUTS.items()}
    H, T, E, C = g['H'], g['T'], g['E'], g['C']
    edge = H[0][1]
    assert all(r[0] == full and r[-1] == full for r in H) and all(r[3] == full for r in T) and \
        all(r[0] == full for r in E) and [all(v == full for v in E[y][:5]) for y in (0, 4, 7)] == [True] * 3 and \
        E[5][1:] == [edge] + [None] * 4 and all(E[5][0] == r[0] for r in E), "H / T / E: the face's shapes"
    out = {'H': H, 'T': T, 'I': [[full, edge] for _ in range(8)]}                 # I: H's left stem
    out['F'] = [r[:] for r in E[:5]] + [[full, edge] + [None] * 4 for _ in range(3)]   # F: E without its bottom bar
    sg = load(app, SINGLE_IMG)
    sx0, sx1 = SINGLE_S
    assert (sg.w, sg.h) == (48, 14) and all(sg.get(x, y) is None for y in range(sg.h) for x in (sx0 - 1, sx1 + 1)), \
        f"{SINGLE_IMG:#x}: SINGLE's S at columns {sx0}..{sx1}"
    gmax = max(sg.get(x, y)[1] for y in range(sg.h) for x in range(sg.w) if sg.get(x, y) is not None)

    def level(v):                      # SINGLE's coverage (white face) -> the label palette entry nearest to it
        if v is None:
            return None
        return min(pal, key=lambda c: abs(c[1] / full[1] - v[1] / gmax))
    spine = [[level(sg.get(x, y)) for x in range(sx0, sx1 + 1)] for y in SINGLE_SPINE]
    assert len(C[0]) == len(spine[0]) == 7
    out['S'] = [r[:] for r in C[:3]] + spine + [list(reversed(C[y])) for y in (2, 1, 0)]  # C's bowl, its turn, C turned
    return out


def row_label_word(glyphs, s, gap=1):
    """the word's rows (RGB / None), one empty column between letters (HOT CUE's H | O, U | E)"""
    rows = [[] for _ in range(8)]
    for k, ch in enumerate(s):
        for y in range(8):
            rows[y] += ([None] * gap if k else []) + glyphs[ch][y]
    return rows


# ---------------------------------------------------------------- the MK2 system font
class MK2Font:
    def __init__(self, mk2):
        DM = 0x13bc6bc8 - 0x095f0a40
        self.tab = mk2[0x13ba0560 - DM - B:0x13ba0560 - DM - B + 0x800]
        self.f0 = mk2[0x0961232c - B:0x0961232c - B + 0x1378e]

    def glyph(self, ch):
        if ch == '-':                                # U+2212: the '+' glyph's bar
            return self.minus()
        if ch == '~':                                # (our code for the plus-minus sign)
            ch = '±'
        w, off = struct.unpack_from('<II', self.tab, 8 * ord(ch))
        rows = []
        for y in range(28):
            row = []
            for x in range(w):
                i = off + 7 * y + x // 4
                byte = self.f0[i] if i < len(self.f0) else 0
                row.append(byte >> (6 - 2 * (x % 4)) & 3)
            rows.append(row)
        return w, rows

    def minus(self):
        w, rows = self.glyph('+')
        widths = [sum(1 for v in r if v) for r in rows]
        full = max(widths)
        bar = [y for y in range(len(rows)) if widths[y] >= full - 2]
        xs = [x for x in range(w) if any(rows[y][x] for y in bar)]
        core = [y for y in bar if all(rows[y][x] == 3 for x in xs)]
        out = [[0] * w for _ in rows]
        for y in bar:
            lvl = 3 if y in core else max(v for x, v in enumerate(rows[y]) if x in xs and rows[core[0]][x] == 3 and v != 3)
            for x in xs:
                out[y][x] = lvl
        return w, out


CHARS = "ABCDEFGbm#0123456789+-~"


def glyph_table(font):
    """{char: (w, ix0, ix1, iy0, iy1, rows)} for the run-time renderer (ink box over the glyph's own levels)"""
    out = {}
    for c in CHARS:
        w, rows = font.glyph(c)
        ys = [y for y, r in enumerate(rows) if any(r)]
        xs = [x for x in range(w) if any(r[x] for r in rows)]
        assert ys and xs, c
        out[c] = (w, xs[0], xs[-1], ys[0], ys[-1], rows)
    return out


def text_origin(g, s, box):
    """(ox, oy, ink box) of s centred by its ink in box, as the SH-4 renderer computes it (integer: floor((a + 1) / 2))"""
    x, ix0, ix1, iy0, iy1 = 0, None, 0, 99, -1
    for k, c in enumerate(s):
        w, a0, a1, b0, b1, _ = g[c]
        if k == 0:
            ix0 = a0
        ix1 = x + a1
        iy0, iy1 = min(iy0, b0), max(iy1, b1)
        x += w
    x0, y0, x1, y1 = box
    ox = (x0 + x1 - (ix1 - ix0 + 1) + 1) // 2 - ix0
    oy = (y0 + y1 - (iy1 - iy0 + 1) + 1) // 2 - iy0
    return ox, oy


def blend565(px, pal, v):
    """the SH-4 renderer's blend: each RGB565 field c -> c + ((ink - c) * a >> 8), a = pal[2 + v]"""
    a = pal[2 + v]
    r, g_, b = px >> 11, px >> 5 & 63, px & 31
    r += ((pal[0] - r) * a) >> 8
    g_ += ((pal[1] - g_) * a) >> 8
    b += ((pal[2] - b) * a) >> 8
    return r << 11 | g_ << 5 | b


def draw_text565(buf, W, g, s, box, pal):
    """s into an RGB565 buffer W wide (the model of ks_text)"""
    ox, oy = text_origin(g, s, box)
    x = ox
    for c in s:
        w, _, _, b0, b1, rows = g[c]
        for y in range(b0, b1 + 1):
            for j in range(w):
                v = rows[y][j]
                if v:
                    k = (oy + y) * W + x + j
                    buf[k] = blend565(buf[k], pal, v)
        x += w


def draw_text(p, g, s, box, pal):
    """the same on a Pic (through RGB565, as on the deck)"""
    buf = [pack(c) for c in p.px]
    draw_text565(buf, p.w, g, s, box, pal)
    p.px = [rgb(v) for v in buf]


# ---------------------------------------------------------------- the pieces
def caption_free(p, y0, y1, x0, x1, p0=60):
    """p with the rectangle (inclusive) back to its row pattern (4 columns from p0)"""
    q = Pic(p.w, p.h, p.px)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            q.put(x, y, p.get(p0 + (x - p0) % 4, y))
    return q


def ink_box(p, p0=60, thr=8.0, x0=3, x1=None):
    """the caption's box: pixels that differ from their row pattern (4 columns from p0) by more than thr in luminance,
    between columns x0 .. x1 (inclusive) and rows 12 .. h - 6 (clear of the indicator bar and the borders)"""
    x1 = x1 if x1 is not None else p0 - 1
    pts = [(x, y) for y in range(12, p.h - 5) for x in range(x0, x1 + 1)
           if p.get(x, y) is not None and abs(lum(p.get(x, y)) - lum(p.get(p0 + (x - p0) % 4, y))) > thr]
    xs, ys = [a for a, _ in pts], [b for _, b in pts]
    return min(xs), min(ys), max(xs), max(ys)


def plain(app, w, pressed, round_=True):
    """the CALL button (no indicator bar, 63 rows) without its caption, w wide, its border at columns 0 and w - 1
    (the art's own black column 0 left out): round_ = its rounded right edge (3 columns) on both sides, else its
    square left edge on both sides ('-' / '+' have round corners, RESET sharp ones); the row pattern
    between"""
    p = load(app, 0x112 if pressed else 0x111)
    vis = max(x for y in range(p.h) for x in range(p.w) if p.get(x, y) is not None)      # 77: its right border
    assert all(p.get(0, y) == (0, 0, 0) for y in range(p.h)), "the CALL art's black column 0"
    bx0, by0, bx1, by1 = ink_box(p, 60, x1=59)
    p = caption_free(p, by0 - 1, by1 + 1, bx0 - 1, bx1 + 1)
    edge = (lambda k, y: p.get(vis - k, y)) if round_ else (lambda k, y: p.get(1 + k, y))   # k = 0 at the border
    out = Pic(w, p.h)
    for y in range(p.h):
        for x in range(w):
            if x < 3:
                v = edge(x, y)
            elif x >= w - 3:
                v = edge(w - 1 - x, y)
            else:
                v = p.get(60 + (x - 60) % 4, y)
            out.put(x, y, v if v is not None else (0, 0, 0))
    return out


def tab(p, left, ss=8):
    """the light tab of the '-' (right side, pointing left) / '+' (its mirror image) button: rows 1 .. h - 2 (up to
    the button's light border row), its point anti-aliased (the polygon's coverage, ss x ss samples
    per pixel, blended over the button)"""
    bw, bh = p.w, p.h
    y0, y1 = 1.0, bh - 1.0
    ym = (y0 + y1) / 2

    def inside(x, y):                                # the '-' button's tab: x in [edge(y), bw - 1)
        if not (y0 <= y < y1):
            return False
        t = abs(y - ym) / (ym - y0)
        e = bw - TW - 12 * (1 - t)
        return e <= x < bw - 1
    for y in range(1, bh - 1):
        for x in range(bw):
            xm = x if left else bw - 1 - x           # the '+' tab: mirrored (pixel x <-> bw - 1 - x)
            n = sum(inside(xm + (i + 0.5) / ss, y + (j + 0.5) / ss) for i in range(ss) for j in range(ss))
            if n:
                a = n / (ss * ss)
                b = p.get(x, y)
                p.put(x, y, tuple(round(b[k] * (1 - a) + LIGHT[k] * a) for k in range(3)))


class Art:
    def __init__(self, app, mk2):
        self.app, self.mk2 = app, mk2
        self.fonts = Fonts(app)
        self.font = MK2Font(mk2)
        self.g = glyph_table(self.font)

    # -- node 8: PERFORM + the toggle
    def perform(self, stock=True):
        """PERFORM in PERFORM mode, kinds 0..3 (144 x 55): stock = its own stock images 0x370..0x373 (the Filter's
        default layout keeps PERFORM completely stock: width, expand / collapse icon); else the
        Filter's style at the stock width (lit bar on top, no icon: nav_art.compose with PERFORM 140)"""
        if stock:
            res = []
            for kind in range(4):
                p = load(self.app, 0x370 + kind)
                assert (p.w, p.h) == (N8_W, 55)
                res.append(p)
            return res
        out, _ = nav_art.compose(self.app, {'BROWSE': 126, 'INFO': 126, 'MENU': 126, 'TAG LIST': 126, 'PERFORM': 140},
                                 0, 64)
        res = []
        for kind in range(4):
            W, px = out[('PERFORM', kind)]
            assert W == N8_W and len(px) == W * 55
            res.append(Pic(W, 55, [rgb(v) for v in px]))
        return res

    def toggle(self, sel):
        """the MK2's HOT CUE / BEAT JUMP toggle art itself (610: upper half selected, 613: lower half selected, the
        selected half's light fill up to the block's edge), 68 -> 140 columns (its 3 edge columns each side, its plain
        column 3 between) and 55 -> 44 rows (each half resampled), captions removed; 613 with 610's rounded corners
        (mirrored top <-> bottom: a light half's corners for the light half, a dark one's for the dark one);
        TRANSPORT / KEY SHIFT in the secondary font"""
        top = load(self.mk2, 610, IMGDIR_MK2)
        src = top if sel == 0 else load(self.mk2, 613, IMGDIR_MK2)
        VW = 68                                        # its visible width (columns 68..71: the connector's gutter)
        H2 = TOG_H // 2
        if sel == 0:                                   # light rows 0..26, dark 27..52, its bottom line 54 (row 53, a
            rows = [round(y * 26 / (H2 - 1)) for y in range(H2)] + \
                   [27 + round(y * 25 / (H2 - 2)) for y in range(H2 - 1)] + [54]   # lighter body row, left out: the
            # bottom edge 1 px as the sides)
        else:                                          # dark rows 0..27 (its frame row 0 included), light 28..54
            rows = [round(y * 27 / (H2 - 1)) for y in range(H2)] + \
                   [28 + round(y * 26 / (H2 - 1)) for y in range(H2)]
        t = Pic(TOG_W, TOG_H)
        for y in range(TOG_H):
            for x in range(TOG_W):
                sx = x if x < 3 else (VW - TOG_W + x if x >= TOG_W - 3 else 3)
                v = src.get(sx, rows[y])
                t.put(x, y, v if v is not None else (0, 0, 0))
        if sel == 1:                                   # 610's corners, mirrored vertically
            for cy, sy in ((0, top.h - 1), (TOG_H - 1, 0)):
                d = 1 if cy == 0 else -1
                sd = -d
                for k in range(3):
                    for x in list(range(3)) + list(range(TOG_W - 3, TOG_W)):
                        sx = x if x < 3 else VW - TOG_W + x
                        if (x if x < 3 else TOG_W - 1 - x) + k < 3:
                            v = top.get(sx, sy + sd * k)
                            t.put(x, cy + d * k, v if v is not None else (0, 0, 0))
        for i, (txt, on) in enumerate(zip(("TRANSPORT", "KEY SHIFT"), (sel == 0, sel == 1))):
            stamp_centred(t, self.fonts.sec_word(txt), (0, i * H2, TOG_W, (i + 1) * H2), INK_ON if on else INK_OFF)
        return t

    def toggle_block(self, view):
        """node 8's rows under PERFORM: 3 black rows, the toggle (view selected), black right of it"""
        p = Pic(N8_W, N8_HT - 55)
        p.paste(self.toggle(view), 0, 3)
        return p

    # (build_keyshift.py stores PERFORM, the toggle block and the black rest as separate streams (perform() +
    #  toggle_block()), not as one node 8 picture.)

    def label(self):
        src = load(self.app, 0x170)
        p = Pic(LBL_W, LBL_H)
        for y in range(LBL_H):
            for x in range(64, LBL_W):
                v = src.get(x, y)
                if v is not None:
                    p.put(x, y, v)
        # "SHIFT" in the row labels' own face, on HOT CUE's text rows, ending at its right edge
        txt = [x for x in range(0, 64) for y in range(LBL_H) if src.get(x, y) is not None]
        word = row_label_word(row_label_glyphs(self.app), "SHIFT")
        x0, y0 = max(txt) + 1 - len(word[0]), ROWLBL_ROWS[0]
        for yy, r in enumerate(word):
            for xx, v in enumerate(r):
                if v is not None:
                    p.put(x0 + xx, y0 + yy, v)
        return p

    def mt(self):
        """[off, off + pressed, on, on + pressed]"""
        vb = load(self.app, 0x38c)
        vm = coverage(vb, range(vb.h), range(3, 60), pattern_bg(vb, 60), 250.0)
        (l1, _), (l2, _) = bands(vm)[:2]
        out = []
        for iid in (0x165, 0x166, 0x163, 0x164):
            p = load(self.app, iid)
            x0, y0, x1, y1 = ink_box(p, 60, x1=59)
            p = caption_free(p, y0 - 1, y1 + 1, x0 - 1, x1 + 1)
            vis = max(x for y in range(p.h) for x in range(p.w) if p.get(x, y) is not None) + 1
            q = Pic(MT_W, MT_H, [v if v is not None else (0, 0, 0) for v in p.px])
            for word, top in ((self.fonts.master, l1), (self.fonts.btn_word("TEMPO"), l2)):
                stamp(q, word, (vis - len(word[0])) // 2, top, (255, 255, 255))
            out.append(q)
        return out

    def row_piece(self, which, pressed):
        if which == 'reset':
            r = plain(self.app, WR, pressed, round_=False)
            r.rect(FIELD_X0, PAD, WR - 1 - PAD, STRIP_Y0 - 1, LIGHT)   # (no dark row between the field and the strip)
            r.rect(PAD, STRIP_Y0, WR - 1 - PAD, STRIP_Y1, STRIP_COL)
            stamp_centred(r, self.fonts.btn_word("RESET"), (PAD, STRIP_Y0, WR - PAD, STRIP_Y1 + 1), (255, 255, 255))
            return r
        b = plain(self.app, WB, pressed)
        tab(b, which == 'minus')
        if which == 'minus':
            draw_text(b, self.g, '-', (WB - TW, 2, WB - 2, ROW_H - 3), PAL_BLACK)
        else:
            draw_text(b, self.g, '+', (2, 2, TW, ROW_H - 3), PAL_BLACK)
        return b

    def row_base(self):
        p = Pic(ROW_W, ROW_H)
        p.paste(self.row_piece('minus', False), XL, 0)
        p.paste(self.row_piece('reset', False), XR, 0)
        p.paste(self.row_piece('plus', False), XP, 0)
        for i in range(12):
            p.rect(LBX0 + i * BAR_P, BARY, LBX0 + i * BAR_P + BAR_W - 1, BARY + BAR_H - 1, BARDIM)
            p.rect(RBX0 + i * BAR_P, BARY, RBX0 + i * BAR_P + BAR_W - 1, BARY + BAR_H - 1, BARDIM)
        return p


# ---------------------------------------------------------------- key names (the model of the run-time code)
CLASSIC_MAJ = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# (the spelling of the MK2's own key list, as the Filter's BPM KEY page: Dbm, Ebm, Abm, Bbm, F#m; Db, Eb, F#, Ab, Bb)
CLASSIC_MIN = ["Cm", "Dbm", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "Abm", "Am", "Bbm", "Bm"]
# Camelot numbers per pitch class (C = 0): major nB, minor nA
CAM_MAJ = [8, 3, 10, 5, 12, 7, 2, 9, 4, 11, 6, 1]
CAM_MIN = [5, 12, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10]


def key_name(note, minor, fmt):
    note %= 12
    if fmt == 0:
        return (CLASSIC_MIN if minor else CLASSIC_MAJ)[note]
    return f"{(CAM_MIN if minor else CAM_MAJ)[note]}{'A' if minor else 'B'}"


def shift_text(n):
    return "~0" if n == 0 else ("+%d" % n if n > 0 else "-%d" % -n)


def render_row565(base565, pieces565, shift, pressed, key, g):
    """the model of the SH-4 row renderer, RGB565: the base + the pressed piece + the lit bars + the texts;
    key = (note, minor, fmt) or None; pressed 0 none, 1 '-', 2 RESET, 3 '+'"""
    buf = list(base565)
    if pressed in (1, 2, 3):
        pw, ppx = pieces565[pressed - 1]
        x0 = (XL, XR, XP)[pressed - 1]
        for y in range(ROW_H):
            buf[y * ROW_W + x0:y * ROW_W + x0 + pw] = ppx[y * pw:(y + 1) * pw]
    lit = pack(BARLIT)
    for i in range(12):
        for cond, x in ((shift <= -(i + 1), LBX0 + (11 - i) * BAR_P), (shift >= i + 1, RBX0 + i * BAR_P)):
            if cond:
                for y in range(BARY, BARY + BAR_H):
                    for xx in range(x, x + BAR_W):
                        buf[y * ROW_W + xx] = lit
    if key is not None:
        note, minor, fmt = key
        draw_text565(buf, ROW_W, g, key_name(note + shift - 1, minor, fmt), BOX_LO, PAL_WHITE)
        draw_text565(buf, ROW_W, g, key_name(note + shift, minor, fmt), BOX_CUR, PAL_WHITE)
        draw_text565(buf, ROW_W, g, key_name(note + shift + 1, minor, fmt), BOX_HI, PAL_WHITE)
    draw_text565(buf, ROW_W, g, shift_text(shift), BOX_SH, PAL_BLACK)
    return buf


def render_row(art, base, pieces, shift, pressed, key):
    """render_row565 on Pics (previews)"""
    buf = render_row565(base.r565(), [(q.w, q.r565()) for q in pieces], shift, pressed, key, art.g)
    return Pic(ROW_W, ROW_H, [rgb(v) for v in buf])
