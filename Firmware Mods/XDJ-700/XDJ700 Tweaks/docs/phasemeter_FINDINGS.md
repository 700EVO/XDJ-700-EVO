# PHASE METER TYPE 1 / TYPE 2 on the XDJ-700 v1.15 (stage 2, `src/build_phasemeter.py`)

Reverse-engineering notes behind the stage.

## Reference: what TYPE 2 looks like (stock CDJ-2000NXS2)

* The NXS2 has the option on its SHORTCUT screen (TYPE 2 at (133, 67)); the MK2 has it on its SHORTCUT page too. Neither has it in MY SETTINGS or UTILITY; on the 700 it lives in MY SETTINGS (no SHORTCUT screen).
* Two NXS2 decks on Pro DJ Link, deck 2 in TYPE 2, master deck 1:
  * two 216 x 25 canvases, 1 px apart, where the TYPE 1 rows are
  * a 2 px line per row (rows 12-13): master orange `(132,56,0)` = RGB565 `0x81c0` on top, own blue `(0,81,132)` = `0x0290`
  * the beats as ticks: 1 px lavender `(148,150,255)` for a beat, 2 px red full height for the first beat of a bar; the
    master's beat ticks hang below its line (rows 14-24), the own deck's point up (rows 1-11), so in-phase ticks meet
  * a 3 px white centre marker over both rows; the rows scroll right -> left
  * time scale fixed at 20 ms per pixel for both rows: 25 px per beat at 120 BPM; with one deck at 110.6 BPM its ticks are
    27 px apart whichever deck is master
  * no master ticks while the deck is master itself, and none with a 700 as master (the MK2 data model only fills the master
    beat length for device kinds 1 / 0x12 / 0x22)
  * without a tempo master at all (not linked) the own row is empty too: the unlinked MK2, playing, has own beat in bar
    1..4 at display state +0x9c but own beat length / phase 0 (+0xac / +0xb0) and draws no ticks;
    the NXS2 draws its own ticks whether it or the other deck is master. The 700 stage draws own ticks only while master player
    `0x0a8be308` != 0 or this deck is master (`0x0a8be304` = 1); with the cable unplugged both are 0
* MK2: type variable `0x0c7a49d0` (getter `FUN_09444d86`, setter `FUN_09444d70` -> notifier `FUN_09390e42(6, type)`); data model
  `FUN_09545808` fills 9 words at display state `0x0e341574 + 0x9c` (own beat length / phase, master beat length, ms since the
  master's beat, type); the master beat time is derived there from the master's beat-in-bar changes (`FUN_09441e9a`, twin of the
  700's `FUN_08cf7a9a`). TYPE 2 is drawn into canvases id 9 / 0xa (blit list `0x0c313abc`, addresses differ per boot); the canvas
  renderer itself sits behind several wrappers and was not needed.

## The 700's TYPE 1 meter

* Views `FUN_08dc32b4` (main screen, called through pool word `0x08dc4d24`) and `FUN_08dc1a7c` (PERFORM screen, `bsr` from the
  PERFORM refresh at `0x08dc227e`) run every GUI frame (the same rate as the detail rasterizer `FUN_08dc39b6`) and set image groups from the state `0x0c0e6ba0`:
  `+0` own beat in bar 0..4, `+4` own group 0..2, `+8` master player, `+0xc` master beat in bar 0..4, `+0x10` bars.
* That state is part of the GUI copy `0x0c0e6af4` (0x180 bytes, memcpy at `0x08dc8ba6` in the state builder `FUN_08dc7f30`
  from `0x0c0e6c90`); the same copy has the BPM shown x10 at `+0x80` (`0x0c0e6b74`) and the position in ms at `+0x90`
  (`0x0c0e6b84`).
* Nodes: master row `0x0c` (images 779..783 = empty, box 1..4 lit), own rows = three groups `{0x2c, 0x32, 0x26}` (blue / yellow /
  orange fills; entry 0 = image 784 empty, entry 1 = 785) under `0x33`; PERFORM screen: `0x0e`, `{0x2e, 0x34, 0x28}`, `0x35`.
  Screens: `*(0x0e73614c)` main, `*(0x0e735fbc)` PERFORM. SetGroupIndex = `FUN_08db5858(screen, node, index)`.
* Images: directory `0x08100000` (runtime base word `0x0e709f28`), 44-byte records (`+4` h << 16 | w = 20 << 16 | 216, `+0x18`
  format 2, `+0x20` pixel offset); the accessor `FUN_08b29708` rebuilds the pixel pointer from `+0x20` on every fetch and the
  2DG engine blits it (stage 1 relies on the same).

## Data sources for TYPE 2

* Own deck: MidManager ctx `0x09d24340`: `+0x334` position ms (copied to `+0x3d8` except in a second mode `+0x3cc` = 1),
  `+0x354` / `+0x358` next / current beat index, `+0x35c` / `+0x360` pointers to the next / current grid entry, `+0x3a8` the beat
  grid object (`+4` count, `+0x10` entries of 16 bytes `{bpm100 << 16 | beat in bar, ms, -1, -1}`, e.g. 794 beats).
* Master: beat-packet handler `FUN_08d40c14` (packet `+0x5c` beat in bar, `+0x5f` player): `0x0a8be660[player]` = beat in bar; for
  the current master (not this deck) the record `0x0b6c3f10` (`+4` ms to the next beat = beat length, `+8` 2nd beat, `+0xc` 4th
  beat, `+0x10` pitch, `+0x14` beat in bar, `+0x15` player, pitch-normalised doubles at `+0x18..`) and its arrival time
  `0x0b6c3f40` (SYSTIM; ms at `+4`, from `get_tim` `FUN_08e03318`). Master player byte `0x0a8be308`, this-deck-is-master word
  `0x0a8be304`. Status packets go to the per-player table `0x0a8d0150 + player * 0x11c` (`+0xa0` beat number, `+0xa6` beat in bar;
  writer `0x08cf6cde`).

## How the option is stored

* On the player: flash settings record (8 bytes, packer `FUN_08d69b92`, unpacker `FUN_08d6a230`; stage 1 uses byte 6 bit 7 and
  byte 7 bits 0..1): byte 7 bit 2 = TYPE 2. The packer is called right after a Utility commit returns 1 (`FUN_08dd287e`) and after
  the MY SETTINGS appliers; a MY SETTINGS pick calls it directly.
* On the stick: `PIONEER/MYSETTING.DAT`, 32 data bytes at file `0x70` (after magic `78 56 34 12` and type `02 00 00 00`), CRC16-XMODEM
  over `0x68..0x8f` at `0x90`. Data byte 29 (file `0x8d`, body `+0x25`) = PHASE METER: `0x80` TYPE 1, `0x81` TYPE 2 (the order after
  MASTER TEMPO / TEMPO RANGE, as rekordbox writes it).
  * builder `FUN_08d994a8` (called by `bsr` from `0x08d9860a` / `0x08d98944`) ends with `+0x25..+0x27 = 0`; the stock writer then
    computes the CRC (our `0x81` is covered by the stored CRC)
  * stick apply `FUN_08d995b6` (pool `0x08d981e0`, `0x08d98430`) and the rekordbox-over-LINK apply `FUN_08da4de0` (pool
    `0x08d9e3d4`, body `0x0ba339ec`, filled from the LINK packet by `FUN_08cf8730`) read bytes 0..28 only
  * the MY SETTINGS LOAD row is greyed (attr `0x463`) while a track is loaded; with no track it applies the stick's file
* The LINK MY SETTINGS sender `FUN_08da4aae` (packet type 0x34) still sends 0 in that slot (not needed).

## The marker on the playhead

The detail waveform's playhead is 3 px at screen x 365..367 on the main screen and in PERFORM. The rows' image starts at screen
x 258, so the centre marker sits at canvas x 107..109 and every tick's x is 108 + offset, which keeps "now" under the marker:
`cv_marker` `mov #107` / `cmp/eq #110`, master `add #108,r0`, own `add #108,r1`.

## No pack in the LOAD / LINK wrappers

The wrappers `pm_frombody` and stage 3's `qb_frombody` end by applying the value and do not call the settings packer
FUN_08d69b92. The stock callers already pack right after a successful apply (0x08d98006, 0x08d98434, 0x08d9e2b6; see
qbv_FINDINGS.md), as the MK2's do, so one LOAD packs once with every field. (Jumping into the packer from the wrappers
would run it up to three times per LOAD and could append to flash twice.) The body offset `+0x25` comes from the MY SETTINGS
field table (`src/mysettings_fields.py`, data byte 29); DUPLICATION does not send it (`+0x49` stays 0, as the MK2's sender),
but a received one is applied (the MK2's receiver does too).

## MY SETTINGS row

The MY SETTINGS row of this stage is the one MY SETTINGS engine's (docs/MYSETTINGS_ENGINE.md, lib/xdjtools/ms_engine.py).
This stage exports only its getter / setter (pm_get / pm_set). Browsing a LINK player's stick, the row targets that stick
(MK2 behaviour).
