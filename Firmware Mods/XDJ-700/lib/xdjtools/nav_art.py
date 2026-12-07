"""The top bar with a FILTER key: a small, roughly square Track Filter button in line and in style with BROWSE, TAG LIST,
INFO and MENU, right after MENU. PERFORM shrinks by half of the extra width the new button needs, the four buttons left
of it share the other half evenly. The borders of every button are kept; FILTER has no indicator bar: the whole key
lights up green when the filter is on, as QUANTIZE lights up red; FILTER has square corners all round; the gap to
PERFORM is as between the other buttons (PERFORM takes the space); "- EDIT" is in the style of "- UTILITY"; the label is
centred.

The 700's top bar (the nav panel, root record 7) draws each button as one image node, its image picked per state by
FUN_08db86a8 from {lit, lit + pressed, normal, pressed}. Every button image is 55 rows of a 4-column pattern per row (a
dithered gradient; the indicator's slot, rows 3..9, included) with the captions on top, between its edges: the group's
outer edges (BROWSE's left, MENU's right: a light border, rounded corners) or inner ones (a black column and a light
border column, so neighbours meet border, black, black, border). Art 134 wide, PERFORM 140 (alone, outer edges).

Layout (art, screen x): BROWSE 98, TAG LIST 224, INFO 350, MENU 476 (126 each instead of 134; the 8 columns taken out
are a 4-column multiple, so the pattern stays seamless), FILTER 602 (64), PERFORM 667 (115 instead of 140): FILTER's inner right edge (border, black),
one black column, PERFORM's border — 2 black columns between the borders, as between the other buttons.

* Narrowing (`narrow`): the left 8 columns stay, the pattern continues in phase up to the right edge, the right 2
  columns follow; every other pixel that differs from its row's pattern (the captions, the PERFORM icon, the bar's end,
  the corners) moves as that difference: the captions centred, the icon and the edge's own art with the right edge.
  MENU takes INFO's inner right edge (`right`).
* PERFORM: the caption centred (its size as stock), no corner icon (expand / collapse); in its place an
  indicator strip at the group's slot rows (screen 14..18, the light line under it at 19: art rows 4..8 and 9, as
  BROWSE / TAG LIST / INFO / MENU), with BROWSE's left end on both sides (its rounded side and its padding: the
  border, 3 fill columns, 2 end columns, x 4..5 and mirrored 109..110): unlit (normal, pressed) a dark band, darker
  than the group's because PERFORM's navy is as dark as their slot; lit (perform mode) a 4-row lavender gradient
  (BROWSE's green ramp) (`perform_strip`, the ends from BROWSE's own images: `browse_strip_end`).
* FILTER (`filter_key`): off / pressed = TAG LIST's art without captions and without the indicator's slot, with INFO's
  inner right edge (square corners all round); on / on + pressed = QUANTIZE's lit art (0x120 / 0x121) without its bar,
  red and green swapped, spread to 55 rows and 64 columns, its borders square, inner edges both sides (`light_body`).
  Captions, cut state by state as differences from their own background (the dark outline comes along; on the green
  key as coverage: towards white, the outline darker): "FILTER" in the info bar buttons' 11-row font (QUANTIZE's size:
  T, I, E from TIME, L from VINYL, R from MASTER, F = E without its bottom arm; L and T kerned), "- EDIT" (long press:
  the TRACK FILTER screen) in the top bar's 9-row secondary font (- and T from MENU's "- UTILITY", E from BROWSE's
  "- SEARCH", I from INFO's "- LINK INFO"; that font has no D: INFO's I as the stem, the bowl of INFO's O, joined by
  the O's top and bottom rows), the two lines centred in the key.
* Images are 8-px multiples: the art sits at the right of its image, the columns left of it black, under the button
  before it (an earlier node is drawn in front; BROWSE's are over the black left of it); PERFORM's (the first node,
  in front of all) at its left, its black over the bar's black right of it. MENU and FILTER share one
  image (the nav panel has no node for a 6th button: adding one would move the panel's global index).
* Kinds: 0 lit, 1 lit + pressed, 2 normal, 3 pressed (FUN_08db86a8's table order); FILTER's "lit" = the funnel showing: the filter
  on in the track list the browse screen shows (not the key's own state, which would also light it on the playback
  screen and in TAG LIST). FILTER_KEY_LIT=never: no lit art at all."""
import struct

B, IMGDIR = 0x08000000, 0x08100000
KEY = 0xf81f
H = 55
PERIOD, P0 = 4, 8                # the row pattern: columns P0 .. P0 + 3 repeat
LB, RB = 8, 2                    # left columns kept, right columns kept (border + black)
# button: {kind: id}; kind 0 lit, 1 lit + pressed, 2 normal, 3 pressed (FUN_08db86a8's table order)
BUTTONS = {'BROWSE': 0x364, 'INFO': 0x368, 'MENU': 0x36c, 'PERFORM': 0x370, 'TAG LIST': 0x374}
ART = {'BROWSE': 134, 'INFO': 134, 'MENU': 134, 'TAG LIST': 134, 'PERFORM': 140}
MAIN_ROWS = (20, 33)             # the top bar's main captions
# FILTER's caption (the same font size as the QUANTIZE button, centred): two lines in the info bar buttons' 11-row
# caption font, as MEMORY / - DELETE, each letter cut from those buttons in the key's state (normal image, pressed =
# image + 1): (image, first col, last col, first row); their
# rows repeat a 4-column pattern (columns 60..63: clear of every caption). F = E without its bottom arm (no F there).
INFO_FONT = {'T': (0x386, 20, 26, 10), 'I': (0x386, 28, 29, 10), 'E': (0x386, 42, 47, 10),       # TIME
             'L': (0x38c, 44, 50, 16),                                                           # VINYL
             'R': (0x37c, 51, 57, 22),                                                           # MASTER
             'D': (0x118, 16, 23, 32),                                                           # - DELETE
             '-': (0x386, 8, 14, 32)}                                                            # - A.CUE
CAP_ROWS, INFO_H, INFO_P0 = 11, 53, 60
# "- EDIT" (the same size as - LINK INFO and - UTILITY): the top bar's own 9-row secondary
# font, on their row; each letter cut from the buttons that share TAG LIST's background (button, first col, last col,
# mask): - and T from MENU's "- UTILITY", E from BROWSE's "- SEARCH", I from INFO's "- LINK INFO"; that font has no D:
# D = INFO's I as the stem + the bowl of INFO's O, its top / bottom row joined to the stem by the O's fully inked bar
SEC_ROWS = (40, 48)
SEC = {'-': ('MENU', 40, 46, None), 'E': ('BROWSE', 53, 59, None), 'I': ('INFO', 69, 70, None),
       'T': ('MENU', 57, 63, lambda x, y: y == 40 or 59 <= x <= 60)}
D_STEM, D_BOWL = ('INFO', 69, 70), ('INFO', 90, 94)
FILTER_TOP, EDIT_TOP = 14, 31    # the two lines (11 + 9 rows, the stock 6 between them) centred in the key
LETTER_GAP, DASH_SPACE = 1, 3
FILTER_GAPS = [1, 1, -2, 1, 1]   # F I L T E R: L and T kerned (T's bar over L's empty top, L's foot under T's bar)
PERF_ICON = 25                   # PERFORM's corner icon: the last 25 columns of its stock art (dropped)
# PERFORM's indicator strip, at the group's slot rows; as ratios to PERFORM's own background per row
# (0 / 1 lit: the lit edge and line), the lit gradient as BROWSE's green 4-step ramp (0,202,0)..(0,255,0) in lavender
PSTRIP_END = 4                   # BROWSE's strip: border (0), 3 fill columns, end columns 4 and 5, the strip from 6
PSTRIP_DARK = {4: (0.30, 0.30, 0.32), 5: (0.45, 0.45, 0.47), 6: (0.45, 0.45, 0.47), 7: (0.45, 0.45, 0.47),
               8: (0.45, 0.45, 0.47), 9: (1.65, 1.60, 1.55)}
PSTRIP_LIT_EDGE = {4: (0.78, 0.80, 0.79), 9: (1.64, 1.44, 1.40)}
PSTRIP_LIT = {5: (190, 110, 240), 6: (205, 132, 248), 7: (224, 158, 255), 8: (238, 178, 255)}
BAR_ROWS = range(3, 10)          # the indicator's slot in the top bar's buttons
Q_LIT, Q_H, Q_ART, Q_BAR_ROWS = {0: 0x120, 1: 0x121}, 53, 67, range(3, 9)     # QUANTIZE lit (red) / lit + pressed
Q_CAP_ROWS = range(21, 34)       # QUANTIZE's caption


def rgb(v):
    r, g, b = v >> 11 & 31, v >> 5 & 63, v & 31
    return [r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2]


def pack(c):
    r, g, b = (min(255, max(0, round(v))) for v in c)
    return round(r * 31 / 255) << 11 | round(g * 63 / 255) << 5 | round(b * 31 / 255)


class Images:
    def __init__(self, app):
        self.app = app

    def get(self, i, rows=H):
        r = IMGDIR + 44 * i - B
        w, h = struct.unpack_from('<HH', self.app, r + 4)
        assert self.app[r + 24] == 2 and h == rows, f"image {i:#x}"
        off = IMGDIR + struct.unpack_from('<I', self.app, r + 32)[0] - B
        return w, list(struct.unpack_from(f'<{w * h}H', self.app, off))


def pat(px, w, y, x):
    return px[y * w + P0 + (x - P0) % PERIOD]


def diff(px, w, y, x):
    """a pixel minus its row's pattern, per channel"""
    return [a - b for a, b in zip(rgb(px[y * w + x]), rgb(pat(px, w, y, x)))]


def is_feature(px, w, y, x):
    return px[y * w + x] != pat(px, w, y, x)


def background(px, w, A, A2, right=None):
    """the button A -> A2 wide, without any feature in the middle: left LB columns, the pattern, the right RB columns
    (from `right` = (pixels, width, art width) when given: another button's right edge, same state)"""
    rp, rw, rA = right or (px, w, A)
    out = []
    for y in range(H):
        for x in range(A2):
            if x < LB:
                out.append(px[y * w + x])
            elif x >= A2 - RB:
                out.append(rp[y * rw + x + rA - A2])
            else:
                out.append(pat(px, w, y, x))
    return out


def near_edge(A, x, y):
    """a pixel of the right edge's own art: the last 3 columns before the border, or outside the caption rows the last 8
    (the indicator bar's end, the corners)"""
    return x >= A - RB - 3 or (x >= A - RB - 8 and not 17 <= y <= 50)


def edge_features(out, A2, right, skip=()):
    """the right edge's art (`near_edge` features of the button `right` = (pixels, width, art width)), moved with it"""
    rp, rw, rA = right
    for y in range(H):
        if y in skip:
            continue
        for x in range(LB, rA - RB):
            if near_edge(rA, x, y) and is_feature(rp, rw, y, x):
                nx = x + A2 - rA
                out[y * A2 + nx] = pack([b + d for b, d in zip(rgb(out[y * A2 + nx]), diff(rp, rw, y, x))])


def narrow(px, w, A, A2, right_zone=0, zone_dy=0, cap_shift=None, split=None, right=None, drop_zone=0):
    """A -> A2 columns: the background as `background`; every feature pixel between LB and A - RB moved as its difference
    from the pattern: by the caption shift (A2 - A) // 2, or with the right edge (A2 - A) when it lies in the right zone
    (x >= A - right_zone: the PERFORM icon, right of its caption), in the last 3 columns before the border or,
    outside the caption rows, the last 8 (the indicator bar's end, the corners); the right zone also moves zone_dy rows
    up (PERFORM's icon: its last row would touch the caption); cap_shift overrides the caption shift; split(x, y) ->
    (dx, dy) moves part of the right zone further (the collapse icon's lower arrow, along its diagonal); right = another
    button's right edge (`background`, `edge_features`) in place of this one's; drop_zone = the last columns (before the
    border) whose features are left out (PERFORM: only its corner icon has features there, rows 2..24)"""
    out = background(px, w, A, A2, right)
    cap, edge = (A2 - A) // 2 if cap_shift is None else cap_shift, A2 - A
    for y in range(H):
        for x in range(LB, A - RB):
            if not is_feature(px, w, y, x):
                continue
            near = near_edge(A, x, y)
            if near and right:
                continue
            if drop_zone and x >= A - drop_zone:
                continue
            zone = right_zone and x >= A - right_zone
            s = edge if near or zone else cap
            nx, ny = x + s, y - (zone_dy if zone else 0)
            if zone and split:
                dx, dy = split(x, y)
                nx, ny = nx + dx, ny + dy
            assert 2 <= nx < A2 - RB or near, (x, y, nx)
            if not (0 <= nx < A2):
                continue
            base = rgb(out[ny * A2 + nx])
            out[ny * A2 + nx] = pack([b + d for b, d in zip(base, diff(px, w, y, x))])
    if right:
        edge_features(out, A2, right)
    return out


def strip_captions(px, w, A):
    """the button with its captions (rows 17..50) back to the pattern"""
    out = list(px)
    for y in range(17, 51):
        for x in range(LB, A - RB - 3):
            out[y * w + x] = pat(px, w, y, x)
    return out


def cut(imgs, button, kind, c0, c1, rows, mask=None):
    """a glyph as differences from its own background: [[(d, its background's luminance) or None per column] per row]"""
    w, px = imgs.get(BUTTONS[button] + kind)
    g = []
    for y in range(rows[0], rows[1] + 1):
        g.append([(diff(px, w, y, x), lum(rgb(pat(px, w, y, x))))
                  if is_feature(px, w, y, x) and (mask is None or mask(x, y)) else None for x in range(c0, c1 + 1)])
    return g


def cut_info(imgs, ch, kind):
    """a letter of the info bar buttons' caption font, kind 2 (normal) / 3 (pressed), as `cut`"""
    iid, c0, c1, r0 = INFO_FONT[ch]
    w, px = imgs.get(iid + (kind == 3), rows=INFO_H)
    ref = lambda y, x: px[y * w + INFO_P0 + (x - INFO_P0) % PERIOD]
    return [[([a - b for a, b in zip(rgb(px[y * w + x]), rgb(ref(y, x)))], lum(rgb(ref(y, x))))
             if px[y * w + x] != ref(y, x) else None for x in range(c0, c1 + 1)] for y in range(r0, r0 + CAP_ROWS)]


def d_glyph(imgs, kind):
    stem = cut(imgs, D_STEM[0], kind, D_STEM[1], D_STEM[2], SEC_ROWS)
    bowl = cut(imgs, D_BOWL[0], kind, D_BOWL[1], D_BOWL[2], SEC_ROWS)
    bar = cut(imgs, 'INFO', kind, 89, 89, SEC_ROWS)           # the O's top / bottom row, fully inked (its column 88
    return [stem[k] + (bar[k] * 2 if k in (0, len(stem) - 1) else [None, None]) + bowl[k]   # is its rounded corner:
            for k in range(len(stem))]                                               # a notch next to the stem)


def sec_glyph(imgs, ch, kind):
    b, c0, c1, mask = SEC[ch]
    return cut(imgs, b, kind, c0, c1, SEC_ROWS, mask)


def f_glyph(imgs, kind):
    """F: E without its bottom arm (its last 2 rows keep the stem's 2 columns)"""
    e = cut_info(imgs, 'E', kind)
    return [r if k < CAP_ROWS - 2 else r[:2] + [None] * (len(r) - 2) for k, r in enumerate(e)]


def word(glyphs, gaps):
    """glyphs side by side, gaps[k] blank columns after glyph k (negative: kerned, the glyphs' inked pixels must not meet)"""
    rows = [[] for _ in glyphs[0]]
    for k, g in enumerate(glyphs):
        at = len(rows[0])
        for r, row in zip(rows, g):
            for j, dv in enumerate(row):
                if at + j < len(r):
                    assert r[at + j] is None or dv is None, f"kerning: glyph {k} meets the one before"
                    if dv is not None:
                        r[at + j] = dv
                else:
                    r.append(dv)
        if k < len(glyphs) - 1:
            n = len(rows[0]) + gaps[k]
            for r in rows:
                r.extend([None] * max(0, n - len(r)))
                del r[n:]
    return rows


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def place(out, W, rows, top, cx, lit=False):
    """the glyph differences at (cx centred, top); lit: on another colour (the green key) as coverage instead: the
    brighter part towards white, the darker part (the outline) as that much darker, each against the luminance of the
    background it was cut from"""
    width = len(rows[0])
    left = cx - width // 2
    for k, row in enumerate(rows):
        for j, dv in enumerate(row):
            if dv is not None:
                dv, bl = dv
                i = (top + k) * W + left + j
                b = rgb(out[i])
                if not lit:
                    out[i] = pack([p + d for p, d in zip(b, dv)])
                elif lum(dv) >= 0:
                    a = min(1.0, lum(dv) / (255 - bl))
                    out[i] = pack([p + a * (255 - p) for p in b])
                else:
                    o = min(1.0, -lum(dv) / bl)
                    out[i] = pack([p * (1 - o) for p in b])
    return left, width


def edge_of(imgs, name, kind):
    w, px = imgs.get(BUTTONS[name] + kind)
    return px, w, ART[name]


def strip_bar(px, w, A):
    """the indicator's slot (rows 3..9: highlight, bar, light line) back to the body: row 10's pattern"""
    out = list(px)
    for y in BAR_ROWS:
        for x in range(2, A - RB):
            out[y * w + x] = pat(px, w, 10, x)
    return out


def swap_rg(v):
    r, g, b = rgb(v)
    return pack([g, r, b])


def light_body(imgs, q_id, A2, right_round=False):
    """FILTER lit: QUANTIZE's lit art (q_id: 0x120 / pressed 0x121, 67 x 53, red) without its bar, in green (red and
    green swapped): its rows spread over 55, its 4-column pattern over A2; square corners all round: the group's
    inner edges on both sides (a black column, the border colour; the border colour, a black column)"""
    qw, q = imgs.get(q_id, rows=Q_H)
    out = []
    for y in range(H):
        qy = round(y * (Q_H - 1) / (H - 1))
        if qy in Q_BAR_ROWS:
            qy = Q_BAR_ROWS[-1] + 1
        # the row's 4 pattern phases: columns 4..7, or around QUANTIZE's caption (rows 21..33) columns 64, 1, 2, 3
        # (phases 0, 1, 2, 3: the pattern repeats from column 1)
        cols = (64, 1, 2, 3) if qy in Q_CAP_ROWS else (4, 5, 6, 7)
        for x in range(A2):
            if x == 0:
                v = 0
            elif right_round and x >= A2 - 3:   # (QUANTIZE's own rounded right edge: the group's end)
                v = q[qy * qw + Q_ART - (A2 - x)]
            elif x == A2 - 1:
                v = 0
            elif x in (1, A2 - 2):              # (QUANTIZE's left border; square on the top / bottom rows)
                v = q[qy * qw + (2 if qy in (0, Q_H - 1) else 0)]
            else:
                v = q[qy * qw + cols[(x - 4) % PERIOD]]
            out.append(swap_rg(v))
    return out


def filter_key(imgs, kind, A2=64, right_round=False, key_lit=True):
    """FILTER, kinds 2 / 3 (off, pressed): TAG LIST's art without its indicator slot, with INFO's inner right edge: square
    corners all round; kinds 0 / 1 (on): QUANTIZE's lit art in green (`light_body`), the captions as off /
    pressed - shown only while the filtered track list is on the browse screen, or never (key_lit). FILTER in the info
    bar font (QUANTIZE's size), "- EDIT" in the top bar's secondary font, the two lines centred in the key, across and
    down. right_round (the group's last key, PERFORM stock): the group's rounded right end, MENU's own (off, pressed) /
    QUANTIZE's own (on)"""
    # key_lit False (FILTER_KEY_LIT=never): kinds 0 / 1 give the off / pressed art too, so the four composites per MENU
    # state stay in place (identical pixels are stored once). Default: lit while the funnel shows (build_filter.py)
    lit = kind in (0, 1) and key_lit
    if not key_lit:
        kind |= 2
    right = 'MENU' if right_round else 'INFO'
    if lit:
        out = light_body(imgs, Q_LIT[kind], A2, right_round)
        kind += 2                               # (the captions: from the unlit buttons, as coverage)
    else:
        w, px = imgs.get(BUTTONS['TAG LIST'] + kind)
        bare = strip_bar(strip_captions(px, w, ART['TAG LIST']), w, ART['TAG LIST'])
        out = background(bare, w, ART['TAG LIST'], A2, edge_of(imgs, right, kind))
        edge_features(out, A2, edge_of(imgs, right, kind), skip=BAR_ROWS)
    line1 = word([f_glyph(imgs, kind)] + [cut_info(imgs, c, kind) for c in 'ILTER'], FILTER_GAPS)
    line2 = word([sec_glyph(imgs, '-', kind), sec_glyph(imgs, 'E', kind), d_glyph(imgs, kind),
                  sec_glyph(imgs, 'I', kind), sec_glyph(imgs, 'T', kind)], [DASH_SPACE] + [LETTER_GAP] * 3)
    cx = A2 // 2                                # (the interior: columns 2 .. A2 - 3, centred on (A2 - 1) / 2)
    l1 = place(out, A2, line1, FILTER_TOP, cx, lit)
    l2 = place(out, A2, line2, EDIT_TOP, cx, lit)
    assert l1[0] >= 4 and l1[0] + l1[1] <= A2 - RB - 2, f"FILTER: {l1} in {A2}"
    return out, l1, l2


def perform_args(px, w, A2, kind):
    """PERFORM narrowed: its corner icon (the last PERF_ICON columns of the stock art) left out, the caption centred
    between the borders (columns 0 and A2 - 1)"""
    cap = [x for y in range(17, 40) for x in range(20, ART['PERFORM'] - PERF_ICON) if is_feature(px, w, y, x)]
    return dict(drop_zone=PERF_ICON, cap_shift=(A2 - 1 - (max(cap) - min(cap))) // 2 - min(cap))


def strip_value(c, y, lit):
    """PERFORM's strip at row y over its background colour c (rgb)"""
    if lit and y in PSTRIP_LIT:
        return list(PSTRIP_LIT[y])
    r = PSTRIP_LIT_EDGE[y] if lit and y in PSTRIP_LIT_EDGE else PSTRIP_DARK[y]
    return [a * f for a, f in zip(c, r)]


def browse_strip_end(imgs, kind):
    """the left end of BROWSE's strip (its image for this kind; 0 / 1 lit), per end column dx (0, 1: x 4, 5) and strip row
    y: the pixel as w along background -> strip (BROWSE's own: its fill, the 3 padding columns' mean - its row pattern
    at P0 lies in the strip on these rows - and its strip 4 columns on, same phase) plus what is left over (the end's
    light rim), {(dx, y): (w, residual)}"""
    w, px = imgs.get(BUTTONS['BROWSE'] + kind)
    prof = {}
    for dx in (0, 1):
        x = PSTRIP_END + dx
        for y in PSTRIP_DARK:
            F = [sum(rgb(px[y * w + c])[i] for c in range(1, PSTRIP_END)) / (PSTRIP_END - 1) for i in range(3)]
            P, S = rgb(px[y * w + x]), rgb(px[y * w + x + 4])
            d, v = [a - b for a, b in zip(S, F)], [a - b for a, b in zip(P, F)]
            k = sum(a * b for a, b in zip(v, d)) / max(1, sum(a * a for a in d))
            prof[(dx, y)] = (k, [a - k * b for a, b in zip(v, d)])
    return prof


def perform_strip(art, A2, kind, imgs):
    """PERFORM's indicator strip (PSTRIP_*) on its narrowed art: between the ends the strip over PERFORM's own
    background, at both ends BROWSE's left end (`browse_strip_end`, mirrored on the right); kinds 0 / 1 (perform
    mode) lit"""
    out = list(art)
    lit = kind in (0, 1)
    prof = browse_strip_end(imgs, kind)
    for y in PSTRIP_DARK:
        for x in range(PSTRIP_END + 2, A2 - 1 - PSTRIP_END - 1):
            out[y * A2 + x] = pack(strip_value(rgb(out[y * A2 + x]), y, lit))
        for dx in (0, 1):
            k, res = prof[(dx, y)]
            for x in (PSTRIP_END + dx, A2 - 1 - PSTRIP_END - dx):
                F = rgb(out[y * A2 + x])
                S = strip_value(F, y, lit)
                out[y * A2 + x] = pack([f + k * (s - f) + r for f, s, r in zip(F, S, res)])
    return out


def padded(px, A, W, right=False):
    """art A wide at the right (right: at the left) of a W-wide image, black beside it"""
    out = []
    for y in range(H):
        row = px[y * A:(y + 1) * A]
        out += row + [0] * (W - A) if right else [0] * (W - A) + row
    return out


def compose(app, widths, gap, fkey, perform_stock=False, key_lit=True):
    """{('BROWSE' | 'INFO' | 'TAG LIST' | 'PERFORM', kind): (W, pixels)} narrowed; {('MENU', kind, fkind): (W, pixels)}
    MENU + the gap + FILTER in one image; widths = new art widths, fkey = FILTER's art width; perform_stock: PERFORM's
    own stock images unchanged (the layout with PERFORM stock)"""
    imgs = Images(app)
    out = {}
    keys = {k: filter_key(imgs, k, fkey, right_round=perform_stock, key_lit=key_lit)[0] for k in range(4)}
    for name, base in BUTTONS.items():
        for kind in range(4):
            w, px = imgs.get(base + kind)
            if name == 'PERFORM' and perform_stock:
                out[(name, kind)] = (w, list(px))
                continue
            A2 = widths[name]
            args = perform_args(px, w, A2, kind) if name == 'PERFORM' else {}
            if name == 'MENU':                  # no longer the last: INFO's inner right edge
                args['right'] = edge_of(imgs, 'INFO', kind)
            art = narrow(px, w, ART[name], A2, **args)
            if name == 'PERFORM':
                art = perform_strip(art, A2, kind, imgs)
            if name == 'MENU':
                for fk in range(4):
                    row = A2 + gap + fkey
                    comb = []
                    for y in range(H):
                        comb += art[y * A2:(y + 1) * A2] + [0] * gap + keys[fk][y * fkey:(y + 1) * fkey]
                    W = (row + 7) & ~7
                    out[(name, kind, fk)] = (W, padded(comb, row, W))
            else:
                W = (A2 + 7) & ~7                # (PERFORM: its black on the right, over the bar's black; the button
                out[(name, kind)] = (W, padded(art, A2, W, right=name == 'PERFORM'))   # before it is drawn behind it)
    return out, keys
