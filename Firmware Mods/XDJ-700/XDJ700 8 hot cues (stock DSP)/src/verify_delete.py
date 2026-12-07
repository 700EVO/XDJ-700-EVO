"""Unit-test the DELETE path of the 2x4 build (hc4.s del_cue / del_chk / del_send + build_hc4.py) on the SH-4 interpreter.

A delete posts deck cmd 0x7d7; the deck processor FUN_08d80a6c forwards it to the DB task (cmd 0x407, written to the
stick's ANLZ .DAT / .EXT) only when FUN_08d93fc6 reports that the deck held a record of the entry's slot (slots 1..3).
Without del_chk, after A-C were deleted the D-H deletes were dropped there and never reached the stick; a letter in no
DSP slot also dropped the record of whatever cue sat in the LRU slot.
  * literal: 0x08d817e8 (loaded only at 0x08d816b0, the 0x7d7 hot != 0 branch) -> del_chk
  * del_chk: calls FUN_08d93fc6 with r4..r6 unchanged; returns its r0 outside our deletes, 1 during one (VAR_DELLET set)
  * del_cue: letter in DSP slot s -> entry hot s + 1 and SLOTCUE[s] emptied; in no slot -> hot 4 (no deck record touched);
    VAR_DELLET = letter + 1, ms / half-frames from MSTAB (half-frames = ms * 150 // 1000, the stock cue service's
    FUN_08cfb754 rule; P8 cases also at the 20-ms edges up to 397 h), MSTAB / present / loaded
    bits cleared, 0x7d7 posted
  * del_send: rewrites the entry's hot number to the letter (one-shot) and continues to the send thunk
P8: the 8 Hot Cue Preload builds (route B; the DSP mod's own8 sets VAR_P8 = 1 and puts the deck
processor's two literals back to stock) give every letter its own deck slot, and record / delete take hc4's P8 branches:
  * rec_cue: VAR_RECLET = VAR_RECPEND = letter + 1, VAR_RECWAIT 0, the LRU (SLOTCUE / SLOTUSE / SLOTCTR) untouched; rec_pump
    then calls the record request FUN_08d39940(hot = letter + 1)
  * rec_send: the entry keeps the deck's hot number; MSTAB[letter] = the recorded ms, the letter present and loaded,
    VAR_RECLET cleared, its COLCACHE slot cleared (a REC over a stored pad not called yet must not keep the
    overwritten cue's colour; COLPEND is rc_hook's, after), on to REC_NEXT (the HOT CUE COLOR stage's record hook)
  * del_cue: posts 0x7d7 with hot letter + 1, ms and half-frames, VAR_DELLET and the LRU untouched, the model and the
    letter's COLCACHE / COLPEND slot cleared
These run on every app (VAR_P8 poked to 1 where it reads 0). On a P8 build (VAR_P8 reads 1: the dsp / dspcpu final with
the stage-2 syms) the non-P8 cases (del_chk / del_send hooked, the LRU branch of del_cue) are skipped and the deck
processor's literals must be the stock ones.
On a dsp / dspcpu app whose own symbols (<app>.syms.json 'retired') say the DSP mod's stage 20
folded the VAR_P8 gates of rec_pump / rec_send / rs_gate / the stub and zero-filled their stock-DSP code (hc4_retired.py),
the stock-DSP cases of those (VAR_P8 poked 0: rec_pump's refused tail, rec_send's rs_stock, rs_gate's and the stub's D..H
loop-bit clamp) are skipped and counted on the last line; on every other app (full, no8hc, flac, stage 2) they all run.
usage: verify_delete.py <app> <app>.syms.json
"""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
from hc4_retired import Retired

class _Pin:
    """Expected stock bytes kept as length + SHA-256 only: equal to exactly those bytes"""
    def __init__(self, n, h): self.n, self.h = n, h
    def __len__(self): return self.n
    def __eq__(self, o):
        import hashlib as _h
        return isinstance(o, (bytes, bytearray, memoryview)) and len(o) == self.n and _h.sha256(bytes(o)).hexdigest() == self.h
    __hash__ = None



B = 0x08000000
APP = open(sys.argv[1], 'rb').read()
SY = json.load(open(sys.argv[2]))
# the stock-DSP code stage 20 removed from this app (none on full / no8hc / flac / stage 2)
RET = Retired(sys.argv[1], APP)
GONE_RP = RET.gone(SY['rp_fire'] + 0x18, SY['rp_fire'] + 0x1c, SY['rp_pop'])          # rec_pump: gate + refused tail
GONE_RS = (RET.gone(SY['rec_send'] + 0xc, SY['rs_stock'], SY['rs_chk']) and            # rec_send: gate + rs_stock,
           RET.gone(SY['rs_gate'], SY['rs_gate'] + 6, SY['rs_pop']))                   # rs_gate's &7 clamp
GONE_SL = RET.gone(SY['sl_link'] + 0xc, SY['sl_link'] + 0x10, SY['sl_lpok'])           # the stub's &7 clamp
# hot cue carry-over: on an 8 Hot Cue Preload build the DSP mod's transplant sets VAR_COHOOK (its co_hook);
# the cases here test this stage's own paths, so the hook goes back to 0 (the DSP mod's verify_carry.py runs it with them)
_ch = SY.get('VAR_COHOOK')
if _ch and int.from_bytes(APP[_ch - 0x08000000:_ch - 0x08000000 + 4], 'little'):
    APP = APP[:_ch - 0x08000000] + bytes(4) + APP[_ch - 0x08000000 + 4:]
    print("VAR_COHOOK set (the DSP mod's carry-over hook): 0 here - verify_carry.py runs it")
DELCHK_LIT, DELCHK_LOAD, DELCHK_FN = 0x08d817e8, 0x08d816b0, 0x08d93fc6
DEL_SEND_LIT, SEND_THUNK = 0x08d81adc, 0x08cfbd54
MEMSET, POSTER, TRACKKEY = 0x08e1d954, 0x08d31618, 0x0b6c41e4
u16 = lambda a: struct.unpack_from('<H', APP, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', APP, a - B)[0]
total = fails = 0


def check(c, m):
    global total, fails
    total += 1
    if not c:
        fails += 1
        print("  FAIL:", m)


def cpu():
    c = CPU(bytearray(APP))
    c.r[15] = 0x0fff0000
    return c


REC_SEND_LIT, F_REC, BUSY = 0x08d90ef0, 0x08d39940, 0x0b310424
P8_BUILD = u32(SY['VAR_P8']) == 1                  # an 8 Hot Cue Preload build (own8 P8): the deck keeps all 8 hot cues
print("literals" + (" (P8 build: the deck processor's own check and send thunk, own8 puts them back)" if P8_BUILD else ""))
check(u32(REC_SEND_LIT) == SY['rec_send'] and u32(SY['rs_next']) == SY['REC_NEXT'],
      f"0x08d90ef0 -> rec_send, which goes on to REC_NEXT {SY['REC_NEXT']:#x}")
if P8_BUILD:
    check(u32(DELCHK_LIT) == DELCHK_FN and u32(DEL_SEND_LIT) == SEND_THUNK,
          f"P8: 0x08d817e8 -> FUN_08d93fc6, 0x08d81adc -> the send thunk (stock; del_chk / del_send unhooked)")
else:
    check(u32(DELCHK_LIT) == SY['del_chk'], f"0x08d817e8 -> del_chk {SY['del_chk']:#x}")
    h = u16(DELCHK_LOAD)
    check((h & 0xf000) == 0xd000 and ((DELCHK_LOAD + 4) & ~3) + (h & 0xff) * 4 == DELCHK_LIT, "still loaded at 0x08d816b0")
    n = sum(1 for i in range(0, len(APP) - 3, 4) if struct.unpack_from('<I', APP, i)[0] == DELCHK_FN)
    check(n == 1, f"del_chk's own literal is the only other pool word -> FUN_08d93fc6 ({n})")
    check(u32(DEL_SEND_LIT) == SY['del_send'], "0x08d81adc -> del_send")

print("del_chk" + (" (skipped: unhooked in a P8 build)" if P8_BUILD else ""))
for dellet in (() if P8_BUILD else (0, 1, 6, 8)):
    for ret in (0, 1):
        c = cpu()
        seen = {}

        def orig(cc, ret=ret):
            seen['args'] = cc.r[4:7]
            cc.r[0] = ret
        c.stubs[DELCHK_FN] = orig
        c.poke32(SY['VAR_DELLET'], dellet)
        sp = c.r[15]
        r0 = c.call(SY['del_chk'], (0x0a000000, 0x0e030f50 + 0x70, 1))
        want = 1 if dellet else ret
        check(c.r[0] == want and seen.get('args') == [0x0a000000, 0x0e030f50 + 0x70, 1] and c.r[15] == sp,
              f"DELLET {dellet}, deck says {ret}: r0 {c.r[0]} want {want}, args {seen.get('args')}")


def run_del(letter, slotcue, mask, loaded, ms):
    c = cpu()
    posted = {}

    def memset(cc):
        for i in range(cc.r[6]):
            cc.wb(cc.r[4] + i, cc.r[5] & 0xff)

    def poster(cc):
        b = cc.r[4]
        posted.update(cmd=cc.peek32(b + 8), key=(cc.peek32(b + 0x24), cc.peek32(b + 0x28)),
                      entry=[cc.peek32(b + 0x70 + 4 * i) for i in range(4)], dellet=cc.peek32(SY['VAR_DELLET']))
    c.stubs[MEMSET] = memset
    c.stubs[POSTER] = poster
    c.poke32(TRACKKEY, 0x11223344); c.poke32(TRACKKEY + 4, 0x55667788)
    for s in range(3):
        c.wb(SY['SLOTCUE'] + s, slotcue[s])
    use = [c.peek32(SY['SLOTUSE'] + 4 * s) for s in range(3)]
    c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded)
    for k in range(8):
        c.poke32(SY['MSTAB'] + 4 * k, ms[k])
    c.call(SY['del_cue'], (letter,), max_steps=100000)
    return c, posted, use


print("del_cue" + (" (the LRU branch: skipped in a P8 build, see P8 below)" if P8_BUILD else ""))
rnd = random.Random(11)
for t in range(0 if P8_BUILD else 64):
    letter = t % 8
    slots = rnd.sample([0xff, 0, 1, 2, 3, 4, 5, 6, 7], 3)
    slots = [x if x == 0xff or slots.count(x) == 1 else 0xff for x in slots]
    if t % 3 == 0 and letter not in slots:
        slots[rnd.randrange(3)] = letter
    mask = rnd.randrange(256) | 1 << letter
    loaded = mask & rnd.randrange(256) | 1 << letter
    ms = [rnd.randrange(0, 900000) for _ in range(8)]
    c, posted, use = run_del(letter, slots, mask, loaded, ms)
    s = slots.index(letter) if letter in slots else None
    hot = s + 1 if s is not None else 4
    want_slots = [0xff if i == s else x for i, x in enumerate(slots)]
    got_slots = [c.rb(SY['SLOTCUE'] + i) for i in range(3)]
    hf = ms[letter] * 150 // 1000      # floor(3 ms / 20), the stock FUN_08cfb754
    check(posted.get('cmd') == 0x7d7 and posted.get('key') == (0x11223344, 0x55667788) and
          posted.get('entry') == [hot << 16 | 4, ms[letter], 0, hf] and posted.get('dellet') == letter + 1,
          f"letter {letter} slots {slots}: posted {posted}, want hot {hot} hf {hf}")
    check(got_slots == want_slots and [c.peek32(SY['SLOTUSE'] + 4 * i) for i in range(3)] == use,
          f"letter {letter} slots {slots}: SLOTCUE {got_slots} want {want_slots}, ages untouched")
    check(c.rb(SY['VAR_MASK']) == mask & ~(1 << letter) & 0xff and c.peek32(SY['VAR_LOADED']) == loaded & ~(1 << letter)
          and c.peek32(SY['MSTAB'] + 4 * letter) == 0, f"letter {letter}: model cleared")

print("del_send" + (" (skipped: unhooked in a P8 build)" if P8_BUILD else ""))
for dellet in (() if P8_BUILD else (0, 1, 5, 8)):
    c = cpu()
    seen = {}
    c.stubs[SEND_THUNK] = lambda cc: seen.update(r4=cc.r[4], r5=cc.r[5], hot=cc.peek32(cc.r[5] + 0x70))
    msg = 0x0e030f50
    c.poke32(msg + 0x70, 0x00030004)
    c.poke32(SY['VAR_DELLET'], dellet)
    c.call(SY['del_send'], (0x32, msg))
    want = (dellet << 16 | 4) if dellet else 0x00030004
    check(seen.get('r4') == 0x32 and seen.get('r5') == msg and seen.get('hot') == want and c.peek32(SY['VAR_DELLET']) == 0,
          f"DELLET {dellet}: sent hot {seen.get('hot', 0):#x} want {want:#x}, one-shot")

# As in the MK2's hot cue engine (8 slots, colour) a deleted cue's colour goes with it - the slot's
# remembered colour (COLCACHE) and pending one (COLPEND = COLCACHE + 44) become none, the other slots keep theirs
if SY.get('COLOR_CACHE'):
    for letter in (0, 2, 7):
        c = cpu()
        c.stubs[MEMSET] = lambda cc: [cc.wb(cc.r[4] + i, cc.r[5] & 0xff) for i in range(cc.r[6])]
        c.stubs[POSTER] = lambda cc: None
        c.poke32(TRACKKEY, 0x11223344); c.poke32(TRACKKEY + 4, 0x55667788)
        for s in range(3): c.wb(SY['SLOTCUE'] + s, s)
        c.wb(SY['VAR_MASK'], 0xff); c.poke32(SY['VAR_LOADED'], 0x07)
        for k in range(8):
            c.poke32(SY['MSTAB'] + 4 * k, 1000 * (k + 1))
            c.poke32(SY['COLOR_CACHE'] + 4 * k, 0x80100000 + k)
            c.poke32(SY['COLOR_CACHE'] + 44 + 4 * k, 0x80200000 + k)
        c.call(SY['del_cue'], (letter,), max_steps=100000)
        cache = [c.peek32(SY['COLOR_CACHE'] + 4 * k) for k in range(8)]
        pendc = [c.peek32(SY['COLOR_CACHE'] + 44 + 4 * k) for k in range(8)]
        check(cache == [0 if k == letter else 0x80100000 + k for k in range(8)] and
              pendc == [0 if k == letter else 0x80200000 + k for k in range(8)],
              f"delete {'ABCDEFGH'[letter]}: its remembered / pending colour none, the others kept")

# ------------------------------------------------------------------------------------------------ P8
# The record / delete branches the 8 Hot Cue Preload builds run (VAR_P8 = 1, own8): every letter has its own deck slot and
# the deck processor keeps all 8 hot cue entries, so hc4 records / deletes straight into slot letter + 1.
print("P8 (8 Hot Cue Preload: VAR_P8 = 1, every letter its own deck slot): rec_cue, rec_pump, rec_send, del_cue")
SAVED = list(range(8, 15))


def p8cpu(seed):
    """an interpreter with VAR_P8 = 1, a random LRU state and r8..r14 = sentinels; returns (cpu, LRU snapshot)"""
    c = cpu()
    c.poke32(SY['VAR_P8'], 1)
    r = random.Random(seed)
    for s_ in range(3):
        c.wb(SY['SLOTCUE'] + s_, r.choice([0xff, 0, 1, 2, 3, 4, 5, 6, 7]))
        c.poke32(SY['SLOTUSE'] + 4 * s_, r.randrange(1, 50))
    c.poke32(SY['SLOTCTR'], 50 + r.randrange(10))
    for i in SAVED:
        c.r[i] = 0x7e000000 + i
    return c, lru(c)


def lru(c):
    return ([c.rb(SY['SLOTCUE'] + s_) for s_ in range(3)], [c.peek32(SY['SLOTUSE'] + 4 * s_) for s_ in range(3)],
            c.peek32(SY['SLOTCTR']))


def kept(c):
    return all(c.r[i] == 0x7e000000 + i for i in SAVED) and c.r[15] == 0x0fff0000


def seed_cols(c):
    """COLCACHE [0..7] / its key + valid / COLPEND [0..7] (= COLCACHE + 44) filled with markers; returns them (none without
    the HOT CUE COLOR stage)"""
    if not SY.get('COLOR_CACHE'):
        return None
    for k in range(8):
        c.poke32(SY['COLOR_CACHE'] + 4 * k, 0x80100000 + k)
        c.poke32(SY['COLOR_CACHE'] + 44 + 4 * k, 0x80200000 + k)
    for k, v in ((32, 0x10301), (36, 0x1234), (40, 1)):
        c.poke32(SY['COLOR_CACHE'] + k, v)
    return [c.peek32(SY['COLOR_CACHE'] + 4 * k) for k in range(21)]


def cols_after(c, cc0, letter):
    """A hot cue record clears its letter's remembered colour (COLCACHE) only - its pending one
    (COLPEND) is the HOT CUE COLOR stage's rc_hook's, after; the key / valid and every other slot kept"""
    if cc0 is None:
        return True
    want = list(cc0)
    if letter is not None:
        want[letter] = 0
    return [c.peek32(SY['COLOR_CACHE'] + 4 * k) for k in range(21)] == want


check(u32(SY['rp_fn']) == F_REC, f"rec_pump's record request literal -> FUN_08d39940 (P8 keeps the stock one) {u32(SY['rp_fn']):#x}")
for letter in range(8):
    c, before = p8cpu(100 + letter)
    for a_, v in ((SY['VAR_RECLET'], 0x5a), (SY['VAR_RECPEND'], 0x5a), (SY['VAR_RECWAIT'], 77)):
        c.poke32(a_, v)
    c.call(SY['rec_cue'], (letter,), max_steps=2000)
    check(c.peek32(SY['VAR_RECLET']) == letter + 1 and c.peek32(SY['VAR_RECPEND']) == letter + 1 and c.peek32(SY['VAR_RECWAIT']) == 0
          and lru(c) == before and kept(c),
          f"rec_cue {'ABCDEFGH'[letter]}: RECLET / RECPEND {c.peek32(SY['VAR_RECLET'])} / {c.peek32(SY['VAR_RECPEND'])} want "
          f"{letter + 1}, RECWAIT 0, LRU untouched {lru(c) == before}, r8..r15 kept")
    # rec_pump, the engine idle (busy byte != 0xff): FUN_08d39940(hot = letter + 1) once, then nothing pending
    calls = []
    c.stubs[F_REC] = lambda cc: calls.append(cc.r[4])
    c.wb(BUSY, 0)
    c.call(SY['rec_pump'], (), max_steps=2000)
    c.call(SY['rec_pump'], (), max_steps=2000)
    check(calls == [letter + 1] and c.peek32(SY['VAR_RECPEND']) == 0 and c.peek32(SY['VAR_RECLET']) == letter + 1,
          f"rec_pump after rec_cue {'ABCDEFGH'[letter]}: record request(s) {calls} want [{letter + 1}], RECLET kept for rec_send")

MSG = 0x0e030f50
LX, LOOPV = SY['LINKEXT'], SY['VAR_LOOPMASK']
L8 = 'ABCDEFGH'


def rec_entry(c, head, ms, rnd):
    """a recorded cue entry at MSG + 0x70: head, ms, then 12 random words (+0x08..+0x37: loop end, half-frames, ...,
    the comment length / buffer at +0x30 / +0x34)"""
    w = [head, ms] + [rnd.randrange(1 << 32) for _ in range(12)]
    for i, v in enumerate(w):
        c.poke32(MSG + 0x70 + 4 * i, v)
    return w


def send(c, msg=MSG):
    seen = {}
    c.stubs[SY['REC_NEXT']] = lambda cc: seen.update(r4=cc.r[4], r5=cc.r[5], r6=cc.r[6], r7=cc.r[7], sp=cc.r[15],
                                                      hot=cc.peek32(cc.r[5] + 0x70))
    c.r[6], c.r[7] = 0x66666666, 0x77777777
    c.call(SY['rec_send'], (0x32, msg), max_steps=4000)
    return seen


def linkext(c):
    return [[c.peek32(LX + 0x38 * k + 4 * i) for i in range(14)] for k in range(5)]


def fill_linkext(c, rnd):
    for k in range(5):
        for i in range(14):
            c.poke32(LX + 0x38 * k + 4 * i, rnd.randrange(1 << 32))
    return linkext(c)


# rec_send, P8: the model is booked to the record's OWN hot number (letter + 1: the deck recorded
# into the letter's own slot, as the MK2's record carries its slot), whatever VAR_RECLET holds; hot 0 (a memory cue) or
# > 8: no model update; VAR_RECLET always cleared; the entry goes on unchanged. The letter's loop
# bit = the record's +0 bit 0; hot 4..8: the record's +0x00..+0x2f into LINKEXT[hot - 4], +0x30..+0x37 = 0, the rest of
# LINKEXT untouched; r6 / r7 (and r8..r15) reach REC_NEXT unchanged
for letter in range(8):
    for entry_hot in (letter + 1, (letter + 3) % 8 + 1, 0, 9, 0x20):
        for reclet in (letter + 1, 0, (letter + 5) % 8 + 1):
            for loop in (0, 1):
                c, before = p8cpu(200 + 8 * letter + entry_hot)
                r = random.Random(300 + 16 * letter + 2 * entry_hot + loop)
                mask, loaded, loopm = r.randrange(256), r.randrange(256), r.randrange(256)
                ms = [r.randrange(1, 900000) for _ in range(8)]
                c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded); c.wb(LOOPV, loopm)
                for k in range(8):
                    c.poke32(SY['MSTAB'] + 4 * k, ms[k])
                c.poke32(SY['VAR_RECLET'], reclet)
                lx0 = fill_linkext(c, r)
                head = entry_hot << 16 | 4 | loop
                ent = rec_entry(c, head, 123456 + letter, r)
                cc0 = seed_cols(c)
                seen = send(c)
                got_ms = [c.peek32(SY['MSTAB'] + 4 * k) for k in range(8)]
                want_ms, want_mask, want_loaded, want_loop, want_lx = list(ms), mask, loaded, loopm, [list(x) for x in lx0]
                if 1 <= entry_hot <= 8:
                    h = entry_hot - 1
                    want_ms[h] = 123456 + letter
                    want_mask, want_loaded = (mask | 1 << h) & 0xff, loaded | 1 << h
                    want_loop = (loopm & ~(1 << h) | loop << h) & 0xff
                    if h >= 3:
                        want_lx[h - 3] = ent[:12] + [0, 0]
                cols_ok = cols_after(c, cc0, entry_hot - 1 if 1 <= entry_hot <= 8 else None)
                check(cols_ok and seen == dict(r4=0x32, r5=MSG, r6=0x66666666, r7=0x77777777, sp=0x0fff0000, hot=head) and
                      c.peek32(SY['VAR_RECLET']) == 0 and got_ms == want_ms and c.rb(SY['VAR_MASK']) == want_mask and
                      c.peek32(SY['VAR_LOADED']) == want_loaded and c.rb(LOOPV) == want_loop and linkext(c) == want_lx and
                      lru(c) == before and kept(c),
                      f"P8 rec_send, RECLET {reclet}, the record's hot {entry_hot}{' (a loop)' if loop else ''}: colours {cols_ok}, "
                      f"{('model set for ' + L8[entry_hot - 1]) if 1 <= entry_hot <= 8 else 'model untouched'} "
                      f"(MSTAB {got_ms == want_ms}, mask {c.rb(SY['VAR_MASK']):#x}/{want_mask:#x}, loaded "
                      f"{c.peek32(SY['VAR_LOADED']) == want_loaded}, loop bits {c.rb(LOOPV):#x}/{want_loop:#x}, LINKEXT "
                      f"{linkext(c) == want_lx}), RECLET 0 ({c.peek32(SY['VAR_RECLET'])}), entry / registers to REC_NEXT {seen}")

# two quick RECs - rec_cue(A), rec_cue(B), then the record task's two records (hot 1 at X, hot
# 2 at Y) - must give MSTAB[A] = X and MSTAB[B] = Y, both present (the failure to avoid: A empty, B = X)
for first, second in ((0, 1), (2, 6), (5, 3), (7, 0)):
    c, before = p8cpu(700 + 8 * first + second)
    c.wb(SY['VAR_MASK'], 0); c.poke32(SY['VAR_LOADED'], 0); c.wb(LOOPV, 0)
    for k in range(8):
        c.poke32(SY['MSTAB'] + 4 * k, 0)
    c.call(SY['rec_cue'], (first,), max_steps=2000)
    c.call(SY['rec_cue'], (second,), max_steps=2000)
    r = random.Random(800 + first)
    X, Y = 111111 + first, 222222 + second
    rec_entry(c, (first + 1) << 16 | 4, X, r)
    send(c)
    rec_entry(c, (second + 1) << 16 | 4 | 1, Y, r)        # the second one recorded while a loop played: a hot loop
    send(c)
    got = [c.peek32(SY['MSTAB'] + 4 * k) for k in range(8)]
    want = [X if k == first else Y if k == second else 0 for k in range(8)]
    bits = 1 << first | 1 << second
    check(got == want and c.rb(SY['VAR_MASK']) == bits and c.peek32(SY['VAR_LOADED']) == bits and
          c.rb(LOOPV) == 1 << second and c.peek32(SY['VAR_RECLET']) == 0,
          f"P8: rec_cue({L8[first]}), rec_cue({L8[second]}), records hot {first + 1} @ {X} and hot {second + 1} @ {Y} (a loop): "
          f"MSTAB {got} want {want}, mask {c.rb(SY['VAR_MASK']):#x} want {bits:#x}, loop bits {c.rb(LOOPV):#x}")

# a refused REC (P8): rec_cue(C), the deck refuses (no record), then a memory cue record and a hot cue record of the deck's
# own: the memory cue books nothing, the hot cue books its own letter (never C)
c, before = p8cpu(900)
c.wb(SY['VAR_MASK'], 0); c.poke32(SY['VAR_LOADED'], 0)
for k in range(8):
    c.poke32(SY['MSTAB'] + 4 * k, 0)
c.call(SY['rec_cue'], (2,), max_steps=2000)
c.stubs[F_REC] = lambda cc: None                          # refused: returns without posting anything
c.wb(BUSY, 0)
c.call(SY['rec_pump'], (), max_steps=2000)
r = random.Random(901)
rec_entry(c, 0 << 16 | 4, 5000, r); send(c)
mid = (c.rb(SY['VAR_MASK']), [c.peek32(SY['MSTAB'] + 4 * k) for k in range(8)])
rec_entry(c, 6 << 16 | 4, 6000, r); send(c)
check(mid == (0, [0] * 8) and c.rb(SY['VAR_MASK']) == 1 << 5 and c.peek32(SY['MSTAB'] + 4 * 5) == 6000 and
      c.peek32(SY['MSTAB'] + 4 * 2) == 0,
      f"P8: a refused REC on C, then a memory cue record (model {mid}) and the deck's hot 6 record: F booked, C stays empty "
      f"(mask {c.rb(SY['VAR_MASK']):#x})")

# the stock-DSP branch (VAR_P8 = 0; poked on a P8 build: there the pad-state literal points at own8's 9-slot copy)
PADST = u32(SY['rp_padst'])
if GONE_RP and RET.gone(SY['rp_fire'] + 0x18, SY['rp_padst'], SY['rp_padst'] + 4):
    PADST = 0x0b6c3c64        # rp_padst zero-filled with the tail: the stage's value (P8 never reads it)
if not P8_BUILD:                                          # (own8 moves it to its 9-slot copy with the deck's other literals)
    check(PADST == 0x0b6c3c64, f"rec_pump's deck pad-state literal {PADST:#x} = 0x0b6c3c64")


def stock_cpu(seed):
    c, before = p8cpu(seed)
    c.poke32(SY['VAR_P8'], 0)
    return c, before


# rec_pump, stock-DSP: RECLET stays parked only when FUN_08d39940 entered REC (pad state of the
# slot 5 = a cue / 6 = a loop); refused (any other state) -> RECLET 0, so no later record is booked to the letter. P8: kept
for p8 in (0, 1):
    for slot in (0, 1, 2):
        for st in (5, 6, 0, 1, 2, 7):
            if not p8 and GONE_RP and RET.skip():      # the stock-DSP branch is not in this app
                continue
            c, before = p8cpu(1000 + slot) if p8 else stock_cpu(1000 + slot)
            c.poke32(SY['VAR_RECPEND'], slot + 1); c.poke32(SY['VAR_RECLET'], 7); c.poke32(SY['VAR_RECWAIT'], 0)
            for k in range(9):
                c.poke32(PADST + 4 * k, 0x33)

            def frec(cc, st=st):
                cc.poke32(PADST + 4 * cc.r[4], st)
            c.stubs[F_REC] = frec
            c.wb(BUSY, 0)
            for i in range(4, 8):
                c.r[i] = 0x40 + i
            c.call(SY['rec_pump'], (), max_steps=2000)
            want = 7 if (p8 or st in (5, 6)) else 0
            check(c.peek32(SY['VAR_RECLET']) == want and c.peek32(SY['VAR_RECPEND']) == 0 and
                  [c.r[i] for i in range(4, 8)] == [0x40 + i for i in range(4, 8)] and kept(c),
                  f"rec_pump {'P8' if p8 else 'stock-DSP'}, slot {slot + 1}, the deck's pad state after the request {st}: "
                  f"RECLET {c.peek32(SY['VAR_RECLET'])} want {want}{' (refused: cleared)' if want == 0 else ''}")

# rec_send, stock-DSP: RECLET = letter + 1 rewrites the entry's hot (the slot) to letter + 1 and books the model; RECLET
# 0 -> a record that is not ours: entry and model untouched. Loop bits: A..C from the record, D..H never (eng_jump
# registers D..H as plain cues there); LINKEXT[letter - 3] = the rewritten record for D..H
for letter in range(8):
    for reclet in (letter + 1, 0):
        for loop in (0, 1):
            if GONE_RS and RET.skip():                   # rs_stock / the clamp not in this app
                continue
            c, before = stock_cpu(1100 + 4 * letter + 2 * bool(reclet) + loop)
            r = random.Random(1200 + 4 * letter + loop)
            mask, loaded, loopm = r.randrange(256), r.randrange(256), r.randrange(8)
            ms = [r.randrange(1, 900000) for _ in range(8)]
            c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded); c.wb(LOOPV, loopm)
            for k in range(8):
                c.poke32(SY['MSTAB'] + 4 * k, ms[k])
            c.poke32(SY['VAR_RECLET'], reclet)
            lx0 = fill_linkext(c, r)
            slot_hot = letter % 3 + 1
            head = slot_hot << 16 | 4 | loop
            ent = rec_entry(c, head, 345678, r)
            cc0 = seed_cols(c)
            seen = send(c)
            want_ms, want_mask, want_loaded, want_loop, want_lx, want_head = list(ms), mask, loaded, loopm, [list(x) for x in lx0], head
            if reclet:
                want_head = (letter + 1) << 16 | (head & 0xffff)
                want_ms[letter] = 345678
                want_mask, want_loaded = (mask | 1 << letter) & 0xff, loaded | 1 << letter
                want_loop = (loopm & ~(1 << letter) | loop << letter) & 7
                if letter >= 3:
                    want_lx[letter - 3] = [want_head] + ent[1:12] + [0, 0]
            cols_ok = cols_after(c, cc0, letter if reclet else None)
            check(cols_ok and seen.get('hot') == want_head and seen.get('r6') == 0x66666666 and seen.get('r7') == 0x77777777 and
                  c.peek32(SY['VAR_RECLET']) == 0 and [c.peek32(SY['MSTAB'] + 4 * k) for k in range(8)] == want_ms and
                  c.rb(SY['VAR_MASK']) == want_mask and c.peek32(SY['VAR_LOADED']) == want_loaded and
                  c.rb(LOOPV) == want_loop and linkext(c) == want_lx and kept(c),
                  f"stock-DSP rec_send {L8[letter]}, RECLET {reclet}, slot hot {slot_hot}{' (a loop)' if loop else ''}: colours {cols_ok}, entry hot "
                  f"{seen.get('hot', 0):#x} want {want_head:#x}, loop bits {c.rb(LOOPV):#x} want {want_loop:#x}, LINKEXT "
                  f"{linkext(c) == want_lx}")

EDGE_MS = [0, 6, 7, 13, 14, 19, 20, 32338, 60000, 173000, 299993, 1199999, 1200000, 7199999, 36000000, 1431655765]
for t in range(32):
    letter, dellet = t % 8, (0, 0x5a)[t // 8 % 2]
    c, before = p8cpu(400 + t)
    posted = {}

    def poster(cc):
        b_ = cc.r[4]
        posted.update(cmd=cc.peek32(b_ + 8), key=(cc.peek32(b_ + 0x24), cc.peek32(b_ + 0x28)),
                      entry=[cc.peek32(b_ + 0x70 + 4 * i) for i in range(4)])
    c.stubs[MEMSET] = lambda cc: [cc.wb(cc.r[4] + i, cc.r[5] & 0xff) for i in range(cc.r[6])]
    c.stubs[POSTER] = poster
    c.poke32(TRACKKEY, 0x11223344); c.poke32(TRACKKEY + 4, 0x55667788)
    r = random.Random(500 + t)
    mask = r.randrange(256) | 1 << letter
    loaded = mask & r.randrange(256) | 1 << letter
    ms = [r.randrange(0, 900000) for _ in range(8)]
    if t < len(EDGE_MS):                    # the half-frames at the 20-ms edges, past 20 min, 397 h
        ms[letter] = EDGE_MS[t]
    c.wb(SY['VAR_MASK'], mask); c.poke32(SY['VAR_LOADED'], loaded)
    for k in range(8):
        c.poke32(SY['MSTAB'] + 4 * k, ms[k])
    c.poke32(SY['VAR_DELLET'], dellet)
    if SY.get('COLOR_CACHE'):
        for k in range(8):
            c.poke32(SY['COLOR_CACHE'] + 4 * k, 0x80100000 + k)
            c.poke32(SY['COLOR_CACHE'] + 44 + 4 * k, 0x80200000 + k)
    loopm = r.randrange(256)
    c.wb(LOOPV, loopm)
    lx0 = fill_linkext(c, r)
    c.call(SY['del_cue'], (letter,), max_steps=100000)
    # its loop bit cleared; a D..H record in LINKEXT marked empty (+0 = -1), the rest untouched
    want_lx = [list(x) for x in lx0]
    if letter >= 3:
        want_lx[letter - 3][0] = 0xffffffff
    check(c.rb(LOOPV) == loopm & ~(1 << letter) & 0xff and linkext(c) == want_lx,
          f"del_cue {'ABCDEFGH'[letter]}: loop bit cleared ({c.rb(LOOPV):#x}), LINKEXT {'entry ' + str(letter - 3) + ' empty' if letter >= 3 else 'untouched'}")
    hf = ms[letter] * 150 // 1000      # floor(3 ms / 20), the stock FUN_08cfb754
    cols_ok = True
    if SY.get('COLOR_CACHE'):
        cols_ok = ([c.peek32(SY['COLOR_CACHE'] + 4 * k) for k in range(8)] == [0 if k == letter else 0x80100000 + k for k in range(8)] and
                   [c.peek32(SY['COLOR_CACHE'] + 44 + 4 * k) for k in range(8)] == [0 if k == letter else 0x80200000 + k for k in range(8)])
    check(posted == dict(cmd=0x7d7, key=(0x11223344, 0x55667788), entry=[(letter + 1) << 16 | 4, ms[letter], 0, hf]) and
          c.peek32(SY['VAR_DELLET']) == dellet and lru(c) == before and kept(c),
          f"del_cue {'ABCDEFGH'[letter]} (DELLET {dellet:#x}): posted {posted} want hot {letter + 1} hf {hf}; DELLET / LRU untouched")
    check(c.rb(SY['VAR_MASK']) == mask & ~(1 << letter) & 0xff and c.peek32(SY['VAR_LOADED']) == loaded & ~(1 << letter)
          and c.peek32(SY['MSTAB'] + 4 * letter) == 0 and all(c.peek32(SY['MSTAB'] + 4 * k) == ms[k] for k in range(8) if k != letter)
          and cols_ok, f"del_cue {'ABCDEFGH'[letter]}: model cleared, its remembered / pending colour none, the others kept")

print("cue chain (2026-11-10, user: 'MK2 way, USB + LINK')")
# For every track (own USB and LINK) the deck's cue fetch FUN_08d8fb98 copies the DB client's cue table (reply+0x70,
# 0x310 bytes) into the deck block; the cue service FUN_08b7a088 keeps hot 1..8 (entries 11..18, 14..18 past the
# copied part, marked empty by lk_memset) and their colours (reply+0x498, lk_colour); lk_deck (the fetch's memcpy pool
# word) copies entries 14..18 + the colours into LINKEXT + LINKCOL; the stub takes hot 1..3 from the stock slots, 4..8
# from LINKEXT and the colours from LINKCOL (col_link) for every track; get_colours does not read the ANLZ block.
CTXP, SRC = 0x09826be4, 0x0ba2a52c
CTX, ARR = 0x0c000000, 0x0c100000
LX, LC, LCH = SY['LINKEXT'], SY['LINKCOL'], SY['LK_COL_HOOK']
CC, COLST = SY['COLOR_CACHE'], SY['COLOR_ST']
DECKKEY = 0x0a8be60c
MEMSET_FN, MEMCPY_FN = 0x08e1d954, 0x08e1d2e0
REPLY = 0x0e000000                      # a fake 0x1000-byte reply block


def loads_of(lit):
    n = 0
    for off in range(0, len(APP) - 2, 2):
        op = APP[off] | APP[off + 1] << 8
        if op >> 12 == 0xd and ((B + off) & ~3) + 4 + (op & 0xff) * 4 == lit:
            n += 1
    return n


check(APP[0x08b7a57a - B:0x08b7a57a - B + 10] == _Pin(10, '9c82accd1e985ba319d20e75b031789f5e4297720bf3c8af767d893e85387e85'), "the service's drop at 0x08b7a57a is stock (hot 9+)")
check([u16(0x08b7a124 + 2 * i) for i in range(9)] == [0x52fe, 0x3282, 0x8b05, 0x52ff, 0xe108, 0x3212, 0x8b01, 0xa2df, 0x0009],
      "the service's early stop: 10 memory + 8 hot cues (mov #8 at 0x08b7a12c)")
check(u32(0x08d8fdf0) == SY['lk_deck'] and u16(0x08d8fc5a) == 0xde65 and loads_of(0x08d8fdf0) == 1,
      "the deck cue fetch's memcpy pool word -> lk_deck, its only load at 0x08d8fc5a")
check(u32(SY['LK_MEMSET_LIT']) == SY['lk_memset'] and loads_of(SY['LK_MEMSET_LIT']) == 3, "the service's memset pool word -> lk_memset (3 loads)")
check(u16(LCH) == 0xd101 and u16(LCH + 2) == 0x412b and u16(LCH + 4) == 0x0009 and u16(LCH + 6) == 0x0009 and
      u32(LCH + 8) == SY['lk_colour'] and u16(LCH + 12) == 0xea38, "record dispatch 0x08b7a540 -> lk_colour, 0x08b7a54c kept")
check(LC == LX + 0x118, "LINKCOL = LINKEXT + 0x118 (lk_deck copies both in one run)")
# stage 1 is built without get_colours' ANLZ reader (TW_COLOURS_FROM_LIST=1): the instruction after
# its stack clear loads COLCACHE; this stage does not rewrite stage 1's code
GCA = SY['COLOR_GET']
_op = u16(GCA + 0x10)
_lit = u32(((GCA + 0x10) & ~3) + 4 + (_op & 0xff) * 4) if _op >> 12 == 0xd else None
check('COLOR_GC_PATCH' not in SY and _lit == SY['COLOR_CACHE'] and u16(GCA + 0x14) == 0x2008,
      f"get_colours without the ANLZ reader (stage 1 built with TW_COLOURS_FROM_LIST=1): +0x10 loads COLCACHE "
      f"({_lit:#x} / {SY['COLOR_CACHE']:#x}), +0x14 its own tst, no COLOR_GC_PATCH" if _lit is not None else "get_colours +0x10")
check('lk_capture' not in SY and 'col_load' not in SY, "lk_capture and col_load are gone")
check(SY['COLOR_GET'] != 0 and CC != 0, "chained behind the HOT CUE COLOR stage (get_colours, COLCACHE)")

# lk_memset: the table memset (r6 0x310) also marks entries 14..18 empty and zeroes the colour words; the record memsets
# (0x38) pass straight on; r4..r6 unchanged, r7..r14 kept, LINKEXT / LINKCOL never touched
for size in (0x310, 0x38):
    c = cpu()
    R4 = REPLY + 0x70
    for k in range(0x80):
        c.poke32(R4 + 0x300 + 4 * k, 0x5a5a5a5a)
    for k in range(8):
        c.poke32(LX + 4 * k, 0x11111111); c.poke32(LC + 4 * k, 0x22222222)
    for i in range(7, 15):
        c.r[i] = 0x70000000 + i
    seen = {}
    c.stubs[MEMSET_FN] = lambda cc: seen.update(r=list(cc.r[4:15]))
    c.call(SY['lk_memset'], (R4, 0, size), max_steps=3000)
    ext = [c.peek32(R4 + 0x310 + 4 * k) for k in range(78)]
    want = [0x5a5a5a5a] * 78
    if size == 0x310:
        want = [0] * 78
        for k in range(5):
            want[14 * k] = 0xffffffff
    side = [c.peek32(R4 + 0x300 + 4 * k) for k in range(4)] + [c.peek32(R4 + 0x310 + 0x138 + 4 * k) for k in range(4)]
    check(ext == want and side == [0x5a5a5a5a] * 8 and seen.get('r') == [R4, 0, size] + [0x70000000 + i for i in range(7, 15)] and
          all(c.peek32(LX + 4 * k) == 0x11111111 and c.peek32(LC + 4 * k) == 0x22222222 for k in range(8)),
          f"lk_memset size {size:#x}: entries 14..18 {'-1, colours 0' if size == 0x310 else 'untouched'}, memset with the same arguments")

# lk_deck: with 0x310, the reply's 0x380..0x497 -> LINKEXT (an entry that does not hold its own hot number 4..8 -> +0 = -1:
# the non-Ext fallback stores at entry 10 + the raw hot#), its 8 colour words -> LINKCOL (only 0x80 RR GG BB with RGB != 0,
# lk_colour's format); then the memcpy
for size in (0x310, 0x38):
    for heads, colours in (([0x00040004, 0x00050004, 0xffffffff, 0x00070004, 0x00080004],
                            [0x801aff00, 0, 0x80ff00a1, 0x80000000, 0x0009abcd, 0x7fffffff, 0x80e6ff00, 0xffffffff]),
                           ([0x00010008, 0x00020008, 0, 0x00090004, 0x00070004],        # a fallback reply's entries
                            [0] * 8)):
        c = cpu()
        R5 = REPLY + 0x70
        recs = [0xaa000000 + k for k in range(70)]
        for k in range(5):
            recs[14 * k] = heads[k]
        for k in range(70):
            c.poke32(R5 + 0x310 + 4 * k, recs[k])
        for k in range(8):
            c.poke32(R5 + 0x428 + 4 * k, colours[k])
        for k in range(78):
            c.poke32(LX + 4 * k, 0x77777777)
        for i in range(7, 15):
            c.r[i] = 0x70000000 + i
        seen = {}
        c.stubs[MEMCPY_FN] = lambda cc: seen.update(r=list(cc.r[4:15]))
        c.call(SY['lk_deck'], (0x0ba2a2c4, R5, size), max_steps=3000)
        lx = [c.peek32(LX + 4 * k) for k in range(70)]
        lc = [c.peek32(LC + 4 * k) for k in range(8)]
        if size == 0x310:
            want = list(recs)
            for k in range(5):
                if heads[k] >> 16 != k + 4:
                    want[14 * k] = 0xffffffff
            ok = lx == want and lc == [w if w >> 24 == 0x80 and w & 0xffffff else 0 for w in colours]
        else:
            ok = lx == [0x77777777] * 70 and lc == [0x77777777] * 8
        check(ok and seen.get('r') == [0x0ba2a2c4, R5, size] + [0x70000000 + i for i in range(7, 15)],
              f"lk_deck size {size:#x}, entry heads {[hex(x) for x in heads]}: LINKEXT / LINKCOL "
              f"{'from the reply (own hot numbers, colour words only)' if size == 0x310 else 'untouched'}, memcpy with the same arguments")

# lk_colour: r14 = the reply, [sp+0xf4] = the raw dbserver item; a hot cue 1..8 whose entry h + 10 is still -1 gets its
# colour at reply+0x498 + (h-1)*4 (0 = none); the routing of the six displaced instructions with the bound 8
SOLO = bytes.fromhex(
    '90000000080001000000e803d3aa0300ffffffff000000000000000001000000ffffffff0000000000000000000000000000000058000000'
    '00000001000000000000000000000000160053006f006c006f002000530079006e007400680000002c0000001ee6ff000000000000000000'
    '0000000000000000000000000000')


def item(hot, comment, rgb, code=0x31, length=None, tail=True):
    t = comment.encode('utf-16-le') + b'\0\0' if comment else b''
    L = len(t)
    e = bytearray(0x4a)
    struct.pack_into('<IHH', e, 0, 0, hot, 1); struct.pack_into('<H', e, 0xa, 1000); struct.pack_into('<I', e, 0xc, 1000 * hot + 7)
    struct.pack_into('<I', e, 0x10, 0xffffffff); struct.pack_into('<H', e, 0x48, L)
    e += t + b'\x2c\0\0\0' + bytes([code, *rgb]) + b'\0' * 0x1e
    e += b'\0' * ((-len(e)) % 4)
    n = length if length is not None else len(e)
    struct.pack_into('<I', e, 0, n)
    struct.pack_into('<I', e, 0x34, (n - 0x38) if tail else 0)
    return bytes(e), L


CASES = [(1, 'Intro', (0x1a, 0xff, 0x00), None), (2, 'Intro half', (0xff, 0x00, 0xa1), None), (3, '1st drop', (0x1a, 0x00, 0xff), None),
         (4, 'Break', (0xff, 0xe8, 0x00), None), (6, '2nd break', (0x00, 0x00, 0xff), None), (8, '', (0x2d, 0x00, 0x45), None),
         (5, 'no colour', (0, 0, 0), None), (7, 'short', (0xff, 0, 0), 0x52 + 12 - 1), (2, 'ends at B', (0x10, 0x20, 0x30), 0x52 + 20),
         (0, 'memory', (0xff, 0, 0), None), (9, 'nine', (0xff, 0, 0), None), (0x20, 'x', (0xff, 0, 0), None)]


def run_colour(hot, raw, taken=False, poison_f8=True, dc=None, rawptr=0x0e100000):
    c = cpu(); sp = 0x0ff00000; c.r[15] = sp
    if raw is not None:
        for k, b in enumerate(raw):
            c.wb(rawptr + k, b)
    c.poke32(sp + 0xf4, rawptr if raw is not None else 0)
    if poison_f8:
        c.poke32(sp + 0xf8, 0x0e2ffff3)                    # a stale / garbage tail pointer: never used
    c.wb(sp + 0xdc, (dc or 0) & 0xff); c.wb(sp + 0xdd, (dc or 0) >> 8)
    for h in range(1, 9):
        c.poke32(REPLY + 0x2d8 + (h - 1) * 0x38, ((h << 16) | 4) if taken else 0xffffffff)
        c.poke32(REPLY + 0x498 + 4 * (h - 1), 0xdddd0000 + h)
    c.r[3], c.r[4], c.r[5], c.r[6], c.r[7], c.r[9], c.r[14] = 0x33333333, 0x44444444, hot, hot, 0x77777777, 0x99999999, REPLY
    seen = {}
    for name, at_ in (('cont', 0x08b7a54c), ('mem', 0x08b7a584), ('drop', 0x08b7a57a)):
        c.stubs[at_] = lambda cc, name=name: seen.update(to=name, r9=cc.r[9], r3=cc.r[3], r4=cc.r[4], r5=cc.r[5], r6=cc.r[6],
                                                          r7=cc.r[7], r14=cc.r[14], sp=cc.r[15])
    c.call(SY['lk_colour'], max_steps=4000)
    got = [c.peek32(REPLY + 0x498 + 4 * (h - 1)) for h in range(1, 9)]
    lcol = [c.peek32(LC + 4 * k) for k in range(8)]
    return got, seen, lcol, sp


def word(rgb):
    return (0x80000000 | rgb[0] << 16 | rgb[1] << 8 | rgb[2]) if any(rgb) else 0


for hot, cm, rgb, ln in CASES + [(8, 'SOLO', None, None)]:
    if cm == 'SOLO':
        raw, L = SOLO, 0x16; rgb = (0xe6, 0xff, 0x00)
    else:
        raw, L = item(hot, cm, rgb, length=ln)
    for taken in (False, True):
        got, seen, lcol, sp = run_colour(hot, raw, taken=taken, dc=0)      # the stock's L copy zeroed: L is read from the item
        want = [0xdddd0000 + h for h in range(1, 9)]
        has = ln is None or ln >= 0x52 + L
        if 1 <= hot <= 8 and not taken:
            want[hot - 1] = word(rgb) if has else 0
        to = 'mem' if hot == 0 else ('cont' if hot <= 8 else 'drop')
        regs_ok = (seen.get('r3') == 0x33333333 and seen.get('r4') == 0x44444444 and seen.get('r5') == hot and seen.get('r6') == hot and
                   seen.get('r7') == 0x77777777 and seen.get('r14') == REPLY and seen.get('sp') == sp and
                   seen.get('r9') == (hot if to == 'cont' else 0x99999999))
        check(got == want and seen.get('to') == to and regs_ok and lcol == [0] * 8,
              f"lk_colour hot {hot} {cm!r}{' (entry taken)' if taken else ''}{', item length %#x' % ln if ln else ''}: colours "
              f"{[hex(x) for x in got]} want {[hex(x) for x in want]}, to {seen.get('to')} want {to}, registers {'kept' if regs_ok else seen}")
# no tail (no PCO2 match: an older export, or a .DAT cue the .EXT list lacks), with a stale [0xf8]: none
for hot in (1, 4, 8):
    raw, L = item(hot, 'x', (0xff, 0, 0), tail=False)
    got, seen, lcol, sp = run_colour(hot, raw)
    check(got[hot - 1] == 0 and seen.get('to') == 'cont', f"lk_colour hot {hot}, item without a tail, [0xf8] stale: none")
# no raw item at all, and an implausible comment length: none
got, seen, lcol, sp = run_colour(3, None)
check(got[2] == 0 and seen.get('to') == 'cont', "lk_colour: no raw item -> none")
for L_, want_none in ((0x200, False), (0x202, True), (0x400, True)):
    raw = bytearray(0x52 + L_ + 0x20)                     # a tail long enough for L_: only the L <= 0x200 bound decides
    struct.pack_into('<IHH', raw, 0, len(raw), 5, 1); struct.pack_into('<I', raw, 0x34, len(raw) - 0x38)
    struct.pack_into('<H', raw, 0x48, L_); raw[0x4f + L_:0x52 + L_] = bytes([0xff, 0x10, 0x20])
    got, seen, lcol, sp = run_colour(5, bytes(raw))
    check(got[4] == (0 if want_none else 0x80ff1020), f"lk_colour: comment length {L_:#x} with a tail long enough -> "
          f"{'none (implausible)' if want_none else 'the colour'} ({got[4]:#x})")
# first wins (as the stock's store and the MK2's merge): the .DAT's hot 2 without a tail comes first and is stored; the
# .EXT's hot 2 with a colour comes later, its entry is taken: the colour stays none
c1, s1, _, _ = run_colour(2, item(2, '', (0, 0, 0), tail=False)[0])
c2, s2, _, _ = run_colour(2, item(2, 'later', (0xff, 0, 0))[0], taken=True)
check(c1[1] == 0 and c2[1] == 0xdddd0002, "lk_colour: the first stored hot 2 decides its colour (a later duplicate is not read)")

# the stub, every deck key (own USB, LINK from player 1 / 2), the ANLZ block holding anything (PCO2 / PCOB / garbage):
# the model = the stock slots (hot 1..3) + LINKEXT (hot 4..8); COLCACHE = LINKCOL for this track; the block is not read
def run_stub(key, slots, ext, colours, block, p8=None, loopm=0xa5):
    c = cpu()
    if p8 is not None:
        c.poke32(SY['VAR_P8'], p8)
    c.wb(SY['VAR_LOOPMASK'], loopm)                 # (stale: the stub rebuilds the loop bits with the mask)
    for i in range(42):
        c.poke32(SRC + 4 * i, 0)
    for i, sl in enumerate(slots):
        if sl is None:
            c.poke32(SRC + 0x38 * i, 0xffffffff)
        else:
            c.poke32(SRC + 0x38 * i, (sl[0] << 16) | 4 | (sl[2] if len(sl) > 2 else 0)); c.poke32(SRC + 0x38 * i + 4, sl[1])
    for k in range(70):
        c.poke32(LX + 4 * k, 0)
    for k, e in enumerate(ext):
        if e == 'empty':
            c.poke32(LX + 0x38 * k, 0xffffffff)
        elif e is not None:
            c.poke32(LX + 0x38 * k, (e[0] << 16) | 4 | (e[2] if len(e) > 2 else 0)); c.poke32(LX + 0x38 * k + 4, e[1])
    for k in range(8):
        c.poke32(LC + 4 * k, colours[k])
    for k in range(8):
        c.poke32(SY['MSTAB'] + 4 * k, 0x77770000 + k)
    for k in range(11):
        c.poke32(CC + 4 * k, 0x5a5a5a5a)
    c.poke32(SY['VAR_HAVEEXT'], 7); c.wb(SY['VAR_MASK'], 0xa5); c.poke32(SY['VAR_REBUILT'], 0)
    c.poke32(TRACKKEY, key); c.poke32(TRACKKEY + 4, 3); c.poke32(DECKKEY, key)
    c.poke32(CTXP, block)                     # a context pointer the stub must never follow
    if block == CTX:                          # a real cue list in the block (a source the stub must ignore): other hot cues, other positions
        c.poke32(CTX + 0x136c, (0x324f4350, 0x424f4350)[key & 1]); c.poke32(CTX + 0x1388, 8); c.poke32(CTX + 0x138c, ARR)
        for i in range(8):
            c.poke32(ARR + 0x38 * i + 12, (i + 1) << 16); c.poke32(ARR + 0x38 * i + 20, 777000 + i)
            c.wb(ARR + 0x38 * i + 0xe, i + 1); c.wb(ARR + 0x38 * i + 0xf, 0)
    for i in range(7, 15):
        c.r[i] = 0x70000000 + i
    sp = c.r[15]
    seen = {}
    c.stubs[SY['HOOK_RESUME']] = lambda cc: seen.update(r4=cc.r[4], sp=cc.r[15], r8=cc.r[8], r12=cc.r[12])
    c.call(SY['stub'], max_steps=200000)
    return c, seen, sp


rnd2 = random.Random(1110)
for t in range(60):
    key = (0x00010300, 0x00010301, 0x00010302)[t % 3]
    # some of them loops (+0 bit 0): their loop bits, D..H only in a P8 build
    slots = [None if rnd2.random() < 0.3 else (k + 1, rnd2.randrange(0, 900000), rnd2.randrange(2)) for k in range(3)]
    ext = [None if rnd2.random() < 0.2 else 'empty' if rnd2.random() < 0.2 else (k + 4, rnd2.randrange(0, 900000), rnd2.randrange(2))
           for k in range(5)]
    colours = [rnd2.choice([0, 0x801aff00, 0x80ff00a1, 0x80e6ff00]) for _ in range(8)]
    block = (0, CTX, 0xdeadbeef)[t % 3]
    p8 = t // 3 % 2
    c, seen, sp = run_stub(key, slots, ext, colours, block, p8=p8)
    lw = sum(1 << (e[0] - 1) for e in slots + ext if e not in (None, 'empty') and e[2])
    lw &= 0xff if p8 else 0x07
    if p8 or not (GONE_SL and RET.skip()):              # the stock-DSP clamp is not in this app
        check(c.rb(SY['VAR_LOOPMASK']) == lw, f"stub {'P8' if p8 else 'stock-DSP'}: loop bits {c.rb(SY['VAR_LOOPMASK']):#x} want {lw:#x} "
              f"(slots {slots}, LINKEXT {ext})")
    want = {sl[0]: sl[1] for sl in slots if sl}
    want.update({e[0]: e[1] for e in ext if e not in (None, 'empty')})
    mask = sum(1 << (h - 1) for h in want)
    ms = [c.peek32(SY['MSTAB'] + 4 * k) for k in range(8)]
    cache = [c.peek32(CC + 4 * k) for k in range(11)]
    check(c.rb(SY['VAR_MASK']) == mask and all(ms[h - 1] == v for h, v in want.items()) and
          all(ms[k] == 0x77770000 + k for k in range(8) if k + 1 not in want) and
          cache == colours + [key, 3, 1] and c.peek32(SY['VAR_HAVEEXT']) == 1 and c.peek32(SY['VAR_REBUILT']) == 1 and
          seen.get('r4') == SRC and seen.get('sp') == sp and seen.get('r8') == 0x70000008 and seen.get('r12') == 0x7000000c,
          f"stub key {key:#010x}, slots {slots}, LINKEXT {ext}: mask {c.rb(SY['VAR_MASK']):#x} want {mask:#x}, "
          f"COLCACHE {[hex(x) for x in cache[:3]]}.. = LINKCOL, block {block:#x} not read")

# get_colours (the list form): an own-media track with a PCO2 list in the ANLZ block shows COLCACHE (this track's) and never
# rewrites it from the block; COLPEND still overrides a slot; another track's COLCACHE shows nothing
for same in (True, False):
    c = cpu()
    keep = [0x80ff0000, 0x800000ff, 0, 0x80ffe800, 0x80ff0045, 0, 0x80e6ff00, 0x801aff00]
    for k in range(8):
        c.poke32(CC + 4 * k, keep[k])
    c.poke32(CC + 32, 0x00010300); c.poke32(CC + 36, 3 if same else 9); c.poke32(CC + 40, 1)
    for k in range(11):
        c.poke32(CC + 44 + 4 * k, 0)
    c.poke32(CC + 44 + 4 * 2, 0x80123456); c.poke32(CC + 44 + 32, 0x00010300); c.poke32(CC + 44 + 36, 3)   # C just recorded
    c.poke32(TRACKKEY, 0x00010300); c.poke32(TRACKKEY + 4, 3); c.poke32(DECKKEY, 0x00010300)
    c.poke32(CTXP, CTX); c.poke32(CTX + 0x136c, 0x324f4350); c.poke32(CTX + 0x1388, 2); c.poke32(CTX + 0x138c, ARR)
    for i in range(2):                                      # a PCO2 list with colours get_colours must ignore
        c.wb(ARR + 0x38 * i + 0xe, i + 1); c.wb(ARR + 0x38 * i + 0xf, 0)
        c.poke32(ARR + 0x38 * i + 0x30, 8); c.poke32(ARR + 0x38 * i + 0x34, ARR + 0x400)
    for k in range(8):
        c.wb(ARR + 0x400 + k, 0x11 * (k + 1))
    c.r[12] = COLST
    c.call(SY['COLOR_GET'], max_steps=20000)
    shown = [c.peek32(COLST + 0x10 + 4 * k) for k in range(8)]
    cache = [c.peek32(CC + 4 * k) for k in range(11)]
    want = (keep[:2] + [0x80123456] + keep[3:]) if same else [0, 0, 0x80123456, 0, 0, 0, 0, 0]
    check(shown == want and cache == keep + [0x00010300, 3 if same else 9, 1],
          f"get_colours, {'this' if same else 'another'} track's COLCACHE, a PCO2 list in the block: shown "
          f"{[hex(x) for x in shown]} want {[hex(x) for x in want]}, COLCACHE not rewritten")

# the whole stock service FUN_08b7a088 on the interpreter, with our hooks: a synthetic dbserver list in the server's order
# (DAT memory, EXT memory, DAT hot, EXT hot): 12 memory cues, the .DAT's hot 1..3 (without tails), the .EXT's hot 1..8
# (with colour tails) and a hot 9 -> memory 0..9, hot 1..8 in entries 11..18 (1..3 = the .DAT's, first wins), colours
# 4..8 from the .EXT, 1..3 none (the .DAT's items had no tail), hot 9 dropped; then lk_deck -> LINKEXT / LINKCOL
FN = 0x08b7a088
items = []
for i in range(12):
    raw = bytearray(item(0, 'm%d' % i, (0, 0, 0))[0]); struct.pack_into('<I', raw, 0xc, 10000 * (i + 1)); items.append(bytes(raw))
for h in (1, 2, 3):
    raw = bytearray(item(h, '', (0, 0, 0), tail=False)[0]); struct.pack_into('<I', raw, 0xc, 500000 + h); items.append(bytes(raw))
EXTCOL = {1: (0x1a, 0xff, 0), 2: (0xff, 0, 0xa1), 3: (0x1a, 0, 0xff), 4: (0xff, 0xe8, 0), 5: (0xff, 0, 0), 6: (0, 0, 0xff),
          7: (0xff, 0, 0x45), 8: (0xe6, 0xff, 0)}
for h in range(1, 10):
    raw = bytearray(item(h, 'cue %d' % h, EXTCOL.get(h, (0x12, 0x34, 0x56)))[0]); struct.pack_into('<I', raw, 0xc, 600000 + h)
    items.append(bytes(raw))
blob = b''.join(items)
c = cpu()
heap = [0x0e800000]


def malloc(cc):
    n = (cc.r[4] + 7) & ~7
    cc.r[0] = heap[0]; heap[0] += n


c.stubs[0x08c5289c] = malloc


def ms2frames(cc):                                          # FUN_08cfb754 (FPU, not in the interpreter): ms -> half-frames
    cc.poke32(cc.r[7], cc.r[5] * 150 // 1000)               # = its trunc(ms / (20/3)) in double: floor(3 ms / 20)


c.stubs[0x08cfb754] = ms2frames
BLOB, RES, KEYP = 0x0e400000, 0x0e3ff000, 0x0e3ff100
for k, b in enumerate(blob):
    c.wb(BLOB + k, b)
c.poke32(RES, 0); c.poke32(RES + 4, 0); c.poke32(RES + 8, len(blob)); c.poke32(RES + 0xc, len(items)); c.poke32(RES + 0x10, BLOB)
c.poke32(KEYP, 0x00010300); c.poke32(KEYP + 4, 3)
for k in range(0x400):
    c.poke32(REPLY + 4 * k, 0)                              # the block is zeroed at allocation
c.r[15] = 0x0ff00000
err = None
try:
    c.call(FN, (REPLY, KEYP, RES), max_steps=3000000)
except Exception as ex:
    err = repr(ex)[:200]
ent = lambda k: (c.peek32(REPLY + 0x70 + 0x38 * k), c.peek32(REPLY + 0x70 + 0x38 * k + 4))
hot = [ent(10 + h) for h in range(1, 9)]
mem = [ent(k) for k in range(10)]
col = [c.peek32(REPLY + 0x498 + 4 * k) for k in range(8)]
want_hot = [((h << 16) | 4, (500000 + h) if h <= 3 else (600000 + h)) for h in range(1, 9)]
want_col = [0, 0, 0] + [word(EXTCOL[h]) for h in range(4, 9)]
check(err is None and [w & 0xffff0000 for w, _ in hot] == [h << 16 for h in range(1, 9)] and [m for _, m in hot] == [m for _, m in want_hot] and
      all(w != 0xffffffff for w, _ in mem) and col == want_col and c.peek32(REPLY + 0x70 + 0x38 * 19) == 0,
      f"the whole service: hot {[(hex(w), m) for w, m in hot]}, colours {[hex(x) for x in col]}, memory {[m for _, m in mem]}"
      f"{', error ' + err if err else ''}")
# ... and the deck's copy of that reply
d = cpu()
for k in range(0x200):
    d.poke32(REPLY + 4 * k, c.peek32(REPLY + 4 * k))
seen = {}
d.stubs[MEMCPY_FN] = lambda cc: seen.update(r=list(cc.r[4:7]))
d.call(SY['lk_deck'], (0x0ba2a2c4, REPLY + 0x70, 0x310), max_steps=3000)
lx = [(d.peek32(LX + 0x38 * k), d.peek32(LX + 0x38 * k + 4)) for k in range(5)]
lc = [d.peek32(LC + 4 * k) for k in range(8)]
check(lx == hot[3:] and lc == col and seen.get('r') == [0x0ba2a2c4, REPLY + 0x70, 0x310],
      f"lk_deck on that reply: LINKEXT {[(hex(w), m) for w, m in lx]}, LINKCOL {[hex(x) for x in lc]}")

# hot LOOPS through the same chain: the .DAT's hot 2 and the .EXT's hot 2 and 5 as loops (item
# +6 = 2, the loop end in ms at +0x10) -> the stock service sets +0 bit 0 and the loop end (+8) in entries 12 and 15;
# lk_deck keeps LINKEXT[1] whole (bit 0, the loop end); the stub's loop bits = B and E in a P8 build, B in a stock-DSP one
def loop_item(h, start, end, loop, tail=True):
    raw = bytearray(item(h, 'loop %d' % h if tail else '', EXTCOL.get(h, (1, 2, 3)) if tail else (0, 0, 0), tail=tail)[0])
    struct.pack_into('<I', raw, 0xc, start)
    if loop:
        struct.pack_into('<H', raw, 6, 2); struct.pack_into('<I', raw, 0x10, end)
    return bytes(raw)


items = [loop_item(h, 500000 + h, 0, False, tail=False) if h != 2 else loop_item(2, 500002, 504002, True, tail=False) for h in (1, 2, 3)]
items += [loop_item(h, 600000 + h, 600000 + h + 1000 * h, h in (2, 5)) for h in range(1, 9)]
blob = b''.join(items)
c = cpu()
heap = [0x0e800000]
c.stubs[0x08c5289c] = malloc
c.stubs[0x08cfb754] = ms2frames
for k, b in enumerate(blob):
    c.wb(BLOB + k, b)
c.poke32(RES, 0); c.poke32(RES + 4, 0); c.poke32(RES + 8, len(blob)); c.poke32(RES + 0xc, len(items)); c.poke32(RES + 0x10, BLOB)
c.poke32(KEYP, 0x00010300); c.poke32(KEYP + 4, 3)
for k in range(0x400):
    c.poke32(REPLY + 4 * k, 0)
c.r[15] = 0x0ff00000
err = None
try:
    c.call(FN, (REPLY, KEYP, RES), max_steps=3000000)
except Exception as ex:
    err = repr(ex)[:200]
heads = [c.peek32(REPLY + 0x70 + 0x38 * (10 + h)) for h in range(1, 9)]
ends = [c.peek32(REPLY + 0x70 + 0x38 * (10 + h) + 8) for h in range(1, 9)]
check(err is None and [w & 0xffff0001 for w in heads] == [h << 16 | (h in (2, 5)) for h in range(1, 9)] and
      ends[1] == 504002 and ends[4] == 605005,
      f"the whole service, hot loops on B (.DAT) and E (.EXT): heads {[hex(w) for w in heads]}, loop ends {ends[1]} / {ends[4]}"
      f"{', error ' + err if err else ''}")
d = cpu()
for k in range(0x200):
    d.poke32(REPLY + 4 * k, c.peek32(REPLY + 4 * k))
d.stubs[MEMCPY_FN] = lambda cc: None
d.call(SY['lk_deck'], (0x0ba2a2c4, REPLY + 0x70, 0x310), max_steps=3000)
lxw = [[d.peek32(LX + 0x38 * k + 4 * i) for i in range(14)] for k in range(5)]
check(all(lxw[k] == [c.peek32(REPLY + 0x70 + 0x38 * (14 + k) + 4 * i) for i in range(14)] for k in range(5)) and lxw[1][0] & 1 and
      lxw[1][2] == 605005, f"lk_deck keeps E's whole record in LINKEXT (loop bit, loop end {lxw[1][2]})")
for p8 in (1, 0):
    if not p8 and GONE_SL and RET.skip():               # the stock-DSP clamp is not in this app
        continue
    st = cpu()
    for k in range(70):
        st.poke32(LX + 4 * k, d.peek32(LX + 4 * k))
    for i in range(3):
        for w in range(14):
            st.poke32(SRC + 0x38 * i + 4 * w, c.peek32(REPLY + 0x70 + 0x38 * (11 + i) + 4 * w))
    st.poke32(SY['VAR_P8'], p8); st.wb(SY['VAR_LOOPMASK'], 0xff)
    st.stubs[SY['HOOK_RESUME']] = lambda cc: None
    st.stubs[SY['col_link']] = lambda cc: None
    st.call(SY['stub'], max_steps=200000)
    want = 0b10010 if p8 else 0b10
    check(st.rb(SY['VAR_LOOPMASK']) == want and st.rb(SY['VAR_MASK']) == 0xff,
          f"the stub on that list ({'P8' if p8 else 'stock-DSP'}): loop bits {st.rb(SY['VAR_LOOPMASK']):#x} want {want:#x}, mask "
          f"{st.rb(SY['VAR_MASK']):#x}")

# the whole record chain as built: rec_send -> the HOT CUE COLOR stage's rc_hook -> the send thunk,
# then get_colours: a REC over a stored, uncalled pad whose remembered colour (COLCACHE) is red shows no colour after a
# plain cue with HOT CUE COLOR OFF or a hot loop (the pads / markers then draw the MK2's green / orange), and the
# palette colour after a plain cue with ON - not the overwritten cue's red (verify_hotcue runs rc_hook alone)
if SY.get('COLOR_CACHE') and SY.get('COLOR_GET') and SY.get('COLOR_ST'):
    CC, GCF, CST, TRK = SY['COLOR_CACHE'], SY['COLOR_GET'], SY['COLOR_ST'], 0x0b6c41e4
    RED = 0x80ff0000
    for p8 in (0, 1):
        for en, flags, name in ((0, 4, 'OFF, a plain cue'), (1, 5, 'ON, a hot loop'), (1, 4, 'ON, a plain cue')):
            if not p8 and GONE_RS and RET.skip():       # rec_send's stock-DSP path not in this app
                continue
            c = cpu(); c.r[15] = 0x0fff0000
            c.poke32(SY['VAR_P8'], p8); c.poke32(SY['VAR_RECLET'], 0 if p8 else 2)
            c.poke32(TRK, 0x10300); c.poke32(TRK + 4, 0x12)
            for k in range(8):
                c.poke32(CC + 4 * k, RED if k == 1 else 0); c.poke32(CC + 44 + 4 * k, 0)
            for k, v in ((32, 0x10300), (36, 0x12), (40, 1)):
                c.poke32(CC + k, v)
            c.poke32(CST, en)
            for i in range(0, 0x100, 4):
                c.poke32(MSG + i, 0)
            c.poke32(MSG + 8, 0x404); c.poke32(MSG + 0x70, (2 if p8 else 2) << 16 | flags)
            sent = []
            c.stubs[0x08cfbd54] = lambda cc: sent.append(1)
            c.call(SY['rec_send'], (0x32, MSG), max_steps=40000)
            c.r[15] = 0x0fff0000; c.r[12] = CST
            c.call(GCF, (), max_steps=40000)
            b = c.peek32(CST + 0x10 + 4)
            ok = sent and (b != 0 and b != RED if name == 'ON, a plain cue' else b == 0)
            check(ok, f"chain {'P8' if p8 else 'stock-DSP'} REC B over a red stored pad, {name}: get_colours B {b:#x} "
                      f"({'the palette colour' if name == 'ON, a plain cue' else 'none'}), sent {len(sent)}")

print(f"{total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED") + RET.note('stock-DSP cases'))
sys.exit(1 if fails else 0)
