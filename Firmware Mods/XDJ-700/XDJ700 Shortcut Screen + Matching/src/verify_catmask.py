#!/usr/bin/env python3
"""verify_catmask.py <stage 17 app> <xdj1000mk2 app>   (reads <app>.syms.json)

The XDJ-1000MK2's browse category mask on the 700 (GREY_MK2_CATS, build_shortcut.py; docs/findings.md section 14), on
the SH-4 interpreter with the firmware calls stubbed (the stubs log their arguments):
  T1  cm_bits (the reader q_avail's qa_browse calls) against the MK2's OWN FUN_0951a034, run from the MK2 image on the
      same model (its page context 0x0da74ca4, own-number getter FUN_09443bb4, record getter FUN_0943ebdc and mask getter
      FUN_0943fa68 stubbed onto the same table / record): TRACK / PLAYLIST / SEARCH / MATCHING for the 16 mask
      combinations (+ other categories' bits) x the counts -1 / 0 / 1 x p0 0 / 2 / 0x44 x slot 2 / 3, every other table
      entry and record the opposite; the flag != 1 half (all four off) is verify_touch's truth table through q_avail
  T2  cm_own (FUN_08cf4876's slot 0x08d7b5f4): the original called once with (p, s, st), its r0 returned, then
      mask[p][s] = the message's +0x2c (r14), for p 0 and this player's number; the bounds p 0x45 / 0x80 / s 6 / -1
      (nothing stored anywhere), p 0x44 / s 5 (stored); no other memory write; r8..r15 kept
  T3  cm_clr (slots 0x08d7baf8 / 0x08d7aa1c): the original with (p, s), then that entry 0, every other one kept
  T4  cm_peer (slot 0x08d7a24c): the original in both calls; the 0x138c call (return 0x08d7a174) stores the message's
      +0x30 (not +0x2c), the 0x3f2 call (return 0x08d7a0ee) nothing; the message from the caller's frame @(44,r15)
  T5  cm_link (slot 0x08b8294c) against a scripted DB-client model: its calls and arguments in order (media record,
      rmif create (ctx, p, s, 1), connect poll, the sort word helpers, GetRootMenuItems (rmif, 7, sort), GetLeftBuf
      (rmif, 7, &off = 0, n, [0, n, 0]), GetNextRecord (rmif, buf, -1) until <= 0, free), the reply +0x30, FPSCR SZ / PR
      clear at every call (each stub returns with them set), the sort words the MK2's own (FUN_092c35cc's literals read
      from the MK2 image; the 700's own root-menu pairs and cm_link's literal pool the same), the tail jump to FUN_08b923bc with r4 / r5 / r15 / pr and r8..r14 as they came; the cases:
      a walk, the alternative sort word (FUN_08cf5578 = 1; player 0x29 via FUN_08cf54fc), create failing, never
      connected (51 connects, 51 delays of 100: the MK2's loop 0x092a7aba..0x092a7aea), connected at try 3, each dbcl
      step failing, a failed reply (+0x2c != 0), the players outside the walk (0, 5, 0x21, 0x2d) and a medium that is
      not rekordbox (+0x7e 2, no record)
      W0 the MK2's per-0x3f3 reset of PlayerInfo +0x900 (its code bytes + FUN_092bba88 run); W3 /
      W4 / W4b two mounts on one memory (unreachable twice: the full poll both times; connected by the first: no poll;
      dropped in between: poll again); W5 no store outside the stack frame but reply +0x30 (no "polled once" state);
      W1 / W1b / W2 / W6 the MK2's OWN FUN_092a75a6 run from the MK2 image on one memory, mount after
      mount (unreachable twice; +0x900 left at 1; connected -> still connected -> dropped with no leave between; player
      0x21 / record +0x7e 2 / 0), each mount's mask / delays / walk = cm_link's on the same sequence
  T6  KIND_BIT against the MK2's OWN FUN_092a7344 (run from the MK2 image, its rmif / sort / dbcl / free calls
      stubbed): one record of kind k for every k 0..0xff gives the same mask on both; and the same for the MK2's failure
      paths (create 0, root menu 0, left buffer 0, next record -1)
  T7  the output's five slots hold cm_own / cm_clr / cm_clr / cm_peer / cm_link (own: the first three, the other two
      stock), their loads unchanged, KIND_BIT and a zero MASKTAB in the image
(T8, the knob's byte identity, and the hook-site guards are build-time checks: build_shortcut.py / make.sh.)"""
import os, sys, json, struct, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
fails = 0


def check(cnd, m):
    global fails
    print(('  ok   ' if cnd else '  FAIL ') + m); fails += 0 if cnd else 1


app, mk2p = sys.argv[1:3]
syms = json.load(open(app + '.syms.json'))
CATS = syms.get('CATS', '0')
if CATS == '0':
    print("RESULT: CATMASK OK (GREY_MK2_CATS=0: no category mask in this stage)")
    sys.exit(0)
img = bytearray(open(app, 'rb').read())
mk2 = bytearray(open(mk2p, 'rb').read())
MT, KB, CTXV, MTAB = syms['MASKTAB'], syms['KIND_BIT'], syms['CTXV'], syms['MEDIA_TAB']
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
mrec = lambda p, s: MTAB + p * 0x3fc + s * 0xa4
SP = 0x0fff0000


def fresh():
    c = CPU(bytearray(img))
    c.r = [0] * 16
    return c


def call(c, fn, args=(), pr=None, sp=SP):
    c.steps = 0
    c.r[15] = sp
    return c.call(fn, list(args), max_steps=200_000, pr=pr)


def mget(c, p, s):
    return c.peek32(MT + p * 24 + s * 4)


def mset(c, p, s, v):
    c.poke32(MT + p * 24 + s * 4, v)


# ------------------------------------------------------------------ T1: cm_bits = the MK2's FUN_0951a034
MCTX, M_OWN, M_REC, M_MASK, M_FN = 0x0da74ca4, 0x09443bb4, 0x0943ebdc, 0x0943fa68, 0x0951a034
assert (u32(mk2, 0x0951a0c0), u32(mk2, 0x0951a0ac), u32(mk2, 0x0951a0c4), u32(mk2, 0x0951a0c8)) == \
    (MCTX, M_OWN, M_REC, M_MASK), "the MK2's FUN_0951a034 literals"
OWN = 2
cm = CPU(bytearray(mk2))
MREC_M = 0x0c900000                               # the MK2 side's model record (its counts)
model = {}
cm.stubs[M_OWN] = lambda cc: cc.r.__setitem__(0, OWN)
cm.stubs[M_REC] = lambda cc: cc.r.__setitem__(0, MREC_M + (cc.r[4] * 6 + cc.r[5]) * 0x100)
cm.stubs[M_MASK] = lambda cc: cc.r.__setitem__(0, model.get((cc.r[4], cc.r[5]), 0))
c7 = fresh()
bad, n = [], 0
for p0 in (0, 2 if OWN != 2 else 3, 0x44):
    for slot in (2, 3):
        for bits in range(16):
            m = (0x4000 if bits & 1 else 0) | (1 if bits & 2 else 0) | (0x40000 if bits & 4 else 0) | \
                (0x10000 if bits & 8 else 0) | 0x0018a900
            for tr in (-1, 0, 1):
                for pl in (-1, 0, 1):
                    model.clear()
                    for pp in (0, 2, 3, 0x44):
                        for ss in range(6):
                            v = m if (pp, ss) == (p0, slot) else ~m & 0xffffffff
                            t, q = (tr, pl) if (pp, ss) == (p0, slot) else (1 - tr, 1 - pl)
                            mset(c7, pp, ss, v); model[(pp, ss)] = v
                            c7.poke32(mrec(pp, ss) + 0x78, t); c7.poke32(mrec(pp, ss) + 0x80, q)
                            r = MREC_M + (pp * 6 + ss) * 0x100
                            cm.poke32(r + 0x78, t); cm.poke32(r + 0x80, q)
                    c7.wb(CTXV + 5, p0); c7.wb(CTXV + 3, slot); c7.wb(CTXV + 4, 1)
                    got = call(c7, syms['cm_bits'])
                    mm = 0xffffffff if CATS == 'own' and p0 else None
                    if mm is not None:
                        model[(p0, slot)] = mm
                    cm.poke32(MCTX, OWN if p0 == 0 else p0); cm.poke32(MCTX + 4, slot); cm.poke32(MCTX + 8, 1)
                    want = 0
                    for cat, bit in ((4, 8), (5, 16), (0x12, 32), (0x1a, 64)):
                        cm.steps = 0
                        cm.r[15] = SP
                        if cm.call(M_FN, [cat], max_steps=50_000) & 1:
                            want |= bit
                    n += 1
                    if got != want:
                        bad.append((hex(p0), slot, hex(m), tr, pl, hex(got), hex(want)))
check(not bad and n == 864,
      f"T1 cm_bits = the MK2's own FUN_0951a034 on {n} contexts (16 mask combinations x counts -1 / 0 / 1 x p0 x slot, "
      f"every other entry / record the opposite){' (own: a LINK source every category)' if CATS == 'own' else ''} {bad[:3]}")
m0 = []
for flag in (0, 2):                               # (the MK2's flag gate; the 700's is q_avail's, verify_touch)
    cm.poke32(MCTX + 8, flag)
    m0 += [cm.call(M_FN, [cat], max_steps=50_000) & 1 for cat in (4, 5, 0x12, 0x1a)]
check(m0 == [0] * 8, "T1 the MK2's FUN_0951a034 with its flag 0 / 2: all four off (q_avail's flag gate, verify_touch)")

# ------------------------------------------------------------------ T2..T4: the record-call stubs
STATE_FN, CLEAR_FN, SEND = 0x08cf4876, 0x08cf4938, 0x08b923bc
MSG = 0x0c800000


def stub_log(c, addr, name, log, ret):
    c.stubs[addr] = lambda cc: (log.append((name, cc.r[4], cc.r[5], cc.r[6])), cc.r.__setitem__(0, ret))


def regs_kept(c, before):
    return [c.r[i] for i in range(8, 16)] == before


def prefill(c):
    for pp in range(0x45):
        for ss in range(6):
            mset(c, pp, ss, 0xa5000000 | pp << 8 | ss)


def table(c):
    return [mget(c, pp, ss) for pp in range(0x45) for ss in range(6)]


def stores(c):                                    # the call's memory writes outside its stack frame
    return [(a, n, v) for a, n, v in c.writes if not SP - 0x1000 <= a < SP + 0x100]


for p, s, st in ((0, 3, 2), (OWN, 3, 2), (0x44, 5, 2), (0x45, 3, 2), (0, 6, 2), (0x80, 3, 2), (2, 0xffffffff, 2)):
    c = fresh(); log = []
    stub_log(c, STATE_FN, 'state', log, 0x1234)
    prefill(c)
    t0 = table(c)
    c.poke32(MSG + 0x2c, 0x001BA901); c.poke32(MSG + 0x28, 0x55); c.poke32(MSG + 0x30, 0x66)
    c.r[14] = MSG
    for i in range(8, 14):
        c.r[i] = 0x1000 + i
    before = [0x1008, 0x1009, 0x100a, 0x100b, 0x100c, 0x100d, MSG, SP]
    c.writes = []
    r0 = call(c, syms['cm_own'], [p, s, st])
    t1 = table(c)
    inb = p <= 0x44 and s < 6
    want = list(t0)
    if inb:
        want[p * 6 + s] = 0x001BA901
    check(log == [('state', p, s, st)] and r0 == 0x1234 and t1 == want and regs_kept(c, before) and
          stores(c) == ([(MT + p * 24 + s * 4, 4, 0x001BA901)] if inb else []),
          f"T2 cm_own({p:#x}, {s}, {st}): FUN_08cf4876 once with the same arguments, its r0, "
          f"{'mask = the message +0x2c 0x001BA901' if inb else 'out of bounds: nothing stored'}, r8..r15 kept")
for p, s in ((0, 3), (OWN, 3), (3, 2), (0x45, 3), (0x44, 5), (0, 6), (0xffffffff, 3)):
    c = fresh(); log = []
    stub_log(c, CLEAR_FN, 'clear', log, 0x77)
    prefill(c)
    t0 = table(c)
    for i in range(8, 15):
        c.r[i] = 0x1000 + i
    c.writes = []
    r0 = call(c, syms['cm_clr'], [p, s])
    want = list(t0)
    if p <= 0x44 and s < 6:
        want[p * 6 + s] = 0
    check([e[:3] for e in log] == [('clear', p, s)] and r0 == 0x77 and table(c) == want and
          stores(c) == ([(MT + p * 24 + s * 4, 4, 0)] if p <= 0x44 and s < 6 else []) and
          regs_kept(c, [0x1008 + i for i in range(7)] + [SP]),
          f"T3 cm_clr({p:#x}, {s}): FUN_08cf4938(p, s) once, its r0, that entry 0 and every other one kept")
if CATS == '1':
    for pr, store in ((0x08d7a174, True), (0x08d7a0ee, False), (0x08d7a176, False)):
        c = fresh(); log = []
        stub_log(c, STATE_FN, 'state', log, 0x4321)
        prefill(c)
        t0 = table(c)
        c.poke32(SP + 44, MSG)
        c.poke32(MSG + 0x30, 0x001EE900); c.poke32(MSG + 0x2c, 0x55); c.poke32(MSG + 0x24, 0x99)
        for i in range(8, 15):
            c.r[i] = 0x2000 + i
        c.writes = []
        r0 = call(c, syms['cm_peer'], [3, 3, 2], pr=pr)
        want = list(t0)
        if store:
            want[3 * 6 + 3] = 0x001EE900
        check(log == [('state', 3, 3, 2)] and r0 == 0x4321 and table(c) == want and
              stores(c) == ([(MT + 3 * 24 + 3 * 4, 4, 0x001EE900)] if store else []) and
              regs_kept(c, [0x2008 + i for i in range(7)] + [SP]),
              f"T4 cm_peer(3, 3, 2) returning to {pr:#x}: FUN_08cf4876 once, its r0, "
              f"{'mask[3][3] = the message +0x30 (not +0x2c)' if store else 'nothing stored'}, r8..r15 kept")

if CATS == '1':                                   # (own: no LINK hooks, no cm_link)
    # ------------------------------------------------------------------ T5: cm_link against a DB-client model
    CONNECT, DELAY, MREC_FN, CREATE, S5578, S54FC = 0x08b72312, 0x08e0335c, 0x08cf490a, 0x08b9078c, 0x08cf5578, 0x08cf54fc
    ROOT, LEFT, NEXT, FREE, SEND = 0x08b7494c, 0x08b742b4, 0x08b74474, 0x08b90946, 0x08b923bc
    CTX, REPLY, REQ, RMIF, INFO, REC = 0x0c100000, 0x0c200000, 0x0c300000, 0x0c400000, 0x0c500000, 0x0c600000
    # The expected root-menu sort words = the MK2's OWN (FUN_092c35cc, FUN_092a7344's sort
    # helper: its loads 0x092c35d6 / 0x092c3608 of the literals 0x092c37b8 / 0x092c37c8), read from the MK2 image, not
    # written here: the stock 0x00ffffff / 0x00fdffff have no bit 26, so no MATCHING row would come from the
    # peer. The 700's own root-menu callers (matching.py MASK_PAIRS) must ask
    # the same, and cm_link's two literals must be exactly these words (one each).
    MSORT, MSORT_ALT = u32(mk2, 0x092c37b8), u32(mk2, 0x092c37c8)
    check((u16(mk2, 0x092c35d6), u16(mk2, 0x092c3608)) == (0xde78, 0xde6f) and (MSORT, MSORT_ALT) == (0x04ffffff, 0x04fdffff),
          f"T5 the MK2's FUN_092c35cc sort words {MSORT:#x} / {MSORT_ALT:#x} (its loads 0x092c35d6 / 0x092c3608)")
    MASK_PAIRS = [(0x08b7c32c, 0x08b7c338), (0x08b7c844, 0x08b7c854), (0x08b84798, 0x08b847a4), (0x08b97178, 0x08b97188)]
    check(all((u32(img, a), u32(img, b)) == (MSORT, MSORT_ALT) for a, b in MASK_PAIRS),
          "T5 the 700's own root-menu sort word pairs (FUN_08b7c628 etc., matching.py) = the MK2's")
    _cl = [u32(img, a) for a in range(syms['cm_link'] & ~3, min(syms['cm_link'] + 0x400, syms['KIND_BIT']), 4)]
    check(_cl.count(MSORT) == 1 and _cl.count(MSORT_ALT) == 1 and 0x00ffffff not in _cl and 0x00fdffff not in _cl,
          "T5 cm_link's literal pool: the MK2's two sort words once each, no stock 0x00ffffff / 0x00fdffff")


    def link(p=2, s=3, err=0, flag=1, rec=True, create=True, connected=1, connect=(), root=5, left=1, kinds=(),
             nxt_fail=0, s5578=0, s54fc=0, info_p=None, cpu=None, out=None):
        """runs cm_link; returns (reply +0x30, the call log, the send's view, problems). cpu: run on that CPU
        (its memory as a call before left it: the second mount of the same peer); connected None: info +0x8e0 left as it
        is; out: gets the CPU and cm_link's stores outside its stack frame"""
        c = fresh() if cpu is None else cpu; log = []; prob = []
        c.fpscr = 0x00180001                         # (SZ / PR set: every call must see them clear)
        cn = list(connect)
        ks = list(kinds)

        def fp(cc, name):
            if cc.fpscr & 0x00180000:
                prob.append(f'{name}: FPSCR {cc.fpscr:#x}')
            cc.fpscr |= 0x00180000               # (a callee may return with SZ / PR set: the next call masks again)

        def s_mrec(cc):
            fp(cc, 'mrec'); log.append(('mrec', cc.r[4], cc.r[5])); cc.r[0] = REC if rec else 0

        def s_create(cc):
            fp(cc, 'create'); log.append(('create', cc.r[4], cc.r[5], cc.r[6], cc.r[7])); cc.r[0] = RMIF if create else 0

        def s_connect(cc):
            fp(cc, 'connect'); log.append(('connect', cc.r[4])); cc.r[0] = cn.pop(0) if cn else 0

        def s_delay(cc):
            fp(cc, 'delay'); log.append(('delay', cc.r[4])); cc.r[0] = 0

        def s_5578(cc):
            fp(cc, '5578'); log.append(('5578', cc.r[4], cc.r[5])); cc.r[0] = s5578

        def s_54fc(cc):
            fp(cc, '54fc'); log.append(('54fc', cc.r[4])); cc.r[0] = s54fc

        def s_root(cc):
            fp(cc, 'root'); log.append(('root', cc.r[4], cc.r[5], cc.r[6])); cc.r[0] = root & 0xffffffff

        def s_left(cc):
            fp(cc, 'left')
            log.append(('left', cc.r[4], cc.r[5], cc.peek32(cc.r[6]), cc.r[7], *(cc.peek32(cc.r[15] + 4 * i) for i in range(3)),
                        cc.r[6] - cc.r[15]))
            cc.r[0] = left & 0xffffffff

        def s_next(cc):
            fp(cc, 'next'); log.append(('next', cc.r[4], cc.r[6]))
            if ks:
                k = ks.pop(0)
                cc.poke32(cc.r[5] + 8, k)
                for i in range(0x28):                # (the record buffer is the callee's: the rest scribbled)
                    if i // 4 != 2:
                        cc.wb(cc.r[5] + i, 0xee)
                cc.r[0] = 1
            else:
                cc.r[0] = nxt_fail & 0xffffffff

        def s_free(cc):
            fp(cc, 'free'); log.append(('free', cc.r[4])); cc.r[0] = 0

        view = {}

        def s_send(cc):
            fp(cc, 'send')
            view.update(r4=cc.r[4], r5=cc.r[5], r15=cc.r[15], pr=cc.pr, regs=[cc.r[i] for i in range(8, 15)],
                        mask=cc.peek32(REPLY + 0x30))
            log.append(('send',)); cc.r[0] = 0
        c.stubs.update({MREC_FN: s_mrec, CREATE: s_create, CONNECT: s_connect, DELAY: s_delay, S5578: s_5578, S54FC: s_54fc,
                        ROOT: s_root, LEFT: s_left, NEXT: s_next, FREE: s_free, SEND: s_send})
        c.poke32(REPLY + 0x24, p); c.poke32(REPLY + 0x28, s); c.poke32(REPLY + 0x2c, err); c.poke32(REPLY + 0x30, 0xdeadbeef)
        c.wb(REC + 0x7e, flag)
        c.poke32(RMIF, INFO); c.poke32(RMIF + 4, 0x77)
        c.poke32(INFO + 8, p if info_p is None else info_p)
        if connected is not None:
            c.poke32(INFO + 0x8e0, connected)
        c.poke32(SP, CTX)                             # (FUN_08b824e0's frame word 0: ctx)
        for i in range(8, 15):
            c.r[i] = 0x3000 + i
        c.writes = []
        call(c, syms['cm_link'], [REPLY, REQ], pr=0x08b82914)
        if out is not None:
            out.update(c=c, stores=stores(c))
        if view.get('r4') != REPLY or view.get('r5') != REQ or view.get('r15') != SP or view.get('pr') != 0x08b82914 or \
                view.get('regs') != [0x3008 + i for i in range(7)]:
            prob.append(f"tail jump {view}")
        if log[-1:] != [('send',)] or log.count(('send',)) != 1:
            prob.append('the send not last / not once')
        if c.peek32(REPLY + 0x30) != view.get('mask'):
            prob.append('the mask changed after the send')
        return c.peek32(REPLY + 0x30), [e for e in log if e != ('send',)], prob


    def T5(name, want_mask, want_log, **kw):
        m, lg, prob = link(**kw)
        check(m == want_mask and lg == want_log and not prob,
              f"T5 cm_link {name}: mask {m:#x} (want {want_mask:#x}){'' if lg == want_log else f', calls {lg} want {want_log}'}"
              f"{f', {prob}' if prob else ''}")


    def walk(p=2, s=3, sort=MSORT, n=5, kinds=(), extra=(), last=0):
        lg = [('mrec', p, s), ('create', CTX, p, s, 1)] + list(extra)
        lg += [('root', RMIF, 7, sort)]
        if n <= 0:
            return lg + [('free', RMIF)]
        lg += [('left', RMIF, 7, 0, n, 0, n, 0, 12)]
        return lg + [('next', RMIF, 0xffffffff)] * (len(kinds) + 1) + [('free', RMIF)]


    K7 = [0x83, 0x84, 0x91, 0xaa, 0x90, 0x8c, 0xa1]
    T5('p 2 USB: the walk (TRACK, PLAYLIST, SEARCH, MATCHING, FOLDER + 0x8c / 0xa1 no bit)', 0x00056001,
       walk(kinds=K7, extra=[('5578', 2, 0x77)]), kinds=K7)
    T5('FUN_08cf5578 = 1: the MK2 alternative sort 0x04fdffff', 0x00040000, walk(sort=MSORT_ALT, kinds=[0x83], extra=[('5578', 2, 0x77)]),
       kinds=[0x83], s5578=1)
    T5('player 0x29: FUN_08cf54fc = 1, sort 0x04fdffff, default 0', 0x4000,
       walk(p=0x29, sort=MSORT_ALT, kinds=[0x91], extra=[('54fc', 0x29)]), p=0x29, kinds=[0x91], s54fc=1)
    T5('player 0x2c: FUN_08cf54fc = 0, sort 0x04ffffff', 1, walk(p=0x2c, kinds=[0xaa], extra=[('54fc', 0x2c)]),
       p=0x2c, kinds=[0xaa])
    T5('player 0x11: no sort helper (info+8 0x11), sort 0x04ffffff', 0x10000, walk(p=0x11, kinds=[0x84]), p=0x11, kinds=[0x84])
    T5('player 0x12 SD', 0x2000, walk(p=0x12, s=2, kinds=[0x90]), p=0x12, s=2, kinds=[0x90])
    T5('rmif create 0: mask 0, no free', 0, [('mrec', 2, 3), ('create', CTX, 2, 3, 1)], create=False)
    T5('never connected: 51 x connect + delay(100), the default 0x2000, freed',
       0x2000, [('mrec', 2, 3), ('create', CTX, 2, 3, 1)] + [('connect', INFO), ('delay', 100)] * 51 + [('free', RMIF)],
       connected=0)
    T5('never connected, player 0x11: default 0', 0,
       [('mrec', 0x11, 3), ('create', CTX, 0x11, 3, 1)] + [('connect', INFO), ('delay', 100)] * 51 + [('free', RMIF)],
       p=0x11, connected=0)
    T5('connected at try 3: the walk', 0x40000,
       walk(kinds=[0x83], extra=[('connect', INFO), ('delay', 100), ('connect', INFO), ('delay', 100), ('connect', INFO),
                                 ('5578', 2, 0x77)]),
       connected=0, connect=[0, -1, 1], kinds=[0x83])
    T5('connect returns 2 (> 0) at once', 0x40000, walk(kinds=[0x83], extra=[('connect', INFO), ('5578', 2, 0x77)]),
       connected=0, connect=[2], kinds=[0x83])
    T5('root menu 0: mask 0, freed', 0, walk(n=0, extra=[('5578', 2, 0x77)]), root=0)
    T5('root menu -1: mask 0, freed', 0, walk(n=-1, extra=[('5578', 2, 0x77)]), root=-1)
    T5('left buffer 0: mask 0, freed', 0,
       [('mrec', 2, 3), ('create', CTX, 2, 3, 1), ('5578', 2, 0x77), ('root', RMIF, 7, MSORT),
        ('left', RMIF, 7, 0, 5, 0, 5, 0, 12), ('free', RMIF)], left=0)
    T5('next record -1 at once: mask 0, freed', 0, walk(kinds=[], extra=[('5578', 2, 0x77)]), nxt_fail=-1)
    T5('next record -5 after two: their bits', 0x40001, walk(kinds=[0x83, 0xaa], extra=[('5578', 2, 0x77)]),
       kinds=[0x83, 0xaa], nxt_fail=-5)
    T5('a failed reply (+0x2c 1): no call, the default 0x2000', 0x2000, [], err=1)
    for p, d in ((0, 0), (5, 0), (0x10, 0), (0x13, 0), (0x21, 0), (0x28, 0), (0x2d, 0), (1, 0x2000), (4, 0x2000)):
        if d:
            T5(f'player {p:#x}, record +0x7e 2 (not rekordbox): no walk, the default', d, [('mrec', p, 3)], p=p, flag=2)
        else:
            T5(f'player {p:#x}: outside the walk, no call, the default 0', 0, [], p=p)
    T5('no media record (FUN_08cf490a 0): no walk, the default', 0x2000, [('mrec', 3, 6)], p=3, s=6, rec=False)

    # The XDJ-1000MK2 keeps no "polled once" state: its
    # FUN_092a75a6 clears PlayerInfo +0x900 (FUN_092bba88 at 0x092a764e / 0x092a7800 / 0x092a78ea) at EVERY 0x3f3 before
    # its poll gate 0x092a7aa4..0x092a7ab4 tests it, so every mount of a peer that is not the connected remote (+0x8f8 =
    # the 700's +0x8e0) polls again - 51 connects + 51 x 100 ms when it is unreachable - and the only state across
    # mounts is the connection itself (one current remote). cm_link must do the same: two mounts in a row on ONE memory
    # (W3 unreachable both times, W4 connected by the first, W4b the connection dropped in between), and (W5) no store
    # of its own outside its stack frame but the reply's +0x30 (nothing it could remember a mount by).
    PL = [('connect', INFO), ('delay', 100)] * 51
    mk2_reset = [u16(mk2, a) for a in (0x092a764e, 0x092a7650, 0x092a7652, 0x092a7aac, 0x092a7aae, 0x092a7ab0, 0x092a7ab2,
                                        0x092a7ab4, 0x092a7b14, 0x092a7b16)]
    rst = [u16(mk2, 0x092bba88 + 2 * i) for i in range(16)]
    check(mk2_reset == [0xd144, 0x410b, 0x64e3, 0xe009, 0x4018, 0x00ee, 0x8801, 0x8932, 0xe201, 0x0e26] and
          u32(mk2, 0x092a7760) == 0x092bba88 and u32(mk2, 0x092a7a38) == 0x092bba88 and
          [u16(mk2, a) for a in (0x092a7800, 0x092a7802, 0x092a7804, 0x092a78ea, 0x092a78ec, 0x092a78ee)] ==
          [0xd58d, 0x450b, 0x64e3, 0xd653, 0x460b, 0x64e3],
          "W0 the MK2's FUN_092a75a6: FUN_092bba88(info) at 0x092a764e / 0x092a7800 / 0x092a78ea, the poll gate "
          "info +0x900 == 1 at 0x092a7aac..0x092a7ab4, +0x900 = 1 only at 0x092a7b16 (after a successful connect)")
    cm = CPU(bytearray(mk2)); cm.r = [0] * 16
    MINFO = 0x0c700000
    for o in range(0x900, 0x918, 4):
        cm.poke32(MINFO + o, 0xa5a5a5a5)
    cm.steps = 0; cm.r[15] = SP
    cm.call(0x092bba88, [MINFO], max_steps=1000)
    check([cm.peek32(MINFO + o) for o in range(0x900, 0x918, 4)] == [0, 0, 1, 1, 0, 1],
          "W0 the MK2's FUN_092bba88 run: +0x900 = 0 (and +0x904 0, +0x908 1, +0x90c 1, +0x910 0, +0x914 1)")
    o1, o2 = {}, {}
    m1, l1, p1 = link(connected=0, out=o1)
    m2, l2, p2 = link(connected=None, cpu=o1['c'], out=o2)
    want_u = [('mrec', 2, 3), ('create', CTX, 2, 3, 1)] + PL + [('free', RMIF)]
    check((m1, m2) == (0x2000, 0x2000) and l1 == l2 == want_u and not p1 + p2,
          f"W3 an unreachable peer mounted twice (one memory): 51 connects + 51 x delay(100) on BOTH mounts, the "
          f"default 0x2000 both times (the MK2: +0x900 cleared at each 0x3f3){'' if l2 == want_u else f' 2nd {l2[:6]}'}")
    o1, o2 = {}, {}
    m1, l1, p1 = link(connected=0, connect=[1], kinds=[0x83], out=o1)
    o1['c'].poke32(INFO + 0x8e0, 1)                   # (dbcl_Connect's success: info +0x8e0 = 1, the current remote)
    m2, l2, p2 = link(connected=None, cpu=o1['c'], kinds=[0x83], out=o2)
    check(m1 == m2 == 0x40000 and l1 == walk(kinds=[0x83], extra=[('connect', INFO), ('5578', 2, 0x77)]) and
          l2 == walk(kinds=[0x83], extra=[('5578', 2, 0x77)]) and not p1 + p2,
          f"W4 connected by the first mount: the second one walks at once, no connect, no delay {l2[:4]}")
    o1['c'].poke32(INFO + 0x8e0, 0)                   # (another player connected since: this one's flag dropped)
    m3, l3, p3 = link(connected=None, cpu=o1['c'], connect=[0, 1], kinds=[0x83])
    check(m3 == 0x40000 and l3 == walk(kinds=[0x83], extra=[('connect', INFO), ('delay', 100), ('connect', INFO),
                                                             ('5578', 2, 0x77)]) and not p3,
          f"W4b the connection dropped after a successful mount: the next mount polls again (no 'once') {l3[:5]}")
    bad = []
    for kw in (dict(connected=0), dict(connected=0, p=0x11), dict(connected=0, connect=[0, 0, 1], kinds=[0x83, 0xaa]),
               dict(kinds=[0x83, 0x84, 0x91, 0xaa]), dict(create=False), dict(err=1), dict(p=0x21), dict(flag=2),
               dict(root=0), dict(nxt_fail=-5, kinds=[0x83])):
        o = {}
        m, _, pb = link(out=o, **kw)
        want_st = [((REPLY + 0x30) & 0x1fffffff, 4, m)]
        if o['stores'] != want_st or pb:
            bad.append((kw, [(hex(a), n, hex(v)) for a, n, v in o['stores']][:4], pb))
    check(not bad, f"W5 cm_link stores nothing but the reply's +0x30 outside its stack frame (10 cases: no state kept "
                   f"between mounts){'' if not bad else ' ' + str(bad[:2])}")

    # W1 / W2 / W6: the MK2's OWN FUN_092a75a6 (the 0x3f3 -> 0x138c producer) run from the
    # MK2 image, several mounts on ONE memory, its calls stubbed except FUN_092bba88 (the reset, real code); the stub
    # dbcl_Connect FUN_0928fd2c returns true at once while info +0x8f8 == 1 (the current remote) and sets +0x8f8 on a
    # success, as the real one. This settles the case a plain trace cannot reach (a later mount with NO peer leave /
    # rejoin in between): a "once per join" MK2 would skip the poll there, the real one polls again. The per-mount
    # outcome (reply mask, number of 100 ms delays, walk or not) must equal cm_link's on the same sequence.
    M_F0, M_F1, M_CONNECT, M_DELAY, M_SETF, M_PBIT, M_WALK, M_RESET = (0x092a75a6, 0x092a7b74, 0x0928fd2c, 0x0958becc,
                                                                      0x0929c318, 0x0943f65e, 0x092a7344, 0x092bba88)
    MCTX2, MREPLY, MMSG, MINFO2, MMREC, MRMIF = 0x0c100000, 0x0c200000, 0x0c300000, 0x0c500000, 0x0c600000, 0x0c400000
    m_calls = set()                               # every call out of FUN_092a75a6: bsr, and jsr via a mov.l literal
    for a in range(M_F0, M_F1, 2):
        op = u16(mk2, a)
        if op >> 12 == 0xb:
            d = op & 0xfff
            m_calls.add(a + 4 + 2 * (d - 0x1000 if d & 0x800 else d))
        elif op >> 12 == 0xd and 0x09000000 <= u32(mk2, ((a + 4) & ~3) + 4 * (op & 0xff)) < 0x0a000000:
            m_calls.add(u32(mk2, ((a + 4) & ~3) + 4 * (op & 0xff)))
    M_STUBBED = {0x092cc438, 0x092bbd32, 0x092bbe64, 0x09295fd0, 0x0943f70e, 0x09382a9a, 0x0943ebdc, 0x09581c7a, 0x092a876c,
                 0x092a5bd8, 0x092a5716, 0x092a8fc6, M_CONNECT, M_DELAY, M_SETF, M_PBIT, M_WALK, 0x092bdf94}
    check(m_calls == M_STUBBED | {M_RESET, 0x092a6c74, 0x092a6f4c, 0x092a71c4, 0x092a7430},
          "W1 the MK2's FUN_092a75a6 calls: the 18 stubbed + FUN_092bba88 (+ 4 literal-pool words read as bsr)")

    def mk2_fresh():
        cc = CPU(bytearray(mk2)); cc.r = [0] * 16
        return cc

    def mk2_mount(cc, p=2, slot=3, flag=1, connect=()):
        """one 0x3f3 through the MK2's FUN_092a75a6 on cc's memory: (reply mask, delays, walked, +0x900 seen at each
        connect, code run outside FUN_092a75a6 / FUN_092bba88, setfilter calls)"""
        lg = []; cn = list(connect); gate = []

        def st(name, ret=0, n=0):
            return lambda x: (lg.append((name,) + tuple(x.r[4:4 + n])), x.r.__setitem__(0, ret & 0xffffffff))

        def s_connect(x):
            gate.append(x.peek32(x.r[4] + 0x900)); lg.append(('connect',))
            if x.peek32(x.r[4] + 0x8f8) == 1:
                x.r[0] = 1
                return
            v = cn.pop(0) if cn else 0
            if v > 0:
                x.poke32(x.r[4] + 0x8f8, 1)
            x.r[0] = v & 0xffffffff

        def s_walk(x):
            lg.append(('walk',)); x.poke32(x.peek32(x.r[15]), 0x40000); x.r[0] = 0
        cc.stubs.update({a: st(hex(a)) for a in M_STUBBED})
        cc.stubs.update({0x092cc438: st('slot', slot), 0x092bbd32: st('info', MINFO2), 0x092bbe64: st('create', MRMIF),
                         0x0943ebdc: st('mrec', MMREC), M_CONNECT: s_connect, M_DELAY: st('delay', 0, 1),
                         M_SETF: st('setfilter', 1), M_WALK: s_walk})
        cc.wb(MMREC + 0x7e, flag)
        cc.poke32(MMSG + 36, p); cc.poke32(MMSG + 40, slot); cc.poke32(MREPLY + 48, 0xdeadbeef)
        cc.trace = []; cc.steps = 0; cc.r[15] = SP
        cc.call(M_F0, [MCTX2, MREPLY, MMSG], max_steps=200_000)
        out = [a for a in cc.trace if not (M_F0 <= a < M_F1 or M_RESET <= a < M_RESET + 0x40)]
        return (cc.peek32(MREPLY + 48), lg.count(('delay', 100)), ('walk',) in lg, gate, out, lg.count(('setfilter',)),
                lg.count(('connect',)))

    def l_mount(**kw):
        m, lg, pb = link(**kw)
        return m, lg.count(('delay', 100)), any(e[0] == 'root' for e in lg), pb, lg.count(('connect', INFO))

    cm = mk2_fresh()
    r1, r2 = mk2_mount(cm), mk2_mount(cm)
    a1, a2 = l_mount(connected=0), l_mount(connected=0)
    check(all(r[:3] == (0x2000, 51, False) and r[6] == 51 and set(r[3]) == {0} and not r[4] for r in (r1, r2)) and
          [r[:3] for r in (r1, r2)] == [a[:3] for a in (a1, a2)] and a1[4] == a2[4] == 51 and not a1[3] + a2[3],
          f"W1 the MK2's own FUN_092a75a6, an unreachable peer mounted twice: 51 connects + 51 x delay(100) both times, "
          f"0x2000, no walk = cm_link's {[r[:3] for r in (r1, r2)]} / {[a[:3] for a in (a1, a2)]}")
    cm = mk2_fresh(); cm.poke32(MINFO2 + 0x900, 1)                       # (as if an earlier mount had polled with success)
    r = mk2_mount(cm)
    check(r[:3] == (0x2000, 51, False) and set(r[3]) == {0} and not r[4],
          f"W1b the MK2 with +0x900 = 1 left over and the peer not connected: the reset clears it, the gate sees 0, the "
          f"full poll {r[:3]}")
    cm = mk2_fresh()                              # W2: reachable -> still connected -> dropped (no leave) + unreachable
    rs = [mk2_mount(cm, connect=[1])]
    rs.append(mk2_mount(cm))
    after2 = cm.peek32(MINFO2 + 0x900)
    cm.poke32(MINFO2 + 0x8f8, 0)                  # (connecting to another player dropped this one: djcDropRemote)
    rs.append(mk2_mount(cm))
    o1 = {}
    ls_ = [l_mount(connected=0, connect=[1], kinds=[0x83], out=o1)]
    o1['c'].poke32(INFO + 0x8e0, 1)
    ls_.append(l_mount(connected=None, cpu=o1['c'], kinds=[0x83]))
    o1['c'].poke32(INFO + 0x8e0, 0)
    ls_.append(l_mount(connected=None, cpu=o1['c']))
    want = [(0x40000, 0, True), (0x40000, 0, True), (0x2000, 51, False)]
    check([r[:3] for r in rs] == want == [a[:3] for a in ls_] and after2 == 1 and
          all(set(r[3]) == {0} and not r[4] for r in rs) and [r[5] for r in rs] == [1, 1, 0] and not sum((a[3] for a in ls_), []),
          f"W2 the MK2's own FUN_092a75a6 on one memory: connected at the 1st mount -> walk; 2nd mount while still the "
          f"current remote -> walk, no delay; 3rd mount after the connection dropped (no leave between, +0x900 was 1): "
          f"the full poll again = cm_link's {[r[:3] for r in rs]} / {[a[:3] for a in ls_]} (MK2 SetFilterOnOff after each "
          f"successful poll: {[r[5] for r in rs]}, not ported)")
    bad = []
    for kw, kwl in ((dict(p=0x21), dict(p=0x21)), (dict(flag=2), dict(flag=2)), (dict(flag=0), dict(flag=0))):
        r, a = mk2_mount(mk2_fresh(), **kw), l_mount(connected=0, **kwl)
        if r[6] or a[4] or r[1] or a[1] or r[2] or a[2] or r[0] != a[0] or r[4]:
            bad.append((kw, r[:3], r[6], a[:3], a[4]))
    check(not bad, f"W6 player 0x21 / record +0x7e 2 / 0: no connect, no delay, no walk, the same mask on the MK2's "
                   f"FUN_092a75a6 and cm_link {bad[:2]}")

    # ------------------------------------------------------------------ T6: KIND_BIT = the MK2's FUN_092a7344
    MF = 0x092a7344
    M_CREATE, M_SORT, M_ROOT, M_LEFT, M_NEXT, M_FREE = 0x092bbe64, 0x092c35cc, 0x09292668, 0x09291f0e, 0x092920e4, 0x092bc01e


    def mk2_walk(kinds, create=True, root=1, left=1, nxt_fail=0):
        cc = CPU(bytearray(mk2)); ks = list(kinds)

        def nxt(x):
            if ks:
                x.poke32(x.r[5] + 8, ks.pop(0)); x.r[0] = 1
            else:
                x.r[0] = nxt_fail & 0xffffffff
        cc.stubs.update({M_CREATE: lambda x: x.r.__setitem__(0, RMIF if create else 0),
                         M_SORT: lambda x: x.r.__setitem__(0, MSORT),
                         M_ROOT: lambda x: x.r.__setitem__(0, root & 0xffffffff),
                         M_LEFT: lambda x: x.r.__setitem__(0, left & 0xffffffff), M_NEXT: nxt,
                         M_FREE: lambda x: x.r.__setitem__(0, 0)})
        MASKP = 0x0c700000
        cc.poke32(MASKP, 0x5a5a5a5a)
        cc.r[15] = SP; cc.poke32(SP, MASKP); cc.steps = 0
        cc.call(MF, [CTX, 2, 3], max_steps=100_000)
        return cc.peek32(MASKP)


    diff = []
    for k in range(256):
        a = mk2_walk([k])
        b, _, prob = link(kinds=[k])
        if a != b or prob:
            diff.append((hex(k), hex(a), hex(b), prob))
    check(not diff, f"T6 KIND_BIT = the MK2's own FUN_092a7344: one record of each kind 0..0xff, the same mask {diff[:4]}")
    rnd = random.Random(52)
    mix = [[rnd.randrange(0x78, 0xb0) for _ in range(rnd.randrange(1, 12))] for _ in range(40)]
    diff = [(ks, hex(mk2_walk(ks)), hex(link(kinds=ks)[0])) for ks in mix if mk2_walk(ks) != link(kinds=ks)[0]]
    check(not diff, f"T6 40 random record lists (kinds 0x78..0xaf): the same mask {diff[:2]}")
    for name, kw, kw7 in (('create 0', dict(create=False), dict(create=False)), ('root menu 0', dict(root=0), dict(root=0)),
                          ('left buffer 0', dict(left=0), dict(left=0)),
                          ('next record -1', dict(nxt_fail=-1), dict(nxt_fail=-1))):
        ks = [] if 'nxt_fail' in kw else [0x83]
        a, b = mk2_walk(ks, **kw), link(kinds=ks, **kw7)[0]
        check(a == b == 0, f"T6 the MK2's failure path {name}: mask 0 on both ({a:#x} / {b:#x})")

else:
    check('cm_link' not in syms and 'cm_peer' not in syms, "(own) no cm_peer / cm_link")
# ------------------------------------------------------------------ T7: the output's hooks and data
want = {0x08d7b5f4: syms['cm_own'], 0x08d7baf8: syms['cm_clr'], 0x08d7aa1c: syms['cm_clr']}
want.update({0x08d7a24c: syms['cm_peer'], 0x08b8294c: syms['cm_link']} if CATS == '1' else
            {0x08d7a24c: STATE_FN, 0x08b8294c: SEND})
loads = {0x08d7b48c: 0xd159, 0x08d7b4b6: 0xd14f, 0x08d7b95e: 0xd166, 0x08d7b98a: 0xd15b, 0x08d7a91c: 0xd23f,
         0x08d7a0e2: 0xd15a, 0x08d7a168: 0xda38, 0x08b8290e: 0xde0f}
check({a: u32(img, a) for a in want} == want and {a: u16(img, a) for a in loads} == loads and
      [[h[0], h[2]] for h in syms['CAT_HOOKS']] == [[a, v] for a, v in want.items() if v not in (STATE_FN, SEND)],
      f"T7 the slots {', '.join(f'{a:#x} -> {v:#x}' for a, v in want.items())}; their loads unchanged")
check([u32(img, KB + 4 * k) for k in range(43)] ==
      [{0x80: 0x100, 0x81: 0x100000, 0x82: 0x80000, 0x83: 0x40000, 0x84: 0x10000, 0x85: 0x800, 0x86: 0x10, 0x87: 2,
        0x88: 8, 0x89: 0x40, 0x8a: 0x20, 0x8b: 0x20000, 0x8e: 0x400, 0x90: 0x2000, 0x91: 0x4000, 0x92: 4, 0x93: 0x1000,
        0x94: 0x200, 0x95: 0x8000, 0x98: 0x80, 0xaa: 1}.get(0x80 + k, 0) for k in range(43)] and
      img[MT - B:MT - B + 0x45 * 24] == bytes(0x45 * 24) and syms['CATEND'] == MT + 0x45 * 24 <= B + len(img),
      f"T7 KIND_BIT[0x80..0xaa] (the MK2's 21 bits) and MASKTAB ({0x45 * 24} B at {MT:#x}) zero in the image")
print("RESULT:", "CATMASK OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
