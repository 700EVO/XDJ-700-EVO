"""Unit-test the WAVEFORM COLOR getter / setter (build_toggle.py; used by MY SETTINGS, build_mysettings.py) on the SH-4
interpreter, and that the UTILITY menu is stock (it has no WAVEFORM COLOR row).

The setter must run the same sequence as the XDJ-1000MK2's shortcut-page BLUE / RGB handlers (FUN_0951ef92 /
FUN_0951f0a8): device-ready check, then the stock settings routine (MK2 FUN_094454f8 = 700 FUN_08cfac26)
with (player, slot 3 = USB, value 1 BLUE / 3 RGB / 4 3Band) -- and, with a stick, write nothing itself.  The stock
routines and the OS sleep are stubbed here; the real chain (call -> settings task -> table + DEVSETTING.DAT, reboot,
import) needs the whole firmware and is not covered here.

  * getter: stock per-device byte 0x0a8be93a == 4 -> 2 (3Band), == 3 -> 1 (RGB), anything else -> 0 (BLUE)
  * player number derived exactly like the stock routines (table 0x0a8be54c: +0x98 == 1 or +0 == 0 -> +0x9c, else +0)
  * ready check fails (no stick): the setter routine is not called and nothing is waited for; the value is written
    straight into the table byte (one byte write, the live block untouched) so LINK playback can pick a colour
  * setter routine called once with (player, 3, 1|3); the setter itself never writes the table byte, the block or the file
  * accepted (live block holds the value): sleeps (dly_tsk(2)) until the settings task has applied it to the table byte,
    at most 25 times; rejected: no sleep at all
  * callee-saved registers and the stack are preserved

usage: verify_toggle.py <patched app>
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

APP = sys.argv[1]
B = 0x08000000
img = bytearray(open(APP, 'rb').read())
TAB = 0x0a8be93a                 # stock per-device waveform-colour byte (player 0)
BLK = 0x0a8d022a                 # live USB block byte 10 (what the stock routine writes)
PTAB = 0x0a8be54c                # own-player-number table
READY, STOCK, DLY = 0x08cfaa94, 0x08cfac26, 0x08e0335c
MAX_WAIT = 25
GET, SET = 0x080fc300, 0x080fc314  # wc_get at the start of the stage-2 cave, wc_set behind it
REC_PACK, REC_BUF, REC_IDX, REC_UNPACK = 0x08d69b92, 0x0b707dd0, 0x0e7341ec, 0x08d6a230
# the flash-persistence hook addresses (build_toggle.py .syms.json), given as argv[2] when available (stage output)
SYMS = json.load(open(sys.argv[2])) if len(sys.argv) > 2 and os.path.exists(sys.argv[2]) else None
# the UTILITY menu's record array is reached by these 8 literal-pool words only; all must hold the stock values again
UTIL_D = 0x0e709f28 - 0x08e36fcc
UTIL_LITS = {a: 0x08e634b4 + UTIL_D for a in (0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec)}
UTIL_LITS.update({a: 0x0e736750 for a in (0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8)})


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]


fails = total = 0


def check(cond, msg):
    global fails, total
    total += 1
    if not cond:
        fails += 1
        print("  FAIL", msg)


def cpu_new():
    c = CPU(bytearray(img))
    c.r[15] = 0x0d500000
    return c


# ---------------------------------------------------------------- the routines are where MY SETTINGS calls them
check((u16(GET) & 0xff00) == 0xd100 and u16(GET + 2) == 0x6010 and u16(GET + 4) == 0x8804, f"wc_get not at {GET:#x}")
check([u16(SET + 2 * i) for i in range(4)] == [0x4f22, 0x2f86, 0x2f96, 0x6043], f"wc_set not at {SET:#x}")
# ---------------------------------------------------------------- UTILITY menu stock (no WAVEFORM COLOR row)
if not os.environ.get('RGB_UTILITY_SHARED'):
    for a, v in UTIL_LITS.items():
        check(u32(a) == v, f"UTILITY menu literal {a:#x} = {u32(a):#x}, want stock {v:#x}")
    check(u32(0x0e736750 - UTIL_D) == 16, "UTILITY record count (ROM) stock 16")
else:   # stacked with mods that add UTILITY rows of their own (the combined build): just no WAVEFORM COLOR row among them
    rom = lambda a: a - UTIL_D if 0x0e709f28 <= a < 0x0e709f28 + (0x08e7c0f8 - 0x08e36fcc) else a
    arr, n = rom(u32(0x08dd23f4)), u32(rom(u32(0x08dd23f0)))
    def ustr(a):
        a, t = rom(a & 0x1fffffff), ''
        while u16(a):
            t += chr(u16(a)); a += 2
        return t
    labels = [ustr(u32(arr + 0x34 * i)) for i in range(n)]
    # the Tweaks MONO stage (Combined s15h) adds exactly one row named MONO WAVEFORM COLOR (the
    # blue look's base colour, not this stage's mode toggle); any other row with WAVEFORM in its name still fails
    check(16 <= n <= 40 and 'PLAY MODE' in labels and labels.count('MONO WAVEFORM COLOR') <= 1 and
          not any('WAVEFORM' in t for t in labels if t != 'MONO WAVEFORM COLOR'),
          f"UTILITY menu ({n} rows): no WAVEFORM COLOR row (MONO WAVEFORM COLOR: the s15h row, at most once)")

# ---------------------------------------------------------------- getter
for byte, want in ((3, 1), (1, 0), (0, 0), (2, 0), (4, 2), (5, 0), (255, 0)):
    c = cpu_new(); c.wb(TAB, byte)
    r = c.call(GET)
    check(r == want, f"getter table byte {byte}: got {r}, want {want}")

# ---------------------------------------------------------------- setter
SENT = [0x11111111 * (i + 1) & 0xffffffff for i in range(16)]


def run_set(index, ready=1, accept=True, apply_after=1, table0=3, blk0=0x55, flag=0, t0=0, alt=1):
    """apply_after = number of dly_tsk calls after which the simulated settings task has written the table byte
    (None = never)."""
    c = cpu_new()
    log = {'ready': [], 'stock': [], 'dly': []}
    c.wb(TAB, table0); c.wb(BLK, blk0)
    c.poke32(PTAB, t0); c.poke32(PTAB + 0x98, flag); c.poke32(PTAB + 0x9c, alt)
    state = {}

    def ready_stub(cpu):
        log['ready'].append((cpu.r[4], cpu.r[5]))
        for i in range(0, 8): cpu.r[i] = 0xdeadbee0 + i
        cpu.r[0] = ready

    def stock_stub(cpu):
        log['stock'].append((cpu.r[4], cpu.r[5], cpu.r[6]))
        value = cpu.r[6]
        state['value'] = value
        if accept:
            cpu.wb(BLK, value)                 # live block byte 10 (local memory)
            if apply_after == 0:
                cpu.wb(TAB, value)             # the settings task had already run
        for i in range(0, 8): cpu.r[i] = 0xdeadbee0 + i

    def dly_stub(cpu):
        log['dly'].append(cpu.r[4])
        if apply_after is not None and len(log['dly']) >= apply_after and 'value' in state:
            cpu.wb(TAB, state['value'])        # the settings task applied the block
        cpu.r[0] = 0
        for i in range(1, 8): cpu.r[i] = 0xdeadbee0 + i
    def pack_stub(cpu):                        # the setter ends by calling the flash packer (REC_PACK); a no-op here
        log['pack'] = log.get('pack', 0) + 1
        for i in range(0, 8): cpu.r[i] = 0xdeadbee0 + i
    c.stubs[READY & 0x1fffffff] = ready_stub
    c.stubs[STOCK & 0x1fffffff] = stock_stub
    c.stubs[DLY & 0x1fffffff] = dly_stub
    c.stubs[REC_PACK & 0x1fffffff] = pack_stub
    for i in range(8, 15):
        c.r[i] = SENT[i]
    c.call(SET, (index,))
    return c, log


for index, value in ((0, 1), (1, 3), (2, 4)):
    # player number derivation (stock expression)
    for flag, t0, alt, want in ((1, 2, 4, 4), (0, 3, 4, 3), (0, 0, 4, 4), (1, 0, 2, 2), (5, 1, 3, 1)):
        c, log = run_set(index, flag=flag, t0=t0, alt=alt, table0=4 - value)
        check(log['ready'] == [(want, 3)], f"setter({index}) player flag={flag} t0={t0} alt={alt}: ready args {log['ready']}, want [({want}, 3)]")
        check(log['stock'] == [(want, 3, value)], f"setter({index}) player {want}: stock args {log['stock']}, want [({want}, 3, {value})]")
    # accepted, settings task applies after k sleeps
    for k in (0, 1, 2, 7, MAX_WAIT):
        c, log = run_set(index, apply_after=k, table0=4 - value)      # the table still holds the other setting
        check(c.rb(TAB) == value, f"setter({index}) apply_after={k}: table byte {c.rb(TAB)}, want {value}")
        check(len(log['dly']) == k, f"setter({index}) apply_after={k}: {len(log['dly'])} sleeps")
        check(all(t == 2 for t in log['dly']), f"setter({index}): sleep ticks {log['dly']}")
        check(len(log['stock']) == 1, f"setter({index}): stock routine called {len(log['stock'])}x")
        check(c.rb(BLK) == value, f"setter({index}): live block byte {c.rb(BLK)}")
        check(all(w[0] != (TAB & 0x1fffffff) for w in c.writes), f"setter({index}) apply_after={k}: setter itself wrote the table byte")
        check(all(w[0] != (BLK & 0x1fffffff) for w in c.writes), f"setter({index}) apply_after={k}: setter itself wrote the block byte")
        check(all(c.r[i] == SENT[i] for i in range(8, 15)), f"setter({index}): callee-saved registers changed")
        check(c.r[0] == 1, f"setter({index}) apply_after={k}: returns {c.r[0]:#x}, want 1 (handed to the stock routine)")
        check(log.get('pack', 0) == 1, f"setter({index}) apply_after={k}: flash packer called {log.get('pack', 0)}x, want 1")
    # never applied (task busy): bounded wait, table untouched, no silent write by the setter
    c, log = run_set(index, apply_after=None, table0=2)
    check(len(log['dly']) == MAX_WAIT, f"setter({index}) never applied: {len(log['dly'])} sleeps, want {MAX_WAIT}")
    check(c.rb(TAB) == 2, f"setter({index}) never applied: table byte {c.rb(TAB)} (the setter must not write it)")
    check(all(c.r[i] == SENT[i] for i in range(8, 15)), f"setter({index}) never applied: callee-saved registers changed")
    # ready check fails (no stick): the value goes straight into the table byte, and nothing else happens
    c, log = run_set(index, ready=0, table0=2)
    check(log['stock'] == [] and log['dly'] == [], f"setter({index}) not ready: stock {log['stock']} dly {log['dly']}")
    check(c.rb(TAB) == value, f"setter({index}) not ready: table byte {c.rb(TAB)}, want {value}")
    check(c.rb(BLK) == 0x55, f"setter({index}) not ready: live block byte changed")
    check([w for w in c.writes if w[0] == (TAB & 0x1fffffff)] == [(TAB & 0x1fffffff, 1, value)],
          f"setter({index}) not ready: table writes {[w for w in c.writes if w[0] == (TAB & 0x1fffffff)]}")
    check(len(log['ready']) == 1, f"setter({index}) not ready: ready check called {len(log['ready'])}x")
    check(all(c.r[i] == SENT[i] for i in range(8, 15)), f"setter({index}) not ready: callee-saved registers changed")
    check(c.r[0] == 0, f"setter({index}) not ready: returns {c.r[0]:#x}, want 0 (nothing saved)")
    check(log.get('pack', 0) == 1, f"setter({index}) not ready: flash packer called {log.get('pack', 0)}x, want 1 (the record packer runs on every path)")
    # stock routine rejects (block not updated): no sleeping
    c, log = run_set(index, accept=False, apply_after=None, table0=2)
    check(len(log['stock']) == 1 and log['dly'] == [], f"setter({index}) rejected: stock {len(log['stock'])}x dly {log['dly']}")
    check(c.rb(TAB) == 2, f"setter({index}) rejected: table byte changed")
    check(c.r[0] == 0, f"setter({index}) rejected: returns {c.r[0]:#x}, want 0")
    check(all(c.r[i] == SENT[i] for i in range(8, 15)), f"setter({index}) rejected: callee-saved registers changed")

# ---------------------------------------------------------------- flash record hooks (wc_pack / wc_unpack)
# build_toggle.py PLAYER_COPY: False = no player copy - pack keeps byte 5 whole, unpack sets BLUE whatever the record
# holds; True = the colour is kept on the player in byte 5 bits 6..7.
import re
PLAYER_COPY = bool(re.search(r'^PLAYER_COPY = True\s*$', open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                          'build_toggle.py')).read(), re.M))
print(f"  record hooks: PLAYER_COPY = {PLAYER_COPY} ({'colour kept on the player' if PLAYER_COPY else 'no player copy, boot = BLUE'})")
if SYMS:
    CH = SYMS['chain']
    # pack: DEVSET_COLOR (1 BLUE / 3 RGB / 4 3Band) -> byte 5 bits 6..7 (code 0 / 1 / 2; not byte 6 bits 3..4,
    # which the stock packer rewrites); other bits of byte 5 kept, bytes 4 / 6 untouched; chained, regs intact
    for dev, code in ((1, 0), (3, 1), (4, 2), (0, 0), (2, 0)):
        for idx in (0, 1):
            for old in (0x00, 0xff, 0x80, 0xc0, 0x3f, 0x18, 0xe7):
                c = cpu_new()
                c.wb(TAB, dev)
                rb = REC_BUF + idx * 40
                c.poke32(REC_IDX, idx)
                c.wb(rb + 4, 0x5a); c.wb(rb + 5, old); c.wb(rb + 6, 0xa5)
                got = {}
                c.stubs[CH['pack'] & 0x1fffffff] = lambda cc: got.update(r=list(cc.r))
                for i in range(8, 15): c.r[i] = SENT[i]
                c.call(SYMS['wc_pack'], (0x1111, 0x2222))
                b = c.rb(rb + 5)
                # without the player copy wc_pack keeps byte 5 whole: bit 6 is PHASE METER
                # STACKED's (Tweaks s10 pm_pack), bit 7 is GATE CUE's
                want = ((old & 0x3f) | (code << 6)) if PLAYER_COPY else old    # (byte 5 kept whole)
                check(b == want, f"wc_pack dev {dev} idx {idx} old {old:#x}: byte5 {b:#x}, want {want:#x}")
                check(c.rb(rb + 4) == 0x5a and c.rb(rb + 6) == 0xa5, f"wc_pack dev {dev} idx {idx}: bytes 4 / 6 untouched")
                r = got.get('r', [0] * 16)
                check(r[4:6] == [0x1111, 0x2222] and r[8:15] == [SENT[i] for i in range(8, 15)],
                      f"wc_pack dev {dev} idx {idx}: chained with r4/r5/r8..r14 intact")
    # unpack: byte 5 bits 6..7 -> DEVSET_COLOR (0->BLUE 1 / 1->RGB 3 / 2->3Band 4 / 3 unused->BLUE); r5=0 -> BLUE; byte 5 bits
    # 0..5 and every bit of byte 6 (the player number, the old place) ignored
    for flag in (0, 1):
        for bits, devwant in ((0, 1), (1, 3), (2, 4), (3, 1)):
            c = cpu_new()
            rec = 0x0c500000
            c.wb(rec + 5, (bits << 6) | 0x3f)       # bits 0..5 = stock + QUANTIZE BEAT VALUE, must be ignored
            c.wb(rec + 6, 0xff)                     # byte 6 (player number, HOT CUE COLOR, the old colour bits) ignored
            c.wb(TAB, 0x77)
            got = {}
            c.stubs[CH['unpack'] & 0x1fffffff] = lambda cc: got.update(r=list(cc.r))
            for i in range(8, 15): c.r[i] = SENT[i]
            c.call(SYMS['wc_unpack'], (rec, flag))
            want = (devwant if flag else 1) if PLAYER_COPY else 1
            check(c.rb(TAB) == want, f"wc_unpack flag {flag} bits {bits}: DEVSET_COLOR {c.rb(TAB)}, want {want}")
            r = got.get('r', [0] * 16)
            check(r[4:6] == [rec, flag] and r[8:15] == [SENT[i] for i in range(8, 15)],
                  f"wc_unpack flag {flag} bits {bits}: chained with r4/r5/r8..r14 intact")
else:
    print("  (wc_pack / wc_unpack hook tests skipped: no .syms.json given)")

print(f"  {total - fails}/{total} checks passed")
print("RESULT:", "OK" if fails == 0 else "FAIL")
sys.exit(1 if fails else 0)
