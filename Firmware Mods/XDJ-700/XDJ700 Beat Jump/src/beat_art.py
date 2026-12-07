"""beat_art.py - the two "1 BEAT" jump buttons beside the phase meter, drawn here (own artwork): a pentagon pointing left / right, 70 x 53 in a 72-wide
record (columns 70, 71 transparent), black outside the shape (the main screen behind it), a 1-px grey border, a flat
fill, and the caption "1 BEAT" in the XDJ-1000MK2's button caption font (mk2_font.py: B, E, A, T as on our other
buttons; the 1 cut from the MK2's PHASE METER TYPE 1 tile, image 0x564). Pressed = lighter fill, border and text.
Edges are anti-aliased by 8 x 8 supersampling of the outer and the 1-px-inset inner pentagon.
make(mk2 app) -> {0: left, 1: left pressed, 2: right, 3: right pressed}, each 72 * 53 RGB565 pixels."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'XDJ700 Shortcut Screen + Matching', 'src'))
import mk2_font as F

REC_W, BTN_W, H = 72, 70, 53
KEY, BLACK = 0xf81f, 0x0000
# (fill, border, text) RGB565: normal / pressed
LOOK = {False: (0x0861, 0x2966, 0xb5d7), True: (0x2966, 0x634e, 0xd6db)}
TIP_X, TIP_Y, DIAG_X = 0.5, 26.5, 26.0           # the point, and where the slanted edges meet the top / bottom
CAP_TOP = 20                                    # the caption's cap rows 20..30
TEXT_CX = {False: 42, True: 27}                 # caption centre column: left-pointing / right-pointing button
GAP_1 = 3                                       # blank columns between the 1 and BEAT
F.GLYPHS.setdefault('1', ('mk2', 0x564, 34, 48, 51))   # TYPE 1's "1" (cap top row 34, columns 48..51)
SS = 8


def _inside(x, y, inset):
    """the left-pointing pentagon, shrunk by `inset` px (perpendicular to each edge)"""
    if not (inset <= y <= H - inset and x <= BTN_W - inset):
        return False
    # the slanted edges: points left of the line through (TIP_X, TIP_Y) and (DIAG_X, 0) (mirrored below) are outside
    dx, dy = DIAG_X - TIP_X, TIP_Y
    n = (dx * dx + dy * dy) ** 0.5
    yy = y if y <= TIP_Y else 2 * TIP_Y - y
    # signed distance to the upper slanted edge, positive inside
    d = ((x - TIP_X) * dy - (TIP_Y - yy) * dx) / n
    return d >= inset


def _coverage():
    out = []
    for y in range(H):
        row = []
        for x in range(BTN_W):
            o = i = 0
            for sy in range(SS):
                for sx in range(SS):
                    px, py = x + (sx + 0.5) / SS, y + (sy + 0.5) / SS
                    if _inside(px, py, 0):
                        o += 1
                        if _inside(px, py, 1):
                            i += 1
            row.append((o / SS / SS, i / SS / SS))
        out.append(row)
    return out


def _mix(parts):
    r = [0.0, 0.0, 0.0]
    for v, a in parts:
        c = F.to888(v)
        for k in range(3):
            r[k] += c[k] * a
    return F.to565(r)


def button(mk2, right, pressed, cov=None):
    cov = cov or _coverage()
    fill, border, text = LOOK[pressed]
    px = [KEY] * (REC_W * H)
    for y in range(H):
        for x in range(BTN_W):
            o, i = cov[y][x]
            px[y * REC_W + x] = _mix([(BLACK, 1 - o), (border, o - i), (fill, i)])
    apps = {'mk2': mk2}
    w1, g1 = F.glyph(apps, '1')
    wb, gb = F.word(apps, 'BEAT')
    tw = w1 + GAP_1 + wb
    left = TEXT_CX[False] - tw // 2
    fg = F.to888(text)
    for xs, (w, g) in ((left, (w1, g1)), (left + w1 + GAP_1, (wb, gb))):
        for yy in range(F.CAP + 2):
            for xx in range(w):
                a = g[yy][xx]
                if a:
                    j = (CAP_TOP - 1 + yy) * REC_W + xs + xx
                    b = F.to888(px[j])
                    px[j] = F.to565([q + (p - q) * a for p, q in zip(fg, b)])
    if right:                                   # mirror the shape; the caption is set again, unmirrored
        m = [KEY] * (REC_W * H)
        for y in range(H):
            for x in range(BTN_W):
                o, i = cov[y][x]
                m[y * REC_W + (BTN_W - 1 - x)] = _mix([(BLACK, 1 - o), (border, o - i), (fill, i)])
        sh = TEXT_CX[True] - TEXT_CX[False]
        for y in range(CAP_TOP - 1, CAP_TOP + F.CAP + 1):
            for x in range(left, left + tw):
                v = px[y * REC_W + x]
                bg = _mix([(fill, 1.0)])
                if v != bg:
                    m[y * REC_W + x + sh] = v
        px = m
    return px


def make(mk2):
    cov = _coverage()
    return {0: button(mk2, False, False, cov), 1: button(mk2, False, True, cov),
            2: button(mk2, True, False, cov), 3: button(mk2, True, True, cov)}
