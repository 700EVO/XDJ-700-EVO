#!/usr/bin/env python3
"""verify_grey.py <build_range's output app> : the greyed BEAT JUMP pads (build_range rg_grey / bj_avail) on sh4emu.
1. the deck's beat jump FUN_08d42f80 (unchanged in the app) asks the same five things bj_avail asks: its pool holds the
   jump getter, the loop-move getter, the loop / hot loop / QUANTIZE tests;
2. bj_avail(direction): a loop on -> the loop-move getter (direction, the current hot cue, its hot loop on; 0 in the
   deck's kind 5: mode 1 with sub 3 / 4 / 9 / 10), else the jump getter (direction, quantized: QUANTIZE on, the deck's
   state 3 / 4 / 8, the byte 0x0b6c4282 clear); the getter's beats come back; every firmware call in the FPU mode the
   firmware expects (FPSCR PR / SZ clear), r8..r14 kept;
3. rg_grey(screen): each pad's children 0..3 get the page's image of their own state, a greyed pad (a track, BEAT JUMP
   mode, its count > the beats its direction has) its faded image (child 4's) in all four; page 1 / page 2 fields;
   HOT CUE mode / no track: none greyed; SetImage only where a node's image differs (the second frame: none); a node
   the screen does not have is skipped; r8..r14 kept."""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
B = 0x08000000
O = open(sys.argv[1], 'rb').read()
S = json.load(open(sys.argv[1] + '.syms.json'))
fails = 0


def check(c, m):
    global fails
    if not c:
        fails += 1
        print('  FAIL', m)


u16 = lambda a: struct.unpack_from('<H', O, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', O, a - B)[0]
JUMP_AVAIL, LOOP_AVAIL, LOOP_ON, HOTLOOP_ON, QUANT_ON = 0x08d2e856, 0x08d2e876, 0x08d3ba02, 0x08d3ba0e, 0x08cf4340
CUR_HC, LMODE, LSUB, PSTATE, QBLOCK = 0x0b6c41dc, 0x0b6c3e7c, 0x0b6c3e80, 0x0b6c4264, 0x0b6c4282
GETNODE, SETIMAGE = 0x08db57b4, 0x08db580a
FPM = 0x00180000

# 1 the deck's own question
words = {u32(a) for a in range(0x08d42f80, 0x08d43500, 4)}
check({JUMP_AVAIL, LOOP_AVAIL, LOOP_ON, HOTLOOP_ON, QUANT_ON, CUR_HC} <= words and S['PSTATE'] == PSTATE,
      "the deck's beat jump FUN_08d42f80 asks the same getters / tests")
check(all(O[a - B:a - B + 2] not in (b'', b'\xff\xff') for a in (JUMP_AVAIL, LOOP_AVAIL, LOOP_ON, HOTLOOP_ON, QUANT_ON)),
      'the firmware functions are there')


# 2 bj_avail
def avail(direction, loop=0, hotloop=0, mode=0, sub=0, quant=0, state=3, qblock=0, cur=2):
    c = CPU(bytearray(O))
    c.fpscr = 0x00180001                            # PR + SZ set: each call must clear them
    log = []
    def fw(name, ret):
        def f(cpu_):
            log.append((name, cpu_.r[4], cpu_.r[5], cpu_.r[6], cpu_.fpscr & FPM))
            cpu_.r[0] = ret
        return f
    c.stubs[LOOP_ON] = fw('loopon', loop)
    c.stubs[HOTLOOP_ON] = fw('hotloop', hotloop)
    c.stubs[QUANT_ON] = fw('quant', quant)
    c.stubs[JUMP_AVAIL] = fw('jump', 123)
    c.stubs[LOOP_AVAIL] = fw('loop', 77)
    c.poke32(CUR_HC, cur); c.poke32(LMODE, mode); c.poke32(LSUB, sub); c.poke32(PSTATE, state); c.wb(QBLOCK, qblock)
    for i in range(8, 15): c.r[i] = 0x2000 + i
    r = c.call(S['bj_avail'], args=(direction,), max_steps=400)
    keep = all(c.r[i] == 0x2000 + i for i in range(8, 15))
    fp = all(e[4] == 0 for e in log) and not c.fpscr & FPM
    return r, [e[:4] for e in log], keep and fp


for d in (1, 0):
    r, lg, ok = avail(d)
    check(r == 123 and ok and [e[0] for e in lg] == ['loopon', 'quant', 'jump'] and lg[-1][:3] == ('jump', d, 0),
          'no loop, QUANTIZE off, dir %d: jump getter (dir, 0) %s' % (d, lg))
    for state, qb, q in ((3, 0, 1), (4, 0, 1), (8, 0, 1), (5, 0, 0), (1, 0, 0), (0, 0, 0), (3, 1, 0), (4, 7, 0)):
        r, lg, ok = avail(d, quant=1, state=state, qblock=qb)
        check(r == 123 and ok and lg[-1][:3] == ('jump', d, q) and [e[0] for e in lg] == ['loopon', 'quant', 'jump'],
              'no loop, QUANTIZE on, state %d, block %d, dir %d: quantized %d %s' % (state, qb, d, q, lg))
    for hl, mode, sub, k in ((0, 0, 0, 0), (1, 0, 0, 1), (1, 2, 3, 1), (1, 1, 2, 1), (1, 1, 3, 0), (1, 1, 4, 0),
                             (1, 1, 9, 0), (1, 1, 10, 0), (1, 1, 11, 1), (0, 1, 3, 0)):
        r, lg, ok = avail(d, loop=1, hotloop=hl, mode=mode, sub=sub, cur=5)
        check(r == 77 and ok and [e[0] for e in lg] == ['loopon', 'hotloop', 'loop'] and lg[1][1] == 5 and
              lg[2][1:4] == (d, 5, k), 'loop on, hot loop %d, mode %d / %d, dir %d: loop getter (dir, 5, %d) %s' % (hl, mode, sub, d, k, lg))

# 3 rg_grey
SWAP = S['PADSWAP']
ent = lambda p, k: struct.unpack_from('<HHH', O, SWAP + 36 * p + 6 * k - B)
check(all(ent(p, 4) == ent(p, 5)[:1] + ent(p, 4)[1:] or ent(p, 4)[1:] == ent(p, 5)[1:] for p in range(6)) and
      len({ent(p, k)[0] for p in range(6) for k in range(4)}) == 24, 'PADSWAP: 6 pads x (4 lit states + 2 faded), own nodes')
JT = (0xa0000000 | S['JTAB']) + 8
PAGES = [[(1, 1), (1, 0), (2, 1), (2, 0), (4, 1), (4, 0)], [(8, 1), (8, 0), (16, 1), (16, 0), (32, 1), (32, 0)]]
SCR = 0x0b206838


def grey(bj=1, track=3, page=0, back=100, fwd=100, nodes=None, missing=()):
    c = CPU(bytearray(O))
    c.fpscr = 0x00180001
    log = []
    nodes = dict(nodes or {})
    base = 0x0b300000
    def getnode(cpu_):
        if cpu_.fpscr & FPM: log.append('fpscr')
        i = cpu_.r[5]
        cpu_.r[0] = 0 if i in missing else base + 0x100 * i
        if i not in missing: c.poke32(base + 0x100 * i + 0x44, nodes.get(i, 0x16b))
    def setimage(cpu_):
        if cpu_.fpscr & FPM: log.append('fpscr')
        log.append((cpu_.r[4], cpu_.r[5], cpu_.r[6])); nodes[cpu_.r[5]] = cpu_.r[6]
    def av(cpu_):
        cpu_.r[0] = (back if cpu_.r[4] == 1 else fwd) & 0xffffffff
    c.stubs[GETNODE] = getnode; c.stubs[SETIMAGE] = setimage; c.stubs[S['bj_avail']] = av
    c.poke32(S['VAR_BJ'], bj); c.poke32(PSTATE, track); c.poke32(S['VAR_RANGE'], page)
    for k, (n, d) in enumerate(PAGES[page]):
        c.poke32(JT + 8 * k, n); c.poke32(JT + 8 * k + 4, d)
    for i in range(8, 15): c.r[i] = 0x3000 + i
    c.call(S['rg_grey'], args=(SCR,), max_steps=20000)
    keep = all(c.r[i] == 0x3000 + i for i in range(8, 15))
    return log, nodes, keep


def want(page, greyed):
    return {ent(p, k)[0]: ent(p, 4 if p in greyed else k)[1 + page] for p in range(6) for k in range(4)}


for page in (0, 1):
    for bj, track, back, fwd, g in ((1, 3, 100, 100, ()), (1, 3, 0, 100, (0, 2, 4)), (1, 3, 100, 0, (1, 3, 5)),
                                    (1, 3, 0, 0, range(6)), (1, 3, 1, 3, (2, 4, 5)), (1, 3, 2, 4, (4,)),
                                    (1, 3, 31, 32, (4,)), (1, 3, 32, 31, (5,)), (1, 3, -5, 100, (0, 2, 4)),
                                    (0, 3, 0, 0, ()), (1, 0, 0, 0, ())):
        if page == 0 and (back, fwd) in ((31, 32), (32, 31)):
            g = ()
        if page == 1 and (back, fwd) in ((1, 3), (2, 4)):
            g = range(6)
        lg, nodes, keep = grey(bj, track, page, back, fwd)
        w = want(page, set(g))
        check(nodes == w and keep and 'fpscr' not in lg and len(lg) == len([i for i in w if w[i] != 0x16b]),
              'page %d, BJ %d, track %d, %d back / %d forward: greyed %s' % (page + 1, bj, track, back, fwd, list(g)))
        lg2, nodes2, _ = grey(bj, track, page, back, fwd, nodes=nodes)
        check(lg2 == [] and nodes2 == w, 'page %d, greyed %s: the second frame sets nothing' % (page + 1, list(g)))
w = want(0, set())
lg, nodes, keep = grey(missing=(ent(2, 1)[0],))
check(ent(2, 1)[0] not in nodes and all(nodes[i] == w[i] for i in nodes) and keep, 'a node the screen lacks: skipped')
lg, nodes, keep = grey(back=0, nodes=want(0, set()))
check(sorted(lg) == sorted((SCR, ent(p, k)[0], ent(p, 4)[1]) for p in (0, 2, 4) for k in range(4) if ent(p, 4)[1] != ent(p, k)[1]),
      'buffer runs out: only the greyed pads\' nodes change')
print('RESULT: GREY %s' % ('OK' if not fails else 'FAIL (%d)' % fails))
sys.exit(1 if fails else 0)
