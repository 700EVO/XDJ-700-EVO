"""verify_link_sep.py: the LINK colour fetch of a LINK_SEPMSG=1 build on the SH-4 interpreter --
the XDJ-1000MK2's separate waveform-task messages (build_link.py, the LINK_SEPMSG=1 block; layout linklayout.py).  verify_link.py runs it
for such an image (its own suite stays the LINK_SEPMSG=0 one).

The patched app's own bytes run; the firmware's services are stubbed (dbserver primitives, mailboxes, connection picks,
lock / set_flg).  The scenarios of the one-list fetch test (reply parsing bounded by the reply length,
the XDJ-1000MK2's tag checks, each tag on its own, a reply freed once, nothing past a copy written, the wrapper's bails,
FPSCR PR/SZ clear at every call, MACL kept) run on the separate-message path: PWV5 / PWV7 through db_pre -> h433 (the 0x433
detail message), PWV4 / PWV6 through ov_rel (the deck's 0x4b3).  Checked on top:
  db_pre   routing: only a 0x433 from the waveform task's reply box with mode 3 / 4 is served (reply alloc / init / h433 /
           send, return 0); everything else reaches the stock dispatcher with r4 and PR untouched and nothing allocated
  h433     both connection branches (state 0x28 -> FUN_08b908a6(ctx, player, slotmap), else FUN_08b90820(ctx, &key,
           slotmap)), every bail (type, id -1, no connection, ctx+8, id 0, conn, not ready), CLAIM before the first request
           (state 0, owner, mode, entries zero, MYGEN + 1), one PUBLISH (state 4, MYGEN + 2 in all) on every path, one
           release exactly when a connection was taken, the reply fields, the O group untouched
  ov_rel   the PR / deck-buffer / CD gates, srccol's mode (own byte, LINK entry + magic), PWV6 only in mode 4, the D group
           untouched, r4 and r8..r14 as the stock release expects them
  cc_wrap  the call-site gate, DDEC, wanted from TRKCOLP, cancel, the held test, the post's arguments, one post, one wait, one
           release of the reply, SETTLED on every no-fetch path, the stock cache check with r4 / PR as the stock call's
  wf_retrig the watcher: preconditions, debounce, the lock order, both key slots / flags, MYGEN on a detail request, every
           register / PR / FPSCR kept
  findtag  the group truth table (routing, owner, claimed = pending, published, the outstanding-retrigger pending rule)
  model    two interpreter tasks sharing memory (the waveform task's cc_wrap and the DbCli task's db_pre) for whole loads, and
           link_flow_model.py's message-order model against the MK2's
  mutants  --mutate: planted faults, each must fail a check
Rules with their own mutants (M3..M6): M3 the watcher's in-lock re-tests (the record (key, value) fired by the other
caller in the window; the key slot still holding the key -- a stock load writes it under the same lock), M4 cc_wrap's MK2
order (held = the colour cache check before cancel; cancelled and not held -> no stock cache check, r0 = 0), M5 the reply
id 0x13b8 (another id released, settled), M6 a cancel writes DREQ = (key, wanted | SETTLED) (end to end: no spare 0x1000
run from the watcher).
usage: verify_link_sep.py <patched app> [--mutate]   (normally through verify_link.py)"""
import sys, os, struct, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL, EmuError
import linklayout as LL

B = 0x08000000
LE = LL.LE
PWV7, PWV6, PWV5, PWV4 = LL.PWV7, LL.PWV6, LL.PWV5, LL.PWV4
EXT2, EXT = 0x00584532, 0x00545845
# the tag slots and caps: linklayout.layout() for the image's own layout (scenarios() sets LAY from the
# image's PWV7 fetch job: LINK_C1 = PWV7 in the PWV5 slot RGBBUF with cap 0xbc000, PWV6 at 0x095fc000)
LAY = LL.layout(False, True, 0x09200000)
ENTRY = {PWV7: LL.E_PWV7, PWV6: LL.E_PWV6, PWV5: LL.E_PWV5, PWV4: LL.E_PWV4}
TEXT = {PWV7: EXT2, PWV6: EXT2, PWV5: EXT, PWV4: EXT}
GROUP_D, GROUP_O = (PWV7, PWV5), (PWV6, PWV4)
PRSZ = 0x00180000
MACL0 = 0x2468ace1
GEN0 = 41
SENT = {i: 0x5e000000 + 0x111 * i for i in range(1, 15)}
GUARD = 0x40
# firmware addresses (build_link.py asserts every one of them against the stock code)
DISP, DBCTX, R_ALLOC, R_INIT, R_SEND = 0x08b90d64, 0x09815c08, 0x08b7aaba, 0x08b92320, 0x08b923bc
MBX, WBOX, POST, RCV, RELMPF = 0x09813c00, 0x0a8bcd74, 0x08d8ff54, 0x08cfbd5a, 0x08cfbeac
CSTATE, SLOTMAP, CONN28, CONNGET, CREL = 0x08b9dc36, 0x08b9dbb0, 0x08b908a6, 0x08b90820, 0x08b90946
CANCEL, FA48C, DECKBUF, BROWSEBUF = 0x08cf9d10, 0x08cfa48c, 0x0ba29f40, 0x0ba348ec
P_DBLOOP, P_REL, P_CACHE, PUSH_SITE = 0x08b7ab58, 0x08b9da44, 0x08d8f024, 0x08d8f7a2
PR_OV, PR_C1, PR_C2, PR_LOOP = 0x08b9d9f8, 0x08d8ee88, 0x08d8eef6, 0x08b7aa76
F_FREE = 0x08c54d72
DEVSET_COLOR, OWNS, DEV, PT, MAGIC = 0x0a8be93a, 0x0a8be54c, 0x0a8be6a8, 0x0a8d0150, 0x12345678
WBOXV, MBXV = 0x0c55aa00, 0x0c55bb00          # the mailbox ids behind *WBOX / *MBX
CTXDB = 0x0c100000                            # *0x09815c08: the DbCli context (its +0x6c34: the connection state word)
CTX, CONN = 0x0c180000, 0x0c200000             # the connection's context (FUN_08b90820's result) and *ctx
FLGV = 0x0c77ee00                             # *0x0a8bcdc0: the waveform task's flag id

total = fails = 0
QUIET = False
STEPS = 9_000_000                             # run_db's step limit ( the 60:00 cases raise it)
C2STATE = False                               # --c2: the image as c2_init leaves it (linklayout.c2_state_image)
FAILS = []


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        FAILS.append(msg)
        if not QUIET:
            print("  FAIL:", msg)


def tag(fourcc, hdr, ebytes, n, seed):
    rnd = random.Random(seed)
    body = bytes(rnd.randrange(256) for _ in range(ebytes * n))
    head = fourcc.encode() + struct.pack('>III', hdr, hdr + len(body), ebytes) + struct.pack('>I', n)
    if hdr == 0x18:
        head += struct.pack('>I', 0x00960000)
    return head + body


TAGS = {PWV5: tag('PWV5', 0x18, 2, 1500, 5), PWV4: tag('PWV4', 0x18, 6, 1200, 4),
        PWV7: tag('PWV7', 0x18, 3, 1500, 7), PWV6: tag('PWV6', 0x14, 3, 1200, 6)}


def mk_tag(fourcc, hdr, eb_field, n, tlen=None, seed=3, eb_data=None):
    rnd = random.Random(seed)
    body = bytes(rnd.randrange(256) for _ in range((eb_data or eb_field) * n))
    tl = hdr + len(body) if tlen is None else tlen
    head = fourcc.encode() + struct.pack('>III', hdr, tl, eb_field) + struct.pack('>I', n)
    head += bytes(max(0, hdr - len(head)))
    return head[:max(hdr, 20)] + body


class Reply:
    def __init__(self, mem, rlen):
        self.mem, self.rlen = mem, rlen


# ================================================================================================ the rig
class Rig:
    """one CPU with the stubs; the tag server plays the source's dbserver for the 0x2c04 requests"""

    def __init__(self, img, serve=TAGS, prefix=4, swap=False, ready=1, send_rc=0, alloc_ok=True, ctx8=1, conn=CONN,
                 cstate=0x10, conn_ok=True, srv_link=None):
        self.img = img
        self.serve, self.prefix, self.swap, self.ready, self.send_rc, self.alloc_ok = serve, prefix, swap, ready, send_rc, alloc_ok
        c = self.c = CPU(bytearray(img))
        self.heap = 0x0c400000
        self.log = {k: [] for k in ('ready', 'alloc', 'build', 'send', 'wait', 'free', 'fp', 'disp', 'ralloc', 'rinit',
                                    'rsend', 'cstate', 'slotmap', 'conn28', 'connget', 'crel', 'cancel', 'post', 'rcv',
                                    'relmpf', 'fa48c', 'lock', 'unlock', 'setflg')}
        self.objs, self.replies, self.past, self.overread, self.running = [], [], [], [], False
        self.during = None
        self.conn_ok, self.cstate = conn_ok, cstate
        self.lock_ret, self.on_lock = 0, None
        self.cancel_ret, self.post_ret, self.rcv_ret, self.reply_blk = 0, 1, 0, 0x0c600000
        rb0 = c.rb

        def rb(a):
            if self.running:
                p = a & 0x1fffffff
                for lo, hi in self.past:
                    if lo <= p < hi:
                        self.overread.append(p)
                        break
            return rb0(a)
        c.rb = rb
        c.poke32(LL.MYGEN, GEN0)
        c.poke32(DBCTX, CTXDB)
        c.poke32(CTXDB + 0x6c34, 0x7777)
        c.poke32(WBOX, WBOXV); c.poke32(MBX, MBXV); c.poke32(LL.WF_FLG, FLGV)
        c.poke32(CTX, conn); c.poke32(CTX + 8, ctx8)
        S = lambda a, f: c.stubs.__setitem__(a & 0x1fffffff, f)
        F = lambda a: struct.unpack_from('<I', img, a - B)[0]
        self.F_READY, self.F_ALLOC, self.F_BUILD, self.F_SEND, self.F_WAIT = (F(a) for a in (0x08b77828, 0x08b77830, 0x08b77834,
                                                                                             0x08b77838, 0x08b7783c))
        S(self.F_READY, self.s_ready); S(self.F_ALLOC, self.s_alloc); S(self.F_BUILD, self.s_build)
        S(self.F_SEND, self.s_send); S(self.F_WAIT, self.s_wait); S(F_FREE, self.s_free)
        S(DISP, self.s_disp); S(R_ALLOC, self.s_ralloc); S(R_INIT, self.s_rinit); S(R_SEND, self.s_rsend)
        S(CSTATE, self.s_cstate); S(SLOTMAP, self.s_slotmap); S(CONN28, self.s_conn28); S(CONNGET, self.s_connget)
        S(CREL, self.s_crel); S(CANCEL, self.s_cancel); S(POST, self.s_post); S(RCV, self.s_rcv); S(RELMPF, self.s_relmpf)
        S(FA48C, self.s_fa48c); S(LL.F_LOCK, self.s_lock); S(LL.F_UNLOCK, self.s_unlock); S(LL.F_SETFLG, self.s_setflg)
        for i, v in SENT.items():
            c.r[i] = v
        c.r[15] = 0x0fff0000
        c.macl = MACL0
        c.fpscr = PRSZ | 0x00040001
        self.fp0 = c.fpscr

    def malloc(self, n):
        a = self.heap
        self.heap = (self.heap + n + 0x40) & ~0xf
        return a

    def snap(self):
        c = self.c
        return dict(dstate=c.peek32(LL.D_STATE), down=(c.peek32(LL.D_OWNER), c.peek32(LL.D_OWNER + 4)),
                    dmode=c.peek32(LL.D_MODE), ostate=c.peek32(LL.O_STATE),
                    oown=(c.peek32(LL.O_OWNER), c.peek32(LL.O_OWNER + 4)), omode=c.peek32(LL.O_MODE),
                    gen=c.peek32(LL.MYGEN), ent={t: tuple(c.peek32(ENTRY[t] + 4 * k) for k in range(4)) for t in ENTRY})

    def fp(self, who):
        self.log['fp'].append((who, self.c.fpscr & PRSZ))
        if self.during is None and who in ('ready', 'alloc'):
            self.during = self.snap()

    # -- dbserver primitives (as verify_link.py's)
    def s_ready(self, c):
        self.fp('ready'); self.log['ready'].append(c.r[4]); c.r[0] = self.ready

    def s_alloc(self, c):
        self.fp('alloc'); self.log['alloc'].append(c.r[4])
        if not self.alloc_ok:
            c.r[0] = 0
            return
        o = self.malloc(0x48)
        for k in range(0, 0x48, 4):
            c.poke32(o + k, 0)
        self.objs.append(o); c.r[0] = o

    def s_build(self, c):
        self.fp('build'); self.log['build'].append((c.r[4], c.r[5], c.r[6], c.r[7], c.peek32(c.r[15])))
        c.poke32(c.r[5] + 4, c.r[6] & 0xffff); c.r[0] = 0xc0

    def s_send(self, c):
        self.fp('send'); o = c.r[5]
        self.log['send'].append((c.r[4], o, c.peek32(o + 0x18), c.peek32(o + 0x1c), c.peek32(o + 0x20)))
        c.r[0] = self.send_rc

    def s_wait(self, c):
        self.fp('wait'); o = c.r[4]
        sp_out = c.peek32(c.r[15])
        self.log['wait'].append((o, c.r[5], c.r[6], c.r[7], sp_out))
        t, e = c.peek32(o + 0x1c), c.peek32(o + 0x20)
        blob = self.serve.get(t)
        if blob is not None and TEXT[t] == e:
            if isinstance(blob, Reply):
                data, rlen = blob.mem, blob.rlen
            else:
                data = bytes(range(self.prefix)) + blob
                rlen = len(data)
            buf = self.malloc(len(data) + GUARD)
            for i, b in enumerate(data + b'\xee' * GUARD):
                c.wb(buf + i, b)
            self.replies.append(buf)
            self.past.append((buf + rlen, buf + len(data) + GUARD))
            lenp, bufp = (sp_out, c.r[7]) if self.swap else (c.r[7], sp_out)
            c.poke32(lenp, rlen); c.poke32(bufp, buf)
        c.r[0] = 0

    def s_free(self, c):
        self.fp('free'); self.log['free'].append(c.r[4])

    # -- DbCli
    def s_disp(self, c):
        self.log['disp'].append((c.r[4], c.pr)); c.r[0] = 0x55

    def s_ralloc(self, c):
        self.fp('ralloc'); self.log['ralloc'].append(1)
        if self.reply_blk is None:
            c.r[0] = 0
            return
        for k in range(0, 0x70, 4):
            c.poke32(self.reply_blk + k, 0)
        c.r[0] = self.reply_blk

    def s_rinit(self, c):
        self.fp('rinit'); self.log['rinit'].append((c.r[4], c.r[5]))
        c.poke32(c.r[4] + 8, c.peek32(c.r[5] + 8))           # FUN_08b91f5c(0x433) = 0x433 (no case)
        c.poke32(c.r[4] + 0x18, 0x09813bf8)

    def s_rsend(self, c):
        self.fp('rsend')
        r = c.r[4]
        self.log['rsend'].append((r, c.r[5], [c.peek32(r + k) for k in (8, 0x24, 0x28, 0x2c, 0x30)]))

    def s_cstate(self, c):
        self.fp('cstate'); self.log['cstate'].append(c.r[4]); c.r[0] = self.cstate

    def s_slotmap(self, c):
        self.fp('slotmap'); self.log['slotmap'].append(c.r[4] & 0xffffffff); c.r[0] = 0x100 + (c.r[4] & 0xff)

    def s_conn28(self, c):
        self.fp('conn28'); self.log['conn28'].append((c.r[4], c.r[5], c.r[6])); c.r[0] = CTX if self.conn_ok else 0

    def s_connget(self, c):
        self.fp('connget')
        self.log['connget'].append((c.r[4], c.r[5], c.r[6], c.peek32(c.r[5]), c.peek32(c.r[5] + 4)))
        c.r[0] = CTX if self.conn_ok else 0

    def s_crel(self, c):
        self.fp('crel')
        self.log['crel'].append(dict(r4=c.r[4], r=list(c.r), pr=c.pr, fpscr=c.fpscr, snap=self.snap()))

    # -- waveform task
    def s_cancel(self, c):
        self.fp('cancel'); self.log['cancel'].append(1); c.r[0] = self.cancel_ret

    def s_post(self, c):
        self.fp('post')
        sp = c.r[15]
        self.log['post'].append((c.r[4], c.r[5], c.r[6], c.r[7], [c.peek32(sp + 4 * k) for k in range(10)]))
        c.r[0] = self.post_ret
        if self.on_post:
            self.on_post(c)

    on_post = None

    def s_rcv(self, c):
        self.fp('rcv'); self.log['rcv'].append((c.r[4], c.r[5]))
        if self.rcv_ret == 0:
            blk = self.rcv_blk if hasattr(self, 'rcv_blk') else 0x0c610000
            c.poke32(c.r[5], blk)
        c.r[0] = self.rcv_ret

    def s_relmpf(self, c):
        self.fp('relmpf'); self.log['relmpf'].append((c.r[4], c.r[5]))

    def s_fa48c(self, c):
        self.fp('fa48c'); self.log['fa48c'].append(dict(r4=c.r[4], pr=c.pr, r=list(c.r), snap=self.snap())); c.r[0] = 7

    # -- watcher
    def s_lock(self, c):
        self.fp('lock'); self.log['lock'].append(1)
        if self.on_lock:
            self.on_lock(c)
        c.r[0] = self.lock_ret

    def s_unlock(self, c):
        self.fp('unlock'); self.log['unlock'].append(c.r[4])

    def s_setflg(self, c):
        self.fp('setflg')
        self.log['setflg'].append((c.r[4], c.r[5], c.peek32(LL.KEY_DET), c.peek32(LL.KEY_DET + 4), c.peek32(LL.KEY_OV),
                                   c.peek32(LL.KEY_OV + 4), len(self.log['lock']), len(self.log['unlock'])))
        c.r[0] = 0


def lbl(img):
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    return dict(db_pre=u32(P_DBLOOP), ov_rel=u32(P_REL), cc_wrap=u32(P_CACHE), srccol=u32(LL.SRCCOL_PTR),
                wf_body=u32(LL.WF_PTR))


# ================================================================================================ static
def static(img):
    u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    L = lbl(img)
    fc = L['db_pre'] & ~0xfff
    check(u32(LL.LCAVE) == LL.LNK2 and LL.LCAVE < L['srccol'] < 0x080fe900 and LL.LCAVE < L['wf_body'] < 0x080fe900,
          "low cave header: LNK2, srccol and the watcher inside the LINK reserve")
    check(all(fc <= L[k] < fc + 0x1000 for k in ('db_pre', 'ov_rel', 'cc_wrap')) and fc >= 0x091bd788,
          f"the three pool hooks point into one far page {fc:#x} after the stock image")
    check(u16(PUSH_SITE) == 0x2fd6, "0x08d8f7a2: mov.l r13,@-r15 (msg+0x2c = the destination buffer)")
    check([u16(0x08b75a30 + 2 * i) for i in range(6)] == [0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6],
          "the 0x2b04 wrapper FUN_08b75a30 is stock again (the cue request no longer fetches colour)")
    check(u32(0x08d8df78) == 0x08d8f5ee and u32(0x08da853c) == 0x08d8f5ee, "both 0x4b3 posts reach the stock FUN_08d8f5ee")
    check(u16(LL.WF_RETRIG) >> 8 == 0xd0 and u32(((LL.WF_RETRIG + 4) & ~3) + 4 * (u16(LL.WF_RETRIG) & 0xff)) == LL.WF_PTR,
          "wf_retrig entry (overview cave) reads the watcher pointer")
    ov = [a for a in range(0x080fd004, 0x080fdf00, 4) if u32(a) == LL.WF_RETRIG]
    check(len(ov) == 1, f"ov_wrap calls wf_retrig (one literal in the overview cave: {[hex(a) for a in ov]})")
    lk = [a for a in range(LL.LCAVE, 0x080fe900, 4) if u32(a) == LL.WF_RETRIG]
    check(len(lk) == 1, f"the sync calls wf_retrig (one literal in the LINK low cave: {[hex(a) for a in lk]})")
    FOPEN_STOCK = bytes.fromhex('d62fe62f224fbe933c3f736dbdd7')
    check(img[0x08c544a4 - B:0x08c544b2 - B] == FOPEN_STOCK, "fopen helper 0x08c544a4 stock (the LINK-serving hang rule)")
    # no hook in the LINK server's cue cache: the server functions and FUN_08b79aec stay stock at their entries
    check(u16(0x08b79aec) == 0x2f86 and u32(0x08b79c4c) == 0x08b75a30, "the 0x3ff cue request FUN_08b79aec stock")


# ================================================================================================ h433 (through db_pre)
KEY0 = 0x00010302            # player 2, USB, rekordbox track
RID = 0x1234


def msg433(c, mode=3, box=WBOXV, key0=KEY0, rid=RID, mid=0x433, at=0x0c300000):
    for k in range(0, 0x70, 4):
        c.poke32(at + k, 0)
    c.poke32(at + 8, mid); c.poke32(at + 0x14, box); c.poke32(at + 0x24, key0); c.poke32(at + 0x28, rid)
    c.poke32(at + 0x2c, mode); c.poke32(at + 4, 0xa80cde98)
    return at


def preset_other(c):
    """the O group / D group as another load left them: sentinel values that the other message must not touch"""
    vals = {}
    for t in ENTRY:
        for k in range(4):
            vals[ENTRY[t] + 4 * k] = 0x0dd00000 + (ENTRY[t] - LL.MYLIST) * 16 + k
    for a, v in vals.items():
        c.poke32(a, v)
    for a, v in ((LL.D_STATE, 4), (LL.D_OWNER, 0x77), (LL.D_OWNER + 4, 0x00010300), (LL.D_MODE, 3),
                 (LL.O_STATE, 4), (LL.O_OWNER, 0x66), (LL.O_OWNER + 4, 0x00010300), (LL.O_MODE, 1)):
        c.poke32(a, v)


def run_db(rig, msg):
    c = rig.c
    rig.running = True
    try:
        r0 = c.call(lbl(rig.img)['db_pre'], args=(msg,), max_steps=STEPS, pr=PR_LOOP)
    finally:
        rig.running = False
    return r0


def wire(rig):
    return [(t, e) for (_, _, _, t, e) in rig.log['send']]


def common_fetch(rig, name):
    """the fetch mechanics every 0x2c04 request must keep (verify_link.py's requests_ok, on the separate-message path)"""
    for k, (cx, ob, ty, menu, st) in enumerate(rig.log['build']):
        check((cx, ty, menu, st) == (CTX, 0x2c04, 1, 0), f"{name}: build {k} args {cx:#x},{ty:#x},{menu},{st}")
        check(ob == rig.objs[k], f"{name}: build {k} object")
    for k, (cn, ob, rid, t, e) in enumerate(rig.log['send']):
        check(cn == CONN and ob == rig.objs[k] and rid == RID, f"{name}: send {k} conn/obj/id")
    for k, (ob, rt, scr, p7, psp) in enumerate(rig.log['wait']):
        check(ob == rig.objs[k] and rt == 0x4f02, f"{name}: wait {k} obj/resp {rt:#x}")
        check(len({scr, p7, psp}) == 3, f"{name}: wait {k} scratch/out pointers overlap")
    check(all(a == 0x48 for a in rig.log['alloc']), f"{name}: alloc sizes {rig.log['alloc']}")
    check(sorted(rig.log['free']) == sorted(rig.replies), f"{name}: freed {rig.log['free']} != replies {rig.replies}")
    check(not set(rig.log['free']) & set(rig.objs), f"{name}: freed a request object")
    check(not rig.overread, f"{name}: read {len(rig.overread)} reply bytes past the reported length")
    fp = [w for w, v in rig.log['fp'] if v and not (w == 'crel' and getattr(rig, 'ovrel', False))]
    check(not fp, f"{name}: FPSCR PR/SZ set at a call: {fp}")
    check(rig.c.macl == MACL0, f"{name}: MACL {rig.c.macl:#x} not kept")


def buf_of(t, rgbbuf, buf2ex):
    """the tag's slot in this image's layout (rgbbuf / buf2ex: the slots scenarios() found; LAY was made from them)"""
    assert LAY[PWV5][0] == rgbbuf and (LAY['C1'] or LAY[PWV7][0] == buf2ex)
    return LAY[t][0]


def copies(rig, name, group, served, rgbbuf, buf2ex, other_untouched=True):
    """the group's entries / copies: served = {tag: bytes} the copied tags (others zero entries)"""
    c = rig.c
    want_spans = []
    for t in group:
        ent = tuple(c.peek32(ENTRY[t] + 4 * k) for k in range(4))
        if t in served:
            n = min(len(served[t]), LAY[t][1])
            dst = buf_of(t, rgbbuf, buf2ex)
            want_spans.append((dst, dst + n))
            check(ent == (0, t, n, dst), f"{name}: entry {t:#x} = {[hex(v) for v in ent]} (want 0, tag, {n:#x}, {dst:#x})")
            got = bytes(c.rb(dst + i) for i in range(n))
            check(got == served[t][:n], f"{name}: copy of {t:#x} differs")
        else:
            check(ent == (0, 0, 0, 0), f"{name}: entry {t:#x} should be empty: {[hex(v) for v in ent]}")
    bufs = [(LAY[t][0], LAY[t][0] + LAY[t][1]) for t in (PWV5, PWV4, PWV7, PWV6)]   # every slot's whole cap
    if LAY['C1']:
        bufs.append((LL.BUF2EX, LL.PWV6_SLOT))   # s04's ROOM7 (the PWV7 slot of the one-list layout): no LINK write at all
    if LAY.get('C2'):
        bufs.append((LAY['RGBBUF_C1'], LAY['RGBBUF_C1'] + LL.CAP5))   # C2: the C1 slot gets no LINK write
    stray = [a for a, n, _ in c.writes if any(lo <= a < hi for lo, hi in bufs) and
             not any(lo <= a and a + n <= hi for lo, hi in want_spans)]
    check(not stray, f"{name}: {len(stray)} bytes written into the tag buffers outside the copies")
    if other_untouched:
        other = GROUP_O if group == GROUP_D else GROUP_D
        for t in other:
            ent = tuple(c.peek32(ENTRY[t] + 4 * k) for k in range(4))
            check(ent == tuple(0x0dd00000 + (ENTRY[t] - LL.MYLIST) * 16 + k for k in range(4)),
                  f"{name}: the other group's entry {t:#x} touched")


def h433_case(img, name, mode=3, serve=TAGS, want_wire=None, want_copied=None, want_bits=None, kw=None, key0=KEY0,
              rid=RID, conn_expected=True, release_expected=True, bufs=None):
    rig = Rig(img, serve=serve, **(kw or {}))
    c = rig.c
    preset_other(c)
    m = msg433(c, mode=mode, key0=key0, rid=rid)
    regs0 = list(c.r)
    r0 = run_db(rig, m)
    s = rig.snap()
    rgbbuf, buf2ex = bufs
    check(r0 == 0 and rig.log['disp'] == [] and rig.log['ralloc'] == [1] and rig.log['rinit'] == [(0x0c600000, m)],
          f"{name}: db_pre served it (alloc + init once, no dispatcher, r0 0)")
    check(all(c.r[i] == regs0[i] for i in range(8, 16)) and c.pr == PR_LOOP, f"{name}: r8..r15 / PR kept for the DbCli loop")
    if want_wire is not None:
        check(wire(rig) == want_wire, f"{name}: requests {[(hex(t), hex(e)) for t, e in wire(rig)]} != {[(hex(t), hex(e)) for t, e in want_wire]}")
    common_fetch(rig, name)
    # claim before the first request; published after; MYGEN +2; the owner / mode
    if rig.during is not None:
        d = rig.during
        check(d['dstate'] == 0 and d['down'] == (rid, key0 & 0x00ffffff) and d['dmode'] == mode and d['gen'] == GEN0 + 1 and
              d['ent'][PWV7] == (0, 0, 0, 0) and d['ent'][PWV5] == (0, 0, 0, 0),
              f"{name}: CLAIM before the first request (state 0, owner, mode, entries zero, MYGEN + 1): {d['dstate']}, "
              f"{d['down']}, {d['dmode']}, {d['gen']}")
    check(s['dstate'] == 4 and s['down'] == (rid, key0 & 0x00ffffff) and s['dmode'] == mode and s['gen'] == GEN0 + 2,
          f"{name}: published (state 4, owner, mode, MYGEN + 2): {s['dstate']}, {s['down']}, {s['dmode']}, {s['gen']}")
    check(s['ostate'] == 4 and s['oown'] == (0x66, 0x00010300) and s['omode'] == 1, f"{name}: the O group untouched")
    if want_copied is not None:
        copies(rig, name, GROUP_D, want_copied, rgbbuf, buf2ex)
    # connection / release / reply
    nconn = len(rig.log['conn28']) + len(rig.log['connget'])
    check(nconn == (1 if conn_expected else 0), f"{name}: {nconn} connection picks (want {1 if conn_expected else 0})")
    check(len(rig.log['crel']) == (1 if release_expected else 0) and all(e['r4'] == CTX for e in rig.log['crel']),
          f"{name}: release {[hex(e['r4']) for e in rig.log['crel']]} (want {'one, the context' if release_expected else 'none'})")
    rs = rig.log['rsend']
    check(len(rs) == 1 and rs[0][0] == 0x0c600000 and rs[0][1] == m, f"{name}: one reply sent (reply, request)")
    if rs and want_bits is not None:
        check(rs[0][2] == [0x13b8, key0, rid, want_bits, mode], f"{name}: reply fields {[hex(v) for v in rs[0][2]]} "
              f"(want 0x13b8, key, bits {want_bits}, mode {mode})")
    return rig


def suite_h433(img, bufs):
    print("h433 (0x433 through db_pre)")
    D5, D7 = [(PWV5, EXT)], [(PWV7, EXT2)]
    for name, kw in (("full", {}), ("odd offset", dict(prefix=11)), ("outputs swapped", dict(swap=True))):
        h433_case(img, f"RGB {name}", 3, want_wire=D5, want_copied={PWV5: TAGS[PWV5]}, want_bits=1, kw=kw, bufs=bufs)
        h433_case(img, f"3Band {name}", 4, want_wire=D7, want_copied={PWV7: TAGS[PWV7]}, want_bits=4, kw=kw, bufs=bufs)
    # 3Band -> RGB: PWV7 missing / broken -> PWV5; neither -> none ('try blue')
    s = dict(TAGS); del s[PWV7]
    h433_case(img, "3Band source without PWV7: PWV5", 4, serve=s, want_wire=D7 + D5, want_copied={PWV5: TAGS[PWV5]},
              want_bits=1, bufs=bufs)
    s = dict(TAGS); s[PWV7] = mk_tag('PWV7', 0x18, 2, 1500)
    h433_case(img, "3Band, PWV7 broken (entry bytes 2): PWV5", 4, serve=s, want_wire=D7 + D5,
              want_copied={PWV5: TAGS[PWV5]}, want_bits=1, bufs=bufs)
    h433_case(img, "3Band, nothing: published empty", 4, serve={}, want_wire=D7 + D5, want_copied={}, want_bits=0, bufs=bufs)
    h433_case(img, "RGB, nothing: published empty", 3, serve={}, want_wire=D5, want_copied={}, want_bits=0, bufs=bufs)
    # the link fails (F_SEND / F_ALLOC): no PWV5 fallback asked
    r = h433_case(img, "3Band, send fails: no fallback", 4, kw=dict(send_rc=1), want_wire=D7, want_copied={}, want_bits=0,
                  bufs=bufs)
    check(r.log['wait'] == [] and r.log['free'] == [], "3Band, send fails: no wait, no free")
    r = h433_case(img, "3Band, alloc fails: no fallback", 4, kw=dict(alloc_ok=False), want_wire=[], want_copied={},
                  want_bits=0, bufs=bufs)
    check(len(r.log['alloc']) == 1 and r.log['build'] == [], "3Band, alloc fails: one alloc, nothing built")
    # connection branches
    r = h433_case(img, "connection state 0x28", 3, kw=dict(cstate=0x28), want_wire=D5, want_copied={PWV5: TAGS[PWV5]},
                  want_bits=1, bufs=bufs)
    check(r.log['cstate'] == [0x7777] and r.log['conn28'] == [(CTXDB, 2, 0x103)] and r.log['connget'] == [] and
          r.log['slotmap'] == [3], f"state 0x28: FUN_08b908a6(ctx, player 2, slotmap(3)) {r.log['conn28']} {r.log['slotmap']}")
    r = h433_case(img, "connection state other", 3, kw=dict(cstate=0x29), want_wire=D5, want_copied={PWV5: TAGS[PWV5]},
                  want_bits=1, bufs=bufs)
    cg = r.log['connget']
    check(len(cg) == 1 and cg[0][0] == CTXDB and cg[0][2] == 0x103 and cg[0][3:] == (KEY0, RID),
          f"other state: FUN_08b90820(ctx, &key {{word 0, id}}, slotmap(3)) {cg}")
    # bails
    h433_case(img, "not a rekordbox track (type 2)", 3, key0=0x00020302, want_wire=[], want_copied={}, want_bits=0,
              conn_expected=False, release_expected=False, bufs=bufs)
    h433_case(img, "id -1", 3, rid=0xffffffff, want_wire=[], want_copied={}, want_bits=0, conn_expected=False,
              release_expected=False, bufs=bufs)
    h433_case(img, "no connection", 3, kw=dict(conn_ok=False), want_wire=[], want_copied={}, want_bits=0,
              release_expected=False, bufs=bufs)
    for name, kw in (("ctx+8 zero", dict(ctx8=0)), ("no conn word", dict(conn=0)), ("link not ready", dict(ready=0))):
        r = h433_case(img, f"bail: {name}", 4, kw=kw, want_wire=[], want_copied={}, want_bits=0, bufs=bufs)
        check((name == "link not ready") == bool(r.log['ready']), f"bail {name}: ready calls {r.log['ready']}")
    h433_case(img, "id 0", 3, rid=0, want_wire=[], want_copied={}, want_bits=0, bufs=bufs)
    # (the MK2 tag checks on the D tags)
    PFX = bytes(range(4))
    t5, t7 = TAGS[PWV5], TAGS[PWV7]
    t7_short = t7[:8] + struct.pack('>I', 8) + t7[12:]
    for name, tg, blob, ok in (
            ("PWV5 truncated, outputs swapped", PWV5, Reply(PFX + t5, 4 + 1001), False),
            ("PWV7 one byte short", PWV7, Reply(PFX + t7, 4 + len(t7) - 1), False),
            ("PWV7 exactly fills the reply", PWV7, Reply(PFX + t7, 4 + len(t7)), True),
            ("PWV5 reply of 11 bytes", PWV5, Reply(PFX + t5, 11), False),
            ("PWV7 reply of 0 bytes", PWV7, Reply(PFX + t7, 0), False),
            ("PWV7 tag length 8", PWV7, t7_short, False),
            ("PWV5 at offset 255", PWV5, Reply(bytes(range(255)) + t5, 255 + len(t5)), True),
            ("PWV5 at offset 256", PWV5, Reply(bytes(range(256)) + t5, 256 + len(t5)), False),
            ("PWV5 header = tag length", PWV5, mk_tag('PWV5', 0x18, 2, 0, tlen=0x18) + bytes(8), False),
            ("PWV5 count 0", PWV5, mk_tag('PWV5', 0x18, 2, 0, tlen=0x18 + 20) + bytes(20), False),
            ("PWV5 entry bytes 3", PWV5, mk_tag('PWV5', 0x18, 3, 100), False),
            ("PWV5 entry bytes 0x10002", PWV5, mk_tag('PWV5', 0x18, 0x10002, 100, eb_data=2), True),
            ("PWV7 entry bytes 2", PWV7, mk_tag('PWV7', 0x18, 2, 1500), False),
            ("PWV7 tag length 19", PWV7, mk_tag('PWV7', 0x14, 3, 0, tlen=19)[:19], False),
            ("PWV5 oversize (capped)", PWV5, tag('PWV5', 0x18, 2, 400000, 11), True),
            # a PWV7 over the cap (LINK_C1: 0xbc000, 28.5 min; else 0x5c000): copied up to the cap, never into the
            # PWV4 slot behind the shared one (the stray-write check: nothing outside the copy in any slot)
            ("PWV7 oversize (capped)", PWV7, tag('PWV7', 0x18, 3, 260000, 12), True)):
        s = dict(TAGS); s[tg] = blob
        mode = 3 if tg == PWV5 else 4
        served = blob.mem[4:] if isinstance(blob, Reply) and ok and name.endswith('reply') else blob
        if isinstance(blob, Reply) and ok:
            served = blob.mem[blob.mem.index(tg.to_bytes(4, 'little')):]
        want = {tg: served} if ok else {}
        if mode == 4 and not ok:
            want = {PWV5: TAGS[PWV5]}             # 3Band -> RGB
        kw = dict(swap=True) if 'swapped' in name else {}
        h433_case(img, "tag checks: " + name, mode, serve=s, want_copied=want, kw=kw,
                  want_bits=(1 if tg == PWV5 and ok else 4 if ok else 1 if mode == 4 else 0), bufs=bufs)


def suite_h433_c2(img, bufs):
    """ the C2 state: the detail tags of a 60:00 track land whole in the block's shared slot S (PWV5
    539,999 columns + 1 = 1,080,024 B <= cap 0x108000; PWV7 1,620,024 B <= cap 0x18c000); a 66-minute PWV7 is copied up to
    the cap (never past S into R5); nothing is written into the C1 slot (the stray-write check in copies())"""
    global STEPS
    print("h433 in the C2 state: 60:00 detail tags whole, a 66-minute PWV7 capped (T6-9)")
    STEPS = 40_000_000
    try:
        for name, mode, tg, n in (("PWV5 60:00 (540,000 columns) whole", 3, PWV5, LL.COLS_60),
                                  ("PWV7 60:00 (540,000 columns) whole", 4, PWV7, LL.COLS_60),
                                  ("PWV7 66 minutes (595,830 columns) capped at 0x18c000", 4, PWV7, 595830)):
            eb = 2 if tg == PWV5 else 3
            t = tag('PWV5' if tg == PWV5 else 'PWV7', 0x18, eb, n, 21)
            s = dict(TAGS); s[tg] = t
            rig = h433_case(img, "C2: " + name, mode, serve=s, want_copied={tg: t}, want_bits=1 if tg == PWV5 else 4,
                            bufs=bufs)
            if 'capped' in name:
                check(rig.c.peek32(ENTRY[tg] + 8) == LL.CAP7_C2 and len(t) > LL.CAP7_C2,
                      f"C2: {name}: entry size = the cap {rig.c.peek32(ENTRY[tg] + 8):#x}")
            else:
                check(rig.c.peek32(ENTRY[tg] + 8) == len(t) and LL.CAP5 < len(t) <= LAY[tg][1],
                      f"C2: {name}: entry size {rig.c.peek32(ENTRY[tg] + 8):#x} = the whole tag {len(t):#x} (over the C1 cap)")
    finally:
        STEPS = 9_000_000


def suite_shared(img, bufs):
    """(LINK_C1) colour switches while the track stays loaded, on ONE player (one CPU, the D group's
    state carried over): RGB -> 3Band -> RGB -> 3Band (PWV7 broken: PWV5) -> 3Band.  Each 0x433 claims (both detail
    entries zero), fetches into its slot and publishes exactly the tag it fetched; the other detail entry stays zero, so
    with the shared slot no entry ever names bytes of the other tag; the O group (PWV4 / PWV6 slots) is never written."""
    print("shared detail slot: colour switches on one player (T4-10g)")
    rig = Rig(img)
    c = rig.c
    preset_other(c)
    gen = GEN0
    broken7 = dict(TAGS); broken7[PWV7] = mk_tag('PWV7', 0x18, 2, 1500)
    seq = ((3, TAGS, PWV5, 1), (4, TAGS, PWV7, 4), (3, TAGS, PWV5, 1), (4, broken7, PWV5, 1), (4, TAGS, PWV7, 4))
    o_slots = [(LAY[t][0], LAY[t][0] + LAY[t][1]) for t in (PWV4, PWV6)]
    if LAY['C1']:
        o_slots.append((LL.BUF2EX, LL.PWV6_SLOT))   # s04's ROOM7 (BUF2EX): never written here
    for k, (mode, serve, got, bits) in enumerate(seq):
        rig.serve = serve
        n0 = len(c.writes)
        m = msg433(c, mode=mode)
        r0 = run_db(rig, m)
        s = rig.snap()
        gen += 2
        other = PWV7 if got == PWV5 else PWV5
        n = len(serve[got])
        dst = LAY[got][0]
        name = f"switch {k + 1} (mode {mode} -> {'PWV5' if got == PWV5 else 'PWV7'})"
        check(r0 == 0 and s['dstate'] == 4 and s['dmode'] == mode and s['gen'] == gen and s['down'] == (RID, KEY0 & 0x00ffffff),
              f"{name}: published (state 4, mode, owner, MYGEN + 2): {s['dstate']} {s['dmode']} {s['gen']}")
        check(s['ent'][got] == (0, got, n, dst), f"{name}: entry {[hex(v) for v in s['ent'][got]]} (want 0, tag, {n:#x}, {dst:#x})")
        check(s['ent'][other] == (0, 0, 0, 0), f"{name}: the other detail entry is zero (no stale entry over the slot)")
        check(bytes(c.rb(dst + i) for i in range(n)) == serve[got][:n], f"{name}: the slot holds the fetched tag")
        check(s['ostate'] == 4 and s['oown'] == (0x66, 0x00010300) and s['omode'] == 1 and
              all(s['ent'][t] == tuple(0x0dd00000 + (ENTRY[t] - LL.MYLIST) * 16 + i for i in range(4)) for t in GROUP_O),
              f"{name}: the O group untouched")
        o_w = [a for a, nb, _ in list(c.writes)[n0:] if any(lo <= a < hi for lo, hi in o_slots)]
        check(not o_w, f"{name}: {len(o_w)} bytes written into the PWV4 / PWV6 slots")
        rs = rig.log['rsend'][-1]
        check(rs[2][3] == bits, f"{name}: reply colour bits {rs[2][3]} (want {bits})")
    if LAY['C1']:
        check(LAY[PWV7][0] == LAY[PWV5][0] == bufs[0], f"LINK_C1: PWV7 and PWV5 share the slot {bufs[0]:#x}")
    check(sorted(rig.log['free']) == sorted(rig.replies), "switches: every reply freed once")


# ================================================================================================ db_pre routing
def suite_dbpre(img):
    print("db_pre routing")
    for name, mid, mode, box in (("0x42f (the blue detail)", 0x42f, 3, WBOXV), ("0x4b3", 0x4b3, 3, WBOXV),
                                 ("0x3ff", 0x3ff, 4, WBOXV), ("0x432", 0x432, 3, WBOXV), ("0x13b8", 0x13b8, 3, WBOXV),
                                 ("0x433 mode 1", 0x433, 1, WBOXV), ("0x433 mode 0", 0x433, 0, WBOXV),
                                 ("0x433 mode 5", 0x433, 5, WBOXV), ("0x433 mode 0x103", 0x433, 0x103, WBOXV),
                                 ("0x433 from another mailbox", 0x433, 3, 0x0c55aa04),
                                 ("0x433 mode 4 from another mailbox", 0x433, 4, 0)):
        rig = Rig(img)
        c = rig.c
        preset_other(c)
        before = rig.snap()
        m = msg433(c, mode=mode, box=box, mid=mid)
        regs0 = list(c.r)
        r0 = run_db(rig, m)
        check(rig.log['disp'] == [(m, PR_LOOP)] and r0 == 0x55, f"{name}: the stock dispatcher once, r4 = the request, PR the loop's")
        check(rig.log['ralloc'] == [] and rig.log['rsend'] == [] and rig.log['send'] == [] and rig.snap() == before,
              f"{name}: nothing allocated / asked / changed")
        check(all(c.r[i] == regs0[i] for i in range(8, 16)), f"{name}: r8..r15 kept")
    # no reply block: nothing else
    rig = Rig(img); rig.reply_blk = None
    preset_other(rig.c)
    before = rig.snap()
    r0 = run_db(rig, msg433(rig.c, mode=3))
    check(r0 == 0 and rig.log['rinit'] == [] and rig.log['rsend'] == [] and rig.log['send'] == [] and rig.snap() == before,
          "0x433 without a reply block: nothing done, r0 0")


# ================================================================================================ ov_rel
def frame(c, key0, rid, sp=0x0ffe0000):
    c.poke32(sp, key0); c.poke32(sp + 4, rid)
    return sp


def ov_case(img, name, key0=KEY0, rid=RID, pr=PR_OV, buf=DECKBUF, serve=TAGS, kw=None, srccol_setup=None, want_mode=1,
            want_wire=None, want_copied=None, work=True, bufs=None):
    rig = Rig(img, serve=serve, **(kw or {}))
    rig.ovrel = True
    c = rig.c
    preset_other(c)
    before = rig.snap()
    m = 0x0c300000
    c.poke32(m + 0x2c, buf)
    sp = frame(c, key0, rid)
    c.r[15] = sp
    c.r[11] = m
    c.r[4] = CTX
    if srccol_setup:
        srccol_setup(c)
    regs0 = list(c.r)
    rig.running = True
    c.call(lbl(img)['ov_rel'], max_steps=3_000_000, pr=pr)
    rig.running = False
    rel = rig.log['crel']
    check(len(rel) == 1 and rel[0]['r4'] == CTX and rel[0]['pr'] == pr, f"{name}: the stock release once, r4 the context, PR kept")
    if rel:
        check(all(rel[0]['r'][i] == regs0[i] for i in range(8, 16)), f"{name}: r8..r15 at the release as at the jsr")
        check(rel[0]['fpscr'] == rig.fp0, f"{name}: FPSCR at the release as the stock call left it")
    s = rig.snap()
    if not work:
        check(s == before and rig.log['send'] == [], f"{name}: nothing claimed / asked")
        return rig
    rgbbuf, buf2ex = bufs
    if want_wire is not None:
        check(wire(rig) == want_wire, f"{name}: requests {[(hex(t), hex(e)) for t, e in wire(rig)]}")
    common_fetch(rig, name)
    if rig.during is not None:
        d = rig.during
        check(d['ostate'] == 0 and d['oown'] == (rid, key0) and d['omode'] == want_mode and d['gen'] == GEN0 + 1 and
              d['ent'][PWV4] == (0, 0, 0, 0) and d['ent'][PWV6] == (0, 0, 0, 0),
              f"{name}: O CLAIM before the first request ({d['ostate']}, {d['oown']}, {d['omode']}, {d['gen']})")
    check(s['ostate'] == 4 and s['oown'] == (rid, key0) and s['omode'] == want_mode and s['gen'] == GEN0 + 2,
          f"{name}: O published (state 4, owner, mode {want_mode}, MYGEN + 2): {s['ostate']}, {s['oown']}, {s['omode']}, {s['gen']}")
    check(s['dstate'] == 4 and s['down'] == (0x77, 0x00010300) and s['dmode'] == 3, f"{name}: the D group untouched")
    if want_copied is not None:
        copies(rig, name, GROUP_O, want_copied, rgbbuf, buf2ex)
    return rig


def own_colour(v):
    def f(c):
        c.wb(DEVSET_COLOR, v)
        c.poke32(OWNS, 1); c.poke32(OWNS + 0x98, 0)
    return f


def link_src(p, s, col, magic=MAGIC):
    def f(c):
        c.poke32(OWNS, 1); c.poke32(OWNS + 0x98, 0)
        c.wb(DEVSET_COLOR, 3)
        c.wb(DEV + p * 0x3fc + s * 0xa4 + 0xa6, col)
        c.poke32(PT + p * 0x11c + (0xf0 if s == 2 else 0xd0), magic)
    return f


def suite_ovrel(img, bufs):
    print("ov_rel (the deck's 0x4b3)")
    O4, O46 = [(PWV4, EXT)], [(PWV4, EXT), (PWV6, EXT2)]
    for name, kw in (("full", {}), ("odd offset", dict(prefix=11)), ("outputs swapped", dict(swap=True))):
        ov_case(img, f"own RGB {name}", key0=0x00010300, srccol_setup=own_colour(3), want_mode=1, want_wire=O4,
                want_copied={PWV4: TAGS[PWV4]}, kw=kw, bufs=bufs)
        ov_case(img, f"own 3Band {name}", key0=0x00010300, srccol_setup=own_colour(4), want_mode=4, want_wire=O46,
                want_copied={PWV4: TAGS[PWV4], PWV6: TAGS[PWV6]}, kw=kw, bufs=bufs)
    ov_case(img, "own BLUE: PWV4 (the MK2's blue overview is built from it)", key0=0x00010300, srccol_setup=own_colour(1),
            want_mode=1, want_wire=O4, want_copied={PWV4: TAGS[PWV4]}, bufs=bufs)
    ov_case(img, "LINK source 3Band (entry 4 + magic)", srccol_setup=link_src(2, 3, 4), want_mode=4, want_wire=O46,
            want_copied={PWV4: TAGS[PWV4], PWV6: TAGS[PWV6]}, bufs=bufs)
    ov_case(img, "LINK source 3Band without the magic: RGB", srccol_setup=link_src(2, 3, 4, magic=0), want_mode=1,
            want_wire=O4, want_copied={PWV4: TAGS[PWV4]}, bufs=bufs)
    ov_case(img, "LINK source RGB", srccol_setup=link_src(2, 3, 3), want_mode=1, want_wire=O4,
            want_copied={PWV4: TAGS[PWV4]}, bufs=bufs)
    ov_case(img, "LINK SD source 3Band", key0=0x00010202, srccol_setup=link_src(2, 2, 4), want_mode=4, want_wire=O46,
            want_copied={PWV4: TAGS[PWV4], PWV6: TAGS[PWV6]}, bufs=bufs)
    s = dict(TAGS); del s[PWV4]
    ov_case(img, "3Band, PWV4 missing: PWV6 still asked", srccol_setup=link_src(2, 3, 4), serve=s, want_mode=4,
            want_wire=O46, want_copied={PWV6: TAGS[PWV6]}, bufs=bufs)
    ov_case(img, "3Band, send fails: PWV6 not asked", srccol_setup=link_src(2, 3, 4), kw=dict(send_rc=1), want_mode=4,
            want_wire=O4, want_copied={}, bufs=bufs)
    ov_case(img, "not a rekordbox track: published empty", key0=0x00020302, srccol_setup=link_src(2, 3, 3), want_mode=1,
            want_wire=[], want_copied={}, bufs=bufs)
    ov_case(img, "link not ready: published empty", srccol_setup=link_src(2, 3, 4), kw=dict(ready=0), want_mode=4,
            want_wire=[], want_copied={}, bufs=bufs)
    PFX = bytes(range(4))
    t4, t6 = TAGS[PWV4], TAGS[PWV6]
    t4_big = tag('PWV4', 0x18, 6, 3000, 9)
    for name, tg, blob, ok in (
            ("PWV4 truncated", PWV4, Reply(PFX + t4, 4 + 5001), None),
            ("PWV4 one byte short", PWV4, Reply(PFX + t4, 4 + len(t4) - 1), None),
            ("PWV4 truncated past its budget", PWV4, Reply(PFX + t4_big, 4 + 17000), None),
            ("PWV6 exactly fills the reply", PWV6, Reply(PFX + t6, 4 + len(t6)), t6),
            ("PWV4 oversize, exactly fills the reply", PWV4, Reply(PFX + t4_big, 4 + len(t4_big)), t4_big),
            ("PWV4 reply of 11 bytes", PWV4, Reply(PFX + t4, 11), None),
            ("PWV6 head past the length", PWV6, Reply(bytes(range(16)) + t6, 24), None),
            ("PWV4 fourcc past the length", PWV4, Reply(bytes(range(40)) + t4, 30), None),
            ("PWV6 head just fits", PWV6, Reply(PFX + t6, 16), None),
            ("PWV6 head one byte short", PWV6, Reply(PFX + t6, 15), None),
            ("PWV4 at offset 255", PWV4, Reply(bytes(range(255)) + t4, 255 + len(t4)), t4),
            ("PWV4 at offset 256", PWV4, Reply(bytes(range(256)) + t4, 256 + len(t4)), None),
            ("PWV4 tag length one byte short of the entries", PWV4, mk_tag('PWV4', 0x18, 6, 1200, tlen=0x18 + 7199) + b'\0', None),
            ("PWV4 entry bytes 4", PWV4, mk_tag('PWV4', 0x18, 4, 1200), None),
            ("PWV4 header 0x10", PWV4, mk_tag('PWV4', 0x10, 6, 1200), None),
            ("PWV6 header 0x14 (its own)", PWV6, mk_tag('PWV6', 0x14, 3, 1200), 'self'),
            ("PWV6 count 0x40000000", PWV6, b'PWV6' + struct.pack('>IIII', 0x14, 0x14 + 3600, 3, 0x40000000) + bytes(3600), None)):
        s = dict(TAGS); s[tg] = blob
        want = {PWV4: TAGS[PWV4], PWV6: TAGS[PWV6]}
        if ok is None:
            del want[tg]
        else:
            want[tg] = blob if ok == 'self' else ok
        ov_case(img, "tag checks: " + name, srccol_setup=link_src(2, 3, 4), serve=s, want_mode=4, want_wire=O46,
                want_copied=want, kw=dict(swap=True) if 'swapped' in name else None, bufs=bufs)
    # gates: another release user, the browse preview, CD
    ov_case(img, "gate: the 0x4b2 handler's release (another PR)", pr=0x08b9d852, work=False, bufs=bufs)
    ov_case(img, "gate: the 0x4b2 handler's second release", pr=0x08b9d8ba, work=False, bufs=bufs)
    ov_case(img, "gate: the browse preview's 0x4b3", buf=BROWSEBUF, work=False, bufs=bufs)
    ov_case(img, "gate: msg+0x2c 0 (a stock post)", buf=0, work=False, bufs=bufs)
    ov_case(img, "gate: CD (slot 1)", key0=0x00010102, work=False, bufs=bufs)


# ================================================================================================ cc_wrap
DESC = 0x0ffd0000


def cc_case(img, name, wanted=3, pr=PR_C1, held=None, cancel=0, post_ret=1, rcv_ret=0, dreq=None, trk_at=0x0c0a0000,
            want_post=True, want_settle=False, want_fa=True, reply_id=0x13b8, want_dreq=None, reply_bits=1):
    """want_fa: the stock cache check runs (False: cancelled and not held -- M4 -- cc_wrap returns r0 = 0
    itself); reply_id: the id word of the block the receive returns (M5); want_dreq: DREQ (id, word 0, mode) afterwards;
    reply_bits: the reply's +0x2c (h433: 1 PWV5 / 4 PWV7 / 0 nothing fetched; F2 settles on 0)"""
    rig = Rig(img)
    c = rig.c
    rig.cancel_ret, rig.post_ret, rig.rcv_ret = cancel, post_ret, rcv_ret
    c.poke32(DESC, KEY0); c.poke32(DESC + 4, RID)
    c.poke32(LL.TRKCOLP, trk_at); c.wb(trk_at, wanted)
    for k in range(0, LL.MYLIST_LEN, 4):
        c.poke32(LL.MYLIST + k, 0)
    c.poke32(LL.MYGEN, GEN0)
    if held:
        st, own, mode, ent5, ent7 = held
        c.poke32(LL.D_STATE, st); c.poke32(LL.D_OWNER, own[0]); c.poke32(LL.D_OWNER + 4, own[1]); c.poke32(LL.D_MODE, mode)
        c.poke32(LL.E_PWV5 + 4, ent5); c.poke32(LL.E_PWV7 + 4, ent7)
    if dreq:
        c.poke32(LL.DREQ, dreq[0]); c.poke32(LL.DREQ + 4, dreq[1]); c.poke32(LL.DREQ + 8, dreq[2])
    c.poke32(0x0c610000 + 24, 0x09813bf8)
    c.poke32(0x0c610000 + 8, reply_id)
    c.poke32(0x0c610000 + 0x2c, reply_bits)
    c.r[4] = DESC
    sp0 = 0x0fff0000
    c.r[15] = sp0
    regs0 = list(c.r)
    snap_before = rig.snap()
    r0 = c.call(lbl(img)['cc_wrap'], max_steps=200000, pr=pr)
    fa = rig.log['fa48c']
    if want_fa:
        check(len(fa) == 1 and fa[0]['r4'] == DESC and fa[0]['pr'] == pr,
              f"{name}: the stock cache check once, r4 the descriptor, PR {pr:#x}")
        if fa:
            check(all(fa[0]['r'][i] == regs0[i] for i in range(8, 16)), f"{name}: r8..r15 at the cache check as at the call")
    else:
        check(fa == [] and (r0 & 0xffffffff) == 0, f"{name}: no stock cache check, r0 = 0 (not cached: nothing built) "
                                                    f"({len(fa)} checks, r0 {r0 & 0xffffffff:#x})")
        check(all(c.r[i] == regs0[i] for i in range(8, 16)), f"{name}: r8..r15 kept on the return to the stock")
    if pr != PR_C1:
        check(rig.log['post'] == [] and rig.log['cancel'] == [] and c.peek32(LL.DDEC) == 0, f"{name}: second call site: nothing else")
        return rig
    check((c.peek32(LL.DDEC), c.peek32(LL.DDEC + 4)) == (RID, KEY0), f"{name}: DDEC = the key")
    posts = rig.log['post']
    if want_post:
        check(len(posts) == 1, f"{name}: one 0x433 post ({len(posts)})")
        if posts:
            r4, r5, r6, r7, stk = posts[0]
            check((r4, r5, r6, r7) == (0x433, MBXV, WBOXV, KEY0) and stk == [RID, wanted] + [0] * 8,
                  f"{name}: post(0x433, *MBX, *WBOX, key word 0, [sp] id, [sp+4] mode, 8 zeros): "
                  f"{[hex(v) for v in (r4, r5, r6, r7)]} {[hex(v) for v in stk]}")
        if post_ret:
            check(len(rig.log['rcv']) == 1 and rig.log['rcv'][0][0] == WBOXV, f"{name}: one wait on *WBOX")
            check(rig.log['relmpf'] == ([(0x09813bf8, 0x0c610000)] if rcv_ret == 0 else []),
                  f"{name}: reply released once (pool, block) {rig.log['relmpf']}")
        else:
            check(rig.log['rcv'] == [] and rig.log['relmpf'] == [], f"{name}: not posted: no wait / release")
    else:
        check(posts == [] and rig.log['rcv'] == [], f"{name}: no post")
    if dreq and want_dreq is None:
        got = c.peek32(LL.DREQ + 8)
        want = dreq[2] | (LL.SETTLED if want_settle and (dreq[0], dreq[1]) == (RID, KEY0) else 0)
        check(got == want, f"{name}: DREQ mode {got:#x} (want {want:#x})")
    if want_dreq is not None:
        got = tuple(c.peek32(LL.DREQ + k) for k in (0, 4, 8))
        check(got == tuple(want_dreq), f"{name}: DREQ {[hex(v) for v in got]} (want {[hex(v) for v in want_dreq]})")
    check(all(v == 0 for _, v in rig.log['fp']), f"{name}: FPSCR PR/SZ clear at every call")
    return rig


def suite_ccwrap(img):
    print("cc_wrap (the 0x433 post)")
    cc_case(img, "second call site", pr=PR_C2, want_post=False)
    cc_case(img, "RGB, nothing held", wanted=3)
    cc_case(img, "3Band, nothing held", wanted=4)
    for w in (1, 0, 2, 5):
        cc_case(img, f"colour {w}: no post", wanted=w, want_post=False, dreq=(RID, KEY0, 4), want_settle=True)
    H5, H7 = PWV5, PWV7
    # (M4 / M6) cancelled: the held test (the MK2's colour-aware cache check) decides whether the
    # stock cache check runs; DREQ = (key, wanted | SETTLED) whatever it held
    # a cancel writes wanted | SETTLED | RETRY: no automatic retry (F3') after a cancelled decision
    S = LL.SETTLED | LL.RETRY
    cc_case(img, "cancelled: no post, no stock cache check (not held)", wanted=3, cancel=1, want_post=False,
            dreq=(RID, KEY0, 3), want_dreq=(RID, KEY0, 3 | S), want_fa=False)
    cc_case(img, "cancelled, no DREQ before: DREQ = (key, 3 | SETTLED | RETRY)", wanted=3, cancel=1, want_post=False,
            want_fa=False, want_dreq=(RID, KEY0, 3 | S))
    cc_case(img, "cancelled 3Band, DREQ of another key: DREQ = (key, 4 | SETTLED | RETRY)", wanted=4, cancel=1,
            want_post=False, want_fa=False, dreq=(RID + 1, 0x00010303, 3), want_dreq=(RID, KEY0, 4 | S))
    cc_case(img, "cancelled, held RGB: the stock cache check (the MK2's colour hit), no post", wanted=3, cancel=1,
            held=(4, (RID, KEY0), 3, H5, 0), want_post=False, want_fa=True, want_dreq=(RID, KEY0, 3 | S))
    cc_case(img, "cancelled, held 3Band: the stock cache check, no post", wanted=4, cancel=1,
            held=(4, (RID, KEY0), 4, 0, H7), want_post=False, want_fa=True, want_dreq=(RID, KEY0, 4 | S))
    cc_case(img, "cancelled, D group RGB but 3Band wanted: not held, no stock cache check", wanted=4, cancel=1,
            held=(4, (RID, KEY0), 3, H5, 0), want_post=False, want_fa=False, want_dreq=(RID, KEY0, 4 | S))
    cc_case(img, "cancelled, D group another track: not held, no stock cache check", wanted=3, cancel=1,
            held=(4, (RID + 1, KEY0), 3, H5, 0), want_post=False, want_fa=False)
    cc_case(img, "cancelled BLUE: the stock cache check (no colour branch), DREQ untouched", wanted=1, cancel=1,
            want_post=False, want_fa=True, dreq=(RID + 1, KEY0, 4), want_dreq=(RID + 1, KEY0, 4))
    # (M5) the reply's id: 0x13b8 = h433's; another id (the shared box) is released and the decision settled
    cc_case(img, "reply of another id (0x13b6): released once, settled", wanted=3, reply_id=0x13b6, dreq=(RID, KEY0, 3),
            want_settle=True)
    cc_case(img, "reply id 0: released once, settled", wanted=4, reply_id=0, dreq=(RID, KEY0, 4), want_settle=True)
    cc_case(img, "reply 0x13b8: released once, not settled", wanted=4, dreq=(RID, KEY0, 4), want_settle=False)
    # (M6) end to end: a cancelled load, then the watcher on the same memory: DDEC = the key, colour 3, the D group not
    # this key -- the watcher must not fire a spare 0x1000 run
    r = cc_case(img, "M6: cancelled load (then the watcher)", wanted=3, cancel=1, want_post=False, want_fa=False,
                held=(4, (RID + 7, KEY0), 3, H5, 0))
    c = r.c
    c.poke32(LL.WF_REQ, KEY0); c.poke32(LL.WF_REQ + 4, RID); c.poke32(LL.DECK_KEY, KEY0); c.poke32(LL.DECK_KEY + 4, RID)
    c.poke32(LL.KEY_DET, KEY0); c.poke32(LL.KEY_DET + 4, RID); c.poke32(LL.KEY_OV, KEY0); c.poke32(LL.KEY_OV + 4, RID)
    c.poke32(LL.O_STATE, 4); c.poke32(LL.O_OWNER, RID); c.poke32(LL.O_OWNER + 4, KEY0); c.poke32(LL.O_MODE, 1)
    check((c.peek32(LL.DDEC), c.peek32(LL.DDEC + 4)) == (RID, KEY0), "M6: DDEC = the key after the cancelled load")
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    c.call(LL.WF_RETRIG, max_steps=20000, pr=0x0c0ffff0)
    check(not [f for f in r.log['setflg'] if f[1] == 0x1000] and r.log['lock'] == [],
          f"M6: after a cancelled load the watcher fires no spare 0x1000 run ({r.log['setflg']})")
    # the same with the D group this track's in this colour, published EMPTY (an earlier failed fetch):
    # without RETRY in the cancel's record the watcher's F3' retry would meet the cancel again at every pass (a loop)
    r = cc_case(img, "M6b: cancelled load, D group (key, 3) published empty (then the watcher)", wanted=3, cancel=1,
                want_post=False, want_fa=False, held=(4, (RID, KEY0), 3, 0, 0))
    c = r.c
    c.poke32(LL.WF_REQ, KEY0); c.poke32(LL.WF_REQ + 4, RID); c.poke32(LL.DECK_KEY, KEY0); c.poke32(LL.DECK_KEY + 4, RID)
    c.poke32(LL.KEY_DET, KEY0); c.poke32(LL.KEY_DET + 4, RID); c.poke32(LL.KEY_OV, KEY0); c.poke32(LL.KEY_OV + 4, RID)
    for _ in range(3):
        for i, v in SENT.items():
            c.r[i] = v
        c.r[15] = 0x0fff0000
        c.call(LL.WF_RETRIG, max_steps=20000, pr=0x0c0ffff0)
    check(not [f for f in r.log['setflg'] if f[1] == 0x1000] and r.log['lock'] == [],
          f"M6b: after a cancelled load over an empty D group the watcher fires nothing ({r.log['setflg']})")
    # F2: the 0x433 reply's bits: 0 = nothing fetched -> settled (the watcher's F3' and findtag see it)
    SS, RR = LL.SETTLED, LL.RETRY
    cc_case(img, "F2-10: reply 0x13b8 with bits 0: DREQ (key, 3) -> SETTLED", wanted=3, reply_bits=0, dreq=(RID, KEY0, 3),
            want_dreq=(RID, KEY0, 3 | SS))
    cc_case(img, "F2-10: 3Band reply with bits 0: DREQ (key, 4) -> SETTLED", wanted=4, reply_bits=0, dreq=(RID, KEY0, 4),
            want_dreq=(RID, KEY0, 4 | SS))
    cc_case(img, "F2-11: reply bits 1 (PWV5): DREQ left outstanding", wanted=3, reply_bits=1, dreq=(RID, KEY0, 3),
            want_dreq=(RID, KEY0, 3))
    cc_case(img, "F2-11: reply bits 4 (PWV7): DREQ left outstanding", wanted=4, reply_bits=4, dreq=(RID, KEY0, 4),
            want_dreq=(RID, KEY0, 4))
    cc_case(img, "F2-12: reply of another id with bits 1: settled (unchanged)", wanted=3, reply_id=0x13b6, reply_bits=1,
            dreq=(RID, KEY0, 3), want_dreq=(RID, KEY0, 3 | SS))
    cc_case(img, "F3'-6: bits 0 on the retry: SETTLED added, RETRY kept", wanted=3, reply_bits=0, dreq=(RID, KEY0, 3 | RR),
            want_dreq=(RID, KEY0, 3 | SS | RR))
    cc_case(img, "F2: bits 0, DREQ of another track: untouched", wanted=3, reply_bits=0, dreq=(RID + 1, KEY0, 3),
            want_dreq=(RID + 1, KEY0, 3))
    cc_case(img, "held RGB (same-track reload): no post", wanted=3, held=(4, (RID, KEY0), 3, H5, 0), want_post=False,
            dreq=(RID, KEY0, 3), want_settle=True)
    cc_case(img, "held 3Band: no post", wanted=4, held=(4, (RID, KEY0), 4, 0, H7), want_post=False)
    for name, h in (("claimed (state 0)", (0, (RID, KEY0), 3, H5, 0)), ("another id", (4, (RID + 1, KEY0), 3, H5, 0)),
                    ("another source", (4, (RID, 0x00010303), 3, H5, 0)), ("another mode", (4, (RID, KEY0), 4, H5, 0)),
                    ("no PWV5 entry (failed)", (4, (RID, KEY0), 3, 0, 0))):
        cc_case(img, f"not held, {name}: post", wanted=3, held=h, dreq=(RID, KEY0, 3), want_settle=False)
    cc_case(img, "3Band held only as the PWV5 fallback: asked again", wanted=4, held=(4, (RID, KEY0), 4, H5, 0))
    cc_case(img, "post fails: no wait, settled", wanted=3, post_ret=0, dreq=(RID, KEY0, 3), want_settle=True)
    cc_case(img, "no reply: no release, settled", wanted=4, rcv_ret=0xfffffffe, dreq=(RID, KEY0, 4), want_settle=True)
    cc_case(img, "settle only for this key", wanted=1, want_post=False, dreq=(RID + 1, KEY0, 4), want_settle=False)
    cc_case(img, "settle only for this key word 0", wanted=1, want_post=False, dreq=(RID, 0x00010303, 4), want_settle=False)


# ================================================================================================ wf_retrig
# O-F2: the order of a pass that fires both: the overview block runs first (set_flg(1) before
# set_flg(0x1000)), so a source's dbserver serves 2004 / PWV4 / PWV6 before PWV7
BOTH = ('ov', 'det')
D_TAG = {3: PWV5, 4: PWV7}


def wf_case(img, name, key=(KEY0, RID), deck=None, wanted=4, ddec=True, dgrp=(4, 3), ogrp=(4, 1), dreq=None, oreq=None,
            lock_ret=0, on_lock=None, want=(), calls=1, slot_det=None, slot_ov=None, locks=None, dtags=None, otags=None):
    """slot_det / slot_ov: the key slots' contents (default: the key, as the stock load left them); locks: the number of
    lock calls expected (None: not checked).  dtags / otags: the tag words poked into the groups'
    entries (+4); None = the group's mode tag present (D: PWV5 for mode 3, PWV7 for mode 4; O: PWV4, + PWV6 for mode 4),
    so a published group is a HELD one unless a case says otherwise; () = published EMPTY (h433 / ov_rel's failure)"""
    rig = Rig(img)
    c = rig.c
    rig.lock_ret, rig.on_lock = lock_ret, on_lock
    for k in range(0, LL.MYLIST_LEN, 4):
        c.poke32(LL.MYLIST + k, 0)
    if dgrp:
        for t in (D_TAG.get(dgrp[1]),) if dtags is None else dtags:
            if t:
                c.poke32(ENTRY[t] + 4, t)
    if ogrp:
        for t in ((PWV4, PWV6) if ogrp[1] == 4 else (PWV4,)) if otags is None else otags:
            c.poke32(ENTRY[t] + 4, t)
    c.poke32(LL.MYGEN, GEN0)
    c.poke32(LL.WF_REQ, key[0]); c.poke32(LL.WF_REQ + 4, key[1])
    dk = deck or key
    c.poke32(LL.DECK_KEY, dk[0]); c.poke32(LL.DECK_KEY + 4, dk[1])
    c.poke32(LL.TRKCOLP, 0x0c0a0000); c.wb(0x0c0a0000, wanted)
    if ddec:
        dd = ddec if isinstance(ddec, tuple) else (key[1], key[0])
        c.poke32(LL.DDEC, dd[0]); c.poke32(LL.DDEC + 4, dd[1])
    if dgrp:
        c.poke32(LL.D_STATE, dgrp[0]); c.poke32(LL.D_OWNER, key[1]); c.poke32(LL.D_OWNER + 4, key[0]); c.poke32(LL.D_MODE, dgrp[1])
    if ogrp:
        c.poke32(LL.O_STATE, ogrp[0]); c.poke32(LL.O_OWNER, key[1]); c.poke32(LL.O_OWNER + 4, key[0]); c.poke32(LL.O_MODE, ogrp[1])
    for rec, v in ((LL.DREQ, dreq), (LL.OREQ, oreq)):
        if v:
            c.poke32(rec, v[0]); c.poke32(rec + 4, v[1]); c.poke32(rec + 8, v[2])
    sd, so = slot_det or key, slot_ov or key
    c.poke32(LL.KEY_DET, sd[0]); c.poke32(LL.KEY_DET + 4, sd[1])
    c.poke32(LL.KEY_OV, so[0]); c.poke32(LL.KEY_OV + 4, so[1])
    c.T = 1
    regs0 = list(c.r)
    fp0 = c.fpscr
    for _ in range(calls):
        c.call(LL.WF_RETRIG, max_steps=20000, pr=0x0c0ffff0)
    check(all(c.r[i] == regs0[i] for i in range(1, 16)) and c.pr == 0x0c0ffff0 and c.fpscr == fp0,
          f"{name}: r1..r15, PR, FPSCR kept")
    fl = rig.log['setflg']
    got = []
    for f in fl:
        flagid, pat, kd0, kd1, ko0, ko1, nl, nu = f
        # inside the lock: one more lock than unlock at the call (M3: a request skipped inside its lock
        # leaves a lock / unlock pair without a set_flg, so the count is no longer the request number)
        check(flagid == FLGV and nl == nu + 1 and nl >= len(got) + 1, f"{name}: set_flg(*0x0a8bcdc0, ..) inside the lock")
        if pat == 0x1000:
            check((kd0, kd1) == key, f"{name}: 0x1000's key slot 0x0ba2bc64 = the key ({kd0:#x}, {kd1:#x})")
            got.append('det')
        elif pat == 1:
            check((ko0, ko1) == key, f"{name}: flag 1's key slot 0x0ba2bc5c = the key")
            got.append('ov')
        else:
            got.append(hex(pat))
    check(got == list(want), f"{name}: requests {got} (want {list(want)})")
    check(len(rig.log['lock']) == len(rig.log['unlock']) and all(u == lock_ret for u in rig.log['unlock']),
          f"{name}: every lock released with its state ({rig.log['lock']}, {rig.log['unlock']})")
    if locks is not None:
        check(len(rig.log['lock']) == locks, f"{name}: {len(rig.log['lock'])} lock calls (want {locks})")
    return rig


def suite_wf(img):
    print("wf_retrig (the colour-change watcher)")
    K = (KEY0, RID)
    r = wf_case(img, "3Band on an RGB-fetched track: detail + overview", want=BOTH)
    c = r.c
    check((c.peek32(LL.DREQ), c.peek32(LL.DREQ + 4), c.peek32(LL.DREQ + 8)) == (RID, KEY0, 4) and
          (c.peek32(LL.OREQ), c.peek32(LL.OREQ + 4), c.peek32(LL.OREQ + 8)) == (RID, KEY0, 1) and c.peek32(LL.MYGEN) == GEN0 + 1,
          "fired: DREQ (key, 4), OREQ (key, 1), MYGEN + 1 (the detail request only)")
    wf_case(img, "debounce: twice in a row fires once, the second call takes no lock", want=BOTH, calls=2, locks=2)
    # the held group carries its tag (wf_case's default): a fetch that came back empty does not count as done
    wf_case(img, "RGB wanted, D group RGB published WITH PWV5: nothing", wanted=3, dgrp=(4, 3), want=())
    r = wf_case(img, "RGB wanted, D group 3Band: detail", wanted=3, dgrp=(4, 4), want=('det',))
    check(r.c.peek32(LL.DREQ + 8) == 3, "RGB request: DREQ mode 3")
    wf_case(img, "3Band wanted, D group claimed for 3Band: nothing (being fetched)", dgrp=(0, 4), ogrp=(4, 4), want=())
    wf_case(img, "BLUE: nothing", wanted=1, want=())
    r = wf_case(img, "BLUE clears this key's DREQ / OREQ", wanted=1, dreq=(RID, KEY0, 4), oreq=(RID, KEY0, 1), want=())
    check(r.c.peek32(LL.DREQ + 8) == 0 and r.c.peek32(LL.OREQ + 8) == 0, "BLUE: DREQ / OREQ cleared")
    # "held" = published WITH its tag (PWV5 poked by wf_case's default)
    r = wf_case(img, "held clears DREQ (a later change fires again)", wanted=3, dgrp=(4, 3), dreq=(RID, KEY0, 4), want=())
    check(r.c.peek32(LL.DREQ + 8) == 0, "held: DREQ cleared")
    wf_case(img, "DREQ outstanding for (key, 4): no second fire", dreq=(RID, KEY0, 4), ogrp=(4, 4), want=())
    wf_case(img, "DREQ settled for (key, 4): no fire", dreq=(RID, KEY0, 4 | LL.SETTLED), ogrp=(4, 4), want=())
    wf_case(img, "DREQ of another key: fires", dreq=(RID + 1, KEY0, 4), ogrp=(4, 4), want=('det',))
    wf_case(img, "DREQ (key, 3) while 4 wanted: fires", dreq=(RID, KEY0, 3), ogrp=(4, 4), want=('det',))
    wf_case(img, "not decided (DDEC another key): no detail", ddec=False, want=('ov',))
    wf_case(img, "not decided (DDEC another id, same source): no detail", ddec=(RID + 1, KEY0), want=('ov',))
    wf_case(img, "not decided (DDEC this id, another source): no detail", ddec=(RID, 0x00010303), want=('ov',))
    wf_case(img, "OREQ outstanding: no second overview", oreq=(RID, KEY0, 1), dgrp=(4, 4), want=())
    # the 3Band O group carries its PWV6 (wf_case's default)
    r = wf_case(img, "O group 3Band already: nothing, OREQ cleared", oreq=(RID, KEY0, 1), dgrp=(4, 4), ogrp=(4, 4), want=())
    check(r.c.peek32(LL.OREQ + 8) == 0, "O group 3Band: OREQ cleared")
    wf_case(img, "O group claimed: no overview", dgrp=(4, 4), ogrp=(0, 1), want=())
    wf_case(img, "RGB wanted: no overview", wanted=3, dgrp=(4, 3), ogrp=(4, 1), want=())
    r = wf_case(img, "RGB wanted clears OREQ", wanted=3, dgrp=(4, 3), oreq=(RID, KEY0, 1), want=())
    check(r.c.peek32(LL.OREQ + 8) == 0, "RGB wanted: OREQ cleared")
    wf_case(img, "no request (id 0)", key=(KEY0, 0), want=())
    wf_case(img, "the request is not the deck's track (id)", deck=(KEY0, RID + 1), want=())
    wf_case(img, "the request is not the deck's track (source)", deck=(0x00010303, RID), want=())
    wf_case(img, "lock already held: unlocked with its state", lock_ret=1, want=BOTH)

    def switch(c):
        c.poke32(LL.DECK_KEY + 4, RID + 9)
    r = wf_case(img, "the deck switched inside the lock: nothing written", on_lock=switch, want=(),
                slot_det=(KEY0, 0x0badbad4), slot_ov=(KEY0, 0x0badbadc))
    check(r.c.peek32(LL.DREQ + 8) == 0 and r.c.peek32(LL.KEY_DET + 4) == 0x0badbad4 and
          r.c.peek32(LL.KEY_OV + 4) == 0x0badbadc and r.c.peek32(LL.MYGEN) == GEN0 and len(r.log['lock']) == 2,
          "switched: no record, no key slot, no MYGEN, both unlocked")
    r = wf_case(img, "the deck switched inside the lock (slots hold the key): nothing written", on_lock=switch, want=())
    check(r.c.peek32(LL.DREQ + 8) == 0 and r.c.peek32(LL.OREQ + 8) == 0 and r.c.peek32(LL.MYGEN) == GEN0,
          "switched (slots = key): no record, no MYGEN")
    # (M3) the key slots: a slot that does not hold the key belongs to a load on its way
    NEWK = (KEY0, RID + 5)
    r = wf_case(img, "M3: KEY_DET holds another track's key (a load's): no detail request", slot_det=NEWK, want=('ov',))
    check(r.c.peek32(LL.KEY_DET + 4) == RID + 5 and r.c.peek32(LL.DREQ + 8) == 0 and r.c.peek32(LL.MYGEN) == GEN0,
          "M3: KEY_DET kept (the load's key), no DREQ, no MYGEN")
    wf_case(img, "M3: KEY_DET key word 0 of another source: no detail request", slot_det=(0x00010303, RID), want=('ov',))
    r = wf_case(img, "M3: KEY_OV holds another track's key: no overview request", slot_ov=NEWK, want=('det',))
    check(r.c.peek32(LL.KEY_OV + 4) == RID + 5 and r.c.peek32(LL.OREQ + 8) == 0, "M3: KEY_OV kept, no OREQ")
    wf_case(img, "M3: KEY_OV key word 0 of another source: no overview request", slot_ov=(0x00010303, RID), want=('det',))

    def load_in_lock(c):
        # the stock load (0x08d7f8ee / 0x08d7f46a) writes the new track's key into both slots under the same lock; DECK_KEY
        # follows later (FUN_08cf9f54)
        c.poke32(LL.KEY_DET + 4, RID + 5); c.poke32(LL.KEY_OV + 4, RID + 5)
    r = wf_case(img, "M3: the stock load writes both slots inside the lock: nothing written back", on_lock=load_in_lock,
                want=())
    check(r.c.peek32(LL.KEY_DET + 4) == RID + 5 and r.c.peek32(LL.KEY_OV + 4) == RID + 5 and r.c.peek32(LL.DREQ + 8) == 0 and
          r.c.peek32(LL.OREQ + 8) == 0 and r.c.peek32(LL.MYGEN) == GEN0, "M3: the new key stays in both slots, no record")

    def other_fired(c):
        # the other caller (the sync / the GUI) fired the same (key, value) between this call's test and its lock
        c.poke32(LL.DREQ, RID); c.poke32(LL.DREQ + 4, KEY0); c.poke32(LL.DREQ + 8, 4)
        c.poke32(LL.OREQ, RID); c.poke32(LL.OREQ + 4, KEY0); c.poke32(LL.OREQ + 8, 1)
    r = wf_case(img, "M3: another caller fired both inside the window: no second request", on_lock=other_fired, want=())
    check(r.c.peek32(LL.MYGEN) == GEN0, "M3: no second MYGEN bump")

    # O-F2: the overview fires first: the detail's window is its own lock (r5 = 0x1000 at the lock)
    def other_settled(c):
        if c.r[5] != 0x1000:
            return
        c.poke32(LL.DREQ, RID); c.poke32(LL.DREQ + 4, KEY0); c.poke32(LL.DREQ + 8, 4 | LL.SETTLED)
    wf_case(img, "M3: (key, 4) settled inside the window: no detail request", on_lock=other_settled, want=('ov',))

    def other_mode(c):
        if c.r[5] != 0x1000:
            return
        c.poke32(LL.DREQ, RID); c.poke32(LL.DREQ + 4, KEY0); c.poke32(LL.DREQ + 8, 3)
    wf_case(img, "M3: (key, 3) inside the window while 4 is asked: fires", on_lock=other_mode, want=BOTH)

    def other_key(c):
        c.poke32(LL.DREQ, RID + 1); c.poke32(LL.DREQ + 4, KEY0); c.poke32(LL.DREQ + 8, 4)
        c.poke32(LL.OREQ, RID); c.poke32(LL.OREQ + 4, 0x00010303); c.poke32(LL.OREQ + 8, 1)
    wf_case(img, "M3: records of another key inside the window: fires", on_lock=other_key, want=BOTH)
    suite_wf_t60c(img)
    # the stock entry stub: without a watcher (padding) it returns at once (a LINK stage not built)
    im = bytearray(img)
    struct.pack_into('<I', im, LL.WF_PTR - B, 0xffffffff)
    c = CPU(im)
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    regs0 = list(c.r)
    c.call(LL.WF_RETRIG, max_steps=50, pr=0x0c0ffff0)
    check(all(c.r[i] == regs0[i] for i in range(1, 16)) and c.steps < 20, "wf_retrig without a watcher: returns at once")


def rec(c, a):
    return tuple(c.peek32(a + k) for k in (0, 4, 8))


def wf_again(rig, wanted, calls=1):
    """ the same rig once more with the colour byte changed: the requests of these calls"""
    c = rig.c
    c.wb(0x0c0a0000, wanted)
    n0 = len(rig.log['setflg'])
    for _ in range(calls):
        c.call(LL.WF_RETRIG, max_steps=20000, pr=0x0c0ffff0)
    return ['det' if f[1] == 0x1000 else 'ov' if f[1] == 1 else hex(f[1]) for f in rig.log['setflg'][n0:]]


def suite_wf_t60c(img):
    """ F1: the detail is done only while claimed or holding its tag; F3': one automatic retry per change
    event (DREQ | RETRY); O-F1: a 3Band O group without PWV6 gets one retry (OREQ value 4); O-F2: the overview fires first"""
    print("wf_retrig T6-0C (published-empty = not done; one retry per change event; overview first)")
    S, R = LL.SETTLED, LL.RETRY
    E = ()                                          # a published group without its tags
    # ---- F1 (cases 1..8)
    wf_case(img, "F1-1: 3Band wanted, D (key, 4) WITH PWV7: nothing", wanted=4, dgrp=(4, 4), ogrp=(4, 4), want=())
    wf_case(img, "F1-1: 3Band wanted, D (key, 4) with the PWV5 fallback only: nothing (held)", wanted=4, dgrp=(4, 4),
            dtags=(PWV5,), ogrp=(4, 4), want=())
    r = wf_case(img, "F1-2: RGB wanted, D (key, 3) published EMPTY, DREQ none: the load's one retry", wanted=3, dtags=E,
                want=('det',))
    c = r.c
    check(rec(c, LL.DREQ) == (RID, KEY0, 3 | R) and c.peek32(LL.MYGEN) == GEN0 + 1 and
          (c.peek32(LL.KEY_DET), c.peek32(LL.KEY_DET + 4)) == (KEY0, RID),
          f"F1-2: DREQ (key, 3 | RETRY), MYGEN + 1, KEY_DET = the key ({[hex(v) for v in rec(c, LL.DREQ)]})")
    wf_case(img, "F1-2: 3Band wanted, D (key, 4) published EMPTY, DREQ of another track: the retry", wanted=4, dgrp=(4, 4),
            dtags=E, ogrp=(4, 4), dreq=(RID + 1, KEY0, 4), want=('det',))
    r = wf_case(img, "F1-3: published EMPTY, DREQ (key, 3) outstanding: no fire, DREQ kept", wanted=3, dtags=E,
                dreq=(RID, KEY0, 3), want=())
    check(rec(r.c, LL.DREQ) == (RID, KEY0, 3), "F1-3: DREQ (key, 3) kept (not cleared)")
    r = wf_case(img, "F1-4 / F3'-1: published EMPTY, DREQ (key, 3 | SETTLED): the retry", wanted=3, dtags=E,
                dreq=(RID, KEY0, 3 | S), want=('det',))
    check(rec(r.c, LL.DREQ) == (RID, KEY0, 3 | R), f"F3'-1: DREQ (key, 3 | RETRY) ({[hex(v) for v in rec(r.c, LL.DREQ)]})")
    wf_case(img, "F1-5: published EMPTY, DREQ none, 3 calls: one request", wanted=3, dtags=E, calls=3, want=('det',),
            locks=1)
    wf_case(img, "F1-5: published EMPTY, DREQ (key, 3 | SETTLED), 3 calls: one request", wanted=3, dtags=E,
            dreq=(RID, KEY0, 3 | S), calls=3, want=('det',), locks=1)
    r = wf_case(img, "F1-6: D claimed (state 0) for (key, 3), no tag: nothing", wanted=3, dgrp=(0, 3), dtags=E,
                dreq=(RID, KEY0, 3 | R), want=())
    check(rec(r.c, LL.DREQ) == (RID, KEY0, 3 | R), "F1-6: claimed: DREQ left as it is (a clear here would re-earn the retry "
                                                    "at every fetch: a loop against a failing source)")
    wf_case(img, "F1-6: D claimed for (key, 3), DREQ none: nothing", wanted=3, dgrp=(0, 3), dtags=E, want=())
    r = wf_case(img, "F1-7: published EMPTY, retry used; BLUE clears DREQ", wanted=1, dtags=E, dreq=(RID, KEY0, 3 | S | R),
                want=())
    check(rec(r.c, LL.DREQ) == (RID, KEY0, 0), "F1-7: BLUE: DREQ word cleared")
    got = wf_again(r, 3)
    check(got == ['det'] and rec(r.c, LL.DREQ) == (RID, KEY0, 3),
          f"F1-7: RGB again after BLUE: one request, DREQ (key, 3) (the change event's own request) ({got})")
    r = wf_case(img, "F1-8: published EMPTY does NOT clear DREQ (retry used)", wanted=3, dtags=E,
                dreq=(RID, KEY0, 3 | S | R), want=())
    check(rec(r.c, LL.DREQ) == (RID, KEY0, 3 | S | R), "F1-8: DREQ (key, 3 | SETTLED | RETRY) kept")
    r = wf_case(img, "F1: published EMPTY, DREQ (key, 4) outstanding while 3 is wanted: a new change event", wanted=3,
                dtags=E, dreq=(RID, KEY0, 4), want=('det',))
    check(rec(r.c, LL.DREQ) == (RID, KEY0, 3), "F1: DREQ (key, 3) (no RETRY: the change event's own request)")
    # ---- F3'
    wf_case(img, "F3'-2: published EMPTY, DREQ (key, 3 | SETTLED | RETRY): nothing", wanted=3, dtags=E,
            dreq=(RID, KEY0, 3 | S | R), calls=3, want=(), locks=0)
    wf_case(img, "F3'-3: published EMPTY, DREQ (key, 3 | RETRY) outstanding: nothing", wanted=3, dtags=E,
            dreq=(RID, KEY0, 3 | R), calls=3, want=(), locks=0)

    def retry_fired(c):
        if c.r[5] == 0x1000:
            c.poke32(LL.DREQ, RID); c.poke32(LL.DREQ + 4, KEY0); c.poke32(LL.DREQ + 8, 3 | R)
    r = wf_case(img, "F3'-4 (M3): the other caller fired the retry inside the window: no second request", wanted=3,
                dtags=E, dreq=(RID, KEY0, 3 | S), on_lock=retry_fired, want=(), locks=1)
    check(r.c.peek32(LL.MYGEN) == GEN0 and rec(r.c, LL.DREQ) == (RID, KEY0, 3 | R), "F3'-4: no MYGEN bump, the record kept")
    wf_case(img, "F3'-4 (M3): the load's retry fired by the other caller inside the window: no second request", wanted=3,
            dtags=E, on_lock=retry_fired, want=(), locks=1)

    def settled_in(c):
        if c.r[5] == 0x1000:
            c.poke32(LL.DREQ + 8, 3 | S)
    wf_case(img, "F3'-4 (M3): a settle inside the window (record (key, 3 | SETTLED)) is not this retry: fires", wanted=3,
            dtags=E, dreq=(RID, KEY0, 3 | S), on_lock=settled_in, want=('det',))
    # F3'-5: BLUE clears RETRY; RGB again fires once and retries once (the F2 settle played between the calls)
    r = wf_case(img, "F3'-5: retry used, then BLUE", wanted=1, dtags=E, dreq=(RID, KEY0, 3 | S | R), want=())
    c = r.c
    seq_ = []
    seq_.append(wf_again(r, 3, calls=2))                       # the change event's request
    c.poke32(LL.DREQ + 8, c.peek32(LL.DREQ + 8) | S)          # (cc_wrap F2: its reply came back empty)
    seq_.append(wf_again(r, 3, calls=2))                       # the retry
    d1 = c.peek32(LL.DREQ + 8)
    c.poke32(LL.DREQ + 8, c.peek32(LL.DREQ + 8) | S)          # (the retry came back empty too)
    seq_.append(wf_again(r, 3, calls=3))                       # nothing more
    check(seq_ == [['det'], ['det'], []] and d1 == 3 | R and rec(c, LL.DREQ) == (RID, KEY0, 3 | S | R),
          f"F3'-5: BLUE -> RGB: one request, one retry, then nothing ({seq_}, {d1:#x})")
    # a cancel (cw_cancel) writes wanted | SETTLED | RETRY: no automatic retry after a cancelled load
    wf_case(img, "F3': after a cancel (DREQ (key, 3 | SETTLED | RETRY)): no retry", wanted=3, dtags=E,
            dreq=(RID, KEY0, 3 | S | R), want=())
    # ---- O-F1
    r = wf_case(img, "O1: 3Band, O (key, 4) published without PWV6, OREQ none: the overview once more", wanted=4,
                dgrp=(4, 4), ogrp=(4, 4), otags=(PWV4,), want=('ov',))
    check(rec(r.c, LL.OREQ) == (RID, KEY0, 4) and r.c.peek32(LL.MYGEN) == GEN0, "O1: OREQ (key, 4), no MYGEN bump")
    r = wf_case(img, "O2: the same with OREQ (key, 1) (the RGB -> 3Band refetch came back empty): the retry", wanted=4,
                dgrp=(4, 4), ogrp=(4, 4), otags=(PWV4,), oreq=(RID, KEY0, 1), want=('ov',))
    check(rec(r.c, LL.OREQ) == (RID, KEY0, 4), "O2: OREQ (key, 4)")
    r = wf_case(img, "O3: OREQ (key, 4): nothing, OREQ kept", wanted=4, dgrp=(4, 4), ogrp=(4, 4), otags=(PWV4,), oreq=(RID, KEY0, 4),
                calls=3, want=(), locks=0)
    check(rec(r.c, LL.OREQ) == (RID, KEY0, 4), "O3: OREQ (key, 4) kept")
    r = wf_case(img, "O4: O (key, 4) with PWV6, OREQ (key, 4): nothing, OREQ cleared", wanted=4, dgrp=(4, 4), ogrp=(4, 4),
                oreq=(RID, KEY0, 4), want=())
    check(rec(r.c, LL.OREQ) == (RID, KEY0, 0), "O4: OREQ cleared")
    wf_case(img, "O5: O claimed for (key, 4): nothing", wanted=4, dgrp=(4, 4), ogrp=(0, 4), otags=E, want=())
    r = wf_case(img, "O6: colour 3: OREQ (key, 4) cleared", wanted=3, dgrp=(4, 3), ogrp=(4, 4), otags=(PWV4,),
                oreq=(RID, KEY0, 4), want=())
    check(rec(r.c, LL.OREQ) == (RID, KEY0, 0), "O6: OREQ cleared")

    def ov_fired(c):
        if c.r[5] == 1:
            c.poke32(LL.OREQ, RID); c.poke32(LL.OREQ + 4, KEY0); c.poke32(LL.OREQ + 8, 4)
    wf_case(img, "O7 (M3): the other caller fired the overview retry inside the window: no second request", wanted=4,
            dgrp=(4, 4), ogrp=(4, 4), otags=(PWV4,), on_lock=ov_fired, want=(), locks=1)
    wf_case(img, "O-F1: 3 calls: one overview request", wanted=4, dgrp=(4, 4), ogrp=(4, 4), otags=(PWV4,), oreq=(RID, KEY0, 1), calls=3,
            want=('ov',), locks=1)
    wf_case(img, "O-F1: O (key, 4) without PWV6 and without PWV4: once more too", wanted=4, dgrp=(4, 4), otags=E,
            want=('ov',))
    wf_case(img, "O-F1: O of another mode (2): OREQ cleared, nothing", wanted=4, dgrp=(4, 4), ogrp=(4, 2), otags=(PWV4,),
            want=())
    # ---- O-F2
    wf_case(img, "Ord1: 3Band, D (key, 3) held, O (key, 1): overview, then detail", wanted=4, dgrp=(4, 3), ogrp=(4, 1),
            want=('ov', 'det'))
    wf_case(img, "Ord2: RGB, D (key, 4) held, O (key, 1): detail only", wanted=3, dgrp=(4, 4), ogrp=(4, 1), want=('det',))
    wf_case(img, "Ord: 3Band, both groups empty (load-time failures): overview retry, then the detail retry", wanted=4,
            dgrp=(4, 4), dtags=E, ogrp=(4, 4), otags=(PWV4,), want=('ov', 'det'))


# ================================================================================================ findtag
def ft(c, tagv):
    c.r[5] = tagv
    for i in (6, 7, 8):
        c.r[i] = SENT[i]
    c.r[15] = 0x0fff0000
    r0 = c.call(FINDTAG, max_steps=5000)
    check(all(c.r[i] == SENT[i] for i in (6, 7, 8)), "findtag keeps r6..r8")
    return r0 & 0xffffffff


def suite_findtag(img):
    global FINDTAG
    print("findtag (the two groups)")
    FINDTAG = next(a + 0x1f00 for a in range(0x080f8000, 0x0a000000, 0x1000)
                   if a - B + 0x1f10 <= len(img) and struct.unpack_from('<H', img, a + 0x1f00 - B)[0] == 0xe2ff)
    LINKK = 0x00010302
    NONE = 0

    def setup(dst=4, down=(RID, LINKK), dmode=3, ost=4, oown=(RID, LINKK), omode=1, ents=(PWV5, PWV4), dreq=None, req=(LINKK, RID)):
        c = CPU(bytearray(img))
        for k in range(0, 0x88, 4):
            c.poke32(LL.MYLIST + k, 0)
        c.poke32(LL.WF_REQ, req[0]); c.poke32(LL.WF_REQ + 4, req[1])
        c.poke32(0x09826be4, 0)                      # no own USB context (the stock list unreadable)
        c.poke32(LL.D_STATE, dst); c.poke32(LL.D_OWNER, down[0]); c.poke32(LL.D_OWNER + 4, down[1]); c.poke32(LL.D_MODE, dmode)
        c.poke32(LL.O_STATE, ost); c.poke32(LL.O_OWNER, oown[0]); c.poke32(LL.O_OWNER + 4, oown[1]); c.poke32(LL.O_MODE, omode)
        for t in ents:
            c.poke32(ENTRY[t] + 4, t); c.poke32(ENTRY[t] + 8, 100); c.poke32(ENTRY[t] + 12, 0x09300000)
        if dreq:
            c.poke32(LL.DREQ, dreq[0]); c.poke32(LL.DREQ + 4, dreq[1]); c.poke32(LL.DREQ + 8, dreq[2])
        for i, v in SENT.items():
            c.r[i] = v
        return c
    M1 = 0xffffffff
    cases = [
        ("D published: PWV5", {}, PWV5, ENTRY[PWV5]),
        ("D published: PWV7 absent", {}, PWV7, NONE),
        ("O published: PWV4", {}, PWV4, ENTRY[PWV4]),
        ("O published: PWV6 absent", {}, PWV6, NONE),
        ("D claimed: PWV5 pending", dict(dst=0), PWV5, M1),
        ("D claimed: PWV7 pending", dict(dst=0), PWV7, M1),
        ("D claimed does not hold PWV4 back", dict(dst=0), PWV4, ENTRY[PWV4]),
        ("O claimed: PWV4 pending", dict(ost=0), PWV4, M1),
        ("O claimed: PWV6 pending", dict(ost=0), PWV6, M1),
        ("O claimed does not hold PWV5 back", dict(ost=0), PWV5, ENTRY[PWV5]),
        ("D another track: PWV5 absent", dict(down=(RID + 1, LINKK)), PWV5, NONE),
        ("D another source: PWV5 absent", dict(down=(RID, 0x00010303)), PWV5, NONE),
        ("D another track, claimed: not pending", dict(dst=0, down=(RID + 1, LINKK)), PWV5, NONE),
        ("O another track: PWV4 absent (even with D this track's)", dict(oown=(RID + 1, LINKK)), PWV4, NONE),
        ("O another source: PWV4 absent", dict(oown=(RID, 0x00010303)), PWV4, NONE),
        ("O no owner (0): PWV4 absent", dict(oown=(0, 0)), PWV4, NONE),
        ("D no owner (0): PWV5 absent", dict(down=(0, 0)), PWV5, NONE),
        ("PWV7 retrigger outstanding (key, 4): pending", dict(dreq=(RID, LINKK, 4)), PWV7, M1),
        ("PWV7 retrigger settled: absent", dict(dreq=(RID, LINKK, 4 | LL.SETTLED)), PWV7, NONE),
        ("PWV7 retrigger for RGB (key, 3): absent", dict(dreq=(RID, LINKK, 3)), PWV7, NONE),
        ("PWV7 retrigger for another track: absent", dict(dreq=(RID + 1, LINKK, 4)), PWV7, NONE),
        ("PWV7 retrigger for another source: absent", dict(dreq=(RID, 0x00010303, 4)), PWV7, NONE),
        ("PWV5 retrigger outstanding (key, 3), D 3Band without PWV5: pending",
         dict(dmode=4, ents=(PWV7, PWV4), dreq=(RID, LINKK, 3)), PWV5, M1),
        ("PWV5 present wins over an outstanding retrigger", dict(dreq=(RID, LINKK, 3)), PWV5, ENTRY[PWV5]),
        ("PWV6: no pending rule (o3 falls back)", dict(dreq=(RID, LINKK, 4)), PWV6, NONE),
        ("O 3Band published: PWV6", dict(omode=4, ents=(PWV5, PWV4, PWV6)), PWV6, ENTRY[PWV6]),
        ("D 3Band: PWV7", dict(dmode=4, ents=(PWV7, PWV4)), PWV7, ENTRY[PWV7]),
        ("an O-group PWV5 entry is still found only through D's owner", dict(down=(RID + 1, LINKK)), PWV5, NONE),
        ("D state above 32: no list", dict(dst=33), PWV5, NONE),
        ("O state above 32: no list", dict(ost=33), PWV4, NONE),
    ]
    for name, kw, t, want in cases:
        c = setup(**kw)
        got = ft(c, t)
        check(got == want, f"findtag {name}: {got:#x} (want {want:#x})")


# ================================================================================================ two tasks, whole loads
def model_runs(img, bufs):
    """the waveform task (cc_wrap on CPU w) and the DbCli task (db_pre on CPU d) share the memory: the post stub delivers the
    0x433 to db_pre, its reply comes back through the receive stub; findtag (CPU g) then answers for the request"""
    print("two-task interpreter runs (cc_wrap -> db_pre / h433 -> reply)")
    import link_flow_model as M
    for scen in M.INTERP_SCENARIOS:
        rig = Rig(img, serve={t: TAGS[t] for t in TAGS if M.TAGNAME[t] in scen['serve_tags']})
        w = rig.c
        d = CPU(w.img)
        d.ram = w.ram
        d.stubs = w.stubs
        d.rb = w.rb
        for k in range(0, 0x88, 4):
            w.poke32(LL.MYLIST + k, 0)
        w.poke32(LL.MYGEN, GEN0)
        trk = 0x0c0a0000
        w.poke32(LL.TRKCOLP, trk)
        queue = []

        def deliver(cw):
            # the DbCli task runs the posted request (the post stub has built it from the arguments)
            r4, r5, r6, r7 = cw.r[4], cw.r[5], cw.r[6], cw.r[7]
            sp = cw.r[15]
            m = 0x0c300000 + 0x100 * len(queue)
            msg433(d, mode=cw.peek32(sp + 4), box=r6, key0=r7, rid=cw.peek32(sp), mid=r4, at=m)
            rig.reply_blk = 0x0c600000 + 0x100 * len(queue)
            for i, v in SENT.items():
                d.r[i] = v
            d.r[15] = 0x0ff00000
            d.call(lbl(img)['db_pre'], args=(m,), max_steps=3_000_000, pr=PR_LOOP)
            queue.append(rig.reply_blk)
            rig.rcv_blk = rig.reply_blk
        rig.on_post = deliver
        results = []
        for step in scen['loads']:
            key0, rid, colour = step
            w.wb(trk, colour)
            w.poke32(DESC, key0); w.poke32(DESC + 4, rid)
            w.r[4] = DESC; w.r[15] = 0x0fff0000
            n0 = len(rig.log['send'])
            w.call(lbl(img)['cc_wrap'], max_steps=3_000_000, pr=PR_C1)
            sent = [M.TAGNAME[t] for (_, _, _, t, e) in rig.log['send'][n0:]]
            # the GUI: findtag for the request of this track
            g = CPU(w.img); g.ram = w.ram
            g.poke32(LL.WF_REQ, key0); g.poke32(LL.WF_REQ + 4, rid); g.poke32(0x09826be4, 0)
            for i, v in SENT.items():
                g.r[i] = v
            ftv = {M.TAGNAME[t]: ft(g, t) for t in (PWV5, PWV7)}
            results.append((sent, {k: ('hit' if v not in (0, 0xffffffff) else 'absent' if v == 0 else 'pending')
                                   for k, v in ftv.items()}))
        check(results == scen['expect'], f"two-task run '{scen['name']}': {results} (want {scen['expect']})")
        check(len(rig.log['relmpf']) == len(queue) and len(rig.log['fa48c']) == len(scen['loads']),
              f"two-task run '{scen['name']}': every reply released, one cache check per load")
    ok, out = M.run_model()
    for line in out:
        print("  " + line)
    check(ok, "link_flow_model: the 700's message order per load = the MK2's (+ the stock blue 0x2904 after a colour detail)")


def e2e_fail(img, bufs):
    """end to end on shared memory: the waveform task's cc_wrap, the
    DbCli task's db_pre / h433 (the connection stubbed to fail: every 0x433 publishes the D group EMPTY), the watcher
    wf_body and findtag.  A load, the watcher's one retry, then nothing; BLUE -> RGB: one request + one retry, then nothing;
    the connection back: BLUE -> RGB fetches PWV5, the watcher clears DREQ and findtag answers the entry."""
    print("end to end: a failing source (cc_wrap + h433 + wf_body + findtag, T6-0C)")
    rig = Rig(img, conn_ok=False)
    w = rig.c
    d = CPU(w.img)
    d.ram = w.ram
    d.stubs = w.stubs
    d.rb = w.rb
    for k in range(0, LL.MYLIST_LEN, 4):
        w.poke32(LL.MYLIST + k, 0)
    w.poke32(LL.MYGEN, GEN0)
    trk = 0x0c0a0000
    w.poke32(LL.TRKCOLP, trk)
    w.wb(trk, 3)
    for a in (LL.WF_REQ, LL.DECK_KEY, LL.KEY_DET, LL.KEY_OV):
        w.poke32(a, KEY0); w.poke32(a + 4, RID)
    w.poke32(LL.O_STATE, 4); w.poke32(LL.O_OWNER, RID); w.poke32(LL.O_OWNER + 4, KEY0); w.poke32(LL.O_MODE, 1)
    w.poke32(ENTRY[PWV4] + 4, PWV4)
    n_msg = [0]

    def deliver(cw):
        sp = cw.r[15]
        m = 0x0c300000 + 0x100 * (n_msg[0] % 8)
        msg433(d, mode=cw.peek32(sp + 4), box=cw.r[6], key0=cw.r[7], rid=cw.peek32(sp), mid=cw.r[4], at=m)
        rig.reply_blk = 0x0c600000 + 0x100 * (n_msg[0] % 8)
        for i, v in SENT.items():
            d.r[i] = v
        d.r[15] = 0x0ff00000
        d.call(lbl(img)['db_pre'], args=(m,), max_steps=3_000_000, pr=PR_LOOP)
        rig.rcv_blk = rig.reply_blk
        n_msg[0] += 1
    rig.on_post = deliver

    def load():
        """the waveform task's 0x1000 path (cc_wrap at its first call site): the number of 0x433 posts"""
        w.poke32(DESC, KEY0); w.poke32(DESC + 4, RID)
        w.r[4] = DESC
        w.r[15] = 0x0fff0000
        n0 = len(rig.log['post'])
        w.call(lbl(img)['cc_wrap'], max_steps=3_000_000, pr=PR_C1)
        return len(rig.log['post']) - n0

    def watch(n=1):
        """n watcher passes; the waveform task then runs every 0x1000 they set: (flags, 0x433 posts)"""
        n0 = len(rig.log['setflg'])
        for _ in range(n):
            for i, v in SENT.items():
                w.r[i] = v
            w.r[15] = 0x0fff0000
            w.call(LL.WF_RETRIG, max_steps=20000, pr=0x0c0ffff0)
        fl = [f[1] for f in rig.log['setflg'][n0:]]
        return fl, sum(load() for f in fl if f == 0x1000)

    def find5():
        g = CPU(w.img)
        g.ram = w.ram
        g.poke32(LL.WF_REQ, KEY0); g.poke32(LL.WF_REQ + 4, RID); g.poke32(0x09826be4, 0)
        for i, v in SENT.items():
            g.r[i] = v
        return ft(g, PWV5)

    def dreq():
        return tuple(w.peek32(LL.DREQ + k) for k in (0, 4, 8))
    S, R = LL.SETTLED, LL.RETRY
    K = (RID, KEY0)
    p0 = load()
    check(p0 == 1 and (w.peek32(LL.D_STATE), w.peek32(LL.D_MODE), w.peek32(ENTRY[PWV5] + 4)) == (4, 3, 0) and
          rig.log['send'] == [], f"e2e: the load's 0x433 (no connection) publishes D (key, 3) EMPTY ({p0} posts)")
    check(find5() == 0, "e2e: findtag answers absent after the empty load (not pending)")
    st = [watch(), dreq()]                  # (watch() also runs the 0x1000 it set: DREQ after the retry's empty reply)
    st += [watch(3), dreq()]
    check(st == [([0x1000], 1), K + (3 | S | R,), ([], 0), K + (3 | S | R,)],
          f"e2e: the watcher's one retry after the empty load, then nothing in 3 passes ({st})")
    check(find5() == 0, "e2e: findtag absent after the retry came back empty")
    w.wb(trk, 1)
    st = [watch(), dreq()]
    w.wb(trk, 3)
    st += [watch(), dreq(), watch(2), dreq(), watch(3), dreq()]
    check(st == [([], 0), K + (0,), ([0x1000], 1), K + (3 | S,), ([0x1000], 1), K + (3 | S | R,), ([], 0), K + (3 | S | R,)],
          f"e2e: BLUE -> RGB on the failing source: one request and one retry, then nothing ({st})")
    rig.conn_ok = True
    w.wb(trk, 1)
    watch()
    w.wb(trk, 3)
    st = [watch(), dreq(), watch(2), dreq()]
    check(st == [([0x1000], 1), K + (3,), ([], 0), K + (0,)] and [t for (_, _, _, t, e) in rig.log['send']] == [PWV5],
          f"e2e: the source back: BLUE -> RGB fetches PWV5 once, held clears DREQ ({st})")
    got = find5()
    check(got == ENTRY[PWV5] and w.peek32(ENTRY[PWV5] + 4) == PWV5, f"e2e: findtag answers the PWV5 entry ({got:#x})")
    check(len(rig.log['relmpf']) == n_msg[0], "e2e: every 0x433 reply released")


# ================================================================================================ main
def scenarios(img):
    # the tag slots from the far cave's pools: PWV5 at RGBBUF and PWV4 at RGBBUF + CAP5 (both destinations are literals)
    fc = lbl(img)['db_pre'] & ~0xfff
    words = [struct.unpack_from('<I', img, a - B)[0] for a in range(fc, fc + 0x1000, 4)]
    cand = sorted({w for w in words if 0x09100000 <= w < 0x09400000 and w + LL.CAP5 in words})   # (a set: with LINK_C1
                                                                                     # P_buf5 and P_buf7 are both RGBBUF)
    check(len(cand) == 1, f"one RGBBUF in the far cave {[hex(w) for w in cand]}")
    rgbbuf = cand[0] if cand else 0x09200000
    buf2ex = LL.BUF2EX
    # the layout from the image's PWV7 fetch job (LINK_C1: cap 0xbc000 = PWV7 in RGBBUF); every slot
    # the layout names is a literal in the far cave, and with LINK_C1 nothing points at the separate PWV7 slot (BUF2EX)
    global LAY
    c1 = LL.image_c1(img)
    if C2STATE:
        # the C2 state: P_buf5 / P_buf7 = the block's shared slot, the C2 caps in the J5 / J7 jobs; the
        # C1 slot RGBBUF (from the table's O_buf4 = RGBBUF + CAP5) is not a destination
        _t, _at = LL.c2_table(img)
        tab = dict(zip([n for n, _, _ in LL.C2_PATCH], _t))
        rgbbuf = tab['O_buf4'][1] - LL.CAP5
        # the far page's words without the patch table itself (which holds the C1 values on purpose)
        words = [struct.unpack_from('<I', img, a - B)[0] for a in range(fc, fc + 0x1000, 4)
                 if not _at - 8 <= a < _at + 16 * len(_t) + 4]
        c1 = True
        LAY = LL.layout_c2(rgbbuf, LL.TEST_BLOCK)
        check(struct.unpack_from('<I', img, tab['J5_cap'][0] - B)[0] == LL.CAP5_C2 and
              struct.unpack_from('<I', img, tab['J7_cap'][0] - B)[0] == LL.CAP7_C2 and rgbbuf not in words
              and LAY[PWV5][0] in words, f"(T6-9) C2 state: slot {LAY[PWV5][0]:#x}, caps 0x108000 / 0x18c000, no RGBBUF literal")
    else:
        check(c1 is not None, "(T4-10g) one PWV7 fetch job {PWV7, 2EX, cap 0xbc000 / 0x5c000, E_PWV7, 3} in the image")
        LAY = LL.layout(bool(c1), True, rgbbuf)
    check(all(LAY[t][0] in words for t in (PWV5, PWV4, PWV7, PWV6)) and (not c1 or buf2ex not in words) and
          (c1 or buf2ex + LL.CAP7 in words),
          f"tag slots in the far cave: PWV5 {rgbbuf:#x}, PWV4 +{LL.CAP5:#x}, PWV7 {LAY[PWV7][0]:#x} (cap {LAY[PWV7][1]:#x}), "
          f"PWV6 {LAY[PWV6][0]:#x} (LINK_C1={int(bool(c1))})")
    check(LAY[PWV7][1] < LL.TAG_MAX and (LAY[PWV7][0] + LAY[PWV7][1] <= LAY[PWV4][0] or LAY[PWV7][0] >= LAY[PWV4][0] + LL.CAP4),
          "(T4-10g) PWV7 cap under TAG_MAX, the PWV7 slot clear of the PWV4 slot")
    bufs = (LAY[PWV5][0], buf2ex)
    static(img)
    suite_dbpre(img)
    suite_h433(img, bufs)
    if C2STATE:
        suite_h433_c2(img, bufs)
    suite_shared(img, bufs)
    suite_ovrel(img, bufs)
    suite_ccwrap(img)
    suite_wf(img)
    suite_findtag(img)
    model_runs(img, bufs)
    e2e_fail(img, bufs)
    return bufs


def mutants(img):
    """planted faults (each must make the suite fail)"""
    u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    L = lbl(img)
    fc = L['db_pre'] & ~0xfff

    def seq(lo, hi, pat, nth=0):
        """address of the nth occurrence of the halfword pattern (None = any) in lo..hi"""
        hits = []
        for a in range(lo, hi - 2 * len(pat), 2):
            if all(p is None or u16(a + 2 * i) == p for i, p in enumerate(pat)):
                hits.append(a)
        assert len(hits) > nth, (hex(lo), [hex(p) if p else None for p in pat], hits)
        return hits[nth]

    def bxx(a, mask=0xff00):
        return u16(a) & mask
    M = []
    NOP = 0x0009
    ov, cw, dp, wf = L['ov_rel'], L['cc_wrap'], L['db_pre'], L['wf_body']
    h433 = dp + 0x88 if u16(dp + 0x88) == 0x4f22 else seq(dp, fc + 0x1000, [0x4f22, 0x2f86, 0x2f96, 0x2fa6], 0)
    M.append(("ov_rel: no PR check", ov + 6, NOP))
    M.append(("ov_rel: no deck-buffer test", ov + 14, NOP))
    M.append(("ov_rel: no CD test", ov + 20, NOP))
    M.append(("ov_rel: mode 4 always", seq(ov, cw, [0x8804, None, 0xe804]) + 2, NOP))
    a = seq(ov, cw, [0x6ef6, 0x6df6, 0x6cf6])
    M.append(("ov_rel: clobbers r12 at the release", a + 4, 0x61f6))
    M.append(("ov_rel: claim leaves the old state", seq(ov, cw, [0x2202, 0x7214]) + 0, NOP))
    M.append(("cc_wrap: call-site gate inverted", cw + 6, u16(cw + 6) ^ 0x0200))
    cpost = seq(cw, cw + 0x200, [0x8801, None]) + 2
    M.append(("cc_wrap: cancel ignored", cpost, NOP))
    M.append(("cc_wrap: held test removed (a post on every reload)", seq(cw, cw + 0x200, [0x3020, None]) + 2, NOP))
    M.append(("cc_wrap: no settle", seq(cw, cw + 0x200, [0x202b]), NOP))
    M.append(("cc_wrap: DDEC not written", seq(cw, cw + 0x80, [0x1191]), NOP))
    M.append(("db_pre: eats other ids", dp + 6, NOP))
    M.append(("db_pre: no mode guard", dp + 16, NOP))
    M.append(("db_pre: serves a foreign 0x433", dp + 26, NOP))
    lit13b8 = next(a for a in range(fc, fc + 0x1000, 4) if u32(a) == 0x13b8)
    M.append(("h433: reply id 0x433", lit13b8, None, 0x433))
    M.append(("h433: no 3-band fallback", seq(h433, ov, [0x2008, None, 0xaf00 & 0, ]) if False else
              seq(h433, ov, [0x2008, None, None, 0xee04]) + 2, NOP))
    M.append(("h433: publish missing", seq(h433, ov, [0xe004, 0x2102]) + 2, NOP))
    M.append(("h433: claim leaves the old state", seq(h433, ov, [0xe000, 0x2102]) + 2, NOP))
    M.append(("h433: release on the no-connection path", seq(h433, ov, [0xee00, 0x2008, None]) + 4, 0x0009))
    ffree = seq(fc, fc + 0x1000, [None, 0x410b, 0x64b3])
    M.append(("fetchtag: a free skipped", ffree + 2, NOP))
    # findtag
    far = next(a for a in range(0x080f8000, 0x0a000000, 0x1000) if a - B + 0x1f10 <= len(img) and u16(a + 0x1f00) == 0xe2ff)
    help_ = far + 0x1c00
    k4 = next(a for a in range(help_, far + 0x1f00, 4) if u32(a) == PWV4)
    M.append(("findtag: D/O routing swapped (PWV4 -> D, PWV5 -> O)", k4, None, PWV5))
    fdq = seq(help_, far + 0x1f00, [0x6073, 0x7070, 0x5102, 0x3130])
    M.append(("findtag: outstanding rule removed", seq(fdq, fdq + 40, [0xe2ff]), NOP))
    M.append(("findtag: settled ignored", fdq + 6, 0x3130 & 0 | 0x0009))
    # watcher
    M.append(("wf: no debounce", seq(wf, wf + 0x200, [0x600c, 0x30b0, None]) + 4, NOP))
    # (O-F2: the overview block comes first, so the second `cmp/eq r9,r0 ; bX` is the O owner's) the
    # DDEC test found by its `add #0x68,r13` (DDEC - MYLIST)
    M.append(("wf: fires without DDEC", seq(wf, wf + 0x200, [0x7d68, 0x60d2, 0x3090, None]) + 6, NOP))
    M.append(("wf: no deck check before the lock (the in-lock re-check alone)", seq(wf, wf + 0x100, [0x3090, None], 0) + 2,
              NOP, 'benign'))
    wpost = seq(wf, wf + 0x300, [0x400b, 0x0009, 0x6803])
    M.append(("wf: key written without the lock", wpost, NOP))
    M.append(("wf: no deck re-check inside the lock", seq(wpost, wpost + 0x20, [0x3090, None]) + 2, NOP))
    # (mutants M3..M6: the in-lock re-tests and cc_wrap's order)
    # F3': the in-lock value test masks SETTLED only (and r2,r0) instead of extu.b
    rt = seq(wpost, wpost + 0x60, [0x2029, 0x62f2, 0x3020, None])
    M.append(("M3 wr_post: no in-lock record re-test", rt + 6, NOP))
    M.append(("T6-0C M-h': wr_post keeps extu.b (RETRY hidden: a second caller's retry posts)", rt, 0x600c))
    sl = seq(wpost, wpost + 0x80, [0x51f3, 0x6012, 0x30a0, None])
    M.append(("M3 wr_post: slot key word 0 not compared", sl + 6, NOP))
    M.append(("M3 wr_post: slot id not compared", seq(sl, sl + 0x20, [0x5011, 0x3090, None]) + 4, NOP))
    idc = seq(cw, cw + 0x300, [0x3010, 0x0829])
    M.append(("M5 cc_wrap: reply id not checked", idc + 2, 0xe801))
    M.append(("M6 cc_wrap: cancel writes no DREQ mode", seq(cw, cw + 0x200, [0x22bb, 0x1122]) + 2, NOP))
    cx = seq(cw, cw + 0x200, [0x22bb, 0x1122, 0x1191, 0x21a2, 0x430e, 0x2888])
    M.append(("M4 cc_wrap: cancelled and not held still runs the stock cache check", cx + 10, 0x0008))
    M.append(("M4 cc_wrap: cancelled and held skips the stock cache check", cx + 12, NOP))
    M.append(("0x08d8f7a2 not patched", PUSH_SITE, 0x2f76))
    # F1 / F2 / F3' / O-F1; O-F2's mutant (the detail block first again) is a
    # build variant (WF_OV_FIRST = False), run separately
    p5 = seq(wf, wf + 0x200, [0x50ca, None, 0x3020, None])          # mov.l @(E_PWV5+4),r0 ; mov.l W_pwv5,r2 ; cmp/eq ; bt
    M.append(("T6-0C M-a: F1 tag test dropped (published = done again)", p5 + 4, 0x0018))       # sett: 'held'
    st_ = seq(wf, wf + 0x200, [0x60c2, 0x8804, None])                # mov.l @r12,r0 ; cmp/eq #4,r0 ; bf (D_STATE)
    M.append(("T6-0C M-b: F1 D_STATE test dropped (a claimed group fires)", st_ + 4, NOP))
    M.append(("T6-0C M-c: F1 without the PWV5 fallback (PWV7 only)", p5 + 4, 0x0008))           # clrt: never PWV5
    f2 = seq(cw, cw + 0x300, [0x505b, 0x2008, None, 0xe800])          # mov.l @(44,r5),r0 ; tst ; bf ; mov #0,r8
    M.append(("T6-0C M-e: F2 dropped (no settle on an empty reply)", f2 + 6, NOP))
    M.append(("T6-0C M-f: F2 bt for bf (settles the successful replies)", f2 + 4, u16(f2 + 4) ^ 0x0200))
    f3 = seq(wf, wf + 0x200, [0x4019, 0xc903, 0x8801, None])          # shlr8 r0 ; and #3,r0 ; cmp/eq #1,r0 ; bf
    M.append(("T6-0C M-g': F3' retries without the SETTLED test (fires while outstanding)", f3 + 4, 0xc802))
    M.append(("T6-0C M-i: F3' without the RETRY test (a retry per pass: a loop)", f3 + 2, 0xc901))
    M.append(("T6-0C: F3' retry without the RETRY bit (value = colour)", seq(wf, wf + 0x200, [0xe702, 0x4718]) + 2, NOP))
    # F1 claimed -> wr_dset (the design's first draft: DREQ cleared while claimed, the retry re-earned at every fetch)
    ds = [a for a in range(st_, wf + 0x200, 2) if [u16(a + 2 * i) for i in (0, 1, 3, 4, 6, 7)] ==
          [0x60d2, 0x3090, 0x50d1, 0x30a0, 0xe000, 0x1d02]]
    assert len(ds) == 1, [hex(a) for a in ds]
    disp = (ds[0] - (st_ + 4 + 4)) // 2
    assert 0 <= disp < 0x80
    M.append(("T6-0C: F1 claimed clears DREQ (wr_dset)", st_ + 4, 0x8b00 | disp))
    M.append(("T6-0C: a cancel without RETRY (the retry meets the cancel at every pass)",
              seq(cw, cw + 0x300, [0xe203, 0x4218, 0x22bb]), 0xe201))
    p6 = seq(wf, wf + 0x200, [0x50c6, None, 0x3020, None, 0xe704])    # mov.l @(E_PWV6+4),r0 ; .. ; cmp/eq ; bt ; mov #4,r7
    M.append(("T6-0C M-o1: O-F1 PWV6 test dropped (mode 4 = done)", p6 + 4, 0x0018))
    od = seq(wf, wf + 0x200, [0x50d2, 0x3070, None])                  # mov.l @(8,r13),r0 ; cmp/eq r7,r0 ; bt (wr_odb)
    M.append(("T6-0C M-o2: overview debounce on the id only (not the value)", od + 2, 0x0018))
    M.append(("T6-0C M-o3: OREQ written as 1 instead of 4", p6 + 8, 0xe701))
    m4 = seq(wf, wf + 0x200, [0xe701, 0x8804, None])                  # (bt/s slot) mov #1,r7 ; cmp/eq #4,r0 ; bf wr_oset
    M.append(("T6-0C M-o4: mode 4 -> wr_oset without the PWV6 test", m4 + 2, 0x8805))
    # (LINK_C1) the slots / the PWV7 cap / the claim of both detail entries
    c1 = LL.image_c1(img)
    words = {a: u32(a) for a in range(fc, fc + 0x1000, 4)}
    if LL.image_c2(img):            # without c2_init's patch table (it holds the C1 values on purpose)
        _t, _at = LL.c2_table(img)
        words = {a: w for a, w in words.items() if not _at - 8 <= a < _at + 16 * len(_t) + 4}
    rgb = sorted({w for w in words.values() if 0x09100000 <= w < 0x09400000 and w + LL.CAP5 in words.values()})[0]
    pb = [a for a, w in words.items() if w == rgb and words.get(a + 4) in (rgb, LL.BUF2EX)
          and fc <= words.get(a - 4, 0) < fc + 0x1000 and fc <= words.get(a - 8, 0) < fc + 0x1000]
    assert len(pb) == 1, [hex(a) for a in pb]
    M.append(("T4-10g: PWV7 fetched into the other layout's slot (P_buf7)", pb[0] + 4, None, LL.BUF2EX if c1 else rgb))
    j7 = img.find(struct.pack('<II', PWV7, EXT2)) + B
    assert u32(j7 + 8) in (LL.CAP5, LL.CAP7) and u32(j7 + 12) == LL.E_PWV7
    M.append(("T4-10g: the PWV7 job's cap of the other layout", j7 + 8, None, LL.CAP7 if c1 else LL.CAP5))
    M.append(("T4-10g: the PWV7 job's cap 0x60000 (no layout)", j7 + 8, None, 0x60000))
    ob6 = [a for a, w in words.items() if w == LL.PWV6_SLOT]
    assert len(ob6) == 1
    M.append(("T4-10g: PWV6 fetched one slot early (O_buf6)", ob6[0], None, LL.PWV6_SLOT - LL.CAP6))
    cl = seq(h433, ov, [0xe000, 0x2102, 0x1101, 0x1102, 0x1103, 0x1104, 0x1109, 0x110a, 0x110b, 0x110c])
    M.append(("T4-10g: h433 claim leaves the PWV7 entry's tag", cl + 6, NOP))
    M.append(("T4-10g: h433 claim leaves the PWV5 entry's tag", cl + 14, NOP))
    M.append(("T4-10g: h433 claim leaves the PWV5 entry's pointer", cl + 18, NOP))
    M.append(("pool 0x08d8f024 stock (no cc_wrap)", P_CACHE, None, FA48C))
    return M


def main(argv):
    global total, fails, QUIET
    app = [a for a in argv[1:] if not a.startswith('--')][0]
    img = bytes(open(app, 'rb').read())
    assert LL.image_sepmsg(img), "not a LINK_SEPMSG=1 image"
    global C2STATE
    if '--c2' in argv:                  # the C2 state (no mutants there: they run on the image as built)
        assert LL.image_c2(img), "--c2: not a LINK_C2 image"
        img = LL.c2_state_image(img, block=LL.TEST_BLOCK)
        C2STATE = True
        print("  [C2 state: linklayout.c2_state_image, block %#x]" % LL.TEST_BLOCK)
    print("LINK colour as separate messages (T4-9b)")
    scenarios(img)
    print(f"  {total - fails}/{total} checks passed")
    ok = fails == 0
    if '--mutate' in argv:
        caught, missed = 0, []
        ms = mutants(img)
        benign = [m for m in ms if len(m) > 3 and m[3] == 'benign']
        ms = [m for m in ms if m not in benign]
        for m in ms:
            im = bytearray(img)
            if m[2] is None:
                struct.pack_into('<I', im, m[1] - B, m[3])
            else:
                struct.pack_into('<H', im, m[1] - B, m[2])
            t0, f0 = total, fails
            total = fails = 0
            QUIET = True
            try:
                scenarios(bytes(im))
                hit = fails > 0
            except Exception:
                hit = True
            total, fails = t0, f0
            QUIET = False
            caught += hit
            if not hit:
                missed.append(m[0])
        print(f"  mutants: {caught}/{len(ms)} caught" + (f"; missed: {missed}" if missed else "") +
              f" (not run, redundant by design: {[m[0] for m in benign]})")
        ok = ok and not missed
    print("RESULT:", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
