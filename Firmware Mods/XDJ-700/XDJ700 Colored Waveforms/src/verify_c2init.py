"""verify_c2init.py: build_link.py's LINK_C2 code on the SH-4 interpreter, the image's own bytes.

  static   the boot pool word 0x08cb8970 -> c2_init in the LINK far page (its one load 0x08cb87d2 kept); the patch table
           ('C2TB' .. 'C2TE') = linklayout.C2_PATCH entry for entry (name -> address by its own rule, the image's C1 value,
           the C2 value / block offset, the kind); every loaded literal of RGBBUF / BUF5 / BUF7 is in the table; TAG_MAX =
           0x200000 in tagok; the guard's pool word 0x08d033d8 -> tg_guard, FUN_08d02e18's path bytes and error exit stock;
           a non-readout image keeps edbmalloc's MM_alloc pool word and the UTILITY version getter stock
  c2_init  run with the stock creation, edbmalloc and the free thunk stubbed: success (r0 kept, ONE edbmalloc(0x420000) with
           FPSCR PR/SZ clear, AFTER the creation and before any patch write; exactly the table's words written = the
           linklayout.c2_state_image model; C2_STATE = 'C2OK' + the block, written last; r8..r14 / stack kept); every
           fallback writes no patch word and names its reason: creation failed (1), no 'INIT' (2), each of the 13 words not
           the image's (3, and no allocation), no block (4), an unaligned block (5, freed)
  guard    FUN_08d02e18's own first-copy path run from 0x08d0320c (frame built as the function's): edbmalloc NULL -> the
           function's error exit (r0 = -1, the size and count outputs zeroed, nothing freed, no write below 0x1000); the
           stock pool word on the same run hands memset address 0 (the defect, so the harness is meaningful); a real
           block -> the stock memset (block, 0, size) and back to 0x08d03230; NULL from any other return address -> the
           stock memset (unchanged)
  readout  (a LINK_C2_READOUT image only) rd_alloc keeps the low-water mark, rd_ver's text, the bounded free-list walk
  --mutate planted faults in c2_init / the table / tagok / tg_guard, each must fail a check
usage: verify_c2init.py <patched app> [--mutate]"""
import sys, os, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, EmuError, RET_SENTINEL
import linklayout as LL

B = 0x08000000
PRSZ = 0x00180000
SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}
BLOCK = 0x0c94a000
SP0 = 0x0fff0000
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


def u32(img, a):
    return struct.unpack_from('<I', img, a - B)[0]


def u16(img, a):
    return struct.unpack_from('<H', img, a - B)[0]


def litidx(img):
    L = {}
    for o in range(0, len(img) - 1, 2):
        w = img[o] | img[o + 1] << 8
        if w >> 12 == 0xd:
            L.setdefault(((B + o + 4) & ~3) + (w & 0xff) * 4, []).append(B + o)
    return L


def far_page(img):
    return u32(img, LL.EDB_CREATE_POOL) & ~0xfff


# ================================================================================================ static
def expected_table(img, L):
    """the table as linklayout.C2_PATCH says it must be, each address found by its own rule (not from the table)"""
    fp = far_page(img)

    def desc(cc, t, eb):
        hits = [i for i in range(0, len(img) - 19, 4) if struct.unpack_from('<II', img, i) == (cc, t) and
                struct.unpack_from('<I', img, i + 16)[0] == eb]
        return B + hits[0] if len(hits) == 1 else None
    d5, d7 = desc(0x080fff00, LL.PWV5, 2), desc(0x080fff60, LL.PWV7, 3)
    if d5 is None or d7 is None:
        return None, "refresh descriptors"
    buf5, buf7 = u32(img, d5 + 8), u32(img, d7 + 8)
    # the band3 page = findtag's page (findtag's first halfword 0xe2ff at +0x1f00): the page holding the RGB / band3 literals
    pages = [p for p in range(0x080f0000, B + len(img) - 0x2000, 0x1000) if u16(img, p + 0x1f00) == 0xe2ff]
    if len(pages) != 1:
        return None, f"findtag page {pages}"
    b3 = pages[0]
    lits = lambda v: [a for a in range(b3, b3 + 0x2000, 4) if u32(img, a) == v and L.get(a)]
    rgb5, b37 = lits(buf5), lits(buf7)
    kmax = [a + 4 for a in range(b3, b3 + 0x2000, 4) if u32(img, a) == 0x0ff00000 and u32(img, a + 8) == 0x01000000 and
            u32(img, a + 4) in (LL.TAG_MAX_C1, LL.TAG_MAX_C2)]
    if len(rgb5) != 1 or len(b37) != 1 or len(kmax) != 1:
        return None, f"renderer literals {rgb5} {b37} {kmax}"
    # the far page's fetch words: the J5 / J7 job records, P_buf5 / P_buf7 (the D group's ftc destinations), O_buf4 / O_buf6
    jobs = {}
    for t, ext, ent, eb in ((LL.PWV5, 0x00545845, LL.E_PWV5, 2), (LL.PWV7, 0x00584532, LL.E_PWV7, 3)):
        h = [a for a in range(fp, fp + 0x1000 - 20, 4) if (u32(img, a), u32(img, a + 4), u32(img, a + 12), u32(img, a + 16)) ==
             (t, ext, ent, eb)]
        if len(h) != 1:
            return None, f"job {t:#x}: {h}"
        jobs[t] = h[0]
    o4 = [a for a in range(fp, fp + 0x1000 - 20, 4) if L.get(a) and u32(img, a) == LL.PWV6_SLOT - 0 and False]
    # P_buf5 / P_buf7: the two consecutive literals right after the pointer to J7 (P_j5, P_j7, P_buf5, P_buf7 in h433's pool)
    pj = [a for a in range(fp, fp + 0x1000 - 20, 4) if u32(img, a) == jobs[LL.PWV5] and u32(img, a + 4) == jobs[LL.PWV7]]
    if len(pj) != 1:
        return None, f"h433's P_j5 / P_j7 {pj}"
    pb5, pb7 = pj[0] + 8, pj[0] + 12
    rgbbuf = u32(img, pb5)
    ob = [a for a in range(fp, fp + 0x1000 - 20, 4) if u32(img, a) == rgbbuf + LL.CAP5 and u32(img, a + 4) == LL.PWV6_SLOT]
    if len(ob) != 1:
        return None, f"ov_rel's O_buf4 / O_buf6 {ob}"
    addr = dict(P_buf5=pb5, P_buf7=pb7, J5_cap=jobs[LL.PWV5] + 8, J7_cap=jobs[LL.PWV7] + 8, desc5_buf=d5 + 8,
                desc5_room=d5 + 12, desc7_buf=d7 + 8, desc7_room=d7 + 12, rgb_buf5=rgb5[0], band3_buf7=b37[0],
                O_buf4=ob[0], O_buf6=ob[0] + 4, K_max=kmax[0])
    want = []
    for name, kind, v2 in LL.C2_PATCH:
        a = addr[name]
        v1 = u32(img, a)
        want.append((a, v1, v1 if v2 is None else v2, LL.C2_KIND[kind], name))
    return want, dict(rgbbuf=rgbbuf, buf5=buf5, buf7=buf7, b3=b3, fp=fp)


def static(img):
    QUIET or print("static")
    L = litidx(img)
    fp = far_page(img)
    c2i = u32(img, LL.EDB_CREATE_POOL)
    check(fp <= c2i < fp + 0x1000 and fp >= 0x09000000 and L.get(LL.EDB_CREATE_POOL) == [LL.EDB_CREATE_LOAD] and
          u16(img, LL.EDB_CREATE_LOAD + 4) == 0x420b,
          f"boot pool word 0x08cb8970 -> c2_init {c2i:#x} in the far page {fp:#x}, its one load 0x08cb87d2 (jsr @r2)")
    t = LL.c2_table(img)
    check(t is not None, "the patch table ('C2TB' .. 'C2TE')")
    if t is None:
        return None
    tab, at = t
    check(fp <= at < fp + 0x1000, f"the table in the far page ({at:#x})")
    want, info = expected_table(img, L)
    check(want is not None, f"every patch word found by its own rule ({info if want is None else 'ok'})")
    if want is None:
        return None
    check(len(tab) == len(want), f"{len(tab)} table entries (want {len(want)})")
    for got, w in zip(tab, want):
        check(tuple(got) == w[:4], f"table {w[4]}: {[hex(x) for x in got]} (want {[hex(x) for x in w[:4]]})")
    # the C2 values against the layout rules (not just the spec list): caps <= slot, rooms >= caps, all < TAG_MAX
    g = {w[4]: got for got, w in zip(tab, want)}
    try:
        caps = (g['J5_cap'][2], g['J7_cap'][2])
        rooms = (g['desc5_room'][2], g['desc7_room'][2])
        offs = (g['P_buf5'][2], g['P_buf7'][2], g['desc5_buf'][2], g['desc7_buf'][2], g['rgb_buf5'][2], g['band3_buf7'][2])
        check(caps[0] >= 24 + 2 * LL.COLS_60 and caps[1] >= 24 + 3 * LL.COLS_60 and rooms[0] >= caps[0] and
              rooms[1] >= caps[1] and max(caps + rooms) < LL.TAG_MAX_C2,
              f"C2 caps {[hex(c) for c in caps]} hold 60:00, rooms {[hex(r) for r in rooms]} >= caps, all < 0x200000")
        check(offs == (LL.C2_S, LL.C2_S, LL.C2_R5, LL.C2_R7, LL.C2_R5, LL.C2_R7) and
              LL.C2_S + max(caps) <= LL.C2_R5 and LL.C2_R5 + rooms[0] <= LL.C2_R7 and LL.C2_R7 + rooms[1] <= LL.C2_BLOCK,
              "slot / R5 / R7 offsets disjoint inside the block (the fetch and the RGB / band3 renderers agree)")
        check(all(g[k][3] == 0 for k in ('O_buf4', 'O_buf6', 'K_max')) and g['K_max'][1] == LL.TAG_MAX_C2,
              f"PWV4 / PWV6 slots and TAG_MAX verified only; TAG_MAX {g['K_max'][1]:#x} = 0x200000")
    except KeyError as e:
        check(False, f"table entry missing {e}")
    # every loaded literal of a C1 address the block replaces is a table word
    tw = {a for a, *_ in tab}
    stray = [hex(a) for a in L if a - B + 4 <= len(img) and u32(img, a) in (info['rgbbuf'], info['buf5'], info['buf7'])
             and a not in tw]
    check(not stray, f"loaded literals of RGBBUF / BUF5 / BUF7 outside the table: {stray}")
    # the guard
    tg = u32(img, LL.TG_MEMSET_POOL)
    check(fp <= tg < fp + 0x1000 and tuple(L.get(LL.TG_MEMSET_POOL, [])) == LL.TG_USERS and
          u32(img, 0x08d033d4) == LL.EDB_MALLOC,
          f"guard: FUN_08d02e18's memset pool word -> tg_guard {tg:#x} (loads 0x08d03210 / 0x08d03278)")
    import hashlib
    check(img[0x08d0320c - B:0x08d03232 - B].hex() == STOCK_PATH1 and
          hashlib.sha256(img[0x08d03384 - B:0x08d033c8 - B]).hexdigest() == STOCK_EXIT and
          [u16(img, LL.TG_ERR), u16(img, LL.TG_ERR + 2)] == [0xa003, 0xecff],
          "guard: the first-copy path and the error exit are the stock bytes")
    ro = u32(img, LL.EDB_MM_POOL) != LL.EDB_MM_ALLOC
    if not ro:
        # stock here, or another stage's getter outside the far page: in Combined the
        # Tweaks s15f VERSION TEXT owns this word ("Ver 2.0 EVO"); never rd_ver
        uv = u32(img, 0x08dd1a84)
        check(uv == 0x08ddf518 or not (fp <= uv < fp + 0x1000),
              f"not a readout build: the UTILITY version getter is stock or another stage's, not in the far page ({uv:#x})")
    else:
        check(fp <= u32(img, LL.EDB_MM_POOL) < fp + 0x1000 and fp <= u32(img, 0x08dd1a84) < fp + 0x1000,
              "readout build: rd_alloc / rd_ver in the far page")
    return dict(tab=tab, c2_init=c2i, tg=tg, readout=ro, **info)


STOCK_PATH1 = '71de047471d90b4e422d03647f90fe016a0754e000e5422169d1d2661927160f0b496a4754e0'
STOCK_EXIT = '1c391dff07b02a870bca0d5b45d503f1a63c1f76bd37c7ad778520c8ba2a4f9d'


# ================================================================================================ c2_init
SEMID = 0x0000000a                 # the pool's semaphore id at boot (pool + 0x20)
sem = lambda c: c.peek32(LL.EDB_POOL + LL.EDB_SEM)


class Rig:
    def __init__(self, img, create_rc=0, init=True, block=BLOCK, mm_through=False):
        self.img = img
        c = self.c = CPU(bytearray(img))
        self.log = []
        self.create_rc, self.init, self.block = create_rc, init, block
        S = lambda a, f: c.stubs.__setitem__(a & 0x1fffffff, f)
        S(LL.EDB_CREATE, self.s_create)
        S(LL.EDB_MALLOC, self.s_alloc)
        S(LL.EDB_FREE_THUNK, self.s_free)
        for k in range(0, 0x24, 4):
            c.poke32(LL.EDB_POOL + k, 0)
        c.poke32(LL.EDB_POOL + LL.EDB_SEM, SEMID)

    def s_create(self, c):
        self.log.append(('create', len(c.writes)))
        if self.init:
            c.poke32(LL.EDB_POOL + 0x18, LL.INIT_WORD)
            c.poke32(LL.EDB_POOL + 0x10, 0x01000000)
        c.r[0] = self.create_rc & 0xffffffff

    def s_alloc(self, c):
        self.log.append(('alloc', c.r[4], c.fpscr & PRSZ, len(c.writes), c.peek32(LL.EDB_POOL + LL.EDB_SEM)))
        c.r[0] = self.block

    def s_free(self, c):
        self.log.append(('free', c.r[4], len(c.writes), c.peek32(LL.EDB_POOL + LL.EDB_SEM)))

    def run(self, entry):
        c = self.c
        for i, v in SENT.items():
            c.r[i] = v
        c.r[15] = SP0
        c.fpscr = PRSZ | 0x00040001
        c.writes = []
        r0 = c.call(entry, max_steps=200_000)
        keep = all(c.r[i] == v for i, v in SENT.items())
        return r0, keep


def c2init_units(img, st):
    QUIET or print("c2_init")
    tab, entry = st['tab'], st['c2_init']
    model = LL.c2_state_image(img, block=BLOCK)
    patch_addrs = {a for a, v1, v2, k in tab if k}
    state = lambda c: tuple(c.peek32(LL.C2_STATE + 4 * k) for k in range(4))
    nonstack = lambda c: [(a, n) for a, n, _ in c.writes if not SP0 - 0x100 <= a < SP0]
    # success
    rig = Rig(img)
    r0, keep = rig.run(entry)
    c = rig.c
    al = [e for e in rig.log if e[0] == 'alloc']
    cr = [i for i, e in enumerate(rig.log) if e[0] == 'create']
    check(r0 == 0 and keep, f"success: r0 = the creation's 0 ({r0:#x}), r8..r14 kept ({keep})")
    check(cr == [0] and len(al) == 1 and al[0][1] == LL.C2_BLOCK and al[0][2] == 0,
          f"success: the creation first, then ONE edbmalloc({LL.C2_BLOCK:#x}) with FPSCR PR/SZ clear: {rig.log}")
    check(al and al[0][4] == 0 and sem(c) == SEMID,
          f"success: the pool's semaphore word 0 during edbmalloc (no semaphore wait before the kernel runs), restored "
          f"after ({[hex(e[4]) for e in al]}, now {sem(c):#x})")
    pw = [i for i, (a, n, _) in enumerate(c.writes) if a in patch_addrs]
    check(al and pw and min(pw) >= al[0][3], "success: the block is allocated before any patch word is written")
    check(bytes(c.img) == model, "success: the image = linklayout.c2_state_image (exactly the table's words rewritten)")
    s = state(c)
    check(s[0] == LL.C2_OK and s[1] == BLOCK, f"success: C2_STATE 'C2OK' + the block ({[hex(x) for x in s]})")
    sw = [i for i, (a, n, _) in enumerate(c.writes) if a == LL.C2_STATE and _ == LL.C2_OK]
    check(sw and max(pw) < sw[-1], "success: 'C2OK' written after the last patch word")
    other = [hex(a) for a, n in nonstack(c) if a not in patch_addrs and not LL.C2_STATE <= a < LL.C2_STATE + 0x10
             and a != LL.EDB_POOL + LL.EDB_SEM]
    check(not other, f"success: no write outside the patch words, C2_STATE and the stack: {other[:6]}")
    # fallbacks
    def fallback(name, reason, want_alloc, **kw):
        rig = Rig(img, **{k: v for k, v in kw.items() if k in ('create_rc', 'init', 'block')})
        if 'poke' in kw:
            a, v = kw['poke']
            rig.c.poke32(a, v)
        img0 = bytes(rig.c.img)
        r0, keep = rig.run(entry)
        c = rig.c
        al = [e for e in rig.log if e[0] == 'alloc']
        s = state(c)
        check(r0 == (kw.get('create_rc', 0) & 0xffffffff) and keep, f"{name}: r0 the creation's result, registers kept")
        check(bytes(c.img) == img0, f"{name}: no patch word written (C1 as built)")
        check(s[0] == LL.C1_REASON | reason and s[1] == 0, f"{name}: C2_STATE C1 reason {reason} ({[hex(x) for x in s]})")
        check(len(al) == want_alloc, f"{name}: {len(al)} edbmalloc calls (want {want_alloc})")
        check(sem(c) == SEMID and all(e[4] == 0 for e in al), f"{name}: the semaphore word restored ({sem(c):#x}), 0 in "
              f"every call")
        return rig
    fallback("creation failed (-1)", 1, 0, create_rc=-1)
    fallback("no 'INIT'", 2, 0, init=False)
    for a, v1, v2, k in tab:
        fallback(f"word {a:#x} not the image's", 3, 0, poke=(a, v1 ^ 0x10))
    fallback("no block", 4, 1, block=0)
    r = fallback("unaligned block", 5, 1, block=BLOCK + 2)
    check([(e[1], e[3]) for e in r.log if e[0] == 'free'] == [(BLOCK + 2, 0)],
          "unaligned block: given back (edbfree thunk), the semaphore word 0 during the free")


# ================================================================================================ the tag guard
FRAME = 0x0ffe0000                 # r15 inside FUN_08d02e18 (its 120 bytes of locals, then mach, macl, pr, r14..r9)
OUTSZ, COUNTP, PTRSLOT = 0x0c010000, 0x0c010010, 0x0c010020


def guard_run(img, alloc_ret, size=0x1000):
    c = CPU(bytearray(img))
    log = []
    S = lambda a, f: c.stubs.__setitem__(a & 0x1fffffff, f)

    def s_alloc(c):
        log.append(('alloc', c.r[4]))
        c.r[0] = alloc_ret

    def s_memset(c):
        log.append(('memset', c.r[4], c.r[5], c.r[6], c.pr))

    def s_free(c):
        log.append(('free', c.r[4]))
    S(LL.EDB_MALLOC, s_alloc)
    S(LL.TG_MEMSET, s_memset)
    S(0x08c52942, s_free)
    S(0x08e1d2e0, lambda c: log.append(('memcpy', c.r[4])))
    r15 = FRAME
    c.r[15] = r15
    for k in range(0, 0xa4, 4):
        c.poke32(r15 + k, 0)
    c.poke32(r15 + 0x9c, PTRSLOT)          # -> the copy pointer slot
    c.poke32(r15 + 0xa0, COUNTP)           # -> the count (0: the first copy)
    c.poke32(PTRSLOT, 0)
    c.poke32(COUNTP, 0)
    c.poke32(OUTSZ, 0x5a5a)
    # the saved registers the epilogue pops: mach, macl, pr (= the sentinel), r14 .. r9
    for k, v in enumerate((0, 0, RET_SENTINEL, 0x5e00eeee, 0x5e00dddd, 0x5e00cccc, 0x5e00bbbb, 0x5e00aaaa, 0x5e009999)):
        c.poke32(r15 + 0x78 + 4 * k, v)
    c.r[4], c.r[7], c.r[9], c.r[10], c.r[12], c.r[13] = size, 0, COUNTP, 0, 0, OUTSZ
    c.fpscr = 0x00040001
    c.writes = []
    c.pc = 0x08d0320c
    stops = (RET_SENTINEL, 0x08d03234)
    n = 0
    while c.pc not in stops and n < 5000:
        c.step()
        n += 1
    return c, log


def guard_units(img, st):
    QUIET or print("tag guard (FUN_08d02e18's first tag copy)")
    import copy
    c, log = guard_run(img, 0)
    low = [a for a, n, _ in c.writes if a < 0x1000]
    check(c.pc == RET_SENTINEL and c.r[0] == 0xffffffff, f"NULL: the function returns -1 through its own exit ({c.pc:#x}, r0 {c.r[0]:#x})")
    check(c.peek32(OUTSZ) == 0 and c.peek32(COUNTP) == 0 and c.peek32(PTRSLOT) == 0,
          "NULL: the size and count outputs zeroed, the copy slot empty (no tag)")
    check(not [e for e in log if e[0] in ('memset', 'memcpy', 'free')] and not low,
          f"NULL: no memset / memcpy / free, nothing written below 0x1000 ({log})")
    check(c.peek32(LL.C2_STATE + 12) == 1, "NULL: the guard's hit counted (C2_STATE + 0xc)")
    check(c.r[15] == FRAME + 0x78 + 36 and (c.r[9], c.r[10], c.r[12], c.r[13], c.r[14]) ==
          (0x5e009999, 0x5e00aaaa, 0x5e00cccc, 0x5e00dddd, 0x5e00eeee), "NULL: the stack frame popped, r9..r14 restored")
    # the stock pool word on the same run: memset(0, 0, size) = the defect
    stock = bytearray(img)
    struct.pack_into('<I', stock, LL.TG_MEMSET_POOL - B, LL.TG_MEMSET)
    c, log = guard_run(bytes(stock), 0)
    ms = [e for e in log if e[0] == 'memset']
    check(ms and ms[0][1] == 0 and ms[0][3] == 0x1004,
          f"stock pool word: memset(0, 0, size + 4) - writes from address 0 (the defect the guard stops): {ms}")
    # a real block: the stock memset with (block, 0, size), back to 0x08d03230
    c, log = guard_run(img, 0x0c400000)
    ms = [e for e in log if e[0] == 'memset']
    check(ms == [('memset', 0x0c400000, 0, 0x1004, LL.TG_PR1)] and c.peek32(PTRSLOT) == 0x0c400000,
          f"block: the stock memset(block, 0, size + 4), return 0x08d03230 ({ms})")
    # NULL from another call site: the stock memset unchanged
    for pr in (0x08d03284, 0x08c54d68, 0x08bbf696):
        cc = CPU(bytearray(img))
        hit = []
        cc.stubs[LL.TG_MEMSET] = lambda c: hit.append((c.r[4], c.r[6], c.pr))
        cc.r[4], cc.r[5], cc.r[6] = 0, 0, 0x40
        cc.r[15] = SP0
        cc.call(st['tg'], max_steps=100, pr=pr)
        check(hit == [(0, 0x40, pr)], f"NULL with return {pr:#x}: the stock memset, unchanged ({hit})")
    cc = CPU(bytearray(img))
    hit = []
    cc.stubs[LL.TG_MEMSET] = lambda c: hit.append((c.r[4], c.pr))
    cc.r[4], cc.r[6] = 0x0c500000, 8
    cc.r[15] = SP0
    cc.call(st['tg'], max_steps=100, pr=LL.TG_PR1)
    check(hit == [(0x0c500000, LL.TG_PR1)], "a block on the guarded path: the stock memset")


# ================================================================================================ readout
def readout_units(img, st):
    if not st['readout']:
        return
    QUIET or print("readout (LINK_C2_READOUT test build)")
    fp = st['fp']
    rd_alloc, rd_ver = u32(img, LL.EDB_MM_POOL), u32(img, 0x08dd1a84)
    c = CPU(bytearray(img))
    seq = [0x01000000, 0x00f00000, 0x00f80000, 0x00e00000, 0x00ff0000]

    def s_mm(c):
        c.poke32(LL.EDB_POOL + 0x10, seq.pop(0))
        c.r[0] = 0x0c123450
    c.stubs[LL.EDB_MM_ALLOC] = s_mm
    c.poke32(LL.C2_STATE + 8, 0x01100000)
    lows = []
    for _ in range(5):
        c.r[4], c.r[5], c.r[15] = LL.EDB_POOL, 64, SP0
        r0 = c.call(rd_alloc, max_steps=200)
        lows.append(c.peek32(LL.C2_STATE + 8))
        check(r0 == 0x0c123450 and c.r[4] == LL.EDB_POOL, "rd_alloc: MM_alloc's result, r4 = the pool")
    check(lows == [0x01000000, 0x00f00000, 0x00f00000, 0x00e00000, 0x00e00000], f"rd_alloc: the low-water mark {lows}")
    # rd_ver: a free list {next, size}: 3 blocks + the sentinel, pool area 0x0c900000..0x0d000000
    base, end = 0x0c900000, 0x0d000000
    nodes = [(0x0c910000, 0x00012000), (0x0c950000, 0x00400400), (0x0c990000, 0x00001000), (0x0cff0000, 0)]
    for (a, z), nx in zip(nodes, nodes[1:] + [(0, 0)]):
        c.poke32(a, nx[0]); c.poke32(a + 4, z)
    for k, v in ((0, base), (4, end), (8, nodes[0][0]), (0x10, 0x0090d000)):
        c.poke32(LL.EDB_POOL + k, v)
    c.poke32(LL.C2_STATE, LL.C2_OK); c.poke32(LL.C2_STATE + 8, 0x00e00000)
    c.r[15] = SP0
    r0 = c.call(rd_ver, max_steps=20000)
    txt = bytes(c.rb(r0 + i) for i in range(32)).split(b'\0')[0]
    check(r0 == LL.C2_STATE + 0x10 and txt == b'C2 092/143/040', f"rd_ver: {txt!r}")
    c.poke32(LL.C2_STATE, LL.C1_REASON | 4)
    c.poke32(nodes[1][0], nodes[1][0])                      # a cycle: the walk stops at 4096 nodes
    r0 = c.call(rd_ver, max_steps=200000)
    txt = bytes(c.rb(r0 + i) for i in range(32)).split(b'\0')[0]
    check(txt == b'E4 092/143/040', f"rd_ver C1 reason 4 + a cyclic list (bounded): {txt!r}")
    c.poke32(nodes[0][0], 0x0b000000)                       # a node outside the pool: the walk stops there
    r0 = c.call(rd_ver, max_steps=200000)
    txt = bytes(c.rb(r0 + i) for i in range(32)).split(b'\0')[0]
    check(txt == b'E4 092/143/000' and len('Ver ') + len(txt) <= 18, f"rd_ver: stops at a node outside the pool; 'Ver ' + text "
          f"fits the UTILITY value cell (18 characters, emulator 2026-12-05): {txt!r}")


# ================================================================================================ mutants
def find_hw(img, lo, hi, seq):
    out = []
    for a in range(lo, hi, 2):
        if all(u16(img, a + 2 * i) == w for i, w in enumerate(seq)):
            out.append(a)
    return out


def mutants(img, st):
    fp, c2i, tg = st['fp'], st['c2_init'], st['tg']
    tab, at = LL.c2_table(img)
    M = []
    idx = {name: at + 16 * i for i, (name, _, _) in enumerate(LL.C2_PATCH)}
    # c2_init's code: the verify loop's bf/s (cmp/eq r0,r3 ; bf/s ; mov #3,r1), the post-alloc bt/s, the creation's jsr
    a_ver = [a for a in range(c2i, c2i + 0x100, 2) if u16(img, a) == 0x3300 and u16(img, a + 2) >> 8 == 0x8f and
             u16(img, a + 4) == 0xe103]
    a_alloc = [a for a in range(c2i, c2i + 0x100, 2) if u16(img, a) >> 8 == 0x8d and u16(img, a + 2) == 0xe104]
    a_create = [a for a in range(c2i, c2i + 0x40, 2) if u16(img, a) == 0x400b]
    if a_ver:
        M.append(("c2_init: the verify skipped (bf/s -> nop)", a_ver[0] + 2, 0x0009))
    if a_alloc:
        M.append(("c2_init: no NULL block check (bt/s -> nop)", a_alloc[0], 0x0009))
    if a_create:
        M.append(("c2_init: the stock creation not called (jsr -> nop)", a_create[0], 0x0009))
    # the semaphore word: mov.l r0,@(0x20,r2) = 0x1208 (cleared), mov.l r10,@(0x20,r2) = 0x12a8 (restored)
    a_clr = [a for a in range(c2i, c2i + 0x100, 2) if u16(img, a) == 0x1208]
    a_rst = [a for a in range(c2i, c2i + 0x100, 2) if u16(img, a) == 0x12a8]
    if a_clr:
        M.append(("c2_init: the semaphore word not cleared (boot stall)", a_clr[0], 0x0009))
    if a_rst:
        M.append(("c2_init: the semaphore word not restored", a_rst[0], 0x0009))
    M.append(("table: J7 cap 0x18b000", idx['J7_cap'] + 8, None, 0x18b000))
    M.append(("table: the PWV7 room below its cap", idx['desc7_room'] + 8, None, LL.CAP7_C2 - 0x1000))
    M.append(("table: the RGB body literal not rewritten (kind chk)", idx['rgb_buf5'] + 12, None, 0))
    M.append(("table: band3's PWV7 copy at R5", idx['band3_buf7'] + 8, None, LL.C2_R5))
    M.append(("table: P_buf7 not rewritten", idx['P_buf7'] + 12, None, 0))
    M.append(("tagok: TAG_MAX left at 0x100000 (image + table)", st_kmax(tab), None, LL.TAG_MAX_C1, idx['K_max'] + 4))
    M.append(("block size 0x41f000", lit_of(img, c2i, LL.C2_BLOCK), None, 0x41f000))
    M.append(("'C2OK' wrong", lit_of(img, c2i, LL.C2_OK), None, 0x4b4f3244))
    # the guard: its NULL test, its return-address test, its error exit
    t0 = [a for a in range(tg, tg + 0x10, 2) if u16(img, a) >> 8 == 0x8b]
    if len(t0) >= 2:
        M.append(("guard: no NULL test (bf -> nop)", t0[0], 0x0009))
        M.append(("guard: no return-address test (bf -> nop)", t0[1], 0x0009))
    M.append(("guard: exit at 0x08d03388 (r12 not -1)", lit_of(img, tg, LL.TG_ERR), None, 0x08d03388))
    M.append(("guard: pool word stock", LL.TG_MEMSET_POOL, None, LL.TG_MEMSET))
    return M


def lit_of(img, lo, v):
    h = [a for a in range(lo & ~3, lo + 0x400, 4) if u32(img, a) == v]
    return h[0] if h else None


def st_kmax(tab):
    return [a for a, v1, v2, k in tab if v1 == LL.TAG_MAX_C2 and k == 0][0]


def suite(img):
    st = static(img)
    if st is None:
        return
    c2init_units(img, st)
    guard_units(img, st)
    readout_units(img, st)
    return st


def main(argv):
    global total, fails, QUIET
    app = [a for a in argv[1:] if not a.startswith('--')][0]
    img = bytes(open(app, 'rb').read())
    if not LL.image_c2(img):
        print("verify_c2init: no LINK_C2 code in this image (LINK_C2=0 build)")
        print("RESULT: OK (not a LINK_C2 image)")
        return 0
    print("T6-9 C2-lite: c2_init / patch table / tag guard")
    st = suite(img)
    print(f"  {total - fails}/{total} checks passed")
    ok = fails == 0
    if '--mutate' in argv and st:
        caught, missed = 0, []
        ms = mutants(img, st)
        for m in ms:
            im = bytearray(img)
            if m[1] is None:
                missed.append(m[0] + " (site not found)")
                continue
            if m[2] is not None:
                struct.pack_into('<H', im, m[1] - B, m[2])
            else:
                struct.pack_into('<I', im, m[1] - B, m[3])
                for extra in m[4:]:
                    struct.pack_into('<I', im, extra - B, m[3])
            t0, f0 = total, fails
            total = fails = 0
            QUIET = True
            try:
                suite(bytes(im))
                hit = fails > 0
            except Exception:
                hit = True
            total, fails = t0, f0
            QUIET = False
            caught += hit
            if not hit:
                missed.append(m[0])
        print(f"  mutants: {caught}/{len(ms)} caught" + (f"; missed: {missed}" if missed else ""))
        print("    " + "; ".join(m[0] for m in ms))
        ok = ok and not missed
    print("RESULT:", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
