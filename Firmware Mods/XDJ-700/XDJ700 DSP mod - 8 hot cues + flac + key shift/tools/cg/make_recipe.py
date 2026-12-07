"""tools/cg/make_recipe.py <cg700.jsonl.gz> <cgmk2.jsonl.gz> : turn the Ghidra call graphs (CallGraph.java output) into the
static recipes tools/cg/cg{700,mk2}.recipe.gz that fw.py reads: per function entry, body min / max,
size, callees and the literal loads as [pc, pool address, size] only - the literal VALUES are left out (they are firmware
bytes) and fw.py reads them from the extracted app (size 4: u32 LE, size 2: u16 LE zero-extended, as Ghidra recorded them;
this script asserts that rule against the app for every literal before writing).  The build never needs Ghidra.
usage: make_recipe.py <cg700.jsonl.gz> <cgmk2.jsonl.gz> (the apps from fw.APP)"""
import gzip, json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src', 'mk2core'))
from fw import APP, B, lit_value
for tag, src in (('700', sys.argv[1]), ('mk2', sys.argv[2])):
    d = open(APP[tag], 'rb').read()
    out = []
    for line in gzip.open(src, 'rt'):
        r = json.loads(line)
        for pc, pa, sz, v in r['l']:
            assert lit_value(d, pa, sz) == v, (tag, hex(pc), hex(pa))
        r['l'] = [[pc, pa, sz] for pc, pa, sz, v in r['l']]
        out.append(json.dumps(r, separators=(',', ':')))
    with gzip.GzipFile(os.path.join(HERE, f'cg{tag}.recipe.gz'), 'wb', mtime=0) as f:
        f.write(('\n'.join(out) + '\n').encode())
    print(tag, len(out), 'functions')
