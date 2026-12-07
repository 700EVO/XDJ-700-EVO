"""verify_pre8.py <app built by transplant.py on the hc4 app (own8)> : unit tests of the routines transplant.py /
pre8.py / own8.py add, run on the built image with the SH-4 interpreter (sh4emu.py; OS calls stubbed):
  msg_copy   set-cue units (half-frames + samples -> ms), no-point, QUANTIZE (+0x40 bits -> +0x62 / +0x60) for the 7
             commands that carry it and not for others, REG on load registrations (no batch: the deck registers every
             cue itself), the jump subcommand of D..H (VAR_SUB slot + 6), REC keeps the deck's own slot
  pe_jump    held (deck pad state 1 / 2, track id = INFO) -> the cue itself (8 keys), nothing
             written; registering (5 / 6) or a CALL in flight -> -1, nothing written; else a CALL request (CREQ bit, CKEY,
             CRT, masked), -1, no post / stamp / pad state, CO_PK / CO_PKF / CO_SW untouched; a 224-state matrix
  ack_wrap   every reply (a stale +0x14 MARK included) reaches the real routine once, r4 / r5 intact, the
             p8 block untouched.  (The deck registers a CALL itself: verify_own8 'CALL through the deck queue')
  dsp_up, the QUANTIZE BEAT VALUE divisors (MK2CORE_QV)
  MK2 parity: the msg_copy rules (QUANTIZE +0x62 only with QUANTIZE on, cmd 7 subcommand 1,
             cmd 24 +0x34 -> +0x60, cmd 3 D..H subcommands, cmd 1 +0x2c field), then every builder pair (the 15 deck
             builders of the commands msg_copy translates, through the poster + msg_copy) word for word against its
             stock XDJ-1000MK2 twin run on the MK2 app; the deck's reply handler FUN_08d2fdd4 fuzzed with the 700 / MK2
             +0x2c of a cmd 1 reply (identical behaviour); no deck reader of the context byte +0xa8d.  Also: the +0x2c
             guard (a caller's own high bits kept), the twins at beat values 0..3 and cmd 24 types 0..7 (BEAT JUMP / LOOP
             MOVE), the core's subcommand map FUN_0932e39a (the current -1 edge: 1 == 3)
Prints PASS/FAIL per case and 'RESULT: n/n'.
The test track's cue table is BERMUDA (below)."""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU
from pre8 import O_ST, O_SLOT, O_HELD, O_PEND, O_REG, O_HMSG, INFO, INFO_F, MARK

APP = sys.argv[1]
S = json.load(open(APP + '.syms.json'))
L = S['labels']
P8 = S['p8']
HC = S['hc4']
assert P8 and HC, 'needs a PRE8 build chained on the hc4 app'
O8 = (S.get('own8') or {}).get('ram')          # every hot cue its own deck slot (own8.py): no virtual slot / batch
assert O8, 'needs an own8 build (every hot cue its own deck slot)'
CTX = S['new_ctx']
DECK_G = S['deck_g']
MEMCPY, GET_MPF, SND, SET_FLG = 0x08e1d2e0, 0x08e02ff8, 0x08e0136c, 0x08e009ac
BERMUDA = [0x152, 0x3fd2, 0x7e52, 0x139d2, 0x17852, 0x2b0d3, 0x32dd3, 0x3aad3]     # test track A..H (ms)
res = []


def check(name, cond, detail=''):
    res.append(bool(cond))
    print('%s  %s%s' % ('PASS' if cond else 'FAIL', name, ('  (' + str(detail) + ')') if detail and not cond else ''))


class Rig:
    def __init__(self):
        self.cpu = CPU(bytearray(open(APP, 'rb').read()))
        c = self.cpu
        self.posts = []
        self.real_acks = []
        self.pool = 0x0d000000
        c.stubs[MEMCPY] = self.memcpy
        c.stubs[GET_MPF] = self.get_mpf
        c.stubs[SND] = self.snd
        c.stubs[SET_FLG] = lambda cpu: cpu.r.__setitem__(0, 0)
        c.stubs[S['ack_resume']] = self.real_ack
        # deck globals, MK2 context head, the track descriptor, the hc4 cue model
        c.poke32(DECK_G, 0x6c); c.poke32(DECK_G + 0x10, 0x40)
        c.poke32(CTX + 8, 0x3a); c.poke32(CTX + 0xc, 0x55)
        for i, v in enumerate([0x10300, 3, 0xc, 1, 0xf, 0x7460, 0x2ee0, 4, 0x10300, 3, 1, 4, 0x11, 0x22, 0x33]):
            c.poke32(INFO + 4 * i, v)
        c.poke32(INFO_F, 1)
        for s_ in range(9):                      # every deck slot's track id = the loaded track (as the deck stamps it)
            for i_, v_ in enumerate((0x00, 0x03, 0x01, 0x00)):
                c.wb(O8['tid'] + 8 * s_ + i_, v_)
            c.poke32(O8['tid'] + 8 * s_ + 4, 3)
        c.wb(HC['mask'], 0xff)
        for i, ms in enumerate(BERMUDA):
            c.poke32(HC['mstab'] + 4 * i, ms)
        c.poke32(HC['reclet'], 0)
        # the 8-cue model is this track's (the stub's VAR_MODELKEY = the descriptor's key): pe_jump's load
        # guard lets the press through
        c.poke32(HC['modelkey'], 0x10300); c.poke32(HC['modelkey'] + 4, 3)

    def memcpy(self, c):
        d, s, n = c.r[4], c.r[5], c.r[6]
        for i in range(n):
            c.wb(d + i, c.rb(s + i))
        c.r[0] = d

    mpf_fail = ()                                # indices of tget_mpf calls that time out
    mpf_tmo = None                               # the timeouts the calls passed (r6)

    def get_mpf(self, c):
        if self.mpf_tmo is None:
            self.mpf_tmo = []
        self.mpf_tmo.append(c.r[6])
        if len(self.mpf_tmo) - 1 in self.mpf_fail:
            c.r[0] = 0xffffffce                  # E_TMOUT (-50), no block
            return
        c.poke32(c.r[5], self.pool); self.pool += 0x100; c.r[0] = 0

    def snd(self, c):
        self.posts.append((c.r[4], self.msg(c.r[5]))); c.r[0] = 0

    def real_ack(self, c):
        self.real_acks.append((c.r[4], c.r[5], self.msg(c.r[5])))
        c.r[15] = (c.r[15] + 8 + 16) & 0xffffffff            # the routine's own epilogue (5 pushes, add #-8)

    def msg(self, a):
        return [self.cpu.peek32(a + 4 * i) for i in range(28)]

    def put(self, a, words):
        for i, v in enumerate(words):
            self.cpu.poke32(a + 4 * i, v)

    def p(self, off, v=None):
        if v is None:
            return self.cpu.peek32(P8 + off)
        self.cpu.poke32(P8 + off, v)

    def copy(self, src):
        """msg_copy(dst, src, 0x70) on a 0x70-byte 700 command; returns the translated words."""
        sa, da = 0x0c800000, 0x0c800100
        w = [0] * 28
        for k, v in src.items():
            w[k // 4] = v
        self.put(sa, w); self.put(da, [0] * 28)
        self.cpu.call(L['msg_copy'], (da, sa, 0x70), max_steps=200000)
        return self.msg(da)


def ms_of(hf, samp):
    return ((hf * 294 + samp) * 10 + 220) // 441


# ------------------------------------------------------------------ msg_copy
R = Rig()
out = R.copy({8: 0x16, 0x24: 0x82000001, 0x28: 50, 0x2c: 0x80000000 | (40 << 16) | 0x1234})
check('set cue: half-frames + samples -> ms', out[0x28 // 4] == ms_of(50, 40), '%#x' % out[0x28 // 4])
check('set cue: +0x2c = 0x80000000 | low half', out[0x2c // 4] == 0x80001234, '%#x' % out[0x2c // 4])
check('own8 load: no batch (the deck registers every cue itself), REG = this slot only',
      R.p(O_ST) == 0 and R.p(O_PEND) == 0 and R.p(O_REG) == 1, 'st %d pend %#x reg %#x' % (
      R.p(O_ST), R.p(O_PEND), R.p(O_REG)))
out = R.copy({8: 0x17, 0x24: 1, 0x28: 0, 0x2c: 0xffff0000 | 0x80000000})
check('0x17 no point -> -1', out[0x28 // 4] == 0xffffffff and out[0x2c // 4] == 0x80000000)
out = R.copy({8: 0x16, 0x24: 0x02000002, 0x28: 0x992, 0x2c: 0x80000000})
check('later load registration: REG |= slot', R.p(O_REG) == 3 and R.p(O_ST) == 0)
out = R.copy({8: 0x16, 0x24: 0x02000008, 0x28: 0x992, 0x2c: 0x80000000})
check('load registration of slot 8 (H): REG |= bit 7', R.p(O_REG) == 0x83, '%#x' % R.p(O_REG))
out = R.copy({8: 0x16, 0x24: 0x02000003, 0x28: 1000, 0x2c: 0x7fff0000})
check('set cue without the 700 flag: untouched', out[0x28 // 4] == 1000 and out[0x2c // 4] == 0x7fff0000)
for cmd in (1, 3, 5, 7, 0x12, 0x13, 0x14):
    out = R.copy({8: cmd, 0x24: 9, 0x40: 3 | 4})
    ok = out[0x40 // 4] == 4 and (out[0x60 // 4] & 0xffff) == 1 and (out[0x60 // 4] >> 16) == 1
    out1 = R.copy({8: cmd, 0x24: 9, 0x40: 1})
    ok = ok and out1[0x40 // 4] == 0 and out1[0x60 // 4] == 0x00010000
    check('quantize cmd %#x: +0x40 bits -> +0x62/+0x60' % cmd, ok, '%#x %#x' % (out[0x40 // 4], out[0x60 // 4]))
for cmd in (2, 4, 0x16, 0x17):
    out = R.copy({8: cmd, 0x24: 0x02000001, 0x40: 3})
    check('quantize: cmd %#x left alone' % cmd, out[0x40 // 4] == 3 and out[0x60 // 4] == 0)
VS = O8['vsub']
for slot in range(4, 9):
    R.cpu.poke32(VS, slot + 6)
    out = R.copy({8: 1, 0x24: slot + 4, 0x40: 0})
    check('own8 jump slot %d: the builder\'s subcommand %d -> the MK2\'s %d, VAR_SUB cleared' % (slot, slot + 4, slot + 6),
          out[0x24 // 4] == slot + 6 and R.cpu.peek32(VS) == 0, '%d %d' % (out[0x24 // 4], R.cpu.peek32(VS)))
out = R.copy({8: 1, 0x24: 9, 0x40: 0})
check('own8: subcommand 9 (the 700\'s own, another command) untouched without VAR_SUB', out[0x24 // 4] == 9)
R.cpu.poke32(VS, 12)
out = R.copy({8: 1, 0x24: 9, 0x40: 0})
check('own8: a stale VAR_SUB (slot 6) leaves another subcommand alone and is cleared',
      out[0x24 // 4] == 9 and R.cpu.peek32(VS) == 0)
for sc in (2, 5, 6, 7):
    out = R.copy({8: 1, 0x24: sc, 0x40: 0})
    check('own8: subcommand %d (CUE, A, B, C) untouched' % sc, out[0x24 // 4] == sc)
# the REC slot: 0x12 (REC of a cue, FUN_08d2f402) at +0x34; 0x13 (REC while a loop plays, FUN_08d2f9de /
# MK2 FUN_0947ad70) at +0x28, with the loop's source at +0x24 and the deck flag 0x0b6c4274 at +0x34
R.cpu.poke32(HC['reclet'], 6)
R.p(O_REG, 0)
out = R.copy({8: 0x13, 0x24: 2, 0x28: 6, 0x34: 1, 0x40: 1})
check('own8 REC 0x13: the slot at +0x28 (6) kept, REG = its bit only (not slot 1 from the deck flag at +0x34)',
      out[0x28 // 4] == 6 and R.p(O_REG) == 0x20, '%d %#x' % (out[0x28 // 4], R.p(O_REG)))
R.p(O_REG, 0)
out = R.copy({8: 0x12, 0x28: 3, 0x34: 5, 0x40: 1})
check('own8 REC 0x12: the slot at +0x34 (5) kept, REG = its bit', out[0x34 // 4] == 5 and R.p(O_REG) == 0x10,
      '%d %#x' % (out[0x34 // 4], R.p(O_REG)))
R.cpu.poke32(HC['reclet'], 0)
# a load with no hot cue registered carries the new-load bit (+0x24 bit 31) on cmd 2 / 4:
# REG starts afresh there too (HOT CUE AUTO LOAD off kept the previous track's slots: pad E played its position)
for cmd in (2, 4):
    R.p(O_REG, 0x1a)
    out = R.copy({8: cmd, 0x24: 0x80000001, 0x40: 3})
    check('load cmd %d with the new-load bit: REG emptied, the command untouched' % cmd,
          R.p(O_REG) == 0 and out[0x24 // 4] == 0x80000001 and out[0x40 // 4] == 3 and out[0x60 // 4] == 0,
          'reg %#x' % R.p(O_REG))
    R.p(O_REG, 0x1a)
    R.copy({8: cmd, 0x24: 0x00000001, 0x40: 3})
    check('cmd %d without the new-load bit: REG kept' % cmd, R.p(O_REG) == 0x1a, '%#x' % R.p(O_REG))
for cmd in (1, 3, 5, 0x17):
    R.p(O_REG, 0x1a)
    R.copy({8: cmd, 0x24: 0x80000009, 0x40: 0})
    check('cmd %#x with bit 31 at +0x24: REG kept' % cmd, R.p(O_REG) == 0x1a, '%#x' % R.p(O_REG))
R.p(O_REG, 0x1a)
R.copy({8: 0x16, 0x24: 0x82000003, 0x28: 1000, 0x2c: 0x80000000})
check('0x16 with the new-load bit: REG = its slot only (as before)', R.p(O_REG) == 4, '%#x' % R.p(O_REG))
R.p(O_REG, 0)

# ------------------------------------------------------------------ MK2 parity rules
# QUANTIZE: +0x62 = the divisor only with bit 0 (QUANTIZE on), +0x60 with bit 1 (also with QUANTIZE off: the loop
# builder's r6, as the MK2's FUN_09479dc8); cmd 7 subcommand 1: +0x62 = 1 (MK2 FUN_0947aa1a with r6 = 0)
for cmd in (1, 3, 5, 7, 0x12, 0x13, 0x14):
    out = R.copy({8: cmd, 0x24: 2, 0x40: 2 | 4})
    check('quantize cmd %#x, QUANTIZE off + bit 1: +0x60 = the divisor, +0x62 stays 0 (bits 0..1 cleared)' % cmd,
          out[0x40 // 4] == 4 and out[0x60 // 4] == 0x00000001, '%#x %#x' % (out[0x40 // 4], out[0x60 // 4]))
if S.get('qv'):
    R.cpu.poke32(S['qv'], 2)                       # QUANTIZE BEAT VALUE 2: divisor 4
out = R.copy({8: 7, 0x24: 1, 0x40: 1})
out2 = R.copy({8: 7, 0x24: 2, 0x40: 1})
D4 = 4 if S.get('qv') else 1
check('quantize cmd 7: subcommand 1 +0x62 = 1, subcommand 2 +0x62 = the divisor (%d)' % D4,
      out[0x60 // 4] == 0x00010000 and out2[0x60 // 4] == D4 << 16 and out[0x40 // 4] == out2[0x40 // 4] == 0,
      '%#x %#x' % (out[0x60 // 4], out2[0x60 // 4]))
if S.get('qv'):
    R.cpu.poke32(S['qv'], 0)
# cmd 24 (FUN_08d2fd2c): the 'quantized' argument at +0x34 -> +0x60 = the divisor (MK2 FUN_0947b0da), +0x34 cleared
out = R.copy({8: 24, 0x24: 0, 0x2c: 6, 0x30: 3, 0x34: 1, 0x38: 5})
out0 = R.copy({8: 24, 0x24: 0, 0x2c: 6, 0x30: 3, 0x34: 0, 0x38: 5})
check('cmd 24: +0x34 1 -> +0x60 = the divisor and +0x34 = 0; +0x34 0 -> untouched; the rest kept',
      out[0x34 // 4] == 0 and out[0x60 // 4] == 1 and out[0x2c // 4] == 6 and out[0x38 // 4] == 5 and
      out0[0x34 // 4] == 0 and out0[0x60 // 4] == 0, '%#x %#x' % (out[0x34 // 4], out[0x60 // 4]))
out = R.copy({8: 0x14, 0x34: 1})
check('+0x34 of another command (0x14) untouched', out[0x34 // 4] == 1 and out[0x60 // 4] == 0)
# cmd 3 (FUN_08d2f500, slot + 4): 8..12 -> 10..14 (MK2 mapper FUN_09479a16); anything else as it is; VAR_SUB untouched
R.cpu.poke32(VS, 0)
got = [R.copy({8: 3, 0x24: s})[0x24 // 4] for s in range(0, 16)]
check('cmd 3 subcommands 0..15 -> %s (8..12 -> 10..14 only), VAR_SUB untouched' % got,
      got == [0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 13, 14, 15] and R.cpu.peek32(VS) == 0)
R.cpu.poke32(VS, 11)
got = R.copy({8: 3, 0x24: 9})[0x24 // 4]
check('cmd 3 with a VAR_SUB set: 9 -> 11 and VAR_SUB left for its cmd 1', got == 11 and R.cpu.peek32(VS) == 11)
R.cpu.poke32(VS, 0)
# cmd 1 +0x2c bits 8..11 (FUN_08d2ea5c's field): subcommand 1 / 9 -> the MK2's field (state 6: 0xf kept, else the
# current hot cue + 1), any other subcommand -> none; a +0x2c without the field untouched
KCUR = 0x0b6c41dc
bad = []
for cur in range(-1, 9):
    R.cpu.poke32(KCUR, cur & 0xffffffff)
    for sub in (1, 9):
        for fld in (1, 2, 3, 4):
            v = R.copy({8: 1, 0x24: sub, 0x2c: 1 | fld << 8})[0x2c // 4]
            if v != 1 | ((cur + 1) & 0xf) << 8:
                bad.append((cur, sub, fld, hex(v)))
        v = R.copy({8: 1, 0x24: sub, 0x2c: 0xf01})[0x2c // 4]
        if v != 0xf01:
            bad.append((cur, sub, 'f', hex(v)))
    for sub in (2, 5, 6, 7, 10, 11, 12, 13, 14):
        for low in (1, 3, 5):
            for fld in (1, 2, 3, 4, 0xf):
                v = R.copy({8: 1, 0x24: sub, 0x2c: low | fld << 8})[0x2c // 4]
                if v != low:
                    bad.append((cur, sub, low, fld, hex(v)))
    for sub in (1, 2, 9, 11):
        for v0 in (0, 1, 5, 0x80000000, 0x10005):
            v = R.copy({8: 1, 0x24: sub, 0x2c: v0})[0x2c // 4]
            if v != v0:
                bad.append((cur, sub, 'nofield', hex(v0), hex(v)))
R.cpu.poke32(KCUR, 0)
check('cmd 1 +0x2c: subcommand 1 / 9 with the 700 field -> (current + 1) << 8 (current -1..8; 0xf kept); 2, 5..7, '
      '10..14 -> the field dropped; no field -> untouched', not bad, str(bad[:4]))
out = R.copy({8: 0x14, 0x24: 2, 0x2c: 0x105})
check('+0x2c of another command (0x14) untouched', out[0x2c // 4] == 0x105)
# Bits 8..11 with another rest are a caller's own (none today), kept as the MK2 keeps them:
# the field is taken only with the rest its builders send - subcommand 1 / 9 exactly 1 (FUN_08d2fc68 / FUN_08d2fab0 add
# it only when their argument is 1, as their MK2 twins), any other 1 / 3 / 5 (press / sub 2 / loop)
bad = []
for cur in (-1, 2, 6):
    R.cpu.poke32(KCUR, cur & 0xffffffff)
    for sub in (1, 9):
        for v0 in (0x180, 0x103, 0x305, 0x200, 0xf00, 0x10101, 0x80000101):
            v = R.copy({8: 1, 0x24: sub, 0x2c: v0})[0x2c // 4]
            if v != v0:
                bad.append((cur, sub, hex(v0), hex(v)))
    for sub in (2, 5, 10, 14):
        for v0 in (0x180, 0x107, 0x200, 0xf02, 0x10105, 0x80000301):
            v = R.copy({8: 1, 0x24: sub, 0x2c: v0})[0x2c // 4]
            if v != v0:
                bad.append((cur, sub, hex(v0), hex(v)))
R.cpu.poke32(KCUR, 0)
check('cmd 1 +0x2c with bits 8..11 and another rest (e.g. 0x180 with C current: was 0x380): untouched - subcommand '
      '1 / 9 take the field only with the rest 1, any other with 1 / 3 / 5', not bad, str(bad[:4]))

# ------------------------------------------------------------------ MK2 twin parity
# every 700 deck builder of a command msg_copy translates a field of (the 13 QUANTIZE-flagged ones, cmd 3's slot builder,
# cmd 24) run through the deck poster 0x08d2eaba + msg_copy on this image, against its stock XDJ-1000MK2 twin run on the
# MK2 app (its poster 0x09479af4 stubbed): the whole 0x70-byte core-bound command must be the MK2's, for QUANTIZE off /
# on x beat value 0..3 x the current hot cue x the deck state (0x0b6c4264 = MK2
# 0x0d5b0e34; 6 = the field's 0xf) x the builder's own arguments (cmd 24: every type 0..7 - 0..5
# = BEAT JUMP / LOOP MOVE from FUN_08d42f80, 6 / 7 the follow-up; beats, direction).  The getters both decks call are
# stubbed alike.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import APP as FW_APP
import itertools
IMG7 = open(APP, 'rb').read()
IMGM = open(FW_APP['mk2'], 'rb').read()
QVA = S.get('qv')


def _w28(cc, a):
    return [cc.peek32(a + 4 * i) for i in range(28)]


def _memset(cc):
    for i in range(cc.r[6]):
        cc.wb(cc.r[4] + i, cc.r[5])
    cc.r[0] = cc.r[4]


def _ret(v):
    return lambda cc: cc.r.__setitem__(0, v)


def deck700(q, qv):
    c = CPU(bytearray(IMG7)); posts = []; pool = [0x0d000000]

    def memcpy(cc):
        for i in range(cc.r[6]):
            cc.wb(cc.r[4] + i, cc.rb(cc.r[5] + i))
        cc.r[0] = cc.r[4]

    def get_mpf(cc):
        cc.poke32(cc.r[5], pool[0]); pool[0] += 0x100; cc.r[0] = 0

    def fatal(cc):
        raise AssertionError('CmnErr %#x' % cc.r[5])
    for a, f in ((0x08e1d954, _memset), (MEMCPY, memcpy), (GET_MPF, get_mpf), (SET_FLG, _ret(0)),
                 (SND, lambda cc: posts.append(_w28(cc, cc.r[5])) or cc.r.__setitem__(0, 0)),
                 (0x08dff2f8, _ret(0)), (0x08cf4340, _ret(q)), (0x08d2e168, _ret(0)), (0x08d2e386, _ret(0)),
                 (0x08cfb352, _ret(0x3333)), (0x08d2e1de, _ret(0x4444)), (0x08cfc7cc, fatal)):
        c.stubs[a] = f
    if QVA:
        c.poke32(QVA, qv)
    return c, posts, (0x0b6c41dc, 0x0b6c4264, 0x0b6c3eb0)


def deckmk2(q, qv):
    c = CPU(bytearray(IMGM)); posts = []
    for a, f in ((0x095a6c8c, _memset), (0x09478d04, _ret(0)), (0x09587e68, _ret(0)), (0x0943e4b2, _ret(q)),
                 (0x0943e698, _ret(qv if QVA else 0)), (0x09478fe4, _ret(0)),
                 (0x09479af4, lambda cc: posts.append(_w28(cc, cc.r[4]))),
                 (0x09496bee, _ret(0x5151)), (0x09478d7a, _ret(0x4444)), (0x09445c36, _ret(0x3333)),
                 (0x09496bb6, _ret(0)), (0x09496bd2, _ret(0)), (0x09496be8, _ret(0)), (0x09496bf4, _ret(0))):
        c.stubs[a] = f
    return c, posts, (0x0d5b0e2c, 0x0d5b0e34, 0x0d5ae910)


def _run(deck, fn, args, stack, cur, st, eb):
    c, posts, (ac, ast, aeb) = deck
    c.poke32(ac, cur); c.poke32(ast, st); c.poke32(aeb, eb); c.poke32(0x0b6c41e4 + 8, 0x5151)
    c.r[15] = 0x0fff0000
    for i, v in enumerate(stack):
        c.poke32(0x0fff0000 + 4 * i, v)
    n = len(posts)
    c.call(fn, args, max_steps=60000)
    assert len(posts) == n + 1, 'posts %d' % (len(posts) - n)
    return posts[-1]


P_ = lambda *a: list(itertools.product(*a))
C9, C2 = range(9), (0, 5)
TWINS = [  # name, 700 builder, MK2 twin, [(args, stack)], currents, deck states 0x0b6c3eb0, MK2 args from the 700's
    ('cmd 1 sub 2 FUN_08d2ec00 / FUN_09479c30', 0x08d2ec00, 0x09479c30,
     [((a, b, 0x1234), ()) for a, b in P_((0, 1, 2), (0, 1, 2))], C9, (0,), None),
    ('cmd 1 loop FUN_08d2ed9e / FUN_09479dc8', 0x08d2ed9e, 0x09479dc8,
     [((m, a, b, 0), (4, 1, 0x1234)) for m, a, b in P_((0, 1, 2), (0, 1, 2), (0, 1, 2))], C9, (0,), None),
    ('cmd 1 loop FUN_08d2ecfc / FUN_09479cc2', 0x08d2ecfc, 0x09479cc2,
     [((m, a, b, 3), (0x1234, 0, 0)) for m, a, b in P_((0, 1, 2), (0, 1, 2), (0, 1))], C9, (0,), None),
    ('cmd 0x12 FUN_08d2f402 / FUN_0947a634', 0x08d2f402, 0x0947a634, [((a,), ()) for a in (0, 3)], C2, (0,), None),
    ('cmd 3 FUN_08d2f500 / FUN_0947a766', 0x08d2f500, 0x0947a766,
     [((s, a, b), ()) for s, a, b in P_(range(9), (0, 1), (0, 1))], C2, (0, 2), None),
    ('cmd 3 FUN_08d2f5aa / FUN_0947a80a', 0x08d2f5aa, 0x0947a80a, [((a,), ()) for a in (0, 0x1234)], C2, (0, 2), None),
    ('cmd 3 FUN_08d2f638 / FUN_0947a892', 0x08d2f638, 0x0947a892, [((a,), ()) for a in (0, 0x1234)], C2, (0, 2), None),
    ('cmd 0x14 FUN_08d2f6ae / FUN_0947a950', 0x08d2f6ae, 0x0947a950,
     [((a, b, c, 4), (0x55, 0x66)) for a, b, c in P_((0, 1), (0, 1, 2), (0, 1))], C2, (0,), None),
    ('cmd 7 FUN_08d2f7c0 / FUN_0947aa1a', 0x08d2f7c0, 0x0947aa1a, [((a, b), ()) for a, b in P_((1, 2), (0, 0x77))],
     C2, (0,), lambda a: (a[0], a[1], 0 if a[0] == 1 else 1)),     # the MK2 callers' r6 (FUN_09483328(0) / 1)
    ('cmd 5 FUN_08d2f866 / FUN_0947aaec', 0x08d2f866, 0x0947aaec, [((a, b), ()) for a, b in P_((0, 1, 7), (0, 3))],
     C2, (0,), None),
    ('cmd 0x13 FUN_08d2f9de / FUN_0947ad70', 0x08d2f9de, 0x0947ad70,
     [((a, b, c, 0x99), (0x31,)) for a, b, c in P_((0, 2), (0, 6), (0, 1))], C2, (0,), None),
    ('cmd 1 sub 9 FUN_08d2fab0 / FUN_0947adf8', 0x08d2fab0, 0x0947adf8,
     [((a, b, c, 0x99), ()) for a, b, c in P_((0, 0x40), (0, 1, 2), (0, 1))], C9, (0,), None),
    ('cmd 1 press FUN_08d2fb6c / FUN_0947aec2', 0x08d2fb6c, 0x0947aec2,
     [((s, a, b, c), (0x77, e)) for s, a, b, c, e in P_(range(9), (0, 1, 2), (0, 1), (0, 1), (0, 1))], (0,), (0,),
     None),
    ('cmd 1 sub 1 FUN_08d2fc68 / FUN_0947b004', 0x08d2fc68, 0x0947b004,
     [((a, b, c, 0x88), ()) for a, b, c in P_((0, 1, 2), (0, 1), (0, 1))], C9, (0,), None),
    ('cmd 24 FUN_08d2fd2c / FUN_0947b0da', 0x08d2fd2c, 0x0947b0da,
     [((a, b, d, 3), (s0, s1)) for a, (b, d), s0, s1 in P_((0, 1, 3, 4, 5, 6, 7), ((0, 0), (4, 1)), (0, 5), (0, 1, 2))],
     C2, (0,), None)]
for name, f7, fm, argl, curs, ebs, amap in TWINS:
    bad, n = [], 0
    for q, qv in P_((0, 1), (0, 1, 2, 3)):
        d7, dm = deck700(q, qv), deckmk2(q, qv)
        for (args, stack), cur, st, eb in P_(argl, curs, (0, 6), ebs):
            try:
                p = _run(d7, f7, args, stack, cur, st, eb)
                m = _run(dm, fm, amap(args) if amap else args, stack, cur, st, eb)
            except Exception as e:
                bad.append(('stopped', str(e)[:60])); break
            n += 1
            if p != m:
                bad.append(('q%d qv%d cur%d st%d eb%d %s' % (q, qv, cur, st, eb, args),
                            [('+%#x' % (4 * i), hex(p[i]), hex(m[i])) for i in range(28) if p[i] != m[i]]))
    check('MK2 twin: %s, %d commands (QUANTIZE off/on x beat value 0..3 x current x state x arguments): the core-bound '
          'command = the MK2 deck\'s, word for word' % (name, n), not bad, str(bad[:2]))

# The one input the twins leave out on purpose: current hot cue -1 (FUN_08d3c218 leaves
# (0x0b6c3d49 & 0x7f) - 1), where the 700's loop cmd 1 and cmd 3 FUN_08d2f500 send slot + 4 = 3 and the MK2's mapper
# FUN_09479a16 gives 1.  The core's cmd 1 / cmd 3 handlers see a subcommand only through its map FUN_0932e39a
# (subcommand -> slot, flag via r5; the raw 'cmp/eq #1' on it sit in the cmd 7 handler only, 0x093302a8 / 0x093307ea):
# run here in this image, 1 and 3 map alike (slot 0, flag 0 = no hot cue), and every subcommand 0..15 maps as on the
# stock MK2 app
_MAPM = 0x0932e39a
_MAP7 = [v + _MAPM - int(k.split('-')[0], 16) for k, v in S['spans'].items()
         if int(k.split('-')[0], 16) <= _MAPM < int(k.split('-')[1], 16)]


def _map(img, fn):
    c = CPU(bytearray(img))
    out = []
    for sub in range(16):
        c.poke32(0x0fff1000, 0x5a5a5a5a)
        c.r[15] = 0x0fff0000
        r = c.call(fn, (sub, 0x0fff1000), max_steps=200)
        out.append((r, c.peek32(0x0fff1000)))
    return out


_m7 = _map(IMG7, _MAP7[0]) if len(_MAP7) == 1 else None
_mm = _map(IMGM, _MAPM)
check('core subcommand map FUN_0932e39a (here %s): 1 and 3 alike (slot 0, flag 0), D..H 10..14 -> slots 4..8, and '
      'all of 0..15 as on the stock MK2' % [hex(a) for a in _MAP7],
      _m7 is not None and _m7 == _mm and _m7[1] == _m7[3] == (0, 0) and
      [_m7[s] for s in range(10, 15)] == [(s - 6, 1) for s in range(10, 15)], str((_m7, _mm)))

# the deck's reply handler FUN_08d2fdd4 (stock code) reads a reply's echoed +0x2c (stack copy @(4,r15)) in 17 places; a
# cmd 1 reply reaches only those that test it against 0 or keep its low byte (fuzz: random deck RAM, every callee
# stubbed alike), so dropping / replacing the 700 field (bits 8..11) above changes nothing the 700 deck does
import hashlib, random as _random
RH = 0x08d2fdd4
assert IMG7[RH - 0x08000000:RH - 0x08000000 + 4] == bytes.fromhex('c62fd62f'), 'reply handler entry changed'
RH_END = 0x08d30bf2
LOADS = [a for a in range(RH, RH_END, 2) if (IMG7[a - 0x08000000] | IMG7[a - 0x08000000 + 1] << 8) & 0xf0ff == 0x50f1]


def _h(a):
    return IMG7[a - 0x08000000] | IMG7[a - 0x08000000 + 1] << 8


def _value_safe(a):
    """the first instruction after the load that reads its register is tst Rn,Rn or extu.b Rn"""
    n = (_h(a) >> 8) & 15
    for b in range(a + 2, a + 14, 2):
        op = _h(b)
        if op == 0x2008 | n << 8 | n << 4:
            return True
        if op & 0xf00f == 0x600c and (op >> 4) & 15 == n:
            return True
        if (op >> 4) & 15 == n or (op >> 8) & 15 == n:
            return False
    return False


class OutStubs(dict):
    """every call / jump out of FUN_08d2fdd4 is a stub: recorded with r4..r7, r0 = a per-seed value by call count"""
    def __init__(self, calls, rets):
        super().__init__(); self.calls, self.rets = calls, rets

    def __contains__(self, a):
        return not (RH <= a < RH_END)

    def __getitem__(self, a):
        def s(cc):
            self.calls.append((a, cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
            cc.r[0] = self.rets[len(self.calls) % len(self.rets)]
        return s


RANGES_RND = [(0x0b300000, 0x0b700000), (0x08c00000, 0x08c30000), (0x09d20000, 0x09d40000), (0x0ba00000, 0x0bb00000)]


class FuzzCPU(CPU):
    def __init__(self, image, seed):
        super().__init__(image); self.seed = seed

    def rb(self, a):
        p = a & 0x1fffffff
        o = p - 0x08000000
        if 0 <= o < len(self.img):
            return self.img[o]
        if p in self.ram:
            return self.ram[p]
        if any(lo <= p < hi for lo, hi in RANGES_RND):
            h = hashlib.blake2b(b'%d:%d' % (self.seed, p >> 2), digest_size=8).digest()
            vals = (0, 0, 0, 1, 1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15, 17, 18, 19, 20, 22, 23, 0xff,
                    0xffffffff, 0x10000, 0x80000000, int.from_bytes(h[4:8], 'little'))
            return (vals[h[0] % len(vals)] >> (8 * (p & 3))) & 0xff
        return 0


RH_IMG = bytearray(IMG7)                                      # shared: a write into the image fails the case


def reply_run(seed, v2c):
    c = FuzzCPU(RH_IMG, seed)
    calls = []
    c.stubs = OutStubs(calls, [(seed * 31 + 7 * i) % 7 for i in range(64)])
    if seed % 2:                 # half the states on the path that keeps a cmd 1 reply's +0x2c (0x08d30560)
        c.poke32(0x0b6c4268, 2); c.poke32(0x0b310430, 1)
    rep = 0x0c700000
    rr = _random.Random(seed)
    w = [rr.choice((0, 0, 1, 2, 5, 0x1234)) for _ in range(28)]
    w[2], w[9], w[11] = 0, 1, v2c
    for i, x in enumerate(w):
        c.poke32(rep + 4 * i, x)
    c.r[15] = 0x0fff0000
    try:
        r0 = c.call(RH, (rep,), max_steps=300000)
    except Exception as e:
        r0 = 'stopped ' + str(e)[:40]
    ws = [x for x in c.writes if not (0x0ffe0000 <= x[0] < 0x10000000) and not (rep <= x[0] < rep + 0x70)]
    if any(0x08000000 <= x[0] < 0x08000000 + len(RH_IMG) for x in ws):
        r0 = 'wrote into the image'
    return (r0, ws, calls), {a for a in c.trace if a in LOADS}


bad, ran, stopped = [], set(), 0
for seed in range(300):
    for a, b in ((0x105, 0x005), (0x305, 0x005), (0xf05, 0x005), (0x101, 0x001), (0x101, 0x501), (0x103, 0x003),
                 (0xf01, 0x001), (0x201, 0x901)):
        ra, ca = reply_run(seed, a)
        rb_, cb = reply_run(seed, b)
        ran |= ca | cb
        stopped += isinstance(ra[0], str) + isinstance(rb_[0], str)
        if ra != rb_:
            bad.append((seed, hex(a), hex(b)))
unsafe = [hex(a) for a in sorted(ran) if not _value_safe(a)]
check('the deck\'s reply handler FUN_08d2fdd4, cmd 1 replies, 300 random deck states x 8 700 / MK2 +0x2c pairs: '
      'identical writes, calls and result; the reply +0x2c loads it reached (%s of %d) only test it against 0 or keep '
      'its low byte' % ([hex(a) for a in sorted(ran)], len(LOADS)),
      not bad and not unsafe and 0x08d30560 in ran and not stopped, str((bad[:3], unsafe, stopped)))

# no 700 deck code reads the context byte +0xa8d (the MK2 engine's +0x14f1, where its +0x2c readers store the field):
# oldctx_scan's propagation over +0xa8c..+0xa8f with a 2000-instruction window, the dead 700 core skipped
import inspect, oldctx_scan
_src = inspect.getsource(oldctx_scan.scan)
assert 'range(120)' in _src
_ns = dict(vars(oldctx_scan))
exec(_src.replace('range(120)', 'range(2000)'), _ns)
_ns['LO'], _ns['HI'] = oldctx_scan.OLD + 0xa8c, oldctx_scan.OLD + 0xa90
_nl, _ns_, _hits = _ns['scan'](IMG7)
_acc = sorted({(h[1], h[3]) for h in _hits})
check('no deck code reads or writes the context byte +0xa8d (%d literal words into the context, %d loads followed); '
      'its neighbours +0xa8c / +0xa8e / +0xa8f only as FUN_08d36a82\'s byte writes' % (_nl, _ns_),
      _acc and all(o != 0xa8d for a, o in _acc) and all(0x08d36a82 <= a < 0x08d36e00 for a, o in _acc),
      str([(hex(a), hex(o)) for a, o in _acc]))

# ------------------------------------------------------------------ pe_jump (the XDJ-1000MK2's
# FUN_094923da) an own pad whose deck slot holds this track's cue (pad state 1 / 2, track id = INFO; byte 3 is not part of
# the id) is pressed: the cue itself (8 keys), nothing posted, nothing written to the deck slot; a pad the deck is
# registering (5 / 6) or whose CALL is in flight (CREQ bit / CPEND = its slot) -> -1, nothing written; any other own pad
# is a CALL: CREQ |= its bit, CKEY = INFO, CRT = BLINK (all with interrupts masked), -1 - no command of ours, no track
# id stamp, no pad state, CO_PK / CO_PKF / CO_SW untouched (press_pump's pending press keeps its words)
PAD, KS, TID = O8["pad"], O8["rsvd0"], O8["tid"]     # (KS: the spare word rsvd0)
M32 = 0xffffffff
CO = S['carry']['co']
from pre8 import O_CREQ, O_CPEND, O_CKEY, O_CRT, CO_PK, CO_PKF, CO_SW


def wlog_imask(R):
    """log (phys address, SR.IMASK) of every write (the CALL request's masked-write check)"""
    wl = []
    _w = R.cpu.write

    def wr(a, n, v):
        wl.append((R.cpu.phys(a), getattr(R.cpu, 'sr', 0) >> 4 & 15))
        _w(a, n, v)
    R.cpu.write = wr
    return wl


def pj(R, c):
    return R.cpu.call(L['pe_jump'], (c,), max_steps=400000)


def p8words(R):
    return [R.p(o) for o in range(0, 128, 4)]


R = Rig()
for k in range(1, 9):
    R.cpu.poke32(PAD + 4 * k, 1 if k != 6 else 2)
ok = True
for c in range(8):
    R.cpu.poke32(CO + CO_PKF, 7); R.cpu.poke32(CO + CO_PK, 0); R.cpu.poke32(CO + CO_PK + 4, 0)
    before = p8words(R)
    v = pj(R, c)
    ok = ok and v == c and not R.posts and R.cpu.peek32(PAD + 4 * (c + 1)) == (1 if c != 5 else 2) and \
        p8words(R) == before and R.cpu.peek32(CO + CO_PKF) == 0 and R.cpu.peek32(CO + CO_PK + 4) == 3 and \
        R.cpu.peek32(KS) == 0
check('own8 pe_jump A..H held (deck pad state 1 / 2, track id = INFO): the cue itself (8 keys), nothing posted, the deck '
      'slot and the p8 block unchanged, CO_PK = INFO / CO_PKF 0 for o8_keyon, rsvd0 (the old KSLOT) untouched', ok)
R = Rig()
R.cpu.poke32(PAD + 4 * 7, 1); R.cpu.poke32(TID + 7 * 8 + 4, 3); R.cpu.wb(TID + 7 * 8 + 3, 0x5a)
v = pj(R, 6)
check('own8 pe_jump G: track id byte 3 differs (not part of the id, the deck\'s rule): held, its track id left to the deck',
      v == 6 and not R.posts and R.cpu.rb(TID + 7 * 8 + 3) == 0x5a and R.p(O_CREQ) == 0)
for st in (5, 6):
    R = Rig()
    R.cpu.poke32(PAD + 4 * 7, st)
    before = p8words(R)
    v = pj(R, 6)
    check('own8 pe_jump G, deck pad state %d (the deck registers it): -1, nothing written (the press waits like the '
          'deck\'s own: its press gate ignores 5 / 6, the MK2 its slot type 3)' % st,
          v == M32 and not R.posts and p8words(R) == before and R.cpu.peek32(PAD + 28) == st)
# the CALL request
for name, pad, tidpatch in (('pad state 0 (never registered)', 0, None),
                            ('pad state 1, another track id (byte 2)', 1, lambda R: R.cpu.wb(TID + 5 * 8 + 2, 0x02)),
                            ('pad state 2, another medium (byte 0)', 2, lambda R: R.cpu.wb(TID + 5 * 8, 0x01)),
                            ('pad state 1, another id word', 1, lambda R: R.cpu.poke32(TID + 5 * 8 + 4, 9)),
                            ('pad state 3', 3, None), ('pad state 4', 4, None)):
    R = Rig()
    R.cpu.poke32(PAD + 20, pad)
    if tidpatch:
        tidpatch(R)
    tid0 = bytes(R.cpu.rb(TID + 40 + i) for i in range(8))
    R.cpu.poke32(HC['blink'], 4321)
    R.cpu.poke32(CO + CO_PK, 0x99); R.cpu.poke32(CO + CO_PKF, 1); R.cpu.poke32(CO + CO_SW, 0)
    R.cpu.sr = 0x40000000
    wl = wlog_imask(R)
    v = pj(R, 4)
    um = [hex(a) for a, im in wl if P8 <= a < P8 + 0x80 and im != 15]
    ok = (v == M32 and not R.posts and R.p(O_CREQ) == 1 << 4 and R.p(O_CPEND) == 0 and
          (R.p(O_CKEY), R.p(O_CKEY + 4)) == (0x10300, 3) and R.p(O_CRT) == 4321 and
          bytes(R.cpu.rb(TID + 40 + i) for i in range(8)) == tid0 and R.cpu.peek32(PAD + 20) == pad and
          R.cpu.peek32(CO + CO_PK) == 0x99 and R.cpu.peek32(CO + CO_PKF) == 1 and R.cpu.peek32(CO + CO_SW) == 0 and
          not um and R.cpu.sr == 0x40000000)
    check('own8 pe_jump E, %s: a CALL - CREQ bit 4, CKEY = INFO, CRT = BLINK, -1; no post, no track id stamp, pad state '
          'kept, CO_PK / CO_PKF / CO_SW untouched; every p8 write with SR.IMASK 15, SR back' % name, ok,
          (v, hex(R.p(O_CREQ)), R.posts[:1], um))
# a second quick tap while the CALL is in flight (requested, or registered with its press due): -1, nothing new
for name, setup in (('requested (CREQ bit)', lambda R: R.p(O_CREQ, 1 << 4)),
                    ('registered, its press due (CPEND = 5)', lambda R: (R.p(O_CPEND, 5), R.cpu.poke32(PAD + 20, 1))),
                    ('being registered (CPEND = 5, pad 5)', lambda R: (R.p(O_CPEND, 5), R.cpu.poke32(PAD + 20, 5)))):
    R = Rig()
    R.cpu.poke32(PAD + 20, 0)
    setup(R)
    R.p(O_CKEY, 0x10300); R.p(O_CKEY + 4, 3); R.p(O_CRT, 77)
    before = p8words(R)
    R.cpu.poke32(HC['blink'], 9999)
    v = pj(R, 4)
    check('own8 pe_jump E twice, its CALL %s: -1, nothing written (CRT kept)' % name,
          v == M32 and not R.posts and p8words(R) == before, (v, hex(R.p(O_CREQ))))
# CALL on another letter while one is pending: both bits; requests left from another track (CKEY != INFO) are dropped
R = Rig()
R.cpu.poke32(PAD + 20, 0); R.cpu.poke32(PAD + 28, 0)
R.p(O_CREQ, 1 << 4); R.p(O_CKEY, 0x10300); R.p(O_CKEY + 4, 3)
v = pj(R, 6)
ok1 = v == M32 and R.p(O_CREQ) == (1 << 4 | 1 << 6)
R.p(O_CREQ, 1 << 4); R.p(O_CKEY, 0x10300); R.p(O_CKEY + 4, 2)                 # E requested on Disco
v = pj(R, 6)
check('own8 pe_jump: CALL G while E is requested -> both bits; while E\'s request is another track\'s (CKEY = Disco) -> '
      'E\'s request dropped, CKEY = INFO, only G', ok1 and v == M32 and R.p(O_CREQ) == 1 << 6 and
      (R.p(O_CKEY), R.p(O_CKEY + 4)) == (0x10300, 3), hex(R.p(O_CREQ)))
# no command of ours: a CALL posts nothing whatever the state (the 8 letters x pad states 0..6 x CREQ / CPEND)
bad = []
for c in range(8):
    for st in range(7):
        for creq, cpend in ((0, 0), (1 << c, 0), (0, c + 1), (0xff ^ (1 << c), 0)):
            R = Rig()
            R.cpu.poke32(PAD + 4 * (c + 1), st); R.p(O_CREQ, creq); R.p(O_CPEND, cpend)
            R.p(O_CKEY, 0x10300); R.p(O_CKEY + 4, 3)
            v = pj(R, c)
            held = st in (1, 2) and not creq >> c & 1 and cpend != c + 1
            want_req = not held and st not in (5, 6) and not creq >> c & 1 and cpend != c + 1
            exp_creq = creq | (1 << c) if want_req else creq
            if R.posts or v != (c if held else M32) or R.p(O_CREQ) != exp_creq or R.p(O_CPEND) != cpend or \
                    R.cpu.peek32(PAD + 4 * (c + 1)) != st:
                bad.append((c, st, creq, cpend, v, hex(R.p(O_CREQ))))
check('own8 pe_jump, 8 letters x deck pad state 0..6 x CREQ / CPEND (224 states): press iff held, a CALL request iff '
      'neither held, registering nor in flight; never a post, the pad state never written', not bad, bad[:4])

# CFLY (our CALL started, its end not yet checked by the deck task's o8_callstep): its letter waits
# (-1, nothing written) even when its deck slot already says held (the reply in, its track id not yet checked: after a
# load the stock reply stamps INFO on the old track's pair); another letter's CFLY bit does not matter
from pre8 import O_CFLY
bad = []
for c in range(8):
    for st in (0, 1, 2, 5):
        for fly in (1 << c, 0xff ^ (1 << c)):
            R = Rig()
            R.cpu.poke32(PAD + 4 * (c + 1), st); R.p(O_CFLY, fly)
            R.p(O_CKEY, 0x10300); R.p(O_CKEY + 4, 3)
            before = p8words(R)
            v = pj(R, c)
            mine = fly >> c & 1
            held = st in (1, 2) and not mine
            want_req = not mine and st not in (1, 2, 5)
            exp = before[:]
            if want_req:
                exp[O_CREQ // 4] |= 1 << c
                exp[O_CRT // 4] = R.p(O_CRT)
            if R.posts or v != (c if held else M32) or p8words(R) != exp or R.cpu.peek32(PAD + 4 * (c + 1)) != st:
                bad.append((c, st, hex(fly), v, hex(R.p(O_CREQ))))
check('own8 pe_jump (T4-8b), 8 letters x deck pad state 0 / 1 / 2 / 5 x CFLY (its own bit / every other bit): its own '
      'bit -> -1, nothing written; another letter\'s bit -> press iff held, else the CALL request; never a post', not bad,
      bad[:4])

# ------------------------------------------------------------------ ack_wrap
# every reply reaches the real reply routine exactly once with r4 / r5 intact: no command of ours exists, so
# a +0x14 of MARK is just a stale word - the deck's own 0x16 / 0x17, the engine's phase-10 /
# phase-0x30 reports, cmd 1, a REC: all go on; the p8 block is never touched
blk = 0x0c840000
bad = []
for mark in (0, MARK):
    for cmd, ph in ((0, 10), (0, 0x30), (1, 0), (0x12, 0), (0x16, 0), (0x17, 0), (2, 0), (4, 0)):
        R = Rig()
        R.p(O_REG, 0x5a); R.p(O_CREQ, 0x10); R.p(O_CPEND, 3)
        before = p8words(R)
        w = [0] * 28
        w[2], w[4], w[5], w[10], w[12] = cmd, 0x6c, mark, 0xffffffff, ph
        R.put(blk, w)
        R.cpu.call(L['ack_wrap'], (CTX, blk), max_steps=400000)
        if not (len(R.real_acks) == 1 and R.real_acks[0][:2] == (CTX, blk) and not R.posts and p8words(R) == before):
            bad.append((hex(cmd), hex(ph), hex(mark), len(R.real_acks), len(R.posts)))
check('ack_wrap: every reply (cmd 0 phase 10 / 0x30, 1, 2, 4, 0x12, 0x16, 0x17; +0x14 0 or the retired MARK) reaches the '
      'real routine once with r4 / r5 intact, nothing posted, the p8 block untouched', not bad, str(bad[:4]))

# ------------------------------------------------------------------ dsp_up (compact layout)
if 'dsp_up' in L:
    R = Rig()
    lo, n = S['dsp_base'], 0x87af0
    for a in range(lo, lo + n, 0x1000):
        R.cpu.poke32(a, 0x12345678)
    R.cpu.poke32(lo + n - 4, 0x9abcdef0)
    calls = []
    def up(c):
        calls.append(c.peek32(lo)); c.r[0] = 1
    R.cpu.stubs[0x08c3777c] = up
    v = R.cpu.call(L['dsp_up'], (), max_steps=2000000)
    clear = all(R.cpu.peek32(a) == 0 for a in range(lo, lo + n, 0x1000)) and R.cpu.peek32(lo + n - 4) == 0
    check('dsp_up: the uploader sees the program, its result kept, the area cleared after',
          calls == [0x12345678] and v == 1 and clear)
# ------------------------------------------------------------------ QUANTIZE BEAT VALUE (Combined: MK2CORE_QV)
if S.get('qv'):
    for qv, d in ((0, 1), (1, 2), (2, 4), (3, 8)):
        R = Rig()
        R.cpu.poke32(S['qv'], qv)
        out = R.copy({8: 1, 0x24: 5, 0x40: 3})
        check('QBV %d: divisor %d in +0x62 / +0x60' % (qv, d), out[0x60 // 4] == (d << 16) | d, '%#x' % out[0x60 // 4])

# ------------------------------------------------------------------ hot cue carry-over: verify_carry.py, which
# needs the 8 hot cues stage's labels too (transplant.py records where its symbols were: 'hc4_syms')
_hsy = S.get('hc4_syms')
if _hsy and os.path.exists(_hsy):
    import subprocess
    _vc = subprocess.run([sys.executable, '-I', '-B', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                   'verify_carry.py'), APP, _hsy],
                         capture_output=True, text=True)
    _ln = [x for x in _vc.stdout.splitlines() if x.startswith(('PASS', 'FAIL'))]
    for x in _ln:
        print('carry: ' + x)
        res.append(x.startswith('PASS'))
    check('verify_carry.py ran to its end (%d cases)' % len(_ln), _vc.returncode in (0, 1) and 'RESULT:' in _vc.stdout and _ln,
          (_vc.stderr or '')[-400:])
else:
    check('verify_carry.py: the 8 hot cues stage\'s symbols (transplant.py\'s hc4_syms)', False, _hsy)

print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
