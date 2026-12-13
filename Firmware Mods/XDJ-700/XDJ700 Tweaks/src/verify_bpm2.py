"""verify_bpm2.py <in app> <out app (build_bpm2.py)> --stock <stock 700 app>: the BPM WITH TWO DECIMALS stage, statically
and on the SH-4 interpreter, in both modes (OFF = the stock bottom half, ON = the two-decimal layout).

  S1  bytes: every changed byte is the stage's (its area, the hook words: image lookup, info-bar pool word, touch chain head,
      the settings record chain, the 9 create literals, the move literal; the zero-filled originals; in the Combined chain
      the FINE TEMPO stage's two VAR_BP words, placeholder in the input, VAR_BP in the output - required whenever the
      input holds those placeholders); every node record,
      plane object immediate and touch rows #10..#13 of the image = the input's = the stock app's (OFF is the image)
  G1  the tables: NODE_TAB OFF = the stock record x and the stock image width, ON = the layout (the overview row -16, SYNC
      -16 / MASTER -8 each 8 wider, the BPM frames -16 and 16 wider, the big digits -15); POINT_TAB OFF = the stock
      records (758,112 8x6, 463 / 464), ON 743,98 24x20 ".d"; TOUCH_TAB OFF = the stock words, ON #11 626 w 75, #12 707
      w 75, #13 100 (#10 TIME not in it); PLANE_TAB = the stock x / y; stage 11's QUANTIZE x words and the tempo sign
      bases unchanged
  R1  the switch on the interpreter (bp_info with the stock part, GetNode, SetImage, SetVisible and the mover stubbed):
      OFF -> ON -> OFF -> ON: node boxes (+24 x, +28 x + w), the RAM records' x, the point nodes (box, record, SetImage),
      the redraw mark, the touch words (each line ocbp'd, synco after), the six plane objects moved to (x - 16, y) and
      back to the stock (x, y); after ON -> OFF every node box / record and touch rows #10..#13 = the stock app's; no switch =
      nothing written; a rebuilt panel (the sentinel) gets the nodes again; a refused move is retried next frame
  C1  bp_create / bp_move: ON x - 16 for the call, the caller's params given back, r0 passed; OFF a plain jump
  T1  the tap: OFF rect 699..781 / ON 683..781 x 403..455 (each edge, inside and out), a new touch only (latch 0x1e),
      held = swallowed, other regions / the search keyboard / the Filter keypad (Combined) / a release -> the previous
      head with r4..r7 unchanged; a tap flips WANT, takes the region, packs the record once; BP_LOCK when built with it
  P1  bp_pack / bp_unpack: byte 5 bit 5 = WANT in the current record, every other bit and byte kept, r4..r14 kept, the
      next packer / reader called (r4, r5 unchanged); no record (r5 = 0) -> WANT 0
  L1  image lookup, ids not ours: the same record as the input's lookup
  L2  SYNC (both instant doubles paths), MASTER, frames: OFF = the input's image pixel for pixel (= the stock app's art on
      the stock path) at the stock width / pitch; ON = the input's image through the column maps; each unpacked into the
      class's slot, every written line pushed (ocbp) after its last write, synco, then the slot's tag (the narrow flag in
      it); a second lookup quiet; OFF / ON switches re-unpack
  L3  ".d" ids: 24x20, the point and the small digit from the input's lookup (in both modes)
  D1  the digits: APPLIED 1: BPM x 100 for 3900 random track BPM / tempo pairs in both sets, the hide rules, the
      fallbacks; APPLIED 0: the stock part only; r8..r14, mach / macl kept
  M1  mutations of the output (a cut table byte, a NODE_TAB / TOUCH_TAB / PLANE_TAB value, the pack mask, the unpack bit,
      the tap latch test, the create's DX, the touch ocbp) each fail a check above"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sh4emu

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc
DATA_ROM = (0x08e36fcc, 0x08e7c0f8)
ACC = 0x08b29708
DIR = 0x08100000
KEY = 0xf81f
CPU = sh4emu.profile('routeb')               # cache ops logged
PANEL_TAB = 0x08e384ec
TTAB = 0x080d5d38                            # the touch table: 28 x 20 bytes
TROWS = (TTAB + 20 * 10 - 0x08000000, TTAB + 20 * 14 - 0x08000000)   # rows #10..#13 (TIME, SYNC, MASTER, overview): stock

args = sys.argv[1:]
stock_path = None
if '--stock' in args:
    k = args.index('--stock')
    stock_path = args[k + 1]
    del args[k:k + 2]
assert len(args) == 2 and stock_path, __doc__
inp = open(args[0], 'rb').read()
OUT = open(args[1], 'rb').read()
stock = open(stock_path, 'rb').read()
S = json.load(open(args[1] + '.syms.json'))
bp = S['bp']
L = bp['labels']
fails = 0
QUIET = [False]


def check(c, m):
    global fails
    if QUIET[0]:
        return c
    fails += not c
    print(('  ok   ' if c else '  FAIL ') + m)
    return c


def u16(d, a): return struct.unpack_from('<H', d, a - B)[0]
def u32(d, a): return struct.unpack_from('<I', d, a - B)[0]
def node(d, i): return u32(d, PANEL_TAB + 4 * i) - D


def new_cpu(image):
    c = CPU(bytearray(image))
    c.ram.update({0x0e709f28 + i: v for i, v in enumerate(image[DATA_ROM[0] - B:DATA_ROM[1] - B])})
    return c


NODES = bp['NODE_TAB'][1]                        # [node, rec_ram, x_off, w_off, x_on, w_on]
POINTS = bp['POINT_TAB'][1]                      # [node, rec_ram, [x, y, w, h, id] off, on]
TOUCHES = bp['TOUCH_TAB'][1]                     # [address, off, on]
PLANES = bp['PLANE_TAB'][1]                      # [name, handle, site, imm, x, y]
DX = -16
TEMPO_FIXED = [0x08d4a084, 0x08d4a430]           # the FINE TEMPO stage's VAR_BP words (fresh / recompute block)
HOOKS = bp['HOOKS']


# ================================================================================================ S1 / G1 (static)
def static(out):
    ok = []
    allowed = set()
    for lo, hi in [(bp['AREA'], bp['AREA_END'])] + [(at, at + 4) for at, old, lab in HOOKS] + \
            [tuple(z) for z in bp['ZERO'] + bp['CROSS']['s15c'] + bp['CROSS'].get('s15j', [])]:
        allowed |= set(range(lo - B, hi - B))
    ZR = bp['ZERO'] + bp['CROSS']['s15c']
    n = max(len(inp), len(out))
    diff = [o for o in range(n) if (inp[o] if o < len(inp) else None) != (out[o] if o < len(out) else None)]
    bad = [o for o in diff if o not in allowed]
    gap = [o for o in bad if len(inp) <= o < bp['AREA'] - B]
    bad = [o for o in bad if o not in gap]
    ok.append(check(not bad and not any(out[o] for o in gap),
                    f"S1 {len(diff)} changed bytes, all the stage's (and {len(gap)} zero bytes before its page) "
                    f"{[hex(B + o) for o in bad[:8]]}"))
    ok.append(check(len(out) == bp['AREA_END'] - B and len(inp) <= bp['AREA'] - B, "S1 the image ends at the area's end"))
    tw = bp.get('TEMPO_WORDS', [])
    ok.append(check(len(tw) in (0, 2) and bp['CROSS'].get('s15j', []) == [[w, w + 4] for w, ph in tw] and
                    all(u32(inp, w) == ph and u32(out, w) == bp['VAR_BP'] for w, ph in tw),
                    f"S1 the FINE TEMPO stage's VAR_BP words: " + (', '.join(f'{w:#x} {ph:#x} -> {bp["VAR_BP"]:#x}'
                                                                           for w, ph in tw) if tw else 'none (not given)')))
    # the FINE TEMPO stage rewrites FUN_08d49e68's two range blocks in place, so its VAR_BP words sit at fixed addresses;
    # its placeholder is the word's own address - 3 (the block's MUL[1] byte). An input holding them (the Combined chain)
    # must have had them filled (--tempo), else that stage would keep the fine steps in both modes
    ph_in = [w for w in TEMPO_FIXED if u32(inp, w) == w - 3]
    ok.append(check(sorted(w for w, ph in tw) == ph_in,
                    f"S1 FINE TEMPO placeholders in the input: {[hex(w) for w in ph_in] or 'none'}, filled: "
                    f"{[hex(w) for w, ph in tw] or 'none'}"))
    ok.append(check(all(u32(out, at) == L[lab] and u32(inp, at) == old for at, old, lab in HOOKS) and len(HOOKS) == 15 and
                    {lab for at, old, lab in HOOKS} == {'bp_acc', 'bp_info', 'bp_touch', 'bp_pack', 'bp_unpack', 'bp_create',
                                                         'bp_move'},
                    f"S1 {len(HOOKS)} hook words: lookup, info pass, touch head, record pack / unpack, 9 creates, the move"))
    ok.append(check(len(bp['ZERO']) == 11 and len(bp['CROSS']['s15c']) == 4 and
                    all(not any(out[a - B:b - B]) and any(inp[a - B:b - B]) for a, b in ZR),
                    f"S1 the narrow originals zero-filled: 11 stock images, 4 instant doubles images "
                    f"({sum(b - a for a, b in ZR)} B)"))
    recs = sorted({node(stock, i) for i in range(109)})
    ok.append(check(all(node(out, i) == node(inp, i) == node(stock, i) for i in range(109)) and
                    all(out[r - B:r - B + 24] == inp[r - B:r - B + 24] == stock[r - B:r - B + 24] for r in recs),
                    f"S1 OFF is the image: the 109 info-bar node records = the input's = the stock app's"))
    ok.append(check(out[TTAB - B:TTAB - B + 560] == inp[TTAB - B:TTAB - B + 560] and
                    out[TROWS[0]:TROWS[1]] == stock[TROWS[0]:TROWS[1]],
                    "S1 OFF is the image: the touch table (28 rows) = the input's, rows #10..#13 = the stock app's"))
    ok.append(check(all(u16(out, site) == imm == u16(stock, site) for nm, hv, site, imm, x, y in PLANES) and
                    all(u16(out, a) == v == u16(stock, a) for a, v in bp['LINE_SITES']),
                    "S1 OFF is the image: the plane object x immediates and the position lines' x sites = the stock app's"))
    SYNC_N, MASTER_N, FRAME_N, DIGIT_N = (15, 16, 17, 18), (20, 21, 22, 23), (57, 64), (54, 55, 56, 61, 62, 63)
    WIDE = {**{898 + k: 80 for k in range(4)}, **{890 + k: 80 for k in range(4)}, **{375 + k: 104 for k in range(3)}}
    ROW = (26, 27, 29, 30, 31, 32, 49, 50)
    raw = struct.unpack_from('<' + 'HHIHHHH' * len(NODES), out, bp['NODE_TAB'][0] - B)
    tab = [raw[7 * k:7 * k + 7] for k in range(len(NODES))]
    bad = []
    for (n_, z, rr, xo, wo, xn, wn) in tab:
        r = node(stock, n_)
        x0 = u16(stock, r + 8)
        iid = u32(stock, r + 12)
        w0 = u16(stock, DIR + 44 * iid + 4)
        dx = -16 if n_ in ROW + SYNC_N + FRAME_N else -8 if n_ in MASTER_N else -15 if n_ in DIGIT_N else None
        if z or rr != r + D or xo != x0 or wo != w0 or dx is None or xn != x0 + dx or wn != WIDE.get(iid, w0):
            bad.append(n_)
    ok.append(check(not bad and sorted(t[0] for t in tab) == sorted(ROW + SYNC_N + MASTER_N + FRAME_N + DIGIT_N),
                    f"G1 NODE_TAB {len(tab)} nodes: OFF = the stock x / image width, ON = the overview row -16, SYNC -16, "
                    f"MASTER -8, frames -16 (80 / 104 wide), big digits -15 {bad}"))
    nx = {t[0]: t[5] for t in tab}
    ok.append(check(nx[15] == nx[29] == nx[50] == 626 and nx[15] + 75 + 6 == nx[20] and nx[20] + 75 == 782 and
                    nx[57] + 104 == u16(stock, node(stock, 57) + 8) + 88 and nx[49] + 24 == nx[50],
                    f"G1 ON: SYNC {nx[15]} on the badges' left edge, art 75 + gap 6 -> MASTER {nx[20]} (ends 781 as "
                    f"stock), BPM frame {nx[57]} + 104 = the stock right edge"))
    pt = struct.unpack_from('<' + 'HHI6H6H' * 2, out, bp['POINT_TAB'][0] - B)
    want = []
    for n_, c in ((53, 'A'), (60, 'B')):
        r = node(stock, n_)
        x0, y0, iid = struct.unpack_from('<HHI', stock, r + 8 - B)
        want += [n_, 0, r + D, x0, y0, u16(stock, DIR + 44 * iid + 4), u16(stock, DIR + 44 * iid + 6), iid, 0,
                 743, 98, 24, 20, bp['DOT0'] + (10 if c == 'A' else 0), 0]
    ok.append(check(list(pt) == want and want[3:8] == [758, 112, 8, 6, 463] and want[18:23] == [758, 112, 8, 6, 464],
                    "G1 POINT_TAB: OFF = the stock records (758,112 8x6 463 / 464), ON 743,98 24x20 .d"))
    tt = struct.unpack_from('<' + 'III' * len(TOUCHES), out, bp['TOUCH_TAB'][0] - B)
    tt = [list(tt[3 * k:3 * k + 3]) for k in range(len(TOUCHES))]
    ok.append(check(tt == [[0x080d5e14, 642, 626], [0x080d5e1c, 67, 75], [0x080d5e28, 715, 707], [0x080d5e30, 67, 75],
                           [0x080d5e3c, 116, 100]] and all(u32(stock, a) == o for a, o, w in tt) and
                    [u32(stock, 0x080d5e00 + 4 * k) for k in range(4)] == [191, 341, 68, 53],
                    "G1 TOUCH_TAB: OFF = the stock words, ON #11 626 w 75, #12 707 w 75, #13 100; #10 TIME not in it"))
    pl = struct.unpack_from('<' + 'IHH' * len(PLANES), out, bp['PLANE_TAB'][0] - B)
    ok.append(check([list(pl[3 * k:3 * k + 3]) for k in range(len(PLANES))] ==
                    [[hv, imm & 0xff, y] for nm, hv, site, imm, x, y in PLANES] and
                    [(hv, x, y) for nm, hv, site, imm, x, y in PLANES] ==
                    [(0x0e735620, 116, 407), (0x0e735638, 108, 399), (0x0e73563c, 108, 392), (0x0e735634, 116, 450),
                     (0x0e735624, 116, 443), (0x0e735628, 116, 443)],
                    "G1 PLANE_TAB: the 6 static plane objects' stock x / y (from the immediates)"))
    ok.append(check(len(bp['QX']) == 2 and all(u16(out, a) == v == u16(inp, a) for a, v in bp['QX']) and
                    [v for a, v in bp['QX']] == [352, 408] and
                    all(u16(out, a) == v == u16(stock, a) for a, v in bp['SIGN_BASE']),
                    "G1 stage 11's QUANTIZE x words 352 / 408 and the tempo sign's x bases unchanged"))
    return all(ok)


static(OUT)

# ================================================================================================ the run-time rig
NODE0, VTBL, SETVIS, OBJ0 = 0x0d000000, 0x0d100000, 0x0d200000, 0x0d400000
SETIMG, GETNODE, SCR = 0x08db580a, 0x08db57b4, 0x0e73561c
MOVE, CREATE = bp['MOVE'], bp['CREATE']
COPY, DBG = 0x0c0e6b38, 0x0c0e6ad0


def image_of(rig):
    return rig.image


class Rig:
    def __init__(self, image, move_ret=None):
        self.image = image
        self.c = c = new_cpu(image)
        self.calls = []
        self.move_ret = dict(move_ret or {})
        c.stubs = {bp['QB_INFO'] & 0x1fffffff: self.st_next, GETNODE & 0x1fffffff: self.st_getnode, SETVIS: self.st_vis,
                   SETIMG & 0x1fffffff: self.st_img, MOVE & 0x1fffffff: self.st_move}
        c.write(SCR, 4, 0x0e000000)
        for k in range(128):
            c.write(VTBL + 4 * k, 4, SETVIS if k == 5 else 0x0d300000)
        self.parents = [NODE0 + 0x100 * (120 + k) for k in range(110)]   # node k's own parent: a kind 0x14 group
        for k in range(110):
            a = NODE0 + 0x100 * k
            c.write(a, 4, VTBL)
            c.write(a + 4, 1, 1)
            c.write(a + 8, 4, self.parents[k])
            c.write(self.parents[k] + 4, 1, 0x14)
        self.objs = {}
        for k, (nm, hv, site, imm, x, y) in enumerate(PLANES):
            self.objs[OBJ0 + 0x100 * k] = k
            c.write(hv, 4, OBJ0 + 0x100 * k)
        for i in range(109):                                # the stock boxes, as the constructor builds them
            r = node(stock, i)
            if stock[r - B] != 1:
                continue
            x, y, iid = struct.unpack_from('<HHI', stock, r + 8 - B)
            w, h = u16(stock, DIR + 44 * iid + 4), u16(stock, DIR + 44 * iid + 6)
            for o, v in ((24, x), (26, y), (28, x + w), (30, y + h)):
                c.write(NODE0 + 0x100 * i + o, 2, v)

    def st_next(self, c):
        self.calls.append(('next',))
        c.r[0] = 0

    def st_getnode(self, c):
        c.r[0] = NODE0 + 0x100 * c.r[5]

    def st_vis(self, c):
        self.calls.append(('vis', (c.r[4] - NODE0) // 0x100, c.r[5]))

    def st_img(self, c):
        self.calls.append(('img', c.r[5], c.r[6]))

    def st_move(self, c):
        k = self.objs.get(c.r[4])
        self.calls.append(('move', k, c.read(c.r[15], 4), c.read(c.r[15] + 4, 4)))
        c.r[0] = self.move_ret.pop(k) if k in self.move_ret else 0

    def frame(self, want=None):
        c = self.c
        if want is not None:
            c.write(bp['VAR_BP'], 4, want)
        c.write(COPY + 8, 4, 0)                             # no BPM box: the digit part idle
        self.calls = []
        c.writes, c.cacheops = [], []
        regs = [0x11110000 + k for k in range(16)]
        c.r = regs[:15] + [0x0fff0000]
        c.mach, c.macl = 0x12345678, 0x9abcdef0
        c.call(L['bp_info'], max_steps=400000)
        return c.r[8:15] == regs[8:15] and c.mach == 0x12345678 and c.macl == 0x9abcdef0

    def box(self, i):
        return tuple(self.c.read(NODE0 + 0x100 * i + o, 2) for o in (24, 26, 28, 30))

    def marks(self):
        return {k for k, p in enumerate(self.parents) if self.c.read(p + 0x58, 4)}

    def clear_marks(self):
        for p in self.parents:
            self.c.write(p + 0x58, 4, 0)


def layout_ok(rig, mode, why):
    c = rig.c
    bad = []
    for n_, rr, xo, wo, xn, wn in NODES:
        x, w = (xn, wn) if mode else (xo, wo)
        bx = rig.box(n_)
        if bx[0] != x or bx[2] != x + w or c.read(rr + 8, 2) != x:
            bad.append(n_)
        if not mode:
            r = node(stock, n_)
            if bytes(c.rb(rr + k) for k in range(24)) != stock[r - B:r - B + 24] or \
                    bx[2] - bx[0] != u16(stock, DIR + 44 * u32(stock, r + 12) + 4):
                bad.append(n_)
    for n_, rr, off, on in POINTS:
        x, y, w, h, iid = on if mode else off
        if rig.box(n_) != (x, y, x + w, y + h) or (c.read(rr + 8, 2), c.read(rr + 10, 2), c.read(rr + 12, 4)) != (x, y, iid):
            bad.append(n_)
        if not mode and bytes(c.rb(rr + k) for k in range(24)) != stock[rr - D - B:rr - D - B + 24]:
            bad.append(('rec', n_))
    for a, o, w in TOUCHES:
        if c.read(a, 4) != (w if mode else o):
            bad.append(hex(a))
    if not mode and (bytes(c.rb(TTAB + k) for k in range(560)) != image_of(rig)[TTAB - B:TTAB - B + 560] or
                     bytes(c.rb(B + k) for k in range(*TROWS)) != stock[TROWS[0]:TROWS[1]]):
        bad.append('touch table')
    return check(not bad, f"R1 {why}: node boxes / RAM records / point nodes / touch words "
                          f"{'ON' if mode else 'OFF = the stock app'} {bad[:6]}")


def switch_checks(rig, mode, why):
    c = rig.c
    ok = [layout_ok(rig, mode, why)]
    imgs = [x for x in rig.calls if x[0] == 'img']
    ok.append(check(sorted(imgs) == sorted(('img', n_, (on if mode else off)[4]) for n_, rr, off, on in POINTS),
                    f"R1 {why}: SetImage on the point nodes {imgs}"))
    want = {n_ for n_, *_ in NODES} | {n_ for n_, *_ in POINTS}
    marks = rig.marks()
    ok.append(check(marks == want and all(c.read(rig.parents[n_] + 0x58, 4) == 1 for n_ in want),
                    f"R1 {why}: the redraw mark (+0x58 = 1 of the kind 0x14 ancestor) on each of the {len(want)} moved "
                    f"nodes' own parents, no other {sorted(marks ^ want)[:6]}"))
    tw = {a: max(k for k, w in enumerate(c.writes) if w[0] == a) for a, o, w in TOUCHES if any(x[0] == a for x in c.writes)}
    push = {a: [nw for op, pa, nw in c.cacheops if op == 'ocbp' and pa // 32 == a // 32 and nw > k] for a, k in tw.items()}
    lastp = max([min(v) for v in push.values() if v] or [0])
    sy = [nw for op, pa, nw in c.cacheops if op == 'synco' and nw >= lastp]
    ok.append(check(len(tw) == len(TOUCHES) and all(push.values()) and sy,
                    f"R1 {why}: the {len(tw)} touch words written through P1, each line ocbp'd after, synco after"))
    mv = [x for x in rig.calls if x[0] == 'move']
    ok.append(check(mv == [('move', k, (x + DX) if mode else x, y) for k, (nm, hv, site, imm, x, y) in enumerate(PLANES)] and
                    c.read(bp['PEND'], 4) == 0,
                    f"R1 {why}: the 6 plane objects moved to {'x - 16' if mode else 'the stock x'}, y"))
    ok.append(check(c.read(bp['APPLIED'], 4) == mode, f"R1 {why}: APPLIED = {mode}"))
    return all(ok)


def runtime(image):
    ok = []
    rig = Rig(image)
    kept = rig.frame(0)
    ok.append(check(kept and rig.calls == [('next',)] and not [w for w in rig.c.writes if w[0] < 0x0f000000],
                    "R1 OFF at boot (WANT 0 = APPLIED 0): nothing written, the stock part only"))
    ok.append(layout_ok(rig, 0, 'boot'))
    ok.append(rig.frame(1) and switch_checks(rig, 1, 'OFF -> ON'))
    rig.frame()
    ok.append(check(rig.calls == [('next',)] and not [w for w in rig.c.writes if w[0] < 0x0f000000],
                    "R1 ON, no switch: nothing written"))
    rig.clear_marks()
    ok.append(rig.frame(0) and switch_checks(rig, 0, 'ON -> OFF'))
    rig.clear_marks()
    ok.append(rig.frame(1) and switch_checks(rig, 1, 'OFF -> ON again'))
    rb = Rig(image)                                     # a rebuilt panel (stock boxes), WANT = APPLIED = 1
    rb.c.write(bp['APPLIED'], 4, 1)
    rb.frame(1)
    ok.append(check(all(rb.box(n_)[0] == xn for n_, rr, xo, wo, xn, wn in NODES) and
                    not [x for x in rb.calls if x[0] == 'move'] and all(rb.c.read(a, 4) == o for a, o, w in TOUCHES) and
                    rb.c.read(bp['DBG'] + 4, 4) == 1, "R1 sentinel: a rebuilt panel gets the ON node layout again"))
    rb.frame()
    ok.append(check(rb.c.read(bp['DBG'] + 4, 4) == 1, "R1 sentinel: once"))
    rr_ = Rig(image, move_ret={2: 5})
    rr_.c.write(PLANES[4][1], 4, 0)
    rr_.frame(1)
    mv = [x for x in rr_.calls if x[0] == 'move']
    p1 = rr_.c.read(bp['PEND'], 4)
    rr_.frame()
    mv2 = [x for x in rr_.calls if x[0] == 'move']
    ok.append(check([m[1] for m in mv] == [0, 1, 2, 3, 5] and p1 == 1 << 2 and
                    mv2 == [('move', 2, PLANES[2][4] + DX, PLANES[2][5])] and rr_.c.read(bp['PEND'], 4) == 0 and
                    rr_.c.read(bp['DBG'] + 8, 4) == (2 << 8 | 5),
                    "R1 a refused move (r0 5) retried the next frame, an absent object skipped"))
    return all(ok)


runtime(OUT)


# ================================================================================================ C1
def creates(image):
    ok = []
    c = new_cpu(image)
    seen = []

    def st_create(c):
        seen.append(('create', c.r[4], c.read(c.r[5] + 28, 4), c.read(c.r[5] + 32, 4)))
        c.r[0] = 0x55

    def st_move(c):
        seen.append(('move', c.r[4], c.read(c.r[15], 4), c.read(c.r[15] + 4, 4)))
        c.r[0] = 0x66
    c.stubs = {CREATE & 0x1fffffff: st_create, MOVE & 0x1fffffff: st_move}
    P = 0x0e100000
    for mode in (0, 1):
        c.write(bp['APPLIED'], 4, mode)
        for x in (116, 108, 98, 613, 0):
            seen.clear()
            c.write(P + 28, 4, x)
            c.write(P + 32, 4, 407)
            regs = [0x2000 + k for k in range(16)]
            c.r = regs[:15] + [0x0fff0000]
            r0 = c.call(L['bp_create'], [0x0e735620, P], max_steps=2000)
            ok.append(check(r0 == 0x55 and seen == [('create', 0x0e735620, (x + DX * mode) & 0xffffffff, 407)] and
                            c.read(P + 28, 4) == x and c.r[8:15] == regs[8:15],
                            f"C1 create, mode {mode}, x {x}: called with x {x + DX * mode}, params given back"))
            seen.clear()
            c.r = [0] * 15 + [0x0fff0000 - 16]
            c.write(c.r[15], 4, x)
            c.write(c.r[15] + 4, 4, 408)
            r0 = c.call(L['bp_move'], [0x0d400000], max_steps=2000)
            ok.append(check(r0 == 0x66 and seen == [('move', 0x0d400000, (x + DX * mode) & 0xffffffff, 408)],
                            f"C1 move, mode {mode}, x {x}: the mover gets x {x + DX * mode}"))
    ok.append(check(all(u32(image, a) == L['bp_create'] for a in bp['hooks']['create']) and
                    len(bp['hooks']['create']) == 9 and u32(image, bp['hooks']['move']) == L['bp_move'] and
                    u32(inp, bp['NEEDLE_LIT']) == CREATE, "C1 the 8 overview create literals + the needle's, the move literal"))
    return all(ok)


creates(OUT)

# ================================================================================================ T1
REGION, UISTATE = bp['REGION_VAR'], 0x0ba371d4
TAP = bp['TAP']


def touches(image):
    ok = []
    c = new_cpu(image)
    seen = []
    c.stubs = {bp['TOUCH_PREV'] & 0x1fffffff: lambda c: seen.append(('prev', c.r[4], c.r[5], c.r[6], c.r[7])),
               0x08d69b92: lambda c: seen.append(('pack', c.read(bp['VAR_BP'], 4), c.fpscr & 0x00180000))}
    FLT = bp.get('FILTER')

    def tap(applied, want, x, y, latch=0x1e, touching=1, kbd=0, fmode=0, fedit=0, lock=0):
        c.write(bp['APPLIED'], 4, applied)
        c.write(bp['VAR_BP'], 4, want)
        c.write(REGION, 4, latch)
        c.write(UISTATE + 0x48, 4, kbd)
        c.write(bp['LOCK'], 4, lock)
        c.write(UISTATE, 4, fmode)
        if FLT:
            c.write(FLT['FC'] + FLT['F_EDIT'], 4, fedit)
        seen.clear()
        regs = [0x3000 + k for k in range(16)]
        c.r = regs[:15] + [0x0fff0000]
        c.fpscr = 0x00180001                            # PR / SZ set: the packer must be called with them clear
        c.call(L['bp_touch'], [touching, x, y, 0x0c0e0000], max_steps=5000)
        return list(seen), c.read(bp['VAR_BP'], 4), c.read(REGION, 4), c.r[8:15] == regs[8:15]
    PREV = lambda t, x, y: [('prev', t, x, y, 0x0c0e0000)]
    PACK = lambda v: [('pack', v, 0)]                   # WANT v, FPSCR PR / SZ clear
    for mode, (x0, w) in ((0, TAP['off']), (1, TAP['on'])):
        y0, h = TAP['y'], TAP['h']
        for x, y in ((x0, y0), (x0 + w - 1, y0), (x0, y0 + h - 1), (x0 + w - 1, y0 + h - 1), (x0 + w // 2, y0 + 20)):
            for want in (0, 1):
                s, wv, reg, kept = tap(mode, want, x, y)
                ok.append(check(s == PACK(1 - want) and wv == 1 - want and reg == bp['REG'] and kept,
                                f"T1 mode {mode}, WANT {want}, tap {x},{y}: WANT {wv}, region {reg:#x}, one pack "
                                f"(FPSCR PR / SZ clear)"))
        for x, y in ((x0 - 1, y0 + 5), (x0 + w, y0 + 5), (x0 + 5, y0 - 1), (x0 + 5, y0 + h)):
            s, wv, reg, kept = tap(mode, 0, x, y)
            ok.append(check(s == PREV(1, x, y) and wv == 0 and reg == 0x1e,
                            f"T1 mode {mode}, {x},{y} outside: the previous head"))
        s, wv, reg, kept = tap(mode, 1, x0 + 5, y0 + 5, latch=bp['REG'])
        ok.append(check(s == [] and wv == 1 and reg == bp['REG'], f"T1 mode {mode}, held on the box: swallowed"))
        for latch in (0x1d, 0x20, 0x29, 0x2a):
            s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, latch=latch)
            ok.append(check(s == PREV(1, x0 + 5, y0 + 5) and wv == 0,
                            f"T1 mode {mode}, held on region {latch:#x}: the previous head"))
        s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, touching=0, latch=bp['REG'])
        ok.append(check(s == PREV(0, x0 + 5, y0 + 5) and wv == 0, f"T1 mode {mode}, a release: the previous head"))
        s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, kbd=1)
        ok.append(check(s == PREV(1, x0 + 5, y0 + 5) and wv == 0,
                        f"T1 mode {mode}, the search keyboard up: the previous head"))
        s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, fmode=7)
        ok.append(check(s == PACK(1) and wv == 1, f"T1 mode {mode}, PERFORM (UI mode 7): a switch"))
        if FLT:
            s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, fmode=FLT['FS_MODE'], fedit=1)
            ok.append(check(s == PREV(1, x0 + 5, y0 + 5) and wv == 0,
                            f"T1 mode {mode}, the Filter's BPM keypad up: the previous head"))
            s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, fmode=FLT['FS_MODE'], fedit=0)
            ok.append(check(s == PACK(1) and wv == 1, f"T1 mode {mode}, the Filter screen without its keypad: a switch"))
            s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, fmode=7, fedit=1)
            ok.append(check(s == PACK(1) and wv == 1, f"T1 mode {mode}, the keypad flag outside the Filter: a switch"))
        if bp['BP_LOCK']:
            s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5, lock=1)
            ok.append(check(s == PREV(1, x0 + 5, y0 + 5) and wv == 0, f"T1 mode {mode}, BP_LOCK running: the previous head"))
            s, wv, reg, kept = tap(mode, 0, x0 + 5, y0 + 5)
            ok.append(check(s == PACK(1) and wv == 1 and c.read(bp['LOCK'], 4) == bp['BP_LOCK'],
                            f"T1 mode {mode}, BP_LOCK: a switch locks"))
    s, wv, reg, kept = tap(0, 0, 690, 420)
    ok.append(check(s == PREV(1, 690, 420), "T1 OFF: x 690 (only in the ON box) -> the previous head"))
    return all(ok)


touches(OUT)

# ================================================================================================ P1 (the record)
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec


def record(image):
    ok = []
    c = new_cpu(image)
    seen = []
    c.stubs = {bp['chain']['pack'] & 0x1fffffff: lambda c: seen.append(('pnext',)),
               bp['chain']['unpack'] & 0x1fffffff: lambda c: seen.append(('unext', c.r[4], c.r[5]))}
    rng = random.Random(51)
    bad = 0
    for k in range(200):
        idx = rng.randint(0, 3)
        rec = bytes(rng.randint(0, 255) for _ in range(40))
        want = rng.randint(0, 1)
        c.write(REC_IDX, 4, idx)
        for i, v in enumerate(rec):
            c.write(REC_BUF + 40 * idx + i, 1, v)
        c.write(bp['VAR_BP'], 4, want)
        seen.clear()
        regs = [0x4000 + i for i in range(16)]
        c.r = regs[:15] + [0x0fff0000]
        c.call(L['bp_pack'], max_steps=500)
        got = bytes(c.rb(REC_BUF + 40 * idx + i) for i in range(40))
        exp = bytearray(rec)
        exp[5] = (rec[5] & 0xdf) | want << 5
        bad += not (got == bytes(exp) and seen == [('pnext',)] and c.r[4:15] == regs[4:15])
    ok.append(check(bad == 0, f"P1 bp_pack: 200 random records: byte 5 bit 5 = WANT, the rest kept, r4..r14 kept, "
                              f"the next packer ({bad} bad)"))
    bad = 0
    for b5 in range(256):
        for flag in (0, 1):
            c.write(0x0e200000 + 5, 1, b5)
            c.write(bp['VAR_BP'], 4, 7)
            seen.clear()
            c.r = [0x5a5a0001 + 2 * k for k in range(15)] + [0x0fff0000]   # non-zero, odd: nothing taken from a register
            c.call(L['bp_unpack'], [0x0e200000, flag], max_steps=500)
            bad += not (c.read(bp['VAR_BP'], 4) == ((b5 >> 5) & 1 if flag else 0) and seen == [('unext', 0x0e200000, flag)])
    ok.append(check(bad == 0, f"P1 bp_unpack: byte 5 bit 5 -> WANT, no record -> 0, the next reader with r4 / r5 ({bad} bad)"))
    ok.append(check(u32(image, bp['VAR_BP']) == 0 and u32(image, bp['APPLIED']) == 0,
                    "P1 VAR_BP / APPLIED 0 in the image (OFF until the record says otherwise)"))
    return all(ok)


record(OUT)

# ================================================================================================ L1..L3
CTL = 0x0a8bcdfc + 0x1674
ST = {x['name']: x for x in bp['STORE']}
MAPS = dict(bp['MAPS'], frame=[bp['FRAME_MAP']] * 53)


def look(c, i, ctl=0):
    c.write(CTL, 4, ctl)
    c.r = [0] * 15 + [0x0fff0000]
    c.writes = []
    c.cacheops = []
    return c.call(ACC, [i], max_steps=2000000)


def rec(c, r):
    return dict(w=c.read(r + 4, 2), h=c.read(r + 6, 2), pix=c.peek32(r + 12), pitch=c.read(r + 16, 2),
                fmt=c.rb(r + 24), raw=bytes(c.rb(r + k) for k in range(44)))


def pixels(c, r):
    q = rec(c, r)
    pix, pitch = q['pix'], q['pitch'] or 2 * q['w']
    if pix == 0:
        pix = DIR + c.peek32(r + 32)
    return [[c.read(pix + y * pitch + 2 * x, 2) for x in range(q['w'])] for y in range(q['h'])]


def stock_pixels(i):
    r = DIR + 44 * i
    w, h, off = u16(stock, r + 4), u16(stock, r + 6), u32(stock, r + 32)
    return [list(struct.unpack_from('<%dH' % w, stock, DIR + off + y * 2 * w - B)) for y in range(h)]


def lines_pushed(c, lo, hi, last, tag):
    """every 32-byte line of [lo, hi) ocbp'd after the last write into it, a synco after those, then the tag written
    (-1 before the first pixel)"""
    lastw = {}
    for k, (a, n_, v) in enumerate(c.writes):
        if lo <= a < hi:
            lastw[(a - lo) // 32] = k
    if not lastw:
        return False
    ops = c.cacheops
    tw = [k for k, (a, n_, v) in enumerate(c.writes) if a == last]
    if len(tw) != 2 or c.writes[tw[0]][2] != 0xffffffff or c.writes[tw[1]][2] != tag or tw[0] > min(lastw.values()):
        return False
    pmax = 0
    for line, k in lastw.items():
        p = [nw for op, a, nw in ops if op == 'ocbp' and a == (lo & 0x1fffffff) + 32 * line and nw > k]
        if not p:
            return False
        pmax = max(pmax, min(p))
    return any(op == 'synco' and pmax <= nw <= tw[1] for op, a, nw in ops)


def want_rec(c, i, st, w):
    c.r = [0] * 15 + [0x0fff0000]
    r = c.call(bp['ACC_PREV'], [i], max_steps=2000000)
    raw = bytearray(c.rb(r + k) for k in range(44))
    struct.pack_into('<H', raw, 4, w)
    struct.pack_into('<H', raw, 16, 2 * w)
    struct.pack_into('<I', raw, 12, st['slot'])
    struct.pack_into('<I', raw, 32, st['slot'] - DIR)
    return bytes(raw)


def slot_quiet(c, st):
    return not [w for w in c.writes if st['slot'] <= w[0] < st['slot'] + 2 * st['w1'] * st['h'] or w[0] == st['last']]


def images(image, full=True):
    ok = []
    ci, co = new_cpu(inp), new_cpu(image)
    if full:
        ids = sorted(set(list(range(0, 4100, 7)) + list(range(360, 400)) + list(range(880, 910)) +
                         list(range(bp['DOT0'] - 6, bp['DOT0'] + 26))) - set(range(bp['DOT0'], bp['DOT0'] + 20)) -
                     set(range(375, 378)) - set(range(890, 894)) - set(range(898, 902)))
        same = []
        for i in ids:
            a, b = look(ci, i), look(co, i)
            if a != b or (a and rec(ci, a)['raw'] != rec(co, b)['raw']):
                same.append(i)
        ok.append(check(not same, f"L1 {len(ids)} other ids: the input's record {same[:8]}"))
        ok.append(check(all(look(ci, bp['DOT0'] + k) == 0 for k in range(20)), "L1 the input's lookup has no .d ids"))
    stock_seen = {}
    for mode in ((0, 1) if full else (0,)):
        co.write(bp['APPLIED'], 4, mode)
        for name, base, n_, ctls in (('sync', 898, 4, (0, 4)), ('master', 890, 4, (0,)), ('frame', 375, 3, (0,))):
            st = ST[name]
            w = st['w1'] if mode else st['w0']
            for ctl in ctls:
                for k in range(n_ if full else 1):
                    i = base + k
                    src = pixels(ci, look(ci, i, ctl))
                    want = [[row[m[x]] for x in range(len(m))] for row, m in zip(src, MAPS[name])] if mode else src
                    r = look(co, i, ctl)
                    q = rec(co, r)
                    got = pixels(co, r)
                    tag = co.peek32(st['last'])
                    pushed = lines_pushed(co, st['slot'], st['slot'] + 2 * st['w1'] * 53, st['last'], tag)
                    wr = want_rec(co, i, st, w)
                    look(co, i, ctl)
                    r2 = look(co, i, ctl)
                    is_stock = not mode and (tag & 0x7f) < n_          # the chain gave the stock source (not instant doubles)
                    stock_seen[name] = stock_seen.get(name, 0) + is_stock
                    ok.append(check(q['w'] == w and q['h'] == 53 and q['pitch'] == 2 * w and q['fmt'] == 2 and got == want
                                    and q['pix'] == st['slot'] and r == st['rec'] and q['raw'] == wr and pushed and r2 == r
                                    and slot_quiet(co, st) and pixels(co, r2) == want and (tag & 0x80) == (0 if mode else 0x80)
                                    and (not is_stock or got == stock_pixels(i)),
                                    f"L2 {'ON' if mode else 'OFF'} {name} {i} (control {ctl}): {q['w']}x{q['h']} pitch "
                                    f"{q['pitch']}, pixels = {'the map of the input' if mode else 'the input'}"
                                    f"{' = the stock app' if is_stock else ''}, tag {tag:#x}, pushed {pushed}, a second "
                                    f"lookup quiet"))
    if not full:
        return all(ok)
    ok.append(check(stock_seen == {'sync': 4, 'master': 4, 'frame': 3},
                    f"L2 OFF: the stock path of every class compared with the stock app's art {stock_seen}"))
    for name, a_, b_ in (('sync', 898, 899), ('master', 891, 893), ('frame', 375, 377)):
        res = True
        for mode, i in ((0, a_), (1, a_), (0, a_), (1, b_), (0, b_), (0, a_)):
            co.write(bp['APPLIED'], 4, mode)
            src = pixels(ci, look(ci, i))
            res &= pixels(co, look(co, i)) == ([[row[m[x]] for x in range(len(m))] for row, m in zip(src, MAPS[name])]
                                               if mode else src)
        ok.append(check(res, f"L2 {name}: OFF / ON / OFF / ON / OFF switches (two images) re-unpack the one slot right"))
    DX_, DY_ = bp['DOT_DIGIT_AT']
    PX_, PY_ = bp['DOT_POINT_AT']
    st = ST['dot']
    for mode in (1, 0):
        co.write(bp['APPLIED'], 4, mode)
        bad = []
        for k in range(20):
            i = bp['DOT0'] + k
            c_ = 'A' if k >= 10 else 'B'
            small = 530 + (c_ == 'A') + 2 * (k % 10)
            point = 463 if c_ == 'A' else 464
            sp, pp = pixels(ci, look(ci, small)), pixels(ci, look(ci, point))
            want = [[KEY] * 24 for _ in range(20)]
            for y in range(20):
                for x in range(16):
                    if sp[y][x] != KEY:
                        want[DY_ + y][DX_ + x] = sp[y][x]
            for y in range(6):
                for x in range(8):
                    if pp[y][x] != KEY:
                        want[PY_ + y][PX_ + x] = pp[y][x]
            r = look(co, i)
            q = rec(co, r)
            got = pixels(co, r)
            pushed = lines_pushed(co, st['slot'], st['slot'] + 960, st['last'], k)
            wr = want_rec(co, small, st, 24)
            r2 = look(co, i)
            if not (q['w'] == 24 and q['h'] == 20 and q['pitch'] == 48 and q['fmt'] == 2 and got == want and pushed and
                    r2 == r and r == st['rec'] and q['raw'] == wr and slot_quiet(co, st)):
                bad.append(i)
        ok.append(check(not bad, f"L3 {'ON' if mode else 'OFF'}: the 20 .d ids 24x20, point + small digit from the input's "
                                 f"lookup, record, pushed, quiet {bad}"))
    return all(ok)


images(OUT)

# ================================================================================================ D1 (the digits)
BIG = {'A': [511 + 2 * d for d in range(10)], 'B': [510 + 2 * d for d in range(10)]}
SMALL = {'A': [531 + 2 * d for d in range(10)], 'B': [530 + 2 * d for d in range(10)]}
BASE = {'A': 52, 'B': 59}
DOT = {'A': bp['DOT0'] + 10, 'B': bp['DOT0']}


def digits(image):
    ok = []
    rig = Rig(image)
    rig.frame(1)
    cp = rig.c

    def run(state, b10, p, org):
        cp.write(COPY + 8, 4, state)
        cp.write(COPY + 60, 4, b10 & 0xffffffff)
        cp.write(DBG, 4, p & 0xffffffff)
        cp.write(DBG + 4, 4, org)
        rig.calls = []
        regs = [0x11110000 + k for k in range(16)]
        cp.r = regs[:15] + [0x0fff0000]
        cp.mach, cp.macl = 0x12345678, 0x9abcdef0
        cp.call(L['bp_info'], max_steps=200000)
        return list(rig.calls), cp.r[8:15] == regs[8:15] and cp.mach == 0x12345678 and cp.macl == 0x9abcdef0

    def expect(state, b100):
        c = 'A' if state == 3 else 'B'
        h, t, o, d1, d2 = b100 // 10000 % 10, b100 // 1000 % 10, b100 // 100 % 10, b100 // 10 % 10, b100 % 10
        base = BASE[c]
        e = [('next',)]
        e += [('vis', base + 4, 1), ('img', base + 4, BIG[c][h])] if h else [('vis', base + 4, 0)]
        e += [('vis', base + 3, 1), ('img', base + 3, BIG[c][t])] if h or t else [('vis', base + 3, 0)]
        e += [('vis', base + 2, 1), ('img', base + 2, BIG[c][o]), ('vis', base + 1, 1), ('img', base + 1, DOT[c] + d1),
              ('vis', base, 1), ('img', base, SMALL[c][d2])]
        return e

    rng = random.Random(7100)
    bad, nk, n_ = [], 0, 0
    for state in (3, 1, 2):
        for _ in range(1300):
            bpm100 = rng.randint(2000, 30000)
            t = rng.randint(-1600, 1600) if rng.random() < 0.9 else rng.choice([-10000, 0, 10000, -800, 800])
            p = bpm100 * (t + 10000)
            got, kept = run(state, (p + 50000) // 100000, p, bpm100)
            n_ += 1
            nk += kept
            if got != expect(state, (p + 5000) // 10000):
                bad.append((state, bpm100, t))
    ok.append(check(not bad, f"D1 ON: {n_} BPM / tempo pairs in sets A / B / B-master: digits of (P + 5000) / 10000 {bad[:4]}"))
    ok.append(check(nk == n_, "D1 r8..r14, mach and macl kept"))
    for state, bpm100, t, want in ((1, 9995, 0, 9995), (3, 12800, 0, 12800), (1, 12000, -10000, 0), (2, 17499, 3, 17504),
                                   (3, 64000, 10000, 128000), (1, 12000, -140, 11832)):
        p = bpm100 * (t + 10000)
        got, kept = run(state, (p + 50000) // 100000, p, bpm100)
        ok.append(check(got == expect(state, want) and kept,
                        f"D1 ON track {bpm100 / 100:.2f} tempo {t / 100:+.2f} %: {want / 100:.2f}"))
    for state, b10, p, org, why in ((1, 1280, 12800 * 10000, 0xffff, 'bpm100 none'), (3, 1280, 12800, 12800, 'state-4 P'),
                                    (1, 1280, 12900 * 10000, 12900, 'stale P'), (2, 1235, 123494500, 12349, 'P edge')):
        got, kept = run(state, b10, p, org)
        b100 = (p + 5000) // 10000 if why == 'P edge' else 10 * b10
        ok.append(check(got == expect(state, b100) and kept, f"D1 ON {why}: {b100 / 100:.2f}"))
    for state, b10 in ((0, 1280), (4, 1280), (1, -1), (3, -1)):
        got, kept = run(state, b10, 12800 * 10000, 12800)
        ok.append(check(got == [('next',)] and kept, f"D1 ON state {state}, B10 {b10}: the stock part only"))
    rig.frame(0)
    bad = 0
    for state in (3, 1, 2):
        for bpm100 in (12000, 9995, 17499):
            p = bpm100 * 9860
            got, kept = run(state, (p + 50000) // 100000, p, bpm100)
            bad += not (got == [('next',)] and kept)
    ok.append(check(bad == 0, "D1 OFF: the stock part's one-decimal digits stand (no digit written)"))
    return all(ok)


digits(OUT)


# ================================================================================================ M1 (mutations)
def mutant(desc, patch, fn):
    m = bytearray(OUT)
    patch(m)
    QUIET[0] = True
    try:
        res = fn(bytes(m))
    except Exception:                                   # an emulator error counts as caught
        res = False
    QUIET[0] = False
    check(not res, f"M1 mutant caught: {desc}")


def find16(m, lo, hi, w):
    hits = [a for a in range(lo, hi, 2) if u16(m, a) == w]
    assert hits, (hex(w), hex(lo))
    return hits[0]


def put16(m, a, v): struct.pack_into('<H', m, a - B, v)
def put32(m, a, v): struct.pack_into('<I', m, a - B, v)


cut0 = bp['CUTS']['sync'][0]
mutant("the SYNC cut table: row 30's a -> 0", lambda m: m.__setitem__(cut0 + 60 - B, 0),
       lambda im: images(im, full=False))
mutant("the SYNC class's block width 4 -> 3", lambda m: put32(m, ST['sync']['desc'] + 44, 3), lambda im: images(im, full=False))
mutant("the frame class's cut table 0 (no cut)", lambda m: put32(m, ST['frame']['desc'] + 40, 0), lambda im: images(im, full=False))
mutant("NODE_TAB node 15 OFF w 72 -> 80", lambda m: struct.pack_into('<H', m, bp['NODE_TAB'][0] + 10 - B, 80), runtime)
mutant("TOUCH_TAB #13 ON 100 -> 116", lambda m: put32(m, bp['TOUCH_TAB'][0] + 4 * 12 + 8, 116), runtime)
mutant("PLANE_TAB waveform y 407 -> 408", lambda m: struct.pack_into('<H', m, bp['PLANE_TAB'][0] + 6 - B, 408), runtime)
mutant("bp_pack `and #223` -> `and #255`", lambda m: put16(m, find16(m, L['bp_pack'], L['bp_unpack'], 0xc9df), 0xc9ff), record)
mutant("bp_unpack reads bit 6", lambda m: put16(m, find16(m, L['bp_unpack'], L['bp_unpack'] + 24, 0x4001), 0x4009), record)
mutant("bp_touch latch test 0x1e -> 0x1f",
       lambda m: put16(m, find16(m, L['bp_touch'], L['bp_touch'] + 24, 0x881e), 0x881f), touches)
mutant("bp_create's x not given back", lambda m: put16(m, find16(m, L['bp_create'], L['bp_create'] + 50, 0x7110), 0x7100),
       creates)
mutant("the ocbp of the touch words dropped",
       lambda m: put16(m, find16(m, L['bp_rtouch'], L['bp_rtouch'] + 40, 0x06a3), 0x0009), runtime)



def bsr_to(m, lo, hi, target):
    """the first `bsr target` in [lo, hi)"""
    for a in range(lo, hi, 2):
        w = u16(m, a)
        d = w & 0xfff
        if w >> 12 == 0xb and a + 4 + 2 * (d - 0x1000 if d & 0x800 else d) == target:
            return a
    raise AssertionError(hex(lo))


mutant("bp_unpack: the no-record clear `mov #0,r3` dropped",
       lambda m: put16(m, find16(m, L['bp_unpack'], L['bp_unpack'] + 8, 0xe300), 0x0009), record)
mutant("bp_touch: the FPSCR PR / SZ clear `and r14,r0` dropped",
       lambda m: put16(m, find16(m, L['bp_touch'], L['bp_pack'], 0x20e9), 0x0009), touches)
mutant("bp_relayout: the node loop's redraw mark dropped",
       lambda m: put16(m, bsr_to(m, L['bp_relayout'], L['bp_ploop'], L['bp_mark']), 0x0009), runtime)
mutant("bp_relayout: the point loop's redraw mark dropped",
       lambda m: put16(m, bsr_to(m, L['bp_ploop'], L['bp_mark'], L['bp_mark']), 0x0009), runtime)

print(f"RESULT verify_bpm2: {'PASS' if not fails else 'FAIL'} ({fails} failing)")
sys.exit(1 if fails else 0)
