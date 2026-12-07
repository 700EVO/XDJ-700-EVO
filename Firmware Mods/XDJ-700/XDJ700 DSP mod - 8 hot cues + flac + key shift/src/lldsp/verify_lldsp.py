#!/usr/bin/env python3
"""verify_lldsp.py <stage 24 app.bin> <final app.bin> [--mutants] : checks stage 25 (build_lldsp.py stage) - the
lossless pipeline on the 700's own DSP, the XDJ-1000MK2's way.  See README.md.

static
  [app]     the final app = stage 24's except: the hooks at 0xc005ae00 (a fresh build of hooks.c; the gap after them still
            0xff up to 0xc005f000, Key Shift's code up to 0xc005ad68 untouched), the 13 site words (each the stock call
            with its 21-bit displacement now to its hook, re-decoded), the uploader literal 0x08c37910 (-> ll_up), dsp_up's
            clear end L_dhi (-> the end of ll_up), and the tail: the module (a fresh build, its CRC-32 right) 32-aligned
            after stage 24's end, then ll_up (re-assembled here byte for byte: the block writer 0x08c3741a with the
            module's image address, 0xc1f40000 and its size, then on into the size getter 0x08d78abe).  The probe's
            branch word 0xc004c914 is the stock one.
  [code]    hooks and module: no B14; no mvk/mvkh pair forms a peripheral / cache-control / EMIF address
            (brick_guard.PERIPH); no control register but a TSCL read and the SPLOOP count (ILC / RILC).
  [layout]  module image + .bss + stack inside 0xc1f40000..0xc2000000; the library's constants inside L2
            0x11835e00..0x11836800.
dynamic (tests/lldsp/hooktest.c on the cdj-v12 C66x core): the final app's DDR program + the module, driven as the
  engine drives its AAC decoder: FLAC 16 / 24 bit, 44.1 / 48 kHz, stereo / mono (afconvert) and verbatim FLACs (1152 /
  4608 blocks, one decoded from SDRAM), from the file start and from a frame (the request's STREAMINFO), ALAC 16 / 24
  bit stereo / mono (afconvert), the shared-RAM planes not zero, an open MP3 handle, the decoder state kept across
  streams; inert: a broken module, another request type, a refused request, a foreign handle.  Output bit-exact with
  the source; L2 / shared RAM restored around every hook call; SDRAM writes only the module's own and the hooks' data;
  the seek lookup = the frame record.  Plus the host test (tests/lldsp/run_host_test.py: the decoders' framing).
--mutants: the same run against broken hooks / modules / uploaders (below): each must FAIL.
Exit status 1 on any failure."""
import json, os, re, shutil, struct, subprocess, sys, tempfile, wave, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
TEST = os.path.abspath(os.path.join(HERE, '..', '..', 'tests', 'lldsp'))
sys.path.insert(0, TEST)
import build_lldsp as bl                                   # noqa: E402
import brick_guard as bg                                   # noqa: E402  (const_pairs, PERIPH)
import media                                               # noqa: E402
from xdjtools import c6x                                   # noqa: E402

B = 0x08000000
C66X = os.path.expanduser('~/cdj-v12')
F_PLANES, F_MP3, F_KEEP, F_BADCRC, F_PASS, F_REJECT = 1, 2, 4, 8, 16, 32
fails = 0


def check(c, msg):
    global fails
    if not c:
        fails += 1
        print('  FAIL ' + msg)
    return c


# ------------------------------------------------------------------ static
def code_checks(dis, img, base, what):
    """[code] on a fresh build: no B14 (build), constants, control registers"""
    bl.no_b14(dis, what)
    hw = [(hex(a), r, hex(v)) for a, r, v in bg.const_pairs(img, base) if bg.periph(v)]
    check(not hw, '[code] %s forms peripheral addresses: %s' % (what, hw[:4]))
    mvc = set(re.findall(r'\tmvc \.S2X? ([a-z0-9]+),([a-z0-9]+)', dis))
    bad = [m for m in mvc if not (m == ('tscl', m[1]) or m[1] in ('ilc', 'rilc'))]
    check(not bad, '[code] %s touches control registers: %s' % (what, bad))
    return len(hw) == 0 and not bad


def static(s24, fin, tmp):
    a, b = open(s24, 'rb').read(), open(fin, 'rb').read()
    sa, sb = json.load(open(s24 + '.syms.json')), json.load(open(fin + '.syms.json'))
    L = sb.get('lldsp', {})
    img, ms = bl.build_module(os.path.join(tmp, 'm'))
    hk, hs = bl.build_hooks(tmp)
    mdis, hdis = open(os.path.join(tmp, 'm', 'lld_module.dis')).read(), open(os.path.join(tmp, 'hooks.dis')).read()
    da = bl.ddr_blob_of(sa)
    check(da == bl.ddr_blob_of(sb), '[app] DDR blob place')
    A, Bd = a[da - B:da - B + bl.DDR_LEN], b[da - B:da - B + bl.DDR_LEN]
    g0 = bl.HK_AT - bl.DSP
    check(Bd[g0:g0 + len(hk)] == hk, '[app] the hooks are not a fresh build of hooks.c')
    check(Bd[g0 + len(hk):bl.GAP[1] - bl.DSP] == b'\xff' * (bl.GAP[1] - bl.HK_AT - len(hk)), '[app] the gap after the hooks is not free')
    check(A[bl.KS_END - bl.DSP:bl.GAP[1] - bl.DSP] == b'\xff' * (bl.GAP[1] - bl.KS_END), '[app] stage 24: the gap after Key Shift')
    check(Bd[bl.KS_END - bl.DSP:g0] == b'\xff' * (g0 - (bl.KS_END - bl.DSP)), '[app] 0xff between Key Shift\'s end and the hooks')
    ba, bb = c6x.Blob(A, bl.DSP), c6x.Blob(Bd, bl.DSP)
    check(ba.word(bl.PROBE_SITE) == bb.word(bl.PROBE_SITE) == bl.PROBE_WORD, '[app] the probe site %#x is not the stock branch' % bl.PROBE_SITE)
    site_bytes = set()
    x1 = c6x.Dis(ba).decode([s for s, _, _ in bl.SITES])
    x2 = c6x.Dis(bb).decode([s for s, _, _ in bl.SITES])
    for site, orig, hook in bl.SITES:
        site_bytes.update(range(site - bl.DSP, site - bl.DSP + 4))
        check(bb.word(site) == bl.site_word(ba.word(site), hs[hook], site) and
              x2[site] == x1[site].replace('%#010x' % orig, '%#010x' % hs[hook]) and ('%#010x' % orig) in x1[site],
              '[app] site %#x: %s -> %s (%s)' % (site, x1[site], x2[site], hook))
    dd = [i for i in range(bl.DDR_LEN) if A[i] != Bd[i] and not (g0 <= i < g0 + len(hk)) and i not in site_bytes]
    check(not dd, '[app] DSP program bytes changed outside the hooks and the 13 site words: %s' % [hex(bl.DSP + i) for i in dd[:6]])
    # the SH-4 side
    end0 = B + len(a)
    mod_at = (end0 + 31) & ~31
    code, labels = bl.assemble_up(mod_at + len(img), mod_at, len(img))
    up_end = (mod_at + len(img) + len(code) + 3) & ~3
    dhi = int(sa['labels']['L_dhi'], 16) if isinstance(sa['labels']['L_dhi'], str) else sa['labels']['L_dhi']
    check(len(b) == up_end - B, '[app] final length %#x, want %#x' % (len(b), up_end - B))
    check(b[end0 - B:mod_at - B] == bytes(mod_at - end0) and b[mod_at - B:mod_at - B + len(img)] == img,
          '[app] the module in the image is not a fresh build (32-aligned after stage 24\'s end %#x)' % end0)
    check(b[mod_at - B + len(img):mod_at - B + len(img) + len(code)] == code, '[app] ll_up is not the re-assembled one')
    u32 = lambda d, x: struct.unpack_from('<I', d, x - B)[0]
    check(u32(a, bl.LIT) == bl.LIT_VAL and u32(b, bl.LIT) == labels['ll_up'], '[app] literal %#x: %#x -> %#x' % (bl.LIT, u32(a, bl.LIT), u32(b, bl.LIT)))
    check(u32(a, dhi) & 0x1fffffff in (end0, (end0 + 3) & ~3) and u32(b, dhi) == 0xa0000000 | up_end,
          '[app] L_dhi %#x: %#x -> %#x, want -> %#x' % (dhi, u32(a, dhi), u32(b, dhi), 0xa0000000 | up_end))
    allowed = [(da + g0 - B, da + g0 + len(hk) - B), (bl.LIT - B, bl.LIT - B + 4), (dhi - B, dhi - B + 4)] + \
        [(da + s - B, da + s - B + 1) for s in site_bytes]
    diff = [i for i in range(len(a)) if a[i] != b[i] and not any(lo <= i < hi for lo, hi in allowed)]
    check(not diff, '[app] app bytes changed outside the expected places: %s' % [hex(B + i) for i in diff[:6]])
    check(zlib.crc32(img[16:]) & 0xffffffff == struct.unpack_from('<I', img, 8)[0] and struct.unpack_from('<I', img, 4)[0] == len(img),
          '[app] module header size / CRC')
    check(L.get('module_at') == mod_at and L.get('ll_up') == labels['ll_up'] and L.get('up_end') == up_end, '[app] symbols')
    print('[app] hooks %d B at %#x (fresh), 13 sites -> hooks (re-decoded), probe site stock; module %d B at %#x (fresh, '
          'CRC ok) -> DSP %#x, ll_up %#x re-assembled, literal %#x -> ll_up, L_dhi -> %#x; nothing else changed'
          % (len(hk), bl.HK_AT, len(img), mod_at, bl.LLDM_BASE, labels['ll_up'], bl.LIT, up_end))
    ok = code_checks(hdis, hk[:hs['__hooks_end'] - bl.HK_AT], bl.HK_AT, 'the hooks')
    text = img[0x0:ms['__lconst_load'] - bl.LLDM_BASE]
    ok &= code_checks(mdis, text, bl.LLDM_BASE, 'the module')
    if ok:
        print('[code] hooks + module: no B14, no peripheral / cache-control constant, no control register but TSCL / ILC')
    check(bl.LLDM_BASE + len(img) <= ms['__bss_start'] <= ms['__stack_hi'] <= bl.LLDM_LIMIT and ms['__lconst_end'] <= 0x11836800,
          '[layout] module %#x..%#x, constants to %#x' % (bl.LLDM_BASE, ms['__stack_hi'], ms['__lconst_end']))
    print('[layout] module image %#x..%#x, .bss to %#x, stack to %#x (limit %#x); constants L2 %#x..%#x'
          % (bl.LLDM_BASE, bl.LLDM_BASE + len(img), ms['__bss_end'], ms['__stack_hi'], bl.LLDM_LIMIT, ms['__lconst_start'], ms['__lconst_end']))
    return Bd, img, ms, hs, hk


# ------------------------------------------------------------------ cases
def wav_ints(path):
    with wave.open(path) as w:
        ch, bw, n = w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    out = []
    for i in range(n * ch):
        v = int.from_bytes(raw[i * bw:i * bw + bw], 'little', signed=True)
        out.append(v)
    return out, ch, bw * 8


def frames_of(exe, path):
    r = subprocess.run([exe, 'frames', path], capture_output=True, text=True)
    return [tuple(int(x) for x in l.split()) for l in r.stdout.split('\n') if l.strip()]


def flac_req(si, start=0, bits_override=None):
    be = lambda o, n: int.from_bytes(si[o:o + n], 'big')
    rate = (si[10] << 12 | si[11] << 4 | si[12] >> 4)
    ch = ((si[12] >> 1) & 7) + 1
    bits = (((si[12] & 1) << 4) | (si[13] >> 4)) + 1
    req = [0] * 48
    req[0], req[1], req[2], req[3], req[4] = 5, bits_override or bits, ch, be(2, 2), rate // 1000
    req[5], req[6], req[7], req[10], req[11], req[24] = 0x1234, 0x5678, be(4, 3), be(0, 2), be(7, 3), start
    return req, rate


def streaminfo(d):
    p = 4
    while True:
        h, ln = d[p], int.from_bytes(d[p + 1:p + 4], 'big')
        if h & 0x7f == 0:
            si = d[p + 4:p + 38]
        p += 4 + ln
        if h & 0x80:
            return si, p


def seek_in(frames, rate):
    """(1/75 s position, first, offset, samples) of the last frame that a 1/75 s position falls into (MK2 c003d494:
    sample = position * rate / 75)"""
    for off, first, n in reversed(frames):
        s75 = -(-first * 75 // rate)
        if first <= s75 * rate // 75 < first + n:
            return s75, first, off, n
    raise AssertionError('no frame holds a 1/75 s position')


def case(kind, flags, req, data, ch, bits, expect, seek=None, rate=44, base=0):
    s75, smp, byt, cnt = seek if seek else (0xffffffff, 0, 0, 0)
    h = struct.pack('<16I', kind, flags, len(data), ch, bits, len(expect) // max(ch, 1), s75 & 0xffffffff,
                    smp & 0xffffffff, byt & 0xffffffff, cnt & 0xffffffff, rate, base, 0, 0, 0, 0)
    return h + struct.pack('<48I', *req) + data + bytes(-len(data) % 4) + struct.pack('<%di' % len(expect), *expect)


def make_cases(med, exe):
    cs, desc = [], []
    flacs = [m for m in med if m['kind'] == 'flac']
    alacs = [m for m in med if m['kind'] == 'alac']
    for i, m in enumerate(flacs):
        d = open(m['path'], 'rb').read()
        si, audio = streaminfo(d)
        fr = frames_of(exe, m['path'])
        ref, ch, bits = wav_ints(m['ref'])
        req, rate = flac_req(si)
        # the whole file from its start; the lookup: a sample in the frame before the last
        fl = (F_PLANES if i == 1 else 0) | (F_MP3 if i == 2 else 0)
        cs.append(case(1, fl, req, d, ch, bits, ref, seek_in(fr[-10:-1], rate), rate // 1000)); desc.append(m['name'] + ' from the start')
        # from a frame in the middle (the request's STREAMINFO), the state kept
        k = len(fr) // 3
        off, first, n = fr[k]
        req2, _ = flac_req(si, first)
        cs.append(case(1, F_KEEP | (F_PLANES if i == 0 else 0), req2, d[off:], ch, bits, ref[first * ch:],
                       seek_in(fr[max(k, len(fr) - 10):], rate), rate // 1000, off))
        desc.append(m['name'] + ' from frame %d (keep)' % k)
    for i, m in enumerate(alacs):
        atom = open(m['cookie'], 'rb').read()
        st = open(m['stream'], 'rb').read()
        ref, ch, bits = wav_ints(m['ref'])
        req = [6] + list(struct.unpack('<9I', atom)) + [0, 0x11, 0x22, 0x33, 0x44] + [0] * 33
        cs.append(case(2, F_PLANES if i == 1 else 0, req, st, ch, bits, ref, (75, -1, -1, -1), m['rate'] // 1000))
        desc.append(m['name'])
    # inert cases
    m = flacs[0]
    d = open(m['path'], 'rb').read()
    si, _ = streaminfo(d)
    req, rate = flac_req(si)
    cs.append(case(1, F_BADCRC, req, b'', 2, 16, [])); desc.append('inert: module CRC broken')
    r3 = list(req); r3[0] = 3
    cs.append(case(1, F_PASS, r3, b'', 2, 16, [])); desc.append('inert: an MP3 request')
    r32, _ = flac_req(si, 0, 32)
    cs.append(case(1, F_REJECT, r32, b'', 2, 16, [])); desc.append('inert: a 32-bit FLAC request (refused)')
    # and once more a stream after the inert ones (the module checked and started again)
    ref, ch, bits = wav_ints(m['ref'])
    cs.append(case(1, 0, req, d, ch, bits, ref, None, rate // 1000))
    desc.append(m['name'] + ' after the inert cases')
    return b'LLDH' + struct.pack('<I', len(cs)) + b''.join(cs), desc


# ------------------------------------------------------------------ the harness
def harness(cache):
    exe = os.path.join(cache, 'hooktest')
    src = os.path.join(TEST, 'hooktest.c')
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(src):
        lib = os.path.join(C66X, 'c6x', 'libc66x.so')
        r = subprocess.run(['cc', '-O2', '-std=c11', '-Wall', '-I' + os.path.join(C66X, 'src/hw/cdj/c6x'), src, lib,
                            '-Wl,-rpath,' + os.path.dirname(lib), '-o', exe], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('hooktest build failed\n' + r.stderr)
    host = os.path.join(cache, 'test_lldec')
    if not os.path.exists(host):
        import run_host_test
        host = run_host_test.build(cache)
    return exe, host


def run(exe, ddr, mod, ms, hs, casesf, tmp):
    open(os.path.join(tmp, 'ddr.bin'), 'wb').write(ddr)
    open(os.path.join(tmp, 'mod.bin'), 'wb').write(mod)
    data = sorted(v for k, v in hs.items() if k in ('hk_calls', 'hk_state'))
    lo = min(data) & ~7
    args = [hex(hs[h]) for h in ('hk_recv', 'hk_aac_open', 'hk_aac_delete', 'hk_aac_info', 'hk_aac_feed', 'hk_aac_decode', 'hk_lookup')]
    # the hooks' data: from the first data symbol of the .data output section to its end (hooks.ld)
    dlo = min(v for k, v in hs.items() if bl.HK_AT <= v < hs['__hooks_end'] and k in ('hk_calls', 'hk_state', 'fl_ok', 'fl_flag'))
    r = subprocess.run([exe, os.path.join(tmp, 'ddr.bin'), os.path.join(tmp, 'mod.bin'), casesf] + args +
                       [hex(dlo & ~7), hex(hs['__hooks_end']), hex(ms['__stack_hi'])], capture_output=True, text=True, timeout=3600)
    del lo
    return r.returncode, r.stdout + r.stderr


# ------------------------------------------------------------------ mutants
MUTANTS = [
    ('hooks: no CRC check', 'hooks.c', 'h->size - 16) != h->crc)', 'h->size - 16) != h->crc && 0)'),
    ('hooks: request type not rewritten', 'hooks.c', '        REQ[REQ_TYPE] = 4;\n', ''),
    ('hooks: info without the handle check', 'hooks.c', '    if (fl_ok && M->is_handle(h))\n        return M->info(h, mode, info);', '    if (fl_ok)\n        return M->info(h, mode, info);'),
    ('hooks: open leaves the priming count', 'hooks.c', '        B14V(B14_SKIPFR) = 0;', ''),
    ('frame: no L2 FIFO restore', 'frame.c', '        cpy64((void *)FIFO, save_fifo, n8);\n', '        { }\n'),
    ('frame: no constants / stack restore', 'frame.c', '    cpy64((void *)LCONST, save_top, SAVE_HI - LCONST);\n', '    { }\n'),
    ('frame: planes not zeroed after', 'frame.c', '            p0[i] = p1[i] = 0;', '            { }'),
    ('frame: planes not restored', 'frame.c', '        cpy32(p0, save_pl, h);\n', '        { }\n'),
    ('module: no base at the first feed', 'module.c', '        base_pending = 0;\n', '        base_pending = 0; b = 0;\n'),
    ('module: ALAC words not rewritten', 'module.c', '    REQ[3] = f.frame_length;\n', ''),
    ('core: float scale off by one bit', 'lld_core.c', '(1u << (bits - 1u))', '(1u << bits)'),
    ('flacdec: seek record of the stream start', 'flacdec.c', 'd->base + d->meta + d->pos0 + d->rd', 'd->base + d->pos0 + d->rd'),
    ('flacdec: wants input after the end', 'flacdec.c', 'd->pend_off >= d->pend_n && !d->env.input_ended(d->env.user)) {', 'd->pend_off >= d->pend_n) {'),
    ('alacdec: wants input after the end', 'alacdec.c', 'd->pend_off >= d->pend_n && !d->env.input_ended(d->env.user)) {', 'd->pend_off >= d->pend_n) {'),
]
UP_MUTANTS = [('uploader: module to the wrong DSP address', 'L_dst:', 0xc1f40020),
              ('uploader: module length short', 'L_len:', -32)]


def mutate(tmp, f, a, b):
    d = os.path.join(tmp, 'lldsp')
    shutil.copytree(HERE, d, ignore=shutil.ignore_patterns('__pycache__'))
    p = os.path.join(d, f)
    s = open(p).read()
    assert a in s, (f, a[:50])
    open(p, 'w').write(s.replace(a, b, 1))
    return d


def build_from(d, out):
    old = bl.HERE, bl.LIB, bl.CFLAGS
    bl.HERE, bl.LIB = d, os.path.join(d, 'lib')
    bl.CFLAGS = [x for x in bl.CFLAGS if not x.startswith('-I')] + ['-I' + bl.LIB, '-I' + d]
    try:
        img, ms = bl.build_module(os.path.join(out, 'm'))
        hk, hs = bl.build_hooks(out)
    finally:
        bl.HERE, bl.LIB, bl.CFLAGS = old
    return img, ms, hk, hs


def main():
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    s24, fin = args
    cache = os.environ.get('LLDSP_VERIFY_CACHE') or os.path.join(tempfile.gettempdir(), 'lldsp_verify')
    os.makedirs(cache, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        ddr, img, ms, hs, hk = static(s24, fin, tmp)
    exe, host = harness(cache)
    r = subprocess.run([sys.executable, '-I', os.path.join(TEST, 'run_host_test.py'), os.path.join(cache, 'media')],
                       capture_output=True, text=True, timeout=1800)
    check(r.returncode == 0 and 'HOST TEST: ALL OK' in r.stdout, '[host] run_host_test.py: %s' % (r.stdout.strip().splitlines() or ['-'])[-1])
    print('[host] the decoders\' framing on the host (whole / from a frame / inside a frame / damaged / cut / big metadata; '
          'ALAC whole / from a packet / broken header / cut): %s' % ('ok' if r.returncode == 0 else 'FAIL'))
    med = media.make(os.path.join(cache, 'media'))
    cb, desc = make_cases(med, host)
    casesf = os.path.join(cache, 'cases.bin')
    open(casesf, 'wb').write(cb)
    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run(exe, ddr, img, ms, hs, casesf, tmp)
    lines = out.splitlines()
    cl = [l for l in lines if l.startswith('case ')]
    for i, l in enumerate(cl):
        print('  %-44s %s' % (desc[i] if i < len(desc) else '?', l))
    for l in lines:
        if l.startswith('  FAIL') or 'bus ' in l or l.startswith('    first'):
            print(l)
    check(rc == 0 and lines and lines[-1] == 'RESULT: OK' and len(cl) == len(desc),
          '[c66x] rc %d, %s, %d / %d cases' % (rc, lines[-1] if lines else '-', len(cl), len(desc)))
    print('[c66x] %d cases on the final app\'s DDR program + the module: output bit-exact, L2 / shared RAM restored around '
          'every hook call, SDRAM writes only the module\'s and the hooks\' own; inert cases call the originals' % len(desc))
    if '--mutants' in sys.argv:
        caught = 0
        g0 = bl.HK_AT - bl.DSP
        for name, f, a, b in MUTANTS:
            with tempfile.TemporaryDirectory() as tmp:
                d = mutate(tmp, f, a, b)
                mimg, mms, mhk, mhs = build_from(d, tmp)
                mddr = ddr
                if f == 'hooks.c':
                    mddr = ddr[:g0] + mhk + ddr[g0 + len(mhk):]
                    mddr = bytearray(mddr)
                    blob = c6x.Blob(bytes(mddr), bl.DSP)
                    for site, orig, hook in bl.SITES:            # (re-point the sites at the mutant's hooks)
                        blob.set_word(site, bl.site_word(blob.word(site), mhs[hook], site))
                    mddr = bytes(blob.d)
                rc, out = run(exe, mddr, mimg if f != 'hooks.c' else img, mms if f != 'hooks.c' else ms,
                              mhs if f == 'hooks.c' else hs, casesf, tmp)
            ok = rc != 0 and 'RESULT: FAIL' in out
            caught += ok
            first = next((l.strip() for l in out.splitlines() if l.startswith('  FAIL')), out.splitlines()[-1] if out else '')
            print('  mutant %-44s %s  (%s)' % (name, 'caught' if ok else 'NOT CAUGHT', first[:100]))
            check(ok, 'mutant not caught: %s' % name)
        for name, lab, v in UP_MUTANTS:                         # the uploader: the static [app] check on a patched app
            from sh4asm import Asm
            Sb = json.load(open(fin + '.syms.json'))['lldsp']
            src = bl.up_source(Sb['module_at'], Sb['module_len'])
            i = src.index(lab) + 1
            old = int(src[i].split()[1], 16)
            src[i] = '.long %#x' % (v if v > 0x10000 else old + v)
            a1 = Asm(Sb['ll_up'])
            for x in src:
                a1.src(x)
            mc = a1.assemble()
            fb = bytearray(open(fin, 'rb').read())
            fb[Sb['ll_up'] - B:Sb['ll_up'] - B + len(mc)] = mc
            with tempfile.TemporaryDirectory() as tmp:
                mf = os.path.join(tmp, 'mut.bin')
                open(mf, 'wb').write(fb)
                shutil.copy(fin + '.syms.json', mf + '.syms.json')
                f0 = fails
                import io, contextlib
                with contextlib.redirect_stdout(io.StringIO()):
                    static(s24, mf, tmp)
                ok = fails > f0
                globals()['fails'] = f0
            caught += ok
            print('  mutant %-44s %s  (the static [app] check)' % (name, 'caught' if ok else 'NOT CAUGHT'))
            check(ok, 'mutant not caught: %s' % name)
        print('[mutants] %d / %d caught' % (caught, len(MUTANTS) + len(UP_MUTANTS)))
    print('RESULT: %s' % ('OK' if not fails else 'FAIL (%d)' % fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
