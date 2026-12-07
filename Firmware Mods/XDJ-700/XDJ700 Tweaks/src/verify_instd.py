"""Unit-test the INSTANT DOUBLES stage (build_instd.py) on the SH-4 interpreter.

  * only the stage's hook words and its own area differ from the input app; the duplicate request block is stock (the
    MK2 sends it without turning sync on)
  * the load start's same-track test runs whatever the sync state (0x08d3a1d0 `sett`, as the MK2's 0x09485fe8 test),
    and goes on for a master that plays (3) or loops (4), nothing else (0x08d3a1fa, MK2 0x0948601a / 0x0948601e)
  * the hidden-follow flag: set to 1 at the load start for bit 30 with the sync state not 1, else 0, then the displaced
    store and call; the follow function's flag block gives what the MK2's own block (0x0948ecf2..0x0948ed48, run here
    on the MK2 image) gives for every flag / sync / A / B combination, then the displaced unlock; the record clear
    clears exactly what the stock one does and steps the flag by caller (load done 1 -> 2, outer 0xb / 0xe -> 0)
  * SYNC handler touch branch: the hold timer is armed for sync state 0 and 1 (the MK2's FUN_09540e52), the release /
    hold paths untouched
  * gate: the deck task's sync state check goes on for state 0 and 1 and fails for anything else (MK2 0x094fc21e /
    0x094fc22e), with the stock instructions around it
  * image ids 898..901: the MK2's SYNC - INST.D. images 1477..1480 (pixel for pixel, records as the accessor fills
    them in) unless the link block + 0x1674 is 4 (FUN_08cfa630, the MK2's FUN_09444d92) -> the stock plain images;
    every other id on to the accessor's previous owner with r0 / r4 as the head leaves them; r2 and macl kept
  * no PC-relative load / branch in a delay slot of the stage's code

usage: verify_instd.py <patched app> <input app> <XDJ-1000MK2 app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL, EmuError

APP, INP, MK2APP = sys.argv[1], sys.argv[2], sys.argv[3]
B = 0x08000000
IMG = open(APP, 'rb').read()
INIMG = open(INP, 'rb').read()
MK2 = open(MK2APP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
L = SY['labels']
HK = SY['hooks']
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
u16 = lambda a: struct.unpack_from('<H', IMG, a - B)[0]
in16 = lambda a: struct.unpack_from('<H', INIMG, a - B)[0]

PRESS, POS, GATE, ACC_LIT = HK['press'], HK['pos'], HK['gate'], HK['acc']
ST, LS, FOL, REC = HK['st'], HK['ls'], HK['fol'], HK['rec']
DD, POS_GO, POS_SKIP, ST_BACK, LS_BACK, FOL_BACK = 0x08d9eb0e, 0x08d3a1d8, 0x08d3a256, 0x08d3a204, 0x08d3a358, 0x08d41290
LS_264, LS_FN, UNLOCK, REL, REC_TAB = 0x0b6c4264, 0x08d4b2aa, 0x08dff264, 0x08d9cab6, 0x0b6c3cb8
FOL_A, FOL_B = 0x0b6c3eb4, 0x0b6c3eb8
IDF = SY['IDF']
FAIL2, CONT = 0x08d9ea64, 0x08d9ea56
ARM, RELEASE = 0x08d53262, 0x08d53236
STATE_FN = 0x08cfa664
CTL = SY['CTL']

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


def run_until(c, entry, stops, max_steps=2000):
    """run from entry until pc is one of stops; returns the stop"""
    c.pc = entry
    c.steps = 0
    while c.pc not in stops:
        c.step()
        if c.steps > max_steps:
            raise EmuError("step limit exceeded")
    return c.pc


def run(c, entry, max_steps=20000):
    c.pr = RET_SENTINEL
    return run_until(c, entry, {RET_SENTINEL}, max_steps) and c.r[0]


# ------------------------------------------------------------------------------------------------ static
print("hooks")
check(u16(PRESS) == 0x0008 and in16(PRESS) == 0x2008, "touch branch: tst r0,r0 -> clrt")
check([u16(GATE), u16(GATE + 2)] == HK['gate_new'] == [0x2008, 0x8b06] and [in16(GATE), in16(GATE + 2)] == [0xa0ad, 0x0009],
      "gate: bra fail / nop -> tst r0,r0 / bf fail2")
check(u32(ACC_LIT) == L['id_acc'] and SY['ACC_PREV'] == struct.unpack_from('<I', INIMG, ACC_LIT - B)[0], "accessor literal / chain")
check(IMG[DD - B:DD - B + 10] == INIMG[DD - B:DD - B + 10], "the duplicate request block is stock (no sync-on)")
H2 = lambda t: (0xd101, 0x412b, 0x0009, t)
check(struct.unpack_from('<HHHI', IMG, ST - B) == H2(L['id_st']) and ST % 4 == 2, "state hook (0x08d3a1fa)")
check(struct.unpack_from('<HHHI', IMG, LS - B) == H2(L['id_ls']) and LS % 4 == 2, "load start flag hook (0x08d3a34e)")
check(struct.unpack_from('<HHHI', IMG, REC - B) == H2(L['id_rec']) and REC % 4 == 2, "record clear hook (0x08d3ac6a)")
check(struct.unpack_from('<HHHHI', IMG, FOL - B) == (0xd101, 0x412b, 0x0009, 0x0009, L['id_fol']) and FOL % 4 == 0,
      "follow hook (0x08d41284, literal at +8)")
check(struct.unpack_from('<I', IMG, IDF - B)[0] == 0, "flag word starts at 0")
check(u16(POS) == 0x0018 and in16(POS) == 0x8801, "load start: cmp/eq #1,r0 -> sett")
check(struct.unpack_from('<5H', IMG, 0x08d5331a - B) == struct.unpack_from('<5H', INIMG, 0x08d5331a - B),
      "the SYNC handler's hold branch is the stock one (it posts 0x01000000 only, as the MK2's)")
ranges = [(PRESS, 2), (POS, 2), (GATE, 4), (ACC_LIT, 4), (ST, 10), (LS, 10), (REC, 10), (FOL, 12)]
diff = [B + i for i in range(min(len(IMG), len(INIMG))) if IMG[i] != INIMG[i]
        and not any(s <= B + i < s + n for s, n in ranges)]
check(diff == [], f"other bytes changed: {[hex(x) for x in diff[:8]]}")
check(len(IMG) == SY['AREA_END'] - B and set(INIMG[SY['AREA'] - B:]) <= {0xff}, "appended area")
DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) in (0xc700, 0x8900, 0x8b00) or DELAYED(w)
lo, hi = SY['code']
pools = set()
for addr in range(lo, hi, 2):
    w = u16(addr)
    if w >> 12 == 0xd: pools.update({(addr & ~3) + 4 + (w & 0xff) * 4 + k for k in (0, 2)})
    if w >> 12 == 0x9: pools.add(addr + 4 + (w & 0xff) * 2)
bad = [hex(a + 2) for a in range(lo, hi - 2, 2) if a not in pools and a + 2 not in pools and DELAYED(u16(a)) and PCREL(u16(a + 2))]
check(bad == [], f"illegal delay slots {bad}")
# the patched stock spots: what follows a delayed branch there is not PC-relative
check(not DELAYED(u16(GATE)) and not DELAYED(u16(GATE + 2)), "gate: no delayed branch (0x08d9ea56 is a pc-relative load)")

# ------------------------------------------------------------------------------------------------ position
print("load start: same-track test")
for state in (0, 1, 2):
    c = cpu()
    stub(c, STATE_FN, lambda c, s=state: c.r.__setitem__(0, s))
    c.r[14] = 0xffe7ffff
    c.fpscr = 0x00040001
    check(run_until(c, POS - 8, {POS_GO, POS_SKIP}) == POS_GO, f"sync state {state}: the test runs")

print("load start: the master's player state")
MASTER = 2
for pst in range(0, 18):
    c = cpu()
    stub(c, STATE_FN, lambda c: c.r.__setitem__(0, 0))
    c.r[14] = 0xffe7ffff
    c.fpscr = 0x00040001
    c.poke32(0x0b6c4274, 0)
    c.poke32(0x0b6c3eec, MASTER)
    c.poke32(0x0a8d01c8 + MASTER * 0x11c, pst)
    sp0 = c.r[15]
    stop = run_until(c, POS - 8, {ST_BACK, POS_SKIP})
    if pst in (3, 4):
        check(stop == ST_BACK and c.r[15] == sp0 - 4 and c.peek32(sp0 - 4) == sp0 and c.r[6] == sp0 and
              all(c.r[i] == v for i, v in SENT.items() if i != 14), f"master state {pst}: on to the same-track test")
    else:
        check(stop == POS_SKIP and c.r[15] == sp0, f"master state {pst}: no bit 30")
for n in (0, 0xff):
    c = cpu()
    stub(c, STATE_FN, lambda c: c.r.__setitem__(0, 1))
    c.r[14] = 0xffe7ffff
    c.poke32(0x0b6c4274, 0)
    c.poke32(0x0b6c3eec, n)
    c.poke32(0x0a8d01c8 + (n & 0xff) * 0x11c, 3)
    check(run_until(c, POS - 8, {ST_BACK, POS_SKIP}) == POS_SKIP, f"master number {n:#x}: no bit 30 (stock checks kept)")

# ------------------------------------------------------------------------------------------------ hidden follow: load start
print("hidden follow: load start")
for bit30 in (0, 1):
    for state in (0, 1, 2):
        for before in (0, 1, 2, 777):
            c = cpu()
            calls = []
            def getst(c, s=state):
                calls.append('state')
                c.r[0] = s
                for i in range(1, 8): c.r[i] = 0xdead0000 + i
                c.fpscr = 0x00180001
            stub(c, STATE_FN, getst)
            def fn(c):
                calls.append(('fn', c.peek32(LS_264), c.peek32(IDF)))
                for i in range(0, 8): c.r[i] = 0xbeef0000 + i
                c.fpscr = 0x00180001
            stub(c, LS_FN, fn)
            c.poke32(IDF, before)
            c.poke32(LS_264, 7)
            c.r[13] = bit30
            c.r[14] = 0xffe7ffff
            c.fpscr = 0x00040001
            c.pr = 0x12345678
            stop = run_until(c, LS - 2, {LS_BACK})
            want = 1 if bit30 and state != 1 else 0
            check(stop == LS_BACK and c.peek32(IDF) == want and calls[-1] == ('fn', 2, want) and
                  calls[:-1] == (['state'] if bit30 else []) and c.r[13] == bit30 and c.r[5] == 0x00180001 and
                  c.pr == 0x12345678 and all(c.r[i] == v for i, v in SENT.items() if i not in (13, 14)),
                  f"bit 30 {bit30}, sync state {state}, flag {before} -> {c.peek32(IDF)} (want {want}), {calls}")

# ------------------------------------------------------------------------------------------------ hidden follow: the block
print("hidden follow: the follow function's flag block vs the MK2's own")


def mk2_block(flag, r10, a, b):
    """the MK2's 0x0948ecf2..0x0948ed48 on the MK2 image: (flag after, r10 after, release called)"""
    c = CPU(bytearray(MK2))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    c.r[10] = r10
    c.r[14] = 0xffe7ffff
    c.poke32(0x0d5ae9bc, flag)
    c.poke32(0x0d5ae914, a)
    c.poke32(0x0d5ae918, b)
    rel = []
    stub(c, 0x094f9f22, lambda c: rel.append(1))
    run_until(c, 0x0948ecf2, {0x0948ed48})
    return c.peek32(0x0d5ae9bc), c.r[10], bool(rel)


combos = 0
for flag in (0, 1, 2, 3, 500, 999, 1000, 1001, 0x7fffffff):
    for r10 in (0, 1):
        for a in (0, 1):
            for b in (0, 1, 2, 3, 4, 5, 6, 7, 8):
                want = mk2_block(flag, r10, a, b)
                c = cpu()
                c.r[10] = r10
                c.r[12] = 0x00000001
                c.r[14] = 0xffe7ffff
                c.fpscr = 0x00040001
                c.poke32(IDF, flag)
                c.poke32(FOL_A, a)
                c.poke32(FOL_B, b)
                seq = []
                def rel(c):
                    seq.append('rel')
                    for i in range(0, 8): c.r[i] = 0xdead0000 + i
                    c.fpscr = 0x00180001
                def unl(c):
                    seq.append('unlock')
                    for i in range(0, 8): c.r[i] = 0xbeef0000 + i
                    c.fpscr = 0x00180001
                stub(c, REL, rel)
                stub(c, UNLOCK, unl)
                c.pr = 0x12345678
                stop = run_until(c, FOL, {FOL_BACK})
                got = (c.peek32(IDF), c.r[10], 'rel' in seq)
                ok = (stop == FOL_BACK and got == want and seq == (['rel'] if want[2] else []) + ['unlock'] and
                      c.T == (c.r[10] == 0) and c.r[2] == 0x00180001 & 0xffe7ffff and c.peek32(FOL_A) == a and
                      c.peek32(FOL_B) == b and c.pr == 0x12345678 and
                      all(c.r[i] == v for i, v in SENT.items() if i not in (10, 12, 14)) and c.r[12] == 1)
                combos += 1
                if not ok:
                    check(False, f"flag {flag} sync {r10} A {a} B {b}: 700 {got} {seq}, MK2 {want}")
check(True, f"{combos} combinations as the MK2's block")
# the walk the MK2 does after a duplicate: 1 while loading, 2 after, then up to 1000 and off
c_flag, steps, r = 2, 0, None
while c_flag:
    c_flag, r10, rel = mk2_block(c_flag, 0, 1, 1)
    steps += 1
check(steps == 999, f"MK2 block: 2 -> off after {steps} calls")

# ------------------------------------------------------------------------------------------------ hidden follow: steps
print("hidden follow: the record clear and the flag steps")
STEP, CLEAR, OTHER = [0x08d4c56c, 0x08d4c9d8], [0x08d4bf22, 0x08d4beee], [0x08d4c5ee, 0x08d31d94, 0x08d4b7a8, 0x08d4c7fa]
for ret in STEP + CLEAR + OTHER:
    for before in (0, 1, 2, 5):
        for player in (0, 1, 3, 0x104):
            outs = []
            for app in (IMG, INIMG):
                c = CPU(bytearray(app))
                for i, v in SENT.items():
                    c.r[i] = v
                c.r[15] = 0x0fff0000
                for k in range(0, 24 * 8, 4):
                    c.poke32(REC_TAB - 8 + k, 0xa5a50000 + k)
                c.poke32(IDF, before)
                c.r[0] = 0x00c0ffee
                c.r[4] = player
                c.pr = ret
                run_until(c, REC, {ret})
                outs.append((bytes(c.rb(REC_TAB - 8 + k) for k in range(24 * 8)), c.peek32(IDF), c.r[0],
                             [c.r[i] for i in SENT]))
            want = (2 if before == 1 else before) if ret in STEP else 0 if ret in CLEAR else before
            check(outs[0][0] == outs[1][0] and outs[0][2] == outs[1][2] == 0x00c0ffee and outs[0][3] == outs[1][3] and
                  outs[0][1] == want, f"caller {ret:#x}, flag {before}, player {player:#x}: flag {outs[0][1]} (want {want})")

# ------------------------------------------------------------------------------------------------ touch branch
print("SYNC handler touch branch")
for state in (0, 1, 2):
    c = cpu()
    stub(c, STATE_FN, lambda c, s=state: c.r.__setitem__(0, s))
    c.fpscr = 0x00040001
    c.pr = 0x12345678
    stop = run_until(c, PRESS - 8, {ARM, RELEASE})
    check(stop == ARM, f"state {state}: on to the hold timer")
c = cpu()
stub(c, STATE_FN, lambda c: c.r.__setitem__(0, 0))
check(run_until(c, PRESS - 8, {ARM, RELEASE}) == ARM, "the getter is still called and ignored")

# ------------------------------------------------------------------------------------------------ gate
print("deck task gate")
for state, want in ((1, CONT), (0, CONT), (2, FAIL2), (3, FAIL2), (0xffffffff, FAIL2), (0x100, FAIL2), (0x101, FAIL2)):
    c = cpu()
    stub(c, STATE_FN, lambda c, s=state: c.r.__setitem__(0, s))
    c.r[12] = 0x00040001
    c.r[13] = 0xffe7ffff
    c.r[14] = STATE_FN
    c.fpscr = 0x00040001
    stop = run_until(c, 0x08d9ea44, {CONT, FAIL2})
    check(stop == want and (c.fpscr & 0x00180000) == 0, f"state {state:#x}: {'goes on' if want == CONT else 'fails'} ({stop:#x})")

# ------------------------------------------------------------------------------------------------ images
print("SYNC images")
for ctl in (0, 1, 2, 3, 5, 4):
    for k in range(4):
        c = cpu()
        c.poke32(CTL, ctl)
        c.macl = 0x13572468
        c.r[2] = 0x2222
        c.r[4] = SY['SYNC_ID0'] + k
        c.r[0] = L['id_acc']
        seen = {}
        def prev(c):
            seen['r0'], seen['r4'] = c.r[0], c.r[4]
            c.r[0] = 0x777
        stub(c, SY['ACC_PREV'], prev)
        r = run(c, L['id_acc'])
        same = c.macl == 0x13572468 and c.r[2] == 0x2222 and all(c.r[i] == v for i, v in SENT.items())
        if ctl == 4:
            check(r == 0x777 and seen == {'r0': SY['ACC_PREV'], 'r4': SY['SYNC_ID0'] + k} and same,
                  f"control mode: id {SY['SYNC_ID0'] + k} -> the stock image")
            continue
        mid = SY['MK2_INSTD'][k]
        rec = IMG[r - B:r - B + 44]
        mr = MK2[0x08120000 + mid * 44 - B:0x08120000 + mid * 44 + 44 - B]
        w, h = struct.unpack_from('<HH', rec, 4)
        pix = struct.unpack_from('<I', rec, 0xc)[0]
        moff = struct.unpack_from('<I', mr, 32)[0]
        ok = (r == SY['RECS'] + 44 * k and (w, h) == struct.unpack_from('<HH', mr, 4) == (72, 53) and rec[3] == 2 and
              rec[24] == 2 and struct.unpack_from('<H', rec, 0x10)[0] == w * 2 and struct.unpack_from('<I', rec, 0x14)[0] == 0
              and struct.unpack_from('<I', rec, 0x20)[0] == pix - 0x08100000 and pix % 32 == 0 and
              IMG[pix - B:pix - B + w * h * 2] == MK2[0x08120000 + moff - B:0x08120000 + moff + w * h * 2 - B])
        check(ok and same and seen == {}, f"link mode {ctl}: id {SY['SYNC_ID0'] + k} -> MK2 {mid}")
for id_ in (0, 897, 902, 1018, 0x900, 0x90c, 0x800, 0xa00, 0xffffffff):
    c = cpu()
    seen = {}
    def prev(c):
        seen['r0'], seen['r4'] = c.r[0], c.r[4]
        c.r[0] = 0x777
    stub(c, SY['ACC_PREV'], prev)
    c.r[4] = id_
    c.r[2] = 0x2222
    c.macl = 0x2468
    r = run(c, L['id_acc'])
    check(seen == {'r0': SY['ACC_PREV'], 'r4': id_} and r == 0x777 and c.macl == 0x2468 and c.r[2] == 0x2222,
          f"id {id_:#x} passed on")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
