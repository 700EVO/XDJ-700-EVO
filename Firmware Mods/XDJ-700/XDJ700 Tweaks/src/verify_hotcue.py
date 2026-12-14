"""SH-4 interpreter tests for build_hotcue.py v2 (run: verify_hotcue.py <built app>)."""
import sys, struct, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
APP = open(sys.argv[1], 'rb').read()
ACC = 0x08b29708
DIRBASE = 0x08100000
ST, TGT, MAP = 0x080f6000, 0x080f6040, 0x080f6220
HELPER, HELPER_LIT = 0x08db5c84, 0x08dbae94
DETAIL, DETAIL_CONT = 0x08dc4136, 0x08dc4140
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a
CTX, CTXPTR = 0x0cb19ec0, 0x09826be4
ARR = 0x0cb1a000
PAL = [(255, 0, 23), (0, 196, 255), (51, 255, 0), (77, 0, 255), (0, 255, 48), (255, 94, 0), (0, 0, 255), (255, 232, 0)]
fails = 0


def chk(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m)
    fails += (not c)


# get_colours comes in two forms (build_hotcue.py TW_COLOURS_FROM_LIST). With its reader of the
# deck's ANLZ cue block (the Tweaks build on its own, Combined no8hc), or without it (=1, the builds with the 8 hot cues
# stage, whose col_link puts every track's colours, from its cue list, in COLCACHE): COLPEND over COLCACHE only. The form is
# read from the image - the instruction after the stack clear (get_colours + 0x10) loads the deck key (reader) or COLCACHE
# (list) - and TW_COLOURS_FROM_LIST, when set, must agree. List form: the reader's own tests are skipped, the colours of the
# shared tests go in through COLCACHE (as col_link puts them there), and its own section checks the block is never read.
# No stage rewrites get_colours (the reader is never switched off by patching +0x14).
_u16 = lambda a: struct.unpack_from('<H', APP, a - B)[0]
_u32 = lambda a: struct.unpack_from('<I', APP, a - B)[0]
_GC0, _CC0 = _u32(ST + 0x38), _u32(ST + 0x3c)
_op = _u16(_GC0 + 0x10) if 0x080f6000 <= _GC0 < 0x080fa000 else 0
_lit = _u32(((_GC0 + 0x10) & ~3) + 4 + (_op & 0xff) * 4) if _op >> 12 == 0xd else None
FROM_LIST = _lit is not None and _lit == _CC0
READER = _lit is not None and _lit & 0x1fffffff == 0x0a8be60c
print("get_colours' form")
chk(FROM_LIST != READER, "get_colours " + ("without the ANLZ reader: COLPEND over COLCACHE (TW_COLOURS_FROM_LIST=1)" if FROM_LIST else
                                           "with its reader of the deck's ANLZ cue block" if READER else f"not recognised ({_lit})"))
chk(_u16(_GC0 + 0x14) == 0x2008, "get_colours + 0x14 is its own `tst r0,r0` (no later stage rewrites it: the old COLOR_GC_PATCH)")
if os.environ.get('TW_COLOURS_FROM_LIST') is not None:
    chk(FROM_LIST == (os.environ['TW_COLOURS_FROM_LIST'] == '1'), f"TW_COLOURS_FROM_LIST={os.environ['TW_COLOURS_FROM_LIST']}: the form built")


def mk(enable=0):
    cpu = CPU(bytearray(APP))
    cpu.poke32(0x0e709f28, DIRBASE)
    cpu.poke32(ST, enable)
    return cpu


def u32(cpu, a): return cpu.peek32(a)


PCO2, PCOB, TRK = 0x324f4350, 0x424f4350, 0x0b6c41e4     # the cue block's list tag (.EXT / .DAT), the deck's track record
def word(rgb): return 0x80000000 | rgb[0] << 16 | rgb[1] << 8 | rgb[2]


def list_colours(cues):
    """The 8 slot words of a cue list (number 1..8, a colour block of >= 4 bytes: 0x80RRGGBB, RGB 0,0,0 = none), as the
    reader takes them from the block and the 8 hot cues stage's lk_colour from the dbserver's entries."""
    w = [0] * 8
    for num, tail in cues:
        if 1 <= num <= 8 and tail is not None and len(tail) >= 4:
            w[num - 1] = word(tuple(tail[1:4])) if any(tail[1:4]) else 0
    return w


def put_cues(cpu, cues, tag=PCO2):
    """cues: list of (number, tail bytes or None); tag: which list the deck's cue block holds. The list form has no reader:
    the track's colours go in through COLCACHE (key = the deck's track record as it is now), as col_link puts them."""
    if FROM_LIST:
        cc = u32(cpu, ST + 0x3c)
        for i, v in enumerate(list_colours(cues) + [u32(cpu, TRK), u32(cpu, TRK + 4), 1]):
            cpu.poke32(cc + 4 * i, v)
    cpu.poke32(CTXPTR, CTX)
    cpu.poke32(CTX + 0x136c, tag)
    cpu.poke32(CTX + 0x1388, len(cues))
    cpu.poke32(CTX + 0x138c, ARR)
    tail_at = 0x0cb1b000
    for i, (num, tail) in enumerate(cues):
        e = ARR + 0x38 * i
        for k in range(0x38): cpu.wb(e + k, 0)
        cpu.wb(e + 0xe, num & 0xff); cpu.wb(e + 0xf, num >> 8)
        if tail is not None:
            cpu.poke32(e + 0x30, len(tail)); cpu.poke32(e + 0x34, tail_at)
            for k, b in enumerate(tail): cpu.wb(tail_at + k, b)
            tail_at += 0x20


def acc(cpu, idx, pr=None):
    return cpu.call(ACC, (idx,), pr=pr, max_steps=400000)


def rec_pix(cpu, idx): return u32(cpu, DIRBASE + idx * 44 + 0xc)


def stock_pix(idx):
    o = DIRBASE - B + idx * 44
    return DIRBASE + struct.unpack_from('<I', APP, o + 32)[0]


def tgt(k): return TGT + 32 * k
def px(cpu, a): return cpu.read(a, 2)
def ref565(R, G, Bc, t): return (((R * t) & 0xf800)) | (((G * t) >> 5) & 0x07e0) | ((Bc * t) >> 11)
def cols(cpu): return [u32(cpu, ST + 0x10 + 4 * i) for i in range(8)]


print("accessor passthrough")
cpu = mk()
r = acc(cpu, 5)
chk(r == DIRBASE + 5 * 44 and rec_pix(cpu, 5) == stock_pix(5), "image 5 unchanged (not in the map)")
FREE_ID = int(os.environ.get('TW_FREE_ID', '1019'), 0)   # first unused image id (stacked behind mods with images of their own: theirs)
chk(acc(cpu, -1) == 0 and acc(cpu, FREE_ID) == 0, f"invalid indices still return 0 (-1, {FREE_ID})")
cpu = mk(); acc(cpu, 304)
chk(rec_pix(cpu, 304) == stock_pix(304), "pad 304 with no ctx, option OFF: stock pixels")

print("colour model (the MK2's): a hot cue shows the colour stored with it, whatever HOT CUE COLOR says; none = stock green")
STORED = [(1, bytes([0x15, 0xff, 0, 0])), (3, bytes([0x03, 0, 0x80, 0xff])), (2, bytes([7, 0, 0, 0])), (4, bytes([9, 1, 2, 3])), (5, None)]
for en in (0, 1):
    cpu = mk(en); put_cues(cpu, STORED); acc(cpu, 304)
    c = cols(cpu)
    want = [word((255, 0, 0)), 0, word((0, 128, 255)), word((1, 2, 3))] + [0] * 4   # B: index alone (RGB 0) = none; E: no colour block
    chk(c == want, f"option {'ON' if en else 'OFF'}: slot words {[hex(x) for x in c]}")
for en in (0, 1):
    cpu = mk(en); acc(cpu, 304)
    chk(cols(cpu) == [0] * 8, f"option {'ON' if en else 'OFF'}, no cue list: nothing (stock green, no palette)")

print("pads / letters")
cpu = mk(1)
put_cues(cpu, [(1, bytes([0x15, 0xff, 0, 0])), (3, bytes([0x03, 0, 0x80, 0xff]))])
acc(cpu, 304)
clone_a = u32(cpu, tgt(0) + 8)
chk(rec_pix(cpu, 304) == clone_a, f"pad A (stored red, option ON) -> clone {clone_a:#x}")
o = DIRBASE - B + 304 * 44
doff = struct.unpack_from('<I', APP, o + 32)[0]
n = u32(cpu, tgt(0) + 0x10); pt = u32(cpu, tgt(0) + 0xc)
patched = {}
for i in range(n):
    off, t = struct.unpack('<HH', bytes(cpu.rb(pt + 4 * i + j) for j in range(4)))
    patched[off] = t
bad = 0
for k in range(104 * 63):
    sp = struct.unpack_from('<H', APP, DIRBASE - B + doff + 2 * k)[0]
    want = ref565(255, 0, 0, patched[k]) if k in patched else sp
    if px(cpu, clone_a + 2 * k) != want: bad += 1
chk(bad == 0 and n == 356, f"clone A: {n} recoloured pixels, {bad} wrong pixels")
chk(max(patched.values()) == 256, "brightest green -> full colour")
acc(cpu, 305)
chk(rec_pix(cpu, 305) == u32(cpu, tgt(1) + 8), "pad A (second state) -> its own clone")
acc(cpu, 321)
chk(rec_pix(cpu, 321) == stock_pix(321), "pad B has no stored cue (option ON) -> stock pixels")
acc(cpu, 339)
chk(rec_pix(cpu, 339) == u32(cpu, tgt(5) + 8), "pad C (second state) -> clone")
acc(cpu, 469)
chk(rec_pix(cpu, 469) == u32(cpu, tgt(6) + 8) and px(cpu, u32(cpu, tgt(6) + 8) + 0) == 0xf81f, "letter A -> clone, key colour kept")
acc(cpu, 477)
chk(rec_pix(cpu, 477) == stock_pix(477), "letter B (no stored cue, ON) -> stock pixels")
acc(cpu, 479)
cl = u32(cpu, tgt(8) + 8); cols_ = {px(cpu, cl + 2 * k) for k in range(72)} - {0xf81f}
chk(rec_pix(cpu, 479) == cl and cols_ == {ref565(0, 128, 255, 256)}, f"letter C solid colour {sorted(cols_)}")

cpu = mk(0)
put_cues(cpu, [(1, bytes([0x15, 0xff, 0, 0])), (3, bytes([0x03, 0, 0x80, 0xff]))])
acc(cpu, 304); acc(cpu, 338); acc(cpu, 479)
chk(rec_pix(cpu, 304) == u32(cpu, tgt(0) + 8) and rec_pix(cpu, 338) == u32(cpu, tgt(4) + 8) and rec_pix(cpu, 479) == u32(cpu, tgt(8) + 8),
    "option OFF: stored colours still shown (pads and letters, as the MK2)")

print("cues without a stored colour: stock green with the option ON or OFF (no live palette)")
for en in (0, 1):
    cpu = mk(en)
    for idx in (304, 321, 338):
        acc(cpu, idx)
        chk(rec_pix(cpu, idx) == stock_pix(idx), f"option {'ON' if en else 'OFF'}, no cue: pad {idx} stock")
cpu = mk(1)
put_cues(cpu, [(1, bytes([5, 0, 255, 0]))]); acc(cpu, 304)
chk(rec_pix(cpu, 304) == u32(cpu, tgt(0) + 8) and px(cpu, u32(cpu, tgt(0) + 8) + 2 * min(patched)) == ref565(0, 255, 0, patched[min(patched)]),
    "a stored cue: its stored colour")
cpu.poke32(ST, 0); acc(cpu, 304)
chk(rec_pix(cpu, 304) == u32(cpu, tgt(0) + 8), "... also with the option switched OFF")
cpu.poke32(ST, 1)
put_cues(cpu, [(1, bytes([5, 0, 0, 0]))]); acc(cpu, 304)
chk(rec_pix(cpu, 304) == stock_pix(304), "a stored cue without colour (RGB 0) is stock green with the option ON")
put_cues(cpu, [(1, None)]); acc(cpu, 304)
chk(cols(cpu)[0] == 0 and rec_pix(cpu, 304) == stock_pix(304), "a cue WITHOUT colour block (recorded with the option OFF / by a stock player) is stock green with ON")
if READER:                                              # the reader's own pointer checks
    put_cues(cpu, [(1, bytes([5, 0, 255, 0]))]); cpu.poke32(ARR + 0x34, 0xfffffff0)
    cpu.writes.clear(); acc(cpu, 304)
    chk(cols(cpu)[0] == 0 and not any(w[0] >= 0x1ff00000 for w in cpu.writes), "tail pointer outside the RAM window is ignored (no colour) and never dereferenced")
    put_cues(cpu, [(1, bytes([5, 0, 255, 0]))]); cpu.poke32(CTX + 0x138c, 0xfffffff0); acc(cpu, 304)
    chk(cols(cpu) == [0] * 8 and rec_pix(cpu, 304) == stock_pix(304), "array pointer outside the RAM window is ignored (no colours)")

print("exports for the later stages: ST+0x38 = get_colours, ST+0x3c = COLCACHE")
GC = u32(mk(), ST + 0x38); CACHE = u32(mk(), ST + 0x3c)
chk(0x080f6000 <= GC < 0x080fa000 and 0x080f6000 <= CACHE < 0x080fa000, f"exports: ST+0x38 = get_colours {GC:#x}, ST+0x3c = COLCACHE {CACHE:#x}")
def gc(cpu):
    cpu.r[12] = ST; cpu.r[15] = 0x0fff0000; cpu.call(GC, ()); return cols(cpu)
RED, BLU = bytes([1, 255, 0, 0]), bytes([2, 0, 0, 255])
GRN, YEL = (0x1a, 0xff, 0x00), (0xe6, 0xff, 0x00)
DECKKEY = 0x0a8be60c
if READER:                                              # the reader: what it remembers, and LINK tracks
    print("remembered colours (the deck's cue block may hold the .DAT's PCOB list later: user's hardware, Bermuda turned green)")
    for en in (0, 1):
        cpu = mk(en); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 3)
        put_cues(cpu, [(1, RED), (2, BLU)])
        c1 = gc(cpu)
        put_cues(cpu, [(1, bytes([0xff] * 4)), (2, None), (3, None)], tag=PCOB)   # the .DAT list: no colours in it
        c2 = gc(cpu)
        chk(c1[:2] == [word((255, 0, 0)), word((0, 0, 255))] and c2 == c1, f"option {'ON' if en else 'OFF'}: PCO2 colours kept while the block holds the PCOB list")
        cpu.poke32(CTXPTR, 0); c3 = gc(cpu)
        chk(c3 == c1, "... and while there is no track context")
        cpu.poke32(TRK + 4, 4); put_cues(cpu, [(1, None)], tag=PCOB); c4 = gc(cpu)
        chk(c4 == [0] * 8, "another track (track record changed) with only a PCOB list: no colours (nothing of the previous track)")
        put_cues(cpu, [(1, BLU)]); c5 = gc(cpu)
        put_cues(cpu, [(1, None)], tag=PCOB); c6 = gc(cpu)
        chk(c5[0] == word((0, 0, 255)) and c6 == c5, "its own PCO2 list: remembered for it")
        put_cues(cpu, []); c7 = gc(cpu)
        put_cues(cpu, [(1, None)], tag=PCOB); c8 = gc(cpu)
        chk(c7 == [0] * 8 and c8 == [0] * 8, "an empty PCO2 list (every cue deleted): remembered as no colours")
    cpu = mk(1); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 3)
    put_cues(cpu, [(1, RED)]); cpu.poke32(CTX + 0x138c, 0x0b6c0000)
    for k in range(0x38): cpu.wb(0x0b6c0000 + k, cpu.rb(ARR + k))
    c = gc(cpu)
    chk(c[0] == word((255, 0, 0)), "a cue list in low RAM (0x0b6c0000) is read (the window is the whole RAM from 0x08000000)")

    print("a track loaded over LINK (2026-11-09): the deck key (0x0a8be60c, low byte = the source player) keeps get_colours off the block")
    for key in (0x00010302, 0x00010301):
        cpu = mk(1); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 3); cpu.poke32(DECKKEY, 0x00010300)
        put_cues(cpu, [(1, RED), (2, BLU)])                          # a USB track: its list's colours, remembered
        c1 = gc(cpu)
        cpu.poke32(DECKKEY, key); cpu.poke32(TRK, key); cpu.poke32(TRK + 4, 6)   # then a LINK track; the block keeps the USB list
        c2 = gc(cpu)
        chk(c1[:2] == [word((255, 0, 0)), word((0, 0, 255))] and c2 == [0] * 8,
            f"deck key {key:#010x}: the block's stale PCO2 list (the USB track's) is not read: no colours {[hex(x) for x in c2[:2]]}")
        pub = [word(GRN), 0, 0, 0, 0, 0, 0, word(YEL)]              # the 8 hot cues stage publishes the dbserver's colours
        for i in range(8): cpu.poke32(CACHE + 4 * i, pub[i])
        cpu.poke32(CACHE + 32, key); cpu.poke32(CACHE + 36, 6); cpu.poke32(CACHE + 40, 1)
        c3 = gc(cpu)
        chk(c3 == pub, f"... and the colours published for it (COLCACHE, its key) are shown {[hex(x) for x in c3]}")
        cpu.poke32(CACHE + 36, 7); c4 = gc(cpu)
        chk(c4 == [0] * 8, "... but not another track's")
    cpu = mk(1); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 3); cpu.poke32(DECKKEY, 0x00010300)
    put_cues(cpu, [(1, BLU)]); c = gc(cpu)
    chk(c[0] == word((0, 0, 255)), "own media (deck key 0x00010300): the list is read as before")

print("triangles")
cpu = mk(1)
put_cues(cpu, [(1, bytes([1, 255, 0, 0])), (2, bytes([2, 0, 0, 255])), (3, bytes([3, 255, 0, 255]))])
SITES = {0x08dbacfe: 1, 0x08dbadd4: 1, 0x08dbad48: 2, 0x08dbae1c: 2, 0x08dbad8c: 3, 0x08dbae64: 3}
TRI = 9
for which, idx in enumerate((466, 482)):
    for cue in (1, 2, 3):
        cpu.poke32(ST + 4, cue); acc(cpu, idx, pr=0x08db5c9a)
        chk(rec_pix(cpu, idx) == u32(cpu, tgt(TRI + 3 * which + cue - 1) + 8), f"{idx}: overview cue {cue} -> its clone")
    cpu.poke32(ST + 4, 0); acc(cpu, idx, pr=0x08db5c9a)
    chk(rec_pix(cpu, idx) == stock_pix(idx), f"{idx}: overview, no cue context -> stock")
    cpu.poke32(ST + 4, 2); acc(cpu, idx, pr=0x08dc1234)
    chk(rec_pix(cpu, idx) == stock_pix(idx), f"{idx}: unknown caller ignores the context -> stock")
for pr in (0x08dc42e2, 0x08dc449a):
    cpu.poke32(ST + 8, 3); acc(cpu, 482, pr=pr)
    chk(rec_pix(cpu, 482) == u32(cpu, tgt(TRI + 3 + 2) + 8), f"482 from detail site {pr:#x}, cue 3 -> clone")
cl = u32(cpu, tgt(TRI + 3 + 2) + 8)
chk({px(cpu, cl + 2 * k) for k in range(80)} - {0xf81f} == {0xf81e}, "magenta 255,0,255 would be the key colour 0xf81f: nudged to 0xf81e")
acc(cpu, 483)
chk(rec_pix(cpu, 483) == stock_pix(483), "orange (memory cue) triangle untouched")
cpu = mk(1)                                             # no stored cue, option ON: the stock triangle
cpu.poke32(ST + 4, 2); acc(cpu, 466, pr=0x08db5c9a)
chk(rec_pix(cpu, 466) == stock_pix(466), "ON, no stored cue: overview triangle of B stock")

print("recording a hot cue (rc_hook / wr_hook): what the MK2 stores with it")
REC_SEND_LIT, SEND_THUNK, WR_LIT, WR_FN = 0x08d90ef0, 0x08cfbd54, 0x08b7a06c, 0x08b75b1a
RC = int(os.environ.get('TW_RC_HOOK', hex(struct.unpack_from('<I', APP, REC_SEND_LIT - B)[0])), 0)   # chained: the stage's syms
WR = struct.unpack_from('<I', APP, WR_LIT - B)[0]
chk(0x080f6000 <= RC < 0x080fa000 and 0x080f6000 <= WR < 0x080fa000, f"record hook {RC:#x} / writer hook {WR:#x} in the stage's cave")
MSG = 0x0c400000


def rc_run(en, cmd=0x404, hot=1, comment=0, flags=4, fn=None):
    """One record message through rc_hook (fn: another entry of the record send, e.g. the chain in front of it). The cue
    entry +0 = hot << 16 | flags: bit 0 = a hot loop, bit 2 = ms units (what the deck records), as the DB task reads it."""
    cpu = mk(en)
    for k in range(0x100): cpu.wb(MSG + k, 0)
    cpu.poke32(MSG + 8, cmd); cpu.poke32(MSG + 0x70, hot << 16 | flags); cpu.poke32(MSG + 0x70 + 0x30, comment)
    seen = []
    cpu.stubs[SEND_THUNK] = lambda c: seen.append((c.r[4], c.r[5], c.r[15]))
    cpu.r[15] = 0x0fff0000
    cpu.call(fn or RC, (0x32, MSG))
    e = MSG + 0x70
    return cpu, seen, cpu.rb(e + 0x24), u32(cpu, e + 0x30), u32(cpu, e + 0x34)


ext = {}
for hot in range(1, 9):
    cpu, seen, b24, size, ptr = rc_run(1, hot=hot)
    blk = bytes(cpu.rb(ptr + k) for k in range(0x30))
    want = struct.pack('<I', 0x2c) + bytes([0, *PAL[hot - 1]]) + bytes(0x28)
    ext[hot] = (ptr, blk)
    chk(b24 == 3 and size == 0x30 and blk == want and seen == [(0x32, MSG, 0x0fff0000)],
        f"ON, hot cue {hot}: byte +0x24 = 3, comment fields -> the MK2 extension {{0x2c, 0, {PAL[hot - 1]}, 0...}}, then the send thunk")
cpu, seen, b24, size, ptr = rc_run(0, hot=2)
chk(b24 == 3 and size == 0 and ptr == 0 and len(seen) == 1, "OFF: byte +0x24 = 3, no colour (the MK2 stores none)")
cpu, seen, b24, size, ptr = rc_run(1, hot=2, comment=6)
chk(b24 == 3 and size == 6 and ptr == 0 and len(seen) == 1, "a record that has a comment keeps it")
# the message filled with a pattern, not zeros: rc_hook writes only the entry's byte +0x24 (one byte:
# a mov.w / mov.l store there would also hit +0x25..) and its comment fields +0x30..+0x37; every other byte as sent
def rc_pattern(en, hot, flags):
    cpu = mk(en)
    for k in range(0x100): cpu.wb(MSG + k, 0xa5)
    cpu.poke32(MSG + 8, 0x404); cpu.poke32(MSG + 0x70, hot << 16 | flags); cpu.poke32(MSG + 0x70 + 0x30, 0)
    before = bytes(cpu.rb(MSG + k) for k in range(0x100))
    cpu.stubs[SEND_THUNK] = lambda c: None
    cpu.r[15] = 0x0fff0000
    cpu.call(RC, (0x32, MSG))
    after = bytes(cpu.rb(MSG + k) for k in range(0x100))
    free = {0x70 + 0x24} | set(range(0x70 + 0x30, 0x70 + 0x38))
    return after[0x70 + 0x24], [hex(k) for k in range(0x100) if k not in free and after[k] != before[k]]


for en, hot, flags, why in ((1, 3, 4, 'ON, a hot cue'), (1, 6, 5, 'ON, a hot loop'), (0, 2, 4, 'OFF, a hot cue'),
                            (0, 7, 0xd, 'OFF, a hot loop')):
    b24, stray = rc_pattern(en, hot, flags)
    chk(b24 == 3 and not stray, f"{why}, pattern-filled message: +0x24 = 3 (a byte store), nothing else written outside the "
                                f"comment fields {stray[:6]}")
for cmd, hot, why in ((0x405, 1, 'another DB command'), (0x404, 0, 'hot cue 0 (no hot cue)'), (0x404, 9, 'hot cue 9'),
                      (0x404, 0x8001, 'hot cue 0x8001 (sign bit: rc_hook reads it sign-extended since 2026-11-11)'),
                      (0x404, 0xffff, 'hot cue 0xffff')):
    cpu, seen, b24, size, ptr = rc_run(1, cmd=cmd, hot=hot)
    chk(b24 == 0 and size == 0 and ptr == 0 and len(seen) == 1, f"{why}: untouched, passed on")

# The look for loop pads is copied from the MK2: a hot LOOP recorded with REC while a
# loop plays gets NO colour, whatever HOT CUE COLOR says. The MK2's REC FUN_09485260 gives it the loop default {0x24,
# 255,140,0} (getter 0x0953d698) instead of the palette / green, and its record builder FUN_0929af92 stores that colour of a
# loop as none (a recorded loop is orange under COLOR OFF and ON; a plain cue green / its palette colour). The
# loop is the cue entry's +0 bit 0, the bit the 700's DB builder turns into PCP2 type 2 (0x08b79d88) - and nothing else.
print("a hot LOOP recorded (REC while a loop plays: entry +0 bit 0): no colour with HOT CUE COLOR ON or OFF, as the MK2")
for en in (0, 1):
    for flags, what in ((5, 'loop, ms units (what the deck records)'), (1, 'loop, half-frame units'), (0xffff, 'loop + every other bit')):
        bad = []
        for hot in range(1, 9):
            cpu, seen, b24, size, ptr = rc_run(en, hot=hot, flags=flags)
            if not (b24 == 3 and size == 0 and ptr == 0 and seen == [(0x32, MSG, 0x0fff0000)] and u32(cpu, MSG + 0x70) == hot << 16 | flags):
                bad.append(hot)
        chk(not bad, f"{'ON ' if en else 'OFF'}, {what}: hot cues 1..8 byte +0x24 = 3, no colour extension, entry +0 kept, "
                     f"on to the send thunk {bad or ''}")
for flags, what in ((4, 'ms units'), (6, 'bit 1 + ms'), (0, 'no flag bits'), (0xfffe, 'every bit but bit 0')):
    bad = []
    for hot in range(1, 9):
        cpu, seen, b24, size, ptr = rc_run(1, hot=hot, flags=flags)
        if not (b24 == 3 and size == 0x30 and (ptr, bytes(cpu.rb(ptr + k) for k in range(0x30))) == ext[hot] and len(seen) == 1):
            bad.append(hot)
    chk(not bad, f"ON, a plain cue ({what}, bit 0 clear): hot cues 1..8 keep the pad's palette colour (the MK2 extension) {bad or ''}")
cpu, seen, b24, size, ptr = rc_run(1, hot=3, comment=6, flags=5)
chk(b24 == 3 and size == 6 and ptr == 0 and len(seen) == 1, "a hot loop with a comment: comment kept, nothing added")
# the record send as built: in the Combined builds the 8 hot cues stage's rec_send sits in front of rc_hook (stock-DSP: hot
# rewritten from its parked letter, none parked here; P8: hot from the record, loop mask / LINKEXT from the same bit 0).
# Whatever is in front must hand rc_hook the entry with its loop bit, and rc_hook the message on to the send thunk.
CHAIN = struct.unpack_from('<I', APP, REC_SEND_LIT - B)[0]
if CHAIN != RC:
    print(f"the record send chain as built ({CHAIN:#x} in front of rc_hook {RC:#x})")
    for en in (0, 1):
        bad = []
        for hot in range(1, 9):
            for flags in (5, 4):
                cpu, seen, b24, size, ptr = rc_run(en, hot=hot, flags=flags, fn=CHAIN)
                col = en and not flags & 1
                okx = (b24 == 3 and seen == [(0x32, MSG, 0x0fff0000)] and u32(cpu, MSG + 0x70) == hot << 16 | flags
                       and (size, ptr) == ((0x30, ext[hot][0]) if col else (0, 0)))
                if not okx: bad.append((hot, flags))
        chk(not bad, f"{'ON ' if en else 'OFF'}: through {CHAIN:#x}: hot loops 1..8 no colour, plain cues "
                     f"{'the palette colour' if en else 'none'}, entry +0 and the message reach the thunk {bad or ''}")

print("a cue just recorded shows its colour at once (user 2026-10-30: green for a moment, then coloured; the MK2 at once)")
PEND = u32(mk(), ST + 0x3c) + 44                          # COLPEND: 8 colours + key, behind COLCACHE (11 words)


def rec(cpu, hot, en, flags=4):
    for k in range(0x100): cpu.wb(MSG + k, 0)
    cpu.poke32(ST, en)
    cpu.poke32(MSG + 8, 0x404); cpu.poke32(MSG + 0x70, hot << 16 | flags)
    cpu.stubs[SEND_THUNK] = lambda c: None
    cpu.r[15] = 0x0fff0000; cpu.r[6] = 0x6666; cpu.r[7] = 0x7777
    cpu.call(RC, (0x32, MSG))
    return cpu.r[6] == 0x6666 and cpu.r[7] == 0x7777 and cpu.r[15] == 0x0fff0000


def pend(cpu): return [u32(cpu, PEND + 4 * i) for i in range(8)], (u32(cpu, PEND + 32), u32(cpu, PEND + 36))


cpu = mk(1); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 0x12)
for k in range(40): cpu.wb(PEND + k, 0x5a)               # whatever an earlier track left
ok = rec(cpu, 2, 1)
chk(ok and pend(cpu) == ([0, word(PAL[1])] + [0] * 6, (0x10300, 0x12)),
    f"ON, B recorded: COLPEND B = the pad's colour, the rest cleared (another track's), key = the deck's track; r6 / r7 / r15 kept {pend(cpu)}")
ok = rec(cpu, 4, 1) and rec(cpu, 3, 0)
chk(ok and pend(cpu) == ([0, word(PAL[1]), 0, word(PAL[3])] + [0] * 4, (0x10300, 0x12)), "D ON, C OFF: D's colour, C none, B kept")
cpu.poke32(TRK + 4, 0x13); ok = rec(cpu, 1, 1)
chk(ok and pend(cpu) == ([word(PAL[0])] + [0] * 7, (0x10300, 0x13)), "another track: its own only")
cpu.poke32(TRK + 4, 0x12); rec(cpu, 2, 1); rec(cpu, 4, 1)
put_cues(cpu, [(5, RED)])                                  # the deck's list still without B / D (DB task writing)
c = gc(cpu)
chk(c[:5] == [0, word(PAL[1]), 0, word(PAL[3]), word((255, 0, 0))], f"get_colours: B / D from COLPEND at once, E from the list {[hex(x) for x in c[:5]]}")
put_cues(cpu, [(2, bytes([0, *PAL[1]])), (4, bytes([0, *PAL[3]])), (5, RED)])
chk(gc(cpu)[:5] == c[:5], "the list read back from the stick: the same")
put_cues(cpu, [(2, RED), (5, RED)])
chk(gc(cpu)[1] == word(PAL[1]), "a stale list entry for B (recorded again before the list was read back): the colour just recorded")
rec(cpu, 2, 0)
chk(gc(cpu)[1] == word((255, 0, 0)), "B recorded again with OFF: nothing pending, the list's")
cpu.poke32(TRK + 4, 0x14); put_cues(cpu, [])
chk(gc(cpu) == [0] * 8, "another track loaded: nothing of the recorded track's")

print("... and a hot loop just recorded shows none (2026-11-11: the pads / markers draw the colourless loop's orange, as the MK2)")
cpu = mk(1); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 0x21)
for k in range(40): cpu.wb(PEND + k, 0x5a)               # whatever an earlier track left
ok = rec(cpu, 2, 1, flags=5)
chk(ok and pend(cpu) == ([0] * 8, (0x10300, 0x21)),
    f"ON, B recorded as a LOOP: COLPEND B none, another track's cleared, key = the deck's track; r6 / r7 / r15 kept {pend(cpu)}")
ok = rec(cpu, 3, 1) and rec(cpu, 4, 0, flags=5) and rec(cpu, 5, 1, flags=5) and rec(cpu, 8, 1)
chk(ok and pend(cpu) == ([0, 0, word(PAL[2]), 0, 0, 0, 0, word(PAL[7])], (0x10300, 0x21)),
    "C plain ON: its palette colour; D loop OFF, E loop ON: none; H plain ON: its colour")
ok = rec(cpu, 3, 1, flags=5)
chk(ok and pend(cpu)[0][2] == 0 and pend(cpu)[0][7] == word(PAL[7]),
    "C recorded again as a LOOP (after a DELETE): its pending palette colour goes, H's stays")
put_cues(cpu, [(6, RED)])                                  # the deck's list does not have the new cues yet
c = gc(cpu)
chk(c == [0, 0, 0, 0, 0, word((255, 0, 0)), 0, word(PAL[7])], f"get_colours: the loops B / C / E none, F from the list, H pending {[hex(x) for x in c]}")
put_cues(cpu, [(2, None), (3, None), (5, None), (6, RED), (8, bytes([0, *PAL[7]]))])
chk(gc(cpu) == c, "the list read back from the stick (the loops without a colour block): the same")
cpu.poke32(TRK + 4, 0x22); ok = rec(cpu, 1, 1, flags=5)
chk(ok and pend(cpu) == ([0] * 8, (0x10300, 0x22)), "a loop recorded on another track: the old track's pending colours cleared, key moved")

REC = 0x0c500000


def wr_run(hot, clen, body):
    cpu = mk(1)
    for k in range(0x90): cpu.wb(REC + k, 0)
    cpu.wb(REC + 4, hot & 0xff); cpu.wb(REC + 5, hot >> 8); cpu.wb(REC + 0x48, clen & 0xff); cpu.wb(REC + 0x49, clen >> 8)
    for k, b_ in enumerate(body): cpu.wb(REC + 0x4a + k, b_)
    seen = []
    cpu.stubs[WR_FN] = lambda c: seen.append((c.r[4], c.r[5], c.r[6], c.r[7], c.r[15]))
    cpu.r[15] = 0x0fff0000
    cpu.call(WR, (0x11, 0x22, REC, 0x33))
    return cpu.rb(REC + 0x48) | cpu.rb(REC + 0x49) << 8, seen


for hot in (1, 5, 8):
    clen, seen = wr_run(hot, 0x30, ext[hot][1])
    chk(clen == 0 and seen == [(0x11, 0x22, REC, 0x33, 0x0fff0000)], f"writer hook, hot cue {hot} with its extension: comment length 0, writer called as it came")
clen, seen = wr_run(2, 0x30, ext[3][1])
chk(clen == 0x30 and len(seen) == 1, "another slot's extension (not this cue's colour): untouched")
clen, seen = wr_run(1, 0x30, bytes(range(0x30)))
chk(clen == 0x30 and len(seen) == 1, "a real 0x30-byte comment: untouched")
clen, seen = wr_run(1, 0, b'')
chk(clen == 0 and len(seen) == 1, "no comment: untouched")
for cl in (0x8030, 0xff30, 0x0130):                       # (wr_hook compares the length sign-extended)
    clen, seen = wr_run(1, cl, ext[1][1])
    chk(clen == cl and len(seen) == 1, f"comment length {cl:#06x} (low byte 0x30) with the extension's bytes: untouched")
for hot in (0, 9, 0x8001, 0xffff):
    clen, seen = wr_run(hot, 0x30, ext[1][1])
    chk(clen == 0x30 and len(seen) == 1, f"writer hook, hot cue {hot:#x}: untouched")
cpu = mk(1); seen = []
cpu.stubs[WR_FN] = lambda c: seen.append(c.r[6])
cpu.call(WR, (0x11, 0x22, 0, 0x33))
chk(seen == [0], "no record (r6 0): straight on")

print("overview wrapper (w_helper)")
cpu = mk()
wh = struct.unpack_from('<I', APP, HELPER_LIT - B)[0]
seen = []
cpu.stubs[HELPER] = lambda c: seen.append(u32(c, ST + 4))
for pr, slot in SITES.items():
    seen.clear(); cpu.r[0] = 0
    cpu.call(wh, (1, 2, 3, 482), pr=pr)
    chk(seen == [slot] and u32(cpu, ST + 4) == 0, f"site {pr:#x} -> cue {slot}, context cleared afterwards")
seen.clear(); cpu.call(wh, (1, 2, 3, 482), pr=0x08dbaaaa)
chk(seen == [0], "unknown site -> no cue")

print("detail pre-hook (w_detail): slot flag bits, table driven, no option dependency")
cpu = mk(0)
wd = struct.unpack_from('<I', APP, DETAIL + 6 - B)[0]
cpu.stubs[DETAIL_CONT] = lambda c: setattr(c, 'r', [*c.r[:15], c.r[15] + 20])
FLAGS = 0x0c500000
cpu.poke32(0x0ba3c050, 100)
cpu.poke32(0x0ba3c050 + 0x2ee10, FLAGS)
for k in range(0, 102 * 8): cpu.wb(FLAGS + k, 0)


def setflag(e, v):
    cpu.wb(FLAGS + e * 8, v & 0xff); cpu.wb(FLAGS + e * 8 + 1, v >> 8)


def run_detail(col, entry, n):
    cpu.r[15] = 0x0fff0000
    cpu.call(wd, (col, entry, n), pr=0x08dc3ef8)
    return u32(cpu, ST + 8)


setflag(50, 0x20 | 0x08)
chk(run_detail(10, 50, 1) == 1, "entry 50 flagged A (0x20|0x08) -> 1")
setflag(50, 0x40); chk(run_detail(10, 50, 1) == 2, "0x40 -> 2")
setflag(50, 0x80); chk(run_detail(10, 50, 1) == 3, "0x80 -> 3")
setflag(50, 0x10); chk(run_detail(10, 50, 1) == 0, "other flag bits -> 0")
setflag(50, 0x20); chk(run_detail(10, 52, 4) == 1, "window of 4 entries starting at 50 contains it")
chk(run_detail(10, 60, 4) == 0, "window 58..61 does not")
setflag(0, 0x40); chk(run_detail(10, 2, 8) == 2, "window reaching entry 0 handles negative entries")
setflag(100, 0x80); chk(run_detail(10, 100, 2) == 3, "entry == count is still inside (stock uses <=)")
setflag(101, 0x20); chk(run_detail(10, 101, 1) == 0, "entry > count is skipped")
setflag(50, 0x20)
cpu.poke32(ST, 1); chk(run_detail(10, 50, 1) == 1, "the option does not matter here (colours are decided in the accessor hook)")
# future-proofing: patch the flag-bit table as a GUI with 8 hot cue buttons would (D..H) and check the decode of all 8 slots
fb = [struct.unpack_from('<H', APP, a - B)[0] for a in range(0x080f6000, 0x080f6000)]       # placeholder
tab = None
for a in range(0x080f6640, 0x080f9800, 2):
    if struct.unpack_from('<8H', APP, a - B) == (0x20, 0x40, 0x80, 0, 0, 0, 0, 0): tab = a; break
chk(tab is not None, f"flag bit table (A..H) found at {tab:#x}" if tab else "flag bit table not found")
if tab:
    bits = [0x20, 0x40, 0x80, 0x100, 0x200, 0x400, 0x800, 0x1000]
    for i, v in enumerate(bits):
        for k in range(2): cpu.wb(tab + 2 * i + k, (v >> (8 * k)) & 0xff)
    # all-bits mask word lives next to the table (L_allb): extend it too
    for a in range(tab + 16, tab + 24, 2):
        if struct.unpack_from('<H', bytes(cpu.rb(a + j) for j in range(2)))[0] == 0xe0:
            for k, bb in enumerate(struct.pack('<H', 0x1fe0)): cpu.wb(a + k, bb)
    for i, v in enumerate(bits):
        for e in range(0, 101): setflag(e, 0)
        setflag(70, v)
        chk(run_detail(10, 70, 1) == i + 1, f"future 8-button GUI: flag bit {v:#x} -> hot cue slot {i + 1} ({'ABCDEFGH'[i]})")

if FROM_LIST:
    print("the list form (TW_COLOURS_FROM_LIST=1, 2026-11-10): get_colours shows the track's COLCACHE under COLPEND, never reads the block")
    for same in (True, False):
        for valid in (1, 0):
            cpu = mk(1); cpu.poke32(TRK, 0x10300); cpu.poke32(TRK + 4, 3); cpu.poke32(DECKKEY, 0x00010300)
            put_cues(cpu, [(1, RED), (2, BLU)])                  # the block holds a PCO2 list with colours: ignored
            keep = [word(GRN), 0, word(YEL), 0, 0, 0, 0, word((0x12, 0x34, 0x56))]
            for k in range(8): cpu.poke32(CACHE + 4 * k, keep[k])
            cpu.poke32(CACHE + 32, 0x10300); cpu.poke32(CACHE + 36, 3 if same else 9); cpu.poke32(CACHE + 40, valid)
            for k in range(11): cpu.poke32(CACHE + 44 + 4 * k, 0)
            cpu.poke32(CACHE + 44 + 8, word((0x77, 0x66, 0x55)))   # C just recorded on this track: COLPEND first
            cpu.poke32(CACHE + 44 + 32, 0x10300); cpu.poke32(CACHE + 44 + 36, 3)
            reads = set()
            _rb = cpu.rb
            cpu.rb = lambda a_, _rb=_rb: (reads.add(a_ & 0x1fffffff), _rb(a_))[1]
            got = gc(cpu)
            cpu.rb = _rb
            cache = [cpu.peek32(CACHE + 4 * k) for k in range(11)]
            want = list(keep) if same and valid else [0] * 8
            want[2] = word((0x77, 0x66, 0x55))
            block = [a_ for a_ in reads if CTXPTR <= a_ < CTXPTR + 4 or DECKKEY <= a_ < DECKKEY + 4 or CTX <= a_ < 0x0cb1c000]
            chk(got == want and cache == keep + [0x10300, 3 if same else 9, valid] and not block,
                f"{'its' if same else 'another track'}'s COLCACHE ({'valid' if valid else 'not valid'}): shown "
                f"{[hex(x) for x in got[:3]]}.. want {[hex(x) for x in want[:3]]}.., COLPEND's C first, COLCACHE not rewritten, "
                f"the block / ctx / deck key never read {[hex(x) for x in sorted(block)[:4]]}")

print("settings record packer hook (w_pack): HOT CUE COLOR = bit 7 of record byte 6, like the MK2")
cpu = mk(0)
wp = struct.unpack_from('<I', APP, REC_PACK + 6 - B)[0]
# Later stages chain their own packer hooks in front of this one and write their bits from their own state: stage 2 (PHASE
# METER) byte 7 bit 2 from PMS (+0 type, +1 0xa5 = set), stage 3 (QUANTIZE BEAT VALUE) byte 5 bits 3..4 from its word QV,
# stage 4 (WAVEFORM CURRENT POSITION) byte 7 bit 3 from its state byte (1 CENTER / 2 LEFT), stage 5 (VINYL BRAKE LENGTH)
# byte 7 bits 4..6 from its code word, stage 16 (BPM WITH TWO DECIMALS) byte 5 bit 5 from VAR_BP (TW_BP).
# Both states are set to the input record's bits before every run, so this test sees stage 1's own effect only (on an app
# without those stages the two writes land in unused RAM / padding of the interpreter's private copy).
PMS = 0x0952b000
# (stages 3..5 take the first free 4 KB page after their input: these addresses on the Tweaks chain; a build that stacks
# them behind other mods passes the syms values as TW_QV / TW_WS / TW_BV)
QV3 = int(os.environ.get('TW_QV', '0x091be000'), 0)    # stage 3's QV (build_qbv.py: its area start)
WS4 = int(os.environ.get('TW_WS', '0x091bf000'), 0)    # stage 4's state (build_wcp.py: WS = its area start)
BV5 = int(os.environ.get('TW_BV', '0x091c0000'), 0)    # stage 5's code word (build_brake.py: BV = its area start)
# Byte-5 / byte-6 bits a NON-Tweaks hook in the same packer chain also writes, excluded from the "other bits untouched"
# check since this test does not drive that hook's state. The combined build: the Colored Waveforms waveform-colour hook
# owns byte 5 bits 6..7 (TW_B5_EXTMASK=0xc0).
EXTMASK5 = int(os.environ.get('TW_B5_EXTMASK', '0'), 0)
EXTMASK6 = int(os.environ.get('TW_B6_EXTMASK', '0'), 0)
# The Beat Jump project's BEAT JUMP page stage (Combined stage 3b, build_range.py: page 2 = 8/16/32)
# writes byte 7 bit 7 from its word VAR_RANGE: like the Tweaks states above, it is set to the input
# record's bit before every run (TW_BJR_VAR = its address; unset: no such stage).
BJR_VAR = int(os.environ.get('TW_BJR_VAR', '0'), 0)
# the Tweaks GATE CUE stage (stage 15 / Combined s15i, build_gate.py) chains its packer in front
# of all these and writes byte 5 bit 7 from its word VAR_GATE: set to the input record's bit before every run (TW_GATE =
# its address, from the stage's syms; unset: no such stage)
GATE_VAR = int(os.environ.get('TW_GATE', '0'), 0)
# the Tweaks BPM WITH TWO DECIMALS stage (stage 16 / Combined bp19, build_bpm2.py) chains its packer in front of all
# these and writes byte 5 bit 5 from its word VAR_BP: set to the input record's bit before every run (TW_BP = its
# address, from the stage's syms; unset: no such stage). Byte 5 runs through the GATE / BPM / QBV bit patterns
BP_VAR = int(os.environ.get('TW_BP', '0'), 0)
# the Tweaks MONO WAVEFORM COLOR stage (Combined s15h, build_mono.py) chains its packer in front
# of all these and writes its code byte MC into the record: set to the input record's code before every run (TW_MC = its
# address; unset: no such stage), and its bits are expected re-encoded: a pattern the stage does not use packs as BLUE
# (DEFAULT).  its bits are byte 6 bits 4..6 = v (bit 0 kept 0: the stock boot loader's erase
# flag) and byte 7 bit 3 = e (build_mono.py VE / enc / dec; the PLAYHEAD player copy's bit, PLAYER_COPY = False)
MC6 = int(os.environ.get('TW_MC', '0'), 0)
_VE = {7: (2, 0), 1: (4, 0), 9: (5, 0), 3: (6, 0), 2: (7, 0), 4: (2, 1), 5: (3, 1), 6: (4, 1), 8: (5, 1),
       10: (6, 1), 11: (7, 1)}         # DISCO, VERIDIS QUO (T6-17); (3, 0) unassigned -> 7


def _mono_dec(b6, b7):
    ve = ((b6 >> 4) & 7, (b7 >> 3) & 1)
    return next((k for k, x in _VE.items() if x == ve), 7)


def _mono_enc(k):                       # -> (byte 6 bits, byte 7 bits)
    v, e = _VE.get(k, _VE[7])
    return v << 4, e << 3


# Stage 4's PLAYHEAD bit (byte 7 bit 3): build_wcp.py PLAYER_COPY = False, so its packer leaves the record alone (the bit
# is MONO's when TW_MC is set; otherwise it keeps the input's value), and PLAYER_COPY = True copies WS4 (set from the
# same bit below): compared in every case.
EXTMASK7 = 0
hit = []
cpu.stubs[REC_PACK_CONT] = lambda c: (hit.append(1), setattr(c, 'r', [*c.r[:15], c.r[15] + 20]))
for idx in (0, 1):
    for en in (0, 1):
        for al in (0, 1, 2):                                   # HOT CUE AUTO LOAD: bits 4..5 (0 rekordbox / 1 ON / 2 OFF)
            for (b6, b7), b5 in zip(((0x22, 0x00), (0xa2, 0xfc), (0x7f, 0x03), (0xff, 0x01), (0x00, 0x02), (0x80, 0xff)),
                                    (0x84, 0xa4, 0x0c, 0xbc, 0x34, 0x9c)):
                cpu.wb(PMS, (b7 >> 2) & 1); cpu.wb(PMS + 1, 0xa5)
                cpu.poke32(QV3, (b5 >> 3) & 3)
                if BP_VAR:
                    cpu.poke32(BP_VAR, (b5 >> 5) & 1)
                cpu.wb(WS4, 2 if b7 & 8 else 1)
                cpu.poke32(BV5, (b7 >> 4) & 7)
                if BJR_VAR:
                    cpu.poke32(BJR_VAR, b7 >> 7)
                if GATE_VAR:
                    cpu.poke32(GATE_VAR, b5 >> 7)
                if MC6:
                    cpu.wb(MC6, _mono_dec(b6, b7))
                cpu.poke32(ST, en); cpu.poke32(ST + 0x30, al); cpu.poke32(REC_IDX, idx)
                cur = REC_BUF + idx * 40; other = REC_BUF + (1 - idx) * 40
                for i, b in enumerate((0x79, 0x01, 0x3f, 0x40, 0x95, b5, b6, b7)):
                    cpu.wb(cur + i, b); cpu.wb(other + i, b)
                hit.clear(); cpu.r[15] = 0x0fff0000
                cpu.call(wp, (1, 1))
                got = [cpu.rb(cur + i) for i in range(8)]
                want6 = (b6 & 0x7f) | (0x80 if en else 0)
                want7 = (b7 & 0xfc) | al
                if MC6:
                    m6, m7 = _mono_enc(_mono_dec(b6, b7))
                    want6 = (want6 & ~0x71) | m6
                    want7 = (want7 & ~0x08) | m7
                oth = [cpu.rb(other + i) for i in range(8)]
                same = (got[:5] == [0x79, 0x01, 0x3f, 0x40, 0x95] and (got[5] & ~EXTMASK5) == (b5 & ~EXTMASK5)
                        and (got[7] & ~EXTMASK7) == (want7 & ~EXTMASK7)
                        and (got[6] & ~EXTMASK6) == (want6 & ~EXTMASK6)
                        and oth[6] == b6 and oth[7] == b7 and hit == [1])
                chk(same, f"buffer {idx}, colour {en}, auto load {al}, byte 5 {b5:#04x} -> {got[5]:#04x}, byte 6 {b6:#04x} -> {got[6]:#04x}, byte 7 {b7:#04x} -> {got[7]:#04x}; other bytes and the previous buffer untouched")

print("settings record reader hook (w_unpack)")
cpu = mk(0)
wu = struct.unpack_from('<I', APP, REC_UNPACK + 8 - B)[0]
where = []
cpu.stubs[REC_UNPACK_CONT] = lambda c: (where.append(('cont', c.r[13])), setattr(c, 'r', [*c.r[:15], c.r[15] + 12]))
cpu.stubs[REC_UNPACK_SKIP] = lambda c: (where.append(('skip', c.r[13])), setattr(c, 'r', [*c.r[:15], c.r[15] + 12]))
REC = 0x0cb30000
for (byte6, byte7), want in (((0x22, 0x00), 0), ((0xa2, 0x01), 1), ((0x80, 0x02), 1), ((0x7f, 0x03), 0), ((0xff, 0xfd), 1), ((0x22, 0xfe), 0)):
    for r5, kind in ((1, 'cont'), (0, 'skip')):
        for i, b in enumerate((0x79, 0x01, 0x3f, 0x40, 0x95, 0x84, byte6, byte7)): cpu.wb(REC + i, b)
        cpu.poke32(ST, 1 - want); cpu.poke32(ST + 0x30, 3); where.clear(); cpu.r[15] = 0x0fff0000
        cpu.call(wu, (REC, r5))
        want_al = byte7 & 3
        if want_al == 3: want_al = 0
        chk(u32(cpu, ST) == want and u32(cpu, ST + 0x30) == want_al and where == [(kind, REC)],
            f"byte 6 = {byte6:#04x}, r5 = {r5}: colour {want}, auto load {want_al}, continues at the {kind} address, r13 = record")

print("HOT CUE AUTO LOAD at track load (w_autold in the deck load handler, the MK2's track-info override)")
LOAD_FLAG, LOAD_FLAG_CONT, DESC, MSG = 0x08d31daa, 0x08d31db4, 0x0b6c41e4, 0x0cb40000
chk(struct.unpack_from('<HHH', APP, LOAD_FLAG - B) == (0xd001, 0x402b, 0x0009), "load handler flag store -> w_autold")
wa = struct.unpack_from('<I', APP, LOAD_FLAG + 6 - B)[0]
# descriptor +0 as the handler stored it before the flag: 0x00010300 = rekordbox track (byte +2 = 1), 0x00020300 = a plain
# file (folder browse); any type other than 1 has no flag of its own -> rekordbox SETTING auto-loads (MK2)
for opt, name in ((0, 'rekordbox SETTING'), (1, 'ON'), (2, 'OFF')):
    for flag in (0, 1):
        for d0, tname in ((0x00010300, 'rekordbox'), (0x00020300, 'file'), (0x00050300, 'type 5'), (0xff01ffff, 'rekordbox, other bytes set')):
            cpu = mk(0)
            cpu.poke32(ST + 0x30, opt); cpu.poke32(MSG + 0x54, flag); cpu.poke32(DESC + 0x3c, 0x5a5a5a5a); cpu.poke32(DESC, d0)
            seen = {}
            cpu.stubs[LOAD_FLAG_CONT] = lambda c: seen.update(r0=c.r[0], r1=c.r[1], r14=c.r[14])
            cpu.r[1], cpu.r[14], cpu.r[15] = DESC, MSG, 0x0fff0000
            cpu.call(wa)
            rb = (d0 >> 16) & 0xff == 1
            want = (flag if rb else 1) if opt == 0 else (1 if opt == 1 else 0)
            chk(u32(cpu, DESC + 0x3c) == 0x5a5a5a00 | want and u32(cpu, DESC) == d0 and seen == dict(r0=88, r1=DESC, r14=MSG),
                f"option {name}, track flag {flag}, {tname} track: descriptor byte {u32(cpu, DESC + 0x3c) & 0xff} want {want}, "
                f"back at {LOAD_FLAG_CONT:#x} with r0 = 88 ({seen})")

print("FAILED" if fails else "all hotcue tests passed")
sys.exit(1 if fails else 0)
