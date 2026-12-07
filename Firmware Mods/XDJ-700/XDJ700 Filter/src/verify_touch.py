#!/usr/bin/env python3
"""Interpreter check of the TRACK FILTER screen's touch model, key strip and numeric keypad (the NXS2's touch
model in the MK2's blue).

usage: verify_touch.py <app.bin> <stage B syms.json>

Runs stage B's own code (sh4emu): the panel task's touch handler `fs_touch` and the display task's refreshes
(`fs_enter` / `fs_enter2` / `fs_enter3`, the page panels' enter functions, with `en_action` / `en_groups` / `en_strip`
in them), every stock routine they call stubbed and logged (GETNODE, SETGROUP, SETIMAGE, SETTEXT, SETMODE, the posts,
the node / panel SetVisible vt+0x14 / vt+0x60, st_z):
[press]   every press tile of the three pages acts at the touch-down: its effect after the first refresh, held 50 more
          calls + refreshes and released: nothing more; its group set at most once, never to a pressed state, never
          back (no colour flash: dark -> light-blue -> dark -> light)
[nav]     the tab of the page shown: pressed (state 3) while held, plain again at the release, no page change;
          RESET: pressed while held (its long press: verify_info)
[stars]   the rating under x (0 left of the first star, else (x - X0) / DX + 1, at most 5) at the touch-down and while
          the touch lasts (y ignored), one RATING send at the release when it changed, none otherwise; a touch that
          began off the bar never rates
[coltab]  MY TAG's column tabs, the whole tab: the open one's tick toggled (the box and the label), another one opens
          (its tick as it is)
[strip]   KEY opens the key strip (P4 shown in front, its key page, the major / minor images of the key's page); a key
          pressed while held, taken at the release on it (F_KEY = 2c / 2c - 1 for all 24, MASTER off, sent); slid off:
          nothing; MINOR / MAJOR; CLOSE at its release; another tile closes and acts; the value again: stays; the rotary
          and the push: nothing (a refresh after them included); BACK, the MY TAG tab, RESET, MASTER close it; fs_exit hides P4; the lower area is ours
          only while it is open
[keypad]  BPM: digits, the 4th replacing the last, backspace, a number 40..500 taken at once (MASTER off), others not,
          0 shown empty, CLOSE drops the typed rest; +-%: 0..6 taken (MASTER as it is), the grey 7 8 9 and the
          backspace nothing, the backspace node hidden, the grey images; the rotary: on the
          BPM keypad the shown number steps from the BPM taken (40..500, taken), on the +-% keypad +-% 0..6, at the
          next refresh, both keypads staying open
[states]  eg_base over every condition / MY TAG state: each group's state is one of its kept ones (the images of
          the others were dropped); [alias] the built panels: every dropped state's node shows its kept state's image,
          the kept states' images distinct, none of the 63 dropped MK2 images has an id
[info]    the NXS2's mechanism: the screen manager's stock refresh phase FUN_08dd2c0e(_, 1)
          run through its real pool word 0x08dd2e6c (= ia_ref): the player-info refresh FUN_08dbced6(0x249) not run
          while the strip / keypad is open, run again after every close path (CLOSE, a tile, MASTER, the MY TAG tab,
          BACK, RESET, fs_exit) and in every other UI mode even with K_VIS left set (never stuck); the destroy-all
          FUN_08dbd928 at every apply while open, never while closed
[panel]   P4's root record (0, 317)-(800, 480) after P3, the record count, the screen's exit = fs_exit"""
import sys, os, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU

B = 0x08000000
app = open(sys.argv[1], 'rb').read()
S = json.load(open(sys.argv[2]))
F, K, MTO, VO = S['F'], S['K'], S['MT_OFFS'], S['V_OFFS']
FC, TV, KV, VARS, MT = S['FC'], S['TVARS'], S['KV'], S['VARS'], S['MT']
MTV, MT_RTAB = S['MTV'], S['MT_RTAB']          # the MY TAG page as shown: what the taps act on
UISTATE, ROT_DELTA = S['UISTATE'], S['ROT_DELTA']
GETNODE, SETTEXT = S['LIST_FNS']['GETNODE'], S['LIST_FNS']['SETTEXT']
SETGROUP, SETIMAGE, SETMODE, SET_FLG = S['SETGROUP'], S['SETIMAGE'], S['SETMODE'], S['SET_FLG']
GI = {1: S['PANEL_GI'], 2: S['PANEL_GI2'], 3: S['PANEL_GI3'], 4: S['PANEL_GI4']}
MODE = {1: S['FS_MODE'], 2: S['FS_MODE'] + 1, 3: S['FS_MODE'] + 2}
TILES_A = {1: S['TILES'], 2: S['TILES2'], 3: S['TILES3']}
ENTER = {1: S['fs_enter'], 2: S['fs_enter2'], 3: S['fs_enter3']}
TEXTED = {1: VO['TEXTED'], 2: VO['TEXTED2'], 3: VO['TEXTED3']}
PANEL = {1: 0x0a400000, 2: 0x0a410000, 3: 0x0a420000, 4: 0x0a430000, 'dlg': 0x0a440000}
VT, VIS_FN, PVIS_FN = 0x0a450000, 0x0a460000, 0x0a460100
MGR, IA_LIT, IA_REF, IA_DEL = 0x08dd2c0e, 0x08dd2e6c, 0x08dbced6, 0x08dbd928   # (stock: the screen manager's phases)
STRIP_Y, X0, DX = S['STRIP_Y'], S['STAR_X0'], S['STAR_DX']
KEY_NAMES = S['KEY_NAMES']
u16 = lambda a: struct.unpack_from('<H', app, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', app, a - B)[0]
n_ok = n_bad = 0


def chk(c, m):
    global n_ok, n_bad
    if c:
        n_ok += 1
    else:
        n_bad += 1
    print(('  ok   ' if c else '  FAIL ') + m)


def tiles_of(page):
    a, out = TILES_A[page], []
    while u16(a) != 0xffff:
        out.append(struct.unpack_from('<5HBB', app, a - B)); a += 12
    return out


TL = {p: tiles_of(p) for p in (1, 2, 3)}


def tile(page, opt):
    return next((k, t) for k, t in enumerate(TL[page]) if t[6] == opt)


def centre(t):
    return (t[0] + t[2]) // 2, (t[1] + t[3]) // 2


def utf16(c, a):
    out = []
    while True:
        w = c.read(a + 2 * len(out), 2)
        if not w:
            return ''.join(map(chr, out))
        out.append(w)


class Rig:
    def __init__(s, page=1):
        s.c = c = CPU(bytearray(app))
        c.r[15] = 0x0fff0000
        s.log, s.page = [], page
        c.poke32(UISTATE, MODE[page])
        for p in PANEL.values():
            c.poke32(p, VT)
        c.poke32(VT + 0x14, VIS_FN)
        c.poke32(VT + 0x60, PVIS_FN)
        byobj = {v: k for k, v in PANEL.items()}

        def getnode(cpu):
            if cpu.r[4] == 0:
                g = cpu.r[5]
                cpu.r[0] = next((PANEL[k] for k, v in GI.items() if v == g), PANEL['dlg'] if g == S['DIALOG_GI'] else 0)
            elif cpu.r[4] in byobj:
                o = cpu.r[4] + 0x1000 + 0x40 * cpu.r[5]
                cpu.poke32(o, VT)
                cpu.poke32(o + 4, cpu.r[4])
                cpu.poke32(o + 8, cpu.r[5])
                cpu.r[0] = o
            else:
                cpu.r[0] = 0

        def who(o):
            return byobj.get(o, o)

        def ret(v):
            def f(cpu): cpu.r[0] = v
            return f

        def lg(kind):
            def f(cpu):
                if kind == 'group':
                    s.log.append(('group', who(cpu.r[4]), cpu.r[5], cpu.r[6]))
                elif kind == 'image':
                    s.log.append(('image', who(cpu.r[4]), cpu.r[5], cpu.r[6]))
                elif kind == 'text':
                    s.log.append(('text', who(cpu.r[4]), cpu.r[5], utf16(cpu, cpu.r[6])))
                elif kind == 'vis':
                    s.log.append(('vis', who(cpu.peek32(cpu.r[4] + 4)), cpu.peek32(cpu.r[4] + 8), cpu.r[5]))
                elif kind == 'pvis':
                    s.log.append(('pvis', who(cpu.r[4]), cpu.r[5]))
                elif kind == 'mode':
                    s.log.append(('mode', cpu.r[4]))
                elif kind == 'post':
                    s.log.append(('post', cpu.r[4], cpu.r[5]))
                    cpu.r[0] = 1
                elif kind == 'z':
                    s.log.append(('z', who(cpu.r[8]), who(cpu.r[4])))
                elif kind == 'prev':
                    s.log.append(('prev', cpu.r[4], cpu.r[5], cpu.r[6]))
                elif kind in ('inf', 'del'):
                    s.log.append((kind, cpu.r[4]))
            return f
        c.stubs.update({GETNODE: getnode, SETGROUP & 0x1fffffff: lg('group'), SETIMAGE & 0x1fffffff: lg('image'),
                        SETTEXT & 0x1fffffff: lg('text'), VIS_FN: lg('vis'), PVIS_FN: lg('pvis'),
                        SETMODE & 0x1fffffff: lg('mode'), SET_FLG & 0x1fffffff: ret(0),
                        S['A']['fp_post'] & 0x1fffffff: lg('post'), S['st_z'] & 0x1fffffff: lg('z'),
                        S['TOUCH_PREV'] & 0x1fffffff: lg('prev'), S['en_font'] & 0x1fffffff: ret(0),
                        S['en_bar'] & 0x1fffffff: ret(0), S['en_bar2'] & 0x1fffffff: ret(0),
                        S['en_bar3'] & 0x1fffffff: ret(0), IA_REF: lg('inf'), IA_DEL: lg('del'),
                        0x08db86a8: ret(0), 0x08db7f7e: ret(0)})   # (the refresh phase's other two calls)
        s.refresh()                             # the opening refresh (texts, states, the conditions read)
        s.log.clear()

    def fc(s, k):
        v = s.c.peek32(FC + F[k])
        return v - (1 << 32) if v >= 1 << 31 else v

    def kv(s, k):
        v = s.c.peek32(KV + K[k])
        return v - (1 << 32) if v >= 1 << 31 else v

    def set_fc(s, **kw):
        for k, v in kw.items():
            s.c.poke32(FC + F[k], v & 0xffffffff)

    def refresh(s):
        c = s.c
        c.steps, c.trace, c.writes = 0, [], []
        page = {MODE[p]: p for p in MODE}.get(c.peek32(UISTATE), s.page)
        c.call(ENTER[page], max_steps=400000)

    def touch(s, down, x=0, y=0):
        c = s.c
        c.steps, c.trace, c.writes = 0, [], []
        c.call(S['fs_touch'], (1 if down else 0, x, y, 0x0a700000), max_steps=20000)

    def info(s):                                 # the screen manager's refresh phase, stock code: the info refresh ran?
        c, n = s.c, len(s.log)
        c.steps, c.trace, c.writes = 0, [], []
        c.call(MGR, (0, 1, 0), max_steps=20000)
        return [e[1] for e in s.log[n:] if e[0] == 'inf']

    def dels(s):
        return len([e for e in s.log if e[0] == 'del'])

    def tap(s, x, y, held=0):
        s.touch(1, x, y); s.refresh()
        for _ in range(held):
            s.touch(1, x, y); s.refresh()
        s.touch(0); s.refresh()

    def groups(s, node, panel=None):
        return [e[3] for e in s.log if e[0] == 'group' and e[2] == node and (panel is None or e[1] == panel)]

    def images(s):
        out = {}
        for e in s.log:
            if e[0] == 'image' and e[1] == 4:
                out[e[2]] = e[3]
        return out

    def vis(s):
        out = {}
        for e in s.log:
            if e[0] == 'vis' and e[1] == 4:
                out[e[2]] = e[3]
        return out

    def pvis(s):
        return [e[2] for e in s.log if e[0] == 'pvis' and e[1] == 4]

    def posts(s):
        return [(e[1], e[2]) for e in s.log if e[0] == 'post']

    def modes(s):
        return [e[1] for e in s.log if e[0] == 'mode']

    def mt(s, k):
        return s.c.peek32(MT + MTO[k])

    def sent(s):                                 # the conditions posted (sub 3, the dirty mask) since the log's clear
        m = s.fc('DIRTY')
        for sub, mask in s.posts():
            if sub == 3:
                m |= mask
        return m


# the kept states per group (independent of the build's own rule): 6-state tabs off / on (+ on+pressed for the tab of
# the page shown), MASTER off / on, 4-state off / on, 5-state values normal / edited / orange, 8-state column tabs 0..3,
# the stars' bar 0, RESET 0 / 1 (pressed while held), the info view's ticks 0 / 1
def kept(page, opt, n):
    if n == 6:
        return {0, 1}
    if n == 4:
        return {0, 1}
    if n == 5:
        return {0, 2, 3}
    if n == 8:
        return {0, 1, 2, 3}
    if n == 2:
        return {0} if (page, opt) == (1, 10) else {0, 1}
    raise ValueError(n)


PRESSED_OK = {(1, 0): {3}, (2, 21): {3}, (1, 2): {1}, (2, 22): {1}, (3, 42): {1}}   # the tabs shown, RESET

# ---------------------------------------------------------------------------------------------------- [press]
print('[press] every tile acts at the touch-down, drawn once, never pressed')


def press_case(page, opt, setup=None, want=None, name=''):
    r = Rig(page)
    if setup:
        setup(r)
        r.refresh()
        r.log.clear()
    k, t = tile(page, opt)
    x, y = centre(t)
    g, n = t[4], t[5]
    before = {f: r.fc(f) for f in F}
    mt0 = {f: r.mt(f) for f in ('TAB', 'PEND', 'R_COL', 'R_ON', 'R_CRIT')}
    r.touch(1, x, y)
    r.refresh()
    first = r.groups(g, page)
    eff1 = want(r, before, mt0) if want else True
    modes1 = r.modes()
    for _ in range(50):
        r.touch(1, x, y); r.refresh()
    r.touch(0); r.refresh()
    allg = r.groups(g, page)
    eff2 = want(r, before, mt0) if want else True
    okstates = all(v in kept(page, opt, n) for v in allg)
    chk(eff1 and eff2 and len(allg) <= 1 and allg == first and okstates and r.modes() == modes1,
        f"page {page} option {opt} {name}: acted at the touch-down ({eff1}, still {eff2}), its group {g} set {allg} "
        f"(once at most, at the first refresh, never pressed), page changes {r.modes()}")
    return r


def toggled(f):
    return lambda r, b, m: r.fc(f) == b[f] ^ 1


press_case(1, 1, want=lambda r, b, m: r.modes() == [MODE[2]], name='MY TAG tab')
press_case(1, 3, want=toggled('MASTER'), name='MASTER PLAYER')
press_case(1, 4, want=toggled('BPM_ON'), name='BPM box')
press_case(1, 7, want=toggled('KEY_ON'), name='KEY box')
press_case(1, 9, want=toggled('RATING_ON'), name='RATING box')
press_case(1, 11, want=toggled('COLOR_ON'), name='COLOR box')
for k_ in range(8):
    press_case(1, 12 + k_, want=lambda r, b, m, k_=k_: r.fc('COLOR') == b['COLOR'] ^ (1 << k_), name=f'colour {k_ + 1}')
for opt, ed in ((5, 1), (6, 2), (8, 3)):
    press_case(1, opt, want=lambda r, b, m, ed=ed: r.fc('EDIT') == ed and r.pvis() == [1],
               name=f'value (keypad / strip {ed})')
press_case(2, 20, want=lambda r, b, m: r.modes() == [MODE[1]], name='BPM KEY tab')
press_case(2, 23, want=lambda r, b, m: r.modes() == [MODE[3]], name='(i)')
def subs(r):                                     # the MY TAG page's requests posted (MT_PEND -> en_post(sub, 0))
    return [p[0] for p in r.posts() if p[1] == 0]


for col in range(4):
    press_case(2, 24 + col, setup=lambda r: r.c.poke32(MT + MTO['TAB'], 0),
               want=lambda r, b, m, col=col: (subs(r), r.mt('TAB')) == (([10], 0) if col == 0 else ([9], col)),
               name=f'column tab {col}')


def tags_setup(r):                               # six tags shown (MTV: the shown copy), of column 2 (MT_RTAB), while
    r.c.poke32(MTV + 0x10, 6)                    # MT_TAB is 0 and MT itself is a read in flight (cleared): the tap takes
    r.c.poke32(MTV + MT_RTAB, 2)                 # the tag's id and column from what is shown
    for i in range(6):
        r.c.poke32(MTV + 0x180 + i * 0x50, 2000 + i)
    r.c.poke32(MT + 0x10, 0)
press_case(2, 28, want=lambda r, b, m: subs(r) == [10] and r.mt('R_CRIT') == MTO['CRIT_AND'], name='AND')
press_case(2, 29, want=lambda r, b, m: subs(r) == [10] and r.mt('R_CRIT') == MTO['CRIT_OR'], name='OR')
for k_ in range(6):
    press_case(2, 30 + k_, setup=tags_setup, want=lambda r, b, m, k_=k_: subs(r) == [11] and (r.mt('R_ITEM'), r.mt('R_COL')) == (2000 + k_, 2),
               name=f'tag {k_}')
press_case(3, 40, want=lambda r, b, m: r.modes() == [MODE[1]], name='BPM KEY tab')
press_case(3, 41, want=lambda r, b, m: r.modes() == [MODE[2]], name='MY TAG tab')
press_case(3, 43, want=lambda r, b, m: r.modes() == [MODE[2]], name='(i)')
# the colour sequence, frame by frame: off -> on in one change (no pressed / old frame)
r = Rig(1)
k, t = tile(1, 13)
r.set_fc(COLOR=0)
r.refresh(); r.log.clear()
seq = []
x, y = centre(t)
r.touch(1, x, y); r.refresh(); seq.append(r.groups(t[4], 1)[:])
for _ in range(5):
    r.touch(1, x, y); r.refresh()
r.touch(0); r.refresh()
seq.append(r.groups(t[4], 1))
chk(seq == [[1], [1]], f"colour 2 (orange) off -> on: one change, at the first refresh after the touch-down {seq}")
r.log.clear()
r.tap(x, y)
chk(r.groups(t[4], 1) == [0] and r.fc('COLOR') == 0, "  and on -> off the same way")

# ---------------------------------------------------------------------------------------------------- [nav]
print('[nav] the tab of the page shown, RESET')
for page, opt in ((1, 0), (2, 21)):
    r = Rig(page)
    k, t = tile(page, opt)
    x, y = centre(t)
    r.touch(1, x, y); r.refresh()
    a = r.groups(t[4], page)
    for _ in range(20):
        r.touch(1, x, y); r.refresh()
    b = r.groups(t[4], page)
    r.touch(0); r.refresh()
    c_ = r.groups(t[4], page)
    chk(a == [3] and b == [3] and c_ == [3, 1] and r.modes() == [] and r.c.peek32(TV + 12) == 0xffffffff,
        f"page {page}: its own tab pressed (3) while held, plain (1) at the release, no page change {c_} {r.modes()}")
r = Rig(1)
k, t = tile(1, 2)
x, y = centre(t)
r.touch(1, x, y); r.refresh()
a = r.groups(t[4], 1)
r.touch(0); r.refresh()
chk(a == [1] and r.groups(t[4], 1) == [1, 0], f"RESET: pressed while held, plain after (a tap: no reset) {r.groups(t[4], 1)}")

# ---------------------------------------------------------------------------------------------------- [stars]
print('[stars] the drag')
k, ts = tile(1, 10)
SY = (ts[1] + ts[3]) // 2


def rating_at(x):
    return 0 if x < X0 else min(5, (x - X0) // DX + 1)


bad = []
for x in range(max(0, X0 - 40), X0 + 5 * DX + 60, 3):
    if not ts[0] <= x < ts[2]:
        continue
    r = Rig(1)
    r.set_fc(RATING=3)
    r.touch(1, x, SY); r.refresh()
    if r.fc('RATING') != rating_at(x):
        bad.append((x, r.fc('RATING')))
    r.touch(0); r.refresh()
chk(not bad, f"a touch on the bar: the rating under x (0 left of the first star, X0 {X0}, DX {DX}) {bad[:5]}")
chk(rating_at(ts[0]) == 0 if ts[0] < X0 else True, f"  the bar starts left of the first star (x {ts[0]} < {X0}): 0 reachable")
r = Rig(1)
r.set_fc(RATING=1, DIRTY=0)
r.refresh(); r.log.clear()
path = [X0 + 5, X0 + DX + 3, X0 + 3 * DX + 2, X0 + 4 * DX + 10, X0 + 2 * DX + 1]
got = []
r.touch(1, path[0], SY); r.refresh(); got.append(r.fc('RATING'))
for x in path[1:]:
    r.touch(1, x, 5)                             # (off the bar vertically: still tracked)
    r.refresh(); got.append(r.fc('RATING'))
sends_held = [p for p in r.posts() if p[0] == 3 and p[1] & 4]
r.touch(0); r.refresh()
sends = [p for p in r.posts() if p[0] == 3 and p[1] & 4]
chk(got == [rating_at(x) for x in path] and not sends_held and len(sends) == 1 and r.fc('RATING') == 3,
    f"drag {path} (left the bar upwards): rating {got}, sent once at the release {sends} (none while dragging)")
r = Rig(1)
r.set_fc(RATING=2, DIRTY=0)
r.refresh(); r.log.clear()
r.touch(1, X0 + DX + 4, SY); r.refresh()
r.touch(1, X0 + 4 * DX + 4, SY); r.refresh()
r.touch(1, X0 + DX + 5, SY)
r.touch(0); r.refresh()
chk(r.fc('RATING') == 2 and not [p for p in r.posts() if p[1] & 4],
    f"drag 2 -> 5 -> 2 (the last move and the release between two refreshes): 2 shown, nothing sent {r.posts()}")
r = Rig(1)
r.set_fc(RATING=4, DIRTY=0)
nx, ny = next((x, y) for y in range(8, S['Y_INFO'], 4) for x in range(8, 800, 4)
              if all(not (t[0] - 3 <= x <= t[2] + 3 and t[1] - 3 <= y <= t[3] + 3) for t in TL[1]))
r.touch(1, nx, ny); r.refresh()
r.touch(1, X0 + 3, SY); r.refresh()
r.touch(0); r.refresh()
chk(r.fc('RATING') == 4 and not [p for p in r.posts() if p[1] & 4], "a touch from elsewhere slid onto the bar: no rating")
r = Rig(1)
r.set_fc(RATING=5)
r.tap(X0 - 2, SY)
chk(r.fc('RATING') == 0 and [p for p in r.posts() if p[1] & 4], "a tap left of the first star: 0 stars, sent (O6)")

# ---------------------------------------------------------------------------------------------------- [coltab]
print('[coltab] the whole tab')
for where in ('box', 'label'):
    for open_, col in ((1, 1), (0, 2)):
        r = Rig(2)
        r.c.poke32(MT + MTO['TAB'], 1)
        rec = MTV + 0x40 + col * 0x50           # (the page as shown)
        r.c.poke32(rec + 4, 1)                  # R_ON: ticked
        k, t = tile(2, 24 + col)
        x = t[0] + 10 if where == 'box' else t[2] - 12
        r.tap(x, (t[1] + t[3]) // 2)
        if open_:
            ok_ = (subs(r), r.mt('R_COL'), r.mt('R_ON'), r.mt('TAB')) == ([10], col, 0, 1)
        else:
            ok_ = (subs(r), r.mt('TAB')) == ([9], col)
        chk(ok_, f"column {col} ({'the open one' if open_ else 'not open'}), touched on its {where}: "
                 f"{'its tick off (sub 10)' if open_ else 'it opens (sub 9), its tick as it is'} "
                 f"(posted {subs(r)}, TAB {r.mt('TAB')}, R_ON {r.mt('R_ON')})")

# ---------------------------------------------------------------------------------------------------- [strip]
print('[strip] the key strip')
STK_KEY = {t[5]: t for t in S['STK_KEY_']}
STK_KP = {t[5]: t for t in S['STK_KP_']}
SIMG = {int(k): v for k, v in S['SIMG_'].items()}


def want_images(typ, pressed=None):
    return {nd: (pr if c == pressed else no) for nd, no, pr, c in SIMG[typ]}


def open_value(r, opt):
    k, t = tile(1, opt)
    r.tap(*centre(t))


def press_btn(r, c, tab=None, release=True, refresh=True):
    t = (tab or (STK_KEY if r.fc('EDIT') == 3 else STK_KP))[c]
    x, y = centre(t)
    r.touch(1, x, y)
    if refresh:
        r.refresh()
    if release:
        r.touch(0)
        if refresh:
            r.refresh()


kk, kt = tile(1, 8)
for key0, typ in ((16, 3), (15, 4)):
    r = Rig(1)
    r.set_fc(KEY=key0)
    r.refresh(); r.log.clear()
    open_value(r, 8)
    zs = [e for e in r.log if e[0] == 'z' and e[1] == 4]
    chk(r.fc('EDIT') == 3 and r.pvis() == [1] and r.vis() == {S['KS_PAGE_KP']: 0, S['KS_PAGE_KEY']: 1, S['KS_BKSP']: 1}
        and r.images() == want_images(typ) and zs and zs[-1][2] == 'dlg' and r.groups(kt[4], 1) == [2],
        f"KEY {KEY_NAMES[key0 - 1]} touched: the strip shown, its key page, type {typ} images, in front (below the "
        f"dialog), the KEY field edited (2)")
    chk(r.dels() >= 1 and r.info() == [], "  the info area's objects destroyed at the show, the info refresh not run "
        "while open (ia_ref)")
    r.log.clear(); r.refresh(); r.refresh()
    chk(r.dels() == 2 and r.info() == [], "  each apply while open: destroyed again (as the MK2 / NXS2), still no refresh")
r = Rig(1)
r.set_fc(KEY=16, MASTER=1, DIRTY=0)
r.refresh()
open_value(r, 8)
bad = []
for minor in (0, 1):
    if minor:
        r.log.clear()
        press_btn(r, 0)
        if r.kv('MINOR') != 1 or r.images() != want_images(4):
            bad.append('MINOR')
    for c in range(1, 13):
        want_key = 2 * c - minor
        r.set_fc(MASTER=1, DIRTY=0, KEY=24 if want_key != 24 else 23)
        k_before = r.fc('KEY')
        r.log.clear()
        press_btn(r, c, release=False)
        held = (r.fc('KEY'), r.images().get(14 + c))
        r.touch(0); r.refresh()
        pressed_id = next(e[2] for e in SIMG[3 + minor] if e[3] == c)
        if held != (k_before, pressed_id):
            bad.append(('held', c, minor, held))
        if (r.fc('KEY'), r.fc('MASTER'), r.sent() & 3) != (want_key, 0, 3) or r.fc('EDIT') != 3:
            bad.append((c, minor, r.fc('KEY'), r.fc('MASTER'), r.sent()))
chk(not bad, f"all 24 keys: pressed image while held (F_KEY unchanged), taken at the release (2c / 2c - 1 = "
             f"{', '.join(KEY_NAMES[2 * c - 1] for c in range(1, 13))} / the minors), MASTER off, BPM + KEY sent, the "
             f"strip still open {bad[:3]}")
r = Rig(1)
r.set_fc(KEY=16)
open_value(r, 8)
k3 = r.fc('KEY')
press_btn(r, 5, release=False)
held_img = r.images().get(19)
for _ in range(10):
    r.touch(1, centre(STK_KEY[5])[0], centre(STK_KEY[5])[1]); r.refresh()
chk(r.fc('KEY') == k3 and held_img == SIMG[3][[e[3] for e in SIMG[3]].index(5)][2],
    "a key held: its pressed image, nothing taken (not at the press)")
r.touch(1, centre(STK_KEY[9])[0], centre(STK_KEY[9])[1]); r.refresh()
r.touch(0); r.refresh()
chk(r.fc('KEY') == k3, "  slid onto another key and released: nothing")
r = Rig(1)
open_value(r, 8)
press_btn(r, 29, release=False)
chk(r.fc('EDIT') == 3, "CLOSE held: still open (it acts at the release)")
r.log.clear()
r.touch(0); r.refresh()
chk(r.fc('EDIT') == 0 and r.pvis() == [0], "  released: closed, P4 hidden")
chk(r.info() == [0x249], "  the info refresh runs again at once (FUN_08dbced6(0x249)): overview / message rebuilt")
r.log.clear(); r.refresh(); r.refresh()
chk(r.dels() == 0, "  closed: no destroy any more")
r = Rig(1)
open_value(r, 8)
r.log.clear()
open_value(r, 8)
chk(r.fc('EDIT') == 3 and r.pvis() == [], "the KEY value touched again: stays open")
open_value(r, 5)
chk(r.fc('EDIT') == 1 and r.vis().get(S['KS_PAGE_KP']) == 1 and r.vis().get(S['KS_PAGE_KEY']) == 0 and
    r.images() == want_images(1), "the BPM value then: the keypad page (type 1)")
for opt, name, chkf in ((4, 'BPM box', lambda r, b: r.fc('BPM_ON') == b ^ 1), (13, 'a colour', None),
                        (3, 'MASTER PLAYER', None), (1, 'the MY TAG tab', None)):
    r = Rig(1)
    b = r.fc('BPM_ON')
    open_value(r, 8)
    r.log.clear()
    k, t = tile(1, opt)
    r.tap(*centre(t))
    chk(r.fc('EDIT') == 0 and r.pvis() == [0] and (chkf is None or chkf(r, b)) and r.info() == [0x249],
        f"open, {name} touched: closed (P4 hidden) and its own action, the info refresh back")
r = Rig(1)
open_value(r, 8)
r.set_fc(KEY=7)
r.c.poke32(ROT_DELTA, 3)
r.c.steps = 0
r.c.call(S['fs_rot'], max_steps=2000)
r.c.steps = 0
PK = 0x0a700140                                   # the push key's entry {pressed, ticks, stage, handler}: stage 1
for o, v in ((0, 1), (4, 1), (8, 1), (12, S['fs_push'])):
    r.c.poke32(PK + o, v)
r.c.call(S['fs_push'], (PK,), max_steps=2000)
r.refresh()
chk(r.fc('EDIT') == 3 and r.fc('KEY') == 7 and r.c.peek32(ROT_DELTA) == 0, "rotary turned and pushed while open: nothing")
chk(r.c.peek32(PK + 8) == 0, "the push: its key stage cleared (else the dispatcher runs the stock push - a track load - "
    "once BACK leaves the screen)")
for pg in (2, 3):
    r.c.poke32(PK + 8, 2)
    r.c.poke32(UISTATE, MODE[pg])
    r.c.steps = 0
    r.c.call(S['fs_push'], (PK,), max_steps=2000)
    chk(r.c.peek32(PK + 8) == 0, f"the push in UI mode {r.c.peek32(UISTATE)}: nothing, its key stage cleared")
r = Rig(1)
open_value(r, 8)
BK = 0x0a700100
r.c.poke32(BK, 1)
r.c.poke32(VARS + VO['PREVMODE'], 2)
r.c.steps = 0
r.c.call(S['fs_back'], (BK,), max_steps=4000)
chk(r.fc('EDIT') == 0 and r.modes() == [2], "BACK while open: closed, the screen left")
r.c.poke32(UISTATE, 2)
chk(r.kv('VIS') == 1 and r.info() == [0x249], "  the next UI mode (browse): the info refresh runs at once, before "
    "fs_exit hides P4 (the UI-mode test)")
r.c.steps = 0
r.c.call(S['fs_exit'], max_steps=4000)
r.c.poke32(UISTATE, MODE[1])
chk(r.kv('VIS') == 0 and r.info() == [0x249], "  fs_exit, then back on the BPM KEY page: P4 hidden, the refresh runs")
r = Rig(1)
open_value(r, 8)
r.c.poke32(FC + F['RESET'], 1)
r.refresh()
chk(r.fc('EDIT') == 0 and r.info() == [0x249], "RESET's long press while open: closed, the info refresh back")
r = Rig(1)
open_value(r, 8)
r.log.clear()
r.c.steps = 0
r.c.call(S['fs_exit'], max_steps=4000)
r.c.call(S['fs_exit'], max_steps=4000)
chk(r.pvis() == [0] and r.kv('VIS') == 0, "fs_exit (the screen not shown): P4 hidden, once")
chk(r.info() == [0x249], "  the info refresh runs again")
r = Rig(1)
open_value(r, 8)
bad = []
for m in (0, 1, 2, 3, 4, 7, 10, MODE[2], MODE[3], 14):
    r.c.poke32(UISTATE, m)
    if r.kv('VIS') != 1 or r.info() != [0x249]:
        bad.append(m)
r.c.poke32(UISTATE, MODE[1])
chk(not bad and r.info() == [], f"never stuck: K_VIS left 1, every other UI mode runs the info refresh, only the BPM "
    f"KEY page skips it {bad}")
r = Rig(1)
chk(r.info() == [0x249] and r.dels() == 0, "closed (nothing edited): the info refresh runs, nothing destroyed")
chk(u32(IA_LIT) == S['ia_ref'] and u16(0x08dd2e20) == 0xd512, "the refresh phase's call literal 0x08dd2e6c = ia_ref "
    "(its load at 0x08dd2e20 stock)")
r = Rig(1)
r.log.clear()
r.touch(1, 400, 400)
own_closed = r.c.peek32(TV)
r.touch(0)
open_value(r, 8)
r.log.clear()
r.touch(1, 400, 470)
own_open = r.c.peek32(TV)
r.touch(0)
chk(own_closed == 2 and own_open == 3 and not [e for e in r.log if e[0] == 'prev' and e[1] == 1],
    f"a touch at y 400 / 470: the stock handler's while closed (owner {own_closed}), ours while open ({own_open}, "
    f"not passed on)")
r = Rig(2)
r.touch(1, 400, 400)
chk(r.c.peek32(TV) == 2, "  (on the MY TAG page the lower area stays the stock handler's)")

# ---------------------------------------------------------------------------------------------------- [keypad]
print('[keypad] BPM and +-%')
DIG = {d: (1 if d == 0 else d + 1) for d in range(10)}     # digit -> c


def typed(seq, start=12800, master=0):
    r = Rig(1)
    r.set_fc(BPM=start, MASTER=master, DIRTY=0)
    r.refresh()
    open_value(r, 5)
    r.set_fc(DIRTY=0)
    r.log.clear()
    for ch in seq:
        press_btn(r, 28 if ch == '<' else DIG[int(ch)])
    texts = [e[3] for e in r.log if e[0] == 'text' and e[2] == S['N_BPM']]
    return r, texts


for seq, start, want_bpm, want_shown, sent in (('499', 12800, 49900, 499, True), ('501', 12800, 5000, 501, True),
                                               ('39', 12800, 12800, 39, False), ('40', 12800, 4000, 40, True),
                                               ('1285', 13000, 12500, 125, True), ('<', 12800, 12800, 12, False),
                                               ('<', 50000, 5000, 50, True), ('5<', 12800, 12800, 0, False),
                                               ('12<<', 12800, 12800, 0, False), ('0', 12800, 12800, 0, False),
                                               ('<5', 12800, 12500, 125, True)):
    r, texts = typed(seq, start)
    chk((r.fc('BPM'), r.kv('SHOWN'), bool(r.sent() & 1)) == (want_bpm, want_shown, sent) and
        texts[-1:] == [str(want_shown) if want_shown else ''] and r.fc('EDIT') == 1,
        f"BPM {start // 100}, typed '{seq}': shown '{texts[-1] if texts else None}', taken {r.fc('BPM')} "
        f"(the MK2's: 40..500 taken at once, the 4th digit replaces the last)")
r, texts = typed('130', 12800, master=1)
chk((r.fc('BPM'), r.fc('MASTER'), r.sent() & 3) == (13000, 0, 3), "BPM 130 typed with MASTER PLAYER on: taken, MASTER off, "
                                                                       "BPM + KEY sent without the master flag")
r, texts = typed('1', 12800, master=1)
chk((r.fc('BPM'), r.fc('MASTER'), r.sent()) == (12800, 1, 0), "'1' typed with MASTER on: nothing taken, MASTER as it is")
press_btn(r, 29)
r.refresh()
texts = [e[3] for e in r.log if e[0] == 'text' and e[2] == S['N_BPM']]
chk(r.fc('EDIT') == 0 and r.fc('BPM') == 12800 and texts[-1:] == ['128'],
    f"  CLOSE: closed, the typed '1' dropped, 128 shown again {texts[-2:]}")
r, texts = typed('12', 12800)
open_value(r, 6)
open_value(r, 5)
press_btn(r, DIG[7])
chk(r.kv('SHOWN') == 7, "the keypad opened again: the next digit starts a new number")


for opt, nm in ((5, 'BPM'), (6, '+-%')):
    r = Rig(1)
    r.log.clear()
    open_value(r, opt)
    d1, i1 = r.dels(), r.info()
    press_btn(r, 29)
    chk(d1 >= 1 and i1 == [] and r.fc('EDIT') == 0 and r.info() == [0x249],
        f"the {nm} keypad open: the info area destroyed, its refresh not run; CLOSE: the refresh back")


def pct(seq, start=3, master=1):
    r = Rig(1)
    r.set_fc(RANGE=start, MASTER=master, DIRTY=0)
    r.refresh()
    open_value(r, 6)
    r.set_fc(DIRTY=0)
    r.log.clear()
    for ch in seq:
        press_btn(r, 28 if ch == '<' else DIG[int(ch)])
    return r


for seq, want, sent in (('5', 5, True), ('0', 0, True), ('6', 6, True), ('7', 3, False), ('8', 3, False),
                        ('9', 3, False), ('<', 3, False), ('3', 3, False), ('42', 2, True)):
    r = pct(seq)
    chk((r.fc('RANGE'), bool(r.sent() & 1), r.fc('MASTER'), r.fc('EDIT')) == (want, sent, 1, 2),
        f"+-% 3, '{seq}' touched: {r.fc('RANGE')} (the MK2's 0..6; 7 8 9 grey, the backspace nothing), MASTER as it "
        f"is, still open")
r = Rig(1)
open_value(r, 6)
chk(r.vis().get(S['KS_BKSP']) == 0 and r.images() == want_images(2) and
    [r.images()[nd] for nd in (6, 7, 8)] == [S['REMAP4'][hex(i)] for i in (0x1f6, 0x1f9, 0x1fc)],
    "the +-% keypad: the backspace hidden, 7 8 9 in their grey images")
r = Rig(1)
open_value(r, 5)
chk(r.vis().get(S['KS_BKSP']) == 1 and r.images() == want_images(1), "the BPM keypad: every digit, the backspace shown")
r = Rig(1)
r.set_fc(RANGE=4, DIRTY=0)
open_value(r, 6)
r.log.clear()
r.c.poke32(ROT_DELTA, 0xfffffffe)
r.c.steps = 0
r.c.call(S['fs_rot'], max_steps=2000)
chk(r.fc('RANGE') == 4 and r.c.peek32(ROT_DELTA) == 0, "the rotary on the +-% keypad: the turns taken, the value at the "
    "next refresh (the display task's)")
r.refresh()
txt = [e[3] for e in r.log if e[0] == 'text' and e[2] == S['N_RANGE']]
chk(r.fc('RANGE') == 2 and r.sent() & 1 and r.fc('EDIT') == 2 and txt[-1:] == ['2'],
    f"  then: +-% 2 shown {txt[-1:]} and sent, the keypad still open (T6-0A-fix)")
r = Rig(1)
r.set_fc(BPM=12800, MASTER=1, DIRTY=0)
r.refresh()
open_value(r, 5)
press_btn(r, DIG[1])                               # '1' typed: shown 1, not taken
r.log.clear()
for t in (2, 1):
    r.c.poke32(ROT_DELTA, t)
    r.c.steps = 0
    r.c.call(S['fs_rot'], max_steps=2000)
r.refresh()
txt = [e[3] for e in r.log if e[0] == 'text' and e[2] == S['N_BPM']]
chk((r.fc('BPM'), r.fc('MASTER'), r.sent() & 3, r.fc('EDIT'), txt[-1:]) == (13100, 0, 3, 1, ['131']),
    f"the rotary on the BPM keypad (a '1' typed): +3 from the BPM taken: 131 shown {txt[-1:]} and taken, MASTER off, sent; "
    f"still open")
press_btn(r, DIG[9])
chk(r.kv('SHOWN') == 9 and r.fc('BPM') == 13100, "  then a digit starts a new number (9, not taken)")

# ---------------------------------------------------------------------------------------------------- [states]
print('[states] the reachable button states, the dropped images')
c = CPU(bytearray(app)); c.r[15] = 0x0fff0000
bad = []


def eg(opt):
    c.r[0], c.r[12] = opt, FC
    c.steps = 0
    return c.call(S['eg_base'], max_steps=400)


import itertools
for master, edit, on, colour in itertools.product((0, 1), (0, 1, 2, 3), (0, 1), (0, 0x55, 0xaa, 0xff)):
    for f, v in (('MASTER', master), ('EDIT', edit), ('BPM_ON', on), ('KEY_ON', on ^ 1), ('RATING_ON', on),
                 ('COLOR_ON', on ^ 1), ('COLOR', colour)):
        c.poke32(FC + F[f], v)
    for t in TL[1]:
        v = eg(t[6])
        if v not in kept(1, t[6], t[5]):
            bad.append((1, t[6], v))
for tab, ons, crit in itertools.product(range(4), itertools.product((0, 1), repeat=4), (MTO['CRIT_AND'], MTO['CRIT_OR'])):
    c.poke32(MT + MTO['TAB'], tab)
    for col, o in enumerate(ons):
        c.poke32(MTV + 0x40 + col * 0x50 + 4, o)   # (the page as shown)
        c.poke32(MTV + 0x40 + col * 0x50 + MTO['CRIT'], crit)
    for i in range(8):
        c.wb(S['SHADOW'] + i, ons[i % 4])
    for page in (2, 3):
        for t in TL[page]:
            v = eg(t[6])
            if v not in kept(page, t[6], t[5]):
                bad.append((page, t[6], v))
chk(not bad, f"eg_base: every tile's state one of its kept ones over all conditions / MY TAG states {bad[:5]}")
# [alias] the built panels: node images by state
DESCS = {1: S['DESC'], 2: S['DESC2'], 3: S['DESC3']}
ALIAS_EXPECT = {0x3, 0x4, 0x7, 0x13, 0x14, 0x17, 0x9, 0xa, 0xc, 0xd, 0x45, 0x47, 0x5b, 0x5d, 0x60, 0x62, 0x49, 0x4b, 0x50,
                0x4e, 0x55, 0x53, 0x58, 0x6b, 0x6d, 0x3b, 0x3d, 0x3f, 0x41, 0xf, 0x11} | set(range(0x1b, 0x3a, 2)) | \
    set(range(0x72, 0x91, 2))
bad = []
for page, desc in DESCS.items():
    ntab, nnode, ndep = u32(desc + 0x38), u32(desc + 0x3c), u32(desc + 0x40)
    recs = [u32(ntab + 4 * j) for j in range(nnode)]
    typ = [u32(a) for a in recs]
    dep = [u16(ndep + 2 * j) for j in range(nnode)]
    iid = [u32(a + 12) if t == 1 else None for a, t in zip(recs, typ)]
    for t in TL[page]:
        g, n, opt = t[4], t[5], t[6]
        kids = []
        k = g - 1
        while k >= 0 and dep[k] == dep[g] + 1:
            kids.append(k); k -= 1
        if len(kids) != n:
            bad.append(('kids', page, g)); continue
        ids = [iid[j] for j in kids]
        if (page, opt) in ((1, 0), (2, 21), (3, 40), (3, 41), (2, 20), (1, 1)):
            base = {2: 0, 4: 0, 5: 1}
        elif n == 6:
            base = {2: 0, 3: 1, 4: 0, 5: 1}
        elif n == 4:
            base = {2: 0, 3: 1}
        elif n == 5:
            base = {1: 0, 4: 3}
        elif n == 8:
            base = {4: 0, 5: 1, 6: 2, 7: 3}
        elif (page, opt) == (1, 10):
            base = {1: 0}
        else:
            base = {}
        for s_, b_ in base.items():
            if ids[s_] != ids[b_]:
                bad.append((page, g, s_, 'not its kept state', hex(ids[s_]), hex(ids[b_])))
        kk_ = sorted(set(range(n)) - set(base))
        if len({ids[s_] for s_ in kk_}) != len(kk_):
            bad.append((page, g, 'kept states share an image', [hex(i) for i in ids]))
chk(not bad, f"every dropped state's node shows its kept state's image, the kept states distinct {bad[:4]}")
have = set()
for key in ('REMAP1', 'REMAP2', 'REMAP3'):
    have |= {int(k, 16) for k in S[key]}
chk(not (ALIAS_EXPECT & have) and len(ALIAS_EXPECT) == 63, f"none of the 63 dropped MK2 images has an id {sorted(ALIAS_EXPECT & have)}")

# ---------------------------------------------------------------------------------------------------- [panel]
print('[panel] P4 in the root table, the exit')
tbl, nrec = S['TBL'], S['NREC']
recs = [u32(tbl + 4 * i) for i in range(nrec)]
at = S['INSERT_AT']
rec4 = struct.unpack_from('<IIHHHHI', app, recs[at + 3] - B)
chk(recs[at] == S['REC'] and len(recs) == S['NREC'] and
    rec4 == (S['PANEL_REC'], 0, 0, STRIP_Y, 800, 480, S['DESC4']) and u32(S['DESC4'] + 0x3c) == S['NNODE4'] == 33,
    f"P4's record after P3: {rec4[:6]}, its descriptor's 33 nodes")
scr = S['SCR'] + 16 * S['FS_SCREEN']
chk(struct.unpack_from('<4I', app, scr - B) == (S['FS_SCREEN'], S['PANEL_GI'], S['fs_enter'], S['fs_exit']),
    "the BPM KEY screen's entry: exit = fs_exit")
chk(S['PANEL_GI4'] == S['PANEL_GI3'] + 1 + 33 and S['TOTAL'] - S['TOTAL_OLD'] == 4 + S['NNODE'] + S['NNODE2'] + S['NNODE3'] + 33,
    f"P4's gi {S['PANEL_GI4']:#x}, the object total {S['TOTAL']:#x}")
print(f"{n_ok}/{n_ok + n_bad} checks passed")
print('RESULT:', 'OK' if not n_bad else 'FAILED')
sys.exit(1 if n_bad else 0)
