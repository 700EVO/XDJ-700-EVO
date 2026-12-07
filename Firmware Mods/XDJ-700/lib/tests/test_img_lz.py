"""lib/xdjtools/img_lz.py (the former 8 hot cues / Beat Jump copy, 237 lines) against the former Filter / Key Shift /
Shortcut copy (oracle/img_lz__small.py, 80 lines) and the 8 hot cues one (oracle/img_lz__big.py).

1. encode: random, flat, striped, stock-app (real data) and real art pixel arrays give byte-identical streams in the lib
   and both former copies; decode gives the same pixels in all three (exact and with data after the end mark);
2. the streams of the built Shortcut Screen stage (Combined build/stages/s17_shortcut.bin, the verify_panel.py method)
   decode identically with the lib and the 80-line copy (skipped when that build is absent);
3. malformed streams (truncated, garbage) fail in both decoders (any exception or a pixel-count mismatch), never pass in
   one; a valid delta (base=) round-trips in the lib;
4. mutation: MIN_MATCH 3 -> 4 in a lib copy changes the streams.
usage: python -I test_img_lz.py [--fast]"""
import json, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlib  # noqa: E402

FAST = '--fast' in sys.argv
R = tlib.Report('test_img_lz' + (' --fast' if FAST else ''))
LIBP = os.path.join(tlib.XT, 'img_lz.py')
lz = tlib.load(LIBP)
small = tlib.load(os.path.join(tlib.ORACLE, 'img_lz__small.py'))
big = tlib.load(os.path.join(tlib.ORACLE, 'img_lz__big.py'))
ROOT = os.path.dirname(os.path.dirname(tlib.XDJ))
APP700 = os.path.join(ROOT, 'firmware/extracted', 'XDJ700_fw_extracted', 'MAIN_app_0xA8000000.bin')

rng = random.Random(7)
arrays = {'flat': [0x1234] * 3000, 'empty1': [5], 'two': [1, 2], 'three': [7, 7, 7],
          'stripes': [(i // 7) % 3 * 0x3333 for i in range(5000)],
          'random-palette': [rng.choice((0, 0xffff, 0x8410, 0x001f)) for _ in range(6000)],
          'random-full': [rng.getrandbits(16) for _ in range(2000)],
          'rows': [((x * 3) ^ (y * 5)) & 0xff for y in range(40) for x in range(118)],
          'long-run': [0] * 0x9000 + [1] * 10}
if os.path.exists(APP700):
    d = open(APP700, 'rb').read()
    for k, off in (('app-code', 0x10000), ('app-data', 0xa00000), ('app-images', 0xc00000)):
        n = 3000 if FAST else 12000
        arrays[k] = list(struct.unpack_from('<%dH' % n, d, off))
bad = []
for name, px in arrays.items():
    a, b, c = lz.encode(px), small.encode(px), big.encode(px)
    if not (a == b == c):
        bad.append((name, 'encode'))
        continue
    for ex in (True, False):
        s = a if ex else a + b'\x34\x12\x00\x00'
        if not (lz.decode(s, len(px), exact=ex) == small.decode(s, len(px), exact=ex) == big.decode(s, len(px), exact=ex) == px):
            bad.append((name, 'decode', ex))
R.check(not bad, f"{len(arrays)} pixel arrays: identical streams in the lib and both former copies, identical decodes {bad}")

# 2. the built Shortcut stage's streams
st = os.path.join(tlib.XDJ, 'XDJ700 Combined', 'build', 'stages')
app, syms = os.path.join(st, 's17_shortcut.bin'), os.path.join(st, 's17_shortcut.bin.syms.json')
if os.path.exists(app) and os.path.exists(syms) and not FAST:
    img, sy = open(app, 'rb').read(), json.load(open(syms))
    B = 0x08000000
    n = sy['CMAX'] - sy['IMG0']
    streams = [struct.unpack_from('<I', img, sy['CTAB'] + 4 * i - B)[0] for i in range(n)]
    bad, tot = [], 0
    for i in range(n):
        r = sy['EXTDIR'] + 44 * i - B
        w, h = struct.unpack_from('<HH', img, r + 4)
        a = streams[i] - B
        end = min([s - B for s in streams if s - B > a] + [sy['SLOT'] - B])
        data = bytes(img[a:end])
        x = y = None
        try:
            x = lz.decode(data, w * h, exact=False)
        except AssertionError as e:
            x = 'A:%s' % e
        try:
            y = small.decode(data, w * h, exact=False)
        except AssertionError as e:
            y = 'A:%s' % e
        tot += w * h
        if x != y or isinstance(x, str):
            bad.append(i)
    R.check(not bad, f"the built Shortcut stage: {n} streams ({tot} pixels) decode identically with the lib and the former "
                     f"copy {bad[:5]}")
else:
    print('  (skipped: the Combined Shortcut stage, ' + ('--fast' if FAST else 'not built') + ')')

# 3. malformed streams
px = arrays['random-palette']
s = lz.encode(px)
mal = {'truncated half': s[:len(s) // 2], 'truncated -2': s[:-2], 'no end mark': s[:-2] + b'\x05\x00',
       'garbage': bytes(rng.getrandbits(8) for _ in range(400)), 'match first': struct.pack('<4H', 0x8003, 1, 0, 0),
       'literal past end': struct.pack('<3H', 0x0010, 1, 2)}
bad = []
for name, m in mal.items():
    res = []
    for mod in (lz, small):
        try:
            res.append(mod.decode(m, len(px)) == px and 'PASS')
        except Exception:
            res.append(False)
    if any(res):
        bad.append((name, res))
R.check(not bad, f"{len(mal)} malformed streams fail in both decoders, never pass in one {bad}")
base = arrays['random-palette'][:3000]
new = list(base); new[100:140] = [0xf800] * 40; new[2990:] = [1] * 10
dlt = lz.encode(new, base)
R.check(lz.decode(dlt, len(new), base=base) == new and big.encode(new, base) == dlt and
        lz.decode_chain([lz.encode(base), dlt], [0, 1], len(new)) == new,
        f"a delta stream (base=, d = 0 keeps) round-trips, as the 8 hot cues copy ({len(dlt)} bytes)")

# 4. mutation
if not FAST:
    mm = tlib.mutate(LIBP, 'MIN_MATCH = 3', 'MIN_MATCH = 4', 'mut_img_lz')
    R.check(any(mm.encode(p) != small.encode(p) for p in arrays.values()), "mutation MIN_MATCH 3 -> 4 in a lib copy changes a stream")
R.done()
