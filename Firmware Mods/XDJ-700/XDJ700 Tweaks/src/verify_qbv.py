"""Unit-test the QUANTIZE BEAT VALUE stage (build_qbv.py) on the SH-4 interpreter: the patched app's own bytes run, the stock
routines around them are stubbed.

  * hooks: the five engine pool words, the info-bar pool word, the packer / unpacker chain literals (or entry patches), the
    SAVE tail, the two LOAD pool words and the LINK apply pool word point at our entries; every chain target is the value
    the word held in the input app
  * qb_conv against a Python model of the MK2 helpers FUN_0934b2d0 (next sub-beat) / FUN_0934b42a (previous sub-beat), in
    their double arithmetic, for every site, every value and a sweep of positions (before, on and between the sub-beats,
    on / past the beats, outside the interval), plus: 1 Beat / QUANTIZE off / mode 1 / unknown return address / an empty
    interval = the stock beat; the REV sites follow r9; r0, r5, r6, r8..r14, mach and macl survive; the stack balances
  * the info bar wrapper: the stock part first, then SetGroupIndex(screen, 42, 1 + v) and (screen, 48, 1 + v); the ten value
    images at the MK2's x 352 (width kept, redraw flag of the kind-0x14 ancestor) or at the stock 408 while the A.CUE box is
    visible, nothing written once in place; no screen = stock only
  * the Utility row: 19 records, ours 3rd (under LOAD LOCK) with the four MK2 values, getter / setter = 3 - v
  * storage: packer byte 5 bits 3..4 of the current record buffer (others kept: bit 5 is BPM WITH TWO DECIMALS'),
    unpacker (r5 = 0: 1 Beat; bit 5 ignored), both chained with registers intact; a mutant with the old clear mask 0xc7
    (bit 5 cleared on every pack) must fail
  * MY SETTINGS fields: MF_tab = the field table (QUANTIZE BEAT VALUE word QV, HOT CUE AUTO LOAD /
    HOT CUE COLOR = stage 1's AUTOLD / ST, from TW_HC_SYMS when given); SAVE tail: body +0x18 / +0x19 / +0x1a = the MK2
    codes (QV 0x80 | v; AUTO LOAD 0x80 OFF / 0x81 ON / 0x82 rekordbox SETTING; COLOR 0x80 | ST), nothing else written, r7
    and r8..r14 kept, then the previous tail; LOAD / LINK: after a successful stock apply only, each byte with bit 7 and
    a known code sets its state (any other byte leaves it), NO settings packer call (the stock caller packs), r0 = the
    stock result, only the three state words written
  * DUPLICATION: the sender's unlock pool word -> qb_dup, loaded once (0x08da4d12), the sender's
    call / stores / packet literal as stock; qb_dup on a 76-byte packet: +0x3c / +0x3d / +0x3e = the same codes, the other
    73 bytes (+0x49 PHASE METER = 0 among them) untouched, then the unlock once with r4..r7, pr (the sender's return) and
    r8..r15 as the sender left them

usage: [TW_HC_SYMS=<stage 1 syms.json>] verify_qbv.py <patched app>   (reads <app>.syms.json)
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL, EmuError
import mysettings_fields as MF

APP = sys.argv[1]
B = 0x08000000
IMG = open(APP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
L = SY['labels']
QV, CH = SY['QV'], SY['chain']
MIDCTX, CONVERT = 0x09d24340, 0x08c1f6c2
INFO_POOL, INFO_FN, INFO_SCR, SGI = 0x08dbd0f0, 0x08db8864, 0x0e73561c, 0x08db5858
REC_PACK, REC_BUF, REC_IDX, REC_UNPACK = 0x08d69b92, 0x0b707dd0, 0x0e7341ec, 0x08d6a230
SAVE_TAIL, LOAD_POOLS, LINK_POOL, BODY_LINK = 0x08d995a6, (0x08d981e0, 0x08d98430), 0x08d9e3d4, 0x0ba339ec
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


class Reached(Exception):
    pass


def run_to(c, entry, target, max_steps=20000):
    """run from `entry` (pr = RET_SENTINEL) until a jump / call reaches `target`: the registers there (or {} if it never
    does). For hooks that continue into code which returns through a frame of its caller (the SAVE tail's epilogue)."""
    got = {}

    def at(cc):
        got.update(r=list(cc.r), pr=cc.pr)
        raise Reached
    stub(c, target, at)
    c.pr, c.pc, c.steps = RET_SENTINEL, entry, 0
    try:
        while c.pc != RET_SENTINEL:
            c.step()
            if c.steps > max_steps:
                raise EmuError("step limit exceeded")
    except Reached:
        pass
    return got


def ustr(a):
    a &= 0x1fffffff
    out = ''
    while True:
        ch = u16(a)
        if ch == 0:
            return out
        out += chr(ch)
        a += 2


# ================================================================================================ hooks
print("hooks")
for pool, loads, sites in SY['SITES']:
    check(u32(pool) == L['qb_conv'], f"engine pool word {pool:#x} -> qb_conv")
check(u32(INFO_POOL) == L['qb_info'], "info bar pool word -> qb_info")
ENTRY = [0xd001, 0x402b, 0x0009]
check([u16(REC_PACK + 2 * i) for i in range(3)] == ENTRY and u32(REC_PACK + 6) == L['qb_pack'], "packer entry -> qb_pack")
check([u16(REC_UNPACK + 2 * i) for i in range(3)] == ENTRY and u32(REC_UNPACK + 8) == L['qb_unpack'], "unpacker entry -> qb_unpack")
check([u16(SAVE_TAIL + 2 * i) for i in range(3)] == ENTRY and u32(SAVE_TAIL + 6) == L['qb_save_tail'], "SAVE tail -> qb_save_tail")
check(all(u32(p) == L['qb_load'] for p in LOAD_POOLS), "LOAD pool words -> qb_load")
check(u32(LINK_POOL) == L['qb_link'], "LINK pool word -> qb_link")
# the DUPLICATION sender FUN_08da4aae: its unlock pool word -> qb_dup (chained to the stock unlock)
DUP_POOL, DUP_UNLOCK, DUP_LOAD, DUP_CALL = 0x08da4dd0, 0x08cfc186, 0x08da4d12, 0x08da4d26
check(SY['DUP_POOL'] == DUP_POOL and u32(DUP_POOL) == L['qb_dup'] and CH['dup'] == DUP_UNLOCK, "DUPLICATION unlock pool word -> qb_dup")
pcl = [a for a in range(DUP_POOL - 1024, DUP_POOL, 2) if u16(a) >> 12 == 0xd and ((a + 4) & ~3) + (u16(a) & 0xff) * 4 == DUP_POOL]
pcm = [a for a in range(DUP_POOL - 1024, DUP_POOL, 2) if u16(a) >> 8 == 0xc7 and ((a + 4) & ~3) + (u16(a) & 0xff) * 4 == DUP_POOL]
check(pcl == [DUP_LOAD] and not pcm and u16(DUP_LOAD) == 0xd52f, f"the pool word is loaded once, into r5 ({[hex(a) for a in pcl]})")
check([u16(DUP_CALL - 2 * k) for k in (2, 1, 0)] == [0xe04b, 0x0c44, 0x450b] and u16(DUP_CALL + 2) == 0x64e3,
      "the sender: last packet store, then jsr @r5 with r4 = its handle (r14)")
check(u32(0x08da4d90) == MF.DUP_PKT and u16(0x08da4b7e) == 0xdc84 and u32(0x08da4dd4) == 0xa80d2124,
      "the sender's packet (r12) = 0x0ba33cc4, its DUPLICATION log string")
check([u16(0x08da4c60 + 2 * k) for k in range(6)] == [0xe03c, 0x0c54, 0xe03d, 0x0c54, 0xe03e, 0x0c54]
      and [u16(0x08da4d1a + 2 * k) for k in range(2)] == [0xe049, 0x0c44], "the sender's own +0x3c..+0x3e / +0x49 stores (0) kept")
lit = lambda name: [k for k, v in L.items() if v == u32(L[name])]
check(u32(L['qb_conv']) != 0xffffffff, "code present")

# ================================================================================================ the sub-beat model (MK2, doubles)
def mk2_next(prev, nxt, pos, sub):
    if sub < 2:
        return nxt
    if pos < prev:
        p = prev
    elif pos <= nxt:
        p = pos
    else:
        return nxt
    step = float(nxt - prev) / sub
    k = int(float(p - prev) / step) + 1
    if k < sub:
        return int(k * step) + prev
    return nxt


def mk2_prev(prev, nxt, pos, sub):
    if sub < 2:
        return prev
    if prev <= pos:
        if nxt < pos:
            pos = nxt
        step = float(nxt - prev) / sub
        k = int(float(pos - prev) / step)
        if k != 0:
            return int(k * step) + prev
    return prev


FRAME = 0x0ffe0000
seen = {}


def run_conv(site, v, prev, nxt, pos, quant=True, mode=2, r9=1, pr=None, r4=None):
    pr_, kind, po, no, so, mo = site
    c = cpu()
    c.r[15] = FRAME
    c.r[9] = r9
    c.poke32(FRAME + po, prev)
    c.poke32(FRAME + no, nxt)
    if not kind & 4:
        c.poke32(FRAME + so, pos)
    c.poke32(MIDCTX + 0x334, pos if kind & 4 else 0x7777)
    if kind & 8:
        c.poke32(FRAME + mo, mode)
    c.poke32(MIDCTX + 0x64, 3 if quant else 1)
    c.poke32(QV, v)
    c.r[0], c.r[5], c.r[6] = 0x12340000, 0x0ffd1000, 0x0ffd1004
    c.macl, c.mach = 0x55aa55aa, 0x66bb66bb
    if r4 is None:
        if kind & 2:
            r4 = nxt if r9 else prev
        else:
            r4 = nxt if kind & 1 else prev
    got = {}

    def conv(cc):
        got.update(r4=cc.r[4], r5=cc.r[5], r6=cc.r[6], r0=cc.r[0], macl=cc.macl, mach=cc.mach, sp=cc.r[15],
                   regs=all(cc.r[i] == v_ for i, v_ in SENT.items() if i != 9) and cc.r[9] == r9)
    stub(c, CONVERT, conv)
    c.call(L['qb_conv'], (r4,), pr=pr if pr is not None else pr_)
    ok = got.get('r5') == 0x0ffd1000 and got.get('r6') == 0x0ffd1004 and got.get('r0') == 0x12340000 and got.get('regs') \
        and got.get('macl') == 0x55aa55aa and got.get('mach') == 0x66bb66bb and got.get('sp') == FRAME
    return got.get('r4'), ok, r4


print("qb_conv")
random.seed(7)
for pool, loads, sites in SY['SITES']:
    for site in sites:
        pr_, kind, *_ = site
        n_ok = n_reg = n = 0
        for v in range(4):
            sub = 1 << v
            for L_ in (500, 487, 333, 1000, 469, 2):
                prev = 120000 + random.randrange(0, 5000)
                nxt = prev + L_
                poss = [prev - 50, prev, prev + 1, nxt - 1, nxt, nxt + 40] + \
                       [prev + (k * L_) // 8 + d for k in range(9) for d in (-1, 0, 1)] + [random.randrange(prev, nxt) for _ in range(12)]
                for pos in poss:
                    for r9 in ((0, 1) if kind & 2 else (1,)):
                        if kind & 2:
                            fwd = r9 != 0
                        else:
                            fwd = bool(kind & 1)
                        want = (mk2_next if fwd else mk2_prev)(prev, nxt, pos, sub)
                        got, ok, _ = run_conv(site, v, prev, nxt, pos, r9=r9)
                        n += 1
                        n_ok += got == want
                        n_reg += ok
                        if got != want and n - n_ok <= 3:
                            print(f"    site {pr_:#x} v{v} prev {prev} next {nxt} pos {pos} r9 {r9}: got {got} want {want}")
        check(n_ok == n, f"site {pr_:#x} kind {kind}: sub-beat target = MK2 model ({n_ok}/{n})")
        check(n_reg == n, f"site {pr_:#x}: r0 r5 r6 r8..r14 mach macl kept, stack balanced ({n_reg}/{n})")
        # the stock beat in every other case
        prev, nxt, pos = 50000, 50500, 50310
        for v in range(4):
            g, ok, r4 = run_conv(site, v, prev, nxt, pos, quant=False)
            check(g == r4 and ok, f"site {pr_:#x} v{v}: QUANTIZE off -> stock beat")
        g, ok, r4 = run_conv(site, 0, prev, nxt, pos)
        check(g == r4 and ok, f"site {pr_:#x}: 1 Beat -> stock beat")
        g, ok, r4 = run_conv(site, 2, prev, nxt, pos, pr=pr_ + 0x40)
        check(g == r4 and ok, f"site {pr_:#x}: another return address -> stock")
        g, ok, r4 = run_conv(site, 2, prev, prev, pos)
        check(g == r4 and ok, f"site {pr_:#x}: empty beat interval -> stock")
        g, ok, r4 = run_conv(site, 2, nxt, prev, pos)
        check(g == r4 and ok, f"site {pr_:#x}: reversed interval -> stock")
        if kind & 8:
            g, ok, r4 = run_conv(site, 3, prev, nxt, pos, mode=1)
            check(g == r4 and ok, f"site {pr_:#x}: mode 1 (on the beat) -> stock")
            g, ok, r4 = run_conv(site, 3, prev, nxt, pos, mode=2)
            check(g != r4, f"site {pr_:#x}: mode 2 -> sub-beat")
        # a worked example (1/4 at 120 BPM)
        g, _, _ = run_conv(site, 2, 10000, 10500, 10130, r9=1)
        want = 10250 if (kind & 1 or kind & 2) else 10125
        check(g == want, f"site {pr_:#x}: 1/4, beats 10000/10500, pos 10130 -> {want} (got {g})")

# ================================================================================================ info bar
print("info bar")
GETNODE, N_ACUE = 0x08db57b4, 35
VALUE_NODES, X_MK2, X_STOCK = SY['VALUE_NODES'], SY['X_MK2'], SY['X_STOCK']
SCR = 0x0b1f9cfc
NODEBASE, ROOT, GROUP = 0x0c800000, 0x0c7ff000, 0x0c7ff800


def info_rig(v, acue, start_x=408, scr=SCR, acue_node=True):
    c = cpu()
    c.poke32(QV, v)
    c.poke32(INFO_SCR, scr)
    c.wb(ROOT + 4, 0x14); c.poke32(ROOT + 0x58, 0)                 # the redraw owner (kind 0x14)
    c.wb(GROUP + 4, 0x0b); c.poke32(GROUP + 8, ROOT)               # the group node, child of it
    nodes = {}
    for i in VALUE_NODES + [N_ACUE]:
        n = NODEBASE + 0x100 * i
        c.wb(n + 4, 0x0a); c.poke32(n + 8, GROUP)
        c.poke32(n + 0x0c, int(acue) if i == N_ACUE else 1)
        x = 353 if i == N_ACUE else start_x
        w = 48 if i == N_ACUE else 88
        c.poke32(n + 0x18, 21 << 16 | x); c.poke32(n + 0x1c, 35 << 16 | (x + w))
        nodes[i] = n
    calls = []
    stub(c, INFO_FN, lambda cc: calls.append('stock'))
    stub(c, SGI, lambda cc: calls.append((cc.r[4], cc.r[5], cc.r[6])))

    def getnode(cc):
        calls.append(('get', cc.r[4], cc.r[5]))
        cc.r[0] = 0 if (cc.r[5] == N_ACUE and not acue_node) else nodes.get(cc.r[5], 0)
    stub(c, GETNODE, getnode)
    return c, calls, nodes


for v in range(4):
    for acue in (0, 1):
        c, calls, nodes = info_rig(v, acue)
        c.call(L['qb_info'])
        want_x = X_STOCK if acue else X_MK2
        sg = [x for x in calls if isinstance(x, tuple) and x[0] != 'get']
        check(calls[0] == 'stock' and sg == [(SCR, 42, 1 + v), (SCR, 48, 1 + v)] and kept(c), f"v{v} A.CUE {acue}: stock, then SetGroupIndex {sg}")
        boxes = {i: (c.peek32(nodes[i] + 0x18), c.peek32(nodes[i] + 0x1c)) for i in VALUE_NODES}
        ok = all(b == (21 << 16 | want_x, 35 << 16 | (want_x + 88)) for b in boxes.values())
        acue_box = (c.peek32(nodes[N_ACUE] + 0x18), c.peek32(nodes[N_ACUE] + 0x1c)) == (21 << 16 | 353, 35 << 16 | 401)
        moved = want_x != 408
        check(ok and acue_box and c.peek32(ROOT + 0x58) == int(moved),
              f"v{v} A.CUE {acue}: the ten value images at x {want_x} (width kept), A.CUE box untouched, redraw flag {c.peek32(ROOT + 0x58)}")
        # second frame: already in place -> nothing written, no redraw
        c.poke32(ROOT + 0x58, 0)
        c.writes.clear()
        c.call(L['qb_info'])
        node_writes = [w for w in c.writes if NODEBASE <= w[0] < NODEBASE + 0x100 * 64]
        check(not node_writes and c.peek32(ROOT + 0x58) == 0, f"v{v} A.CUE {acue}: steady state, no writes ({len(node_writes)})")
# A.CUE switched on while the label sits at the MK2 place -> back to 408
c, calls, nodes = info_rig(2, 1, start_x=X_MK2)
c.call(L['qb_info'])
check(all(c.peek32(nodes[i] + 0x18) & 0xffff == X_STOCK for i in VALUE_NODES) and c.peek32(ROOT + 0x58) == 1, "A.CUE on: label back right of the box")
# no screen -> stock only
c, calls, nodes = info_rig(1, 0, scr=0)
c.call(L['qb_info'])
check(calls == ['stock'], f"no screen -> stock only {calls}")
# no A.CUE node -> no moves
c, calls, nodes = info_rig(1, 0, acue_node=False)
c.call(L['qb_info'])
check(all(c.peek32(nodes[i] + 0x18) & 0xffff == 408 for i in VALUE_NODES), "no A.CUE node -> positions untouched")
c, calls, nodes = info_rig(9, 0)
c.call(L['qb_info'])
check([x[2] for x in calls if isinstance(x, tuple) and x[0] != 'get'] == [1, 1], "bad value -> child 1 (1 Beat)")

# ================================================================================================ Utility row
print("Utility row")
ARR, N = u32(LIT_BASE[0]), u32(u32(LIT_CNT[0]))
# (no project adds a UTILITY row before this stage)
check(all(u32(a) == ARR for a in LIT_BASE) and all(u32(a) == u32(LIT_CNT[0]) for a in LIT_CNT) and N == 19,
      f"array literals, 19 rows ({N})")
labs = [ustr(u32(ARR + 0x34 * i)) for i in range(N)]
check(labs[:6] == ['PLAY MODE', 'LOAD LOCK', 'QUANTIZE BEAT VALUE', 'HOT CUE AUTO LOAD', 'HOT CUE COLOR', 'AUTO CUE LEVEL'],
      f"order {labs[:6]}")
r = ARR + 0x34 * labs.index('QUANTIZE BEAT VALUE')
check(u32(r + 8) == 4 and [ustr(u32(u32(r + 4) + 4 * i)) for i in range(4)] == ['1/8 Beat', '1/4 Beat', '1/2 Beat', '1 Beat'], "values")
check(u32(r + 0x1c) == SY['DISP'] and u32(r + 0x28) == SY['COMMIT'], "display / commit clones")
for v in range(4):
    c = cpu(); c.poke32(QV, v)
    check(c.call(L['qb_get']) == 3 - v, f"getter v{v} -> row {3 - v}")
for idx in range(4):
    c = cpu(); c.call(L['qb_set'], (idx,))
    check(c.peek32(QV) == 3 - idx and kept(c), f"setter row {idx} -> v{3 - idx}")
c = cpu(); c.call(L['qb_set'], (7,))
check(c.peek32(QV) == 0, "setter out of range -> 1 Beat")
# the clones call our getter / setter
DISP, COMMIT = SY['DISP'], SY['COMMIT']
pool_vals = lambda a, n: {u32(x) for x in range(a, a + n + 64, 2) if x % 4 == 0}
check(L['qb_get'] in pool_vals(DISP, 0xb0) and 0x08cf43f8 not in pool_vals(DISP, 0xb0), "display clone uses qb_get")
check(L['qb_set'] in pool_vals(COMMIT, 0x28) and 0x08cf43ec not in pool_vals(COMMIT, 0x28), "commit clone uses qb_set")

# ================================================================================================ storage
print("storage")


def pack_cases(image):
    """the packer on every index / value / old byte: [(ok, message)]"""
    out = []
    for idx in (0, 1):
        for v in range(4):
            for old in (0x00, 0xff, 0x04, 0x38, 0x20, 0xdf):
                c = CPU(bytearray(image))
                for i, x in SENT.items():
                    c.r[i] = x
                c.r[15] = 0x0fff0000
                c.poke32(REC_IDX, idx)
                c.wb(REC_BUF + idx * 40 + 5, old)
                c.poke32(QV, v)
                got = {}
                stub(c, CH['pack'], lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], kept=kept(cc), sp=cc.r[15]))
                c.call(L['qb_pack'], (0x1111, 0x2222))
                b = c.rb(REC_BUF + idx * 40 + 5)
                out.append((b == (old & 0xe7) | v << 3 and got.get('r4') == 0x1111 and got.get('r5') == 0x2222 and
                            got.get('kept'), f"pack idx {idx} v{v} old {old:#x} -> {b:#x} (bit 5 and the others kept)"))
    return out


for ok_, msg_ in pack_cases(IMG):
    check(ok_, msg_)
# the mutant: the old clear mask 0xc7 (bits 3..5) in qb_pack must fail some case
_m = [a for a in range(L['qb_pack'], L['qb_pack'] + 0x40, 2) if u16(a) == 0xc9e7]
check(len(_m) == 1, f"qb_pack holds one `and #0xe7,r0` {[hex(a) for a in _m]}")
if len(_m) == 1:
    _mi = bytearray(IMG)
    struct.pack_into('<H', _mi, _m[0] - B, 0xc9c7)
    check(not all(ok_ for ok_, msg_ in pack_cases(bytes(_mi))), "mutant `and #0xc7` (clears bit 5) caught")
for flag in (0, 1):
    for b5 in (0x00, 0x04, 0x08, 0x10, 0x18, 0x20, 0x28, 0x38, 0x3c, 0xc7, 0xff):
        c = cpu()
        rec = 0x0ffc0000
        c.wb(rec + 5, b5)
        c.poke32(QV, 2)
        got = {}
        stub(c, CH['unpack'], lambda cc: got.update(r4=cc.r[4], r5=cc.r[5], kept=kept(cc)))
        c.call(L['qb_unpack'], (rec, flag))
        want = (b5 >> 3) & 3 if flag else 0
        check(c.peek32(QV) == want and got.get('r4') == rec and got.get('r5') == flag and got.get('kept'),
              f"unpack flag {flag} byte5 {b5:#x} -> v{c.peek32(QV)} (want {want})")
# ================================================================================================ MY SETTINGS fields
print("MY SETTINGS fields")
ST, AUTOLD = SY['ST'], SY['AUTOLD']
if os.environ.get('TW_HC_SYMS'):
    hc = json.load(open(os.environ['TW_HC_SYMS']))
    check((hc['ST'], hc['AUTOLD']) == (ST, AUTOLD), f"stage 1's ST / AUTOLD = TW_HC_SYMS ({hc['ST']:#x} / {hc['AUTOLD']:#x})")
check(AUTOLD == ST + 0x30, "AUTOLD = ST + 0x30 (stage 1's layout)")
STATE = {'QV': QV, 'AUTOLD': AUTOLD, 'ST': ST}
NF = len(SY['MF_FIELDS'])
check(SY['MF_FIELDS'] == list(MF.QBV_FIELDS) and NF == 3, f"fields {SY['MF_FIELDS']}")
check(IMG[SY['MF_tab'] - B:SY['MF_tab'] - B + MF.MF_ENT * NF] == MF.mf_tab_bytes(MF.QBV_FIELDS, STATE), "MF_tab = the field table")
# the MK2 / rekordbox codes, written out here (not taken from the table): state -> byte, byte -> state (None: left as it is)
ENC = {'QV': {0: 0x80, 1: 0x81, 2: 0x82, 3: 0x83},
       'AUTOLD': {0: 0x82, 1: 0x81, 2: 0x80},                  # 0 rekordbox SETTING / 1 ON / 2 OFF -> 0x82 / 0x81 / 0x80
       'ST': {0: 0x80, 1: 0x81}}
OFF = {'QV': 0x18, 'AUTOLD': 0x19, 'ST': 0x1a}                   # MYSETTING body; DUPLICATION packet + 0x24
for k, f in (('QV', 'QUANTIZE BEAT VALUE'), ('AUTOLD', 'HOT CUE AUTO LOAD'), ('ST', 'HOT CUE COLOR')):
    F_ = MF.FIELD[f]
    check(F_.myset == OFF[k] and F_.dupoff == OFF[k] + 0x24 and all(F_.enc(v) == b for v, b in ENC[k].items())
          and all(F_.dec(b) == v for v, b in ENC[k].items()), f"the table's {f}: offsets, codes")


def enc_of(k, v):
    return ENC[k].get(v, ENC[k][0])                         # an out-of-range state is written as state 0


def dec_of(k, b, old):
    for v, e in ENC[k].items():
        if e == b:
            return v
    return old                                               # no bit 7, or an unknown code: unchanged


OUTR = {'QV': 7, 'AUTOLD': 3, 'ST': 5}                       # out of range (never set by the setters / readers)
random.seed(11)
combos = [(q, a, s_) for q in range(4) for a in range(3) for s_ in range(2)] + [(OUTR['QV'], OUTR['AUTOLD'], OUTR['ST'])]
for q, a, s_ in combos:
    c = cpu()
    body = 0x0ffb0000
    pat = [random.randrange(256) for _ in range(0x30)]
    for i_, b_ in enumerate(pat):
        c.wb(body + i_, b_)
    c.poke32(QV, q); c.poke32(AUTOLD, a); c.poke32(ST, s_)
    c.r[7] = body + 0x23
    c.writes.clear()
    g = run_to(c, L['qb_save_tail'], CH['tail'])            # (the tail it continues at ends in FUN_08d994a8's epilogue)
    got = dict(r7=g['r'][7], kept=g['r'][8:15] == [SENT[i] for i in range(8, 15)], sp=g['r'][15]) if g else {}
    want = dict(enumerate(pat))
    want.update({OFF['QV']: enc_of('QV', q), OFF['AUTOLD']: enc_of('AUTOLD', a), OFF['ST']: enc_of('ST', s_)})
    gotb = {i_: c.rb(body + i_) for i_ in range(0x30)}
    wr = sorted({w[0] for w in c.writes if w[0] < 0x0fff0000 - 0x100})      # (outside the stack)
    check(gotb == want and wr == [(body + OFF[k]) & 0x1fffffff for k in ('QV', 'AUTOLD', 'ST')]
          and got.get('r7') == body + 0x23 and got.get('kept') and got.get('sp') == 0x0fff0000,
          f"SAVE tail QV {q} AUTOLD {a} ST {s_}: +0x18.. = {[hex(gotb[o]) for o in (0x18, 0x19, 0x1a)]}, writes {[hex(x) for x in wr]}")
BYTES = {'QV': [0x80, 0x81, 0x82, 0x83, 0x00, 0x03, 0x84, 0xff], 'AUTOLD': [0x80, 0x81, 0x82, 0x83, 0x00, 0x02, 0xff],
         'ST': [0x80, 0x81, 0x82, 0x00, 0x01, 0xff]}
cases = [(b0, b1, b2) for b0 in BYTES['QV'][:5] for b1 in BYTES['AUTOLD'][:5] for b2 in BYTES['ST'][:4]]
cases += [(random.choice(BYTES['QV']), random.choice(BYTES['AUTOLD']), random.choice(BYTES['ST'])) for _ in range(40)]
for which in ('load', 'link'):
    for ret in (1, 0):
        bad = 0
        for b0, b1, b2 in (cases if ret == 1 else cases[:12]):
            c = cpu()
            body = 0x0ffa0000 if which == 'load' else BODY_LINK
            c.wb(body + 0x18, b0); c.wb(body + 0x19, b1); c.wb(body + 0x1a, b2)
            old = {'QV': 1, 'AUTOLD': 1, 'ST': 1}
            for k, v in old.items():
                c.poke32(STATE[k], v)
            packs, applied = [], []

            def f_apply(cc, ret=ret):
                applied.append(cc.r[4])
                cc.r[0] = ret
            stub(c, CH[which], f_apply)
            stub(c, REC_PACK, lambda cc: packs.append(1))
            c.writes.clear()
            r0 = c.call(L['qb_' + which], (body,) if which == 'load' else ())
            want = {k: (dec_of(k, b, old[k]) if ret == 1 else old[k]) for k, b in zip(('QV', 'AUTOLD', 'ST'), (b0, b1, b2))}
            gotv = {k: c.peek32(STATE[k]) for k in STATE}
            wr = {w[0] for w in c.writes if w[0] < 0x0fff0000 - 0x100}
            ok = r0 == ret and gotv == want and not packs and kept(c) and len(applied) == 1 and \
                wr <= {(STATE[k] + i_) & 0x1fffffff for k in STATE for i_ in range(4)} and \
                (which == 'link' or applied[0] == body)
            if not ok:
                bad += 1
                if bad <= 3:
                    print(f"    {which} ret {ret} bytes {b0:#x} {b1:#x} {b2:#x}: states {gotv} want {want}, packs {packs}, r0 {r0}")
        check(bad == 0, f"{which} ret {ret}: the fields applied with bit 7 + a known code only, no pack, r0 kept ({bad} bad)")

# ================================================================================================ DUPLICATION
print("DUPLICATION")
PKT = MF.DUP_PKT
for q, a, s_ in combos:
    c = cpu()
    pkt = [random.randrange(256) for _ in range(MF.DUP_LEN)]
    for o_ in list(range(0x3c, 0x44)) + [0x49, 0x4a, 0x4b]:
        pkt[o_] = 0                                          # what the stock sender stored there
    for i_, b_ in enumerate(pkt):
        c.wb(PKT + i_, b_)
    c.wb(PKT - 1, 0x5a); c.wb(PKT + MF.DUP_LEN, 0xa5)
    c.poke32(QV, q); c.poke32(AUTOLD, a); c.poke32(ST, s_)
    seen = []
    stub(c, DUP_UNLOCK, lambda cc: seen.append(dict(r=list(cc.r), pr=cc.pr, pkt=[cc.rb(PKT + i_) for i_ in range(MF.DUP_LEN)])))
    c.r[5], c.r[6], c.r[7] = L['qb_dup'], 0x66660006, 0x77770007   # r5 = the pool word the sender loaded
    c.writes.clear()
    c.call(L['qb_dup'], (0x0c123450,), pr=DUP_CALL + 4)
    want = list(pkt)
    want[0x3c], want[0x3d], want[0x3e] = enc_of('QV', q), enc_of('AUTOLD', a), enc_of('ST', s_)
    wr = sorted({w[0] for w in c.writes if w[0] < 0x0fff0000 - 0x100})
    ok = len(seen) == 1 and seen[0]['pkt'] == want and seen[0]['pr'] == DUP_CALL + 4 and \
        seen[0]['r'][4:8] == [0x0c123450, L['qb_dup'], 0x66660006, 0x77770007] and \
        seen[0]['r'][8:15] == [SENT[i] for i in range(8, 15)] and seen[0]['r'][15] == 0x0fff0000 and \
        wr == [(PKT + o_) & 0x1fffffff for o_ in (0x3c, 0x3d, 0x3e)] and c.rb(PKT - 1) == 0x5a and c.rb(PKT + MF.DUP_LEN) == 0xa5
    check(ok, f"DUPLICATION QV {q} AUTOLD {a} ST {s_}: +0x3c.. {[hex(x) for x in (seen[0]['pkt'][0x3c:0x3f] if seen else [])]}, "
              f"+0x49 {seen[0]['pkt'][0x49] if seen else None}, unlock {len(seen)}, writes {[hex(x) for x in wr]}")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
