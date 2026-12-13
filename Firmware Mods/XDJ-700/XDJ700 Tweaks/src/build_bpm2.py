"""XDJ-700 v1.15: BPM with two decimals in the info bar ("128.00"), switched on and off by a tap on the BPM readout.

Built on the output of Key Shift's stage 19b in the Combined chain (Tweaks stage 15 in the standalone chain). It needs the
syms of the QUANTIZE BEAT VALUE stage (its info-bar wrapper qb_info, whose x words it asserts unchanged; its settings
record field narrowed to byte 5 bits 3..4), the needle stage (whose create literal it wraps) and the instant doubles stage
(whose SYNC art it stores wide); in the Combined chain also the Filter screens (--s19: the BPM keypad strip over the info
bar), the Beat Jump arrows (--s03c: their touch region codes) and the FINE TEMPO stage (--tempo: its two VAR_BP words).

The two modes (WANT: the setting, APPLIED: what the screen shows)
-----------------------------------------------------------------
* OFF (0, the default: every existing settings record, the ROM default record and a settings reset decode to it): the
  exact stock bottom half. Every node record, touch table word and plane object immediate of the image is the stock one;
  SYNC / MASTER / the BPM frame are the stock 72 / 72 / 88 wide images, one decimal, the stock digits.
* ON (1): the overview row of the info bar 16 px to the left (the ruler, the loop icon and loop badge, the range badge,
  the overview's plane objects: waveform, marker surface with the hot cue letters, message layer, progress strips, tick
  row, position lines; touch rectangle #13; the needle line of stage 15b); SYNC 16 px and MASTER 8 px left, each 8 px
  wider (80x53 images, SYNC's left edge on the badges' new left edge, the 6 px gap kept, touch #11 / #12 with them); the
  BPM frame 16 px left and 16 px wider (104x53); the big digits 15 px left; the point node a 24x20 ".d" image (point +
  first decimal) at 743,98; the decimal node at 764 shows the second decimal. The row above the overview keeps its stock
  x in both modes: TRACK, the TIME key (touch #10), REMAIN, A.CUE, QUANTIZE (and stage 11's QUANTIZE BEAT VALUE x
  positions), the time digits, TEMPO / MT / the tempo sets and the tempo sign (the tempo drawer's absolute sign x bases
  496 / 516 match the stock nodes).
* The switch: a tap on the BPM box (OFF x 699..781, ON x 683..781, y 403..455; the stock has nothing there but the search
  keyboard's record, which it tests only while the keyboard is up) flips WANT and packs the flash settings record (byte 5
  bit 5, bp_pack at the head of the record chain; bp_unpack sets WANT at boot, 0 on a settings reset). It is taken on every
  screen that shows the info bar, never while the search keyboard is up (nor, in the Combined chain, while the Filter's
  BPM keypad strip covers the info bar); the region latch takes code REG while held (one switch per press, as the stock
  buttons). The GUI task's info-bar pass (bp_info) applies WANT != APPLIED in its next frame, without a reload:
  APPLIED = WANT, then the node boxes (+24 x, +28 x2 = x + w, as the constructor FUN_08d22082 builds them; the redraw flag
  +0x58 of the first kind-0x14 ancestor, as SetPosition) and the RAM copies of the node records (a rebuilt panel takes
  them), the two point nodes (box, record x / y / image, SetImage), the five touch table words (written through P1, each
  line pushed with ocbp, one synco: the dispatcher reads the P2 alias), and the six static plane objects moved with the
  stock mover FUN_08c2aa3a to (stock x + DX, stock y); a move the mover refuses stays pending and is retried every frame.
  A sentinel (node 57's box x is not the mode's) re-applies the nodes after a panel rebuild. Plane objects created later
  (the 8 overview create calls and the needle's: create literals wrapped by bp_create) get x + DX at creation, the two
  position lines moved every frame by the stock (move literal 0x08dbd720, bp_move) x + DX at every move.
* Images, served by an own entry in front of the image lookup chain (same ids): SYNC 898..901, MASTER 890..893 and the
  frames 375..377 are stored wide (made here from the input's art: per row a column map repeats 4-column blocks of the
  dithered fill, the bar rows in the middle of the glow bar, the other rows inside each border, clear of the label; the
  frames repeat one column after the left and before the right margin 8 times), with the instant doubles stage's SYNC art
  widened the same way. The entry asks the chain for the id and shows the stored image of the source it returns (the
  instant doubles art or the stock), so that stage still decides. In OFF it serves the stock image: the stored wide one,
  unpacked, with the two inserted column blocks of every row cut out again in place (a {a, b} pair per row and the block
  width; narrow(widen(x)) == x is asserted for all 15 images); the slot's tag says which image and which width it holds.
  The 20 ".d" images (10 white, 10 orange: the point and the small digit) are stored too (ON only). All are compressed
  (img_lz) and unpacked into one slot per class (SYNC, MASTER, frame, ".d"); after unpacking (and cutting) every 32-byte
  line is pushed out (ocbp) and synco'd before the tag is set: the 2D engine reads by DMA, the cache is copy-back. The
  narrow originals (the stock art of these 11 ids and the instant doubles stage's 4 images) are zero-filled.
* BPM x 100 (ON only): a post-pass behind stage 11's wrapper on the info-bar pool word 0x08dbd0f0. After the stock part
  (and the QUANTIZE BEAT VALUE part) ran, for the shown set (copy+0x4c: 3 = A, 1 / 2 = B) with B10 = copy+0x80 != -1:
  B100 = (P + 5000) / 10000 when the bpm100 word is valid and |B100 - 10 x B10| <= 5, else 10 x B10 (the whole-BPM
  state-4 path, the external-controller path and the debug overrides leave a P that fails the test: they show "x.x0").
  Digits as the stock: hundreds hidden when 0, tens hidden when hundreds and tens are 0; the point node = ".d" of the
  first decimal, the decimal node = the second decimal. B10 itself is unchanged (phase meter TYPE 2 reads it). In OFF the
  stock part's one-decimal digits stand.

For a later stage: the setting is the word bp.VAR_BP (0 OFF / 1 ON; valid from the boot record load on, before the GUI
starts; written by bp_unpack and the tap), what the screen shows bp.APPLIED. A stage that changes behaviour with the mode
(FINE TEMPO: the fine steps while ON, the stock steps while OFF) reads VAR_BP through a literal; its address is in this
stage's syms (Tweaks stage 17 is built after this one and takes them). A stage built before this one (Combined FINE
TEMPO, s15j) cannot read these syms: it leaves a 4-byte word per range block holding a placeholder (syms BP_POOL /
BP_PLACEHOLDER); --tempo <its syms> makes this stage write bp.VAR_BP into them (each asserted on the placeholder), syms
bp.CROSS['s15j'], and owners.py declares them as a CROSS of bp19 over s15j, like the s15b needle create literal.

usage: build_bpm2.py <in app> <out app> <in syms> <s11 syms> <s15b syms> <s15c syms> [--s19 <syms>] [--s03c <syms>]
                     [--tempo <FINE TEMPO syms>]
knob:  BP_LOCK=<frames> (default 0 = off): after a switch the tap is ignored for that many info-bar frames (debounce)
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
sys.path.append(os.path.join(HERE, '..', '..', 'lib'))          # the XDJ-700 folder's lib (shared img_lz)
from xdjtools import img_lz

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc                    # data ROM -> RAM offset
DIR = 0x08100000

# ------------------------------------------------------------------------------------------------ arguments
_opt = {}
_args = []
_a = sys.argv[1:]
while _a:
    if _a[0] in ('--s19', '--s03c', '--tempo'):
        _opt[_a[0]] = _a[1]
        _a = _a[2:]
    else:
        _args.append(_a.pop(0))
assert len(_args) == 6, __doc__
BP_LOCK = int(os.environ.get('BP_LOCK', '0'), 0)
assert 0 <= BP_LOCK <= 127, "BP_LOCK: 0..127 frames"

# ------------------------------------------------------------------------------------------------ stock addresses (700)
ACC, ACC_LIT = 0x08b29708, 0x08b29710           # image lookup: head mov.l @(1,pc),r0 / jmp @r0 / nop / nop + literal
ACC_HEAD = [0xd001, 0x402b, 0x0009, 0x0009]
INFO_POOL = 0x08dbd0f0                          # FUN_08dbced6's pool word of the info-bar part FUN_08db8864
INFO_FN = 0x08db8864
INFO_SCR = 0x0e73561c                           # the info bar's screen object pointer
GETNODE = 0x08db57b4                            # FUN_08db57b4(screen, index) -> node
SETIMG = 0x08db580a                             # FUN_08db580a(screen, index, image id)
COPY = 0x0c0e6b38                               # GUI snapshot copy 0x0c0e6af4 + 0x44: +8 box state, +60 BPM x 10
DBG = 0x0c0e6ad0                                # formatter debug words: +0 P = bpm100 x (tempo + 10000), +4 bpm100
BIG = {'A': 0x0e735214, 'B': 0x0e7351bc}        # digit tables (RAM copies of the data ROM): 11 image ids each
SMALL = {'A': 0x0e735240, 'B': 0x0e7351e8}
POINT = {'A': 463, 'B': 464}                    # the point images of nodes 53 / 60 (464 is also the tempo point's)
KEY = 0xf81f                                    # the colour key of the info-bar art
PANEL_TAB = 0x08e384ec                          # info-bar node table (109 RAM pointers), descriptor 0x08e38780
SET_BASE = {'A': 52, 'B': 59}                   # decimal, point, ones, tens, hundreds = base + 0..4
# the touch chain, the region latch, the UI state and the search keyboard
TOUCH_LIT, TOUCH_FN, REGION_VAR, UISTATE = 0x08d5278c, 0x08dd0128, 0x0c0e75bc, 0x0ba371d4
KBD_GETTER = 0x08db0f70                         # FUN_08db0f70: *(UISTATE + 0x48) != 0 = the search keyboard is up
KBD_OFF = 0x48
REG = 0x2b                                      # the region code while a tap on the BPM box is held
# the settings record
REC_PACK, REC_UNPACK, REC_BUF, REC_IDX = 0x08d69b92, 0x08d6a230, 0x0b707dd0, 0x0e7341ec
FPM = 0xffe7ffff
# the 2D plane objects: create FUN_08c2d510(r4 = &handle, r5 = params: +28 x, +32 y), move FUN_08c2aa3a(r4 = object, the
# caller's @r15 = x, @(4,r15) = y)
CREATE, MOVE = 0x08c2d510, 0x08c2aa3a
CREATE_HEAD = [0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x7fa8, 0xd667, 0x6e53, 0x6d43]   # pushes r12..r14 / pr, reads r4 / r5 only
MOVE_HEAD = [0x2fe6, 0x4f22, 0xd62d, 0x6262, 0x2228, 0x8f02, 0x6e43]
# the 8 create literals of the overview (each with one user) and the move literal of the two position lines
CREATE_LITS = [(0x08dba7c4, 0x08dba6fe), (0x08dbaaa4, 0x08dba8e8), (0x08dbbbd0, 0x08dbb986), (0x08dbbe2c, 0x08dbbcf0),
               (0x08dbc0e8, 0x08dbbfb0), (0x08dbd128, 0x08dbd086), (0x08dbd404, 0x08dbd29e), (0x08dbd910, 0x08dbd7b4)]
MOVE_LIT, MOVE_USERS = 0x08dbd720, [0x08dbd494, 0x08dbd660]

# ------------------------------------------------------------------------------------------------ the layout
DX = -16
# (node, data ROM record, x stock, x ON): the overview row -16 (ruler 26 / 27, range badge 29..32, loop icon 49, loop
# badge 50), SYNC -16, MASTER -8, frames -16, big digits -15. Every other info-bar node keeps its stock x (KEEP below
# names the row above the overview; verify_bpm2 G1 checks all 109)
MOVES = [
    (15, 0x8e38390, 642, 626), (16, 0x8e38378, 642, 626), (17, 0x8e38360, 642, 626), (18, 0x8e38348, 642, 626),
    (20, 0x8e38324, 715, 707), (21, 0x8e3830c, 715, 707), (22, 0x8e382f4, 715, 707), (23, 0x8e382dc, 715, 707),
    (26, 0x8e382a0, 116, 100), (27, 0x8e38288, 116, 100), (29, 0x8e38264, 642, 626), (30, 0x8e3824c, 642, 626),
    (31, 0x8e38234, 642, 626), (32, 0x8e3821c, 642, 626), (49, 0x8e380a8, 618, 602), (50, 0x8e38090, 642, 626),
    (54, 0x8e38040, 740, 725), (55, 0x8e38028, 722, 707), (56, 0x8e38010, 704, 689), (57, 0x8e37ff8, 699, 683),
    (61, 0x8e37fa8, 740, 725), (62, 0x8e37f90, 722, 707), (63, 0x8e37f78, 704, 689), (64, 0x8e37f60, 699, 683),
]
# the row above the overview (screen y < 398): TRACK, TIME, MT, REMAIN, A.CUE, QUANTIZE, TEMPO, the tempo and time sets
KEEP = [12, 13, 25, 34, 35, 36, 37, 38, 39, 40, 41, 43, 44, 45, 46, 47, 66, 67, 68, 69, 70, 71, 72, 73, 75, 76, 77, 78,
        79, 81, 82, 83, 84, 85, 86, 87, 89, 90, 91, 92, 93, 94, 95, 96, 97, 99, 100, 101, 103, 104, 106]
# the point nodes: (node, record); stock 758,112 8x6 (463 / 464) -> ON 743,98 24x20 (the ".d" of digit 0 in the set's colour)
POINT_NODE = {'A': (53, 0x8e38058), 'B': (60, 0x8e37fc0)}
POINT_XY, POINT_XY_NEW = (758, 112), (743, 98)
DEC_NODE = {'A': (52, 0x8e38070, 0x213), 'B': (59, 0x8e37fd8, 0x212)}   # stays at 764,98
SENTINEL = 57                                   # the BPM frame of set A: its box x says which layout the panel shows
# the overview's static plane objects (moved at a switch): (handle variable, x site, x halfword, y check), x / y stock;
# the y checks: (address, halfwords) of the sequence that builds the stock y
PLANE_TAB = [
    ('waveform', 0x0e735620, 0x08dbd274, 0xed74, 116, 407,                 # x @(20,r11), y 512 - 105 @(24,r11)
     [(0x08dbd27c, 0x1bd5), (0x08dbd276, 0xe102), (0x08dbd27a, 0x4118), (0x08dbd282, 0x7197), (0x08dbd284, 0x1b16)]),
    ('markers', 0x0e735638, 0x08dbd77c, 0xed6c, 108, 399,                  # x @(20,r10), y 512 - 113
     [(0x08dbd788, 0x1ad5), (0x08dbd782, 0xe102), (0x08dbd78a, 0x4118), (0x08dbd792, 0x718f)]),
    ('message', 0x0e73563c, 0x08dbd078, 0xe16c, 108, 392,                  # x @(28,r15), y 98 x 4 @(32,r15)
     [(0x08dbd07c, 0x1f17), (0x08dbd080, 0xe462), (0x08dbd088, 0x4408), (0x08dbd08a, 0x1f48)]),
    ('ticks', 0x0e735634, 0x08dbbfb2, 0xe474, 116, 450,                    # x @(28,r15), y 512 - 62
     [(0x08dbbfb4, 0x1f47), (0x08dbbfae, 0xe502), (0x08dbbfbc, 0x4518), (0x08dbbfc6, 0x75c2)]),
    ('strip A', 0x0e735624, 0x08dbb992, 0xe474, 116, 443,                  # x @(28,r15), y 512 - 69 @(32,r15)
     [(0x08dbb994, 0x1f47), (0x08dbb990, 0xe502), (0x08dbb996, 0x4518), (0x08dbb9a6, 0x75bb), (0x08dbb9a8, 0x1f58)]),
    ('strip B', 0x0e735628, 0x08dbbd10, 0xe174, 116, 443,                  # x @(20,r11), y 512 - 69 @(24,r11)
     [(0x08dbbd1a, 0x1b15), (0x08dbbcf8, 0xe402), (0x08dbbcfa, 0x4418), (0x08dbbcfe, 0x74bb), (0x08dbbd00, 0x1b46)]),
]
# the two position lines (created at 116, moved every frame through MOVE_LIT): x = v + 114 or 613, the stock x sites
LINE_SITES = [(0x08dbd47a, 0x7272), (0x08dbd480, 0x7265), (0x08dbd640, 0x7272), (0x08dbd646, 0x7265),
              (0x08dba700, 0xe474), (0x08dba8ea, 0xe474)]
# the tempo drawer (FUN_08db8870) places the tempo sign with an absolute x (FUN_08db5b10 at 0x08db92ae: node +0x18 =
# base + 20, base 496 = `mov #124,r8` + `shll2 r8`, or 516 = `mov #2,r8; shll8 r8; add #4,r8` when a digit is hidden),
# not from its node record. The tempo nodes keep their stock x (sign nodes 73 / 87 at 496), so the bases stay: asserted
SIGN_BASE = [(0x08db887c, 0xe87c), (0x08db8884, 0x4808), (0x08db8bb2, 0xe802), (0x08db8bb4, 0x4818), (0x08db8bba, 0x7804),
             (0x08db9298, 0x7814), (0x08db92a0, 0x6683)]
SIGN_NODES = [(73, 0x8e37e98), (87, 0x8e37d68)]
# the touch table 0x080d5d38 (28 x {x0, y0, w, h, handler}): (word, stock, ON); #10 (TIME) stays
TOUCH = [(0x080d5e14, 642, 626), (0x080d5e1c, 67, 75), (0x080d5e28, 715, 707), (0x080d5e30, 67, 75),
         (0x080d5e3c, 116, 100)]
TOUCH_KEEP = [(0x080d5e00, 191), (0x080d5e04, 341), (0x080d5e08, 68), (0x080d5e0c, 53)]
# the tap rectangle on the BPM box (screen): the frame's art (83 / 99 columns of the 88 / 104 wide images), 53 rows
TAP = {'off': (699, 83), 'on': (683, 99)}
TAP_Y, TAP_H = 403, 53
# region codes in use (the stock 0x1d / 0x1e and the mods' 0x20..0x2a); stage 3c's and the GATE button's from their syms
REGIONS_USED = {0x1d, 0x1e} | set(range(0x20, 0x2b))

# ------------------------------------------------------------------------------------------------ the images
SYNC_IDS, MASTER_IDS, FRAME_IDS = (898, 4), (890, 4), (375, 3)
W0, W1, H = 72, 80, 53                          # SYNC / MASTER: art 67 columns + 5 key columns
FW0, FW1 = 88, 104                              # frames: art 83 + 5 key
ART = 67
BAR = range(2, 11)                              # the glow bar's rows
MID = {'sync': 30, 'master': 33}                # where the bar repeats a block (multiple of 4: the fill's period)
DOT0 = 0xc40                                    # the ".d" ids: DOT0 + d white (set B), DOT0 + 10 + d orange (set A)
DW, DH = 24, 20
DOT_POINT_AT, DOT_DIGIT_AT = (0, 14), (6, 0)    # the point image's (8x6) and the small digit's (16x20) place
SDW, SDH, PW, PH = 16, 20, 8, 6
NFLAG = 0x80                                    # the narrow flag in an image index / slot tag (indexes < 0x80)

src = open(_args[0], 'rb').read()
img = bytearray(src)
syms_in = json.load(open(_args[2]))
s11 = json.load(open(_args[3]))
s15b = json.load(open(_args[4]))
s15c = json.load(open(_args[5]))
s19 = json.load(open(_opt['--s19'])) if '--s19' in _opt else None
s03c = json.load(open(_opt['--s03c'])) if '--s03c' in _opt else None
tempo = json.load(open(_opt['--tempo'])) if '--tempo' in _opt else None


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]
def node(i): return u32(PANEL_TAB + 4 * i) - D


def users(lit, lo=None, hi=None):
    """the `mov.l @(d,pc),rN` that load the 4-aligned word lit (scanned from lit - 1020 or [lo, hi))"""
    lo = max(lit - 1020, B) if lo is None else lo
    hi = lit if hi is None else hi
    return [a for a in range(lo, hi, 2) if u16(a) >> 12 == 0xd and ((a + 4) & ~3) + 4 * (u16(a) & 0xff) == lit]


def rec_pixels(r):
    """(w, h, pitch, pixels as a list of rows) of an image record (44 bytes: +4 w, +6 h, +0xc pixels, +0x10 pitch)"""
    w, h, pix, pitch = u16(r + 4), u16(r + 6), u32(r + 12), u16(r + 16)
    if pix == 0:                                 # a stock directory entry not filled in yet: offset from the directory
        pix, pitch = DIR + u32(r + 32), 2 * w
    return w, h, [list(struct.unpack_from('<%dH' % w, img, pix + y * pitch - B)) for y in range(h)]


def dir_image(i):
    r = DIR + 44 * i
    assert img[r + 24 - B] == 2, f"image {i} format"
    w, h = u16(r + 4), u16(r + 6)
    off = u32(r + 32)
    return w, h, [list(struct.unpack_from('<%dH' % w, img, DIR + off + y * 2 * w - B)) for y in range(h)]


# ------------------------------------------------------------------------------------------------ checks of the input
assert hw(ACC, 4) == ACC_HEAD, "image lookup head (stage 1)"
ACC_PREV = u32(ACC_LIT)
QB_INFO = s11['labels']['qb_info']
assert u32(INFO_POOL) == QB_INFO, "the info-bar pool word is stage 11's qb_info (QUANTIZE BEAT VALUE)"
assert u32(QB_INFO + 0) != 0xffffffff
assert u32(0x08e38780 + 0x38) == PANEL_TAB + D and u32(0x08e38780 + 0x3c) == 109, "info-bar node table"
assert u32(0x08db9548) == COPY and u32(0x08db9540) == INFO_SCR and u32(0x08db9554) == BIG['A'], "drawer literals"
assert u32(0x08db955c) == COPY + 4, "drawer literal (set B base)"
assert u32(0x08dc94ec) == DBG, "formatter debug word literal"
assert hw(0x08dc9360, 8) == [0xd162, 0x655d, 0x3050, 0x6e03, 0x24d9, 0x446a, 0x8d46, 0x1101], \
    "formatter: [DBG + 4] = bpm100 before the 0xffff test"
assert hw(SETIMG, 4) == [0x2fc6, 0x2fd6, 0x2fe6, 0x4f22] and hw(GETNODE, 1) != [0xffff], "SetImage / GetNode"
ROM = lambda ram: ram - D
for c in 'AB':
    big = [u32(ROM(BIG[c]) + 4 * k) for k in range(10)]
    small = [u32(ROM(SMALL[c]) + 4 * k) for k in range(10)]
    o = 1 if c == 'A' else 0
    assert big == [510 + o + 2 * k for k in range(10)] and small == [530 + o + 2 * k for k in range(10)], f"digit tables {c}"
    n, r, dec = DEC_NODE[c]
    assert node(n) == r and u32(r + 12) == dec == small[0] and struct.unpack_from('<HH', img, r + 8 - B) == (764, 98), \
        f"decimal node {n}"
    n, r = POINT_NODE[c]
    assert node(n) == r and u32(r + 12) == POINT[c] and struct.unpack_from('<HH', img, r + 8 - B) == POINT_XY, f"point {n}"
    assert img[r - B] == 1 and u32(r + 16) == 0xffff00ff
SMALL_IDS = {c: [530 + (c == 'A') + 2 * k for k in range(10)] for c in 'AB'}
for n, r, x0, x1 in MOVES:
    assert node(n) == r and img[r - B] == 1 and u16(r + 8) == x0, f"node {n} at {r:#x}: x {u16(r + 8)} (want {x0})"
for a, old, new in TOUCH:
    assert u32(a) == old, f"touch word {a:#x}: {u32(a)}"
for a, v in SIGN_BASE:
    assert u16(a) == v, f"tempo sign base {a:#x}: {u16(a):#06x} (want {v:#06x})"
for n, r in SIGN_NODES:
    assert node(n) == r and u16(r + 8) == 496, f"tempo sign node {n}: x {u16(r + 8)} (the drawer's base 496)"
for a, v in TOUCH_KEEP:
    assert u32(a) == v, f"touch #10 word {a:#x}: {u32(a)}"
moved = {n for n, r, x0, x1 in MOVES}
assert not moved & set(KEEP) and len(set(KEEP)) == len(KEEP)
for n in KEEP:
    assert img[node(n) - B] == 1, f"kept node {n} is an image node"
assert u32(0x08db9544) == 0x08db5b10, 'the tempo drawer\'s x setter literal'
assert (u32(0x080d5e00 + 16), u32(0x080d5e14 + 16), u32(0x080d5e28 + 16), u32(0x080d5e3c + 16)) != (0, 0, 0, 0)
assert SENTINEL in moved and u16(node(SENTINEL) + 8) == dict((n, x0) for n, r, x0, x1 in MOVES)[SENTINEL]
# the redraw mark as the node SetImage FUN_08d20b60 sets it: the first ancestor (+8) of kind (+4 byte) 0x14 gets +0x58 = 1
assert hw(0x08d20b70, 6) == [0x8464, 0x8814, 0x8902, 0x5662, 0x2668, 0x8bf9] and \
    hw(0x08d20b80, 3) == [0xe058, 0xe201, 0x0626], "the node SetImage FUN_08d20b60: the redraw mark"
# the plane objects: create / move functions, their literals (one user each), the static objects' x / y as built by
# the stock (the mover is given (stock x + DX, stock y) at a switch), the position lines' x sites
assert hw(CREATE, len(CREATE_HEAD)) == CREATE_HEAD, "the create function FUN_08c2d510 (no stack arguments)"
assert hw(MOVE, len(MOVE_HEAD)) == MOVE_HEAD, "the mover FUN_08c2aa3a"
for lit, user in CREATE_LITS:
    assert u32(lit) == CREATE and users(lit) == [user], f"create literal {lit:#x}: users {[hex(x) for x in users(lit)]}"
assert u32(MOVE_LIT) == MOVE and users(MOVE_LIT) == MOVE_USERS, "the move literal of the two position lines"
for name, hv, site, imm, x, y, ychk in PLANE_TAB:
    assert u16(site) == imm and (imm & 0xff) == x, f"plane object {name}: x site {site:#x} {u16(site):#06x}"
    assert all(u16(a) == v for a, v in ychk), f"plane object {name}: the x store / y sequence"
    assert any(u16(a) >> 12 == 0xd and u32(((a + 4) & ~3) + 4 * (u16(a) & 0xff)) == hv for a in range(site - 64, site + 160, 2)), \
        f"plane object {name}: its handle {hv:#x} near the create call"
for a, v in LINE_SITES:
    assert u16(a) == v, f"position line x site {a:#x}: {u16(a):#06x}"
# the touch chain head, the region latch, the search keyboard, the settings record chain
TOUCH_PREV = u32(TOUCH_LIT)
assert TOUCH_PREV != TOUCH_FN and u32(TOUCH_PREV) != 0xffffffff, "the touch chain head is a mod's (8 hot cues / GATE / Key Shift)"
assert u32(0x08dd0350) == REGION_VAR and [u16(a) for a in (0x08dd0134, 0x08dd013a, 0x08dd013c, 0x08dd0184, 0x08dd0188,
                                                         0x08dd018e)] == [0x2448, 0xdb85, 0x8f25, 0xe21e, 0x2b22, 0x881e], \
    "FUN_08dd0128: the region latch 0x0c0e75bc, no touch -> 0x1e, a touch with 0x1e = a new one"
assert hw(KBD_GETTER, 7) == [0xd622, 0xe048, 0x026e, 0x2228, 0x0029, 0x000b, 0xca01] and u32(0x08db0ffc) == UISTATE, \
    "the search keyboard getter FUN_08db0f70: *(0x0ba371d4 + 0x48) != 0"
used = set(REGIONS_USED)
if s03c:
    used |= {s03c['REG_L'], s03c['REG_R'], s03c['REG_P']}
if 'GZ_REG' in syms_in:
    used.add(syms_in['GZ_REG'])
assert REG not in used and REG < 0x80, f"region code {REG:#x} in use ({sorted(hex(x) for x in used)})"
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)
assert hw(REC_PACK, 3) == list(ENTRY_PATCH) and hw(REC_UNPACK, 3) == list(ENTRY_PATCH) and u16(REC_UNPACK + 6) == 0x0009, \
    "the settings record entries are hooked (stage 1)"
PACK_NEXT, UNPACK_NEXT = u32(REC_PACK + 6), u32(REC_UNPACK + 8)
# the heads are mods' hooks (the GATE CUE stage's in both chains: the standalone input's syms name them; check_settings /
# owners.CHAIN check the Combined order)
assert all(0x091bd788 <= h < B + len(img) and u16(h) != 0xffff for h in (PACK_NEXT, UNPACK_NEXT)), "record chain heads"
_gl = syms_in.get('labels', {})
assert PACK_NEXT == _gl.get('gt_pack', PACK_NEXT) and UNPACK_NEXT == _gl.get('gt_unpack', UNPACK_NEXT)
# stage 11's record field: bits 3..4 only (bit 5 is ours): qb_pack `mov #3,r0` / `and #0xe7,r0`, qb_unpack `and #3,r0`
_qp, _qu = s11['labels']['qb_pack'], s11['labels']['qb_unpack']
assert 0xe003 in hw(_qp, 24) and 0xc9e7 in hw(_qp, 24) and 0xe007 not in hw(_qp, 24) and 0xc9c7 not in hw(_qp, 24) and \
    0xc903 in hw(_qu, 12) and 0xc907 not in hw(_qu, 12), "stage 11 (QUANTIZE BEAT VALUE) still owns byte 5 bit 5: rebuild it"
# the Filter's BPM keypad strip (Combined): FS_MODE / FC from its syms, F_EDIT from fs_touch's `mov.l @(0x30,r3),r0`
F_EDIT = 0x30
if s19:
    FS_MODE, FC = s19['FS_MODE'], s19['FC']
    _lo, _hi = s19['CODE'], s19['AREA_END']
    _fc = [a for a in range(_lo, _hi - 4, 2) if u16(a) >> 8 == 0xd3 and
           u32(((a + 4) & ~3) + 4 * (u16(a) & 0xff)) == FC and u16(a + 2) == 0x5000 | (3 << 4) | (F_EDIT // 4)]
    assert _fc and FS_MODE == 11, "the Filter screens' keypad flag FC + 0x30 (fs_touch)"
# QUANTIZE BEAT VALUE's x words (stage 11) stay: they match the unchanged A.CUE / QUANTIZE nodes 35 / 36
QX = [(s11['labels']['I_x_mk2'], 352), (s11['labels']['I_x_stock'], 408)]
for a, old in QX:
    assert u16(a) == old, f"stage 11 x word {a:#x}: {u16(a)}"
assert u16(node(35) + 8) == 353 and u16(node(36) + 8) == 408, "A.CUE / QUANTIZE nodes at their stock x"
# the needle line (stage 15b): destroyed and created every frame through its own create literal (one word in its area)
nlo, nhi = s15b['AREA'], s15b['AREA_END']
_nl = [a for a in range(nlo, nhi, 4) if u32(a) == CREATE]
assert len(_nl) == 1 and len(users(_nl[0], nlo, nhi)) == 1, f"needle: create literals {[hex(a) for a in _nl]}"
NEEDLE_LIT = _nl[0]
assert [a for a in range(nlo, nhi - 2, 2) if hw(a, 2) == [0x6a93, 0x7a72]] and u16(s15b['labels']['O_613']) == 0x265, \
    "needle: its x (`add #114,r10`, 613) in stock coordinates"
# the images: sizes, keys, and the widening maps' preconditions
SYNC_SRC = [dir_image(898 + k) for k in range(4)]
INSTD = [rec_pixels(s15c['RECS'] + 44 * k) for k in range(4)]   # the instant doubles art (MK2 "SYNC - INST.D.")
MASTER_SRC = [dir_image(890 + k) for k in range(4)]
FRAME_SRC = [dir_image(375 + k) for k in range(3)]
for w, h, rows in SYNC_SRC + INSTD + MASTER_SRC:
    assert (w, h) == (W0, H) and all(r[ART:] == [KEY] * (W0 - ART) for r in rows), "SYNC / MASTER art 67 + 5 key columns"
for w, h, rows in FRAME_SRC:
    assert (w, h) == (FW0, H) and all(r[FW0 - 5:] == [KEY] * 5 for r in rows), "frame art 83 + 5 key columns"
    assert all(r[5] == r[4] and r[80] == r[79] for r in rows), "frame: the repeated columns 5 / 80 are plain"
for c in 'AB':
    for d in range(10):
        w, h, rows = dir_image(SMALL_IDS[c][d])
        assert (w, h) == (SDW, SDH), f"small digit {SMALL_IDS[c][d]}"
    w, h, rows = dir_image(POINT[c])
    assert (w, h) == (PW, PH) and rows[0][0] == KEY, f"point {POINT[c]}"


def fill_mask(row):
    """a pixel of the dithered fill: equal to the pixel 2 or 4 columns away, inside the art, off the border columns"""
    inside = lambda x: 1 <= x <= ART - 2
    return [inside(x) and any(inside(x + d) and row[x] == row[x + d] for d in (-4, 4, -2, 2)) for x in range(ART)]


def row_map(rows, y, mid):
    """(the row's column map, (a, b)): the wide columns [a, a + 4) and [b, b + 4) are the inserted copies"""
    if y in BAR:
        for r in rows:
            assert r[mid:mid + 4] == r[mid + 4:mid + 8] or r[mid:mid + 4] == r[mid - 4:mid], ('bar', y)
        return list(range(0, mid + 4)) + list(range(mid, mid + 4)) * 2 + list(range(mid + 4, W0)), (mid + 4, mid + 8)
    masks = [fill_mask(r) for r in rows]
    # the label = the columns that are fill in no image of the class; a block left / right of it, off the inner edge
    # columns, whose next pixel continues the fill in every image (the copy then joins on both sides)
    text = [x for x in range(2, ART - 2) if not any(m[x] for m in masks)]
    t0, t1 = (min(text), max(text)) if text else (ART, -1)
    seam = lambda a: all(r[a] == r[a + 4] for r in rows)
    L = next((a for a in range(2, 13) if a + 4 < t0 and seam(a)), None)
    R = next((a for a in range(60, 48, -1) if a > t1 and seam(a)), None)
    assert L is not None and R is not None and L + 4 <= R, ('row', y, L, R)
    return list(range(0, L + 4)) + list(range(L, L + 4)) + list(range(L + 4, R + 4)) + list(range(R, R + 4)) + \
        list(range(R + 4, W0)), (L + 4, R + 8)


def class_maps(images, mid):
    maps, cuts = [], []
    for y in range(H):
        m, cut = row_map([rows[y] for w, h, rows in images], y, mid)
        assert len(m) == W1 and m[0] == 0 and m[-1] == W0 - 1 and all(0 <= v < W0 for v in m), (y, len(m))
        maps.append(m)
        cuts.append(cut)
    return maps, cuts


FRAME_MAP = list(range(0, 6)) + [5] * 8 + list(range(6, 80)) + [80] * 8 + list(range(80, 88))
assert len(FRAME_MAP) == FW1
_ms, _cs = class_maps(SYNC_SRC + INSTD, MID['sync'])
_mm, _cm = class_maps(MASTER_SRC, MID['master'])
MAPS = {'sync': _ms, 'master': _mm, 'frame': [FRAME_MAP] * H}
CUTS = {'sync': (_cs, 4), 'master': (_cm, 4), 'frame': ([(6, 88)] * H, 8)}


def widen(rows, maps):
    return [[r[m[x]] for x in range(len(m))] for r, m in zip(rows, maps)]


def narrow(rows, cuts, k):
    """the run-time cut: per row copy [0, a), [a + k, b), [b + k, w1)"""
    return [r[:a] + r[a + k:b] + r[b + k:] for r, (a, b) in zip(rows, cuts)]


for name, srcs in (('sync', SYNC_SRC + INSTD), ('master', MASTER_SRC), ('frame', FRAME_SRC)):
    cuts, k = CUTS[name]
    for w, h, rows in srcs:
        assert narrow(widen(rows, MAPS[name]), cuts, k) == rows, f"{name}: narrow(widen(x)) != x"
    assert all(0 < a and a + k <= b and b + k <= len(MAPS[name][0]) and a < 256 and b < 256 for a, b in cuts)

# ------------------------------------------------------------------------------------------------ the stored images
# the wide images are made here (the column maps above on the input's art) and stored compressed (img_lz, the format of
# the other mods' images); the narrow originals they replace are zero-filled. The ".d" images: the point and the small
# digit of the set's colour on the key colour.
flat = lambda rows: [p for r in rows for p in r]


def dir_source(i):
    """the pixel address the lookup gives a stock id, and its byte range"""
    r = DIR + 44 * i
    w, h, pix, pitch = u16(r + 4), u16(r + 6), u32(r + 12), u16(r + 16)
    a = pix if pix else DIR + u32(r + 32)
    assert pitch in (0, 2 * w) and a == DIR + u32(r + 32), f"image {i}: pixels {pix:#x} pitch {pitch}"
    return a, (a, a + 2 * w * h)


def compose_dot(c, d):
    px = [[KEY] * DW for _ in range(DH)]
    for (w, h, rows), (x0, y0) in ((dir_image(SMALL_IDS[c][d]), DOT_DIGIT_AT), (dir_image(POINT[c]), DOT_POINT_AT)):
        for y in range(h):
            for x in range(w):
                if rows[y][x] != KEY:
                    px[y0 + y][x0 + x] = rows[y][x]
    return flat(px)


INSTD_PIX = s15c['PIX']
for k in range(4):
    assert u32(s15c['RECS'] + 44 * k + 12) == INSTD_PIX[k], "instant doubles record pixels"
src_sync = [dir_source(898 + k) for k in range(4)]
src_master = [dir_source(890 + k) for k in range(4)]
src_frame = [dir_source(375 + k) for k in range(3)]
STORE = [
    dict(name='sync', id0=898, n=4, w0=W0, w1=W1, h=H, sources=[a for a, _ in src_sync] + INSTD_PIX,
         images=[flat(widen(r, MAPS['sync'])) for w, h, r in SYNC_SRC + INSTD]),
    dict(name='master', id0=890, n=4, w0=W0, w1=W1, h=H, sources=[a for a, _ in src_master],
         images=[flat(widen(r, MAPS['master'])) for w, h, r in MASTER_SRC]),
    dict(name='frame', id0=375, n=3, w0=FW0, w1=FW1, h=H, sources=[a for a, _ in src_frame],
         images=[flat(widen(r, MAPS['frame'])) for w, h, r in FRAME_SRC]),
    dict(name='dot', id0=DOT0, n=20, w0=SDW, w1=DW, h=DH, sources=[],
         images=[compose_dot('B', d) for d in range(10)] + [compose_dot('A', d) for d in range(10)]),
]
assert all(len(s['images']) < NFLAG for s in STORE)
# the originals: the stock art of 898..901 / 890..893 / 375..377 and the instant doubles stage's 72 x 53 art
ZERO = sorted(rg for _, rg in src_sync + src_master + src_frame)
ZERO_INSTD = [(p, p + 2 * W0 * H) for p in INSTD_PIX]
for lo, hi in ZERO_INSTD:
    assert s15c['AREA'] <= lo < hi <= s15c['AREA_END'], "instant doubles art inside its area"
for i in range(1019):                           # no other stock image shares those bytes
    if i in range(898, 902) or i in range(890, 894) or i in range(375, 378):
        continue
    r = DIR + 44 * i
    if img[r + 24 - B] != 2:
        continue
    lo = DIR + u32(r + 32)
    hi = lo + 2 * u16(r + 4) * u16(r + 6)
    assert not any(lo < b and a < hi for a, b in ZERO), f"image {i} shares the removed art's bytes"
starts = {a for a, b in ZERO + ZERO_INSTD}
refs = [B + o for o in range(0, len(img) - 3, 4) if struct.unpack_from('<I', img, o)[0] in starts]
assert refs == [s15c['RECS'] + 44 * k + 12 for k in range(4)], \
    f"references to the removed art other than the instant doubles records: {[hex(a) for a in refs]}"

for s in STORE:                                 # a delta on an earlier image of the class when that is smaller
    streams, base_of, depth = [], [], []
    for i, p in enumerate(s['images']):
        assert len(p) == s['w1'] * s['h']
        best = (img_lz.encode(p), None)
        for j in range(i):
            if depth[j] < 2:
                e = img_lz.encode(p, s['images'][j])
                if len(e) < len(best[0]):
                    best = (e, j)
        streams.append(best[0]); base_of.append(best[1]); depth.append(0 if best[1] is None else depth[best[1]] + 1)
    s['chains'] = img_lz.chains(streams, base_of)
    for i, p in enumerate(s['images']):
        assert img_lz.decode_chain(streams, s['chains'][i], len(p)) == p, (s['name'], i)
    s['streams'], s['base_of'] = streams, base_of

# ------------------------------------------------------------------------------------------------ the run-time tables
# NODE_TAB: 16 B per node {u16 node, u16 0, u32 RAM record, u16 x OFF, u16 w OFF, u16 x ON, u16 w ON} (w = the width of
# the record's image as the lookup gives it at construction: the box x2 = x + w); POINT_TAB: 32 B per point node
# {u16 node, u16 0, u32 RAM record, OFF {x, y, w, h, id, 0}, ON {x, y, w, h, id, 0}}; TOUCH_TAB: 12 B per word {u32 address,
# u32 OFF, u32 ON}; PLANE_TAB: 8 B per object {u32 handle variable, u16 x, u16 y} (stock)
WIDE = {**{898 + k: W1 for k in range(4)}, **{890 + k: W1 for k in range(4)}, **{375 + k: FW1 for k in range(3)}}
NODE_ROWS = []
for n, r, x0, x1 in MOVES:
    iid = u32(r + 12)
    w = u16(DIR + 44 * iid + 4)
    assert 0 < iid < 1019 and img[DIR + 44 * iid + 24 - B] == 2 and w, f"node {n}: image {iid}"
    NODE_ROWS.append((n, r + D, x0, w, x1, WIDE.get(iid, w)))
POINT_ROWS = [(POINT_NODE[c][0], POINT_NODE[c][1] + D, POINT_XY + (PW, PH, POINT[c]),
               POINT_XY_NEW + (DW, DH, DOT0 + (10 if c == 'A' else 0))) for c in 'AB']
TOUCH_ROWS = list(TOUCH)
PLANE_ROWS = [(hv, x, y) for name, hv, site, imm, x, y, yq in PLANE_TAB]

# ------------------------------------------------------------------------------------------------ area and data
AREA = (B + len(img) + 0xfff) & ~0xfff          # the first free 4 KB page after the input image
LIMIT = 0x092f3000                              # below Key Shift's KS_LIMIT 0x092f4000 with room for stage 19c / 24
cur = AREA
blocks = []


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    return a


CODE = alloc(0xa00, 32)                          # code first (its size is checked after assembling)
WANT = alloc(4)                                 # = VAR_BP: the setting (0 OFF / 1 ON)
APPLIED = alloc(4)                              # what the screen shows (0 = the stock layout = the image)
PEND = alloc(4)                                 # bit i: static plane object i still to be moved
LOCK = alloc(4)                                 # BP_LOCK: frames the tap stays ignored
BDBG = alloc(16)                                # readout: switches, sentinel re-layouts, last refused move (i << 8 | r0), refusals
CLS = alloc(3 * 48)                             # the class descriptors (see the code), the ".d" one after them
DDESC = alloc(48)
DSMALL = alloc(40, 2)                           # the 20 ".d" ids' small digit ids (their records are the template)
blocks.append((DSMALL, struct.pack('<20H', *(SMALL_IDS['B'] + SMALL_IDS['A']))))
NODE_TAB = alloc(16 * len(NODE_ROWS))
blocks.append((NODE_TAB, b''.join(struct.pack('<HHIHHHH', n, 0, rr, xo, wo, xn, wn) for n, rr, xo, wo, xn, wn in NODE_ROWS)))
POINT_TAB = alloc(32 * len(POINT_ROWS))
blocks.append((POINT_TAB, b''.join(struct.pack('<HHI6H6H', n, 0, rr, *off, 0, *on, 0) for n, rr, off, on in POINT_ROWS)))
TOUCH_TAB = alloc(12 * len(TOUCH_ROWS))
blocks.append((TOUCH_TAB, b''.join(struct.pack('<3I', a, o, w) for a, o, w in TOUCH_ROWS)))
PLANE_TABA = alloc(8 * len(PLANE_ROWS))
blocks.append((PLANE_TABA, b''.join(struct.pack('<IHH', hv, x, y) for hv, x, y in PLANE_ROWS)))
CUT_TAB = {}
for name in ('sync', 'master', 'frame'):
    CUT_TAB[name] = alloc(2 * H, 2)
    blocks.append((CUT_TAB[name], bytes(v for a, b in CUTS[name][0] for v in (a, b))))
for s in STORE:
    s['srctab'] = alloc(4 * len(s['sources'])) if s['sources'] else 0
    if s['sources']:
        blocks.append((s['srctab'], struct.pack('<%dI' % len(s['sources']), *s['sources'])))
    saddr = []
    for st in s['streams']:
        saddr.append(alloc(len(st), 2)); blocks.append((saddr[-1], st))
    lists = []
    for ch in s['chains']:
        lists.append(alloc(4 * (len(ch) + 1)))
        blocks.append((lists[-1], b''.join(struct.pack('<I', saddr[k]) for k in ch) + bytes(4)))
    s['ctab'] = alloc(4 * len(lists)); blocks.append((s['ctab'], struct.pack('<%dI' % len(lists), *lists)))
    s['last'] = alloc(4); blocks.append((s['last'], struct.pack('<I', 0xffffffff)))   # the image the slot holds: none
    s['rec'] = alloc(44)
    s['slot'] = alloc((2 * s['w1'] * s['h'] + 31) & ~31, 32)
    s['saddr'], s['lists'] = saddr, lists
AREA_END = (cur + 15) & ~15
assert AREA_END <= LIMIT, f"area {AREA:#x}..{AREA_END:#x} reaches {LIMIT:#x}"
assert set(img[AREA - B:]) <= {0}, "the area is not free"
img += b'\0' * (AREA_END - B - len(img))
for a, b in blocks:
    put_bytes(a, b)

sym = dict(DOT0=DOT0, CLS=CLS, DDESC=DDESC, PREV=ACC_PREV, DIR=DIR, DSMALL=DSMALL,
           KEY=KEY, QB_INFO=QB_INFO, SCR=INFO_SCR, GETNODE=GETNODE, SETIMG=SETIMG, COPY=COPY, DBG=DBG,
           BIGA=BIG['A'], BIGB=BIG['B'], SMALLA=SMALL['A'], SMALLB=SMALL['B'], BASEA=SET_BASE['A'], BASEB=SET_BASE['B'],
           DOTA=DOT0 + 10, DOTB=DOT0, WANT=WANT, APPLIED=APPLIED, PEND=PEND, LOCK=LOCK, BDBG=BDBG, NODE_TAB=NODE_TAB,
           NNODE=len(NODE_ROWS), POINT_TAB=POINT_TAB, NPOINT=len(POINT_ROWS), TOUCH_TAB=TOUCH_TAB, NTOUCH=len(TOUCH_ROWS),
           PLANE_TAB=PLANE_TABA, NPLANE=len(PLANE_ROWS), PALL=(1 << len(PLANE_ROWS)) - 1, MOVE=MOVE, CREATE=CREATE,
           SENT=SENTINEL, SX_OFF=dict((n, xo) for n, r, xo, x1 in MOVES)[SENTINEL],
           SX_ON=dict((n, x1) for n, r, xo, x1 in MOVES)[SENTINEL], NEGDX=-DX, DX=DX,
           REGION=REGION_VAR, REG=REG, UISTATE=UISTATE, KBD_OFF=KBD_OFF, REC_PACK=REC_PACK, FPM=FPM,
           TOUCH_PREV=TOUCH_PREV, TX_OFF=TAP['off'][0], TW_OFF=TAP['off'][1], TX_ON=TAP['on'][0], TW_ON=TAP['on'][1],
           TY=TAP_Y, TH=TAP_H, REC_IDX=REC_IDX, REC_BUF=REC_BUF, PNEXT=PACK_NEXT, UNEXT=UNPACK_NEXT, NFLAG=NFLAG,
           LOCKN=BP_LOCK)
assert sym['NPLANE'] <= 8 and sym['TW_ON'] < 128 and sym['TW_OFF'] < 128 and sym['TH'] < 128
UP = {'sync': 'zs', 'master': 'zm', 'frame': 'zf', 'dot': 'zd'}
USYM, UNPACK = {}, ''


def unpack_body_n(P):
    """img_lz.unpack_body with the narrow flag: tag = r4 (index | NFLAG when the stock width is asked), the stream list of
    index r4 & 0x7f; flagged: the rows cut in place (bp_narrow, r8 = the class) before the write-back"""
    return f"""    mov.l   {P}_last, r1
    mov.l   @r1, r0
    mov     r4, r2              ; r2 = this image's tag (its index, + {NFLAG:#x}: the stock width)
    cmp/eq  r2, r0
    bt      {P}_have            ; SLOT holds it already
    sts.l   pr, @-r15
    mov.l   r2, @-r15
    mov.l   r4, @-r15
    mov     #-1, r0             ; SLOT is no image while it is unpacked
    mov.l   r0, @r1
    mov     r4, r0
    and     #{NFLAG - 1}, r0
    shll2   r0
    mov.l   {P}_ctab, r1
    mov.l   @(r0,r1), r1        ; r1 = this image's stream list (bases first, 0 ends it)
{P}_next:
    mov.l   @r1+, r3
    tst     r3, r3
    bt      {P}_unpacked
    bsr     {P}_dec
    nop
    bra     {P}_next
    nop
{P}_unpacked:
    mov     r4, r0
    tst     #{NFLAG}, r0
    bt      {P}_wide
    bsr     bp_narrow           ; the stock width: the inserted columns cut out (r5 kept: every written line pushed)
    nop
{P}_wide:
    mov.l   {P}_slot, r6        ; write the lines back to RAM for the 2D engine (as the stock DMA flush 0x08b3bdb0)
{P}_wb:
    .word   0x06a3              ; ocbp @r6
    add     #32, r6
    cmp/hs  r5, r6
    bf      {P}_wb
    .word   0x00ab              ; synco
    mov.l   @r15+, r4
    mov.l   @r15+, r2
    mov.l   {P}_last, r1
    mov.l   r2, @r1             ; SLOT holds this image
    lds.l   @r15+, pr
{P}_have:
"""


for s in STORE:
    P = UP[s['name']]
    USYM.update({P.upper() + '_LAST': s['last'], P.upper() + '_CTAB': s['ctab'], P.upper() + '_SLOT': s['slot'],
                 P.upper() + '_TAG0': 0})
    body = img_lz.unpack_body(P) if s['name'] == 'dot' else unpack_body_n(P)
    UNPACK += f"""
; ---------------------------------------------------------------- {s['name']}: its slot holds image r4 (img_lz unpacker)
{P}_unp:
{body}    rts
    nop
{img_lz.unpack_sub(P)}"""

LOCK_TOUCH = f"""    mov.l T_lock,r1
    mov.l @r1,r0
    tst r0,r0
    bf bt_prev                  ; BP_LOCK: still locked after the last switch
""" if BP_LOCK else ''
LOCK_SET = f"""    mov.l T_lock,r1
    mov #{BP_LOCK},r0
    mov.l r0,@r1
""" if BP_LOCK else ''
LOCK_LIT = f"""T_lock:
    .long {LOCK:#x}
""" if BP_LOCK else ''
LOCK_TICK = f"""    mov.l I_lock,r1             ; BP_LOCK: one frame less
    mov.l @r1,r0
    tst r0,r0
    bt bi_nolock
    add #-1,r0
    mov.l r0,@r1
bi_nolock:
""" if BP_LOCK else ''
LOCK_ILIT = f"""I_lock:
    .long {LOCK:#x}
""" if BP_LOCK else ''
FILTER_TOUCH = f"""    mov.l @r1,r0
    cmp/eq #{s19['FS_MODE']},r0
    bf bt_nokp                  ; not the TRACK FILTER screen
    mov.l T_fc,r1
    mov.l @({F_EDIT},r1),r0
    tst r0,r0
    bf bt_prev                  ; its BPM keypad strip covers the info bar
bt_nokp:
""" if s19 else ''
FILTER_LIT = f"""T_fc:
    .long {s19['FC']:#x}
""" if s19 else ''

asm = """
; ================================================================ image lookup entry (in front of the chain)
; entered from the lookup head (mov.l @(1,pc),r0 / jmp @r0) with r4 = id, pr = the caller. Other ids: on to the previous
; owner. Ours: r0 = a record (44 bytes, as the lookup fills them), or the chain's own record when it is not a source of
; ours (0: none); r8..r14, mach / macl kept. A class descriptor (48 bytes): +0 id0, +4 count, +8 the stock width, +12
; the wide width, +16 rows, +20 number of sources (0: the index is given), +24 their pixel addresses, +28 the class's
; unpacker, +32 its slot, +36 its record, +40 its cut table ((a, b) per row; 0: none), +44 the inserted block's width.
; The image of a class = the index of its source: the chain decides which art an id shows (the instant doubles stage:
; its own SYNC art or the stock), this entry shows the stored version of it: wide while APPLIED, else the stock width.
bp_acc:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l A_dot0,r1
    mov r4,r0
    sub r1,r0
    mov #20,r1
    cmp/hs r1,r0
    bf ba_dot
    mov.l A_cls,r8
    mov #3,r9
ba_find:
    mov.l @r8,r1
    mov r4,r0
    sub r1,r0
    mov.l @(4,r8),r1
    cmp/hs r1,r0
    bf ba_ours
    add #48,r8
    dt r9
    bf ba_find
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l A_prev,r0
    jmp @r0
    nop
ba_dot:                         ; r0 = index 0..19 (0..9 white, 10..19 orange); the small digit's record: the template
    mov r0,r9
    add r0,r0
    mov.l A_dsmall,r1
    mov.w @(r0,r1),r4
    extu.w r4,r4
    mov.l A_ddesc,r8
ba_ours:                        ; r8 = the class, r4 = the id asked of the chain, r9 = the ".d" index
    sts.l pr,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l A_prev,r0
    jsr @r0                     ; the chain's record (r4)
    nop
    tst r0,r0
    bt bw_ret
    mov r0,r10                  ; r10 = the source record
    mov.w @(4,r10),r0
    extu.w r0,r0
    mov.l @(8,r8),r1
    cmp/eq r1,r0
    bf bw_src
    mov.w @(6,r10),r0
    extu.w r0,r0
    mov.l @(16,r8),r1
    cmp/eq r1,r0
    bf bw_src
    mov r10,r1
    add #24,r1
    mov.b @r1,r0
    cmp/eq #2,r0                ; RGB565
    bf bw_src
    mov.l @(12,r10),r11         ; the source's pixel address
    tst r11,r11
    bt bw_src
    mov.l @(20,r8),r1
    tst r1,r1
    bt/s bw_unp                 ; ".d": the index is given
    mov r9,r4
    mov.l @(24,r8),r2
    mov #0,r4
bw_look:                        ; which of the class's sources: the stored image of the same index
    mov.l @r2+,r0
    cmp/eq r0,r11
    bt bw_unp
    dt r1
    bf/s bw_look
    add #1,r4
    bra bw_src
    nop
bw_unp:                         ; r4 = the image's index in its class
    mov.l @(40,r8),r0
    tst r0,r0
    bt bw_call                  ; ".d": no stock-width form
    mov.l A_applied,r1
    mov.l @r1,r1
    tst r1,r1
    bf bw_call                  ; ON: the wide image
    mov r4,r0
    or #{NFLAG},r0
    mov r0,r4                   ; OFF: the stock width
bw_call:
    mov.l @(28,r8),r0
    jsr @r0                     ; the class's unpacker: its slot holds the image (r4, r8..r14 kept; ocbp + synco done)
    nop
    mov r4,r0
    tst #{NFLAG},r0
    mov.l @(12,r8),r9           ; the wide width
    bt bw_w
    mov.l @(8,r8),r9            ; the stock width
bw_w:
    mov.l @(36,r8),r4           ; the record: the source's, with our width, pitch and pixels
    mov r10,r1
    mov r4,r2
    mov #11,r3
bw_rc:
    mov.l @r1+,r0
    dt r3
    mov.l r0,@r2
    bf/s bw_rc
    add #4,r2
    mov r9,r0
    mov.w r0,@(4,r4)
    add r0,r0
    mov.w r0,@(16,r4)
    mov.l @(32,r8),r1
    mov.l r1,@(12,r4)
    mov.l A_dir,r2
    sub r2,r1
    mov.l r1,@(32,r4)
    bra bw_ret
    mov r4,r0
bw_src:                         ; not a source of ours: the chain's own record
    mov r10,r0
bw_ret:
    mov.l @r15+,r11
    mov.l @r15+,r10
    lds.l @r15+,pr
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 4
A_dot0:
    .long {DOT0}
A_cls:
    .long {CLS:#x}
A_ddesc:
    .long {DDESC:#x}
A_prev:
    .long {PREV:#x}
A_dir:
    .long {DIR:#x}
A_dsmall:
    .long {DSMALL:#x}
A_applied:
    .long {APPLIED:#x}

; ================================================================ the stock width of a stored image, in its slot
; called by a class's unpacker after the wide image is in the slot: per row copy [0, a), [a + k, b), [b + k, w1) to the
; packed narrow rows (forward: the destination never passes the source). r8 = the class (+12 w1, +16 rows, +32 slot,
; +40 cut table, +44 k); r5 (the end of the wide pixels: every line the decoder wrote is pushed) kept; r0..r3,
; r6, r7 used, r4, r8..r14 kept
bp_narrow:
    sts.l pr,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l @(32,r8),r6           ; source: the wide rows
    mov r6,r7                   ; destination: the narrow rows
    mov.l @(40,r8),r9           ; (a, b) per row
    mov.l @(16,r8),r10          ; rows
    mov.l @(44,r8),r11          ; k
    mov.l @(12,r8),r12          ; w1
bn_row:
    mov.b @r9+,r1
    extu.b r1,r1                ; a
    mov.b @r9+,r2
    extu.b r2,r2                ; b
    bsr bn_copy
    mov r1,r3                   ; [0, a)
    mov r11,r0
    add r0,r0
    add r0,r6                   ; skip [a, a + k)
    mov r2,r3
    sub r1,r3
    bsr bn_copy
    sub r11,r3                  ; [a + k, b)
    mov r11,r0
    add r0,r0
    add r0,r6                   ; skip [b, b + k)
    mov r12,r3
    sub r2,r3
    bsr bn_copy
    sub r11,r3                  ; [b + k, w1)
    dt r10
    bf bn_row
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    lds.l @r15+,pr
    rts
    nop
bn_copy:                        ; r3 halfwords r6 -> r7 (both advanced); r3 may be 0
    tst r3,r3
    bt bn_cd
bn_cl:
    mov.w @r6+,r0
    dt r3
    mov.w r0,@r7
    bf/s bn_cl
    add #2,r7
bn_cd:
    rts
    nop

; ================================================================ info bar pass (pool word 0x08dbd0f0)
; stage 11's wrapper (stock part + QUANTIZE BEAT VALUE) first; then the layout switch (WANT != APPLIED, or a rebuilt
; panel), the static plane objects still to move; ON: the digits from BPM x 100 for the shown BPM set.
bp_info:
    sts.l pr,@-r15
    sts.l mach,@-r15
    sts.l macl,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    add #-8,r15
    mov.l I_next,r1
    jsr @r1
    nop
{LOCK_TICK}    mov.l I_want,r1
    mov.l @r1,r0
    mov.l I_applied,r2
    mov.l @r2,r3
    cmp/eq r0,r3
    bt bi_sent
    mov.l r0,@r2                ; APPLIED = WANT first: bp_create / bp_move / bp_acc follow at once
    bsr bp_relayout
    nop
    bsr bp_rtouch
    nop
    mov.l I_pend,r1
    mov #{PALL},r0
    mov.l r0,@r1                ; every static plane object to move
    mov.l I_bdbg,r1
    mov.l @r1,r0
    add #1,r0
    bra bi_plane
    mov.l r0,@r1                ; readout: switches
bi_sent:                        ; a rebuilt panel (or another writer): the sentinel node's box x is not the mode's
    mov.l I_scr,r1
    mov.l @r1,r4
    tst r4,r4
    bt bi_plane
    mov #{SENT},r5
    mov.l I_getnode,r1
    jsr @r1
    nop
    tst r0,r0
    bt bi_plane
    mov.w @(24,r0),r0
    extu.w r0,r1
    mov.l I_applied,r2
    mov.l @r2,r2
    tst r2,r2
    mov.w I_sxoff,r0
    bt bi_sx
    mov.w I_sxon,r0
bi_sx:
    extu.w r0,r0
    cmp/eq r0,r1
    bt bi_plane
    bsr bp_relayout
    nop
    mov.l I_bdbg,r1
    mov.l @(4,r1),r0
    add #1,r0
    mov.l r0,@(4,r1)            ; readout: sentinel re-layouts
bi_plane:
    bsr bp_planes
    nop
    mov.l I_applied,r1
    mov.l @r1,r0
    tst r0,r0
    bf bi_on
    bra bi_out                  ; OFF: the stock part's digits stand
    nop
bi_on:
    mov.l I_copy,r1
    mov.l @(8,r1),r0            ; the box state
    mov.l @(60,r1),r13          ; BPM x 10
    cmp/eq #3,r0
    bt bi_a
    cmp/eq #1,r0
    bt bi_b
    cmp/eq #2,r0
    bf bi_out
bi_b:
    mov #{BASEB},r9
    mov.l I_bigb,r10
    mov.l I_smallb,r11
    mov.w I_dotb,r12
    bra bi_go
    nop
bi_a:
    mov #{BASEA},r9
    mov.l I_biga,r10
    mov.l I_smalla,r11
    mov.w I_dota,r12
bi_go:
    mov r13,r0
    cmp/eq #-1,r0
    bt bi_out
    mov r13,r14                 ; r14 = 10 x B10
    shll2 r14
    add r13,r14
    add r14,r14
    mov.l I_dbg,r1
    mov.l @(4,r1),r2            ; bpm100 (0xffff: none)
    mov #-1,r3
    extu.w r3,r3
    cmp/eq r3,r2
    bt bi_dig
    mov.l @r1,r2                ; P = bpm100 x (tempo + 10000)
    mov.w I_5000,r3
    add r3,r2
    mov.l I_m10000,r3
    dmulu.l r3,r2
    sts mach,r2
    mov #-13,r3
    shld r3,r2                  ; (P + 5000) / 10000
    mov r2,r3
    sub r14,r3
    add #5,r3
    mov #10,r0
    cmp/hi r0,r3
    bt bi_dig                   ; more than 5 off B10: x.x0
    mov r2,r14
bi_dig:
    mov r14,r4
    bsr div10
    nop
    mov.l r1,@r15               ; second decimal
    mov r0,r4
    bsr div10
    nop
    mov.l r1,@(4,r15)           ; first decimal
    mov r0,r4
    bsr div10
    nop
    mov r1,r13                  ; ones
    mov r0,r4
    bsr div10
    nop
    mov r1,r14                  ; tens
    mov r0,r4
    bsr div10
    nop
    mov r1,r8                   ; hundreds
    mov r9,r5
    add #4,r5
    mov r8,r0
    shll2 r0
    mov.l @(r0,r10),r6
    bsr put_dig
    mov r8,r7                   ; shown unless 0
    mov r9,r5
    add #3,r5
    mov r14,r0
    shll2 r0
    mov.l @(r0,r10),r6
    mov r8,r7
    bsr put_dig
    or r14,r7                   ; shown unless hundreds and tens are 0
    mov r9,r5
    add #2,r5
    mov r13,r0
    shll2 r0
    mov.l @(r0,r10),r6
    bsr put_dig
    mov #1,r7
    mov r9,r5
    add #1,r5
    mov.l @(4,r15),r6
    add r12,r6                  ; ".d" of the first decimal
    bsr put_dig
    mov #1,r7
    mov r9,r5
    mov.l @r15,r0
    shll2 r0
    mov.l @(r0,r11),r6          ; the second decimal
    bsr put_dig
    mov #1,r7
bi_out:
    add #8,r15
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,macl
    lds.l @r15+,mach
    lds.l @r15+,pr
    rts
    nop

div10:                          ; r4 -> r0 = r4 / 10, r1 = r4 % 10 (mach / macl clobbered)
    mov.l I_m10,r1
    dmulu.l r1,r4
    sts mach,r0
    shlr2 r0
    shlr r0
    mov r0,r1
    shll2 r1
    add r0,r1
    add r1,r1
    neg r1,r1
    rts
    add r4,r1

put_dig:                        ; r5 = node index, r6 = image id, r7 = shown (0: hidden, no image set)
    sts.l pr,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l I_scr,r1
    mov.l @r1,r4
    tst r4,r4
    bt pd_out
    mov.l I_getnode,r1
    jsr @r1
    nop
    tst r0,r0
    bt pd_out
    mov r0,r4
    mov.l @r4,r1
    mov.l @(20,r1),r1           ; node->vtbl +0x14: SetVisible(node, v)
    mov.l @r15,r0
    tst r0,r0
    mov #0,r5
    bt pd_v
    mov #1,r5
pd_v:
    jsr @r1
    nop
    mov.l @r15,r0
    tst r0,r0
    bt pd_out
    mov.l I_scr,r1
    mov.l @r1,r4
    mov.l @(8,r15),r5
    mov.l I_setimg,r1
    jsr @r1
    mov.l @(4,r15),r6
pd_out:
    add #12,r15
    lds.l @r15+,pr
    rts
    nop

I_5000:
    .word 5000
I_dota:
    .word {DOTA}
I_dotb:
    .word {DOTB}
I_sxoff:
    .word {SX_OFF}
I_sxon:
    .word {SX_ON}
.align 4
I_next:
    .long {QB_INFO:#x}
I_copy:
    .long {COPY:#x}
I_dbg:
    .long {DBG:#x}
I_m10000:
    .long 0xd1b71759
I_m10:
    .long 0xcccccccd
I_biga:
    .long {BIGA:#x}
I_bigb:
    .long {BIGB:#x}
I_smalla:
    .long {SMALLA:#x}
I_smallb:
    .long {SMALLB:#x}
I_scr:
    .long {SCR:#x}
I_getnode:
    .long {GETNODE:#x}
I_setimg:
    .long {SETIMG:#x}
I_want:
    .long {WANT:#x}
I_applied:
    .long {APPLIED:#x}
I_pend:
    .long {PEND:#x}
I_bdbg:
    .long {BDBG:#x}
{LOCK_ILIT}
; ================================================================ the node layout of the mode APPLIED
; NODE_TAB: box x / x2 = x + w and the RAM record's x; POINT_TAB: box, record x / y / image, SetImage; each node's first
; kind-0x14 ancestor marked for a redraw. A node that does not exist (no screen) gets its RAM record only.
bp_relayout:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l R_applied,r1
    mov.l @r1,r11
    shll2 r11                   ; 4 x APPLIED: the mode's (x, w) in a NODE_TAB entry
    mov.l R_ntab,r8
    mov #{NNODE},r9
br_loop:
    mov.l @(4,r8),r10           ; the RAM record
    mov r8,r1
    add #8,r1
    add r11,r1
    mov.w @r1,r12
    extu.w r12,r12              ; x
    add #2,r1
    mov.w @r1,r13
    extu.w r13,r13              ; w
    mov r12,r0
    mov.w r0,@(8,r10)           ; the RAM record's x (a rebuilt panel takes it)
    mov.l R_scr,r1
    mov.l @r1,r4
    tst r4,r4
    bt br_next
    mov.w @r8,r5
    mov.l R_getnode,r1
    jsr @r1
    nop
    tst r0,r0
    bt br_next
    mov r0,r4
    mov r12,r0
    mov.w r0,@(24,r4)
    add r13,r0
    mov.w r0,@(28,r4)
    bsr bp_mark
    nop
br_next:
    add #16,r8
    dt r9
    bf br_loop
    mov.l R_ptab,r8
    mov #{NPOINT},r9
    mov r11,r12
    add r11,r12
    add r11,r12                 ; 12 x APPLIED
    add #8,r12                  ; the mode's (x, y, w, h, id) in a POINT_TAB entry
bp_ploop:
    mov r8,r10
    add r12,r10
    mov.l @(4,r8),r1            ; the RAM record: x, y, image
    mov.w @r10,r0
    mov.w r0,@(8,r1)
    mov.w @(2,r10),r0
    mov.w r0,@(10,r1)
    mov.w @(8,r10),r0
    extu.w r0,r0
    mov.l r0,@(12,r1)
    mov.l R_scr,r1
    mov.l @r1,r4
    tst r4,r4
    bt bp_pnext
    mov.w @r8,r5
    mov.l R_getnode,r1
    jsr @r1
    nop
    tst r0,r0
    bt bp_pnext
    mov r0,r4
    mov.w @r10,r0
    extu.w r0,r1
    mov.w r0,@(24,r4)           ; x
    mov.w @(4,r10),r0
    add r1,r0
    mov.w r0,@(28,r4)           ; x + w
    mov.w @(2,r10),r0
    extu.w r0,r1
    mov.w r0,@(26,r4)           ; y
    mov.w @(6,r10),r0
    add r1,r0
    mov.w r0,@(30,r4)           ; y + h
    bsr bp_mark
    nop
    mov.l R_scr,r1
    mov.l @r1,r4
    mov.w @r8,r5
    mov.w @(8,r10),r0
    mov.l R_setimg,r1
    jsr @r1
    extu.w r0,r6                ; SetImage(screen, node, the mode's image)
bp_pnext:
    add #32,r8
    dt r9
    bf bp_ploop
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop

bp_mark:                        ; r4 = node: its first ancestor of kind 0x14 (itself included) gets +0x58 = 1 (redraw)
    mov r4,r2
mk_up:
    mov.b @(4,r2),r0
    cmp/eq #20,r0
    bt mk_set
    mov.l @(8,r2),r2
    tst r2,r2
    bf mk_up
    rts
    nop
mk_set:
    mov #88,r0
    mov #1,r3
    rts
    mov.l r3,@(r0,r2)

; ================================================================ the touch table words of the mode APPLIED
; written through their P1 address, each line pushed (ocbp), one synco: the dispatcher reads the P2 alias 0xa80d5d38
bp_rtouch:
    mov.l R_ttab,r1
    mov #{NTOUCH},r3
    mov.l R_applied,r2
    mov.l @r2,r2
    shll2 r2
    add #4,r2                   ; the mode's value in a TOUCH_TAB entry
rt_loop:
    mov.l @r1,r6
    mov r2,r0
    mov.l @(r0,r1),r7
    mov.l r7,@r6
    .word 0x06a3                ; ocbp @r6
    dt r3
    bf/s rt_loop
    add #12,r1
    .word 0x00ab                ; synco
    rts
    nop

; ================================================================ the static plane objects still to move (PEND)
; each with the stock mover to (stock x + DX in ON, stock y): moved or no object -> done; refused (r0 != 0: the 2D library
; not ready, a locked object) -> kept for the next frame, the readout gets (index << 8 | r0) and a count
bp_planes:
    mov.l P_pend,r1
    mov.l @r1,r0
    tst r0,r0
    bt pl_ret
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l P_ptab,r8
    mov #0,r9                   ; index
    mov #1,r10                  ; its bit
pl_loop:
    mov.l P_pend,r1
    mov.l @r1,r0
    tst r10,r0
    bt pl_next
    mov.l @r8,r1
    mov.l @r1,r4                ; the object
    tst r4,r4
    bt pl_done                  ; none now: its later create goes through bp_create
    mov.w @(4,r8),r0
    extu.w r0,r1                ; stock x
    mov.l P_applied,r2
    mov.l @r2,r2
    tst r2,r2
    bt pl_x
    add #{DX},r1
pl_x:
    mov.w @(6,r8),r0
    extu.w r0,r2                ; stock y
    add #-8,r15
    mov.l r1,@r15
    mov.l r2,@(4,r15)
    mov.l P_move,r1
    jsr @r1
    nop
    add #8,r15
    tst r0,r0
    bt pl_done
    mov.l P_bdbg,r1
    mov r9,r2
    shll8 r2
    or r0,r2
    mov.l r2,@(8,r1)
    mov.l @(12,r1),r0
    add #1,r0
    bra pl_next
    mov.l r0,@(12,r1)
pl_done:
    mov.l P_pend,r1
    mov.l @r1,r0
    not r10,r2
    and r2,r0
    mov.l r0,@r1
pl_next:
    add #8,r8
    add #1,r9
    shll r10
    mov r9,r0
    cmp/eq #{NPLANE},r0
    bf pl_loop
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
pl_ret:
    rts
    nop
.align 4
R_applied:
    .long {APPLIED:#x}
R_ntab:
    .long {NODE_TAB:#x}
R_ptab:
    .long {POINT_TAB:#x}
R_ttab:
    .long {TOUCH_TAB:#x}
R_scr:
    .long {SCR:#x}
R_getnode:
    .long {GETNODE:#x}
R_setimg:
    .long {SETIMG:#x}
P_pend:
    .long {PEND:#x}
P_ptab:
    .long {PLANE_TAB:#x}
P_applied:
    .long {APPLIED:#x}
P_move:
    .long {MOVE:#x}
P_bdbg:
    .long {BDBG:#x}

; ================================================================ the plane object create / the position lines' move
; bp_create on the 9 create literals (the overview's 8, the needle line's): in ON params +28 (x) + DX for the call, the
; params given back as the caller built them, r0 = the create's result (the create reads no stack argument)
bp_create:
    mov.l C_applied,r0
    mov.l @r0,r0
    tst r0,r0
    bt bc_stock
    sts.l pr,@-r15
    mov.l r5,@-r15
    mov.l @(28,r5),r0
    add #{DX},r0
    mov.l r0,@(28,r5)
    mov.l C_create,r0
    jsr @r0
    nop
    mov.l @r15+,r5
    mov.l @(28,r5),r1
    add #{NEGDX},r1
    mov.l r1,@(28,r5)
    lds.l @r15+,pr
    rts
    nop
bc_stock:
    mov.l C_create,r0
    jmp @r0
    nop
; bp_move on the move literal of the two position lines: in ON the caller's x (@r15, built afresh before every call) + DX
bp_move:
    mov.l C_applied,r1
    mov.l @r1,r1
    tst r1,r1
    bt bm_go
    mov.l @r15,r1
    add #{DX},r1
    mov.l r1,@r15
bm_go:
    mov.l C_move,r1
    jmp @r1
    nop
.align 4
C_applied:
    .long {APPLIED:#x}
C_create:
    .long {CREATE:#x}
C_move:
    .long {MOVE:#x}

; ================================================================ the touch chain head: r4 touching, r5 x, r6 y, r7 keys
; a new touch (latch 0x1e) in the BPM box of the mode shown takes the region (REG), flips WANT and packs the flash
; settings record (bp_pack heads its chain); held on it: swallowed; a release, another region, the search keyboard up
; (or the Filter's BPM keypad strip): on to the previous head with r4..r7 unchanged
bp_touch:
    tst r4,r4
    bt bt_prev                  ; a release: the stock resets the region
    mov.l T_region,r1
    mov.l @r1,r0
    cmp/eq #{REG},r0
    bt bt_held                  ; still held on the BPM box
    cmp/eq #0x1e,r0
    bf bt_prev                  ; held on another region
    mov.l T_ui,r1
    mov #{KBD_OFF},r0
    mov.l @(r0,r1),r0
    tst r0,r0
    bf bt_prev                  ; the search keyboard is up (its keys cover the info bar)
{FILTER_TOUCH}{LOCK_TOUCH}    mov.l T_applied,r1
    mov.l @r1,r0
    tst r0,r0
    mov.w T_x0off,r1
    bt/s bt_r
    mov #{TW_OFF},r2
    mov.w T_x0on,r1
    mov #{TW_ON},r2
bt_r:
    mov r5,r3
    sub r1,r3
    cmp/hs r2,r3
    bt bt_prev                  ; x outside
    mov.w T_y0,r1
    mov r6,r3
    sub r1,r3
    mov #{TH},r2
    cmp/hs r2,r3
    bt bt_prev                  ; y outside
    mov.l T_region,r1
    mov #{REG},r0
    mov.l r0,@r1                ; ours
    mov.l T_want,r1
    mov.l @r1,r0
    and #1,r0
    xor #1,r0
    mov.l r0,@r1                ; the other mode
{LOCK_SET}    sts.l pr,@-r15
    mov.l r14,@-r15
    mov.l T_fpm,r14
    mov.l T_recpack,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1                     ; the flash settings record (bp_pack heads its chain: byte 5 bit 5)
    nop
    mov.l @r15+,r14
    lds.l @r15+,pr
bt_held:
    rts
    nop
bt_prev:
    mov.l T_prev,r1
    jmp @r1
    nop
T_x0off:
    .word {TX_OFF}
T_x0on:
    .word {TX_ON}
T_y0:
    .word {TY}
.align 4
T_region:
    .long {REGION:#x}
T_ui:
    .long {UISTATE:#x}
T_applied:
    .long {APPLIED:#x}
T_want:
    .long {WANT:#x}
T_recpack:
    .long {REC_PACK:#x}
T_fpm:
    .long {FPM:#x}
T_prev:
    .long {TOUCH_PREV:#x}
{FILTER_LIT}{LOCK_LIT}
; ================================================================ the settings record: byte 5 bit 5 (r0..r3 only)
bp_pack:                        ; packer entry: byte 5 bit 5 of the CURRENT record = WANT, the rest kept
    mov.l K_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; r2 = index * 40
    mov.l K_buf,r1
    add r1,r2                   ; r2 -> record buffer
    mov.l K_want,r1
    mov.l @r1,r3
    mov #1,r0
    and r0,r3
    shll2 r3
    shll2 r3
    shll r3                     ; r3 = (WANT & 1) << 5
    mov.b @(5,r2),r0
    and #223,r0                 ; clear bit 5
    or r3,r0
    mov.b r0,@(5,r2)
    mov.l K_pnext,r0
    jmp @r0
    nop
bp_unpack:                      ; reader: record bytes r4, flag r5 (0 = no record) -> WANT = byte 5 bit 5
    mov #0,r3
    tst r5,r5
    bt bu_put
    mov.b @(5,r4),r0
    shlr2 r0
    shlr2 r0
    shlr r0
    and #1,r0
    mov r0,r3
bu_put:
    mov.l K_want,r1
    mov.l r3,@r1
    mov.l K_unext,r0
    jmp @r0
    nop
.align 4
K_idx:
    .long {REC_IDX:#x}
K_buf:
    .long {REC_BUF:#x}
K_want:
    .long {WANT:#x}
K_pnext:
    .long {PNEXT:#x}
K_unext:
    .long {UNEXT:#x}
""".format(SDW=SDW, SDH=SDH, PW=PW, PH=PH, DW=DW, DW2=2 * DW, DX6=DOT_DIGIT_AT[0], DX6B=2 * DOT_DIGIT_AT[0],
           PY=DOT_POINT_AT[1], NPIX=DW * DH, POFF=2 * (DOT_POINT_AT[1] * DW + DOT_POINT_AT[0]),
           DBYTES=2 * DW * DH, LOCK_TICK=LOCK_TICK, LOCK_ILIT=LOCK_ILIT, FILTER_TOUCH=FILTER_TOUCH,
           LOCK_TOUCH=LOCK_TOUCH, LOCK_SET=LOCK_SET, FILTER_LIT=FILTER_LIT, LOCK_LIT=LOCK_LIT,
           **{k: v for k, v in sym.items()})
a = Asm(CODE, USYM)
a.src(asm + UNPACK)
code = a.assemble()
# no PC-relative load / mova / branch in a delay slot: the SH-4A raises a slot illegal instruction exception (0x1a0)
_DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
_PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) == 0xc700 or _DELAYED(w) or (w & 0xff00) in (0x8900, 0x8b00)
_ins = [(pc, int.from_bytes(d, 'little')) for pc, d, line in a.listing if len(d) == 2 and not line.startswith('.')]
for (p0, w0), (p1, w1) in zip(_ins, _ins[1:]):
    assert not (_DELAYED(w0) and p1 == p0 + 2 and _PCREL(w1)), f"illegal delay slot at {p1:#x} ({w1:04x} after {w0:04x})"
assert len(code) <= 0xa00, f"code too large ({len(code)})"
put_bytes(CODE, code)
L = a.labels
for k, s_ in enumerate(STORE):
    s_['desc'] = DDESC if s_['name'] == 'dot' else CLS + 48 * k
    cut, kk = (CUT_TAB[s_['name']], CUTS[s_['name']][1]) if s_['name'] in CUT_TAB else (0, 0)
    put_bytes(s_['desc'], struct.pack('<12I', s_['id0'], s_['n'], s_['w0'], s_['w1'], s_['h'], len(s_['sources']),
                                      s_['srctab'], L[UP[s_['name']] + '_unp'], s_['slot'], s_['rec'], cut, kk))
for lo, hi in ZERO + ZERO_INSTD:                # the narrow originals: no longer read
    put_bytes(lo, bytes(hi - lo))

# ------------------------------------------------------------------------------------------------ hooks
# (pool / chain words only: every node record, touch word and plane immediate of the image stays the input's = OFF)
HOOKS = [(ACC_LIT, ACC_PREV, 'bp_acc'), (INFO_POOL, QB_INFO, 'bp_info'), (TOUCH_LIT, TOUCH_PREV, 'bp_touch'),
         (REC_PACK + 6, PACK_NEXT, 'bp_pack'), (REC_UNPACK + 8, UNPACK_NEXT, 'bp_unpack')] + \
    [(lit, CREATE, 'bp_create') for lit, user in CREATE_LITS] + [(NEEDLE_LIT, CREATE, 'bp_create'), (MOVE_LIT, MOVE, 'bp_move')]
for at, old, lab in HOOKS:
    assert u32(at) == old
    put32(at, L[lab])
# FINE TEMPO (built before this stage): its two VAR_BP words, each holding its placeholder, get WANT
TEMPO_WORDS = []
if tempo is not None and tempo.get('FINE'):
    assert tempo.get('VAR_BP') is None and len(tempo['BP_POOL']) == 2 == len(tempo['BP_PLACEHOLDER']), "FINE TEMPO syms"
    for w, ph in zip(tempo['BP_POOL'], tempo['BP_PLACEHOLDER']):
        assert w % 4 == 0 and u32(w) == ph, f"FINE TEMPO VAR_BP word {w:#x}: {u32(w):#x}, not its placeholder {ph:#x}"
        put32(w, WANT)
        TEMPO_WORDS.append([w, ph])
# the words the code rewrites or reads at run time (owners.RUNTIME): (address, size, value in the image, kind, name);
# kind 'image' = the image word itself is rewritten (the touch words), 'ram' = its RAM copy at +D is rewritten (node
# records), 'read' = only read into a table at build time (the static plane objects' x immediates)
RUNTIME = [[a, 4, o, 'image', f'touch word {a:#x}'] for a, o, n_ in TOUCH] + \
    [[r + 8, 2, x0, 'ram', f'node {n} x'] for n, r, x0, x1 in MOVES] + \
    [[r + 8, 4, POINT_XY[0] | POINT_XY[1] << 16, 'ram', f'point node {n} x, y'] for n, r in POINT_NODE.values()] + \
    [[r + 12, 4, POINT[c], 'ram', f'point node {n} image'] for c, (n, r) in POINT_NODE.items()] + \
    [[site, 2, imm, 'read', f'plane object {name} x'] for name, hv, site, imm, x, y, yq in PLANE_TAB]
assert all(struct.unpack_from('<H' if sz == 2 else '<I', src, ad - B)[0] == v for ad, sz, v, k_, n_ in RUNTIME)

open(_args[1], 'wb').write(img)
own = dict(labels=L, AREA=AREA, AREA_END=AREA_END, CODE=[CODE, CODE + len(code)], CLS=CLS, DDESC=DDESC, DOT0=DOT0,
           DSMALL=DSMALL, ACC_PREV=ACC_PREV, QB_INFO=QB_INFO,
           VAR_BP=WANT, APPLIED=APPLIED, PEND=PEND, LOCK=LOCK, BP_LOCK=BP_LOCK, DBG=BDBG, NFLAG=NFLAG,
           NODE_TAB=[NODE_TAB, [list(r) for r in NODE_ROWS]], POINT_TAB=[POINT_TAB, [[n, rr, list(o_), list(w_)]
                                                                                    for n, rr, o_, w_ in POINT_ROWS]],
           TOUCH_TAB=[TOUCH_TAB, [list(r) for r in TOUCH_ROWS]],
           PLANE_TAB=[PLANE_TABA, [[name, hv, site, imm, x, y] for name, hv, site, imm, x, y, yq in PLANE_TAB]],
           CUTS={k: [v, CUTS[k][1]] for k, v in CUT_TAB.items()}, SENTINEL=SENTINEL,
           chain=dict(pack=PACK_NEXT, unpack=UNPACK_NEXT), TOUCH_PREV=TOUCH_PREV, REG=REG, REGION_VAR=REGION_VAR,
           TAP=dict(TAP, y=TAP_Y, h=TAP_H), FILTER=dict(FS_MODE=s19['FS_MODE'], FC=s19['FC'], F_EDIT=F_EDIT) if s19 else None,
           STORE=[dict(name=s_['name'], id0=s_['id0'], n=s_['n'], w0=s_['w0'], w1=s_['w1'], h=s_['h'], desc=s_['desc'],
                       sources=s_['sources'], srctab=s_['srctab'], slot=s_['slot'], rec=s_['rec'], last=s_['last'],
                       ctab=s_['ctab'], streams=s_['saddr'], lists=s_['lists'], base_of=s_['base_of'],
                       lz=sum(map(len, s_['streams'])), unp=L[UP[s_['name']] + '_unp']) for s_ in STORE],
           MAPS={k: v for k, v in MAPS.items() if k != 'frame'}, FRAME_MAP=FRAME_MAP,
           DOT_DIGIT_AT=DOT_DIGIT_AT, DOT_POINT_AT=DOT_POINT_AT,
           ZERO=[list(z) for z in ZERO], MOVES=MOVES, POINT_NODE=POINT_NODE, TOUCH=TOUCH,
           KEEP=KEEP, TOUCH_KEEP=TOUCH_KEEP, SIGN_BASE=SIGN_BASE, SIGN_NODES=SIGN_NODES, QX=QX, LINE_SITES=LINE_SITES,
           CREATE_LITS=[lit for lit, u in CREATE_LITS], NEEDLE_LIT=NEEDLE_LIT, MOVE_LIT=MOVE_LIT, CREATE=CREATE, MOVE=MOVE,
           CROSS=dict({'s15b': [[NEEDLE_LIT, NEEDLE_LIT + 4]],
                       's15c': [list(z) for z in ZERO_INSTD]},
                      **({'s15j': [[w, w + 4] for w, ph in TEMPO_WORDS]} if TEMPO_WORDS else {})),
           TEMPO_WORDS=TEMPO_WORDS,
           HOOKS=[[at, old, lab] for at, old, lab in HOOKS], RUNTIME=RUNTIME,
           hooks=dict(acc=ACC_LIT, info=INFO_POOL, touch=TOUCH_LIT, pack=REC_PACK + 6, unpack=REC_UNPACK + 8,
                      create=[lit for lit, u in CREATE_LITS] + [NEEDLE_LIT], move=MOVE_LIT))
out = dict(syms_in)                             # Key Shift's keys carried on (stage 19c / 24 read them), END moved
out.update(END=AREA_END, img_end=AREA_END, bp=own)
json.dump(out, open(_args[1] + '.syms.json', 'w'), indent=1)
print(f"bpm2: area {AREA:#x}..{AREA_END:#x}, code {CODE:#x}..{CODE + len(code):#x} ({len(code)} B), VAR_BP {WANT:#x} "
      f"(record byte 5 bit 5, default OFF), APPLIED {APPLIED:#x}; lookup in front of {ACC_PREV:#x}, info pass after "
      f"{QB_INFO:#x}, touch head in front of {TOUCH_PREV:#x} (region {REG:#x}{', Filter keypad' if s19 else ''}"
      f"{', BP_LOCK %d' % BP_LOCK if BP_LOCK else ''}), record chain in front of {PACK_NEXT:#x} / {UNPACK_NEXT:#x}; "
      f"{'FINE TEMPO words %s = VAR_BP; ' % ' / '.join(hex(w) for w, ph in TEMPO_WORDS) if TEMPO_WORDS else ''}"
      f"{len(NODE_ROWS)} + {len(POINT_ROWS)} nodes, {len(TOUCH_ROWS)} touch words, {len(PLANE_ROWS)} plane objects, "
      f"{len(CREATE_LITS) + 1} create literals + the move literal wrapped; ids .d {DOT0:#x}..{DOT0 + 19:#x}, "
      f"{sum(len(x['images']) for x in STORE)} images {sum(2 * len(p) for x in STORE for p in x['images'])} B -> "
      f"{sum(len(st) for x in STORE for st in x['streams'])} B streams, originals zero-filled "
      f"{sum(b - a for a, b in ZERO + ZERO_INSTD)} B")
print("sha256", hashlib.sha256(img).hexdigest())
