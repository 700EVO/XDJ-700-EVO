"""verify_gate.py: the Tweaks stage GATE CUE (build_gate.py).

  static   (with --in <the stage's input>): only the stage page, the record chain words, the UTILITY literals, the four
           PLAY pool words and (engine stock) the key step / press pool words differ; each hook word = its label, its
           old value = the stock / chain value; the PLAY handlers referred to only by the wrappers' literals
  row      GATE CUE directly under QUANTIZE BEAT VALUE, SLIP FLASHING's record (OFF / ON) with our label, display /
           commit clones on gt_get / gt_set, grey gt_grey; gt_get / gt_set / gt_grey on the interpreter
  record   gt_pack (byte 5 bit 7 = VAR_GATE, the rest of the record kept, then the next packer) / gt_unpack (byte 5 bit 7
           -> VAR_GATE, no record -> OFF, then the next reader) on every index / old byte
  PLAY     g_playA..D against their model (G_STATE x the PLAY key x the handler's return; r4..r7 to the stock handler)
  engine   (engine stock) g_press and gk_step against the models of own8's o8_garm / o8_gstep on the stock tables (pad
           state 0x0b6c3c64, key copy 0x0b6c40b8 A / B / C), g_kstep = gk_step then the stock key step unless it ended
           the step, and end to end through the real stock key step FUN_08d44186 over press / hold / release sequences
  button   (a build with the GATE button, standalone Tweaks: --stock / --mk2 give the art's sources) the hooks (accessor
           literal, PERFORM touch head, PERFORM refresh), the 4 images against Beat Jump range_art.gate_button + the stock
           labels (unpacked into the slot, written back), the ids around them unchanged, gz_touch (tap / outside / held /
           release / main screen / no engine) and gz_ui on the real PERFORM tree (nodes 141 / 142 by GATE_ENG x VAR_GATE)
  mutants  (--mutate) every conditional branch of the stage's code flipped, every pool literal but the FPSCR mask moved:
           each must fail some model case (the button's code: its image / touch / refresh cases)
  --final  the app is a later one (Combined): the stage's page, hooks and words still in place; with --bp <syms> the BPM
           WITH TWO DECIMALS stage (bp19) sits in front of the record chain: its bp_pack / bp_unpack hold the two record
           words and their next heads must be this stage's gt_pack / gt_unpack

usage: verify_gate.py <app> <stage syms> [--in <stage input app>] [--mutate] [--stock <stock app> --mk2 <MK2 app>]
       verify_gate.py <final app> <stage syms> --final [--in <the stage's own output>] [--bp <bp19 syms>]
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
REC_PACK, REC_UNPACK, REC_BUF, REC_IDX = 0x08d69b92, 0x08d6a230, 0x0b707dd0, 0x0e7341ec
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
LABEL_SLIP, OLD_GETTER, OLD_SETTER = 0xa80d48d2, 0x08cf43f8, 0x08cf43ec
F_KSTEP, F_PRESS, F_RELEASE, F_REC = 0x08d44186, 0x08d391e6, 0x08d39696, 0x08d39940
KCUR, KOLD, KREC_MODE, KCURHC, PAD = 0x0b6c40b8, 0x0b6c40e4, 0x0b6c42ec, 0x0b6c41dc, 0x0b6c3c64
PSTATE, GPAUSE, GBUSY = 0x0b6c4264, 0x0b6c4282, 0x0b310424
GLOOPF, G4D0, G270, G283, DFLAG = 0x0b6c41e0, 0x0b3104d0, 0x0b6c4270, 0x0b6c4283, 0x0b6c4274
F_BACKSTOP, F_CMD3, F_OTHERTRK, F_CUELOCK, F_ISCUE = 0x08d37894, 0x08d2f500, 0x08d37952, 0x08d4b0d0, 0x08d3858c
FPM = 0xffe7ffff

opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None
_vals = {sys.argv.index(k) + 1 for k in ('--in', '--stock', '--mk2', '--bp') if k in sys.argv}
args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith('--') and i not in _vals]
APP, SYP = args[0], args[1]
INP = opt('--in')
FINAL, MUTATE = '--final' in sys.argv, '--mutate' in sys.argv
IMG = open(APP, 'rb').read()
SY = json.load(open(SYP))
L = SY['labels']
VAR_GATE, GATE_ENG, G_STATE, G_SLOT = SY['VAR_GATE'], SY['GATE_ENG'], SY['G_STATE'], SY['G_SLOT']
STOCKENG = SY['ENGINE'] == 'stock'
PLAY_POOLS = [tuple(x) for x in SY['PLAY_POOLS']]

u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
res = []


def check(ok, msg):
    res.append(bool(ok))
    print(('  ok   ' if ok else '  FAIL ') + msg)


def ustr(d, a):
    a &= 0x1fffffff
    s = ''
    while u16(d, a):
        s += chr(u16(d, a)); a += 2
    return s


# ================================================================================================ static
print('static')
HOOKW = {h[0]: (h[1], h[2]) for h in SY['HOOKS']}
# a later stage in front of the record chain (--final --bp): its entry holds the word, its next head is ours
AHEAD = {}
if opt('--bp'):
    assert FINAL, "--bp with --final only"
    _bp = json.load(open(opt('--bp')))['bp']
    AHEAD = {REC_PACK + 6: (_bp['labels']['bp_pack'], _bp['chain']['pack']),
             REC_UNPACK + 8: (_bp['labels']['bp_unpack'], _bp['chain']['unpack'])}
    check(all(u32(IMG, a) == ent and nxt == L[HOOKW[a][1]] for a, (ent, nxt) in AHEAD.items()),
          "--bp: the BPM stage's bp_pack / bp_unpack hold the record words, their next heads = gt_pack / gt_unpack")
check(all(u32(IMG, a) == L[lab] or (a in AHEAD and u32(IMG, a) == AHEAD[a][0] and AHEAD[a][1] == L[lab])
          for a, (old, lab) in HOOKW.items()) and
      set(HOOKW) == {REC_PACK + 6, REC_UNPACK + 8} | {p for p, s, l in PLAY_POOLS} | set(SY['KSTEP_POOLS']) | set(SY['PRESS_POOLS'])
      | ({SY['ACC_LIT'], SY['TOUCH_LIT'], SY['UI_SLOT']} if SY.get('BUTTON') else set()),
      f"the {len(HOOKW)} hook words point at their labels (record chain, 4 PLAY{', 2 key step, 2 press' if STOCKENG else ''}"
      f"{', the GATE button: accessor, touch, refresh' if SY.get('BUTTON') else ''})")
check(not (SY.get('BUTTON') and not SY['OWN_WORDS']), "the GATE button only without --bjr (in the Combined build stage 3b draws it, once)")
check(all(old == s for p, s, l in PLAY_POOLS for a, (old, lab) in HOOKW.items() if a == p) and
      all(HOOKW[a][0] == F_KSTEP for a in SY['KSTEP_POOLS']) and all(HOOKW[a][0] == F_PRESS for a in SY['PRESS_POOLS']) and
      (HOOKW[REC_PACK + 6][0], HOOKW[REC_UNPACK + 8][0]) == (SY['chain']['pack'], SY['chain']['unpack']),
      "their old values: the stock PLAY handlers / key step / press, the record chain's previous heads")
words = [B + 4 * i for i in range(len(IMG) // 4)]
_ph = {s for p, s, l in PLAY_POOLS}
refs = sorted(a for a in words if u32(IMG, a) & 0x1fffffff in _ph)
check(refs == sorted(L['L_gp' + l[-1]] for p, s, l in PLAY_POOLS) and
      all(u32(IMG, L['L_gp' + l[-1]]) == s and L[l] <= L['L_gp' + l[-1]] < L[l] + 0x60 for p, s, l in PLAY_POOLS),
      f"the four PLAY handlers referred to only by the wrappers' literals (within 0x60 B of each wrapper) {[hex(a) for a in refs]}")
if STOCKENG:
    for t, nm in ((F_KSTEP, 'key step'), (F_PRESS, 'press')):
        r_ = sorted(a for a in words if u32(IMG, a) & 0x1fffffff == t)
        want = [L['K_kstep'] if t == F_KSTEP else L['P_press']]
        check(r_ == want, f"the stock {nm} {t:#x} referred to only by our literal {[hex(a) for a in r_]}")
    check([u16(IMG, F_KSTEP + 2 * i) for i in range(5)] == [0x2fd6, 0x2fe6, 0x4f22, 0xd672, 0x6062] and u32(IMG, GATE_ENG) == 1,
          "the stock key step FUN_08d44186 in place (no own8), GATE_ENG 1 (the row live)")
elif not FINAL:
    check(u32(IMG, GATE_ENG) == 0, "engine none: GATE_ENG 0 as built (own8 sets it on route B)")
check(all(u32(IMG, w) == 0 for w in (VAR_GATE, G_STATE, G_SLOT)), "VAR_GATE / G_STATE / G_SLOT 0 as built (OFF)")
if INP and FINAL:                                      # --in = the stage's own output: its code / clones unchanged since
    STG = open(INP, 'rb').read()
    rng = [(SY['code'], SY['code_end']), (SY['DISP'], SY['DISP'] + 0xb0), (SY['COMMIT'], SY['COMMIT'] + 0x28)]
    check(all(IMG[a - B:e - B] == STG[a - B:e - B] for a, e in rng), "the stage's code and row clones unchanged in the final app")
if INP and not FINAL:
    INIMG = open(INP, 'rb').read()
    allowed = set(HOOKW) | set(LIT_BASE) | set(LIT_CNT)
    if not SY['OWN_WORDS'] and STOCKENG:
        allowed.add(GATE_ENG)
    diff = [B + i for i in range(min(len(IMG), len(INIMG))) if IMG[i] != INIMG[i]]
    outside = [a for a in diff if not (SY['AREA'] <= a < SY['AREA_END']) and not any(w <= a < w + 4 for w in allowed)]
    check(not outside and len(IMG) == SY['AREA_END'] - B and len(INIMG) <= SY['AREA'] - B,
          f"only the stage page and the {len(allowed)} hook / literal words changed {[hex(a) for a in outside[:6]]}")
    check(set(IMG[SY['AREA_USED'] - B:SY['AREA_END'] - B]) <= {0xff}, "the page's rest 0xff")
# ================================================================================================ row
print('row')
ARR, N = u32(IMG, LIT_BASE[0]), u32(IMG, u32(IMG, LIT_CNT[0]))
labs = [ustr(IMG, u32(IMG, ARR + 0x34 * i)) for i in range(N)]
gi = labs.index('GATE CUE') if 'GATE CUE' in labs else -1
check(all(u32(IMG, a) == ARR for a in LIT_BASE) and all(u32(IMG, a) == u32(IMG, LIT_CNT[0]) for a in LIT_CNT) and
      labs.count('GATE CUE') == 1 and gi > 0 and labs[gi - 1] == 'QUANTIZE BEAT VALUE' and
      (N >= SY['NREC'] if FINAL else (N == SY['NREC'] and ARR == SY['ARR'])), f"UTILITY: GATE CUE (row {gi} of {N}) directly under QUANTIZE BEAT VALUE {labs[max(0, gi - 2):gi + 2]}")
g = ARR + 0x34 * gi
slip = ARR + 0x34 * labs.index('SLIP FLASHING')
pool = lambda a, n: {u32(IMG, x) for x in range(a, a + n + 64, 4)}
check(u32(IMG, g + 4) == u32(IMG, slip + 4) and u32(IMG, g + 8) == 2 and
      all(u32(IMG, g + o) == u32(IMG, slip + o) for o in (0x0c, 0x10, 0x14, 0x18, 0x20, 0x24, 0x30)) and
      u32(IMG, slip) == LABEL_SLIP and u32(IMG, g) == 0xa0000000 | SY['LABEL'] & 0x1fffffff,
      "the record: SLIP FLASHING's (its OFF / ON values, n = 2), our label")
check(u32(IMG, g + 0x1c) == SY['DISP'] and L['gt_get'] in pool(SY['DISP'], 0xb0) and OLD_GETTER not in pool(SY['DISP'], 0xb0)
      and u32(IMG, g + 0x28) == SY['COMMIT'] and L['gt_set'] in pool(SY['COMMIT'], 0x28)
      and OLD_SETTER not in pool(SY['COMMIT'], 0x28) and u32(IMG, g + 0x2c) == L['gt_grey'],
      "display -> gt_get, commit -> gt_set, grey -> gt_grey")
SENT = {i: 0x1000 + i for i in range(8, 15)}


def cpu(img=IMG):
    c = CPU(bytearray(img))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    return c


def kept(c):
    return all(c.r[i] == SENT[i] for i in range(8, 15)) and c.r[15] == 0x0fff0000


ok = []
for var in (0, 1, 2, 3, 0xffffffff):
    c = cpu(); c.poke32(VAR_GATE, var); c.call(L['gt_get'], ())
    ok.append(c.r[0] == var & 1 and kept(c))
for idx in (0, 1, 2, 3):
    c = cpu(); c.poke32(VAR_GATE, 7); c.call(L['gt_set'], (idx,))
    ok.append(c.peek32(VAR_GATE) == idx & 1 and kept(c))
for eng in (0, 1, 2):
    c = cpu(); c.poke32(GATE_ENG, eng); c.call(L['gt_grey'], ())
    ok.append(c.r[0] == (1 if eng == 0 else 0) and kept(c))
check(all(ok), f"gt_get (VAR_GATE & 1), gt_set (r4 & 1), gt_grey (1 while GATE_ENG 0); r8..r15 kept {ok}")

# ================================================================================================ record
print('record')
NEXT_P, NEXT_U = SY['chain']['pack'], SY['chain']['unpack']


def rec_cases(img):
    bad = []
    for gv in (0, 1, 3):
        for idx in (0, 1):
            for old in (0x00, 0xff, 0x7f, 0x80, 0x04, 0x84, 0x44, 0xc4):
                c = cpu(img); hit = []
                c.stubs[NEXT_P] = lambda cc, hit=hit: hit.append('next')
                c.poke32(VAR_GATE, gv); c.poke32(REC_IDX, idx)
                rb = REC_BUF + 40 * idx
                for i in range(40):
                    c.wb(rb + i, 0x5a)
                c.wb(rb + 5, old)
                try:
                    c.call(L['gt_pack'], (), max_steps=200)
                    got = [c.rb(rb + i) for i in range(40)]
                    k = kept(c)
                except Exception as e:
                    got, k = repr(e)[:50], False
                want = [0x5a] * 40
                want[5] = (old & 0x7f) | ((gv & 1) << 7)
                if got != want or hit != ['next'] or not k:
                    bad.append(('pack', gv, idx, old, got if isinstance(got, str) else got[5], hit))
    for b5 in (0x00, 0x80, 0x7f, 0xff, 0x04, 0x84, 0x40):
        for flag in (0, 1):
            c = cpu(img); hit = []
            c.stubs[NEXT_U] = lambda cc, hit=hit: hit.append((cc.r[4], cc.r[5]))
            c.poke32(VAR_GATE, 7)
            buf = 0x0b700000
            c.wb(buf + 5, b5)
            try:
                c.call(L['gt_unpack'], (buf, flag), max_steps=200)
                got, k = c.peek32(VAR_GATE), kept(c)
            except Exception as e:
                got, k = repr(e)[:50], False
            want = (b5 >> 7) if flag else 0
            if got != want or hit != [(buf, flag)] or not k:
                bad.append(('unpack', b5, flag, got, want, hit))
    return bad


_rb = rec_cases(IMG)
check(not _rb, f"gt_pack: byte 5 bit 7 = VAR_GATE & 1, the other 39 bytes and bits kept, then the next packer; gt_unpack: "
      f"bit 7 -> VAR_GATE (no record / the ROM default 0x04 -> OFF), then the next reader with r4 / r5 {_rb[:3]}")

# ================================================================================================ PLAY
print('PLAY')
PLAYING = lambda st, pz: st in (3, 4, 8) and pz == 0


def play_cases(img, n=120, seed=7):
    rnd = random.Random(seed)
    bad = []
    for i in range(n):
        for _a, stock, lab in PLAY_POOLS:
            c = cpu(img); hit = []
            ret = rnd.choice([0, 1, 0x55])

            def fh(cc, hit=hit, ret=ret):
                hit.append((cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
                cc.r[0] = ret
            c.stubs[stock] = fh
            gh, kc = rnd.choice([0, 1, 2, 3]), rnd.choice([0, 4, 0xfb, 0xff, 0x05])
            c.poke32(G_STATE, gh); c.wb(KCUR + 0x23, kc)
            a4 = tuple(rnd.randrange(1 << 30) for _ in range(4))
            try:
                r0 = c.call(L[lab], a4, max_steps=200)
                got, k = (r0, c.peek32(G_STATE), hit), kept(c)
            except Exception as e:
                got, k = repr(e)[:60], False
            want = (1, 3, []) if gh and kc & 4 else (ret, 0 if gh == 3 else gh, [a4])
            if got != want or not k:
                bad.append((lab, gh, kc, got, want))
    return bad


_pb = play_cases(IMG)
check(not _pb, "g_playA..D: a session (1 / 2) or latched (3) with PLAY down -> 3, swallowed (r0 1); latched and PLAY up -> "
      f"0, then the stock handler; none -> the stock handler with r4..r7, its r0; r8..r15 kept {_pb[:3]}")

# ================================================================================================ engine (stock)
KEYBITS = [(0x22, 0x40), (0x22, 0x80), (0x23, 0x01)]      # A / B / C in the key copy


def garm_model(gh, gsl, var, st, pz, pad, oth, lock, s):
    if gh:
        return (gh, s) if pad in (1, 2) else (0, gsl)
    if not var & 1 or st in (0, 11) or PLAYING(st, pz) or pad not in (1, 2) or oth or lock:
        return gh, gsl
    return 1, s


def gstep_model(gh, st, pz, k22, k23, busy, lf, v4d0, gsl):
    """-> (r0, G_STATE after, calls, 0x0b6c4270 written or None)"""
    if gh == 0:
        return 0, 0, [], None
    if gh == 3:
        return 0, (3 if k23 & 4 else 0), [], None
    if st in (0, 11):
        return 0, 0, [], None
    if gh == 1 and PLAYING(st, pz):
        gh = 2
    elif gh == 2 and not PLAYING(st, pz):
        return 0, 0, [], None
    if k22 & 0xc0 or k23 & 1:
        return 0, gh, [], None
    if busy == 0xff:
        return 1, gh, [], None
    return 1, 0, [('stop', None, None), ('cmd3', gsl, 1)], (v4d0 if lf == 1 else None)


STATES = [0, 2, 3, 4, 5, 6, 7, 8, 9, 11]


def engine_cases(img, n=400, seed=13):
    rnd = random.Random(seed)
    bad = []
    for i in range(n):
        # g_press
        c = cpu(img); calls = []

        def stb(a, name, ret, c=c, calls=calls):
            def f(cc, name=name, ret=ret):
                calls.append((name, cc.r[4]))
                cc.r[0] = ret
            c.stubs[a] = f
        gh, gsl, var = rnd.choice([0, 0, 0, 1, 2, 3]), rnd.randrange(1, 4), rnd.choice([0, 1, 1, 1, 2, 3])
        st, pz, s = rnd.choice(STATES), rnd.choice([0, 0, 1]), rnd.randrange(1, 4)
        pad, oth, lock = rnd.choice([1, 1, 1, 0, 2, 2, 3, 5, 0xffffffff]), rnd.choice([0, 0, 0, 1]), rnd.choice([0, 0, 0, 1])
        stb(F_OTHERTRK, 'oth', oth); stb(F_CUELOCK, 'lock', lock); stb(F_PRESS, 'press', 0x77)
        c.poke32(G_STATE, gh); c.poke32(G_SLOT, gsl); c.poke32(VAR_GATE, var); c.poke32(PSTATE, st); c.wb(GPAUSE, pz)
        for k in range(4):
            c.poke32(PAD + 4 * k, pad if k == s else rnd.choice([0, 1, 2]))
        try:
            r0 = c.call(L['g_press'], (s,), max_steps=400)
            got, k_ = (c.peek32(G_STATE), c.peek32(G_SLOT)), kept(c)
        except Exception as e:
            r0, got, k_ = None, repr(e)[:60], False
        want = garm_model(gh, gsl, var, st, pz, pad, oth, lock, s)
        pr_ = [x for x in calls if x[0] == 'press']
        if got != want or not k_ or pr_ != [('press', s)] or r0 != 0x77 or any(a != s for n_, a in calls if n_ == 'oth'):
            bad.append(('press', gh, gsl, var, st, pz, pad, oth, lock, s, got, want, calls))
        # gk_step through g_kstep (the stock key step stubbed)
        c = cpu(img); calls = []

        def stb2(a, name, c=c, calls=calls):
            def f(cc, name=name):
                calls.append((name, cc.r[4] if name == 'cmd3' else None, cc.r[5] if name == 'cmd3' else None))
                if name == 'cmd3':
                    calls.append(('r6', cc.r[6], None))
                cc.r[0] = 0x99 if name == 'kstep' else 0
            c.stubs[a] = f
        stb2(F_BACKSTOP, 'stop'); stb2(F_CMD3, 'cmd3'); stb2(F_KSTEP, 'kstep')
        gh, st, pz = rnd.choice([0, 1, 1, 2, 2, 3]), rnd.choice(STATES), rnd.choice([0, 0, 1])
        k22, k23 = rnd.choice([0, 0, 0x40, 0x80, 0x3f, 0xc0]), rnd.choice([0, 0, 1, 4, 5, 0xfa, 0xfe])
        busy, lf = rnd.choice([0, 0, 0xff, 1]), rnd.choice([0, 1, 1, 2])
        v4d0, dfl, gsl = rnd.randrange(1, 1 << 20), rnd.randrange(1, 1 << 16), rnd.randrange(1, 4)
        c.poke32(G_STATE, gh); c.poke32(G_SLOT, gsl); c.poke32(PSTATE, st); c.wb(GPAUSE, pz); c.wb(GBUSY, busy)
        c.poke32(GLOOPF, lf); c.poke32(G4D0, v4d0); c.poke32(DFLAG, dfl); c.poke32(G270, 0x1234); c.wb(G283, 0x77)
        c.wb(KCUR + 0x22, k22); c.wb(KCUR + 0x23, k23)
        try:
            r0 = c.call(L['g_kstep'], (), max_steps=400)
            k_ = kept(c)
            got = (c.peek32(G_STATE), [x for x in calls if x[0] in ('stop', 'cmd3')],
                   c.peek32(G270) if c.peek32(G270) != 0x1234 else None)
            r6 = [x[1] for x in calls if x[0] == 'r6']
            ks = [x for x in calls if x[0] == 'kstep']
            b283 = c.rb(G283)
        except Exception as e:
            r0, got, k_, r6, ks, b283 = None, repr(e)[:60], False, [], [], None
        w0, wst, wcalls, w270 = gstep_model(gh, st, pz, k22, k23, busy, lf, v4d0, gsl)
        want = (wst, wcalls, w270)
        if got != want or not k_ or (len(ks) == 1) != (w0 == 0) or r0 != (0x99 if w0 == 0 else 1) or \
                (wcalls and (r6 != [dfl] or b283 != 0)) or (not wcalls and b283 != 0x77):
            bad.append(('kstep', gh, st, pz, k22, k23, busy, lf, gsl, got, want, r0, ks, r6, b283))
    return bad


if STOCKENG:
    print('engine')
    _eb = engine_cases(IMG)
    check(not _eb, "g_press / g_kstep (gk_step + the stock key step) against own8's o8_garm / o8_gstep models on the stock "
          "tables (400 random states each: G_STATE, GATE, player state, pause byte, pad states, other track / CUE lock, the "
          f"A / B / C / PLAY keys, engine busy, loop flag; r8..r15 kept) {_eb[:2]}")

    # end to end through the REAL stock key step FUN_08d44186 (its press / release reached through our pool words)
    def e2e(seq, gate_on=1, loops=()):
        c = cpu(); calls = []

        def stb(a, name, ret=0):
            def f(cc):
                calls.append((name, cc.r[4], cc.r[5]))
                cc.r[0] = ret
            c.stubs[a] = f
        stb(F_PRESS, 'press'); stb(F_RELEASE, 'rel'); stb(F_REC, 'rec'); stb(F_OTHERTRK, 'oth', 0)
        stb(F_CUELOCK, 'lock', 0); stb(F_BACKSTOP, 'stop'); stb(F_CMD3, 'cmd3')
        c.poke32(VAR_GATE, gate_on); c.poke32(G_STATE, 0); c.poke32(KREC_MODE, 0); c.poke32(KCURHC, 0); c.wb(GPAUSE, 0)
        for k in range(4):
            c.poke32(PAD + 4 * k, (2 if k in loops else 1) if k else 0)
        prev, log = (0, 0), []
        for keys, st, busy in seq:
            calls.clear()
            k22 = (0x40 if keys & 1 else 0) | (0x80 if keys & 2 else 0)
            k23 = 1 if keys & 4 else 0
            c.wb(KCUR + 0x22, k22); c.wb(KCUR + 0x23, k23); c.wb(KOLD + 0x22, prev[0]); c.wb(KOLD + 0x23, prev[1])
            c.poke32(PSTATE, st); c.wb(GBUSY, busy)
            c.call(L['g_kstep'], (), max_steps=4000)
            log.append(([(n,) if n == 'stop' else (n, a) if n != 'cmd3' else (n, a, b) for n, a, b in calls
                         if n in ('press', 'rel', 'stop', 'cmd3')],
                        c.peek32(G_STATE), c.peek32(G_SLOT)))
            for n, a, b in calls:
                if n == 'press':
                    c.poke32(KCURHC, a)                   # the stock press makes it the current hot cue
            prev = (k22, k23)
        return log
    A_, B_, C_ = 1, 2, 4
    lg = e2e([(A_, 5, 0), (A_, 3, 0), (0, 3, 0)])
    check(lg == [([('press', 1)], 1, 1), ([], 2, 1), ([('stop',), ('cmd3', 1, 1)], 0, 1)],
          f"e2e: paused, A held -> the stock press(1), session; playing -> 2; A up -> no stock release, the back-cue to 1 {lg}")
    lg = e2e([(C_, 5, 0), (C_, 3, 0), (0, 3, 0xff), (0, 3, 0)])
    check(lg == [([('press', 3)], 1, 3), ([], 2, 3), ([], 2, 3), ([('stop',), ('cmd3', 3, 1)], 0, 3)],
          f"e2e: C held from pause, released while the engine is busy -> waits a step, then the back-cue to 3 {lg}")
    lg = e2e([(A_, 3, 0), (0, 3, 0)])
    check(lg == [([('press', 1)], 0, 0), ([('rel', 1)], 0, 0)],
          f"e2e: playing, A pressed and released -> the normal hot cue (press, the stock release), no session {lg}")
    lg = e2e([(A_, 5, 0), (0, 5, 0)], gate_on=0)
    check(lg == [([('press', 1)], 0, 0), ([('rel', 1)], 0, 0)], f"e2e: GATE off -> stock (press, release) {lg}")
    lg = e2e([(A_, 5, 0), (A_, 3, 0), (A_, 5, 0), (0, 5, 0)])
    check(lg == [([('press', 1)], 1, 1), ([], 2, 1), ([], 0, 1), ([('rel', 1)], 0, 1)],
          f"e2e: the deck stops while A is held (CUE / the end) -> session over, the release is stock {lg}")
    lg = e2e([(B_, 5, 0), (B_, 4, 0), (0, 4, 0)], loops=(2,))
    check(lg == [([('press', 2)], 1, 2), ([], 2, 2), ([('stop',), ('cmd3', 2, 1)], 0, 2)],
          f"e2e: hot loop B (pad state 2) held from pause -> press(2), looping -> 2, released -> the back-cue to 2 {lg}")
    lg = e2e([(A_, 5, 0), (A_, 3, 0), (B_, 3, 0), (0, 3, 0)])
    check(lg == [([('press', 1)], 1, 1), ([], 2, 1), ([('press', 2)], 2, 2), ([('stop',), ('cmd3', 2, 1)], 0, 2)],
          f"e2e: in a session from A, A up as B goes down -> press(2), the return point B; all up -> the back-cue to 2 {lg}")

# ================================================================================================ the GATE button
BTN = bool(SY.get('BUTTON'))
if BTN:
    print('button')
    BJ_SRC = os.path.join(HERE, '..', '..', 'XDJ700 Beat Jump', 'src')
    sys.path.append(BJ_SRC)
    import build_mod as bm
    import range_art
    from xdjtools.sh4emu import profile as _profile
    CPUL = _profile('beatjump')                          # (logs the cache ops: the slot's write-back)
    STOCK, MK2 = opt('--stock'), opt('--mk2')
    check(bool(STOCK and MK2), "the GATE button's art: --stock / --mk2 given")
    DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
    ACC = 0x08b29708
    ID0, REGB, NODES, LIMGS = SY['GZ_ID0'], SY['GZ_REG'], SY['PAGE_NODES'], SY['LABEL_IMGS']
    PSX, PSY, PW, PH = SY['RECT']
    SLOT, SLOT_SZ = SY['GZ_SLOT'], SY['GZ_SLOT_SZ']
    check((PSX, PSY, PW, PH) == (18, 205, 68, 26) and SY['PAGE_XY'] == [14, 201] and NODES == [141, 142] and
          LIMGS == [0x16e, 0x16d] and REGB == 0x29, f"the button where 3b's is: screen x 18..85, y 205..230, nodes 141 / 142, region 0x29")
    check(SY['TOUCH_PREV'] == bm.TOUCH_FN and SY['UI_PREV'] == bm.REFRESH_FN and SY['UI_SLOT'] == bm.perform_refresh_slot(IMG)
          and u32(IMG, SY['TOUCH_LIT']) == L['gz_touch'] and u32(IMG, SY['UI_SLOT']) == L['gz_ui'] and
          u32(IMG, SY['ACC_LIT']) == L['gz_acc'] and [u16(IMG, ACC + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009],
          "hooks: touch head -> gz_touch (in front of the stock PERFORM touch), PERFORM refresh -> gz_ui (in front of the "
          "stock refresh), accessor head literal -> gz_acc (in front of the previous entry)")

    def bcpu(img=IMG, cls=None):
        c = (cls or CPU)(bytearray(img)); c.r[15] = 0x0fff0000
        c.ram.update({DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])})
        return c

    # ---- the images: each id unpacks to the stock label + 3b's GATE art (off / on), ids around ours go on unchanged
    want = {}
    if STOCK and MK2:
        stock, mk2 = open(STOCK, 'rb').read(), open(MK2, 'rb').read()
        tw, th, tpx = bm.compose_toggle(mk2, stock, bm.TOGGLE_ART[2], round_from=bm.TOGGLE_ART[0])
        TOG = (tw, th, list(struct.unpack(f'<{tw * th}H', tpx)))
        nd = bm.perform_nodes(IMG)
        for k, (n, iid) in enumerate(zip(NODES, LIMGS)):
            lw, lh, lpx = bm.image(stock, bm.IMGDIR_700, iid)
            r_, t_ = nd[n]
            lx, ly, cur_ = struct.unpack_from('<hhH', IMG, r_ - B + 8)
            for on in (0, 1):
                w, h, bpx = range_art.gate_button(stock, TOG, on)
                H = 201 - ly + h
                pix = list(struct.unpack(f'<{lw * lh}H', lpx)) + [range_art.KEY] * (lw * (H - lh))
                for yy in range(h):
                    for xx in range(w):
                        if bpx[yy * w + xx] != range_art.KEY:
                            pix[(201 - ly + yy) * lw + 14 - lx + xx] = bpx[yy * w + xx]
                want[ID0 + 2 * k + on] = (lw, H, struct.pack(f'<{lw * H}H', *pix))

    def img_cases(img, quick=False):
        bad = []
        c = bcpu(img, CPUL)
        seq = [ID0, ID0 + 1, ID0 + 1, ID0 + 3, ID0 + 2, ID0, ID0 + 3] if not quick else [ID0, ID0 + 3, ID0 + 3]
        for iid in seq:
            c.writes.clear(); c.cacheops.clear(); c.r[4] = 0
            try:
                rec = c.call(ACC, [iid], max_steps=600000)
                w, h = c.read(rec + 4, 2), c.read(rec + 6, 2)
                pxp = c.peek32(rec + 0x0c)
                got = bytes(c.rb(pxp + i) for i in range(w * h * 2))
                okr = (c.rb(rec + 3) == 2 and c.peek32(rec + 0x10) == w * 2 and c.peek32(rec + 0x14) == 0 and
                       c.rb(rec + 24) == 2 and 0x08100000 + c.peek32(rec + 0x20) == pxp == SLOT and c.r[4] == iid and
                       c.peek32(SY['GZ_LAST']) == iid - ID0)       # the tag word names the image the slot holds
                wr = [a for a, n, v in c.writes if SLOT <= a < SLOT + SLOT_SZ]
                purged = {a & ~31 for kd, a, i in c.cacheops if kd == 'ocbp'}
                wb_ok = all((a & ~31) in purged for a in wr) and (not wr or any(kd == 'synco' for kd, a, i in c.cacheops))
                if (w, h, got) != want.get(iid) or not okr or not wb_ok:
                    bad.append((hex(iid), w, h, okr, wb_ok))
            except Exception as e:
                bad.append((hex(iid), repr(e)[:60]))
        # the ids around ours: the previous accessor chain's answer (as in the stage's input)
        if INP and not FINAL:
            ci = bcpu(open(INP, 'rb').read())
        for iid in ((0x16e, 0x16d, 5, 0x900, 0x980, ID0 - 1, ID0 + 4, 0x3fb) if not quick else (ID0 - 1, ID0 + 4)):
            c2_ = bcpu(img)
            try:
                r1 = c2_.call(ACC, [iid], max_steps=3000000)
                if INP and not FINAL:
                    r0_ = ci.call(ACC, [iid], max_steps=3000000)
                    if r1 != r0_ or bytes(c2_.rb(r1 + i) for i in range(44)) != bytes(ci.rb(r0_ + i) for i in range(44)):
                        bad.append(('other', hex(iid), hex(r1), hex(r0_)))
                elif ID0 <= r1 - SY['GZ_RECS'] < ID0 + 4:
                    bad.append(('other', hex(iid)))
            except Exception as e:
                bad.append(('other', hex(iid), repr(e)[:60]))
        return bad
    _ib = img_cases(IMG)
    check(want and not _ib, f"the 4 images (node 141 / 142 label + GATE off / on) unpack into the slot {SLOT:#x} to the stock label "
          f"+ Beat Jump range_art.gate_button (3b's art), records as the accessor leaves them, the tag word = the image, the slot written back (ocbp + "
          f"synco), r4 kept; ids around ours (stock, needle 0x900, font 0x980, {ID0 - 1:#x}, {ID0 + 4:#x}) as before {_ib[:3]}")

    # ---- the touch head
    REGION, MODE, RAW = bm.REGION_VAR, bm.MODE_VAR, 0x0b6c7a28

    def gtouch(img, touching, x, y, mode=7, region=0x1e, gate=0, geng=1):
        c = cpu(img); log = []
        c.stubs[SY['TOUCH_PREV']] = lambda cc: log.append((cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
        c.stubs[REC_PACK] = lambda cc: log.append(('pack', cc.peek32(VAR_GATE)))
        c.poke32(MODE, mode); c.poke32(REGION, region); c.poke32(VAR_GATE, gate); c.poke32(GATE_ENG, geng)
        try:
            c.call(L['gz_touch'], (touching, x, y, RAW), max_steps=400)
            return log, c.peek32(REGION), c.peek32(VAR_GATE), kept(c)
        except Exception as e:
            return repr(e)[:60], None, None, False

    def touch_cases(img):
        bad = []
        for x, y in ((PSX, PSY), (PSX + PW - 1, PSY + PH - 1), (PSX + 30, PSY + 20)):
            for g0 in (0, 1, 3):
                lg, rg, g, k = gtouch(img, 1, x, y, gate=g0)
                want_g = 1 - (g0 & 1)
                if lg != [('pack', want_g)] or rg != REGB or g != want_g or not k:
                    bad.append(('tap', x, y, g0, lg, rg, g))
        for x, y in ((PSX - 1, PSY + 20), (PSX + PW, PSY + 20), (PSX + 30, PSY - 1), (PSX + 30, PSY + PH), (150, 260), (50, 262)):
            lg, rg, g, k = gtouch(img, 1, x, y)
            if lg != [(1, x, y, RAW)] or rg != 0x1e or g != 0 or not k:
                bad.append(('outside', x, y, lg, rg, g))
        for kw, why in (({'mode': 1}, 'main screen'), ({'geng': 0}, 'no engine'), ({'region': 0x21}, 'another region')):
            lg, rg, g, k = gtouch(img, 1, PSX + 30, PSY + 20, **kw)
            if lg != [(1, PSX + 30, PSY + 20, RAW)] or g != 0 or not k:
                bad.append((why, lg, g))
        lg, rg, g, k = gtouch(img, 1, PSX + 30, PSY + 20, region=REGB, gate=1)
        if lg != [] or rg != REGB or g != 1 or not k:
            bad.append(('held', lg, rg, g))
        lg, rg, g, k = gtouch(img, 0, PSX + 30, PSY + 20, region=REGB, gate=1)
        if lg != [(0, PSX + 30, PSY + 20, RAW)] or g != 1 or not k:
            bad.append(('release', lg, g))
        return bad
    _tb = touch_cases(IMG)
    check(not _tb, "gz_touch: a tap in the button (PERFORM, region free, the engine there) takes region 0x29, toggles VAR_GATE "
          "(0 <-> 1) and packs the flash record with it; outside it / a pad / the main screen / no engine / another region "
          f"-> the stock handler with r4..r7; held = swallowed; the release -> stock; r8..r15 kept {_tb[:3]}")

    # ---- the refresh: the real GUI tree built by the stock code (as Beat Jump verify_range), the stock refresh stubbed
    ROOT, POOL, POOLSZ = 0x0c800000, 0x0b1f8a48, 0x100000
    lc = bcpu()
    lc.call(0x08d290e6, [0, POOL, POOLSZ]); lc.call(0x08dfc96c, [ROOT])
    lc.call(0x08d29634, [ROOT], max_steps=50_000_000)
    tot = lc.read(ROOT + 0x34, 2); arr = lc.peek32(ROOT + 0x30)
    perf = next(o for o in (lc.peek32(arr + 4 * i) for i in range(tot))
                if o and lc.rb(o + 4) in (0x17, 0x18) and lc.read(o + 0x34, 2) == bm.PERF_COUNT)
    TREE = (bytes(lc.img), dict(lc.ram))

    def ui_cases(img_patch=None):
        bad = []
        im = bytearray(TREE[0])
        if img_patch:
            a, n, v = img_patch
            im[a - B:a - B + n] = v.to_bytes(n, 'little')
        c = CPU(im); c.ram = dict(TREE[1]); c.r[15] = 0x0fff0000
        prev = []
        c.stubs[SY['UI_PREV']] = lambda cc: prev.append(cc.r[4])
        c.poke32(bm.SCREEN_VAR, perf)
        b1 = c.peek32(perf + 0x30)
        img_of = lambda idx: c.peek32(c.peek32(b1 + 4 * idx) + 0x44)
        if [img_of(n) for n in NODES] != LIMGS:
            return [('built', [img_of(n) for n in NODES])]
        for geng, gv in ((1, 0), (1, 1), (1, 3), (0, 1), (1, 2), (0, 0), (1, 1)):
            c.poke32(GATE_ENG, geng); c.poke32(VAR_GATE, gv)
            prev.clear()
            for i, v in SENT.items():
                c.r[i] = v
            try:
                c.call(L['gz_ui'], (0x13f,), max_steps=5_000_000)
            except Exception as e:
                return [('ui', geng, gv, repr(e)[:60])]
            wantn = [ID0 + 2 * k + (gv & 1) if geng else LIMGS[k] for k in range(len(NODES))]
            got = [img_of(n) for n in NODES]
            if got != wantn or prev != [0x13f] or not kept(c):
                bad.append((geng, gv, got, wantn, prev))
        c.poke32(bm.SCREEN_VAR, 0); prev.clear()
        try:
            c.call(L['gz_ui'], (0x13f,), max_steps=5_000_000)
        except Exception as e:
            bad.append(('no screen', repr(e)[:60]))
        if prev != [0x13f]:
            bad.append(('no screen', prev))
        return bad
    _ub = ui_cases()
    check(not _ub, "gz_ui on the real PERFORM tree: the previous refresh first (r4 kept), then nodes 141 / 142 -> label + GATE "
          f"off / on by VAR_GATE & 1 while GATE_ENG != 0, the stock labels while 0; no screen -> only the refresh {_ub[:3]}")

# ================================================================================================ mutants
if MUTATE:
    print('mutants')
    lo, hi = SY['code'], SY['code_end']
    muts = []
    lits = set()
    for a in range(lo, hi, 2):
        op = u16(IMG, a)
        if op >> 12 == 0xd:
            lits.add(((a & ~3) + 4) + (op & 0xff) * 4)
    for a in range(lo, hi, 2):
        if any(x <= a < x + 4 for x in lits):
            continue
        op = u16(IMG, a)
        if op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
            muts.append((a, 2, op ^ 0x0200, 'branch %#x' % a))
        if op == 0xe201 and u16(IMG, a + 2) == 0x3026:     # the pad-state window 1..2: its bound
            muts += [(a, 2, 0xe200, 'pad bound 0 @%#x' % a), (a, 2, 0xe202, 'pad bound 2 @%#x' % a)]
    for x in sorted(lits):
        if u32(IMG, x) != FPM:
            muts.append((x, 4, u32(IMG, x) + 4, 'literal %#x' % x))
    alive = []
    for a, n, v, name in muts:
        m = bytearray(IMG)
        m[a - B:a - B + n] = v.to_bytes(n, 'little')
        m = bytes(m)
        if not (rec_cases(m) or play_cases(m, n=40, seed=3) or (STOCKENG and engine_cases(m, n=150, seed=21))):
            c = cpu(m); okk = True
            try:                                          # the row's three (not in the model cases above)
                for var in (0, 1):
                    c.poke32(VAR_GATE, var); c.call(L['gt_get'], ()); okk &= c.r[0] == var
                    c.call(L['gt_set'], (1 - var,)); okk &= c.peek32(VAR_GATE) == 1 - var
                for eng in (0, 1):
                    c.poke32(GATE_ENG, eng); c.call(L['gt_grey'], ()); okk &= c.r[0] == (eng == 0)
            except Exception:
                okk = False
            if okk:
                alive.append(name)
    check(not alive, f"{len(muts)} mutants ({sum(1 for m in muts if m[1] == 2)} branches / bounds, "
          f"{sum(1 for m in muts if m[1] == 4)} literals) all caught {alive}")
    if BTN:                                            # the button's code: its image / touch / refresh cases
        lo, hi = SY['code2'], SY['code2_end']
        lits2 = {((a & ~3) + 4) + (u16(IMG, a) & 0xff) * 4 for a in range(lo, hi, 2) if u16(IMG, a) >> 12 == 0xd}
        _code2 = [a for a in range(lo, hi, 2) if not any(x <= a < x + 4 for x in lits2)]
        # mov.w @(disp,pc): pc + 4 + disp * 2; gz_tag0 left out (an equivalent mutant: the slot's tag word is this
        # stage's own, so any first tag gives the same unpacks)
        wlits2 = {a + 4 + (u16(IMG, a) & 0xff) * 2 for a in _code2 if u16(IMG, a) >> 12 == 0x9} - {L['gz_tag0']}
        muts2 = []
        for a in range(lo, hi, 2):
            if any(x <= a < x + 4 for x in lits2) or any(x <= a < x + 2 for x in wlits2):
                continue
            if u16(IMG, a) >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
                muts2.append((a, 2, u16(IMG, a) ^ 0x0200, 'button branch %#x' % a))
        muts2 += [(x, 4, u32(IMG, x) + 4, 'button literal %#x' % x) for x in sorted(lits2) if u32(IMG, x) != FPM]
        muts2 += [(x, 2, u16(IMG, x) + 1, 'button word %#x' % x) for x in sorted(wlits2)]
        alive2 = []
        for a, n, v, name in muts2:
            m = bytearray(IMG)
            m[a - B:a - B + n] = v.to_bytes(n, 'little')
            m = bytes(m)
            if not (touch_cases(m) or img_cases(m, quick=True) or ui_cases((a, n, v))):
                alive2.append(name)
        check(not alive2, f"{len(muts2)} button mutants (branches, literals, the .word id / y) all caught {alive2}")

print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
