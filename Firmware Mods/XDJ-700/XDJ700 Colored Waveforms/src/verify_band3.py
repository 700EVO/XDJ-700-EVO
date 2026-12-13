"""Unit-test the 3Band renderer (shared band3 far cave) on the SH-4 interpreter, for the DETAIL and PERFORM screens.

Device byte == 4 makes each screen's detour dispatch to the SAME band3 routine (0x080f8000) with a per-screen config
pointer in r14 (dst / row count / row step / exit / blue-fallback finish).  band3 reads the track's PWV7 tag
(3 bytes/col = low/mid/high) via its own request cache (CC7 / BUF7, filled by the refresh routine's PWV7 entry) and paints each
column with the 8-entry band-mask palette: COLOUR8[(lo>row)<<2|(mi>row)<<1|(hi>row)], lo/mi/hi = SCALE[max raw band
byte over the zoom window].  The patched app's own bytes are executed, entered exactly as the detour reaches the cave.

For every zoom window and a spread of positions/flags the N rows written are compared against the Python twin
(band3_model + the background ramp / flag rows band3 inherits from draw_rgb), and the registers at the EXIT against a
row loop's (r0 EXIT, r3 step, r4 flag word, r8 / r9 / r11 = SCALE of the low / mid / high maxima, r10 band rows, r12 past
the top row, r13 0, r14 rows; r1 r2 r5..r7 are scratch).  2400 random columns more over data variants (bytes 0..255,
the sign boundary 127 / 128 / 129 / 255, equal bands, all zero, staircases), every flag kind and windows to the track
end, against the same model.  A missing/bad/wrong-length PWV7, or BLUE/RGB mode, must reach the screen's blue column
(config +20 = build_rgb.py's blue_fast) with its register contract and the work buffer untouched, and the blue column
must then be drawn there.  The deep cache + fallback-state checks run on the detail entry; perform re-runs the render + a
basic fallback (its exhaustive blue-mode state is covered by verify_rgb.py perform and verify_blue.py).

the configs are the screens' own (build_rgb.py d_cfg in the detail cave, build_perform.py p_cfg
in the PERFORM cave; band3 does not hold the detail one), and their +16 (band3's RGB fallback) is the shared RGB body's
rgb_b3fb (the far page + 0x1800 + 4).  Counted apart (printed as "+N new"): the config band3 saved (BL_cfgsave)
is this view's, and a 3Band -> RGB fallback runs through rgb_b3fb and draws RGB with this view's geometry.

usage: verify_band3.py <patched app> [detail|perform]
"""
import sys, os, random, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
from band3_model import SCALE, COLOUR8
import linklayout as LL

APP = sys.argv[1]
import symcheck                         # --syms <stage syms> cross-check
VIEW = (symcheck.positional(sys.argv, 2) or ['detail'])[0]
B = 0x08000000
img = bytearray(open(APP, 'rb').read())
# --c2: run on the image as c2_init leaves it on the player (linklayout.c2_state_image: the private
# PWV7 copy R7 in the pool block, room 0x18c000, the LINK PWV7 cap 0x18c000; descriptor and band3's literal rewritten)
C2STATE = '--c2' in sys.argv
if C2STATE:
    assert LL.image_c2(bytes(img)), "--c2: not a LINK_C2 image"
    img = bytearray(LL.c2_state_image(bytes(img), block=LL.TEST_BLOCK))

# the canvas row: 504 px (0x3f0 B) stock, 536 px (0x430 B) after the Combined's wide detail
# stage wd19 - read from the image (the main canvas' memset size, 143 rows)
ROW = struct.unpack_from('<I', img, 0x08dc3b4c - B)[0] // 143
assert ROW in (0x3f0, 0x430), f"canvas row {ROW:#x}: neither the stock's nor the wide stage's"
# per-screen entry + geometry (the band3 routine itself is shared; only the config differs)
if VIEW == 'detail':
    CAVE, RET, EXIT, PAL, ROWS, BASE = 0x080fc020, 0x08dc3b9a, 0x08dc3bfe, 0x0e736150, 55, 70 * ROW
else:
    CAVE, RET, EXIT, PAL, ROWS, BASE = 0x080fe020, 0x08dc2942, 0x08dc29a6, 0x0e735fa8, 50, 65 * ROW
    if struct.unpack_from('<H', img, 0x08dc290e - B)[0] == 0xea37:    # build_perform.py PERFORM_ROWS=55
        ROWS, BASE = 55, 70 * ROW
from trkmode import mode_byte
MODE = mode_byte(img)   # the deck track's colour byte: DEVSET_COLOR (own media), or TRKCOL (RGB_VERIFY_TRK=1)
CC7, BUF7 = 0x080fff60, 0x09540000
# the LINK layout this image was built with (linklayout.py LINK_C1), from its PWV7 fetch job: with
# LINK_C1 PWV7 shares the PWV5 slot and the private PWV7 copy's room reaches the PWV6 slot 0x095fc000 (0xbc000); without,
# the room ends at the PWV7 slot BUF2EX 0x095a0000 (0x60000).  None = no LINK stage in the image: the layout without LINK_C1.
C1IMG = bool(LL.image_c1(bytes(img)))
ROOM7_TOP = LL.PWV6_SLOT if C1IMG else LL.BUF2EX
CAP7_IMG = LL.CAP5 if C1IMG else LL.CAP7       # the PWV7 cap the LINK stage fetches with
if C2STATE:                                    # C2: R7 in the block, its room up to the block's end
    C1IMG = True
    BUF7 = LL.TEST_BLOCK + LL.C2_R7
    ROOM7_TOP = BUF7 + LL.ROOM7_C2
    CAP7_IMG = LL.CAP7_C2
CTX_PTR, REQ = 0x09826be4, 0x0c0ce408
MYOWNER = 0x094ff048    # +0 the rekordbox id MYLIST was fetched for, +4 its key word 0 (findtag reads
                        # MYLIST only for the request with that whole key)
DECK = 0x0a8be60c       # the deck's track key; word 0 = 0x000103pp, pp = the source player (0 = own media)


def setsrc(cpu, src):
    """key word 0 of the deck's track, of its waveform request and (as build_link.py writes it) of MYLIST's owner"""
    cpu.poke32(DECK, src); cpu.poke32(REQ, src); cpu.poke32(MYOWNER + 4, src)


MYLIST = 0x094ff000     # the LINK stage's tag list (build_link.py): findtag looks here first, then in ctx+0x13b8
FLAGS_PTR = 0x0ba3c050 + 0x2ee10
CTX, BLOCK, REQOBJ, FLAGBUF, WORK = 0x0d000000, 0x0d100000, 0x0d200000, 0x0d300000, 0x0d400000
STACK = 0x0d500000
STOCK_R11 = 0xffe7ffff
ORIG_R13 = 0x12345678


def model_column(triples, s, n, flag):
    """band3 for one screen column -> ROWS u16 (row 0 = centre row); triples = [(low,mid,high)] raw bytes/col."""
    end = min(s + n, len(triples))
    lo = mi = hi = 0
    for i in range(s, end):
        t = triples[i]
        lo = max(lo, SCALE[t[0]]); mi = max(mi, SCALE[t[1]]); hi = max(hi, SCALE[t[2]])
    env = max(lo, mi, hi)
    rows = []
    for r in range(ROWS):
        if r < env:
            rows.append(COLOUR8[((lo > r) << 2) | ((mi > r) << 1) | (hi > r)])
        elif flag & 8:
            rows.append(0xb300)
        elif flag & 16:
            rows.append(0x3186)
        else:
            k = ROWS - r
            rows.append(((k >> 3) << 11) | ((k >> 2) << 5) | (k >> 3))
    return rows


class Setup:
    def __init__(self):
        self.mode = 4
        self.ctx = CTX
        self.count_list = 1
        self.hdr = 0x18
        self.size_delta = 0
        self.ptr = BLOCK
        self.req_count_delta = 0
        self.req_obj = REQOBJ
        self.req_key = 0x0ba281f0
        self.triples = []
        self.listtag = b'PWV7'
        self.tag_in_block = b'PWV7'
        self.req_id = 9                 # WF_REQ+4: the request's rekordbox id
        self.owner = None               # MYLIST's owner (build_link.py: the id it fetched for); None = the request's


def make_cpu(st):
    cpu = CPU(bytearray(img))
    populate(cpu, st)
    return cpu


def populate(cpu, st):
    cpu.wb(MODE, st.mode)
    cpu.poke32(CTX_PTR, st.ctx)
    data = b''.join(bytes(t) for t in st.triples)             # 3 bytes/col
    size = 0x18 + len(data) + st.size_delta
    # the PWV7 lookup (findtag) finds this track's PWV7 in MYLIST (fixed, ctx-independent) -- the fallback-trigger
    # knobs (count_list/listtag/size/ptr) apply here.
    cpu.poke32(MYLIST, st.count_list)
    cpu.poke32(MYOWNER, st.req_id if st.owner is None else st.owner)
    cpu.poke32(MYLIST + 4, 0); cpu.poke32(MYLIST + 8, int.from_bytes(st.listtag, 'little'))
    cpu.poke32(MYLIST + 12, size); cpu.poke32(MYLIST + 16, st.ptr)
    # findtag falls through to the stock list at ctx+0x13b8 (PWV7 when MYLIST has none; PWV5 for the RGB fallback): leave
    # a PWV4 there, as the stock list holds for an own-USB track (count 1, no PWV5, and no PWV7: the stock parser reads the
    # .EXT only), so when band3 falls back it finds no RGB data and goes to the stock blue loop.  (A PWV7
    # decoy there would be found by findtag.)
    lst = st.ctx + 0x13b8
    if 0 < st.ctx < 0x10000000:
        cpu.poke32(lst, 1)
        cpu.poke32(lst + 4, 0); cpu.poke32(lst + 8, int.from_bytes(b'PWV4', 'little'))
        cpu.poke32(lst + 12, size); cpu.poke32(lst + 16, st.ptr)
    blk = bytearray(0x18) + bytearray(data)
    blk[0:4] = st.tag_in_block
    blk[4:8] = st.hdr.to_bytes(4, 'big')
    blk[8:12] = size.to_bytes(4, 'big')
    blk[12:16] = (3).to_bytes(4, 'big')
    blk[16:20] = len(st.triples).to_bytes(4, 'big')
    for i, b in enumerate(blk):
        cpu.wb(BLOCK + i, b)
    cpu.poke32(REQ + 4, st.req_id)
    cpu.poke32(REQ + 8, st.req_key)
    cpu.poke32(REQ + 0xc, st.req_obj)
    if st.req_obj:
        cpu.poke32(st.req_obj, len(st.triples) + st.req_count_delta)


def call(cpu, s, n, col, flag, shade=3, idx=None):
    idx = s if idx is None else idx
    cpu.poke32(FLAGS_PTR, FLAGBUF)
    cpu.write(FLAGBUF + idx * 8, 2, flag)
    if VIEW == 'detail':
        cpu.r[8] = idx * 8
        cpu.r[9] = col
        cpu.r[1] = WORK
    else:                                        # perform entry (see verify_rgb.py perform, call)
        cpu.r[7] = idx * 4
        cpu.r[9] = col * 2
        cpu.r[14] = WORK
        cpu.r[13] = ORIG_R13
    cpu.r[2] = shade
    cpu.r[10] = 7
    cpu.r[11] = 0x11111111
    cpu.r[15] = STACK
    cpu.poke32(STACK + 16, n)
    cpu.poke32(STACK + 36, s)
    cpu.pc = CAVE
    steps = 0
    while cpu.pc not in (BLUE, EXIT):
        cpu.step(); steps += 1
        assert steps < 400000, "runaway"
    rows = [cpu.read(WORK + col * 2 + BASE - k * ROW, 2) for k in range(ROWS)]
    return cpu, rows


def run(st, s, n, col, flag, shade=3, idx=None):
    return call(make_cpu(st), s, n, col, flag, shade, idx)


fails = total = 0
nfails = ntotal = 0


def check(cond, msg):
    global fails, total
    total += 1
    if not cond:
        fails += 1
        print("  FAIL", msg)


def check_new(cond, msg):
    """a check of the shared body's own layout: counted apart from the renderer checks"""
    global nfails, ntotal
    ntotal += 1
    if not cond:
        nfails += 1
        print("  FAIL (T4-4)", msg)


def _u16(a): return struct.unpack_from('<H', img, a - B)[0]
def _u32(a): return struct.unpack_from('<I', img, a - B)[0]


# the far page (findtag's marker), band3 = its start, its BL_cfgsave (band3's second literal), this view's config
# (the entry's mov.l X_cfg,r11) and the shared RGB body's rgb_b3fb (far page + 0x1804)
FAR = next((a for a in range(0x080f8000, 0x0a000000, 0x1000) if a - B + 0x1f10 <= len(img) and _u16(a + 0x1f00) == 0xe2ff), None)


def _lit(pc):
    w = _u16(pc)
    return ((pc + 4) & ~3) + (w & 0xff) * 4 if w >> 12 == 0xd else None


CFGSAVE = _u32(_lit(FAR + 4)) if FAR and _u16(FAR + 4) >> 8 == 0xd0 else None
_ld = next((pc for pc in range(CAVE, CAVE + 0x20, 2) if _u16(pc) >> 8 == 0xdb), None)
VCFG = _u32(_lit(_ld)) if _ld else None
B3FB = FAR + 0x1804 if FAR else None
# the blue column every fallback reaches: blue_fast = the detail config's +20 (the PERFORM config's +20 is the same word)
_dld = next((pc for pc in range(0x080fc020, 0x080fc040, 2) if _u16(pc) >> 8 == 0xdb), None)
D_CFG = _u32(_lit(_dld)) if _dld else None
BLUE = _u32(D_CFG + 20) if D_CFG else None
G14 = _u32(0x08dc3bec)                  # GRAD14 (the detail lookup's literal)


def mk(triples, **kw):
    st = Setup(); st.triples = triples
    for k, v in kw.items(): setattr(st, k, v)
    return st


rnd = random.Random(7)
triples = [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(400)]
triples[10] = (0, 0, 0); triples[11] = (255, 0, 0); triples[12] = (255, 255, 255); triples[13] = (0, 0, 255)

# ---------------------------------------------------------------- 3-band render: all zoom windows
for n in (1, 2, 4, 8, 16):
    ok = 0
    for s in (0, 1, 7, 10, 11, 150, 16 * 3, 399 - n, 398, 399):
        for flag in (0, 8, 16):
            cpu, rows = run(mk(triples), s, n, col=5 + (s % 40), flag=flag, idx=s)
            exp = model_column(triples, s, n, flag)
            ok += 1
            check(cpu.pc == EXIT, f"[{VIEW}] n={n} s={s} flag={flag}: should end at the post-loop exit, pc={cpu.pc:#x}")
            check(rows == exp, f"[{VIEW}] n={n} s={s} flag={flag}: rows differ from band3 model")
    print(f"  [{VIEW}] zoom window n={n:2d}: {ok} column cases")


def model_exit(tr, s, n, col, flag):
    """the registers a row loop leaves at EXIT (the old per-row band3's, which the run-based band3 keeps)"""
    end = min(s + n, len(tr))
    lo = max(SCALE[tr[i][0]] for i in range(s, end)); mi = max(SCALE[tr[i][1]] for i in range(s, end))
    hi = max(SCALE[tr[i][2]] for i in range(s, end))
    return {0: EXIT, 3: -ROW & 0xffffffff, 4: (flag - 0x10000 if flag & 0x8000 else flag) & 0xffffffff, 8: lo, 9: mi,
            10: min(max(lo, mi, hi), ROWS), 11: hi, 12: (WORK + col * 2 + BASE - ROWS * ROW) & 0xffffffff, 13: 0, 14: ROWS,
            15: STACK}


def exit_ok(cpu, want):
    return all((cpu.r[k] & 0xffffffff) == v for k, v in want.items())


bad = []
for n in (1, 4, 16):
    for s in (0, 7, 11, 150, 399 - n, 399):
        for flag in (0, 8, 16):
            cpu, rows = run(mk(triples), s, n, col=5 + (s % 40), flag=flag, idx=s)
            if not exit_ok(cpu, model_exit(triples, s, n, 5 + (s % 40), flag)):
                bad.append((n, s, flag))
check(not bad, f"[{VIEW}] exit registers = a row loop's (r0 r3 r4 r8..r15): {bad[:4]}")
# random columns over data variants: the sign-extended scan, the band runs (equal / staircase tops), every flag kind
FLAGS_ANY = (0, 8, 16, 24, 0xffe7, 0x0400, 0x0018, 0x00ff)
SIGNV = (0, 1, 126, 127, 128, 129, 254, 255)
VARIANTS = {'random': lambda e: (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)),
            'full range + zero': lambda e: (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) if e % 13 else (0, 0, 0),
            'sign boundary': lambda e: (SIGNV[e % 8], SIGNV[(e // 8) % 8], SIGNV[(e // 64) % 8]) if e % 5 else (SIGNV[e % 8],) * 3,
            'all zero': lambda e: (0, 0, 0),
            'staircase': lambda e: ((e * 3) % 256, (e * 5 + 40) % 256, (e * 7 + 90) % 256),
            'equal bands': lambda e: (rnd.randrange(256),) * 3}
bad = []
nrand = 0
for vname, gen in VARIANTS.items():
    tr = [gen(e) for e in range(300)]
    cpu = make_cpu(mk(tr))
    for i in range(400):
        n = rnd.choice((1, 2, 3, 4, 5, 8, 16))
        s = rnd.choice((rnd.randrange(300), 299, 300 - n, 298, 0, 1))
        flag = rnd.choice(FLAGS_ANY)
        col = rnd.randrange(0, 60)
        for k in range(ROWS):
            cpu.write(WORK + col * 2 + BASE - k * ROW, 2, 0x5a5a)
        cpu2, rows = call(cpu, s, n, col, flag, idx=s)
        nrand += 1
        if cpu2.pc != EXIT or rows != model_column(tr, s, n, flag) or not exit_ok(cpu2, model_exit(tr, s, n, col, flag)):
            bad.append((vname, s, n, flag, col, hex(cpu2.pc)))
check(not bad, f"[{VIEW}] random columns: {nrand} over {len(VARIANTS)} data variants: rows + exit registers = the model; {bad[:3]}")
print(f"  [{VIEW}] random columns: {nrand} ({', '.join(VARIANTS)}), flags {[hex(f) for f in FLAGS_ANY]}")

# ---------------------------------------------------------------- long tracks (> 65535 cols: 32-bit BE count swap)
for cnt in (65535, 65536, 70000):
    big = [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(cnt)]
    cpu, rows = run(mk(big), cnt - 9, 4, col=5, flag=0, idx=cnt - 9)
    check(cpu.pc == EXIT and rows == model_column(big, cnt - 9, 4, 0), f"[{VIEW}] long track ({cnt} cols): 3-band render")
    check(cpu.peek32(CC7 + 12) == 1, f"[{VIEW}] long track ({cnt} cols): PWV7 cached")


def expect_fallback(name, st, s=3, n=4, col=7, shade=5):
    cpu = make_cpu(st)
    for i in range(8):                       # a palette with 8 distinct colours (the RAM copy is not set up here)
        cpu.write(PAL + 2 * i, 2, 0x1041 * (i + 1))
    cpu, rows = call(cpu, s, n, col, 0, shade)
    check(cpu.pc == BLUE, f"[{VIEW}] {name}: should fall back to the blue column {BLUE or 0:#x}, pc={cpu.pc:#x}")
    # the blue column's register contract (build_rgb.py blue_fast)
    check(cpu.r[2] == PAL + shade * 2, f"[{VIEW}] {name}: r2 = &palette[shade], got {cpu.r[2]:#x}")
    check(cpu.r[9] == WORK + col * 2, f"[{VIEW}] {name}: r9 = column * 2 + work base, got {cpu.r[9]:#x}")
    check(cpu.r[10] == 7 and cpu.r[8] == s * 8 and (cpu.r[11] & 0xffffffff) == VCFG,
          f"[{VIEW}] {name}: r10 = the height, r8 = idx*8, r11 = this view's config (got {cpu.r[10]}, {cpu.r[8]:#x}, {cpu.r[11]:#x})")
    if VIEW == 'perform':
        check(cpu.peek32(STACK + 8) == ORIG_R13, f"{name}: r13 saved")
    untouched = all(cpu.read(WORK + col * 2 + BASE - k * ROW, 2) == 0 for k in range(ROWS))
    check(untouched, f"[{VIEW}] {name}: work buffer must be untouched")
    k_ = 0
    while cpu.pc != EXIT:
        cpu.step(); k_ += 1
        assert k_ < 20000, "runaway (blue column)"
    rows = [cpu.read(WORK + col * 2 + BASE - k * ROW, 2) for k in range(ROWS)]
    palc = cpu.read(PAL + 2 * shade, 2)
    want = [palc if r < 7 else cpu.read(G14 + 2 * ((ROWS - r) >> 2), 2) for r in range(ROWS)]
    check(rows == want and cpu.r[15] == STACK and cpu.r[8] == s * 8,
          f"[{VIEW}] {name}: the blue column drawn at {BLUE or 0:#x} (bar palette[shade], GRAD14), EXIT with r8 / r15 kept")
    print(f"  [{VIEW}] fallback ok: {name}")


# the private PWV7 copy is exact, state recorded (detail entry; the cache is shared across screens)
if VIEW == 'detail':
    cpu = make_cpu(mk(triples))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    blk = bytes(cpu.rb(BLOCK + i) for i in range(0x18 + 3 * len(triples)))
    cp = bytes(cpu.rb(BUF7 + i) for i in range(len(blk)))
    check(cp == blk, "cache: BUF7 is a byte-exact copy of the PWV7 tag")
    check(cpu.peek32(CC7) == 0x0ba281f0 and cpu.peek32(CC7 + 8) == len(triples), "cache: CC7 key stored")
    check(cpu.peek32(CC7 + 12) == 1 and cpu.peek32(CC7 + 20) == len(blk), "cache: state = cached, size stored")

expect_fallback("BLUE mode (byte 1)", mk(triples, mode=1))
expect_fallback("RGB mode (byte 3) does not use band3", mk(triples, mode=3))
expect_fallback("PWV7 tag not in list", mk(triples, listtag=b'PWV3'))
expect_fallback("block does not start with PWV7", mk(triples, tag_in_block=b'PWV5'))
expect_fallback("bad header length", mk(triples, hdr=0x1c))
# the PWV7 count may be the PWV3 count give or take NEAR = 2 (rekordbox writes PWV7 = PWV3 + 1 for
# ~1 % of real tracks: 37 of 3027 analysis sets); further off: the fallback at once
for d in (1, -1, 2, -2):
    cpu = make_cpu(mk(triples, req_count_delta=d))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), f"[{VIEW}] PWV7 count = the PWV3 count {-d:+d} (within NEAR): 3-band")
expect_fallback("PWV7 count differs from PWV3 count by +3 (past NEAR): blue at once", mk(triples, req_count_delta=-3))
expect_fallback("no waveform request object", mk(triples, req_obj=0))
expect_fallback("window start past the end", mk(triples), s=len(triples) + 5)
expect_fallback("window start == count", mk(triples), s=len(triples))
if VIEW == 'detail':
    expect_fallback("empty tag list", mk(triples, count_list=0))
    expect_fallback("tag count > 32", mk(triples, count_list=33))
    expect_fallback("data pointer null", mk(triples, ptr=0))
    expect_fallback("data pointer outside RAM", mk(triples, ptr=0x20000000))
    expect_fallback("size field absurd", mk(triples, size_delta=0x00200000))
    expect_fallback("size < header", mk([]))
    expect_fallback("PWV7 count differs from PWV3 count by -3 (past NEAR): blue at once", mk(triples, req_count_delta=3))
    expect_fallback("request object outside RAM", mk(triples, req_obj=0x20000000))

# LINK: a request decided without 3-band data is decided again once MYGEN (bumped by build_link.py on every publish) has
# moved on -- a cached LINK reload makes its request visible before that track's tags have arrived in MYLIST
MYGEN = MYLIST + 0x44
cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(MYGEN, 5)
cpu, rows = call(cpu, 3, 4, 7, 0)
check(cpu.pc == BLUE, f"[{VIEW}] gen: no tags yet: stock blue")
cpu.poke32(MYLIST, 1)                                   # this track's PWV7 arrives, same request
cpu, rows = call(cpu, 3, 4, 7, 0)
check(cpu.pc == BLUE, f"[{VIEW}] gen: tags arrive but MYGEN unchanged: the decision stands")
cpu.poke32(MYGEN, 6)
cpu, rows = call(cpu, 3, 4, 7, 0)
check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), f"[{VIEW}] gen: MYGEN moved on: the same request draws 3-band")
cpu.poke32(MYLIST, 0); cpu.poke32(MYGEN, 7)
cpu, rows = call(cpu, 3, 4, 7, 0)
check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), f"[{VIEW}] gen: 3-band cached: kept when MYGEN moves again")

# a 3Band LINK track never borrows the stock list's tags (the .EXT parse of this player's own
# media, still holding the last USB track's).  findtag reads the stock list only when the deck key's low byte (the player
# the track comes from) is 0.  3Band falls back to RGB, so both lookups (PWV7, then PWV5) must skip it: the old track's
# PWV5 with this request's column count, and a PWV7 decoy (the stock parser never lists one; it shows that the PWV7 lookup
# skips the list too) -> the stock blue.  Own media: the 3Band -> RGB chain from the stock list's PWV5.
OWN, LINK = 0x00010300, 0x00010301                       # deck key word 0 = 0x000103pp, pp = the source player (0 = own media)
PW5X, PW7X = 0x0d1c0000, 0x0d180000                      # the stock list's PWV5 and PWV7 decoy


def rgb_model(words, s, n, flag):
    """the RGB path (verify_rgb.py's model) for this view's row count"""
    end = min(s + n, len(words))
    h = lambda i: ((words[i] >> 2) & 31) * 3 >> 1
    best, bi = h(s), s
    for i in range(s + 1, end):
        if h(i) > best:
            best, bi = h(i), i
    best = max(best, 1)
    v = words[bi]
    col = (v & 0xe000) | ((v >> 2) & 0x0700) | ((v >> 5) & 0x1c)
    out = []
    for r in range(ROWS):
        if r < best:
            out.append(col)
        elif flag & 8:
            out.append(0xb300)
        elif flag & 16:
            out.append(0x3186)
        else:
            k = ROWS - r
            out.append(((k >> 3) << 11) | ((k >> 2) << 5) | (k >> 3))
    return out


def stock_list(cpu, words, decoy7=None):
    """the stock list = the last USB track's .EXT tags: {PWV5 (+ a PWV7 decoy)}"""
    blk = bytearray(0x18) + b''.join(w.to_bytes(2, 'big') for w in words)
    blk[0:4] = b'PWV5'; blk[4:8] = (0x18).to_bytes(4, 'big'); blk[8:12] = len(blk).to_bytes(4, 'big')
    blk[12:16] = (2).to_bytes(4, 'big'); blk[16:20] = len(words).to_bytes(4, 'big')
    for i, bb in enumerate(blk):
        cpu.wb(PW5X + i, bb)
    lst = CTX + 0x13b8
    cpu.poke32(lst + 4, 0); cpu.poke32(lst + 8, int.from_bytes(b'PWV5', 'little'))
    cpu.poke32(lst + 12, len(blk)); cpu.poke32(lst + 16, PW5X)
    n = 1
    if decoy7 is not None:
        b7 = bytearray(0x18) + b''.join(bytes(t) for t in decoy7)
        b7[0:4] = b'PWV7'; b7[4:8] = (0x18).to_bytes(4, 'big'); b7[8:12] = len(b7).to_bytes(4, 'big')
        b7[12:16] = (3).to_bytes(4, 'big'); b7[16:20] = len(decoy7).to_bytes(4, 'big')
        for i, bb in enumerate(b7):
            cpu.wb(PW7X + i, bb)
        cpu.poke32(lst + 20, 0); cpu.poke32(lst + 24, int.from_bytes(b'PWV7', 'little'))
        cpu.poke32(lst + 28, len(b7)); cpu.poke32(lst + 32, PW7X)
        n = 2
    cpu.poke32(lst, n)


def mylist_set(cpu, count, gen):
    """MYLIST {count, four zero entries} (count 0: the LINK stage still fetching; 4: published, nothing came back)"""
    for k in range(17):
        cpu.poke32(MYLIST + 4 * k, 0)
    cpu.poke32(MYLIST, count)
    cpu.poke32(MYGEN, gen)


old_words = [rnd.randrange(0x10000) for _ in range(len(triples))]   # the last USB track's PWV5: this request's column count
decoy = [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(len(triples))]
for count, how in ((0, 'MYLIST not published (pending)'), (4, 'all-zero MYLIST published')):
    for d7 in (None, decoy):
        cpu = make_cpu(mk(triples))
        stock_list(cpu, old_words, d7)
        mylist_set(cpu, count, 3)
        setsrc(cpu, LINK); cpu.poke32(DECK + 4, 9)
        cpu, rows = call(cpu, 3, 4, 7, 0)
        check(cpu.pc == BLUE and cpu.peek32(CC7 + 12) == 0 and cpu.peek32(0x080fff00 + 12) == 0,
              f"[{VIEW}] T3-8 LINK, {how}, old stock PWV5{' + PWV7 decoy' if d7 else ''}: the stock blue, nothing taken from the stock list")
# own media with the same stock list (no decoy: the stock parser lists no PWV7): 3Band -> RGB from the stock PWV5, unchanged
for count in (0, 4):
    cpu = make_cpu(mk(triples))
    stock_list(cpu, old_words)
    mylist_set(cpu, count, 3)
    setsrc(cpu, OWN); cpu.poke32(DECK + 4, 9)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == EXIT and rows == rgb_model(old_words, 3, 4, 0),
          f"[{VIEW}] T3-8 own USB, MYLIST count {count}: 3Band -> RGB from the stock list's PWV5 (unchanged)")
    # band3 was given this view's config, and the RGB fallback ran through the shared body's rgb_b3fb
    check_new(CFGSAVE is not None and VCFG is not None and cpu.peek32(CFGSAVE) == VCFG,
              f"[{VIEW}] T4-4: band3's saved config (BL_cfgsave {CFGSAVE or 0:#x}) = this view's ({VCFG or 0:#x}), got "
              f"{cpu.peek32(CFGSAVE) if CFGSAVE else 0:#x}")
    check_new(B3FB in cpu.trace and cpu.pc == EXIT and rows == rgb_model(old_words, 3, 4, 0),
              f"[{VIEW}] T4-4: the 3Band -> RGB fallback ran through rgb_b3fb {B3FB or 0:#x} and drew RGB with this "
              f"view's {ROWS} rows from +{BASE:#x}")
# LINK with this track's PWV7 in MYLIST: 3-band (the decoy in the stock list is not used)
cpu = make_cpu(mk(triples))
stock_list(cpu, old_words, decoy)
setsrc(cpu, LINK)
cpu, rows = call(cpu, 3, 4, 7, 0)
check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), f"[{VIEW}] T3-8 LINK with its PWV7 in MYLIST: its 3-band")

# PWV7 goes through the one refresh routine (findtag, its descriptor {CC7, PWV7, BUF7, room})
if VIEW == 'detail':
    # findtag order: MYLIST first -- a PWV7 of another track in the stock list (not expected there) is never used over it
    other = [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(len(triples))]
    cpu = make_cpu(mk(triples))
    ob = bytearray(0x18) + b''.join(bytes(t) for t in other)
    ob[0:4] = b'PWV7'; ob[4:8] = (0x18).to_bytes(4, 'big'); ob[8:12] = len(ob).to_bytes(4, 'big')
    ob[12:16] = (3).to_bytes(4, 'big'); ob[16:20] = len(other).to_bytes(4, 'big')
    for i, bb in enumerate(ob):
        cpu.wb(BLOCK + 0x80000 + i, bb)
    lst = CTX + 0x13b8
    cpu.poke32(lst + 8, int.from_bytes(b'PWV7', 'little')); cpu.poke32(lst + 12, len(ob)); cpu.poke32(lst + 16, BLOCK + 0x80000)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), "findtag: MYLIST's PWV7 wins over the stock list's")
    # the clamp: the copy stops at the descriptor's room, the cached size is what was copied, past it the fallback
    ROOM7 = ROOM7_TOP - BUF7                 # up to BUF2EX: >= the LINK cap 0x5c000;
                                             # LINK_C1: up to the PWV6 slot 0x095fc000, >= the shared cap 0xbc000
    check(ROOM7 >= CAP7_IMG and (C2STATE or ROOM7_TOP + LL.CAP6 <= LL.BSS),
          f"(T4-10g) room {ROOM7:#x} >= the image's LINK PWV7 cap {CAP7_IMG:#x} (LINK_C1={int(C1IMG)})")
    pat7 = struct.pack('<III', CC7, int.from_bytes(b'PWV7', 'little'), BUF7)
    D7 = [a for a in range(0x080fc020, 0x080fc300, 4) if img[a - B:a - B + 12] == pat7]
    check(len(D7) == 1 and struct.unpack_from('<I', img, D7[0] + 12 - B)[0] == ROOM7,
          f"clamp: one PWV7 descriptor {[hex(a) for a in D7]} with room {ROOM7:#x} (BUF7 .. {ROOM7_TOP:#x})")
    if len(D7) == 1:
        room = 0x18 + 3 * 250                                 # a 400-column tag, room for 250 columns (poked into the RAM image)
        cpu = make_cpu(mk(triples))
        cpu.poke32(D7[0] + 12, room)
        for k in range(0, 64, 4):
            cpu.poke32(BUF7 + room + k, 0xa5a5a5a5)
        cpu, rows = call(cpu, 3, 4, 7, 0)
        check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), "clamp: a column inside the room draws 3-band")
        check(cpu.peek32(CC7 + 12) == 1 and cpu.peek32(CC7 + 20) == room, f"clamp: cached size = the room ({cpu.peek32(CC7 + 20):#x})")
        check(all(cpu.peek32(BUF7 + room + k) == 0xa5a5a5a5 for k in range(0, 64, 4)), "clamp: nothing written past the room")
        check(bytes(cpu.rb(BUF7 + i) for i in range(room)) == bytes(cpu.rb(BLOCK + i) for i in range(room)),
              "clamp: the copy = the tag's first room bytes")
        cpu, rows = call(cpu, 246, 4, 11, 0, idx=246)
        check(cpu.pc == EXIT and rows == model_column(triples, 246, 4, 0), "clamp: the last window inside the room (246..249)")
        cpu, rows = call(cpu, 250, 4, 12, 0, idx=250)
        check(cpu.pc == BLUE, "clamp: a window past the room: the fallback (no PWV5 here: the stock blue)")
    # full-size tags with the real room: the LINK cap (0x5c000 B, ~14 min) is copied whole and a
    # 0x70000 B one stops at the room; neither reaches BTAB6 (0x09521000, outside this room), own8's NEWREC (0x09530000),
    # BUF2EX (0x095a0000, right past the room) or BSS (memcpy as a Python copy: the stock loop is too slow to interpret)
    BTAB6, NEWREC, BUF2EX = 0x09521000, 0x09530000, ROOM7_TOP   # (the RAM right past the room: BUF2EX, or with
                                                                # LINK_C1 the PWV6 slot)
    def pycopy(c):
        d, s, n = c.r[4], c.r[5], c.r[6]
        for i in range(n):
            c.wb(d + i, c.rb(s + i))
        c.r[0] = d
    SIZES = (CAP7_IMG, CAP7_IMG + 0x14000)
    if C2STATE:     # 60:00 exactly (540,000 columns) copied whole; the cap 0x18c000 + 0x14000 clamped at R7's room
        SIZES = (0x18 + 3 * LL.COLS_60, CAP7_IMG + 0x14000)
    for size in SIZES:          # LINK_C1: 0xbc000 (copied whole) and 0xd0000 (clamped)
        n = (size - 0x18) // 3
        big = [(i & 255, (i >> 8) & 255, (i * 7 + 3) & 255) for i in range(n)]
        cpu = make_cpu(mk(big))
        cpu.stubs[0x08e1d2e0] = pycopy
        sent = [a + k for a in (BTAB6, NEWREC, BUF2EX, 0x09600000 - 64) + ((0x09540000, BUF7 - 64) if C2STATE else ())
                for k in range(0, 64, 4)]       # (C2: also the C1 copy 0x09540000 and R5's end right before R7)
        for a in sent:
            cpu.poke32(a, 0xa5a5a5a5)
        cpu, rows = call(cpu, 3, 4, 7, 0)
        want = min(0x18 + 3 * n, ROOM7)
        check(cpu.pc == EXIT and rows == model_column(big, 3, 4, 0) and cpu.peek32(CC7 + 20) == want,
              f"full size {size:#x}: draws 3-band, cached size {cpu.peek32(CC7 + 20):#x} want {want:#x}")
        check(all(cpu.peek32(a) == 0xa5a5a5a5 for a in sent), f"full size {size:#x}: BTAB6 / NEWREC / BUF2EX / BSS untouched")
        check(all(cpu.rb(BUF7 + i) == cpu.rb(BLOCK + i) for i in range(want - 64, want)), f"full size {size:#x}: the copy's end")
        if C2STATE and 0x18 + 3 * n <= ROOM7:
            cpu, rows = call(cpu, n - 4, 4, 13, 0, idx=n - 4)
            check(cpu.pc == EXIT and rows == model_column(big, n - 4, 4, 0),
                  f"(T6-9 C2) full size {size:#x}: the last columns ({n - 4}..{n - 1}) draw 3-band")

# colour fallback: (a) the PWV7 checks are the XDJ-1000MK2's tag checks (tagok, shared with PWV5 / PWV4 / PWV6):
# header length < tag length, count != 0, count x 3 <= tag length - header length, entry bytes 3; an unusable PWV7 = no
# PWV7 -> the fallback (RGB, then blue).  (b) 3Band -> RGB -> blue, per view, from MYLIST: this track's PWV5 when its PWV7
# is missing or unusable.  (c) MYLIST is read only for its owner (the rekordbox id build_link.py fetched for).
def blk7(cpu, at, trip, tlen=None, eb=3, hdr=0x18):
    b = bytearray(0x18) + b''.join(bytes(t) for t in trip)
    b[0:4] = b'PWV7'; b[4:8] = hdr.to_bytes(4, 'big'); b[8:12] = (len(b) if tlen is None else tlen).to_bytes(4, 'big')
    b[12:16] = eb.to_bytes(4, 'big'); b[16:20] = len(trip).to_bytes(4, 'big')
    for i, bb in enumerate(b):
        cpu.wb(at + i, bb)
    return len(b)


def blk5(cpu, at, ws):
    b = bytearray(0x18) + b''.join(w.to_bytes(2, 'big') for w in ws)
    b[0:4] = b'PWV5'; b[4:8] = (0x18).to_bytes(4, 'big'); b[8:12] = len(b).to_bytes(4, 'big')
    b[12:16] = (2).to_bytes(4, 'big'); b[16:20] = len(ws).to_bytes(4, 'big')
    for i, bb in enumerate(b):
        cpu.wb(at + i, bb)
    return len(b)


M7, M5 = 0x0d1a0000, 0x0d1b0000


def mylist_tags(cpu, owner, gen, n7=None, n5=None, present7=None):
    """MYLIST as build_link.py publishes it, owner = the id it fetched for: {4, PWV7 (n7 bytes at M7), 0, PWV5 (n5 at M5), 0}"""
    for k in range(17):
        cpu.poke32(MYLIST + 4 * k, 0)
    if n7:
        cpu.poke32(MYLIST + 8, int.from_bytes(b'PWV7', 'little')); cpu.poke32(MYLIST + 12, present7 or n7); cpu.poke32(MYLIST + 16, M7)
    if n5:
        cpu.poke32(MYLIST + 40, int.from_bytes(b'PWV5', 'little')); cpu.poke32(MYLIST + 44, n5); cpu.poke32(MYLIST + 48, M5)
    cpu.poke32(MYLIST, 4); cpu.poke32(MYGEN, gen); cpu.poke32(MYOWNER, owner)


words5 = [rnd.randrange(0x10000) for _ in range(len(triples))]       # this track's PWV5 (the RGB step of the chain)
nt = 0x18 + 3 * len(triples)
for what, kw, has5, want in (
        ("PWV7 + PWV5 usable: 3-band", {}, True, '3band'),
        ("PWV7 entry bytes 2: RGB", dict(eb=2), True, 'rgb'),
        ("PWV7 tag length = header: RGB", dict(tlen=0x18), True, 'rgb'),
        ("PWV7 tag length one entry short (entry fit): RGB", dict(tlen=nt - 3), True, 'rgb'),
        ("PWV7 header 0x14 (the draws need 0x18): RGB", dict(hdr=0x14), True, 'rgb'),
        ("PWV7 unusable, no PWV5: the stock blue", dict(eb=2), False, 'blue'),
        ("PWV7 missing, PWV5 usable: RGB", None, True, 'rgb'),
        ("both missing: the stock blue", None, False, 'blue')):
    for src in (LINK, OWN):
        cpu = make_cpu(mk(triples, count_list=0))
        cpu.poke32(CTX + 0x13b8, 0)                                 # (own media: an empty stock list)
        setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
        n7 = blk7(cpu, M7, triples, **kw) if kw is not None else None
        n5 = blk5(cpu, M5, words5) if has5 else None
        mylist_tags(cpu, 9, 2, n7, n5)
        cpu, rows = call(cpu, 3, 4, 7, 0)
        ok = {'3band': cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0),
              'rgb': cpu.pc == EXIT and rows == rgb_model(words5, 3, 4, 0),
              'blue': cpu.pc == BLUE}[want]
        check(ok, f"[{VIEW}] chain [{'LINK' if src == LINK else 'own'}] {what}")
# a capped PWV7 copy (the LINK cap on a long track): the tag's own header passes, 3-band as far as it was fetched, then RGB
cpu = make_cpu(mk(triples, count_list=0)); setsrc(cpu, LINK)
n7 = blk7(cpu, M7, triples); n5 = blk5(cpu, M5, words5)
mylist_tags(cpu, 9, 2, n7, n5, present7=0x18 + 3 * 250)
cpu, rows = call(cpu, 246, 4, 11, 0, idx=246)
check(cpu.pc == EXIT and rows == model_column(triples, 246, 4, 0), f"[{VIEW}] capped PWV7: 3-band inside the bytes present")
cpu, rows = call(cpu, 250, 4, 12, 0, idx=250)
check(cpu.pc == EXIT and rows == rgb_model(words5, 250, 4, 0), f"[{VIEW}] capped PWV7: past them the RGB path (this track's PWV5)")
# (c) owner: MYLIST of another track (its PWV7 + PWV5 of this request's count) -> never drawn
for src, what in ((LINK, 'LINK'), (OWN, 'own')):
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0)
    setsrc(cpu, src)
    n7 = blk7(cpu, M7, decoy); n5 = blk5(cpu, M5, old_words)
    mylist_tags(cpu, 4, 2, n7, n5)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == BLUE and cpu.peek32(CC7 + 12) == 0, f"[{VIEW}] owner [{what}]: MYLIST of another track (id 4): the stock blue, never its tags")
    # the same request once this track's fetch has published (MYGEN moved): its own 3-band
    n7 = blk7(cpu, M7, triples); n5 = blk5(cpu, M5, words5)
    mylist_tags(cpu, 9, 3, n7, n5)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), f"[{VIEW}] owner [{what}]: this track's publish (MYGEN moved): its 3-band")
# pending (this id, count 0) -> the fallback for now (RGB from the stock list on own media, blue on LINK), 3-band at the publish
for src, what, first in ((LINK, 'LINK', 'blue'), (OWN, 'own', 'rgb')):
    cpu = make_cpu(mk(triples, count_list=0))
    stock_list(cpu, words5)
    setsrc(cpu, src)
    mylist_set(cpu, 0, 5); cpu.poke32(MYOWNER, 9)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    ok = (cpu.pc == BLUE) if first == 'blue' else (cpu.pc == EXIT and rows == rgb_model(words5, 3, 4, 0))
    check(ok, f"[{VIEW}] pending [{what}]: this track's fetch running: {first} for now")
    n7 = blk7(cpu, M7, triples); n5 = blk5(cpu, M5, words5)
    mylist_tags(cpu, 9, 6, n7, n5)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0), f"[{VIEW}] pending [{what}]: published: 3-band")
print(f"  [{VIEW}] 2026-11-13: MK2 tag checks on PWV7, 3Band -> RGB -> blue from MYLIST, owner, pending")
# MYLIST names the whole track key: the same rekordbox id from another source (own USB #9 while a
# LINK #9 is on the deck, its 0x2b04 wrapper skipped) is another track -- its PWV7 + PWV5 of this very count are never drawn
for src, osrc, what in ((LINK, OWN, 'LINK request, MYLIST own USB #9'), (OWN, LINK, 'own request, MYLIST a LINK #9')):
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0)
    setsrc(cpu, src)
    n7 = blk7(cpu, M7, decoy); n5 = blk5(cpu, M5, old_words)
    mylist_tags(cpu, 9, 2, n7, n5)
    cpu.poke32(MYOWNER + 4, osrc)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check(cpu.pc == BLUE and cpu.peek32(CC7 + 12) == 0, f"[{VIEW}] key [{what}], same count: the stock blue, never its tags")
# own media, the stock list's PWV5 at another count (another track's .EXT parse): not taken for
# the RGB step -> the stock blue; at this count -> RGB from it
for delta, want in ((0, 'rgb'), (7, 'blue')):
    cpu = make_cpu(mk(triples, count_list=0))
    stock_list(cpu, old_words)
    cpu.poke32(REQOBJ, len(triples) + delta)
    setsrc(cpu, OWN)
    mylist_set(cpu, 4, 3); cpu.poke32(MYOWNER, 9)
    cpu, rows = call(cpu, 3, 4, 7, 0)
    ok = (cpu.pc == EXIT and rows == rgb_model(old_words, 3, 4, 0)) if want == 'rgb' else cpu.pc == BLUE
    check(ok, f"[{VIEW}] stock identity: own, stock PWV5 {'at' if not delta else 'not at'} this request's count: {want}")
print(f"  [{VIEW}] review fixes: whole track key, the stock list's identity")

# (LINK_C1) PWV7 and PWV5 share one LINK slot (build_link.py: one detail tag per D claim, the claim
# zeroes both entries).  A stale entry of one tag over the other tag's bytes must never be drawn: (a) tagok's fourcc check
# on its own (the other tag's fourcc on a head that is otherwise this tag's: unusable), both ways; (b) end to end through
# the refresh with real heads (fourcc AND entry bytes differ): a stale PWV5 entry over PWV7 bytes / a stale PWV7 entry over
# PWV5 bytes -> the stock blue, the controls on the same slot draw; (c) a colour switch while loaded: the slot re-filled
# with the other tag does not change what a decided request draws (the renderer draws its private copy BUF7).  Runs on
# every image (with LINK_C1=0 the slots are apart, the same entries must still be refused).
SH = 0x0d1d0000                                         # the shared slot (any RAM: the renderers only see the entry)
FAR_TAGOK = FAR + 0x1c00 if FAR else None
c1_new = c1_fail = 0


def check_c1(cond, msg):
    global c1_new, c1_fail
    c1_new += 1
    if not cond:
        c1_fail += 1
        print("  FAIL (T4-10g)", msg)


def ent(cpu, at, tagv, size, ptr):
    cpu.poke32(at, 0); cpu.poke32(at + 4, int.from_bytes(tagv, 'little')); cpu.poke32(at + 8, size); cpu.poke32(at + 12, ptr)


def dgroup(cpu, gen, e7=None, e5=None, owner=9):
    """MYLIST's D group published for owner: e7 / e5 = (tag, size, ptr) of the PWV7 / PWV5 entries (None = zero)"""
    for k in range(17):
        cpu.poke32(MYLIST + 4 * k, 0)
    if e7:
        ent(cpu, LL.E_PWV7, *e7)
    if e5:
        ent(cpu, LL.E_PWV5, *e5)
    cpu.poke32(MYLIST, 4); cpu.poke32(MYGEN, gen); cpu.poke32(MYOWNER, owner)


if FAR_TAGOK and _u16(FAR_TAGOK) == 0x5302:
    TK = 0x0d0e0000
    def tk(cpu, size, ptr, fourcc, eb):
        cpu.poke32(TK + 8, size); cpu.poke32(TK + 12, ptr)
        cpu.r[0] = TK; cpu.r[5] = int.from_bytes(fourcc, 'little'); cpu.r[6] = eb; cpu.r[15] = STACK
        return cpu.call(FAR_TAGOK, (), max_steps=1_000_000)
    for want, head, eb in ((b'PWV5', b'PWV7', 2), (b'PWV7', b'PWV5', 3)):
        cpu = make_cpu(mk(triples, count_list=0))
        hb = bytearray(head + (0x18).to_bytes(4, 'big') + (0x18 + eb * 100).to_bytes(4, 'big') + eb.to_bytes(4, 'big')
                       + (100).to_bytes(4, 'big') + bytes(4 + eb * 100))
        for i, bb in enumerate(hb):
            cpu.wb(SH + i, bb)
        check_c1(tk(cpu, len(hb), SH, want, eb) == 0,
                 f"[{VIEW}] tagok fourcc alone: a {want.decode()} lookup on a {head.decode()} head (entry bytes {eb}, as "
                 f"{want.decode()}'s): unusable")
        hb[0:4] = want
        for i, bb in enumerate(hb[:4]):
            cpu.wb(SH + i, bb)
        check_c1(tk(cpu, len(hb), SH, want, eb) == SH, f"[{VIEW}] tagok control: the same head as {want.decode()}: usable")
else:
    check_c1(False, f"[{VIEW}] tagok not found at the far page + 0x1c00")
for src in (LINK, OWN):
    sname = 'LINK' if src == LINK else 'own'
    # (b) stale PWV5 entry over PWV7 bytes: 3Band request, PWV7 entry zero (a later claim) -> RGB step refuses -> blue
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0); setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
    n7 = blk7(cpu, SH, triples)
    dgroup(cpu, 2, e5=(b'PWV5', n7, SH))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check_c1(cpu.pc == BLUE and cpu.peek32(CC7 + 12) == 0 and cpu.peek32(0x080fff00 + 12) == 0,
             f"[{VIEW}] shared slot [{sname}]: a stale PWV5 entry over PWV7 bytes: the stock blue, nothing cached")
    # (b) stale PWV7 entry over PWV5 bytes -> 3-band refuses, RGB step has no PWV5 entry -> blue
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0); setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
    n5 = blk5(cpu, SH, words5)
    dgroup(cpu, 2, e7=(b'PWV7', n5, SH))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check_c1(cpu.pc == BLUE and cpu.peek32(CC7 + 12) == 0 and cpu.peek32(0x080fff00 + 12) == 0,
             f"[{VIEW}] shared slot [{sname}]: a stale PWV7 entry over PWV5 bytes: the stock blue, nothing cached")
    # both stale entries over the slot: only the one matching the bytes is drawn (PWV7 bytes -> 3-band, PWV5 bytes -> RGB)
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0); setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
    n7 = blk7(cpu, SH, triples)
    dgroup(cpu, 2, e7=(b'PWV7', n7, SH), e5=(b'PWV5', n7, SH))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check_c1(cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0),
             f"[{VIEW}] shared slot [{sname}]: control, the slot holds PWV7: 3-band")
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0); setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
    n5 = blk5(cpu, SH, words5)
    dgroup(cpu, 2, e7=(b'PWV7', n5, SH), e5=(b'PWV5', n5, SH))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    check_c1(cpu.pc == EXIT and rows == rgb_model(words5, 3, 4, 0),
             f"[{VIEW}] shared slot [{sname}]: the slot holds PWV5, stale PWV7 entry: the 3Band -> RGB step draws its PWV5")
    # (c) colour switch while loaded: 3Band decided from the slot (copied into BUF7), then the slot is re-filled with PWV5
    # (RGB picked: claim + fetch + publish, MYGEN moved) and back to PWV7 claimed (pending): the decided request keeps
    # drawing its own copy, whatever the slot holds
    cpu = make_cpu(mk(triples, count_list=0)); cpu.poke32(CTX + 0x13b8, 0); setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
    n7 = blk7(cpu, SH, triples)
    dgroup(cpu, 2, e7=(b'PWV7', n7, SH))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    ok1 = cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0) and cpu.peek32(CC7 + 12) == 1
    n5 = blk5(cpu, SH, words5)
    for k in range((n5 + 3) & ~3, n7 + 4, 4):
        cpu.poke32(SH + k, 0x5a5a5a5a)                  # (the rest of the old PWV7 bytes: garbage)
    dgroup(cpu, 3, e5=(b'PWV5', n5, SH))
    cpu, rows = call(cpu, 3, 4, 7, 0)
    ok2 = cpu.pc == EXIT and rows == model_column(triples, 3, 4, 0)
    for k in range(17):
        cpu.poke32(MYLIST + 4 * k, 0)
    cpu.poke32(MYGEN, 4)                                # a 3Band claim (state 0) for this key
    cpu, rows = call(cpu, 250, 4, 12, 0, idx=250)
    ok3 = cpu.pc == EXIT and rows == model_column(triples, 250, 4, 0)
    check_c1(ok1 and ok2 and ok3, f"[{VIEW}] colour switch [{sname}]: the decided 3-band request draws its private copy "
             f"while the shared slot is re-filled ({ok1}, {ok2}, {ok3})")
print(f"  [{VIEW}] (T4-10g) LINK_C1 shared slot: {c1_new - c1_fail}/{c1_new} checks passed")
fails += c1_fail; total += c1_new

# this view's config: band3's contract +0..+16, its RGB fallback = rgb_b3fb
if VCFG:
    cw = [_u32(VCFG + 4 * i) for i in range(6)]
    check_new(cw[:5] == [BASE, ROWS, -ROW & 0xffffffff, EXIT, B3FB],
              f"[{VIEW}] T4-4: config {VCFG:#x} = {BASE:#x}/{ROWS}/-{ROW:#x}/EXIT/rgb_b3fb, got {[hex(x) for x in cw]}")
    check_new(BLUE is not None and cw[5] == BLUE and FAR < BLUE < B3FB and _u16(BLUE) == 0x6cb2,
              f"[{VIEW}] config +20 = blue_fast in the far page ({cw[5]:#x}, the detail's {BLUE or 0:#x})")
    # band3's background ramp: its BL_rampend literal -> 64 halfwords ramp(64)..ramp(1), in band3's own page part
    _rt = [((k >> 3) << 11) | ((k >> 2) << 5) | (k >> 3) for k in range(64, 0, -1)]
    _ld1 = [_lit(pc) for pc in range(FAR, FAR + 0x380, 2) if _u16(pc) >> 8 == 0xd1]     # band3's mov.l @(disp,pc),r1
    _re = [a for a in _ld1 if FAR <= _u32(a) - 128 < FAR + 0x800 and [_u16(_u32(a) - 128 + 2 * i) for i in range(64)] == _rt]
    check_new(len(_re) == 1, f"[{VIEW}] band3's ramp table: one r1 literal of its end, 64 x ramp(64..1) {[hex(a) for a in _re]}")
else:
    check_new(False, f"[{VIEW}] T4-4: no config load (mov.l X_cfg,r11) in the entry {CAVE:#x}")
# the constants above against the stage symbols, when Combined passes them (--syms)
symcheck.run(sys.argv, {'CC7': CC7, 'BUF7': BUF7, 'ROOM7': ROOM7_TOP - BUF7, 'MYLIST': MYLIST, 'MYOWNER': MYOWNER,
                        **({'C1': 1, 'ROOM7_TOP': LL.PWV6_SLOT, 'PWV7_SLOT': int(os.environ.get('RGB_RGBBUF', '0x09200000'), 0),
                            'PWV7_CAP': LL.CAP5, 'PWV6_SLOT': LL.PWV6_SLOT} if C1IMG else {'BUF2EX': 0x095a0000}),
                        'BTAB6': 0x09521000, 'CC': 0x080fff00}, check)
print(f"[{VIEW}] T4-4 additions: {ntotal - nfails}/{ntotal} new checks passed" + (f", {nfails} FAILED" if nfails else ""))
print(f"{total - fails}/{total} checks passed (+{ntotal} new: {ntotal - nfails}/{ntotal})")
sys.exit(1 if fails or nfails else 0)
