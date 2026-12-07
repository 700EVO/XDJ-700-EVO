"""Unit-test the 30 fps stage (build_fps.py) on the SH-4 interpreter.

  * only the two hook heads and the stage's own page differ from the input app (the UTILITY menu is the input's: its
    literals and rows unchanged, no SCREEN FRAME RATE row); the counters start at 0
  * gui_task's sleep test, run from 0x08d790a8 to the flip wait: sleeps as the stock code does with a 33 ms period,
    whatever the stock period word holds (50, 33, 0; factory mode 9 reloads it): 33 - render when the render was
    quicker, else not; registers and FPSCR as the stock code leaves them
  * the render's GUI timer credit (0x08db697e): 33 per pass instead of 50 (one credit = one pass's floor)
  * frame interrupt, run from its entry: status bit 2 clear -> nothing (as stock); otherwise a waiting frame is shown
    (LDINTR / LDRCNTR / the waiting-flip word as the input app's own flip) only from the 2nd refresh after the last
    one; the counters
  * a frame-by-frame run of the GUI loop's pattern (render, request, wait for the flip) against the handler: a frame
    every 2 refreshes, slow renders shown at the next refresh after they are done
  * no PC-relative load / branch in a delay slot of the stage's code

usage: verify_fps.py <patched app> <input app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL, EmuError

APP, INP = sys.argv[1], sys.argv[2]
B = 0x08000000
IMG = open(APP, 'rb').read()
INIMG = open(INP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
L, HK = SY['labels'], SY['hooks']
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
in32 = lambda a: struct.unpack_from('<I', INIMG, a - B)[0]
VS, CNT_VS, CNT_FR = SY['VS'], SY['CNT_VS'], SY['CNT_FR']
check_n = SY['REFRESHES']
PACE, ISR_HOOK = HK['pace'], HK['isr']
ISR, FLAG, DLY = 0x08d78afa, 0x0e734434, 0x08e0335c
LDINTR, LDRCNTR = 0xfe940468, 0xfe940478
WAIT = 0x08d790c4
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def cpu(app=IMG):
    c = CPU(bytearray(app))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    return c


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def run_until(c, entry, stops, max_steps=4000):
    c.pc = entry
    c.steps = 0
    while c.pc not in stops:
        c.step()
        if c.steps > max_steps:
            raise EmuError("step limit exceeded")
    return c.pc


def ustr(a, img=IMG):
    a &= 0x1fffffff
    out = ''
    while struct.unpack_from('<H', img, a - B)[0]:
        out += chr(struct.unpack_from('<H', img, a - B)[0]); a += 2
    return out


# ------------------------------------------------------------------------------------------------ static
print("hooks")
H2 = lambda t: (0xd101, 0x412b, 0x0009, t)
check(struct.unpack_from('<HHHI', IMG, PACE - B) == H2(L['fr_pace']), "gui_task sleep test hook (0x08d790aa)")
check(struct.unpack_from('<HHHI', IMG, ISR_HOOK - B) == H2(L['fr_isr']), "frame interrupt hook (0x08d78b22)")
check(check_n == 2, "30 fps: 2 refreshes per frame")
check(all(u32(a) == 0 for a in (VS, CNT_VS, CNT_FR)), "state words start at 0")
check(IMG[0x08d78f0e - B:0x08d78f14 - B] == INIMG[0x08d78f0e - B:0x08d78f14 - B], "gui_task's own 50 ms is untouched")
TC = SY['timer_credit']
check(SY['PERIOD'] == 33 and TC == 0x08db697e and struct.unpack_from('<H', INIMG, TC - B)[0] == 0xe432 and u16(TC) == 0xe421
      and in32(0x08db6b5c) == u32(0x08db6b5c) == 0x08d2027c,
      f"GUI timer credit: mov #50,r4 -> mov #33,r4 before FUN_08d2027c ({u16(TC):04x})")
ranges = [(PACE, 10), (ISR_HOOK, 10), (TC, 2)]
diff = [B + i for i in range(min(len(IMG), len(INIMG))) if IMG[i] != INIMG[i] and not any(s <= B + i < s + n for s, n in ranges)]
check(diff == [], f"other bytes changed: {[hex(x) for x in diff[:8]]}")
check(len(IMG) == SY['AREA_END'] - B and set(INIMG[SY['AREA'] - B:]) <= {0xff}, "the stage's page")
DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) in (0xc700, 0x8900, 0x8b00) or DELAYED(w)
lo, hi = SY['code']
pools = set()
for addr in range(lo, hi, 2):
    w = u16(addr)
    if w >> 12 == 0xd: pools.update({(addr & ~3) + 4 + (w & 0xff) * 4 + k for k in (0, 2)})
bad = [hex(a + 2) for a in range(lo, hi - 2, 2) if a not in pools and a + 2 not in pools and DELAYED(u16(a)) and PCREL(u16(a + 2))]
check(bad == [], f"illegal delay slots {bad}")

# ------------------------------------------------------------------------------------------------ Utility row
print("Utility menu (the input's)")
labs = [ustr(u32(u32(LIT_BASE[0]) + 0x34 * i)) for i in range(u32(u32(LIT_CNT[0])))]
check(all(u32(a) == in32(a) for a in LIT_BASE + LIT_CNT) and 'SCREEN FRAME RATE' not in labs, f"no frame rate row: {labs}")

# ------------------------------------------------------------------------------------------------ the sleep test
print("gui_task sleep test")


def pace(app, period, start, end):
    c = cpu(app)
    sp = c.r[15]
    c.poke32(sp + 4, end)
    c.poke32(sp + 12, period)
    c.r[13] = start
    c.r[14] = 0xffe7ffff
    c.fpscr = 0x00180001
    slept = []
    def dly(cc):
        slept.append(cc.r[4])
        cc.fpscr = 0x00180001
    c.r[11] = DLY
    stub(c, DLY, dly)
    stop = run_until(c, 0x08d790a8, {WAIT})
    return stop, slept, c.fpscr & 0x00180000, [c.r[k] for k in (8, 9, 10, 11, 13, 14, 15)]


for period in (50, 33, 0):
    for start, end in ((1000, 1000), (1000, 1010), (1000, 1032), (1000, 1033), (1000, 1049), (1000, 1050), (1000, 1080),
                       (0xfffffff0, 0x10)):
        want = pace(INIMG, 33, start, end)              # the stock code with a 33 ms period
        got = pace(IMG, period, start, end)
        r = end - start & 0xffffffff
        check(got[0] == WAIT and got == want and got[1] == ([33 - r] if r < 33 else []) and got[2] == 0,
              f"period word {period}, render {r} ms: sleeps {got[1]} (stock at 33 ms: {want[1]})")

# ------------------------------------------------------------------------------------------------ the frame interrupt
print("frame interrupt")


def isr(app, vs, status, flag, ldrcntr=0x00000000):
    c = cpu(app)
    c.poke32(VS, vs); c.poke32(CNT_VS, 100); c.poke32(CNT_FR, 50)
    c.poke32(LDINTR, 0x00000400 | status)
    c.poke32(LDRCNTR, ldrcntr)
    c.poke32(FLAG, flag)
    c.pr = 0x12345678
    sp = c.r[15]
    c.call(ISR, (), pr=None)
    return (c.peek32(LDINTR), c.peek32(LDRCNTR), c.peek32(FLAG), c.r[15] == sp), \
           (c.peek32(VS), c.peek32(CNT_VS), c.peek32(CNT_FR)), all(c.r[k] == v for k, v in SENT.items())


for status in (0, 1, 2, 3, 0x7b):           # bit 2 clear: the stock early return, nothing counted
    for flag in (0, 1):
        got, cnt, kept = isr(IMG, 5, status, flag)
        want, _, _ = isr(INIMG, 5, status, flag)
        check(got == want and cnt == (5, 100, 50) and kept, f"status {status:#x} flag {flag}: as stock")
for status in (4, 5, 0x7f):
    for flag in (0, 1, 2):
        for ldr in (0, 2, 0x00010002):
            want, _, _ = isr(INIMG, 0, status, flag, ldr)       # the stock flip (a frame waiting)
            for vs in (0, 1, 2, 5):
                got, cnt, kept = isr(IMG, vs, status, flag, ldr)
                flip = flag == 1 and vs + 1 >= 2
                exp = ((want[0], ldr ^ 2, 0, True) if flip else (want[0], ldr, flag, True))
                check(got == exp and kept and cnt == ((0 if flip else vs + 1), 101, 50 + flip) and
                      (not flip or got == want),
                      f"status {status:#x} flag {flag} LDRCNTR {ldr:#x} since {vs}: {got} {cnt}, want flip {flip}")

# ------------------------------------------------------------------------------------------------ frame by frame
print("frames over 2 s")


def frames(app, render_refreshes, n=120):
    """the GUI loop's pattern: a frame is requested `render_refreshes` refreshes after the previous one was shown (or
    after the start), then waits; returns the refreshes at which frames were shown"""
    c = cpu(app)
    c.poke32(LDRCNTR, 0)
    shown, request_at = [], render_refreshes
    for t in range(1, n + 1):
        if request_at == t:
            c.poke32(FLAG, 1)                      # FUN_08d78b48 after the render
        c.poke32(LDINTR, 0x00000404)
        c.r[15] = 0x0fff0000
        c.call(ISR, ())
        if c.peek32(FLAG) == 0 and request_at is not None and request_at <= t:
            shown.append(t)
            request_at = t + render_refreshes    # the next render starts right after the flip
    return shown


gaps = lambda s: sorted(set(b - a for a, b in zip(s, s[1:])))
check(gaps(frames(IMG, 1)) == [2], f"quick render: a frame every 2 refreshes {gaps(frames(IMG, 1))}")
check(gaps(frames(IMG, 2)) == [2], f"2-refresh render: every 2 {gaps(frames(IMG, 2))}")
check(gaps(frames(IMG, 3)) == [3], f"slow render: every 3 {gaps(frames(IMG, 3))}")
check(gaps(frames(INIMG, 1)) == [1], "(the input: a quick render at every refresh)")
c = cpu()
for t in range(10):
    c.poke32(LDINTR, 0x00000404); c.r[15] = 0x0fff0000; c.call(ISR, ())
check(c.peek32(CNT_VS) == 10 and c.peek32(CNT_FR) == 0, "counters: 10 refreshes, no frame")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
