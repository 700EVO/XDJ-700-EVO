"""Unit-test the LINK TRACK SETTINGS (build_link.py) on the SH-4 interpreter: the WAVEFORM COLOR of the
media a LINK track comes from (the XDJ-1000MK2's mechanism) and its PLAYHEAD POSITION (the CDJ-3000's rule).

The patched app's own bytes run, entered through the trampolines the stage put in the stock code:
  SYNC  at 0x08da1ce0 (the 700's periodic LINK function, the twin of the MK2's FUN_094faff8 0x094ff922): players 1..4
        but the own one, present + slot state 2 + no pending write, slots 3 then 2, and the rekordbox players 0x11..0x12 /
        0x29..0x2c slot 4: block bytes 8..11 (player table PT + p * 0x11c + 0xd0 / 0xf0) -> device entry +0xa4..+0xa7;
        the loaded LINK track's source -> TRKCOL / TRKPHO (LCHG counts the MK2's "byte 9 / 10 changed"); then the stock
        own-number dispatch it displaced: the run must end at the stock target with r0 = [sp+0x118], T and r1..r15 as stock
  LATCH at 0x08d8ed4a (the waveform task's 0x1000 path, right after FUN_08cfb526 accepted the track descriptor sp+0 =
        {player, slot, type, 0}): own media -> TRKCOLP = DEVSET_COLOR, TRKPHO 0; a LINK track -> TRKCOL / TRKPHO from the
        source media (block magic + valid value, else BLUE / CENTER), TRKCOLP = TRKCOL; then the displaced call: the run must
        reach 0x08d8ed54 with r13 = FUN_08d9b7b0, r1 = FPSCR, T = (r0 == 4), the stack balanced and everything else as on entry
Sources named as the models they stand for: an XDJ-1000MK2 (0x124-byte status, subtype 5, DEVSETTING blocks at 0xd0 /
0xf0: magic + colour + playhead) and an XDJ-1000 MK1-like source (0x11b-byte status, no settings block: the player table
block stays zero -> BLUE / CENTER, correct for a BLUE-only player).
Static: the readers (every literal to TRKCOLP / TRKPHO / DEVSET_COLOR / WS in the image, classified), the hooks' bytes.
Mutations: --mutate runs every scenario on copies of the app with one condition in the cave flipped and reports which
the tests catch (every one must be caught).

usage: verify_linkset.py <patched app> [<wcp stage syms.json>] [--mutate]"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, EmuError
import linklayout as LL

ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
MUTATE = '--mutate' in sys.argv
APP = ARGS[0]
WCP = json.load(open(ARGS[1])) if len(ARGS) > 1 else None
B = 0x08000000
IMG0 = bytes(open(APP, 'rb').read())

TRKCOLP, TRKCOL, TRKPHO, TRKP, TRKS, LCHG = 0x080fc008, 0x080fc00c, 0x080fc00d, 0x080fc00e, 0x080fc00f, 0x080fc010
DEVSET_COLOR = 0x0a8be93a
OWNS, DEV, PT, MAGIC = 0x0a8be54c, 0x0a8be6a8, 0x0a8d0150, 0x12345678
SY_HOOK, LT_HOOK, LT_BACK = 0x08da1ce0, 0x08d8ed4a, 0x08d8ed54
STATE = 0x0ba133e0 + 0x1660        # FUN_08d9b7b0's word (4 = DISC playing): the displaced call's result
SP2 = 0x0ffd0000                   # the other task's stack in the interleaving tests
SY_T = {1: 0x08da1d0c, 2: 0x08da1d38, 3: 0x08da1d62, 4: 0x08da1db4}
SY_DEF = 0x08da1ddc
SP = 0x0fff0000
DESC = 0x0c000100
SENT = {i: 0x5e000000 + 0x111 * i for i in range(1, 15)}

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        if not QUIET:
            print("  FAIL:", msg)


QUIET = False
u16 = lambda im, a: struct.unpack_from('<H', im, a - B)[0]
u32 = lambda im, a: struct.unpack_from('<I', im, a - B)[0]


def tramp(im, at):
    if at % 4:                          # 0x08d8ed4a: d001 402b 0009 + the literal at +6
        return [u16(im, at + 2 * i) for i in range(3)] == [0xd001, 0x402b, 0x0009] and 0x080fe200 <= u32(im, at + 6) < 0x080fe900
    return [u16(im, at + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009] and 0x080fe200 <= u32(im, at + 8) < 0x080fe900


# ------------------------------------------------------------------------------------------------ rig
def entry(p, s):
    return DEV + p * 0x3fc + s * 0xa4


def block(p, s):
    return PT + p * 0x11c + (0xf0 if s == 2 else 0xd0)


def new(im, own=1, own_mode='word'):
    c = CPU(bytearray(im))
    c.r[15] = SP
    for i, v in SENT.items():
        c.r[i] = v
    # this player's number, FUN_08cfa7d8's rule: (+0x98 == 1 or +0 == 0) ? +0x9c : +0
    if own_mode == 'word':
        c.poke32(OWNS, own); c.poke32(OWNS + 0x98, 0); c.poke32(OWNS + 0x9c, 0x33)
    elif own_mode == 'alt98':
        c.poke32(OWNS, 0x33); c.poke32(OWNS + 0x98, 1); c.poke32(OWNS + 0x9c, own)
    else:                                   # 'alt0': +0 is 0 -> +0x9c
        c.poke32(OWNS, 0); c.poke32(OWNS + 0x98, 0); c.poke32(OWNS + 0x9c, own)
    return c


def src(c, p, s, present=1, state=2, pending=0, magic=MAGIC, col=3, ph=1, b8=1, b9=1, b11=1):
    """a source (player p, slot s) as the 700's handlers leave it: device record + the player table block"""
    c.poke32(DEV + p * 0x3fc, present)
    e = entry(p, s)
    c.poke32(e + 8, state)
    c.poke32(e + 0xa0, 0x100 | (8 if pending else 0))
    k = block(p, s)
    c.poke32(k, magic); c.poke32(k + 4, 1 if magic else 0)
    for i, v in ((8, b8), (9, b9), (10, col), (11, b11), (12, 1), (13, ph)):
        c.wb(k + i, v)


def devbytes(c, p, s):
    return [c.rb(entry(p, s) + 0xa4 + i) for i in range(4)]


def setdev(c, p, s, b):
    for i, v in enumerate(b):
        c.wb(entry(p, s) + 0xa4 + i, v)


TRKLO, TRKHI = TRKCOLP & 0x1fffffff, (LCHG + 4) & 0x1fffffff


def run_to(c, start, stops, max_steps=20000, pause=None):
    """run from start until pc in stops; pause(c) -> True stops early (pc left where it is).  Every TRK-block write is
    logged with the IMASK in force (c.trkw) and every step's (pc, IMASK) (c.ptrace)."""
    if start is not None:
        c.pc, c.pr = start, 0x0ffffff0
    n = 0
    c.trkw = getattr(c, 'trkw', [])
    c.ptrace = getattr(c, 'ptrace', [])
    while c.pc not in stops:
        if pause and pause(c):
            return None
        k = len(c.writes)
        c.ptrace.append((c.pc, getattr(c, 'imask', 0)))
        c.step()
        for a, n_, v in c.writes[k:]:
            if TRKLO <= a < TRKHI:
                c.trkw.append((a, n_, v, getattr(c, 'imask', 0)))
        n += 1
        if n > max_steps or c.pc == 0x0ffffff0:
            raise EmuError(f"no stop reached (pc {c.pc:#x})")
    return c.pc


def regs(c):
    return dict(r=list(c.r), pc=c.pc, pr=c.pr, T=c.T, srx=getattr(c, 'srx', 0x40000000), imask=getattr(c, 'imask', 0),
                macl=c.macl, fpscr=c.fpscr)


def setregs(c, st):
    c.r[:] = st['r']; c.pc, c.pr, c.T, c.srx, c.imask, c.macl, c.fpscr = (st[k] for k in ('pc', 'pr', 'T', 'srx', 'imask', 'macl', 'fpscr'))


def sync(c, own_word=1):
    """one pass: r15 = the periodic function's frame, [sp+0x118] = its own-number word"""
    c.r[15] = SP
    c.poke32(SP + 0x118, own_word)
    c.T = 1
    stop = run_to(c, SY_HOOK, set(SY_T.values()) | {SY_DEF})
    return stop


def latch(c, p, s, typ=1, sp=SP, pause=None):
    """the waveform task at 0x08d8ed4a: the descriptor at its sp+0 (copied there from 0x0ba2bc64)"""
    c.r[15] = sp
    c.wb(sp, p); c.wb(sp + 1, s); c.wb(sp + 2, typ); c.wb(sp + 3, 0); c.poke32(sp + 4, 0x1234)
    return run_to(c, LT_HOOK, {LT_BACK}, pause=pause)


def trk(c):
    return dict(colp=c.peek32(TRKCOLP), col=c.rb(TRKCOL), ph=c.rb(TRKPHO), p=c.rb(TRKP), s=c.rb(TRKS), chg=c.peek32(LCHG))


def deck_colour(c):
    """what every colour renderer reads: *TRKCOLP"""
    return c.rb(c.peek32(TRKCOLP))


# ------------------------------------------------------------------------------------------------ srccol
def srccol_of(c, p, s_, typ=1):
    """srccol (the latch's colour rule as a pure function, build_link.py) on the key {p, s, typ, 0}: r0, and every
    other register / the stack / memory as before"""
    k = 0x0c0e0000
    c.wb(k, p); c.wb(k + 1, s_); c.wb(k + 2, typ); c.wb(k + 3, 0)
    st = regs(c)
    nw = len(c.writes)
    c.r[4] = k
    c.r[15] = SP2
    r = [c.r[i] for i in range(16)]
    c.pc, c.pr = u32(bytes(c.img), LL.SRCCOL_PTR), 0x0ffffff0
    n = 0
    while c.pc != 0x0ffffff0:
        c.step(); n += 1
        assert n < 400, "srccol does not return"
    got = c.r[0]
    ok = all(c.r[i] == r[i] for i in range(1, 16)) and not [w for w in c.writes[nw:] if not (SP2 - 16 <= (w[0] & 0x1fffffff) < SP2)]
    setregs(c, st)
    return got, ok


def srccol_and_settle(im):
    """ srccol = the latch's colour on every latch scenario's source; the latch's DISC exit settles a retrigger"""
    print("srccol (the overview's source colour) / the DISC settle")
    grid = []
    for own_mode in ('word', 'alt98', 'alt0'):
        for p in (0, 2):
            grid.append((dict(own=2, own_mode=own_mode), p, 3, None))
    for col in (3, 4, 1, 0, 2, 7, 0x83):
        grid.append((dict(own=1), 2, 3, dict(col=col)))
    grid += [(dict(own=1), 3, 3, dict(magic=0, col=0)), (dict(own=1), 3, 3, dict(magic=0x12345677, col=3)),
             (dict(own=1), 4, 2, dict(col=4)), (dict(own=1), 4, 3, dict(col=3)), (dict(own=1), 0x11, 4, dict(col=4)),
             (dict(own=1), 0x2c, 4, dict(col=3)), (dict(own=1), 0x44, 4, dict(col=4))]
    grid += [(dict(own=1), p_, s_, dict(col=4)) for p_, s_ in ((0x45, 3), (0xff, 3), (2, 0), (2, 1), (2, 5), (2, 0xff))]
    for kw, p, s_, so in grid:
        for dev in (1, 3, 4):
            c = new(im, **kw)
            c.wb(DEVSET_COLOR, dev)
            if so is not None and p <= 0x44 and s_ in (2, 3, 4):
                src(c, p, s_, col=so.get('col', 3), magic=so.get('magic', MAGIC))
                setdev(c, p, s_, [1, 1, so.get('col', 3), 1])
            elif so is not None:
                src(c, 2, 3, col=4); setdev(c, 2, 3, [1, 1, 4, 1])
            got, ok = srccol_of(c, p, s_)
            latch(c, p, s_)
            want = deck_colour(c)
            check(got == want and ok, f"srccol player {p:#x} slot {s_} ({kw}, {so}, own byte {dev}) = {got} (the latch: {want}), "
                                      f"registers / memory kept {ok}")
    # the DISC exit (FUN_08d9b7b0 == 4) settles a retrigger of this descriptor (DREQ |= SETTLED); nothing else changes
    for state, dreq, want_or in ((4, (0x1234, 0x00010302, 4), LL.SETTLED), (0, (0x1234, 0x00010302, 4), 0),
                                 (4, (0x1235, 0x00010302, 4), 0), (4, (0x1234, 0x00010303, 4), 0),
                                 (4, (0x1234, 0x00010302, 3), LL.SETTLED), (2, (0x1234, 0x00010302, 3), 0)):
        c = new(im, own=1)
        src(c, 2, 3, col=4); setdev(c, 2, 3, [1, 1, 4, 1])
        c.poke32(STATE, state)
        c.poke32(LL.DREQ, dreq[0]); c.poke32(LL.DREQ + 4, dreq[1]); c.poke32(LL.DREQ + 8, dreq[2])
        stop = latch(c, 2, 3)
        regs_ok = all(c.r[i] == SENT[i] for i in (2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 14))
        got = c.peek32(LL.DREQ + 8)
        check(stop == LT_BACK and got == dreq[2] | want_or and c.peek32(LL.DREQ) == dreq[0] and
              c.peek32(LL.DREQ + 4) == dreq[1] and regs_ok and c.r[15] == SP and c.T == (state == 4),
              f"latch, state {state}, DREQ {[hex(v) for v in dreq]}: mode {got:#x} (want {dreq[2] | want_or:#x}), regs {regs_ok}")


# ------------------------------------------------------------------------------------------------ scenarios
def scenarios(im):
    global SY_LO, SY_HI, SEP, STK
    SEP = LL.image_sepmsg(im)
    STK = 56 + (15 + 5) * 4 if SEP else 64     # the sync's 14 words + the watcher's frame (wf_body 15, wr_post 5)
    SY_LO, SY_HI = u32(im, SY_HOOK + 8), 0x080fe900          # the sync + latch code (the latch's code follows the sync's)
    # ---- static: the hooks, the TRK block as built
    check(tramp(im, SY_HOOK) and tramp(im, LT_HOOK), "both trampolines in place (sync 0x08da1ce0, latch 0x08d8ed4a)")
    check(u16(im, 0x08cfa48c) == 0x2fc6 and u16(im, 0x08cfa494) == 0xd134, "FUN_08cfa48c stock again (the latch moved)")
    check(u32(im, TRKCOLP) == DEVSET_COLOR and im[TRKCOL - B] == 1 and im[TRKPHO - B:LCHG + 4 - B] == bytes(7),
          "TRK block as built: TRKCOLP -> DEVSET_COLOR, TRKCOL BLUE, the rest 0")

    # ================================================================ LATCH
    for own_mode in ('word', 'alt98', 'alt0'):
        c = new(im, own=2, own_mode=own_mode)
        c.wb(DEVSET_COLOR, 3)
        src(c, 2, 3, col=4, ph=2)           # a stale source with this player's number must not count
        # (first a LINK latch, so the own one has something to undo)
        latch(c, 3, 3)
        for p in (0, 2):
            stop = latch(c, p, 3)
            t = trk(c)
            check(stop == LT_BACK and t['colp'] == DEVSET_COLOR and t['ph'] == 0 and t['p'] == 0 and t['s'] == 0,
                  f"own media (player {p}, own 2 by the {own_mode} rule): TRKCOLP -> DEVSET_COLOR, TRKPHO 0, no source: {t}")
            check(deck_colour(c) == 3, f"own media: the renderers read DEVSET_COLOR ({deck_colour(c)})")
            c.wb(DEVSET_COLOR, 4)
            check(deck_colour(c) == 4, "own media: a pick (DEVSET_COLOR 3 -> 4) is live on the loaded track")
            c.wb(DEVSET_COLOR, 3)
    # a LINK track from player 2 USB: colour / playhead validation (an XDJ-1000MK2 source, block with magic)
    for col, want in ((3, 3), (4, 4), (1, 1), (0, 1), (2, 1), (7, 1), (0x83, 1)):
        c = new(im, own=1)
        src(c, 2, 3, col=col, ph=1)
        setdev(c, 2, 3, [1, 1, col, 1])     # the synced device entry (the latch reads it, as the MK2's getter)
        c.wb(DEVSET_COLOR, 3 if want != 3 else 1)
        latch(c, 2, 3)
        t = trk(c)
        check(t['col'] == want and t['colp'] == TRKCOL and deck_colour(c) == want and t['p'] == 2 and t['s'] == 3,
              f"MK2 source player 2 USB colour {col} -> {want}: {t}")
    for ph, want in ((1, 1), (2, 2), (0, 1), (9, 1), (0x82, 1)):
        c = new(im, own=1)
        src(c, 2, 3, col=3, ph=ph); setdev(c, 2, 3, [1, 1, 3, 1])
        latch(c, 2, 3)
        check(trk(c)['ph'] == want, f"MK2 source player 2 USB playhead {ph} -> {want}: {trk(c)['ph']}")
    # the colour comes from the device entry (synced), the playhead from the block: a block colour the sync has not copied
    # yet does not count (the MK2's getter reads the device table)
    c = new(im, own=1)
    src(c, 2, 3, col=4, ph=2); setdev(c, 2, 3, [1, 1, 3, 1])
    latch(c, 2, 3)
    check(trk(c)['col'] == 3 and trk(c)['ph'] == 2, f"latch: colour from the device entry (3), playhead from the block (2): {trk(c)}")
    # an XDJ-1000 MK1-like source: no settings block (zero) -> BLUE / CENTER, whatever the device entry holds
    c = new(im, own=1)
    src(c, 3, 3, magic=0, col=0, ph=0, b8=0, b9=0, b11=0); setdev(c, 3, 3, [1, 1, 3, 1])
    latch(c, 3, 3)
    check(trk(c)['col'] == 1 and trk(c)['ph'] == 1 and trk(c)['colp'] == TRKCOL, f"MK1-like source (no block): BLUE / CENTER {trk(c)}")
    c = new(im, own=1)
    src(c, 3, 3, magic=0x12345677, col=3, ph=2); setdev(c, 3, 3, [1, 1, 3, 1])
    latch(c, 3, 3)
    check(trk(c)['col'] == 1 and trk(c)['ph'] == 1, f"wrong magic: BLUE / CENTER {trk(c)}")
    # SD (slot 2): the 0xf0 block and the device entry of slot 2; USB values of the same player do not count
    c = new(im, own=1)
    src(c, 4, 2, col=4, ph=2); setdev(c, 4, 2, [1, 1, 4, 1])
    src(c, 4, 3, col=3, ph=1); setdev(c, 4, 3, [1, 1, 3, 1])
    latch(c, 4, 2)
    check(trk(c)['col'] == 4 and trk(c)['ph'] == 2 and trk(c)['s'] == 2, f"player 4 SD: the 0xf0 block / slot 2 entry {trk(c)}")
    # rekordbox (player 0x11, slot 4: the 0x47 reply's block at +0xd0)
    for p in (0x11, 0x2c, 0x44):              # (0x44: the device table's last player, the latch's bound)
        c = new(im, own=1)
        src(c, p, 4, col=4, ph=2); setdev(c, p, 4, [1, 1, 4, 1])
        latch(c, p, 4)
        check(trk(c)['col'] == 4 and trk(c)['ph'] == 2 and trk(c)['p'] == p, f"rekordbox {p:#x} slot 4: {trk(c)}")
    # no such player / slot -> BLUE / CENTER (still a LINK track: the own value must not show)
    for p, s in ((0x45, 3), (0xff, 3), (2, 0), (2, 1), (2, 5), (2, 0xff)):
        c = new(im, own=1)
        c.wb(DEVSET_COLOR, 3)
        latch(c, p, s)
        check(trk(c)['col'] == 1 and trk(c)['ph'] == 1 and trk(c)['colp'] == TRKCOL and deck_colour(c) == 1,
              f"player {p:#x} slot {s}: BLUE / CENTER {trk(c)}")
    # hand-back at 0x08d8ed54: the displaced call (r13 = FUN_08d9b7b0, r0 = its word), r1 = FPSCR, T = (r0 == 4), the
    # stack balanced, everything else as on entry; the TRK writes in order and under SR.IMASK 15, SR restored
    for state, T_want in ((0, 0), (4, 1)):
        c = new(im, own=1)
        src(c, 2, 3, col=4, ph=2); setdev(c, 2, 3, [1, 1, 4, 1])
        c.poke32(STATE, state)
        c.srx, c.imask, c.T = 0x40000030, 3, 1 - T_want        # entry SR: IMASK 3
        c.fpscr = 0x00080001
        c.writes.clear()
        stop = latch(c, 2, 3)
        regs_ok = all(c.r[i] == SENT[i] for i in (2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 14))
        check(stop == LT_BACK and regs_ok and c.r[6] == 0x0ba133e0 and c.r[13] == 0x08d9b7b0 and c.r[1] == 0x00080001 and c.T == T_want
              and c.r[15] == SP and c.srx == 0x40000030 and c.imask == 3,
              f"latch hand-back (state {state}, r6 as FUN_08d9b7b0 leaves it): r13 {c.r[13]:#x} r1 {c.r[1]:#x} T {c.T} sp {c.r[15]:#x} SR {c.srx:#x}, rest kept {regs_ok}")
        if state == 0:
            seq = [(a_ & 0x1fffffff) for a_, n_, v, im_ in c.trkw]
            check(all(im_ == 15 for a_, n_, v, im_ in c.trkw) and len(c.trkw) == 5, f"latch (LINK): 5 TRK writes, all under IMASK 15: {c.trkw}")
            want = [TRKCOL, TRKPHO, TRKS, TRKP, TRKCOLP]
            check(seq == [x & 0x1fffffff for x in want], f"latch (LINK) write order TRKCOL, TRKPHO, TRKS, TRKP, TRKCOLP: {[hex(x) for x in seq]}")
            wr = [(a_ & 0x1fffffff, n_) for a_, n_, v in c.writes]
            outside = [hex(a_) for a_, n_ in wr if not (TRKLO <= a_ < TRKHI) and not (SP - 64 <= a_ < SP)]
            check(not outside, f"latch writes nothing but the TRK block and its stack: {outside[:6]}")
    c = new(im, own=1)
    src(c, 2, 3, col=4, ph=2); setdev(c, 2, 3, [1, 1, 4, 1])
    latch(c, 2, 3)
    c.trkw = []
    latch(c, 0, 3)
    seq = [(a_ & 0x1fffffff) for a_, n_, v, im_ in c.trkw]
    check(seq == [x & 0x1fffffff for x in (TRKP, TRKS, TRKCOLP, TRKPHO)] and all(im_ == 15 for *_, im_ in c.trkw),
          f"latch (own) write order TRKP, TRKS, TRKCOLP, TRKPHO last, under IMASK 15: {[hex(x) for x in seq]}")

    if SEP:
        srccol_and_settle(im)

    # ================================================================ SYNC
    def base(own=1):
        return new(im, own=own)
    # the dispatch: target, r0, T, registers, stack
    for word, want in ((1, SY_T[1]), (2, SY_T[2]), (3, SY_T[3]), (4, SY_T[4]), (0, SY_DEF), (5, SY_DEF), (0xff, SY_DEF),
                       (0xffffffff, SY_DEF)):
        c = base()
        stop = sync(c, word)
        okr = all(c.r[i] == SENT[i] for i in range(1, 15))
        check(stop == want and c.r[0] == word and c.T == (1 if word in (1, 2, 3, 4) else 0) and okr and c.r[15] == SP,
              f"dispatch [sp+0x118] = {word:#x}: stop {stop:#x} (want {want:#x}), r0 {c.r[0]:#x}, T {c.T}, regs {okr}, sp {c.r[15]:#x}")
    # copy rules
    c = base(own=1)
    for p in (1, 2, 3, 4):
        src(c, p, 3, col=3 + (p & 1), b8=p, b9=0x10 + p, b11=0x20 + p)
        src(c, p, 2, col=4, b8=0x40 + p, b9=0x50 + p, b11=0x60 + p)
    for p in (5, 0x10, 0x13, 0x28, 0x2d):
        src(c, p, 3, col=3); src(c, p, 2, col=3); src(c, p, 4, col=3)
    for p in (0x11, 0x12, 0x29, 0x2c):
        src(c, p, 4, col=4, b8=p, b9=1, b11=2)
        c.poke32(entry(p, 3) + 8, 2); c.poke32(entry(p, 2) + 8, 2)   # (slots 3 / 2 ready too: still only slot 4 is asked)
    for p in range(0, 0x45):
        for s in range(6):
            c.wb(entry(p, s) + 0xa8, 0xee)          # the byte after the four must stay
    sync(c, 1)
    check(devbytes(c, 1, 3) == [0, 0, 0, 0] and devbytes(c, 1, 2) == [0, 0, 0, 0], "own player (1) not copied")
    for p in (2, 3, 4):
        check(devbytes(c, p, 3) == [p, 0x10 + p, 3 + (p & 1), 0x20 + p], f"player {p} USB: bytes 8..11 copied {devbytes(c, p, 3)}")
        check(devbytes(c, p, 2) == [0x40 + p, 0x50 + p, 4, 0x60 + p], f"player {p} SD: bytes 8..11 copied {devbytes(c, p, 2)}")
    for p in (5, 0x10, 0x13, 0x28, 0x2d):
        check(all(devbytes(c, p, s) == [0, 0, 0, 0] for s in (2, 3, 4)), f"player {p:#x} untouched")
    for p in (0x11, 0x12, 0x29, 0x2c):
        check(devbytes(c, p, 4) == [p, 1, 4, 2] and devbytes(c, p, 3) == [0, 0, 0, 0],
              f"rekordbox {p:#x}: slot 4 copied {devbytes(c, p, 4)}, slot 3 not {devbytes(c, p, 3)}")
    check(all(c.rb(entry(p, s) + 0xa8) == 0xee for p in range(0x45) for s in range(6)), "only bytes +0xa4..+0xa7 written")
    check(trk(c)['col'] == 1 and trk(c)['ph'] == 0 and trk(c)['chg'] == 0, "no LINK track loaded: TRK block untouched")
    # gates per slot
    for what, kw, s in (("absent", dict(present=0), 3), ("state 1", dict(state=1), 3), ("state 3", dict(state=3), 2),
                        ("pending write", dict(pending=1), 3), ("pending write SD", dict(pending=1), 2)):
        c = base(own=1)
        src(c, 2, s, col=4, **kw)
        other = 2 if s == 3 else 3
        if what != "absent":
            src(c, 2, other, col=3)
        sync(c, 1)
        check(devbytes(c, 2, s) == [0, 0, 0, 0], f"{what} (slot {s}): not copied {devbytes(c, 2, s)}")
        if what != "absent":
            check(devbytes(c, 2, other)[2] == 3, f"{what}: the other slot ({other}) still copied")
    # own number by the other two rules
    for own_mode in ('alt98', 'alt0'):
        c = new(im, own=3, own_mode=own_mode)
        src(c, 3, 3, col=4); src(c, 2, 3, col=4)
        sync(c, 3)
        check(devbytes(c, 3, 3)[2] == 0 and devbytes(c, 2, 3)[2] == 4, f"own player 3 by the {own_mode} rule skipped")
    # the loaded LINK track's source follows; another source does not
    c = base(own=1)
    src(c, 2, 3, col=3, ph=1); src(c, 3, 3, col=3, ph=1)
    sync(c, 1)
    latch(c, 2, 3)
    check(trk(c)['col'] == 3 and trk(c)['ph'] == 1 and trk(c)['chg'] == 0, f"MK2 source loaded: RGB / CENTER {trk(c)}")
    src(c, 3, 3, col=4, ph=2)
    sync(c, 1)
    check(trk(c)['col'] == 3 and trk(c)['ph'] == 1 and trk(c)['chg'] == 0, f"another source (3) changes: no effect {trk(c)}")
    src(c, 2, 2, col=4, ph=2)
    sync(c, 1)
    check(trk(c)['col'] == 3 and trk(c)['ph'] == 1, f"the same player's other slot (SD) changes: no effect {trk(c)}")
    src(c, 2, 3, col=3, ph=1, b8=7, b11=9)
    sync(c, 1)
    check(trk(c)['col'] == 3 and trk(c)['chg'] == 0, f"bytes 8 / 11 change: no colour change counted {trk(c)}")
    src(c, 2, 3, col=4, ph=1, b8=7, b11=9)
    sync(c, 1)
    check(trk(c)['col'] == 4 and trk(c)['chg'] == 1 and deck_colour(c) == 4, f"the source goes RGB -> 3Band: followed {trk(c)}")
    src(c, 2, 3, col=4, ph=2, b8=7, b11=9)
    sync(c, 1)
    check(trk(c)['ph'] == 2 and trk(c)['chg'] == 1, f"the source goes LEFT: followed, no colour change counted {trk(c)}")
    src(c, 2, 3, col=4, ph=2, b8=7, b9=2, b11=9)
    sync(c, 1)
    check(trk(c)['col'] == 4 and trk(c)['chg'] == 2, f"byte 9 changes: counted as the MK2 does (colour kept) {trk(c)}")
    src(c, 2, 3, col=9, ph=7, b8=7, b9=2, b11=9)
    sync(c, 1)
    check(trk(c)['col'] == 1 and trk(c)['ph'] == 1 and trk(c)['chg'] == 3, f"invalid values from the source: BLUE / CENTER {trk(c)}")
    src(c, 2, 3, col=3, ph=2, b8=7, b9=2, b11=9)
    sync(c, 1)
    src(c, 2, 3, magic=0, col=0, ph=0, b8=0, b9=0, b11=0)     # the source now sends no block (status subtype < 4)
    sync(c, 1)
    check(trk(c)['col'] == 1 and trk(c)['ph'] == 1, f"the source's block goes away: BLUE / CENTER {trk(c)}")
    # the source player leaves: kept (the MK2 keeps the loaded track's colour)
    c = base(own=1)
    src(c, 2, 3, col=4, ph=2)
    sync(c, 1); latch(c, 2, 3)
    c.poke32(DEV + 2 * 0x3fc, 0)                               # gone
    src_gone = block(2, 3)
    c.poke32(src_gone, 0); c.wb(src_gone + 10, 0); c.wb(src_gone + 13, 0)
    sync(c, 1); sync(c, 1)
    check(trk(c)['col'] == 4 and trk(c)['ph'] == 2 and deck_colour(c) == 4, f"the source player leaves: kept {trk(c)}")
    # pending write on the loaded source: nothing changes
    c = base(own=1)
    src(c, 2, 3, col=3, ph=1); sync(c, 1); latch(c, 2, 3)
    src(c, 2, 3, col=4, ph=2, pending=1)
    sync(c, 1)
    check(trk(c)['col'] == 3 and trk(c)['ph'] == 1, f"pending write on the loaded source: held {trk(c)}")
    # an own track is never touched by the sync (TRKP 0)
    c = base(own=1)
    src(c, 2, 3, col=3, ph=2); latch(c, 0, 3)
    c.wb(DEVSET_COLOR, 1)
    for p in (2, 3, 4):
        src(c, p, 3, col=4, ph=2)
    sync(c, 1)
    check(trk(c)['colp'] == DEVSET_COLOR and trk(c)['ph'] == 0 and deck_colour(c) == 1, f"own track: the sync leaves it {trk(c)}")
    # a rekordbox track follows its source
    c = base(own=1)
    src(c, 0x11, 4, col=3, ph=1); sync(c, 1); latch(c, 0x11, 4)
    src(c, 0x11, 4, col=4, ph=2); sync(c, 1)
    check(trk(c)['col'] == 4 and trk(c)['ph'] == 2, f"rekordbox track: follows its source {trk(c)}")
    # stray writes: the sync writes only device entries +0xa4..+0xa7, the TRK block and its own stack
    c = base(own=1)
    for p in (2, 3, 4):
        src(c, p, 3, col=4); src(c, p, 2, col=4)
    src(c, 0x11, 4, col=4)
    latch(c, 2, 3)
    c.writes.clear()
    sync(c, 1)
    bad = []
    dev_ok = {s_ * 0xa4 + 0xa4 + i for s_ in range(6) for i in range(4)}
    for a, n_, v in c.writes:
        a &= 0x1fffffff
        off = a - (DEV & 0x1fffffff)
        ok = (TRKCOLP & 0x1fffffff) <= a < ((LCHG + 4) & 0x1fffffff) or (SP - STK) <= a < SP \
            or (n_ == 1 and 0 <= off < 0x45 * 0x3fc and off % 0x3fc in dev_ok)
        if not ok:
            bad.append((hex(a), n_))
    check(not bad, f"sync writes only device bytes +0xa4..+0xa7, the TRK block and its stack: {bad[:6]}")
    if SEP:
        # the sync calls the colour-change watcher once per pass (it found no request here: WF_REQ id 0): its frame
        # is below the sync's 14 words, nothing else written
        frame = [a & 0x1fffffff for a, n_, v in c.writes if SP - 56 - 60 <= (a & 0x1fffffff) < SP - 56]
        deeper = [a & 0x1fffffff for a, n_, v in c.writes if (a & 0x1fffffff) < SP - 56 - 60 and SP - 0x1000 < (a & 0x1fffffff)]
        check(len(frame) == 15 and len(set(frame)) == 15 and not deeper,
              f"sync: the watcher's frame (PR, r1..r13, FPSCR: 15 words below the sync's 14) and nothing deeper: "
              f"{len(frame)} / {len(deeper)}")


    # ---- the device entry only from a settings block: byte 8 (+0xa4, the media's key notation for
    # the stock getter FUN_08cfa8f0) = 2 with the magic is the MK2's copy; without the magic nothing is written
    c = base(own=1)
    src(c, 2, 3, col=3, b8=2)
    setdev(c, 2, 3, [1, 1, 1, 1])
    sync(c, 1)
    check(devbytes(c, 2, 3) == [2, 1, 3, 1], f"byte 8 = 2 with the magic: copied (+0xa4 = 2) {devbytes(c, 2, 3)}")
    c = base(own=1)
    src(c, 2, 2, magic=0, col=1, b8=2, b9=1, b11=0)            # e.g. a CDJ-3000's second region: 01 01 01 00 ..., no magic
    src(c, 2, 3, magic=0x00000000, col=4, b8=2)
    setdev(c, 2, 2, [1, 7, 7, 7]); setdev(c, 2, 3, [1, 7, 7, 7])
    sync(c, 1)
    check(devbytes(c, 2, 2) == [1, 7, 7, 7] and devbytes(c, 2, 3) == [1, 7, 7, 7],
          f"no magic (USB and SD): the device entries untouched {devbytes(c, 2, 3)} {devbytes(c, 2, 2)}")

    # ---- the race: the sync's source check and its TRK stores, and every latch write, under IMASK 15
    c = base(own=1)
    src(c, 2, 3, col=3, ph=1); sync(c, 1); latch(c, 2, 3)
    src(c, 2, 3, col=4, ph=2)
    c.trkw, c.ptrace = [], []
    c.srx, c.imask = 0x40000000, 0
    sync(c, 1)
    trk_reads = [im_ for pc_, im_ in c.ptrace if SY_LO <= pc_ < SY_HI and u16(im, pc_) in (0x8466, 0x8467)]
    check(trk_reads and all(im_ == 15 for im_ in trk_reads), f"sync: every TRKP / TRKS read under IMASK 15 {trk_reads[:8]}")
    check(c.trkw and all(im_ == 15 for *_, im_ in c.trkw), f"sync: every TRK store under IMASK 15 {c.trkw}")
    check(c.imask == 0 and c.srx == 0x40000000, f"sync: SR restored (IMASK {c.imask}, SR {c.srx:#x})")
    unmasked = [hex(pc_) for pc_, im_ in c.ptrace if SY_LO <= pc_ < SY_HI and im_ == 15 and u16(im, pc_) in (0x000b, 0x402b)]
    check(not unmasked, f"sync: no return / jump while masked {unmasked[:4]}")

    def eff_playhead(c, ws):
        """what the Tweaks rasterizers draw: qw_off from the image (column offset of the playhead line), when built in"""
        if not WCP:
            return None
        c.wb(WCP['WS'], ws)
        k = regs(c)
        c.r[15] = SP2 - 0x100
        run_to(c, WCP['labels']['qw_off'], {0x0ffffff0}, max_steps=200) if False else None
        c.pc, c.pr = WCP['labels']['qw_off'], 0x0ffffff0
        n = 0
        while c.pc != 0x0ffffff0:
            c.step(); n += 1
            assert n < 200
        off = c.r[1]
        setregs(c, k)
        # the half window from the image: 250 stock, 267 after the wide detail stage wd19 (canvas
        # row 0x430; the main canvas' memset size = 143 rows)
        half = {143 * 0x3f0: 250, 143 * 0x430: 267}[struct.unpack_from('<I', im, 0x08dc3b4c - B)[0]]
        return {2 * (half - 1): 'CENTER', 2 * (half // 2 - 1): 'LEFT'}.get(off, hex(off))

    # (i) the sync paused between its source check and its stores, an own-track latch run in between (impossible on the
    # player with the mask; here forced): the stale TRKPHO lands, but TRKP is 0, so the own track draws with WS
    c = base(own=1)
    src(c, 2, 3, col=3, ph=1); sync(c, 1); latch(c, 2, 3)
    src(c, 2, 3, col=4, ph=2)
    c.r[15] = SP; c.poke32(SP + 0x118, 1)
    first_store = lambda c: SY_LO <= c.pc < SY_HI and u16(im, c.pc) == 0x8064     # mov.b r0,@(4,r6): TRKCOL
    stop = run_to(c, SY_HOOK, set(SY_T.values()) | {SY_DEF}, pause=first_store)
    check(stop is None, "interleave (i): the sync paused at its first TRK store")
    k = regs(c)
    latch(c, 0, 3, sp=SP2)
    setregs(c, k)
    run_to(c, None, set(SY_T.values()) | {SY_DEF})
    t = trk(c)
    check(t['p'] == 0 and t['colp'] == DEVSET_COLOR, f"interleave (i): the own track stays own (TRKP 0, TRKCOLP own) {t}")
    for ws, want in ((1, 'CENTER'), (2, 'LEFT')):
        e = eff_playhead(c, ws)
        check(e in (None, want), f"interleave (i): the own track's playhead = WS ({want}), whatever TRKPHO ({t['ph']}): {e}")
    # (ii) an own-track latch paused mid-way (TRKP / TRKS cleared, TRKPHO not yet), a full sync pass in between
    c = base(own=1)
    src(c, 2, 3, col=3, ph=2); sync(c, 1); latch(c, 2, 3)
    c.trkw = []
    stop = latch(c, 0, 3, sp=SP2, pause=lambda c: any((a_ & 0x1fffffff) == (TRKS & 0x1fffffff) for a_, *_ in c.trkw))
    check(stop is None and c.rb(TRKP) == 0 and c.rb(TRKPHO) == 2, f"interleave (ii): the latch paused after clearing the source {trk(c)}")
    k = regs(c)
    src(c, 2, 3, col=4, ph=2)
    sync(c, 1)
    setregs(c, k)
    run_to(c, None, {LT_BACK})
    t = trk(c)
    check(t['p'] == 0 and t['ph'] == 0 and t['colp'] == DEVSET_COLOR, f"interleave (ii): own track, TRKPHO 0 at the end {t}")
    for ws, want in ((1, 'CENTER'), (2, 'LEFT')):
        e = eff_playhead(c, ws)
        check(e in (None, want), f"interleave (ii): the own track's playhead = WS ({want}): {e}")
    # (iii) a LINK latch (player 3) paused after TRKPHO, before its source is written; a sync pass for the old source
    # (player 2) in between writes player 2's values; the next pass heals them to player 3's
    c = base(own=1)
    src(c, 2, 3, col=3, ph=1); src(c, 3, 3, col=4, ph=2); sync(c, 1); latch(c, 2, 3)
    c.trkw = []
    stop = latch(c, 3, 3, sp=SP2, pause=lambda c: any((a_ & 0x1fffffff) == (TRKPHO & 0x1fffffff) for a_, *_ in c.trkw))
    k = regs(c)
    sync(c, 1)
    setregs(c, k)
    run_to(c, None, {LT_BACK})
    t1 = trk(c)
    sync(c, 1)
    t2 = trk(c)
    check(stop is None and t1['p'] == 3 and t2['col'] == 4 and t2['ph'] == 2 and deck_colour(c) == 4,
          f"interleave (iii): source 3 from the latch, its values from the next sync pass: {t1} -> {t2}")

    # ---- the latch sits before every exit of the waveform task's load path: run the stock task from
    # 0x08d8ed4a to its end (0x08d8ef64) or to FUN_08cfa48c's call (0x08d8ee82), the firmware calls stubbed
    def task(p, s, typ, dur):
        c = base(own=1)
        src(c, 2, 3, col=4, ph=2); setdev(c, 2, 3, [1, 1, 4, 1])
        latch(c, 2, 3)                                         # the previous track: LINK, 3Band / LEFT
        c.r[15] = SP
        c.wb(SP, p); c.wb(SP + 1, s); c.wb(SP + 2, typ); c.wb(SP + 3, 0); c.poke32(SP + 4, 0x1234)
        c.r[11], c.r[14] = 0x08d860bc, 0xffe7ffff              # the task's log routine / FPSCR mask registers
        seen = []
        c.stubs[0x08d860bc] = lambda c: seen.append('log')
        c.stubs[0x08d9b588 & 0x1fffffff] = lambda c: c.r.__setitem__(0, dur & 0xffffffff)
        c.stubs[0x08e009ac & 0x1fffffff] = lambda c: c.r.__setitem__(0, 0)
        c.stubs[0x08cfc7cc & 0x1fffffff] = lambda c: c.r.__setitem__(0, 0)
        stop = run_to(c, LT_HOOK, {0x08d8ef64, 0x08d8ee82}, max_steps=5000)
        return c, stop
    for name, typ, dur, want_stop in (("over 60 minutes", 1, 150 * 60 * 61, 0x08d8ef64),
                                      ("total time unknown (the request delayed)", 1, -1, 0x08d8ef64),
                                      ("not a rekordbox track", 2, 150 * 60 * 5, 0x08d8ef64),
                                      ("a 5-minute track (reaches FUN_08cfa48c)", 1, 150 * 60 * 5, 0x08d8ee82)):
        c, stop = task(0, 3, typ, dur)
        t = trk(c)
        check(stop == want_stop and t['p'] == 0 and t['ph'] == 0 and t['colp'] == DEVSET_COLOR,
              f"own track after a LINK one, {name}: stop {stop:#x}, latched own {t}")
        c, stop = task(3, 3, typ, dur)
        check(stop == want_stop and trk(c)['p'] == 3, f"LINK track (player 3), {name}: latched {trk(c)}")

# ------------------------------------------------------------------------------------------------ readers (static)
def dbcli_head(im):
    """the DbCli dispatcher word 0x08b7ab58's LINK-stage target: Combined stage 26 (PHASE METER
    STACKED) puts its st_disp in front - then the word st_disp passes on to (its _prev word, checked = the value the
    stage recorded), from the app's syms"""
    w = u32(im, 0x08b7ab58)
    sp = APP + '.syms.json'
    st = json.load(open(sp)).get('stacked') if os.path.exists(sp) else None
    if st and w == st['labels']['st_disp']:
        prev = [h[1] for h in st['HOOKS'] if h[0] == 0x08b7ab58]
        check(len(prev) == 1 and u32(im, st['labels']['st_disp_prev']) == prev[0],
              'T6-12: the DbCli word -> st_disp, which passes on to %s' % [hex(x) for x in prev])
        return prev[0] if prev else w
    return w


def readers(im):
    print("readers")
    lits = {}
    for o in range(0, len(im) - 3, 4):
        lits.setdefault(struct.unpack_from('<I', im, o)[0], []).append(B + o)
    t = lits.get(TRKCOLP, [])
    # every literal to TRKCOLP: the latch's Y_trk (link cave) or a renderer that dereferences it (mov.l L,r0; mov.l @r0,r0;
    # mov.b @r0,r0)
    sites = []
    for pc in range(0x080f0000, 0x08100000, 2):
        w = u16(im, pc)
        if (w & 0xf000) == 0xd000:
            la = ((pc + 4) & ~3) + (w & 0xff) * 4
            if u32(im, la) == TRKCOLP:
                sites.append((pc, la, u16(im, pc + 2), u16(im, pc + 4)))
    # the far page (RGB_BAND3, found by findtag's marker) holds the ONE RGB renderer body (+0x1800)
    # for the detail and the PERFORM screen: their low caves keep only entry / finish / config and read no TRKCOLP
    far = next((a for a in range(0x080f8000, 0x0a000000, 0x1000) if a - B + 0x1f10 <= len(im) and u16(im, a + 0x1f00) == 0xe2ff), None)
    body = far + 0x1800 if far else None
    seen = {s[0] for s in sites}
    for lo, hi in ((0x091e0000, 0x091e4000), (far or 0, (far or 0) + 0x2000)):   # the Combined far caves; the far page
        for pc in range(max(lo, 0x08100000), min(hi, B + len(im) - 6), 2):
            w = u16(im, pc)
            if pc not in seen and (w & 0xf000) == 0xd000 and u32(im, ((pc + 4) & ~3) + (w & 0xff) * 4) == TRKCOLP:
                sites.append((pc, ((pc + 4) & ~3) + (w & 0xff) * 4, u16(im, pc + 2), u16(im, pc + 4))); seen.add(pc)
    deref = [s for s in sites if (u16(im, s[0]) & 0x0f00) == 0 and s[2] == 0x6002 and s[3] == 0x6000]   # r0: mov.l @r0,r0; mov.b @r0,r0
    in_cave = lambda a, lo, hi: lo <= a < hi
    det = [s for s in deref if in_cave(s[0], 0x080fc020, 0x080fc300)]
    ovw = [s for s in deref if in_cave(s[0], 0x080fd002, 0x080fe000)]
    prf = [s for s in deref if in_cave(s[0], 0x080fe020, 0x080fe200)]
    bdy = [s for s in deref if body and in_cave(s[0], body, body + 0x400)]
    lnk = [s for s in sites if in_cave(s[0], 0x080fe200, 0x080fe900)]
    sep = LL.image_sepmsg(im)
    if sep:
        # the colour-change watcher (wf_body, at the low cave header's +8, before the sync) reads TRKCOLP; the far
        # cave's cc_wrap reads it too (the page the DbCli hook 0x08b7ab58 points into; scanned here for every build)
        wf0, sy0 = u32(im, LL.WF_PTR), u32(im, SY_HOOK + 8)
        wat = [s for s in lnk if wf0 <= s[0] < sy0]
        lnk = [s for s in lnk if s not in wat]
        fpg = dbcli_head(im) & ~0xfff
        far_l = [pc for pc in range(fpg, fpg + 0x1000, 2) if (u16(im, pc) & 0xf000) == 0xd000
                 and u32(im, ((pc + 4) & ~3) + (u16(im, pc) & 0xff) * 4) == TRKCOLP]
        far_extra = [pc for pc in far_l if pc not in seen]
        print(f"  T4-9b: the watcher {[hex(s[0]) for s in wat]}, the far cave (cc_wrap) {[hex(x) for x in far_l]}")
        check(len(wat) == 1 and len(far_l) == 1 and (u16(im, wat[0][0]) & 0x0f00) == 0 and wat[0][2] == 0x6002
              and wat[0][3] == 0x6000, "T4-9b: one TRKCOLP reader in the watcher (deref) and one in the far cave (cc_wrap)")
        sites = sites + [(pc,) for pc in far_extra]
    print(f"  TRKCOLP readers: shared RGB body (detail + PERFORM) {[hex(s[0]) for s in bdy]}, detail cave {[hex(s[0]) for s in det]}, "
          f"overview {[hex(s[0]) for s in ovw]}, PERFORM cave {[hex(s[0]) for s in prf]}, LINK stage (writer) {[hex(s[0]) for s in lnk]}")
    check(len(bdy) == 1 and len(det) == 0 and len(prf) == 0 and len(ovw) == 2 and len(lnk) == 2 and
          len(sites) == (7 if sep else 5),
          f"TRKCOLP: 1 reader in the shared RGB body (deref) + 2 overview, none in the detail / PERFORM low caves, the sync + "
          f"latch's literal ({len(sites)} loads)")
    # DEVSET_COLOR: who still points at the own byte (the pick side + the TRKCOLP initial value + the latch's own case)
    dv = lits.get(DEVSET_COLOR, [])
    allowed = {
        0x080fc008: 'TRKCOLP initial value (own media)',
    }
    tog = [a for a in dv if 0x080fc300 <= a < 0x080fc470]
    lnk_dv = [a for a in dv if 0x080fe200 <= a < 0x080fe900]
    # build_2ex.py's dead page (its fopen hook is not installed): a page whose pool holds its RESUME
    # 0x08c544b0 while the stock fopen helper 0x08c544a4 is unhooked
    stock_fopen = u16(im, 0x08c544a4) == 0x2fd6
    dead2ex = [a for a in dv if stock_fopen and 0x08c544b0 in
               [u32(im, x) for x in range(a & ~0xfff, min((a & ~0xfff) + 0x1000, B + len(im) - 3), 4)]]
    rest = [a for a in dv if a not in allowed and a not in tog and a not in lnk_dv and a not in dead2ex]
    print(f"  DEVSET_COLOR literals: TRKCOLP init {[hex(a) for a in dv if a in allowed]}, toggle pick side (wc_get/wc_set, "
          f"record pack/unpack) {[hex(a) for a in tog]}, LINK latch (own case) {[hex(a) for a in lnk_dv]}, "
          f".2EX dead page {[hex(a) for a in dead2ex]}, other {[hex(a) for a in rest]}")
    check(0x080fc008 in dv and len(tog) == 3 and len(lnk_dv) == 1, "DEVSET_COLOR: TRKCOLP init, 3 toggle (pick side), 1 latch")
    # the renderers' caves hold no direct DEVSET_COLOR literal any more
    check(not [a for a in dv if 0x080fc020 <= a < 0x080fc300 or 0x080fd002 <= a < 0x080fe200 or (body and body <= a < body + 0x400)],
          "no renderer reads DEVSET_COLOR directly (the low caves, the overview, the shared RGB body)")
    # every other literal (outside the RGB caves) must be a pick-side reader: Shortcut tile (0x0921xxxx), MY SETTINGS
    for a in rest:
        check(0x09200000 <= a < 0x09300000, f"DEVSET_COLOR literal {a:#x}: a pick-side page (Shortcut Screen / MY SETTINGS)")
    if WCP:
        ws = WCP['WS']
        L = WCP['labels']
        wsl = lits.get(ws, [])
        rast = [a for a in wsl if L['qw_win'] <= a < L['wp_pack']]
        print(f"  WS {ws:#x} literals: rasterizer pool {[hex(a) for a in rast]}, others (pick side: record, wp_set, MY SETTINGS, "
              f"Shortcut tile) {[hex(a) for a in wsl if a not in rast]}")
        ph = lits.get(TRKPHO, [])
        check(WCP.get('TRKPHO') == TRKPHO and len(ph) == 1 and L['qw_win'] <= ph[0] < L['wp_pack'],
              f"TRKPHO: one literal, in the rasterizer routines' pool {[hex(a) for a in ph]}")
        # both rasterizer routines read TRKPHO: the W_trk load sits in qw_win and in qw_off
        lo = [pc for pc in range(L['qw_win'], L['qw_dline'], 2) if (u16(im, pc) & 0xf000) == 0xd000
              and u32(im, ((pc + 4) & ~3) + (u16(im, pc) & 0xff) * 4) == TRKPHO]
        check(len(lo) == 3 and lo[0] < L['qw_l'] and all(L['qw_off'] <= x < L['qw_dline'] for x in lo[1:]),
              f"TRKPHO / TRKP loaded in qw_win (once) and in qw_off (TRKP, then TRKPHO) ({[hex(x) for x in lo]})")


# ------------------------------------------------------------------------------------------------ main
print("LINK track settings: latch / sync")
scenarios(IMG0)
readers(IMG0)
print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
ok = fails == 0

if MUTATE:
    # flip conditions in the cave (the instruction words found by pattern inside sy_hook..end) and require a failure
    import re
    cave = u32(IMG0, SY_HOOK + 8), u32(IMG0, LT_HOOK + 8)
    lo, hi = cave[0], 0x080fe900
    muts = []
    for pc in range(lo, hi, 2):
        w = u16(IMG0, pc)
        if (w & 0xff00) in (0x8900, 0x8b00):                       # bt <-> bf
            muts.append((pc, w ^ 0x0200, f"bt/bf flipped at {pc:#x}"))
        elif w & 0xff00 == 0x8800 and (w & 0xff) in (2, 3, 4, 1):     # cmp/eq #imm -> another imm
            muts.append((pc, (w & 0xff00) | ((w & 0xff) ^ 0x08), f"cmp/eq #{w & 0xff} -> #{(w & 0xff) ^ 8} at {pc:#x}"))
        elif w & 0xff00 == 0xc800:                                    # tst #imm
            muts.append((pc, 0xc810, f"tst #8 -> #16 at {pc:#x}"))
        elif (w & 0xf00f) == 0x3006:                                  # cmp/hi -> cmp/hs
            muts.append((pc, (w & 0xfff0) | 0x2, f"cmp/hi -> cmp/hs at {pc:#x}"))
    caught = 0
    missed = []
    for pc, nw, why in muts:
        im = bytearray(IMG0)
        struct.pack_into('<H', im, pc - B, nw)
        total = fails = 0
        QUIET = True
        try:
            scenarios(bytes(im))
            hit = fails > 0
        except Exception:
            hit = True
        caught += hit
        if not hit:
            missed.append(why)
    print(f"mutations: {caught}/{len(muts)} caught" + (f"; missed: {missed}" if missed else ""))
    ok = ok and not missed
sys.exit(0 if ok else 1)
