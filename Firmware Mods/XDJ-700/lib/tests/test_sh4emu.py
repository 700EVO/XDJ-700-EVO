"""lib/xdjtools/sh4emu.py: every profile against the former copies it replaces (lib/tests/oracle/sh4emu__*.py).

1. opcodes: every 16-bit opcode (--fast: the SR / cache-op opcodes + every 17th) x 4 register states x in_delay False /
   True x the lazy attributes (sr, srx, imask, mach, gbr, Q, M) absent / pre-set, run by exec() in the profile class and in
   the former copy; the result (or exception type + message) and the CPU's whole vars() (which attributes EXIST and their
   values: r, T, macl, pr, fpscr, writes, ram, img, cacheops, sr, srx, imask, ...) must be identical;
2. call(): steps / trace over two calls, pr=, the step limit, a stack imbalance, stc sr before any ldc, ldc sr in a delay
   slot, ldc + stc read back, cache ops; a TCPU-style subclass overriding exec(); an instance whose write / read are
   replaced (routeb.py's probe); each in the profile and in its former copy;
3. mutations: every flag of every profile set to each of its other values, and the two SR defaults swapped in a lib copy:
   each must fail at least one case (the tests see every flag).
usage: python -I test_sh4emu.py [--fast]"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlib  # noqa: E402

FAST = '--fast' in sys.argv
R = tlib.Report('test_sh4emu' + (' --fast' if FAST else ''))
LIBP = os.path.join(tlib.XT, 'sh4emu.py')
emu = tlib.load(LIBP)
asm = tlib.load(os.path.join(tlib.XT, 'sh4asm.py'))
O = {k: tlib.load(os.path.join(tlib.ORACLE, 'sh4emu__%s.py' % k)) for k in ('tweaks', 'hc8', 'mk2core', 'beatjump', 'colour', 'ui')}
PAIRS = [('tweaks', 'tweaks'), ('routeb', 'hc8'), ('routeb', 'mk2core'), ('beatjump', 'beatjump'), ('colour', 'colour'),
         ('ui', 'ui')]
FLAGS = {'RESET_STEPS': (0, 1), 'RESET_TRACE': (0, 1), 'CACHE_OPS': (None, 'nop', 'log'), 'SR_MODEL': (None, 'sr', 'srx')}
B = 0x08000000

rng = random.Random(4242)
REGSETS = [([rng.getrandbits(32) for _ in range(16)], 1), ([rng.getrandbits(32) for _ in range(16)], 0),
           ([0x0c000000 + 4 * i for i in range(16)], 1), ([B + 0x100 + 8 * i for i in range(16)], 0)]
LAZY = {'sr': 0x700000f0, 'srx': 0x600000f0, 'imask': 9, 'mach': 0x12345678, 'gbr': 0x0c000800, 'Q': 1, 'M': 0}
IMG = bytes(rng.getrandbits(8) for _ in range(0x1000))


def snap(c):
    out = {}
    for k, v in vars(c).items():
        if k == 'img':
            v = bytes(v)
        elif k == 'ram':
            v = tuple(sorted(v.items()))
        elif k == 'stubs':
            v = tuple(sorted(v))
        elif isinstance(v, list):
            v = tuple(v)
        elif callable(v):
            v = 'callable'
        out[k] = v
    return tuple(sorted(out.items()))


def run_op(cls, op, rs, t, in_delay, lazy):
    c = cls(bytearray(IMG))
    c.r = list(rs); c.T = t; c.pc = B + 0x100
    if lazy:
        for k, v in LAZY.items():
            setattr(c, k, v)
    try:
        res = c.exec(op, B + 0x100, in_delay=in_delay)
    except Exception as e:
        res = ('EXC', type(e).__name__, str(e))
    return res, snap(c)


def opcodes():
    if not FAST:
        return range(0x10000)
    sel = set(range(0, 0x10000, 17))
    for n in range(16):
        sel |= {n << 8 | 0x02, 0x4000 | n << 8 | 0x0E, n << 8 | 0x93, n << 8 | 0xA3, n << 8 | 0xB3}
    sel |= {0x00AB, 0x0009, 0x000B, 0x0019}
    return sorted(sel)


def op_grid(cls, ocls, ops):
    """the cases where cls and ocls differ (first 5) and the count"""
    bad, n = [], 0
    for op in ops:
        for rs, t in REGSETS:
            for in_delay in (False, True):
                for lazy in (False, True):
                    n += 1
                    a = run_op(cls, op, rs, t, in_delay, lazy)
                    b = run_op(ocls, op, rs, t, in_delay, lazy)
                    if a != b and len(bad) < 5:
                        bad.append('%04x d%d l%d' % (op, in_delay, lazy))
                    elif a != b:
                        bad.append(None)
    return [x for x in bad if x], len(bad), n


# ------------------------------------------------------------------------------------------------- call-level cases
def program(src, at=0x200):
    a = asm.Asm(B + at, {}); a.src(src)
    img = bytearray(0x2000)
    code = a.assemble()
    img[at:at + len(code)] = code
    return img, a.labels


def outcome(fn):
    try:
        return ('ret', fn())
    except Exception as e:
        return ('EXC', type(e).__name__, str(e))


def cases(cls, pr_kw=True):
    """[(name, fingerprint)] of the call-level cases on CPU class cls"""
    out = []
    img, L = program('mov #1, r0\nadd #1, r0\nrts\nnop')
    c = cls(bytearray(img)); r1 = outcome(lambda: c.call(B + 0x200)); s1 = (c.steps, tuple(c.trace))
    r2 = outcome(lambda: c.call(B + 0x200)); out.append(('two calls', (r1, s1, r2, c.steps, tuple(c.trace), snap(c))))
    if pr_kw:
        img, L = program('mov #7, r0\nrts\nnop')
        c = cls(bytearray(img)); out.append(('pr=', (outcome(lambda: c.call(B + 0x200, pr=B + 0x400)), c.pc, snap(c))))
    img, L = program('top:\nbra top\nnop')
    c = cls(bytearray(img)); out.append(('step limit', (outcome(lambda: c.call(B + 0x200, max_steps=50)), snap(c))))
    img, L = program('add #-4, r15\nrts\nnop')
    c = cls(bytearray(img)); out.append(('stack imbalance', (outcome(lambda: c.call(B + 0x200)), snap(c))))
    img, L = program('.word 0x0002\nrts\nnop')                                        # stc sr,r0 before any ldc
    c = cls(bytearray(img)); out.append(('stc sr first', (outcome(lambda: c.call(B + 0x200)), snap(c))))
    c = cls(bytearray(img)); c.T = 1; out.append(('stc sr first, T=1', (outcome(lambda: c.call(B + 0x200)), snap(c))))
    img, L = program('rts\n.word 0x440e')                                             # ldc r4,sr in rts's delay slot
    c = cls(bytearray(img)); out.append(('ldc sr in a delay slot', (outcome(lambda: c.call(B + 0x200, (0x500000f1,))), snap(c))))
    img, L = program('.word 0x440e\n.word 0x0002\nrts\nnop')                          # ldc r4,sr ; stc sr,r0
    for v in (0x700000f1, 0x400000f0, 0x00000031):
        c = cls(bytearray(img)); out.append(('ldc + stc %#x' % v, (outcome(lambda: c.call(B + 0x200, (v,))), snap(c))))
    c = cls(bytearray(img)); c.srx = 0x10000000; c.imask = 3; c.sr = 0x20000000
    out.append(('ldc + stc, preset', (outcome(lambda: c.call(B + 0x200, (0x600000a0,))), snap(c))))
    img, L = program('.word 0x0002\nrts\nnop')
    c = cls(bytearray(img)); c.srx = 0x300000f0; c.imask = 15
    out.append(('stc sr, srx preset', (outcome(lambda: c.call(B + 0x200)), snap(c))))
    c = cls(bytearray(img)); c.sr = 0x300000f0
    out.append(('stc sr, sr preset', (outcome(lambda: c.call(B + 0x200)), snap(c))))
    img, L = program('mov.l r5, @r4\n.word 0x04a3\n.word 0x04b3\n.word 0x0493\n.word 0x00ab\nrts\nnop')   # ocbp/ocbwb/ocbi @r4, synco
    c = cls(bytearray(img)); out.append(('cache ops', (outcome(lambda: c.call(B + 0x200, (0x0c000040, 5))), snap(c))))

    class Sub(cls):                                                   # check_settings.py TCPU style
        jlog = None

        def exec(self, op, pc, in_delay=False):
            nxt, d = cls.exec(self, op, pc, in_delay)
            if d is not None and d[1] == 'jmp' and self.jlog is not None:
                self.jlog.append(d[0])
            return nxt, d
    img, L = program('mov.l lit, r1\njmp @r1\nnop\n.align 4\nlit:\n.long tgt\ntgt:\nmov #3, r0\nrts\nnop')
    c = Sub(bytearray(img)); c.jlog = []
    out.append(('subclass exec', (outcome(lambda: c.call(B + 0x200)), tuple(c.jlog), snap(c))))
    img, L = program('mov.l r5, @r4\nmov.l @r4, r0\nrts\nnop')
    c = cls(bytearray(img)); log = []

    def w(a, n, v):                                                   # routeb.py probe style: write swallowed and logged
        log.append((a, n, v))

    def rd(a, n):
        if 0x0c000000 <= a < 0x0d000000:
            raise cls.exec.__globals__['EmuError']('probe read %#x' % a)   # (the class's own module's EmuError)
        return type(c).read(c, a, n)
    c.write = w; c.read = rd
    r = outcome(lambda: c.call(B + 0x200, (0x0c000010, 9)))
    out.append(('instance write/read replaced', (r[0], r[1], tuple(log), c.steps)))
    return out


def compare_cases(cls, ocls, pr_kw):
    a, b = cases(cls, pr_kw), cases(ocls, pr_kw)
    return [na for (na, fa), (nb, fb) in zip(a, b) if fa != fb]


# ------------------------------------------------------------------------------------------------------- run
OPS = opcodes()
for prof, ok in PAIRS:
    cls, ocls = emu.profile(prof), O[ok].CPU
    pr_kw = prof in ('tweaks', 'routeb')
    bad, nbad, n = op_grid(cls, ocls, OPS)
    R.check(not nbad, f"profile {prof:8s} vs former {ok:8s}: {n} opcode cases identical (result / exception, whole vars()) "
                      f"{'' if not nbad else '%d differ, e.g. %s' % (nbad, bad)}")
    d = compare_cases(cls, ocls, pr_kw)
    R.check(not d, f"profile {prof:8s} vs former {ok:8s}: {len(cases(cls, pr_kw))} call-level cases identical {d}")
for prof in ('beatjump', 'colour', 'ui'):                    # call(pr=) is new there: a keyword with the old default
    img, L = program('mov #7, r0\nrts\nnop')
    c = emu.profile(prof)(bytearray(img))
    r = c.call(B + 0x200, pr=B + 0x400)
    R.check(r == 7 and c.pc == B + 0x400, f"profile {prof}: call(pr=) returns at the given address (new there, unobservable "
                                          f"without the keyword)")
# a PC-relative load in a delay slot is an SH-4 slot illegal instruction (EXPEVT 0x1a0): every profile raises, a plain
# mov does not
_slot = []
for prof in emu.PROFILES:
    for body, bad in (('bsr sub\nmov.l lit, r5\nrts\nnop\nsub:\nrts\nnop\n.align 4\nlit:\n.long 5', True),
                      ('bra out\n.word 0x9501\nout:\nrts\nnop', True),                           # mov.w @(disp,PC),r5
                      ('bra out\n.word 0xc701\nout:\nrts\nnop', True),                           # mova @(disp,PC),r0
                      ('mov.l lit, r5\nbsr sub\nnop\nrts\nnop\nsub:\nrts\nnop\n.align 4\nlit:\n.long 5', False),
                      ('bsr sub\nmov r4, r5\nrts\nnop\nsub:\nrts\nnop', False)):
        img, L = program(body)
        o = outcome(lambda: emu.profile(prof)(bytearray(img)).call(B + 0x200, max_steps=50))
        hit = o[0] == 'EXC' and 'PC-relative load in a delay slot' in o[2]
        if hit != bad:
            _slot.append((prof, body.split('\n')[:2], o))
R.check(not _slot, f"every profile: a PC-relative load (mov.l / mov.w @(disp,PC), mova) in a delay slot raises, the same "
                   f"load before the branch or a register move in the slot does not {_slot[:3]}")
R.check(emu.profile('ui') is emu.profile('ui') and emu.profile('routeb').__qualname__ == 'CPU_routeb' and emu.profile('ui').__name__ == 'CPU',
        "profile() returns one static class per profile (stable identity / name)")
noflag = [k for k in ('sr', 'srx', 'imask', 'mach', 'gbr', 'Q', 'M') if any(hasattr(emu.profile(p)(bytearray(4)), k)
                                                                           for p in emu.PROFILES)]
R.check(not noflag, f"no lazy attribute exists on a new CPU of any profile {noflag}")
R.check(not hasattr(emu.profile('tweaks')(bytearray(4)), 'cacheops') and not hasattr(emu.profile('colour')(bytearray(4)), 'cacheops')
        and all(hasattr(emu.profile(p)(bytearray(4)), 'cacheops') for p in ('routeb', 'beatjump', 'ui')),
        "cacheops exists exactly in the 'log' profiles (routeb, beatjump, ui)")

# mutations
MOPS = sorted({n << 8 | 0x02 for n in range(0, 16, 5)} | {0x4000 | n << 8 | 0x0E for n in range(0, 16, 5)} |
              {0x0093, 0x04A3, 0x05B3, 0x00AB, 0x0009})
missed = []
nm = 0
for prof, ok in PAIRS:
    if ok == 'mk2core':
        continue
    base = emu.profile(prof)
    for flag, vals in FLAGS.items():
        for v in vals:
            if v == getattr(base, flag):
                continue
            nm += 1
            Mut = type('Mut', (base,), {flag: v})
            b1, nb1, _ = op_grid(Mut, O[ok].CPU, MOPS)
            d = compare_cases(Mut, O[ok].CPU, prof in ('tweaks', 'routeb'))
            if not nb1 and not d:
                missed.append('%s %s=%r' % (prof, flag, v))
R.check(not missed, f"{nm} flag mutations (each flag of each profile set to each other value): every one fails a case {missed}")
src = open(LIBP).read()
sw = src.replace("getattr(self, 'srx', 0x40000000)", "getattr(self, 'srx', 0x5000000X)").replace(
    "getattr(self, 'sr', 0x50000000)", "getattr(self, 'sr', 0x40000000)").replace('0x5000000X', '0x50000000')
mm = tlib.load_text(sw, 'mut_sh4emu_sr')
caught = []
for prof, ok in (('routeb', 'hc8'), ('colour', 'colour')):
    _, nb, _ = op_grid(mm.profile(prof), O[ok].CPU, MOPS)
    caught.append(bool(nb) or bool(compare_cases(mm.profile(prof), O[ok].CPU, prof == 'routeb')))
R.check(all(caught) and sw != src, f"the two SR defaults 0x40000000 / 0x50000000 swapped in a lib copy: caught in routeb and colour {caught}")
R.done()
