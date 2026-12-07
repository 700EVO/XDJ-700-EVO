"""Unit-test the register-on-press path of the 2x4 build (hc4.s eng_jump + ej_ident) on the SH-4 interpreter.

A cue that sits in none of the 3 DSP slots is registered on press by replaying the last 0x16 / 0x17 messages the deck
posted (TMPL16 / TMPL17).  After loading a track WITHOUT stored cues the deck posts no registration, so the templates
still name the PREVIOUS track; recording 4 cues and pressing the one that had lost its slot would register it for that
track and the deck would load it ("hot cue of another track", Bermuda instead of The Cordz).
ej_ident fills the identity words the way the deck's own builder FUN_08d2f142 does (MK2 FUN_0947a25c likewise asks
the current track), from the pending-track record 0x0b6c41e4 when the flag word 0x0b6c41e0 is set:
  +0x30 = rec+0x04 (track id)  +0x38 = rec+0x00 (device)  +0x3c = rec+0x08 (type)  +0x48 = rec+0x1c  +0x4c = rec+0x0c
  +0x50 = rec+0x10  +0x54 = rec+0x30  +0x58 = rec+0x34  +0x5c = rec+0x38
Everything else (cmd, slot flags +0x24, position +0x28 / +0x2c, remaining template words) is as before.
Templates / records below are the emulator captures (Bermuda load, then The Cordz without cues).
P8 builds (the 8 Hot Cue Preload builds, VAR_P8 = 1): the DSP mod's transplant puts a jump to its
pe_jump over eng_jump's entry (every cue its own deck slot, no LRU, no register-on-press), so the eng_jump cases are skipped
there and the redirect is checked instead; col_link runs on every build.
usage: verify_ident.py <app> <app>.syms.json
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
APP = open(sys.argv[1], 'rb').read()
SY = json.load(open(sys.argv[2]))
# hot cue carry-over: on an 8 Hot Cue Preload build the DSP mod's transplant sets VAR_COHOOK (its co_hook);
# the cases here test this stage's own paths, so the hook goes back to 0 (the DSP mod's verify_carry.py runs it with them)
_ch = SY.get('VAR_COHOOK')
if _ch and int.from_bytes(APP[_ch - 0x08000000:_ch - 0x08000000 + 4], 'little'):
    APP = APP[:_ch - 0x08000000] + bytes(4) + APP[_ch - 0x08000000 + 4:]
    print("VAR_COHOOK set (the DSP mod's carry-over hook): 0 here - verify_carry.py runs it")
CONV, MEMCPY, POST, FLAG, REC = 0x08cfbc2e, 0x08e1d2e0, 0x08d2eaba, 0x0b6c41e0, 0x0b6c41e4
words = lambda s: [int(x, 16) for x in s.split()]
T16_BERMUDA = words('00000000 00000000 00000016 00000000 00000000 00000000 00000000 00000000 00000000 00000001 00000657 '
                    '80b00000 00000003 00000000 00010300 0000000c 00000000 00000000 00000002 00000001 00000001 00000005 '
                    '00000003 00000000 00000000 00000000 00000000 00000000')
T17_BERMUDA = words('00000000 00000000 00000017 00000000 00000000 00000000 00000000 00000000 00000000 00000001 26666666 '
                    'ffff0000 00000003 00000000 00010300 0000000c 00000000 00000000 00000002 00000001 00000001 00000005 '
                    '00000003 00000000 00000000 00000000 00000000 00000000')
REC_CORDZ = words('00010300 00000012 0000000c 00000001 00000001 00007115 000030d4 00000002 00010300 00000012 00000001 '
                  '00000002 00000017 0000000d 00000000 00000001')
IDENT = {0x30: 0x04, 0x38: 0x00, 0x3c: 0x08, 0x48: 0x1c, 0x4c: 0x0c, 0x50: 0x10, 0x54: 0x30, 0x58: 0x34, 0x5c: 0x38}
total = fails = 0


def check(c, m):
    global total, fails
    total += 1
    if not c:
        fails += 1
        print("  FAIL:", m)


def run(cue, flag, slotcue=(0, 1, 2), use=(4, 5, 6), ms=7291, templates=True):
    c = CPU(bytearray(APP))
    c.r[15] = 0x0fff0000
    for i, w in enumerate(T16_BERMUDA if templates else [0] * 28):
        c.poke32(SY['TMPL16'] + 4 * i, w)
    for i, w in enumerate(T17_BERMUDA if templates else [0] * 28):
        c.poke32(SY['TMPL17'] + 4 * i, w)
    c.poke32(FLAG, flag)
    for i, w in enumerate(REC_CORDZ):
        c.poke32(REC + 4 * i, w)
    for i in range(3):
        c.write(SY['SLOTCUE'] + i, 1, slotcue[i])
        c.poke32(SY['SLOTUSE'] + 4 * i, use[i])
    c.poke32(SY['SLOTCTR'], max(use))
    c.poke32(SY['MSTAB'] + 4 * cue, ms)
    posted = []

    def conv(cc):
        cc.poke32(cc.r[5], 0x1234)               # half frames
        cc.poke32(cc.r[6], 0x56)                 # sample offset
    def memcpy(cc):
        for k in range(cc.r[6]):
            cc.write(cc.r[4] + k, 1, cc.read(cc.r[5] + k, 1))
        cc.r[0] = cc.r[4]
    def post(cc):
        posted.append([cc.peek32(cc.r[4] + 4 * i) for i in range(28)])
    c.stubs.update({CONV: conv, MEMCPY: memcpy, POST: post})
    slot = c.call(SY['eng_jump'], (cue,))
    return c, slot, posted


print("ej_ident literal / call sites")
check(SY.get('ej_ident') is not None, "ej_ident symbol")
P8_BUILD = struct.unpack_from('<I', APP, SY['VAR_P8'] - B)[0] == 1
_u16 = lambda a: struct.unpack_from('<H', APP, a - B)[0]
_ej = SY['eng_jump']
if P8_BUILD:
    print("P8 build (VAR_P8 = 1): eng_jump's entry jumps to the DSP mod's pe_jump; the register-on-press cases are skipped")
    _op = _u16(_ej)
    _to = struct.unpack_from('<I', APP, (_ej & ~3) + 4 + (_op & 0xff) * 4 - B)[0] if _op >> 8 == 0xd0 else None
    check(_op >> 8 == 0xd0 and _u16(_ej + 2) == 0x402b and _to is not None and not (0x080fa000 <= _to < 0x080fc000),
          f"eng_jump {_ej:#x}: mov.l @(n,pc),r0 / jmp @r0 -> {_to if _to is None else hex(_to)} (outside the 8 hot cues cave)")
else:
    check(struct.unpack_from('<I', APP, _ej - B)[0] == 0x2f962f86, "eng_jump's own entry (mov.l r8,@-r15 / mov.l r9,@-r15)")

if not P8_BUILD:                                       # the stock-DSP builds' register-on-press (eng_jump + ej_ident)
    print("miss with the current track record (flag set): identity from the record, the rest as before")
    c, slot, posted = run(cue=0, flag=1, slotcue=(3, 1, 2), use=(7, 5, 6))
    check(slot == 1, f"LRU victim = slot 1 (ages 7,5,6), got {slot}")
    check(len(posted) == 2 and posted[0][2] == 0x16 and posted[1][2] == 0x17, "0x16 then 0x17 posted")
    for m, tmpl in zip(posted, (T16_BERMUDA, T17_BERMUDA)):
        for off in range(0, 0x70, 4):
            got = m[off // 4]
            if off in IDENT:
                want = REC_CORDZ[IDENT[off] // 4]
            elif off == 0x24:
                want = (tmpl[9] & 0xffffff00) | 2 if tmpl[2] == 0x17 else 2
            elif off == 0x28 and tmpl[2] == 0x16:
                want = 0x1234
            elif off == 0x2c and tmpl[2] == 0x16:
                want = (tmpl[11] & 0xffff) | 0x56 << 16 | 0x80000000
            else:
                want = tmpl[off // 4]
            check(got == want, f"cmd {tmpl[2]:#x} +{off:#04x}: {got:#010x} != {want:#010x}")
    check(posted and posted[0][0x30 // 4] == 0x12, "registered for The Cordz (track 0x12), not Bermuda (3)")
    check(c.rb(SY['SLOTCUE'] + 1) == 0, "SLOTCUE[1] = cue A")

    print("no current track record (flag 0): the template's words stay")
    c, slot, posted = run(cue=0, flag=0, slotcue=(3, 1, 2), use=(7, 5, 6))
    check(len(posted) == 2, "0x16 / 0x17 posted")
    for m, tmpl in zip(posted, (T16_BERMUDA, T17_BERMUDA)):
        for off in IDENT:
            check(m[off // 4] == tmpl[off // 4], f"cmd {tmpl[2]:#x} +{off:#04x} kept")

    print("hit: nothing registered")
    c, slot, posted = run(cue=1, flag=1)
    check(slot == 1 and posted == [], f"cue B in slot 1: no post ({len(posted)})")

    print("miss with no captured templates (nothing registered since boot): no post, no slot (-1), state untouched")
    c, slot, posted = run(cue=3, flag=1, slotcue=(0, 1, 2), use=(4, 5, 6), templates=False)
    check(slot == 0xffffffff, f"eng_jump returns -1, got {slot:#x}")
    check(posted == [], f"nothing posted ({len(posted)})")
    check([c.rb(SY['SLOTCUE'] + i) for i in range(3)] == [0, 1, 2], "SLOTCUE unchanged")
    check(c.peek32(SY['VAR_MYREG']) == 0, "VAR_MYREG not bumped")
    check(c.peek32(SY['SLOTCTR']) == 6, "SLOTCTR unchanged")
    c, slot, posted = run(cue=3, flag=1, templates=True)
    check(slot == 0 and len(posted) == 2, f"the same miss with templates registers into the LRU slot 0 ({slot}, {len(posted)} posted)")

print("col_link (stub entry, 2026-11-10: every track's colours come with its cue list in LINKCOL; col_load is gone)")
if SY.get('COLOR_GET') and SY.get('COLOR_CACHE'):
    check('col_load' not in SY, "col_load is gone (get_colours no longer reads the ANLZ block)")
    c = CPU(bytearray(APP)); c.r[15] = 0x0fff0000
    LC = SY['LINKCOL']
    pub = [0x80ff0017, 0, 0x8000c4ff, 0x80ffe800, 0, 0, 0x80e6ff00, 0x801aff00]
    for k in range(8): c.poke32(LC + 4 * k, pub[k])
    c.poke32(REC, 0x10300); c.poke32(REC + 4, 0x12)
    CA = SY['COLOR_CACHE']
    for k in range(11): c.poke32(CA + 4 * k, 0x5a5a5a5a)
    keep = {i: 0x1000 + i for i in (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14)}
    for i, v in keep.items(): c.r[i] = v
    c.call(SY['col_link'], ())
    cache = [c.peek32(CA + 4 * k) for k in range(11)]
    check(cache == pub + [0x10300, 0x12, 1], f"cache = LINKCOL, key = the deck's track, valid ({[hex(x) for x in cache]})")
    check(all(c.r[i] == v for i, v in keep.items()) and c.r[15] == 0x0fff0000, "r4..r14 and the stack kept")
else:
    print("  (no HOT CUE COLOR stage in front: col_link returns at once)")

print(f"{total - fails}/{total} checks passed" if not fails else f"{fails} of {total} checks FAILED")
sys.exit(1 if fails else 0)
