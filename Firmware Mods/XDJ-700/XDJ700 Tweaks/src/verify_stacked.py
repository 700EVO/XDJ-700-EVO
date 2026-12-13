"""verify_stacked.py <stage 25 app> <final app> <stages dir> --stock <stock 700 app> - static checks of Combined stage 26,
PHASE METER STACKED, with its own mutants (each must fail a check):
  S1 the final app differs from its input only in the module area [ST_BASE, ST_END) and the three hook words (full,
     an input ending below ST_BASE is extended with zero bytes to ST_MAX - PADDED -, nothing else)
  S2 each hook word -> its entry (st_ui / st_touch / st_disp), the entry's previous-value word = the input's hook value
  S3 the module bytes = a fresh build of src/stacked from the recorded FW constants (reproducible; no FPU instruction,
     no undefined symbol: build_stacked.compile_module's own asserts)
  S4 the module lies above Key Shift's END, below ST_MAX (the pinned DSP program at 0x09300000 above that); the rest of the
     zero gap stays zero
  S5 the FW constants are the stage syms' (s03c arrows / s10 phase meter / s12 PLAYHEAD POSITION) and the stock firmware
     entries the module calls are unchanged in the final app (or s20's redirect of the connection-state getter); the stock
     images it blits in place (countdown digits / '.' / Bars, MASTER PLAYER badges: records + pixels) and the countdown
     source's pool word are the stock 700's
Last line: 'verify_stacked: ok ...' or 'verify_stacked: FAIL ...'."""
import os, sys, json, struct, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_stacked as bs

B = bs.B


def checks(llo, fin, sy, stock, sdir, blob_fresh):
    out = []
    u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
    lo, hi, mx = sy['ST_BASE'], sy['ST_END'], sy['ST_MAX']
    hooks = {a: (prev, lab) for a, prev, lab in sy['HOOKS']}
    L = sy['labels']
    # S1
    pad = sy.get('PADDED', False)
    want_len = (mx - B) if pad else len(llo)
    ref = bytes(llo) + bytes(max(0, len(fin) - len(llo))) if pad else llo    # (full) the input + its zero extension
    diff = [B + i for i in range(min(len(ref), len(fin))) if ref[i] != fin[i]]
    stray = [a for a in diff if not lo <= a < hi and not any(w <= a < w + 4 for w in hooks)]
    lenok = len(fin) == want_len and (not pad or (sy['IN_END'] == B + len(llo) <= lo and len(llo) < len(fin)))
    out.append((not stray and lenok, 'S1 only the module %#x..%#x and the 3 hook words changed (%d bytes; stray %s)%s'
                % (lo, hi, len(diff), [hex(a) for a in stray[:4]],
                   '; the input (ending %#x) extended with zeros to %#x' % (B + len(llo), B + len(fin)) if pad else '')))
    # S2
    ok = all(u32(fin, w) == L[lab] and u32(llo, w) == prev and u32(fin, L[lab + '_prev']) == prev
             for w, (prev, lab) in hooks.items()) and sorted(l for p, l in hooks.values()) == ['st_disp', 'st_touch', 'st_ui']
    out.append((ok, 'S2 hooks -> st_ui / st_touch / st_disp, each previous value kept in its _prev word: %s'
                % ', '.join('%#x %#x->%#x' % (w, prev, u32(fin, w)) for w, (prev, lab) in sorted(hooks.items()))))
    # S3
    ok = blob_fresh is not None and fin[lo - B:hi - B][:len(blob_fresh)] != b'' and \
        bytes(fin[lo - B:hi - B]) == bytes(_with_prev(blob_fresh, lo, sy, llo))
    out.append((ok, 'S3 the module = a fresh build of src/stacked (%d B, sha256 %s)' % (hi - lo, sy['blob_sha256'][:16])))
    # S4
    ks = json.load(open(os.path.join(sdir, 'ks19b_keyshift.bin.syms.json')))['END']
    ok = ks <= lo and hi <= mx <= 0x09300000 and lo == bs.ST_BASE and mx == bs.ST_MAX and not any(fin[hi - B:mx - B])
    out.append((ok, 'S4 module %#x..%#x above Key Shift END %#x, below ST_MAX %#x; %#x..%#x zero' % (lo, hi, ks, mx, hi, mx)))
    # S5
    s03c = json.load(open(os.path.join(sdir, 's03c_arrows.bin.syms.json')))
    s10 = json.load(open(os.path.join(sdir, 's10_phasemeter.bin.syms.json')))
    s12 = json.load(open(os.path.join(sdir, 's12_wcp.bin.syms.json')))
    F = sy['FW']
    ok = (F['PMS'], F['PM_SET'], F['WS'], F['FIRST_A'], F['LAST_A'], F['SLOT_A'], F['MAIN_SCREEN_VAR'], F['SEL_A'], F['N_A']) == \
        (s10['PMS'], s10['pm_set'], s12['WS'], s03c['FIRST_A'], s03c['LAST_A'], s03c['SLOT_A'], s03c['MAIN_SCREEN_VAR'],
         s03c['SEL_A'], s03c['CMAX_A'] - s03c['FIRST_A'])
    ent = [k for k, v in bs.FUNCS.items() if fin[v - B:v - B + 16] != stock[v - B:v - B + 16] and k not in sy.get('REDIRECTED', {})]
    ent += [k for k, (a0, a1, pw, ins) in bs.REQF.items() if fin[a0 - B:a1 - B] != stock[a0 - B:a1 - B] or u32(fin, pw) != a0]
    ent += ['wait %#x' % a0 for a0, a1 in bs.REQWAIT if fin[a0 - B:a1 - B] != stock[a0 - B:a1 - B]]
    # the stock images the module blits in place (records + pixels) and the countdown source word
    for i in bs.image_ids():
        r = F['IMGDIR'] + 44 * i - B
        off = F['IMGDIR'] + struct.unpack_from('<I', fin, r + 32)[0] - B
        n = 2 * struct.unpack_from('<H', fin, r + 4)[0] * struct.unpack_from('<H', fin, r + 6)[0]
        if fin[r:r + 44] != stock[r:r + 44] or fin[off:off + n] != stock[off:off + n]:
            ent.append('image %#x' % i)
    if u32(fin, 0x08dc3568) != F['CDST']:
        ent.append('CDST pool')
    out.append((ok and not ent, 'S5 FW constants = the stage syms; the %d firmware entries the module calls unchanged %s'
                % (len(bs.FUNCS), ent)))
    return out


def img_px(d, i):
    r = bs.IMGDIR + 44 * i - B
    return bs.IMGDIR + struct.unpack_from('<I', d, r + 32)[0]


def _with_prev(blob, lo, sy, llo):
    b = bytearray(blob)
    for w, prev, lab in sy['HOOKS']:
        struct.pack_into('<I', b, sy['labels'][lab + '_prev'] - lo, prev)
    return b


def main():
    a = sys.argv[1:]
    stock = open(a[a.index('--stock') + 1], 'rb').read()
    llo_p, fin_p, sdir = [x for i, x in enumerate(a) if x != '--stock' and (i == 0 or a[i - 1] != '--stock')][:3]
    llo, fin = open(llo_p, 'rb').read(), open(fin_p, 'rb').read()
    sy = json.load(open(fin_p + '.syms.json'))['stacked']
    with tempfile.TemporaryDirectory() as tmp:
        blob, msy, _ = bs.compile_module(sy['FW'], sy['ST_BASE'], tmp)
    assert {k.lstrip('_'): v for k, v in msy.items() if k.startswith('_')} == sy['labels'], 'labels differ from the build\'s'
    res = checks(llo, fin, sy, stock, sdir, blob)
    for ok, m in res:
        print(('  ok   ' if ok else '  FAIL ') + m)
    bad = [m for ok, m in res if not ok]
    # mutants: each must fail at least one check
    lo = sy['ST_BASE']
    hw = sy['HOOKS'][0][0]

    def mut_byte(d, a, x=0x01):
        d = bytearray(d); d[a - B] ^= x; return d

    def mut_word(d, a, v):
        d = bytearray(d); struct.pack_into('<I', d, a - B, v); return d
    muts = [('a stray byte outside the module', lambda: mut_byte(fin, 0x08d00001)),
            ('a module byte', lambda: mut_byte(fin, lo + 0x40)),
            ('a hook word pointing at the previous stage', lambda: mut_word(fin, hw, sy['HOOKS'][0][1])),
            ('a _prev word', lambda: mut_word(fin, sy['labels']['st_touch_prev'], 0x08000000)),
            ('a byte after the module', lambda: mut_byte(fin, sy['ST_END'] + 4)),
            ('a called firmware entry', lambda: mut_byte(fin, bs.FUNCS['SETIMAGE'] + 2)),
            ('a pixel of a blitted image', lambda: mut_byte(fin, img_px(fin, 0x335) + 40)),
            ('a blitted image record', lambda: mut_byte(fin, sy['FW']['IMGDIR'] + 44 * 0x2ff + 4))]
    if sy.get('PADDED'):                        # (full) the zero extension: the gap below the module, its length
        muts += [('a byte in the zero gap before the module', lambda: mut_byte(fin, (sy['IN_END'] + lo) // 2 & ~3)),
                 ('the extension 4 KB short', lambda: bytes(fin[:len(fin) - 0x1000]))]
    surv = []
    for what, f in muts:
        m = f()
        if all(ok for ok, _ in checks(llo, m, sy, stock, sdir, blob)):
            surv.append(what)
    print(('  ok   ' if not surv else '  FAIL ') + 'mutants: %d / %d caught %s' % (len(muts) - len(surv), len(muts), surv))
    if bad or surv:
        print('verify_stacked: FAIL %d checks, %d mutants survived' % (len(bad), len(surv)))
        return 1
    print('verify_stacked: ok S1..S5 (module %#x..%#x, %d B; hooks MAIN refresh / TOUCH_LIT / DbCli dispatcher), %d mutants caught'
          % (sy['ST_BASE'], sy['ST_END'], sy['ST_END'] - sy['ST_BASE'], len(muts)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
