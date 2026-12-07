"""dis2.py <blob> <base> <lo> <hi> : halfword-accurate disassembly (compact pairs decoded separately) via c6xdis_raw."""
import sys,struct,subprocess
blob=open(sys.argv[1],'rb').read(); base=int(sys.argv[2],16); lo=int(sys.argv[3],16); hi=int(sys.argv[4],16)
def w(a): return struct.unpack_from('<I',blob,a-base)[0]
addrs=[]
for fp in range(lo&~31,hi,32):
    h=w(fp+28); hb=(h>>28)==0xe
    for i in range(8):
        a=fp+4*i
        if hb and i==7: addrs.append((a,'<fetch packet header %08x>'%h)); continue
        if hb and (h>>(21+i))&1: addrs.append((a,None)); addrs.append((a+2,None))
        else: addrs.append((a,None))
inp='\n'.join('0x%08x'%a for a,t in addrs if t is None)+'\n'
out=subprocess.run(['./c6xbuild/c6xdis_raw','%s@0x%x'%(sys.argv[1],base)],input=inp,capture_output=True,text=True).stdout.splitlines()
it=iter(out)
for a,t in addrs:
    if t is not None: print('%08x\t%s'%(a,t)); continue
    l=next(it); print(l)
