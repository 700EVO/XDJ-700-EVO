"""Unit-test the RGB overview port on the SH-4 interpreter.

 1. EQUIVALENCE: the MK2's original FUN_094ebc4a (run from the MK2 image) and the transplanted copy in the
    700 cave (run from the patched 700 image) are fed the same random PWV4 data (loud, quiet, silent,
    saturated tracks) and must produce byte-identical 600 x 6 byte tables.
 2. RASTERIZER: ov_wrap (the 700 hook) paints the 500 columns; compared with a Python model of the MK2
    overview rasterizer FUN_095290f2 (bottom-aligned branch).
 3. FALLBACKS: BLUE mode, missing/odd PWV4, missing/mismatching PWV5 (LINK), bad bitmap -> the
    bitmap must stay untouched and the real flush (0x08c2c984) must still be reached with the handle.
 4. REQUEST CACHE (the MK2 builds its waveform request WITH the converted colour data): the stock tag list is read and the PWV4
    converted once per new waveform request (key = request+8, PWV3 object, column count) into a private table; later frames
    only rasterize from it, whatever the stock code does to the tag list meanwhile (it clears and rebuilds it while the old
    request is still drawn -- the blue flash on every load).  A new request without usable colour data is blue at once.

usage: verify_overview.py <patched 700 app> <MK2 app>
"""
import sys, os, random, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL

APP7 = bytearray(open(sys.argv[1], 'rb').read())
# a LINK_SEPMSG=1 image keeps the overview tags (PWV4 / PWV6) in MYLIST's O group, with its own
# owner and state (linklayout.py); the scenarios below set MYLIST up as the one-list layout (count + MYOWNER): each such
# poke also sets the O group, i.e. every scenario is played as both groups of that track claimed / published together.
# The groups' separate behaviour is verify_link.py's (verify_link_sep.py: findtag truth table, ov_rel, h433).
import linklayout as _LL
if _LL.image_sepmsg(APP7):
    _LL.mirror_o_group(CPU)
from trkmode import mode_byte
MODE = mode_byte(APP7)                  # the deck track's colour byte: DEVSET_COLOR (own media), or TRKCOL (RGB_VERIFY_TRK=1)
APPK = bytearray(open(sys.argv[2], 'rb').read())
B = 0x08000000
MK_CONV = 0x094ebc4a
CONV = 0x080fd002
WRAP = None
FLUSH = 0x08c2c984
fails = total = 0


def check(c, m):
    global fails, total
    total += 1
    if not c:
        fails += 1
        print("  FAIL", m)


# --- find ov_wrap through the patched literal
WRAP = struct.unpack_from('<I', APP7, 0x08dbc5c8 - B)[0]
assert 0x080fd000 <= WRAP < 0x080ff000, hex(WRAP)

OBJ, OUTP, RAW, SCR = 0x0d000000, 0x0d000100, 0x0d010000, 0x09400000
HEAP = 0x0d800000


def make_pwv4(kind, rnd):
    out = bytearray()
    for i in range(1200):
        if kind == 'loud':
            e = [rnd.randrange(256) for _ in range(6)]
        elif kind == 'quiet':
            e = [rnd.randrange(0, 14) for _ in range(6)]
        elif kind == 'silent':
            e = [0] * 6
        elif kind == 'mixed':
            e = [rnd.randrange(256) for _ in range(6)] if rnd.random() < 0.5 else [0] * 6
        elif kind == 'sat':
            e = [255] * 6
        else:                                   # bands like real data: [lo,mid,hi height, r,g,b-ish]
            e = [rnd.randrange(200, 256), rnd.randrange(0, 90), rnd.randrange(0, 60), rnd.randrange(0, 255), rnd.randrange(0, 255), rnd.randrange(0, 255)]
        out += bytes(e)
    return bytes(out)


def malloc_stub(heap):
    def f(cpu):
        n = cpu.r[4]
        p = heap[0]
        heap[0] = (p + n + 31) & ~31
        cpu.r[0] = p
    return f


def run_conv(cpu, entry, raw):
    for i, b in enumerate(raw):
        cpu.wb(RAW + i, b)
    cpu.poke32(OBJ, 1200); cpu.poke32(OBJ + 4, 7200); cpu.poke32(OBJ + 8, 6); cpu.poke32(OBJ + 12, RAW)
    cpu.poke32(OUTP, 0)
    cpu.r[15] = 0x0d900000
    rv = cpu.call(entry, (OBJ, OUTP), max_steps=3_000_000)
    out = cpu.peek32(OUTP)
    return rv, out


# ---------------------------------------------------------------- 1. equivalence of the transplant
rnd = random.Random(7)
for kind in ('loud', 'quiet', 'silent', 'mixed', 'sat', 'bands', 'bands', 'quiet'):
    raw = make_pwv4(kind, rnd)
    # original MK2 function; malloc/free are the only OS calls
    ck = CPU(APPK)
    heap = [HEAP]
    ck.stubs[0x093829f4 & 0x1fffffff] = malloc_stub(heap)
    ck.stubs[0x09382a9a & 0x1fffffff] = lambda c: None
    rk, ok_ = run_conv(ck, MK_CONV, raw)
    tab_k = bytes(ck.rb(ok_ + i) for i in range(3600))
    # transplanted copy: its own shims run inside the image
    c7 = CPU(APP7)
    BUMP = 0x080fd7a8 + 0x40                              # the word allocated right after the 0x40-byte shim area
    c7.poke32(BUMP, SCR)                                  # reset the bump allocator exactly as ov_wrap does
    r7, o7 = run_conv(c7, CONV, raw)
    tab_7 = bytes(c7.rb(o7 + i) for i in range(3600))
    check(rk == 0 and r7 == 0, f"{kind}: both return 0 ({rk}, {r7})")
    check(o7 == SCR, f"{kind}: transplant output buffer at scratch ({o7:#x})")
    check(tab_k == tab_7, f"{kind}: tables differ ({sum(a != b for a, b in zip(tab_k, tab_7))} bytes)")
    print(f"  equivalence {kind:7s}: {'identical' if tab_k == tab_7 else 'DIFFERENT'} ({len(tab_k)} bytes, first entry {tab_k[:6].hex()})")


# ---------------------------------------------------------------- 2./3. wrapper
BLUE_RAMP1 = [0x0a4e, 0x0b11, 0x0377, 0x0c55, 0x5c95, 0x6c97, 0x6c97, 0x9d77]   # MK2 0x09529404 -> RAM table (outer)
BLUE_RAMP2 = [0x1313, 0x1417, 0x0c9f, 0x15dd, 0x7e1c, 0x961f, 0x961f, 0xd75f]   # MK2 0x09529408 -> RAM table (inner)


def model_overview(table, W, blue=False):
    """the MK2 rasterizer FUN_095290f2 on a converted table; blue: its BLUE mode (colours from the two blue ramps, indexed
    by (byte 4 >> 1) & 7), else RGB (the entry's own two colours)"""
    bm = {}
    for c in range(500):
        e = table[(c + c // 5) * 6:(c + c // 5) * 6 + 6]
        colA = e[0] | e[1] << 8
        colB = e[2] | e[3] << 8
        if blue:
            colA, colB = BLUE_RAMP1[(e[4] >> 1) & 7], BLUE_RAMP2[(e[4] >> 1) & 7]
        b5 = e[5]
        w = e[4] | e[5] << 8
        outer = ((b5 >> 2) << 2) * 205 >> 10
        outer = max(outer, 1) if outer == 0 else outer
        outer = min(outer, 34)
        inner = (((w >> 4) & 0x3f) << 2) * 205 >> 10
        inner = min(inner, outer)
        for r in range(34):
            bm[(33 - r, c)] = colB if r < inner else (colA if r < outer else 0)
    return bm


CTX, PW4, PW5, REQOBJ, BASE = 0x0d200000, 0x0d300000, 0x0d380000, 0x0d3c0000, 0x0d600000
FRAME = 0x0d900000


OVC, OTAB = 0x080fff40, 0x09520000
BUMP_ADDR = 0x080fd7a8 + 0x40


def setup_wrap(c, mode=3, ctx=CTX, with5=True, with4=True, c5_delta=0, size4=0x1c38, hdr4=0x18, req_obj=REQOBJ, req_key=0x0ba281f0,
               base=BASE, width_px=504, raw=None, tag4=b'PWV4', handle=0x12345678, cols=51646):
    c.wb(MODE, mode)                                  # the deck track's colour byte (trkmode.py)
    c.poke32(0x09826be4, ctx)
    # tag list: [PWV5, PWV4]
    lst = ctx + 0x13b8
    entries = []
    if with5: entries.append((b'PWV5', 0x18 + 2 * cols, PW5))
    if with4: entries.append((tag4, size4, PW4))
    if 0 < ctx < 0x10000000:
        c.poke32(lst, len(entries))
        for i, (t, sz, p) in enumerate(entries):
            c.poke32(lst + 4 + 16 * i, 0); c.poke32(lst + 8 + 16 * i, int.from_bytes(t, 'little'))
            c.poke32(lst + 12 + 16 * i, sz); c.poke32(lst + 16 + 16 * i, p)
    blk4 = bytearray(b'PWV4' + hdr4.to_bytes(4, 'big') + (7224).to_bytes(4, 'big') + (6).to_bytes(4, 'big') + (1200).to_bytes(4, 'big') + bytes(4)) + bytearray(raw or make_pwv4('bands', random.Random(3)))
    for i, b in enumerate(blk4): c.wb(PW4 + i, b)
    blk5 = bytearray(b'PWV5' + (0x18).to_bytes(4, 'big') + (0x18 + 2 * cols).to_bytes(4, 'big') + (2).to_bytes(4, 'big') + cols.to_bytes(4, 'big') + bytes(4))
    for i, b in enumerate(blk5): c.wb(PW5 + i, b)
    c.poke32(0x0c0ce408 + 8, req_key)
    c.poke32(0x0c0ce408 + 0xc, req_obj)
    if req_obj: c.poke32(req_obj, cols + c5_delta)
    c.bm_handle = handle; c.bm_base = base; c.bm_width = width_px


def exec_wrap(c):
    """one call of ov_wrap; the bitmap area is refilled with the transparent key first"""
    sp = FRAME
    c.poke32(sp, c.bm_width); c.poke32(sp + 4, c.bm_base)
    c.r[15] = sp
    c.r[4] = c.bm_handle
    for k in range(0, 34 * 1100 * 2, 4):
        c.poke32(BASE + k, 0xf81ff81f)
    flushed = []
    c.stubs[FLUSH & 0x1fffffff] = lambda cpu: flushed.append(cpu.r[4])
    c.stubs[0x093829f4 & 0x1fffffff] = malloc_stub([HEAP])
    c.pr = RET_SENTINEL
    c.pc = WRAP
    n = 0
    while c.pc != RET_SENTINEL:
        c.step(); n += 1
        assert n < 6_000_000, "runaway"
    return c, flushed


def run_wrap(**kw):
    c = CPU(bytearray(APP7))
    setup_wrap(c, **kw)
    return exec_wrap(c)


raw_bands = make_pwv4('bands', random.Random(3))
# reference table from the original MK2 code
ck = CPU(APPK); ck.stubs[0x093829f4 & 0x1fffffff] = malloc_stub([HEAP]); ck.stubs[0x09382a9a & 0x1fffffff] = lambda c: None
rk, ok_ = run_conv(ck, MK_CONV, raw_bands)
table = bytes(ck.rb(ok_ + i) for i in range(3600))
exp = model_overview(table, 504)
exp_blue = model_overview(table, 504, blue=True)
# the ramps in the app are the MK2's (read from its data ROM by build_overview.py)
check(any(APP7[a - B:a - B + 32] == struct.pack('<16H', *BLUE_RAMP1, *BLUE_RAMP2) for a in range(0x080fd000, 0x080fff00, 2)),
      "the MK2's two blue ramps are in the overview cave")


def pixels_ok(c, expected):
    return sum(1 for (y, x), v in expected.items() if c.read(BASE + (y * 504 + x) * 2, 2) != v)


c, fl = run_wrap(raw=raw_bands)
mism = pixels_ok(c, exp)
check(mism == 0, f"RGB overview: {mism} of {34 * 500} pixels differ from the MK2 rasterizer model")
check(fl == [0x12345678], f"RGB overview: flush called once with the handle ({[hex(x) for x in fl]})")
print(f"  rasterizer vs MK2 model: {34 * 500 - mism}/{34 * 500} pixels identical, flush reached with handle")
check(bytes(c.rb(OTAB + i) for i in range(3600)) == table, "cache: OTAB holds the MK2 converter's table byte for byte")
check(c.peek32(OVC) == 0x0ba281f0 and c.peek32(OVC + 4) == REQOBJ and c.peek32(OVC + 8) == 51646 and c.peek32(OVC + 12) == 1, "cache: key + state stored")


def untouched(c, w=504):
    return all(c.read(BASE + (y * w + x) * 2, 2) == 0xf81f for y in range(34) for x in range(0, 500, 7))


def black_cleared(c, w=504):
    # RGB mode + colour data not ready yet: ov_wrap clears the 500x34 overview area to black,
    # like the MK2 (which never shows the stock blue in RGB mode). See build_overview.py.
    return all(c.read(BASE + (y * w + x) * 2, 2) == 0 for y in range(34) for x in range(0, 500, 7))


def fallback(name, expect='blue', **kw):
    c, fl = run_wrap(raw=raw_bands, **kw)
    check(fl == [0x12345678], f"{name}: flush must still be called with the handle ({fl})")
    if expect == 'black':
        check(black_cleared(c), f"{name}: overview cleared to black (RGB mode, colour data not ready)")
    elif expect == 'rgb':
        mism = pixels_ok(c, exp)
        check(mism == 0, f"{name}: the RGB overview ({mism} of {34 * 500} pixels differ from the MK2 model)")
    elif expect == 'mk2blue':
        mism = pixels_ok(c, exp_blue)
        check(mism == 0, f"{name}: the MK2's blue overview ({mism} of {34 * 500} pixels differ from its model)")
    else:
        check(untouched(c), f"{name}: stock blue overview left untouched")
    print(f"  fallback ok: {name} [{expect}]")


# BLUE mode: the MK2's blue overview from the same converted table; any byte but 3 / 4 is BLUE, as the stock
# reads it. Without PWV4 the 700's stock blue, while the data is not ready black -- as in RGB mode.
fallback("mode BLUE (byte 1)", 'mk2blue', mode=1)
fallback("mode byte 0", 'mk2blue', mode=0)
fallback("BLUE mode, PWV4 missing (old export -> the 700's stock blue)", mode=1, with4=False)
fallback("BLUE mode, own stock list without PWV5: not provably this request's (review fix 2026-11-13) -> the stock blue; the MK2's PWV4-alone is MYLIST's, see (m)", mode=1, with5=False)
fallback("BLUE mode, bitmap width too small", mode=1, width_px=400)
fallback("no USB context, MYLIST names no track: nothing readable = absent, the stock blue (2026-11-13; was black)", ctx=0)
fallback("context outside RAM: the stock blue (2026-11-13; was black)", ctx=0x20000000)
fallback("PWV4 missing (old export -> blue)", with4=False)
fallback("PWV4 tag renamed", tag4=b'PWV9')
fallback("PWV4 list size 4 bytes over the tag (MK2 checks the tag's own head): RGB (2026-11-13; was black)", size4=0x1c3c, expect='rgb')
fallback("PWV4 list size short of the entries: the stock blue (2026-11-13; was black)", size4=0x1c34)
fallback("PWV4 header 0x1c (entry fit fails: 7200 > 7224 - 0x1c): the stock blue (2026-11-13; was black)", hdr4=0x1c)
fallback("own stock list without PWV5: not provably this request's (review fix 2026-11-13) -> the stock blue (never black)", with5=False)
fallback("own stock list's PWV5 count 3 under the request's (past NEAR 2): another track's parse (review fix) -> the stock blue", c5_delta=3)
fallback("own stock list's PWV5 count 3 over the request's (past NEAR 2): another track's parse (review fix) -> the stock blue", c5_delta=-3)
# rekordbox writes PWV5 = PWV3 + 1 for ~1 % of real tracks (31 of 3027 analysis sets): within NEAR = 2
# the stock list is this request's (an exact count fingerprint would draw those tracks' overview black for good)
for d in (-1, 1, -2, 2):
    fallback(f"own stock list's PWV5 count = the request's {-d:+d} (within NEAR): this track's parse -> RGB", c5_delta=d, expect='rgb')
fallback("BLUE mode, own stock list's PWV5 count = the request's + 1 (within NEAR): the MK2's blue overview", mode=1, c5_delta=-1, expect='mk2blue')
fallback("no waveform request object", req_obj=0, expect='black')
fallback("request object outside RAM", req_obj=0x20000000, expect='black')
fallback("bitmap base null", base=0)
fallback("bitmap width too small", width_px=400)
fallback("bitmap width too large", width_px=3000)


# ---------------------------------------------------------------- 4. request cache
def warm(**kw):
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_bands, **kw)
    c, fl = exec_wrap(c)
    return c


def again(c, **kw):
    kw.setdefault('raw', raw_bands)
    setup_wrap(c, **kw)
    c.pr = RET_SENTINEL
    return exec_wrap(c)


# (a) the old request keeps its colour overview while the stock code clears / rebuilds the tag list
for what, kw in (("tag list cleared", dict(with4=False, with5=False)),
                 ("USB context null", dict(ctx=0)),
                 ("PWV4 tag renamed", dict(tag4=b'PWV9')),
                 ("PWV5 of the NEXT track listed (other count) while the old request is drawn", dict(cols=40000, c5_delta=11646)),
                 ("tag data overwritten", dict(raw=bytes(7200)))):
    c = warm()
    c, fl = again(c, **kw)
    check(fl == [0x12345678] and pixels_ok(c, exp) == 0, f"cache: old request stays colour while: {what}")

# (b) a new request (key changes) is converted again, from the NEW track's PWV4
raw_other = make_pwv4('loud', random.Random(11))
rk2, ok2 = run_conv(ck, MK_CONV, raw_other)
exp_other = model_overview(bytes(ck.rb(ok2 + i) for i in range(3600)), 504)
for what, kw in (("request+8 changes", dict(req_key=0x0ba27b30)), ("column count changes", dict(cols=40000))):
    c = warm()
    c, fl = again(c, raw=raw_other, **kw)
    check(fl == [0x12345678] and pixels_ok(c, exp_other) == 0, f"cache: new request ({what}) shows the NEW track's colour overview")

# (c) a new request with genuinely absent PWV4 is blue (old export); sticky, so a late PWV4 cannot flip it; next request recovers
c = warm()
c, fl = again(c, req_key=0x0ba27b30, with4=False)
check(fl == [0x12345678] and untouched(c), "cache: new request without PWV4: stock blue at once")
c, fl = again(c, req_key=0x0ba27b30)
check(fl == [0x12345678] and untouched(c), "cache: a late PWV4 does not flip the same request")
c, fl = again(c, req_key=0x0ba28888)
check(fl == [0x12345678] and pixels_ok(c, exp) == 0, "cache: the next request picks the data up")

# (d) BLUE / RGB toggled while cached
c = warm()
c, fl = again(c, mode=1, with4=False, with5=False)
check(fl == [0x12345678] and pixels_ok(c, exp_blue) == 0, "toggle: BLUE mode draws the MK2's blue from the cache, list cleared")
c, fl = again(c, mode=3, with4=False, with5=False)
check(fl == [0x12345678] and pixels_ok(c, exp) == 0, "toggle: back to RGB draws from the cache even with the list cleared")

# (e) long tracks: the PWV5 column count is a 32-bit big-endian value
for cnt in (65535, 65536, 90000):
    c, fl = run_wrap(raw=raw_bands, cols=cnt)
    check(fl == [0x12345678] and pixels_ok(c, exp) == 0, f"long track ({cnt} columns): colour overview")

# (f) LINK: a settled-blue overview (no PWV4 when decided) is decided again once MYGEN (bumped by build_link.py on every
#     publish) has moved on, and then takes this track's tags from MYLIST (findtag looks there first) -- a cached LINK
#     reload makes its request visible before that track's tags have arrived
MYLIST, MYGEN = 0x094ff000, 0x094ff044
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands, with4=False)               # stock list readable, no PWV4: settled blue
c.poke32(0x0c0ce408 + 4, 7); c.poke32(0x0a8be60c + 4, 7)  # the request's / deck's rekordbox id 7
c.poke32(MYGEN, 5)
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC + 12) == 2, "gen: no PWV4 anywhere: settled blue")
c.poke32(MYLIST + 0x48, 7)                               # MYLIST's owner: this track (build_link.py)
c.poke32(MYLIST, 2)
for i, (t, sz, p) in enumerate(((b'PWV5', 0x18 + 2 * 51646, PW5), (b'PWV4', 0x1c38, PW4))):
    c.poke32(MYLIST + 4 + 16 * i, 0); c.poke32(MYLIST + 8 + 16 * i, int.from_bytes(t, 'little'))
    c.poke32(MYLIST + 12 + 16 * i, sz); c.poke32(MYLIST + 16 + 16 * i, p)
c, fl = exec_wrap(c)
check(untouched(c), "gen: this track's tags arrive, MYGEN unchanged: settled blue stands")
c.poke32(MYGEN, 6)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0 and c.peek32(OVC + 12) == 1, "gen: MYGEN moved on: the same request draws RGB from MYLIST")

# (g) the deck has moved on to another track (its key 0x0a8be60c changes the moment a track is loaded) but the stock has
#     not built that track's waveform request yet (WF_REQ+0/+4 still the previous key): the built overview is the
#     previous track's -> black, as on the MK2, until the request is the deck's track again (reqstale, build_rgb.py)
DECK, REQ = 0x0a8be60c, 0x0c0ce408
# (the tags here are in the stock list, i.e. an own-media track -- key 0x00010300; a track from player 1 (0x00010301)
#  takes its tags from MYLIST alone, see (i))
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands)
c.poke32(REQ, 0x00010300); c.poke32(REQ + 4, 3); c.poke32(DECK, 0x00010300); c.poke32(DECK + 4, 3)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0, "reqstale: request = the deck's track -> painted")
c.poke32(DECK + 4, 6)                                                           # track 6 loaded, request not built yet
c, fl = exec_wrap(c)
check(black_cleared(c) and fl == [0x12345678], "reqstale: the deck holds another track -> black (and flushed)")
check(c.peek32(OVC + 12) == 1, "reqstale: the built overview is kept for its request")
c.poke32(DECK, 0x00010301); c.poke32(DECK + 4, 3)                               # same id, another source
c, fl = exec_wrap(c)
check(black_cleared(c), "reqstale: same rekordbox id from another source -> black")
c.poke32(DECK, 0x00010300); c.poke32(DECK + 4, 3)                               # back to (or a reload of) the request's track
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0, "reqstale: the deck's track is the request's again -> painted")

# (h) TRACK SEARCH: the deck moves to the next track, and while the stock has not built that track's
#     request yet its mono buffer already switches to it.  That moves the cache key (MONO_BUF), but nothing may be rebuilt
#     from the previous track's request (its tags are still listed): black until the request is the deck's track, then
#     the NEW track's colour overview
MONO = 0x0ba3bfec
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands)
c.poke32(REQ, 0x00010300); c.poke32(REQ + 4, 3); c.poke32(DECK, 0x00010300); c.poke32(DECK + 4, 3)
c.poke32(MONO, 0x03020202)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0, "track search: track 3 painted")
c.poke32(DECK + 4, 6)                                                           # TRACK +: the deck is on track 6
c, fl = exec_wrap(c)
check(black_cleared(c) and fl == [0x12345678], "track search: deck on the next track -> black")
c.poke32(MONO, 0x02020202)                                                      # stock mono buffer now track 6's
for f in range(3):
    c, fl = exec_wrap(c)
    check(black_cleared(c) and fl == [0x12345678], f"track search: mono switched, request still the previous track -> black (frame {f})")
check(c.peek32(OVC + 16) == 0x03020202 and c.peek32(OVC + 12) == 1, "track search: nothing rebuilt from the previous request")
setup_wrap(c, raw=raw_other, req_key=0x0ba27b30, cols=40000); c.poke32(REQ + 4, 6)   # the stock builds track 6's request
c, fl = exec_wrap(c)
check(pixels_ok(c, exp_other) == 0 and fl == [0x12345678], "track search: track 6's request -> track 6's colour overview")
# a settled-blue (colour-less) track is black too while the deck holds another track
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands, with4=False)
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC + 12) == 2, "track search: colour-less track settled blue")
c.poke32(DECK + 4, 6)
c, fl = exec_wrap(c)
check(black_cleared(c), "track search: settled blue -> black while the deck holds another track")

# (i) a LINK track never borrows colour tags from the last own-USB track.  The stock list
#     (ctx+0x13b8) is the .EXT parse of this player's own media and still holds the previous USB track's tags while a LINK
#     track is on the deck; findtag reads it only when the deck key's low byte (the player the track comes from) is 0 =
#     own media.  A LINK track's tags are MYLIST's alone: count 0 (the LINK stage still fetching) = pending (black),
#     published = its own tags, or for a tag that did not come back: absent (the stock blue, settled).  The previous
#     track's PWV4 in the stock list must not be used: it would leave the overview black for good while the old PWV5's
#     count failed every frame, or show the previous track's overview when it matched.  Own media keep the stock list.
OWN, LINK = 0x00010300, 0x00010301                       # deck key word 0 = 0x000103pp, pp = the source player (0 = own media)
MY5, MY4 = 0x0d3a0000, 0x0d3b0000                        # this LINK track's tags where the LINK stage copied them


def keys(c, src, tid=7):
    """the deck's track and the waveform request built for it (reqstale passes)"""
    c.poke32(REQ, src); c.poke32(REQ + 4, tid); c.poke32(DECK, src); c.poke32(DECK + 4, tid)


def mylist_clear(c, gen, owner=None, src=None):
    """the LINK stage at a load: MYLIST count 0 + four zero entries (its fetches still running), its owner = the rekordbox
    id it fetches for (default: the deck's track, DECK_KEY+4)"""
    for k in range(17):
        c.poke32(MYLIST + 4 * k, 0)
    c.poke32(MYGEN, gen)
    c.poke32(MYLIST + 0x48, c.peek32(DECK + 4) if owner is None else owner)
    c.poke32(MYLIST + 0x4c, c.peek32(DECK) if src is None else src)    # its key word 0 (the deck's track)


def publish(c, gen, pwv5_cols=None, pwv4_raw=None, owner=None, src=None):
    """MYLIST as build_link.py publishes it: {4, PWV7, PWV6, PWV5, PWV4}; a tag that did not come back = a zero entry"""
    mylist_clear(c, gen - 1, owner, src)
    if pwv5_cols is not None:
        hdr = b'PWV5' + (0x18).to_bytes(4, 'big') + (0x18 + 2 * pwv5_cols).to_bytes(4, 'big') + (2).to_bytes(4, 'big') \
            + pwv5_cols.to_bytes(4, 'big') + bytes(4)
        for i, bb in enumerate(hdr): c.wb(MY5 + i, bb)
        c.poke32(MYLIST + 40, int.from_bytes(b'PWV5', 'little')); c.poke32(MYLIST + 44, 0x18 + 2 * pwv5_cols)
        c.poke32(MYLIST + 48, MY5)
    if pwv4_raw is not None:
        blk = b'PWV4' + (0x18).to_bytes(4, 'big') + (7224).to_bytes(4, 'big') + (6).to_bytes(4, 'big') \
            + (1200).to_bytes(4, 'big') + bytes(4) + pwv4_raw
        for i, bb in enumerate(blk): c.wb(MY4 + i, bb)
        c.poke32(MYLIST + 56, int.from_bytes(b'PWV4', 'little')); c.poke32(MYLIST + 60, 0x1c38); c.poke32(MYLIST + 64, MY4)
    c.poke32(MYLIST, 4)
    c.poke32(MYGEN, gen)


ck2 = CPU(APPK); ck2.stubs[0x093829f4 & 0x1fffffff] = malloc_stub([HEAP]); ck2.stubs[0x09382a9a & 0x1fffffff] = lambda c: None
_, o2 = run_conv(ck2, MK_CONV, raw_other)
tab_other = bytes(ck2.rb(o2 + i) for i in range(3600))
check(model_overview(tab_other, 504) == exp_other, "T3-8: the old USB track's reference overview")
exp_other_blue = model_overview(tab_other, 504, blue=True)

# (i1) USB track X (colour), then LINK track Y from a source without colour, Y's request with X's
#      column count (the worst case: X's PWV5 in the stock list passes the count check)
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_other)                             # the stock list: X's PWV5 + PWV4
keys(c, OWN, 3)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp_other) == 0, "T3-8 story: USB track X -> X's colour overview (the stock list)")
c.poke32(DECK, LINK); c.poke32(DECK + 4, 9)              # LINK track Y loaded: the deck key moves first
mylist_clear(c, 1)                                       # the LINK stage clears MYLIST and fetches
c, fl = exec_wrap(c)
check(black_cleared(c) and fl == [0x12345678], "T3-8 story: Y loaded, the request still X's: black (reqstale)")
c.poke32(REQ, LINK); c.poke32(REQ + 4, 9); c.poke32(REQ + 8, 0x0ba27b30)    # the stock builds Y's request
for f in range(3):
    c, fl = exec_wrap(c)
    check(black_cleared(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 0,
          f"T3-8 story: Y's request, MYLIST not published: pending (black), never X's PWV4 (frame {f})")
publish(c, 2)                                            # the source served no colour: {4, all zero}
for f in range(3):
    c, fl = exec_wrap(c)
    check(untouched(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 2,
          f"T3-8 story: Y's all-zero list published: the stock blue, settled (frame {f})")

# (i2) an all-zero LINK list + an old stock list, RGB and BLUE, the old PWV5 with this request's count or another one:
#      pending, then the stock blue -- never the old PWV4 (count equal: it would be painted), never endless black
#      (count differs: it would stay black, retrying every frame); a later publish retakes it, still blue
for mode, what in ((3, 'RGB'), (1, 'BLUE')):
    for delta, how in ((0, 'old PWV5 with this count'), (11, 'old PWV5 with another count')):
        c = CPU(bytearray(APP7))
        setup_wrap(c, raw=raw_other, mode=mode, c5_delta=delta)
        keys(c, LINK)
        mylist_clear(c, 5)
        for f in range(2):
            c, fl = exec_wrap(c)
            check(black_cleared(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 0,
                  f"T3-8 [{what}, {how}] all-zero LINK list not published yet: pending (black) (frame {f})")
        publish(c, 6)
        for f in range(3):
            c, fl = exec_wrap(c)
            check(untouched(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 2 and c.peek32(OVC + 20) == 6,
                  f"T3-8 [{what}, {how}] all-zero LINK list published: the stock blue, settled (frame {f})")
        publish(c, 7)                                    # another publish (the same colour-less track reloaded)
        c, fl = exec_wrap(c)
        check(untouched(c) and c.peek32(OVC + 12) == 2 and c.peek32(OVC + 20) == 7,
              f"T3-8 [{what}, {how}] MYGEN moved on, still all zero: retaken, the stock blue")

# (i3) a LINK list with PWV5 only (its PWV4 fetch failed) + a stock list holding a different PWV4 (the last USB track's,
#      its PWV5 with this count): the stock blue at once, never the old PWV4; own media with the same lists: the stock
#      list is this track's .EXT parse -> its PWV4
for mode, what, own_exp in ((3, 'RGB', exp_other), (1, 'BLUE', exp_other_blue)):
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode)
    keys(c, LINK)
    publish(c, 1, pwv5_cols=51646)
    for f in range(2):
        c, fl = exec_wrap(c)
        check(untouched(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 2,
              f"T3-8 [{what}] LINK list with PWV5 only + an old stock PWV4: the stock blue, never the old PWV4 (frame {f})")
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode)
    keys(c, OWN)
    publish(c, 1, pwv5_cols=51646)
    c, fl = exec_wrap(c)
    check(pixels_ok(c, own_exp) == 0 and c.peek32(OVC + 12) == 1,
          f"T3-8 [{what}] own USB, MYLIST without PWV4: the stock list's PWV4 (unchanged)")

# (i4) LINK with this track's PWV4 + PWV5 published while the stock list holds the old ones: its own overview (MYLIST)
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_other)
keys(c, LINK)
publish(c, 1, pwv5_cols=51646, pwv4_raw=raw_bands)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0 and c.peek32(OVC + 12) == 1, "T3-8 LINK list with its PWV4 + PWV5: its own overview, not the stock list's")

# (i5) own USB unchanged: MYLIST not published, or published all zero (the own dbserver answered nothing) -> the stock list
for pub, how in ((False, 'MYLIST empty'), (True, 'MYLIST published all zero')):
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_bands)
    keys(c, OWN)
    if pub:
        publish(c, 1)
    c, fl = exec_wrap(c)
    check(pixels_ok(c, exp) == 0 and c.peek32(OVC + 12) == 1, f"T3-8 own USB, {how}: the stock list's tags (unchanged)")
print("  T3-8: LINK tracks take MYLIST only (pending -> own tags / stock blue), own USB keeps the stock list")

# (j) colour fallback: PWV4 is checked with the XDJ-1000MK2's own tag checks (FUN_092cbf56 via tagok: fourcc,
#     header length < tag length, count != 0, count x entry bytes <= tag length - header length; + entry bytes 6, all
#     entries present) and handed to the MK2 converter as FUN_092cbf56 hands it: {count, count x 6, 6, entries}.  Every
#     PWV4 the MK2 would refuse is no PWV4: the mono overview, settled (state 2) -- never black.  PWV5 is not looked at.
def run_conv_n(cpu, entry, raw, n):
    for i, b in enumerate(raw):
        cpu.wb(RAW + i, b)
    cpu.poke32(OBJ, n); cpu.poke32(OBJ + 4, 6 * n); cpu.poke32(OBJ + 8, 6); cpu.poke32(OBJ + 12, RAW)
    cpu.poke32(OUTP, 0)
    cpu.r[15] = 0x0d900000
    rv = cpu.call(entry, (OBJ, OUTP), max_steps=3_000_000)
    return rv, cpu.peek32(OUTP)


def pwv4_tag(c, raw, n, hdr=0x18, tlen=None, eb=6, size=None, at=PW4, owner_list=True):
    """write a PWV4 tag of n entries into the stock list's PWV4 slot (setup_wrap's list: [PWV5, PWV4])"""
    tlen = hdr + 6 * n if tlen is None else tlen
    b = bytearray(b'PWV4' + hdr.to_bytes(4, 'big') + tlen.to_bytes(4, 'big') + eb.to_bytes(4, 'big') + n.to_bytes(4, 'big'))
    b += bytes(hdr - len(b)) + raw[:6 * n]
    for i, bb in enumerate(b):
        c.wb(at + i, bb)
    c.poke32(CTX + 0x13b8 + 4 + 16 + 8, len(b) if size is None else size)


for n in (1200, 1199, 600, 599, 300, 1):
    ckn = CPU(APPK); ckn.stubs[0x093829f4 & 0x1fffffff] = malloc_stub([HEAP]); ckn.stubs[0x09382a9a & 0x1fffffff] = lambda c: None
    rkn, okn = run_conv_n(ckn, MK_CONV, raw_bands, n)
    tab_n = bytes(ckn.rb(okn + i) for i in range(3600))
    for mode, blue in ((3, False), (1, True)):
        c = CPU(bytearray(APP7))
        setup_wrap(c, raw=raw_bands, mode=mode)
        pwv4_tag(c, raw_bands, n)
        c, fl = exec_wrap(c)
        check(pixels_ok(c, model_overview(tab_n, 504, blue=blue)) == 0 and c.peek32(OVC + 12) == 1,
              f"MK2 PWV4 [{'BLUE' if blue else 'RGB'}] {n} entries: the MK2 converter's table for {n} entries, rasterized")
for what, kw in (("entry bytes 4", dict(n=1200, eb=4)),
                 ("count 0", dict(n=0, tlen=0x18 + 7200)),
                 ("tag length = header length", dict(n=1200, tlen=0x18)),
                 ("tag length one byte short of the entries", dict(n=1200, tlen=0x18 + 7199)),
                 ("tag length 16 MB", dict(n=1200, tlen=0x01000000)),
                 ("header 0x13", dict(n=1200, hdr=0x13)),
                 ("bytes present one short of the entries", dict(n=1200, size=0x18 + 7199))):
    for mode in (3, 1, 4):
        c = CPU(bytearray(APP7))
        setup_wrap(c, raw=raw_bands, mode=mode)
        # (the list: [PWV5 at this request's count -- the stock list's identity proof --, PWV4])
        kw2 = dict(kw); n = kw2.pop('n'); size = kw2.pop('size', None)
        b = bytearray(b'PWV4' + kw2.get('hdr', 0x18).to_bytes(4, 'big') + kw2.get('tlen', 0x18 + 6 * n).to_bytes(4, 'big')
                      + kw2.get('eb', 6).to_bytes(4, 'big') + n.to_bytes(4, 'big'))
        b += bytes(max(0, kw2.get('hdr', 0x18) - len(b))) + raw_bands[:6 * min(n, 1200)]
        for i, bb in enumerate(b):
            c.wb(PW4 + i, bb)
        c.poke32(CTX + 0x13b8 + 4 + 16 + 8, len(b) if size is None else size)
        for f in range(2):
            c, fl = exec_wrap(c)
            check(untouched(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 2,
                  f"MK2 PWV4 [mode {mode}] {what}: the stock (mono) blue, settled (frame {f})")
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands)
pwv4_tag(c, raw_bands, 1200, hdr=0x14)                   # header 0x14: the entries from +0x14 (the MK2 reads them there)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0, "MK2 PWV4: header 0x14 -> the entries from +0x14, RGB")
print("  MK2 PWV4 checks: other counts through the MK2 converter, every refused PWV4 = the mono overview (settled)")

# (k) MYLIST names its track (owner = the rekordbox id build_link.py fetched for; findtag reads it only for the
#     request with that id).  A LINK load whose fetch never ran (the 0x2b04 wrapper skipped: slot 5, no record, a source that
#     answered 0x2b04 as unsupported) keeps the previous load's MYLIST, which must not be taken: it would be black for good (its PWV5 count failing
#     every frame) or the previous track's overview (count equal); the result is the stock blue, settled, retaken at the next publish.
for mode, what, own_exp in ((3, 'RGB', exp), (1, 'BLUE', exp_blue)):
    for delta, how in ((0, 'same count'), (11, 'another count')):
        c = CPU(bytearray(APP7))
        setup_wrap(c, raw=raw_other, mode=mode, c5_delta=delta, ctx=0)
        keys(c, LINK, 9)
        publish(c, 4, pwv5_cols=51646, pwv4_raw=raw_other, owner=6)   # the previous LINK track's (id 6)
        for f in range(3):
            c, fl = exec_wrap(c)
            check(untouched(c) and c.peek32(OVC + 12) == 2,
                  f"owner [{what}, {how}]: MYLIST of the previous track (id 6): the stock blue, settled -- never its overview, never black (frame {f})")
        publish(c, 5, pwv5_cols=51646, pwv4_raw=raw_bands, owner=9)  # this track's publish
        c, fl = exec_wrap(c)
        check(pixels_ok(c, own_exp) == 0 and c.peek32(OVC + 12) == 1, f"owner [{what}, {how}]: this track's publish: its own overview")
# owner 0 (boot RAM, or a bail on id 0) and a count over 32: MYLIST names nothing -> the stock blue
for own_, cnt in ((0, 4), (9, 40)):
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_bands, ctx=0)
    keys(c, LINK, 9)
    publish(c, 2, pwv5_cols=51646, pwv4_raw=raw_bands, owner=own_)
    c.poke32(MYLIST, cnt)
    c, fl = exec_wrap(c)
    check(untouched(c) and c.peek32(OVC + 12) == 2, f"owner {own_}, count {cnt}: MYLIST not read: the stock blue, settled")
# pending: this track's fetch running (owner = this id, count 0) -> black every frame (the MK2's blank), then the publish
for pub, what, want in (('pwv4', 'PWV4 only (PWV5 failed)', 'rgb'), ('none', 'nothing came back', 'blue'), ('both', 'PWV4 + PWV5', 'rgb')):
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, ctx=0)
    keys(c, LINK, 9)
    mylist_clear(c, 3)
    for f in range(3):
        c, fl = exec_wrap(c)
        check(black_cleared(c) and c.peek32(OVC + 12) == 0, f"pending [{what}]: this track's fetch running: black (frame {f})")
    publish(c, 4, pwv5_cols=51646 if pub == 'both' else None, pwv4_raw=raw_bands if pub != 'none' else None)
    c, fl = exec_wrap(c)
    ok = (pixels_ok(c, exp) == 0 and c.peek32(OVC + 12) == 1) if want == 'rgb' else (untouched(c) and c.peek32(OVC + 12) == 2)
    check(ok, f"pending [{what}]: published -> {'RGB' if want == 'rgb' else 'the stock blue'}")
# a foreign publish (another id; MYGEN moves) after this track settled blue: retaken, still the stock blue; a colour
# overview built for the request stays (built = final for the request)
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands, ctx=0); keys(c, LINK, 9)
publish(c, 2, owner=9)
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC + 12) == 2 and c.peek32(OVC + 20) == 2, "foreign: this track settled blue (nothing came back)")
publish(c, 3, pwv5_cols=51646, pwv4_raw=raw_other, owner=4)
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC + 12) == 2 and c.peek32(OVC + 20) == 3, "foreign: another id's publish: retaken, still the stock blue (not its overview)")
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands, ctx=0); keys(c, LINK, 9)
publish(c, 2, pwv5_cols=51646, pwv4_raw=raw_bands, owner=9)
c, fl = exec_wrap(c)
publish(c, 3, pwv5_cols=51646, pwv4_raw=raw_other, owner=4)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0 and c.peek32(OVC + 12) == 1, "foreign: a built overview stays its own after another id's publish")

# (l) no endless black: every MYLIST state x every mode, five frames each -- black only while this track's fetch is running
#     (owner = this id, count 0) or the deck holds another track (reqstale); in every other state the overview settles
blk_states = []
for owner in (0, 4, 9):
    for count in (0, 4):
        for mode in (1, 3, 4):
            for src in (LINK, OWN):
                c = CPU(bytearray(APP7))
                setup_wrap(c, raw=raw_bands, mode=mode, with4=(src == OWN), with5=(src == OWN))
                keys(c, src, 9)
                publish(c, 2, pwv5_cols=51646, pwv4_raw=raw_bands, owner=owner)
                c.poke32(MYLIST, count)
                black = 0
                for f in range(5):
                    c, fl = exec_wrap(c)
                    black += black_cleared(c)
                if black:
                    blk_states.append((owner, count, mode, 'LINK' if src == LINK else 'own'))
check(sorted(set((o, n, s_) for o, n, m, s_ in blk_states)) == [(9, 0, 'LINK')] and len(blk_states) == 3,
      f"no endless black: black only for a LINK track whose own fetch is running ({blk_states})")
print("  owner / pending / foreign publishes / no endless black")

# (m) findtag alone says whose tags they are (no PWV5 / PWV7 count fingerprint):
#     A. MYLIST by its whole track key (the rekordbox id + key word 0 {source player, slot, type}): ids are per-database
#        numbers -- own USB #7, then a LINK #7 whose 0x2b04 wrapper is skipped, must not show the USB track's overview;
#     B. the stock list (no owner: the last own-media .EXT parse) only with its PWV5 at the request's column count -- a
#        cached own-USB reload A -> B -> A must not build (and keep: built = final) B's overview for A's request.
#     Each scenario: the picture + OVC state per frame (the probes P1 / P1b / P2).
FIND = None
for a_ in range(0x080f8000, 0x0a000000, 0x1000):
    if a_ - B + 0x1f10 <= len(APP7) and struct.unpack_from('<H', APP7, a_ + 0x1f00 - B)[0] == 0xe2ff:
        FIND = a_ + 0x1f00
        break
check(FIND is not None, "findtag located")


def pic(c):
    """what the overview shows: 'A' = raw_bands' RGB, 'B' = raw_other's RGB, 'bA' / 'bB' = their MK2 blue, 'black',
    'stock' (untouched), else 'other'"""
    for nm, m in (('A', exp), ('B', exp_other), ('bA', exp_blue), ('bB', exp_other_blue)):
        if pixels_ok(c, m) == 0:
            return nm
    return 'black' if black_cleared(c) else 'stock' if untouched(c) else 'other'


def frames(c, steps):
    out = []
    for st_ in steps:
        if st_ is not None:
            st_(c)
        c, fl = exec_wrap(c)
        out.append((pic(c), c.peek32(OVC + 12)))
    return out


COLS_A, COLS_B = 51646, 40000
for mode, rgb, blu in ((3, 'A', 'B'), (1, 'bA', 'bB')):
    mn = 'RGB' if mode == 3 else 'BLUE'
    wa = rgb
    # P1: own USB, A's request (id 7) over B's stock parse (B's PWV4 + B's PWV5, another count); MYLIST(A) pending, then
    #     A's publish: black (pending) -> A.  (Never B's overview built and kept for A's request.)
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode, cols=COLS_B)          # the stock list: B's
    c.poke32(REQOBJ, COLS_A)                                     # A's request (its PWV3 object: A's column count)
    keys(c, OWN, 7)
    mylist_clear(c, 5)
    got = frames(c, [None, None, lambda c: publish(c, 6, pwv5_cols=COLS_A, pwv4_raw=raw_bands), None])
    check(got == [('black', 0), ('black', 0), (wa, 1), (wa, 1)], f"(m) P1 [{mn}] own reload of A over B's stock parse: black, then A ({got})")
    # P1b: as P1, MYLIST still B's (id 9) when A's request appears: the stock blue (settled), the fetch for A starts
    #      (MYGEN moves at the clear) -> black -> A's publish -> A
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode, cols=COLS_B)
    c.poke32(REQOBJ, COLS_A)
    keys(c, OWN, 7)
    publish(c, 5, pwv5_cols=COLS_B, pwv4_raw=raw_other, owner=9)
    got = frames(c, [None, None, lambda c: mylist_clear(c, 6), None, lambda c: publish(c, 8, pwv5_cols=COLS_A, pwv4_raw=raw_bands)])
    got = [(p_, 'x' if p_ == 'black' else st_) for p_, st_ in got]           # (black: pending, retried every frame)
    check(got == [('stock', 2), ('stock', 2), ('black', 'x'), ('black', 'x'), (wa, 1)],
          f"(m) P1b [{mn}] MYLIST B's (id 9), stock B's: the stock blue, black from A's fetch start, then A ({got})")
    # P2: a LINK #7 whose 0x2b04 wrapper was skipped; MYLIST = own USB #7's (B's tags, key word 0 own media): never B
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode, ctx=0)
    keys(c, LINK, 7)
    publish(c, 5, pwv5_cols=COLS_B, pwv4_raw=raw_other, owner=7, src=OWN)
    got = frames(c, [None, None])
    check(got == [('stock', 2), ('stock', 2)], f"(m) P2 [{mn}] LINK #7, MYLIST own USB #7 (B): the stock blue, never B ({got})")
    #     ... and the same with B's PWV5 at A's very count (a PWV5 count fingerprint would pass it)
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode, ctx=0)
    keys(c, LINK, 7)
    publish(c, 5, pwv5_cols=COLS_A, pwv4_raw=raw_other, owner=7, src=0x00010302)
    got = frames(c, [None])
    check(got == [('stock', 2)], f"(m) P2' [{mn}] LINK #7 of player 1, MYLIST player 2's #7 (same count): the stock blue ({got})")
    # S1: a cached LINK reload C -> P -> C: C's request on screen while MYLIST is still P's: the stock blue;
    #     C's fetch starts (clear + MYGEN): black; C's publish: C.  (The MYGEN bump at the clear makes it black; without it the stock
    #     blue would stay through C's fetch.)
    c = CPU(bytearray(APP7))
    setup_wrap(c, raw=raw_other, mode=mode, ctx=0)
    keys(c, LINK, 7)
    publish(c, 5, pwv5_cols=COLS_B, pwv4_raw=raw_other, owner=8)          # P's
    got = frames(c, [None, lambda c: mylist_clear(c, 6), None, lambda c: publish(c, 7, pwv5_cols=51646, pwv4_raw=raw_bands)])
    got = [(p_, 'x' if p_ == 'black' else st_) for p_, st_ in got]
    check(got == [('stock', 2), ('black', 'x'), ('black', 'x'), (wa, 1)], f"(m) S1 [{mn}] C -> P -> C: stock blue, black from C's fetch start, C ({got})")
    # the MK2's PWV4-alone through MYLIST (own USB and LINK): no PWV5 -> its overview; MYLIST's key is its identity, so a
    # PWV5 at another column count changes nothing here (no count check on MYLIST: rekordbox writes PWV5 / PWV7 one entry
    # longer than PWV3 for ~1 % of real tracks, PWV7 75 longer for one of 3027 analysis sets)
    for src in (OWN, LINK):
        for p5, how, want in ((None, 'no PWV5', (wa, 1)), (COLS_A, 'PWV5 of this count', (wa, 1)),
                              (COLS_A + 1, 'PWV5 one entry longer (rekordbox)', (wa, 1)),
                              (COLS_A + 75, 'PWV5 75 entries longer', (wa, 1))):
            c = CPU(bytearray(APP7))
            setup_wrap(c, raw=raw_other, mode=mode, ctx=0)
            c.poke32(REQOBJ, COLS_A)
            keys(c, src, 7)
            publish(c, 5, pwv5_cols=p5, pwv4_raw=raw_bands)
            got = frames(c, [None])
            check(got == [want], f"(m) MK2 PWV4 alone [{mn}, {'own' if src == OWN else 'LINK'}] MYLIST with {how}: {want} ({got})")

# the MYGEN snapshot: a publish of this track's tags between the lookup and the settle must retake the
# decision.  The lookup is stubbed: it sees nothing (absent) while this track's publish lands (MYLIST filled, MYGEN moved).
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands, ctx=0)
keys(c, LINK, 7)
publish(c, 5, owner=8)


def racy_find(cpu):
    publish(cpu, 6, pwv5_cols=51646, pwv4_raw=raw_bands, owner=7)
    cpu.r[0] = 0


c.stubs[FIND & 0x1fffffff] = racy_find
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC + 12) == 2 and c.peek32(OVC + 20) == 5,
      f"(m) gen race: settled on the gen read BEFORE the lookup (5, got {c.peek32(OVC + 20)})")
del c.stubs[FIND & 0x1fffffff]
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0 and c.peek32(OVC + 12) == 1, "(m) gen race: the next frame retakes it: this track's overview")
print("  review fixes: whole track key (P2), the stock list's proof (P1 / P1b), C -> P -> C, PWV4 alone via MYLIST, gen race")

# (n) PWV4 with more than 1200 entries: resampled to 1200 as the MK2's FUN_092cbf56 does (0x092cc22e..0x092cc298:
#     q = 10 i count / 1200 by its unsigned divide 0x095a4cb8, idx = (q + 5) / 10 by 0xcccccccd >> 35), then the MK2
#     converter.  The index rule is checked against the MK2's own divide routine, run from the MK2 image.
def mk2_idx(i, cnt):
    q = ((10 * i * cnt) & 0xffffffff) // 1200
    return (((q + 5) * 0xcccccccd) & 0xffffffffffffffff) >> 35


ckd = CPU(APPK)
for cnt in (1201, 1500, 2399, 2400, 4000, 174762):
    for i in (0, 1, 2, 599, 600, 1198, 1199):
        ckd.r[1] = (10 * i * cnt) & 0xffffffff; ckd.r[0] = 1200; ckd.r[15] = 0x0d900000
        ckd.pr = RET_SENTINEL; ckd.pc = 0x095a4cb8
        while ckd.pc != RET_SENTINEL:
            ckd.step()
        q = ckd.r[0]
        check(q == (10 * i * cnt) // 1200, f"MK2 divide: 10 x {i} x {cnt} / 1200 = {q}")
        check(mk2_idx(i, cnt) == (i * cnt + 600) // 1200, f"resample index rule ({i}, {cnt})")
for cnt in (1201, 1500, 2400, 4000):
    rr = random.Random(cnt)
    rawn = bytes(rr.randrange(256) for _ in range(6 * cnt))
    res = b''.join(rawn[6 * mk2_idx(i, cnt):6 * mk2_idx(i, cnt) + 6] for i in range(1200))
    ckn = CPU(APPK); ckn.stubs[0x093829f4 & 0x1fffffff] = malloc_stub([HEAP]); ckn.stubs[0x09382a9a & 0x1fffffff] = lambda c: None
    _, okn = run_conv_n(ckn, MK_CONV, res, 1200)
    tab_n = bytes(ckn.rb(okn + i) for i in range(3600))
    for mode, blue in ((3, False), (1, True)):
        c = CPU(bytearray(APP7))
        setup_wrap(c, raw=raw_bands, mode=mode)
        for k in range(0, 64, 4):
            c.poke32(0x09410000 + 7200 + k, 0x5a5a5a5a)                    # what follows the staging
        pwv4_tag(c, rawn, cnt)
        c, fl = exec_wrap(c)
        check(pixels_ok(c, model_overview(tab_n, 504, blue=blue)) == 0 and c.peek32(OVC + 12) == 1,
              f"MK2 PWV4 [{'BLUE' if blue else 'RGB'}] {cnt} entries: resampled to 1200 as the MK2, its converter's table")
        check(all(c.peek32(0x09410000 + 7200 + k) == 0x5a5a5a5a for k in range(0, 64, 4)),
              f"MK2 PWV4 {cnt} entries: nothing staged past 1200 entries")
# an odd header length (0x19: the entries at an odd address) is staged into an aligned copy for the converter
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands)
pwv4_tag(c, raw_bands, 1200, hdr=0x19)
c, fl = exec_wrap(c)
check(pixels_ok(c, exp) == 0, "MK2 PWV4: header 0x19 (entries at an odd address): staged, RGB")
# 1201 entries with one byte missing from the bytes present: not all entries present -> the mono overview
c = CPU(bytearray(APP7))
setup_wrap(c, raw=raw_bands)
rawn = bytes(random.Random(5).randrange(256) for _ in range(6 * 1201))
pwv4_tag(c, rawn, 1201, size=0x18 + 6 * 1201 - 1)
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC + 12) == 2, "MK2 PWV4: 1201 entries, one byte short: the mono overview, settled")
print("  PWV4 over 1200 entries: the MK2's nearest-index resample (its divide routine checked), staging bounds")

print(f"{total - fails}/{total} checks passed")
sys.exit(1 if fails else 0)
