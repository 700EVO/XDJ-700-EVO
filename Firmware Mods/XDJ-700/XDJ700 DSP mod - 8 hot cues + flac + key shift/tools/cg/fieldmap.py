"""fieldmap.py: 700 DJcont ctx offset -> MK2 ctx offset votes from the decompiled paired functions.
Tokens: identifiers / numbers / punctuation; member offsets (+ 0x.. ) masked to OFF; align, pair OFF values."""
import re, sys, json, difflib, collections
SP = sys.argv[1]
def load(f):
    out = {}; cur = None; buf = []
    for l in open(f, errors='replace'):
        m = re.match(r'===== FUN ([0-9a-f]+)', l)
        if m:
            if cur is not None: out[cur] = ''.join(buf)
            cur = int(m.group(1), 16); buf = []; continue
        if cur is not None: buf.append(l)
    if cur is not None: out[cur] = ''.join(buf)
    return out
A, M = load(SP + '/dj/dec700.c'), load(SP + '/dj/decmk2.c')
pairs = json.load(open(sys.argv[2]))['pairs']
TOK = re.compile(r'\+\s*(0x[0-9a-f]+|\d+)\)|[A-Za-z_][A-Za-z0-9_]*|0x[0-9a-f]+|\d+|\S')
def toks(c):
    out, vals = [], []
    for m in TOK.finditer(c):
        if m.group(1):
            out.append('OFF'); vals.append(int(m.group(1), 0))
        else:
            t = m.group(0)
            if re.match(r'^(0x[0-9a-f]+|\d+)$', t): t = 'NUM'
            elif re.match(r'^(PTR_|DAT_|FUN_|LAB_|iVar|uVar|puVar|pcVar|piVar|bVar|sVar|cVar|local_|param_|in_|ppuVar|pbVar|psVar|pdVar|dVar|fVar|lVar|auStack|abStack|aiStack)', t): t = re.sub(r'\d+$', '', t)[:6]
            out.append(t); vals.append(None)
    return out, vals
votes = collections.defaultdict(collections.Counter)
for a7, am, s in pairs:
    if a7 not in A or am not in M: continue
    t7, v7 = toks(A[a7]); tm, vm = toks(M[am])
    sm = difflib.SequenceMatcher(None, t7, tm, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            for i, j in zip(range(i1, i2), range(j1, j2)):
                if t7[i] == 'OFF':
                    votes[v7[i]][vm[j]] += 1
out = {}
for o7 in sorted(votes):
    c = votes[o7]
    top, n = c.most_common(1)[0]
    out[o7] = (top, n, sum(c.values()))
json.dump({str(k): v for k, v in out.items()}, open(SP + '/dj/fieldmap.json', 'w'))
for o7 in sorted(out):
    if 0x100 <= o7 < 0xa9c:
        top, n, tot = out[o7]
        print(f'  700 +{o7:#05x} -> MK2 +{top:#06x}  ({n}/{tot}) {[(hex(k), c) for k, c in votes[o7].most_common(3)]}')
