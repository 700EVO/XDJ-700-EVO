#!/usr/bin/env python3
"""build_cpudec.py: the route B engine's files through vfile.c on the main CPU.  See README.md.

usage: [CPUDEC_LOSSLESS=1] [CPUDEC_INSIDE=1] build_cpudec.py <route B app.bin> <out app.bin>

There is no stock-engine target: route B builds only (FLAC goes to the 700's DSP, src/lldsp).

Every route B build (make.sh): 24-bit WAV / AIFF files are handed to the engine as 16-bit ones (route B's DSP stops on
24-bit PCM, port8.py PCM16_END).  CPUDEC_LOSSLESS=1 (make.sh does not set it): also FLAC files, as 16-bit AIFFs decoded
on the SH-4 as it reads (libFLAC; ALAC is not decoded here and the engine refuses it, E-8305; vfile.c keeps that code
behind CD_ALAC, never defined), with the load-message and stream-switch
relabelling below; without it neither decoder is in the build and those two words stay the input's.
Refusals: a file this stage would make virtual (a FLAC in a lossless build, a 24-bit
WAV / AIFF on route B) is never handed on raw: with no free slot, no memory (also for libFLAC's first frame), no OS pool
or a vfs read error its fopen is undone and fails (errno -5), as the engine's own error path expects; so is a 24-bit
file route B's parser would stream raw but this does not convert, and a FLAC in a PCM-only build.  What that parser
rejects itself (format, > 2 channels, rate, 17..23 / 32 bit, AIF COMM / compression) passes: unplayable, as on the MK2.

1. compiles (lossless: libFLAC 1.4.3, the decoder subset in ../flacdsp/libFLAC) vfile.c,
   sh4glue.c, arena.c, ../flacdsp/libc.c, entry.S and sh4rt.S / sh4rt.c (the libgcc functions it calls) with sh-elf-gcc (SH-4, little endian; -m4-nofpu -mdiv=call-div1: no FPU / FPSCR instruction anywhere, checked)
   and links them at CD_BASE = the app image's end rounded up to 4 KB, or with CPUDEC_INSIDE=1 inside the image: after
   the safety net in the transplant's dead 700 DSP program area (compact layout: failsafe_end .. code_end, which must
   be zero; for an input whose RAM above the image is taken, e.g. the Combined build's LINK buffer);
2. appends that to the image (or writes it there) and points the engine's literal words for the seven vfs calls (VFS) at entry.S; lossless:
   also the deck poster's memcpy word (MSG_LIT, the transplant's msg_copy) at e_msgcp and the stream-open switch's
   head (TYPE_HEAD) at e_type.
Nothing else changes: the DSP program and its start-up are the input's (route B), checked by verify_cpudec.py.
Writes <out app.bin>, <out app.bin>.syms.json (the input's + 'cpudec'), <out app.bin>.cpudec.txt.
Toolchain: SH_TC, else tools/toolchain/sh-elf/bin, else sh-elf-gcc on PATH (GCC 14.2.0 for sh-elf)."""
import os, re, struct, subprocess, sys, json, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
FL = os.path.join(HERE, '..', 'flacdsp')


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
TC = find_tc('SH_TC', 'sh-elf', os.path.join(HERE, '..', '..', '..', '..', '..'))
CC, NM, OBJCOPY, OBJDUMP = (os.path.join(TC, 'sh-elf-' + t) for t in ('gcc', 'nm', 'objcopy', 'objdump'))
ARCH = ['-ml', '-m4-nofpu', '-mrenesas', '-mdiv=call-div1']   # the 700 keeps FPSCR.PR / SZ 0; this code never touches it
CFLAGS = ARCH + ['-O2', '-ffreestanding', '-fno-builtin', '-ffunction-sections', '-fdata-sections',
                 '-DHAVE_CONFIG_H', '-Wall', '-Wno-unused-function']
INC = ['-I' + d for d in (os.path.join(FL, 'shim'), os.path.join(FL, 'libFLAC/include'),
                          os.path.join(FL, 'libFLAC/src/include'), os.path.join(FL, 'libFLAC/src'), FL,
                          os.path.join(FL, 'alac'), HERE)]
LIBFLAC = ['bitmath', 'bitreader', 'cpu', 'crc', 'fixed', 'float', 'format', 'lpc', 'md5', 'memory', 'stream_decoder']
ALACDEC = ['ag_dec', 'dp_dec', 'matrix_dec', 'ALACBitUtilities', 'alac_decoder']     # ../flacdsp/alac (Apple, Apache-2.0)
LOSSLESS = os.environ.get('CPUDEC_LOSSLESS') == '1'
# CPUDEC_PASS_FLAC=1 (make.sh flac: the 8 Hot Cue Preload + FLAC variant, PCM only): a FLAC file passes raw
# (the engine's copied MK2 FLAC code parses it, the 700's DSP decodes it: src/lldsp) instead of being refused (nodec).
# Only with CPUDEC_LOSSLESS unset (the CPU decodes nothing then); unset = the input's bytes.
PASS_FLAC = os.environ.get('CPUDEC_PASS_FLAC') == '1'
assert not (PASS_FLAC and LOSSLESS), 'CPUDEC_PASS_FLAC=1 is for a PCM-only build (CPUDEC_LOSSLESS unset)'
INSIDE = os.environ.get('CPUDEC_INSIDE') == '1'

B = 0x08000000
# the 700's vfs as the engine calls it -> our entries (sh4glue.c has the signatures)
VFS = {0x08de4aa0: '_e_fopen', 0x08ddf992: '_e_fclose', 0x08ddfc96: '_e_fread', 0x08de00d6: '_e_fseek',
       0x08de0364: '_e_ftell', 0x08de0510: '_e_feof', 0x08de0e7a: '_e_flen'}
# the literal words of the route B engine that call them (scanned and checked against this list: a different engine
# copy must be looked at again before this stage is applied to it)
VFS_WORDS = {0x08de4aa0: [0x0801b5dc],
             0x08ddf992: [0x080166c8, 0x0801b5e4, 0x0801b864],
             0x08ddfc96: [0x080012b0, 0x0803d7ec, 0x08045d68],
             0x08de00d6: [0x080012a8, 0x0801b868, 0x08045d58, 0x0804a574, 0x0804a6d4, 0x0804a9ac, 0x0804ac94,
                          0x0804af64, 0x0804b24c],
             0x08de0364: [0x08001298, 0x08014664, 0x08015e4c, 0x08045d6c, 0x0804a570, 0x0804a6d8, 0x0804a9a8,
                          0x0804ac90, 0x0804af60, 0x0804b248],
             0x08de0510: [0x080012a4, 0x08045d74],
             0x08de0e7a: [0x08045d70]}
MSG_LIT = 0x08d2ecc8                   # the 700 deck poster's memcpy word (transplant: -> msg_copy)
# the engine's stream-open switch reads the request type from a record the deck fills (5 = FLAC): a 10-byte head over
# its first five instructions -> e_type (entry.S), which relabels 5 as 12 (AIFF) and returns to TYPE_HEAD + 10
TYPE_HEAD, TYPE_ORIG = 0x0801dd02, bytes.fromhex('5156fce22c62436e436c')
# an FPU instruction in compiler / assembler source: an f... mnemonic, or fpscr / fpul as an operand (the ELF says
# no-FPU SH-4, so objdump would show such opcodes as .word: the check runs on the assembly text instead)
FPU = re.compile(r'^\s+(f[a-z][a-z0-9./]*\s|\S+\s.*\bfp(scr|ul)\b)')


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(' '.join(cmd) + '\n' + r.stdout + r.stderr)
        raise SystemExit('build_cpudec: command failed')
    return r.stdout + r.stderr


def u32(d, a): return struct.unpack_from('<I', d, a - B)[0]


def p32(d, a, v): struct.pack_into('<I', d, a - B, v)


def literal_words(d, lo, hi, targets):
    """{target: [pool word addresses]} for words in [lo, hi) equal to a target that a mov.l @(disp,pc) loads"""
    loaded = set()
    for a in range(lo, hi - 1, 2):
        w = struct.unpack_from('<H', d, a - B)[0]
        if w >> 12 == 0xd:
            t = ((a + 4) & ~3) + 4 * (w & 0xff)
            if lo <= t < hi:
                loaded.add(t)
    out, stray = {t: [] for t in targets}, []
    for a in range(lo & ~3, hi, 4):
        v = u32(d, a)
        if v in targets:
            (out[v] if a in loaded else stray).append(a)
    return out, stray


def build(tmp, base, msg_copy, lossless=LOSSLESS, pass_flac=PASS_FLAC):
    objs = []
    cflags = CFLAGS + (['-DCD_LOSSLESS'] if lossless else []) + (['-DCD_PASS_FLAC'] if pass_flac else [])
    for f in (LIBFLAC if lossless else []):
        o = os.path.join(tmp, f + '.o')
        # GCC 14 makes these errors; here they are the int / long pointers (both 32 bits on SH) and the stdio file
        # API libFLAC keeps for init_file (never called; libc.c stubs it)
        run([CC] + cflags + ['-w', '-Wno-error=incompatible-pointer-types', '-Wno-error=implicit-function-declaration']
            + INC + ['-c', os.path.join(FL, 'libFLAC/src', f + '.c'), '-o', o])
        objs.append(o)
    for f in []:                                         # (ALACDEC: not built)
        o = os.path.join(tmp, 'alac_' + f + '.o')
        run([CC] + cflags + ['-w'] + INC + ['-c', os.path.join(FL, 'alac', f + '.c'), '-o', o])
        objs.append(o)
    for f in ('vfile.c', 'sh4glue.c', 'arena.c', 'entry.S', 'sh4rt.S', 'sh4rt.c', os.path.join(FL, 'libc.c')):
        o = os.path.join(tmp, os.path.basename(f) + '.o')
        run([CC] + cflags + INC + ['-c', os.path.join(HERE, f), '-o', o])
        objs.append(o)
    # no FPU instruction anywhere: the compiler's assembly for every C file (same flags) and the two .S files
    fpu = []
    srcs = [os.path.join(FL, 'libFLAC/src', f + '.c') for f in (LIBFLAC if lossless else [])] + [
        os.path.join(FL, 'alac', f + '.c') for f in []] + [
        os.path.join(HERE, f) for f in ('vfile.c', 'sh4glue.c', 'arena.c', 'sh4rt.c', os.path.join(FL, 'libc.c'))]
    for f in srcs:
        a = os.path.join(tmp, os.path.basename(f) + '.s')
        run([CC] + cflags + ['-w', '-Wno-error=incompatible-pointer-types', '-Wno-error=implicit-function-declaration']
            + INC + ['-S', f, '-o', a])
        fpu += ['%s: %s' % (os.path.basename(f), l.strip()) for l in open(a) if FPU.match(l)]
    for f in ('entry.S', 'sh4rt.S'):
        fpu += ['%s: %s' % (f, l.strip()) for l in open(os.path.join(HERE, f)) if FPU.match(l.split('/*')[0])]
    assert not fpu, 'FPU instructions in the decoder: %s' % fpu[:5]
    elf = os.path.join(tmp, 'cpudec.elf')                # no libgcc here: sh4rt.S / sh4rt.c have what is needed
    run([CC] + ARCH + ['-nostdlib', '-Wl,--gc-sections', '-T', os.path.join(HERE, 'cpudec.ld'),
                       '-Wl,--defsym=CD_BASE=%#x' % base, '-Wl,--defsym=_msg_copy=%#x' % msg_copy,
                       '-o', elf] + objs)
    syms = {}
    for l in run([NM, elf]).splitlines():
        p = l.split()
        if len(p) == 3:
            syms[p[2]] = int(p[0], 16)
    dis = run([OBJDUMP, '-d', elf])
    binf = os.path.join(tmp, 'cpudec.bin')
    run([OBJCOPY, '-O', 'binary', elf, binf])
    blob = open(binf, 'rb').read()
    assert syms['_cd_end'] - base >= len(blob)
    blob += bytes(syms['_cd_end'] - base - len(blob))
    return blob, syms, len(dis.splitlines())


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = bytearray(open(src, 'rb').read())
    sy = json.load(open(src + '.syms.json'))
    rep = []
    end = B + len(d)
    assert sy.get('end', end) == end, 'syms end %#x != image end %#x' % (sy.get('end'), end)
    lo, hi = sy['code_base'], sy['code_end']
    words, stray = literal_words(d, lo, hi, set(VFS))
    assert not stray, 'vfs addresses as data in the engine: %s' % [hex(a) for a in stray]
    for t, ws in VFS_WORDS.items():
        assert sorted(words[t]) == sorted(ws), 'engine calls of %#x: %s, expected %s' % (
            t, [hex(a) for a in words[t]], [hex(a) for a in ws])
    msg_copy = sy['labels']['msg_copy']
    assert u32(d, MSG_LIT) == msg_copy, 'the deck poster word %#x is not msg_copy' % MSG_LIT
    if INSIDE:
        assert sy.get('layout') == 'compact' and sy.get('failsafe_end'), 'CPUDEC_INSIDE needs the compact layout + failsafe'
        base, limit = (sy['failsafe_end'] + 0xff) & ~0xff, sy['code_end']
    else:
        base = (end + 0xfff) & ~0xfff
    with tempfile.TemporaryDirectory() as tmp:
        blob, cs, nins = build(tmp, base, msg_copy)
    if INSIDE:
        assert base + len(blob) <= limit, 'cpudec %#x..%#x does not fit below %#x' % (base, base + len(blob), limit)
        assert not any(d[base - B:base - B + len(blob)]), 'cpudec area %#x..%#x is not zero' % (base, base + len(blob))
        d[base - B:base - B + len(blob)] = blob
    else:
        d += bytes(base - end) + blob
    for t, ws in VFS_WORDS.items():
        for a in ws:
            p32(d, a, cs[VFS[t]])
    assert bytes(d[TYPE_HEAD - B:TYPE_HEAD - B + 10]) == TYPE_ORIG, 'stream-open switch head differs'
    if LOSSLESS:
        p32(d, MSG_LIT, cs['_e_msgcp'])
        d[TYPE_HEAD - B:TYPE_HEAD - B + 10] = struct.pack('<HHHI', 0xd201, 0x422b, 0x0009, cs['_e_type'])
    open(dst, 'wb').write(d)
    keep = ('_e_type', '_e_fopen', '_e_fclose', '_e_fread', '_e_fseek', '_e_ftell', '_e_feof', '_e_flen', '_e_msgcp', '_run_on',
            '_c_fopen', '_c_fread', '_c_msgcp', '_vf_st', '_cd_stat', '_arena_peak', '_arena_used', '_cd_end',
            '_malloc', '_free', '_vf_alac_load')   # the ALAC-load flag (verify_cpudec)
    info = {'base': base, 'end': base + len(blob), 'syms': {k[1:]: cs[k] for k in keep if k in cs},
            'vfs_words': {'%#x' % t: ws for t, ws in VFS_WORDS.items()}, 'msg_lit': MSG_LIT, 'msg_copy': msg_copy,
            'type_head': TYPE_HEAD, 'lossless': LOSSLESS, 'inside': INSIDE, **({'pass_flac': True} if PASS_FLAC else {})}
    sy2 = dict(sy)
    sy2['end'] = B + len(d)
    sy2['cpudec'] = info
    json.dump(sy2, open(dst + '.syms.json', 'w'))
    rep.append('cpudec: %d bytes at %#x..%#x%s (%d lines of disassembly; no FPU instruction in its assembly); image end %#x -> %#x'
               % (len(blob), base, base + len(blob), ' (inside: the dead code area after the safety net, up to %#x)' % limit
                  if INSIDE else '', nins, end, B + len(d)))
    rep.append('engine vfs words: ' + ', '.join('%s x%d' % (VFS[t][3:], len(ws)) for t, ws in VFS_WORDS.items()))
    if LOSSLESS:
        rep.append('FLAC + 24-bit PCM (no ALAC); deck poster word %#x: msg_copy %#x -> e_msgcp %#x; stream-open switch head '
                   '%#x -> e_type %#x' % (MSG_LIT, msg_copy, cs['_e_msgcp'], TYPE_HEAD, cs['_e_type']))
    else:
        rep.append('24-bit PCM only (no decoders; the deck poster word and the stream-open switch stay the input\'s)')
    open(dst + '.cpudec.txt', 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))


if __name__ == '__main__':
    main()
