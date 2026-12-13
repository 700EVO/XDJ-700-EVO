"""verify_keyshift_dsp.py <stage 2 input app> <stage 2 app> [<stage 2 syms.json>]

Checks KEY SHIFT stage 2 (build_keyshift_dsp.py's output) against its input - a 700-engine build (input = the stage 1
app) or an 8 Hot Cue Preload build (input = the finished route B app; the DSP program at its dsp_base, ks_blk in the
zero run after stage 1's area, the writer / lock / semaphore of the XDJ-1000MK2 engine's twin; all read from the syms):
1. the diff: only the DSP program gap (our code), the seven changed DSP sites, the deck block writer's literal, VARS2 + 8
   and the appended MAIN area differ;
2. the DSP sites: the stock instructions in the input, ours in the output (the emulator's decoder, lib/bin/c6xdis_raw);
   the whole DDR program decoded: both calls of the block puller (one in each master tempo routine) go to ks_pull, no
   direct branch / call to the puller is left; every instruction of our DSP code decoded: no B14, every direct branch /
   call inside our code;
3. the run-time data (RS, KS_WORD, the state) inside the 0xff padding of the program's L2 image, below the stack fill;
4. ks_blk on the SH-4 interpreter: the stock writer gets ks_blk's copy of the 8 deck words (MASTER TEMPO, word 1 bit 30,
   forced on in it while a shift is set with MASTER TEMPO off; the deck's own block untouched; SPEED kept in VARS2 + 12);
   a host-port write only when the word changed: the semaphore taken, HPIA = KS_WORD, HPID = 'KS' << 16 | forced << 8 |
   shift, the in-use flag cleared, the semaphore given back; callee-saved registers kept;
5. the resampler bookkeeping on the host (tests/ks_dsp_test.c, when a C compiler is there).
"""
import os, re, sys, json, struct, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('C6XDIS', os.path.join(HERE, '..', '..', 'lib', 'bin', 'c6xdis_raw'))   # (lib/bin, built from source)
import c6x
from sh4emu import CPU

B = 0x08000000
DDR_LEN, DSP = 0x5f4c0, 0xc0000000
PULLER = 0xc001cbf4
PULL_CALLS = (0xc0008d64, 0xc0008728)          # the block puller's two calls (master tempo routines 0xc00088f4 / 0xc0008524)
L2_LOAD = 0x11801da0
L2PAD = (0x11804d80, 0x11804f00)
HPIA_P, HPID_P = 0xb8040000 & 0x1fffffff, 0xb80c0000 & 0x1fffffff
WORD0 = 0x4b530000

A = bytearray(open(sys.argv[1], 'rb').read())
O = bytearray(open(sys.argv[2], 'rb').read())
S = json.load(open(sys.argv[3] if len(sys.argv) > 3 else sys.argv[2] + '.syms.json'))
D, M2 = S['DSP'], S['MAIN2']
DDR_BLOB, L2_BLOB = D.get('DDR_BLOB', 0x0800e770), D.get('L2_BLOB', 0x08001010)
BLK_PREV, HPI_ACQ = M2.get('BLK_PREV', 0x08bf3720), M2.get('HPI_ACQ', 0x08bf2a48)
HPI_SEM, HPI_REL = M2.get('HPI_SEM', 0x09d28cb0), M2.get('HPI_REL', 0x08e04aa0)
PRELOAD = bool(M2.get('preload'))
print('target:', '8 Hot Cue Preload (DSP program at %#x, writer %#x)' % (L2_BLOB - 0x10, BLK_PREV) if PRELOAD else
      '700 engine')
n_ok = n_bad = 0


def check(cond, what):
    global n_ok, n_bad
    if cond:
        n_ok += 1
    else:
        n_bad += 1
        print('  FAIL', what)


u32 = lambda buf, a: struct.unpack_from('<I', buf, a - B)[0]
dsp_off = lambda a: DDR_BLOB + (a - DSP)

# ---------------------------------------------------------------- 1 the diff
print('[1] the diff')
allowed = set()
g0 = D['GAP'][0]
allowed.update(range(dsp_off(g0) - B, dsp_off(g0) - B + D['code_len']))
for s in D['sites']:
    allowed.update(range(dsp_off(s) - B, dsp_off(s) - B + 4))
allowed.update(range(M2['BLK_LIT'] - B, M2['BLK_LIT'] - B + 4))
allowed.update(range(M2['LAST'] - B, M2['LAST'] - B + 4))
if PRELOAD:
    allowed.update(range(M2['area'] - B, M2['area'] - B + M2['len']))
    check(len(O) == len(A), 'same length (ks_blk inside the image)')
    check(all(b == 0 for b in A[M2['area'] - B:L2_BLOB - 0x10 - B]), 'the MAIN area was in the zero run below the DSP program')
    check(M2['area'] + M2['len'] <= L2_BLOB - 0x10, 'the MAIN area ends below the DSP program (cleared after the upload)')
else:
    check(len(O) >= len(A), 'output not shorter')
diff = [i for i in range(len(A)) if A[i] != O[i] and i not in allowed]
check(not diff, '%d bytes changed outside the declared places: %s' % (len(diff), [hex(B + i) for i in diff[:8]]))
if not PRELOAD:
    check(all(b == 0 for b in O[len(A):M2['area'] - B]), 'alignment padding before the MAIN area is zero')
    check(M2['area'] + M2['len'] == B + len(O), 'the MAIN area ends the image')
check(u32(A, M2['BLK_LIT']) == BLK_PREV and u32(O, M2['BLK_LIT']) == M2['ks_blk'], 'deck block writer literal -> ks_blk')
check(u32(A, M2['LAST']) == 0 and u32(O, M2['LAST']) == WORD0, 'the last word sent starts as the shift-0 word')
gap_end = dsp_off(D['GAP'][1]) - B
check(all(b == 0xff for b in O[dsp_off(g0) - B + D['code_len']:gap_end]), 'the rest of the DSP gap stays 0xff')
check(all(b == 0xff for b in A[dsp_off(g0) - B:gap_end]), 'the input gap was free')

# ---------------------------------------------------------------- 2 the DSP sites and our code
print('[2] the DSP sites and code')
H = D['hooks']
ba = c6x.Blob(A[DDR_BLOB - B:DDR_BLOB - B + DDR_LEN], DSP)
bo = c6x.Blob(O[DDR_BLOB - B:DDR_BLOB - B + DDR_LEN], DSP)
ta = c6x.Dis(ba).decode(D['sites'])
to = c6x.Dis(bo).decode(D['sites'])
want_a = ['b .S1 0xc001cbf4', 'ldw .D2T2 *+b14(316),b6', 'callp .S2 0xc001cb80,b3', '[!b0] mvk .S1 -21136,a6',
          'mvkh .S1 293732352,a6', 'mvk .S1 -21136,a3', 'mvkh .S1 293732352,a3', 'b .S1 0xc001cbf4']
want_o = ['b .S1 0x%08x' % H['ks_pull'], 'callp .S2 0x%08x,b3' % H['ks_speed_thunk'], 'callp .S2 0xc001cb80,b3',
          '[!b0] mvk .S1 %d,a6' % c6x.sx16(D['RS']), 'mvkh .S1 %d,a6' % (D['RS'] & 0xffff0000),
          'mvk .S1 %d,a3' % c6x.sx16(D['RS']), 'mvkh .S1 %d,a3' % (D['RS'] & 0xffff0000), 'b .S1 0x%08x' % H['ks_pull']]
check(len(D['sites']) == len(want_a) and D['sites'][0] == PULL_CALLS[0] and D['sites'][-1] == PULL_CALLS[1],
      'the sites (both puller calls among them): %s' % [hex(a) for a in D['sites']])
for s, wa, wo in zip(D['sites'], want_a, want_o):
    check(ta[s] == wa, 'input %#x: %r, want %r' % (s, ta[s], wa))
    check(to[s] == wo, 'output %#x: %r, want %r' % (s, to[s], wo))
# the whole DDR program: the puller's direct callers in the input are exactly the two hooked calls; in the output
# none is left and those two go to ks_pull (RS is filled only by ks_pull: a call around it plays stale frames)
code_lo, code_hi = g0, H['__ks_end']


def direct_targets(blob, target):
    every = blob.insn_addrs(DSP, DSP + DDR_LEN)
    txt = c6x.Dis(blob).decode(every)
    hit = []
    for a, t in txt.items():
        m = re.search(r'\b(?:b|bnop|callp) \.S[12]X? (0x[0-9a-f]+)', t)
        if m and int(m.group(1), 16) == target and not code_lo <= a < code_hi:
            hit.append(a)
    return sorted(hit)


calls_a = direct_targets(ba, PULLER)
check(calls_a == sorted(PULL_CALLS), 'input: the puller called from %s, want %s' % (
    [hex(a) for a in calls_a], [hex(a) for a in sorted(PULL_CALLS)]))
calls_o = direct_targets(bo, PULLER)
check(not calls_o, 'output: no call to the puller around ks_pull: %s' % [hex(a) for a in calls_o])
via = direct_targets(bo, H['ks_pull'])
check(via == sorted(PULL_CALLS), 'output: ks_pull called from %s, want %s' % (
    [hex(a) for a in via], [hex(a) for a in sorted(PULL_CALLS)]))
# the code (ks_pull, ks_speed, the thunk; the constants follow it): every instruction
addrs, a = [], code_lo
while a < H['ks_speed_thunk'] + 0x20:
    addrs.append(a)
    a = bo.next_insn(a)
txt = c6x.Dis(bo).decode(addrs)
bad14 = [(hex(a), t) for a, t in txt.items() if re.search(r'\bb14\b', t)]
check(not bad14, 'no B14 in our DSP code: %s' % bad14[:3])
outside = []
for a, t in txt.items():
    m = re.search(r'\b(?:b|bnop|callp) \.S[12]X? (0x[0-9a-f]+)', t)
    if m and not (code_lo <= int(m.group(1), 16) < code_hi):
        outside.append((hex(a), t))
check(not outside, 'every direct branch / call inside our code: %s' % outside[:3])
check(len(addrs) > 300, '%d instructions decoded' % len(addrs))
th = c6x.Dis(bo).decode([H['ks_speed_thunk'] + 4 * i for i in range(7)])
check(th[H['ks_speed_thunk'] + 4] == 'callp .S2 0x%08x,b3' % H['ks_speed'], 'the thunk calls ks_speed: %r' % th)

# ---------------------------------------------------------------- 3 the run-time data
print('[3] the L2 run-time data')
p0 = L2_BLOB + (L2PAD[0] - L2_LOAD) - B
n = L2PAD[1] - L2PAD[0]
check(O[p0:p0 + n] == b'\xff' * n, 'the L2 padding is 0xff in the image (written only at run time)')
check(O[p0 + n:p0 + n + 4] == bytes.fromhex('efbeadde'), 'the stack fill follows the padding')
for name, lo, hi in (('RS', D['RS'], D['RS'] + 40 * 8), ('KS_WORD', D['KS_WORD'], D['KS_WORD'] + 4),
                     ('state', D['ST'], D['ST_END'])):
    check(L2PAD[0] <= lo < hi <= L2PAD[1], '%s %#x..%#x inside the padding' % (name, lo, hi))
check(D['RS'] + 320 <= D['KS_WORD'] < D['ST'], 'RS, KS_WORD, the state do not overlap')
check(D['RS'] % 8 == 0, 'RS 8-byte aligned (lddw)')

# ---------------------------------------------------------------- 4 ks_blk
print('[4] ks_blk')
VARS = S['VARS'] if isinstance(S['VARS'], int) else int(S['VARS'], 16)
SHIFT = VARS + S['V']['SHIFT']


BLKADDR = 0x0b6c515c                       # the 700 engine's deck block (gdb); any RAM will do
COPY = M2.get('copy')
V2SPEED = S['VARS2'] + 12 if isinstance(S['VARS2'], int) else int(S['VARS2'], 16) + 12
MT_BIT = 0x40000000


def block(speed, mt):
    return [speed, MT_BIT if mt else 0, 0, 0, 0x3c, 0, speed, 0x18]


def run(shift, mt, last=None, speed=0x10f5c3):
    c = CPU(bytearray(O))
    log = []

    def prev(cpu_):
        log.append(('prev', cpu_.r[4], [cpu_.peek32(cpu_.r[4] + 4 * k) for k in range(8)]))
        for i in range(8):
            cpu_.r[i] = 0xdead0000 + i

    def acq(cpu_):
        log.append(('acq',))
        for i in range(8):
            cpu_.r[i] = 0xbeef0000 + i
        cpu_.poke32(HPI_SEM + 20, 1)

    def rel(cpu_):
        log.append(('rel', cpu_.r[4], cpu_.peek32(HPI_SEM + 20)))
    c.stubs[BLK_PREV] = prev
    c.stubs[HPI_ACQ] = acq
    c.stubs[HPI_REL] = rel
    c.poke32(SHIFT, shift & 0xffffffff)
    c.poke32(HPI_SEM + 8, 0x5e3a)
    blk = block(speed, mt)
    for k, v in enumerate(blk):
        c.poke32(BLKADDR + 4 * k, v)
    if last is not None:
        c.poke32(M2['LAST'], last)
    for i in range(8, 15):
        c.r[i] = 0x1000 + i
    c.call(M2['ks_blk'], args=(BLKADDR,), max_steps=600)
    keep = all(c.r[i] == 0x1000 + i for i in range(8, 15))
    hpi = [(a, v) for a, n_, v in c.writes if a in (HPIA_P, HPID_P)]
    orig_kept = [c.peek32(BLKADDR + 4 * k) for k in range(8)] == blk
    return log, hpi, c.peek32(M2['LAST']), keep, orig_kept, c.peek32(V2SPEED), blk


check(COPY is not None, 'the copy buffer is in the syms')
cases = [  # (shift, MASTER TEMPO on, last word before)
    (0, False, WORD0), (3, False, WORD0), (3, True, WORD0 | 0x103), (-5, False, WORD0 | 3), (12, True, WORD0 | 0x1fb),
    (0, True, WORD0 | 12), (-12, False, WORD0), (1, True, WORD0 | 0x1f4)]
for shift, mt, before in cases:
    forced = shift != 0 and not mt
    w = WORD0 | (0x100 if forced else 0) | (shift & 0xff)
    log, hpi, last, keep, orig, sp, blk = run(shift, mt, before)
    want_copy = list(blk)
    if forced:
        want_copy[1] |= MT_BIT
    tag = 'shift %+d, MT %s' % (shift, 'on' if mt else 'off')
    check(len(log) >= 1 and log[0][0] == 'prev' and log[0][1] == COPY and log[0][2] == want_copy,
          '%s: the stock writer gets our copy%s: %s' % (tag, ' with MASTER TEMPO forced on' if forced else '', log[:1]))
    check(orig and keep and sp == blk[0], '%s: the deck block untouched, registers kept, SPEED kept for the title' % tag)
    if w != before:
        check(log[1:] == [('acq',), ('rel', 0x5e3a, 0)], '%s: take, give back: %s' % (tag, log))
        check(hpi == [(HPIA_P, D['KS_WORD']), (HPID_P, w)], '%s: HPIA = KS_WORD, HPID = %#x: %s' % (tag, w, hpi))
        check(last == w, '%s: last word %#x' % (tag, last))
    else:
        check(log[1:] == [] and not hpi and last == w, '%s: unchanged word %#x, no host-port access' % (tag, w))
    log, hpi, last, keep, orig, sp, blk = run(shift, mt, w)
    check(len(log) == 1 and not hpi and keep, '%s, again: no host-port access' % tag)

# ---------------------------------------------------------------- 5 the resampler on the host
print('[5] the resampler (host)')
cc = None
for c_ in ('cc', 'clang', 'gcc'):
    if subprocess.run(['which', c_], capture_output=True).returncode == 0:
        cc = c_
        break
if cc:
    t = os.path.join(tempfile.mkdtemp(prefix='ksdsp'), 'ks_dsp_test')
    r = subprocess.run([cc, '-O2', '-w', '-o', t, os.path.join(HERE, '..', 'tests', 'ks_dsp_test.c'), '-lm'],
                       capture_output=True, text=True)
    check(r.returncode == 0, 'host test builds: %s' % r.stderr[-300:])
    if r.returncode == 0:
        r = subprocess.run([t], capture_output=True, text=True)
        check(r.returncode == 0 and r.stdout.strip().endswith('all ok'), 'host test: %s' % r.stdout[-400:])
        print('  ' + r.stdout.strip().splitlines()[-1])
else:
    print('  (no C compiler: skipped)')

print('%d/%d checks passed' % (n_ok, n_ok + n_bad))
print('RESULT:', 'OK' if not n_bad else 'FAIL')
sys.exit(1 if n_bad else 0)
