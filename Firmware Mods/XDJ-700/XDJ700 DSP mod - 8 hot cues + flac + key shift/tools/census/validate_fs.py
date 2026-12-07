import re, json, sys, collections
fs = json.load(open(sys.argv[1])); CTX = int(sys.argv[3], 16)
import bisect
fr = sorted((int(l.split()[1], 16), int(l.split()[2], 16), l.split()[3]) for l in open('ghidra/700_funcs.txt'))
los = [x[0] for x in fr]
def fn(pc):
    i = bisect.bisect_right(los, pc) - 1
    return fr[i][2] if i >= 0 and fr[i][0] <= pc <= fr[i][1] else None
OLD = 0x09d24340
uses = collections.defaultdict(list); fuses = collections.defaultdict(list)
for f, L in fs.items():
    for k, pc, v, o, b in L:
        if OLD <= v < OLD + 0xa9c: v -= OLD
        if k == 'idx': uses[pc].append(v)
        fuses[f].append(v)
ARR = [('rec1', 0x44c, 0x5ec, 0x68), ('rec2', 0x5ec, 0x78c, 0x68), ('a8', 0x78c, 0x7b4, 8), ('B1', 0x7b4, 0x8c4, 0x44), ('B2', 0x8c4, 0x9d4, 0x44)]
def arr(o):
    for n, lo, hi, st in ARR:
        if lo <= o < hi: return n, st
ok = bad = nocov = 0; badl = []
seen = set()
for l in open(sys.argv[2], errors='replace'):
    m = re.match(r'(RWATCHU|SWATCHU) ea=([0-9a-f]+) op=([0-9a-f]+) pc=([0-9a-f]+)', l)
    if not m: continue
    o = int(m.group(2), 16) - CTX; op = int(m.group(3), 16); pc = int(m.group(4), 16)
    a = arr(o)
    if not a: continue
    r0form = (op >> 12 == 0 and (op & 0xf) in (4, 5, 6, 0xc, 0xd, 0xe, 7)) or (op >> 12 == 0xf and (op & 0xf) in (6, 7))
    if not r0form or (pc, o) in seen: continue
    seen.add((pc, o))
    match = lambda vs: any((o - v) >= 0 and (o - v) % a[1] == 0 and (o - v) // a[1] < 4 for v in vs)
    if pc in uses and match(uses[pc]): ok += 1; continue
    if match(fuses.get(fn(pc), [])): ok += 1; continue
    if pc not in uses: nocov += 1; badl.append(('nouse', '%08x' % pc, '%#x' % o, fn(pc))); continue
    if False: ok += 1
    else: bad += 1; badl.append(('mismatch', '%08x' % pc, '%#x' % o, [hex(v) for v in uses[pc]]))
print('ok', ok, 'mismatch', bad, 'pc without use', nocov)
for x in badl[:30]: print(x)
