#!/usr/bin/env python3
"""verify_routeb.py <transplant output.bin> <port8 app.bin> <route B out.bin>: independent checks of routeb.py.
  * DSP program: the port8 build's DSP area byte for byte; uploader pool, sizes, version getter = the 700 layout
  * every fixed-field accessor, run on the interpreter, addresses the same DSP words as its 700 twin taken from the
    port8 app (Pioneer's own code for the 700 layout, with port8's slot-array move) - twins paired by the transplant
  * xl_rd / xl_wr / xl_dma1 / xl_dma2: each region boundary of the map, the other arguments untouched, the DMA
    prologue re-created and the jump back to entry + 12
  * no pool word in the copied code still points at the word read / write; the DMA entries jump to their wrappers
  * dsp_up clears DUMMY: after a good upload HPIA / HPID for each of its words in order, the
    result and r4..r7 kept; after a failed one no host-port access
  * no MK2 DSP program bytes left: the reference is the MK2 app's whole DSP program (the bytes
    transplant.py appended: L2 start-up + DDR program, transplant.MK2_DSP), and a missing reference is a FAIL
    (docs/dsp_mk2_blob.bin holds only the DDR program, so it is no reference).  Every 64-byte
    block of it that the stock 700's program lacks is searched in the whole route B image at every byte offset; it may
    only be inside the DSP program where the port8 program has it too (port8's 9-slot code equals the MK2's in a few
    packets), or below the DSP program where the transplant output has the same bytes (SH-4 data the transplant copied,
    e.g. a CRC-8 table).  ../brick_guard.py checks the final app of every build again, with a declared list.
  * the instant double's DSP words: the load function's LINK wait loop (copy of 0x0934387c, its
    r13 pool word -> xl_rd) polls, through xl_rd, the word the 700 twin's loop polls (700 base + 0x130, players 1..4),
    and the accessor FUN_0931b870 (MK2 +0x158 / +0x154) reads what its 700 twin FUN_08bf3bcc reads (+0x130 / +0x12c)"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fw import FW, B, APP
from sh4emu import CPU, EmuError
import routeb as RB

src, p8app, dst = sys.argv[1:4]
fin, p8, out = open(src, 'rb').read(), open(p8app, 'rb').read(), open(dst, 'rb').read()
S = json.load(open(dst + '.syms.json'))
SI = json.load(open(src + '.syms.json'))
spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in S['spans'].items()}
def C(a):
    for (lo, hi), nlo in spans.items():
        if lo <= a < hi:
            return nlo + (a - lo)
u32 = lambda b, a: struct.unpack_from('<I', b, a - B)[0]
res = []
def check(name, ok, info=''):
    res.append(bool(ok)); print(('  ok   ' if ok else '  FAIL ') + name + (('  (' + info + ')') if info and not ok else ''))

# ---------------------------------------------------------------- DSP program
db = S['dsp_base']; prog = p8[RB.DSP700[0] - B:RB.DSP700[1] - B]
check('DSP program = the port8 build\'s DSP area (%#x bytes at %#x)' % (len(prog), db), out[db - B:db - B + len(prog)] == prog)
check('uploader pool -> the 700 layout of the appended program',
      all(u32(out, a) == 0xa0000000 | (db + o - RB.DSP700[0]) for a, o in RB.UPL_POOL.items()))
check('size literals and version getter: the 700 program\'s',
      all(u32(out, a) == v for a, v in RB.SIZE_LITS.items()) and u32(out, RB.DSP_VER_LIT) == 0xa0000000 | db)
check('image ends after the program', len(out) == S['end'] - B and S['end'] >= db + len(prog))
# no MK2 DSP program bytes left (see the docstring)
sys.path.insert(0, os.path.join(HERE, '..'))
import brick_guard as BG
import transplant as T
refs = [p for p in (APP['mk2'], APP['700']) if not os.path.isfile(p)]
if refs:
    check('reference files present (the MK2 app\'s DSP program, the stock 700\'s)', False, 'missing: %s' % refs)
    print('RESULT: %d/%d' % (sum(res), len(res)))
    sys.exit(1)
mk2_prog = open(APP['mk2'], 'rb').read()[T.MK2_DSP[0] - B:T.MK2_DSP[1] - B]
st_prog = open(APP['700'], 'rb').read()[RB.DSP700[0] - B:RB.DSP700[1] - B]
check('reference: the MK2 DSP program %#x bytes (L2 header %s), the stock 700\'s %#x' % (len(mk2_prog), mk2_prog[:4].hex(), len(st_prog)),
      len(mk2_prog) == 0x87af0 and mk2_prog[:16] == bytes.fromhex('0000601000000000a01d8011a01df0ff') and
      len(st_prog) == 0x6cc30 and st_prog[:16] == bytes.fromhex('0000401000000000a01d8011a01df0ff'))
only = BG.mk2_only(mk2_prog, st_prog)
left = []
for o, ps in BG.find_blocks(out, only).items():
    for p in ps:
        a = B + p
        if db <= a < db + len(prog):
            ok = prog[a - db:a - db + 64] == mk2_prog[o:o + 64]          # the port8 program has it there itself
        else:
            ok = a + 64 <= db and fin[p:p + 64] == mk2_prog[o:o + 64]      # SH-4 data the transplant put there
        if not ok:
            left.append('MK2 +%#x at %#x' % (o, a))
check('no MK2 DSP program bytes left in the image (%d MK2-only 64-byte blocks, whole image, every byte offset)' % len(only),
      len(only) > 1000 and not left, '; '.join(left[:6]) + (' ... %d' % len(left) if len(left) > 6 else ''))

# ---------------------------------------------------------------- fixed-field accessors vs their 700 twins
fm, f7 = FW('mk2'), FW('700')
pairs = json.load(open(os.path.join(HERE, '..', '..', 'build', 'mk2core', 'pairing.json')))['pairs']
twin = {am: a7 for a7, am, sc in pairs}
ents = RB.accessors(fm)
field = [e for e in ents if e not in RB.GEN and e not in RB.DEAD and e not in RB.DMA]
stub_out = [C(f) for f in fm.fn if C(f) and not (C(RB.ACC_RANGE[0]) <= C(f) < C(RB.ACC_RANGE[1]))] + \
    [C(x) for x in RB.LOCKS] + list(f7.fn)
stub_7 = [f for f in f7.fn if not (0x08bf2a00 <= f < 0x08bf5e00)] + [0x08bf2a48, 0x08bf2b0a]
same = differ = 0; notwin = []
ARGS = [(0, 0, 2, 0), (1, 5, 2, 3), (3, 0x1234, 1, 7)]
# the slot-block reader indexes slots with N: the 700 twin with N = 4 numbering, the MK2 with N = 9 (port8's array
# has the MK2's block order) - compared against the map instead
N_DEP = {0x0931b990}
for e in field:
    a7 = twin.get(e)
    if a7 is None or e in N_DEP:
        notwin.append(e); continue
    ok = True
    for args in ARGS:
        tb = [x[:2] for x in RB.probe(out, B, C(e), stub_out, args, effective=True)]
        t7 = [x[:2] for x in RB.probe(p8, B, a7, stub_7, args, effective=True)]
        if tb != t7:
            ok = False
            if differ < 6:
                print('     %#x / twin %#x args %s: route B %s, 700 twin %s' % (e, a7, args, ['%s%x' % (k, x - RB.P7_BASE) for k, x in tb[:12]], ['%s%x' % (k, x - RB.P7_BASE) for k, x in t7[:12]]))
    same += ok; differ += not ok
check('fixed-field accessors read / write the same DSP words as their 700 twins (%d of %d, 3 argument sets)' % (same, same + differ),
      differ == 0)
for e in notwin:
    tb = RB.probe(out, B, C(e), stub_out); to = RB.probe(fm.d, B, e, [f for f in fm.fn if not (RB.ACC_RANGE[0] <= f < RB.ACC_RANGE[1])] + list(RB.LOCKS))
    check('accessor %#x (%s): the map of its MK2 words' % (e, 'N-dependent' if e in N_DEP else 'no twin'), tb == [RB.xmap(a) for a in to], str([hex(x) for x in tb[:4]]))

# ---------------------------------------------------------------- wrappers
L = S['routeb']['labels']
class Jump(Exception):
    pass
def run_wrapper(entry, regs, target):
    cpu = CPU(bytearray(out)); cpu.r[15] = 0x0c000000
    got = {}
    def stop(c):
        got.update(r=list(c.r), sp=c.r[15]); raise Jump()
    cpu.stubs[target & 0x1fffffff] = stop
    for i, v in regs.items():
        cpu.r[i] = v
    try:
        cpu.call(entry, (), max_steps=2000)
    except Jump:
        return cpu, got
    return cpu, None
probe_addrs = []
for end, d in RB.XMAP[:-1]:
    for rel in (end - 4, end):
        probe_addrs.append(RB.MK2_BASE + rel)
probe_addrs += [RB.MK2_BASE - 4, 0x11840000, 0x11800010, RB.MK2_BASE + 0x1080, RB.MK2_BASE]
ok_rd = ok_wr = True
for a in probe_addrs:
    want = (a + [d for end, d in RB.XMAP if ((a - RB.MK2_BASE) & 0xffffffff) < end][0]) & 0xffffffff
    _, g = run_wrapper(L['xl_rd'], {4: a, 5: 0x55, 6: 0x66, 7: 0x77}, C(0x0931a840))
    ok_rd &= g is not None and g['r'][4] == want and g['r'][5:8] == [0x55, 0x66, 0x77]
    _, g = run_wrapper(L['xl_wr'], {4: a, 5: 0xdead, 6: 0x66, 7: 0x77}, C(0x0931a8a4))
    ok_wr &= g is not None and g['r'][4] == want and g['r'][5] == 0xdead
check('xl_rd: %d addresses across every region boundary, r5..r7 kept' % len(probe_addrs), ok_rd)
check('xl_wr: same, the value in r5 kept', ok_wr)
for f, name in RB.DMA.items():
    e = C(f); okd = True
    for a in probe_addrs:
        want = (a + [d for end, d in RB.XMAP if ((a - RB.MK2_BASE) & 0xffffffff) < end][0]) & 0xffffffff
        regs = {4: 0x44, 5: 0x55, 6: a, 7: 0x77, 8: 8, 9: 9, 10: 10, 11: 11, 12: 12, 13: 13}
        cpu, g = run_wrapper(L[name], regs, e + 12)
        stack = [cpu.peek32(0x0c000000 - 4 * (i + 1)) for i in range(6)]
        okd &= g is not None and g['r'][6] == want and (g['r'][4], g['r'][5], g['r'][7]) == (0x44, 0x55, 0x77) and \
            stack == [8, 9, 10, 11, 12, 13] and g['sp'] == 0x0c000000 - 24
    check('%s: r6 translated, r4/r5/r7 kept, r8..r13 pushed, back at %#x' % (name, e + 12), okd)
    check('%s entry %#x jumps to it' % (name, e), out[e - B:e - B + 8] == bytes.fromhex('01d02b4009000900') and u32(out, e + 8) == L[name])

# ---------------------------------------------------------------- the instant double's DSP words
# The XDJ-1000MK2 load function's LINK branch waits in a loop (0x0934387c..0x093438a8, word read = r13, loaded from the pool
# word 0x093436f8 at 0x093433aa) for MK2 +0x158 to turn non-zero, then sums +0x154 + +0x158 through the accessor
# FUN_0931b870 and gives the load up when that is 0. Both words must reach the 700 DSP's own +0x12c / +0x130 (header copy
# of the playing stream's ahead / behind block counts), the words the 700 twin FUN_08c172ba polls (its loop
# 0x08c17a6c..0x08c17a9a, word read 0x08bf2bcc) and sums (FUN_08bf3bcc). A wrong word would be +0x150 = 700 +0x128
# (the free block-pool count, never 0): the loop would never wait.
class _Stop(Exception):
    pass
def loop_word(img, entry, slot, base, r13, target, player):
    cpu = CPU(bytearray(img)); cpu.r[15] = 0x0c001000
    cpu.poke32(0x0c001000 + slot, base)
    cpu.r[1], cpu.r[12], cpu.r[13] = player, 0x0c0e0e0e, r13
    got = []
    def stop(c):
        got.append(c.r[4]); raise _Stop()
    cpu.stubs[target & 0x1fffffff] = stop
    cpu.pc = entry
    try:
        while cpu.steps < 400:
            cpu.step()
    except _Stop:
        return got[0]
    return None
_rdw = u32(out, C(0x093436f8))
_lw = [(loop_word(out, C(0x0934387c), 0xb8, RB.MK2_BASE, L['xl_rd'], C(0x0931a840), pl),
        loop_word(p8, 0x08c17a6c, 0xac, RB.P7_BASE, 0x0c00f000, 0x0c00f000, pl)) for pl in (1, 2, 3, 4)]
check('instant double wait loop (copy %#x): r13 = the pool word %#x -> xl_rd, the word it polls through xl_rd = the 700 twin '
      'loop\'s (word read 0x08bf2bcc) 700 base + 0x130 (players 1..4; not + 0x128, the free block-pool count)' % (C(0x0934387c), C(0x093436f8)),
      fm.u32(0x093436f8) == 0x0931a840 and _rdw == L['xl_rd'] and f7.u32(0x08c178f4) == 0x08bf2bcc and
      all(a == b == RB.P7_BASE + 0x130 for a, b in _lw), str([(hex(a or 0), hex(b or 0)) for a, b in _lw]) + ' pool %#x' % _rdw)
_acc = [x[:2] for x in RB.probe(out, B, C(0x0931b870), stub_out, effective=True)]
_acc7 = [x[:2] for x in RB.probe(p8, B, 0x08bf3bcc, stub_7, effective=True)]
_accm = [x[:2] for x in RB.probe(fm.d, B, 0x0931b870, [f for f in fm.fn if not (RB.ACC_RANGE[0] <= f < RB.ACC_RANGE[1])] +
                                  list(RB.LOCKS), effective=True)]
check('instant double "stream decoded" accessor FUN_0931b870 (copy %#x): the MK2 reads +0x158 / +0x154, route B 700 +0x130 / '
      '+0x12c = its 700 twin FUN_08bf3bcc\'s' % C(0x0931b870),
      sorted(_accm) == sorted([('r', RB.MK2_BASE + 0x158), ('r', RB.MK2_BASE + 0x154)]) and
      sorted(_acc) == sorted(_acc7) == sorted([('r', RB.P7_BASE + 0x130), ('r', RB.P7_BASE + 0x12c)]),
      str([(k, hex(a)) for k, a in _accm + _acc + _acc7]))

# ---------------------------------------------------------------- dsp_up: DUMMY cleared through the host port
# the MK2-only shared words nothing else initialises: after a good upload (0) dsp_up writes HPIA =
# DUMMY + 4k, HPID = 0 for each word, in that order; after a failed one (1: the failsafe's case) no host-port access at all
LT = S['labels']
dz = (u32(out, LT['L_dzn']), u32(out, LT['L_dza'])) if 'L_dzn' in LT and 'L_dza' in LT else None
check('dsp_up clears DUMMY: L_dzn / L_dza = %d words from %#x' % (RB.DUMMY_LEN // 4, RB.DUMMY),
      dz == (RB.DUMMY_LEN // 4, RB.DUMMY), str(dz))
want_hpi = [x for k in range(RB.DUMMY_LEN // 4) for x in ((0x18040000, RB.DUMMY + 4 * k), (0x180c0000, 0))]
for up_res in (0, 1):
    cpu = CPU(bytearray(out)); cpu.r[15] = 0x0c000000
    for k in range(0, 0x1000, 4):
        cpu.poke32(db + k, 0x5a5a5a5a)
    def up(c, r=up_res):
        c.r[0] = r; c.r[4:8] = [0x44, 0x55, 0x66, 0x77]
    cpu.stubs[T.UPLOADER] = up
    v = cpu.call(LT['dsp_up'], (), max_steps=3000000)
    hpi = [(a, x) for a, n, x in cpu.writes if a in (0x18040000, 0x180c0000, 0x18080000)]
    ok = v == up_res and cpu.r[4:8] == [0x44, 0x55, 0x66, 0x77] and not any(cpu.peek32(db + k) for k in range(0, 0x1000, 4))
    if up_res == 0:
        check('dsp_up, good upload: program area cleared, then HPIA / HPID for the %d DUMMY words in order, result and '
              'r4..r7 kept' % (RB.DUMMY_LEN // 4), ok and hpi == want_hpi, '%d host-port writes' % len(hpi))
    else:
        check('dsp_up, failed upload (1): no host-port access, result 1 kept for the failsafe', ok and not hpi, str(hpi[:4]))

# ---------------------------------------------------------------- the USB-audio pipe-1 path
# The 700 as a computer's sound card: the BRDY handler 0x08b3ad68 asks FUN_08ddf360 for the DSP buffer of the packet
# (*0x0c8d84ac = n: 0x11837bf0 + n * 0x830, size 0x800), then calls the stub 0x08ddf0a2 -> FUN_08ddf382, which posts the
# mailbox through the HPI accessors (flag read, +0x2c = X, +4 = Y, +8 = Z, flag = 1) and toggles n.  Route B: the buffer
# helper is the copied MK2 0x0931e168 (its literal translated, routeb.ADDR_FNS) behind api_08bf5d44, the callback's five
# pool words the copied MK2 accessors (transplant DF_WORDS).  On the interpreter, against the stock 700 app (literal
# values on purpose): the same results and the same host-port word sequence for n = 0 / 1 and busy flag 0 / 1.
st7 = open(APP['700'], 'rb').read()
USB_N, USB_TAB, USB_X, USB_YZ, USB_LOG = 0x0c8d84ac, 0x0c8d8484, 0x096041b8, 0x0e733cbc, 0x08be0a28
class _UsbStop(Exception):
    pass
def usb_run(img, entry, n, flag=0, r4=1):
    cpu = CPU(bytearray(img)); cpu.r[15] = 0x0c001000
    cpu.poke32(USB_N, n)
    cpu.poke32(USB_TAB + 4 * r4, 0x0c200000); cpu.poke32(0x0c200000, 0x00000001)   # the device record: type halfword 1
    cpu.poke32(USB_X + 4 * r4, 0x0c3a5a5a)                                             # X (the FIFO buffer pointer word)
    cpu.poke32(USB_YZ, 0x8123 << 16 | 0x0456)                                          # Y = 0x0456 (+0xcbc), Z = 0x8123 (+0xcbe)
    calls = []
    cpu.stubs[USB_LOG] = lambda c: calls.append('log')
    if 'mirror_sync' in S['labels']:
        cpu.stubs[S['labels']['mirror_sync'] & 0x1fffffff] = lambda c: calls.append('mirror_sync')
    acc, cur = [], [None]
    w0, rd0 = cpu.write, cpu.read
    def w(a, k, v):
        p = a & 0x1fffffff
        if p == 0x18040000:
            cur[0] = v
        elif p in (0x180c0000, 0x18080000):
            acc.append(('w', cur[0], v))
        w0(a, k, v)
    def r(a, k):
        p = a & 0x1fffffff
        if p in (0x180c0000, 0x18080000):
            acc.append(('r', cur[0]))
            return flag
        return rd0(a, k)
    cpu.write, cpu.read = w, r
    cpu.r[4], cpu.r[5] = r4, 0x0c100010
    if entry == 0x08ddf360:
        cpu.r[4] = 0x0c100000
        cpu.poke32(0x0c100000, 0xeeeeeeee); cpu.poke32(0x0c100010, 0xeeeeeeee)
    try:
        cpu.call(entry, (), max_steps=4000)
    except EmuError as e_:
        return 'EXC %s' % e_
    res = (cpu.peek32(0x0c100000), cpu.peek32(0x0c100010) & 0xffff) if entry == 0x08ddf360 else None
    return res, acc, cpu.peek32(USB_N), [x for x in calls if x == 'log']
_brdy = {n: (usb_run(st7, 0x08ddf360, n), usb_run(out, 0x08ddf360, n)) for n in (0, 1)}
check('USB audio BRDY buffer (FUN_08ddf360 -> pool 0x08ddf460): route B = the stock 700, (0x11837bf0, 0x800) / (0x11838420, '
      '0x800) for n = 0 / 1, no host-port access; the helper copy\'s literal = 0x11837bf0 (MK2 0x11837670)',
      all(not isinstance(a, str) and a == b == ((0x11837bf0 + 0x830 * n, 0x800), [], n, []) for n, (a, b) in _brdy.items()) and
      [v[3] for v in S['routeb'].get('addr_fns', {}).values()] == [0x11837bf0] and
      u32(out, S['routeb']['addr_fns']['0x931e168'][1]) == 0x11837bf0,
      str({n: (a if isinstance(a, str) else (a[0] and tuple(hex(x) for x in a[0]), a[1][:2]), b if isinstance(b, str) else
               (b[0] and tuple(hex(x) for x in b[0]), b[1][:2])) for n, (a, b) in _brdy.items()}))
_cb_ok, _cb_det = True, []
for n in (0, 1):
    for flag in (0, 1):
        a_ = usb_run(st7, 0x08ddf0a2, n, flag)
        b_ = usb_run(out, 0x08ddf0a2, n, flag)
        f_ = 0x11837bc0 + 0x830 * n
        want = ([('r', f_), ('w', f_ + 0x2c, 0x5a5a), ('w', f_ + 4, 0x0456), ('w', f_ + 8, 0x8123), ('w', f_, 1)], n ^ 1,
                ['log'] * flag)
        ok = not isinstance(a_, str) and not isinstance(b_, str) and a_[1:] == b_[1:] == want
        _cb_ok &= ok
        if not ok:
            _cb_det.append((n, flag, a_ if isinstance(a_, str) else [(k, hex(x or 0)) + tuple(hex(y) for y in z) for k, x, *z in a_[1]],
                            b_ if isinstance(b_, str) else [(k, hex(x or 0)) + tuple(hex(y) for y in z) for k, x, *z in b_[1]]))
check('USB audio pipe-1 callback (stub 0x08ddf0a2 -> FUN_08ddf382, pool words 0x08ddf464 / 470 / 474 / 478 / 47c -> the '
      'copied MK2 accessors): route B = the stock 700 for n = 0 / 1, busy flag 0 / 1 - read flag, +0x2c = X & 0xffff, '
      '+4 = Y, +8 = Z, flag = 1 at 0x11837bc0 + n * 0x830, n toggled, the 700\'s log only when busy',
      _cb_ok, str(_cb_det[:2]))
check('USB audio pipe-1 callback pool words = the copies of MK2 0x0931e0c8 / e140 / e0f0 / e118 / e0a0 (MK2 0x09563eac\'s '
      'calls, in its order), FUN_08ddf360\'s word = api_08bf5d44',
      [u32(out, a) for a in (0x08ddf464, 0x08ddf470, 0x08ddf474, 0x08ddf478, 0x08ddf47c)] ==
      [C(m) for m in (0x0931e0c8, 0x0931e140, 0x0931e0f0, 0x0931e118, 0x0931e0a0)] and
      [fm.u32(a) for a in (0x09563f1c, 0x09563f20, 0x09563f28, 0x09563f2c, 0x09563f30)] ==
      [0x0931e0c8, 0x0931e140, 0x0931e0f0, 0x0931e118, 0x0931e0a0] and
      u32(out, 0x08ddf460) == S['xref']['api'].get('0x8bf5d44') and fm.u32(0x09563ea8) == 0x0931e168,
      str([hex(u32(out, a)) for a in (0x08ddf460, 0x08ddf464, 0x08ddf470, 0x08ddf474, 0x08ddf478, 0x08ddf47c)]))

# ---------------------------------------------------------------- pool words
left = 0
for (lo, hi), nlo in spans.items():
    for a in range(nlo, nlo + (hi - lo) - 3, 4):
        if u32(out, a) in (C(0x0931a840), C(0x0931a8a4), 0x0931a840, 0x0931a8a4):
            left += 1
check('no copied pool word points at the word read / write any more', left == 0, str(left))

# ---------------------------------------------------------------- the active memory loop request
# the servicer's loop block: the entry reads past the 700's 0x38-byte entry (or of MK2-only words) load 0, and the
# request pair literal is the 700 twin's (0x08bec0a4), not the state word's (0x08bec098)
u16o = lambda a: struct.unpack_from('<H', out, a - B)[0]
zero_ok = all(fm.u16(a) & 0xf000 in (0x0000, 0x5000, 0x6000) and u16o(C(a)) & 0xf0ff == 0xe000 and
              (u16o(C(a)) >> 8) & 0xf == (fm.u16(a) >> 8) & 0xf for a in RB.REQ_ZERO)
check('active loop entry: %d MK2-only reads load 0 into the same register' % len(RB.REQ_ZERO), zero_ok,
      str([(hex(a), '%04x' % u16o(C(a))) for a in RB.REQ_ZERO]))
pair = [u32(out, C(p)) for p in (0x0931343c, 0x09313444, 0x0931344c)]
twin = [f7.u32(a) for a in (0x08bec098, 0x08bec0a0, 0x08bec0a4)]
check('active loop request literals = the 700 twin\'s (state, entry, pair)', pair == twin and len(set(pair)) == 3,
      str([hex(x) for x in pair + twin]))
diff_out = [i for i in range(min(len(fin), len(out))) if fin[i] != out[i] and not (db - B <= i)]
print('  info: %d bytes differ from the transplant output below the DSP program' % len(diff_out))
print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
