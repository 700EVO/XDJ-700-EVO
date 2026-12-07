"""verify_carry.py <app built by transplant.py (own8)> <the 8 hot cues stage's .syms.json> : the hot cue carry-over
(pre8.py carry_routines, pe_jump's guards / pj_for, own8 o8_keyon / o8_dlfill, hc4.s's VAR_COHOOK calls) on the
SH-4 interpreter, against a Python model of the XDJ-1000MK2's behaviour:
  wiring     VAR_COHOOK -> co_hook, VAR_FOREIGN 0, the CO block inside the RAM init_shim clears, the op dispatch
  co_load    every pad holding a cue keeps it at a load: its key = the model's -> own (LOADED), else carried (VAR_FOREIGN);
             the FLAC guard (desc2 +8 == 5 for the new track or the pad's); the switch window ends; (carry off: all empty)
  co_auto    0 for flag 0 or an engine switch (INFO's key != desc2's); else no carried pad stays and the pads
             take the model's cues (key, loop bit, colour 0, type)
  co_gui     the lit / loop masks (carried pads lit outside CALL mode with their own loop bit), the validity follower
             (REG, no CALL of ours in flight (CREQ / CPEND), deck pad state 1 / 2, the slot's track id = the
             pad's; kept while a switch is pending), INFO's key
             noted
  co_col     the colour a pad shows: its own cue's (PADCOL, following the loaded track's word while it is that track's)
  co_touch   the MK2's pad dispatch by mode x pad (own / carried / stored / empty) x a settled track or not;
             DELETE of a carried pad (pad + deck slot cleared, no 0x7d7); CALL over a carried pad (owner change)
  co_rec     a record of the model's track books the model (1), another track's (switched meanwhile) becomes a carried pad
  pe_jump    the load guards for every press; a carried pad: the plain press (no post, no track id stamp, the
             deck slot's exact state, the switch window, INFO's key for o8_keyon); refused / dropped cases; the switch
             window (same-track re-press only); the load window (720 panel frames)
  o8_keyon   a press is cancelled when INFO changed since pe_jump let it through
  ack_wrap / o8_dlfill  every reply reaches the deck's routine (no command of ours: a +0x14 MARK is stale),
             the p8 block untouched; o8_dlfill does not write the p8 block; a CALL is a request for the deck task (CREQ,
             CKEY, CRT; pe_fchk / pj_for / co_touch's DELETE refuse while one is in flight: CREQ / CPEND)
  hc4 + hook the stage's ui_wrapper / touch_wrapper / rec_send / paint_bars with the real hook: a Bermuda -> Disco load
             keeps the pads (S1), a carried press queues the plain press (S2), DELETE / CALL / REC on carried pads (S5,
             S6, S9), AUTO LOAD on clears them (S8), the same track again keeps everything (S7), power-up state (S15)
  press rules  no press into a slot not registered for it (pj_notreg needs INFO = the model's track at any time;
             REG bit cleared while the pair is pending), own DELETE / CALL conversion need INFO = the model's track past
             the window too, the deck's load busy word 0x0b6c4284 drops presses, the switch window opens when o8_keyon
             sends the carried press (none for a cancelled / never-sent one), a carried pad of the track the engine
             switched to is pressed in the load window, the double tap, co_load keeps a pad own only inside VAR_MASK
             with its deck slot intact, a 2000-state press fuzz
  autoadv    (CONTINUE auto-advance) pe_jump drops presses while 0x0b6c428c is 1..3; ack_wrap notes a phase-10
             report's key (CO_AAK); co_d2 at the 5 desc2 sites (co_auto / co_fill types, co_load FLAC guard, co_rec type,
             pe_jump's load window) takes INFO for the auto-advanced track; o8_keyon clears CO_AAK on a carried press
  crossing   a seamless CONTINUE crossing (INFO + the model follow; desc2 / CO_AAK / INFO+0x3c
             do not; no 0x16/0x17): every pad keeps its cue whatever HOT CUE AUTO LOAD (MK2 0x0949845c / stock
             FUN_08d36a82 load no hot cue), REG / track ids / slots untouched, nothing posted; a carried pad of the previous
             track = the plain press back; CALL on the crossed track registers for it
  aakend     (and the backward walk) co_load ends the auto-advance key (CO_AAK) when the
             cue list is another track's (not while 0x0b6c428c is 1..3; interrupts masked): a stale CO_AAK never makes a
             later crossing into that track a load (AUTO LOAD on / off), the MEMORY auto-advance still loads (the whole
             ack_wrap -> 428c 1..3 -> INFO -> cue list order, a cue list of the old track inside the chain keeps the key),
             the realistic crossing order (INFO first, refreshes with the old model, then the cue list), REVERSE crossings
             (into the previous list track; back into the browse-loaded track = a load with AUTO LOAD on, decided by
             the load latch below)
  latch      the load latch CO_LDK: set only where a
             real load happens, whatever the screen - co_ldhook (the 0x40f handler's call of FUN_08d3a0ec, own8.apply's
             pool word: browse / LINK loads, instant doubles; it also ends CO_AAK) and ack_wrap (the phase-10 report: the
             MEMORY auto-advance) - marked built by o8_dlfill (CO_LDS), consumed by co_auto: a load only for the latched
             track's own cue list; no latch (a seamless crossing either way, a carried switch, a rebuild, a crossing back
             into the browse-loaded track) never loads (MK2 0x0949845c / stock FUN_08d36a82); a load whose cue list the GUI
             never saw (PERFORM closed, a crossing next) = its deck slots become the carried pads (auto-load) or nothing
             (AUTO LOAD off); pe_jump's load window waits only for a latched load of INFO's track; S18 off-PERFORM browse /
             LINK loads + crossings, crossings back with AUTO LOAD on / off, the MEMORY auto-advance (PERFORM open and
             closed), the stale CO_AAK, a rebuild of the same track
  listctx    (MK2CORE_LISTCTX) the track identity includes the browse-list context, the MK2's
             7-word descriptor (FUN_09538264 / FUN_09445cea): co_load / co_peek take a carried pad of INFO's track as own
             only when its engine record (own8 mra: +0x18 key, +0x1c id, +0x14 position, +0x00 category, +0x04 / +0x08
             / +0x0c list ids) = INFO+0x20's; the MK2's list-context cases, each word, byte 3 ignored, the load window
             (another key: the plain rule), co_ectx a leaf; the random co_load / LIFECYCLE fuzz with random list contexts;
             pe_jump: an own pad held by the deck but registered under another list registers again (a CALL
             request); 12 mutants (co_ectx forced, each word dropped, the key gate dropped, co_load /
             co_peek / pe_jump ignoring it)
Prints PASS/FAIL per case and 'RESULT: n/n'."""
import json, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU
import pre8
from pre8 import (CO_SW, CO_SWK, CO_SWT, CO_LI, CO_LIT, CO_PK, CO_PLOOP, CO_NSW, CO_NDROP, CO_NVAL, CO_NCAN, CO_KEY,
                  CO_COL, CO_TYPE, CO_SHOW, CO_SIZE, SW_FRAMES, DESC2, LCHK, KREC, FLAC_TYPE, INFO, MARK, O_ST, O_SLOT,
                  O_PEND, O_REG, CO_PKF, LDBUSY, CO_LDK, CO_LDS, CO_NLD, CO_NLC, F_LOAD40F, LD40F_LIT, CO_AAK, AALOAD,
                  O_CREQ, O_CPEND, O_CKEY, O_CRT, O_CFLY)
import sh4emu

APP = sys.argv[1]
S = json.load(open(APP + '.syms.json'))
HS = json.load(open(sys.argv[2]))
L = S['labels']
HC = S['hc4']
P8 = S['p8']
O8 = S['own8']['ram']
CA = S['carry']
CO, ON, CF = CA['co'], CA['on'], CA['flac']
IMG = open(APP, 'rb').read()
B = 0x08000000
res = []
M32 = 0xffffffff



def stub_find(cc):
    """the stock record finder FUN_08d902f8 as a stub: r0 = 0 (no record), and r1..r7 clobbered like the real routine
    (its loop sets r5 = the p8key0 address, FUN_08cfb37e r6; SH ABI caller-saved) - a stub that kept r5 / r6 would hide
    a key compared after o8_recsync in o8_dlfill"""
    for i in range(1, 8):
        cc.r[i] = 0xdead0000 | i
    cc.r[0] = 0

def check(name, cond, detail=''):
    res.append(bool(cond))
    print('%s  %s%s' % ('PASS' if cond else 'FAIL', name, ('  (' + str(detail) + ')') if detail and not cond else ''))


u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
KA, KB, KC, KL = (0x00010300, 3), (0x00010300, 2), (0x00010300, 6), (0x00010302, 7)   # Bermuda, Disco, Club, a LINK track
K0 = (0, 0)
BLINK0 = 5000


CTX0 = (2, 0, 0, 0, 0)     # the rig's default list context: INFO+0x28..+0x38 = an engine record's
                           # +0x14 (Rig.slot's mstate 2) / +0x00 / +0x04 / +0x08 / +0x0c as Rig.slot leaves them
IMGS = [IMG]               # the image a new Rig takes (the LISTCTX mutants swap it)


class Rig:
    def __init__(self, info=KA, model=KA, desc2=KA, blink=BLINK0):
        self.c = CPU(bytearray(IMGS[0]))
        c = self.c
        self.ctx = CTX0
        c.r[15] = 0x0fff0000
        self.key(INFO, info); self.key(DESC2, desc2); self.key(HC['modelkey'], model)
        self.key(CO + CO_LI, info); c.poke32(CO + CO_LIT, 0)
        c.poke32(HC['blink'], blink)
        self.tid_writes = []

        def stamp(cc):                                   # FUN_08d37984(slot): the slot's track id = INFO's (bytes 0..2, +4)
            self.tid_writes.append(cc.r[4])
            for i in range(3):
                cc.wb(O8['tid'] + 8 * cc.r[4] + i, cc.rb(INFO + i))
            cc.poke32(O8['tid'] + 8 * cc.r[4] + 4, cc.peek32(INFO + 4))
        c.stubs[0x08d37984] = stamp
        self.anypend = 0
        c.stubs[L['o8_anypend8']] = lambda cc: cc.r.__setitem__(0, self.anypend)

    def key(self, a, k, b3=0):
        self.c.poke32(a, k[0] | b3 << 24); self.c.poke32(a + 4, k[1])
        if a == INFO:              # the deck writes its 7-word descriptor INFO+0x20 with the key (0x40f / follow)
            self.c.poke32(INFO + 0x20, k[0] | b3 << 24); self.c.poke32(INFO + 0x24, k[1])
            for i, v in enumerate(self.ctx):
                self.c.poke32(INFO + 0x28 + 4 * i, v)

    def infoctx(self, k, ctx, b3=0, b3d=None):
        """INFO = track k loaded through list context ctx (position, category, list ids); b3d: byte 3 of
        INFO+0x20 (not part of the descriptor compare)"""
        self.ctx = ctx; self.key(INFO, k, b3)
        if b3d is not None:
            self.c.wb(INFO + 0x23, b3d)

    def edesc(self, s, k, ctx, b3=0):
        """engine record s (own8 mra, 0x68 each) registered for track k under list context ctx: +0x18 key,
        +0x1c id, +0x14 position, +0x00 category, +0x04 / +0x08 / +0x0c the list ids (the MK2's FUN_09538264 order)"""
        m = O8['mra'] + 0x68 * s
        self.c.poke32(m + 0x18, k[0] | b3 << 24); self.c.poke32(m + 0x1c, k[1])
        for off, v in zip((0x14, 0x00, 0x04, 0x08, 0x0c), ctx):
            self.c.poke32(m + off, v)

    def getkey(self, a):
        return (self.c.peek32(a) & 0xffffff, self.c.peek32(a + 4))

    def pad(self, l, key=None, col=None, typ=None, loop=None):
        c = self.c
        if key is not None:
            self.key(CO + CO_KEY + 8 * l, key)
        if col is not None:
            c.poke32(CO + CO_COL + 4 * l, col)
        if typ is not None:
            c.poke32(CO + CO_TYPE + 4 * l, typ)
        if loop is not None:
            v = c.peek32(CO + CO_PLOOP) & ~(1 << l) | (loop << l)
            c.poke32(CO + CO_PLOOP, v)

    def slot(self, s, pad=None, tid=None, reg=None, loop=None, mra=None, mstate=2, b3=0x5a):
        """deck slot s (1..8): pad state, track id, REG bit, loop state; engine mirror record (state, key)"""
        c = self.c
        if pad is not None:
            c.poke32(O8['pad'] + 4 * s, pad)
        if tid is not None:
            for i in range(3):
                c.wb(O8['tid'] + 8 * s + i, (tid[0] >> (8 * i)) & 0xff)
            c.wb(O8['tid'] + 8 * s + 3, b3)
            c.poke32(O8['tid'] + 8 * s + 4, tid[1])
        if reg is not None:
            v = c.peek32(P8 + O_REG) & ~(1 << (s - 1)) | (reg << (s - 1))
            c.poke32(P8 + O_REG, v)
        if loop is not None:
            c.poke32(O8['loop'] + 4 * s, loop)
        if mra is not None:
            c.poke32(O8['mra'] + 0x68 * s + 0x14, mstate)
            c.poke32(O8['mra'] + 0x68 * s + 0x18, mra[0]); c.poke32(O8['mra'] + 0x68 * s + 0x1c, mra[1])

    def inflight(self, l, cpend=False, fly=False):
        """a CALL of ours in flight for letter l: requested (CREQ bit) or, cpend, registered
        with its press still due (CPEND = its slot); fly: its
        deck slot's end not yet seen by the deck task (CFLY bit l)"""
        if fly:
            self.c.poke32(P8 + O_CFLY, self.c.peek32(P8 + O_CFLY) | 1 << l)
        elif cpend:
            self.c.poke32(P8 + O_CPEND, l + 1)
        else:
            self.c.poke32(P8 + O_CREQ, self.c.peek32(P8 + O_CREQ) | 1 << l)

    def tid(self, s):
        return (self.c.peek32(O8['tid'] + 8 * s) & 0xffffff, self.c.peek32(O8['tid'] + 8 * s + 4))

    def carried(self, l, key, loop=0, col=0x80123456):
        """letter l holds a carried cue of track key, its deck / engine slot intact"""
        self.pad(l, key=key, col=col, loop=loop)
        self.slot(l + 1, pad=1 + loop, tid=key, reg=1, loop=0, mra=key)
        self.c.poke32(HC['foreign'], self.c.peek32(HC['foreign']) | 1 << l)

    def own(self, l, key=KA, loop=0):
        self.pad(l, key=key, col=0, loop=loop)
        self.slot(l + 1, pad=1 + loop, tid=key, reg=1, loop=0, mra=key)
        self.c.poke32(HC['loaded'], self.c.peek32(HC['loaded']) | 1 << l)

    def call(self, lab, *args, steps=400000):
        for i in range(8, 15):
            self.c.r[i] = 0x5e000000 + i
        v = self.c.call(L[lab] if isinstance(lab, str) else lab, args, max_steps=steps)
        self.kept = all(self.c.r[i] == 0x5e000000 + i for i in range(8, 15))
        return v

    def hook(self, op, *args):
        return self.call('co_hook', op, *args)

    def v(self, a):
        return self.c.peek32(a)


def latch(R, key=None, built=0):
    """the load latch as a real load leaves it: its track (None: no latch), its cue list built (CO_LDS)"""
    R.key(CO + CO_LDK, key or K0); R.c.poke32(CO + CO_LDS, built)


def ldhook(R, regs=(0x4444, 0x5555, 0x6666, 0x7777)):
    """the deck's 0x40f handler starting a load (INFO / INFO+0x3c written): its jsr through the pool word LD40F_LIT
    (co_ldhook on a carry build, else FUN_08d3a0ec itself); FUN_08d3a0ec stubbed -> [(pr, r4..r7) at its entry]"""
    seen = []
    R.c.stubs[F_LOAD40F] = lambda cc: seen.append((cc.pr, tuple(cc.r[4:8])))
    # MK2CORE_SHADOWFIX: co_ldhook's literal -> sync_08d3a0ec: mirror_sync (stubbed here - it is
    # verify_transplant's; a real one would rewrite the rig's mirrors from its empty MK2 context) runs first, once
    R.msync = []
    if 'sync_%08x' % F_LOAD40F in L:
        R.c.stubs[L['mirror_sync'] & 0x1fffffff] = lambda cc: (R.msync.append(len(seen)), None)
    tgt = u32(LD40F_LIT)
    if tgt == F_LOAD40F:
        seen.append((sh4emu.RET_SENTINEL, tuple(regs)))
        return seen
    for i in range(8, 15):
        R.c.r[i] = 0x5e000000 + i
    R.c.call(tgt, regs, max_steps=400)
    R.c.stubs.pop(L['mirror_sync'] & 0x1fffffff, None)
    R.kept = all(R.c.r[i] == 0x5e000000 + i for i in range(8, 15))
    return seen


def built(R, key):
    """a cue list built for key (the stub's model set by the caller): the real o8_dlfill (the cue-list task; its CO_LDS
    mark, the batch reset, the D..H entries) on the builder's frame, then HOOK_RESUME (stubbed)"""
    c = R.c
    c.stubs[0x08d902f8] = stub_find
    c.stubs[HS['HOOK_RESUME'] & 0x1fffffff] = lambda cc: None
    sp0 = c.r[15]
    c.r[15] = 0x0ffe0000
    c.poke32(0x0ffe0000, key[0] | 0x5a << 24); c.poke32(0x0ffe0004, key[1])
    c.call(L['o8_dlfill'], max_steps=20000)
    c.r[15] = sp0


# ------------------------------------------------------------------ wiring
print('wiring')
check('VAR_COHOOK -> co_hook, VAR_FOREIGN 0 in the image', u32(HC['cohook']) == L['co_hook'] and u32(HC['foreign']) == 0,
      hex(u32(HC['cohook'])))
check('the CO block (%#x..%#x) inside the transplant RAM init_shim clears, below the stray-pointer floor' % (
      CO, CO + CO_SIZE), S['ram_base'] <= CO and CO + CO_SIZE <= S['ram_end'] <= 0x08c1e2b6 and
      IMG[CO - B:CO + CO_SIZE - B] == bytes(CO_SIZE) if CO - B < len(IMG) else S['ram_base'] <= CO)
check('VAR_MODELKEY / VAR_FOREIGN / VAR_COHOOK are the stage\'s (syms)',
      (HC['cohook'], HC['foreign'], HC['modelkey']) == (HS['VAR_COHOOK'], HS['VAR_FOREIGN'], HS['VAR_MODELKEY']))
R = Rig()
check('co_hook: an unknown op answers -1', R.hook(9) == M32 and R.hook(0) == M32 and R.kept)
print('carry-over %s%s' % ('ON' if ON else 'OFF', ', FLAC tracks too' if CF else ''))


# ------------------------------------------------------------------ co_load
LCTX = pre8.LISTCTX and ON          # the list context in the own test (MK2CORE_LISTCTX)


def keq_(a, b):
    return a[0] << 8 & M32 == b[0] << 8 & M32 and a[1] == b[1]


def ectx_ok(key, info, ictx, ed):
    """the MK2's identity beyond the key: a pad whose key is INFO's is own only when its engine record's
    descriptor ed = (key, ctx) equals INFO+0x20's (info, ictx); another key is not looked at (the plain rule, load windows)"""
    if not LCTX or not keq_(key, info):
        return True
    return keq_(ed[0], info) and tuple(ed[1]) == tuple(ictx)


def model_load(held_l, held_f, keys, mk, d2, d2type, types, mask, tids, info=None, ictx=CTX0, eds=None):
    newl = newf = 0
    flac_model = not CF and d2 == mk and d2type == FLAC_TYPE
    for l in range(8):
        if not ((held_l | held_f) >> l) & 1:
            continue
        if keys[l][0] << 8 & M32 == mk[0] << 8 & M32 and keys[l][1] == mk[1] and mask >> l & 1 and \
                tids[l][0] << 8 & M32 == keys[l][0] << 8 & M32 and tids[l][1] == keys[l][1] and \
                (info is None or ectx_ok(keys[l], info, ictx, eds[l])):
            newl |= 1 << l
        elif not CF and (flac_model or types[l] == FLAC_TYPE):
            continue
        else:
            newf |= 1 << l
    return (newl, newf) if ON else (0, 0)


rnd = random.Random(1113)
bad = []
CTXS = (CTX0, (2, 4, 0, 0, 0), (1, 2, 5, 3, 0), (1, 5, 3, 0, 0), (2, 5, 2, 0, 0))   # TRACK / ARTIST / 2025_4 / 2026_06
for t in range(400):
    mk = rnd.choice((KA, KB, KC, KL))
    d2 = rnd.choice((mk, mk, KA, KB))
    d2type = rnd.choice((0xc, FLAC_TYPE, 0xb))
    keys = [rnd.choice((KA, KB, KC, KL, K0)) for _ in range(8)]
    types = [rnd.choice((0, 0xc, FLAC_TYPE)) for _ in range(8)]
    hl, hf = rnd.randrange(256), rnd.randrange(256)
    tids = [rnd.choice((keys[l], keys[l], keys[l], K0, KC, (keys[l][0], keys[l][1] + 1))) for l in range(8)]
    mask = rnd.choice((0xff, 0xff, rnd.randrange(256)))
    # INFO (= the model's mostly) through a random list, each engine record of a random load (the same list,
    # another, another track, empty; byte 3 of the key word random: not compared)
    info = rnd.choice((mk, mk, mk, KA, KB))
    ictx = rnd.choice(CTXS)
    eds = [rnd.choice(((keys[l], ictx), (keys[l], ictx), (keys[l], rnd.choice(CTXS)), (rnd.choice((KA, KB, K0)), ictx),
                       (K0, (0, 0, 0, 0, 0)))) for l in range(8)]
    R = Rig(model=mk, desc2=d2)
    R.infoctx(info, ictx, b3d=rnd.randrange(256))
    R.c.poke32(DESC2 + 8, d2type)
    for l in range(8):
        R.pad(l, key=keys[l], typ=types[l])
        R.c.wb(CO + CO_KEY + 8 * l + 3, rnd.randrange(256))          # byte 3: not part of the key
        R.slot(l + 1, tid=tids[l], b3=rnd.randrange(256))
        R.edesc(l + 1, eds[l][0], eds[l][1], b3=rnd.randrange(256))
    R.c.poke32(HC['loaded'], hl); R.c.poke32(HC['foreign'], hf); R.c.poke32(CO + CO_SW, 1)
    got = R.hook(1, mask)
    want = model_load(hl, hf, keys, mk, d2, d2type, types, mask, tids, info, ictx, eds)
    if (got, R.v(HC['foreign'])) != want or (ON and R.v(CO + CO_SW)) or not R.kept:
        bad.append((t, hex(got), hex(R.v(HC['foreign'])), [hex(x) for x in want]))
check('co_load: 400 random loads (held pads x keys x the model x desc2 / FLAC x the new mask x the deck slots\' track '
      'ids x (T5-12h) INFO\'s list context x the engine records\' descriptors): LOADED / VAR_FOREIGN as the model (own = the '
      'model\'s track, its letter in the mask, its deck slot still that track\'s, %s; LOADED inside VAR_MASK), the switch '
      'window ended, r8..r14 kept' % ('its engine record = INFO+0x20 when its key is INFO\'s' if LCTX else
                                      'no list context (MK2CORE_LISTCTX=0)'), not bad, bad[:3])

# ------------------------------------------------------------------ co_auto: the load latch
# the decision is a load only for the latched load's own cue list (MK2 0x0949845c / stock 700 FUN_08d36a82: a seamless
# crossing or a carried switch never loads hot cues); the latch is kept while its cue list is still to come; a load whose
# cue list was built and another came before the GUI decided (PERFORM closed) = 'collapsed' (its slots: below)
CAT = (('a browse load\'s own cue list, AUTO LOAD off', 0, KA, KA, KA, KA, 1, 'none_c'),
       ('a browse load\'s own cue list, AUTO LOAD on', 1, KA, KA, KA, KA, 1, 'fill'),
       ('the same, flag byte 0x80', 0x80, KA, KA, KA, KA, 1, 'fill'),
       ('the same, the GUI first (o8_dlfill has not marked it yet)', 1, KA, KA, KA, KA, 0, 'fill'),
       ('a LINK load / instant double (0x40f), AUTO LOAD on', 1, KL, KL, KL, KL, 1, 'fill'),
       ('no latch, INFO = desc2 = the model (a crossing / carried switch back into the browse-loaded track, a rebuild '
        'of the same track)', 1, KA, KA, KA, None, 0, 'none'),
       ('no latch, INFO not desc2 (a crossing / a carried switch)', 1, KB, KB, KA, None, 0, 'none'),
       ('the latch = INFO, the model the previous track\'s (its cue list landing during the load)', 1, KB, KA, KB, KB, 0,
        'keep'),
       ('the same, the load\'s own cue list built already (a stale one after it)', 1, KB, KA, KB, KB, 1, 'keep'),
       ('the latch another track, its cue list not built (the auto-advance reported, INFO not following yet)', 1, KA, KA,
        KA, KB, 0, 'keep'),
       ('collapsed (the latched load\'s cue list built, then a crossing\'s), AUTO LOAD off', 0, KC, KC, KB, KB, 1, 'coll0'),
       ('collapsed, AUTO LOAD on (no deck slot holds its cues here)', 1, KC, KC, KB, KB, 1, 'coll'))
for name, flag, info, model, d2, ldk, lds, want in CAT:
    R = Rig(info=info, model=model, desc2=d2)
    R.c.poke32(DESC2 + 8, 0xc)
    R.c.poke32(HC['foreign'], 0x5a); R.c.poke32(HC['loaded'], 0x21)
    mask, loops = 0x2d, 0x24
    R.c.wb(HC['loopmask'], loops)
    for l in range(8):
        R.pad(l, key=KC, col=0x80777777, typ=FLAC_TYPE)
    R.c.poke32(CO + CO_PLOOP, 0xc3)
    latch(R, ldk, lds)
    if ldk:
        R.c.wb(CO + CO_LDK + 3, 0x5a)                  # byte 3: not part of the key
    R.c.poke32(CO + CO_NLC, 7)
    lk0 = (R.v(CO + CO_LDK), R.v(CO + CO_LDK + 4), R.v(CO + CO_LDS))
    R.c.sr = 0x40000000
    got = R.hook(2, flag if flag < 0x80 else 0xffffff80, mask)
    lk = (R.v(CO + CO_LDK), R.v(CO + CO_LDK + 4), R.v(CO + CO_LDS))
    gone = lk == (0, 0, 0)
    if not ON:
        ok = got == (flag if flag < 0x80 else 0xffffff80) & M32 and R.v(HC['foreign']) == 0x5a and lk == lk0
        what = 'carry off: the flag as it is, the latch untouched'
    elif want == 'fill':
        fk = [R.getkey(CO + CO_KEY + 8 * l) for l in range(8)]
        ok = (got == 1 and R.v(HC['foreign']) == 0 and gone and
              all(fk[l] == ((model if mask >> l & 1 else KC)) for l in range(8))
              and all(R.v(CO + CO_COL + 4 * l) == (0 if mask >> l & 1 else 0x80777777) for l in range(8))
              and all(R.v(CO + CO_TYPE + 4 * l) == ((0xc if d2 == model else 0) if mask >> l & 1 else FLAC_TYPE)
                      for l in range(8))
              and R.v(CO + CO_PLOOP) == (0xc3 & ~mask | loops & mask))
        what = 'a load: consumed, the carried pads go, the model\'s cues on the pads'
    else:
        ok = got == 0 and R.v(HC['foreign']) == (0 if want == 'coll' else 0x5a) and \
            R.v(HC['loaded']) == (0 if want == 'coll' else 0x21) and \
            (lk == lk0 if want in ('keep', 'none') else gone) and \
            R.v(CO + CO_NLC) == (8 if want in ('coll', 'coll0') else 7)
        what = {'none_c': 'no auto: consumed, nothing changed', 'none': 'no auto (no load: MK2), nothing changed',
                'keep': 'no auto, the latch kept for its own cue list',
                'coll0': 'consumed (counted), nothing changed (MK2: that load loaded nothing)',
                'coll': 'consumed (counted), the pads = the deck slots holding its cues: none -> all empty'}[want]
    check('co_auto, %s: %s' % (name, what), ok and R.kept and R.c.sr == 0x40000000, (hex(got), [hex(x) for x in lk],
                                                                                    hex(R.v(HC['foreign']))))
if ON:
    # collapsed with AUTO LOAD on (PERFORM closed: the load of Disco, then a crossing into Club, one decision): the load had
    # put Disco's cues on the pads and the crossing carried them - they are exactly the deck slots that still hold a cue
    # of Disco (pe_fchk: REG, no pair pending, pad state 1 / 2, the slot's track id): carried, key Disco, colour 0, type =
    # desc2 +8 when desc2 is Disco, loop bit = pad state 2; LOADED 0; every other pad empty (its colour / type kept);
    # the FLAC guards (no MK2CORE_CARRYFLAC): a FLAC Disco (desc2 +8 = 5) or a FLAC model leaves none
    bad = []
    for t in range(300):
        d2 = rnd.choice((KB, KB, KC, KA))
        R = Rig(info=KC, model=KC, desc2=d2)
        d2t = rnd.choice((0xc, 0xb, 0xc, FLAC_TYPE)); R.c.poke32(DESC2 + 8, d2t)
        latch(R, KB, 1)
        hl = rnd.randrange(256); hf = rnd.randrange(256) & ~hl
        R.c.poke32(HC['loaded'], hl); R.c.poke32(HC['foreign'], hf)
        plp0 = rnd.randrange(256); R.c.poke32(CO + CO_PLOOP, plp0)
        sts = []
        cpu_ = False
        for l in range(8):
            st = dict(reg=rnd.randrange(4) > 0, pend=rnd.randrange(8) == 0, pad=rnd.choice((0, 1, 2, 2, 1, 5, 6)),
                      tid=rnd.choice((KB, KB, KB, KA, K0, KC, (KB[0], KB[1] + 1))))
            R.pad(l, key=rnd.choice((KA, KC, KB)), col=0x80abcdef, typ=0x77)
            R.slot(l + 1, pad=st['pad'], tid=st['tid'], reg=int(st['reg']), b3=rnd.randrange(256))
            if st['pend']:                           # a CALL of ours in flight: the first one CPEND, others CREQ
                R.inflight(l, cpend=not cpu_, fly=rnd.randrange(3) == 0); cpu_ = True      # or CFLY
            sts.append(st)
        got = R.hook(2, 1, 0xff)
        typ = d2t if d2 == KB else 0
        none = not CF and (typ == FLAC_TYPE or (d2 == KC and d2t == FLAC_TYPE))
        bits = 0 if none else sum(1 << l for l in range(8) if sts[l]['reg'] and not sts[l]['pend'] and
                                  sts[l]['pad'] in (1, 2) and sts[l]['tid'] == KB)
        wl = sum(1 << l for l in range(8) if sts[l]['pad'] == 2)
        ok = (got == 0 and R.v(HC['foreign']) == bits and R.v(HC['loaded']) == 0 and R.getkey(CO + CO_LDK) == K0 and
              R.v(CO + CO_NLC) == 1 and R.kept and
              all(R.getkey(CO + CO_KEY + 8 * l) == KB and R.v(CO + CO_COL + 4 * l) == 0 and
                  R.v(CO + CO_TYPE + 4 * l) == typ for l in range(8) if bits >> l & 1) and
              all(R.v(CO + CO_COL + 4 * l) == 0x80abcdef and R.v(CO + CO_TYPE + 4 * l) == 0x77 for l in range(8)
                  if not bits >> l & 1) and
              R.v(CO + CO_PLOOP) == (plp0 & ~bits | wl & bits))
        if not ok:
            bad.append((t, hex(R.v(HC['foreign'])), hex(bits), d2, hex(d2t)))
    check('co_auto collapsed (AUTO LOAD on): 300 random deck slot states (REG, a CALL of ours in flight (CREQ / CPEND; was '
          'PEND), pad state, track id) x desc2 / FLAC: '
          'the carried pads = exactly the slots holding the loaded track\'s cue (key, colour 0, type, loop bit = pad state '
          '2), LOADED 0, the others empty, the FLAC guards; consumed (counted)', not bad, bad[:3])


# ------------------------------------------------------------------ pe_fchk / co_gui
def model_valid(st):
    """st: dict reg, pend (a CALL of ours in flight), pad, tid, key -> the deck slot still holds the pad's cue"""
    return (st['reg'] and not st['pend'] and st['pad'] in (1, 2) and st['key'] != K0 and
            st['tid'][0] == st['key'][0] and st['tid'][1] == st['key'][1])


bad = []
for t in range(300):
    R = Rig()
    sts = []
    cpu_ = False
    for l in range(8):
        st = dict(reg=rnd.randrange(4) > 0, pend=rnd.randrange(6) == 0, pad=rnd.choice((0, 1, 2, 2, 1, 5, 6, 3)),
                  key=rnd.choice((KB, KC, KL, K0)))
        st['tid'] = rnd.choice((st['key'], st['key'], KA, K0, (st['key'][0], st['key'][1] + 1)))
        sts.append(st)
        R.pad(l, key=st['key'], loop=rnd.randrange(2))
        R.slot(l + 1, pad=st['pad'], tid=st['tid'], reg=int(st['reg']))
        if st['pend']:                               # a CALL of ours in flight: the first one CPEND, others CREQ
            R.inflight(l, cpend=not cpu_, fly=rnd.randrange(3) == 0); cpu_ = True          # or CFLY
    fr, cm, lit, lp, sw = rnd.randrange(256), rnd.randrange(3) == 0, rnd.randrange(256), rnd.randrange(256), rnd.randrange(4) == 0
    R.c.poke32(HC['foreign'], fr); R.c.poke32(HC['callmode'], int(cm))
    if sw:
        R.c.poke32(CO + CO_SW, 1); R.key(CO + CO_SWK, KB); R.c.poke32(CO + CO_SWT, BLINK0 - 10)
    plp = R.v(CO + CO_PLOOP)
    got0 = R.hook(6, lit, lp)
    got1 = R.c.r[1]
    f2 = fr if sw else sum(1 << l for l in range(8) if fr >> l & 1 and model_valid(sts[l]))
    wl, wlp = (lit, lp) if cm else (lit | f2, lp & ~f2 | plp & f2)
    fchk = [R.call('pe_fchk', l) for l in range(8)]
    if (R.v(HC['foreign']), got0, got1 & 0xff if False else got1) != (f2, wl, wlp & M32) or \
            fchk != [int(model_valid(sts[l])) for l in range(8)] or R.v(CO + CO_NVAL) != bin(fr & ~f2).count('1'):
        bad.append((t, hex(R.v(HC['foreign'])), hex(f2), hex(got0), hex(wl), hex(got1), hex(wlp)))
check('co_gui / pe_fchk: 300 random states (REG, a CALL of ours in flight (CREQ / CPEND), deck pad state, track id vs '
      'the pad\'s key, CALL mode, a switch '
      'pending): carried pads dropped exactly when the deck slot lost the cue (kept while a switch is pending), lit '
      'outside CALL mode with their own loop bits', not bad, bad[:3])
R = Rig(info=KB)
R.key(CO + CO_LI, KA); R.c.poke32(HC['blink'], 7777)
R.hook(6, 0, 0)
check('co_gui notes a change of INFO\'s key (and when: the load window)', R.getkey(CO + CO_LI) == KB and
      R.v(CO + CO_LIT) == 7777)

# ------------------------------------------------------------------ co_col
ST = 0x0c700000
if HC['ccache']:
    bad = []
    for t in range(200):
        R = Rig(info=rnd.choice((KA, KB)))
        info = R.getkey(INFO)
        stw = [rnd.choice((0, 0x80ff0000, 0x8000ff00)) for _ in range(8)]
        pcol = [rnd.choice((0, 0x800000ff, 0x80abcdef)) for _ in range(8)]
        keys = [rnd.choice((KA, KB, KC)) for _ in range(8)]
        ld, fr, cm = rnd.randrange(256), rnd.randrange(256), rnd.randrange(3) == 0
        fr &= ~ld
        valid = rnd.randrange(3) > 0
        cck = rnd.choice((info, info, KC))
        for k in range(8):
            R.c.poke32(ST + 4 * k, stw[k]); R.pad(k, key=keys[k], col=pcol[k])
        R.c.poke32(HC['ccache'] + 32, cck[0]); R.c.poke32(HC['ccache'] + 36, cck[1]); R.c.poke32(HC['ccache'] + 40, int(valid))
        R.c.poke32(HC['loaded'], ld); R.c.poke32(HC['foreign'], fr); R.c.poke32(HC['callmode'], int(cm))
        got = R.hook(3, ST)
        held = ld | (0 if cm else fr)
        live = valid and cck == info
        want_show, want_pc = [], list(pcol)
        for k in range(8):
            if held >> k & 1:
                if live and keys[k] == info:
                    want_pc[k] = stw[k]; want_show.append(stw[k])
                else:
                    want_show.append(pcol[k])
            else:
                want_show.append(stw[k])
        if not ON:
            want_show, want_pc = stw, pcol
        shown = [R.v(got + 4 * k) for k in range(8)]
        if shown != want_show or [R.v(CO + CO_COL + 4 * k) for k in range(8)] != want_pc or not R.kept:
            bad.append((t, [hex(x) for x in shown], [hex(x) for x in want_show]))
    check('co_col: 200 random states: a pad holding a cue shows its own colour (the loaded track\'s word while that is its '
          'track and COLCACHE is that track\'s - kept as its colour - else the one it had); every other letter the '
          'loaded track\'s; the loaded track\'s words untouched', not bad, bad[:2])
    R = Rig()
    for k in range(8):
        R.c.poke32(ST + 4 * k, 0x80000000 + k)
    R.hook(3, ST)
    check('co_col never writes get_colours\' words (the markers stage reads them too)',
          [R.v(ST + 4 * k) for k in range(8)] == [0x80000000 + k for k in range(8)])


# ------------------------------------------------------------------ co_touch
def window_state(R, kind):
    if kind == 'switch':
        R.c.poke32(CO + CO_SW, 1); R.key(CO + CO_SWK, KB); R.c.poke32(CO + CO_SWT, BLINK0 - 5)
    elif kind == 'rebuilt':
        R.c.poke32(HC['rebuilt'], 1)
    elif kind == 'extra':
        R.c.poke32(HC['extra'], 1)
    elif kind == 'load':
        R.key(INFO, KC); R.key(CO + CO_LI, KC); R.c.poke32(CO + CO_LIT, BLINK0 - 100)
    elif kind == 'load_late':                          # INFO not the model's for > 720 frames: no window (no cue list came)
        R.key(INFO, KC); R.key(CO + CO_LI, KC); R.c.poke32(CO + CO_LIT, BLINK0 - SW_FRAMES - 1)


bad = []
for mode in ('normal', 'delete', 'call'):
    for what in ('own', 'carried', 'stored', 'carried_stored', 'empty'):
        for win in (None, 'switch', 'rebuilt', 'extra', 'load', 'load_late'):
            R = Rig()
            l = 5
            if what == 'own':
                R.own(l)
            elif what in ('carried', 'carried_stored'):
                R.carried(l, KB, loop=1)
            R.c.wb(HC['mask'], (1 << l) if what in ('own', 'stored', 'carried_stored') else 0)
            if mode != 'normal':
                R.c.poke32(HC['delmode' if mode == 'delete' else 'callmode'], 1)
            window_state(R, win)
            w = win not in (None, 'load_late')
            ws = w or win == 'load_late'                    # INFO is not the model's track (any time)
            got = R.hook(4, l)
            got = got - (1 << 32) if got >> 31 else got
            car = what in ('carried', 'carried_stored')          # (co_touch is the same code with carry off: VAR_FOREIGN stays 0 there)
            # the MK2 dispatch (FUN_094923da / FUN_0949233e by type) with the settled-track rule
            if mode == 'delete':
                want = (0 if car else (0 if ws else -1) if what == 'own' else -1)
            elif mode == 'call':
                want = -1 if what == 'own' else (0 if ws else 1) if what in ('stored', 'carried_stored') else 0
            else:
                want = 1 if car else -1 if what == 'own' else (0 if w else -1)
            ok = got == want and R.kept
            fr, ld = R.v(HC['foreign']), R.v(HC['loaded'])
            if mode == 'delete' and car and not w:
                ok = ok and not fr >> l & 1 and R.v(O8['pad'] + 4 * (l + 1)) == 0 and R.tid(l + 1) == K0
            elif mode == 'delete' and car and w:
                ok = ok and fr >> l & 1 and R.tid(l + 1) == KB
            if mode == 'call' and want == 1:
                ok = ok and not fr >> l & 1 and ld >> l & 1 and R.getkey(CO + CO_KEY + 8 * l) == KA and \
                    R.v(CO + CO_COL + 4 * l) == 0
            if not ok:
                bad.append((mode, what, win, got, want, hex(fr), hex(ld)))
check('co_touch: mode (normal / DELETE / CALL) x pad (own / carried / stored / carried with a stored cue / empty) x the '
      'track settled or not (a switch pending, a cue list the GUI has not taken, a load window, one past its 720 frames): '
      'the MK2 dispatch - carried: pressed / deleted here (pad + deck slot cleared) / in CALL mode empty unless a stored '
      'cue, which takes the pad; own / empty: this stage\'s path; REC / DELETE / CALL only on a settled track; an own '
      'DELETE and the CALL conversion only while INFO is the model\'s track, also past the 720 frames (correctness '
      'review M2)', not bad, bad[:4])


# ------------------------------------------------------------------ co_rec
REC = 0x0c600000
bad = []
for tid, mk, loop in ((KA, KA, 0), (KA, KA, 1), (KB, KA, 1), (K0, KA, 0), (KL, KL, 0), (KL, KA, 0)):
    for l in (0, 4, 7):
        R = Rig(model=mk)
        R.c.poke32(DESC2 + 8, FLAC_TYPE); R.key(DESC2, KA)
        R.slot(l + 1, tid=tid)
        R.c.poke32(REC, (l + 1) << 16 | 4 | loop)
        R.c.poke32(HC['foreign'], 0xff ^ (1 << l) if tid == mk else 0); R.c.poke32(HC['loaded'], 0x81 | 1 << l)
        R.pad(l, col=0x80555555)
        got = R.hook(5, l, REC)
        k = tid if tid != K0 else mk
        own = k == mk
        if not ON:
            ok = got == 1
        else:
            ok = (got == int(own) and R.getkey(CO + CO_KEY + 8 * l) == k and R.v(CO + CO_COL + 4 * l) == 0 and
                  R.v(CO + CO_TYPE + 4 * l) == (FLAC_TYPE if k == KA else 0) and (R.v(CO + CO_PLOOP) >> l & 1) == loop and
                  (R.v(HC['foreign']) >> l & 1) == int(not own) and
                  (own or not R.v(HC['loaded']) >> l & 1))
        if not (ok and R.kept):
            bad.append((tid, mk, l, got))
check('co_rec: the deck slot\'s track id (stamped at the REC request; none -> the model\'s) = the model\'s -> 1 (the model '
      'is booked), else 0 and the pad holds that track\'s cue (carried); key, loop bit, colour 0, type written first',
      not bad, bad[:3])

# ------------------------------------------------------------------ pe_jump: the load guards (every press)
for name, setup in (('the deck\'s load check requested (0x0b6c42c8)', lambda R: R.c.poke32(LCHK, 1)),
                    ('a REC queued (VAR_RECPEND)', lambda R: R.c.poke32(HC['recpend'], 2)),
                    ('a cue list the GUI has not taken (VAR_REBUILT)', lambda R: R.c.poke32(HC['rebuilt'], 1)),
                    ('the auto-load decision pending (VAR_EXTRA)', lambda R: R.c.poke32(HC['extra'], 1)),
                    ('the deck\'s load waits for the engine (0x0b6c4284)', lambda R: R.c.poke32(LDBUSY, 1)),
                    ('INFO is not the model\'s track (a load in progress)', lambda R: window_state(R, 'load')),
                    ('letter 8 (out of range)', None)):
    for kind in ('own', 'carried'):
        R = Rig()
        R.own(2); R.carried(5, KB)
        if setup:
            setup(R)
        p = R.c.peek32(O8['pad'] + 12), R.c.peek32(O8['pad'] + 24)
        v = R.call('pe_jump', 8 if setup is None else (2 if kind == 'own' else 5))
        check('pe_jump, %s, %s pad: dropped (-1), nothing changed' % (name, kind), v == M32 and not R.tid_writes and
              R.v(CO + CO_SW) == 0 and (R.c.peek32(O8['pad'] + 12), R.c.peek32(O8['pad'] + 24)) == p and
              R.v(HC['foreign']) == 1 << 5 and R.kept, v)
MEMCPY, GET_MPF, SND, SET_FLG = 0x08e1d2e0, 0x08e02ff8, 0x08e0136c, 0x08e009ac


def poststubs(R):
    """the mailbox send / pool / copy stubbed: a command posted from pe_jump's path would show up here (none may)"""
    posts = []
    R.c.stubs[SND] = lambda cc: posts.append((cc.peek32(cc.r[5] + 8), cc.peek32(cc.r[5] + 0x24) & 0xff))
    R.c.stubs[GET_MPF] = lambda cc: (cc.poke32(cc.r[5], 0x0d000000), cc.r.__setitem__(0, 0))
    R.c.stubs[MEMCPY] = lambda cc: [cc.wb(cc.r[4] + i, cc.rb(cc.r[5] + i)) for i in range(cc.r[6])]
    R.c.stubs[SET_FLG] = lambda cc: cc.r.__setitem__(0, 0)
    return posts


# A registration is for the model's track only, whatever the time: INFO not the model's
# for more than 720 frames (no cue list came) -> an own pad that is not registered for INFO is dropped, nothing requested
# (no CALL request either - CREQ stays 0), nothing stamped
for reg, tid, name in ((0, K0, 'never registered'), (1, KB, 'holding another track (REG set)')):
    R = Rig(info=KC, model=KA)
    window_state(R, 'load_late')
    posts = poststubs(R)
    R.c.wb(HC['mask'], 1 << 2); R.c.poke32(HC['loaded'], 1 << 2); R.pad(2, key=KA)
    R.slot(3, pad=0 if not reg else 1, tid=tid, reg=reg, mra=(tid if reg else K0), mstate=2 if reg else 0)
    v = R.call('pe_jump', 2)
    check('pe_jump, INFO not the model\'s track past the 720 frames, own C, its slot %s: dropped (-1), no CALL request, no '
          'post, no track id stamp, pad state and REG unchanged' % name, v == M32 and not posts and not R.tid_writes and
          R.v(P8 + O_CREQ) == 0 and R.v(O8['pad'] + 12) == (0 if not reg else 1) and (R.v(P8 + O_REG) >> 2 & 1) == reg and
          R.kept, (v, posts, R.tid_writes))
# an own C over a slot holding another track (pad 1 / 2, its track id Disco, REG set): a CALL - the
# request for the deck task (CREQ bit 2, CKEY = INFO, CRT = BLINK), -1; no post, no track id stamp, the deck slot, REG and
# press_pump's words (CO_PK / CO_PKF) untouched; the deck registering its own cues (o8_anypend8) does not drop it (the
# request queues behind them, as the MK2's queue add does)
for pad0, anyp in ((1, 0), (2, 0), (0, 0), (1, 1)):
    R = Rig()
    posts = poststubs(R)
    R.anypend = anyp
    R.c.wb(HC['mask'], 1 << 2); R.c.poke32(HC['loaded'], 1 << 2); R.pad(2, key=KA)
    R.slot(3, pad=pad0, tid=KB, reg=1, mra=KB)
    R.key(CO + CO_PK, KC); R.c.poke32(CO + CO_PKF, 1)
    R.c.poke32(HC['blink'], 6100)
    v = R.call('pe_jump', 2)
    check('pe_jump, own C over a slot holding another track (pad state %d%s): a CALL request (CREQ bit 2, CKEY = INFO, '
          'CRT = BLINK), -1; no post, no stamp, slot / REG / CO_PK / CO_PKF untouched' % (
              pad0, ', the deck registering its own cues' if anyp else ''),
          v == M32 and not posts and not R.tid_writes and R.v(P8 + O_CREQ) == 1 << 2 and
          R.getkey(P8 + O_CKEY) == KA and R.v(P8 + O_CRT) == 6100 and R.v(O8['pad'] + 12) == pad0 and
          R.tid(3) == KB and R.v(P8 + O_REG) >> 2 & 1 and R.getkey(CO + CO_PK) == KC and R.v(CO + CO_PKF) == 1 and
          R.kept, (v, posts, hex(R.v(P8 + O_CREQ))))
# A CALL while press_pump still holds a press: a carried pad's
# (VAR_PRESSPEND, CO_PKF 1: o8_keyon will open a switch to its track; the CALL's 0x4b4 would rewrite INFO while the engine
# switches) -> dropped (-1, counted CO_NDROP), no request; an own pad's pending press (CO_PKF 0) or none -> the CALL
for name, ppend, pkf, req in (('a carried pad\'s press pending', 1, 1, False), ('an own pad\'s press pending', 1, 0, True),
                              ('no press pending, CO_PKF 1 left from the last', 0, 1, True)):
    R = Rig()
    posts = poststubs(R)
    R.c.wb(HC['mask'], 1 << 2); R.c.poke32(HC['loaded'], 1 << 2); R.pad(2, key=KA)
    R.slot(3, pad=0, tid=K0, reg=0)
    R.c.poke32(HS['VAR_PRESSPEND'], ppend); R.c.poke32(CO + CO_PKF, pkf)
    nd0 = R.v(CO + CO_NDROP)
    v = R.call('pe_jump', 2)
    check('pe_jump, own C not held, %s: %s' % (name, 'a CALL request (CREQ bit 2)' if req else
                                              'dropped (-1, counted), no CALL request'),
          v == M32 and not posts and R.v(P8 + O_CREQ) == (1 << 2 if req else 0) and
          R.v(CO + CO_NDROP) == nd0 + (0 if req else 1) and R.v(HS['VAR_PRESSPEND']) == ppend and
          R.v(CO + CO_PKF) == pkf and R.kept, (v, hex(R.v(P8 + O_CREQ)), R.v(CO + CO_NDROP)))
# a second press of C while its CALL is in flight (requested; registered with its press still due; being registered):
# -1, nothing written
for name, setup in (('requested', lambda R: R.inflight(2)), ('registered, its press due', lambda R: (
        R.inflight(2, cpend=True), R.slot(3, pad=1, tid=KA))), ('being registered (pad 5)', lambda R: R.slot(3, pad=5)),
        # the deck's reply came (pad 1, id = INFO) but o8_callstep has not checked its track id yet (CFLY bit):
        # a press now could jump to another track's cue (the reply after a load) -> waits like the MK2's type-3 slot
        ('registered, its end not yet seen by the deck task (CFLY)', lambda R: (R.inflight(2, fly=True),
                                                                                R.slot(3, pad=1, tid=KA)))):
    R = Rig()
    posts = poststubs(R)
    R.c.wb(HC['mask'], 1 << 2); R.c.poke32(HC['loaded'], 1 << 2); R.pad(2, key=KA)
    R.slot(3, pad=0, tid=KB, reg=1, mra=KB)
    setup(R)
    p0 = [R.v(P8 + o) for o in range(0, 128, 4)]
    pad0 = R.v(O8['pad'] + 12)
    v = R.call('pe_jump', 2)
    check('pe_jump, own C again while its CALL is %s: -1, nothing written' % name,
          v == M32 and not posts and not R.tid_writes and [R.v(P8 + o) for o in range(0, 128, 4)] == p0 and
          R.v(O8['pad'] + 12) == pad0 and R.kept, (v, hex(R.v(P8 + O_CREQ))))

# DELETE of an own pad whose CALL is in flight (requested, its press due, or its deck slot being
# registered: the MK2's slot type 3, on which FUN_094923da's DELETE does nothing): co_touch -> 0, nothing; afterwards
# (registered, nothing in flight) the own DELETE goes to hc4 as before (-1)
for name, setup, want in (('requested (CREQ)', lambda R: R.inflight(2), 0),
                          ('its press due (CPEND)', lambda R: (R.inflight(2, cpend=True), R.slot(3, pad=1)), 0),
                          ('being registered (pad 5)', lambda R: R.slot(3, pad=5), 0),
                          ('being registered (pad 6)', lambda R: R.slot(3, pad=6), 0),
                          ('another pad\'s CALL in flight', lambda R: (R.inflight(1), R.inflight(4, cpend=True)), M32),
                          ('its end not yet seen (CFLY)', lambda R: (R.inflight(2, fly=True), R.slot(3, pad=1)), 0),
                          ('another pad\'s end not yet seen (CFLY)', lambda R: R.inflight(4, fly=True), M32),
                          ('nothing in flight', lambda R: None, M32)):
    R = Rig()
    R.own(2, KA)
    R.c.poke32(HC['delmode'], 1)
    setup(R)
    p0 = [R.v(P8 + o) for o in range(0, 128, 4)]
    r = R.hook(4, 2)
    check('co_touch DELETE of own C, its CALL %s: %s' % (name, 'nothing (0)' if want == 0 else 'hc4 deletes it (-1)'),
          r == want and [R.v(P8 + o) for o in range(0, 128, 4)] == p0 and R.kept, r)

# ------------------------------------------------------------------ pe_jump: a carried pad
for loop in (0, 1):
    for st0 in (1, 2):
        R = Rig()
        R.carried(4, KB, loop=loop)
        R.slot(5, pad=st0)
        R.c.poke32(HC['blink'], 6000)
        tid0 = bytes(R.c.rb(O8['tid'] + 40 + i) for i in range(8))
        v = R.call('pe_jump', 4)
        ok = (v == 4 and not R.tid_writes and bytes(R.c.rb(O8['tid'] + 40 + i) for i in range(8)) == tid0 and
              R.v(O8['pad'] + 20) == 1 + loop and R.v(CO + CO_SW) == 0 and R.getkey(CO + CO_SWK) == KB and
              R.v(CO + CO_PKF) == 1 and R.getkey(CO + CO_PK) == KA and R.v(P8 + O_CREQ) == 0 and R.v(P8 + O_CPEND) == 0
              and R.v(HC['foreign']) == 1 << 4 and R.v(CO + CO_NSW) == 0 and R.kept)
        # the press goes out (press_pump -> o8_keyon): the switch window opens then
        R.c.poke32(HC['blink'], 6007)
        R.c.r[0] = v
        R.c.call(L['o8_keyon'], (), max_steps=400)
        ok = ok and R.v(O8['k8keys']) == 1 << 5 and R.v(CO + CO_SW) == 1 and R.v(CO + CO_SWT) == 6007 and \
            R.v(CO + CO_NSW) == 1
        check('pe_jump, carried E (Disco%s, deck state %d): the plain press (the cue, no pair, no track id stamp), deck '
              'slot = %d, its track and INFO\'s key kept for o8_keyon; the switch window opens when o8_keyon sends it' % (
                  ' loop' if loop else '', st0, 1 + loop), ok, (v, R.v(O8['pad'] + 20), R.v(CO + CO_SW)))
for name, setup, drops in (
        ('its REG bit gone', lambda R: R.slot(5, reg=0), True),
        ('its deck pad state 0 (the deck cleared it)', lambda R: R.slot(5, pad=0), True),
        ('its deck pad state 5 (being registered)', lambda R: R.slot(5, pad=5), True),
        ('its deck slot holds another track', lambda R: R.slot(5, tid=KC), True),
        ('its deck slot cleared (track id 0)', lambda R: R.slot(5, tid=K0), True),
        ('a CALL of ours requested for it (CREQ)', lambda R: R.inflight(4), False),
        ('a CALL of ours requested for another pad (CREQ)', lambda R: R.inflight(1), False),
        ('a CALL\'s press due (CPEND, another pad)', lambda R: R.inflight(2, cpend=True), False),
        ('a CALL\'s end not yet seen (CFLY, another pad: its 0x4b4 may still rewrite INFO)', lambda R: R.inflight(2, fly=True), False),
        ('the deck registering', lambda R: setattr(R, 'anypend', 1), False),
        ('REC mode', lambda R: R.c.poke32(KREC, 1), False),
        ('its loop state 3', lambda R: R.slot(5, loop=3), False),
        ('its loop state 4', lambda R: R.slot(5, loop=4), False),
        ('the engine slot invalid (-1)', lambda R: R.slot(5, mra=KB, mstate=M32), False),
        ('the engine slot holds another cue', lambda R: R.slot(5, mra=KC), False)):
    R = Rig()
    R.carried(4, KB)
    setup(R)
    pad0 = R.v(O8['pad'] + 20)
    v = R.call('pe_jump', 4)
    fr = R.v(HC['foreign'])
    check('pe_jump, carried E, %s: -1, %s' % (name, 'the pad empties (VAR_FOREIGN bit cleared)' if drops else
                                                  'the pad stays (the MK2 does nothing)'),
          v == M32 and R.v(CO + CO_SW) == 0 and not R.tid_writes and (fr >> 4 & 1) == int(not drops) and
          R.v(O8['pad'] + 20) == pad0 and R.kept, (v, hex(fr)))
# the switch window (opened when a carried pad's press goes out)
def fire(R, cue):
    R.c.r[0] = cue
    R.c.call(L['o8_keyon'], (), max_steps=400)
    return R.v(O8['k8keys'])


R = Rig()
R.carried(4, KB); R.carried(1, KB); R.carried(6, KC); R.own(2)
v0 = R.call('pe_jump', 4)
sw0 = R.v(CO + CO_SW)
fire(R, 4)
v2 = R.call('pe_jump', 1)
v3 = R.call('pe_jump', 6)
v4 = R.call('pe_jump', 2)
check('switch pending (Disco, its press sent): another Disco pad = a plain re-press (MK2-legal), a third track\'s pad and an '
      'own pad wait (-1); no window before the send', (v0, sw0, v2, v3, v4) == (4, 0, 1, M32, M32) and
      R.v(HC['foreign']) == 0x52, (v0, sw0, v2, v3, v4))
R.key(INFO, KB)
v5 = R.call('pe_jump', 2)
v6 = R.call('pe_jump', 6)
v7 = R.call('pe_jump', 4)
check('the deck followed (INFO = Disco, desc2 Bermuda): the switch window ends, the load window starts (the model is still '
      'Bermuda): own C and the third track\'s G wait, carried Disco E (the playing track) is pressed (faithfulness review '
      'S1)', (v5, v6, v7) == (M32, M32, 4) and R.v(CO + CO_SW) == 0 and not R.tid_writes, (v5, v6, v7))
for lk, want in ((KB, M32), (None, 4)):
    R = Rig()
    R.carried(4, KB)
    R.key(INFO, KB); R.key(DESC2, KB); R.key(CO + CO_LI, KB); R.c.poke32(CO + CO_LIT, BLINK0 - 5)
    latch(R, lk)
    v = R.call('pe_jump', 4)
    check('INFO = desc2 = Disco, the model still Bermuda, %s: carried Disco E %s' % (
        'a browse load of Disco in progress (the load latch Disco)' if lk else
        'no load latched (a seamless crossing / carried switch back into the browse-loaded Disco, 2026-11-14: was '
        '"waits", the desc2 rule)', 'waits' if lk else 'pressed (the playing track: the MK2 jumps at once)'),
        v == want and R.kept, v)
R = Rig()
R.carried(4, KB); R.own(2)
R.call('pe_jump', 4); fire(R, 4)
R.c.poke32(HC['blink'], BLINK0 + SW_FRAMES)
v = R.call('pe_jump', 2)
check('a switch that never lands: the window ends 720 panel frames after the send', v == 2 and R.v(CO + CO_SW) == 0, v)
# a carried press cancelled by o8_keyon (a browse load landed first) or never sent (press_pump gave up): no window
R = Rig()
R.carried(4, KB); R.own(2)
R.call('pe_jump', 4)
R.key(INFO, KC)
k = fire(R, 4)
R.key(INFO, KA)
v = R.call('pe_jump', 2)
check('a carried press cancelled by o8_keyon (INFO changed to a third track): no switch window, presses go on', k == 0 and
      R.v(CO + CO_SW) == 0 and R.v(CO + CO_NCAN) == 1 and v == 2, (k, R.v(CO + CO_SW), v))
R = Rig()
R.carried(4, KB); R.own(2)
R.call('pe_jump', 4)                                 # never sent (press_pump's 180-frame give-up does not call o8_keyon)
v = R.call('pe_jump', 2)
check('a carried press never sent: no switch window, the next press goes on', R.v(CO + CO_SW) == 0 and v == 2, v)
# the double tap: D then B of the same carried track; the deck follows before B is sent
R = Rig(info=KB, model=KB, desc2=KB)
R.carried(3, KA); R.carried(1, KA, loop=1)
v1 = R.call('pe_jump', 3); fire(R, 3)
v2 = R.call('pe_jump', 1)
R.key(INFO, KA)
R.c.poke32(O8['k8keys'], 0)
k = fire(R, 1)
check('double tap D then B (carried Bermuda) on Disco: both pressed, B sent after the deck followed (INFO = the pad\'s '
      'track) - as the MK2 plays both', (v1, v2) == (3, 1) and k == 1 << 2 and R.v(CO + CO_NCAN) == 0, (v1, v2, hex(k)))

# random states x pe_jump: a press pe_jump lets through
# goes into a slot that holds a cue for it - an own pad: deck pad state 1 / 2 and track id = INFO, no CALL of ours in flight
# for it; a carried pad: REG + track id = engine key = the pad's key, no CALL of ours in flight at all; a CALL request
# (CREQ gains the letter's bit) only for an own pad that is not held, not being registered (5 / 6), not in flight, with
# INFO = the model's track, and CKEY = INFO afterwards; nothing is ever posted or stamped; an own pad's deck slot is never
# written; VAR_FOREIGN & VAR_LOADED stays 0, r8..r14 kept, the stack balanced
rnd2 = random.Random(1307)
bad, npress, ncall, nppblk = [], 0, 0, 0
for t in range(2000):          # the list context turns some presses into CALL requests
    info = rnd2.choice((KA, KB, KC)); model = rnd2.choice((info, info, info, KA, KB))
    R = Rig(info=info, model=model, desc2=rnd2.choice((info, KA)))
    late = rnd2.randrange(3) == 0
    R.key(CO + CO_LI, info if rnd2.randrange(4) else KA)
    R.c.poke32(CO + CO_LIT, BLINK0 - (SW_FRAMES + 5 if late else 3))
    posts = poststubs(R)
    R.anypend = int(rnd2.randrange(6) == 0)
    if rnd2.randrange(8) == 0:
        R.c.poke32(P8 + O_CPEND, rnd2.randrange(1, 9))
    if rnd2.randrange(6) == 0:
        R.c.poke32(P8 + O_CREQ, rnd2.randrange(256))
    if rnd2.randrange(6) == 0:                       # CALLs in flight, their end not yet seen
        R.c.poke32(P8 + O_CFLY, rnd2.randrange(1, 256))
    ppend, pkf = int(rnd2.randrange(5) == 0), rnd2.randrange(2)      # press_pump's pending press, carried?
    R.c.poke32(HS['VAR_PRESSPEND'], ppend); R.c.poke32(CO + CO_PKF, pkf)
    R.key(P8 + O_CKEY, rnd2.choice((info, info, KA, KB)))
    if rnd2.randrange(6) == 0:
        R.c.poke32(CO + CO_SW, 1); R.key(CO + CO_SWK, rnd2.choice((KA, KB, KC)))
        R.c.poke32(CO + CO_SWT, BLINK0 - rnd2.choice((5, 800)))
    if rnd2.randrange(10) == 0:
        R.c.poke32(HC['rebuilt'], 1)
    if rnd2.randrange(10) == 0:
        R.c.poke32(LDBUSY, 1)
    loaded = foreign = 0
    for l in range(8):
        kind = rnd2.choice(('own', 'carried', 'empty', 'empty'))
        k = rnd2.choice((KA, KB, KC))
        if kind == 'own':
            loaded |= 1 << l
        elif kind == 'carried':
            foreign |= 1 << l
        R.pad(l, key=k, loop=rnd2.randrange(2))
        R.slot(l + 1, pad=rnd2.choice((0, 1, 2, 5, 6, 1, 2)), tid=rnd2.choice((k, k, info, K0, KB)),
               reg=rnd2.randrange(2), loop=rnd2.choice((0, 0, 0, 3)), mra=rnd2.choice((k, k, info, K0)),
               mstate=rnd2.choice((2, 2, 0, M32)))
    R.c.poke32(HC['loaded'], loaded); R.c.poke32(HC['foreign'], foreign)
    R.c.wb(HC['mask'], rnd2.randrange(256))
    l = rnd2.randrange(8)
    pre = dict(reg=R.v(P8 + O_REG) >> l & 1, tid=R.tid(l + 1), pk=R.getkey(CO + CO_KEY + 8 * l),
               mra=(R.v(O8['mra'] + 0x68 * (l + 1) + 0x18) & 0xffffff, R.v(O8['mra'] + 0x68 * (l + 1) + 0x1c)),
               pad=R.v(O8['pad'] + 4 * (l + 1)), creq=R.v(P8 + O_CREQ), cpend=R.v(P8 + O_CPEND),
               ckey=R.getkey(P8 + O_CKEY), pads=[R.v(O8['pad'] + 4 * k) for k in range(9)], cfly=R.v(P8 + O_CFLY),
               mst=R.v(O8['mra'] + 0x68 * (l + 1) + 0x14))
    infl = pre['creq'] >> l & 1 or pre['cpend'] == l + 1 or pre['cfly'] >> l & 1
    # held: the deck slot holds this track's cue - pad state 1 / 2, track id = INFO, and (LISTCTX) its
    # engine record INFO's descriptor when the pad's key is INFO's (the rig's records: +0x14 = mstate, +0x00..+0x0c 0)
    held = pre['pad'] in (1, 2) and pre['tid'] == info and ectx_ok(pre['pk'], info, CTX0,
                                                                     (pre['mra'], (pre['mst'], 0, 0, 0, 0)))
    try:
        v = R.call('pe_jump', l)
    except Exception as e:
        bad.append((t, 'exception', str(e))); continue
    if not R.kept or R.v(HC['foreign']) & R.v(HC['loaded']):
        bad.append((t, 'regs / masks')); continue
    if posts or R.tid_writes:
        bad.append((t, 'posted / stamped', posts, R.tid_writes)); continue
    creq = R.v(P8 + O_CREQ)
    if not foreign >> l & 1 and [R.v(O8['pad'] + 4 * k) for k in range(9)] != pre['pads']:
        bad.append((t, 'own press wrote a deck pad state')); continue
    if R.v(P8 + O_CPEND) != pre['cpend'] or R.v(P8 + O_CFLY) != pre['cfly']:
        bad.append((t, 'CPEND / CFLY written')); continue
    if creq != pre['creq']:
        old_kept = pre['creq'] if pre['ckey'] == info else 0
        ok_req = (v == M32 and not foreign >> l & 1 and not infl and pre['pad'] not in (1, 2, 5, 6) or
                  v == M32 and not foreign >> l & 1 and not infl and pre['pad'] in (1, 2) and not held)
        if not (ok_req and model == info and creq == old_kept | 1 << l and R.getkey(P8 + O_CKEY) == info and
                not (ppend and pkf == 1)):
            bad.append((t, 'CALL request not allowed / wrong', l, pre, hex(creq))); continue
        ncall += 1
    elif (v == M32 and ppend and pkf == 1 and not foreign >> l & 1 and not infl and model == info and
          pre['pad'] not in (5, 6) and not held):
        nppblk += 1
    if v == M32:
        continue
    npress += 1
    own_ok = (not foreign >> l & 1 and held and not infl and creq == pre['creq'])
    car_ok = (foreign >> l & 1 and pre['reg'] and pre['tid'] == pre['pk'] == pre['mra'] and not pre['creq'] and
              not pre['cpend'] and not pre['cfly'])
    if not (own_ok or car_ok):
        bad.append((t, 'press into a slot not registered for it', l, info, model, late, pre))
check('pe_jump: 2000 random states (load / switch windows, CALL requests / pending presses, REG / track id / engine key / '
      'deck pad state 0..6): every press (%d) goes into a slot holding a cue for it, every CALL request (%d) is for an own '
      'pad not held, not registering, not in flight, on the model\'s track; nothing posted or stamped, an own pad\'s deck '
      'slot never written; no CALL request while a carried press waits in press_pump (%d states), CFLY never '
      'written, no press of a slot whose CALL\'s end is not yet seen' % (npress, ncall, nppblk),
      not bad and npress > 100 and ncall > 50 and nppblk > 3, bad[:3])

# ------------------------------------------------------------------ a CALL leaves the deck slot to the deck:
# pe_jump only requests - the deck task
# sets 5 / 6 when it starts the registration (o8_callstep, verify_own8) and its reply 1 / 2 (FUN_08d385b4)
for st0 in (0, 1, 2, 3, 4):
    R = Rig()
    posts = poststubs(R)
    R.c.wb(HC['mask'], 0x10); R.c.wb(HC['loopmask'], 0)
    R.own(4, KA)
    R.slot(5, pad=st0, tid=KB, reg=1)
    v = R.call('pe_jump', 4)
    check('CALL over a deck slot in state %d (another track\'s): the request only (CREQ bit 4), its state %d and track id '
          'untouched, nothing posted' % (st0, st0), v == M32 and not posts and R.v(O8['pad'] + 20) == st0 and
          R.tid(5) == KB and R.v(P8 + O_CREQ) == 1 << 4, (posts, R.v(O8['pad'] + 20)))

# ------------------------------------------------------------------ o8_keyon: cancelled after a load / switch
for name, info, want in (('INFO unchanged', KA, True), ('INFO changed (a load / switch came first)', KB, False)):
    R = Rig()
    R.key(CO + CO_PK, KA)
    R.key(INFO, info)
    R.c.poke32(O8['k8keys'], 0x1234)
    R.c.r[0] = 5
    R.call('o8_keyon', 0)
    R.c.r[0] = 5
    R.c.r[4] = 0x44444444
    R.c.call(L['o8_keyon'], (), max_steps=200)
    keys = R.v(O8['k8keys'])
    check('o8_keyon, %s: %s, r4 kept' % (name, 'the key is held' if want else 'cancelled, counted'),
          (keys == 1 << 6) == want and (keys == 0x1234) == (not want) and R.c.r[4] == 0x44444444 and
          (R.v(CO + CO_NCAN) > 0) == (not want), hex(keys))

# A carried pad's press (CO_PKF 1, its track CO_SWK) also goes when INFO is now that
# pad's track; it opens the switch window when it goes out; a cancelled one opens none; an own press opens none
for name, pkf, info, want, win in (('carried, INFO unchanged', 1, KA, True, True),
                                   ('carried, INFO = the pad\'s track (the engine switched meanwhile)', 1, KB, True, True),
                                   ('carried, INFO a third track (a browse load came first)', 1, KC, False, False),
                                   ('own, INFO = the last carried pad\'s track', 0, KB, False, False),
                                   ('own, INFO unchanged', 0, KA, True, False)):
    R = Rig()
    R.key(CO + CO_PK, KA); R.key(CO + CO_SWK, KB); R.c.poke32(CO + CO_PKF, pkf)
    R.key(INFO, info)
    R.c.poke32(HC['blink'], 4321)
    R.c.poke32(O8['k8keys'], 0x1234)
    R.c.r[0] = 5
    R.c.r[4] = 0x44444444
    R.c.call(L['o8_keyon'], (), max_steps=300)
    keys = R.v(O8['k8keys'])
    check('o8_keyon, %s: %s%s, r4 kept' % (name, 'the key is held' if want else 'cancelled, counted',
                                           ', the switch window opens' if win else ', no switch window'),
          (keys == 1 << 6) == want and (keys == 0x1234) == (not want) and R.c.r[4] == 0x44444444 and
          (R.v(CO + CO_NCAN) > 0) == (not want) and R.v(CO + CO_SW) == int(win) and
          (R.v(CO + CO_SWT) == 4321) == win and R.v(CO + CO_NSW) == int(win), (hex(keys), R.v(CO + CO_SW)))

# ------------------------------------------------------------------ ack_wrap / o8_dlfill
# no command of ours exists: every reply reaches the deck's routine (a +0x14 of MARK included),
# the p8 block untouched; o8_dlfill (every cue list built, the cue-list task) does not write the p8 block
# (a CALL's request / press are dropped by the deck task itself when INFO changed: verify_own8)
MSGR = 0x0c500000
for st, mark, cmd in ((0, 1, 23), (0, 1, 22), (2, 1, 23), (2, 1, 22), (0, 0, 23), (2, 0, 23)):
    R = Rig()
    seen = []
    R.c.stubs[L['mirror_sync']] = lambda cc: None
    R.c.stubs[S['ack_resume']] = lambda cc: (seen.append('real'), cc.r.__setitem__(15, (cc.r[15] + 24) & M32))
    R.c.poke32(P8 + O_ST, st); R.c.poke32(P8 + O_PEND, 0x10); R.inflight(3)
    p0 = [R.v(P8 + o) for o in range(0, 512, 4)]
    R.c.poke32(MSGR + 8, cmd); R.c.poke32(MSGR + 20, MARK if mark else 0)
    R.c.call(L['ack_wrap'], (0x0c400000, MSGR), max_steps=4000)
    check('ack_wrap: retired ST %d, %s reply %#x -> the deck\'s routine once, the p8 block untouched' % (
          st, 'a +0x14 MARK' if mark else 'the deck\'s', cmd), seen == ['real'] and
          [R.v(P8 + o) for o in range(0, 512, 4)] == p0, seen)
import sh4emu
R = Rig()
for o in range(0, 128, 4):
    R.c.poke32(P8 + o, 0x1000 + o)
p0 = [R.v(P8 + o) for o in range(0, 512, 4)]
R.c.stubs[0x08d902f8] = stub_find
done = {}
R.c.stubs[HS['HOOK_RESUME']] = lambda cc: done.update(sp=cc.r[15])
sp = 0x0ffe0000
R.c.r[15] = sp
R.c.poke32(sp, KA[0]); R.c.poke32(sp + 4, KA[1])
R.c.pc = L['o8_dlfill']; R.c.pr = 0x0c000000
n = 0
while not done and n < 20000:
    R.c.step(); n += 1
check('o8_dlfill (every cue list built): the p8 block untouched (no batch reset any more: CREQ / CPEND / CKEY / CRT / REG '
      'and the retired words as they were)', done.get('sp') == sp and [R.v(P8 + o) for o in range(0, 512, 4)] == p0)

# ------------------------------------------------------------------ the load latch: its setters and its mark
print('load latch')


def wlog(R):
    """log (phys address, SR.IMASK) of every write"""
    wl = []
    _w = R.c.write

    def wr(a, n, v):
        wl.append((R.c.phys(a), getattr(R.c, 'sr', 0) >> 4 & 15))
        _w(a, n, v)
    R.c.write = wr
    return wl


check('own8.apply: the 0x40f handler\'s load-start pool word %#x -> %s' % (
      LD40F_LIT, 'co_ldhook (carry on)' if ON else 'FUN_08d3a0ec as stock (carry off: no co_ldhook)'),
      u32(LD40F_LIT) == (L['co_ldhook'] if ON else F_LOAD40F) and ('co_ldhook' in L) == bool(ON), hex(u32(LD40F_LIT)))
R = Rig(info=KB)
R.key(INFO, KB, b3=0x33); R.c.wb(INFO + 0x3c, 1)
R.key(CO + CO_AAK, KC); latch(R, KA, 1); R.c.poke32(CO + CO_NLD, 5)
R.c.sr = 0x40000000
wl = wlog(R)
seen = ldhook(R)
if ON:
    um = [hex(a) for a, im in wl if CO + CO_AAK <= a < CO + CO_NLD + 4 and im != 15]
    check('co_ldhook (a browse / LINK load, instant double: the 0x40f handler, deck task, any screen): the latch = INFO '
          '(raw), its cue list not built, CO_AAK ended, counted; then FUN_08d3a0ec with the caller\'s pr and r4..r7, '
          'r8..r14 kept, SR back, every write masked',
          (R.v(CO + CO_LDK), R.v(CO + CO_LDK + 4), R.v(CO + CO_LDS)) == (KB[0] | 0x33 << 24, KB[1], 0) and
          R.getkey(CO + CO_AAK) == K0 and R.v(CO + CO_NLD) == 6 and
          seen == [(sh4emu.RET_SENTINEL, (0x4444, 0x5555, 0x6666, 0x7777))] and R.kept and R.c.sr == 0x40000000 and
          not um and len(wl) == 6 + (1 if 'sync_%08x' % F_LOAD40F in L else 0) and
          R.msync == ([0] if 'sync_%08x' % F_LOAD40F in L else []), (seen, um, len(wl), R.msync))
# o8_dlfill (the cue-list task, every cue list built): the latched track's cue list marks CO_LDS (keq: byte 3 ignored)
for name, lk, key, want in (('the latched track\'s cue list', KB, KB, 1), ('another track\'s', KB, KA, 0),
                            ('the same id, another media byte', KB, (KB[0] ^ 0x100, KB[1]), 0),
                            ('no latch', None, KB, 0), ('no latch, a key 0 list', None, K0, 0)):
    R = Rig()
    latch(R, lk, 0)
    if lk:
        R.c.wb(CO + CO_LDK + 3, 0x77)
    R.c.sr = 0x40000000
    wl = wlog(R)
    built(R, key)
    um = [hex(a) for a, im in wl if a == CO + CO_LDS and im != 15]
    check('o8_dlfill, %s: CO_LDS %d, the latch untouched, SR back%s' % (name, want, ', the mark masked' if want else ''),
          R.v(CO + CO_LDS) == want and R.getkey(CO + CO_LDK) == (lk or K0) and R.c.sr == 0x40000000 and not um,
          (R.v(CO + CO_LDS), um))

# ------------------------------------------------------------------ hc4 + the real hook (the stage's code in this image)
REFRESH, SETGRP, SETIMG, GETNODE = 0x08dc217e, 0x08db5858, 0x08db580a, 0x08db57b4
PSTATE, SCREEN_VAR, REGION_VAR, TRKAUTO = 0x0b6c4264, 0x0e735fbc, 0x0c0e75bc, 0x0b6c4220


def gui(R, rebuilt=0, flag=0, region=0x1e, bank=0):
    c = R.c
    gl = []
    for fn in (REFRESH, HS['paint_bars'] & 0x1fffffff):
        c.stubs[fn] = lambda cc: None
    c.stubs[SETGRP] = lambda cc: gl.append(('grp', cc.r[5], cc.r[6]))
    c.stubs[SETIMG] = lambda cc: gl.append(('img', cc.r[5], cc.r[6]))
    c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
    c.poke32(SCREEN_VAR, 0x0cc00000); c.poke32(REGION_VAR, region); c.poke32(PSTATE, 3)
    c.poke32(HS['VAR_BANK'], bank); c.poke32(HS['VAR_BANKPREV'], bank); c.poke32(HS['VAR_HAVEEXT'], 1)
    c.poke32(HS['VAR_REBUILT'], rebuilt); c.poke32(HS['VAR_EXTRA'], 0); c.wb(TRKAUTO, flag)
    R.call(HS['ui_wrapper'])
    st = [c.peek32(HS['OURSTATE'] + 4 * p) for p in range(3)]
    d = [e[2] for e in gl if e[0] == 'img' and e[1] == HS['ND']]
    return st, d


def load(R, key, mask, loops, flag=0, ms=None):
    """a browse load of track key (PERFORM open): the 0x40f handler (INFO, the flag, its load start through co_ldhook:
    the load latch), desc2, then the stub's result (model, mask, loop bits, MODELKEY) and the GUI's refresh"""
    R.key(INFO, key); R.c.wb(TRKAUTO, flag); ldhook(R)
    R.key(DESC2, key); R.key(HC['modelkey'], key); R.key(CO + CO_LI, key)
    R.c.wb(HC['mask'], mask); R.c.wb(HC['loopmask'], loops)
    for k in range(8):
        R.c.poke32(HC['mstab'] + 4 * k, (ms or [0] * 8)[k])
    return gui(R, rebuilt=1, flag=flag)


# ------------------------------------------------------------------ LIFECYCLE: the MK2
# markers' lower rows (Tweaks stage 14 mk_lowm) while a load is pending.  hc4 decides a load's pads (VAR_LOADED) only in a
# PERFORM refresh (ui_have: CO_LOAD, then CO_AUTO); mk_lowm (the overview / main detail, every screen) asks the hook's
# CO_PEEK (pre8 co_peek) for the decision that refresh WILL take.  Every load decision of this file's scenarios (the gui()
# calls with the stub's flag set) runs mk_lowm first on the same state (VAR_REBUILT set, the auto-load byte, PERFORM not
# refreshed) and compares it with VAR_MASK & VAR_LOADED after the real ui_wrapper; mk_lowm and co_peek write nothing.
# Stage 14's mk_lowm: its label from the s14 syms beside the 8 hot cues stage's (the Combined build's stages folder)
_S14 = os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 's14_markers.bin.syms.json')
S14 = json.load(open(_S14)) if os.path.exists(_S14) else None
LOWM = S14['labels'].get('mk_lowm') if S14 and S14.get('LOWROW') and S14.get('PEND') else None
LIFE = []                                             # (where, mk_lowm before, MASK & LOADED after, writes, regs kept)


def lowm_now(R):
    """stage 14's mk_lowm on R's state as it is -> (r0, writes outside the stack, r8..r14 kept)"""
    n0 = len(R.c.writes)
    v = R.call(LOWM, steps=20000)
    return v, [w for w in R.c.writes[n0:] if not 0x0fe00000 <= w[0] < 0x10000000], R.kept


_gui_real = gui


def gui(R, rebuilt=0, flag=0, region=0x1e, bank=0, where=''):
    if LOWM and rebuilt:
        R.c.poke32(HS['VAR_REBUILT'], 1); R.c.wb(TRKAUTO, flag); R.c.poke32(HS['VAR_HAVEEXT'], 1)
        v, wr, kept = lowm_now(R)
        out = _gui_real(R, rebuilt, flag, region, bank)
        LIFE.append((where or 'gui', v, R.c.rb(HC['mask']) & R.v(HC['loaded']), wr, kept))
        return out
    return _gui_real(R, rebuilt, flag, region, bank)


if LOWM:
    print('lower-row presence on the load path (T5-12f B1 fix): stage 14 mk_lowm %#x -> CO_PEEK (co_peek %s)' % (
        LOWM, hex(L['co_peek']) if 'co_peek' in L else 'absent'))
    S14B = open(os.path.join(os.path.dirname(_S14), 's14_markers.bin'), 'rb').read() if \
        os.path.exists(os.path.join(os.path.dirname(_S14), 's14_markers.bin')) else None
    check('stage 14\'s mk_lowm is this app\'s (its bytes as in s14_markers.bin, its words VAR_REBUILT / VAR_COHOOK / '
          'the auto-load byte 0x0b6c4220)', S14B is not None and S14B[LOWM - B:LOWM - B + 0x100] == IMG[LOWM - B:LOWM - B + 0x100]
          and S14['PEND']['REBUILT'] == HS['VAR_REBUILT'] and S14['PEND']['COHOOK'] == HC['cohook'] and
          S14['PEND']['TRKAUTO'] == TRKAUTO and S14['PEND']['CO_PEEK'] == pre8.CO_PEEK)
    check('co_hook answers CO_PEEK (7): co_peek present', 'co_peek' in L and pre8.PEEK)
    # the boot / main-screen cases, PERFORM never refreshed in between (scenario S0: VAR_MASK 0xff, LOADED 0)
    for flag in (0, 1):
        for carry_on in ((False, True) if ON else (False,)):
            R = Rig(info=KA, model=K0, desc2=KA)
            R.key(INFO, KA); R.c.wb(TRKAUTO, flag); ldhook(R); R.key(DESC2, KA)        # power-up: the boot load of Bermuda
            R.key(HC['modelkey'], KA); R.c.wb(HC['mask'], 0xff); R.c.wb(HC['loopmask'], 0x12)
            R.c.poke32(HS['VAR_REBUILT'], 1); R.c.poke32(HS['VAR_HAVEEXT'], 1)
            if carry_on:
                built(R, KA)
            v, wr, kept = lowm_now(R)
            g1, g2 = R.c.rb(HC['mask']) & R.v(HC['loaded']), R.v(HS['VAR_REBUILT'])
            _gui_real(R, rebuilt=1, flag=flag)
            check('LIFECYCLE boot load of Bermuda (8 cues), AUTO LOAD %s, %s, PERFORM not opened: mk_lowm %#x = the decision '
                  'the first PERFORM refresh takes (%#x), while VAR_LOADED is still %#x; nothing written, the latch kept' % (
                      'on' if flag else 'off', 'its cue list marked built' if carry_on else 'its cue list not marked',
                      v, R.c.rb(HC['mask']) & R.v(HC['loaded']), g1),
                  v == (0xff if flag else 0) == R.c.rb(HC['mask']) & R.v(HC['loaded']) and g1 == 0 and g2 == 1 and not wr
                  and kept, (hex(v), wr))
    if ON:
        # a main-screen load after PERFORM was used for another track: Bermuda's A B D E own (PERFORM open), PERFORM closed,
        # then Disco (A C D) / Bermuda again browse-loaded; the stub runs, no refresh: VAR_LOADED still Bermuda's 0x1b
        for kx, mx, name in ((KB, 0x0d, 'Disco'), (KA, 0x1b, 'Bermuda again')):
            for flag in (0, 1):
                R = Rig()
                load(R, KA, 0x1b, 0x12, flag=1)
                for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
                    R.own(l, KA, loop=lp)
                R.key(INFO, kx); R.c.wb(TRKAUTO, flag); ldhook(R); R.key(DESC2, kx)
                R.key(HC['modelkey'], kx); R.c.wb(HC['mask'], mx); R.c.wb(HC['loopmask'], 0); R.c.poke32(HS['VAR_REBUILT'], 1)
                built(R, kx)
                stale = R.v(HC['loaded'])
                v, wr, kept = lowm_now(R)
                v2, wr2, _ = lowm_now(R)
                _gui_real(R, rebuilt=1, flag=flag)
                want = mx if flag else (0x1b & mx if kx == KA else 0)
                check('LIFECYCLE PERFORM used for Bermuda, then %s loaded on the main screen (AUTO LOAD %s): mk_lowm %#x (want '
                      '%#x: %s) = the refresh\'s %#x, VAR_LOADED meanwhile %#x; twice the same, nothing written' % (
                          name, 'on' if flag else 'off', v, want, 'every cue' if flag else
                          ('the pads holding its own cues' if kx == KA else 'none: the pads hold Bermuda\'s'),
                          R.c.rb(HC['mask']) & R.v(HC['loaded']), stale),
                      v == v2 == want == R.c.rb(HC['mask']) & R.v(HC['loaded']) and stale == 0x1b and not wr and not wr2 and kept,
                      (hex(v), hex(v2), wr))
    # fuzz: random pads / keys / deck slots / latch / flag / mask: mk_lowm (pending) = VAR_MASK & VAR_LOADED after the refresh
    rnd = random.Random(1127)
    KS_ = (KA, KB, KC, KL)
    bad = []
    NF = 400
    for t in range(NF):
        R = Rig(info=rnd.choice(KS_), model=rnd.choice(KS_), desc2=rnd.choice(KS_))
        mk = rnd.choice(KS_)
        R.ctx = rnd.choice(CTXS)                                       # INFO's list context
        R.key(HC['modelkey'], mk); R.key(INFO, rnd.choice((mk, mk, rnd.choice(KS_))))
        mask = rnd.choice((0xff, 0x1b, 0x0d, rnd.randrange(256)))
        R.c.wb(HC['mask'], mask)
        held = rnd.randrange(256)
        fo = rnd.randrange(256) & held if ON else 0
        R.c.poke32(HC['loaded'], held & ~fo & 0xff); R.c.poke32(HC['foreign'], fo)
        for l in range(8):
            R.pad(l, key=rnd.choice((mk, mk, rnd.choice(KS_))), typ=rnd.choice((1, 3, FLAC_TYPE)))
            R.slot(l + 1, pad=rnd.choice((0, 1, 2, 5)), tid=rnd.choice((mk, mk, rnd.choice(KS_), K0)), reg=rnd.randrange(2))
            R.edesc(l + 1, rnd.choice((mk, mk, rnd.choice(KS_), K0)), rnd.choice((R.ctx, R.ctx, rnd.choice(CTXS))))
        lk = rnd.choice((None, mk, mk, rnd.choice(KS_)))
        latch(R, lk, rnd.randrange(2))
        flag = rnd.choice((0, 1, 0x81))
        R.c.poke32(HS['VAR_REBUILT'], 1); R.c.wb(TRKAUTO, flag); R.c.poke32(HS['VAR_HAVEEXT'], 1)
        v, wr, kept = lowm_now(R)
        n0 = len(R.c.writes)
        raw = R.hook(pre8.CO_PEEK, flag - 0x100 if flag & 0x80 else flag, mask)    # the hook itself, unmasked
        wr += [w for w in R.c.writes[n0:] if not 0x0fe00000 <= w[0] < 0x10000000]
        _gui_real(R, rebuilt=1, flag=flag)
        got = R.c.rb(HC['mask']) & R.v(HC['loaded'])
        if v != got or raw != R.v(HC['loaded']) or wr or not kept:
            bad.append((t, hex(v), hex(raw), hex(got), hex(R.v(HC['loaded'])), hex(mask), hex(held), hex(fo), lk, flag, wr[:2]))
    check('LIFECYCLE fuzz (%d random states: pads own / carried, their keys, deck slot states / track ids / REG, the load '
          'latch and CO_LDS, INFO, the auto-load byte, the mask): mk_lowm while pending = VAR_MASK & VAR_LOADED after the '
          'refresh, and co_peek itself (unmasked) = VAR_LOADED after it, nothing written, r8..r14 kept' % NF, not bad, bad[:3])
    # pre8 co_peek itself: no write at all (the hook call, outside mk_lowm)
    R = Rig(); latch(R, KA, 1); R.c.poke32(HC['loaded'], 0x13); R.c.poke32(HC['foreign'], 0x40)
    n0 = len(R.c.writes)
    v = R.hook(pre8.CO_PEEK, 1, 0xff)
    check('co_peek (r5 = 1, r6 = 0xff, the latch = the model\'s): 0xff, nothing written (stack aside), r8..r14 kept',
          v == 0xff and not [w for w in R.c.writes[n0:] if not 0x0fe00000 <= w[0] < 0x10000000] and R.kept, hex(v))


if ON:
    # S1: Bermuda (CALL A, B, D, E: own; B, E loops) -> Disco (stored A, C, D; no loops), AUTO LOAD off
    R = Rig()
    load(R, KA, 0x1b, 0x12)
    for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
        R.own(l, KA, loop=lp)
    st, d = load(R, KB, 0x0d, 0x00)
    check('S1: Bermuda (A B D E own, B E loops) -> Disco (AUTO LOAD off): LOADED 0, carried A B D E, pads A B lit (cue / '
          'loop), C empty, D lit (bank 0)', R.v(HC['loaded']) == 0 and R.v(HC['foreign']) == 0x1b and st == [3, 1, 0] and
          d == [HS['PADIMG'] and struct.unpack_from('<H', IMG, HS['PADIMG'] + 2 * (3 * 6 + 3) - B)[0]], (st, d))
    st1, d1 = gui(R, bank=1)
    e_img = struct.unpack_from('<H', IMG, HS['PADIMG'] + 2 * (7 * 6 + 0) - B)[0]
    check('S10: BANK E-H shows the carried E (a loop: state 1) and F G empty', st1 == [1, 0, 0], st1)
    # S5: CALL mode on Disco: A and D (stored on Disco too) are callable, B (no stored B on Disco) looks empty
    R.c.poke32(HC['callmode'], 1)
    st, d = gui(R)
    check('S5: CALL mode on Disco over carried pads: A (Disco has A) callable (lit), B (Disco has none) empty, C callable, '
          'D callable', st == [3, 0, 3] and d == [struct.unpack_from('<H', IMG, HS['PADIMG'] + 2 * (3 * 6 + 3) - B)[0]],
          (st, d))
    # touch CALL A: the pad changes owner, then the press registers Disco's A (the on-demand path)
    TW = HS['touch_wrapper']
    c = R.c
    c.stubs[struct.unpack_from('<I', IMG, HS['tw_origfn'] - B)[0] & 0x1fffffff] = lambda cc: None
    c.poke32(0x0ba371d4, 7); c.poke32(REGION_VAR, 0x1e)
    for v_ in ('VAR_RECLET', 'VAR_RECPEND', 'VAR_PRESSPEND', 'VAR_DCDIS'):
        c.poke32(HS[v_], 0)
    posts = []
    c.stubs[0x08e0136c] = lambda cc: posts.append(cc.peek32(cc.r[5] + 8))
    c.stubs[0x08e02ff8] = lambda cc: (cc.poke32(cc.r[5], 0x0d000000), cc.r.__setitem__(0, 0))
    c.stubs[0x08e1d2e0] = lambda cc: [cc.wb(cc.r[4] + i, cc.rb(cc.r[5] + i)) for i in range(cc.r[6])]
    c.stubs[0x08e009ac] = lambda cc: cc.r.__setitem__(0, 0)
    c.poke32(REGION_VAR, 0x1e)                       # (the previous touch released)
    R.call(TW, 1, 156, 264, 0)
    # the press is a CALL request for the deck task (CREQ bit 0, CKEY Disco), no press queued
    # (pe_jump -1): the deck registers slot 1 through its own queue and presses it then (o8_callstep, verify_own8)
    check('S5: CALL A over carried A: Disco\'s A takes the pad (LOADED A, not carried, key Disco), the CALL request goes '
          'to the deck task (CREQ bit 0, CKEY Disco), nothing posted, no press queued now', R.v(HC['loaded']) == 1 and
          R.v(HC['foreign']) == 0x1a and R.getkey(CO + CO_KEY) == KB and not posts and R.v(HS['VAR_PRESSPEND']) == 0 and
          R.v(P8 + O_CREQ) == 1 and R.getkey(P8 + O_CKEY) == KB, (
              hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts, hex(R.v(P8 + O_CREQ))))
    c.poke32(HC['callmode'], 0)
    # the deck task registers it and presses it (o8_callstep + the stock chain; stand-in here: the state it leaves -
    # no request / press due, deck slot 1 a cue of Disco)
    c.poke32(P8 + O_CREQ, 0); c.poke32(P8 + O_CPEND, 0); R.slot(1, pad=1, tid=KB, reg=1, mra=KB)
    # S2: press carried D (Bermuda) while Disco plays: the plain press, nothing posted
    posts.clear(); c.poke32(HS['VAR_PRESSPEND'], 0)
    nt = len(R.tid_writes)
    c.poke32(REGION_VAR, 0x1e)                       # (the previous touch released)
    R.call(TW, 1, 409, 264, 0)
    check('S2: press carried D: the press queued for slot D (o8_keyon), nothing posted, no track id stamped, its track '
          '(Bermuda) kept for the switch window', R.v(HS['VAR_PRESSPEND']) == 1 and R.c.rb(HS['VAR_PRESSSLOT']) == 3 and
          not posts and len(R.tid_writes) == nt and R.v(CO + CO_SW) == 0 and R.getkey(CO + CO_SWK) == KA and
          R.v(CO + CO_PKF) == 1, posts)
    # the next panel frame: press_pump sends it (the engine not busy) -> o8_keyon: the key, the switch window opens
    c.poke32(0x0b310424, 0)
    R.call(TW, 0, 0, 0, 0)
    check('S2: the next frame sends it (press_pump -> o8_keyon): slot D\'s key, the switch window open for Bermuda',
          R.v(HS['VAR_PRESSPEND']) == 0 and R.v(O8['k8keys']) == 1 << 4 and R.v(CO + CO_SW) == 1 and
          R.getkey(CO + CO_SWK) == KA, (R.v(HS['VAR_PRESSPEND']), hex(R.v(O8['k8keys'])), R.v(CO + CO_SW)))
    # the engine switched: the deck follows (INFO = Bermuda), the stub builds Bermuda's list
    R.key(INFO, KA)
    st, d = load(R, KA, 0x1b, 0x12)
    st_, _ = gui(R)
    check('S2: after the switch (Bermuda\'s cue list): B D E own again (LOADED), Disco\'s A carried, the window closed',
          R.v(HC['loaded']) == 0x1a and R.v(HC['foreign']) == 0x01 and R.v(CO + CO_SW) == 0,
          (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign']))))
    # S6: DELETE of carried A (Disco's): the pad empties, its deck slot cleared, nothing posted (no 0x7d7)
    c.poke32(HC['delmode'], 1); posts.clear()
    dposts = []
    c.stubs[0x08d31618] = lambda cc: dposts.append(cc.peek32(cc.r[4] + 8))
    c.poke32(REGION_VAR, 0x1e)                       # (the previous touch released)
    R.call(TW, 1, 156, 264, 0)
    check('S6: DELETE of the carried A: the pad empties, deck slot 1 cleared (state 0, track id 0), no 0x7d7, the model '
          'untouched', R.v(HC['foreign']) == 0 and R.v(O8['pad'] + 4) == 0 and R.tid(1) == K0 and not dposts and
          not posts and R.c.rb(HC['mask']) == 0x1b, (hex(R.v(HC['foreign'])), dposts))
    c.poke32(HC['delmode'], 0)
    # S7: the same track again (Bermuda): every pad stays, nothing registered
    st, d = load(R, KA, 0x1b, 0x12)
    check('S7: Bermuda loaded again: B D E stay own, nothing carried, nothing posted', R.v(HC['loaded']) == 0x1a and
          R.v(HC['foreign']) == 0 and not posts)
    # S9: REC on a carried pad presses it (no record); after DELETE the REC records
    R.carried(6, KC)
    c.poke32(HS['VAR_PRESSPEND'], 0)
    c.poke32(HS['VAR_BANK'], 1)
    c.poke32(REGION_VAR, 0x1e)                       # (the previous touch released)
    R.call(TW, 1, 325, 264, 0)
    check('S9: a touch on carried G (normal mode, the REC case of an empty pad): the press, no record queued',
          R.v(HS['VAR_PRESSPEND']) == 1 and R.v(HS['VAR_RECPEND']) == 0)
    c.poke32(HS['VAR_BANK'], 0)
    # S8: AUTO LOAD on (Club Lonely, stored A only): carried pads go, A on its pad
    R.carried(2, KB)
    st, d = load(R, KC, 0x01, 0x00, flag=1)
    check('S8: AUTO LOAD on (Club Lonely, only A stored): nothing carried, only A on its pad', R.v(HC['foreign']) == 0 and
          R.v(HC['loaded']) == 0x01 and R.getkey(CO + CO_KEY) == KC and st == [3, 0, 0], (st, hex(R.v(HC['loaded']))))
    # REC on Club (the model's track) and REC whose record lands after a switch to Bermuda
    MSG = 0x0c480000
    for l, tid, own_ in ((5, KC, True), (6, KA, False)):
        R.slot(l + 1, tid=tid)
        c.poke32(MSG + 0x70, (l + 1) << 16 | 4); c.poke32(MSG + 0x74, 4242 + l)
        c.stubs[HS['REC_NEXT'] & 0x1fffffff] = lambda cc: None
        R.call(HS['rec_send'], 0x32, MSG)
        check('rec_send of %s\'s record on %s: %s' % ('Club' if own_ else 'Bermuda', 'F' if l == 5 else 'G',
              'the model\'s cue (MSTAB, mask, LOADED)' if own_ else 'a carried pad (the model untouched)'),
              ((R.v(HC['mstab'] + 4 * l) == 4242 + l and c.rb(HC['mask']) >> l & 1 and R.v(HC['loaded']) >> l & 1) if own_
               else (R.v(HC['mstab'] + 4 * l) != 4242 + l and not c.rb(HC['mask']) >> l & 1 and
                     R.v(HC['foreign']) >> l & 1 and R.getkey(CO + CO_KEY + 8 * l) == KA)))
    # S15: power-up (the CO block and the hc4 words zero): nothing carried at the first load
    R = Rig()
    R.c.poke32(HC['loaded'], 0); R.c.poke32(HC['foreign'], 0)
    load(R, KA, 0xff, 0)
    check('S15: power-up, first load: nothing held, nothing carried', R.v(HC['loaded']) == 0 and R.v(HC['foreign']) == 0)
    # a load keeps a pad own only for a letter the new model holds (LOADED inside VAR_MASK),
    # and only while its deck slot holds that track's cue: eject / reload of the same track with the deck's slots cleared
    R = Rig()
    load(R, KA, 0x1b, 0x12)
    for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
        R.own(l, KA, loop=lp)
    R.slot(2, pad=0, tid=K0)                         # the deck cleared slot B (eject / the 0x58 path)
    st, d = load(R, KA, 0x01, 0x00)                  # Bermuda again, only A in its list now
    check('a load of the same track: A own (in the model, slot intact), B empty (its deck slot cleared), D E kept as '
          'pads of their own (not in the model: no registration from MSTAB; pressed while their slots hold them)',
          R.v(HC['loaded']) == 0x01 and R.v(HC['foreign']) == 0x18 and not R.c.rb(HC['mask']) & 0x18,
          (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign']))))
    v = R.call('pe_jump', 3)
    check('... D (Bermuda, not in the list) pressed as a carried pad: the plain press, no pair, no track id',
          v == 3 and not R.tid_writes, v)
    # own DELETE while INFO is not the model's track past the 720 frames: refused (del_cue
    # would build its 0x7d7 from INFO = another track's key and MSTAB)
    R = Rig(info=KC, model=KA)
    window_state(R, 'load_late')
    c = R.c
    c.poke32(PSTATE, 3); c.poke32(0x0ba371d4, 7); c.poke32(REGION_VAR, 0x1e)
    for v_ in ('VAR_RECLET', 'VAR_RECPEND', 'VAR_PRESSPEND', 'VAR_DCDIS', 'VAR_BANK'):
        c.poke32(HS[v_], 0)
    c.stubs[struct.unpack_from('<I', IMG, HS['tw_origfn'] - B)[0] & 0x1fffffff] = lambda cc: None
    c.wb(HC['mask'], 1); c.poke32(HC['mstab'], 338)
    R.own(0, KA)
    c.poke32(HC['delmode'], 1)
    msgs = []
    c.stubs[0x08d31618] = lambda cc: msgs.append(cc.peek32(cc.r[4] + 8))
    c.stubs[0x08e1d954] = lambda cc: [cc.wb(cc.r[4] + i, cc.r[5]) for i in range(cc.r[6])]
    R.call(HS['touch_wrapper'], 1, 156, 264, 0)
    check('own DELETE of A (Bermuda\'s) while INFO = Club past the 720 frames: no 0x7d7, the pad kept', not msgs and
          R.v(HC['loaded']) & 1, msgs)
    R.key(INFO, KA); R.key(CO + CO_LI, KA)           # the model's track again: the DELETE goes out
    c.poke32(REGION_VAR, 0x1e)
    R.call(HS['touch_wrapper'], 1, 156, 264, 0)
    check('... the same DELETE with INFO = the model\'s track: the 0x7d7 goes out', 0x7d7 in msgs, msgs)
else:
    R = Rig()
    load(R, KA, 0x1b, 0x12)
    R.own(0); R.own(4, loop=1)
    load(R, KB, 0x0d, 0)
    check('carry off: a load empties the pads (LOADED 0), nothing carried', R.v(HC['loaded']) == 0 and
          R.v(HC['foreign']) == 0)

# ------------------------------------------------------------------ CONTINUE auto-advance
# the engine loads the list's next track itself (MidManager state 2) and reports it at phase 10; the deck follows with its
# own load chain (0x0b6c428c 1 -> 2 -> 3 -> 0) and builds INFO from that report, without a browse load (desc2 unchanged)
from pre8 import CO_AAK, AALOAD
print('CONTINUE auto-advance')
# D1: every press is dropped while the deck's auto-advance load chain runs (1..3); 0 / 4 (resting states) as before
for v428 in (0, 1, 2, 3, 4, 5, M32):
    drop = 1 <= v428 <= 3
    for kind in ('own', 'carried'):
        R = Rig()
        R.own(2); R.carried(5, KB)
        R.c.poke32(AALOAD, v428)
        p = R.c.peek32(O8['pad'] + 12), R.c.peek32(O8['pad'] + 24)
        lt = 2 if kind == 'own' else 5
        v = R.call('pe_jump', lt)
        if drop:
            ok = (v == M32 and R.v(CO + CO_NDROP) == 1 and not R.tid_writes and R.v(CO + CO_SW) == 0 and
                  (R.c.peek32(O8['pad'] + 12), R.c.peek32(O8['pad'] + 24)) == p and R.v(HC['foreign']) == 1 << 5)
        else:
            ok = v == lt and R.v(CO + CO_NDROP) == 0
        check('pe_jump, the deck\'s auto-advance load word 0x0b6c428c = %d, %s pad: %s' % (
            v428 if v428 != M32 else -1, kind, 'dropped (-1, counted), nothing changed' if drop else 'pressed as before'),
            ok and R.kept, v)
# D2: ack_wrap notes the key of the engine's phase-10 report (cmd 0, +0x2c 0, +0x30 10: +0x38 key word, +0x28 id) in
# CO_AAK, nothing else does; the report goes on to the deck's routine either way
for cmd, f2c, ph, mark, want in ((0, 0, 10, 0, True), (0, 0, 10, 1, True), (0, 0, 0x30, 1, False), (0, 1, 10, 0, False),
                                 (0x17, 0, 10, 0, False), (1, 0, 10, 0, False), (0x16, 0, 10, 1, False)):
    R = Rig()
    seen = []
    R.c.stubs[L['mirror_sync']] = lambda cc: None
    R.c.stubs[S['ack_resume']] = lambda cc: (seen.append('real'), cc.r.__setitem__(15, (cc.r[15] + 24) & M32))
    R.c.poke32(CO + CO_AAK, 0x11111111); R.c.poke32(CO + CO_AAK + 4, 0x22222222)
    R.c.poke32(CO + CO_LDK, 0x33333333); R.c.poke32(CO + CO_LDK + 4, 0x44444444); R.c.poke32(CO + CO_LDS, 1)
    R.c.poke32(CO + CO_NLD, 9)
    R.c.sr = 0x40000000
    wl = wlog(R)
    for o in range(0, 0x70, 4):
        R.c.poke32(MSGR + o, 0)
    R.c.poke32(MSGR + 8, cmd); R.c.poke32(MSGR + 20, MARK if mark else 0); R.c.poke32(MSGR + 0x2c, f2c)
    R.c.poke32(MSGR + 0x30, ph); R.c.poke32(MSGR + 0x38, KB[0] | 0x5a << 24); R.c.poke32(MSGR + 0x28, KB[1])
    R.c.call(L['ack_wrap'], (0x0c400000, MSGR), max_steps=4000)
    aak = (R.v(CO + CO_AAK), R.v(CO + CO_AAK + 4))
    lk = (R.v(CO + CO_LDK), R.v(CO + CO_LDK + 4), R.v(CO + CO_LDS), R.v(CO + CO_NLD))
    lset = want and ON
    um = [hex(a) for a, im in wl if CO + CO_AAK <= a < CO + CO_NLD + 4 and im != 15] if ON else []
    check('ack_wrap, cmd %#x +0x2c %d +0x30 %#x%s: %s%s' % (cmd, f2c, ph, ' (+0x14 MARK)' if mark else '',
          'CO_AAK = the reported key (+0x38, +0x28)' if want else 'CO_AAK unchanged',
          ', the load latch too (its cue list not built, counted; masked, SR back)' if lset else ', the latch unchanged'),
          aak == ((KB[0] | 0x5a << 24, KB[1]) if want else (0x11111111, 0x22222222)) and
          lk == ((KB[0] | 0x5a << 24, KB[1], 0, 10) if lset else (0x33333333, 0x44444444, 1, 9)) and not um and
          R.c.sr == 0x40000000 and seen == ['real'],                 # every reply goes on, MARK or not
          (hex(aak[0]), hex(aak[1]), [hex(x) for x in lk], um, seen))


def aa_rig(info=KB, model=KB, desc2=KA, aak=KB, t_info=0xb, t_d2=0xc, ldk=None):
    """the deck after an auto-advance to `info` (INFO, the model), the last browse load `desc2`, CO_AAK `aak`, the load
    latch `ldk` (its cue list built)"""
    R = Rig(info=info, model=model, desc2=desc2)
    if aak is not None:
        R.key(CO + CO_AAK, aak)
    latch(R, ldk, 1 if ldk else 0)
    R.c.poke32(INFO + 8, t_info); R.c.poke32(DESC2 + 8, t_d2)
    return R


if ON:
    # co_auto (HOT CUE AUTO LOAD on): after the auto-advance (the latch = INFO = CO_AAK, desc2 the last browse load) = a
    # load, the model's cues on the pads with INFO's file type (co_d2); no latch -> no auto whatever CO_AAK
    # (a crossing back into the auto-advanced track, a stale key: not 'auto' just because INFO = CO_AAK)
    for name, kw, want, typ in (('INFO = CO_AAK = the latch (the auto-advanced track), desc2 another',
                                 dict(ldk=KB), 1, 0xb),
                                ('INFO = desc2 = the latch (a browse load), CO_AAK the same', dict(desc2=KB, ldk=KB), 1, 0xc),
                                ('INFO = desc2 = the latch, CO_AAK another track', dict(desc2=KB, aak=KC, ldk=KB), 1, 0xc),
                                ('INFO = CO_AAK, no latch (a crossing back into the auto-advanced track / a stale key)',
                                 {}, 0, None),
                                ('CO_AAK another track (an engine switch)', dict(aak=KC), 0, None),
                                ('CO_AAK cleared (0)', dict(aak=K0), 0, None),
                                ('INFO 0 and CO_AAK 0 (nothing loaded)', dict(info=K0, model=K0, aak=K0), 0, None)):
        R = aa_rig(**kw)
        R.c.poke32(HC['foreign'], 0x5a)
        mask = 0x2d
        R.c.wb(HC['loopmask'], 0x24)
        for l in range(8):
            R.pad(l, key=KC, typ=FLAC_TYPE)
        got = R.hook(2, 1, mask)
        if want:
            ok = (got == 1 and R.v(HC['foreign']) == 0 and
                  all(R.getkey(CO + CO_KEY + 8 * l) == (KB if mask >> l & 1 else KC) for l in range(8)) and
                  all(R.v(CO + CO_TYPE + 4 * l) == (typ if mask >> l & 1 else FLAC_TYPE) for l in range(8)))
        else:
            ok = got == 0 and R.v(HC['foreign']) == 0x5a
        check('co_auto after a CONTINUE auto-advance, %s: %s' % (name, 'auto (the model\'s cues, type %#x = %s +8)' % (
            typ, 'INFO' if typ == 0xb else 'desc2') if want else 'no auto'), ok and R.kept, got)
    # a carried pad's press goes out (o8_keyon: the engine switches): CO_AAK cleared -> co_d2 (the file type / FLAC guard)
    # no longer takes INFO for the load-time copy; an own press leaves it.  (co_auto reads the load latch, not
    # CO_AAK - its case is the table above)
    for pkf in (1, 0):
        R = aa_rig()
        R.key(CO + CO_PK, KB); R.key(CO + CO_SWK, KC); R.c.poke32(CO + CO_PKF, pkf)
        k = fire(R, 4)
        aak = R.getkey(CO + CO_AAK)
        R.call('co_d2')
        d2p = R.c.r[1]
        check('o8_keyon, %s press sent: CO_AAK %s, co_d2 then %s' % (
            'a carried pad\'s' if pkf else 'an own', 'cleared' if pkf else 'kept', 'desc2' if pkf else 'INFO'),
            k == 1 << 5 and aak == (K0 if pkf else KB) and d2p == (DESC2 if pkf else INFO), (hex(k), aak, hex(d2p)))
    # co_load: the FLAC guard reads the auto-advanced track's file type (INFO +8): no carried pad stays on a FLAC track
    for aak, t_info, want in ((KB, FLAC_TYPE, 0), (KB, 0xb, 1 << 6), (K0, FLAC_TYPE, 1 << 6)):
        R = aa_rig(aak=aak, t_info=t_info)
        R.pad(6, key=KC, typ=0xc); R.slot(7, tid=KC); R.c.poke32(HC['foreign'], 1 << 6)
        got = R.hook(1, 0xff)
        want_f = want if not CF else 1 << 6
        check('co_load after an auto-advance (CO_AAK %s, INFO +8 = %#x): a carried pad of another track %s' % (
            'set' if aak != K0 else 'cleared', t_info, 'stays' if want_f else 'goes (FLAC guard)'),
            got == 0 and R.v(HC['foreign']) == want_f and R.kept, (got, hex(R.v(HC['foreign']))))
    # co_rec: a REC on the auto-advanced track books the pad with INFO's file type
    for aak, typ in ((KB, FLAC_TYPE), (K0, 0)):
        R = aa_rig(aak=aak, t_info=FLAC_TYPE)
        R.slot(3, tid=K0)
        R.c.poke32(REC, 3 << 16 | 4)
        got = R.hook(5, 2, REC)
        check('co_rec on the auto-advanced track (CO_AAK %s): the model\'s, type %#x' % ('set' if aak != K0 else 'cleared',
                                                                                         typ),
              got == 1 and R.v(CO + CO_TYPE + 8) == typ and R.getkey(CO + CO_KEY + 16) == KB and R.kept,
              (got, R.v(CO + CO_TYPE + 8)))
# pe_jump in the load window after an auto-advance (INFO = Disco = CO_AAK, desc2 Bermuda, the model still Bermuda): a
# carried Disco pad waits as for a browse load of Disco (it is not pressed as a switch's playing track)
for aak, lk, want in ((KB, KB, M32), (KB, None, 4), (K0, None, 4)):
    R = Rig()
    R.carried(4, KB)
    R.key(INFO, KB); R.key(CO + CO_LI, KB); R.c.poke32(CO + CO_LIT, BLINK0 - 5)
    R.key(CO + CO_AAK, aak)
    latch(R, lk)
    v = R.call('pe_jump', 4)
    check('pe_jump in the load window, INFO = Disco, desc2 Bermuda, %s: carried Disco E %s' % (
        'CO_AAK and the load latch Disco (an auto-advance = a load, its decision pending)' if lk else
        ('CO_AAK Disco, no latch (a stale key; was "waits")' if aak != K0 else 'CO_AAK cleared (an engine '
                                                                                        'switch)'),
        'waits' if want == M32 else 'pressed (the playing track)'), v == want and R.kept, v)

# ------------------------------------------------------------------ forward crossing
# the engine crosses into the list's next track by itself (MK2 FUN_0930fe08 0x09310d96 -> the 0x09310dfa block, the same
# publish as a carried pad's switch); the deck follows (FUN_08d36a82 0x08d36dbe..: INFO only) and the cue list comes (stub):
# no hot cue is loaded (MK2 0x0949845c / stock 700), the old track's pads become carried pads
print('T3-17 forward crossing')


def cross(R, key, mask, loops, flag=0, ms=None):
    """the deck after a seamless CONTINUE crossing to `key`: the engine switched its track (MK2 FUN_0930fe08 0x09310dfa
    block), the deck followed (FUN_08d36a82 0x08d36dbe.., LDBUSY 0), the new track's cue list came (stub); no browse load
    (desc2 kept), no phase-10 report (CO_AAK kept), no 0x16 / 0x17, INFO+0x3c (the auto-load flag) the last load's"""
    R.key(INFO, key); R.key(HC['modelkey'], key); R.key(CO + CO_LI, key)
    R.c.wb(HC['mask'], mask); R.c.wb(HC['loopmask'], loops)
    for k in range(8):
        R.c.poke32(HC['mstab'] + 4 * k, (ms or [0] * 8)[k])
    return gui(R, rebuilt=1, flag=flag)


XMS = [3774, 0, 50000, 81000, 0, 0, 0, 0]
for flag in (0, 1):
    R = Rig()
    posts = poststubs(R)
    load(R, KA, 0x1b, 0x12)
    for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
        R.own(l, KA, loop=lp)
    reg0, tid0, nt = R.v(P8 + O_REG), [R.tid(s) for s in range(1, 9)], len(R.tid_writes)
    cross(R, KB, 0x0d, 0x00, flag=flag, ms=XMS)
    gui(R)                                            # the next refresh: the validity follower keeps them
    want = (0, 0x1b) if ON else ((0x0d if flag else 0), 0)
    check('S18 T3-17 crossing Bermuda -> Disco, HOT CUE AUTO LOAD %s: %s, nothing posted, REG / deck track ids unchanged, '
          'desc2 kept, no switch window' % ('on' if flag else 'off', 'every pad keeps its cue (A B D E carried, LOADED 0: '
          'MK2 / stock 700)' if ON else 'carry off: the flag as at a load'),
          (R.v(HC['loaded']), R.v(HC['foreign'])) == want and not posts and R.v(P8 + O_REG) == reg0 and
          [R.tid(s) for s in range(1, 9)] == tid0 and len(R.tid_writes) == nt and R.getkey(DESC2) == KA and
          R.v(CO + CO_SW) == 0, (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))
    if ON:
        v = R.call('pe_jump', 3)
        check('S18 carried D (Bermuda) after the crossing (AUTO LOAD %s): the plain press back to Bermuda, no pair, no track '
              'id, switch key Bermuda' % ('on' if flag else 'off'),
              v == 3 and not posts and len(R.tid_writes) == nt and R.getkey(CO + CO_SWK) == KA and
              R.v(CO + CO_PKF) == 1 and R.kept, (v, posts))
if ON:
    R = Rig()
    posts = poststubs(R)
    load(R, KA, 0x1b, 0x12); R.own(0, KA)
    cross(R, KB, 0x0d, 0x00, ms=XMS)
    R.c.poke32(HC['callmode'], 1)
    r = R.hook(4, 2)                                  # CALL C: Disco has C, the pad empty
    v = R.call('pe_jump', 2)
    # the press is a CALL request for the deck task (it registers slot 3 for Disco through its
    # own queue and presses it then: o8_callstep, verify_own8): nothing posted or stamped here, no press now
    check('S18 CALL C on the crossed track (Disco, desc2 still Bermuda): the pad takes Disco\'s C, the CALL request goes '
          'to the deck task for Disco (CREQ bit 2, CKEY Disco), no post, no stamp, no press now',
          r == 1 and R.v(HC['loaded']) & 4 and R.getkey(CO + CO_KEY + 16) == KB and not posts and v == M32 and
          R.v(P8 + O_CREQ) == 4 and R.getkey(P8 + O_CKEY) == KB and not R.tid_writes, (r, posts, v, R.tid(3)))

# ------------------------------------------------------------------ the auto-advance key's end
# CO_AAK (set by ack_wrap at a phase-10 report) ends with an o8_keyon (a carried press) and at any cue list of another
# track (co_load's co_aakend); otherwise a browse load or a crossing would leave it, and a later crossing back into that
# track would be taken for its load (co_d2 -> INFO, co_auto: AUTO LOAD on refills the pads).  Not
# while the deck's auto-advance chain runs (0x0b6c428c 1..3: ack_wrap's key is in, INFO follows only at 1 -> 2,
# FUN_08d4bdb2 0x08d4c308..0x08d4c340); with interrupts masked (the MidManager task writes the key).  The backward walk
# (reverse at 0:00 into the previous list track, a seamless crossing too: no phase-10 report) is covered below.
print('auto-advance key end + reverse crossings')
bad, unmasked = [], []
for info in (KB, KA, KC, K0):
    for v428 in (0, 1, 2, 3, 4, 5, M32):
        R = Rig(info=info, model=info)
        R.key(CO + CO_AAK, KB, b3=0x5a)                  # byte 3 is not part of the key (keq): INFO = Disco keeps it
        R.c.poke32(AALOAD, v428)
        R.c.sr = 0x40000000
        wl = []
        _w = R.c.write

        def wr(a, n, v, _w=_w, R=R, wl=wl):
            wl.append((R.c.phys(a), getattr(R.c, 'sr', 0) >> 4 & 15))
            _w(a, n, v)
        R.c.write = wr
        got = R.hook(1, 0xff)
        clr = ON and info != KB and not 1 <= v428 <= 3   # (carry off: co_load is the plain stub, the key stays)
        aak = (R.v(CO + CO_AAK), R.v(CO + CO_AAK + 4))
        if aak != ((0, 0) if clr else (KB[0] | 0x5a << 24, KB[1])) or got != 0 or not R.kept or \
                R.c.sr != 0x40000000 or R.v(AALOAD) != v428 or R.getkey(INFO) != info:
            bad.append((info, hex(v428), [hex(x) for x in aak], hex(got), hex(R.c.sr)))
        unmasked += [(info, v428) for a, im in wl if CO + CO_AAK <= a < CO + CO_AAK + 8 and im != 15]
check('co_load (co_aakend), INFO x 0x0b6c428c (28 cases): %s; 428c / INFO untouched, SR back, r8..r14 kept' % (
      'CO_AAK ends exactly when INFO is not its track and the deck\'s auto-advance chain is not running (1..3); INFO = its '
      'track keeps it (byte 3 ignored)' if ON else 'carry off: CO_AAK untouched'), not bad, bad[:4])
check('co_aakend clears CO_AAK with interrupts masked (SR.IMASK 15 at both word writes)', not unmasked, unmasked[:4])


def report(R, key):
    """the engine's phase-10 report of `key` through ack_wrap (the MidManager task): CO_AAK"""
    R.c.stubs[L['mirror_sync']] = lambda cc: None
    R.c.stubs[S['ack_resume']] = lambda cc: cc.r.__setitem__(15, (cc.r[15] + 24) & M32)
    for o in range(0, 0x70, 4):
        R.c.poke32(MSGR + o, 0)
    R.c.poke32(MSGR + 0x30, 10); R.c.poke32(MSGR + 0x38, key[0]); R.c.poke32(MSGR + 0x28, key[1])
    R.c.call(L['ack_wrap'], (0x0c400000, MSGR), max_steps=4000)


if ON:
    XMSC = [1000] + [0] * 7
    for flag in (0, 1):
        on = 'on' if flag else 'off'
        # a MEMORY auto-advance into Disco leaves CO_AAK = Disco; Bermuda browse-loaded later
        # (its cue list ends the key); AUTO CUE off; the seamless crossing into Disco = no load, every pad kept
        R = Rig()
        posts = poststubs(R)
        R.key(CO + CO_AAK, KB)
        load(R, KA, 0x1b, 0x12, flag=flag)
        aak1 = R.getkey(CO + CO_AAK)
        for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
            R.own(l, KA, loop=lp)
        cross(R, KB, 0x0d, 0x00, flag=flag, ms=XMS)
        gui(R)
        check('S18 stale CO_AAK = Disco (an earlier MEMORY advance), Bermuda browse-loaded, crossing into Disco, AUTO LOAD '
              '%s: the browse load\'s cue list ended the key, no load at the crossing (A B D E carried, LOADED 0), nothing '
              'posted' % on, aak1 == K0 and R.getkey(CO + CO_AAK) == K0 and
              (R.v(HC['loaded']), R.v(HC['foreign'])) == (0, 0x1b) and not posts and R.getkey(DESC2) == KA,
              (aak1, hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))
        # the MEMORY auto-advance itself, in the deck's order: ack_wrap's report (CO_AAK), 428c = 1 (FUN_08d2fdd4), a cue
        # list of Bermuda inside the chain (INFO still Bermuda: the key stays), INFO = Disco + 428c 2 (FUN_08d4bdb2), 3
        # (the 0x4b4), 0 (the engine's 0x17 reply), Disco's cue list: a load (AUTO LOAD on: Disco's cues on the pads)
        R = Rig()
        posts = poststubs(R)
        load(R, KA, 0x1b, 0x12, flag=flag)
        for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
            R.own(l, KA, loop=lp)
        report(R, KB)
        aak0 = R.getkey(CO + CO_AAK)
        R.c.poke32(AALOAD, 1)
        gui(R, rebuilt=1, flag=flag)
        aak1 = R.getkey(CO + CO_AAK)
        R.key(INFO, KB); R.c.poke32(AALOAD, 2)
        gui(R)
        R.c.poke32(AALOAD, 3)
        gui(R)
        R.c.poke32(AALOAD, 0)
        R.key(HC['modelkey'], KB); R.c.wb(HC['mask'], 0x0d); R.c.wb(HC['loopmask'], 0)
        for k in range(8):
            R.c.poke32(HC['mstab'] + 4 * k, XMS[k])
        gui(R, rebuilt=1, flag=flag)
        gui(R)
        want = (0x0d, 0) if flag else (0, 0x1b)
        check('S18 MEMORY auto-advance Bermuda -> Disco (AUTO LOAD %s), the deck\'s order (report, 428c 1, a Bermuda cue list '
              'inside the chain, INFO, 428c 2 / 3 / 0, Disco\'s cue list): the key kept throughout, %s' % (
                  on, 'a load: Disco\'s A C D on the pads, nothing carried' if flag else 'A B D E carried (AUTO LOAD off)'),
              aak0 == KB and aak1 == KB and R.getkey(CO + CO_AAK) == KB and
              (R.v(HC['loaded']), R.v(HC['foreign'])) == want and R.getkey(DESC2) == KA and not posts,
              (aak0, aak1, R.getkey(CO + CO_AAK), hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))
        # then AUTO CUE off: a crossing Disco -> Club ends the key; G recorded on Club; REVERSE at Club's 0:00 back into
        # Disco (the previous list track: no phase-10 report) = no load: Club's G stays carried
        if flag:
            for l in (0, 2, 3):
                R.own(l, KB)                              # the deck registered Disco's cues at its load (track ids)
        cross(R, KC, 0x01, 0x00, flag=flag, ms=XMSC)
        aak2 = R.getkey(CO + CO_AAK)
        R.own(6, KC)
        cross(R, KB, 0x0d, 0x00, flag=flag, ms=XMS)
        gui(R)
        want = (0x0d, 0x40) if flag else (0, 0x5b)
        check('S18 ... AUTO CUE off, crossing Disco -> Club (the key ends), G recorded on Club, REVERSE crossing back into '
              'Disco (AUTO LOAD %s): no load (Disco\'s own pads %s, Club\'s G carried), nothing posted' % (
                  on, 'own again' if flag else 'none: A B D E Bermuda\'s carried'),
              aak2 == K0 and R.getkey(CO + CO_AAK) == K0 and (R.v(HC['loaded']), R.v(HC['foreign'])) == want and
              not posts, (aak2, hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))
        # the realistic crossing order: INFO follows first (FUN_08d36a82), the GUI refreshes
        # with the old model, then the cue list comes; an own pad of the old track pressed in between is dropped (the
        # load window, spec section 4.1: a known deviation - the MK2 would jump back)
        R = Rig()
        posts = poststubs(R)
        load(R, KA, 0x1b, 0x12, flag=flag)
        for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
            R.own(l, KA, loop=lp)
        R.key(INFO, KB)
        R.c.poke32(HC['blink'], BLINK0 + 2)
        gui(R); gui(R)
        mid = (R.v(HC['loaded']), R.v(HC['foreign']), R.getkey(CO + CO_LI), R.v(CO + CO_LIT))
        vd = R.call('pe_jump', 3)
        R.c.poke32(HC['blink'], BLINK0 + 40)
        R.key(HC['modelkey'], KB); R.c.wb(HC['mask'], 0x0d); R.c.wb(HC['loopmask'], 0)
        for k in range(8):
            R.c.poke32(HC['mstab'] + 4 * k, XMS[k])
        gui(R, rebuilt=1, flag=flag)
        gui(R)
        v = R.call('pe_jump', 3)
        check('S18 the realistic crossing order (AUTO LOAD %s): INFO first, two refreshes with the old model (pads unchanged, '
              'INFO\'s change noted, own D dropped: known deviation 4.1), then the cue list: A B D E carried, LOADED 0, '
              'carried D = the plain press back, nothing posted' % on,
              mid == (0x1b, 0, KB, BLINK0 + 2) and vd == M32 and (R.v(HC['loaded']), R.v(HC['foreign'])) == (0, 0x1b) and
              v == 3 and R.getkey(CO + CO_SWK) == KA and not posts,
              ([hex(x) if isinstance(x, int) else x for x in mid], hex(vd), hex(R.v(HC['loaded'])),
               hex(R.v(HC['foreign'])), v, posts))
        # REVERSE crossing (the backward walk): Disco browse-loaded, reverse at 0:00 into Bermuda (the previous list
        # track, from its end): no load, Disco's pads carried; a carried pad = the plain press back to Disco
        R = Rig()
        posts = poststubs(R)
        load(R, KB, 0x0d, 0x00, flag=flag, ms=XMS)
        for l in (0, 2, 3):
            R.own(l, KB)
        reg0, tid0, nt = R.v(P8 + O_REG), [R.tid(s) for s in range(1, 9)], len(R.tid_writes)
        cross(R, KA, 0x1b, 0x12, flag=flag)
        gui(R)
        ok1 = ((R.v(HC['loaded']), R.v(HC['foreign'])) == (0, 0x0d) and not posts and R.v(P8 + O_REG) == reg0 and
               [R.tid(s) for s in range(1, 9)] == tid0 and R.getkey(DESC2) == KB and R.v(CO + CO_SW) == 0)
        v = R.call('pe_jump', 2)
        check('S18 REVERSE crossing Disco -> Bermuda (the previous list track, AUTO LOAD %s): no load (A C D carried, '
              'LOADED 0), nothing posted, REG / track ids / desc2 kept; carried C = the plain press back to Disco' % on,
              ok1 and v == 2 and not posts and len(R.tid_writes) == nt and R.getkey(CO + CO_SWK) == KB and
              R.v(CO + CO_PKF) == 1 and R.kept, (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts, v))
        # REVERSE back into the browse-loaded track (Bermuda -> Disco forward, G recorded on Disco, reverse into
        # Bermuda): INFO = desc2 again, no load latched: Bermuda's pads own again, G carried, AUTO LOAD on or off (MK2).
        # (the load latch decides this: without it AUTO LOAD on would take it for Bermuda's load by the desc2 rule - G
        # dropped, Bermuda's cues refilled)
        R = Rig()
        posts = poststubs(R)
        load(R, KA, 0x1b, 0x12, flag=flag)
        for l, lp in ((0, 0), (1, 1), (3, 0), (4, 1)):
            R.own(l, KA, loop=lp)
        cross(R, KB, 0x0d, 0x00, flag=flag, ms=XMS)
        R.own(6, KB)
        cross(R, KA, 0x1b, 0x12, flag=flag)
        gui(R)
        check('S18 REVERSE crossing back into the browse-loaded Bermuda (G recorded on Disco), AUTO LOAD %s: no load - A B D '
              'E own again, G carried (MK2; the desc2-rule deviation gone)' % on,
              (R.v(HC['loaded']), R.v(HC['foreign'])) == (0x1b, 0x40) and not posts and R.getkey(CO + CO_AAK) == K0 and
              R.getkey(CO + CO_LDK) == K0, (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))

# ------------------------------------------------------------------ the load latch end to end
# ui_have (co_load / co_auto) runs only on PERFORM refreshes: every cue list built while PERFORM is closed collapses into
# one decision at the next one.  Only a real load latches (co_ldhook / ack_wrap); the decision must give what the MK2's
# deck slots show whatever the screen was meanwhile
if ON:
    print('load latch: S18 off-PERFORM loads, crossings, auto-advance, stale CO_AAK, rebuilds')
    XMSC = [1000] + [0] * 7
    XREG = {0: 1, 2: 1, 3: 2}                         # Disco's A C D (D a hot loop) as the deck registers them (AUTO LOAD)

    def deck_load(R, key, flag, regs=None):
        """PERFORM closed: the 0x40f handler loads `key` (INFO, the flag, co_ldhook, desc2); with AUTO LOAD the deck's own
        registration: every other track's slot cleared (FUN_08d3837a), `regs` {letter: pad state} registered for key"""
        R.key(INFO, key); R.c.wb(TRKAUTO, flag); ldhook(R); R.key(DESC2, key)
        if flag and regs is not None:
            register(R, key, regs)

    def register(R, key, regs):
        for s_ in range(1, 9):
            R.slot(s_, pad=0, tid=K0, reg=0, mra=K0, mstate=0)
        for l_, st_ in regs.items():
            R.slot(l_ + 1, pad=st_, tid=key, reg=1, loop=0, mra=key)

    def cuelist(R, key, mask, loops, ms=None):
        """the stub builds key's cue list (model, VAR_REBUILT) and o8_dlfill runs; no GUI (PERFORM closed)"""
        R.key(HC['modelkey'], key); R.c.wb(HC['mask'], mask); R.c.wb(HC['loopmask'], loops)
        for k in range(8):
            R.c.poke32(HC['mstab'] + 4 * k, (ms or [0] * 8)[k])
        R.c.poke32(HC['rebuilt'], 1)
        built(R, key)

    def bermuda(R, flag):
        """Bermuda browse-loaded with PERFORM open, A B D E its own (B E loops)"""
        load(R, KA, 0x1b, 0x12, flag=flag)
        for l_, lp_ in ((0, 0), (1, 1), (3, 0), (4, 1)):
            R.own(l_, KA, loop=lp_)

    def pads(R):
        f = R.v(HC['foreign'])
        return (R.v(HC['loaded']), f, [R.getkey(CO + CO_KEY + 8 * l_) for l_ in range(8) if f >> l_ & 1],
                R.v(CO + CO_PLOOP) & f)

    # (a) a browse / LINK load (instant doubles: the same 0x40f) made while PERFORM is closed, then a seamless crossing,
    # then PERFORM opens: the same pads as with PERFORM open all along - AUTO LOAD on: the loaded track's cues carried;
    # off: Bermuda's pads carried (that load loaded nothing).  (Without the latch: the pads of the track before the
    # load, because the cue list of the load was never decided as one and co_auto saw INFO != desc2)
    for flag in (0, 1):
        for kx, kname in ((KB, 'Disco (USB)'), (KL, 'a LINK track (or an instant double)')):
            Ro = Rig()
            po = poststubs(Ro)
            bermuda(Ro, flag)
            deck_load(Ro, kx, flag, XREG); cuelist(Ro, kx, 0x0d, 0x08, XMS); gui(Ro, rebuilt=1, flag=flag)
            Ro.key(INFO, KC); cuelist(Ro, KC, 0x01, 0, XMSC); gui(Ro, rebuilt=1, flag=flag); gui(Ro)
            R = Rig()
            posts = poststubs(R)
            bermuda(R, flag)
            deck_load(R, kx, flag, XREG); cuelist(R, kx, 0x0d, 0x08, XMS)
            lds = R.v(CO + CO_LDS)
            R.key(INFO, KC); cuelist(R, KC, 0x01, 0, XMSC)
            gui(R, rebuilt=1, flag=flag); gui(R)
            want = (0, 0x0d, [kx] * 3, 0x08) if flag else (0, 0x1b, [KA] * 4, 0x12)
            check('S18 load latch: %s loaded with PERFORM closed (AUTO LOAD %s), a seamless crossing into Club, PERFORM '
                  'opens: %s - the same as with PERFORM open all along, the load counted as collapsed, nothing posted' % (
                      kname, 'on' if flag else 'off', 'its A C D carried (D a loop), LOADED 0' if flag else
                      'Bermuda\'s A B D E carried (that load loaded nothing: MK2)'),
                  pads(R) == want and pads(Ro) == want and lds == 1 and R.getkey(CO + CO_LDK) == K0 and
                  R.v(CO + CO_NLC) == 1 and Ro.v(CO + CO_NLC) == 0 and not posts and not po,
                  (pads(R), pads(Ro), lds, R.v(CO + CO_NLC), posts))
            v = R.call('pe_jump', 3)
            check('S18 ... then carried D: the plain press back to %s, no pair, no track id' % (
                'it' if flag else 'Bermuda'), v == 3 and not posts and R.getkey(CO + CO_SWK) == (kx if flag else KA) and
                R.v(CO + CO_PKF) == 1 and R.kept, (v, posts, R.getkey(CO + CO_SWK)))
    # (b) a crossing back into the browse-loaded track, forward this time (browse Disco, REVERSE into Bermuda, G recorded
    # on Bermuda, forward back into Disco), AUTO LOAD on / off: no load - Disco's pads own again, G carried (MK2)
    for flag in (0, 1):
        R = Rig()
        posts = poststubs(R)
        load(R, KB, 0x0d, 0x08, flag=flag, ms=XMS)
        for l, lp in ((0, 0), (2, 0), (3, 1)):
            R.own(l, KB, loop=lp)
        cross(R, KA, 0x1b, 0x12, flag=flag)
        R.own(6, KA)
        cross(R, KB, 0x0d, 0x08, flag=flag, ms=XMS)
        gui(R)
        check('S18 load latch: browse Disco, REVERSE into Bermuda, G recorded on Bermuda, forward crossing back into Disco '
              '(AUTO LOAD %s): no load - A C D own again, G carried, nothing posted' % ('on' if flag else 'off'),
              (R.v(HC['loaded']), R.v(HC['foreign'])) == (0x0d, 0x40) and R.getkey(CO + CO_KEY + 48) == KA and
              not posts and R.getkey(CO + CO_LDK) == K0, (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))
    # (c) the MEMORY auto-advance with PERFORM closed: the report latches Disco (ack_wrap), a Bermuda cue list inside the
    # chain leaves it, the deck follows (INFO, its own load pair registers Disco's cues with AUTO LOAD), Disco's cue list
    # marks it; PERFORM opens: a load (AUTO LOAD on: Disco's A C D own).  Collapsed: a crossing into Club before PERFORM
    # opens: Disco's cues carried (AUTO LOAD on) / Bermuda's (off)
    for flag in (0, 1):
        for coll in (False, True):
            R = Rig()
            posts = poststubs(R)
            bermuda(R, flag)
            report(R, KB)
            l0 = (R.getkey(CO + CO_LDK), R.v(CO + CO_LDS))
            R.c.poke32(AALOAD, 1)
            cuelist(R, KA, 0x1b, 0x12)
            l1 = (R.getkey(CO + CO_LDK), R.v(CO + CO_LDS))
            R.key(INFO, KB); R.c.poke32(AALOAD, 2); R.c.poke32(AALOAD, 3)
            if flag:
                register(R, KB, XREG)
            R.c.poke32(AALOAD, 0)
            cuelist(R, KB, 0x0d, 0x08, XMS)
            l2 = R.v(CO + CO_LDS)
            if coll:
                R.key(INFO, KC); cuelist(R, KC, 0x01, 0, XMSC)
            gui(R, rebuilt=1, flag=flag); gui(R)
            if coll:
                want = (0, 0x0d, [KB] * 3, 0x08) if flag else (0, 0x1b, [KA] * 4, 0x12)
            else:
                want = (0x0d, 0, [], 0) if flag else (0, 0x1b, [KA] * 4, 0x12)
            check('S18 load latch: MEMORY auto-advance Bermuda -> Disco with PERFORM closed (AUTO LOAD %s)%s: the report '
                  'latched Disco, a Bermuda cue list inside the chain kept it, Disco\'s marked it; PERFORM opens: %s' % (
                      'on' if flag else 'off', ', then a crossing into Club' if coll else '',
                      ('Disco\'s A C D carried' if flag else 'Bermuda\'s pads carried') if coll else
                      ('a load: Disco\'s A C D own, nothing carried' if flag else 'Bermuda\'s pads carried (AUTO LOAD off)')),
                  pads(R) == want and l0 == (KB, 0) and l1 == (KB, 0) and l2 == 1 and R.getkey(CO + CO_LDK) == K0 and
                  R.v(CO + CO_NLC) == int(coll) and not posts, (pads(R), l0, l1, l2, posts))
    # (d) the stale CO_AAK (PERFORM closed, so co_aakend never ran): an auto-advance into Disco
    # decided (CO_AAK Disco), a carried LINK pad G, then crossings Disco -> Club -> back into Disco with PERFORM closed:
    # CO_AAK still Disco = INFO, but no load latched -> no load, G stays carried
    for flag in (0, 1):
        R = Rig()
        posts = poststubs(R)
        bermuda(R, flag)
        report(R, KB); R.key(INFO, KB)
        if flag:
            register(R, KB, XREG)
        cuelist(R, KB, 0x0d, 0x08, XMS); gui(R, rebuilt=1, flag=flag); gui(R)
        R.carried(6, KL)
        R.key(INFO, KC); cuelist(R, KC, 0x01, 0, XMSC)
        R.key(INFO, KB); cuelist(R, KB, 0x0d, 0x08, XMS)
        aak = R.getkey(CO + CO_AAK)
        gui(R, rebuilt=1, flag=flag); gui(R)
        want = (0x0d, 0x40) if flag else (0, 0x5b)
        check('S18 load latch: stale CO_AAK = Disco (co_aakend never ran: PERFORM closed), crossings Disco -> Club -> Disco '
              '(AUTO LOAD %s): no load - %s, the LINK G carried, nothing posted' % (
                  'on' if flag else 'off', 'A C D own again' if flag else 'Bermuda\'s pads carried'),
              aak == KB and (R.v(HC['loaded']), R.v(HC['foreign'])) == want and not posts,
              (aak, hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))
    # (e) a browse load during a pending auto-advance (its report latched, no cue list yet): the browse load's latch wins,
    # the auto-advance key ends; the auto-advance's track then never counts as a load (its cue list = no latch match)
    R = Rig()
    report(R, KB)
    R.key(INFO, KC); ldhook(R)
    check('S18 load latch: a browse load (Club) while an auto-advance (Disco) is reported but not decided: the latch = Club, '
          'CO_AAK ended, counted twice', R.getkey(CO + CO_LDK) == KC and R.getkey(CO + CO_AAK) == K0 and
          R.v(CO + CO_NLD) == 2, (R.getkey(CO + CO_LDK), R.getkey(CO + CO_AAK), R.v(CO + CO_NLD)))
    # (f) a second cue list of the loaded track (a rebuild, no load) with AUTO LOAD on: no refill - a carried pad stays
    R = Rig()
    posts = poststubs(R)
    bermuda(R, 1)
    R.carried(6, KC)
    gui(R, rebuilt=1, flag=1); gui(R)
    check('S18 load latch: a second cue list of Bermuda (a rebuild, no load), AUTO LOAD on: no refill - A B D E own, Club\'s '
          'G carried (was: the desc2 rule refilled, G dropped)',
          (R.v(HC['loaded']), R.v(HC['foreign'])) == (0x1b, 0x40) and not posts,
          (hex(R.v(HC['loaded'])), hex(R.v(HC['foreign'])), posts))

if LOWM:
    lb = [e for e in LIFE if e[1] != e[2] or e[3] or not e[4]]
    check('LIFECYCLE: every load decision of the scenarios above (%d PERFORM refreshes with the stub\'s flag): mk_lowm '
          'before it = VAR_MASK & VAR_LOADED after it, nothing written' % len(LIFE), LIFE and not lb,
          [(w, hex(a), hex(b_)) for w, a, b_, _, _ in lb[:4]])
# ------------------------------------------------------------------ the list context
# The XDJ-1000MK2's slot identity is the deck's whole 7-word descriptor (FUN_09538264 / FUN_094845f8 / FUN_09482d00 compare
# it with FUN_09445cea: word 0 bytes 0..2, words 1..6): key, id, list position, category, list ids.  MK2 cases: ARTIST
# then TRACK: no lower boxes; TRACK twice: all; TRACK then 2025_4: none; 2025_4 twice: all.
# The descriptors measured on both: Bermuda [TRACK] (3, 2, 4, 0, 0, 0), [ARTIST] (3, 1, 2, 5, 3, 0), 2025_4
# (3, 1, 5, 3, 0, 0); Disco 2026_06 (2, 2, 5, 2, 0, 0).
KTRK, KART, KPL, KPL2 = (2, 4, 0, 0, 0), (1, 2, 5, 3, 0), (1, 5, 3, 0, 0), (2, 5, 2, 0, 0)


def ctx_cases():
    """-> [(name, ok)]: co_load (CO_LOAD) and co_peek (CO_PEEK, AUTO LOAD off, no latch / the latch the model's) on
    carried Bermuda pads whose engine records hold the descriptor of the load they were registered under"""
    out = []

    def world(reg, ictx, info=KA, model=KA, edkey=None, b3d=None, edb3=0, n=8):
        R = Rig(info=info, model=model, desc2=info)
        R.infoctx(info, ictx, b3d=b3d)
        for l in range(n):
            R.carried(l, KA)
            R.edesc(l + 1, (edkey or [KA] * 8)[l], reg[l] if isinstance(reg, list) else reg, b3=edb3)
        return R

    def both(name, mk, want, latched=False):
        R = mk(); v = R.hook(1, 0xff); f = R.v(HC['foreign'])
        out.append(('co_load %s: LOADED %#x VAR_FOREIGN %#x (want %#x / %#x), r8..r14 kept' % (name, v, f, want, 0xff & ~want),
                    v == want and f == 0xff & ~want and R.kept))
        R = mk()
        if latched:
            latch(R, KA, 1)
        n0 = len(R.c.writes)
        p = R.hook(pre8.CO_PEEK, 0, 0xff)
        wr = [w for w in R.c.writes[n0:] if not 0x0fe00000 <= w[0] < 0x10000000]
        out.append(('co_peek %s%s: %#x (want %#x), nothing written, r8..r14 kept' % (
                    name, ', the latch the model\'s' if latched else '', p, want), p == want and not wr and R.kept))
    both('A3 (MK2 T5-12f): pads registered under [ARTIST], Bermuda loaded through [TRACK]',
         lambda: world(KART, KTRK), 0)
    both('B5 (MK2 T5-12f): registered under [TRACK], loaded through [TRACK] again', lambda: world(KTRK, KTRK), 0xff)
    both('C2 (MK2 T5-12h): registered under [TRACK], loaded through 2025_4', lambda: world(KTRK, KPL), 0, latched=True)
    both('C5 (MK2 T5-12h): registered under 2025_4, loaded through 2025_4 again', lambda: world(KPL, KPL), 0xff, latched=True)
    both('C6 (MK2 T5-12h): registered under 2025_4, loaded through [ARTIST]', lambda: world(KPL, KART), 0)
    both('mixed: A..C under [TRACK], D..H under 2025_4, loaded through [TRACK]',
         lambda: world([KTRK] * 3 + [KPL] * 5, KTRK), 0x07)
    both('another playlist, same category (2026_06 vs 2025_4)', lambda: world(KPL2, KPL), 0)
    for i, nm in enumerate(('position', 'category', 'list id 1', 'list id 2', 'list id 3')):
        def mk(i=i):
            R = world(KTRK, KTRK)
            c = list(KTRK); c[i] += 1
            R.edesc(3, KA, c)
            return R
        both('only letter C\'s engine record differs in its %s' % nm, mk, 0xfb)
    for nm, k in (('player byte', (KA[0] ^ 0x01, KA[1])), ('slot byte', (KA[0] ^ 0x0100, KA[1])),
                  ('type byte', (KA[0] ^ 0x010000, KA[1])), ('track id', (KA[0], KA[1] + 1))):
        both('only letter E\'s engine record key differs in its %s' % nm,
             lambda k=k: world(KTRK, KTRK, edkey=[KA] * 4 + [k] + [KA] * 3), 0xef)
    both('byte 3 of descriptor word 0 differs (INFO+0x23 0x77, the records\' +0x1b 0x5a): not compared (FUN_09445cea)',
         lambda: world(KTRK, KTRK, b3d=0x77, edb3=0x5a), 0xff)
    # a load window (INFO already another track's, the model still Bermuda's): the list context is not consulted - the
    # 2-word rule (own = the model's track); the records hold another list
    both('load window: INFO = Disco through [TRACK], the model Bermuda, records under [ARTIST]: the key rule alone',
         lambda: world(KART, KTRK, info=KB, model=KA), 0xff)
    # pe_jump: an own pad held by the deck (pad state 1, track id = INFO) whose engine record holds another list's
    # descriptor registers again (a CALL request) - as on the MK2: the CALL rewrites engine record 1 with the [ARTIST]
    # descriptor; the same list -> the press
    for reg, want_call, nm in ((KPL, True, '2025_4: a CALL request (CREQ bit 0, -1)'), (KART, False, '[ARTIST]: the press (0)')):
        R = Rig(); R.infoctx(KA, KART); R.own(0, KA); R.edesc(1, KA, reg)
        v = R.call('pe_jump', 0); creq = R.v(P8 + O_CREQ)
        out.append(('pe_jump on own pad A (deck slot held, Bermuda loaded through [ARTIST]), its engine record under %s' % nm,
                    (v == M32 and creq == 1 if want_call else v == 0 and creq == 0) and R.kept))
    # co_ectx itself: a leaf (r4..r14 kept), nothing written
    for l, reg, want in ((0, KTRK, 1), (5, KART, 0), (7, KPL, 0)):
        R = world(KTRK, KTRK); R.edesc(l + 1, KA, reg)
        regs = [0x4e000000 + i for i in range(4, 15)]
        for i in range(4, 15):
            R.c.r[i] = regs[i - 4]
        R.c.r[4] = l; n0 = len(R.c.writes)
        v = R.c.call(L['co_ectx'], (l,), max_steps=400)
        wr = [w for w in R.c.writes[n0:] if not 0x0fe00000 <= w[0] < 0x10000000]
        out.append(('co_ectx(letter %d, record %s, INFO [TRACK]) = %d (want %d), r4..r14 kept, nothing written' % (
                    l, reg, v, want), v == want and R.c.r[4] == l and all(R.c.r[i] == regs[i - 4] for i in range(5, 15))
                    and not wr))
    return out


if LCTX:
    check('MK2CORE_LISTCTX on: co_ectx in the image', 'co_ectx' in L)
if LCTX and 'co_ectx' in L:
    print('list context (T5-12h): co_ectx %#x, co_load / co_peek / pe_jump' % L['co_ectx'])
    for nm, ok in ctx_cases():
        check(nm, ok)
    # mutants: the cases above must notice every one
    ce, ce0, ce1 = L['co_ectx'], L['ce_0'], L['ce_1']
    def bfs(lo, hi, tgt):
        out = []
        for a in range(lo, hi, 2):
            op = u32(a & ~3) >> (16 * (a & 2 and 1)) & 0xffff
            if op >> 8 == 0x8b:
                d = op & 0xff; d = d - 0x100 if d & 0x80 else d
                if a + 4 + 2 * d == tgt:
                    out.append(a)
        return out
    def after_bsr(lo, hi):        # the 'bt' after 'bsr co_ectx; nop; tst r0,r0' in lo..hi
        for a in range(lo, hi, 2):
            op = u32(a & ~3) >> (16 * (a & 2 and 1)) & 0xffff
            if op >> 12 == 0xb:
                d = op & 0xfff; d = d - 0x1000 if d & 0x800 else d
                if a + 4 + 2 * d == ce:
                    return a + 6
        return None
    gate, words = bfs(ce, ce1, ce1), bfs(ce, ce1, ce0)
    cl_bt, cp_bt = after_bsr(L['co_load'], L['co_load'] + 0x200), after_bsr(L['co_peek'], L['co_peek'] + 0x200)
    pj_bt = after_bsr(L['pj_own'], L['pj_own'] + 0x80)
    check('co_ectx: the key gate (2 bf to ce_1) and the 7 descriptor words (7 bf to ce_0); co_load / co_peek test its '
          'answer, and pe_jump\'s held test (bsr co_ectx; nop; tst r0,r0; bt)', len(gate) == 2 and len(words) == 7 and
          cl_bt and cp_bt and pj_bt and
          all(u32(a & ~3) >> (16 * (a & 2 and 1)) & 0xff00 == 0x8900 for a in (cl_bt, cp_bt, pj_bt)),
          (gate, words, cl_bt, cp_bt, pj_bt))
    muts = [('co_ectx always 1 (rts; mov #1,r0)', [(ce, 0x000b), (ce + 2, 0xe001)])]
    muts += [('descriptor word %d not compared' % i, [(a, 0x0009)]) for i, a in enumerate(words)]
    muts += [('the key gate dropped (the list context consulted in a load window)', [(a, 0x0009) for a in gate])]
    muts += [('co_load ignores co_ectx', [(cl_bt, 0x0009)]), ('co_peek ignores co_ectx', [(cp_bt, 0x0009)]),
             ('pe_jump ignores co_ectx', [(pj_bt, 0x0009)])]
    killed = []
    for nm, patch in muts:
        m = bytearray(IMG)
        for a, w in patch:
            struct.pack_into('<H', m, a - B, w)
        IMGS[0] = bytes(m)
        try:
            r = ctx_cases()
        except Exception as e:
            r = [('exception', False)]
        IMGS[0] = IMG
        killed.append((nm, not all(ok for _, ok in r)))
    check('T5-12h mutants (%d): each one fails a list-context case: %s' % (len(muts), '; '.join(
          '%s %s' % (nm, 'killed' if k else 'SURVIVED') for nm, k in killed)), all(k for _, k in killed))
elif not LCTX:
    check('MK2CORE_LISTCTX off or carry off: no co_ectx in the image (the 2-word key, pre8 as before)', 'co_ectx' not in L)


print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
