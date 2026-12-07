"""The drift guard: one copy of each shared tool, in lib/xdjtools. Run by Combined make.sh before stage 1.

Under the XDJ-700 folder (not build/, history/, evidence/, previous*, __pycache__, lib/tests/oracle/, lib/xdjtools/):
* every file named sh4asm.py / sh4emu.py / img_lz.py / c6x.py / nav_art.py / pack_upd.py / verify_upd.py must be an
  xdjtools shim (its marker line) for that same tool, and a sh4emu shim must name a profile of lib/xdjtools/sh4emu.py;
* every lzss_enc / c6xdis_raw outside lib/bin must have lib/bin's bytes (a project may keep a copy; a binary that
  differs is an error);
* lib/xdjtools holds all seven modules.
usage: python -I check_no_copies.py [<XDJ-700 folder>]      exit 1 on any finding"""
import hashlib, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(HERE))
LIB = os.path.join(ROOT, 'lib')
TOOLS = ('sh4asm', 'sh4emu', 'img_lz', 'c6x', 'nav_art', 'pack_upd', 'verify_upd')
BINS = ('lzss_enc', 'c6xdis_raw')
MARK = 'xdjtools shim'
SKIP_DIRS = ('build', 'history', 'evidence', '__pycache__')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

bad, shims, bins = [], 0, 0
missing = [t for t in TOOLS if not os.path.isfile(os.path.join(LIB, 'xdjtools', t + '.py'))]
if missing:
    bad.append('lib/xdjtools lacks ' + ', '.join(missing))
prof = set()
emu = os.path.join(LIB, 'xdjtools', 'sh4emu.py')
if os.path.isfile(emu):
    m = re.search(r"^PROFILES = \{([^}]*)\}", open(emu).read(), re.M)
    prof = set(re.findall(r"'(\w+)':", m.group(1))) if m else set()
    if not prof:
        bad.append('lib/xdjtools/sh4emu.py: no PROFILES table')
binsha = {b: sha(os.path.join(LIB, 'bin', b)) for b in BINS if os.path.isfile(os.path.join(LIB, 'bin', b))}
for b in BINS:
    if b not in binsha:
        bad.append('lib/bin lacks ' + b)
for dp, dns, fns in os.walk(ROOT):
    rel = os.path.relpath(dp, ROOT)
    dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith(('previous', '.'))
                    and os.path.join(rel, d) not in (os.path.join('lib', 'tests', 'oracle'), os.path.join('lib', 'xdjtools'),
                                                     os.path.join('lib', 'bin')))
    for fn in sorted(fns):
        p = os.path.join(dp, fn)
        r = os.path.relpath(p, ROOT)
        stem = fn[:-3] if fn.endswith('.py') else None
        if stem in TOOLS:
            t = open(p, encoding='utf-8', errors='replace').read()
            if MARK not in t[:300]:                     # (the shim's docstring starts with the marker)
                bad.append('%s: a real copy of %s.py (no "%s" marker): the one copy is lib/xdjtools/%s.py' % (r, stem, MARK, stem))
                continue
            if stem in ('pack_upd', 'verify_upd'):
                if "'xdjtools', '%s.py'" % stem not in t:
                    bad.append('%s: a forwarder, but not to lib/xdjtools/%s.py' % (r, stem))
            elif 'from xdjtools import %s as _m' % stem not in t:
                bad.append('%s: a shim, but not of xdjtools.%s' % (r, stem))
            if stem == 'sh4emu':
                pm = re.search(r"_m\.profile\('(\w+)'\)", t)
                if not pm or pm.group(1) not in prof:
                    bad.append('%s: no profile of the table %s' % (r, sorted(prof)))
            shims += 1
        elif fn in BINS:
            bins += 1
            if fn in binsha and sha(p) != binsha[fn]:
                bad.append('%s: differs from lib/bin/%s' % (r, fn))
for b in bad:
    print('  FAIL ' + b)
print('check_no_copies: %d shims / forwarders, %d kept binary copies (= lib/bin), %s' % (shims, bins, 'OK' if not bad else 'FAILED'))
sys.exit(1 if bad else 0)
