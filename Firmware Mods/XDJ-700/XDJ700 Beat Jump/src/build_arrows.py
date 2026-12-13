#!/usr/bin/env python3
"""build_arrows.py <in app (build_range's output)> <out app> <stock app> <mk2 app>

Stage 3 of the Beat Jump mod: the CDJ-2000NXS2's two 1-beat jump arrow buttons beside the phase
meter, on the XDJ-700's MAIN screen. "< 1 BEAT" left of the phase meter (left of the MASTER CLOCK / MASTER PLAYER
indicator, which the 700 shows at x 179..259 when it syncs to another player), "1 BEAT >" right of the "Bars" labels;
both 70 x 53 at screen y 111..163, x 98..167 and 564..633 (centred on the phase meter, x 260..471, y 119..155: both
buttons 198 px from its centre; the title bar ends at 102, the CUE / LOOP CALL buttons start at x 640).
A tap jumps one beat back / forward, on either page of the PERFORM pads: the buttons press the engine's own
BeatJumpRev1 / BeatJumpFwd1 keys (the keys of the << 1 / >> 1 pads, whose table build_range scales x8 on page 2 of the
PERFORM screen) and the main screen's refresh keeps that table at x1, so the arrows always jump one beat.

How (the GUI tree keeps its stock size, as always):
* The main panel (descriptor 0x08e3be4c, 84 nodes, panel origin screen (98, 76)): node 56, image
  0x16b (72 x 25) at panel (614, 131), kept visible and untouched by the stock.
  It becomes ONE 536 x 53 image: the left button at its left end, the right button at its right end, transparent in
  between (drawn after the phase meter nodes, so it layers above them). Its descriptor gets x 0, y 35 (panel
  coordinates) and our first image id.
  NOT dormant: 0x16b is the CUE/LOOP CALL -> MEMORY - DELETE connector line, 17 of its pixels
  (colour 0x6c33, column 36, rows 4..20 = screen x 748, y 211..227) - the main panel has no image node without ink.
  So the line is drawn by the right CUE/LOOP CALL arrow above it instead: its 6 images (nodes 64..69 of switch group 70,
  72 x 53 at panel (614, 78), right on top of 0x16b's place) come out of the lookup ln_lookup (in front of ours) as one
  72 x 78 image, the arrow's own pixels (from the rest of the lookup chain) and 0x16b's 25 rows below them, copied
  into a RAM slot of their own (LN_SLOT, after build_range's slot) - pixel for pixel the stock picture, whatever
  state the arrow shows. The PERFORM panel draws the same arrow ids with its own 0x16b node at the same offset (the
  8 hot cues stage lengthens that one), so there the copy lands on the line already drawn.
* Three images (normal / left lit / right lit): our own "1 BEAT" buttons (beat_art.py), compressed (img_lz) and unpacked by our image lookup into our own slot (the pads' slot is too
  small). Our lookup goes in front of build_range's; ids FIRST.. = CMAX_R... Five more ids are the greyed looks (a
  button whose 1-beat jump is not buffered yet): they share the three images' streams and the lookup dims the greyed
  button(s) after the unpack (ma_dim).
* ma_touch (the touch chain head, in front of whatever is installed): on the main screen (UI mode 1) a touch in a
  button's rectangle takes the region (0x27 left, 0x28 right) and sets the key bit while held; everything else goes on.
* ma_ui (the screen table's MAIN entry refresh, in front of the stock 0x08dc4830 - the table in use found through the
  manager's literal 0x08dd2dc0, the ROM copy in a stock build, the Shortcut / Filter copy in Combined): after the
  previous refresh it calls build_range's refresh_jtab with multiplier 1 (a compare and return while the table already
  is x1; the PERFORM refresh sets x1 / x8 for its pages), asks build_range's bj_avail for the beats buffered back /
  forward (a track loaded) and greys a button whose count is more, then SetImage node 56 to the image for the pressed /
  greyed buttons when it differs; the choice (0..7) also goes to SEL_A for the PHASE METER STACKED stage.
Where it lives: the 56 KB unpack slot (536 x 53 x 2 = 56,816 B) in free RAM, BJA_SLOT (default 0x09500000: nothing of
the stock or the other mods below 0x09520000, the Colored Waveforms' tables); the code, streams, records and two words in
free 0xff runs of the cave before the image directory (0x080f4400..0x08100000), first fit - BJA_CAVE="lo-hi,lo-hi,.."
limits the runs to ones
no later stage uses (Combined: the runs still 0xff in the finished full, no8hc and flac images AND outside every later
stage's own free-space check: those checks cover the bytes each stage writes, not the whole padding; the
LINK stage still reserves 0x080fe200..0x080fe900). The image does not grow: Combined's full image ends 4 KB under
Key Shift's fixed 0x092f4000.
Chained builds (Combined): BJA_CHAIN=<build_range's syms.json>; the literal holding build_range's lookup is its LK_LIT,
the touch head and the main refresh entry take whatever is installed.
"""
import os, sys, json, struct, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# (only this folder goes on the path, so build_mod, img_lz and sh4asm all come from here)
import build_mod as bm
import img_lz
from sh4asm import Asm

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
D = DATA_RAM - DATA_ROM
MAIN_DESC = 0x08e3be4c                   # the main panel's descriptor (+0x38 table, +0x3c count 84, +0x40 depths)
MAIN_NODE = 56                           # the arrows' node (stock: the connector line 0x16b, now drawn by the CALL arrow)
LINE_IMG = 0x16b                         # the CUE/LOOP CALL -> MEMORY - DELETE connector line (72 x 25, 17 px of 0x6c33)
CALLR_NODES = range(64, 70)              # the right CUE/LOOP CALL arrow: switch group 70's six images, right above it
CALLR_GROUP = 70
LN_SLOT_ALIGN = 0x100
MAIN_SCREEN_VAR = 0x0e73614c             # the main screen object (the perform one is bm.SCREEN_VAR)
SCRTAB_LIT = 0x08dd2dc0                  # the screen manager's table literal (entries {id, panel gi, refresh, exit})
MODE_VAR = 0x0ba371d4
PANEL_X, PANEL_Y = 98, 76                # the main panel's origin on screen (measured: the QUANTIZE button, record (544,156),
                                         # draws at (642,232))
IMG_W, IMG_H = 536, 53                   # the one image: screen x 98..633, y 111..163 (centred on the phase meter, x 260..471,
                                         # y 119..155: both buttons 198 px from its centre; the CUE/LOOP CALL buttons start at x 640)
REC_W, BTN_W = 72, 70                    # the NXS2's records are 72 wide, their buttons 70 (columns 70, 71 transparent)
LEFT_X, RIGHT_X = 98, 564                # the buttons on screen (right = 98 + 536 - 70: its point at x 633)
RIGHT_IX = IMG_W - BTN_W                 # the right record's column 0 in the image (466)
TOP_Y = 111
REG_L, REG_R = 0x27, 0x28                # our touch regions (build_mod's are 0x20..0x26)
KEY_L, KEY_R = (0x5e, 0x04), (0x5d, 0x80)   # raw key buffer byte, bit: BeatJumpRev1, BeatJumpFwd1
STOCK_MAIN_REFRESH = 0x08dc4830
GETNODE, SETIMAGE = bm.GETNODE, bm.SETIMAGE
IMG_OFF = 0x44                           # a node object's image id

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
stock = open(sys.argv[3], 'rb').read()
mk2 = open(sys.argv[4], 'rb').read()
SY = json.load(open(os.environ.get('BJA_CHAIN') or sys.argv[1] + '.syms.json'))
assert 'CMAX_R' in SY and 'ext_lookup' in SY, "build_range ran without its pad part (stock + MK2 apps)"
u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def p32(v): return (v & 0xffffffff).to_bytes(4, 'little')
def p16(v): return (v & 0xffff).to_bytes(2, 'little')
rom = lambda a: a - D if DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM) else a


CAVE_LO, CAVE_HI = 0x080f4400, 0x08100000
runs = []
spec = os.environ.get('BJA_CAVE')
if spec:
    for part in spec.split(','):
        lo, hi = (int(x, 16) for x in part.split('-'))
        runs.append([lo, hi])
else:
    s_ = None
    for a in range(CAVE_LO, CAVE_HI + 1):
        ff = a < CAVE_HI and img[a - B] == 0xff
        if ff and s_ is None:
            s_ = a
        if not ff and s_ is not None:
            if a - s_ >= 64:
                runs.append([s_, a])
            s_ = None
for lo, hi in runs:
    assert all(b == 0xff for b in img[lo - B:hi - B]), 'cave run %#x..%#x is not free' % (lo, hi)
ALLOCS = []


def alloc(n, align=4):
    """n bytes from the first free cave run that fits (zeroed)"""
    for r in runs:
        a = (r[0] + align - 1) & ~(align - 1)
        if a + n <= r[1]:
            img[a - B:a - B + n] = bytes(n)
            r[0] = a + n
            ALLOCS.append((a, n))
            return a
    raise SystemExit('no cave run of %d bytes free (runs left: %s)' % (n, [(hex(a), hex(b)) for a, b in runs]))


SLOT = int(os.environ.get('BJA_SLOT', '0x09500000'), 16)


# ---------------------------------------------------------------- what we chain onto
FIRST = SY['CMAX_R']
PREV_LOOKUP = SY['ext_lookup']
REFRESH_JTAB = SY['refresh_jtab']
LK_LIT = SY['LK_LIT']
assert u32(LK_LIT) == PREV_LOOKUP, "the literal %#x no longer holds build_range's lookup %#x" % (LK_LIT, PREV_LOOKUP)
TOUCH_PREV = u32(bm.TOUCH_LIT)
tbl = rom(u32(SCRTAB_LIT))
assert u32(tbl + 0x10) == 1 and u32(tbl + 0x14) == 0x194, "the screen table's main entry"
UI_LIT = tbl + 0x18
UI_PREV = u32(UI_LIT)
# the node's descriptor record
mtab = rom(u32(MAIN_DESC + 0x38))
assert u32(MAIN_DESC + 0x3c) == 84, "the main panel's node count"
REC = rom(u32(mtab + 4 * MAIN_NODE))
assert img[REC - B] == 1 and struct.unpack_from('<hhH', img, REC - B + 8) == (614, 131, LINE_IMG), \
    "node 56's descriptor: %r" % (struct.unpack_from('<hhH', img, REC - B + 8),)

# ---------------------------------------------------------------- node 56's own picture: the connector line
IMGDIR = bm.IMGDIR_700


def dir_image(buf, i):
    """(w, h, fmt, pixel address, pixels) of stock directory record i"""
    r = IMGDIR + 44 * i
    w, h = struct.unpack_from('<HH', buf, r - B + 4)
    a = IMGDIR + struct.unpack_from('<I', buf, r - B + 32)[0]
    return w, h, buf[r - B + 24], a, struct.unpack_from('<%dH' % (w * h), buf, a - B)


LW, LH, _lf, LINE_PIX, LPX = dir_image(img, LINE_IMG)
assert (LW, LH, _lf) == (72, 25, 2) and LPX == dir_image(stock, LINE_IMG)[4], "image 0x16b: the stock 72 x 25 line"
LINE_INK = [(x, y) for y in range(LH) for x in range(LW) if LPX[y * LW + x] != 0xf81f]
assert LINE_INK == [(36, y) for y in range(4, 21)] and {LPX[y * LW + 36] for y in range(4, 21)} == {0x6c33}, \
    "image 0x16b: the 1 x 17 line at column 36, rows 4..20, colour 0x6c33"
# the right CUE/LOOP CALL arrow: group 70 = nodes 64..69, each 72 x 53 at panel (614, 78), right on top of node 56's place
CALLR_IDS = []
for k in CALLR_NODES:
    r_ = rom(u32(mtab + 4 * k))
    x_, y_, i_ = struct.unpack_from('<hhH', img, r_ - B + 8)
    w_, h_, f_, a_, _ = dir_image(img, i_)
    assert img[r_ - B] == 1 and (x_, y_, w_, h_, f_) == (614, 131 - 53, 72, 53, 2) and a_ % 2 == 0, \
        "main node %d: the right CALL arrow (%d, %d) %#x %dx%d" % (k, x_, y_, i_, w_, h_)
    CALLR_IDS.append(i_)
assert img[rom(u32(mtab + 4 * CALLR_GROUP)) - B] == 6 and len(set(CALLR_IDS)) == 6 and \
    all(i_ < 1019 for i_ in CALLR_IDS), "group 70: six stock arrow images %s" % CALLR_IDS
AW, AH = 72, 53
LN_W, LN_H = AW, AH + LH                 # the arrow with the line below: 72 x 78
# the stock PERFORM panel shows the same ids, with its own 0x16b node 53 rows under them (the copy lands on that line;
# the 8 hot cues stage only lengthens that line downwards)
_ptab = rom(u32(bm.PERF_DESC + 0x38))
_pn = [struct.unpack_from('<hhH', stock, rom(u32(_ptab + 4 * k)) - B + 8) for k in range(bm.PERF_COUNT)
       if stock[rom(u32(_ptab + 4 * k)) - B] == 1]
_pa = {(x_, y_) for x_, y_, i_ in _pn if i_ in CALLR_IDS}
assert len(_pa) == 1 and [(x_, y_ - AH) for x_, y_, i_ in _pn if i_ == LINE_IMG] == list(_pa), \
    "stock PERFORM: the right CALL arrow with its 0x16b line node right below (%s)" % _pa

# ---------------------------------------------------------------- the art: our own "1 BEAT" buttons (beat_art.py)
# (drawn by beat_art.py in the look of the CDJ-2000NXS2's 1 Beat buttons, with the
#  XDJ-1000MK2 caption font; 72 x 53 px records, the corners outside the pentagon black, as the main screen behind them)
KEY = 0xf81f                                              # magenta: transparent
import beat_art                                           # noqa: E402
NXS2 = beat_art.make(mk2)                                 # (name kept: the four button images by tag)
assert sorted(NXS2) == list(range(4)) and all(len(v) == REC_W * IMG_H for v in NXS2.values())
L1, L1P, R1, R1P = range(4)


def compose(lit_left, lit_right):
    """the 536 x 53 image: the left button at column 0, the right one at RIGHT_IX (its two spare columns clipped)"""
    px = [KEY] * (IMG_W * IMG_H)
    left = NXS2[L1P if lit_left else L1]
    right = NXS2[R1P if lit_right else R1]
    for y in range(IMG_H):
        for x in range(REC_W):
            px[y * IMG_W + x] = left[y * REC_W + x]
            if RIGHT_IX + x < IMG_W:
                px[y * IMG_W + RIGHT_IX + x] = right[y * REC_W + x]
    for y in range(IMG_H):                                 # the records' spare columns stay transparent
        assert px[y * IMG_W + BTN_W] == KEY and px[y * IMG_W + BTN_W + 1] == KEY
    return px


IMAGES = [compose(l, r) for l, r in ((0, 0), (1, 0), (0, 1))]
assert IMG_W % 8 == 0
# The greyed arrows (their 1-beat jump not buffered yet, as the PERFORM pads, build_range rg_grey): five more ids that
# share the three images' streams and are dimmed by the lookup after the unpack (ma_dim): the button(s) at one third
# brightness, each channel (c + 1) // 3 - the XDJ-1000MK2's faded pads are its normal ones at a third (its 765 -> 767:
# (168, 200, 216) -> (56, 68, 72)). Per id (left, right) with 0 normal / 1 pressed / 2 greyed: the image whose
# streams it uses and which side(s) are dimmed (bit 0 left, bit 1 right). A greyed button shows no pressed state.
LOOKS = [(0, 0), (1, 0), (0, 1), (2, 0), (2, 1), (0, 2), (1, 2), (2, 2)]
STREAM_OF = [0, 1, 2, 0, 2, 0, 1, 0]
DIM_OF = [0, 0, 0, 1, 1, 2, 2, 3]
SELTAB = [LOOKS.index((l, r)) if (l, r) != (1, 1) else 1 for r in range(3) for l in range(3)]   # [l + 3 r] -> id
assert all(LOOKS[STREAM_OF[i]] == tuple(0 if v == 2 else v for v in LOOKS[i]) for i in range(len(LOOKS)))
assert all(DIM_OF[i] == (LOOKS[i][0] == 2) | (LOOKS[i][1] == 2) << 1 for i in range(len(LOOKS)))
RIGHT_N = IMG_W - RIGHT_IX                               # the right record's columns in the image (70)


def dim565(v):
    """one pixel at a third (rounded), the transparent key kept: as ma_dim"""
    if v == KEY:
        return v
    return ((v >> 11) + 1) // 3 << 11 | (((v >> 5) & 63) + 1) // 3 << 5 | ((v & 31) + 1) // 3


def look(i):
    """the pixels the lookup leaves for arrow image i (0..7)"""
    px = list(IMAGES[STREAM_OF[i]])
    for y in range(IMG_H):
        for x in list(range(REC_W) if DIM_OF[i] & 1 else []) + list(range(RIGHT_IX, IMG_W) if DIM_OF[i] & 2 else []):
            px[y * IMG_W + x] = dim565(px[y * IMG_W + x])
    return px

# ---------------------------------------------------------------- the images in the image: streams, lists, records, slot
SLOT_SZ = IMG_W * IMG_H * 2
assert SLOT % 32 == 0 and SLOT >= B + len(img) and SLOT + SLOT_SZ <= 0x09520000, "the slot: free RAM above the image"
LAST = alloc(4); put32(LAST, 0xffffffff)
TAG0 = 0
# the streams: the base (nothing pressed) in full, the pressed ones as deltas on it (img_lz: d = 0 keeps the buffer's
# pixels; one button differs). An image's list is its chain of streams, 0-terminated, unpacked in turn by the lookup (as
# the Beat Jump pads). Biggest pieces first in the cave.
BASE_OF = [None, 0, 0]
streams = []
for i, px in enumerate(IMAGES):
    bpx = IMAGES[BASE_OF[i]] if BASE_OF[i] is not None else None
    s = img_lz.encode(px, bpx)
    assert img_lz.decode(s, len(px), base=bpx) == px
    streams.append(s)


def chain(i): return (chain(BASE_OF[i]) if BASE_OF[i] is not None else []) + [i]


for i in range(len(IMAGES)):
    assert img_lz.decode_chain(streams, chain(i), IMG_W * IMG_H) == IMAGES[i]
saddr = {}
for i in sorted(range(len(IMAGES)), key=lambda k: -len(streams[k])):
    a = alloc(len(streams[i]), 4); put_bytes(a, streams[i]); saddr[i] = a
lists = []
for i in range(len(IMAGES)):
    ch = chain(i)
    l = alloc(4 * (len(ch) + 1)); put_bytes(l, b''.join(p32(saddr[k]) for k in ch) + p32(0)); lists.append(l)
CTAB = alloc(4 * len(LOOKS)); put_bytes(CTAB, b''.join(p32(lists[STREAM_OF[i]]) for i in range(len(LOOKS))))
recs = bytearray(44 * len(LOOKS) + 4)
for i in range(len(LOOKS)):
    r = 44 * i
    recs[r + 4:r + 6], recs[r + 6:r + 8] = p16(IMG_W), p16(IMG_H)
    recs[r + 24] = 2
    recs[r + 28:r + 32] = p32(i * 44)
    recs[r + 32:r + 36] = p32(SLOT - bm.IMGDIR_700)
EXTDIR = alloc(len(recs)); put_bytes(EXTDIR, bytes(recs))
CMAX = FIRST + len(LOOKS)
SEL = alloc(4); put32(SEL, 0)                       # the arrows image shown (0..7; the PHASE METER STACKED stage reads it)
LZ_BYTES = sum(len(s) for s in streams)

# ---------------------------------------------------------------- the CALL arrow + line: slot, record, tag
# LN_SLOT: free RAM right after build_range's slot (no knob of its own: the chain decides), below the Colored Waveforms'
# tables at 0x09520000; one record (the six ids share it: the switch group shows one at a time, the lookup refills the
# slot when another id comes) and the tag of the id the slot holds.
LN_SZ = LN_W * LN_H * 2
LN_SLOT = (SY['SLOT'] + SY['SLOT_SZ'] + LN_SLOT_ALIGN - 1) & ~(LN_SLOT_ALIGN - 1)
assert LN_W * 2 % 16 == 0, "the 2D engine's row pitch"
for _lo, _n in ((SLOT, SLOT_SZ), (SY['SLOT'], SY['SLOT_SZ']), (SY.get('SLOT_M', 0), SY.get('SLOT_M_SZ', 0))):
    assert LN_SLOT + LN_SZ <= _lo or _lo + _n <= LN_SLOT, "LN_SLOT overlaps the slot at %#x" % _lo
assert LN_SLOT % 32 == 0 and LN_SLOT >= B + len(img) and LN_SLOT + LN_SZ <= 0x09520000, "LN_SLOT: free RAM above the image"
LN_LAST = alloc(4); put32(LN_LAST, 0xffffffff)
LN_REC = alloc(44)
_rr = bytearray(44)
_rr[4:6], _rr[6:8], _rr[24] = p16(LN_W), p16(LN_H), 2
_rr[28:32] = img[IMGDIR + 44 * CALLR_IDS[0] + 28 - B:IMGDIR + 44 * CALLR_IDS[0] + 32 - B]
_rr[32:36] = p32(LN_SLOT - IMGDIR)
put_bytes(LN_REC, bytes(_rr))

# ---------------------------------------------------------------- the code
# our lookup: build_mod's chained template with the unpacker (img_lz, prefix ma) and, after an image's streams, the dim
# pass of the greyed ids (DIM_OF[index]: ma_dim; r4 = the index, r5 = the pixels' end are kept for the write-back)
MA_POST = """    mova    MD_dimof, r0
    mov.b   @(r0,r4), r0
    tst     r0, r0
    bt      ma_nodim
    bsr     ma_dim
    nop
ma_nodim:
"""
MA_DIM = f"""ma_dim:                             ; r0 = 1 left / 2 right / 3 both: those buttons of the image in the slot at a third of
    sts.l   pr, @-r15               ; their brightness (each channel (c + 1) / 3 as (c + 1) * 86 >> 8, the key colour
    mov.l   r4, @-r15               ; kept); r4, r5 kept
    mov.l   r5, @-r15
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov     r0, r8
    mov.l   MD_slot, r6             ; row 0
    mov.w   MD_key, r4
    extu.w  r4, r4
    mov     #86, r5
    mov     #{IMG_H}, r7
md_row:
    mov     r8, r0
    tst     #1, r0
    bt      md_right
    mov     r6, r1
    mov     #{REC_W}, r2            ; the left record's columns
    bsr     md_run
    nop
md_right:
    mov     r8, r0
    tst     #2, r0
    bt      md_next
    mov.w   MD_rx, r1
    add     r6, r1
    mov     #{RIGHT_N}, r2          ; the right record's columns
    bsr     md_run
    nop
md_next:
    mov.w   MD_pitch, r0
    add     r0, r6
    dt      r7
    bf      md_row
    mov.l   @r15+, r9
    mov.l   @r15+, r8
    mov.l   @r15+, r5
    mov.l   @r15+, r4
    lds.l   @r15+, pr
    rts
    nop
md_run:                             ; r1 = the first pixel, r2 = pixels
    mov.w   @r1, r3
    extu.w  r3, r3
    cmp/eq  r4, r3
    bt      md_skip                 ; transparent
    mov     r3, r0
    shlr8   r0
    shlr2   r0
    shlr    r0
    add     #1, r0
    mul.l   r5, r0
    sts     macl, r9
    shlr8   r9
    shll8   r9
    shll2   r9
    shll    r9                      ; red
    mov     r3, r0
    shlr2   r0
    shlr2   r0
    shlr    r0
    and     #63, r0
    add     #1, r0
    mul.l   r5, r0
    sts     macl, r0
    shlr8   r0
    shll2   r0
    shll2   r0
    shll    r0
    or      r0, r9                  ; green
    mov     r3, r0
    and     #31, r0
    add     #1, r0
    mul.l   r5, r0
    sts     macl, r0
    shlr8   r0
    or      r0, r9                  ; blue
    mov.w   r9, @r1
md_skip:
    dt      r2
    bf/s    md_run
    add     #2, r1
    rts
    nop
    .align 4
MD_slot:
    .long {SLOT:#x}
MD_key:
    .word {KEY:#x}
MD_rx:
    .word {RIGHT_IX * 2}
MD_pitch:
    .word {IMG_W * 2}
    .align 4
MD_dimof:
{chr(10).join('    .byte %d' % v for v in DIM_OF)}
    .align 4
"""
MA_LOOKUP = bm.EXT_LOOKUP_CHAINED.replace(bm.UNPACK_MARK, img_lz.unpack_body('ma', post=MA_POST)).replace(
    bm.UNPACK_SUB_MARK, img_lz.unpack_sub('ma') + MA_DIM)
assert MA_LOOKUP != bm.EXT_LOOKUP_CHAINED and 'ma_dim' in MA_LOOKUP
SRC = f"""
; ---- the lookup chain's head: the right CUE/LOOP CALL arrow's six ids come back as one 72 x 78 image in
; LN_SLOT, the arrow's own pixels (from the rest of the chain) with the stock connector line 0x16b's 72 x 25 below them
; (stock node 56's picture, which node 56 no longer draws); all other ids go on to ext_lookup unchanged. Entered as the
; stock enters its lookup: macl pushed, r4 = id.
ln_lookup:
    mova    LN_ids, r0
    mov     #{len(CALLR_IDS)}, r2
ln_find:
    mov.w   @r0+, r1
    cmp/eq  r1, r4
    bt      ln_hit
    dt      r2
    bf      ln_find
    bra     ext_lookup
    nop
ln_hit:
    mov.l   LN_last, r1
    mov.l   @r1, r0
    cmp/eq  r4, r0
    bt      ln_have                 ; LN_SLOT holds this id already
    sts.l   pr, @-r15
    mov.l   r4, @-r15
    mov     #-1, r0
    mov.l   r0, @r1                 ; LN_SLOT is no image while it is filled
    sts.l   macl, @-r15             ; the arrow from the rest of the chain, entered as the stock enters it
    bsr     ext_lookup
    nop
    mov.l   @r15+, r4
    lds.l   @r15+, pr
    tst     r0, r0
    bt      ln_ret                  ; no image: r0 = 0, as the stock
    mov.l   @(4,r0), r1             ; w | h << 16
    mov.l   LN_wh, r2
    cmp/eq  r2, r1
    bf      ln_ret                  ; not the 72 x 53 arrow: its own record, no line
    mov.l   @(12,r0), r5            ; its pixels
    mov.l   LN_slot, r6
    mov.w   LN_n1, r7
ln_c1:
    mov.w   @r5+, r1
    dt      r7
    mov.w   r1, @r6
    bf/s    ln_c1
    add     #2, r6
    mov.l   LN_line, r5             ; the line's 72 x 25 right below
    mov.w   LN_n2, r7
ln_c2:
    mov.w   @r5+, r1
    dt      r7
    mov.w   r1, @r6
    bf/s    ln_c2
    add     #2, r6
    mov     r6, r5
    mov.l   LN_slot, r6             ; write the lines back to RAM for the 2D engine (as img_lz's unpacker)
ln_wb:
    .word   0x06a3                  ; ocbp @r6
    add     #32, r6
    cmp/hs  r5, r6
    bf      ln_wb
    .word   0x00ab                  ; synco
    mov.l   LN_last, r1
    mov.l   r4, @r1                 ; LN_SLOT holds this id
ln_have:
    mov.l   LN_rec, r6              ; the stock lookup's tail fills the record (+12 = LN_SLOT) and returns it
    mov     #24, r0
    mov.l   LN_imgbase, r5
    mov.l   LN_reentry, r1
    jmp     @r1
    nop
ln_ret:
    rts
    lds.l   @r15+, macl
    .align 4
LN_last:
    .long {LN_LAST:#x}
LN_wh:
    .long {AW | AH << 16:#x}
LN_slot:
    .long {LN_SLOT:#x}
LN_line:
    .long {LINE_PIX:#x}
LN_rec:
    .long {LN_REC:#x}
LN_imgbase:
    .long {IMGDIR:#x}
LN_reentry:
    .long 0x08b29728
LN_n1:
    .word {AW * AH}
LN_n2:
    .word {LW * LH}
    .align 4
LN_ids:
{chr(10).join('    .word %#x' % i_ for i_ in CALLR_IDS)}
    .align 4

""" + MA_LOOKUP + f"""
; ---- the touch chain head: r4 touching, r5 x, r6 y, r7 raw key buffer. On the main screen a touch in a button takes
; the region and presses the engine's beat jump key while held; everything else goes on to the previous handler.
ma_touch:
    tst     r4, r4
    bt      ma_tprev                ; a release: the stock resets the region
    mov.l   T_region, r1
    mov.l   @r1, r0
    cmp/eq  #{REG_L}, r0
    bt      ma_tleft
    cmp/eq  #{REG_R}, r0
    bt      ma_tright
    cmp/eq  #0x1e, r0
    bf      ma_tprev                ; held on another region
    mov.l   T_mode, r1
    mov.l   @r1, r0
    cmp/eq  #1, r0
    bf      ma_tprev                ; not the main screen
    mov     r6, r2
    add     #-{TOP_Y}, r2
    mov     #{IMG_H}, r1
    cmp/hs  r1, r2
    bt      ma_tprev                ; y outside the buttons
    mov     r5, r2
    add     #-{LEFT_X}, r2
    mov     #{BTN_W}, r1
    cmp/hs  r1, r2
    bf      ma_tnewl
    mov.w   T_rightx, r1
    mov     r5, r2
    sub     r1, r2
    mov     #{BTN_W}, r1
    cmp/hs  r1, r2
    bt      ma_tprev                ; between or beyond the buttons
    mov.l   T_region, r1
    mov     #{REG_R}, r0
    bra     ma_tright
    mov.l   r0, @r1
ma_tnewl:
    mov.l   T_region, r1
    mov     #{REG_L}, r0
    mov.l   r0, @r1
ma_tleft:                           ; BeatJumpRev1
    mov     #{KEY_L[0]}, r0
    mov.b   @(r0,r7), r1
    mov     #{KEY_L[1]}, r2
    or      r2, r1
    rts
    mov.b   r1, @(r0,r7)
ma_tright:                          ; BeatJumpFwd1
    mov     #{KEY_R[0]}, r0
    mov.b   @(r0,r7), r1
    mov     #{KEY_R[1] - 256}, r2
    or      r2, r1
    rts
    mov.b   r1, @(r0,r7)
ma_tprev:
    mov.l   T_prev, r1
    jmp     @r1
    nop
    .align 4
T_region:
    .long {bm.REGION_VAR:#x}
T_mode:
    .long {MODE_VAR:#x}
T_prev:
    .long {TOUCH_PREV:#x}
T_rightx:
    .word {RIGHT_X}
    .align 4

; ---- the main screen's refresh: the previous one, the jump table at x1, then node 56's image = FIRST + the pressed button
ma_ui:
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    mov.l   U_prev, r0
    jsr     @r0
    nop
    mov.l   U_fpmask, r14
    mov.l   U_jtab, r1
    mov     #1, r4                  ; the arrows jump one beat: build_range's refresh_jtab(1) (a compare while it is)
    jsr     @r1
    nop
    mov.l   U_screen, r0
    mov.l   @r0, r8
    tst     r8, r8
    bt      ma_uret
    mov     #0, r9                  ; r9 = left state + 3 x right state (0 normal, 1 pressed, 2 greyed)
    mov.l   U_region, r0
    mov.l   @r0, r0
    cmp/eq  #{REG_L}, r0
    bf      ma_u2
    add     #1, r9
ma_u2:
    cmp/eq  #{REG_R}, r0
    bf      ma_u3
    add     #3, r9
ma_u3:
    mov.l   U_pstate, r0
    mov.l   @r0, r0
    tst     r0, r0
    bt      ma_u5                   ; no track: no grey
    mov     #1, r4                  ; back: greyed while its count (the table's 1-beat entry) is more than is buffered
    mov.l   U_avail, r0
    jsr     @r0
    nop
    mov.l   U_jt, r1
    mov.l   @r1, r1
    cmp/gt  r0, r1
    bf      ma_u4
    mov     r9, r0
    cmp/eq  #1, r0                  ; (r9 1: the left pressed; 0 / 3: not)
    mov     #2, r1                  ; normal -> greyed
    bf      ma_u3a
    mov     #1, r1                  ; pressed -> greyed
ma_u3a:
    add     r1, r9
ma_u4:
    mov     #0, r4                  ; forward
    mov.l   U_avail, r0
    jsr     @r0
    nop
    mov.l   U_jt, r1
    mov.l   @(8,r1), r1
    cmp/gt  r0, r1
    bf      ma_u5
    mov     #3, r0
    cmp/hs  r0, r9                  ; (the left part is 0..2)
    mov     #6, r1                  ; normal -> greyed
    bf      ma_u4a
    mov     #3, r1                  ; pressed -> greyed
ma_u4a:
    add     r1, r9
ma_u5:
    mova    U_seltab, r0
    mov.b   @(r0,r9), r9            ; the arrows image (0..7)
    mov.l   U_sel, r1
    mov.l   r9, @r1                 ; (the PHASE METER STACKED stage shows the same)
    mov.w   U_first, r0
    add     r0, r9                  ; r9 = the image wanted
    mov     r8, r4
    mov     #{MAIN_NODE}, r5
    mov.l   U_getnode, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
    tst     r0, r0
    bt      ma_uret
    mov     r0, r2
    mov     #{IMG_OFF}, r0
    mov.l   @(r0,r2), r1
    cmp/eq  r9, r1
    bt      ma_uret
    mov     r8, r4
    mov     #{MAIN_NODE}, r5
    mov     r9, r6
    mov.l   U_setimage, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
ma_uret:
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8
    .align 4
U_prev:
    .long {UI_PREV:#x}
U_fpmask:
    .long 0xffe7ffff
U_screen:
    .long {MAIN_SCREEN_VAR:#x}
U_region:
    .long {bm.REGION_VAR:#x}
U_getnode:
    .long {GETNODE:#x}
U_setimage:
    .long {SETIMAGE:#x}
U_jtab:
    .long {REFRESH_JTAB:#x}
U_pstate:
    .long {SY['PSTATE']:#x}
U_avail:
    .long {SY['bj_avail']:#x}
U_jt:
    .long {SY['JTAB'] | 0xa0000000 | 8:#x}
U_sel:
    .long {SEL:#x}
U_first:
    .word {FIRST}
    .align 4
U_seltab:
{chr(10).join('    .byte %d' % v for v in SELTAB + [0] * (len(SELTAB) & 1))}
    .align 4
"""
CODE = alloc(0x400, 4)
asm = Asm(CODE, {'FIRST': FIRST, 'CMAX': CMAX, 'EXTDIR': EXTDIR, 'PREV_LOOKUP': PREV_LOOKUP,
                 'MA_CTAB': CTAB, 'MA_LAST': LAST, 'MA_SLOT': SLOT, 'MA_TAG0': TAG0})
asm.src(SRC)
code = asm.assemble()
assert len(code) <= 0x400, hex(len(code))
put_bytes(CODE, code)
L = asm.labels

# ---------------------------------------------------------------- the patches
put32(LK_LIT, L['ln_lookup'])                       # the CALL arrow + line, then our lookup, in front of build_range's
put32(bm.TOUCH_LIT, L['ma_touch'])                  # the touch chain head
put32(UI_LIT, L['ma_ui'])                           # the main screen's refresh
struct.pack_into('<hhH', img, REC - B + 8, LEFT_X - PANEL_X, TOP_Y - PANEL_Y, FIRST)   # node 56: our place and image

assert len(img) == len(src), "the image must not grow"
open(sys.argv[2], 'wb').write(img)
syms = dict(SY)
syms.update({'FIRST_A': FIRST, 'CMAX_A': CMAX, 'EXTDIR_A': EXTDIR, 'CTAB_A': CTAB, 'SLOT_A': SLOT, 'SLOT_A_SZ': SLOT_SZ,
             'LAST_A': LAST, 'TAG0_A': TAG0, 'SEL_A': SEL, 'LOOKS_A': LOOKS, 'STREAM_OF_A': STREAM_OF, 'DIM_OF_A': DIM_OF,
             'SELTAB_A': SELTAB, 'CODE_A': CODE, 'labels3': L, 'ma_touch': L['ma_touch'], 'ma_ui': L['ma_ui'],
             'ma_lookup': L['ln_lookup'], 'ma_ext_lookup': L['ext_lookup'], 'LK_LIT_A': LK_LIT, 'TOUCH_PREV_A': TOUCH_PREV, 'UI_LIT_A': UI_LIT,
             'UI_PREV_A': UI_PREV, 'REC_A': REC, 'MAIN_NODE': MAIN_NODE, 'MAIN_SCREEN_VAR': MAIN_SCREEN_VAR,
             'REG_L': REG_L, 'REG_R': REG_R, 'ARROWS': dict(left=(LEFT_X, TOP_Y, BTN_W, IMG_H), right=(RIGHT_X, TOP_Y, BTN_W, IMG_H)),
             'IMG_WH': (IMG_W, IMG_H), 'BASE_OF': BASE_OF, 'STREAMS_A': [saddr[i] for i in range(len(IMAGES))], 'END_A': B + len(img), 'ALLOCS_A': ALLOCS, 'CAVE_RUNS_A': spec or 'scan',
             'LN_SLOT': LN_SLOT, 'LN_SZ': LN_SZ, 'LN_WH': (LN_W, LN_H), 'LN_REC': LN_REC, 'LN_LAST': LN_LAST,
             'LN_IDS': CALLR_IDS, 'LN_LINE_IMG': LINE_IMG, 'LN_LINE_PIX': LINE_PIX, 'ln_lookup': L['ln_lookup']})
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=0)
print(f"arrows: images {FIRST}..{CMAX - 1} ({len(LOOKS)} on {len(IMAGES)} images' streams, {IMG_W}x{IMG_H}, {LZ_BYTES} B compressed, slot {SLOT:#x}), "
      f"code {CODE:#x} ({len(code)} B): lookup {L['ln_lookup']:#x} / {L['ext_lookup']:#x} (lit {LK_LIT:#x} <- {PREV_LOOKUP:#x}), "
      f"CALL arrow ids {[hex(i) for i in CALLR_IDS]} + line {LINE_IMG:#x} -> {LN_W}x{LN_H} in {LN_SLOT:#x}, "
      f"touch {L['ma_touch']:#x} (<- {TOUCH_PREV:#x}), main refresh {L['ma_ui']:#x} (table {tbl:#x}, <- {UI_PREV:#x}), "
      f"node {MAIN_NODE} record {REC:#x} -> ({LEFT_X - PANEL_X}, {TOP_Y - PANEL_Y}) id {FIRST}; "
      f"{sum(n for _, n in ALLOCS)} B in the cave ({len(ALLOCS)} pieces), the image unchanged in size")
print("sha256", hashlib.sha256(img).hexdigest())
