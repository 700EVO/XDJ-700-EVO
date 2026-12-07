"""lib/xdjtools/sh4asm.py against the eight former copies (lib/tests/oracle/sh4asm__*.py).

1. grid: every mnemonic any copy knows x every operand form; each copy must encode exactly what the lib encodes for every
   line it accepts, and the lib must accept exactly the union of the copies' lines (nothing more);
2. the union's own mnemonics (dmuls.l, sett, clrt, addc, not, mulu.w, muls.w, shal, swap, neg, shad, shld, shar);
3. fixed programs: labels, .align / .long / .word / .byte, mova, mov.l / mov.w literal pools, branches, symbols; each copy
   that accepts a program gives the lib's bytes and listing; out-of-range branches / literals fail in every copy;
4. mutations: one changed encoding (shal) and one swapped operand order in a lib copy must fail the grid.
usage: python -I test_sh4asm.py [--fast]   (--fast: the grid on 3 of the 8 copies, no mutations)"""
import collections, itertools, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlib  # noqa: E402

FAST = '--fast' in sys.argv
R = tlib.Report('test_sh4asm' + (' --fast' if FAST else ''))
LIBP = os.path.join(tlib.XT, 'sh4asm.py')
lib = tlib.load(LIBP)
NAMES = ['tweaks', 'hc8', 'beatjump', 'colour', 'mk2core', 'filter', 'keyshift', 'shortcut']
if FAST:
    NAMES = ['tweaks', 'keyshift', 'shortcut']
oracles = {k: tlib.load(os.path.join(tlib.ORACLE, 'sh4asm__%s.py' % k)) for k in NAMES}
ALLNAMES = ['tweaks', 'hc8', 'beatjump', 'colour', 'mk2core', 'filter', 'keyshift', 'shortcut']

words = set()
for k in ALLNAMES + [None]:
    t = open(LIBP if k is None else os.path.join(tlib.ORACLE, 'sh4asm__%s.py' % k)).read()
    words |= set(re.findall(r"'([a-z][a-z0-9/]*(?:\.[a-z]+)?)'", t))
words = sorted(w for w in words if len(w) <= 8)
FORMS = ['', 'r1', 'r2,r3', 'r15,r0', '#5,r0', '#-3,r4', '#127,r1', '#-128,r1', '#200,r0', '#5', 'r0,@r1', '@r1,r2',
         '@r1+,r2', 'r2,@-r15', '@(4,r1),r0', 'r0,@(4,r1)', '@(8,r2),r3', 'r3,@(60,r2)', '@(r0,r1),r2', 'r2,@(r0,r1)',
         'r3,sr', 'sr,r3', 'r3,gbr', 'gbr,r3', 'r3,pr', 'pr,r3', 'macl,r3', 'mach,r3', 'r3,macl', 'r3,mach', 'fpscr,r1',
         'r1,fpscr', '@r1', 'L', '@(L,pc),r1', 'L,r1', 'W,r1', '#0x10,@(r0,gbr)', '@(8,gbr),r0', 'r0,@(8,gbr)', '@r2+,pr',
         'pr,@-r15', 'macl,@-r15', '@r15+,mach', 'L,r0', 'SYM,r2', 'r16,r1', 'x1,r2']


def asm(m, line, base=0x08100000):
    a = m.Asm(base, {'SYM': 0x08100010})
    a.src('  nop\n' + line + '\n  nop\n  .align 4\nL:\n  .long 0x12345678\nW:\n  .word 0x1234\n  .align 4\n')
    out = a.assemble()
    return bytes(out).hex()


def grid(libm, ors):
    enc = collections.defaultdict(dict)
    for w, f in itertools.product(words, FORMS):
        line = (w + ' ' + f).strip()
        for k, m in list(ors.items()) + [('LIB', libm)]:
            try:
                enc[line][k] = asm(m, line)
            except Exception:
                pass
    conf = [(l, d) for l, d in enc.items() if 'LIB' in d and any(v != d['LIB'] for v in d.values())]
    extra = [l for l, d in enc.items() if list(d) == ['LIB']]           # the lib alone accepts it
    lost = [l for l, d in enc.items() if d and 'LIB' not in d]           # a copy accepts it, the lib does not
    return enc, conf, extra, lost


enc, conf, extra, lost = grid(lib, oracles)
n_lines = sum(1 for d in enc.values() if d)
R.check(not conf, f"grid: {n_lines} lines accepted by some copy x {len(oracles)} copies: every copy encodes as the lib "
                  f"{conf[:3] if conf else ''}")
R.check(not lost, f"grid: the lib accepts every line any copy accepts {lost[:5] if lost else ''}")
if not FAST:
    R.check(not extra, f"grid: the lib accepts nothing no copy accepts (the union, no more) {extra[:5] if extra else ''}")
    per = {k: sum(1 for d in enc.values() if k in d) for k in oracles}
    print('       accepted lines per copy: ' + ', '.join(f'{k} {v}' for k, v in per.items()) + f', lib {sum(1 for d in enc.values() if "LIB" in d)}')

# 2. the union's own mnemonics
UNION = {'dmuls.l r2,r3': 0x332D, 'dmulu.l r2,r3': 0x3325, 'sett': 0x0018, 'clrt': 0x0008, 'addc r2,r3': 0x332E,
         'not r2,r3': 0x6327, 'mulu.w r2,r3': 0x232E, 'muls.w r2,r3': 0x232F, 'shal r3': 0x4320, 'shar r3': 0x4321,
         'swap.b r2,r3': 0x6328, 'swap.w r2,r3': 0x6329, 'neg r2,r3': 0x632B, 'shad r2,r3': 0x432C, 'shld r2,r3': 0x432D}
bad = []
for line, op in UNION.items():
    a = lib.Asm(0x08100000); a.src(line); got = a.assemble()
    if got != op.to_bytes(2, 'little'):
        bad.append((line, got.hex()))
R.check(not bad, f"the union's mnemonics encode as the SH-4 manual ({len(UNION)} lines) {bad}")

# 3. fixed programs
PROGS = {
    'labels+pool': '''
        mov.l   lit1, r1
        mov.w   lw, r2
        mova    lit1, r0
        mov.l   @(4,r1), r3
        mov.l   r3, @(8,r1)
        mov.b   @(3,r1), r0
        mov.w   r0, @(6,r1)
        mov.l   @(r0,r1), r4
        mov.b   r4, @(r0,r1)
        mov.l   @r15+, r5
        mov.l   r5, @-r15
        sts.l   pr, @-r15
        lds.l   @r15+, pr
        sts     macl, r6
        lds     r6, mach
    top:
        dt      r6
        bf      top
        bt/s    top
        nop
        bra     fwd
        nop
        bsr     fwd
        nop
        jsr     @r1
        nop
        jmp     @r2
        nop
    fwd:
        cmp/eq  #-1, r0
        tst     #0x80, r0
        and     #0x0f, r0
        or      #0x10, r0
        xor     #0xff, r0
        add     #-4, r15
        add     #4, r15
        mov     #SYM2, r7
        rts
        nop
        .align 4
    lit1:
        .long   0x0c001234, SYM + 4, fwd - top
    lw:
        .word   0x1234, -2
        .byte   1, 2, 3, 0xff
        .align  4
    ''',
    'dense': '\n'.join('''  add r%d, r%d
  sub r%d, r%d
  cmp/hs r%d, r%d
  cmp/gt r%d, r%d
  extu.b r%d, r%d
  exts.w r%d, r%d
  shll2 r%d
  shlr16 r%d
  movt r%d''' % ((i, (i + 1) % 16) * 6 + (i, i, i)) for i in range(16)),
}
SYMS = {'SYM': 0x0c000000, 'SYM2': 0x7f}
for name, src in PROGS.items():
    a = lib.Asm(0x08123456 & ~1, SYMS); a.src(src); lb = a.assemble(); ll = a.listing
    diffs, acc = [], 0
    for k, m in oracles.items():
        try:
            b = m.Asm(0x08123456 & ~1, SYMS); b.src(src); ob = b.assemble()
        except Exception as e:
            diffs.append((k, 'rejects: %s' % e)); continue
        acc += 1
        if ob != lb or b.listing != ll or b.labels != a.labels:
            diffs.append((k, 'differs'))
    R.check(not diffs, f"program '{name}' ({len(lb)} bytes): {acc} copies give the lib's bytes, listing and labels {diffs}")
RANGE = {'bt far': 'bt far\n.align 4\n' + '.long 0\n' * 80 + 'far:\nnop',
         'bra far': 'bra far\nnop\n' + '.long 0\n' * 1100 + 'far:\nnop',
         'mov.l far': 'mov.l far, r1\n' + '.long 0\n' * 300 + 'far:\n.long 1',
         'mov.w far': 'mov.w far, r1\n' + '.word 0\n' * 300 + 'far:\n.word 1',
         'mova far': 'mova far, r0\n' + '.long 0\n' * 300 + 'far:\n.long 1',
         'odd literal': 'mov.l odd, r1\n.byte 1\nodd:\n.long 1', 'imm8': 'mov #200, r1', 'bad reg': 'mov r16, r1',
         'undefined': 'mov.l nowhere, r1', 'dup label': 'a:\nnop\na:\nnop', 'unknown': 'frob r1'}
bad = []
for name, src in RANGE.items():
    for k, m in list(oracles.items()) + [('LIB', lib)]:
        try:
            x = m.Asm(0x08100000); x.src(src); x.assemble()
            bad.append((name, k, 'accepted'))
        except (AssertionError, KeyError, ValueError) as e:
            if k == 'LIB' and name not in ('dup label',) and '[at 0x' not in str(e):
                bad.append((name, k, 'no source line in %r' % str(e)))
R.check(not bad, f"{len(RANGE)} bad programs fail in every copy and in the lib (the lib names the source line) {bad[:4]}")

# 4. mutations
if not FAST:
    for mname, old, new in (('shal 0x4020 -> 0x4021', "'shal': 0x4020", "'shal': 0x4021"),
                            ('two-register operand order', "return w16(two_reg[mnem] | reg(lo[1]) << 8 | reg(lo[0]) << 4)",
                             "return w16(two_reg[mnem] | reg(lo[0]) << 8 | reg(lo[1]) << 4)"),
                            ('a mnemonic dropped (addc)', "'addc': 0x300E, ", '')):
        mm = tlib.mutate(LIBP, old, new, 'mut_sh4asm')
        _, c2, _, l2 = grid(mm, oracles)
        R.check(c2 or l2, f"mutation '{mname}' in a lib copy is caught by the grid ({len(c2)} conflicts, {len(l2)} lost lines)")
R.done()
