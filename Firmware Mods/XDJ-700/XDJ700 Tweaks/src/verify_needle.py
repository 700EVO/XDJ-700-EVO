"""Unit-test the NEEDLE COUNTDOWN stage (build_needle.py) on the SH-4 interpreter, against Python models of the
XDJ-1000MK2 functions it ports.

  * hooks: only the six hook words / ranges and the stage's own area differ from the input app
  * image ids 0x900..0x90c: our records (the MK2's green images 1268..1280, pixel for pixel), every other id on to the
    accessor's previous owner with r0 / r4 as the head leaves them, macl kept
  * nc_bar: the MK2's nearest-bar-start search FUN_0934cd6e (transcribed from its code) on random beat grids
  * nc_compute: FUN_0948b51c (x -> time -> bar -> beat ms / 1/150 s, next beat, snapped x, 16-bar spacing)
  * nc_268 / nc_37a: the MK2 state machine (touch while playing under NEEDLE LOCK, release, the end past the next beat,
    a needle search (state 4), a track load), message 18, with stubs that clobber r0..r7
  * nc_cnt: FUN_09444132's needle branch and the stock path (the displaced instructions, the continuation)
  * nc_row2: FUN_095343cc with the green set for -1 and >= 17, the stock path otherwise
  * nc_ovl: the line object (FUN_09527688 / FUN_0952723a) and the green ticks (FUN_09528c98), only while the overview
    objects exist
  * no NEEDLE COUNTDOWN / NEEDLE SEARCH strip under the overview (behind the 700's enclosure): no object besides the
    line is made, NC +0x30..+0x3f (the strip's words before) are never written

usage: verify_needle.py <patched app> <input app> <XDJ-1000MK2 app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL, EmuError

APP, INP, MK2APP = sys.argv[1], sys.argv[2], sys.argv[3]
B = 0x08000000
IMG = open(APP, 'rb').read()
INIMG = open(INP, 'rb').read()
MK2 = open(MK2APP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
L = SY['labels']
NC, RECS, DIG, ID0 = SY['NC'], SY['RECS'], SY['DIG'], SY['ID0']
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
MASK = 0xffffffff

# stock addresses (as build_needle.py)
TICK_LIT, POPUP_JSR, CNT, CNT_CONT, CNT_R6 = 0x08d47b38, 0x08d3e876, 0x08cf9c52, 0x08cf9c5c, 0x0ba2bc84
ROW, ROW_DASH, ROW_NUM, ROW_EPI, PART_FN = 0x08dc34fe, 0x08dc350c, 0x08dc3594, 0x08dc36ec, 0x08db580a
PROW, PROW_DASH, PROW_NUM, PROW_EPI = 0x08dc1cc6, 0x08dc1cd4, 0x08dc1d5c, 0x08dc1eb4
OV_LIT, TICK_ROW, TICK_SLOT, ACC, ACC_LIT = 0x08dbd900, 0x08dbbf4a, 0x0e735634, 0x08b29708, 0x08b29710
NEEDLE_FN = 0x08d3e814
F_ALLOWED, F_BLOCK, F_PLAY, F_PST2, F_POS, F_MSG = 0x08d4d2ec, 0x08d4b0d0, 0x08d4b09a, 0x08d2e192, 0x08d2e1ea, 0x08cfc4a4
F_BMS, F_LOCK, F_UNLOCK, F_HIDE = 0x08d4e168, 0x08dff1d0, 0x08dff264, 0x08db5e40
GUI_OFF = 0x72d968
F_MEMSET = 0x08e1d954
F_CREATE, F_ATTR, F_COLOUR = 0x0935ae78 - GUI_OFF, 0x09358628 - GUI_OFF, 0x093586b6 - GUI_OFF
F_LOCKPIX, F_UNLOCKPIX, F_FILL = 0x0935a24c - GUI_OFF, 0x0935a2ec - GUI_OFF, 0x0935ac82 - GUI_OFF
TOUCH, PSTATE, NSTATE, N80, N84, FLAG18, CTX = 0x0b6c40b8, 0x0b6c4264, 0x0b6c3e10, 0x0b6c3e80, 0x0b6c3e84, 0x0b6c42fc, 0x09d24340
F_NOTRACK, CDFLAG, OVFLAG = 0x08d4cefa, 0x0b6c3e7c, 0x0e734dfc
GRID = 0x0c800000
KEY_RGBA, GREEN_RGBA = 0xffff00ff, 0xff00ff00

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


rnd = random.Random(8)
SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def junk(c, lo=0, hi=8):
    for i in range(lo, hi):
        c.r[i] = rnd.getrandbits(32)


def cpu():
    c = CPU(bytearray(IMG))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    c.fpscr = 0x00180001                               # PR / SZ set on entry: our code must clear them after calls
    return c


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def run(c, entry, max_steps=200000):
    """run from entry until the return sentinel (no stack balance check: some entries pop the caller's frame)"""
    c.pr = RET_SENTINEL
    c.pc = entry
    c.steps = 0
    while c.pc != RET_SENTINEL:
        c.step()
        if c.steps > max_steps:
            raise EmuError("step limit exceeded")
    return c.r[0]


def kept(c, regs=range(8, 15)):
    return all(c.r[i] == SENT[i] for i in regs)


# ------------------------------------------------------------------------------------------------ static
print("hooks")
check(u32(TICK_LIT) == L['nc_tick'] and u16(POPUP_JSR) == 0x0009, "needle tick literal / NEEDLE LOCK call")
check(struct.unpack_from('<HHHI', IMG, CNT - B) == (0xd001, 0x402b, 0x0009, L['nc_cnt']), "count hook")
check(struct.unpack_from('<HHHI', IMG, ROW - B) == (0xd001, 0x402b, 0x0009, L['nc_row2']), "row 2 hook")
check(struct.unpack_from('<HHHI', IMG, PROW - B) == (0xd001, 0x402b, 0x0009, L['nc_row2p']), "PERFORM row 2 hook")
check(u32(OV_LIT) == L['nc_ovl'] and u32(ACC_LIT) == L['nc_acc'], "overview literal / accessor literal")
check(struct.unpack_from('<I', INIMG, TICK_LIT - B)[0] == NEEDLE_FN and struct.unpack_from('<I', INIMG, OV_LIT - B)[0] == TICK_ROW,
      "the chained targets are what the input held")
ranges = [(TICK_LIT, 4), (POPUP_JSR, 2), (CNT, 10), (ROW, 10), (PROW, 10), (OV_LIT, 4), (ACC_LIT, 4)]
diff = []
n = min(len(IMG), len(INIMG))
for i in range(n):
    if IMG[i] != INIMG[i]:
        a = B + i
        if not any(s <= a < s + l for s, l in ranges):
            diff.append(a)
check(diff == [], f"other bytes changed: {[hex(x) for x in diff[:8]]}")
check(len(IMG) == SY['AREA_END'] - B and set(INIMG[SY['AREA'] - B:]) <= {0xff}, "appended area")
check(SY['ACC_PREV'] == struct.unpack_from('<I', INIMG, ACC_LIT - B)[0], "accessor chain target")
# the SH-4A raises a slot illegal instruction exception for a PC-relative load / mova / branch in a delay slot (the
# interpreter does not): scan the stage's code (linear sweep; literal pools may give false alarms, none here)
DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) in (0xc700, 0x8900, 0x8b00) or DELAYED(w)
lo, hi = SY['code']
pools = set()
for addr in range(lo, hi, 2):                          # literal words: targets of pc-relative loads
    w = u16(addr)
    if w >> 12 == 0xd: pools.update({(addr & ~3) + 4 + (w & 0xff) * 4 + k for k in (0, 2)})
    if w >> 12 == 0x9: pools.add(addr + 4 + (w & 0xff) * 2)
bad_slots = [hex(addr + 2) for addr in range(lo, hi - 2, 2) if addr not in pools and addr + 2 not in pools
             and DELAYED(u16(addr)) and PCREL(u16(addr + 2))]
check(bad_slots == [], f"illegal delay slots {bad_slots}")

# ------------------------------------------------------------------------------------------------ images
print("image ids")
for k, mid in enumerate(SY['MK2_GREEN']):
    c = cpu()
    c.macl = 0x13572468
    c.r[4] = ID0 + k
    c.r[0] = L['nc_acc']
    r = run(c, L['nc_acc'])
    rec = IMG[r - B:r - B + 44]
    mr = MK2[0x08120000 + mid * 44 - B:0x08120000 + mid * 44 + 44 - B]
    w, h = struct.unpack_from('<HH', rec, 4)
    pix = struct.unpack_from('<I', rec, 0xc)[0]
    moff = struct.unpack_from('<I', mr, 32)[0]
    ok = (r == RECS + 44 * k and (w, h) == struct.unpack_from('<HH', mr, 4) and rec[3] == 2 and rec[24] == 2 and
          struct.unpack_from('<H', rec, 0x10)[0] == w * 2 and struct.unpack_from('<I', rec, 0x14)[0] == 0 and
          struct.unpack_from('<I', rec, 0x20)[0] == pix - 0x08100000 and pix % 32 == 0 and
          IMG[pix - B:pix - B + w * h * 2] == MK2[0x08120000 + moff - B:0x08120000 + moff + w * h * 2 - B])
    check(ok and c.macl == 0x13572468 and kept(c), f"id {ID0 + k:#x} (MK2 {mid})")
for id_ in (0, 5, 1018, 0x8ff, ID0 + 13, 0x800, 0xa00, 0xffffffff):
    c = cpu()
    seen = {}
    def prev(c):
        seen['r0'], seen['r4'] = c.r[0], c.r[4]
        c.r[0] = 0x777
    stub(c, SY['ACC_PREV'], prev)
    c.r[4] = id_
    c.macl = 0x2468
    r = run(c, L['nc_acc'])
    check(seen == {'r0': SY['ACC_PREV'], 'r4': id_} and r == 0x777 and c.macl == 0x2468, f"id {id_:#x} passed on")
check(struct.unpack_from('<11I', IMG, DIG - B) == tuple(ID0 + k for k in range(11)) and SY['ID_BARS'] == ID0 + 11 and
      SY['ID_DOT'] == ID0 + 12, "digit table")

# ------------------------------------------------------------------------------------------------ beat grids
def s32(v):
    v &= MASK
    return v - (1 << 32) if v & 0x80000000 else v


def mk2_bar(E, off, ms):
    """FUN_0934cd6e as the MK2 code does it: E = [(beat in bar, ms)]"""
    n = len(E)
    t = s32(ms - off)
    if not t > E[0][1]:
        if E[0][0] == 1: return 0
        if n == 1: return -1
        if E[1][0] == 1: return 1
        if n == 2: return -1
        if E[2][0] == 1: return 2
        if n == 3: return -1
        return 3
    last = n - 1
    if not E[last][1] > t:
        if E[last][0] == 1: return last
        if n == 1: return -1
        if E[last - 1][0] == 1: return last - 1
        if n == 2: return -1
        if E[last - 2][0] == 1: return last - 2
        if n == 3: return -1
        return last - 3
    lo, hi = 0, n
    cnt = n >> 1
    while cnt:
        mid = lo + cnt
        if E[mid][1] > t:
            hi = mid
        else:
            lo = mid
        cnt = (hi - lo) >> 1
    p, q = lo, lo + 1
    if E[p][0] != 1 and p > 0:
        p = lo - 1
        if E[p][0] != 1 and p > 0:
            p = lo - 2
            if E[p][0] != 1 and p > 0:
                p = lo - 3
    if E[q][0] != 1 and q < last:
        q = lo + 2
        if E[q][0] != 1 and q < last:
            q = lo + 3
            if E[q][0] != 1 and q < last:
                q = lo + 4
    return q if (t - E[p][1]) >= (E[q][1] - t) else p


def make_grid(kind):
    n = rnd.choice([1, 2, 3, 4, 5, 7, 12, 40, 200, 794])
    ms = rnd.randint(0, 3000)
    start = rnd.randint(1, 4)
    E = []
    for i in range(n):
        if kind == 'regular':
            bib = (start - 1 + i) % 4 + 1
        else:
            bib = rnd.choice([1, 2, 3, 4, 4, 2])
        E.append((bib, ms, rnd.choice([12000, 12490, 17400, 9000])))
        ms += rnd.randint(200, 700)
    return E


def put_grid(c, E, off, length=None):
    c.poke32(CTX + 0x3a8, GRID)
    c.poke32(CTX + 0x3b4, off & MASK)
    c.poke32(GRID + 4, len(E))
    for i, (bib, ms, bpm) in enumerate(E):
        c.poke32(GRID + 0x14 + 16 * i, (bpm << 16) | bib)
        c.poke32(GRID + 0x18 + 16 * i, ms & MASK)
    if length is not None:
        c.poke32(CTX + 0x3a0, length & MASK)


def grid_stubs(c, log=None):
    def lk(c):
        junk(c)
        if log is not None: log.append('lock')
    def ul(c):
        junk(c)
        if log is not None: log.append('unlock')
    def bms(c):
        i = c.r[4]
        g = c.peek32(CTX + 0x3a8)
        v = MASK if g == 0 else (c.peek32(g + 0x18 + 16 * i) + c.peek32(CTX + 0x3b4)) & MASK
        junk(c)
        c.r[0] = v
    stub(c, F_LOCK, lk); stub(c, F_UNLOCK, ul); stub(c, F_BMS, bms)


print("nc_bar (MK2 FUN_0934cd6e)")
bad = 0
for it in range(600):
    E = make_grid('regular' if it % 3 else 'random')
    off = rnd.choice([0, 0, 37, -25])
    lo_ms, hi_ms = E[0][1] - 500, E[-1][1] + 900
    for ms in [rnd.randint(lo_ms, hi_ms) for _ in range(3)] + [E[0][1] + off, E[-1][1] + off, E[len(E) // 2][1] + off]:
        c = cpu()
        put_grid(c, E, off)
        grid_stubs(c)
        c.r[14] = 0xffe7ffff
        c.r[4] = ms & MASK
        got = s32(run(c, L['nc_bar']))
        want = mk2_bar([(b, m) for b, m, _ in E], off, ms)
        if got != want or not kept(c, range(8, 14)) or c.r[14] != 0xffe7ffff:
            bad += 1
            if bad < 5: print(f"    n={len(E)} ms={ms} off={off} got {got} want {want}")
check(bad == 0, f"nc_bar: {bad} mismatches")
c = cpu(); c.poke32(CTX + 0x3a8, 0); grid_stubs(c); c.r[14] = 0xffe7ffff; c.r[4] = 1000
check(s32(run(c, L['nc_bar'])) == -1, "nc_bar without a grid: -1")


# ------------------------------------------------------------------------------------------------ the point
def model_compute(tx, length, E, off):
    x = min(tx, 499)
    time = ((((x * length) & MASK) * 0x20d56b39) >> 32) >> 6
    t2 = time * 2
    ms = (t2 * 20 + 1) // 3
    beat = -1 if E is None else mk2_bar([(b, m) for b, m, _ in E], off, ms)
    len2 = -1 if length == MASK else (length * 2) & MASK
    if beat == -1:
        bms, bpos, nxt = ms, t2, t2
    else:
        bms = (E[beat][1] + off) & MASK
        bpos = (bms * 3 & MASK) // 20
        nxt = ((E[beat + 1][1] + off) * 3 & MASK) // 20 if beat + 1 < len(E) else len2 & MASK
    xs = x if len2 == -1 else ((bpos * 499) & MASK) // len2
    xs = min(xs, 499)
    if E is None:
        bpm = 0
    else:
        bpm = E[beat][2] if 0 <= beat < len(E) else E[0][2]
    sp = 57600000 // bpm if bpm else 0x114e
    return dict(x=x, time=time, xs=xs, bms=bms, bpos=bpos, nxt=nxt & MASK, beat=beat & MASK, sp=sp)


def nc_read(c):
    w = [c.peek32(NC + 4 * i) for i in range(12)]
    return dict(state=w[0], timer=w[1], x=w[2], time=w[3], xs=w[4], bms=w[5], bpos=w[6], nxt=w[7], beat=w[8], px=w[9],
                slot=w[10], sp=w[11])


print("nc_compute (MK2 FUN_0948b51c)")
bad = 0
for it in range(400):
    E = None if it % 17 == 0 else make_grid('regular' if it % 4 else 'random')
    off = rnd.choice([0, 0, 20])
    length = rnd.randint(2000, 60000) if E is None else ((E[-1][1] + rnd.randint(-2000, 4000)) * 75 // 1000)
    length = max(length, 100)
    tx = rnd.choice([0, 1, 250, 498, 499, 500, 777, rnd.randint(0, 499)])
    c = cpu()
    if E is None:
        c.poke32(CTX + 0x3a8, 0); c.poke32(CTX + 0x3a0, length)
    else:
        put_grid(c, E, off, length)
    grid_stubs(c)
    c.poke32(TOUCH + 0x18, tx)
    c.r[8] = NC
    c.r[14] = 0xffe7ffff
    run(c, L['nc_compute'])
    got = nc_read(c)
    want = model_compute(tx, length, E, off)
    if any(got[k] != want[k] for k in want) or not kept(c, range(9, 14)) or c.r[8] != NC:
        bad += 1
        if bad < 5: print("    ", {k: (got[k], want[k]) for k in want if got[k] != want[k]})
check(bad == 0, f"nc_compute: {bad} mismatches")


# ------------------------------------------------------------------------------------------------ the state machine
class Deck:
    def __init__(s):
        s.block, s.allowed, s.play, s.pst2, s.pos, s.notrack = 0, 0, 2, 3, 100, 0
        s.msgs = []


def tick_cpu(deck, E, length, st):
    c = cpu()
    for i, v in enumerate(st):
        c.poke32(NC + 4 * i, v)
    put_grid(c, E, 0, length)
    grid_stubs(c)
    def ret(v):
        def f(c):
            junk(c); c.r[0] = v
        return f
    stub(c, F_BLOCK, ret(deck.block)); stub(c, F_ALLOWED, ret(deck.allowed)); stub(c, F_PLAY, ret(deck.play))
    stub(c, F_PST2, ret(deck.pst2)); stub(c, F_POS, ret(deck.pos)); stub(c, F_NOTRACK, ret(deck.notrack))
    def msg(c):
        deck.msgs.append((c.r[4], s32(c.r[5]))); junk(c)
    stub(c, F_MSG, msg)
    stub(c, NEEDLE_FN, lambda c: junk(c))
    return c


def env(c, touch, tx, pstate=3, nstate=0, n80=0, n84=0, f18=0, cdflag=0):
    c.poke32(CDFLAG, cdflag)
    c.poke32(TOUCH + 0x18, tx)
    c.write(TOUCH + 0x20, 1, 4 if touch else 0)
    c.poke32(PSTATE, pstate); c.poke32(NSTATE, nstate); c.poke32(N80, n80); c.poke32(N84, n84); c.poke32(FLAG18, f18)


print("state machine (MK2 FUN_0948b268 / FUN_0948b37a / FUN_0948adfa)")
E = make_grid('regular')
while len(E) < 40:
    E = make_grid('regular')
LEN = (E[-1][1] + 3000) * 75 // 1000
ST0 = [0] * 16
ST0[9] = MASK


def tick(deck, st, **kw):
    c = tick_cpu(deck, E, kw.pop('length', LEN), st)
    env(c, **kw)
    run(c, L['nc_tick'])
    check(kept(c), "tick keeps r8..r14")
    st = [c.peek32(NC + 4 * i) for i in range(16)]
    return st, c


d = Deck()
st, c = tick(d, ST0, touch=True, tx=200)
m = model_compute(200, LEN, E, 0)
check(st[0] == 1 and st[2] == 200 and st[4] == m['xs'] and st[8] == m['beat'] and st[9] == 200 and d.msgs == [(18, 0)],
      f"touch while playing under NEEDLE LOCK: state 1, the point, message 18 off ({st[0]}, {d.msgs})")
check(c.fpscr & 0x00180000 == 0, "FPSCR PR / SZ cleared")
d.msgs = []
st2, _ = tick(d, st, touch=True, tx=200)
check(st2 == st and d.msgs == [], "same x: no recompute")
st3, _ = tick(d, st, touch=True, tx=320)
check(st3[0] == 1 and st3[2] == 320 and st3[4] == model_compute(320, LEN, E, 0)['xs'] and d.msgs == [(18, 0)], "moved finger: recompute")
d.msgs = []
st4, _ = tick(d, st3, touch=False, tx=320)
check(st4[0] == 2 and st4[1] == 0 and d.msgs == [], "lifted: state 2")
d.msgs = []
d.pst2 = 2
st4b, _ = tick(d, st3, touch=False, tx=320, f18=1)
check(st4b[0] == 2 and d.msgs == [(18, -1)], "lifted with message 18 on and state 2: message 18 back")
d.pst2 = 3
d.msgs = []
d.pos = st4[7]
st5, _ = tick(d, st4, touch=False, tx=320)
check(st5[0] == 2, "at the next beat: still running")
d.pos = st4[7] + 1
st6, _ = tick(d, st4, touch=False, tx=320)
check(st6[0] == 0 and st6[1:9] == [0] * 8 and d.msgs == [], "past the next beat: done, cleared")
st6b, _ = tick(d, st4, touch=False, tx=320, n80=1)
check(st6b == st4, "another position source active (MK2 +0x478): no end check")
d.pos = 100
d.allowed = 1
st7, _ = tick(d, st4, touch=True, tx=100)
check(st7[0] == 4 and st7[2:9] == st4[2:9], "needle search while counting: state 4")
st8, _ = tick(d, st7, touch=False, tx=100, nstate=1)
check(st8[0] == 4, "state 4 until the needle search is idle")
st9, _ = tick(d, st7, touch=False, tx=100, nstate=0)
check(st9[0] == 0, "then 0")
st9b, _ = tick(d, ST0, touch=True, tx=100)
check(st9b[0] == 4, "a needle search without a countdown: state 4 as well")
d.allowed = 0
d.block = 1
st10, _ = tick(d, ST0, touch=True, tx=100)
check(st10 == ST0, "blocked: nothing")
d.block = 0
d.play = 1
st11, _ = tick(d, ST0, touch=True, tx=100)
check(st11 == ST0, "paused: nothing")
d.play = 2
st12, _ = tick(d, ST0, touch=True, tx=100, pstate=6)
check(st12 == ST0, "player state 6: nothing")
for ps in (0, 11):
    d.msgs = []
    st13, _ = tick(d, st4, touch=False, tx=100, pstate=ps)
    check(st13[0] == 0 and st13[1:9] == [0] * 8, f"player state {ps} (no track / loading): reset")
    st13b, _ = tick(d, ST0, touch=True, tx=100, pstate=ps)
    check(st13b == ST0, f"player state {ps}: no new countdown")
d.msgs = []
st14, _ = tick(d, ST0, touch=True, tx=100, length=450000)
check(st14[0] == 2 and d.msgs == [(18, 0)], "100 minutes or longer: straight to state 2")
print("no strip: NC +0x30..+0x3f are not written")
for notrack, allowed, cdflag, play, pstate in [(1, 1, 1, 2, 3), (0, 1, 1, 2, 3), (0, 0, 1, 2, 3), (0, 0, 0, 2, 3), (0, 0, 0, 1, 3),
                                               (0, 0, 0, 2, 6)]:
    d = Deck(); d.notrack, d.allowed, d.play = notrack, allowed, play
    c = tick_cpu(d, E, LEN, ST0)
    for k in range(12, 16):
        c.poke32(NC + 4 * k, 0x5a5a5a00 + k)
    env(c, touch=True, tx=200, pstate=pstate, cdflag=cdflag)
    run(c, L['nc_tick'])
    check([c.peek32(NC + 4 * k) for k in range(12, 16)] == [0x5a5a5a00 + k for k in range(12, 16)],
          f"no track {notrack}, allowed {allowed}, flag {cdflag}, play {play}, state {pstate}: +0x30..+0x3f kept")

# ------------------------------------------------------------------------------------------------ the count
print("count (MK2 FUN_09444132's needle branch)")
for state, beat, r7 in [(1, 50, 10), (2, 50, 50), (2, 50, 51), (3, 450, 49), (2, 450, 50), (2, 451, 50), (2, MASK, 5),
                        (0, 50, 10), (4, 50, 10)]:
    c = cpu()
    c.poke32(NC, state); c.poke32(NC + 0x20, beat)
    c.r[7] = r7
    c.r[14] = 0x0c700000
    c.poke32(0x0c700000, 0x55)
    c.r[15] -= 8
    c.poke32(c.r[15], RET_SENTINEL)
    c.poke32(c.r[15] + 4, SENT[14])
    seen = {}
    def cont(c):
        seen.update(r1=c.r[1], r4=c.r[4], r5=c.r[5], r6=c.r[6], var=c.peek32(0x0c700000))
    stub(c, CNT_CONT, cont)
    sp0 = c.r[15]
    c.pc = L['nc_cnt']
    c.pr = 0x0badbad0
    while c.pc not in (RET_SENTINEL, 0x0badbad0):
        c.step()
    if state in (0, 4):
        check(seen == dict(r1=MASK, r4=0, r5=11, r6=CNT_R6, var=MASK), f"inactive ({state}): the stock search {seen}")
    else:
        d = s32(beat) - r7
        want = 0x1ff if beat == MASK or d < 0 or d > 400 else d
        check(c.r[0] == want and c.peek32(0x0c700000) == MASK and c.r[14] == SENT[14] and c.r[15] == sp0 + 8 and
              c.pc == RET_SENTINEL, f"state {state}, beat {s32(beat)}, current {r7}: {c.r[0]:#x} want {want:#x}")

# ------------------------------------------------------------------------------------------------ row 2
print("row 2 (MK2 FUN_095343cc)")
D = [ID0 + k for k in range(11)]


def model_row(count, k=0):
    out = [(0x1d + k, ID0 + 12), (0x1f + k, ID0 + 11)]
    if count == MASK:
        return out + [(0x1b + k, D[10]), (0x1c + k, D[10]), (0x1e + k, D[10])]
    c = count
    if c == 0 or c & 3:
        b = c & 3
    else:
        c -= 4; b = 4
    bars = c >> 2
    return out + [(0x1e + k, D[b]), (0x1b + k, D[(bars // 10) % 10]), (0x1c + k, D[bars % 10])]


for entry, k, (tdash, tnum, tepi) in (('nc_row2', 0, (ROW_DASH, ROW_NUM, ROW_EPI)), ('nc_row2p', 2, (PROW_DASH, PROW_NUM, PROW_EPI))):
  for state in (2, 1, 0, 4):
    for count in [MASK, 0, 1, 16, 17, 18, 19, 20, 21, 64, 65, 399, 400, 123, 255]:
        c = cpu()
        c.poke32(NC, state)
        c.r[8] = 0x0c0e6ba0
        c.poke32(0x0c0e6ba0 + 16, count)
        c.r[9] = 0x0e73614c
        c.poke32(0x0e73614c, 0x0c123450)
        c.r[13] = c.r[14] = 0xffe7ffff
        calls, where = [], []
        def part(c):
            calls.append((c.r[5], c.r[6] & 0xffff)); check(c.r[4] == 0x0c123450, "part: the GUI"); junk(c)
        stub(c, PART_FN, part)
        for t, nm in ((tdash, 'dash'), (tnum, 'num'), (tepi, 'epi')):
            stub(c, t, (lambda nm: lambda c: where.append((nm, c.r[12], c.r[0], c.T, c.fpscr, c.r[9], c.r[13], c.r[14])))(nm))
        run(c, L[entry])
        active = state not in (0, 4)
        if active and (count == MASK or count >= 17):
            check(calls == model_row(count, k) and [w[0] for w in where] == ['epi'], f"state {state} count {s32(count)}: green {calls}")
        else:
            want = 'dash' if count == MASK else 'num'
            check(calls == [] and len(where) == 1 and where[0][0] == want and where[0][1] == count and where[0][2] == count and
                  where[0][3] == int(count == MASK) and where[0][4] & 0x00180000 == 0 and where[0][5:] == (0x0e73614c, 0xffe7ffff, 0xffe7ffff),
                  f"state {state} count {s32(count)}: the stock path {where}")

# ------------------------------------------------------------------------------------------------ overview
print("overview (MK2 FUN_09527688 / FUN_0952723a / FUN_09528c98)")
BUF, PITCH = 0x0c600000, 24
HANDLE = {NC + 40: 0x0c500000}


def ov_run(state, xs, sp, length, tick_obj, old_slot=0, ovflag=1, tail=(0, 0, 0, 0)):
    c = cpu()
    for i, v in enumerate([state, 0, 0, 0, xs, 0, 0, 0, 0, 0, old_slot, sp] + list(tail)):
        c.poke32(NC + 4 * i, v)
    c.poke32(CTX + 0x3a0, length)
    c.poke32(TICK_SLOT, tick_obj)
    c.poke32(OVFLAG, ovflag)
    log = []
    def hide(c):
        s = c.r[4]
        log.append(('hide', s, c.peek32(s)))
        if c.peek32(s): c.poke32(s, 0)
        junk(c); c.r[0] = 1
    def memset(c):
        for i in range(c.r[6]): c.wb(c.r[4] + i, c.r[5])
        junk(c)
    def create(c):
        desc = bytes(c.rb(c.r[5] + i) for i in range(0x34))
        log.append(('create', c.r[4], desc)); c.poke32(c.r[4], HANDLE[c.r[4]]); junk(c); c.r[0] = 0
    def attr(c):
        log.append(('attr', c.r[4], c.r[5], c.r[6])); junk(c)
    def colour(c):
        log.append(('colour', c.r[4], c.r[5], c.peek32(c.r[15]))); junk(c)
    def lockpix(c):
        log.append(('lock', c.r[4]))
        c.poke32(c.r[5], BUF); c.poke32(c.r[6], PITCH)
        for i in range(PITCH * 43): c.wb(BUF + i, 0xaa)
        junk(c); c.r[0] = 0
    def unlockpix(c):
        log.append(('unlock', c.r[4])); junk(c)
    def fill(c):
        log.append(('fill', c.r[4], s32(c.peek32(c.r[15])), c.peek32(c.r[15] + 4), c.peek32(c.r[15] + 8))); junk(c)
    def ticks(c):
        log.append(('ticks',)); junk(c); c.r[0] = 0x1234
    for a, f in ((F_HIDE, hide), (F_MEMSET, memset), (F_CREATE, create), (F_ATTR, attr), (F_COLOUR, colour),
                 (F_LOCKPIX, lockpix), (F_UNLOCKPIX, unlockpix), (F_FILL, fill), (TICK_ROW, ticks)):
        stub(c, a, f)
    r = run(c, L['nc_ovl'])
    check(r == 0x1234 and kept(c), "returns the tick row's result, keeps r8..r14")
    return c, log


def model_ov(state, xs, sp, length, tick_obj, old_slot=0, ovflag=1):
    out = [('hide', NC + 40, old_slot)]
    active = state not in (0, 4)
    x1 = xs + 1
    if ovflag and active and x1 < 600:
        x = 0x265 if x1 > 498 else x1 + 114
        desc = bytearray(0x34)
        struct.pack_into('<HHIII', desc, 8, 8, 43, 9, 0, 0x35)
        struct.pack_into('<II', desc, 28, x, 0x198)
        out += [('create', NC + 40, bytes(desc)), ('attr', 0x0c500000, 1, 8), ('attr', 0x0c500000, 1, 1),
                ('colour', 0x0c500000, 2, KEY_RGBA), ('lock', 0x0c500000), ('unlock', 0x0c500000)]
    out.append(('ticks',))
    len2 = length * 2
    if state in (1, 3) and tick_obj and sp and len2 > 0 and (sp * 500) // len2:
        px = (sp * 500) // len2
        T = tick_obj
        out += [('colour', T, 1, KEY_RGBA), ('fill', T, 0, 0, 0x601f4), ('colour', T, 1, GREEN_RGBA), ('fill', T, x1 - 1, 0, 0x60003)]
        if x1 - 1 > 0:
            acc = px
            while True:
                x = x1 - acc; out.append(('fill', T, x, 0, 0x60001)); acc += px
                if not x > 0: break
        acc = px
        while True:
            x = x1 + acc; out.append(('fill', T, x, 0, 0x60001)); acc += px
            if not x < 500: break
    return out


cases = [(1, 183, 4611, 29792, 0x0c400000), (2, 183, 4611, 29792, 0x0c400000), (3, 0, 4611, 29792, 0x0c400000),
         (1, 498, 4611, 29792, 0x0c400000), (1, 499, 4611, 29792, 0x0c400000), (2, 497, 0, 29792, 0), (0, 183, 4611, 29792, 0x0c400000),
         (4, 183, 4611, 29792, 0x0c400000), (1, 183, 0, 29792, 0x0c400000), (1, 183, 4611, 29792, 0), (1, 183, 10, 900000, 0x0c400000),
         (1, 250, 2000, 6000, 0x0c400000)]
# no strip: whatever the old strip words hold (a mode, an image, an object), only the line and the ticks happen
for k, (tail, ovflag) in enumerate([((4, 0, 0, 0), 1), ((1, 0, 0, 0), 1), ((2, 0, 0, 0), 1), ((5, 0x091dd000, 0x0c510000, 0), 1),
                                    ((2, 0, 0, 0), 0), ((0, 0x091dd000, 0x0c510000, 0), 1)]):
    for state in (0, 1, 2):
        c, log = ov_run(state, 183, 4611, 29792, 0x0c400000, 0, ovflag, tail)
        want = model_ov(state, 183, 4611, 29792, 0x0c400000, 0, ovflag)
        check(log == want, f"old strip words {tail}, overview {ovflag}, state {state}: {log[:4]} vs {want[:4]}")
        check([c.peek32(NC + 0x30 + 4 * i) for i in range(4)] == list(tail), f"old strip words {tail}: kept")
for k, (state, xs, sp, length, tob) in enumerate(cases):
    old = 0x0c510000 if k % 2 else 0
    c, log = ov_run(state, xs, sp, length, tob, old)
    want = model_ov(state, xs, sp, length, tob, old)
    check(log == want, f"case {k} {(state, xs, sp, length, hex(tob))}: {log[:6]} ... vs {want[:6]}")
    if state not in (0, 4) and xs + 1 < 600:
        ok = True
        for y in range(43):
            row = [struct.unpack_from('<H', bytes(c.rb(BUF + y * PITCH + 2 * i) for i in range(2)))[0] for i in range(1)]
            px = [int.from_bytes(bytes(c.rb(BUF + y * PITCH + 2 * i + j) for j in range(2)), 'little') for i in range(PITCH // 2)]
            want_px = [0x0000, 0x07e0, 0x07e0, 0x07e0, 0x0000] + [0xf81f] * (PITCH // 2 - 5)
            ok &= px == want_px
        check(ok, f"case {k}: the line's pixels (black, 3 x green, black, key)")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
