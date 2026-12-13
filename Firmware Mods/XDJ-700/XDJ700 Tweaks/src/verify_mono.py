"""Unit-test MONO WAVEFORM COLOR (build_mono.py, Combined s15h) on the SH-4 interpreter.

  static    (stage mode) the stage changed only its page, the 3 memset pool words, the 2 record chain words and the 8 UTILITY
            literals; the pool words -> 3 wrappers (push pr / bsr mono_sync / pop / jmp to the stock memset), their users
            the asserted loads only; the image's tables = set 0 (the stock look), APPLIED 0, MC = BLUE (DEFAULT); the sets
            (sha pinned, every generated table: distinct values, OKLab-L order, >= 75 % L range, black kept; = an
            independent mono_colours.generate run on the input's own tables); SETIDX / ENC / DEC = the Python model;
            the encoding: every ENC byte has byte 6 bit 0 = 0 and v = bits 4..6 >= 2 (the stock
            boot loader's rule), 9 distinct (v, e), ROM default 0x22 / stale 0x32 -> BLUE (DEFAULT), PINK / ORANGE /
            BLUE (DEFAULT) / USB BACKGROUND = their fixed byte-6 patterns;
            the TRK block read by ONE mov.w; the 9 value texts (8 stock pointers = BACKGROUND COLOR entries); the row
            under QUANTIZE BEAT VALUE (labels ... QUANTIZE BEAT VALUE, MONO WAVEFORM COLOR, HOT CUE AUTO LOAD ...), its
            display / commit clones; the texts fit the UTILITY columns in the MK2 font's advances (s15 TABS)
  getter / setter / commit   every row index, out of range -> BLUE (DEFAULT); the commit clone returns 1 (REC_PACK runs)
  pack      every code 0..15 x both buffers x old byte-6 / byte-7 patterns: byte 6 = (old & 0x8e) | v << 4, byte 7 =
            (old & 0xf7) | e << 3, nothing else written, the chain continued with r4 / r5 / r8..r15 / pr kept
  unpack    (the boot path) ALL 256 byte-6 values x byte 7 bit 3 0 / 1 x r5 0 / 1, random other bytes: MC = the decode
            (ROM default 0x22, stale 0x32, unused patterns, r5 = 0 -> BLUE (DEFAULT)), only MC written, the chain
            continued with r4 / r5 / r8..r15 / pr / the stack exactly as entered
  loader    each code's packed record through the STOCK settings-task boot loader FUN_08c5be40 of this image (a
            fake 8 KB sector: ROM default record, then the record, signature "FBOK"; flash erase / program stubbed):
            no erase, no program, the shadow = the record, mn_unpack of the shadow = the code
  mono_sync every code, TRKP {0, 1..4, 0x11, 0x44, 0x45, 0xff} x TRKS {0, 2, 3, 4, 5, 6, 0xff} x ColorID {0..9, 0xff} at the
            own / the source record (a different decoy at the other): the set the rule gives, its tables at the 6
            destinations, APPLIED; BLUE (DEFAULT) and a repeated call write NOTHING; r4..r15, pr, MACL, MACH, FPSCR kept
  wrappers  each = the stock memset (memory, r0, r4..r15, stack, return) for several sizes, with and without a change
--final: the same on the final app (stages after s15h must keep every word of it), the stage page = s15h's.

usage: verify_mono.py <app (s15h output, or the final app with --final)> <s15g input app> <stages dir> [--final]
"""
import sys, os, struct, json, random, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import mono_colours as MC_

args = [a for a in sys.argv[1:] if not a.startswith('--')]
FINAL = '--final' in sys.argv
APP, INP, SD = args
B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc
IMG = open(APP, 'rb').read()
INIMG = open(INP, 'rb').read()
S15H = os.path.join(SD, 's15h_mono.bin')
SY = json.load(open(S15H + '.syms.json'))
STAGE = open(S15H, 'rb').read()
FONT = json.load(open(os.path.join(SD, 's15_font.bin.syms.json')))
L = SY['labels']
MC, APPLIED, K_DEFAULT, K_USB = SY['MC'], SY['APPLIED'], SY['K_DEFAULT'], SY['K_USB']
CODES = [tuple(x) for x in SY['CODES']]
SETS, SETLEN, LAYOUT, SET_NAMES = SY['SETS'], SY['SETLEN'], [tuple(x) for x in SY['LAYOUT']], SY['SET_NAMES']
DST = SY['DST']
REC_PACK, REC_UNPACK, REC_BUF, REC_IDX = 0x08d69b92, 0x08d6a230, 0x0b707dd0, 0x0e7341ec
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
MEMSET = 0x08e1d954
POOLS = {int(k, 16): v for k, v in SY['POOLS'].items()}
POOL_USERS = {int(k, 16): v for k, v in SY['POOL_USERS'].items()}
TRK, DEVREC, OWNREC, COLORID = SY['TRK'], SY['DEVREC'], SY['OWNREC'], SY['COLORID']
SETIDX = [0, 1, 2, 3, 4, 5, 6, 0, 7]
u8 = lambda d, a: d[a - B]
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)
    return cond


# code K -> (v, e): v = record byte 6 bits 4..6 (2..7: the stock boot loader FUN_08c5be40
# migrates v 0 / 1), e = byte 7 bit 3; byte 6 bit 0 always 0 (the loader's erase flag).  An independent copy of
# build_mono.py's VE: the stage's syms VE must equal it.
VE = {7: (2, 0), 1: (4, 0), 9: (5, 0), 3: (6, 0), 2: (7, 0), 4: (2, 1), 5: (3, 1), 6: (4, 1), 8: (5, 1)}


def enc(k):                             # -> the ENC table byte: v << 4 | e << 3
    v, e = VE.get(k if 1 <= k <= 9 else 7, VE[7])
    return (v << 4) | (e << 3)


def dec(b6, b7):
    ve = ((b6 >> 4) & 7, (b7 >> 3) & 1)
    return next((k for k, x in VE.items() if x == ve), 7)


def ustr(d, a):
    a &= 0x1fffffff
    s = ''
    while u16(d, a):
        s += chr(u16(d, a)); a += 2
    return s


def pc_loads(d, pool, back=1024):
    return [a for a in range(pool - back, pool, 2)
            if (u16(d, a) & 0xf000) == 0xd000 and ((a + 4) & ~3) + (u16(d, a) & 0xff) * 4 == pool]


def resolve(k, trkp, trks, mem):
    """the rule (docs/mono_FINDINGS.md): -> the set index"""
    if k == K_USB:
        if trkp == 0:
            k = mem.get(OWNREC, 0)
        elif trkp <= 0x44 and trks < 6:
            k = mem.get(DEVREC + trkp * 0x3fc + trks * 0xa4 + COLORID, 0)
        else:
            k = 0
    return SETIDX[k] if k < 9 else 0


def set_tables(d, k):
    base = SETS + k * SETLEN
    return {f: [u16(d, base + off + 2 * i) for i in range(n)] for f, off, n in LAYOUT}


# ================================================================================================ static
print("static")
AREA, AREA_END = SY['AREA'], SY['AREA_END']
WORDS = list(POOLS) + [REC_PACK + 6, REC_UNPACK + 8] + LIT_BASE + LIT_CNT
if not FINAL:
    diff = [B + i for i in range(min(len(IMG), len(INIMG))) if IMG[i] != INIMG[i]]
    outside = [a for a in diff if not (AREA <= a < AREA_END) and not any(w <= a < w + 4 for w in WORDS)]
    check(not outside and len(IMG) == AREA_END - B and len(INIMG) <= AREA - B,
          f"only the stage page, 3 pool words, 2 chain words, 8 UTILITY literals changed {[hex(a) for a in outside[:6]]}")
    check(u32(IMG, REC_PACK + 6) == L['mn_pack'] and u32(IMG, REC_UNPACK + 8) == L['mn_unpack'] and
          SY['chain'] == {'pack': u32(INIMG, REC_PACK + 6), 'unpack': u32(INIMG, REC_UNPACK + 8)},
          "record chain: mn_pack / mn_unpack in front of the earlier heads")
    check(all(u32(INIMG, p) == MEMSET for p in POOLS), "the 3 pool words held the stock memset in the input")
else:
    check(IMG[AREA - B:AREA_END - B] == STAGE[AREA - B:AREA_END - B], "the final app holds s15h's page unchanged")
    # the Tweaks stage GATE CUE (s15i, build_gate.py) heads the record chain in front of s15h: its syms say
    # where it continues (= s15h's mn_pack / mn_unpack); without it the heads are s15h's
    _gi = os.path.join(SD, 's15i_gate.bin.syms.json')
    GI = json.load(open(_gi)) if os.path.exists(_gi) else None
    heads = (GI['labels']['gt_pack'], GI['labels']['gt_unpack']) if GI else (L['mn_pack'], L['mn_unpack'])
    # the Tweaks stage BPM WITH TWO DECIMALS (bp19, build_bpm2.py) heads it in front of s15i: its syms say where it
    # continues (= s15i's gt_pack / gt_unpack)
    _bp = os.path.join(SD, 'bp19_bpm2.bin.syms.json')
    BP = json.load(open(_bp))['bp'] if os.path.exists(_bp) else None
    bp_ok = True
    if BP:
        bpl = {k: int(v, 0) if isinstance(v, str) else v for k, v in BP['labels'].items()}
        bp_ok = bool(GI) and BP['chain'] == {'pack': heads[0], 'unpack': heads[1]}
        heads = (bpl['bp_pack'], bpl['bp_unpack'])
    check(all(u32(IMG, w) == u32(STAGE, w) for w in POOLS) and u32(IMG, REC_PACK + 6) == heads[0]
          and u32(IMG, REC_UNPACK + 8) == heads[1] and bp_ok
          and (not GI or GI['chain'] == {'pack': L['mn_pack'], 'unpack': L['mn_unpack']}),
          "the final app: pool words = s15h's, record chain heads = s15h's" + (" behind s15i's gt_pack / gt_unpack" if GI else "")
          + (" behind bp19's bp_pack / bp_unpack" if BP else ""))
for p, (w, old) in POOLS.items():
    ws = [u16(IMG, w + 2 * i) for i in range(7)]
    tail_lit = ((w + 8) & ~3) + 4 + 4 * (ws[4] & 0xff)
    bsr_t = w + 2 + 4 + 2 * ((ws[1] & 0xfff) - (0x1000 if ws[1] & 0x800 else 0))
    check(u32(IMG, p) == w and ws[0] == 0x4f22 and ws[1] >> 12 == 0xb and bsr_t == L['mono_sync'] and ws[2] == 0x0009 and
          ws[3] == 0x4f26 and ws[4] >> 8 == 0xd0 and ws[5] == 0x402b and ws[6] == 0x0009 and u32(IMG, tail_lit) == old == MEMSET,
          f"pool word {p:#x} -> wrapper {w:#x}: sts.l pr / bsr mono_sync / lds.l pr / jmp the stock memset")
    check(sorted(pc_loads(IMG, p)) == sorted(POOL_USERS[p]), f"pool word {p:#x}: its users {[hex(x) for x in POOL_USERS[p]]} only")
st = {'pal': u16, 'fb': u16}
ref = {'pal': [u16(IMG, SY['PAL_D'] - D + 2 * i) for i in range(8)], 'fb': [u16(IMG, SY['PAL_FB'] - D + 2 * i) for i in range(12)],
       'r1': [u16(IMG, SY['BLUE1'] + 2 * i) for i in range(8)], 'r2': [u16(IMG, SY['BLUE2'] + 2 * i) for i in range(8)],
       'g14': [u16(IMG, SY['GRAD14'] + 2 * i) for i in range(14)]}
s0 = set_tables(IMG, 0)
check(all(s0[f] == ref[f] for f in ref) and s0['pal2'] == ref['pal'] ==
      [u16(IMG, SY['PAL_P'] - D + 2 * i) for i in range(8)] and IMG[APPLIED - B] == 0 and IMG[MC - B] == K_DEFAULT,
      "the image's tables (both palettes, the fallback palette, BLUE1 / BLUE2, GRAD14) = set 0, APPLIED 0, MC BLUE (DEFAULT)")
check(ref['g14'] == [(j << 5) | j for j in range(14)] and u32(IMG, 0x08dc3bec) == u32(IMG, 0x08dc2994) == SY['GRAD14'] and
      [u16(IMG, 0x08dc3bde + 2 * i) for i in range(7)] == [0x60d3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009] and
      [u16(IMG, 0x08dc2986 + 2 * i) for i in range(7)] == [0x60b3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009],
      "GRAD14 = pack(0, 4j, 8j); the detail / PERFORM lookups (s04 / s07) read it (verify_blue runs them)")
blob = bytes(IMG[SETS - B:SETS + SETLEN * len(SET_NAMES) - B])
check(hashlib.sha256(blob).hexdigest() == SY['SETS_SHA'] == 'ae6f8893164e570b19a4ac78f6d264e9e62c641fa53593a09519acc0af54cb79',
      "the 8 sets' bytes (sha256 pinned)")
bars = {k: tuple(v) for k, v in SY['BARS'].items()}
gen = MC_.generate(ref, bars)
bad = []
for k, nm in enumerate(SET_NAMES):
    t = set_tables(IMG, k)
    if t['pal2'] != t['pal']:
        bad.append(f"{nm}: pal2")
    if {f: t[f] for f in ref} != gen[nm]['tables']:
        bad.append(f"{nm}: != generate()")
    if k:
        bad += [f"{nm}: {x}" for x in MC_.check_set(ref, {f: t[f] for f in ref})]
        if {f: t[f] for f in ref} == ref:
            bad.append(f"{nm}: = the stock set")
check(not bad, f"sets: 0 = stock, 1..7 = {SET_NAMES[1:]} (distinct values, OKLab-L order, >= 75 % L range, black kept, "
               f"= mono_colours.generate) {bad[:3]}")
check(len({blob[k * SETLEN:(k + 1) * SETLEN] for k in range(len(SET_NAMES))}) == len(SET_NAMES), "8 distinct sets")
check(list(IMG[SY['SETIDX_A'] - B:SY['SETIDX_A'] + 9 - B]) == SETIDX and SET_NAMES[SETIDX[7]] == 'BLUE' and SETIDX[0] == 0,
      "SETIDX: ColorID 1..8 -> PINK .. PURPLE, 7 (BLUE) and 0 -> set 0 (the stock tables)")
check(list(IMG[SY['ENC'] - B:SY['ENC'] + 16 - B]) == [enc(k) for k in range(16)] and
      list(IMG[SY['DEC'] - B:SY['DEC'] + 16 - B]) == [dec((i & 7) << 4, i & 8) for i in range(16)] and
      {int(k): tuple(v) for k, v in SY['VE'].items()} == VE, "ENC / DEC tables and the stage's VE = the model")
ENCB = list(IMG[SY['ENC'] - B:SY['ENC'] + 16 - B])
check(all(t & ~0x79 == 0 and t & 1 == 0 and (t >> 4) & 7 >= 2 for t in ENCB),
      "T6-0B: every ENC byte (K & 15 = 0..15) has byte 6 bit 0 = 0 and v = bits 4..6 in 2..7: the stock boot loader "
      f"neither wipes nor migrates the record {[hex(t) for t in ENCB]}")
check(len({(t >> 4, (t >> 3) & 1) for t in ENCB[1:10]}) == 9 and all(dec(enc(k) & 0x71, enc(k) & 8) == k for k in range(1, 10))
      and dec(0x22, 0) == dec(0x32, 0) == 7 and enc(7) == 0x20 and sum(1 for i in range(16) if dec((i & 7) << 4, i & 8) == 7) == 8,
      "model: 9 distinct (v, e), round trip 1..9, ROM default 0x22 / stale 0x32 -> BLUE (DEFAULT), 8 of the 16 (v, e) are "
      "BLUE (DEFAULT) (its own + 7 unused)")
check([ENCB[k] & 0x71 for k in (1, 3, 7, 9)] == [0x40, 0x60, 0x20, 0x50] and not any(ENCB[k] & 8 for k in (1, 3, 7, 9)),
      "PINK / ORANGE / BLUE (DEFAULT) / USB BACKGROUND keep their 2026-11-30 byte-6 patterns 0x40 / 0x60 / 0x20 / 0x50, e = 0")
# one mov.w from the TRK block, no byte load of TRKP / TRKS
cs, ce = SY['code'], SY['code_end']
code = [u16(IMG, a) for a in range(cs, ce, 2)]
movw6 = [a for a in range(L['mono_sync'], L['M_mc'], 2) if u16(IMG, a) & 0xff0f == 0x8503]
byte67 = [a for a in range(L['mono_sync'], L['M_mc'], 2) if u16(IMG, a) & 0xff0f in (0x8406, 0x8407)]
check(len(movw6) == 1 and not byte67, f"TRKP / TRKS read by ONE mov.w @(6,rN) ({[hex(a) for a in movw6]}), no byte load of them")
def forbidden(op):
    """an instruction mono_sync must not have: MACL / MACH users (mul / mac / clrmac / sts / lds), FPU, FPSCR, calls"""
    return (op & 0xf00f in (0x0007, 0x200e, 0x200f, 0x300d, 0x3005, 0x000f, 0x400f) or op == 0x0028 or op & 0xf000 == 0xf000
            or op & 0xf0ff in (0x000a, 0x001a, 0x400a, 0x401a, 0x4002, 0x4012, 0x4006, 0x4016, 0x006a, 0x406a, 0x4062,
                               0x4066, 0x005a, 0x405a, 0x400b, 0x0003, 0x0023) or op >> 12 == 0xb)


check(not [a for a in range(L['mono_sync'], L['M_mc'], 2) if forbidden(u16(IMG, a))],
      "mono_sync: no mul / mac / sts mach-macl / FPU / jsr / bsrf / braf")
# the values, the row
VALS = SY['VALS']
vt = [ustr(IMG, u32(IMG, VALS + 4 * i)) for i in range(9)]
bgs = [u32(IMG, 0x08e3c24c + 4 * i) for i in range(9)]
check(vt == [t for t, k in CODES] == ['PINK', 'RED', 'ORANGE', 'YELLOW', 'GREEN', 'AQUA', 'BLUE (DEFAULT)', 'PURPLE', 'USB BACKGROUND']
      and [u32(IMG, VALS + 4 * i) for i in (0, 1, 2, 3, 4, 5, 7)] == [bgs[k] for k in (1, 2, 3, 4, 5, 6, 8)]
      and ustr(IMG, bgs[0]) == 'DEFAULT COLOR' and ustr(IMG, bgs[7]) == 'BLUE',
      f"the 9 values (all caps; PINK .. AQUA / PURPLE the stock BACKGROUND COLOR strings) {vt}")
check([k for t, k in CODES] == list(range(1, 10)) and K_DEFAULT == 7 and CODES[6][0] == 'BLUE (DEFAULT)' and K_USB == 9,
      "row index = code - 1; BLUE (DEFAULT) = code 7 = ColorID BLUE; USB BACKGROUND = 9")
ARR, N = u32(IMG, LIT_BASE[0]), u32(IMG, u32(IMG, LIT_CNT[0]))
labs = [ustr(IMG, u32(IMG, ARR + 0x34 * i)) for i in range(N)]
i = labs.index('MONO WAVEFORM COLOR') if 'MONO WAVEFORM COLOR' in labs else -1
# on the final app the Tweaks stage GATE CUE (s15i) may have put its row between QUANTIZE BEAT VALUE and MONO
# (its own tests: verify_gate.py): 22 rows then
GR = FINAL and 'GATE CUE' in labs
TOP = ['VINYL BRAKE LENGTH', 'PLAY MODE', 'LOAD LOCK', 'QUANTIZE BEAT VALUE'] + (['GATE CUE'] if GR else []) + \
      ['MONO WAVEFORM COLOR', 'HOT CUE AUTO LOAD']
check(all(u32(IMG, a) == ARR for a in LIT_BASE) and all(u32(IMG, a) == u32(IMG, LIT_CNT[0]) for a in LIT_CNT) and
      N == 21 + bool(GR) and labs[:len(TOP)] == TOP and labs.count('MONO WAVEFORM COLOR') == 1 and labs.count('GATE CUE') == bool(GR),
      f"UTILITY: {21 + bool(GR)} rows, {'GATE CUE then ' if GR else ''}MONO WAVEFORM COLOR under QUANTIZE BEAT VALUE {labs[:len(TOP) + 1]}")
r = ARR + 0x34 * i
pool = lambda a, n: {u32(IMG, x) for x in range(a, a + n + 64, 4)}
check(u32(IMG, r + 4) == VALS and u32(IMG, r + 8) == 9 and u32(IMG, r + 0xc) == u32(IMG, r + 0x10) == 0xffffffff,
      "row record: the values, n = 9")
check(u32(IMG, r + 0x1c) == SY['DISP'] and L['mn_get'] in pool(SY['DISP'], 0xb0) and 0x08cf43f8 not in pool(SY['DISP'], 0xb0),
      "display clone -> mn_get")
check(u32(IMG, r + 0x28) == SY['COMMIT'] and L['mn_set'] in pool(SY['COMMIT'], 0x28) and 0x08cf43ec not in pool(SY['COMMIT'], 0x28),
      "commit clone -> mn_set")
# the texts in the MK2 font (s15 TABS: charset 0 = the UTILITY list's, CONTINUE = 112 advance = 106 px ink): the value column
# x 534 .. ~781 (247 px), the label column x 142 .. ~500 (357 px; calibrated on a screenshot)
TABS = FONT['TABS']
adv = lambda s: sum(struct.unpack_from('<I', IMG, TABS - B + 8 * ord(ch))[0] for ch in s)
check(adv('CONTINUE') == 112, f"font calibration: CONTINUE advance {adv('CONTINUE')} (112)")
w = {t: adv(t) - 6 for t in vt}
check(max(w.values()) <= 247 and adv('MONO WAVEFORM COLOR') - 6 <= 357,
      f"value texts fit the value column ({max(w, key=w.get)} {max(w.values())} px of 247; BLUE (DEFAULT) "
      f"{w['BLUE (DEFAULT)']}, USB BACKGROUND {w['USB BACKGROUND']}), the label {adv('MONO WAVEFORM COLOR') - 6} px of 357")
print("       values (px ink): " + ", ".join(f"{t} {v}" for t, v in w.items()))

# ================================================================================================ interpreter
SENT = {i: 0x5e000000 + 0x111 * i for i in range(4, 15)}


def cpu():
    c = CPU(bytearray(IMG))
    for ram, n in ((SY['PAL_D'], 8), (SY['PAL_P'], 8), (SY['PAL_FB'], 13)):     # the data RAM copies of the palettes
        for j in range(2 * n):
            c.ram[ram + j] = IMG[ram - D + j - B]
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    c.macl, c.mach = 0x13572468, 0x24681357
    return c


def kept(c, regs=range(8, 15)):
    return all(c.r[i] == SENT[i] for i in regs) and c.r[15] == 0x0fff0000


print("getter / setter / commit")
for idx, (t, k) in enumerate(CODES):
    c = cpu(); c.wb(MC, 3)
    c.call(L['mn_set'], (idx,))
    ok = c.rb(MC) == k and kept(c, range(5, 15))
    c2 = cpu(); c2.wb(MC, k)
    check(ok and c2.call(L['mn_get']) == idx and kept(c2, range(4, 15)), f"set / get {t}: code {k}, row {idx}")
for bad_ in (9, 10, 0x40, 0xffffffff):
    c = cpu(); c.call(L['mn_set'], (bad_,))
    check(c.rb(MC) == 7, f"set {bad_:#x} (out of range) -> BLUE (DEFAULT)")
for k in (0, 10, 15, 0xff):
    c = cpu(); c.wb(MC, k)
    check(c.call(L['mn_get']) == 6, f"get with an invalid code {k} -> the BLUE (DEFAULT) row")
for new, ret, want in ((2, 1, 3), (8, 1, 9), (6, 1, 7), (9, 0, 5), (5, 0, 5)):
    c = cpu(); c.wb(MC, 5)
    rec = 0x0ffd0000
    c.write(rec + 8, 2, 9); c.poke32(rec + 12, 4 if new != 5 else 5); c.poke32(rec + 16, new)
    got = c.call(SY['COMMIT'], (rec,))
    check(got == ret and c.rb(MC) == want, f"commit clone: new index {new} -> returns {got} (want {ret}), code {c.rb(MC)}")

print("record pack")
CH = SY['chain']
bad = []
rng = random.Random(0x6b0)
for idx in (0, 1):
    for k in range(16):
        for old, old7 in ((0x00, 0x00), (0xff, 0xff), (0x22, 0x08), (0x32, 0xf7), (0x8e, 0x00), (0x71, 0x08),
                          (rng.randrange(256), rng.randrange(256))):
            c = cpu()
            other = bytes(rng.randrange(256) for _ in range(80))
            for j in range(80):
                c.wb(REC_BUF + j, other[j])
            c.poke32(REC_IDX, idx); c.wb(REC_BUF + idx * 40 + 6, old); c.wb(REC_BUF + idx * 40 + 7, old7); c.wb(MC, k)
            got = {}
            c.stubs[CH['pack'] & 0x1fffffff] = lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], ok=kept(cc, range(6, 15)), pr=cc.pr)
            c.writes.clear()
            c.call(L['mn_pack'], (SENT[4], SENT[5]))
            want = bytearray(other)
            want[idx * 40 + 6] = (old & 0x8e) | (enc(k) & 0x71)
            want[idx * 40 + 7] = (old7 & 0xf7) | (enc(k) & 0x08)
            have = bytes(c.rb(REC_BUF + j) for j in range(80))
            if have != bytes(want) or got.get('r4') != SENT[4] or got.get('r5') != SENT[5] or not got.get('ok') or \
                    [w_[0] for w_ in c.writes] != [REC_BUF + idx * 40 + 6, REC_BUF + idx * 40 + 7]:
                bad.append((idx, k, hex(old), hex(old7), have[idx * 40 + 6:idx * 40 + 8].hex(), got))
check(not bad, f"pack: byte 6 = (old & 0x8e) | v << 4 (bit 0 = 0), byte 7 = (old & 0xf7) | e << 3 for codes 0..15, both "
               f"buffers, only those two bytes written, chain continued with r4 / r5 / r6..r15 {bad[:2]}")

print("record unpack (boot path: all 256 byte-6 values x byte 7 bit 3)")
bad = []
for r5, e in ((1, 0), (1, 1), (0, 0), (0, 1)):
    for b6 in range(256):
        c = cpu()
        rec = 0x0ffc0000
        for j in range(8):
            c.wb(rec + j, rng.randrange(256))
        c.wb(rec + 6, b6); c.wb(rec + 7, (c.rb(rec + 7) & 0xf7) | e << 3); c.wb(MC, 0xee)
        got = {}
        c.stubs[CH['unpack'] & 0x1fffffff] = lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], ok=kept(cc, range(6, 15)),
                                                                     pr=cc.pr, sp=cc.r[15])
        c.writes.clear()
        c.call(L['mn_unpack'], (rec, r5))
        want = dec(b6, e << 3) if r5 else 7
        if c.rb(MC) != want or got != dict(r4=rec, r5=r5, ok=True, pr=0x0ffffff0, sp=0x0fff0000) or \
                [(a, n) for a, n, v in c.writes] != [(MC, 1)]:
            bad.append((r5, hex(b6), c.rb(MC), want, got, c.writes[:3]))
check(not bad, f"unpack: 1024 runs (256 byte-6 values x byte 7 bit 3 x r5 1 / 0): MC = the decode (r5 0 -> BLUE (DEFAULT)), "
               f"only MC written, r4 / r5 / r6..r14 / pr / sp as entered at the chain {bad[:2]}")
check(dec(0x22, 0) == 7 and dec(0x32, 0) == 7, "ROM default 0x22 and the stale bit-4 pattern 0x32 -> BLUE (DEFAULT)")

# the stock settings-task boot loader FUN_08c5be40 on each code's record: it must keep it as is
print("stock boot loader FUN_08c5be40 (T6-0B): each code's record kept, no erase / program")
LOADER, ERASE, PROG = 0x08c5be40, 0x08c5bcdc, 0x08c5bd2c
SECT, SECT_LEN, SHADOW = 0x007f0000, 0x2000, 0x0a4fd0f4
ROMREC = bytes.fromhex('79013f4095042200')
SIG = IMG[0x0807e0f8 - B:0x0807e0fc - B]
check(SIG == b'FBOK', f"the settings sector signature at 0x0807e0f8 = 'FBOK' ({SIG!r})")
bad = []
for k in range(1, 10):
    for base in (bytes.fromhex('79013f40951482a0'), bytes.fromhex('79013f409504a2f7'), bytes.fromhex('00000000000000ff')):
        rec = bytearray(base)
        rec[6] = (rec[6] & 0x8e) | (enc(k) & 0x71)
        rec[7] = (rec[7] & 0xf7) | (enc(k) & 0x08)
        c = CPU(bytearray(IMG))
        for i in range(SECT_LEN):
            c.wb(SECT + i, 0xff)
        for i, b in enumerate(ROMREC + bytes(rec)):
            c.wb(SECT + i, b)
        for i, b in enumerate(SIG):
            c.wb(SECT + SECT_LEN - 4 + i, b)
        log = []

        def _erase(cc):
            log.append('erase'); cc.r[0] = 0

        def _prog(cc):
            log.append('prog'); cc.r[0] = 1
        c.stubs[ERASE], c.stubs[PROG] = _erase, _prog
        c.r[15] = 0x0fff0000
        c.call(LOADER, (), max_steps=400000)
        sh = struct.pack('<4H', *(c.peek32(SHADOW + 4 + 4 * i) & 0xffff for i in range(4)))
        c2 = cpu(); r_ = 0x0ffc0000
        for j in range(8):
            c2.wb(r_ + j, sh[j])
        c2.stubs[CH['unpack'] & 0x1fffffff] = lambda cc: None
        c2.call(L['mn_unpack'], (r_, 1))
        if log or sh != bytes(rec) or c2.rb(MC) != k:
            bad.append((k, bytes(rec).hex(), sh.hex(), log[:3], c2.rb(MC)))
check(not bad, f"27 records (9 codes x 3 other-byte patterns): the stock loader keeps each (no erase, no program, shadow = "
               f"the record), mn_unpack of the shadow = the code {bad[:2]}")

print("mono_sync")


def run_sync(k, trkp, trks, mem, applied=0, again=False, fpscr=0x00040001):
    c = cpu()
    c.wb(MC, k); c.wb(APPLIED, applied)
    c.wb(TRK + 6, trkp); c.wb(TRK + 7, trks)
    for a, v in mem.items():
        c.wb(a, v)
    c.fpscr = fpscr
    c.writes.clear()
    c.call(L['mono_sync'], ())
    w1 = list(c.writes)
    ok = kept(c, range(4, 15)) and c.macl == 0x13572468 and c.mach == 0x24681357 and c.fpscr == fpscr
    w2 = None
    if again:
        c.writes.clear(); c.call(L['mono_sync'], ()); w2 = list(c.writes)
        ok &= kept(c, range(4, 15))
    return c, w1, w2, ok


def dst_vals(c, k):
    return all([c.read(DST[f] + 2 * i, 2) for i in range(n)] == [u16(IMG, SETS + k * SETLEN + off + 2 * i) for i in range(n)]
               for f, off, n in LAYOUT)


allowed = [(DST[f], DST[f] + 2 * n) for f, off, n in LAYOUT] + [(APPLIED, APPLIED + 1), (0x0fff0000 - 0x40, 0x0fff0000)]
inside = lambda ws: all(any(lo <= a and a + n <= hi for lo, hi in allowed) for a, n, v in ws)
bad, runs, nwr = [], 0, 0
for k in range(16):
    for trkp in ((0, 1, 2, 3, 4, 0x11, 0x44, 0x45, 0xff) if k == K_USB else (0, 3)):
        for trks in ((0, 2, 3, 4, 5, 6, 0xff) if k == K_USB else (3,)):
            for cid in ((0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0xff) if k == K_USB else (2,)):
                mem = {OWNREC: cid if trkp == 0 else (cid + 3) % 9 + 1}
                if 0 < trkp <= 0x44 and trks < 6:
                    mem[DEVREC + trkp * 0x3fc + trks * 0xa4 + COLORID] = cid
                    mem[DEVREC + trkp * 0x3fc + trks * 0xa4 + COLORID + 1] = 5          # neighbours: a +1 / -1 offset bug
                    mem[DEVREC + trkp * 0x3fc + trks * 0xa4 + COLORID - 1] = 2          # reads one of these
                elif trkp:                          # a guard case: decoys where an unguarded read would land
                    mem[DEVREC + trkp * 0x3fc + trks * 0xa4 + COLORID] = 4
                    mem[DEVREC + trkp * 0x3fc + (trks & 0xff) * 0xa4 + COLORID] = 4
                    mem[DEVREC + (trkp & 0xff) * 0x3fc + COLORID] = 3
                want = resolve(k, trkp, trks, {OWNREC: mem[OWNREC], **{a: v for a, v in mem.items()}})
                c, w1, w2, ok = run_sync(k, trkp, trks, mem, again=True)
                runs += 1
                good = ok and c.rb(APPLIED) == want and dst_vals(c, want) and inside(w1) and w2 == []
                if want == 0:
                    good &= w1 == []
                else:
                    nwr += 1
                if not good:
                    bad.append((k, hex(trkp), hex(trks), cid, want, c.rb(APPLIED), len(w1), ok))
check(not bad, f"mono_sync: {runs} cases (codes 0..15; USB BACKGROUND x TRKP x TRKS x ColorID): the rule's set copied to the 6 "
               f"tables, APPLIED; set 0 (BLUE (DEFAULT), ColorID 0 / 7 / 9 / 0xff, guards) writes nothing; a repeated call "
               f"writes nothing; r4..r15, pr, MACL, MACH, FPSCR kept {bad[:3]}")
# back from a colour to BLUE (DEFAULT): the stock tables return exactly
bad = []
for k0 in range(1, 8):
    c = cpu()
    c.wb(MC, [kk for kk in range(1, 9) if SETIDX[kk] == k0][0]); c.call(L['mono_sync'], ())
    c.wb(MC, 7); c.writes.clear(); c.call(L['mono_sync'], ())
    if not (c.rb(APPLIED) == 0 and dst_vals(c, 0) and inside(c.writes)):
        bad.append(k0)
check(not bad, f"each colour -> BLUE (DEFAULT): set 0 (the stock values) copied back, APPLIED 0 {bad}")
print(f"       {runs} mono_sync cases, {nwr} with a copy")

print("wrappers = the stock memset")
bad = []
for p, (w, old) in POOLS.items():
    for n_ in (0, 1, 5, 16, 31, 32, 33, 100, 257):
        for k in (7, 2):                                          # no change / a change (RED)
            res = []
            for entry in (w, MEMSET):
                c = cpu()
                c.wb(MC, k)
                for i in range(4):
                    c.r[i] = 0x7a000000 + i
                c.r[7] = SENT[7]
                dst = 0x0ffe0001
                for j in range(-4, n_ + 4):
                    c.wb(dst + j, 0x11)
                c.r[15] = 0x0fff0000
                r0 = c.call(entry, (dst, 0xa5, n_))
                res.append((r0, [c.rb(dst + j) for j in range(-4, n_ + 4)], [c.r[i] for i in range(4, 15)], c.r[15]))
            if res[0] != res[1]:
                bad.append((hex(p), n_, k))
check(not bad, f"the 3 wrappers = the stock memset (r0, memory, r4..r14, sp) for 9 sizes, with and without a colour change {bad[:3]}")

print("USB BACKGROUND mapping (own record 0x%x, source record 0x%x + p * 0x3fc + s * 0xa4 + 0x7c)" % (OWNREC, DEVREC))
print("       ColorID " + ", ".join(f"{i} -> {SET_NAMES[SETIDX[i]] if i < 9 else 'BLUE'}" for i in range(10)))
print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
