"""MY SETTINGS fields end to end on a FINISHED app: UTILITY > DUPLICATION and MYSETTING.DAT
SAVE / LOAD / LINK through the real chains, against the stock app run the same way (SH-4 interpreter).

  1  static: the DUPLICATION sender FUN_08da4aae (code + pools) is stock but for its unlock pool word 0x08da4dd0, which
     holds stage 11's qb_dup (chained to the stock unlock) and is loaded once; MF_tab = the field table with stage 1's
     ST / AUTOLD and stage 11's QV; the MYSETTING chains (SAVE tail entry, the two LOAD pool words, the LINK pool word)
     go stage 11 -> stage 10 -> stock; the three stock callers of the appliers are stock and pack the settings record
     right after a successful apply
  2  DUPLICATION: the real sender runs on the final and on the stock app (its callees stubbed, the same settings): the
     packet it sends differs only at +0x3c / +0x3d / +0x3e = the MK2 codes of QV / HOT CUE AUTO LOAD / HOT CUE COLOR
     (+0x49 PHASE METER 0 in both), the unlock gets the same handle and returns into the sender, only sender / stage 11
     code runs
  3  SAVE: FUN_08d994a8's tail (from its patched entry, with its frame) on both apps: the body differs only at +0x18 /
     +0x19 / +0x1a / +0x25 = the codes of QV / AUTO LOAD / COLOR / PHASE METER; r0 = 0, r13 / r14 / pr restored
  4  LOAD / LINK: the chains from the pool words with the stock appliers stubbed: each byte with bit 7 and a known code
     sets its state (the field table; PHASE METER: 0x81 TYPE 2, any other bit-7 byte TYPE 1), nothing else, NO settings
     packer call, r0 = the stock result; and the stock callers themselves (0x08d97fe4, 0x08d983be, 0x08d9e2a2) run on
     the final app: the stock pack (the only one: none inside the chain) runs after every field is applied (it sees the new states)

usage: verify_dup.py <final app> <stage 1 syms> <stage 10 (phase meter) syms> <stage 11 (qbv) syms> <stock app>
       (Combined: s01_hotcue / s10_phasemeter / s11_qbv .bin.syms.json; Tweaks: stage1_hotcue_color / stage2_phasemeter /
       stage3_qbv)
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, RET_SENTINEL, EmuError
import mysettings_fields as MF

if len(sys.argv) != 6:
    sys.exit(__doc__)
APP, STOCKP = sys.argv[1], sys.argv[5]
IMG, STK = open(APP, 'rb').read(), open(STOCKP, 'rb').read()
S1, S10, S11 = (json.load(open(p)) for p in sys.argv[2:5])
B = 0x08000000
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
L11 = S11['labels']
ST, AUTOLD, PMS, VALID, QV = S1['ST'], S1['AUTOLD'], S10['PMS'], S10['VALID'], S11['QV']
STATE = {'QV': QV, 'AUTOLD': AUTOLD, 'ST': ST}
F = {'QV': MF.FIELD['QUANTIZE BEAT VALUE'], 'AUTOLD': MF.FIELD['HOT CUE AUTO LOAD'], 'ST': MF.FIELD['HOT CUE COLOR'],
     'PM': MF.FIELD['PHASE METER']}

DUP_FN, DUP_POOL, DUP_UNLOCK, DUP_LOAD, DUP_RET = 0x08da4aae, 0x08da4dd0, 0x08cfc186, 0x08da4d12, 0x08da4d2a
REC_PACK = 0x08d69b92
SAVE_TAIL, LOAD_POOLS, LINK_POOL, BODY_LINK = 0x08d995a6, (0x08d981e0, 0x08d98430), 0x08d9e3d4, 0x0ba339ec
LOAD_FN, LINK_FN = 0x08d995b6, 0x08da4de0
# the stock callers of the appliers: (entry of the snippet, its end, pool words inside, the packer literal it packs through,
# its frame slot of the body (LOAD) or None, the error call it makes when the apply fails)
CALLERS = [('LOAD (MY SETTINGS menu)', 0x08d97fe0, 0x08d98010, (0x08d981e0,), 0x08d981e4, 0xe0),
           ('LOAD (2)', 0x08d983ba, 0x08d9843a, (0x08d98430,), 0x08d986b0, 0xec),
           ('DUPLICATION / LINK receive', 0x08d9e2a2, 0x08d9e2c0, (0x08d9e3d4,), 0x08d9e3d8, None)]

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


class Reached(Exception):
    pass


SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def cpu(img):
    c = CPU(bytearray(img))
    for i, v in SENT.items():
        c.r[i] = v
    c.r[15] = 0x0fff0000
    return c


def stub(c, a, f):
    c.stubs[a & 0x1fffffff] = f


def run(c, entry, max_steps=50000):
    """run from `entry` with pr = RET_SENTINEL until it returns there or a stub raises Reached"""
    c.pr, c.pc, c.steps = RET_SENTINEL, entry, 0
    try:
        while c.pc != RET_SENTINEL:
            c.step()
            if c.steps > max_steps:
                raise EmuError("step limit exceeded")
    except Reached:
        return True
    return False


# ======================================================================================== 1 static
print("static")
check(IMG[DUP_FN - B:DUP_POOL - B] == STK[DUP_FN - B:DUP_POOL - B] and IMG[DUP_POOL + 4 - B:0x08da4de0 - B] == STK[DUP_POOL + 4 - B:0x08da4de0 - B],
      "the DUPLICATION sender FUN_08da4aae and its pools are stock (but the unlock pool word)")
check(u32(STK, DUP_POOL) == DUP_UNLOCK and u32(IMG, DUP_POOL) == L11['qb_dup'] and S11['chain']['dup'] == DUP_UNLOCK,
      f"unlock pool word {u32(IMG, DUP_POOL):#x} = stage 11's qb_dup, chained to the stock unlock")
lds = [a for a in range(DUP_POOL - 1024, DUP_POOL, 2) if u16(IMG, a) >> 12 == 0xd and ((a + 4) & ~3) + (u16(IMG, a) & 0xff) * 4 == DUP_POOL]
mvs = [a for a in range(DUP_POOL - 1024, DUP_POOL, 2) if u16(IMG, a) >> 8 == 0xc7 and ((a + 4) & ~3) + (u16(IMG, a) & 0xff) * 4 == DUP_POOL]
check(lds == [DUP_LOAD] and not mvs, f"the unlock pool word is loaded once ({[hex(a) for a in lds]}), no mova")
tab = MF.mf_tab_bytes(MF.QBV_FIELDS, STATE)
check(IMG[S11['MF_tab'] - B:S11['MF_tab'] - B + len(tab)] == tab, "MF_tab = the field table (stage 1's ST / AUTOLD, stage 11's QV)")
check(u32(IMG, SAVE_TAIL + 6) == L11['qb_save_tail'] and [u16(IMG, SAVE_TAIL + 2 * k) for k in range(3)] == [0xd001, 0x402b, 0x0009]
      and S11['chain']['tail'] == S10['ms_save_tail'], "SAVE tail -> stage 11 -> stage 10")
check(all(u32(IMG, p) == L11['qb_load'] for p in LOAD_POOLS) and S11['chain']['load'] == S10['ms_load'] and S10['chain']['load'] == LOAD_FN,
      "LOAD -> stage 11 -> stage 10 -> FUN_08d995b6")
check(u32(IMG, LINK_POOL) == L11['qb_link'] and S11['chain']['link'] == S10['ms_link'] and S10['chain']['link'] == LINK_FN,
      "LINK -> stage 11 -> stage 10 -> FUN_08da4de0")
for name, lo, hi, pools, plit, _ in CALLERS:
    same = all(IMG[a - B:a + 2 - B] == STK[a - B:a + 2 - B] for a in range(lo, hi, 2) if not any(p <= a < p + 4 for p in pools))
    check(same and u32(IMG, plit) == u32(STK, plit) == REC_PACK, f"stock caller {name} {lo:#x}: stock, packs through {plit:#x}")

# ======================================================================================== 2 DUPLICATION (the real sender)
print("DUPLICATION")
HANDLE = 0x0c123450                                         # FUN_08cf44ec's object (r14 until the lock)
LOCKED = 0x0c654320                                         # the lock FUN_08cfc160's handle: r14, the unlock's r4
SETBASE = 0x0a8be550                                         # the stock settings the sender reads


def sender(img, states, seed):
    c = cpu(img)
    rnd = random.Random(seed)
    for a in range(SETBASE, SETBASE + 0x100, 4):
        c.poke32(a, rnd.randrange(0, 3))
    for k, v in states.items():
        if k == 'PM':
            c.wb(PMS, v); c.wb(PMS + 1, VALID)
        else:
            c.poke32(STATE[k], v)
    rets = {0x08cf9656: 1, 0x08cf44ec: HANDLE, 0x08cf7a1a: 0, 0x08cfc160: LOCKED, 0x08cfa664: 1, 0x08dcb3e6: 1,
            0x08d4cf82: 0, 0x08d4cf9c: 1, 0x08d4d3d8: 2, 0x08d4cfba: 1, 0x08d860bc: 0}
    out = {}

    def ret(v):
        def f(cc):
            cc.r[0] = v
        return f
    for a, v in rets.items():
        stub(c, a, ret(v))

    def memset(cc):
        for i in range(cc.r[6]):
            cc.wb(cc.r[4] + i, cc.r[5])
    stub(c, 0x08e1d954, memset)

    def memcpy(cc):
        for i in range(cc.r[6]):
            cc.wb(cc.r[4] + i, cc.rb(cc.r[5] + i))
    stub(c, 0x08e1d2e0, memcpy)

    def unlock(cc):                                          # (reached by the sender's jsr, or by qb_dup's jmp)
        back = cc.pc + 4 if cc.read(cc.pc, 2) & 0xf0ff == 0x400b else cc.pr
        out.setdefault('unlock', []).append((cc.r[4], back, cc.r[15]))
    stub(c, DUP_UNLOCK, unlock)

    def send(cc):
        out['sent'] = bytes(cc.rb(cc.r[4] + i) for i in range(MF.DUP_LEN))
        cc.r[0] = 100
    stub(c, 0x08dfbd1c, send)
    r0 = c.call(DUP_FN, (3,), max_steps=50000)
    out['r0'] = r0
    out['pcs'] = set(c.trace)
    out['kept'] = all(c.r[i] == v for i, v in SENT.items())
    return out


qb_lo, qb_hi = L11['qb_save_tail'], S11['MF_tab'] + MF.MF_ENT * len(MF.QBV_FIELDS)
combos = [dict(QV=q, AUTOLD=a, ST=s, PM=p) for q in range(4) for a in range(3) for s in range(2) for p in (0, 1)]
bad = 0
for i, st in enumerate(combos):
    o, s = sender(IMG, st, i), sender(STK, st, i)
    want = bytearray(s.get('sent', b''))
    if len(want) == MF.DUP_LEN:
        want[0x3c], want[0x3d], want[0x3e] = F['QV'].enc(st['QV']), F['AUTOLD'].enc(st['AUTOLD']), F['ST'].enc(st['ST'])
    stray = sorted(p for p in o['pcs'] if not (DUP_FN <= p < DUP_POOL or qb_lo <= p < qb_hi))
    ok = o['r0'] == s['r0'] == 1 and o.get('sent') == bytes(want) and len(want) == MF.DUP_LEN and \
        s['sent'][0x3c:0x3f] == b'\0\0\0' and o['sent'][0x49] == s['sent'][0x49] == 0 and \
        [u[:2] for u in o.get('unlock', [])] == [(LOCKED, DUP_RET)] == [u[:2] for u in s.get('unlock', [])] and \
        o['unlock'][0][2] == s['unlock'][0][2] and o['kept'] and s['kept'] and not stray
    if not ok:
        bad += 1
        if bad <= 3:
            print(f"    {st}: sent +0x3c.. {o.get('sent', b'')[0x3c:0x3f].hex()} want {bytes(want)[0x3c:0x3f].hex()}, r0 {o['r0']}/{s['r0']}, "
                  f"unlock {o.get('unlock')} / {s.get('unlock')}, stray pcs {[hex(p) for p in stray[:4]]}")
check(bad == 0, f"the sender's packet = the stock one + the MK2 codes at +0x3c..+0x3e, +0x49 = 0 ({len(combos)} cases, {bad} bad)")
o = sender(IMG, dict(QV=0, AUTOLD=0, ST=0, PM=0), 99)
check(o.get('sent', b'')[0x3c:0x3f] == bytes([0x80, 0x82, 0x80]), "defaults (1 Beat, rekordbox SETTING, OFF) -> 80 82 80")
o = sender(IMG, dict(QV=2, AUTOLD=1, ST=1, PM=1), 98)
check(o.get('sent', b'')[0x3c:0x3f] == bytes([0x82, 0x81, 0x81]) and o['sent'][0x49] == 0, "1/4, ON, ON, TYPE 2 -> 82 81 81, +0x49 0")
o = sender(IMG, dict(QV=0, AUTOLD=2, ST=0, PM=0), 97)
check(o.get('sent', b'')[0x3d] == 0x80, "AUTO LOAD OFF -> +0x3d 0x80 (the MK2's OFF)")

# ======================================================================================== 3 SAVE (FUN_08d994a8's tail)
print("SAVE")
SP0 = 0x0fff0000


def save(img, st, pat):
    c = cpu(img)
    body = 0x0c600000
    for i, b in enumerate(pat):
        c.wb(body + i, b)
    for k, v in st.items():
        if k == 'PM':
            c.wb(PMS, v & 0xff); c.wb(PMS + 1, VALID if v < 0x100 else 0)
        else:
            c.poke32(STATE[k], v)
    c.r[15] = SP0 - 12                                       # FUN_08d994a8's frame: pr, r14, r13 (its epilogue pops them)
    c.poke32(c.r[15], RET_SENTINEL); c.poke32(c.r[15] + 4, 0x14141414); c.poke32(c.r[15] + 8, 0x13131313)
    c.r[7] = body + 0x23
    c.r[0] = 0x55
    run(c, SAVE_TAIL)
    return [c.rb(body + i) for i in range(len(pat))], c


rnd = random.Random(5)
bad = 0
cases = combos + [dict(QV=7, AUTOLD=3, ST=5, PM=0), dict(QV=1, AUTOLD=0, ST=1, PM=0x100)]   # out of range; PMS not valid
for st in cases:
    pat = [rnd.randrange(256) for _ in range(0x30)]
    got, c = save(IMG, st, pat)
    ref, cs = save(STK, st, pat)
    want = list(ref)
    want[0x18], want[0x19], want[0x1a] = F['QV'].enc(st['QV']), F['AUTOLD'].enc(st['AUTOLD']), F['ST'].enc(st['ST'])
    want[0x25] = 0x80 | (st['PM'] & 1 if st['PM'] < 0x100 else 0)
    ok = got == want and ref[0x18:0x1b] == pat[0x18:0x1b] and c.r[0] == cs.r[0] == 0 and c.r[15] == SP0 and \
        (c.r[13], c.r[14]) == (0x13131313, 0x14141414) and all(c.r[i] == SENT[i] for i in range(8, 13))
    if not ok:
        bad += 1
        if bad <= 3:
            print(f"    {st}: +0x18.. {[hex(x) for x in got[0x18:0x1b]]} +0x25 {got[0x25]:#x}, want {[hex(x) for x in want[0x18:0x1b]]} {want[0x25]:#x}")
check(bad == 0, f"SAVE body = the stock one + +0x18 / +0x19 / +0x1a / +0x25 ({len(cases)} cases, {bad} bad)")

# ======================================================================================== 4 LOAD / LINK
print("LOAD / LINK")
OLD = dict(QV=1, AUTOLD=1, ST=1, PM=0x55)


def apply_case(img, entry, body, bytes4, ret, fn):
    c = cpu(img)
    for k, v in OLD.items():
        if k == 'PM':
            c.wb(PMS, v); c.wb(PMS + 1, 0)
        else:
            c.poke32(STATE[k], v)
    for k, off in (('QV', 0x18), ('AUTOLD', 0x19), ('ST', 0x1a), ('PM', 0x25)):
        c.wb(body + off, bytes4[k])
    log = []

    def f_apply(cc):
        log.append(('apply', cc.r[4]))
        cc.r[0] = ret
    stub(c, fn, f_apply)
    stub(c, REC_PACK, lambda cc: log.append(('pack',)))
    c.writes.clear()
    r0 = c.call(entry, (body,), max_steps=20000)
    st = {k: c.peek32(STATE[k]) for k in STATE}
    st['PM'] = c.rb(PMS)
    return r0, st, log, c


def want_states(b, ret):
    if ret != 1:
        return dict(OLD)
    w = {}
    for k in ('QV', 'AUTOLD', 'ST', 'PM'):
        d = F[k].dec(b[k])
        w[k] = OLD[k] if d is None else d
    return w


VALS = {'QV': [0x80, 0x81, 0x82, 0x83, 0x84, 0x00, 0x03, 0xff], 'AUTOLD': [0x80, 0x81, 0x82, 0x83, 0x00, 0x02],
        'ST': [0x80, 0x81, 0x82, 0x00, 0x01], 'PM': [0x80, 0x81, 0x82, 0x00, 0x01]}
rnd = random.Random(9)
cases = [dict(QV=q, AUTOLD=a, ST=s, PM=p) for q in VALS['QV'][:4] for a in VALS['AUTOLD'][:4] for s in VALS['ST'][:3] for p in (0x80, 0x81)]
cases += [{k: rnd.choice(v) for k, v in VALS.items()} for _ in range(60)]
for which, entry, body, fn in (('LOAD', u32(IMG, LOAD_POOLS[0]), 0x0c700000, LOAD_FN), ('LINK', u32(IMG, LINK_POOL), BODY_LINK, LINK_FN)):
    for ret in (1, 0):
        bad = 0
        for b in (cases if ret == 1 else cases[:16]):
            r0, st, log, c = apply_case(IMG, entry, body, b, ret, fn)
            w = want_states(b, ret)
            ok = r0 == ret and st == w and log == [('apply', body)] if which == 'LOAD' else \
                r0 == ret and st == w and [x[0] for x in log] == ['apply']
            ok = ok and all(c.r[i] == SENT[i] for i in range(8, 15))
            if not ok:
                bad += 1
                if bad <= 3:
                    print(f"    {which} ret {ret} {[hex(x) for x in b.values()]}: states {st} want {w}, calls {log}, r0 {r0}")
        check(bad == 0, f"{which} ret {ret}: the fields from bit-7 bytes with known codes, no pack inside, r0 kept ({bad} bad)")
# the real stock callers on the final app: exactly one pack, after every field is applied
for name, lo, hi, pools, plit, slot in CALLERS:
    bad = 0
    for b in cases[:40]:
        c = cpu(IMG)
        for k, v in OLD.items():
            if k == 'PM':
                c.wb(PMS, v); c.wb(PMS + 1, 0)
            else:
                c.poke32(STATE[k], v)
        body = BODY_LINK if slot is None else 0x0c700000
        for k, off in (('QV', 0x18), ('AUTOLD', 0x19), ('ST', 0x1a), ('PM', 0x25)):
            c.wb(body + off, b[k])
        if slot is not None:
            c.poke32(c.r[15] + slot, body)
        c.r[13] = 0xffe7ffff
        c.r[1] = c.fpscr
        packs = []

        def f_apply(cc):
            cc.r[0] = 1
        stub(c, LOAD_FN if slot is not None else LINK_FN, f_apply)

        def f_pack(cc):
            s_ = {k: cc.peek32(STATE[k]) for k in STATE}
            s_['PM'] = cc.rb(PMS)
            packs.append(s_)
            raise Reached                                    # (the caller's code after its pack is not ours)
        stub(c, REC_PACK, f_pack)
        def f_err(cc):                                       # the error path (apply failed): not expected here
            raise Reached
        stub(c, 0x08cfc2a2, f_err)
        try:
            c.call(lo, max_steps=5000)
        except Reached:
            pass
        except EmuError:
            pass
        w = want_states(b, 1)
        if packs != [w]:
            bad += 1
            if bad <= 3:
                print(f"    {name} {[hex(x) for x in b.values()]}: packs {packs} want [{w}]")
    check(bad == 0, f"stock caller {name}: its pack after the apply sees every field (no pack inside the chain: checked above) ({bad} bad)")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
