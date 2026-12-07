"""Unit-test the LINK colour fetch (build_link.py) on the SH-4 interpreter.

The patched app's own bytes are executed: entry = the trampoline at the 0x2b04 request wrapper (0x08b75a30, runs on
every track load, also cached reloads), exit = the jump back to RESUME (0x08b75a3c).  The firmware's dbserver primitives are stubbed (ready, alloc, build, send, wait,
free); the wait stub plays the source player and answers each 0x2c04 request with a reply buffer that holds the
requested ANLZ tag behind a wrapper.  Checked, per scenario:
  * the requests: PWV5/EXT, PWV4/EXT, PWV7/2EX, PWV6/2EX in that order, each built exactly like dbcl_GetParWaveData
    builds its own (F_BUILD(ctx, obj, 0x2c04, 1, [sp]=0); obj+0x18 = id, +0x1c = tag, +0x20 = ext; F_SEND(conn, obj);
    F_WAIT(obj, 0x4f02, &scratch, r7 = &out, [sp] = &out)), FPSCR.PR/SZ clear at every call
  * the copies: each tag byte-exact in its buffer (PWV5 at RGBBUF, PWV4 behind it 4-byte aligned; PWV7 at BUF2EX,
    PWV6 behind it), capped at the buffer budget
  * MYLIST: cleared on entry; then {4, PWV7, PWV6, PWV5, PWV4} with {0, tag, size, ptr} entries, a zero entry for a
    tag that did not come back, and MYGEN one higher; untouched-zero (count 0) and MYGEN unchanged when nothing could
    be asked
  * every reply buffer freed exactly once, the request object never (F_WAIT owns it)
  * hand-back at RESUME: r4..r7 (the caller's arguments), r8..r14, PR and FPSCR as on entry, and the six displaced
    pushes r9..r14 done (so the stock function continues exactly as if never hooked)
Scenarios: full answer (tag at +4 as the NXS2 replies, and at an odd offset), outputs in either order, a source
without colour (PWV5 not answered -> nothing more is asked), a source without 3-band, send failure, link not ready,
no context / no connection, oversize tag, stale MYLIST on entry.
The reply length bounds the parse.  Every reply block also holds bytes past the length F_WAIT
reports (a guard, or the rest of a truncated tag), and no scenario may read one of them; no byte may be written into
the tag buffers outside the expected copies.  Scenarios: a reply shorter than its tag's length (PWV4; one byte
short; PWV5 / PWV7 with the outputs swapped; an oversize PWV4 whose reply holds more than the budget but not the whole
tag) -> failed fetch, entry zero (a part-published tag would draw wrongly; the MK2 drops such a reply); a tag that exactly fills the reply (PWV7, PWV6 swapped, an oversize PWV4 -> capped) -> copied;
a reply under 12 bytes (PWV4, PWV5 = nothing more asked) and an empty one (PWV7, length 0); a tag head past the length
(the tag length word, or the whole fourcc) -> failed fetch, entry zero; a head that just fits but not its tag ->
failed; a tag shorter than its own 12-byte head -> failed; the 256-byte scan window (offset 255 found, 256 not).
Every reply is freed.
Colour fallback: MYLIST names its track -- the cave writes the rekordbox id (r5) into MYOWNER when it clears
MYLIST; every bail (the stock wrapper's own checks: no context, ctx+8 zero, id 0, no output pointer, no connection, link
not ready) publishes MYLIST {4, all zero} + MYGEN (never count 0 for good: a LINK overview would stay black until the next load); every
tag is asked on its own (a failed PWV5 does not skip PWV4 / PWV7 / PWV6); the fetched tag passes the XDJ-1000MK2's own
tag checks (header >= 0x14 and < tag length, the job's entry bytes, count != 0, count x entry bytes <= tag length - header
length) or the fetch failed (entry zero).

usage: verify_link.py <patched app>
"""
import sys, os, struct, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL

APP = sys.argv[1]
B = 0x08000000
IMG = open(APP, 'rb').read()
# a LINK_SEPMSG=1 image fetches the colour in separate waveform-task messages (build_link.py's separate-message
# block): every scenario below runs again there on the tag's separate-message path (verify_link_sep.py: PWV5 / PWV7 through db_pre ->
# h433, PWV4 / PWV6 through ov_rel), plus the routing, the claims / publishes, cc_wrap, the watcher, findtag's groups, the
# two-task runs and the message-order model, and --mutate.  This file's own suite is the LINK_SEPMSG=0 one (the 0x2b04 hook).
import linklayout as _LL
if _LL.image_sepmsg(IMG):
    import verify_link_sep
    _rc = verify_link_sep.main([sys.argv[0]] + [a for a in sys.argv[1:] if not a.startswith('--syms')
                                                 and a not in __import__('symcheck').paths(sys.argv)])
    if '--syms' in sys.argv:            # (Combined) the layout constants against the stage symbols
        import symcheck
        _bad = []
        symcheck.run(sys.argv, {'MYLIST': _LL.MYLIST, 'MYGEN': _LL.MYGEN, 'MYOWNER': _LL.D_OWNER, 's09_link:CAVE': _LL.LCAVE,
                                'MYLIST_LEN': _LL.MYLIST_LEN, 'D_STATE': _LL.D_STATE, 'O_STATE': _LL.O_STATE,
                                'O_OWNER': _LL.O_OWNER, 'DREQ': _LL.DREQ, 'OREQ': _LL.OREQ, 'DDEC': _LL.DDEC,
                                'RGBBUF_CAP': _LL.CAP5 + _LL.CAP4,
                                # the image's LINK layout (its PWV7 fetch job): LINK_C1 = PWV7 in
                                # RGBBUF with the PWV5 cap, PWV6 alone at 0x095fc000; else BUF2EX with both caps
                                **({'C1': 1, 'PWV7_SLOT': int(os.environ.get('RGB_RGBBUF', '0x09200000'), 0),
                                    'PWV7_CAP': _LL.CAP5, 'PWV6_SLOT': _LL.PWV6_SLOT, 'PWV6_CAP': _LL.CAP6}
                                   if _LL.image_c1(IMG) else {'BUF2EX': _LL.BUF2EX, 'BUF2EX_CAP': _LL.CAP7 + _LL.CAP6}),
                                's06_overview:WF_RETRIG': _LL.WF_RETRIG},
                     lambda c, m: (_bad.append(m) if not c else None))
        print("  syms:", "OK" if not _bad else _bad)
        _rc = _rc or (1 if _bad else 0)
    # the stock dbserver ANLZ tag cache fix in the same far page (build_link.py LINK_ANLZFIX):
    # verify_anlzfix.py; a Combined run (--syms) whose s09 symbols say ANLZFIX=1 requires it in the image
    import json as _json, symcheck as _sc, verify_anlzfix
    _req = any(_json.load(open(_p)).get('ANLZFIX') == 1 for _p in _sc.paths(sys.argv))
    _rca = verify_anlzfix.main([sys.argv[0], APP] + [a for a in ('--mutate',) if a in sys.argv] + (['--require'] if _req else []))
    print("RESULT:", "OK" if not (_rc or _rca) else "FAIL", f"(LINK_SEPMSG suite + syms rc {_rc}, ANLZ fix rc {_rca})")
    sys.exit(_rc or _rca)
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]

HOOK, RESUME, CAVE = 0x08b75a30, 0x08b75a3c, 0x080fe200
F_READY, F_ALLOC, F_BUILD, F_SEND, F_WAIT = (u32(a) for a in (0x08b77828, 0x08b77830, 0x08b77834, 0x08b77838, 0x08b7783c))
F_FREE = 0x08c54d72
MYLIST, BUF2EX, RGBBUF = 0x094ff000, 0x095a0000, 0x09200000
RGBBUF = int(os.environ.get('RGB_RGBBUF', hex(RGBBUF)), 0)   # build_link.py's RGB_RGBBUF
MYGEN, GEN0 = MYLIST + 0x44, 41
MYOWNER = MYLIST + 0x48              # +0 the rekordbox id MYLIST is fetched for, +4 key word 0
KEY0 = 0x00010302                    # the caller's key word 0 (player 2's USB, rekordbox track) at its sp+0
MACL0 = 0x2468ace1                   # the caller's MACL (callee-saved in this firmware: the cave must keep it)
LE = lambda s: struct.unpack('<I', s.encode())[0]
PWV7, PWV6, PWV5, PWV4 = LE('PWV7'), LE('PWV6'), LE('PWV5'), LE('PWV4')
EXT2, EXT = 0x00584532, 0x00545845
CAPS = {PWV5: 0xbc000, PWV4: 0x4000, PWV7: 0x5c000, PWV6: 0x4000}
ENTRY = {PWV7: MYLIST + 4, PWV6: MYLIST + 20, PWV5: MYLIST + 36, PWV4: MYLIST + 52}
ORDER = [(PWV5, EXT), (PWV4, EXT), (PWV7, EXT2), (PWV6, EXT2)]
PRSZ = 0x00180000                    # FPSCR.SZ | FPSCR.PR

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


def tag(fourcc, hdr, ebytes, n, seed):
    """An ANLZ tag as the source sends it: big-endian header, then n entries of ebytes."""
    rnd = random.Random(seed)
    body = bytes(rnd.randrange(256) for _ in range(ebytes * n))
    head = fourcc.encode() + struct.pack('>III', hdr, hdr + len(body), ebytes) + struct.pack('>I', n)
    if hdr == 0x18:
        head += struct.pack('>I', 0x00960000)
    assert len(head) == hdr
    return head + body


TAGS = {PWV5: tag('PWV5', 0x18, 2, 1500, 5), PWV4: tag('PWV4', 0x18, 6, 1200, 4),
        PWV7: tag('PWV7', 0x18, 3, 1500, 7), PWV6: tag('PWV6', 0x14, 3, 1200, 6)}

CTX, CONN, RID = 0x0c100000, 0x0c200000, 0x1234
SENT = {i: 0x5e000000 + 0x111 * i for i in range(4, 15)}
GUARD = 0x40                         # bytes behind every reply block (0xee): past the reported length, never to be read


class Reply:
    """A reply that is not simply wrapper + whole tag (the reply-length cases): mem = the bytes in the reply block, also
    those past the reported length (the rest of a truncated tag, a tag head past the length); rlen = the length F_WAIT
    reports."""
    def __init__(self, mem, rlen):
        self.mem, self.rlen = mem, rlen


class Rig:
    def __init__(self, serve=TAGS, prefix=4, swap=False, ready=1, send_rc=0, ctx=CTX, conn=CONN, stale=False, ctx8=1,
                 rid=RID, out6=None, key0=KEY0, sp_id=None, alloc_ok=True):
        self.serve, self.prefix, self.swap = serve, prefix, swap
        self.ready, self.send_rc, self.ctx0 = ready, send_rc, ctx
        self.alloc_ok, self.key0 = alloc_ok, key0
        self.during = None                  # MYLIST / MYOWNER / MYGEN as the first dbserver primitive sees them (mid-fetch)
        c = self.c = CPU(bytearray(IMG))
        self.heap = 0x0c400000
        self.log = {k: [] for k in ('ready', 'alloc', 'build', 'send', 'wait', 'free', 'fp')}
        self.objs, self.replies = [], []
        self.resume = None
        # every read of a reply byte past its reported length is recorded (only while the cave runs)
        self.past, self.overread, self.running = [], [], False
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
        if ctx:
            c.poke32(ctx, conn)
            c.poke32(ctx + 8, ctx8)         # the word the stock wrapper checks (0x08b75a50: the track type)
        c.poke32(MYGEN, GEN0)
        if stale:
            c.poke32(MYLIST, 2)
            for k in range(16):
                c.poke32(MYLIST + 4 + 4 * k, 0xdead0000 + k)
            c.poke32(MYOWNER, 0x777)         # the previous load's owner
        S = lambda a, f: c.stubs.__setitem__(a & 0x1fffffff, f)
        S(F_READY, self.s_ready); S(F_ALLOC, self.s_alloc); S(F_BUILD, self.s_build)
        S(F_SEND, self.s_send); S(F_WAIT, self.s_wait); S(F_FREE, self.s_free); S(RESUME, self.s_resume)
        for i, v in SENT.items():
            c.r[i] = v
        self.rid = rid
        if out6 is not None:
            c.r[6] = out6
        self.out6 = c.r[6]
        c.r[4], c.r[5] = ctx, rid
        c.r[15] = 0x0fff0000
        # the caller FUN_08b79aec's track key at its sp+0 / sp+4 (the wrapper is jsr'd with r5 = @(4,sp), r6 = sp+8)
        self.sp_id = rid if sp_id is None else sp_id
        c.poke32(0x0fff0000, key0); c.poke32(0x0fff0004, self.sp_id)
        c.macl = MACL0
        c.fpscr = PRSZ | 0x00040001        # caller's FPSCR has PR and SZ set: the cave must clear them for its calls
        self.fp0 = c.fpscr
        self.running = True
        c.call(HOOK, max_steps=3_000_000)
        self.running = False

    def malloc(self, n):
        a = self.heap
        self.heap = (self.heap + n + 0x40) & ~0xf
        return a

    def fp(self, who):
        self.log['fp'].append((who, self.c.fpscr & PRSZ))
        if self.during is None:
            c = self.c
            self.during = (c.peek32(MYLIST), c.peek32(MYOWNER), c.peek32(MYOWNER + 4), c.peek32(MYGEN))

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
        self.fp('build')
        self.log['build'].append((c.r[4], c.r[5], c.r[6], c.r[7], c.peek32(c.r[15])))
        c.poke32(c.r[5] + 4, c.r[6] & 0xffff)      # like the real builder: type and descriptor into the object
        c.poke32(c.r[5] + 0x14, 0x02010301)
        c.r[0] = 0xc0                               # the real return value is unrelated to the object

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
        if blob is not None and ORDER_EXT[t] == e:
            if isinstance(blob, Reply):
                data, rlen = blob.mem, blob.rlen
            else:
                data = bytes(range(self.prefix)) + blob      # wrapper bytes, then the tag (deliberately unaligned if odd)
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

    def s_resume(self, c):
        sp = c.r[15]
        self.resume = dict(r=list(c.r), pr=c.pr, fpscr=c.fpscr, pushed=[c.peek32(sp + 4 * k) for k in range(6)], macl=c.macl,
                           key=(c.peek32(sp + 24), c.peek32(sp + 28)))
        c.r[15] = sp + 24                               # pop the six re-done pushes so the emulator's stack check holds


ORDER_EXT = dict(ORDER)


def mylist(c):
    return c.peek32(MYLIST), {t: tuple(c.peek32(ENTRY[t] + 4 * k) for k in range(4)) for t in ENTRY}


def handback(rig, name):
    h = rig.resume
    check(h is not None, f"{name}: never reached RESUME")
    if not h:
        return
    check(h['r'][4] == rig.ctx0, f"{name}: r4 (context) {h['r'][4]:#x} != {rig.ctx0:#x}")
    check(h['r'][5] == rig.rid, f"{name}: r5 (rekordbox id) {h['r'][5]:#x}")
    check(h['r'][6] == rig.out6 and h['r'][7] == SENT[7], f"{name}: r6/r7 (caller's out pointers) not restored")
    check(rig.c.peek32(MYOWNER) == rig.rid, f"{name}: MYLIST's owner {rig.c.peek32(MYOWNER):#x} != the id {rig.rid:#x}")
    want0 = rig.key0 if rig.sp_id == rig.rid else 0xffffffff
    check(rig.c.peek32(MYOWNER + 4) == want0, f"{name}: MYLIST's key word 0 {rig.c.peek32(MYOWNER + 4):#x} != {want0:#x}")
    check(h['macl'] == MACL0, f"{name}: MACL {h['macl']:#x} not the caller's (callee-saved)")
    check(h['key'] == (rig.key0, rig.sp_id), f"{name}: the caller's key on its stack changed {h['key']}")
    if rig.during is not None:
        cnt, own, own0, gen = rig.during
        check(cnt == 0 and own == rig.rid and own0 == want0 and gen == GEN0 + 1,
              f"{name}: mid-fetch MYLIST {cnt}, owner {own:#x}/{own0:#x}, MYGEN {gen} (want 0, this key, {GEN0 + 1}: a fetch start)")
    check(all(h['r'][i] == SENT[i] for i in range(8, 15)), f"{name}: r8..r14 not restored")
    check(h['pushed'] == [SENT[14], SENT[13], SENT[12], SENT[11], SENT[10], SENT[9]],
          f"{name}: displaced pushes {[hex(v) for v in h['pushed']]}")
    check(h['pr'] == RET_SENTINEL, f"{name}: PR {h['pr']:#x} not the caller's")
    check(h['fpscr'] == rig.fp0, f"{name}: FPSCR {h['fpscr']:#x} != entry {rig.fp0:#x}")
    check(all(v == 0 for _, v in rig.log['fp']), f"{name}: FPSCR PR/SZ set at a call: {rig.log['fp']}")


def requests_ok(rig, name, want):
    sends = [(t, e) for (_, _, _, t, e) in rig.log['send']]
    check(sends == want, f"{name}: requests {[(hex(t), hex(e)) for t, e in sends]}")
    for k, (cx, ob, ty, menu, st) in enumerate(rig.log['build']):
        check((cx, ty, menu, st) == (CTX, 0x2c04, 1, 0), f"{name}: build {k} args {cx:#x},{ty:#x},{menu},{st}")
        check(ob == rig.objs[k], f"{name}: build {k} object")
    for k, (cn, ob, rid, t, e) in enumerate(rig.log['send']):
        check(cn == CONN and ob == rig.objs[k] and rid == rig.rid, f"{name}: send {k} conn/obj/id")
    for k, (ob, rt, scr, p7, psp) in enumerate(rig.log['wait']):
        check(ob == rig.objs[k] and rt == 0x4f02, f"{name}: wait {k} obj/resp {rt:#x}")
        check(len({scr, p7, psp}) == 3, f"{name}: wait {k} scratch/out pointers overlap")
    check(all(a == 0x48 for a in rig.log['alloc']), f"{name}: alloc sizes {rig.log['alloc']}")
    check(sorted(rig.log['free']) == sorted(rig.replies), f"{name}: freed {rig.log['free']} != replies {rig.replies}")
    check(not set(rig.log['free']) & set(rig.objs), f"{name}: freed a request object")
    check(not rig.overread, f"{name}: read {len(rig.overread)} reply bytes past the reported length, first at "
                            f"{rig.overread[0] if rig.overread else 0:#x}")


def copies_ok(rig, name, served):
    cnt, ent = mylist(rig.c)
    check(cnt == 4, f"{name}: MYLIST count {cnt}")
    check(rig.c.peek32(MYGEN) == GEN0 + 2, f"{name}: MYGEN {rig.c.peek32(MYGEN)} != {GEN0 + 2} after the fetch start + the publish")
    dst = {}
    l5 = len(served[PWV5]) if PWV5 in served else 0
    l7 = len(served[PWV7]) if PWV7 in served else 0
    dst[PWV5], dst[PWV4] = RGBBUF, RGBBUF + ((min(l5, CAPS[PWV5]) + 3) & ~3)
    dst[PWV7], dst[PWV6] = BUF2EX, BUF2EX + ((min(l7, CAPS[PWV7]) + 3) & ~3)
    want = []
    for t in ENTRY:
        if t in served:
            n = min(len(served[t]), CAPS[t])
            want.append((dst[t], dst[t] + n))
            check(ent[t] == (0, t, n, dst[t]), f"{name}: entry {t:#x} = {[hex(v) for v in ent[t]]}")
            got = bytes(rig.c.rb(dst[t] + i) for i in range(n))
            check(got == served[t][:n], f"{name}: copy of {t:#x} differs")
        else:
            check(ent[t] == (0, 0, 0, 0), f"{name}: entry {t:#x} should be empty: {[hex(v) for v in ent[t]]}")
    # the cave writes nothing into the tag buffers but the expected copies: no byte past a copy's length, none
    # for a failed fetch
    bufs = ((RGBBUF, RGBBUF + CAPS[PWV5] + CAPS[PWV4]), (BUF2EX, BUF2EX + CAPS[PWV7] + CAPS[PWV6]))
    stray = [a for a, n, _ in rig.c.writes
             if any(lo <= a < hi for lo, hi in bufs) and not any(lo <= a and a + n <= hi for lo, hi in want)]
    check(not stray, f"{name}: {len(stray)} bytes written into the tag buffers outside the copies, first at "
                     f"{stray[0] if stray else 0:#x}")


# --- static: trampoline and stock continuation
check([u16(HOOK + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009] and u32(HOOK + 8) == CAVE,
      "trampoline at dbcl_GetParWaveData")
check(u16(RESUME) == 0x4f22 and u16(RESUME + 2) == 0x7fec, "stock code at RESUME (sts.l pr; add #-20,r15)")
check([u16(a) for a in (0x08b775f4, 0x08b775f6)] == [0x2f86, 0x2f96], "dbcl_GetParWaveData no longer hooked")
check(u32(0x08c54d84) == 0x08c52942, "free thunk target")

# --- full answer, as the NXS2 replies (tag 4 bytes into the buffer), and at an odd offset, and outputs swapped
for name, kw in (("full", {}), ("odd offset", dict(prefix=11)), ("outputs swapped", dict(swap=True)),
                 ("stale MYLIST", dict(stale=True))):
    rig = Rig(**kw)
    requests_ok(rig, name, ORDER)
    copies_ok(rig, name, TAGS)
    handback(rig, name)

# --- a source without colour: nothing answered -> every tag asked on its own, list settled empty
rig = Rig(serve={}, stale=True)
requests_ok(rig, "no colour", ORDER); copies_ok(rig, "no colour", {}); handback(rig, "no colour")

# --- a source without 3-band (old analysis): RGB tags only
s = {PWV5: TAGS[PWV5], PWV4: TAGS[PWV4]}
rig = Rig(serve=s)
requests_ok(rig, "no 3-band", ORDER); copies_ok(rig, "no 3-band", s); handback(rig, "no 3-band")

# --- oversize tag: capped at its budget
big = tag('PWV4', 0x18, 6, 3000, 9)             # 18024 B > the 0x4000 PWV4 budget
s = dict(TAGS); s[PWV4] = big
rig = Rig(serve=s)
requests_ok(rig, "oversize", ORDER); copies_ok(rig, "oversize", s); handback(rig, "oversize")

# --- the reply length bounds the parse.  Each case: the replies as served (Reply = block
# bytes + reported length; the block also holds the bytes past the length, so a parse that ignores the length would
# find / copy them) and what must be copied (a tag absent from it = a failed fetch: entry zero, nothing written).
PFX = bytes(range(4))                            # the NXS2's 4-byte wrapper in front of the tag
t4, t5, t6, t7 = TAGS[PWV4], TAGS[PWV5], TAGS[PWV6], TAGS[PWV7]
t7_short = t7[:8] + struct.pack('>I', 8) + t7[12:]   # PWV7 whose tag length (8) is shorter than its own 12-byte head
t4_big = tag('PWV4', 0x18, 6, 3000, 9)           # 18024 B, over the 0x4000 PWV4 budget
T37 = [
    # a reply shorter than its tag's length -> failed fetch, entry zero (the expected result; the MK2
    # drops such a reply too); not published in part (the RGB overview would stay black on a short PWV4)
    ("PWV4 truncated", {PWV4: Reply(PFX + t4, 4 + 5001)}, {PWV4: None}, {}),
    ("PWV4 one byte short", {PWV4: Reply(PFX + t4, 4 + len(t4) - 1)}, {PWV4: None}, {}),
    ("PWV5 truncated, outputs swapped", {PWV5: Reply(PFX + t5, 4 + 1001)}, {PWV5: None}, dict(swap=True)),
    ("PWV7 one byte short, outputs swapped", {PWV7: Reply(PFX + t7, 4 + len(t7) - 1)}, {PWV7: None}, dict(swap=True)),
    # ... also when the reply holds more than the budget, but not the whole (oversize) tag
    ("PWV4 truncated past its budget", {PWV4: Reply(PFX + t4_big, 4 + 17000)}, {PWV4: None}, {}),
    # the whole tag exactly fills the reply (length - offset == tag length): copied; and an oversize tag that the reply
    # holds whole: capped at the budget
    ("PWV7 exactly fills the reply", {PWV7: Reply(PFX + t7, 4 + len(t7))}, {PWV7: t7}, {}),
    ("PWV6 exactly fills the reply, outputs swapped", {PWV6: Reply(PFX + t6, 4 + len(t6))}, {PWV6: t6}, dict(swap=True)),
    ("PWV4 oversize, exactly fills the reply", {PWV4: Reply(PFX + t4_big, 4 + len(t4_big))}, {PWV4: t4_big}, {}),
    # a reply under 12 bytes / empty: no tag head fits -> failed fetch (PWV5 failing: nothing more is asked)
    ("PWV4 reply of 11 bytes", {PWV4: Reply(PFX + t4, 11)}, {PWV4: None}, {}),
    ("PWV5 reply of 11 bytes", {PWV5: Reply(PFX + t5, 11)}, {PWV5: None}, {}),
    ("PWV7 reply of 0 bytes", {PWV7: Reply(PFX + t7, 0)}, {PWV7: None}, {}),
    # the tag's 12-byte head runs past the length (its tag length word; the whole fourcc) -> failed fetch
    ("PWV6 head past the length", {PWV6: Reply(bytes(range(16)) + t6, 24)}, {PWV6: None}, {}),
    ("PWV4 fourcc past the length", {PWV4: Reply(bytes(range(40)) + t4, 30)}, {PWV4: None}, {}),
    # the head just fits (offset + 12 == length) but the tag does not -> failed; one byte less: the head does not fit
    ("PWV6 head just fits", {PWV6: Reply(PFX + t6, 16)}, {PWV6: None}, {}),
    ("PWV6 head one byte short", {PWV6: Reply(PFX + t6, 15)}, {PWV6: None}, {}),
    # a tag shorter than its own head is no tag
    ("PWV7 tag length 8", {PWV7: t7_short}, {PWV7: None}, {}),
    # the 256-byte scan window: a tag at offset 255 is found, one at 256 is not
    ("PWV4 at offset 255", {PWV4: Reply(bytes(range(255)) + t4, 255 + len(t4))}, {PWV4: t4}, {}),
    ("PWV4 at offset 256", {PWV4: Reply(bytes(range(256)) + t4, 256 + len(t4))}, {PWV4: None}, {}),
]
for name, change, copied, kw in T37:
    s, want = dict(TAGS), dict(TAGS)
    s.update(change)
    for t, v in copied.items():
        if v is None:
            del want[t]
        else:
            want[t] = v
    rig = Rig(serve=s, **kw)
    requests_ok(rig, name, ORDER)                       # (a failed PWV5 does not end the fetch)
    copies_ok(rig, name, want)
    handback(rig, name)

# --- send fails: no wait, no free; a failed F_SEND is the link, not the tag: nothing more is asked
# (one leaked request object at most per load, as the stock wrapper), MYLIST published all zero
rig = Rig(send_rc=1, stale=True)
check(len(rig.log['send']) == 1 and len(rig.log['alloc']) == 1 and rig.log['wait'] == [] and rig.log['free'] == [],
      f"send fails: one send, nothing more asked, no wait, no free ({len(rig.log['send'])} sends)")
copies_ok(rig, "send fails", {}); handback(rig, "send fails")
# --- alloc fails: no build / send; nothing more is asked
rig = Rig(alloc_ok=False, stale=True)
check(len(rig.log['alloc']) == 1 and rig.log['build'] == [] and rig.log['send'] == [] and rig.log['free'] == [],
      f"alloc fails: one alloc, nothing built / sent ({len(rig.log['alloc'])} allocs)")
copies_ok(rig, "alloc fails", {}); handback(rig, "alloc fails")
# --- a reply without a buffer (an error answer for one tag) is the tag's: the others are still asked
rig = Rig(serve={PWV4: TAGS[PWV4], PWV6: TAGS[PWV6]})
requests_ok(rig, "no buffer for PWV5 / PWV7", ORDER); copies_ok(rig, "no buffer for PWV5 / PWV7", {PWV4: TAGS[PWV4], PWV6: TAGS[PWV6]})
handback(rig, "no buffer for PWV5 / PWV7")

# --- nothing can be asked (the stock wrapper's own bail checks, in its order: no context, ctx+8 zero, id 0, no output
# pointer, no connection, link not ready) -> no requests, and MYLIST published all zero with MYGEN one higher
# and its owner = the id: every view settles on its fallback (never count 0 for good: a LINK overview would stay black until the
# next load)
for name, kw in (("link not ready", dict(ready=0)), ("no context", dict(ctx=0)), ("no connection", dict(conn=0)),
                 ("ctx+8 zero (track type)", dict(ctx8=0)), ("rekordbox id 0", dict(rid=0)),
                 ("no output pointer (r6 0)", dict(out6=0))):
    rig = Rig(stale=True, **kw)
    check(rig.log['alloc'] == [] and rig.log['send'] == [], f"{name}: requests were made")
    cnt, ent = mylist(rig.c)
    check(cnt == 4 and all(v == (0, 0, 0, 0) for v in ent.values()), f"{name}: MYLIST published all zero ({cnt})")
    check(rig.c.peek32(MYGEN) == GEN0 + 2, f"{name}: MYGEN two higher (the fetch start + the publish)")
    check((name == "link not ready") == bool(rig.log['ready']), f"{name}: ready check calls {rig.log['ready']}")
    handback(rig, name)

# --- the XDJ-1000MK2's own tag checks on each fetched tag's head (FUN_092cbcc8 / FUN_092cbf56): header length
# < tag length, count != 0, count x entry bytes <= tag length - header length; + the header holds the count (>= 0x14),
# the entry bytes are the job's (PWV5 2, PWV4 6, PWV7 / PWV6 3).  A tag that fails is a failed fetch (entry zero); the
# others are still asked and copied.
def mk_tag(fourcc, hdr, eb_field, n, tlen=None, seed=3, eb_data=None):
    rnd = random.Random(seed)
    body = bytes(rnd.randrange(256) for _ in range((eb_data or eb_field) * n))
    tl = hdr + len(body) if tlen is None else tlen
    head = fourcc.encode() + struct.pack('>III', hdr, tl, eb_field) + struct.pack('>I', n)
    head += bytes(max(0, hdr - len(head)))
    return head[:max(hdr, 20)] + body


MK2C = [
    ("PWV5 header = tag length", PWV5, mk_tag('PWV5', 0x18, 2, 0, tlen=0x18) + bytes(8), False),
    ("PWV5 count 0", PWV5, mk_tag('PWV5', 0x18, 2, 0, tlen=0x18 + 20) + bytes(20), False),
    ("PWV5 header 0x30 > tag length 0x20 (count 4: the payload would wrap)", PWV5,
     b'PWV5' + struct.pack('>IIII', 0x30, 0x20, 2, 4) + bytes(12), False),
    ("PWV5 entry bytes 3", PWV5, mk_tag('PWV5', 0x18, 3, 100), False),
    ("PWV5 entry bytes 0x10002 (the MK2 reads the u16 at +0xe: 2)", PWV5, mk_tag('PWV5', 0x18, 0x10002, 100, eb_data=2), True),
    ("PWV4 tag length one byte short of the entries", PWV4, mk_tag('PWV4', 0x18, 6, 1200, tlen=0x18 + 7199) + b'\0', False),
    ("PWV4 entry bytes 4", PWV4, mk_tag('PWV4', 0x18, 4, 1200), False),
    ("PWV4 header 0x10", PWV4, mk_tag('PWV4', 0x10, 6, 1200), False),
    ("PWV6 header 0x14 (its own): fine", PWV6, mk_tag('PWV6', 0x14, 3, 1200), True),
    ("PWV6 count 0x40000000 (count x 3 wraps 32 bits)", PWV6,
     b'PWV6' + struct.pack('>IIII', 0x14, 0x14 + 3600, 3, 0x40000000) + bytes(3600), False),
    ("PWV7 entry bytes 2", PWV7, mk_tag('PWV7', 0x18, 2, 1500), False),
    ("PWV7 tag length 19 (no room for the count)", PWV7, mk_tag('PWV7', 0x14, 3, 0, tlen=19)[:19], False),
]
for name, t, blob, ok_ in MK2C:
    s, want = dict(TAGS), dict(TAGS)
    s[t] = blob
    if ok_:
        want[t] = blob
    else:
        del want[t]
    rig = Rig(serve=s)
    requests_ok(rig, "MK2 checks: " + name, ORDER)
    copies_ok(rig, "MK2 checks: " + name, want)
    handback(rig, "MK2 checks: " + name)
# a failing PWV5 does not end the fetch: a source with PWV4 / PWV7 / PWV6 but a broken PWV5
s = dict(TAGS); s[PWV5] = mk_tag('PWV5', 0x18, 3, 100)
want = dict(TAGS); del want[PWV5]
rig = Rig(serve=s)
requests_ok(rig, "broken PWV5", ORDER); copies_ok(rig, "broken PWV5", want); handback(rig, "broken PWV5")
check(rig.c.peek32(ENTRY[PWV4] + 12) == RGBBUF, "broken PWV5: PWV4 at the start of RGBBUF (no PWV5 copy in front)")

# --- MYLIST's owner is the whole track key.  Key word 0 is read from the caller's stack (its sp+0)
# only when its sp+4 holds the id the wrapper got in r5 (the caller's own layout); otherwise 0xffffffff (no request key has
# it: MYLIST then reads as another track's).  The caller's stack is only read.
for name, kw in (("key word 0 own media", dict(key0=0x00010300)), ("key word 0 player 3's SD", dict(key0=0x00010203)),
                 ("the caller's sp+4 is not the id", dict(sp_id=RID + 1)), ("bail (link not ready) keeps the key", dict(ready=0))):
    rig = Rig(**kw)
    handback(rig, "key: " + name)
# the static facts the hook relies on (build_link.py asserts them at build time): the wrapper's one caller FUN_08b79aec
# builds the key at its sp+0 / sp+4 and calls the wrapper with r5 = @(4,sp), r6 = sp+8, nothing pushed in between
KEYCALL = [(0x08b79b06, 0x64f3), (0x08b79b16, 0x470b), (0x08b79b20, 0x64f3), (0x08b79b24, 0x470b), (0x08b79b6e, 0xd737),
           (0x08b79b70, 0x66f3), (0x08b79b72, 0x55f1), (0x08b79b74, 0x7608), (0x08b79b76, 0x470b), (0x08b79b78, 0x64b3)]
check(all(u16(a) == v for a, v in KEYCALL) and (u32(0x08b79c1c), u32(0x08b79c24), u32(0x08b79c4c)) == (0x08cfb35a, 0x08cfb37a, HOOK),
      "the 0x2b04 caller's key layout (sp+0 word 0, sp+4 the id, r6 = sp+8) is the stock one")
_lits, _i = [], IMG.find(struct.pack('<I', HOOK))
while _i >= 0:
    if _i % 4 == 0:
        _lits.append(B + _i)
    _i = IMG.find(struct.pack('<I', HOOK), _i + 1)
check(_lits == [0x08b79c4c], f"the 0x2b04 wrapper has one caller (literals {[hex(x) for x in _lits]})")

# --- the fopen helper FUN_08c544a4 must be the stock one.  A hook there (build_2ex.py's .2EX self-loader, a trampoline
# over 0x08c544a4..0x08c544b0) would run in the DB server's cue cache, and in 3Band the loader's unaligned section walk
# would crash the GUI of a player serving LINK.  No stage may hook it.
FOPEN_STOCK = bytes.fromhex('d62fe62f224fbe933c3f736dbdd7')     # mov.l r13,@-r15 ; mov.l r14,@-r15 ; sts.l pr,@-r15 ; ...
check(IMG[0x08c544a4 - B:0x08c544b2 - B] == FOPEN_STOCK,
      "fopen helper 0x08c544a4..0x08c544b2 not stock (%s): the .2EX self-loader's hook (LINK-serving hang)"
      % IMG[0x08c544a4 - B:0x08c544b2 - B].hex())

# the constants above against the stage symbols, when Combined passes them (--syms)
import symcheck
symcheck.run(sys.argv, {'MYLIST': MYLIST, 'BUF2EX': BUF2EX, 'RGBBUF': RGBBUF, 'MYGEN': MYGEN, 'MYOWNER': MYOWNER,
                        's09_link:CAVE': CAVE, 'RGBBUF_CAP': CAPS[PWV5] + CAPS[PWV4], 'BUF2EX_CAP': CAPS[PWV7] + CAPS[PWV6]}, check)
print(f"  {total - fails}/{total} checks passed")
print("RESULT:", "OK" if fails == 0 else "FAIL")
sys.exit(1 if fails else 0)
