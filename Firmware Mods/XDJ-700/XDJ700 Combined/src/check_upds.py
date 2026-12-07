#!/usr/bin/env python3
"""check_upds.py <XDJ-700 mods root> <stock 700 app.bin> [cache.json] : no flashable UPD that does
damage may lie in a mod build tree. Every *.UPD under <root>/*/build/ (not in previous/ or history/ folders; the Panel
Recovery project is left out on purpose: its XDJ700P.UPD carries PANL by design) must be
  * main-only: one section starting 'XDJ-700     MAIN', no PANL (a PANL section reprograms the button panel's M16C), and
  * free of the LINK-serving hang's hook: the app's fopen helper FUN_08c544a4 (bytes 0x08c544a4..0x08c544b2) stock
    (an old build_2ex.py self-loader hooked it; run in the LINK DB server's cue cache it raised an address error).
The app is LZSS-decoded only as far as those bytes; results are cached by the file's sha256 in [cache.json].
Also every app-image intermediate *.bin under the same build trees (an app image:
its first 16 bytes are the stock app's) must have the fopen helper stock: a stale stage file with the hook could be
picked up as a later stage's input. Intermediates built while the hook still existed that lie in variant folders
which are not rebuilt (no8hc / dsp, Key Shift's standalone stages) are listed in KNOWN_STALE by path and
sha256: reported as STALE, not failing; any other hooked .bin (a listed path with other bytes too) fails. They leave the list when their variant is rebuilt.
Exit 1 on any failure."""
import sys, os, json, hashlib

root, stock_app = sys.argv[1], open(sys.argv[2], 'rb').read()
cache_p = sys.argv[3] if len(sys.argv) > 3 else None
cache = json.load(open(cache_p)) if cache_p and os.path.exists(cache_p) else {}
B = 0x08000000
FOPEN = (0x08c544a4, 0x08c544b2)
WANT = stock_app[FOPEN[0] - B:FOPEN[1] - B]


def decode_prefix(src, need, fill=0x20):
    """Okumura LZSS (as firmware/extracted/.../tools/lzss.py), stopping once `need` bytes are out."""
    N, F, TH = 4096, 18, 2
    ring = bytearray([fill]) * N
    r, out, i, flags, n = N - F, bytearray(), 0, 0, len(src)
    while i < n and len(out) < need:
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xFF00
            i += 1
            if i >= n:
                break
        if flags & 1:
            c = src[i]; i += 1
            out.append(c); ring[r] = c; r = (r + 1) & (N - 1)
        else:
            if i + 1 >= n:
                break
            lo, hi = src[i], src[i + 1]; i += 2
            pos, ln = lo | ((hi & 0xF0) << 4), (hi & 0x0F) + TH + 1
            for k in range(ln):
                c = ring[(pos + k) & (N - 1)]
                out.append(c); ring[r] = c; r = (r + 1) & (N - 1)
    return out


def app_prefix(main, need):
    """the MAIN section's S2 records above 0x40000 -> the blob (u32 length + LZSS stream) -> the first `need` app bytes"""
    mem = {}
    for ln in main[32:-2].split(b'\r\n'):
        if ln[:2] == b'S2':
            raw = bytes.fromhex(ln[2:].decode())
            a = int.from_bytes(raw[1:4], 'big')
            if a >= 0x40000:
                mem[a] = raw[4:-1]
    lo = min(mem)
    hi = max(a + len(v) for a, v in mem.items())
    blob = bytearray(b'\xff' * (hi - lo))
    for a, v in mem.items():
        blob[a - lo:a - lo + len(v)] = v
    clen = int.from_bytes(blob[:4], 'little')
    return decode_prefix(bytes(blob[4:4 + clen]), need)


def check(path):
    d = open(path, 'rb').read()
    if not d.startswith(b'XDJ-700     MAIN'):
        return 'FAIL: not main-only (a full update file: its PANL section rewrites the button panel)'
    if b'XDJ-700     PANL' in d:
        return 'FAIL: carries a PANL section'
    app = app_prefix(d, FOPEN[1] - B)
    got = bytes(app[FOPEN[0] - B:FOPEN[1] - B])
    if got != WANT:
        return 'FAIL: fopen helper 0x08c544a4 hooked (%s) - the LINK-serving hang' % got.hex()
    return 'ok'


fails = 0
found = []
for proj in sorted(os.listdir(root)):
    if proj.startswith('.') or 'Panel Recovery' in proj:
        continue
    bdir = os.path.join(root, proj, 'build')
    for dp, dns, fns in os.walk(bdir):
        dns[:] = [x for x in dns if x not in ('previous', 'history') and not x.startswith('previous')]
        for fn in fns:
            if fn.upper().endswith('.UPD'):
                found.append(os.path.join(dp, fn))
# app-image intermediates built while the hook still existed, in folders only a no8hc / dsp build or the Key Shift
# standalone build rewrites.
# pinned by path AND sha256: a file rebuilt at one of these paths (different bytes) with the hook FAILS
KNOWN_STALE = {
    'XDJ700 Combined/build/dsp/combined_full.bin':
        '228ccd32d2d6f43f7bc970155e040344b7dff00c8d3f01aa065653735daa9933',
    'XDJ700 Combined/build/dsp/s20_mk2core.bin':
        'a001d044dd3b4534352d6a0ea5bc67362d274976b27e6b8e5c8fa86436490f10',
    'XDJ700 Combined/build/dsp/s21_routeb.bin':
        '2a47a692cd2362332a876029ceed1c16dbff9616235268bf6510cc6264e5f565',
    'XDJ700 Combined/build/dsp/s22_failsafe.bin':
        '198bc036b68054bee8c899fbb020e468e60daf40d013ca278ea954696569f1fd',
    'XDJ700 Combined/build/dsp/s23_cpudec.bin':
        '9ed64533aa1b7e0bb2ad87565fe17e8e43cb6815c6a13b7b6ef43bb23d24678d',
    'XDJ700 Combined/build/dsp/xdj700_app_combined_dsp.bin':
        'c8d32c18ac9911240ce2941b4d8bde17d852840f6a2fb77ebeeaa7fa532bc3d8',
    'XDJ700 Combined/build/no8hc/stages/ks19b_keyshift.bin':
        '43371d825a943763217d8ba187d77cd4485d849236e9fd78b69b0b2c23f0e146',
    'XDJ700 Combined/build/no8hc/stages/s08_2ex.bin':
        'b35cf32ced4b9bf8541e01583bc95e50489f4b08abc5c4dd1a677f3b6dd6f23d',
    'XDJ700 Combined/build/no8hc/stages/s09_link.bin':
        '8b8f5f4d7ed771447a5cf7807ddb6a36fa29729b5fcc08b0888e2b45bcd6d35e',
    'XDJ700 Combined/build/no8hc/stages/s10_phasemeter.bin':
        '929c4a6bfcebfb6f4b3c837ce562ff80ed1542b26f1fc7a30be25d85e003644e',
    'XDJ700 Combined/build/no8hc/stages/s11_qbv.bin':
        '0f5a3345839731cca3a6f16de80b05da1673cace8eed0a10f741c7df82c8f893',
    'XDJ700 Combined/build/no8hc/stages/s12_wcp.bin':
        '0d99259cffca8b7fbb486133cc9978403eb08da0e87e39d35fe46e85d1c1c1ed',
    'XDJ700 Combined/build/no8hc/stages/s13_brake.bin':
        'dc6628fdcd944b0edfba09bad51b043efb25bacfece912f168d676009ad1abaa',
    'XDJ700 Combined/build/no8hc/stages/s14_markers.bin':
        '1a070a873c6fd75028895ecb307d2473d418a94d0778c469fedfe047a3e699a8',
    'XDJ700 Combined/build/no8hc/stages/s15_font.bin':
        '4cc003d39337c80462830fab22589eaff7e62cd7ceef5a3430221aabb4033679',
    'XDJ700 Combined/build/no8hc/stages/s15b_needle.bin':
        '55615a9916503567b75c5778fbd3e28e9425ff3f4097bcc7e0b82fb73668697c',
    'XDJ700 Combined/build/no8hc/stages/s15c_instd.bin':
        'b3388e7a3565f65d90adbfe3a209a9f74925a1bff086eaf3ba4c0809018b60f1',
    'XDJ700 Combined/build/no8hc/stages/s15d_fps.bin':
        'f0b946e66d729291a3759ee4504c4df01f902f6790369daef574a32616fbdb52',
    'XDJ700 Combined/build/no8hc/stages/s15e_rows.bin':
        '95f7043a1216217c12067028a2eac4803a3b7ae2345158f93eff5295dec815e8',
    'XDJ700 Combined/build/no8hc/stages/s15f_version.bin':
        '52715cf743d1dded42526a103a44d144277d36a0a62ecc81fd8e8e9625304cea',
    'XDJ700 Combined/build/no8hc/stages/s16_mysettings.bin':
        '8b1e49563a1db8bcf8f3e5cf57432768939be6fa62e8ef4cfa90a145dc07de70',
    'XDJ700 Combined/build/no8hc/stages/s17_shortcut.bin':
        'a2ea15f1b8e4ddf891cbf6470cda0714ca85516dcb906a6afda2445ccab82349',
    'XDJ700 Combined/build/no8hc/stages/s18_filter.bin':
        '9766acdf35b472c22f11f219617397326797f06f53ab981bb8791a88e371bf95',
    'XDJ700 Combined/build/no8hc/stages/s19_screen.bin':
        '393c291fa8523269712a2b88af37fd185c0184be56692f9af886edc77217b9a7',
    'XDJ700 Combined/build/no8hc/xdj700_app_combined_no8hc.bin':
        'd7096dc732ea3aab2a3182279d35eb8b8b2fe1100f8413ac3f4fd7aaefafdc72',
    'XDJ700 Key Shift/build/ks_stage1.bin':
        '187c8adac410159ddaef357e5ea16cfd174c747fc8b90fc7794c2e8d10e3f4ff',
    'XDJ700 Key Shift/build/ks_stage1_no8hc.bin':
        '7f3c940b67fa4db572b47529834c1fb05a127072081226b041eb5dc062028a91',
    'XDJ700 Key Shift/build/ks_stage2.bin':
        'b1361f4128b0919a23dd44d48fe0a31fe4f55e3d31cb31e0681045a01f623267',
}
HEAD = stock_app[:16]
bins = []
for proj in sorted(os.listdir(root)):
    if proj.startswith('.') or 'Panel Recovery' in proj:
        continue
    for dp, dns, fns in os.walk(os.path.join(root, proj, 'build')):
        dns[:] = [x for x in dns if x not in ('previous', 'history') and not x.startswith('previous')]
        bins += [os.path.join(dp, fn) for fn in fns if fn.endswith('.bin')]
nbin = stale = 0
for p in sorted(bins):
    if os.path.getsize(p) < FOPEN[1] - B:
        continue
    with open(p, 'rb') as f:
        if f.read(16) != HEAD:
            continue                      # not an app image (a DSP module, a blob)
        f.seek(FOPEN[0] - B)
        got = f.read(FOPEN[1] - FOPEN[0])
    nbin += 1
    rel = os.path.relpath(p, root)
    if got != WANT:
        if rel in KNOWN_STALE and hashlib.sha256(open(p, 'rb').read()).hexdigest() == KNOWN_STALE[rel]:
            stale += 1
            print('  STALE (known, pre-2026-11-09, not a stage input of any current build) ' + rel)
        else:
            fails += 1
            print('  FAIL: fopen helper 0x08c544a4 hooked in an intermediate (the LINK-serving hang)  ' + rel)
for p in found:
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    res = cache.get(h) or check(p)
    if res == 'ok':
        cache[h] = res
    else:
        fails += 1
    print(('  ok   ' if res == 'ok' else '  ' + res + '  ') + os.path.relpath(p, root))
if cache_p:
    json.dump(cache, open(cache_p, 'w'), indent=0)
print('check_upds: %d UPD files, %d app-image .bin intermediates (%d known stale), %d failing' % (len(found), nbin, stale, fails))
sys.exit(1 if fails else 0)
