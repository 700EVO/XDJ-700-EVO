#!/usr/bin/env python3
"""Art for the BEAT JUMP page (stage 2, build_range.py; the verifier recomputes it from here).

* pad64(p16, p4, p32, w, h): the "<< 64" / ">> 64" pad from the MK2's "16", "4" and "32" pads of the same position and
  state (build_mod.compose_pad output). The MK2 has no 64. The pad body's background repeats every 4 columns (the
  dither; cols 4..70 of the 80-px body, rows 24 on), the digits sit in rows 25..40: the "6" is the 16's second glyph,
  the "4" the 4's glyph, set at the 32's digit pitch (two 11-px glyphs, adjacent) and where the 32 stands. Every glyph
  pixel is moved as coverage (its distance from its own background towards the digit colour) and laid over the
  background at its new place, so the 4-column pattern stays right under the anti-aliased edges.
* page_button(app, tog, page): the CDJ-3000's page selector as the XDJ-700 draws it (the XDJ's font, no borders in the
  grey (selected) area, the same colours and corner radius as the HOT CUE / BEAT JUMP button): a 72 x 26 image (the
  body 68 px, cols 68..71 transparent, as the toggle below it), in the toggle art's own look: its 1-px border and
  anti-aliased corner cells, the selected half the toggle's solid light fill with black digits, the other half its dark
  gradient with its light grey text colour; "1" and "2" in the 700's own pad digit font (the beat loop pads' "1" and
  "2", read as coverage from their orange state: black digits on a solid orange).
"""
import struct

KEY = 0xf81f                                     # magenta: transparent
IMGDIR_700 = 0x08100000
B = 0x08000000


def rgb(v): return ((v >> 11 & 31) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31)
def lum(v): r, g, b = rgb(v); return 0.299 * r + 0.587 * g + 0.114 * b


def to565(c):
    r, g, b = (min(255, max(0, int(round(x)))) for x in c)
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def runs_of(cols):
    r = []
    for x in cols:
        if r and x == r[-1][1] + 1:
            r[-1][1] = x
        else:
            r.append([x, x])
    return r


# ---------------------------------------------------------------- the 64 pad
P_ROWS = range(24, 46)                          # the rows the digits can touch (they sit in 25..40)
P_COLS = range(8, 70)                           # the body columns the digits can touch


def _bg(p, w, x, y): return p[y * w + 4 + (x % 4)]    # the body's 4-column background pattern, from cols 4..7


def _ink_runs(p, w):
    return runs_of([x for x in P_COLS if any(p[y * w + x] != _bg(p, w, x, y) for y in P_ROWS)])


def pad64(p16, p4, p32, w, h):
    """the 64 pad's pixels (list of RGB565) from the 16, 4 and 32 pads (same position and state), each w x h"""
    for p in (p16, p4, p32):
        assert len(p) == w * h and w in (80, 104) and h == 63
        for y in P_ROWS:                        # the 4-column pattern holds left and right of the digits
            for x in list(range(4, 20)) + list(range(56, 67)):
                assert p[y * w + x] == p[y * w + x + 4], (x, y)
    r16, r4, r32 = _ink_runs(p16, w), _ink_runs(p4, w), _ink_runs(p32, w)
    assert len(r16) == 2 and len(r4) == 1 and len(r32) == 1, (r16, r4, r32)
    (a1, b1), (a6, b6) = r16
    (a4, b4), = r4
    (a32, b32), = r32
    w6, w4 = b6 - a6 + 1, b4 - a4 + 1
    x6 = a32                                    # the 32's two glyphs are adjacent 11-px glyphs: 6 where its 3 is
    x4 = max(a32 + w6, b32 - w4 + 1)            # the 4 where its 2 is (never overlapping the 6)
    out = list(p16)
    for y in P_ROWS:                            # erase "16"
        for x in range(a1, b6 + 1):
            out[y * w + x] = _bg(p16, w, x, y)

    def move(src, a, b, x0):
        """the glyph in src's columns a..b to out's columns x0.., as coverage over the background"""
        pix = [(src[y * w + x], _bg(src, w, x, y)) for y in P_ROWS for x in range(a, b + 1)]
        fg = max((s for s, g in pix), key=lambda s: abs(lum(s) - lum(pix[0][1])))     # the digit's colour
        fl = lum(fg)
        for y in P_ROWS:
            for x in range(a, b + 1):
                s, g = src[y * w + x], _bg(src, w, x, y)
                if s == g:
                    continue
                a_ = (lum(s) - lum(g)) / (fl - lum(g)) if fl != lum(g) else 1.0
                a_ = min(1.0, max(0.0, a_))
                d = _bg(p16, w, x0 + x - a, y)
                out[y * w + x0 + x - a] = to565([q + (p_ - q) * a_ for p_, q in zip(rgb(fg), rgb(d))])
    move(p16, a6, b6, x6)
    move(p4, a4, b4, x4)
    return out


# ---------------------------------------------------------------- the page button
# The button is centred above the HOT CUE / BEAT JUMP button, has its colours and corner radius, is only as high as its
# text needs and keeps the same distance to the toggle (so the room gained goes above it). The look is read from the toggle's own
# art (build_mod's composed MK2 toggle, BEAT JUMP selected): its 1-px border, the selected half's solid light fill
# with black text, the other half's dark blue-grey gradient with light grey text, and its anti-aliased corner cells.
PB_W, PB_H, PB_BODY = 72, 26, 68                # the image, its height (14-px digits, 6 px above and below), the body
PB_DIGIT_ART = {'1': 0x189, '2': 0x18f}         # the 700's beat loop pads "1" and "2", orange state (black on orange)
PB_DIGIT_ROWS = (19, 32)                        # their digit rows (14 px)
TOG_TOP, TOG_BOT = 4, 58                        # the composed toggle's body rows (its border rows); body cols 0..67


def _image(app, i):
    rec = IMGDIR_700 + i * 44
    w, h = struct.unpack_from('<HH', app, rec - B + 4)
    doff = struct.unpack_from('<I', app, rec - B + 32)[0]
    return w, h, struct.unpack_from('<%dH' % (w * h), app, IMGDIR_700 + doff - B)


def digit_glyph(app, ch):
    """the 700's pad digit as coverage rows (list of rows of 0..1), from its orange-state pad"""
    w, h, p = _image(app, PB_DIGIT_ART[ch])
    bg = p[10 * w + 10]
    y0, y1 = PB_DIGIT_ROWS
    cols = sorted({x for y in range(y0, y1 + 1) for x in range(4, 76) if p[y * w + x] != bg})
    assert cols and cols[-1] - cols[0] < 16 and all(p[y * w + x] == bg for y in range(4, 50) for x in (4, 75))
    bl = lum(bg)
    return [[min(1.0, max(0.0, 1 - lum(p[y * w + x]) / bl)) for x in range(cols[0], cols[-1] + 1)] for y in range(y0, y1 + 1)]


# ---------------------------------------------------------------- the GATE button
# Gated hot cues (CDJ-3000X style) are turned on / off with a "Gate" button when the PERFORM screen is in hot cue mode,
# in the same position and size as the beat jump's "1/2" button. The page button's frame (72 x 26, the 68-px body,
# the toggle's border and anti-aliased corner cells) in ONE state over the whole body: off = the toggle's dark gradient
# with its light grey text colour, on = lit, the toggle's solid light fill with black text (the page button's selected
# half; a toggle shows "on" by lighting the whole button). "GATE" in the 700's own
# top bar caption font (14 rows, the height of the pad digits): G, A, T from TAG LIST's caption, E from BROWSE's (the
# normal-state images 0x376 / 0x366, rows 20..33), read as coverage over their row pattern (columns 8.. repeat every 4)
# - the dark outline left out, as the pad digits have none; the letters at the A | G pitch of "TAG".
GB_FONT = {'TAG LIST': 0x376, 'BROWSE': 0x366}  # the top bar's normal-state caption images (55 rows)
GB_ROWS = (20, 33)                              # their caption rows (14)
# the letters: (image, first column, last column) - G, A, T of "TAG" (T and A kerned: T's bar ends in column 39, A's
# left foot starts in 40), E the last letter of "BROWSE"; their first and last columns hold ink (> GB_FAINT); the
# faint column between two source letters holds both letters' anti-aliased edges, so it is left out
GB_LETTERS = [(0x376, 52, 62, {}), (0x376, 40, 50, {}), (0x376, 30, 39, {39: (20, 21)}), (0x366, 93, 102, {})]   # G A T E
# (T's column 39 is its bar's end: rows 20..21 only - below them it holds the edge of A's left foot)
GB_FAINT, GB_GAP = 0.25, 1                      # blank columns between two letters (TAG's A | G, BROWSE's S | E)
def _bar_cov(app, iid):
    """coverage(x, y) of top bar image iid's caption: brighter than its row pattern (columns 8.. repeat every 4)"""
    w, h, p = _image(app, iid)
    assert h == 55 and w % 8 == 0
    pat = lambda x, y: p[y * w + 8 + (x - 8) % 4]
    def cov(x, y):
        s, g = p[y * w + x], pat(x, y)
        if s == g or lum(s) <= lum(g):
            return 0.0
        return min(1.0, (lum(s) - lum(g)) / (255 - lum(g)))
    return cov
def gate_glyphs(app):
    """the word GATE as coverage rows (14 rows)"""
    y0, y1 = GB_ROWS
    covs = {iid: _bar_cov(app, iid) for iid in GB_FONT.values()}
    colmax = lambda cov, x: max(cov(x, y) for y in range(y0, y1 + 1))
    word = []                                                   # columns: [coverage per row]
    for k, (iid, a, b, only) in enumerate(GB_LETTERS):
        cov = covs[iid]
        assert colmax(cov, a) > GB_FAINT and colmax(cov, b) > GB_FAINT, f"letter {k}: its first / last column empty"
        xs = range(a, b + 1)
        if k:
            word += [[0.0] * (y1 - y0 + 1)] * GB_GAP
        word += [[cov(x, y) if x not in only or only[x][0] <= y <= only[x][1] else 0.0 for y in range(y0, y1 + 1)]
                 for x in xs]
    while not any(word[0]):
        word.pop(0)
    while not any(word[-1]):
        word.pop()
    return [[c[y] for c in word] for y in range(y1 - y0 + 1)]
def gate_button(app, tog, on, H=PB_H):
    """(72, H, pixels) of the GATE button, off (on = False) or lit (on = True), in the page button's frame and the look
    of the toggle `tog` (as page_button)"""
    tw, th, tp = tog
    assert (tw, th) == (96, 63) and tp[TOG_TOP * tw + 34] == tp[44 * tw + 34] != KEY
    T = lambda x, y: tp[y * tw + x]
    border, light = T(34, TOG_TOP), T(34, 44)
    dark_top, dark_bot = rgb(T(34, TOG_TOP + 1)), rgb(T(34, 31))
    text_dark = max((T(x, y) for y in range(TOG_TOP + 2, 30) for x in range(2, 66)), key=lum)
    W, BW = PB_W, PB_BODY
    px = [KEY] * (W * H)
    for y in range(H):
        for x in range(BW):
            if (y < 2 or y >= H - 2) and (x < 2 or x >= BW - 2):
                top = y < 2                                                 # the corner cells, as page_button's
                if on:
                    sy = (TOG_BOT - y) if top else (TOG_BOT - (H - 1 - y))
                else:
                    sy = (TOG_TOP + y) if top else (TOG_TOP + (H - 1 - y))
                px[y * W + x] = T(x, sy)
            elif y in (0, H - 1) or x in (0, BW - 1):
                px[y * W + x] = border
            elif on:
                px[y * W + x] = light
            else:
                t = (y - 1) / max(1, H - 3)
                px[y * W + x] = to565([a + (b - a) * t for a, b in zip(dark_top, dark_bot)])
    g = gate_glyphs(app)
    gw, gh = len(g[0]), len(g)
    x0, y0 = 1 + (BW - 2 - gw) // 2, (H - gh) // 2
    fg = (0, 0, 0) if on else rgb(text_dark)
    for yy, row in enumerate(g):
        for xx, a in enumerate(row):
            if a > 0:
                i = (y0 + yy) * W + x0 + xx
                bgc = rgb(px[i])
                px[i] = to565([q + (p_ - q) * a for p_, q in zip(fg, bgc)])
    return W, H, px
def page_button(app, tog, page, H=PB_H):
    """(72, H, pixels) of the page selector showing page `page` (1 or 2) selected, in the look of the toggle `tog` =
    (w, h, pixels): build_mod.compose_toggle's BEAT JUMP-selected toggle (96 x 63, the body cols 0..67, rows 4..58,
    the selected light half below the dark half)"""
    assert page in (1, 2)
    tw, th, tp = tog
    assert (tw, th) == (96, 63) and tp[TOG_TOP * tw + 34] == tp[44 * tw + 34] != KEY
    T = lambda x, y: tp[y * tw + x]
    border = T(34, TOG_TOP)                                  # the 1-px border (also the selected half's fill)
    light = T(34, 44)
    dark_top, dark_bot = rgb(T(34, TOG_TOP + 1)), rgb(T(34, 31))      # the dark half: a slight vertical gradient
    text_dark = max((T(x, y) for y in range(TOG_TOP + 2, 30) for x in range(2, 66)), key=lum)   # its text colour
    W, BW = PB_W, PB_BODY
    px = [KEY] * (W * H)
    half = BW // 2                              # 34: the left half cols 0..33, the right 34..67
    for y in range(H):
        for x in range(BW):
            sel = (x < half) == (page == 1)
            if (y < 2 or y >= H - 2) and (x < 2 or x >= BW - 2):
                # a corner cell: the toggle's own anti-aliased corner pixels, the light half's from its bottom corners,
                # the dark half's from its top corners (mirrored vertically where the button's corner is on the other end)
                top = y < 2
                if sel:
                    sy = (TOG_BOT - y) if top else (TOG_BOT - (H - 1 - y))
                else:
                    sy = (TOG_TOP + y) if top else (TOG_TOP + (H - 1 - y))
                px[y * W + x] = T(x if x < 2 else x, sy)
            elif y in (0, H - 1) or x in (0, BW - 1):
                px[y * W + x] = border
            elif sel:
                px[y * W + x] = light
            else:
                t = (y - 1) / max(1, H - 3)
                px[y * W + x] = to565([a + (b - a) * t for a, b in zip(dark_top, dark_bot)])
    for ch, c0, c1 in (('1', 1, half - 1), ('2', half, BW - 2)):
        g = digit_glyph(app, ch)
        gw, gh = len(g[0]), len(g)
        x0 = c0 + (c1 - c0 + 1 - gw) // 2
        y0 = (H - gh) // 2
        sel = (ch == '1') == (page == 1)
        fg = (0, 0, 0) if sel else rgb(text_dark)
        for yy, row in enumerate(g):
            for xx, a in enumerate(row):
                if a > 0:
                    i = (y0 + yy) * W + x0 + xx
                    bgc = rgb(px[i])
                    px[i] = to565([q + (p_ - q) * a for p_, q in zip(fg, bgc)])
    return W, H, px
