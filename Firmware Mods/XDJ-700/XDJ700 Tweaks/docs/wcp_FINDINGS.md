# PLAYHEAD POSITION (CDJ-3000 WAVEFORM CURRENT POSITION) on the XDJ-700 v1.15 (stage 4, `src/build_wcp.py`)

Reverse-engineering notes behind the stage.

## The setting on the stick (CDJ-3000 / rekordbox)

* rekordcrate (module `setting`): `WaveformCurrentPosition` is a field of **DevSetting**,
  the 32-byte payload of `PIONEER/DEVSETTING.DAT` (rekordbox preferences, "General" page): payload byte 13, `0x01` CENTER
  (default), `0x02` LEFT. Payload layout: bytes 0..8 `78 56 34 12 01 00 00 00 01`, 9 overview waveform type, 10 waveform color,
  11 `0x01`, 12 key display format, 13 waveform current position, 14..31 zero. File: 0x68 bytes of header (length 0x60,
  brand / software / version strings of 0x20), length 0x20, the payload at file 0x68 (byte 13 = file **0x75**), CRC16-XMODEM over
  the payload at 0x88, two zero bytes.
* A stick exported by rekordbox 7.2.18 carries byte 13 = `0x01`.

## How the 700 handles DEVSETTING.DAT (stock)

* Mount (message 0xb, `FUN_08d7aca4`) -> reader `FUN_08de585e` -> the whole payload into the live device block `0x0a8d0220`
  (USB slot 3/4, player index 0; byte 13 = `0x0a8d022d`; written at mount by `0x08d9cd5c`), bytes 8..11 also into the
  per-device table `0x0a8be938`. The stock 700 uses only byte 10 (the RGB project) and never looks at byte 13.
* Save: the waveform-color setter `FUN_08cfac26` (an MK2 twin nothing calls in stock) = ready check `FUN_08cfaa94(index, slot)`,
  value -> live block byte 10 and table flag `|= 8` at `0x0a8be6a8 + slot * 0xa4 + 0xa0` under the lock `FUN_08cfc160` /
  `FUN_08cfc186`, then if the request `0x0ba34c7c` is idle (`+0x3c == 0xff`, `+0 == 0`): `+0x3c` = index, `+0x40` = slot and
  `FUN_08e009ac(*0x0a8bcde8, 0x1000)` wakes the settings task, which runs the apply `FUN_08d9a74c` (compares all 32 bytes with
  its stored copy; any difference = changed) and the writer `FUN_08de5a4e` (whole payload, the stock header strings
  "PIONEER DJ / XDJ-700 / 1.15").
* So byte 13 needs no new file code: `wp_set` replays that sequence with byte 13 instead of byte 10 (the stock setter itself
  is not used: it clamps byte 10 to 1..3, which would turn a rekordbox 3Band color (4) into BLUE). The stock MY SETTINGS SAVE
  does not write DEVSETTING.DAT.

## The detail waveform

* Main screen rasterizer `FUN_08dc39b6`, PERFORM `FUN_08dc2754` (the RGB project's names). Each frame: `r4 = 250` (`mov #-6` /
  `extu.b`), r5 = playhead column and r6 = track length in columns (two divisions by the zoom factor), then (main
  `0x08dc3a48..0x08dc3a74`, PERFORM `0x08dc27d4..0x08dc284c`):
  `position > 250 ? (first screen column 0, first data column position - 250) : (first screen column 250 - position, data 0)`,
  `end = (length - position >= 250) ? 500 : length - position + 249`. The column loop draws the waveform, the beat / bar ticks
  (per data column flags), the loop overlay (flags `& 8` / `& 0x10`) and the cue / hot cue markers (`FUN_08dc4136` /
  `FUN_08dc2e56` per screen column) - all from that mapping, so they follow any window.
* After the columns the 3-px playhead line is painted at canvas columns 249..251 (canvas rows of `0x3f0` bytes = 504 px): main
  canvas `*(frame + 12)` (`0x0c0a6fbc`) + `0x1f2` / `+0x5e2`, 71 x 2 rows (`0x08dc402e..`), PERFORM canvas `0x0c09408c`
  (literal `0x08dc2e9c`, playhead literal `0x08dc2eb4` = + `0x1f2`), 33 x 2 rows (`0x08dc2d6e..`).
* Stage 4: the two window blocks call `qw_win` (L = 250 or 125, R = 500 - L), the two line blocks call `qw_dline` / `qw_pline`
  (offset `2 * (L - 1)`); everything the stock blocks leave behind (other registers, frame +12, FPSCR) is reproduced. CENTER is
  byte-for-byte the stock result (interpreter, side by side with the stock app); LEFT puts the line at x 240..242 on both
  screens (stock 365..367).
* Stage 6's cue walk (MK2 markers) puts its `mk_qwd` / `mk_qwp` in the two window blocks' literals: they call `qw_win` with
  the same registers and stack and keep its first / end column per screen; the stock per-column cue routines are then no
  longer called (see `markers_FINDINGS.md`, "The cue walk").
* Other 250 / 500 patterns in the app are unrelated: `FUN_08c29afe` (memory allocator) and `FUN_08d550d8` (LED blink timer).

## The option

* Value: state byte at `0x091bf000` (1 CENTER / 2 LEFT), read by `qw_win` / the line routines every frame.
* Player: flash settings record byte 7 bit 3 (packer / unpacker chained in front of stage 3's).
* Stick: `qw_win` watches live byte 13 (only with the block magic `0x12345678`): a change to 1 / 2 sets the value (mount /
  import); 0 (not set) leaves the player's value. A pick writes the value, the record, and with a ready stick byte 13 +
  the settings-task request (`wp_set`).
* MY SETTINGS: `[PLAYHEAD POSITION]` with LEFT / CENTER (the popup shows about 20 characters; `[WAVEFORM CURRENT POSITION]`
  would be cut to "[WAVEFORM CURRENT PO"), hooks as stage 2's (pool words `0x08b8afe8` / `0x08b91828` / `0x08b998d0`, chained); the row is
  appended before stage 2's [PHASE METER TYPE] (the chained show hooks run newest first).

## Code location

Stages 3 and 4 put their code after the stock image end (`0x091bd788`), each on the first free 4 KB page after its input:
on the Tweaks chain stage 3 `0x091be000..0x091bf000`, stage 4 `0x091bf000..0x091c0000` (the boot loader copies the whole
file; the beat jump mod keeps pixel data there too; in `XDJ700 Combined` the pages sit after the other mods' data). The stock 0xFF
padding before the image directory is shared out between stage 1 / 2 (`0x080f5300..0x080fa000`), the 8 hot cue stage
(`0x080fa000..0x080fc000`) and the RGB project (`0x080fc000..`); verify_static checks that the last two stay untouched.

## The deck track's playhead (LINK track settings)

The CDJ-3000 rule: WAVEFORM CURRENT POSITION belongs to the media a track comes from. With the Colored Waveforms LINK
stage in the input (its TRK block at 0x080fc008 and its load latch at FUN_08cfa48c, detected by build_wcp.py), qw_win and
qw_off read TRKPHO (0x080fc00d: 1 CENTER / 2 LEFT for a track loaded over LINK, from the source's DEVSETTING block byte 13
in its CDJ status packet; 0 = own media) before WS. WS stays this player's own option (pick, stick import, MY SETTINGS,
record hooks, the Shortcut tile). Without that stage (the Tweaks chain) this part is not built.
verify_wcp.py: the "deck track (LINK)" section (window / line under WS x TRKPHO, the import under a LINK track).
The readers take TRKPHO only while TRKP (0x080fc00e, the LINK source player, written by the latch alone; 0 = own media) is
non-zero, so an own track never draws with a LINK source's playhead whatever a latch / sync interleaving left in TRKPHO. The
LINK stage's latch sits at 0x08d8ed4a (build_wcp.py detects that trampoline).

## MY SETTINGS row

The MY SETTINGS row of this stage is the one MY SETTINGS engine's (docs/MYSETTINGS_ENGINE.md, lib/xdjtools/ms_engine.py).
This stage exports only its getter / setter (wp_get / wp_set with the stick part in ds_write). Browsing a LINK player's
stick, the row targets that stick (MK2 behaviour).
