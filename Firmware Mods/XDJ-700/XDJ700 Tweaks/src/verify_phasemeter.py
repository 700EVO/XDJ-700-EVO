"""Unit-test the PHASE METER stage (build_phasemeter.py) on the SH-4 interpreter: the patched app's own bytes run, the stock
routines around them are stubbed.

  * hooks: the view pool word, the PERFORM view entry, the packer / unpacker chain literals (or entry patches), the SAVE tail,
    the two LOAD pool words, the LINK apply pool word and the three MY SETTINGS pool words point at our entries, and every
    chain target is the value the word held before
  * renderer: draw_own / draw_master pixel for pixel against a Python model of the NXS2 TYPE 2 look (216 x 20, line rows
    9-10, beat ticks own rows 1-8 / master rows 11-19, bar ticks 2 px full height, white marker x 107..109, 20 ms / px, the
    own row scaled by grid BPM / shown BPM), over positions between beats, before the first beat, near the end of the grid,
    other tempos, no beat info, an invalid grid; master: phases, a late packet, a stopped master, this deck master, a record
    of another player, a bad beat length
  * tp2: TYPE 1 = no drawing, stock record offsets (restored once after TYPE 2); TYPE 2 = the four records point at the
    canvases, the parity flips every call, SetGroupIndex(screen, master node, p) and (screen, own group, p) only for the rows
    the stock view shows; both view wrappers run the stock view first (main through the old pool word, PERFORM through the
    displaced pushes and the rest of the original)
  * storage: packer byte 7 bit 2 of the current record buffer (other bits kept), unpacker type from bit 2 (r5 = 0: TYPE 1),
    both chained with registers intact; SAVE tail +0x25 = 0x80 | type, +0x26/+0x27 = 0, the stock epilogue; LOAD / LINK
    wrappers apply +0x25 only when the stock apply returned 1 and the byte carries bit 7, and never run the settings
    packer themselves (their stock callers pack right after)
  * MY SETTINGS: pm_get (1 only when valid and TYPE 2) / pm_set (type + valid, then one pack, r0 = 0) for the one MY
    SETTINGS engine (lib/xdjtools/ms_engine.py; the row itself: verify_myrows.py); the pool words left stock
  * callee-saved registers and the stack balanced on every path

usage: verify_phasemeter.py <patched app>   (reads <app>.syms.json)
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL
import mysettings_fields as MF

APP = sys.argv[1]
B = 0x08000000
IMG = open(APP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]

PMS, CANV, CSZ, VALID = SY['PMS'], SY['CANV'], SY['CSZ'], SY['VALID']
M0, M1, O0, O1 = CANV, CANV + CSZ, CANV + 2 * CSZ, CANV + 3 * CSZ
STOCK_OFF = {int(k): v for k, v in SY['STOCK_OFF'].items()}
CH = SY['chain']
DIRPTR, DIRBASE = 0x0e709f28, 0x08100000
SGI, GETTIM = 0x08db5858, 0x08e03318
STATE, ST_BPM10, ST_POS = 0x0c0e6ba0, 0x0c0e6b74, 0x0c0e6b84
MIDCTX = 0x09d24340
SELF_MASTER, MASTER_NUM, MREC, MTIME = 0x0a8be304, 0x0a8be308, 0x0b6c3f10, 0x0b6c3f44
REC_PACK, REC_BUF, REC_IDX, REC_UNPACK = 0x08d69b92, 0x0b707dd0, 0x0e7341ec, 0x08d6a230
SAVE_TAIL = 0x08d995a6
VIEW_MAIN_POOL, VIEW_MAIN, VIEW_PERF, VIEW_PERF_CONT = 0x08dc4d24, 0x08dc32b4, 0x08dc1a7c, 0x08dc1a88
LOAD_POOLS, LINK_POOL, BODY_LINK = (0x08d981e0, 0x08d98430), 0x08d9e3d4, 0x0ba339ec
POOL_SHOW, POOL_PUSH, POOL_BUILD = 0x08b8afe8, 0x08b91828, 0x08b998d0
REFRESH, CLEAR, FINISH, STRCPY = 0x08b93862, 0x08b8bf28, 0x08b8bb6a, 0x08dfb0c4
TRANS, ORANGE, BLUE, LAV, RED, WHITE = 0xf81f, 0x81c0, 0x0290, 0x94bf, 0xf800, 0xffff

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def cpu():
    c = CPU(bytearray(IMG))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    return c


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def kept(c):
    return all(c.r[i] == v for i, v in SENT.items())


def wipe(c):
    for i in range(0, 8):
        c.r[i] = 0xdeadbee0 + i


def run_jumped(c, entry, max_steps=200000):
    """Run code entered by a jmp (no call frame of its own) until it returns to the sentinel."""
    c.pc = entry
    c.steps = 0
    while c.pc != RET_SENTINEL:
        c.step()
        assert c.steps < max_steps, "step limit"
    return c.r[0]


def canvas(c, base):
    return [[c.read(base + (y * 216 + x) * 2, 2) for x in range(216)] for y in range(20)]


def model_base(line):
    cv = [[TRANS] * 216 for _ in range(20)]
    for y in (9, 10):
        cv[y] = [line] * 216
    return cv


def vline(cv, x, y0, y1, col):
    for y in range(y0, y1 + 1):
        cv[y][x] = col


def bar(cv, x):
    vline(cv, x, 0, 19, RED)
    if x + 1 < 216:
        vline(cv, x + 1, 0, 19, RED)


def marker(cv):
    for x in (107, 108, 109):
        vline(cv, x, 0, 19, WHITE)


def model_own(valid, grid, pos, bpm10, off=0):
    cv = model_base(BLUE)
    pos -= off                                       # the GRID offset: beat k at grid[k] ms + off
    if valid and grid:
        i = sum(1 for _, ms in grid if ms <= pos) - 1
        bpm100 = grid[max(i, 0)][0] >> 16
        s = 3277
        if bpm10 and bpm100:
            s = min((bpm100 << 16) // (bpm10 * 200), 0x4000)
        for j in range(i - 16, i + 18):
            if j < 0:
                continue
            if j >= len(grid):
                break
            dt = grid[j][1] - pos
            if dt > 10000:
                break
            if dt < -10000:
                continue
            x = 108 + ((dt * s) >> 16)
            if not 0 <= x < 216:
                continue
            if grid[j][0] & 0xffff == 1:
                bar(cv, x)
            else:
                vline(cv, x, 1, 8, LAV)
    marker(cv)
    return cv


STAT, STAT_SIZE = 0x0a8d0150, 0x11c                  # the 700's per-player status records (+0x8c pitch, +0x90 BPM x 100)


def mk2_bar(bpm_word, pitch):
    """the XDJ-1000MK2's master bar length (FUN_09545808 at 0x09545d24): bpm100_eff = pitch * (word & 0x7fffffff) / 0x100000,
    bar = (60000000 / bpm100_eff * 400 + 500) / 1000 ms, all integer"""
    eff = (pitch * (bpm_word & 0x7fffffff)) >> 20
    return 0 if eff == 0 else ((60000000 // eff) * 400 + 500) // 1000


def model_master(ok, blen, bib, e):
    cv = model_base(ORANGE)
    if ok:
        if e < 0:
            e = 0
        if e > blen >> 1:
            e = 0
        for k in range(-16, 17):
            x = 108 + ((((k * blen + 2) >> 2) - e) * 3277 >> 16)
            if not 0 <= x < 216:
                continue
            if (bib - 1 + k) & 3 == 0:
                bar(cv, x)
            else:
                vline(cv, x, 11, 19, LAV)
    marker(cv)
    return cv


def diff(a, b):
    return [(x, y, a[y][x], b[y][x]) for y in range(20) for x in range(216) if a[y][x] != b[y][x]]


# ======================================================================================== hooks
check(u32(VIEW_MAIN_POOL) == SY['pmv_main'] and CH['view_main'] == VIEW_MAIN, "main view pool word -> pmv_main, chain = stock view")
check([u16(VIEW_PERF + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009] and u32(VIEW_PERF + 8) == SY['pmv_perf'],
      "PERFORM view entry patched to pmv_perf")
pk_lit = REC_PACK + 6
check(u32(pk_lit) == SY['pm_pack'] and [u16(REC_PACK + 2 * i) for i in range(3)] == [0xd001, 0x402b, 0x0009],
      "packer entry -> pm_pack")
check(u32(REC_UNPACK + 8) == SY['pm_unpack'], "unpacker entry -> pm_unpack")
check([u16(SAVE_TAIL + 2 * i) for i in range(3)] == [0xd001, 0x402b, 0x0009] and u32(SAVE_TAIL + 6) == SY['ms_save_tail'],
      "SAVE tail patched")
check(all(u32(p) == SY['ms_load'] for p in LOAD_POOLS) and u32(LINK_POOL) == SY['ms_link'], "LOAD / LINK pool words")
check((u32(POOL_SHOW), u32(POOL_PUSH), u32(POOL_BUILD)) == (0x08dcb850, 0x08b8ca40, 0x08b8a9f0),
      "MY SETTINGS pool words left stock (the one MY SETTINGS engine owns them, audit T4-6)")
check(all(SY['AREA1'] <= SY[k] < SY['AREA1'] + 0xd00 for k in ('pmv_main', 'pmv_perf', 'tp2', 'draw_own', 'draw_master')),
      "renderer entries inside AREA1")
check(all(SY['AREA2'] <= SY[k] < SY['AREA2'] + 0x600 for k in ('pm_pack', 'pm_unpack', 'ms_load', 'pm_get', 'pm_set')),
      "UI entries inside AREA2")

# ======================================================================================== draw_own
GRID_OBJ, GRID_ENT = 0x0cdc0c28, 0x0cdc0c3c


def own_rig(grid, pos, bpm10, beat=2, obj=GRID_OBJ, ent=GRID_ENT, cnt=None, mnum=1, self_master=0, off=0):
    c = cpu()
    c.poke32(MIDCTX + 0x3b4, off & 0xffffffff)      # the GRID offset (ms)
    c.wb(MASTER_NUM, mnum)
    c.poke32(SELF_MASTER, self_master)
    c.poke32(STATE, beat)
    c.poke32(MIDCTX + 0x3a8, obj)
    c.poke32(GRID_OBJ + 4, len(grid) if cnt is None else cnt)
    c.poke32(GRID_OBJ + 0x10, ent)
    for k, (w0, ms) in enumerate(grid):
        c.poke32(GRID_ENT + 16 * k, w0)
        c.poke32(GRID_ENT + 16 * k + 4, ms)
        c.poke32(GRID_ENT + 16 * k + 8, 0xffffffff)
        c.poke32(GRID_ENT + 16 * k + 12, 0xffffffff)
    c.poke32(ST_POS, pos)
    c.poke32(ST_BPM10, bpm10)
    return c


def mkgrid(n, first, step, bpm100=12000, bib0=1):
    return [(bpm100 << 16 | ((bib0 - 1 + k) % 4 + 1), first + round(k * step)) for k in range(n)]


G120 = mkgrid(794, 341, 500)
CASES = [("between beats", G120, 6508, 1200, 2, True),
         ("on a downbeat", G120, 341 + 500 * 12, 1200, 1, True),
         ("before the first beat", G120, 100, 1200, 1, True),
         ("near the end", G120, 341 + 500 * 790 + 77, 1200, 3, True),
         ("pitch -7.8 % (110.6)", G120, 20000, 1106, 2, True),
         ("pitch +10 % (132.0)", G120, 20000, 1320, 2, True),
         ("BPM shown 0", G120, 20000, 0, 2, True),
         ("174 BPM track", mkgrid(400, 120, 60000 / 174, 17400), 9000, 1740, 4, True),
         ("70 BPM track", mkgrid(200, 500, 60000 / 70, 7000, 3), 30000, 700, 1, True),
         ("no beat info (state 0)", G120, 6508, 1200, 0, False),
         ("state 5 (rows hidden)", G120, 6508, 1200, 5, False)]
for name, grid, pos, bpm10, beat, valid in CASES:
    c = own_rig(grid, pos, bpm10, beat)
    c.call(SY['draw_own'], (O0 | 0xa0000000,), max_steps=400000)
    got = canvas(c, O0)
    want = model_own(valid, grid, pos, bpm10)
    d = diff(got, want)
    check(not d, f"draw_own {name}: {len(d)} pixels differ {d[:4]}")
    check(kept(c), f"draw_own {name}: registers kept")
    ticks = sum(1 for x in range(216) if got[0][x] == RED) + sum(1 for x in range(216) if got[4][x] == LAV)
    check(ticks > 0 if valid else ticks == 0, f"draw_own {name}: {ticks} tick columns")
# a GRID edit (ctx +0x3b4, signed ms) moves every own beat by the offset: the same ticks as the grid shifted
for off in (250, -100, 530, -280, 12):
    c = own_rig(G120, 6508, 1200, 2, off=off)
    c.call(SY['draw_own'], (O0 | 0xa0000000,), max_steps=400000)
    got = canvas(c, O0)
    d = diff(got, model_own(True, G120, 6508, 1200, off))
    shifted = [(w, ms + off) for w, ms in G120]
    d2 = diff(got, model_own(True, shifted, 6508, 1200))
    moved = diff(got, model_own(True, G120, 6508, 1200))
    check(not d and not d2 and moved and kept(c), f"draw_own GRID offset {off} ms: = the model with the offset and the "
          f"grid shifted by it ({len(d)} / {len(d2)} differ), not the unshifted grid ({len(moved)} differ)")
# spacing at 120 BPM = 25 px, at 110.6 shown = 27 px (the NXS2 measurement)
for bpm10, gap in ((1200, 25), (1106, 27)):
    c = own_rig(G120, 20000, bpm10)
    c.call(SY['draw_own'], (O0 | 0xa0000000,), max_steps=400000)
    cv = canvas(c, O0)
    xs = [x for x in range(216) if cv[4][x] == LAV or (cv[4][x] == RED and (x == 0 or cv[4][x - 1] != RED))]
    gaps = {b - a for a, b in zip(xs, xs[1:])}
    check(gaps <= {gap - 1, gap, gap + 1} and gap in gaps, f"draw_own spacing at bpm10 {bpm10}: {sorted(gaps)}, want ~{gap}")
for name, kw, valid in (("no tempo master (not linked)", dict(mnum=0), False),
                        ("this deck is the master", dict(mnum=0, self_master=1), True),
                        ("this deck master, own number as master", dict(mnum=2, self_master=1), True),
                        ("another deck is the master", dict(mnum=3), True)):
    c = own_rig(G120, 6508, 1200, **kw)
    c.call(SY['draw_own'], (O0 | 0xa0000000,), max_steps=400000)
    d = diff(canvas(c, O0), model_own(valid, G120, 6508, 1200))
    check(not d and kept(c), f"draw_own {name}: {'ticks' if valid else 'line + marker only'} ({len(d)} differ)")
for name, kw in (("grid object outside RAM", dict(obj=0x08000000)), ("entries outside RAM", dict(ent=0x12000000)),
                 ("count 0", dict(cnt=0)), ("count huge", dict(cnt=0x10000))):
    c = own_rig(G120, 6508, 1200, **kw)
    c.call(SY['draw_own'], (O0 | 0xa0000000,), max_steps=400000)
    d = diff(canvas(c, O0), model_own(False, G120, 6508, 1200))
    check(not d and kept(c), f"draw_own {name}: line + marker only ({len(d)} differ)")

# ======================================================================================== draw_master
def master_rig(now, arrival, bpm=12000, pitch=0x100000, length=500, bib=3, mnum=1, recdev=1, self_master=0):
    c = cpu()
    c.poke32(SELF_MASTER, self_master)
    c.wb(MASTER_NUM, mnum)
    c.poke32(MREC + 4, length)                       # the beat packet's next-beat ms (pitch 0): not used
    c.poke32(STAT + mnum * STAT_SIZE + 0x8c, pitch)
    c.poke32(STAT + mnum * STAT_SIZE + 0x90, bpm)
    c.wb(MREC + 0x14, bib)
    c.wb(MREC + 0x15, recdev)
    c.poke32(MTIME, arrival)
    calls = []

    def gettim(cc):
        calls.append(cc.r[4])
        cc.wb(cc.r[4], 0); cc.wb(cc.r[4] + 1, 0)
        cc.poke32(cc.r[4] + 4, now)
        wipe(cc)
    stub(c, GETTIM, gettim)
    return c, calls


P = 0x100000                                         # pitch 0 %
MCASES = [("on the beat", dict(now=100000, arrival=100000), True, 3, 0),
          ("mid beat", dict(now=100230, arrival=100000), True, 3, 230),
          ("late packet", dict(now=100700, arrival=100000), True, 3, 700),
          ("stopped master", dict(now=101200, arrival=100000), True, 3, 0),
          ("bib 1, 110.6 BPM", dict(now=50300, arrival=50000, bpm=11060), True, 1, 300),
          ("bib 4, 174 BPM", dict(now=50100, arrival=50000, bpm=17400), True, 4, 100),
          ("clock behind the arrival", dict(now=99990, arrival=100000), True, 3, -10),
          ("120 BPM pitched to 124 (hardware 2026-12-07)", dict(now=100230, arrival=100000, pitch=round(P * 124 / 120)), True, 3, 230),
          ("128 BPM at -8 %", dict(now=100100, arrival=100000, bpm=12800, pitch=round(P * 0.92)), True, 2, 100),
          ("flag bit above the BPM masked", dict(now=100230, arrival=100000, bpm=0x80000000 | 12000), True, 3, 230),
          ("beat packet length ignored", dict(now=100230, arrival=100000, length=999), True, 3, 230),
          ("this deck is master", dict(now=100230, arrival=100000, self_master=1), False, 3, 0),
          ("no master", dict(now=100230, arrival=100000, mnum=0), False, 3, 0),
          ("record of another player", dict(now=100230, arrival=100000, recdev=2), False, 3, 0),
          ("no BPM", dict(now=100230, arrival=100000, bpm=0), False, 3, 0),
          ("pitch 0 (stopped by the fader)", dict(now=100230, arrival=100000, pitch=0), False, 3, 0),
          ("bar 400 ms (600 BPM)", dict(now=100230, arrival=100000, bpm=60000), False, 3, 0),
          ("bar 12 s (20 BPM)", dict(now=100230, arrival=100000, bpm=2000), False, 3, 0),
          ("beat in bar 0", dict(now=100230, arrival=100000, bib=0), False, 0, 0),
          ("beat in bar 5", dict(now=100230, arrival=100000, bib=5), False, 5, 0)]
for name, kw, ok, bib, e in MCASES:
    blen = mk2_bar(kw.get('bpm', 12000), kw.get('pitch', P))
    if ok:
        check(600 <= blen <= 8000, f"draw_master {name}: test bar {blen} in range")
    kw.setdefault('bib', bib)
    c, calls = master_rig(**kw)
    c.call(SY['draw_master'], (M1 | 0xa0000000,), max_steps=400000)
    d = diff(canvas(c, M1), model_master(ok, blen, bib, e))
    check(not d, f"draw_master {name}: {len(d)} pixels differ {d[:4]}")
    check(kept(c), f"draw_master {name}: registers kept")
    if ok:
        check(calls == [PMS + 8], f"draw_master {name}: get_tim({calls})")

# ======================================================================================== tp2 + view wrappers
SCRW, SCRO = 0x0e73614c, 0x5c000000
TAB_MAIN = SY['V_nodes_main']


def tp2_rig(ptype, valid=VALID, redir=0, parity=0, own=2, group=1, mbeat=3):
    c, _ = master_rig(now=100230, arrival=100000)
    c.wb(PMS, ptype); c.wb(PMS + 1, valid); c.wb(PMS + 4, redir); c.wb(PMS + 5, parity)
    c.poke32(DIRPTR, DIRBASE)
    c.poke32(SCRW, SCRO)
    c.poke32(STATE, own); c.poke32(STATE + 4, group); c.poke32(STATE + 12, mbeat)
    c.poke32(MIDCTX + 0x3a8, 0)                                    # no grid: own row line + marker
    sgi = []

    def f(cc):
        sgi.append((cc.r[4], cc.r[5], cc.r[6]))
        wipe(cc)
    stub(c, SGI, f)
    return c, sgi


def offs(c):
    return {i: c.peek32(DIRBASE + i * 44 + 0x20) for i in (779, 780, 784, 785)}


CANV_OFF = {779: M0 - DIRBASE, 780: M1 - DIRBASE, 784: O0 - DIRBASE, 785: O1 - DIRBASE}
c, sgi = tp2_rig(0)
c.call(SY['tp2'], (SCRW, 0x0c, TAB_MAIN), max_steps=10000)
check(sgi == [] and offs(c) == STOCK_OFF and c.rb(PMS + 4) == 0 and kept(c), "tp2 TYPE 1: nothing drawn, stock offsets")
c, sgi = tp2_rig(1, valid=0)
c.call(SY['tp2'], (SCRW, 0x0c, TAB_MAIN), max_steps=10000)
check(sgi == [] and offs(c) == STOCK_OFF, "tp2 type 1 without the valid mark: TYPE 1")
for par in (0, 1):
    c, sgi = tp2_rig(1, parity=par)
    c.call(SY['tp2'], (SCRW, 0x0c, TAB_MAIN), max_steps=800000)
    p = par ^ 1
    check(offs(c) == CANV_OFF and c.rb(PMS + 4) == 1, f"tp2 TYPE 2: records -> canvases ({offs(c)})")
    check(c.rb(PMS + 5) == p, f"tp2 TYPE 2: parity {c.rb(PMS + 5)}, want {p}")
    check(sgi == [(SCRO, 0x0c, p), (SCRO, 0x32, p)], f"tp2 TYPE 2 parity {par}: SetGroupIndex calls {sgi}")
    d = diff(canvas(c, M0 + p * CSZ), model_master(True, mk2_bar(12000, P), 3, 230))
    check(not d, f"tp2 TYPE 2: master canvas {p} drawn ({len(d)} differ)")
    d = diff(canvas(c, O0 + p * CSZ), model_own(False, [], 0, 0))
    check(not d, f"tp2 TYPE 2: own canvas {p} drawn ({len(d)} differ)")
    check(kept(c), "tp2 TYPE 2: registers kept")
for name, kw, want in (("own group 0", dict(group=0), [(SCRO, 0x0c, 1), (SCRO, 0x2c, 1)]),
                       ("own group 2", dict(group=2), [(SCRO, 0x0c, 1), (SCRO, 0x26, 1)]),
                       ("own group 3", dict(group=3), [(SCRO, 0x0c, 1)]),
                       ("own rows hidden", dict(own=5), [(SCRO, 0x0c, 1)]),
                       ("master row hidden", dict(mbeat=5), [(SCRO, 0x32, 1)])):
    c, sgi = tp2_rig(1, **kw)
    c.call(SY['tp2'], (SCRW, 0x0c, TAB_MAIN), max_steps=800000)
    check(sgi == want, f"tp2 {name}: {sgi}, want {want}")
c, sgi = tp2_rig(0, redir=1)
for i, v in CANV_OFF.items():
    c.poke32(DIRBASE + i * 44 + 0x20, v)
c.call(SY['tp2'], (SCRW, 0x0c, TAB_MAIN), max_steps=10000)
check(offs(c) == STOCK_OFF and c.rb(PMS + 4) == 0 and sgi == [], "tp2 back to TYPE 1: stock offsets restored once")
c, sgi = tp2_rig(1)
c.poke32(DIRPTR, 0x08200000)
c.call(SY['tp2'], (SCRW, 0x0c, TAB_MAIN), max_steps=800000)
check({i: c.peek32(0x08200000 + i * 44 + 0x20) for i in CANV_OFF} == {i: v + DIRBASE - 0x08200000 for i, v in CANV_OFF.items()},
      "tp2: records found and offsets taken from the directory base word")

# main view wrapper: stock view first (old pool word), then tp2 with the main screen
c, sgi = tp2_rig(1)
order = []
stub(c, VIEW_MAIN, lambda cc: (order.append('view'), wipe(cc)))
c.call(SY['pmv_main'], max_steps=800000)
check(order == ['view'] and sgi and sgi[0][:2] == (SCRO, 0x0c) and kept(c), f"pmv_main: stock view then tp2 ({order}, {sgi})")
# PERFORM view wrapper: the displaced pushes then the original from +0xc; its rts returns into the wrapper
c, sgi = tp2_rig(1)
c.poke32(0x0e735fbc, SCRO + 0x100)
seen = {}


def perf_rest(cc):
    sp = cc.r[15]
    seen['saved'] = [cc.peek32(sp + 4 * k) for k in range(6)]
    cc.r[15] = sp + 24                                             # the original pops r8..r13 on its way out
    wipe(cc)
stub(c, VIEW_PERF_CONT, perf_rest)
c.pr = RET_SENTINEL
c.r[15] = 0x0fff0000
run_jumped(c, SY['pmv_perf'])
check(seen.get('saved') == [SENT[13], SENT[12], SENT[11], SENT[10], SENT[9], SENT[8]],
      f"pmv_perf: r8..r13 pushed like the original prologue ({seen})")
check(sgi and sgi[0][:2] == (SCRO + 0x100, 0x0e) and (SCRO + 0x100, 0x34, sgi[0][2]) in sgi and c.r[15] == 0x0fff0000,
      f"pmv_perf: tp2 with the PERFORM screen, nodes 0x0e / 0x34 ({sgi})")

# ======================================================================================== storage
def rec_rig(idx, b7, ptype, valid=VALID):
    c = cpu()
    c.poke32(REC_IDX, idx)
    buf = REC_BUF + idx * 40
    for k in range(8):
        c.wb(buf + k, 0x11 * (k + 1))
    c.wb(buf + 7, b7)
    c.wb(PMS, ptype); c.wb(PMS + 1, valid)
    hit = []
    stub(c, CH['pack'], lambda cc: hit.append(dict(r=list(cc.r))))
    return c, buf, hit


# TW_PM_STACKED: the stage's syms say "PM_STACKED": 0 when built without STACKED; this verifier's field
# table (mysettings_fields, the same knob from the environment) must agree, then the STACKED cases flip: type 2 never
# packs / reads / saves / loads as 2 (TYPE 1), byte 5 bit 6 always cleared by the packer and ignored by the reader
PM_ST = SY.get('PM_STACKED', 1) != 0
check(PM_ST == MF.PM_STACKED and MF.FIELD['PHASE METER'].codes == ((0, 1, 2) if PM_ST else (0, 1)),
      f"TW_PM_STACKED: stage syms {int(PM_ST)}, field table {int(MF.PM_STACKED)} {MF.FIELD['PHASE METER'].codes}")
for idx, b7, ptype, valid, want in ((0, 0x00, 1, VALID, 0x04), (1, 0x03, 1, VALID, 0x07), (0, 0xff, 0, VALID, 0xfb),
                                    (1, 0x05, 1, 0, 0x01), (0, 0x02, 2, VALID, 0x02), (1, 0x07, 2, VALID, 0x03),
                                    (0, 0x04, 2, 0, 0x00), (1, 0x00, 3, VALID, 0x00)):
    c, buf, hit = rec_rig(idx, b7, ptype, valid)
    c.r[4], c.r[5], c.r[6], c.r[7] = 0x44, 0x55, 0x66, 0x77
    c.pr = RET_SENTINEL
    c.pc = SY['pm_pack']
    c.steps = 0
    while c.pc != RET_SENTINEL and not hit:
        c.step()
    check(c.rb(buf + 7) == want, f"pm_pack idx {idx} b7 {b7:#x} type {ptype}: byte 7 = {c.rb(buf + 7):#x}, want {want:#x}")
    # byte 5 bit 6 = STACKED (type 2, valid), cleared otherwise; the rest of bytes 0..6 untouched
    b5 = (0x66 & 0xbf) | (0x40 if PM_ST and ptype == 2 and valid == VALID else 0)
    check([c.rb(buf + k) for k in range(7)] == [0x11 * (k + 1) for k in range(5)] + [b5, 0x77],
          f"pm_pack: byte 5 = {c.rb(buf + 5):#x} (want {b5:#x}: bit 6 = STACKED), bytes 0..4 / 6 untouched")
    check(hit and hit[0]['r'][4:8] == [0x44, 0x55, 0x66, 0x77] and hit[0]['r'][8:15] == [SENT[i] for i in range(8, 15)]
          and hit[0]['r'][15] == 0x0fff0000, "pm_pack: chained with r4..r15 intact")
for r5, b7, want, b5 in ((1, 0x04, 1, 0), (1, 0x03, 0, 0), (1, 0xff, 1, 0xff), (0, 0x04, 0, 0), (1, 0x00, 2 if PM_ST else 0, 0x40),
                         (1, 0x04, 1, 0x40), (1, 0x00, 0, 0xbf), (0, 0x00, 0, 0x40), (1, 0xfb, 2 if PM_ST else 0, 0xff)):
    c = cpu()
    rec = 0x0c500000
    c.wb(rec + 7, b7)
    c.wb(rec + 5, b5)                             # byte 5 bit 6 = STACKED (byte 7 bit 2 = TYPE 2 wins)
    c.wb(PMS, 0x77); c.wb(PMS + 1, 0)
    c.wb(PMS + 4, 0xaa); c.wb(PMS + 5, 0xbb)      # PMS is uninitialised RAM at boot
    hit = []
    stub(c, CH['unpack'], lambda cc: hit.append(list(cc.r)))
    c.r[4], c.r[5] = rec, r5
    c.pr = RET_SENTINEL
    c.pc = SY['pm_unpack']
    while c.pc != RET_SENTINEL and not hit:
        c.step()
    check(c.rb(PMS) == want and c.rb(PMS + 1) == VALID, f"pm_unpack r5 {r5} b7 {b7:#x} b5 {b5:#x}: type {c.rb(PMS)}, want {want}")
    check(c.rb(PMS + 4) == 0 and c.rb(PMS + 5) == 0, f"pm_unpack r5 {r5} b7 {b7:#x}: redirect flag + parity cleared at boot")
    check(hit and hit[0][4:6] == [rec, r5] and hit[0][15] == 0x0fff0000, "pm_unpack: chained with r4/r5/r15 intact")

# SAVE tail: the stock prologue pushed r13, r14, pr; r7 = body + 0x23
for ptype, valid, want in ((1, VALID, 0x81), (0, VALID, 0x80), (1, 0, 0x80), (2, VALID, 0x82 if PM_ST else 0x80), (2, 0, 0x80),
                          (3, VALID, 0x80 if PM_ST else 0x81)):     # (knob 0: PMS is never 2 / 3 - pm_set, the loaders)
    c = cpu()
    body = 0x0c600000
    for k in range(0x28):
        c.wb(body + k, 0xcc)
    c.wb(PMS, ptype); c.wb(PMS + 1, valid)
    c.r[15] = 0x0fff0000 - 12
    c.poke32(c.r[15], RET_SENTINEL); c.poke32(c.r[15] + 4, 0x14141414); c.poke32(c.r[15] + 8, 0x13131313)
    c.r[7] = body + 0x23
    rv = run_jumped(c, SY['ms_save_tail'])
    check([c.rb(body + 0x25 + k) for k in range(3)] == [want, 0, 0] and c.rb(body + 0x24) == 0xcc and c.rb(body + 0x23) == 0xcc,
          f"SAVE tail type {ptype} valid {valid}: +0x25.. = {[hex(c.rb(body + 0x25 + k)) for k in range(3)]}")
    check(rv == 0 and c.r[14] == 0x14141414 and c.r[13] == 0x13131313 and c.r[15] == 0x0fff0000, "SAVE tail: stock epilogue")

# LOAD / LINK wrappers (no settings packer call on any path - the stock caller packs)
PMF = MF.FIELD['PHASE METER']
check(PMF.myset == 0x25 and PMF.dupoff == 0x49 and not PMF.dup, "the field table's PHASE METER: body +0x25, not sent")
for wrap, nxt, body in (("ms_load", CH['load'], 0x0c700000), ("ms_link", CH['link'], BODY_LINK)):
    for rc, b25, want_type, want_pack in ((1, 0x81, 1, False), (1, 0x80, 0, False), (1, 0x00, 0x55, False), (0, 0x81, 0x55, False),
                                          (1, 0xff, 0, False), (1, 0x82, 2 if PM_ST else 0, False), (1, 0x83, 0, False),
                                          (0, 0x80, 0x55, False)):
        if rc == 1 and b25 & 0x80:
            check(PMF.dec(b25) == want_type, f"the field table decodes {b25:#x} as the stage does")
        c = cpu()
        c.wb(body + 0x25, b25)
        c.wb(PMS, 0x55); c.wb(PMS + 1, 0)
        log = []

        def f_next(cc, rc=rc):
            log.append(('apply', cc.r[4]))
            wipe(cc)
            cc.r[0] = rc
        stub(c, nxt, f_next)
        stub(c, REC_PACK, lambda cc: (log.append(('pack',)), wipe(cc)))
        rv = c.call(SY[wrap], (body,), max_steps=10000)
        check(c.rb(PMS) == want_type, f"{wrap} rc {rc} +0x25 {b25:#x}: type {c.rb(PMS):#x}, want {want_type:#x}")
        check((('pack',) in log) == want_pack and log[0][0] == 'apply', f"{wrap} rc {rc} +0x25 {b25:#x}: calls {log}")
        if wrap == 'ms_load':
            check(log[0][1] == body, "ms_load: the stock apply gets the body")
        check(rv == rc and kept(c), f"{wrap}: returns the stock result {rv}, registers kept")

# ======================================================================================== MY SETTINGS getter / setter
# (the row itself is the one MY SETTINGS engine's, lib/xdjtools/verify_myrows.py tests it)
for ptype, valid, want in ((0, VALID, 0), (1, VALID, 1), (1, 0, 0), (1, 0xff, 0), (2, VALID, 2 if PM_ST else 0), (2, 0, 0),
                          (3, VALID, 0), (0xff, VALID, 0)):
    c = cpu()
    c.wb(PMS, ptype); c.wb(PMS + 1, valid)
    rv = c.call(SY['pm_get'], max_steps=1000)
    check(rv == want and kept(c), f"pm_get type {ptype} valid {valid:#x}: {rv}, want {want} (T6-12: 0..2 only when valid)")
for t in (0, 1):
    c = cpu()
    log = []
    c.wb(PMS, 1 - t); c.wb(PMS + 1, 0); c.wb(PMS + 2, 0x33); c.wb(PMS + 3, 0x44)
    stub(c, REC_PACK, lambda cc: (log.append((cc.rb(PMS), cc.rb(PMS + 1))), wipe(cc)))
    rv = c.call(SY['pm_set'], (t,), max_steps=1000)
    check(log == [(t, VALID)] and rv == 0 and kept(c), f"pm_set {t}: type + valid before the one pack ({log}), r0 {rv}")
    check((c.rb(PMS + 2), c.rb(PMS + 3)) == (0x33, 0x44), "pm_set: PMS +2 / +3 untouched")
# pm_set r4 >= 2: STACKED stores 2 (knob 1); TW_PM_STACKED=0 stores TYPE 1 (0) - never 2
for t in ((2,) if PM_ST else (2, 3, 0xff, 0x101, 0xffffffff)):
    c = cpu()
    log = []
    c.wb(PMS, 1); c.wb(PMS + 1, 0)
    stub(c, REC_PACK, lambda cc: (log.append((cc.rb(PMS), cc.rb(PMS + 1))), wipe(cc)))
    rv = c.call(SY['pm_set'], (t,), max_steps=1000)
    w = 2 if PM_ST else 0
    check(log == [(w, VALID)] and rv == 0 and kept(c), f"pm_set {t:#x}: stores {log}, want type {w} + valid, one pack")

print(f"  {total - fails}/{total} checks passed")
print("RESULT:", "OK" if fails == 0 else "FAIL")
sys.exit(1 if fails else 0)
