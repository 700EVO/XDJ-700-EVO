#!/usr/bin/env python3
"""Build the XDJ-700 v1.15 4-pad HOT CUE row (A-D / E-H + BANK + DELETE-CALL) mod.

usage: [HC4_OVERVIEW=0] build_hc4.py <xdj700_app.bin> <xdj1000mk2_app.bin> <out_app.bin>

HC4_OVERVIEW: 1 (default, the standalone build) = this stage's own overview marker layer
(ov_wrapper on the overview drawer entry FUN_08dbab58, triangles + letters A..H in the cue colour, its 24 marker
images, MKTAB, OVSCR, cache_inv). 0 = left out: the drawer entry stays stock, the hc4.s blocks between '; @OV_BEGIN'
and '; @OV_END' are not assembled, the 24 images / MKTAB / OVSCR are not built and the syms carry HC4_OVERVIEW=0 and
no ov_* / cache_inv / MKTAB / OVSCR key. Combined sets 0: its MK2 markers stage (Tweaks build_markers.py) draws every
overview box and hooks the stock entry itself (mk_ovtramp).

Stock-firmware base (no beat jump / RGB / colour mod). The GUI node tree keeps its
stock node count and order (the GUI looks panels up by global index); the row is
rebuilt by retargeting existing nodes:
  pads A/B/C  <- the stock pad groups 164/184/204 (18 state-image kids each; their first 6 = our
                 states 0..5 are re-targeted, kids 6..17 keep the stock art: ui_wrapper never shows them)
  pad D       <- dash image node 205 (driven by SetImage)
  BANK        <- the stock CALL group 215 (3 kids)
  DELETE-CALL <- dash image node 165 (driven by SetImage)
  REC group 211 and dash 185 are hidden at runtime.
Pad art is the MK2's A-H pads (120x63) cropped to 80 px (both rounded ends + the
centred letter kept, uniform fill dropped), with the MK2's colour bar painted over the
slot in every state (its 112x6 fill node, navy on an empty pad, the cue
colour on a stored one) and the 700's dash line baked into an 8 px gutter on pads
A/B/C/E/F/G (88 px). BANK / DELETE-CALL are the MK2's 72x53 buttons, centred in height.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sh4asm import Asm  # noqa: E402
import img_lz  # noqa: E402

BASE = 0x08000000

# ---------------------------------------------------------------- firmware facts
IMGDIR_700 = 0x08100000
IMGDIR_MK2 = 0x08120000
N_IMG_700 = 1019
LOOKUP_FN = 0x08b29708
TOUCH_FN = 0x08dd0128
TOUCH_LIT = 0x08d5278c
REFRESH_FN = 0x08dc217e
MODETAB_PTR = 0x08e63804            # the ROM screen table's PERFORM refresh word (see perform_refresh_slot)
SCRTAB_LIT = 0x08dd2dc0             # the screen manager's (FUN_08dd2c0e) table literal: entries {id, panel gi, refresh, exit}
PERF_DESC = 0x08e3b4dc
PERF_COUNT = 253
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
HOOK, RESUME = 0x08d8e05a, 0x08d8e064          # deck-list builder: source -> list copy
HOOK_STOCK = [0xd7be, 0xe350, 0xd4be, 0x33fc, 0x6df2]

G = [164, 184, 204]                 # pad A/B/C groups
ND, GBANK, NDC, NREC, NDASH = 205, 215, 165, 211, 185
ROW_Y, BTN_Y = 228, 233            # panel y (screen = +4); buttons 72x53 centred on 63
PADW_VIS, PADW = 80, 80            # pads exactly as wide as the beat-loop pads (80 px, 16-byte pitch)
PADX = [112, 197, 281, 365]        # panel x = the beat-loop columns 1/2, 1, 2, 4 (same width and gaps)
BANK_X, DC_X = 465, 538            # panel x by VISIBLE bodies: BANK->DELETE-CALL at the QUANTIZE->MEMORY pitch (73, 5-px gap); DELETE-CALL centred under the 16 pad
QUANT_NODES, MEM_NODES = [239, 240, 241, 242], [244, 245]   # right-column 72x53 state images (y 228)
CONN_NODE, CONN_IMG = 220, 363      # arrows -> MEMORY-DELETE connector line (72x25)
REGION_TBL = 0x080d5d38             # perform touch regions {x0,y0,w,h,handler}, 0x14 each

LK_HOOK, LK_MEMSET_LIT = 0x08b7a57a, 0x08b7a39c   # the cue service's hot > 3 drop and its memset pool word (hc4.s lk_*)
LK_COL_HOOK = 0x08b7a540                         # the cue service's record dispatch (hc4.s lk_colour, the LINK colours)
EARLY_STOP = 0x08b7a12c                          # the cue service's walk stops at 10 memory + 3 hot cues: mov #3 -> mov #8
DECK_MC_LIT = 0x08d8fdf0                         # the deck cue fetch's memcpy pool word (FUN_08d8fb98) -> hc4.s lk_deck
CAVE, CAVE_END = 0x080fa000, 0x080fc000   # stock 0xFF padding (HOT CUE COLOR stage uses 0x080f6000..0x080f9804, beat jump 0x080f4400.., RGB 0x080fc000..)
COLOR_CAVE = (0x080f6000, 0x080fa000)       # where the HOT CUE COLOR stage keeps its accessor hook (chained input)
ACC_CONT = 0x08b29714                        # accessor continuation the colour hook jumps to for non-colour images
VAR_BANK, VAR_BANKPREV, VAR_MASK = CAVE, CAVE + 4, CAVE + 8
VAR_REBUILT, VAR_EXTRA = CAVE + 0x10, CAVE + 0x14   # load flag; auto-load decision pending
VAR_LOOPMASK = CAVE + 0xc     # bit n = hot cue n+1 is a LOOP (+0 bit 0 of its record): the stub,
                              # rec_send and del_cue keep it next to VAR_MASK; D..H bits only in P8 builds (route B plays them)
VAR_PRESSSLOT = CAVE + 0x18   # the pressed cue: the stock key (stock-DSP builds) / the cue 0..7 (K8), 0xff = none
VAR_MYREG = CAVE + 0x1c       # 1 while one of OUR 0x16/0x17 registrations is in flight (its forwarded 0x17 must not post 0x7d3)
REGACK_LITS = (0x08d302c4, 0x08d307f0, 0x08d309c8)   # press-SM literals -> FUN_08d30ec6 (0x17 reply -> 0x7d3 to HotCueRec)
REGACK_FN = 0x08d30ec6
# MidManager pre-roll: units of audio the stream must hold before/after a cue before a registration counts as ready
# (stock 0x96 = 150 per side; both sides come from one `mov #-0x6a,rN` immediate at two sites). The DSP decode of this
# pre-roll is the ~100 ms first-call delay of a non-resident hot cue. PREROLL=<n> (1..127) shortens it; 0 keeps stock.
PREROLL = int(os.environ.get('PREROLL', '0'), 0)   # default: stock (the DSP's own pre-roll length is a separate, not yet located constant)
PREROLL_SITES = ((0x08c12480, 0xe596), (0x08c13206, 0xe696))   # mov #-0x6a,r5 / mov #-0x6a,r6
CODE = CAVE + 0x20
CODE_END = CAVE + 0x1e00                   # code must stay below the templates; the extension directory and the tables
                                            # live in the appended data area (RAM like the rest of the app, plenty of room)
TMPL16, TMPL17 = CAVE + 0x1e00, CAVE + 0x1e80   # captured engine cmd 0x16 / 0x17 messages (0x70 each)
MSTAB = CAVE + 0x1f00               # hot cue 1..8 positions (ms) from the .EXT list
PSTATE = 0x0b6c4264                 # player state: 0 = no track loaded (the needle countdown's PSTATE)
LOOPFIX_LIT, LOOPFIX_UNLOCK = 0x08dc8d9c, 0x08cfc186   # the GUI state copy's unlock pool word (one user, 0x08dc8ba0)
VAR_P8 = CAVE + 0x1f24              # 0 here; the 8 Hot Cue Preload builds (own8 P8) set 1: record / delete use the letter's own slot
VAR_HAVEEXT = CAVE + 0x1f20         # 1: the 8-cue model owns pads + markers (the stub stores 1 on every deck-list build)
                                    # 1 from boot (the image word): its 0-branches - ui_wrapper's stock pad states, the
                                    # markers' stock flags - are unreachable, nothing writes 0 (the XDJ-1000MK2's model owns
                                    # the pads at all times)
MSGBUF = CAVE + 0x1f40              # scratch for building engine commands (0x70)
SLOTCUE, SLOTUSE, SLOTCTR = CAVE + 0x1fc0, CAVE + 0x1fc4, CAVE + 0x1fd0   # DSP slot LRU cache
VAR_PRESSPEND, VAR_PRESSWAIT = CAVE + 0x1fd4, CAVE + 0x1fdc   # deferred stock pad press (CAVE + 0x1fd8 is
                                                              # unused, still zeroed)
COLTAB = CAVE + 0x1fe0                      # 8 x u16 RGB565 of hot cues A..H (paint_bars writes; BAR_POST (pads) reads, and
                                            # ov_markers in the standalone build (HC4_OVERVIEW=1))
VAR_RECLET, VAR_DELLET, VAR_DELMODE, VAR_DCFRAMES = CAVE + 0x1ff0, CAVE + 0x1ff4, CAVE + 0x1ff8, CAVE + 0x1ffc   # record/delete (see hc4.s)
VAR_DCDIS = CAVE + 0x1f28     # 1 = this DELETE-CALL touch left a mode and starts none (the MK2's 'armed' flag
                              # 0x13bc734c, inverted so the zeroed image means armed); in the zeroed template block, unused
# Hot cue carry-over words, in the zeroed template block too (no stage writes or points there; 0 = off):
#   VAR_COHOOK    the hook the 8 Hot Cue Preload builds' transplant sets (pre8.py co_hook); 0 here: no hook
#   VAR_FOREIGN   the pads holding another track's cue (the hook keeps it; tw_dcrel reads it); 0 here
#   VAR_MODELKEY  2 words: the key the 8-cue model was built for (the stub: the deck-list builder's own key)
VAR_COHOOK, VAR_FOREIGN, VAR_MODELKEY = CAVE + 0x1f2c, CAVE + 0x1f30, CAVE + 0x1f34
assert VAR_DCDIS < VAR_COHOOK and VAR_MODELKEY + 8 <= MSGBUF, "carry-over words inside the zeroed template block"
REC_SEND_LIT, DEL_SEND_LIT, SEND_THUNK = 0x08d90ef0, 0x08d81adc, 0x08cfbd54   # send-thunk literals: hot-cue record task (0x404), deck processor 0x7d7 path (0x407)
DELCHK_LIT, DELCHK_FN = 0x08d817e8, 0x08d93fc6   # deck processor 0x7d7 path: "deck holds a record of the slot" check (only load: 0x08d816b0)
DC_LONG = 240                               # (unused: the long press is 500 ms on the 1 ms counter, hc4.s tw_heldc)
assert os.environ.get('HC4_OVERVIEW', '1') in ('0', '1'), "HC4_OVERVIEW must be 0 or 1"
OV_ON = os.environ.get('HC4_OVERVIEW', '1') == '1'   # 0 = no overview marker layer (Combined)
OV_HOOK, OV_RESUME = 0x08dbab58, 0x08dbab64   # overview drawer FUN_08dbab58 entry (6 pushes displaced) / first instruction after them
OV_STOCK = [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6]
MARK_GREEN = 0x0700                         # the 700's marker green (letters 469/477/479, triangles 466/482)
MK_LETTER = {                               # 8x9 marker letters in the 700's thin font (A/B/C are the stock images)
 'D': ["......", ".####.", ".#...#", ".#....#", ".#....#", ".#....#", ".#....#", ".#...#", ".####."],
 'E': [".######", ".#.....", ".#.....", ".#.....", ".#####.", ".#.....", ".#.....", ".#.....", ".######"],
 'F': [".######", ".#.....", ".#.....", ".#.....", ".#####.", ".#.....", ".#.....", ".#.....", ".#....."],
 'G': ["..####.", ".#....#", "#......", "#......", "#..####", "#.....#", "#.....#", ".#....#", "..####."],
 'H': [".#....#", ".#....#", ".#....#", ".#....#", ".######", ".#....#", ".#....#", ".#....#", ".#....#"]}
ENG_HOOK, ENG_RESUME, ENG_LIT_AT = 0x08d2eaba, 0x08d2eac4, 0x08d2ecb8   # engine poster FUN_08d2eaba entry
ENG_STOCK = [0x2fd6, 0x2fe6, 0x4f22, 0x7ffc, 0xd17d]
APPEND = 0x091bd800                 # pixel data after the stock image end (0x091bd788)
# A-C pressed highlight: the stock perform refresh FUN_08dc217e paints the three pad groups from the stock pad-state array
# through ONE literal (load at 0x08dc23e4); it is repointed to OURSTATE, which ui_wrapper keeps (as in hc3)
STOCK_PADST, PADST_LIT = 0x0c0e6c44, 0x08dc255c

# MK2 pad art per letter: (dark, light, loop-dark, loop-light); A-D have 23 variants, E-H 9 (the MK2 group's kids:
# A 616 / 622 / 628 / 629, E 711 / 712 / 708 / 709). the faded art (621 + 23k / 713 + 9k, state
# 5, never shown: nothing produces state 5) is dropped for the loop-light art, the MK2's held hot loop.
PAD_BASE = [(616 + 23 * k, 622 + 23 * k, 628 + 23 * k, 629 + 23 * k) for k in range(4)] + \
           [(711 + 9 * k, 712 + 9 * k, 708 + 9 * k, 709 + 9 * k) for k in range(4)]
BANK_ART = (555, 556, 557)                    # normal, pressed, faded
DC_ART = (601, 602, 603, 604, 605, 606, 607, 608, 609, 594, 595, 596)   # the XDJ-1000MK2's group (node 25, kids 0..11):
# DELETE -CALL n/p/f, DELETE mode red n/p/dim, plain DELETE n/p/f (the MK2: PC control mode only), CALL n/p/f (CALL mode,
# its lit white strip). The MK2's builder FUN_0954ee50 /
# FUN_0953180c pick 0 / 1 idle / held, 3 DELETE mode, 9 / 10 CALL mode; the faded kids are never shown.
KEEP = list(range(0, 8)) + list(range(28, 92)) + list(range(112, 120))   # 120 -> 80 crop (letters at 44..78)
assert len(KEEP) == PADW_VIS
# The MK2's colour bar (the loop pads copy the MK2's look). It is not
# in the MK2's pad images: a 112x6 fill node in front of them (pad cols 3..114, rows 3..8, over the art's bevelled slot),
# always shown, its colour set every refresh (FUN_0953139c): navy on an empty pad, the cue's stored colour on a hot cue
# or hot loop, else green (cue) / orange (loop); held or not, HOT CUE COLOR on or off. Here it is painted into the pad
# images: through KEEP its cols 3..114 are crop cols 3..74 (72 px); the lookup repaints it in COLTAB (BAR_POST).
FILL_ROWS = range(3, 9)
FILL_COLS = [ox for ox, x in enumerate(KEEP) if 3 <= x <= 114]
assert FILL_COLS == list(range(3, 75))           # one run of columns: BAR_POST paints it as one
NAVY = 0x10e6                                 # empty pad (17,30,48): the MK2's colour table 0x080f9a9c entry [2]
CUE = 0x07e0                                  # hot cue, no stored colour: the MK2's green (0,255,0), entry [3] (the 700's: 0x07a0)
LOOP = 0xfc60                                 # hot loop, no stored colour: the MK2's orange (255,140,0), entry [4]
DASH, DASH_ROW = 0x6c33, 31                   # the 700's dash line (image 364)
MAGENTA = b'\x1f\xf8'
LETTERS = 'ABCDEFGH'

# the unpacker (img_lz.py) goes into ext_lookup at these marks of hc4.s; after unpacking the pad of a hot cue / hot loop
# (states 1, 3, 4, 5) it paints the bar, rows 3..8, cols 3..74 (the MK2's fill), in
# its letter's COLTAB colour (0 = none stored: the default the image has, cue green / loop orange), as paint_bars did in
# place before the images were compressed; black (0x0000) while its VAR_BLKMASK bit is set (CALL mode's off phase, the
# MK2's blink: the art and a loop's arrow stay). (@r15 = the image index, r5 = the end of the pixels: kept.)
UNPACK_MARK = '    ; @UNPACK (build_hc4.py: img_lz.unpack_body, the image into SLOT, then its bar in the cue colour)\n'
UNPACK_SUB_MARK = '; @UNPACK_SUB (build_hc4.py: img_lz.unpack_sub + the bar literals)\n'
BAR_POST = f"""    mov.l   @r15, r0            ; the image index
    mov.l   hz_barl, r1
    mov.b   @(r0,r1), r0        ; letter + 1 of a hot cue / hot loop pad (states 1, 3, 4, 5), else 0
    tst     r0, r0
    bt      hz_nobar
    add     #-1, r0             ; r0 = letter
    mov.l   hz_blk, r1
    mov.l   @r1, r3             ; VAR_BLKMASK: the letters in CALL mode's black blink phase (ui_wrapper)
    neg     r0, r1
    shld    r1, r3
    shlr    r3                  ; T = this letter's bit
    bf      hz_coltab_rd
    bra     hz_paint
    mov     #0, r3              ; black (0,0,0), the MK2's off phase
hz_coltab_rd:
    add     r0, r0
    mov.l   hz_coltab, r1
    mov.w   @(r0,r1), r3        ; COLTAB[letter]
    extu.w  r3, r3
    tst     r3, r3
    bt      hz_nobar            ; 0: no stored colour, the default as built (cue green / loop orange)
hz_paint:
    mov.l   hz_slot, r6
    mov.w   hz_bar0, r0
    add     r0, r6              ; row 3, col 3
    mov     #{len(FILL_ROWS)}, r2              ; rows {FILL_ROWS[0]}..{FILL_ROWS[-1]}
hz_row:
    mov     #{len(FILL_COLS)}, r7         ; cols {FILL_COLS[0]}..{FILL_COLS[-1]}: the whole bar (FILL_COLS: the MK2 fill's cols 3..114 through KEEP)
    mov     r6, r0
hz_col:
    mov.w   r3, @r0
    dt      r7
    bf/s    hz_col
    add     #2, r0
    mov.w   hz_pitch, r0
    dt      r2
    bf/s    hz_row
    add     r0, r6
hz_nobar:
"""
BAR_LITS = f"""hz_barl:
    .long HZ_BARL
hz_coltab:
    .long COLTAB
hz_blk:
    .long VAR_BLKMASK
hz_bar0:
    .word {(FILL_ROWS[0] * PADW + FILL_COLS[0]) * 2}                   ; (3 * 80 + 3) * 2: row 3, col 3
hz_pitch:
    .word {PADW * 2}                   ; 80 px * 2
    .align 4
"""


def u32(b, a):
    return int.from_bytes(b[a - BASE:a - BASE + 4], 'little')


def u16(b, a):
    return int.from_bytes(b[a - BASE:a - BASE + 2], 'little')


def put(b, a, data):
    o = a - BASE
    assert 0 <= o and o + len(data) <= len(b), hex(a)
    b[o:o + len(data)] = data


def p32(v):
    return (v & 0xffffffff).to_bytes(4, 'little')


def p16(v):
    return (v & 0xffff).to_bytes(2, 'little')


def ram2rom(a):
    assert DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM), hex(a)
    return a - DATA_RAM + DATA_ROM


def perform_refresh_slot(app):
    """The word holding the PERFORM screen's refresh in the screen table the manager reads.
    The manager loads its table through the literal SCRTAB_LIT: the ROM table 0x08e637fc (through its .data RAM address)
    on the stock app and in stage 2 of the Combined build - there this is MODETAB_PTR, the same bytes as before - and the
    Shortcut Screen's / Filter's copy from stage 17 on, where the ROM word is dead. Entry 0 = {0, 0x13f, refresh, exit}."""
    t = u32(app, SCRTAB_LIT)
    if DATA_RAM <= t < DATA_RAM + (DATA_ROM_END - DATA_ROM):
        t = ram2rom(t)
    assert u32(app, t) == 0 and u32(app, t + 4) == 0x13f, f"screen table {t:#x}: entry 0 is not the PERFORM screen"
    return t + 8


def image(buf, dirbase, idx):
    rec = dirbase + idx * 44
    w, h = u16(buf, rec + 4), u16(buf, rec + 6)
    assert buf[rec + 24 - BASE] == 2, "expected RGB565"
    doff = u32(buf, rec + 32)
    px = bytes(buf[dirbase + doff - BASE: dirbase + doff - BASE + w * h * 2])
    return w, h, px


def crop_pad(w, h, px):
    """MK2 120x63 pad -> PADW_VIS visible columns (both rounded ends + the centred letter), padded
    with transparent columns to PADW so the row pitch is a multiple of 16 bytes (hardware blitter)."""
    assert (w, h) == (120, 63)
    out = bytearray()
    for y in range(h):
        for x in KEEP:
            out += px[(y * w + x) * 2:(y * w + x) * 2 + 2]
        out += MAGENTA * (PADW - PADW_VIS)
    return PADW, h, bytes(out)


def fill_bar(pxp, colour):
    """the MK2's colour bar (its fill node) over a cropped pad: rows FILL_ROWS, cols FILL_COLS in colour"""
    out = bytearray(pxp)
    for y in FILL_ROWS:
        for ox in FILL_COLS:
            out[(y * PADW + ox) * 2:(y * PADW + ox) * 2 + 2] = p16(colour)
    return bytes(out)


def pad_states(mk2, letter):
    dark, light, ldark, llight = [crop_pad(*image(mk2, IMGDIR_MK2, i))[2] for i in PAD_BASE[letter]]
    # 0 empty, 1 hot loop, 2 empty held, 3 hot cue, 4 hot cue held, 5 hot loop held (ui_wrapper). The XDJ-1000MK2's look: every state gets the MK2's bar
    # (FILL_ROWS x FILL_COLS) - navy on an empty pad, the default colour on a hot cue (green) / hot loop (orange), which
    # the lookup repaints in the cue's stored colour (COLTAB, BAR_POST). A hot loop shows the MK2's loop art (letter +
    # loop arrow, centred together) the same whether idle, looping, after EXIT or paused; held, its loop-light art.
    states = [fill_bar(dark, NAVY), fill_bar(ldark, LOOP), fill_bar(light, NAVY),
              fill_bar(dark, CUE), fill_bar(light, CUE), fill_bar(llight, LOOP)]
    return [(PADW, 63, s) for s in states]


def perform_nodes(app):
    tab = ram2rom(u32(app, PERF_DESC + 0x38))
    out = {}
    for i in range(PERF_COUNT):
        r = ram2rom(u32(app, tab + 4 * i))
        out[i] = (r, app[r - BASE])
    return out


def build(app_in, mk2_in):
    app = bytearray(app_in)
    mk2 = bytes(mk2_in)
    assert len(app) == 0x091bd788 - BASE, "unexpected XDJ-700 image size"

    # ---- sanity: stock bytes at the patch sites
    import json, os
    color_syms = {}
    if os.path.exists(sys.argv[1] + '.syms.json'):
        color_syms = json.load(open(sys.argv[1] + '.syms.json'))
    acc = app[LOOKUP_FN - BASE:LOOKUP_FN - BASE + 16].hex()
    if acc == '124f11444a8b04e21842fb7223344589':
        color_chained = False
    else:
        # chained behind the HOT CUE COLOR stage: its entry hook (mov.l @(1,pc),r0 / jmp @r0 / nop / nop / .long acc_hook) owns the
        # accessor entry; we take over its "not a colour image" continuation (the .long ACC_CONT literal in its cave) instead
        assert acc.startswith('01d02b4009000900'), f"accessor entry neither stock nor the colour hook: {acc}"
        lits = [a for a in range(COLOR_CAVE[0], COLOR_CAVE[1], 4) if u32(app, a) == ACC_CONT]
        assert len(lits) == 1, f"colour-hook ACC_CONT literal not unique: {[hex(x) for x in lits]}"
        color_chained, color_cont_lit = True, lits[0]
    assert u32(app, TOUCH_LIT) == TOUCH_FN
    ui_slot = perform_refresh_slot(app)
    assert u32(app, ui_slot) == REFRESH_FN
    assert u32(app, PERF_DESC + 0x3c) == PERF_COUNT
    assert [u16(app, HOOK + 2 * i) for i in range(5)] == HOOK_STOCK, "builder hook site changed"
    assert [u16(app, ENG_HOOK + 2 * i) for i in range(5)] == ENG_STOCK, "engine poster entry changed"
    assert set(app[CAVE - BASE:CAVE_END - BASE]) == {0xff}, "cave not free"
    nodes = perform_nodes(app)
    mem = sorted(nodes.items(), key=lambda kv: kv[1][0])
    pos = {i: k for k, (i, _) in enumerate(mem)}

    def kids(g, n):
        ks = [mem[pos[g] + 1 + k][0] for k in range(n)]
        assert all(nodes[k][1] == 1 for k in ks), (g, ks)
        return ks

    assert nodes[216][1] == 5 and all(nodes[g][1] == 6 for g in G + [GBANK, NREC])
    assert all(nodes[n][1] == 1 and u32(app, nodes[n][0] + 12) == 364 for n in (ND, NDC, NDASH)), "dash nodes"
    assert u16(app, nodes[ND][0] + 8) == 441 and u16(app, nodes[NDC][0] + 8) == 212

    # ---- new images (ids 1019..): 8 letters x 6 states, BANK x3, DELETE-CALL x6
    imgs = []
    padid = []
    for L in range(8):
        ids = []
        for s, (w, h, px) in enumerate(pad_states(mk2, L)):
            ids.append(N_IMG_700 + len(imgs))
            imgs.append((w, h, px, f'pad_{LETTERS[L]}_{s}'))
        padid.append(ids)
    bankid, dcid = [], []
    for a in BANK_ART:
        w, h, px = image(mk2, IMGDIR_MK2, a)
        assert (w, h) == (72, 53)
        bankid.append(N_IMG_700 + len(imgs))
        imgs.append((w, h, px, f'bank_{a}'))
    for a in DC_ART:
        w, h, px = image(mk2, IMGDIR_MK2, a)
        assert (w, h) == (72, 53)
        dcid.append(N_IMG_700 + len(imgs))
        imgs.append((w, h, px, f'dc_{a}'))
    # right-column connector (arrows -> MEMORY-DELETE): the 72x25 line (col 36, rows 4..20) grows
    # to 72x30 (rows 4..25) so it reaches the button moved down 5 px, keeping its 4-row gap.
    w, h, px = image(app, IMGDIR_700, CONN_IMG)
    assert (w, h) == (72, 25)
    rows = [px[y * w * 2:(y + 1) * w * 2] for y in range(h)]
    conn_id = N_IMG_700 + len(imgs)
    imgs.append((w, 30, b''.join(rows[:21] + [rows[20]] * 5 + rows[21:]), 'connector_ext'))
    # overview markers for A..H: letter (8x9) + bottom triangle (copy of 482) + top triangle (copy of 466), recoloured at runtime
    def stock_img(idx):
        r = IMGDIR_700 + idx * 44
        w_, h_ = u16(app, r + 4), u16(app, r + 6)
        o = IMGDIR_700 + u32(app, r + 32)
        return w_, h_, app[o - BASE:o - BASE + w_ * h_ * 2]
    for L_ in (range(8) if OV_ON else ()):
        if L_ < 3:
            w_, h_, px_ = stock_img((469, 477, 479)[L_])
        else:
            rows_ = MK_LETTER[LETTERS[L_]]
            px_ = b''.join(b''.join(p16(MARK_GREEN) if (x < len(rows_[y]) and rows_[y][x] == '#') else MAGENTA for x in range(8)) for y in range(9))
            w_, h_ = 8, 9
        imgs.append((w_, h_, px_, f'mk_let_{LETTERS[L_]}'))
        imgs.append((*stock_img(482), f'mk_trib_{LETTERS[L_]}'))
        imgs.append((*stock_img(466), f'mk_trit_{LETTERS[L_]}'))
    assert all(w % 8 == 0 and len(px) == w * h * 2 for w, h, px, _ in imgs), "16-byte row pitch"

    # ---- append the pixel data + extension directory (stock record layout)
    # Images 0..NZ-1 (the pads, BANK, DELETE-CALL, the connector) are stored compressed (img_lz.py) and unpacked by the
    # lookup into ONE buffer, SLOT, unless SLOT holds the image already (LAST); their records point at SLOT. One buffer
    # is enough: the 700 reads an image's pixels only right after looking it up, in the same call (the image draw
    # FUN_08d255d2 -> FUN_08c2ee6c hands them to the 2D engine and waits for its end). Each image is a list of streams:
    # a pad of letter B..H is a delta on letter A's pad of the same state (they differ in the letter); A's hot cue / hot
    # loop pads are deltas on its empty (dark art) / empty held (light art) pad (the bar, the loop arrow). The lookup
    # paints the bar of a hot cue / hot loop pad (states 1, 3, 4, 5) in its letter's colour (COLTAB, from paint_bars)
    # after unpacking it. The 24 overview marker images stay raw: ov_recolour paints them in place (MKTAB holds their
    # pixel addresses; HC4_OVERVIEW=1 only: with 0 they are not built).
    NZ = 64                                     # (includes the MK2's CALL n / p / f)
    assert [n for *_, n in imgs[:NZ]][-1] == 'connector_ext' and all(n.startswith('mk_') for *_, n in imgs[NZ:])
    assert len(imgs) - NZ == (24 if OV_ON else 0)
    pix = [list(struct.unpack(f'<{w * h}H', px)) for w, h, px, _ in imgs[:NZ]]
    base_of = [None] * NZ
    for L in range(8):
        for s in range(6):
            if L:
                base_of[6 * L + s] = s                  # letter A, same state
            elif s in (1, 3, 4, 5):
                base_of[s] = {1: 0, 3: 0, 4: 2, 5: 2}[s]   # A's loop / cue on A empty, held loop / cue on A empty held
    # the DELETE-CALL group's plain DELETE on DELETE -CALL and CALL on plain DELETE, per normal / pressed /
    # faded (the MK2's CALL kids made the appended data 4.4 KB larger: Key Shift then ended past its limit 0x092f4000)
    dcn = {n: i for i, (*_, n) in enumerate(imgs) if n.startswith('dc_')}
    for a, b in ((607, 601), (608, 602), (609, 603), (594, 607), (595, 608), (596, 609)):
        base_of[dcn[f'dc_{a}']] = dcn[f'dc_{b}']
    streams = [img_lz.encode(pix[i], pix[b] if b is not None else None) for i, b in enumerate(base_of)]
    slists = img_lz.chains(streams, base_of)
    for i in range(NZ):
        assert img_lz.decode_chain(streams, slists[i], len(pix[i])) == pix[i], imgs[i][3]
    # letter + 1 of a hot cue / hot loop pad (states 1, 3, 4, 5: BAR_POST paints its bar in COLTAB), else 0
    barl = bytes((i // 6 + 1) if i < 48 and i % 6 in (1, 3, 4, 5) else 0 for i in range(NZ))
    app += b'\x00' * (APPEND - BASE - len(app))
    saddr = []
    for s in streams:
        app += b'\x00' * (-len(app) % 4)
        saddr.append(BASE + len(app))
        app += s
    app += b'\x00' * (-len(app) % 4)
    lists = []
    for c in slists:
        lists.append(BASE + len(app))
        app += b''.join(p32(saddr[k]) for k in c) + p32(0)
    HZ_CTAB = BASE + len(app)                           # per image its stream list (bases first, 0 ends it)
    app += b''.join(p32(a) for a in lists)
    HZ_BARL = BASE + len(app)
    app += barl
    app += b'\x00' * (-len(app) % 4)
    HZ_LAST = BASE + len(app)                           # the index of the image SLOT holds, -1 none
    app += p32(0xffffffff)
    app += b'\x00' * (-len(app) % 32)
    HZ_SLOT, SLOT_SZ = BASE + len(app), max(w * h * 2 for w, h, *_ in imgs[:NZ])
    app += bytes(SLOT_SZ)
    RAW_BYTES, LZ_BYTES = sum(len(px) for *_, px, _ in imgs[:NZ]), sum(len(s) for s in streams)
    recs = bytearray(44 * len(imgs) + 4)
    pixaddr = {}
    for i, (w, h, px, name) in enumerate(imgs):
        if i < NZ:
            addr = HZ_SLOT
        else:
            app += b'\x00' * (-len(app) % 32)
            addr = BASE + len(app)
            app += px
        pixaddr[name] = addr
        r = i * 44
        recs[r + 4:r + 6], recs[r + 6:r + 8] = p16(w), p16(h)
        recs[r + 24] = 2
        recs[r + 28:r + 32] = p32(i * 44)
        recs[r + 32:r + 36] = p32(addr - IMGDIR_700)
    assert BASE + len(app) < 0x09600000 - 0x100000, "appended data must stay well below BSS"
    app += b'\x00' * (-len(app) % 32)
    EXTDIR = BASE + len(app)
    app += bytes(recs)
    app += b'\x00' * (-len(app) % 32)
    TABLES = BASE + len(app)

    # ---- retarget nodes (.data initial values; bank 0 letters A-D)
    kidtab = []
    for p, g in enumerate(G):
        ks = kids(g, 6)
        kidtab += ks
        for s, k in enumerate(ks):
            r = nodes[k][0]
            assert u16(app, r + 10) == ROW_Y
            put(app, r + 8, p16(PADX[p]) + p16(ROW_Y) + p32(padid[p][s]))
    put(app, nodes[ND][0] + 8, p16(PADX[3]) + p16(ROW_Y) + p32(padid[3][0]))
    for s, k in enumerate(kids(GBANK, 3)):
        put(app, nodes[k][0] + 8, p16(BANK_X) + p16(BTN_Y) + p32(bankid[s]))
    put(app, nodes[NDC][0] + 8, p16(DC_X) + p16(BTN_Y) + p32(dcid[0]))

    # ---- right column: QUANTIZE / MEMORY-DELETE (72x53) centred on the 63-px pads, like BANK /
    #      DELETE-CALL: y 228 -> 233; their touch regions follow (232 -> 237); longer connector.
    for n in QUANT_NODES + MEM_NODES:
        r = nodes[n][0]
        assert nodes[n][1] == 1 and u16(app, r + 10) == ROW_Y
        put(app, r + 10, p16(BTN_Y))
    assert nodes[CONN_NODE][1] == 1 and u32(app, nodes[CONN_NODE][0] + 12) == CONN_IMG
    put(app, nodes[CONN_NODE][0] + 12, p32(conn_id))
    for idx in (17, 20):                          # MEMORY-DELETE, QUANTIZE
        e = REGION_TBL + idx * 0x14
        assert u32(app, e + 4) == 232 and u32(app, e + 12) == 53
        put(app, e + 4, p32(237))

    # ---- tables: PADIMG[letter*6+state] (48 x u16), KIDS[pad*6+state] (18 x u16)
    tab = b''.join(p16(i) for ids in padid for i in ids) + b''.join(p16(k) for k in kidtab)
    MKTAB = TABLES + len(tab) if OV_ON else 0    # 8 x {let pix, trib pix, trit pix, let id, trib id, trit id (u16 x3 + pad)}
    for L_ in (range(8) if OV_ON else ()):
        n_ = lambda k: N_IMG_700 + [i_ for i_, im_ in enumerate(imgs) if im_[3] == k][0]
        tab += p32(pixaddr[f'mk_let_{LETTERS[L_]}']) + p32(pixaddr[f'mk_trib_{LETTERS[L_]}']) + p32(pixaddr[f'mk_trit_{LETTERS[L_]}'])
        tab += p16(n_(f'mk_let_{LETTERS[L_]}')) + p16(n_(f'mk_trib_{LETTERS[L_]}')) + p16(n_(f'mk_trit_{LETTERS[L_]}')) + p16(0)
    OVSCR = TABLES + len(tab) if OV_ON else 0      # overview marker scratch: n, OVX[8], LX[8], ORD[8]
    tab += b'\x00' * (0x50 if OV_ON else 0)
    DELBUF = TABLES + len(tab)                     # 0xa8 message buffer for the 0x7d7 delete post
    VAR_RECPEND, VAR_RECWAIT = DELBUF + 0xa8, DELBUF + 0xac   # pending record request (hot 1..3) / frames waited
    VAR_LOADED, VAR_CALLMODE, VAR_BLINK = DELBUF + 0xb0, DELBUF + 0xb8, DELBUF + 0xbc   # loaded-into-pads mask, CALL mode, panel frame counter
    VAR_BLKMASK = DELBUF + 0xb4   # letters whose bar is black now: CALL mode's off phase (the MK2's
                                  # blink: the stock 1 ms counter 0x0b31048c at 300..600); ui_wrapper sets it, BAR_POST reads it.
    tab += b'\x00' * 0xc0
    OURSTATE = TABLES + len(tab)                   # pad A-C states the stock refresh draws (3 x u32, see PADST_LIT)
    tab += b'\x00' * 12
    LINKEXT = TABLES + len(tab)                    # hot cues 4..8 of the track (5 x 0x38 cue records, the cue table's layout:
    tab += b'\x00' * 0x118                        # the reply's entries 14..18; lk_deck fills them, the stub reads them)
    LINKCOL = TABLES + len(tab)                    # hot cues 1..8's colours (8 words, get_colours' format: lk_colour puts them
    tab += b'\x00' * 0x20                         # in the reply, lk_deck copies them here with LINKEXT, col_link publishes)
    app += bytes(tab)
    app += b'\x00' * (-len(app) % 32)
    assert BASE + len(app) < 0x09600000 - 0x100000, "appended data must stay well below BSS"

    # ---- code
    syms = dict(PSTATE=PSTATE, EXTDIR=EXTDIR, CMAX=N_IMG_700 + len(imgs), VAR_BANK=VAR_BANK, VAR_BANKPREV=VAR_BANKPREV, LINKEXT=LINKEXT, LINKCOL=LINKCOL,
                VAR_MASK=VAR_MASK, PADIMG=TABLES, KIDS=TABLES + 96, DCIMG=dcid[0],
                G0=G[0], G1=G[1], G2=G[2], ND=ND, GBANK=GBANK, NDC=NDC, NREC=NREC, NDASH=NDASH,
                HOOK_RESUME=RESUME, VAR_REBUILT=VAR_REBUILT, VAR_EXTRA=VAR_EXTRA, VAR_LOOPMASK=VAR_LOOPMASK, VAR_PRESSSLOT=VAR_PRESSSLOT, VAR_MYREG=VAR_MYREG,
                TMPL16=TMPL16, TMPL17=TMPL17, MSTAB=MSTAB, MSGBUF=MSGBUF, VAR_HAVEEXT=VAR_HAVEEXT, VAR_P8=VAR_P8, DELCHK_FN=DELCHK_FN,
                SLOTCUE=SLOTCUE, SLOTUSE=SLOTUSE, SLOTCTR=SLOTCTR, VAR_PRESSPEND=VAR_PRESSPEND, VAR_PRESSWAIT=VAR_PRESSWAIT, MKTAB=MKTAB, COLTAB=COLTAB, OVSCR=OVSCR, OV_RESUME=OV_RESUME, VAR_RECLET=VAR_RECLET, VAR_DELLET=VAR_DELLET, VAR_DELMODE=VAR_DELMODE, VAR_DCFRAMES=VAR_DCFRAMES, VAR_DCDIS=VAR_DCDIS, DELBUF=DELBUF, DC_LONG=DC_LONG, VAR_RECPEND=VAR_RECPEND, VAR_RECWAIT=VAR_RECWAIT, VAR_LOADED=VAR_LOADED, VAR_CALLMODE=VAR_CALLMODE, VAR_BLINK=VAR_BLINK, VAR_BLKMASK=VAR_BLKMASK,
                OURSTATE=OURSTATE, STOCK_PADST=STOCK_PADST, VAR_COHOOK=VAR_COHOOK, VAR_FOREIGN=VAR_FOREIGN, VAR_MODELKEY=VAR_MODELKEY,
                COLOR_ST=color_syms.get('ST', 0), COLOR_GET=color_syms.get('get_colours', 0), COLOR_AUTOLD=color_syms.get('AUTOLD', 0),
                REC_NEXT=u32(app, REC_SEND_LIT), HC4_OVERVIEW=int(OV_ON),
                COLOR_CACHE=color_syms.get('CACHE', 0),
                ENG_LIT=u32(app, ENG_LIT_AT), ENG_RESUME=ENG_RESUME,
                NZ=NZ, HZ_CTAB=HZ_CTAB, HZ_LAST=HZ_LAST, HZ_SLOT=HZ_SLOT, HZ_TAG0=0, HZ_BARL=HZ_BARL,
                SLOT=HZ_SLOT, SLOT_SZ=SLOT_SZ, LAST=HZ_LAST, CTAB=HZ_CTAB, RAW_BYTES=RAW_BYTES, LZ_BYTES=LZ_BYTES)
    if not OV_ON:                                  # no MKTAB / OVSCR at all: a stray reader fails with KeyError
        del syms['MKTAB'], syms['OVSCR']
    asm = Asm(CODE, syms)
    source = open(os.path.join(HERE, 'hc4.s')).read()
    import re
    assert source.count('; @OV_BEGIN') == 2 and source.count('; @OV_END') == 2
    if not OV_ON:
        source = re.sub(r'; @OV_BEGIN.*?; @OV_END\n', '', source, flags=re.S)
    for mark, text in ((UNPACK_MARK, img_lz.unpack_body('hz', BAR_POST)), (UNPACK_SUB_MARK, img_lz.unpack_sub('hz') + BAR_LITS)):
        assert source.count(mark) == 1
        source = source.replace(mark, text)
    asm.src(source)
    code = asm.assemble()
    assert CODE + len(code) <= CODE_END, f"code too large ({len(code)} bytes)"
    put(app, CODE, code)
    put(app, VAR_BANK, p32(0) * 6 + p32(0xff) + p32(0))   # bank 0, bankprev 0, mask 0, loop bits 0, rebuilt 0, extra 0, pressslot none, myreg 0
    put(app, TMPL16, b'\x00' * 0x1b0)  # templates, position table and message buffer start zeroed
    # VAR_HAVEEXT (CAVE + 0x1f20, inside the zero-fill above, so after it) = 1 from
    # boot: the 8-cue model owns the pads and markers before the first deck list too, as on the MK2 (with 0 the first
    # load after boot showed the stock array - no pressed highlight on a held A-C - and the markers' stock flags)
    put(app, VAR_HAVEEXT, p32(1))
    assert TMPL16 <= VAR_HAVEEXT < TMPL16 + 0x1b0 and u32(app, VAR_HAVEEXT) == 1, 'VAR_HAVEEXT not 1 in the image'
    put(app, SLOTCUE, b'\xff\xff\xff\x00' + p32(0) * 7)   # slot cache empty until a track loads; press pump idle
    put(app, COLTAB, b'\x00' * 16)                        # colours unknown until paint_bars runs (0 = none: the pads' default, the markers' green)
    put(app, VAR_RECLET, b'\x00' * 16)                    # record/delete state idle
    L = asm.labels
    if not OV_ON:                                  # the left-out blocks are not assembled
        assert not [k for k in L if k.startswith('ov_') or k in ('cache_inv', 'ci_loop')], "overview layer label assembled"
        assert len(imgs) == NZ

    # ---- patches
    if color_chained:
        put(app, color_cont_lit, p32(L['ext_lookup']))   # colour hook -> ext_lookup (state = after the displaced prologue)
    else:
        put(app, LOOKUP_FN + 2, bytes.fromhex('01d1') + bytes.fromhex('2b41') + bytes.fromhex('0900'))
        put(app, LOOKUP_FN + 8, p32(L['ext_lookup']))
    put(app, TOUCH_LIT, p32(L['touch_wrapper']))
    put(app, ui_slot, p32(L['ui_wrapper']))           # the PERFORM refresh of the screen table in use
    assert HOOK % 4 == 2
    put(app, HOOK, p16(0xd001) + p16(0x402b) + p16(0x0009) + p32(L['stub']))
    # engine poster entry (2 mod 4): mov.l @(1,pc),r0 ; jmp @r0 ; nop ; .long eng_hook
    assert ENG_HOOK % 4 == 2
    put(app, ENG_HOOK, p16(0xd001) + p16(0x402b) + p16(0x0009) + p32(L['eng_hook']))
    # the cue service (FUN_08b7a088, the DB client's builder of the deck's cue table for own-USB AND LINK tracks; as on the
    # MK2): it keeps hot cues 1..8 (lk_colour's bound 8, entries 14..18 of the reply), so its drop
    # of hot cues > 3 at 0x08b7a57a stays STOCK (so it drops hot 9+; lc_drop jumps into these
    # bytes), its memset pool word -> lk_memset (marks entries 14..18 empty), its walk's early stop at 10 memory + 3 hot
    # cues -> 10 + 8 (the dbserver sends the .EXT's hot cues last: with >= 10 memory cues D..H were never read)
    assert app[LK_HOOK - BASE:LK_HOOK - BASE + 10] == bytes.fromhex('44e000e20840b6a0260f'), "cue service drop code"
    assert LK_HOOK % 4 == 2 and u32(app, LK_MEMSET_LIT) == 0x08e1d954, "cue service memset pool word"
    put(app, LK_MEMSET_LIT, p32(L['lk_memset']))
    assert [u16(app, 0x08b7a124 + 2 * i) for i in range(9)] == [0x52fe, 0x3282, 0x8b05, 0x52ff, 0xe103, 0x3212, 0x8b01, 0xa2df, 0x0009], \
        "cue service early stop"
    put(app, EARLY_STOP, p16(0xe108))
    # the deck's cue fetch FUN_08d8fb98: memcpy(deck block, reply+0x70, 0x310) through pool word 0x08d8fdf0 (its only load
    # at 0x08d8fc5a: mov.l -> r14, mov #3,r6 / shll8 / add #16 = 0x310, jsr @r14), after the reply id check -> lk_deck
    # (the reply's hot 4..8 + colours -> LINKEXT + LINKCOL, then the memcpy)
    assert u32(app, DECK_MC_LIT) == 0x08e1d2e0, "deck cue fetch memcpy pool word"
    assert [u16(app, 0x08d8fc5a + 2 * i) for i in range(7)] == [0xde65, 0xe603, 0x64b3, 0x4618, 0x6523, 0x4e0b, 0x7610], \
        "deck cue fetch memcpy call"
    assert LINKCOL == LINKEXT + 0x118, "lk_deck copies LINKEXT + LINKCOL in one run"
    put(app, DECK_MC_LIT, p32(L['lk_deck']))
    # the HOT CUE COLOR stage's get_colours (when chained before us) must not read the deck's ANLZ cue block: every
    # track's colours come with its cue list (col_link -> COLCACHE), and its reader would re-stamp COLCACHE from the
    # block's (possibly stale) list for an own-media track on every frame. that stage is built
    # without the reader (TW_COLOURS_FROM_LIST=1: its first instruction after the stack clear loads COLCACHE, not the
    # deck key). A stage 1 built with the reader is refused here.
    if color_syms.get('get_colours'):
        gc = color_syms['get_colours']
        op = u16(app, gc + 0x10)
        lit = u32(app, ((gc + 0x10) & ~3) + 4 + (op & 0xff) * 4) if op >> 12 == 0xd else None
        assert lit is not None and lit == color_syms.get('CACHE') == u32(app, color_syms['ST'] + 0x3c), \
            ("the HOT CUE COLOR stage's get_colours still reads the ANLZ block: build it with TW_COLOURS_FROM_LIST=1 "
             f"(+0x10 loads {lit:#x}, COLCACHE {color_syms.get('CACHE', 0):#x})" if lit is not None else "get_colours +0x10")
        assert color_syms.get('COLOURS_FROM_LIST') == 1, "stage 1's syms: TW_COLOURS_FROM_LIST=1 expected"
    # its record dispatch (0x08b7a540, 0 mod 4: mov.l @(1,pc),r1 / jmp @r1 / nop / nop / .long lk_colour over the six
    # instructions tst r5,r5 / bt / mov #3,r2 / cmp/gt / bt / extu.w r6,r9; no branch lands inside, r1 is dead on every
    # path lk_colour returns to; 0x08b7a54c mov #56,r10 stays) -> the colours of hot cues 1..8 (LINK tracks)
    assert app[LK_COL_HOOK - BASE:LK_COL_HOOK - BASE + 14] == bytes.fromhex('5825 1f89 03e2 2735 1789 6d69 38ea'.replace(' ', '')), \
        "cue service record dispatch"
    assert LK_COL_HOOK % 4 == 0
    put(app, LK_COL_HOOK, p16(0xd101) + p16(0x412b) + p16(0x0009) + p16(0x0009) + p32(L['lk_colour']))
    # (There is no press_hook: dropping the forwarded 0x17 of our registrations would starve the deck's engine-ack tracking.)
    if PREROLL:
        assert 1 <= PREROLL <= 127
        for site, stock_hw in PREROLL_SITES:
            assert u16(app, site) == stock_hw, f"pre-roll immediate at {site:#x} changed"
            put(app, site, p16((stock_hw & 0xff00) | PREROLL))
    assert [u16(app, OV_HOOK + 2 * i) for i in range(6)] == OV_STOCK, "overview drawer entry changed"
    assert OV_HOOK % 4 == 0
    if OV_ON: put(app, OV_HOOK, p16(0xd001) + p16(0x402b) + p16(0x0009) + p16(0x0009) + p32(L['ov_wrapper']))
    for lit in REGACK_LITS:
        assert u32(app, lit) == REGACK_FN, f"press-SM literal {lit:#x} changed"
        put(app, lit, p32(L['reg_ack_wrapper']))
    # the record literal may already hold the HOT CUE COLOR stage's record hook (rc_hook): rec_send goes on to it (REC_NEXT)
    assert u32(app, REC_SEND_LIT) in (SEND_THUNK, color_syms.get('rc_hook')), 'record send thunk literal changed'
    assert u32(app, DEL_SEND_LIT) == SEND_THUNK, 'delete send thunk literal changed'
    for lit, name in ((REC_SEND_LIT, 'rec_send'), (DEL_SEND_LIT, 'del_send')):
        put(app, lit, p32(L[name]))
    assert u32(app, DELCHK_LIT) == DELCHK_FN, "deck record-check literal changed"
    put(app, DELCHK_LIT, p32(L['del_chk']))
    assert u32(app, PADST_LIT) == STOCK_PADST, "pad-state literal changed"
    put(app, PADST_LIT, p32(OURSTATE))
    # the BEAT LOOP pads without a track: the GUI state copy's unlock pool word -> loop_fix, then the unlock
    assert u32(app, LOOPFIX_LIT) == LOOPFIX_UNLOCK, "GUI state copy unlock literal changed"
    put(app, LOOPFIX_LIT, p32(L['loop_fix']))
    if not OV_ON:                                  # the drawer entry stays stock for the markers stage
        assert [u16(app, OV_HOOK + 2 * i) for i in range(6)] == OV_STOCK, "HC4_OVERVIEW=0 but the drawer entry changed"

    return app, dict(labels=L, syms=syms, code=code, code_end=CODE + len(code), imgs=imgs, padid=padid, bankid=bankid, dcid=dcid)


if __name__ == '__main__':
    app_in = open(sys.argv[1], 'rb').read()
    mk2_in = open(sys.argv[2], 'rb').read()
    out, info = build(app_in, mk2_in)
    open(sys.argv[3], 'wb').write(out)
    import json; json.dump({**info['syms'], **info['labels'], 'CODE_USED_END': info['code_end'], 'LK_HOOK': LK_HOOK, 'LK_MEMSET_LIT': LK_MEMSET_LIT, 'LK_COL_HOOK': LK_COL_HOOK, 'EARLY_STOP': EARLY_STOP, 'DECK_MC_LIT': DECK_MC_LIT}, open(sys.argv[3] + '.syms.json', 'w'), indent=0)
    print(f"wrote {sys.argv[3]}: {len(out)} bytes (+{len(out) - len(app_in)}), "
          f"{len(info['imgs'])} new images, code {len(info['code'])} bytes, node tree count unchanged")
    for k in ('ext_lookup', 'touch_wrapper', 'ui_wrapper', 'stub', 'eng_hook', 'eng_jump', 'ov_wrapper', 'ov_markers', 'ov_draw', 'ov_recolour'):
        if k in info['labels']: print(f"  {k} @ {info['labels'][k]:#010x}")
