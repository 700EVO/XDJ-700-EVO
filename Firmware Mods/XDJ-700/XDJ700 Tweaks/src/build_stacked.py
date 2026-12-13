"""XDJ-700 v1.15: PHASE METER STACKED - Combined stage 26 (dspcpu: after stage 25, last; full: after stage 19c, last).

Stacked waveforms are a 3rd PHASE METER option in place of the 2 phase meter types; the 3rd option is also in the USB
settings menu (MY SETTINGS) and on the SHORTCUT page, and a touch on the area in the main playback screen changes
between the phase meter types and the stacked waveform.

The idea follows the reference (spotdgtl/xdj-1000mk2-plus, MIT, "stacked waveforms": the other linked decks' waveforms
in lanes over the phase meter area, each scrolling with its deck, beat ticks, a common playhead), the look the CDJ-3000
(badge + orange / blue "xx.x Bars" next to the 1-beat arrow, the strip faded in; src/stacked/stacked.c's
header); the code is our own
(the reference patches the MK2's binary; nothing of it is copied - it is a different firmware).  The setting's third
value (STACKED) lives in Tweaks stage 10 (PHASE METER: pm_get 0..2, record byte 5 bit 6), the MY SETTINGS row in
lib/xdjtools/ms_engine.py, the SHORTCUT tile in the Shortcut Screen's build_shortcut.py / st_art.py.

This stage adds one C module (src/stacked/: stacked.c + entry.S, linked at ST_BASE in the free zero gap between Key
Shift's area and the pinned DSP program) and three hooks, each in front of the hook already there:
  * the MAIN screen refresh in the Filter's copy of the screen table (rom(0x08dd2dc0) + 0x18; Beat Jump's ma_ui before):
    st_frame() after it - with PHASE METER = STACKED the band between the two 1-beat arrows of the arrows' image slot
    (Beat Jump arrows, node 56: SLOT_A 536 x 53) is drawn over with the lanes, set with SetImage (the panel redraws)
    only when the picture changes; TYPE 1 / TYPE 2 untouched (stage 10's own phase meter, under the arrows image)
  * the touch chain head TOUCH_LIT (Key Shift's ks_touch before): a tap in the band (main screen, no region held)
    cycles TYPE 1 -> TYPE 2 -> STACKED -> TYPE 1 through stage 10's pm_set (the same setter as MY SETTINGS / SHORTCUT)
  * the DbCli loop's dispatcher pool word 0x08b7ab58 (Colored Waveforms' db_pre before): our message 0x434 + 'STKD'
    fetches a LINK deck's beat grid + detail waveform (PQTZ / PWV3) in the DbCli task through the 700's stock dbserver
    request functions WGRID (0x2204 -> 0x4602) and WWAVE (0x2904 -> 0x4a02), on h433's connection path (build_link.py's
    asserted one); anything else goes on to db_pre.  (The 0x2c04 tag request is not used: it answers only tags the stock
    ANLZ parser does not know - its table at 0x080b47d4 has PQTZ / PWV3 - so PQTZ / PWV3 would come back empty.)
No stock code byte changes; no DSP program byte; no flash write.  Asserted: the hook words' old values, every firmware
function the module calls (16 entry bytes = the stock 700's), the module area zero in the input, no FPU instruction.
The module's place is the same in both variants, ST_BASE..ST_MAX (KS_LIMIT .. 32 KB): dspcpu has it inside the image
(route B's zero run below the pinned DSP program at 0x09300000); the full variant's image ends below it (stage 19c's end,
0x092e01b4), so the input is extended with zero bytes to ST_MAX first (PADDED: the gap from the input's end
to ST_BASE and the reserve after the module zero in the file; RAM below the LINK RGB buffer 0x09300000, free in full).
Everything else the view needs is in both: the Beat Jump arrows' slot (s03c), Key Shift's touch head (ks19b), the
Filter's screen table copy (s19), stage 10's setting, the LINK stage's DbCli dispatcher word (s09).

usage: build_stacked.py <in app> <out app> <stages dir> --stock <stock 700 app>
"""
import os, re, sys, json, struct, subprocess, tempfile, hashlib, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'stacked')


def find_tc(env, target, root):
    """the toolchain's bin folder: $env (it must hold <target>-gcc), else <root>/tools/toolchain/<target>/bin (shipped
    with the source), else the folder of <target>-gcc on the command search path"""
    e = os.environ.get(env)
    if e:
        if os.path.isfile(os.path.join(e, target + '-gcc')):
            return e
        raise SystemExit('set %s to the bin folder of your %s toolchain (see tools/toolchain/README.md): %s has no %s-gcc'
                         % (env, target, e, target))
    d = os.path.normpath(os.path.join(root, 'tools', 'toolchain', target, 'bin'))
    if os.path.isfile(os.path.join(d, target + '-gcc')):
        return d
    w = shutil.which(target + '-gcc')
    if w:
        return os.path.dirname(w)
    raise SystemExit('set %s to the bin folder of your %s toolchain (see tools/toolchain/README.md)' % (env, target))


# the sh-elf toolchain: $SH_TC, else <source root>/tools/toolchain/sh-elf/bin, else sh-elf-gcc on PATH
TC = find_tc('SH_TC', 'sh-elf', os.path.join(HERE, '..', '..', '..', '..'))
CC, NM, OBJCOPY, OBJDUMP = (os.path.join(TC, 'sh-elf-' + t) for t in ('gcc', 'nm', 'objcopy', 'objdump'))
ARCH = ['-ml', '-m4-nofpu', '-mrenesas', '-mdiv=call-div1']
CFLAGS = ARCH + ['-O2', '-ffreestanding', '-fno-builtin', '-ffunction-sections', '-fdata-sections', '-Wall',
                 '-Wno-unused-function']
FPU = re.compile(r'^\s+(f[a-z][a-z0-9./]*\s|\S+\s.*\bfp(scr|ul)\b)')

B = 0x08000000
IMGDIR = 0x08100000
ST_BASE, ST_MAX = 0x092f4000, 0x092fc000        # in the zero gap KS_LIMIT .. the pinned DSP program 0x09300000
TOUCH_LIT, TOUCH_USER = 0x08d5278c, 0x08d5263a
SCRTAB_PTR = 0x08dd2dc0                          # the screen manager's screen-table pointer (s17 / s19 re-point it)
P_DBLOOP, DISP = 0x08b7ab58, 0x08b90d64
# firmware the module calls (functions: their 16 entry bytes must be the stock 700's)
FUNCS = {'GETTIM': 0x08e03318, 'F_FREE': 0x08c54d72, 'KPACK': 0x08cfb35a, 'KID': 0x08cfb37a, 'CSTATE': 0x08b9dc36,
         'SLOTMAP': 0x08b9dbb0, 'CONN28': 0x08b908a6, 'CONNGET': 0x08b90820, 'CREL': 0x08b90946, 'POST': 0x08d8ff54,
         'SETIMAGE': 0x08db580a, 'GETNODE': 0x08db57b4, 'WGRID': 0x08b7612e, 'WWAVE': 0x08b775f4}
# the two dbserver request functions: whole bodies = the stock 700's (and the reply waits they call), their stock callers'
# pool words, and the request / reply numbers they build: (start, end, {pool word of a stock caller}, [(address, insn)])
REQF = {'WGRID': (0x08b7612e, 0x08b7620e, 0x08b87240, [(0x08b76190, 0xe622), (0x08b76196, 0x7604),     # 0x2204
                                                       (0x08b761be, 0xe546), (0x08b761ce, 0x7502)]),   # 0x4602
        'WWAVE': (0x08b775f4, 0x08b776b6, 0x08b9dba0, [(0x08b77636, 0xe629), (0x08b7764a, 0x7604),     # 0x2904
                                                       (0x08b7766e, 0xe54a), (0x08b7767e, 0x7502)])}   # 0x4a02
REQWAIT = [(0x08b72b94, 0x08b72cec), (0x08b72d14, 0x08b72eac)]   # F_WAIT (buffer handed over) / the grid's (malloc copy)
# runtime variables (dysentery status rows)
VARS = {'OWN_NUM': 0x0a8be5e8, 'STATUS': 0x0a8d0150, 'STATUS_SZ': 0x11c, 'PRESENT': 0x0a8be6a8, 'PRESENT_SZ': 0x3fc,
        'DBCTX': 0x09815c08, 'MBX': 0x09813c00, 'REGION_VAR': 0x0c0e75bc, 'MODE_VAR': 0x0ba371d4, 'BIB': 0x0a8be660,
        'DETAIL': 0x0c0e6b7c, 'MAGIC': 0x444b5453, 'NODE': 56, 'REG_ST': 0x2a,
        # the touch band = the arrows image's middle (slot columns 70..465 at screen x 98 + col), y 111..163
        'TX0': 168, 'TX1': 564, 'TY0': 111, 'TY1': 164, 'PH_CENTER': 268,
        # the readouts (CDJ-3000 look): our countdown = the stock blue readout's source (FUN_08dc32b4:
        # r8 = pool 0x08dc3568 = CDST, `mov.l @(16,r8),r12` at 0x08dc34fe); a LINK deck's = its status row +0xa4 (u16)
        'CDST': 0x0c0e6ba0, 'CD_OFF': 0xa4, 'IMGDIR': IMGDIR}
# the stock images the panel blits (the stock countdown sets + the MASTER PLAYER n badges): (first id, count, w, h)
IMAGES = [(0x31b, 11, 16, 20), (0x333, 11, 16, 20), (0x2f4, 11, 16, 20),       # digits 0..9, '-': red / orange / blue
          (0x327, 1, 8, 20), (0x33f, 1, 8, 20), (0x300, 1, 8, 20),             # '.'
          (0x326, 1, 32, 10), (0x33e, 1, 32, 10), (0x2ff, 1, 32, 10),          # "Bars"
          (0x307, 4, 80, 20)]                                                  # MASTER PLAYER 1..4


PM_NODES = (12, 19, 26, 32, 51)                  # stacked.c's PM_NODES (asserted against the main panel's descriptor)


def image_ids():
    return [i for first, n, w, h in IMAGES for i in range(first, first + n)]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(' '.join(cmd) + '\n' + r.stdout + r.stderr)
        raise SystemExit('build_stacked: command failed')
    return r.stdout + r.stderr


def compile_module(fw, base, tmp, defs=()):
    open(os.path.join(tmp, 'fw.h'), 'w').write(
        '/* generated by build_stacked.py */\n' + ''.join('#define FW_%s 0x%xu\n' % (k, v) for k, v in sorted(fw.items())))
    objs, fpu = [], []
    for f in ('stacked.c', 'entry.S'):
        o = os.path.join(tmp, f + '.o')
        run([CC] + CFLAGS + list(defs) + ['-I' + tmp, '-I' + SRC, '-c', os.path.join(SRC, f), '-o', o])
        objs.append(o)
    a = os.path.join(tmp, 'stacked.s')
    run([CC] + CFLAGS + list(defs) + ['-I' + tmp, '-I' + SRC, '-S', os.path.join(SRC, 'stacked.c'), '-o', a])
    fpu += ['stacked.c: ' + l.strip() for l in open(a) if FPU.match(l)]
    fpu += ['entry.S: ' + l.strip() for l in open(os.path.join(SRC, 'entry.S')) if FPU.match(l.split('/*')[0])]
    assert not fpu, 'FPU instructions in the module: %s' % fpu[:5]
    elf = os.path.join(tmp, 'stacked.elf')
    run([CC] + ARCH + ['-nostdlib', '-Wl,--gc-sections', '-T', os.path.join(SRC, 'stacked.ld'),
                       '-Wl,--defsym=ST_BASE=%#x' % base, '-o', elf] + objs)
    syms, und = {}, []
    for l in run([NM, elf]).splitlines():
        p = l.split()
        if len(p) == 3:
            syms[p[2]] = int(p[0], 16)
        elif len(p) == 2 and p[0] == 'U':
            und.append(p[1])
    assert not und, 'undefined symbols (no libgcc here): %s' % und
    dis = run([OBJDUMP, '-d', elf])
    binf = os.path.join(tmp, 'stacked.bin')
    run([OBJCOPY, '-O', 'binary', elf, binf])
    blob = open(binf, 'rb').read()
    assert syms['_st_end'] - base >= len(blob)
    blob += bytes(syms['_st_end'] - base - len(blob))
    return blob, syms, dis


def main():
    a = sys.argv[1:]
    stock_p = a[a.index('--stock') + 1]
    inp, outp, sdir = [x for i, x in enumerate(a) if x != '--stock' and (i == 0 or a[i - 1] != '--stock')][:3]
    img = bytearray(open(inp, 'rb').read())
    stock = open(stock_p, 'rb').read()
    in_end = B + len(img)
    padded = in_end < ST_MAX
    if padded:                                  # (full) the image ends below the module's place: zeros to ST_MAX
        assert in_end <= ST_BASE, 'the input %#x ends inside the module area %#x' % (in_end, ST_BASE)
        img += bytes(ST_MAX - in_end)
    sy = lambda n: json.load(open(os.path.join(sdir, n + '.bin.syms.json')))
    u16 = lambda a_: struct.unpack_from('<H', img, a_ - B)[0]
    u32 = lambda a_: struct.unpack_from('<I', img, a_ - B)[0]
    s03c, s10, s12, ks = sy('s03c_arrows'), sy('s10_phasemeter'), sy('s12_wcp'), sy('ks19b_keyshift')
    wide = os.path.exists(os.path.join(sdir, 'wd19_wide.bin.syms.json'))

    fw = dict(VARS)
    redirected = {}
    for k, v in FUNCS.items():
        e = img[v - B:v - B + 16]
        if e != stock[v - B:v - B + 16]:
            # route B (s20) redirects the connection-state getter to its own (`mov.l @(4,pc),r0; jmp @r0; nop; .long t`, the rest stock):
            # the module calls the entry, as the stock callers (h433, the 0x42f handler) do
            t = struct.unpack_from('<I', e, 6)[0]
            assert k == 'CSTATE' and e[:6] == bytes.fromhex('01d02b400900') and 0x08000000 <= t < 0x09300000 and \
                e[10:] == stock[v - B + 10:v - B + 16], '%s %#x: not the stock entry nor s20\'s redirect' % (k, v)
            redirected[k] = t
        fw[k] = v
    for k, (a0, a1, pw, ins) in REQF.items():
        assert fw[k] == a0 and img[a0 - B:a1 - B] == stock[a0 - B:a1 - B], '%s: not the stock function' % k
        assert u32(pw) == a0 and struct.unpack_from('<I', stock, pw - B)[0] == a0, '%s: its stock caller\'s pool word' % k
        assert all(u16(a) == v for a, v in ins), '%s: its request / reply numbers' % k
    for a0, a1 in REQWAIT:
        assert img[a0 - B:a1 - B] == stock[a0 - B:a1 - B], 'reply wait %#x: not the stock function' % a0
    # build_link.py's own asserts on the connection helpers (h433's model)
    assert [u16(fw['KPACK'] + 2 * i) for i in range(2)] == [0xe2ff, 0xd67e] and \
        [u16(fw['KID'] + 2 * i) for i in range(2)] == [0x000b, 0x1451]
    # the stage-10 / Beat Jump / PLAYHEAD POSITION variables and setter
    fw.update({'PMS': s10['PMS'], 'PMS_VALID': s10['VALID'], 'PM_SET': s10['pm_set'], 'WS': s12['WS'],
               'FIRST_A': s03c['FIRST_A'], 'LAST_A': s03c['LAST_A'], 'SLOT_A': s03c['SLOT_A'],
               'SEL_A': s03c['SEL_A'], 'N_A': s03c['CMAX_A'] - s03c['FIRST_A'],
               'MAIN_SCREEN_VAR': s03c['MAIN_SCREEN_VAR'], 'REG_L': s03c['REG_L'], 'REG_R': s03c['REG_R'],
               'PH_LEFT': 134 if wide else 143})
    assert s03c['MAIN_NODE'] == fw['NODE'] and s03c['IMG_WH'] == [536, 53] and s03c['SLOT_A_SZ'] >= 536 * 53 * 2
    # BPM WITH TWO DECIMALS (bp19, before this stage): its tap's region code
    bp_reg = [sy('bp19_bpm2')['bp']['REG']] if os.path.exists(os.path.join(sdir, 'bp19_bpm2.bin.syms.json')) else []
    assert fw['REG_ST'] not in [s03c['REG_L'], s03c['REG_R'], s03c['REG_P'], 0x1d, 0x1e] + bp_reg
    assert s10['VALID'] == 0xa5 and img[s10['pm_set'] - B:s10['pm_set'] - B + 2] != b'\xff\xff'

    # ---- the countdown source and the images: stock, unchanged by the earlier stages (read in place by the module)
    assert struct.unpack_from('<I', stock, 0x08dc3568 - B)[0] == fw['CDST'] and u32(0x08dc3568) == fw['CDST'] and \
        struct.unpack_from('<H', stock, 0x08dc34fe - B)[0] == 0x5c84, 'the stock blue readout\'s source'
    for i in image_ids():
        r = fw['IMGDIR'] + 44 * i - B
        assert img[r:r + 44] == stock[r:r + 44], 'image record %#x changed' % i
    for first, n, w, h in IMAGES:
        for i in range(first, first + n):
            r = fw['IMGDIR'] + 44 * i - B
            off = fw['IMGDIR'] + struct.unpack_from('<I', img, r + 32)[0] - B
            assert struct.unpack_from('<HH', img, r + 4) == (w, h) and img[r + 24] == 2 and off % 2 == 0 and \
                off + 2 * w * h <= len(stock) and img[off:off + 2 * w * h] == stock[off:off + 2 * w * h], 'image %#x' % i

    # ---- the stock phase meter's top nodes stacked.c hides while STACKED shows (PM_NODES): the main panel's descriptor
    # (build_arrows' MAIN_DESC, 84 nodes): 12 / 19 switch groups (master rows, MASTER PLAYER badge), 26 / 32 / 51 containers
    # (the orange / blue readouts, our rows), every image node under them inside the arrows image's rows (panel y 38..90 =
    # screen 111..163) and right of the left arrow (panel x 70..535); node 56 (the arrows) none of them
    rom = lambda a_: a_ - 0x0e709f28 + 0x08e36fcc if a_ >= 0x0e000000 else a_
    MD = 0x08e3be4c
    mt = rom(u32(MD + 0x38))
    assert u32(MD + 0x3c) == 84
    rec = lambda k: rom(u32(mt + 4 * k))
    assert [img[rec(k) - B] for k in PM_NODES] == [6, 6, 5, 5, 5] and fw['NODE'] not in PM_NODES, 'phase meter nodes'
    for k in list(range(7, 12)) + list(range(13, 19)) + list(range(20, 26)) + list(range(27, 32)) + list(range(33, 38)) + \
            list(range(39, 44)) + list(range(45, 50)):
        x, y, i = struct.unpack_from('<hhH', img, rec(k) - B + 8)
        w, h = struct.unpack_from('<HH', img, IMGDIR + 44 * i - B + 4)
        assert img[rec(k) - B] == 1 and 70 <= x and x + w <= 536 and 38 <= y and y + h <= 91, 'node %d (%d, %d) %dx%d' % (k, x, y, w, h)
    src = open(os.path.join(SRC, 'stacked.c')).read()
    assert 'static const u8 PM_NODES[5] = {%s};' % ', '.join(map(str, PM_NODES)) in src, 'stacked.c PM_NODES'

    # ---- the hooks: their current values (each the previous stage's), the single users
    tab = u32(SCRTAB_PTR)
    ui_w = tab + 0x18
    assert (u32(tab + 0x10), u32(tab + 0x14)) == (1, 0x194), 'screen table entry 1 (MAIN, panel 0x194) at %#x' % (tab + 0x10)
    ui_prev, tw_prev, dp_prev = u32(ui_w), u32(TOUCH_LIT), u32(P_DBLOOP)
    # Key Shift (19b) hooked TOUCH_LIT last (its HOOKS: site, previous value, label); its entry is the chain head now
    assert [s for s, p, l in ks['HOOKS'] if l == 'ks_touch'] == [TOUCH_LIT], 'Key Shift\'s touch hook is not TOUCH_LIT'
    assert 0x08000000 <= ui_prev < 0x09300000 and 0x08000000 <= tw_prev < 0x09300000 and dp_prev != DISP and \
        0x08000000 <= dp_prev < 0x09300000, 'the hooks already lead to the earlier stages (%#x %#x %#x)' % (ui_prev, tw_prev, dp_prev)

    def lit_users(pool):
        out = []
        for o in range(0, min(len(img), 0x08e36fcc - B) - 1, 2):
            w = struct.unpack_from('<H', img, o)[0]
            if w >> 12 == 0xd and (((B + o + 4) & ~3) + (w & 0xff) * 4) == pool:
                out.append(B + o)
        return out
    assert lit_users(TOUCH_LIT) == [TOUCH_USER], 'TOUCH_LIT users %s' % lit_users(TOUCH_LIT)
    assert lit_users(P_DBLOOP) == [0x08b7aa6c, 0x08b7aaa0], 'the DbCli loop\'s dispatcher word users'

    # ---- the module
    assert ks['END'] <= ST_BASE, "Key Shift's area ends above ST_BASE"
    with tempfile.TemporaryDirectory() as tmp:
        blob, msy, dis = compile_module(fw, ST_BASE, tmp)
    end = ST_BASE + len(blob)
    assert end <= ST_MAX, 'module %d B > %d' % (len(blob), ST_MAX - ST_BASE)
    assert B + len(img) >= ST_MAX and not any(img[ST_BASE - B:ST_MAX - B]), 'the module area is not zero in the input'
    img[ST_BASE - B:end - B] = blob
    for w, nm, prev in ((ui_w, '_st_ui', ui_prev), (TOUCH_LIT, '_st_touch', tw_prev), (P_DBLOOP, '_st_disp', dp_prev)):
        struct.pack_into('<I', img, msy[nm + '_prev'] - B, prev)
        struct.pack_into('<I', img, w - B, msy[nm])
    open(outp, 'wb').write(img)
    syms = {'stage': 'build_stacked.py', 'ST_BASE': ST_BASE, 'ST_END': end, 'ST_MAX': ST_MAX, 'ST': msy['_ST'],
            'FW': fw, 'labels': {k.lstrip('_'): v for k, v in msy.items() if k.startswith('_')},
            'HOOKS': [[ui_w, ui_prev, 'st_ui'], [TOUCH_LIT, tw_prev, 'st_touch'], [P_DBLOOP, dp_prev, 'st_disp']],
            'SCRTAB': tab, 'REDIRECTED': redirected, 'blob_sha256': hashlib.sha256(blob).hexdigest(),
            'IN_END': in_end, 'PADDED': padded}
    # the input's syms carried (the final app's syms are read by later checks: stage 25's lldsp keys), ours under 'stacked'
    allsy = json.load(open(inp + '.syms.json')) if os.path.exists(inp + '.syms.json') else {}
    assert 'stacked' not in allsy
    allsy['stacked'] = syms
    json.dump(allsy, open(outp + '.syms.json', 'w'), indent=1)
    open(outp + '.stacked.dis', 'w').write(dis)
    print('stacked: module %d B at %#x..%#x (max %#x), %d lines of disassembly, no FPU instruction; hooks MAIN refresh '
          '%#x (%#x -> st_ui), TOUCH_LIT (%#x -> st_touch), DbCli dispatcher (%#x -> st_disp)%s'
          % (len(blob), ST_BASE, end, ST_MAX, len(dis.splitlines()), ui_w, ui_prev, tw_prev, dp_prev,
             '; the input (ending %#x) extended with zeros to %#x' % (in_end, ST_MAX) if padded else ''))


if __name__ == '__main__':
    main()
