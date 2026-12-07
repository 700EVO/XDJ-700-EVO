"""verify_anlzfix.py: the stock dbserver ANLZ tag cache fix of build_link.py (LINK_ANLZFIX=1, in the
LINK_SEPMSG=1 far page): ac_hit (pool word 0x08d02a3c of FUN_08d02738, stock FUN_08d0555a) and ac_merge (pool word
0x08d02a44, stock FUN_08d048de), on the SH-4 interpreter with the image's own bytes.

  static   both pool words point into the LINK far page (and nothing else of FUN_08d02738's code / pool, FUN_08d043b0,
           FUN_08d048de, FUN_08d04928, FUN_08d0555a differs from the stock 700); their literal users are exactly
           0x08d0284a / 0x08d028aa and 0x08d02894 / 0x08d029fc; no delay slot of the two caves holds a PC-relative load,
           mova or a branch
  units    ac_hit / ac_merge called directly on a synthetic cache, the stock FUN_08d0555a / FUN_08d04928 / FUN_08d048de /
           memcpy / memset / wcscmp running for real: the refresh only when E holds the extension and W does not (and r14
           is a cache), the merge of DAT / EXT / named slots into W at the same slot index, the pass-throughs (E == 0,
           another id), no write past a slot, names compared to their NUL; FPSCR PR/SZ clear at every call, r8..r14 / MACL
           kept, the stack balanced, every access aligned (the interpreter raises on an unaligned one)
  e2e      the stock tag getter FUN_08d02738 itself (and its lookup FUN_08d043b0, add FUN_08d0452c, evict FUN_08d04e18, the
           ext conversion FUN_08d04316) for whole track loads: the loader FUN_08d08e04 and the tag read FUN_08d02e18 played
           by stubs that model the firmware (a load resets W, FUN_08d0510e for real, and loads the one
           extension; the read looks in W).  With the stock pool words the 3Band reload fails (the defect reproduces:
           the harness is meaningful) and the copy back leaks; with the fix every tag read finds this track's tag, no
           buffer is owned twice (no double free at the eviction), none is freed twice and none leaks on this path
  orders   a mid-track RGB -> 3Band switch's request orders on that model: the detail-first order
           loses PWV6 on a stock-pool server (E1), the overview-first order (O-F2) gets both (E2), a
           second switch loses PWV7 on a stock server (E3), the fix serves every order (E4)
  mutants  --mutate: planted faults in the two caves, each must fail a check
usage: verify_anlzfix.py <patched app> [--mutate] [--require]
  --require  fail when the image has no fix (both pool words stock); without it such an image (LINK_ANLZFIX=0 /
             LINK_SEPMSG=0) passes with a note"""
import sys, os, struct, hashlib, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, EmuError

B = 0x08000000
HIT_POOL, MERGE_POOL = 0x08d02a3c, 0x08d02a44
CHECK, BACK, COPY, MEMCPY, GETTER, LOOKUP = 0x08d0555a, 0x08d048de, 0x08d04928, 0x08e1d2e0, 0x08d02738, 0x08d043b0
RESET, LOADER, TAGREAD, ADD, CLEAN, ERRLOG = 0x08d0510e, 0x08d08e04, 0x08d02e18, 0x08d0452c, 0x08d0a04c, 0x08c54480
IDF0, IDF1, MALLOC, FREE = 0x08d08848, 0x08d088be, 0x08c54d44, 0x08c54d72
MAGIC, MAGIC2 = 0xbfa14c7e, 0x9768a153
WOFF, ESIZE = 0x478, 0x193c
DST, EST, DREG, EREG, DLEN, ELEN, SLOT, STRIDE = 0x270, 0xe10, 0x210, 0xdb0, 0xba0, 0x394, 0x1144, 0x2a8
STOCK_SHA = {(0x08d02738, 0x08d02a54): '802bf0c5492c4157ae144b1e2c6932297f5a41b9050a12f9730d755a6c26a2a9',
             (0x08d043b0, 0x08d04630): '14f784807f5bf805d363a0ab3c28210d3ff53d15734de619c41b0864e837c836',
             (0x08d048de, 0x08d048fa): 'b544ad5fa7fa90139e4a2f2b6fb5b3fa217b06af6ee4ba832cce6a6b0cc001b5',
             (0x08d04928, 0x08d04c94): '3404d03aed68763020096e3388d9929733d270664e036b9c0ddc99d7f305ccaa',
             (0x08d0555a, 0x08d05678): '4d9f19b89c355f87720c8983be1f80e609043ca3d8d7564c33cfa3939642ae78'}
PRSZ = 0x00180000
MACL0 = 0x2468ace1
SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 14)}
CACHE, EBASE, NAMEBUF, SP0 = 0x0c800000, 0x0c900000, 0x0c7f0000, 0x0fff0000
WATCH = (CHECK, COPY, MEMCPY, BACK)
EXTW = {'DAT': 0x00544144, 'EXT': 0x00545845, '2EX': 0x00584532}   # the ext words the 0x2c04 request carries

total = fails = 0
QUIET = False
FAILS = []


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        FAILS.append(msg)
        if not QUIET:
            print("  FAIL:", msg)


def u16(img, a):
    return struct.unpack_from('<H', img, a - B)[0]


def u32(img, a):
    return struct.unpack_from('<I', img, a - B)[0]


def labels(img):
    return dict(ac_hit=u32(img, HIT_POOL), ac_merge=u32(img, MERGE_POOL))


def wname(s):
    """a slot name: UTF-16, NUL padded to 10 bytes"""
    b = s.encode('utf-16-le')
    return b + bytes(10 - len(b))


class Rig:
    def __init__(self, img):
        self.img = img
        c = self.c = CPU(bytearray(img))
        c.r[15] = SP0
        self.calls = []            # (callee, r4, r5, r6, fpscr & PRSZ, len(c.writes))
        orig = c.step

        def step():
            p = c.pc & 0x1fffffff
            if p in WATCH:
                self.calls.append((p, c.r[4], c.r[5], c.r[6], c.fpscr & PRSZ, len(c.writes), c.pr))
            orig()
        c.step = step

    def mem(self, a, n):
        return bytes(self.c.rb(a + i) for i in range(n))

    def put(self, a, data):
        for i, b in enumerate(data):
            self.c.wb(a + i, b)

    def zero(self, a, n):
        self.put(a, bytes(n))

    def call(self, entry, args, r14=None, steps=3_000_000):
        c = self.c
        for i, v in SENT.items():
            c.r[i] = v
        c.r[14] = r14 if r14 is not None else 0x5e000eee
        c.macl = MACL0
        c.fpscr = PRSZ | 0x00040001
        c.r[15] = SP0
        self.calls = []
        c.writes = []
        r0 = c.call(entry, args=args, max_steps=steps)
        keep = all(c.r[i] == v for i, v in SENT.items()) and c.r[14] == (r14 if r14 is not None else 0x5e000eee)
        return r0, keep and c.macl == MACL0


def mk_entry(rig, at, rid, dat=0, ext=0, slots=(), seed=1):
    """an entry {id, DAT state, EXT state, slots [(index, name, state)]}; region / slot bodies random (a loaded look)"""
    rnd = random.Random(seed)
    rig.zero(at, ESIZE)
    rig.c.poke32(at, rid[0]); rig.c.poke32(at + 4, rid[1])
    if dat:
        rig.put(at + DREG, bytes(rnd.randrange(256) for _ in range(DLEN)))
    rig.c.poke32(at + DST, dat)
    if ext:
        rig.put(at + EREG, bytes(rnd.randrange(256) for _ in range(ELEN)))
    rig.c.poke32(at + EST, ext)
    for i, nm, st in slots:
        s = at + SLOT + i * STRIDE
        rig.put(s, bytes(rnd.randrange(256) for _ in range(STRIDE)))
        rig.put(s, wname(nm))
        rig.c.poke32(s + 0x6c, st)


def mk_cache(rig):
    rig.zero(CACHE, 0x1e00)
    rig.c.poke32(CACHE, MAGIC); rig.c.poke32(CACHE + 0x1db8, MAGIC2)


def name_ptr(rig, s):
    rig.zero(NAMEBUF, 16)
    rig.put(NAMEBUF, s.encode('utf-16-le'))
    return NAMEBUF


def fp_ok(rig, name):
    bad = [(hex(a), hex(f)) for a, _, _, _, f, _, _ in rig.calls if f]
    check(not bad, f"{name}: FPSCR PR/SZ set at a call {bad}")


# ================================================================================================ static
def delay_scan(img, lo, hi):
    """the linear code lo..hi: every delayed branch's slot (no PC-relative load / mova / branch / rts there)"""
    bad = []
    for a in range(lo, hi, 2):
        w = u16(img, a)
        delayed = w >> 12 in (0xa, 0xb) or w >> 8 in (0x8d, 0x8f) or w & 0xf0ff in (0x402b, 0x400b, 0x0023, 0x0003) or \
            w in (0x000b, 0x002b)
        if delayed:
            s = u16(img, a + 2)
            if s >> 12 in (0x9, 0xd, 0xa, 0xb) or s >> 8 in (0xc7, 0x89, 0x8b, 0x8d, 0x8f, 0xc3) or \
                    s & 0xf0ff in (0x402b, 0x400b, 0x0023, 0x0003, 0x400e, 0x4007) or s in (0x000b, 0x002b):
                bad.append((hex(a), hex(w), hex(s)))
    return bad


def lit_users(img, pool, lo=0x08d00000, hi=0x08e00000):
    out = []
    for pc in range(lo, hi, 2):
        w = u16(img, pc)
        if w >> 12 == 0xd and (((pc + 4) & ~3) + (w & 0xff) * 4) == pool:
            out.append(pc)
    return out


def code_end(img, lo):
    """the end of the two caves: the `jmp @r0; nop` that tail-jumps ac_merge to the stock copy back"""
    for a in range(lo, lo + 0x400, 2):
        if u16(img, a) == 0x402b and u16(img, a + 2) == 0x0009 and u16(img, a + 4) == WOFF:
            return a + 4
    return None


def static(img):
    L = labels(img)
    fc = L['ac_hit'] & ~0xfff
    db_pre = u32(img, 0x08b7ab58)
    check(fc == db_pre & ~0xfff and fc >= 0x091bd788 and L['ac_hit'] < L['ac_merge'] < fc + 0x1000,
          f"ac_hit {L['ac_hit']:#x} / ac_merge {L['ac_merge']:#x} in the LINK far page {db_pre & ~0xfff:#x}")
    st = bytearray(img)
    struct.pack_into('<I', st, HIT_POOL - B, CHECK)
    struct.pack_into('<I', st, MERGE_POOL - B, BACK)
    for (lo, hi), h in STOCK_SHA.items():
        check(hashlib.sha256(bytes(st[lo - B:hi - B])).hexdigest() == h, f"stock bytes {lo:#x}..{hi:#x} (the two pool words aside)")
    check(lit_users(img, HIT_POOL) == [0x08d0284a, 0x08d028aa], "pool 0x08d02a3c: users 0x08d0284a / 0x08d028aa")
    check(lit_users(img, MERGE_POOL) == [0x08d02894, 0x08d029fc], "pool 0x08d02a44: users 0x08d02894 / 0x08d029fc")
    end = code_end(img, L['ac_hit'])
    check(end is not None, "the caves end with jmp @r0 (to the stock copy back) before their pool")
    bad = delay_scan(img, L['ac_hit'], end or L['ac_hit'] + 0x200)
    check(not bad, f"delay slots of ac_hit / ac_merge: {bad}")
    lits = {u32(img, a) for a in range((end or 0) & ~3, ((end or 0) & ~3) + 0x40, 4)} if end else set()
    check({CHECK, COPY, BACK, MEMCPY, MAGIC} <= lits, "the caves' pool: FUN_08d0555a, FUN_08d04928, FUN_08d048de, memcpy, magic")


# ================================================================================================ units
W = CACHE + WOFF
E = EBASE
ID1, ID2 = (0x11110001, 0x00010302), (0x22220002, 0x00010302)


def hit_case(img, name, e_slots, w_slots, ext='2EX', want=1, want_copy=False, e_ext=1, w_ext=1, r14=CACHE, magic=True):
    rig = Rig(img)
    mk_cache(rig)
    if not magic:
        rig.c.poke32(CACHE, 0x12345678)
    mk_entry(rig, E, ID1, ext=e_ext, slots=e_slots, seed=11)
    mk_entry(rig, W, ID1, ext=w_ext, slots=w_slots, seed=22)
    w0, e0 = rig.mem(W, ESIZE), rig.mem(E, ESIZE)
    r0, keep = rig.call(labels(img)['ac_hit'], (E, name_ptr(rig, ext)), r14=r14)
    check(r0 == want, f"ac_hit {name}: returns {r0:#x} (want {want})")
    check(keep, f"ac_hit {name}: r8..r14 / MACL not kept")
    copies = [x for x in rig.calls if x[0] == COPY]
    check(len(copies) == (1 if want_copy else 0), f"ac_hit {name}: {len(copies)} E -> W refreshes (want {int(want_copy)})")
    if want_copy and copies:
        check(copies[0][1:3] == (W, E), f"ac_hit {name}: refresh args {copies[0][1]:#x}, {copies[0][2]:#x} != W, E")
        for i, nm, st in e_slots:
            s = SLOT + i * STRIDE
            check(rig.mem(W + s, STRIDE)[:0x6c] == rig.mem(E + s, STRIDE)[:0x6c] and rig.c.peek32(W + s + 0x6c) == st,
                  f"ac_hit {name}: W slot {i} = E's")
    if not want_copy:
        check(rig.mem(W, ESIZE) == w0, f"ac_hit {name}: W changed")
    check(rig.mem(E, ESIZE) == e0, f"ac_hit {name}: E changed")
    checks = [x for x in rig.calls if x[0] == CHECK]
    check(checks and checks[0][1:3] == (E, NAMEBUF), f"ac_hit {name}: the stock check runs on E first")
    fp_ok(rig, f"ac_hit {name}")


def merge_case(img, name, e, w, eid=ID1, e_at=E, want_dat=False, want_ext=False, want_slots=(), seed_zero=None):
    """e / w: dict(dat=, ext=, slots=); want_slots: the W slot indices E's same slot is copied into"""
    rig = Rig(img)
    mk_cache(rig)
    if e_at:
        mk_entry(rig, e_at, eid, seed=33, **e)
    mk_entry(rig, W, ID1, seed=44, **w)
    if seed_zero:                  # address 0 holding an entry-like block (an E == 0 pass-through must never read it)
        mk_entry(rig, 0, ID1, seed=55, **seed_zero)
    w0 = rig.mem(W, ESIZE)
    e0 = rig.mem(e_at, ESIZE) if e_at else None
    r0, keep = rig.call(labels(img)['ac_merge'], (W, e_at))
    check(keep, f"ac_merge {name}: r8..r14 / MACL not kept")
    backs = [x for x in rig.calls if x[0] == BACK]
    check(len(backs) == 1 and backs[0][1:3] == (W, e_at) and backs[0][6] == 0x0ffffff0,
          f"ac_merge {name}: the stock copy back FUN_08d048de(W, E) once, PR the caller's ({backs})")
    nw = backs[0][5] if backs else len(rig.c.writes)
    ours = [(a, n) for a, n, v in rig.c.writes[:nw] if not SP0 - 0x400 <= a < SP0]
    inW = lambda a: W & 0x1fffffff <= a < (W + ESIZE) & 0x1fffffff
    check(all(inW(a) for a, n in ours), f"ac_merge {name}: a write outside W before the stock call "
                                         f"{[hex(a) for a, n in ours if not inW(a)][:4]}")
    if not (want_dat or want_ext or want_slots):
        check(not ours, f"ac_merge {name}: {len(ours)} writes before the stock call (want none)")
        return rig
    # W after the merge = what the stock copy back saw: rebuild it from the write log up to the stock call
    wm = bytearray(w0)
    for a, n, v in rig.c.writes[:nw]:
        if inW(a):
            wm[a - (W & 0x1fffffff):a - (W & 0x1fffffff) + n] = v.to_bytes(n, 'little')
    exp = bytearray(w0)
    if want_dat:
        exp[DREG:DREG + DLEN] = e0[DREG:DREG + DLEN]
    if want_ext:
        exp[EREG:EREG + ELEN] = e0[EREG:EREG + ELEN]
    for i in want_slots:
        s = SLOT + i * STRIDE
        exp[s:s + STRIDE] = e0[s:s + STRIDE]
    check(bytes(wm) == bytes(exp), f"ac_merge {name}: W before the stock copy back "
                                   f"(first difference at +{next((k for k in range(ESIZE) if wm[k] != exp[k]), -1):#x})")
    # the stock copy back then rewrites E from W: E keeps every loaded part (its own bytes / pointers)
    e1 = rig.mem(e_at, ESIZE)
    if want_dat:
        check(e1[DST:DST + 4] == e0[DST:DST + 4] and rig.c.peek32(e_at + DST) == 1, f"ac_merge {name}: E keeps DAT")
    if want_ext:
        check(rig.c.peek32(e_at + EST) == 1 and e1[EREG + 0x190:EREG + 0x1b0] == e0[EREG + 0x190:EREG + 0x1b0],
              f"ac_merge {name}: E keeps EXT (state, buffer list)")
    fp_ok(rig, f"ac_merge {name}")
    return rig


def units(img):
    s2ex = [(0, '2EX', 1)]
    hit_case(img, "1 E{EXT,2EX} W{EXT}: refresh", s2ex, [], want=1, want_copy=True)
    hit_case(img, "2 E{EXT} W{EXT}, 2EX: no refresh", [], [], want=0)
    hit_case(img, "3 E,W {EXT,2EX}: no refresh", s2ex, s2ex, want=1)
    hit_case(img, "3b W slot named, state 0", s2ex, [(0, '2EX', 0)], want=1, want_copy=True)
    hit_case(img, "3c E slot state 2 (failed)", [(0, '2EX', 2)], [], want=2)
    hit_case(img, "3d slot 1", [(1, '2EX', 1)], [], want=1, want_copy=True)
    hit_case(img, "3e ext EXT, E has W lacks", [], [], ext='EXT', want=1, want_copy=True, w_ext=0)
    hit_case(img, "9 r14 not a cache (magic)", s2ex, [], want=1, magic=False)
    merge_case(img, "4 W{2EX} E{DAT,EXT}", dict(dat=1, ext=1), dict(slots=[(0, '2EX', 1)]), want_dat=True, want_ext=True)
    merge_case(img, "4b E slot 1 -> W slot 1 (same index)", dict(ext=1, slots=[(1, 'EX3', 1)]),
               dict(ext=1, slots=[(0, '2EX', 1)]), want_slots=(1,))
    merge_case(img, "4c W{EXT} E{EXT,2EX}", dict(ext=1, slots=[(0, '2EX', 1)]), dict(ext=1), want_slots=(0,))
    merge_case(img, "5 E == 0", {}, dict(ext=1), e_at=0, seed_zero=dict(dat=1, ext=1, slots=[(0, '2EX', 1)]))
    merge_case(img, "6 another id", dict(dat=1, ext=1, slots=[(0, '2EX', 1)]), dict(ext=1), eid=ID2)
    merge_case(img, "6b id word 1 differs", dict(dat=1), dict(ext=1), eid=(ID1[0], ID1[1] ^ 0x100))
    merge_case(img, "7 W slots all named", dict(slots=[(0, 'EX4', 1)]),
               dict(slots=[(0, 'AAA', 1), (1, 'BBB', 1), (2, 'CCC', 1)]))
    merge_case(img, "8 names differ in the 3rd char", dict(slots=[(0, '2EX', 1)]), dict(slots=[(1, '2EY', 1)]),
               want_slots=(0,))
    merge_case(img, "10 W has the name in another slot", dict(slots=[(0, '2EX', 1)]), dict(slots=[(2, '2EX', 0)]))
    merge_case(img, "11 E DAT failed (2), EXT in both", dict(dat=2, ext=1), dict(ext=1))
    merge_case(img, "12 E slot state 2", dict(slots=[(0, '2EX', 2)]), dict(ext=1))
    merge_case(img, "14 DAT and EXT in both (W's own)", dict(dat=1, ext=1), dict(dat=1, ext=1))
    merge_case(img, "13 4-char names differ in the 4th", dict(slots=[(0, 'ABCD', 1)]), dict(slots=[(1, 'ABCE', 1)]),
               want_slots=(0,))


# ================================================================================================ e2e
class Cache:
    """FUN_08d02738 run for real on a cache; the loader / the tag read played by stubs that model the firmware"""

    def __init__(self, img):
        self.rig = r = Rig(img)
        mk_cache(r)
        c = r.c
        self.heap = 0x0d000000
        self.bufs = {}              # tag buffer -> (track, ext)
        self.freed = []
        self.reads = []             # (track, ext, ok, consistent)
        self.cur = None
        S = lambda a, f: c.stubs.__setitem__(a & 0x1fffffff, f)
        S(IDF0, lambda c: setattr_r0(c, c.peek32(c.r[4])))
        S(IDF1, lambda c: setattr_r0(c, c.peek32(c.r[4] + 4)))
        S(MALLOC, self.s_malloc); S(FREE, self.s_free); S(LOADER, self.s_load); S(TAGREAD, self.s_read)
        S(CLEAN, lambda c: setattr_r0(c, 0)); S(ERRLOG, lambda c: setattr_r0(c, 0))

    def s_malloc(self, c):
        a = self.heap
        self.heap += (c.r[4] + 0x3f) & ~0xf
        for k in range(0, c.r[4], 4):
            c.poke32(a + k, 0)
        c.r[0] = a

    def s_free(self, c):
        self.freed.append(c.r[4])

    def nested(self, entry, args):
        c = self.rig.c
        save = (list(c.r), c.pr, c.pc, c.T, c.fpscr, c.macl)
        c.r[15] = (c.r[15] - 0x200) & ~3
        c.call(entry, args=args, max_steps=10_000_000, pr=0x0ffffe00)
        c.r[:], c.pr, c.pc, c.T, c.fpscr, c.macl = save[0], save[1], save[2], save[3], save[4], save[5]

    def s_load(self, c):
        """FUN_08d08e04(cache, key, ...): W reset (FUN_08d0510e, for real), then the one asked extension loaded"""
        cache = c.r[4]
        w = cache + WOFF
        self.nested(RESET, (w,))
        trk, ext = self.cur
        buf = self.heap
        self.heap += 0x100
        self.bufs[buf] = (trk, ext)
        if ext == 'DAT':
            c.poke32(w + DST, 1); c.poke32(w + 0xbac, 1); c.poke32(w + 0xbbc, buf)
        elif ext == 'EXT':
            c.poke32(w + EST, 1); c.poke32(w + 0xf40, 1); c.poke32(w + 0xf50, buf)
        else:
            for i in range(3):
                s = w + SLOT + i * STRIDE
                if c.peek32(s) & 0xffff == 0:
                    for k, b in enumerate(wname(ext)):
                        c.wb(s + k, b)
                    c.poke32(s + 0x6c, 1); c.poke32(s + 0xa4, 1); c.poke32(s + 0xb4, buf)
                    break
        c.r[0] = 0

    def tagbuf(self, at, ext):
        c = self.rig.c
        if ext == 'DAT':
            return c.peek32(at + 0xbbc) if c.peek32(at + DST) == 1 else None
        if ext == 'EXT':
            return c.peek32(at + 0xf50) if c.peek32(at + EST) == 1 else None
        for i in range(3):
            s = at + SLOT + i * STRIDE
            if self.rig.mem(s, 10) == wname(ext):
                return c.peek32(s + 0xb4) if c.peek32(s + 0x6c) == 1 else None
        return None

    def s_read(self, c):
        """FUN_08d02e18(cache, ...): the tag from W (0 when W does not hold the extension)"""
        trk, ext = self.cur
        b = self.tagbuf(c.r[4] + WOFF, ext)
        self.reads.append((trk, ext, b is not None, b is not None and self.bufs.get(b) == (trk, ext)))
        c.r[0] = 0x1000 if b is not None else 0

    def get(self, trk, ext):
        """one 0x2c04 tag request: FUN_08d02738(cache, key, x, ext word, [sp] 3 nonzero args)"""
        c = self.rig.c
        self.cur = (trk, ext)
        key = 0x0c7e0000 + 0x10 * trk
        c.poke32(key, 0x1000 + trk); c.poke32(key + 4, 0x00010302)
        for k in range(3):
            c.poke32(SP0 + 4 * k, 0x0c7d0000 + 4 * k)
        r0, keep = self.rig.call(GETTER, (CACHE, key, 0x0c7c0000, EXTW[ext]), r14=0x5e000eee, steps=50_000_000)
        return r0, keep

    def entries(self):
        c = self.rig.c
        n = c.peek32(CACHE + 0x464)
        return [c.peek32(CACHE + 0x468 + 4 * i) for i in range(n)]

    def owned(self):
        """every tag buffer an entry holds (DAT list, EXT list, each named slot's list), with its holders"""
        c, own = self.rig.c, {}
        for e in self.entries():
            lists = [(e + 0xbac, e + 0xbbc), (e + 0xf40, e + 0xf50)]
            lists += [(e + SLOT + i * STRIDE + 0xa4, e + SLOT + i * STRIDE + 0xb4) for i in range(3)
                      if c.peek32(e + SLOT + i * STRIDE) & 0xffff]
            for cnt, p in lists:
                for k in range(min(c.peek32(cnt), 16)):
                    b = c.peek32(p + 16 * k)
                    if b in self.bufs:
                        own.setdefault(b, []).append(hex(e))
        return own


def setattr_r0(c, v):
    c.r[0] = v & 0xffffffff


def load3band(cc, trk):
    """a 3Band load's tag requests in the order the player issues them: the detail PWV7, the overview
    PWV4 + PWV6 (an EXT load between the two .2EX reads), PWV5 (the RGB fallback / colour change), the cue path's DAT"""
    out = []
    for ext in ('2EX', 'EXT', '2EX', 'EXT', 'DAT', '2EX'):
        out.append(cc.get(trk, ext))
    return out


def e2e(img, stock=False):
    im = bytearray(img)
    if stock:
        struct.pack_into('<I', im, HIT_POOL - B, CHECK)
        struct.pack_into('<I', im, MERGE_POOL - B, BACK)
    cc = Cache(bytes(im))
    res = []
    res += load3band(cc, 1)               # S4: a fresh 3Band load
    res += load3band(cc, 1)               # R1: the same track again (cached)
    res += load3band(cc, 2)               # another track
    res += load3band(cc, 1)               # back: FUN_08d043b0's E -> W on the switch
    for t in (3, 4, 5, 6):                # the 4-entry cache full: evictions (FUN_08d04e18 frees)
        res += load3band(cc, t)
    res += load3band(cc, 6)
    keep = all(k for _, k in res)
    bad = [(t, e) for t, e, ok, cons in cc.reads if not ok]
    wrong = [(t, e) for t, e, ok, cons in cc.reads if ok and not cons]
    own = cc.owned()
    twice = {hex(b): h for b, h in own.items() if len(h) > 1}
    dfree = sorted({hex(b) for b in cc.freed if b in cc.bufs and cc.freed.count(b) > 1})
    leak = [hex(b) for b in cc.bufs if b not in own and b not in cc.freed]
    tfree = len([b for b in cc.freed if b in cc.bufs])
    return dict(keep=keep, bad=bad, wrong=wrong, twice=twice, dfree=dfree, leak=leak, reads=len(cc.reads), tfree=tfree,
                entries=len(cc.entries()))


def e2e_suite(img):
    s = e2e(img, stock=True)
    check(s['bad'], f"e2e stock pools: the defect reproduces (a tag read finds W without the extension): {len(s['bad'])} "
                    f"failed reads (the harness models D1)")
    check(s['leak'], f"e2e stock pools: the copy back drops tag buffers (leak {len(s['leak'])}) (the harness models the leak)")
    f = e2e(img)
    check(f['keep'], "e2e: FUN_08d02738's caller registers / MACL kept")
    check(not f['bad'], f"e2e: every tag read finds its extension in W ({len(f['bad'])} of {f['reads']} failed: {f['bad'][:6]})")
    check(not f['wrong'], f"e2e: every tag read is this track's tag ({f['wrong'][:6]})")
    check(not f['twice'], f"e2e: a tag buffer held by two entries / slots (double free at the eviction): {f['twice']}")
    check(not f['dfree'], f"e2e: freed twice {f['dfree']}")
    check(not f['leak'], f"e2e: tag buffers dropped without a free on this path: {len(f['leak'])}")
    check(f['entries'] == 4 and f['tfree'] == 6, f"e2e: the 4-entry cache evicted tracks 1 / 2 with their 3 tag buffers each "
                                                 f"(entries {f['entries']}, tag frees {f['tfree']})")


def orders(img, stock, steps):
    """ one track's requests on one cache, step by step: [(step name, [(ext, read ok)])]"""
    im = bytearray(img)
    if stock:
        struct.pack_into('<I', im, HIT_POOL - B, CHECK)
        struct.pack_into('<I', im, MERGE_POOL - B, BACK)
    cc = Cache(bytes(im))
    out = []
    for name, seq in steps:
        n0 = len(cc.reads)
        for ext in seq:
            cc.get(1, ext)
        out.append([ok for t, e, ok, cons in cc.reads[n0:]])
    return out


def orders_suite(img):
    """(E1..E4) a mid-track RGB -> 3Band switch over LINK, as the source's
    dbserver sees it: the track was loaded in RGB (2004 = .DAT, PWV4 + PWV5 = .EXT), then the switch's four requests.  The
    detail-first order PWV7 (.2EX), 2004 (.DAT), PWV4 (.EXT), PWV6 (.2EX) loses PWV6 on a stock-pool
    server (a source without LINK_ANLZFIX); O-F2's order 2004, PWV4, PWV6, PWV7 (= the load-time order)
    gets both; a second switch on the same track loses PWV7 on a stock server whatever the order (only the
    server fix S0 helps); with ac_hit / ac_merge every order gets every tag."""
    import itertools
    load = ('load RGB', ('DAT', 'EXT', 'EXT'))
    old = ('switch, detail first', ('2EX', 'DAT', 'EXT', '2EX'))
    new = ('switch, overview first (O-F2)', ('DAT', 'EXT', '2EX', '2EX'))
    e1 = orders(img, True, [load, old])
    check(e1 == [[True] * 3, [True, True, True, False]], f"E1: stock pools, detail first: PWV6 comes back empty ({e1})")
    e2 = orders(img, True, [load, new])
    check(e2 == [[True] * 3, [True] * 4], f"E2: stock pools, overview first (O-F2): PWV6 and PWV7 both served ({e2})")
    e3 = orders(img, True, [load, new, ('RGB', ('EXT',)), ('3Band again', ('2EX',))])
    check(e3[3] == [False], f"E3: stock pools, a second switch on the same track: PWV7 empty (S0 needed) ({e3})")
    bad = []
    for perm in sorted(set(itertools.permutations(('DAT', 'EXT', '2EX', '2EX')))):
        r = orders(img, False, [load, ('switch', perm), ('RGB', ('EXT',)), ('3Band again', ('2EX',))])
        if not all(all(x) for x in r):
            bad.append((perm, r))
    check(not bad, f"E4: with ac_hit / ac_merge every switch order serves every tag, a second switch too ({bad[:3]})")


def scenarios(img):
    static(img)
    units(img)
    e2e_suite(img)
    orders_suite(img)


# ================================================================================================ mutants
def mutants(img):
    L = labels(img)
    h, m = L['ac_hit'], L['ac_merge']
    end = code_end(img, h)

    def find(lo, hi, pat, nth=0):
        hits = [a for a in range(lo, hi, 2) if all(p is None or u16(img, a + 2 * i) == p for i, p in enumerate(pat))]
        assert len(hits) > nth, (hex(lo), pat, hits)
        return hits[nth]

    def word(v):
        return next(a for a in range(end, end + 0x20, 2) if u16(img, a) == v)
    NOP = 0x0009
    M = []
    M.append(("hit: no W-state check (refresh every time)", find(h, m, [0x8801, None], 1) + 2, NOP))
    M.append(("hit: no state == 1 check on E", find(h, m, [0x8801, None], 0) + 2, NOP))
    M.append(("hit: no magic check", find(h, m, [0x3120, None]) + 2, NOP))
    M.append(("hit: W offset 0x470", word(WOFF), 0x470))
    M.append(("hit: returns the W check / copy result", find(h, m, [0x60a3, 0x6af6]), NOP))
    M.append(("merge: no id check (word 0)", find(m, end, [0x3100, None], 0) + 2, NOP))
    M.append(("merge: no id check (word 1)", find(m, end, [0x3100, None], 1) + 2, NOP))
    M.append(("merge: no E == 0 guard", m + 2, NOP))
    M.append(("merge: never merges (id word 1 forced different)", find(m, end, [0x5151]), 0xe1ff))
    M.append(("merge: EXT state offset 0xe14", word(0xe10), 0xe14))
    M.append(("merge: EXT region length 0x390", word(0x394), 0x390))
    M.append(("merge: DAT region length 0xb9c", word(0xba0), 0xb9c))
    M.append(("merge: DAT copied while W holds it", find(m, end, [0x018e, 0x31d0, None], 0) + 4, NOP))
    M.append(("merge: slot stride 0x2a4", word(0x2a8), 0x2a4))
    M.append(("merge: copy into a named W slot", find(m, end, [0x6151, 0x2118, None]) + 4, NOP))
    M.append(("merge: slot state ignored", find(m, end, [0x014e, 0x31d0, None]) + 4, NOP))
    M.append(("merge: name compared on 1 char", find(m, end, [0xe305]), 0xe301))
    M.append(("merge: W's other slots not searched", find(m, end, [0xe703]), 0xe701))
    M.append(("merge: no FPSCR clear before memcpy", find(m, end, [0x416a], 0), NOP))
    M.append(("hit: no FPSCR clear before the check", find(h, m, [0x416a], 0), NOP))
    return M


def main(argv):
    global total, fails, QUIET
    app = [a for a in argv[1:] if not a.startswith('--')][0]
    img = bytes(open(app, 'rb').read())
    print("ANLZ tag cache fix (T4-10f D1)")
    p1, p2 = u32(img, HIT_POOL), u32(img, MERGE_POOL)
    if (p1, p2) == (CHECK, BACK):
        print("  not in this image (both pool words stock: LINK_ANLZFIX=0 or LINK_SEPMSG=0)")
        ok = '--require' not in argv
        print("RESULT:", "OK" if ok else "FAIL (--require)")
        return 0 if ok else 1
    if p1 == CHECK or p2 == BACK:
        print(f"  FAIL: only one of the two pool words patched ({p1:#x}, {p2:#x})")
        print("RESULT: FAIL")
        return 1
    scenarios(img)
    print(f"  {total - fails}/{total} checks passed")
    ok = fails == 0
    if '--mutate' in argv:
        caught, missed = 0, []
        ms = mutants(img)
        for name, a, v in ms:
            im = bytearray(img)
            struct.pack_into('<H', im, a - B, v)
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
                missed.append(name)
        print(f"  mutants: {caught}/{len(ms)} caught" + (f"; missed: {missed}" if missed else ""))
        ok = ok and not missed
    print("RESULT:", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
