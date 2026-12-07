"""Minimal two-pass SH-4 (little-endian) assembler for small firmware patches (xdjtools: the one copy for all projects).

Supports the instruction subset used by the XDJ-700 mods, labels, PC-relative literal loads (mov.l/mov.w/mova label),
.align/.long/.word/.byte. Every encoding is cross-checked against capstone in build_mod.py.

The instruction set is the union of the former per-project copies (the Tweaks set plus dmuls.l, sett, clrt, addc, not,
mulu.w, muls.w, shal); the branch-range message names its target; an encode error names its source line. No former copy
encoded any line differently (lib/tests/test_sh4asm.py checks every copy, frozen in lib/tests/oracle/, against this
one). A new mnemonic goes here, with a test line, never into a project.
Expressions (eval_expr below): the full C / Python operator set or a hard error, never a dropped character
("ROW_W | 143 << 16" is refused: write "ROW_W | (143 << 16)"); .long / .word / .byte refuse a value that does not fit.
Tests: lib/tests/test_sh4asm_expr.py.
"""
import re

REG = re.compile(r'^r(1[0-5]|[0-9])$')


def reg(s):
    m = REG.match(s.strip().lower())
    if not m:
        raise ValueError(f"bad register {s!r}")
    return int(m.group(1))


# ---------------------------------------------------------------- expressions (strict, no silent drops)
# The whole C / Python operator set is evaluated and anything else is a hard error (a character that is silently dropped
# turns "1<<16" into 116 and glues "A|B" into one number):
#   operands  decimal (no leading zero: 010 is refused, octal or decimal is ambiguous), 0x hex, 0b binary, a symbol or
#             label (an int; anything else is refused);
#   operators unary - + ~, then * / %, + -, << >>, &, ^, | (C / Python precedence, highest first), parentheses;
#   mixing    a bitwise or shift operator next to an operator of another level needs parentheses ("A<<8 | B" is refused,
#             "(A<<8) | B" is fine): GNU as ranks | & ^ above + -, C / Python below, and nothing here may guess;
#   / and %   non-negative operands only (C truncates, Python floors), not by zero; << and >> counts 0..63; >> of a
#             negative value is refused (arithmetic or logical?);
#   the value is a Python int; .long / .word / .byte refuse one that does not fit the field.
_NUM = r'0[xX][0-9a-fA-F]+|0[bB][01]+|[0-9]+'
_TOKRE = re.compile(r'\s*(?:(%s)(?![A-Za-z0-9_.])|([A-Za-z_.][A-Za-z0-9_.]*)|(<<|>>|[-+*/%%&|^~()]))' % _NUM)
_BIN = {'|': (1, 'or'), '^': (2, 'xor'), '&': (3, 'and'), '<<': (4, 'shift'), '>>': (4, 'shift'),
        '+': (5, 'add'), '-': (5, 'add'), '*': (6, 'mul'), '/': (6, 'mul'), '%': (6, 'mul')}
_ARITH = ('add', 'mul')


def _tokens(expr):
    toks, pos, s = [], 0, expr.rstrip()
    while pos < len(s):
        m = _TOKRE.match(s, pos)
        if not m:
            bad = s[pos:].lstrip()
            raise ValueError(f"expression {expr!r}: cannot read {bad[:12]!r}")
        num, name, op = m.groups()
        if num is not None:
            if len(num) > 1 and num[0] == '0' and num[1] not in 'xXbB':
                raise ValueError(f"expression {expr!r}: {num} has a leading zero (octal or decimal?)")
            toks.append(('n', int(num, 0)))
        elif name is not None:
            toks.append(('s', name))
        else:
            toks.append(('o', op))
        pos = m.end()
    return toks


def eval_expr(expr, env):
    """the value of an assembler expression (see the rules above); KeyError for an undefined name, ValueError else"""
    toks = _tokens(expr)
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else (None, None)

    def err(msg):
        raise ValueError(f"expression {expr!r}: {msg}")

    def atom():
        k, v = peek()
        pos[0] += 1
        if k == 'n':
            return v, None
        if k == 's':
            if v not in env:
                raise KeyError(v)
            x = env[v]
            if isinstance(x, bool) or not isinstance(x, int):
                err(f"symbol {v} is {x!r}, not an int")
            return x, None
        if (k, v) == ('o', '('):
            x, _ = binary(1)
            if peek() != ('o', ')'):
                err("missing ')'")
            pos[0] += 1
            return x, None
        if k == 'o' and v in '-+~':
            x, _ = atom()
            return (-x if v == '-' else ~x if v == '~' else x), None
        err("an operand is missing" if k is None else f"unexpected {v!r}")

    def binary(minp):
        lhs, lg = atom()
        while True:
            k, op = peek()
            if k != 'o' or op not in _BIN or _BIN[op][0] < minp:
                return lhs, lg
            p, g = _BIN[op]
            pos[0] += 1
            rhs, rg = binary(p + 1)
            for h in (lg, rg):
                if h is not None and h != g and not (h in _ARITH and g in _ARITH):
                    err(f"'{op}' next to another level's operator: add parentheses")
            lhs, lg = _apply(expr, op, lhs, rhs), g

    if not toks:
        raise ValueError("empty expression")
    v, _ = binary(1)
    if pos[0] != len(toks):
        err(f"unexpected {toks[pos[0]][1]!r} (an operator is missing?)")
    return v


def _apply(expr, op, a, b):
    if op in '/%':
        if a < 0 or b <= 0:
            raise ValueError(f"expression {expr!r}: {a} {op} {b} (only non-negative operands, never by zero)")
        return a // b if op == '/' else a % b
    if op in ('<<', '>>'):
        if not 0 <= b <= 63:
            raise ValueError(f"expression {expr!r}: shift count {b}")
        if op == '>>' and a < 0:
            raise ValueError(f"expression {expr!r}: {a} >> {b} (arithmetic or logical?)")
        return a << b if op == '<<' else a >> b
    return {'|': a | b, '^': a ^ b, '&': a & b, '+': a + b, '-': a - b, '*': a * b}[op]


def fit(v, bits, what):
    """v as an unsigned `bits` field; refuses a value outside -2**(bits-1) .. 2**bits-1"""
    if not -(1 << (bits - 1)) <= v < (1 << bits):
        raise ValueError(f"{what} value {v:#x} does not fit {bits} bits")
    return v & ((1 << bits) - 1)


class Asm:
    def __init__(self, base, symbols=None):
        self.base = base
        self.lines = []
        self.symbols = dict(symbols or {})

    def src(self, text):
        for raw in text.splitlines():
            line = raw.split(';', 1)[0].strip()
            if line:
                self.lines.append(line)

    # ---------------------------------------------------------------- helpers
    def value(self, expr, labels):
        env = dict(self.symbols)
        env.update(labels)
        return eval_expr(expr, env)

    @staticmethod
    def split_ops(s):
        ops, depth, cur = [], 0, ''
        for ch in s:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            if ch == ',' and depth == 0:
                ops.append(cur.strip())
                cur = ''
            else:
                cur += ch
        if cur.strip():
            ops.append(cur.strip())
        return ops

    # ---------------------------------------------------------------- passes
    def size_of(self, mnem, ops, pc):
        if mnem == '.align':
            n = int(ops[0], 0)
            return (-pc) % n
        if mnem == '.long':
            return 4 * len(ops)
        if mnem == '.word':
            return 2 * len(ops)
        if mnem == '.byte':
            return len(ops)
        return 2

    def assemble(self):
        # pass 1: labels
        labels, pc = {}, self.base
        parsed = []
        for line in self.lines:
            if line.endswith(':'):
                name = line[:-1]
                if name in labels:
                    raise ValueError(f"duplicate label {name}")
                labels[name] = pc
                continue
            parts = line.split(None, 1)
            mnem = parts[0].lower()
            ops = self.split_ops(parts[1]) if len(parts) > 1 else []
            parsed.append((pc, mnem, ops, line))
            pc += self.size_of(mnem, ops, pc)
        self.labels = labels
        # pass 2: encode
        out = bytearray()
        self.listing = []
        for pc, mnem, ops, line in parsed:
            try:
                data = self.encode(pc, mnem, ops, labels)
            except (AssertionError, KeyError, ValueError) as e:
                raise type(e)(f"{e} [at {pc:#x}: {line}]") from None
            assert len(data) == self.size_of(mnem, ops, pc), line
            out += data
            self.listing.append((pc, data, line))
        return bytes(out)

    # ---------------------------------------------------------------- encoder
    def encode(self, pc, mnem, ops, labels):
        V = lambda e: self.value(e, labels)
        w16 = lambda v: (v & 0xffff).to_bytes(2, 'little')

        if mnem == '.align':
            n = (-pc) % int(ops[0], 0)
            assert n % 2 == 0
            return b'\x09\x00' * (n // 2)
        if mnem == '.long':
            return b''.join(fit(V(o), 32, '.long').to_bytes(4, 'little') for o in ops)
        if mnem == '.word':
            return b''.join(fit(V(o), 16, '.word').to_bytes(2, 'little') for o in ops)
        if mnem == '.byte':
            return bytes(fit(V(o), 8, '.byte') for o in ops)

        def imm8(e, signed=True):
            v = V(e)
            if signed:
                assert -128 <= v <= 127, f"imm8 out of range: {e}={v}"
            else:
                assert 0 <= v <= 255, f"uimm8 out of range: {e}={v}"
            return v & 0xff

        def bdisp8(target):
            d = (target - (pc + 4))
            assert d % 2 == 0 and -256 <= d <= 254, f"branch out of range at {pc:#x} (to {o[0] if o else '?'})"
            return (d // 2) & 0xff

        def bdisp12(target):
            d = (target - (pc + 4))
            assert d % 2 == 0 and -4096 <= d <= 4094, f"branch out of range at {pc:#x} (to {o[0] if o else '?'})"
            return (d // 2) & 0xfff

        o = [x.strip() for x in ops]
        lo = [x.lower() for x in o]

        simple = {'rts': 0x000B, 'nop': 0x0009, 'sett': 0x0018, 'clrt': 0x0008}
        if mnem in simple:
            return w16(simple[mnem])

        if mnem == 'mov':
            if lo[0].startswith('#'):
                return w16(0xE000 | reg(lo[1]) << 8 | imm8(o[0][1:]))
            return w16(0x6003 | reg(lo[1]) << 8 | reg(lo[0]) << 4)

        if mnem in ('mov.l', 'mov.w', 'mov.b'):
            sz = {'mov.b': 0, 'mov.w': 1, 'mov.l': 2}[mnem]
            a, b = lo
            # PC-relative literal: mov.l label,Rn / mov.w label,Rn
            if REG.match(b) and not a.startswith('@') and not REG.match(a):
                t = V(o[0])
                if mnem == 'mov.l':
                    base = (pc & ~3) + 4
                    assert t % 4 == 0 and 0 <= t - base <= 1020, f"mov.l literal out of range at {pc:#x}"
                    return w16(0xD000 | reg(b) << 8 | (t - base) // 4)
                if mnem == 'mov.w':
                    base = pc + 4
                    assert t % 2 == 0 and 0 <= t - base <= 510, f"mov.w literal out of range at {pc:#x}"
                    return w16(0x9000 | reg(b) << 8 | (t - base) // 2)
                raise ValueError("mov.b literal unsupported")
            # @(r0,Rm),Rn
            m = re.match(r'^@\(r0,(r\d+)\)$', a)
            if m and REG.match(b):
                return w16(0x000C | sz | reg(b) << 8 | reg(m.group(1)) << 4)
            m = re.match(r'^@\(r0,(r\d+)\)$', b)
            if m and REG.match(a):
                return w16(0x0004 | sz | reg(m.group(1)) << 8 | reg(a) << 4)
            # @(disp,Rm),Rn  (mov.l) / @(disp,Rm),R0 (mov.b/mov.w)
            m = re.match(r'^@\((.+),(r\d+)\)$', a)
            if m and REG.match(b):
                d = V(m.group(1))
                if mnem == 'mov.l':
                    assert d % 4 == 0 and 0 <= d <= 60
                    return w16(0x5000 | reg(b) << 8 | reg(m.group(2)) << 4 | d // 4)
                assert reg(b) == 0
                if mnem == 'mov.b':
                    assert 0 <= d <= 15
                    return w16(0x8400 | reg(m.group(2)) << 4 | d)
                assert d % 2 == 0 and 0 <= d <= 30
                return w16(0x8500 | reg(m.group(2)) << 4 | d // 2)
            m = re.match(r'^@\((.+),(r\d+)\)$', b)
            if m and REG.match(a):
                d = V(m.group(1))
                if mnem == 'mov.l':
                    assert d % 4 == 0 and 0 <= d <= 60
                    return w16(0x1000 | reg(m.group(2)) << 8 | reg(a) << 4 | d // 4)
                assert reg(a) == 0
                if mnem == 'mov.b':
                    assert 0 <= d <= 15
                    return w16(0x8000 | reg(m.group(2)) << 4 | d)
                assert d % 2 == 0 and 0 <= d <= 30
                return w16(0x8100 | reg(m.group(2)) << 4 | d // 2)
            # @Rm+,Rn
            m = re.match(r'^@(r\d+)\+$', a)
            if m and REG.match(b):
                return w16(0x6004 | sz | reg(b) << 8 | reg(m.group(1)) << 4)
            # Rm,@-Rn
            m = re.match(r'^@-(r\d+)$', b)
            if m and REG.match(a):
                return w16(0x2004 | sz | reg(m.group(1)) << 8 | reg(a) << 4)
            # @Rm,Rn
            m = re.match(r'^@(r\d+)$', a)
            if m and REG.match(b):
                return w16(0x6000 | sz | reg(b) << 8 | reg(m.group(1)) << 4)
            # Rm,@Rn
            m = re.match(r'^@(r\d+)$', b)
            if m and REG.match(a):
                return w16(0x2000 | sz | reg(m.group(1)) << 8 | reg(a) << 4)
            raise ValueError(f"unsupported {mnem} {ops}")

        if mnem == 'mova':
            assert lo[1] == 'r0'
            t = V(o[0])
            base = (pc & ~3) + 4
            assert t % 4 == 0 and 0 <= t - base <= 1020, f"mova out of range at {pc:#x}"
            return w16(0xC700 | (t - base) // 4)

        if mnem in ('sts.l', 'lds.l'):
            if mnem == 'sts.l':
                sr = {'pr': 0x22, 'macl': 0x12, 'mach': 0x02}[lo[0]]
                m = re.match(r'^@-(r\d+)$', lo[1])
                return w16(0x4000 | reg(m.group(1)) << 8 | sr)
            sr = {'pr': 0x26, 'macl': 0x16, 'mach': 0x06}[lo[1]]
            m = re.match(r'^@(r\d+)\+$', lo[0])
            return w16(0x4000 | reg(m.group(1)) << 8 | sr)
        if mnem == 'sts':
            sr = {'macl': 0x1A, 'mach': 0x0A, 'pr': 0x2A, 'fpscr': 0x6A}[lo[0]]
            return w16(0x0000 | reg(lo[1]) << 8 | sr)
        if mnem == 'lds':
            sr = {'macl': 0x1A, 'mach': 0x0A, 'pr': 0x2A, 'fpscr': 0x6A}[lo[1]]
            return w16(0x4000 | reg(lo[0]) << 8 | sr)

        two_reg = {'mul.l': 0x0007, 'dmulu.l': 0x3005, 'dmuls.l': 0x300D, 'addc': 0x300E, 'add': 0x300C, 'sub': 0x3008,
                   'cmp/eq': 0x3000, 'cmp/hs': 0x3002, 'cmp/ge': 0x3003, 'cmp/hi': 0x3006, 'cmp/gt': 0x3007,
                   'tst': 0x2008, 'and': 0x2009, 'xor': 0x200A, 'or': 0x200B,
                   'extu.b': 0x600C, 'extu.w': 0x600D, 'exts.b': 0x600E, 'exts.w': 0x600F,
                   'not': 0x6007, 'mulu.w': 0x200E, 'muls.w': 0x200F}
        r0_imm = {'cmp/eq': 0x8800, 'tst': 0xC800, 'and': 0xC900, 'xor': 0xCA00, 'or': 0xCB00}
        if mnem == 'add' and lo[0].startswith('#'):
            return w16(0x7000 | reg(lo[1]) << 8 | imm8(o[0][1:]))
        if mnem in r0_imm and lo[0].startswith('#'):
            assert lo[1] == 'r0'
            signed = mnem == 'cmp/eq'
            return w16(r0_imm[mnem] | imm8(o[0][1:], signed=signed))
        if mnem in two_reg:
            return w16(two_reg[mnem] | reg(lo[1]) << 8 | reg(lo[0]) << 4)

        if mnem in ('swap.b', 'swap.w', 'neg'):
            op = {'swap.b': 0x6008, 'swap.w': 0x6009, 'neg': 0x600B}[mnem]
            return w16(op | reg(lo[1]) << 8 | reg(lo[0]) << 4)
        if mnem in ('shad', 'shld'):
            op = {'shad': 0x400C, 'shld': 0x400D}[mnem]
            return w16(op | reg(lo[1]) << 8 | reg(lo[0]) << 4)

        one_reg = {'shar': 0x4021, 'cmp/pz': 0x4011, 'cmp/pl': 0x4015, 'movt': 0x0029, 'dt': 0x4010,
                   'shll': 0x4000, 'shll2': 0x4008, 'shll8': 0x4018, 'shll16': 0x4028,
                   'shlr': 0x4001, 'shlr2': 0x4009, 'shlr8': 0x4019, 'shlr16': 0x4029, 'shal': 0x4020}
        if mnem in one_reg:
            return w16(one_reg[mnem] | reg(lo[0]) << 8)

        if mnem in ('jmp', 'jsr'):
            m = re.match(r'^@(r\d+)$', lo[0])
            return w16((0x402B if mnem == 'jmp' else 0x400B) | reg(m.group(1)) << 8)

        br8 = {'bt': 0x8900, 'bf': 0x8B00, 'bt/s': 0x8D00, 'bf/s': 0x8F00}
        if mnem in br8:
            return w16(br8[mnem] | bdisp8(V(o[0])))
        if mnem in ('bra', 'bsr'):
            return w16((0xA000 if mnem == 'bra' else 0xB000) | bdisp12(V(o[0])))

        raise ValueError(f"unknown mnemonic {mnem}")
