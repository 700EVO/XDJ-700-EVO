#!/usr/bin/env python3
"""verify_failsafe.py <original.UPD> <in.bin> <out.bin>: the failsafe stage (failsafe.py) on the SH-4 interpreter, with
the flash below 0x40000 (bootloader + emergency updater) taken from the original UPD.
  * the upload succeeds (0): returned unchanged, nothing written but the stack
  * the upload fails (1), emergency image sound: the handoff state is the bootloader's (copy area length 0 / sum
    0xffff, unpacker at 0x0fffd000 byte-identical to flash 0x900.., SR BL, MMU off, CCR 0x808, DMAOR cleared,
    SP 0xb0000000, r4 = r5 = 0) and it jumps to the unpacker entry 0x0fffd1aa
  * the upload fails, emergency image damaged / length 0 / implausible: returns 1 (stock LED loop)
  * static: only the cave and the upload literal differ from the input; the startup call site is stock"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'mk2core'))
sys.path.insert(0, HERE)
from sh4emu import CPU, EmuError
import failsafe as F

upd, src, dst = sys.argv[1:4]
fin, fout = open(src, 'rb').read(), open(dst, 'rb').read()
S = json.load(open(dst + '.syms.json'))
fl = F.upd_low(upd)
res = []


def check(name, ok, info=''):
    res.append(bool(ok))
    print(('  ok   ' if ok else '  FAIL ') + name + (('  (' + info + ')') if info and not ok else ''))


class Handoff(Exception):
    pass


def run(ret, flash):
    cpu = CPU(bytearray(fout))
    for a in range(0x900, 0x40000):
        if flash[a] != 0xff:
            cpu.ram[a] = flash[a]
        else:
            cpu.ram[a] = 0xff
    calls = []

    def up(c):
        calls.append(1); c.r[0] = ret

    def ent(c):
        raise Handoff()
    cpu.stubs[S['failsafe_orig'] & 0x1fffffff] = up
    cpu.stubs[0x0fffd1aa] = ent
    cpu.r[15] = 0x0c000000
    cpu.sr = 0x700000f0
    try:
        v = cpu.call(S['failsafe'], (), max_steps=3000000)
        return cpu, calls, v, False
    except Handoff:
        return cpu, calls, None, True


lo, hi = S['failsafe'], S['failsafe_end']
diff = [i for i in range(len(fin)) if fin[i] != fout[i]]
lit = F.UPLOAD_CALL_LIT - F.B
check('only the cave and the upload literal changed',
      all(lo - F.B <= i < hi - F.B or lit <= i < lit + 4 for i in diff) and len(fin) == len(fout))
check('upload literal -> fs_wrap, previous target kept as L_orig',
      struct.unpack('<I', fout[lit:lit + 4])[0] == S['failsafe'] and
      struct.unpack('<I', fin[lit:lit + 4])[0] == S['failsafe_orig'])
check('startup call site and LED loop are stock',
      fout[F.STARTUP_AT - F.B:F.STARTUP_AT - F.B + len(F.STARTUP)] == F.STARTUP and
      fout[F.LOOP_AT - F.B:F.LOOP_AT - F.B + len(F.LOOP)] == F.LOOP)
check('not a test build (the upload result is honoured)', not S.get('failsafe_test'))

cpu, calls, v, jumped = run(0, fl)
others = [w for w in cpu.writes if not 0x0bff0000 <= w[0] < 0x0c000000]
check('upload OK: result 0 returned, no handoff, only stack writes', calls == [1] and v == 0 and not jumped and not others)

cpu, calls, v, jumped = run(1, fl)
W = {}
for a, n, val in cpu.writes:
    W.setdefault(a, []).append((n, val))
unp = bytes(cpu.rb(0x0fffd000 + i) for i in range(F.UNP_LEN))
check('upload failed, emergency image sound: jumps to the unpacker entry 0x0fffd1aa', jumped and calls == [1])
check('copy area: length 0, stored sum 0xffff', cpu.peek32(0x0f0fd000) == 0 and cpu.peek32(0x0f0fd004) == 0xffffffff)
check('unpacker at 0x0fffd000 = flash 0x900..0xc40', unp == fl[F.UNP_SRC:F.UNP_SRC + F.UNP_LEN])
check('SR: MD + BL, RB and IMASK 0 (from the reset-like 0x700000f0)', (cpu.sr & 0x700000f0) == 0x50000000, '%#x' % cpu.sr)
check('MMUCR 0, CCR 0x808, DMAOR 0, CHCR 0', W.get(0x1f000010) == [(4, 0)] and W.get(0x1f00001c) == [(4, 0x808)] and
      W.get(0x1e008060) == [(2, 0)] and W.get(0x1e00808c) == [(4, 0)])
check('SP 0xb0000000, r4 = r5 = 0', jumped and cpu.r[15] == 0xb0000000 and cpu.r[4] == 0 and cpu.r[5] == 0)
order = [a for a, n, val in cpu.writes]
check('caches off before the copy area and the unpacker are written',
      order.index(0x1f00001c) < order.index(0x0f0fd000) < order.index(0x0fffd000))

bad = bytearray(fl); bad[0x12345] ^= 0x5a
cpu, calls, v, jumped = run(1, bad)
check('emergency image damaged: returns 1 (stock loop), no handoff', v == 1 and not jumped)
zero = bytearray(fl); zero[0x10000:0x10004] = bytes(4)
cpu, calls, v, jumped = run(1, zero)
check('emergency length 0: returns 1, no handoff', v == 1 and not jumped)
huge = bytearray(fl); huge[0x10000:0x10004] = struct.pack('<I', 0x40000)
cpu, calls, v, jumped = run(1, huge)
check('emergency length past its window: returns 1, no handoff', v == 1 and not jumped)
erased = bytearray(b'\xff' * 0x40000); erased[:0x10000] = fl[:0x10000]
cpu, calls, v, jumped = run(1, erased)
check('emergency area erased: returns 1, no handoff', v == 1 and not jumped)

print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
