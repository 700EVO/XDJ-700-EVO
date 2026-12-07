"""verify_list8.py <input app> <app built by transplant.py> : the 8-entry GUI deck-slot list (list8.py, MK2CORE_LIST8).
  V1  every repointed pool word: its stock value and its exact loader set in the input, its new value (G / F + offset) and
      the same loader set in the output; the syms' sites
  V2  whole image (aligned and unaligned words, 0x8 / 0xa / 0xc mirror aliases): nothing points into the old current
      record + list [0x0c0cca38, 0x0c0cca78) or the old frame copy [0x0ba6d0e0, 0x0ba6d1f0); the only words into G / F are
      the 19 pool words and l8_pass's L8_list
  V3  G / F: inside the transplant RAM block, right after RN9 (16-aligned), G + 0x90 = F, F + 0x160 = the block end
      (<= RAM_STRAY_FLOOR, <= the cap), zero in the image, no other RAM number of the syms inside them
  V4  the 5 immediates (input old, output new) with their context: the bra 0x08db601a -> the jsr @r8 0x08db6094 (no other
      branch of the image reaches 0x08db6094), jsr @r8 0x08db60a2, jsr @r13 0x08db68d6, dt r4 0x08dc4d7a, dt r11 0x08dc5586
  V5  the builder's copies and frame clear on the interpreter (memcpy / memset recorded): G[0..0x90) -> F[0..0x90) in two
      parts, the memory cue list 0xa0 -> F + 0x90, the hot cue list 0x30 -> F + 0x130; the clear F[0..0x160)
  V6  FUN_08dc4d4c (the clear) + FUN_08dc4d64 (the init) on poisoned RAM: G = {0, 0, -1, -1} x 9 records, the memory cue
      and hot cue lists as stock, no write outside the GUI block and G
  V7  the handler loop 0x08dc539c..0x08dc5590 (FUN_08dc5124's deck-slot fill) on the interpreter, callees stubbed (the
      compares FUN_08cfb406 / FUN_08cfb37e and the slot id FUN_08d37930 real), >= 400 states: G's entries 0..7 = the
      XDJ-1000MK2 handler FUN_09538264's rule as mapped (list8.py / the design section E), no write outside them / the stack
  V8  l8_pass on the interpreter (random lists of 8 entries, flags / in / out / column counts / counter 95..101 and below):
      columns = FUN_08db4d30 over entries 0..2 + FUN_08db4d30's own flag-8 columns of each entry 3..7 (run as a one-entry
      list) while the counter is below the cap; marker list and counter = the stock pass alone; r8..r15 / pr / MACL kept
  V9  no PC-relative load / mova / branch in a delay slot in l8_pass and the patched code areas
  V10 the pass pool word 0x08db6374 -> l8_pass, its only reader the jsr at 0x08db629c; o8_lreg absent; l8_pass the last
      shim routine
  V11 the unchanged halfwords (list8.UNCHANGED16) and the handler's own8 inputs (mra, the kind table, the slot id)
  V12 a MK2CORE_LIST8=0 build: every listed word / immediate stock, no l8_pass, no G / F
Prints PASS/FAIL per case and 'RESULT: n/n'."""
import json, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU, EmuError
import list8 as L8
from fw import B

SRC, APP = sys.argv[1], sys.argv[2]
S = json.load(open(APP + '.syms.json'))
L = S['labels']
a_in = open(SRC, 'rb').read()
a_out = open(APP, 'rb').read()
res = []


def check(name, cond, detail=''):
    res.append(bool(cond))
    print('%s  %s%s' % ('PASS' if cond else 'FAIL', name, ('  (' + str(detail)[:400] + ')') if detail and not cond else ''))


u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
X = S.get('list8') or {}
ON = bool(X.get('on'))
RAM_STRAY_FLOOR = 0x08c1e2b6

if not ON:
    # ------------------------------------------------------------------ V12: MK2CORE_LIST8=0
    print('NOTE  MK2CORE_LIST8=0 build: the GUI deck-slot list stays 3 entries')
    ok = all(u32(a_out, p) == old and set(L8.pc_loaders(a_out, B, p)) == lds for p, old, lds, w, r in L8.POOLS)
    ok = ok and all(u16(a_out, a) == old for a, old, new, r in L8.IMMS)
    check('V12 LIST8 off: the 19 pool words and 5 immediates stock, no l8_pass label, no G / F', ok and 'l8_pass' not in L
          and not X.get('G') and not X.get('F') and not X.get('sites'))
    print('RESULT: %d/%d' % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)

G, F = X['G'], X['F']
FE = F + L8.F_SIZE
NEWV = {p: L8.new_value({'G': G, 'F': F}, w) for p, old, lds, w, r in L8.POOLS}

# ------------------------------------------------------------------ V1
bad = []
for p, old, lds, w, role in L8.POOLS:
    li, lo = L8.pc_loaders(a_in, B, p), L8.pc_loaders(a_out, B, p)
    if u32(a_in, p) != old or set(li) != lds or u32(a_out, p) != NEWV[p] or set(lo) != lds or li != lo or \
            X['sites'].get('%#x' % p, [None, None])[:2] != [old, NEWV[p]]:
        bad.append((hex(p), hex(u32(a_in, p)), hex(u32(a_out, p)), sorted(map(hex, lo))))
check('V1 %d pool words: stock value + exact loader set in the input, G / F + offset and the same loaders in the output, '
      'the syms sites' % len(L8.POOLS), not bad and len(X['sites']) == len(L8.POOLS) + 1, bad[:4])

# ------------------------------------------------------------------ V2 / V3
old_hits, gf_hits = [], {}
for off in range(0, len(a_out) - 3, 2):
    v = struct.unpack_from('<I', a_out, off)[0] & 0x1fffffff
    if L8.GUI_CUR <= v < L8.GUI_MEM or L8.FRM_CUR <= v < L8.FRM_END:
        old_hits.append((hex(B + off), hex(v)))
    if G <= v < FE:
        gf_hits[B + off] = v
want = dict(NEWV)
want[L['L8_list']] = F + L8.F_LIST
check('V2 whole image (aligned + unaligned, mirror aliases): no word into the old current record / list [%#x, %#x) or the '
      'old frame copy [%#x, %#x)' % (L8.GUI_CUR, L8.GUI_MEM, L8.FRM_CUR, L8.FRM_END), not old_hits, old_hits[:6])
# an unaligned word cannot be a mov.l pointer (SH-4 address error): such a hit is coincidental data and must be either
# the input's own bytes (unchanged) or inside the copied DSP program [dsp_base, end) (C6x data; stage 21 replaces it)
gf_al = {a: v for a, v in gf_hits.items() if a % 4 == 0}
gf_un = {a: v for a, v in gf_hits.items() if a % 4}
un_bad = [hex(a) for a in gf_un if not ((a + 4 - B <= len(a_in) and a_in[a - B:a + 4 - B] == a_out[a - B:a + 4 - B]) or
                                        S['dsp_base'] <= a < S['end'])]
check('V2 the only aligned words into G / F (%#x..%#x): the 19 pool words + L8_list, with their values; %d unaligned '
      'coincidences, each the input\'s own bytes or DSP program data' % (G, FE, len(gf_un)),
      gf_al == want and not un_bad, (sorted((hex(a), hex(v)) for a, v in set(gf_al.items()) ^ set(want.items()))[:6],
                                     un_bad[:4]))
rn9 = (S.get('slot9') or {}).get('rn9')
prev_end = rn9['base'] + rn9['size'] if rn9 else None
syms_in = []


def walk(o, path):
    if isinstance(o, bool):
        return
    if isinstance(o, int):
        if G <= o < FE:
            syms_in.append((path, hex(o)))
    elif isinstance(o, dict):
        for k, v in o.items():
            walk(v, path + '/' + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            walk(v, path + '[%d]' % i)


walk({k: v for k, v in S.items() if k not in ('list8', 'labels', 'xref')}, '')
# the block ends with the 16-byte PTN5 byte slot right after F (zero in the image too)
# MK2CORE_FLAC: the flac variant's tail follows PTN5 (transplant.py's rule): each MK2 FLAC static range at
# the next 16-aligned address + its MK2 low nibble, a 16-byte gap after it, then the heap words {break, end} (16-aligned),
# which end the block; the other variants end with PTN5.  -> the address the PTN5 slot must end at (None: a tail that is
# not laid out by that rule)
def _blk_end(S):
    fl = S.get('flac')
    if not fl:
        return S['ram_end']
    at = S['ptn5'] + 16
    for lo, hi, n in fl['private']:
        at = (at + 15) & ~15
        if n != at + (lo & 15):
            return None
        at += (hi - lo) + 16
    at = (at + 15) & ~15
    return S['ptn5'] + 16 if fl['heap_words'] == at and at + 16 == S['ram_end'] else None
_p5 = S.get('ptn5')
_end_ok = FE == S['ram_end'] if _p5 is None else (
    (FE + 15) & ~15 == _p5 and _p5 + 16 == _blk_end(S) and not any(a_out[FE - B:S['ram_end'] - B]))
check('V3 G %#x / F %#x: in the RAM block after RN9 (16-aligned), G + 0x90 = F, F + 0x160 = the block end %#x (or the '
      'PTN5 slot %s right after F ends it) <= %#x (stray floor) and <= %#x (cap); zero in the image; no other syms RAM '
      'number inside' % (G, F, S['ram_end'], hex(_p5) if _p5 is not None else '-', RAM_STRAY_FLOOR, S['ram_end_cap']),
      prev_end is not None and G == (prev_end + 15) & ~15 and G % 16 == 0 and F == G + L8.G_SIZE and _end_ok
      and S['ram_base'] <= G and S['ram_end'] <= RAM_STRAY_FLOOR and S['ram_end'] <= S['ram_end_cap'] and
      not any(a_out[G - B:FE - B]) and not syms_in and X['g_size'] == L8.G_SIZE and X['f_size'] == L8.F_SIZE,
      (hex(prev_end or 0), syms_in[:4]))

# ------------------------------------------------------------------ V4
ctx = {0x08db601a: lambda: (u16(a_out, 0x08db601a) & 0xf000) == 0xa000 and
       0x08db601a + 4 + 2 * (((u16(a_out, 0x08db601a) & 0xfff) ^ 0x800) - 0x800) == 0x08db6094,
       0x08db6094: lambda: u16(a_out, 0x08db6094) == 0x480b, 0x08db60a2: lambda: u16(a_out, 0x08db60a2) == 0x480b,
       0x08db68d6: lambda: u16(a_out, 0x08db68d6) == 0x4d0b, 0x08dc4d7a: lambda: u16(a_out, 0x08dc4d7a) == 0x4410,
       0x08dc5586: lambda: u16(a_out, 0x08dc5586) == 0x4b10}
reach = []
for a in range(0x08db6094 - 4096, 0x08db6094 + 4096, 2):
    op = u16(a_out, a)
    if op >> 12 in (0xa, 0xb):
        t = a + 4 + 2 * (((op & 0xfff) ^ 0x800) - 0x800)
    elif op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
        t = a + 4 + 2 * (((op & 0xff) ^ 0x80) - 0x80)
    else:
        continue
    if t == 0x08db6094:
        reach.append(hex(a))
imm_ok = all(u16(a_in, a) == old and u16(a_out, a) == new and X['imm'].get('%#x' % a, [None, None])[:2] == [old, new]
             for a, old, new, r in L8.IMMS)
check('V4 the 5 immediates (copy #1 112, copy #2 32, clear 88 words, init 4 turns, handler 8 slots) with their context '
      '(bra -> jsr @r8, jsr @r8, jsr @r13, dt r4, dt r11); 0x08db6094 reached only by the bra at 0x08db601a',
      imm_ok and all(f() for f in ctx.values()) and reach == ['0x8db601a'] and len(X['imm']) == len(L8.IMMS),
      (reach, [hex(a) for a, f in ctx.items() if not f()]))


# ------------------------------------------------------------------ V5
def rec_stub(c, log, kind):
    def f(cpu):
        log.append((kind, cpu.r[4], cpu.r[5], cpu.r[6]))
        cpu.r[0] = cpu.r[4]
    return f


c = CPU(bytearray(a_out))
log = []
c.stubs[L8.MEMCPY] = rec_stub(c, log, 'cpy')
c.r[15] = 0x0ffe0000
c.r[14] = 0xffe7ffff
c.call(0x08db600a, max_steps=200, pr=0x08db60c4)
cpy = [(a, b, n) for k, a, b, n in log]
want5 = [(F, G, 0x70), (F + 0x70, G + 0x70, 0x20), (F + L8.F_MEM, L8.GUI_MEM, 0xa0), (F + L8.F_HC, L8.GUI_HC, 0x30)]
c = CPU(bytearray(a_out))
log2 = []
c.stubs[L8.MEMSET] = rec_stub(c, log2, 'set')
c.r[15] = 0x0ffe0000
c.call(0x08db68c6, max_steps=50, pr=0x08db68da)
check('V5 the builder\'s copies on the interpreter = G[0..0x70) + G[0x70..0x90) -> F (current record + 8 entries), memory '
      'cue list 0xa0 -> F+0x90, hot cue list 0x30 -> F+0x130; the frame clear = memset(F, 0, 0x160)',
      cpy == want5 and log2 == [('set', F, 0, L8.F_SIZE)],
      ([tuple(map(hex, x)) for x in cpy], [tuple(map(str, x)) for x in log2]))

# ------------------------------------------------------------------ V6
c = CPU(bytearray(a_out))
for a in list(range(L8.GUI_HDR - 0x20, L8.GUI_END + 0x40, 4)) + list(range(G - 0x20, FE + 0x20, 4)):
    c.poke32(a, 0xa5a5a5a5)


def memset_stub(cpu):
    for i in range(0, cpu.r[6], 4):
        cpu.write(cpu.r[4] + i, 4, cpu.r[5])
    cpu.r[0] = cpu.r[4]


c.stubs[L8.MEMSET] = memset_stub
c.r[15] = 0x0ffe0000
c.call(0x08dc4d4c, max_steps=400)
recs = lambda base, n: [tuple(c.peek32(base + 16 * i + 4 * k) for k in range(4)) for i in range(n)]
E0 = (0, 0, 0xffffffff, 0xffffffff)
outside = [hex(a) for a, n, v in c.writes if not (L8.GUI_HDR <= a < L8.GUI_END or G <= a < G + L8.G_SIZE or
                                                    0x0ffe0000 - 0x40 <= a < 0x0ffe0000)]
check('V6 the GUI clear + init on poisoned RAM: G = {0, 0, -1, -1} x 9 (current record + 8 entries), memory cue list 10 and '
      'hot cue list 3 as stock, F untouched, no write outside the GUI block and G',
      recs(G, 9) == [E0] * 9 and recs(L8.GUI_MEM, 10) == [E0] * 10 and recs(L8.GUI_HC, 3) == [E0] * 3 and not outside and
      all(c.peek32(a) == 0xa5a5a5a5 for a in range(F, FE, 4)) and c.peek32(G - 4) == 0xa5a5a5a5,
      (recs(G, 9)[:3], outside[:4]))

# ------------------------------------------------------------------ V7: the handler's deck-slot fill
F_OTHER, F_VALID, F_IN, F_ISLOOP, F_OUT, F_ST6, F_ACT, F_CUR, F_KEY = (0x08d37952, 0x08d4d0c8, 0x08d4dd8c, 0x08d4d0f2,
                                                                      0x08d4ddba, 0x08d4cf68, 0x08d4d174, 0x08d4b0ca,
                                                                      0x08cf9748)
assert [u32(a_out, p) for p in (0x08dc55b8, 0x08dc55bc, 0x08dc55d4, 0x08dc55d8, 0x08dc55dc, 0x08dc55e4, 0x08dc55e8,
                                0x08dc55b0, 0x08dc5340)] == [F_OTHER, F_VALID, F_IN, F_ISLOOP, F_OUT, F_ST6, F_ACT, F_CUR,
                                                              F_KEY]
MRA, RT = u32(a_out, 0x08dc55c0), u32(a_out, 0x08dc55cc)
MODE17 = u32(a_out, 0x08dc55c8) + 0x1704
LOOP0, LOOP1 = 0x08dc539c, 0x08dc5590
STK = 0x0ffe0000
M32 = 0xffffffff


def model(st):
    """the XDJ-1000MK2 handler FUN_09538264's per-slot rule as mapped to the 700 (list8.py / the design section E)"""
    out = {}
    key = st['key']
    for s in range(1, 9):
        i = s - 1
        sl = st['slot'][s]
        if sl['other'] & 0xff or not sl['valid']:
            continue
        r = sl['rec']
        if r[1] == 0:                                   # rec + 0x84 == 0: no record
            continue
        if not (r[0] & 0xffffff == key[0] & 0xffffff and r[1:] == key[1:]):    # FUN_08cfb406 (bytes 0..2, words 4..24)
            continue
        k17 = key[3] == 23
        if k17:
            e = st['rt'][i]
            if st['mode17'] != 1 or not (e[1] & 0xffffff == key[0] & 0xffffff and e[2] == key[1]) or e[0] != key[2]:
                continue
        ln = st['len']
        clamp = lambda v: 0 if ln not in (0, M32) and v > ln else v
        vin = clamp(sl['in'])
        vout = clamp(sl['out']) if sl['isloop'] else M32
        fl = 0x40 | (1 if k17 else 0)
        if vout != M32:
            fl |= 0x20
            if st['st6'] == 0 and st['act'] != 0 and st['cur'] == s:
                fl |= 8
        out[i] = (st['poison'][i][0], fl, vin, vout)
    return [tuple(out.get(i, st['poison'][i])) for i in range(8)]


def run_handler(st, img=a_out):
    c = CPU(bytearray(img))
    sl = st['slot']
    c.stubs[F_OTHER] = lambda cpu: cpu.r.__setitem__(0, sl.get(cpu.r[4], sl[0])['other'])
    c.stubs[F_VALID] = lambda cpu: cpu.r.__setitem__(0, sl.get(cpu.r[4], sl[0])['valid'])
    c.stubs[F_IN] = lambda cpu: cpu.r.__setitem__(0, sl.get(cpu.r[4], sl[0])['in'])
    c.stubs[F_ISLOOP] = lambda cpu: cpu.r.__setitem__(0, sl.get(cpu.r[4], sl[0])['isloop'])
    c.stubs[F_OUT] = lambda cpu: cpu.r.__setitem__(0, sl.get(cpu.r[4], sl[0])['out'])
    c.stubs[F_ST6] = lambda cpu: cpu.r.__setitem__(0, st['st6'])
    c.stubs[F_ACT] = lambda cpu: cpu.r.__setitem__(0, st['act'])
    c.stubs[F_CUR] = lambda cpu: cpu.r.__setitem__(0, st['cur'])

    def key_stub(cpu):
        for k, v in enumerate(st['key']):
            cpu.write(cpu.r[4] + 4 * k, 4, v)
        cpu.r[0] = 0
    c.stubs[F_KEY] = key_stub
    for i in range(9):
        s = i + 1
        r = (sl.get(s) or sl[0])['rec']
        base = MRA + 0x68 * i
        for off, v in zip((0x80, 0x84, 0x7c, 0x68, 0x6c, 0x70, 0x74), r):
            c.poke32(base + off, v)
    for i in range(8):
        for k, v in enumerate(st['rt'][i]):
            c.poke32(RT + 16 * i + 4 * k, v)
        for k, v in enumerate(st['poison'][i]):
            c.poke32(G + 0x10 + 16 * i + 4 * k, v)
    for k in range(4):
        c.poke32(G + 0x90 + 4 * k, 0x5a5a5a5a)
        c.poke32(G + 4 * k, 0x5a5a5a5a)
    c.poke32(MODE17, st['mode17'])
    c.r = [0x6b6b0000 | n for n in range(16)]
    c.r[13], c.r[14], c.r[15] = F_KEY, 0xffe7ffff, STK
    c.poke32(STK + 0x90, st['len'])
    c.writes = []
    c.call(LOOP0, max_steps=20000, pr=LOOP1)
    got = [tuple(c.peek32(G + 0x10 + 16 * i + 4 * k) for k in range(4)) for i in range(8)]
    wr = [hex(a) for a, n, v in c.writes if not (G + 0x10 <= a < G + 0x90 or STK - 0x1000 <= a < STK + 0x200)]
    return got, wr


rnd = random.Random(1123)


def gen(i):
    key = [rnd.getrandbits(32), rnd.getrandbits(32) | 1, rnd.getrandbits(32), rnd.choice((23, 23, 7, 1, 0x17)),
           rnd.getrandbits(32), rnd.getrandbits(32), rnd.getrandbits(32)]
    ln = rnd.choice((0, M32, 100, 1000, 5000, 0x7fffffff))
    st = {'key': key, 'len': ln, 'st6': rnd.choice((0, 0, 0, 1)), 'act': rnd.choice((1, 1, 1, 0)),
          'cur': rnd.choice(range(0, 10)), 'mode17': rnd.choice((1, 1, 0, 2)), 'slot': {}, 'rt': [], 'poison': []}
    for s in range(0, 10):
        rec = list(key[:1]) + list(key[1:3]) + list(key[3:])
        rec = [key[0] ^ (rnd.getrandbits(8) << 24), key[1], key[2], key[3], key[4], key[5], key[6]]
        mis = rnd.random()
        if mis < 0.12:
            j = rnd.randrange(7)
            rec[j] ^= (1 << rnd.randrange(24 if j == 0 else 32))
        elif mis < 0.17:
            rec[1] = 0
        isl = rnd.choice((0, 1, 1))
        a1 = rnd.choice((rnd.randint(0, 6000), ln, (ln + 1) & M32, 0, M32))
        a2 = rnd.choice((a1 + rnd.randint(0, 300), M32, ln, (ln + 1) & M32, 0))
        st['slot'][s] = {'other': rnd.choice((0, 0, 0, 0, 1, 0x100)), 'valid': rnd.choice((1, 1, 1, 0, 2)), 'rec': rec,
                         'in': a1 & M32, 'out': a2 & M32, 'isloop': isl}
    for k in range(8):
        e = [key[2], (key[0] & 0xffffff) | (rnd.getrandbits(8) << 24), key[1], rnd.getrandbits(32)]
        if rnd.random() < 0.2:
            e[rnd.choice((0, 1, 2))] ^= 2
        st['rt'].append(e)
        st['poison'].append((0xa5a50000 | k, 0xa5a5a5a5, 0xa5a5a5a5, 0xa5a5a5a5))
    if i % 4 == 0:                                       # bias: a live D..H / A..C hot loop, the flag-8 side
        s = rnd.randint(1, 8)
        st['cur'], st['st6'], st['act'] = s, 0, 1
        st['slot'][s].update({'other': 0, 'valid': 1, 'isloop': 1, 'rec': [key[0], key[1], key[2], key[3], key[4],
                                                                          key[5], key[6]]})
    return st


states = [gen(i) for i in range(420)]
# crafted: every slot 1..8 as the current loop with all others valid; record mismatch per slot; the clamp edges
for s in range(1, 9):
    st = gen(0)
    st.update({'cur': s, 'st6': 0, 'act': 1, 'len': 1000})
    st['key'][3] = 7
    for t in range(1, 10):
        st['slot'][t].update({'other': 0, 'valid': 1, 'isloop': 1, 'in': 10 * t, 'out': 10 * t + 5,
                              'rec': list(st['key'])})
    states.append(st)
    st2 = json.loads(json.dumps(st), object_hook=lambda d: {int(k) if k.isdigit() else k: v for k, v in d.items()})
    st2['slot'][s]['rec'][5] ^= 1
    states.append(st2)
for ln, a1, a2 in ((1000, 1000, 1000), (1000, 1001, 1001), (0, 5000, 6000), (M32, 5000, 6000), (1000, 999, 1001)):
    st = gen(0)
    st.update({'cur': 5, 'st6': 0, 'act': 1, 'len': ln})
    st['key'][3] = 7
    st['slot'][5].update({'other': 0, 'valid': 1, 'isloop': 1, 'in': a1, 'out': a2, 'rec': list(st['key'])})
    states.append(st)
bad, nfl8, nent, nk17 = [], 0, 0, 0
for st in states:
    want = model(st)
    try:
        got, wr = run_handler(st)
    except EmuError as e:
        bad.append(('emu', str(e)))
        continue
    nfl8 += sum(1 for e in want if e[1] != 0xa5a5a5a5 and e[1] & 8)
    nent += sum(1 for e in want if e[1] != 0xa5a5a5a5)
    nk17 += sum(1 for e in want if e[1] != 0xa5a5a5a5 and e[1] & 1)
    if got != want or wr:
        bad.append(([(i, tuple(map(hex, g)), tuple(map(hex, w))) for i, (g, w) in enumerate(zip(got, want)) if g != w][:2],
                    wr[:3]))
fl8_slots = set()
for st in states:
    for i, e in enumerate(model(st)):
        if e[1] != 0xa5a5a5a5 and e[1] & 8:
            fl8_slots.add(i + 1)
check('V7 the handler loop (slots 1..8) on the interpreter, %d states (%d entries, %d active loops on slots %s, %d kind '
      '0x17): G entries 0..7 = the MK2 rule (other device / valid / record + track key / kind 0x17 table + key word / '
      'in, out with the track-length clamp / flags 0x40, 1, 0x20, 8), skipped slots untouched, no write outside G\'s '
      'list and the stack' % (len(states), nent, nfl8, sorted(fl8_slots), nk17),
      not bad and len(states) >= 400 and fl8_slots == set(range(1, 9)) and nk17 > 20, bad[:2])

# ------------------------------------------------------------------ V8: l8_pass
CNT, COLP, MKL = 0x0c6f0000, 0x0c700000, 0x0ba6ca8c
FL = F + L8.F_LIST


def seed8(cpu, st):
    cpu.poke32(L8.WF_CNT, st['n'])
    cpu.poke32(L8.WF_CNT + L8.COL_OFF, COLP)
    for i, v in enumerate(st['cols']):
        cpu.write(COLP + 8 * i, 2, v)
        cpu.write(COLP + 8 * i + 2, 2, 0)
    for i in range(101):
        for o in range(0, 16, 4):
            cpu.poke32(MKL + 16 * i + o, 0)
    for i, e in enumerate(st['list']):
        for o, v in enumerate(e):
            cpu.poke32(FL + 16 * i + 4 * o, v)
    cpu.write(CNT, 2, st['cnt'] & 0xffff)


def snap8(cpu, st):
    return ([cpu.read(COLP + 8 * i, 2) for i in range(len(st['cols']))],
            [cpu.read(COLP + 8 * i + 2, 2) for i in range(len(st['cols']))],
            [cpu.peek32(MKL + 4 * i) for i in range(4 * 104)], cpu.read(CNT, 2))


def ref8(st):
    c = CPU(bytearray(a_out))
    seed8(c, st)
    c.r[15] = 0x0fff0000
    c.call(L8.PASS, (CNT,), max_steps=200000)
    cols, b2, mk, cnt = snap8(c, st)
    cs = cnt - 0x10000 if cnt & 0x8000 else cnt
    nreg = 0
    if cs >= 0 and cs < L8.CAP:
        for k in range(3, 8):
            e = st['list'][k]
            s2 = dict(st)
            s2['list'] = [e, (0, 0, 0, 0), (0, 0, 0, 0)] + [(0, 0, 0, 0)] * 5
            s2['cols'] = [0] * len(st['cols'])
            s2['cnt'] = cs
            x = CPU(bytearray(a_out))
            seed8(x, s2)
            x.r[15] = 0x0fff0000
            x.call(L8.PASS, (CNT,), max_steps=200000)
            add = [x.read(COLP + 8 * i, 2) & 8 for i in range(len(st['cols']))]
            nreg += any(add)
            cols = [a | b for a, b in zip(cols, add)]
    return (cols, b2, mk, cnt), nreg


def gen8(i):
    nc = rnd.choice((0, 1, 40, 200, 600))
    st = {'n': nc, 'cols': [rnd.choice((0, 0, 0, 0x100, 0x10, 0x14, 0x2000)) for _ in range(min(nc + 3, 603))],
          'cnt': rnd.choice((0, 1, 2, 50, 95, 98, 99, 100, 101, 102, -1, -5)), 'list': []}
    for k in range(8):
        fl = rnd.choice((0, 0x40, 0x60, 0x68, 0x69, 0x48, 0x28, 0x08, 0x61))
        a1 = rnd.randint(0, max(nc, 1) + 2)
        a2 = rnd.choice((a1 + rnd.randint(0, 40), M32, a1, nc, nc + 1, max(a1 - 3, 0)))
        st['list'].append((rnd.getrandbits(32), fl, a1, a2 & M32))
    return st


st8 = [gen8(i) for i in range(440)]
for nc, a1, a2 in ((100, 10, 10), (100, 90, 100), (100, 90, 101), (100, 50, 20), (0, 0, 5), (100, 0, 99)):
    for k in (3, 7):
        lst = [(0, 0, 0, 0)] * 8
        lst[k] = (0, 0x68, a1, a2)
        st8.append({'n': nc, 'cols': [0] * 103, 'cnt': 2, 'list': lst})
bad, nreg, n = [], 0, 0
for st in st8:
    want, nr = ref8(st)
    nreg += nr
    c = CPU(bytearray(a_out))
    seed8(c, st)
    c.r = [0x5a5a0000 | i for i in range(16)]
    c.r[15] = 0x0fff0000
    c.macl = 0x12345678
    c.call(L['l8_pass'], (CNT,), max_steps=400000)
    got = snap8(c, st)
    kept = c.r[8:15] == [0x5a5a0000 | i for i in range(8, 15)] and c.r[15] == 0x0fff0000 and c.macl == 0x12345678
    n += 1
    if got != want or not kept:
        bad.append((st['cnt'], st['n'], [(i, hex(x), hex(y)) for i, (x, y) in enumerate(zip(got[0], want[0])) if x != y][:3],
                    got[3], want[3], kept))
# the cap per entry, explicitly: an entry 3..7 region drawn only while the counter is below 101
cap = []
for cnt in (99, 100, 101, 102):
    lst = [(0, 0, 0, 0)] * 8
    lst[5] = (0, 0x68, 10, 20)
    st = {'n': 100, 'cols': [0] * 103, 'cnt': cnt, 'list': lst}
    c = CPU(bytearray(a_out))
    seed8(c, st)
    c.r[15] = 0x0fff0000
    c.call(L['l8_pass'], (CNT,), max_steps=400000)
    cap.append(sum(1 for i in range(103) if c.read(COLP + 8 * i, 2) & 8))
check('V8 l8_pass on the interpreter (%d states, %d entry regions; random 8-entry lists, counters -5..102, column counts '
      '0..600 + the region edges on D and H): columns = FUN_08db4d30 over entries 0..2 + its own flag-8 columns of each '
      'entry 3..7 below the cap; byte +2, marker list and counter = the stock pass; r8..r15 / MACL kept; cap: counter '
      '99 / 100 / 101 / 102 -> %s' % (n, nreg, cap), not bad and nreg >= 40 and cap == [11, 11, 0, 0], bad[:3])

# two facts the interpreter cannot see (a re-run of entry 2 only ORs its own columns again; the column count cannot change
# inside one call there): l8_pass starts at entry 3 (L8_list + 48, index 3, then l8_e) and re-reads the column count before
# each column (mov.l @r1,r2 / tst r2,r2 / bt l8_n at l8_c, as the stock pass's 0x08db4e68..0x08db4e6e)
bt_to = lambda a: a + 4 + 2 * (((u16(a_out, a) & 0xff) ^ 0x80) - 0x80) if u16(a_out, a) >> 8 == 0x89 else None
check('V8 static: l8_pass starts at entry 3 (add #48,r12 / mov #3,r13 right before l8_e) and re-reads the column count '
      'before each column (l8_c: mov.l @r1,r2 / tst r2,r2 / bt l8_n)',
      [u16(a_out, L['l8_e'] - 4), u16(a_out, L['l8_e'] - 2)] == [0x7c30, 0xed03] and
      [u16(a_out, L['l8_c']), u16(a_out, L['l8_c'] + 2)] == [0x6212, 0x2228] and bt_to(L['l8_c'] + 4) == L['l8_n'],
      [hex(u16(a_out, a)) for a in (L['l8_e'] - 4, L['l8_e'] - 2, L['l8_c'], L['l8_c'] + 2, L['l8_c'] + 4)])

# ------------------------------------------------------------------ V9: delay slots
BR_DS = lambda op: (op >> 12 in (0xa, 0xb) or op >> 8 in (0x8d, 0x8f) or op & 0xf0ff in (0x402b, 0x400b, 0x0023, 0x0003)
                    or op in (0x000b, 0x002b))
BR_ANY = lambda op: BR_DS(op) or op >> 8 in (0x89, 0x8b) or op >> 8 == 0xc3
PCREL = lambda op: op >> 12 in (0x9, 0xd) or op >> 8 == 0xc7
pools = set()
areas = [(L['l8_pass'], L['L8_stock']), (0x08db6010, 0x08db601e), (0x08db6094, 0x08db60a6), (0x08db68c6, 0x08db68da),
         (0x08dc4d64, 0x08dc4dda), (0x08dc539c, 0x08dc53b4)]
ds_bad = []
for lo, hi in areas:
    for a in range(lo, hi, 2):
        op = u16(a_out, a)
        if BR_DS(op):
            d = u16(a_out, a + 2)
            if PCREL(d) or BR_ANY(d):
                ds_bad.append((hex(a), hex(op), hex(d)))
check('V9 no PC-relative load / mova / branch in a delay slot: l8_pass and the patched code areas %s' %
      ', '.join('%#x..%#x' % x for x in areas[1:]), not ds_bad, ds_bad)

# ------------------------------------------------------------------ V10
rd = sorted(L8.pc_loaders(a_out, B, L8.PASS_POOL))
own = [k for k in L if k.startswith('L8_') or k.startswith('l8_')]
after = [k for k, v in L.items() if k not in own and L['l8_pass'] <= v < S['rod_base']]
check('V10 the pass pool word %#x: input FUN_08db4d30 -> l8_pass %#x, its only reader the jsr at %#x; o8_lreg absent; '
      'l8_pass the last shim routine' % (L8.PASS_POOL, L['l8_pass'], L8.PASS_READER),
      u32(a_in, L8.PASS_POOL) == L8.PASS and u32(a_out, L8.PASS_POOL) == L['l8_pass'] == X['l8_pass'] and
      rd == [L8.PASS_READER] and u16(a_out, L8.PASS_READER + 2) == 0x430b and 'o8_lreg' not in L and not after and
      len(own) == 9 and u32(a_out, L['L8_stock']) == L8.PASS and u32(a_out, L['L8_cnt']) == L8.WF_CNT and
      u32(a_out, L['L8_off']) == L8.COL_OFF and L['L8_off'] + 4 <= S['rod_base'], (rd, after, len(own)))

# ------------------------------------------------------------------ V11
O8 = S['own8']['ram']
check('V11 unchanged: %s; the handler\'s record table words -> own8 mra %#x, kind table -> own8 r %#x, slot id = '
      'FUN_08d37930 (identity 1..8)' % (', '.join('%#x' % a for a, v, w in L8.UNCHANGED16), O8['mra'], O8['r']),
      all(u16(a_out, a) == v == u16(a_in, a) for a, v, w in L8.UNCHANGED16) and
      all(u32(a_out, p) == O8['mra'] for p in L8.HANDLER_REC_POOLS) and u32(a_out, L8.HANDLER_KIND_POOL) == O8['r'] and
      u32(a_out, L8.HANDLER_SLOTID[0]) == L8.HANDLER_SLOTID[1] and
      [CPU(bytearray(a_out)).call(0x08d37930, (s,)) for s in range(0, 11)] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 0, 0])
print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
