"""verify_wide.py <narrow app (s19)> <wide app (wd19)> <stages dir> [--quick] [--mutate] [--ks <Key Shift app>] [-j N]

WIDE DETAIL WAVEFORM (build_wide.py) against its input, on the SH-4 interpreter:

static
  S1  the byte diff narrow -> wide = the stage's recorded writes (SITES + CROSS + OWN), every recorded range differs
  S2  no aligned word of the wide app still holds the old main canvas / strips addresses
  S3  both surfaces as made: main refresh x 99, y 170, width 536; PERFORM refresh x 99, width 536 (decoded)
  S4  the blit jumps go to d_blit / p_blit; the cave's copy xb_copy (both paths: 32-bit moves 4 a loop, and 16-bit moves)
      copies exactly rows x 536 px and writes nothing else
  S5  the RGB / 3Band configs (s04 d_cfg, s07 p_cfg): bottom row 70 x 0x430, row step -0x430; the strips in the free RAM gap,
      the main canvas inside the stock buffer (ends <= 0x0c0cca2c)
  S6  (--ks) Key Shift's own main surface: x 99, width 536, its clear rect 536 x 143
  S7  by value, the stock constants the MK2 port hides on screen (no dynamic check can see them): the cue routines' and
      loop markers' last column 533 (13 sites), their strip row 4 / -row steps and strip literals (the routines are no
      longer called since stage 14's cue walk: kept in step), the strip overlays' 268 pairs (skipped: in step), the strips'
      memsets 0 bytes (no reader), stage 12's window literals -> stage 14's mk_qwd / mk_qwp (-> qw_win), the cue walk's
      item clip 525
  S8  the 14 beat-grid / tick line loops (packer call hoisted): each tail is the stock tail rearranged; each loop, from its
      top to its tail's end, on the narrow (stock) and the wide app from the same random registers and FPSCR: the same
      writes in the same order, the same r0..r15, PR, T and FPSCR at the exit
  S9  gs_scan (both sites): the hook jumps to it; every window edge around 0 and count (distinct nonzero grid bytes), then
      random scans (count, n incl. n <= 0 and INT_MIN, s around both ends, grid densities, negative bytes) from the hook to the scan's end on the narrow (stock scan) and the wide app: the same
      grid byte in r13 / r12, the same r9..r13 / r15 / PR, no writes
dynamic (the whole main rasterizer FUN_08dc39b6 and the PERFORM rasterizer FUN_08dc2754, blue path, the MK2 markers of s14:
memory cues, the deck cue point above / below, the 8 hot cue letters from the 8-cue table, loop shading, the beat grid):
  D1  differential: the wide canvas = the narrow canvas, column for column, at three alignments (left edges together,
      right edges together, playheads together), every row - so the scale, the grid, the markers and their edge clips,
      the shading and the playhead line are the stock's, 34 columns more of them
  D2  the surface after the copy = the canvas (536 x 143 / 536 x 72)
  D3  the PERFORM canvas rows 0..70 = the main canvas rows 0..70 (P55: the upper half, pixel-exact) wherever the stock's
      are equal (the loop marker at column 0 is the PERFORM rasterizer's own, stock too)
  D4  every write (and every stub memset / memcpy) inside the canvases, strips, surface, stack, or a place the narrow app
      writes too (stage 14's column tables stay where it put them)
  D5  D1..D4 again with gs_scan's two exits through stubs that set r1..r8 and r14 to junk (r0 to the return address): the
      registers gs_scan leaves different from the stock scan are dead after it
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
    """a narrow-app address -> the wide app's: the same (stage 14's cue walk keeps nothing per column, its column tables
    are not relocated)"""
    assert 'DCOLS0' not in SY and 'ZMAP' not in SY
    return x


def EXTRA(SY):
    return set()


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
    hits = [B + 4 * i for i, (v,) in enumerate(struct.iter_unpack('<I', bytes(wide[:len(wide) & ~3]))) if v in old]
    ok &= check(not hits, f"S2 old canvas / strip addresses still in the app at {[hex(x) for x in hits[:6]]}")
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
    ok &= grid_test(narrow, wide, SY, GRID_N)
    ok &= gs_test(narrow, wide, SY, GS_N)
    if ks is not None:
        ok &= ks_check(ks, len(wide), X, W)
    return ok


# the stock routines' constants the MK2 port makes invisible on screen (S7): the per-column cue routines' last column, strip
# row 4, row steps and strip literals (no longer called: stage 14 walks the cues itself) and the two strip overlays' pair
# counts (skipped: stage 14's post-passes come back after them) - kept in step with the geometry, checked by value
LAST_SITES = (0x08dc41e6, 0x08dc42be, 0x08dc438a, 0x08dc4476, 0x08dc454a, 0x08dc4668, 0x08dc473a,
              0x08dc2f12, 0x08dc2fec, 0x08dc30ba, 0x08dc31d2, 0x08dc3cf2, 0x08dc2ac2)
ROW4_SITES = (0x08dc4218, 0x08dc42e8, 0x08dc43b4, 0x08dc44a0, 0x08dc4574, 0x08dc4690, 0x08dc4782,
              0x08dc2f46, 0x08dc3016, 0x08dc30e4, 0x08dc31fe)
NROW_SITES = (0x08dc4298, 0x08dc4364, 0x08dc4430, 0x08dc4522, 0x08dc45fc, 0x08dc4710, 0x08dc4802,
              0x08dc2fc6, 0x08dc3094, 0x08dc3162, 0x08dc3276)
STRIP_LITS = dict(A=(0x08dc3b54, 0x08dc4010, 0x08dc4468, 0x08dc4764), B=(0x08dc3b60, 0x08dc400c, 0x08dc4754, 0x08dc4a20),
                  P=(0x08dc2838, 0x08dc2eac, 0x08dc3194, 0x08dc32ac))
STRIP_MEMSETS = ((0x08dc39e0, 0x08dc39e8), (0x08dc39f6, 0x08dc39fc), (0x08dc277c, 0x08dc2786))   # mov #i / shll8 / add #j


def consts(wide, SY):
    G = SY['GEOM']
    W, LAST = G['W'], G['LAST']
    S14L = json.load(open(os.path.join(SDIR, 's14_markers.bin.syms.json')))['labels']
    bad = []
    for a in LAST_SITES:                                # mov #2,rn / shll8 rn / add #i,rn = 512 + i
        w = u16(wide, a)
        if not (w >> 12 == 7 and 512 + s8(w & 0xff) == LAST):
            bad.append(f"{a:#x} last column {512 + s8(w & 0xff)}")
    for a in ROW4_SITES:                                # mov #i,rn / shll8 / add #-64: strip row 4
        w = u16(wide, a)
        if not (w >> 12 == 0xe and (s8(w & 0xff) << 8) - 64 == 4 * G['ROW']):
            bad.append(f"{a:#x} strip row 4 {(s8(w & 0xff) << 8) - 64:#x}")
    for a in NROW_SITES:                                # mov #-4 / shll8 / add #i: -row
        w = u16(wide, a)
        if not (w >> 12 == 7 and -0x400 + s8(w & 0xff) == -G['ROW']):
            bad.append(f"{a:#x} row step {-0x400 + s8(w & 0xff):#x}")
    for k, lits in STRIP_LITS.items():
        for a in lits:
            if u32(wide, a) != G['STRIP'][k]:
                bad.append(f"{a:#x} strip {k} literal {u32(wide, a):#x}")
    for m, ad in STRIP_MEMSETS:                         # the strips' memset length 0: nothing reads them
        n = u16(wide, m) >> 8 & 15
        if not (u16(wide, m) >> 12 == 0xe and u16(wide, m) & 0xff == 0 and u16(wide, ad) == 0x7000 | n << 8 and
                [x for x in range(m + 2, ad, 2) if u16(wide, x) == 0x4018 | n << 8]):
            bad.append(f"{m:#x} strip memset length not 0")
    if (u16(wide, 0x08dc3f56), u16(wide, 0x08dc3f5a), u16(wide, 0x08dc2ce0)) != (0xe700 | W // 8, 0x4708, 0x4c08):
        bad.append(f"the strip overlays' pair count is not {W // 2} (main mov #{W // 8},r7 / shll2, PERFORM shll2)")
    S12L = json.load(open(os.path.join(SDIR, 's12_wcp.bin.syms.json')))['labels']
    if (u32(wide, 0x08dc3a60), u32(wide, 0x08dc27e8), u32(wide, S14L['K_qw'])) != (S14L['mk_qwd'], S14L['mk_qwp'], S12L['qw_win']):
        bad.append("stage 12's window literals do not reach qw_win through stage 14's mk_qwd / mk_qwp")
    if (u32(wide, S14L['K_clip']), u16(wide, S14L['U_491'])) != (LAST - 8, LAST - 8):
        bad.append(f"the item clips (cue walk {u32(wide, S14L['K_clip'])}, mk_item {u16(wide, S14L['U_491'])}) are not {LAST - 8}")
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


# ------------------------------------------------------------------------------------------------ grid speed-ups
PACKER = 0x08db6cd4
GRID_N, GS_N = 6, 1500              # random register sets per grid loop (S8), random scans per gs_scan site (S9)
M32 = 0xffffffff


def grid_test(narrow, wide, SY, trials):
    """S8: the hoisted grid loops against the stock ones"""
    from sh4emu import CPU
    rnd = random.Random(11)
    loops = SY['GRID_LOOPS']
    ok = check(len(loops) == 14 and len({s for top, s in loops}) == 14, f"S8 {len(loops)} grid loops recorded, want 14")
    cn, cw = CPU(bytearray(narrow)), CPU(bytearray(wide))
    bad = []
    for top, s in loops:
        t = [u16(narrow, s + 2 * i) for i in range(7)]
        rx, rc, rs, rm = t[1] >> 8 & 15, t[2] >> 8 & 15, t[3] >> 4 & 15, t[4] >> 4 & 15
        rj = u16(narrow, s - 4) >> 8 & 15
        if [u16(wide, s + 2 * i) for i in range(7)] != [t[0], t[4], t[6], t[1], t[2], 0x8ffc, t[3]]:
            bad.append(f"{top:#x}: the tail is not the stock tail rearranged")
            continue
        for k in range(trials):
            regs = [rnd.getrandbits(32) for _ in range(16)]
            regs[rj], regs[15] = PACKER, STACK[1]
            regs[rx] = 0x0c000000 + 2 * rnd.randrange(0x40000)
            regs[rc] = rnd.choice((1, 2, 7, 12, 71))
            regs[rs] = rnd.choice((-SY['GEOM']['ROW'], SY['GEOM']['ROW'], 2, -2, 0, 0x2e10)) & M32
            regs[rm] = rnd.choice((0xffe7ffff, rnd.getrandbits(32)))
            fp, T = rnd.choice((0x00040001, 0x00080001, 0x000c0001, 0x00180001, 0x00100000)), rnd.getrandbits(1)
            outs = []
            for c in (cn, cw):
                c.ram, c.writes, c.trace, c.steps = {}, [], [], 0
                c.r, c.fpscr, c.T, c.pr, c.pc = list(regs), fp, T, 0x0c7fff00, top
                try:
                    while c.pc != s + 14:
                        c.step()
                        if c.steps > 20000:
                            raise RuntimeError('no exit')
                    outs.append((list(c.r), c.pr, c.T, c.fpscr, list(c.writes)))
                except Exception as ex:
                    outs.append(f"{type(ex).__name__}: {ex}")
            if outs[0] != outs[1]:
                bad.append(f"{top:#x} (count {regs[rc]}, step {regs[rs]:#x}, fpscr {fp:#x}): exit state / writes differ")
                break
    return ok & check(not bad, f"S8 grid loops: {'; '.join(bad[:3])}")


def gs_test(narrow, wide, SY, nscan):
    """S9: gs_scan against the stock scan, at both sites"""
    from sh4emu import CPU
    rnd = random.Random(13)
    GBUF, SP = 0x0d200000, STACK[1] - 0x100
    lab = SY['labels']
    ok = True
    cn, cw = CPU(bytearray(narrow)), CPU(bytearray(wide))
    for k, g in sorted(SY['GS_SITES'].items()):
        hook, ret, rs, rr = g['hook'], g['ret'], g['s'], g['r']
        ent = lab['gs%s_scan' % k[0]]
        ok &= check([u16(wide, hook + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009] and
                    u32(wide, hook + 8) == ent and u32(wide, lab['gs%s_ret' % k[0]]) == ret,
                    f"S9 gs {k}: the hook {hook:#x} does not jump to gs_scan {ent:#x} / its exit is not {ret:#x}")
        bad, st = [], [0, 0]
        # every window edge first (s - n/2 and s - n/2 + n around 0 and count), on a grid of distinct nonzero bytes (a
        # byte read past either end shows), then random scans
        edge = [(count, n, s) for count in (-1, 0, 1, 2, 3, 5, 17) for n in (-1, 0, 1, 2, 3, 4, 5)
                for s in sorted({-3, -2, -1, 0, 1, 2, count - 2, count - 1, count, count + 1, count + 2, count + n // 2})]
        for it in range(len(edge) + nscan):
            if it < len(edge):
                count, n, s = edge[it]
                buf = [1 + (i * 37) % 254 for i in range(400)]
            else:
                count = rnd.choice([-5, 0, 1, 2, 3, 5, 17, 100, 540000, 0x7fffffff])
                n = rnd.choice([-0x80000000, -3, 0, 1, 1, 1, 2, 3, 4, 5, 8, 16, 16, 32, 64])
                if count > 400:
                    s = rnd.choice([rnd.randint(-80, 380), count - rnd.randint(-80, 80) if count < 0x7fff0000 else rnd.randint(380, 9999)])
                else:
                    s = rnd.randint(-80, max(count, 0) + 80)
                dens = rnd.choice([0.0, 0.05, 0.3, 1.0])
                buf = [(rnd.choice((1, 2, 3, 4, 0x7f, 0x80, 0xff)) if rnd.random() < dens else 0) for _ in range(400)]
            regs = [rnd.getrandbits(32) for _ in range(16)]
            regs[15], regs[rs] = SP, s & M32
            outs = []
            for j, c in enumerate((cn, cw)):
                c.ram, c.writes, c.trace, c.steps = {}, [], [], 0
                c.poke32(WF, count & M32)
                c.poke32(WF + 0x2ee14, (GBUF + 128 - s) & M32)      # grid index s at GBUF + 128
                c.ram.update((GBUF + i, v) for i, v in enumerate(buf))
                c.poke32(SP + 16, n & M32)
                c.r, c.pr, c.pc, c.T = list(regs), 0x0c7fff00, hook, 0
                try:
                    while c.pc != ret:
                        c.step()
                        if c.steps > 20000:
                            raise RuntimeError('no exit')
                    st[j] += c.steps
                    outs.append(([c.r[x] for x in (9, 10, 11, 12, 13, 15)], c.pr, list(c.writes)))
                except Exception as ex:
                    outs.append(f"{type(ex).__name__}: {ex}")
            if outs[0] != outs[1]:
                bad.append(f"count {count}, n {n}, s {s}: stock {outs[0] if isinstance(outs[0], str) else hex(outs[0][0][rr - 9])}, "
                           f"gs_scan {outs[1] if isinstance(outs[1], str) else hex(outs[1][0][rr - 9])}")
                if len(bad) > 3:
                    break
        ok &= check(not bad, f"S9 gs {k}: {len(bad)}+ scans differ from the stock scan ({'; '.join(bad[:2])})")
        if not bad and not QUIET:
            nt = len(edge) + nscan
            print(f"  S9 gs {k}: {len(edge)} edge + {nscan} random scans as the stock scan, mean steps {st[0] / nt:.1f} -> {st[1] / nt:.1f}")
    return ok


def poison_patch(wide, SY):
    """D5: gs_scan's exits through stubs that set r1..r8 / r14 to junk, r0 to the return address"""
    from sh4asm import Asm
    at = (SY['GS_END'] + 3) & ~3
    src = ''
    for k, g in sorted(SY['GS_SITES'].items()):
        p = 'pz' + k[0]
        src += f"""
{p}:
    mov.l {p}_j,r1
    mov r1,r2
    not r1,r3
    mov r1,r4
    not r1,r5
    mov r1,r6
    not r1,r7
    mov r1,r8
    not r1,r14
    mov.l {p}_r,r0
    jmp @r0
    nop
.align 4
{p}_j:
    .long {0x5a5a0000 | g['hook'] & 0xffff:#x}
{p}_r:
    .long {g['ret']:#x}
"""
    a = Asm(at)
    a.src(src)
    code = a.assemble()
    assert at + len(code) <= 0x080ff400 and set(wide[at - B:at - B + len(code)]) == {0xff}, "no room for the poison stubs"
    patch = [(at, code)]
    for k in sorted(SY['GS_SITES']):
        patch.append((SY['labels']['gs%s_ret' % k[0]], struct.pack('<I', a.labels['pz' + k[0]])))
    return patch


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
        ok &= dynamic(narrow_p, wide_p, SY, s14, cases, pool, mut=poison_patch(wide, SY), ncache=ncache,
                      tag='[D5 gs_scan exits poisoned] ')[0]
        sw = [v['steps'] for k, v in R.items() if k[1] == 'w' and k[2] == MAIN_ENTRY]
        sn = [v['steps'] for k, v in R.items() if k[1] == 'n' and k[2] == MAIN_ENTRY]
        base_fails = list(FAILS)
        if base_fails:
            print(f"verify_wide: FAILED {len(base_fails)}")
            for f in base_fails[:20]:
                print('  ', f)
            sys.exit(1)
        print(f"verify_wide: static S1..S9{'' if ks else ' (no S6: no --ks)'} OK; dynamic {len(cases)} cases x (main + PERFORM) x 3 alignments + D5 OK "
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
    xb3 = [x for x in range(lab['xb_copy'], lab['xb_l'], 2) if u16(wide, x) == 0xe300 | G['W'] // 8]   # mov #67,r3
    assert len(xb3) == 1
    s12 = json.load(open(os.path.join(SDIR, 's12_wcp.bin.syms.json')))['labels']
    return [
        ('main HALF 267 -> 266', [h(SY['D_HALF'], 266)]),
        ('PERFORM HALF 267 -> 266', [h(SY['P_HALF'], 266)]),
        ('main grid line row 14 -> 13', [imm(0x08dc3e48, 58)]),
        ('main mirror dst step +0x430 -> +0x434', [imm(0x08dc3f28, 52)]),
        ('box clip column + 8 < 534 -> < 524 (za_l)', [imm(L14['za_l'] + 0x1e, -16)]),
        ('item clip 525 -> 505 (mk_item)', [h(L14['U_491'], 505)]),
        ('cue walk item clip 525 -> 505', [l(L14['K_clip'], 505)]),
        ('main window literal -> qw_win itself (no cue walk window)', [l(0x08dc3a60, s12['qw_win'])]),
        ('PERFORM window literal -> qw_win itself (no cue walk window)', [l(0x08dc27e8, s12['qw_win'])]),
        ('strip B memset length 0 -> 0x100', [imm(0x08dc39f6, 1)]),
        ('PERFORM cue routine -row step -> -0x434', [imm(0x08dc2fc6, -52)]),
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
        ('d_blit 143 -> 142 rows', [imm(mrow[0], -114)]),
        ('xb_copy row step 0x430 -> 0x3f0 (16-bit path)', [h(lab['XB_row'], 0x3f0)]),
        ('xb_copy 32-bit: 66 loops a row', [imm(xb3[0], G['W'] // 8 - 1)]),
        ('xb_copy 32-bit: the 4th long of a loop not stored', [h(lab['xb_l'] + 14, 0x0009)]),
        ('strip A literal of the cue routine one row down', [l(0x08dc4468, G['STRIP']['A'] + G['ROW'])]),
        ('PERFORM overlay count: extu.b kept (264 pairs)', [h(0x08dc2ce0, 0x6ccc)]),
        ('LEFT playhead line one column left (W_off_l)', [h(s12['W_off_l'], 2 * (G['HALF'] // 2 - 2))]),
        ('PERFORM surface width 536 -> 504', [l(SY['P_W'], 504)]),
        ('main surface x 99 -> 100', [imm(0x08dc48f2, 100)]),
        ('s04 d_cfg row step -> -0x434', [l(S04['d_cfg'] + 8, -0x434)]),
        ('main grid loop 0x8dc3dfc: the row step dropped', [h(0x08dc3e06 + 12, 0x0009)]),
        ('PERFORM grid loop 0x8dc2c3e: FPSCR not masked', [h(0x08dc2c4a + 2, 0x0009)]),
        ('gs main: the backward scan runs one entry below lo', [h(lab['gsm_cmp'], (u16(wide, lab['gsm_cmp']) & 0xfff0) | 2)]),
        ('gs main: hi not clipped to count', [h(lab['gsm_c1'] - 2, 0x0009)]),
        ('gs PERFORM: n == 1 tests s <= count', [h(lab['gsp_cnt'], (u16(wide, lab['gsp_cnt']) & 0xfff0) | 3)]),
        ('gs PERFORM: n <= 0 scanned as n > 0', [h(lab['gsp_scan'] + 10, 0x0009)]),
    ]


if __name__ == '__main__':
    SDIR = [a for i, a in enumerate(sys.argv[1:]) if not a.startswith('-') and not (i and sys.argv[i] in ('-j', '--ks'))][2]
    main()
