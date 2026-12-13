#!/usr/bin/env python3
"""build_lldsp.py - FLAC / ALAC on the XDJ-700's own DSP, the XDJ-1000MK2's way.  See README.md.

usage: build_lldsp.py module <out dir>                -> <out dir>/lld_module.bin (+ .elf / .map / .dis / .syms.json)
       build_lldsp.py stage <in app.bin> <out app.bin> stage 25 of the flac variant

The MK2's engine decodes FLAC / ALAC inside its DSP stream pipeline; the main CPU parses the file and feeds the
compressed stream (MK2CORE_FLAC / MK2CORE_ALAC in src/mk2core).  The 700's DSP program gets the same through hooks
(hooks.c) and a module, with the backspin-dj decoder in design B (frame.c):
module: module.c, flacdec.c, alacdec.c, frame.c, lld_core.c, libc.c, stack.S + lib/ (GCC tic6x C674x: the library
        FLAC -O2 / ALAC -O3, the rest -O2 -Wall -Wextra; -msdata=none, no B14 anywhere: checked on the disassembly),
        linked at 0xc1f40000 (module.ld); header: size (32-aligned) and CRC-32 of [16, size).
stage:  1. hooks.c into the DDR program's 0xff gap at 0xc005ae00 (after Key Shift's code, which ends at or below
           0xc005ad68; the gap ends 0xc005f000);
        2. the 13 engine calls (SITES) retargeted to the hooks: each a 32-bit `b .S1` / `callp .S2` (21-bit
           displacement), the original target checked before, re-decoded after (xdjtools c6x), not a compact slot;
        3. the module appended to the app (32-aligned) and `ll_up` after it: the 700's DSP uploader (0x08c3777c) calls
           the DDR size getter 0x08d78abe through the literal 0x08c37910 at the start of its state 3 (the DSP's start-up
           has run, it waits for the first program chunk); that literal -> ll_up, which writes the module to DSP SDRAM
           0xc1f40000 with the uploader's own block writer 0x08c3741a(src, DSP address, bytes) and continues into the
           getter.  No uploader instruction changes; dsp_up's clear (transplant.py L_dhi)
           extends over the module and ll_up (they are needed only during the upload).
        Checked: only the gap bytes, the 13 site words, the literal, L_dhi and the appended tail differ from the input.
        No DSP bootstrap / start-up / EMIF / SDRAM / PLL / MAR / cache byte changes; nothing runs at DSP start-up (the
        hooks check the module - magic, API, size, CRC-32 - at the first FLAC / ALAC request).
Toolchain: C6X_TC, else tools/toolchain/tic6x-elf/bin, else tic6x-elf-gcc on PATH (binutils 2.42 + GCC 13.3.0 for
tic6x-elf)."""
import hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'lib')
FM = os.path.abspath(os.path.join(HERE, '..', '..', '..'))          # Firmware Mods/XDJ-700
sys.path.insert(0, os.path.join(FM, 'lib'))
sys.path.insert(0, os.path.join(HERE, '..', 'mk2core'))
from xdjtools import c6x                                              # noqa: E402  (read-only use of the shared tool)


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


# the tic6x-elf toolchain: $C6X_TC, else <source root>/tools/toolchain/tic6x-elf/bin, else tic6x-elf-gcc on PATH
TC = find_tc('C6X_TC', 'tic6x-elf', os.path.join(HERE, '..', '..', '..', '..', '..'))
C6 = os.path.join(TC, 'tic6x-elf-')
B = 0x08000000
LLDM_BASE, LLDM_LIMIT, LLDM_MAGIC, LLDM_API = 0xc1f40000, 0xc2000000, 0x314d4c4c, 3
DSP = 0xc0000000
DDR_LEN = 0x5f4c0
GAP = (0xc005a480, 0xc005f000)          # the DDR program's 0xff gap; Key Shift's code from its start
KS_END = 0xc005ad68                     # the end of the room kept for Key Shift's code (build_keyshift_dsp.py: from
                                        # 0xc005a480, ending at or below this)
HK_AT = 0xc005ae00
PROBE_SITE, PROBE_WORD = 0xc004c914, 0x0ffb9490      # a branch that stays the stock 'b .S1 0xc004a5a4'
# (call site, original target, hook)
SITES = [(0xc004a5d4, 0xc00484d0, 'hk_recv'),         # request receive (c004a5a4)
         (0xc004b660, 0xc004ae60, 'hk_aac_open'),     # codec select (end of c004b404): AAC open
         (0xc004b628, 0xc0031ff0, 'hk_aac_delete'),   #   AAC delete (AAC path)
         (0xc004b698, 0xc0031ff0, 'hk_aac_delete'),   #   AAC delete (MP3 path)
         (0xc004af34, 0xc0032060, 'hk_aac_info'),     # AAC wrapper c004af14
         (0xc004b168, 0xc0032060, 'hk_aac_info'),
         (0xc004b1e0, 0xc0032060, 'hk_aac_info'),
         (0xc004b28c, 0xc0032060, 'hk_aac_info'),
         (0xc004b150, 0xc0031fa8, 'hk_aac_feed'),
         (0xc004b258, 0xc0031fa8, 'hk_aac_feed'),
         (0xc004b1a8, 0xc0032004, 'hk_aac_decode'),
         (0xc004a06c, 0xc003c8e0, 'hk_lookup'),       # seek lookup (stream set-up c0049c94)
         (0xc0048eb4, 0xc003c8e0, 'hk_lookup')]       #   (c0048c10)
# the SH-4 side of the upload (stock 700 code, unchanged)
UPLOADER = (0x08c3777c, 0x08c378f2)
LIT, LIT_VAL, LIT_USER = 0x08c37910, 0x08d78abe, 0x08c37828      # mov.l @(0x8c37910),r5 ; ... jsr @r5
HPI_WRITE = 0x08c3741a
DEFS = ['-DLOSSLESS_FLAC_MAX_BLOCK_SIZE=4608u', '-DLOSSLESS_FLAC_MAX_FRAME_BYTES=65536u',
        '-DLOSSLESS_FLAC_MAX_PARTITION_ORDER=12u', '-DLOSSLESS_ALAC_MAX_FRAME_LENGTH=4608u',
        '-DLOSSLESS_ALAC_MAX_PACKET_BYTES=65536u']
CFLAGS = ['-march=c674x', '-std=c11', '-ffreestanding', '-fno-builtin', '-fno-tree-loop-distribute-patterns',
          '-msdata=none', '-ffunction-sections', '-fdata-sections', '-I' + LIB, '-I' + HERE] + DEFS
OWN = ('module.c', 'flacdec.c', 'alacdec.c', 'frame.c', 'lld_core.c', 'libc.c')


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit('build_lldsp: FAILED %s\n%s%s' % (' '.join(cmd), r.stdout, r.stderr))
    return r.stdout + r.stderr


def nm(elf):
    syms = {}
    for line in run([C6 + 'nm', '-n', elf]).splitlines():
        p = line.split()
        if len(p) == 3:
            syms[p[2]] = int(p[0], 16)
    return syms


def no_b14(dis, what):
    bad = [l for l in dis.splitlines() if '\t' in l and re.search(r'\bb14\b', l.split('\t')[-1].split('<')[0])]
    assert not bad, '%s uses B14 (the 700 program\'s data page): %s' % (what, bad[:3])


def build_module(out):
    """-> (image bytes, syms); writes lld_module.bin / .elf / .map / .dis / .syms.json into out"""
    os.makedirs(out, exist_ok=True)
    o = lambda n: os.path.join(out, n)
    gcc = C6 + 'gcc'
    run([gcc] + CFLAGS + ['-O2', '-c', os.path.join(LIB, 'lossless_flac.c'), '-o', o('lossless_flac.o')])
    run([gcc] + CFLAGS + ['-O3', '-c', os.path.join(LIB, 'lossless_alac.c'), '-o', o('lossless_alac.o')])
    objs = []
    for f in OWN:
        w = run([gcc] + CFLAGS + ['-O2', '-Wall', '-Wextra', '-c', os.path.join(HERE, f), '-o', o(f[:-2] + '.o')])
        assert 'warning' not in w, w
        objs.append(o(f[:-2] + '.o'))
    run([gcc, '-march=c674x', '-c', os.path.join(HERE, 'stack.S'), '-o', o('stack.o')])
    libgcc = run([gcc, '-march=c674x', '-print-libgcc-file-name']).strip()
    elf = o('lld_module.elf')
    run([gcc, '-march=c674x', '-nostdlib', '-T', os.path.join(HERE, 'module.ld'), '-Wl,--gc-sections',
         '-Wl,--no-warn-rwx-segments', '-Wl,-Map,' + o('lld_module.map'), '-o', elf] + objs +
        [o('stack.o'), o('lossless_flac.o'), o('lossless_alac.o'), libgcc])
    dis = run([C6 + 'objdump', '-d', elf])
    open(o('lld_module.dis'), 'w').write(dis)
    no_b14(dis, 'the module')
    s = nm(elf)
    run([C6 + 'objcopy', '-O', 'binary', '-j', '.header', '-j', '.text', '-j', '.rodata', '-j', '.data',
         '-j', '.lconst', elf, o('lld_module.raw')])
    img = bytearray(open(o('lld_module.raw'), 'rb').read())
    size = s['__image_end'] - LLDM_BASE
    assert s['lldm_hdr'] == LLDM_BASE and size % 32 == 0
    img += bytes(size - len(img))                       # (the ALIGN(32) after .lconst)
    assert len(img) == size, 'module binary %#x, image end says %#x' % (len(img), size)
    assert s['__lconst_load'] - LLDM_BASE + (s['__lconst_end'] - s['__lconst_start']) <= size
    assert s['__lconst_start'] == 0x11835e00 and s['__lconst_end'] <= 0x11836800
    assert LLDM_BASE + size <= s['__bss_start'] <= s['__bss_end'] <= s['__stack_lo'] < s['__stack_hi'] <= LLDM_LIMIT
    magic, _, _, api, bss0, bss1 = struct.unpack_from('<6I', img, 0)
    assert (magic, api, bss0, bss1) == (LLDM_MAGIC, LLDM_API, s['__bss_start'], s['__bss_end'])
    struct.pack_into('<I', img, 4, size)
    crc = zlib.crc32(bytes(img[16:])) & 0xffffffff
    struct.pack_into('<I', img, 8, crc)
    open(o('lld_module.bin'), 'wb').write(img)
    info = {'base': LLDM_BASE, 'size': size, 'crc': crc, 'bss': [s['__bss_start'], s['__bss_end']],
            'stack': [s['__stack_lo'], s['__stack_hi']], 'lconst': [s['__lconst_start'], s['__lconst_end']],
            'sha256': hashlib.sha256(img).hexdigest(), 'lld_stats': s.get('lld_stats')}
    json.dump(info, open(o('lld_module.bin.syms.json'), 'w'), indent=1)
    return bytes(img), s


def build_hooks(out):
    o = lambda n: os.path.join(out, n)
    gcc = C6 + 'gcc'
    w = run([gcc] + CFLAGS + ['-O2', '-Wall', '-Wextra', '-c', os.path.join(HERE, 'hooks.c'), '-o', o('hooks.o')])
    assert 'warning' not in w, w
    libgcc = run([gcc, '-march=c674x', '-print-libgcc-file-name']).strip()
    run([gcc, '-march=c674x', '-nostdlib', '-T', os.path.join(HERE, 'hooks.ld'), '-Wl,--gc-sections',
         '-Wl,--no-warn-rwx-segments', '-o', o('hooks.elf'), o('hooks.o'), libgcc])
    dis = run([C6 + 'objdump', '-d', o('hooks.elf')])
    open(o('hooks.dis'), 'w').write(dis)
    no_b14(dis, 'the hooks')
    s = nm(o('hooks.elf'))
    run([C6 + 'objcopy', '-O', 'binary', '-j', '.text', '-j', '.data', o('hooks.elf'), o('hooks.bin')])
    hk = open(o('hooks.bin'), 'rb').read()
    assert s['__hooks_end'] - HK_AT == len(hk) and HK_AT + len(hk) <= GAP[1], (hex(s['__hooks_end']), len(hk))
    assert all(HK_AT <= s[h] < HK_AT + len(hk) for _, _, h in SITES)
    return hk, s


def site_word(w, target, site):
    """the branch word at site retargeted (21-bit displacement in words from the site's fetch packet)"""
    fp = site & ~31
    disp = (target - fp) >> 2
    assert -(1 << 20) <= disp < (1 << 20) and target & 3 == 0
    return (w & ~(0x1fffff << 7)) | ((disp & 0x1fffff) << 7)


def ddr_blob_of(syms):
    d = syms.get('DSP', {})
    if 'DDR_BLOB' in d:
        v = d['DDR_BLOB']
        return int(v, 16) if isinstance(v, str) else v
    return syms['dsp_base'] + 0xd770


def retarget(blob, hs):
    """the 13 sites in a c6x.Blob -> report lines; asserts before / after"""
    dis = c6x.Dis(blob)
    before = dis.decode([s for s, _, _ in SITES])
    words = {}
    for site, orig, hook in SITES:
        t = before[site]
        m = re.search(r'\b(b \.S1|callp \.S2) (0x[0-9a-f]+)', t)
        assert m and int(m.group(2), 16) == orig, 'site %#x: %r (want a call of %#x)' % (site, t, orig)
        fp = site & ~31
        h = blob.word(fp + 28)
        assert not ((h >> 28) == 0xe and (h >> (21 + (site - fp) // 4)) & 1), 'site %#x is a compact slot' % site
        w = blob.word(site)
        words[site] = (w, site_word(w, hs[hook], site))
    for site, (w, nw) in words.items():
        blob.set_word(site, nw)
    after = c6x.Dis(blob).decode([s for s, _, _ in SITES])
    rep = []
    for site, orig, hook in SITES:
        want = before[site].replace('%#010x' % orig, '%#010x' % hs[hook])
        assert after[site] == want, 'site %#x re-decodes as %r, want %r' % (site, after[site], want)
        rep.append('  %#x: %-30s -> %s (%s)' % (site, before[site], after[site], hook))
    return rep, words


def up_source(mod_at, mod_len):
    """ll_up: write the module through the uploader's block writer, then the DDR size getter (the literal's old value)"""
    return ['ll_up:', 'sts.l pr,@-r15',
            'mov.l L_src,r4', 'mov.l L_dst,r5', 'mov.l L_len,r6', 'mov.l L_hpiw,r0', 'jsr @r0', 'nop',
            'lds.l @r15+,pr', 'mov.l L_orig,r0', 'jmp @r0', 'nop',
            '.align 4', 'L_src:', '.long %#x' % (0xa0000000 | (mod_at & 0x1fffffff)), 'L_dst:', '.long %#x' % LLDM_BASE,
            'L_len:', '.long %#x' % mod_len, 'L_hpiw:', '.long %#x' % HPI_WRITE, 'L_orig:', '.long %#x' % LIT_VAL]


def assemble_up(at, mod_at, mod_len):
    from sh4asm import Asm
    asm = Asm(at)
    for l in up_source(mod_at, mod_len):
        asm.src(l)
    return asm.assemble(), asm.labels


def stage(src, dst):
    app = bytearray(open(src, 'rb').read())
    base = bytes(app)
    sy = json.load(open(src + '.syms.json'))
    ddr = ddr_blob_of(sy)
    assert struct.unpack_from('<I', app, ddr - 0x10 - B + 4)[0] == 0x8000, 'DSP DDR header at %#x' % (ddr - 0x10)
    u16 = lambda a: struct.unpack_from('<H', app, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', app, a - B)[0]
    with tempfile.TemporaryDirectory() as tmp:
        img, ms = build_module(os.path.join(tmp, 'm'))
        hk, hs = build_hooks(tmp)
    # 1 + 2: the DSP program
    blob = c6x.Blob(bytes(app[ddr - B:ddr - B + DDR_LEN]), DSP)
    g0 = HK_AT - DSP
    assert blob.d[KS_END - DSP:GAP[1] - DSP] == b'\xff' * (GAP[1] - KS_END), 'the gap after Key Shift (%#x) is not free' % KS_END
    assert blob.d[GAP[0] - DSP:GAP[0] - DSP + 4] != b'\xff' * 4, 'no Key Shift code at %#x' % GAP[0]
    assert blob.word(PROBE_SITE) == PROBE_WORD, 'the word at %#x is not the stock branch' % PROBE_SITE
    d = bytearray(blob.d)
    d[g0:g0 + len(hk)] = hk
    blob2 = c6x.Blob(bytes(d), DSP)
    rep_sites, words = retarget(blob2, hs)
    nd = bytes(blob2.d)
    site_bytes = {s - DSP + i for s in words for i in range(4)}
    diff = [i for i in range(DDR_LEN) if nd[i] != blob.d[i]]
    assert all(g0 <= i < g0 + len(hk) or i in site_bytes for i in diff), 'unexpected DSP byte changes'
    app[ddr - B:ddr - B + DDR_LEN] = nd
    # 3: the module + ll_up, the uploader literal, dsp_up's clear
    assert u32(LIT) == LIT_VAL, 'uploader literal %#x is %#x' % (LIT, u32(LIT))
    users = [a for a in range(UPLOADER[0], UPLOADER[1], 2)
             if (u16(a) & 0xf000) == 0xd000 and ((a & ~3) + 4 + (u16(a) & 0xff) * 4) == LIT]
    assert users == [LIT_USER] and u16(LIT_USER) == 0xd539 and u16(0x08c3782c) == 0x450b, 'state 3 entry changed'
    end0 = B + len(app)
    mod_at = (end0 + 31) & ~31
    app += bytes(mod_at - end0) + img
    up_at = B + len(app)
    code, labels = assemble_up(up_at, mod_at, len(img))
    app += code
    up_end = (B + len(app) + 3) & ~3
    app += bytes(up_end - B - len(app))
    struct.pack_into('<I', app, LIT - B, labels['ll_up'])
    dhi = int(sy['labels']['L_dhi'], 16) if isinstance(sy['labels']['L_dhi'], str) else sy['labels']['L_dhi']
    old = u32(dhi)
    assert old == 0xa0000000 | end0 or old == 0xa0000000 | ((end0 + 3) & ~3), 'L_dhi %#x: %#x, the image ends %#x' % (dhi, old, end0)
    struct.pack_into('<I', app, dhi - B, 0xa0000000 | up_end)
    ch = [i for i in range(len(base)) if app[i] != base[i]]
    allowed = [(ddr + g0 - B, ddr + g0 + len(hk) - B), (LIT - B, LIT - B + 4), (dhi - B, dhi - B + 4)] + \
        [(ddr + s - DSP - B, ddr + s - DSP - B + 4) for s in words]
    assert all(any(lo <= i < hi for lo, hi in allowed) for i in ch), 'app change outside the expected places'
    open(dst, 'wb').write(app)
    sy2 = dict(sy)
    sy2['lldsp'] = {'hooks': HK_AT, 'hooks_len': len(hk), 'hooks_syms': {k: v for k, v in hs.items() if k.startswith(('hk_', 'orig_', '__hooks'))},
                    'sites': {'%#x' % s: [w, nw] for s, (w, nw) in words.items()}, 'ddr_blob': ddr,
                    'module_at': mod_at, 'module_len': len(img), 'module_crc': struct.unpack_from('<I', img, 8)[0],
                    'module_bss': [ms['__bss_start'], ms['__bss_end']], 'module_stack': [ms['__stack_lo'], ms['__stack_hi']],
                    'll_up': labels['ll_up'], 'up_end': up_end, 'lit': LIT, 'lit_val': LIT_VAL, 'dhi': dhi,
                    'dhi_old': old, 'image_end_before': end0, 'lld_stats': ms.get('lld_stats')}
    sy2['end'] = B + len(app)
    json.dump(sy2, open(dst + '.syms.json', 'w'))
    rep = ['stage 25 lossless DSP pipeline: hooks %d B at %#x (gap %#x..%#x after Key Shift\'s end %#x), %d sites retargeted'
           % (len(hk), HK_AT, KS_END, GAP[1], KS_END, len(SITES))] + rep_sites + [
        '  module %d B (CRC-32 %08x) at %#x in the image -> DSP %#x; ll_up %#x (literal %#x); dsp_up clears to %#x (was %#x)'
        % (len(img), struct.unpack_from('<I', img, 8)[0], mod_at, LLDM_BASE, labels['ll_up'], LIT, up_end, old & 0x1fffffff),
        '  module .bss %#x..%#x, stack %#x..%#x; app bytes changed in place: %d; image end %#x -> %#x'
        % (ms['__bss_start'], ms['__bss_end'], ms['__stack_lo'], ms['__stack_hi'], len(ch), end0, B + len(app))]
    open(dst + '.lldsp.txt', 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == 'module':
        img, s = build_module(sys.argv[2])
        print('lld module: %d B at %#x..%#x, .bss %#x..%#x, stack %#x..%#x, constants -> L2 %#x..%#x' % (
            len(img), LLDM_BASE, LLDM_BASE + len(img), s['__bss_start'], s['__bss_end'], s['__stack_lo'],
            s['__stack_hi'], s['__lconst_start'], s['__lconst_end']))
    elif len(sys.argv) == 4 and sys.argv[1] == 'stage':
        stage(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
