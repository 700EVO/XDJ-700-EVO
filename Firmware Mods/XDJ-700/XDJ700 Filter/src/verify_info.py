#!/usr/bin/env python3
"""Interpreter check of the MY TAG info view (it lists every tag of every column, grey, and a tag that is on in a ticked
column white, as the MK2's does).

usage: verify_info.py <app.bin> <stage B syms.json>

Runs stage B's own code (sh4emu) with the stock list routines stubbed (a stick with Genre 6 tags, Components 6,
Situation 4, Untitled Column none; one column of 8 for the 6-row limit):
* `mt_info` (browse task, sub 12): every 0x1015 tag request with the flag 0 (all tags, not only those on); each column's
  names in its 6 rows, empty past them; the colours: white only for a tag that is on in a ticked column;
* `en_itext` (the view's refresh): each row's text node gets its colour at +0x28 before SetText, and its name;
* [once] (the columns must not refresh several times as the view opens): mt_info reads into the
  staging buffers; the shown ones (INF / INF_COL / INF_CN, the text nodes' pointers) never change during a read - sampled
  at every server call of it - and change in en_itext's one pass, the column names included;
* the view's column ticks are shown only (no touch finds them, as on the MK2).

[mytag] the MY TAG page drawn once per read (the MK2's FUN_0929d188 sends its read in
one message, its page never sees a record half-read): `mt_read` (sub 9, the browse task's columns + the open column's
tags, rewritten in place in MT) runs with a display-task refresh (`en_mtext`) between every two of its server calls,
F_BUSY set as en_post sets it; [once]: the shown copy (MTV, the tiles' SHADOW) and the text nodes never change during
the read - even with a finished read not yet taken (mv_take waits for F_BUSY 0) - then change in one refresh (the whole
block copied, the 10 names set once, none again at the next refresh); every text node points into MTV (or the empty
string), never into MT; the column switch (the tags of the column read, MT_RTAB), the scroll (MT_OFF 6 of 8, the scroll
bar), a tag turned on (black on the lit button).

[bpm key] the BPM KEY page against the MK2 (static comparison r00 / r03):
* COLOR is a bit mask (the MK2's byte 0x0da76f86, sent as the value; the server takes mask & 1 << (colour - 1)): a colour
  tile toggles its own bit and leaves COLOR's tick alone, each tile lit while its bit is set, the blob carries the mask;
* RESET sends the MK2's values (FUN_0929cdba): BPM 130 +-6, key 16, rating 0, colours none, every tick and MASTER off;
* the keypad (ea_key): BPM taken 40..500, +-% 0..6 (the MK2's keypad ranges); the rotary:
  with the BPM keypad open BPM +- 1 per step from the value taken, 40..500, shown + taken at once (MASTER
  off), the next digit a new number; with the +-% keypad open +-% 0..6; nothing otherwise (closed, the key strip, the
  info view), turns before a keypad opened never applied later;
* the read-back (fr_read, the MK2's FUN_0929d836): % = (max(low, high) - centre) * 100 / centre truncated (0 with
  low == high), the master flag BPM's or KEY's, the colour mask as it is; a corrupt pair returns (fs_div's shift
  overflow guard: the browse task would hang in it);
* a condition change re-requests the list (stage A's fs_onoff(1, 1)) only while browse shows the filter's server;
* the header count "[%4d]" / "[>999]" (FUN_09516388), shown while browse shows the filter's server."""
import sys, os, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU, EmuError

UISTATE = 0x0ba371d4
STR, OBJ, PANEL = 0x0a400000, 0x0a500000, 0x0a600000      # names, node objects, the panel (sparse RAM)

app = open(sys.argv[1], 'rb').read()
S = json.load(open(sys.argv[2]))
F_GETNODE, F_SETTEXT = S['LIST_FNS']['GETNODE'], S['LIST_FNS']['SETTEXT']
M, F = S['MT_L'], S['LIST_FNS']
MT, INF, INF_COL, SH3 = S['MT'], S['INF'], S['INF_COL'], S['SH3']
INF_STG, INF_COLSTG, INF_CN = S['INF_STG'], S['INF_COLSTG'], S['INF_CN']
WHITE, GREY = S['INF_WHITE'], S['INF_GREY']
COLUMNS = [('Genre', ['Acid House', 'Deep House', 'Nu Disco', 'Bass Music', 'Garage', 'Disco']),
           ('Components', ['Vocal', 'Beat', 'Sub Bass', 'Percussion', 'Piano', 'Dark']),
           ('Situation', ['Main Floor', 'Lounge', 'Build up', 'Peak Time']),
           ('Untitled Column', [])]
ok = True


def chk(c, m):
    global ok
    print(('  ok   ' if c else '  FAIL ') + m)
    ok &= bool(c)


def utf16(c, a):
    n = 0
    while True:
        w = c.read(a + 2 * n, 2)
        if not w:
            return ''.join(chr(c.read(a + 2 * k, 2)) for k in range(n))
        n += 1


class Rig:
    """the stick's columns (ticked: set of column indices) and the tags that are on ({(column, tag)})"""
    def __init__(s, ticked, on, columns=COLUMNS):
        s.c = c = CPU(bytearray(app))
        c.r[15] = 0x0fff0000
        s.flags, s.col, s.row, s.finished, s.texts, s.ptrs = [], None, 0, 0, [], []
        names, a = {}, STR
        for ci, (cn, tags) in enumerate(columns):
            for t in [cn] + tags:
                names[t] = a
                for k, ch in enumerate(t + '\0'):
                    c.write(a + 2 * k, 2, ord(ch))
                a += 0x80
        s.names = names

        def mt_cols(cpu):                       # the columns, as mt_cols leaves them in MT: in place (NCOL 0, then
            cpu.poke32(MT + M['NCOL'], 0)       # row by row: its server calls in between)
            s.mid(cpu)
            for ci, (cn, _) in enumerate(columns):
                r = MT + M['COLS'] + ci * M['RSZ']
                cpu.poke32(r + M['ID'], 100 + ci)
                cpu.poke32(r + M['ON'], 1 if ci in ticked else 0)
                for k, ch in enumerate(cn + '\0'):
                    cpu.write(r + M['NAME'] + 2 * k, 2, ord(ch))
                s.mid(cpu)
            cpu.poke32(MT + M['NCOL'], len(columns))

        def mt_req(cpu):                        # 0x1015 in menu 5: the column's tag count
            s.flags.append(cpu.peek32(MT + M['ARGS'] + 8))
            s.col, s.row = cpu.peek32(MT + M['ARGS'] + 4) - 100, 0
            cpu.r[0] = len(columns[s.col][1])

        def getnext(cpu):                       # a row: +0 id, +4 its name, +8 0x4b on / 0x4a off
            tags = columns[s.col][1]
            if s.row >= len(tags):
                cpu.r[0] = 0
                return
            row = cpu.r[5]
            cpu.poke32(row, 1000 + 10 * s.col + s.row)
            cpu.poke32(row + 4, names[tags[s.row]])
            cpu.poke32(row + 8, 0x4b if (s.col, s.row) in on else 0x4a)
            s.row += 1
            cpu.r[0] = 1

        def finish(cpu):
            s.finished += 1

        def getleft(cpu):                       # GetLeftBuf(block, menu, &offset, count): rows from the offset
            s.row = cpu.peek32(cpu.r[6])
            cpu.r[0] = 1

        def ret(v):
            def f(cpu): cpu.r[0] = v
            return f

        def settext(cpu):                       # (node, its colour at +0x28 then, the string)
            s.texts.append((cpu.r[5], cpu.peek32(OBJ + 0x40 * cpu.r[5] + 0x28), utf16(cpu, cpu.r[6])))
            s.ptrs.append((cpu.r[5], cpu.r[6]))

        def getnode(cpu):
            cpu.r[0] = OBJ + 0x40 * cpu.r[5] if cpu.r[4] == PANEL else 0

        s.samples, s.hook = [], None

        def samp(f):                            # [once]: what the view shows, sampled at every server call of a read
            def g(cpu):
                f(cpu)
                s.mid(cpu)
            return g
        c.stubs.update({S['mt_cols'] & 0x1fffffff: samp(mt_cols), S['mt_req'] & 0x1fffffff: samp(mt_req),
                        F['GETLEFT']: samp(getleft), F['GETNEXT']: samp(getnext), F['FREE_REC']: samp(ret(0)),
                        F['FINISH']: samp(finish),
                        F['SETTEXT']: settext, F['GETNODE']: getnode, S['en_font'] & 0x1fffffff: ret(0)})

    def mid(s, cpu):                            # a server call of a read: the view sampled; [mytag] a refresh
        s.samples.append(shown(cpu))
        if s.hook:
            s.hook(cpu)

    def info(s):
        s.c.r[13], s.c.r[10] = MT, 0x0a700000
        s.c.call(S['mt_info'], max_steps=400000)

    def view(s):
        s.c.r[8], s.c.r[13], s.c.r[12] = PANEL, SH3, S['FC']
        s.c.poke32(SH3, 0xffffffff)             # (the view has not shown this read yet)
        s.c.call(S['en_itext'], max_steps=400000)


def expect(ticked, on, columns=COLUMNS):
    rows = []
    for ci in range(4):
        tags = columns[ci][1] if ci < len(columns) else []
        for i in range(6):
            name = tags[i] if i < len(tags) else ''
            rows.append((name, WHITE if name and ci in ticked and (ci, i) in on else GREY))
    return rows


def shown(c):                                   # what the view's text nodes point at (names, colours, column names)
    return (bytes(c.rb(INF + k) for k in range(24 * 0x40 + 24 * 4)), bytes(c.rb(INF_CN + k) for k in range(4 * 0x40)))


def check(name, ticked, on, columns=COLUMNS):
    r = Rig(ticked, on, columns)
    r.info()                                    # a previous read, shown (what the nodes show meanwhile: a read
    r.view()                                    # that clears or rewrites them in place shows)
    gen = r.c.peek32(MT + M['IGEN'])
    before, r.samples, r.flags, r.finished = shown(r.c), [], [], 0
    r.texts.clear()
    r.ptrs.clear()
    r.info()
    got = [(utf16(r.c, INF_STG + 0x40 * k), r.c.peek32(INF_COLSTG + 4 * k)) for k in range(24)]
    want = expect(ticked, on, columns)
    chk(len(r.samples) > 4 and all(x == before for x in r.samples) and shown(r.c) == before,
        f"{name}: [once] the shown names / colours / column names untouched during the read ({len(r.samples)} samples)")
    chk(r.flags == [0] * sum(1 for _, t in columns if t) or r.flags == [0] * len(columns),
        f"{name}: every tag request with the flag 0 ({r.flags})")
    chk(got == want and r.c.peek32(MT + M['IGEN']) == gen + 1,
        f"{name}: names and colours " + ', '.join(f"{n}:{'W' if col == WHITE else 'g'}" for n, col in got if n))
    r.view()
    chk([(utf16(r.c, INF + 0x40 * k), r.c.peek32(INF_COL + 4 * k)) for k in range(24)] == want and
        [utf16(r.c, INF_CN + 0x40 * k) for k in range(4)] == [cn for cn, _ in columns][:4] + [''] * (4 - len(columns)),
        f"{name}: [once] en_itext: the read copied to the shown buffers in its one pass")
    rows = [t for t in r.texts if t[0] in S['IROWS']]
    heads = [t[2] for t in r.texts if t[0] in S['ICOLNAMES']]
    pt = [p for nd, p in r.ptrs if nd in S['ICOLNAMES'] + S['IROWS']]
    chk(pt == [INF_CN + 0x40 * k for k in range(4)] + [INF + 0x40 * k for k in range(24)],
        f"{name}: [once] the text nodes point at the shown buffers only (INF_CN, INF: a node keeps its pointer)")
    chk(heads == [cn for cn, _ in columns][:4] and [(n, col) for _, col, n in rows] == want and
        [t[0] for t in rows] == S['IROWS'],
        f"{name}: the view: column names, each row's node coloured (+0x28) before its SetText")
    return r


check('nothing ticked, nothing on', set(), set())
check('Acid House on, Genre not ticked', set(), {(0, 0)})
check('Genre ticked + Acid House', {0}, {(0, 0)})
check('+ Vocal on, Components not ticked', {0}, {(0, 0), (1, 0)})
check('Genre and Components ticked', {0, 1}, {(0, 0), (1, 0)})
check('Components only ticked', {1}, {(0, 0), (1, 0)})
check('two on in Situation, ticked', {2}, {(2, 1), (2, 3)})
r = check('a column of 8 tags (6 rows: the first 6)', {0}, {(0, 6), (0, 1)},
          [('Genre', [f'Tag {k}' for k in range(8)])] + COLUMNS[1:])
chk(r.finished >= 1, "  its rows drained (FINISH) after the 6 read")

# ---- the view's column ticks: shown only (an empty rectangle: no touch finds them)
t3 = S['TILES3_']
ticks = [t for t in t3 if t[6] >= 44]
chk(len(ticks) == 4 and all(t[0] == t[2] and t[1] == t[3] for t in ticks), "the info view's ticks: empty rectangles")
c = CPU(bytearray(app)); c.r[15] = 0x0fff0000
c.poke32(UISTATE, S['FS_MODE3'])
for t in [t for t in t3 if t[6] < 44] + ticks:
    x, y = (t[0] + 8, t[1] + 8) if t[6] >= 44 else ((t[0] + t[2]) // 2, (t[1] + t[3]) // 2)
    c.r[5], c.r[6] = x, y
    hit = c.call(S['tc_hit'], max_steps=20000)
    hit = hit - (1 << 32) if hit >= 1 << 31 else hit
    want = t3.index(t) if t[6] < 44 else -1
    chk(hit == want, f"touch at {x},{y} (option {t[6]}): tile {hit}")
# ---------------------------------------------------------------- [mytag] the page drawn once per read
print('[mytag] the MY TAG page: the read taken in one pass, the nodes on the shown copy only')
import copy
MTV, MT_SZ, RTAB, SH2 = S['MTV'], S['MT_SZ'], S['MT_RTAB'], S['SH2']
FCB, BUSY = S['FC'], S['F']['BUSY']
OFF, TAB = S['MT_OFFS']['OFF'], S['MT_OFFS']['TAB']
NODES = [app[S['MT_NODES'] - 0x08000000 + k] for k in range(10)]
S_EMPTY = None


def mshown(c):                                  # the page as shown: the copy and the tiles' snapshot
    return bytes(c.rb(MTV + k) for k in range(MT_SZ)) + bytes(c.rb(S['SHADOW'] + k) for k in range(6))


class PRig(Rig):
    def __init__(s, ticked, on, columns=COLUMNS):
        super().__init__(ticked, on, columns)
        s.vis, s.during = [], []
        s.c.stubs[S['en_visible'] & 0x1fffffff] = lambda cpu: s.vis.append((cpu.r[5], cpu.r[6]))

    def refresh(s, cpu=None):                   # the display task's refresh of the page (en_mtext), nested when a
        cpu = cpu or s.c                        # server call of the browse task's read is in progress
        keep = {k: copy.deepcopy(v) for k, v in vars(cpu).items()
                if k not in ('ram', 'img', 'stubs', 'writes', 'trace', 'cacheops', 'base')}
        n0 = len(s.texts)
        cpu.r[15], cpu.r[8], cpu.r[13], cpu.r[14] = 0x0ff00000, PANEL, SH2, 0xffe7ffff
        cpu.call(S['en_mtext'], max_steps=400000)
        for k, v in keep.items():
            setattr(cpu, k, v)
        return len(s.texts) - n0

    def read(s, frames=True):                   # sub 9 as fb2_hook runs it: F_BUSY (en_post) .. f2_done
        c = s.c
        c.poke32(FCB + BUSY, 1)
        s.hook = (lambda cpu: s.during.append((mshown(cpu), s.refresh(cpu)))) if frames else None
        c.r[13], c.r[10], c.r[4] = MT, 0x0a700000, 0
        c.steps = 0
        c.call(S['mt_read'], max_steps=400000)
        s.hook = None
        if frames:                              # (a refresh after the read, before f2_done clears F_BUSY)
            s.during.append((mshown(c), s.refresh()))
        c.poke32(FCB + BUSY, 0)


def tag_names(columns, col, off):
    tags = columns[col][1] if col < len(columns) else []
    return tags[off:off + 6]


def page_check(name, r, columns, on, col, off, stale=False):
    c = r.c
    before = mshown(c)
    r.during.clear()
    r.texts.clear()
    r.ptrs.clear()
    if stale:                                   # a read done meanwhile but not taken yet (another page shown): MT_GEN
        r.read(frames=False)                    # ahead of the copy's
        before2 = mshown(c)
        chk(before2 == before and c.peek32(MT + M['GEN']) != c.peek32(MTV + M['GEN']),
            f"{name}: (a finished read not yet taken: the copy behind MT_GEN)")
    c.poke32(MT + TAB, col)
    c.poke32(MT + OFF, off)
    r.read()
    chk(len(r.during) > 6 and all(x == before for x, _ in r.during) and all(n == 0 for _, n in r.during) and not r.texts,
        f"{name}: [once] nothing on the page changes while the read is in flight ({len(r.during)} refreshes between its "
        f"server calls: copy, snapshot, text nodes untouched)")
    n1 = r.refresh()
    whole = bytes(c.rb(MT + k) for k in range(MT_SZ)) == bytes(c.rb(MTV + k) for k in range(MT_SZ))
    n2 = r.refresh()
    chk(whole and n1 == 10 and n2 == 0,
        f"{name}: [once] taken at the next refresh in one pass (the whole block {whole}), the 10 names set once ({n1}), "
        f"none at the refresh after ({n2})")
    tn = tag_names(columns, col, off)
    want = [(NODES[k], 0xffffffff, columns[k][0] if k < len(columns) else '') for k in range(4)] + \
        [(NODES[4 + i], 0xff000000 if i < len(tn) and (col, off + i) in on else 0xffffffff, tn[i] if i < len(tn) else '')
         for i in range(6)]
    chk(r.texts == want, f"{name}: the names " + ', '.join(t for _, _, t in r.texts if t) + " (on: black)")
    pin = [p for _, p in r.ptrs]
    chk(len(pin) == 10 and all(not (MT <= p < MT + MT_SZ) for p in pin) and
        all(MTV <= p < MTV + MT_SZ for p, (_, _, t) in zip(pin, want) if t),
        f"{name}: [once] every text node points into the shown copy MTV (or the empty text), never into MT")
    chk(c.peek32(MTV + RTAB) == col and c.peek32(MTV + M['N']) == len(tn) and
        [c.rb(S['SHADOW'] + i) for i in range(6)] == [1 if i < len(tn) and (col, off + i) in on else 0 for i in range(6)],
        f"{name}: the copy's column read (MT_RTAB {col}), {len(tn)} tags, the tiles' snapshot")


cols8 = [('Genre', [f'Tag {k}' for k in range(8)])] + COLUMNS[1:]
r = PRig({0}, {(0, 0)})
r.refresh()
page_check('open (column 0)', r, COLUMNS, {(0, 0)}, 0, 0)
page_check('a finished read waiting + a read in flight', r, COLUMNS, {(0, 0)}, 0, 0, stale=True)
page_check('switch column (Components)', r, COLUMNS, {(0, 0)}, 1, 0)
page_check('switch column (Untitled, no tags)', r, COLUMNS, {(0, 0)}, 3, 0)
r = PRig({0}, {(0, 6), (0, 1)}, cols8)
r.refresh()
page_check('8 tags, top', r, cols8, {(0, 6), (0, 1)}, 0, 0)
r.vis.clear()
page_check('8 tags, scrolled (MT_OFF 6)', r, cols8, {(0, 6), (0, 1)}, 0, 6)
chk(r.vis and all(v == 1 for _, v in r.vis), f"  the scroll bar shown (8 tags > 6 buttons) {r.vis}")
on2 = {(0, 6), (0, 1), (0, 7)}
r2 = PRig({0}, on2, cols8)                       # (the same stick, Tag 7 turned on since)
for a in range(MT_SZ):
    r2.c.wb(MT + a, r.c.rb(MT + a)), r2.c.wb(MTV + a, r.c.rb(MTV + a))
for a in range(0x20):
    r2.c.wb(SH2 + a, r.c.rb(SH2 + a))
for a in range(6):
    r2.c.wb(S['SHADOW'] + a, r.c.rb(S['SHADOW'] + a))
page_check('a tag turned on (Tag 7, scrolled)', r2, cols8, on2, 0, 6)
# the info view opened again (its SH3 reset: e3_texted) while its read (sub 12) is in flight: nothing taken until the read
# is done (mt_info clears INF_STG and rewrites MT_COLS in place first), then the new read in one pass
r = PRig({0}, {(0, 0)})
r.info()
r.view()
before = shown(r.c)
seen = []


def reopen(cpu):
    keep = {k: copy.deepcopy(v) for k, v in vars(cpu).items()
            if k not in ('ram', 'img', 'stubs', 'writes', 'trace', 'cacheops', 'base')}
    cpu.poke32(SH3, 0xffffffff)
    cpu.r[15], cpu.r[8], cpu.r[13], cpu.r[12], cpu.r[14] = 0x0ff00000, PANEL, SH3, FCB, 0xffe7ffff
    cpu.call(S['en_itext'], max_steps=400000)
    for k, v in keep.items():
        setattr(cpu, k, v)
    seen.append(shown(cpu))


r.c.poke32(FCB + BUSY, 1)
r.hook = reopen
r.info()
r.hook = None
reopen(r.c)                                      # (after mt_info, before f2_done)
r.c.poke32(FCB + BUSY, 0)
chk(len(seen) > 6 and all(x == before for x in seen),
    f"the info view reopened while its read is in flight: [once] nothing taken during it ({len(seen)} refreshes)")
r.c.poke32(SH3, 0xffffffff)
r.view()
chk([utf16(r.c, INF + 0x40 * k) for k in range(6)] == COLUMNS[0][1] and
    [utf16(r.c, INF_CN + 0x40 * k) for k in range(4)] == [cn for cn, _ in COLUMNS],
    "  then taken in one pass once the read is done")
# the rotary's scroll (UI task, fu_scroll) clamps to the total as shown: a read in flight has cleared MT_TOTAL first
PEND = S['MT_OFFS']['PEND']
for off0, d, want in ((0, 1, 2), (2, 1, 4), (6, 1, 6), (2, -1, 0), (0, 5, 6)):
    c = r2.c
    c.poke32(MTV + 0x0c, 8)                      # the shown copy: 8 tags
    c.poke32(MT + 0x0c, 0)                       # MT: a read in flight (mr_items cleared MT_TOTAL)
    c.poke32(MT + OFF, off0)
    c.poke32(MT + PEND, 0)
    c.poke32(0x0ba397f0, d & 0xffffffff)
    c.steps = 0
    c.r[15] = 0x0fff0000
    c.call(S['fu_scroll'], max_steps=2000)
    got = (c.peek32(MT + OFF), c.peek32(MT + PEND))
    chk(got == (want, 9 if want != off0 else 0),
        f"the rotary's scroll from {off0} by {d:+d} over 8 tags shown, MT_TOTAL 0 (a read in flight): offset {got[0]}, "
        f"request {got[1]}")
# ---------------------------------------------------------------- the MY TAG tiles follow the snapshot
# en_groups asks eg_base for each tile's state every frame; a tag tile (options 30..35) answers from SHADOW, the on-states
# taken with the names when a read is done (MT_GEN), never from the live records: a re-read clears MT_N and refills the
# records, and the lit tags would flash dark meanwhile (the MK2 redraws its page once, after its re-read)
print('[tiles] the tag tiles and the snapshot')
c = CPU(bytearray(app))
c.r[15] = 0x0fff0000
ML = S['MT_L']
for shadow, live_n, live_on in (([1, 0, 1, 0, 0, 0], 0, [0] * 6), ([0, 0, 0, 0, 0, 0], 6, [1] * 6), ([1, 1, 0, 1, 0, 1], 3, [0, 0, 1, 1, 1, 1])):
    for i, v in enumerate(shadow):
        c.wb(S['SHADOW'] + i, v)
    c.poke32(MT + ML['N'], live_n)
    for i, v in enumerate(live_on):
        c.poke32(MT + ML['ITEMS'] + i * 0x50 + ML['ON'], v)
    got = []
    for i in range(6):
        c.r[0] = 30 + i
        c.steps = 0                                 # (this interpreter's call() does not reset its step count)
        got.append(c.call(S['eg_base'], max_steps=200))
    chk(got == shadow, f"eg_base(30..35) = the snapshot {shadow} (live MT_N {live_n}, live on {live_on}): {got}")
    c.r[0] = 36
    c.steps = 0
    chk(c.call(S['eg_base'], max_steps=200) == 0, "a 7th tag (36): off")
# ---------------------------------------------------------------- the BPM KEY page
print('[bpm key] the conditions as the MK2 keeps and sends them')
FC, F, TV, A = S['FC'], S['F'], S['TVARS'], S['A']
ROT_DELTA, FS_MODE = 0x0ba397f0, 11
TILE = {t[6]: k for k, t in enumerate(S['tiles'])}             # option -> tile index


def bk_cpu():
    c = CPU(bytearray(app))
    c.r[15] = 0x0fff0000
    c.poke32(UISTATE, FS_MODE)
    return c


def fc(c, k): return c.peek32(FC + F[k])


def tap(c, opt):                                            # en_action with the tile released (pending)
    c.poke32(TV + 4, -1 & 0xffffffff)
    c.poke32(TV + 8, 0)
    c.poke32(TV + 12, TILE[opt])
    c.poke32(S['VARS'] + 0x1c, S['TILES'])                  # V_TILESP: the BPM KEY page's tiles
    c.r[11], c.r[12] = TV, FC
    c.steps = 0
    c.call(S['en_action'], max_steps=20000)


def tile_state(c, opt):
    c.r[0], c.r[12] = opt, FC
    c.steps = 0
    return c.call(S['eg_base'], max_steps=200)


c = bk_cpu()
c.poke32(FC + F['COLOR'], 0)
c.poke32(FC + F['COLOR_ON'], 0)
c.poke32(FC + F['DIRTY'], 0)
seq = []
for opt in (13, 15, 13, 19, 12):                             # orange (2) on, yellow (4) on, orange off, purple (8), pink (1)
    tap(c, opt)
    seq.append(fc(c, 'COLOR'))
chk(seq == [0x02, 0x0a, 0x08, 0x88, 0x89] and fc(c, 'COLOR_ON') == 0 and fc(c, 'DIRTY') & 8,
    f"colour tiles toggle their own bit (mask {[hex(v) for v in seq]}), COLOR's tick untouched, COLOR sent")
chk([tile_state(c, 12 + k) for k in range(8)] == [1, 0, 0, 1, 0, 0, 0, 1],
    "each colour tile lit while its bit is set (pink, yellow, purple)")
c.poke32(FC + F['COLOR_ON'], 1)
chk([tile_state(c, 12 + k) for k in range(8)] == [1, 0, 0, 1, 0, 0, 0, 1] and tile_state(c, 11) == 1,
    "  the same with COLOR ticked (its own box lit)")
reqs = []


def fsreq(cpu):
    v = S['A']['VARS']
    a3 = cpu.peek32(v + A['V']['A3'])
    reqs.append((cpu.r[4], cpu.peek32(v + A['V']['A0']), cpu.peek32(v + A['V']['A2']),
                 bytes(cpu.rb(a3 + i) for i in range(cpu.peek32(v + A['V']['A2'])))))
    cpu.r[0] = 0


c.stubs[A['fs_req'] & 0x1fffffff] = fsreq
c.r[12] = FC
c.steps = 0
c.call(S['fb_color'], max_steps=20000)
chk(reqs and reqs[-1][:3] == (0x3207, 15, 8) and reqs[-1][3] == struct.pack('<BBHI', 1, 0x11, 1, 0x89),
    f"COLOR sent as the mask: 0x3207(property 0xf, length 8, {reqs[-1][3].hex() if reqs else None})")
# RESET held to the MK2's long press: the MK2's key state machine FUN_0951b6f0 (threshold word
# 110: stage 2 on the 111th pressed panel-task tick), counted by fs_touch (once per key-mapper call, the same tick)
HOLD_N, F_RESET = S['HOLD_N'], F['RESET']
chk(HOLD_N == 111, f"RESET's long press on the {HOLD_N}th tick (the MK2's threshold 110 + 1)")
TP = S['TOUCH_PREV'] & 0x1fffffff
TILES_ = {1: S['TILES'], 2: S['TILES2'], 3: S['TILES3']}


def tiles_of(page):
    a, out = TILES_[page], []
    while True:
        t = struct.unpack_from('<5HBB', app, a - 0x08000000)
        if t[0] == 0xffff:
            return out
        out.append(t); a += 12


def centre(page, opt):
    k, t = next((k, t) for k, t in enumerate(tiles_of(page)) if t[6] == opt)
    return k, (t[0] + t[2]) // 2, (t[1] + t[3]) // 2


def tcpu(page=1):
    c = bk_cpu()
    c.poke32(UISTATE, {1: FS_MODE, 2: FS_MODE + 1, 3: FS_MODE + 2}[page])
    c.poke32(S['VARS'] + 0x1c, TILES_[page])               # V_TILESP
    for k, v in ((0, 0), (4, -1), (8, 0), (12, -1)):
        c.poke32(TV + k, v & 0xffffffff)
    c.prev = []
    c.stubs[TP] = lambda cpu: cpu.prev.append(cpu.r[4])
    return c


def touch(c, down, x=0, y=0):
    c.steps = 0
    c.call(S['fs_touch'], (1 if down else 0, x, y, 0x0a700000), max_steps=4000)


def action(c):
    c.r[11], c.r[12] = TV, FC
    c.steps = 0
    c.call(S['en_action'], max_steps=20000)


def held(c, x, y, n):
    """n touch calls at (x, y), the first a new touch; returns the call (1-based) on which F_RESET went 1, or None"""
    hit = None
    for i in range(n):
        touch(c, 1, x, y)
        if hit is None and c.peek32(FC + F_RESET):
            hit = i + 1
    return hit


RK, RX, RY = centre(1, 2)
chk(RK == S['RESET_TILE'], "RESET is tile 2 of the BPM KEY page")
CONDS = (('BPM_ON', 1), ('KEY_ON', 1), ('RATING_ON', 1), ('COLOR_ON', 1), ('MASTER', 1), ('BPM', 12800),
         ('RANGE', 3), ('KEY', 5), ('RATING', 4), ('COLOR', 0x24), ('DIRTY', 0))
c = tcpu()
for k, v in CONDS:
    c.poke32(FC + F[k], v)
hit = held(c, RX, RY, HOLD_N - 1)
chk(hit is None and c.peek32(FC + F['HOLD']) == HOLD_N - 1 and c.peek32(TV + 4) == RK and c.peek32(TV + 8) == 1 and
    c.read(S['REGION_VAR'], 4) == 0x1d and c.prev == [],
    f"RESET held {HOLD_N - 1} ticks: not yet (pressed, the stock region held dead, nothing to the previous handler)")
action(c)
chk(fc(c, 'BPM_ON') == 1 and fc(c, 'DIRTY') == 0, "  en_action meanwhile: nothing reset")
touch(c, 1, RX, RY)
chk(c.peek32(FC + F_RESET) == 1, f"RESET held {HOLD_N} ticks: the long press (the MK2's 111th tick; ~0.42 s at 265 a second)")
action(c)
got = {k: fc(c, k) for k in ('BPM_ON', 'KEY_ON', 'RATING_ON', 'COLOR_ON', 'MASTER', 'BPM', 'RANGE', 'KEY', 'RATING', 'COLOR')}
chk(got == dict(BPM_ON=0, KEY_ON=0, RATING_ON=0, COLOR_ON=0, MASTER=0, BPM=13000, RANGE=6, KEY=16, RATING=0, COLOR=0) and
    fc(c, 'DIRTY') == 15 and c.peek32(FC + F_RESET) == 0,
    f"RESET (held): the MK2's values (BPM 130 +-6, key 16, rating 0, colours none, all off): {got}")
reqs.clear()
c.stubs[A['fs_req'] & 0x1fffffff] = fsreq
for fn in ('fb_rating', 'fb_color'):
    c.r[12] = FC
    c.steps = 0
    c.call(S[fn], max_steps=20000)
chk([r[3] for r in reqs] == [struct.pack('<BBHII', 0, 0, 2, 0, 0), struct.pack('<BBHI', 0, 0x11, 1, 0)],
    "  RATING(off, 0) and COLOR(off, 0) sent (the MK2's 0x0929ce46..ce8e)")
for k, v in CONDS:
    c.poke32(FC + F[k], v)
hit = held(c, RX, RY, 400)
action(c)
chk(hit is None and fc(c, 'BPM_ON') == 1, "  held on (400 ticks more): once per press, as the MK2's stage 2")
touch(c, 0)
action(c)
chk(fc(c, 'BPM_ON') == 1 and c.peek32(FC + F['HOLD']) == 0 and c.peek32(TV + 12) == 0xffffffff,
    "  the release: no second reset, the ticks 0")
c = tcpu()
for k, v in CONDS:
    c.poke32(FC + F[k], v)
held(c, RX, RY, HOLD_N - 1)
touch(c, 0)
action(c)
chk(fc(c, 'BPM_ON') == 1 and c.peek32(FC + F_RESET) == 0, f"RESET released after {HOLD_N - 1} ticks: no reset (a tap)")
c = tcpu()
_, BX, BY = centre(1, 4)
hit = held(c, RX, RY, 60)
hit2 = held(c, BX, BY, 5)                                   # (the same touch, slid off and back on the tile)
hit3 = held(c, RX, RY, HOLD_N)
chk(hit is hit2 is None and hit3 == HOLD_N, f"RESET 60 ticks, slid off and back: the long press {hit3} ticks after it is "
    f"back on (the MK2's key went up: a new press)")
c = tcpu(2)
_, R2X, R2Y = centre(2, 22)
c.poke32(S['MT'] + 0x18, 0)                                 # MT_PEND
hit = held(c, R2X, R2Y, HOLD_N)
action(c)
chk(hit == HOLD_N and c.peek32(S['MT'] + 0x18) == 13, "the MY TAG page's RESET: the same ticks, then its reset (sub 13)")
chk(c.peek32(FC + F_RESET) == 0, "  F_RESET taken")
# fs_open drops a RESET left over (the screen closed in the refresh RESET's 111th tick came in): the next opening must
# not reset every condition at once
for prev in (2, 0):
    c = bk_cpu()
    c.poke32(UISTATE, prev)
    c.poke32(FC + F_RESET, 1)
    opened_ = []
    c.stubs[S['SETMODE'] & 0x1fffffff] = lambda cpu: opened_.append(cpu.r[4])
    c.stubs[S['SET_FLG'] & 0x1fffffff] = lambda cpu: None
    c.steps = 0
    c.call(S['fs_open'], max_steps=400)
    chk(opened_ == [FS_MODE] and c.peek32(FC + F_RESET) == 0,
        f"fs_open from UI mode {prev}: the screen opened ({opened_}), a left-over F_RESET cleared")
# MASTER PLAYER and MY TAG's (i) act at the touch-down, never drawn pressed (the MK2's key handlers act at the
# press, unpressed throughout)
MK, MX, MY = centre(1, 3)
for edit in (3, 1, 0):
    c = tcpu()
    c.poke32(FC + F['MASTER'], 0)
    c.poke32(FC + F['EDIT'], edit)
    c.poke32(FC + F['KEY'], 5)
    touch(c, 1, MX, MY)
    st = [c.peek32(TV + k) for k in (4, 8, 12)]
    action(c)
    chk(st == [0xffffffff, 0, MK] and fc(c, 'MASTER') == 1 and fc(c, 'EDIT') == 0,
        f"MASTER PLAYER touched (editing {edit}): pending at once, nothing pressed; on, the value edit ended (T3vis #15)")
    for _ in range(30):
        touch(c, 1, MX, MY)
    touch(c, 0)
    action(c)
    chk(fc(c, 'MASTER') == 1 and c.peek32(TV + 4) == 0xffffffff, "  held, then released: nothing more (still on)")
    c.poke32(ROT_DELTA, 3)
    d0, b0 = fc(c, 'DIRTY'), fc(c, 'BPM')
    c.steps = 0
    c.call(S['fs_rot'], max_steps=2000)
    action(c)
    chk(fc(c, 'KEY') == 5 and fc(c, 'BPM') == b0 and fc(c, 'DIRTY') == d0,
        "  the rotary then: no value edited (as the MK2's keypad closed)")
c = tcpu()
touch(c, 1, MX, MY)
touch(c, 0)
action(c)
chk(fc(c, 'MASTER') == 1, "MASTER PLAYER tapped quicker than a refresh: acted once")
action(c)
chk(fc(c, 'MASTER') == 1, "  (no second action)")
# the touch-down action kept when the finger slides off onto no tile and lifts before the refresh (tc_release passes on
# a pressed tile only: there tc_hit's -1 equals the -1 "nothing pressed", TVARS+8 goes 1, and the release must not copy
# that -1 over the pending MASTER PLAYER)
TL = tiles_of(1)
NX, NY = next((x, y) for y in range(4, S['Y_INFO'], 4) for x in range(4, 800, 4)
              if all(not (t[0] - 3 <= x <= t[2] + 3 and t[1] - 3 <= y <= t[3] + 3) for t in TL))
c = tcpu()
touch(c, 1, MX, MY)
touch(c, 1, NX, NY)
st = [c.peek32(TV + k) for k in (4, 8, 12)]
touch(c, 0)
st2 = c.peek32(TV + 12)
action(c)
chk(st == [0xffffffff, 1, MK] and st2 == MK and fc(c, 'MASTER') == 1 and c.peek32(TV + 12) == 0xffffffff,
    f"MASTER PLAYER touched, slid off onto no tile ({NX},{NY}), lifted before the refresh: still acted once "
    f"(over nothing {st}, pending after the release {st2:#x})")
c.poke32(FC + F['EDIT'], 2)
touch(c, 1, MX, MY)
action(c)
chk(fc(c, 'MASTER') == 0 and fc(c, 'EDIT') == 0, "MASTER PLAYER off: the edit ends too (the MK2's case 0x1023 either way)")
IK, IX, IY = centre(2, 23)
c = tcpu(2)
touch(c, 1, IX, IY)
chk([c.peek32(TV + k) for k in (4, 8, 12)] == [0xffffffff, 0, IK], "MY TAG's (i) touched: pending at once, nothing pressed")
c = tcpu()
BK, BX, BY = centre(1, 4)
touch(c, 1, BX, BY)
st = [c.peek32(TV + k) for k in (4, 8, 12)]
touch(c, 0)
chk(st == [0xffffffff, 0, BK] and c.peek32(TV + 12) == BK,
    "the BPM box: pending at the touch-down, never pressed (T6-0A, the NXS2: every tile acts at the press)")
# the keypad / key strip with MASTER PLAYER on: the MK2's keypad entry turns MASTER off
# for a BPM or a key (case 0x101f: FUN_0951a816(0)), not for +-%. ea_key(c): the MK2's button index (c 1 = '0', 2..10 =
# '1'..'9'; the key strip's c 1..12 = B F# Db ...)
KV_, K_ = S['KV'], S['K']


def key_btn(c, edit, cidx, shown=None, fresh=0, minor=0):
    c.poke32(FC + F['EDIT'], edit)
    c.poke32(KV_ + K_['FRESH'], fresh)
    c.poke32(KV_ + K_['MINOR'], minor)
    if shown is not None:
        c.poke32(KV_ + K_['SHOWN'], shown)
    c.r[12] = FC
    c.steps = 0
    c.call(S['ea_key'], (cidx,), max_steps=4000)


for name, edit, k, start, cidx, shown, want, mst, dirty in (('BPM 13 + 0', 1, 'BPM', 12800, 1, 13, 13000, 0, 3),
                                                            ('KEY Db (c 3)', 3, 'KEY', 5, 3, None, 6, 0, 3),
                                                            ('+-% 4 (c 5)', 2, 'RANGE', 3, 5, None, 4, 1, 1)):
    c = bk_cpu()
    c.poke32(FC + F['MASTER'], 1)
    c.poke32(FC + F[k], start)
    c.poke32(FC + F['DIRTY'], 0)
    key_btn(c, edit, cidx, shown)
    chk((fc(c, k), fc(c, 'MASTER'), fc(c, 'DIRTY')) == (want, mst, dirty),
        f"keypad / strip with MASTER PLAYER on, {name}: {k} {fc(c, k)}, MASTER {fc(c, 'MASTER')}, sent {fc(c, 'DIRTY'):#x}")
# the keypad's ranges
for name, edit, start, cidx, shown, want in (('BPM 49 then 0: 490', 1, 12800, 1, 49, 49000),
                                             ('BPM 50 then 1: 501, not taken', 1, 12800, 2, 50, 12800),
                                             ('BPM 4 then 0: 40', 1, 12800, 1, 4, 4000),
                                             ('BPM 3 then 9: 39, not taken', 1, 12800, 10, 3, 12800),
                                             ('BPM 500 then 0: 4th digit -> 500', 1, 12800, 1, 500, 50000),
                                             ('+-% 6 (c 7)', 2, 5, 7, None, 6), ('+-% 7 (c 8, grey)', 2, 5, 8, None, 5),
                                             ('+-% 0 (c 1)', 2, 1, 1, None, 0),
                                             ('+-% 10 (read back) then 5', 2, 10, 6, None, 5)):
    c = bk_cpu()
    c.poke32(FC + F['BPM' if edit == 1 else 'RANGE'], start)
    key_btn(c, edit, cidx, shown)
    v = fc(c, 'BPM' if edit == 1 else 'RANGE')
    chk(v == want, f"keypad, {name}: {v} (the MK2's ranges: BPM 40..500, +-% 0..6)")
# the rotary on the BPM KEY page: the UI
# task's fs_rot hands the turns over (K_ROTN), the display task's en_action steps the value of the keypad open
def rot(c, *turns, edit=None):
    if edit is not None:
        c.poke32(FC + F['EDIT'], edit)
    for t in turns:
        c.poke32(ROT_DELTA, t & 0xffffffff)
        c.steps = 0
        c.call(S['fs_rot'], max_steps=2000)
    taken = c.peek32(ROT_DELTA) == 0
    action(c)
    return taken


DEFB, DEFR = fc(bk_cpu(), 'BPM'), fc(bk_cpu(), 'RANGE')     # (the build's first values: 13000, 6)
assert (DEFB, DEFR) == (13000, 6)


def kvv(c, k):
    v = c.peek32(KV_ + K_[k])
    return v - (1 << 32) if v >= 1 << 31 else v


for name, start, master, turns, want, shown_, dirty in (
        ('BPM 128 +3', 12800, 0, (3,), 13100, 131, 1), ('BPM 128.50 -2 (the whole number stepped)', 12850, 0, (-2,), 12600, 126, 1),
        ('BPM 499 +5: 500 at most', 49900, 0, (5,), 50000, 500, 1), ('BPM 41 -10: 40 at least', 4100, 0, (-10,), 4000, 40, 1),
        ('BPM 128 +2 +1 in one refresh', 12800, 0, (2, 1), 13100, 131, 1),
        ('BPM 128 +1 with MASTER on: MASTER off', 12800, 1, (1,), 12900, 129, 3)):
    c = bk_cpu()
    c.poke32(FC + F['BPM'], start)
    c.poke32(FC + F['MASTER'], master)
    c.poke32(FC + F['DIRTY'], 0)
    c.poke32(KV_ + K_['FRESH'], 0)
    c.poke32(KV_ + K_['SHOWN'], start // 100)
    taken = rot(c, *turns, edit=1)
    chk(taken and (fc(c, 'BPM'), kvv(c, 'SHOWN'), kvv(c, 'FRESH'), fc(c, 'MASTER'), fc(c, 'DIRTY'), fc(c, 'EDIT')) ==
        (want, shown_, 1, 0, dirty, 1),
        f"rotary on the BPM keypad, {name}: BPM {fc(c, 'BPM')}, shown {kvv(c, 'SHOWN')}, fresh {kvv(c, 'FRESH')}, MASTER "
        f"{fc(c, 'MASTER')}, sent {fc(c, 'DIRTY'):#x}, still open")
c = bk_cpu()
c.poke32(FC + F['BPM'], 12800)
c.poke32(FC + F['DIRTY'], 0)
taken = rot(c, 4, -4, edit=1)
chk(taken and (fc(c, 'BPM'), fc(c, 'DIRTY')) == (12800, 0), "BPM 128 +4 -4 within one refresh: nothing (no net turn)")
c = bk_cpu()
c.poke32(FC + F['BPM'], 12800)
c.poke32(FC + F['DIRTY'], 0)
key_btn(c, 1, 2, shown=128, fresh=1)            # '1' typed: shown 1, not taken
rot(c, 1, edit=1)
chk((fc(c, 'BPM'), kvv(c, 'SHOWN')) == (12900, 129), "a '1' typed (not taken), then +1: from the BPM taken (128 -> 129)")
key_btn(c, 1, 6, fresh=kvv(c, 'FRESH'))         # then '5': a new number (5, not taken)
chk((fc(c, 'BPM'), kvv(c, 'SHOWN')) == (12900, 5), "  then a digit: a new number (5 shown, 129 kept)")
for name, start, master, turns, want, dirty in (('+-% 3 +3', 3, 1, (3,), 6, 1), ('+-% 5 +4: 6 at most', 5, 0, (4,), 6, 1),
                                                ('+-% 1 -3: 0 at least', 1, 0, (-3,), 0, 1),
                                                ('+-% 0 -1: nothing sent', 0, 0, (-1,), 0, 0),
                                                ('+-% 6 +2: nothing sent', 6, 0, (2,), 6, 0),
                                                ('+-% 10 (read back) -1: 6', 10, 0, (-1,), 6, 1)):
    c = bk_cpu()
    c.poke32(FC + F['RANGE'], start)
    c.poke32(FC + F['MASTER'], master)
    c.poke32(FC + F['DIRTY'], 0)
    rot(c, *turns, edit=2)
    chk((fc(c, 'RANGE'), fc(c, 'MASTER'), fc(c, 'DIRTY'), fc(c, 'BPM')) == (want, master, dirty, DEFB),
        f"rotary on the +-% keypad, {name}: {fc(c, 'RANGE')}, MASTER as it is, sent {fc(c, 'DIRTY'):#x}, BPM untouched")
for edit, nm in ((0, 'closed'), (3, 'the key strip')):
    for turns in (3, -2):
        c = bk_cpu()
        c.poke32(FC + F['KEY'], 5)
        c.poke32(FC + F['DIRTY'], 0)
        taken = rot(c, turns, edit=edit)
        chk(taken and (fc(c, 'KEY'), fc(c, 'BPM'), fc(c, 'RANGE'), fc(c, 'DIRTY')) == (5, DEFB, DEFR, 0),
            f"rotary {turns:+d} with {nm} (F_EDIT {edit}): nothing changed, nothing sent, the turns taken")
c = bk_cpu()
c.poke32(FC + F['DIRTY'], 0)
rot(c, 5, edit=0)                                # turns while closed, then the BPM keypad opened: not applied later
c.poke32(FC + F['EDIT'], 1)
action(c)
chk(fc(c, 'BPM') == DEFB and fc(c, 'DIRTY') == 0, "turns while closed: dropped, not applied once a keypad opens")
c = bk_cpu()
c.poke32(FC + F['EDIT'], 1)
c.poke32(ROT_DELTA, 4)
c.steps = 0
c.call(S['fs_rot'], max_steps=2000)              # 4 turns handed over, then the screen left before the refresh
c.poke32(FC + F['EDIT'], 0)
action(c)
c.poke32(FC + F['EDIT'], 1)
action(c)
chk(fc(c, 'BPM') == DEFB, "turns handed over, the keypad closed before the refresh: dropped there, never later")
c = bk_cpu()
c.poke32(UISTATE, FS_MODE + 2)                   # the info view: dropped, no hand-over
c.poke32(FC + F['EDIT'], 1)
n0 = kvv(c, 'ROTN')
c.poke32(ROT_DELTA, 3)
c.steps = 0
c.call(S['fs_rot'], max_steps=2000)
chk(c.peek32(ROT_DELTA) == 0 and kvv(c, 'ROTN') == n0, "the info view (UI mode 13): the turns dropped, nothing handed over")


# the read-back: 0x3107 -> 0x4004 (stage B's fr_read), stubbed server reply
def entry(prop, flags, vals, typ):
    body = struct.pack('>HBB', prop, flags, typ) + struct.pack('>H', len(vals)) + b''.join(struct.pack('>I', v) for v in vals)
    e = bytearray(0x16) + body
    e += bytes(-len(e) % 4)
    while len(e) < 0x24:
        e += bytes(4)
    struct.pack_into('<I', e, 0, len(e))
    return bytes(e)


def read_back(entries, pre=None):
    c = bk_cpu()
    for k, v in (pre or {}).items():
        c.poke32(FC + F[k], v)
    blob = b''.join(entries)
    BLOB, OBJ = 0x0a800000, 0x0a810000
    for i, b in enumerate(blob):
        c.wb(BLOB + i, b)

    def wait(cpu):
        cpu.poke32(cpu.r[6], 0)
        cpu.poke32(cpu.r[7], len(blob))
        cpu.poke32(cpu.peek32(cpu.r[15]), BLOB)
        cpu.r[0] = 1

    def ret(v):
        def f(cpu): cpu.r[0] = v
        return f
    c.stubs.update({0x08c5289c: ret(OBJ), 0x08e1d954: ret(0), 0x08b725f4: ret(0), 0x08b72528: ret(0), 0x08b72b94: wait,
                    0x08c54d72: ret(0)})
    c.r[10], c.r[11], c.r[12] = 0x0a100000, 0x0a100100, FC
    c.call(S['fr_read'], max_steps=200000)
    return c


for name, bpm, want_range in (('low == high (0 %)', (13000, 13000), 0), ('130 +-6', (12220, 13780), 6),
                              ('centre 120, high 127 (5.83 %: truncated)', (11300, 12700), 5),
                              ('centre 125, high 130 (4 %)', (12000, 13000), 4)):
    c = read_back([entry(6, 1, bpm, 6)], pre=dict(RANGE=3))
    chk((fc(c, 'BPM'), fc(c, 'RANGE'), fc(c, 'BPM_ON')) == ((bpm[0] + bpm[1]) // 2, want_range, 1),
        f"read back BPM {name}: centre {fc(c, 'BPM')}, +-{fc(c, 'RANGE')} % (the MK2's truncation)")
# a reversed pair: the MK2 takes max(low, high) - centre (0x0929db44..db54)
c = read_back([entry(6, 1, (13000, 12000), 6)], pre=dict(RANGE=3))
chk((fc(c, 'BPM'), fc(c, 'RANGE')) == (12500, 4), f"read back BPM low 13000 > high 12000: centre {fc(c, 'BPM')}, "
    f"+-{fc(c, 'RANGE')} % (the MK2's max(low, high) - centre: 4)")
# corrupt pairs (a broken RBFLTR.DAT / reply): fs_div's shift overflowed and looped for ever (the browse task hung)
for name, bpm in (('low 4000, high 0x7fffffff', (4000, 0x7fffffff)), ('low 1048741825, high 1098741825', (1048741825, 1098741825)),
                  ('low 0xffffff00, high 0xffffffff', (0xffffff00, 0xffffffff))):
    try:
        c = read_back([entry(6, 1, bpm, 6)], pre=dict(RANGE=3, BPM=12800))
        chk(True, f"read back corrupt BPM pair {name}: returns (BPM {fc(c, 'BPM')}, +-{fc(c, 'RANGE')})")
    except EmuError as e:
        chk(False, f"read back corrupt BPM pair {name}: {e}")
# fs_div itself: r4 / r5 for dividends at and above 2^31 (the shift overflow) and the usual ones
for n, d in ((0x80000000, 1), (0xffffffff, 1), (0xffffffff, 3), (0xc8000000, 100), (0x7fffffff, 12500), (2500000000, 1098741825),
             (123456, 10), (9, 10), (0, 7)):
    c = bk_cpu()
    try:
        c.call(S['fs_div'], (n, d), max_steps=2000)
        chk(c.r[0] == n // d, f"fs_div {n:#x} / {d}: {c.r[0]:#x} (want {n // d:#x})")
    except EmuError as e:
        chk(False, f"fs_div {n:#x} / {d}: {e}")
c = read_back([entry(6, 1, (12220, 13780), 6), entry(12, 3, (5, 6, 3, 7), 0x11), entry(7, 1, (4, 0), 0),
               entry(15, 1, (0x86,), 0x11)], pre=dict(MASTER=0))
chk((fc(c, 'MASTER'), fc(c, 'KEY'), fc(c, 'KEY_ON'), fc(c, 'RATING'), fc(c, 'COLOR'), fc(c, 'COLOR_ON')) == (1, 5, 1, 4, 0x86, 1),
    "read back: MASTER from KEY's flag (ORed with BPM's), key 5, rating 4, the colour mask 0x86 as it is")
c = read_back([entry(6, 1, (12220, 13780), 6), entry(12, 1, (5, 6, 3, 7), 0x11)], pre=dict(MASTER=1))
chk(fc(c, 'MASTER') == 0, "read back: no master flag in BPM or KEY -> MASTER off (not kept from before)")


# a condition change: the list again only while browse shows the filter's server (stage A's ft_src)
def cond_change(on, same):
    c = bk_cpu()
    calls = []
    av = A['VARS']
    c.poke32(av + A['V']['ON'], on)
    CTXP, CTX, BLK, CONN = 0x09815c08, 0x0a000000, 0x0a100000, 0x0a100100
    c.poke32(CTXP, CTX)
    c.poke32(CTX + 4, 1)
    c.poke32(CTX + 0x6970 + 4, BLK)
    c.poke32(BLK, CONN)
    MSG = 0x0a200000
    c.poke32(MSG + 8, 0x71c)
    c.write(MSG + 0x70, 2, 3)
    c.write(MSG + 0x72, 2, 1)                               # BPM changed

    def ret(v):
        def f(cpu): cpu.r[0] = v
        return f
    c.stubs.update({0x08b72312: ret(1), A['fs_req'] & 0x1fffffff: ret(0), A['ft_src'] & 0x1fffffff: ret(same),
                    A['fs_onoff'] & 0x1fffffff: lambda cpu: calls.append((cpu.r[4], cpu.r[5])),
                    A['fb_hook'] & 0x1fffffff: ret(0)})
    c.call(S['fb2_hook'], (MSG,), max_steps=100000)
    return calls


chk(cond_change(1, 1) == [(1, 1)], "BPM changed, the filter on in the server browse shows: fs_onoff(1, 1), the list again")
chk(cond_change(1, 0) == [], "BPM changed, the filter on in another server: nothing (it stays there, no move)")
chk(cond_change(0, 1) == [], "BPM changed, the filter off: nothing")


# the screen opened by the FILTER key's long press (sub 8, the conditions read): from an unfiltered filterable list the
# filter goes on (the MK2's relist after its screen opens, FUN_0929d476, sends SetFilterOnOff(1) while its
# server's flag is not 1); stage A's fs_onoff(1, 1) turns it on only in a list the MK2 filters (ft_where, verify_tap)
def opened(prevmode, on, same, master=0, sub=8):
    c = bk_cpu()
    log = []
    av = A['VARS']
    c.poke32(av + A['V']['ON'], on)
    c.poke32(S['VARS'] + 0, prevmode)                       # V_PREVMODE
    c.poke32(FC + F['MASTER'], master)
    CTXP, CTX, BLK, CONN = 0x09815c08, 0x0a000000, 0x0a100000, 0x0a100100
    c.poke32(CTXP, CTX)
    c.poke32(CTX + 4, 1)
    c.poke32(CTX + 0x6970 + 4, BLK)
    c.poke32(BLK, CONN)
    MSG = 0x0a200000
    c.poke32(MSG + 8, 0x71c)
    c.write(MSG + 0x70, 2, sub)
    c.write(MSG + 0x72, 2, 1 if sub == 1 else 0)

    def ret(v):
        def f(cpu): cpu.r[0] = v
        return f

    def logged(name, v=0):
        def f(cpu): log.append(name if name != 'onoff' else (name, cpu.r[4], cpu.r[5])); cpu.r[0] = v
        return f
    c.stubs.update({0x08b72312: ret(1), A['fs_req'] & 0x1fffffff: ret(0), A['ft_src'] & 0x1fffffff: ret(same),
                    A['fs_onoff'] & 0x1fffffff: logged('onoff'), A['fb_hook'] & 0x1fffffff: logged('stage A'),
                    S['fr_read'] & 0x1fffffff: logged('read'), S['fm_master'] & 0x1fffffff: logged('master', 3),
                    S['fb_bpm'] & 0x1fffffff: logged('bpm'), S['fb_key'] & 0x1fffffff: logged('key')})
    c.call(S['fb2_hook'], (MSG,), max_steps=100000)
    return log


chk(opened(2, 0, 0) == ['read', ('onoff', 1, 1), 'stage A'],
    "long press from an unfiltered list (UI mode 2): the conditions read, then on (fs_onoff(1, 1): 0x3007(1), the list)")
chk(opened(2, 1, 1) == ['read', 'stage A'], "long press from the filtered list: it stays on, nothing sent (as before)")
chk(opened(2, 1, 0) == ['read', ('onoff', 1, 1), 'stage A'],
    "long press from a list of another server while on elsewhere: on there (as a tap; fs_onoff turns the old one off)")
chk(opened(1, 0, 0) == ['read', 'stage A'] and opened(4, 0, 0) == ['read', 'stage A'],
    "the screen opened from the playback screen / INFO: the filter left as it is")
chk(opened(2, 0, 0, master=1) == ['read', 'master', 'bpm', 'key', ('onoff', 1, 1), 'stage A'],
    "with MASTER PLAYER on: the master's BPM / key sent first, then on")
chk(opened(2, 1, 1, master=1) == ['read', 'master', 'bpm', 'key', ('onoff', 1, 1), 'stage A'],
    "  already filtered, MASTER PLAYER on: the list again after the master's values (as before)")
chk(opened(2, 0, 0, sub=1) == ['read', 'stage A'], "stage A's sub 1 (a tap's on): not ours to turn on (stage A does)")


# the header count on the TRACK FILTER page (en_bar): "[%4d]" / "[>999]" while browse shows the filter's server
def header(on, same, count, fn='en_bar', node=3, shk='SH'):
    c = bk_cpu()
    texts = []
    av = A['VARS']
    c.poke32(av + A['V']['ON'], on)
    c.poke32(av + A['V']['COUNT'], count)

    def ret(v):
        def f(cpu): cpu.r[0] = v
        return f
    c.stubs.update({A['ft_src'] & 0x1fffffff: ret(same), F_GETNODE: ret(0), S['en_font'] & 0x1fffffff: ret(0),
                    F_SETTEXT: lambda cpu: texts.append((cpu.r[5], utf16(cpu, cpu.r[6])))})
    sh = S[shk]
    for i in range(8):
        c.poke32(sh + 4 * i, 0xffffffff)
    c.r[8], c.r[12], c.r[13] = PANEL, FC, sh
    c.call(S[fn], max_steps=200000)
    return [t for n, t in texts if n == node]


for cnt in (0, 24, 999, 1000, 4321):
    want = '[>999]' if cnt >= 1000 else f"[{cnt:4d}]"
    got = header(1, 1, cnt)
    chk(got == [want], f"TRACK FILTER header count {cnt}: {got} (the MK2's '{want}')")
for fn, node, shk, nm in (('en_bar2', 2, 'SH2', 'the MY TAG page'), ('en_bar3', 3, 'SH3', 'the info view')):
    chk([header(1, 1, n, fn, node, shk) for n in (7, 1500)] == [['[   7]'], ['[>999]']] and header(1, 0, 7, fn, node, shk) == [''],
        f"{nm}'s header ({fn}, node {node}): '[   7]', '[>999]'; nothing in another server")
chk(header(1, 0, 24) == [''], "TRACK FILTER header, the filter on in another server: no count")
chk(header(0, 1, 24) == [''], "TRACK FILTER header, the filter off: no count")
print('RESULT:', 'OK' if ok else 'FAILED')
sys.exit(0 if ok else 1)
