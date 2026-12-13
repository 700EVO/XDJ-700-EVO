"""XDJ-700 v1.15: MK2 HOT CUE MARKERS (Tweaks stage 6) - the hot cues on the overview and on the detail waveforms drawn the
XDJ-1000MK2 way: an 11 x 10 box in the cue's colour with the letter cut out in black, instead of the 700's triangles + letter.

Built on the output of the earlier stages (chainable); see ../docs/markers_FINDINGS.md.

What the MK2 draws
------------------
* One box per hot cue: 11 x 10 px filled with the cue colour, the MK2 letter image (964 + letter, 16 x 9, colour 0x0841, row 0
  and columns 0-1 / 9-10 transparent) drawn on top at the same corner, so the letter sits inside a 1 px top / 2 px side border.
* Detail waveform (main screen): a box above and below the waveform at the cue's column (canvas rows 0..9 and 132..141), centred
  on it; PERFORM screen: above only. Overview: a box above (bitmap rows 0..9) and below (rows 50..59) at the cue's x. Memory cues
  and the cue point are drawn in the MK2's look too (MARKERS_MK2CUES, below); with MARKERS_MK2CUES=0 they keep the 700's triangles.

How it is done here
-------------------
* Detail, main screen (FUN_08dc39b6) and PERFORM (FUN_08dc2754): their per-column marker routines (FUN_08dc4136 /
  FUN_08dc2e56, called with the screen column, the column's waveform entry and the entries per column) get a capture step
  that notes, per letter, the column whose entry window [entry - n/2, entry - n/2 + n) holds the cue (the window the stock
  routine scans; the box's left edge = that column - 4, as the MK2 places it). The main routine's entry already belongs to stage 1 (its colour pre-hook); the capture is chained behind it
  through stage 1's continuation literal. After the column loop, right before the marker strips are laid onto the canvas
  (0x08dc3f4a / 0x08dc2cd4, 6 instructions each, replayed afterwards), a post-pass clears the strip pixels under every box
  and draws the boxes into the canvas. The playhead line comes after, so it stays on top, as on the MK2.
* The stock triangles come from two flag families per entry: the track's cue list (u16 bits 0x20 / 0x40 / 0x80 = A / B / C,
  with byte +2 bit 0 / 1: the triangle in the upper strip) and the deck's cue slots (bits 0x100 / 0x200 / 0x400, byte +2
  bit 2 / 3: the lower strip). For a cue recorded on the player the two need not sit in the same column, and the slot family
  can come alone (a recorded A - C would still show the 700's flag). So the capture takes a letter
  from either family (the list's column wins within a frame), and it marks every column whose window holds a stock hot cue
  triangle (byte +2 bits 0..3, either family, also with the 8-cue table): the post-pass clears those strip columns as it
  clears them under a box. No stock hot cue triangle is left on the detail waveforms.
* Overview (FUN_08dbab58): a wrapper in front of whatever owns the entry (the stock drawer, or the 8 hot cues stage's wrapper)
  collects the stock A / B / C markers of the marker list (both families: bits 0x20 / 0x40 / 0x80 and 0x100 / 0x200 / 0x400,
  x at +4), hides
  those bits from the drawer (restored afterwards), runs it, then draws the boxes through the stock image helper FUN_08db5c84,
  entered after its image lookup with our own records (16 x 10 RGB565 box images, recoloured when the colour changes, written
  through P2 + ocbi + synco), and draws the cue point markers again on top (the stock draws them last).
* Colours: always the cue's rekordbox colour, read from the track's hot cue list (its PCP2 colour block), whatever HOT CUE
  COLOR says - as the MK2 draws its boxes (its option only drives the pad LEDs). A cue without a colour (made on the player):
  green.
* Hot loops: the MK2 draws a hot LOOP with the same box and letter as a plain hot cue (no span, no
  loop-end marker); only a loop WITHOUT a stored colour differs: orange 0xfb80 (LOOPCOL) where a plain cue is green. A stored
  colour still wins. The loop letters (mk_lp): the 8 hot cues stage's VAR_LOOPMASK with the 8-cue table, else the stock
  flags' loop bits (detail: byte +2 bit 1 = the cue list's, bit 3 = the deck slots'; overview: the list entry's +8 bit 0).
* Letters: the stock A / B / C, or with TW_HC8_SYMS=<the 8 hot cues stage's syms> (the combined build) all 8 letters from that
  stage's cue table (present mask VAR_MASK, positions MSTAB in ms; waveform entries = floor(3 * ms / 20), 150 per second,
  the stock cue service's rule (FUN_08cfb754) for the deck list the stock flags come from; overview x = entries * 500 /
  length, at most 500, the stock flag builder's x (FUN_08db5e6a, MK2 the same); the 8 hot cues stage's ov_markers
  computes the same). Its own overview markers (ov_markers) are switched off then. Without an 8-cue table (no .EXT list)
  the stock A / B / C are used. With HC4_OVERVIEW=0 in that stage's syms (Combined) stage 2
  has no overview layer and leaves the drawer entry stock: this stage hooks it itself (mk_ovtramp) and draws every box.
* The MK2's two overview rows are two
  families: the UPPER = the track's hot cue list, the LOWER = the deck slots holding the LOADED track's cues, each in its
  own colour. A cue without a stored colour: main detail (both rows) + PERFORM 0x07e0 (plain) / 0xfb80 (loop), overview
  upper 0x0700 / 0xfb80, overview lower 0x07e0 / 0xfc60 (the slot's (0,255,0) / (255,140,0), for every colourless cue,
  recorded or from the stick). A stored colour (stage 1's valid bit 0x80000000) on every row. With HOT CUE AUTO LOAD off and
  carried pads the lower rows (overview, main detail) are empty. MARKERS_MK2GREEN=1 (default): the MK2 greens (0 = DEFCOL
  everywhere); MARKERS_LOWROW=1 (default): the lower overview row from its own 8 box images (runtime RAM LOWPIX
  0x0952c000..0x0952ca00, P2 + ocbi + synco; painted colours LASTCOL2 start at KEY) in the slot colours, and with the 8-cue
  table the lower rows only for hc4's VAR_MASK & VAR_LOADED (mk_lowm; while a load's decision is still to come - hc4 takes
  it in the first PERFORM refresh after the stub's VAR_REBUILT - the letters it will give: the deck's auto-load byte, or
  on the 8 Hot Cue Preload builds the carry-over hook's CO_PEEK, pre8.py co_peek). Both 0 = the plain look (one green
  everywhere, no lower row).
* Code / tables: two 4 KB pages after the input image.

usage: build_markers.py <in app (previous stage)> <out app> <XDJ-1000MK2 app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
IMG_END = 0x091bd788

# ------------------------------------------------------------------------------------------------ stock addresses
DETAIL, DETAIL_CONT = 0x08dc4136, 0x08dc4140          # main screen per-column marker routine (5 pushes displaced)
PCOL, PCOL_CONT = 0x08dc2e56, 0x08dc2e60              # PERFORM per-column marker routine
PUSHES5 = [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6]    # mov.l r8..r12,@-r15
DPOST, DPOST_RES = 0x08dc3f4a, 0x08dc3f56             # main: strip overlay set-up (after the mirror copy)
DPOST_STOCK = [0xec05, 0xd82f, 0x59f3, 0xda2f, 0xdd30, 0xde30]
DPOST_LITS = (0x08dc400c, 0x08dc4010, 0x08dc4014, 0x08dc4018)   # r8 bottom strip, r10 top strip, r13 / r14 bottom rows
PPOST, PPOST_RES = 0x08dc2cd4, 0x08dc2ce0             # PERFORM: strip overlay set-up (the column loop's exit)
# (the cue walk) the post-passes resume after the strip overlays (main 0x08dc3f56..0x08dc3f9c, PERFORM 0x08dc2ce0..0x08dc2d08:
# the strips hold no pixel); every register the rasterizers read after these points is loaded there first
DPOST_SKIP, PPOST_SKIP = 0x08dc3f9e, 0x08dc2d0a
# the per-column call blocks: mov.l GATE,r1 / mov.l @r1,r2 / tst / bt / two frame loads / bsr routine / its delay slot, then
# the FPSCR mask (kept); `bra` to the mask + nop skips the gate test and the call
DCALL, DCALL_STOCK = 0x08dc3ee8, [0xd144, 0x6212, 0x2228, 0x8907, 0x56f4, 0x54f7, 0xb11f, 0x55f9, 0x026a]
PCALL, PCALL_STOCK = 0x08dc2cac, [0xd17e, 0x6212, 0x2228, 0x8907, 0x56f4, 0x54f7, 0xb0cd, 0x55f9, 0x026a]
GATE = 0x0e734e00                                     # the flag builder's word: the frame's cue flags are valid
QW_LIT_D, QW_LIT_P = 0x08dc3a60, 0x08dc27e8           # Tweaks stage 12's window routine literal in each rasterizer
PPOST_STOCK = [0xed04, 0xecfc, 0x4d18, 0xe105, 0x7df0, 0xde73]
PPOST_LIT, P_CANVAS_LIT = 0x08dc2eac, 0x08dc2e9c      # PERFORM strip / canvas
CNT_VAR, FLAGS_OFF = 0x0ba3c050, 0x2ee10              # waveform entries: last index, +0x2ee10 -> 8-byte flags per entry
OV, OV_RES = 0x08dbab58, 0x08dbab64                   # overview drawer (6 pushes displaced)
OV_STOCK = [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6]
OV_LIST, OV_BMP = 0x0ba6ca8c, 0x0e735638              # marker list (101 x 16 bytes), overview bitmap
HELPER, HELPER_RES = 0x08db5c84, 0x08db5c9a           # FUN_08db5c84(bitmap, x, y, image): entered after its image lookup
HELPER_STOCK = [0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x7fb8, 0xd132, 0x6c43, 0x6473, 0x6d63, 0x410b, 0x6e53]
ACCESSOR = 0x08b29708
CTXPTR = 0x09826be4                                   # RAM word: the loaded track's context (as stage 1 reads it)
HC_COUNT_OFF, HC_ARR_OFF = 0x1388, 0x138c             # ctx+: hot cue list count / pointer (0x38-byte entries)
UDIV = 0x08e1c09c                                     # r0 = r1 / r0 (keeps r2)
LEN_VAR = 0x0ba6d0dc                                  # track length in waveform entries (as the 8 hot cues stage reads it)
IMGDIR, TEMPLATE_IMG = 0x08100000, 469                # a stock RGB565 record to copy (the overview letter A)
FPMASK = 0xffe7ffff
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)                # mov.l @(1,pc),r0 / jmp @r0 / nop

# ------------------------------------------------------------------------------------------------ the look
PITCH = 0x3f0                                         # detail canvases: 504 px RGB565 rows
BOT_ROW = 132                                         # main detail: lower box rows 132..141 (the MK2's 302..311 vs 170..179)
BOX_DX = -4                                           # detail: box left = the cue's column - 4 (the MK2: its 2 px bar tick under
                                                      # the box at box columns 4..5)
OV_DX, OV_Y_TOP, OV_Y_BOT = 4, 0, 50                  # overview: image left = marker x + 4: its column 0 black, the box in
                                                      # columns 1..11 = x + 5 .. x + 15 (= the MK2's
                                                      # overview drawer FUN_09527926, which fills a black 12 x 10 rect at x + 4
                                                      # (0x09527c1a mov.l @(4,r9),r2 / add #4,r2, w 12, h 10), then the colour
                                                      # 11 x 10 at x + 5 (0x09527daa add #1) and the letter image at x + 5
                                                      # (0x09527de0 / 0x09527dec add #5,r5))
OV_BLACK = 0x0000                                     # the image's column 0: the MK2's black rect's first column
INK = 0x0841                                          # the MK2 letter colour
DEFCOL = 0x1fe0                                       # a cue without a rekordbox colour: green (24,255,0)
LOOPCOL = 0xfb80                                      # a hot LOOP without a stored colour: the MK2's orange - its
                                                      # detail routines FUN_095351ba / FUN_09532c62 fill a byte +4 bit 1 / bit 3
                                                      # (loop) box with 0xfb80 (literals 0x0953552c / 0x095357b8 / 0x095330b0)
                                                      # unless the entry's colour word is type 9 (RGB), a bit 0 / bit 2 (plain)
                                                      # box with 0x07e0; its overview FUN_09527926: loop -> colour type 3
                                                      # (255,113,0) = 0xfb80, plain -> type 5 (0,227,0). = the stock 700's loop
                                                      # triangles 467 / 483 (0xfb80). Same box and letter art for both kinds.
KEY = 0xf81f
MK2_DIR, MK2_GLYPH = 0x08120000, 964                  # MK2 letter images A..H = 964..971 (16 x 9)
# MK2-exact colours of a hot cue WITHOUT a stored colour, and the overview's lower row.
# Stock XDJ-1000MK2 (list 0x0e31f5ec = the track's hot cue list,
# 0x0e31f4cc = the deck-slot list, slot records 0x0d5adf68 + s * 0x6c):
#   * the overview draws two rows: the UPPER from the track's hot cue list (FUN_09527926: colour type 9 = the stored RGB, else
#     type 3 (255,113,0) = 0xfb80 for a loop, type 5 (0,227,0) = 0x0700 for a plain cue), the LOWER from the deck slots that
#     hold the LOADED track's cues (the handler 0x09538522..46 drops another track's slot) in the slot's colour: the stored
#     RGB, else (0,255,0) = 0x07e0 (code 0x15) for a plain cue, (255,140,0) = 0xfc60 (code 0x24) for a loop - for EVERY cue
#     without a stored colour (recorded on the player or a colourless stick cue: the slots rebuilt from the stick get the same
#     defaults), the main detail (both rows) and PERFORM 0x07e0 / 0xfb80 (literals 0x0953552c / 0x095357b8 / 0x095330b0);
#   * HOT CUE AUTO LOAD off (pads carried from another track): the lower overview row and the main detail's lower row are
#     empty, the upper rows and PERFORM show the loaded track's stored cues.
# MARKERS_MK2GREEN=1 (default): the three MK2 defaults for a plain cue (0 = DEFCOL 0x1fe0 everywhere);
# MARKERS_LOWROW=1 (default): the lower overview row in the slot colours (own box images, BOXPIX2 in runtime RAM) and, with the
# 8-cue table, the lower rows (overview + main detail) only for the pads holding the loaded track's cue (hc4 VAR_MASK &
# VAR_LOADED). Both 0 = the plain look. "Stored colour" = the 0x80000000 valid bit of stage 1's
# get_colours words (COLPEND over COLCACHE; never a test of the 565 value: a stored (26,255,0) is 0x1fe0 = DEFCOL).
MK2GREEN = int(os.environ.get('MARKERS_MK2GREEN', '1'), 0)
LOWROW = int(os.environ.get('MARKERS_LOWROW', '1'), 0)
assert MK2GREEN in (0, 1) and LOWROW in (0, 1), "MARKERS_MK2GREEN / MARKERS_LOWROW: 0 or 1"
# MARKERS_ZORDER=1 (default): the detail markers in the XDJ-1000MK2's drawing order (see mk_zpost below)
ZORDER = int(os.environ.get('MARKERS_ZORDER', '1'), 0)
assert ZORDER in (0, 1), "MARKERS_ZORDER: 0 or 1"
# MARKERS_MK2CUES=1 (default): the memory cues and the cue point in the XDJ-1000MK2's look (its
# own images, sizes and rows; see the "MK2 memory cue / cue point look" block below). 0 = the stock 700 look.
MK2CUES = int(os.environ.get('MARKERS_MK2CUES', '1'), 0)
assert MK2CUES in (0, 1), "MARKERS_MK2CUES: 0 or 1"
assert not MK2CUES or ZORDER, "MARKERS_MK2CUES=1 needs MARKERS_ZORDER=1 (mk_zpost replays the items)"
# the cue walk (both knobs 1): every memory cue / cue point / box is drawn by mk_zpost straight onto the canvas, so nothing
# needs the stock per-column cue routines any more (their strip images were all cleared again). The rasterizers' per-column
# calls are skipped (FUN_08dc4136 / FUN_08dc2e56 keep their bytes, never called), and the post-pass walks the frame's cues
# itself once per frame (mk_walk): the same letters, LOFF / CUEB and items as the per-column capture, in the same order.
# The marker strips get no pixel then: no ERASE map, no region maps, no strip clears, and the post-pass resumes after the
# stock strip overlays. The frame's first / end column come from Tweaks stage 12's window blocks (below): either knob 0, or
# no stage 12 in front (the DSP mod's chain), keeps the per-column capture behind the stock routines.
WALK = bool(ZORDER and MK2CUES)
BOXPIX_RAM = 0x0952ca00                               # (MK2CUES) the 8 upper overview box images in runtime RAM (8 x 320 B, painted
CUEPIX = 0x0952d400                                   # at the first use: LASTCOL starts at KEY) and the MK2 memory cue / cue point
CUEPIX_LEN = 8 * 192 + 2 * 192 + 2 * 256              # images (painted once at run time): the free gap 0x0952ca00..0x09530000
CUEPIX_END = CUEPIX + CUEPIX_LEN                      # after LOWPIX, below route B's NEWREC (Combined ram_map, region rows s14)
MK2_DEF_DETAIL, MK2_DEF_UPPER, MK2_DEF_LOWER, MK2_LOOP_LOWER = 0x07e0, 0x0700, 0x07e0, 0xfc60
DEF_D = MK2_DEF_DETAIL if MK2GREEN else DEFCOL        # main detail (both rows) + PERFORM, plain cue
DEF_U = MK2_DEF_UPPER if MK2GREEN else DEFCOL         # overview upper row, plain cue
DEF_L = MK2_DEF_LOWER if MK2GREEN else DEFCOL         # overview lower row, plain cue
LOOP_L = MK2_LOOP_LOWER if LOWROW else LOOPCOL        # overview lower row, loop
SPLIT = bool(MK2GREEN or LOWROW)                      # the overview has its own colour table(s) (COLOV)
LOWPIX = 0x0952c000                                   # (LOWROW) the 8 lower box images, 8 x 320 B, painted at run time: in the
LOWPIX_END = LOWPIX + 8 * 320                         # free RAM gap 0x0952b010..0x09530000 (after stage 10's PMS, below route
                                                      # B's NEWREC; Combined ram_map region s14), 32-aligned for ocbi

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
mk2 = open(sys.argv[3], 'rb').read()
assert len(img) >= IMG_END - B
AREA = (B + len(img) + 0xfff) & ~0xfff                # the first free 4 KB page after the input image, two pages
AREA_END = AREA + 0x2000
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))
HC8 = json.load(open(os.environ['TW_HC8_SYMS'])) if os.environ.get('TW_HC8_SYMS') else None


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 6 area not free"
# stock code we rely on
assert hw(DPOST, 6) == DPOST_STOCK and hw(PPOST, 6) == PPOST_STOCK, "strip overlay set-up changed"
assert [u32(a) for a in DPOST_LITS] == [0x0c0cb67c, 0x0c0ca2cc, 0x21b70, 0x21b72] and u32(PPOST_LIT) == 0x0c0a5c0c
assert u32(P_CANVAS_LIT) == 0x0c09408c
assert u32(0x08dc4458) == CNT_VAR and u32(0x08dc445c) == FLAGS_OFF and u32(0x08dc3188) == CNT_VAR and u32(0x08dc318c) == FLAGS_OFF
assert u32(0x08dc4468) == 0x0c0ca2cc and u32(0x08dc4754) == 0x0c0cb67c and u32(0x08dc3194) == 0x0c0a5c0c, "marker strips"
assert hw(HELPER, 11) == HELPER_STOCK and u32(0x08db5d58) == ACCESSOR, "image helper changed"
assert u32(0x08dbae90) == OV_LIST and u32(0x08dbae80) == OV_BMP
assert u16(UDIV) == 0x2f26
# entries: stock or already hooked (mov.l @(1,pc),r0 / jmp @r0 / nop [/ nop] + literal)
DET_STOCK = hw(DETAIL, 5) == PUSHES5
if not DET_STOCK:                                     # stage 1's colour pre-hook: chain behind its continuation literal
    assert hw(DETAIL, 3) == list(ENTRY_PATCH)
    lits = [a for a in range(0x080f6000, 0x080fa000, 4) if u32(a) == DETAIL_CONT]
    assert len(lits) == 1, f"stage 1's detail continuation literal not unique: {lits}"
    DET_LIT = lits[0]
QW_PREV = 0
WALK = WALK and hw(0x08dc3a4e, 4) == [0x2f16, 0xd103, 0x410b, 0x0009] and hw(0x08dc27da, 4) == [0x2f16, 0xd102, 0x410b, 0x0009]
if WALK:
    assert hw(DCALL, 9) == DCALL_STOCK and hw(PCALL, 9) == PCALL_STOCK, "the rasterizers' per-column call blocks"
    assert u32(0x08dc3ffc) == GATE and u32(0x08dc2ea8) == GATE, "the per-column gate literals"
    # Tweaks stage 12 in front: its window blocks call qw_win through these literals (r1 pushed / popped by the caller)
    assert hw(0x08dc3a4e, 4) == [0x2f16, 0xd103, 0x410b, 0x0009] and hw(0x08dc27da, 4) == [0x2f16, 0xd102, 0x410b, 0x0009], \
        "the cue walk needs Tweaks stage 12's window blocks (mov.l r1,@-r15 / mov.l lit,r1 / jsr @r1 / nop)"
    QW_PREV = u32(QW_LIT_D)
    assert u32(QW_LIT_P) == QW_PREV and 0x080f6000 <= QW_PREV < AREA, f"stage 12's window routine literals {QW_PREV:#x}"
PCOL_STOCK = hw(PCOL, 5) == PUSHES5
if not PCOL_STOCK:
    assert hw(PCOL, 3) == list(ENTRY_PATCH)
    PCOL_NEXT = u32(PCOL + 6)
OV_STOCK_ENTRY = hw(OV, 6) == OV_STOCK
if not OV_STOCK_ENTRY:                                # e.g. the 8 hot cues stage's ov_wrapper
    assert hw(OV, 4) == list(ENTRY_PATCH) + [0x0009]
    OV_PREV = u32(OV + 8)

# ------------------------------------------------------------------------------------------------ the MK2 letters
def mk2u16(a): return struct.unpack_from('<H', mk2, a - B)[0]
def mk2u32(a): return struct.unpack_from('<I', mk2, a - B)[0]


GLYPHS = []                                           # 8 letters x 10 rows, bit x = letter pixel in box column x
for k in range(8):
    r = MK2_DIR + (MK2_GLYPH + k) * 44
    w, h, off = mk2u16(r + 4), mk2u16(r + 6), MK2_DIR + mk2u32(r + 32)
    assert (w, h) == (16, 9) and mk2[r + 24 - B] == 2, f"MK2 letter image {MK2_GLYPH + k}"
    rows = []
    for y in range(10):
        m = 0
        for x in range(16):
            p = mk2u16(off + (y * w + x) * 2) if y < h else KEY
            assert p in (KEY, INK), f"letter {k} pixel {p:#x}"
            if p == INK:
                assert x <= 10 and y >= 1, "letter outside the 11 x 10 box"
                m |= 1 << x
        rows.append(m)
    assert rows[0] == 0 and rows[9] == 0 and any(rows)
    GLYPHS.append(rows)


def box_pixels(k, colour):
    """the overview box image, 16 x 10: column 0 black (the MK2's 12-wide black rect under its box), columns 1..11 the box
    (letter in INK on the colour), 12..15 transparent"""
    out = bytearray()
    for y in range(10):
        for x in range(16):
            out += struct.pack('<H', OV_BLACK if x == 0 else KEY if x >= 12 else
                               (INK if GLYPHS[k][y] >> (x - 1) & 1 else colour))
    return bytes(out)


# ------------------------------------------------------------------------------------------------ data
cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# per detail screen (main / PERFORM), refilled every frame by the capture and consumed by the post-pass:
#   +0  column of each letter (8 x u16, 0xffff = none)
#   +16 SEEN: bit k = letter k came from the cue-list family in this frame (the slot family does not override it)
#   +17 LOOPS (stock flags only): bit k = a family that named letter k in this frame had its loop bit (byte +2
#       bit 1 = the cue list's, bit 3 = the deck slots'); reset with SEEN by mk_erase
#   +20 ERASE: 504-bit map of the columns with a stock hot cue triangle (63 bytes, + 1 pad)
#   (the cue walk: no ERASE, the block ends at +20)
COLS_SEEN, COLS_LOOPS, COLS_ERASE, COLS_SIZE = 16, 17, 20, 84
if WALK:
    COLS_SIZE = COLS_ERASE
DCOLS = alloc(COLS_SIZE); put_bytes(DCOLS, b'\xff' * 16 + b'\0' * (COLS_SIZE - 16))
PCOLS = alloc(COLS_SIZE); put_bytes(PCOLS, b'\xff' * 16 + b'\0' * (COLS_SIZE - 16))
ENT = alloc(32); put_bytes(ENT, b'\0' * 32)             # 8-cue model: waveform entry of each letter
ENTOK = alloc(4); put32(ENTOK, 0)                       # ENT valid for this frame
assert KEY not in (DEF_D, DEF_U, DEF_L, LOOP_L, LOOPCOL) and LOWPIX % 32 == 0
COL565 = alloc(16); put_bytes(COL565, struct.pack('<8H', *[DEF_D] * 8))
LASTCOL = alloc(16); put_bytes(LASTCOL, struct.pack('<8H', *[KEY if MK2CUES else DEF_U] * 8))    # colour each box image is painted in
OVX = alloc(32); put_bytes(OVX, b'\0' * 32)
OVM = alloc(4); put32(OVM, 0)
OVL = alloc(4); put32(OVL, 0)                           # overview, stock flags: bit k = letter k's list entry is a loop
OVSAVE = alloc(202, 2); put_bytes(OVSAVE, b'\0' * 202)
GLYPH = alloc(160, 2); put_bytes(GLYPH, b''.join(struct.pack('<10H', *g) for g in GLYPHS))
if MK2CUES:                                           # in runtime RAM, no file bytes: the first frame paints them
    BOXPIX = BOXPIX_RAM
else:
    BOXPIX = alloc(8 * 320, 32)
    for k in range(8):
        put_bytes(BOXPIX + 320 * k, box_pixels(k, DEF_U))
BOXREC = alloc(8 * 44)
tmpl = bytearray(img[IMGDIR + TEMPLATE_IMG * 44 - B:IMGDIR + TEMPLATE_IMG * 44 + 44 - B])
assert tmpl[24] == 2, "template record not RGB565"


def box_records(at, pixbase):
    for k in range(8):
        rec = bytearray(tmpl)
        pix = pixbase + 320 * k
        struct.pack_into('<IHH', rec, 0, 0x02000000, 16, 10)    # the accessor's +0 word, w, h
        struct.pack_into('<I', rec, 0xc, pix)                     # pixels (what the accessor fills in)
        struct.pack_into('<H', rec, 0x10, 32)                     # pitch (bytes)
        struct.pack_into('<I', rec, 0x20, pix - IMGDIR)
        put_bytes(at + 44 * k, bytes(rec))


box_records(BOXREC, BOXPIX)
# the overview's colours: COLOV +0 = the upper row's 8 (DEF_U / LOOPCOL default), +16 the lower row's 8 (DEF_L /
# LOOP_L default); main detail / PERFORM keep COL565 (DEF_D / LOOPCOL default)
COLOV = LASTCOL2 = BOXREC2 = PIXSET = 0
if SPLIT:
    COLOV = alloc(32); put_bytes(COLOV, struct.pack('<16H', *([DEF_U] * 8 + [DEF_L] * 8)))
if LOWROW:
    # the lower box images live in runtime RAM (LOWPIX, never in the image): LASTCOL2 starts at KEY, a colour COLOV never
    # holds (mk_colours moves a stored KEY one step off, no default is KEY), so the first frame paints every image
    LASTCOL2 = alloc(16); put_bytes(LASTCOL2, struct.pack('<8H', *[KEY] * 8))
    BOXREC2 = alloc(8 * 44)
    box_records(BOXREC2, LOWPIX)
    # mk_pixr's two table sets: colours, painted colours, images, records (upper; lower)
    PIXSET = alloc(32); put_bytes(PIXSET, struct.pack('<8I', COLOV, LASTCOL, BOXPIX, BOXREC, COLOV + 16, LASTCOL2, LOWPIX, BOXREC2))
# (MARKERS_ZORDER) per detail screen Z: +0 LOFF (8 x u16: the letter's entry - its column's window start), +16 CUEB
# (8 bytes: the cue point bits 2 / 4 of the letter's own element), +24 NITEM, +32 the items (ZITEMS x 8 B: key, u16 column,
# type 0 memory cue / 1 cue point above / 2 cue point below, arg = the memory cue's colour index); ZEV the post-pass's sorted
# list (8 boxes x 2 rows + ZITEMS), ZMAP its two 504-bit region maps (+0 upper strip, +64 lower); ZSD_D / ZSD_P the screens:
# Z, upper strip, lower strip (0: PERFORM has one), the stock memory cue image table (FUN_08dc4136 0x08dc4460 / FUN_08dc2e56
# 0x08dc3190)
ZITEMS = 24 if MK2CUES else 12                        # 24 >= the most a frame can hold (see the MK2CUES block)
ZB_LOFF, ZB_CUEB, ZB_N, ZB_ITEMS = 0, 16, 24, 32
ZB_SIZE = ZB_ITEMS + 8 * ZITEMS
DZ = PZ = ZEV = ZMAP = ZSD_D = ZSD_P = 0
MEMTAB_D, MEMTAB_P, CUE_UP, CUE_LO = 0x0e736128, 0x0e736100, 0x1e8, 0x1d4
if ZORDER:
    assert u32(0x08dc4460) == MEMTAB_D and u32(0x08dc3190) == MEMTAB_P, "stock memory cue image tables"
    assert hw(0x08dc467c, 2) == [0xe47a, 0x4408] and hw(0x08dc31e6, 2) == [0xe47a, 0x4408], "cue point image 0x1e8 (122 << 2)"
    assert hw(0x08dc476e, 2) == [0xe475, 0x4408], "lower cue point image 0x1d4 (117 << 2)"
    DZ = alloc(ZB_SIZE); put_bytes(DZ, b'\0' * ZB_SIZE)
    PZ = alloc(ZB_SIZE); put_bytes(PZ, b'\0' * ZB_SIZE)
    ZEV = alloc(8 * (16 + ZITEMS)); put_bytes(ZEV, b'\0' * 8 * (16 + ZITEMS))
    if WALK:                                          # no strips, no region maps: ZSD = {Z, 1 on the main screen}
        ZSD_D = alloc(8); put_bytes(ZSD_D, struct.pack('<2I', DZ, 1))
        ZSD_P = alloc(8); put_bytes(ZSD_P, struct.pack('<2I', PZ, 0))
    else:
        ZMAP = alloc(128); put_bytes(ZMAP, b'\0' * 128)
        ZSD_D = alloc(16); put_bytes(ZSD_D, struct.pack('<4I', DZ, 0x0c0ca2cc, 0x0c0cb67c, MEMTAB_D))
        ZSD_P = alloc(16); put_bytes(ZSD_P, struct.pack('<4I', PZ, 0x0c0a5c0c, 0, MEMTAB_P))
# (the cue walk) per screen {pr, start, end}: s12's window routine qw_win called through mk_qwd / mk_qwp, which keep the
# frame's first and end column for mk_walk (the rasterizer's own frame words do not tell an empty frame from a stale one)
QWD = QWP = 0
if WALK:
    QWD = alloc(12); put_bytes(QWD, b'\0' * 12)
    QWP = alloc(12); put_bytes(QWP, b'\0' * 12)
# ------------------------------------------------------------------------------------------------ MK2 cue look
# MARKERS_MK2CUES (stock XDJ-1000MK2 = the reference):
# * MK2 main detail FUN_095351ba / PERFORM FUN_09532c62: a memory cue (element +0 bit 0, colour index +8 in 0..9) = the image
#   *(0x13bcad48 / 0x13bcac48 + 4 * index) (RAM; its ROM init 0x095f4bc0 / 0x095f4ac0): 11 x 6 triangles
#   0x3ba..0x3c3, upper strip rows 0..5 at the column - 4 (dst 0x13a8 = row 5 - 8 B); the cue point above (bit 1) = 0x3c1
#   (11 x 6, white) at the same rows (FUN_095359a4 in loop 1 and in loop 2); the cue point below (bit 2, main only) = 0x3ac
#   (11 x 6, orange 0xfb80 in a white outline) at lower strip rows 3..8 (dst 0x1f78 = row 8 - 8 B), i.e. canvas rows 135..140.
#   The memory cue has no lower image (bit 2 is the deck's cue point, one element; the builders 0x095210ba / FUN_08db5e6a set
#   it from the deck's cue record +4 & 0x40, the memory list sets only bits 0 / 1).
# * The 700 (FUN_08dc4136 / FUN_08dc2e56): 9 x 5 images (memory 0x1e1..0x1e7 / 0x1ef by the same index, 0x1e8 white,
#   0x1d4 orange without the outline) at strip rows 0..4: upper canvas rows 0..4, lower canvas rows 137..141.
# * Overview, MK2 FUN_09527926 (drawn with spans, not images): memory cue = the same 11 x 6 triangle in its index colour at
#   (x + 4, 4); bit 1 = a white 15 x 8 triangle at (x + 2, 2) (inner colour only for a colour code 1..9: the builder leaves
#   +0xc 0 for these entries); bit 2 = a white up-triangle 15 x 8 at (x + 2, 51) with an orange (255,113,0) 11 x 6 inside;
#   the 700 FUN_08dbab58: 9 x 5 memory images at (x + 4, 4), 0x1e9 (13 x 7) at (x, 0), 0x1d4 (9 x 5) at (x + 4, 0x33).
#   Order on both: memory cues (list entries before the hot cue entries) under the boxes, bits 1 / 2 last on top.
# The port: the stock 9 x 5 images are cleared from the strips (every item's 11-px span is in the region map) and mk_zpost draws
# every item, in its key order with the boxes, straight onto the canvas with the MK2 images (KEY transparent); ZITEMS 24 >=
# the most a frame can hold (<= 10 memory records + 1 deck cue point, each in at most two windows: the window extended to
# the last entry overlaps the next column's) - so no 13th item falls back. The overview wrapper hides bits 0..2 from the stock
# drawer too and draws the MK2 images itself (memory cues before the boxes, bits 1 / 2 after them). The images are painted
# once at run time (mk_cpaint, P2 + ocbi + synco: the overview's 2D engine reads them by DMA) from masks taken from the MK2's
# own images (0x3ba..0x3c3, 0x3c1, 0x3ac) and, for the two overview cue point shapes, from the spans of FUN_09527926.
CPAINTED = MSLOT = CPTR = CDESC = CMASK = MREC = OCUREC = OCLREC = 0
CUE_IMGS = {}
if MK2CUES:
    MK2MEM = [0x3bf, 0x3bd, 0x3bf, 0x3bc, 0x3c3, 0x3bb, 0x3c0, 0x3ba, 0x3be]
    assert [struct.unpack_from('<I', mk2, a - B)[0] for a in (0x09535318, 0x09532eec)] == [0x13bcad48, 0x13bcac48], "MK2 tables"
    for rom in (0x095f4bc0, 0x095f4ac0):          # the tables' initial values (= the RAM)
        assert [struct.unpack_from('<I', mk2, rom + 4 * i - B)[0] for i in range(10)] == MK2MEM + [0], f"MK2 table {rom:#x}"
    assert [struct.unpack_from('<I', img, a - B)[0] for a in (0x08e631cc + 4 * i for i in range(9))] == \
        [0x1e6, 0x1e4, 0x1e6, 0x1e3, 0x1ef, 0x1e2, 0x1e7, 0x1e1, 0x1e5], "the 700's memory cue table (init of 0x0e736128)"
    # the MK2 code that places them (asserted words): upper row 5 (mov #20 / shll8 / add #-80), lower 0x3ac row 8 (#32 / #-128)
    assert struct.unpack_from('<4H', mk2, 0x095357e4 - B) == (0xe404, 0x4418, 0xed06, 0x490b) and \
        struct.unpack_from('<H', mk2, 0x095357ec - B)[0] == 0x74ac, "MK2 lower cue point image 0x3ac (4 << 8 - 84)"
    assert struct.unpack_from('<H', mk2, 0x095358a6 - B)[0] == 0x74c1, "MK2 cue point image 0x3c1 (4 << 8 - 63)"
    assert struct.unpack_from('<H', mk2, 0x095357fc - B)[0] == 0xe520 and struct.unpack_from('<H', mk2, 0x09535800 - B)[0] == 0x4518 and \
        struct.unpack_from('<H', mk2, 0x0953580e - B)[0] == 0x7580, "MK2 lower cue point at strip row 8 (0x2000 - 0x80)"
    assert struct.unpack_from('<H', mk2, 0x095358bc - B)[0] == 0xe214 and \
        struct.unpack_from('<H', mk2, 0x095358ca - B)[0] == 0x72b0, "MK2 cue point above at strip row 5 (0x1400 - 0x50)"
    # the overview cue point spans (FUN_09527926): bit 2 white #15 / #11 rows from #58 at x + 2, orange #113 #7 rows from #57
    # width #11 at x + 4; bit 1 white #15 / #9 rows from #2 at x + 2
    for a_, w_ in ((0x09527e50, 0xed0f), (0x09527e52, 0xee0b), (0x09527e5e, 0xec3a), (0x09527e62, 0x7b02), (0x09527e9c, 0xe071),
                   (0x09527ec4, 0xec39), (0x09527ec6, 0xee07), (0x09527ed0, 0xed0b), (0x09527ed4, 0x7b04), (0x09527f36, 0xed0f),
                   (0x09527f38, 0xee09), (0x09527f44, 0xec02), (0x09527f48, 0x7b02)):
        assert struct.unpack_from('<H', mk2, a_ - B)[0] == w_, f"MK2 overview cue point span word at {a_:#x}"

    def mk2img(i):
        r = MK2_DIR + i * 44
        w, h, off = mk2u16(r + 4), mk2u16(r + 6), MK2_DIR + mk2u32(r + 32)
        assert mk2[r + 24 - B] == 2 and w == 16, f"MK2 image {i:#x}"
        return [[mk2u16(off + (y * w + x) * 2) for x in range(16)] for y in range(h)]

    def spans(rows, spec):
        """spec: [(colour, x0, y0, width0, n)] as FUN_09527926 draws them (each row: width - 2, x + 1, y + dy)"""
        px = [[KEY] * 16 for _ in range(rows)]
        for colour, x0, y0, w0, n, dy in spec:
            for i in range(n):
                for x in range(x0 + i, x0 + i + w0 - 2 * i):
                    if 0 <= y0 + dy * i < rows:
                        px[y0 + dy * i][x] = colour
        return px
    # image -> 16 x h pixels (MK2 order: the 8 distinct memory colours, the detail cue points, the overview cue points)
    MEMIDS = [0x3bf, 0x3bd, 0x3bc, 0x3c3, 0x3bb, 0x3c0, 0x3ba, 0x3be]
    for k, i in enumerate(MEMIDS):
        CUE_IMGS[('mem', k)] = mk2img(i)
    CUE_IMGS['dcu'], CUE_IMGS['dcl'] = mk2img(0x3c1), mk2img(0x3ac)
    CUE_IMGS['ocu'] = spans(8, [(0xffff, 0, 0, 15, 9, 1)])                                   # (x + 2, 2): rows 2..10
    CUE_IMGS['ocl'] = spans(8, [(0xffff, 0, 7, 15, 11, -1), (0xfb80, 2, 6, 11, 7, -1)])      # (x + 2, 51): rows 58 up / 57 up
    MSLOT_V = [MEMIDS.index(i) for i in MK2MEM]
    ORDER = [('mem', k) for k in range(8)] + ['dcu', 'dcl', 'ocu', 'ocl']
    OFF = {}
    o = 0
    for nm in ORDER:
        OFF[nm] = o
        o += 32 * len(CUE_IMGS[nm])
    assert o == CUEPIX_LEN and CUEPIX % 32 == 0 and BOXPIX_RAM % 32 == 0 and BOXPIX_RAM + 8 * 320 == CUEPIX
    assert LOWPIX_END <= BOXPIX_RAM and CUEPIX_END <= 0x09530000, "MK2CUES RAM: after LOWPIX, below route B's NEWREC"
    # masks: every image = KEY / fill / outline (outline = white where a second colour fills); shapes shared where equal
    shapes, CD = [], []
    for nm in ORDER:
        px = CUE_IMGS[nm]
        cols = sorted({p for row in px for p in row if p != KEY})
        assert 1 <= len(cols) <= 2 and (len(cols) == 1 or 0xffff in cols), f"{nm}: colours {cols}"
        fill = [c for c in cols if c != 0xffff][0] if len(cols) == 2 else cols[0]
        outl = 0xffff if len(cols) == 2 else fill
        fm = [sum(1 << x for x in range(16) if row[x] == fill) for row in px]
        om = [sum(1 << x for x in range(16) if row[x] == outl and outl != fill) for row in px]
        shp = (tuple(fm), tuple(om))
        if shp not in shapes:
            shapes.append(shp)
        CD.append((OFF[nm], fill, outl, len(px), shapes.index(shp)))
    CPAINTED = alloc(4); put32(CPAINTED, 0)
    MSLOT = alloc(12); put_bytes(MSLOT, bytes(MSLOT_V) + b'\0' * 3)
    CMASK = alloc(4 * sum(len(s[0]) for s in shapes), 2)
    mo, moff = CMASK, []
    for fm, om in shapes:
        moff.append(mo - CMASK)
        for f_, o_ in zip(fm, om):
            put_bytes(mo, struct.pack('<HH', f_, o_)); mo += 4
    CDESC = alloc(8 * len(CD) + 4, 2)                 # {u16 offset in CUEPIX, fill, outline, u8 rows, u8 mask offset / 4}, 0 end
    for i, (off, fill, outl, rows, s) in enumerate(CD):
        assert moff[s] % 4 == 0 and moff[s] // 4 < 256
        put_bytes(CDESC + 8 * i, struct.pack('<HHHBB', off, fill, outl, rows, moff[s] // 4))
    put_bytes(CDESC + 8 * len(CD), b'\0' * 4)
    CPTR = alloc(44)                                  # the detail's pixels: memory index 0..8, cue point above, below
    put_bytes(CPTR, struct.pack('<11I', *([CUEPIX + OFF[('mem', s)] for s in MSLOT_V] + [CUEPIX + OFF['dcu'], CUEPIX + OFF['dcl']])))
    MREC = alloc(10 * 44)                             # the overview's records: 8 memory colours, bit 1, bit 2

    def cue_rec(at, pix, h):
        rec = bytearray(img[IMGDIR + TEMPLATE_IMG * 44 - B:IMGDIR + TEMPLATE_IMG * 44 + 44 - B])
        assert rec[24] == 2
        struct.pack_into('<IHH', rec, 0, 0x02000000, 16, h)
        struct.pack_into('<I', rec, 0xc, pix)
        struct.pack_into('<H', rec, 0x10, 32)
        struct.pack_into('<I', rec, 0x20, pix - IMGDIR)
        put_bytes(at, bytes(rec))
    for k in range(8):
        cue_rec(MREC + 44 * k, CUEPIX + OFF[('mem', k)], 6)
    OCUREC, OCLREC = MREC + 8 * 44, MREC + 9 * 44
    cue_rec(OCUREC, CUEPIX + OFF['ocu'], 8)
    cue_rec(OCLREC, CUEPIX + OFF['ocl'], 8)
code_addr = alloc(0, 4)

sym = dict(DCOLS=DCOLS, PCOLS=PCOLS, ENT=ENT, ENTOK=ENTOK, COL565=COL565, LASTCOL=LASTCOL, OVX=OVX, OVM=OVM, OVL=OVL, OVSAVE=OVSAVE,
           GLYPH=GLYPH, BOXPIX=BOXPIX, BOXREC=BOXREC,
           MASK=HC8['VAR_MASK'] if HC8 else 0, MSTAB=HC8['MSTAB'] if HC8 else 0, HAVE=HC8['VAR_HAVEEXT'] if HC8 else 0,
           LOOPM=HC8.get('VAR_LOOPMASK', 0) if HC8 else 0,
           COLOV=COLOV, LASTCOL2=LASTCOL2, BOXREC2=BOXREC2, PIXSET=PIXSET, LOADED=HC8.get('VAR_LOADED', 0) if HC8 else 0)
assert not HC8 or not LOWROW or sym['LOADED'], "TW_HC8_SYMS: no VAR_LOADED (MARKERS_LOWROW's presence mask) - rebuild stage 2"
# mk_lowm's load path: hc4 decides a load's pads (VAR_LOADED) only in a PERFORM refresh (ui_have),
# so while the stub's flag VAR_REBUILT is pending mk_lowm works out the decision itself - the deck's auto-load byte (hc4's
# ui_trkauto literal, INFO + 0x3c: stage 1's AUTO LOAD option over the track's rekordbox flag) and, on the 8 Hot Cue Preload
# builds, the carry-over hook's CO_PEEK (VAR_COHOOK, op 7: pre8.py co_peek, the same decision without consuming anything)
PEND = {}
if HC8 and LOWROW:
    PEND = dict(REBUILT=HC8.get('VAR_REBUILT', 0), COHOOK=HC8.get('VAR_COHOOK', 0),
                TRKAUTO=u32(HC8['ui_trkauto']) if HC8.get('ui_trkauto') else 0)
    assert PEND['REBUILT'] and PEND['COHOOK'] and PEND['TRKAUTO'] == 0x0b6c4220, \
        f"TW_HC8_SYMS: VAR_REBUILT / VAR_COHOOK / ui_trkauto (-> 0x0b6c4220) for mk_lowm's load path: {PEND}"
CO_PEEK = 7                                           # pre8.py CO_OPS['CO_PEEK'] (r5 = the auto-load byte, r6 = the mask)
assert not HC8 or sym['HAVE'], "TW_HC8_SYMS: the 8 hot cues stage predates VAR_HAVEEXT - rebuild it"
assert not HC8 or sym['LOOPM'], "TW_HC8_SYMS: the 8 hot cues stage predates VAR_LOOPMASK (audit T2-3) - rebuild it"
assert not HC8 or sym['LOOPM'] == sym['MASK'] + 4, "VAR_LOOPMASK is the byte at VAR_MASK + 4 (build_hc4.py CAVE + 0xc)"
REPLAY_D = '' if not DET_STOCK else '\n'.join(f'    mov.l r{r},@-r15' for r in range(8, 13))
REPLAY_P = '' if not PCOL_STOCK else '\n'.join(f'    mov.l r{r},@-r15' for r in range(8, 13))

def _sub(s, old, new):
    """ one exact replacement in an assembly text (the knob-1 forms; knob 0 keeps the text as it was)"""
    assert s.count(old) == 1, old
    return s.replace(old, new)


# mk_colours: through the HOT CUE COLOR stage's get_colours when that stage is in front (it exports the routine at ST+0x38,
# its state block ST = 0x080f6000: the colours it shows on the pads, incl. the per-track remembered ones); else read the list
GC_ST = 0x080f6000
GC_FN = struct.unpack_from('<I', img, GC_ST + 0x38 - B)[0] if len(img) > GC_ST + 0x40 - B else 0
if 0x080f6000 <= GC_FN < 0x080fa000:
    MK_COLOURS = f"""; mk_colours: COL565[letter] = the colour of hot cue letter + 1 as the HOT CUE COLOR stage (stage 1) resolves it for its pads:
; the colour stored with the cue, whatever the option says (the MK2 draws its boxes so); green without one. Its get_colours
; (exported at ST+0x38) also remembers the colours of the .EXT list per track, so the boxes keep them while the deck's cue block
; holds the .DAT list. The transparency key is moved one step off.
; r4 = the letters that are hot LOOPS (mk_lp): one without a stored colour gets the MK2's orange LOOPCOL, a plain
; one DEFCOL (the MK2 draws both kinds with the same box and letter; only this default differs). Keeps r4..r15, macl, mach.
mk_colours:
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r12,@-r15
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l K_gst,r12
    mov.l K_gget,r1
    jsr @r1                     ; get_colours: ST+0x10..0x2c = 0x80000000 | R<<16 | G<<8 | B, or 0
    nop
    mov.l @r15+,r4
    mov r4,r6                   ; r6 = the loop letters, bit 0 = this letter's
    mov.l K_col,r1
    mov r12,r3
    add #16,r3
    mov #8,r2
co_g:
    mov.l @r3+,r0
    tst r0,r0
    bt co_gdef
    mov r0,r8
    shlr16 r8
    extu.b r8,r8                ; R
    mov r0,r9
    shlr8 r9
    extu.b r9,r9                ; G
    extu.b r0,r10               ; B
    shlr2 r8
    shlr r8
    shll8 r8
    shll2 r8
    shll r8                     ; (R >> 3) << 11
    shlr2 r9
    shll2 r9
    shll2 r9
    shll r9                     ; (G >> 2) << 5
    shlr2 r10
    shlr r10                    ; B >> 3
    mov r8,r0
    or r9,r0
    or r10,r0
    mov.w K_key,r5
    extu.w r5,r5
    cmp/eq r5,r0
    bf co_gput
    bra co_gput
    add #-1,r0
co_gdef:
    mov r6,r0
    tst #1,r0
    mov.w K_def,r0              ; (T kept)
    bt co_gput
    mov.w K_loop,r0             ; a hot LOOP without a stored colour: the MK2's orange
co_gput:
    mov.w r0,@r1
    add #2,r1
    shlr r6                     ; the next letter's loop bit
    dt r2
    bf co_g
    lds.l @r15+,pr
    mov.l @r15+,r12
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r7
    mov.l @r15+,r6
    rts
    mov.l @r15+,r5
.align 2
K_def:
    .word {DEFCOL:#x}
K_loop:
    .word {LOOPCOL:#x}
K_key:
    .word {KEY:#x}
.align 4
K_gst:
    .long {GC_ST:#x}
K_gget:
    .long {GC_FN:#x}
K_col:
    .long COL565
"""
    if SPLIT:
        MK_COLOURS = f"""; mk_colours: COL565[letter] (main detail + PERFORM), COLOV[letter] (overview upper row) and COLOV[8 + letter] (overview
; lower row) = the colour of hot cue letter + 1 as the HOT CUE COLOR stage (stage 1) resolves it for its pads: the colour stored
; with the cue, whatever the option says (the MK2 draws its boxes so). Its get_colours (exported at ST+0x38) also remembers the
; colours of the .EXT list per track. The transparency key is moved one step off.
; a stored colour = the word's valid bit 0x80000000 (cmp/pz), never a test of the 565 value; without one
; the MK2's defaults by row (B0 reference run): plain cue detail {DEF_D:#06x} / overview upper {DEF_U:#06x} / lower {DEF_L:#06x}; hot LOOP
; (r4 = the loop letters, mk_lp) detail and upper {LOOPCOL:#06x}, lower {LOOP_L:#06x} (the deck slot's (255,140,0)). Keeps r4..r15, macl,
; mach.
mk_colours:
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r12,@-r15
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l K_gst,r12
    mov.l K_gget,r1
    jsr @r1                     ; get_colours: ST+0x10..0x2c = 0x80000000 | R<<16 | G<<8 | B, or 0
    nop
    mov.l @r15+,r4
    mov r4,r6                   ; r6 = the loop letters, bit 0 = this letter's
    mov.l K_col,r1
    mov.l K_colov,r7            ; r7 = COLOV (upper row), r7 + 16 = the lower row
    mov r12,r3
    add #16,r3
    mov #8,r2
co_g:
    mov.l @r3+,r0
    cmp/pz r0
    bt co_gdef                  ; valid bit clear: no stored colour
    mov r0,r8
    shlr16 r8
    extu.b r8,r8                ; R
    mov r0,r9
    shlr8 r9
    extu.b r9,r9                ; G
    extu.b r0,r10               ; B
    shlr2 r8
    shlr r8
    shll8 r8
    shll2 r8
    shll r8                     ; (R >> 3) << 11
    shlr2 r9
    shll2 r9
    shll2 r9
    shll r9                     ; (G >> 2) << 5
    shlr2 r10
    shlr r10                    ; B >> 3
    mov r8,r0
    or r9,r0
    or r10,r0
    mov.w K_key,r5
    extu.w r5,r5
    cmp/eq r5,r0
    bf co_gput
    add #-1,r0
co_gput:                        ; a stored colour: the same on every row
    mov.w r0,@r7
    mov.w r0,@(16,r7)
    bra co_gnx
    nop
co_gdef:
    mov r6,r0
    tst #1,r0
    bf co_glp
    mov.w K_defu,r0             ; a plain cue: the MK2's three greens
    mov.w r0,@r7
    mov.w K_defl,r0
    mov.w r0,@(16,r7)
    mov.w K_def,r0
    bra co_gnx
    nop
co_glp:
    mov.w K_loopl,r0            ; a hot LOOP: the deck slot's orange below, the list's orange above and on the detail
    mov.w r0,@(16,r7)
    mov.w K_loop,r0
    mov.w r0,@r7
co_gnx:
    mov.w r0,@r1
    add #2,r1
    add #2,r7
    shlr r6                     ; the next letter's loop bit
    dt r2
    bf co_g
    lds.l @r15+,pr
    mov.l @r15+,r12
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r7
    mov.l @r15+,r6
    rts
    mov.l @r15+,r5
.align 2
K_def:
    .word {DEF_D:#x}
K_defu:
    .word {DEF_U:#x}
K_defl:
    .word {DEF_L:#x}
K_loop:
    .word {LOOPCOL:#x}
K_loopl:
    .word {LOOP_L:#x}
K_key:
    .word {KEY:#x}
.align 4
K_gst:
    .long {GC_ST:#x}
K_gget:
    .long {GC_FN:#x}
K_col:
    .long COL565
K_colov:
    .long COLOV
"""
else:
    GC_FN = 0
    MK_COLOURS = f"""; mk_colours: COL565[letter] = the rekordbox colour of hot cue letter + 1, whatever HOT CUE COLOR says (as the MK2 draws its
; boxes): the colour block of its entry in the track's hot cue list (ctx + 0x138c, 0x38 bytes each: +14 u16 number, +48 tail size,
; +52 tail pointer -> index, R, G, B). Green for a cue without one (made on the player) or with RGB 0,0,0. The transparency key
; is moved one step off. r4 = the loop letters (mk_lp): without a stored colour a loop is LOOPCOL, a plain cue
; DEFCOL. Keeps r4..r15, macl, mach.
mk_colours:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l K_col,r1
    mov r4,r9                   ; the loop letters
    mov #8,r3
co_d:
    mov r9,r0
    tst #1,r0
    mov.w K_def,r0              ; (T kept)
    bt co_dput
    mov.w K_loop,r0
co_dput:
    mov.w r0,@r1
    shlr r9
    dt r3
    bf/s co_d
    add #2,r1
    mov.l K_ctxp,r1
    mov.l @r1,r1
    tst r1,r1
    bt co_out
    mov.w K_hcnt,r0
    mov.l @(r0,r1),r2           ; entries in the list
    mov.w K_harr,r0
    mov.l @(r0,r1),r3           ; the list
    tst r2,r2
    bt co_out
    mov #16,r0
    cmp/hi r0,r2
    bt co_out
    mov.l K_ram,r0
    cmp/hs r0,r3
    bf co_out
    mov.l K_ramhi,r0
    cmp/hs r0,r3
    bt co_out                   ; list outside the RAM window: ignore
co_l:
    mov.w @(14,r3),r0           ; hot cue number
    extu.w r0,r0
    add #-1,r0
    mov #8,r1
    cmp/hs r1,r0
    bt co_n                     ; not a hot cue 1..8
    mov r0,r10                  ; letter
    mov.l @(48,r3),r1           ; tail size: < 4 = no colour block
    mov #4,r0
    cmp/hs r0,r1
    bf co_n
    mov.l @(52,r3),r1           ; tail pointer
    mov.l K_ram,r0
    cmp/hs r0,r1
    bf co_n
    mov.l K_ramhi,r0
    cmp/hs r0,r1
    bt co_n
    mov.b @(1,r1),r0
    extu.b r0,r8                ; R
    mov.b @(2,r1),r0
    extu.b r0,r9                ; G
    mov.b @(3,r1),r0
    extu.b r0,r1                ; B
    mov r8,r0
    or r9,r0
    or r1,r0
    tst r0,r0
    bt co_n                     ; 0,0,0: no colour stored
    shlr2 r8
    shlr r8
    shll8 r8
    shll2 r8
    shll r8                     ; (R >> 3) << 11
    shlr2 r9
    shll2 r9
    shll2 r9
    shll r9                     ; (G >> 2) << 5
    shlr2 r1
    shlr r1                     ; B >> 3
    mov r8,r0
    or r9,r0
    or r1,r0
    mov.w K_key,r1
    extu.w r1,r1
    cmp/eq r1,r0
    bf co_put
    add #-1,r0
co_put:
    mov.l K_col,r1
    shll r10
    add r10,r1
    mov.w r0,@r1
co_n:
    dt r2
    bf/s co_l
    add #56,r3
co_out:
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 2
K_def:
    .word {DEFCOL:#x}
K_loop:
    .word {LOOPCOL:#x}
K_key:
    .word {KEY:#x}
K_hcnt:
    .word {HC_COUNT_OFF:#x}
K_harr:
    .word {HC_ARR_OFF:#x}
.align 4
K_ctxp:
    .long {CTXPTR:#x}
K_ram:
    .long 0x08000000
K_ramhi:
    .long 0x10000000
K_col:
    .long COL565
"""
    if SPLIT:   # the overview's own rows too (COLOV): the MK2 defaults per row, a stored colour on every row
        MK_COLOURS = _sub(MK_COLOURS, """    mov.l r10,@-r15
    mov.l K_col,r1
""", """    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l K_colov,r11           ; r11 = COLOV (upper row), r11 + 16 = the lower row
    mov.l K_col,r1
""")
        MK_COLOURS = _sub(MK_COLOURS, """co_d:
    mov r9,r0
    tst #1,r0
    mov.w K_def,r0              ; (T kept)
    bt co_dput
    mov.w K_loop,r0
co_dput:
    mov.w r0,@r1
    shlr r9
""", """co_d:
    mov r9,r0
    tst #1,r0
    bf co_dlp
    mov.w K_defu,r0             ; a plain cue: the MK2's three greens
    mov.w r0,@r11
    mov.w K_defl,r0
    mov.w r0,@(16,r11)
    mov.w K_def,r0
    bra co_dput
    nop
co_dlp:
    mov.w K_loopl,r0            ; a hot LOOP: the deck slot's orange below, the list's above and on the detail
    mov.w r0,@(16,r11)
    mov.w K_loop,r0
    mov.w r0,@r11
co_dput:
    mov.w r0,@r1
    add #2,r11
    shlr r9
""")
        MK_COLOURS = _sub(MK_COLOURS, """    add r10,r1
    mov.w r0,@r1
co_n:""", """    add r10,r1
    mov.w r0,@r1
    mov.l K_colov,r1
    add r10,r1
    mov.w r0,@r1                ; a stored colour: the same on both overview rows
    mov.w r0,@(16,r1)
co_n:""")
        MK_COLOURS = _sub(MK_COLOURS, """co_out:
    mov.l @r15+,r10""", """co_out:
    mov.l @r15+,r11
    mov.l @r15+,r10""")
        MK_COLOURS = _sub(MK_COLOURS, f"""K_def:
    .word {DEFCOL:#x}
""", f"""K_def:
    .word {DEF_D:#x}
K_defu:
    .word {DEF_U:#x}
K_defl:
    .word {DEF_L:#x}
K_loopl:
    .word {LOOP_L:#x}
""")
        MK_COLOURS = _sub(MK_COLOURS, """K_col:
    .long COL565
""", """K_col:
    .long COL565
K_colov:
    .long COLOV
""")
asm = f"""
; ================================================================ per-column capture (both detail screens)
; mk_cap: r4 = screen column, r5 = the column's waveform entry, r6 = entries per column, r7 = the screen's COLS block.
; The window [r5 - r6/2, r5 - r6/2 + r6) is the one the stock routine scans. COLS[letter] = r4 for every hot cue in it: from
; the 8-cue table when the track has one (HAVE != 0; its MASK may be 0 once every cue is deleted), else from the stock flags,
; either family (cue list 0x20 / 0x40 / 0x80, deck slots 0x100 / 0x200 / 0x400 = A / B / C; a letter the list family named in
; this frame keeps that column). Any entry with a stock hot cue triangle (byte +2 bits 0..3) marks r4 in the ERASE map.
; Keeps r4..r15, macl, mach.
mk_cap:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov r6,r8
    shlr r8
    mov r5,r9
    sub r8,r9                   ; r9 = first entry
    mov r9,r10
    add r6,r10                  ; r10 = end (exclusive)
    mov #0,r13                  ; r13 = 1: the letters come from the 8-cue table
    mov.l C_have,r1
    tst r1,r1
    bt cp_scan
    mov.l @r1,r0
    tst r0,r0
    bt cp_scan                  ; no .EXT hot cue list: the stock A / B / C
    mov #1,r13
cp_scan:
    mov #0,r12                  ; the window's byte +2 bits 0..3
    mov r7,r14
    add #{COLS_SEEN},r14              ; r14 = SEEN
    mov.l C_cntvar,r1
    mov.l @r1,r11               ; last valid entry
    mov.l C_flagsoff,r0
    mov.l @(r0,r1),r8           ; 8-byte flags per entry
    tst r8,r8
    bt cp_mark
cp_sl:
    cmp/ge r10,r9
    bt cp_mark
    cmp/pz r9
    bf cp_sn
    cmp/gt r11,r9
    bt cp_sn
    mov r9,r3
    shll2 r3
    shll r3
    add r8,r3                   ; the entry
    mov.b @(2,r3),r0
    and #15,r0
    or r0,r12
    tst r13,r13
    bf cp_sn
    shll16 r0
    mov r0,r1                   ; byte +2 bits 0..3 at bits 16..19 (17 = the cue list's loop, 19 = the deck slots')
    mov.w @r3,r0
    extu.w r0,r2
    or r1,r2                    ; r2 = its flags | byte +2 << 16
    mov.b @r14,r0
    extu.b r0,r3                ; r3 = SEEN
    mov r2,r0
    tst #0x20,r0
    bt cp_a1
    mov.w r4,@r7
    mov #1,r0
    bra cp_b
    or r0,r3
cp_a1:
    mov r2,r0
    shlr8 r0
    tst #1,r0
    bt cp_b
    mov r3,r0
    tst #1,r0
    bf cp_b
    mov.w r4,@r7
cp_b:
    mov r2,r0
    tst #0x40,r0
    bt cp_b1
    mov r4,r0
    mov.w r0,@(2,r7)
    mov #2,r0
    bra cp_c
    or r0,r3
cp_b1:
    mov r2,r0
    shlr8 r0
    tst #2,r0
    bt cp_c
    mov r3,r0
    tst #2,r0
    bf cp_c
    mov r4,r0
    mov.w r0,@(2,r7)
cp_c:
    mov r2,r0
    tst #0x80,r0
    bt cp_c1
    mov r4,r0
    mov.w r0,@(4,r7)
    mov #4,r0
    bra cp_cs
    or r0,r3
cp_c1:
    mov r2,r0
    shlr8 r0
    tst #4,r0
    bt cp_cs
    mov r3,r0
    tst #4,r0
    bf cp_cs
    mov r4,r0
    mov.w r0,@(4,r7)
cp_cs:
    mov r3,r0
    mov.b r0,@r14
    ; the letters this entry names in a family whose loop bit is set are hot LOOPS: LOOPS (+17) |= them
    mov r2,r1
    shlr16 r1                   ; r1 = byte +2
    mov #0,r3
    mov r1,r0
    tst #2,r0
    bt cp_l1
    mov r2,r0
    shlr2 r0
    shlr2 r0
    shlr r0
    and #7,r0                   ; the cue list's letters (0x20 / 0x40 / 0x80)
    mov r0,r3
cp_l1:
    mov r1,r0
    tst #8,r0
    bt cp_l2
    mov r2,r0
    shlr8 r0
    and #7,r0                   ; the deck slots' letters (0x100 / 0x200 / 0x400)
    or r0,r3
cp_l2:
    mov.b @(1,r14),r0
    or r3,r0
    mov.b r0,@(1,r14)
cp_sn:
    bra cp_sl
    add #1,r9
cp_mark:
    tst r12,r12
    bt cp_8
    mov.w C_w504,r1
    cmp/hs r1,r4
    bt cp_8
    mov r4,r0
    and #7,r0
    mov #1,r1
    shld r0,r1                  ; 1 << (column & 7)
    mov r4,r2
    shlr2 r2
    shlr r2
    add r7,r2
    add #{COLS_ERASE},r2              ; its byte in ERASE
    mov.b @r2,r0
    or r1,r0
    mov.b r0,@r2
cp_8:
    tst r13,r13
    bt cp_out
    mov r6,r8
    shlr r8
    mov r5,r9
    sub r8,r9                   ; r9 = first entry
    mov r9,r10
    add r6,r10                  ; r10 = end (exclusive)
    mov.l C_mask,r1
    mov.b @r1,r0
    extu.b r0,r11
    mov.l C_entok,r1
    mov.l @r1,r0
    tst r0,r0
    bf cp_e
    bsr mk_ent
    nop
cp_e:
    mov.l C_ent,r2
    mov #0,r3
cp_el:
    mov r11,r0
    tst #1,r0
    bt cp_en
    mov.l @r2,r0
    cmp/ge r9,r0
    bf cp_en
    cmp/ge r10,r0
    bt cp_en
    mov r3,r0
    shll r0
    mov.w r4,@(r0,r7)
cp_en:
    add #4,r2
    shlr r11
    add #1,r3
    mov r3,r0
    cmp/eq #8,r0
    bf cp_el
cp_out:
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 2
C_w504:
    .word 504
.align 4
C_mask:
    .long {sym['MASK']:#x}
C_have:
    .long {sym['HAVE']:#x}
C_entok:
    .long ENTOK
C_ent:
    .long ENT
C_cntvar:
    .long {CNT_VAR:#x}
C_flagsoff:
    .long {FLAGS_OFF:#x}

; mk_ent: ENT[k] = floor(MSTAB[k] * 3 / 20) (ms -> waveform entries, 150 per second) = the stock rule: the cue service's
; FUN_08cfb754 (ms / (20/3) in double, truncated) fills the deck list's half-frames the stock flags (A..C, memory cues) are
; built from, at the beat ticks' scale.
; (3 * ms) * 0xcccccccd >> 36 = floor(3 * ms / 20) for every 3 * ms below 2^32 (ms up to 1431655765, 397 h). ENTOK = 1.
; Clobbers r0..r3; keeps macl and mach.
mk_ent:
    sts.l macl,@-r15
    sts.l mach,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l E_mstab,r8
    mov.l E_ent,r9
    mov.l E_cd,r2
    mov #8,r3
me_l:
    mov.l @r8+,r1
    mov r1,r0
    add r1,r0
    add r1,r0                   ; 3 * ms
    dmulu.l r0,r2
    sts mach,r1
    shlr2 r1
    shlr2 r1                    ; (3 * ms * 0xcccccccd) >> 36
    mov.l r1,@r9
    dt r3
    bf/s me_l
    add #4,r9
    mov.l E_entok,r1
    mov #1,r0
    mov.l r0,@r1
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,mach
    rts
    lds.l @r15+,macl
.align 4
E_cd:
    .long 0xcccccccd            ; ceil(2^36 / 20)
E_mstab:
    .long {sym['MSTAB']:#x}
E_ent:
    .long ENT
E_entok:
    .long ENTOK

; mk_dcol: the main screen's per-column marker routine (behind stage 1's pre-hook, or on its entry), r4..r6 = its arguments
mk_dcol:
    mov.l r7,@-r15
    sts.l pr,@-r15
    mov.l D_cols,r7
    bsr mk_cap
    nop
    lds.l @r15+,pr
    mov.l @r15+,r7
{REPLAY_D}
    mov.l D_next,r0
    jmp @r0
    nop
.align 4
D_cols:
    .long DCOLS
D_next:
    .long {DETAIL_CONT:#x}

; mk_pcol: the PERFORM per-column marker routine (on its entry)
mk_pcol:
    mov.l r7,@-r15
    sts.l pr,@-r15
    mov.l Q_cols,r7
    bsr mk_cap
    nop
    lds.l @r15+,pr
    mov.l @r15+,r7
{REPLAY_P}
    mov.l Q_next,r0
    jmp @r0
    nop
.align 4
Q_cols:
    .long PCOLS
Q_next:
    .long {PCOL_CONT if PCOL_STOCK else PCOL_NEXT:#x}

; ================================================================ drawing into the detail canvases
; mk_box: r4 = canvas address of the box's top row (column 0), r5 = box left column (may be < 0), r6 = letter, r7 = colour.
; 11 x 10 px, columns outside 0..503 skipped. Keeps r4..r15.
mk_box:
    mov.l r4,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov r6,r0
    shll2 r0
    mov r0,r1
    shll2 r0
    add r1,r0                   ; letter * 20
    mov.l X_glyph,r8
    add r0,r8
    mov #10,r9
mb_row:
    mov.w @r8+,r10
    mov #0,r11
mb_px:
    mov r10,r0
    and #1,r0
    mov r0,r3
    shlr r10
    mov r5,r0
    add r11,r0
    cmp/pz r0
    bf mb_skip
    mov.w X_w504,r1
    cmp/ge r1,r0
    bt mb_skip
    shll r0
    tst r3,r3
    bt mb_bg
    mov.w X_ink,r1
    bra mb_skip
    mov.w r1,@(r0,r4)
mb_bg:
    mov.w r7,@(r0,r4)
mb_skip:
    add #1,r11
    mov r11,r0
    cmp/eq #11,r0
    bf mb_px
    mov.w X_pitch,r1
    add r1,r4
    dt r9
    bf mb_row
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    rts
    mov.l @r15+,r4

; mk_clr: r4 = marker strip (504 x 5), r5 = box left column: the 11 x 5 px under the box := 0 (transparent). Keeps r4..r15.
mk_clr:
    mov.l r4,@-r15
    mov.l r8,@-r15
    mov #5,r8
mz_row:
    mov #0,r3
mz_px:
    mov r5,r0
    add r3,r0
    cmp/pz r0
    bf mz_skip
    mov.w X_w504,r1
    cmp/ge r1,r0
    bt mz_skip
    shll r0
    mov #0,r1
    mov.w r1,@(r0,r4)
mz_skip:
    add #1,r3
    mov r3,r0
    cmp/eq #11,r0
    bf mz_px
    mov.w X_pitch,r1
    add r1,r4
    dt r8
    bf mz_row
    mov.l @r15+,r8
    rts
    mov.l @r15+,r4

; mk_erase: r6 = a screen's COLS block, r4 / r5 = its marker strips (r5 = 0: one strip). For every column marked in ERASE (a
; stock hot cue triangle there in this frame) the strips' 11 x 5 px from the column - 4 := 0, as under a box (the triangle is
; 9 px wide at the column); ERASE and SEEN are reset for the next frame. Keeps r8..r15, macl, mach.
mk_erase:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    sts.l pr,@-r15
    mov r4,r11
    mov r5,r12
    mov r6,r8
    add #{COLS_SEEN},r8
    mov #0,r0
    mov.b r0,@r8                ; SEEN
    mov.b r0,@({COLS_LOOPS - COLS_SEEN},r8)   ; LOOPS
    add #{COLS_ERASE - COLS_SEEN},r8                ; ERASE
    mov #0,r9                   ; its byte
me_b:
    mov.b @r8,r0
    extu.b r0,r10
    tst r10,r10
    bt me_nb
    mov #0,r0
    mov.b r0,@r8
    mov r9,r5
    shll2 r5
    shll r5
    add #{BOX_DX},r5                  ; this byte's first column, as a box's left edge
me_bit:
    mov r10,r0
    tst #1,r0
    bt me_nx
    bsr mk_clr
    mov r11,r4
    tst r12,r12
    bt me_nx
    bsr mk_clr
    mov r12,r4
me_nx:
    shlr r10
    tst r10,r10
    bf/s me_bit
    add #1,r5
me_nb:
    add #1,r9
    mov r9,r0
    cmp/eq #63,r0
    bf/s me_b
    add #1,r8
    lds.l @r15+,pr
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 2
X_w504:
    .word 504
X_ink:
    .word {INK:#x}
X_pitch:
    .word {PITCH:#x}
.align 4
X_glyph:
    .long GLYPH

{MK_COLOURS}
; mk_lp: r4 = the letters that are hot LOOPS, bit k = letter k. With the 8-cue table (HAVE != 0, as mk_cap /
; mk_ov take the letters from it) the 8 hot cues stage's VAR_LOOPMASK (its stub, rec_send and del_cue keep it next to VAR_MASK;
; the pads show the loop look from it); else the byte at r5 (what the capture took from the stock flags). Clobbers r0, r1, r5.
mk_lp:
    mov.l G_have,r1
    tst r1,r1
    bt lp_stk
    mov.l @r1,r0
    tst r0,r0
    bt lp_stk
    mov.l G_loopm,r5
lp_stk:
    rts
    mov.b @r5,r4
.align 4
G_have:
    .long {sym['HAVE']:#x}
G_loopm:
    .long {sym['LOOPM']:#x}

; ================================================================ post-passes (before the strip overlay)
; mk_dpost: jumped to from 0x08dc3f4a in the main rasterizer (r15 = its frame, r11 = 0x3f0 live): for each captured letter clear
; both strips under the box, draw the box above (rows 0..9) and below (rows 132..141); clear the stock hot cue triangles of
; the ERASE columns; then the 6 displaced instructions.
mk_dpost:
    mov.l @(12,r15),r8          ; canvas
    mov.l r11,@-r15
    sts.l macl,@-r15
    sts.l mach,@-r15
    mov.l P_lpd,r5
    bsr mk_lp                   ; r4 = the loop letters
    nop
    bsr mk_colours
    nop
    mov.l P_dcols,r9
    mov #0,r10
dp_l:
    mov r10,r0
    shll r0
    mov.w @(r0,r9),r13
    extu.w r13,r13
    mov.w P_none,r1
    extu.w r1,r1
    cmp/eq r1,r13
    bt dp_n
    mov.w r1,@(r0,r9)           ; consumed
    add #{BOX_DX},r13                 ; box left column
    mov.l P_dstrip1,r4
    bsr mk_clr
    mov r13,r5
    mov.l P_dstrip2,r4
    bsr mk_clr
    mov r13,r5
    mov.l P_col,r1
    mov r10,r0
    shll r0
    mov.w @(r0,r1),r7
    extu.w r7,r7
    mov r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
    mov.l P_botoff,r4
    add r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
dp_n:
    add #1,r10
    mov r10,r0
    cmp/eq #8,r0
    bf dp_l
    mov.l P_dstrip1,r4
    mov.l P_dstrip2,r5
    bsr mk_erase
    mov r9,r6
    mov.l P_entok,r1
    mov #0,r0
    mov.l r0,@r1                ; next frame: the 8-cue entries again
    lds.l @r15+,mach
    lds.l @r15+,macl
    mov.l @r15+,r11
    mov #5,r12
    mov.l P_ov8,r8
    mov.l @(12,r15),r9
    mov.l P_ov10,r10
    mov.l P_ov13,r13
    mov.l P_ov14,r14
    mov.l P_dres,r0
    jmp @r0
    nop
.align 2
P_none:
    .word 0xffff
.align 4
P_dcols:
    .long DCOLS
P_dstrip1:
    .long {u32(DPOST_LITS[1]):#x}
P_dstrip2:
    .long {u32(DPOST_LITS[0]):#x}
P_col:
    .long COL565
P_botoff:
    .long {BOT_ROW * PITCH:#x}
P_entok:
    .long ENTOK
P_lpd:
    .long {DCOLS + COLS_LOOPS:#x}
P_ov8:
    .long {u32(DPOST_LITS[0]):#x}
P_ov10:
    .long {u32(DPOST_LITS[1]):#x}
P_ov13:
    .long {u32(DPOST_LITS[2]):#x}
P_ov14:
    .long {u32(DPOST_LITS[3]):#x}
P_dres:
    .long {DPOST_RES:#x}

; mk_ppost: jumped to from 0x08dc2cd4 in the PERFORM rasterizer: the same with its one strip and the upper boxes only.
mk_ppost:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    sts.l macl,@-r15
    sts.l mach,@-r15
    mov.l Y_lpp,r5
    bsr mk_lp                   ; r4 = the loop letters
    nop
    bsr mk_colours
    nop
    mov.l Y_canvas,r8
    mov.l Y_cols,r9
    mov #0,r10
pp_l:
    mov r10,r0
    shll r0
    mov.w @(r0,r9),r13
    extu.w r13,r13
    mov.w Y_none,r1
    extu.w r1,r1
    cmp/eq r1,r13
    bt pp_n
    mov.w r1,@(r0,r9)
    add #{BOX_DX},r13
    mov.l Y_strip,r4
    bsr mk_clr
    mov r13,r5
    mov.l Y_col,r1
    mov r10,r0
    shll r0
    mov.w @(r0,r1),r7
    extu.w r7,r7
    mov r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
pp_n:
    add #1,r10
    mov r10,r0
    cmp/eq #8,r0
    bf pp_l
    mov.l Y_strip,r4
    mov #0,r5
    bsr mk_erase
    mov r9,r6
    mov.l Y_entok,r1
    mov #0,r0
    mov.l r0,@r1
    lds.l @r15+,mach
    lds.l @r15+,macl
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov #4,r13
    shll8 r13
    add #-16,r13
    mov #-4,r12
    mov #5,r1
    mov.l Y_ov14,r14
    mov.l Y_res,r0
    jmp @r0
    nop
.align 2
Y_none:
    .word 0xffff
.align 4
Y_canvas:
    .long {u32(P_CANVAS_LIT):#x}
Y_cols:
    .long PCOLS
Y_strip:
    .long {u32(PPOST_LIT):#x}
Y_col:
    .long COL565
Y_entok:
    .long ENTOK
Y_lpp:
    .long {PCOLS + COLS_LOOPS:#x}
Y_ov14:
    .long {u32(PPOST_LIT):#x}
Y_res:
    .long {PPOST_RES:#x}

; ================================================================ overview
; mk_ov: in place of the overview drawer FUN_08dbab58 (no arguments).
mk_ov:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l macl,@-r15
    sts.l mach,@-r15
    ; the stock A / B / C markers of the list: remember their x, save the flags, hide their hot cue bits from the drawer
    mov.l O_list,r8
    mov.l O_save,r9
    mov.l O_ovx,r10
    mov #0,r11
    mov.l O_ovl,r1              ; the loop letters of the list
    mov.l r11,@r1
    mov #101,r12
ov_c:
    mov #0,r14                  ; this entry's letters
    mov.w @r8,r0
    mov.w r0,@r9
    add #2,r9
    mov r0,r13
    mov.w O_bA,r1
    tst r1,r13
    bt ov_c1
    mov.l @(4,r8),r1
    mov.l r1,@r10
    mov #1,r0
    or r0,r11
    or r0,r14
ov_c1:
    mov.w O_bB,r1
    tst r1,r13
    bt ov_c2
    mov.l @(4,r8),r1
    mov.l r1,@(4,r10)
    mov #2,r0
    or r0,r11
    or r0,r14
ov_c2:
    mov.w O_bC,r1
    tst r1,r13
    bt ov_c3
    mov.l @(4,r8),r1
    mov.l r1,@(8,r10)
    mov #4,r0
    or r0,r11
    or r0,r14
ov_c3:
    mov.b @(8,r8),r0            ; +8 bit 0: a hot LOOP (the stock drawer's orange triangle and letter)
    tst #1,r0
    bt ov_c4
    mov.l O_ovl,r1
    mov.l @r1,r0
    or r14,r0
    mov.l r0,@r1
ov_c4:
    mov.w O_keep,r1
    and r1,r13
    mov.w r13,@r8
    dt r12
    bf/s ov_c
    add #16,r8
    mov.l O_ovm,r1
    mov.l r11,@r1
    mov.l O_prev,r1
    jsr @r1                     ; the drawer (stock, or the previous wrapper)
    nop
    mov.l O_list,r8
    mov.l O_save,r9
    mov #101,r12
ov_r:
    mov.w @r9+,r0
    mov.w r0,@r8
    dt r12
    bf/s ov_r
    add #16,r8
    mov.l O_bmp,r1
    mov.l @r1,r14               ; r14 = overview bitmap
    tst r14,r14
    bf ov_have
    bra ov_out
    nop
ov_have:
    mov.l O_ovl,r5
    bsr mk_lp                   ; r4 = the loop letters (VAR_LOOPMASK with the 8-cue table, else the list's +8 bits)
    nop
    bsr mk_colours
    nop
    mov.l O_have,r1
    tst r1,r1
    bt ov_stk
    mov.l @r1,r0
    tst r0,r0
    bt ov_stk                   ; no .EXT hot cue list: the stock A / B / C
    mov.l O_mask,r1
    mov.b @r1,r0
    extu.b r0,r11
    bsr mk_ovx8                 ; the 8-cue table's x (r11 = 0 without a track length)
    nop
    bra ov_drw
    nop
ov_stk:
    mov.l O_ovm,r1
    mov.l @r1,r11
ov_drw:
    mov #0,r8
ov_d:
    mov r11,r0
    tst #1,r0
    bt ov_dn
    bsr mk_pix                  ; r0 = the letter's box record (image recoloured if its colour changed)
    nop
    mov r0,r12
    mov.l O_ovx,r1
    mov r8,r0
    shll2 r0
    mov.l @(r0,r1),r13
    add #{OV_DX},r13
    bsr mk_fpclr
    nop
    mov r14,r4
    mov r13,r5
    mov #{OV_Y_TOP},r6
    bsr mk_blit
    mov r12,r7
    bsr mk_fpclr
    nop
    mov r14,r4
    mov r13,r5
    mov #{OV_Y_BOT},r6
    bsr mk_blit
    mov r12,r7
ov_dn:
    shlr r11
    add #1,r8
    mov r8,r0
    cmp/eq #8,r0
    bf ov_d
    ; the cue point markers again on top (the stock draws them last: flag 2 -> 489 at (x, 0), flag 4 -> 468 at (x + 4, 0x33))
    mov.l O_list,r8
    mov #101,r9
ov_p:
    mov.w @r8,r0
    tst #2,r0
    bt ov_p2
    bsr mk_fpclr
    nop
    mov r14,r4
    mov.l @(4,r8),r5
    mov #0,r6
    mov.w O_489,r7
    mov.l O_helper,r1
    jsr @r1
    nop
ov_p2:
    mov.w @r8,r0
    tst #4,r0
    bt ov_p3
    bsr mk_fpclr
    nop
    mov r14,r4
    mov.l @(4,r8),r5
    add #4,r5
    mov #0x33,r6
    mov.w O_468,r7
    mov.l O_helper,r1
    jsr @r1
    nop
ov_p3:
    dt r9
    bf/s ov_p
    add #16,r8
ov_out:
    lds.l @r15+,mach
    lds.l @r15+,macl
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
.align 2
O_bA:
    .word 0x120
O_bB:
    .word 0x240
O_bC:
    .word 0x480
O_keep:
    .word 0xf81f
O_489:
    .word 489
O_468:
    .word 468
.align 4
O_list:
    .long {OV_LIST:#x}
O_save:
    .long OVSAVE
O_ovx:
    .long OVX
O_ovm:
    .long OVM
O_ovl:
    .long OVL
O_prev:
    .long {'mk_ovtramp' if OV_STOCK_ENTRY else hex(OV_PREV)}
O_bmp:
    .long {OV_BMP:#x}
O_mask:
    .long {sym['MASK']:#x}
O_have:
    .long {sym['HAVE']:#x}
O_helper:
    .long {HELPER:#x}

; mk_ovtramp: the drawer's 6 displaced pushes, then the rest of it (its own sts.l pr keeps our return address)
mk_ovtramp:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l T_res,r1
    jmp @r1
    nop
.align 4
T_res:
    .long {OV_RES:#x}

; mk_ovx8: OVX[k] = ENT[k] * 500 / length, at most 500 (unsigned) = the stock flag builder FUN_08db5e6a's x (0x08db617e:
; mov #125; shll2; mul.l; udiv by 0x0ba6d0dc; MK2 0x095210ba the same) for a stock A / B / C at the same entry, so a box sits
; where the stock (and the no8hc build) puts it. r11 = 0 without a length.
mk_ovx8:
    sts.l pr,@-r15
    sts.l macl,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r12,@-r15
    mov.l V_len,r1
    mov.l @r1,r10
    tst r10,r10
    bf ox_go
    bra ox_out
    mov #0,r11
ox_go:
    bsr mk_ent
    nop
    mov.l V_ent,r8
    mov.l V_ovx,r9
    mov #8,r12
ox_l:
    mov.l @r8+,r1
    mov #125,r0
    shll2 r0                    ; 500 (the multiply before the divide, as stock)
    mul.l r0,r1
    sts macl,r1                 ; ENT * 500
    mov r10,r0
    mov.l V_udiv,r2
    jsr @r2
    nop
    mov.w V_500,r1
    cmp/hi r1,r0                ; unsigned: a quotient >= 2^31 is clamped too
    bf ox_ok
    mov r1,r0
ox_ok:
    mov.l r0,@r9
    dt r12
    bf/s ox_l
    add #4,r9
ox_out:
    mov.l @r15+,r12
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,macl
    lds.l @r15+,pr
    rts
    nop
.align 2
V_500:
    .word 500
.align 4
V_len:
    .long {LEN_VAR:#x}
V_ent:
    .long ENT
V_ovx:
    .long OVX
V_udiv:
    .long {UDIV:#x}

; mk_pix: r8 = letter. When COL565[letter] differs from the colour its box image holds, repaint the image (16 x 10, through
; P2, then ocbi + synco: the 2D engine reads memory). r0 = the letter's record. Keeps r4..r15, macl.
mk_pix:
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    sts.l macl,@-r15
    mov.l W_col,r1
    mov r8,r0
    shll r0
    mov.w @(r0,r1),r9
    extu.w r9,r9
    mov.l W_last,r1
    mov.w @(r0,r1),r2
    extu.w r2,r2
    cmp/eq r2,r9
    bt px_done
    mov.w r9,@(r0,r1)
    mov r8,r0
    mov.w W_320,r1
    mul.l r1,r0
    sts macl,r10
    mov.l W_pix,r1
    add r1,r10                  ; P0 address of the box image
    mov.l W_p2,r1
    mov r10,r11
    or r1,r11                   ; its P2 mirror
    mov r8,r0
    shll2 r0
    mov r0,r1
    shll2 r0
    add r1,r0
    mov.l W_glyph,r12
    add r0,r12
    mov #10,r3
px_row:
    mov.w @r12+,r2
    mov #{OV_BLACK},r0          ; column 0: black (the MK2's 12 x 10 black rect at x + 4, under its box at x + 5)
    mov.w r0,@r11
    add #2,r11
    mov #1,r1
px_x:
    mov #12,r0                  ; columns 1..11: the box, 12..15 transparent
    cmp/ge r0,r1
    bt px_key
    mov r2,r0
    and #1,r0
    tst r0,r0
    bt px_bg
    mov.w W_ink,r0
    bra px_put
    nop
px_bg:
    bra px_put
    mov r9,r0
px_key:
    mov.w W_key,r0
px_put:
    mov.w r0,@r11
    add #2,r11
    shlr r2
    add #1,r1
    mov r1,r0
    cmp/eq #16,r0
    bf px_x
    dt r3
    bf px_row
    mov #10,r3
px_oc:
    .word 0x0a93                ; ocbi @r10
    dt r3
    bf/s px_oc
    add #32,r10
    .word 0x00ab                ; synco
px_done:
    mov r8,r0
    mov #44,r1
    mul.l r1,r0
    sts macl,r0
    mov.l W_rec,r1
    add r1,r0
    lds.l @r15+,macl
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    rts
    mov.l @r15+,r9
.align 2
W_320:
    .word 320
W_ink:
    .word {INK:#x}
W_key:
    .word {KEY:#x}
.align 4
W_col:
    .long COL565
W_last:
    .long LASTCOL
W_pix:
    .long BOXPIX
W_p2:
    .long 0xa0000000
W_glyph:
    .long GLYPH
W_rec:
    .long BOXREC

; mk_blit: FUN_08db5c84(bitmap r4, x r5, y r6, image) with r7 = one of our records instead of an image id: its prologue, then
; the stock body after the image lookup (r0 = record, r12 = bitmap, r13 = y, r14 = x); it returns to our caller.
mk_blit:
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    add #-72,r15
    mov r4,r12
    mov r6,r13
    mov r5,r14
    mov r7,r0
    mov.l H_res,r1
    jmp @r1
    nop
.align 4
H_res:
    .long {HELPER_RES:#x}

; mk_fpclr: FPSCR.PR / SZ off, as the stock code does before its GUI calls. Clobbers r0, r1.
mk_fpclr:
    sts fpscr,r0
    mov.l F_mask,r1
    and r1,r0
    lds r0,fpscr
    rts
    nop
.align 4
F_mask:
    .long {FPMASK:#x}
"""

# ------------------------------------------------------------------------------------------------ knob-1 forms
if SPLIT and not LOWROW:        # MK2 greens alone: one overview image set, painted from the overview's upper colours
    asm = _sub(asm, """W_col:
    .long COL565
""", """W_col:
    .long COLOV
""")
if LOWROW:
    # main detail: the lower box (and the clearing of the bottom strip under it) only for a letter of mk_lowm's mask (r14,
    # shifted per letter); the upper box unchanged
    asm = _sub(asm, """    bsr mk_colours
    nop
    mov.l P_dcols,r9
    mov #0,r10
dp_l:""", """    bsr mk_colours
    nop
    bsr mk_lowm                 ; r14 = the letters with a box on the lower rows
    nop
    mov r0,r14
    mov.l P_dcols,r9
    mov #0,r10
dp_l:""")
    asm = _sub(asm, """    mov.l P_dstrip1,r4
    bsr mk_clr
    mov r13,r5
    mov.l P_dstrip2,r4
    bsr mk_clr
    mov r13,r5
    mov.l P_col,r1
    mov r10,r0
    shll r0
    mov.w @(r0,r1),r7
    extu.w r7,r7
    mov r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
    mov.l P_botoff,r4
    add r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
dp_n:
    add #1,r10""", """    mov.l P_dstrip1,r4
    bsr mk_clr
    mov r13,r5
    mov.l P_col,r1
    mov r10,r0
    shll r0
    mov.w @(r0,r1),r7
    extu.w r7,r7
    mov r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
    mov r14,r0
    tst #1,r0
    bt dp_n                     ; no deck slot of this track holds it (AUTO LOAD off): no lower box, its strip kept
    mov.l P_dstrip2,r4
    bsr mk_clr
    mov r13,r5
    mov.l P_botoff,r4
    add r8,r4
    mov r13,r5
    bsr mk_box
    mov r10,r6
dp_n:
    shlr r14
    add #1,r10""")
    # overview: r10 = mk_lowm's mask (kept by mk_ovx8 / mk_pixr / mk_blit's body, shifted with r11); the lower blit from the
    # lower image set (mk_pix2), only for its letters
    asm = _sub(asm, """    bsr mk_colours
    nop
    mov.l O_have,r1""", """    bsr mk_colours
    nop
    bsr mk_lowm                 ; r10 = the letters with a lower box
    nop
    mov r0,r10
    mov.l O_have,r1""")
    asm = _sub(asm, """    mov #{OV_Y_TOP},r6
    bsr mk_blit
    mov r12,r7
    bsr mk_fpclr
    nop
    mov r14,r4
    mov r13,r5
    mov #{OV_Y_BOT},r6
    bsr mk_blit
    mov r12,r7
ov_dn:
    shlr r11""".replace('{OV_Y_TOP}', str(OV_Y_TOP)).replace('{OV_Y_BOT}', str(OV_Y_BOT)), """    mov #{OV_Y_TOP},r6
    bsr mk_blit
    mov r12,r7
    mov r10,r0
    tst #1,r0
    bt ov_dn                    ; no lower box
    bsr mk_pix2                 ; r0 = the letter's lower record (image in the deck-slot colour)
    nop
    mov r0,r12
    bsr mk_fpclr
    nop
    mov r14,r4
    mov r13,r5
    mov #{OV_Y_BOT},r6
    bsr mk_blit
    mov r12,r7
ov_dn:
    shlr r10
    shlr r11""".replace('{OV_Y_TOP}', str(OV_Y_TOP)).replace('{OV_Y_BOT}', str(OV_Y_BOT)))
    # mk_pix -> mk_pixr with a table set (PIXSET: upper / lower), mk_pix2 the lower set
    asm = _sub(asm, """mk_pix:
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    sts.l macl,@-r15
    mov.l W_col,r1
    mov r8,r0
    shll r0
    mov.w @(r0,r1),r9
    extu.w r9,r9
    mov.l W_last,r1
    mov.w @(r0,r1),r2
    extu.w r2,r2
    cmp/eq r2,r9
    bt px_done
    mov.w r9,@(r0,r1)
    mov r8,r0
    mov.w W_320,r1
    mul.l r1,r0
    sts macl,r10
    mov.l W_pix,r1
    add r1,r10                  ; P0 address of the box image""", """; mk_pix2: the same for the lower row's set (COLOV + 16, LASTCOL2, the images at LOWPIX in RAM, BOXREC2)
mk_pix2:
    mov.l W_set,r1
    bra mk_pixr
    add #16,r1
mk_pix:
    mov.l W_set,r1              ; the upper row's set (COLOV, LASTCOL, BOXPIX, BOXREC)
mk_pixr:                        ; r1 = the set: +0 colours, +4 painted colours, +8 images, +12 records
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    sts.l macl,@-r15
    mov r1,r13
    mov.l @r13,r1
    mov r8,r0
    shll r0
    mov.w @(r0,r1),r9
    extu.w r9,r9
    mov.l @(4,r13),r1
    mov.w @(r0,r1),r2
    extu.w r2,r2
    cmp/eq r2,r9
    bt px_done
    mov.w r9,@(r0,r1)
    mov r8,r0
    mov.w W_320,r1
    mul.l r1,r0
    sts macl,r10
    mov.l @(8,r13),r1
    add r1,r10                  ; P0 address of the box image""")
    asm = _sub(asm, """    mov.l W_rec,r1
    add r1,r0
    lds.l @r15+,macl
    mov.l @r15+,r12""", """    mov.l @(12,r13),r1
    add r1,r0
    lds.l @r15+,macl
    mov.l @r15+,r13
    mov.l @r15+,r12""")
    asm = _sub(asm, """W_col:
    .long COL565
W_last:
    .long LASTCOL
W_pix:
    .long BOXPIX
W_p2:
    .long 0xa0000000
W_glyph:
    .long GLYPH
W_rec:
    .long BOXREC
""", """W_set:
    .long PIXSET
W_p2:
    .long 0xa0000000
W_glyph:
    .long GLYPH
""")
    # mk_lowm: the MK2's lower rows are the deck slots holding the LOADED track's cues (handler 0x09538522..46 drops another
    # track's slot; AUTO LOAD off, pads carried, load a track -> lower overview row and main detail lower row empty)
    asm += f"""
; mk_lowm: r0 = the letters with a box on the lower rows (overview, main detail): with the 8-cue table (HAVE != 0) the
; pads holding this track's cue, hc4's VAR_MASK & VAR_LOADED (= VAR_MASK with HOT CUE AUTO LOAD on; 0 for carried pads); else
; every letter (-1). VAR_LOADED is decided only in a PERFORM refresh (hc4 ui_have, at the first one after the stub's
; VAR_REBUILT): while that flag is pending (a load made with PERFORM closed, or the frames before the refresh) the letters
; that decision WILL give - no hook (full): the deck's auto-load byte (INFO + 0x3c) set -> VAR_MASK, else none (ui_ldset0 /
; ui_dec); the 8 Hot Cue Preload builds: the hook's CO_PEEK (co_load's own pads + co_auto's latch rule, nothing consumed; an
; hook without CO_PEEK answers -1: every letter). VAR_REBUILT is read before and again after VAR_LOADED / VAR_MASK (the deck task's stub
; stores the mask, then the flag: a load landing in between is taken as pending). Clobbers r0, r1 (r2..r7 / pr kept round the
; hook, which keeps r8..r14).
mk_lowm:
    mov.l M_have,r1
    tst r1,r1
    bt lm_all
    mov.l @r1,r0
    tst r0,r0
    bt lm_all
    mov.l M_rebuilt,r1
    mov.l @r1,r0
    tst r0,r0
    bf lm_pend
    mov.l M_loaded,r1
    mov.l @r1,r0
    mov.l M_mask,r1
    mov.b @r1,r1
    extu.b r1,r1
    and r1,r0
    mov.l M_rebuilt,r1
    mov.l @r1,r1
    tst r1,r1
    bf lm_pend                  ; the stub stored a new mask meanwhile: its load is pending
    rts
    nop
lm_pend:
    mov.l M_cohook,r1
    mov.l @r1,r1
    tst r1,r1
    bf lm_hook
    mov.l M_trkauto,r1
    mov.b @r1,r0                ; as ui_trkauto / ui_dec read it (a signed byte, tested whole)
    tst r0,r0
    movt r0
    add #-1,r0                  ; set -> -1 (every letter of the mask), clear -> 0
    mov.l M_mask,r1
    mov.b @r1,r1
    extu.b r1,r1
    rts
    and r1,r0
lm_hook:
    sts.l pr,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov r1,r2
    mov.l M_trkauto,r1
    mov.b @r1,r5                ; r5 = the auto-load byte (CO_AUTO's r5)
    mov.l M_mask,r1
    mov.b @r1,r6
    extu.b r6,r6                ; r6 = the mask (CO_LOAD's r5 / CO_AUTO's r6)
    jsr @r2
    mov #{CO_PEEK},r4
    mov.l M_mask,r1
    mov.b @r1,r1
    extu.b r1,r1
    and r1,r0
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r4
    mov.l @r15+,r3
    mov.l @r15+,r2
    lds.l @r15+,pr
    rts
    nop
lm_all:
    rts
    mov #-1,r0
.align 4
M_have:
    .long {sym['HAVE']:#x}
M_loaded:
    .long {sym['LOADED']:#x}
M_mask:
    .long {sym['MASK']:#x}
M_rebuilt:
    .long {PEND.get('REBUILT', 0):#x}
M_cohook:
    .long {PEND.get('COHOOK', 0):#x}
M_trkauto:
    .long {PEND.get('TRKAUTO', 0):#x}
"""

# ------------------------------------------------------------------------------------------------ MARKERS_ZORDER
# the detail markers in the XDJ-1000MK2's drawing order. The MK2's per-column routines
# (main FUN_095351ba, PERFORM FUN_09532c62) draw a hot cue's box INTO the marker strip, column by column (left to right), in
# the column's window entry by entry (loop 1: box or memory cue), then its cue points (loop 2): a later column's box / memory
# cue / cue point lies on top of an earlier box, the cue point on top of a box in its own column; the main routine draws no
# box at an element that holds the cue point (upper: element +0 bit 1, lower: bit 2), and no box left of column 5 or right of
# 491 (4 < column, column - 4 >= 0, column + 8 < 500); both take the stock window (extended to the last entry near the track
# end, none when the window ends exactly there). Without MARKERS_ZORDER the boxes are drawn after the strips, in letter order
# A..H, and the strip under every box is cleared: a memory cue or the cue point to the right of a box is hidden, an earlier
# letter lies under a later one whatever their columns (C 125 ms after D: the MK2 has C on
# top, the plain order D; memory cue + cue point one beat after G at the widest zoom: the MK2 has both on top of G, the plain order hides them).
# MARKERS_ZORDER=1: the capture also notes each letter's entry in the window (LOFF) and the cue point bits at its element
# (CUEB), and every memory cue / cue point the stock routine draws (items: key, column, type, arg); the post-pass (mk_zpost)
# sorts boxes and items by the MK2 key (column << 23 | loop 2 << 22 | entry - window start << 4 | sub: 0 memory, k + 1 box
# k, 1 cue below), clears the strip region under every box and every ERASE column (the stock A..C triangles), and replays the
# sorted list there: a box clears its span and is drawn on the canvas, an item redraws its stock image into the
# strip at the region's columns only (outside the region the stock pixels stay). 0 = the plain order above.
if ZORDER:
    sym.update(ZSD_D=ZSD_D, ZSD_P=ZSD_P)
    # the window of the stock per-column routine (and the MK2's): mk_win after both window set-ups in mk_cap
    _w = """    add r6,r10                  ; r10 = end (exclusive)
"""
    assert asm.count(_w) == 2
    asm = asm.replace(_w, _w + """    bsr mk_win                  ; the stock window: extended to the last entry near the track end, none at it
    nop
""")
    # the items the stock routine draws at this entry
    asm = _sub(asm, """    add r8,r3                   ; the entry
""", """    add r8,r3                   ; the entry
    bsr mk_item                 ; its memory cue / cue points
    nop
""")
    # each letter's entry and cue point bits, wherever its column is noted (stock flags: r2 = the entry's flags, r1 = letter)
    for old, k in (("""    bt cp_a1
    mov.w r4,@r7
""", 0), ("""    bf cp_b
    mov.w r4,@r7
""", 0), ("""    bt cp_b1
    mov r4,r0
    mov.w r0,@(2,r7)
""", 1), ("""    bf cp_c
    mov r4,r0
    mov.w r0,@(2,r7)
""", 1), ("""    bt cp_c1
    mov r4,r0
    mov.w r0,@(4,r7)
""", 2), ("""    bf cp_cs
    mov r4,r0
    mov.w r0,@(4,r7)
""", 2)):
        asm = _sub(asm, old, old + f"""    mov #{k},r1
    bsr mk_le                   ; LOFF / CUEB
    nop
""")
    asm = _sub(asm, """    cmp/ge r10,r0
    bt cp_en
    mov r3,r0
    shll r0
    mov.w r4,@(r0,r7)
cp_en:""", """    cmp/ge r10,r0
    bt cp_en
    mov.l C_cntvar,r1
    mov.l @r1,r1
    cmp/gt r1,r0
    bt cp_en                    ; the MK2 has no element past the last entry: no box for such a cue
    mov r3,r0
    shll r0
    mov.w r4,@(r0,r7)
    bsr mk_le8                  ; LOFF / CUEB of the 8-cue table's letter
    nop
cp_en:""")
    # main detail: the box loop + mk_erase -> mk_zpost (r14 = mk_lowm's letters with LOWROW, else every letter)
    _a = s0 = asm.index("""    mov.l P_dcols,r9
    mov #0,r10
dp_l:""")
    _b = asm.index("""    bsr mk_erase
    mov r9,r6
""", _a) + len("""    bsr mk_erase
    mov r9,r6
""")
    asm = asm[:_a] + ("" if LOWROW else """    mov #-1,r14
""") + """    mov.l P_dcols,r4
    mov.l P_zsd,r5
    mov r14,r6
    bsr mk_zpost                ; boxes, memory cues and cue points in the MK2's order
    mov r8,r7
""" + asm[_b:]
    asm = _sub(asm, """P_dcols:
    .long DCOLS
""", """P_dcols:
    .long DCOLS
P_zsd:
    .long ZSD_D
""")
    _a = asm.index("""    mov.l Y_canvas,r8
    mov.l Y_cols,r9
    mov #0,r10
pp_l:""")
    _b = asm.index("""    bsr mk_erase
    mov r9,r6
""", _a) + len("""    bsr mk_erase
    mov r9,r6
""")
    asm = asm[:_a] + """    mov.l Y_canvas,r7
    mov.l Y_cols,r4
    mov.l J_zsd,r5
    bsr mk_zpost                ; the PERFORM strip: upper boxes, memory cues, cue points
    mov #0,r6
""" + asm[_b:]
    asm = _sub(asm, """Y_cols:
    .long PCOLS
""", """Y_cols:
    .long PCOLS
J_zsd:
    .long ZSD_P
""")
    asm += f"""
; ================================================================ MARKERS_ZORDER: the MK2's drawing order
; mk_win: r5 = the column's entry, r6 = entries per column, r9 = the window start, r10 = start + r6 -> r10 = the window end of
; the stock routine (FUN_08dc4136 / FUN_08dc2e56) and the MK2's (FUN_095351ba / FUN_09532c62): rem = count - entry - r6 / 2
; (unsigned); rem = 0: no entry (end = start); 0 < rem <= r6: end + rem + 1 (to the last entry). Clobbers r0, r1.
mk_win:
    mov.l U_cnt,r0
    mov.l @r0,r0
    sub r5,r0
    mov r6,r1
    shlr r1
    sub r1,r0
    tst r0,r0
    bf mw_1
    rts
    mov r9,r10
mw_1:
    cmp/hi r6,r0
    bt mw_x
    add r0,r10
    add #1,r10
mw_x:
    rts
    nop

; mk_le: r1 = letter, r2 = the flags of the entry its column was noted at (u16 | byte +2 << 16), r9 = that entry, r5 / r6 the
; window, r7 = COLS: Z.LOFF[letter] = entry - window start, Z.CUEB[letter] = flags & 6. Clobbers r0, r1.
mk_le:
    mov.l r8,@-r15
    mov.l r10,@-r15
    mov.l U_dcols,r0
    cmp/eq r0,r7
    mov.l U_pz,r8
    bf le_z
    mov.l U_dz,r8
le_z:
    mov r6,r10
    shlr r10
    mov r5,r0
    sub r10,r0
    mov r9,r10
    sub r0,r10
    mov r1,r0
    shll r0
    mov.w r10,@(r0,r8)
    mov r2,r10
    mov #6,r0
    and r0,r10
    mov r1,r0
    add #{ZB_CUEB},r0
    mov.b r10,@(r0,r8)
    mov.l @r15+,r10
    rts
    mov.l @r15+,r8

; mk_le8: r3 = letter, r2 = its ENT word, r9 = the window start, r7 = COLS: Z.LOFF[letter] = ENT - start, Z.CUEB[letter] =
; the flag table's u16 & 6 at ENT (0 outside 0..count or without a table). Clobbers r0, r1.
mk_le8:
    mov.l r8,@-r15
    mov.l r10,@-r15
    mov.l U_dcols,r0
    cmp/eq r0,r7
    mov.l U_pz,r8
    bf l8_z
    mov.l U_dz,r8
l8_z:
    mov.l @r2,r10
    mov r10,r1
    sub r9,r1
    mov r3,r0
    shll r0
    mov.w r1,@(r0,r8)
    mov #0,r1
    cmp/pz r10
    bf l8_st
    mov.l U_cnt,r0
    mov.l @r0,r0
    cmp/gt r0,r10
    bt l8_st
    mov.l U_tblp,r0
    mov.l @r0,r0
    tst r0,r0
    bt l8_st
    shll2 r10
    shll r10
    add r10,r0
    mov.w @r0,r1
    mov #6,r0
    and r0,r1
l8_st:
    mov r3,r0
    add #{ZB_CUEB},r0
    mov.b r1,@(r0,r8)
    mov.l @r15+,r10
    rts
    mov.l @r15+,r8

; mk_item: in mk_cap's window scan, r3 = the entry's flags address, r9 = the entry, r4 = the column, r5 / r6 the window, r7 =
; COLS: what the stock per-column routine draws into the strips at this entry (columns 4..491; FUN_08dc4136 / FUN_08dc2e56):
; a memory cue (u16 bit 0, colour index +4 in 0..8), the cue point above (bit 1) and below (bit 2, main screen; drawn in the
; routine's loop 2) -> Z items {{key, column, type, arg}} while NITEM < ZITEMS. Keeps r3..r15.
mk_item:
    mov #4,r0
    cmp/ge r0,r4
    bf mi_x
    mov.w U_491,r0
    cmp/gt r0,r4
    bt mi_x
    mov.w @r3,r0
    tst #7,r0
    bt mi_x
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    sts.l pr,@-r15
    extu.w r0,r11
    mov.l U_dcols,r0
    cmp/eq r0,r7
    mov.l U_pz,r8
    bf mi_z
    mov.l U_dz,r8
mi_z:
    mov r6,r1
    shlr r1
    mov r5,r2
    sub r1,r2
    mov r9,r10
    sub r2,r10
    shll2 r10
    shll2 r10
    mov r4,r1
    shll16 r1
    shll2 r1
    shll2 r1
    shll2 r1
    shll r1
    or r1,r10                   ; key: column << 23 | (entry - start) << 4
    mov.l @({ZB_N},r8),r9
    mov r11,r0
    tst #1,r0
    bt mi_c
    mov.l @(4,r3),r2            ; the memory cue's colour index
    cmp/pz r2
    bf mi_c
    mov #9,r0
    cmp/ge r0,r2
    bt mi_c
    mov r10,r1
    bsr mi_put
    mov #0,r0
mi_c:
    mov r11,r0
    tst #2,r0
    bt mi_c2
    mov.l U_l2,r1
    or r10,r1
    mov #0,r2
    bsr mi_put
    mov #1,r0
mi_c2:
    mov r11,r0
    tst #4,r0
    bt mi_e
    mov.l U_l2,r1
    or r10,r1
    add #1,r1
    mov #0,r2
    bsr mi_put
    mov #2,r0
mi_e:
    mov.l r9,@({ZB_N},r8)
    lds.l @r15+,pr
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
mi_x:
    rts
    nop

; mi_put: r8 = Z, r9 = NITEM, r1 = key, r0 = type, r2 = arg, r4 = column: one more item while NITEM < ZITEMS (a full list keeps
; the rest as the stock drew them: cleared under a box). Clobbers r0, r12.
mi_put:
    mov #{ZITEMS},r12
    cmp/hs r12,r9
    bt mp_x
    mov r9,r12
    shll2 r12
    shll r12
    add r8,r12
    add #{ZB_ITEMS},r12
    mov.l r1,@r12
    mov.b r0,@(6,r12)
    mov r2,r0
    mov.b r0,@(7,r12)
    mov r4,r0
    mov.w r0,@(4,r12)
    add #1,r9
mp_x:
    rts
    nop
.align 2
U_491:
    .word 491
.align 4
U_cnt:
    .long {CNT_VAR:#x}
U_tblp:
    .long {CNT_VAR + FLAGS_OFF:#x}
U_dcols:
    .long DCOLS
U_dz:
    .long {DZ:#x}
U_pz:
    .long {PZ:#x}
U_l2:
    .long 0x00400000

; mk_zpost: r4 = COLS, r5 = the screen's ZSD {{Z, upper strip, lower strip or 0, memory cue image table}}, r6 = the letters with a
; lower box (main), r7 = canvas. A: every noted letter at columns 5..491 -> a box event per row (key column << 23 | LOFF << 4 |
; letter + 1; main: none on a row whose cue point bit is set at the letter's element), COLS consumed; B: the items (PERFORM:
; not the lower cue point), NITEM := 0; C: sorted by key (insertion, unsigned); D: the region maps = every box span (11 px from
; the column - 4) on its strip + every ERASE column's span on both strips, ERASE / SEEN / LOOPS reset; E: the region's strip
; pixels := 0; F: in key order a box clears its span and is drawn on the canvas (COL565, rows 0..9 / {BOT_ROW}..), an item's
; stock image (ACCESSOR: the memory table's id / 0x1e8 / 0x1d4) goes into its strip at the region's columns, KEY transparent.
; Clobbers r0..r14 (the callers restore or reload them), keeps pr.
mk_zpost:
    sts.l pr,@-r15
    mov r4,r8
    mov r5,r9
    mov r6,r10
    mov r7,r11
    mov.l @r9,r14
    mov.l J_ev,r12
    mov #0,r13
    mov #0,r6
za_l:
    mov r6,r0
    shll r0
    mov.w @(r0,r8),r1
    extu.w r1,r1
    mov #-1,r2
    extu.w r2,r2
    cmp/eq r2,r1
    bt za_n
    mov.w r2,@(r0,r8)           ; consumed
    mov #5,r2
    cmp/ge r2,r1
    bf za_n                     ; the MK2: no box left of column 5 (4 < column, column - 4 >= 0)
    mov #125,r3
    shll2 r3
    mov r1,r2
    add #8,r2
    cmp/ge r3,r2
    bt za_n                     ; ... nor where column + 8 >= 500
    mov.w @(r0,r14),r3
    extu.w r3,r3
    shll2 r3
    shll2 r3
    mov r1,r2
    shll16 r2
    shll2 r2
    shll2 r2
    shll2 r2
    shll r2
    or r3,r2
    add #1,r2
    add r6,r2
    mov r6,r0
    add #{ZB_CUEB},r0
    mov.b @(r0,r14),r7
    mov.l @(8,r9),r0
    tst r0,r0
    bf za_m
    mov #0,r7
za_m:
    mov r7,r0
    tst #2,r0
    bf za_lo
    bsr za_put
    mov #3,r0
za_lo:
    mov.l @(8,r9),r0
    tst r0,r0
    bt za_n
    mov r10,r0
    tst #1,r0
    bt za_n
    mov r7,r0
    tst #4,r0
    bf za_n
    bsr za_put
    mov #4,r0
za_n:
    shlr r10
    add #1,r6
    mov r6,r0
    cmp/eq #8,r0
    bf za_l
    mov.l @({ZB_N},r14),r3
    mov #0,r0
    mov.l r0,@({ZB_N},r14)
    mov r14,r5
    add #{ZB_ITEMS},r5
zb_l:
    tst r3,r3
    bt zb_e
    mov.b @(6,r5),r0
    cmp/eq #2,r0
    bf zb_c
    mov.l @(8,r9),r0
    tst r0,r0
    bt zb_n
zb_c:
    mov r13,r4
    shll2 r4
    shll r4
    add r12,r4
    mov.l @r5,r0
    mov.l r0,@r4
    mov.l @(4,r5),r0
    mov.l r0,@(4,r4)
    add #1,r13
zb_n:
    add #8,r5
    bra zb_l
    add #-1,r3
zb_e:
    mov #1,r6
zc_l:
    cmp/hs r13,r6
    bt zc_e
    mov r6,r4
    shll2 r4
    shll r4
    add r12,r4
    mov.l @r4,r2
    mov.l @(4,r4),r3
    mov r6,r7
zc_j:
    tst r7,r7
    bt zc_i
    mov r4,r5
    add #-8,r5
    mov.l @r5,r1
    cmp/hi r2,r1
    bf zc_i
    mov.l r1,@r4
    mov.l @(4,r5),r1
    mov.l r1,@(4,r4)
    mov r5,r4
    bra zc_j
    add #-1,r7
zc_i:
    mov.l r2,@r4
    mov.l r3,@(4,r4)
    bra zc_l
    add #1,r6
zc_e:
    mov.l J_map,r4
    mov #32,r0
    mov #0,r1
zd_c:
    mov.l r1,@r4
    dt r0
    bf/s zd_c
    add #4,r4
    mov #0,r6
zd_l:
    cmp/hs r13,r6
    bt zd_e
    mov r6,r4
    shll2 r4
    shll r4
    add r12,r4
    mov.b @(6,r4),r0
    mov r0,r7
    mov.w @(4,r4),r0
    mov r0,r5
    add #{BOX_DX},r5
    mov r7,r0
    cmp/eq #3,r0
    bt zd_u
    cmp/eq #4,r0
    bf zd_n
    mov.l J_map,r4
    bsr zm_span
    add #64,r4
    bra zd_n
    nop
zd_u:
    mov.l J_map,r4
    bsr zm_span
    nop
zd_n:
    bra zd_l
    add #1,r6
zd_e:
    mov r8,r7
    add #{COLS_SEEN},r7
    mov #0,r0
    mov.b r0,@r7
    mov.b r0,@({COLS_LOOPS - COLS_SEEN},r7)
    add #{COLS_ERASE - COLS_SEEN},r7
    mov #0,r6
ze_b:
    mov.b @r7,r0
    extu.b r0,r14
    tst r14,r14
    bt ze_nb
    mov #0,r0
    mov.b r0,@r7
    mov r6,r10
    shll2 r10
    shll r10
ze_bit:
    mov r14,r0
    tst #1,r0
    bt ze_nx
    mov.l J_map,r4
    mov r10,r5
    bsr zm_span
    add #{BOX_DX},r5
    mov.l @(8,r9),r0
    tst r0,r0
    bt ze_nx
    mov.l J_map,r4
    add #64,r4
    mov r10,r5
    bsr zm_span
    add #{BOX_DX},r5
ze_nx:
    shlr r14
    tst r14,r14
    bf/s ze_bit
    add #1,r10
ze_nb:
    add #1,r6
    mov r6,r0
    cmp/eq #63,r0
    bf/s ze_b
    add #1,r7
    mov.l @(4,r9),r4
    mov.l J_map,r5
    bsr zx_clear
    nop
    mov.l @(8,r9),r4
    tst r4,r4
    bt zx_skip
    mov.l J_map,r5
    bsr zx_clear
    add #64,r5
zx_skip:
    mov #0,r8
zf_l:
    cmp/hs r13,r8
    bt zf_e
    mov r8,r7
    shll2 r7
    shll r7
    add r12,r7
    mov.w @(4,r7),r0
    mov r0,r10
    mov.b @(6,r7),r0
    extu.b r0,r14
    mov.b @(7,r7),r0
    extu.b r0,r6
    mov r14,r0
    cmp/eq #3,r0
    bt zf_box
    cmp/eq #4,r0
    bt zf_box
    tst r0,r0
    bf zf_cue
    mov.l @(12,r9),r1
    mov r6,r0
    shll2 r0
    bra zf_img
    mov.l @(r0,r1),r4
zf_cue:
    cmp/eq #1,r0
    mov.w J_cueup,r4
    bt zf_img
    mov.w J_cuelo,r4
zf_img:
    mov.l J_acc,r1
    jsr @r1
    nop
    mov r0,r7
    mov.l @(4,r9),r4
    mov.l J_map,r5
    mov r14,r0
    cmp/eq #2,r0
    bf zf_bl
    mov.l @(8,r9),r4
    add #64,r5
zf_bl:
    bsr zb_blit
    mov r10,r6
    bra zf_n
    nop
zf_box:
    mov r10,r5
    add #{BOX_DX},r5
    mov.l @(4,r9),r4
    cmp/eq #3,r0
    bt zf_b1
    mov.l @(8,r9),r4
zf_b1:
    bsr mk_clr
    nop
    mov.l J_col,r1
    mov r6,r0
    shll r0
    mov.w @(r0,r1),r7
    extu.w r7,r7
    mov r11,r4
    mov r14,r0
    cmp/eq #3,r0
    bt zf_b2
    mov.l J_bot,r1
    add r1,r4
zf_b2:
    bsr mk_box
    nop
zf_n:
    bra zf_l
    add #1,r8
zf_e:
    lds.l @r15+,pr
    rts
    nop

; za_put: r2 = key, r1 = column, r0 = type, r6 = arg -> ZEV[r13++] (r12 = ZEV). Clobbers r0, r4, r5.
za_put:
    mov r13,r4
    shll2 r4
    shll r4
    add r12,r4
    mov.l r2,@r4
    mov.b r0,@(6,r4)
    mov r1,r0
    mov.w r0,@(4,r4)
    mov r6,r0
    mov.b r0,@(7,r4)
    rts
    add #1,r13

; zm_span: r4 = a 504-bit column map, r5 = a span's first column: its 11 columns (clipped to 0..503) marked. Clobbers r0..r3, r5.
zm_span:
    mov #11,r2
zs_l:
    cmp/pz r5
    bf zs_n
    mov.w J_504,r0
    cmp/ge r0,r5
    bt zs_n
    mov r5,r0
    and #7,r0
    mov #1,r3
    shld r0,r3
    mov r5,r0
    shlr2 r0
    shlr r0
    mov.b @(r0,r4),r1
    or r3,r1
    mov.b r1,@(r0,r4)
zs_n:
    dt r2
    bf/s zs_l
    add #1,r5
    rts
    nop

; zx_clear: r4 = a strip (504 x 5), r5 = its column map: every marked column's 5 px := 0. Clobbers r0..r3, r6, r7.
zx_clear:
    mov #0,r6
    mov.w J_pitch,r7
zx_l:
    mov r6,r0
    shlr2 r0
    shlr r0
    mov.b @(r0,r5),r1
    mov r6,r0
    and #7,r0
    neg r0,r0
    shld r0,r1
    mov r1,r0
    tst #1,r0
    bt zx_n
    mov r6,r2
    shll r2
    add r4,r2
    mov #0,r1
    mov #5,r3
zx_r:
    mov.w r1,@r2
    dt r3
    bf/s zx_r
    add r7,r2
zx_n:
    add #1,r6
    mov.w J_504,r0
    cmp/ge r0,r6
    bf zx_l
    rts
    nop

; zb_blit: r4 = a strip, r5 = its column map, r6 = an item's column (4..491), r7 = its image record (+4 width, +12 pixels): the
; image's rows 0..4, 9 px from the column - 4 (as FUN_08dc4136 copies it, KEY transparent), at the marked columns only.
; Clobbers r0..r3, r6; keeps r4, r5, r7..r15.
zb_blit:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.w @(4,r7),r0
    extu.w r0,r8
    shll r8
    mov.l @(12,r7),r9
    add #{BOX_DX},r6
    mov r4,r10
    mov #5,r12
zl_r:
    mov #0,r11
zl_x:
    mov r6,r1
    add r11,r1
    mov r1,r0
    shlr2 r0
    shlr r0
    mov.b @(r0,r5),r2
    mov r1,r0
    and #7,r0
    neg r0,r0
    shld r0,r2
    mov r2,r0
    tst #1,r0
    bt zl_n
    mov r11,r0
    shll r0
    mov.w @(r0,r9),r2
    extu.w r2,r2
    mov.w J_key,r3
    extu.w r3,r3
    cmp/eq r3,r2
    bt zl_n
    mov r1,r0
    shll r0
    mov.w r2,@(r0,r10)
zl_n:
    add #1,r11
    mov r11,r0
    cmp/eq #9,r0
    bf zl_x
    mov.w J_pitch,r0
    add r0,r10
    add r8,r9
    dt r12
    bf zl_r
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 2
J_504:
    .word 504
J_pitch:
    .word {PITCH:#x}
J_key:
    .word {KEY:#x}
J_cueup:
    .word {CUE_UP:#x}
J_cuelo:
    .word {CUE_LO:#x}
.align 4
J_ev:
    .long {ZEV:#x}
J_map:
    .long {ZMAP:#x}
J_acc:
    .long {ACCESSOR:#x}
J_col:
    .long COL565
J_bot:
    .long {BOT_ROW * PITCH:#x}
"""

# MARKERS_MK2CUES: the MK2's memory cue / cue point images (see the MK2CUES data block above)
if MK2CUES:
    assert BOT_ROW + 3 == 135, "the MK2's lower cue point: lower strip rows 3..8 = canvas rows 135..140"
    sym.update(CPAINTED=CPAINTED, MSLOT=MSLOT, CPTR=CPTR, CDESC=CDESC, CMASK=CMASK, MREC=MREC, OCUREC=OCUREC, OCLREC=OCLREC)
    asm = _sub(asm, """    mov r7,r11
    mov.l @r9,r14
    mov.l J_ev,r12
""", """    mov r7,r11
    bsr mk_cpaint               ; the MK2 images, painted once
    nop
    mov.l @r9,r14
    mov.l J_ev,r12
""")
    # D: every item's 11-px span joins the region of its strip (the stock 9 x 5 image there is cleared, the item drawn below)
    asm = _sub(asm, """    mov r7,r0
    cmp/eq #3,r0
    bt zd_u
    cmp/eq #4,r0
    bf zd_n
    mov.l J_map,r4
""", """    mov r7,r0
    cmp/eq #4,r0
    bt zd_lo
    cmp/eq #2,r0
    bf zd_u                     ; boxes above, memory cues, cue points above: the upper strip's region
zd_lo:
    mov.l J_map,r4
""")
    # F: an item = its MK2 image straight onto the canvas (rows 0..5 / 135..140) in key order with the boxes
    asm = _sub(asm, """    tst r0,r0
    bf zf_cue
    mov.l @(12,r9),r1
    mov r6,r0
    shll2 r0
    bra zf_img
    mov.l @(r0,r1),r4
zf_cue:
    cmp/eq #1,r0
    mov.w J_cueup,r4
    bt zf_img
    mov.w J_cuelo,r4
zf_img:
    mov.l J_acc,r1
    jsr @r1
    nop
    mov r0,r7
    mov.l @(4,r9),r4
    mov.l J_map,r5
    mov r14,r0
    cmp/eq #2,r0
    bf zf_bl
    mov.l @(8,r9),r4
    add #64,r5
zf_bl:
    bsr zb_blit
    mov r10,r6
    bra zf_n
    nop
""", f"""    mov r6,r1                   ; memory cue: its colour index 0..8
    tst r0,r0
    bt zf_ix
    mov #8,r1
    add r0,r1                   ; cue point above -> 9, below -> 10
zf_ix:
    mov.l J_cptr,r2
    shll2 r1
    add r1,r2
    mov.l @r2,r6                ; the MK2 image's pixels (16 per row)
    mov r11,r4                  ; the canvas: rows 0..5
    cmp/eq #2,r0
    bf zf_up
    mov.l J_cbot,r1             ; the cue point below: rows 135..140 (the MK2's lower strip rows 3..8)
    add r1,r4
zf_up:
    mov r10,r5
    add #{BOX_DX},r5
    bsr zc_blit
    mov #6,r7
    bra zf_n
    nop
""")
    # zb_blit (the stock image into the strip) -> zc_blit (the MK2 image onto the canvas); the ACCESSOR / stock ids go
    _a = asm.index("""; zb_blit: r4 = a strip""")
    _b = asm.index(""".align 2
J_504:""", _a)
    asm = asm[:_a] + f"""; zc_blit: r4 = the canvas address of the image's top row (column 0), r5 = its left column (0..487: items at columns
; 4..491), r6 = its pixels (16 per row), r7 = rows: 11 px per row, KEY transparent. Clobbers r0..r7.
zc_blit:
    shll r5
    add r5,r4
    mov.w J_key,r5
    extu.w r5,r5
zcb_r:
    mov r4,r1
    mov r6,r2
    mov #11,r3
zcb_x:
    mov.w @r2+,r0
    extu.w r0,r0
    cmp/eq r5,r0
    bt zcb_n
    mov.w r0,@r1
zcb_n:
    dt r3
    bf/s zcb_x
    add #2,r1
    mov.w J_pitch,r0
    add r0,r4
    dt r7
    bf/s zcb_r
    add #32,r6
    rts
    nop

; mk_cpaint: once (CPAINTED), the MK2 memory cue / cue point images into CUEPIX {CUEPIX:#x}..{CUEPIX_END:#x} from the
; descriptors CDESC {{u16 offset, fill, outline, u8 rows, u8 mask offset / 4}} and the masks CMASK {{u16 fill bits, outline bits}}
; per row (bit x = column x; outline over fill; else KEY), 16 px per row, through P2; then ocbi over the range + synco (the
; overview's 2D engine reads them by DMA, the copy-back cache must hold no stale line). Clobbers r0..r7.
mk_cpaint:
    mov.l Q_done,r1
    mov.l @r1,r0
    tst r0,r0
    bf cpt_x
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l Q_desc,r2
    mov #{len(CD)},r7
cpt_d:
    mov.w @r2,r4
    extu.w r4,r4
    mov.l Q_pix2,r1
    add r1,r4                   ; P2 destination
    mov.w @(2,r2),r0
    extu.w r0,r5                ; fill
    mov.w @(4,r2),r0
    extu.w r0,r6                ; outline
    mov.b @(6,r2),r0
    extu.b r0,r8                ; rows
    mov.b @(7,r2),r0
    extu.b r0,r0
    shll2 r0
    mov.l Q_mask,r9
    add r0,r9
cpt_r:
    mov.w @r9+,r10
    extu.w r10,r10              ; fill bits
    mov.w @r9+,r3
    extu.w r3,r3                ; outline bits
    mov #16,r1
cpt_p:
    mov.w Q_key,r0
    shlr r10
    bf cpt_nf
    mov r5,r0
cpt_nf:
    shlr r3
    bf cpt_no
    mov r6,r0
cpt_no:
    mov.w r0,@r4
    dt r1
    bf/s cpt_p
    add #2,r4
    dt r8
    bf cpt_r
    dt r7
    bf/s cpt_d
    add #8,r2
    mov.l Q_pix,r4
    mov #{CUEPIX_LEN // 32},r1
cpt_oc:
    .word 0x0493                ; ocbi @r4
    dt r1
    bf/s cpt_oc
    add #32,r4
    .word 0x00ab                ; synco
    mov.l Q_done,r1
    mov #1,r0
    mov.l r0,@r1
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
cpt_x:
    rts
    nop
.align 2
Q_key:
    .word {KEY:#x}
.align 4
Q_done:
    .long {CPAINTED:#x}
Q_desc:
    .long {CDESC:#x}
Q_mask:
    .long {CMASK:#x}
Q_pix:
    .long {CUEPIX:#x}
Q_pix2:
    .long {CUEPIX | 0xa0000000:#x}
""" + asm[_b:]
    asm = _sub(asm, """J_cueup:
    .word {CUE_UP:#x}
J_cuelo:
    .word {CUE_LO:#x}
""".format(CUE_UP=CUE_UP, CUE_LO=CUE_LO), "")
    asm = _sub(asm, """J_acc:
    .long {ACCESSOR:#x}
""".format(ACCESSOR=ACCESSOR), f"""J_cptr:
    .long {CPTR:#x}
J_cbot:
    .long {(BOT_ROW + 3) * PITCH:#x}
""")
    # the overview: bits 0..2 hidden from the stock drawer as well; the memory cues before the boxes, the cue point after
    asm = _sub(asm, """O_keep:
    .word 0xf81f
""", """O_keep:
    .word 0xf818
""")
    asm = _sub(asm, """ov_have:
    mov.l O_ovl,r5
""", """ov_have:
    bsr mk_cpaint               ; the MK2 images, painted once
    nop
    mov.l O_ovl,r5
""")
    asm = _sub(asm, """ov_drw:
    mov #0,r8
""", """ov_drw:
    bsr mk_ovmem                ; the memory cues first (the list's memory entries come before its hot cues)
    nop
    mov #0,r8
""")
    asm = _sub(asm, """    mov r14,r4
    mov.l @(4,r8),r5
    mov #0,r6
    mov.w O_489,r7
    mov.l O_helper,r1
    jsr @r1
    nop
ov_p2:""", """    mov r14,r4
    mov.l @(4,r8),r5
    add #2,r5
    mov #2,r6
    mov.l O_ocu,r7              ; the MK2's white 15 x 8 at (x + 2, 2)
    bsr mk_blit
    nop
ov_p2:""")
    asm = _sub(asm, """    mov r14,r4
    mov.l @(4,r8),r5
    add #4,r5
    mov #0x33,r6
    mov.w O_468,r7
    mov.l O_helper,r1
    jsr @r1
    nop
ov_p3:""", """    mov r14,r4
    mov.l @(4,r8),r5
    add #2,r5
    mov #51,r6
    mov.l O_ocl,r7              ; the MK2's orange in white 15 x 8 at (x + 2, 51)
    bsr mk_blit
    nop
ov_p3:""")
    asm = _sub(asm, """O_489:
    .word 489
O_468:
    .word 468
""", "")
    asm = _sub(asm, """O_helper:
    .long {HELPER:#x}
""".format(HELPER=HELPER), f"""O_ocu:
    .long {OCUREC:#x}
O_ocl:
    .long {OCLREC:#x}
""")
    asm += f"""
; mk_ovmem: r14 = the overview bitmap: every list entry with +0 bit 0 (a memory cue) -> the MK2 image of its colour index
; +0xc (0..8, else 0 = red, as FUN_09527926's default) at (x + 4, 4), in list order. Keeps r8..r15.
mk_ovmem:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l M_list,r8
    mov #101,r9
om_l:
    mov.w @r8,r0
    tst #1,r0
    bt om_n
    mov.l @(12,r8),r0
    mov #8,r1
    cmp/hi r1,r0
    bf om_i
    mov #0,r0
om_i:
    mov.l M_slot,r1
    mov.b @(r0,r1),r0
    extu.b r0,r0
    mov #44,r1
    mulu.w r1,r0
    sts macl,r7
    mov.l M_rec,r1
    add r1,r7
    bsr mk_fpclr
    nop
    mov r14,r4
    mov.l @(4,r8),r5
    add #4,r5
    bsr mk_blit
    mov #4,r6
om_n:
    dt r9
    bf/s om_l
    add #16,r8
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
.align 4
M_list:
    .long {OV_LIST:#x}
M_slot:
    .long {MSLOT:#x}
M_rec:
    .long {MREC:#x}
"""

def _cut(s, lo, hi, new=''):
    """ s with the text from the unique marker lo up to (not including) the marker hi after it replaced by new"""
    assert s.count(lo) == 1, lo
    i = s.index(lo)
    j = s.index(hi, i)
    return s[:i] + new + s[j:]


# ------------------------------------------------------------------------------------------------ the cue walk
if WALK:
    sym.update(QWD=QWD, QWP=QWP)
    # mk_cap stays for the frames whose last columns take the stock window's track-end rule (mk_win) - per column, as before:
    # no ERASE any more, and the stock letters of an entry (HAVE = 0) move into wk_let, which mk_walk's scan calls too
    asm = _sub(asm, """    mov #0,r12                  ; the window's byte +2 bits 0..3
""", "")
    _lo = asm.index("""    mov.b @(2,r3),r0
    and #15,r0
    or r0,r12
    tst r13,r13
    bf cp_sn
""")
    _hi = asm.index("cp_sn:\n", _lo)
    _let = asm[_lo:_hi].split("    bf cp_sn\n", 1)[1]
    for _l in ('cp_a1', 'cp_b1', 'cp_b', 'cp_c1', 'cp_cs', 'cp_c', 'cp_l1', 'cp_l2'):
        _let = _let.replace(_l, 'wl_' + _l[3:])
    assert 'cp_' not in _let and _let.count('    bsr mk_le                   ; LOFF / CUEB\n') == 6, _let
    asm = asm[:_lo] + """    tst r13,r13
    bf cp_sn
    bsr wk_let                  ; the stock letters of this entry
    nop
""" + asm[_hi:]
    asm = _cut(asm, "cp_mark:\n    tst r12,r12\n", "cp_8:\n", "cp_mark:\n")
    asm = _sub(asm, """.align 2
C_w504:
    .word 504
""", "")
    # no per-column entry routines
    asm = _cut(asm, "; mk_dcol: the main screen's per-column marker routine", "; ================================================================ drawing into the detail canvases")
    # no strip clears (mk_clr, mk_erase)
    asm = _cut(asm, "; mk_clr: r4 = marker strip", ".align 2\nX_w504:")
    # mk_dpost / mk_ppost: the walk first; back after the strip overlays (no overlay registers to set up)
    asm = _sub(asm, """mk_dpost:
    mov.l @(12,r15),r8          ; canvas
""", """mk_dpost:
    mov.l P_dcols,r4
    mov.l P_qw,r5
    bsr mk_walk                 ; this frame's letters / items (r15 = the rasterizer's frame)
    mov r15,r6
    mov.l @(12,r15),r8          ; canvas
""")
    asm = _sub(asm, """    mov.l @r15+,r11
    mov #5,r12
    mov.l P_ov8,r8
    mov.l @(12,r15),r9
    mov.l P_ov10,r10
    mov.l P_ov13,r13
    mov.l P_ov14,r14
    mov.l P_dres,r0
""", """    mov.l @r15+,r11
    mov.l P_dres,r0
""")
    asm = _cut(asm, "P_dstrip1:\n", "P_col:\n")
    asm = _cut(asm, "P_botoff:\n", "P_entok:\n")
    asm = _cut(asm, "P_ov8:\n", "P_dres:\n", f"P_qw:\n    .long {QWD:#x}\n")
    asm = _sub(asm, f"P_dres:\n    .long {DPOST_RES:#x}\n", f"P_dres:\n    .long {DPOST_SKIP:#x}\n")
    asm = _sub(asm, """mk_ppost:
    mov.l r8,@-r15
""", """mk_ppost:
    mov.l Y_cols,r4
    mov.l Y_qw,r5
    bsr mk_walk
    mov r15,r6
    mov.l r8,@-r15
""")
    asm = _sub(asm, """    mov.l @r15+,r8
    mov #4,r13
    shll8 r13
    add #-16,r13
    mov #-4,r12
    mov #5,r1
    mov.l Y_ov14,r14
    mov.l Y_res,r0
""", """    mov.l @r15+,r8
    mov.l Y_res,r0
""")
    asm = _cut(asm, "Y_strip:\n", "Y_col:\n")
    asm = _cut(asm, "Y_ov14:\n", "Y_res:\n", f"Y_qw:\n    .long {QWP:#x}\n")
    asm = _sub(asm, f"Y_res:\n    .long {PPOST_RES:#x}\n", f"Y_res:\n    .long {PPOST_SKIP:#x}\n")
    # mk_zpost: no region maps / strip clears (D, E), the ERASE walk gone; SEEN / LOOPS reset; a box no longer clears a strip;
    # ZSD +4 = the main screen flag (was the lower strip at +8)
    asm = _cut(asm, """zc_e:
    mov.l J_map,r4
""", """zx_skip:
    mov #0,r8
""", f"""zc_e:
    mov r8,r7
    add #{COLS_SEEN},r7
    mov #0,r0
    mov.b r0,@r7
    mov.b r0,@({COLS_LOOPS - COLS_SEEN},r7)
""")
    asm = _sub(asm, """zx_skip:
    mov #0,r8
""", """    mov #0,r8
""")
    asm = _sub(asm, f"""zf_box:
    mov r10,r5
    add #{BOX_DX},r5
    mov.l @(4,r9),r4
    cmp/eq #3,r0
    bt zf_b1
    mov.l @(8,r9),r4
zf_b1:
    bsr mk_clr
    nop
    mov.l J_col,r1
""", f"""zf_box:
    mov r10,r5
    add #{BOX_DX},r5
    mov.l J_col,r1
""")
    _zp0, _zp1 = asm.index("mk_zpost:\n"), asm.index("; za_put:")
    assert asm[_zp0:_zp1].count("    mov.l @(8,r9),r0\n") == 3 and "@(4,r9)" not in asm[_zp0:_zp1]
    asm = asm[:_zp0] + asm[_zp0:_zp1].replace("    mov.l @(8,r9),r0\n", "    mov.l @(4,r9),r0\n") + asm[_zp1:]
    asm = _cut(asm, "; zm_span: r4 = a 504-bit column map", "; zc_blit:")
    asm = _sub(asm, "J_504:\n    .word 504\n", "")
    asm = _sub(asm, f"J_map:\n    .long {ZMAP:#x}\n", "")
    asm = _sub(asm, """; mk_zpost: r4 = COLS, r5 = the screen's ZSD {{Z, upper strip, lower strip or 0, memory cue image table}}, r6 = the letters with a
; lower box (main), r7 = canvas.""".format(), """; mk_zpost: r4 = COLS, r5 = the screen's ZSD {Z, 1 on the main screen}, r6 = the letters with a lower box (main), r7 = canvas.
; (The cue walk: steps D / E below are gone - no strip holds a pixel - and a box clears nothing.)""")
    asm += f"""
; ================================================================ the cue walk
; mk_qwd / mk_qwp: in place of Tweaks stage 12's window routine qw_win in each rasterizer's window block (the caller pushes r1,
; loads the literal into it and pops it after): qw_win as before (the same r1 at its entry, every other register untouched),
; then its start (r2) and end (r6) into the screen's block {{pr, start, end}}. pr kept in the block: qw_win reads the stack.
mk_qwd:
    mov.l K_qwd,r1
    sts.l pr,@-r1
    mov.l K_qw,r1
    jsr @r1
    nop
    mov.l K_qwd,r1
    mov.l r2,@r1
    mov.l r6,@(4,r1)
    add #-4,r1
    lds.l @r1+,pr
    rts
    nop
mk_qwp:
    mov.l K_qwp,r1
    sts.l pr,@-r1
    mov.l K_qw,r1
    jsr @r1
    nop
    mov.l K_qwp,r1
    mov.l r2,@r1
    mov.l r6,@(4,r1)
    add #-4,r1
    lds.l @r1+,pr
    rts
    nop
.align 4
K_qw:
    .long {QW_PREV:#x}
K_qwd:
    .long {QWD + 4:#x}
K_qwp:
    .long {QWP + 4:#x}

; mk_walk: r4 = COLS, r5 = the screen's {{pr, start, end}}, r6 = the rasterizer's frame (@(16) entries per column n, @(20) its
; data offset: column c's entry = (c - start + offset) * n, its window [entry - n/2, + n)). Once per frame, what the per-column
; capture (mk_cap on every column start..end-1, after the stock gate) left: the letters' columns (COLS), LOFF / CUEB, the
; items, SEEN / LOOPS (stock letters). Only when the gate word is set and start < end (unsigned), as the column loop runs.
; A frame where a column's window takes the track-end rule (mk_win: rem = count - entry - n/2 <= n, unsigned; the columns'
; rem fall by n, so some column has it iff rem(start) <= (end - start) * n) or with an odd n (not 1..64, or more than 4096
; columns) runs mk_cap per column. Else the windows tile [ws0, ws0 + span): one scan of the flag table over the entries the
; items / letters can come from (8 hot cues table: columns 4..{491} only, the items' clip; stock letters: every column), an
; entry with a flag bit of either -> its column by division, mk_item and (stock letters) wk_let as mk_cap calls them; the
; 8-cue table's letters in O(8): the column whose window holds ENT[k], as mk_cap's per-column test.
; Keeps r8..r15, macl, mach.
mk_walk:
    mov.l K_gate,r0
    mov.l @r0,r0
    tst r0,r0
    bt wk_r                     ; no cue flags this frame: the stock routine was not called either
    mov.l @(4,r5),r1            ; start
    mov.l @(8,r5),r2            ; end
    cmp/hs r2,r1
    bf wk_go                    ; else no column (the rasterizer skips its loop)
wk_r:
    rts
    nop
wk_go:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    sts.l macl,@-r15
    sts.l mach,@-r15
    mov r4,r7                   ; COLS (mk_item / mk_le / mk_cap)
    mov r4,r14
    add #{COLS_SEEN},r14              ; SEEN (wk_let)
    mov r1,r12                  ; start
    mov r2,r10                  ; end
    mov.l @(20,r6),r0
    mov.l @(16,r6),r6           ; n
    mul.l r6,r0
    sts macl,r8                 ; entry(start)
    mov.l K_stk,r13             ; the scan's flag bits: items + the stock letters' families
    mov.l K_have,r1
    tst r1,r1
    bt wk_h
    mov.l @r1,r0
    tst r0,r0
    bt wk_h
    mov #7,r13                  ; the 8-cue table: items only
wk_h:
    mov r10,r0
    sub r12,r0                  ; columns
    mov.l K_maxc,r1
    cmp/hi r1,r0
    bf wk_k1
    bra wk_slow
    nop
wk_k1:
    mul.l r6,r0
    sts macl,r9                 ; span = columns * n
    mov.l K_cnt,r1
    mov.l @r1,r11               ; count (last valid entry)
    mov r11,r0
    sub r8,r0
    mov r6,r1
    shlr r1
    sub r1,r0                   ; rem(start)
    sub r1,r8                   ; r8 = ws0 = the first window's start
    mov r6,r1
    add #-1,r1
    mov #63,r2
    cmp/hi r2,r1
    bt wk_k2                    ; n not in 1..64
    cmp/hi r9,r0
    bt wk_k3                    ; else some window takes the track-end rule
wk_k2:
    bra wk_slow0
    nop
wk_k3:
    mov r8,r0
    add r9,r0
    mov.l r0,@-r15              ; ws0 + span: the end of the last window (the scan's hits use r9)
    mov.l K_flg,r1
    mov.l @r1,r3                ; the flag table
    tst r3,r3
    bt wk_8                     ; none: the 8-cue table's letters only (mk_cap: no entry scan)
    mov r12,r4                  ; first column of the scan
    mov r10,r5                  ; its end
    mov r13,r0
    cmp/eq #7,r0
    bf wk_cs                    ; stock letters: every column
    mov #4,r0
    cmp/ge r0,r4
    bt wk_c4
    mov r0,r4
wk_c4:
    mov.l K_clip,r0
    add #1,r0
    cmp/gt r0,r5
    bf wk_cs
    mov r0,r5
wk_cs:
    cmp/ge r5,r4
    bt wk_8
    mov r4,r0
    sub r12,r0
    mul.l r6,r0
    sts macl,r4
    add r8,r4                   ; lo = ws(first)
    mov r5,r0
    sub r12,r0
    mul.l r6,r0
    sts macl,r5
    add r8,r5                   ; hi = ws(end - 1) + n
    cmp/pz r4
    bt wk_lo
    mov #0,r4
wk_lo:
    mov r5,r0
    add #-1,r0
    cmp/gt r11,r0
    bf wk_hi
    mov r11,r5
    add #1,r5                   ; hi = count + 1
wk_hi:
    cmp/ge r5,r4
    bt wk_8
    mov r5,r11
    sub r4,r11                  ; entries left
    mov.l r5,@-r15              ; hi
    shll2 r4
    shll r4
    add r3,r4
    mov r4,r10                  ; &flags[lo]
wk_l:
    mov.w @r10,r0
    tst r13,r0
    bf wk_hit
wk_n:
    dt r11
    bf/s wk_l
    add #8,r10
    bra wk_8
    add #4,r15
wk_hit:
    mov.l @r15,r9
    sub r11,r9                  ; e = hi - left
    mov r9,r1
    bsr wk_div
    sub r8,r1                   ; (e - ws0) / n
    mov r1,r4
    add r12,r4                  ; its column
    mul.l r6,r1
    sts macl,r5
    add r8,r5
    mov r6,r0
    shlr r0
    add r0,r5                   ; the column's entry
    bsr mk_item
    mov r10,r3
    mov r13,r0
    cmp/eq #7,r0
    bt wk_n
    bsr wk_let
    mov r10,r3
    bra wk_n
    nop
wk_8:
    mov r13,r0
    cmp/eq #7,r0
    bf wk_xf                    ; stock letters: taken in the scan
    mov.l K_entok,r1
    mov.l @r1,r0
    tst r0,r0
    bf wk_e
    bsr mk_ent
    nop
wk_e:
    mov.l K_mask,r1
    mov.b @r1,r0
    extu.b r0,r10
    mov.l K_cnt,r1
    mov.l @r1,r11
    mov.l @r15,r5               ; ws0 + span
    mov.l K_ent,r2
    mov #0,r3
wk_el:
    mov r10,r0
    tst #1,r0
    bt wk_en
    mov.l @r2,r1
    cmp/ge r8,r1
    bf wk_en
    cmp/ge r5,r1
    bt wk_en
    cmp/gt r11,r1
    bt wk_en                    ; the MK2 has no element past the last entry
    bsr wk_div
    sub r8,r1
    mov r1,r4
    add r12,r4                  ; its column
    mul.l r6,r1
    sts macl,r9
    add r8,r9                   ; its window start
    mov r3,r0
    shll r0
    mov.w r4,@(r0,r7)
    bsr mk_le8
    nop
wk_en:
    add #4,r2
    shlr r10
    add #1,r3
    mov r3,r0
    cmp/eq #8,r0
    bf wk_el
wk_xf:
    bra wk_x
    add #4,r15
wk_slow0:
    mov r6,r0
    shlr r0
    add r0,r8                   ; back to entry(start)
wk_slow:
    mov r12,r4
    mov r8,r5
wk_sl:
    bsr mk_cap
    nop
    add #1,r4
    cmp/hs r10,r4
    bf/s wk_sl
    add r6,r5
wk_x:
    lds.l @r15+,mach
    lds.l @r15+,macl
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8

; wk_div: r1 = r1 / r6 (unsigned; r6 = n in 1..64, the quotient below 65536). Clobbers r0.
wk_div:
    mov r6,r0
    shll16 r0
    .word 0x0019                ; div0u
""" + "    .word 0x3104                ; div1 r0,r1\n" * 16 + f"""    .word 0x4124                ; rotcl r1
    rts
    extu.w r1,r1

; wk_let: the stock letters (HAVE = 0) of one entry, as mk_cap took them: r3 = the entry's flags, r9 = the entry, r4 = its
; column, r5 / r6 its window, r7 = COLS, r14 = SEEN. Clobbers r0..r3.
wk_let:
    sts.l pr,@-r15
    mov.b @(2,r3),r0
    and #15,r0
{_let}    lds.l @r15+,pr
    rts
    nop
.align 4
K_stk:
    .long 0x7e7
K_maxc:
    .long 4096
K_clip:
    .long 491
K_gate:
    .long {GATE:#x}
K_have:
    .long {sym['HAVE']:#x}
K_cnt:
    .long {CNT_VAR:#x}
K_flg:
    .long {CNT_VAR + FLAGS_OFF:#x}
K_entok:
    .long ENTOK
K_mask:
    .long {sym['MASK']:#x}
K_ent:
    .long ENT
"""

a = Asm(code_addr, sym)
a.src(asm)
code = a.assemble()
assert code_addr + len(code) <= AREA_END, f"code too large ({len(code)})"
# no PC-relative load / mova / branch in a delay slot: the SH-4A raises a slot illegal instruction exception (0x1a0)
_DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
_PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) == 0xc700 or _DELAYED(w) or (w & 0xff00) in (0x8900, 0x8b00)
_ins = [(pc, int.from_bytes(d, 'little')) for pc, d, line in a.listing if len(d) == 2 and not line.startswith('.')]
for (p0, w0), (p1, w1) in zip(_ins, _ins[1:]):
    assert not (_DELAYED(w0) and p1 == p0 + 2 and _PCREL(w1)), f"illegal delay slot at {p1:#x} ({w1:04x} after {w0:04x})"
put_bytes(code_addr, code)
L = a.labels

# ------------------------------------------------------------------------------------------------ hooks
if WALK:
    # the per-column calls skipped: bra to the FPSCR mask after the call (disp 6) + nop; the routines' entries untouched
    for at in (DCALL, PCALL):
        put16(at, 0xa006); put16(at + 2, 0x0009)
        assert (at + 4 + 2 * 6) == at + 16 and u16(at + 16) == 0x026a          # -> sts fpscr,r2
    put32(QW_LIT_D, L['mk_qwd'])
    put32(QW_LIT_P, L['mk_qwp'])
elif DET_STOCK:
    assert DETAIL % 4 == 2 and (DETAIL & ~3) + 8 == DETAIL + 6
    put_bytes(DETAIL, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['mk_dcol']))
else:
    put32(DET_LIT, L['mk_dcol'])
if WALK:
    pass
elif PCOL_STOCK:
    assert PCOL % 4 == 2 and (PCOL & ~3) + 8 == PCOL + 6
    put_bytes(PCOL, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['mk_pcol']))
else:
    put32(PCOL + 6, L['mk_pcol'])
assert DPOST % 4 == 2 and (DPOST & ~3) + 8 == DPOST + 6
put_bytes(DPOST, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['mk_dpost']))     # 0x08dc3f54 stays (never reached)
assert PPOST % 4 == 0
put_bytes(PPOST, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L['mk_ppost']))
# the 8 hot cues stage's overview layer: decided from its syms, not from the bytes. HC4_OVERVIEW=1
# (default): its ov_wrapper owns the drawer entry and mk_ov goes in front of it, its ov_markers is switched off below.
# HC4_OVERVIEW=0 (Combined): stage 2 leaves the entry stock and this stage hooks it itself (mk_ovtramp, as without HC8).
HC8_OV = bool(HC8) and HC8.get('HC4_OVERVIEW', 1) == 1
assert not HC8 or HC8_OV == ('ov_markers' in HC8), "stage 2 syms: HC4_OVERVIEW vs ov_markers"
assert not HC8 or HC8_OV or OV_STOCK_ENTRY, "HC4_OVERVIEW=0 but the overview drawer entry is not stock (another owner)"
assert not HC8_OV or (not OV_STOCK_ENTRY and OV_PREV == HC8['ov_wrapper']), \
    "HC4_OVERVIEW=1 but the overview drawer entry does not lead to the 8 hot cues stage's ov_wrapper"
if OV_STOCK_ENTRY:
    assert OV % 4 == 0
    put_bytes(OV, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L['mk_ov']))
else:
    put32(OV + 8, L['mk_ov'])
if HC8_OV:                                            # the 8 hot cues stage's own overview markers make way for ours
    om = HC8['ov_markers']
    assert hw(om, 2) == [0x2f86, 0x2f96], "8 hot cues stage's ov_markers prologue"
    put16(om, 0x000b); put16(om + 2, 0x0009)          # rts / nop

open(sys.argv[2], 'wb').write(img)
syms = dict(labels=L, AREA=AREA, DCOLS=DCOLS, PCOLS=PCOLS, COLS_SEEN=COLS_SEEN, COLS_LOOPS=COLS_LOOPS,
            COLS_ERASE=None if WALK else COLS_ERASE, COLS_SIZE=COLS_SIZE, ENT=ENT, ENTOK=ENTOK, COL565=COL565, LASTCOL=LASTCOL, OVX=OVX,
            OVM=OVM, OVL=OVL, LOOPM=sym['LOOPM'], LOOPCOL=LOOPCOL, OVSAVE=OVSAVE, GLYPH=GLYPH, GLYPHS=GLYPHS, BOXPIX=BOXPIX, BOXREC=BOXREC, CTXPTR=CTXPTR,
            MASK=sym['MASK'], MSTAB=sym['MSTAB'], HAVE=sym['HAVE'], HC8=bool(HC8), HC8_OV=HC8_OV, HC8_OV_MARKERS=HC8['ov_markers'] if HC8_OV else None, DEFCOL=DEFCOL, INK=INK, BOT_ROW=BOT_ROW, BOX_DX=BOX_DX,
            # the knobs and their tables; LOWPIX (runtime RAM) only with MARKERS_LOWROW=1 (Combined ram_map region s14)
            MK2GREEN=MK2GREEN, LOWROW=LOWROW, ZORDER=ZORDER, ZITEMS=ZITEMS, ZB=dict(LOFF=ZB_LOFF, CUEB=ZB_CUEB, N=ZB_N, ITEMS=ZB_ITEMS, SIZE=ZB_SIZE),
            DZ=DZ or None, PZ=PZ or None, ZEV=ZEV or None, ZMAP=ZMAP or None, ZSD_D=ZSD_D or None, ZSD_P=ZSD_P or None,
            MEMTAB_D=MEMTAB_D, MEMTAB_P=MEMTAB_P, CUE_UP=CUE_UP, CUE_LO=CUE_LO, DEF_D=DEF_D, DEF_U=DEF_U, DEF_L=DEF_L, LOOP_L=LOOP_L, COLOV=COLOV or None,
            LASTCOL2=LASTCOL2 or None, BOXREC2=BOXREC2 or None, PIXSET=PIXSET or None, LOADED=sym['LOADED'] if LOWROW else None,
            LOWPIX=LOWPIX if LOWROW else None, LOWPIX_END=LOWPIX_END if LOWROW else None,
            # mk_lowm's load path: VAR_REBUILT, VAR_COHOOK, the auto-load byte, the hook op (None: no 8-cue table)
            PEND=dict(PEND, CO_PEEK=CO_PEEK) if PEND else None,
            # MARKERS_MK2CUES: the MK2 memory cue / cue point images (runtime RAM CUEPIX, painted once; BOXPIX in RAM too)
            MK2CUES=MK2CUES, CUEPIX=CUEPIX if MK2CUES else None, CUEPIX_END=CUEPIX_END if MK2CUES else None,
            BOXPIX_RAM=BOXPIX if MK2CUES else None, BOXPIX_RAM_END=BOXPIX + 8 * 320 if MK2CUES else None,
            CPAINTED=CPAINTED or None, MSLOT=MSLOT or None, CPTR=CPTR or None, CDESC=CDESC or None, CMASK=CMASK or None,
            MREC=MREC or None, OCUREC=OCUREC or None, OCLREC=OCLREC or None,
            CUEOFF={(f'mem{k[1]}' if isinstance(k, tuple) else k): v for k, v in OFF.items()} if MK2CUES else None,
            # the cue walk: the per-column call blocks skipped, s12's two window literals -> mk_qwd / mk_qwp (QW_PREV = qw_win)
            WALK=WALK, QWD=QWD or None, QWP=QWP or None, QW_PREV=QW_PREV or None, DCALL=DCALL if WALK else None,
            PCALL=PCALL if WALK else None, QW_LITS=[QW_LIT_D, QW_LIT_P] if WALK else None,
            DPOST_RES=DPOST_SKIP if WALK else DPOST_RES, PPOST_RES=PPOST_SKIP if WALK else PPOST_RES,
            chain=dict(detail=None if (DET_STOCK or WALK) else DET_LIT, pcol=None if (PCOL_STOCK or WALK) else PCOL_NEXT,
                       ov=L['mk_ovtramp'] if OV_STOCK_ENTRY else OV_PREV))
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"markers: code {code_addr:#x}..{code_addr + len(code):#x} ({len(code)} B), area {AREA:#x}..{AREA_END:#x}; detail "
      f"{'cue walk (per-column calls skipped)' if WALK else 'own entry' if DET_STOCK else 'behind stage 1'}, "
      f"PERFORM {'cue walk' if WALK else 'own entry' if PCOL_STOCK else 'chained'}, overview "
      f"{'own entry' if OV_STOCK_ENTRY else f'in front of {OV_PREV:#x}'}{', 8-cue table' if HC8 else ''}"
      f"{', MK2 greens' if MK2GREEN else ''}{f', lower row (images {LOWPIX:#x}..{LOWPIX_END:#x})' if LOWROW else ''}"
      f"{', MK2 drawing order' if ZORDER else ''}"
      f"{f', MK2 memory cue / cue point images (RAM {BOXPIX:#x}..{CUEPIX_END:#x})' if MK2CUES else ''}")
print("sha256", hashlib.sha256(img).hexdigest())
