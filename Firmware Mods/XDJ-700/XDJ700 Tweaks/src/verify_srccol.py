"""Check the source buttons stage (build_srccol.py, Combined stage 17b: rekordbox / LINK / USB up to the 30-row title bar)
on its output against its input.

  * bytes: only the 12 images' pixel blocks, the y words of nav panel nodes 0 / 1 and the y / h words of touch regions
    5..7 changed; same size; directory records unchanged (72 x 81, the stock pixel memory);
  * every image: its rows are the input's rows with one black row dropped and one row drawn twice, as written out here
    per button (independently of the builder); the doubled row was a plain row in the input (equal within a 565 step to
    the rows two above and two below in every column, all four states); key columns unchanged;
  * the screen, composed the 700's way (the nav panel's black fill, each image hiding its whole rectangle, transparent
    pixels left black here): the rekordbox art starts at the title bar's top (main panel record 4 + its bar node), the
    USB art ends at the stock y 318, each button one row taller than stock (81 / 80 / 81), the gaps 2 rows as stock, in
    every one of the 4 x 4 x 4 state combinations; the label / logo centre no further from the button's centre than stock;
  * touch regions 5 / 6 / 7: x / w / handlers stock, together the rows 73..318 without a gap or an overlap, each one
    covering its button's art;
  * the image lookup (FUN_08b29708 with the earlier stages' hooks in front) hands out each image: 72 x 81, its stock
    pixel memory, these pixels;
  * planted mutants (a node one row off, a region one row short, a doubled row moved, a black row kept) each fail.
usage: verify_srccol.py <out app> <in app>
"""
import sys, os, struct, json, hashlib, itertools
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import build_srccol as BS

B = 0x08000000
OUT, IN = (open(p, 'rb').read() for p in sys.argv[1:3])
SY = json.load(open(sys.argv[1] + '.syms.json'))
W, H, KEY, ART_W = BS.W, BS.H, BS.KEY, BS.ART_W
LOOKUP, DIRBASE_VAR = 0x08b29708, 0x0e709f28
ORDER = ('rekordbox', 'LINK', 'USB')
# the expected rows, written out: (input rows) per output row
EXPECT = {'rekordbox': list(range(0, 76)) + [75] + list(range(76, 80)),
          'LINK': list(range(0, 18)) + [17] + list(range(18, 80)),
          'USB': list(range(1, 18)) + [17] + list(range(18, 81))}
NODE_Y = {'rekordbox': (0x08e37b08, 72, 69), 'LINK': (0x08e37af0, 153, 151), 'USB': (0x08e37ad8, 234, 234)}
IDS = {'rekordbox': (0x35c, 0x35d, 0x35e, 0x35f), 'LINK': (0x358, 0x359, 0x35a, 0x35b), 'USB': (0x360, 0x361, 0x362, 0x363)}
REG = {'rekordbox': 5, 'LINK': 6, 'USB': 7}
STOCK_ART = {'rekordbox': (76, 155), 'LINK': (158, 236), 'USB': (239, 318)}
NAV_Y0 = 4


def rows(app, i):
    pa, w, h = BS.image_at(app, i)
    px = struct.unpack_from(f'<{w * h}H', app, pa - B)
    return pa, w, h, [list(px[y * w:(y + 1) * w]) for y in range(h)]


def column(app, pick):
    """the column x 18..89 as drawn: {screen y: row pixels} with the black fill under no image; pick = image per button"""
    scr = {}
    for name in reversed(ORDER):                # (later node behind: drawn first)
        nd = NODE_Y[name][0]
        y0 = NAV_Y0 + struct.unpack_from('<h', app, nd + 10 - B)[0]
        _, w, h, rs = rows(app, pick[name])
        for y in range(h):
            scr[y0 + y] = [0 if v == KEY else v for v in rs[y]]
    return scr


def art_runs(scr):
    ys = sorted(y for y, r in scr.items() if any(r[:ART_W]))
    runs = []
    for y in ys:
        if runs and runs[-1][1] == y - 1:
            runs[-1][1] = y
        else:
            runs.append([y, y])
    return [tuple(r) for r in runs]


def content_centre(rs, first, last):
    """the label / logo rows' centre (rows that are not plain, inside the art, columns right of the source bar)"""
    ys = [y for y in range(first + 2, last - 1) if not all(BS.close(rs[y][x], rs[y - 2][x]) or BS.close(rs[y][x], rs[y + 2][x])
                                                       for x in range(12, 64))]
    return (ys[0] + ys[-1]) / 2


def run(out, inp, syms, quiet=False):
    res = []

    def check(c, m):
        res.append((bool(c), m))
        if not quiet:
            print(("  ok  " if c else "  FAIL:"), m)

    # bytes
    blocks = [(BS.image_at(inp, i)[0], BS.image_at(inp, i)[0] + 2 * W * H) for n in ORDER for i in IDS[n]]
    words = [(NODE_Y[n][0] + 10, NODE_Y[n][0] + 12) for n in ORDER] + \
        [(BS.REGIONS + 20 * REG[n] + 4, BS.REGIONS + 20 * REG[n] + 4 + 4) for n in ORDER] + \
        [(BS.REGIONS + 20 * REG[n] + 12, BS.REGIONS + 20 * REG[n] + 12 + 4) for n in ORDER]
    allowed = blocks + words
    diff = []
    for o in range(0, min(len(inp), len(out)), 4096):
        if inp[o:o + 4096] != out[o:o + 4096]:
            diff += [B + i for i in range(o, min(o + 4096, len(inp), len(out))) if inp[i] != out[i]]
    check(len(out) == len(inp) and diff and all(any(lo <= a < hi for lo, hi in allowed) for a in diff),
          f"{len(diff)} changed bytes, all in the 12 pixel blocks, the node y words and the region y / h words; same size")
    for n in ORDER:
        for i in IDS[n]:
            r = BS.IMGDIR + 44 * i - B
            check(out[r:r + 44] == inp[r:r + 44] and BS.image_at(out, i)[1:] == (W, H), f"{n} {i:#x}: directory record unchanged, 72 x 81")
    check(sorted(syms['IDS']) == sorted(i for n in ORDER for i in IDS[n]) and
          syms['PIX'] == [BS.image_at(inp, i)[0] for i in syms['IDS']], "syms: the 12 ids and their pixel blocks")
    # rows
    for n in ORDER:
        for i in IDS[n]:
            _, _, _, ri = rows(inp, i)
            _, _, _, ro = rows(out, i)
            dup = [k for k in range(H) if EXPECT[n].count(k) == 2][0]
            dropped = [k for k in range(H) if k not in EXPECT[n]]
            check(ro == [ri[k] for k in EXPECT[n]] and
                  all(BS.close(ri[dup][x], ri[dup - 2][x]) and BS.close(ri[dup][x], ri[dup + 2][x]) for x in range(ART_W)) and
                  all(ri[k][:ART_W] == [0] * ART_W for k in dropped) and all(r[ART_W:] == [KEY] * (W - ART_W) for r in ro),
                  f"{n} {i:#x}: input rows {EXPECT[n][0]}..{EXPECT[n][-1]}, row {dup} twice (plain in the input), black "
                  f"row {dropped} dropped, key columns kept")
    # the screen
    bar = BS.bar_top(out)
    exp = [(bar, 153), (156, 235), (238, 318)]
    bad = []
    for st in itertools.product(*(IDS[n] for n in ORDER)):
        runs = art_runs(column(out, dict(zip(ORDER, st))))
        if runs != exp:
            bad.append((st, runs))
    old = art_runs(column(inp, {n: IDS[n][2] for n in ORDER}))
    hs = [b - a + 1 for a, b in exp]
    check(bar == 73 and not bad and old == [STOCK_ART[n] for n in ORDER] and exp[-1][1] == STOCK_ART['USB'][1] and
          hs == [STOCK_ART[n][1] - STOCK_ART[n][0] + 2 for n in ORDER] and max(hs) - min(hs) <= 1 and
          [exp[k + 1][0] - exp[k][1] - 1 for k in range(2)] == [2, 2],
          f"screen (all 64 state combinations): art {exp} (stock {old}), top = the title bar's top y {bar}, USB bottom "
          f"318 kept, heights {hs}, gaps 2 / 2 {bad[:2]}")
    for n, (a, b) in zip(ORDER, exp):
        for i in IDS[n]:
            y0 = NAV_Y0 + NODE_Y[n][2]
            _, _, _, ro = rows(out, i)
            _, _, _, ri = rows(inp, i)
            sa, sb = STOCK_ART[n]
            yi0 = NAV_Y0 + NODE_Y[n][1]
            cn = content_centre(ro, a - y0, b - y0) + y0 - (a + b) / 2
            co = content_centre(ri, sa - yi0, sb - yi0) + yi0 - (sa + sb) / 2
            check(abs(cn) <= abs(co) + 1e-9 and abs(cn - co) == 0.5,
                  f"{n} {i:#x}: label / logo centre {cn:+.1f} px from the button's centre (stock {co:+.1f})")
    # touch
    rg = {n: struct.unpack_from('<4iI', out, BS.REGIONS + 20 * REG[n] - B) for n in ORDER}
    ri_ = {n: struct.unpack_from('<4iI', inp, BS.REGIONS + 20 * REG[n] - B) for n in ORDER}
    tiles = [(rg[n][1], rg[n][1] + rg[n][3] - 1) for n in ORDER]
    check(all(rg[n][0] == ri_[n][0] == 18 and rg[n][2] == ri_[n][2] == 68 and rg[n][4] == ri_[n][4] for n in ORDER) and
          tiles[0][0] == bar and all(tiles[k][1] + 1 == tiles[k + 1][0] for k in range(2)) and tiles[2][1] == 318 and
          all(t[0] <= e[0] and e[1] <= t[1] for t, e in zip(tiles, exp)),
          f"touch regions 5..7: rows {tiles}, x 18 w 68 and handlers stock, contiguous {bar}..318, each over its button's art")
    # lookup
    c = CPU(bytearray(out))
    c.poke32(DIRBASE_VAR, BS.IMGDIR)
    ok = True
    for n in ORDER:
        for i in IDS[n]:
            pa = BS.image_at(out, i)[0]
            c.r = [0] * 15 + [0x0fff0000]
            rr = c.call(LOOKUP, [i], max_steps=400000)
            ok &= bool(rr) and (c.read(rr + 4, 2), c.read(rr + 6, 2)) == (W, H) and c.peek32(rr + 12) == pa and \
                bytes(c.rb(pa + k) for k in range(0, 2 * W * H, 97)) == out[pa - B:pa - B + 2 * W * H:97]
    check(ok, "the image lookup hands out all 12: 72 x 81, their stock pixel memory, these pixels")
    return res


res = run(OUT, IN, SY)
# planted mutants: each must fail at least one check
muts = []
def mut(name, fn):
    m = bytearray(OUT); fn(m); muts.append((name, bytes(m)))
mut('rekordbox node one row low', lambda m: struct.pack_into('<h', m, NODE_Y['rekordbox'][0] + 10 - B, 70))
mut('LINK node at the stock y', lambda m: struct.pack_into('<h', m, NODE_Y['LINK'][0] + 10 - B, 153))
mut('region 6 one row short', lambda m: struct.pack_into('<i', m, BS.REGIONS + 20 * 6 + 12 - B, 81))
mut('region 5 at the stock y', lambda m: struct.pack_into('<i', m, BS.REGIONS + 20 * 5 + 4 - B, 76))
def row_slice(i, y):                            # the bytes of row y of image i in OUT
    pa = BS.image_at(OUT, i)[0] - B
    return slice(pa + 2 * W * y, pa + 2 * W * (y + 1))
mut('USB 0x362: row 30 drawn twice', lambda m: m.__setitem__(row_slice(0x362, 31), OUT[row_slice(0x362, 30)]))
mut('LINK 0x358: black bottom row kept', lambda m: m.__setitem__(row_slice(0x358, 80), bytes(2 * ART_W) + b'\x1f\xf8' * (W - ART_W)))
mut('rekordbox 0x35d: a pixel changed', lambda m: m.__setitem__(row_slice(0x35d, 40).start + 60, 0x5a))
caught = []
for name, m in muts:
    r = run(m, IN, SY, quiet=True)
    caught.append((name, not all(ok for ok, _ in r)))
res.append((all(c for _, c in caught), f"planted mutants: {sum(c for _, c in caught)}/{len(caught)} caught "
            f"{[n for n, c in caught if not c]}"))
print(("  ok  " if res[-1][0] else "  FAIL:"), res[-1][1])
fails = sum(not ok for ok, _ in res)
print(f"{len(res) - fails}/{len(res)} checks passed" if not fails else f"{fails} of {len(res)} checks FAILED")
sys.exit(1 if fails else 0)
