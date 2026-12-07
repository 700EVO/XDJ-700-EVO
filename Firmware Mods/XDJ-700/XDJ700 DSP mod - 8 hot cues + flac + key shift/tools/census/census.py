"""census.py <err.log> <funcs.txt> <out>: summarise RWATCHU/SWATCHU lines: per ctx region, the functions (with PCs) that read/write
it. Regions: MidManager ctx parts and the audio buffer area."""
import re, sys, bisect, collections
CTX = 0x09d24340
REG = [('ctx.head', 0, 0x44c), ('rec', 0x44c, 0x78c), ('a8', 0x78c, 0x7b4), ('B', 0x7b4, 0x9d4), ('ctx.tail', 0x9d4, 0xb1c)]
fr = []
for l in open(sys.argv[2]):
    e, lo, hi, name = l.split()[:4]
    fr.append((int(lo, 16), int(hi, 16), int(e, 16), name))
fr.sort(); los = [x[0] for x in fr]
def fn(pc):
    i = bisect.bisect_right(los, pc) - 1
    if i >= 0 and fr[i][0] <= pc <= fr[i][1]: return fr[i][3]
    return 'pc_%08x' % pc
def region(ea):
    o = ea - CTX
    for n, lo, hi in REG:
        if lo <= o < hi: return n, o
    return 'buf', ea - 0x09d2c000
acc = collections.defaultdict(lambda: collections.defaultdict(set))
offs = collections.defaultdict(set)
for l in open(sys.argv[1], errors='replace'):
    m = re.match(r'(RWATCHU|SWATCHU) ea=([0-9a-f]+) op=([0-9a-f]+) pc=([0-9a-f]+)', l)
    if not m: continue
    rw = 'R' if m.group(1)[0] == 'R' else 'W'
    ea, pc = int(m.group(2), 16), int(m.group(4), 16)
    r, o = region(ea)
    acc[r][fn(pc)].add((rw, pc, o))
    offs[r].add(o)
with open(sys.argv[3], 'w') as f:
    for r in [x[0] for x in REG] + ['buf']:
        f.write('#### %s: %d offsets, %d functions\n' % (r, len(offs[r]), len(acc[r])))
        for name in sorted(acc[r]):
            s = acc[r][name]
            o = sorted({x[2] for x in s})
            f.write('  %-22s R%-3d W%-3d offs %s\n' % (name, sum(1 for x in s if x[0] == 'R'), sum(1 for x in s if x[0] == 'W'),
                    ' '.join('%x' % v for v in o[:24]) + (' ...' if len(o) > 24 else '')))
for r in [x[0] for x in REG] + ['buf']:
    print('%-9s %4d offsets %3d functions' % (r, len(offs[r]), len(acc[r])))
