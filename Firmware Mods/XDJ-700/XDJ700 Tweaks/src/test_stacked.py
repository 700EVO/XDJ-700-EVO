"""test_stacked.py [--no-mutants] - host unit tests of the PHASE METER STACKED module (Combined stage s26).

Builds src/stacked/stacked.c with the host C compiler (-DHOST, a host fw.h whose FW_* variables lie in the test's h_mem)
into test_stacked.c and runs it: arithmetic without libgcc (udiv / sdiv / ms_entry), the ANLZ tag finder (PQTZ / PWV3,
the malformed cases), lane tracking (x1 / +-8 %, jumps, pause, search, no grid), the band drawing (0..3 lanes, playhead,
beat ticks / bar starts, pitch ratio, a lane without data, the arrows' columns untouched, the signature), the fetch
scheduler (one request at a time, skipped decks, buffers freed, refused posts) and pm_type.
Then the MUTANTS: each a one-line change to stacked.c that the tests must catch (exit 1 if one survives).
Last line: 'test_stacked: ok ...' or 'test_stacked: FAIL ...'."""
import os, sys, subprocess, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'stacked')
CC = 'cc'                                       # the host C compiler (no env knob: check_env)

HOST_FW = {'OWN_NUM': 0x0, 'STATUS': 0x100, 'PRESENT': 0x1000, 'PMS': 0x3000, 'BIB': 0x3100, 'DETAIL': 0x3200,
           'WS': 0x3300, 'REGION_VAR': 0x3304, 'MODE_VAR': 0x3308, 'MAIN_SCREEN_VAR': 0x330c, 'LAST_A': 0x3310,
           'DBCTX': 0x3314, 'MBX': 0x3318, 'SEL_A': 0x331c, 'SLOT_A': 0x3400, 'CDST': 0x3500, 'IMGDIR': 0x10000}
HOST_NUM = {'STATUS_SZ': 0x11c, 'PRESENT_SZ': 0x3fc, 'PMS_VALID': 0xa5, 'MAGIC': 0x444b5453, 'NODE': 56, 'REG_ST': 0x2a,
            'REG_L': 0x27, 'REG_R': 0x28, 'FIRST_A': 0x47f, 'N_A': 8, 'TX0': 168, 'TX1': 564, 'TY0': 111, 'TY1': 164,
            'PH_CENTER': 268, 'PH_LEFT': 134, 'CD_OFF': 0xa4}
FUNCS = ['GETTIM', 'F_FREE', 'KPACK', 'KID', 'CSTATE', 'SLOTMAP', 'CONN28', 'CONNGET', 'CREL', 'POST', 'SETIMAGE',
         'GETNODE', 'WGRID', 'WWAVE', 'PM_SET']

# (old, new, what) - every one must make the tests fail
MUTANTS = [
    ('return (u32)(((u64)ms * 644245095u) >> 32);', 'return (u32)(((u64)ms * 644245094u) >> 32);', 'ms_entry constant'),
    ('if (r >= d) {', 'if (r > d) {', 'udiv compare'),
    ('if (bib < 1 || bib > 4 || (i && ms <= last))', 'if (bib > 4 || (i && ms <= last))', 'grid_conv: beat in bar 0'),
    ('if (bib < 1 || bib > 4 || (i && ms <= last))', 'if (bib < 1 || bib > 4)', 'grid_conv: times unchecked'),
    ('u32 bib = b[0] | (u32)b[1] << 8,', 'u32 bib = b[0],', 'grid_conv: beat in bar high byte'),
    ('n = (len - RHEAD) >> 4;', 'n = (len - RHEAD + 15) >> 4;', 'grid_conv: partial beat'),
    ('d[4] = (u8)(ms >> 24); d[5] = (u8)(ms >> 16);', 'd[4] = (u8)ms; d[5] = (u8)(ms >> 16);', 'grid_conv: time byte order'),
    ('*count = len - RHEAD;\n    return buf + RHEAD;', '*count = len - RHEAD;\n    return buf + RHEAD - 1;', 'wave_body: head length'),
    ('if (!buf || len <= RHEAD)\n        return 0;\n    *count', 'if (!buf)\n        return 0;\n    *count', 'wave_body: empty reply'),
    ('if (dt > 10000)\n        dt = 10000;', 'if (dt > 100000)\n        dt = 100000;', 'lane_est: dt cap'),
    ('return L->anchor_ms + (u32)(((u64)dt * L->pitch) >> 20);', 'return L->anchor_ms + dt;', 'lane_est: pitch ignored'),
    ("L->anchor_ms = (err > 150 || err < -150) ? t : (u32)((s32)e + (err >> 1));", 'L->anchor_ms = e;',
     'lane_track: no beat correction'),
    ('u32 slack = playing ? 300 : 60;', 'u32 slack = playing ? 30000 : 60000;', 'lane_track: no jump snap'),
    ('if (e + 60 < t0 || e > t1 + 60) {', 'if (0) {', 'lane_track: no paused search snap'),
    ('            L->anchor_ms = grid_ms(L, N - 1);\n            L->b = N - 1;', '            L->anchor_ms = 0;\n            L->b = N - 1;',
     'lane_track: first sync'),
    ('        for (x = ph - 1; x <= ph + 1; x++)\n            px[y * SLOT_W + x] = WHITE;',
     '        for (x = ph - 1; x <= ph; x++)\n            px[y * SLOT_W + x] = WHITE;', 'draw_band: playhead width'),
    ('int h = k == 1 ? ROWS : k == 2 ? 26 : 17;', 'int h = k == 1 ? ROWS : k == 2 ? 27 : 17;', 'draw_band: 2-lane height'),
    ('if (p != own && present(p)) {', 'if (present(p)) {', 'draw_band: own deck shown'),
    ('if (!orange || p == master)', 'if (!orange)', 'draw_band: the master not preferred'),
    ('int pnl = left ? BAND_X0 + GAP : BAND_X1 - GAP - PANEL_W;', 'int pnl = left ? BAND_X0 + GAP - 2 : BAND_X1 - GAP - PANEL_W;',
     'panel: gap to the arrow'),
    ('int lx0 = left ? pnl + PANEL_W + LANE_GAP : BAND_X0 + LANE_GAP', 'int lx0 = left ? pnl + PANEL_W - 4 : BAND_X0 + LANE_GAP', 'lanes over the panel'),
    ('lx1 = left ? BAND_X1 - LANE_GAP : pnl - LANE_GAP;', 'lx1 = left ? BAND_X1 : pnl - LANE_GAP;', 'CENTER: lanes touch the right arrow'),
    (': BAND_X0 + LANE_GAP, lx1', ': BAND_X0, lx1', 'LEFT: lanes touch the left arrow'),
    ('#define FADE_N  36', '#define FADE_N  12', 'fade length'),
    ('return i >= FADE_N ? 256 : udiv(i * 256, FADE_N);', 'return 256;', 'no fade'),
    ('return i >= FADE_N ? 256 : udiv(i * 256, FADE_N);', 'return i >= FADE_N ? 256 : udiv((i + 1) * 256, FADE_N + 1);', 'fade: outermost column not black'),
    ('int e = x - lx0 < lx1 - 1 - x ? x - lx0 : lx1 - 1 - x;', 'int e = x - lx0;', 'no fade at the lanes\' right end'),
    ('int e = x - lx0 < lx1 - 1 - x ? x - lx0 : lx1 - 1 - x;', 'int e = lx1 - 1 - x;', 'no fade at the lanes\' left end'),
    ('            if (fc[x] < 256)\n                c = shade(c, fc[x]);\n', '', 'draw_lane: the waveform not faded'),
    ('            q[x] = 0;', '            q[x] = 0x00010001;', 'draw_band: the clear not black'),
    ('            if (s[c] != KEY)', '            if (1)', 'blit: the transparent colour drawn'),
    ('    d[3] = v <= 16;', '    d[3] = v < 16;', 'cd_digits: red from 16 beats'),
    ('    if (v && !(v & 3)) {', '    if (0) {', 'cd_digits: a whole bar as .0'),
    ('blit(px, x + 27, y, IDOT[set], 0, 0, 0, 0);', 'blit(px, x + 26, y, IDOT[set], 0, 0, 0, 0);', 'readout: the dot column'),
    ('blit(px, x + 44, y + 16, IBARS[set], 0, 0, 0, 0);', 'blit(px, x + 44, y + 15, IBARS[set], 0, 0, 0, 0);', 'readout: Bars row'),
    ('readout(px, pnl + BADGE_W + 5, RD_Y0 + 21, cd[0], 2);', 'readout(px, pnl + BADGE_W + 5, RD_Y0 + 21, cd[0], 1);',
     'our readout orange'),
    ('blit(px, pnl, RD_Y0 + 1, IBADGE + orange - 1, 57, 1, BADGE_W, 18);', 'blit(px, pnl, RD_Y0 + 1, IBADGE + orange, 57, 1, BADGE_W, 18);',
     'the badge of the wrong player'),
    ('return v >= 0x1ff ? -1 : (s32)v;', 'return v > 0x1ff ? -1 : (s32)v;', 'other_cd: 0x1ff shown'),
    ('u32 v = *(volatile u16 *)(rw + FW_CD_OFF);', 'u32 v = *(volatile u32 *)(rw + FW_CD_OFF);', 'other_cd: 32-bit read'),
    ('if (k > 1)\n        for (i = 0; i < k; i++) {', 'if (k > 0)\n        for (i = 0; i < k; i++) {', 'a small badge on a single lane'),
    ('u32 mspc = (u32)(((u64)mspc_n * ratio[list[i]]) >> 16);', 'u32 mspc = mspc_n;', 'draw_band: pitch ratio ignored'),
    ('u16 c = grid_bib(L, i) == 1 ? RED : TICK;', 'u16 c = TICK;', 'draw_lane: bar starts'),
    ('px[y1 * SLOT_W + col] = c;', 'px[(y1 + 1) * SLOT_W + col] = c;', 'draw_lane: bottom tick row'),
    ('for (x = x0; x < x1; x++)\n        px[y * SLOT_W + x] = fc[x]', 'for (x = 0; x < SLOT_W; x++)\n        px[y * SLOT_W + x] = fc[x]',
     'hline over the arrows'),
    ('int want = p != own && present(p) && (key0 & 0xff0000) == 0x010000 && id != 0;',
     'int want = p != own && present(p) && id != 0;', 'fetch_step: non-rekordbox deck fetched'),
    ('    if (r->busy)\n        return;', '', 'fetch_step: two requests in flight'),
    ('                post(0, 0, 0, r->buf_wf, r->buf_grid);  /* nobody wants them any more: back to the heap */\n                return;',
     '                return;', 'fetch_step: stale buffers leaked'),
    ('return udiv((1u << (4 - zoom)) * 20 * 256, 3);', 'return udiv((1u << (4 - zoom)) * 20 * 256, 4);', 'zoom: the scale'),
    ('    if (zoom > 4)\n        zoom = 4;\n    return udiv(', '    return udiv(', 'zoom: unclamped'),
    ('(L->state != L_FAIL || (s32)(ST.frames - L->retry) < 0 || L->tries >= RETRIES))', '(1))', 'fetch_step: a failed fetch asked again at once'),
    ('L->tries = L->state == L_FAIL && L->key0 == key0 && L->id == id ? L->tries + 1 : 0;', 'L->tries = 0;', 'fetch_step: retries unbounded'),
    ('if (c != RED && bars)', 'if (0)', 'draw_lane: beat ticks at every zoom'),
    ('mspc_n >= BARS_ONLY, fc);', 'mspc_n >= 6000, fc);', 'draw_band: bars-only threshold at zoom 2'),
    ('mspc_n >= BARS_ONLY, fc);', 'mspc >= BARS_ONLY, fc);', 'draw_band: bars-only by the lane\'s scale'),
    ('return R8(FW_PMS) <= 2 ? R8(FW_PMS) : 0;', 'return R8(FW_PMS) <= 3 ? R8(FW_PMS) : 0;', 'pm_type range'),
]


def host_fw(tmp):
    lines = ['/* host fw.h (test_stacked.py) */', 'extern unsigned char h_mem[];']
    lines += ['#define FW_%s ((uptr)h_mem + 0x%x)' % (k, v) for k, v in HOST_FW.items()]
    lines += ['#define FW_%s 0x%xu' % (k, v) for k, v in HOST_NUM.items()]
    lines += ['#define FW_%s 0x0u' % k for k in FUNCS]
    open(os.path.join(tmp, 'fw.h'), 'w').write('\n'.join(lines) + '\n')


def build_run(tmp, src_c):
    shutil.copy(src_c, os.path.join(tmp, 'stacked.c'))
    shutil.copy(os.path.join(SRC, 'test_stacked.c'), os.path.join(tmp, 'test_stacked.c'))   # "stacked.c" from tmp
    exe = os.path.join(tmp, 't')
    r = subprocess.run([CC, '-DHOST', '-O1', '-w', '-I' + tmp, '-I' + SRC, os.path.join(tmp, 'test_stacked.c'), '-o', exe],
                       capture_output=True, text=True, cwd=tmp)
    if r.returncode:
        return None, r.stderr[-2000:]
    r = subprocess.run([exe], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


def main():
    src = open(os.path.join(SRC, 'stacked.c')).read()
    with tempfile.TemporaryDirectory() as tmp:
        host_fw(tmp)
        rc, out = build_run(tmp, os.path.join(SRC, 'stacked.c'))
        if rc is None:
            print(out)
            print('test_stacked: FAIL (host build)')
            return 1
        print(out.strip())
        if rc:
            print('test_stacked: FAIL (unit tests)')
            return 1
        base = out.strip().splitlines()[-1]
        if '--no-mutants' in sys.argv:
            print('test_stacked: ok %s (mutants not run)' % base)
            return 0
        survived = []
        for old, new, what in MUTANTS:
            assert src.count(old) == 1, 'mutant anchor not unique / missing: %s' % what
            m = os.path.join(tmp, 'mut.c')
            open(m, 'w').write(src.replace(old, new))
            rc, mo = build_run(tmp, m)
            caught = rc != 0          # a build failure counts as caught only if it is the tests' own exit
            if rc is None:
                caught = False
                what += ' (mutant does not build)'
            print('  %s mutant: %s' % ('caught  ' if caught else 'SURVIVED', what))
            if not caught:
                survived.append(what)
        if survived:
            print('test_stacked: FAIL %d of %d mutants survived: %s' % (len(survived), len(MUTANTS), survived))
            return 1
        print('test_stacked: ok %s; %d / %d mutants caught' % (base, len(MUTANTS), len(MUTANTS)))
        return 0


if __name__ == '__main__':
    sys.exit(main())
