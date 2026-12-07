"""Unit-test the MK2 SYSTEM FONT stage (build_font.py) on the SH-4 interpreter.

  * patches: the format-3 record's metrics / glyph pointers, font 9 = the MK2's font 0, the 14 Latin / Cyrillic language
    sets on font 9 with the MK2's 27 px anti-aliased descriptor, the pixel-writer getter literal; nothing else of the
    700's font tables changed; the appended MK2 data equals the MK2 app's
  * glyph handler: other slots go to the 700's handler untouched; slot 9 copies the MK2's glyph (Latin tables, ASCII from
    the English table, the blanks) with the MK2's metrics; the browse labels' brackets (KS a1bc / a1bd, 0xfffa / 0xfffb)
    are the MK2's 【 】 (its Korean font 3); every other two-byte code (GB, KS X 1001, the Japanese charsets) comes from the 700's handler
    (slot 0, anti-alias flag cleared during the call and restored), widened to 2 bits
  * metrics handler: the same widths and heights; the rest to the 700's handler (slot 0)
  * getter / writer: 2-bit strings on 16-bit surfaces get the anti-aliasing writer: levels 1 / 2 of an opaque colour in
    the MK2's gradient table write the MK2's fixed colour (by the background's half), other colours call the stock
    writer with the alpha scaled per level (dark / light text); level 3 unchanged, level 0 nothing; everything else the
    stock getter
  * main title bar 30 rows at y 73: the main title boxes' clip (the 30-row bar) as every other bar box; column 2 of the
    bar-image table -> the stage's ids, the rest stock; every colour row's 688 x 30 bar through mb_lookup (rows 0, 1, 2, 2,
    2, 2, 3..26, cache written back, cached id); other ids passed on untouched; the slot inside the stock main bars'
    unchanged pixels; the icons
  * the other bars (OPTION B): the bar boxes' 30-row clip at y 73 and string 3 px up; the list / right-hand
    panels' records, descriptors, every node and the two cursor y tables against the stock tables (computed here); the
    list bar ids and 0x3c2 through the lookup (688 x 30 / 360 x 246, rows 0, 1, 2, 2, 2, 2, 3..; slots, write-back, cache)
  * the right-hand panel stays at y 73 on every screen (the panel draws' origin getter literal is stock)

usage: verify_font.py <patched app> <stock app> <MK2 app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

APP, STOCK, MK2 = sys.argv[1:4]
B = 0x08000000
IMG = open(APP, 'rb').read()
SIMG = open(STOCK, 'rb').read()
MIMG = open(MK2, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
L = SY['labels']
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
su32 = lambda a: struct.unpack_from('<I', SIMG, a - B)[0]
DM = 0x13bc6bc8 - 0x095f0a40
FMT3_REC, FONT_TAB, DESC = 0x0807b444, 0x08e60698, 0x08e60710
SLOTS, SLOT = SY['SLOTS'], SY['SLOT']
FONT, TABS, EXPT = SY['FONT'], SY['TABS'], SY['EXPT']
MK2_TABS = MIMG[0x13ba0560 - DM - B:0x13ba0560 - DM - B + 0x2800]
MK2_F0 = MIMG[0x0961232c - B:0x0961232c - B + 0x1378e]

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}
SP = 0x0fff0000
BUF, GOBJ, OUT = 0x0ff00000, 0x0ff10000, 0x0ff10100


def cpu():
    c = CPU(bytearray(IMG))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = SP
    c.poke32(SLOTS + 0xc * SLOT, 0x00010000)            # slot 9 open (+2 = 1)
    c.poke32(SLOTS, 0x00010000)
    return c


def kept(c):
    return all(c.r[i] == v for i, v in SENT.items())


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def memcpy_stub(log):
    def f(c):
        dst, src, n = c.r[4], c.r[5], c.r[6]
        log.append((src, n))
        for i in range(n):
            c.wb(dst + i, c.rb(src + i))
        c.r[0] = dst
    return f


def mk2_entry(cs, code):
    return struct.unpack_from('<II', MK2_TABS, 0x800 * (cs - 4) + 8 * code)


def fake_700(cc):                      # a 1-bit 24 x 24 glyph, 3 bytes per row, as the 700's handler writes it
    for i in range(72):
        cc.wb(BUF + i, (i * 37 + 11) & 0xff)
    for k, v in enumerate([0x18, 0x18, 0x18, 0x18, 0, 0, 0, 0]):
        cc.poke32(OUT + 4 * k, v)
    cc.poke32(GOBJ + 8, 0); cc.poke32(GOBJ + 12, 0)
    cc.poke32(GOBJ + 16, 0x18); cc.poke32(GOBJ + 20, 0x18); cc.poke32(GOBJ + 24, 3)


def glyph(code, cs, slot=SLOT, aa=1, stock=fake_700):
    """Run fg_glyph; returns (ret, cpu, memcpy log, stock-call log)."""
    c = cpu()
    c.poke32(GOBJ, BUF); c.poke32(GOBJ + 0x1c, aa)
    for k in range(1, 7):
        c.poke32(GOBJ + 4 * k, 0xdead0000 + k)
    c.r[15] = SP - 8
    c.poke32(SP - 8, code); c.poke32(SP - 4, 0x0e700000 | cs)    # charset: a byte argument, garbage above
    log, calls = [], []
    stub(c, SY['MEMCPY'], memcpy_stub(log))

    def stock_glyph(cc):
        calls.append(dict(slot=cc.r[4], gobj=cc.r[6], out=cc.r[7], code=cc.peek32(cc.r[15]), cs=cc.rb(cc.r[15] + 4),
                          aa=cc.peek32(GOBJ + 0x1c)))
        if stock:
            stock(cc)
        cc.r[0] = 0
    stub(c, SY['FMT3_GLYPH'], stock_glyph)
    ret = c.call(L['fg_glyph'], (slot, 0x5555, GOBJ, OUT))
    return ret, c, log, calls


def outs(c):
    return [c.peek32(OUT + 4 * k) for k in range(8)], [c.peek32(GOBJ + 4 * k) for k in range(2, 7)]


def buf(c, n):
    return bytes(c.rb(BUF + i) for i in range(n))


print("patches")
check(u32(FMT3_REC + 16) == L['fg_metrics'] and u32(FMT3_REC + 20) == L['fg_glyph'], "format-3 record -> fg_metrics / fg_glyph")
check([u32(FMT3_REC + 4 * k) for k in (0, 1, 2, 3, 6)] == [su32(FMT3_REC + 4 * k) for k in (0, 1, 2, 3, 6)], "rest of the record")
check(struct.unpack_from('<III', IMG, FONT_TAB - B + 12 * SLOT) == (FONT, 0x1378e, 3), "font 9 = MK2 font 0")
check(IMG[FONT_TAB - B:FONT_TAB - B + 12 * SLOT] == SIMG[FONT_TAB - B:FONT_TAB - B + 12 * SLOT], "fonts 0..8 unchanged")
lat = []
for s in range(18):
    d, sd = IMG[DESC - B + 16 * s:][:16], SIMG[DESC - B + 16 * s:][:16]
    if sd[5] in (4, 6):
        lat.append(s)
        want = bytes([0x1b, 0x1b]) + sd[2:6] + b'\x01' + sd[7:12] + struct.pack('<I', SLOT)
        check(d == want, f"set {s}: {d.hex()}")
    else:
        check(d == sd, f"set {s} (CJK) unchanged")
check(lat == SY['LATIN'] and len(lat) == 14, f"Latin sets {lat}")
check(u32(0x08c2f92c) == L['fg_getter'] and u32(0x08c2f8fc) == SY['WRITER16'], "getter literal -> fg_getter, stock writer literal kept")
check(IMG[FONT - B:FONT - B + 0x1378e] == MK2_F0 and IMG[TABS - B:TABS - B + 0x2800] == MK2_TABS, "appended MK2 font 0, tables")
check(SY['AREA_END'] - SY['AREA'] <= 0x17000 and not any(k in SY for k in ('FONT5', 'FONT3', 'SPEC')),
      f"the area holds the code, the MK2 Latin font and its tables only ({SY['AREA_END'] - SY['AREA']:#x} bytes): no GB / "
      f"KS symbol fonts, no special glyphs")
check(all(u32(a) == L['fg_draw'] for a in SY['DRAW_LITS']) and
      [a for a in range(B, B + len(SIMG) - 3, 4) if su32(a) == SY['DRAW']] == SY['DRAW_LITS'], "all 11 draw-string references -> fg_draw")
check(IMG[0x08c2f68c - B:0x08c2f6b8 - B] == SIMG[0x08c2f68c - B:0x08c2f6b8 - B] and
      IMG[0x08c2841c - B:0x08c287e4 - B] == SIMG[0x08c2841c - B:0x08c287e4 - B], "700 handlers / getter code untouched")

print("glyph handler")
ret, c, log, calls = glyph(0x41, 4, slot=3)
check(calls and calls[0]['slot'] == 3 and calls[0]['code'] == 0x41 and calls[0]['cs'] == 4 and not log and kept(c), "other slot -> 700 handler")
c = cpu(); c.poke32(SLOTS + 0xc * SLOT, 0); c.r[15] = SP - 8; c.poke32(SP - 8, 0x41); c.poke32(SP - 4, 4)
check(c.call(L['fg_glyph'], (SLOT, 0, GOBJ, OUT)) == 1, "slot 9 closed -> 1")
for cs in (4, 5, 6, 7, 8):
    for code in (0x20, 0x41, 0x61, 0x7e, 0xa0, 0xc0, 0xe9, 0xff):
        w, off = mk2_entry(cs if code >= 0x80 else 4, code)
        ret, c, log, calls = glyph(code, cs)
        o, g = outs(c)
        check(ret == 0 and not calls and log == [(FONT + off, 0xc4)] and buf(c, 0xc4) == (MK2_F0 + bytes(0x60))[off:off + 0xc4]
              and o == [w, 27, w, 27, 0, 0, 0, 0] and g == [0, 0, w, 27, 7] and kept(c), f"cs {cs} code {code:#x}: {o} {g}")
ret, c, log, calls = glyph(0x153, 4)
check(log == [(FONT + mk2_entry(4, 0x7e)[1], 0xc4)], "cs 4 code > 0xff -> '~'")
ret, c, log, calls = glyph(0x41, 1)
check(log == [(FONT + mk2_entry(4, 0x41)[1], 0xbd)] and outs(c)[0][:2] == [15, 27], "cs 1 ASCII: 0xbd bytes")
# 【 】: the MK2's Korean font 3 glyphs KS a1bc / a1bd (index 27 / 28, 0x8a bytes, 22 x 23, 6 bytes per row), stored with a blank
# top row (24 rows, 144 bytes), as the MK2 draws them (its handler FUN_09355d4a case 0xf), read here from the MK2 app
F3 = struct.unpack_from('<III', MIMG, 0x095f0a40 + 12 * 3 - B)
F2 = struct.unpack_from('<III', MIMG, 0x095f0a40 + 12 * 2 - B)
MK2_BRK = [bytes(6) + MIMG[F3[0] + k * 0x8a - B:F3[0] + (k + 1) * 0x8a - B] for k in (27, 28, 56, 57)]   # 【 】 ☆ ★
check(all(MIMG[F2[0] + k * 0x8a - B:F2[0] + (k + 1) * 0x8a - B] == MK2_BRK[2 + i][6:] for i, k in enumerate((88, 89))),
      "the MK2's JIS font 2 stars (2179 / 217a) are its Korean font 3's (a1d9 / a1da) byte for byte")
SPECIAL = (0xa1bc, 0xa1bd, 0xa1d9, 0xa1da)                   # KS X 1001: the brackets, the rating stars
BW, BH, BRKT = 22, 24, SY['BRKT']
check(SY['BRK_W'] == BW and SY['BRK_H'] == BH and SY['BRK_ROW'] == 6 and
      IMG[BRKT - B:BRKT - B + 576] == b''.join(MK2_BRK) and all(any(g[6:]) for g in MK2_BRK) and SY['STAR_KS'] == 0xa1d9 and
      SY['STAR_JIS'] == 0x2179, "the MK2's 【 】 ☆ ★ glyphs appended (blank top row)")
# the TRACK FILTER's rating stars: the 700 hands ☆ / ★ to the font as JIS 2179 / 217a with charset 0xd (traced); the
# MK2's font 2 glyphs; the codes round them and charset 0xc stay the 700's
for cs in (2, 0xd):
    for code in (0x2178, 0x2179, 0x217a, 0x217b, 0x3021):
        ret, c, log, calls = glyph(code, cs)
        o, g = outs(c)
        if code in (0x2179, 0x217a):
            k = 2 + code - 0x2179
            ok = (ret == 0 and not calls and log == [(BRKT + 144 * k, 144)] and buf(c, 144) == MK2_BRK[k] and
                  o[:2] == [BW, BH] and g[2:] == [BW, BH, 6])
        else:
            ok = ret == 0 and len(calls) == 1 and calls[0]['slot'] == 0 and calls[0]['code'] == code and not log
        check(ok, f"JIS cs {cs:#x} {code:#x}: {log} {calls}")
ret, c, log, calls = glyph(0x2179, 0xc)
check(ret == 0 and len(calls) == 1 and not log, "cs 0xc 0x2179: the 700's")
for code, w, src, n, rb in ((0xfffa, BW, BRKT, 144, 6), (0xfffb, BW, BRKT + 144, 144, 6),
                            (0x152, 17, 0, 0, 0), (0x153, 14, 0, 0, 0), (0x41, 15, FONT + mk2_entry(4, 0x41)[1], 0xc4, 7)):
    ret, c, log, calls = glyph(code, 0)
    o, g = outs(c)
    h = BH if code in (0xfffa, 0xfffb) else 27
    check(ret == 0 and log == [(src, n)] and o[:2] == [w, h] and g[2:] == [w, h, rb], f"cs 0 code {code:#x}: {log} {o} {g}")
nk = set()
for cs in (1, 0xe, 0xf):                                    # GB (1 / 0xe) and KS X 1001 (0xf): the 700's glyphs, but 【 】
    for code in list(range(0xa140, 0xaa00, 7)) + [0xa1bc, 0xa1bd, 0xa1be, 0xa1bf, 0xa1d8, 0xa1d9, 0xa1da, 0xa1db, 0xa960, 0xa842, 0xb0a1, 0x8140, 0xaa40,
                                                0xfefe, 0xfffa, 0xfffb, 0x81308130, 0x80, 0xff, 0x100]:
        ret, c, log, calls = glyph(code, cs)
        o, g = outs(c)
        if cs == 0xf and code in SPECIAL:
            k = SPECIAL.index(code)
            nk.add(code)
            ok = (ret == 0 and not calls and log == [(BRKT + 144 * k, 144)] and buf(c, 144) == MK2_BRK[k] and
                  o[:2] == [BW, BH] and g[2:] == [BW, BH, 6])
        else:
            ok = ret == 0 and len(calls) == 1 and calls[0]['slot'] == 0 and calls[0]['code'] == code and not log
        check(ok, f"cs {cs:#x} {code:#x}: {log} {calls}")
check(nk == set(SPECIAL), "【 】 ☆ ★ (charset 0xf, KS a1bc / a1bd / a1d9 / a1da: the browse labels' brackets, the TRACK FILTER's stars) -> the MK2's")

def widen(b):
    return bytes(sum(3 << (2 * (7 - k)) for k in range(8) if v >> (7 - k) & 1).to_bytes(2, 'big')[i] for v in b for i in (0, 1))


src1 = bytes((i * 37 + 11) & 0xff for i in range(72))
for code, cs in ((0xb0a1, 1), (0x88a0, 2), (0x3021, 0xd), (0xb0a1, 0xf), (0xb1, 0xc)):
    ret, c, log, calls = glyph(code, cs, aa=1, stock=fake_700)
    o, g = outs(c)
    check(ret == 0 and len(calls) == 1 and calls[0] == dict(slot=0, gobj=GOBJ, out=OUT, code=code, cs=cs, aa=0) and
          c.peek32(GOBJ + 0x1c) == 1 and buf(c, 144) == widen(src1) and g == [0, 0, 0x18, 0x18, 6] and o[:4] == [0x18] * 4
          and not log and kept(c), f"700 glyph {code:#x} cs {cs}: {calls} {g}")

print("metrics handler")


def metrics(code, cs, slot=SLOT):
    c = cpu()
    c.r[15] = SP - 8
    c.poke32(SP - 8, code); c.poke32(SP - 4, 0x0e700000 | cs)
    calls = []
    stub(c, SY['FMT3_METRICS'], lambda cc: (calls.append((cc.r[4], cc.r[6], cc.peek32(cc.r[15]), cc.rb(cc.r[15] + 4))), setattr(cc, 'r', cc.r)))
    for k in range(8):
        c.poke32(OUT + 4 * k, 0xdead)
    ret = c.call(L['fg_metrics'], (slot, 0x5555, OUT, 0x7777))
    return ret, [c.peek32(OUT + 4 * k) for k in range(8)], calls, c


ret, o, calls, c = metrics(0x41, 4, slot=2)
check(calls == [(2, OUT, 0x41, 4)], "other slot -> 700 metrics")
for cs, code in ((4, 0x41), (6, 0xc0), (5, 0x61), (1, 0x7a)):
    w = mk2_entry(cs if code >= 0x80 else 4, code)[0]
    ret, o, calls, c = metrics(code, cs)
    check(ret == 0 and o == [w, 27, w, 27, 0, 0, 0, 0] and not calls and kept(c), f"metrics cs {cs} {code:#x}: {o}")
for code, w, h in ((0xfffb, BW, BH), (0x152, 17, 27), (0x153, 14, 27)):
    check(metrics(code, 0)[1][:2] == [w, h], f"metrics {code:#x}")
check(all(metrics(c_, 0xd)[1][:2] == [BW, BH] for c_ in (0x2179, 0x217a)) and metrics(0x2179, 0xc)[2] == [(0, OUT, 0x2179, 0xc)] and
      metrics(0x217b, 0xd)[2] == [(0, OUT, 0x217b, 0xd)], "metrics of the JIS stars: the MK2's (22 x 24); round them the 700's")
check(all(metrics(c_, 0xf)[1][:2] == [BW, BH] for c_ in SPECIAL) and metrics(0xa1d8, 0xf)[1][:2] != [BW, BH] and
      metrics(0xfffa, 0)[1][:2] == [BW, BH], "metrics of the brackets: the MK2's 【 】 (22 x 24)")
for code, cs in ((0xa1be, 1), (0xa1a2, 0xf), (0xa4a2, 0xf), (0xb0a1, 0xf)):
    check(metrics(code, cs)[2] == [(0, OUT, code, cs)], f"metrics GB / KS {code:#x} cs {cs:#x} -> 700 (slot 0)")
ret, o, calls, c = metrics(0xb0a1, 1)
check(calls == [(0, OUT, 0xb0a1, 1)], f"metrics hanzi -> 700 (slot 0) {calls}")
check(metrics(0x41, 17)[0] == 1, "charset > 0x10 -> 1")

print("pixel writer")
for r5, r6, mine in ((1, 9, True), (0, 9, False), (1, 2, False), (1, 3, False), (2, 9, False)):
    c = cpu(); got = []
    stub(c, 0x08c2f68c, lambda cc: (got.append((cc.r[5], cc.r[6])), setattr(cc, 'r', cc.r[:0] + [0x1234] + cc.r[1:])))
    ret = c.call(L['fg_getter'], (0, r5, r6, 0))
    check((ret == L['fg_aa'] and not got) if mine else (got == [(r5, r6)] and ret == 0x1234), f"getter r5 {r5} r6 {r6}: {ret:#x} {got}")
GRAD = [struct.unpack_from('<8I', MIMG, 0x13ba3094 - DM - B + 32 * r) for r in range(SY['GRAD_ROWS'])]
check(IMG[SY['GRAD'] - B:SY['GRAD'] - B + 32 * len(GRAD)] == MIMG[0x13ba3094 - DM - B:0x13ba3094 - DM - B + 32 * len(GRAD)]
      and len(GRAD) == 24 and SY['BASE_ROWS'] == 12, "appended MK2 gradient table (24 rows x 8 colours, text colours in 0..11)")
BASE = GRAD[:SY['BASE_ROWS']]
rgb565 = lambda c: (c >> 19 & 31) << 11 | (c >> 10 & 63) << 5 | (c >> 3 & 31)


GREY_ROWS = [k for k, row in enumerate(BASE) if row[3] != row[7] and
             max(abs((row[3] >> s_ & 255) - (row[7] >> s_ & 255)) for s_ in (0, 8, 16)) <= 0x30]
check(GREY_ROWS == [1] and SY['REMAP'] == [0x808080, 0x9c9a9c], f"the near-identical-halves rows: {GREY_ROWS} (the MK2's grey)")


lum = lambda c: 2 * (c >> 16 & 255) + 5 * (c >> 8 & 255) + (c & 255)
chans = lambda c: [c >> s_ & 255 for s_ in (16, 8, 0)]


def tint_boxes(GRAD):
    """the tinted grey rows 13..20 (grey on the MK2's eight coloured header bars): each one's box of background colours,
    +-0x30 round the bar colour its step 1 predicts (2 x step 1 - grey), neighbours split halfway on the channel that tells
    them apart (as the font stage builds its table)"""
    rows = list(range(13, 21))
    ref = {k: tuple(min(255, max(0, 2 * c_ - 0x80)) for c_ in chans(GRAD[k][1])) for k in rows}
    box = {k: [[max(0, v - 0x30), min(255, v + 0x30)] for v in ref[k]] for k in rows}
    meet = lambda a_, b_: all(box[a_][c_][0] <= box[b_][c_][1] and box[b_][c_][0] <= box[a_][c_][1] for c_ in range(3))
    for a_ in rows:
        for b_ in rows:
            if a_ < b_ and meet(a_, b_):
                c_ = max(range(3), key=lambda i_: abs(ref[a_][i_] - ref[b_][i_]))
                lo, hi = sorted((a_, b_), key=lambda k: ref[k][c_])
                mid = (ref[lo][c_] + ref[hi][c_]) // 2
                box[lo][c_][1] = min(box[lo][c_][1], mid)
                box[hi][c_][0] = max(box[hi][c_][0], mid + 1)
    return [(k, box[k]) for k in rows]


TINT_BOX0 = tint_boxes(GRAD)


def img_colours(app, d, iid, rows=None):
    """an RGB565 image's colours as the writer reads them (R5 << 3, G6 << 2, B5 << 3), the key left out"""
    r_ = d + iid * 44 - B
    w_, h_ = struct.unpack_from('<HH', app, r_ + 4)
    px = struct.unpack_from(f'<{w_ * h_}H', app, d + struct.unpack_from('<I', app, r_ + 32)[0] - B)
    return {((v >> 11) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for y in (rows if rows is not None else range(h_))
            for v in px[y * w_:(y + 1) * w_]} - {(248, 0, 248)}


# the 700's default navy title bar (image 0x328 and the title strip of the list backgrounds
# 0x34f..0x357, read from the STOCK app) must get none of the bar rows 13..20, and its navy colours the MK2's row 21 (its
# grey on its default bar: rims 393839 / 4a555a in MK2 captures); the strip's neutral greys no row (row 1). The
# blue row 19's box is kept to its bars' G (16..32: the 700's blue bars 0x32a / 0x3e2 / 0x3eb and the MK2's 0x62e), the
# aqua row 18's to its bars' R (0..8: 0x329 / 0x3e1 / 0x3ea, MK2 0x62d); every other box as before; row 21's box (the
# navy colours' hull) comes last, the table being read first match first.
STRIP = img_colours(SIMG, 0x08100000, 0x328)
for _i in range(0x34f, 0x358):
    STRIP |= img_colours(SIMG, 0x08100000, _i, range(27))
NAVY = {c_ for c_ in STRIP if max(c_) - min(c_) > 0x18}
GREYS = STRIP - NAVY
BARS7 = {k: set().union(*(img_colours(SIMG, 0x08100000, s0 + j) for s0 in (0x329, 0x3e1, 0x3ea)))
         for j, k in enumerate((18, 19, None, 17, 15, 13, 20, 14, 16)) if k}
MK2BARS = {k: img_colours(MIMG, 0x08120000, iid) for iid, k in zip(range(0x62d, 0x636), (18, 19, None, 17, 15, 13, 20, 14, 16)) if k}
TINT_BOX = [(k, [list(c_) for c_ in bx]) for k, bx in TINT_BOX0]
for k, bx in TINT_BOX:
    own = BARS7[k] | MK2BARS[k]
    if k == 18:
        bx[0] = [bx[0][0], min(bx[0][1], max(c_[0] for c_ in own))]
    if k == 19:
        bx[1] = [max(bx[1][0], min(c_[1] for c_ in own)), min(bx[1][1], max(c_[1] for c_ in own))]
NAVY_HULL = [[min(c_[i_] for c_ in NAVY), max(c_[i_] for c_ in NAVY)] for i_ in range(3)]
TINT_BOX.append((21, NAVY_HULL))
check(dict(TINT_BOX)[18][0] == [0, 8] and dict(TINT_BOX)[19][1] == [16, 32] and len(NAVY) == 20 and len(GREYS) == 13 and
      all(max(c_) - min(c_) <= 0x10 for c_ in GREYS) and NAVY_HULL == [[8, 24], [28, 56], [56, 104]],
      f"model: aqua row 18 R 0..8, blue row 19 G 16..32 ({dict(TINT_BOX)[18]}, {dict(TINT_BOX)[19]}), navy row 21 {NAVY_HULL}")
check(GRAD[21][1:4] == (0x383b3d, 0x4f575c, 0x808080) and rgb565(GRAD[21][1]) == 0x39c7 and rgb565(GRAD[21][2]) == 0x4aab,
      "MK2 row 21 = grey on its default navy bar: rims 393839 / 4a555a in RGB565 (the t3vis MK2 captures' LINK INFO title)")


def mk2_tone(colour, bg, level):
    """what the MK2 writes: the row whose full colour is the text colour, the half of the background (else the other); a
    grey row (its halves near-identical: row 1) found in the other half is drawn with the background's half. Where that
    half's faint step is not between its full colour and the background (a halo), a half of rows 12..23 whose full colour
    is the text colour within 0x10 (neutral, not empty) and whose faint step is between its own full colour and the
    background, for all three levels (black on the MY SETTINGS bar -> row 12, grey on the UTILITY value cell -> row 23)"""
    key = (colour & 0xff) << 16 | (colour & 0xff00) | (colour >> 16 & 0xff)
    if bg == 0xf81f:                                   # the marquee buffer's key: the cursor row it lands on
        bg = 0xef5d
    r, g, b = bg >> 11 & 31, bg >> 5 & 63, bg & 31
    lbg = 16 * r + 20 * g + 8 * b
    half = 3 if lbg < 1024 else 7
    if key & 0xf8fcf8 == 0x009400 and half == 7:       # the 700's playing green on light (any word of its RGB565
        key = 0x008200                                 # value 04a0, as the GUI passes 009400): the MK2's row 2 light
    between = lambda lf, lt: lt <= lf <= lbg or lbg <= lf <= lt
    kc = key
    for h in (half, half ^ 4):
        for k, row in enumerate(BASE):
            if row[h] == key:
                if h != half and k in GREY_ROWS:
                    h = half
                if key == 0x808080 and h == 3:                 # grey on a coloured header bar: the MK2's tinted row for it
                    bg8 = (r << 3, g << 2, b << 3)
                    for k2, bx in TINT_BOX:
                        if all(bx[c_][0] <= bg8[c_] <= bx[c_][1] for c_ in range(3)):
                            return rgb565(GRAD[k2][level])
                if not between(lum(row[h - 2]), lum(row[h])):
                    for e, h2 in ((e, h2) for e in GRAD[len(BASE):] for h2 in (3, 7)):
                        if any(e[h2 - j] for j in range(3)) and max(abs(a_ - b_) for a_, b_ in zip(chans(e[h2]), chans(kc))) <= 0x10 \
                                and all(max(chans(e[h2 - j])) - min(chans(e[h2 - j])) <= 0x18 for j in range(3)) \
                                and between(lum(e[h2 - 2]), lum(e[h2])):
                            return rgb565(e[h2 - 3 + level])
                return rgb565(row[h - 3 + level])
    return None


for colour, bg in ((0xffffffff, 0x0000), (0xffffffff, 0x2104), (0xffffffff, 0xffff), (0xffffffff, 0x0a73),
                   (0xffffffff, 0x9402), (0xffffffff, 0x7b81), (0xffffffff, 0x0350), (0xff000000, 0x9402),
                   (0xff000000, 0xf79e), (0xff000000, 0xef5d), (0xff000000, 0x0000), (0xff0000ff, 0x0000),
                   (0xff0000ff, 0xffff), (0xff00ff00, 0x0000), (0xff00e300, 0xffff)):
    for level in (1, 2):
        c = cpu(); got = []
        stub(c, SY['WRITER16'], lambda cc: got.append(cc.r[4]))
        c.r[15] = SP - 4; c.poke32(SP - 4, colour)
        c.wb(0x0abc0000, bg & 0xff); c.wb(0x0abc0001, bg >> 8)
        ret = c.call(L['fg_aa'], (0x100 | level, 0x0abc0000, 0, 0))
        want = mk2_tone(colour, bg, level)
        px = c.rb(0x0abc0000) | c.rb(0x0abc0001) << 8
        check(want is not None and ret == 1 and not got and px == want and kept(c) and c.r[15] == SP - 4,
              f"writer colour {colour:#010x} on {bg:#06x} level {level}: the MK2's {want and hex(want)}, got {px:#06x} {got}")
check(mk2_tone(0xffffffff, 0, 1) == rgb565(0x848684) and mk2_tone(0xff000000, 0xf79e, 2) == rgb565(0x5a595a),
      "white on dark / black on light: the MK2's (132,134,132) / (90,89,90) greys")
# the 700's grey (disabled / played text, 808080) on a light row: the MK2's row 1 light half (9c9a9c, edges c6c7ce / adaeb5),
# also the core (level 3); on a dark row its dark half (404040 / 606060, core 808080 = the stock write's)
BARS = (0x948110, 0x837508, 0x7b7108, 0x006880, 0x001c80, 0x282828, 0x007400, 0x884800, 0xa024a0, 0x600088, 0x900000, 0x887808)
for colour, bg in ((0xff808080, 0xef5d), (0xff808080, 0xffff), (0xff808080, 0xf79e), (0xff808080, 0x0000),
                   (0xff808080, 0x2104), (0xff9c9a9c, 0x0000), (0xff9c9a9c, 0xef5d)) + tuple((0xff808080, rgb565(c_)) for c_ in BARS):
    for level in (1, 2, 3):
        c = cpu(); got = []
        stub(c, SY['WRITER16'], lambda cc: got.append(cc.r[4]))
        c.r[15] = SP - 4; c.poke32(SP - 4, colour)
        c.wb(0x0abc0000, bg & 0xff); c.wb(0x0abc0001, bg >> 8)
        ret = c.call(L['fg_aa'], (0x100 | level, 0x0abc0000, 0, 0))
        want = mk2_tone(colour, bg, level)
        px = c.rb(0x0abc0000) | c.rb(0x0abc0001) << 8
        check(want is not None and ret == 1 and not got and px == want and kept(c) and c.r[15] == SP - 4,
              f"grey {colour:#010x} on {bg:#06x} level {level}: the MK2's {want and hex(want)}, got {px:#06x} {got}")
# grey on the 700's yellow title bar (the greyed track title under the MENU list): the MK2's row 16 (7d772c / 737650 / 808080);
# on its other bars rows 13..20 by the bar's colour; on black and on the dark list rows row 1 as before
check([mk2_tone(0xff808080, rgb565(0x948110), lv) for lv in (1, 2, 3)] == [rgb565(x) for x in (0x7d772c, 0x737650, 0x808080)] and
      [mk2_tone(0xff808080, rgb565(0x7b7108), lv) for lv in (1, 2)] == [rgb565(x) for x in (0x7d772c, 0x737650)] and
      mk2_tone(0xff808080, rgb565(0x006880), 1) == rgb565(0x396f7d) and mk2_tone(0xff808080, rgb565(0x001c80), 1) == rgb565(0x2d437e) and
      mk2_tone(0xff808080, rgb565(0x282828), 1) == rgb565(0x404040) and mk2_tone(0xff808080, 0x0000, 1) == rgb565(0x404040) and
      mk2_tone(0xff808080, rgb565(0x313031), 1) == rgb565(0x404040) and mk2_tone(0xffffffff, rgb565(0x948110), 1) == rgb565(0x848684),
      "grey on the yellow bar: row 16; on the other bars their rows; on black / the list rows row 1; white on the bar: row 0")
TINT = IMG[SY['TINT'] - B:SY['TINT'] - B + 80]
check(SY['TINT_ROWS'] == list(range(13, 21)) and SY['TINT_DEF'] == [21, NAVY_HULL] and
      TINT == b''.join(bytes([bx[0][0], bx[0][1], bx[1][0], bx[1][1], bx[2][0], bx[2][1], k, 0]) for k, bx in TINT_BOX) + b'\xff' * 8 and
      not any(a_ < b_ and all(ba[c_][0] <= bb[c_][1] and bb[c_][0] <= ba[c_][1] for c_ in range(3))
              for a_, ba in TINT_BOX[:8] for b_, bb in TINT_BOX[:8]),
      "the tinted rows' table: each bar row's box of background colours (apart from one another), the row; row 21 last")
TB = [(TINT[8 * i + 6], [[TINT[8 * i], TINT[8 * i + 1]], [TINT[8 * i + 2], TINT[8 * i + 3]], [TINT[8 * i + 4], TINT[8 * i + 5]]])
      for i in range(9)]
trow = lambda boxes, c_: [k for k, bx in boxes if all(bx[i_][0] <= c_[i_] <= bx[i_][1] for i_ in range(3))][:1]   # first match
check(TINT[72:] == b'\xff' * 8 and all(trow(TB, c_) == [21] for c_ in NAVY) and all(trow(TB, c_) == [] for c_ in GREYS) and
      trow(TB, (16, 48, 96)) == [21],
      f"the built table: the 700's default navy title bar ({len(NAVY)} colours, e.g. (16,44,80) / (24,56,104)) and the MK2's "
      f"103062 -> row 21, its {len(GREYS)} neutral greys -> no row (T3vis #7: was rows 19 / 18)")
check(all(trow(TB, c_) == trow(TINT_BOX0, c_) for v in list(BARS7.values()) + list(MK2BARS.values()) for c_ in v) and
      all(trow(TB, c_) == [k] for k, v in MK2BARS.items() for c_ in v) and
      all(trow(TB, c_) == [16] for c_ in BARS7[16]) and all(trow(TB, c_) == [k] for k in (18, 19) for c_ in BARS7[k]),
      "the built table: every colour of the 700's 27 coloured bars and the MK2's 8 keeps its row (yellow 16, blue 19, aqua 18 ...)")
# the writer on the navy bar: grey's edges = row 21's (the MK2's on its default bar), on the strip's neutral greys row 1's dark
# half, on the 700's blue / aqua bars still rows 19 / 18
for bg, want in (((16, 44, 80), GRAD[21][1:3]), ((24, 56, 104), GRAD[21][1:3]), ((16, 52, 96), GRAD[21][1:3]),
                 ((8, 28, 56), GRAD[21][1:3]), ((16, 48, 96), GRAD[21][1:3]),
                 ((24, 28, 32), (0x404040, 0x606060)), ((40, 44, 48), (0x404040, 0x606060)), ((48, 48, 48), (0x404040, 0x606060)),
                 ((0, 28, 128), (GRAD[19][1], GRAD[19][2])), ((0, 104, 128), (GRAD[18][1], GRAD[18][2])),
                 ((0, 20, 96), (GRAD[19][1], GRAD[19][2])), ((0, 72, 88), (GRAD[18][1], GRAD[18][2]))):
    b565 = (bg[0] >> 3) << 11 | (bg[1] >> 2) << 5 | bg[2] >> 3
    got = []
    for level in (1, 2):
        c = cpu()
        stub(c, SY['WRITER16'], lambda cc: None)
        c.r[15] = SP - 4; c.poke32(SP - 4, 0xff808080)
        c.wb(0x0abc0000, b565 & 0xff); c.wb(0x0abc0001, b565 >> 8)
        c.call(L['fg_aa'], (0x100 | level, 0x0abc0000, 0, 0))
        got.append(c.rb(0x0abc0000) | c.rb(0x0abc0001) << 8)
    check(got == [rgb565(want[0]), rgb565(want[1])], f"grey on {bg}: edges {[hex(g) for g in got]}, want {[hex(w) for w in want]}")
check(mk2_tone(0xff808080, 0xef5d, 1) == rgb565(0xc6c7ce) and mk2_tone(0xff808080, 0xef5d, 2) == rgb565(0xadaeb5) and
      mk2_tone(0xff808080, 0xef5d, 3) == rgb565(0x9c9a9c) and mk2_tone(0xff808080, 0x0000, 2) == rgb565(0x606060),
      "the grey on light: c6c7ce / adaeb5 / 9c9a9c (the MK2's disabled PLAY MODE row); on dark: 404040 / 606060 / 808080")
for colour, bg in ((0xffffffff, 0xef5d), (0xffffffff, 0x9492), (0xff0000ff, 0xffff)):
    c = cpu(); got = []
    stub(c, SY['WRITER16'], lambda cc: (got.append(cc.r[4]), setattr(cc, 'r', cc.r[:0] + [1] + cc.r[1:])))
    c.r[15] = SP - 4; c.poke32(SP - 4, colour)
    c.wb(0x0abc0000, bg & 0xff); c.wb(0x0abc0001, bg >> 8)
    c.call(L['fg_aa'], (0x100 | 3, 0x0abc0000, 0, 0))
    check(got == [0x103], f"level 3 of a non-grey colour {colour:#010x} on {bg:#06x}: the stock write")
# halo rows: black on the 700's menu title bar (148,145,148) = 0x9492: the MK2's title row 12 (7b868c / 52595a / 080c08)
# where row 0's faint b5b6bd would be lighter than the bar; on white / light-grey rows and on dark ones row 0 as before
check(SY['HALO'] == [[0, SY['GRAD'] + 0x1c, SY['GRAD'] + 12 * 32 + 0x1c], [0x808080, SY['GRAD'] + 32 + 0x1c, SY['GRAD'] + 23 * 32 + 0xc]],
      f"halo rows: black row 0 light -> row 12 light, grey row 1 light -> row 23 {SY['HALO']}")
# the UTILITY cursor row's value cell (148,161,172) = 0x950b... measured on the MK2: a disabled value (PLAY MODE "CONTINUE"
# with a track loaded) is row 23: core 7b797b, edges 8c969c / 7b827b; the 700 drew it with row 1 light (edges lighter)
CELL = (148 >> 3) << 11 | (161 >> 2) << 5 | 172 >> 3
check([mk2_tone(0xff808080, CELL, lv) for lv in (1, 2, 3)] == [rgb565(x) for x in (0x8c969c, 0x7b827b, 0x7b797b)],
      "model: grey on the UTILITY value cell = the MK2's 8c969c / 7b827b / 7b797b (its disabled CONTINUE)")
check([mk2_tone(0xff808080, 0xef5d, lv) for lv in (1, 2, 3)] == [rgb565(x) for x in (0xc6c7ce, 0xadaeb5, 0x9c9a9c)],
      "model: grey on the light cursor row keeps row 1 light (the MK2's PLAY MODE label there)")
check([mk2_tone(0xff000000, 0x9492, lv) for lv in (1, 2, 3)] == [rgb565(x) for x in (0x7b868c, 0x52595a, 0x080c08)],
      "model: black on the title bar = the MK2's 7b868c / 52595a / 080c08 (its MY SETTINGS title)")
check(mk2_tone(0xff808080, 0x3186, 1) == rgb565(0x404040) and mk2_tone(0xff808080, 0x3186, 2) == rgb565(0x606060),
      "model: grey on (49,48,49) keeps row 1's dark half (the MK2's disabled PLAY MODE: 404040 / 606060)")
for colour, bg in ((0xff000000, 0x9492), (0xff000000, 0x8c71), (0xff000000, 0x8410), (0xff000000, 0x8430),
                   (0xff000000, 0xb5b6), (0xff000000, 0xc618), (0xff000000, 0xffff), (0xff000000, 0xf79e), (0xff000000, 0x0000),
                   (0xff000000, 0x3186), (0xff808080, 0x3186), (0xff808080, 0x9492), (0xffffffff, 0x9492),
                   (0xff808080, CELL), (0xff9c9a9c, CELL), (0xff000000, CELL), (0xff808080, 0xc618), (0xff808080, 0x8c71)):
    for level in (1, 2, 3):
        if level == 3 and colour == 0xffffffff:
            continue
        c = cpu(); got = []
        stub(c, SY['WRITER16'], lambda cc: got.append(cc.r[4]))
        c.r[15] = SP - 4; c.poke32(SP - 4, colour)
        c.wb(0x0abc0000, bg & 0xff); c.wb(0x0abc0001, bg >> 8)
        ret = c.call(L['fg_aa'], (0x100 | level, 0x0abc0000, 0, 0))
        want = mk2_tone(colour, bg, level)
        px = c.rb(0x0abc0000) | c.rb(0x0abc0001) << 8
        check(want is not None and ret == 1 and not got and px == want and kept(c) and c.r[15] == SP - 4,
              f"halo {colour:#010x} on {bg:#06x} level {level}: the MK2's {want and hex(want)}, got {px:#06x} {got}")
check(mk2_tone(0xff000000, 0x8410, 1) == rgb565(0xb5b6bd) and mk2_tone(0xff000000, 0x8c71, 1) == rgb565(0x7b868c) and
      mk2_tone(0xff000000, 0xc618, 1) == rgb565(0xb5b6bd) and mk2_tone(0xff000000, 0xffff, 3) == 0,
      "row 12 only where row 0 halos and row 12 doesn't: (132,130,132) row 0, (140,142,140) row 12, (198,195,198) row 0")
for colour, cover in ((0xff123456, SY['COVER_DARK']), (0x80ffffff, SY['COVER_LIGHT']), (0x80000000, SY['COVER_DARK']),
                      (0xffc0c0c0, SY['COVER_LIGHT'])):
    for level in range(5):
        c = cpu(); got = []
        stub(c, SY['WRITER16'], lambda cc: (got.append((cc.r[4], cc.r[5], cc.peek32(cc.r[15]))), setattr(cc, 'r', cc.r[:0] + [1] + cc.r[1:])))
        c.r[15] = SP - 4; c.poke32(SP - 4, colour)
        ret = c.call(L['fg_aa'], (0x100 | level, 0x0abc0000, 0, 0))
        a = colour >> 24
        if level == 0:
            ok = ret == 0 and not got
        elif level >= 3:
            ok = got == [(0x100 | level, 0x0abc0000, colour)]
        else:
            ok = got == [(1, 0x0abc0000, (colour & 0xffffff) | (a * cover[level - 1] >> 8) << 24)] and ret == 1
        check(ok and kept(c), f"writer colour {colour:#010x} (not in the table / translucent) level {level}: blends {got}")

# the marquee buffer (filled with the key F81F) and the 700's playing green 009500
MQK, MQR = 0xf81f, 0xef5d
check(SY['MQ_KEY'] == MQK and SY['MQ_ROW'] == MQR and SY['ALIAS'] == [[0x009400, 2, 7]] and SY['ALIAS_MASK'] == 0xf8fcf8,
      "marquee key / row, the green alias (the word the GUI passes, matched by its RGB565 value)")


def aa(colour, bg, level, ret_stock=1, patch=None):
    c = cpu(); got = []
    for a_, v_ in (patch or {}).items():                # (mutation checks: literal words of the writer changed)
        c.poke32(a_, v_)
    stub(c, SY['WRITER16'], lambda cc: (got.append((cc.r[4], cc.peek32(cc.r[15]), cc.rb(0x0abc0000) | cc.rb(0x0abc0001) << 8)),
                                        setattr(cc, 'r', cc.r[:0] + [ret_stock] + cc.r[1:])))
    c.r[15] = SP - 4; c.poke32(SP - 4, colour)
    c.wb(0x0abc0000, bg & 0xff); c.wb(0x0abc0001, bg >> 8)
    ret = c.call(L['fg_aa'], (0x100 | level, 0x0abc0000, 0, 0))
    return ret, c.rb(0x0abc0000) | c.rb(0x0abc0001) << 8, got, kept(c) and c.r[15] == SP - 4


# the word the 700's GUI passes for its playing green, seen at fg_aa (pr 0x08c324be, title marquee + artist column on the
# cursor row): {00, 94, 00, ff}; 009500 is only how its RGB565 pixel (04a0) reads back. Every opaque word of that pixel value is the alias: R 00..07, G 94..97, B 00..07.
GREEN = 0xff009400                                     # {R, G, B, A}: (0,148,0) opaque
GREEN_CLASS = [GREEN, 0xff009500, 0xff009700, 0xff079407, 0xff049604, 0xff079707]
GREEN_NOT = [0xff009300, 0xff009800, 0xff089400, 0xff009408, 0xff00a000]   # neighbours of another RGB565 value
for colour in (0xff000000, 0xffffffff, 0xff808080, 0xff9c9a9c, GREEN, 0xff009500, 0xff0000ff, 0xff123456, 0x80ffffff,
               0x80000000, 0x80009400):
    for level in (1, 2, 3):
        rk, pk, gk, okk = aa(colour, MQK, level)
        rr, pr, gr, okr = aa(colour, MQR, level)
        check(okk and okr and rk == rr and pk == pr and gk == gr,
              f"marquee: {colour:#010x} level {level} on the key F81F = on the cursor row ef5d ({pk:#06x} {gk} / {pr:#06x} {gr})")
for colour in (0xff808080, GREEN, 0xff009500):
    edges = [aa(colour, MQK, lv)[1] for lv in (1, 2, 3)]
    check(not any(e_ in (rgb565(0xbd24bd), rgb565(0x5a5d5a), rgb565(0x404040), rgb565(0x606060), MQK) for e_ in edges),
          f"marquee {colour:#010x}: no magenta / dark rims ({[hex(e_) for e_ in edges]})")
check([aa(0xff808080, MQK, lv)[1] for lv in (1, 2, 3)] == [rgb565(x) for x in (0xc6c7ce, 0xadaeb5, 0x9c9a9c)],
      "greyed title scrolling on the cursor row: row 1 light (c6c7ce / adaeb5 / 9c9a9c), the MK2's")
check([aa(0xff000000, MQK, lv)[1] for lv in (1, 2)] == [rgb565(x) for x in (0xb5b6bd, 0x5a595a)] and aa(0xff000000, MQK, 3)[1] == 0,
      "black scrolling on the cursor row: b5b6bd / 5a595a / 000000 as before (the MK2's)")
# the playing green on light rows: the MK2's row 2 light half, the MK2 capture's colours (accaac / 419d41 / 008100 there),
# for the traced word and every word of its RGB565 value
LIGHT_BGS = (MQR, 0xffff, 0xf79e, MQK, rgb565(0xdedee6))
DARK_BGS = (0x0000, 0x2104, rgb565(0x181c18), rgb565(0x313031))
ROW2 = [rgb565(x) for x in (0xadcbad, 0x429e42, 0x008200)]
check(ROW2 == [rgb565(x) for x in (0xaccaac, 0x419d41, 0x008100)] and rgb565(0x009400) == rgb565(0x009500) == 0x04a0,
      "row 2 light = the MK2 capture's accaac / 419d41 / 008100 in RGB565; 009400 / 009500 = pixel 04a0")


def green_light(colour, patch=None):
    return all([g_[1] for g_ in got] == ROW2 and all(g_[0] == 1 and not g_[2] and g_[3] for g_ in got)
               for got in ([aa(colour, bg, lv, patch=patch) for lv in (1, 2, 3)] for bg in LIGHT_BGS))


def green_dark(colour, patch=None):
    return all([g_[2] for g_ in [aa(colour, bg, lv, patch=patch) for lv in (1, 2, 3)]] ==
               [[(1, (colour & 0xffffff) | (255 * SY['COVER_DARK'][0] >> 8) << 24, bg)],
                [(1, (colour & 0xffffff) | (255 * SY['COVER_DARK'][1] >> 8) << 24, bg)],
                [(0x103, colour, bg)]] for bg in DARK_BGS)


for colour in GREEN_CLASS:
    got = [aa(colour, MQR, lv) for lv in (1, 2, 3)]
    check(green_light(colour), f"green {colour:#010x} on light rows (cursor row, white, key...): the MK2's row 2 light half "
                               f"adcbad / 429e42 / 008200 ({[hex(g_[1]) for g_ in got]})")
    # ... on dark rows as before: the blend (alpha scaled by the dark-text coverage) and the stock core, the caller's word
    check(green_dark(colour), f"green {colour:#010x} on dark rows: blend + stock core with the caller's word as before")
# other colours stay untabled (blend on light at levels 1 / 2, stock write at level 3), and a translucent green blends
for colour in GREEN_NOT + [0x80009400, 0xfe009400]:
    for bg in (MQR, 0xffff):
        got = [aa(colour, bg, lv) for lv in (1, 2, 3)]
        a_ = colour >> 24
        cov = SY['COVER_DARK'] if lum((colour & 0xff) << 16 | (colour & 0xff00) | (colour >> 16 & 0xff)) < 1024 else SY['COVER_LIGHT']
        want = [[(1, (colour & 0xffffff) | (a_ * cov[0] >> 8) << 24, bg)], [(1, (colour & 0xffffff) | (a_ * cov[1] >> 8) << 24, bg)],
                [(0x103, colour, bg)]]
        check([g_[2] for g_ in got] == want and all(g_[3] for g_ in got),
              f"not the alias: {colour:#010x} on {bg:#06x} blends / stock write as before ({[g_[2] for g_ in got]})")
# mutation checks: the green checks above catch an exact 009500 match, an exact match on the traced word,
# a dropped canonical step, and a level-3 table key that is not the alias's word
AL = {k: v for k, v in L.items() if k.startswith(('AW_al', 'AW_am', 'AW_l3', 'AW_at'))}
l3g = [a_ for k, a_ in AL.items() if k.startswith('AW_l3') and u32(a_) == 0x009400]
check(u32(AL['AW_al0']) == 0x009400 and u32(AL['AW_am']) == 0xf8fcf8 and u32(AL['AW_at0']) == 0x008200 and len(l3g) == 1,
      "writer literals: alias 009400, mask f8fcf8, row 2 light 008200, one level-3 key 009400")
l3g = l3g or [AL['AW_al0']]                            # (a missing key has failed above; the mutations still run)
for name, patch, word in (
        ("first version (exact 009500)", {AL['AW_al0']: 0x009500, AL['AW_am']: 0xffffff, l3g[0]: 0x009500}, GREEN),
        ("exact match on 009400", {AL['AW_am']: 0xffffff}, 0xff009500),
        ("no canonical step (mask 0)", {AL['AW_am']: 0}, 0xff009500),
        ("level-3 key not the alias", {l3g[0]: 0x009500}, GREEN),
        ("alias target word changed", {AL['AW_at0']: 0x008600}, GREEN)):
    check(not green_light(word, patch), f"mutation '{name}': the green check fails on it")
check(green_light(GREEN, {}) and green_light(0xff009500, {}), "mutation control: the unmutated writer passes")

# an untabled colour on the key: blended into the cursor row's colour (the stock writer sees ef5d under the pixel)
for level in (1, 2):
    r_, p_, g_, ok_ = aa(0xff123456, MQK, level)
    check(ok_ and len(g_) == 1 and g_[0][2] == MQR, f"untabled colour on the key, level {level}: blended into ef5d ({g_})")

print("draw-string clip")
DRAW, UP, DOWN = SY['DRAW'], SY['CLIP_UP'], SY['CLIP_DOWN']
FOBJ, RECT = 0x0ff20000, 0x0ff20100
# the MK2 cell is 27 rows; the 700's title / header bars: 27 rows at y 76, their text box
# y 78 h 24 (checked against the stock node tables below)
CELL27, BARY, BARH = 27, 78, 24
# (OPTION B) the bar boxes: clip = the 30-row bar at y 73 (78 - 5, 24 + 6), the string 3 px up (anchor 75)
check(SY['MK2_CELL'] == CELL27 and SY['BAR'] == [BARY, BARH, -3, 6] and SY['BAR_CLIP_DY'] == -5,
      f"clip constants {SY['MK2_CELL']} {SY['BAR']} {SY['BAR_CLIP_DY']}")
for slot, fmt, rect_y, rect_h, rect_ptr, kind in (
        (SLOT, 3, 78, 24, True, 'bar'), (SLOT, 3, 1, 24, True, 'ext'), (SLOT, 3, 109, 24, True, 'ext'),
        (SLOT, 3, 77, 24, True, 'ext'), (SLOT, 3, 79, 24, True, 'ext'), (SLOT, 3, 78, 26, True, 'ext'),
        (SLOT, 3, 78, 23, True, 'ext'), (SLOT, 3, 109, 26, True, 'ext'), (SLOT, 3, 0, 0, True, 'ext'),
        (SLOT, 3, 42, 27, True, 'mk2'), (SLOT, 3, 78, 27, True, 'mk2'), (SLOT, 3, 106, 30, True, 'mk2'),
        (SLOT, 3, 78, 200, True, 'mk2'),
        (0, 3, 78, 24, True, 'stock'), (2, 3, 78, 24, True, 'stock'), (SLOT, 4, 78, 24, True, 'stock'),
        (SLOT, 3, 78, 24, False, 'stock')):
    c = cpu(); got = []
    c.poke32(FOBJ + 0x20, slot); c.poke32(FOBJ + 0x24, fmt)
    c.poke32(RECT, 110); c.poke32(RECT + 4, rect_y); c.poke32(RECT + 8, rect_h << 16 | 518)
    args = [0x0ba39ade, 0x1000b, 0x33, 0x44, RECT if rect_ptr else 0, 0x6e, rect_y]
    c.r[15] = SP - 28
    for k, v in enumerate(args):
        c.poke32(SP - 28 + 4 * k, v)

    def stub_draw(cc):
        st = [cc.peek32(cc.r[15] + 4 * k) for k in range(7)]
        rp = st[4]
        got.append(dict(r=(cc.r[4], cc.r[5], cc.r[6], cc.r[7]), st=st,
                        rect=(cc.peek32(rp), cc.peek32(rp + 4), cc.peek32(rp + 8)) if rp else None))
        cc.r[0] = 0x77
    stub(c, DRAW, stub_draw)
    ret = c.call(L['fg_draw'], (0x09d35764, FOBJ if slot is not None else 0, 0x30000011, 7))
    g = got[0] if got else {}
    caller_rect = (c.peek32(RECT), c.peek32(RECT + 4), c.peek32(RECT + 8))
    if kind in ('ext', 'bar'):
        if kind == 'bar':                  # the 30-row bar (option B): y 73, 30 rows; the string 3 px up (its cell 75..101)
            want, want_y = (110, rect_y - 5, (rect_h + 6) << 16 | 518), rect_y - 3
        else:
            up = UP if rect_y >= UP else 0
            want, want_y = (110, rect_y - up, (rect_h + up + DOWN) << 16 | 518), rect_y
        ok = (ret == 0x77 and g['r'] == (0x09d35764, FOBJ, 0x30000011, 7) and g['st'][:4] == args[:4] and
              g['st'][5] == args[5] and g['st'][6] == want_y and g['st'][4] != RECT and g['rect'] == want and
              caller_rect == (110, rect_y, rect_h << 16 | 518) and c.peek32(SP - 4) == rect_y)
    else:                                  # straight through: the caller's arguments and rectangle
        ok = ret == 0x77 and g['st'] == args and caller_rect == (110, rect_y, rect_h << 16 | 518)
    check(ok and kept(c), f"draw slot {slot} format {fmt} y {rect_y} h {rect_h} rect {rect_ptr} ({kind}): {g}")
# the bar rule against the stock 700's layout: every text node at y 78 (panel origin + box) is 24 px tall and sits on its
# panel's 27-row bar image at y 76 (main 1 / 2 and list 2 / 3 on 0x3eb, dialog 0 on 0x3c2's grey header); the MK2 cell drawn
# 2 px up (76..102) stays inside it; no other text node has a 24 px box at y 78
DR, DRE, DRAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
srom = lambda x: x - DRAM + DR if DRAM <= x < DRAM + (DRE - DR) else x
s32 = lambda x: struct.unpack_from('<I', SIMG, srom(x) - B)[0]
s16 = lambda x: struct.unpack_from('<H', SIMG, srom(x) - B)[0]
bars, others = [], []
for rr in (s32(0x0e74d97c + 4 * i) for i in range(12)):
    if s32(rr) != 0x0d:
        continue
    ox, oy = s16(rr + 8), s16(rr + 10)
    dsc = s32(rr + 16)
    nodes_ = [s32(s32(dsc + 0x38) + 4 * j) for j in range(s16(dsc + 0x3c))]
    imgs = [(s16(n_ + 8) + ox, s16(n_ + 10) + oy, s16(n_ + 12)) for n_ in nodes_ if s32(n_) == 1]
    for n_ in nodes_:
        if s32(n_) == 0:
            x0, y0, x1, y1 = (s16(n_ + 8 + 2 * k) for k in range(4))
            if y0 + oy == BARY:
                under = [i_ for x_, y_, i_ in imgs if y_ == BARY - 2 and x_ == ox and
                         struct.unpack_from('<H', SIMG, 0x08100000 + 44 * i_ + 6 - B)[0] >= 27]
                bars.append((oy, y1 - y0, under))
            elif y1 - y0 == BARH and y0 + oy in range(BARY - 3, BARY + 4):
                others.append((oy, y0, y1))
check(len(bars) == 5 and all(h_ == BARH and u_ for _, h_, u_ in bars) and not others,
      f"stock 700: the 5 text nodes at y 78 are 24 px boxes on a 27-row bar image at y 76 ({bars}); none near ({others})")
# the bars' icons are their own 24 x 24 image nodes (main: 0x4c at x 110 and 0x36 at x 639; list: 0x2 at x 110,
# the category icon), stock at y 78; they sit at screen y 75 (3 rows up with the panels), the string's cell at y 78 + BAR_DY =
# 75, so icon box and string cell start on the same row as on the MK2 (bar + 2; icon ink bar + 4, caps bar + 5). Pinned here,
# so a change to either the offset or the icons shows up (docs/font_FINDINGS.md "Title and header bars of 30 rows").
i32 = lambda x: struct.unpack_from('<I', IMG, srom(x) - B)[0]
i16 = lambda x: struct.unpack_from('<H', IMG, srom(x) - B)[0]
icons = []
for rr in (i32(0x0e74d97c + 4 * i) for i in range(12)):
    if i32(rr) != 0x0d:
        continue
    ox, oy = i16(rr + 8), i16(rr + 10)
    dsc = i32(rr + 16)
    nodes_ = [i32(i32(dsc + 0x38) + 4 * j) for j in range(i16(dsc + 0x3c))]
    if not any(i32(n_) == 0 and i16(n_ + 10) + oy == BARY and i16(n_ + 14) - i16(n_ + 10) == BARH for n_ in nodes_):
        continue
    icons += [(i16(n_ + 8) + ox, struct.unpack_from('<h', IMG, srom(n_ + 10) - B)[0] + oy, i16(n_ + 12)) for n_ in nodes_ if i32(n_) == 1 and
              struct.unpack_from('<HH', IMG, 0x08100000 + 44 * i16(n_ + 12) + 4 - B) == (24, 24) and
              struct.unpack_from('<h', IMG, srom(n_ + 10) - B)[0] + oy in range(BARY - 4, BARY + 5)]
# the main panel moved 3 rows up with its title icons kept at their data ROM y: screen 75 like the list's
# category icon (ink bar 73 + 4, the MK2's bar + 4)
# the list's category icon at x 113 (node x 15, the MK2's), the main title's two at their stock x
check(sorted(icons) == [(110, 75, 0x4c), (113, 75, 0x2), (639, 75, 0x36)] and SY['BAR'][2] == -3 and BARY + SY['BAR'][2] == 75
      and SY['BAR_ICONS'] == [0x08e39234] and SY['MAIN_ICONS'] == [0x08e3bbc4, 0x08e3bbac],
      f"the bar icons with the text at y 75 (option B: ink bar 73 + 4): the list's (T5-11: x 113) and (T5-9) the main title's two ({icons})")
# THE TITLE-BAR SYMBOLS against the stock MK2. Every symbol drawn in a 700 title / header bar is a 24 x 24
# image node: the list panel's category icon (node 4, 0x08e39234: the source / TAG LIST / SEARCH / playlist ... icons, set at
# run time from the icon table 0x08e61888, and the search magnifier 0x86) and the main title's note 0x4c / key 0x36. The
# MK2's: its category icon node 0x095c3a7c {1, 0, x 15, y 2, 0x93} (screen 113 / 71 on its bar at 69 = bar + 2, as ours at
# 75 on 73) and the same icon table at 0x095f27e8. Pinned: (a) the 700's node = the stock one but for x 12 -> 15 = the MK2
# node's x (its y = the MK2's); (b) the two item-type icon tables entry for entry pixel-identical images (228 pairs incl.
# the search magnifier 0x86, TAG LIST 0x60, rekordbox 0x79, USB 0x90, folder 0x2d / 0x30, the main note 0x4c and key 0x36): no MK2 drawing is
# newer, nothing to copy, and the 700's images are still the stock ones; (c) the main icons' x / y = the MK2 main panel's
# (110 / 639, bar + 2), checked with the moved panel above.
BI_ = 0x08e39234
mk2n_ = struct.unpack_from('<IIhhI', MIMG, 0x095c3a7c - B)
check(SY['BAR_ICON_X'] == [12, 15] and struct.unpack_from('<IIhhI', SIMG, BI_ - B) == (1, 0, 12, 2, 0x2) and
      struct.unpack_from('<IIhhI', IMG, BI_ - B) == (1, 0, 15, 2, 0x2) and mk2n_ == (1, 0, 15, 2, 0x93) and
      IMG[BI_ - B:BI_ + 8 - B] == SIMG[BI_ - B:BI_ + 8 - B] and IMG[BI_ + 10 - B:BI_ + 24 - B] == SIMG[BI_ + 10 - B:BI_ + 24 - B],
      f"T5-11: the category icon node x 12 -> 15 = the MK2's node {mk2n_} (y 2, id, the rest stock)")


def _img_pair(i7, im):
    r7, rm = 0x08100000 + 44 * i7 - B, 0x08120000 + 44 * im - B
    w7, h7 = struct.unpack_from('<HH', IMG, r7 + 4); wm, hm = struct.unpack_from('<HH', MIMG, rm + 4)
    p7 = 0x08100000 + struct.unpack_from('<I', IMG, r7 + 32)[0] - B
    pm = 0x08120000 + struct.unpack_from('<I', MIMG, rm + 32)[0] - B
    return ((w7, h7, IMG[r7 + 24]) == (wm, hm, MIMG[rm + 24]) == (24, 24, 2) and IMG[r7:r7 + 44] == SIMG[r7:r7 + 44] and
            IMG[p7:p7 + 24 * 24 * 2] == MIMG[pm:pm + 24 * 24 * 2] and IMG[p7:p7 + 24 * 24 * 2] == SIMG[p7:p7 + 24 * 24 * 2])


# the item-type icon table (data ROM 0x08e616b4, 3 ids per item type, types clamped to 100; the category icons 0x08e61888
# are its entries 78..; the bar icon = column 0 of the browse model's type) against the MK2's (0x095f2614, clamp 112). Same
# numbering but for the TAG LIST types: the 700's type 61 (pencil 0x96..) = the MK2's type 59 (0x13c..; the MK2's 59..63 =
# pencil + its tag lists 1..4); MK2-only: 59, 60, 62, 63, 98 (the FILTER funnel 0xbe..), 101 (0xd8..)
t7_ = struct.unpack_from('<306H', IMG, 0x08e616b4 - B)
tm_ = struct.unpack_from('<306H', MIMG, 0x095f2614 - B)
mk_ = lambda k_: 59 if k_ == 61 else k_
ok_ = lambda v_: v_ not in (0, 0xffff)
pairs_ = [(t7_[3 * k_ + c_], tm_[3 * mk_(k_) + c_]) for k_ in range(102) for c_ in range(3) if ok_(t7_[3 * k_ + c_])]
pairs_ += [(0x86, 0x12c), (0x2, 0x93), (0x36, 0xca)]   # the search magnifier, the node's static id, the main key (outside the table)
check(t7_ == struct.unpack_from('<306H', SIMG, 0x08e616b4 - B) and len(pairs_) == 228 and all(ok_(b_) for a_, b_ in pairs_) and
      [k_ for k_ in range(102) if not ok_(t7_[3 * k_]) and ok_(tm_[3 * k_]) and k_ != 61] == [59, 60, 62, 63, 98, 101] and
      all(_img_pair(a_, b_) for a_, b_ in pairs_),
      f"T5-11: the item-type icon table 0x08e616b4 = the MK2's 0x095f2614 entry for entry (700 type 61 = MK2 59), every bar "
      f"symbol pixel-identical to the MK2's (stock, unchanged; MK2-only types 59, 60, 62, 63, 98, 101) ({len(pairs_)} pairs)")
# An opened folder's list header shows
# the OPEN folder (type 53 -> 0x30 = the MK2's 0xc4) where the stock 700 shows the closed one (type 1 -> 0x2d). The header
# is line 0 of the title model, drawn by the title line drawer FUN_08dc1426: its icon getter call FUN_08db7ec4(type, 0, line)
# (pool word 0x08dc152c, its only reader 0x08dc14a4) goes through fh_ttl, which turns r4 1 into 53 (a hook in
# FUN_08db7f7e would not take: that drawer's words stay 0). Pinned: the pool word = fh_ttl
# (stock: FUN_08db7ec4), FUN_08dc1426 otherwise stock, the getter stock, the old drawer pool word 0x08db84d8 stock; THE
# STOCK PICK RUN on the interpreter (0x08dc1494..0x08dc14b2 with the real getter) for every icon word 0..255 / -1, lines 0
# and 1, the title greyed (0x0ba39a60 bit 3) or not: type 1 -> the result of type 53 (line 0: 0x30, stock 0x2d), every
# other type the stock result; fh_ttl itself: r5..r14 kept, no write, r4 53 only for 1 (not 0x101 / 0x35 / -1).
print("T5-fk: the open folder in the header")
FH = SY['FH']
w32_ = lambda d_, a_: struct.unpack_from('<I', d_, a_ - B)[0]
check(FH['LIT'] == 0x08dc152c and FH['FN'] == 0x08db7ec4 and FH['ENTRY'] == 0x0ba39ac8 and FH['TAB'] == 0x0e734610 and
      (FH['FOLDER'], FH['OPEN']) == (1, 53) and (FH['SEQ'], FH['SEQ_END'], FH['FN_END']) == (0x08dc1494, 0x08dc14b2, 0x08db7f3a) and
      w32_(SIMG, FH['LIT']) == FH['FN'] and u32(FH['LIT']) == L['fh_ttl'] == FH['CODE'] and
      FH['CODE'] + 0x20 <= SY['AREA_END'] and FH['CODE'] >= SY['AREA'] and
      IMG[0x08dc1426 - B:FH['LIT'] - B] == SIMG[0x08dc1426 - B:FH['LIT'] - B] and
      IMG[FH['LIT'] + 4 - B:0x08dc1540 - B] == SIMG[FH['LIT'] + 4 - B:0x08dc1540 - B] and
      IMG[FH['FN'] - B:0x08db7f70 - B] == SIMG[FH['FN'] - B:0x08db7f70 - B] and
      w32_(SIMG, 0x08dc1528) == u32(0x08dc1528) == FH['ENTRY'] and
      IMG[0x08db84d8 - B:0x08db84dc - B] == SIMG[0x08db84d8 - B:0x08db84dc - B] and
      [a_ for a_ in range(FH['LIT'] - 1020, FH['LIT'], 2) if struct.unpack_from('<H', SIMG, a_ - B)[0] >> 12 == 0xd and
       (a_ & ~3) + 4 + (struct.unpack_from('<H', SIMG, a_ - B)[0] & 0xff) * 4 == FH['LIT']] == [0x08dc14a4],
      f"T5-fk: the title line drawer's icon getter pool word {FH['LIT']:#x} -> fh_ttl {L['fh_ttl']:#x} (stock {FH['FN']:#x}, one "
      f"reader 0x08dc14a4); FUN_08dc1426 and the getter otherwise stock; FUN_08db7f7e's pool word 0x08db84d8 stock")


def _ttl_run(image, t_, line_, grey_):
    """the title line drawer's stock icon pick 0x08dc1494.. (the real getter) with the line's icon word = t_: the image id"""
    c_ = CPU(bytearray(image))
    for k_ in range(0x600):                      # the RAM icon table (and what the getter's other columns can reach)
        c_.wb(FH['TAB'] + k_, image[0x08e616b4 - B + k_])
    c_.wb(0x0ba39a60, grey_)
    for k_ in range(2):                          # the line's icon word (the drawer reads it with mov.w: sign-extended)
        c_.wb(FH['ENTRY'] + 0x110c * line_ + k_, (t_ >> (8 * k_)) & 0xff)
    for i_, v_ in SENT.items():
        c_.r[i_] = v_
    c_.r[14] = line_
    c_.r[15] = SP
    try:
        return c_.call(FH['SEQ'], pr=FH['SEQ_END']) & 0xffff
    except Exception as e_:
        return ('ERR', str(e_)[:80])


bad_ = []
for t_ in list(range(256)) + [0xffff]:
    for line_ in (0, 1):
        for grey_ in (0, 8):
            got_ = _ttl_run(IMG, t_, line_, grey_)
            want_ = _ttl_run(SIMG, 53 if t_ == 1 else t_, line_, grey_)
            if got_ != want_ or isinstance(got_, tuple):
                bad_.append((t_, line_, grey_, got_, want_))
check(not bad_ and _ttl_run(SIMG, 1, 0, 0) == 0x2d and _ttl_run(IMG, 1, 0, 0) == 0x30 and _ttl_run(IMG, 4, 0, 0) == 0x4c,
      f"T5-fk: the stock title icon pick on the interpreter, icon words 0..255 / -1 x lines 0 / 1 x greyed or not: type 1 -> "
      f"the open folder (line 0: 0x30, stock 0x2d, the MK2's 0xc4), every other type the stock image ({bad_[:3]})")
bad_ = []
for t_ in list(range(256)) + [0xffffffff, 0x101, 0x35, 0x10001]:
    c_ = CPU(bytearray(IMG))
    for i_, v_ in SENT.items():
        c_.r[i_] = v_
    c_.r[15] = SP
    c_.writes = []
    seen_ = []
    c_.stubs[FH['FN'] & 0x1fffffff] = lambda cc: seen_.append(tuple(cc.r[4:15]))
    c_.call(L['fh_ttl'], (t_, 0, 0x66, 0x77))
    if (seen_ != [((53 if t_ == 1 else t_), 0, 0x66, 0x77) + tuple(SENT[i_] for i_ in range(8, 15))] or
            c_.writes or c_.r[15] != SP):
        bad_.append((t_, seen_, c_.writes))
check(not bad_, f"T5-fk: fh_ttl: r4 53 only for type 1 (not 0x101 / 0x35 / -1 / 0x10001), r5..r14 kept, no write, then FUN_08db7ec4 ({bad_[:2]})")

c = cpu(); got = []
stub(c, DRAW, lambda cc: (got.append(cc.r[5]), setattr(cc, 'r', cc.r)))
c.r[15] = SP - 28
c.call(L['fg_draw'], (1, 0, 2, 3))
check(got == [0], "draw with no font object -> straight through")

# ------------------------------------------------------------------------------------------------ main title bar 30 rows
# The main screen's title bar is as tall as the MK2's, the text where the MK2 has it: the main bar
# is an option B bar at y 73..102: its text boxes (y 78 h 24: the main refresh sets their x only) take the bar rule like every
# other bar box, on every screen; the wrapper does not read the display mode, the right-hand panel stays at y 73 (no dlg_y)
print("main title bar")
check(all(k_ not in SY for k_ in ('MAIN_DMODE', 'MAIN_GAP', 'MAIN_X0', 'MAIN', 'DLG')) and 'dlg_y' not in L and
      'FD_dmode' not in L and 'FD_gap0' not in L, "T5-9: no main-screen rule, no dlg_y (syms)")
code_ = IMG[SY['CODE'] - B:SY['CODE'] + 0x600 - B]
check(all(struct.pack('<I', v_) not in code_ for v_ in (0x0ba39a64, 0x0ba39a60)) and
      L['fd_stock'] - L['fg_draw'] < 0xb0, "T5-9: the wrapper reads no display mode (no 0x0ba39a64 literal in the code area)")
# the stock layout: the main panel's two text boxes at y 78 (record 4), the list's two (record 5, browse only), the
# right-hand panel's header (record 2 at x 429, node 0 at x 451)
mains, rest = [], []
for ri, rr in enumerate(s32(0x0e74d97c + 4 * i) for i in range(12)):
    if s32(rr) != 0x0d:
        continue
    ox, oy = s16(rr + 8), s16(rr + 10)
    dsc = s32(rr + 16)
    for n_ in [s32(s32(dsc + 0x38) + 4 * j) for j in range(s16(dsc + 0x3c))]:
        if s32(n_) == 0 and s16(n_ + 10) + oy == BARY:
            box = (ri, ox, s16(n_ + 8) + ox, s16(n_ + 12) - s16(n_ + 8))
            (mains if ri == 4 else rest).append(box)
check(sorted(mains) == [(4, 98, 134, 489), (4, 98, 669, 109)] and sorted(rest) == [(2, 429, 451, 309), (5, 98, 134, 319),
      (5, 98, 520, 250)], f"stock 700: the y 78 text boxes: main {mains}, others {rest}")
# built: the main panel (record 4) at y 73, its text nodes 1 / 2 at data ROM y 5 (screen 78, 24 px: the bar rule's box); the
# right-hand panel's header node 0 at x 451, y 5 in its panel at 73 (checked in the option B part below with every node)
check(struct.unpack_from('<4h', IMG, 0x08e3bbdc + 8 - B) == (36, 5, 525, 29) and struct.unpack_from('<4h', IMG, 0x08e3bc08 + 8 - B) ==
      (571, 5, 680, 29) and struct.unpack_from('<4h', IMG, 0x08e7a958 + 8 - B) == (98, 73, 782, 320) and
      struct.unpack_from('<4h', IMG, 0x08e397d8 + 8 - B) == (22, 5, 331, 29),
      "built: main record 4 at (98, 73), its title / key boxes at data ROM y 5 (screen 78); the right-hand header node 0 too")
# the run-time main boxes: the main refresh's calls FUN_08dc1426(main, 0, 2, 4, 42) and (main, 1, 1, 3, 0x23b) (x0 = 98 + x,
# 30 less with the icon off: its add #-30) and FUN_08db5b34(main, 2, 0x212 / 0x13e) are stock and set x only (the x0 / x1
# setters write +24 / +28): the boxes keep their data ROM y, so the bar rule (y 78) holds for them
for im_, nm_ in ((SIMG, 'stock'), (IMG, 'built')):
    w16 = lambda a: struct.unpack_from('<H', im_, a - B)[0]
    w32 = lambda a: struct.unpack_from('<I', im_, a - B)[0]
    check(im_[0x08dc4b0c - B:0x08dc4b62 - B] == SIMG[0x08dc4b0c - B:0x08dc4b62 - B] and w16(0x08dc4b0e) == 0xe72a and
          w16(0x08dc4b1c) == 0xe602 and w16(0x08dc4b58) == 0xe703 and w16(0x08dc4b5e) == 0x6653 and w16(0x08dc4b4c) == 0x753b and
          w32(0x08dc4d18) == 0x08dc1426 and w32(0x08dc4d1c) == 0x08db5b34 and w32(0x08dc4d04) == 0x0e73614c and
          w16(0x08dc14cc) == 0x7ae2 and w32(0x08dc1534) == 0x08db5b10 and im_[0x08dc1426 - B:0x08dc1508 - B] == SIMG[0x08dc1426 - B:0x08dc1508 - B]
          and w16(0x08db5b26) == 0x812c and w16(0x08db5b4a) == 0x812e,
          f"{nm_}: the main refresh's title / key boxes (x 42 / 0x23b, node 2 / 1), FUN_08dc1426 (x0, add #-30), the x setters")
BOXES = [(140, 488, 'title'), (110, 518, 'Not Loaded.'), (669, -146, 'key'), (639, -116, 'key, no icon'), (140, 276, 'title x1 416'),
         (110, 413, 'title x1 523'), (134, 489, 'static title'), (669, 109, 'static key'), (140, 383, 'list header (run time)'),
         (134, 319, 'list'), (520, 250, 'list'), (513, 250, 'Filter list'), (451, 309, 'right-hand header'), (428, 5, 'x 428'),
         (429, 5, 'x 429'), (638, 5, 'x 638'), (639, 5, 'x 639'), (0, 30, 'x 0'), (-5, 30, 'x -5'), (780, 5, 'x 780')]
DMS = [2, 0, 1, 3, 4, 6, 0x18, 0x102, 0xffffffff, 0x80000002]
DMODE = 0x0ba39a64


def draw_box(dm, x_, w_, rect_y, rect_h):
    c = cpu(); got = []
    c.poke32(FOBJ + 0x20, SLOT); c.poke32(FOBJ + 0x24, 3)
    c.poke32(DMODE, dm)
    c.poke32(RECT, x_ & 0xffffffff); c.poke32(RECT + 4, rect_y); c.poke32(RECT + 8, rect_h << 16 | w_ & 0xffff)
    args = [0x0ba39ade, 0x1000b, 0x33, 0x44, RECT, (x_ + 3) & 0xffffffff, rect_y]
    c.r[15] = SP - 28
    for k, v in enumerate(args):
        c.poke32(SP - 28 + 4 * k, v)

    def stub_draw(cc):
        st = [cc.peek32(cc.r[15] + 4 * k) for k in range(7)]
        rp = st[4]
        got.append(dict(st=st, rect=(cc.peek32(rp), cc.peek32(rp + 4), cc.peek32(rp + 8))))
        cc.r[0] = 0x77
    stub(c, DRAW, stub_draw)
    ret = c.call(L['fg_draw'], (0x09d35764, FOBJ, 0x30000011, 7))
    g = got[0]
    ok = (ret == 0x77 and g['st'][5] == (x_ + 3) & 0xffffffff and g['st'][:4] == args[:4] and kept(c) and c.peek32(DMODE) == dm and
          (c.peek32(RECT), c.peek32(RECT + 4), c.peek32(RECT + 8)) == (x_ & 0xffffffff, rect_y, rect_h << 16 | w_ & 0xffff))
    return ok, g


n_bar = 0
for dm in DMS:
    for x_, w_, what in BOXES:
        # every y 78 / h 24 box (the main title / key / "Not Loaded.", the list's, the right-hand header, any x) gets the
        # 30-row bar at y 73 and the string 3 px up, on every screen; y 81 is a plain box
        for rect_y, rect_h in (((78, 24), (77, 24), (78, 23), (78, 27), (81, 24), (80, 24), (82, 24), (81, 23), (81, 27), (73, 24),
                                (75, 24), (76, 24), (76, 27))
                               if dm in (2, 0) else ((78, 24), (81, 24), (76, 24))):
            ok, g = draw_box(dm, x_, w_, rect_y, rect_h)
            wl = rect_h << 16 | w_ & 0xffff
            if rect_h >= CELL27:
                want, want_y, kk = (x_ & 0xffffffff, rect_y, wl), rect_y, 'mk2'
            elif (rect_y, rect_h) != (78, 24):
                want, want_y, kk = (x_ & 0xffffffff, rect_y - UP, wl + ((UP + DOWN) << 16)), rect_y, 'ext'
            else:                                        # the 30-row bar at y 73 (option B), the string 3 px up
                want, want_y, kk = (x_ & 0xffffffff, 73, 30 << 16 | w_ & 0xffff), rect_y - 3, 'bar'
            n_bar += kk == 'bar'
            check(ok and g['rect'] == want and g['st'][6] == want_y,
                  f"draw display mode {dm:#x} box x {x_} w {w_} ({what}) y {rect_y} h {rect_h} -> {kk}: {g}")
check(n_bar == len(DMS) * len(BOXES), f"bar rule cases {n_bar} (every box at y 78 / h 24, every display mode)")
# the panel draws' origin getter literal is stock (no hook sets the right-hand panel's y): the panel's record (y 73)
# holds on every screen, its header on the main bar's rows 73..102
check(u32(SY['PD'][0]) == su32(SY['PD'][0]) == SY['PD'][1] == 0x08d28020 and SY['PD'][0] == 0x08d22d58,
      "T5-9: the panel draws' origin getter literal 0x08d22d58 stock (FUN_08d28020; no dlg_y)")

# ------------------------------------------------------------------------------------------------ the marquee layer
# A list text too long for its
# box scrolls in an off-screen layer that FUN_08dbfd24 creates once at screen (node x0 + 98, node y0 + 76) (0x08dbfec8 /
# 0x08dbfed6: the list panel's STOCK origin as immediates); the string goes into it at layer y 0 with no clip.
# The list panel is at y 73 to y 73 and its nodes 3 rows down in the data ROM: the y immediate must be the panel's y 73,
# so that for every list node the layer lands where the node's static text is (= the stock 700's place: node + 76 there).
print("T5-10 marquee layer")
MQ = SY['MQL']
w16i = lambda im_, a_: struct.unpack_from('<H', im_, a_ - B)[0]
check((MQ['INSN'], MQ['STOCK'], MQ['NEW'], MQ['X_INSN'], MQ['X'], MQ['LIST_OBJ'], MQ['OBJ_LIT'], MQ['TAB']) ==
      (0x08dbfed6, 0x704c, 0x7049, 0x08dbfec8, 0x7062, 0x0e7357b8, 0x08dbec94, 0x0e735c30), f"marquee constants {MQ}")
check(w16i(SIMG, MQ['INSN']) == 0x704c and w16i(IMG, MQ['INSN']) == 0x7049 and w16i(SIMG, MQ['X_INSN']) == w16i(IMG, MQ['X_INSN']) == 0x7062,
      "stock add #76,r0 (layer y) -> add #73,r0; add #98,r0 (layer x) unchanged")
# the rest of FUN_08dbfd24 (to FUN_08dc0118) unchanged but the fg_draw literal 0x08dc00ac
dif_ = [a_ for a_ in range(0x08dbfd24, 0x08dc0118, 2) if w16i(SIMG, a_) != w16i(IMG, a_) and not 0x08dc00ac <= a_ < 0x08dc00b0]
check(dif_ == [MQ['INSN']], f"FUN_08dbfd24: only the y immediate changed (and its fg_draw literal) {[hex(a_) for a_ in dif_]}")
for im_, nm_ in ((SIMG, 'stock'), (IMG, 'built')):
    w32_ = lambda a: struct.unpack_from('<I', im_, a - B)[0]
    check([w16i(im_, MQ['INSN'] + d_) for d_ in (-2, 2)] == [0x85ad, 0x6603] and [w16i(im_, MQ['X_INSN'] + d_) for d_ in (-4,)] == [0x85ac]
          and w32_(MQ['OBJ_LIT']) == MQ['LIST_OBJ'] and w32_(0x08dc0098) == 0x08c2d510 and
          [a_ for a_ in range(B, B + len(SIMG) - 3, 4) if w32_(a_) == MQ['TAB']] == MQ['TAB_LITS'],
          f"{nm_}: mov.w @(26,r10),r0 / add / mov r0,r6 (y), mov.w @(24,r10) / add (x), the layer create FUN_08c2d510, the node "
          f"source = the list panel object, the marquee table's 7 literals")
# every list-panel node: its layer's y (built: data ROM y + the immediate) = its static screen y (data ROM y + the record's
# y0) = the stock 700's layer y (stock data ROM y + 76); x likewise (+ 98 = the record's x0)
imm_ = lambda im_: struct.unpack_from('<b', im_, MQ['INSN'] - B)[0]
ximm_ = lambda im_: struct.unpack_from('<b', im_, MQ['X_INSN'] - B)[0]
rec5 = lambda im_: struct.unpack_from('<hh', im_, 0x08e7a96c + 8 - B)
dsc5 = 0x08e39480
nds5 = [srom(s32(s32(dsc5 + 0x38) + 4 * j)) for j in range(s16(dsc5 + 0x3c))]
bad_ = []
for nd_ in nds5:
    if s32(nd_) != 0:
        continue
    sy_, by_ = struct.unpack_from('<h', SIMG, nd_ + 10 - B)[0], struct.unpack_from('<h', IMG, nd_ + 10 - B)[0]
    sx_, bx_ = struct.unpack_from('<h', SIMG, nd_ + 8 - B)[0], struct.unpack_from('<h', IMG, nd_ + 8 - B)[0]
    if not (by_ + imm_(IMG) == by_ + rec5(IMG)[1] == sy_ + imm_(SIMG) == sy_ + rec5(SIMG)[1] and
            bx_ + ximm_(IMG) == bx_ + rec5(IMG)[0] == sx_ + 98):
        bad_.append((hex(nd_), sy_, by_))
check(not bad_ and len([n_ for n_ in nds5 if s32(n_) == 0]) >= 4 and imm_(IMG) == 73 and rec5(IMG) == (98, 73),
      f"every list text node: marquee layer y = its static screen y = the stock 700's layer y {bad_[:4]}")
# the cursor rows' boxes (run time): the list cursor table + 3 (option B) -> the same: static box y 229 for the
# cursor row 226..255; the layer there: (229 - 73) + 73 = 229 (232 with the stock 76)
check(156 + imm_(IMG) == 229 and 156 + imm_(SIMG) == 232, "the logged cursor row: layer y 229 (static box 229), was 232")

# the bar's image: column 2 of the bar-image table (data ROM 0x08e61e04, 10 rows x 6 ids) names our ids; the rest stock;
# the main refresh's literal still reads column 2; our accessor in front of the previous one
TAB, COL, NROW, ID0 = SY['MB_TAB'], SY['MB_COL'], SY['MB_NROW'], SY['MB_ID0']
tab = lambda b_, k, j: struct.unpack_from('<H', b_, TAB + 12 * k + 2 * j - B)[0]
check(SY['MB_STOCK'] == [0x328, 0x32e, 0x330, 0x32d, 0x331, 0x32c, 0x329, 0x32a, 0x32f, 0x32b] and NROW == 10 and COL == 2 and
      [tab(SIMG, k, COL) for k in range(NROW)] == SY['MB_STOCK'], "stock: column 2 = the main title bars 0x328, 0x329..0x331")
check([tab(IMG, k, COL) for k in range(NROW)] == [ID0 + k for k in range(NROW)] and ID0 == 0x980,
      f"column 2 -> our ids {ID0:#x}..{ID0 + NROW - 1:#x}")
check(all(tab(IMG, k, j) == tab(SIMG, k, j) for k in range(NROW) for j in (0, 1, 3, 4, 5)) and
      IMG[TAB - 4 - B:TAB - B] == SIMG[TAB - 4 - B:TAB - B] and IMG[TAB + 120 - B:TAB + 124 - B] == SIMG[TAB + 120 - B:TAB + 124 - B],
      "the table's other columns (list / info header bars, the 3 others) unchanged (the list bar's 30 rows come from mb_lookup)")
check(u32(0x08dc4d10) == su32(0x08dc4d10) == 0x0e734d64 and IMG[0x08dc4adc - B:0x08dc4b0c - B] == SIMG[0x08dc4adc - B:0x08dc4b0c - B],
      "the main refresh: SetImage(main panel, node 5, column 2) untouched")
check(u32(SY['ACC_LIT']) == L['mb_lookup'], "the accessor literal -> mb_lookup (the later stages chain in front of it)")
check(SY['MB_ACC_PREV'] != L['mb_lookup'] and [struct.unpack_from('<H', IMG, 0x08b29708 + 2 * i - B)[0] for i in range(4)] ==
      [0xd001, 0x402b, 0x0009, 0x0009], f"the accessor head (stage 1's) and our chain target {SY['MB_ACC_PREV']:#x}")
# every bar record (28 ids) as stock: 688 x 27; the stock main bars' pixels untouched in the image (the slot is written
# at run time only)
BARIDS = [0x328] + list(range(0x329, 0x332)) + list(range(0x3e1, 0x3f3))
check(all(IMG[0x08100000 + 44 * i - B:0x08100000 + 44 * i + 44 - B] == SIMG[0x08100000 + 44 * i - B:0x08100000 + 44 * i + 44 - B]
          and struct.unpack_from('<HH', IMG, 0x08100000 + 44 * i + 4 - B) == (688, 27) for i in BARIDS),
      "the 28 bar records unchanged (688 x 27)")
S1LO, S1HI = SY['MB_SET1']
SLOT_, SZ = SY['MB_SLOT'], SY['MB_SZ']
pixs = lambda b_, i: 0x08100000 + struct.unpack_from('<I', b_, 0x08100000 + 44 * i + 32 - B)[0]
check(IMG[S1LO - B:S1HI - B] == SIMG[S1LO - B:S1HI - B] and S1LO == pixs(SIMG, 0x329) and S1HI == pixs(SIMG, 0x331) + 688 * 27 * 2,
      "the stock main bars' pixels 0x329..0x331 unchanged in the image")
check(SZ == 688 * 30 * 2 and SLOT_ % 32 == 0 and S1LO <= SLOT_ and SLOT_ + SZ <= S1HI and
      all(pixs(SIMG, i) + 688 * 54 <= SLOT_ or SLOT_ + SZ <= pixs(SIMG, i) for i in [0x328] + list(range(0x3e1, 0x3f3))),
      f"the slot {SLOT_:#x}..{SLOT_ + SZ:#x}: in the stock main bars' pixels {S1LO:#x}..{S1HI:#x}, clear of every source")


class TCPU(CPU):                                # the interpreter with the cache write-backs (ocbp) logged
    def exec(self, op, pc, in_delay=False):
        if op & 0xf0ff == 0x00a3:
            self.ocbp.append(self.r[(op >> 8) & 15])
        return super().exec(op, pc, in_delay)


def tcpu():
    c = TCPU(bytearray(IMG))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = SP
    c.ocbp = []
    return c


def expect(k):                                   # the 700's main bar of row k (stock), rows 0, 1, 2, 2, 2, 2, 3..26
    a_ = pixs(SIMG, SY['MB_STOCK'][k])
    return b''.join(SIMG[a_ - B + r_ * 1376:a_ - B + (r_ + 1) * 1376] for r_ in SY['MB_ROWS'])


check(SY['MB_ROWS'] == [0, 1, 2, 2, 2, 2] + list(range(3, 27)) == SY['LIST_ROWS'], f"the 30 rows (T5-9: option B's): {SY['MB_ROWS']}")
PREVSEEN = []


def prev_stub(cc):
    PREVSEEN.append((cc.r[0], cc.r[4]))
    cc.r[0] = 0x777


c = tcpu()
stub(c, SY['MB_ACC_PREV'], prev_stub)
c.macl = 0x2468
rec = SY['MB_REC']
order = [0, 4, 4, 9, 1, 2, 3, 5, 6, 7, 8, 0, 6]
for step, k in enumerate(order):
    nw, c.ocbp = len(c.writes), []
    r = c.call(L['mb_lookup'], (ID0 + k,), max_steps=200000)
    pix = bytes(c.rb(SLOT_ + i) for i in range(SZ))
    again = step > 0 and order[step - 1] == k
    w_ = [w for w in c.writes[nw:] if not (SLOT_ <= w[0] < SLOT_ + SZ) and not (SP - 0x100 <= w[0] < SP)]   # (r8 pushed)
    ok = (r == rec and pix == expect(k) and hashlib.sha256(pix).hexdigest() == SY['MB_EXPECT'][k] and kept(c) and
          c.macl == 0x2468 and not PREVSEEN and
          c.read(rec + 4, 2) == 688 and c.read(rec + 6, 2) == 30 and c.peek32(rec + 12) == SLOT_ and c.read(rec + 16, 2) == 1376
          and c.rb(rec + 3) == 2 and c.peek32(rec + 20) == 0 and c.rb(rec + 24) == 2 and c.peek32(SY['MB_LAST']) == ID0 + k)
    if again:                                    # the slot holds it: no write at all
        ok = ok and len(c.writes) == nw and not c.ocbp
    else:                                        # every cache line of the slot written back, the last word = the id
        ok = ok and c.ocbp == list(range(SLOT_, SLOT_ + SZ, 32)) and \
            [w[0] for w in w_] == [SY['MB_LAST'] & 0x1fffffff, SY['MB_LAST'] & 0x1fffffff] and \
            [w[2] for w in w_] == [0xffffffff, ID0 + k] and \
            sum(1 for w in c.writes[nw:] if SLOT_ <= w[0] < SLOT_ + SZ) == SZ // 4
    check(ok, f"id {ID0 + k:#x} (row {k}, step {step}): the 30-row bar in the slot")
# the composed bars: the 700's own rows (left of x 400 from the list bar, the rest from the info bar give the main bar)
for k in range(NROW):
    e_ = expect(k)
    rows_ = [e_[r_ * 1376:(r_ + 1) * 1376] for r_ in range(30)]
    a_ = pixs(SIMG, SY['MB_STOCK'][k])
    st = [SIMG[a_ - B + r_ * 1376:a_ - B + (r_ + 1) * 1376] for r_ in range(27)]
    check(rows_[:3] == st[:3] and rows_[3:6] == [st[2]] * 3 and rows_[6:] == st[3:27] and
          [tuple(x_) for x_ in SY['MB_SRC_IDS']][k] == (tab(SIMG, k, 0), tab(SIMG, k, 1)),
          f"row {k} ({SY['MB_STOCK'][k]:#x}): rows 0, 1, 2, 2, 2, 2, 3..26 of the 700's main bar; sources {SY['MB_SRC_IDS'][k]}")
# every other id goes on unchanged (the list / info bars, the stock main bars, the neighbours of our ids)
for id_ in (ID0 - 1, ID0 + NROW, 0x327, 0x329, 0x331, 0x3e0, 0x3f3, 0x3c1, 0x3c3, 0x34f, 0x351, 0, 1018, 0x900, 0xa00, 0xffffffff,
            0x10980, 0x10328, 0x103e1, 0x103c2, -0x3e1 & 0xffffffff):
    c2 = tcpu(); PREVSEEN.clear()
    stub(c2, SY['MB_ACC_PREV'], prev_stub)
    c2.macl = 0x2468
    r = c2.call(L['mb_lookup'], (id_,), max_steps=200000)
    check(r == 0x777 and PREVSEEN == [(SY['MB_ACC_PREV'], id_)] and not c2.writes and kept(c2) and c2.macl == 0x2468,
          f"id {id_:#x} passed on untouched ({PREVSEEN})")
PREVSEEN.clear()
check(IMG[SY['MB_LAST'] - B:SY['MB_LAST'] + 4 - B] == b'\xff' * 4, "the slot's id word starts at -1 (no bar)")

# ------------------------------------------------------------------------------------------------ OPTION B: 30-row bars
# Every 700 title / header bar grows UPWARD to 30 rows, y 73..102.
print("option B: list header bar + right-hand panel, 30 rows from y 73")
BAR30 = {int(k_, 16): tuple(v_) for k_, v_ in SY['BAR30_NODES'].items()}
check(BAR30 == {0x08e38bd4: (0x3eb, 688, 27), 0x08e394e4: (0x3c2, 360, 243), 0x08e3bb94: (0x3eb, 688, 27)} and SY['BAR30_DY'] == -3 and
      SY['BAR30_KEEP'] == [0x08e38bd4, 0x08e39234, 0x08e394e4, 0x08e3bb94, 0x08e3bbac, 0x08e3bbc4] and
      SY['BAR30_ROWS'] == [0, 1, 2, 2, 2, 2] and SY['LIST_ROWS'] == [0, 1, 2, 2, 2, 2] + list(range(3, 27)) and
      SY['PANEL_ROWS'] == [0, 1, 2, 2, 2, 2] + list(range(3, 243)) and SY['PANEL_ID'] == 0x3c2 and
      SY['LIST_IDS'] == [0x328] + list(range(0x3e1, 0x3f3)), "option B constants: the three bar nodes (T5-9: + the main's), "
      "3 rows up, the row maps")
# the two image nodes: stock {1, .., x 0, y 0, id} in the list panel (record 5 at 98,76: node 67) and the right-hand panel
# (record 2 at 429,76: node 31). A node above its panel's top is not drawn at all, so the PANELS move: records
# 5 / 2 y0 76 -> 73 (x0, x1, y1 kept), their descriptors' height 243 -> 246, and every node of theirs 3 rows down in the
# data ROM except the two bar nodes and the list's category icon (node 4, 0x2 at y 2): those 3 rows up on the screen.
# Computed here from the stock node tables (type 0 text / 3 rect: y0, y1; type 1 image: y; type 5: a container of the
# node at +8, no own place); the built image's whole data ROM differs from the stock only there (+ the bar-image table).
for nd_, (iid_, w_, h_) in BAR30.items():
    st_ = struct.unpack_from('<IIhhI', SIMG, nd_ - B)
    check(st_[0] == 1 and st_[2:] == (0, 0, iid_) and IMG[nd_ - B:nd_ + 24 - B] == SIMG[nd_ - B:nd_ + 24 - B] and
          struct.unpack_from('<HH', SIMG, 0x08100000 + 44 * iid_ + 4 - B) == (w_, h_),
          f"node {nd_:#x} (image {iid_:#x}, {w_} x {h_}): its data ROM stock (y 0: screen 73 in its moved panel)")
want_rom = bytearray(SIMG[0x08e36fcc - B:0x08e7c0f8 - B])
wput = lambda a_, v_: struct.pack_into('<h', want_rom, a_ - 0x08e36fcc, v_)
wget = lambda a_: struct.unpack_from('<h', want_rom, a_ - 0x08e36fcc)[0]
shifted, spans_ = 0, []
KEPT = (0x08e38bd4, 0x08e394e4, 0x08e39234, 0x08e3bb94, 0x08e3bbac, 0x08e3bbc4)   # bar nodes, category icon, main bar + icons
wput(0x08e39234 + 8, 15)                         # the category icon's x: the MK2's (its y stays stock, kept)
n_t6 = 0
for rr_, xy_, desc_, n_, nd_, wh_, nn_ in ((0x08e7a96c, (98, 76), 0x08e39480, 67, 0x08e38bd4, (684, 243), 70),
                                           (0x08e7a930, (429, 76), 0x08e398d0, 31, 0x08e394e4, (353, 243), 33),
                                           (0x08e7a958, (98, 76), 0x08e3be4c, 5, 0x08e3bb94, (684, 244), 84)):
    rom_ = lambda x: x - 0x0e709f28 + 0x08e36fcc if 0x0e709f28 <= x < 0x0e709f28 + 0x45130 else x
    check(struct.unpack_from('<IIhh', SIMG, rr_ - B) == (0x0d, su32(rr_ + 4)) + xy_ and rom_(su32(rr_ + 16)) == desc_ and
          struct.unpack_from('<hh', SIMG, desc_ + 28 - B) == wh_ and struct.unpack_from('<h', SIMG, desc_ + 0x3c - B)[0] == nn_ and
          su32(rom_(su32(desc_ + 0x38)) + 4 * n_) == nd_ - 0x08e36fcc + 0x0e709f28,
          f"stock: panel record {rr_:#x} at {xy_}, descriptor {desc_:#x} {wh_} with {nn_} nodes, its node {n_} = {nd_:#x}")
    wput(rr_ + 10, 73); wput(desc_ + 30, wh_[1] + 3)
    nodes_ = [rom_(su32(rom_(su32(desc_ + 0x38)) + 4 * j)) for j in range(nn_)]
    spans_ += [(rr_, 20), (desc_, 0x40)] + [(nd2, 0x20) for nd2 in nodes_]
    for nd2 in nodes_:
        t_ = su32(nd2)
        if t_ == 5 or nd2 in KEPT:
            continue
        if t_ == 6:                              # the main panel's switch groups: 12 bytes {6, 1, 0 / 1}, no place
            n_t6 += 1
            continue
        for a_ in ([nd2 + 10] if t_ == 1 else [nd2 + 10, nd2 + 14]):
            wput(a_, wget(a_) + 3); shifted += 1
# the two run-time cursor y tables (list FUN_08dc11bc, right-hand panel FUN_08dc1570), + 3 like the static nodes; each
# read through its one literal (stock code unchanged around it)
for t_, lit_, ys_ in ((0x08e629b8, 0x08dc1518, [30, 60, 90, 120, 150, 180, 210]), (0x08e6303e, 0x08dc17d4, [31, 61, 91, 121, 151, 181, 211])):
    check([struct.unpack_from('<h', SIMG, t_ + 2 * k - B)[0] for k in range(7)] == ys_ and
          [struct.unpack_from('<h', IMG, t_ + 2 * k - B)[0] for k in range(7)] == [y + 3 for y in ys_] and
          [a_ for a_ in range(B, B + len(SIMG) - 3, 4) if su32(a_) in (t_, t_ - 0x08e36fcc + 0x0e709f28)] == [lit_] and
          u32(lit_) == su32(lit_), f"cursor y table {t_:#x} (literal {lit_:#x}): {ys_} + 3")
    spans_.append((t_, 14))
    for k in range(7):
        wput(t_ + 2 * k, ys_[k] + 3)
# main node 56 (0x08e3b764): in the Combined chain Beat Jump's arrows stage (3c, before this one) made it its arrows
# image {x 0, y 35, its id}; then its y here is 35 + 3 (screen 111 kept) and its x / id are that stage's
N56 = 0x08e3b764
bj56 = struct.unpack_from('<hhH', IMG, N56 + 8 - B) != struct.unpack_from('<hhH', SIMG, N56 + 8 - B)[:1] + (
    struct.unpack_from('<h', SIMG, N56 + 10 - B)[0] + 3, struct.unpack_from('<H', SIMG, N56 + 12 - B)[0])
if bj56:
    check(struct.unpack_from('<hh', IMG, N56 + 8 - B) == (0, 35 + 3), "main node 56 = Beat Jump's arrows (x 0, y 35) + 3")
    want_rom[N56 + 8 - 0x08e36fcc:N56 + 14 - 0x08e36fcc] = IMG[N56 + 8 - B:N56 + 14 - B]
bad_ = [hex(a_) for a_, n_ in spans_ if bytes(want_rom[a_ - 0x08e36fcc:a_ - 0x08e36fcc + n_]) != IMG[a_ - B:a_ + n_ - B]]
check(not bad_ and shifted == 106 + 67 and n_t6 == 11 and len(spans_) == 3 * 2 + 70 + 33 + 84 + 2 and
      len(SY['BAR30_SHIFTED']) == 72 + 61 + 3 and len({y_ for _, _, ys_ in SY['BAR30_SHIFTED'] for y_ in ys_}) == 173,
      f"the three panels' records (y 73), descriptors (+ 3 rows) and nodes: their {shifted} node y words + 3, nothing else "
      f"(the bar nodes, the category icon and the main title's two icons keep their stock y) {bad_[:5]}")
# the main panel's whole data ROM block (its record, descriptor, node table and nodes) differs from the stock only in
# those words; its node y words read through the stock node table
check(struct.unpack_from('<h', IMG, 0x08e3be4c + 30 - B)[0] == 247 and struct.unpack_from('<4h', IMG, 0x08e7a958 + 8 - B) == (98, 73, 782, 320)
      and struct.unpack_from('<hhH', IMG, 0x08e3bb94 + 8 - B) == (0, 0, 0x3eb) and
      struct.unpack_from('<h', IMG, N56 + 10 - B)[0] in ((38,) if bj56 else (struct.unpack_from('<h', SIMG, N56 + 10 - B)[0] + 3,)),
      f"T5-9: main record 4 (98, 73, 782, 320), 247 rows; node 5 (the bar) at 0, 0; node 56 + 3 ({'Beat Jump arrows' if bj56 else 'stock'})")
# the list header bar ids: exactly columns 0 / 1 of the bar-image table (the list refresh's node 67, literals 0x08dc070c / 10)
check(sorted({tab(SIMG, k, j) for k in range(NROW) for j in (0, 1)}) == SY['LIST_IDS'] and
      su32(0x08dc070c) == 0x0e734d60 and su32(0x08dc0710) == 0x0e734d62 and u32(0x08dc070c) == 0x0e734d60 and
      u32(0x08dc0710) == 0x0e734d62, "the list bar ids = columns 0 / 1 of the bar-image table (literals stock)")
# no static image node shows a list bar id, 0x3c2 or a list background anywhere else (data ROM scan of type-1 nodes)
users = []
for a_ in range(0x08e36fcc, 0x08e7c0f8, 4):
    if su32(a_) == 1 and struct.unpack_from('<H', SIMG, a_ + 12 - B)[0] in SY['LIST_IDS'] + [0x3c2] + list(range(0x329, 0x332)):
        users.append((a_, struct.unpack_from('<H', SIMG, a_ + 12 - B)[0]))
check(users == [(0x08e38bd4, 0x3eb), (0x08e394e4, 0x3c2), (0x08e3bb94, 0x3eb)],
      f"stock: the static image nodes with a bar id: list 67, right-hand 31, main 5 (0x3eb until the main refresh) {[(hex(a), hex(i)) for a, i in users]}")
LS, LZ_, PS, PZ = SY['LB_SLOT'], SY['LB_SZ'], SY['PB_SLOT'], SY['PB_SZ']
FR, FRZ = SY['FILTER_RESERVE']
spans = [(SLOT_, SLOT_ + SZ), (LS, LS + LZ_), (PS, PS + PZ), (FR, FR + FRZ)]
check(LZ_ == 688 * 30 * 2 and PZ == 360 * 246 * 2 and FRZ == 688 * 30 * 2 and all(a_ % 32 == 0 and S1LO <= a_ and b_ <= S1HI for a_, b_ in spans)
      and all(spans[i][1] <= spans[i + 1][0] for i in range(3)) and FR == (S1HI - FRZ) & ~31,
      f"the slots main / list / panel / the Filter's reserve, in order inside the stock main bars' pixels {[(hex(a), hex(b)) for a, b in spans]}")
check(all(pixs(SIMG, i) + 2 * struct.unpack_from('<H', SIMG, 0x08100000 + 44 * i + 4 - B)[0] *
          struct.unpack_from('<H', SIMG, 0x08100000 + 44 * i + 6 - B)[0] <= S1LO or S1HI <= pixs(SIMG, i)
          for i in SY['LIST_IDS'] + [0x3c2]), "no source (list bars, 0x3c2) inside the block")
lsrc = [struct.unpack_from('<I', IMG, SY['LB_SRC'] + 4 * k - B)[0] for k in range(19)]
check(lsrc == [pixs(SIMG, i) for i in SY['LIST_IDS']], "the list bars' source table = their stock pixels")


def expect_rows(iid, rows, w_):
    a_ = pixs(SIMG, iid)
    return b''.join(SIMG[a_ - B + r_ * 2 * w_:a_ - B + (r_ + 1) * 2 * w_] for r_ in rows)


def run_kind(c, id_, rec_, slot_, sz_, w_, h_, last_, want, again, others):
    nw, c.ocbp = len(c.writes), []
    r = c.call(L['mb_lookup'], (id_,), max_steps=3_000_000)
    pix = bytes(c.rb(slot_ + i) for i in range(sz_))
    w2 = [w for w in c.writes[nw:] if not (slot_ <= w[0] < slot_ + sz_) and not (SP - 0x100 <= w[0] < SP)]
    ok = (r == rec_ and pix == want and kept(c) and c.macl == 0x2468 and not PREVSEEN and
          c.read(rec_ + 4, 2) == w_ and c.read(rec_ + 6, 2) == h_ and c.peek32(rec_ + 12) == slot_ and
          c.read(rec_ + 16, 2) == 2 * w_ and c.rb(rec_ + 3) == 2 and c.peek32(rec_ + 20) == 0 and c.rb(rec_ + 24) == 2 and
          c.peek32(rec_ + 32) == slot_ - 0x08100000 and c.peek32(last_) == id_)
    if again:
        ok = ok and len(c.writes) == nw and not c.ocbp
    else:
        ok = ok and c.ocbp == list(range(slot_, slot_ + sz_, 32)) and [w[0] for w in w2] == [last_ & 0x1fffffff] * 2 and \
            [w[2] for w in w2] == [0xffffffff, id_] and sum(1 for w in c.writes[nw:] if slot_ <= w[0] < slot_ + sz_) == sz_ // 4
    for a_, b_, v_ in others:                    # the other slots keep what they hold
        ok = ok and bytes(c.rb(a_ + i) for i in range(0, b_ - a_, 97)) == v_
    return ok, r


c = tcpu()
stub(c, SY['MB_ACC_PREV'], prev_stub)
c.macl = 0x2468
PREVSEEN.clear()
seq = [0x328, 0x3eb, 0x3eb, 0x3c2, 0x3c2, 0x3e1, 0x3f2, ID0 + 4, 0x3e9, 0x3ea, 0x3c2] + list(range(0x3e1, 0x3f3)) + [0x328]
prev_id = None
for step, id_ in enumerate(seq):
    snap = lambda a_, b_: bytes(c.rb(a_ + i) for i in range(0, b_ - a_, 97))
    if id_ == 0x3c2:
        others = [(SLOT_, SLOT_ + SZ, snap(SLOT_, SLOT_ + SZ)), (LS, LS + LZ_, snap(LS, LS + LZ_))]
        ok, r = run_kind(c, id_, SY['PB_REC'], PS, PZ, 360, 246, SY['PB_LAST'], expect_rows(0x3c2, SY['PANEL_ROWS'], 360),
                         id_ == prev_id or c.peek32(SY['PB_LAST']) == 0x3c2, others)
        ok = ok and hashlib.sha256(bytes(c.rb(PS + i) for i in range(PZ))).hexdigest() == SY['PB_EXPECT']
    elif id_ >= ID0:
        others = [(LS, LS + LZ_, snap(LS, LS + LZ_)), (PS, PS + PZ, snap(PS, PS + PZ))]
        ok, r = run_kind(c, id_, SY['MB_REC'], SLOT_, SZ, 688, 30, SY['MB_LAST'], expect(id_ - ID0), False, others)
    else:
        others = [(SLOT_, SLOT_ + SZ, snap(SLOT_, SLOT_ + SZ)), (PS, PS + PZ, snap(PS, PS + PZ))]
        ok, r = run_kind(c, id_, SY['LB_REC'], LS, LZ_, 688, 30, SY['LB_LAST'], expect_rows(id_, SY['LIST_ROWS'], 688),
                         id_ == c.peek32(SY['LB_LAST']), others)
        ok = ok and hashlib.sha256(bytes(c.rb(LS + i) for i in range(LZ_))).hexdigest() == SY['LB_EXPECT'][str(id_)]
    check(ok, f"id {id_:#x} (step {step}): its 30-row image in its slot, the other slots untouched, a repeat writes nothing")
    prev_id = id_
# the composed images: the bar's top edge rows 0 / 1, row 2 four times, then rows 3.. in order (so the screen below y 76
# shows the stock rows 3.. at their stock y: screen y 73 + 6 + (r - 3) = 76 + r); 0x3c2's rounded corner (rows 0 / 1) on top
for iid in SY['LIST_IDS'] + [0x3c2]:
    w_ = 360 if iid == 0x3c2 else 688
    rows = SY['PANEL_ROWS'] if iid == 0x3c2 else SY['LIST_ROWS']
    e_ = expect_rows(iid, rows, w_)
    st = expect_rows(iid, range(len(rows) - 3), w_)
    rl = 2 * w_
    check(e_[:3 * rl] == st[:3 * rl] and all(e_[k * rl:(k + 1) * rl] == st[2 * rl:3 * rl] for k in (3, 4, 5)) and
          e_[6 * rl:] == st[3 * rl:], f"{iid:#x}: rows 0, 1, 2, 2, 2, 2, 3..{len(rows) - 4}: stock rows 3.. keep their screen y")
check(IMG[SY['LB_LAST'] - B:SY['LB_LAST'] + 4 - B] == b'\xff' * 4 and IMG[SY['PB_LAST'] - B:SY['PB_LAST'] + 4 - B] == b'\xff' * 4,
      "the list / panel slots' id words start at -1")
check(IMG[S1LO - B:S1HI - B] == SIMG[S1LO - B:S1HI - B], "the block (the stock main bars' pixels) unchanged in the image")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
