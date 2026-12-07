"""lib/xdjtools/sh4asm.py expressions: every operator evaluated as C / Python does, or a hard error.

The former copies' expression reader kept only names, numbers and + - * ( ) and dropped every other character without a
word: 'ROW_W | 143 << 16' assembled as the digits 50414316 (= 0x030144ec). The lib refuses it.

1. the operator table: | ^ & << >> + - * / % unary - + ~ and parentheses, in every place an expression goes (.long / .word /
   .byte, mov / add / cmp/eq / and / or / xor / tst #imm, mov.l / mov.w / mova literal labels + offsets, @(disp,Rn),
   branch targets), each against Python's own value;
2. precedence and associativity (C / Python order), fuzzed: random expressions, the lib against Python's eval;
3. the old subset (names, numbers, + - * ( ), unary -) gives what every former copy gave (lib/tests/oracle), fuzzed;
4. hard errors, never a value: unknown characters, '**', '//', '&&', '<', single '=', adjacent operands, a leading-zero
   number, mixing a bitwise / shift level with another level without parentheses, / and % on negatives or by zero, shift
   counts outside 0..63, >> of a negative, a non-int symbol, a data value that does not fit its field, unbalanced parens;
5. mutations of the lib (an operator dropped from the tokens, the + - / * levels swapped, right associativity, << as >>,
   ~ as -, the mixing check / the / sign check / a data range check / the non-int symbol check / the trailing-token check
   off, an unknown character skipped) must each fail a check above (& / ^ / | levels never meet unparenthesised).
usage: python -I test_sh4asm_expr.py [--fast]   (--fast: fewer fuzz cases, no mutations)"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlib  # noqa: E402

FAST = '--fast' in sys.argv
R = tlib.Report('test_sh4asm_expr' + (' --fast' if FAST else ''))
LIBP = os.path.join(tlib.XT, 'sh4asm.py')
lib = tlib.load(LIBP)
ORACLES = ['tweaks', 'keyshift'] if FAST else ['tweaks', 'hc8', 'beatjump', 'colour', 'mk2core', 'filter', 'keyshift',
                                                'shortcut']
oracles = {k: tlib.load(os.path.join(tlib.ORACLE, 'sh4asm__%s.py' % k)) for k in ORACLES}
SYMS = {'A': 0x1234, 'B': 3, 'ROW_W': 504, 'NEG': -8, 'Z': 0}
BASE = 0x08100000
OPS = ['|', '^', '&', '<<', '>>', '+', '-', '*', '/', '%']


SYMS_ASM = dict(SYMS, BASEADDR=BASE, X='0x10', S='A|B', BOOL=True)    # + a str / bool symbol: refused


def asm(m, src, syms=SYMS_ASM):
    a = m.Asm(BASE, syms)
    a.src(src)
    return a.assemble()


def le(v, n):
    return (v & ((1 << 8 * n) - 1)).to_bytes(n, 'little')


def run_checks(m, fuzz_n):
    """every check of parts 1, 2 and 4 against module m; returns the list of failures (empty = all passed)"""
    fails = []

    def expect(src, want, what):
        try:
            got = asm(m, src)
        except Exception as e:
            fails.append((what, src, 'error %s' % e)); return
        if got != want:
            fails.append((what, src, got.hex(), want.hex()))

    def refuse(src, what):
        try:
            got = asm(m, src)
            fails.append((what, src, 'accepted -> ' + got.hex()))
        except (AssertionError, KeyError, ValueError):
            pass
        except Exception as e:                  # a SyntaxError / TypeError is not the assembler's error
            fails.append((what, src, 'wrong error type %s' % type(e).__name__))

    # 1. the operator table, in .long
    table = [('A | 0x10000', 0x1234 | 0x10000), ('A ^ 0xff', 0x1234 ^ 0xff), ('A & 0xf0', 0x1234 & 0xf0),
             ('1 << 16', 1 << 16), ('A >> 4', 0x1234 >> 4), ('A + B', 0x1234 + 3), ('A - B', 0x1234 - 3),
             ('A * B', 0x1234 * 3), ('A / B', 0x1234 // 3), ('A % B', 0x1234 % 3), ('-A', -0x1234), ('+A', 0x1234),
             ('~A', ~0x1234), ('~0', -1), ('(A)', 0x1234), ('ROW_W | (143 << 16)', 504 | 143 << 16),
             ('0x10|0x20', 0x30), ('0b1010', 10), ('0X1F', 0x1f), ('NEG * 2', -16), ('A - -B', 0x1234 + 3),
             ('~(1 << 30)', ~(1 << 30)), ('((A))', 0x1234), ('  A  +  1  ', 0x1235)]
    for e, v in table:
        expect('.long %s' % e, le(v, 4), 'table .long')
    # every place an expression goes
    expect('.word (1 << 15) | 3', le(0x8003, 2), '.word')
    expect('.word ~A & 0xffff', le(~0x1234 & 0xffff, 2), '.word ~')
    expect('.byte (B << 4) | 1, 0x80 >> 7, ~0', bytes([0x31, 1, 0xff]), '.byte')
    expect('mov #(B << 4) | 1, r1', le(0xE100 | 0x31, 2), 'mov #imm')
    expect('mov #~B, r2', le(0xE200 | (~3 & 0xff), 2), 'mov #~imm')
    expect('add #-(1 << 2), r15', le(0x7F00 | 0xfc, 2), 'add #imm')
    expect('cmp/eq #(B * 3) ^ 1, r0', le(0x8800 | 8, 2), 'cmp/eq #imm')
    expect('and #0xf0 | 0x0f, r0', le(0xC9FF, 2), 'and #imm')
    expect('or #1 << 7, r0', le(0xCB80, 2), 'or #imm')
    expect('tst #(1 << 3) | (1 << 1), r0', le(0xC80A, 2), 'tst #imm')
    expect('mov.l @((1 << 2) | 8,r1),r2', le(0x5213, 2), '@(disp,Rn) mov.l')
    expect('mov.b @(1 << 2,r1),r0', le(0x8414, 2), '@(disp,Rn) mov.b')
    expect('mov.w r0,@(12 / 2 * 2,r3)', le(0x8136, 2), '@(disp,Rn) mov.w')
    # literal pool labels + offsets
    pool = 'mov.l L + (1 << 2), r1\nmov.w W + (4 >> 1), r2\nmova L + (8 & 0xc), r0\nnop\nL:\n.long 1, 2, 3, 4\nW:\n.word 5, 6\n'
    # L at BASE+8, W at BASE+0x18: mov.l at BASE -> (L+4 - (BASE+4))/4 = 2; mov.w at BASE+2 -> (W+2 - (BASE+6))/2 = 10;
    # mova at BASE+4 -> (L+8 - (BASE+8))/4 = 2
    expect(pool, le(0xD102, 2) + le(0x920A, 2) + le(0xC702, 2) + le(0x0009, 2) + b''.join(le(i, 4) for i in (1, 2, 3, 4))
           + le(5, 2) + le(6, 2), 'literal label + offset')
    # branch target label + offset
    expect('bra T + (1 << 1)\nnop\nT:\nnop\nnop\n', le(0xA001, 2) + le(9, 2) * 3, 'bra label + offset')
    expect('bt T - (2 & 2)\nnop\nT:\nnop\n', le(0x89FF, 2) + le(9, 2) * 2, 'bt label - offset')
    expect('.long T | 0xa0000000\nT:\n', le((BASE + 4) | 0xa0000000, 4), 'label | constant')
    expect('.long (T - BASEADDR) >> 1\nT:\n', le(2, 4), 'label - symbol >> 1')
    # 2. precedence / associativity (C / Python), the fixed cases
    for e in ('A - B - 1', 'A / B / 2', 'A % 7 % 3', '1 << 2 << 3', 'A >> 1 >> 2', '2 + 3 * 4', '(2 + 3) * 4',
              '-B * 2', '~B & 0xff', '-(B) + -(-B)', 'A | B | 1', 'A & 0xff & 0x0f', 'A ^ B ^ 1', '(A & 0xff) | (B << 8)',
              '((A | B) & 0xff) ^ 0x10'):
        expect('.long %s' % e, le(eval(e.replace('/', '//'), {}, dict(SYMS)), 4), 'precedence')
    # 2b. fuzz: fully parenthesised random trees over every operator (operands >= 0 where the rules want them)
    rnd = random.Random(20261205)
    def tree(d):
        if d <= 0 or rnd.random() < 0.25:
            k = rnd.random()
            if k < 0.6 or d <= 0:
                return rnd.choice(['%d' % rnd.randrange(0, 300), '0x%x' % rnd.randrange(0, 1 << 20), 'A', 'B', 'ROW_W'])
            return rnd.choice(['-', '~', '+']) + '(' + tree(d - 1) + ')'
        op = rnd.choice(OPS)
        rhs = '%d' % rnd.randrange(0, 40) if op in ('<<', '>>') else tree(d - 1)     # no million-bit shifts
        return '(' + tree(d - 1) + ' ' + op + ' ' + rhs + ')'
    nf = bad_ref = 0
    for _ in range(fuzz_n):
        e = tree(4)
        try:
            ref = eval(e.replace('/', '//'), {}, dict(SYMS))
        except (ZeroDivisionError, ValueError, OverflowError, MemoryError):
            continue
        try:                                    # where the lib accepts (non-negative / % >> operands), Python's value
            v = m.eval_expr(e, SYMS)
            if v != ref:
                fails.append(('fuzz', e, v, ref))
        except AttributeError:
            fails.append(('fuzz', 'eval_expr missing')); break
        except (ValueError, KeyError):
            bad_ref += 1                        # negatives in / % >>, big shifts: refused, checked in part 4
        nf += 1
    if nf - bad_ref < fuzz_n // 4:
        fails.append(('fuzz', 'too few accepted cases %d of %d' % (nf - bad_ref, nf)))
    # 4. hard errors
    for e in ('A $ B', 'A ** 2', 'A // 2', 'A && B', 'A < B', 'A > B', 'A = B', 'A == B', 'A ! B', '1 2', 'A B', '010',
              '1f', '0x', '"A"', "'A'", 'A ?B', '1.5', 'A <<', '(A', 'A)', '()', '<< 2', 'A | | B',
              'A << 2 | 1', 'A | B << 2', 'A + B << 2', 'A << B + 1', 'A & B | 1', 'A | B & 1', 'A ^ B | 1', 'A & 1 + 2',
              'A * 2 | 1', 'NEG / 2', 'A / NEG', 'NEG % 3', 'A / Z', 'A % 0', '1 << 64', '1 << NEG', 'NEG >> 1',
              'A >> 64', 'UNDEFINED', 'X', 'S', 'BOOL', 'X + 1', 'A @ 2'):
        refuse('.long %s' % e, 'refused: %r' % e)
    for src in ('.long 0x100000000', '.long -0x80000001', '.word 0x10000', '.word -0x8001', '.byte 256', '.byte -129',
                '.byte A', '.word A << 4', '.long 1 << 32', 'mov #1 << 7, r1', 'mov #0x80 | 1, r1', 'and #1 << 8, r0'):
        refuse(src, 'out of range: %r' % src)
    for src, want in (('.long 0xffffffff', le(0xffffffff, 4)), ('.long -0x80000000', le(0x80000000, 4)),
                      ('.word 0xffff', le(0xffff, 2)), ('.word -0x8000', le(0x8000, 2)), ('.byte 255', b'\xff'),
                      ('.byte -128', b'\x80'), ('.word -2', le(0xfffe, 2))):
        expect(src, want, 'edge of range')
    return fails


fails = run_checks(lib, 400 if FAST else 4000)
R.check(not fails, f"operator table, every expression context, precedence (fixed + fuzz), hard errors and data ranges "
                   f"({len(fails)} failures) {fails[:4]}")

# 3. the old subset: every former copy gives the lib's value (names, numbers, + - * ( ), unary -)
rnd = random.Random(5)
def old_tree(d):
    if d == 0 or rnd.random() < 0.3:
        x = rnd.choice(['%d' % rnd.randrange(0, 5000), '0x%x' % rnd.randrange(0, 1 << 24), 'A', 'B', 'ROW_W', 'NEG'])
        return ('-' + x) if rnd.random() < 0.15 else x
    e = old_tree(d - 1) + ' ' + rnd.choice('+-*') + ' ' + old_tree(d - 1)
    return '(' + e + ')' if rnd.random() < 0.5 else e
diff = []
N3 = 300 if FAST else 3000
for _ in range(N3):
    e = old_tree(4)
    v = lib.eval_expr(e, SYMS)
    for k, o in oracles.items():
        a = o.Asm(BASE, SYMS)
        a.src('.long %s' % e)
        try:
            ob = a.assemble()
        except Exception as x:
            diff.append((k, e, 'oracle error %s' % x)); continue
        if ob != (v & 0xffffffff).to_bytes(4, 'little'):
            diff.append((k, e, ob.hex(), v))
R.check(not diff, f"old subset (+ - * ( ) unary -, {N3} random expressions x {len(oracles)} former copies): the same value "
                  f"as before {diff[:3]}")
# Key Shift's clear rect word: the former copies read 'ROW_W | 143 << 16' as the digits 50414316; the lib refuses it
# (mixed levels) and reads the parenthesised form right
olds = {k: asm(o, '.long ROW_W | 143 << 16').hex() for k, o in oracles.items()}
try:
    asm(lib, '.long ROW_W | 143 << 16'); got = 'accepted'
except ValueError:
    got = 'refused'
R.check(set(olds.values()) == {le(50414316, 4).hex()} and got == 'refused' and
        asm(lib, '.long ROW_W | (143 << 16)') == le(0x008f01f8, 4),
        f"T6-11 case: the former copies gave 0x030144ec, the lib refuses the unparenthesised form, '(143 << 16)' = 0x008f01f8")

# 5. mutations
if not FAST:
    MUT = (('| dropped from the tokens', "[-+*/%%&|^~()]", "[-+*/%%&^~()]"),
           ('<< dropped from the tokens', "(<<|>>|", "(>>|"),
           ('+ - above * / %', "'+': (5, 'add'), '-': (5, 'add'), '*': (6, 'mul'), '/': (6, 'mul'), '%': (6, 'mul')",
            "'+': (6, 'add'), '-': (6, 'add'), '*': (5, 'mul'), '/': (5, 'mul'), '%': (5, 'mul')"),
           ('right associative', "rhs, rg = binary(p + 1)", "rhs, rg = binary(p)"),
           ('<< evaluated as >>', "return a << b if op == '<<' else a >> b", "return a >> b if op == '<<' else a >> b"),
           ('mixing check off', "if h is not None and h != g and not (h in _ARITH and g in _ARITH):",
            "if False:"),
           ('/ sign check off', "if a < 0 or b <= 0:", "if b == 0:"),
           ('.word range check off', "fit(V(o), 16, '.word')", "(V(o) & 0xffff)"),
           ('~ read as -', "(-x if v == '-' else ~x if v == '~' else x)", "(-x if v in '-~' else x)"),
           ('non-int symbol accepted', "if isinstance(x, bool) or not isinstance(x, int):", "if False:"),
           ('trailing tokens accepted', "if pos[0] != len(toks):", "if False:"),
           ('unknown character skipped', "bad = s[pos:].lstrip()\n            raise",
            "pos += 1\n            continue\n            raise"))
    for name, old, new in MUT:
        try:
            mm = tlib.mutate(LIBP, old, new, 'mut_expr')
        except AssertionError as e:
            R.check(False, f"mutation '{name}': {e}"); continue
        f = run_checks(mm, 600)
        R.check(bool(f), f"mutation '{name}' is caught ({len(f)} failures)")
R.done()
