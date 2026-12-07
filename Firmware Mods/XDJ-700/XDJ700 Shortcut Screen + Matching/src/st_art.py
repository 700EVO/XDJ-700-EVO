"""PHASE METER STACKED: the third PHASE METER tile, right of
TYPE 2, composed from the MK2's own PHASE METER art (no new style: the GUI button rule - borders kept, the rounded ends
move to the group's end).

The MK2's PHASE METER group is two 72 x 53 segments (70 art columns, 2 transparent): TYPE 1 (0x562..0x565, rounded left
corners, square right edge) | TYPE 2 (0x566..0x569, square left edge, rounded right corners), each in 4 states by image
order k: 0 normal, 1 pressed, 2 selected, 3 selected + pressed (the shortcut's 4-state tiles).  With a third segment:
* TYPE 2 becomes the middle segment: its right corner block (columns 65..69, rows 0..2 and 50..52) is TYPE 1's of the
  same state (TYPE 1's right edge is the square one), so the group's rounded end moves to STACKED;
* STACKED = TYPE 2's art (square left edge, rounded right corners) with its icon and caption erased (each row's own
  4-px texture, columns 4..7 - every interior row repeats it, asserted outside the erased box) and redrawn: the caption
  WAVEFORM (the option itself is called STACKED in the code) in the
  MK2's caption font (mk2_font.py: V from the stock 700's VINYL, W built from that V, the rest as before), cap top on
  TYPE 2's caption row 34, centred on the art (column 35, as TYPE 1 / TYPE 2's captions centre on 34.5). At the MK2's
  letter widths WAVEFORM is W + 67 px, wider than the 62 erased columns: it is set condensed - every
  letter 7 or more columns wide (W, A, V, O, R, M) loses one interior column (mk2_font.narrow: stroke widths kept) and
  the diagonal pairs WA and AV touch with no blank column between them (their slants meet at opposite heights, so they
  stay apart), the 1-px gaps elsewhere: 60 px; the icon = the CDJ-3000's own WAVEFORM / PHASE METER > WAVEFORM tile artwork (its stacked
  waveform view; the 700's button styling is applied), its
  coverage scaled to TYPE 2's icon size by area averaging and inked in the caption colour, in the erased icon rows 9..26.
Images by state k (0..3) as the MK2's: middle(k) = TYPE 2 squared, stacked(k)."""
import math
import os

from mk2_font import image, to888, to565, letter, word, CAP

KEY = 0xf81f
W, H, ART_W = 72, 53, 70
TYPE1, TYPE2 = 0x562, 0x566                     # first image of each 4-state set
CORNER_COLS = range(65, 70)
CORNER_ROWS = (0, 1, 2, 50, 51, 52)
TEX = 4                                         # each interior row's 4-px texture: columns 4..7 (period 4)
ICON = (9, 27)                                  # rows (exclusive end): TYPE 2's icon (its scale line spans columns 3..63)
CAPTION_TOP = 34                                # TYPE 2's caption cap top (mk2_font GLYPHS '2')
ERASE = (3, 65)                                 # columns erased (inside the borders; the rounded corners are rows 0..2 / 50..52)
CLEAN = (3, 67)                                 # a plain row repeats its texture over these columns
CX = 35                                         # caption centre (70 art columns)
CAPTION = 'WAVEFORM'                            # the tile's caption (the option: PHASE METER STACKED)
CAPTION_SET = {'condense': 7, 'tight': ('WA', 'AV')}   # mk2_font.word(): letters >= 7 px one column narrower, WA / AV touch
# the icon: the CDJ-3000 (firmware 3.22) SHORTCUT tile WAVEFORM's waveform, skin16/picture/shortCut/img_btnWaveSc_#off.png
# (100 x 58, layout 5.7_shortCut_190807.csv "img_#on/off_btnWaveSc,132,143,100,58"; white on grey 60 = the emulator's
# SHORTCUT screen), its columns 10..89, rows 6..33 (nothing else there but the caption): coverage (L - 60) / 195 in 16
# levels (hex digit / 15; its #on copy on blue gives the same coverage to 0.003). A 23-column period, 3.5 times.
# The coverage table is CDJ-3000-derived and is not shipped: the PHASE METER STACKED option (TW_PM_STACKED=1,
# Combined stage 26) needs a local data/st_wave.txt (one hex row per line, as the table was); the published
# dspcpuflac build (TW_PM_STACKED=0) never draws this icon.
_WF = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'st_wave.txt')
WAVE = tuple(l.strip() for l in open(_WF) if l.strip()) if os.path.exists(_WF) else None
WAVE_PERIOD = 23
# scaled to 52 x 18 (TYPE 2's icon is 53 x 16): columns by 15 / 23 (each period exactly 15 px, all alike), rows by 18 / 28
ICON_COLS = (9, 61)                             # columns (exclusive end): centred on the 70 art columns (centre 34.5)
ICON_SCALE_X = WAVE_PERIOD / 15


def text_colour(px, y0, y1):
    """the caption colour: the mean of the pixels inked >= 90 % (farthest from their row's colour)"""
    pts = []
    for y in range(y0, y1):
        for x in range(ERASE[0], ERASE[1]):
            bg = to888(px[y * W + TEX + x % 4])
            a = to888(px[y * W + x])
            pts.append((sum((p - q) ** 2 for p, q in zip(a, bg)), a))
    dmax = max(d for d, _ in pts)
    sel = [a for d, a in pts if d >= 0.81 * dmax]
    return tuple(sum(a[k] for a in sel) / len(sel) for k in range(3))


def blend(px, x, y, fg, a):
    i = y * W + x
    b = to888(px[i])
    px[i] = to565([q + (p - q) * a for p, q in zip(fg, b)])


def wave_icon():
    """WAVE's coverage area-averaged to (ICON_COLS width) x (ICON rows): each target pixel = the mean coverage of its
    source rectangle (ICON_SCALE_X x 28 / 18 source pixels, fractional edges weighted)"""
    src = [[int(c, 16) / 15 for c in r] for r in WAVE]
    sh, sw = len(src), len(src[0])
    dw, dh = ICON_COLS[1] - ICON_COLS[0], ICON[1] - ICON[0]
    sx, sy = ICON_SCALE_X, sh / dh
    assert dw * sx <= sw + 1e-9

    def spans(lo, hi):                          # (index, weight) of the source cells over [lo, hi)
        return [(i, min(hi, i + 1) - max(lo, i)) for i in range(int(lo), math.ceil(hi)) if min(hi, i + 1) > max(lo, i)]

    out = []
    for j in range(dh):
        ys = spans(j * sy, (j + 1) * sy)
        row = []
        for i in range(dw):
            xs = spans(i * sx, (i + 1) * sx)
            row.append(sum(wy * wx * src[y][x] for y, wy in ys for x, wx in xs if x < sw) / (sx * sy))
        out.append(row)
    return out


def middle(mk2, k):
    w, h, t1 = image(mk2, TYPE1 + k)
    _, _, t2 = image(mk2, TYPE2 + k)
    assert (w, h) == (W, H)
    out = list(t2)
    for y in CORNER_ROWS:
        for x in CORNER_COLS:
            out[y * W + x] = t1[y * W + x]
    return out


def stacked(mk2, k):
    w, h, px = image(mk2, TYPE2 + k)
    assert (w, h) == (W, H)
    assert all(px[y * W + x] == KEY for y in range(H) for x in range(ART_W, W)), "TYPE 2: 70 art columns"
    fg = text_colour(px, CAPTION_TOP, CAPTION_TOP + CAP)
    out = list(px)
    # each erased row gets its own texture when its columns 4..7 are plain (its whole interior repeats them outside the
    # icon / caption), else the nearest plain row's (the scale line's rows 17..25 cross the whole interior: the dark
    # states' dither steps by one 565 level over those 9 rows, invisible)
    plain = lambda y: all(px[y * W + x] == px[y * W + TEX + x % 4] for x in range(*CLEAN))
    rows = list(range(*ICON)) + list(range(CAPTION_TOP - 1, CAPTION_TOP + CAP + 1))
    for y in rows:
        own = all(px[y * W + x] == px[y * W + TEX + x % 4] for x in range(ERASE[1], CLEAN[1])) and \
            all(px[y * W + TEX + c] == px[y * W + TEX + c + 4 * j] for c in range(4) for j in (1, 2)) and \
            not any(px[y * W + x] != px[y * W + TEX + x % 4] for x in range(TEX, 8))
        src = y if own else min((r for r in range(3, 50) if plain(r)), key=lambda r: abs(r - y))
        assert own or abs(src - y) <= 9, f"state {k}: no plain row near {y}"
        for x in range(ERASE[0], ERASE[1]):
            out[y * W + x] = px[src * W + TEX + x % 4]
    for y, row in enumerate(wave_icon()):
        for x, a in enumerate(row):
            if a > 0:
                blend(out, ICON_COLS[0] + x, ICON[0] + y, fg, a)
    ww, _ = word({'mk2': mk2}, CAPTION, **CAPTION_SET)
    assert ERASE[0] <= CX - ww // 2 and CX - ww // 2 + ww <= ERASE[1], f"{CAPTION}: {ww} px wide"
    letter(out, W, CAPTION, {'mk2': mk2}, CX, CAPTION_TOP, fg, **CAPTION_SET)
    return out


def compose(mk2):
    """{('mid', k): TYPE 2 as the middle segment, ('st', k): STACKED (caption WAVEFORM)} for k = 0..3, W x H RGB565
    lists"""
    out = {}
    for k in range(4):
        out[('mid', k)] = middle(mk2, k)
        out[('st', k)] = stacked(mk2, k)
    return out
