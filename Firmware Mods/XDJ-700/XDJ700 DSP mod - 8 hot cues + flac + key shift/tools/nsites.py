"""Inventory of MK2 engine instructions carrying N'=9-flavoured immediates, with the paired 700 instruction or, when unpaired,
the 700 instructions between the nearest paired anchors."""
import re,difflib,sys
def load(p):
    rows=[]
    for l in open(p):
        if '\t' not in l: continue
        a,t=l.rstrip('\n').split('\t',1)
        if t.startswith('<fetch'): continue
        rows.append((int(a,16),re.sub(r' \|\| nop \d','',t).strip()))
    return rows
A=load('c6xbuild/dsp700_hw.dis'); B=load('c6xbuild/mk2_hw.dis')
num=re.compile(r'(?<![a-z0-9])(-?\d+|0x[0-9a-f]+)(?![a-z0-9])')
def key(t):
    if t.startswith('||'): t=t[2:].strip()
    return None if re.fullmatch(r'nop \d',t) else num.sub('K',t)
Ak=[key(t) for _,t in A]; Bk=[key(t) for _,t in B]
ia=[i for i,k in enumerate(Ak) if k]; ib=[i for i,k in enumerate(Bk) if k]
An=[Ak[i] for i in ia]; Bn=[Bk[i] for i in ib]
sm=difflib.SequenceMatcher(None,An,Bn,autojunk=False)
blocks=[b for b in sm.get_matching_blocks() if b.size>=6]
pairs=[]
for b in blocks:
    for k in range(b.size): pairs.append((ia[b.a+k],ib[b.b+k]))
ends=[(0,0,0)]+[(b.a,b.b,b.size) for b in blocks]+[(len(An),len(Bn),0)]
for (a1,b1,s1),(a2,b2,s2) in zip(ends,ends[1:]):
    ga=(a1+s1,a2); gb=(b1+s1,b2)
    if ga[1]-ga[0]<2 or gb[1]-gb[0]<2 or (ga[1]-ga[0])*(gb[1]-gb[0])>4_000_000: continue
    sm2=difflib.SequenceMatcher(None,An[ga[0]:ga[1]],Bn[gb[0]:gb[1]],autojunk=False)
    for b in sm2.get_matching_blocks():
        if b.size>=2:
            for k in range(b.size): pairs.append((ia[ga[0]+b.a+k],ib[gb[0]+b.b+k]))
pairs.sort()
b2a={j:i for i,j in pairs}
NSET={'9','10','19','20','18','23','-10','-144','-160','432','480','960','720','160','1320','-1320','360','392','424','456','488','1548','1580','1612','1644','1676','2736','2800','1350','21','22','17','13'}
out=[]
for j,(pb,tb) in enumerate(B):
    if not (0xc0030000<=pb<0xc004c000): continue
    t=tb[2:].strip() if tb.startswith('||') else tb
    if '*+b14(' in t or re.search(r'bnop|addkpc|callp|^b \.|mvkh|spkernel|sploop|spmask|^\[!?[ab]\d\] b ',t): continue
    m=re.search(r'^(?:\[!?[ab]\d\] )?(cmp\w+|add|sub|mvk|addk|mpy|subaw|addaw)\s\.[LSDM][12]X?\s(-?\d+),',t)
    if not (m and m.group(2) in NSET): continue
    if j in b2a:
        i=b2a[j]; out.append('%08x %-40s <-> %08x %s'%(pb,t,A[i][0],A[i][1]))
    else:
        # anchors
        jp=j-1
        while jp>=0 and jp not in b2a: jp-=1
        jn=j+1
        while jn<len(B) and jn not in b2a: jn+=1
        lo=b2a.get(jp); hi=b2a.get(jn)
        gap=''
        if lo is not None and hi is not None and hi-lo<=14:
            gap=' | 700 gap: '+' ; '.join('%08x %s'%(A[k][0],A[k][1]) for k in range(lo+1,hi))
        elif lo is not None:
            gap=' | 700 after %08x (gap %s)'%(A[lo][0], 'big' if hi is None else hi-lo)
        out.append('%08x %-40s UNPAIRED%s'%(pb,t,gap))
open('nsites.txt','w').write('\n'.join(out)+'\n')
print(len(out),'MK2 N-flavoured sites;',sum(1 for o in out if 'UNPAIRED' in o),'unpaired')
