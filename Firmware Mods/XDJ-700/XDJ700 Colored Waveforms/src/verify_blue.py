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
print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
