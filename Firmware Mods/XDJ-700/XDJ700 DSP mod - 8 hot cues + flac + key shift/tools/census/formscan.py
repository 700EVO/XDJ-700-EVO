"""formscan.py <listing> <out.json>: CFG constant propagation over Ghidra SH4 listings (DumpListing format).
Each register holds a set of (value, origins) constants (origins = pcs of the mov #imm / mov.w / mov.l that started the chain),
or TOP. After the fixpoint, every address use is recorded:
  idx   @(r0,Rn) with r0 constant                   -> (pc, value, origins, base reg)
  addp  add Rc,Rn with one side constant, other TOP -> (pc, value, origins)
  disp  @(disp,Rn) where Rn is a known constant (absolute address) -> skipped
Output JSON: {function: [[kind, pc, value, [origins], base], ...]}"""
import re, sys, json, collections
MAXSET = 12
TOP = None
def parse(path):
    funcs = collections.OrderedDict(); cur = None
    for l in open(path):
        if l.startswith('===='):
            cur = l.split()[1]; funcs[cur] = []; continue
        p = l.rstrip('\n').split('\t')
        if cur and len(p) >= 2 and re.match(r'^[0-9a-f]{8}$', p[0]):
            funcs[cur].append((int(p[0], 16), p[1].strip()))
    return funcs
def num(s): return int(s, 0)
BR = re.compile(r'^(bra|bsr|bt|bf|bt/s|bf/s|jmp|jsr|rts|rte|braf|bsrf)\b')
def succs(ins, i, addrs):
    a, t = ins[i]; t = t.lstrip('_')
    m = BR.match(t)
    nxt = ins[i + 1][0] if i + 1 < len(ins) else None
    if not m: return [nxt] if nxt is not None else []
    op = m.group(1)
    tgt = None
    mm = re.search(r'0x([0-9a-f]{8})', t)
    if mm: tgt = int(mm.group(1), 16)
    if op in ('bt', 'bf'): return [x for x in (tgt, nxt) if x is not None and x in addrs]
    return [nxt] if nxt is not None else []          # delayed: the slot comes next; its successors are handled below
def delayed_targets(ins, i, addrs):
    a, t = ins[i]; t = t.lstrip('_'); op = BR.match(t).group(1)
    mm = re.search(r'0x([0-9a-f]{8})', t); tgt = int(mm.group(1), 16) if mm else None
    after = ins[i + 2][0] if i + 2 < len(ins) else None
    if op == 'bra': return [tgt] if tgt in addrs else []
    if op in ('bt/s', 'bf/s'): return [x for x in (tgt, after) if x is not None and x in addrs]
    if op in ('bsr', 'jsr', 'bsrf'): return [after] if after is not None else []
    return []                                          # rts, rte, jmp, braf: leave the function / unknown
def join(a, b):
    if a is TOP or b is TOP: return TOP
    u = {}
    for v, o in list(a) + list(b): u[v] = u.get(v, frozenset()) | o
    if len(u) > MAXSET: return TOP
    return frozenset((v, o) for v, o in u.items())
def jstate(s1, s2):
    out = {}
    for r in set(s1) | set(s2):
        out[r] = join(s1.get(r, TOP), s2.get(r, TOP)) if r in s1 and r in s2 else TOP
    return out
CLOB = ['r%d' % i for i in range(8)]
def transfer(st, a, t, pool):
    t = t.lstrip('_')
    st = dict(st)
    m = re.match(r'mov #(-?0x[0-9a-f]+|-?\d+),(r\d+)$', t)
    if m: st[m.group(2)] = frozenset([(num(m.group(1)), frozenset([a]))]); return st
    m = re.match(r'mov\.w 0x[0-9a-f]+,(r\d+) ; \[[0-9a-f]+\]=([0-9a-f]+)', t)
    if m:
        v = int(m.group(2)[-4:], 16); v = v - 0x10000 if v & 0x8000 else v
        st[m.group(1)] = frozenset([(v, frozenset([a]))]); return st
    m = re.match(r'mov\.l 0x[0-9a-f]+,(r\d+) ; \[[0-9a-f]+\]=([0-9a-f]+)', t)
    if m: st[m.group(1)] = frozenset([(int(m.group(2), 16), frozenset([a]))]); return st
    m = re.match(r'(shll2|shll8|shll16|shll|shal|add #(-?0x[0-9a-f]+|-?\d+),) ?(r\d+)$', t.replace('add #', 'add #').replace(',r', ', r') if False else t)
    m = re.match(r'(shll2|shll8|shll16|shll|shal) (r\d+)$', t)
    if m:
        r = m.group(2); k = {'shll2': 2, 'shll8': 8, 'shll16': 16, 'shll': 1, 'shal': 1}[m.group(1)]
        if st.get(r) is not TOP and r in st: st[r] = frozenset(((v << k) & 0xffffffff if v >= 0 else v << k, o) for v, o in st[r])
        else: st[r] = TOP
        return st
    m = re.match(r'add #(-?0x[0-9a-f]+|-?\d+),(r\d+)$', t)
    if m:
        r = m.group(2); k = num(m.group(1))
        st[r] = frozenset((v + k, o) for v, o in st[r]) if st.get(r) is not TOP and r in st else TOP
        return st
    m = re.match(r'mov (r\d+),(r\d+)$', t)
    if m: st[m.group(2)] = st.get(m.group(1), TOP); return st
    m = re.match(r'add (r\d+),(r\d+)$', t)
    if m:
        s, d = m.groups(); cs, cd = st.get(s, TOP), st.get(d, TOP)
        if cs is not TOP and cd is not TOP:
            u = {}
            for v1, o1 in cs:
                for v2, o2 in cd: u[v1 + v2] = u.get(v1 + v2, frozenset()) | o1 | o2
            st[d] = frozenset(u.items()) if len(u) <= MAXSET else TOP
        else: st[d] = TOP
        return st
    if re.match(r'(jsr|bsr|bsrf)\b', t):
        return st                                      # the clobber happens after the delay slot (see analyse)
    m = re.match(r'\S+ .*,(r\d+)$', t)
    if m and not re.match(r'(cmp|tst|mov\.[bwl] r\d+,@|mov\.[bwl] r\d+,@)', t): st[m.group(1)] = TOP
    m = re.search(r'@(r\d+)\+', t)
    if m: st[m.group(1)] = TOP
    m = re.search(r'@-(r\d+)', t)
    if m: st[m.group(1)] = TOP
    if re.match(r'(sts|stc)\b', t):
        m = re.search(r',(r\d+)$', t)
        if m: st[m.group(1)] = TOP
    return st
def analyse(ins):
    addrs = {a: i for i, (a, t) in enumerate(ins)}
    succ = collections.defaultdict(list)
    for i, (a, t) in enumerate(ins):
        tt = t.lstrip('_')
        if BR.match(tt) and BR.match(tt).group(1) not in ('bt', 'bf'):
            if i + 1 < len(ins): succ[a].append(ins[i + 1][0])
            for x in delayed_targets(ins, i, addrs): succ[ins[i + 1][0] if i + 1 < len(ins) else a].append(x)
        elif not (i > 0 and BR.match(ins[i - 1][1].lstrip('_')) and BR.match(ins[i - 1][1].lstrip('_')).group(1) not in ('bt', 'bf')):
            succ[a] += succs(ins, i, addrs)
    IN = {ins[0][0]: {}} if ins else {}
    work = [ins[0][0]] if ins else []
    OUT = {}
    it = 0
    while work and it < 200000:
        it += 1
        a = work.pop()
        i = addrs[a]
        o = transfer(IN.get(a, {}), a, ins[i][1], None)
        if i > 0 and re.match(r'(jsr|bsr|bsrf)\b', ins[i - 1][1].lstrip('_')):
            o = dict(o)
            for r in CLOB: o[r] = TOP
        OUT[a] = o
        for s in succ[a]:
            if s not in addrs: continue
            if s not in IN: IN[s] = o; work.append(s)
            else:
                j = jstate(IN[s], o)
                if j != IN[s]: IN[s] = j; work.append(s)
    res = []
    for a, t in ins:
        if a not in IN: continue
        st = IN[a]; tt = t.lstrip('_')
        m = re.search(r'@\(r0,(r\d+)\)', tt)
        if m and st.get('r0', TOP) is not TOP and 'r0' in st:
            for v, o in st['r0']: res.append(['idx', a, v, sorted(o), m.group(1)])
        m = re.match(r'add (r\d+),(r\d+)$', tt)
        if m:
            s, d = m.groups(); cs, cd = st.get(s, TOP), st.get(d, TOP)
            one = cs if (cs is not TOP and cd is TOP) else cd if (cd is not TOP and cs is TOP) else None
            if one:
                for v, o in one: res.append(['addp', a, v, sorted(o), d])
    return res
funcs = parse(sys.argv[1])
out = {f: analyse(ins) for f, ins in funcs.items()}
json.dump(out, open(sys.argv[2], 'w'))
print('functions', len(out), 'uses', sum(len(v) for v in out.values()))
