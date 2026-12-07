"""reach.py: which copied MK2 functions the 700 can reach: from the MK2 counterparts of the 700's DJcont entry points
(API calls the 700 deck makes, init, second init), the task entries and the interrupt handler in the copied OS
tables, following the copied code's calls (literal function pointers and bsr) and code pointers it stores."""
import json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, PROJ, COPY, phys
import inventory

# 700 entry -> MK2 counterpart (pairing.py + the two found through their callers; init / second init)
API = {}


def api_pairs(f7, fm):
    import pairing
    pairs, votes = pairing.load(f7, fm)
    p = {a: b for a, b, s in pairs}
    lo, hi = f7.core
    inside = {e for e in f7.fn if lo <= e < hi}
    inb = collections.defaultdict(set)
    for e in f7.fn:
        if e in inside: continue
        for c in f7.callees(e):
            if c in inside: inb[c].add(e)
    out = {}
    for t in inb:
        if t in p: out[t] = p[t]
    out.update({0x08bf1258: 0x093189b0, 0x08c1e2c8: 0x0934a690, 0x08c1fddc: 0x0934bf5c})
    return out, inb


def reachable(fm, tr, roots):
    copied = lambda a: any(lo <= a < hi for lo, hi in COPY)
    # calls per function: literal pointers in its pools + bsr targets (from the trace)
    seen = set(); st = list(roots)
    fns = sorted(e for e in fm.fn if copied(e))
    import bisect
    def owner(a):
        i = bisect.bisect_right(fns, a) - 1
        return fns[i] if i >= 0 else None
    edges = collections.defaultdict(set)
    for a, pcs in tr.pool32.items():
        v = phys(fm.u32(a))
        for pc in pcs:
            o = owner(pc)
            if o is not None: edges[o].add(v)
    for pc, kind, t in tr.calls:
        o = owner(pc)
        if o is not None and t is not None: edges[o].add(t)
    while st:
        e = st.pop()
        if e in seen: continue
        seen.add(e)
        for t in edges[e]:
            if t in fm.fn and t not in seen: st.append(t)
    return seen


if __name__ == '__main__':
    f7, fm = FW('700'), FW('mk2')
    tr, words = inventory.build(fm)
    api, inb = api_pairs(f7, fm)
    roots = set(api.values()) | {0x0934c44e}
    # task / interrupt entries in the copied DJcont OS tables
    for a in range(0x08096ec0, 0x08097170, 4):
        v = phys(fm.u32(a))
        if any(lo <= v < hi for lo, hi in COPY) and not v & 1: roots.add(v)
    # reachability = a trace from the roots only (calls, jumps, and code pointers in the reached code's pools)
    from sh4trace import Trace
    rt = Trace(fm.d, COPY)
    ent = set(roots)
    while True:
        rt.run(sorted(ent))
        new = {phys(rt.w(a)) for a in rt.pool32 if any(lo <= phys(rt.w(a)) < hi for lo, hi in COPY)} - rt.code
        new = {v for v in new if not v & 1} - ent
        if not new: break
        ent |= new
    rcode = rt.code
    R = {e for e in fm.fn if e in rcode}
    copied = [e for e in fm.fn if any(lo <= e < hi for lo, hi in COPY)]
    print('roots', len(roots), 'reachable functions', len(R), 'of which copied', len([e for e in R if e in set(copied)]), 'of', len(copied))
    ext = {w['a'] for w in words if w['cls'] == 'ext'}
    rpool = set(rt.pool32)
    print('reached code bytes', 2 * len(rcode), 'of', 2 * len(tr.code), '; pool words read by reached code', len(rpool), 'of', len(tr.pool32))
    only_unreach = sorted({w['a'] for w in words if w['cls'] in ('ext', 'glob')} - {w['a'] for w in words if w['cls'] in ('ext', 'glob') and w['pool'] in rpool})
    print('outside addresses used ONLY by unreachable copied code:', len(only_unreach))
    print(' ', ' '.join(hex(a) for a in only_unreach))
    json.dump({'reach': sorted(R), 'rpool': sorted(rpool), 'rcode': sorted(rcode), 'api': {str(k): v for k, v in api.items()}}, open(os.path.join(PROJ, 'build', 'mk2core', 'reach.json'), 'w'))
