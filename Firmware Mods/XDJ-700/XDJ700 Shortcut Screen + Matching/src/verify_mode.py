#!/usr/bin/env python3
"""Verify stage 3 (the shortcut screen as a screen mode) in the SH-4 emulator, against the stock app:
* keys, with the firmware's own key-table init (FUN_08db1f40), key state machine (FUN_08db1f82, run for all 12 slots
  every tick as the panel task's mapper does), dispatcher (FUN_08db2046), stage clear (FUN_08db2096) and the REAL stock
  REKORDBOX handler FUN_08db2266 (only its pre-step FUN_08db4342, its source select FUN_08dab0d8 and its log
  FUN_08dc5f24 stubbed; the select lights the button). The other stock key handlers are modelled: they log and clear
  every key's stage, as each of them does (FUN_08db2096). The button's look is the display task's builder through its
  literal 0x08dc8d88 (stock FUN_08dcf984, or rb_state in front of it), with the stock builder's rekordbox word modelled
  as lit + 2 x the raw key bit (checked against the real builder first).
  sc_keyinit puts sc_key in slot 0 (REKORDBOX) and sc_back in slot 10 (BACK), keeps their stock handlers and leaves
  the 10 others stock. The REKORDBOX / -SHORTCUT key:
  - stock: the source select once, at the press; the pressed look while held;
  - a short press (also 166 ticks, in UI modes 1, 2, 6, 7, 11): the stock handler once, at the RELEASE; no pressed look
    while held, the pressed look for RB_PULSE display cycles from the release (with the source's lit), then lit;
  - a long press (167 ticks = stage 2; also 700 ticks = stage 3; UI modes 1, 2, 6, 7, 11): UI mode 10 once, remembering
    the mode; no stock handler and no change of the key's look (never pressed, lit as it was) while held, at its
    release and after BACK; BACK returns to the mode;
  - BACK while REKORDBOX is still held, then its release: nothing of the key's own;
  - another key during the hold: before the threshold the other key takes the press (REKORDBOX does nothing, as the
    stock handlers' stage clear decides); after the screen opened, the lost release does not swallow the next short or
    long press;
  - UI mode 10: a long press does nothing, a short one (the panel key only: the touch button is under the screen,
    whose touch handler owns the touch) is the stock function at its release;
  - a lost release ('fired' left set, or the stages cleared while held as GO_PLAYMODE does): the next short press
    reaches the stock handler at its release, the next long press opens; also when the UI task first looks at the next
    press at stage 2 (rb_state clears a 'fired' whose key is up with no stage);
  - the UI task first looking at a long press after its release: it opens then, no stock handler;
  - the display task (rb_state, its look and its 'fired' clear) run between any two instructions of the UI task's key
    handling (a short press's release, the opening, a long press's release, the release after BACK, a press after a
    lost release): always the result without it (no second opening after BACK, one pressed pulse);
  - the touch path: the finger that long-pressed the button (stock region 5) acts on no tile of the screen it opened;
    its next tap does; so does any finger already down when the screen takes the touch (the stock
    handler holds a region: 0x1d slid off the button, also with the screen opened late at the release; PERFORM's tap
    that sets mode 10 back without sc_open); a lift outside mode 10 ends a touch of ours (no stale owner after a
    return); the rig's stock-touch model sets REGION_VAR 0x1e at a report without a touch, as the real FUN_08dd0128;
  - BACK: held 400 ticks in mode 10 = one return; its lost release (a REKORDBOX tap's stage clear while
    it was held) does not swallow the next BACK, also when the UI task first sees it after its first tick (rb_state
    clears 'held' once BACK is up with no stage); the display task between any two instructions of its dispatch;
  (one display cycle per panel tick here; on the player about 10 ticks make a display cycle - the look checks count
  display cycles)
  BACK in UI mode 10 returns to that mode, swallowing the press; BACK in any other mode and every other key make
  exactly the stock calls;
* the display mode (FUN_08db1ba0, the hooked entry): 24 in UI mode 10, as stock in UI modes 0..9; the mode check of
  the UI task's MODE_CHANGE keeps 10 (stock: 1..7, else 0);
* the screen manager's apply (FUN_08dd2c0e, run with the patched tables): display mode 24 hides perform / main / list
  and calls their exit functions, shows the shortcut panel and calls its enter function, which moves it right below
  the dialog panel in the screen stack; display mode 2 (main) is as in stock and hides the shortcut panel;
* the screen table = stock + the shortcut screen; the record table = stock + display mode 24 = the MK2's record 30.
usage: verify_mode.py <stock app> <patched app> <xdj1000mk2 app>     (reads <patched app>.syms.json)"""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
KEY_TABLE, KEY_INIT, KEY_STATE, KEY_DISPATCH = 0x0ba39730, 0x08db1f40, 0x08db1f82, 0x08db2046
GETNODE, SETMODE, DMODE_FN, APPLY = 0x08db57b4, 0x08dab058, 0x08db1ba0, 0x08dd2c0e
UISTATE, DISPSTATE, MGR = 0x0ba371d4, 0x0ba39a60, 0x0e7369e8
STOCK_SCREENS, STOCK_RECORDS = 0x08e637fc, 0x08e6384c
FAKE = 0x0c900000                                       # fake objects, 0x100 apart
# the REKORDBOX key and its button
KEY_INIT_LIT, STAGE_CLEAR, RB_STOCK = 0x08daaac4, 0x08db2096, 0x08db2266
RB_PRE, SRC_SEL, RB_LOG = 0x08db4342, 0x08dab0d8, 0x08dc5f24     # the stock handler's pre-step, source select, log
BUILD_LIT, BUILD, NAVST, RB_LIT = 0x08dc8d88, 0x08dcf984, 0x0c0e6d78, 0x0c0ccb84
BUILD_GETTERS = (0x08d4de08, 0x08d4deba, 0x08d4d3f2, 0x08d4ddfc, 0x08d39c0a)   # the builder's other buttons' getters
RAW, REGION_VAR, TOUCH_FN = 0x0b6c7a28, 0x0c0e75bc, 0x08dd0128
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


def cpu_for(path):
    img = bytearray(open(path, 'rb').read())
    c = CPU(img)
    c.ram.update({DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])})
    c.r[15] = 0x0fff0000
    return c


def run(c, fn, args=()):
    c.steps = 0
    c.r[15] = 0x0fff0000
    c.trace.clear(); c.writes.clear()
    return c.call(fn, list(args), max_steps=400_000)


syms = json.load(open(sys.argv[2] + '.syms.json'))
mk2 = open(sys.argv[3], 'rb').read()
ref = cpu_for(sys.argv[1])
c = cpu_for(sys.argv[2])
log = []
V = syms['VARS']                         # [fired, stock REKORDBOX, stock BACK, prev mode, back held, ...]

# ---------------------------------------------------------------- keys
run(ref, KEY_INIT)
stock_tab = [ref.peek32(KEY_TABLE + 16 * k + 12) for k in range(12)]
assert len(set(stock_tab)) == 12 and stock_tab[0] == RB_STOCK
run(c, syms['sc_keyinit'])
tab = [c.peek32(KEY_TABLE + 16 * k + 12) for k in range(12)]
want_tab = list(stock_tab); want_tab[0] = syms['sc_key']; want_tab[10] = syms['sc_back']
check(tab == want_tab, "slot 0 = sc_key, slot 10 = sc_back, the other 10 keys stock")
check((c.peek32(V + 4), c.peek32(V + 8)) == (stock_tab[0], stock_tab[10]), "the stock REKORDBOX and BACK handlers kept")
run(c, syms['sc_keyinit'])
check([c.peek32(KEY_TABLE + 16 * k + 12) for k in range(12)] == want_tab and
      (c.peek32(V + 4), c.peek32(V + 8)) == (stock_tab[0], stock_tab[10]), "a second init changes nothing")
check(c.peek32(KEY_INIT_LIT) == syms['sc_keyinit'], "the UI task's key-table init literal -> sc_keyinit")


class Rig:
    """one app: every tick the state machine for the 12 slots (the panel task), the dispatcher when an event is pending
    (the UI task; events coalesce while it does not run), one display cycle (the button's look)"""

    def __init__(self, path, patched):
        self.c = cc = cpu_for(path)
        self.patched, self.log, self.looks, self.t, self.pend = patched, [], [], 0, 0
        cc.stubs.update({SETMODE: self.setmode, SRC_SEL: self.select, RB_PRE: self.ret0, RB_LOG: self.ret0,
                         BUILD: self.build, syms['TOUCH_PREV'] if patched else TOUCH_FN: self.stock_touch})
        cc.stubs.update({a: self.ret0 for a in BUILD_GETTERS})
        run(cc, cc.peek32(KEY_INIT_LIT))                 # the UI task's key-table init (sc_keyinit when patched)
        self.tab = [cc.peek32(KEY_TABLE + 16 * k + 12) for k in range(12)]
        for k in range(1, 12):                          # the other stock handlers (model); sc_back stays real, its
            cc.stubs[stock_tab[k]] = self.model(k)      # stock tail is the model
        self.look_fn = cc.peek32(BUILD_LIT)

    def ret0(self, cc):
        cc.r[0] = 0

    def model(self, k):
        def f(cc):
            self.log.append((self.t, 'stock', k))
            for j in range(12):
                cc.poke32(KEY_TABLE + 16 * j + 8, 0)
            cc.r[0] = 0
        return f

    def setmode(self, cc):               # the UI task applies the queued mode change before the next key event
        self.log.append((self.t, 'setmode', cc.r[4])); cc.poke32(UISTATE, cc.r[4]); cc.r[0] = 1

    def select(self, cc):                # the stock function: source 4 (rekordbox), the button lit
        self.log.append((self.t, 'select', cc.r[4])); cc.poke32(RB_LIT, 1); cc.r[0] = 1

    def stock_touch(self, cc):           # (model) the stock handler's report without a touch: no region held (0x1e,
        self.log.append((self.t, 'stock-touch', cc.r[4])); cc.r[0] = 0     # checked against the real FUN_08dd0128)
        if cc.r[4] == 0:
            cc.poke32(REGION_VAR, 0x1e)

    def build(self, cc):                 # the stock builder's rekordbox word (model): lit + 2 x the raw key bit
        cc.poke32(cc.r[4] + 8, (cc.peek32(RB_LIT) & 1) + 2 * ((cc.rb(RAW + 0x66) >> 4) & 1)); cc.r[0] = 0

    def look(self):                      # one display cycle: the builder through its literal (stock or rb_state)
        cc = self.c
        if self.look_fn in cc.stubs:
            cc.r[4] = NAVST; cc.stubs[self.look_fn](cc)
        else:
            run(cc, self.look_fn, [NAVST])
        return cc.peek32(NAVST + 8)

    def reset(self, mode=1, lit=0, fired=None):
        cc = self.c
        cc.poke32(UISTATE, mode); cc.poke32(RB_LIT, lit); cc.wb(RAW + 0x66, 0); cc.poke32(REGION_VAR, 0x1e)
        for k in range(12):
            for o in (0, 4, 8):
                cc.poke32(KEY_TABLE + 16 * k + o, 0)
        if self.patched:
            cc.poke32(V, 0 if fired is None else fired); cc.poke32(V + 16, 0)
            if 'RB_PULSE_VAR' in syms:
                cc.wb(syms['RB_PULSE_VAR'], 0)
        self.log, self.looks, self.t, self.pend = [], [], 0, 0

    def panel(self, down):               # the panel task's part of a tick
        cc = self.c
        self.t += 1
        cc.wb(RAW + 0x66, 0x10 if 0 in down else 0)      # the raw key bit (the builder reads it)
        for k in range(12):
            self.pend |= run(cc, KEY_STATE, [k, 1 if k in down else 0])

    def tick(self, n, down=(), dispatch=True, display=True):
        cc = self.c
        for _ in range(n):
            self.panel(down)
            if dispatch and self.pend:
                self.pend = 0
                run(cc, KEY_DISPATCH, [0])
            if display:
                self.looks.append(self.look())
        return self

    def snap(self):                      # from here every byte written (code, stubs) is journalled for restore()
        cc, undo = self.c, {}
        def wb(a, v):
            p = cc.phys(a)
            if p not in undo:
                undo[p] = CPU.rb(cc, p)
            CPU.wb(cc, p, v)
        cc.wb, self.undo = wb, undo
        return (self.t, self.pend, list(self.log), list(self.looks))

    def restore(self, s):
        cc = self.c
        for p, v in self.undo.items():
            CPU.wb(cc, p, v)
        self.undo.clear()
        self.t, self.pend, self.log, self.looks = s[0], s[1], list(s[2]), list(s[3])

    def unsnap(self):                    # the journal off (the state as it is now)
        del self.c.wb

    def dispatch_preempted(self, at):
        """the UI task's dispatch, the display task (one cycle, on its own stack) run between its instructions `at` and
        `at` + 1 (a delay slot goes with its branch, as on the CPU); returns the number of instructions"""
        cc = self.c
        self.pend = 0
        cc.steps, cc.r[15], cc.r[4], cc.pr, cc.pc = 0, 0x0fff0000, 0, RET_SENTINEL, KEY_DISPATCH
        cc.trace.clear(); cc.writes.clear()
        n = 0
        while cc.pc != RET_SENTINEL:
            if n == at:
                st = {a: getattr(cc, a) for a in ('pc', 'pr', 'T', 'macl', 'mach', 'Q', 'M', 'gbr', 'fpscr', 'steps')
                      if hasattr(cc, a)}
                regs = list(cc.r)
                cc.r[15] = 0x0ffe0000
                if self.look_fn in cc.stubs:
                    cc.r[4] = NAVST; cc.stubs[self.look_fn](cc)
                else:
                    cc.call(self.look_fn, [NAVST], max_steps=400_000)
                self.looks.append(cc.peek32(NAVST + 8))
                cc.r[:] = regs
                for a, v in st.items():
                    setattr(cc, a, v)
            cc.step(); n += 1
            assert cc.steps < 400_000
        return n

    def press(self, n, key=0, mode=None, lit=None, rest=6):
        if mode is not None or lit is not None:
            self.reset(1 if mode is None else mode, 0 if lit is None else lit)
        else:
            self.log, self.looks, self.t = [], [], 0
        self.tick(n, {key}).tick(rest)
        return list(self.log)

    def fired(self):
        return self.c.peek32(V) if self.patched else 0

    def stage(self, k=0):
        return self.c.peek32(KEY_TABLE + 16 * k + 8)


kr, kc = Rig(sys.argv[1], False), Rig(sys.argv[2], True)
PULSE = syms.get('RB_PULSE', 3)
pressed = lambda looks: [i + 1 for i, s in enumerate(looks) if s & 2]      # the ticks the button looks pressed
SEL = lambda t: (t, 'select', 4)
OPEN = lambda t: (t, 'setmode', 10)

print('the button look: rb_state (or the stock builder) with the REAL builder FUN_08dcf984 behind it')
for rg, name in ((kr, 'stock'), (kc, 'patched')):
    cc = rg.c
    cc.stubs.pop(BUILD)
    got = []
    for raw, lit in ((0, 0), (1, 0), (0, 1), (1, 1)):
        cc.wb(RAW + 0x66, 0x10 * raw); cc.poke32(RB_LIT, lit)
        got.append(rg.look())
    cc.stubs[BUILD] = rg.build
    want = [0, 2, 1, 3] if name == 'stock' else [0, 0, 1, 1]
    check(got == want, f"{name}: (raw, lit) (0,0) (1,0) (0,1) (1,1) -> {got} (want {want}: "
                       f"{'lit + 2 x the raw key bit' if name == 'stock' else 'lit only: no pressed look of the held key'})")
cc = kr.c
cc.stubs.pop(BUILD)
model_ok = True
for raw in (0, 1):
    for lit in (0, 1):
        cc.wb(RAW + 0x66, 0x10 * raw); cc.poke32(RB_LIT, lit); a = kr.look()
        cc.stubs[BUILD] = kr.build; b = kr.look(); cc.stubs.pop(BUILD)
        model_ok = model_ok and a == b
cc.stubs[BUILD] = kr.build
check(model_ok, "the builder model (lit + 2 x raw) = the real FUN_08dcf984's rekordbox word")

print('stock REKORDBOX (the real FUN_08db2266)')
for n in (3, 400):
    ev = kr.press(n, mode=1)
    check(ev == [SEL(1)] and pressed(kr.looks) == list(range(1, n + 1)),
          f"stock, {n}-tick press: the source select once, at the press; pressed look while held: {ev}")

print('short press: the stock function and the pressed look once, at the release')
for mode in (1, 2, 6, 7, 11):
    for n in (3, 166):
        ev = kc.press(n, mode=mode)
        pl = pressed(kc.looks)
        check(ev == [SEL(n + 1)] and pl == list(range(n + 1, n + 1 + PULSE)) and kc.looks[-1] == 1 and
              kc.c.peek32(UISTATE) == mode and kc.fired() == 0,
              f"UI mode {mode}, {n} ticks: the stock handler once at the release (tick {n + 1}) {ev}; pressed look "
              f"ticks {pl[:1]}..{pl[-1:]} ({len(pl)}), then lit")
kc.press(3, mode=1, lit=1)
check(pressed(kc.looks) == [4, 5, 6] and kc.looks[:3] == [1, 1, 1],
      f"short press, the source already selected: lit while held, pressed from the release: {kc.looks}")
kc.reset(); kc.tick(5, {0}).tick(5).tick(5, {0}).tick(5)
check(kc.log == [SEL(6), SEL(16)], f"two taps: the stock handler at each release {kc.log}")

print('the threshold: 166 ticks short, 167 long')
ev = kc.press(166, mode=1)
check(ev == [SEL(167)], f"166 ticks: short (the stock handler at the release) {ev}")
ev = kc.press(167, mode=1)
check(ev == [OPEN(167)] and kc.fired() == 0 and kc.stage() == 0 and not pressed(kc.looks) and set(kc.looks) == {0},
      f"167 ticks: UI mode 10 at tick 167, nothing at the release, never pressed, not lit {ev}")

print('long press: SHORTCUT once; nothing of the key\'s own at its release or after BACK')
for mode in (1, 2, 6, 7, 11):
    for lit in (0, 1):
        ev = kc.press(400, mode=mode, lit=lit)
        ok = ev == [OPEN(167)] and kc.c.peek32(V + 12) == mode and kc.fired() == 0 and kc.stage() == 0
        looks = set(kc.looks)
        ev2 = kc.press(3, 10)
        check(ok and looks == {lit} and ev2 == [(1, 'setmode', mode)] and set(kc.looks) == {lit},
              f"UI mode {mode}, lit {lit}: open at tick 167, back-mode {mode}, release swallowed {ev}; the look stays "
              f"{sorted(looks)}; BACK -> {ev2}, the look {sorted(set(kc.looks))}")
ev = kc.press(700, mode=1)
check(ev == [OPEN(167)] and kc.fired() == 0 and kc.stage() == 0, f"700 ticks (stage 3): one opening {ev}")
kc.press(3, 10)

print('BACK while REKORDBOX is still held')
kc.reset(1); kc.tick(200, {0}).tick(5, {0, 10}).tick(20, {0}).tick(5)
ev = list(kc.log)
check(ev == [OPEN(167), (201, 'setmode', 1)] and kc.fired() == 0 and kc.stage() == 0 and set(kc.looks) == {0},
      f"open, BACK -> mode 1, then the REKORDBOX release: nothing, never pressed {ev}")
ev = kc.press(3)
check(ev == [SEL(4)], f"  the next short press: the stock handler at its release {ev}")

print('another key during the hold')
kc.reset(1); kc.tick(50, {0}).tick(5, {0, 4}).tick(20, {0}).tick(5)
check(kc.log == [(51, 'stock', 4)] and not pressed(kc.looks) and kc.fired() == 0,
      f"BROWSE before the threshold: BROWSE takes the press (its stage clear), REKORDBOX does nothing {kc.log}")
ev = kc.press(3)
check(ev == [SEL(4)], f"  the next short press: the stock handler at its release {ev}")
kc.reset(1); kc.tick(200, {0}).tick(5, {0, 4}).tick(20, {0}).tick(5)
ev0 = list(kc.log)
kc.c.poke32(UISTATE, 1)                  # (BROWSE switched the mode)
ev = kc.press(3)
check(ev0 == [OPEN(167), (201, 'stock', 4)] and ev == [SEL(4)],
      f"BROWSE after the screen opened (the release lost), then a short press: the stock handler {ev0} / {ev}")
kc.reset(1); kc.tick(200, {0}).tick(5, {0, 4}).tick(20, {0}).tick(5)
kc.c.poke32(UISTATE, 1)
ev = kc.press(400)
check(ev == [OPEN(167)], f"  ... or a long press: it opens {ev}")

print('UI mode 10 (the screen open)')
ev = kc.press(400, mode=10)
check(ev == [] and kc.fired() == 0 and kc.stage() == 0, f"a long press: nothing {ev}")
ev = kc.press(3, mode=10)
check(ev == [SEL(4)], f"a short press (the panel key only): the stock function at its release {ev}")
kc.reset(10); kc.c.poke32(syms['TVARS'], 0); kc.log = []
for touching, x, y in ((1, 50, 95), (1, 50, 95), (0, 0, 0)):
    run(kc.c, syms['sc_touch'], [touching, x, y, RAW])
check(kc.c.rb(RAW + 0x66) & 0x10 == 0 and [e[1] for e in kc.log] == ['stock-touch'] and kc.log[0][2] == 0,
      f"a touch on the button's place: the screen's (no key bit, the stock touch handler only for the lift) {kc.log}")

print('T3-10: a lost release')
ev = (kc.reset(1, fired=1), kc.press(3))[1]
check(ev == [SEL(4)] and kc.fired() == 0, f"'fired' left set, a short press: the stock handler at its release {ev}")
ev = (kc.reset(1, fired=1), kc.press(400))[1]
check(ev == [OPEN(167)], f"'fired' left set, a long press: it opens {ev}")
kc.reset(1); kc.tick(200, {0})
run(kc.c, STAGE_CLEAR); kc.c.poke32(UISTATE, 1)                         # GO_PLAYMODE while held: setmode(1), clear
kc.tick(50, {0}).tick(5)
ev0 = list(kc.log)
ev = kc.press(3)
ev2 = kc.press(400)
check(ev0 == [OPEN(167)] and ev == [SEL(4)] and ev2 == [OPEN(167)],
      f"the stages cleared while held after the opening: the next short press {ev}, the next long press {ev2}")
kc.reset(1); kc.tick(200, {0}); run(kc.c, STAGE_CLEAR); kc.c.poke32(UISTATE, 1)
kc.tick(50, {0}).tick(5)                                                # (the key up: rb_state clears 'fired')
kc.log, kc.t = [], 0
kc.tick(170, {0}, dispatch=False).tick(30, {0}).tick(5)
check(kc.log == [OPEN(171)], f"... and the UI task first sees the next press at stage 2: it opens {kc.log}")
kc.reset(1, fired=1); kc.tick(170, {0}, dispatch=False, display=False).tick(30, {0}).tick(5)
print(f"  info: 'fired' left set AND the display + UI tasks both first look at the next press at stage 2 (0.5 s of "
      f"both stalled): {kc.log or 'that press lost'}; 'fired' after it {kc.fired()}")

print('the UI task late')
kc.reset(1); kc.tick(166, {0}).tick(1, {0}, dispatch=False).tick(1, dispatch=False).tick(4)
check(kc.log == [OPEN(169)] and kc.fired() == 0 and kc.stage() == 0,
      f"stage 2 first seen after the release: it opens then, no stock handler {kc.log}")
kc.press(3, 10)
kc.reset(1, fired=1); kc.tick(20, {0}, dispatch=False).tick(1, dispatch=False).tick(4)
check(kc.log == [SEL(22)] and kc.fired() == 0, f"a short press first seen at its release, 'fired' left set: the "
                                                 f"stock handler {kc.log}")

print('the display task (rb_state: the look, the T3-10 clear) between any two instructions of the key handling')


def preempt_all(name, setup, event_down, rest, want):
    """setup, the panel task's tick with the event, then the UI task's dispatch with one display cycle between its
    instructions k and k + 1, for every k; then `rest` [(ticks, keys down)]; want() -> None or what is wrong"""
    kc.reset(1); setup()
    kc.panel(event_down)
    s0 = kc.snap()
    n = kc.dispatch_preempted(-1)
    bad = []
    for at in range(-1, n):
        kc.restore(s0)
        kc.dispatch_preempted(at)
        for ticks, down in rest:
            kc.tick(ticks, down)
        w = want()
        if w:
            bad.append((at, w))
    kc.unsnap()
    check(not bad, f"{name}: the display cycle after each of its {n} instructions: "
                   f"{bad[:2] if bad else 'always as without it'}")


def want_log(events, mode, pulse=None):
    def f():
        if kc.log != events or kc.fired() or kc.stage() or kc.c.peek32(UISTATE) != mode:
            return f"{kc.log} fired {kc.fired()} stage {kc.stage()} mode {kc.c.peek32(UISTATE)}"
        if pulse is not None and len(pressed(kc.looks)) != pulse:
            return f"pressed look {len(pressed(kc.looks))} cycles"
    return f


preempt_all("a short press's release", lambda: kc.tick(3, {0}), (), [(6, ())], want_log([SEL(4)], 1, PULSE))
preempt_all("a long press's stage 2 (the opening)", lambda: kc.tick(166, {0}), {0}, [(5, {0}), (5, ())],
            want_log([OPEN(167)], 10))
preempt_all("a long press's release", lambda: kc.tick(200, {0}), (), [(5, ())], want_log([OPEN(167)], 10))
preempt_all("BACK while REKORDBOX held, then the REKORDBOX release",
            lambda: kc.tick(200, {0}).tick(5, {0, 10}).tick(20, {0}), (), [(5, ())],
            want_log([OPEN(167), (201, 'setmode', 1)], 1))
preempt_all("the first tick of a press after a lost release ('fired' left set)", lambda: kc.c.poke32(V, 1), {0}, [],
            lambda: None if kc.fired() == 0 and kc.stage() == 1 and kc.log == [] else
            f"fired {kc.fired()} stage {kc.stage()} {kc.log}")         # (cleared: it opens at stage 2, above)

print('the touch path: a finger already down when the screen takes the touch')
ref.poke32(REGION_VAR, 0x1d); run(ref, TOUCH_FN, [0, 0, 0, RAW])
check(ref.peek32(REGION_VAR) == 0x1e, "the real stock FUN_08dd0128, a report without a touch: REGION_VAR = 0x1e "
                                      "(no region held; the rig's stock-touch model does the same)")
T, tiles = syms['TVARS'], syms['tiles']
hit = lambda x, y: next((i for i, t in enumerate(tiles) if t[0] <= x < t[2] and t[1] <= y < t[3]), -1)
tv = lambda: struct.unpack('<iiii', struct.pack('<4I', *(kc.c.peek32(T + 4 * i) for i in range(4))))
tv0 = lambda: [kc.c.poke32(T + 4 * i, v & 0xffffffff) for i, v in enumerate((0, -1, 0, -1))]   # no touch, none pending
x0, y0 = 50, 95                          # on the button (region 5: 18,76 68x81) and over a tile of the screen
x1, y1 = next((x, y) for y in range(60, 300, 5) for x in range(100, 460, 5)
              if hit(x, y) >= 0 and hit(x, y) != hit(x0, y0) and tiles[hit(x, y)][6])
for region, want_pend in ((5, -1), (0x1d, -1), (0x1e, hit(x0, y0))):
    kc.reset(1); kc.c.poke32(REGION_VAR, region)
    kc.tick(200, {0})                    # the long press opens the screen (sc_open)
    owner = kc.c.peek32(T)
    for _ in range(3):
        run(kc.c, syms['sc_touch'], [1, x0, y0, RAW])
    pend = struct.unpack('<i', struct.pack('<I', kc.c.peek32(T + 12)))[0]
    run(kc.c, syms['sc_touch'], [0, 0, 0, RAW])
    kc.c.poke32(T + 12, 0xffffffff)
    run(kc.c, syms['sc_touch'], [1, x1, y1, RAW])
    pend2 = struct.unpack('<i', struct.pack('<I', kc.c.peek32(T + 12)))[0]
    run(kc.c, syms['sc_touch'], [0, 0, 0, RAW])
    kc.tick(5)
    what = {5: '(the finger on the button)', 0x1d: '(the finger slid off the button, still down: stock dead region)',
            0x1e: '(no finger: the panel key)'}[region]
    check(pend == want_pend and pend2 == hit(x1, y1),
          f"region {region:#x} {what} at the opening: the finger at ({x0},{y0}) over tile {hit(x0, y0)} -> pending "
          f"{pend} (want {want_pend}); the next tap at ({x1},{y1}) -> tile {pend2}")
# the UI task late: the press first seen at its release (it opens then), the finger slid off the button after the
# threshold and still down (the stock handler's dead region 0x1d)
kc.reset(1); tv0(); kc.c.poke32(REGION_VAR, 5)
kc.tick(166, {0}).tick(1, {0}, dispatch=False)
kc.c.poke32(REGION_VAR, 0x1d)            # (slid off the button: the key's bit goes, the finger stays)
kc.tick(1, dispatch=False).tick(3)
ev = list(kc.log)
for _ in range(3):
    run(kc.c, syms['sc_touch'], [1, x0 + 40, y0, RAW])
pend = tv()[3]
run(kc.c, syms['sc_touch'], [0, 0, 0, RAW])
run(kc.c, syms['sc_touch'], [1, x1, y1, RAW])
pend2 = tv()[3]
run(kc.c, syms['sc_touch'], [0, 0, 0, RAW]); kc.c.poke32(T + 12, 0xffffffff)
check(ev == [OPEN(169)] and pend == -1 and pend2 == hit(x1, y1),
      f"UI task late, opened at the release {ev} with the finger slid off to ({x0 + 40},{y0}) (tile "
      f"{hit(x0 + 40, y0)}) and still down: pending {pend}; after its lift a tap -> tile {pend2}")
# UI mode 10 set again without sc_open, the finger still down: PERFORM restores the mode it saved (0x08db25c6; in mode
# 10 Key Shift's MASTER TEMPO long press pulses PERFORM), and the tap on PERFORM (stock region 4, 642,10 134x55) that
# did it is still down over TRACK (616..771 x 32..87)
kc.reset(10); tv0()
kc.c.poke32(REGION_VAR, 4)
for _ in range(3):
    run(kc.c, syms['sc_touch'], [1, 700, 40, RAW])
pend = tv()[3]
run(kc.c, syms['sc_touch'], [0, 0, 0, RAW])
run(kc.c, syms['sc_touch'], [1, 700, 40, RAW])
pend2 = tv()[3]
run(kc.c, syms['sc_touch'], [0, 0, 0, RAW]); kc.c.poke32(T + 12, 0xffffffff)
check(pend == -1 and pend2 == hit(700, 40) >= 0,
      f"UI mode 10 back (PERFORM's saved mode) with the PERFORM tap still down at (700,40): pending {pend} (TRACK "
      f"{hit(700, 40)} would jump); its next tap there -> tile {pend2}")
# the screen left with the finger down, the lift outside mode 10, then mode 10 back without sc_open
kc.reset(10); tv0()
run(kc.c, syms['sc_touch'], [1, x1, y1, RAW])
kc.c.poke32(T + 12, 0xffffffff)
own1 = tv()[0]
kc.c.poke32(UISTATE, 7)
run(kc.c, syms['sc_touch'], [1, x1, y1, RAW])
run(kc.c, syms['sc_touch'], [0, 0, 0, RAW])
st = tv()
kc.c.poke32(UISTATE, 10)
run(kc.c, syms['sc_touch'], [1, x1, y1, RAW])
pend2 = tv()[3]
run(kc.c, syms['sc_touch'], [0, 0, 0, RAW]); kc.c.poke32(T + 12, 0xffffffff)
check(own1 == 1 and st[:3] == (0, -1, 0) and pend2 == hit(x1, y1),
      f"the screen left (UI mode 7) with a touch of ours down, lifted there: owner {own1} -> {st[0]} (pressed "
      f"{st[1]}, over {st[2]}); mode 10 back without sc_open: the first tap -> tile {pend2}")

print("BACK: a long hold, and its lost release (the T3-10 twin, T3-16 review)")
ev = (kc.reset(10), kc.c.poke32(V + 12, 2), kc.press(400, 10))[2]
check(ev == [(1, 'setmode', 2)] and kc.c.peek32(V + 16) == 0,
      f"BACK held 400 ticks in UI mode 10: back to mode 2 once, nothing at stage 2 / 3 or the release {ev}")
kc.reset(1); kc.tick(200, {0}).tick(5)                   # open
kc.tick(5, {10})                                         # BACK: back to mode 1, its 'held' flag set
kc.tick(3, {10, 0}).tick(3, {10})                        # a REKORDBOX tap meanwhile: its release, the stock handler
held = kc.c.peek32(V + 16)                               # clears every stage (BACK's too: its release is lost)
kc.tick(5)                                               # BACK up, no event
ev0 = list(kc.log)
kc.log, kc.t = [], 0
kc.tick(200, {0}).tick(5)                                # open again
kc.tick(3, {10}, dispatch=False).tick(5, {10}).tick(5)   # BACK, the UI task first looks at tick 4
check(ev0 == [OPEN(167), (206, 'setmode', 1), SEL(214)] and held == 1 and
      kc.log == [OPEN(167), (209, 'setmode', 1)] and kc.c.peek32(UISTATE) == 1 and kc.c.peek32(V + 16) == 0,
      f"BACK's release lost (a REKORDBOX tap's stage clear while it was held: {ev0}, held {held}); the next BACK, first "
      f"seen at its 4th tick: back to mode 1 {kc.log}")
preempt_all("BACK in UI mode 10, held 400 ticks", lambda: (kc.c.poke32(UISTATE, 10), kc.c.poke32(V + 12, 1)), {10},
            [(400, {10}), (5, ())], want_log([(1, 'setmode', 1)], 1))

print('every other key and BACK outside the screen: the stock calls')
for mode in (1, 2, 3, 6, 7):
    want = kr.press(3, 10, mode=mode)
    ev = kc.press(3, 10, mode=mode)
    check(ev == want and want, f"BACK in UI mode {mode}: the stock calls {ev}")
for key in [k for k in range(12) if k not in (0, 10)]:
    ok = True
    for mode in (1, 10):
        for ticks in (3, 400):
            want = kr.press(ticks, key, mode=mode)
            ev = kc.press(ticks, key, mode=mode)
            ok = ok and ev == want and bool(want)
    check(ok, f"key {key}: the stock calls in UI modes 1 and 10, tap and long hold")

# ---------------------------------------------------------------- display mode of the UI mode
bad = []
for mode in range(0, 10):
    ref.poke32(UISTATE, mode); c.poke32(UISTATE, mode)
    a, b = run(ref, DMODE_FN), run(c, DMODE_FN)
    if a != b:
        bad.append((mode, a, b))
c.poke32(UISTATE, 10)
dm10 = run(c, DMODE_FN)
check(not bad, f"display mode of UI modes 0..9 as stock{'' if not bad else ' ' + str(bad)}")
check(dm10 == 24, f"display mode of UI mode 10 = {dm10} (24)")

norm = c.peek32(0x08dcd978)
got = [run(c, norm, [m]) for m in range(0, 13)]
want = [run(ref, 0x08db85d8, [m]) for m in range(0, 13)]
check(norm == syms['sc_norm'] and got == [10 if m == 10 else w for m, w in enumerate(want)],
      f"the MODE_CHANGE mode check keeps 1..7 and 10, others 0: {got}")

# ---------------------------------------------------------------- screen and record tables
scr = [struct.unpack_from('<4I', c.img, syms['SCR'] + 16 * i - B) for i in range(6)]
stock_scr = [struct.unpack_from('<4I', ref.img, STOCK_SCREENS + 16 * i - B) for i in range(5)]
check(scr[:5] == stock_scr and scr[5] == (5, syms['PANEL_GI'], syms['sc_enter'], 0),
      f"screen table = stock + {{5, {syms['PANEL_GI']:#x}, sc_enter, -}}")
rec = bytes(c.img[syms['REC6'] - B:syms['REC6'] - B + 0x18 * 25])
check(rec[:0x18 * 24] == bytes(ref.img[STOCK_RECORDS - B:STOCK_RECORDS - B + 0x18 * 24]) and
      struct.unpack_from('<6I', rec, 0x18 * 24)[1:] == struct.unpack_from('<6I', mk2, 0x095f5b1c + 0x18 * 30 - B)[1:]
      and struct.unpack_from('<I', rec, 0x18 * 24)[0] == 5, "record table = stock + display mode 24 (= MK2 record 30, "
                                                            "screen 5)")
check(struct.unpack_from('<H', c.img, 0x08dd2c7c - B)[0] == 0xee06, "the apply loop runs over 6 screens")

# ---------------------------------------------------------------- the screen manager's apply
objs, name = {}, {}
VT, VSTUB = FAKE + 0x2000, FAKE + 0x2100
c.poke32(VT + 0x60, VSTUB)


def vis(cc):
    log.append(('vis', name.get(cc.r[4], hex(cc.r[4])), cc.r[5])); cc.poke32(cc.r[4] + 0xc, cc.r[5]); cc.r[0] = 1


def getnode(cc):
    cc.r[0] = objs.get(cc.r[5] & 0xffff, 0)


STACK, KIDS = FAKE + 0x1000, FAKE + 0x1100
order = [('bg', 0x2c2), ('sc', syms['PANEL_GI']), ('nav', 0x254), ('info', 0x249), ('list', 0x1db), ('main', 0x194),
         ('perform', 0x13f), ('dialog', 0x041), ('keyboard', 0x01f)]
for k, (n, g) in enumerate(order):
    o = FAKE + 0x100 * k
    name[o] = n; objs[g] = o
    c.poke32(o, VT); c.poke32(o + 8, STACK); c.write(o + 6, 2, g)
    c.poke32(KIDS + 4 * k, o)
c.poke32(STACK + 0x24, KIDS); c.write(STACK + 0x2a, 2, len(order))


def kids():
    return [name[c.peek32(KIDS + 4 * k)] for k in range(len(order))]


def fn(tag):
    def f(cc):
        log.append(tag); cc.r[0] = 0
    return f


c.stubs.update({GETNODE: getnode, VSTUB: vis, 0x08dc12f6: fn('x'), 0x08dc1322: fn('y'), 0x08dbd928: fn('z'),
                0x08dc1570: fn('w'), 0x08db5858: fn('w'), syms['SETTEXT']: fn('w'),
                syms['LANG2FONT']: fn('w'), syms['FONTSEL']: fn('w'),   # (SETGROUP, SetText, font: the refresh, verify_touch.py)
                syms['WF_READY']: fn('w'), syms['MS_LOADABLE']: fn('w')})  # (the launchers' availability: verify_touch.py)
for i, s in enumerate(stock_scr):
    c.stubs[s[2]] = fn(f'enter{i}')
    c.stubs[s[3]] = fn(f'exit{i}')
c.poke32(MGR + 0x10, syms['SCR']); c.poke32(MGR + 0x14, syms['REC6'])


def apply(dmode):
    c.poke32(DISPSTATE, 0); c.poke32(DISPSTATE + 4, dmode); c.poke32(DISPSTATE + 0x20, 0)
    del log[:]
    run(c, APPLY, [0, 0])                # FUN_08dd2c0e(_, 0): apply (the selector is r5)
    return [e for e in log if e not in ('x', 'y', 'w')]


ev = apply(24)
check(ev[:9] == [('vis', 'perform', 0), 'exit0', ('vis', 'main', 0), 'exit1', ('vis', 'list', 0), 'exit2', 'exit3',
                 'exit4', ('vis', 'sc', 1)], f"display mode 24: perform / main / list hidden + their exits, the "
                                             f"shortcut panel shown: {ev[:9]}")
check(kids() == ['bg', 'nav', 'info', 'list', 'main', 'perform', 'sc', 'dialog', 'keyboard'],
      f"its enter function: right below the dialog panel in the screen stack {kids()}")
check(('vis', 'info', 1) in ev, "the info bar stays")
ev = apply(2)
check(ev[:9] == [('vis', 'perform', 0), 'exit0', ('vis', 'main', 1), 'enter1', ('vis', 'list', 0), 'exit2', 'exit3',
                 'exit4', ('vis', 'sc', 0)], f"display mode 2 (main) as in stock, the shortcut panel hidden: {ev[:9]}")
print("RESULT:", "MODE OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
