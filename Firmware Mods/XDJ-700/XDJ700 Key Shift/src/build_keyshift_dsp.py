"""build_keyshift_dsp.py <in app.bin> <out app.bin> [<stage 1 syms.json> [<8 Hot Cue Preload syms.json> --stock <stock app>]]

KEY SHIFT, stage 2: the pitch shift itself, on top of the stage 1 app (build_keyshift.py's output and its syms).
Two targets:
* the 700-engine builds (Combined full / no8hc / flac): the input is the stage 1 app itself;
* the 8 Hot Cue Preload builds (Combined dsp / dspcpu, route B; 4th argument = that build's syms): the input is the
  finished route B app (stage 1 inside it). Its DSP program is port8's - the 700's own, slot tables enlarged to 9 -
  identical to stock in everything this stage touches (the master tempo path, the gap, the L2 padding; checked below),
  placed at the build's `dsp_base` (L2 header there, DDR program at +0xd770) and uploaded from there. The deck block
  writer is the XDJ-1000MK2 engine's twin of the 700's (copied by transplant.py, same code, its own lock); ks_blk goes
  into the zero run after stage 1's area (the image end is the DSP program, cleared after the upload: never append).
The writer, its lock, semaphore and release are read from the writer's code (both targets), not assumed.

DSP (the 700's own program inside the app, DDR 0xc0000000 = app 0x0800e770; src/dsp/ks_dsp.c explains the method):
* src/dsp/ks_dsp.c + ks_thunk.S (tic6x-elf-gcc, C674x, no small data / B14) linked into the program's 0xff gap
  0xc005a480..0xc005f000;
* 0xc0008d64  `b .S1 0xc001cbf4` (the block puller)          -> `b .S1 ks_pull`
* 0xc0008728  `b .S1 0xc001cbf4` (its other caller)          -> `b .S1 ks_pull`
* 0xc001cc34  `ldw .D2T2 *+b14(316),b6` (SPEED at hop start) -> `callp .S2 ks_speed_thunk,b3`
* 0xc001cd40 / 0xc001cd98 and 0xc001ce34 / 0xc001ce48: the puller's two staging buffer addresses (mvk / mvkh
  0x1182ad70) -> RS 0x11804d80;
every site is checked before and re-decoded after (lib/bin/c6xdis_raw, the emulator's decoder).
Run-time data in the 0xff padding at the end of the program's L2 image (0x11804d80..0x11804f00, app 0x08003ff0..; the
stack's fill starts at 0x11804f00): RS (40 frames), KS_WORD 0x11804ec0, the state 0x11804ec8..0x11804ef8.

MAIN: the deck block writer (0x08bf3720, its one call through the literal 0x08bef2a4; it writes the DSP's deck words
0x11837bc0..0x11837bdc about 330 times a second under the host-port semaphore) -> ks_blk: the 8 words copied to its own
buffer, word 0 (SPEED, the tempo setting) kept in VARS2 + 12 for the title; with a shift and MASTER TEMPO off (word 1
bit 30 clear) the copy gets bit 30 set (the DSP then runs exactly as with MASTER TEMPO on) and KS_WORD bit 8 ("forced":
the DSP's ratio becomes 2^(n/12) x speed - the CDJ-3000 behaviour); the stock writer with the copy; then,
when the word changed, KS_WORD = 'KS' << 16 | forced << 8 | (shift & 0xff) under the same semaphore (FUN_08bf2a48 takes
it, FUN_08e04aa0 gives it back, as the stock writer does). The last word sent (VARS2 + 8) starts as the shift-0 word: no
host-port write before the first shift (the L2 image is the DSP's boot loader until it runs).
"""
import os, re, sys, json, struct, subprocess, tempfile, hashlib, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('C6XDIS', os.path.join(HERE, '..', '..', 'lib', 'bin', 'c6xdis_raw'))   # (lib/bin, built from source)
import c6x
from sh4asm import Asm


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
TC = find_tc('C6X_TC', 'tic6x-elf', os.path.join(HERE, '..', '..', '..', '..'))
CC, OBJCOPY, NM, OBJDUMP = (os.path.join(TC, 'tic6x-elf-' + t) for t in ('gcc', 'objcopy', 'nm', 'objdump'))
CFLAGS = ['-march=c674x', '-O2', '-msdata=none', '-ffreestanding', '-fno-builtin', '-ffunction-sections',
          '-fdata-sections', '-Wall', '-Wextra', '-Wno-unused-parameter']

B = 0x08000000
DDR_HDR, DDR_BLOB, DDR_LEN = 0x0800e760, 0x0800e770, 0x5f4c0     # the DSP DDR program inside the app
DSP = 0xc0000000
GAP = (0xc005a480, 0xc005f000)
L2_HDR, L2_BLOB, L2_LOAD = 0x08001000, 0x08001010, 0x11801da0   # the program's L2 image (uploaded by MAIN)
L2PAD = (0x11804d80, 0x11804f00)                                 # its 0xff padding (the stack fill follows)
RS, KS_WORD, ST, ST_END = 0x11804d80, 0x11804ec0, 0x11804ec8, 0x11804efc

PULL_CALL, PULLER = 0xc0008d64, 0xc001cbf4
# The puller's other call, in the second master tempo routine (0xc0008524; PULL_CALL is in 0xc00088f4). Both routines
# run the same puller, and the staging addresses below send it to RS for both, so both calls must go through ks_pull:
# a call that bypasses it leaves RS unfilled and the stretcher reads the same 16 stale frames every block (a 2.76 kHz
# tone, e.g. while the deck is paused with MASTER TEMPO or a shift on).
PULL_CALL_B = 0xc0008728
PULL_CALLS = (PULL_CALL, PULL_CALL_B)
SPEED_LD, CALLP_TPL = 0xc001cc34, 0xc001cc30
STAGE = 0x1182ad70
STAGE_SITES = [(0xc001cd40, 0xc001cd98, 'a6'), (0xc001ce34, 0xc001ce48, 'a3')]

BLK_PREV_700 = 0x08bf3720                                        # the 700's deck block writer
BLK_PREV_MK2 = 0x0931b392                                        # its XDJ-1000MK2 twin (MK2 address; route B copies it)
HPI_REL = 0x08e04aa0                                             # the OS semaphore release (both engines call it)
HPIA, HPID = 0xb8040000, 0xb80c0000
FPMASK = 0xffe7ffff
WORD0 = 0x4b530000                                               # 'KS' << 16 | shift 0
FORCED = 0x100                                                   # KS_WORD bit 8: MASTER TEMPO really off
MT_BIT = 0x40000000                                              # deck block word 1: MASTER TEMPO on
V2_SPEED = 12                                                    # VARS2 + 12: the last SPEED (word 0) for the title
DDR_OFF = DDR_HDR - L2_HDR                                       # 0xd760: the DDR program's header after the L2 header
# the writer's code (0x08bf3720.., 0x80 bytes) and its lock's head (0x08bf2a48.., 0x2c bytes) as halfwords; a pc-relative
# load's displacement byte and the bsr's displacement are masked (the twin's pools sit elsewhere)
WRITER = ('2fe6 4f22 b990 6e43 e5b8 d673 4518 e4b8 7504 4528 6163 4418 6263 7120 2512 740c 6163 4428 67e2 7124 2472 '
          '7238 2512 6163 7128 57e1 2472 2512 6163 712c 57e2 2472 2512 6163 7130 57e3 2472 2512 6163 7134 57e4 763c '
          '2472 2512 57e5 2472 2522 52e6 2422 2562 e600 55e7 2452 046a de5c d55b 24e9 446a 1565 d65b 460b 5452')
LOCK = '2fc6 2fe6 4f22 dcb9 e5ff d1b9 deb5 410b 54c2 066a 2008 26e9 8d11 466a e700 2f76'


def match_code(app, a, pattern, what):
    for i, h in enumerate(pattern.split()):
        want = int(h, 16)
        got = struct.unpack_from('<H', app, a + 2 * i - B)[0]
        if want >> 12 == 0xb:                                    # bsr: the displacement differs
            ok = got >> 12 == 0xb
        elif want >> 12 == 0xd:                                  # mov.l @(disp,pc): the register must agree
            ok = got & 0xff00 == want & 0xff00
        else:
            ok = got == want
        assert ok, '%s %#x + %#x: %04x, want %04x' % (what, a, 2 * i, got, want)


def pool(app, a):
    op = struct.unpack_from('<H', app, a - B)[0]
    assert op >> 12 == 0xd, 'no pc-relative load at %#x' % a
    return struct.unpack_from('<I', app, (a & ~3) + 4 + (op & 0xff) * 4 - B)[0]


def writer_target(app, prev):
    """the deck block writer at prev: its one caller's literal and call, its lock, semaphore and release"""
    match_code(app, prev, WRITER, 'deck block writer')
    op = struct.unpack_from('<H', app, prev + 4 - B)[0]
    d = op & 0xfff
    acq = prev + 8 + 2 * (d - 0x1000 if d & 0x800 else d)
    match_code(app, acq, LOCK, 'host-port lock')
    sem, rel = pool(app, prev + 0x6e), pool(app, prev + 0x76)
    assert pool(app, acq + 6) == sem, 'the lock takes another semaphore (%#x, %#x)' % (pool(app, acq + 6), sem)
    assert rel == HPI_REL, 'release %#x' % rel
    assert pool(app, prev + 0xa) == 0x11837ba0, 'the deck words base'
    lits = [B + o for o in range(0, len(app) - 3, 4) if struct.unpack_from('<I', app, o)[0] == prev]
    assert len(lits) == 1, 'literals pointing at the writer: %s' % [hex(x) for x in lits]
    lit = lits[0]
    calls = []
    for a in range(lit - 1020, lit, 2):
        op = struct.unpack_from('<H', app, a - B)[0]
        if op >> 12 == 0xd and (a & ~3) + 4 + (op & 0xff) * 4 == lit:
            calls.append(a)
    assert len(calls) == 1, 'loads of the writer literal: %s' % [hex(x) for x in calls]
    reg = (struct.unpack_from('<H', app, calls[0] - B)[0] >> 8) & 0xf
    assert any(struct.unpack_from('<H', app, calls[0] + k - B)[0] == 0x400b | reg << 8 for k in range(2, 12, 2)), \
        'no jsr @r%d after the load at %#x' % (reg, calls[0])
    return dict(BLK_LIT=lit, BLK_CALL=calls[0], BLK_PREV=prev, HPI_ACQ=acq, HPI_SEM=sem, HPI_REL=rel)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit('failed: %s\n%s%s' % (' '.join(cmd), r.stdout, r.stderr))
    return r.stdout + r.stderr


def build_dsp(tmp):
    d = os.path.join(HERE, 'dsp')
    o1, o2, elf = (os.path.join(tmp, n) for n in ('ks_dsp.o', 'ks_thunk.o', 'ks.elf'))
    out = run([CC] + CFLAGS + ['-c', os.path.join(d, 'ks_dsp.c'), '-o', o1])
    assert 'warning' not in out, out
    run([CC, '-march=c674x', '-c', os.path.join(d, 'ks_thunk.S'), '-o', o2])
    libgcc = run([CC, '-march=c674x', '-print-libgcc-file-name']).strip()
    run([CC, '-march=c674x', '-nostdlib', '-T', os.path.join(d, 'ks_dsp.ld'), '-Wl,--gc-sections',
         '-Wl,--no-warn-rwx-segments', '-o', elf, o1, o2, libgcc])
    dis = run([OBJDUMP, '-d', elf])
    bad = [l for l in dis.splitlines() if re.search(r'\bb14\b', l.split('\t')[-1] if '\t' in l else '')]
    assert not bad, 'the Key Shift DSP code uses B14 (the 700 data page): %s' % bad[:3]
    syms = {}
    for l in run([NM, '-n', elf]).splitlines():
        a, t, n = l.split()
        syms[n] = int(a, 16)
    b = os.path.join(tmp, 'ks.bin')
    run([OBJCOPY, '-O', 'binary', elf, b])
    return syms, open(b, 'rb').read(), dis


# the words outside the stock app's own that may point into the free run between Key
# Shift's end and the DSP program, by (address, value): none is a pointer. A build whose bytes move them fails the
# whole-run scan below and names them; check each new one before it goes here. (The DSP program follows the image to the
# next 64 KB boundary, so the run is short and none of these values may fall into it; they stay for a larger image whose
# rounding puts the program at 0x092e0000 / 0x092f0000. The DSP program's own bytes are C6x code / data, never an SH
# pointer, and are not scanned.)
RUN_NOISE = {
    (0x08009924, 0x092e7008): 'stage 20 SH code (two instructions, mov.l @(r0,r2),r9 / add #8,r0)',
    # the same two glyph words 4 KB up: the LINK stage's far page (0x091e3000) moves every later stage
    (0x091f5738, 0x092e0000): 'stage 15 MK2 font glyph data',
    (0x091f618c, 0x092e0000): 'stage 15 MK2 font glyph data',
    # (P1 literal check) 'bt / tst r2,r2' in stage 20 code; the 0xdd0c that seems to load it is the
    # low half of the pool word 0x08e1dd0c at 0x08014394
    (0x080143c8, 0x892d2228): 'stage 20 SH code (two instructions, tst r2,r2 / bt)',
    # stage 20's MK2 FLAC code (MK2CORE_FLAC, span MK2
    # 0x0942da84.. -> 0x08054d44, the copies of MK2 0x0942e6d8 / 0x0942e8a4 / 0x0942ea18): a bit-unpack loop, three
    # instruction pairs (not loaded by any mov.l @(disp,PC); checked)
    (0x08055998, 0x092e34d2): 'stage 20 SH code, MK2 FLAC (two instructions, cmp/hs r13,r4 / mov.l @(r0,r2),r9)',
    (0x08055b64, 0x092e33fc): 'stage 20 SH code, MK2 FLAC (two instructions, add r15,r3 / mov.l @(r0,r2),r9)',
    (0x08055cd8, 0x092e33fc): 'stage 20 SH code, MK2 FLAC (two instructions, add r15,r3 / mov.l @(r0,r2),r9)',
}
# The scan reaches up to RUN_TOP, not only to the DSP program: no persistent mod byte lies between
# the image end and Combined's FILTER_RAM_END / LINK RGB buffer (0x09300000); the DSP program below it is staging only
# (uploaded, then cleared, before anything else runs), so a stale mod literal into addresses where an earlier layout put
# Key Shift / Filter data would point into it, and is caught. The only words that may point there are the upload
# chain's (brick_guard [chain] checks them): the uploader's four blob pointers + the version literal (offset from
# dsp_base, P2) and the clear range of transplant's dsp_up (labels L_dlo / L_dhi, the failsafe's target).
RUN_TOP = 0x09300000
UPLOAD_CHAIN = {0x08c378f8: 0, 0x08c37904: 0x10, 0x08c3790c: 0xd760, 0x08c37918: 0xd770, 0x08c37604: 0}


def pc_literal(app, o):
    """True when an SH mov.l @(disp,PC),Rn (0xDndd) within its 1020 B reach loads the word at app
    offset o (the image base is 4-aligned, so offsets and addresses align alike)."""
    for pc in range(max(0, o - 1022) & ~1, o, 2):
        hw = app[pc] | app[pc + 1] << 8
        if hw >> 12 == 0xD and ((pc + 4) & ~3) + (hw & 0xff) * 4 == o:
            return True
    return False


def main():
    argv = list(sys.argv)
    stock = None
    if '--stock' in argv:
        i = argv.index('--stock')
        stock = open(argv[i + 1], 'rb').read()
        del argv[i:i + 2]
    src, dst = argv[1:3]
    syms_path = argv[3] if len(argv) > 3 else src + '.syms.json'
    preload = len(argv) > 4                         # the 8 Hot Cue Preload (route B) build's syms
    assert not preload or stock is not None, 'an 8 Hot Cue Preload build needs --stock <the stock app> (the whole-run scan)'
    app = bytearray(open(src, 'rb').read())
    S = json.load(open(syms_path))
    RB = json.load(open(argv[4])) if preload else None
    rep = []
    R = rep.append
    u32 = lambda a: struct.unpack_from('<I', app, a - B)[0]

    # ---------------------------------------------------------------- the target: where the DSP program and the writer are
    if preload:
        assert RB.get('dsp_prog') == '700port8', 'not a route B build on the 700 port8 DSP program: %r' % RB.get('dsp_prog')
        l2_hdr = RB['dsp_base']
        (span, at), = [(k, v) for k, v in RB['spans'].items() if int(k.split('-')[0], 16) <= BLK_PREV_MK2 <
                       int(k.split('-')[1], 16)]
        prev = BLK_PREV_MK2 - int(span.split('-')[0], 16) + at
    else:
        l2_hdr, prev = L2_HDR, BLK_PREV_700
    l2_blob, ddr_hdr = l2_hdr + (L2_BLOB - L2_HDR), l2_hdr + DDR_OFF
    ddr_blob = ddr_hdr + (DDR_BLOB - DDR_HDR)
    T = writer_target(app, prev)
    R('target: %s; DSP L2 header %#x, DDR program %#x; deck block writer %#x (literal %#x, call %#x), lock %#x, '
      'semaphore %#x, release %#x' % ('8 Hot Cue Preload (route B, port8 DSP program)' if preload else '700 engine',
                                     l2_hdr, ddr_blob, prev, T['BLK_LIT'], T['BLK_CALL'], T['HPI_ACQ'], T['HPI_SEM'],
                                     T['HPI_REL']))

    # ---------------------------------------------------------------- the inputs are what we expect
    assert u32(ddr_hdr + 4) == 0x8000, 'DSP DDR header'
    assert struct.unpack_from('<III', app, l2_hdr - B) == (0x10400000, 0, L2_LOAD), 'DSP L2 image header'
    p0 = l2_blob + (L2PAD[0] - L2_LOAD) - B
    assert app[p0:p0 + (L2PAD[1] - L2PAD[0])] == b'\xff' * (L2PAD[1] - L2PAD[0]), 'L2 padding not free'
    assert app[p0 + (L2PAD[1] - L2PAD[0]):p0 + (L2PAD[1] - L2PAD[0]) + 4] == bytes.fromhex('efbeadde'), 'stack fill'
    vars_, vars2 = S['VARS'], S['VARS2']
    vars_ = int(vars_, 16) if isinstance(vars_, str) else vars_
    vars2 = int(vars2, 16) if isinstance(vars2, str) else vars2
    v_shift = S['V']['SHIFT']
    assert u32(vars2 + 8) == 0 and u32(vars2 + V2_SPEED) == 0, 'VARS2 + 8 / + 12 in use'

    # ---------------------------------------------------------------- DSP: code into the gap
    tmp = os.environ.get('KS_DSP_TMP') or tempfile.mkdtemp(prefix='ksdsp')
    os.makedirs(tmp, exist_ok=True)
    hs, code, dis_txt = build_dsp(tmp)
    open(dst + '.ksdsp.dis', 'w').write(dis_txt)
    g0 = ddr_blob + (GAP[0] - DSP) - B
    assert hs['__ks_end'] - GAP[0] == len(code) and GAP[0] + len(code) <= GAP[1]
    assert app[g0:g0 + (GAP[1] - GAP[0])] == b'\xff' * (GAP[1] - GAP[0]), 'DSP program gap not free'
    app[g0:g0 + len(code)] = code
    R('DSP code: %#x..%#x (%d B) in the gap %#x..%#x; ks_pull %#x, ks_speed_thunk %#x' % (
        GAP[0], GAP[0] + len(code), len(code), GAP[0], GAP[1], hs['ks_pull'], hs['ks_speed_thunk']))

    # ---------------------------------------------------------------- DSP: the sites
    blob = c6x.Blob(app[ddr_blob - B:ddr_blob - B + DDR_LEN], DSP)
    dis = c6x.Dis(blob)
    sites = [PULL_CALL, SPEED_LD, CALLP_TPL] + [a for s in STAGE_SITES for a in s[:2]] + [PULL_CALL_B]
    before = dis.decode(sites)
    for pc in PULL_CALLS:
        assert before[pc] == 'b .S1 0x%08x' % PULLER, (hex(pc), before[pc])
    assert before[SPEED_LD] == 'ldw .D2T2 *+b14(316),b6', before[SPEED_LD]
    assert before[CALLP_TPL] == 'callp .S2 0xc001cb80,b3', before[CALLP_TPL]
    for lo, hi, r in STAGE_SITES:
        assert re.fullmatch(r'(\[!b0\] )?mvk \.S1 -21136,%s' % r, before[lo]), before[lo]
        assert re.fullmatch(r'(\[!b0\] )?mvkh \.S1 293732352,%s' % r, before[hi]), before[hi]

    def not_compact(site):
        fp = site & ~31
        h = blob.word(fp + 28)
        assert not ((h >> 28) == 0xe and (h >> (21 + (site - fp) // 4)) & 1), 'site %#x is a compact slot' % site

    def disp_word(w, site, target):
        disp = (target - (site & ~31)) >> 2
        assert -(1 << 20) <= disp < (1 << 20) and (target & 3) == 0
        return (w & ~(0x1fffff << 7)) | ((disp & 0x1fffff) << 7)

    for s in sites:
        not_compact(s)
    for pc in PULL_CALLS:
        blob.set_word(pc, disp_word(blob.word(pc), pc, hs['ks_pull']))
    tpl = blob.word(CALLP_TPL)
    assert (tpl & 1) == (blob.word(SPEED_LD) & 1) == 0, 'p-bits'
    blob.set_word(SPEED_LD, disp_word(tpl, SPEED_LD, hs['ks_speed_thunk']))
    for lo, hi, r in STAGE_SITES:
        for a, old, new, t_old, t_new in (
                (lo, c6x.sx16(STAGE), c6x.sx16(RS), str(c6x.sx16(STAGE)), str(c6x.sx16(RS))),
                (hi, STAGE >> 16, RS >> 16, str(STAGE & 0xffff0000), str(RS & 0xffff0000))):
            w = blob.word(a)
            for c in c6x.imm_candidates(w, old, new):
                blob.set_word(a, c)
                if dis.text(a) == before[a].replace(t_old, t_new):
                    break
            else:
                sys.exit('no encoding for %#x: %s' % (a, before[a]))
    after = dis.decode(sites)
    want = {PULL_CALL: 'b .S1 0x%08x' % hs['ks_pull'], SPEED_LD: 'callp .S2 0x%08x,b3' % hs['ks_speed_thunk'],
            CALLP_TPL: before[CALLP_TPL], PULL_CALL_B: 'b .S1 0x%08x' % hs['ks_pull']}
    for lo, hi, r in STAGE_SITES:
        want[lo] = before[lo].replace(str(c6x.sx16(STAGE)), str(c6x.sx16(RS)))
        want[hi] = before[hi].replace(str(STAGE & 0xffff0000), str(RS & 0xffff0000))
    for s in sites:
        assert after[s] == want[s], 'site %#x re-decodes as %r, want %r' % (s, after[s], want[s])
        if after[s] != before[s]:
            R('  %#x: %-28s -> %s' % (s, before[s], after[s]))
    # the execute packets around the changed sites are otherwise unchanged
    for s in (PULL_CALL, SPEED_LD) + tuple(a for t in STAGE_SITES for a in t[:2]) + (PULL_CALL_B,):
        ep = dis.ep(s)
        R('    packet %s' % ' || '.join(t for _, t, _ in ep))
    app[ddr_blob - B:ddr_blob - B + DDR_LEN] = blob.d

    # ---------------------------------------------------------------- MAIN: ks_blk
    if preload:
        # into the zero run after stage 1's area, below the DSP program (the image's end, cleared after the upload)
        area = S['END']
        area = ((int(area, 16) if isinstance(area, str) else area) + 15) & ~15
        assert app[area - B:l2_hdr - B] == bytes(l2_hdr - area), 'the run %#x..%#x is not free' % (area, l2_hdr)
    else:
        area = (len(app) + B + 15) & ~15
        app += b'\0' * (area - B - len(app))
    BLK_PREV, HPI_ACQ, HPI_SEM = T['BLK_PREV'], T['HPI_ACQ'], T['HPI_SEM']
    src_asm = f'''
; ======== the deck block writer's call (r4 = the deck block): our copy of its 8 words (MASTER TEMPO forced on in it while
; a shift is set with MASTER TEMPO off), the stock writer with the copy, then KS_WORD when it changed
ks_blk:
    sts.l   pr,@-r15
    mov.l   r14,@-r15
    mov.l   r13,@-r15
    mov.l   L_copy,r13
    mov     r13,r1
    mov     #8,r2
bk_cp:
    mov.l   @r4+,r0
    dt      r2
    mov.l   r0,@r1
    bf/s    bk_cp
    add     #4,r1
    mov.l   @r13,r0             ; word 0, SPEED: for the title
    mov.l   L_speed,r1
    mov.l   r0,@r1
    mov.l   L_vars,r1
    mov.l   @({v_shift},r1),r1
    extu.b  r1,r14              ; r14 = the word being built: shift & 0xff
    tst     r14,r14
    bt      bk_word
    mov.l   @(4,r13),r0         ; word 1: MASTER TEMPO
    mov.l   L_mtbit,r2
    tst     r2,r0
    bf      bk_word
    or      r2,r0               ; really off: on in the copy, "forced" in the word
    mov.l   r0,@(4,r13)
    mov.w   L_forced,r0
    or      r0,r14
bk_word:
    mov.l   L_word0,r0
    or      r0,r14
    mov     r13,r4
    mov.l   L_prev,r1
    jsr     @r1
    nop
    sts     fpscr,r1
    mov.l   L_fpmask,r2
    and     r2,r1
    lds     r1,fpscr
    mov.l   L_last,r13
    mov.l   @r13,r2
    cmp/eq  r14,r2
    bt      bk_ret
    mov.l   r14,@r13
    mov.l   L_acq,r1
    jsr     @r1
    nop
    sts     fpscr,r1
    mov.l   L_fpmask,r2
    and     r2,r1
    lds     r1,fpscr
    mov.l   L_hpia,r2
    mov.l   L_ksword,r3
    mov.l   r3,@r2
    mov.l   L_hpid,r2
    mov.l   r14,@r2
    mov.l   L_sem,r1
    mov     #0,r2
    mov.l   r2,@(20,r1)
    mov.l   L_rel,r2
    jsr     @r2
    mov.l   @(8,r1),r4
    sts     fpscr,r1
    mov.l   L_fpmask,r2
    and     r2,r1
    lds     r1,fpscr
bk_ret:
    mov.l   @r15+,r13
    mov.l   @r15+,r14
    lds.l   @r15+,pr
    rts
    nop
L_forced:
    .word {FORCED}
    .align 4
L_prev:
    .long {BLK_PREV}
L_fpmask:
    .long {FPMASK}
L_vars:
    .long {vars_}
L_word0:
    .long {WORD0}
L_last:
    .long {vars2 + 8}
L_speed:
    .long {vars2 + V2_SPEED}
L_mtbit:
    .long {MT_BIT}
L_copy:
    .long ks_copy
L_acq:
    .long {HPI_ACQ}
L_hpia:
    .long {HPIA}
L_ksword:
    .long {KS_WORD}
L_hpid:
    .long {HPID}
L_sem:
    .long {HPI_SEM}
L_rel:
    .long {HPI_REL}
ks_copy:
    .long 0, 0, 0, 0, 0, 0, 0, 0
'''
    asm = Asm(area)
    asm.src(src_asm)
    mcode = asm.assemble()
    limit = int(os.environ.get('KS_LIMIT', '0x092f4000'), 16)
    if preload:
        # no word may point into the whole free run up to the DSP program (P0, P1 or P2), MAIN's bytes included: a stale mod
        # literal into addresses where an earlier layout put Key Shift / Filter data would land here. The run is what the
        # 64 KB rounding of the image end leaves (27,488 B in the Combined dspcpu build). It holds words that merely look
        # like addresses into it: the stock app's own (e.g. 0x092cfad8 six times at 0x08d6adec.., skipped where the word
        # equals the stock app's at the same address) and the RUN_NOISE ones (named by address and value). Anything else
        # fails the build.
        # The DSP program's own bytes (l2_hdr .. the route B end) are skipped: C6x code / data
        dsp_lo, dsp_hi = l2_hdr - B, RB['end'] - B
        top = max(l2_hdr, RUN_TOP)
        chain = {a: 0xa0000000 | (l2_hdr + k) for a, k in UPLOAD_CHAIN.items()}
        lb = RB['labels']                           # transplant's dsp_up (the failsafe's target): clear range lo / hi
        chain[lb['L_dlo']] = 0xa0000000 | l2_hdr
        chain[lb['L_dhi']] = 0xa0000000 | ((RB['end'] + 3) & ~3)
        noise, into, seen = [], [], []
        for o in range(0, len(app) - 3, 4):
            if dsp_lo <= o < dsp_hi:
                continue
            v = struct.unpack_from('<I', app, o)[0]
            # P1 (0x8...) too, where SH code loads the word as a mov.l @(disp,PC)
            # literal: transplant relocates P1 aliases as well, so a stale one would be as live as a P0 / P2 one. Only
            # literals: P1-looking words are everywhere in SH code (bt / bf pairs 0x89xx89xx); none in this build.
            if v >> 29 not in (0, 4, 5) or not area <= (v & 0x1fffffff) < top:
                continue
            if v >> 29 == 4 and not pc_literal(app, o):
                continue
            if o + 4 <= len(stock) and stock[o:o + 4] == app[o:o + 4]:
                continue
            if chain.get(B + o) == v:
                seen.append(B + o)
                continue
            (noise if (B + o, v) in RUN_NOISE else into).append((B + o, v))
        assert not into, 'words pointing into the free run / DSP staging %#x..%#x: %s' % (
            area, top, ['%#x: %#x' % t for t in into[:8]])
        want = sorted(a for a, v in chain.items() if (v & 0x1fffffff) < top)
        assert sorted(seen) == want, 'upload chain words into the DSP program: %s, expected %s' % (
            [hex(a) for a in seen], [hex(a) for a in want])
        R('the free run %#x..%#x and the DSP staging up to %#x: no word points into them (stock words and the DSP program '
          '%#x..%#x skipped; the %d upload chain words %s; %d known non-pointers: %s)' % (
              area, l2_hdr, top, l2_hdr, RB['end'], len(seen), ' '.join('%#x' % a for a in seen), len(noise),
              ', '.join('%#x' % a for a, _ in noise)))
        app[area - B:area - B + len(mcode)] = mcode
        end = area + len(mcode)
        limit = min(limit, l2_hdr)
    else:
        app += mcode
        end = B + len(app)
    assert end <= limit, 'Key Shift ends at %#x, above %#x' % (end, limit)
    struct.pack_into('<I', app, T['BLK_LIT'] - B, asm.labels['ks_blk'])
    struct.pack_into('<I', app, vars2 + 8 - B, WORD0)
    R('MAIN: ks_blk %#x (%d B), literal %#x -> it (was %#x); last word VARS2+8 = %#x; end %#x' % (
        asm.labels['ks_blk'], len(mcode), T['BLK_LIT'], BLK_PREV, WORD0, end))

    open(dst, 'wb').write(app)
    dsp = dict(hooks={k: v for k, v in hs.items() if k.startswith('ks_') or k == '__ks_end'}, sites=sites, RS=RS,
               KS_WORD=KS_WORD, ST=ST, ST_END=ST_END, GAP=GAP, code_len=len(code), L2_HDR=l2_hdr, L2_BLOB=l2_blob,
               DDR_BLOB=ddr_blob)
    main2 = dict(T, ks_blk=asm.labels['ks_blk'], copy=asm.labels['ks_copy'], area=area, len=len(mcode),
                 LAST=vars2 + 8, SPEED=vars2 + V2_SPEED, preload=preload)
    if preload:
        out = dict(RB)                              # the route B build's own symbols (Combined checks its 'end')
        out.update(VARS=vars_, VARS2=vars2, V=S['V'], KS_END=end, DSP=dsp, MAIN2=main2)
    else:
        out = dict(S)
        out.update(img_end=end, END=end, DSP=dsp, MAIN2=main2)
    json.dump(out, open(dst + '.syms.json', 'w'), indent=0)
    open(dst + '.ksdsp.txt', 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))
    print('key shift dsp: DSP code %d B, MAIN %d B, end %#x' % (len(code), len(mcode), end))
    print('sha256', hashlib.sha256(app).hexdigest())


if __name__ == '__main__':
    main()
