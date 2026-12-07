"""Minimal two-pass SH-4 (little-endian) assembler for small firmware patches.

Supports the instruction subset used by the XDJ-700 beat jump mod, labels,
PC-relative literal loads (mov.l/mov.w/mova label), .align/.long/.word/.byte.
Every encoding is cross-checked against capstone in build_mod.py.
"""
import re

REG = re.compile(r'^r(1[0-5]|[0-9])$')


def reg(s):
    m = REG.match(s.strip().lower())
    if not m:
        raise ValueError(f"bad register {s!r}")
    return int(m.group(1))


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
        expr = expr.strip()
        env = dict(self.symbols)
        env.update(labels)
        tokens = re.findall(r'[A-Za-z_.][A-Za-z0-9_.]*|0x[0-9a-fA-F]+|\d+|[-+*()]', expr)
        out = []
        for t in tokens:
            if re.match(r'^[A-Za-z_.]', t):
                if t not in env:
                    raise KeyError(t)
                out.append(str(env[t]))
            else:
                out.append(t)
        return int(eval(''.join(out), {'__builtins__': {}}))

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
            return b''.join((V(o) & 0xffffffff).to_bytes(4, 'little') for o in ops)
        if mnem == '.word':
            return b''.join((V(o) & 0xffff).to_bytes(2, 'little') for o in ops)
        if mnem == '.byte':
            return bytes(V(o) & 0xff for o in ops)

        def imm8(e, signed=True):
            v = V(e)
            if signed:
                assert -128 <= v <= 127, f"imm8 out of range: {e}={v}"
            else:
                assert 0 <= v <= 255, f"uimm8 out of range: {e}={v}"
            return v & 0xff

        def bdisp8(target):
            d = (target - (pc + 4))
            assert d % 2 == 0 and -256 <= d <= 254, f"branch out of range at {pc:#x}"
            return (d // 2) & 0xff

        def bdisp12(target):
            d = (target - (pc + 4))
            assert d % 2 == 0 and -4096 <= d <= 4094, f"branch out of range at {pc:#x}"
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

        two_reg = {'mul.l': 0x0007, 'dmulu.l': 0x3005, 'addc': 0x300E, 'add': 0x300C, 'sub': 0x3008, 'cmp/eq': 0x3000,
                   'cmp/hs': 0x3002, 'cmp/ge': 0x3003, 'cmp/hi': 0x3006, 'cmp/gt': 0x3007,
                   'tst': 0x2008, 'and': 0x2009, 'xor': 0x200A, 'or': 0x200B,
                   'extu.b': 0x600C, 'extu.w': 0x600D, 'exts.b': 0x600E, 'exts.w': 0x600F,
                   'neg': 0x600B, 'not': 0x6007, 'swap.w': 0x6009, 'swap.b': 0x6008, 'shad': 0x400C,
                   'shld': 0x400D, 'mulu.w': 0x200E, 'muls.w': 0x200F}   # (Key Shift: neg .. muls.w added)
        r0_imm = {'cmp/eq': 0x8800, 'tst': 0xC800, 'and': 0xC900, 'xor': 0xCA00, 'or': 0xCB00}
        if mnem == 'add' and lo[0].startswith('#'):
            return w16(0x7000 | reg(lo[1]) << 8 | imm8(o[0][1:]))
        if mnem in r0_imm and lo[0].startswith('#'):
            assert lo[1] == 'r0'
            signed = mnem == 'cmp/eq'
            return w16(r0_imm[mnem] | imm8(o[0][1:], signed=signed))
        if mnem in two_reg:
            return w16(two_reg[mnem] | reg(lo[1]) << 8 | reg(lo[0]) << 4)

        one_reg = {'cmp/pz': 0x4011, 'cmp/pl': 0x4015, 'movt': 0x0029, 'dt': 0x4010,
                   'shll': 0x4000, 'shll2': 0x4008, 'shll8': 0x4018, 'shll16': 0x4028,
                   'shlr': 0x4001, 'shlr2': 0x4009, 'shlr8': 0x4019, 'shlr16': 0x4029,
               'shar': 0x4021, 'shal': 0x4020}   # (Key Shift: shar, shal added)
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
