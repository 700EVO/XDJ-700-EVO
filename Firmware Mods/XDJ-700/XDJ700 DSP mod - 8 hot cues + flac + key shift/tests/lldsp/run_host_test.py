#!/usr/bin/env python3
"""run_host_test.py [cache dir] : builds src/lldsp/flacdec.c + alacdec.c + lld_core.c + the backspin-dj library for the
host (cc, the module's compile-time caps) and runs test_lldec.c on every test medium (media.py).  Exit 1 on a failure."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, '..', '..', 'src', 'lldsp'))
sys.path.insert(0, HERE)
sys.path.insert(0, SRC)
import media                                               # noqa: E402
from build_lldsp import DEFS                               # noqa: E402  (the module's caps)


def build(out):
    exe = os.path.join(out, 'test_lldec')
    srcs = [os.path.join(HERE, 'test_lldec.c')] + [os.path.join(SRC, f) for f in ('flacdec.c', 'alacdec.c', 'lld_core.c')] + \
        [os.path.join(SRC, 'lib', f) for f in ('lossless_flac.c', 'lossless_alac.c')]
    r = subprocess.run(['cc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Wno-unused-parameter', '-fsanitize=address,undefined',
                        '-I' + SRC, '-I' + os.path.join(SRC, 'lib')] + DEFS + srcs + ['-o', exe], capture_output=True, text=True)
    if r.returncode or 'warning' in r.stderr:
        raise SystemExit('test_lldec build: ' + r.stderr)
    return exe


def main():
    cache = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), 'lldsp_media')
    exe = build(cache if os.path.isdir(cache) else tempfile.mkdtemp())
    fails = 0
    for m in media.make(cache):
        if m['kind'] == 'flac':
            cmd = [exe, 'flac', m['path'], m['ref']]
        else:
            cmd = [exe, 'alac', m['stream'], m['cookie'], m['ref']]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        out = (r.stdout + r.stderr).rstrip()
        print('== %s\n%s' % (m['name'], out))
        if r.returncode or not out.endswith('RESULT: OK'):
            fails += 1
    print('HOST TEST: %s' % ('ALL OK' if not fails else '%d FAILED' % fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
