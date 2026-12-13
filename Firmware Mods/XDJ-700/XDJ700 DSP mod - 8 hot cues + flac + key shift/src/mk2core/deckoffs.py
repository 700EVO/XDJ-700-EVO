"""deckoffs.py: the "deck base + fixed offset" sites of the copied MK2 code.

The copied MK2 engine reaches the deck / link context (MK2 0x0c7a30fc, the 700's 0x0a8bcdfc: manual.MANUAL_GLOB) through
a literal holding the base (or an address inside it) plus an offset built in a register (`mov #22,r0 ; shll8 r0 ;
add #44,r0 ; mov.w @(r0,r8),r1`) or a displacement.  The transplant relocates the literal, never the offset, and the two
layouts agree only below ~0x1400 (from there the 700's fields lie +0x14 or -0x28 away from the MK2's).  This module
finds every such access by a register-constant scan of a function and compares three views of one site:
  MK2     the stock MK2 function, MK2 base
  ours    the copy in the built app (its relocated literals), 700 base
  700     the 700 twin function (pairing.py), 700 base, sites aligned in order
A per-function scan (no full data flow): constants and base pointers are tracked per register along the code; a branch
target forgets everything but the registers whose every definition in the function loads the same base literal, a call
forgets r0..r7.  It only ever misses a site (an offset it cannot follow), it never invents one.
Used by verify_transplant.py (the census check) and printable: `python3 -I deckoffs.py <app> <app.syms.json>`."""
import difflib, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, COPY

BASE = {'mk2': 0x0c7a30fc, '700': 0x0a8bcdfc}
SPAN = 0x1900                 # the object: up to MK2 +0x187c (0x0c7a4978, the last field the copied code names)
HIGH = 0x1400                 # the layouts agree below this offset


def _s8(x):
    return x - 0x100 if x & 0x80 else x


def _branch_targets(u16, lo, hi, skip=frozenset()):
    t = set()
    for a in range(lo, hi, 2):
        if a in skip:
            continue
        op = u16(a)
        h = op >> 12
        if h == 0x8 and (op >> 8) & 0xf in (0x9, 0xb, 0xd, 0xf):
            t.add(a + 4 + 2 * _s8(op & 0xff))
        elif h in (0xa, 0xb):
            d = op & 0xfff
            t.add(a + 4 + 2 * (d - 0x1000 if d & 0x800 else d))
    return t


def scan(u16, u32, lo, hi, base, skip=frozenset(), targets=None):
    """sites of the function lo..hi (code halfwords; `skip` = its literal pool halfwords) that access base + offset,
    offset in 0..SPAN: [(pc, 'ld' | 'st', size, offset, lit)] (lit: the offset of the literal the base register was
    loaded from: 0 = the object's base, else a field address the transplant maps by itself); `targets`: the branch targets (default: found in the code)"""
    def lit_reg(op, a):
        return (a & ~3) + 4 + 4 * (op & 0xff)

    def in_obj(v):
        return base <= v < base + SPAN

    # registers whose every definition loads the same in-object literal: they keep that value across labels
    defs = {}
    for a in range(lo, hi, 2):
        if a in skip:
            continue
        op = u16(a)
        n = (op >> 8) & 0xf
        w = _writes(op)
        for r in w:
            if op >> 12 == 0xd and r == n and in_obj(u32(lit_reg(op, a))):
                defs.setdefault(r, set()).add(u32(lit_reg(op, a)))
            else:
                defs.setdefault(r, set()).add(None)
    stable = {r: next(iter(v)) - base for r, v in defs.items() if len(v) == 1 and None not in v}
    tg = _branch_targets(u16, lo, hi, skip) if targets is None else targets
    R = {}                    # r -> ('d', offset, literal's offset) | ('c', value)
    sites = []
    pend = None               # a delayed branch's effect, applied after its slot

    def site(kind, size, rb, extra):
        v = R.get(rb)
        if v and v[0] == 'd':
            off = v[1] + extra
            if 0 <= off < SPAN:
                sites.append((pc, kind, size, off, v[2]))

    def site_idx(kind, size, rn):
        a_, b_ = R.get(0), R.get(rn)
        if a_ and b_:
            if a_[0] == 'd' and b_[0] == 'c':
                a_, b_ = b_, a_
            if a_[0] == 'c' and b_[0] == 'd' and 0 <= b_[1] + a_[1] < SPAN:
                sites.append((pc, kind, size, b_[1] + a_[1], b_[2]))

    for pc in range(lo, hi, 2):
        if pc in skip:
            continue
        if pc in tg:
            R = {r: ('d', o, o) for r, o in stable.items() if _defined_before(r, pc, lo, u16, skip)}
        op = u16(pc)
        h, n, m, lo4 = op >> 12, (op >> 8) & 0xf, (op >> 4) & 0xf, op & 0xf
        new = {}
        # accesses
        if h == 0x0 and lo4 in (4, 5, 6):
            site_idx('st', 1 << (lo4 - 4), n)
        elif h == 0x0 and lo4 in (0xc, 0xd, 0xe):
            site_idx('ld', 1 << (lo4 - 0xc), m)
        elif h == 0x1:
            site('st', 4, n, 4 * lo4)
        elif h == 0x2 and lo4 in (0, 1, 2):
            site('st', 1 << lo4, n, 0)
        elif h == 0x5:
            site('ld', 4, m, 4 * lo4)
        elif h == 0x6 and lo4 in (0, 1, 2, 4, 5, 6):
            site('ld', 1 << (lo4 & 3), m, 0)
        elif h == 0x8 and n in (0, 1):
            site('st', 1 << n, m, lo4 << n)
        elif h == 0x8 and n in (4, 5):
            site('ld', 1 << (n - 4), m, lo4 << (n - 4))
        elif h == 0xf and lo4 in (6, 7):
            site_idx('ld' if lo4 == 6 else 'st', 4, m if lo4 == 6 else n)
        elif h == 0xf and lo4 in (8, 0xa):
            site('ld' if lo4 == 8 else 'st', 4, m if lo4 == 8 else n, 0)
        # register values
        if h == 0xd:
            v = u32(lit_reg(op, pc))
            new[n] = ('d', v - base, v - base) if in_obj(v) else ('c', v)
        elif h == 0x9:
            v = u16(pc + 4 + 2 * (op & 0xff))
            new[n] = ('c', (v - 0x10000 if v & 0x8000 else v) & 0xffffffff)
        elif h == 0xe:
            new[n] = ('c', _s8(op & 0xff) & 0xffffffff)
        elif h == 0x7:
            v = R.get(n)
            if v and v[0] == 'c':
                new[n] = ('c', (v[1] + _s8(op & 0xff)) & 0xffffffff)
            else:
                new[n] = ('d', v[1] + _s8(op & 0xff), v[2]) if v else None
        elif h == 0x6 and lo4 == 3:
            new[n] = R.get(m)
        elif h == 0x6 and lo4 in (0xc, 0xd, 0xe, 0xf):
            v = R.get(m)
            if v and v[0] == 'c':
                x = v[1]
                x = {0xc: x & 0xff, 0xd: x & 0xffff, 0xe: (_s8(x & 0xff)) & 0xffffffff,
                     0xf: ((x & 0xffff) - 0x10000 if x & 0x8000 else x & 0xffff) & 0xffffffff}[lo4]
                new[n] = ('c', x)
            else:
                new[n] = None
        elif h == 0x3 and lo4 == 0xc:
            a_, b_ = R.get(n), R.get(m)
            if a_ and b_ and {a_[0], b_[0]} == {'c'}:
                new[n] = ('c', (a_[1] + b_[1]) & 0xffffffff)
            elif a_ and b_ and {a_[0], b_[0]} == {'c', 'd'}:
                d_, c_ = (a_, b_) if a_[0] == 'd' else (b_, a_)
                new[n] = ('d', d_[1] + (c_[1] - 0x100000000 if c_[1] & 0x80000000 else c_[1]), d_[2])
            else:
                new[n] = None
        elif h == 0x4 and op & 0xff in (0x00, 0x08, 0x18, 0x28, 0x01, 0x09, 0x19, 0x29):
            v = R.get(n)
            sh = {0x00: 1, 0x08: 2, 0x18: 8, 0x28: 16, 0x01: -1, 0x09: -2, 0x19: -8, 0x29: -16}[op & 0xff]
            new[n] = ('c', ((v[1] << sh) if sh > 0 else (v[1] >> -sh)) & 0xffffffff) if v and v[0] == 'c' else None
        for r in _writes(op):
            if r not in new:
                new[r] = None
        for r, v in new.items():
            if v is None or (v[0] == 'd' and not 0 <= v[1] < 0x10000):
                R.pop(r, None)
            else:
                R[r] = v
        # control flow (after the delay slot)
        if pend is not None:
            if pend == 'call':
                for r in range(8):
                    R.pop(r, None)
            else:
                R = {}
            pend = None
        elif h == 0xb or (h == 0x4 and op & 0xff == 0x0b) or (h == 0x0 and op & 0xff == 0x03):
            pend = 'call'
        elif h == 0xa or (h == 0x4 and op & 0xff == 0x2b) or op in (0x000b, 0x002b) or (h == 0x0 and op & 0xff == 0x23):
            pend = 'jump'
    return sites


def _defined_before(r, pc, lo, u16, skip):
    """a stable register is known at a label only once its (single) defining load lies before it"""
    for a in range(lo, pc, 2):
        if a in skip:
            continue
        op = u16(a)
        if op >> 12 == 0xd and (op >> 8) & 0xf == r:
            return True
    return False


def _writes(op):
    """the general registers op writes (a superset is safe: it only forgets)"""
    h, n, m, lo4 = op >> 12, (op >> 8) & 0xf, (op >> 4) & 0xf, op & 0xf
    lb = op & 0xff
    if h == 0x0:
        if lo4 in (0xc, 0xd, 0xe) or lb in (0x02, 0x12, 0x22, 0x32, 0x42, 0x0a, 0x1a, 0x2a, 0x5a, 0x6a, 0x29, 0x82,
                                              0x92, 0xa2, 0xb2, 0xc2, 0xd2, 0xe2, 0xf2, 0x3a, 0xfa):
            return (n,)
        return ()
    if h == 0x1:
        return ()
    if h == 0x2:
        if lo4 in (4, 5, 6, 9, 0xa, 0xb, 0xd):
            return (n,)
        return ()
    if h == 0x3:
        return () if lo4 in (0, 2, 3, 5, 6, 7, 0xd) else (n,)
    if h == 0x4:
        if lb in (0x0b, 0x2b, 0x15, 0x11, 0x1b, 0x0e, 0x1e, 0x2e, 0x3e, 0x4e, 0x0a, 0x1a, 0x2a, 0x5a, 0x6a, 0xfa):
            return ()
        if lo4 in (6, 7):
            return (n,)          # @Rm+ (the register field is n here)
        if lo4 == 0xf or lo4 == 0xc or lo4 == 0xd:
            return (n,)          # mac.w (both), shad / shld
        return (n,)
    if h == 0x5:
        return (n,)
    if h == 0x6:
        return (n, m) if lo4 in (4, 5, 6) else (n,)
    if h == 0x7:
        return (n,)
    if h == 0x8:
        return (0,) if n in (4, 5) else ()
    if h in (0x9, 0xd, 0xe):
        return (n,)
    if h == 0xc:
        return (0,) if (op >> 8) & 0xf in (4, 5, 6, 7, 9, 0xa, 0xb) else ()
    if h == 0xf:
        if lo4 == 9:
            return (m,)
        if lo4 == 0xb:
            return (n,)
        return ()
    return ()


def fn_sites(fw, e, base, d=None, at=None):
    """sites of fw's function e (Ghidra bounds, its literal pool halfwords skipped); d / at: read the function's
    bytes from image d (base B) at address `at` instead (the copy in a built app)"""
    f = fw.fn[e]
    lo, hi = f['lo'], f['hi'] + 1
    skip = set()
    for pc, pa, sz, v in f['l']:
        skip.update(range(pa, pa + sz, 2))
    if d is None:
        u16, u32 = fw.u16, fw.u32
        return scan(u16, u32, lo, hi, base, frozenset(skip))
    # (the copy's branch targets are the original's: a hook's own code and literals in the function must not add any)
    tg = _branch_targets(fw.u16, lo, hi, skip)
    sh = at - e
    u16 = lambda a: struct.unpack_from('<H', d, a + sh - B)[0]
    u32 = lambda a: struct.unpack_from('<I', d, a + sh - B)[0]
    return [(pc + sh,) + tuple(t) for pc, *t in scan(u16, u32, lo, hi, base, frozenset(skip), tg)]


def census(fm, f7, pairs, out, C):
    """every site of the copied core functions (COPY span 1, the DJcont module) with an MK2 or ours offset >= HIGH:
    [{mk2_pc, copy_pc, kind, size, mk2, ours, twin, twin_pc}]; mk2 / ours None: the site reaches the object on one
    side only (its literal relocated out of / into it); twin None: no aligned 700 site"""
    twin = {am: a7 for a7, am, s in pairs}
    lo, hi = COPY[0]
    rows = []
    for e in sorted(x for x in fm.fn if lo <= x < hi):
        ce = C(e)
        if ce is None:
            continue
        sm = fn_sites(fm, e, BASE['mk2'])
        so = {pc - (ce - e): s for pc, *s in fn_sites(fm, e, BASE['700'], d=out, at=ce)}
        if not any(s[3] >= HIGH for s in sm) and not any(s[2] >= HIGH for s in so.values()):
            continue
        st = fn_sites(f7, twin[e], BASE['700']) if e in twin else []
        # align MK2 and 700 site lists on (kind, size, low offset or 'high')
        key = lambda s: (s[1], s[2], s[3] if s[3] < HIGH else 'high')
        mt = {}
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [key(s) for s in sm], [key(s) for s in st],
                                                          autojunk=False).get_opcodes():
            if op == 'equal' or (op == 'replace' and i2 - i1 == j2 - j1):
                for i, j in zip(range(i1, i2), range(j1, j2)):
                    mt[i] = st[j]
        seen = set()
        for i, s_m in enumerate(sm):
            s_o = so.get(s_m[0])
            seen.add(s_m[0])
            if s_m[3] < HIGH and (s_o is None or s_o[2] < HIGH):
                continue
            t = mt.get(i)
            rows.append({'mk2_pc': s_m[0], 'copy_pc': s_m[0] + (ce - e), 'kind': s_m[1], 'size': s_m[2],
                         'mk2': s_m[3], 'ours': s_o[2] if s_o else None, 'lit': s_m[4],
                         'twin': t[3] if t else None, 'twin_pc': t[0] if t else None})
        for pc, s_o in sorted(so.items()):
            if pc not in seen and s_o[2] >= HIGH:
                rows.append({'mk2_pc': pc, 'copy_pc': pc + (ce - e), 'kind': s_o[0], 'size': s_o[1], 'mk2': None,
                             'ours': s_o[2], 'lit': None, 'twin': None, 'twin_pc': None})
    return rows


if __name__ == '__main__':
    import pairing
    app = open(sys.argv[1], 'rb').read()
    S = json.load(open(sys.argv[2]))
    spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in S['spans'].items()}
    C = lambda a: next((n + (a - lo) for (lo, hi), n in spans.items() if lo <= a < hi), None)
    fm, f7 = FW('mk2'), FW('700')
    pairs, votes = pairing.load(f7, fm)
    h = lambda v: '-' if v is None else hex(v)
    for r in census(fm, f7, pairs, app, C):
        print('MK2 %#x copy %#x %-4s %d  lit +%-6s MK2 +%-6s ours +%-6s 700 twin %s' % (
            r['mk2_pc'], r['copy_pc'], r['kind'], r['size'], h(r['lit']), h(r['mk2']), h(r['ours']),
            ('+%#x at %#x' % (r['twin'], r['twin_pc'])) if r['twin'] is not None else '-'))
