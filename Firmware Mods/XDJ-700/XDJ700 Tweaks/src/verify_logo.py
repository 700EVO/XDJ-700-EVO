"""Check the rekordbox logo stage (build_logo.py, Tweaks stage 14 / Combined 15g: the mark and every letter pure white)
on its output.

  * only the pixel bytes of images 0x10e / 0x10f / 0x110 changed against the input (same size); their directory records
    are the input's and the stock ones; the input pixels are the stock art (sha256);
  * in each picture only artwork pixels changed (the hexagon mark, "d" + "b" and the red letters "rekor" + "ox"): the
    black background and the key columns 396..399 are the input's; every artwork pixel is neutral (red = blue), so no
    red is left in any of the three;
  * 0x110: every artwork pixel is pure white times its coverage (red letter R5 / 18, grey mark / "db" pixel G6 / 51):
    (round(31 a), round(63 a), round(31 a)), halves up, computed here; the full pixels are 0xFFFF; both antialias ramps
    kept (one value per step, green never falls as the coverage rises);
  * 0x10f / 0x10e: every artwork pixel is that white scaled by the stock fade's factor (measured here: the stock level's
    full grey over 0x110's, 8-bit red = 99 / 206, 49 / 206; = the builder's and the syms'), or 0 where the stock level
    had 0; and, independently of the factor, each pixel's green is within 2 (mark / "db") / 3 (letters) steps of the
    stock level's own pixel brought to full white (green x 63 / 51, red x 63 / 18): the stock fade, pixel by pixel;
  * the three results' sha256 are the pinned ones (here, build_logo.NEW_SHA and the stage's syms);
  * the image lookup (FUN_08b29708 with the earlier stages' hooks in front) hands out each picture: 400 x 88, its own pixel
    memory, these pixels;
  * the start-up screen's step table 0x08e63ac0 (steps 3..5: node 3, ids 0x10e / 0x10f / 0x110 at (202,230), 100 / 100 /
    1400 ms), the rekordbox node 0x08e7aaa0 (id 0x10e) and the main panel's no-medium node 0x08e3bc34 (id 0x110) still name
    these pictures and are the input's bytes.
usage: verify_logo.py <out app> <in app>
"""
import sys, os, struct, json, hashlib
from collections import defaultdict
from fractions import Fraction
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import build_logo as BL

B = 0x08000000
OUT, IN = (open(p, 'rb').read() for p in sys.argv[1:3])
SY = json.load(open(sys.argv[1] + '.syms.json'))
W, H, IDS, TOP = BL.W, BL.H, BL.IDS, BL.TOP
LOOKUP, DIRBASE_VAR = 0x08b29708, 0x0e709f28
total = fails = 0


def check(c, m):
    global total, fails
    total += 1
    if not c:
        fails += 1
        print("  FAIL:", m)
    else:
        print("  ok  ", m)


ch = lambda p: (p >> 11, (p >> 5) & 63, p & 31)
red = lambda p: p not in (0, BL.KEY) and ch(p)[1] <= 1 and ch(p)[0] >= 1
onladder = lambda p: p == ((ch(p)[1] >> 1) << 11 | ch(p)[1] << 5 | ch(p)[1] >> 1)
PIX = {L: BL.STOCK[L][0] for L in IDS}
blk = lambda app, L: struct.unpack_from(f'<{W * H}H', app, PIX[L] - B)

print("bytes")
diff = []
for o in range(0, min(len(IN), len(OUT)), 4096):            # (chunked: the whole image, byte for byte where it differs)
    if IN[o:o + 4096] != OUT[o:o + 4096]:
        diff += [i for i in range(o, min(o + 4096, len(IN), len(OUT))) if IN[i] != OUT[i]]
spans = [(PIX[L], PIX[L] + W * H * 2) for L in IDS]
check(len(OUT) == len(IN) and diff and all(any(lo <= B + i < hi for lo, hi in spans) for i in diff) and
      all(any(lo <= B + i < hi for i in diff) for lo, hi in spans),
      f"{len(diff)} changed bytes, all inside the three pictures' pixels {spans[0][0]:#x}..{spans[-1][1]:#x}, each touched; same size")
check(SY['IDS'] == list(IDS) and SY['PIX'] == [PIX[L] for L in IDS] and SY['PIX_END'] == [p + W * H * 2 for p in SY['PIX']],
      "syms: ids 0x10e / 0x10f / 0x110 and their pixel blocks")
for L in IDS:
    r = BL.IMGDIR + 44 * L - B
    check(OUT[r:r + 44] == IN[r:r + 44] and hashlib.sha256(OUT[r:r + 44]).hexdigest() == BL.STOCK[L][1] and
          hashlib.sha256(IN[PIX[L] - B:PIX[L] - B + W * H * 2]).hexdigest() == BL.STOCK[L][2],
          f"{L:#x}: directory record the stock one (400 x 88 RGB565, pixels {PIX[L]:#x}), input pixels the stock art")

print("pixels")
# (the whole artwork pure white)
I110, O110 = blk(IN, TOP), blk(OUT, TOP)
neutral = lambda p: p not in (0, BL.KEY) and ch(p)[0] == ch(p)[2]
grey = lambda p: p not in (0, BL.KEY) and onladder(p)
letters = [k for k in range(W * H) if red(I110[k])]
greys = [k for k in range(W * H) if grey(I110[k])]
art = set(letters) | set(greys)
check(all(BL.inside(k % W, BL.LETTERS) for k in letters) and len(letters) == 3610 and
      all(BL.inside(k % W, (BL.MARK, BL.D_COLS, BL.B_COLS)) for k in greys) and len(greys) == 3523 and
      not any(neutral(I110[k]) for k in letters) and
      art == {k for k in range(W * H) if I110[k] not in (0, BL.KEY)},
      f"0x110 stock art: {len(letters)} red letter pixels in the letter columns {BL.LETTERS} (none with red = blue), "
      f"{len(greys)} ladder greys in the mark / \"db\" columns, nothing else but black and the key colour")
# coverage (exact): red letter R5 / 18, grey G6 / 51; white(a, f) = (round(31 a f), round(63 a f), round(31 a f)), halves up
cov = {k: (ch(I110[k])[0], 18) if k in letters else (ch(I110[k])[1], 51) for k in art}
def wh(k, fn, fd):
    n, d = cov[k]
    r = (2 * 31 * n * fn + d * fd) // (2 * d * fd)
    g = (2 * 63 * n * fn + d * fd) // (2 * d * fd)
    return r << 11 | g << 5 | r
for L in IDS:
    i_, o_ = blk(IN, L), blk(OUT, L)
    chg = [k for k in range(W * H) if i_[k] != o_[k]]
    check(set(chg) <= art and all(neutral(o_[k]) or o_[k] == 0 for k in art) and not any(red(o_[k]) and not neutral(o_[k]) for k in range(W * H)) and
          len(chg) == SY['CHANGED'][IDS.index(L)],
          f"{L:#x}: {len(chg)} pixels changed, all artwork pixels of the stock art (mark, \"db\", letters); every artwork "
          f"pixel neutral or black, no red left")
    zones = {'black background': [k for k in range(W * H) if I110[k] == 0],
             'key columns': [k for k in range(W * H) if BL.inside(k % W, [BL.KEYCOLS])]}
    for zn, ks in zones.items():
        check(ks and all(o_[k] == i_[k] for k in ks), f"{L:#x}: {zn} unchanged ({len(ks)} px)")
# 0x110: pure white times the coverage, the ramps, the peak
check(all(O110[k] == wh(k, 1, 1) for k in art), "0x110: every artwork pixel = pure white x its coverage (computed here)")
for nm, ks, n in (('letters', letters, 18), ('mark / "db"', greys, 51)):
    ramp = defaultdict(set)
    for k in ks:
        ramp[cov[k][0]].add(O110[k])
    rs = sorted(ramp)
    check(len(rs) == n and all(len(ramp[r]) == 1 for r in rs) and
          all(ch(min(ramp[a]))[1] <= ch(min(ramp[b]))[1] for a, b in zip(rs, rs[1:])) and ramp[rs[-1]] == {BL.WHITE},
          f"0x110 {nm}: the antialias ramp kept: {n} steps, one value each, green non-decreasing, the full step 0xFFFF")
# 0x10f / 0x10e: the stock fade's factor, measured here on the stock pixels
FULL = [k for k in greys if ch(I110[k])[1] == 51]
for L in IDS[:2]:
    iL, oL = blk(IN, L), blk(OUT, L)
    v = {iL[k] for k in FULL}
    r5 = ch(min(v))[0]
    fn, fd = (r5 << 3 | r5 >> 2), (25 << 3 | 25 >> 2)
    check(len(v) == 1 and [fn, fd] == (SY.get('FADE') or [None] * 3)[IDS.index(L)] and BL.FADE[L] == Fraction(fn, fd),
          f"{L:#x}: the stock fade factor {fn}/{fd} (its full grey {min(v):#06x} over 0x110's 0xce79) = the builder's / syms'")
    bad = [k for k in art if oL[k] != (wh(k, fn, fd) if iL[k] else 0)]
    check(not bad, f"{L:#x}: every artwork pixel = the white scaled by {fn}/{fd}, 0 where the stock level had 0 {bad[:4]}")
    dev = [k for k in art if iL[k] and abs(ch(oL[k])[1] * (51 if k in greys else 18) -
                                           (ch(iL[k])[1] if k in greys else ch(iL[k])[0]) * 63) > (2 if k in greys else 3) * (51 if k in greys else 18)]
    check(not dev, f"{L:#x}: pixel by pixel within 2 / 3 green steps of the stock level brought to full white {dev[:4]}")
print("result")
# the result sha256 pinned here too, not only in build_logo.NEW_SHA
PINNED = {0x10e: '978c632891aa081dcd8b001af295c5692c0a3d587e88852218549a02597251e7',
          0x10f: '5af6670e0df82b289e63f9e24c0691237d4a66b958ce300c7d83815f3c191245',
          0x110: '9e7efa07ff0e4846c5cedbfc6c81760cfeda53b3b0a98bfb03ad00a90a8755c2'}
for j, L in enumerate(IDS):
    sha = hashlib.sha256(OUT[PIX[L] - B:PIX[L] - B + W * H * 2]).hexdigest()
    check(sha == PINNED[L] == BL.NEW_SHA[L] == SY['NEW_SHA'][j] and SY['STOCK_SHA'][j] == BL.STOCK[L][2] and SY.get('OPTION') == 'B',
          f"{L:#x}: sha256 {sha[:16]} (pinned, option B)")
print("lookup")
c = CPU(bytearray(OUT))
c.poke32(DIRBASE_VAR, BL.IMGDIR)
for L in IDS:
    c.r = [0] * 15 + [0x0fff0000]
    rr = c.call(LOOKUP, [L], max_steps=400000)
    ok = rr and (c.read(rr + 4, 2), c.read(rr + 6, 2)) == (W, H) and c.peek32(rr + 12) == PIX[L]
    check(ok and bytes(c.rb(PIX[L] + k) for k in range(0, 2 * W * H, 499)) == OUT[PIX[L] - B:PIX[L] - B + 2 * W * H:499],
          f"the image lookup returns {L:#x}: 400 x 88, pixels {PIX[L]:#x}, these pixels")
print("references")
u16 = lambda app, a: struct.unpack_from('<H', app, a - B)[0]
st = [struct.unpack_from('<HHHHI', OUT, SY['STEPTAB'] + 12 * k - B) for k in range(6)]
check(SY['STEPTAB'] == 0x08e63ac0 and [s[:2] for s in st] == [(2, 0x10b), (2, 0x10c), (2, 0x10d), (3, 0x10e), (3, 0x10f), (3, 0x110)]
      and [s[2:] for s in st[3:]] == [(202, 230, 100), (202, 230, 100), (202, 230, 1400)] and
      OUT[SY['STEPTAB'] - B:SY['STEPTAB'] + 72 - B] == IN[SY['STEPTAB'] - B:SY['STEPTAB'] + 72 - B],
      "start-up screen step table 0x08e63ac0: node 3 fades 0x10e / 0x10f / 0x110 at (202,230) (100 / 100 / 1400 ms), as the input")
RBN, MN = SY['BOOT_NODE'], SY['MAIN_NODE']
check(RBN == 0x08e7aaa0 and MN == 0x08e3bc34 and u16(OUT, RBN + 12) == 0x10e and u16(OUT, RBN + 8) == 202 and u16(OUT, RBN + 10) == 230 and
      u16(OUT, MN + 12) == 0x110 and u16(OUT, MN + 8) == 70 and OUT[RBN - B:RBN + 24 - B] == IN[RBN - B:RBN + 24 - B] and
      OUT[MN - B:MN + 24 - B] == IN[MN - B:MN + 24 - B],
      "the start-up rekordbox node 0x08e7aaa0 (0x10e) and the main panel's no-medium node 0x08e3bc34 (0x110), as the input")
print(f"{total - fails}/{total} checks passed" if not fails else f"{fails} of {total} checks FAILED")
sys.exit(1 if fails else 0)
