import json, sys, collections, re
fs = json.load(open(sys.argv[1]))
ARR = [('head', 0, 0x44c), ('rec1', 0x44c, 0x5ec), ('rec2', 0x5ec, 0x78c), ('a8', 0x78c, 0x7b4), ('B1', 0x7b4, 0x8c4), ('B2', 0x8c4, 0x9d4), ('tail', 0x9d4, 0xa9c)]
def cls(v):
    for n, lo, hi in ARR:
        if lo <= v < hi: return n
lines = {}
for l in open('ghidra/ctx_listing.txt'):
    p = l.rstrip('\n').split('\t')
    if len(p) >= 2 and re.match(r'^[0-9a-f]{8}$', p[0]): lines[int(p[0], 16)] = p[1].strip()
org = collections.defaultdict(lambda: collections.defaultdict(set))
ofun = {}
for f, L in fs.items():
    for k, pc, v, o, b in L:
        if b == 'r15': continue
        c = cls(v)
        if c is None: continue
        for x in o:
            org[x][c].add((k, pc, v)); ofun[x] = f
arrays = {'rec1', 'rec2', 'a8', 'B1', 'B2'}
combo = collections.Counter(); conflicts = []
kinds = collections.Counter()
for x, d in org.items():
    cs = set(d)
    if not cs & arrays: continue
    combo[tuple(sorted(cs))] += 1
    kinds[lines.get(x, '?').lstrip('_').split()[0]] += 1
    if len(cs) > 1: conflicts.append((x, sorted(cs)))
print('origins touching arrays:', sum(combo.values()))
for k, v in combo.most_common(): print('  ', k, v)
print('origin instruction kinds:', dict(kinds))
print('conflicts:', len(conflicts))
for x, cs in sorted(conflicts)[:40]:
    print('  %08x %-14s %-28s %s' % (x, ofun[x], lines.get(x, '?')[:28], cs))
json.dump({'%08x' % x: {c: sorted([list(t) for t in s]) for c, s in d.items()} for x, d in org.items()}, open('ghidra/origins.json', 'w'))
