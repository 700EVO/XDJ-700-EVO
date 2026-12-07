"""RGB overview waveform for the XDJ-700 (port of the XDJ-1000MK2 1.45 overview).

MK2 pipeline:
  raw PWV4 (1200 columns x 6 bytes, from the track's .EXT)
    -> FUN_094ec12c : 9-byte normalised entries (hue/brightness + two heights + palette index)
    -> FUN_094ebc4a : decimate 1200 -> 600 (max-height pick of 2), pack into 6-byte entries
                      [u16 outer colour][u16 inner colour][u16 heights]  and normalise quiet tracks
    -> FUN_095290f2 : 500 columns, column c uses entry floor(6c/5), bottom-aligned,
                      rows < inner = inner colour, rows < outer = outer colour.

The two conversion functions (and their pools) are one contiguous 0x7a6-byte block in the MK2 image that
only calls the compiler runtime (divide, memset, memcpy -- byte-identical in the 700 image) plus
malloc/free, so it is transplanted verbatim into the 700 cave and only those literals are re-pointed
(malloc/free -> bump-allocator shims over unused RAM).  This guarantees MK2-identical colours.

Hook: the 700 overview rasterizer FUN_08dbc230 ends with `FUN_08c2c984(handle)` (flush); the literal that
holds that address (0x08dbc5c8, loaded only there) is pointed at ov_wrap, which (RGB mode + valid PWV4)
repaints the 500 columns of the same bitmap in MK2 style and then tail-calls the real flush.

No blue flash on load (copies the MK2): the stock 700 overview FUN_08dbc230 draws the BLUE waveform from the mono
overview data (.DAT, ready early) while the colour data (PWV4, .EXT) arrives later, so in RGB mode the stock blue
would show until PWV4 is parsed.  The MK2's single overview rasterizer FUN_095290f2 memsets the bitmap black and in
RGB mode never touches the blue hue tables: black while the colour table is unbuilt, then RGB, and only genuinely
colour-less tracks (old rekordbox export, no PWV4) fall back to blue.  ov_wrap keeps a per-request tri-state (OVC+0xc):
 0 pending = clear the 500x34 overview area to BLACK: only while the LINK stage is fetching THIS track's tags (findtag -1:
             MYLIST names this request's track key, count 0) -- bounded while the fetch's dbserver waits return,
 1 rgb     = repaint from the cached OTAB,
 2 blue    = no usable PWV4 -> flush the stock blue (settled; taken again when MYGEN moves -- every fetch start and publish
             of the LINK stage --, reset when the request key changes).
Colour fallback (the stock XDJ-1000MK2's rules): "no usable PWV4" = absent, or refused by the MK2's own tag
checks (tagok in build_rgb.py: fourcc, header length < tag length, count != 0, count x 6 <= tag length - header length;
+ entry bytes 6, all entries present); the PWV4 goes to the MK2 converter as FUN_092cbf56 hands it: a fresh copy
{count, count x 6, 6, entries} in STAGE, more than 1200 entries resampled to 1200 by its nearest-index rule.
PWV5 is not looked at: the MK2 builds its overview from PWV4 alone (a "PWV5 with this request's count" fingerprint would make
the overview black for good, in every mode, when PWV5 is missing or of another count, or when PWV4 is not exactly 0x1c38 B
with header 0x18).  Which track the tags belong to is findtag's
job: MYLIST by its track key (MYOWNER), the stock list only with its PWV5 at the request's column count give or take 2
(rekordbox writes PWV5 = PWV3 + 1 for ~1 % of real tracks, which an exact fingerprint would draw black).
3Band (o3): PWV6 alone decides (the CDJ-3000: each view on its own data), through tagok, any count 1..1200 (a short one
zero-padded, entries past 1200 dropped, as the CDJ-3000), staged into a zeroed 1200-entry buffer (STAGE); all entries
zero = empty, as the CDJ-3000's parser; unusable -> the RGB path above (3Band -> RGB -> blue).
Known limitation, black for good (not colour-data cases): the deck's track has no waveform request (reqstale: the stock never
builds one, e.g. its not-ready path, in every mode incl. BLUE), and a request without a PWV3 object.
A null/garbage bitmap or out-of-range stride (geometry unknown, cannot clear) still flushes untouched.
BLUE mode takes the same path and paints the MK2's blue overview from the same table (its two blue ramps, see
BLUE_RAMP1 / 2 below); like RGB it is black while the table is unbuilt and the 700's stock blue when PWV4 is absent.

usage: build_overview.py <in app> <out app> <mk2 app>
"""
import sys, os, struct, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import linklayout as LL
SEPMSG = LL.sepmsg()

B = 0x08000000
src = open(sys.argv[1], 'rb').read()
mk2 = open(sys.argv[3], 'rb').read()
img = bytearray(src)


def u16(a, im=None): return struct.unpack_from('<H', im or img, a - B)[0]
def u32(a, im=None): return struct.unpack_from('<I', im or img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)


# ---- MK2 block to transplant
MK_LO, MK_HI = 0x094ebc4a, 0x094ec3f0
MK_LITS = {  # literal address inside the MK2 block -> (expected MK2 value, name)
    0x094ebdb8: (0x095a6c8c, 'memset'), 0x094ebdc4: (0x093829f4, 'malloc'), 0x094ec0fc: (0x095a4cb0, 'sdiv'),
    0x094ec178: (0x09382a9a, 'free'), 0x094ec17c: (0x093829f4, 'malloc'), 0x094ec3d8: (0x095a6c8c, 'memset'),
    0x094ec3e8: (0x095a6618, 'memcpy'), 0x094ec3ec: (0x095a4cb0, 'sdiv'),
}
R700 = {'memset': 0x08e1d954, 'memcpy': 0x08e1d2e0, 'sdiv': 0x08e1c094}

OV_CAVE = 0x080fd002                    # same alignment (mod 4) as MK_LO so pc-relative literals stay valid
OV_END = 0x080fe000                     # build_perform.py's scratch + cave start at 0x080fe000 (not 0x080fff00: the Beat Jump
                                        # arrows stage keeps pieces in the 0xff runs between the caves, so each stage checks its own area only)
SCRATCH = 0x09400000                    # unused RAM between the image end (0x091bd788) and BSS (0x09600000)
BAND3 = int(os.environ.get('RGB_BAND3', '0x080f8000'), 0)   # build_rgb.py's far cave (RGB_BAND3 moves it, see there)
FINDTAG = BAND3 + 0x1f00                 # shared tag lookup from build_rgb.py: MYLIST first (LINK), then the stock list
TAGOK = BAND3 + 0x1c00                   # build_rgb.py's tagok: the XDJ-1000MK2's tag checks, shared by every colour renderer
REQSTALE = BAND3 + 0x1f80                # build_rgb.py: r0 = 1 while the waveform request on screen is not the deck's
                                         # current track (WF_REQ+0/+4 != the deck key) -> the request is another track's:
                                         # black, as the MK2 does until its request is built.  Checked before both colour
                                         # paths build or paint anything (a rebuild from the old request would be the old track)
MYLIST = 0x094ff000                      # the LINK stage's tag list (build_link.py); every lookup here goes through findtag
MYGEN = MYLIST + 0x44                    # tag-list generation (build_rgb.py): a settled-blue overview is retaken when it moves
DEVSET_COLOR = 0x0a8be93a                # the stock per-device waveform-colour byte (see build_rgb.py)
TRKCOLP = 0x080fc008                     # the deck track's colour pointer (build_rgb.py TRKCOLP: -> DEVSET_COLOR
                                         # for own media, -> TRKCOL for a LINK track, set by build_link.py's load latch)
assert u32(TRKCOLP) == DEVSET_COLOR, "TRKCOLP missing: build the detail stage (build_rgb.py) with the current sources"
# Request-owned data, like the MK2 (see build_rgb.py): the PWV4 -> overview table is converted ONCE per waveform request
# (key = request+8, PWV3 object, its column count) and kept in OTAB; later frames only rasterize from it.  The stock tag list
# is read only when the key changes -- the stock code clears/rebuilds it while the previous request is still drawn.
MONO_BUF = 0x0ba3bfec                    # stock mono-overview buffer FUN_08dbc230 draws from (bitmap-synced, stable per track)
OVC = 0x080fff40                         # +0 request+8, +4 PWV3 object, +8 count, +0xc state (1 = table cached)
OTAB = 0x09520000                        # converted table: 600 entries x 6 bytes
TABLEN = 3600
MEMCPY = 0x08e1d2e0
MEMSET = 0x08e1d954                      # stock memset(dst, value, n)
STAGE = SCRATCH + 0x10000                # the staging (7200 B) in the overview scratch, clear of the converter's bump allocations
                                         # from SCRATCH (its table + temporary entries, ~14 KB): o3's 1200-entry PWV6 (3600 B) and
                                         # the PWV4 handed to the converter (up to 1200 x 6 B), as the
                                         # MK2's FUN_092cbf56 copies it out of the reply; used within one call only
assert STAGE + 7200 <= 0x09420000, 'the staging must stay in the overview scratch, below BUF5 (build_rgb.py)'
LIT_FLUSH = 0x08dbc5c8
WF_REQ = 0x0c0ce408                     # waveform request; +0xc -> PWV3 object, obj[0] = column count
FUN_FLUSH, FUN_GETBM = 0x08c2c984, 0x08c2c8e4
# 3Band overview (device byte 4): a self-contained path `o3` reached after the shared geometry checks.  It reads PWV6
# (3 B/col, 1200 cols, header len 0x14, data at +0x14), decimates 1200 -> 600 (max per band), scales each band to the
# 34-row overview height, caches that in BTAB6 (per request, like OTAB), and rasterizes 500 cols bottom-up with the
# same 8-entry band-mask palette as the detail/perform band3 cave.  Leaves the RGB/PWV4 path untouched.
OVC6 = 0x080fff20                        # band-overview request cache: +0 req+8, +4 obj, +8 count, +0xc state (1 = built)
BTAB6 = 0x09521000                       # 600 entries x 3 bytes (low,mid,high heights 0..34). moved
                                         # from 0x09590000, inside the PWV7 copy's room (BUF7 0x09540000: a 3-band track over
                                         # ~12 min overwrote it), to the free 4 KB between OTAB's end (0x09520e10) and the
                                         # phase meter canvases (0x09522000)
assert OTAB + 600 * 6 <= BTAB6 and BTAB6 + 600 * 3 <= 0x09522000
TAG6 = 0x36565750                        # 'PWV6' little-endian
COLOUR8 = [0x0000, 0xffff, 0xfd20, 0xff9a, 0x02bc, 0xd6ff, 0xb341, 0xf75a]  # index = low<<2 | mid<<1 | high
import os as _os
_SCALE46 = open(_os.path.join(HERE, '..', 'data', 'band_scale_256.bin'), 'rb').read()
SCALE34 = bytes(min(34, round(v * 34 / 46)) for v in _SCALE46)             # raw byte -> overview height 0..34
SCALE34_BYTES = ', '.join(str(v) for v in SCALE34)
COL8_WORDS = ', '.join(f'{c:#06x}' for c in COLOUR8)
# PWV6 comes from the LINK stage's dbserver fetch, for every track.

assert OV_CAVE % 4 == MK_LO % 4
assert set(img[OV_CAVE - B:OV_END - B]) == {0xff}, "overview cave not free"
assert u16(FINDTAG) == 0xe2ff, "findtag (build_rgb.py) missing: build the input with the current build_rgb.py"
assert u16(REQSTALE) != 0xffff, "reqstale (build_rgb.py) missing: build the input with the current build_rgb.py"
assert u16(TAGOK) == 0x5302, "tagok (build_rgb.py) missing: build the input with the current build_rgb.py"
assert u32(LIT_FLUSH) == FUN_FLUSH
assert MK_LO % 2 == 0

# ---- transplant the block
blk = bytearray(mk2[MK_LO - B:MK_HI - B])
for la, (val, name) in MK_LITS.items():
    assert u32(la, mk2) == val, (hex(la), hex(u32(la, mk2)))
cur = OV_CAVE + len(blk)


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= OV_END
    return a


# shims + wrapper (assembled after we know the block entry)
SHIM_BASE = alloc(0x40)
BUMP = alloc(4)
asm_shims = f"""
shim_alloc:
    mov.l L_bump,r1
    mov.l @r1,r0
    mov r0,r2
    add r4,r2
    add #31,r2
    mov #-32,r3
    and r3,r2
    mov.l r2,@r1
    rts
    nop
shim_free:
    rts
    nop
.align 4
L_bump:
    .long {BUMP:#x}
"""
a = Asm(SHIM_BASE); a.src(asm_shims); shim_code = a.assemble()
assert len(shim_code) <= 0x40
img[SHIM_BASE - B:SHIM_BASE - B + len(shim_code)] = shim_code
SHIM_ALLOC, SHIM_FREE = a.labels['shim_alloc'], a.labels['shim_free']

repl = {'memset': R700['memset'], 'memcpy': R700['memcpy'], 'sdiv': R700['sdiv'],
        'malloc': SHIM_ALLOC, 'free': SHIM_FREE}
for la, (val, name) in MK_LITS.items():
    struct.pack_into('<I', blk, la - MK_LO, repl[name])
img[OV_CAVE - B:OV_CAVE - B + len(blk)] = blk
CONV = OV_CAVE                                       # FUN_094ebc4a(obj*, out**)

# ---- the MK2's blue overview. The MK2 rasterizer FUN_095290f2 draws its
# blue overview from the same converted 6-byte entries as the RGB one (verified against an MK2 screenshot, Bermuda: equal
# but for the hot cue marker overlay), taking the two colours from two 8-entry blue ramps (literals 0x09529404 / 0x09529408,
# RAM copies of its data ROM) indexed by (entry byte 4 >> 1) & 7: outer rows ramp 1, inner rows ramp 2. The 700's stock
# blue overview (one colour per column from its own palette 0x0e7355e0) is drawn only when PWV4 is genuinely absent.
MK2_DATA = (0x095c0c84, 0x0960f24c, 0x13b96e0c)          # the MK2's data ROM, its end, its RAM copy


def mk2_ram_table(lit, n):
    a = u32(lit, mk2)
    assert MK2_DATA[2] <= a < MK2_DATA[2] + MK2_DATA[1] - MK2_DATA[0], hex(a)
    return [u16(a - MK2_DATA[2] + MK2_DATA[0] + 2 * i, mk2) for i in range(n)]


BLUE_RAMP1 = mk2_ram_table(0x09529404, 8)
BLUE_RAMP2 = mk2_ram_table(0x09529408, 8)
assert BLUE_RAMP1 == [0x0a4e, 0x0b11, 0x0377, 0x0c55, 0x5c95, 0x6c97, 0x6c97, 0x9d77], [hex(v) for v in BLUE_RAMP1]
assert BLUE_RAMP2 == [0x1313, 0x1417, 0x0c9f, 0x15dd, 0x7e1c, 0x961f, 0x961f, 0xd75f], [hex(v) for v in BLUE_RAMP2]
BLUE1 = alloc(16)
BLUE2 = alloc(16)
img[BLUE1 - B:BLUE1 - B + 16] = struct.pack('<8H', *BLUE_RAMP1)
img[BLUE2 - B:BLUE2 - B + 16] = struct.pack('<8H', *BLUE_RAMP2)

# ---- wrapper + rasterizer
WRAP = alloc(OV_END - ((cur + 3) & ~3))  # the rest of the cave (to 0x080fe000, build_perform.py's scratch) for the RGB rasterizer +
                                         # the 3Band o3 path + its tables: at most 0x800 B, checked at the write
asm = f"""
ov_wrap:
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    add #-32,r15
""" + ("""    ; the colour-change watcher wf_retrig (keeps every register but r0): a WAVEFORM COLOR change
    ; on the loaded track asks the waveform task for the new colour, as the XDJ-1000MK2 does at its pick / source change
    mov.l L_retrig,r1
    jsr @r1
    nop
""" if SEPMSG else "") + f"""    ; every mode takes this path: RGB (3) and 3Band (4), BLUE (anything else, as the stock reads the byte) the
    ; MK2's blue overview from the same converted table (colours from its two blue ramps, see ov_nb)
ov_go:
    mov r15,r1
    add #68,r1
    mov.l @(4,r1),r9
    mov.l @r1,r10
    shll r10
    mov.l L_ramlo,r4
    cmp/hs r4,r9
    bt ovb1
    bra ov_out
    nop
ovb1:
    mov.l L_ramhi,r4
    cmp/hs r4,r9
    bf ovb2
    bra ov_out
    nop
ovb2:
    mov.w L_minstr,r4
    cmp/hs r4,r10
    bt ovb3
    bra ov_out
    nop
ovb3:
    mov.w L_maxstr,r4
    cmp/hi r4,r10
    bf ovb4
    bra ov_out
    nop
ovb4:
    ; the deck holds another track than the waveform request (a load whose request the stock has not built yet --
    ; TRACK SEARCH, LINK, browse): black, before anything is built or painted.  The stock mono buffer moves to the new
    ; track during that gap and re-keys OVC, and a rebuild then would paint the previous track's request for a frame.
    mov.l L_stale,r1
    jsr @r1
    nop
    tst r0,r0
    bt ovb4m
    bra ov_black
    nop
ovb4m:
    mov.l L_mode,r0
    mov.l @r0,r0               ; TRKCOLP -> the deck track's colour byte
    mov.b @r0,r0
    cmp/eq #4,r0
    bf ovb4r
    bra o3_entry
    nop
ovb4r:
    mov.l L_req,r4
    mov.l @(12,r4),r5
    mov.l L_ramlo,r3
    cmp/hs r3,r5
    bt ovb5
    bra ov_black
    nop
ovb5:
    mov.l L_ramhi,r3
    cmp/hs r3,r5
    bf ovb6
    bra ov_black
    nop
ovb6:
    mov.l @(8,r4),r7
    mov.l @r5,r6
    mov.l L_ovc,r0
    mov.l @r0,r3
    cmp/eq r7,r3
    bf ov_new
    mov.l @(4,r0),r3
    cmp/eq r5,r3
    bf ov_new
    mov.l @(8,r0),r3
    cmp/eq r6,r3
    bf ov_new
    mov.l L_mono,r1
    mov.l @r1,r1
    mov.l @(16,r0),r2
    cmp/eq r2,r1
    bf ov_new
    bra ov_have
    nop
.align 2
L_minstr:
    .word 1000
L_maxstr:
    .word 4096
ov_new:
    mov.l r7,@r0
    mov.l r5,@(4,r0)
    mov.l r6,@(8,r0)
    mov.l L_mono,r1
    mov.l @r1,r1
    mov.l r1,@(16,r0)
    mov #0,r3
    mov.l r3,@(12,r0)
ov_attempt:
    ; the tag-list generation this decision is taken under, read BEFORE the lookup (as the detail's
    ; refresh does): a publish between the lookup and the settle below must retake it, not be stamped as seen
    mov.l L_gen,r1
    mov.l @r1,r1
    mov.l r1,@(4,r15)
    ; findtag (build_rgb.py): MYLIST first (LINK tags), then the stock list.  >0 entry, 0 absent, -1 nothing readable
    mov.l L_tag,r5
    mov.l L_find,r1
    jsr @r1
    nop
    cmp/pl r0
    bt ov_found
    tst r0,r0
    bf ovs_nolist
    bra ov_pwv4absent
    nop
ovs_nolist:
    bra ov_black
    nop
ov_found:
    ; the XDJ-1000MK2's PWV4 checks (tagok, build_rgb.py: fourcc, header length < tag length,
    ; count != 0, count x 6 <= tag length - header length; + entry bytes 6, the pointer in RAM).  An unusable PWV4 is no
    ; PWV4: the mono overview, settled (the MK2 paints its blue preview when it has no table).  PWV5 is not needed (the MK2
    ; never looks at it for the overview; findtag proves the list is this request's)
    mov #6,r6
    mov.l L_tagok,r1
    jsr @r1
    nop
    tst r0,r0
    bf ovs6
    bra ov_pwv4absent
    nop
ovs6:
    add r1,r0                   ; the entries
    sub r1,r3                   ; their bytes present
    mov r2,r7
    shll r7
    add r2,r7
    shll r7                     ; count x 6
    cmp/hs r7,r3
    bt ovs7
    bra ov_pwv4absent           ; not all of them present: the mono overview
    nop
ovs7:
    ; staged as the MK2's FUN_092cbf56 hands them over (a fresh copy, so the converter reads aligned entries whatever the
    ; header length): up to 1200 entries as they are; more are resampled to 1200 by its nearest-index rule (no real PWV4 has
    ; more than 1200)
    mov #75,r4
    shll2 r4
    shll2 r4                    ; 1200
    cmp/hi r4,r2
    bt ovs_rs
    mov.l r2,@(8,r15)           ; {{count, count x 6, ...}}
    mov.l r7,@(12,r15)
    mov.l L_stage,r4
    mov r0,r5
    mov r7,r6
    mov.l L_memcpy,r1
    jsr @r1
    nop
    bra ovs8
    nop
ovs_rs:
    ; entry i (0..1199) = entry floor((i x count + 600) / 1200), as FUN_092cbf56 (0x092cc22e..0x092cc298: q = 10 i count /
    ; 1200, idx = (q + 5) / 10): idx steps by count / 1200 with the remainder carried from 600
    mov #0,r11                  ; count / 1200 (by subtraction: count x 6 fits the bytes present, under 1 MB)
    mov r2,r12                  ; count % 1200
ovr_d:
    cmp/hs r4,r12
    bf ovr_c
    sub r4,r12
    bra ovr_d
    add #1,r11
ovr_c:
    mov r11,r5
    shll r11
    add r5,r11
    shll r11                    ; the whole-entry step in bytes
    mov.l L_stage,r1            ; dst
    mov r0,r13                  ; src: entry idx (0)
    mov #75,r3
    shll2 r3
    shll r3                     ; the remainder, from 600
    mov r4,r6                   ; 1200 entries
ovr_l:
    mov.b @r13,r0
    mov.b r0,@r1
    mov.b @(1,r13),r0
    mov.b r0,@(1,r1)
    mov.b @(2,r13),r0
    mov.b r0,@(2,r1)
    mov.b @(3,r13),r0
    mov.b r0,@(3,r1)
    mov.b @(4,r13),r0
    mov.b r0,@(4,r1)
    mov.b @(5,r13),r0
    mov.b r0,@(5,r1)
    add #6,r1
    add r11,r13
    add r12,r3
    cmp/hs r4,r3
    bf ovr_n
    sub r4,r3
    add #6,r13
ovr_n:
    dt r6
    bf ovr_l
    mov.l r4,@(8,r15)           ; {{1200, 7200, ...}}
    mov r4,r7
    shll r7
    add r4,r7
    shll r7
    mov.l r7,@(12,r15)
ovs8:
    mov #6,r1                   ; the MK2 converter's object {{count, bytes, entry bytes, entries}} (as FUN_092cbf56 makes it)
    mov.l r1,@(16,r15)
    mov.l L_stage,r1
    mov.l r1,@(20,r15)
ovs13:
    mov.l L_bump,r1
    mov.l L_scr,r2
    mov.l r2,@r1
    mov r15,r4
    add #8,r4
    mov r15,r5
    add #24,r5
    mov.l L_conv,r1
    jsr @r1
    nop
    tst r0,r0
    bt ovs14
    bra ov_pwv4absent
    nop
ovs14:
    mov.l @(24,r15),r8
    tst r8,r8
    bf ovs14b
    bra ov_pwv4absent
    nop
ovs14b:
    mov.l L_otab,r4
    mov r8,r5
    mov.l L_tablen,r6
    mov.l L_memcpy,r1
    jsr @r1
    nop
    mov.l L_ovc,r0
    mov #1,r3
    mov.l r3,@(12,r0)
    bra ovs_tab
    nop
ov_have:
    mov.l @(12,r0),r3
    mov #1,r4
    cmp/eq r4,r3
    bt ovh_built
    mov #2,r4
    cmp/eq r4,r3
    bf ovh_try
    mov.l L_gen,r3             ; settled blue stands until MYGEN moves on (a LINK track's tags arrived)
    mov.l @r3,r3
    mov.l @(20,r0),r4
    cmp/eq r3,r4
    bf ovh_try
    bra ov_out
    nop
ovh_try:
    bra ov_attempt
    nop
ovh_built:
    bra ovs_tab                ; built for this request (and the deck holds its track: checked at ovb4)
    nop
ovs_tab:
    mov.l L_otab,r8
ovs15:
    mov r10,r14
    mov #33,r0
    mul.l r0,r14
    sts macl,r14
    mov #0,r11
    mov #0,r12
    mov #0,r13
ov_col:
    mov r11,r0
    add r12,r0
    mov r0,r1
    shll r1
    add r0,r1
    shll r1
    add r8,r1
    mov.b @(5,r1),r0
    extu.b r0,r0
    and #252,r0
    mov.w L_205,r2
    mul.l r2,r0
    sts macl,r0
    shlr8 r0
    shlr2 r0
    tst r0,r0
    bf ov_o1
    mov #1,r0
ov_o1:
    mov #34,r2
    cmp/hi r2,r0
    bf ov_o2
    mov r2,r0
ov_o2:
    mov r0,r3
    mov.w @(4,r1),r0
    extu.w r0,r0
    shlr2 r0
    shlr2 r0
    and #63,r0
    shll2 r0
    mov.w L_205,r2
    mul.l r2,r0
    sts macl,r0
    shlr8 r0
    shlr2 r0
    cmp/hi r3,r0
    bf ov_i1
    mov r3,r0
ov_i1:
    mov r0,r2
ov_nb:
    mov.l L_mode,r0
    mov.l @r0,r0               ; TRKCOLP -> the deck track's colour byte
    mov.b @r0,r0
    cmp/eq #3,r0
    bt ov_rgbc
    cmp/eq #4,r0
    bt ov_rgbc                  ; (3Band falls back here: RGB)
    mov.b @(4,r1),r0            ; BLUE, as the MK2 FUN_095290f2: index = (byte 4 >> 1) & 7, outer = ramp 1, inner = ramp 2
    shlr r0
    and #7,r0
    add r0,r0
    mov.l L_blue1,r6
    mov.w @(r0,r6),r4
    mov.l L_blue2,r6
    bra ov_cols
    mov.w @(r0,r6),r5
ov_rgbc:
    mov.w @r1,r4
    mov r1,r6
    add #2,r6
    mov.w @r6,r5
ov_cols:
    mov r11,r0
    shll r0
    add r9,r0
    mov r0,r6
    add r14,r6
    mov #34,r7
    mov #0,r1
ov_row:
    cmp/hs r3,r1
    bt ov_zero
    cmp/hs r2,r1
    bt ov_outer
    mov.w r5,@r6
    bra ov_next
    nop
ov_outer:
    mov.w r4,@r6
    bra ov_next
    nop
ov_zero:
    mov #0,r0
    mov.w r0,@r6
ov_next:
    sub r10,r6
    add #1,r1
    dt r7
    bf ov_row
    add #1,r11
    add #1,r13
    mov r13,r0
    cmp/eq #5,r0
    bf ov_c2
    mov #0,r13
    add #1,r12
ov_c2:
    mov.w L_500,r0
    cmp/eq r0,r11
    bf ovs16
    bra ov_out
    nop
ovs16:
    bra ov_col
    nop
ov_pwv4absent:
    mov.l L_ovc,r0
    mov #2,r3
    mov.l r3,@(12,r0)
    mov.l @(4,r15),r3           ; MYGEN as it was before the lookup (ov_attempt)
    mov.l r3,@(20,r0)
    bra ov_out
    nop
ov_black:
    mov r9,r1
    mov #34,r3
obk_row:
    mov r1,r2
    mov.w L_500,r0
    extu.w r0,r4
obk_col:
    mov #0,r0
    mov.w r0,@r2
    add #2,r2
    dt r4
    bf obk_col
    add r10,r1
    dt r3
    bf obk_row
ov_out:
    add #32,r15
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r4
    lds.l @r15+,pr
    mov.l L_flush,r1
    jmp @r1
    nop
.align 4
L_mode:
    .long {TRKCOLP:#x}
L_blue1:
    .long {BLUE1:#x}
L_blue2:
    .long {BLUE2:#x}
L_find:
    .long {FINDTAG:#x}
L_gen:
    .long {MYGEN:#x}
L_stale:
    .long {REQSTALE:#x}
""" + ("""L_retrig:
    .long {WF_RETRIG:#x}
""".format(WF_RETRIG=LL.WF_RETRIG) if SEPMSG else "") + f"""L_ramlo:
    .long 0x08000000
L_ramhi:
    .long 0x0ff00000
L_tag:
    .long 0x34565750
L_ovc:
    .long {OVC:#x}
L_mono:
    .long {MONO_BUF:#x}
L_otab:
    .long {OTAB:#x}
L_tablen:
    .long {TABLEN}
L_memcpy:
    .long {MEMCPY:#x}
L_req:
    .long {WF_REQ:#x}
L_tagok:
    .long {TAGOK:#x}
L_bump:
    .long {BUMP:#x}
L_scr:
    .long {SCRATCH:#x}
L_stage:
    .long {STAGE:#x}
L_conv:
    .long {CONV:#x}
L_flush:
    .long {FUN_FLUSH:#x}
L_205:
    .word 205
L_500:
    .word 500
L_1200:
    .word 1200
o3_entry:
    mov.l O_req,r4
    mov.l @(12,r4),r5
    mov.l O_ramlo,r3
    cmp/hs r3,r5
    bt o3_a
    bra o3_flush
    nop
o3_a:
    mov.l O_ramhi,r3
    cmp/hs r3,r5
    bf o3_b
    bra o3_flush
    nop
o3_b:
    mov.l @(8,r4),r7
    mov.l @r5,r6
    mov.l O_ovc6,r0
    mov.l @(12,r0),r3
    mov #1,r4
    cmp/eq r4,r3
    bf o3_build
    mov.l @r0,r3
    cmp/eq r7,r3
    bf o3_build
    mov.l @(4,r0),r3
    cmp/eq r5,r3
    bf o3_build
    mov.l @(8,r0),r3
    cmp/eq r6,r3
    bf o3_build
o3_cached:                     ; built for this request (and the deck holds its track: checked at ovb4)
    bra o3_raster
    nop
o3_build:
    mov.l O_ovc6,r0
    mov.l r7,@r0
    mov.l r5,@(4,r0)
    mov.l r6,@(8,r0)
    mov #0,r3
    mov.l r3,@(12,r0)
    ; findtag (build_rgb.py): MYLIST first, then the stock list.
    ; Uses r0..r4; r5 keeps the tag for the check below.
    mov.l O_tag6,r5
    mov.l O_find,r1
    jsr @r1
    nop
    cmp/pl r0
    bt o3_found
    bra o3_flush
    nop
o3_found:
    ; PWV6 decides alone, as on the CDJ-3000 (each view on its own data): tagok (fourcc,
    ; header < tag length, count != 0, count x 3 fits, entry bytes 3); MYLIST names its track (findtag), so no
    ; "PWV7 with this request's count" fingerprint is needed -- a source with PWV6 but no PWV7 gets its 3-band overview
    mov #3,r6
    mov.l O_tagok,r1
    jsr @r1
    nop
    tst r0,r0
    bf o3_g
    bra o3_flush
    nop
o3_g:
    mov.l O_1200,r4
    cmp/hi r4,r2
    bf o3_h
    mov r4,r2                   ; entries past 1200 are dropped (CDJ-3000)
o3_h:
    add r1,r0                   ; the entries
    sub r1,r3                   ; their bytes present
    mov r2,r7
    shll r7
    add r2,r7                   ; n x 3
    cmp/hs r7,r3
    bt o3_z0
    bra o3_flush                ; not all present
    nop
o3_z0:
    ; all entries zero = empty, as the CDJ-3000's PWV6 parser (it stays "empty" until the first
    ; non-zero entry; the overview then falls back): the RGB path, not an all-black 3-band overview
    mov r0,r4
    mov r7,r6
o3_z:
    mov.b @r4+,r1
    tst r1,r1
    bf o3_i
    dt r6
    bf o3_z
    bra o3_flush
    nop
o3_i:
    mov.l r0,@(24,r15)
    mov.l r7,@(28,r15)
    mov.l O_stage,r4            ; 1200 entries, zeroed: a short PWV6 draws a flat tail (CDJ-3000)
    mov #0,r5
    mov.l O_3600,r6
    mov.l O_memset,r1
    jsr @r1
    nop
    mov.l O_stage,r4
    mov.l @(24,r15),r5
    mov.l @(28,r15),r6
    mov.l O_memcpy,r1
    jsr @r1
    nop
o3_build2:
    mov.l O_stage,r2
    mov.l O_btab6,r8
    mov.l O_scale,r11
    mov.l O_600,r10
    mov #0,r1
o3_bl:
    mov r1,r4
    shll r4
    mov r4,r0
    shll r0
    add r0,r4
    mov r2,r12
    add r4,r12
    mov.b @r12+,r6
    extu.b r6,r6
    mov.b @r12+,r7
    extu.b r7,r7
    mov.b @r12+,r3
    extu.b r3,r3
    mov.b @r12+,r4
    extu.b r4,r4
    cmp/hs r6,r4
    bf o3_m0
    mov r4,r6
o3_m0:
    mov.b @r12+,r4
    extu.b r4,r4
    cmp/hs r7,r4
    bf o3_m1
    mov r4,r7
o3_m1:
    mov.b @r12+,r4
    extu.b r4,r4
    cmp/hs r3,r4
    bf o3_m2
    mov r4,r3
o3_m2:
    mov r6,r0
    mov.b @(r0,r11),r6
    extu.b r6,r6
    mov r7,r0
    mov.b @(r0,r11),r7
    extu.b r7,r7
    mov r3,r0
    mov.b @(r0,r11),r3
    extu.b r3,r3
    add r6,r7
    add r7,r3
    mov #34,r0
    cmp/hi r0,r7
    bf o3_bok
    mov r0,r7
o3_bok:
    cmp/hi r0,r3
    bf o3_cok
    mov r0,r3
o3_cok:
    mov r1,r4
    mov r4,r0
    shll r4
    add r0,r4
    mov r8,r0
    add r4,r0
    mov.b r6,@r0
    add #1,r0
    mov.b r7,@r0
    add #1,r0
    mov.b r3,@r0
    add #1,r1
    cmp/eq r10,r1
    bf o3_bl
    mov.l O_ovc6,r0
    mov #1,r3
    mov.l r3,@(12,r0)
o3_raster:
    mov r15,r1
    add #68,r1
    mov.l @(4,r1),r0
    mov.l r0,@(8,r15)
    mov.l @r1,r0
    shll r0
    mov.l r0,@(12,r15)
    mov #33,r3
    mul.l r3,r0
    sts macl,r0
    mov.l r0,@(16,r15)
    mov.l O_btab6,r0
    mov.l r0,@r15
    mov #0,r11
    mov #0,r12
    mov #0,r13
o3_col:
    mov r11,r0
    add r12,r0
    mov r0,r1
    shll r1
    add r0,r1
    mov.l @r15,r0
    add r0,r1
    mov.b @r1+,r2
    extu.b r2,r2
    mov.b @r1+,r3
    extu.b r3,r3
    mov.b @r1+,r6
    extu.b r6,r6
    mov r11,r0
    shll r0
    mov.l @(8,r15),r1
    add r1,r0
    mov.l @(16,r15),r1
    add r1,r0
    mov r0,r4
    mov #0,r7
o3_row:
    cmp/hs r6,r7
    bt o3_bg
    cmp/hs r2,r7
    bf o3_blue
    cmp/hs r3,r7
    bf o3_amber
    mov.w O_white,r0
    bra o3_st
    nop
o3_blue:
    mov.w O_blue,r0
    bra o3_st
    nop
o3_amber:
    mov.w O_amber,r0
    bra o3_st
    nop
o3_bg:
    mov #0,r0
o3_st:
    mov.w r0,@r4
    mov.l @(12,r15),r1
    sub r1,r4
    add #1,r7
    mov #34,r1
    cmp/eq r1,r7
    bf o3_row
    add #1,r11
    add #1,r13
    mov #5,r0
    cmp/eq r0,r13
    bf o3_cx
    mov #0,r13
    add #1,r12
o3_cx:
    mov.l O_500,r0
    cmp/eq r0,r11
    bf o3_col
    bra ov_out
    nop
o3_flush:
    bra ovb4r
    nop
O_blue:
    .word 0x02bc
O_amber:
    .word 0xfd20
O_white:
    .word 0xffff
.align 4
O_req:
    .long {WF_REQ:#x}
O_ramlo:
    .long 0x08000000
O_ramhi:
    .long 0x0ff00000
O_ovc6:
    .long {OVC6:#x}
O_tag6:
    .long {TAG6:#x}
O_find:
    .long {FINDTAG:#x}
O_tagok:
    .long {TAGOK:#x}
O_stage:
    .long {STAGE:#x}
O_3600:
    .long 3600
O_memset:
    .long {MEMSET:#x}
O_memcpy:
    .long {MEMCPY:#x}
O_1200:
    .long 1200
O_600:
    .long 600
O_500:
    .long 500
O_btab6:
    .long {BTAB6:#x}
O_scale:
    .long O_scaletab
.align 4
O_scaletab:
    .byte {SCALE34_BYTES}
"""
a = Asm(WRAP); a.src(asm); code = a.assemble()
assert WRAP + len(code) <= OV_END and len(code) <= 0x800, len(code)
img[WRAP - B:WRAP - B + len(code)] = code

# ---- (LINK_SEPMSG=1) wf_retrig: the entry of the XDJ-1000MK2-style colour-change watcher, at a
# fixed address (ov_wrap calls it every overview frame, build_link.py's sync every pass).  The watcher itself (its rules:
# build_link.py, wf_body) lives in the LINK stage's low cave with the tag-list layout it serves; its address is the low
# cave header's word +8 (linklayout.WF_PTR).  Until a LINK stage wrote it (0xffffffff: padding) this entry returns at
# once.  Keeps every register but r0 and T.
WF_RETRIG = LL.WF_RETRIG
assert (WRAP + len(code) <= WF_RETRIG) if SEPMSG else True, ("the overview wrapper runs into wf_retrig", hex(WRAP + len(code)))
asm_rt = f"""
wf_retrig:
    mov.l X_ptr,r0
    mov.l @r0,r0               ; the watcher (build_link.py), or 0xffffffff
    cmp/eq #-1,r0
    bt x_ret
    jmp @r0                    ; (PR as the caller's: the watcher returns to it)
    nop
x_ret:
    rts
    nop
.align 4
X_ptr:
    .long {LL.WF_PTR:#x}
"""
RT_END = OV_END
if SEPMSG:
    art = Asm(WF_RETRIG); art.src(asm_rt); rtc = art.assemble()
    RT_END = WF_RETRIG + len(rtc)
    assert RT_END <= LL.WF_RETRIG_END <= OV_END, ("wf_retrig too big", len(rtc))
    assert set(img[WF_RETRIG - B:RT_END - B]) == {0xff}, "wf_retrig area not free"
    img[WF_RETRIG - B:RT_END - B] = rtc
    print(f"wf_retrig entry {len(rtc)} bytes at {WF_RETRIG:#x}..{RT_END:#x} (-> the watcher at *{LL.WF_PTR:#x})")
put32(BUMP, SCRATCH)
assert set(img[OVC - B:OVC - B + 0x20]) == {0xff}, "overview cache state area not free"
img[OVC - B:OVC - B + 0x20] = bytes(0x20)                # empty request cache
assert set(img[OVC6 - B:OVC6 - B + 0x20]) == {0xff}, "3Band overview cache state area not free"
img[OVC6 - B:OVC6 - B + 0x20] = bytes(0x20)              # empty 3Band request cache
put32(LIT_FLUSH, a.labels['ov_wrap'])
if os.environ.get('OV_LABELS'):
    for k,v in sorted(a.labels.items(), key=lambda kv: kv[1]): print(f'  {v:#x} {k}')

# the symbols Combined's ownership / RAM map checks read (names this script already has; no byte
# changes): the cave it used, its two request caches, the overview scratch with its staging, the two converted tables
import json
json.dump({'stage': 'build_overview.py', 'OV_CAVE': OV_CAVE, 'OV_END': OV_END,
           'CAVE_END_USED': RT_END if SEPMSG else WRAP + len(code),   # (through wf_retrig at its fixed 0x080fdf00)
           **({'WF_RETRIG': WF_RETRIG, 'WF_RETRIG_END': RT_END, 'WRAP_END': WRAP + len(code)} if SEPMSG else {}),
           'SHIM_BASE': SHIM_BASE, 'WRAP': WRAP, 'OVC': OVC, 'OVC6': OVC6,
           'SCRATCH': SCRATCH, 'SCRATCH_END': 0x09420000, 'STAGE': STAGE, 'STAGE_LEN': 7200,
           'OTAB': OTAB, 'OTAB_LEN': TABLEN, 'BTAB6': BTAB6, 'BTAB6_LEN': 1800,
           # the two blue ramps (the MONO stage rewrites them at run time for a base colour)
           'BLUE1': BLUE1, 'BLUE2': BLUE2},
          open(sys.argv[2] + '.syms.json', 'w'), indent=1)
open(sys.argv[2], 'wb').write(img)
print(f"overview: block {OV_CAVE:#x}+{len(blk):#x}, shims {SHIM_BASE:#x}, wrapper {WRAP:#x} ({len(code)} B), cave to {WRAP + len(code):#x}")
print("sha256", hashlib.sha256(img).hexdigest())
