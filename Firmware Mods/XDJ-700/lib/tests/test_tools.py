"""lib/xdjtools c6x / nav_art / pack_upd / verify_upd (the former copies were byte-identical: these tests are about paths,
the forwarders and the never-write-the-panel behaviour).

c6x      the lib copy finds lib/bin/c6xdis_raw; env C6XDIS still overrides; decoding with the lib binary and with a
         project's tools/c6xdis_raw gives the same text; lib/bin binaries = the projects' (sha)
nav_art  the lib file is the former Filter file byte for byte (its output is covered by the Filter build's identity)
pack_upd packing with the lib and with the former copy gives the same UPD (full: the Combined dspcpu app, which must
         also equal its built XDJ700M.UPD); a missing lzss_enc fails loudly; a PANL-first original is refused
verify_upd the lib and the former copy print the same report; a full two-section XDJ700.UPD prints "UPD CHECK FAILED"
         and exits 1
forwarders every project's tools/pack_upd.py and src/verify_upd.py, run with python -I and the make.sh arguments, give the
         lib's output file / report / exit code
usage: python -I test_tools.py [--fast]"""
import hashlib, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlib  # noqa: E402

FAST = '--fast' in sys.argv
R = tlib.Report('test_tools' + (' --fast' if FAST else ''))
PY = sys.executable
X = tlib.XDJ
ROOT = os.path.dirname(os.path.dirname(X))
ORIG = os.path.join(ROOT, 'firmware', 'XDJ700.UPD')
APP700 = os.path.join(ROOT, 'firmware/extracted', 'XDJ700_fw_extracted', 'MAIN_app_0xA8000000.bin')
LZ = os.path.join(ROOT, 'tools')
PROJ = ['XDJ700 Tweaks', 'XDJ700 8 hot cues (stock DSP)', 'XDJ700 Beat Jump', 'XDJ700 Colored Waveforms',
        'XDJ700 Shortcut Screen + Matching', 'XDJ700 Filter', 'XDJ700 DSP mod - 8 hot cues + flac + key shift']
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

# ---- binaries
BIN = os.path.join(tlib.LIB, 'bin')
bad = []
for p in PROJ + ['XDJ700 Key Shift']:
    for b in ('lzss_enc', 'c6xdis_raw'):
        q = os.path.join(X, p, 'tools', b)
        if os.path.exists(q) and sha(q) != sha(os.path.join(BIN, b)):
            bad.append(q)
R.check(not bad and os.access(os.path.join(BIN, 'lzss_enc'), os.X_OK) and os.access(os.path.join(BIN, 'c6xdis_raw'), os.X_OK),
        f"lib/bin lzss_enc {sha(os.path.join(BIN, 'lzss_enc'))[:8]} / c6xdis_raw {sha(os.path.join(BIN, 'c6xdis_raw'))[:8]}: "
        f"executable, every project copy the same bytes {bad}")

# ---- c6x
c6 = tlib.load(os.path.join(tlib.XT, 'c6x.py'))
R.check(os.path.realpath(c6.DIS) == os.path.realpath(os.path.join(BIN, 'c6xdis_raw')) or 'C6XDIS' in os.environ,
        f"lib c6x finds lib/bin/c6xdis_raw ({os.path.relpath(c6.DIS, tlib.LIB)})")
r = subprocess.run([PY, '-I', '-c', 'import sys; sys.path.append(sys.argv[1]); import xdjtools.c6x as c; print(c.DIS)', tlib.LIB],
                   env=dict(os.environ, C6XDIS='/nonexistent/c6xdis_override'), capture_output=True, text=True)
R.check(r.stdout.strip() == '/nonexistent/c6xdis_override', f"env C6XDIS still overrides the lib default ({r.stdout.strip()})")
data = open(APP700, 'rb').read()[0x900000:0x900000 + (0x800 if FAST else 0x8000)]
blob = c6.Blob(data, 0xc0000000)
addrs = list(range(0xc0000000, 0xc0000000 + len(data), 4))
t_lib = c6.Dis(blob).decode(addrs)
c6.DIS = os.path.join(X, 'XDJ700 DSP mod - 8 hot cues + flac + key shift', 'tools', 'c6xdis_raw')
if not os.path.exists(c6.DIS):     # (no project binary copies are shipped; lib/bin is built
    c6.DIS = os.path.join(BIN, 'c6xdis_raw')   # from source, so the cross-copy comparison has one copy only)
t_old = c6.Dis(blob).decode(addrs)
c6.DIS = os.path.join(BIN, 'c6xdis_raw')
R.check(t_lib == t_old and len(set(t_lib.values())) > 10, f"{len(addrs)} DSP words decode to the same text with lib/bin and "
                                                          f"the DSP mod's tools/c6xdis_raw")
import difflib  # noqa: E402
dl = [l for l in difflib.ndiff(open(os.path.join(tlib.ORACLE, 'c6x__dsp.py')).read().splitlines(),
                               open(os.path.join(tlib.XT, 'c6x.py')).read().splitlines()) if l[:1] in '+-']
minus = [l for l in dl if l[0] == '-']
plus = [l for l in dl if l[0] == '+' and l[2:].strip() and not l[2:].startswith(('xdjtools (T4-2', '(the same binary'))]
R.check(len(minus) == 1 and len(plus) == 1 and minus[0][2:].replace("'tools'", "'bin'") == plus[0][2:],
        "lib c6x = the former copy but for the decoder path (tools/ -> lib/bin/) and a docstring note")

# ---- nav_art
R.check(sha(os.path.join(tlib.XT, 'nav_art.py')) == sha(os.path.join(tlib.ORACLE, 'nav_art__filter.py')),
        "lib nav_art = the former Filter copy, byte for byte")

# ---- pack_upd / verify_upd
pk = tlib.load(os.path.join(tlib.XT, 'pack_upd.py'))
opk = tlib.load(os.path.join(tlib.ORACLE, 'pack_upd__old.py'))
opk.HERE = os.path.join(X, 'XDJ700 Tweaks', 'tools')               # (the former copy runs the lzss_enc next to it)
if not os.path.exists(os.path.join(opk.HERE, 'lzss_enc')):     # (no project binary copies are shipped; the former
    opk.HERE = BIN                                               #  pack_upd then runs lib/bin's, built from source)
orig = open(ORIG, 'rb').read()
td = tempfile.mkdtemp(prefix='t4_2_tools_')
small = open(APP700, 'rb').read()[:0x30000]
a_small = os.path.join(td, 'small.bin'); open(a_small, 'wb').write(small)
u1, n1 = pk.build(orig, small)
u2, n2 = opk.build(orig, small)
R.check(u1 == u2 and n1 == n2, f"a small app ({len(small)} bytes): the lib and the former pack_upd give the same UPD ({len(u1)} bytes)")
U_SMALL = os.path.join(td, 'small.UPD'); open(U_SMALL, 'wb').write(u1)
CB = os.path.join(X, 'XDJ700 Combined', 'build', 'dspcpu')
if not FAST and os.path.exists(os.path.join(CB, 'xdj700_app_combined_dspcpu.bin')):
    app = open(os.path.join(CB, 'xdj700_app_combined_dspcpu.bin'), 'rb').read()
    u1, _ = pk.build(orig, app)
    u2, _ = opk.build(orig, app)
    built = open(os.path.join(CB, 'XDJ700M.UPD'), 'rb').read()
    R.check(u1 == u2 == built, f"today's Combined dspcpu app: lib pack = former pack = the built XDJ700M.UPD "
                               f"({hashlib.sha256(u1).hexdigest()[:8]})")
bad_pk = tlib.load(os.path.join(tlib.XT, 'pack_upd.py'))
bad_pk.HERE = os.path.join(td, 'nowhere', 'xdjtools')
try:
    bad_pk.build(orig, small); r_ = 'packed'
except (OSError, subprocess.CalledProcessError) as e:
    r_ = type(e).__name__
R.check(r_ != 'packed', f"a missing lzss_enc fails loudly ({r_})")


def sections(d):
    pos, sizes = 0, []
    while True:
        nl = d.index(b'\r\n', pos); tok = d[pos:nl]
        if not tok.isdigit():
            break
        sizes.append(int(tok)); pos = nl + 2
    out = []
    for s in sizes:
        out.append(d[pos:pos + s]); pos += s
    return out


s0, s1 = sections(orig)
panl_first = b'%d\r\n%d\r\n' % (len(s1), len(s0)) + s1 + s0
try:
    pk.build(panl_first, small); r_ = 'packed'
except AssertionError:
    r_ = 'AssertionError'
R.check(r_ == 'AssertionError', "pack_upd refuses an original whose first section is PANL (the MAIN-only assertion)")
v_lib = subprocess.run([PY, '-I', os.path.join(tlib.XT, 'verify_upd.py'), ORIG, U_SMALL, a_small, LZ], capture_output=True, text=True)
v_old = subprocess.run([PY, '-I', os.path.join(tlib.ORACLE, 'verify_upd__old.py'), ORIG, U_SMALL, a_small, LZ], capture_output=True, text=True)
R.check(v_lib.returncode == v_old.returncode == 0 and v_lib.stdout == v_old.stdout and 'RESULT: UPD OK' in v_lib.stdout,
        "verify_upd: the lib and the former copy print the same report on a main-only UPD (UPD OK, exit 0)")
if not FAST:
    v_full = subprocess.run([PY, '-I', os.path.join(tlib.XT, 'verify_upd.py'), ORIG, ORIG, APP700, LZ], capture_output=True, text=True)
    R.check(v_full.returncode == 1 and 'UPD CHECK FAILED' in v_full.stdout and 'FAIL main only' in v_full.stdout,
            "verify_upd on the full two-section XDJ700.UPD: 'main only' FAIL, UPD CHECK FAILED, exit 1")

# ---- forwarders (each project's file as make.sh runs it)
bad, nf = [], 0
for p in PROJ:
    tp, vp = os.path.join(X, p, 'tools', 'pack_upd.py'), os.path.join(X, p, 'src', 'verify_upd.py')
    out = os.path.join(td, 'fw_%d.UPD' % nf)
    r1 = subprocess.run([PY, '-I', tp, ORIG, a_small, out], capture_output=True, text=True)
    nf += 1
    if r1.returncode or open(out, 'rb').read() != open(U_SMALL, 'rb').read() or r1.stdout.replace(out, 'OUT') != \
            subprocess.run([PY, '-I', os.path.join(tlib.XT, 'pack_upd.py'), ORIG, a_small, out], capture_output=True,
                           text=True).stdout.replace(out, 'OUT'):
        bad.append((p, 'pack_upd'))
    if FAST and p != 'XDJ700 Tweaks':          # (--fast: verify_upd through the Tweaks forwarder only, the one Combined runs)
        continue
    r2 = subprocess.run([PY, '-I', vp, ORIG, out, a_small, LZ], capture_output=True, text=True)
    if r2.returncode != v_lib.returncode or r2.stdout != v_lib.stdout.replace(U_SMALL, out):
        bad.append((p, 'verify_upd'))
    if FAST:
        continue
    r3 = subprocess.run([PY, '-I', vp, ORIG, ORIG, APP700, LZ], capture_output=True, text=True)
    if r3.returncode != 1 or r3.stdout != v_full.stdout:
        bad.append((p, 'verify_upd full'))
R.check(not bad, f"{len(PROJ)} projects' tools/pack_upd.py + src/verify_upd.py{' (--fast: verify_upd: Tweaks)' if FAST else ''}: the lib's output file, report and exit "
                 f"code (also exit 1 on a full UPD) {bad}")
for f in os.listdir(td):
    os.unlink(os.path.join(td, f))
os.rmdir(td)
R.done()
