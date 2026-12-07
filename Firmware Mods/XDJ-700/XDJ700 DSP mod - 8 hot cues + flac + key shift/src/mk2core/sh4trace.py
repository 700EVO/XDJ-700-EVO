"""sh4trace.py: recursive-descent walk of SH-4 code (all instructions 16 bit) from a set of entry points: which halfwords
are code, which words are literal-pool data read by `mov.l @(disp,pc)` / `mov.w @(disp,pc)` / pointed at by `mova`, and
every branch and call with its target.  Far jumps `mov.l L,Rn ; jmp @Rn` (the SHC compiler's long branches inside a
function; Ghidra leaves their targets undecoded) are followed through the literal when the load is at most 3
instructions before the jump.  `braf` jump tables are decoded when the SHC idiom is recognised (mova L,r0 right
before; L = 16-bit offsets from the braf + 4, bounded by the first case address), else reported."""
import struct

B = 0x08000000


def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def phys(v):
    return v & 0x1fffffff if v >= 0x80000000 else v


class Trace:
    def __init__(self, data, ranges):
        self.d, self.ranges = data, sorted(ranges)
        self.code = set()          # addresses of decoded instructions
        self.pool32 = {}           # pool word address -> reading pcs
        self.pool16 = {}
        self.mova = {}             # mova pc -> address
        self.branches = []         # (pc, kind, target)
        self.calls = []            # (pc, kind, target or None)
        self.unresolved = []       # (pc, what)
        self.tables = {}           # braf pc -> (table address, [targets])

    def h(self, a):
        return struct.unpack_from('<H', self.d, a - B)[0]

    def w(self, a):
        return struct.unpack_from('<I', self.d, a - B)[0]

    def inside(self, a):
        return any(lo <= a < hi for lo, hi in self.ranges)

    def _lit(self, pc, op):
        if op >> 12 == 0xd:
            a = (pc & ~3) + 4 + (op & 0xff) * 4
            self.pool32.setdefault(a, []).append(pc)
            return a
        if op >> 12 == 0x9:
            a = pc + 4 + (op & 0xff) * 2
            self.pool16.setdefault(a, []).append(pc)
        elif op >> 8 == 0xc7:
            self.mova[pc] = (pc & ~3) + 4 + (op & 0xff) * 4
        return None

    def run(self, entries):
        todo = [e for e in entries if self.inside(e)]
        while todo:
            pc = todo.pop()
            if pc in self.code or not self.inside(pc) or pc & 1:
                continue
            loads = {}             # Rn -> (pc of mov.l, value)
            last_mova = mova_pc = None
            while self.inside(pc):
                if pc in self.code:
                    break
                self.code.add(pc)
                op = self.h(pc)
                n = (op >> 8) & 0xf
                end = delay = False
                a = self._lit(pc, op)
                if a is not None:
                    loads[n] = (pc, self.w(a))
                elif op >> 8 == 0xc7:
                    last_mova = self.mova[pc]; mova_pc = pc
                elif op >> 12 == 0xa:                       # bra
                    t = pc + 4 + sx(op & 0xfff, 12) * 2
                    self.branches.append((pc, 'bra', t)); todo.append(t); end = delay = True
                elif op >> 12 == 0xb:                       # bsr
                    t = pc + 4 + sx(op & 0xfff, 12) * 2
                    self.calls.append((pc, 'bsr', t)); todo.append(t); delay = True
                elif op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):   # bt bf bt/s bf/s
                    t = pc + 4 + sx(op & 0xff, 8) * 2
                    self.branches.append((pc, 'b' + {0x89: 't', 0x8b: 'f', 0x8d: 't/s', 0x8f: 'f/s'}[op >> 8], t))
                    todo.append(t); delay = op >> 8 in (0x8d, 0x8f)
                elif op & 0xf0ff == 0x402b:                 # jmp @Rn
                    l = loads.get(n)
                    if l and pc - l[0] <= 16 and not l[1] & 1:
                        t = phys(l[1]); self.branches.append((pc, 'jmp', t)); todo.append(t)
                    else:
                        self.unresolved.append((pc, 'jmp @r%d' % n))
                    end = delay = True
                elif op & 0xf0ff == 0x400b:                 # jsr @Rn
                    l = loads.get(n)
                    t = phys(l[1]) if l and pc - l[0] <= 8 else None
                    self.calls.append((pc, 'jsr', t)); delay = True
                    if t is not None and self.inside(t):
                        todo.append(t)
                elif op & 0xf0ff == 0x0023:                 # braf Rn
                    tb = self._table(pc, last_mova if last_mova and pc - mova_pc <= 8 else None)
                    if tb:
                        self.tables[pc] = tb; todo.extend(tb[1])
                    else:
                        self.unresolved.append((pc, 'braf r%d' % n))
                    end = delay = True
                elif op & 0xf0ff == 0x0003:                 # bsrf Rn
                    self.unresolved.append((pc, 'bsrf r%d' % n)); delay = True
                elif op in (0x000b, 0x002b):                # rts / rte
                    end = delay = True
                if delay:
                    pc += 2
                    self.code.add(pc)
                    self._lit(pc, self.h(pc))
                if end:
                    break
                pc += 2
        return self

    def _table(self, pc, mova):
        if mova is None or not (pc < mova <= pc + 0x400):
            return None
        out = []
        a = mova
        bound = None
        while self.inside(a) and len(out) < 512:
            if bound is not None and a >= bound:
                break
            off = struct.unpack_from('<h', self.d, a - B)[0]
            t = pc + 4 + off
            if t & 1 or not self.inside(t):
                break
            out.append(t)
            ahead = [x for x in out if x > mova]
            bound = min(ahead) if ahead else None
            a += 2
        return (mova, out) if out else None
