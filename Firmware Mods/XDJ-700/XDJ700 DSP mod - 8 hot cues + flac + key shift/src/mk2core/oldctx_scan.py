"""oldctx_scan.py: constant / pointer propagation after
every load of a literal into the old 700 engine context 0x09d24340..+0xa9c (any P0/P1/P2 alias): flags every memory
access and every jsr / bsr pointer argument r4..r7 whose effective address lands in the old 4-slot records / array B
(+0x44c..+0x9d3), whichever way the offset is built - mov.w / mov.l constants and the stock 'mov #N; shll8; add #lo'
form alike. Linear: 120 instructions or up to rts after each load, r0..r7 forgotten at a call. A heuristic in the safe
direction (it may flag a false hit, which then needs a look).

  scan(img, skip=()) -> (number of literal words into the old context, loads scanned, sorted unique hits)
  hit = (load pc, access pc, kind, offset into the old context)
  python3 oldctx_scan.py <app> : prints the counts and the hits (exit 1 on any hit)"""
import sys

B = 0x08000000
OLD, SZ = 0x09d24340, 0xa9c
LO, HI = OLD + 0x44c, OLD + 0x9d4
DEAD = (0x08be8d6c, 0x08c2125c)                 # the 700's own DJcont core: never runs in route B
M = 0xffffffff


def scan(img, skip=()):
    skip = [DEAD] + list(skip)
    u16 = lambda a: int.from_bytes(img[a - B:a - B + 2], 'little')
    u32 = lambda a: int.from_bytes(img[a - B:a - B + 4], 'little')
    s8 = lambda x: x - 256 if x & 0x80 else x
    s16 = lambda x: x - 0x10000 if x & 0x8000 else x
    lits = set()
    for i in range(len(img) // 4):
        v = int.from_bytes(img[4 * i:4 * i + 4], 'little')
        if OLD <= (v & 0x1fffffff) < OLD + SZ:
            lits.add(B + 4 * i)
    seeds = []
    for t in sorted(lits):
        for pc in range(max(B, (t - 4 - 255 * 4) & ~1), t - 2, 2):
            op = u16(pc)
            if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 == t and not any(lo <= pc < hi for lo, hi in skip):
                seeds.append((pc, (op >> 8) & 15, u32(t) & 0x1fffffff))
    hits = set()
    for pc0, rn0, v in seeds:
        R = [None] * 16
        R[rn0] = ('p', v)
        pc = pc0 + 2
        for _ in range(120):
            if pc - B + 6 > len(img):
                break
            op = u16(pc); n = (op >> 8) & 15; m = (op >> 4) & 15; hi4 = op >> 12; lo4 = op & 15

            def ea(a, kind):
                if LO <= a < HI:
                    hits.add((pc0, pc, kind, a - OLD))

            def addr_of(reg):
                return R[reg][1] if R[reg] and R[reg][0] == 'p' else None
            if hi4 == 0 and lo4 in (4, 5, 6, 0xc, 0xd, 0xe):           # @(r0,Rn) / @(r0,Rm)
                a, c = R[n if lo4 in (4, 5, 6) else m], R[0]
                if a and c and {a[0], c[0]} == {'p', 'c'}:
                    ea((a[1] + c[1]) & M, '@(r0,R)')
            if hi4 == 1:                                                # mov.l Rm,@(d,Rn)
                a = addr_of(n)
                if a is not None: ea(a + lo4 * 4, 'st@(d,Rn)')
            if hi4 == 5:                                                # mov.l @(d,Rm),Rn
                a = addr_of(m)
                if a is not None: ea(a + lo4 * 4, 'ld@(d,Rm)')
            if hi4 == 8 and n in (0, 1, 4, 5):                          # mov.b / mov.w R0 <-> @(d,Rm)
                a = addr_of(m)
                if a is not None: ea(a + lo4 * (1 if n in (0, 4) else 2), 'bw@(d)')
            if hi4 == 2 and lo4 in (0, 1, 2):
                a = addr_of(n)
                if a is not None: ea(a, 'st@Rn')
            if hi4 == 6 and lo4 in (0, 1, 2, 4, 5, 6):
                a = addr_of(m)
                if a is not None: ea(a, 'ld@Rm')
            if op & 0xf0ff == 0x400b or hi4 == 0xb:                     # jsr / bsr: pointer arguments
                for r in (4, 5, 6, 7):
                    a = addr_of(r)
                    if a is not None: ea(a, 'arg r%d' % r)
            if op == 0x000b:                                            # rts
                break
            if hi4 == 0xe: R[n] = ('c', s8(op & 0xff))
            elif hi4 == 0x9: R[n] = ('c', s16(u16(pc + 4 + (op & 0xff) * 2)))
            elif hi4 == 0xd:
                w = u32((pc & ~3) + 4 + (op & 0xff) * 4)
                R[n] = ('p', w & 0x1fffffff) if OLD <= (w & 0x1fffffff) < OLD + SZ else ('c', w)
            elif hi4 == 0x7:
                if R[n]: R[n] = (R[n][0], (R[n][1] + s8(op & 0xff)) & M)
            elif hi4 == 0x4 and (op & 0xff) in (0x18, 0x08, 0x00, 0x28) and R[n] and R[n][0] == 'c':
                R[n] = ('c', (R[n][1] << {0x18: 8, 0x08: 2, 0x00: 1, 0x28: 16}[op & 0xff]) & M)
            elif hi4 == 0x6 and lo4 == 3: R[n] = R[m]
            elif hi4 == 0x3 and lo4 == 0xc:
                a, c = R[n], R[m]
                R[n] = ('p' if 'p' in (a[0], c[0]) else 'c', (a[1] + c[1]) & M) if a and c and 'c' in (a[0], c[0]) else None
            elif hi4 == 0x3 and lo4 not in (0, 2, 3, 6, 7, 4): R[n] = None
            elif (hi4 == 0x6 or hi4 == 0x5 or (hi4 == 0 and lo4 in (0xc, 0xd, 0xe)) or
                  hi4 == 0x4 and (op & 0xff) not in (0x10, 0x11, 0x15, 0x0b, 0x2b, 0x22, 0x12, 0x13, 0x23, 0x03)):
                if not (hi4 == 4 and lo4 in (2, 3, 6, 7, 0xa, 0xe)) or (op & 0xff) in (0x0a, 0x1a, 0x2a):
                    R[n] = None
            elif hi4 == 0x2 and lo4 in (9, 0xa, 0xb, 0xd): R[n] = None
            elif hi4 == 0x8 and n in (4, 5) or hi4 == 0xc and n in (4, 5, 6, 7, 9, 0xa, 0xb, 0xd): R[0] = None
            elif hi4 == 0 and lo4 in (2, 9, 0xa): R[n] = None
            if op & 0xf0ff == 0x400b or hi4 == 0xb or op & 0xf0ff == 0x0003:
                for r in range(8): R[r] = None
            pc += 2
    return len(lits), len(seeds), sorted(hits)


if __name__ == '__main__':
    nl, ns, h = scan(open(sys.argv[1], 'rb').read())
    print('%d literal words into the old context, %d loads scanned, %d hits' % (nl, ns, len(h)))
    for x in h:
        print('HIT load %#x access %#x %s +%#x' % x)
    sys.exit(1 if h else 0)
