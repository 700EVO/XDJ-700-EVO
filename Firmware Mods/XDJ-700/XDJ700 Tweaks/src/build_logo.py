"""XDJ-700 v1.15: the "rekordbox" logo pure white, mark and every letter (Tweaks stage 14 / Combined stage 15g).

Built on the output of the earlier stages (chainable; it only rewrites stock pixel data in place).

The stock pictures
------------------
* Three stock images carry the logo, 400 x 88 RGB565 (record byte +24 = 2: plain RGB565, no alpha plane), stored raw in
  the image area, one after the other (pixels 0x08216fd0..0x0824a8d0, 211,200 bytes):
      0x10e  pixels 0x08216fd0   the start-up screen's fade-in, step 1 (100 ms)
      0x10f  pixels 0x082282d0   the start-up screen's fade-in, step 2 (100 ms)
      0x110  pixels 0x082395d0   the start-up screen's fade-in, step 3 (1400 ms) and the main screen without a medium
                                 ("Not Loaded.", main panel node 0x08e3bc34 at screen (168,194))
  The start-up screen FUN_08dd2e74 walks the step table at data ROM 0x08e63ac0 (12-byte steps {node, id, x, y, ms}):
  node 2 = the Pioneer DJ logo 0x10b..0x10d (node 0x08e7aa88), node 3 = this logo at (202,230) (node 0x08e7aaa0, initial
  id 0x10e). No code names the ids; no other stage touches these bytes (the image lookup hands the stock record out).
* The artwork: the hexagon mark (columns 22..75) and "d" + "b" (232..263, 271..302) in grey, peak (206,207,206) =
  565 (25,51,25), on the stock grey ladder r = b = g >> 1 (green 1..51 = the antialias ramp into the black background);
  "rekor" (88..229) and "ox" (308..374) in red, peak (148,4,24) = 565 (18,1,3), an antialias ramp red R5 = 1..18.
  Columns 396..399 hold the key colour 0xF81F (transparent). 0x10f / 0x10e are 0x110 dimmed by the stock fade: the full
  grey (25,51,25) becomes (12,25,12) and (6,12,6), i.e. 99 / 206 and 49 / 206 of the 8-bit red (99 = 12 << 3 | 12 >> 2).
* The XDJ-1000MK2 shows the same red letters (its 0x225..0x22a = the 700's 0x10b..0x110 byte for byte); the CDJ-3000's
  skin (img_rekordboxLogo.png) has the mark and every letter pure white with an alpha antialias edge.

What this patch does (all letters white, as the CDJ-3000's logo)
----------------------------------------------------------------
* Every artwork pixel of 0x110 (the mark, "d" + "b" and the red "rekor" + "ox") becomes pure white times its coverage:
  coverage a = R5 / 18 of a red letter pixel, a = G6 / 51 of a grey (mark / "db") pixel; the 0x110 pixel =
  (round(31 a), round(63 a), round(31 a)) (exact fractions, halves up), so a full pixel is 0xFFFF and the antialias
  ramps keep their order and spacing.
* 0x10f / 0x10e: the same white, scaled as the stock fade scales: factor f = the stock level's full grey over the full
  0x110 grey (8-bit red, measured here on the stock pixels and asserted: 99 / 206 and 49 / 206); the pixel =
  (round(31 a f), round(63 a f), round(31 a f)). Where the stock level has a pixel at 0 (the fade rounded it to black)
  it stays 0.
* Changed: 6885 / 7039 / 7127 of the 7133 artwork pixels (0x10e / 0x10f / 0x110; the rest already had the new value),
  41,918 bytes.
* Only artwork pixels change (asserted first: every red pixel lies in the letter columns, the letter columns hold only
  black and red, the mark / "db" columns only black and ladder greys, the key columns only the key colour). The black
  background, the key columns, the records, sizes and places are unchanged: no byte is added, no hook, no lookup change.
  The pictures are type 2 (raw RGB565 in the image area, no compressed stream: nothing to repack, no img_lz), static
  data no code writes at run time, so the copy-back cache rule (ocbp + synco) does not apply either.
* The Pioneer DJ logo (0x10b..0x10d, also red) is outside the request: unchanged.
* Halves are rounded up (not to even, as Python's round does): this matters only for 288 pixels of 0x110, by one green
  step (a = 3/18: green 11, not 10).

usage: build_logo.py <in app (previous stage)> <out app>
"""
import sys, struct, hashlib, json
from fractions import Fraction

B = 0x08000000
IMGDIR = 0x08100000
IDS = (0x10e, 0x10f, 0x110)
TOP = 0x110                                         # the full-brightness picture (the main screen's, the fade's last step)
W, H = 400, 88
KEY = 0xf81f
WHITE = 0xffff
# the stock pictures, asserted before anything is changed: directory record (44 bytes) sha256 and pixel sha256
STOCK = {
    0x10e: (0x08216fd0, '2ce7728bfd3e3d38cf26991f76b0c3b5f35285415b7225ea8a6ae1059882b9b1',
            'e24819a2783b602dccad7a6b4dc10be74126f0f49d328033ce590d1da38b601e'),
    0x10f: (0x082282d0, '9bff4535c933cf56933003db7e9c7bdd2488ee8622dfc13c2c6b7eb37c916a03',
            'ede0abff0a497de40b60ae19fb1385206fb04ee4b535fc034e8f28eea7fe3ca8'),
    0x110: (0x082395d0, 'b765d7e16285fac5095bd47a43368c15d92e0eccce10f8475832f980f5e51b79',
            'e3cee1ee97897098cd2dafccc3da949f9cddbad0216bfd7e80a23ec208851597'),
}
MARK, D_COLS, B_COLS = (22, 75), (232, 263), (271, 302)
LETTERS = ((88, 229), (308, 374))                   # "rekor" (229: the r's antialias column) and "ox"
KEYCOLS = (396, 399)
RED_PEAK, GREY_PEAK = 18, 51                        # red R5 of a full letter pixel; green G6 of the full mark / "db" grey
GREY_FULL = 0xce79                                  # (25,51,25): the full mark / "db" pixel of 0x110
FADE = {0x10e: Fraction(49, 206), 0x10f: Fraction(99, 206), 0x110: Fraction(1)}   # asserted against the stock pixels
# the result (option B), pinned: verify_logo / check_combined compare against these
NEW_SHA = {
    0x10e: '978c632891aa081dcd8b001af295c5692c0a3d587e88852218549a02597251e7',
    0x10f: '5af6670e0df82b289e63f9e24c0691237d4a66b958ce300c7d83815f3c191245',
    0x110: '9e7efa07ff0e4846c5cedbfc6c81760cfeda53b3b0a98bfb03ad00a90a8755c2',
}

ch = lambda p: (p >> 11, (p >> 5) & 63, p & 31)
inside = lambda x, spans: any(a <= x <= b for a, b in spans)
ladder = lambda g: (g >> 1) << 11 | g << 5 | g >> 1          # the stock grey with green g (r = b = g >> 1)
e5 = lambda v: v << 3 | v >> 2                              # a 5-bit channel as 8 bits (the display's expansion)
half_up = lambda q: (2 * q.numerator + q.denominator) // (2 * q.denominator)   # round(q), halves up (q >= 0)


def is_red(p):
    r, g, b = ch(p)
    return p not in (0, KEY) and g <= 1 and r >= 1


def is_grey(p):
    return p not in (0, KEY) and p == ladder(ch(p)[1])


def neutral(p):
    """a grey or white pixel: red = blue (no stock red letter pixel has that, asserted)"""
    return p not in (0, KEY) and ch(p)[0] == ch(p)[2]


def coverage(p):
    """the 0x110 stock artwork pixel -> its coverage (red letter: R5 / 18; mark / "db" grey: G6 / 51)"""
    return Fraction(ch(p)[0], RED_PEAK) if is_red(p) else Fraction(ch(p)[1], GREY_PEAK)


def white(a, f):
    """pure white at coverage a, scaled by the fade factor f: RGB565 (round(31 a f), round(63 a f), round(31 a f))"""
    r, g = half_up(31 * a * f), half_up(63 * a * f)
    return r << 11 | g << 5 | r


def recolour(app):
    """{id: (pixel address, stock pixel tuple, new pixel list, changed count)} - asserts the stock art first"""
    px, out = {}, {}
    for i in IDS:
        pa, rec_hex, sha = STOCK[i]
        r = IMGDIR + 44 * i - B
        assert hashlib.sha256(app[r:r + 44]).hexdigest() == rec_hex, f"image {i:#x}: the stock directory record (400 x 88 RGB565 at {pa:#x})"
        assert IMGDIR + struct.unpack_from('<I', app, r + 32)[0] == pa
        assert hashlib.sha256(app[pa - B:pa - B + W * H * 2]).hexdigest() == sha, f"image {i:#x}: the stock pixels"
        px[i] = struct.unpack_from(f'<{W * H}H', app, pa - B)
    M = px[TOP]
    # the artwork, pixel class by column (0x110): what is red is a letter, the letters hold only red and black
    for y in range(H):
        for x in range(W):
            p = M[y * W + x]
            if inside(x, [KEYCOLS]):
                assert p == KEY, (x, y)
            elif inside(x, LETTERS):
                assert p == 0 or is_red(p), (x, y, hex(p))
            elif inside(x, (MARK, D_COLS, B_COLS)):
                assert p == 0 or is_grey(p), (x, y, hex(p))
            else:
                assert p == 0, (x, y, hex(p))
    assert max(ch(p)[0] for p in M if is_red(p)) == RED_PEAK and max(ch(p)[1] for p in M if is_grey(p)) == GREY_PEAK
    assert ladder(GREY_PEAK) == GREY_FULL
    # the stock fade factor per level: its full grey (one value wherever 0x110 has the full grey) over the full grey
    full = [k for k, p in enumerate(M) if p == GREY_FULL]
    for L in IDS:
        v = {px[L][k] for k in full}
        assert len(v) == 1 and is_grey(min(v)), f"{L:#x}: the stock fade of the full grey {sorted(map(hex, v))}"
        f = Fraction(e5(ch(min(v))[0]), e5(ch(GREY_FULL)[0]))
        assert f == FADE[L], f"{L:#x}: stock fade factor {f}, expected {FADE[L]}"
        # the stock levels draw nothing where 0x110 is black, and their key columns are the key colour
        assert all(px[L][k] == 0 for k, p in enumerate(M) if p == 0), f"{L:#x}: a pixel where 0x110 is black"
        assert all(px[L][k] == KEY for k, p in enumerate(M) if p == KEY), f"{L:#x}: the key columns"
        assert not any(is_red(p) and neutral(p) for p in px[L]), f"{L:#x}: a stock red pixel with red = blue"
    for L in IDS:
        new, n = list(px[L]), 0
        for k, p in enumerate(M):
            if p in (0, KEY):
                continue
            q = white(coverage(p), FADE[L]) if (L == TOP or px[L][k]) else 0
            assert q == 0 or neutral(q), (L, k, hex(q))
            n += new[k] != q
            new[k] = q
        assert all(q in (0, KEY) or neutral(q) for q in new), f"{L:#x}: red left"   # (every stock red pixel has r != b)
        out[L] = (STOCK[L][0], px[L], new, n)
    return out


if __name__ == '__main__':
    src = open(sys.argv[1], 'rb').read()
    img = bytearray(src)
    res = recolour(img)
    syms = {'IDS': list(IDS), 'W': W, 'H': H, 'LETTERS': [list(s) for s in LETTERS], 'MARK': list(MARK),
            'DB': [list(D_COLS), list(B_COLS)], 'KEYCOLS': list(KEYCOLS), 'PIX': [], 'PIX_END': [], 'CHANGED': [],
            'STOCK_SHA': [], 'NEW_SHA': [], 'FADE': [[FADE[L].numerator, FADE[L].denominator] for L in IDS],
            'OPTION': 'B', 'STEPTAB': 0x08e63ac0, 'BOOT_NODE': 0x08e7aaa0, 'MAIN_NODE': 0x08e3bc34}
    for L in IDS:
        pa, old, new, n = res[L]
        blob = struct.pack(f'<{W * H}H', *new)
        img[pa - B:pa - B + W * H * 2] = blob
        sha = hashlib.sha256(blob).hexdigest()
        assert sha == NEW_SHA[L], f"image {L:#x}: result sha256 {sha} is not the pinned one {NEW_SHA[L]}"
        syms['PIX'].append(pa); syms['PIX_END'].append(pa + W * H * 2); syms['CHANGED'].append(n)
        syms['STOCK_SHA'].append(STOCK[L][2]); syms['NEW_SHA'].append(sha)
        print(f"logo: image {L:#x} pixels {pa:#x}..{pa + W * H * 2:#x}: {n} mark / letter pixels white, sha256 {sha[:16]}")
    assert len(img) == len(src)
    open(sys.argv[2], 'wb').write(img)
    json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'))
    print(f"logo: the rekordbox mark + letters pure white in {', '.join(hex(i) for i in IDS)} (in place, {sum(syms['CHANGED'])} px)")
    print("sha256", hashlib.sha256(img).hexdigest())
