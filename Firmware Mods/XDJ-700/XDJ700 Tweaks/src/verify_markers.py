"""Unit-test the MK2 HOT CUE MARKERS stage (build_markers.py) on the SH-4 interpreter.

  * hooks: the main per-column routine reaches mk_dcol (stage 1's continuation literal, or its entry), FUN_08dc2e56 / the two
    strip overlay set-ups / the overview drawer reach our routines; the stock bytes around them are untouched
  * capture: for random columns / windows / flag tables, COLS[letter] = the column whose window [e - n/2, e - n/2 + n) holds the
    letter's flag bit (stock: either family, cue list 0x20 / 0x40 / 0x80 or deck slots 0x100 / 0x200 / 0x400, the list
    family's column kept within a frame) or its entry (8-cue table, ms * 150 // 1000 = floor(3 ms / 20): the stock cue
    service's FUN_08cfb754 rule); a column whose window holds a stock hot
    cue triangle (byte +2 bits 0..3) marked in ERASE (also with the 8-cue table); also over runs of columns of one frame;
    registers r4..r15 and the stack kept, the stock routine continued with its arguments (and the 5 pushes when we own its
    entry); mk_ent itself at the 20-ms edges, past 20 min and up to 397 h, MACL / MACH kept
  * post-passes: every captured letter's box (11 x 10, the MK2 letter, its rekordbox colour whatever HOT CUE COLOR says) drawn above (and below on the main
    screen) at the column - 4, clipped to 0..503, strips cleared under it and at every ERASE column (the same 11 px), nothing
    else touched, COLS / SEEN / ERASE reset; then the stock
    overlay set-up registers exactly as its 6 instructions leave them, at its next instruction
  * overview: the drawer sees the list without hot cue bits, the list is restored afterwards, boxes drawn through the helper
    body at (x + 4, 0) and (x + 4, 50) (column 0 black, box from x + 5 = the MK2's) with our records (image repainted in the letter's colour only when it changed), cue
    points redrawn on top; registers kept; with the 8-cue table x = min(entries * 500 / length, 500), the stock flag
    builder's x, and mk_ovx8 itself at the x steps
  * hot loops: mk_colours with r4 = the loop letters (a loop without a stored colour LOOPCOL 0xfb80,
    a stored colour wins, r4 kept); the capture's LOOPS byte from the stock loop bits (byte +2 bit 1 = the cue list's, bit 3
    = the deck slots'), reset by the post-pass; the post-passes' and the overview's box colours from hc4's VAR_LOOPMASK with
    the 8-cue table (the stock byte / +8 bits ignored), else from LOOPS / the list entries' +8 bit 0 (OVL); the drawer sees +8
    unchanged; mk_lp's literals = hc4's VAR_LOOPMASK / VAR_HAVEEXT. Mutation-run cases in docs/markers_FINDINGS.md
  * MARKERS_MK2GREEN / MARKERS_LOWROW (syms MK2GREEN / LOWROW): COL565 + the overview's upper / lower
    tables against the MK2's defaults (fixed here: 0x07e0 / 0x0700 / 0x07e0, lower loop 0xfc60), a stored colour by the valid
    bit (a stored (26,255,0) = 0x1fe0 stays stored, a word without the bit is none), COLPEND first; the main detail's lower
    box and bottom-strip clearing and the overview's lower blit only for VAR_MASK & VAR_LOADED with the 8-cue table (every
    letter on the stock flags); the lower blits from BOXREC2 / LOWPIX (records, sentinel, table sets, the painter's P2 +
    ocbi + synco), painted over garbage RAM on the first frame, no repaint on the next, a colour change repaints that
    letter's two images only

  * MARKERS_ZORDER (syms ZORDER): the capture takes the stock / MK2 window (extended to the last entry
    near the track end, none when it ends there), notes each letter's entry offset (LOFF) and its element's cue point bits
    (CUEB) and every memory cue / cue point the stock routine draws (items, columns 4..491, at most ZITEMS); the post-pass
    against a model of the MK2 order (key column << 23 | loop 2 << 22 | offset << 4 | sub; boxes only at columns 5..491; main:
    no box on a row whose cue point bit is set at its element; region = box spans + ERASE spans cleared, then replayed in key
    order, items only inside the region, KEY transparent; an ACCESSOR stub that clobbers r1..r7); and end to end: stock 700
    strips (a Python model of FUN_08dc4136 / FUN_08dc2e56) + our capture over every column + our post-pass, composited, equal to
    a painter in the XDJ-1000MK2's order (FUN_095351ba / FUN_09532c62) over random frames

usage: verify_markers.py <app> <stock app> [<MK2 app>]     (reads <app>.syms.json; the MK2 app defaults to the extracted one)
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL

B = 0x08000000
APP, STOCK = sys.argv[1], sys.argv[2]
IMG = open(APP, 'rb').read()
# the HOT CUE COLOR stage's get_colours (stage 1, when in front: ST+0x38) comes in two forms. With
# its reader of the deck's ANLZ cue block (the Tweaks build, Combined no8hc), or without it (build_hotcue.py
# TW_COLOURS_FROM_LIST=1, the builds with the 8 hot cues stage: its col_link puts every track's colours, from the cue list,
# in COLCACHE). The form is read from the image (the instruction at get_colours + 0x10 loads the deck key or COLCACHE). In
# the list form set_cues puts the colours in COLCACHE too, as col_link does; the reader's own case (the block holding the
# .DAT's list later) is skipped.
_gc = struct.unpack_from('<I', IMG, 0x080f6038 - 0x08000000)[0]
_cc = struct.unpack_from('<I', IMG, 0x080f603c - 0x08000000)[0]
COLOUR_STAGE = 0x080f6000 <= _gc < 0x080fa000
_op = struct.unpack_from('<H', IMG, _gc + 0x10 - 0x08000000)[0] if COLOUR_STAGE else 0
_lit = (struct.unpack_from('<I', IMG, ((_gc + 0x10) & ~3) + 4 + (_op & 0xff) * 4 - 0x08000000)[0]
        if COLOUR_STAGE and _op >> 12 == 0xd else None)
GC_FROM_LIST = COLOUR_STAGE and _lit == _cc
GC_READER = COLOUR_STAGE and _lit is not None and _lit & 0x1fffffff == 0x0a8be60c
SIMG = open(STOCK, 'rb').read()
# the MK2 app, for its overview drawer's offsets: argv[3], else the extracted firmware beside the project
MK2_APP = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, '..', '..', '..', '..', 'firmware/extracted',
                                                              'XDJ1KMK2_fw_extracted', 'MAIN_app_0xA8000000.bin')
MI = open(MK2_APP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
L = SY['labels']
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
DETAIL, DETAIL_CONT, PCOL, PCOL_CONT = 0x08dc4136, 0x08dc4140, 0x08dc2e56, 0x08dc2e60
DPOST, DPOST_RES, PPOST, PPOST_RES = 0x08dc3f4a, 0x08dc3f56, 0x08dc2cd4, 0x08dc2ce0
OV, OV_RES, HELPER, HELPER_RES = 0x08dbab58, 0x08dbab64, 0x08db5c84, 0x08db5c9a
CNT_VAR, FLAGS_OFF, OV_LIST, OV_BMP = 0x0ba3c050, 0x2ee10, 0x0ba6ca8c, 0x0e735638
STRIP_T, STRIP_B, P_STRIP, P_CANVAS = 0x0c0ca2cc, 0x0c0cb67c, 0x0c0a5c0c, 0x0c09408c
PITCH, INK, KEY, DEFCOL, BOT, DX = 0x3f0, SY['INK'], 0xf81f, SY['DEFCOL'], SY['BOT_ROW'], SY['BOX_DX']
GLY = SY['GLYPHS']
SEEN, ERASE = SY['COLS_SEEN'], SY['COLS_ERASE']
# the cue walk (syms WALK: MARKERS_ZORDER and MARKERS_MK2CUES): the rasterizers' per-column calls skipped, mk_walk in the post-pass
# collects the frame's letters / items once; no ERASE, no strip pixel; the post-passes resume after the strip overlays
WALK = SY.get('WALK', False)
DCALL, PCALL, DPOST_SKIP, PPOST_SKIP, GATE = 0x08dc3ee8, 0x08dc2cac, 0x08dc3f9e, 0x08dc2d0a, 0x0e734e00
QW_LIT_D, QW_LIT_P = 0x08dc3a60, 0x08dc27e8
if WALK:
    assert ERASE is None and SY['COLS_SIZE'] == 20 and SY.get('ZMAP') is None
    DPOST_RES, PPOST_RES = DPOST_SKIP, PPOST_SKIP
# hot LOOPS: the MK2 draws a loop with the same box and letter; without a stored colour it is orange (0xfb80)
# instead of green. Loop letters = hc4's VAR_LOOPMASK with the 8-cue table (HAVE != 0), else the stock flags' loop bits
# (detail: byte +2 bit 1 = the cue list's, bit 3 = the deck slots', in COLS + COLS_LOOPS; overview: the list entry's +8 bit 0)
LOOPS, OVL, LOOPM = SY['COLS_LOOPS'], SY['OVL'], SY['LOOPM']
LOOPCOL = 0xfb80        # the MK2's own value (its detail literals 0x0953552c / 0x095357b8 / 0x095330b0, overview type 3 =
                        # (255,113,0)), fixed here and not taken from the syms, so a wrong constant in the stage is caught
# MARKERS_MK2GREEN / MARKERS_LOWROW (syms MK2GREEN / LOWROW; absent = 0).
# The stock XDJ-1000MK2's values, fixed here (not taken from the syms, so a wrong constant in the
# stage is caught): a cue without a stored colour - main detail (both rows) + PERFORM 0x07e0 (literal 0x0953552c), overview upper
# 0x0700 (FUN_09527926 colour type 5, (0,227,0)), overview lower = its deck slot's colour 0x07e0 (code 0x15 (0,255,0)); a loop
# without one: 0xfb80 everywhere but the overview's lower row, 0xfc60 (slot code 0x24 (255,140,0)). The lower rows (overview, main
# detail) only for the pads holding the loaded track's cue (hc4 VAR_MASK & VAR_LOADED; AUTO LOAD off, carried pads: none).
GREEN, LOWROW = SY.get('MK2GREEN', 0), SY.get('LOWROW', 0)
SPLIT = bool(GREEN or LOWROW)
MK2_DEF_D, MK2_DEF_U, MK2_DEF_L, MK2_LOOP_L = 0x07e0, 0x0700, 0x07e0, 0xfc60
DEFS = {'d': (MK2_DEF_D if GREEN else DEFCOL, LOOPCOL), 'u': (MK2_DEF_U if GREEN else DEFCOL, LOOPCOL),
        'l': (MK2_DEF_L if GREEN else DEFCOL, MK2_LOOP_L if LOWROW else LOOPCOL)}
SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}
total = fails = 0
ZO = SY.get('ZORDER', 0)                # the MK2's drawing order
if ZO:
    ZB, ZITEMS = SY['ZB'], SY['ZITEMS']
    ZBLK = {SY['DCOLS']: SY['DZ'], SY['PCOLS']: SY['PZ']}
    ACC = 0x08b29708
    MEMTAB = {'main': SY['MEMTAB_D'], 'PERFORM': SY['MEMTAB_P']}
    assert (SY['MEMTAB_D'], SY['MEMTAB_P'], SY['CUE_UP'], SY['CUE_LO']) == (0x0e736128, 0x0e736100, 0x1e8, 0x1d4)
# MARKERS_MK2CUES (syms MK2CUES): the memory cues / cue point in the XDJ-1000MK2's look. The
# reference here does not come from the stage: the detail images are read from the MK2 app's own image directory by the ids its
# per-column routines draw (FUN_095351ba / FUN_09532c62: memory cue = *(0x13bcad48 / 0x13bcac48 + 4 * index), read as
# 3bf 3bd 3bf 3bc 3c3 3bb 3c0 3ba 3be; cue point above 0x3c1, below 0x3ac), the two overview cue point shapes are
# the MK2's pixels (W = white, o = orange 0xfb80). Rows: detail above canvas 0..5, below 135..140 (the MK2's lower strip
# rows 3..8 = 170 + 135..140 on its screen); overview memory cue (x + 4, 4), bit 1 (x + 2, 2), bit 2 (x + 2, 51).
MC = SY.get('MK2CUES', 0)
MK2_MEMIDS = [0x3bf, 0x3bd, 0x3bf, 0x3bc, 0x3c3, 0x3bb, 0x3c0, 0x3ba, 0x3be]
_OCU_TXT = ["WWWWWWWWWWWWWWW", ".WWWWWWWWWWWWW", "..WWWWWWWWWWW", "...WWWWWWWWW", "....WWWWWWW", ".....WWWWW", "......WWW",
            ".......W"]
_OCL_TXT = [".......W", "......WoW", ".....WoooW", "....WoooooW", "...WoooooooW", "..WoooooooooW", ".WoooooooooooW",
            "WWWWWWWWWWWWWWW"]


def _txt_img(rows):
    return [[{'W': 0xffff, 'o': 0xfb80}.get(r[x], KEY) if x < len(r) else KEY for x in range(16)] for r in rows]


def mk2_image(iid):
    """the MK2 app's image iid: 16 x h RGB565 rows (its directory 0x08120000, 44-byte records)"""
    r = 0x08120000 + iid * 44
    w, h = struct.unpack_from('<HH', MI, r + 4 - B)
    off = 0x08120000 + struct.unpack_from('<I', MI, r + 32 - B)[0]
    assert w == 16 and MI[r + 24 - B] == 2
    return [[struct.unpack_from('<H', MI, off + (y * w + x) * 2 - B)[0] for x in range(16)] for y in range(h)]


MK2REF = {}
if MC:
    MK2REF = {('mem', i): mk2_image(MK2_MEMIDS[i]) for i in range(9)}
    MK2REF['dcu'], MK2REF['dcl'] = mk2_image(0x3c1), mk2_image(0x3ac)
    MK2REF['ocu'], MK2REF['ocl'] = _txt_img(_OCU_TXT), _txt_img(_OCL_TXT)
    assert all(len(MK2REF[('mem', i)]) == 6 for i in range(9)) and len(MK2REF['dcu']) == len(MK2REF['dcl']) == 6


def mc_item(typ, arg):
    """ the MK2 image of an item: memory cue (its colour index), cue point above, below"""
    return MK2REF[('mem', arg)] if typ == 0 else MK2REF['dcu'] if typ == 1 else MK2REF['dcl']


def win(e, n, count):
    """the window of a column: [e - n / 2, + n); ZORDER: the stock routine's / the MK2's (FUN_08dc4136, FUN_095351ba):
    rem = count - e - n / 2 (unsigned), none at 0, extended by rem + 1 when rem <= n"""
    lo = e - (n >> 1)
    hi = lo + n
    if ZO:
        rem = (count - e - (n >> 1)) & 0xffffffff
        if rem == 0:
            hi = lo
        elif rem <= n:
            hi = lo + n + rem + 1
    return lo, hi


def check(c, m):
    global total, fails
    total += 1
    if not c:
        fails += 1
        print("  FAIL:", m)


def cpu():
    c = CPU(bytearray(IMG))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    # the 8 hot cues stage's VAR_HAVEEXT is 1 in the image from boot (not 0 until the first deck list): the
    # stock-flag cases (capture, post-passes, overview, the repaint checks) poke it 0, the state they were written
    # for (the 0-branches are kept); every 8-cue-table case pokes 1 itself, and 'HAVE from the image' below runs
    # the image's own value
    if SY['HC8'] and SY.get('HAVE'):
        c.poke32(SY['HAVE'], 0)
    return c


def rd16(c, a): return c.read(a, 2)


CTXPTR, CTX, ARR, TAILS = 0x09826be4, 0x0cb19ec0, 0x0cb1a000, 0x0cb20000


def set_cues(c, cols, tag=0x324f4350):
    """The loaded track's hot cue list (ctx + 0x1388 count, + 0x138c entries of 0x38 bytes: +14 number, +48 tail size, +52 tail
    pointer -> index, R, G, B), in a shuffled order, with HOT CUE COLOR off: cols[k] = 0x80RRGGBB (a rekordbox colour) or 0
    (a cue made on the player: no colour block; every other one of those gets a block with RGB 0,0,0), plus a memory-cue-like
    entry (number 12) that must be ignored."""
    ents = []
    for k, w in enumerate(cols):
        if w:
            ents.append((k + 1, 4, ((w >> 16) & 255, (w >> 8) & 255, w & 255)))
        else:
            ents.append((k + 1, 4 if k % 2 else 0, (0, 0, 0)))
    ents.append((12, 4, (1, 2, 3)))
    random.Random(len(ents) + sum(cols) % 97).shuffle(ents)
    c.poke32(CTXPTR, CTX); c.poke32(CTX + 0x1388, len(ents)); c.poke32(CTX + 0x138c, ARR)
    c.poke32(CTX + 0x136c, tag)             # the deck's cue block holds the .EXT's PCO2 list (a PCOB has no colours)
    if GC_FROM_LIST and tag == 0x324f4350:  # the list form: the track's colours in COLCACHE (key = the deck's track record)
        for k in range(8):
            c.poke32(_cc + 4 * k, cols[k])
        c.poke32(_cc + 32, c.peek32(0x0b6c41e4)); c.poke32(_cc + 36, c.peek32(0x0b6c41e8)); c.poke32(_cc + 40, 1)
    for i, (num, tail, rgb) in enumerate(ents):
        e = ARR + 0x38 * i
        c.wb(e + 14, num); c.wb(e + 15, 0)
        c.poke32(e + 48, tail); c.poke32(e + 52, TAILS + 16 * i)
        for j, v in enumerate((7,) + rgb):
            c.wb(TAILS + 16 * i + j, v)
    c.poke32(0x080f6000, 0)                 # stage 1's HOT CUE COLOR word: off (must not matter)


def stored(w):
    """ does the test word give the cue a stored colour? The list form of stage 1's get_colours passes COLCACHE words
    through: with the knobs the 0x80000000 valid bit decides (cmp/pz), before them any non-zero word; the reader form and the
    stage without stage 1 read the list's colour block: RGB 0,0,0 = none"""
    if GC_FROM_LIST:
        return bool(w & 0x80000000) if SPLIT else bool(w)
    return bool(w & 0xffffff)


def to565(w, lp=0, row='d'):
    """row 'd' = main detail / PERFORM (COL565), 'u' / 'l' = the overview's upper / lower row"""
    if not stored(w):
        return DEFS[row][1] if lp else DEFS[row][0]
    r, g, b = (w >> 16) & 255, (w >> 8) & 255, w & 255
    v = (r >> 3) << 11 | (g >> 2) << 5 | b >> 3
    return v - 1 if v == KEY else v


# ------------------------------------------------------------------------------------------------ colours
print("colours (through the HOT CUE COLOR stage when it is in front)")
c = CPU(bytearray(IMG)); c.r[15] = 0x0fff0000
mkc = SY['labels']['mk_colours']
# 0x801aff00 = a stored (26,255,0): 565 0x1fe0 = DEFCOL, still a stored colour (the lossy-test case); 0x8000ff00 = a
# stored (0,255,0) = 0x07e0, which the upper overview row shows as stored, not as the MK2's 0x0700 default (Club Lonely A)
COLS8 = [0x80ff0017, 0, 0x8000c4ff, 0x80010203, 0, 0x80ff00ff, 0x801aff00, 0x8000ff00]


def tables(c):
    """ COL565 (detail / PERFORM), the overview's upper and lower colours (COLOV +0 / +16; one table before the knobs)"""
    d = [c.read(SY['COL565'] + 2 * k, 2) for k in range(8)]
    if not SPLIT:
        return d, d, d
    return d, [c.read(SY['COLOV'] + 2 * k, 2) for k in range(8)], [c.read(SY['COLOV'] + 16 + 2 * k, 2) for k in range(8)]


def want_tables(ws, lpm=0):
    return tuple([to565(w, lpm >> k & 1, row) for k, w in enumerate(ws)] for row in 'dul')


def hx(t):
    return [[hex(x) for x in r] for r in t]


c.poke32(0x0b6c41e4, 0x10300); c.poke32(0x0b6c41e8, 3)
set_cues(c, COLS8)
c.call(mkc, (0,)); t1 = tables(c)
check(t1 == want_tables(COLS8), f"COL565 / overview rows = the stored colours, the defaults without one, key colour nudged ({hx(t1)})")
check(SY['LOOPCOL'] == LOOPCOL, f"the stage's LOOPCOL {SY['LOOPCOL']:#x} = the MK2's colourless hot loop orange {LOOPCOL:#x}")
check(SY.get('DEF_D', DEFCOL) == DEFS['d'][0] and SY.get('DEF_U', DEFCOL) == DEFS['u'][0] and SY.get('DEF_L', DEFCOL) == DEFS['l'][0]
      and SY.get('LOOP_L', LOOPCOL) == DEFS['l'][1], f"the stage's defaults (MK2GREEN {GREEN}, LOWROW {LOWROW}) = the MK2's "
      f"{[hex(DEFS[r][i]) for r in 'dul' for i in (0, 1)]}")
# r4 = the loop letters; 0xffffffa5 = what mk_lp's mov.b leaves for a mask with H set (sign-extended)
for lpm in (0xff, 0x12, 0xa5, 0x80, 0xffffffa5):
    c.r[4] = lpm
    c.call(mkc, (lpm,)); tl = tables(c)
    check(tl == want_tables(COLS8, lpm) and c.r[4] == lpm,
          f"loops {lpm:#x}: a loop without a stored colour orange (detail / upper {LOOPCOL:#x}, lower {DEFS['l'][1]:#x}), a stored "
          f"colour wins, r4 kept ({hx(tl)})")
if COLOUR_STAGE:
    # mk_colours keeps the loop letters itself: a get_colours that also clobbered r4 (stage 1's does
    # not today, its contract is r0-r3 / r5-r10) must change neither the colours nor r4
    c2 = CPU(bytearray(IMG)); c2.r[15] = 0x0fff0000

    def gc_r4(cc):
        for k in range(8):
            cc.poke32(0x080f6010 + 4 * k, COLS8[k])
        for i in range(11):
            cc.r[i] = 0xdead0000 + i
    c2.stubs[_gc & 0x1fffffff] = gc_r4
    c2.call(mkc, (0xa5,)); ts = tables(c2)
    check(ts == want_tables(COLS8, 0xa5) and c2.r[4] == 0xa5,
          f"a get_colours that clobbers r4 too: the loop letters still apply, r4 kept ({hx(ts)})")
check(not COLOUR_STAGE or GC_READER != GC_FROM_LIST, f"stage 1's get_colours: {'its ANLZ reader' if GC_READER else 'the list form' if GC_FROM_LIST else 'NOT RECOGNISED'}")
check(not COLOUR_STAGE or struct.unpack_from('<H', IMG, _gc + 0x14 - 0x08000000)[0] == 0x2008,
      "get_colours + 0x14 is its own `tst r0,r0` (no later stage rewrites it: the old COLOR_GC_PATCH)")
if GC_READER:
    set_cues(c, [0] * 8, tag=0x424f4350)    # the block now holds the .DAT's PCOB list (no colours)
    c.call(mkc, (0,)); t2 = tables(c)
    check(t2 == t1, "the block holds the .DAT list later (user's hardware): the boxes keep the track's colours (stage 1 remembers them)")
    c.poke32(0x0b6c41e8, 4); c.call(mkc, (0,)); t3 = tables(c)
    check(t3 == want_tables([0] * 8), "another track with only a .DAT list: green")
if GC_FROM_LIST:
    # the list form (8 hot cues stage in front): the boxes take the track's COLCACHE (filled by hc4's col_link
    # from the cue list), not a list in the block
    c = CPU(bytearray(IMG)); c.r[15] = 0x0fff0000
    c.poke32(0x0b6c41e4, 0x10300); c.poke32(0x0b6c41e8, 3)
    set_cues(c, COLS8)                                  # COLCACHE = COLS8 (as col_link puts them)...
    set_cues(c, [0x80ff0000] * 8, tag=0x424f4350)       # ... and the block holds a list with other colours: ignored
    c.poke32(CTX + 0x136c, 0x324f4350)
    cache_at = _cc
    # + 0x0000ff00: a word without the valid bit (with the knobs: no stored colour, cmp/pz), 0x8000ff00 stored green
    MINE = [0x801aff00, 0, 0x80e6ff00, 0x0000ff00, 0x80ff0045, 0x8000ff00, 0, 0x800000ff]
    for k in range(8): c.poke32(cache_at + 4 * k, MINE[k])
    c.poke32(cache_at + 32, 0x10300); c.poke32(cache_at + 36, 3); c.poke32(cache_at + 40, 1)
    for k in range(11): c.poke32(cache_at + 44 + 4 * k, 0)
    c.call(mkc, (0,)); t4 = tables(c)
    check(t4 == want_tables(MINE), f"list form: COL565 / overview rows = the track's COLCACHE (its cue list), not the block's ({hx(t4)})")
    for lpm in (0xff, 0x5a, 0x0f):           # the loop defaults per row on the COLCACHE words, the valid bit
        c.call(mkc, (lpm,)); t4l = tables(c)
        check(t4l == want_tables(MINE, lpm), f"list form, loops {lpm:#x}: {hx(t4l)}")
    # COLPEND (a cue just recorded with HOT CUE COLOR ON: PAL[slot] = 0x80000000 | RGB) goes before COLCACHE
    for k in range(8): c.poke32(cache_at + 44 + 4 * k, 0)
    c.poke32(cache_at + 44 + 4 * 1, 0x8033ff00); c.poke32(cache_at + 44 + 32, 0x10300); c.poke32(cache_at + 44 + 36, 3)
    c.call(mkc, (0x02,)); t4p = tables(c)
    check(t4p == want_tables(MINE[:1] + [0x8033ff00] + MINE[2:], 0x02), f"list form: a COLPEND colour first ({hx(t4p)})")
    c.poke32(cache_at + 44 + 36, 9)                  # COLPEND of another track: ignored
    c.poke32(0x0b6c41e8, 4); c.call(mkc, (0,)); t5 = tables(c)
    check(t5 == want_tables([0] * 8), "list form: another track's COLCACHE is not shown: green")

# ------------------------------------------------------------------------------------------------ hooks
print("hooks")
if WALK:
    # the per-column call blocks: bra to their FPSCR mask + nop, the rest of each block stock; the routines' entries as this
    # stage found them (main: stage 1's pre-hook with its continuation literal 0x08dc4140 when stage 1 is in front), never
    # reached; stage 12's two window literals -> mk_qwd / mk_qwp, which call what they held (qw_win)
    for at, nm in ((DCALL, 'main'), (PCALL, 'PERFORM')):
        check(IMG[at - B:at - B + 4] == bytes.fromhex('06a00900') and IMG[at + 4 - B:at + 0x18 - B] == SIMG[at + 4 - B:at + 0x18 - B]
              and u16(at + 16) == 0x026a, f"{nm} per-column call block: bra to its FPSCR mask / nop, the rest stock")
    _dl = [a for a in range(0x080f6000, 0x080fa000, 4) if u32(a) == DETAIL_CONT]
    check(IMG[PCOL - B:PCOL - B + 10] == SIMG[PCOL - B:PCOL - B + 10] and
          (IMG[DETAIL - B:DETAIL - B + 10] == SIMG[DETAIL - B:DETAIL - B + 10] or
           (IMG[DETAIL - B:DETAIL - B + 6] == bytes.fromhex('01d02b400900') and len(_dl) == 1)) and
          'mk_dcol' not in L and 'mk_pcol' not in L and 'mk_erase' not in L and 'mk_clr' not in L,
          "the per-column routines' entries: PERFORM stock, main stock or stage 1's (continuation 0x08dc4140); no capture hook")
    check(u32(QW_LIT_D) == L['mk_qwd'] and u32(QW_LIT_P) == L['mk_qwp'] and u32(L['K_qw']) == SY['QW_PREV'] and
          SY['QW_LITS'] == [QW_LIT_D, QW_LIT_P] and 0x080f6000 <= SY['QW_PREV'] < SY['AREA'],
          f"stage 12's window literals -> mk_qwd / mk_qwp, which call {SY['QW_PREV']:#x}")
    check((SY['DCALL'], SY['PCALL'], SY['DPOST_RES'], SY['PPOST_RES']) == (DCALL, PCALL, DPOST_SKIP, PPOST_SKIP),
          "syms: call blocks / resume points")
elif SY['chain']['detail']:
    check(u32(SY['chain']['detail']) == L['mk_dcol'] and IMG[DETAIL - B:DETAIL - B + 6] == bytes.fromhex('01d02b400900'),
          "main column routine: stage 1's continuation literal -> mk_dcol")
else:
    check(IMG[DETAIL - B:DETAIL - B + 10] == bytes.fromhex('01d02b400900') + struct.pack('<I', L['mk_dcol']), "main column routine entry -> mk_dcol")
if not WALK:
    check(u32(PCOL + 6) == L['mk_pcol'] or SY['chain']['pcol'], "PERFORM column routine -> mk_pcol")
check(IMG[DPOST - B:DPOST - B + 10] == bytes.fromhex('01d02b400900') + struct.pack('<I', L['mk_dpost']), "main overlay set-up -> mk_dpost")
check(IMG[PPOST - B:PPOST - B + 12] == bytes.fromhex('01d02b4009000900') + struct.pack('<I', L['mk_ppost']), "PERFORM overlay set-up -> mk_ppost")
check(u32(OV + 8) == L['mk_ov'], "overview drawer -> mk_ov")
OV_STOCK = (0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6)
if SY['chain']['ov'] == L['mk_ovtramp']:      # this stage owns the drawer entry (no8hc, standalone,
    # and Combined since stage 2 is built with HC4_OVERVIEW=0): the 12-byte entry patch, the trampoline = the 6 displaced
    # pushes + a jump to the drawer's next instruction, the drawer's body stock up to stage 1's helper literal 0x08dbae94
    check(IMG[OV - B:OV - B + 12] == bytes.fromhex('01d02b4009000900') + struct.pack('<I', L['mk_ov']),
          "overview drawer entry (own): mov.l / jmp / nop / nop -> mk_ov")
    tr = L['mk_ovtramp']
    t_lit = ((tr + 12 + 4) & ~3) + (u16(tr + 12) & 0xff) * 4
    check([u16(tr + 2 * i) for i in range(6)] == list(OV_STOCK) and u16(tr + 12) & 0xff00 == 0xd100 and
          u16(tr + 14) == 0x412b and u16(tr + 16) == 0x0009 and u32(t_lit) == OV_RES,
          f"mk_ovtramp: the drawer's 6 pushes, then jmp to {OV_RES:#x}")
    check(IMG[OV_RES - B:0x08dbae94 - B] == SIMG[OV_RES - B:0x08dbae94 - B], "overview drawer body (0x08dbab64..0x08dbae94) unchanged")
if SY['HC8']:                                 # Combined: stage 2 has no overview layer, this stage hooks the stock entry
    check(SY.get('HC8_OV') is False and SY.get('HC8_OV_MARKERS') is None and SY['chain']['ov'] == L['mk_ovtramp'],
          f"8-cue table: stage 2 without its overview layer (HC8_OV {SY.get('HC8_OV')}), the drawer entry is this stage's")
for lo, hi, n in ((DPOST + 10, 0x08dc402e, 'main overlay'), (PPOST + 12, 0x08dc2d6e, 'PERFORM overlay'),
                  (DETAIL + 10, 0x08dc4400, 'main column routine body'), (PCOL + 10, 0x08dc3100, 'PERFORM column routine body'),
                  (HELPER, 0x08db5d60, 'image helper')):
    check(IMG[lo - B:hi - B] == SIMG[lo - B:hi - B], f"{n} unchanged")


# ------------------------------------------------------------------------------------------------ capture
def ref_cap(st, col, e, n, flags, count, ents=None, mask=0, table=False, mem=None):
    """st = {'cols': {letter: column}, 'seen': list-family letters of this frame, 'erase': set of columns}; flags[x] = u16
    flags | byte +2 << 16; ZORDER: + 'loff' / 'cueb' {letter: ...}, 'items' [(key, column, type, arg)], mem[x] = the
    entry's +4 word (a memory cue's colour index)"""
    lo, hi = win(e, n, count)
    mark = False
    st.setdefault('loops', 0)
    for x in range(lo, hi):
        if 0 <= x <= count:
            f = flags.get(x, 0)
            mark |= bool(f >> 16 & 15)
            if ZO and 4 <= col <= 491 and f & 7:
                base = (col << 23 | (x - lo) << 4) & 0xffffffff
                idx = (mem or {}).get(x, 0)
                idx = idx - (1 << 32) if idx & 0x80000000 else idx
                for want, it in ((f & 1 and 0 <= idx <= 8, (base, col, 0, idx & 0xff)), (f & 2, (base | 1 << 22, col, 1, 0)),
                                 (f & 4, (base | 1 << 22 | 1, col, 2, 0))):
                    if want and len(st['items']) < ZITEMS:
                        st['items'].append(it)
            if not table:
                if f >> 17 & 1:                    # the cue list's loop bit: its letters are loops
                    st['loops'] |= f >> 5 & 7
                if f >> 19 & 1:                    # the deck slots' loop bit
                    st['loops'] |= f >> 8 & 7
                for k in range(3):
                    if f & 0x20 << k:
                        st['cols'][k] = col
                        st['seen'] |= 1 << k
                        if ZO:
                            st['loff'][k], st['cueb'][k] = x - lo, f & 6
                    elif f & 0x100 << k and not st['seen'] >> k & 1:
                        st['cols'][k] = col
                        if ZO:
                            st['loff'][k], st['cueb'][k] = x - lo, f & 6
    if mark and 0 <= col < 504:
        st['erase'].add(col)
    if table:
        for k in range(8):
            if mask >> k & 1 and lo <= ents[k] < hi and (not ZO or ents[k] <= count):   # the MK2: no element past count
                st['cols'][k] = col
                if ZO:
                    st['loff'][k] = (ents[k] - lo) & 0xffff
                    st['cueb'][k] = flags.get(ents[k], 0) & 6 if 0 <= ents[k] <= count else 0
    return st


def new_st():
    return {'cols': {}, 'seen': 0, 'erase': set(), 'loops': 0, **({'loff': {}, 'cueb': {}, 'items': []} if ZO else {})}


def ref_cols(col, e, n, flags, count, ents=None, mask=0, table=False, mem=None):
    return ref_cap(new_st(), col, e, n, flags, count, ents, mask, table, mem)


def cap_state(c, cols_addr):
    cols = {k: c.read(cols_addr + 2 * k, 2) for k in range(8) if c.read(cols_addr + 2 * k, 2) != 0xffff}
    er = set() if WALK else {x for x in range(504) if c.rb(cols_addr + ERASE + x // 8) >> (x % 8) & 1}
    st = {'cols': cols, 'seen': c.rb(cols_addr + SEEN), 'erase': er, 'loops': c.rb(cols_addr + LOOPS)}
    if ZO:
        z = ZBLK[cols_addr]
        st['loff'] = {k: c.read(z + ZB['LOFF'] + 2 * k, 2) for k in cols}
        st['cueb'] = {k: c.rb(z + ZB['CUEB'] + k) for k in cols}
        st['items'] = [(c.peek32(z + ZB['ITEMS'] + 8 * i), c.read(z + ZB['ITEMS'] + 8 * i + 4, 2), c.rb(z + ZB['ITEMS'] + 8 * i + 6),
                        c.rb(z + ZB['ITEMS'] + 8 * i + 7)) for i in range(min(c.peek32(z + ZB['N']), 64))]
    return st


def run_cap(entry, cols_addr, cont, replay, col, e, n, flags, count, mask=0, ms=None, have=None, c=None, mem=None, keep=False):
    """one column; c given: the same CPU / frame state as the previous call (a run of columns)"""
    fresh = c is None
    if fresh:
        c = cpu()
        if SY['HC8']:
            c.wb(SY['MASK'], mask); c.poke32(SY['ENTOK'], 0)
            c.poke32(SY['HAVE'], int(bool(mask)) if have is None else have)   # the track's .EXT hot cue list loaded
            for k, v in enumerate(ms or [0] * 8):
                c.poke32(SY['MSTAB'] + 4 * k, v)
        for k in range(8):
            c.wb(cols_addr + 2 * k, 0xff); c.wb(cols_addr + 2 * k + 1, 0xff)
        for i in range(SEEN, ERASE + 64):
            c.wb(cols_addr + i, 0)
        if ZO:
            for i in range(ZB['SIZE']):
                c.wb(ZBLK[cols_addr] + i, 0)
    FL = 0x0c400000
    c.poke32(CNT_VAR, count); c.poke32(CNT_VAR + FLAGS_OFF, FL)
    if fresh or not keep:                  # keep=True: the table of the previous column (a frame's run)
        for x in range(-8, count + 32):
            for b in range(3):
                c.wb(FL + 8 * x + b, 0)
            if ZO:
                c.poke32(FL + 8 * x + 4, (mem or {}).get(x, 0))
        for x, f in flags.items():
            c.wb(FL + 8 * x, f & 0xff); c.wb(FL + 8 * x + 1, f >> 8 & 0xff); c.wb(FL + 8 * x + 2, f >> 16 & 0xff)
    c.r[7] = 0x77777777
    for i, v in SENT.items():
        c.r[i] = v
    seen = {}
    sp0 = c.r[15]

    def at_cont(cc):
        seen.update(r=list(cc.r), sp=cc.r[15], top=[cc.peek32(cc.r[15] + 4 * i) for i in range(5)])
        cc.r[15] = sp0                       # pretend the stock routine returned (drops its pushes)
    c.stubs[cont] = at_cont
    c.call(entry, (col, e, n), max_steps=100000)
    r = seen.get('r', [0] * 16)
    regs = r[4:7] == [col & 0xffffffff, e & 0xffffffff, n] and r[7] == 0x77777777 and all(r[i] == v for i, v in SENT.items())
    if replay:
        regs = regs and seen['sp'] == sp0 - 20 and seen['top'] == [SENT[12], SENT[11], SENT[10], SENT[9], SENT[8]]
    else:
        regs = regs and seen['sp'] == sp0
    return cap_state(c, cols_addr), regs, c


print("capture (stock flags)")
rnd = random.Random(6)
FLAGSET = (0x20, 0x40, 0x80, 0xe0, 0x28, 0x10, 0x01, 0x60, 0x100, 0x200, 0x400, 0x700, 0x240, 0x480, 0x800,
           0x10020, 0x40100, 0x50240, 0x20040, 0x80200, 0x50000, 0x100020, 0xf0000,
           0x20020, 0x80100, 0xa0120, 0x200e0, 0x80700, 0x20240, 0x80024, 0xa0000)   # loops, list / slot
for screen, entry, cols_addr, cont, replay in ((
        ('main', L['mk_dcol'], SY['DCOLS'], DETAIL_CONT, SY['chain']['detail'] is None),
        ('PERFORM', L['mk_pcol'], SY['PCOLS'], PCOL_CONT, SY['chain']['pcol'] is None)) if not WALK else ()):
    ok = True
    for t in range(300):
        count = rnd.randrange(50, 400)
        flags = {rnd.randrange(-5, count + 10): rnd.choice(FLAGSET) for _ in range(rnd.randrange(0, 6))}
        flags = {x: f for x, f in flags.items() if x >= 0}
        n = rnd.choice((1, 2, 4, 8, 16))
        e = rnd.randrange(-20, count + 20)
        col = rnd.randrange(0, 504)
        mem = {x: rnd.choice((0, 3, 8, 9, 0xffffffff, 0x80000000)) for x in flags}
        got, regs, _ = run_cap(entry, cols_addr, cont, replay, col, e, n, flags, count, mem=mem)
        want = ref_cols(col, e, n, flags, count, mem=mem)
        if got != want or not regs:
            ok = False
            print(f"  {screen} col {col} e {e} n {n} count {count} flags {flags}: got {got} want {want} regs {regs}")
            break
    check(ok, f"{screen}: 300 random windows (both families, triangles), registers / stack / continuation")
    ok = True
    for t in range(40):                                   # a frame: the columns left to right, the state kept between them
        count = rnd.randrange(300, 2000)
        n = rnd.choice((1, 2, 4))
        flags = {rnd.randrange(0, count): rnd.choice(FLAGSET) for _ in range(rnd.randrange(1, 10))}
        c, st = None, new_st()
        e0 = rnd.randrange(0, 200)
        for col in range(0, 504, 3):
            e = e0 + col * n
            got, regs, c = run_cap(entry, cols_addr, cont, replay, col, e, n, flags, count, c=c)
            ref_cap(st, col, e, n, flags, count)
            if got != st or not regs:
                ok = False
                break
        if not ok:
            print(f"  {screen} frame {flags} n {n} e0 {e0} col {col}: got {got} want {st} regs {regs}")
            break
    check(ok, f"{screen}: 40 frames of columns (the cue list's column wins over the slot's, ERASE collected)")
    # recorded on the player: the slot family alone (no cue-list bit) -> a box; list and slot in different columns -> the list's
    for flags, want_cols, want_er in (({100: 0x40100}, {0: 10}, {10}), ({100: 0x50200, 104: 0x50400}, {1: 10, 2: 11}, {10, 11}),
                                      ({100: 0x10020, 140: 0x40100}, {0: 10}, {10, 20}), ({140: 0x40100, 180: 0x10020}, {0: 30}, {20, 30})):
        c, st = None, new_st()
        for col in (10, 11, 20, 30):
            got, regs, c = run_cap(entry, cols_addr, cont, replay, col, 60 + col * 4, 4, flags, 400, c=c)
        check(got['cols'] == want_cols and got['erase'] == want_er and regs,
              f"{screen} {flags}: letters {got['cols']} want {want_cols}, erase {sorted(got['erase'])} want {sorted(want_er)}")
    # the stock loop bits as the 700's flag builder FUN_08db5e6a sets them (byte +2 |= 2 for a list
    # entry whose record has +4 & 0x20; the slots' orange 467 = bit 3): C recorded as a loop, in both families / apart / slot
    # alone; a plain A / slot 1 (bits 0 / 2) is no loop; a loop entry naming A and C marks both
    for flags, want_lp in (({100: 0x20080}, 4), ({100: 0x20080, 104: 0x80400}, 4), ({140: 0x80400}, 4), ({100: 0x10020}, 0),
                           ({100: 0x40100}, 0), ({100: 0x50120, 140: 0x80400}, 4), ({100: 0x200a0}, 5)):
        c = None
        for col in (10, 11, 20, 30):
            got, regs, c = run_cap(entry, cols_addr, cont, replay, col, 60 + col * 4, 4, flags, 400, c=c)
        check(got['loops'] == want_lp and regs,
              f"{screen} { {x: hex(f) for x, f in flags.items()} }: loop letters {got['loops']:#x} want {want_lp:#x}")


# ------------------------------------------------------------------------------------------------ the cue walk
M32 = 0xffffffff
WFR, WQW, WFL = 0x0c500000, 0x0c500100, 0x0c400000     # the rasterizer frame (@(16) n, @(20) offset), the {pr, start, end}
                                                        # block, the flag table


def s32(v):
    v &= M32
    return v - (1 << 32) if v & 0x80000000 else v


def walk_slow(start, end, off, n, count):
    """ the walk's own choice (mk_walk): per column (mk_cap) when some window takes the track-end rule, n is not 1..64 or there
    are more than 4096 columns; only for the coverage tally here, the reference does not depend on it"""
    cols = (end - start) & M32
    if cols > 4096 or not 1 <= n <= 64:
        return True
    rem = (count - off * n - (n >> 1)) & M32
    return rem <= (cols * n) & M32


def walk_ref(start, end, off, n, flags, count, mem, gate, table, ents, mask):
    """ the per-column capture (ref_cap) over every column start..end-1 of the frame, as the rasterizer called it: only with
    the gate word set and start < end (unsigned); column c's entry (c - start + offset) * n"""
    st = new_st()
    if gate and (start & M32) < (end & M32):
        for col in range(start, end):
            ref_cap(st, col, s32((col - start + off) * n), n, flags, count, ents, mask, table, mem)
    st['erase'] = set()
    return st


def walk_cpu(screen, start, end, off, n, flags, mem, count, have=0, mask=0, ms=None, entok=0, ent_old=None, gate=1,
             no_table=False):
    """ a CPU in a frame's state before mk_walk: COLS / SEEN / LOOPS / NITEM reset (as the post-pass leaves them), the flag
    table, the gate word, the rasterizer frame (WFR) and the {pr, start, end} block (WQW)"""
    c = cpu()
    cols_addr = SY['DCOLS'] if screen == 'main' else SY['PCOLS']
    z = ZBLK[cols_addr]
    if SY['HC8']:
        c.wb(SY['MASK'], mask); c.poke32(SY['ENTOK'], entok); c.poke32(SY['HAVE'], have)
        for k, v in enumerate(ms or [0] * 8):
            c.poke32(SY['MSTAB'] + 4 * k, v)
        for k, v in enumerate(ent_old or [0] * 8):
            c.poke32(SY['ENT'] + 4 * k, v & M32)
    for k in range(8):
        c.write(cols_addr + 2 * k, 2, 0xffff)
    c.wb(cols_addr + SEEN, 0); c.wb(cols_addr + LOOPS, 0)
    for i in range(ZB['SIZE']):
        c.wb(z + i, 0x3c)
    c.poke32(z + ZB['N'], 0)
    c.poke32(CNT_VAR, count & M32); c.poke32(CNT_VAR + FLAGS_OFF, 0 if no_table else WFL)
    lo_, hi_ = min([-8] + list(flags)), max([count + 32] + list(flags))
    for x in range(lo_, hi_ + 1):
        f = flags.get(x, 0)
        c.wb(WFL + 8 * x, f & 0xff); c.wb(WFL + 8 * x + 1, f >> 8 & 0xff); c.wb(WFL + 8 * x + 2, f >> 16 & 0xff)
        c.poke32(WFL + 8 * x + 4, (mem or {}).get(x, 0) & M32)
    c.poke32(GATE, gate)
    c.poke32(WFR + 16, n & M32); c.poke32(WFR + 20, off & M32)
    c.poke32(WQW + 4, start & M32); c.poke32(WQW + 8, end & M32)
    return c


def run_walk(screen, start, end, off, n, flags, mem, count, have=0, mask=0, ms=None, entok=0, ent_old=None, gate=1,
             no_table=False):
    """ mk_walk on one frame from a fresh state: its state, whether r8..r15 / MACL / MACH came back, and the bytes it wrote
    outside COLS / Z / ENT / ENTOK / its stack"""
    c = walk_cpu(screen, start, end, off, n, flags, mem, count, have, mask, ms, entok, ent_old, gate, no_table)
    cols_addr = SY['DCOLS'] if screen == 'main' else SY['PCOLS']
    z = ZBLK[cols_addr]
    for i, v in SENT.items():
        c.r[i] = v
    c.r[4], c.r[5], c.r[6], c.r[7] = cols_addr, WQW, WFR, 0x77777777
    c.macl, c.mach = 0x13572468, 0x2468ace0
    sp = c.r[15]
    c.writes = []
    c.call(L['mk_walk'], max_steps=6000000)
    regs = all(c.r[i] == v for i, v in SENT.items()) and c.r[15] == sp and (c.macl, c.mach) == (0x13572468, 0x2468ace0)
    ok_w = [(cols_addr, cols_addr + 20), (z, z + ZB['SIZE']), (SY['ENT'], SY['ENT'] + 32), (SY['ENTOK'], SY['ENTOK'] + 4),
            (sp - 0x200, sp)]
    stray = [hex(a) for a, nb, _ in c.writes if not any(lo <= a and a + nb <= hi for lo, hi in ok_w)]
    st = cap_state(c, cols_addr)
    st.pop('erase')
    return st, regs, stray, c


if WALK:
    print("cue walk (mk_walk: the frame's letters / items once, as the per-column capture over every column)")
    rw = random.Random(1212)
    ITEMSET = (1, 2, 4, 3, 6, 7, 5, 0x10001, 0x20002, 0x40004, 0x80001, 0x21, 0x102, 0x10024, 0x40104)
    for screen in ('main', 'PERFORM'):
        for table in ((False, True) if SY['HC8'] else (False,)):
            ok, nslow, nfast, steps = True, 0, 0, []
            for t in range(160):
                n = rw.choice((1, 2, 4, 8, 16, 1, 2, 4, 3, rw.choice((0, 5, 7, 64, 65))))
                start = rw.choice((0, 0, rw.randrange(0, 12)))
                ncol = rw.choice((rw.randrange(1, 60), rw.randrange(60, 200), 504 - start))
                end = start + ncol
                if t % 23 == 7:
                    start, end = end, start                 # no column (start >= end)
                count = rw.randrange(30, 3000)
                nn = max(n, 1)
                where = rw.choice(('start', 'mid', 'end', 'end', 'past'))
                e0 = {'start': -rw.randrange(0, ncol * nn + 1), 'mid': rw.randrange(0, max(1, count - ncol * nn)),
                      'end': count - ncol * nn + rw.randrange(-3 * nn, 3 * nn + 1), 'past': count + rw.randrange(-4, 40)}[where]
                off = e0 // nn
                pts = [off * nn + rw.randrange(-2 * nn, ncol * nn + 2 * nn) for _ in range(rw.randrange(0, 12))]
                pts += [count + rw.randrange(-3, 2) for _ in range(rw.randrange(0, 3))]
                flags = {x: rw.choice(FLAGSET + ITEMSET) for x in pts}
                mem = {x: rw.choice((0, 3, 8, 9, 0xffffffff, 0x80000000, 5)) for x in flags}
                mask, ms, entok, ent_old, ents = 0, None, 0, None, None
                if table:
                    mask = rw.choice((rw.randrange(1, 256), 0xff, 0))
                    base = [rw.choice((off * nn + rw.randrange(-nn, ncol * nn + nn), count + rw.randrange(-2, 3),
                                       rw.randrange(0, 4000))) for _ in range(8)]
                    ms = [-(-(max(v, 0) * 1000) // 150) + rw.choice((0, 0, 3)) for v in base]
                    entok = int(rw.random() < 0.25)
                    ent_old = [rw.choice((off * nn + rw.randrange(-nn, ncol * nn + nn), rw.randrange(-5, 3000))) for _ in range(8)]
                    ents = ent_old if entok else [v * 150 // 1000 for v in ms]
                gate = 0 if t % 29 == 3 else 1
                nt = t % 31 == 5
                if gate and (start & M32) < (end & M32):
                    if walk_slow(start, end, off, n, count):
                        nslow += 1
                    else:
                        nfast += 1
                got, regs, stray, c = run_walk(screen, start, end, off, n, flags, mem, count, int(table), mask, ms, entok, ent_old,
                                               gate, nt)
                want = walk_ref(start, end, off, n, {} if nt else flags, count, mem, gate, table, ents, mask)
                want.pop('erase')
                ent_ok = not table or not gate or (start & M32) >= (end & M32) or (
                    [s32(c.peek32(SY['ENT'] + 4 * k)) for k in range(8)] == ents and c.peek32(SY['ENTOK']) == 1)
                steps.append(c.steps)
                if got != want or not regs or stray or not ent_ok:
                    ok = False
                    print(f"  {screen} table {table} frame {t}: start {start} end {end} off {off} n {n} count {count} gate {gate} "
                          f"no table {nt} mask {mask:#x} ents {ents} flags { {x: hex(f) for x, f in flags.items()} } mem {mem}\n"
                          f"    got  {got}\n    want {want}\n    regs {regs} stray {stray[:4]} ENT {ent_ok}")
                    break
            check(ok and nslow >= 20 and nfast >= 40,
                  f"{screen} {'8-cue table' if table else 'stock flags'}: 160 random frames (track start / end / past it, n 0..65, "
                  f"no column, gate 0, no flag table) = the per-column capture over every column ({nfast} scanned, {nslow} per "
                  f"column), r8..r15 / MACL / MACH kept, writes only COLS / Z / ENT; steps {min(steps)}..{max(steps)}")
    # the edges by hand: every entry of a window at the track end (the stock window extended / empty), 30 items (ZITEMS),
    # more than 4096 columns, a letter at the item clip's columns, every cue deleted (mask 0)
    for screen in ('main', 'PERFORM'):
        cases = [('track end, n 4: extended / empty windows', 0, 100, (1000 - 99 * 4) // 4, 4, 1000,
                  {x: 0x10007 if x % 3 else 0x21 for x in range(1000 - 12, 1001)}),
                 ('track end, n 1', 0, 50, 1000 - 49, 1, 1000, {x: 0x40104 for x in range(990, 1001)}),
                 ('30 memory cues in view (the list keeps ZITEMS)', 0, 100, 10, 2, 5000, {x: 1 for x in range(30, 90, 2)}),
                 ('more than 4096 columns', 0, 4200, 0, 1, 9000, {x: 0x23 for x in range(0, 4300, 97)}),
                 ('the item clip: columns 3..6, 489..493', 0, 504, 0, 1, 5000, {x: 0x27 for x in (3, 4, 5, 6, 489, 490, 491, 492, 493)})]
        for name, start, end, off, n, count, flags in cases:
            mem = {x: x % 9 for x in flags}
            for table in ((False, True) if SY['HC8'] else (False,)):
                ms = [-(-(x * 1000) // 150) for x in sorted(flags)[:8]] + [0] * max(0, 8 - len(flags))
                ents = [v * 150 // 1000 for v in ms]
                got, regs, stray, c = run_walk(screen, start, end, off, n, flags, mem, count, int(table), 0xff if table else 0, ms)
                want = walk_ref(start, end, off, n, flags, count, mem, 1, table, ents, 0xff)
                want.pop('erase')
                check(got == want and regs and not stray, f"{screen} {name} ({'8-cue table' if table else 'stock flags'}): "
                      f"{len(got['items'])} items, letters {got['cols']} ({'' if got == want else f'want {want}'})")
        if SY['HC8']:
            ms = [-(-(x * 1000) // 150) for x in (100, 120, 140, 160, 180, 200, 220, 240)]
            got, regs, stray, c = run_walk(screen, 0, 300, 0, 1, {100: 0x50160}, {}, 5000, 1, 0, ms)
            check(got['cols'] == {} and regs and not stray and c.peek32(SY['ENTOK']) == 1,
                  f"{screen}: every cue deleted (.EXT list, mask 0): no boxes, the stock A / B / C letters ignored ({got['cols']})")


# ------------------------------------------------------------------------------------------------ post-passes
def box_ref(k, colour):
    return [[INK if GLY[k][y] >> x & 1 else colour for x in range(11)] for y in range(10)]


IMGREC = 0x0c700000                     # fake image records for the ACCESSOR stub: +4 width 12, +12 pixels


def img_px(iid, x, y):
    """the fake stock image iid's pixel (x, y): KEY at every 5th, never 0"""
    if (x * 3 + y + iid) % 5 == 0:
        return KEY
    v = (iid * 97 + y * 31 + x * 7) & 0xffff | 1
    return v ^ 2 if v == KEY else v


def acc_setup(c, screen):
    """the stock memory cue image table (index -> id 0x300 + 16 * screen + index) and the ACCESSOR stub (r0 = the record,
    r1..r7 clobbered, as a called routine may)"""
    for i in range(9):
        c.poke32(MEMTAB[screen] + 4 * i, 0x300 + (16 if screen == 'PERFORM' else 0) + i)
    calls = []

    def acc(cc):
        iid = cc.r[4] & 0xffff
        rec = IMGREC + 0x40 * (iid & 0x3ff)
        pix = IMGREC + 0x10000 + 0x100 * (iid & 0x3ff)
        cc.write(rec + 4, 2, 12); cc.poke32(rec + 12, pix)
        for y in range(5):
            for x in range(12):
                cc.write(pix + 2 * (12 * y + x), 2, img_px(iid, x, y))
        calls.append(iid)
        cc.r[0] = rec
        for i in range(1, 8):
            cc.r[i] = 0xdead0000 + i
    c.stubs[ACC] = acc
    return calls


def item_id(screen, typ, arg):
    return (0x300 + (16 if screen == 'PERFORM' else 0) + arg) if typ == 0 else (0x1e8 if typ == 1 else 0x1d4)


def zmodel(screen, caps, colour, loff, cueb, items, erase, lowp, rows, strips, canvas_init, strip_init):
    """ the MK2 order: expected canvas {(y, x): v} and strips {strip: {(y, x): v}} (missing = the initial value)"""
    main = screen == 'main'
    ev = []
    for k in range(8):
        if k not in caps or not 5 <= caps[k] <= 491:
            continue
        col = caps[k]
        key = (col << 23 | (loff.get(k, 0) & 0xffff) << 4 | (k + 1)) & 0xffffffff
        cb = cueb.get(k, 0) if main else 0
        if not cb & 2:
            ev.append((key, 'U', k, col))
        if main and lowp >> k & 1 and not cb & 4:
            ev.append((key, 'L', k, col))
    for key, col, typ, arg in items:
        if typ == 2 and not main:
            continue
        ev.append((key, typ, arg, col))
    ev.sort(key=lambda t: t[0])
    span = lambda col: [x for x in range(col + DX, col + DX + 11) if 0 <= x < 504]
    sU, sL = strips[0], strips[1] if main else None
    reg = {sU: set(), sL: set()}
    for t in ev:
        if t[1] == 'U':
            reg[sU] |= set(span(t[3]))
        elif t[1] == 'L':
            reg[sL] |= set(span(t[3]))
    for x in erase:
        reg[sU] |= set(span(x))
        if main:
            reg[sL] |= set(span(x))
    if WALK:                               # the cue walk: no strip holds a pixel, nothing clears one
        reg = {sU: set(), sL: set()}
    if MC and not WALK:                    # every item's span: its stock 9 x 5 image is cleared from the strip
        for t in ev:
            if t[1] not in ('U', 'L'):
                reg[sL if t[1] == 2 else sU] |= set(span(t[3]))
    sexp = {s: {} for s in strips}
    for s in strips:
        for x in reg[s]:
            for y in range(5):
                sexp[s][(y, x)] = 0
    exp = {}
    for t in ev:
        if t[1] in ('U', 'L'):
            k, col = t[2], t[3]
            s = sU if t[1] == 'U' else sL
            for x in span(col) if not WALK else ():
                for y in range(5):
                    sexp[s][(y, x)] = 0
            y0 = 0 if t[1] == 'U' else BOT
            for y, row in enumerate(box_ref(k, colour(k))):
                for x, v in enumerate(row):
                    if 0 <= col + DX + x < 504:
                        exp[(y0 + y, col + DX + x)] = v
        elif MC:                           # the MK2 image onto the canvas: 11 x 6 from the column - 4, KEY transparent
            typ, arg, col = t[1], t[2], t[3]
            y0 = BOT + 3 if typ == 2 else 0
            for y, row in enumerate(mc_item(typ, arg)):
                for x in range(11):
                    if row[x] != KEY:
                        exp[(y0 + y, col + DX + x)] = row[x]
        else:
            typ, arg, col = t[1], t[2], t[3]
            s = sL if typ == 2 else sU
            iid = item_id(screen, typ, arg)
            for y in range(5):
                for x in range(9):
                    dx = col + DX + x
                    p = img_px(iid, x, y)
                    if dx in reg[s] and p != KEY:
                        sexp[s][(y, dx)] = p
    return exp, sexp


def run_post(screen, caps, cols_words, erase=(), loops=0, have=0, mask=0xff, loaded=0xff, pend=None, loff=None, cueb=None,
             items=(), clobber_acc=True):
    c = cpu()
    if WALK:                               # no ERASE map; the walk itself idle (gate word 0): the preset capture is drawn
        erase = ()
        c.poke32(GATE, 0)
    if LOWROW and SY['HC8']:               # the pads holding this track's cue: hc4's VAR_MASK & VAR_LOADED
        c.wb(SY['MASK'], mask); c.poke32(SY['LOADED'], loaded)
        if pend is not None:               # (B1 fix) a load pending (VAR_REBUILT): the decision's, from the auto-load byte
            c.poke32(SY['PEND']['REBUILT'], 1); c.wb(SY['PEND']['TRKAUTO'], pend)
    lowp = ((mask if pend else 0) if pend is not None else mask & loaded) if (LOWROW and SY['HC8'] and have) else 0xff
    canvas = 0x0c200000 if screen == 'main' else P_CANVAS
    rows = 143 if screen == 'main' else 66
    for y in range(rows):
        for x in range(504):
            c.write(canvas + y * PITCH + 2 * x, 2, (y * 504 + x) & 0xffff | 1)
    strips = (STRIP_T, STRIP_B) if screen == 'main' else (P_STRIP,)
    for s in strips:
        for y in range(5):
            for x in range(504):
                c.write(s + y * PITCH + 2 * x, 2, 0x5555)
    cols_addr = SY['DCOLS'] if screen == 'main' else SY['PCOLS']
    for k in range(8):
        c.write(cols_addr + 2 * k, 2, caps.get(k, 0xffff))
    c.wb(cols_addr + SEEN, 5)
    if SY['HC8']:                          # with the 8-cue table hc4's VAR_LOOPMASK, the stock byte ignored
        c.poke32(SY['HAVE'], have); c.wb(LOOPM, loops if have else ~loops & 0xff)
    c.wb(cols_addr + LOOPS, ~loops & 0xff if (SY['HC8'] and have) else loops)
    for x in erase:
        c.wb(cols_addr + ERASE + x // 8, c.rb(cols_addr + ERASE + x // 8) | 1 << (x % 8))
    set_cues(c, cols_words)
    acc_calls = []
    if ZO:                                 # the capture's LOFF / CUEB / items for this frame
        z = ZBLK[cols_addr]
        for k in range(8):
            c.write(z + ZB['LOFF'] + 2 * k, 2, (loff or {}).get(k, 0)); c.wb(z + ZB['CUEB'] + k, (cueb or {}).get(k, 0))
        c.poke32(z + ZB['N'], len(items))
        for i, (key, col, typ, arg) in enumerate(items):
            c.poke32(z + ZB['ITEMS'] + 8 * i, key); c.write(z + ZB['ITEMS'] + 8 * i + 4, 2, col)
            c.wb(z + ZB['ITEMS'] + 8 * i + 6, typ); c.wb(z + ZB['ITEMS'] + 8 * i + 7, arg)
        acc_calls = acc_setup(c, screen)
    frame = c.r[15]
    c.poke32(frame + 12, canvas)
    c.r[11] = 0x3f0 if screen == 'main' else 0x11111111
    end = {}

    class Done(Exception):
        pass

    def at_end(cc):                       # the rasterizer's next instruction: stop here (a jmp, so no return to follow)
        end.update(r=list(cc.r))
        raise Done
    c.stubs[DPOST_RES if screen == 'main' else PPOST_RES] = at_end
    try:
        c.call(L['mk_dpost' if screen == 'main' else 'mk_ppost'], max_steps=2000000)
    except Done:
        pass
    r = end['r']
    if WALK:                               # back after the strip overlays: the rasterizer reloads every register it reads there
        rok = r[15] == frame and (r[11] == 0x3f0 if screen == 'main' else
                                  all(r[i] == SENT[i] for i in (8, 9, 10)) and r[11] == 0x11111111)
    elif screen == 'main':
        rok = r[12] == 5 and r[8] == STRIP_B and r[9] == canvas and r[10] == STRIP_T and r[13] == 0x21b70 and r[14] == 0x21b72 \
            and r[11] == 0x3f0 and r[15] == frame
    else:
        rok = r[13] == 0x3f0 and r[12] == 0xfffffffc and r[1] == 5 and r[14] == P_STRIP and r[15] == frame and \
            all(r[i] == SENT[i] for i in (8, 9, 10)) and r[11] == 0x11111111
    # expected canvas / strips
    if ZO:
        exp, sx = zmodel(screen, caps, lambda k: to565(cols_words[k], loops >> k & 1), loff or {}, cueb or {}, items, erase, lowp,
                         rows, strips, None, 0x5555)
        bad = [(y, x) for y in range(rows) for x in range(504)
               if c.read(canvas + y * PITCH + 2 * x, 2) != exp.get((y, x), (y * 504 + x) & 0xffff | 1)]
        sbad = [(s, y, x) for s in strips for y in range(5) for x in range(504)
                if c.read(s + y * PITCH + 2 * x, 2) != sx[s].get((y, x), 0x5555)]
        z = ZBLK[cols_addr]
        cleared = all(c.read(cols_addr + 2 * k, 2) == 0xffff for k in range(8)) and c.rb(cols_addr + SEEN) == 0 and \
            c.rb(cols_addr + LOOPS) == 0 and (WALK or all(c.rb(cols_addr + ERASE + i) == 0 for i in range(64))) and \
            c.peek32(z + ZB['N']) == 0
        cleared = cleared and (not MC or not acc_calls)   # no stock image looked up any more
        return rok, bad, sbad, cleared, c.peek32(SY['ENTOK'])
    exp = {}
    for k, col in caps.items():
        colour = to565(cols_words[k], loops >> k & 1)
        for y0 in (((0, BOT) if lowp >> k & 1 else (0,)) if screen == 'main' else (0,)):
            for y, row in enumerate(box_ref(k, colour)):
                for x, v in enumerate(row):
                    if 0 <= col + DX + x < 504:
                        exp[(y0 + y, col + DX + x)] = v
    bad = [(y, x) for y in range(rows) for x in range(504)
           if c.read(canvas + y * PITCH + 2 * x, 2) != exp.get((y, x), (y * 504 + x) & 0xffff | 1)]
    sexp = {s: set() for s in strips}
    for s in strips:                       # the bottom strip only under a lower box (and at the ERASE columns)
        for col in [v for k, v in caps.items() if s != STRIP_B or lowp >> k & 1] + list(erase):
            for x in range(col + DX, col + DX + 11):
                if 0 <= x < 504:
                    sexp[s].add(x)
    sbad = [(s, y, x) for s in strips for y in range(5) for x in range(504)
            if c.read(s + y * PITCH + 2 * x, 2) != (0 if x in sexp[s] else 0x5555)]
    cleared = all(c.read(cols_addr + 2 * k, 2) == 0xffff for k in range(8)) and c.rb(cols_addr + SEEN) == 0 and \
        c.rb(cols_addr + LOOPS) == 0 and \
        all(c.rb(cols_addr + ERASE + i) == 0 for i in range(64))
    return rok, bad, sbad, cleared, c.peek32(SY['ENTOK'])


print("post-passes")
for screen in ('main', 'PERFORM'):
    for caps, erase in (({}, ()), ({0: 250}, ()), ({1: 3, 2: 500}, ()), ({0: 0, 1: 503, 2: 120, 3: 121, 7: 400}, ()),
                        ({k: 20 + 60 * k for k in range(8)}, ()), ({}, (0, 7, 8, 200, 503)), ({0: 250}, (250, 251, 300)),
                        ({2: 100}, tuple(range(0, 504, 37)))):
        cw = [rnd.choice((0, 0x80ff0000, 0x8000ff00, 0x80ff00ff, 0x801234ab)) for _ in range(8)]
        for loops, have in ((0, 0), (rnd.randrange(256), 0), (rnd.randrange(256), 1) if SY['HC8'] else (0xff, 0)):
            rok, bad, sbad, cleared, entok = run_post(screen, caps, cw, erase, loops, have)
            check(rok and not bad and not sbad and cleared and entok == 0,
                  f"{screen} {caps} erase {erase} loops {loops:#x} have {have}: replay {rok}, canvas diffs {bad[:4]}, strip diffs "
                  f"{sbad[:4]}, COLS / SEEN / LOOPS / ERASE reset {cleared}")
    # the MK2 shots' case (t23/mk2-look L1_*, recloop4 r2_13recG): the loops B (magenta) and E (red)
    # keep their rekordbox colours, G recorded with REC during the E loop (no colour) is orange, a plain A without one green
    rok, bad, sbad, cleared, entok = run_post(screen, {0: 60, 1: 120, 4: 240, 6: 300}, [0, 0x80ff00a4, 0, 0, 0x80ff0000, 0, 0, 0],
                                              (), 0x52, 1 if SY['HC8'] else 0)
    check(rok and not bad and not sbad and cleared and to565(0, 1) == 0xfb80 and to565(0x80ff00a4, 1) != 0xfb80,
          f"{screen}: loops B / E keep their colours, the colourless loop G orange 0xfb80, plain A {DEFS['d'][0]:#x} ({bad[:4]})")
    if LOWROW and SY['HC8']:
        # the lower row = the deck slots of the LOADED track (MK2 B0 step 5: AUTO LOAD off, carried pads, Disco loaded:
        # detail top (180,0,255), bottom none): VAR_MASK & VAR_LOADED with the 8-cue table; the stock flags (have 0): every box
        for mask, loaded, have in ((0xff, 0x00, 1), (0xbf, 0x00, 1), (0xff, 0xff, 1), (0x5b, 0x13, 1), (0x0f, 0xf0, 1),
                                   (0x81, 0x80, 1), (0xff, 0x00, 0), (0x3c, 0x24, 1)):
            caps = {k: 20 + 60 * k for k in range(8)}
            cw = [0, 0x80b400ff, 0, 0x80ff0000, 0, 0x801aff00, 0, 0x80ffffff]
            rok, bad, sbad, cleared, entok = run_post(screen, caps, cw, (7, 300), 0x52, have, mask, loaded)
            check(rok and not bad and not sbad and cleared and entok == 0,
                  f"{screen} lower-row presence mask {mask:#x} loaded {loaded:#x} have {have}: replay {rok}, canvas diffs {bad[:4]}, "
                  f"strip diffs {sbad[:4]}")


# ------------------------------------------------------------------------------------------------ overview
# the MK2's overview drawer FUN_09527926, read from the MK2 app: a black 12 x 10 rect at marker x + 4
# (0x09527c1a mov.l @(4,r9),r2 / 0x09527c22 add #4,r2), the colour 11 x 10 at x + 5 (0x09527daa add #1), the letter image
# at x + 5 (0x09527de0 mov.l @(4,r9),r5 / 0x09527dec add #5,r5). Ours: one 16 x 10 image at x + 4 whose column 0 is that
# black, columns 1..11 the box (= x + 5 .. x + 15), 12..15 transparent.
MK2_OV_BLACK, MK2_OV_BOX = 4, 5
check(MI[0x09527c1a - B:0x09527c1c - B] == b'\x91\x52' and MI[0x09527c22 - B:0x09527c24 - B] == b'\x04\x72' and
      MI[0x09527daa - B:0x09527dac - B] == b'\x01\x7e' and MI[0x09527de0 - B:0x09527de2 - B] == b'\x91\x55' and
      MI[0x09527dec - B:0x09527dee - B] == b'\x05\x75', "the MK2's overview drawer: black rect at x + 4, box + letter at x + 5")


def ov_image(gly, colour):
    return b''.join(struct.pack('<H', 0x0000 if x == 0 else KEY if x >= 1 + 11 else
                                (INK if gly[y] >> (x - (MK2_OV_BOX - MK2_OV_BLACK)) & 1 else colour))
                    for y in range(10) for x in range(16))


if not MC:
    check(all(IMG[SY['BOXPIX'] + 320 * k - B:SY['BOXPIX'] + 320 * (k + 1) - B] == ov_image(GLY[k], DEFS['u'][0]) for k in range(8)),
          "the initial overview box images: column 0 black, the box in columns 1..11 (the MK2's x + 4 / x + 5)")
else:
    # the upper box images moved to runtime RAM (no file bytes): LASTCOL starts at KEY, so every image is painted
    # before its first blit (the run_ov cases below check the pixels drawn); the MK2 images at CUEPIX right after them
    BP, CP, CE = SY['BOXPIX'], SY['CUEPIX'], SY['CUEPIX_END']
    check(BP == SY['BOXPIX_RAM'] == 0x0952ca00 and BP % 32 == 0 and CP == BP + 8 * 320 and CP % 32 == 0 and
          CE == CP + 8 * 192 + 2 * 192 + 2 * 256 and CE <= 0x09530000 and BP >= B + len(IMG) and
          (not LOWROW or SY['LOWPIX_END'] <= BP) and
          IMG[SY['LASTCOL'] - B:SY['LASTCOL'] + 16 - B] == struct.pack('<8H', *[KEY] * 8) and
          all(struct.unpack_from('<I', IMG, SY['BOXREC'] + 44 * k + 0xc - B)[0] == BP + 320 * k for k in range(8)),
          f"MK2CUES RAM: BOXPIX {BP:#x} (8 x 320) and CUEPIX {CP:#x}..{CE:#x} 32-aligned in the gap after LOWPIX, below NEWREC "
          f"0x09530000, above the image; LASTCOL = KEY; BOXREC -> BOXPIX")
REC2 = SY.get('BOXREC2') or 0


def rec_row(rec):
    """ a drawn record -> (overview row, letter): BOXREC = the upper row's images, BOXREC2 the lower row's (LOWROW)"""
    if LOWROW and REC2 <= rec < REC2 + 8 * 44:
        return 'l', (rec - REC2) // 44
    return 'u', (rec - SY['BOXREC']) // 44


if LOWROW:
    # the lower row's own images: 8 records = the upper ones with the pixels at LOWPIX + 320 k (runtime RAM in the free
    # gap after stage 10's PMS, below route B's NEWREC; never in the image), painted colours LASTCOL2 starting at KEY (a colour
    # COLOV never holds: the first frame paints every image), the two table sets mk_pixr takes
    LP = SY['LOWPIX']
    tm = IMG[SY['BOXREC'] - B:SY['BOXREC'] + 44 - B]
    recs_ok = all(IMG[REC2 + 44 * k - B:REC2 + 44 * (k + 1) - B] == tm[:0xc] + struct.pack('<I', LP + 320 * k) + tm[0x10:0x20] +
                  struct.pack('<I', LP + 320 * k - 0x08100000) + tm[0x24:] and
                  IMG[SY['BOXREC'] + 44 * k - B:SY['BOXREC'] + 44 * k + 44 - B][:0xc] == tm[:0xc] for k in range(8))
    check(recs_ok and LP % 32 == 0 and 0x0952b010 <= LP and LP + 8 * 320 <= 0x09530000 and SY['LOWPIX_END'] == LP + 8 * 320 and
          LP >= B + len(IMG) and IMG[SY['LASTCOL2'] - B:SY['LASTCOL2'] + 16 - B] == struct.pack('<8H', *[KEY] * 8),
          f"lower row images: BOXREC2 -> LOWPIX {LP:#x} + 320 k (32-aligned, in the gap 0x0952b010..0x09530000, above the image), "
          f"LASTCOL2 = KEY (never painted)")
    check(struct.unpack_from('<8I', IMG, SY['PIXSET'] - B) == (SY['COLOV'], SY['LASTCOL'], SY['BOXPIX'], SY['BOXREC'],
                                                               SY['COLOV'] + 16, SY['LASTCOL2'], LP, REC2),
          "mk_pixr's table sets: (COLOV, LASTCOL, BOXPIX, BOXREC) / (COLOV + 16, LASTCOL2, LOWPIX, BOXREC2)")
    # the painter: P2 writes, then ocbi over the 10 lines + synco (the 2D engine reads the images by DMA, the cache is copy-back)
    _pw = [u16(a) for a in range(L['mk_pix2'], L['mk_blit'], 2)]
    check(0x0a93 in _pw and 0x00ab in _pw and any(u32(a) == 0xa0000000 for a in range(L['mk_pix2'] & ~3, L['mk_blit'], 4)),
          "mk_pixr paints through P2, then ocbi + synco (both rows' images)")
if SPLIT:
    check(IMG[SY['COLOV'] - B:SY['COLOV'] + 32 - B] == struct.pack('<16H', *([DEFS['u'][0]] * 8 + [DEFS['l'][0]] * 8)) and
          IMG[SY['COL565'] - B:SY['COL565'] + 16 - B] == struct.pack('<8H', *[DEFS['d'][0]] * 8),
          "the colour tables' initial values (COL565 detail default, COLOV upper / lower defaults)")


def run_ov(markers, cols_words, bitmap=0x0c600000, painted=None, c=None):
    """markers: list of (flags, x[, +8 byte]) for the first entries of the 101-entry list (+8 bit 0 = a hot loop).
    c given: the next frame on that CPU (its images / painted colours kept)"""
    c = c or cpu()
    for i in range(101):
        f, x, b8, ci = (tuple(markers[i]) + (0, 0))[:4] if i < len(markers) else (0, 0, 0, 0)
        c.write(OV_LIST + 16 * i, 2, f); c.poke32(OV_LIST + 16 * i + 4, x); c.wb(OV_LIST + 16 * i + 8, b8)
        c.poke32(OV_LIST + 16 * i + 12, ci)   # +0xc: a memory cue's colour index
    c.poke32(OV_BMP, bitmap)
    c.poke32(OVL, 0xffffffff)             # the previous frame's loop letters: must not leak into this one
    if painted:
        for k, v in painted.items():
            c.write(SY['LASTCOL'] + 2 * k, 2, v)
    set_cues(c, cols_words)
    seen, draws, helper = {}, [], []

    def drawer(cc):                       # the stock drawer behind the trampoline: it pops the 6 pushes and returns
        seen['flags'] = [cc.read(OV_LIST + 16 * i, 2) for i in range(101)]
        seen['b8'] = [cc.rb(OV_LIST + 16 * i + 8) for i in range(101)]
        seen['pushes'] = [cc.peek32(cc.r[15] + 4 * i) for i in range(6)]
        seen['regs'] = [cc.r[13 - i] for i in range(6)]          # what mk_ov handed the trampoline: r13..r8
        for i in range(6):                                        # the drawer's epilogue pops them back into r13..r8
            cc.r[13 - i] = seen['pushes'][i]
        cc.r[15] += 24
        for i in range(8):
            cc.r[i] = 0xbad00000 + i
    prev = SY['chain']['ov']
    if prev == L['mk_ovtramp']:
        c.stubs[OV_RES] = drawer
    else:
        c.stubs[prev & 0x1fffffff] = lambda cc: seen.update(flags=[cc.read(OV_LIST + 16 * i, 2) for i in range(101)], pushes=None)

    def body(cc):                         # the helper body after its image lookup: record the draw, then its epilogue
        rec = cc.r[0]
        draws.append((cc.r[12], cc.r[14] & 0xffffffff, cc.r[13], rec,
                      bytes(cc.rb(cc.peek32(rec + 12) + i) for i in range(320))))
        sp = cc.r[15] + 72
        cc.pr = cc.peek32(sp); cc.r[14] = cc.peek32(sp + 4); cc.r[13] = cc.peek32(sp + 8); cc.r[12] = cc.peek32(sp + 12)
        cc.r[15] = sp + 16
    c.stubs[HELPER_RES] = body
    c.stubs[HELPER] = lambda cc: helper.append((cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
    c.call(L['mk_ov'], max_steps=3000000)
    kept = all(c.r[i] == v for i, v in SENT.items())
    after = [c.read(OV_LIST + 16 * i, 2) for i in range(101)]
    return seen, draws, helper, kept, after, c


print("overview")
ov_push = []
for trial in range(25):
    markers = []
    present = {}
    ovloops = 0
    for i in range(rnd.randrange(0, 12)):
        f = rnd.choice((0x20, 0x40, 0x80, 0x120, 0x240, 0x480, 0x02, 0x04, 0x06, 0x01, 0x800, 0x22, 0x44))
        x = rnd.randrange(0, 501)
        b8 = rnd.choice((0, 0, 1, 3, 2))   # +8 bit 0 = a hot loop
        if MC:                             # memory cues with a colour index (9, -1: out of range -> 0, red), cue points
            f = rnd.choice((f, 0x01, 0x03, 0x05, 0x07, 0x21))
            markers.append((f, x, b8, rnd.choice((0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 17, 0x100, 0x80000000, 0xffffffff))))
        else:
            markers.append((f, x, b8))
        if b8 & 1:
            ovloops |= sum(1 << k for k, bits in enumerate((0x120, 0x240, 0x480)) if f & bits)
    cw = [rnd.choice((0, 0x80ff0000, 0x8018ff00, 0x80f800f8, 0x801aff00, 0x8000ff00)) for _ in range(8)]
    seen, draws, helper, kept, after, c = run_ov(markers, cw)
    for f, x, *_ in markers:
        for k, bits in enumerate((0x120, 0x240, 0x480)):
            if f & bits:
                present[k] = x                     # the last entry with the bit wins (the list is scanned in order)
    orig = [markers[i][0] if i < len(markers) else 0 for i in range(101)]
    want_draws = []
    if MC:                                 # the memory cues first, in list order: MREC[slot of the index] at (x + 4, 4)
        for m in markers:
            if m[0] & 1:
                ci = m[3] if m[3] <= 8 else 0
                want_draws.append((0x0c600000, m[1] + 4, 4, ('mem', ci)))
    for k in range(8):
        if k in present:
            want_draws.append((0x0c600000, present[k] + MK2_OV_BLACK, 0, SY['BOXREC'] + 44 * k))
            want_draws.append((0x0c600000, present[k] + MK2_OV_BLACK, 50, (REC2 if LOWROW else SY['BOXREC']) + 44 * k))
    want_helper = []
    for f, x in [(orig[i], markers[i][1] if i < len(markers) else 0) for i in range(101)]:
        if f & 2:
            if MC:                         # the MK2's white 15 x 8 at (x + 2, 2), its orange-in-white at (x + 2, 51)
                want_draws.append((0x0c600000, x + 2, 2, 'ocu'))
            else:
                want_helper.append((0x0c600000, x, 0, 489))
        if f & 4:
            if MC:
                want_draws.append((0x0c600000, x + 2, 51, 'ocl'))
            else:
                want_helper.append((0x0c600000, x + 4, 0x33, 468))
    if MC:                                 # the cue points after the boxes (the stock's last pass, list order, 2 before 4)
        cue_d = [d for d in want_draws if d[3] in ('ocu', 'ocl')]
        want_draws = [d for d in want_draws if d not in cue_d] + cue_d

    def ov_pix(d, w):
        """ a memory cue / cue point draw: one of the stage's records (MREC .. + 10) whose pixels are the MK2's image
        for that entry (its colour index; the reference from the MK2 app / emulator, not from the stage)"""
        if isinstance(w, str) or isinstance(w, tuple):
            ref = MK2REF[w]
            return SY['MREC'] <= d[3] < SY['MREC'] + 10 * 44 and d[4][:32 * len(ref)] == b''.join(struct.pack('<16H', *r) for r in ref)
        row, k = rec_row(d[3])
        return d[3] == w and d[4] == ov_image(GLY[k], to565(cw[k], ovloops >> k & 1, row))
    got_draws = [d[:3] for d in draws]
    pix_ok = len(draws) == len(want_draws) and all(ov_pix(d, w[3]) for d, w in zip(draws, want_draws))
    want_draws = [w[:3] for w in want_draws]
    check(seen['flags'] == [f & (0xf818 if MC else 0xf81f) for f in orig] and after == orig and got_draws == want_draws and pix_ok and
          helper == want_helper and kept and c.peek32(OVL) == ovloops and
          ('b8' not in seen or seen['b8'][:len(markers)] == [m[2] for m in markers]),
          f"overview {markers}: drawer saw {seen['flags'][:len(markers)]}, restored {after == orig}, draws {got_draws} want {want_draws}, "
          f"pixels {pix_ok}, cue points {helper == want_helper}, regs {kept}")
    ov_push.append(seen.get('pushes') is None or seen['pushes'] == seen['regs'])
if SY['chain']['ov'] == L['mk_ovtramp']:      # the trampoline's stack hand-over, every trial above
    check(len(ov_push) == 25 and all(ov_push), "overview: the drawer found mk_ov's r8..r13 in its 6 pushes (25 frames)")
if SY['HC8']:
    print("8-cue table (TW_HC8_SYMS)")
    # mk_ent itself: ENT = floor(3 ms / 20) = ms * 150 // 1000, the rule of the stock cue service
    # FUN_08cfb754 (ms / (20/3) in double, truncated) that fills the deck list the stock flags and beat-tick scale come from
    # At the 20-ms steps, around 20 min and up to 397 h
    # (3 ms < 2^32); ENTOK = 1, r4..r15 / MACL / MACH kept
    EDGE = [0, 6, 7, 13, 14, 19, 20, 21, 32338, 59999, 60000, 173000, 299993, 300000, 599999, 600000, 1199999, 1200000,
            1200007, 7199999, 36000000, 1431655764, 1431655765]
    _r12 = random.Random(1213)      # (its own generator: the cases below keep their random sequence)
    vals = EDGE + [_r12.randrange(0, 1200001) for _ in range(64)] + [_r12.randrange(0, 1431655766) for _ in range(64)]
    vals += [0] * (-len(vals) % 8)
    ok = True
    for t in range(0, len(vals), 8):
        msv = vals[t:t + 8]
        c = cpu()
        for k, v in enumerate(msv):
            c.poke32(SY['MSTAB'] + 4 * k, v)
            c.poke32(SY['ENT'] + 4 * k, 0x5a5a5a5a)
        c.poke32(SY['ENTOK'], 0)
        c.macl, c.mach = 0x13572468, 0x2468ace0
        regs = list(c.r[4:16])
        c.call(L['mk_ent'], (), max_steps=2000)
        got = [c.peek32(SY['ENT'] + 4 * k) for k in range(8)]
        want = [v * 150 // 1000 for v in msv]
        if (got != want or c.peek32(SY['ENTOK']) != 1 or c.r[4:16] != regs or c.macl != 0x13572468 or
                c.mach != 0x2468ace0):
            ok = False
            print(f"  mk_ent ms {msv}: got {got} want {want}, ENTOK {c.peek32(SY['ENTOK'])}, regs kept {c.r[4:16] == regs}, "
                  f"MACL {c.macl:#x} MACH {c.mach:#x}")
            break
    check(ok, f"mk_ent: ENT[k] = MSTAB[k] * 150 // 1000 (the stock cue service's floor(3 ms / 20)) for {len(vals)} ms values "
              f"(20-ms edges, past 20 min, up to 1431655765 ms), ENTOK = 1, r4..r15 / MACL / MACH kept")
    # mk_ovx8 itself: OVX = min(ENT * 500 / len, 500) = the stock flag builder FUN_08db5e6a's x
    # (0x08db617e: 500 * hf, then udiv by the length; MK2 0x095210ba the same), at
    # the x steps (first entry of each x and its neighbours), past the track end (500), with the unsigned clamp (a quotient
    # >= 2^31 with a 1-entry length) and ENT * 500 past 2^32; r11 (the mask) kept, OVX only, r8..r10 / r12..r15 / MACL kept
    _r13 = random.Random(1311)
    ok, nx = True, 0
    for length in (45000, 9000, 33333, 54000, 1080000, 27001, 1):
        msl = []
        for _ in range(48):
            xs = _r13.randrange(0, 501)
            hf = max(0, -(-(xs * length) // 500) + _r13.choice((-1, 0, 0, 1)))    # first hf with hf * 500 // len == xs, +-1
            msl.append(max(0, -(-(hf * 20) // 3) + _r13.choice((-1, 0, 0, 0, 1))))  # first ms with floor(3 ms / 20) == hf, +-1
        msl += [length * 1000 // 150, length * 1000 // 150 + 7, length * 1000 // 150 + 400000, 1431655765,
                _r13.randrange(0, 1431655766), 57266000, 57266667, 0]
        msl += [0] * (-len(msl) % 8)
        for t in range(0, len(msl), 8):
            msv = msl[t:t + 8]
            c = cpu()
            for k, v in enumerate(msv):
                c.poke32(SY['MSTAB'] + 4 * k, v)
                c.poke32(SY['OVX'] + 4 * k, 0x5a5a5a5a)
            c.poke32(0x0ba6d0dc, length)
            c.r[11] = 0xa5
            c.macl = 0x13572468
            regs = [c.r[i] for i in (8, 9, 10, 12, 13, 14, 15)]
            c.call(L['mk_ovx8'], (), max_steps=200000)
            got = [c.peek32(SY['OVX'] + 4 * k) for k in range(8)]
            want = [min((v * 150 // 1000 * 500 & 0xffffffff) // length, 500) for v in msv]
            nx += 8
            if (got != want or c.r[11] != 0xa5 or [c.r[i] for i in (8, 9, 10, 12, 13, 14, 15)] != regs or
                    c.macl != 0x13572468):
                ok = False
                print(f"  mk_ovx8 length {length} ms {msv}: got {got} want {want}, r11 {c.r[11]:#x}, MACL {c.macl:#x}")
                break
        if not ok:
            break
    check(ok, f"mk_ovx8: OVX[k] = min(ENT * 500 // length, 500) (the stock flag builder's x) for {nx} cases (x steps, past the "
              f"end, unsigned clamp), r11 / r8..r10 / r12..r15 / MACL kept")
    if not WALK:
        ok = True
        for t in range(200):
            mask = rnd.randrange(1, 256)
            ms = [rnd.randrange(0, 900000) for _ in range(8)]
            ents = [v * 150 // 1000 for v in ms]
            k0 = rnd.randrange(8)
            n = rnd.choice((1, 2, 4, 8, 16))
            e = ents[k0] + rnd.randrange(-n, n + 1)
            col = rnd.randrange(0, 504)
            fl = {rnd.randrange(0, 101): rnd.choice(FLAGSET) for _ in range(3)}
            got, regs, _ = run_cap(L['mk_dcol'], SY['DCOLS'], DETAIL_CONT, SY['chain']['detail'] is None, col, e, n, fl, 100, mask, ms)
            want = ref_cols(col, e, n, fl, 100, ents, mask, table=True)
            if got != want or not regs:
                ok = False
                print(f"  mask {mask:#x} ms {ms} e {e} n {n}: got {got} want {want} regs {regs}")
                break
        check(ok, "capture from the 8-cue table: 200 random cases (stock letters ignored, their triangles in ERASE), registers kept")
        got, regs, _ = run_cap(L['mk_dcol'], SY['DCOLS'], DETAIL_CONT, SY['chain']['detail'] is None, 40, 10, 16, {10: 0x50160}, 100, 0,
                               [(10 * 1000 + 149) // 150] * 8, have=1)
        check(got['cols'] == {} and got['erase'] == {40} and regs,
              f"every cue deleted (.EXT list, mask 0): no boxes, the stock A / B / C letters ignored, their triangle erased ({got})")
    import types
    for trial in range(20):
        mask = rnd.randrange(1, 256)
        ms = [rnd.randrange(0, 600000) for _ in range(8)]
        length = rnd.choice((0, 9000, 45000, 90000))
        c0 = cpu()
        orig_cpu = cpu
        lm = rnd.randrange(256)
        ld = rnd.choice((mask, 0, rnd.randrange(256), 0xff))      # VAR_LOADED: AUTO LOAD on / carried pads / mixed
        def cpu8(ms=ms, mask=mask, length=length, lm=lm, ld=ld):
            c = orig_cpu()
            c.wb(SY['MASK'], mask); c.poke32(SY['HAVE'], 1); c.wb(LOOPM, lm)
            if LOWROW:
                c.poke32(SY['LOADED'], ld)
            for k, v in enumerate(ms):
                c.poke32(SY['MSTAB'] + 4 * k, v)
            c.poke32(0x0ba6d0dc, length)
            return c
        cpu = cpu8
        seen, draws, helper, kept, after, c = run_ov([(0x20, 77, 1)], [0] * 8)    # a stock A loop (+8 bit 0): ignored here
        cpu = orig_cpu
        want = []
        if length:
            for k in range(8):
                if mask >> k & 1:
                    x = min((ms[k] * 150 // 1000) * 500 // length, 500)     # the stock builder's hf * 500 / len
                    want += [(0x0c600000, x + MK2_OV_BLACK, 0, SY['BOXREC'] + 44 * k)]
                    if not LOWROW or ld >> k & 1:       # the lower row: only the pads holding this track's cue
                        want += [(0x0c600000, x + MK2_OV_BLACK, 50, (REC2 if LOWROW else SY['BOXREC']) + 44 * k)]
        pix8 = all(d[4] == ov_image(GLY[k], to565(0, lm >> k & 1, row)) for d in draws for row, k in [rec_row(d[3])])
        check([d[:4] for d in draws] == want and kept and pix8,
              f"overview from the 8-cue table: mask {mask:#x} loaded {ld:#x} loops {lm:#x} length {length}: {[d[:4] for d in draws][:4]} want "
              f"{want[:4]}, loop colours {pix8}")
    orig_cpu = cpu
    def cpu0():
        c = orig_cpu()
        c.wb(SY['MASK'], 0); c.poke32(SY['HAVE'], 1); c.poke32(0x0ba6d0dc, 45000)
        return c
    cpu = cpu0
    seen, draws, helper, kept, after, c = run_ov([(0x20, 77), (0x40, 200)], [0] * 8)
    cpu = orig_cpu
    check(not draws and seen['flags'][:2] == [0, 0] and after[:2] == [0x20, 0x40] and kept,
          f"overview, every cue deleted (.EXT list, mask 0): no boxes, stock A / B hidden ({[d[:4] for d in draws]})")
    check(LOOPM == SY['MASK'] + 4 and u32(L['G_loopm']) == LOOPM and u32(L['G_have']) == SY['HAVE'],
          "mk_lp reads hc4's VAR_LOOPMASK (VAR_MASK + 4) under VAR_HAVEEXT")
    om = SY.get('HC8_OV_MARKERS')
    if om:
        check(u16(om) == 0x000b and u16(om + 2) == 0x0009, "the 8 hot cues stage's own overview markers switched off")
seen, draws, helper, kept, after, c = run_ov([(0x20, 10)], [0x80ff0000] + [0] * 7, bitmap=0)
check(not draws and not helper and kept, "no overview bitmap: nothing drawn")
if SY['HC8'] and SY.get('HAVE'):            # VAR_HAVEEXT from the image: 1
    c = cpu()
    c.poke32(SY['HAVE'], u32(SY['HAVE']))
    seen, draws, helper, kept, after, c = run_ov([(0x20, 77), (0x40, 200)], [0x80ff0000] * 8, c=c)
    check(u32(SY['HAVE']) == 1 and not draws and seen['flags'][:2] == [0, 0] and after[:2] == [0x20, 0x40] and kept,
          f"HAVE from the image ({u32(SY['HAVE'])}, want 1: the 8-cue model from boot, MASK 0 before the first deck list): no "
          f"boxes from the stock flags, stock A / B hidden ({[d[:4] for d in draws]}, drawer saw {seen['flags'][:2]})")
# repaint only on a colour change
cw = [0x80ff0000] + [0] * 7
if not MC:
    seen, draws, helper, kept, after, c = run_ov([(0x20, 10)], cw, painted={0: to565(cw[0])})
    check(draws and draws[0][4] == bytes(IMG[SY['BOXPIX'] - B:SY['BOXPIX'] - B + 320]), "same colour: the image is left as it is")
else:                                      # RAM images: frame 1 paints A over garbage, frame 2 (same colour) writes nothing
    c = cpu()
    for a in range(SY['BOXPIX'], SY['BOXPIX'] + 8 * 320):
        c.wb(a, 0x5a ^ (a & 0x3f))
    seen, draws, helper, kept, after, c = run_ov([(0x20, 10)], cw, c=c)
    ok1 = draws and draws[0][4] == ov_image(GLY[0], to565(cw[0], 0, 'u'))
    n0 = len(c.writes)
    seen, draws2, helper, kept2, after, c = run_ov([(0x20, 10)], cw, c=c)
    pw = [w for w in c.writes[n0:] if SY['BOXPIX'] <= w[0] < SY['BOXPIX'] + 8 * 320]
    check(ok1 and not pw and draws2 and draws2[0][4] == draws[0][4],
          f"same colour: the RAM image painted on the first frame over garbage ({bool(ok1)}), left as it is on the next ({len(pw)} writes)")
if LOWROW:
    # frame 1 on RAM holding garbage at LOWPIX: every drawn lower image painted right (the KEY sentinel); frame 2 with
    # the same colours: no write to either row's images (each row keeps its own painted colours: a loop is 0xfb80 above and
    # 0xfc60 below, a shared LASTCOL would repaint both every frame); then one colour change repaints that letter's images only
    cw = [0, 0x80ff0000, 0, 0x801aff00, 0x8000ff00, 0, 0x80f800f8, 0]
    mk = [(0x120, 30, 1), (0x240, 90, 0), (0x480, 150, 1)]
    c = cpu()
    for a in range(LP, LP + 8 * 320):
        c.wb(a, 0xa5 ^ (a & 0x5f))
    seen, draws, helper, kept, after, c = run_ov(mk, cw, c=c)
    lower = [d for d in draws if rec_row(d[3])[0] == 'l']
    ok1 = len(lower) == 3 and all(d[4] == ov_image(GLY[k], to565(cw[k], (5 >> k) & 1, 'l')) for d in lower for r, k in [rec_row(d[3])])
    ok1 = ok1 and all(bytes(c.rb(LP + 320 * k + i) for i in range(320)) == ov_image(GLY[k], to565(cw[k], (5 >> k) & 1, 'l'))
                      for k in range(3))
    n0 = len(c.writes)
    seen, draws2, helper, kept2, after, c = run_ov(mk, cw, c=c)
    pix_w = [w for w in c.writes[n0:] if LP <= w[0] < LP + 8 * 320 or SY['BOXPIX'] <= w[0] < SY['BOXPIX'] + 8 * 320]
    check(ok1 and kept and kept2 and not pix_w and [d[:4] for d in draws2] == [d[:4] for d in draws],
          f"lower images: painted on the first frame over garbage RAM ({ok1}), not repainted on the next ({len(pix_w)} writes)")
    n0 = len(c.writes)
    cw2 = list(cw); cw2[1] = 0x8000c4ff
    seen, draws3, helper, kept3, after, c = run_ov(mk, cw2, c=c)
    pw = {(w[0] - LP) // 320 if w[0] >= LP else 8 + (w[0] - SY['BOXPIX']) // 320 for w in c.writes[n0:]
          if LP <= w[0] < LP + 8 * 320 or SY['BOXPIX'] <= w[0] < SY['BOXPIX'] + 8 * 320}
    check(pw == {1, 9} and all(d[4] == ov_image(GLY[k], to565(cw2[k], (5 >> k) & 1, r)) for d in draws3 for r, k in [rec_row(d[3])]),
          f"a colour change repaints that letter's two images only (images written {sorted(pw)})")
if SY['HC8'] and SY.get('HAVE'):
    # the repaint frames above with the image's VAR_HAVEEXT (1 from boot, MASK 0 before the
    # first deck list) and the stock flags set: two frames over garbage RAM, no box drawn from the stock flags on either, no
    # write to an overview image (BOXPIX, LOWPIX), the list's stock flags back as they were after each frame
    mk = [(0x120, 30, 1), (0x240, 90, 0), (0x480, 150, 1)] if LOWROW else [(0x20, 10), (0x40, 200)]
    cw = [0x80ff0000, 0x8000c4ff, 0, 0x801aff00, 0x8000ff00, 0, 0x80f800f8, 0]
    imgs = [(SY['BOXPIX'], SY['BOXPIX'] + 8 * 320)] + ([(LP, LP + 8 * 320)] if LOWROW else [])
    c = cpu()
    c.poke32(SY['HAVE'], u32(SY['HAVE']))
    for lo, hi in imgs:
        for a in range(lo, hi):
            c.wb(a, 0x5a ^ (a & 0x3f))
    n0 = len(c.writes)
    seen, draws, helper, kept, after, c = run_ov(mk, cw, c=c)
    seen2, draws2, helper2, kept2, after2, c = run_ov(mk, cw, c=c)
    iw = [hex(w[0]) for w in c.writes[n0:] if any(lo <= w[0] < hi for lo, hi in imgs)]
    flags = [m[0] for m in mk]
    check(u32(SY['HAVE']) == 1 and not draws and not draws2 and not iw and kept and kept2 and
          after[:len(mk)] == flags and after2[:len(mk)] == flags and seen['flags'][:len(mk)] == [0] * len(mk),
          f"repaint frames with HAVE from the image ({u32(SY['HAVE'])}) and stock flags {[hex(f) for f in flags]}: no box on "
          f"either frame ({len(draws)}, {len(draws2)}), no image write ({iw[:4]}), stock flags hidden from the drawer "
          f"({seen['flags'][:len(mk)]}) and restored ({after[:len(mk)]}, {after2[:len(mk)]})")

if LOWROW and SY['HC8']:
    # mk_lowm on the LOAD path. hc4 decides a load's pads (VAR_LOADED) only in a PERFORM refresh
    # (ui_have, the first after the stub's VAR_REBUILT): after a boot load or any load with PERFORM closed VAR_LOADED is 0 or
    # the previous track's (MASK 0xff, LOADED 0, the lower rows empty; the MK2 shows them). While VAR_REBUILT is
    # pending mk_lowm gives the decision that refresh WILL take: no hook (VAR_COHOOK 0): the auto-load byte INFO + 0x3c set ->
    # VAR_MASK, clear -> none (hc4 ui_ldset0 / ui_dec); with the hook: its CO_PEEK (op 7, r5 = the byte, r6 = the mask) & the
    # mask. The addresses against stage 2's own symbols (the s02 syms beside this stage's output, else this stage's), the
    # behaviour on a table of states, a hook stub that clobbers r0..r7 / pr as a real call does, the stub landing between
    # mk_lowm's reads, no write anywhere. (verify_padstate / verify_carry run the real stub, ui_wrapper and hook: LIFECYCLE)
    print("lower-row presence on the load path (mk_lowm, T5-12f B1 fix)")
    PE = SY.get('PEND') or {}
    _h4 = os.path.join(os.path.dirname(os.path.abspath(APP)), 's02_hc4.bin.syms.json')
    H4 = json.load(open(_h4)) if os.path.exists(_h4) else None
    TRK = 0x0b6c4220
    if H4:
        check((PE.get('REBUILT'), PE.get('COHOOK')) == (H4['VAR_REBUILT'], H4['VAR_COHOOK']) and H4['VAR_LOADED'] == SY['LOADED']
              and H4['VAR_MASK'] == SY['MASK'] and u32(H4['ui_trkauto']) == TRK,
              f"mk_lowm's words = stage 2's VAR_REBUILT / VAR_COHOOK / VAR_LOADED / VAR_MASK, its ui_trkauto -> {TRK:#x} ({PE})")
    check(PE.get('TRKAUTO') == TRK and PE.get('CO_PEEK') == 7 and PE.get('REBUILT') and PE.get('COHOOK'),
          f"PEND syms: auto-load byte {TRK:#x}, CO_PEEK 7 ({PE})")
    _lw = L['mk_lowm']
    _lits = sorted(u32(a) for a in range(_lw, _lw + 0x100, 4) if u32(a) in (PE.get('REBUILT'), PE.get('COHOOK'), TRK))
    check(_lits == sorted((PE.get('REBUILT'), PE.get('COHOOK'), TRK)), f"mk_lowm's pool holds the three words ({[hex(v) for v in _lits]})")
    REB, HOOKW, HOOKA = PE['REBUILT'], PE['COHOOK'], 0x0c9f0000
    LSENT = {i: 0x5e000000 + 0x101 * i for i in range(2, 15)}

    def lowm(rebuilt, flag, mask, loaded, have=1, hook=None, race=None):
        """mk_lowm once: -> (r0, registers r2..r14 + stack kept, hook calls [(r4, r5, r6)], writes)"""
        c = CPU(bytearray(IMG)); c.r[15] = 0x0fff0000
        c.poke32(SY['HAVE'], have); c.wb(SY['MASK'], mask); c.poke32(SY['LOADED'], loaded); c.poke32(REB, rebuilt)
        c.wb(TRK, flag)
        calls = []
        if hook is not None:
            c.poke32(HOOKW, HOOKA)

            def h(cc):
                calls.append((cc.r[4], cc.r[5], cc.r[6]))
                for i in range(1, 8):
                    cc.r[i] = 0xdead0000 + i                # a real hook may clobber r0..r7 and its jsr sets pr
                cc.pr = 0xdeadbee0
                cc.r[0] = hook(cc) if callable(hook) else hook
            c.stubs[HOOKA] = h
        if race is not None:                  # the deck task's stub stores (mask, flag) right after mk_lowm read VAR_LOADED
            n_ld, new_mask = race                 # (its n-th read of it): a load landing between the flag test and the mask
            _rd, seen = c.read, [0]

            def rd(a, n, c=c, _rd=_rd):
                v = _rd(a, n)
                if c.phys(a) == SY['LOADED'] & 0x1fffffff:
                    seen[0] += 1
                    if seen[0] == n_ld:
                        c.wb(SY['MASK'], new_mask); c.poke32(REB, 1)
                return v
            c.read = rd
        for i, v in LSENT.items():
            c.r[i] = v
        c.writes = []
        v = c.call(_lw, max_steps=2000)
        kept = all(c.r[i] == LSENT[i] for i in range(2, 15)) and c.r[15] == 0x0fff0000
        return v, kept, calls, [w for w in c.writes if not 0x0ff00000 <= w[0] < 0x10000000]   # (its own stack frame aside)

    ok, bad = True, []
    for rebuilt in (0, 1, 0x80000000):
        for flag in (0, 1, 0x81, 0x80, 0x7f):
            for mask, loaded in ((0xff, 0x00), (0xff, 0xff), (0x5b, 0x13), (0x81, 0xff), (0x00, 0xff), (0x3c, 0xc3)):
                v, kept, calls, wr = lowm(rebuilt, flag, mask, loaded)
                want = (mask if flag else 0) if rebuilt else mask & loaded
                if v != want or not kept or calls or wr:
                    ok = False; bad.append((hex(rebuilt), hex(flag), hex(mask), hex(loaded), hex(v), hex(want), kept, wr[:2]))
    check(ok, f"no hook (full): pending (VAR_REBUILT != 0) -> the auto-load byte set: VAR_MASK, clear: 0 (whatever VAR_LOADED); "
              f"decided -> VAR_MASK & VAR_LOADED; r0 only (r1 scratch), nothing written ({bad[:3]})")
    v, kept, calls, wr = lowm(1, 1, 0xff, 0, have=0)
    check(v == 0xffffffff and kept and not wr, f"no 8-cue table (VAR_HAVEEXT 0): every letter, pending or not ({v:#x})")
    ok, bad = True, []
    for rebuilt in (0, 1):
        for flag in (0, 1, 0x81):
            for mask, ans in ((0xff, 0x00), (0xff, 0x13), (0x5b, 0xff), (0x81, 0xffffffff), (0x0f, 0xf3), (0x80, 0x80)):
                v, kept, calls, wr = lowm(rebuilt, flag, mask, 0x5a, hook=ans)
                fs = flag - 0x100 if flag & 0x80 else flag
                want = (ans & mask) if rebuilt else mask & 0x5a
                wc = [(7, fs & 0xffffffff, mask)] if rebuilt else []
                if v != want or not kept or calls != wc or wr:
                    ok = False; bad.append((rebuilt, hex(flag), hex(mask), hex(ans), hex(v), hex(want), kept, calls))
    check(ok, f"with the carry-over hook (VAR_COHOOK set): pending -> one call, r4 = CO_PEEK 7, r5 = the auto-load byte as "
              f"mov.b reads it, r6 = VAR_MASK (zero-extended), r0 = its answer & VAR_MASK (-1 from an older hook: the mask); "
              f"r2..r14 and the return kept although the hook clobbers r1..r7 / pr; decided -> no call ({bad[:3]})")
    v1, k1, c1, w1 = lowm(0, 1, 0x0f, 0x03, race=(1, 0xf0))
    v2, k2, c2, w2 = lowm(0, 1, 0x0f, 0x03, race=(1, 0xf0), hook=0x30)
    v3, k3, c3, w3 = lowm(0, 0, 0x0f, 0x03, race=(1, 0xf0))
    check((v1, v2, v3) == (0xf0, 0x30, 0) and k1 and k2 and k3 and c2 == [(7, 1, 0xf0)],
          f"the stub lands right after mk_lowm read VAR_LOADED (VAR_REBUILT was 0): taken as pending with the NEW mask - "
          f"no hook {v1:#x} (want 0xf0) / flag clear {v3:#x} (want 0), hook {v2:#x} {c2} (want 0x30, mask 0xf0)")
    # the post-pass and the overview follow it while pending: main detail lower boxes / bottom strip, overview lower blits
    for flag, mask, loaded in ((1, 0xff, 0x00), (0, 0xff, 0xff), (1, 0x5b, 0x00), (0, 0x3c, 0x3c), (1, 0xa5, 0x5a)):
        caps = {k: 20 + 60 * k for k in range(8)}
        cw = [0, 0x80b400ff, 0, 0x80ff0000, 0, 0x801aff00, 0, 0x80ffffff]
        rok, bad, sbad, cleared, entok = run_post('main', caps, cw, (7, 300), 0x52, 1, mask, loaded, pend=flag)
        check(rok and not bad and not sbad and cleared,
              f"main detail while a load is pending (auto-load {flag}, mask {mask:#x}, a stale VAR_LOADED {loaded:#x}): lower "
              f"boxes + bottom strip = the decision's ({bad[:3]} {sbad[:3]})")
    for flag, mask, loaded in ((1, 0xff, 0x00), (0, 0xff, 0xff), (1, 0x5b, 0xa4)):
        _cpu = cpu
        want_low = mask if flag else 0

        def cpu(_cpu=_cpu, flag=flag, mask=mask, loaded=loaded):
            c = _cpu(); c.poke32(REB, 1); c.wb(TRK, flag); c.wb(SY['MASK'], mask); c.poke32(SY['HAVE'], 1)
            c.poke32(SY['LOADED'], loaded); c.wb(LOOPM, 0)
            for k in range(8):
                c.poke32(SY['MSTAB'] + 4 * k, 1000 + 20000 * k)
            c.poke32(0x0ba6d0dc, 45000)
            return c
        seen, draws, helper, kept, after, c = run_ov([(0x20, 77, 0)], [0] * 8)
        cpu = _cpu
        low = sorted((d[3] - REC2) // 44 for d in draws if d[2] == 50)
        up = sorted((d[3] - SY['BOXREC']) // 44 for d in draws if d[2] == 0)
        check(kept and up == [k for k in range(8) if mask >> k & 1] and low == [k for k in range(8) if want_low >> k & 1],
              f"overview while a load is pending (auto-load {flag}, mask {mask:#x}, a stale VAR_LOADED {loaded:#x}): upper "
              f"{up}, lower {low} (want {[k for k in range(8) if want_low >> k & 1]})")


if MC:
    print("MK2 memory cue / cue point images (T5-12j, MARKERS_MK2CUES)")
    # mk_cpaint on RAM holding garbage: every image = the MK2's (detail pointers CPTR by colour index / above / below, the
    # overview records' pixels), through P2, CPAINTED set; a second call writes nothing; ocbi over CUEPIX + synco after the
    # writes (the 2D engine reads the overview images by DMA); the records = the stock template with w 16, h, pitch 32, pixels
    c = cpu()
    for a in range(SY['CUEPIX'], SY['CUEPIX_END']):
        c.wb(a, 0xc3 ^ (a & 0x7f))
    regs = list(c.r[8:16])
    raw, _w0 = [], c.write
    c.write = lambda a, n, v: (raw.append(a), _w0(a, n, v))[1]
    c.CACHE_OPS, c.cacheops = 'log', []
    c.call(L['mk_cpaint'], (), max_steps=400000)
    pw = [w for w in c.writes if SY['CUEPIX'] <= (w[0] & 0x1fffffff) < SY['CUEPIX_END']]
    praw = [a for a in raw if SY['CUEPIX'] <= (a & 0x1fffffff) < SY['CUEPIX_END']]
    nlast = max((i for i, w in enumerate(c.writes) if SY['CUEPIX'] <= w[0] < SY['CUEPIX_END']), default=-1) + 1
    lines = {o[1] for o in c.cacheops if o[0] == 'ocbi' and o[2] >= nlast}
    sync_after = any(o[0] == 'synco' and o[2] >= nlast for o in c.cacheops) and \
        max((i for i, o in enumerate(c.cacheops) if o[0] == 'synco'), default=-1) > \
        max((i for i, o in enumerate(c.cacheops) if o[0] == 'ocbi'), default=10 ** 9)
    oc_run = lines >= set(range(SY['CUEPIX'], SY['CUEPIX_END'], 32)) and sync_after
    rd_img = lambda a, h: [[c.read(a + 32 * y + 2 * x, 2) for x in range(16)] for y in range(h)]
    cptr = struct.unpack_from('<11I', IMG, SY['CPTR'] - B)
    det_ok = all(rd_img(cptr[i], 6) == MK2REF[('mem', i)] for i in range(9)) and rd_img(cptr[9], 6) == MK2REF['dcu'] and \
        rd_img(cptr[10], 6) == MK2REF['dcl']
    tm = IMG[SY['BOXREC'] - B:SY['BOXREC'] + 44 - B]
    recs = [IMG[SY['MREC'] + 44 * k - B:SY['MREC'] + 44 * (k + 1) - B] for k in range(10)]
    rec_ok = all(r[:4] == tm[:4] and struct.unpack_from('<HH', r, 4) == (16, 8 if k >= 8 else 6) and r[0x10:0x12] == b'\x20\x00' and
                 r[0x12:0x20] == tm[0x12:0x20] and struct.unpack_from('<I', r, 0x20)[0] == struct.unpack_from('<I', r, 0xc)[0] - 0x08100000
                 and r[0x24:] == tm[0x24:] and r[8:0xc] == tm[8:0xc] for k, r in enumerate(recs))
    memset = {tuple(map(tuple, rd_img(struct.unpack_from('<I', recs[k], 0xc)[0], 6))) for k in range(8)}
    ov_ok = memset == {tuple(map(tuple, MK2REF[('mem', i)])) for i in range(9)} and \
        rd_img(struct.unpack_from('<I', IMG, SY['OCUREC'] + 0xc - B)[0], 8) == MK2REF['ocu'] and \
        rd_img(struct.unpack_from('<I', IMG, SY['OCLREC'] + 0xc - B)[0], 8) == MK2REF['ocl'] and \
        SY['OCUREC'] == SY['MREC'] + 8 * 44 and SY['OCLREC'] == SY['MREC'] + 9 * 44
    p2 = bool(praw) and len(praw) == len(pw) and all(a >> 29 == 5 for a in praw)     # every pixel write through P2 (0xa...)
    n0 = len(c.writes)
    c.call(L['mk_cpaint'], (), max_steps=400000)
    again = len(c.writes) - n0
    _cw = [u16(a) for a in range(L['mk_cpaint'], L['mk_cpaint'] + 0x100, 2)]
    _ix = lambda w: _cw.index(w) if w in _cw else -1
    oc_ok = 0 <= _ix(0x0493) < _ix(0x00ab) and (0xe100 | (SY['CUEPIX_END'] - SY['CUEPIX']) // 32) in _cw and \
        any(u32(a) == SY['CUEPIX'] for a in range(L['mk_cpaint'] & ~3, L['mk_cpaint'] + 0x100, 4))
    check(det_ok and rec_ok and ov_ok and p2 and c.peek32(SY['CPAINTED']) == 1 and again == 0 and oc_ok and oc_run and
          c.r[8:16] == regs,
          f"mk_cpaint: detail images = the MK2's ({det_ok}), overview records ({rec_ok}) / pixels ({ov_ok}), P2 writes ({bool(p2)}), "
          f"CPAINTED, second call {again} writes, ocbi x {(SY['CUEPIX_END'] - SY['CUEPIX']) // 32} from CUEPIX then synco ({oc_ok}; "
          f"run: every line after the last write, synco last {oc_run}), "
          f"r8..r15 kept")
    # the drawing-order section below runs every post-pass with these images (the canvas rows 0..5 / 135..140, 11 px from the
    # column - 4, the strips cleared under every item); here the overflow of the item list: 22 items in one frame
    # (10 memory records + the deck cue point, each in two windows at the track end) - all drawn, none left to the stock
    K2 = lambda col, off, sub=0, l2=0: (col << 23 | l2 << 22 | off << 4 | sub) & 0xffffffff
    it22 = []
    for j in range(11):
        col = 60 + 37 * j
        typ = 2 if j == 10 else (1 if j == 9 else 0)
        for d in (0, 1):
            it22.append((K2(col + d, 3 - 2 * d, typ == 2, typ > 0), col + d, typ, j % 9 if typ == 0 else 0))
    it22.sort()
    check(ZITEMS >= 22 and len(it22) == 22, f"ZITEMS {ZITEMS} >= 22 (the most a frame holds)")
    for screen in ('main', 'PERFORM'):
        rok, bad, sbad, cleared, entok = run_post(screen, {0: 98, 3: 247}, [0x80ff0000] * 8, (), 0, 1 if SY['HC8'] else 0,
                                                  0xff, 0xff, None, {}, {}, it22)
        check(rok and not bad and not sbad and cleared, f"{screen}: 22 items in one frame, every one drawn in key order "
                                                        f"(canvas diffs {bad[:3]}, strip diffs {sbad[:3]})")

if ZO:
    print("drawing order (T5-12i, MARKERS_ZORDER)")
    cwz = [0x80ff0000, 0x8000ff00, 0x800000ff, 0x80ffff00, 0x80ff00ff, 0x8000ffff, 0x80808080, 0x80102030]
    hv = 1 if SY['HC8'] else 0
    for screen in ('main', 'PERFORM'):
        mainz = screen == 'main'
        K = lambda col, off, sub=0, l2=0: (col << 23 | l2 << 22 | off << 4 | sub) & 0xffffffff
        cases = [
            ("D left of C, overlapping: C (the later column) on top", {3: 100, 2: 104}, {}, {}, [], ()),
            ("one column, D's entry after C's: D on top", {3: 100, 2: 100}, {3: 5, 2: 2}, {}, [], ()),
            ("one element, C and G: G on top", {2: 100, 6: 100}, {2: 3, 6: 3}, {}, [], ()),
            ("edge: boxes only at columns 5..491", {0: 4, 1: 5, 2: 491, 3: 492, 4: 0, 5: 503}, {}, {}, [], ()),
            ("memory cue 4 columns right of a box: on top of it", {0: 100}, {}, {}, [(K(104, 1), 104, 0, 3)], ()),
            ("memory cue 4 columns left of a box: under it", {0: 100}, {}, {}, [(K(96, 1), 96, 0, 3)], ()),
            ("memory cue at the box's element: under it", {0: 100}, {0: 2}, {}, [(K(100, 2), 100, 0, 5)], ()),
            ("memory cue in the box's column, a later entry: on top", {0: 100}, {0: 2}, {}, [(K(100, 6), 100, 0, 5)], ()),
            ("cue points in the box's column (loop 2): on top", {0: 100}, {0: 7}, {},
             [(K(100, 1, 0, 1), 100, 1, 0), (K(100, 1, 1, 1), 100, 2, 0)], ()),
            ("cue points one column left: under the box", {0: 100}, {}, {}, [(K(99, 0, 0, 1), 99, 1, 0), (K(99, 0, 1, 1), 99, 2, 0)], ()),
            ("main: the cue point at the box's element hides that row's box (PERFORM: no rule)", {0: 100, 1: 200}, {0: 3, 1: 3},
             {0: 2, 1: 4}, [(K(100, 3, 0, 1), 100, 1, 0), (K(200, 3, 1, 1), 200, 2, 0)], ()),
            ("ERASE span with a memory cue in it: the memory cue redrawn, the rest cleared", {}, {}, {}, [(K(202, 0), 202, 0, 1)],
             (200,)),
            ("an item away from every box and ERASE: the stock pixels stay", {0: 300}, {}, {}, [(K(100, 0), 100, 0, 1)], (50,)),
            ("between two boxes: over the left one, under the right one", {0: 100, 1: 108}, {}, {}, [(K(104, 0), 104, 0, 4)], ()),
        ]
        for name, caps, loff, cueb, items, erase in cases:
            for lowmask in ((0xff, 0x5a) if mainz and LOWROW and SY['HC8'] else (0xff,)):
                rok, bad, sbad, cleared, entok = run_post(screen, caps, cwz, erase, 0, hv, lowmask, lowmask, None, loff, cueb, items)
                check(rok and not bad and not sbad and cleared,
                      f"{screen} {name} (lower mask {lowmask:#x}): canvas diffs {bad[:3]}, strip diffs {sbad[:3]}, reset {cleared}")
        # random frames against the model
        rz = random.Random(1228 + mainz)
        ok = True
        for t in range(120):
            caps = {k: rz.choice((rz.randrange(0, 504), 100 + rz.randrange(0, 30))) for k in range(8) if rz.random() < 0.6}
            loff = {k: rz.randrange(0, 40) for k in caps}
            cueb = {k: rz.choice((0, 0, 2, 4, 6)) for k in caps}
            items = []
            for _ in range(rz.randrange(0, ZITEMS + 1)):
                col = rz.choice((rz.randrange(4, 492), 100 + rz.randrange(0, 30)))
                typ = rz.choice((0, 1, 2))
                items.append((K(col, rz.randrange(0, 40), typ == 2, typ > 0), col, typ, rz.randrange(0, 9) if typ == 0 else 0))
            erase = tuple(sorted({rz.randrange(0, 504) for _ in range(rz.randrange(0, 4))}))
            lm = rz.randrange(256)
            rok, bad, sbad, cleared, entok = run_post(screen, caps, cwz, erase, 0, hv, lm, lm, None, loff, cueb, items)
            if not (rok and not bad and not sbad and cleared):
                ok = False
                print(f"  {screen} frame {t}: caps {caps} loff {loff} cueb {cueb} items {items} erase {erase}: {bad[:3]} {sbad[:3]}")
                break
        check(ok, f"{screen}: 120 random frames (boxes, offsets, cue bits, up to {ZITEMS} items, ERASE, lower mask) = the model")

    # end to end: the stock 700 strips + our capture over every column + our post-pass, composited (strip pixel != 0 on top of
    # the canvas), against a painter in the XDJ-1000MK2's order
    def stock_strips(screen, flags, mem, count, e0, n, strips):
        """FUN_08dc4136 / FUN_08dc2e56 drawing into the strips: per column (left to right), loop 1 per entry: memory cue, list
        triangles (byte +2 bits 0 / 1, upper), slot triangles (bits 2 / 3, lower, main); loop 2: cue points"""
        main = screen == 'main'
        st = {s: {} for s in strips}
        def put(s, col, iid):
            for y in range(5):
                for x in range(9):
                    p = img_px(iid, x, y)
                    if p != KEY:
                        st[s][(y, col + DX + x)] = p
        for col in range(504):
            if col < 4 or col > 491:
                continue
            e = e0 + col * n
            lo, hi = win(e, n, count)
            xs = [x for x in range(lo, hi) if 0 <= x <= count]
            for x in xs:
                f = flags.get(x, 0)
                idx = mem.get(x, 0)
                if f & 1 and 0 <= idx <= 8:
                    put(strips[0], col, item_id(screen, 0, idx))
                if f >> 16 & 1:
                    put(strips[0], col, 0x1e2)
                if f >> 17 & 1:
                    put(strips[0], col, 0x1e3)
                if main and f >> 18 & 1:
                    put(strips[1], col, 0x1d2)
                if main and f >> 19 & 1:
                    put(strips[1], col, 0x1d3)
            for x in xs:
                f = flags.get(x, 0)
                if f & 2:
                    put(strips[0], col, 0x1e8)
                if main and f & 4:
                    put(strips[1], col, 0x1d4)
        return st

    def mk2_paint(screen, flags, mem, count, e0, n, ents, mask, lowp, colour, rows):
        """the XDJ-1000MK2's order on one composite: per column, loop 1 per entry: memory cue (the 700's image; the MK2's main
        routine skips it under a box, which covers it), then the boxes of the letters at this element (rows 0..9, lower rows
        132..141 on the main screen; main: none on a row whose cue point bit is set here; columns 5..491), loop 2: cue points"""
        main = screen == 'main'
        cv = {}
        def put(y0, col, iid):
            if MC:                               # the MK2's own 11 x 6 images, the lower one at rows 135..140
                img = MK2REF['dcu'] if iid == 0x1e8 else MK2REF['dcl'] if iid == 0x1d4 else \
                    MK2REF[('mem', iid - 0x300 - (16 if screen == 'PERFORM' else 0))]
                y0 = BOT + 3 if iid == 0x1d4 else y0
                for y, row in enumerate(img):
                    for x in range(11):
                        if row[x] != KEY:
                            cv[(y0 + y, col + DX + x)] = row[x]
                return
            for y in range(5):
                for x in range(9):
                    p = img_px(iid, x, y)
                    if p != KEY:
                        cv[(y0 + y, col + DX + x)] = p
        def box(y0, col, k):
            for y, row in enumerate(box_ref(k, colour(k))):
                for x, v in enumerate(row):
                    if 0 <= col + DX + x < 504:
                        cv[(y0 + y, col + DX + x)] = v
        last = {}
        for col in range(504):
            e = e0 + col * n
            lo, hi = win(e, n, count)
            for k in range(8):                   # ours keeps one column per letter: the last window holding it
                if mask >> k & 1 and lo <= ents[k] < hi and ents[k] <= count:
                    last[k] = col
        for col in range(504):
            if col < 4:
                continue
            e = e0 + col * n
            lo, hi = win(e, n, count)
            for x in range(lo, hi):
                f = flags.get(x, 0) if 0 <= x <= count else 0
                if 0 <= x <= count and col <= 491 and f & 1 and 0 <= mem.get(x, 0) <= 8:
                    put(0, col, item_id(screen, 0, mem.get(x, 0)))
                if 5 <= col <= 491:
                    for k in range(8):
                        if mask >> k & 1 and ents[k] == x and last.get(k) == col:
                            if not (main and f & 2):
                                box(0, col, k)
                            if main and lowp >> k & 1 and not f & 4:
                                box(BOT, col, k)
            if col <= 491:
                for x in range(lo, hi):
                    if 0 <= x <= count:
                        f = flags.get(x, 0)
                        if f & 2:
                            put(0, col, 0x1e8)
                        if main and f & 4:
                            put(137, col, 0x1d4)
        return cv

    if SY['HC8']:
        for screen in ('main', 'PERFORM'):
            mainz = screen == 'main'
            entry_fn, cols_addr, cont, replay = ((L.get('mk_dcol'), SY['DCOLS'], DETAIL_CONT, SY['chain']['detail'] is None) if mainz
                                                 else (L.get('mk_pcol'), SY['PCOLS'], PCOL_CONT, SY['chain']['pcol'] is None))
            strips = (STRIP_T, STRIP_B) if mainz else (P_STRIP,)
            canvas = 0x0c200000 if mainz else P_CANVAS
            rows = 143 if mainz else 66
            re_ = random.Random(77 + mainz)
            ok = True
            for t in range(24):
                n = re_.choice((1, 2, 3, 4))
                count = re_.randrange(600, 3000)
                e0 = re_.randrange(-50, count - 400)
                if t % 6 == 5:
                    e0 = count - 504 * n + re_.randrange(-30, 30)        # the track end in view
                mask = re_.randrange(1, 256)
                base = e0 + re_.randrange(60, 400) * n
                ents = [max(0, base + re_.randrange(-40, 40)) for _ in range(8)]
                ms = [-(-(v * 1000) // 150) for v in ents]                 # first ms whose entry is ents[k]
                ents = [v * 150 // 1000 for v in ms]
                flags, mem = {}, {}
                for _ in range(re_.randrange(2, 7)):
                    x = re_.choice((re_.choice(ents) + re_.randrange(-3, 4), base + re_.randrange(-60, 60)))
                    if 0 <= x <= count:
                        flags[x] = flags.get(x, 0) | re_.choice((1, 2, 4, 6, 3, 0x10000, 0x20000, 0x40000, 0x80000, 0x10001))
                        mem[x] = re_.choice((0, 2, 8, 9))
                lm = re_.randrange(256)
                c, st = None, None
                if WALK:
                    # the walk inside the post-pass: the frame's offset e0 / n (column c's entry (c + offset) * n), every column
                    off = e0 // n
                    e0 = off * n
                    c = walk_cpu(screen, 0, 504, off, n, flags, mem, count, 1, mask, ms)
                    for s in strips:           # no reader: the overlays are skipped (whatever they hold stays out of the canvas)
                        for y in range(5):
                            for x in range(504):
                                c.write(s + y * PITCH + 2 * x, 2, 0x5a5a)
                    regs = True
                for col in range(504 if not WALK else 0):
                    got, regs, c = run_cap(entry_fn, cols_addr, cont, replay, col, e0 + col * n, n, flags, count, mask, ms, 1, c=c,
                                           mem=mem, keep=col > 0)
                    if not regs:
                        break
                if not regs:
                    ok = False
                    print(f"  {screen} e2e frame {t}: capture registers")
                    break
                # the stock strips, then our post-pass on the same CPU state
                ss = stock_strips(screen, flags, mem, count, e0, n, strips) if not WALK else {}
                for s in strips if not WALK else ():
                    for y in range(5):
                        for x in range(504):
                            c.write(s + y * PITCH + 2 * x, 2, ss[s].get((y, x), 0))
                for y in range(rows):
                    for x in range(504):
                        c.write(canvas + y * PITCH + 2 * x, 2, (y * 504 + x) & 0xffff | 1)
                if LOWROW:
                    c.wb(SY['MASK'], mask); c.poke32(SY['LOADED'], lm)
                c.wb(LOOPM, 0)
                set_cues(c, cwz)
                acc_setup(c, screen)
                frame = c.r[15]
                c.poke32(frame + 12, canvas)
                c.r[11] = 0x3f0 if mainz else 0x11111111

                class Done(Exception):
                    pass

                def at_end(cc):
                    raise Done
                c.stubs[DPOST_RES if mainz else PPOST_RES] = at_end
                if WALK:
                    c.poke32(frame + 16, n); c.poke32(frame + 20, off)     # the rasterizer's own frame words
                    c.poke32(SY['QWD' if mainz else 'QWP'] + 4, 0); c.poke32(SY['QWD' if mainz else 'QWP'] + 8, 504)
                try:
                    c.call(L['mk_dpost' if mainz else 'mk_ppost'], max_steps=8000000)
                except Done:
                    pass
                comp = {}
                for y in range(rows):
                    for x in range(504):
                        comp[(y, x)] = c.read(canvas + y * PITCH + 2 * x, 2)
                if WALK and any(c.read(s + y * PITCH + 2 * x, 2) != 0x5a5a for s in strips for y in range(5) for x in range(504)):
                    ok = False
                    print(f"  {screen} e2e frame {t}: a strip written")
                    break
                for s, y0 in zip(strips if not WALK else (), (0, 137)):
                    for y in range(5):
                        for x in range(504):
                            v = c.read(s + y * PITCH + 2 * x, 2)
                            if v:
                                comp[(y0 + y, x)] = v
                lowp = (mask & lm) if LOWROW else 0xff
                cv = mk2_paint(screen, flags, mem, count, e0, n, ents, mask, lowp, lambda k: to565(cwz[k], 0), rows)
                want = {(y, x): cv.get((y, x), (y * 504 + x) & 0xffff | 1) for y in range(rows) for x in range(504)}
                diff = [p for p in want if comp[p] != want[p]]
                if diff:
                    ok = False
                    print(f"  {screen} e2e frame {t} (n {n} count {count} e0 {e0} mask {mask:#x} ents {ents} flags "
                          f"{ {x: hex(f) for x, f in flags.items()} } mem {mem}): {len(diff)} px differ, first {diff[:4]}")
                    break
            check(ok, f"{screen}: end to end over 24 random frames ("
                      f"{'the post-pass with its cue walk over all 504 columns, strips untouched' if WALK else 'stock strips + capture of all 504 columns + post-pass, composited'}"
                      f") = the XDJ-1000MK2's order")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
