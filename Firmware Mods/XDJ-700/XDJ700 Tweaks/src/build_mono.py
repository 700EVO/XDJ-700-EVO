"""XDJ-700 v1.15: MONO WAVEFORM COLOR, the blue look's base colour as a UTILITY row.

Combined-only stage s15h (after s15g_logo, before s16): NOT part of the Tweaks make.sh chain, which has no Colored
Waveforms stages - this stage recolours the Colored Waveforms' blue look (s04 GRAD14, s06 BLUE1 / BLUE2) and the stock
palettes those renderers read, and puts its row under the Tweaks QUANTIZE BEAT VALUE row (s11).  Why here and not in the
Colored Waveforms project: what it ADDS is a Tweaks thing (a UTILITY row cloned from build_brake.py's template, a field of
the flash settings record chained like stages 1 / 10..13, the Tweaks interpreter tests); the tables it rewrites at run
time it only READS at build time, each found in the input image and asserted (no syms of other stages, no env knob).
See ../docs/mono_FINDINGS.md.

What it does
------------
* UTILITY row "MONO WAVEFORM COLOR" directly under QUANTIZE BEAT VALUE, values (all caps):
  PINK, RED, ORANGE, YELLOW, GREEN, AQUA, BLUE (DEFAULT), PURPLE, USB BACKGROUND.  PINK .. PURPLE but BLUE are the
  stock BACKGROUND COLOR strings (pointer table data ROM 0x08e3c24c entries 1..8, asserted); "BLUE (DEFAULT)" and
  "USB BACKGROUND" are this stage's own strings.  Default BLUE (DEFAULT) = today's blue look, byte for byte.
* State MC (byte) = the code K: the stick's ColorID numbering, 1 PINK .. 6 AQUA, 7 BLUE (DEFAULT), 8 PURPLE, and 9 USB
  BACKGROUND (row index = K - 1).  Kept on the player only: flash settings record byte 6 bits 4..6 = v and byte 7 bit 3
  = e (docs: Combined docs/SETTINGS_RECORD.md).  The stock settings task's boot loader
  FUN_08c5be40 owns byte 6 bit 0 (1 = erase the sector + the ROM default record: EVERY setting lost) and reads bits 4..6
  as the record's format version (0 / 1 = migrate: bytes 4..5 rewritten; >= 2 kept), so byte 6 bit 0 is always 0 and v
  is always 2..7; 6 values for 9 codes, so the PLAYHEAD player copy's bit (byte 7 bit 3, unused as build_wcp.py
  has PLAYER_COPY = False) is the extra bit e.  (v, e): BLUE (DEFAULT) (2, 0), PINK (4, 0), USB BACKGROUND (5, 0),
  ORANGE (6, 0), RED (7, 0), YELLOW (2, 1), GREEN (3, 1), AQUA (4, 1), PURPLE (5, 1); the four e = 0 colours PINK /
  ORANGE / BLUE (DEFAULT) / USB BACKGROUND keep the byte-6 patterns of the earlier encoding (the ones the stock
  loader kept).  The ROM default record (byte 6 0x22), a reset (r5 = 0), the stale bit 4 an older build left
  (0x32, e = 0) and every unused pattern read as BLUE (DEFAULT).  PLAYER_COPY = True in build_wcp.py is refused (the bit
  would have two owners).  (The code must not set byte 6 bit 0 or make v = 0: the stock loader would wipe / migrate the
  record at the next boot.)
* USB BACKGROUND: the loaded track's source medium's BACKGROUND COLOR (stDevProperty.ColorID = media record +0x7c):
  TRKP = 0 (own media / no track) -> this player's USB record (0, 3), byte 0x0a8be91c; a LINK track -> the source's
  record 0x0a8be6b4 + TRKP * 0x3fc + TRKS * 0xa4 + 0x7c, only for TRKP <= 0x44 and TRKS < 6; TRKP / TRKS (build_link.py's
  load latch, 0x080fc00e / f) read with ONE mov.w (the latch writes them inside an IMASK section).  ColorID 1..8 -> that
  colour, 7 (BLUE) / 0 / anything else -> BLUE (DEFAULT).
* Rendering (approach C, all in the GUI task): mono_sync resolves the colour to one of 8 table sets (0 = the stock tables
  = BLUE (DEFAULT)) and, only when that set is not the one APPLIED, copies it over the five tables the blue look reads:
  the detail and PERFORM palettes (data RAM 0x0e736150 / 0x0e735fa8), the stock no-PWV4 overview palette (0x0e7355e0,
  index 0..11; index 12 is a stock variable and stays), s06's BLUE1 / BLUE2 and s04's GRAD14.  APPLIED starts at 0 with
  the stock tables in place: with BLUE (DEFAULT) nothing is ever written.  mono_sync runs from three wrappers on the
  memset pool words of the three blue renderers (detail FUN_08dc39b6 0x08dc3b44, PERFORM FUN_08dc2754 / its GUI caller
  FUN_08dc217e 0x08dc2808, overview FUN_08dbc230 0x08dbc3fc): push pr, bsr mono_sync, pop pr, jmp to the word's old
  value (the stock memset 0x08e1d954), so memset gets its arguments untouched.  mono_sync uses r0..r3 and T only (no
  MACL / MACH - the renderers keep MACL across calls -, no FPU, no call); the copy path saves r4..r7 itself.
* The 7 generated sets (mono_colours.py): OKLCh hue rotation onto the stock bar picture's colour with a per-colour lift
  and a contrast floor, each table keeping its distinct shades and OKLab-L order (asserted here; the bytes pinned in
  SETS_SHA).  Loop / region rows, hot cue colours, RGB and 3Band themselves are untouched; RGB / 3Band tracks without
  colour data fall back to the MONO colour (the same tables).

usage: build_mono.py <in app (s15g)> <out app>
"""
import sys, os, struct, hashlib, json, array
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import mono_colours as MC_

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc                       # data RAM - data ROM
# ------------------------------------------------------------------------------------------------ stock / earlier stages
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK = 0x08d6a230
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
RECSZ = 0x34
DISP_SRC, DISP_LEN = 0x08dd0ee4, 0xb0
COMMIT_SRC, COMMIT_LEN = 0x08dd1bf4, 0x28
OLD_GETTER, OLD_SETTER = 0x08cf43f8, 0x08cf43ec
LABEL_SLIP = 0xa80d48d2
LABEL_TEXT, ABOVE = "MONO WAVEFORM COLOR", "QUANTIZE BEAT VALUE"
BG_STR_TAB = 0x08e3c24c                          # data ROM: BACKGROUND COLOR strings, entries 0..8 (a slice of a bigger
BG_NAMES = ['DEFAULT COLOR', 'PINK', 'RED', 'ORANGE', 'YELLOW', 'GREEN', 'AQUA', 'BLUE', 'PURPLE']   # array: 0..8 only)
BAR_TAB, IMG_TAB = 0x08e61e04, 0x08100000       # bar ids per ColorID (12-byte rows, column 2); image records (44 B)
BAR_IDS = [0x328, 0x32e, 0x330, 0x32d, 0x331, 0x32c, 0x329, 0x32a, 0x32f]   # stock column 2, ColorID 0..8
MB_ID0 = 0x980                                   # the font stage's (s15) main bar ids in column 2 (its syms MB_ID0)
BAR565 = {'PINK': 0x9933, 'RED': 0x9000, 'ORANGE': 0x9260, 'YELLOW': 0x9402, 'GREEN': 0x0360, 'AQUA': 0x0371,
          'BLUE': 0x00f0, 'PURPLE': 0x6011}      # each bar picture's most frequent pixel (stock; pinned)
MEMSET = 0x08e1d954
POOLS = {0x08dc3b44: [0x08dc39ca], 0x08dc2808: [0x08dc25ae, 0x08dc2768, 0x08dc277a], 0x08dbc3fc: [0x08dbc28a]}
POOL_FN = {0x08dc3b44: 'FUN_08dc39b6 (detail)', 0x08dc2808: 'FUN_08dc2754 (PERFORM) + FUN_08dc217e',
           0x08dbc3fc: 'FUN_08dbc230 (overview)'}
PAL_D, PAL_P, PAL_FB = 0x0e736150, 0x0e735fa8, 0x0e7355e0          # data RAM
LIT_PAL_D, LIT_PAL_P, LIT_PAL_FB = 0x080fc048, 0x080fe04c, 0x08dbc5c0   # their only literals (s04, s07, stock)
LIT_BLUE1, LIT_BLUE2 = 0x080fdafc, 0x080fdb00     # s06 L_blue1 / L_blue2
GRAD_SITE_D, GRAD_LIT_D, GRAD_SITE_P, GRAD_LIT_P = 0x08dc3bde, 0x08dc3bec, 0x08dc2986, 0x08dc2994
TRKCOLP, DEVSET_COLOR = 0x080fc008, 0x0a8be93a   # build_rgb.py's TRK block: +6 TRKP, +7 TRKS
DEVREC, OWNREC = 0x0a8be6b4, 0x0a8be91c          # FUN_08cf490a(p, s) base; (0, 3) + 0x7c = this player's USB ColorID
COLORID = 0x7c
STOCK = {'pal': [0x09f1, 0x0af7, 0x037f, 0x0d5e, 0x55be, 0x757f, 0x757f, 0xcf3f],
         'fb': [0x42d3, 0x42d3, 0x42d3, 0x42d3, 0x6d1e, 0x6d1e, 0x00cc, 0x01d3, 0x0279, 0x031f, 0x03fb, 0x03ff],
         'r1': [0x0a4e, 0x0b11, 0x0377, 0x0c55, 0x5c95, 0x6c97, 0x6c97, 0x9d77],
         'r2': [0x1313, 0x1417, 0x0c9f, 0x15dd, 0x7e1c, 0x961f, 0x961f, 0xd75f],
         'g14': [(j << 5) | j for j in range(14)]}
# ------------------------------------------------------------------------------------------------ the row
CODES = [('PINK', 1), ('RED', 2), ('ORANGE', 3), ('YELLOW', 4), ('GREEN', 5), ('AQUA', 6), ('BLUE (DEFAULT)', 7),
         ('PURPLE', 8), ('USB BACKGROUND', 9)]  # (text, code K) in row order: row index = K - 1
K_DEFAULT, K_USB = 7, 9
SET_NAMES = ['BLUE'] + MC_.GENERATED            # set 0 = the stock tables (BLUE (DEFAULT), and ColorID 7 BLUE)
SETIDX = [0, 1, 2, 3, 4, 5, 6, 0, 7]            # resolved ColorID 0..8 -> set (0 / 7 -> the stock set)
LAYOUT = [('pal', 0, 8), ('pal2', 16, 8), ('fb', 32, 12), ('r1', 56, 8), ('r2', 72, 8), ('g14', 88, 14)]   # (table, byte offset, n)
SETLEN = 116


# the stock boot loader FUN_08c5be40 (settings task init, flash 0x7F0000 -> shadow 0x0a4fd0f4,
# before the boot unpack FUN_08d69ab0) tests record byte 6: bit 0 = 1 -> erase the sector + the ROM default record (every
# setting, stock and mod, reset); v = bits 4..6 = 0 / 1 -> format migration (bytes 4..5 = 95 04, v = 2, record rewritten);
# v >= 2 -> kept.  So MONO keeps bit 0 = 0 and v in 2..7 for every code, and takes e = byte 7 bit 3 as its 4th bit.
VE = {7: (2, 0), 1: (4, 0), 9: (5, 0), 3: (6, 0), 2: (7, 0),          # BLUE (DEFAULT), PINK, USB BACKGROUND, ORANGE, RED
      4: (2, 1), 5: (3, 1), 6: (4, 1), 8: (5, 1)}                     # YELLOW, GREEN, AQUA, PURPLE
M6, M7 = 0x71, 0x08              # the record bits MONO owns: byte 6 bits 0 (kept 0) / 4..6, byte 7 bit 3
OLD_SAFE = {1: 0x40, 3: 0x60, 7: 0x20, 9: 0x50}   # the earlier byte-6 patterns the stock loader kept: unchanged


def enc(k):                     # code K -> table byte: v << 4 (-> byte 6 bits 4..6) | e << 3 (-> byte 7 bit 3)
    v, e = VE.get(k if 1 <= k <= 9 else K_DEFAULT, VE[K_DEFAULT])
    return (v << 4) | (e << 3)


def dec(b6, b7):                # record bytes 6 / 7 -> code K (every unused pattern -> BLUE (DEFAULT))
    ve = ((b6 >> 4) & 7, (b7 >> 3) & 1)
    return next((k for k, x in VE.items() if x == ve), K_DEFAULT)


def dec_index(i):               # the unpacker's table index i = v | (b7 & 8) -> K
    return dec((i & 7) << 4, i & 8)


assert all(dec(enc(k) & M6, enc(k) & M7) == k for k in range(1, 10)) and enc(K_DEFAULT) == 0x20
assert len({VE[k] for k in range(1, 10)}) == 9 and sorted(VE) == list(range(1, 10))
for k in range(16):             # every byte the packer can write (K & 15): the stock loader keeps the record
    t = enc(k)
    assert t & ~(M6 | M7) == 0 and t & 1 == 0 and (t >> 4) & 7 >= 2, f"MONO code {k}: {t:#04x} would trip the stock loader"
assert dec(0x22, 0) == dec(0x32, 0) == K_DEFAULT, "ROM default 0x22 / the stale 0x32 -> BLUE (DEFAULT)"
assert all(enc(k) == OLD_SAFE[k] for k in OLD_SAFE), "PINK / ORANGE / BLUE (DEFAULT) / USB BACKGROUND keep their bytes"
# byte 7 bit 3 is build_wcp.py's PLAYHEAD player copy bit when PLAYER_COPY = True: refuse that combination
_WCP = open(os.path.join(HERE, 'build_wcp.py')).read()
if [ln.strip() for ln in _WCP.splitlines() if ln.startswith('PLAYER_COPY')] != ['PLAYER_COPY = False']:
    sys.exit("build_mono.py: build_wcp.py PLAYER_COPY is not False - MONO WAVEFORM COLOR stores its 4th bit in record byte "
             "7 bit 3, the PLAYHEAD player copy's bit (audit T6-0B): the two cannot be built together. Set PLAYER_COPY = "
             "False in build_wcp.py, or leave MONO (stage s15h) out.")

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
AREA = (B + len(img) + 0xfff) & ~0xfff
AREA_END = AREA + 0x1000
img += b'\xff' * (AREA_END - B - len(img))
assert set(img[AREA - B:AREA_END - B]) == {0xff}


def u8(a): return img[a - B]
def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def utf16z(s): return s.encode('utf-16le') + b'\0\0'
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


def ustr(a):
    a &= 0x1fffffff
    s = ''
    while u16(a):
        s += chr(u16(a)); a += 2
    return s


def pc_loads(pool, back=1024):
    return [a for a in range(pool - back, pool, 2)
            if (u16(a) & 0xf000) == 0xd000 and ((a + 4) & ~3) + (u16(a) & 0xff) * 4 == pool]


# ------------------------------------------------------------------------------------------------ the inputs, asserted
words = array.array('I', bytes(src[:len(src) & ~3]))
assert sys.byteorder == 'little'
for pool, users in POOLS.items():
    assert u32(pool) == MEMSET, f"pool word {pool:#x} = {u32(pool):#x}, not the stock memset (another stage hooks it?)"
    assert sorted(pc_loads(pool)) == users, f"pool word {pool:#x}: loaded at {[hex(x) for x in pc_loads(pool)]}"
    refs = [B + 4 * i for i, v in enumerate(words) if v & 0x1fffffff == pool]
    assert not refs, f"a word points at the pool word {pool:#x}: {[hex(x) for x in refs]}"
for lit, ram, rom in ((LIT_PAL_D, PAL_D, 'pal'), (LIT_PAL_P, PAL_P, 'pal'), (LIT_PAL_FB, PAL_FB, 'fb')):
    n = len(STOCK[rom])
    assert u32(lit) == ram and hw(ram - D, n) == STOCK[rom], f"palette {ram:#x} (literal {lit:#x})"
    refs = [B + 4 * i for i, v in enumerate(words) if v == ram]
    assert refs == [lit], f"palette {ram:#x}: literals {[hex(x) for x in refs]} (one reader expected)"
BLUE1, BLUE2 = u32(LIT_BLUE1), u32(LIT_BLUE2)
assert 0x080fd002 <= BLUE1 < BLUE2 < 0x080fe000 and hw(BLUE1, 8) == STOCK['r1'] and hw(BLUE2, 8) == STOCK['r2'], \
    "s06's blue ramps (L_blue1 / L_blue2 at 0x080fdafc / 0x080fdb00)"
for b_ in (BLUE1, BLUE2):
    assert [B + 4 * i for i, v in enumerate(words) if v == b_] in ([LIT_BLUE1], [LIT_BLUE2]), f"ramp {b_:#x}: one literal"
assert hw(GRAD_SITE_D, 7) == [0x60d3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009], "s04's GRAD14 lookup (build_rgb.py)"
assert hw(GRAD_SITE_P, 7) == [0x60b3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009], "s07's GRAD14 lookup (build_perform.py)"
GRAD14 = u32(GRAD_LIT_D)
assert u32(GRAD_LIT_P) == GRAD14 and 0x080fc020 <= GRAD14 < 0x080fc300 - 28 and hw(GRAD14, 14) == STOCK['g14'], "GRAD14"
assert [B + 4 * i for i, v in enumerate(words) if v == GRAD14] == [GRAD_LIT_P, GRAD_LIT_D], "GRAD14: the two literals only"
assert u32(TRKCOLP) == DEVSET_COLOR and u8(TRKCOLP + 6) == 0 and u8(TRKCOLP + 7) == 0, "build_rgb.py's TRK block"
# the ColorID field (stDevProperty +0x7c): the stock record getter's base and bounds, its two writers
assert hw(0x08cf490c, 6) == [0xe244, 0x3426, 0x890f, 0xe206, 0x3523, 0x890c] and u32(0x08cf4a3c) == DEVREC, \
    "FUN_08cf490a: p <= 0x44, s < 6, base 0x0a8be6b4"
assert hw(0x08b8d02e, 4) == [0xe07c, 0x476a, 0x0144, 0x654c], "MY SETTINGS BACKGROUND COLOR pick: mov.b r4,@(124,r1)"
assert hw(0x08cf827a, 2) == [0xe07c, 0x0944], "media response: packet byte -> record +0x7c"
assert DEVREC + 0 * 0x3fc + 3 * 0xa4 + COLORID == OWNREC
# the BACKGROUND COLOR strings and bars
bgs = [u32(BG_STR_TAB + 4 * i) for i in range(9)]
assert [ustr(p) for p in bgs] == BG_NAMES and bgs == [0xa8076c00, 0xa8076c1c, 0xa8076c26, 0xa8076c2e, 0xa8076c3c,
                                                       0xa8076c4a, 0xa8076c56, 0xa8076c60, 0xa8076c6a], "stock BACKGROUND COLOR strings"
bars = {}
for cid, nm in enumerate(BG_NAMES[1:], 1):
    iid = BAR_IDS[cid]                            # the stock bar picture (its pixels stay stock in the image: the font
    assert u16(BAR_TAB + 12 * cid + 4) in (iid, MB_ID0 + cid), cid    # stage only re-points column 2 to its own ids)
    r = IMG_TAB + 44 * iid
    w, h = u16(r + 4), u16(r + 6)
    assert (w, h, u8(r + 24)) == (688, 27, 2), f"bar picture {iid:#x}"
    px = array.array('H', bytes(img[IMG_TAB + u32(r + 32) - B:IMG_TAB + u32(r + 32) + 2 * w * h - B]))
    cnt = {}
    for v in px:
        if v != 0xf81f:
            cnt[v] = cnt.get(v, 0) + 1
    top = max(cnt, key=lambda v: (cnt[v], -v))           # (a tie: the lower value - RED 0x9000 / 0x9800)
    assert top == BAR565[nm], f"{nm} bar {iid:#x}: main colour {top:#06x}"
    bars[nm] = ((top >> 11) << 3, (top >> 5 & 63) << 2, (top & 31) << 3)
# the record hooks are chained (stages 1 / 3b / 5 / 10..13 before this one)
assert hw(REC_PACK, 3) == list(ENTRY_PATCH) and hw(REC_UNPACK, 3) == list(ENTRY_PATCH) and u16(REC_UNPACK + 6) == 0x0009
pack_next, unpack_next = u32(REC_PACK + 6), u32(REC_UNPACK + 8)
# the Utility array (stage 13's copy)
assert len({u32(a) for a in LIT_BASE}) == 1 and len({u32(a) for a in LIT_CNT}) == 1, "Utility literals disagree"
CUR_ARR, CUR_N = u32(LIT_BASE[0]), u32(u32(LIT_CNT[0]))
assert B <= CUR_ARR < B + len(src) and 16 <= CUR_N <= 40

# ------------------------------------------------------------------------------------------------ the colour sets
ref = {k: list(v) for k, v in STOCK.items()}
assert MC_.self_test(ref) == [], "colour model: the identity rotation must give back every reference value"
GEN = MC_.generate(ref, bars)
for nm in MC_.GENERATED:
    bad = MC_.check_set(ref, GEN[nm]['tables'])
    assert not bad, f"{nm}: {bad}"
    assert GEN[nm]['tables'] != GEN['BLUE']['tables']
assert GEN['BLUE']['tables'] == ref
sets_bytes = b''
for nm in SET_NAMES:
    t = GEN[nm]['tables']
    blob = bytearray(SETLEN)
    for f, off, n in LAYOUT:
        struct.pack_into('<%dH' % n, blob, off, *t['pal' if f == 'pal2' else f])
    sets_bytes += bytes(blob)
assert len({sets_bytes[k * SETLEN:(k + 1) * SETLEN] for k in range(len(SET_NAMES))}) == len(SET_NAMES), "sets not distinct"
SETS_SHA = 'ae6f8893164e570b19a4ac78f6d264e9e62c641fa53593a09519acc0af54cb79'   # (pinned after a visual review of the colour sets)
got_sha = hashlib.sha256(sets_bytes).hexdigest()
assert got_sha == SETS_SHA, f"the colour sets changed: {got_sha} (pinned {SETS_SHA}; review the tables, then re-pin)"

# ------------------------------------------------------------------------------------------------ data
cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


MC = alloc(4)                                     # byte: the code K (power-on BLUE (DEFAULT)); +1 APPLIED (set 0)
APPLIED = MC + 1
img[MC - B:MC - B + 4] = bytes([K_DEFAULT, 0, 0, 0])
SETIDX_A = alloc(16); put_bytes(SETIDX_A, bytes(SETIDX + [0] * (16 - len(SETIDX))))
ENC_A = alloc(16); put_bytes(ENC_A, bytes(enc(k) for k in range(16)))     # K & 15 -> v << 4 | e << 3
DEC_A = alloc(16)                                 # index v | (byte 7 & 8) -> K
put_bytes(DEC_A, bytes(dec_index(i) for i in range(16)))
SETP = alloc(4 * len(SET_NAMES))
SETS = alloc(len(sets_bytes)); put_bytes(SETS, sets_bytes)
put_bytes(SETP, b''.join(struct.pack('<I', SETS + k * SETLEN) for k in range(len(SET_NAMES))))
DESC = alloc(8 * len(LAYOUT) + 4)                 # {dst, n halfwords} per table in the set's order, 0-terminated
DST = {'pal': PAL_D, 'pal2': PAL_P, 'fb': PAL_FB, 'r1': BLUE1, 'r2': BLUE2, 'g14': GRAD14}
assert [off for f, off, n in LAYOUT] == [sum(2 * n for f, o, n in LAYOUT[:i]) for i in range(len(LAYOUT))]
assert SETLEN == sum(2 * n for f, o, n in LAYOUT)
put_bytes(DESC, b''.join(struct.pack('<II', DST[f], n) for f, off, n in LAYOUT) + bytes(4))
LABEL = alloc(len(utf16z(LABEL_TEXT)), 2); put_bytes(LABEL, utf16z(LABEL_TEXT))
OWN = {}
for t in ('BLUE (DEFAULT)', 'USB BACKGROUND'):
    OWN[t] = alloc(len(utf16z(t)), 2); put_bytes(OWN[t], utf16z(t))
STRP = []
for t, k in CODES:
    STRP.append(bgs[k] if t in BG_NAMES else 0xa0000000 | OWN[t] & 0x1fffffff)
VALS = alloc(4 * len(CODES))
put_bytes(VALS, b''.join(struct.pack('<I', p) for p in STRP))
assert [ustr(p) for p in STRP] == [t for t, k in CODES]

asm = f"""
; ------------------------------------------------------------------ mono_sync: r0..r3 and T only (no MACL / MACH, no FPU,
; no call; the copy path saves r4..r7 itself).  The resolved set is copied only when it is not APPLIED.
mono_sync:
    mov.l M_mc,r1
    mov.b @r1,r0
    extu.b r0,r0                ; K
    cmp/eq #{K_USB},r0
    bf ms_k
    mov.l M_trk,r1
    mov.w @(6,r1),r0            ; TRKP | TRKS << 8: ONE load (the latch writes both inside an IMASK section)
    extu.b r0,r2                ; TRKP
    tst r2,r2
    bt ms_own
    mov #68,r3
    cmp/hi r3,r2
    bt ms_none                  ; TRKP > 0x44: no such player
    extu.w r0,r0
    shlr8 r0                    ; TRKS
    mov #6,r3
    cmp/hs r3,r0
    bt ms_none                  ; TRKS >= 6: no such slot
    shll2 r0                    ; 4s
    mov r0,r3
    shll2 r0
    shll r0                     ; 32s
    add r0,r3                   ; 36s
    shll2 r0                    ; 128s
    add r0,r3                   ; 164s = s * 0xa4
    mov r2,r0
    shll8 r0
    shll2 r0                    ; 1024p
    shll2 r2                    ; 4p
    sub r2,r0                   ; 1020p = p * 0x3fc
    add r3,r0
    mov.l M_dev,r1              ; 0x0a8be6b4 + 0x7c
    bra ms_col
    mov.b @(r0,r1),r0           ; ColorID of the source medium
ms_own:
    mov.l M_own,r1              ; this player's USB record (0, 3) + 0x7c
    mov.b @r1,r0
ms_col:
    bra ms_k
    extu.b r0,r0
ms_none:
    mov #0,r0
ms_k:                           ; r0 = K or a ColorID: 1..8 a colour, anything else BLUE (DEFAULT)
    mov #9,r1
    cmp/hs r1,r0
    bf ms_idx
    mov #0,r0
ms_idx:
    mov.l M_setidx,r1
    mov.b @(r0,r1),r0           ; the set 0..7
    mov.l M_applied,r1
    mov.b @r1,r2
    cmp/eq r0,r2
    bf ms_copy
    rts                         ; the normal case: nothing changes
    nop
ms_copy:
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov r0,r7                   ; the set
    shll2 r0
    mov.l M_setp,r1
    mov.l @(r0,r1),r4           ; its tables
    mov.l M_desc,r3
ms_tab:
    mov.l @r3+,r5               ; destination (0: done)
    tst r5,r5
    bt ms_done
    mov.l @r3+,r6               ; halfwords
ms_hw:
    mov.w @r4+,r0
    mov.w r0,@r5
    dt r6
    bf/s ms_hw
    add #2,r5
    bra ms_tab
    nop
ms_done:
    mov.l M_applied,r1
    mov r7,r0
    mov.b r0,@r1                ; APPLIED = the set, after the copy
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    rts
    mov.l @r15+,r4
.align 4
M_mc:
    .long {MC:#x}
M_trk:
    .long {TRKCOLP:#x}
M_dev:
    .long {DEVREC + COLORID:#x}
M_own:
    .long {OWNREC:#x}
M_setidx:
    .long {SETIDX_A:#x}
M_applied:
    .long {APPLIED:#x}
M_setp:
    .long {SETP:#x}
M_desc:
    .long {DESC:#x}

; ------------------------------------------------------------------ the three memset pool-word wrappers
mw_detail:
    sts.l pr,@-r15
    bsr mono_sync
    nop
    lds.l @r15+,pr
    mov.l W_detail,r0
    jmp @r0                     ; the word's old value (the stock memset), r4..r7 untouched
    nop
mw_perform:
    sts.l pr,@-r15
    bsr mono_sync
    nop
    lds.l @r15+,pr
    mov.l W_perform,r0
    jmp @r0
    nop
mw_overview:
    sts.l pr,@-r15
    bsr mono_sync
    nop
    lds.l @r15+,pr
    mov.l W_overview,r0
    jmp @r0
    nop
.align 4
W_detail:
    .long {u32(0x08dc3b44):#x}
W_perform:
    .long {u32(0x08dc2808):#x}
W_overview:
    .long {u32(0x08dbc3fc):#x}

; ------------------------------------------------------------------ Utility row: row index = K - 1
mn_get:
    mov.l G_mc,r1
    mov.b @r1,r0
    extu.b r0,r0
    add #-1,r0
    mov #{len(CODES)},r1
    cmp/hs r1,r0
    bf mg_ok
    mov #{K_DEFAULT - 1},r0     ; (never) an invalid code: BLUE (DEFAULT)
mg_ok:
    rts
    nop
mn_set:                         ; row index r4 -> K = r4 + 1
    mov #{len(CODES)},r0
    cmp/hs r0,r4
    bf ns_ok
    mov #{K_DEFAULT - 1},r4     ; (never) out of range: BLUE (DEFAULT)
ns_ok:
    mov r4,r0
    add #1,r0
    mov.l G_mc,r1
    rts
    mov.b r0,@r1
.align 4
G_mc:
    .long {MC:#x}

; ------------------------------------------------------------------ settings record byte 6 bits 4..6 + byte 7 bit 3 (byte 6
; bit 0 cleared: the stock boot loader's erase flag) (chained in front of the earlier stages; r0..r3 only)
mn_pack:
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; index * 40
    mov.l S_buf,r1
    add r1,r2
    mov.l S_mc,r1
    mov.b @r1,r0
    and #15,r0
    mov.l S_enc,r1
    mov.b @(r0,r1),r3           ; v << 4 | e << 3 (every entry: v 2..7, bit 0 = 0)
    mov.b @(6,r2),r0
    and #{0xff ^ M6},r0
    mov r0,r1
    mov r3,r0
    and #{M6},r0
    or r1,r0
    mov.b r0,@(6,r2)            ; byte 6: v in bits 4..6, bit 0 = 0
    mov.b @(7,r2),r0
    and #{0xff ^ M7},r0
    mov r0,r1
    mov r3,r0
    and #{M7},r0
    or r1,r0
    mov.b r0,@(7,r2)            ; byte 7 bit 3: e
    mov.l S_pack_next,r0
    jmp @r0
    nop
mn_unpack:                      ; record r4, flag r5 (0: the settings reset): MC only, nothing else
    mov #{K_DEFAULT},r3
    tst r5,r5
    bt mu_put
    mov.b @(7,r4),r0
    and #{M7},r0                ; e << 3
    mov r0,r2
    mov.b @(6,r4),r0
    shlr2 r0
    shlr2 r0
    and #7,r0                   ; v
    or r2,r0
    mov.l S_dec,r1
    mov.b @(r0,r1),r3
mu_put:
    mov.l S_mc,r1
    mov.b r3,@r1
    mov.l S_unpack_next,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_mc:
    .long {MC:#x}
S_enc:
    .long {ENC_A:#x}
S_dec:
    .long {DEC_A:#x}
S_pack_next:
    .long {pack_next:#x}
S_unpack_next:
    .long {unpack_next:#x}
"""
code_addr = alloc(0x200, 4)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x200, hex(len(code))
put_bytes(code_addr, code)
L = a.labels
assert L['mono_sync'] == code_addr


# ------------------------------------------------------------------------------------------------ Utility row (as build_brake.py)
def clone(start, length, repl):
    body = bytearray(img[start - B:start - B + length])
    pool = {}
    dst = alloc(length + 4 * 16)
    patches = []
    for off in range(0, length, 2):
        w = struct.unpack_from('<H', body, off)[0]
        if (w & 0xf000) == 0xd000:
            tgt = ((start + off) & ~3) + 4 + (w & 0xff) * 4
            assert tgt >= start + length, "literal inside the function body"
            val = repl.get(u32(tgt), u32(tgt))
            pool.setdefault(val, None)
            patches.append((off, w, val))
        assert (w & 0xf000) != 0x9000 and (w >> 8) != 0xc7, f"unsupported pc-relative op at {start + off:#x}"
    pool_base = (dst + length + 3) & ~3
    order = list(pool)
    for i, v in enumerate(order):
        pool[v] = pool_base + 4 * i
    for off, w, val in patches:
        pc = dst + off
        d = (pool[val] - ((pc & ~3) + 4)) // 4
        assert 0 <= d < 256 and (pool[val] - ((pc & ~3) + 4)) % 4 == 0
        struct.pack_into('<H', body, off, (w & 0xff00) | d)
    put_bytes(dst, bytes(body))
    for v, pa in pool.items():
        put32(pa, v)
    assert pool_base + 4 * len(order) <= dst + length + 4 * 16
    return dst


DISP = clone(DISP_SRC, DISP_LEN, {OLD_GETTER: L['mn_get']})
COMMIT = clone(COMMIT_SRC, COMMIT_LEN, {OLD_SETTER: L['mn_set']})
old = [bytes(img[CUR_ARR - B + i * RECSZ:CUR_ARR - B + (i + 1) * RECSZ]) for i in range(CUR_N)]
labs_old = [ustr(struct.unpack_from('<I', r, 0)[0]) for r in old]
assert labs_old.count(ABOVE) == 1 and LABEL_TEXT not in labs_old, labs_old
labels = [struct.unpack_from('<I', r, 0)[0] for r in old]
assert labels.count(LABEL_SLIP) == 1
INSERT_AT = labs_old.index(ABOVE) + 1                              # directly under QUANTIZE BEAT VALUE
new = bytearray(old[labels.index(LABEL_SLIP)])
struct.pack_into('<I', new, 0x00, 0xa0000000 | LABEL & 0x1fffffff)
struct.pack_into('<I', new, 0x04, VALS)
struct.pack_into('<I', new, 0x08, len(CODES))
struct.pack_into('<I', new, 0x0c, 0xffffffff)
struct.pack_into('<I', new, 0x10, 0xffffffff)
struct.pack_into('<I', new, 0x1c, DISP)
struct.pack_into('<I', new, 0x28, COMMIT)
recs = old[:INSERT_AT] + [bytes(new)] + old[INSERT_AT:]
ARR = alloc(len(recs) * RECSZ)
put_bytes(ARR, b''.join(recs))
CNT = alloc(4)
put32(CNT, len(recs))
for a_ in LIT_BASE:
    put32(a_, ARR)
for a_ in LIT_CNT:
    put32(a_, CNT)

# ------------------------------------------------------------------------------------------------ hooks
put32(REC_PACK + 6, L['mn_pack'])
put32(REC_UNPACK + 8, L['mn_unpack'])
WRAP = {0x08dc3b44: L['mw_detail'], 0x08dc2808: L['mw_perform'], 0x08dbc3fc: L['mw_overview']}
for pool, w in WRAP.items():
    put32(pool, w)

open(sys.argv[2], 'wb').write(img)
labs = [ustr(struct.unpack_from('<I', r, 0)[0]) for r in recs]
print(f"mono: code {code_addr:#x}..{code_addr + len(code):#x}, area to {cur:#x}, MC {MC:#x}, sets {SETS:#x}, "
      f"Utility row {INSERT_AT} of {len(recs)} (under {labs[INSERT_AT - 1]})")
for nm in MC_.GENERATED:
    print(f"  {nm:7s} lift {GEN[nm]['lift']:.2f}, L range " +
          " ".join(f"{k} {GEN[nm]['ratio'][k]:.0%}" for k, n, _ in MC_.TABLES) + f", {GEN[nm]['moved']} nudged")
print("sets sha256", got_sha)
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'stage': 'build_mono.py', 'AREA': AREA, 'AREA_END': AREA_END, 'AREA_USED': cur, 'MC': MC, 'APPLIED': APPLIED,
           'K_DEFAULT': K_DEFAULT, 'K_USB': K_USB, 'CODES': CODES, 'SETIDX': SETIDX, 'SETIDX_A': SETIDX_A,
           'ENC': ENC_A, 'DEC': DEC_A, 'VE': {k: list(v) for k, v in VE.items()}, 'M6': M6, 'M7': M7, 'SETP': SETP, 'SETS': SETS, 'SETLEN': SETLEN, 'LAYOUT': LAYOUT,
           'SET_NAMES': SET_NAMES, 'DESC': DESC, 'DST': DST, 'SETS_SHA': got_sha,
           'LIFT': {nm: GEN[nm]['lift'] for nm in MC_.GENERATED},
           'RATIO': {nm: GEN[nm]['ratio'] for nm in MC_.GENERATED}, 'BARS': bars,
           'labels': L, 'code': code_addr, 'code_end': code_addr + len(code), 'ARR': ARR, 'CNT': CNT, 'NREC': len(recs),
           'INSERT_AT': INSERT_AT, 'DISP': DISP, 'COMMIT': COMMIT, 'VALS': VALS, 'LABEL': LABEL, 'OWN_STR': OWN,
           'POOLS': {f'{p:#x}': [WRAP[p], MEMSET] for p in POOLS}, 'POOL_USERS': {f'{p:#x}': u for p, u in POOLS.items()},
           'BLUE1': BLUE1, 'BLUE2': BLUE2, 'GRAD14': GRAD14, 'PAL_D': PAL_D, 'PAL_P': PAL_P, 'PAL_FB': PAL_FB,
           'TRK': TRKCOLP, 'DEVREC': DEVREC, 'OWNREC': OWNREC, 'COLORID': COLORID,
           'chain': {'pack': pack_next, 'unpack': unpack_next}}, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
