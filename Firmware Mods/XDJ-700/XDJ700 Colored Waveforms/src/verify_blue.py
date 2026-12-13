"""The MK2's blue look in the stock blue loops (build_rgb.py / build_perform.py), on the SH-4 interpreter.

The detail (55 rows, loop 0x08dc3b9a..0x08dc3bfe) and PERFORM (55 rows, or 50 with PERFORM_ROWS=50; 0x08dc2942..0x08dc29a6) blue loops of the patched
app are run from their head with the stock register state for one column, for a spread of bar heights, shades and flag
values. Every row written must be what the MK2's twin loops (FUN_095345da / FUN_095320d4) write:
  rows below the bar           the palette colour of the column's shade (the 700's palette = the MK2's);
  a flag-8 row                 pack(-80, 97, 0);
  a flag-16 row                pack(49, 48, 49);
  any other row                pack(0, N - row, 2 * (N - row)), N = 55 / 50  (the 700 stock: pack(0, 0, 0))
where pack is the firmware's own RGB packer FUN_08db6cd4, called in the interpreter. The 700's stock app is run the same
way as a control (black background).

The background rows come from a 14-entry table GRAD14 (s04's area; GRAD14[k >> 2] =
pack(0, k, 2k)) instead of a packer call per row.  The proof that this renders byte-identically:
  [twin]    the app and a PACKER-CALL TWIN of it (the same image with the packer-call words put back at both sites)
            run side by side for every height 1..rows, shades 0 / 3 / 7, flags 0 / 8 / 16 / 24 and four FPSCR entry values
            (PR / SZ clear and set): every row, FPSCR, T and r0 / r2 / r3 / r8..r15 at the loop exit are the same
            (r1 / r4..r7 / pr: the packer's scratch, dead); T at the join after a background row differs (twin: the
            packer's shar, app: the flag test's) and is dead because the join is `dt` - pinned by its own check;
  [k]       every k 1..55 (and 1..50 for PERFORM_ROWS 50) through the table = the real packer's pack(0, k, 2k);
  [table]   GRAD14 is read at run time (as the MONO stage changes it): with random tables poked into GRAD14 and the palette,
            the rows above the bar = g14[k >> 2], the bar rows = pal[shade], the flag rows unchanged;
  [mono]    with --mono <s15h syms> (Combined): each of the MONO stage's colour sets poked in, the same.

blue_fast (build_rgb.py, the far page): both screens' configs point their +20 (the blue column) at it, so the stock
loops above are the reference only.  The proof that it renders byte-identically to them:
  [fast]    blue_fast entered with the column contract (r2 = &palette[shade], r9 = column * 2 + work base, r10 = h,
            r8 = flags index * 8, r11 = config) against the same column through the screen's stock finish (d_finish /
            p_finish -> the stock loop), in the same image, for both configs, every h 1..rows x shade 0..7 x flags
            0 / 8 / 16 / 24 / 0xffe7 / 0x0400: all memory written (the column and nothing else), pc at the config's EXIT,
            r8 / r15 the same; FPSCR left as it came for all four entry values (= the stock loop's for PR / SZ clear,
            the rasterizer's own state); a config with 50 rows (PERFORM_ROWS=50) against the row model;
  [static]  both configs' +20 = blue_fast; its code holds no FPU / FPSCR / FPUL instruction; its two row blocks are the
            exact unrolled {mov.w r2 / r0,@r12 ; add r5,r12} runs (one GRAD14 load per 4 gradient rows); it reads the
            flags pointer and GRAD14 through the detail lookup's literal; the stock height clips (h = 1..rows at the hook)
            and the stock code behind both EXITs (straight to a tst that rewrites T: T, r0 r1 r2 r5 r9..r13 dead there);
  [table] / [mono] as above, on blue_fast.

usage: verify_blue.py <patched app> <stock 700 app> [--mono <s15h_mono.bin.syms.json>]
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
PACK = 0x08db6cd4
FLAGS_PTR = 0x0ba3c050 + 0x2ee10
FLAGBUF, WORK = 0x0d300000, 0x0d480000
fails = total = 0


def check(c, m):
    global fails, total
    total += 1
    if not c:
        fails += 1
        print('  FAIL ' + m)


_CPUS = {}


def cpu(img):
    """one interpreter per image, reset for every run: the data RAM copy of the data ROM, the image bytes as built (a
    run may poke GRAD14 / the palettes; the loop writes only RAM outside the image)"""
    k = id(img)
    if k not in _CPUS:
        c = CPU(bytearray(img))
        base = {DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])}
        _CPUS[k] = (c, base, img)
    c, base, ref = _CPUS[k]
    c.img[:] = ref
    c.ram = dict(base)
    c.r = [0] * 16
    c.writes.clear()
    c.trace = []
    c.steps = 0
    c.T = 0
    c.fpscr = 0x00040001
    c.r[15] = 0x0d500000
    return c


def pack(c, r, g, b):
    c.r[15] = 0x0d500000
    return c.call(PACK, [r & 0xffffffff, g & 0xffffffff, b & 0xffffffff]) & 0xffff


# (name, head, exit, rows, palette RAM, registers: row counter, height, row-count down, palette ptr, output, fp mask, flag
#  offset, the background site, its packer-call words)
LOOPS = [('detail', 0x08dc3b9a, 0x08dc3bfe, 55, 0x0e736150, dict(ctr=14, h=10, down=13, pal=9, out=12, mask=11, flag=8),
          0x08dc3bde, [0xe400, 0xd171, 0x65d3, 0x66d3, 0x410b, 0x366c, 0xaff3, 0x0009, 0x0009]),
         ('PERFORM', 0x08dc2942, 0x08dc29a6, 50, 0x0e735fa8, dict(ctr=12, h=10, down=11, pal=9, out=14, mask=13, flag=8),
          0x08dc2986, [0xe400, 0xd726, 0x65b3, 0x66b3, 0x470b, 0x366c, 0xaff3, 0x0009, 0x0009])]
FPSCRS = (0x00040001, 0x000c0001, 0x00140001, 0x001c0001)      # PR (bit 19) / SZ (bit 20) clear and set


def run_loop(img, loop, height, shade, flag, fpscr=0x00040001, poke=None):
    name, head, ex, rows, pal, R = loop[:6]
    c = cpu(img)
    if poke:
        poke(c)
    c.poke32(FLAGS_PTR, FLAGBUF)
    for i in range(4):
        c.write(FLAGBUF + 8 * i, 2, flag)
    c.r[R['ctr']] = 0
    c.r[R['h']] = height
    c.r[R['down']] = rows
    c.r[R['pal']] = pal + 2 * shade
    c.r[R['out']] = WORK
    c.r[R['mask']] = 0xffe7ffff
    c.r[R['flag']] = 0
    c.r[15] = 0x0d500000
    c.fpscr = fpscr
    c.pc, c.pr = head, RET_SENTINEL
    n = 0
    while c.pc != ex:
        c.step(); n += 1
        assert n < 200000, f"{name}: runaway"
    row = struct.unpack_from('<I', img, 0x08dc3b4c - B)[0] // 143     # 0x3f0 stock, 0x430 wide (wd19)
    assert row in (0x3f0, 0x430), hex(row)
    got = [c.read(WORK - row * r, 2) for r in range(rows)]
    palc = c.read(pal + 2 * shade, 2)
    return c, got, palc


LIVE = (0, 2, 3) + tuple(range(8, 16))       # r1 / r4..r7 differ: the twin path left the packer's scratch values there
                                             # (callee-clobbered, never read: every later path reloads them)


# pr: both rasterizers save it in their prologue (sts.l pr,@-r15 at +0xe, checked below) and the loop's own flag-row calls
# clobber it, so its value at the loop exit is scratch too (the twin path left 0x08dc3bea / 0x08dc2992 there)


def state(c):
    return ([c.r[i] for i in LIVE], c.T, c.fpscr)


argv = [a for a in sys.argv[1:]]
mono = None
if '--mono' in argv:
    i = argv.index('--mono'); mono = json.load(open(argv[i + 1])); del argv[i:i + 2]
app = open(argv[0], 'rb').read()
stock = open(argv[1], 'rb').read()
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
# build_perform.py PERFORM_ROWS=55: the PERFORM loop draws the detail's 55 rows (its clip at 0x08dc290e = 55)
if u16(app, 0x08dc290e) == 0xea37:
    LOOPS[1] = LOOPS[1][:3] + (55,) + LOOPS[1][4:]
GRAD14 = u32(app, 0x08dc3bec)
lookup = [u16(app, 0x08dc3bde + 2 * i) for i in range(7)] == [0x60d3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009]
check(lookup and u32(app, 0x08dc2994) == GRAD14 and
      [u16(app, 0x08dc2986 + 2 * i) for i in range(7)] == [0x60b3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009],
      f"both background sites are the GRAD14 lookup, one table ({GRAD14:#x})")
# T at the join: after a background row the twin path left the packer's T (bit 1 of k, its
# shar), the lookup leaves the flag test's T (1); that is harmless only because the join behind the flag-16 FPSCR tail
# (sts fpscr / mov.w row / and / bra join / lds) is `dt <row counter>`, which rewrites T.  [twin] compares T at the loop EXIT, so the join
# instruction itself is pinned here: a change there must be re-proved.
for loop, tail, join in ((LOOPS[0], 0x08dc3bda, 0x08dc3bf0), (LOOPS[1], 0x08dc2982, 0x08dc2998)):
    rk = loop[5]['down']
    check(u16(app, tail) == 0xa000 | (join - tail - 4) // 2 and u16(app, join) == 0x4010 | rk << 8,
          f"{loop[0]}: the FPSCR tail's bra at {tail:#x} goes to the join {join:#x} = dt r{rk} (T dead at the join)")
old = bytearray(app)                        # the PACKER-CALL TWIN: the packer-call words back at both sites
for loop in LOOPS:
    site, words = loop[6], loop[7]
    struct.pack_into('<9H', old, site - B, *words)
old = bytes(old)
check(all(u16(app, f + 0xe) == 0x4f22 and u16(app, f + 0x10) == 0x4f12 for f in (0x08dc39b6, 0x08dc2754)),
      "FUN_08dc39b6 / FUN_08dc2754 save pr (and macl) in their prologue: pr at the loop exit is scratch")
check(sum(a != b for a, b in zip(app, old)) <= 36 and len(app) == len(old), "the twin differs only at the two 18-byte sites")
for loop in LOOPS:
    name, head, ex, rows, pal, R = loop[:6]
    pc = cpu(app)
    want_flag8, want_flag16 = pack(pc, -80, 97, 0), pack(pc, 49, 48, 49)
    check(pack(pc, 0, 55, 110) == 0x01ad, f"the packer: (0, 55, 110) -> {pack(pc, 0, 55, 110):#06x}, the MK2 screen's 0x01ad")
    g14 = [pc.read(GRAD14 + 2 * j, 2) for j in range(14)]
    check(all(g14[k >> 2] == pack(pc, 0, k, 2 * k) for k in range(1, rows + 1)) and
          all(g14[k >> 2] == pack(pc, 0, k, 2 * k) for k in range(1, 56)),
          f"{name} [k]: GRAD14[k >> 2] = the real packer's pack(0, k, 2k) for every k 1..{rows} (and 1..55)")
    for height in (1, 5, 23, rows - 1, rows):
        for shade in (0, 3, 7):
            for flag in (0, 8, 16, 24):
                for img, mk2 in ((app, True), (stock, False)):
                    c, got, palc = run_loop(img, loop, height, shade, flag)
                    want = []
                    for r in range(rows):
                        if r < height:
                            want.append(palc)
                        elif flag & 8:
                            want.append(want_flag8)
                        elif flag & 16:
                            want.append(want_flag16)
                        else:
                            k = rows - r
                            want.append(pack(pc, 0, k, 2 * k) if mk2 else pack(pc, 0, 0, 0))
                    check(got == want, f"{name} {'patched' if mk2 else 'stock'}: height {height}, shade {shade}, flag {flag}: "
                                       f"{sum(a != b for a, b in zip(got, want))} rows differ "
                                       f"(got {[hex(v) for v in got[height:height + 3]]} want {[hex(v) for v in want[height:height + 3]]})")
    # [twin] the lookup against the packer-call twin, every height, all exit state
    bad = []
    HS = sorted({0, 1, 2, 3, 4, 5, 7, 8, 12, 13, 23, 27, 40, rows - 4, rows - 1, rows})
    for height in HS:
        for shade in (0, 3, 7):
            for flag in (0, 8, 16, 24):
                for fp in FPSCRS:
                    c1, g1, _ = run_loop(app, loop, height, shade, flag, fp)
                    c2, g2, _ = run_loop(old, loop, height, shade, flag, fp)
                    if g1 != g2 or state(c1) != state(c2):
                        bad.append((height, shade, flag, hex(fp), [hex(x) for x in c1.r], hex(c1.fpscr), hex(c2.fpscr)))
    check(not bad, f"{name} [twin]: rows, FPSCR, T, r0 / r2 / r3 / r8..r15 at the exit = the old packer-call path's "
                   f"({len(HS) * 3 * 4 * len(FPSCRS)} runs, heights {HS}, 4 FPSCR entry values) {bad[:2]}")
    # [table] random tables: the loop reads GRAD14 and the palette at run time
    rng = random.Random(0x6e0 + rows)
    for t in range(6):
        tg = [rng.randrange(1, 0x10000) for _ in range(14)]
        tp = [rng.randrange(1, 0x10000) for _ in range(8)]

        def poke(c, tg=tg, tp=tp, pal=pal):
            for j, v in enumerate(tg):
                c.write(GRAD14 + 2 * j, 2, v)
            for j, v in enumerate(tp):
                c.write(pal + 2 * j, 2, v)
        for height, shade, flag in ((0, 0, 0), (7, 3, 0), (rows // 2, 7, 8), (3, 5, 16), (rows, 1, 0)):
            c, got, palc = run_loop(app, loop, height, shade, flag, poke=poke)
            want = [tp[shade] if r < height else want_flag8 if flag & 8 else want_flag16 if flag & 16 else tg[(rows - r) >> 2]
                    for r in range(rows)]
            check(got == want, f"{name} [table] random set {t}: height {height} shade {shade} flag {flag}: "
                               f"{sum(a != b for a, b in zip(got, want))} rows differ")
    # [mono] the MONO stage's sets (Combined s15h), as mono_sync copies them
    if mono:
        SETS, SETLEN, LAYOUT = mono['SETS'], mono['SETLEN'], mono['LAYOUT']
        for k, nm in enumerate(mono['SET_NAMES']):
            base = SETS + k * SETLEN
            off = {f: o for f, o, n in LAYOUT}
            sp = [u16(app, base + off['pal'] + 2 * j) for j in range(8)]
            sg = [u16(app, base + off['g14'] + 2 * j) for j in range(14)]

            def poke(c, sp=sp, sg=sg, pal=pal):
                for j, v in enumerate(sg):
                    c.write(GRAD14 + 2 * j, 2, v)
                for j, v in enumerate(sp):
                    c.write(pal + 2 * j, 2, v)
            ok = True
            for height, shade, flag in ((0, 0, 0), (9, 2, 0), (rows // 2, 7, 0), (4, 4, 8), (11, 6, 16), (rows, 3, 0)):
                c, got, palc = run_loop(app, loop, height, shade, flag, poke=poke)
                want = [sp[shade] if r < height else want_flag8 if flag & 8 else want_flag16 if flag & 16 else sg[(rows - r) >> 2]
                        for r in range(rows)]
                ok &= got == want
            check(ok, f"{name} [mono] set {k} {nm}: rows above the bar = its g14[k >> 2], bar rows = its pal, flag rows stock")
    print(f"  {name}: {rows}-row blue loop, MK2 gradient in the patched app (GRAD14 lookup = the packer path), black in the stock app")

# ---------------------------------------------------------------- blue_fast (both configs' +20)
def entry_cfg(e):
    """the config the screen's entry loads into r11 (mov.l @(disp,pc),r11) and its stock finish (behind jmp @r0 ; nop)"""
    ld = next((pc for pc in range(e, e + 0x20, 2) if u16(app, pc) >> 8 == 0xdb), None)
    j = next((pc for pc in range(e, e + 0x20, 2) if u16(app, pc) == 0x402b and u16(app, pc + 2) == 0x0009), None)
    cfg = u32(app, (ld & ~3) + 4 + 4 * (u16(app, ld) & 0xff)) if ld else None
    return cfg, (j + 4 if j else None)


D_CFG, D_FIN = entry_cfg(0x080fc020)
P_CFG, P_FIN = entry_cfg(0x080fe020)
BF = u32(app, D_CFG + 20) if D_CFG else None
FARP = u32(app, D_CFG + 16) - 0x1804 if D_CFG else None      # config +16 = rgb_b3fb = the far page + 0x1804
check(BF is not None and P_CFG is not None and u32(app, P_CFG + 20) == BF and u32(app, P_CFG + 16) == FARP + 0x1804 and
      FARP < BF < FARP + 0x1800 and u16(app, BF) == 0x6cb2,
      f"[static] both configs' +20 = blue_fast in the far page before the RGB body ({BF or 0:#x}: mov.l @r11,r12; "
      f"page {FARP or 0:#x}, detail {D_CFG or 0:#x}, PERFORM {P_CFG or 0:#x})")
VIEWS_BF = (('detail', D_CFG, D_FIN, LOOPS[0][4]), ('PERFORM', P_CFG, P_FIN, LOOPS[1][4]))
# the code: header up to K8 (0xb300) / K16 (0x3186), two literals, then the blocks
k8 = next((a for a in range(BF, BF + 0x100, 2) if u16(app, a) == 0xb300 and u16(app, a + 2) == 0x3186), None)
FPU = lambda w: w >> 12 == 0xf or (w & 0xf0ff) in (0x406a, 0x4066, 0x4062, 0x405a, 0x4056, 0x4052, 0x006a, 0x005a)
check(k8 is not None and not any(FPU(u16(app, a)) for a in range(BF, k8, 2)),
      f"[static] blue_fast's code ({BF:#x}..{k8 or 0:#x}) holds no FPU / FPSCR / FPUL instruction: FPSCR left as it came")
lits = (k8 + 4 + 3) & ~3 if k8 else None
check(lits is not None and u32(app, lits) == FLAGS_PTR and u32(app, lits + 4) == 0x08dc3bec,
      f"[static] blue_fast reads the flags pointer {FLAGS_PTR:#x} and GRAD14 through the detail lookup's literal 0x08dc3bec")
BROWS = 55
bar = lits + 8 if lits else 0
okb = bar and all(u16(app, bar + 4 * r) == 0x2c21 and u16(app, bar + 4 * r + 2) == 0x3c5c for r in range(BROWS)) and \
    u16(app, bar + 4 * BROWS) == 0x000b and u16(app, bar + 4 * BROWS + 2) == 0x0009
gw = []
for k in range(BROWS - 1, 0, -1):
    if k % 4 == 3:
        gw.append(0x8510 | (k >> 2))
    gw += [0x2c01, 0x3c5c]
gw += [0x000b, 0x0009]
gr = bar + 4 * BROWS + 4
okg = bar and [u16(app, gr + 2 * i) for i in range(len(gw))] == gw
check(okb and okg, f"[static] blue_fast's blocks: {BROWS} x (mov.w r2,@r12 ; add r5,r12) ; rts ; nop, then the gradient "
                   f"block (k {BROWS - 1}..1, GRAD14[k >> 2] loaded where k enters a group) ; rts ; nop")
check([u16(app, 0x08dc3b16 + 2 * i) for i in range(9)] == [0xed01, 0x34d2, 0x8b27, 0xed37, 0x34d6, 0x8f25, 0x6a43, 0xa023,
                                                          0xea37] and u16(app, 0x08dc3b6c) == 0xea01 and
      [u16(app, a) for a in (0x08dc28fa, 0x08dc28fc, 0x08dc28fe, 0x08dc2910, 0x08dc2904)] == [0xec01, 0x32c2, 0x8b07, 0xea01,
                                                                                             0x32c6] and
      u16(app, 0x08dc2902) == u16(app, 0x08dc290e) - 0xea00 + 0xec00 == 0xec00 | LOOPS[1][3],
      f"[static] the stock height clips: h = 1..55 (detail), 1..{LOOPS[1][3]} (PERFORM) at the hook")
for nm, ex, words in (('detail', 0x08dc3bfe, [0xd16b, 0xed00, 0xd567, 0x5bf2, 0x5af7, 0x5cf9, 0x6212, 0x8552, 0x2228]),
                      ('PERFORM', 0x08dc29a6, [0xd120, 0xec00, 0xd518, 0x5df2, 0x5af7, 0x5bf9, 0x6212, 0x8552, 0x2228])):
    check([u16(app, ex + 2 * i) for i in range(9)] == words,
          f"[static] {nm}: the stock code at EXIT {ex:#x} rewrites r1 r2 r5 r10..r13 / r0 and then T (tst r2,r2) before any "
          f"branch or read: T and those registers are dead at EXIT")
STACK = 0x0d500000
COL_BASE = WORK + 0x1000


def run_col(img, entry, cfg, height, shade, flag, pal, fpscr=0x00040001, poke=None, idx=5):
    c = cpu(img)
    if poke:
        poke(c)
    c.poke32(FLAGS_PTR, FLAGBUF)
    c.write(FLAGBUF + 8 * idx, 2, flag)
    c.r[2] = pal + 2 * shade
    c.r[9] = COL_BASE
    c.r[10] = height
    c.r[8] = 8 * idx
    c.r[11] = cfg
    c.r[15] = STACK
    c.fpscr = fpscr
    c.pc, c.pr = entry, RET_SENTINEL
    ex = c.peek32(cfg + 12)
    n = 0
    while c.pc != ex:
        c.step(); n += 1
        assert n < 200000, f"{entry:#x}: runaway"
    base, rows, step = c.peek32(cfg), c.peek32(cfg + 4), c.peek32(cfg + 8)
    got = [c.read((COL_BASE + base + r * step) & 0xffffffff, 2) for r in range(rows)]
    mem = {a: v for a, v in c.ram.items() if not STACK - 0x1000 <= a < STACK}      # (the packer's frame on flag rows)
    # a snapshot: cpu() hands the same interpreter to the next run of this image
    snap = Snap(r=list(c.r), fpscr=c.fpscr, palc=[c.read(pal + 2 * j, 2) for j in range(8)],
                g14=[c.read(GRAD14 + 2 * j, 2) for j in range(14)], ram=dict(c.ram))
    return snap, got, mem, n


class Snap:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def model(c, rows, height, shade, flag, pal, g14=None, palv=None):
    palc = palv[shade] if palv else c.palc[shade]
    gt = g14 or c.g14
    return [palc if r < height else 0xb300 if flag & 8 else 0x3186 if flag & 16 else gt[(rows - r) >> 2] for r in range(rows)]


FLAGS_BF = (0, 8, 16, 24, 0xffe7, 0x0400)
for nm, cfg, fin, pal in VIEWS_BF:
    rows = u32(app, cfg + 4)
    check(rows <= BROWS and rows == (55 if nm == 'detail' else LOOPS[1][3]),
          f"{nm} [fast]: config rows {rows} = the screen's height clip, <= blue_fast's {BROWS}-row block")
    bad, nrun, st_s, st_f = [], 0, 0, 0
    for height in range(1, rows + 1):
        for shade in range(8):
            for flag in FLAGS_BF:
                c1, g1, m1, n1 = run_col(app, BF, cfg, height, shade, flag, pal)
                c2, g2, m2, n2 = run_col(app, fin, cfg, height, shade, flag, pal)
                nrun += 1; st_f += n1; st_s += n2
                if g1 != g2 or m1 != m2 or g1 != model(c1, rows, height, shade, flag, pal) or \
                        (c1.r[8], c1.r[15], c1.fpscr) != (c2.r[8], c2.r[15], c2.fpscr):
                    bad.append((height, shade, hex(flag), sum(a != b for a, b in zip(g1, g2)), m1 == m2,
                                hex(c1.r[8]), hex(c2.r[8]), hex(c1.fpscr), hex(c2.fpscr)))
    check(not bad, f"{nm} [fast]: blue_fast = the stock finish + loop for {nrun} columns (h 1..{rows} x shade 0..7 x flags "
                   f"{[hex(f) for f in FLAGS_BF]}): all memory written, EXIT, r8 / r15, FPSCR {bad[:2]}")
    badf = []
    for fp in FPSCRS:
        for height, shade, flag in ((1, 0, 0), (rows // 2, 3, 0), (rows, 7, 0), (9, 5, 8), (30, 2, 16)):
            c1, g1, m1, _ = run_col(app, BF, cfg, height, shade, flag, pal, fp)
            c2, g2, m2, _ = run_col(app, fin, cfg, height, shade, flag, pal, fp)
            if c1.fpscr != fp or g1 != g2 or m1 != m2:
                badf.append((hex(fp), height, flag, hex(c1.fpscr)))
    check(not badf, f"{nm} [fast]: FPSCR at EXIT = the entry value for {[hex(f) for f in FPSCRS]}, rows = the stock path's {badf[:2]}")
    print(f"  {nm}: blue_fast = the stock blue path, {nrun} columns; mean steps per column {st_s / nrun:.0f} -> {st_f / nrun:.0f}")
    # [table] / [mono] on blue_fast: GRAD14 and the palette read at run time
    rng = random.Random(0xbf0 + rows)
    sets = []
    for t in range(6):
        sets.append((f"random set {t}", [rng.randrange(1, 0x10000) for _ in range(14)], [rng.randrange(1, 0x10000) for _ in range(8)]))
    if mono:
        off = {f: o for f, o, n in mono['LAYOUT']}
        for k, sn in enumerate(mono['SET_NAMES']):
            base = mono['SETS'] + k * mono['SETLEN']
            sets.append((f"[mono] set {k} {sn}", [u16(app, base + off['g14'] + 2 * j) for j in range(14)],
                         [u16(app, base + off['pal'] + 2 * j) for j in range(8)]))
    for what, tg, tp in sets:
        def poke(c, tg=tg, tp=tp, pal=pal):
            for j, v in enumerate(tg):
                c.write(GRAD14 + 2 * j, 2, v)
            for j, v in enumerate(tp):
                c.write(pal + 2 * j, 2, v)
        ok = True
        for height, shade, flag in ((1, 0, 0), (7, 3, 0), (rows // 2, 7, 8), (3, 5, 16), (rows, 1, 0), (2, 6, 0)):
            c, got, _, _ = run_col(app, BF, cfg, height, shade, flag, pal, poke=poke)
            ok &= got == model(c, rows, height, shade, flag, pal, tg, tp)
        check(ok, f"{nm} [table] blue_fast, {what}: rows above the bar = g14[k >> 2], bar rows = pal[shade], flag rows stock")
# a 50-row config (PERFORM_ROWS=50: bottom row 5 rows higher), in RAM: blue_fast against the row model
CFG50 = 0x0d4e0000
base0 = dict(cpu(app).ram)
step = u32(app, P_CFG + 8)
c50 = [(u32(app, P_CFG) + 5 * step) & 0xffffffff, 50, step, u32(app, P_CFG + 12)]
bad = []
for height in range(1, 51):
    for shade in (0, 4, 7):
        for flag in FLAGS_BF:
            def poke(c):
                for i, v in enumerate(c50):
                    c.poke32(CFG50 + 4 * i, v)
            c, got, mem, _ = run_col(app, BF, CFG50, height, shade, flag, LOOPS[1][4], poke=poke)
            col = {(COL_BASE + c50[0] + r * step + i) & 0xffffffff for r in range(50) for i in (0, 1)}
            extra = [a for a in mem if base0.get(a) != mem[a] and a not in col and not CFG50 <= a < CFG50 + 16 and
                     not FLAGBUF <= a < FLAGBUF + 0x100 and a != FLAGS_PTR and not FLAGS_PTR < a < FLAGS_PTR + 4]
            if got != model(c, 50, height, shade, flag, LOOPS[1][4]) or extra:
                bad.append((height, shade, hex(flag), extra[:2]))
check(not bad, f"PERFORM [fast] a 50-row config: blue_fast draws the 50-row column (bar, flag rows, GRAD14[k >> 2]) and "
               f"writes nothing else {bad[:2]}")
print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
