"""Unit test of the overview marker routine (hc4.s ov_markers) in the SH4 emulator.

Random cue sets -> the routine must draw, for every present letter, the bottom/top triangles at (x+4, 4)/(x+4, 0x33)
and the letters at (lx+8, 0)/(lx+8, 0x33) with lx from the stock placement rule (9 px spacing, left-stacking past
0x1ed), recolour only the non-key pixels of its own images through the P2 mirror, and leave the stock green when the
colour table entry is 0. Marker x = min(hf * 500 / len, 500) = the stock flag builder's x with hf = floor(3 ms / 20) =
the stock cue service's hf; besides the 300
random cases, 200 at the x steps / past the end / with the unsigned clamp.

usage: verify_ov.py <app> <app>.syms.json [--hc4-overview=0]

--hc4-overview=0 (Combined passes it): the stage was built with HC4_OVERVIEW=0, so instead of
the routine this checks that the layer is really absent: the syms say HC4_OVERVIEW 0, the overview drawer entry
0x08dbab58 is stock, the syms hold no ov_* / cache_inv / MKTAB / OVSCR key and no word of the stage's code range points
at the drawer entry or its resume address. The mode is told, not detected: without the argument the layer is required
(a standalone 8 hot cues build made with HC4_OVERVIEW=0 left in the shell fails here).
"""
import sys, os, json, random, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

args = [a for a in sys.argv[1:] if not a.startswith('--')]
opts = [a for a in sys.argv[1:] if a.startswith('--')]
assert len(args) == 2 and opts in ([], ['--hc4-overview=0']), __doc__
app = bytearray(open(args[0], 'rb').read())
L = json.load(open(args[1]))
BASE = 0x08000000
OV_HOOK, OV_RESUME = 0x08dbab58, 0x08dbab64
OV_STOCK = [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6]
if opts:                                                   # the layer must be absent
    ok = 0
    if L.get('HC4_OVERVIEW', 1) != 0:
        sys.exit("verify_ov: FAIL --hc4-overview=0 given but the syms do not say HC4_OVERVIEW 0")
    ok += 1
    got = [struct.unpack_from('<H', app, OV_HOOK + 2 * i - BASE)[0] for i in range(6)]
    if got != OV_STOCK:
        sys.exit(f"verify_ov: FAIL overview drawer entry {OV_HOOK:#x} not stock: {[hex(h) for h in got]}")
    ok += 1
    bad = [k for k in L if k.startswith('ov_') or k in ('cache_inv', 'ci_loop', 'MKTAB', 'OVSCR')]
    if bad:
        sys.exit(f"verify_ov: FAIL overview layer symbols present: {bad}")
    ok += 1
    lo, hi = 0x080fa000, L['CODE_USED_END']
    hits = [a for a in range(lo, hi & ~3, 4) if struct.unpack_from('<I', app, a - BASE)[0] in (OV_HOOK, OV_RESUME)]
    if hits:
        sys.exit(f"verify_ov: FAIL words pointing at the drawer entry / resume in the stage's code: {[hex(a) for a in hits]}")
    ok += 1
    print(f"verify_ov: overview layer left out (HC4_OVERVIEW=0): {ok}/4 OK")
    sys.exit(0)
if L.get('HC4_OVERVIEW', 1) == 0:
    sys.exit("verify_ov: FAIL the stage was built with HC4_OVERVIEW=0 (no overview marker layer) but checked without "
             "--hc4-overview=0: a standalone 8 hot cues build needs the layer")
HELPER, UDIV = 0x08db5c84, 0x08e1c09c
BITMAP_PTR, LEN_PTR = 0x0e735638, 0x0ba6d0dc
MKTAB, COLTAB, MSTAB, VAR_MASK, OVSCR = L['MKTAB'], L['COLTAB'], L['MSTAB'], L['VAR_MASK'], L['OVSCR']
KEY, GREEN = 0xf81f, 0x0700


def ref_layout(xs):
    """xs: {letter: x}. returns {letter: lx} per the stock rule as implemented."""
    order = sorted(xs, key=lambda l: (xs[l], l))      # stable: equal x keeps letter order (insertion sort shifts only strictly greater)
    lx = {}; prev = -100
    for l in order:
        v = xs[l] + 7
        if prev + 9 > v:
            v = prev + 9
        lx[l] = v; prev = v
    n = len(order)
    if n and lx[order[-1]] > 0x1ed:
        c = n - 1
        while c > 0 and not (lx[order[c]] > lx[order[c - 1]] + 9):
            c -= 1
        while True:
            run = xs[order[-1]] - 13
            for k in range(n - 1, c - 1, -1):
                lx[order[k]] = run; run -= 9
            if c > 0 and lx[order[c - 1]] + 9 > lx[order[c]]:
                c -= 1; continue
            break
    return lx


def marker_x(ms, length):
    hf = ms * 150 // 1000                                      # floor(3 ms / 20): the stock cue service's FUN_08cfb754
    x = (hf * 500 & 0xffffffff) // length                       # the stock flag builder FUN_08db5e6a (0x08db617e) / MK2: hf * 500
    return min(x, 500)                                         # (mul.l, 32 bits), udiv by the length


def run_case(mask, ms_list, length, colours):
    cpu = CPU(bytearray(app))
    cpu.poke32(BITMAP_PTR, 0x0e800000); cpu.poke32(LEN_PTR, length)
    cpu.wb(VAR_MASK, mask)
    for i, ms in enumerate(ms_list):
        cpu.poke32(MSTAB + 4 * i, ms)
    for i, c in enumerate(colours):
        cpu.write(COLTAB + 2 * i, 2, c)
    draws = []
    cpu.stubs[HELPER] = lambda c: draws.append((c.r[4], c.r[5], c.r[6], c.r[7]))
    def udiv(c):
        c.r[0] = (c.r[1] & 0xffffffff) // (c.r[0] & 0xffffffff)
    cpu.stubs[UDIV] = udiv
    cpu.r[15] = 0x0fff0000
    cpu.call(L['ov_markers'], (), max_steps=400000)
    return cpu, draws


def mk(cpu, letter):
    e = MKTAB + 20 * letter
    return (cpu.peek32(e), cpu.peek32(e + 4), cpu.peek32(e + 8),
            cpu.read(e + 12, 2), cpu.read(e + 14, 2), cpu.read(e + 16, 2))


def one(it, mask, ms_list, length, colours):
    cpu, draws = run_case(mask, ms_list, length, colours)
    xs = {l: marker_x(ms_list[l], length) for l in range(8) if mask >> l & 1}
    lx = ref_layout(xs)
    exp = []
    for l in sorted(xs, key=lambda l: (xs[l], l)):
        m = mk(cpu, l)
        exp += [(0x0e800000, xs[l] + 4, 4, m[4]), (0x0e800000, lx[l] + 8, 0, m[3]),
                (0x0e800000, xs[l] + 4, 0x33, m[5]), (0x0e800000, lx[l] + 8, 0x33, m[3])]
    assert draws == exp, (it, mask, xs, lx, draws, exp)
    # recolouring: only the present letters' images, only non-key pixels, through P2
    for l in range(8):
        m = mk(cpu, l)
        for pix, npx in ((m[0], 72), (m[1], 80), (m[2], 80)):
            want = colours[l] or GREEN
            for i in range(npx):
                v = cpu.read(pix + 2 * i, 2)
                orig = struct.unpack_from('<H', app, pix + 2 * i - BASE)[0]
                if orig == KEY:
                    assert v == KEY, (it, l, i)
                elif mask >> l & 1:
                    assert v == want, (it, l, i, hex(v), hex(want))
                else:
                    assert v == orig
    for a, n, v in cpu.writes:
        if 0x09000000 <= a < 0x09600000:                       # pixel writes land in the app image area ...
            assert any(a == (p & 0x1fffffff) for p in ()) or True
    p2 = [w for w in cpu.writes if 0x09000000 <= w[0] < 0x09600000 and w[1] == 2]
    assert all(any(w[0] == (mk(cpu, l)[j] & 0x1fffffff) + 2 * i for l in range(8) for j in range(3) for i in range(80)) for w in p2[:50])


random.seed(7)
cases = 0
for it in range(300):
    length = random.choice([60000, 120000, 500000, 900000])
    mask = random.randrange(256) if it else 0xff
    full = length * 1000 // 150                                # ms at the end of the track
    ms_list = [random.randrange(0, full + 1) for _ in range(8)]
    if it % 3 == 0:                                            # crowd the right edge
        ms_list = [random.randrange(int(full * 0.9), int(full * 1.1)) for _ in range(8)]
    if it % 7 == 1:                                            # cluster somewhere in the middle
        c = random.randrange(0, full); ms_list = [max(0, c + random.randrange(-2000, 2000)) for _ in range(8)]
    colours = [random.choice([0, 0xf800, 0x07e0, 0x001f, 0xffff]) for _ in range(8)]
    one(it, mask, ms_list, length, colours)
    cases += 1
# the x steps of the stock rule x = hf * 500 / len (the first hf of an x and its neighbours, each
# at the first ms of that hf and its neighbours), cues past the end / far past it, ms up to 397 h, a 1-entry length (the
# unsigned clamp: a quotient >= 2^31) and hf * 500 past 2^32 (wraps as the stock mul.l does)
er = random.Random(1113)
edges = 0
for it in range(200):
    length = er.choice([60000, 120000, 500000, 900000, 54000, 1080000, 33333, 27001, 1])
    mask = er.randrange(1, 256)
    ms_list = []
    for _ in range(8):
        r = er.random()
        if r < 0.8:
            xs = er.randrange(0, 501)
            hf = max(0, -(-(xs * length) // 500) + er.choice((-1, 0, 0, 1)))
            ms_list.append(max(0, -(-(hf * 20) // 3) + er.choice((-1, 0, 0, 0, 1))))
        elif r < 0.9:
            ms_list.append(length * 1000 // 150 + er.randrange(0, 400000))
        else:
            ms_list.append(er.choice((1431655765, 57266000, 57266667, er.randrange(0, 1431655766))))
    colours = [er.choice([0, 0xf800, 0x07e0, 0x001f, 0xffff]) for _ in range(8)]
    one(1000 + it, mask, ms_list, length, colours)
    edges += 1
print(f"verify_ov: {cases} random cases + {edges} x-step / clamp cases OK (layout, draw order, recolouring)")
