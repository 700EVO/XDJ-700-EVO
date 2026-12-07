"""verify_own8.py <input app> <app built by transplant.py (own8)> : every hot cue its own deck slot (own8.py)
  tables     every code literal of the input that points into a stock per-slot table now points at the same place in
             its 9-slot copy; no other code literal of the input changed by it; the copies do not overlap
  patches    every patched site holds the listed new code (and held the listed stock code in the input)
  deck       on the SH-4 interpreter (the patched stock functions, their callees stubbed): the press gate for slots 1..8,
             the registration queue (add / remove with 8 entries), the slot -> slot map, the REC-mode check of loop
             states 1..8, the current hot cue setter (1..8)
  routines   8 keys: hc4's tw_keybit -> o8_keyon, o8_kstep against a model of the stock key-step rules (1500 random
             states, the stock A / B / C cases, key-on, hold, tap); the jump subcommand (o8_sub + msg_copy);
             the loop cmd 1 builder FUN_08d2eb70 (o8_sub2: its prologue for current hot cue 0..9; its only two callers
             post right after it; end to end through its callers, the poster and msg_copy for current 0..8 against
             the MK2 deck's mapper FUN_09479a16 on the MK2 app and the copied core's subcommand -> slot map; with
             QUANTIZE; a sequence with hot cue presses and the deck's own subcommand 9, never rewritten; static: no
             branch / bsrf / braf / word enters an own8 stub in its middle; the cmd 1 producer tripwire - VAR_SUB
             needs every cmd 1 from the deck task, so no new code may refer to the producers' or the poster's callers
             but the listed ones), the "a
             slot of this track" scans, the 0..8 track check, the 1..8 clear, dl_fill (D..H cue list entries,
             registers kept; a present cue's full record from hc4's LINKEXT when it holds the
             model's hot number and ms - loops kept, the comment words 0 - else the model's), o8_mirror (18 records +
             18 array B entries)
  4-slot     no 4-slot engine mirror: the mirror_sync table = ctxmap.pairs() without the
             banks; no aligned word (so no literal) in the image points into the old records / array B; no load of the
             old context base is followed by one of their offsets; mirror_sync on the interpreter (table words, +0x20 /
             grid words, the 9-slot copies, nothing written into the 4-slot area - or all 0xA5 in a MK2CORE_MIRROR_FILL
             debug build, which prints a NOTE - r1..r14 kept, the instruction count)
  P8         the deck processor's track record cache moved to 0x09530000 with 19 cue entries per record
             (every size / field / count site, the pool words, the stubs, the bridge off); on the interpreter: find /
             get / reset over the new records, the record init (19 entries, the moved words), the delete check for hot
             1..8, o8_recfill / o8_tblcopy / o8_recinit (LINKEXT records as dl_fill's), hx_cue / hx_stage
             (the record path), o8_twait, o8_tslot
  CALL       o8_callstep (the deck task, o8_kstep's head) against the MK2's FUN_09485138: start
             (pad / loop 5 or 6, the real 8-wide queue add, the head start only at the head, CPEND / CT), queue busy, two
             in one step, every drop (queued, registering, cue list entry another track's / empty, CKEY, too old) and
             defer (load check, load, auto-advance 1..3, REC, full queue), the masked CREQ clear; the registration's
             end (NO press of ours - the key words / CO block untouched, a user key pending in them kept, the
             engine busy no longer matters, a request starts in the same step; waits while registering; dropped on a
             failed registration, another track id, INFO changed, SW_FRAMES), a load during it (the orphan pad emptied
             only outside the queue); through o8_kstep (no press at the end, a user key pending meanwhile is the press;
             a key-step press or REC keeps CPEND); o8_sub leaves CPEND alone; no o8_keyset; the static checks: no
             engine command of ours over the shim area, the k8 key words written only by o8_keyon / o8_kstep;
             the CALLs in flight (CFLY / RK: every end state, the REAL stock reply FUN_08d385b4
             after a browse load / after a queue clear / for a REC slot), the watchdog (error path through the real
             FUN_08d387a8, every busy condition, progress), cs_take (masked, the renewed-tap race), the CO_SW defer,
             the cue list slot check, the slip release, dl_fill's +8-last store order
Prints PASS/FAIL per case and 'RESULT: n/n'."""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU
import own8
from fw import B

SRC, APP = sys.argv[1], sys.argv[2]
S = json.load(open(APP + '.syms.json'))
L = S['labels']
O8 = S['own8']
assert O8, 'not an own8 build'
RAM = O8['ram']
HS = json.load(open(os.environ.get('MK2CORE_HC4_SYMS') or SRC + '.syms.json'))
a_in = open(SRC, 'rb').read()
a_out = open(APP, 'rb').read()
res = []


def check(name, cond, detail=''):
    res.append(bool(cond))
    print('%s  %s%s' % ('PASS' if cond else 'FAIL', name, ('  (' + str(detail)[:300] + ')') if detail and not cond else ''))


u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]

# ------------------------------------------------------------------ tables
lo7, hi7 = 0x08be8d6c, 0x08c2125c
# + hc4's ranges s20 zero-fills (syms 'retired', own8.HC4_DEAD): own8.apply skips them too
# (ej_decklist 0x080fb154 is not relocated); the section on hc4's dead paths below checks they are zero and unreferenced
RETIRED = [tuple(r) for r in (S.get('retired') or {}).get('hc4', [])]
lits = own8.code_literals(a_in, B, [(lo7, hi7), (0x08001000, 0x0806dc30)] + RETIRED)
bad, n = [], 0
for t, (v, pc) in lits.items():
    p = v & 0x1fffffff
    nw = own8.remap(RAM, p)
    if nw is not None:
        n += 1
        exp = (v & 0xe0000000) | nw if v >= 0x80000000 else nw
        if u32(a_out, t) != exp:
            bad.append((hex(t), hex(u32(a_out, t)), hex(exp)))
check('%d code literals into the stock tables -> the 9-slot copies' % n, n == len(O8['reloc']) and not bad, bad[:5])
spans = sorted((RAM[name], RAM[name] + nn) for lo, sz, name, nn in own8.RANGES)
check('9-slot tables do not overlap each other or the variables', all(spans[i][1] <= spans[i + 1][0]
      for i in range(len(spans) - 1)) and spans[-1][1] <= min(RAM[v] for v in own8.VARS))
for lo, sz, name, nn in own8.RANGES:
    left = [hex(t) for t, (v, pc) in lits.items() if lo <= u32(a_out, t) & 0x1fffffff < lo + sz]
    if left:
        check('no code literal left on the stock table %s' % name, False, left[:5])

# ------------------------------------------------------------------ patches
ok = all(u16(a_in, a) == o and u16(a_out, a) == nw for a, o, nw in own8.IMM)
check('%d immediates: stock -> new' % len(own8.IMM), ok)
ok = all([u16(a_in, a + 2 * i) for i in range(len(o))] == o and [u16(a_out, a + 2 * i) for i in range(len(nw))] == nw
         for a, o, nw in own8.BLOCKS)
check('%d in-place blocks (the cue list slot map, the REC-mode loop check, the slot map)' % len(own8.BLOCKS), ok)
ok = all([u16(a_out, a + 2 * i) for i in range(len(nw))] == nw and u32(a_out, lit) == L[lab]
         for a, o, nw, lit, lab in own8.CALLS)
check('%d call sites -> o8_any8 / o8_anypend8' % len(own8.CALLS), ok)
for e, o, lab in own8.ENTRY + own8.HOOKS:
    hw, lit = own8._entry_stub(e)
    check('%#x -> %s' % (e, lab), [u16(a_out, e + 2 * i) for i in range(len(hw))] == hw and u32(a_out, lit) == L[lab])
check('hc4 cue-source resume -> o8_dlfill, its REC -> FUN_08d39940 (P8: the letter\'s own slot)',
      u32(a_out, HS['L_resume']) == L['o8_dlfill'] and u32(a_out, HS['rp_fn']) == own8.F_REC)


# ------------------------------------------------------------------ deck functions on the interpreter
class Rig:
    def __init__(self):
        self.c = CPU(bytearray(a_out))
        self.calls = []

    def stub(self, a, name, ret=0, sp=0):
        def f(c, name=name, ret=ret, sp=sp):
            self.calls.append((name, c.r[4], c.r[5]))
            c.r[0] = ret(c) if callable(ret) else ret
            c.r[15] = (c.r[15] + sp) & 0xffffffff
        self.c.stubs[a] = f


PAD, LOOP, Q, TID, DL, VS = RAM['pad'], RAM['loop'], RAM['q'], RAM['tid'], RAM['dl'], RAM['vsub']
REC_MODE, CUR = 0x0b6c42ec, 0x0b6c41dc

# press gate FUN_08d38f8e
R = Rig()
c = R.c
c.poke32(REC_MODE, 0)
got = []
for s in range(10):
    for k in range(9):
        c.poke32(PAD + 4 * k, 1 if k == s else 0)
        c.poke32(LOOP + 4 * k, 0)
    got.append(c.call(0x08d38f8e, (s,), max_steps=200))
check('press gate: a cue in slot 1..8 passes (1), slot 0 / 9 not', got == [0] + [1] * 8 + [0], got)
c.poke32(PAD + 4 * 7, 1); c.poke32(LOOP + 4 * 7, 3)
check('press gate: slot 7 with an active loop (state 3) -> the loop path (2)', c.call(0x08d38f8e, (7,), max_steps=200) == 2)

# registration queue: add FUN_08d3880a, remove FUN_08d38848 (o8_qrem)
R = Rig()
c = R.c
q = lambda: [c.peek32(Q + 4 * i) for i in range(8)]
for s in (3, 8, 5, 1, 6, 7, 2, 4):
    c.call(0x08d3880a, (s,), max_steps=400)
check('queue add: 8 slots in order', q() == [3, 8, 5, 1, 6, 7, 2, 4], q())
c.call(0x08d3880a, (9,), max_steps=400)
check('queue add: slot 9 ignored', q() == [3, 8, 5, 1, 6, 7, 2, 4])
c.call(0x08d38848, (5,), max_steps=400)
check('queue remove 5: the rest moves up, last entry empty', q() == [3, 8, 1, 6, 7, 2, 4, 0], q())
c.call(0x08d38848, (4,), max_steps=400)
c.call(0x08d38848, (3,), max_steps=400)
check('queue remove the last and the first', q() == [8, 1, 6, 7, 2, 0, 0, 0], q())
c.call(0x08d38848, (5,), max_steps=400)
c.call(0x08d38848, (0,), max_steps=400)
check('queue remove: absent / slot 0 change nothing', q() == [8, 1, 6, 7, 2, 0, 0, 0])
c.call(0x08d38744, (), max_steps=400)
check('queue clear FUN_08d38744: all 8 entries', q() == [0] * 8)

# FUN_08d37930 slot map, FUN_08d4b0bc current hot cue
R = Rig()
c = R.c
got = [c.call(0x08d37930, (s,), max_steps=50) for s in range(10)]
check('FUN_08d37930: 1..8 -> itself, else 0', got == [0, 1, 2, 3, 4, 5, 6, 7, 8, 0], got)
cur = []
for s in (8, 9, 4, 0):
    c.call(0x08d4b0bc, (s,), max_steps=50)
    cur.append(c.peek32(CUR))
check('current hot cue setter: 8 and 4 taken, 9 ignored', cur == [8, 8, 4, 0], cur)

# FUN_08d38bae (in REC mode 2, loop states 1..8 all 0 / 1 / 2 -> REC mode 0)
for st8, exp in ((0, 0), (2, 0), (3, 2), (6, 2)):
    R = Rig(); c = R.c
    c.poke32(REC_MODE, 2)
    for k in range(9):
        c.poke32(LOOP + 4 * k, 1)
    c.poke32(LOOP + 4 * 8, st8)
    c.call(0x08d38bae, (), max_steps=200)
    check('REC-mode check: loop state of slot 8 = %d -> REC mode %d' % (st8, exp), c.peek32(REC_MODE) == exp)

# ------------------------------------------------------------------ routines
# 8 keys: tw_keybit -> o8_keyon (r1 stub: r0 is its argument), the key step -> o8_kstep (ENTRY above)
kb = HS['tw_keybit']
lit = ((kb + 4) & ~3) + 4 if (kb & 2) == 0 else (kb & ~3) + 8
check('hc4 tw_keybit %#x -> o8_keyon (mov.l @(lit),r1 ; jmp @r1)' % kb,
      u16(a_out, kb) >> 8 == 0xd1 and u16(a_out, kb + 2) == 0x412b and u32(a_out, lit) == L['o8_keyon'])
KEYS, KPREV, KREG, KFRESH = RAM['k8keys'], RAM['k8prev'], RAM['k8reg'], RAM['k8fresh']
KCUR, KOLD, REGW = own8.F_KCUR, own8.F_KOLD, own8.REGION

def stockbits(c, base, bits):
    c.wb(base + 0x22, (0x40 if bits & 2 else 0) | (0x80 if bits & 4 else 0))
    c.wb(base + 0x23, 1 if bits & 8 else 0)

def model(cur, prev, rec, hc, iscue):
    if rec == 1:
        new = cur & ~prev
        return [('rec', s)] if False else next(([('rec', s)] for s in range(1, 9) if new >> s & 1), [])
    if cur == prev:
        return []
    ch, out = cur ^ prev, []
    for s in range(1, 9):
        b = 1 << s
        if not cur & b:
            if prev & b and hc == s:
                block = False
                for j in range(s + 1, 9):
                    if (cur | prev) >> j & 1:
                        out.append(('cue', j))
                        if iscue(j) == 1:
                            block = True
                            break
                if not block:
                    return out + [('rel', hc)]
        else:
            if cur & (b - 1) & ~1:
                continue
            if ch & ((b << 1) - 1) & ~1:
                return out + [('press', s)]
    return out

def step(cur_t, prev_t, cur_s, prev_s, rec, hc, iscue, fresh=0, region=None, reg=0x30):
    R = Rig(); c = R.c
    R.stub(own8.F_PRESS, 'press'); R.stub(own8.F_RELEASE, 'rel'); R.stub(own8.F_REC, 'rec')
    R.stub(own8.F_ISCUE, 'cue', ret=lambda cc: iscue(cc.r[4]))
    c.poke32(KEYS, cur_t); c.poke32(KPREV, prev_t); c.poke32(KFRESH, fresh); c.poke32(KREG, reg)
    c.poke32(REGW, reg if region is None else region)
    stockbits(c, KCUR, cur_s); stockbits(c, KOLD, prev_s)
    c.poke32(REC_MODE, rec); c.poke32(CUR, hc)
    c.call(L['o8_kstep'], (), max_steps=4000)
    return [(n, a) for n, a, b in R.calls], c

import random
rnd = random.Random(8)
bad = []
n_case = 0
for _ in range(1500):
    cur_t = rnd.choice([0, 0] + [1 << s for s in range(1, 9)])
    prev_t = rnd.choice([0, 0, cur_t] + [1 << s for s in range(1, 9)])
    cur_s, prev_s = rnd.choice([0, 0, 0, 2, 4, 8, 6, 14]), rnd.choice([0, 0, 0, 2, 4, 8, 6, 14])
    rec, hc = rnd.choice([0, 0, 0, 1, 2]), rnd.randrange(0, 9)
    cues = rnd.randrange(512)
    iscue = lambda j, cues=cues: cues >> j & 1
    got, c = step(cur_t, prev_t, cur_s, prev_s, rec, hc, iscue)
    want = model(cur_t | cur_s, prev_t | prev_s, rec, hc, iscue)
    n_case += 1
    if got != want or c.peek32(KPREV) != cur_t:
        bad.append((cur_t, prev_t, cur_s, prev_s, rec, hc, cues, got, want))
check('o8_kstep against the model of the stock rules for keys 1..8 (%d random states: touch keys + the stock '
      'A / B / C bits, REC mode, current hot cue, which slots are cues)' % n_case, not bad, bad[:3])
# the stock 3-key step's own cases, as keys 1..3 only (its decompiled rules)
cases = [((2, 0), 0, [('press', 1)]), ((4, 0), 0, [('press', 2)]), ((8, 0), 0, [('press', 3)]),
         ((6, 2), 1, []), ((4, 6), 1, [('cue', 2), ('rel', 1)]), ((0, 4), 2, [('rel', 2)]),
         ((8, 12), 2, [('cue', 3), ('rel', 2)]), ((0, 8), 3, [('rel', 3)]), ((0, 8), 2, [])]
for (cs, ps), hc, want in cases:
    got, c = step(0, 0, cs, ps, 0, hc, lambda j: 0)
    check('stock A / B / C bits %s -> %s, current %d: %s' % (bin(ps), bin(cs), hc, want), got == want, got)
got, c = step(0, 0, 4, 6, 0, 1, lambda j: int(j == 2))
check('stock A released while B (a cue) is held, current 1: B takes over (press 2)', got == [('cue', 2), ('press', 2)], got)
# o8_keyon + the touch: held while the pad's region is touched, at least one step
for cue in (0, 3, 4, 7):
    R = Rig(); c = R.c
    for v in (KEYS, KPREV, KREG, KFRESH):
        c.poke32(v, 0)
    c.call(L['o8_keyon'], (), max_steps=100) if False else None
    c.r[0] = cue
    c.call(L['o8_keyon'], (), max_steps=100)
    check('o8_keyon(cue %d): key %d, region %#x, fresh' % (cue, cue + 1, 0x30 + (cue & 3)),
          c.peek32(KEYS) == 1 << (cue + 1) and c.peek32(KREG) == 0x30 + (cue & 3) and c.peek32(KFRESH) == 1,
          (hex(c.peek32(KEYS)), hex(c.peek32(KREG)), c.peek32(KFRESH)))
R = Rig(); c = R.c
c.poke32(KEYS, 0x1234); c.r[0] = 0xff
c.call(L['o8_keyon'], (), max_steps=100)
check('o8_keyon(0xff, no cue): nothing', c.peek32(KEYS) == 0x1234)
# hold: press, kept while touched, release when the touch leaves the pad
seq = []
for fresh, region, keys, prev, hc in ((1, 0x31, 1 << 6, 0, 0), (0, 0x31, 1 << 6, 1 << 6, 6), (0, 0x1e, 1 << 6, 1 << 6, 6)):
    got, c = step(keys, prev, 0, 0, 0, hc, lambda j: 0, fresh=fresh, region=region, reg=0x31)
    seq.append((got, c.peek32(KEYS), c.peek32(KFRESH)))
check('touch F held: press(6) on the first step, nothing while held, release when the touch ends',
      seq == [([('press', 6)], 1 << 6, 0), ([], 1 << 6, 0), ([('rel', 6)], 0, 0)], seq)
# tap: the touch already ended when o8_keyon ran (the engine was busy): one step pressed, then released
seq = []
for fresh, keys, prev, hc in ((1, 1 << 2, 0, 0), (0, 1 << 2, 1 << 2, 2)):
    got, c = step(keys, prev, 0, 0, 0, hc, lambda j: 0, fresh=fresh, region=0x1e, reg=0x31)
    seq.append((got, c.peek32(KEYS)))
check('tap B ended before o8_keyon: press(2) for one step, then release', seq == [([('press', 2)], 1 << 2), ([('rel', 2)], 0)], seq)
# o8_sub: the cmd 1 builder's prologue
for slot, vs in ((5, 11), (8, 14), (3, 0), (0, 0), (9, 0)):
    R = Rig(); c = R.c
    seen = {}
    def resume(cc, seen=seen):
        seen['sp'] = cc.r[15]
        seen['push'] = [cc.peek32(cc.r[15] + 4 * i) for i in range(6)]
        cc.r[15] = (cc.r[15] + 24) & 0xffffffff
    c.stubs[0x08d2fb78] = resume
    for i in range(9, 15):
        c.r[i] = 0x900 + i
    c.r[15] = 0x0fff0000
    c.call(L['o8_sub'], (slot, 1, 0, 0), max_steps=200)
    check('cmd 1 builder, slot %d: VAR_SUB %d, r9..r14 pushed as the stock prologue does' % (slot, vs),
          c.peek32(VS) == vs and seen.get('sp') == 0x0fff0000 - 24 and
          seen.get('push') == [0x90e, 0x90d, 0x90c, 0x90b, 0x90a, 0x909] and c.r[4] == slot, seen)
# o8_sub2: the loop cmd 1 builder FUN_08d2eb70's prologue (BEAT LOOP pads, LOOP 1/2X / 2X, loop out; its
# subcommand = the CURRENT hot cue + 4): current 4..8 -> VAR_SUB = current + 6, else VAR_SUB untouched; r4..r8 kept
# for the builder, r9..r14 pushed as its stock prologue does, resumed at 0x08d2eb7c
F_LB, F_ED9E, F_ECFC, F_FB6C, F_FAB0, F_POST = 0x08d2eb70, 0x08d2ed9e, 0x08d2ecfc, 0x08d2fb6c, 0x08d2fab0, 0x08d2eaba
bad = []
for cur in range(10):
    R = Rig(); c = R.c
    seen = {}
    def resume2(cc, seen=seen):
        seen['sp'] = cc.r[15]
        seen['push'] = [cc.peek32(cc.r[15] + 4 * i) for i in range(6)]
        seen['keep'] = cc.r[4:9]
        cc.r[15] = (cc.r[15] + 24) & 0xffffffff
    c.stubs[0x08d2eb7c] = resume2
    for i in range(8, 15):
        c.r[i] = 0x900 + i
    c.r[15] = 0x0fff0000
    c.poke32(CUR, cur); c.poke32(VS, 0x55)
    try:
        c.call(L['o8_sub2'], (0x0c800000, 0x111, 0x222, 0x333), max_steps=200)
    except Exception as e:                        # (a broken routine: a FAIL line, not a stopped verifier)
        bad.append((cur, 'stopped', str(e)[:80]))
        continue
    vs = cur + 6 if 4 <= cur <= 8 else 0x55
    if not (c.peek32(VS) == vs and seen.get('sp') == 0x0fff0000 - 24 and
            seen.get('push') == [0x90e, 0x90d, 0x90c, 0x90b, 0x90a, 0x909] and
            seen.get('keep') == [0x0c800000, 0x111, 0x222, 0x333, 0x908]):
        bad.append((cur, c.peek32(VS), seen))
check('loop cmd 1 builder prologue (o8_sub2), current hot cue 0..9: VAR_SUB = current + 6 for 4..8 (10..14), else '
      'untouched; r4..r8 kept, r9..r14 pushed as the stock prologue does', not bad, bad[:3])
# its callers: the only references to FUN_08d2eb70 are the bsr of FUN_08d2ecfc (0x08d2ed34) and of FUN_08d2ed9e
# (0x08d2edce), and each goes on to the deck poster 0x08d2eaba (0x08d2ed80 / 0x08d2ee2e) with no branch around it and
# no other call between it but FUN_08d2ecfc's slot-record getter FUN_08d2e386 (a leaf): VAR_SUB set by o8_sub2 is
# consumed by that very cmd 1 in msg_copy
refs = []
for off in range(F_LB - 4100 - B, F_LB + 4100 - B, 2):          # (bsr / bra reach +-4 KB)
    op = a_out[off] | a_out[off + 1] << 8
    if op >> 12 in (0xa, 0xb):
        d12 = op & 0xfff
        if B + off + 4 + 2 * (d12 - 0x1000 if d12 & 0x800 else d12) == F_LB:
            refs.append(B + off)
for off in range(0, len(a_out) - 3, 4):
    if struct.unpack_from('<I', a_out, off)[0] & 0x1fffffff == F_LB:
        refs.append(('word', B + off))

def calls_between(lo, hi):
    """the branches / calls in [lo, hi): (address, halfword) of every bsr / bra / bt / bf / jsr / jmp / rts / braf"""
    out = []
    for a in range(lo, hi, 2):
        op = u16(a_out, a)
        if op >> 12 in (0xa, 0xb) or op >> 8 in (0x89, 0x8b, 0x8d, 0x8f) or op & 0xf0ff in (0x400b, 0x402b, 0x0023,
                                                                                               0x0003) or op == 0x000b:
            out.append((hex(a), hex(op)))
    return out
c1, c2 = calls_between(0x08d2ed36, 0x08d2ed80), calls_between(0x08d2edd0, 0x08d2ee2e)
ok1 = c1 == [('0x8d2ed3e', '0x4d0b'), ('0x8d2ed4a', '0x8f0a'), ('0x8d2ed5e', '0xa005'), ('0x8d2ed70', '0x8b03')] and \
    u32(a_out, 0x08d2ef68) == 0x08d2e386 and u16(a_out, 0x08d2ed32) == 0xdd8d
ok2 = c2 == [('0x8d2edda', '0x8f06'), ('0x8d2edfa', '0x8903'), ('0x8d2edfe', '0x8906'), ('0x8d2ee00', '0xa00a'),
             ('0x8d2ee0a', '0xa005')]
# every forward branch in the two spans lands inside its span (none skips the poster) - checked on their targets
tg = []
for lo, hi in ((0x08d2ed36, 0x08d2ed80), (0x08d2edd0, 0x08d2ee2e)):
    for a, op in calls_between(lo, hi):
        a, op = int(a, 16), int(op, 16)
        if op >> 12 == 0xa:
            d12 = op & 0xfff
            tg.append(lo <= a + 4 + 2 * (d12 - 0x1000 if d12 & 0x800 else d12) <= hi)
        elif op >> 12 == 0x8:
            d8 = op & 0xff
            tg.append(lo <= a + 4 + 2 * (d8 - 0x100 if d8 & 0x80 else d8) <= hi)
check('FUN_08d2eb70 is called only by FUN_08d2ecfc / FUN_08d2ed9e, each posts its cmd 1 right after (only the leaf '
      'getter FUN_08d2e386 between, every branch inside the span)',
      refs == [0x08d2ed34, 0x08d2edce] and u16(a_out, 0x08d2ed80) >> 12 == 0xb and u16(a_out, 0x08d2ee2e) >> 12 == 0xb
      and ok1 and ok2 and all(tg), (refs, c1, c2, tg))

# nothing enters a stub in its middle: no bra / bsr / bt / bf (/s) within reach, no bsrf /
# braf whose pc-relative literal gives such a target and no aligned word (a jmp / jsr literal, a table) points between a
# stub's first halfword and its end - the prologue hooks (o8_sub, o8_sub2: their builders' bodies run on after them,
# resumed at the stub's end) and the replaced functions' stubs (sources inside their own dead bodies left out)
import array as _array
from fw import FW
F7 = FW('700')
W_OUT = _array.array('I', a_out[:len(a_out) & ~3])
assert W_OUT.itemsize == 4 and sys.byteorder == 'little'
stubs = []
for e, old, lab in own8.ENTRY + own8.HOOKS:
    hw, lit = own8._entry_stub(e)
    body = (e, e + F7.fn[e]['n']) if (e, old, lab) in own8.ENTRY else (e, e)
    stubs.append((e, lit + 4, lab, body))
# the stock literal pools (the halfwords of every word / halfword a stock instruction loads pc-relative): data, not
# branches - a relocated literal's low half can read as a bra (GRID_POOL=0: 0x08d3c888 = 0x08c1a690 -> "bra 0x08d3d5ac")
POOLS = {pa + i for r in F7.fn.values() for pc, pa, sz, v in r['l'] for i in range(0, sz, 2)}


def br_target(a, op):
    """the target of a bra / bsr / bt / bf / bt/s / bf/s at a, else None"""
    if op >> 12 in (0xa, 0xb):
        d = op & 0xfff
        return a + 4 + 2 * (d - 0x1000 if d & 0x800 else d)
    if op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
        d = op & 0xff
        return a + 4 + 2 * (d - 0x100 if d & 0x80 else d)


into = []
for e, end, lab, (blo, bhi) in stubs:
    for a in range(max(B, e - 4100), e + 4100, 2):
        t = br_target(a, u16(a_out, a))
        if t is not None and e < t < end and not blo <= a < bhi and a not in POOLS:
            into.append(('branch', hex(a), hex(t), lab))
inside = {a: lab for e, end, lab, body in stubs for a in range(e + 1, end)}
into += [('word', hex(B + 4 * i), hex(v), inside[v & 0x1fffffff]) for i, v in enumerate(W_OUT)
         if v & 0x1fffffff in inside]
import re as _re
for m in _re.finditer(rb'[\x03\x23][\x00-\x0f]', a_out):          # bsrf / braf rn: its rn from a nearby mov.w / mov.l
    if m.start() & 1:
        continue
    a, rn = B + m.start(), a_out[m.start() + 1] & 15
    for p in range(a - 2, max(B, a - 40), -2):
        o2 = u16(a_out, p)
        if o2 >> 12 in (0x9, 0xd) and (o2 >> 8) & 15 == rn:
            lit = p + 4 + 2 * (o2 & 0xff) if o2 >> 12 == 0x9 else (p & ~3) + 4 + 4 * (o2 & 0xff)
            if B <= lit < B + len(a_out) - 4:
                v = struct.unpack_from('<h' if o2 >> 12 == 0x9 else '<i', a_out, lit - B)[0]
                t = (a + 4 + v) & 0xffffffff
                if t in inside:
                    into.append(('bsrf/braf', hex(a), hex(t), inside[t]))
            break
check('no branch, bsrf / braf or aligned word enters the %d own8 stubs in their middle (prologue hooks %s)'
      % (len(stubs), ', '.join('%s %#x..%#x' % (lab, e, end) for e, end, lab, b in stubs if b[0] == b[1])),
      not into, into[:6])

# VAR_SUB (o8_sub / o8_sub2 -> msg_copy) is one global word: it is right only while every
# cmd 1 comes from the deck command task (FUN_08d4bbd4), whose builders post their own command before anything else
# can.  A tripwire for a new stage that would post from another task (a GUI-task beat jump, say): the deck's cmd 1
# builders are exactly the five stock poster users that store cmd 1 (FUN_08d2eb70 for its callers FUN_08d2ecfc /
# FUN_08d2ed9e), and no code outside the stock 700 (a word or a bsr / bra that differs from the stock app at its place)
# refers to a function that reaches them or the poster 0x08d2eaba (the stock call graph upwards), except these known
# ones: o8_kstep's three calls (the deck key step FUN_08d44186 it replaces made them, in the deck task); hc4's REC
# (FUN_08d39940: commands 0x12 / 0x13 only) and its set-cue post ej_post (0x16 / 0x17; on route B eng_jump goes to
# pe_jump, it is never reached); the Tweaks needle stage's nc_tick (T_needle -> FUN_08d3e814, in place of the stock
# literal of FUN_08d47ad8: the same task); pre8's co_ldhook tail-jumps to FUN_08d3a0ec (the
# load start: it posts the engine load) from the deck command task's 0x40f handler, the stock call it stands in for
# (own8.apply: the pool word 0x08d31e7c); o8_callstep's slip release FUN_08d2fab0 (the deck task:
# o8_kstep's head, as the deck's own FUN_08d3974a makes it).  A new reference fails here: check its task, then list it.
POSTER = 0x08d2eaba
C1 = [0x08d2eb70, 0x08d2ec00, 0x08d2fab0, 0x08d2fb6c, 0x08d2fc68]          # (sorted)


def stores_cmd1(e):
    """a mov #1,rm (within 40 bytes before) stored by mov.l rm,@(8,rn) somewhere in the stock function e"""
    for a in range(e, e + F7.fn[e]['n'], 2):
        op = F7.u16(a)
        if op >> 12 == 0x1 and op & 0xf == 2:
            rm = (op >> 4) & 15
            for b in range(a - 2, max(e, a - 40) - 2, -2):
                o2 = F7.u16(b)
                if o2 >> 12 == 0xe and (o2 >> 8) & 15 == rm:
                    if o2 & 0xff == 1:
                        return True
                    break
    return False


pusers = sorted(F7.callers.get(POSTER, ()))
got1 = sorted(e for e in pusers + [0x08d2eb70] if stores_cmd1(e))
ok_c1 = got1 == C1 and sorted(F7.callers.get(0x08d2eb70, ())) == [0x08d2ecfc, 0x08d2ed9e]
clos = set(C1 + [0x08d2ecfc, 0x08d2ed9e, POSTER])
todo = list(clos)
while todo:
    for cc in F7.callers.get(todo.pop(), ()):
        if cc not in clos:
            clos.add(cc)
            todo.append(cc)
d7 = F7.d
w7 = _array.array('I', d7[:len(d7) & ~3])
found = [(B + 4 * i, v & 0x1fffffff) for i, v in enumerate(W_OUT) if v & 0x1fffffff in clos
         and (i >= len(w7) or w7[i] != v)]
lo_c, hi_c = min(clos) - 4100, max(clos) + 4100
for a in range(lo_c, hi_c, 2):
    op = u16(a_out, a)
    if op >> 12 in (0xa, 0xb) and br_target(a, op) in clos and op != F7.u16(a) and a not in POOLS:
        found.append((a, br_target(a, op)))
known = {(L.get('L_kxfrec'), own8.F_REC), (L.get('L_kxfrel'), own8.F_RELEASE), (L.get('L_kxfpress'), own8.F_PRESS),
         # hc4's ej_post (eng_jump's 0x16 / 0x17 post) is zero-filled with eng_jump's body: no
         # longer a known referrer, so a poster word back there fails here
         (HS.get('rp_fn'), own8.F_REC), (L.get('L_lhfn'), 0x08d3a0ec),
         # MK2CORE_SHADOWFIX: co_ldhook's literal -> sync_08d3a0ec, whose own literal holds
         # FUN_08d3a0ec: the same call (the deck command task's 0x40f handler), a mirror_sync first
         (L.get('L_sb2_08d3a0ec'), 0x08d3a0ec),
         (L.get('L_cssub9'), own8.F_SUB9)}       # o8_callstep's slip release (deck task, o8_kstep)
# the gated hot cues, all in the deck task: o8_gstep's back-cue (o8_kstep: the deck's stop
# FUN_08d37894, the cmd 3 builder FUN_08d2f500 - cmd 3, the CUE release's own pair, not cmd 1) and the PLAY wrappers'
# tail jumps to the four stock PLAY handlers (the deck state dispatchers called them through the same pool words)
if O8.get('gate'):
    known |= {(L.get('L_gstop'), own8.F_BACKSTOP), (L.get('L_gcmd3'), own8.F_CMD3),
              (L.get('L_gothr'), own8.F_OTHERTRK), (L.get('L_glock'), own8.F_CUELOCK)}
    # the PLAY wrappers are the Tweaks stage GATE CUE's (s15i): each wrapper's own literal
    # of its stock handler (within 64 B of the wrapper the pool word points at; verify_gate.py checks them exactly)
    for _pa, _ph, _pl in own8.GATE_PLAY_POOLS:
        _gw = u32(a_out, _pa)
        known |= {(_x, _ph) for _x in range(_gw & ~3, _gw + 0x60, 4) if u32(a_out, _x) == _ph}
by_target = {0x08d3e814: 1}                              # the needle stage's T_needle (no symbols here)
extra = []
for a, t in found:
    if (a, t) in known:
        continue
    if by_target.get(t, 0) > 0:
        by_target[t] -= 1
        continue
    extra.append((hex(a), hex(t)))
check('cmd 1 producers: the deck\'s cmd 1 builders are the %d stock poster users storing cmd 1 (%s), and no new code '
      'refers to the %d functions that reach them or the poster but the known deck-task / non-cmd-1 ones (%s)'
      % (len(C1), ', '.join('%#x' % x for x in got1), len(clos), ', '.join('%#x->%#x' % r for r in sorted(found))),
      ok_c1 and not extra, (got1, extra))

# end to end on the interpreter: the callers -> the hooked builder -> the deck poster 0x08d2eaba -> msg_copy (the
# poster's memcpy literal) -> the mailbox send.  Stubbed: memset / memcpy / get_mpf / snd_mbx / set_flg, the library
# call 0x08dff2f8, the QUANTIZE getter 0x08cf4340, the slot-record getter FUN_08d2e386, the CmnErr handler (fails).
# Expected subcommand: the XDJ-1000MK2 deck's own mapper FUN_09479a16 run on the MK2 app (0 -> 2, 1..3 -> 5..7, 4..8 ->
# 10..14); the copied core's own subcommand -> slot map (MK2 FUN_0932e39a) must give back the current hot cue (flag 1).
from fw import APP as FW_APP
mk2c = CPU(bytearray(open(FW_APP['mk2'], 'rb').read()))
mk2_sub = lambda h: mk2c.call(0x09479a16, (h,), max_steps=60)


def core_addr(a):
    for k, v in S['spans'].items():
        lo, hi = (int(x, 16) for x in k.split('-'))
        if lo <= a < hi:
            return v + (a - lo)


CORE_SUBMAP = core_addr(0x0932e39a)


def core_slot(sub):
    cc = CPU(bytearray(a_out))
    cc.poke32(0x0c900000, 0x77)
    slot = cc.call(CORE_SUBMAP, (sub, 0x0c900000), max_steps=60)
    return slot, cc.peek32(0x0c900000)


class Deck:
    def __init__(self, img, post_stub=False, q=0, rec=0):
        self.c = c = CPU(bytearray(img))
        self.posts, self.srcs, self.pool, self.q, self.rec = [], [], 0x0d000000, q, rec
        w28 = lambda cc, a: [cc.peek32(a + 4 * i) for i in range(28)]

        def memset(cc):
            for i in range(cc.r[6]):
                cc.wb(cc.r[4] + i, cc.r[5])
            cc.r[0] = cc.r[4]

        def memcpy(cc):
            self.srcs.append(w28(cc, cc.r[5]))
            for i in range(cc.r[6]):
                cc.wb(cc.r[4] + i, cc.rb(cc.r[5] + i))
            cc.r[0] = cc.r[4]

        def get_mpf(cc):
            cc.poke32(cc.r[5], self.pool); self.pool += 0x100; cc.r[0] = 0

        def snd(cc):
            self.posts.append(w28(cc, cc.r[5])); cc.r[0] = 0

        def fatal(cc):
            raise AssertionError('CmnErr %#x' % cc.r[5])
        c.stubs[0x08e1d954] = memset
        c.stubs[0x08e1d2e0] = memcpy
        c.stubs[0x08e02ff8] = get_mpf
        c.stubs[0x08e0136c] = snd
        c.stubs[0x08e009ac] = lambda cc: cc.r.__setitem__(0, 0)
        c.stubs[0x08dff2f8] = lambda cc: cc.r.__setitem__(0, 0)
        c.stubs[0x08cf4340] = lambda cc: cc.r.__setitem__(0, self.q)
        c.stubs[0x08d2e386] = lambda cc: cc.r.__setitem__(0, self.rec)
        c.stubs[0x08cfc7cc] = fatal
        if post_stub:            # the input app: only its 700-form command at the poster's entry is compared
            c.stubs[F_POST] = lambda cc: self.posts.append(w28(cc, cc.r[4]))
        c.poke32(0x0b6c4264, 0)

    def run(self, fn, args, stack=(0, 0, 0), cur=None):
        c = self.c
        if cur is not None:
            c.poke32(CUR, cur)
        c.r[15] = 0x0fff0000
        for i, v in enumerate(stack):
            c.poke32(0x0fff0000 + 4 * i, v)
        n = len(self.posts)
        c.call(fn, args, max_steps=30000)
        assert len(self.posts) == n + 1, 'no single post'
        return self.posts[-1]


cases = [('FUN_08d2ed9e(1) set beat loop (BEAT LOOP pad)', F_ED9E, (1, 0, 0, 0), (4, 1, 0x0b6c4274), 0),
         ('FUN_08d2ed9e(0) loop', F_ED9E, (0, 0, 0, 0), (8, 1, 0), 0),
         ('FUN_08d2ed9e(2) loop (+0x44 0x82)', F_ED9E, (2, 1, 0, 0), (1, 2, 0), 0),
         ('FUN_08d2ecfc(1) loop out / LOOP 1/2X 2X', F_ECFC, (1, 0, 0, 3), (0x0b6c4274, 0, 0), 1),
         ('FUN_08d2ecfc(0), slot record empty', F_ECFC, (0, 1, 0, 3), (0, 0, 0), 0)]
for name, fn, args, stack, rec in cases:
    D, Din = Deck(a_out, rec=rec), Deck(a_in, post_stub=True, rec=rec)
    bad, subs = [], []
    for cur in range(9):
        D.c.poke32(VS, 0)
        try:
            post = D.run(fn, args, stack, cur=cur)
            src = D.srcs[-1]
            stock = Din.run(fn, args, stack, cur=cur)
        except Exception as e:
            bad.append((cur, 'stopped', str(e)[:80]))
            break
        want = mk2_sub(cur)
        subs.append(post[9])
        slot, flag = core_slot(post[9])
        # +0x2c: the 700's FUN_08d2ea5c field (bits 8..11) is dropped by msg_copy - the MK2's
        # loop builder FUN_09479bac sends a plain 5 (verify_pre8 'MK2 twin' compares the whole command)
        if not (post[9] == want and (slot, flag) == (cur, 1) and src == stock and src[9] == (cur + 4 if cur else 2)
                and post[:9] + post[10:11] + post[12:] == src[:9] + src[10:11] + src[12:]
                and src[11] & 0xff == 5 and src[11] & 0xf00 and post[11] == 5
                and D.c.peek32(VS) == 0 and post[2] == 1
                and D.c.rb(0x0b310434) == Din.c.rb(0x0b310434) == src[9]):
            bad.append((cur, post[9], want, (slot, flag), src[9], stock[9], D.c.peek32(VS), hex(src[11]), hex(post[11])))
    check('%s through the hooked builder, the poster and msg_copy, current hot cue 0..8: subcommands %s = the MK2 '
          'deck\'s (its mapper FUN_09479a16), the core maps them back to slots 0..8; the 700-form command = the input '
          'app\'s, the rest of it unchanged but +0x2c (the 700\'s field dropped: 5 as the MK2\'s), VAR_SUB consumed'
          % (name, subs), not bad, bad[:3])
# QUANTIZE on (getter 1; the builder's own r5 = 1: "this action quantized"): its translation and the subcommand rewrite
# together; the 700-form command = the input app's (the builder's r5 reaches it: +0x40 bit 1)
D, Din = Deck(a_out, q=1), Deck(a_in, post_stub=True, q=1)
try:
    post = D.run(F_ED9E, (1, 1, 0, 0), (4, 1, 0), cur=6)
    src, stock = D.srcs[-1], Din.run(F_ED9E, (1, 1, 0, 0), (4, 1, 0), cur=6)
    ok = (post[9] == 12 and src == stock and src[16] & 3 == 3 and post[16] == src[16] & ~3 and post[24] == 0x00010001)
    det = (post[9], hex(src[16]), hex(post[16]), hex(post[24]))
except Exception as e:
    ok, det = False, str(e)[:80]
check('set beat loop, QUANTIZE on, current G: subcommand 12, +0x40 bits 0 / 1 -> the divisor halfwords +0x60 / +0x62 '
      '(1 / 1), the 700-form command = the input app\'s', ok, det)
# a hot cue press (FUN_08d2fb6c, o8_sub) and the deck's own subcommand 9 (FUN_08d2fab0, a position command: beat jump,
# SLIP return) between the loop commands: each gets its own subcommand, a loop command never leaves VAR_SUB to them
D = Deck(a_out)
seq = [('BEAT LOOP, E current', F_ED9E, (1, 0, 0, 0), (4, 1, 0), 5, 11),
       ('sub 9 (FUN_08d2fab0)', F_FAB0, (0x1234, 0, 0, 0), (0, 0, 0), None, 9),
       ('press G', F_FB6C, (7, 0, 0, 0), (0, 0, 0), None, 13),
       ('BEAT LOOP, G current', F_ED9E, (1, 0, 0, 0), (4, 1, 0), None, 13),
       ('sub 9 with the loop flag', F_FAB0, (0x40, 1, 0, 0), (0, 0, 0), None, 9),
       ('press B', F_FB6C, (2, 0, 0, 0), (0, 0, 0), None, 6),
       ('BEAT LOOP, B current', F_ED9E, (1, 0, 0, 0), (4, 1, 0), None, 6),
       ('press D', F_FB6C, (4, 0, 0, 0), (0, 0, 0), None, 10),
       ('loop out, D current', F_ECFC, (1, 0, 0, 2), (0, 0, 0), None, 10),
       ('sub 9', F_FAB0, (0, 0, 0, 0), (0, 0, 0), None, 9),
       ('loop, H current', F_ED9E, (0, 0, 0, 0), (2, 1, 0), 8, 14),
       ('sub 9', F_FAB0, (0, 0, 0, 0), (0, 0, 0), None, 9),
       ('press CUE (slot 0)', F_FB6C, (0, 0, 0, 0), (0, 0, 0), None, 2),
       ('BEAT LOOP, no hot cue current', F_ED9E, (1, 0, 0, 0), (4, 1, 0), None, 2)]
got = []
for name, fn, args, stack, cur, want in seq:
    try:
        post = D.run(fn, args, stack, cur=cur)
    except Exception as e:
        got.append((name + ' stopped: ' + str(e)[:60], -1, -1, -1))
        break
    got.append((name, post[9], D.c.peek32(VS), D.c.peek32(CUR)))
check('a sequence of loop commands, hot cue presses and the deck\'s own subcommand 9: %s'
      % ', '.join('%s %d' % (n, s) for n, s, v, h in got),
      [s for n, s, v, h in got] == [w for n, f, a, st, cu, w in seq] and all(v == 0 for n, s, v, h in got), got)
D = Deck(a_out)
bad = []
for cur in range(4, 9):
    try:
        D.run(F_ED9E, (1, 0, 0, 0), (4, 1, 0), cur=cur)
        for args in ((0, 0, 0, 0), (0x99, 1, 1, 0)):
            p = D.run(F_FAB0, args)
            if p[9] != 9:
                bad.append((cur, args, p[9]))
    except Exception as e:
        bad.append((cur, 'stopped', str(e)[:80]))
        break
check('the deck\'s own subcommand 9 (FUN_08d2fab0) right after a loop command with D..H current: never rewritten',
      not bad, bad)
# o8_any8 / o8_anypend8
for lab, fn in (('o8_any8', own8.F_ISCUE), ('o8_anypend8', own8.F_PENDING)):
    for cue, trk, exp in (({7}, {7}, 1), ({7}, set(), 0), ({1, 8}, {8}, 1), (set(), {1, 2}, 0), ({2}, {2}, 1)):
        R = Rig(); c = R.c
        R.stub(fn, 'q', ret=lambda cc, cue=cue: 1 if cc.r[4] in cue else 0)
        R.stub(own8.F_OTHERTRK, 't', ret=lambda cc, trk=trk: 0 if cc.r[4] in trk else 1)
        v = c.call(L[lab], (), max_steps=2000)
        check('%s: cue %s of this track %s -> %d' % (lab, sorted(cue), sorted(trk), exp), v == exp and
              c.r[1] == own8.FPM)
# o8_r837a: track check 0..8
R = Rig(); c = R.c
R.stub(own8.F_IDCMP, 'cmp', ret=lambda cc: 1 if (cc.r[5] - TID) // 8 in (0, 4, 8) else 0)
R.stub(own8.F_CLR, 'clr')
c.call(L['o8_r837a'], (), max_steps=3000)
cmps = [(x[2] - TID) // 8 for x in R.calls if x[0] == 'cmp']
clrs = [x[1] for x in R.calls if x[0] == 'clr']
check('track check: slots 0..8 compared (descriptor in r4), 0 / 4 / 8 cleared',
      cmps == list(range(9)) and clrs == [0, 4, 8] and all(x[1] == own8.DESC for x in R.calls if x[0] == 'cmp'),
      (cmps, clrs))
# o8_r8536: clear 1..8
R = Rig(); c = R.c
R.stub(own8.F_CLR, 'clr')
for k in range(9):
    c.poke32(LOOP + 4 * k, 5); c.poke32(RAM['st'] + 4 * k, 6)
c.call(L['o8_r8536'], (), max_steps=3000)
check('clear: FUN_08d379ac(1..8), loop / link states 1..8 zeroed, slot 0 kept',
      [x[1] for x in R.calls] == list(range(1, 9)) and
      [c.peek32(LOOP + 4 * k) for k in range(9)] == [5] + [0] * 8 and
      [c.peek32(RAM['st'] + 4 * k) for k in range(9)] == [6] + [0] * 8)
# o8_dlfill: D..H from hc4's LINKEXT (the full record: loops kept) when it holds the model's hot
# number and ms, else from the model; +0x30..+0x37 of the record (the comment) never copied
R = Rig(); c = R.c
ms = [0x152, 0x3fd2, 0x7e52, 0x139d2, 0x17852, 0x2b0d3, 0x32dd3, 0x3aad3]
for i, v in enumerate(ms):
    c.poke32(HS['MSTAB'] + 4 * i, v)
c.wb(HS['VAR_MASK'], 0b10101111)          # A..D, F, H present; E, G not
LXA = HS['LINKEXT']
lxrec = {}
import random as _rnd
_r = _rnd.Random(77)
for k, (head, msv) in enumerate(((4 << 16 | 5, ms[3]),          # D: a hot LOOP, the model's ms -> copied
                                 (5 << 16 | 4, ms[4]),          # E: a record, but E absent from the model -> -1
                                 (6 << 16 | 4, ms[5] + 7),      # F: a stale record (another ms) -> the model's
                                 (0xffffffff, 0),               # G: empty
                                 (7 << 16 | 4, ms[7]))):        # H: another hot number -> the model's
    w = [head, msv] + [_r.randrange(1 << 32) for _ in range(12)]
    for i, v in enumerate(w):
        c.poke32(LXA + 0x38 * k + 4 * i, v)
    lxrec[k + 3] = w
for k in range(8):
    for f in range(16):
        c.poke32(DL + k * 0x40 + 4 * f, 0x55555555)
sp = 0x0ffe0000
c.r[15] = sp
c.poke32(sp, 0x00010300); c.poke32(sp + 4, 0x00000c03)
regs = {i: 0x700 + i for i in range(1, 10)}
seen = {}
def resume2(cc):
    seen['regs'] = {i: cc.r[i] for i in range(1, 10)}
    seen['sp'] = cc.r[15]
c.stubs[HS['HOOK_RESUME']] = resume2
for i, v in regs.items():
    c.r[i] = v
c.pc = L['o8_dlfill']; c.pr = 0x0c000000
dlw = []                                 # the order of the stores into the cue list
_dw = c.write
def _dlwr(a, n, v, _dw=_dw):
    if DL <= c.phys(a) < DL + 8 * 0x40:
        dlw.append(c.phys(a) - DL)
    _dw(a, n, v)
c.write = _dlwr
steps = 0
while 'regs' not in seen and steps < 5000:
    c.step(); steps += 1
c.write = _dw
ok = seen.get('regs') == regs and seen.get('sp') == sp
ents = {}
for k in range(3, 8):
    ents[k] = [c.peek32(DL + k * 0x40 + 4 * f) for f in range(16)]
hf = lambda m: m * 150 // 1000          # floor(3 ms / 20): the stock cue service's FUN_08cfb754
exp = {}
for k in range(3, 8):
    if (0b10101111 >> k) & 1:
        if k == 3:
            exp[k] = [0x00010300, 0xc03] + lxrec[3][:12] + [0, 0]
        else:
            exp[k] = [0x00010300, 0xc03, (k + 1) << 16 | 4, ms[k], 0xffffffff, hf(ms[k])] + [0] * 10
    else:
        exp[k] = [0x00010300, 0xc03, 0xffffffff] + [0] * 13
check('dl_fill: cue list entries D..H: D (a hot loop, LINKEXT = the model) its full record (loop bit %#x, loop end), the '
      'comment words 0; F (stale LINKEXT ms), H (LINKEXT another hot#) from the model (hot << 16 | 4, ms, no loop, '
      'half-frames); E, G absent -> -1; registers r1..r9 and stack kept, A..C untouched' % (lxrec[3][0] & 1),
      ok and ents == exp and all(c.peek32(DL + k * 0x40) == 0x55555555 for k in range(3)),
      (seen, [(k, [hex(x) for x in ents[k]], [hex(x) for x in exp[k]]) for k in exp if ents[k] != exp[k]][:2]))
# +8 (slot number / kind) is each D..H entry's last store (after its key, ms, loop end, half-frames
# or LINKEXT words): the deck task's o8_callstep starts a CALL only when +8 names the slot, so it never takes an entry
# o8_dlfill is still writing
last_ok = []
for k in range(3, 8):
    ix = [i for i, o in enumerate(dlw) if k * 0x40 <= o < k * 0x40 + 0x40]
    i8 = [i for i in ix if dlw[i] == k * 0x40 + 8]
    last_ok.append(bool(ix) and bool(i8) and i8[-1] == ix[-1])
check('dl_fill: in every entry D..H the store of +8 (slot / kind) comes last (%d stores)' % len(dlw), all(last_ok), last_ok)
# o8_mirror
R = Rig(); c = R.c
CTX = S['new_ctx']
for bank in range(2):
    for s in range(9):
        for f in range(0, 0x80, 4):
            c.poke32(CTX + 0x508 + (bank * 9 + s) * 0x80 + f, 0x10000000 | bank << 20 | s << 16 | f)
        for f in range(0, 0x50, 4):
            c.poke32(CTX + 0xe58 + (bank * 9 + s) * 0x50 + f, 0x20000000 | bank << 20 | s << 16 | f)
for i in range(1, 9):
    c.r[i] = 0x800 + i
c.r[2] = CTX
c.call(L['o8_mirror'], (), max_steps=100000)
bad = []
for bank in range(2):
    for s in range(9):
        for f in range(0, 0x68, 4):
            m = f if f < 0x58 else f + 0x18
            # bank B lives at mrb, bank A at mra (layout() aligns them apart: mrb != mra + 9 x 0x68)
            if c.peek32(RAM['mrb' if bank else 'mra'] + s * 0x68 + f) != 0x10000000 | bank << 20 | s << 16 | m:
                bad.append(('rec', bank, s, f))
        for f in range(0, 0x44, 4):
            m = f if f < 0x34 else f + 0xc
            if c.peek32(RAM['mbb' if bank else 'mba'] + s * 0x44 + f) != 0x20000000 | bank << 20 | s << 16 | m:
                bad.append(('arrB', bank, s, f))
# the gaps the 16-byte alignment leaves between the banks' copies stay untouched (bank B is written at its own
# aligned copy: straight after bank A every deck read of bank B would be 2 words off, array B 3 words)
for lo, hi in ((RAM['mra'] + 9 * 0x68, RAM['mrb']), (RAM['mba'] + 9 * 0x44, RAM['mbb']),
               (RAM['mrb'] + 9 * 0x68, RAM['mba']), (RAM['mbb'] + 9 * 0x44, RAM['stg8'])):   # (and after bank B: no 10th entry)
    for a in range(lo, hi, 4):
        if c.peek32(a) != 0:
            bad.append(('gap', hex(a)))
check('o8_mirror: slot records + array B of slots 0..8, both banks, each bank at its own copy (mra / mrb, mba / mbb), '
      'in the 700 layout, the alignment gaps untouched; registers kept',
      not bad and all(c.r[i] == 0x800 + i for i in (1, 3, 4, 5, 6, 7, 8)) and c.r[2] == CTX, bad[:4])

# ------------------------------------------------------------------ no 4-slot engine mirror
# mirror_sync does not copy the 4-slot slot records / array B (old context +0x44c..+0x9d3, ctxmap.OLD4): nothing in
# the image may address them.  A debug build (MK2CORE_MIRROR_FILL=1: label o8_fill) fills them with 0xA5 instead.
import array, ctxmap
OLD_CTX, SHADOW_CTX2 = 0x09d24340, 0x09d28b04          # transplant.py OLD_CTX / SHADOW_CTX2
O4LO, O4HI = OLD_CTX + ctxmap.OLD4_SPAN[0], OLD_CTX + ctxmap.OLD4_SPAN[1]
FILL = 'o8_fill' in L
if FILL:
    print('NOTE  DEBUG build (MK2CORE_MIRROR_FILL=1): mirror_sync fills the 4-slot records + array B with %#x - emulator '
          'only, not for the player' % own8.FILL_WORD)
own_spans = [(L['o8_fill'], L['o8_fill_end'])] if FILL else []
tab, a = [], L['ms_tdeck']
while u16(a_out, a) != 0xffff and len(tab) < 2000:
    tab.append((u16(a_out, a), u16(a_out, a + 2)))
    a += 4
# MK2CORE_SHADOWFIX adds set B and +0x430 (the symbols' knob: 131 -> 144 words)
want = ctxmap.pairs(old4=False, shadowfix=bool((S.get('shadowfix') or {}).get('on')))[0]
check('mirror_sync table: %d core -> deck words = ctxmap.pairs() without the 4-slot banks (head + status block); none '
      'into +%#x..+%#x' % (len(tab), ctxmap.OLD4_SPAN[0], ctxmap.OLD4_SPAN[1] - 1),
      tab == want and not any(ctxmap.OLD4_SPAN[0] <= o < ctxmap.OLD4_SPAN[1] for m, o in tab), (len(tab), len(want)))
# every 32-bit literal is a 4-aligned word: one scan of every aligned word covers the literal pools, tables and .data
words = array.array('I', a_out[:len(a_out) & ~3])
assert words.itemsize == 4 and sys.byteorder == 'little'
hits, ctxlits = [], []
for i, v in enumerate(words):
    p = v & 0x1fffffff
    if O4LO <= p < O4HI and not any(lo <= B + 4 * i < hi for lo, hi in own_spans):
        hits.append((hex(B + 4 * i), hex(v)))
    elif p == OLD_CTX:
        ctxlits.append(B + 4 * i)
check('no literal / aligned word in the image points into the old 4-slot records / array B (%#x..%#x, any P0/P1/P2 '
      'alias)%s' % (O4LO, O4HI - 1, ' (o8_fill\'s own pool words excepted)' if FILL else ''), not hits, hits[:6])
# the old context's base loaded (mov.l @(disp,pc)) and one of the arrays' offsets (mov.w / mov.l @(disp,pc) constant
# +0x44c..+0x9d3) loaded within the next 80 instructions before an rts: none (the dead 700 DJcont core and our shim area,
# which the interpreter case below covers, skipped).  The pattern the 93 moved stock literals stood for, done through
# the base instead; a pointer handed on through a structure is what the MK2CORE_MIRROR_FILL emulator test is for.
skip_b = [(0x08be8d6c, 0x08c2125c), (S['shim_base'], S['rod_base'])]
nload, near = 0, []
for t in ctxlits:
    for pc in range(max(B, (t - 4 - 255 * 4) & ~1), t - 2, 2):
        op = u16(a_out, pc)
        if op >> 12 != 0xd or (pc & ~3) + 4 + (op & 0xff) * 4 != t or any(lo <= pc < hi for lo, hi in skip_b):
            continue
        nload += 1
        for k in range(1, 80):
            q = pc + 2 * k
            if q - B + 2 > len(a_out):
                break
            o = u16(a_out, q)
            if o >> 12 == 0x9:
                w = u16(a_out, q + 4 + (o & 0xff) * 2)
            elif o >> 12 == 0xd and ((q & ~3) + 4 + (o & 0xff) * 4) - B + 4 <= len(a_out):
                w = u32(a_out, (q & ~3) + 4 + (o & 0xff) * 4)
            else:
                w = None
            if w is not None and ctxmap.OLD4_SPAN[0] <= w < ctxmap.OLD4_SPAN[1]:
                near.append((hex(pc), hex(q), hex(w)))
            if o == 0x000b:
                break
check('%d loads of the old context base: no mov.w / mov.l constant offset into +%#x..+%#x follows before rts / 80 '
      'instructions (the stock \'mov #N; shll8; add\' form: the propagation scan below)' % (nload, ctxmap.OLD4_SPAN[0],
      ctxmap.OLD4_SPAN[1] - 1), nload > 0 and not near, near[:6])
# Constant / pointer propagation after every load of an old-context literal (oldctx_scan.py):
# no load, store or call argument whose address lands in the 4-slot records / array B,
# however the offset is built (mov.w / mov.l constants, 'mov #N; shll8; add #lo').  Linear and heuristic: the emulator
# read watch over the span (MK2CORE_MIRROR_FILL build) is the run-time check.
import oldctx_scan
_nl, _ns, _eh = oldctx_scan.scan(a_out, skip=[(S['shim_base'], S['rod_base'])] + own_spans)
check('propagation scan: %d literal words into the old context, %d loads followed: no access / call argument into '
      '+%#x..+%#x' % (_nl, _ns, ctxmap.OLD4_SPAN[0], ctxmap.OLD4_SPAN[1] - 1), _ns > 0 and not _eh,
      [tuple(hex(x) if isinstance(x, int) else x for x in h) for h in _eh[:4]])
# mirror_sync on the interpreter: the head / status words copied as the table says, +0x20 / the grid words as before,
# the 9-slot copies filled (o8_mirror), the 4-slot arrays not written (debug build: all 0xA5, the a8 words between them
# untouched), r1..r14 kept
R = Rig(); c = R.c
SENT = 0x5a5a5a5a
for o in range(0, 0xa84, 4):
    c.poke32(OLD_CTX + o, SENT)
for o in range(0, 0x1500, 4):
    c.poke32(CTX + o, 0x30000000 | o)
c.poke32(CTX + 0x20, 0)                               # no request descriptor: the shadow's analysis pointers 0
for i in range(24):                                   # the shared tail: synced, nothing changed
    c.wb(OLD_CTX + 0xa84 + i, i); c.wb(CTX + 0x14e8 + i, i); c.wb(S['tail_shadow'] + i, i)
for i in range(1, 15):
    c.r[i] = 0x900 + i
c.writes = []
c.call(L['mirror_sync'], (), max_steps=200000)
steps = c.steps
regs = all(c.r[i] == 0x900 + i for i in range(1, 15))
bad = [(hex(o), hex(c.peek32(OLD_CTX + o))) for m, o in want if c.peek32(OLD_CTX + o) != 0x30000000 | m]
spec = {0x20: SHADOW_CTX2, 0x3a8: 0x30000000 | 0x440, 0x35c: 0x30000000 | 0x3e8, 0x360: 0x30000000 | 0x3ec}
bad += [(hex(o), hex(c.peek32(OLD_CTX + o))) for o, v in spec.items() if c.peek32(OLD_CTX + o) != v]
nine = all(c.peek32(RAM['mrb' if b else 'mra'] + s * 0x68) == 0x30000000 | (0x508 + (b * 9 + s) * 0x80) and
           c.peek32(RAM['mbb' if b else 'mba'] + s * 0x44) == 0x30000000 | (0xe58 + (b * 9 + s) * 0x50)
           for b in range(2) for s in range(9))          # (bank B at mrb / mbb)
w4 = [(hex(a), v) for a, n, v in c.writes if a + n > O4LO and a < O4HI]
recs, arrb = [OLD_CTX + ctxmap.OLD4_RECS[0] + 4 * i for i in range(ctxmap.OLD4_RECS[1] // 4)], \
    [OLD_CTX + ctxmap.OLD4_ARRB[0] + 4 * i for i in range(ctxmap.OLD4_ARRB[1] // 4)]
gap = range(OLD_CTX + ctxmap.OLD4_RECS[0] + ctxmap.OLD4_RECS[1], OLD_CTX + ctxmap.OLD4_ARRB[0], 4)
if FILL:
    o4 = (all(c.peek32(a) == own8.FILL_WORD for a in recs + arrb) and all(c.peek32(a) == SENT for a in gap) and
          sorted(a for a, v in w4) == sorted(hex(a) for a in recs + arrb))
    what = '344 words of the 4-slot records + array B = %#x (debug fill), the a8 words between them untouched' % own8.FILL_WORD
else:
    o4 = not w4 and all(c.peek32(a) == SENT for a in recs + arrb + list(gap))
    what = 'nothing written into +%#x..+%#x' % (ctxmap.OLD4_SPAN[0], ctxmap.OLD4_SPAN[1] - 1)
check('mirror_sync (%d instructions): %d table words + +0x20 / grid words as mapped, the 9-slot copies filled, %s, '
      'r1..r14 kept' % (steps, len(want), what), regs and not bad and nine and o4,
      (regs, bad[:4], nine, w4[:4]))


# ------------------------------------------------------------------ P8: the deck processor / record task for 8 hot cues
NEW, NSZ, OSZ, STG8 = own8.NEWREC, own8.NEWSZ, own8.OLDSZ, RAM['stg8']
ok = all([u16(a_in, a + 2 * i) for i in range(len(o))] == o and [u16(a_out, a + 2 * i) for i in range(len(n))] == n
         for a, o, n in own8.P8_IMM)
check('P8: %d in-place patches (record size 0x6c0 -> 0x7d8, the two words after the cue table, 14 -> 19 entries, '
      'the delete bound, the cue write dispatch)' % len(own8.P8_IMM), ok)
ok = all(u32(a_in, a) == o and u32(a_out, a) == (L[n] if isinstance(n, str) else n) for a, o, n in own8.P8_LITS)
check('P8: pool words (the two record-cache bases -> %#x, init / table copy / task wait -> ours)' % NEW, ok)
for a, o, lab in own8.P8_STUBS:
    hw, lit = own8._stub_r1(a)
    check('P8: stub %#x -> %s' % (a, lab), [u16(a_in, a + 2 * i) for i in range(len(o))] == o and
          [u16(a_out, a + 2 * i) for i in range(len(hw))] == hw and u32(a_out, lit) == L[lab])
check('P8: hc4 VAR_P8 = 1, the delete check / send literals back to FUN_08d93fc6 / the stock thunk',
      u32(a_out, HS['VAR_P8']) == 1 and u32(a_out, 0x08d817e8) == 0x08d93fc6 and u32(a_out, 0x08d81adc) == 0x08cfbd54)
lits = own8.code_literals(a_in, B, [])
# the stock staging block (3 slots + the task's busy words, 0x108 bytes) stays where it is: no literal moved (the first
# P8 build moved the base, and three stock busy checks at base + 0xc0 then read our slot instead of the busy word)
inb = [t for t, (v, pc) in lits.items() if own8.STAGE <= (v & 0x1fffffff) < own8.STAGE + 0x108]
bad = [hex(t) for t in inb if u32(a_out, t) != u32(a_in, t)]
check('P8: the %d code literals into the stock staging block (0x%x..0x%x) unchanged; hot 4..8 stage at %#x' % (
      len(inb), own8.STAGE, own8.STAGE + 0x108, STG8), len(inb) >= 25 and not bad, bad)
spans8 = sorted((RAM[nm], RAM[nm] + nn) for lo, sz, nm, nn in own8.RANGES)
check('P8: our staging (5 x 0x40) does not overlap the other tables',
      all(spans8[i][1] <= spans8[i + 1][0] for i in range(len(spans8) - 1)))
# the GUI's record lookup (FUN_08dc7c1a): the buffer word / size now read at +0x7d0 / +0x7d4
check('P8: the GUI record lookup reads the buffer word / size at +0x7d0 / +0x7d4 (mov #8 / shll8 / add #-48, add #4)',
      [u16(a_out, 0x08dc7ca8 + 2 * i) for i in range(5)] == [0xe008, 0x4018, 0x70d0, 0x024e, 0x7004])
# the relocation scan (reloc_scan.py): the users the lists above could have MISSED - every
# code literal of the whole output into / around the old record cache (our own code too), each use tracked to the field
# it reaches, and the record-layout constants left in the record-cache API and its callers
import reloc_scan
for _l in reloc_scan.scan(a_out)[0]:
    if _l.startswith(('  ok', '  FAIL')):
        check('reloc_scan: ' + _l[7:].strip(), _l.startswith('  ok'))
rec = lambda i: NEW + i * NSZ
# find FUN_08d902f8 / get FUN_08d906b0 over the new records
for fn, name in ((0x08d902f8, 'find'), (0x08d906b0, 'get'), (0x08d9074a, 'find-with-buffer (no stock caller)')):
    for want in (0, 7, 19):
        R = Rig(); c = R.c
        R.stub(0x08cfb37e, 'cmp', ret=lambda cc, want=want: 0 if cc.r[4] == rec(want) + 0x14 else 1)
        R.stub(0x08cfbf5c, 'now', ret=0x1234)
        R.stub(0x08d860bc, 'log')
        c.poke32(rec(want) + 12, 1)
        c.poke32(rec(want) + 16, 1)
        v = c.call(fn, (0x0c900000,), max_steps=20000)
        check('P8: %s: record %d at %#x (key words at +0x14)' % (name, want, rec(want)), v == rec(want),
              hex(v or 0))
# reset FUN_08d90110: FUN_08d90144 on each of the 20 new records
R = Rig(); c = R.c
R.stub(0x08d90144, 'init')
c.call(0x08d90110, (), max_steps=20000)
check('P8: reset: the record init on the 20 new records', [x[1] for x in R.calls] == [rec(i) for i in range(20)],
      [hex(x[1]) for x in R.calls][:4])
# the record init FUN_08d90144 on a new record: 19 entries, the buffer word at +0x7d0 freed, +0x7d4 cleared
R = Rig(); c = R.c
for f, nm in ((0x08cfb4e4, 'k'), (0x08e1d954, 'mset'), (0x08d8ff1a, 'ent'), (0x08d860bc, 'log'), (0x08c52942, 'free')):
    R.stub(f, nm)
r0 = rec(3)
c.poke32(r0 + 0x7d0, 0x0c123450); c.poke32(r0 + 0x7d4, 0x55); c.poke32(r0 + 0x6b8, 0x77); c.poke32(r0 + 0x6bc, 0x66)
c.call(0x08d90144, (r0,), max_steps=20000)
ents = [x[1] for x in R.calls if x[0] == 'ent']
check('P8: record init: entries 0..18 (+0x3a8 + k * 0x38), the buffer at +0x7d0 freed and cleared, +0x7d4 = 0, '
      'the old +0x6b8 / +0x6bc left alone (entry 14 now)',
      ents == [r0 + 0x3a8 + 0x38 * k for k in range(19)] and ('free', 0x0c123450, 0) in [(x[0], x[1], 0) for x in R.calls]
      and c.peek32(r0 + 0x7d0) == 0 and c.peek32(r0 + 0x7d4) == 0 and c.peek32(r0 + 0x6b8) == 0x77,
      ([hex(e) for e in ents[-2:]], R.calls[-3:]))
# the delete check FUN_08d93fc6 (r4 key, r5 the entry, r6 1 = drop) for hot 1..8 (+9 out of range)
for hot in (1, 3, 4, 8, 9):
    for present in (1, 0):
        R = Rig(); c = R.c
        r0 = rec(5)
        R.stub(0x08d906b0, 'get', ret=r0)
        for f in (0x08cfbed4, 0x08cfbefe, 0x08cfbf32):
            R.stub(f, 'lk')
        ent = r0 + 0x3a8 + (10 + hot) * 0x38
        c.poke32(ent, (hot << 16 | 4) if present else 0xffffffff)
        m = 0x0c910000
        c.poke32(m, hot << 16 | 4)
        v = c.call(0x08d93fc6, (0x0c900000, m, 1), max_steps=5000)
        exp = 1 if present and hot <= 8 else 0
        check('P8: delete check, hot %d %s -> %d%s' % (hot, 'held' if present else 'absent', exp,
              ', the entry dropped' if exp else ''), v == exp and (c.peek32(ent) == 0xffffffff if exp else True), v)
# o8_recfill / o8_tblcopy: the model's hot 4..8 for the track dl_fill built, -1 for any other (a
# present hot h from its full LINKEXT record when that holds the model's hot number and ms - +0x00..+0x2f, the comment
# words +0x30..+0x37 left 0 - else from the model)
mask, ms = 0b11110110, [338, 16338, 32338, 80338, 96338, 176339, 208339, 240339]
_r = _rnd.Random(78)
LXW = {}
for k, (head, msv) in enumerate(((4 << 16 | 4, ms[3]),          # D: absent from the model -> -1 even with a record
                                 (5 << 16 | 5, ms[4]),          # E: a hot LOOP -> copied
                                 (6 << 16 | 4, 1),              # F: stale ms -> the model's
                                 (5 << 16 | 4, ms[6]),          # G: the model's ms, another hot number -> the model's
                                                                # (pins o8_recfill's hot-number guard)
                                 (8 << 16 | 4, ms[7]))):        # H: a plain record with a comment -> copied, comment 0
    LXW[k + 4] = [head, msv] + [_r.randrange(1 << 32) for _ in range(12)]
def model(c):
    c.wb(HS['VAR_MASK'], mask)
    for i, v in enumerate(ms):
        c.poke32(HS['MSTAB'] + 4 * i, v)
    for h, w in LXW.items():
        for i, v in enumerate(w):
            c.poke32(HS['LINKEXT'] + 0x38 * (h - 4) + 4 * i, v)
    c.poke32(RAM['p8key0'], 0x10300); c.poke32(RAM['p8key1'], 3)
for key, mine in (((0x10300, 3), True), ((0x10300, 4), False)):
    R = Rig(); c = R.c
    model(c)
    r0 = rec(2)
    c.poke32(r0 + 0x14, key[0]); c.poke32(r0 + 0x18, key[1])
    for k in range(14, 19):
        for w in range(14):
            c.poke32(r0 + 0x3a8 + k * 0x38 + 4 * w, 0x5a5a5a5a)
    R.stub(0x08e1d2e0, 'mcpy')
    c.call(L['o8_tblcopy'], (r0 + 0x3a8, 0x0c920000, 0x310), max_steps=8000)
    got, want = [], []
    for hot in range(4, 9):
        e = r0 + 0x3a8 + (10 + hot) * 0x38
        got.append([c.peek32(e + 4 * w) for w in range(14)])
        if mine and mask >> (hot - 1) & 1:
            if hot in (5, 8):
                want.append(LXW[hot][:12] + [0, 0])
            else:
                want.append([hot << 16 | 4, ms[hot - 1], 0xffffffff, ms[hot - 1] * 150 // 1000] + [0] * 10)
        else:
            want.append([0xffffffff] + [0] * 13)
    check('P8: table copy (FUN_08d905ae) %s: the stock copy, then entries 14..18 %s' % (
          'of the model\'s track' if mine else 'of another track',
          'from the model: E (a hot loop) and H from LINKEXT (+0x00..+0x2f, comment 0), F (stale) from the model' if mine
          else 'absent'), got == want and R.calls == [('mcpy', r0 + 0x3a8, 0x0c920000)],
          ([hex(x) for x in got[1]], [hex(x) for x in want[1]], R.calls))
# the model's half-frames in dl_fill and o8_recfill = floor(3 ms / 20) = ms * 150 // 1000, the
# rule of the stock cue service FUN_08cfb754 (ms / (20/3) in double, truncated) that fills A..C and every LINKEXT record
# (an approximation like ms * 4914 >> 15 is 3 hf early at 1:00, 22 at 10:00): at the 20-ms edges, past 20 min and up to 397 h (3 ms < 2^32),
# D..H all from the model (LINKEXT empty); o8_recfill keeps MACL / MACH
EDGE12 = [0, 6, 7, 13, 14, 19, 20, 21, 32338, 59999, 60000, 173000, 299993, 599999, 1199999, 1200000, 7199999, 36000000,
          1431655764, 1431655765]
_r12 = _rnd.Random(1213)
vals12 = EDGE12 + [_r12.randrange(0, 1200001) for _ in range(20)] + [_r12.randrange(0, 1431655766) for _ in range(20)]


def t312_model(c, msv):
    c.wb(HS['VAR_MASK'], 0xf8)
    for i, v in enumerate([0x11, 0x22, 0x33] + msv):
        c.poke32(HS['MSTAB'] + 4 * i, v)
    for k in range(5):
        c.poke32(HS['LINKEXT'] + 0x38 * k, 0xffffffff)


bad12 = None
for t in range(0, len(vals12), 5):
    msv = (vals12[t:t + 5] + [0] * 5)[:5]
    want12 = [v * 150 // 1000 for v in msv]
    R = Rig(); c = R.c
    t312_model(c, msv)
    sp = 0x0ffe0000
    c.r[15] = sp
    c.poke32(sp, 0x00010300); c.poke32(sp + 4, 0x00000c03)
    seen12 = {}
    c.stubs[HS['HOOK_RESUME']] = lambda cc: seen12.update(done=1)
    c.pc = L['o8_dlfill']; c.pr = 0x0c000000
    steps = 0
    while 'done' not in seen12 and steps < 5000:
        c.step(); steps += 1
    dl12 = [[c.peek32(DL + k * 0x40 + 8 + 4 * f) for f in range(4)] for k in range(3, 8)]
    R = Rig(); c = R.c
    t312_model(c, msv)
    c.poke32(RAM['p8key0'], 0x10300); c.poke32(RAM['p8key0'] + 4, 3); c.poke32(RAM['p8key1'], 3)
    r12 = 0x0c930000
    c.poke32(r12 + 20, 0x10300); c.poke32(r12 + 24, 3)
    c.macl, c.mach = 0x13572468, 0x2468ace0
    c.call(L['o8_recfill'], (r12,), max_steps=8000)
    rf12 = [[c.peek32(r12 + 0x6b8 + 0x38 * (h - 4) + 4 * w) for w in range(4)] for h in range(4, 9)]
    exp12 = [[h << 16 | 4, msv[h - 4], 0xffffffff, want12[h - 4]] for h in range(4, 9)]
    if dl12 != exp12 or rf12 != exp12 or (c.macl, c.mach) != (0x13572468, 0x2468ace0) or 'done' not in seen12:
        bad12 = (msv, [e[3] for e in dl12], [e[3] for e in rf12], want12, hex(c.macl), hex(c.mach))
        break
check('T3-12: the model\'s half-frames (dl_fill, o8_recfill) = ms * 150 // 1000 (the stock FUN_08cfb754 rule) for %d ms '
      '(20-ms edges, past 20 min, up to 1431655765), heads / ms / loop end -1 as before, MACL / MACH kept by o8_recfill'
      % len(vals12), bad12 is None, bad12)
# o8_recinit: old record i -> new record i (the first clears the new cache), then the stock record init
for i in (0, 1, 19):
    R = Rig(); c = R.c
    R.stub(0x08e1d954, 'mset'); R.stub(0x08d90144, 'init')
    c.call(L['o8_recinit'], (own8.CACHE + i * OSZ,), max_steps=2000)
    exp = ([('mset', NEW, 0)] if i == 0 else []) + [('init', rec(i), R.calls[-1][2] if R.calls else 0)]
    check('P8: cache init, old record %d -> new %#x%s' % (i, rec(i), ' (new cache cleared)' if i == 0 else ''),
          [(x[0], x[1]) for x in R.calls] == [(x[0], x[1]) for x in exp], R.calls)
# hx_cue: hot 3..8 -> entry 10 + hot of the record; others: nothing; then the stock join 0x08d80d48
for hot in (3, 4, 8, 9, 2):
    R = Rig(); c = R.c
    R.stub(0x08e1d2e0, 'mcpy'); R.stub(0x08d80d48, 'join')
    c.r[15] = 0x0fff0000
    c.poke32(0x0fff0000 + 104, 0x0c930000)
    c.r[0], c.r[6], c.r[14] = hot, rec(4), 0xffe7ffff
    c.call(L['hx_cue'], (), max_steps=500)
    exp = ([('mcpy', rec(4) + 0x3a8 + (10 + hot) * 0x38, 0x0c930000)] if 3 <= hot <= 8 else []) + [('join', None, None)]
    check('P8: record path, cue table write, hot %d%s' % (hot, ' -> entry %d' % (10 + hot) if 3 <= hot <= 8 else ': none'),
          [(x[0], x[1] if x[0] == 'mcpy' else None, x[2] if x[0] == 'mcpy' else None) for x in R.calls] == exp,
          R.calls)
# hx_stage: hot 4..8 -> staging slot hot - 1, event 0x100 << (hot - 4); 3 -> the stock block; 9 -> the stock error
for hot in (4, 6, 8, 3, 9):
    R = Rig(); c = R.c
    for f, nm in ((0x08e1d2e0, 'mcpy'), (0x08e009ac, 'ev'), (0x08cfc7cc, 'err'), (0x08d80f54, 'join'),
                  (0x08d80f08, 'hot3'), (0x08d80f68, 'e141')):
        R.stub(f, nm)
    c.r[15] = 0x0fff0000
    c.poke32(0x0fff0000, 0x10300); c.poke32(0x0fff0004, 3); c.poke32(0x0fff0000 + 104, 0x0c930000)
    c.poke32(0x0fff0000 + 120, 0xffe7ffff); c.poke32(0x0a8bcdc8, 0x0c940000)
    c.r[0] = hot
    c.call(L['hx_stage'], (), max_steps=800)
    if 4 <= hot <= 8:
        sl = STG8 + (hot - 4) * 0x40
        ok = (c.peek32(sl) == 0x10300 and c.peek32(sl + 4) == 3 and
              [x[:2] for x in R.calls] == [('mcpy', sl + 8), ('ev', 0x0c940000), ('join', R.calls[-1][1])] and
              R.calls[1][2] == 0x100 << (hot - 4) and c.r[13] == 0xffe7ffff)
        check('P8: record path, staging, hot %d: key + entry -> our staging slot %d (%#x), event %#x, the stock join' % (
              hot, hot - 4, sl, 0x100 << (hot - 4)), ok, R.calls)
    else:
        check('P8: record path, staging, hot %d -> %s' % (hot, 'the stock hot-3 block' if hot == 3 else 'the stock error 0x141'),
              [x[0] for x in R.calls] == (['hot3'] if hot == 3 else ['e141']), R.calls)
# o8_twait: the stock wait, then bits 0x100..0x1000 -> FUN_08d90b6c(slot 3..7, the bits left), lowest first
R = Rig(); c = R.c
out = 0x0c950000
def wait(cc):
    cc.poke32(out, 0x1505)
    cc.r[0] = 0
c.stubs[0x08e00ce8] = wait
R.stub(0x08d90b6c, 'rec')
c.r[15] = 0x0fff0000
c.poke32(0x0fff0000, 0xffffffff)
v = c.call(L['o8_twait'], (0x0c960000, 0xffffffff, 1, out), max_steps=3000)
check('P8: record task wait: bits 0x100 / 0x400 / 0x1000 -> slots 3 / 5 / 7 (the rest passed on), 1 / 4 left',
      [(x[1], x[2]) for x in R.calls] == [(3, 0x1405), (5, 0x1005), (7, 0x5)] and c.peek32(out) == 5 and v == 0,
      [(x[1], hex(x[2])) for x in R.calls])
# o8_tslot: slots 3..7 build the 0x404 message from their staging slot; 8 / 2 -> the stock error 0x80c
for slot in (3, 7, 8, 2):
    R = Rig(); c = R.c
    for f, nm, rv in ((0x08cfc160, 'lock', 0x77), (0x08e1d2e0, 'mcpy', 0), (0x08cfb352, 'k0', 0x1111),
                      (0x08cfb356, 'k1', 0x2222), (0x08cfc186, 'unl', 0), (0x08cfc7cc, 'err', 0), (0x08d90d74, 'join', 0)):
        R.stub(f, nm, ret=rv)
    c.r[15] = 0x0fff0000
    msg = 0x0c970000
    c.poke32(0x0fff0000, msg)
    c.r[13], c.r[14] = 0xffe7ffff, slot
    c.call(L['o8_tslot'], (), max_steps=800)
    sl = STG8 + (slot - 3) * 0x40
    if 3 <= slot <= 7:
        ok = ([x[0] for x in R.calls] == ['lock', 'mcpy', 'k0', 'k1', 'unl', 'join'] and R.calls[1][1:] == (msg + 0x70, sl + 8)
              and R.calls[2][1] == sl and R.calls[3][1] == sl and R.calls[4][1] == 0x77 and
              c.peek32(msg + 0x24) == 0x1111 and c.peek32(msg + 0x28) == 0x2222)
        check('P8: record task, slot %d: entry + key from our staging slot %d into the 0x404 message, lock / unlock' % (slot, slot - 3),
              ok, R.calls)
    else:
        check('P8: record task, slot %d -> the stock error 0x80c' % slot,
              [x[0] for x in R.calls] == ['err', 'join'] and R.calls[0][1:] == (slot, 0x80c), R.calls)

# ------------------------------------------------------------------ o8_cue0: the MK2's PLAY MODE SINGLE rule
# FUN_08d37952(slot) -> o8_cue0.  (a) a truth table against a model (stock answer; for slot 0 from the four CUE gates also
# the SINGLE full-key rule); (b) the stock answer itself: the stock leaf on the input app over the same states (slots 0..3,
# its own 4-entry table) for every case the rule does not touch; (c) end to end through the 700's "CUE point valid" query
# FUN_08d377d4 (deck slot-0 state 0x0b6c3c5c, bsr -> o8_cue0) against the XDJ-1000MK2's own FUN_0948291c on the MK2 app
# (twin memory: current id 0x0d5b0e70, deck slot 0 0x0d5adf60 (+24 its id), PLAY MODE 0x0c7a48c4) over every state.
import itertools
INFO_A, PM_A, ST0 = own8.DESC, own8.PLAYMODE, 0x0b6c3c5c
stub_ok = (u16(a_out, 0x08d37954) == 0x402b and u16(a_out, 0x08d37956) == 0x0009 and u16(a_out, 0x08d37952) >> 8 == 0xd0
           and u32(a_out, 0x08d37958) == L['o8_cue0'])
check('FUN_08d37952 -> o8_cue0 (mov.l / jmp / nop, literal 0x08d37958)', stub_ok)
KEYS = {'same': (0x00, 0x03, 0x01, 3), 'other id': (0x00, 0x03, 0x01, 2), 'other b2': (0x00, 0x03, 0x02, 3),
        'other player': (0x01, 0x03, 0x01, 3), 'other media': (0x00, 0x02, 0x01, 3)}
INFOS = {'usb': (0x00, 0x03, 0x01, 3), 'media 1': (0x00, 0x01, 0x01, 3)}
PRS = list(own8.CUE0_PR) + [0x08d37aa4, 0x0c0ffee0]


def put_key(c, a, k):
    c.wb(a, k[0]); c.wb(a + 1, k[1]); c.wb(a + 2, k[2]); c.wb(a + 3, 0x00); c.poke32(a + 4, k[3])


def model(slot, tk, ik, pm, pr):
    if tk[0] != ik[0] or tk[1] != ik[1]:
        return 1
    if slot or ik[1] == 1 or pm != 1 or pr not in own8.CUE0_PR:
        return 0
    return 0 if (tk[2], tk[3]) == (ik[2], ik[3]) else 1


R = Rig(); c = R.c
Rs = CPU(bytearray(a_in))                     # the stock leaf, its own 4-entry tid table 0x0b6c42cc
bad, bad_stock, n = [], [], 0
for slot, (tn, tk), (inn, ik), pm, pr in itertools.product(range(9), KEYS.items(), INFOS.items(), (0, 1, 2), PRS):
    for k in range(9):
        put_key(c, TID + 8 * k, KEYS['other player'])
    put_key(c, TID + 8 * slot, tk); put_key(c, INFO_A, ik); c.poke32(PM_A, pm)
    c.r = [0x5a5a0000 | i for i in range(16)]; c.r[15] = 0x0fff0000
    got = c.call(0x08d37952, (slot,), max_steps=80, pr=pr)
    want = model(slot, tk, ik, pm, pr)
    n += 1
    kept = c.r[8:15] == [0x5a5a0000 | i for i in range(8, 15)] and c.r[15] == 0x0fff0000
    if got != want or not kept:
        bad.append((slot, tn, inn, pm, hex(pr), got, want, kept))
    if slot <= 3 and want == model(slot, tk, ik, 0, 0):            # the rule does not apply: = the stock leaf
        put_key(Rs, 0x0b6c42cc + 8 * slot, tk); put_key(Rs, INFO_A, ik); Rs.r[15] = 0x0fff0000
        st = Rs.call(0x08d37952, (slot,), max_steps=80, pr=pr)
        if (st & 0xff) != got:
            bad_stock.append((slot, tn, inn, pm, hex(pr), got, st))
check('o8_cue0 truth table (slot 0..8 x 5 keys x 2 INFO media x PLAY MODE 0/1/2 x 4 gate + 2 other callers, %d cases):'
      ' the stock device answer, plus SINGLE + another track -> 1 only for slot 0 from a CUE gate; r8..r15 kept' % n,
      not bad, bad[:4])
check('o8_cue0 = the stock leaf FUN_08d37952 (input app) wherever the SINGLE rule does not apply', not bad_stock, bad_stock[:4])

# (c) end to end: the 700's FUN_08d377d4 vs the MK2's FUN_0948291c
mk2g = CPU(bytearray(open(FW_APP['mk2'], 'rb').read()))
MK_CUR, MK_D0, MK_PM = 0x0d5b0e70, 0x0d5adf60, 0x0c7a48c4
assert u32(open(FW_APP['mk2'], 'rb').read(), 0x09482b28) == MK_D0, 'MK2 gate literal (deck slot 0) moved'
diff, m = [], 0
for (tn, tk), (inn, ik), pm, st0 in itertools.product(KEYS.items(), INFOS.items(), (0, 1), (0, 1, 3)):
    put_key(c, TID, tk); put_key(c, INFO_A, ik); c.poke32(PM_A, pm); c.poke32(ST0, st0); c.r[15] = 0x0fff0000
    g700 = c.call(0x08d377d4, (), max_steps=120)
    for a in range(MK_CUR, MK_CUR + 28): mk2g.wb(a, 0)
    for a in range(MK_D0, MK_D0 + 0x6c): mk2g.wb(a, 0)
    put_key(mk2g, MK_CUR, ik); put_key(mk2g, MK_D0 + 24, tk); mk2g.poke32(MK_D0, st0); mk2g.poke32(MK_PM, pm)
    mk2g.r[15] = 0x0fff0000
    gmk = mk2g.call(0x0948291c, (), max_steps=400)
    m += 1
    if (g700 & 0xff) != (gmk & 0xff):
        diff.append((tn, inn, pm, st0, g700, gmk))
check('CUE point valid: the 700 FUN_08d377d4 (-> o8_cue0) = the XDJ-1000MK2 FUN_0948291c on its own app (%d states:'
      ' 5 keys x INFO media 3 / 1 x PLAY MODE CONTINUE / SINGLE x deck slot-0 state 0 / 1 / 3)' % m, not diff, diff[:4])
for nm, pr in (('back cue FUN_08d38022', 0x08d38030), ('FUN_08d3809a', 0x08d380a8), ('CUE while playing FUN_08d38152', 0x08d3818c)):
    put_key(c, TID, KEYS['other id']); put_key(c, INFO_A, INFOS['usb']); c.poke32(PM_A, 1)
    a = c.call(0x08d37952, (0,), max_steps=80, pr=pr)
    c.poke32(PM_A, 0)
    b = c.call(0x08d37952, (0,), max_steps=80, pr=pr)
    check('%s: a stale slot 0 of the previous track (carried switch) -> SINGLE no CUE point (1), CONTINUE the stock 0' % nm,
          (a, b) == (1, 0), (a, b))
# ------------------------------------------------------------------ CALL through the deck's own queue (the
# XDJ-1000MK2's FUN_09485138 -> FUN_094835a8 / FUN_09483c5c): o8_callstep in the deck task, first thing in
# o8_kstep.  The real queue add FUN_08d3880a (8 wide), the head start FUN_08d38696 stubbed (its 0x7da round trip is the
# stock deck's); o8_keyset, o8_sub's self-press clear, o8_kstep's press clear; the static 'no command of ours' check
if S.get('p8'):
    import pre8 as P
    P8 = S['p8']
    CO = (S.get('carry') or {}).get('co')
    BLINK, INFO = HS['VAR_BLINK'], P.INFO
    KREG_, KFRESH_, KEYS_ = RAM['k8reg'], RAM['k8fresh'], RAM['k8keys']
    BERM = (0x00010300, 3)
    M32 = 0xffffffff
    print('CALL through the deck queue (T4-8)')

    class CRig(Rig):
        """the deck task's view: INFO = Bermuda, BLINK 5000, the cue list (dl) Bermuda's A..H (H a loop), every deck slot
        empty, the queue empty, CKEY = INFO / CRT = BLINK (a fresh tap)"""
        def __init__(self, info=BERM):
            Rig.__init__(self)
            c = self.c
            c.r[15] = 0x0fff0000
            self.key(INFO, info)
            c.poke32(BLINK, 5000)
            for k in range(8):
                self.key(DL + 0x40 * k, BERM)
                c.poke32(DL + 0x40 * k + 8, (k + 1) << 16 | (5 if k == 7 else 4))
                c.poke32(DL + 0x40 * k + 12, 1000 * (k + 1))
            self.key(P8 + P.O_CKEY, info); c.poke32(P8 + P.O_CRT, 5000)
            self.starts = []
            c.stubs[own8.F_QSTART] = lambda cc: self.starts.append(cc.peek32(Q))

        def key(self, a, k, b3=0):
            self.c.poke32(a, k[0] | b3 << 24); self.c.poke32(a + 4, k[1])

        def tidset(self, s, k):
            for i in range(3):
                self.c.wb(TID + 8 * s + i, (k[0] >> 8 * i) & 0xff)
            self.c.poke32(TID + 8 * s + 4, k[1])

        def p(self, off, v=None):
            if v is None:
                return self.c.peek32(P8 + off)
            self.c.poke32(P8 + off, v)

        def step(self):
            for i in range(8, 15):
                self.c.r[i] = 0x5e000000 + i
            self.c.call(L['o8_callstep'], (), max_steps=20000)
            self.kept = all(self.c.r[i] == 0x5e000000 + i for i in range(8, 15)) and self.c.r[15] == 0x0fff0000

        def q(self):
            return [self.c.peek32(Q + 4 * i) for i in range(8)]

        def pads(self):
            return [self.c.peek32(PAD + 4 * k) for k in range(9)], [self.c.peek32(LOOP + 4 * k) for k in range(9)]

    # 1. a CALL of E (cue) / H (a loop) starts at once: pad / loop state 5 / 6, queued at the head, the head started,
    #    CPEND = the slot, CT = BLINK, the bit gone, counted
    for c_, kind in ((4, 5), (7, 6)):
        R = CRig()
        R.p(P.O_CREQ, 1 << c_)
        R.step()
        pd, lp = R.pads()
        check('o8_callstep, CALL %s (%s): pad = loop state %d, queue [%d], the head started once, CPEND %d, CT = BLINK, '
              'CREQ 0, counted; r8..r14 / the stack kept' % ('EH'[c_ == 7], 'a cue' if kind == 5 else 'a loop: +8 bit 0',
                                                             kind, c_ + 1, c_ + 1),
              pd[c_ + 1] == kind and lp[c_ + 1] == kind and R.q() == [c_ + 1] + [0] * 7 and R.starts == [c_ + 1] and
              R.p(P.O_CPEND) == c_ + 1 and R.p(P.O_CT) == 5000 and R.p(P.O_CREQ) == 0 and R.p(P.O_CNSTART) == 1 and
              R.kept, (pd, R.q(), R.starts, R.p(P.O_CPEND)))
    # 2. the queue busy (the deck registering slot 3): E queued behind it, no head start (the deck starts it from its reply)
    R = CRig()
    R.c.poke32(Q, 3); R.c.poke32(PAD + 12, 5)
    R.p(P.O_CREQ, 1 << 4)
    R.step()
    check('o8_callstep, CALL E while the deck registers slot 3: queue [3, 5], no head start, pad 5 = 5, CPEND 5',
          R.q()[:3] == [3, 5, 0] and not R.starts and R.pads()[0][5] == 5 and R.p(P.O_CPEND) == 5, (R.q(), R.starts))
    # 3. two CALLs in one step (D and E): both queued, the head (D) started once, CPEND = the last started (E)
    R = CRig()
    R.p(P.O_CREQ, 1 << 3 | 1 << 4)
    R.step()
    check('o8_callstep, CALL D and E in one step: queue [4, 5], one head start (D), CPEND 5, both bits gone',
          R.q()[:3] == [4, 5, 0] and R.starts == [4] and R.p(P.O_CPEND) == 5 and R.p(P.O_CREQ) == 0, (R.q(), R.starts))
    # 4. dropped (the bit consumed, nothing started, counted): already queued, being registered (5 / 6), its cue list entry
    #    another track's / empty, the tap on another track (CKEY), the request too old (SW_FRAMES)
    for name, setup, keep_q in (
            ('E already queued', lambda R: R.c.poke32(Q, 5), [5]),
            ('E being registered (pad 5)', lambda R: R.c.poke32(PAD + 20, 5), []),
            ('E being registered (pad 6)', lambda R: R.c.poke32(PAD + 20, 6), []),
            ('E\'s cue list entry another track\'s', lambda R: R.key(DL + 0x40 * 4, (0x00010300, 2)), []),
            ('E\'s cue list entry another medium (byte 0)', lambda R: R.key(DL + 0x40 * 4, (0x00010301, 3)), []),
            ('E\'s cue list entry empty (+8 = -1)', lambda R: R.c.poke32(DL + 0x40 * 4 + 8, M32), []),
            ('the tap was on another track (CKEY Disco)', lambda R: R.key(P8 + P.O_CKEY, (0x00010300, 2)), []),
            ('the request older than SW_FRAMES', lambda R: R.c.poke32(P8 + P.O_CRT, 5000 - P.SW_FRAMES), [])):
        R = CRig()
        R.p(P.O_CREQ, 1 << 4)
        setup(R)
        pd0 = R.pads()
        R.step()
        check('o8_callstep, CALL E, %s: dropped - the bit gone, counted, nothing queued / started / written' % name,
              R.p(P.O_CREQ) == 0 and R.p(P.O_CNDROP) == 1 and R.q() == keep_q + [0] * (8 - len(keep_q)) and
              not R.starts and R.pads() == pd0 and R.p(P.O_CPEND) == 0 and R.kept, (hex(R.p(P.O_CREQ)), R.q()))
    # byte 3 of the cue list key is not part of the id (keq)
    R = CRig()
    R.key(DL + 0x40 * 4, BERM, b3=0x77); R.p(P.O_CREQ, 1 << 4)
    R.step()
    check('o8_callstep, CALL E, its cue list key byte 3 differs (not part of the id): started', R.starts == [5])
    # 5. deferred (the bit kept, nothing written): the deck's load check, its load waiting for the engine, its auto-advance
    #    chain (0x0b6c428c 1..3; 0 / 4 rest), REC mode, a full queue
    for name, setup, defer in (
            ('the load check (0x0b6c42c8 3)', lambda R: R.c.poke32(P.LCHK, 3), True),
            ('the load waits for the engine (0x0b6c4284)', lambda R: R.c.poke32(P.LDBUSY, 1), True),
            ('the auto-advance chain 1', lambda R: R.c.poke32(P.AALOAD, 1), True),
            ('the auto-advance chain 2', lambda R: R.c.poke32(P.AALOAD, 2), True),
            ('the auto-advance chain 3', lambda R: R.c.poke32(P.AALOAD, 3), True),
            ('the auto-advance chain at rest (4)', lambda R: R.c.poke32(P.AALOAD, 4), False),
            ('REC mode (0x0b6c42ec 1)', lambda R: R.c.poke32(REC_MODE, 1), True),
            ('REC mode 2 (not recording)', lambda R: R.c.poke32(REC_MODE, 2), False),
            ('a full queue (q[7] set)', lambda R: [R.c.poke32(Q + 4 * i, 1 + i % 3) for i in range(8)], True)):
        R = CRig()
        R.p(P.O_CREQ, 1 << 4)
        setup(R)
        q0, pd0 = R.q(), R.pads()
        R.step()
        if defer:
            ok = R.p(P.O_CREQ) == 1 << 4 and R.q() == q0 and not R.starts and R.pads() == pd0 and R.p(P.O_CNDROP) == 0
        else:
            ok = R.p(P.O_CREQ) == 0 and R.starts == [5]
        check('o8_callstep, CALL E, %s: %s' % (name, 'waits (the bit kept, nothing written)' if defer else 'starts'),
              ok and R.kept, (hex(R.p(P.O_CREQ)), R.q(), R.starts))
    # 6. masked: the request bits are cleared with SR.IMASK 15 (pe_jump sets them from the GUI task), SR back
    R = CRig()
    R.p(P.O_CREQ, 1 << 4 | 1 << 6)
    R.c.sr = 0x40000000
    wl = []
    _w = R.c.write

    def wr(a, n, v, _w=_w, R=R):
        wl.append((R.c.phys(a), getattr(R.c, 'sr', 0) >> 4 & 15))
        _w(a, n, v)
    R.c.write = wr
    R.step()
    um = [hex(a) for a, im in wl if a == P8 + P.O_CREQ and im != 15]
    check('o8_callstep: every CREQ write with SR.IMASK 15 (%d writes), SR back' % sum(a == P8 + P.O_CREQ for a, im in wl),
          not um and R.c.sr == 0x40000000 and R.p(P.O_CREQ) == 0 and any(a == P8 + P.O_CREQ for a, im in wl), um)

    # 7. the registration's end (CPEND = 5, E registered: pad 1 / 2 and track id = INFO, CKEY = INFO): CPEND 0,
    #    counted (CNPRESS = registrations completed), NO press of ours - the k8 key words untouched (a user key pending
    #    there, A fresh, stays: the overwrite race), CO block untouched, the engine's busy byte irrelevant, and
    #    G's request starts in the same step (nothing of ours is pressed in it)
    def preg(R, pad=1, tid=BERM, ct=4990):
        R.p(P.O_CPEND, 5); R.p(P.O_CT, ct)
        R.c.poke32(PAD + 20, pad); R.tidset(5, tid)
    for pad in (1, 2):
        for busy in (0, 0xff):
            R = CRig()
            preg(R, pad)
            R.c.wb(P.BUSY, busy)
            R.p(P.O_CREQ, 1 << 6)
            if CO is not None:
                for o in range(0, 0x100, 4):
                    R.c.poke32(CO + o, 0x7700 + o)
                R.c.poke32(CO + P.CO_SW, 0)            # no switch pending: CO_SW defers a start
            R.c.poke32(KEYS_, 1 << 1); R.c.poke32(KFRESH_, 1); R.c.poke32(KREG_, 0x30)     # the user's A, pending
            co0 = [R.c.peek32(CO + o) for o in range(0, 0x100, 4)] if CO is not None else []
            R.step()
            check('o8_callstep, E registered (pad %d, track id = INFO), busy byte %#x: CPEND 0, counted, no press of ours '
                  '(the user\'s pending A in k8keys / k8reg / k8fresh kept), G\'s request started in the same step, the CO '
                  'block untouched' % (pad, busy),
                  R.c.peek32(KEYS_) == 1 << 1 and R.c.peek32(KREG_) == 0x30 and R.c.peek32(KFRESH_) == 1 and
                  R.p(P.O_CPEND) == 7 and R.p(P.O_CNPRESS) == 1 and R.p(P.O_CREQ) == 0 and R.starts == [7] and
                  R.pads()[0][7] == 5 and
                  ([R.c.peek32(CO + o) for o in range(0, 0x100, 4)] if CO is not None else []) == co0 and R.kept,
                  (hex(R.c.peek32(KEYS_)), R.p(P.O_CPEND), R.starts))
    for name, setup, want in (
            ('still being registered (pad 5)', lambda R: R.c.poke32(PAD + 20, 5), 'wait'),
            ('still being registered (pad 6)', lambda R: R.c.poke32(PAD + 20, 6), 'wait'),
            ('still being registered, the engine free', lambda R: [R.c.poke32(PAD + 20, 5), R.c.wb(P.BUSY, 0)], 'wait'),
            ('its registration failed (pad 0)', lambda R: R.c.poke32(PAD + 20, 0), 'drop'),
            ('pad 3', lambda R: R.c.poke32(PAD + 20, 3), 'drop'),
            ('its track id another track\'s', lambda R: R.tidset(5, (0x00010300, 2)), 'drop'),
            ('its track id another medium', lambda R: R.tidset(5, (0x00010301, 3)), 'drop'),
            ('INFO another track (a load / switch since the tap)', lambda R: R.key(INFO, (0x00010300, 2)), 'drop'),
            ('older than SW_FRAMES', lambda R: R.p(P.O_CT, 5000 - P.SW_FRAMES), 'drop'),
            ('one frame short of SW_FRAMES', lambda R: R.p(P.O_CT, 5001 - P.SW_FRAMES), 'done'),
            ('the engine busy (0x0b310424 0xff)', lambda R: R.c.wb(P.BUSY, 0xff), 'done')):
        R = CRig()
        preg(R)
        R.c.poke32(KEYS_, 0x1234); R.c.poke32(KFRESH_, 0); R.c.poke32(KREG_, 0x31)
        setup(R)
        R.step()
        kw = (R.c.peek32(KEYS_), R.c.peek32(KFRESH_), R.c.peek32(KREG_)) == (0x1234, 0, 0x31)
        if want == 'wait':
            ok = R.p(P.O_CPEND) == 5 and R.p(P.O_CNDROP) == 0 and R.p(P.O_CNPRESS) == 0
        elif want == 'drop':
            ok = R.p(P.O_CPEND) == 0 and R.p(P.O_CNDROP) == 1 and R.p(P.O_CNPRESS) == 0
        else:
            ok = R.p(P.O_CPEND) == 0 and R.p(P.O_CNPRESS) == 1 and R.p(P.O_CNDROP) == 0
        check('o8_callstep, E in flight, %s: %s; the k8 key words untouched' % (
              name, {'wait': 'waits (CPEND kept)', 'drop': 'dropped (counted)', 'done': 'done (CPEND 0, counted)'}[want]),
              ok and kw and R.kept, (R.p(P.O_CPEND), hex(R.c.peek32(KEYS_))))
    # 8. a load during the registration (INFO now Disco, E still pad 5): the press dropped; E's pad emptied when no queue
    #    entry holds it any more (the load cleared the deck's queue: an orphan, the MK2's error path), kept while queued
    for q0, want in (([], 0), ([5], 5), ([2, 5], 5)):
        R = CRig()
        preg(R, pad=5)
        R.c.poke32(LOOP + 20, 5)
        for i, v in enumerate(q0):
            R.c.poke32(Q + 4 * i, v)
        R.key(INFO, (0x00010300, 2))
        R.step()
        check('o8_callstep, a load during E\'s registration (pad 5, queue %s): the press dropped; E\'s pad / loop state %s' % (
              q0, '0 (an orphan, counted)' if want == 0 else 'kept (the deck still holds it queued)'),
              R.p(P.O_CPEND) == 0 and R.c.peek32(PAD + 20) == want and R.c.peek32(LOOP + 20) == want and
              R.p(P.O_CNORPH) == int(want == 0) and R.q()[:len(q0)] == q0, (R.c.peek32(PAD + 20), R.q()))
    # 9. nothing to do: no request, no press due -> nothing read beyond the two words, nothing written
    R = CRig()
    R.c.writes.clear() if hasattr(R.c, 'writes') else None
    nw = len(getattr(R.c, 'writes', []))
    R.step()
    check('o8_callstep, idle (CREQ 0, CPEND 0): returns at once, nothing written', R.kept and
          len(getattr(R.c, 'writes', [])) == nw and not R.starts)

    # 10. through o8_kstep: E's registration ends -> no press at all (the engine jumped on the pair, as the
    #     MK2's single jump op); a user key (A) pending in the k8 words when it ends -> A is the press (the overwrite race:
    #     the deferred press put E there); a press of B while G registers -> press(2), G still in flight (CPEND 7); REC
    #     mode: B records, CPEND 7
    def kst(R, keys=0, fresh=0, reg=0x30, rec=0):
        R.stub(own8.F_PRESS, 'press'); R.stub(own8.F_RELEASE, 'rel'); R.stub(own8.F_REC, 'rec')
        R.stub(own8.F_ISCUE, 'cue', ret=0)
        R.c.poke32(KEYS_, keys); R.c.poke32(KPREV, 0); R.c.poke32(KFRESH, fresh); R.c.poke32(KREG, reg)
        R.c.poke32(REGW, reg); R.c.poke32(REC_MODE, rec); R.c.poke32(CUR, 0)
        stockbits(R.c, KCUR, 0); stockbits(R.c, KOLD, 0)
        R.c.call(L['o8_kstep'], (), max_steps=40000)
        return [(n, a) for n, a, b in R.calls]
    R = CRig()
    preg(R)
    got = kst(R)
    check('o8_kstep: E\'s registration ends -> no press, no release, no record (the MK2: pair, one jump op, nothing else); '
          'CPEND 0', got == [] and R.p(P.O_CPEND) == 0 and R.c.peek32(KEYS_) == 0, got)
    for busy in (0, 0xff):
        R = CRig()
        preg(R)
        R.c.wb(P.BUSY, busy)
        got = kst(R, keys=1 << 1, fresh=1, reg=0x30)
        check('o8_kstep: the user\'s A pending (press_pump\'s o8_keyon after the busy byte cleared, busy now %#x) when E\'s '
              'registration ends -> press(1): the last pad pressed wins, E\'s end does not overwrite it' % busy,
              got == [('press', 1)] and R.p(P.O_CPEND) == 0, got)
    R = CRig()
    R.p(P.O_CPEND, 7); R.p(P.O_CT, 4990); R.c.poke32(PAD + 28, 5)     # G being registered
    got = kst(R, keys=1 << 2, fresh=1, reg=0x31)
    check('o8_kstep: a press of B while G\'s CALL registers -> press(2); G still in flight (CPEND 7: the in-flight marker '
          'ends only at its reply)', got == [('press', 2)] and R.p(P.O_CPEND) == 7, got)
    R = CRig()
    R.p(P.O_CPEND, 7); R.p(P.O_CT, 4990); R.c.poke32(PAD + 28, 5)
    got = kst(R, keys=1 << 2, fresh=1, reg=0x31, rec=1)
    check('o8_kstep: REC mode, B records (FUN_08d39940(2)); G still in flight (CPEND 7)',
          got == [('rec', 2)] and R.p(P.O_CPEND) == 7, got)
    # 11. o8_sub (the cmd 1 builder's entry) leaves CPEND / CNSELF alone (it has no self-press clear), whatever the
    #     slot
    for cp, slot in ((5, 5), (5, 4), (5, 0), (0, 0), (8, 8)):
        R = CRig()
        R.p(P.O_CPEND, cp)
        R.stub(0x08d2fb78, 'b', sp=24)                # the builder's body: its 6 pushes popped
        R.c.call(L['o8_sub'], (slot, 1, 0, 0), max_steps=200)
        check('o8_sub(%d) with CPEND %d: CPEND / CNSELF untouched' % (slot, cp),
              R.p(P.O_CPEND) == cp and R.p(P.O_CNSELF) == 0, (R.p(P.O_CPEND), R.p(P.O_CNSELF)))
    # 12. there is no o8_keyset, and the k8 key words (k8keys / k8fresh / k8reg) are written only by o8_keyon (the
    #     press_pump key) and o8_kstep (its consume / region release): every pc-relative literal of them in the image is
    #     loaded from inside those two (no deck-task press of ours can overwrite a pending user key)
    kw_lits = {}
    rng = {'o8_keyon': (L['o8_keyon'], L['kx_bits']), 'o8_kstep': (L['o8_kstep'], L['o8_callstep'])}
    for a in range(S['code_base'], S['rod_base'], 2):
        op = u16(a_out, a)
        if op >> 12 != 0xd:
            continue
        v = u32(a_out, (a & ~3) + 4 + (op & 0xff) * 4) & 0x1fffffff
        if v in (KEYS_, KFRESH_, KREG_):
            own = [k for k, (lo_, hi_) in rng.items() if lo_ <= a < hi_]
            kw_lits.setdefault(own[0] if own else hex(a), set()).add(hex(v))
    check('o8_keyset gone; the k8 key words loaded only in o8_keyon / o8_kstep (%s)' % {k: sorted(v) for k, v in
          kw_lits.items()}, 'o8_keyset' not in L and set(kw_lits) <= {'o8_keyon', 'o8_kstep'} and
          kw_lits.get('o8_keyon') == {hex(KEYS_), hex(KFRESH_), hex(KREG_)}, kw_lits)
    # 13. static: o8_callstep is reached only from o8_kstep (one bsr, no literal word), the deck's registration entries
    #     (queue add / head start) are referred to by o8_callstep only, and no code of ours posts an engine command: in the
    #     shim area no literal is the mailbox send, the retired MARK, the deck's 0x16 / 0x17 builder, its poster or the
    #     processor poster, and get_mpf only in init_shim (the boot pool)
    lo, hi = S['shim_base'], S['rod_base']
    labs = sorted((v, k) for k, v in L.items())

    def owner(a):
        best = None
        for v, k in labs:
            if v <= a and not k.startswith(('L_', '.')):
                best = k
        return best
    FORBID = {0x08e0136c: 'snd_mbx', 0x50380000: 'MARK', 0x08d2f142: 'the 0x16/0x17 builder', 0x08d2eaba: 'the deck poster',
              0x08d30c60: 'the processor poster', 0x08d30d22: 'FUN_08d30d22 (0x7da)', 0x08d37c3a: 'FUN_08d37c3a'}
    seen, bad = {}, []
    for a in range(lo, hi, 2):
        op = u16(a_out, a)
        if op >> 12 == 0xd:
            la = (a & ~3) + 4 + (op & 0xff) * 4
            if not lo <= la < hi + 0x400:
                continue
            v = u32(a_out, la)
            if v in FORBID:
                bad.append((hex(a), FORBID[v]))
            if v in (own8.F_QADD, own8.F_QSTART, 0x08e02ff8):
                seen.setdefault(v, set()).add(owner(a))
    callers = [hex(a) for a in range(lo, hi, 2) if u16(a_out, a) >> 12 == 0xb and br_target(a, u16(a_out, a)) == L['o8_callstep']]
    lit_cs = [hex(B + 4 * i) for i, v in enumerate(W_OUT) if v & 0x1fffffff == L['o8_callstep']]
    ok = (not bad and seen.get(own8.F_QADD) == {'cs_r1'} and seen.get(own8.F_QSTART) == {'cs_hs'} and
          seen.get(0x08e02ff8, {'init_sk'}) <= {'init_sk', 'init_shim', 'init_clr'} and len(callers) == 1 and
          L['o8_kstep'] <= int(callers[0], 16) < L['o8_kstep'] + 40 and not lit_cs)
    check('no engine command of ours: the shim area loads no snd_mbx / MARK / 0x16-0x17 builder / deck or processor poster '
          '(%d forbidden refs), get_mpf only at boot (%s), the queue add / head start only in o8_callstep (%s / %s), '
          'o8_callstep only bsr\'d from o8_kstep\'s head (%s), no literal of it (%s)' % (
              len(bad), seen.get(0x08e02ff8), seen.get(own8.F_QADD), seen.get(own8.F_QSTART), callers, lit_cs),
          ok, bad[:4])
    # the same over hc4's code (0x080fa000 .. CODE_USED_END): its only engine post, eng_jump's
    # 0x16 / 0x17 (ej_post -> the deck poster), is zero-filled with eng_jump's body; nothing in the cave loads a FORBID word
    hlo, hhi = 0x080fa000, HS['CODE_USED_END']
    bad = []
    for a in range(hlo, hhi, 2):
        op = u16(a_out, a)
        if op >> 12 == 0xd:
            la = (a & ~3) + 4 + (op & 0xff) * 4
            if hlo <= la < hhi and u32(a_out, la) in FORBID:
                bad.append((hex(a), FORBID[u32(a_out, la)]))
    hw = [hex(hlo + 4 * i) for i in range((hhi - hlo) // 4) if u32(a_out, hlo + 4 * i) in FORBID]
    check('no engine command from hc4\'s cave %#x..%#x: no load of a snd_mbx / MARK / 0x16-0x17 builder / deck or processor '
          'poster word, no such word in it (T5-16: ej_post zero) %s %s' % (hlo, hhi, bad[:4], hw[:4]), not bad and not hw)


    # ------------------------------------------------------------------ more CALL cases
    print('T4-8b: CALLs in flight (CFLY / RK), the real stock reply after a load, the watchdog, the request snapshot, '
          'the switch defer, the slot check, the slip release')
    DISCO = (0x00010300, 2)
    CFLY_, RK_ = P8 + P.O_CFLY, P8 + P.O_CRK
    ST_ = RAM['st']
    PST_ = own8.PSTATE

    def rkget(R, s):
        return (R.c.peek32(RK_ + 8 * (s - 1)), R.c.peek32(RK_ + 8 * (s - 1) + 4))

    def fly(R, s, pad, tid=BERM, rk=BERM, q0=()):
        R.p(P.O_CFLY, R.p(P.O_CFLY) | 1 << (s - 1)); R.key(RK_ + 8 * (s - 1), rk)
        R.c.poke32(PAD + 4 * s, pad); R.c.poke32(LOOP + 4 * s, pad); R.tidset(s, tid)
        for i, v in enumerate(q0):
            R.c.poke32(Q + 4 * i, v)
        if q0:                                       # the watchdog has seen this head just now
            R.p(P.O_CQH, q0[0]); R.p(P.O_CQT, 5000)
        R.p(P.O_CQS, 5000)                           # its last step: now (no gap)

    # 15. a start marks the CALL in flight: CFLY bit s - 1, RK[s] = INFO's key (both words)
    R = CRig()
    R.p(P.O_CREQ, 1 << 4)
    R.step()
    check('T4-8b: CALL E started -> CFLY bit 4, RK[5] = INFO\'s key, the head started, CPEND 5',
          R.p(P.O_CFLY) == 1 << 4 and rkget(R, 5) == BERM and R.starts == [5] and R.p(P.O_CPEND) == 5 and R.kept,
          (hex(R.p(P.O_CFLY)), rkget(R, 5), R.starts))
    # 16. (A) the end of a CALL in flight, every deck state
    for name, pad, tid, info, q0, want, cnt_ in (
            ('registered for its track (pad 1, id = RK)', 1, BERM, BERM, (), 1, None),
            ('registered, a loop (pad 2, id = RK)', 2, BERM, BERM, (), 2, None),
            ('ended with another track\'s id (pad 1, id Disco: the reply came after a load)', 1, DISCO, DISCO, (), 0,
             P.O_CNSTALE),
            ('ended with another track\'s id, a loop (pad 2)', 2, DISCO, DISCO, (), 0, P.O_CNSTALE),
            ('ended with an id of another medium (byte 0)', 1, (0x00010301, 3), BERM, (), 0, P.O_CNSTALE),
            ('still queued at the head (pad 5)', 5, BERM, BERM, (5,), 5, None),
            ('still queued behind the deck\'s slot 3 (pad 6)', 6, BERM, BERM, (3, 5), 6, None),
            ('in no queue entry (pad 5: the deck dropped its queue)', 5, BERM, BERM, (), 0, P.O_CNORPH),
            ('in no queue entry (pad 6)', 6, BERM, BERM, (), 0, P.O_CNORPH),
            ('pad 0 (the deck cleared it)', 0, BERM, BERM, (), 0, None),
            ('pad 3 (a loop state, not ours)', 3, BERM, BERM, (), 3, None)):
        R = CRig(info=info)
        fly(R, 5, pad, tid=tid, q0=q0)
        R.step()
        waiting = pad in (5, 6) and 5 in q0
        cn = {o: R.p(o) for o in (P.O_CNSTALE, P.O_CNORPH, P.O_CNERR)}
        ok = (R.c.peek32(PAD + 20) == want and R.c.peek32(LOOP + 20) == (want if want else 0) and
              R.p(P.O_CFLY) == (1 << 4 if waiting else 0) and
              all(v == (1 if o == cnt_ else 0) for o, v in cn.items()) and R.q()[:len(q0)] == list(q0) and R.kept)
        check('T4-8b (A): a CALL of E in flight, %s: pad / loop %d, CFLY bit %s%s' % (
              name, want, 'kept' if waiting else 'cleared', ', counted' if cnt_ else ''),
              ok, (R.c.peek32(PAD + 20), R.c.peek32(LOOP + 20), hex(R.p(P.O_CFLY)), cn, R.q()))
    # 17. a late reply, on the REAL stock reply FUN_08d385b4 (its 1..8 patches, FUN_08d37984 stamping the
    #     track id from INFO, FUN_08d38848 -> o8_qrem): CALL E on Bermuda, then a browse load of Disco before the reply
    #     (FUN_08d3a0ec does not clear the queue) -> the stock non-empty branch takes E's (Bermuda) pair as Disco's: pad 1,
    #     track id Disco, player state 3 - the state pe_jump calls held (pad 1 + id = INFO); the next
    #     o8_callstep step empties it (CNSTALE).  Without the load: kept.  The empty-queue branch (the task's claim):
    #     with the queue cleared (a stop / eject: FUN_08d38744) the stock reply leaves pad 5 alone (it completes only REC
    #     slots: their state 0x0b6c3c84 5 / 6) -> an orphan, emptied (CNORPH); a REC slot (state 5) it does complete
    for name, load, clearq, recst in (('no load', False, False, 0), ('a browse load of Disco before the reply', True, False, 0),
                                      ('the queue cleared before the reply (stop / eject)', False, True, 0),
                                      ('the queue cleared, E\'s REC state 5', False, True, 5)):
        R = CRig()
        R.p(P.O_CREQ, 1 << 4)
        R.step()                                              # E started: pad 5, queue [5], CFLY, RK
        R.tidset(5, BERM)                                     # the head start's own stamp (FUN_08d38696 -> FUN_08d37984)
        R.c.poke32(PST_, 5)
        if load:
            R.key(INFO, DISCO)
        if clearq:
            R.c.poke32(Q, 0)
        R.c.poke32(ST_ + 20, recst)
        R.c.call(0x08d385b4, (), max_steps=6000)              # the stock reply, real code
        st_pad, st_tid, st_q, st_ps = R.c.peek32(PAD + 20), R.tid(5) if hasattr(R, 'tid') else None, R.q(), R.c.peek32(PST_)
        st_tid = (R.c.peek32(TID + 40) & 0xffffff, R.c.peek32(TID + 44))
        R.step()
        if clearq and not recst:
            stock_ok = st_pad == 5 and st_q[0] == 0 and st_ps == 5
            ok = stock_ok and R.c.peek32(PAD + 20) == 0 and R.p(P.O_CNORPH) == 1 and R.p(P.O_CFLY) == 0
            what = 'the stock reply leaves pad 5 (the empty-queue branch completes REC slots only) -> an orphan, emptied'
        elif clearq:
            stock_ok = st_pad == 1 and R.c.peek32(ST_ + 20) == 1 and st_ps == 3
            ok = stock_ok and R.c.peek32(PAD + 20) == 1 and R.p(P.O_CFLY) == 0 and R.p(P.O_CNSTALE) == 0
            what = 'the stock empty-queue branch completes the REC slot (pad 1, state 1, player state 3): kept'
        elif load:
            stock_ok = st_pad == 1 and st_tid == (DISCO[0] & 0xffffff, DISCO[1]) and st_q[0] == 0 and st_ps == 3
            ok = (stock_ok and R.c.peek32(PAD + 20) == 0 and R.c.peek32(LOOP + 20) == 0 and R.p(P.O_CNSTALE) == 1 and
                  R.p(P.O_CFLY) == 0 and R.p(P.O_CPEND) == 0)
            what = ('the stock reply stamps Disco on E\'s Bermuda pair (pad 1, player state 3) -> emptied (CNSTALE), '
                    'CPEND dropped')
        else:
            stock_ok = st_pad == 1 and st_tid == (BERM[0] & 0xffffff, BERM[1]) and st_q[0] == 0
            ok = stock_ok and R.c.peek32(PAD + 20) == 1 and R.p(P.O_CNPRESS) == 1 and R.p(P.O_CFLY) == 0
            what = 'pad 1, id Bermuda: kept, the CALL done (CNPRESS)'
        check('T4-8b: CALL E, %s, the real stock reply FUN_08d385b4: %s' % (name, what), ok and R.kept,
              (stock_ok, st_pad, st_tid, st_q[:2], st_ps, R.c.peek32(PAD + 20), R.p(P.O_CNSTALE), R.p(P.O_CNORPH)))
    # 18. (B) the watchdog: E queued at the head, no progress, the deck idle -> SW_FRAMES later the error path (the
    #     deck's own FUN_08d387a8, real code: every queued slot's pad / loop 0, the queue cleared), CFLY 0, CNERR; one
    #     frame short: nothing; a busy deck restarts the clock; progress (another head) restarts it
    def wd(R, blink):
        """the deck task's steps up to BLINK = blink, one every 10 frames (o8_kstep runs many times a frame; a gap of more
        than 24 frames restarts the watchdog's clock)"""
        b = R.c.peek32(BLINK)
        while True:
            b = min(blink, b + 10) if b < blink else blink
            R.c.poke32(BLINK, b); R.step()
            if b >= blink:
                break
    R = CRig()
    fly(R, 5, 5); R.c.poke32(Q, 5); R.c.poke32(Q + 4, 7); R.c.poke32(PAD + 28, 6); R.c.poke32(LOOP + 28, 6)
    wd(R, 5000)
    first = (R.p(P.O_CQH), R.p(P.O_CQT))
    wd(R, 5000 + P.SW_FRAMES - 1)
    mid = (R.q()[:2], R.c.peek32(PAD + 20), R.p(P.O_CNERR))
    wd(R, 5000 + P.SW_FRAMES)
    check('T4-8b (B): E the queue head (G behind it) without progress, the deck idle: first seen (CQH 5, CQT = BLINK), '
          'SW_FRAMES - 1 later nothing, SW_FRAMES later the error path: queue empty, E and G pad / loop 0, CFLY 0, CNERR 1',
          first == (5, 5000) and mid == ([5, 7], 5, 0) and R.q() == [0] * 8 and
          [R.c.peek32(PAD + 20), R.c.peek32(LOOP + 20), R.c.peek32(PAD + 28), R.c.peek32(LOOP + 28)] == [0] * 4 and
          R.p(P.O_CFLY) == 0 and R.p(P.O_CNERR) == 1 and R.p(P.O_CQH) == 0 and R.kept,
          (first, mid, R.q()[:2], R.c.peek32(PAD + 20), R.p(P.O_CNERR)))
    for name, setw, clrw in (('the load check (0x0b6c42c8)', (P.LCHK, 3), (P.LCHK, 0)),
                             ('the load (0x0b6c4284)', (P.LDBUSY, 1), (P.LDBUSY, 0)),
                             ('the auto-advance chain (0x0b6c428c 2)', (P.AALOAD, 2), (P.AALOAD, 0)),
                             ('a LINK reload (0x0b31046c)', (own8.LINKRL, 1), (own8.LINKRL, 0)),
                             ('player state 2 (loading)', (PST_, 2), (PST_, 3)),
                             ('the engine busy (0x0b310424 0xff)', 'busy', 'free')):
        R = CRig()
        fly(R, 5, 5, q0=(5,))
        put = lambda w: (R.c.wb(P.BUSY, 0xff if w == 'busy' else 0) if isinstance(w, str) else R.c.poke32(*w))
        put(setw)
        wd(R, 5000 + P.SW_FRAMES)
        wd(R, 5000 + 2 * P.SW_FRAMES)
        busy_ok = R.q()[0] == 5 and R.c.peek32(PAD + 20) == 5 and R.p(P.O_CNERR) == 0 and R.p(P.O_CQT) == 5000 + 2 * P.SW_FRAMES
        put(clrw)
        wd(R, 5000 + 3 * P.SW_FRAMES - 1)
        idle1 = R.q()[0] == 5 and R.p(P.O_CNERR) == 0
        wd(R, 5000 + 3 * P.SW_FRAMES)
        check('T4-8b (B): %s holds the watchdog (the clock restarts every step: no error path); idle again, SW_FRAMES '
              'later the error path' % name, busy_ok and idle1 and R.q()[0] == 0 and R.p(P.O_CNERR) == 1 and R.kept,
              (busy_ok, idle1, R.q()[:2], R.p(P.O_CNERR), R.p(P.O_CQT)))
    # a gap without steps (o8_kstep not run: player state 2 while loading, say) restarts the clock: no error path at
    # SW_FRAMES, SW_FRAMES of steps later it fires
    R = CRig()
    fly(R, 5, 5, q0=(5,))
    wd(R, 5100)
    R.c.poke32(BLINK, 5000 + P.SW_FRAMES); R.step()                        # 620 frames without a step
    gap_ok = R.q()[0] == 5 and R.p(P.O_CNERR) == 0 and R.p(P.O_CQT) == 5000 + P.SW_FRAMES
    wd(R, 5000 + 2 * P.SW_FRAMES - 10)
    mid_ok = R.q()[0] == 5 and R.p(P.O_CNERR) == 0
    wd(R, 5000 + 2 * P.SW_FRAMES)
    check('T4-8b (B): a gap of more than 24 frames without a step restarts the clock (no error path right after it); '
          'SW_FRAMES of steps later the error path', gap_ok and mid_ok and R.q()[0] == 0 and R.p(P.O_CNERR) == 1,
          (gap_ok, mid_ok, R.q()[:2], R.p(P.O_CNERR), R.p(P.O_CQT)))
    R = CRig()
    fly(R, 5, 5, q0=(3, 5)); R.c.poke32(PAD + 12, 5)
    wd(R, 5000 + P.SW_FRAMES - 10)
    R.c.poke32(Q, 5); R.c.poke32(Q + 4, 0); R.c.poke32(PAD + 12, 1)      # the deck's slot 3 registered: E the head now
    wd(R, 5000 + P.SW_FRAMES)
    check('T4-8b (B): progress (a new head) restarts the clock: no error path at SW_FRAMES after the first head',
          R.q()[0] == 5 and R.p(P.O_CNERR) == 0 and R.p(P.O_CQH) == 5 and R.p(P.O_CQT) == 5000 + P.SW_FRAMES,
          (R.q()[:2], R.p(P.O_CNERR), R.p(P.O_CQH), R.p(P.O_CQT)))
    # 19. (D) cs_take, interrupts masked: r4 = 1 takes every bit at once (CREQ 0, nothing counted); r4 = 0 takes
    #     nothing; still too old / CKEY another track -> all dropped, counted once; the race: the
    #     unmasked look says "too old", a tap of the GUI renews CRT before the masked re-check -> kept (clearing the bits
    #     it had read would be wrong)
    for name, crt, ckey, r4, want_creq, want_r10, want_drop in (
            ('fresh, take', 5000, BERM, 1, 0, 0x30, 0), ('fresh, drop-only', 5000, BERM, 0, 0x30, 0, 0),
            ('too old, take', 5000 - P.SW_FRAMES, BERM, 1, 0, 0, 1), ('too old, drop-only', 5000 - P.SW_FRAMES, BERM, 0, 0, 0, 1),
            ('CKEY Disco (a tap on another track)', 5000, DISCO, 1, 0, 0, 1),
            ('renewed by a tap after the unmasked look (CRT fresh again)', 4990, BERM, 0, 0x30, 0, 0)):
        R = CRig()
        R.p(P.O_CREQ, 0x30); R.p(P.O_CRT, crt); R.key(P8 + P.O_CKEY, ckey)
        R.c.sr = 0x40000000
        wl = []
        _w = R.c.write

        def wr(a, n, v, _w=_w, R=R):
            wl.append((R.c.phys(a), getattr(R.c, 'sr', 0) >> 4 & 15))
            _w(a, n, v)
        R.c.write = wr
        R.c.r[8] = P8; R.c.r[10] = 0x77
        R.c.call(L['cs_take'], (r4,), max_steps=400)
        um = [hex(a) for a, im in wl if im != 15]
        check('T4-8b (D) cs_take, %s: CREQ %#x, r10 %#x, CNDROP %d, every write masked, SR back' % (
              name, want_creq, want_r10, want_drop),
              R.p(P.O_CREQ) == want_creq and R.c.r[10] == want_r10 and R.p(P.O_CNDROP) == want_drop and not um and
              R.c.sr == 0x40000000, (hex(R.p(P.O_CREQ)), hex(R.c.r[10]), R.p(P.O_CNDROP), um))
    # 20. (D) a carried pad's switch pending (CO_SW): a request waits (the bit kept, nothing written); the switch over:
    #     it starts (its tap's track still INFO)
    if CO is not None:
        R = CRig()
        R.p(P.O_CREQ, 1 << 4); R.c.poke32(CO + P.CO_SW, 1)
        pd0 = R.pads()
        R.step()
        w1 = R.p(P.O_CREQ) == 1 << 4 and not R.starts and R.pads() == pd0 and R.q() == [0] * 8 and R.p(P.O_CNDROP) == 0
        R.c.poke32(CO + P.CO_SW, 0)
        R.step()
        check('T4-8b (D): a request while a carried pad\'s switch is pending (CO_SW) waits; the switch over, it starts',
              w1 and R.starts == [5] and R.p(P.O_CREQ) == 0 and R.kept, (w1, R.starts, hex(R.p(P.O_CREQ))))
    # 21. (D) the cue list entry must name the slot (+8 bits 16..23, what the 0x4b4 handler registers): +8 0 (an entry
    #     being rebuilt: o8_dlfill writes +8 last), another slot's number -> dropped, counted; byte 3 set -> started
    for name, w8, want in (('+8 = 0 (being rebuilt)', 0, None), ('+8 names slot 3', 3 << 16 | 4, None),
                           ('+8 names slot 5 + byte 3 0x12', 0x12 << 24 | 5 << 16 | 4, 5),
                           ('+8 names slot 13 (0x0d: bits 16..23 only)', 0x0d << 16 | 4, None)):
        R = CRig()
        R.c.poke32(DL + 0x40 * 4 + 8, w8)
        R.p(P.O_CREQ, 1 << 4)
        pd0 = R.pads()
        R.step()
        if want:
            ok = R.starts == [5] and R.pads()[0][5] == 5
        else:
            ok = not R.starts and R.pads() == pd0 and R.p(P.O_CNDROP) == 1 and R.p(P.O_CFLY) == 0 and R.q() == [0] * 8
        check('T4-8b (D): CALL E, its cue list entry %s: %s' % (name, 'started' if want else 'dropped, counted'),
              ok and R.p(P.O_CREQ) == 0 and R.kept, (R.starts, R.pads()[0][5], R.p(P.O_CNDROP)))
    # 22. (D) the slip release before a head start (the deck's FUN_08d3974a 0x08d398ee.., the MK2's FUN_09485138):
    #     SLIP on (0x0b6c3e7c 1) and a slip action (0x0b6c3e80 != 0) -> 0x0b6c3e84 = 0, FUN_08d2fab0(0, 0, 0, the deck
    #     flag 0x0b6c4274), 0x0b310458 +4 = 1, THEN the head start; not at the head, SLIP off or no slip action -> none
    for name, slon, slst, qbusy, want in (('SLIP on, a slip action', 1, 4, False, True),
                                          ('SLIP on, no slip action', 1, 0, False, False),
                                          ('SLIP off, 0x0b6c3e80 set', 0, 4, False, False),
                                          ('SLIP on, a slip action, E queued behind slot 3', 1, 4, True, False)):
        R = CRig()
        R.c.poke32(own8.SLIPON, slon); R.c.poke32(own8.SLIPON + 4, slst); R.c.poke32(own8.SLIPON + 8, 0x0d)
        R.c.poke32(own8.DFLAG, 0x5a); R.c.poke32(own8.W458 + 4, 0)
        if qbusy:
            R.c.poke32(Q, 3); R.c.poke32(PAD + 12, 5)
        order = []
        R.c.stubs[own8.F_SUB9] = lambda cc: order.append(('sub9', cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
        R.c.stubs[own8.F_QSTART] = lambda cc: order.append(('start', cc.peek32(Q)))
        R.p(P.O_CREQ, 1 << 4)
        R.step()
        if want:
            ok = (order == [('sub9', 0, 0, 0, 0x5a), ('start', 5)] and R.c.peek32(own8.SLIPON + 8) == 0 and
                  R.c.peek32(own8.W458 + 4) == 1)
        else:
            ok = (order == ([] if qbusy else [('start', 5)]) and R.c.peek32(own8.SLIPON + 8) == 0x0d and
                  R.c.peek32(own8.W458 + 4) == 0)
        check('T4-8b (D): CALL E, %s: %s' % (name, 'the slip release (0x0b6c3e84 0, FUN_08d2fab0(0, 0, 0, flag), '
              '0x0b310458 +4 = 1) before the head start' if want else 'no slip release'), ok and R.kept,
              (order, R.c.peek32(own8.SLIPON + 8), R.c.peek32(own8.W458 + 4)))
    # 23. idle: CFLY alone keeps the step running (a CALL in flight with no request and no CPEND is still watched)
    R = CRig()
    fly(R, 5, 1)
    R.step()
    check('T4-8b: CFLY alone (CREQ 0, CPEND 0) runs the step: E\'s end seen (CFLY 0, pad 1 kept)',
          R.p(P.O_CFLY) == 0 and R.c.peek32(PAD + 20) == 1 and R.kept, (hex(R.p(P.O_CFLY)), R.c.peek32(PAD + 20)))

if S.get('p8'):
    # 14. the retired p8 words (ST +0, SLOT +4, HELD +8, PEND +12, LDF +60, the message buffers
    #     +64.. of the old batch, now CKEY / CRT / counters, and +400..) - no code reads or writes the retired ones: every
    #     literal into the p8 block is its base or CPEND's address, and every access through a register holding the base
    #     (until it is overwritten) uses only CREQ +16, REG +20, CPEND +24, CT +28 or `add #64` (the CKEY area)
    P8b = S['p8']
    lits, accs, bad = {}, {}, []
    allowed_d = {P.O_CREQ, P.O_REG, P.O_CPEND, P.O_CT}
    every = sorted(set(range(S['code_base'], S['rod_base'], 2)))
    for a in every:
        op = u16(a_out, a)
        if op >> 12 != 0xd:
            continue
        la = (a & ~3) + 4 + (op & 0xff) * 4
        v = u32(a_out, la) & 0x1fffffff
        if not P8b <= v < P8b + P.SIZE:
            continue
        lits[v - P8b] = lits.get(v - P8b, 0) + 1
        if v != P8b:
            continue
        n = (op >> 8) & 15
        for b in range(a + 2, a + 160, 2):
            o2 = u16(a_out, b)
            if o2 >> 12 == 0x5 and (o2 >> 4) & 15 == n:                    # mov.l @(d,Rn),Rx
                accs.setdefault((o2 & 15) * 4, set()).add(hex(a))
            elif o2 >> 12 == 0x1 and (o2 >> 8) & 15 == n:                  # mov.l Rx,@(d,Rn)
                accs.setdefault((o2 & 15) * 4, set()).add(hex(a))
            elif o2 & 0xf00f in (0x6002, 0x2002) and ((o2 >> 4) & 15 == n if o2 >> 12 == 6 else (o2 >> 8) & 15 == n):
                accs.setdefault(0, set()).add(hex(a))                       # mov.l @Rn,Rx / mov.l Rx,@Rn
            if o2 >> 12 == 0x7 and (o2 >> 8) & 15 == n:                    # add #imm,Rn: the CKEY area from here on
                if o2 & 0xff != P.O_CKEY:
                    bad.append(('add', hex(b), hex(o2)))
                break
            if (o2 >> 12 in (0x6, 0xd, 0xe) and (o2 >> 8) & 15 == n) or o2 in (0x000b, 0x002b):
                break                                                       # Rn overwritten / rts / rte
    bad += [('literal', hex(P8b + o)) for o in lits if o not in (0, P.O_CPEND, P.O_CRK)]     # + RK[]
    bad += [('access', d, sorted(accs[d])[:3]) for d in accs if d not in allowed_d]
    check('retired p8 words (ST / SLOT / HELD / PEND / LDF / the old message buffers): no reader or writer - literals into '
          'the block %s, accesses through the base at %s (allowed CREQ / REG / CPEND / CT, add #64 -> CKEY / CRT)' % (
              {hex(k): v for k, v in sorted(lits.items())}, sorted(accs)), not bad and lits.get(0) and P.O_REG in accs,
          bad[:6])
# ------------------------------------------------------------------ hc4's dead stock-DSP paths
# own8.retire_hc4 (s20): the VAR_P8 gates whose P8=0 branch led into a dead range folded into their P8 branch, the
# HC4_DEAD ranges zero-filled after asserting the reviewed input bytes; nothing may refer to them, the retired RAM words
# have no referrer left.
# + rec_pump's / rec_send's / rs_gate's / the stub's VAR_P8 gates and ui_wrapper's two SLOT* branches folded (8 folds),
# their stock-DSP tails and pool words filled: VAR_P8 (still 1, the 8 hot cues stage's tests read it) and SLOT* have no
# referrer left at all
print('T5-16: hc4\'s dead stock-DSP paths (zero-filled on route B), the retired RAM words, rsvd0')
import hashlib as _hl
from fw import dead_refs as _dead_refs, fall_ins as _fall_ins, phys as _phys
_lab = lambda x: HS[x.partition('+')[0]] + (int(x.partition('+')[2], 16) if x.partition('+')[2] else 0)
_bad = [(hex(lo), la) for lo, hi, la, lb, h, w in own8.HC4_DEAD
        if _lab(la) != lo or _lab(lb) != hi or _hl.sha256(a_in[lo - B:hi - B]).hexdigest()[:16] != h or any(a_out[lo - B:hi - B])]
check('T5-16: the %d hc4 ranges (%d B) = syms retired, their input bytes the reviewed ones (stage-2 labels, SHA-256), all '
      'zero in the output' % (len(own8.HC4_DEAD), sum(hi - lo for lo, hi in own8.hc4_dead_ranges())),
      RETIRED == own8.hc4_dead_ranges() and not _bad, _bad[:4])
_fb = [hex(site) for site, old, nw, w in own8.HC4_FOLDS
       if [u16(a_in, site + 2 * i) for i in range(len(old))] != list(old) or
       [u16(a_out, site + 2 * i) for i in range(len(nw))] != list(nw)]
# 8 folds, each to its pinned label (own8.fold_target: the bra before the last halfword)
_FOLD_WANT = [(0x080fa562, 'rc_slot'), (0x080fa5b4, 'dc_p8post'), (0x080fa6ce, 'rp_pop'), (0x080fa70e, 'rec_send+0x14'),
              (0x080fa7da, 'rs_pop'), (0x080fa992, 'ui_noload'), (0x080fa9fc, 'ui_noextra'), (0x080fad7e, 'sl_lpok')]
_ft = [(s_, own8.fold_target(s_, n_)) for s_, o_, n_, w_ in own8.HC4_FOLDS]
check('T5-16: VAR_P8 / SLOT* gates folded to their P8 branch: %s' % ', '.join(
      '%#x -> %s' % (s_, l_) for s_, l_ in _FOLD_WANT), not _fb and
      sorted(_ft) == sorted((s_, _lab(l_)) for s_, l_ in _FOLD_WANT) and sorted(own8.HC4_FOLD_TO.items()) == _FOLD_WANT,
      (_fb, [(hex(s_), t_ and hex(t_)) for s_, t_ in _ft]))
# the exact halfwords of each fold in the output, pinned here (not taken from own8): the P8
# path's delay-slot instruction / r0 / T as reviewed (rec_cue / del_cue: mov r8,r9; rec_pump / the stub: clrt = T 0 as
# after tst of VAR_P8 = 1; rec_send / rs_gate: mov #1,r0 = VAR_P8's value; ui_wrapper's two: nop)
_FOLD_HW = {0x080fa562: (0xa00a, 0x6983), 0x080fa5b4: (0xa018, 0x6983), 0x080fa6ce: (0xa00e, 0x0008),
            0x080fa70e: (0xa002, 0xe001), 0x080fa7da: (0xe001, 0xa005, 0x0008), 0x080fa992: (0xa01b, 0x0009),
            0x080fa9fc: (0xa003, 0x0009), 0x080fad7e: (0xa005, 0x0008)}
_fh = [hex(s_) for s_, hw_ in _FOLD_HW.items() if tuple(u16(a_out, s_ + 2 * i) for i in range(len(hw_))) != hw_]
check('T5-16c: the 8 folds\' output halfwords are the reviewed ones (%s)' % ', '.join(
      '%#x: %s' % (s_, ' '.join('%04x' % h_ for h_ in hw_)) for s_, hw_ in _FOLD_HW.items()),
      not _fh and sorted(_FOLD_HW) == sorted(s_ for s_, o_, n_, w_ in own8.HC4_FOLDS) and
      all(tuple(n_) == _FOLD_HW[s_] for s_, o_, n_, w_ in own8.HC4_FOLDS), _fh)
# every halfword of hc4's code decoded but the reviewed data words (at their labels and
# values: a 'pool' guess also skipped live instructions); before each range start an unconditional branch + delay slot,
# then only pool words / nop / pad, or another fill (fw.fall_ins: no run-off into a fill)
_dd = {a_: v_ for a_, (l_, v_) in own8.HC4_SCAN_DATA.items()}
_dl = [(hex(a_), l_) for a_, (l_, v_) in own8.HC4_SCAN_DATA.items() if HS[l_] != a_]
_dr = _dead_refs(a_out, own8.hc4_dead_ranges(), own8.HC4_SCAN, data=_dd)
check('T5-16: no aligned word of the image, no pc-relative load / mova, no bra / bsr / bt / bf in hc4\'s code (%s; every '
      'halfword but the %d reviewed data words %s) points into a zero-filled range' % (
          ' '.join('%#x..%#x' % r for r in own8.HC4_SCAN), len(_dd), ' '.join(l_ for a_, (l_, v_) in sorted(
              own8.HC4_SCAN_DATA.items()))), not _dr and not _dl, (_dr[:6], _dl))
_fi = _fall_ins(a_out, own8.hc4_dead_ranges(), own8.HC4_ENTRY, own8.HC4_SCAN, data=_dd)
check('T5-16: no code runs off into a zero-filled range: before each of the %d range starts an unconditional branch + '
      'delay slot (%s) or another fill (%s), then only pool words / nop / pad, no branch into those' % (
          len(own8.HC4_ENTRY), ' '.join('%#x' % st for lo, st, k in own8.HC4_ENTRY if k == 'term'),
          ' '.join('%#x' % st for lo, st, k in own8.HC4_ENTRY if k == 'fill')),
      not _fi and sorted(e[0] for e in own8.HC4_ENTRY) == sorted(lo for lo, hi in own8.hc4_dead_ranges()), _fi[:6])
_words = lambda lo_, hi_: [B + 4 * i for i, v in enumerate(W_OUT) if v < 0xc0000000 and lo_ <= _phys(v) < hi_]
_p8 = _words(HS['VAR_P8'], HS['VAR_P8'] + 4)
_p8rd = [(hex(a), '%04x' % u16(a_out, a + 2)) for a in range(0x080fa000, 0x080fb190, 2) if u16(a_out, a) >> 12 == 0xd and
         (a & ~3) + 4 + (u16(a_out, a) & 0xff) * 4 in _p8]
# (the words that held VAR_P8's address were rp_p8 / rs_p8 / L_p8: none is left)
check('T5-16c: VAR_P8 = 1 (the P8-build marker the 8 hot cues stage\'s tests read) and no reader left: no word of the image '
      'holds its address (rp_p8 / rs_p8 / L_p8 filled), no load of one %s %s' % ([hex(a) for a in _p8], _p8rd),
      u32(a_out, HS['VAR_P8']) == 1 and _p8 == [] and _p8rd == [], _p8rd)
_slot = _words(HS['SLOTCUE'], HS['SLOTCTR'] + 4)
# (the words that held them were ui_wrapper's seed pool words ui_slotcue / ui_slotuse / ui_slotctr: none is left)
check('T5-16c: the LRU\'s SLOTCUE / SLOTUSE / SLOTCTR: no word of the image refers to them (ui_wrapper\'s seed, ui_notauto\'s '
      'stores and their pool words filled) %s' % [hex(a) for a in _slot], _slot == [], [hex(a) for a in _slot])
_ram = {n: _words(HS[n], HS[n] + (0x80 if n.startswith(('TMPL', 'MSG')) else 4))
        for n in ('TMPL16', 'TMPL17', 'MSGBUF', 'VAR_MYREG', 'VAR_DELLET')}
check('T5-16: no word refers to the retired RAM of eng_hook / eng_jump / reg_ack_wrapper / del_send (TMPL16, TMPL17, '
      'MSGBUF, VAR_MYREG, VAR_DELLET)', not any(_ram.values()), {k: [hex(a) for a in v] for k, v in _ram.items() if v})
_rs = RAM['rsvd0']
_rw = _words(_rs, _rs + 4)
check('T5-16 (O8-22): rsvd0 %#x (the old KSLOT, a spare word): no aligned word of the image holds its address %s' % (
      _rs, [hex(a) for a in _rw]), 'kslot' not in RAM and not _rw, [hex(a) for a in _rw])

# ------------------------------------------------------------------ gated hot cues
# own8.gate_routines: o8_garm (the key step's press), o8_gstep (every key step) on the interpreter against their models, through o8_kstep end to end, and mutants (every conditional
# branch of the gate code flipped, every pool word but the FPSCR mask moved): each must fail some case.
GATE = O8.get('gate')
if GATE:
    GST, GSL, GVAR, GENG = GATE['G_STATE'], GATE['G_SLOT'], GATE['VAR_GATE'], GATE['GATE_ENG']
    PSTATE, GPZ, GBUSY = own8.PSTATE, own8.GPAUSE, own8.GBUSY
    # the PLAY latch wrappers g_playA..D are the Tweaks stage GATE CUE's (Combined s15i,
    # tested by Tweaks src/verify_gate.py on this app): here, the four pool words already off their stock handlers in
    # the input and unchanged by own8
    check('gate: the PLAY handler pool words %s wrapped in the input (Tweaks s15i) and kept, GATE_ENG 0 -> 1, VAR_GATE / '
          'G_STATE / G_SLOT 0 as built' % ['%#x' % a for a, o, l in own8.GATE_PLAY_POOLS],
          all(u32(a_in, a) != o and u32(a_out, a) == u32(a_in, a) for a, o, l in own8.GATE_PLAY_POOLS) and
          u32(a_in, GENG) == 0 and u32(a_out, GENG) == 1 and
          [u32(a_out, x) for x in (GVAR, GST, GSL)] == [0, 0, 0])
    PLAYING = lambda st, pz: st in (3, 4, 8) and pz == 0
    # (the module's KEYS / PAD / CUR ... names are reused by later sections: own names here)
    gPAD, gK, gKP, gKF, gKR = RAM['pad'], RAM['k8keys'], RAM['k8prev'], RAM['k8fresh'], RAM['k8reg']
    gRW, gKC, gKO, gREC, gCUR = own8.REGION, own8.F_KCUR, own8.F_KOLD, own8.KREC_MODE, own8.KCURHC

    def garm_model(gh, gsl, var, st, pz, pad, oth, lock, s):
        if gh:
            return (gh, s) if pad in (1, 2) else (0, gsl)
        if not var & 1 or st in (0, 11) or PLAYING(st, pz) or pad not in (1, 2) or oth or lock:
            return gh, gsl
        return 1, s

    def gstep_model(gh, st, pz, keys, busy, lf, v4d0, dfl, gsl, kc=0):
        """-> (r0, G_STATE after, calls, 0x0b6c4270 written or None)"""
        if gh == 0:
            return 0, 0, [], None
        if gh == 3:                                     # latched by PLAY: the normal step; 0 once PLAY is up
            return 0, (3 if kc & 4 else 0), [], None
        if st in (0, 11):
            return 0, 0, [], None
        if gh == 1 and PLAYING(st, pz):
            gh = 2
        elif gh == 2 and not PLAYING(st, pz):
            return 0, 0, [], None
        if keys >> 1:
            return 0, gh, [], None
        if busy == 0xff:
            return 1, gh, [], None
        return 1, 0, [('stop', None, None), ('cmd3', gsl, 1)], (v4d0 if lf == 1 else None)

    G270, G283, GLF, G4D0 = own8.G270, own8.G283, own8.GLOOPF, own8.G4D0
    STATES = [0, 2, 3, 4, 5, 6, 7, 8, 9, 11]

    def gate_cases(img, n=600, seed=13):
        """the model cases on image img; returns the first few mismatches"""
        rnd = random.Random(seed)
        bad = []
        for i in range(n):
            # o8_garm
            c = CPU(bytearray(img)); calls = []

            def stb(a, name, ret, c=c, calls=calls):
                def f(cc, name=name, ret=ret):
                    calls.append((name, cc.r[4]))
                    cc.r[0] = ret
                c.stubs[a] = f
            gh, gsl, var = rnd.choice([0, 0, 0, 1, 2]), rnd.randrange(1, 9), rnd.choice([0, 1, 1, 1])
            st, pz, s = rnd.choice(STATES), rnd.choice([0, 0, 1]), rnd.randrange(1, 9)
            pad, oth, lock = rnd.choice([1, 1, 1, 0, 2, 2, 3, 5, 6, 0xffffffff]), rnd.choice([0, 0, 0, 1]), rnd.choice([0, 0, 0, 1])
            stb(own8.F_OTHERTRK, 'oth', oth); stb(own8.F_CUELOCK, 'lock', lock)
            c.poke32(GST, gh); c.poke32(GSL, gsl); c.poke32(GVAR, var); c.poke32(PSTATE, st); c.wb(GPZ, pz)
            for k in range(9):
                c.poke32(gPAD + 4 * k, pad if k == s else rnd.choice([0, 1, 2]))
            for r_ in range(8, 15):
                c.r[r_] = 0x5000 + r_
            c.r[8] = s
            try:
                c.call(L['o8_garm'], (), max_steps=400)
                got = (c.peek32(GST), c.peek32(GSL))
                keep = all(c.r[r_] == (s if r_ == 8 else 0x5000 + r_) for r_ in range(8, 15))
            except Exception as e:
                got, keep = repr(e)[:60], False
            want = garm_model(gh, gsl, var, st, pz, pad, oth, lock, s)
            othc = [x for x in calls if x[0] == 'oth']
            if got != want or not keep or any(a != s for n_, a in othc):
                bad.append(('garm', gh, gsl, var, st, pz, pad, oth, lock, s, got, want, keep))
            # o8_gstep
            c = CPU(bytearray(img)); calls = []

            def stb2(a, name, c=c, calls=calls):
                def f(cc, name=name):
                    calls.append((name, cc.r[4] if name == 'cmd3' else None, cc.r[5] if name == 'cmd3' else None))
                    if name == 'cmd3':
                        calls.append(('r6', cc.r[6], None))
                    cc.r[0] = 0
                c.stubs[a] = f
            stb2(own8.F_BACKSTOP, 'stop'); stb2(own8.F_CMD3, 'cmd3')
            gh, st, pz = rnd.choice([0, 1, 1, 2, 2, 3]), rnd.choice(STATES), rnd.choice([0, 0, 1])
            keys = rnd.choice([0, 0, 0, 1, 2, 1 << rnd.randrange(1, 9), 0x1fe])
            kcg = rnd.choice([0, 4, 0xfb, 0xff])
            busy, lf = rnd.choice([0, 0, 0xff, 1]), rnd.choice([0, 1, 1, 2])
            v4d0, dfl, gsl = rnd.randrange(1, 1 << 20), rnd.randrange(1, 1 << 16), rnd.randrange(1, 9)
            c.poke32(GST, gh); c.poke32(GSL, gsl); c.poke32(PSTATE, st); c.wb(GPZ, pz); c.wb(GBUSY, busy)
            c.poke32(GLF, lf); c.poke32(G4D0, v4d0); c.poke32(own8.DFLAG, dfl); c.poke32(G270, 0x1234); c.wb(G283, 0x77)
            c.wb(own8.F_KCUR + 0x23, kcg)
            for r_ in range(8, 15):
                c.r[r_] = 0x6000 + r_
            c.r[10] = keys
            try:
                r0 = c.call(L['o8_gstep'], (), max_steps=400)
                keep = all(c.r[r_] == (keys if r_ == 10 else 0x6000 + r_) for r_ in range(8, 15))
                got = (r0, c.peek32(GST), [x for x in calls if x[0] != 'r6'],
                       c.peek32(G270) if c.peek32(G270) != 0x1234 else None)
                r6 = [x[1] for x in calls if x[0] == 'r6']
                b283 = c.rb(G283)
            except Exception as e:
                got, keep, r6, b283 = repr(e)[:60], False, [], None
            want = gstep_model(gh, st, pz, keys, busy, lf, v4d0, dfl, gsl, kcg)
            if got != want or not keep or (want[2] and (r6 != [dfl] or b283 != 0)) or (not want[2] and b283 != 0x77):
                bad.append(('gstep', gh, st, pz, keys, busy, lf, gsl, got, want, keep, r6, b283))
        return bad

    _gb = gate_cases(a_out)
    check('gate: o8_garm / o8_gstep against their models (600 random states each: G_STATE, GATE, '
          'player state, pause byte, pad states, other-track / CUE lock, keys, engine busy, loop flag; r8..r14 kept)',
          not _gb, _gb[:3])

    # end to end through o8_kstep (one rig, the deck's words kept between steps): paused, GATE on, A pressed -> the stock
    # press(1) + G_STATE 1; the engine plays -> 2; A let go as B (a cue) goes down -> press(2) (the stock rules: a key
    # under a held higher one presses nothing), the return point B; B released -> no release call, the back-cue to B;
    # engine busy at the release -> waits a step, then the back-cue
    def e2e(seq, gate_on=1, loops=()):
        R_ = Rig(); c = R_.c
        R_.stub(own8.F_PRESS, 'press'); R_.stub(own8.F_RELEASE, 'rel'); R_.stub(own8.F_REC, 'rec')
        R_.stub(own8.F_ISCUE, 'cue', ret=1); R_.stub(own8.F_OTHERTRK, 'oth', ret=0); R_.stub(own8.F_CUELOCK, 'lock', ret=0)
        R_.stub(own8.F_BACKSTOP, 'stop'); R_.stub(own8.F_CMD3, 'cmd3')
        c.poke32(GVAR, gate_on); c.poke32(GST, 0); c.poke32(gREC, 0); c.poke32(gCUR, 0); c.wb(GPZ, 0)
        for k in range(9):
            c.poke32(gPAD + 4 * k, (2 if k in loops else 1) if k else 0)
        prev, log = 0, []
        for keys, st, busy in seq:
            R_.calls.clear()
            c.poke32(gK, keys); c.poke32(gKP, prev); c.poke32(gKF, 0); c.poke32(gKR, 0x30); c.poke32(gRW, 0x30)
            stockbits(c, gKC, 0); stockbits(c, gKO, 0)
            c.poke32(PSTATE, st); c.wb(GBUSY, busy)
            c.call(L['o8_kstep'], (), max_steps=40000)
            log.append(([(n, a, b) if n == 'cmd3' else (n,) if n == 'stop' else (n, a) for n, a, b in R_.calls
                         if n in ('press', 'rel', 'stop', 'cmd3')], c.peek32(GST), c.peek32(GSL)))
            for n, a, b in R_.calls:
                if n == 'press':
                    c.poke32(gCUR, a)
            prev = keys
        return log
    A_, B_, E_ = 1 << 1, 1 << 2, 1 << 5
    lg = e2e([(A_, 5, 0), (A_, 3, 0), (A_ | B_, 3, 0), (B_, 3, 0), (0, 3, 0)])
    check('gate e2e: paused, A held -> press(1), session 1; playing -> 2; B under A -> nothing; A up, B held -> press(2), '
          'return point B; all up -> the back-cue to B (stop, cmd 3 (2, 1)), no stock release %s' % lg,
          lg == [([('press', 1)], 1, 1), ([], 2, 1), ([], 2, 1), ([('press', 2)], 2, 2),
                 ([('stop',), ('cmd3', 2, 1)], 0, 2)])
    lg = e2e([(E_, 5, 0), (E_, 3, 0), (0, 3, 0xff), (0, 3, 0)])
    check('gate e2e: E (slot 5) held from pause, released while the engine is busy -> waits, then the back-cue to 5 %s' % lg,
          lg == [([('press', 5)], 1, 5), ([], 2, 5), ([], 2, 5), ([('stop',), ('cmd3', 5, 1)], 0, 5)])
    lg = e2e([(A_, 3, 0), (0, 3, 0)])
    check('gate e2e: playing, A pressed and released -> the normal hot cue (press, stock release), no session %s' % lg,
          lg == [([('press', 1)], 0, 0), ([('rel', 1)], 0, 0)])
    lg = e2e([(A_, 5, 0), (0, 5, 0)], gate_on=0)
    check('gate e2e: GATE off, paused, A pressed and released -> stock (press, release), no session %s' % lg,
          lg == [([('press', 1)], 0, 0), ([('rel', 1)], 0, 0)])
    lg = e2e([(A_, 5, 0), (A_, 3, 0), (A_, 5, 0), (0, 5, 0)])
    check('gate e2e: the deck stops while A is held (CUE / the end) -> session over, the release is stock %s' % lg,
          lg == [([('press', 1)], 1, 1), ([], 2, 1), ([], 0, 1), ([('rel', 1)], 0, 1)])

    # gated hot loops: B a loop cue (pad state 2): held from pause -> the stock press (its loop plays), a
    # session; released -> the same back-cue to B (stop, cmd 3 (2, 1): back to the loop's start, the loop kept)
    lg = e2e([(B_, 5, 0), (B_, 4, 0), (0, 4, 0)], loops=(2,))
    check('gate e2e: hot loop B (pad state 2) held from pause -> press(2), session; looping -> 2; released -> the '
          'back-cue to B %s' % lg,
          lg == [([('press', 2)], 1, 2), ([], 2, 2), ([('stop',), ('cmd3', 2, 1)], 0, 2)])
    lg = e2e([(A_, 5, 0), (A_, 3, 0), (B_, 4, 0), (0, 4, 0)], loops=(2,))
    check('gate e2e: in a session from A, A up as loop B goes down -> press(2), the return point moves to B; all up -> '
          'the back-cue to B %s' % lg,
          lg == [([('press', 1)], 1, 1), ([], 2, 1), ([('press', 2)], 2, 2), ([('stop',), ('cmd3', 2, 1)], 0, 2)])

    # mutants: every conditional branch of the gate code flipped (bt <-> bf, bt/s <-> bf/s), every pool word but the
    # FPSCR mask moved by 4: the model cases must catch each
    lo_g, hi_g = L['o8_garm'], L['L_gkcur'] + 4
    muts = []
    for a in range(lo_g, L['L_gst'], 2):
        op = u16(a_out, a)
        if op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
            muts.append((a, 2, op ^ 0x0200, 'branch %#x' % a))
    for a in range(lo_g, L['L_gst'] - 2, 2):            # the pad-state window 1..2 (loops gated): its bound 0 / 2
        if u16(a_out, a) == 0xe201 and u16(a_out, a + 2) == 0x3026:
            muts += [(a, 2, 0xe200, 'pad bound 0 @%#x' % a), (a, 2, 0xe202, 'pad bound 2 @%#x' % a)]
    for lab in ('L_gst', 'L_gslot', 'L_gvar', 'L_gpad', 'L_gps', 'L_gpz', 'L_gothr', 'L_glock', 'L_gbusy', 'L_glf',
                'L_g4d0', 'L_g270', 'L_g283', 'L_gstop', 'L_gdfl', 'L_gcmd3', 'L_gkcur'):
        muts.append((L[lab], 4, u32(a_out, L[lab]) + 4, lab))
    alive = []
    for a, n, v, name in muts:
        m = bytearray(a_out)
        m[a - B:a - B + n] = v.to_bytes(n, 'little')
        if not gate_cases(m, n=250, seed=21):
            alive.append(name)
    check('gate mutants: %d (%d branches flipped or pad bounds moved, %d pool words moved) all caught %s' % (
          len(muts), sum(1 for m in muts if m[1] == 2), sum(1 for m in muts if m[1] == 4), alive), not alive, alive)

# the builder's deck-slot pass pool word is verify_list8.py's V10 (l8_pass with MK2CORE_LIST8=1).
print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
