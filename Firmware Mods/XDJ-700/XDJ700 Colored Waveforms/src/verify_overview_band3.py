"""Unit-test the 3Band overview path (o3) on the SH-4 interpreter.

Device byte == 4 makes ov_wrap (after the shared geometry checks) take the o3 path: read the track's PWV6 tag
(3 B/col, 1200 cols, header len 0x14, data at +0x14), decimate 1200 -> 600 (max per band), scale each band to the
34-row overview height via SCALE34, cache that in BTAB6 per request, and rasterize 500 columns bottom-up with the
same 8-entry band-mask palette as the detail/perform band3 cave.  The patched app's own ov_wrap is executed; the
500 x 34 pixels are compared against a Python twin.  A missing/bad PWV6 (or BLUE/RGB mode) leaves the stock blue
overview untouched and still reaches the real flush with the handle.

usage: verify_overview_band3.py <patched 700 app>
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
B = 0x08000000
FLUSH = 0x08c2c984
WRAP = struct.unpack_from('<I', APP7, 0x08dbc5c8 - B)[0]
assert 0x080fd000 <= WRAP < 0x080ff000, hex(WRAP)

COLOUR8 = [0x0000, 0xffff, 0xfd20, 0xff9a, 0x02bc, 0xd6ff, 0xb341, 0xf75a]
_SCALE46 = open(os.path.join(HERE, '..', 'data', 'band_scale_256.bin'), 'rb').read()
SCALE34 = [min(34, round(v * 34 / 46)) for v in _SCALE46]

CTX, PW6, REQOBJ, BASE, FRAME, HEAP = 0x0d200000, 0x0d300000, 0x0d3c0000, 0x0d600000, 0x0d900000, 0x0d800000
OVC6, BTAB6 = 0x080fff20, 0x09521000
MYOWNER = 0x094ff048  # +0 the rekordbox id MYLIST was fetched for, +4 its key word 0 (findtag reads
                      # MYLIST only for the request with that whole key; here the request's key word 0 is 0 unless a case
                      # sets it, and so is MYOWNER+4)
REQ_ID = 9            # the request's / deck's rekordbox id in these cases (WF_REQ+4, DECK_KEY+4)
MYLIST = 0x094ff000   # the LINK stage's tag list (build_link.py): o3's findtag(PWV6) looks here first, then in ctx+0x13b8
WIDTH = 504

fails = total = 0


def check(c, m):
    global fails, total
    total += 1
    if not c:
        fails += 1
        print("  FAIL", m)


def make_pwv6(kind, rnd):
    out = bytearray()
    for i in range(1200):
        if kind == 'bands':
            out += bytes((rnd.randrange(200, 256), rnd.randrange(0, 90), rnd.randrange(0, 60)))
        elif kind == 'silent':
            out += bytes(3)
        elif kind == 'sat':
            out += bytes((255, 255, 255))
        elif kind == 'mixed':
            out += bytes([rnd.randrange(256) for _ in range(3)] if rnd.random() < 0.6 else [0, 0, 0])
        else:
            out += bytes(rnd.randrange(256) for _ in range(3))
    return bytes(out)


BLUE, AMBER, WHITE = 0x02bc, 0xfd20, 0xffff


def btab_entry(pwv6, i):
    """one 600-table entry: decimate cols 2i/2i+1 (max per band), scale, stack -> cumulative (a, b, c)."""
    a, b = pwv6[6 * i:6 * i + 3], pwv6[6 * i + 3:6 * i + 6]
    sl, sm, sh = SCALE34[max(a[0], b[0])], SCALE34[max(a[1], b[1])], SCALE34[max(a[2], b[2])]
    return (sl, min(34, sl + sm), min(34, sl + sm + sh))


def model(pwv6):
    """Ruby-style STACKED overview: per column, bottom-up [0,a)=blue, [a,b)=amber, [b,c)=white, >=c black."""
    btab = [btab_entry(pwv6, i) for i in range(600)]
    bm = {}
    for c in range(500):
        A, Bb, C = btab[c + c // 5]
        for r in range(34):
            col = 0 if r >= C else BLUE if r < A else AMBER if r < Bb else WHITE
            bm[(33 - r, c)] = col
    return bm


def setup(c, mode=4, ctx=CTX, with6=True, hdr6=0x14, ncols=1200, tag6=b'PWV6', req_obj=REQOBJ,
          req_key=0x0ba281f0, trackcols=51646, raw=None, with7=True, cols7=None, owner=REQ_ID):
    c.wb(MODE, mode)
    c.poke32(0x09826be4, ctx)
    c.poke32(0x0c0ce408 + 4, REQ_ID); c.poke32(0x0a8be60c + 4, REQ_ID)     # the request = the deck's track (id 9)
    c.poke32(MYOWNER, owner)
    size6 = 0x14 + 3600
    # o3 finds PWV6 (findtag) in MYLIST (fixed, ctx-independent).  The RGB-overview fallback also reads
    # the stock ctx+0x13b8 list for PWV4; we never put a PWV4 there, so a failed o3 degrades to the blue overview.
    # PWV6 (always 1200 entries) is only used when the PWV7 in the same list has the track's entry count.
    put_list(c, with6, tag6, size6, with7, trackcols if cols7 is None else cols7)
    data = raw if raw is not None else make_pwv6('bands', random.Random(3))
    blk = bytearray(tag6 + hdr6.to_bytes(4, 'big') + size6.to_bytes(4, 'big') + (3).to_bytes(4, 'big') + ncols.to_bytes(4, 'big')) + bytearray(data)
    for i, bb in enumerate(blk):
        c.wb(PW6 + i, bb)
    c.poke32(0x0c0ce408 + 8, req_key)
    c.poke32(0x0c0ce408 + 0xc, req_obj)
    if req_obj:
        c.poke32(req_obj, trackcols)
    c.bm_handle = 0x12345678; c.bm_base = BASE; c.bm_width = WIDTH


PW7 = 0x0d340000


def put_list(c, with6=True, tag6=b'PWV6', size6=0x14 + 3600, with7=True, cols7=51646):
    """MYLIST = {2, PWV6 entry, PWV7 entry}; a missing tag is a zero entry (as build_link publishes it)."""
    c.poke32(MYLIST, 2)
    c.poke32(MYLIST + 4, 0); c.poke32(MYLIST + 8, int.from_bytes(tag6, 'little') if with6 else 0)
    c.poke32(MYLIST + 12, size6 if with6 else 0); c.poke32(MYLIST + 16, PW6 if with6 else 0)
    c.poke32(MYLIST + 20, 0); c.poke32(MYLIST + 24, int.from_bytes(b'PWV7', 'little') if with7 else 0)
    c.poke32(MYLIST + 28, 0x18 + 3 * cols7 if with7 else 0); c.poke32(MYLIST + 32, PW7 if with7 else 0)
    hdr7 = b'PWV7' + (0x18).to_bytes(4, 'big') + (0x18 + 3 * cols7).to_bytes(4, 'big') + (3).to_bytes(4, 'big') \
        + cols7.to_bytes(4, 'big') + (0x00960000).to_bytes(4, 'big')
    for i, bb in enumerate(hdr7):
        c.wb(PW7 + i, bb)


def exec_wrap(c):
    sp = FRAME
    c.poke32(sp, c.bm_width); c.poke32(sp + 4, c.bm_base)
    c.r[15] = sp
    c.r[4] = c.bm_handle
    for k in range(0, 34 * 1100 * 2, 4):
        c.poke32(BASE + k, 0xf81ff81f)
    flushed = []
    c.stubs[FLUSH & 0x1fffffff] = lambda cpu: flushed.append(cpu.r[4])
    c.pr = RET_SENTINEL
    c.pc = WRAP
    n = 0
    while c.pc != RET_SENTINEL:
        c.step(); n += 1
        assert n < 6_000_000, "runaway"
    return c, flushed


def run(**kw):
    c = CPU(bytearray(APP7))
    setup(c, **kw)
    return exec_wrap(c)


def pixels_bad(c, expected):
    return sum(1 for (y, x), v in expected.items() if c.read(BASE + (y * WIDTH + x) * 2, 2) != v)


def untouched(c):
    return all(c.read(BASE + (y * WIDTH + x) * 2, 2) == 0xf81f for y in range(34) for x in range(0, 500, 7))


# ---------------------------------------------------------------- render: a spread of tracks
for kind in ('bands', 'mixed', 'sat', 'rand'):
    raw = make_pwv6(kind, random.Random(hash(kind) & 0xffff))
    c, fl = run(raw=raw)
    exp = model(raw)
    bad = pixels_bad(c, exp)
    check(bad == 0, f"3Band overview [{kind}]: {bad} of {34 * 500} pixels differ from the model")
    check(fl == [0x12345678], f"3Band overview [{kind}]: flush once with handle ({[hex(x) for x in fl]})")
    print(f"  render [{kind:6s}]: {34 * 500 - bad}/{34 * 500} pixels match, flush reached")

# all entries zero = empty, as the CDJ-3000's PWV6 parser (it stays "empty" until the first non-zero
# entry; the overview then falls back): the RGB path (no PWV4 here: the stock blue), not an all-black 3-band overview.  One
# non-zero byte anywhere (the first entry's low band, the last entry's high band) is enough to draw the 3-band overview.
c, fl = run(raw=make_pwv6('silent', random.Random(1)))
check(untouched(c) and fl == [0x12345678] and c.peek32(OVC6 + 12) == 0, "3Band overview [silent]: all zero = empty -> the RGB path (stock blue)")
for pos in (0, 3599):
    raw1 = bytearray(3600); raw1[pos] = 0x80
    c, fl = run(raw=bytes(raw1))
    bad = pixels_bad(c, model(bytes(raw1)))
    check(bad == 0 and c.peek32(OVC6 + 12) == 1, f"3Band overview: one non-zero byte at {pos}: 3-band ({bad} px differ)")
# a short all-zero PWV6 (600 entries) is empty too (the zero padding does not count)
c = CPU(bytearray(APP7)); setup(c)
blk = bytearray(b'PWV6' + (0x14).to_bytes(4, 'big') + (0x14 + 1800).to_bytes(4, 'big') + (3).to_bytes(4, 'big') + (600).to_bytes(4, 'big')) + bytes(1800)
for i, bb in enumerate(blk):
    c.wb(PW6 + i, bb)
c.poke32(MYLIST + 12, len(blk))
c, fl = exec_wrap(c)
check(untouched(c) and c.peek32(OVC6 + 12) == 0, "3Band overview: 600 zero entries = empty -> the RGB path")
print("  all-zero PWV6 = empty (CDJ-3000): falls back; one non-zero byte draws")

# cache state recorded
c, fl = run(raw=make_pwv6('bands', random.Random(3)))
check(c.peek32(OVC6) == 0x0ba281f0 and c.peek32(OVC6 + 8) == 51646 and c.peek32(OVC6 + 12) == 1, "cache: OVC6 key + built state stored")
btab = bytes(c.rb(BTAB6 + i) for i in range(1800))
mraw = make_pwv6('bands', random.Random(3))
mbtab = b''.join(bytes(btab_entry(mraw, i)) for i in range(600))
check(btab == mbtab, "cache: BTAB6 holds the decimated+scaled cumulative (a,b,c) band table")


# ---------------------------------------------------------------- fallbacks
# With no PWV6 (or BLUE/RGB mode) the 3Band overview path falls back to the RGB overview, which (this harness has no
# PWV4 either) in turn degrades to the stock blue overview (untouched) or, for a bad ctx/request, its black clear --
# exactly as verify_overview.py checks the RGB overview's own fallbacks.  So: flush reached, bitmap = blue OR black.
def black_cleared(c):
    return all(c.read(BASE + (y * WIDTH + x) * 2, 2) == 0 for y in range(34) for x in range(0, 500, 7))


def fallback(name, expect='blue', **kw):
    c, fl = run(**kw)
    check(fl == [0x12345678], f"{name}: flush must still be called with the handle ({fl})")
    ok = untouched(c) if expect == 'blue' else black_cleared(c)
    check(ok, f"{name}: fell back to the RGB overview -> {expect}")
    print(f"  fallback ok: {name} [{expect}]")


fallback("mode BLUE (byte 1)", mode=1)
fallback("mode RGB (byte 3) uses the PWV4 path, not o3", mode=3, with6=False)
fallback("PWV6 missing -> RGB -> no PWV4 -> blue", with6=False)
fallback("PWV6 tag renamed", tag6=b'PWV9')
fallback("PWV6 bad header length", hdr6=0x18)
# (a PWV6 of 1199 entries is drawn, zero-padded, as on the CDJ-3000 -- see the count cases below)
fallback("no waveform request object", 'black', req_obj=0)
fallback("request object outside RAM", 'black', req_obj=0x20000000)
# Colour fallback: MYLIST names its track (build_link.py's owner word; findtag reads MYLIST only for the
# request with that rekordbox id), so PWV6 decides alone, as on the CDJ-3000 (each view on its own data): there is no "PWV7 of
# this request's count" fingerprint -- a source with PWV6 but no PWV7 (or another PWV7 count) gets its 3-band.
fallback("MYLIST of another track (owner id 4): not read", owner=4)
fallback("MYLIST names no track (owner 0): not read", owner=0)
c, fl = run(with7=False)
check(pixels_bad(c, model(make_pwv6('bands', random.Random(3)))) == 0, "PWV6 alone decides: no PWV7 in the list: 3-band")
# MYLIST's key is its identity: a PWV7 at another count than the request's changes nothing for the
# overview (PWV6 decides alone; rekordbox writes PWV7 = PWV3 + 1 for ~1 % of real tracks and + 75 for one of 3027 analysis
# sets -- a count check here took their 3-band overview away)
for c7, how in ((51647, 'one entry longer'), (51646 + 75, '75 entries longer'), (40000, 'another count')):
    c, fl = run(cols7=c7)
    bad = pixels_bad(c, model(make_pwv6('bands', random.Random(3))))
    check(bad == 0 and c.peek32(OVC6 + 12) == 1, f"MYLIST of this key with a PWV7 {how}: its 3-band overview ({bad} px differ)")
# same request, the track's own tags then arrive (the LINK stage publishes for this id): o3 tried again on the next frame
c = CPU(bytearray(APP7)); setup(c, owner=4); exec_wrap(c)
check(c.peek32(OVC6 + 12) == 0, "another track's list: o3 not built (state 0, tried again next frame)")
c.poke32(MYOWNER, REQ_ID)
c, fl = exec_wrap(c)
bad = pixels_bad(c, model(make_pwv6('bands', random.Random(3))))
check(bad == 0 and c.peek32(OVC6 + 12) == 1, f"this track's tags arrive: built on the next frame ({bad} px differ)")
print("  another track's list -> fallback; the track's own tags -> built next frame")
# the same rekordbox id from another source (MYLIST key word 0 != the request's) is another
# track: never its PWV6 (an id collision must not draw the other track's 3-band overview)
for osrc in (0x00010301, 0xffffffff):
    c = CPU(bytearray(APP7)); setup(c)
    c.poke32(MYOWNER + 4, osrc)
    c, fl = exec_wrap(c)
    check(untouched(c) and c.peek32(OVC6 + 12) == 0, f"key: MYLIST id 9 but key word 0 {osrc:#x}: not read, never its 3-band")

# ---------------------------------------------------------------- request cache: new key re-decimates the new track
raw_a = make_pwv6('bands', random.Random(3))
raw_b = make_pwv6('rand', random.Random(99))
c = CPU(bytearray(APP7)); setup(c, raw=raw_a); c, fl = exec_wrap(c)
check(pixels_bad(c, model(raw_a)) == 0, "cache: warm-up renders track A")
setup(c, raw=raw_b, req_key=0x0ba27b30); c.pr = RET_SENTINEL; c, fl = exec_wrap(c)
check(pixels_bad(c, model(raw_b)) == 0 and fl == [0x12345678], "cache: new key re-decimates and renders track B")
# same key keeps the cached table even if the tag list is cleared
setup(c, raw=raw_b, req_key=0x0ba27b30, with6=False); c.pr = RET_SENTINEL; c, fl = exec_wrap(c)
check(pixels_bad(c, model(raw_b)) == 0, "cache: same key rasterizes from BTAB6 with the tag list gone")

# ---------------------------------------------------------------- the deck has moved on to another track (its key
# 0x0a8be60c changes the moment a track is loaded) but its waveform request is not built yet (WF_REQ+0/+4 still the
# previous key): the built overview is the previous track's -> black, as on the MK2 (reqstale, build_rgb.py)
DECK, REQ = 0x0a8be60c, 0x0c0ce408
raw = make_pwv6('bands', random.Random(3)); want = model(raw)
c = CPU(bytearray(APP7)); setup(c, raw=raw, owner=3)
c.poke32(REQ, 0x00010301); c.poke32(MYOWNER + 4, 0x00010301); c.poke32(REQ + 4, 3); c.poke32(DECK, 0x00010301); c.poke32(DECK + 4, 3)
c, fl = exec_wrap(c)
check(pixels_bad(c, want) == 0, "reqstale: request = the deck's track -> painted")
c.poke32(DECK + 4, 6)                                                           # track 6 loaded, request not built yet
c, fl = exec_wrap(c)
check(black_cleared(c) and fl == [0x12345678], "reqstale: the deck holds another track -> black (and flushed)")
check(c.peek32(OVC6 + 12) == 1, "reqstale: the built overview is kept for its request")
c.poke32(DECK, 0x00010300); c.poke32(DECK + 4, 3)                               # same id, another source
c, fl = exec_wrap(c)
check(black_cleared(c), "reqstale: same rekordbox id from another source -> black")
c.poke32(DECK, 0x00010301); c.poke32(DECK + 4, 3)                               # back to (or a reload of) the request's track
c, fl = exec_wrap(c)
check(pixels_bad(c, want) == 0, "reqstale: the deck's track is the request's again -> painted")
print("  reqstale: black while the deck holds another track than the request, painted once they agree")

# TRACK SEARCH: the deck moves to the next track and its mono buffer switches before the stock builds
# that track's request; the list still holds the previous track's tags.  Black until the request is the deck's track,
# nothing built from the previous request in between, then the next track's 3-band overview
MONO = 0x0ba3bfec
raw_n = make_pwv6('rand', random.Random(99))
c = CPU(bytearray(APP7)); setup(c, raw=raw, owner=3)
c.poke32(REQ, 0x00010300); c.poke32(MYOWNER + 4, 0x00010300); c.poke32(REQ + 4, 3); c.poke32(DECK, 0x00010300); c.poke32(DECK + 4, 3); c.poke32(MONO, 0x03020202)
c, fl = exec_wrap(c)
check(pixels_bad(c, want) == 0, "track search: track 3 painted")
c.poke32(DECK + 4, 6); c.poke32(MONO, 0x02020202)
for f in range(3):
    c, fl = exec_wrap(c)
    check(black_cleared(c) and fl == [0x12345678], f"track search: request still the previous track -> black (frame {f})")
check(c.peek32(OVC6) == 0x0ba281f0 and c.peek32(OVC6 + 12) == 1, "track search: nothing rebuilt from the previous request")
setup(c, raw=raw_n, req_key=0x0ba27b30, trackcols=40000, owner=6); c.poke32(REQ + 4, 6); c.poke32(DECK + 4, 6)
c, fl = exec_wrap(c)
check(pixels_bad(c, model(raw_n)) == 0 and fl == [0x12345678], "track search: track 6's request -> track 6's 3-band overview")
print("  track search: black from the deck's move to the next track's request, then that track")

# 3Band, a LINK track from a source without colour after a USB track.  o3 finds no PWV6 and the
# RGB path takes over; neither may take the stock list (the own media's .EXT parse, still the USB track's PWV4 + a PWV5
# with this request's count): pending (black) until the LINK stage publishes, then the stock blue, settled.  Own media
# with the same lists: the RGB overview from the stock list.
OWN, LINK = 0x00010300, 0x00010301
SP5, SP4, OVC = 0x0d380000, 0x0d390000, 0x080fff40
MYGEN = MYLIST + 0x44


def stock_old(c, cols=51646):
    hdr5 = b'PWV5' + (0x18).to_bytes(4, 'big') + (0x18 + 2 * cols).to_bytes(4, 'big') + (2).to_bytes(4, 'big') + cols.to_bytes(4, 'big') + bytes(4)
    r4 = random.Random(5)
    blk4 = b'PWV4' + (0x18).to_bytes(4, 'big') + (7224).to_bytes(4, 'big') + (6).to_bytes(4, 'big') + (1200).to_bytes(4, 'big') \
        + bytes(4) + bytes(r4.randrange(256) for _ in range(7200))
    for i, bb in enumerate(hdr5): c.wb(SP5 + i, bb)
    for i, bb in enumerate(blk4): c.wb(SP4 + i, bb)
    lst = CTX + 0x13b8
    c.poke32(lst, 2)
    for k, (t, sz, p) in enumerate(((b'PWV5', 0x18 + 2 * cols, SP5), (b'PWV4', 0x1c38, SP4))):
        c.poke32(lst + 4 + 16 * k, 0); c.poke32(lst + 8 + 16 * k, int.from_bytes(t, 'little'))
        c.poke32(lst + 12 + 16 * k, sz); c.poke32(lst + 16 + 16 * k, p)


def mylist_set(c, count, gen, owner=9):
    for k in range(17):
        c.poke32(MYLIST + 4 * k, 0)
    c.poke32(MYLIST, count); c.poke32(MYGEN, gen); c.poke32(MYOWNER, owner)


c = CPU(bytearray(APP7)); setup(c, raw=raw); stock_old(c); mylist_set(c, 0, 5)
c.poke32(REQ, LINK); c.poke32(MYOWNER + 4, LINK); c.poke32(REQ + 4, 9); c.poke32(DECK, LINK); c.poke32(DECK + 4, 9)
c, fl = exec_wrap(c)
check(black_cleared(c) and fl == [0x12345678] and c.peek32(OVC6 + 12) == 0 and c.peek32(OVC + 12) == 0,
      "T3-8 3Band LINK, MYLIST not published: pending (black), nothing from the stock list")
mylist_set(c, 4, 6)                                      # published: the source served no colour
for f in range(2):
    c, fl = exec_wrap(c)
    check(untouched(c) and fl == [0x12345678] and c.peek32(OVC + 12) == 2,
          f"T3-8 3Band LINK, all-zero list published: the stock blue, settled, never the old PWV4 (frame {f})")
c = CPU(bytearray(APP7)); setup(c, raw=raw); stock_old(c); mylist_set(c, 4, 6)
c.poke32(REQ, OWN); c.poke32(MYOWNER + 4, OWN); c.poke32(REQ + 4, 9); c.poke32(DECK, OWN); c.poke32(DECK + 4, 9)
c, fl = exec_wrap(c)
check(c.peek32(OVC + 12) == 1 and not untouched(c) and not black_cleared(c) and fl == [0x12345678],
      "T3-8 3Band own USB, no PWV6: the RGB overview from the stock list (unchanged)")
print("  T3-8: 3Band LINK tracks never take the stock list; own USB unchanged")

# Colour fallback: PWV6 through the shared MK2 tag checks (tagok: fourcc, header length < tag length, count !=
# 0, count x 3 <= tag length - header length, entry bytes 3, header + entries inside the bytes present -- without a size
# check o3 would read 3600 B behind any PWV6 entry), any count 1..1200 (the CDJ-3000: a short PWV6 = a flat tail),
# entries past 1200 dropped (CDJ-3000), staged into a zeroed 1200-entry buffer.  An unusable PWV6 = no PWV6: the RGB path
# (3Band -> RGB -> blue).
def pwv6_at(c, data, n, hdr=0x14, tlen=None, eb=3, present=None):
    tlen = hdr + 3 * n if tlen is None else tlen
    b = bytearray(b'PWV6' + hdr.to_bytes(4, 'big') + tlen.to_bytes(4, 'big') + eb.to_bytes(4, 'big') + n.to_bytes(4, 'big'))
    b += bytes(max(0, hdr - len(b))) + data[:3 * n]
    for i, bb in enumerate(b):
        c.wb(PW6 + i, bb)
    c.poke32(MYLIST + 12, len(b) if present is None else present)


raw_c = make_pwv6('rand', random.Random(21)) + make_pwv6('rand', random.Random(22))[:900]      # 1500 entries
for n, what in ((1200, '1200'), (1199, '1199'), (600, '600'), (1, '1'), (1500, '1500 (past 1200 dropped)')):
    c = CPU(bytearray(APP7)); setup(c)
    for k in range(0, 3600, 4):
        c.poke32(0x09410000 + k, 0xa5a5a5a5)                                # a previous track's entries in the staging
    pwv6_at(c, raw_c, n)
    for k in range(0, 1024, 4):
        c.poke32(0x09410000 + 3600 + k, 0x5a5a5a5a)                         # what follows the staging
    c, fl = exec_wrap(c)
    padded = (raw_c[:3 * min(n, 1200)] + bytes(3600))[:3600]
    bad = pixels_bad(c, model(padded))
    check(bad == 0 and c.peek32(OVC6 + 12) == 1, f"PWV6 {what} entries: 3-band, a short one zero-padded ({bad} px differ)")
    check(all(c.peek32(0x09410000 + 3600 + k) == 0x5a5a5a5a for k in range(0, 1024, 4)),
          f"PWV6 {what} entries: nothing staged past 1200 entries")
c = CPU(bytearray(APP7)); setup(c)
pwv6_at(c, raw_c, 1200, hdr=0x18)
c, fl = exec_wrap(c)
check(pixels_bad(c, model(raw_c[:3600])) == 0, "PWV6 header 0x18: the entries from +0x18")
for what, kw in (("entry bytes 2", dict(eb=2)), ("count 0", dict(n=0, tlen=0x14 + 3600)),
                 ("tag length = header length", dict(tlen=0x14)), ("tag length one byte short", dict(tlen=0x14 + 3599)),
                 ("header 0x13", dict(hdr=0x13)), ("bytes present one short (truncated tag)", dict(present=0x14 + 3599)),
                 ("a 0x20-byte entry (o3 read 3600 B behind it before)", dict(present=0x20)),
                 ("tag length 16 MB", dict(tlen=0x01000000))):
    c = CPU(bytearray(APP7)); setup(c)
    kw2 = dict(kw); n = kw2.pop('n', 1200)
    pwv6_at(c, raw_c, n, **kw2)
    c, fl = exec_wrap(c)
    check(untouched(c) and c.peek32(OVC6 + 12) == 0 and fl == [0x12345678],
          f"PWV6 {what}: unusable -> the RGB path (no PWV4 here: the stock blue)")
# 3Band -> RGB -> blue in the overview: PWV6 unusable but this track's PWV4 in MYLIST -> the RGB overview; neither -> blue
SPW4 = 0x0d3a0000
r4 = random.Random(5)
raw4 = bytes(r4.randrange(256) for _ in range(7200))
for good4, want in ((True, 'rgb'), (False, 'blue')):
    c = CPU(bytearray(APP7)); setup(c)
    pwv6_at(c, raw_c, 1200, eb=2)                                            # unusable PWV6
    if good4:
        blk4 = b'PWV4' + (0x18).to_bytes(4, 'big') + (7224).to_bytes(4, 'big') + (6).to_bytes(4, 'big') + (1200).to_bytes(4, 'big') + bytes(4) + raw4
        for i, bb in enumerate(blk4):
            c.wb(SPW4 + i, bb)
        c.poke32(MYLIST + 36 + 4, int.from_bytes(b'PWV4', 'little')); c.poke32(MYLIST + 36 + 8, 0x1c38); c.poke32(MYLIST + 36 + 12, SPW4)
        c.poke32(MYLIST, 4)
    c, fl = exec_wrap(c)
    if want == 'rgb':
        check(c.peek32(OVC + 12) == 1 and not untouched(c) and not black_cleared(c), "3Band -> RGB: PWV6 unusable, PWV4 usable: the RGB overview")
    else:
        check(untouched(c) and c.peek32(OVC + 12) == 2, "3Band -> RGB -> blue: neither usable: the stock blue, settled")
# pending (this track's fetch running: owner = this id, count 0) -> black (both paths), then the publish -> 3-band
c = CPU(bytearray(APP7)); setup(c)
mylist_set(c, 0, 5)
for f in range(2):
    c, fl = exec_wrap(c)
    check(black_cleared(c) and c.peek32(OVC6 + 12) == 0, f"pending: this track's fetch running: black (frame {f})")
put_list(c); c.poke32(MYLIST, 4); c.poke32(MYGEN, 6)
c, fl = exec_wrap(c)
check(pixels_bad(c, model(make_pwv6('bands', random.Random(3)))) == 0, "pending: published -> its 3-band")
# the staging buffer: o3 copies the entries into the overview scratch (SCRATCH + 0x10000, 3600 B) and nothing past it
STAGE = 0x09410000
c = CPU(bytearray(APP7)); setup(c)
for k in range(0, 64, 4):
    c.poke32(STAGE + 3600 + k, 0xa5a5a5a5); c.poke32(STAGE - 64 + k, 0x5a5a5a5a)
pwv6_at(c, raw_c, 1200)
c, fl = exec_wrap(c)
check(bytes(c.rb(STAGE + i) for i in range(3600)) == raw_c[:3600], "staging: the 1200 entries at SCRATCH + 0x10000")
check(all(c.peek32(STAGE + 3600 + k) == 0xa5a5a5a5 and c.peek32(STAGE - 64 + k) == 0x5a5a5a5a for k in range(0, 64, 4)),
      "staging: nothing written outside its 3600 B")
print("  2026-11-13: PWV6 MK2 checks + counts (CDJ-3000), 3Band -> RGB -> blue, pending, staging")

# the constants above against the stage symbols, when Combined passes them (--syms)
import symcheck
symcheck.run(sys.argv, {'OVC6': OVC6, 'BTAB6': BTAB6, 'MYOWNER': MYOWNER, 'MYLIST': MYLIST, 'STAGE': STAGE, 'OVC': OVC},
             check)
print(f"{total - fails}/{total} checks passed")
sys.exit(1 if fails else 0)
