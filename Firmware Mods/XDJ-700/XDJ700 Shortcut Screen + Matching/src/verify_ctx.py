#!/usr/bin/env python3
"""verify_ctx.py <stage 17 app> <xdj1000mk2 app>   (reads <app>.syms.json)

The SHORTCUT page context picked as the XDJ-1000MK2 picks it (build_shortcut.py CTX_PICK, docs/findings.md section 14),
on the SH-4 interpreter. The 700 side runs this stage's own code AND the stock getters it calls, unstubbed (FUN_08cf9660
with its lock FUN_08cfc160 / FUN_08cfc186 - only the RTOS calls under them stubbed -, FUN_08cf9d58, q_player); the MK2
side runs the MK2's OWN code from its image (FUN_09517e80, FUN_092ba8c4) with only its leaf calls stubbed, on the same
inputs, and its reply's first row's descriptor (what FUN_0954cab0 case 0x1f puts in record 0 and FUN_09515fc8 reads) is
the expected CTXV +2 / +3:
  C1  the page -> rule map: for every UI mode 0..13 the rule ctx_mode picks at an entry to mode 10 = the class the MK2's
      FUN_09517e80 sends for that page (1 / 4 / 5 / 7 -> MODE 0, 3 -> 1, else 2)
  C2  MODE 0, the loaded track: FUN_08cf9660's real paths (DECK_KEY loaded / the request with its id zeroed while a load
      runs (state 18, 0x0a8bcdfc+0x1844 14, request word 0 = 1) / the whole request (state 7, 0x0ba2c2bc+4 2) /
      0x0ba15474 (0x0ba15464 1)) x descriptors (no track, own USB as 0 or as this player's number, own SD, LINK players'
      USB / SD, rekordbox 0x11 slot 4, the DJM 0x21, slot 0 / 5 / 6 / 0x83) x FUN_08cf9d58(0) 0 / 1 ("NO DEVICE"), each
      for the origins 1 / 4 / 5 / 7: = the MK2's FUN_092ba8c4 MODE 0 on the descriptor the 700's getter returned
  C3  MODE 1 / 2, the browse source = the engine only: the DB server's context (*0x09815c08) and the MK2 engine's built
      from one scenario (sides 1 / 2 / 3 with the medium present, side 0 / 4 rows at top + cursor, a 'V' root list, the
      DJM row, slot 0, an empty list, past the rows, side 5): = the MK2's FUN_092ba8c4 MODE 1 and MODE 2; the one
      deliberate difference (the MK2's media-present byte, not ported): a side 1..3 medium that is absent gives this
      player's slot here, (0, 0) on the MK2 - and q_ctx then finds no context either (flag 0, valid 0), as the MK2's
      FUN_09515fc8 on (0, 0); no / misaligned context, more than 32 rows: none
  C4  record 0 is never read for the context (the MK2's rule: no record-0 /
      SNAP precedence): a non-zero record 0 (and non-zero CTXV +6 / +7) with the engine pointing elsewhere gives the
      engine's answer at every entry and at UPDATE_LIST, no context with no engine; no read of record 0 or CTXV +6 / +7,
      no write to CTXV +6 / +7
  C5  ctx_mode / sc_norm: only the FIRST check of a MODE_CHANGE (its return 0x08dcd75e) picks; the second (0x08dcd778)
      and any other caller only check (the result = the stock FUN_08db85d8's, 10 kept); no pick when mode 10 is open
      already; BASE = the mode left, UTILITY's return mode (0x0ba397f4) for UTILITY; the re-entry after PERFORM (7) /
      UTILITY (6) / the Filter (11) picks again (R3)
  C6  sc_upd (M1, UPDATE_LIST 0x1008 in mode 10): ctx_pick(BASE) then FUN_08daec64 with r4 as it came; other modes:
      FUN_08daec64 only, nothing picked; a source that appears while the screen is open is taken up
  C7  the hooks in the image (sc_norm on 0x08dcd978, sc_upd on 0x08dce5bc), r8..r14 / the stack kept by sc_norm /
      sc_upd, the lock balanced, CTXV +2 / +3 written as one halfword, q_ctx not writing them"""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
fails = 0


def check(cnd, m):
    global fails
    print(('  ok   ' if cnd else '  FAIL ') + m); fails += 0 if cnd else 1


app, mk2p = sys.argv[1:3]
syms = json.load(open(app + '.syms.json'))
if not syms.get('CTX_PICK'):
    print("RESULT: CTX OK (GREY_MK2=0: no context pick in this stage)")
    sys.exit(0)
img = bytearray(open(app, 'rb').read())
mk2 = bytearray(open(mk2p, 'rb').read())
CTXV, UISTATE, NORM1 = syms['CTXV'], syms['UISTATE'], syms['NORM1_RET']
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
OWN = 2                                            # this player's number in every case
PT = 0x0a8be54c                                    # the player table q_player / FUN_08cf9d58 read
LOCK_SNS, LOCK_DIS, LOCK_ENA = 0x08e023f0, 0x08dff1d0, 0x08dff264
STATE, X2, L1, E14, REQ, DECK, ALT = 0x0ba14a10, 0x0ba2c2bc + 4, 0x0ba15464, 0x0a8bcdfc + 0x1844, 0x0ba14a24, \
    0x0a8be60c, 0x0ba15474
NODEVW = PT + 0x108
CTX7, CTXM = 0x0c400000, 0x0c500000                # the DB server contexts (700 / MK2) built by the tests
MPRES = 0x0c700000                                 # the MK2 engine's media-present table base ([0x30])
SP = 0x0fff0000
lock = [0, 0]


def fresh():
    c = CPU(bytearray(img))
    c.stubs[LOCK_SNS] = lambda cc: cc.r.__setitem__(0, 0)          # a task context
    c.stubs[LOCK_DIS] = lambda cc: lock.__setitem__(0, lock[0] + 1)
    c.stubs[LOCK_ENA] = lambda cc: lock.__setitem__(1, lock[1] + 1)
    c.poke32(PT, OWN); c.poke32(PT + 0x98, 0); c.poke32(PT + 0x9c, OWN)
    return c


def call(c, fn, args=(), pr=None):
    c.r[15] = SP; c.steps = 0
    return c.call(fn, list(args), max_steps=200_000, pr=pr)


def ctxv(c):
    return [c.rb(CTXV + k) for k in range(8)]


def put_desc(c, a, d):                              # an 8-byte descriptor {player, slot, type, 0, id}
    for k in range(8):
        c.wb(a + k, d[k])


def desc(p, s, tid=0x1234, typ=1):
    return bytes([p & 0xff, s & 0xff, typ, 0]) + struct.pack('<I', tid)


def loaded(c, path, d, nodev=0):
    """the 700 getter's memory for one of its paths, the descriptor d where that path takes it"""
    for a in (STATE + 12, X2, L1, E14, STATE):
        c.poke32(a, 0)
    put_desc(c, DECK, bytes(8)); put_desc(c, REQ, bytes(8)); put_desc(c, ALT, bytes(8))
    if path == 'deck':
        put_desc(c, DECK, d)
    elif path == 'load18':
        c.poke32(STATE + 12, 18); put_desc(c, REQ, d)
    elif path == 'load14':
        c.poke32(E14, 14); put_desc(c, REQ, d)
    elif path == 'req1':
        c.poke32(STATE, 1); put_desc(c, REQ, d)
    elif path == 'st7':
        c.poke32(STATE + 12, 7); put_desc(c, REQ, d)
    elif path == 'x2':
        c.poke32(X2, 2); put_desc(c, REQ, d)
    elif path == 'alt':
        c.poke32(L1, 1); put_desc(c, ALT, d[:8])
    c.poke32(NODEVW, nodev)


def getter(c):                                      # the 700's own FUN_08cf9660 / FUN_08cf9d58(0), run
    c.r[15] = SP
    call(c, syms['LDESC'], [0x0c800000])
    d = bytes(c.rb(0x0c800000 + k) for k in range(8))
    return d, call(c, syms['NODEV'], [0])


# ------------------------------------------------------------------ the MK2's own code
MK2_OWN, MK2_DESC, MK2_INFO, MK2_NODEV = 0x09443bb4, 0x09443d56, 0x09441c52, 0x09444414
MK2_LABEL, MK2_NAME, MK2_RINIT, MK2_ROW, MK2_SEND = 0x092baec6, 0x092baf5a, 0x092bd936, 0x092bd968, 0x092bdf94
MK2_TGT, MK2_CLS, MK2_REQ = 0x092ba8c4, 0x09517e80, 0x0951899a


def mk2_cpu():
    m = CPU(bytearray(mk2))
    m.stubs[MK2_OWN] = lambda cc: cc.r.__setitem__(0, OWN)
    m.stubs[MK2_LABEL] = lambda cc: cc.r.__setitem__(0, 0x0c900000)
    m.stubs[MK2_NAME] = lambda cc: cc.r.__setitem__(0, 0x0c900100)
    m.stubs[MK2_RINIT] = lambda cc: cc.r.__setitem__(0, 0)
    m.stubs[MK2_SEND] = lambda cc: cc.r.__setitem__(0, 0)
    return m


def mk2_target(mode, d=None, nodev=0, eng=None):
    """the MK2's FUN_092ba8c4(engine, reply, request +0x76 = mode): its first reply row's descriptor bytes 0 / 1
    (= record 0's +4 / +5 after FUN_0954cab0 case 0x1f)"""
    m = mk2_cpu()
    rows = []
    m.stubs[MK2_ROW] = lambda cc: (rows.append(bytes(cc.rb(cc.r[7] + k) for k in range(4))), cc.r.__setitem__(0, 0))
    m.stubs[MK2_DESC] = lambda cc: [cc.wb(cc.r[4] + k, (d or bytes(8))[k]) for k in range(8)]
    m.stubs[MK2_INFO] = lambda cc: (_ for _ in ()).throw(AssertionError('FUN_09441c52 (INFO player) called'))
    m.stubs[MK2_NODEV] = lambda cc: cc.r.__setitem__(0, nodev)
    m.poke32(CTXM + 0x6630, 0); m.poke32(CTXM + 0x6634, 0)        # [0x198c] MIDI CONTROL, [0x198d] INFO player: off
    if eng:
        eng(m)
    m.wb(0x0c600076, mode); m.wb(0x0c600077, 0)
    m.r[15] = SP
    m.call(MK2_TGT, [CTXM, 0x0c610000, 0x0c600000], max_steps=300_000)
    assert rows, 'no reply row'
    return (rows[0][0], rows[0][1])


def mk2_class(page):                                # the MK2's FUN_09517e80(ctx, page): the MODE it requests
    m = mk2_cpu()
    got = []
    m.stubs[MK2_REQ] = lambda cc: (got.append(cc.r[7]), cc.r.__setitem__(0, 1))
    m.r[15] = SP
    try:
        m.call(MK2_CLS, [0x0c620000, page], max_steps=5000)
    except Exception:
        pass
    return got[0] if got else None


def entry(c, origin):
    """the MODE_CHANGE to 10 from `origin`: sc_norm's first check"""
    c.wb(CTXV + 2, 0xee); c.wb(CTXV + 3, 0xee)
    c.poke32(UISTATE, origin)
    r0 = call(c, syms['sc_norm'], [10], pr=NORM1)
    return r0, (c.rb(CTXV + 2), c.rb(CTXV + 3))


# ------------------------------------------------------------------ C7 the hooks
check(u32(img, 0x08dcd978) == syms['sc_norm'] and u32(img, syms['UPD_LIT']) == syms['sc_upd'] and
      syms['UPD_LIT'] == 0x08dce5bc and NORM1 == 0x08dcd75e and syms['UPD_FN'] == 0x08daec64,
      f"C7 the hooks: 0x08dcd978 -> sc_norm {syms['sc_norm']:#x}, 0x08dce5bc -> sc_upd {syms['sc_upd']:#x} (was FUN_08daec64)")
check(syms['CTXBLK'] <= syms['ctx_mode'] < syms['ctx_pick'] < syms['CTXEND'] <= B + len(img) and
      syms['CTXEND'] == B + len(img) and u16(img, syms['sc_norm']) == 0x002a,
      f"C7 the context block {syms['CTXBLK']:#x}..{syms['CTXEND']:#x} at the image end; sc_norm starts `sts pr,r0`")

# ------------------------------------------------------------------ C1 the page -> rule map
c = fresh()
loaded(c, 'deck', desc(0, 3))                      # MODE 0 here: (own, USB)
c.poke32(0x09815c08, CTX7); c.poke32(CTX7 + 4, 0)  # MODE 1 / 2 here: LINK row 0 = player 3's USB
c.poke32(CTX7 + 0x64c4, 1); c.poke32(CTX7 + 0x10c78 + 4, 0); c.poke32(CTX7 + 0x10c78 + 8, 0)
c.wb(CTX7 + 0x10c78 + 0x10, 0); c.wb(CTX7 + 0x10c78 + 0x11, 0)
c.wb(CTX7 + 0x64c8, 3); c.wb(CTX7 + 0x64c9, 0); c.poke32(CTX7 + 0x64cc, 3)
bad = []
for page in range(0, 14):
    if page == 10:
        continue
    cls = mk2_class(page)
    _, got = entry(c, page)
    want = (OWN, 3) if cls == 0 else (3, 3)
    if cls not in (0, 1, 2) or got != want:
        bad.append((page, cls, got))
check(not bad, f"C1 every UI mode 0..13 (10 excepted): the rule picked at the entry = the MK2's FUN_09517e80 class "
               f"(1 / 4 / 5 / 7 the loaded track, any other the browse source) {bad}")

# ------------------------------------------------------------------ C2 MODE 0
bad, n = [], 0
for path in ('deck', 'load18', 'load14', 'req1', 'st7', 'x2', 'alt'):
    for p, s in ((0, 3), (OWN, 3), (0, 2), (3, 3), (4, 2), (0x11, 4), (0x29, 3), (0x21, 3), (0, 0), (0, 5), (0, 6),
                 (3, 0x83), (0x45, 3)):
        for tid in (0x1234, 0):
            for nodev in (0, 1, 2):
                c = fresh()
                loaded(c, path, desc(p, s, tid), nodev)
                d, nd = getter(c)
                want = mk2_target(0, d, nd)
                for origin in (1, 4, 5, 7):
                    lock[:] = [0, 0]
                    _, got = entry(c, origin)
                    n += 1
                    if got != want or lock[0] != lock[1] or lock[0] < 1:
                        bad.append((path, p, s, tid, nodev, origin, got, want, tuple(lock)))
check(not bad and n == 7 * 13 * 2 * 3 * 4,
      f"C2 MODE 0 (the loaded track): {n} cases (FUN_08cf9660's 7 paths x 13 descriptors x id / no id x FUN_08cf9d58(0) "
      f"0 / 1 / 2 x the origins 1 / 4 / 5 / 7) = the MK2's FUN_092ba8c4 MODE 0 on the getter's own answer, the lock "
      f"balanced {bad[:3]}")
c = fresh()
loaded(c, 'load18', desc(0, 3))
check(entry(c, 1)[1] == (0, 0) and getter(c)[0][4:] == bytes(4),
      "C2 ... a load running (state 18): the request's id zeroed by FUN_08cf9660 -> 'Not Loaded.' (0, 0), as the MK2")
loaded(c, 'deck', desc(0, 3)); c.poke32(NODEVW, 1)
check(entry(c, 7)[1] == (0, 0), "C2 ... FUN_08cf9d58(0) == 1 ('NO DEVICE'): (0, 0) from PERFORM too")
loaded(c, 'deck', desc(0, 3))
check(entry(c, 1)[1] == (OWN, 3) and OWN != 0,
      f"C2 ... own USB track, descriptor byte 0 = 0: the player = this player's number {OWN} (q_ctx maps it to p0 0)")

# ------------------------------------------------------------------ C3 MODE 1 / 2, the engine
def scen(side, rows=(), top=0, cur=0, kind=0, present=1, n=None):
    """one browse scenario on both engines: 700 rows {+0 player u16, +4 slot} 0x14 apart after a count at
    0x64c4 / 0x674c, its block 0x10c78 + side * 0x1920; the MK2's 0x18 apart after 0x6654 / 0x69bc, block 0x1a828"""
    n = len(rows) if n is None else n

    def e7(c):
        c.poke32(0x09815c08, CTX7); c.poke32(CTX7 + 4, side)
        base = CTX7 + (0x674c if side == 4 else 0x64c4)
        c.poke32(base, n)
        for i, (p, s) in enumerate(rows):
            r = base + 4 + 0x14 * i
            c.wb(r, p & 0xff); c.wb(r + 1, p >> 8); c.wb(r + 2, 0x51); c.poke32(r + 4, s)
        blk = CTX7 + 0x10c78 + (side & 7) * 0x1920
        c.poke32(blk + 4, top); c.poke32(blk + 8, cur); c.wb(blk + 0x10, kind); c.wb(blk + 0x11, 0)

    def em(m):
        m.poke32(CTXM + 4, side)
        base = CTXM + (0x69bc if side == 4 else 0x6654)
        m.poke32(base, n)
        for i, (p, s) in enumerate(rows):
            r = base + 4 + 0x18 * i
            m.wb(r, p & 0xff); m.wb(r + 1, p >> 8); m.wb(r + 2, 0x51); m.poke32(r + 4, s)
        blk = CTXM + 0x1a828 + (side & 7) * 0x1920
        m.poke32(blk + 4, top); m.poke32(blk + 8, cur); m.wb(blk + 0x10, kind); m.wb(blk + 0x11, 0)
        m.poke32(CTXM + 0xc0, MPRES)
        for slot in (1, 2, 3):
            m.wb(MPRES - 0x16c + slot * 0x17c, present)
    return e7, em


bad, n, dev = [], 0, []
L3 = [(3, 3), (4, 2), (0x11, 4), (0x21, 5), (2, 0), (0x29, 3), (0x103, 3), (3, 0x103)]
cases = [('USB', scen(1)), ('SD', scen(2)), ('DISC', scen(3)), ('USB absent', scen(1, present=0)),
         ('SD absent', scen(2, present=0)), ('side 5', scen(5)), ('LINK empty', scen(0)),
         ('rekordbox empty', scen(4)), ('LINK V list', scen(0, rows=L3, kind=0x56)),
         ('rekordbox V list', scen(4, rows=L3, kind=0x56))]
for side in (0, 4):
    for top, cur in ((0, 0), (0, 1), (1, 1), (2, 1), (0, 4), (3, 2), (5, 1), (0, 6), (0, 7), (6, 2)):
        cases.append((f'side {side} row {top}+{cur}', scen(side, rows=L3, top=top, cur=cur)))
for what, (e7, em) in cases:
    c = fresh()
    e7(c)
    got = entry(c, 2)[1]
    got3 = entry(c, 3)[1]
    w2, w1 = mk2_target(2, eng=em), mk2_target(1, eng=em)
    n += 1
    if 'absent' in what:
        sl = 3 if 'USB' in what else 2
        m = 0x0a8be6b4 + sl * 0xa4                 # the own medium's record (p0 0): absent = flag 0
        c.wb(m + 0x7e, 0)
        c.poke32(UISTATE, 10)
        call(c, syms['q_ctx'])
        dev.append(what)
        if not (w2 == w1 == (0, 0) and got == got3 == (OWN, sl) and c.rb(CTXV + 1) == 0 and c.rb(CTXV + 4) == 0):
            bad.append((what, got, w2, ctxv(c)))
    elif not (got == w2 and got3 == w1 and w1 == w2):
        bad.append((what, got, got3, w2, w1))
check(not bad and n == len(cases),
      f"C3 MODE 1 / 2 (the browse source, the engine only): {n} scenarios (own USB / SD / DISC, side 5, LINK / rekordbox "
      f"rows at top + cursor incl. past the list, 'V' lists, the DJM row, slot 0, players / slots above 0xff) = the MK2's "
      f"FUN_092ba8c4 MODE 2 (from BROWSE) and MODE 1 (from TAG LIST); the media-present byte not ported: {dev} give "
      f"({OWN}, slot) here and (0, 0) on the MK2, q_ctx then valid 0 / flag 0 on both {bad[:3]}")
c = fresh()
c.poke32(0x09815c08, 0)
r_null = entry(c, 2)[1]
c.poke32(0x09815c08, CTX7 + 2)
r_mis = entry(c, 2)[1]
e7, _ = scen(0, rows=[(3, 3)] * 33)
e7(c)
r_33 = entry(c, 2)[1]
check(r_null == r_mis == r_33 == (0, 0),
      f"C3 ... no DB context / a misaligned one / a list of 33 rows (the 700 keeps 32): none {r_null} {r_mis} {r_33}")

# ------------------------------------------------------------------ C4 record 0 never read (the engine only)
# The browse rule is the MK2's FUN_092ba8c4
# MODE 1 / 2 alone: record 0 (the 700's first browse-list row) and the SNAP bytes take no part
REC0 = syms['REC0']
c = fresh()
e7, _ = scen(1)                                    # the engine: own USB
e7(c)
loaded(c, 'deck', desc(0, 0))                      # no track
c.wb(REC0 + 4, 3); c.wb(REC0 + 5, 2)               # record 0 names the LINK player 3's SD ...
c.wb(CTXV + 6, 3); c.wb(CTXV + 7, 2)               # ... and so do CTXV +6 / +7 (the former SNAP)
rd, rd0 = [], c.read
c.read = lambda a, n: (rd.append((c.phys(a), n)), rd0(a, n))[1]
c.writes = []
res = [entry(c, 2)[1], entry(c, 3)[1], entry(c, 11)[1], entry(c, 6)[1], entry(c, 1)[1]]
c.wb(CTXV, 2); c.wb(CTXV + 2, 0xee); c.wb(CTXV + 3, 0xee)
call(c, syms['sc_upd'], [10])
res.append((c.rb(CTXV + 2), c.rb(CTXV + 3)))
c.poke32(0x09815c08, 0)                            # no engine context: no fallback to record 0
res += [entry(c, 2)[1], entry(c, 3)[1]]
hit = [x for x in rd if REC0 <= x[0] < REC0 + 8 or CTXV + 6 <= x[0] < CTXV + 8]
hitw = [x for x in c.writes if CTXV + 6 <= x[0] < CTXV + 8 or REC0 <= x[0] < REC0 + 8]
check(res == [(OWN, 3)] * 4 + [(0, 0), (OWN, 3), (0, 0), (0, 0)] and ctxv(c)[6:8] == [3, 2],
      f"C4 record 0 = (3, 2) and CTXV +6 / +7 = (3, 2), the engine = own USB: BROWSE / TAG LIST / Filter / UTILITY "
      f"-> the engine's ({OWN}, 3), main (no track) -> none, UPDATE_LIST (BASE 2) -> ({OWN}, 3); no engine context -> "
      f"none (no fallback) {res}")
check(not hit and not hitw and len(rd) > 0,
      f"C4 ... record 0 and CTXV +6 / +7 never read ({len(rd)} reads, hits {hit}) nor written ({hitw})")
c.read = rd0

# ------------------------------------------------------------------ C5 ctx_mode / sc_norm
c = fresh()
loaded(c, 'deck', desc(0, 3))
ref = CPU(bytearray(img))
bad = []
for m in range(0, 16):
    want = 10 if m == 10 else call(ref, 0x08db85d8, [m])
    for pr in (NORM1, 0x08dcd778, None):
        c.wb(CTXV + 2, 0xee); c.wb(CTXV + 3, 0xee); c.poke32(UISTATE, 1)
        got = call(c, syms['sc_norm'], [m], pr=pr)
        picked = (c.rb(CTXV + 2), c.rb(CTXV + 3)) != (0xee, 0xee)
        if got != want or picked != (pr == NORM1 and m == 10):
            bad.append((m, pr, got, want, picked))
check(not bad, f"C5 sc_norm: the result = FUN_08db85d8's (10 kept) for modes 0..15; a pick only at the first check "
               f"(return 0x08dcd75e) of a change TO mode 10, never at the second (0x08dcd778) or another caller {bad}")
c.wb(CTXV + 2, 0xee); c.wb(CTXV + 3, 0xee)
r = entry(c, 10)
c.wb(CTXV + 2, 0xee)
check(entry(c, 10)[1] == (0xee, 0xee), "C5 ... no pick when mode 10 is open already (UISTATE 10)")
bases = []
for origin, ret in ((1, 0), (2, 0), (3, 0), (7, 0), (11, 0), (6, 1), (6, 2), (6, 7)):
    c.poke32(0x0ba397f4, ret)
    entry(c, origin)
    bases.append(c.rb(CTXV))
check(bases == [1, 2, 3, 7, 11, 1, 2, 7] and syms['RET700'] == 0x0ba397f4,
      f"C5 BASE (the MK2's 0x0da77b1c as page 10 sees it) = the mode left; from UTILITY the mode UTILITY returns to "
      f"(0x0ba397f4) {bases}")
# R3: the re-entries pick again (the MK2 re-queries at every page entry)
c = fresh()
e7, _ = scen(0, rows=[(3, 3)])
e7(c)
loaded(c, 'deck', desc(0, 0))                      # no track (slot 0)
seq = [entry(c, 2)[1]]                            # from BROWSE (the LINK player 3's list)
call(c, syms['sc_norm'], [7], pr=NORM1)            # -> PERFORM ...
loaded(c, 'deck', desc(0, 3))                      # (a track loaded from the own USB meanwhile)
seq.append(entry(c, 7)[1])                         # ... and back to SHORTCUT (TAG LIST key: setmode(*0x0ba397f4))
c.poke32(0x0ba397f4, 7)
seq.append(entry(c, 6)[1])                         # from UTILITY: the browse rule (MK2 page 6 -> MODE 2) ...
seq.append(c.rb(CTXV))                             # ... BASE = UTILITY's return mode
seq.append(entry(c, 11)[1])                        # from the Filter screen: the browse rule
check(seq == [(3, 3), (OWN, 3), (3, 3), 7, (3, 3)],
      f"C5 (R3) the re-entries pick again: BROWSE (3, 3) -> PERFORM -> back: the loaded track ({OWN}, 3); UTILITY: the "
      f"browse source, BASE 7; the Filter (11): the browse source {seq}")

# ------------------------------------------------------------------ C6 sc_upd (M1)
c = fresh()
upd = []
c.stubs[syms['UPD_FN']] = lambda cc: (upd.append(cc.r[4]), cc.r.__setitem__(0, 0x77))
loaded(c, 'deck', desc(0, 0))
e7, _ = scen(1)
e7(c)
r = []
for mode, base in ((2, 1), (1, 1), (10, 1), (10, 2), (10, 7)):
    c.wb(CTXV, base); c.wb(CTXV + 2, 0xee); c.wb(CTXV + 3, 0xee)
    for k in range(8, 15):
        c.r[k] = 0x1000 + k
    got = call(c, syms['sc_upd'], [mode])
    r.append(((c.rb(CTXV + 2), c.rb(CTXV + 3)), got, upd[-1], all(c.r[k] == 0x1000 + k for k in range(8, 15))))
check(r == [((0xee, 0xee), 0x77, 2, True), ((0xee, 0xee), 0x77, 1, True), ((0, 0), 0x77, 10, True),
            ((OWN, 3), 0x77, 10, True), ((0, 0), 0x77, 10, True)],
      f"C6 sc_upd (M1): outside mode 10 FUN_08daec64 only; in mode 10 ctx_pick(BASE) first (BASE 1 / 7: the loaded "
      f"track, none here; BASE 2: the browse source, own USB), then FUN_08daec64(10) with its result; r8..r14 kept {r}")
loaded(c, 'deck', desc(0, 3))                      # a track loaded (or a medium mounted) while the screen is open
c.wb(CTXV, 1)
call(c, syms['sc_upd'], [10])
check((c.rb(CTXV + 2), c.rb(CTXV + 3)) == (OWN, 3), "C6 ... the next UPDATE_LIST takes it up (the MK2's re-request)")

# ------------------------------------------------------------------ C7 the stores
c = fresh()
loaded(c, 'deck', desc(0, 3))
c.writes = []
entry(c, 1)
w = [x for x in c.writes if CTXV <= x[0] < CTXV + 8]
check(w == [(CTXV, 1, 1), (CTXV + 2, 2, OWN | 3 << 8)],
      f"C7 an entry writes BASE, then (player, slot) as ONE halfword, nothing else: {[(hex(a), n, hex(v)) for a, n, v in w]}")
c.writes = []
c.poke32(UISTATE, 10)
call(c, syms['sc_norm'], [1], pr=NORM1)            # a MODE_CHANGE that leaves mode 10: nothing written
check(not [x for x in c.writes if CTXV <= x[0] < CTXV + 8], f"C7 ... a MODE_CHANGE to another mode writes no CTXV byte")
c.writes = []
c.poke32(UISTATE, 10)
call(c, syms['q_ctx'])
check(not [x for x in c.writes if CTXV + 2 <= x[0] < CTXV + 4] and [x[0] for x in c.writes if CTXV <= x[0] < CTXV + 8] ==
      [CTXV + 5, CTXV + 4, CTXV + 1],
      f"C7 q_ctx writes p0 / flag / valid only, never player / slot {[(hex(a), n, v) for a, n, v in c.writes]}")
for k in range(8, 15):
    c.r[k] = 0x2000 + k
c.poke32(UISTATE, 1)
call(c, syms['sc_norm'], [10], pr=NORM1)
check(all(c.r[k] == 0x2000 + k for k in range(8, 15)), "C7 sc_norm keeps r8..r14 (and the stack: the interpreter's check)")

print("RESULT:", "CTX OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
