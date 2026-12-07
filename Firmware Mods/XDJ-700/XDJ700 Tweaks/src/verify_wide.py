"""verify_wide.py <narrow app (s19)> <wide app (wd19)> <stages dir> [--quick] [--mutate] [--ks <Key Shift app>] [-j N]

WIDE DETAIL WAVEFORM (build_wide.py) against its input, on the SH-4 interpreter:

static
  S1  the byte diff narrow -> wide = the stage's recorded writes (SITES + CROSS + OWN), every recorded range differs
  S2  no aligned word of the wide app still holds the old main canvas / strips / DCOLS / PCOLS / ZMAP addresses
  S3  both surfaces as made: main refresh x 99, y 170, width 536; PERFORM refresh x 99, width 536 (decoded)
  S4  the blit jumps go to d_blit / p_blit; the cave's copy xb_copy (both paths: 32-bit and 16-bit moves) copies exactly
      rows x 536 px and writes nothing else
  S5  the RGB / 3Band configs (s04 d_cfg, s07 p_cfg): bottom row 70 x 0x430, row step -0x430; the strips in the free RAM gap,
      the main canvas inside the stock buffer (ends <= 0x0c0cca2c)
  S6  (--ks) Key Shift's own main surface: x 99, width 536, its clear rect 536 x 143
  S7  by value, the stock constants the MK2 port hides on screen (no dynamic check can see them): the cue routines' and
      loop markers' last column 533 (13 sites), the strip overlays' 268 pairs
dynamic (the whole main rasterizer FUN_08dc39b6 and the PERFORM rasterizer FUN_08dc2754, blue path, the MK2 markers of s14:
memory cues, the deck cue point above / below, the 8 hot cue letters from the 8-cue table, loop shading, the beat grid):
  D1  differential: the wide canvas = the narrow canvas, column for column, at three alignments (left edges together,
      right edges together, playheads together), every row - so the scale, the grid, the markers and their edge clips,
      the shading and the playhead line are the stock's, 34 columns more of them
  D2  the surface after the copy = the canvas (536 x 143 / 536 x 72)
  D3  the PERFORM canvas rows 0..70 = the main canvas rows 0..70 (P55: the upper half, pixel-exact) wherever the stock's
      are equal (the loop marker at column 0 is the PERFORM rasterizer's own, stock too)
  D4  every write (and every stub memset / memcpy) inside the canvases, strips, surface, stack, or a place the narrow app
      writes too (its DCOLS / PCOLS / ZMAP mapped to the relocated ones)
  cases: zooms 0..4 x CENTER / LEFT mid track, the track start (CENTER, LEFT), the track end (--quick: 2 cases)
--mutate: each mutant of the wide app must fail (static and / or the quick dynamic set)
"""
import sys, os, struct, json, random, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from multiprocessing import get_context

B = 0x08000000
DATA_ROM = (0x08e36fcc, 0x08e7c0f8)
DATA_RAM = 0x0e709f28
WF, ZOOM = 0x0ba3c050, 0x0c0e6b7c
DATA, FLAGS, GRID = 0x0d000000, 0x0d100000, 0x0d200000
SURF = 0x0e000000
STACK = (0x0ff00000, 0x0fff0000)
MEMSET, MEMCPY, LOCK, UNLOCK, LOOKUP = 0x08e1d954, 0x08e1d2e0, 0x08c2c8e4, 0x08c2c984, 0x08b29708
IMGREC = 0x0d300000
COUNT = 20000
MAIN_ENTRY, PERF_ENTRY = 0x08dc39b6, 0x08dc2754
P_CANVAS = 0x0c09408c
STOCK_BUF_END = 0x0c0cca2c

NARROW = dict(W=504, ROW=0x3f0, HALF=250, MAIN=0x0c0a6fbc, STRIPS=(0x0c0a5c0c, 0x0c0cca2c))


def u16(img, a): return struct.unpack_from('<H', img, a - B)[0]
def u32(img, a): return struct.unpack_from('<I', img, a - B)[0]
def s8(x): return x - 256 if x & 0x80 else x


FAILS = []


def check(ok, msg):
    if not ok:
        FAILS.append(msg)
        if not QUIET:
            print('FAIL', msg)
    return ok


QUIET = False


# ------------------------------------------------------------------------------------------------ the rig
def geom(wide, SY=None):
    if not wide:
        g = dict(NARROW)
    else:
        G = SY['GEOM']
        g = dict(W=G['W'], ROW=G['ROW'], HALF=G['HALF'], MAIN=G['MAIN'], STRIPS=tuple(SY['STRIPS']))
    g['L'] = {1: g['HALF'], 2: g['HALF'] // 2}
    return g


def cue_layout(pe, l, ws):
    """realistic marker load (<= 10 memory cues + the deck cue point, the 8 hot cue letters), spread over the window
    and its edges; columns relative to the playhead"""
    mem = [(pe + l * (k * 57 - 262) + k % 3, k % 9) for k in range(8)] + [(pe + l * 240, 4), (pe + l * 263, 6)]   # 263: past the clips
    deck = pe + l * 41 + 1
    lets = [pe + l * c + 1 for c in (-245, -150, 255, -80, -10, 60, 130, 257)]               # C, H near the right edge
    return mem, deck, lets


def run_job(job):
    """job = (img path or bytes key, wide flag, entry, pe, zoom, ws, rows, s14 syms subset, mutation) -> result dict"""
    path, wide, entry, pe, zoom, ws, rows, s14, mut, gm = job
    from sh4emu import CPU
    img = bytearray(open(path, 'rb').read())
    for a, data in mut:
        img[a - B:a - B + len(data)] = data
    W, ROW = gm['W'], gm['ROW']
    c = CPU(img)
    d = img[DATA_ROM[0] - B:DATA_ROM[1] - B]
    c.ram.update({DATA_RAM + i: v for i, v in enumerate(d)})
    l = 1 << (4 - zoom)
    for e in range(COUNT):
        h = 1 + (e * 7 + (e >> 3)) % 60 if e % 97 else 0
        c.ram[DATA + 2 * e] = h; c.ram[DATA + 2 * e + 1] = (e >> 5) % 9
        f = (0x10 if e % 400 < 60 else 0) | (0x08 if 2000 <= e % 6000 < 2600 else 0)
        c.ram[FLAGS + 8 * e] = f
        c.ram[GRID + e] = (1 + (e // 75) % 4) if e % 75 == 0 else 0
    mem, deck, lets = cue_layout(gm['PE_W'], l, ws)       # the same entries in both apps (the wide run's position)
    for e, col in mem:
        if 0 <= e < COUNT:
            c.ram[FLAGS + 8 * e] |= 1
            c.poke32(FLAGS + 8 * e + 4, col)
    if 0 <= deck < COUNT:
        c.ram[FLAGS + 8 * deck] |= 6
    pe_w, lw = gm['PE_W'], 1 << (4 - zoom)
    for k, rel in enumerate((259, 260, 261, 262)):   # past the box / item clips, inside the stock routine's: every stock
        e = pe_w + lw * rel                        # image kind once (hot cue triangles bits 0..3, the cue point above /
        if 0 <= e < COUNT:                         # below), its drawing kept in the strips' rows (533 + 4 < 536)
            c.wb(FLAGS + 8 * e + 2, c.rb(FLAGS + 8 * e + 2) | 1 << k)
    e = pe_w + lw * 264
    if 0 <= e < COUNT:
        c.ram[FLAGS + 8 * e] |= 6
    for k in range(3):                         # the stock flag builder's hot cue A..C bits (cue list family): stock images
        if 0 <= lets[k] < COUNT:               # the MK2 port erases (ERASE / region maps); C is not in the 8-cue table
            c.ram[FLAGS + 8 * lets[k]] |= 0x20 << k    # (a stale stock bit: its image erased, no box)
            c.wb(FLAGS + 8 * lets[k] + 2, c.rb(FLAGS + 8 * lets[k] + 2) | 1 << k)   # the stock hot cue triangle (byte +2 bits 0..3)
    c.poke32(WF, COUNT); c.write(WF + 4, 2, 0)
    c.poke32(WF + 0x2ee10, FLAGS); c.poke32(WF + 0x2ee14, GRID); c.poke32(WF + 0x2ee18, DATA)
    c.poke32(ZOOM, pe); c.poke32(ZOOM + 4, COUNT)
    c.poke32(ZOOM + 0x48, 1); c.poke32(ZOOM + 0x4c, 0); c.poke32(ZOOM + 0x50, zoom)
    c.poke32(0x0e736270, gm['LOOPT']); c.poke32(0x0e734e00, 1)
    c.poke32(0x0e736160, 0x5ada); c.poke32(0x0e735fb8, 0x5adb)
    c.wb(s14['WS'], ws)
    c.wb(s14['MASK'], 0xfb); c.poke32(s14['ENTOK'], 0); c.poke32(s14['HAVE'], 1)
    for k, e in enumerate(lets):
        ms = -(-max(e, 0) * 20 // 3)
        assert ms * 3 // 20 == max(e, 0)
        c.poke32(s14['MSTAB'] + 4 * k, ms)
    stubw = []

    def memset(cc):
        stubw.append((cc.r[4], cc.r[6]))
        for i in range(cc.r[6]):
            cc.wb(cc.r[4] + i, cc.r[5])
        cc.r[0] = cc.r[4]

    def memcpy(cc):
        stubw.append((cc.r[4], cc.r[6]))
        for i in range(cc.r[6]):
            cc.wb(cc.r[4] + i, cc.rb(cc.r[5] + i))
        cc.r[0] = cc.r[4]

    def lock(cc):
        cc.poke32(cc.r[5], SURF); cc.poke32(cc.r[6], 2 * W)
        cc.r[0] = 0

    def unlock(cc):
        cc.r[0] = 0

    def lookup(cc):
        i = cc.r[4]
        rec = IMGREC + (i & 0xfff) * 0x40
        cc.write(rec + 4, 2, 16); cc.write(rec + 6, 2, 10); cc.poke32(rec + 12, rec + 0x1000000)
        for k in range(160):
            cc.write(rec + 0x1000000 + 2 * k, 2, (i * 131 + k * 7) & 0xffff)
        cc.r[0] = rec
    c.stubs = {MEMSET: memset, MEMCPY: memcpy, LOCK: lock, UNLOCK: unlock, LOOKUP: lookup}
    c.ram.update({SURF + i: 0xa5 for i in range(rows * 2 * W)})      # a row the copy misses shows (D2)
    c.r = [0] * 15 + [STACK[1]]
    c.fpscr = 0x00080001
    t = time.time()
    err = None
    try:
        c.call(entry, max_steps=12000000)
    except Exception as ex:                      # a mutant may crash the rasterizer: reported as a failure
        err = f"{type(ex).__name__}: {ex} pc {c.pc:#x}"
    base = gm['MAIN'] if entry == MAIN_ENTRY else P_CANVAS

    def grab(b):
        raw = bytes(c.rb(b + i) for i in range(rows * 2 * W))
        return [list(struct.unpack_from('<%dH' % W, raw, r * 2 * W)) for r in range(rows)]
    canvas = grab(base)
    surface = grab(SURF)
    # + s14's per-frame Z blocks (DZ / PZ / ZEV: the item list holds the window's markers, 34 columns more of them)
    regions = [(P_CANVAS, gm['MAIN'] + 143 * ROW), gm['STRIPS'], (SURF, SURF + rows * 2 * W), STACK, (IMGREC, IMGREC + 0x2000000),
               (s14['DZ'], s14['DZ'] + s14['ZBSIZE']), (s14['PZ'], s14['PZ'] + s14['ZBSIZE']), (s14['ZEV'], s14['ZEV'] + s14['ZEVSIZE'])]
    other = set()
    for a, n, _ in c.writes:
        for x in range(a, a + n):
            if not any(lo <= x < hi for lo, hi in regions):
                other.add(x)
    for a, n in stubw:
        a &= 0x1fffffff
        if not any(lo <= a and a + n <= hi for lo, hi in regions):
            other.update(range(a, a + n))
    return dict(canvas=canvas, surface=surface, other=other, err=err, steps=c.steps, dt=time.time() - t)


# ------------------------------------------------------------------------------------------------ the cases
FULL_CASES = [(z, ws, 'mid') for z in range(5) for ws in (1, 2)] + [(2, 1, 'start'), (2, 2, 'start'), (3, 1, 'end'), (1, 2, 'end'),
                                                                   (2, 1, 'loop'), (4, 2, 'loop')]
QUICK_CASES = [(2, 1, 'loop'), (0, 2, 'end')]


def pe_of(where, zoom):
    l = 1 << (4 - zoom)
    return {'mid': 9000, 'loop': 9000, 'start': 100 * l, 'end': COUNT - 150 * l}[where]


def jobs_for(case, narrow_p, wide_p, gn, gw, s14, mut, which):
    """which: 'w' (wide runs), 'n' (narrow runs)"""
    zoom, ws, where = case
    l = 1 << (4 - zoom)
    pw = pe_of(where, zoom)
    lt = int(where == 'loop')
    Ln, Lw = gn['L'][ws], gw['L'][ws]
    out = []
    for entry, rows in ((MAIN_ENTRY, 143), (PERF_ENTRY, 72)):
        if which == 'w':
            out.append(((case, 'w', entry, 0), (wide_p, True, entry, pw, zoom, ws, rows, s14, mut, dict(gw, PE_W=pw, L=None, LOOPT=lt))))
        else:
            for off in OFFS(Ln, Lw):
                pn = pw + (Ln - Lw - off) * l
                out.append(((case, 'n', entry, off), (narrow_p, False, entry, pn, zoom, ws, rows, s14, (), dict(gn, PE_W=pw, L=None, LOOPT=lt))))
    return out


def OFFS(Ln, Lw):
    return (0, -34, Ln - Lw)


def compare(case, R, gn, gw, SY, tag=''):
    """R: key -> result; the D1..D4 checks for one case"""
    zoom, ws, where = case
    Ln, Lw = gn['L'][ws], gw['L'][ws]
    name = f"{tag}zoom {zoom} {'CENTER' if ws == 1 else 'LEFT'} {where}"
    ok = True
    for entry, rows, scr in ((MAIN_ENTRY, 143, 'main'), (PERF_ENTRY, 72, 'PERFORM')):
        rw = R[(case, 'w', entry, 0)]
        if not check(rw['err'] is None, f"{name} {scr}: the wide run stopped: {rw['err']}"):
            ok = False
            continue
        CW = rw['canvas']
        ok &= check(rw['surface'] == CW, f"{name} {scr}: D2 the surface is not the canvas" +
                    (f" (first row {next(r for r in range(rows) if rw['surface'][r] != CW[r])})" if rw['surface'] != CW else ''))
        for off in OFFS(Ln, Lw):
            rn = R[(case, 'n', entry, off)]
            if rn['err']:
                check(False, f"{name} {scr}: the narrow run stopped: {rn['err']}"); ok = False
                continue
            CN = rn['canvas']
            lo, hi = {0: (0, 487), -34: (12, 499)}.get(off, (12, 487))
            ph = off == Ln - Lw and off not in (0, -34)
            bad = []
            for cn in range(lo, hi + 1):
                cw = cn - off
                if not 0 <= cw < 2 * gw['HALF']:
                    continue
                if not ph and (abs(cn - Ln) <= 1 or abs(cw - Lw) <= 1):
                    continue
                for r in range(rows):
                    if CW[r][cw] != CN[r][cn]:
                        bad.append((cw, r))
                        break
            ok &= check(not bad, f"{name} {scr}: D1 at offset {off}: {len(bad)} wide columns differ from the stock's "
                                 f"(first {bad[:4]})")
            # D4: writes outside the known regions only where the narrow app writes too (tables mapped)
        mapped = set()
        for off in OFFS(Ln, Lw):
            for x in R[(case, 'n', entry, off)]['other']:
                mapped.add(MAP(x, SY))
        extra = rw['other'] - mapped - EXTRA(SY)
        ok &= check(not extra, f"{name} {scr}: D4 {len(extra)} bytes written outside the canvases / strips / surface and "
                               f"not by the stock app either (first {sorted(hex(x) for x in extra)[:6]})")
    # D3: the PERFORM half = the main view's upper rows 0..70, except where the stock's differ too (a loop marker the
    # PERFORM rasterizer draws on its own: column 0 with the loop on), mapped at the two edge alignments
    m, p = R[(case, 'w', MAIN_ENTRY, 0)], R[(case, 'w', PERF_ENTRY, 0)]
    if m['err'] is None and p['err'] is None:
        dw = {c for r in range(71) for c in range(2 * gw['HALF']) if m['canvas'][r][c] != p['canvas'][r][c]}
        dn = set()
        for off, (lo, hi) in ((0, (0, 487)), (-34, (12, 499))):
            mn, pn = R[(case, 'n', MAIN_ENTRY, off)], R[(case, 'n', PERF_ENTRY, off)]
            if mn['err'] is None and pn['err'] is None:
                dn |= {c - off for r in range(71) for c in range(lo, hi + 1) if mn['canvas'][r][c] != pn['canvas'][r][c]}
        ok &= check(dw == dn, f"{name}: D3 the PERFORM half differs from the main view's upper rows at columns "
                              f"{sorted(dw)[:8]}, the stock's at {sorted(dn)[:8]} (P55 upper half)")
    return ok


def MAP(x, SY):
    """a narrow-app address -> the wide app's (the relocated column / region tables)"""
    D0, P0, Z0 = SY['DCOLS0'], SY['PCOLS0'], SY['ZMAP0']
    if D0 <= x < D0 + 84:
        return SY['DCOLS'] + x - D0
    if P0 <= x < P0 + 84:
        return SY['PCOLS'] + x - P0
    if Z0 <= x < Z0 + 64:
        return SY['ZMAP'] + x - Z0
    if Z0 + 64 <= x < Z0 + 128:
        return SY['ZMAP'] + 68 + x - Z0 - 64
    return x


def EXTRA(SY):
    return set(range(SY['DCOLS'] + 84, SY['DCOLS'] + 88)) | set(range(SY['PCOLS'] + 84, SY['PCOLS'] + 88)) | \
        set(range(SY['ZMAP'] + 64, SY['ZMAP'] + 68)) | set(range(SY['ZMAP'] + 132, SY['ZMAP'] + 136))


# ------------------------------------------------------------------------------------------------ static
def static(narrow, wide, SY, S04, S07, ks=None):
    G = SY['GEOM']
    ROW, W, HALF, X = G['ROW'], G['W'], G['HALF'], G['X']
    ok = check(len(narrow) == len(wide), "S1 the image grew / shrank")
    rec = set()
    for lo, hi in SY['SITES'] + SY['OWN'] + [r for v in SY['CROSS'].values() for r in v]:
        rec.update(range(lo, hi))
    diff = {i + B for i in range(min(len(narrow), len(wide))) if narrow[i] != wide[i]}
    stray = sorted(diff - rec)
    ok &= check(not stray, f"S1 {len(stray)} changed bytes outside the recorded writes (first {[hex(x) for x in stray[:6]]})")
    for lo, hi in SY['SITES'] + [r for v in SY['CROSS'].values() for r in v]:
        ok &= check(any(x in diff for x in range(lo, hi)), f"S1 recorded write {lo:#x}..{hi:#x} changes nothing")
    # S2
    old = [G['MAIN0']] + list(G['STRIP0'].values())
    tabs = ((SY['DCOLS0'], 84), (SY['PCOLS0'], 84), (SY['ZMAP0'], 128))
    hits = [B + 4 * i for i, (v,) in enumerate(struct.iter_unpack('<I', bytes(wide[:len(wide) & ~3]))) if v in old or any(lo <= v < lo + n for lo, n in tabs)]
    ok &= check(not hits, f"S2 old canvas / strip / table addresses still in the app at {[hex(x) for x in hits[:6]]}")
    # S3 surfaces
    def imm_at(a, hi8):
        w = u16(wide, a)
        return s8(w & 0xff) if w >> 8 == hi8 else None
    def movw_val(a, rn):
        w = u16(wide, a)
        if w >> 8 != 0x90 | rn:
            return None
        return u16(wide, a + 4 + 2 * (w & 0xff))
    def movl_val(a, rn):
        w = u16(wide, a)
        if w >> 8 != 0xd0 | rn:
            return None
        return u32(wide, ((a + 4) & ~3) + 4 * (w & 0xff))
    mx, my = imm_at(0x08dc48f2, 0xe9), imm_at(0x08dc48fc, 0x79)
    ok &= check((mx, None if mx is None or my is None else mx + my, movw_val(0x08dc48f4, 13), u16(wide, 0x08dc48f8))
                == (X, 170, W, 0x0009), f"S3 main surface: x {mx}, y {None if mx is None or my is None else mx + my}, "
                f"width {movw_val(0x08dc48f4, 13)} (want x {X}, y 170, width {W})")
    px = imm_at(0x08dc25b6, 0xe8)
    ok &= check((px, movl_val(0x08dc25c2, 6), u16(wide, 0x08dc25c4)) == (X, W, 0x0009),
                f"S3 PERFORM surface: x {px}, width {movl_val(0x08dc25c2, 6)} (want x {X}, width {W})")
    # S4 the blit jumps
    lab = SY['labels']
    ok &= check(movl_val(0x08dc408e, 0) == lab['d_blit'] and u16(wide, 0x08dc4090) == 0x402b,
                "S4 the main renderer's copy does not jump to d_blit")
    ok &= check(movl_val(0x08dc2db8, 0) == lab['p_blit'] and u16(wide, 0x08dc2dba) == 0x402b,
                "S4 the PERFORM renderer's copy does not jump to p_blit")
    ok &= xb_test(wide, lab, W, ROW)
    # S5
    ok &= check(u32(wide, S04['d_cfg']) == 70 * ROW and u32(wide, S04['d_cfg'] + 8) == -ROW & 0xffffffff and
                u32(wide, S07['p_cfg']) == 70 * ROW and u32(wide, S07['p_cfg'] + 8) == -ROW & 0xffffffff,
                "S5 the RGB / 3Band configs' bottom row / row step are not 70 x row / -row")
    ok &= check(u32(wide, 0x08dc3b4c) == 143 * ROW and u32(wide, 0x08dc2830) == 72 * ROW and
                u32(wide, 0x08dc3b48) == G['MAIN'] and G['MAIN'] == P_CANVAS + 72 * ROW and
                G['MAIN'] + 143 * ROW <= STOCK_BUF_END, "S5 the canvases (sizes / bases) are not back to back in the stock buffer")
    s0, s1 = SY['STRIPS']
    ok &= check(0x09516ee0 <= s0 and s1 <= 0x09520000 and s1 - s0 == 3 * 5 * ROW, "S5 the strips are not in the free RAM gap")
    ok &= consts(wide, SY)
    if ks is not None:
        ok &= ks_check(ks, len(wide), X, W)
    return ok


# the stock routines' constants the MK2 port makes invisible on screen (S7): the per-column cue routines' last column (their
# images are all erased by mk_zpost's region maps: items + ERASE columns) and the two strip overlays' pair counts (the
# strips hold nothing after the erase) - kept in step with the geometry, checked by value
LAST_SITES = (0x08dc41e6, 0x08dc42be, 0x08dc438a, 0x08dc4476, 0x08dc454a, 0x08dc4668, 0x08dc473a,
              0x08dc2f12, 0x08dc2fec, 0x08dc30ba, 0x08dc31d2, 0x08dc3cf2, 0x08dc2ac2)


def consts(wide, SY):
    G = SY['GEOM']
    W, LAST = G['W'], G['LAST']
    S14L = json.load(open(os.path.join(SDIR, 's14_markers.bin.syms.json')))['labels']
    bad = []
    for a in LAST_SITES:                                # mov #2,rn / shll8 rn / add #i,rn = 512 + i
        w = u16(wide, a)
        if not (w >> 12 == 7 and 512 + s8(w & 0xff) == LAST):
            bad.append(f"{a:#x} last column {512 + s8(w & 0xff)}")
    pp = S14L['mk_ppost']
    if [x for x in range(pp, pp + 0x80, 2) if u16(wide, x) == 0xec00 | W // 8] == [] or \
            (u16(wide, 0x08dc3f56), u16(wide, 0x08dc3f5a), u16(wide, 0x08dc2ce0)) != (0xe700 | W // 8, 0x4708, 0x4c08):
        bad.append(f"the strip overlays' pair count is not {W // 2} (main mov #{W // 8},r7 / shll2, mk_ppost mov #{W // 8},r12 / shll2)")
    return check(not bad, f"S7 {'; '.join(bad[:4])}")


def xb_test(img, lab, W, ROW):
    from sh4emu import CPU
    ok = True
    for surf, pitch in ((0x0e000000, 2 * W), (0x0e000002, 2 * W), (0x0e000000, 2 * W + 6)):
        c = CPU(bytearray(img))
        src = 0x0c000000
        for r in range(5):
            for x in range(W):
                c.write(src + r * ROW + 2 * x, 2, (r * 977 + x * 31) & 0xffff)
        for r in range(6):
            for x in range(-2, W + 2):
                c.write(surf + r * pitch + 2 * x, 2, 0xdead)
        c.writes = []
        c.r = [0] * 15 + [STACK[1]]
        c.call(lab['xb_copy'], args=(src, surf, pitch, 4), max_steps=100000)
        got = [[c.read(surf + r * pitch + 2 * x, 2) for x in range(W)] for r in range(5)]
        want = [[(r * 977 + x * 31) & 0xffff for x in range(W)] for r in range(4)] + [[0xdead] * W]
        outside = [a for a, n, _ in c.writes if not any(surf + r * pitch <= a and a + n <= surf + r * pitch + 2 * W for r in range(4))]
        ok &= check(got == want and not outside, f"S4 xb_copy (surface {surf:#x}, pitch {pitch}): copy wrong or "
                                                f"{len(outside)} writes outside the rows")
    return ok


def ks_check(ks, start, X, W):
    """Key Shift's KEY SHIFT view makes the main renderer's surface itself (wc_create): x, y 64, width; and its clear rect"""
    hw = [u16(ks, a) for a in range(B + start, B + len(ks) - 1, 2)]
    hits = []
    for i in range(len(hw) - 6):
        if hw[i] >> 8 == 0xe0 and hw[i + 1] == 0x1f07 and hw[i + 2] == 0xe040 and hw[i + 3] == 0x1f08 and \
                hw[i + 4] >> 8 == 0x90 and hw[i + 5] == 0x81f4:
            a = B + start + 2 * (i + 4)
            hits.append((s8(hw[i] & 0xff), u16(ks, a + 4 + 2 * (hw[i + 4] & 0xff))))
    words = [v for (v,) in struct.iter_unpack('<I', bytes(ks[start & ~3:len(ks) & ~3]))]
    return check(hits == [(X, W)] and (W | 143 << 16) in words and (504 | 143 << 16) not in words,
                 f"S6 Key Shift's main surface (x, width) {hits}, want [({X}, {W})], clear rect {W} x 143")


# ------------------------------------------------------------------------------------------------ main
def dynamic(narrow_p, wide_p, SY, s14, cases, pool, mut=(), ncache=None, tag=''):
    gn, gw = geom(False), geom(True, SY)
    js = []
    for case in cases:
        js += jobs_for(case, narrow_p, wide_p, gn, gw, s14, mut, 'w')
        if ncache is None or (case, 'n') not in ncache:
            js += jobs_for(case, narrow_p, wide_p, gn, gw, s14, mut, 'n')
    keys = [k for k, _ in js]
    res = pool.map(run_job, [j for _, j in js])
    R = dict(zip(keys, res))
    if ncache is not None:
        for case in cases:
            if (case, 'n') in ncache:
                R.update(ncache[(case, 'n')])
            else:
                ncache[(case, 'n')] = {k: v for k, v in R.items() if k[0] == case and k[1] == 'n'}
    ok = True
    for case in cases:
        ok &= compare(case, R, gn, gw, SY, tag)
    return ok, R


def main():
    global QUIET
    args = sys.argv[1:]
    quick = '--quick' in args
    mutate = '--mutate' in args
    jn = 8
    ks = None
    if '-j' in args:
        jn = int(args[args.index('-j') + 1])
    if '--ks' in args:
        ks = open(args[args.index('--ks') + 1], 'rb').read()
    pos = [a for i, a in enumerate(args) if not a.startswith('-') and not (i and args[i - 1] in ('-j', '--ks'))]
    narrow_p, wide_p, sdir = pos[:3]
    SY = json.load(open(wide_p + '.syms.json'))
    S04 = json.load(open(os.path.join(sdir, 's04_rgb.bin.syms.json')))
    S07 = json.load(open(os.path.join(sdir, 's07_perform.bin.syms.json')))
    S14 = json.load(open(os.path.join(sdir, 's14_markers.bin.syms.json')))
    S12 = json.load(open(os.path.join(sdir, 's12_wcp.bin.syms.json')))
    s14 = dict(MASK=S14['MASK'], MSTAB=S14['MSTAB'], HAVE=S14['HAVE'], ENTOK=S14['ENTOK'], WS=S12['WS'], DZ=S14['DZ'],
               PZ=S14['PZ'], ZEV=S14['ZEV'], ZBSIZE=S14['ZB']['SIZE'], ZEVSIZE=8 * (16 + S14['ZITEMS']))
    narrow, wide = open(narrow_p, 'rb').read(), open(wide_p, 'rb').read()
    t0 = time.time()
    static(narrow, wide, SY, S04, S07, ks)
    cases = QUICK_CASES if quick else FULL_CASES
    ncache = {}
    with get_context('fork').Pool(jn) as pool:
        ok, R = dynamic(narrow_p, wide_p, SY, s14, cases, pool, ncache=ncache)
        sw = [v['steps'] for k, v in R.items() if k[1] == 'w' and k[2] == MAIN_ENTRY]
        sn = [v['steps'] for k, v in R.items() if k[1] == 'n' and k[2] == MAIN_ENTRY]
        base_fails = list(FAILS)
        if base_fails:
            print(f"verify_wide: FAILED {len(base_fails)}")
            for f in base_fails[:20]:
                print('  ', f)
            sys.exit(1)
        print(f"verify_wide: static S1..S7{'' if ks else ' (no S6: no --ks)'} OK; dynamic {len(cases)} cases x (main + PERFORM) x 3 alignments OK "
              f"(main rasterizer steps wide {min(sw)}..{max(sw)} vs stock {min(sn)}..{max(sn)}), {time.time() - t0:.0f} s")
        if not mutate:
            print("verify_wide: ALL OK")
            return
        QUIET = True
        muts = mutants(wide, SY, S04, S14)
        survived = []
        qcache = {}
        for name, patch in muts:
            FAILS.clear()
            m = bytearray(wide)
            for a, data in patch:
                m[a - B:a - B + len(data)] = data
            static(narrow, bytes(m), SY, S04, S07, None)
            if not FAILS:
                dynamic(narrow_p, wide_p, SY, s14, QUICK_CASES, pool, mut=patch, ncache=qcache, tag='[mut] ')
            print(f"  mutant {name}: {'caught (' + FAILS[0][:90] + ')' if FAILS else 'SURVIVED'}")
            if not FAILS:
                survived.append(name)
        FAILS.clear()
        if survived:
            print(f"verify_wide: {len(survived)} mutant(s) SURVIVED: {survived}")
            sys.exit(1)
        print(f"verify_wide: ALL OK, {len(muts)} mutants caught, {time.time() - t0:.0f} s")


def mutants(wide, SY, S04, S14):
    def h(a, v): return (a, struct.pack('<H', v & 0xffff))
    def l(a, v): return (a, struct.pack('<I', v & 0xffffffff))
    def imm(a, v): return h(a, (u16(wide, a) & 0xff00) | (v & 0xff))
    G, lab, L14 = SY['GEOM'], SY['labels'], S14['labels']
    d_blit = lab['d_blit']
    mrow = [x for x in range(d_blit, d_blit + 16, 2) if u16(wide, x) == 0xe78f]       # mov #-113,r7 (143 rows)
    assert len(mrow) == 1
    zp = L14['mk_zpost']
    zadd = [x for x in range(zp, L14['zf_l'], 2) if u16(wide, x) in (0x7444, 0x7544)]
    assert len(zadd) == 3, zadd
    s12 = json.load(open(os.path.join(SDIR, 's12_wcp.bin.syms.json')))['labels']
    return [
        ('main HALF 267 -> 266', [h(SY['D_HALF'], 266)]),
        ('PERFORM HALF 267 -> 266', [h(SY['P_HALF'], 266)]),
        ('main grid line row 14 -> 13', [imm(0x08dc3e48, 58)]),
        ('main mirror dst step +0x430 -> +0x434', [imm(0x08dc3f28, 52)]),
        ('box clip column + 8 < 534 -> < 524 (za_l)', [imm(L14['za_l'] + 0x1e, -16)]),
        ('item clip 525 -> 505', [h(L14['U_491'], 505)]),
        ('main cue routine last column 533 -> 541 at 0x8dc41e6', [imm(0x8dc41e6, 29)]),
        ('main cue routine last column 533 -> 541 at 0x8dc42be', [imm(0x8dc42be, 29)]),
        ('main cue routine last column 533 -> 541 at 0x8dc438a', [imm(0x8dc438a, 29)]),
        ('main cue routine last column 533 -> 541 at 0x8dc4476', [imm(0x8dc4476, 29)]),
        ('main cue routine last column 533 -> 541 at 0x8dc454a', [imm(0x8dc454a, 29)]),
        ('main cue routine last column 533 -> 541 at 0x8dc4668', [imm(0x8dc4668, 29)]),
        ('main cue routine last column 533 -> 541 at 0x8dc473a', [imm(0x8dc473a, 29)]),
        ('PERFORM cue routine last column 533 -> 541 at 0x8dc2f12', [imm(0x8dc2f12, 29)]),
        ('PERFORM cue routine last column 533 -> 541 at 0x8dc2fec', [imm(0x8dc2fec, 29)]),
        ('PERFORM cue routine last column 533 -> 541 at 0x8dc30ba', [imm(0x8dc30ba, 29)]),
        ('PERFORM cue routine last column 533 -> 541 at 0x8dc31d2', [imm(0x8dc31d2, 29)]),
        ('PERFORM cue routine strip row 4 -> 0x11c0', [imm(0x08dc2f46, 18)]),
        ('ERASE bytes 67 -> 65 (mk_zpost)', [imm(L14['ze_nb'] + 4, 65)]),
        ('region map lower +68 -> +66 (one of 3)', [imm(zadd[1], 66)]),
        ('d_blit 143 -> 142 rows', [imm(mrow[0], -114)]),
        ('xb_copy row step 0x430 -> 0x3f0', [h(lab['XB_row'], 0x3f0)]),
        ('strip A literal of the cue routine one row down', [l(0x08dc4468, G['STRIP']['A'] + G['ROW'])]),
        ('PERFORM overlay pairs 268 -> 264 (mk_ppost)', [h(next(x for x in range(L14['mk_ppost'], L14['mk_ppost'] + 0x80, 2)
                                                             if u16(wide, x) == 0xec00 | (G['W'] // 8)), 0xec00 | (G['W'] // 8 - 1))]),
        ('LEFT playhead line one column left (W_off_l)', [h(s12['W_off_l'], 2 * (G['HALF'] // 2 - 2))]),
        ('PERFORM surface width 536 -> 504', [l(SY['P_W'], 504)]),
        ('main surface x 99 -> 100', [imm(0x08dc48f2, 100)]),
        ('s04 d_cfg row step -> -0x434', [l(S04['d_cfg'] + 8, -0x434)]),
    ]


if __name__ == '__main__':
    SDIR = [a for i, a in enumerate(sys.argv[1:]) if not a.startswith('-') and not (i and sys.argv[i] in ('-j', '--ks'))][2]
    main()
