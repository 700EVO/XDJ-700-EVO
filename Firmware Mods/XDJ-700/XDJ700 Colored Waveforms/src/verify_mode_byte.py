"""Wiring check of the BLUE/RGB byte (static, on the patched app).

The mode is the STOCK per-device settings byte 0x0a8be93a (byte 10 of DEVSETTING.DAT for this player), like on the MK2:
  * LINK track settings: the waveform renderers read the DECK TRACK's colour through TRKCOLP
    (0x080fc008, build_rgb.py), initialised to 0x0a8be93a (own media) and pointed at TRKCOL by build_link.py's load latch
    for a LINK track -> TRKCOLP: one literal in the shared RGB body (detail + PERFORM share one
    routine in the far page) + the overview's + the latch's = 3;
    0x0a8be93a: the TRKCOLP initial value, the latch's own case, the getter/setter, the flash packer / unpacker = 5 words
    in the caves (the pick side stays on the own byte, so it follows every DEVSETTING.DAT import).  The far page is
    scanned exactly over its 8 KB (RGB_BAND3 .. +0x2000, found by findtag's marker): the dead .2EX page right after it
    holds a DEVSETTING literal of its own;
  * the setter (MY SETTINGS > WAVEFORM COLOR) changes it the way the MK2's shortcut page does: stock ready check FUN_08cfaa94, then the stock
    setter FUN_08cfac26 (-> settings task -> table + DEVSETTING.DAT) -> exactly 1 literal to each, plus the OS sleep
    dly_tsk (bounded wait for the settings task) and the own-player table; the stock routines are untouched;
  * nothing may point at a private mode byte (cave 0x080fc000, first word).

usage: verify_mode_byte.py <patched app>"""
import sys, struct
img = open(sys.argv[1], 'rb').read(); B = 0x08000000
CAVES = (0x080fc000, 0x080ff000)           # all cave stages live here
TAB, STOCK, BLK = 0x0a8be93a, 0x08cfac26, 0x0a8d022a
READY, DLY, PTAB = 0x08cfaa94, 0x08e0335c, 0x0a8be54c
u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
FAR = next((a for a in range(0x080f8000, 0x0a000000, 0x1000) if a - B + 0x1f10 <= len(img) and u16(a + 0x1f00) == 0xe2ff), None)
assert FAR, "no far page (findtag's marker)"
lits = {}
for a in sorted(set(range(CAVES[0] - B, CAVES[1] - B, 2)) | set(range(FAR - B, FAR + 0x2000 - B, 2))):
    v = struct.unpack_from('<I', img, a)[0]
    lits.setdefault(v, []).append(B + a)
u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
ok = True


def expect(addr, n, what):
    global ok
    got = len(lits.get(addr, []))
    print(f"  {addr:#010x} ({what}) referenced by {got} literal(s) in the caves, expected {n}")
    ok &= got == n


TRKCOLP = 0x080fc008
expect(TAB, 5, "stock waveform-colour byte: TRKCOLP initial value, LINK latch (own media), getter/setter, flash packer, flash unpacker")
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import linklayout as LL
if LL.image_sepmsg(img):     # + the colour-change watcher wf_body in the LINK low cave (a reader)
    expect(TRKCOLP, 4, "deck track's colour pointer TRKCOLP: the shared RGB body (detail + PERFORM), overview (readers), LINK "
                       "latch (writer), the LINK colour-change watcher (reader)")
else:
    expect(TRKCOLP, 3, "deck track's colour pointer TRKCOLP: the shared RGB body (detail + PERFORM), overview (readers), LINK latch (writer)")
ok &= u32(TRKCOLP) == TAB
expect(STOCK, 1, "stock MK2-style setter FUN_08cfac26: setter")
expect(READY, 1, "stock ready check FUN_08cfaa94 (= MK2 FUN_0944533c): setter")
expect(DLY, 1, "stock dly_tsk: setter (bounded wait)")
expect(PTAB, 2, "own-player table: setter, LINK sync + latch (this player's number)")
expect(BLK, 1, "live USB block byte 10: setter")
expect(0x080fc000, 0, "old private mode byte")
# the stock routine we call must be the original one
pro = [u16(STOCK + 2 * i) for i in range(6)]
print("  FUN_08cfac26 prologue", [hex(w) for w in pro])
ok &= pro == [0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x4f12]
ok &= [u16(READY + 2 * i) for i in range(5)] == [0x4f12, 0xd678, 0xe098, 0x600c, 0x006e]
ok &= [u16(DLY + 2 * i) for i in range(4)] == [0x2fe6, 0x4f22, 0x7ff8, 0xd21a]
ok &= u32(0x08cfac78) == PTAB
ok &= u32(0x08cfae74) == BLK and u32(0x08cfae84) == 0x0ba34c7c and u32(0x08cfae88) == 0x0a8bcde8 and u32(0x08cfae8c) == 0x08e009ac
print("RESULT:", "OK" if ok else "FAIL")
sys.exit(0 if ok else 1)
