"""MONO WAVEFORM COLOR: the base-colour table sets, generated from the REAL blue-look tables.

Used by build_mono.py (at build time, with asserts) and verify_mono.py (recomputed independently from the same inputs).
Pure Python, no image access: the caller hands in the reference tables (read from its input image) and the BACKGROUND
COLOR bar colours (read from the stock bar pictures in the image).

The blue look's tables (one set = 58 halfwords, see build_mono.py LAYOUT):
  pal  8   the detail / PERFORM palette (shade 0..7), data RAM 0x0e736150 / 0x0e735fa8
  fb   12  the stock no-PWV4 overview palette, data RAM 0x0e7355e0 (index 12 = a stock variable, never touched)
  r1   8   the MK2 overview ramp 1 (outer rows), s06 BLUE1
  r2   8   the MK2 overview ramp 2 (inner rows), s06 BLUE2
  g14  14  the background gradient GRAD14 (s04), GRAD14[j] = pack(0, 4j, 8j)

The recolour (docs/mono_FINDINGS.md; moderate shade depth with a contrast floor):
  * OKLCh.  Each blue shade keeps its OKLab lightness L, its chroma C and its hue offset from the reference blue (palette
    shade 2, 0x037f); the hue is rotated onto the BACKGROUND COLOR bar's hue (GREEN: the offset halved, else lime).
  * pal / fb / r1 / r2: the dark shades are lifted towards the target hue's cusp lightness by LIFT (white stays white);
    g14 is rotated only (the background stays dark).  Out-of-gamut colours lose chroma, keeping L and H.
  * the lift is per colour: the largest of LIFTS (0.5 down to 0) for which every table keeps >= L_FLOOR of the stock
    table's OKLab-L range (YELLOW / GREEN get less than 0.5, the others 0.5);
  * then each table is nudged in RGB565 so that it keeps the reference's distinct-value count and its strict OKLab-L order
    (two reference shades with different L keep different, same-ordered L; equal reference values stay equal; black
    stays black).
Self-test: rotating the reference blue onto itself (lift 0) gives back all 50 reference values.
"""
import math

NAMES = ['PINK', 'RED', 'ORANGE', 'YELLOW', 'GREEN', 'AQUA', 'BLUE', 'PURPLE']      # ColorID 1..8 (stock order)
GENERATED = ['PINK', 'RED', 'ORANGE', 'YELLOW', 'GREEN', 'AQUA', 'PURPLE']         # BLUE = the stock tables (set 0)
TABLES = (('pal', 8, True), ('fb', 12, True), ('r1', 8, True), ('r2', 8, True), ('g14', 14, False))   # (name, n, lifted)
OFFSET_SCALE = {'GREEN': 0.5}
LIFTS = [0.5 - 0.05 * i for i in range(11)]        # 0.5, 0.45, .. 0.0
L_FLOOR = 0.75                                     # each table keeps >= 75 % of the stock table's OKLab-L range
REF565 = 0x037f                                    # palette shade 2, the most saturated blue: the reference hue


def rgb(v):                      # RGB565 -> RGB888, bit replication (as the display shows it)
    r, g, b = v >> 11, v >> 5 & 63, v & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def pack(r, g, b):               # the firmware packer FUN_08db6cd4
    return ((r & 255) >> 3) << 11 | ((g & 255) >> 2) << 5 | ((b & 255) >> 3)


def to565(c):
    return pack(*[max(0, min(255, int(round(x)))) for x in c])


def _s2l(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _l2s(c):
    c = max(0.0, min(1.0, c))
    return 255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)


def oklab(c):
    r, g, b = (_s2l(x) for x in c)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = (math.copysign(abs(x) ** (1 / 3), x) for x in (l, m, s))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _lin(L, a, b):
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def lch(c):
    L, a, b = oklab(c)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def L565(v):
    return oklab(rgb(v))[0]


def _in(L, C, H):
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    return all(-1e-6 <= x <= 1 + 1e-6 for x in _lin(L, a, b))


def from_lch(L, C, H):
    """-> sRGB888, chroma reduced until in gamut (L and H kept)"""
    if not _in(L, C, H):
        lo, hi = 0.0, C
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if _in(L, mid, H) else (lo, mid)
        C = lo
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    return tuple(_l2s(x) for x in _lin(L, a, b))


_CUSP = {}


def cusp_L(H):
    """lightness of the most chromatic in-gamut colour at hue H (0.01 steps)"""
    if H not in _CUSP:
        best = (0, 0)
        for i in range(1, 100):
            L = i / 100
            lo, hi = 0.0, 0.5
            for _ in range(30):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if _in(L, mid, H) else (lo, mid)
            if lo > best[1]:
                best = (L, lo)
        _CUSP[H] = best[0]
    return _CUSP[H]


REF_L, REF_C, REF_H = lch(rgb(REF565))


def recolour(v, target, lift, scale):
    if v == 0:
        return 0
    L, C, H = lch(rgb(v))
    tH = lch(target)[2]
    d = ((H - REF_H + 180) % 360) - 180              # this shade's hue offset from the reference blue
    H2 = (tH + d * scale) % 360
    if lift:
        dd = max(0.0, cusp_L(tH) - REF_L) * lift
        L = L + dd * (1 - L) / (1 - REF_L)
    return to565(from_lch(L, C, H2))


def _dist(a, b):
    x, y = oklab(rgb(a)), oklab(rgb(b))
    return math.dist(x, y)


def nudge(ref, gen):
    """gen (same length as ref): equal ref values -> equal values; the ref's distinct values in strictly increasing
    OKLab L -> the generated ones too, each moved to the nearest RGB565 code (within +-3 per channel) that is above the
    previous one where quantisation merged or swapped two steps.  Returns (table, moved count)."""
    first = {}
    for r_, g_ in zip(ref, gen):
        first.setdefault(r_, g_)
    order = sorted(first, key=lambda v: (L565(v), v))
    assert all(L565(order[i]) < L565(order[i + 1]) for i in range(len(order) - 1)), "reference L not strictly ordered"
    out, prev, moved = {}, None, 0
    for rv in order:
        want = first[rv]
        if rv == 0:
            g = 0
        elif prev is None or (L565(want) > L565(prev) and want not in out.values()):
            g = want
        else:
            r5, g6, b5 = want >> 11, want >> 5 & 63, want & 31
            cands = []
            for dr in range(-3, 4):
                for dg in range(-3, 4):
                    for db in range(-3, 4):
                        rr, gg, bb = r5 + dr, g6 + dg, b5 + db
                        if 0 <= rr < 32 and 0 <= gg < 64 and 0 <= bb < 32:
                            c = rr << 11 | gg << 5 | bb
                            if L565(c) > L565(prev) and c not in out.values():
                                cands.append((_dist(c, want), c))
            assert cands, f"no RGB565 code above {prev:#06x} near {want:#06x}"
            g = min(cands)[1]
            moved += 1
        out[rv] = g
        prev = g
    return [out[r_] for r_ in ref], moved


def lrange(t):
    ls = [L565(v) for v in t]
    return max(ls) - min(ls)


def generate(ref, bars):
    """ref: {table name: [stock values]}; bars: {colour name: (r, g, b)} the bar picture's main colour.
    -> {colour: {'tables': {name: [values]}, 'lift': float, 'ratio': {name: float}, 'moved': int}}"""
    out = {'BLUE': {'tables': {k: list(ref[k]) for k, n, _ in TABLES}, 'lift': None,
                    'ratio': {k: 1.0 for k, n, _ in TABLES}, 'moved': 0}}
    for name in GENERATED:
        sc = OFFSET_SCALE.get(name, 1.0)
        for lift in LIFTS:
            tabs, ratio, moved = {}, {}, 0
            for k, n, lifted in TABLES:
                t, m = nudge(ref[k], [recolour(v, bars[name], lift if lifted else 0.0, sc) for v in ref[k]])
                tabs[k], ratio[k] = t, lrange(t) / lrange(ref[k])
                moved += m
            if all(r >= L_FLOOR for r in ratio.values()):
                break
        else:
            raise AssertionError(f"{name}: no lift keeps {L_FLOOR:.0%} of every table's L range")
        out[name] = {'tables': tabs, 'lift': round(lift, 2), 'ratio': ratio, 'moved': moved}
    return out


def self_test(ref):
    """rotating the reference blue onto itself without a lift reproduces every reference value"""
    tgt = rgb(REF565)
    bad = [(k, v) for k, n, _ in TABLES for v in ref[k] if recolour(v, tgt, 0.0, 1.0) != v]
    return bad


def check_set(ref, t):
    """the build-time asserts for one generated set: -> list of problems (empty = ok)"""
    bad = []
    for k, n, _ in TABLES:
        a, g = ref[k], t[k]
        if len(g) != n:
            bad.append(f"{k}: {len(g)} entries")
            continue
        if len(set(g)) != len(set(a)):
            bad.append(f"{k}: {len(set(g))} distinct values, the stock table has {len(set(a))}")
        for i in range(n):
            for j in range(n):
                if (a[i] == a[j]) != (g[i] == g[j]):
                    bad.append(f"{k}: entries {i} / {j} equal in one table only")
                elif L565(a[i]) < L565(a[j]) and not L565(g[i]) < L565(g[j]):
                    bad.append(f"{k}: OKLab-L order of entries {i} / {j} not kept")
        if lrange(g) < L_FLOOR * lrange(a) - 1e-12:
            bad.append(f"{k}: L range {lrange(g) / lrange(a):.0%} of the stock table's (floor {L_FLOOR:.0%})")
        if (0 in a) != (0 in g) or any((x == 0) != (y == 0) for x, y in zip(a, g)):
            bad.append(f"{k}: black not kept")
    return sorted(set(bad))
