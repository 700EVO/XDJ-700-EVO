"""Unit-test the WAVEFORM CURRENT POSITION stage (build_wcp.py) on the SH-4 interpreter: the patched app's own bytes run, the
stock routines around them are stubbed; the rasterizer blocks are run side by side with the STOCK app's.

  * hooks: the three MY SETTINGS pool words, the packer / unpacker chain literals point at our entries, every chain target is
    what the word held in the input app; the four rasterizer blocks call our routines
  * window (main screen and PERFORM): for CENTER the patched block leaves exactly what the stock block leaves (first screen
    column r2, end column r6, first data column frame +20, every other register but the scratch ones) over a sweep of positions
    and track lengths (start of the track, middle, end, short tracks); for LEFT the CDJ-3000 geometry: 125 columns before the
    playhead, 375 after
  * playhead line (main screen 71 x 2 rows, PERFORM 33 x 2 rows or, under the 55-row PERFORM waveform, 71 x 1): the pixels the stock loop paints, at columns 249..251 for
    CENTER (identical to stock, also the registers and frame +12 left behind) and 124..126 for LEFT
  * import: a mounted stick's device block (magic 0x12345678) whose byte 13 changes to 0x01 / 0x02 sets the option; 0, an
    unknown value, no magic or an unchanged byte do not
  * the pick (wp_set): value, flash record (packer), and with a ready stick: block byte 13, table flag |= 8, the request
    (index 0, slot 3) and the settings-task event 0x1000, all inside the stock lock / unlock; busy request = no event; no stick
    = value + record only
  * record: packer byte 7 bit 3 of the current buffer (others kept), unpacker (r5 = 0: CENTER), both chained, registers kept
    (PLAYER_COPY = False: the unpacker always sets CENTER; the packer leaves the record alone - byte 7 bit 3 is MONO
    WAVEFORM COLOR's)
  * MY SETTINGS: wp_get (LEFT only when WS == 2) for the one MY SETTINGS engine (lib/xdjtools/ms_engine.py; the row:
    verify_myrows.py); the pick's stick part is ds_write (lib/xdjtools/devsetting.py), r0 = 1 / 0; pool words stock
  * deck track (only when the input has the Colored Waveforms LINK stage: syms TRKPHO): window and line follow
    TRKPHO (a LINK track's source playhead, 1 / 2) over WS while TRKP (the source player, TRKPHO + 1) is non-zero;
    TRKPHO 0 or TRKP 0 (an own track, whatever a latch / sync interleaving left in TRKPHO) = WS; the stick import keeps
    writing WS only

usage: verify_wcp.py <patched app> <stock app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL

APP, STOCK = sys.argv[1], sys.argv[2]
B = 0x08000000
IMG = open(APP, 'rb').read()
SIMG = open(STOCK, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
L = SY['labels']
WS, LIVE, FLAG, REQ, FLGID, CH = SY['WS'], SY['LIVE'], SY['FLAG'], SY['REQ'], SY['FLGID'], SY['chain']
READY, LOCK, UNLOCK, SETFLG = 0x08cfaa94, 0x08cfc160, 0x08cfc186, 0x08e009ac
REC_PACK, REC_BUF, REC_IDX, REC_UNPACK = 0x08d69b92, 0x0b707dd0, 0x0e7341ec, 0x08d6a230
POOL_SHOW, POOL_PUSH, POOL_BUILD = 0x08b8afe8, 0x08b91828, 0x08b998d0
REFRESH, CLEAR, FINISH, STRCPY = 0x08b93862, 0x08b8bf28, 0x08b8bb6a, 0x08dfb0c4
CENTER, LEFT = 1, 2

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def cpu(img=IMG):
    c = CPU(bytearray(img))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    return c


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def kept(c, skip=()):
    return all(c.r[i] == v for i, v in SENT.items() if i not in skip)


def wipe(c):
    for i in range(0, 8):
        c.r[i] = 0xdeadbee0 + i


# ================================================================================================ hooks
print("hooks")
check((u32(POOL_SHOW), u32(POOL_PUSH), u32(POOL_BUILD)) == (0x08dcb850, 0x08b8ca40, 0x08b8a9f0),
      "MY SETTINGS pool words left stock (the one MY SETTINGS engine owns them, audit T4-6)")
check(u32(REC_PACK + 6) == L['wp_pack'] and u32(REC_UNPACK + 8) == L['wp_unpack'], "packer / unpacker literals")
for a, name in ((0x08dc3a60, 'qw_win'), (0x08dc27e8, 'qw_win'), (0x08dc4040, 'qw_dline'), (0x08dc2d7c, 'qw_pline')):
    check(u32(a) == L[name], f"block literal {a:#x} -> {name}")
check(IMG[0x08dc3a74 - B:0x08dc402e - B] == SIMG[0x08dc3a74 - B:0x08dc402e - B], "main screen rasterizer unchanged between the blocks")
check(IMG[0x08dc27fc - B:0x08dc2d6e - B] == SIMG[0x08dc27fc - B:0x08dc2d6e - B], "PERFORM rasterizer unchanged between the blocks")

# ================================================================================================ window
print("window")
FRAME = 0x0ffe0000


TRKPHO = SY.get('TRKPHO')            # the deck track's playhead (LINK track settings), None = not built in


def run_win(img, start, merge, cur, tot, mode=CENTER, trk=None, trkp=2):
    c = cpu(img)
    if trk is not None:
        c.wb(TRKPHO, trk); c.wb(TRKPHO + 1, trkp)         # TRKPHO and TRKP (the source player: 0 = own media)
    c.r[15] = FRAME
    c.r[0], c.r[4], c.r[5] = tot, 250, cur
    c.r[1], c.r[3], c.r[7] = 0x11111111, 0x33333333, 0x77777777
    c.r[13] = 0xffe7ffff
    c.fpscr = 0x00080001
    c.poke32(FRAME + 20, 0xaaaaaaaa)
    c.poke32(LIVE, 0)                               # no stick block
    if img is IMG:
        c.wb(WS, mode); c.wb(WS + 1, 0)
    c.call(start, pr=merge)
    regs = {i: c.r[i] for i in range(16)}
    return regs, c.peek32(FRAME + 20), c.fpscr


random.seed(3)
cases = [(0, 1000), (1, 1000), (100, 1000), (124, 1000), (125, 1000), (126, 1000), (249, 1000), (250, 1000), (251, 1000),
         (400, 1000), (624, 1000), (625, 1000), (626, 1000), (749, 1000), (750, 1000), (751, 1000), (875, 1000), (999, 1000),
         (1000, 1000), (0, 0), (10, 30), (200, 300), (5000, 90000)] + \
        [(c_, c_ + random.randrange(0, 2000)) for c_ in (random.randrange(0, 60000) for _ in range(40))]
for name, start, merge, scratch in (("main screen", 0x08dc3a46, 0x08dc3a74, (9, 10)), ("PERFORM", 0x08dc27d2, 0x08dc284c, (12, 13))):
    n_c = n_l = 0
    for cur, tot in cases:
        s, s20, sf = run_win(SIMG, start, merge, cur, tot)
        p, p20, pf = run_win(IMG, start, merge, cur, tot, CENTER)
        same = all(p[i] == s[i] for i in range(16) if i not in scratch) and p20 == s20 and pf == sf
        n_c += same
        if not same and n_c < 3:
            print(f"    {name} CENTER cur {cur} tot {tot}: stock {[hex(s[i]) for i in (2, 6)]} {s20} / ours {[hex(p[i]) for i in (2, 6)]} {p20}")
        q, q20, qf = run_win(IMG, start, merge, cur, tot, LEFT)
        Lh, R = 125, 375
        if cur > Lh:
            want2, want20 = 0, cur - Lh
        else:
            want2, want20 = Lh - cur, 0
        rem = (tot - cur) & 0xffffffff
        want6 = 500 if rem >= R else (rem + Lh - 1) & 0xffffffff
        ok = q[2] == want2 and q20 == want20 and q[6] == want6 and all(q[i] == s[i] for i in (0, 1, 3, 4, 5, 7, 8, 11, 14, 15)) and qf == sf
        n_l += ok
        if not ok and n_l < 3:
            print(f"    {name} LEFT cur {cur} tot {tot}: r2 {q[2]} r6 {q[6]} +20 {q20}, want {want2} {want6} {want20}")
    check(n_c == len(cases), f"{name}: CENTER = stock block ({n_c}/{len(cases)})")
    check(n_l == len(cases), f"{name}: LEFT = 125 / 375 geometry ({n_l}/{len(cases)})")

# ================================================================================================ playhead line
print("playhead line")
DCANVAS = 0x0c0a6fbc
PCANVAS = SY['P_CANVAS']


def run_line(img, start, stop, mode, perform, trk=None, trkp=2):
    c = cpu(img)
    if trk is not None:
        c.wb(TRKPHO, trk); c.wb(TRKPHO + 1, trkp)
    c.r[15] = FRAME
    c.r[0] = 0xfedc
    c.r[2] = 0x00080001                              # the FPSCR value the stock code restores
    c.poke32(FRAME + 12, DCANVAS)
    if img is IMG:
        c.wb(WS, mode)
    c.writes.clear()
    c.call(start, pr=stop, max_steps=100000)
    px = sorted({(w[0] - ((PCANVAS if perform else DCANVAS) & 0x1fffffff)) for w in c.writes if w[1] == 2})
    regs = {i: c.r[i] for i in range(16)}
    return px, regs, c.peek32(FRAME + 12), c.fpscr


# the PERFORM line under the Colored Waveforms 55-row PERFORM waveform (its stage rewrites the stock line to one
# row a step, rows 0..70) or the stock 50-row one (33 x 2 rows = rows 0..65): the stage keeps whichever its input has
P55 = SIMG[0x08dc2d7e - B:0x08dc2d80 - B] == bytes.fromhex('47e4')
for name, start, stop, rows, perform in (("main screen", 0x08dc402e, 0x08dc4064, 142, False),
                                         ("PERFORM", 0x08dc2d6e, 0x08dc2d9a, 71 if P55 else 66, True)):
    s_px, s_r, s12, sf = run_line(SIMG, start, stop, CENTER, perform)
    c_px, c_r, c12, cf = run_line(IMG, start, stop, CENTER, perform)
    l_px, l_r, l12, lf = run_line(IMG, start, stop, LEFT, perform)
    cols = lambda px: sorted({(o % 0x3f0) // 2 for o in px})
    nrows = lambda px: len({o // 0x3f0 for o in px})
    check(cols(s_px) == [249, 250, 251] and nrows(s_px) == rows, f"{name}: stock line at {cols(s_px)}, {nrows(s_px)} rows")
    check(c_px == s_px and all(c_r[i] == s_r[i] for i in range(16)) and c12 == s12 and cf == sf,
          f"{name}: CENTER line = stock (pixels, registers, frame +12)")
    check(cols(l_px) == [124, 125, 126] and nrows(l_px) == rows and len(l_px) == len(s_px), f"{name}: LEFT line at {cols(l_px)}, {nrows(l_px)} rows")
    check(all(l_r[i] == s_r[i] for i in range(16) if i not in (2, 5, 6)) and l12 == s12 and lf == sf,
          f"{name}: LEFT leaves the other registers / frame +12 as stock")

# ================================================================================================ deck track (LINK)
# with the Colored Waveforms LINK stage in the input, both readers take TRKPHO (the LINK track's source media:
# 1 CENTER / 2 LEFT) before WS; 0 = own media = WS.  The geometry must follow TRKPHO whatever WS says.
if TRKPHO is not None:
    print("deck track (LINK)")
    check(TRKPHO == 0x080fc00d and IMG[TRKPHO - B] == 0, f"TRKPHO {TRKPHO:#x} starts at 0 (own media)")
    lits = [B + o for o in range(0, len(IMG) - 3, 4) if struct.unpack_from('<I', IMG, o)[0] == TRKPHO]
    check(len(lits) == 1 and L['qw_win'] <= lits[0] < L['wp_pack'], f"one literal to TRKPHO, in the rasterizer routines: {[hex(x) for x in lits]}")
    sub = [(0, 1000), (124, 1000), (250, 1000), (626, 1000), (999, 1000), (10, 30), (5000, 90000)]
    for name, start, merge, scratch in (("main screen", 0x08dc3a46, 0x08dc3a74, (9, 10)), ("PERFORM", 0x08dc27d2, 0x08dc284c, (12, 13))):
        for cur, tot in sub:
            s_, s20, sf = run_win(SIMG, start, merge, cur, tot)
            l_, l20, lf = run_win(IMG, start, merge, cur, tot, LEFT)
            for ws, trk, trkp, want in ((CENTER, LEFT, 2, 'L'), (LEFT, CENTER, 2, 'C'), (LEFT, 0, 2, 'L'), (CENTER, 0, 2, 'C'),
                                        (CENTER, LEFT, 0, 'C'), (LEFT, CENTER, 0, 'L'), (CENTER, LEFT, 0x11, 'L')):
                p, p20, pf = run_win(IMG, start, merge, cur, tot, ws, trk, trkp)
                ref = (s_, s20, sf) if want == 'C' else (l_, l20, lf)
                same = all(p[i] == ref[0][i] for i in range(16) if i not in scratch) and p20 == ref[1] and pf == ref[2]
                check(same, f"{name} cur {cur} tot {tot}: WS {ws} TRKPHO {trk} TRKP {trkp} -> {'CENTER' if want == 'C' else 'LEFT'} geometry")
    for name, start, stop, perform in (("main screen", 0x08dc402e, 0x08dc4064, False), ("PERFORM", 0x08dc2d6e, 0x08dc2d9a, True)):
        c_ = run_line(IMG, start, stop, CENTER, perform)
        l_ = run_line(IMG, start, stop, LEFT, perform)
        for ws, trk, trkp, ref, want in ((CENTER, LEFT, 2, l_, 'LEFT'), (LEFT, CENTER, 2, c_, 'CENTER'), (LEFT, 0, 2, l_, 'LEFT'),
                                         (CENTER, 0, 2, c_, 'CENTER'), (CENTER, LEFT, 0, c_, 'CENTER'), (LEFT, CENTER, 0, l_, 'LEFT')):
            px, r, f12, ff = run_line(IMG, start, stop, ws, perform, trk, trkp)
            check(px == ref[0] and all(r[i] == ref[1][i] for i in range(16)) and f12 == ref[2] and ff == ref[3],
                  f"{name} line: WS {ws} TRKPHO {trk} TRKP {trkp} -> the {want} line (pixels, registers, frame +12)")
    # the stick import keeps writing the OWN option while a LINK track's value is in force, and never touches TRKPHO
    c = cpu()
    c.r[15] = FRAME
    c.r[0], c.r[4], c.r[5] = 1000, 250, 300
    c.poke32(LIVE, 0x12345678); c.wb(LIVE + 13, 2)
    c.wb(WS, CENTER); c.wb(WS + 1, 0); c.wb(TRKPHO, CENTER); c.wb(TRKPHO + 1, 2)
    c.call(0x08dc3a46, pr=0x08dc3a74)
    check(c.rb(WS) == LEFT and c.rb(TRKPHO) == CENTER and c.peek32(FRAME + 20) == 300 - 250,
          f"import under a LINK track: WS {c.rb(WS)} (want LEFT), TRKPHO {c.rb(TRKPHO)} kept, the window CENTER (first data column {c.peek32(FRAME + 20)})")
else:
    print("deck track (LINK): not built in (no Colored Waveforms LINK stage in the input)")
    check(not any(struct.unpack_from('<I', IMG, o)[0] == 0x080fc00d for o in range(L['qw_win'] - B, L['wp_pack'] - B, 2)),
          "no TRKPHO literal without the LINK stage")

# ================================================================================================ import
print("import")
for magic, last, byte, start, want in ((0x12345678, 0, 2, 1, 2), (0x12345678, 0, 1, 2, 1), (0x12345678, 2, 2, 1, 1),
                                        (0x12345678, 0, 0, 2, 2), (0x12345678, 0, 7, 1, 1), (0, 0, 2, 1, 1), (0x12345677, 1, 2, 1, 1)):
    c = cpu()
    c.r[15] = FRAME
    c.r[0], c.r[4], c.r[5] = 1000, 250, 300
    c.poke32(LIVE, magic); c.wb(LIVE + 13, byte)
    c.wb(WS, start); c.wb(WS + 1, last)
    c.call(0x08dc3a46, pr=0x08dc3a74)
    seen = byte if magic == 0x12345678 else last
    check(c.rb(WS) == want and c.rb(WS + 1) == seen, f"magic {magic:#x} last {last} byte {byte} start {start}: value {c.rb(WS)} seen {c.rb(WS + 1)}")

# ================================================================================================ the pick
print("pick")


def pick_rig(value, ready=1, magic=0x12345678, req3c=0xff, req0=0):
    c = cpu()
    log = []
    c.poke32(LIVE, magic); c.wb(LIVE + 13, 0x01); c.wb(LIVE + 10, 0x04)
    c.poke32(FLAG, 0x101)
    c.poke32(REQ, req0); c.poke32(REQ + 0x3c, req3c); c.poke32(REQ + 0x40, 0x55)
    c.poke32(FLGID, 0x2d)
    c.wb(WS, 3 - value); c.wb(WS + 1, 0)
    state = {'locked': 0}

    def s_ready(cc):
        log.append(('ready', cc.r[4], cc.r[5])); wipe(cc); cc.r[0] = ready

    def s_lock(cc):
        log.append(('lock',)); state['locked'] += 1; wipe(cc); cc.r[0] = 0x5a5a0000 + state['locked']

    def s_unlock(cc):
        log.append(('unlock', cc.r[4])); state['locked'] -= 1; wipe(cc)

    def s_flg(cc):
        log.append(('setflg', cc.r[4], cc.r[5], state['locked'], cc.peek32(REQ + 0x3c), cc.peek32(REQ + 0x40))); wipe(cc)

    def s_pack(cc):
        log.append(('pack', cc.rb(WS))); wipe(cc)
    for a, f in ((READY, s_ready), (LOCK, s_lock), (UNLOCK, s_unlock), (SETFLG, s_flg), (REC_PACK, s_pack)):
        stub(c, a, f)
    c.rv = c.call(L['wp_set'], (value,))
    return c, log


for value in (LEFT, CENTER):
    c, log = pick_rig(value)
    names = [x[0] for x in log]
    check(names == ['pack', 'ready', 'lock', 'unlock', 'lock', 'setflg', 'unlock'], f"pick {value}: calls {names}")
    check(log[0] == ('pack', value) and log[1][1:] == (0, 3), f"pick {value}: record packed with the value, ready(0, 3)")
    check(c.rb(LIVE + 13) == value and c.rb(LIVE + 10) == 0x04 and c.peek32(FLAG) == 0x109 and c.rb(WS + 1) == value,
          f"pick {value}: block byte 13 {c.rb(LIVE + 13)}, byte 10 kept, flag {c.peek32(FLAG):#x}")
    fl = [x for x in log if x[0] == 'setflg'][0]
    check(fl[1:] == (0x2d, 0x1000, 1, 0, 3), f"pick {value}: event {fl}")
    check(log[3][1] == 0x5a5a0001 and log[6][1] == 0x5a5a0001 and kept(c), "pick: unlock with the lock's token, registers kept")
    check(c.rv == 1, f"pick {value}: r0 = 1 (went to the stick's block)")
c, log = pick_rig(LEFT, req3c=0)
check([x[0] for x in log] == ['pack', 'ready', 'lock', 'unlock'] and c.rb(LIVE + 13) == LEFT, "busy request: block written, no event")
c, log = pick_rig(LEFT, req0=1)
check([x[0] for x in log] == ['pack', 'ready', 'lock', 'unlock'], "request busy (+0): no event")
c, log = pick_rig(LEFT, ready=0)
check([x[0] for x in log] == ['pack', 'ready'] and c.rb(LIVE + 13) == 1 and c.rb(WS) == LEFT and c.rv == 0 and c.rb(WS + 1) == 0,
      "no stick ready: value + record only, r0 = 0, WS+1 untouched")
c, log = pick_rig(LEFT, magic=0)
check([x[0] for x in log] == ['pack', 'ready'] and c.rb(LIVE + 13) == 1, "no device block: value + record only")

# ================================================================================================ record
# build_wcp.py PLAYER_COPY: False (boot = CENTER) = no player copy - pack leaves the record alone (byte 7 bit 3 is
# MONO's), unpack sets CENTER whatever the record holds; True = the player keeps the value in byte 7 bit 3.
import re
PLAYER_COPY = bool(re.search(r'^PLAYER_COPY = True\s*$', open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                          'build_wcp.py')).read(), re.M))
print(f"record (PLAYER_COPY = {PLAYER_COPY}: {'value kept on the player' if PLAYER_COPY else 'no player copy, boot = CENTER'})")
for idx in (0, 1):
    for v in (CENTER, LEFT):
        for old in (0x00, 0xff, 0x08, 0xf7, 0x07):
            c = cpu()
            c.poke32(REC_IDX, idx)
            c.wb(REC_BUF + idx * 40 + 7, old)
            c.wb(WS, v)
            got = {}
            stub(c, CH['pack'], lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], kept=kept(cc)))
            c.call(L['wp_pack'], (0x1111, 0x2222))
            b = c.rb(REC_BUF + idx * 40 + 7)
            # PLAYER_COPY = False: the record byte is left as it was (byte 7 bit 3 is MONO
            # WAVEFORM COLOR's)
            want = ((old & 0xf7) | (8 if v == LEFT else 0)) if PLAYER_COPY else old
            check(b == want and got == dict(r4=0x1111, r5=0x2222, kept=True), f"pack idx {idx} v {v} old {old:#x} -> {b:#x} (want {want:#x})")
for flag in (0, 1):
    for b7 in (0x00, 0x08, 0xff, 0xf7):
        c = cpu()
        rec = 0x0ffc0000
        c.wb(rec + 7, b7)
        c.wb(WS, 9)
        got = {}
        stub(c, CH['unpack'], lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], kept=kept(cc)))
        c.call(L['wp_unpack'], (rec, flag))
        want = LEFT if (PLAYER_COPY and flag and b7 & 8) else CENTER
        check(c.rb(WS) == want and got == dict(r4=rec, r5=flag, kept=True), f"unpack flag {flag} byte 7 {b7:#x} -> {c.rb(WS)}")

# ================================================================================================ MY SETTINGS getter
# (the row is the one MY SETTINGS engine's, tested by lib/xdjtools/verify_myrows.py, which also
# runs ds_write against the stock setter FUN_08cfac26)
print("MY SETTINGS getter")
for ws, want in ((LEFT, LEFT), (CENTER, CENTER), (0, CENTER), (3, CENTER), (0xff, CENTER)):
    c = cpu()
    c.wb(WS, ws)
    rv = c.call(L['wp_get'], max_steps=100)
    check(rv == want and kept(c), f"wp_get WS {ws}: {rv}, want {want} (LEFT only when WS == 2)")
check(L['wp_set'] < L['wp_get'] < L['ds_write'], "wp_get / ds_write after wp_set (verify_linkset's pick side)")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
