"""700 vs MK2 DSP alignment, pass 2: global match (blocks>=6) + local re-alignment of the gaps (blocks>=2);
reports folded address pairs and ALL differing immediates incl. unpaired/small mvk."""
import re,sys,difflib,collections
def load(p):
    rows=[]
    for l in open(p):
        if '\t' not in l: continue
        a,t=l.rstrip('\n').split('\t',1)
        t=re.sub(r' \|\| nop \d','',t).strip()
        if t.startswith('||'): t=t[2:].strip()
        if t.startswith('<fetch') or re.fullmatch(r'nop \d',t): continue
        rows.append((int(a,16),t))
    return rows
A=load('c6xbuild/dsp700_hw.dis'); B=load('c6xbuild/mk2_hw.dis')
num=re.compile(r'(?<![a-z0-9])(-?\d+|0x[0-9a-f]+)(?![a-z0-9])')
def norm(t): return num.sub('K',t)
An=[norm(t) for _,t in A]; Bn=[norm(t) for _,t in B]
sm=difflib.SequenceMatcher(None,An,Bn,autojunk=False)
blocks=[b for b in sm.get_matching_blocks() if b.size>=6]
pairs=[]
for b in blocks:
    for k in range(b.size): pairs.append((b.a+k,b.b+k))
# gap pass
ends=[(0,0,0)]+[(b.a,b.b,b.size) for b in blocks]+[(len(An),len(Bn),0)]
added=0
for (a1,b1,s1),(a2,b2,s2) in zip(ends,ends[1:]):
    ga=(a1+s1,a2); gb=(b1+s1,b2)
    if ga[1]-ga[0]<2 or gb[1]-gb[0]<2 or (ga[1]-ga[0])*(gb[1]-gb[0])>4_000_000: continue
    sm2=difflib.SequenceMatcher(None,An[ga[0]:ga[1]],Bn[gb[0]:gb[1]],autojunk=False)
    for b in sm2.get_matching_blocks():
        if b.size>=2:
            for k in range(b.size): pairs.append((ga[0]+b.a+k,gb[0]+b.b+k)); added+=1
pairs.sort()
print('pairs',len(pairs),'(gap pass added',added,') of',len(An),len(Bn),file=sys.stderr)
mv=re.compile(r'^(?:\[!?[ab]\d\] )?(mvk|mvkh) \.([SLD][12]X?) (-?\d+),([ab]\d+)$')
imm=[]; addr=[]; last={}
def flush(reg):
    if reg in last:
        i,j,va,vb=last.pop(reg)
        if va!=vb: imm.append((A[i][0],A[i][1],B[j][0],B[j][1]))
for i,j in pairs:
    ta=A[i][1]; tb=B[j][1]
    ma=mv.match(ta); mb=mv.match(tb)
    if ma and mb and ma.group(1)==mb.group(1) and ma.group(4)==mb.group(4) and ma.group(2)[0]=='S':
        reg=ma.group(4); va=int(ma.group(3)); vb=int(mb.group(3))
        if ma.group(1)=='mvk':
            flush(reg); last[reg]=(i,j,va,vb); continue
        if reg in last and A[i][0]-A[last[reg][0]][0]<=0x40:
            pi,pj,la,lb=last.pop(reg)
            addr.append(((va&0xffff0000)|(la&0xffff),(vb&0xffff0000)|(lb&0xffff),A[i][0],B[j][0],reg)); continue
        addr.append((va&0xffff0000,vb&0xffff0000,A[i][0],B[j][0],reg+'(hi only)')); continue
    # expire stale mvk (other instruction to same reg or too far)
    for reg in list(last):
        if A[i][0]-A[last[reg][0]][0]>0x40: flush(reg)
    na=num.findall(ta); nb=num.findall(tb)
    if na!=nb: imm.append((A[i][0],ta,B[j][0],tb))
for reg in list(last): flush(reg)
with open('align3_addrs.txt','w') as f:
    for fa,fb,pa,pb,reg in sorted(set(addr)):
        d=(fb-fa)&0xffffffff
        if d>=0x80000000: d-=0x100000000
        f.write('%08x -> %08x  delta %+8d (%+#x)  @%08x/%08x %s\n'%(fa,fb,d,d,pa,pb,reg))
imm.sort()
with open('align3_imm.txt','w') as f:
    for pa,ta,pb,tb in imm: f.write('%08x %-40s | %08x %s\n'%(pa,ta,pb,tb))
print('addr pairs',len(set(addr)),'imm diffs',len(imm),file=sys.stderr)
