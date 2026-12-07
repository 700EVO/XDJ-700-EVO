# The one MY SETTINGS engine

Code: `XDJ-700/lib/xdjtools/ms_engine.py` (engine text), `lib/xdjtools/devsetting.py` (ds_write), `lib/xdjtools/verify_myrows.py`
(unit test).

BROWSE > MENU > MY SETTINGS: LOAD, SAVE, BACKGROUND COLOR (stock), then our rows WAVEFORM COLOR, PLAYHEAD POSITION,
PHASE METER TYPE. One engine owns the popup's three pool words, modelled on the stock XDJ-1000MK2's id-driven engine. (A
stage that hooked the pool words on its own would chain behind the others and break the row order.)

| build | installer | rows |
|---|---|---|
| Combined (all variants) | s16 `XDJ700 Colored Waveforms/src/build_mysettings.py <in> <out> <s05.syms> <s12.syms> <s10.syms>` (page after s15f) | WAVEFORM COLOR, PLAYHEAD POSITION, PHASE METER TYPE |
| Tweaks standalone | stage 13 `src/build_myrows.py` (own page after stage 12) | PLAYHEAD POSITION, PHASE METER TYPE |
| Colored Waveforms standalone | stage 7 `build_mysettings.py <in> <out>` (0x080fb000) | WAVEFORM COLOR |

The stages that own a value export only a getter / setter: s05 `wc_get` / `wc_set` (unchanged), s12 `wp_get` / `wp_set`
(stick part = `ds_write`), s10 `pm_get` / `pm_set`. `install()` asserts the three pool words are still stock, so a second
writer fails the build; Combined check_combined [6b] checks s15f stock, the final words in the s16 page and the row
table = the stages' syms.

## The MK2 engine and ours

| role | MK2 | 700 stock | ours |
|---|---|---|---|
| main list | FUN_092b59f8 (rows with ids 0x301..0x304, show 0x092b5d72) | inlined in FUN_08b8a9f0, show via pool 0x08b8afe8 | `ms_show` (pool 0x08b8afe8): rows {style, attr 1, 0, label} appended while the popup has room, then the stock show |
| select | FUN_092b66b0: depth 1 dispatch on the row id, depth 2 on the sub-list id at L+4 | FUN_08b8ca40 / FUN_08b8cc3a | `ms_push` (pool 0x08b91828): depth 0 on our row (unsigned `row - first < count` + the label's first 8 bytes) -> `open` = the row's sub-list id, target resolved, then the stock BACKGROUND COLOR entry (0x69fc = 1, refresh, 0x6a04 / 0x6a00 = row); depth 1 with `open` -> option i = L[1] + row -> setter, message, stock option tail; everything else -> stock (another depth keeps `open`) |
| sub-list | FUN_092b3de8 (dispatch on the open id; tick 0x5e from the getter) | `0x69fc == 1` branch of FUN_08b8a9f0 | `ms_build` (pool 0x08b998d0): only `open && 0x69fc == 1 && p3+0x7c != 1 && mode < 2`, else `open = 0` + stock |
| target | FUN_092b5d90 getSelPlayerAndDevice | FUN_08b8c320 (same code) | `ms_target`: FUN_08b8c320, own number -> 0; PEER = player 1..0x10 with slot 3 (USB) or 2 (SD); a peer's other device (CD, slot 1 / 4 / 0) = PEER with ts 0 (never usable); everything else OWN (0, 3) |
| setter | FUN_094454f8(p, s, v) | FUN_08cfac26 (no stock caller) | WAVEFORM COLOR: OWN wc_set, PEER FUN_08cfac26(p, s, 1/3/4); PLAYHEAD: OWN wp_set, PEER ds_write(p, s, 13, 2/1) |
| message | FUN_09446d3a(0x7b, 5000) after every pick | FUN_08cfc2a2 | OWN: when the setter returns 1 and the row asks (WAVEFORM COLOR only, as before); PEER: when the settings request was idle (the setter posted) |

Row ids continue the MK2's numbering: WAVEFORM COLOR 0x304 / sub-list 0x1000 (the MK2's own), PLAYHEAD POSITION 0x305 /
0x1100, PHASE METER TYPE 0x306 / 0x1200; option k = sub + 1 + k. The 700's row slots have no id word, so a row is
identified by its index range plus label0.

Row record (0x2c bytes): `+0 n, +1 flags (bit 0 message; bits 4..6 PEER default option), +2 dbyte (DEVSETTING data byte,
0xff = player setting), +3 pkind (0 none, 1 stock setter, 2 ds_write), +4 id, +6 sub, +8 label, +0xc title, +0x10 opts,
+0x14 vals, +0x18 label0 (8 bytes), +0x20 get, +0x24 set, +0x28 pcodes`. Engine state ME at the page start (initialised
by the image, its own 32-byte line; code from +0x20): `+0 first (0xff none), +1 count, +2 open, +4 tp (0 = OWN), +5 ts`.

## LINK peer target

As on the MK2, when another player's USB stick is being accessed (a LINK source), the settings are written to that stick.
Browsing a LINK player's USB / SD, WAVEFORM COLOR and PLAYHEAD POSITION tick from and write to that stick's
DEVSETTING: the setter marks the per-device entry pending (`0x0a8be6a8 + p*0x3fc + s*0xa4 + 0xa0 |= 8`), changes byte 10 /
13 in player row p's block (`0x0a8d0150 + p*0x11c + 0xd0 USB / 0xf0 SD`) and posts event 0x1000 (p, s) on the settings
request 0x0ba34c7c; the stock settings task FUN_08d97e7c sends packet 0x48 (DevSet external write, the 32-byte block)
with FUN_08d9a36c, the peer's FUN_08cfb0b0 applies it to its row 0, its task writes DEVSETTING.DAT and replies 0x49.
Ticks for a peer read the mirror block (what will be sent); an unknown code or a missing block ticks the row's default
(BLUE, shown as MONO / CENTER). PHASE METER TYPE is a player (MY SETTINGS) value: always OWN; it reaches a stick through MY SETTINGS
SAVE, which stock already sends to the browsed device (packet 0x37, our ms_save_tail puts byte 29).

| packet (UDP 50002) | 700 sender | 700 receiver | meaning |
|---|---|---|---|
| 0x0a | FUN_08da32ee | FUN_08cf6654 | player row (DEVSETTING blocks at +0xd0 / +0xf0), not imported while pending |
| 0x35 / 0x36 | ~0x08d99916 / ~0x08d99ab6 | FUN_08cf8924 / FUN_08cf89ea | MYSETTING external read / reply |
| 0x37 / 0x38 | FUN_08d99cba / ~0x08d9a044 | FUN_08cf8bdc / FUN_08cf8dc4 | MYSETTING external write / done |
| 0x48 | FUN_08d9a36c | FUN_08cfb0b0 | DEVSETTING external write (block at 0x28: byte 10 at 0x32, byte 13 at 0x35) |
| 0x49 | FUN_08d9a5ca / task | FUN_08cf90e2 | DEVSETTING write done ([0x24] player, [0x25] slot, [0x26] result) |

**Greying, knob `GREY_MK2` (default 1; 0 = no greying, RESEARCH in Combined `src/check_env.py`).** A DEVSETTING row
(pkind != 0: WAVEFORM COLOR, PLAYHEAD POSITION) greys exactly as the stock XDJ-1000MK2 greys its WAVEFORM COLOR row 0x304
in FUN_092b59f8; PHASE METER TYPE (a player value; on the MK2 / CDJ-3000 a SHORTCUT tile that never greys) never greys.
PLAYHEAD POSITION has no MK2 row: the CDJ-3000 greys its WAVEFORM CURRENT POSITION together with its WAVEFORM COLOR (both in
its SHORTCUT "media" group, skin16 layout 5.7_shortCut_190807.csv; observed on the CDJ-3000: grey with no media and with
a mounted stick not yet browsed, enabled once the USB is browsed), so it takes the same rule.
- `ms_devok(ctx)` (ms_show, once per show; ctx = L - 0x1a980): enabled when the side's source record
  `src = ctx[0x6970 + side * 4]` and `*src` exist, on the LINK side (side 0) the cursor item's kind byte
  `ctx + 0x64ca + (ctx[0x10c7c] + ctx[0x10c80]) * 0x14` is not 'V' / 'W', the player `p = (*src)+4 ? (*src)+8 : 0`
  (own number -> 0) has player row +0x8b bit 7 (the MK2's FUN_09444f8c; 700 rows 0x0a8d0150, stride 0x11c) and the media
  record `0x0a8be6b4 + p * 0x3fc + s * 0xa4` (s = src[1]; none for p >= 0x45 or s >= 6; the MK2's FUN_0943ebdc with its
  0xa8 stride, same fields below 0x80) has +0x7e == 1. Greyed = attr 0x463 (the MK2's and the stock 700's own greyed value,
  LOAD while playing) instead of 1. The 700 offsets of the LINK-side item check are derived from the MK2's (0x1a82c /
  0x1a830 / 0x665a, stride 0x18) through the stock LOAD / SAVE twin (MK2 0x1a830 / 0x6658 / 0x18 = 700 0x10c80 / 0x64c8 /
  0x14). What the kinds are: 'V'
  (0x56) = a DJ-software CONTROL MODE row of the LINK root list (MK2 stores 0x092a5948 / 0x092a59aa / 0x092a59e4; 700
  store 0x08b80d34, written when ctx+0x64a0 != 0), 'W' (0x57) = the DJM row (device 0x21; MK2 0x092a5a32, 700
  0x08b80d7c), both from the LINK-root builders (MK2 FUN_092a5716 / 700 FUN_08b80b08); the stock 700 'W' handler
  FUN_08b92cd0 indexes the list exactly as ms_devok does (0x08b92d18..0x08b92d42), and a whole-image scan for the
  `cmp/eq #86` + `cmp/eq #87` pair finds no other V / W reader (stock 700: GUI 0x08e6568c / 0x08e6fc78 only, the twins of
  MK2 0x095f7a04 / 0x09601ff0; dspcpu: those + ms_devok; MK2: those + its 0x303 / 0x304 rules): the rule is MK2-exact.
  'Q' (0x51) is LINK player 2's kind (a per-player table entry, the same for its USB and SD rows). The MK2's BACKGROUND
  COLOR (0x303) V / W test runs on side 0 only and the 700 builds its BACKGROUND COLOR row on sides 1 / 2 only, so that
  half has nothing to port. With the LINK cursor on a CONTROL MODE row, WAVEFORM COLOR is greyed on the MK2 and on the
  700 alike.
- `ms_push`: a push on one of our rows whose slot attr has bit 10 (0x463) does nothing at all (no refresh, no sub-list, ME
  untouched). On the MK2, with the media record's +0x7e at 2 the row is greyed, the cursor reaches it, the push leaves the
  popup as it was; with +0x7e = 1 the row is enabled. (BACKGROUND COLOR is a stock 700 row with its own show / hide rule,
  untouched here.)
- Tests: verify_myrows grey_tests (22 conditions x 3 rows: attr per row, push no-op on a greyed row, open otherwise;
  the target matrix: target None = no source record = greyed, its push a no-op).

With GREY_MK2=0 no row is greyed. The PEER handling below does not depend on the knob:
- OWN target (own USB, no browse item, rekordbox on a computer, the SHORTCUT tiles): exactly as before; colour
  and playhead work without a stick (wc_set / wp_set handle it).
- PEER target that is not usable: the pick is a **silent no-op** (no write, no request post so no 15 s wait in the
  settings task, no message, popup closed by the stock tail). Usable = FUN_08cfaa94(p, s) == 1 (device state 2 and the
  peer advertises row +0x8b bit 7), block magic 0x12345678 present (a broadcast arrived), and the peer's address word
  `0x0a8be6a8 + p*0x3fc` non-zero (FUN_08cf44ec; without it FUN_08d9a36c would skip the send), the browsed device a
  USB / SD slot (a peer's CD etc. has no DEVSETTING: ts 0, its ticks show the row's default), and the settings request
  idle (+0x3c == 0xff and +0 == 0). Busy: the stock setter would only set pending bit 8 and change
  the mirror byte without a post, so the importer stops refreshing that peer's block with a value its stick never got;
  the engine skips the call instead (the MK2 writes + shows "saved" there).
- Remaining stock behaviour (MK2-identical): a usable peer that ignores 0x48 makes the settings task wait up to 15 s
  and log a timeout; own picks during that wait are not posted (wc_set then reports "saved" after its own wait); a
  peer pick during that wait is a no-op (busy, above).

### Remote SAVE of PHASE METER TYPE

"MYSETTING byte 29" is rekordbox data byte 29 = **body + 0x25** (file offset 0x8d; body + 0x1d is data byte 21, needle
lock, which a stock 700 writes as 0). Saving to a peer's USB writes body + 0x25 = 0x81 for TYPE 2, with a valid CRC.
Path: event 0x20 -> FUN_08d994a8 + ms_save_tail -> 0x37 sender FUN_08d99cba (body + 0x25 -> packet 0x4d, 0x08d99f20) -> peer
receiver FUN_08cf8bdc (packet 0x4d -> body + 0x25, 0x08cf8d3a) -> MYSETTING.DAT; the peer's LOAD applies it through
ms_load / pm_frombody. The MK2 does the same (sender FUN_094f6f18 copies +0x25 -> 0x4d at 0x094f7178; its builder writes
+0x25 at 0x094f6760).

Behaviour of the peer cases: a peer that is not usable (peer address word 0 / device state 0 / request busy) makes the pick
a no-op: the popup closes, no message, no write, no post, no wait. Unplugging the peer's stick cannot produce this, because
the stock browse closes the popup and empties the LINK list first. "No browse item" is unreachable (stock opens no MY
SETTINGS in an empty LINK list). A player rebooted on a stick written by a peer mounts its RGB / LEFT values from it.

## ds_write

`ds_write(r4 player, r5 slot, r6 byte, r7 value) -> r0` (devsetting.py, emitted into s12's page after wp_get) is the
stock FUN_08cfac26 sequence with the byte as a parameter: own number -> 0, FUN_08cfaa94 ready, block magic (wp_set's
guard), lock, pending flag |= 8, block byte, unlock, idle request -> lock, +0x3c = p, +0x40 = s, set_flg(*0x0a8bcde8,
0x1000), unlock; r0 = 1 when the byte went into the block. No clamp, no log calls. wp_set = WS, REC_PACK, then
`ds_write(0, 3, 13, v)` and WS+1 = v when it returned 1 (WS+1 is stored after the unlock).
WAVEFORM COLOR keeps the stock setter (wc_set lives in s05, before s12, and its cave is full).

## Tests

- `verify_myrows.py <app> <engine syms>` (every build): show (stock counts 2..7, ME), push (open / stale label / row <
  first / stock rows / other popups / depths), every option of every row with set r0 0 / 1, the target matrix (OWN:
  (0,3), (own,3), (0x11,4), untouched, item NULL; PEER: (2,3), (2,2), (3,3), (4,2); a peer device without a stick:
  (5,1), (2,4), (2,0); request idle / busy), the not-usable-peer no-ops (not ready, no magic, no address, ready 2,
  request busy (+0x3c / +0), no stick on the device: no write except the popup state, no call, no message, popup
  closed), the build drops and every tick (getter values, stick codes, unknown code, no block, no stick), and
  ds_write vs the stock FUN_08cfac26 for byte 10 (p 0 / own / 2 / 3, s 2 / 3, v 1 / 3 / 4, ready 0 / 1, request idle /
  busy x2: identical RAM writes and lock / unlock / set_flg calls), magic absent, other bytes.
- verify_phasemeter (pm_get / pm_set), verify_wcp (wp_get, wp_set with r0), check_combined [6] / [6b].

## Option texts

WAVEFORM COLOR's sub-list reads **MONO / RGB / 3BAND** (`ms_engine.WC_OPTS`; the first entry is not the stock "BLUE"
string). Only the text: the stick codes stay 1 / 3 / 4, so MONO is the stick's BLUE for every
other player. The base colour of MONO is the Combined UTILITY row MONO WAVEFORM COLOR (s15h, `docs/mono_FINDINGS.md`);
MY SETTINGS does not show it. verify_myrows checks the option texts in the image.
