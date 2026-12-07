"""The PLAYHEAD option (in the media panel right of MY SETTINGS SAVE, build_shortcut.py SC_PH_PLACE): its label and its button, composed from the MK2's art.
* Label "PLAYHEAD", 72 x 13, set from the MK2's own section-label glyphs (white capitals on black, ink rows 2..10):
  P, A, E from PHASE METER (0x582), H, L, D from HOT CUE AUTO LOAD (0x580), Y from MY SETTINGS (0x581), ink from
  column 2 as the MK2's labels.
* Button = the MK2's pad-mode toggle of the perform screen, HOT CUE / BEAT JUMP (0x262..0x267, 72 x 55, 68 art
  columns: two halves, the selected one filled), with
  CENTER in the top half and LEFT in the bottom one, in the MK2's own caption font (mk2_font.py), each half's caption
  in that half's text colour on its background (every row of a half is one colour). The BEAT-JUMP-selected art
  (0x265 / 0x266) has square corners: the HOT-CUE-selected art's 3-px corners are copied in, as the Beat Jump project
  does. One plain row of each half is dropped (DROP): 53 rows, as the PHASE METER buttons next to it.
Images by group state (as every 4-state tile: 0 normal, 1 selected, 2 pressed, 3 selected + pressed; selected = LEFT):
  0 CENTER (from 0x262), 1 LEFT (0x265), 2 CENTER pressed (0x263), 3 LEFT pressed (0x266); 'label' the label.
  (GREY_MK2=1) 4 disabled (disabled()): no half selected, as the MK2 greys its WAVEFORM COLOR
  buttons (state 4, no selection) and the CDJ-3000 its WAVEFORM CURRENT POSITION: the toggle's own disabled art, top half
  (rows 0..27) from 0x267 (BEAT JUMP selected, disabled: its HOT CUE half unselected) and bottom half (rows 28..54) from
  0x264 (HOT CUE selected, disabled: its BEAT JUMP half unselected), the top corners from 0x264 (rounded).
  (These stacked images are only built for SC_PH_PLACE=phase, the research place: compose(side=False).)

SC_PH_PLACE=media (the default) builds the button SIDE BY SIDE, CENTER | LEFT, as the WAVEFORM COLOR / PHASE METER segment groups: compose(side=True).
* 120 x 53 image, 119 art columns (0..118; column 119 transparent): the left border, CENTER's 58 interior columns, the
  separator (column 59), LEFT's 58 interior columns, the right border. In the media panel at screen x 476..594: the art
  ends 11 px before the divider (x 605), the panel's own inner margin (divider 317 -> LOAD 328; the other panels too:
  frame 18 -> 29, 306 -> 317, 605 -> 616, 770 -> 781).
* Made of the WAVEFORM COLOR art itself (the MK2's 72 x 53 BLUE 0x585.. / RGB 0x58b.. states, wf_art.py): the left half
  = BLUE's frame (rounded left corners, columns 0..3 kept), its interior re-filled with each row's own 4-px texture
  (columns 4..7: the swatch bar and the caption gone) and BLUE's right border (column 69) as the separator - so the
  separator is the selected half's colour when CENTER is selected, the border line otherwise, exactly as MONO | RGB
  meet; the right half = RGB's interior texture (RGB column = output column - 50, the same phase) and RGB's last 4
  columns 65..68 (right border, rounded right corners).
* Segment states (the WAVEFORM COLOR images' order k: 0 normal, 1 pressed, 2 disabled, 3 selected, 4 selected +
  pressed, 5 disabled selected): selected = k 3 (the light fill, dark text), unselected = k 0 (the dark fill, grey
  text), disabled = k 2 (the MK2's greyed WAVEFORM COLOR look, no selection).
* Captions in the MK2's caption font (mk2_font.py), each in its segment's own text colour (that state's BLUE / RGB
  caption, wf_art.text_colour), centred in the half's interior, cap top on row 21 = LOAD / SAVE's caption rows
  (screen y 158..168 in the same row).
Images by group state: 0 CENTER selected (left k 3 + right k 0), 1 LEFT selected (k 0 + k 3), with GREY 4 disabled
(k 2 + k 2). States 2 / 3 (pressed) have no art of their own: a setting tile is never shown pressed (build_shortcut.py
sc_touch: only a launcher keeps the pressed tile), so their nodes show the images of states 0 / 1 (PH_DROP, as
WAVEFORM COLOR's unused disabled state 5 shows state 0's image): no dead images."""
from mk2_font import image, to888, to565, lum, letter, word, CAP
import wf_art

KEY = 0xf81f
LABEL_W, LABEL_H = 72, 13
LABEL_GLYPHS = [(0x582, 2, 8), (0x580, 102, 108), (0x582, 19, 26), (0x581, 11, 18),     # P L A Y
                (0x580, 2, 8), (0x582, 36, 42), (0x582, 19, 26), (0x580, 128, 135)]     # H E A D   (image, first, last col)
LABEL_GAPS = [1, 1, 0, 1, 1, 1, 1]              # blank columns between them (A and Y interlock, as M and Y do)
LABEL_X0 = 2
TOGGLE = {0: 0x262, 1: 0x265, 2: 0x263, 3: 0x266}             # state -> the toggle art it is made of
CORNERS_FROM = {1: 0x262, 3: 0x263}                           # square BEAT-JUMP-selected corners <- these
SRC_W, SRC_H, ART_W, W, H = 72, 55, 68, 72, 53
CX = 34                                         # the toggle captions' centre column
HALVES = [  # (word, caption box x0, y0, x1, y1 (exclusive), cap top) in the toggle's 55 rows: HOT CUE / BEAT JUMP
    ('CENTER', 4, 4, 66, 24, 8), ('LEFT', 4, 31, 66, 51, 35)]
TEX_X = 3                                       # every row of a half is one colour: this column's (left of the caption)
DROP = (22, 50)                                 # a plain row of each half
SRC_ROWS = [y for y in range(SRC_H) if y not in DROP]          # output row -> toggle row


def label(mk2):
    out = [0] * (LABEL_W * LABEL_H)
    x = LABEL_X0
    for k, (i, c0, c1) in enumerate(LABEL_GLYPHS):
        w, h, px = image(mk2, i)
        assert h == LABEL_H
        for y in range(h):
            for c in range(c0, c1 + 1):
                v = px[y * w + c]
                out[y * LABEL_W + x + c - c0] = 0 if v == KEY else v
        x += c1 - c0 + 1 + (LABEL_GAPS[k] if k < len(LABEL_GAPS) else 0)
    assert x <= LABEL_W, x
    return out


def text_colour(px, box, bg):
    """a half's caption colour: the mean of its pixels inked >= 90 % (the farthest from the row's background)"""
    x0, y0, x1, y1 = box
    pts = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            a, b = to888(px[y * SRC_W + x]), to888(bg(y))
            pts.append((sum((p - q) ** 2 for p, q in zip(a, b)), a))
    dmax = max(d for d, _ in pts)
    sel = [a for d, a in pts if d >= 0.81 * dmax]
    return tuple(sum(a[k] for a in sel) / len(sel) for k in range(3))


def button(mk2, s):
    w, h, px = image(mk2, TOGGLE[s])
    assert (w, h) == (SRC_W, SRC_H)
    return caption(mk2, px, TOGGLE[s], CORNERS_FROM.get(s), ((0, 0, 1, 1), (ART_W - 1, 0, -1, 1), (0, h - 1, 1, -1),
                                                            (ART_W - 1, h - 1, -1, -1)))


DIS_TOP, DIS_BOTTOM, DIS_SPLIT = 0x267, 0x264, 28    # the disabled toggle art: rows < 28 / >= 28


def disabled(mk2):
    """state 4: CENTER and LEFT both unselected, in the MK2 toggle's disabled colours"""
    w, h, tp = image(mk2, DIS_TOP)
    _, _, bp = image(mk2, DIS_BOTTOM)
    assert (w, h) == (SRC_W, SRC_H) and tp[(DIS_SPLIT - 1) * w + TEX_X] == bp[DIS_SPLIT * w + TEX_X], \
        "the disabled halves meet: 0x267's divider row = 0x264's unselected bottom colour"
    px = tp[:DIS_SPLIT * w] + bp[DIS_SPLIT * w:]
    return caption(mk2, px, f'{DIS_TOP:#x}/{DIS_BOTTOM:#x}', DIS_BOTTOM, ((0, 0, 1, 1), (ART_W - 1, 0, -1, 1)))


def caption(mk2, px, name, corners_from, corners):
    w, h = SRC_W, SRC_H
    assert all(px[y * w + x] == KEY for y in range(h) for x in range(ART_W, w)) and \
        not any(px[y * w + x] == KEY for y in range(h) for x in range(ART_W)), "the toggle: 68 art columns"
    out = list(px)
    if corners_from:                            # 3-px rounded corners (as the Beat Jump project's round_corners)
        _, _, rp = image(mk2, corners_from)
        for cx, cy, dx, dy in corners:
            for x, y in ((cx, cy), (cx + dx, cy), (cx, cy + dy)):
                out[y * w + x] = rp[y * w + x]
    for text, x0, y0, x1, y1, top in HALVES:
        tex = lambda y, x: px[y * w + TEX_X]
        assert all(px[y * w + x] == tex(y, x) for y in list(range(y0, top - 1)) + list(range(top + CAP + 2, y1))
                   for x in range(x0, x1)), f"{name}: a half's rows are one colour each"
        fg = text_colour(px, (x0, y0, x1, y1), lambda y: tex(y, x0))
        for y in range(y0, y1):                 # erase the old caption with the row's colour
            for x in range(x0, x1):
                out[y * w + x] = tex(y, x)
        ww, _ = word({'mk2': mk2}, text)
        assert x0 <= CX - ww // 2 and CX - ww // 2 + ww <= x1 and y0 <= top - 1 and top + CAP + 1 <= y1, \
            f"{text}: outside its box"
        letter(out, w, text, {'mk2': mk2}, CX, top, fg)
    return [out[y * w + x] for y in SRC_ROWS for x in range(w)]


# ---- the side-by-side button
SIDE_W, SIDE_ART_W, SIDE_H = 120, 119, 53
SPLIT = 60                                      # output columns 0..59 = CENTER (with the separator), 60..118 = LEFT
SEG = {'normal': 0, 'selected': 3, 'disabled': 2}    # k: wf_art.BLUE_IDS[k] / RGB_IDS[k]
SIDE_STATES = {0: ('selected', 'normal'), 1: ('normal', 'selected'), 4: ('disabled', 'disabled')}
STEX = 4                                        # each row's texture: source columns 4..7 (period 4)
L_EDGE, L_SEP = 4, 69                           # BLUE columns 0..3 kept; its right border -> the separator
R_OFF, R_EDGE = 50, 65                          # RGB column = output column - 50; RGB columns 65..68 kept
SIDE_CAP_TOP = 21                               # LOAD / SAVE's caption rows
SIDE_HALVES = (('CENTER', 1, SPLIT - 2), ('LEFT', SPLIT, SIDE_ART_W - 2))   # (word, first, last interior column)


def side_frame(mk2, ls, rs):
    """the side-by-side frame (no captions) of segment states ls | rs, and the two source images"""
    sw = wf_art.W
    lp, rp = wf_art.image(mk2, wf_art.BLUE_IDS[SEG[ls]]), wf_art.image(mk2, wf_art.RGB_IDS[SEG[rs]])
    out = [KEY] * (SIDE_W * SIDE_H)
    for y in range(SIDE_H):
        for x in range(SIDE_ART_W):
            if x < L_EDGE:
                v = lp[y * sw + x]
            elif x < SPLIT - 1:
                v = lp[y * sw + STEX + (x - STEX) % 4]
            elif x == SPLIT - 1:
                v = lp[y * sw + L_SEP]
            elif x - R_OFF < R_EDGE:
                v = rp[y * sw + STEX + (x - R_OFF - STEX) % 4]
            else:
                v = rp[y * sw + x - R_OFF]
            out[y * SIDE_W + x] = v
    return out, lp, rp


def side_button(mk2, s):
    ls, rs = SIDE_STATES[s]
    out, lp, rp = side_frame(mk2, ls, rs)
    for (text, a, b), src in zip(SIDE_HALVES, (lp, rp)):
        fg = wf_art.text_colour((src,), (wf_art.erase(src),))
        ww, _ = word({'mk2': mk2}, text)
        left = a + (b - a + 1 - ww) // 2
        assert a + 2 <= left and left + ww <= b - 1, f"{text}: wider than its half"
        letter(out, SIDE_W, text, {'mk2': mk2}, left + ww // 2, SIDE_CAP_TOP, fg)
    return out


def size(side):
    """the button image's (width, height)"""
    return (SIDE_W, SIDE_H) if side else (W, H)


def compose(mk2, grey=False, side=False):
    """{'label': 72 x 13 pixels, and per state the button's pixels}: side=False (SC_PH_PLACE=phase) the stacked 72 x 53
    button, states 0..3 (4 with grey); side=True (SC_PH_PLACE=media) the side-by-side 120 x 53 button, states
    0 / 1 (4 with grey). Transparent columns 0xf81f kept: the build fills them."""
    out = {'label': label(mk2)}
    if side:
        for s in ((0, 1, 4) if grey else (0, 1)):
            out[s] = side_button(mk2, s)
        return out
    for s in range(4):
        out[s] = button(mk2, s)
    if grey:
        out[4] = disabled(mk2)
    return out
