"""Unit-test the VINYL BRAKE LENGTH stage (build_brake.py) on the SH-4 interpreter.

  * hooks: packer / unpacker chain literals point at our entries, chain targets are what the words held before; the brake
    constant in the image is still the stock 6,000,000 (it is set at run time) and still loaded only by the stock `mov.l`
  * Utility row: 20 records, ours the first one (above PLAY MODE) with 0.5x .. 50x, the display / commit clones call our getter / setter
  * setter: every row index -> record code + the brake constant K = 6,000,000 x factor; getter = the row index back; registers
  * record: packer byte 7 bits 4..6 of the current buffer (others kept), unpacker code + K at boot (r5 = 0 or an unknown code:
    1x = stock K), both chained with registers intact

usage: verify_brake.py <patched app> <stock app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

APP, STOCK = sys.argv[1], sys.argv[2]
B = 0x08000000
IMG = open(APP, 'rb').read()
SIMG = open(STOCK, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
L, BV, CH, KLIT, KST = SY['labels'], SY['BV'], SY['chain'], SY['K_LIT'], SY['K_STOCK']
VALUES = SY['VALUES']
REC_PACK, REC_BUF, REC_IDX, REC_UNPACK = 0x08d69b92, 0x0b707dd0, 0x0e7341ec, 0x08d6a230
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def cpu():
    c = CPU(bytearray(IMG))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    return c


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def kept(c):
    return all(c.r[i] == v for i, v in SENT.items())


def ustr(a):
    a &= 0x1fffffff
    out = ''
    while u16(a):
        out += chr(u16(a)); a += 2
    return out


print("hooks")
check(u32(REC_PACK + 6) == L['bk_pack'] and u32(REC_UNPACK + 8) == L['bk_unpack'], "packer / unpacker literals")
check(u32(KLIT) == KST and IMG[0x08d36f60 - B:0x08d37150 - B] == SIMG[0x08d36f60 - B:0x08d37150 - B], "brake function + constant untouched in the image")
loads = [a for a in range(KLIT - 1024, KLIT, 2) if (u16(a) & 0xf000) == 0xd000 and ((a + 4) & ~3) + (u16(a) & 0xff) * 4 == KLIT]
check(loads == [0x08d37024], f"the constant's only load {[hex(x) for x in loads]}")

print("Utility row")
ARR, N = u32(LIT_BASE[0]), u32(u32(LIT_CNT[0]))
check(all(u32(a) == ARR for a in LIT_BASE) and all(u32(a) == u32(LIT_CNT[0]) for a in LIT_CNT) and N == 20,
      f"array, {N} rows")
labs = [ustr(u32(ARR + 0x34 * i)) for i in range(N)]
i = labs.index('VINYL BRAKE LENGTH') if 'VINYL BRAKE LENGTH' in labs else -1
check(i == 0 and labs[1:4] == ['PLAY MODE', 'LOAD LOCK', 'QUANTIZE BEAT VALUE'], f"row {i}, then {labs[1:4]}")
r = ARR + 0x34 * i
check(u32(r + 8) == 8 and [ustr(u32(u32(r + 4) + 4 * k)) for k in range(8)] == ['0.5x', '1x', '2x', '4x', '8x', '15x', '25x', '50x'], "values")
pool = lambda a, n: {u32(x) for x in range(a, a + n + 64, 4)}
check(u32(r + 0x1c) == SY['DISP'] and L['bk_get'] in pool(SY['DISP'], 0xb0) and 0x08cf43f8 not in pool(SY['DISP'], 0xb0), "display clone -> bk_get")
check(u32(r + 0x28) == SY['COMMIT'] and L['bk_set'] in pool(SY['COMMIT'], 0x28) and 0x08cf43ec not in pool(SY['COMMIT'], 0x28), "commit clone -> bk_set")

print("getter / setter")
for idx, (label, factor, code) in enumerate(VALUES):
    c = cpu()
    c.poke32(BV, 3); c.poke32(KLIT, 1)
    c.call(L['bk_set'], (idx,))
    check(c.peek32(BV) == code and c.peek32(KLIT) == round(KST * factor) and kept(c), f"set {label}: code {c.peek32(BV)} K {c.peek32(KLIT)}")
    c2 = cpu(); c2.poke32(BV, code)
    check(c2.call(L['bk_get']) == idx and kept(c2), f"get code {code} -> row {idx}")
for bad in (8, 9, 0x40):
    c = cpu(); c.call(L['bk_set'], (bad,))
    check(c.peek32(BV) == 0 and c.peek32(KLIT) == KST, f"set {bad} (out of range) -> 1x")
# all 8 codes (0..7) map to a length, so there are no unknown codes to clamp
check([round(KST * f) for _, f, _ in VALUES] == [3000000, 6000000, 12000000, 24000000, 48000000, 90000000, 150000000, 300000000], "K table")

print("record")
for idx in (0, 1):
    for code in range(8):
        for old in (0x00, 0xff, 0x8f, 0x70):
            c = cpu()
            c.poke32(REC_IDX, idx); c.wb(REC_BUF + idx * 40 + 7, old); c.poke32(BV, code)
            got = {}
            stub(c, CH['pack'], lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], kept=kept(cc)))
            c.call(L['bk_pack'], (0x1111, 0x2222))
            b = c.rb(REC_BUF + idx * 40 + 7)
            check(b == (old & 0x8f) | code << 4 and got == dict(r4=0x1111, r5=0x2222, kept=True), f"pack idx {idx} code {code} old {old:#x} -> {b:#x}")
for flag in (0, 1):
    for b7 in (0x00, 0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x8f, 0xff):
        c = cpu()
        rec = 0x0ffc0000
        c.wb(rec + 7, b7); c.poke32(BV, 9); c.poke32(KLIT, 1)
        got = {}
        stub(c, CH['unpack'], lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], kept=kept(cc)))
        c.call(L['bk_unpack'], (rec, flag))
        code = (b7 >> 4) & 7 if flag else 0
        factor = {c_: f for _, f, c_ in VALUES}.get(code, 1)
        check(c.peek32(BV) == code and c.peek32(KLIT) == round(KST * factor) and got == dict(r4=rec, r5=flag, kept=True),
              f"unpack flag {flag} byte 7 {b7:#x}: code {c.peek32(BV)} K {c.peek32(KLIT)}")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
