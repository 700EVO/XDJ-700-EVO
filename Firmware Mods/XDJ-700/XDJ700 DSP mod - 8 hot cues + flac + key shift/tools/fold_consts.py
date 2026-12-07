import re, sys, collections
# fold mvk/mvkh pairs into 32-bit constants: records (pc_of_mvkh, reg, value)
mvk=re.compile(r'^([0-9a-f]{8})\t(?:\|\| )?(?:\[!?[ab]\d\] )?mvk \.[SL][12]X? (-?\d+),([ab]\d+)')
mvkh=re.compile(r'^([0-9a-f]{8})\t(?:\|\| )?(?:\[!?[ab]\d\] )?mvkh \.[SL][12]X? (-?\d+),([ab]\d+)')
out=[]
for fn in sys.argv[1:]:
    last={}  # reg -> (pc, lo)
    for line in open(fn):
        m=mvk.match(line)
        if m: last[m.group(3)]=(int(m.group(1),16), int(m.group(2))); continue
        m=mvkh.match(line)
        if m:
            reg=m.group(3); hi=int(m.group(2))&0xffff0000
            if reg in last and int(m.group(1),16)-last[reg][0]<=0x40:
                lo=last[reg][1]&0xffff; out.append((int(m.group(1),16),reg,(hi|lo)&0xffffffff)); del last[reg]
            else: out.append((int(m.group(1),16),reg,hi))
for pc,reg,v in out: print(f"{pc:08x} {reg} {v:08x}")
