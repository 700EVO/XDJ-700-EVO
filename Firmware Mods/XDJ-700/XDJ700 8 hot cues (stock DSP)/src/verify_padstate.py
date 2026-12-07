"""Unit-test the A-C pressed-highlight fix of the 2x4 build (hc4.s ui_wrapper + build_hc4.py) on the SH-4 interpreter.

The stock perform refresh FUN_08dc217e paints the pad groups A-C from a pad-state array through one literal (0x08dc255c).
Any refresh outside ui_wrapper would paint the stock array over our states, so A-C would never show the pressed look
(D, drawn by SetImage only, does). The literal points at OURSTATE, which ui_wrapper fills:
  * literal / load: 0x08dc255c holds OURSTATE, the refresh's only load of it (0x08dc23e4) is unchanged
  * with an .EXT cue list: OURSTATE[pad] = the 8-cue state (empty 0 / pressed 2 / lit 3 / lit-pressed 4) for every bank,
    loaded mask and touch region, and SetGroupIndex(G[pad]) gets the same value; pad D goes to SetImage on ND
  * without one: OURSTATE = the stock array, so the stock refresh keeps drawing the stock states - 0..4 only:
    a stock state >= 5 shows empty (0), as our kid 5 is the held hot loop and kids 6..17 still hold the stock 104-px art
  * hot LOOPS: a lit pad whose loop bit (VAR_LOOPMASK) is set shows state 1, the loop look
    (the MK2's loop pad art with the bar); held, state 5 (the MK2's loop-light art with the bar); the
    loop bit alone (not lit) changes nothing
  * CALL mode (HOT CUE AUTO LOAD off, the XDJ-1000MK2's blink): a stored pad not called yet stays lit (its
    art, a loop's arrow) and VAR_BLKMASK names it in the off phase (the stock 1 ms counter 0x0b31048c at 300..600: the
    MK2's 300 / 301 ms; BAR_POST paints its bar black); LAST = -1 on a change
  * no track loaded (player state 0x0b6c4264 == 0, XDJ-1000MK2 behaviour): every pad empty with its pressed
    state (A-C too, never the stock array), a pad press records / jumps / deletes nothing; the BEAT LOOP pads' greyed
    state 1 (+4) becomes normal 0, or 2 (orange) for the pad held on the row (loop_fix after the GUI state copy)
  * VAR_HAVEEXT = 1 in the image (from boot): read from the image, not poked,
    while a track loads (player state 0xb) with the stock array at 3: A-C show the model's states (a held empty pad 2),
    pad D / H its image, both banks, every pad A - H held in turn
  * on a dsp / dspcpu app whose own symbols (<app>.syms.json 'retired') say the DSP mod's stage
    20 removed ui_wrapper's LRU seed and ui_notauto's SLOTCUE stores (gates folded, code zero-filled: hc4_retired.py; the
    stock-DSP 3-slot LRU has no reader there), the slot-cache parts of the load checks are skipped and counted on the last
    line; on every other app (full, no8hc, flac, stage 2) they all run
usage: verify_padstate.py <app> <app>.syms.json
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
from hc4_retired import Retired

B = 0x08000000
APP = open(sys.argv[1], 'rb').read()
SY = json.load(open(sys.argv[2]))
# the slot-cache code stage 20 removed from this app (none on full / no8hc / flac / stage 2)
RET = Retired(sys.argv[1], APP)
GONE_SEED = (RET.gone(SY['ui_seed'] - 4, SY['ui_seed'], SY['ui_noload']) and              # the LRU seed at a load
             RET.gone(SY['ui_notauto'], SY['ui_notauto'] + 4, SY['ui_noextra']))          # ui_notauto's SLOTCUE stores
# hot cue carry-over: on an 8 Hot Cue Preload build the DSP mod's transplant sets VAR_COHOOK (its co_hook);
# the cases here test this stage's own paths, so the hook goes back to 0 (the DSP mod's verify_carry.py runs it with them)
_ch = SY.get('VAR_COHOOK')
if _ch and int.from_bytes(APP[_ch - 0x08000000:_ch - 0x08000000 + 4], 'little'):
    APP = APP[:_ch - 0x08000000] + bytes(4) + APP[_ch - 0x08000000 + 4:]
    print("VAR_COHOOK set (the DSP mod's carry-over hook): 0 here - verify_carry.py runs it")
STOCK_PADST, PADST_LIT, PADST_LOAD = 0x0c0e6c44, 0x08dc255c, 0x08dc23e4
REFRESH, SETGRP, SETIMG, GETNODE = 0x08dc217e, 0x08db5858, 0x08db580a, 0x08db57b4
PSTATE, LOOPST, LOOPPAD, UNLOCK, LOOPFIX_LIT = 0x0b6c4264, 0x0c0e6c2c, 0x0c0e75c0, 0x08cfc186, 0x08dc8d9c
SCREEN_VAR, REGION_VAR = 0x0e735fbc, 0x0c0e75bc
MS600 = 0x0b31048c                       # the stock 1 ms counter 0..600 (the MK2's 0x0d1fa7a4): CALL mode's blink phase
OUR = SY['OURSTATE']
G = [SY['G0'], SY['G1'], SY['G2']]
u16 = lambda a: struct.unpack_from('<H', APP, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', APP, a - B)[0]
total = fails = 0


def check(c, m):
    global total, fails
    total += 1
    if not c:
        fails += 1
        print("  FAIL:", m)


print("literal")
check(u32(PADST_LIT) == OUR, f"0x08dc255c -> OURSTATE {OUR:#x}")
h = u16(PADST_LOAD)
check((h & 0xf000) == 0xd000 and ((PADST_LOAD + 4) & ~3) + (h & 0xff) * 4 == PADST_LIT, "the refresh still loads it at 0x08dc23e4")
check(B + len(APP) >= OUR + 12 and APP[OUR - B:OUR - B + 12] == bytes(12), "OURSTATE in the image, starts empty")


def run(bank, region, mask, loaded, stock, have=None, pstate=3, loopm=0, call=0, blink=0, blk=0, last=7, out=None, delmode=0):
    c = CPU(bytearray(APP))
    c.wb(SY['VAR_LOOPMASK'], loopm)
    c.r[15] = 0x0fff0000
    c.poke32(PSTATE, pstate)                    # 3 = playing (a track loaded), 0 = no track
    log = []
    c.stubs[REFRESH] = lambda cc: log.append(('refresh',))
    c.stubs[SY['paint_bars'] & 0x1fffffff] = lambda cc: None
    c.stubs[SETGRP] = lambda cc: log.append(('grp', cc.r[5], cc.r[6]))
    c.stubs[SETIMG] = lambda cc: log.append(('img', cc.r[5], cc.r[6]))
    c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
    c.poke32(SCREEN_VAR, 0x0cc00000)
    c.poke32(SY['VAR_BANK'], bank); c.poke32(SY['VAR_BANKPREV'], bank)
    c.poke32(REGION_VAR, region)
    c.wb(SY['VAR_MASK'], mask)
    if have != 'image':                         # ('image' = the built image's own word)
        c.poke32(SY['VAR_HAVEEXT'], int(bool(mask)) if have is None else have)
    c.poke32(SY['VAR_LOADED'], loaded)
    c.poke32(SY['VAR_REBUILT'], 0); c.poke32(SY['VAR_EXTRA'], 0)
    c.poke32(SY['VAR_CALLMODE'], call); c.poke32(SY['VAR_DELMODE'], delmode)
    c.poke32(MS600, blink); c.poke32(SY['VAR_BLKMASK'], blk); c.poke32(SY['HZ_LAST'], last)
    for p in range(3):
        c.poke32(STOCK_PADST + 4 * p, stock[p])
        c.poke32(OUR + 4 * p, 0x55)
    c.call(SY['ui_wrapper'], max_steps=200000)
    if out is not None:
        out.update(blk=c.peek32(SY['VAR_BLKMASK']), last=c.peek32(SY['HZ_LAST']), call=c.peek32(SY['VAR_CALLMODE']))
    return [c.peek32(OUR + 4 * p) for p in range(3)], log


print("with an .EXT cue list")
rnd = random.Random(7)
for bank in (0, 1):
    for region in (0x1e, 0x30, 0x31, 0x32, 0x33, 0x34):
        for _ in range(6):
            mask = rnd.randrange(1, 256)
            loaded = mask & rnd.randrange(256)
            st, log = run(bank, region, mask, loaded, [1, 1, 1])
            want = []
            for p in range(3):
                lit = (loaded >> (bank * 4 + p)) & 1
                pressed = int(region == 0x30 + p)
                want.append(3 + pressed if lit else 2 * pressed)
            grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
            check(st == want and all(grp.get(G[p]) == want[p] for p in range(3)) and log[0] == ('refresh',),
                  f"bank {bank} region {region:#x} mask {mask:#04x} loaded {loaded:#04x}: OURSTATE {st} want {want}, groups {[grp.get(g) for g in G]}")
            lit_d = (loaded >> (bank * 4 + 3)) & 1
            st_d = (3 + int(region == 0x33)) if lit_d else 2 * int(region == 0x33)
            want_img = u16(SY['PADIMG'] + 2 * ((bank * 4 + 3) * 6 + st_d))
            check(('img', SY['ND'], want_img) in log, f"pad D image (state {st_d})")

print("hot loops (loop bits): a lit loop pad shows state 1, held 5; not lit: as before (A-C groups, pad D image)")
rnd = random.Random(17)
for bank in (0, 1):
    for region in (0x1e, 0x30, 0x31, 0x32, 0x33, 0x34):
        for _ in range(8):
            mask = rnd.randrange(1, 256)
            loaded = mask & rnd.randrange(256)
            loopm = rnd.randrange(256)
            st, log = run(bank, region, mask, loaded, [1, 1, 1], loopm=loopm)
            want = []
            for p in range(4):
                n = bank * 4 + p
                lit, pressed, lp = (loaded >> n) & 1, int(region == 0x30 + p), (loopm >> n) & 1
                want.append(((5 if pressed else 1) if lp else (4 if pressed else 3)) if lit else 2 * pressed)
            grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
            want_img = u16(SY['PADIMG'] + 2 * ((bank * 4 + 3) * 6 + want[3]))
            check(st == want[:3] and all(grp.get(G[p]) == want[p] for p in range(3)) and ('img', SY['ND'], want_img) in log,
                  f"bank {bank} region {region:#x} mask {mask:#04x} loaded {loaded:#04x} loops {loopm:#04x}: OURSTATE {st} "
                  f"want {want[:3]}, pad D state {want[3]}")
# a bank change re-images our 18 kids (pads A-C x states 0..5): kid (pad, state) = PADIMG[letter * 6 + state], state 5
# (the held hot loop) included; SetGroupIndex then picks the kid by state
for bank, prev in ((1, 0), (0, 1)):
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    log = []
    c.stubs[REFRESH] = lambda cc: None
    c.stubs[SY['paint_bars'] & 0x1fffffff] = lambda cc: None
    c.stubs[SETGRP] = lambda cc: log.append(('grp', cc.r[5], cc.r[6]))
    c.stubs[SETIMG] = lambda cc: log.append(('img', cc.r[5], cc.r[6]))
    c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
    c.poke32(SCREEN_VAR, 0x0cc00000); c.poke32(REGION_VAR, 0x1e); c.poke32(PSTATE, 3)
    c.poke32(SY['VAR_BANK'], bank); c.poke32(SY['VAR_BANKPREV'], prev)
    c.poke32(SY['VAR_HAVEEXT'], 1); c.poke32(SY['VAR_REBUILT'], 0); c.poke32(SY['VAR_EXTRA'], 0)
    c.call(SY['ui_wrapper'], max_steps=200000)
    want = [('img', u16(SY['KIDS'] + 2 * (p * 6 + st)), u16(SY['PADIMG'] + 2 * ((bank * 4 + p) * 6 + st)))
            for p in range(3) for st in range(6)]
    check([e for e in log if e[0] == 'img'][:18] == want and c.peek32(SY['VAR_BANKPREV']) == bank,
          f"bank {prev} -> {bank}: our 18 kids re-imaged (A-C x states 0..5) {[e[2] for e in log if e[0] == 'img'][:6]}")
for pstate in (0,):                                # no track: every pad empty (+ pressed), loop bits or not
    st, log = run(0, 0x31, 0xff, 0xff, [1, 1, 1], pstate=pstate, have=1, loopm=0xff)
    check(st == [0, 2, 0], f"no track, every loop bit set: OURSTATE {st} want [0, 2, 0]")

print("CALL mode (HOT CUE AUTO LOAD off), the XDJ-1000MK2's blink (2026-11-11): a stored pad not called yet is lit (cue 3 /"
      " loop 1, held 4 / 5) in both phases; VAR_BLKMASK = stored & not loaded in the off phase (the 1 ms counter"
      " 0x0b31048c at 300..600, the MK2's), else 0; a change empties the unpack buffer (LAST = -1), none keeps it")
rnd = random.Random(29)
for bank in (0, 1):
    for region in (0x1e, 0x30, 0x32, 0x33):
        for _ in range(6):
            mask = rnd.randrange(1, 256)
            loaded = mask & rnd.randrange(256)
            loopm = rnd.randrange(256)
            for call in (0, 1):
                for blink in (0, 1, 299, 300, 301, 600):
                    off = call and blink >= 300
                    want_blk = (mask & ~loaded & 0xff) if off else 0
                    for prev in (want_blk, want_blk ^ 0x41):
                        o = {}
                        st, log = run(bank, region, mask, loaded, [1, 1, 1], loopm=loopm, call=call, blink=blink, blk=prev,
                                      last=7, out=o)
                        want = []
                        for p in range(4):
                            n = bank * 4 + p
                            lit = (loaded >> n) & 1 or (call and (mask >> n) & 1)
                            pressed, lp = int(region == 0x30 + p), (loopm >> n) & 1
                            want.append(((5 if pressed else 1) if lp else (4 if pressed else 3)) if lit else 2 * pressed)
                        grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
                        want_img = u16(SY['PADIMG'] + 2 * ((bank * 4 + 3) * 6 + want[3]))
                        want_last = 7 if prev == want_blk else 0xffffffff
                        check(st == want[:3] and all(grp.get(G[p]) == want[p] for p in range(3)) and
                              ('img', SY['ND'], want_img) in log and o['blk'] == want_blk and o['last'] == want_last,
                              f"call {call} blink {blink:#x} bank {bank} region {region:#x} mask {mask:#04x} loaded {loaded:#04x} "
                              f"loops {loopm:#04x} prev {prev:#04x}: OURSTATE {st} want {want[:3]}, D {want[3]}, BLKMASK "
                              f"{o['blk']:#x} want {want_blk:#x}, LAST {o['last']:#x} want {want_last:#x}")
for call in (0, 1):                               # no track: no blink, every pad empty; a stale mask is dropped
    o = {}
    st, log = run(0, 0x1e, 0xff, 0, [1, 1, 1], pstate=0, have=1, call=call, blink=450, blk=0x0f, last=7, out=o)
    check(st == [0, 0, 0] and o['blk'] == 0 and o['last'] == 0xffffffff,
          f"no track, CALL {call}: OURSTATE {st}, BLKMASK {o['blk']:#x} (stale 0x0f dropped), LAST {o['last']:#x}")

print("DELETE-CALL button = the XDJ-1000MK2's (2026-11-12, its builder FUN_0954ee50 / FUN_0953180c, measured): DELETE -CALL "
      "idle / held (DCIMG +0 / +1), DELETE mode red (+3 / +4), CALL mode CALL with its lit strip (+9 / +10); CALL mode "
      "ends by itself once no stored cue is off its pad")
for delmode, call, add in ((0, 0, 0), (1, 0, 3), (0, 1, 9)):
    for region in (0x1e, 0x35):
        o = {}
        st, log = run(0, region, 0xff, 0x0f, [1, 1, 1], call=call, delmode=delmode, out=o)
        pressed = int(region == 0x35)
        got = [a[2] for a in log if a[0] == 'img' and a[1] == SY['NDC']]
        check(got == [SY['DCIMG'] + add + pressed], f"DELETE {delmode} CALL {call} pressed {pressed}: image {got} want "
                                                     f"{SY['DCIMG'] + add + pressed}")
for mask, loaded, stays in ((0xff, 0x0f, 1), (0x0f, 0x0f, 0), (0x30, 0x30, 0), (0x30, 0x10, 1)):
    o = {}
    st, log = run(0, 0x1e, mask, loaded, [1, 1, 1], call=1, out=o)
    check(o['call'] == stays, f"CALL mode, stored {mask:#04x} loaded {loaded:#04x}: CALL mode {o['call']} want {stays}")

MS600, DCX, DCY = 0x0b31048c, 576, 264
def dc_seq(steps, pstate=3, mask=0x0f, loaded=0x0f, delmode=0, call=0):
    """steps: ('press'|'hold'|'release', ms counter value); returns [(delmode, callmode) after each step]"""
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    c.stubs[u32(SY['tw_origfn']) & 0x1fffffff] = lambda cc: None
    c.poke32(PSTATE, pstate); c.poke32(REGION_VAR, 0x1e); c.poke32(0x0ba371d4, 7)
    c.poke32(SY['VAR_BANK'], 0); c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded)
    c.poke32(SY['VAR_DELMODE'], delmode); c.poke32(SY['VAR_CALLMODE'], call)
    for v in ('VAR_RECLET', 'VAR_RECPEND', 'VAR_PRESSPEND', 'VAR_DCDIS'):
        c.poke32(SY[v], 0)
    res = []
    for kind, ms in steps:
        c.poke32(MS600, ms); c.steps = 0
        c.call(SY['touch_wrapper'], args=(0 if kind == 'release' else 1, DCX, DCY, 0), max_steps=20000)
        res.append((c.peek32(SY['VAR_DELMODE']), c.peek32(SY['VAR_CALLMODE'])))
    return res
tap = [('press', 100), ('hold', 120), ('hold', 160), ('release', 180)]
hold = [('press', 100)] + [('hold', m) for m in range(150, 601, 50)] + [('hold', 20), ('release', 40)]   # 541 ms
for name, kw, steps, want in (
        ('tap, cues on the pads', {}, tap, [(0, 0)] * 3 + [(1, 0)]),
        ('tap, every pad empty (AUTO LOAD off, none called)', dict(loaded=0), tap, [(0, 0)] * 4),
        ('tap, no track', dict(pstate=0), tap, [(0, 0)] * 4),
        ('hold 541 ms, nothing to call', {}, hold, [(0, 0)] * (len(hold) - 1) + [(1, 0)]),
        ('hold 541 ms, uncalled cues', dict(loaded=0x03), hold,
         [(0, 0)] * 10 + [(0, 1)] * (len(hold) - 10)),           # 500 ms at the hold step ms 600 (press 100)
        ('hold 541 ms, uncalled cues, no track', dict(loaded=0x03, pstate=0), hold, [(0, 0)] * len(hold)),
        ('press in DELETE mode, then hold 541 ms', dict(delmode=1, loaded=0x03), hold, [(0, 0)] * len(hold)),
        ('press in CALL mode, then hold 541 ms', dict(call=1, loaded=0x03), hold, [(0, 0)] * len(hold)),
        ('hold across the counter wrap: 550 -> 50 (102 ms) -> 449 (500 ms)', dict(loaded=0x03),
         [('press', 550), ('hold', 50), ('hold', 448), ('hold', 449), ('release', 460)], [(0, 0)] * 3 + [(0, 1)] * 2)):
    got = dc_seq(steps, **kw)
    check(got == want, f"DELETE-CALL {name}: (DELETE, CALL) after each step {got} want {want}")
got = dc_seq(tap, delmode=1) + dc_seq(tap)
check(got[3] == (0, 0) and got[7] == (1, 0), f"after a touch that left DELETE mode, the next tap enters it again {got}")

print("with an .EXT cue list, every cue deleted (mask 0)")
for stock in ([3, 3, 3], [4, 3, 0]):
    for region in (0x1e, 0x30, 0x32):
        st, log = run(0, region, 0, 0, stock, have=1)
        want = [2 * int(region == 0x30 + p) for p in range(3)]
        grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
        check(st == want and [grp.get(g) for g in G] == want,
              f"stock {stock} region {region:#x}: OURSTATE {st} want {want} (the stale stock A-C must not come back)")

print("track load: pads loaded from the deck's auto-load flag (descriptor 0x0b6c41e4 + 0x3c, MK2 way)")
TRKAUTO = 0x0b6c4220
for flag in (0, 1, 0x100):                       # only the byte counts (the load handler stores a byte)
    for mask in (0x0f, 0xf0, 0xff, 0x08):
        c = CPU(bytearray(APP))
        c.r[15] = 0x0fff0000
        for fn in (REFRESH, SY['paint_bars'] & 0x1fffffff, SETGRP, SETIMG):
            c.stubs[fn] = lambda cc: None
        c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
        c.poke32(SCREEN_VAR, 0x0cc00000); c.poke32(REGION_VAR, 0x1e)
        c.poke32(SY['VAR_BANK'], 0); c.poke32(SY['VAR_BANKPREV'], 0)
        c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_HAVEEXT'], 1); c.poke32(SY['VAR_LOADED'], 0x55); c.poke32(PSTATE, 0xb)
        c.poke32(SY['VAR_REBUILT'], 1); c.poke32(SY['VAR_EXTRA'], 0); c.poke32(TRKAUTO, flag)
        c.call(SY['ui_wrapper'], max_steps=200000)                 # the load refresh decides at once (flag set before)
        auto = flag & 0xff
        cache = [c.rb(SY['SLOTCUE'] + s) for s in range(3)]
        want_cache = [s if auto and mask >> s & 1 else 0xff for s in range(3)]
        cache_ok = (GONE_SEED and RET.skip()) or cache == want_cache      # no seed in this app
        check(c.peek32(SY['VAR_LOADED']) == (mask if auto else 0) and cache_ok and c.peek32(SY['VAR_EXTRA']) == 0,
              f"flag {flag:#x} mask {mask:#04x}: loaded {c.peek32(SY['VAR_LOADED']):#x}, slot cache {cache} want {want_cache}")

print("without one (stock pad states: 0..4 as they are, >= 5 empty)")
for stock in ([0, 0, 0], [3, 4, 0], [2, 3, 5], [4, 4, 4], [1, 0, 2], [5, 6, 7], [17, 9, 4], [8, 0x80000000, 0xffffffff]):
    for region in (0x1e, 0x31):
        st, log = run(0, region, 0, 0, stock)
        want = [v if v < 5 else 0 for v in stock]
        grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
        check(st == want and [grp.get(g) for g in G] == want,
              f"stock {stock} region {region:#x}: OURSTATE {st} want {want}, groups {[grp.get(g) for g in G]}")

print("VAR_HAVEEXT 1 from boot (2026-11-30, audit T5-16c, lead HC4-18): the image word, not poked; the first load after boot "
      "(player state 0xb 'loading', before the stub's deck list): the 8-cue model's states, never the stock array")
check(u32(SY['VAR_HAVEEXT']) == 1, f"the image's VAR_HAVEEXT {SY['VAR_HAVEEXT']:#x} = 1 (was 0 until the first deck list)")
# every pad A..H held, both banks (the first-load pad logic holds for all pads A - H, not only the A-C groups)
for bank in (0, 1):
    for region in (0x1e, 0x30, 0x31, 0x32, 0x33, 0x34):
        st, log = run(bank, region, 0, 0, [3, 3, 3], have='image', pstate=0xb)
        want = [2 * int(region == 0x30 + p) for p in range(3)]
        grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
        st_d = 2 * int(region == 0x33)
        want_img = u16(SY['PADIMG'] + 2 * ((bank * 4 + 3) * 6 + st_d))
        check(st == want and [grp.get(g) for g in G] == want and ('img', SY['ND'], want_img) in log,
              f"loading, bank {bank}, stock array [3, 3, 3], region {region:#x}: OURSTATE {st} want {want} (a held empty "
              f"pad pressed, 2), groups {[grp.get(g) for g in G]}, pad {'DH'[bank]} image state {st_d}")

print("no track loaded (XDJ-1000MK2): empty pads with their pressed state, A-C included")
for bank in (0, 1):
    for region in (0x1e, 0x30, 0x31, 0x32, 0x33, 0x34):
        for mask, loaded, have, stock in ((0, 0, 0, [0, 0, 0]), (0xff, 0xff, 1, [3, 4, 3]), (0x0f, 0x05, 0, [1, 2, 5])):
            st, log = run(bank, region, mask, loaded, stock, have=have, pstate=0)
            want = [2 * int(region == 0x30 + p) for p in range(3)]
            grp = {r5: r6 for k, *a in log if k == 'grp' for r5, r6 in [a]}
            st_d = 2 * int(region == 0x33)
            want_img = u16(SY['PADIMG'] + 2 * ((bank * 4 + 3) * 6 + st_d))
            check(st == want and [grp.get(g) for g in G] == want and ('img', SY['ND'], want_img) in log,
                  f"bank {bank} region {region:#x} mask {mask:#04x} have {have}: OURSTATE {st} want {want}, D image state {st_d}")


def touch(pstate, x, mask=0, loaded=0):
    c = CPU(bytearray(APP))
    c.r[15] = 0x0fff0000
    orig = []
    c.stubs[u32(SY['tw_origfn']) & 0x1fffffff] = lambda cc: orig.append(1)
    c.poke32(PSTATE, pstate); c.poke32(REGION_VAR, 0x1e); c.poke32(0x0ba371d4, 7)
    c.poke32(SY['VAR_BANK'], 0); c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded)
    for v in ('VAR_DELMODE', 'VAR_CALLMODE', 'VAR_RECLET', 'VAR_RECPEND', 'VAR_PRESSPEND'):
        c.poke32(SY[v], 0)
    c.call(SY['touch_wrapper'], args=(1, x, 264, 0), max_steps=20000)
    return c.peek32(REGION_VAR), c.peek32(SY['VAR_RECLET']), c.peek32(SY['VAR_RECPEND']), c.peek32(SY['VAR_PRESSPEND']), orig


print("touch: no track = the pressed state only (no record queued into the letter)")
for pad, x in enumerate((156, 240, 325, 409)):
    reg, rl, rp, pp, orig = touch(0, x)
    check(reg == 0x30 + pad and rl == 0 and rp == 0 and pp == 0 and not orig,
          f"pad {pad} no track: region {reg:#x}, record letter {rl}, record pending {rp}, press pending {pp}")
    reg, rl, rp, pp, orig = touch(3, x)
    check(reg == 0x30 + pad and rl == pad + 1 and rp != 0, f"pad {pad} with a track, empty: records (letter {rl}, pending {rp})")
    reg, rl, rp, pp, orig = touch(0, x, mask=0xff, loaded=0xff)
    check(reg == 0x30 + pad and rl == 0 and pp == 0, f"pad {pad} no track, stale lit mask: no jump (press pending {pp})")

print("BEAT LOOP pads without a track (loop_fix, after the GUI state copy)")
check(u32(LOOPFIX_LIT) == SY['loop_fix'], f"0x08dc8d9c -> loop_fix {SY['loop_fix']:#x}")


def loopfix(pstate, region, pad, states):
    c = CPU(bytearray(APP))
    c.r[15] = 0x0fff0000
    got = []
    c.stubs[UNLOCK] = lambda cc: got.append(cc.r[4])
    c.poke32(PSTATE, pstate); c.poke32(REGION_VAR, region); c.poke32(LOOPPAD, pad)
    for k, v in enumerate(states):
        c.poke32(LOOPST + 4 * k, v)
    c.call(SY['loop_fix'], args=(0x5a5a1234,), max_steps=2000)
    return [c.peek32(LOOPST + 4 * k) for k in range(6)], got


for region in (0x1e, 0x16, 0x30):
    for pad in range(6):
        for base in (0, 4):
            st, got = loopfix(0, region, pad, [base + 1] * 6)
            want = [base + (2 if region == 0x16 and k == pad else 0) for k in range(6)]
            check(st == want and got == [0x5a5a1234], f"no track, region {region:#x}, pad {pad}, mode +{base}: {st} want {want}, unlock {got}")
for states in ([0, 2, 3, 0, 0, 0], [4, 6, 7, 1, 5, 0]):
    st, got = loopfix(3, 0x16, 1, states)
    check(st == states and got == [0x5a5a1234], f"with a track: stock states kept {st}")
    st, got = loopfix(0, 0x16, 1, states)
    want = [v if v & 3 != 1 else (v - 1) + (2 if k == 1 else 0) for k, v in enumerate(states)]
    check(st == want, f"no track: only the greyed states change {st} want {want}")

# ------------------------------------------------------------------------------------------------
print("track load (audit T3-4): the mask is read AFTER the load flag is consumed - a mask the deck task finished in "
      "between is the one decided on; the stub builds the mask in a register and stores it once (no half-built mask)")
for flag in (0, 1):
    for old_m, new_m in ((0x0f, 0xf0), (0xff, 0x01), (0x00, 0x81)):
        c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
        for fn in (REFRESH, SY['paint_bars'] & 0x1fffffff, SETGRP, SETIMG):
            c.stubs[fn] = lambda cc: None
        c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
        c.poke32(SCREEN_VAR, 0x0cc00000); c.poke32(REGION_VAR, 0x1e); c.poke32(PSTATE, 3)
        c.poke32(SY['VAR_BANK'], 0); c.poke32(SY['VAR_BANKPREV'], 0); c.poke32(SY['VAR_HAVEEXT'], 1)
        c.wb(SY['VAR_MASK'], old_m); c.poke32(SY['VAR_LOADED'], 0x55); c.poke32(SY['VAR_REBUILT'], 1)
        c.poke32(SY['VAR_EXTRA'], 0); c.poke32(0x0b6c4220, flag)
        _w = c.write
        def w(a, n, v, c=c, _w=_w, new_m=new_m):
            _w(a, n, v)
            if c.phys(a) == SY['VAR_REBUILT'] & 0x1fffffff and v == 0:
                c.wb(SY['VAR_MASK'], new_m)          # the deck task's stub finished the next track's mask right then
        c.write = w
        c.call(SY['ui_wrapper'], max_steps=200000)
        check(c.peek32(SY['VAR_LOADED']) == (new_m if flag else 0),
              f"auto-load {flag}, mask {old_m:#04x} -> {new_m:#04x} when the flag is taken: LOADED "
              f"{c.peek32(SY['VAR_LOADED']):#x} want {new_m if flag else 0:#x}")
SRC_SLOTS, LX = 0x0ba2a52c, SY['LINKEXT']
for t, (slots, ext) in enumerate(((((1, 338, 0), None, (3, 80338, 1)), ((4, 96338, 0), None, None, None, (8, 240339, 1))),
                                  ((None, None, None), (None,) * 5),
                                  (((1, 1, 1), (2, 2, 0), (3, 3, 0)), ((4, 4, 0), (5, 5, 1), (6, 6, 0), (7, 7, 0), (8, 8, 0))))):
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    c.stubs[SY['col_link'] & 0x1fffffff] = lambda cc: None
    for i, sl in enumerate(slots):
        c.poke32(SRC_SLOTS + 0x38 * i, 0xffffffff if sl is None else (sl[0] << 16 | 4 | sl[2]))
        if sl:
            c.poke32(SRC_SLOTS + 0x38 * i + 4, sl[1])
    for k, e in enumerate(ext):
        c.poke32(LX + 0x38 * k, 0xffffffff if e is None else (e[0] << 16 | 4 | e[2]))
        if e:
            c.poke32(LX + 0x38 * k + 4, e[1])
    c.wb(SY['VAR_MASK'], 0x5a); c.poke32(SY['VAR_P8'], 1)
    sp = 0x0fff0000
    c.poke32(sp, 0x00010300 + t); c.poke32(sp + 4, 0x40 + t)            # the deck-list builder's key (its frame)
    seen = {}
    c.stubs[SY['HOOK_RESUME']] = lambda cc: seen.update(sp=cc.r[15], r8=cc.r[8], r9=cc.r[9])
    c.r[8], c.r[9] = 0x88888888, 0x99999999
    c.call(SY['stub'], max_steps=20000)
    mw = [(i, v) for i, (a_, n_, v) in enumerate(c.writes) if a_ == SY['VAR_MASK'] & 0x1fffffff]
    msw = [i for i, (a_, n_, v) in enumerate(c.writes) if SY['MSTAB'] & 0x1fffffff <= a_ < (SY['MSTAB'] & 0x1fffffff) + 32]
    rbw = [i for i, (a_, n_, v) in enumerate(c.writes) if a_ == SY['VAR_REBUILT'] & 0x1fffffff]
    want = sum(1 << (e[0] - 1) for e in slots + ext if e)
    check(len(mw) == 2 and mw[0][1] == 0 and mw[1][1] == want and all(i < mw[1][0] for i in msw) and rbw and
          rbw[0] > mw[1][0] and c.peek32(SY['VAR_MODELKEY']) == 0x00010300 + t and
          c.peek32(SY['VAR_MODELKEY'] + 4) == 0x40 + t and seen == dict(sp=sp, r8=0x88888888, r9=0x99999999),
          f"stub {t}: VAR_MASK writes {[(i, hex(v)) for i, v in mw]} (0, then {want:#x} once, after every MSTAB write, "
          f"before VAR_REBUILT), VAR_MODELKEY {c.peek32(SY['VAR_MODELKEY']):#x}/{c.peek32(SY['VAR_MODELKEY'] + 4):#x}, "
          f"resume {seen}")

# LIFECYCLE of the MK2 markers' lower rows (Tweaks stage 14 mk_lowm, when that stage is in
# this app: its syms beside this stage's): the deck task's stub builds a track's model (VAR_MASK, VAR_REBUILT) and NO PERFORM
# refresh runs (a boot load, a load with PERFORM closed): mk_lowm must already give the pads the next refresh will decide
# (auto-load byte set: VAR_MASK, clear: none), not VAR_MASK & the stale VAR_LOADED (the emulator's S0: 0 -> no lower row);
# then ui_wrapper decides and mk_lowm, now settled, gives VAR_MASK & VAR_LOADED - the same letters. The hook path (the 8
# Hot Cue Preload builds' CO_PEEK) is the DSP mod's verify_carry.py; here VAR_COHOOK is 0
_s14 = os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 's14_markers.bin.syms.json')
S14 = json.load(open(_s14)) if os.path.exists(_s14) else None
LOWM = S14['labels'].get('mk_lowm') if S14 and S14.get('LOWROW') and S14.get('PEND') else None
if LOWM:
    print("lower-row presence lifecycle (stage 14 mk_lowm %#x): the stub runs, no PERFORM refresh, then one" % LOWM)
    check(S14['PEND']['REBUILT'] == SY['VAR_REBUILT'] and S14['PEND']['COHOOK'] == SY['VAR_COHOOK'] and
          S14['LOADED'] == SY['VAR_LOADED'] and S14['MASK'] == SY['VAR_MASK'] and S14['HAVE'] == SY['VAR_HAVEEXT'] and
          S14['PEND']['TRKAUTO'] == u32(SY['ui_trkauto']), f"stage 14's mk_lowm words = this stage's ({S14['PEND']})")
    for t, (slots, ext) in enumerate(((((1, 338, 0), (2, 9000, 1), (3, 80338, 1)), ((4, 96338, 0), (5, 1, 1), (6, 2, 0), (7, 3, 0), (8, 240339, 1))),
                                      (((1, 338, 0), None, (3, 80338, 1)), ((4, 96338, 0), None, None, None, (8, 240339, 1))),
                                      ((None, None, None), (None,) * 5))):
        for flag in (0, 1, 0x81):
            for stale in (0x00, 0xff, 0x24):
                c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
                c.stubs[SY['col_link'] & 0x1fffffff] = lambda cc: None
                for i, sl in enumerate(slots):
                    c.poke32(SRC_SLOTS + 0x38 * i, 0xffffffff if sl is None else (sl[0] << 16 | 4 | sl[2]))
                    if sl:
                        c.poke32(SRC_SLOTS + 0x38 * i + 4, sl[1])
                for k, e in enumerate(ext):
                    c.poke32(LX + 0x38 * k, 0xffffffff if e is None else (e[0] << 16 | 4 | e[2]))
                    if e:
                        c.poke32(LX + 0x38 * k + 4, e[1])
                c.poke32(SY['VAR_P8'], 1); c.poke32(SY['VAR_HAVEEXT'], 1); c.poke32(SY['VAR_LOADED'], stale)
                c.poke32(SY['VAR_REBUILT'], 0); c.poke32(0x0b6c4220, flag)
                c.poke32(0x0fff0000, 0x00010300 + t); c.poke32(0x0fff0004, 0x40 + t)
                c.stubs[SY['HOOK_RESUME']] = lambda cc: None
                c.call(SY['stub'], max_steps=20000)
                mask = c.rb(SY['VAR_MASK'])
                n0 = len(c.writes)
                for i in range(2, 15):
                    c.r[i] = 0x5e000000 + i
                p1 = c.call(LOWM, max_steps=2000)
                k1 = all(c.r[i] == 0x5e000000 + i for i in range(2, 15))
                w1 = [w for w in c.writes[n0:] if not 0x0ff00000 <= w[0] < 0x10000000]
                l1, r1 = c.peek32(SY['VAR_LOADED']), c.peek32(SY['VAR_REBUILT'])
                for fn in (REFRESH, SY['paint_bars'] & 0x1fffffff, SETGRP, SETIMG):
                    c.stubs[fn] = lambda cc: None
                c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
                c.poke32(SCREEN_VAR, 0x0cc00000); c.poke32(REGION_VAR, 0x1e); c.poke32(PSTATE, 3)
                c.poke32(SY['VAR_BANK'], 0); c.poke32(SY['VAR_BANKPREV'], 0); c.poke32(SY['VAR_EXTRA'], 0)
                c.call(SY['ui_wrapper'], max_steps=200000)
                dec = mask & c.peek32(SY['VAR_LOADED'])
                p2 = c.call(LOWM, max_steps=2000)
                want = mask if flag else 0
                check(r1 == 1 and l1 == stale and p1 == want == dec and p2 == dec and k1 and not w1,
                      f"track {t} (mask {mask:#x}), auto-load {flag:#x}, stale VAR_LOADED {stale:#x}: after the stub alone "
                      f"mk_lowm {p1:#x} (want {want:#x}), the refresh decides {dec:#x}, mk_lowm after it {p2:#x}; registers "
                      f"{k1}, writes {w1[:2]}")

print("hot cue carry-over hook (VAR_COHOOK, 0 in this stage; the 8 Hot Cue Preload builds' transplant sets it): this "
      "stage's calls (r4 = op, r5.. its arguments) and its use of the answers - a stub hook here (the DSP mod's "
      "verify_carry.py runs the real one with this code)")
check(APP[SY['VAR_COHOOK'] - B:SY['VAR_COHOOK'] - B + 4] == bytes(4) and
      APP[SY['VAR_FOREIGN'] - B:SY['VAR_FOREIGN'] - B + 4] == bytes(4), "VAR_COHOOK / VAR_FOREIGN 0 in the image")
HOOKA = 0x0c9f0000


def hook_on(c, answers, log):
    c.poke32(SY['VAR_COHOOK'], HOOKA)

    def h(cc):
        op = cc.r[4]
        log.append((op, cc.r[5], cc.r[6]))
        a = answers.get(op)
        r0, r1 = a(cc) if callable(a) else (a if a is not None else (cc.r[5], cc.r[6]))
        for i in range(2, 8):
            cc.r[i] = 0xdead0000 + i                    # a real hook may clobber r0..r7
        cc.r[0], cc.r[1] = r0 & 0xffffffff, r1 & 0xffffffff
    c.stubs[HOOKA] = h


def run_h(answers, bank=0, region=0x1e, mask=0, loaded=0, call=0, loopm=0, rebuilt=0, flag=0, foreign=0):
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    log, gl = [], []
    hook_on(c, answers, log)
    c.stubs[REFRESH] = lambda cc: None
    c.stubs[SY['paint_bars'] & 0x1fffffff] = lambda cc: None
    c.stubs[SETGRP] = lambda cc: gl.append(('grp', cc.r[5], cc.r[6]))
    c.stubs[SETIMG] = lambda cc: gl.append(('img', cc.r[5], cc.r[6]))
    c.stubs[GETNODE] = lambda cc: setattr(cc, 'r', [0] + cc.r[1:])
    c.poke32(SCREEN_VAR, 0x0cc00000); c.poke32(REGION_VAR, region); c.poke32(PSTATE, 3)
    c.poke32(SY['VAR_BANK'], bank); c.poke32(SY['VAR_BANKPREV'], bank); c.poke32(SY['VAR_HAVEEXT'], 1)
    c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded); c.wb(SY['VAR_LOOPMASK'], loopm)
    c.poke32(SY['VAR_CALLMODE'], call); c.poke32(SY['VAR_DELMODE'], 0); c.poke32(SY['VAR_FOREIGN'], foreign)
    c.poke32(SY['VAR_REBUILT'], rebuilt); c.poke32(SY['VAR_EXTRA'], 0); c.poke32(0x0b6c4220, flag)
    for i in range(8, 15):
        c.r[i] = 0x5e000000 + i
    c.call(SY['ui_wrapper'], max_steps=200000)
    return c, log, gl


rnd = random.Random(1113)
for _ in range(40):
    bank, call = rnd.randrange(2), rnd.randrange(2)
    mask, loaded, loopm = rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)
    lit, lp = rnd.randrange(256), rnd.randrange(256)
    region = rnd.choice((0x1e, 0x30, 0x31, 0x32, 0x33))
    c, log, gl = run_h({6: (lit, lp)}, bank=bank, region=region, mask=mask, loaded=loaded, call=call, loopm=loopm)
    st = [c.peek32(OUR + 4 * p) for p in range(3)]
    want = []
    for p in range(4):
        n = bank * 4 + p
        l_, pr_, l2 = (lit >> n) & 1, int(region == 0x30 + p), (lp >> n) & 1
        want.append(((5 if pr_ else 1) if l2 else (4 if pr_ else 3)) if l_ else 2 * pr_)
    want_img = u16(SY['PADIMG'] + 2 * ((bank * 4 + 3) * 6 + want[3]))
    g6 = [e for e in log if e[0] == 6]
    check(g6 == [(6, loaded | (mask if call else 0), loopm)] and st == want[:3] and ('img', SY['ND'], want_img) in gl and
          all(c.r[i] == 0x5e000000 + i for i in range(8, 15)),
          f"CO_GUI bank {bank} CALL {call} mask {mask:#x} loaded {loaded:#x} loops {loopm:#x}: hook got {g6} want "
          f"{[(6, loaded | (mask if call else 0), loopm)]}; pads from its lit {lit:#x} / loop {lp:#x}: {st} + D {want[3]}")
for flag, auto_ans in ((0, None), (1, 1), (1, 0), (0x81, 1)):
    for mask, keep in ((0x0f, 0x05), (0xff, 0x00), (0x30, 0x30)):
        ans = {1: (keep, 0)}
        if auto_ans is not None:
            ans[2] = (auto_ans, 0)
        c, log, gl = run_h(ans, mask=mask, loaded=0x55, rebuilt=1, flag=flag)
        ops = [e[0] for e in log]
        l1 = [e for e in log if e[0] == 1]
        l2 = [e for e in log if e[0] == 2]
        decided = (auto_ans if auto_ans is not None else flag & 0xff)
        want_l = mask if decided else keep
        sl = [c.rb(SY['SLOTCUE'] + k) for k in range(3)]
        check(ops[:3] == [1, 2, 6] and l1 == [(1, mask, l1[0][2] if l1 else 0)] and l2[0][1] & 0xff == flag & 0xff and
              l2[0][2] == mask and c.peek32(SY['VAR_LOADED']) == want_l and c.peek32(SY['VAR_REBUILT']) == 0 and
              c.peek32(SY['VAR_EXTRA']) == 0 and (decided or (GONE_SEED and RET.skip()) or sl == [0xff] * 3),
              f"load, flag {flag:#x}, CO_LOAD keeps {keep:#x}, CO_AUTO answers {auto_ans}: ops {ops[:3]}, CO_LOAD r5 "
              f"{l1[0][1] if l1 else None:#x}, CO_AUTO r5/r6 {l2[0][1] if l2 else 0:#x}/{l2[0][2] if l2 else 0:#x}, "
              f"LOADED {c.peek32(SY['VAR_LOADED']):#x} want {want_l:#x}")
# paint_bars: CO_COL gets get_colours' words (ST+0x10) and COLTAB is made from the words it answers
if SY.get('COLOR_GET'):
    def rgb565(w):
        return 0 if not w else ((w >> 16 & 0xf8) << 8) | ((w >> 8 & 0xfc) << 3) | ((w & 0xf8) >> 3)
    for t in range(6):
        r_ = random.Random(t)
        stw = [r_.choice((0, 0x80ff0000, 0x8000ff00, 0x80123456)) for _ in range(8)]
        show = [r_.choice((0, 0x800000ff, 0x80ffffff, 0x80abcdef)) for _ in range(8)]
        c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
        log = []
        SHOWA = 0x0c9e0000
        for k in range(8):
            c.poke32(SHOWA + 4 * k, show[k])
        hook_on(c, {3: (SHOWA, 0)}, log)
        def gc(cc, stw=stw):
            for k in range(8):
                cc.poke32(cc.r[12] + 0x10 + 4 * k, stw[k])
        c.stubs[SY['COLOR_GET'] & 0x1fffffff] = gc
        for k in range(8):
            c.write(SY['COLTAB'] + 2 * k, 2, 0x1234)
        c.poke32(SY['HZ_LAST'], 9)
        for i in range(8, 15):
            c.r[i] = 0x5e000000 + i
        c.call(SY['paint_bars'], max_steps=20000)
        got = [c.read(SY['COLTAB'] + 2 * k, 2) for k in range(8)]
        check(log == [(3, SY['COLOR_ST'] + 0x10, log[0][2] if log else 0)] and got == [rgb565(w) for w in show] and
              c.peek32(SY['HZ_LAST']) == 0xffffffff and all(c.r[i] == 0x5e000000 + i for i in range(8, 15)),
              f"CO_COL {t}: r5 {log[0][1] if log else None} want ST+0x10 {SY['COLOR_ST'] + 0x10:#x}; COLTAB "
              f"{[hex(x) for x in got]} want the hook's words {[hex(rgb565(w)) for w in show]}")


def touch_h(answer, x, mode=None, mask=0x01, loaded=0x00, foreign=0):
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    log, ej = [], []
    hook_on(c, {4: (answer, 0)}, log)
    c.stubs[u32(SY['tw_origfn']) & 0x1fffffff] = lambda cc: None
    c.stubs[SY['eng_jump'] & 0x1fffffff] = lambda cc: (ej.append(cc.r[4]), cc.r.__setitem__(0, cc.r[4]))
    c.poke32(PSTATE, 3); c.poke32(REGION_VAR, 0x1e); c.poke32(0x0ba371d4, 7)
    c.poke32(SY['VAR_BANK'], 0); c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded)
    c.poke32(SY['VAR_FOREIGN'], foreign)
    for v in ('VAR_DELMODE', 'VAR_CALLMODE', 'VAR_RECLET', 'VAR_RECPEND', 'VAR_PRESSPEND', 'VAR_DCDIS'):
        c.poke32(SY[v], 0)
    if mode:
        c.poke32(SY[mode], 1)
    c.call(SY['touch_wrapper'], args=(1, x, 264, 0), max_steps=20000)
    return c, log, ej


for pad, x in enumerate((156, 240, 325, 409)):
    for mode in (None, 'VAR_DELMODE', 'VAR_CALLMODE'):
        c, log, ej = touch_h(0, x, mode=mode, mask=0xff, loaded=0xff)
        check(log == [(4, pad, log[0][2] if log else 0)] and not ej and c.peek32(SY['VAR_PRESSPEND']) == 0 and
              c.peek32(SY['VAR_RECPEND']) == 0 and c.peek32(SY['VAR_LOADED']) == 0xff and c.rb(SY['VAR_MASK']) == 0xff,
              f"CO_TOUCH pad {pad} {mode or 'normal'} answers 0: nothing (no press, record, delete) - {log}, {ej}")
        c, log, ej = touch_h(1, x, mode=mode, mask=0, loaded=0)
        check(ej == [pad] and c.peek32(SY['VAR_PRESSPEND']) == 1 and c.rb(SY['VAR_PRESSSLOT']) == pad,
              f"CO_TOUCH pad {pad} {mode or 'normal'} answers 1: the press (eng_jump({pad}), queued) whatever the pad "
              f"holds - {ej}")
    c, log, ej = touch_h(-1, x, mask=0, loaded=0)
    check(not ej and c.peek32(SY['VAR_RECLET']) == pad + 1 and c.peek32(SY['VAR_RECPEND']) != 0,
          f"CO_TOUCH pad {pad} answers -1, empty pad: this stage's dispatch (records)")
    c, log, ej = touch_h(-1, x, mask=0xff, loaded=0xff)
    check(ej == [pad] and c.peek32(SY['VAR_PRESSPEND']) == 1, f"CO_TOUCH pad {pad} answers -1, loaded: the press")
# DELETE-CALL release: a pad holding another track's cue (VAR_FOREIGN) counts as a held cue (MK2 FUN_09484062)
for loaded, foreign, want in ((0, 0, 0), (0, 0x10, 1), (0x01, 0, 1), (0, 0x80, 1)):
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    c.stubs[u32(SY['tw_origfn']) & 0x1fffffff] = lambda cc: None
    c.poke32(PSTATE, 3); c.poke32(REGION_VAR, 0x35); c.poke32(0x0ba371d4, 7)
    c.poke32(SY['VAR_LOADED'], loaded); c.poke32(SY['VAR_FOREIGN'], foreign)
    for v in ('VAR_DELMODE', 'VAR_CALLMODE', 'VAR_DCDIS'):
        c.poke32(SY[v], 0)
    c.call(SY['touch_wrapper'], args=(0, 576, 264, 0), max_steps=20000)
    check(c.peek32(SY['VAR_DELMODE']) == want, f"DELETE-CALL tap, loaded {loaded:#x} carried {foreign:#x}: DELETE mode "
                                               f"{c.peek32(SY['VAR_DELMODE'])} want {want}")
# rec_send (the P8 path): CO_REC gets the letter and its record; 0 = another track's (the model untouched), 1 = the model's
MSG = 0x0c800000
for letter in (0, 3, 7):
    for ans in (0, 1):
        c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
        log = []
        hook_on(c, {5: (ans, 0)}, log)
        c.poke32(SY['VAR_P8'], 1)
        c.wb(SY['VAR_MASK'], 0x00); c.poke32(SY['VAR_LOADED'], 0); c.wb(SY['VAR_LOOPMASK'], 0)
        for k in range(8):
            c.poke32(SY['MSTAB'] + 4 * k, 0x1000 + k)
        c.poke32(MSG + 0x70, (letter + 1) << 16 | 4 | 1); c.poke32(MSG + 0x74, 123456)
        seen = {}
        c.stubs[SY['REC_NEXT'] & 0x1fffffff] = lambda cc: seen.update(r4=cc.r[4], r5=cc.r[5], r6=cc.r[6], r7=cc.r[7])
        c.r[6], c.r[7] = 0x66666666, 0x77777777
        for i in range(8, 15):
            c.r[i] = 0x5e000000 + i
        c.call(SY['rec_send'], (0x32, MSG), max_steps=4000)
        upd = c.peek32(SY['MSTAB'] + 4 * letter) == 123456 and c.rb(SY['VAR_MASK']) == 1 << letter and \
            c.peek32(SY['VAR_LOADED']) == 1 << letter and c.rb(SY['VAR_LOOPMASK']) == 1 << letter
        untouched = c.peek32(SY['MSTAB'] + 4 * letter) == 0x1000 + letter and c.rb(SY['VAR_MASK']) == 0 and \
            c.peek32(SY['VAR_LOADED']) == 0 and c.rb(SY['VAR_LOOPMASK']) == 0
        check(log == [(5, letter, MSG + 0x70)] and (upd if ans else untouched) and
              seen == dict(r4=0x32, r5=MSG, r6=0x66666666, r7=0x77777777) and
              all(c.r[i] == 0x5e000000 + i for i in range(8, 15)),
              f"CO_REC letter {letter} answers {ans}: {log}, model {'updated' if upd else 'untouched' if untouched else '?'}, "
              f"the send goes on {seen}")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED") + RET.note('slot-cache checks'))
sys.exit(1 if fails else 0)
