"""XDJ-700 v1.15 RGB detail waveform (port of the XDJ-1000MK2 1.45 RGB branch).

The 700's detail rasterizer FUN_08dc39b6 is the same function as the MK2's
FUN_095345da minus its RGB branch (same struct offsets +0x2ee18 / +0x2ee10,
same 55-row work buffer at +0x113a0).  Per screen column the 700 picks
palette[shade]; this patch detours that one lookup into a cave that, in RGB
mode, does what the MK2 RGB branch does:

    window  = entries [s, s+n)   (s = @(36,r15), n = @(16,r15) = 1 << (4-zoom))
    pick    = entry with the largest PWV5 height (first one wins)
    height  = max(1, h5*3 >> 1)                      (MK2: 0..46 rows)
    colour  = r3<<13 | g3<<8 | b3<<2  (RGB565)       (PWV5 v = b0<<8|b1:
              r3 = v>>13&7, g3 = v>>10&7, b3 = v>>7&7, h5 = v>>2&31)

    rows >= height: grey ramp rgb(k,k,k), k = 55-row  (MK2 RGB background;
              flag rows keep the stock orange 0xb300 / grey 0x3186)

In RGB mode the cave draws the whole 55-row column and rejoins after the
stock loop (0x08dc3bfe).  The mirror copy, beat grid and needle are untouched
stock code.  BLUE mode (or any missing/inconsistent PWV5) jumps back to the
stock loop with the stock palette colour, i.e. runs exactly as the stock firmware.

ONE renderer body for the detail and the PERFORM screen.  The body (mode dispatch, request
cache, pick, draw) sits in the far page at RGB_BODY = RGB_BAND3 + 0x1800 and takes a per-screen config pointer in r11
(bottom-row offset, rows, row step, EXIT, band3's RGB fallback, the screen's blue finish; see asm_stub_detail).  The
detail cave (0x080fc020) keeps only its entry, its finish and its config (then the refresh routine); build_perform.py
writes the PERFORM twins in its own cave as real code (no more text substitution of this file).  One verifier for both:
verify_rgb.py <app> [detail|perform].  The cave header's VAR_COL word (+4; a colour copy nothing read) stays zero.

PWV5 source: the stock .EXT parser (FUN_08d10dc8) mallocs a copy of every tag
it does not know and lists it at ctx+0x13b8: u32 count (<= 32), then 16-byte
entries {fileoff, tag, size, ptr}; ctx = *(0x09826be4).  The copied block is
the raw tag: 'PWV5', BE header length 0x18, ..., data at +0x18 (2 bytes/col).

The BLUE/RGB choice is the stock per-device settings byte (byte 10 of DEVSETTING.DAT); see DEVSET_COLOR below.  It is read
through TRKCOLP (the deck track's colour: this byte for own media, the source media's for a LINK
track - build_link.py's load latch), see TRKCOLP below.

Colour fallback: every colour renderer checks its tag with tagok (the far cave's helper block, TAGOK) =
the XDJ-1000MK2's own tag checks + the entry bytes it reads; findtag reads MYLIST only for the request whose track key
MYLIST names (MYOWNER, written by build_link.py), and the stock list only for an own-media request whose column count its
PWV5 has, give or take NEAR (NEAR is also used in the refresh's count check: rekordbox writes PWV5 / PWV7
one entry longer than PWV3 for ~1 % of tracks).  Order per view: 3Band -> RGB -> blue (detail / PERFORM / KEY SHIFT
view: band3 -> fs1 -> the stock loop; overview: o3 -> the RGB path -> the stock blue); RGB / BLUE as the stock MK2
(detail: the stock blue once the RGB data is unusable; overview: the mono overview when there is no usable PWV4).

usage: build_rgb.py <stock 700 app> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import linklayout as LL
from linklayout import D_OWNER, O_STATE, O_OWNER, DREQ

B = 0x08000000
STOCK_SHA = '1875381b56d065a2'

CAVE = 0x080fc000               # 0xFF padding (beat-jump uses 0x080f4400..0x080f52d8)
CAVE_END = 0x080fc300               # the detail cave alone: build_toggle.py's area starts at 0x080fc300 (not the whole
                                # padding up to 0x080fff00: the Beat Jump arrows stage keeps pieces in the 0xff runs between the caves)
# The MK2's choice of BLUE vs RGB = byte 10 of the per-device settings block (the DEVSETTING.DAT
# data: 78563412 01000000 | 01 01 03 01 ...; 1 = blue, 3 = RGB; the MK2 reads it via FUN_09445274
# from table 0x0c7a4a7a).  The 700 receives the very same block in its msg-0xb handler
# FUN_08d7aca4 and keeps it at 0x0a8be6a8 + idx*0x3fc + 0x290..0x293 (idx 0 = this player).
# So the renderers (and the Utility row) read that very table byte: 3 = RGB, anything else = BLUE.  It follows every
# DEVSETTING.DAT import by the stock mount code, and the Utility row changes it the way the MK2 does (build_toggle.py:
# live block + stock settings task -> DEVSETTING.DAT on the stick), so a later stock re-read gives the same value.
DEVSET_COLOR = 0x0a8be93a       # this player's byte 10 (0x0a8be6a8 + 0*0x3fc + 0x292)
# CAVE + 4: a reserved zero word.
# LINK track settings (the XDJ-1000MK2's per-source WAVEFORM COLOR + the CDJ-3000's playhead position): the
# colour of the track ON THE DECK, not this player's own byte.  Every per-track colour reader (the shared RGB body, the
# overview) reads the colour through TRKCOLP: a pointer, initialised here to DEVSET_COLOR
# (own media: a MY SETTINGS pick applies live), which build_link.py's load latch points at TRKCOL (the source
# media's synced value, 1 / 3 / 4) for a track loaded over LINK and back at DEVSET_COLOR for an own track.  Without the
# LINK stage it never moves.  The block lives in this cave's header (in the image, so it starts initialised):
TRKCOLP = CAVE + 8              # u32 -> the colour byte of the track on the deck (DEVSET_COLOR or TRKCOL)
TRKCOL = CAVE + 0xc             # u8  the LINK track's colour (1 BLUE / 3 RGB / 4 3Band), set by build_link.py's latch / sync
TRKPHO = CAVE + 0xd             # u8  the LINK track's PLAYHEAD POSITION (1 CENTER / 2 LEFT); 0 = own media (the Tweaks byte WS)
TRKP = CAVE + 0xe               # u8  the LINK track's source player (0 = own media / none)
TRKS = CAVE + 0xf               # u8  the LINK track's source slot (2 SD / 3 USB / 4 rekordbox)
LCHG = CAVE + 0x10              # u32 count of colour changes of the loaded track's source (the MK2 posts a redraw there)
REFRESH_PTR = CAVE + 0x1c       # u32: address of cc_refresh, the refresh routine's PWV5 entry (build_perform.py calls it too)
CODE = CAVE + 0x20
# Request-owned colour data, like the MK2 (FUN_09543a1a builds the waveform request WITH a private copy of the colour
# data and its "colour" flag; the renderer only reads those).  Here: state block CC (key = the waveform request being
# drawn, state, cached tag size) and BUF5 (private copy of the track's PWV5 tag).  The stock tag list is read ONCE per new
# request (the refresh routine); the stock code clears and rebuilds that list while the old request is still being drawn, so reading
# it on every column call showed the blue stock waveform for a moment on every load.
CC = 0x080fff00                 # +0 request+8, +4 PWV3 object, +8 its column count, +0xc state (1 = colour cached), +0x14 tag size
BUF5 = 0x09420000               # private PWV5 copy (free RAM between the image end and BSS, as the overview scratch)
TAG_MAX = LL.TAG_MAX             # a tag-list size this large is no tag: the refresh rejects it (sanity limit, PWV5 and PWV7);
                                # 0x100000, or 0x200000 in a LINK_C2 build (linklayout.py: the C2 caps / rooms
                                # 0x108000 / 0x18c000 hold 60:00; in the C1 fallback the copies stay bounded by the C1 caps)
ROOM5 = 0x094fe000 - BUF5       # the refresh copies at most this much and caches what it
                                # copied (the draws stop at the cached size: past it the stock blue).  0xde000 = up to the LINK
                                # stage's locals (SCR 0x094fe000; then MYLIST/MYGEN, the MY SETTINGS state 0x094ff800 and the Beat
                                # Jump slots 0x09500000/0x09510000), which an own-USB PWV5 over ~50 min would reach.
                                # BUF2EX lies outside this room (a PWV5 over ~18 min would overwrite the same track's
                                # 3-band tags); nothing else lies in it.
MEMCPY = 0x08e1d2e0             # stock memcpy(dst, src, n)

# ---- 3-band (3Band) detail renderer (device byte == 4): a self-contained far cave reached from the mode dispatch.
# It mirrors the RGB flow but reads PWV7 (3 bytes/col = low/mid/high) instead of PWV5, and draws each 55-row column
# with the 8-entry band-mask palette instead of one colour.  It keeps its own request cache + private PWV7 copy
# (CC7 / BUF7; filled by the PWV7 entry of the one refresh routine), so the PWV5 path (BUF5/CC, used by RGB on both detail
# and perform) is untouched.  The PERFORM screen (build_perform.py) dispatches device byte 4 to this same far cave with its
# own config.  Ported
# from the Ruby XDJ-1000MK2 cave at 0x0811a6b4: SCALE = raw byte -> height 0..46 (band_scale_256.bin, monotonic,
# identical for all three bands); COLOUR8[idx] (idx = low<<2 | mid<<1 | high) = the RGB565 band-mask colour.
BAND3 = 0x080f8000              # far cave (free 0x080f43b4..0x080fc000; clear of the beat-jump range 0x080f4400..0x080f52d8)
BAND3_END = 0x080fa000
# RGB_BAND3 (environment): this 8 KB block (the far cave, findtag at +0x1f00, reqstale at +0x1f80) elsewhere, e.g. appended
# after the image when other mods hold this padding (the combined build); build_perform / build_overview / build_link read
# the same variable. Unset = 0x080f8000 as above.
if os.environ.get('RGB_BAND3'):
    BAND3 = int(os.environ['RGB_BAND3'], 0)
    BAND3_END = BAND3 + 0x2000
CC7 = 0x080fff60               # +0 request+8, +4 PWV3 object, +8 count, +0xc state (1 = PWV7 cached), +0x14 tag size
BUF7 = 0x09540000              # private PWV7 copy (free RAM above the overview OTAB 0x09520000 and own8's NEWREC 0x09530000..)
ROOM7 = 0x095a0000 - BUF7      # the clamp (as ROOM5), up to BUF2EX (0x095a0000):
                               # 0x60000 >= the LINK cap 0x5c000, so every PWV7 the LINK stage fetches fits; BTAB6 lies below
                               # (build_overview.py: 0x09521000)
# (LINK_C1, default 1 in a LINK_SEPMSG=1 build; linklayout.py, cap option C1): the LINK stage
# puts PWV7 in the PWV5 slot RGBBUF (cap 0xbc000) and frees its own slot BUF2EX..0x095fc000, so the room reaches the PWV6
# slot: ROOM7 = 0x095fc000 - BUF7 = 0xbc000 (3Band detail up to 28.5 min).  LINK_C1=0 keeps the room of 13.96 min.
LAY = LL.layout(LL.c1(), LL.sepmsg(), int(os.environ.get('RGB_RGBBUF', '0x09200000'), 0))
if LAY['C1']:
    ROOM7 = LAY['ROOM7_TOP'] - BUF7
SCALE_BIN = os.path.join(HERE, '..', 'data', 'band_scale_256.bin')
COLOUR8 = [0x0000, 0xffff, 0xfd20, 0xff9a, 0x02bc, 0xd6ff, 0xb341, 0xf75a]  # index = low<<2 | mid<<1 | high

# FUN_08dc39b6 patch site
LIT_PAL = 0x08dc3d94            # literal 0x0e736150 (detail palette, RAM copy); only load is 0x08dc3b7e
HOOK = 0x08dc3b80               # 'shll r8 ; shll r9' -> 'jmp @r4 ; shll r8'
RET = 0x08dc3b9a                # 55-row loop head
PAL = 0x0e736150

CTX_PTR = 0x09826be4            # -> anlz context (USB)
EXTLIST = 0x13b8                # ctx + 0x478 + 0xf40: .EXT unknown-tag list
MYLIST = 0x094ff000             # the LINK stage's tag list {count 4, PWV7, PWV6, PWV5, PWV4 entries} (build_link.py: own-USB
                               # and LINK tracks alike); every renderer reaches it through findtag (MYLIST first)
MYGEN = MYLIST + 0x44           # bumped by build_link.py whenever it publishes a track's tags (and when
                               # it starts a fetch: clears MYLIST and names its track).  A request decided WITHOUT colour
                               # remembers it (state block +0x10) and is decided again once it has moved on: a LINK reload
                               # can make its request visible before that track's tags have arrived.
REQSTALE = BAND3 + 0x1f80       # reqstale helper (fixed address 0x080f9f80, after findtag): see below
DECK_KEY = 0x0a8be60c           # the deck's current track key (2 words: source, rekordbox id) -- what the stock switches to
                               # the moment a track is loaded; FUN_08dc7c1a copies it into WF_REQ+0/+4 when it builds the
                               # waveform request (= MK2 FUN_09543a1a, which reads its twin at 0x0c7a4934)
BUF2EX = 0x095a0000             # 3-band tag buffer (build_link.py: PWV7, then PWV6); not
                                # referenced by this stage's code - the room asserts below keep the copies clear of it
                                # (with LINK_C1 it is no LINK slot; BUF2EX..0x095fc000 is part of ROOM7)
assert BUF5 + ROOM5 <= 0x094fe000 and not (BUF5 <= BUF2EX < BUF5 + ROOM5), 'RGB PWV5 copy room overlaps BUF2EX / the LINK locals'
# the room against the LINK layout's numbers, not a fixed one: below the RAM the LINK stage writes
# (its PWV7 slot BUF2EX, or with LINK_C1 its PWV6 slot), at least the PWV7 cap it fetches (every LINK PWV7 is copied whole),
# and under TAG_MAX (the refresh's no-tag limit)
assert BUF2EX == LL.BUF2EX and TAG_MAX == LL.TAG_MAX
assert BUF7 + ROOM7 <= LAY['ROOM7_TOP'] and ROOM7 >= LAY[LL.PWV7][1] and ROOM7 >= LL.CAP7, \
    f'PWV7 copy room {BUF7:#x}+{ROOM7:#x}: below {LAY["ROOM7_TOP"]:#x} and at least the LINK cap {LAY[LL.PWV7][1]:#x}'
assert LAY[LL.PWV7][1] < TAG_MAX and LAY[LL.PWV5][1] < TAG_MAX, 'a LINK cap at TAG_MAX: a full copy would be no tag'
FINDTAG = BAND3 + 0x1f00        # findtag helper (fixed address 0x080f9f00, top of the band3 cave): the one tag lookup every
                               # colour renderer shares -- the refresh routine here (PWV5, PWV7), PWV4 + PWV5 + PWV6 + PWV7 in
                               # build_overview.py.  MYLIST first (every colour tag fetched by build_link.py), then the stock
                               # list (which never holds PWV6/PWV7: the stock parser reads the .EXT only) -- the stock list
                               # only for an own-media request (WF_REQ+0 low byte 0) whose column count its PWV5
                               # has, give or take NEAR, see findtag below.
MYOWNER = MYLIST + 0x48         # the track key MYLIST is (being) fetched for, written by
                               # build_link.py when it clears MYLIST: +0 the rekordbox id (0 = none), +4 key word 0 (source
                               # player / slot / track type; an id alone is not a track); findtag reads
                               # MYLIST only for the request with that key (WF_REQ+4 / WF_REQ+0) -- see findtag
assert (MYLIST, MYGEN, MYOWNER) == (LL.MYLIST, LL.MYGEN, LL.D_OWNER), "linklayout.py and this stage disagree on MYLIST"
NEAR = 2                        # how far a detail tag's entry count (PWV5, PWV7) may be from the
                               # request's PWV3 column count.  Rekordbox does not always write them equal: of 3027 real analysis
                               # sets (the test stick + a 3000-track export) PWV5 = PWV3 + 1 in 31 and PWV7 = PWV3 + 1 in 37
                               # (+75 in one), the rest equal.  The XDJ-1000MK2 draws its RGB detail from PWV5 with no count
                               # cross-check; an exact count check here would turn those tracks' RGB detail blue.  The draws stop at the copied
                               # size column by column, so a count off by NEAR only touches the last columns.  Used by the
                               # refresh and by findtag's proof that the stock list is this request's.
assert 0 < NEAR < 64
HELP = BAND3 + 0x1c00           # helper block in the far cave (tagok at +0, then findtag's body); findtag at
                               # +0x1f00 stays a stub (its first word 0xe2ff is the Combined check_combined.py marker)
TAGOK = HELP                    # tagok: the one tag check every colour renderer shares (build_overview.py calls it too)
RGB_BODY = BAND3 + 0x1800       # the ONE RGB renderer body (detail + PERFORM), see asm_stub_detail;
                               # its first two words (bra rb_main ; nop) are the marker build_perform / verify_rgb assert
WF_REQ = 0x0c0ce408             # waveform request: +0xc -> the loaded track's PWV3 object, obj[0] = column count
WF_FLAGS = 0x0ba3c050 + 0x2ee10 # -> per-entry flags (8 B/entry, u16 at +0): 8 = orange, 16 = grey rows
EXIT = 0x08dc3bfe               # first instruction after the stock 55-row loop

src = open(sys.argv[1], 'rb').read()
assert hashlib.sha256(src).hexdigest().startswith(STOCK_SHA) or os.environ.get('XDJ_BASE_PATCHED'), "not the stock v1.15 app (set XDJ_BASE_PATCHED=1 to stack on another mod)"
img = bytearray(src)
if len(img) < BAND3_END - B:    # RGB_BAND3 past the end of the input: extend it (0xFF, like the stock padding)
    img += b'\xff' * (BAND3_END - B - len(img))

def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]

# stock bytes we rely on
assert u16(0x08dc3b7e) == 0xd485 and u32(LIT_PAL) == PAL       # mov.l LIT_PAL,r4
assert u16(0x08dc3b80) == 0x4800 and u16(0x08dc3b82) == 0x4900  # shll r8 ; shll r9
assert u16(RET) == 0x3ea3                                       # cmp/ge r10,r14
assert u16(EXIT) == 0xd16b and u16(0x08dc3bfa) == 0x8fce          # loop exit / back-edge
assert set(img[CAVE - B:CAVE_END - B]) == {0xff}, "detail cave (0x080fc000..0x080fc300) not free"

# ---- ONE RGB renderer body for the detail and the PERFORM screen.  The body (fs1 .. draw_rgb)
# lives in the far page at RGB_BODY (RGB_BAND3 + 0x1800) and is driven by a per-screen CONFIG pointer in r11, as band3 is
# by its r14.  Each screen's low cave keeps only its ENTRY (the instructions the detour displaced, then r11 = its config,
# jmp RGB_BODY) and its FINISH (the stock loop's register state, then the stock loop: the two screens count rows in other
# registers).  build_perform.py writes the PERFORM screen's entry / finish / config as its own code.  The blue column itself
# is blue_fast (the far page, see there): both configs' +20 point at it, so the finishes and the stock loops are not run; a
# finish stays as the reference route (verify_blue.py runs it side by side with blue_fast, and the wide stage keeps its
# bottom-row literal in step).
#
# Config (24 B, one per screen; band3 reads +0..+16 with the same meaning, so its contract is unchanged):
#   +0  work-buffer offset of the bottom drawn row (detail 0x113a0; PERFORM 0x113a0, 0xfff0 with PERFORM_ROWS=50)
#   +4  rows (55 / PERFORM_ROWS), also the background ramp's k at row 0; <= BLUE_ROWS (blue_fast's block) and <= RAMP_N (the
#       ramp table), asserted by both config writers
#   +8  row step 0xfffffc10 (-0x3f0: one bitmap row up)
#   +12 EXIT: the first instruction after the screen's stock row loop
#   +16 band3's RGB fallback = rgb_b3fb (RGB_BODY + 4): 3Band -> RGB -> blue
#   +20 the screen's blue column: blue_fast (the far page; both screens)
# Register contract at the body (both screens, after the entry): r2 = &palette[shade], r8 = flags index (idx * 8),
# r9 = column * 2 + work base, r11 = config, @(36,r15) = s, @(16,r15) = n; the caller's register the stock epilogue reloads
# is already in @(8,r15) (detail r11, PERFORM r13).  The body may leave r11 (the config) and r2 changed at EXIT: both are
# rewritten by the stock code after EXIT before any read (0x08dc3bfe.. / 0x08dc29a6..).
# The cave header word +4 is a reserved zero word.
#
# The detail screen's low cave: entry rgb_detail at CODE (the detour literal's target), d_finish (the stock finish, the
# reference route: no config points at it), d_cfg; then the refresh routine (cc_refresh / band7_refresh).
asm_stub_detail = f"""
rgb_detail:
    shll r9
    shll r2
    mov.l r11,@(8,r15)         ; the caller's r11 for the stock epilogue -- BEFORE r11 takes the config
    add r1,r9
    mov.l D_pal,r4
    add r4,r2
    mov.l D_cfg,r11            ; r11 = this screen's config
    mov.l D_body,r0
    jmp @r0                    ; the shared body (far page)
    nop
d_finish:
    mov #0,r14
    mov r9,r12
    mov.l D_dst,r5
    mov #55,r13
    mov r2,r9
    add r5,r12
    mov.l D_fmask,r11
    mov.l D_ret,r0
    jmp @r0
    nop
.align 4
D_pal:
    .long {PAL:#x}
D_cfg:
    .long d_cfg
D_body:
    .long {RGB_BODY:#x}
D_dst:
    .long 0x113a0
D_fmask:
    .long 0xffe7ffff
D_ret:
    .long {RET:#x}
d_cfg:
    .long 0x113a0
    .long 55
    .long 0xfffffc10
    .long {EXIT:#x}
    .long {RGB_BODY + 4:#x}
    .long 0                    ; +20: blue_fast (the far page), patched in after assembly
"""
# The shared body (far page, RGB_BODY), entered by jmp from a screen's entry with r11 = that screen's config:
#   +0 rgb_body: bra rb_main ; nop (the marker words build_perform.py and verify_rgb.py assert)
#   +4 rgb_b3fb: band3's RGB fallback (config +16): r11 = the config band3 saved (BL_cfgsave), then the RGB path fs1
#   rb_main: the mode dispatch through TRKCOLP: 3 -> fs1; 4 -> band3 with r14 = the config; anything else -> finish
#            (config +20 = blue_fast)
#   fs1 .. the pick: (request cache, refresh, MK2 max-height pick, RGB565 colour in r5); draw_rgb follows
#   draw_rgb: the config's rows from its bottom-row offset, its row step, then its EXIT: the bar run, then one background
#            run (the column's flag word tested once: orange / grey fill, else band3's ramp table), two rows a step.
#            The exit registers are a row loop's (r0 = EXIT, r3 = step, r4 = 0 after a ramp / the entry word, r5 colour,
#            r6 flags base, r7 flag word, r10 = h, r12 past the top row, r13 = 0, r14 = rows); r1: scratch
def body_src(refresh, band3, cfgsave, rampend):
    return f"""
rgb_body:
    bra rb_main
    nop
rgb_b3fb:
    mov.l L_cfgsave,r11
    bra fs1
    mov.l @r11,r11             ; r11 = the config band3 was given (robust whatever band3 left in r14)
rb_main:
    mov.l L_mode,r0
    mov.l @r0,r0               ; TRKCOLP: the colour byte of the track on the deck
    mov.b @r0,r0
    cmp/eq #3,r0
    bt fs1
    cmp/eq #4,r0
    bf finish
    mov r11,r14                ; 3Band: band3 takes the config in r14
    mov.l L_band3,r1
    jmp @r1
    nop
finish:
    mov.l @(20,r11),r0         ; the screen's blue finish (stock loop state, then the loop head)
    jmp @r0
    nop
fs1:
    mov.l L_cc,r0              ; the steady state first: colour cached (state != 0) for exactly this request.  A nonzero
    mov.l @(12,r0),r3          ; state means the refresh wrote CC +4 after fs2 / fs3 below had range-checked that very
    tst r3,r3                  ; object, so an equal object pointer may be read at once (no address-0 read with an empty
    bt fs1o                    ; cache: the state is tested before anything is read through the request)
    mov.l L_req,r4
    mov.l @(12,r4),r5
    mov.l @(4,r0),r3
    cmp/eq r5,r3
    bf fs1o
    mov.l @(8,r4),r7
    mov.l @r0,r3
    cmp/eq r7,r3
    bf fs1o
    mov.l @r5,r6
    mov.l @(8,r0),r3
    cmp/eq r6,r3
    bt cc_use
fs1o:                          ; anything else: the full request check, unchanged
    mov.l L_req,r4
    mov.l @(12,r4),r5
    mov.l L_ramlo,r3
    cmp/hs r3,r5
    bt fs2
    bra finish
    nop
fs2:
    mov.l L_ramhi,r3
    cmp/hs r3,r5
    bf fs3
    bra finish
    nop
fs3:
    mov.l @(8,r4),r7
    mov.l @r5,r6
    mov.l L_cc,r0
    mov.l @r0,r3
    cmp/eq r7,r3
    bf cc_new
    mov.l @(4,r0),r3
    cmp/eq r5,r3
    bf cc_new
    mov.l @(8,r0),r3
    cmp/eq r6,r3
    bf cc_new
    mov.l @(12,r0),r3
    tst r3,r3
    bf cc_ready                ; colour cached for this request: keep it
    mov.l L_gen,r3             ; decided without colour: decide again once MYGEN has moved on
    mov.l @r3,r3
    mov.l @(16,r0),r4
    cmp/eq r3,r4
    bt cc_ready
cc_new:
    mov.l L_refresh,r3
    mov.l r1,@-r15
    mov.l r2,@-r15
    jsr @r3                    ; (the refresh, findtag, tagok and memcpy keep r11)
    nop
    mov.l @r15+,r2
    mov.l @r15+,r1
    mov.l L_cc,r0
cc_ready:
    mov.l @(12,r0),r3
    tst r3,r3
    bf cc_use
    bra finish
    nop
cc_use:
    mov.l @(20,r0),r7
    mov.l L_buf,r6
cc_go:
    add #-24,r7
    add #24,r6
    mov.l @(36,r15),r3
    mov.l @(16,r15),r5
    cmp/pl r5
    bt n_ok
    mov #1,r5
n_ok:
    shll r3
    mov r3,r0
    add #2,r0
    cmp/hi r7,r0
    bf fs15
    bra finish
    nop
fs15:
    add r6,r3
    shll r5
    add r3,r5
    mov r6,r0
    add r7,r0
    cmp/hi r0,r5
    bf end_ok
    mov r0,r5
end_ok:
    mov.w L_hmask,r13          ; the max-height pick on whole entries: an entry (BE b0 b1, 2-aligned) read as a LE
    mov.w @r3+,r4              ; halfword is b1 << 8 | b0, h5 = its bits 10..14; comparing h5 << 10 (the mask 0x7c00)
    and r13,r4                 ; strictly picks the same first maximum.  r1 = the pick + 2
    mov r3,r1
pool_loop:
    cmp/hs r5,r3
    bt pool_done
    mov.w @r3+,r0
    and r13,r0
    cmp/hi r4,r0
    bf pool_loop
    mov r0,r4
    bra pool_loop
    mov r3,r1
pool_done:
    mov r4,r0
    shlr8 r0
    shlr2 r0                   ; h5
    mov r0,r4
    shll r0
    add r4,r0
    shlr r0
    tst r0,r0
    bf h_ok
    mov #1,r0
h_ok:
    mov r0,r10
    add #-2,r1
    mov.w @r1,r4
    swap.b r4,r4
    extu.w r4,r4               ; r4 = the picked entry b0 << 8 | b1
    mov.w L_rmask,r5
    and r4,r5
    mov r4,r0
    shlr2 r0
    mov #7,r3
    shll8 r3
    and r3,r0
    or r0,r5
    mov r4,r0
    shlr2 r0
    shlr2 r0
    shlr r0
    and #28,r0
    or r0,r5                   ; r5 = the RGB565 colour
draw_rgb:                      ; runs: the bar (c = min(h, rows) rows, h >= 1), then ONE background run (rows - c rows)
    mov.l @r11,r12             ; config +0: the bottom drawn row's work-buffer offset
    add r9,r12
    mov.l L_flags,r0
    mov.l @r0,r6
    mov r8,r0
    mov.w @(r0,r6),r7          ; r7 = the column's flag word (one per column)
    mov.l @(8,r11),r3          ; config +8: the row step
    mov.l @(4,r11),r13         ; config +4: rows
    mov r10,r14
    cmp/gt r13,r14
    bf bar_n
    mov r13,r14
bar_n:
    sub r14,r13                ; r14 = bar rows, r13 = background rows
    shlr r14                   ; every run two rows a step, an odd row first
    bf bar_even
    mov.w r5,@r12
    add r3,r12
bar_even:
    tst r14,r14
    bt bar_end
    mov r3,r0
bar_loop:
    mov.w r5,@r12
    mov.w r5,@(r0,r12)
    add r3,r12
    dt r14
    bf/s bar_loop
    add r3,r12
bar_end:
    tst r13,r13
    bt row_done
    mov r7,r0
    tst #8,r0                  ; the flag word decides the whole background run: orange, grey, else the ramp
    bf row_f8
    tst #16,r0
    bf row_f16
    mov.l L_rampend,r1         ; row r: ramp(rows - r) from band3's table (RAMP(64) .. RAMP(1), read downwards)
    mov r13,r0
    add r0,r0
    sub r0,r1
    mov #0,r4                  ; (r4 at the exit as the row loop left it: ramp(1)'s red part = 0)
    shlr r13
    bf bg_even
    mov.w @r1+,r0
    mov.w r0,@r12
    add r3,r12
bg_even:
    tst r13,r13
    bt row_done
bg_loop:
    mov.w @r1+,r0
    mov.w @r1+,r14
    mov.w r0,@r12
    add r3,r12
    mov.w r14,@r12
    dt r13
    bf/s bg_loop
    add r3,r12
    bra row_done
    nop
row_f8:
    mov.w L_c8,r0
    bra fill
    nop
row_f16:
    mov.w L_c16,r0
fill:
    shlr r13
    bf fill_even
    mov.w r0,@r12
    add r3,r12
fill_even:
    tst r13,r13
    bt row_done
fill_loop:
    mov.w r0,@r12
    add r3,r12
    mov.w r0,@r12
    dt r13
    bf/s fill_loop
    add r3,r12
row_done:
    mov #0,r13                 ; the exit state of a row loop: r13 = 0, r14 = rows
    mov.l @(4,r11),r14
    mov.l @(12,r11),r0         ; config +12: the screen's EXIT
    jmp @r0
    nop
.align 4
L_mode:
    .long {TRKCOLP:#x}
L_ramlo:
    .long 0x08000000
L_ramhi:
    .long 0x0ff00000
L_req:
    .long {WF_REQ:#x}
L_flags:
    .long {WF_FLAGS:#x}
L_cc:
    .long {CC:#x}
L_gen:
    .long {MYGEN:#x}
L_buf:
    .long {BUF5:#x}
L_refresh:
    .long {refresh:#x}
L_band3:
    .long {band3:#x}
L_cfgsave:
    .long {cfgsave:#x}
L_rampend:
    .long {rampend:#x}
L_rmask:
    .word 0xe000
L_c8:
    .word 0xb300
L_c16:
    .word 0x3186
L_hmask:
    .word 0x7c00
"""


# ---- the refresh: runs once per new waveform request (key changed): look the track's tag up (findtag), check it, and copy
# it into the private buffer.  A tag that is missing / bad / of another length is the final answer for this request: state
# stays 0 and the fallback is drawn (RGB: the stock blue; 3Band: the RGB path).  r7/r5/r6 = new key (request+8, object,
# count).  ONE routine for both detail tags, two entries -- cc_refresh (PWV5 -> CC/BUF5; REFRESH_PTR
# points here and the PERFORM cave calls it too) and band7_refresh (PWV7 -> CC7/BUF7, band3's BL_refresh7) -- each loading
# its descriptor {state block, tag, private buffer, room}.  Both look the tag up with findtag (MYLIST first, and the stock list
# never holds PWV7).  The copy is clamped to the buffer's room (see ROOM5 / ROOM7) and the cached size is what was
# copied; a size of TAG_MAX or more is still rejected.  Saves r8..r10.
# Colour fallback: the tag is checked by tagok (the helper block, see TAGOK) -- the XDJ-1000MK2's own tag
# checks (FUN_092cbcc8: fourcc, header length < tag length, entry count != 0, count x entry bytes <= tag length - header
# length) plus the entry bytes the draws read (descriptor +16: PWV5 2, PWV7 3), the header inside the bytes present and the
# pointer in RAM; then header 0x18 (the draws read from +0x18) and the PWV3 object's entry count give or take NEAR (an exact
# count would turn the ~1 % of real tracks with PWV5 / PWV7 = PWV3 + 1 blue; the MK2 has no such check).  An unusable
# tag is the final answer for the request, as on the MK2 ("RGB detail ... no real data, so try the Blue detail"): blue,
# retaken only when MYGEN moves.
asm_refresh = f"""
cc_refresh:
    sts.l pr,@-r15
    mov.l R_d5,r4
    bra rf_body
    nop
band7_refresh:
    sts.l pr,@-r15
    mov.l R_d7,r4
rf_body:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov r4,r10                 ; r10 -> descriptor {{state block, tag (LE), buffer, room}}
    mov.l @r10,r0
    mov.l r7,@r0
    mov.l r5,@(4,r0)
    mov.l r6,@(8,r0)
    mov #0,r3
    mov.l r3,@(12,r0)
    mov.l R_gen,r3             ; the tag-list generation this decision is taken under
    mov.l @r3,r3
    mov.l r3,@(16,r0)
    mov r6,r9
    mov.l @(4,r10),r5
    mov.l R_find,r1
    jsr @r1                    ; findtag (uses r0..r4): r0 = the list entry {{fileoff, tag, size, ptr}}, 0 / -1 = none
    nop
    cmp/pl r0
    bf rf_out
    mov.l @(16,r10),r6         ; the entry bytes the draws read (PWV5 2, PWV7 3)
    mov.l R_tagok,r1
    jsr @r1                    ; tagok: the XDJ-1000MK2's tag checks -> r0 = tag (0 = unusable), r1 = header length,
    nop                        ; r2 = entry count, r3 = bytes present (uses r0..r4, r6, r7; keeps r5, r8..r15)
    tst r0,r0
    bt rf_out
    mov #24,r4
    cmp/eq r4,r1
    bf rf_out                  ; the draws read the entries from +0x18
    mov r2,r4
    sub r9,r4
    add #{NEAR},r4
    mov #{2 * NEAR + 1},r1
    cmp/hs r1,r4
    bt rf_out                  ; as many entries as the request's PWV3 object, give or take NEAR (column for column)
    mov.l @(12,r10),r4         ; the clamp: copy at most the buffer's room
    cmp/hi r4,r3
    bf rf_copy
    mov r4,r3
rf_copy:
    mov r3,r8
    mov.l @(8,r10),r4
    mov r0,r5
    mov r3,r6
    mov.l R_memcpy,r1
    jsr @r1
    nop
    mov.l @r10,r0
    mov.l r8,@(20,r0)
    mov #1,r3
    mov.l r3,@(12,r0)
rf_out:
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
.align 4
R_d5:
    .long R_desc5
R_d7:
    .long R_desc7
R_find:
    .long {FINDTAG:#x}
R_tagok:
    .long {TAGOK:#x}
R_gen:
    .long {MYGEN:#x}
R_memcpy:
    .long {MEMCPY:#x}
R_desc5:
    .long {CC:#x}
    .long 0x35565750
    .long {BUF5:#x}
    .long {ROOM5:#x}
    .long 2
R_desc7:
    .long {CC7:#x}
    .long 0x37565750
    .long {BUF7:#x}
    .long {ROOM7:#x}
    .long 3
"""
# ---- band3 (device byte == 4): the PWV7 renderer that the detail dispatch jumps to.  It fills CC7/BUF7 through the refresh
# routine's PWV7 entry band7_refresh (in the detail cave, see above).  It keeps draw_rgb's rows / background-ramp / flag /
# exit contract exactly; only waveform rows differ: colour = COLOUR8[(lo>row)<<2|(mi>row)<<1|(hi>row)],
# lo/mi/hi = SCALE[max raw band byte over the zoom window].  BL_refresh7 is patched in after assembly.  The configs are
# the screens' own (d_cfg here, p_cfg in build_perform.py; both give band3 the shared body's rgb_b3fb as the RGB fallback).
# The column is drawn as runs, not row by row: the window's maxima in one pass (rotated loop, bytes compared sign-extended
# with cmp/hs = their unsigned order), then at most three band runs (one COLOUR8 load each: the band mask is constant
# between two band tops), then ONE background run whose kind the column's flag word decides once (orange / grey constant,
# else the ramp read from BL_ramptab).  Every run is filled two rows a step (an odd row first).  Same pixels, same store
# order (bottom to top) and the same exit registers r0 / r3 / r4 / r8..r14 as a row loop (r1 / r2 / r5..r7: scratch, the
# stock code after EXIT rewrites them, as it does after the stock blue loop and the RGB body).
_scale = open(SCALE_BIN, 'rb').read()
assert len(_scale) == 256 and max(_scale) == 46 and all(_scale[i] <= _scale[i + 1] for i in range(255))
SCALE_BYTES = ', '.join(str(v) for v in _scale)
COL8_WORDS = ', '.join(f'{c:#06x}' for c in COLOUR8)
# The background ramp of the colour views (the MK2's RGB background grey rgb(k, k, k), k = rows - row, packed RGB565):
# ONE table, BL_ramptab = RAMP(RAMP_N) .. RAMP(1), in band3's pool; the shared RGB body reads it too (its L_rampend).
# A background run of b rows starts b entries before BL_rampend, so every config's rows must stay <= RAMP_N (band3's
# band rows can be 0: b = rows; RGB's bar is >= 1 row).  Both config writers assert it (d_cfg below, p_cfg in
# build_perform.py).
RAMP_N = 64


def ramp(k):
    return (k >> 3) << 11 | (k >> 2) << 5 | (k >> 3)


assert all(ramp(k) < 0x10000 for k in range(RAMP_N + 1))
RAMP_WORDS = ', '.join(f'{ramp(k):#06x}' for k in range(RAMP_N, 0, -1))
asm_band3 = f"""
band3:
    mov.l BL_savep,r0
    mov.l r2,@r0
    mov.l BL_cfgsavep,r0
    mov.l r14,@r0
    mov.l BL_req,r4
    mov.l @(12,r4),r5
    mov.l BL_ramlo,r3
    cmp/hs r3,r5
    bt bb1
    bra b_blue
    nop
bb1:
    mov.l BL_ramhi,r3
    cmp/hs r3,r5
    bf bb2
    bra b_blue
    nop
bb2:
    mov.l @(8,r4),r7
    mov.l @r5,r6
    mov.l BL_cc7,r0
    mov.l @r0,r3
    cmp/eq r7,r3
    bf b_new
    mov.l @(4,r0),r3
    cmp/eq r5,r3
    bf b_new
    mov.l @(8,r0),r3
    cmp/eq r6,r3
    bf b_new
    mov.l @(12,r0),r3
    tst r3,r3
    bf b_hit                   ; 3-band data cached for this request: keep it
    mov.l BL_gen,r3            ; decided without it: decide again once MYGEN has moved on
    mov.l @r3,r3
    mov.l @(16,r0),r4
    cmp/eq r3,r4
    bt b_hit
b_new:
    mov.l BL_refresh7,r3
    jsr @r3
    nop
    mov.l BL_cc7,r0
b_hit:
    mov.l @(12,r0),r3
    tst r3,r3
    bf b_go
    bra b_blue
    nop
b_go:
    mov.l @(20,r0),r7
    mov.l BL_buf7,r6
    add #-24,r7
    add #24,r6
    mov.l @(36,r15),r1
    mov.l @(16,r15),r5
    cmp/pl r5
    bt bw_ok
    mov #1,r5
bw_ok:
    mov r1,r2
    shll r2
    add r1,r2
    mov r2,r0
    add #3,r0
    cmp/hi r7,r0
    bf bw_in
    bra b_blue
    nop
bw_in:
    mov r5,r0
    shll r0
    add r5,r0
    add r2,r0
    cmp/hi r7,r0
    bf bw_e
    mov r7,r0
bw_e:
    add r6,r2
    add r6,r0
    mov r0,r4
    mov #0,r5
    mov #0,r1
    mov #0,r7
b_scan:
    mov.b @r2+,r0              ; (one entry at least: bw_in proved start + 3 <= size, and n >= 1)  The bytes load
    cmp/hs r5,r0               ; sign-extended: cmp/hs keeps their unsigned order (0x80..0xff -> 0xffffff80.. above
    bf bs1                     ; 0..0x7f); extu.b once per band, on the maximum
    mov r0,r5
bs1:
    mov.b @r2+,r0
    cmp/hs r1,r0
    bf bs2
    mov r0,r1
bs2:
    mov.b @r2+,r0
    cmp/hs r7,r0
    bf bs3
    mov r0,r7
bs3:
    cmp/hs r4,r2
    bf b_scan
    mov.l BL_cfgsavep,r0
    mov.l @r0,r13              ; r13 = the config
    mov.l @r13,r12
    add r9,r12                 ; r12 = the column's bottom row
    mov.l BL_flags,r0
    mov.l @r0,r2
    mov r8,r0
    mov.w @(r0,r2),r4          ; r4 = the column's flag word (one per column)
    mov.l BL_scale,r6
    extu.b r5,r0
    mov.b @(r0,r6),r8          ; lo / mid / hi = SCALE[max] (SCALE <= 46, asserted: no extu)
    extu.b r1,r0
    mov.b @(r0,r6),r9
    extu.b r7,r0
    mov.b @(r0,r6),r11
    mov r8,r10
    cmp/hs r10,r9
    bf bv1
    mov r9,r10
bv1:
    cmp/hs r10,r11
    bf bv2
    mov r11,r10
bv2:
    mov.l @(4,r13),r7          ; r7 = rows
    mov.l @(8,r13),r3          ; r3 = row step
    cmp/hi r7,r10              ; the band rows: min(max band, rows)
    bf bv3
    mov r7,r10
bv3:
    mov.l BL_col8,r6
    tst r10,r10
    bt b_bg0
    mov #0,r14
b_seg:
    mov r10,r1                 ; one run [r14, r1) of rows with the same band mask: r1 = the lowest band top above r14
    mov #0,r0
    cmp/gt r14,r8
    bf bm1
    add #8,r0
    cmp/gt r8,r1
    bf bm1
    mov r8,r1
bm1:
    cmp/gt r14,r9
    bf bm2
    add #4,r0
    cmp/gt r9,r1
    bf bm2
    mov r9,r1
bm2:
    cmp/gt r14,r11
    bf bm3
    add #2,r0
    cmp/gt r11,r1
    bf bm3
    mov r11,r1
bm3:
    mov.w @(r0,r6),r0          ; COLOUR8[lo<<2 | mid<<1 | hi]
    mov r1,r2
    sub r14,r2                 ; the run's rows (>= 1: the band tops rise strictly)
    mov r1,r14
    shlr r2                    ; filled two rows a step: an odd row first
    bf b_wf
    mov.w r0,@r12
    tst r2,r2
    bt/s b_wfe
    add r3,r12
b_wf:
    mov.w r0,@r12
    add r3,r12
    mov.w r0,@r12
    dt r2
    bf/s b_wf
    add r3,r12
b_wfe:
    cmp/ge r10,r14
    bf b_seg
b_bg0:
    mov r7,r2
    sub r10,r2                 ; r2 = the background rows
    tst r2,r2
    bt b_done
    mov r4,r0
    tst #8,r0                  ; the flag word, tested once for the whole run (orange first, as the row loop did)
    bf b_f8
    tst #16,r0
    bf b_f16
    mov.l BL_rampend,r1        ; row r: RAMP(rows - r), read downwards from BL_ramptab = RAMP(64) .. RAMP(1)
    mov r2,r0
    shll r0
    sub r0,r1
    shlr r2
    bf b_rp
    mov.w @r1+,r0
    mov.w r0,@r12
    tst r2,r2
    bt/s b_done
    add r3,r12
b_rp:
    mov.w @r1+,r0
    mov.w r0,@r12
    add r3,r12
    mov.w @r1+,r0
    mov.w r0,@r12
    dt r2
    bf/s b_rp
    add r3,r12
    bra b_done
    nop
b_f8:
    mov.w BL_c8,r0
    bra b_cf0
    nop
b_f16:
    mov.w BL_c16,r0
b_cf0:
    shlr r2
    bf b_cf
    mov.w r0,@r12
    tst r2,r2
    bt/s b_done
    add r3,r12
b_cf:
    mov.w r0,@r12
    add r3,r12
    mov.w r0,@r12
    dt r2
    bf/s b_cf
    add r3,r12
b_done:
    mov.l @(12,r13),r0         ; the screen's EXIT with r3 = row step, r12 past the top row, r13 = 0, r14 = rows
    mov r7,r14
    jmp @r0
    mov #0,r13
b_blue:
    mov.l BL_savep,r0
    mov.l @r0,r2
    mov.l BL_cfgsavep,r0
    mov.l @r0,r0
    mov.l @(16,r0),r0
    jmp @r0
    nop
.align 4
BL_save:
    .long 0
BL_savep:
    .long BL_save
BL_cfgsave:
    .long 0
BL_cfgsavep:
    .long BL_cfgsave
BL_req:
    .long {WF_REQ:#x}
BL_ramlo:
    .long 0x08000000
BL_ramhi:
    .long 0x0ff00000
BL_cc7:
    .long {CC7:#x}
BL_gen:
    .long {MYGEN:#x}
BL_buf7:
    .long {BUF7:#x}
BL_refresh7:
    .long 0
BL_flags:
    .long {WF_FLAGS:#x}
BL_scale:
    .long BL_scaletab
BL_col8:
    .long BL_col8tab
BL_rampend:
    .long BL_ramptab+{2 * RAMP_N}
BL_c8:
    .word 0xb300
BL_c16:
    .word 0x3186
.align 4
BL_col8tab:
    .word {COL8_WORDS}
.align 4
BL_ramptab:
    .word {RAMP_WORDS}
.align 4
BL_scaletab:
    .byte {SCALE_BYTES}
"""
# ---- blue_fast: the blue column (BLUE mode and every colour fallback) as mod code.  Both screens' configs point their
# +20 (the blue finish) here; the stock 55-row loop (0x08dc3b9a / 0x08dc2942) is no longer run.  Same register contract as
# d_finish / p_finish: r2 = &palette[shade], r9 = column * 2 + work base, r10 = the bar height h, r8 = flags index * 8,
# r11 = the config (+0 bottom-row offset, +4 rows, +8 row step, +12 EXIT).  It writes exactly what the stock loop writes
# (with s04's GRAD14 background): rows below h = palette[shade], the rows above = the flag-8 orange 0xb300 / flag-16 grey
# 0x3186 (the stock packer's results for its constant arguments) or GRAD14[k >> 2], k = rows - row; bottom to top, the
# same addresses.  The stock code clamps h to 1..rows before the loop (the height clip: 0x08dc3b16..0x08dc3b26 here,
# 0x08dc28fa..0x08dc290e on PERFORM, asserted below and in build_perform.py), so a column is h rows of BAR and rows - h
# rows (0..rows-1) of background.  Per column: the palette colour and the flag word are read once; the rows are an
# unrolled block of {mov.w rX,@r12 ; add r5,r12} entered at its end minus the row count (mova + sub, jmp / jsr), and
# PR = EXIT so the block's rts leaves to the stock code.  The gradient block loads GRAD14[k >> 2] once per 4 rows (a
# mov.w @(2g,r1),r0 where k enters a new group).  GRAD14 is read at run time (the MONO stage rewrites it) through
# the detail lookup's own literal BG_LIT (s04's site), so the table keeps its two literals.  No FPU instruction: FPSCR
# is left as it came (the stock loop's per-row sts / and / lds re-applied the PR / SZ mask the rasterizer already
# applied after its last call).  The registers it leaves other than the stock loop (r0 r1 r3..r7 r9 r11..r14, pr) are
# the stock code's scratch at EXIT (rewritten there, or rewritten before any read on every path after it).
DBG_LIT = 0x08dc3bec            # the detail GRAD14 lookup's literal (BG_LIT below: s04's site in the stock loop)
assert [u16(0x08dc3b16 + 2 * i) for i in range(9)] == [0xed01, 0x34d2, 0x8b27, 0xed37, 0x34d6, 0x8f25, 0x6a43, 0xa023,
                                                       0xea37] and u16(0x08dc3b6c) == 0xea01, \
    "the detail height clip: h < 1 -> 1, h > 55 -> 55 (r10 = 1..55 at the hook)"
BLUE_ROWS = 55                  # the BAR block's rows (h <= rows <= BLUE_ROWS); the gradient block covers k = BLUE_ROWS-1..1
assert (BLUE_ROWS - 1) >> 2 <= 15, "mov.w @(2g,r1),r0 reaches g <= 15"
_bar = '\n'.join('    mov.w r2,@r12\n    add r5,r12' for _ in range(BLUE_ROWS))
_grad = []
for _k in range(BLUE_ROWS - 1, 0, -1):
    if _k % 4 == 3:
        _grad.append(f'    mov.w @({2 * (_k >> 2)},r1),r0')
    _grad.append('    mov.w r0,@r12\n    add r5,r12')
_grad = '\n'.join(_grad)


def blue_src(grad_lit):
    return f"""
blue_fast:
    mov.l @r11,r12             ; config +0: the bottom drawn row's work-buffer offset
    mov.l @(8,r11),r5          ; config +8: the row step
    add r9,r12
    mov.w @r2,r2               ; the bar colour palette[shade] (read once: constant in the column)
    mov r10,r3
    shll2 r3                   ; 4 B per row in the block
    mova BAR_END,r0
    sub r3,r0                  ; entry: h rows before BAR_END
    mov.l @(4,r11),r3
    sub r10,r3                 ; m = rows - h background rows
    cmp/pl r3
    bt/s bf_bg
    mov.l @(12,r11),r1         ; config +12: EXIT
    jmp @r0                    ; bar only: the block's rts leaves to EXIT
    lds r1,pr
bf_bg:
    jsr @r0                    ; the bar rows, back here
    nop
    lds r1,pr                  ; the background run leaves to EXIT
    mov.l L_flags,r0
    mov.l @r0,r6
    mov r8,r0
    mov.w @(r0,r6),r0          ; the column's flag word (one per column)
    tst #8,r0
    bf bf_f8
    tst #16,r0
    bf bf_f16
    mov.l L_g14p,r1
    mov.l @r1,r1               ; GRAD14 (through the detail lookup's literal: MONO rewrites the table at run time)
    mov r3,r6
    shlr2 r6                   ; g = m >> 2
    shll2 r3                   ; 4m
    mov r6,r7
    add r7,r7                  ; 2g
    add r7,r3
    add #2,r3                  ; 4m + 2g + 2: row k = m, after its group's load (the g loads below it)
    mova GR_END,r0
    sub r3,r0
    mov r0,r6
    mov r7,r0
    mov.w @(r0,r1),r0          ; r0 = GRAD14[m >> 2]
    jmp @r6
    nop
bf_f8:
    mov.w K8,r2
    bra bf_run
    nop
bf_f16:
    mov.w K16,r2
bf_run:
    shll2 r3                   ; m rows of the constant through the bar block
    mova BAR_END,r0
    sub r3,r0
    jmp @r0
    nop
K8:
    .word 0xb300               ; the stock flag-8 (loop) row: pack(-80, 97, 0)
K16:
    .word 0x3186               ; the stock flag-16 row: pack(49, 48, 49)
.align 4
L_flags:
    .long {WF_FLAGS:#x}
L_g14p:
    .long {grad_lit:#x}
BAR:
{_bar}
BAR_END:
    rts
    nop
GR:
{_grad}
    rts
GR_END:
    nop
"""


# ---- assembly: 1. the detail low cave (entry + finish + config, then the refresh: fixed addresses
# only), 2. band3 (needs band7_refresh), 3. blue_fast (behind band3; d_cfg +20 is patched to it), 4. the shared body
# (needs cc_refresh, band3, band3's BL_cfgsave and its ramp table)
a = Asm(CODE); a.src(asm_stub_detail + asm_refresh); code = bytearray(a.assemble())
REFRESH = a.labels['cc_refresh']
ab = Asm(BAND3); ab.src(asm_band3); b3 = bytearray(ab.assemble())
struct.pack_into('<I', b3, ab.labels['BL_refresh7'] - BAND3, a.labels['band7_refresh'])   # the refresh's PWV7 entry
assert BAND3 + len(b3) <= BAND3_END, len(b3)
assert set(img[BAND3 - B:BAND3 + len(b3) - B]) == {0xff}, "band3 cave not free"
assert set(img[CC7 - B:CC7 - B + 0x20]) == {0xff}, "CC7 state area not free"
img[BAND3 - B:BAND3 - B + len(b3)] = b3
img[CC7 - B:CC7 - B + 0x20] = bytes(0x20)               # band3 request cache: empty
print(f"band3 cave {len(b3)} bytes at {BAND3:#x}..{BAND3 + len(b3):#x} (entry {ab.labels['band3']:#x})")
RAMPTAB = ab.labels['BL_ramptab']
assert RAMPTAB % 2 == 0 and [struct.unpack_from('<H', b3, RAMPTAB - BAND3 + 2 * i)[0] for i in range(RAMP_N)] == \
    [ramp(k) for k in range(RAMP_N, 0, -1)], "the ramp table = RAMP(RAMP_N) .. RAMP(1)"
assert struct.unpack_from('<I', b3, ab.labels['BL_rampend'] - BAND3)[0] == RAMPTAB + 2 * RAMP_N
BLUE_FAST = (BAND3 + len(b3) + 3) & ~3                   # s04's far page: behind band3, before the shared RGB body
abl = Asm(BLUE_FAST); abl.src(blue_src(DBG_LIT)); blue = abl.assemble()
BL_ = abl.labels
assert BL_['blue_fast'] == BLUE_FAST and BL_['BAR'] % 4 == 0 and BL_['BAR_END'] % 4 == 0 and BL_['GR_END'] % 4 == 0, \
    "blue_fast: mova targets 4-aligned"
assert BL_['BAR_END'] - BL_['BAR'] == 4 * BLUE_ROWS and BL_['GR'] == BL_['BAR_END'] + 4, "blue_fast: the bar block"
assert BL_['GR_END'] - 2 - BL_['GR'] == 4 * (BLUE_ROWS - 1) + 2 * ((BLUE_ROWS - 1) >> 2), "blue_fast: the gradient block"
_mova = [BLUE_FAST + i for i in range(0, len(blue), 2) if blue[i + 1] == 0xc7]      # mova @(disp,pc),r0
assert len(_mova) == 3 and all(((pc + 4) & ~3) + 4 * blue[pc - BLUE_FAST] in (BL_['BAR_END'], BL_['GR_END']) and
                               blue[pc - BLUE_FAST] <= 255 for pc in _mova), "blue_fast: mova reach (forward, <= 1020 B)"
assert BLUE_FAST + len(blue) <= RGB_BODY, ("blue_fast runs into the shared RGB body", len(blue))
assert set(img[BLUE_FAST - B:BLUE_FAST + len(blue) - B]) == {0xff}, "blue_fast area not free"
img[BLUE_FAST - B:BLUE_FAST - B + len(blue)] = blue
struct.pack_into('<I', code, a.labels['d_cfg'] + 20 - CODE, BLUE_FAST)   # d_cfg +20: the blue column = blue_fast
_drows = struct.unpack_from('<I', code, a.labels['d_cfg'] + 4 - CODE)[0]
assert _drows == 55 and _drows <= BLUE_ROWS and _drows <= RAMP_N, \
    "d_cfg rows: = the detail height clip (55), within blue_fast's block and the ramp table"
print(f"blue_fast {len(blue)} bytes at {BLUE_FAST:#x}..{BLUE_FAST + len(blue):#x} (the blue column of both screens)")
abody = Asm(RGB_BODY); abody.src(body_src(REFRESH, ab.labels['band3'], ab.labels['BL_cfgsave'], RAMPTAB + 2 * RAMP_N))
body = abody.assemble()
assert abody.labels['rgb_body'] == RGB_BODY and abody.labels['rgb_b3fb'] == RGB_BODY + 4
assert body[2:4] == b'\x09\x00' and body[1] & 0xf0 == 0xa0, "the body's marker words: bra rb_main ; nop"
assert BLUE_FAST + len(blue) <= RGB_BODY, ("band3 + blue_fast run into the shared RGB body", len(b3), len(blue))
assert RGB_BODY + len(body) <= HELP, ("the shared RGB body runs into the helper block", len(body))
assert set(img[RGB_BODY - B:RGB_BODY + len(body) - B]) == {0xff}, "shared RGB body area not free"
img[RGB_BODY - B:RGB_BODY - B + len(body)] = body
print(f"RGB body {len(body)} bytes at {RGB_BODY:#x}..{RGB_BODY + len(body):#x} (detail + PERFORM, one per-screen config)")

# ---- findtag: the shared tag lookup (see FINDTAG).  r5 = tag (as a LE word) -> r0 = the 16-byte list entry
# {fileoff, tag, size, ptr} that holds it, from MYLIST and then (own media only) the stock list at ctx+0x13b8:
#   r0 > 0  : the entry (the caller checks the tag itself with tagok)
#   r0 = 0  : absent -- settled: the renderer draws its fallback (retaken when MYGEN moves)
#   r0 = -1 : pending -- the LINK stage is fetching this very track's tags right now (bounded: it always publishes)
# the stock list is the .EXT parse of this player's OWN media and keeps the last own-USB track's
# tags while a LINK track is on the deck, so it is read only for an own-media track.  A LINK track's tags are MYLIST's
# alone, as on the MK2 (FUN_09543a1a answers a request only for the deck's own track, with that track's colour data).
# MYLIST names its track.  build_link.py writes the track key it fetches for into MYOWNER
# when it clears MYLIST, and findtag reads MYLIST only for the request with that key.  Without that rule MYLIST would be
# taken as the request's whatever it held: when the 0x2b04 wrapper is skipped for a load (FUN_08b79aec: slot 5, no record, or a
# source that answers 0x2b04 as unsupported) or the LINK cave bails, MYLIST keeps the previous load's tags (or count 0 for good).
# So: MYLIST of another track (or of none, id 0) = not read (absent unless the stock list answers); count 0 for this track =
# pending; published = this track's entries.
# Further rules:
#  * the key is the whole track key, as the MK2 keys its cache slots: MYOWNER = the rekordbox id (WF_REQ+4), MYOWNER+4 =
#    key word 0 {source player, slot, track type, 0} (WF_REQ+0).  Rekordbox ids are small per-database numbers, so an id
#    alone matches another source's track (own USB #7, then a CDJ-2000NXS #7 whose 0x2b04 wrapper is skipped).
#  * the own-media test is the request's own source byte (WF_REQ+0 low byte 0), not the deck's (DECK_KEY), so a
#    request is always answered for its own track (the detail has no reqstale guard).
#  * the stock list names no track: it is whichever own-media .EXT the stock parsed last (a cached own-USB reload A->B->A
#    can show A's request over B's parse).  It counts as this request's only when its PWV5 has the request's column count
#    (the PWV3 object's, WF_REQ+0xc) give or take NEAR (rekordbox writes PWV5 = PWV3 or PWV3 + 1 entries, see NEAR) -- the
#    identity proof for every answer from the stock list (a count that had to be exact would fail ~1 % of real tracks).  A real .EXT always holds PWV5 next to PWV4; an own-USB track whose stock list cannot
#    prove it still gets its tags through MYLIST (the LINK stage fetches own-USB tracks from this player's own dbserver).
#  * MYLIST is NOT count-checked: its key is its identity (a count check rejected real tracks: PWV7 = PWV3 + 75 exists).
#    What is left: the same key for another track = the source's media swapped in the same slot while the 0x2b04 wrapper
#    is skipped for the new load (slot 5 / no record / a pre-NXS2 source, which has no colour tags anyway).
# Uses r0..r4 (r6..r8 saved).  The stub at FINDTAG keeps its first word (mov #-1,r2 = 0xe2ff, check_combined.py's marker)
# and jumps to the body in the helper block (HELP), next to tagok.
asm_find = f"""
findtag:
    mov #-1,r2
    mov.l T_body,r0
    jmp @r0
    nop
.align 4
T_body:
    .long 0
"""
_FT_OLD_HEAD = '''ft_body:
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l T_req,r6             ; r6 = the waveform request: +0 key word 0, +4 rekordbox id, +0xc its PWV3 object
    mov.l T_owner,r7           ; r7 = MYOWNER: +0 the rekordbox id, +4 key word 0 of the track MYLIST is (being) fetched for
    mov #0,r2                  ; absent, unless MYLIST says pending
    mov.l @r7,r3
    tst r3,r3
    bt ft_stock                ; MYLIST names no track
    mov.l @(4,r6),r4
    cmp/eq r3,r4
    bf ft_stock                ; another rekordbox id: another track's list
    mov.l @(4,r7),r3
    mov.l @r6,r4
    cmp/eq r3,r4
    bf ft_stock                ; the same id from another source (player / slot / type): another track's list
    mov.l T_mylist,r0
    mov.l @r0+,r3
    tst r3,r3
    bf ft_pub
    bra ft_stock
    mov #-1,r2                 ; count 0: this track's fetch is running -> pending
ft_pub:
    mov #32,r4
    cmp/hi r4,r3
    bt ft_stock                ; (a count above 32 is no list)
ft_m:
    mov.l @(4,r0),r4
    cmp/eq r5,r4
    bt ft_hit
    dt r3
    bf/s ft_m
    add #16,r0
ft_stock:'''
_FT_NEW_HEAD = f'''ft_body:
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l T_req,r6             ; r6 = the waveform request: +0 key word 0, +4 rekordbox id, +0xc its PWV3 object
    mov.l T_mylist,r7          ; r7 = MYLIST (linklayout.py: the D group and the O group)
    mov #0,r2                  ; absent, unless this track's group says pending
    ; the tag's group (the MK2's separate messages): PWV4 / PWV6 = the O group (the deck's 0x4b3 overview
    ; request: state +0x54, owner +0x58), every other tag = the D group (the 0x433 detail colour: state +0x00, owner +0x48)
    mov.l K_pwv4,r1
    cmp/eq r1,r5
    bt ft_og
    mov.l K_pwv6,r1
    cmp/eq r1,r5
    bt ft_og
    mov r7,r8                  ; D: state = the list's count word (MYLIST+0)
    mov r7,r3
    bra ft_grp
    add #{D_OWNER - MYLIST},r3
ft_og:
    mov r7,r8
    add #{O_STATE - MYLIST},r8
    mov r7,r3
    add #{O_OWNER - MYLIST},r3
ft_grp:
    mov.l @r3,r4               ; the group's owner: +0 the rekordbox id, +4 key word 0
    tst r4,r4
    bt ft_stock                ; the group names no track
    mov.l @(4,r6),r1
    cmp/eq r4,r1
    bf ft_stock                ; another rekordbox id: another track's tags
    mov.l @(4,r3),r4
    mov.l @r6,r1
    cmp/eq r4,r1
    bf ft_stock                ; the same id from another source (player / slot / type): another track's tags
    mov.l @r8,r3               ; the group's state = its entry count to scan (0 claimed, 4 published)
    tst r3,r3
    bf ft_pub
    bra ft_stock
    mov #-1,r2                 ; claimed: this track's fetch is running -> pending
ft_pub:
    mov #32,r4
    cmp/hi r4,r3
    bt ft_stock                ; (a state above 32 is no list)
    mov r7,r0
    add #4,r0                  ; the entries
ft_m:
    mov.l @(4,r0),r4
    cmp/eq r5,r4
    bt ft_hit
    dt r3
    bf/s ft_m
    add #16,r0
    ; published without this tag: a colour change for exactly this tag's mode outstanding (wf_retrig fired its 0x1000 for
    ; this track and the waveform task has not decided it yet: DREQ = (key, mode), not SETTLED) -> pending, not absent.
    ; PWV5 = mode 3, PWV7 = mode 4; the O group has no pending rule (o3 falls back to the RGB overview meanwhile)
    mov #3,r3
    mov.l K_pwv5,r1
    cmp/eq r1,r5
    bt ft_dq
    mov #4,r3
    mov.l K_pwv7,r1
    cmp/eq r1,r5
    bf ft_stock
ft_dq:
    mov r7,r0
    add #{DREQ - MYLIST},r0
    mov.l @(8,r0),r1
    cmp/eq r3,r1               ; DREQ mode (SETTLED = 0x100 set: decided, never equal)
    bf ft_stock
    mov.l @r0,r1
    mov.l @(4,r6),r4
    cmp/eq r4,r1
    bf ft_stock
    mov.l @(4,r0),r1
    mov.l @r6,r4
    cmp/eq r4,r1
    bf ft_stock
    mov #-1,r2
ft_stock:'''
_FT_OLD_LITS = '''K_pwv5:
    .long 0x35565750
T_owner:'''
_FT_NEW_LITS = '''K_pwv5:
    .long 0x35565750
K_pwv4:
    .long 0x34565750
K_pwv6:
    .long 0x36565750
K_pwv7:
    .long 0x37565750
T_owner:'''
asm_help_old = f"""
tagok:
    mov.l @(8,r0),r3           ; bytes present (the list entry's size)
    mov.l @(12,r0),r4          ; the tag
    mov.l K_ramlo,r1
    cmp/hs r1,r4
    bf tk_no
    mov.l K_ramhi,r1
    cmp/hs r1,r4
    bt tk_no
    mov #3,r1
    tst r1,r4
    bf tk_no                   ; (the head is read in words: a tag at an odd address is no tag, not an address error)
    mov.l K_max,r1
    cmp/hs r1,r3
    bt tk_no                   ; TAG_MAX or more present: no tag
    mov #20,r1
    cmp/hs r1,r3
    bf tk_no                   ; under 20 bytes: no head up to the entry count
    mov.l @r4,r1
    cmp/eq r5,r1
    bf tk_no                   ; fourcc (MK2)
    mov.l @(4,r4),r1
    swap.b r1,r1
    swap.w r1,r1
    swap.b r1,r1               ; header length (BE)
    mov.l @(8,r4),r7
    swap.b r7,r7
    swap.w r7,r7
    swap.b r7,r7               ; tag length (BE)
    mov #20,r2
    cmp/hs r2,r1
    bf tk_no                   ; the header holds the entry count
    cmp/hs r1,r3
    bf tk_no                   ; the header lies in the bytes present
    cmp/hi r1,r7
    bf tk_no                   ; header length < tag length (MK2)
    mov.l K_lenmax,r2
    cmp/hs r2,r7
    bt tk_no                   ; tag length under 16 MB (no overflow in the entry fit below)
    mov.l @(12,r4),r2
    swap.b r2,r2
    swap.w r2,r2
    swap.b r2,r2
    extu.w r2,r2               ; entry bytes: the BE u16 at +0xe, as the MK2 reads it
    cmp/eq r6,r2
    bf tk_no                   ; the size the caller reads
    mov.l @(16,r4),r2
    swap.b r2,r2
    swap.w r2,r2
    swap.b r2,r2               ; entry count (BE)
    tst r2,r2
    bt tk_no                   ; count != 0 (MK2)
    mov r7,r0
    sub r1,r0                  ; payload = tag length - header length
    cmp/hi r0,r2
    bt tk_no                   ; count > payload: cannot fit
    mul.l r6,r2
    sts macl,r6
    cmp/hi r0,r6
    bt tk_no                   ; count x entry bytes <= payload (MK2's entry fit)
    rts
    mov r4,r0
tk_no:
    rts
    mov #0,r0
ft_body:
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l T_req,r6             ; r6 = the waveform request: +0 key word 0, +4 rekordbox id, +0xc its PWV3 object
    mov.l T_owner,r7           ; r7 = MYOWNER: +0 the rekordbox id, +4 key word 0 of the track MYLIST is (being) fetched for
    mov #0,r2                  ; absent, unless MYLIST says pending
    mov.l @r7,r3
    tst r3,r3
    bt ft_stock                ; MYLIST names no track
    mov.l @(4,r6),r4
    cmp/eq r3,r4
    bf ft_stock                ; another rekordbox id: another track's list
    mov.l @(4,r7),r3
    mov.l @r6,r4
    cmp/eq r3,r4
    bf ft_stock                ; the same id from another source (player / slot / type): another track's list
    mov.l T_mylist,r0
    mov.l @r0+,r3
    tst r3,r3
    bf ft_pub
    bra ft_stock
    mov #-1,r2                 ; count 0: this track's fetch is running -> pending
ft_pub:
    mov #32,r4
    cmp/hi r4,r3
    bt ft_stock                ; (a count above 32 is no list)
ft_m:
    mov.l @(4,r0),r4
    cmp/eq r5,r4
    bt ft_hit
    dt r3
    bf/s ft_m
    add #16,r0
ft_stock:
    mov.b @r6,r0               ; the stock list only for a request from this player's own media (key byte 0 = player 0)
    tst r0,r0
    bf ft_none
    mov.l T_ctxp,r0
    mov.l @r0,r0
    mov.l T_ramlo,r4
    cmp/hs r4,r0
    bf ft_none
    mov.l T_ramhi,r4
    cmp/hs r4,r0
    bt ft_none
    mov #3,r4
    tst r4,r0
    bf ft_none
    mov.l T_listoff,r3
    add r3,r0
    mov.l @r0+,r3
    mov #32,r4
    cmp/hi r4,r3
    bt ft_none
    ; the stock list names no track: it is this request's only when its PWV5 has the request's column count (the PWV3
    ; object's, WF_REQ+0xc) give or take NEAR -- rekordbox writes PWV5 = PWV3 or PWV3 + 1 entries.  No PWV5, a PWV5 without
    ; a readable count or one further off: another track's parse, or no proof -> not read
    mov.l @(12,r6),r7          ; the request's PWV3 object
    mov.l T_ramlo,r4
    cmp/hs r4,r7
    bf ft_none
    mov.l T_ramhi,r4
    cmp/hs r4,r7
    bt ft_none
    mov #3,r4
    tst r4,r7
    bf ft_none
    mov.l @r7,r7               ; its column count
    mov r0,r6                  ; r6 walks the list for its PWV5, r4 counts down
    mov r3,r4
ft_p:
    tst r4,r4
    bt ft_none                 ; no PWV5 in the list: no proof
    mov.l @(4,r6),r1
    mov.l K_pwv5,r8
    cmp/eq r8,r1
    bt ft_p5
    add #-1,r4
    bra ft_p
    add #16,r6
ft_p5:
    mov.l @(8,r6),r1
    mov #20,r8
    cmp/hs r8,r1
    bf ft_none                 ; no count in the bytes present
    mov.l @(12,r6),r1
    mov.l T_ramlo,r8
    cmp/hs r8,r1
    bf ft_none
    mov.l T_ramhi,r8
    cmp/hs r8,r1
    bt ft_none
    mov #3,r8
    tst r8,r1
    bf ft_none
    mov.l @(16,r1),r1
    swap.b r1,r1
    swap.w r1,r1
    swap.b r1,r1               ; its entry count (BE)
    sub r7,r1
    add #{NEAR},r1
    mov #{2 * NEAR + 1},r8
    cmp/hs r8,r1
    bt ft_none                 ; more than NEAR off the request's count: another track's parse
ft_s:
    tst r3,r3
    bt ft_none
    mov.l @(4,r0),r4
    cmp/eq r5,r4
    bt ft_hit
    add #-1,r3
    bra ft_s
    add #16,r0
ft_hit:
    mov.l @r15+,r8
    mov.l @r15+,r7
    rts
    mov.l @r15+,r6
ft_none:
    mov r2,r0
    mov.l @r15+,r8
    mov.l @r15+,r7
    rts
    mov.l @r15+,r6
.align 4
K_ramlo:
T_ramlo:
    .long 0x08000000
K_ramhi:
T_ramhi:
    .long 0x0ff00000
K_max:
    .long {TAG_MAX:#x}
K_lenmax:
    .long 0x01000000
K_pwv5:
    .long 0x35565750
T_owner:
    .long {MYOWNER:#x}
T_req:
    .long {WF_REQ:#x}
T_mylist:
    .long {MYLIST:#x}
T_ctxp:
    .long {CTX_PTR:#x}
T_listoff:
    .long {EXTLIST:#x}
"""
# LINK_SEPMSG=1 (linklayout.py): the LINK colour tags come in two groups, each filled by its own
# waveform-task message as on the XDJ-1000MK2 (D: the 0x433 detail colour, PWV5 / PWV7; O: the deck's 0x4b3 request,
# PWV4 / PWV6), each with its own owner (the whole track key) and state.  findtag routes the tag to its group and keeps
# every rule above per group (owner = this request's key, claimed = pending, published = the entries, then the stock list
# for own media); in addition a published group without the tag answers pending while a colour change for exactly that mode is
# outstanding (DREQ, see linklayout.py), so a WAVEFORM COLOR change on the loaded track shows blank, not the fallback,
# until the waveform task has fetched it.  LINK_SEPMSG=0: the one-list findtag above, byte for byte.
asm_help = asm_help_old
if LL.sepmsg():
    assert asm_help_old.count(_FT_OLD_HEAD) == 1 and asm_help_old.count(_FT_OLD_LITS) == 1
    asm_help = asm_help_old.replace(_FT_OLD_HEAD, _FT_NEW_HEAD).replace(_FT_OLD_LITS, _FT_NEW_LITS)
ah = Asm(HELP); ah.src(asm_help); hb = ah.assemble()
assert ah.labels['tagok'] == TAGOK
assert BAND3 + len(b3) <= HELP and HELP + len(hb) <= FINDTAG, ("helper block", len(b3), len(hb))
assert set(img[HELP - B:HELP + len(hb) - B]) == {0xff}, "helper block area not free"
img[HELP - B:HELP - B + len(hb)] = hb
print(f"helpers {len(hb)} bytes at {HELP:#x} (tagok {TAGOK:#x}, findtag body {ah.labels['ft_body']:#x})")
af = Asm(FINDTAG); af.src(asm_find); ft = bytearray(af.assemble())
struct.pack_into('<I', ft, af.labels['T_body'] - FINDTAG, ah.labels['ft_body'])
assert ft[:2] == b'\xff\xe2', "findtag's first word must stay mov #-1,r2 (check_combined.py)"
assert BAND3 + len(b3) <= FINDTAG, "band3 cave runs into findtag"
assert FINDTAG + len(ft) <= BAND3_END, len(ft)
assert set(img[FINDTAG - B:FINDTAG + len(ft) - B]) == {0xff}, "findtag area not free"
img[FINDTAG - B:FINDTAG - B + len(ft)] = ft
print(f"findtag {len(ft)} bytes at {FINDTAG:#x}")

# ---- reqstale: is the waveform request on screen still another track than the one on the deck?  The stock switches
# the deck's track key (DECK_KEY) the moment a track is loaded -- title and cue markers follow it -- but builds the new
# waveform request only once that track's data is in (FUN_08dc7c1a, which then copies DECK_KEY into WF_REQ+0/+4).  In
# between, a colour overview drawn from the request (cached for it) would be the previous track's.  The MK2 cannot show
# that: its overview is built from the request, and its FUN_09543a1a only reports a request for the deck's own track
# (black until it is built).  Same rule here: r0 = 1 (paint black) while WF_REQ+0/+4 != DECK_KEY+0/+4, else 0.  A reload
# of the same track keeps its key, so it is never blacked out; nothing needs to time out.  Uses r0, r1, r3.
asm_rs = f"""
reqstale:
    mov.l S_deck,r3
    mov.l S_req,r1
    mov.l @r3,r0
    mov.l @r1,r1
    cmp/eq r0,r1
    bf rs_yes
    mov.l @(4,r3),r0
    mov.l S_req,r1
    mov.l @(4,r1),r1
    cmp/eq r0,r1
    bf rs_yes
    rts
    mov #0,r0
rs_yes:
    rts
    mov #1,r0
.align 4
S_deck:
    .long {DECK_KEY:#x}
S_req:
    .long {WF_REQ:#x}
"""
ar = Asm(REQSTALE); ar.src(asm_rs); rs = ar.assemble()
assert FINDTAG + len(ft) <= REQSTALE and REQSTALE + len(rs) <= BAND3_END, (len(ft), len(rs))
assert set(img[REQSTALE - B:REQSTALE + len(rs) - B]) == {0xff}, "reqstale area not free"
img[REQSTALE - B:REQSTALE - B + len(rs)] = rs
print(f"reqstale {len(rs)} bytes at {REQSTALE:#x}")
assert CODE + len(code) <= 0x080fc300, 'detail cave must stay below the toggle area'
assert CODE + len(code) <= CAVE_END
assert set(img[CC - B:CC - B + 0x40]) == {0xff}, "request cache state area not free"
img[CODE - B:CODE - B + len(code)] = code
img[CAVE - B:CAVE - B + 0x20] = bytes(0x20)              # scratch variables, start zeroed
struct.pack_into('<I', img, TRKCOLP - B, DEVSET_COLOR)   # the track's colour = this player's own byte until a LINK load
img[TRKCOL - B] = 1                                      # (BLUE; read only once the latch pointed TRKCOLP here)
struct.pack_into('<I', img, REFRESH_PTR - B, REFRESH)
img[CC - B:CC - B + 0x20] = bytes(0x20)                  # detail/PERFORM request cache: empty

# detour: the palette literal now points at the cave; jmp there with r8 shifted in the delay slot
struct.pack_into('<I', img, LIT_PAL - B, a.labels['rgb_detail'])
struct.pack_into('<HH', img, HOOK - B, 0x442b, 0x4800)          # jmp @r4 ; shll r8

# ---- the MK2's blue background. The blue detail waveform is the stock 55-row
# loop (BLUE mode and every fallback). Its rows above the column's height are coloured with the RGB packer FUN_08db6cd4: a
# flag-8 row (-80, 97, 0), a flag-16 row (49, 48, 49), any other row black (0, 0, 0). The MK2's twin loop (FUN_095345da,
# 0x09534c08) is the same but for that last call: (0, 55 - row, 110 - 2 * row), a blue gradient brightest at the centre
# line (row 0) and black at the top; its palette 0x13bcad7c equals the 700's 0x0e736150 (0x09f1 .. 0xcf3f). r13 counts
# 55 - row in the 700 loop, so the call becomes (0, r13, 2 * r13), and its FPSCR tail is the flag-16 branch's (same code).
BG_CALL = 0x08dc3bde
assert [u16(BG_CALL + 2 * i) for i in range(9)] == [0xe400, 0xd171, 0x6643, 0x410b, 0x6543, 0x026a, 0x2c01, 0x22b9, 0x426a]
assert [u16(0x08dc3bd4 + 2 * i) for i in range(5)] == [0x026a, 0x2c01, 0x22b9, 0xa009, 0x426a]   # the flag-16 tail
assert u16(0x08dc3b94) == 0xed37 and u16(0x08dc3bf0) == 0x4d10 and u32(0x08dc3da8) == 0x08db6cd4  # mov #55,r13 / dt r13
# MONO: the call pack(0, k, 2k) is a lookup in GRAD14, a 14-entry table of exactly the packer's
# results.  The packer FUN_08db6cd4 is integer-only (no FPU instruction; its 19 instructions asserted stock below) and
# packs ((r & 255) >> 3) << 11 | ((g & 255) >> 2) << 5 | (b & 255) >> 3, so pack(0, k, 2k) = (k >> 2) << 5 | (k >> 2): a
# function of k >> 2 alone, k = 55 - row in 1..55 -> j = 0..13.  The table sits right behind the cave code (s04's own
# area), initialised to the stock packer's values; the Tweaks MONO stage (Combined s15h, build_mono.py) rewrites it at run
# time for a base colour other than BLUE (DEFAULT) - never at build time.  The lookup branches into the same flag-16
# FPSCR tail as before (sts fpscr / mov.w r0,@r12 / and r11 / lds): the packer touched no FPSCR bit, so the row's value,
# FPSCR, r12 and the loop registers after the tail are the packer call's exactly (verify_blue.py runs both side by side).
# r0 / r1 are free here (the packer call this replaces clobbered r0..r7; every later path reloads them).
PACKER = 0x08db6cd4
PACKER_HW = [0x625c, 0x6763, 0x614c, 0xe4fd, 0x4221, 0xe60b, 0x414c, 0x4221, 0x601c, 0xe105, 0x652c, 0x406c, 0x451c,
             0x305c, 0x657c, 0x454c, 0x655c, 0x000b, 0x305c]    # extu.b / shar / shad / add ... rts; add r5,r0
assert [u16(PACKER + 2 * i) for i in range(len(PACKER_HW))] == PACKER_HW, \
    "the RGB packer FUN_08db6cd4 (integer-only, 19 instructions) is not stock"


def pack565(r, g, b):          # FUN_08db6cd4 (asserted stock above) in Python
    return ((r & 255) >> 3) << 11 | ((g & 255) >> 2) << 5 | (b & 255) >> 3


GRAD14_N = 14
GRAD14_VALUES = [pack565(0, 4 * j, 8 * j) for j in range(GRAD14_N)]
assert all(pack565(0, k, 2 * k) == GRAD14_VALUES[k >> 2] for k in range(56)), "pack(0, k, 2k) depends on k >> 2 only"
assert GRAD14_VALUES[13] == 0x01ad == pack565(0, 55, 110), "row 0 = the MK2 screen's 0x01ad"
GRAD14 = (CODE + len(code) + 3) & ~3                     # s04's own area: right behind the cave code
assert GRAD14 + 2 * GRAD14_N <= 0x080fc300 and GRAD14 + 2 * GRAD14_N <= CAVE_END, hex(GRAD14)
assert set(img[GRAD14 - B:GRAD14 + 2 * GRAD14_N - B]) == {0xff}, "GRAD14 area not free"
img[GRAD14 - B:GRAD14 + 2 * GRAD14_N - B] = struct.pack('<14H', *GRAD14_VALUES)
BG_LIT = BG_CALL + 0xe                                   # the patch's own literal (4-aligned, inside its 9 halfwords)
assert BG_LIT == DBG_LIT, "blue_fast reads GRAD14 through this literal"
assert BG_LIT % 4 == 0 and ((BG_CALL + 6) & ~3) + 4 + 4 * 1 == BG_LIT
struct.pack_into('<7HI', img, BG_CALL - B,
                 0x60d3,        # mov r13,r0         k = 55 - row (1..55)
                 0x4009,        # shlr2 r0           j = k >> 2 (0..13)
                 0x300c,        # add r0,r0          2 * j
                 0xd101,        # mov.l @(1,pc),r1   GRAD14 (the literal at +0xe)
                 0x001d,        # mov.w @(r0,r1),r0  GRAD14[j] = pack(0, k, 2k)
                 0xaff4,        # bra 0x08dc3bd4     the flag-16 branch's FPSCR tail (stores r0 at @r12), then the loop
                 0x0009,        # nop
                 GRAD14)        # .long GRAD14
assert u16(BG_CALL + 0xa) == 0xaff4 and BG_CALL + 0xa + 4 + 2 * (0xff4 - 0x1000) == 0x08dc3bd4

if os.environ.get('RGB_LABELS'):     # (the low cave's labels and the shared body's)
    for lab, keys in ((a.labels, ('rgb_detail', 'd_finish', 'd_cfg', 'cc_refresh', 'band7_refresh')),
                      (abody.labels, ('rgb_body', 'rgb_b3fb', 'rb_main', 'finish', 'fs1', 'cc_new', 'cc_ready', 'cc_use',
                                      'draw_rgb'))):
        for k, v in sorted(lab.items(), key=lambda kv: kv[1]):
            if k in keys: print(f'  {v:#x} {k}')

open(sys.argv[2], 'wb').write(img)
# the stage's addresses for later checks and for humans; the
# verifiers do not read this file (they find the body and the configs from the fixed entries and findtag's marker)
json.dump({'stage': 'build_rgb.py', 'RGB_BODY': RGB_BODY, 'RGB_BODY_END': RGB_BODY + len(body),
           'rgb_b3fb': abody.labels['rgb_b3fb'], 'rgb_detail': a.labels['rgb_detail'], 'd_cfg': a.labels['d_cfg'],
           'd_finish': a.labels['d_finish'], 'cc_refresh': a.labels['cc_refresh'], 'band7_refresh': a.labels['band7_refresh'],
           # GRAD14 right behind the code, inside the used extent (s04's claim)
           'CAVE': CAVE, 'CAVE_END': CAVE_END, 'CAVE_END_USED': GRAD14 + 2 * GRAD14_N, 'REFRESH_PTR': REFRESH_PTR,
           'GRAD14': GRAD14, 'GRAD14_N': GRAD14_N, 'BG_CALL': BG_CALL, 'BG_LIT': BG_LIT,
           'TRKCOLP': TRKCOLP, 'BUF5': BUF5, 'ROOM5': ROOM5, 'BUF7': BUF7, 'ROOM7': ROOM7,
           # LINK_C1: BUF2EX is no LINK slot (inside this room); ROOM7_TOP = the LINK PWV6 slot
           **({'C1': 1, 'ROOM7_TOP': LAY['ROOM7_TOP']} if LAY['C1'] else {'BUF2EX': BUF2EX}),
           'MYLIST': MYLIST, 'MYGEN': MYGEN, 'CC': CC, 'CC7': CC7, 'BAND3': BAND3, 'BAND3_END': BAND3_END,
           'BAND3_USED_END': BAND3 + len(b3), 'BL_cfgsave': ab.labels['BL_cfgsave'], 'HELP': HELP, 'FINDTAG': FINDTAG,
           'RAMPTAB': RAMPTAB, 'RAMP_N': RAMP_N, 'blue_fast': BLUE_FAST, 'BLUE_FAST_END': BLUE_FAST + len(blue),
           'BLUE_ROWS': BLUE_ROWS,
           'REQSTALE': REQSTALE}, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"cave code {len(code)} bytes at {CODE:#x}..{CODE + len(code):#x} (entry + finish + config + refresh; {CAVE_END - CODE - len(code):#x} B reserve to {CAVE_END:#x})")
print("sha256", hashlib.sha256(img).hexdigest())
