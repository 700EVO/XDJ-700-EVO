# XDJ-700 v1.15 - 8 hot cues (stock DSP)

All 8 rekordbox hot cues of a track on the stock XDJ-700, with the XDJ-1000MK2's look and behaviour. The 700's own DSP keeps its
3 hot cue slots. The 8 cues are mapped onto those slots with an LRU cache, so the audio engine is not changed.

`./make.sh` builds one main-only update, `build/XDJ700M.UPD`. It has no PANL section, so the player's updater never rewrites
the button/LED panel. Copy it to the root of a USB stick. The Combined build (`XDJ700 Combined`) reuses both stages of this
project; its README tells how they are chained with the other mods.

The audio-DSP work (9 real DSP slots, FLAC/ALAC) is the sibling project `XDJ700 DSP mod - 8 hot cues + flac + key shift`.
It starts from this project's output.

## What it does on the player

PERFORM screen, hot cue row:
* 4 pads per row. BANK switches between A-D and E-H.
* A DELETE-CALL button (the MK2's button, under HOT CUE / BEAT JUMP). The stock REC and CALL buttons are hidden.
* An empty pad records a hot cue when pressed (no REC needed). The cue is stored at the position the engine captures, which is
  beat-aligned when QUANTIZE is on.
* A short press of DELETE-CALL enters DELETE mode (red). A pad press then deletes its cue. The mode stays until the next press
  of the button. A long press (500 ms) enters CALL mode when a stored cue is not loaded on a pad: those pads blink, and a pressed
  pad loads and jumps. A short press leaves CALL mode.
* Hot loops are shown on all 8 pads (the MK2's loop pad art). A REC while a loop plays records a hot loop.
* Pressing a pad without a loaded track shows the pressed look and does nothing else, as on the MK2.
* Pad look = the MK2's: the same art, and a colour bar per pad. The bar is navy on an empty pad, else the cue's stored colour.
  A cue with no stored colour shows green (a loop: orange). HOT CUE COLOR changes only the colour a newly recorded cue gets.
* Overview waveform: markers for all present cues A-H, with their letters, in the cue colour (standalone build only, see
  "Overview markers").
* The cues are written to the USB stick at once by the player's own database task, like a stock hot cue: `ANLZ0000.DAT`
  (A-C) and `ANLZ0000.EXT` (all 8, PCO2), plus `export.pdb` / `exportExt.pdb`. E-H are written as hot cue 5..8.
* Tracks loaded over LINK show their hot cues and colours too (A-H).
* Utility rows HOT CUE AUTO LOAD (rekordbox SETTING / ON / OFF) and HOT CUE COLOR (stage 1).

## Build

`make.sh` needs the stock `firmware/XDJ700.UPD`, the extracted MAIN apps of the 700 and the XDJ-1000MK2 (the MK2's pad,
BANK and DELETE-CALL art is copied from its app), and the sibling project `XDJ700 Tweaks` (stage 1). `PY` selects the Python.
Stages and checks, in order:
1. **Stage 1, HOT CUE COLOR + HOT CUE AUTO LOAD** = `../XDJ700 Tweaks/src/build_hotcue.py` (the one source; its checks are
   `verify_hotcue.py` there and `src/verify_static.py` here). It adds the two Utility rows, the MK2 colour model and the saved
   options. It is built with `TW_COLOURS_FROM_LIST=1`: its `get_colours` has no reader of the deck's ANLZ cue block, because the
   colours come with every track's cue list (stage 2's `col_link` fills COLCACHE). Stage 2 refuses a stage 1 that still has the
   reader. Code cave 0x080f6000..0x080fa000. Details: `docs/hotcue_color_FINDINGS.md`.
2. **Stage 2, 8 hot cues** = `src/build_hc4.py` + `src/hc4.s` (assembled with `sh4asm.py`). Code cave 0x080fa000..0x080fc000
   (the 700's 0xFF padding). Usage: `build_hc4.py <stage 1 app> <xdj1000mk2 app> <out app>`. It also writes `<out>.syms.json`
   with every label and RAM address that the stages above it (Beat Jump, the DSP mod) need.
   Stage 2 can be built on the stock app alone; it then hooks the image accessor itself. Chained after stage 1 it redirects
   stage 1's "not a colour image" continuation to its own extended-image lookup, so both hooks run on every image fetch.
3. Interpreter checks on the built app (SH-4 emulator `sh4emu.py`): `verify_ov.py` (overview markers), `verify_padstate.py`
   (pad states, banks, touch regions, DELETE-CALL button, CALL blink, no-track look), `verify_delete.py` (record, delete, cue
   chain, LINK, colours, hot loops), `verify_ident.py` (register-on-press identity, `col_link`), `verify_unpack.py` (compressed
   images and bars against the MK2 art).
4. `tools/pack_upd.py` packs `build/XDJ700M.UPD`, `src/verify_upd.py` checks it, `build/SHA256SUMS` holds the hashes.

Build options (environment):
* `HC4_OVERVIEW` = 1 (default) or 0. 0 leaves out the overview marker layer (see below).
* `PREROLL` = 1..127 shortens the MidManager pre-roll of a non-resident hot cue (patches the two `mov #-0x6a` immediates at
  0x08c12480 and 0x08c13206). Default 0 = stock. Shortening also shortens the reverse-play buffer.

`src/sh4asm.py`, `src/sh4emu.py`, `src/img_lz.py`, `src/verify_upd.py` and `tools/pack_upd.py` are shims of the shared copy in
`../lib/xdjtools` (same command line). Tool changes go there.

## How the 8 hot cues work

**Model.** The stock deck knows 3 hot cues (A-C) and the 3 GUI pads. The mod keeps its own model of all 8: `VAR_MASK` (present
letters), `VAR_LOOPMASK` (loop bits), `MSTAB` (position of each cue in ms) and `VAR_LOADED` (letters loaded on pads, in the appended tables). The model
owns pads and markers for every track from boot on (`VAR_HAVEEXT` = 1 in the image). `docs/cue_chain_FINDINGS.md` explains why
the stock chain drops hot cues 4..8 and how the mod gets them back.

**Cue source (`stub`).** A hook in the deck-list builder `FUN_08d8dc90` (0x08d8e05a) fills the model on every track load. A-C come
from the stock cue slots at 0x0ba2a52c. D-H and all colours come from `LINKEXT` / `LINKCOL`. The patched cue service
(`lk_memset`, `lk_colour`, early stop 0x08b7a12c `mov #3` -> `mov #8`) keeps hot 1..8 and their colours in its reply, and `lk_deck`
copies them out in the deck task. This is one path for the player's own USB and for LINK tracks. `col_link` publishes the colours
as the track's remembered colours (`COLCACHE`). Half-frames are the stock rule, `floor(3 * ms / 20)`.

**Pad press (`tw_hit`, `eng_jump`, `press_pump`).** A press on a cue that sits in one of the 3 DSP slots is handed to the deck's own
pad logic (the stock key bit of that slot), so QUANTIZE and play-on-pause behave as stock. A press on a cue in no slot first
registers it into the least recently used slot (engine commands 0x16 / 0x17, built from the deck's own templates with the
current track identity, `ej_ident`), then does the same. The DSP slot cache is `SLOTCUE` / `SLOTUSE` / `SLOTCTR`.
Registering restarts the single decode stream, so a cue that is not resident costs a short delay at its first press. A background
preload while playing is not possible on this engine: every registration moves playback to the cue.
Presses that arrive while the deck still waits for an engine reply are superseded by the next press (stock drops them).

**Record, delete, call.**
* Record (`rec_cue`, `rec_pump`, `rec_send`): an empty pad takes an LRU slot and runs the stock REC chain. The record task's send
  thunk literal 0x08d90ef0 points at `rec_send`, which rewrites the hot number to letter + 1 before the database write and
  books the cue in the model. A recorded cue shows its colour at once (HOT CUE COLOR stage, `rc_hook` / `COLPEND`).
* Delete (`del_cue`, `del_send`, `del_chk`): posts deck command 0x7d7. `del_send` (literal 0x08d81adc) rewrites the hot number.
  `del_chk` (literal 0x08d817e8) makes the deck forward the delete to the database even when the deck holds no slot record of the
  cue, which is the case for D-H and for A-C after they were deleted.
* Call mode (`tw_heldc`, `ui_wrapper`): stored cues that are not loaded blink between their colour and black (300 ms phase of the
  stock 1 ms counter 0x0b31048c).
* Load decision (stage 1 `w_autold`, then `ui_wrapper`): the pads show loaded cues only. The option HOT CUE AUTO LOAD and the track's own
  auto-load flag (export.pdb, descriptor byte 0x0b6c41e4 + 0x3c) decide whether a track's cues are loaded at once or only by
  CALL mode. A folder track (no rekordbox flag) auto-loads with rekordbox SETTING, as on the MK2.

**Hot loops.** The stub sets `VAR_LOOPMASK` from each record's +0 bit 0 (A-C from the slots, D-H from `LINKEXT`). The loop pad
shows the MK2 loop art and a hot loop's pad bar is orange when no colour is stored. `LINKEXT` keeps the full 0x38-byte record of
each D-H cue (loop end, half-frames), so a registration can send a loop (0x17 +0x28 = loop end). In the stock-DSP builds D-H
are registered as plain cues.

**Pad highlight of A-C.** The stock perform refresh `FUN_08dc217e` reads the pad-group states through one pool word (0x08dc255c).
It is repointed to `OURSTATE`, which `ui_wrapper` fills, so a refresh from another path cannot paint the stock states over ours.
Pad D and E-H use `SetImage` and are not affected.

**GUI.** The node tree keeps its stock node count and order. The row is built by retargeting existing nodes: pads A-C = pad
groups 164 / 184 / 204 (kids 0..5 = our states), pad D = image node 205, BANK = the stock CALL group 215, DELETE-CALL = image
node 165; the REC group 211 and node 185 are hidden. Pad art is the MK2's A-H art cropped to 80 px; BANK and DELETE-CALL are
the MK2's 72x53 buttons. The pad bar is the MK2's fill (rows 3..8, cols 3..74 of the crop). `loop_fix` gives the BEAT LOOP
row the MK2's no-track look. The DELETE-CALL button images follow the MK2's group (node 25, kids `DC_ART`).

**Compressed images.** The 64 large images (48 pads, BANK x3, DELETE-CALL and CALL x12, the connector) are stored LZ/delta compressed
(`src/img_lz.py`; format and cache rule: `XDJ700 Beat Jump` README, "Compressed images"). The image lookup `ext_lookup` unpacks an
id of ours into one buffer `SLOT` unless `LAST` says it holds that image already. A pad of letter B..H is a delta on the pad
A image of the same state. The lookup then paints the bar of a lit pad in its `COLTAB` colour (`BAR_POST`; black while its
`VAR_BLKMASK` bit is set in CALL mode). The 2D engine reads the buffer by DMA and the operand cache is copy-back, so the written
lines go to RAM (`ocbp`, `synco`) before `LAST` is set. `paint_bars` only stores the colours in `COLTAB` and empties the buffer
when one changed.

**Overview markers.** With `HC4_OVERVIEW=1` (the standalone build) `ov_wrapper` hooks the overview drawer `FUN_08dbab58`. It strips
the stock hot cue flags and draws triangles and letters A-H for all present cues with the stock placement rule. Images are 24
raw marker images, recoloured in place through `ov_recolour` / `MKTAB`. With `HC4_OVERVIEW=0` (the Combined build) the blocks
between `; @OV_BEGIN` and `; @OV_END`, the marker images, `MKTAB` and `OVSCR` are not built, the drawer entry stays stock and the
Tweaks MK2 markers stage draws the boxes. `verify_ov.py` / `verify_unpack.py` then take `--hc4-overview=0`.

## Where things are

Cave 0x080fa000 (`CAVE`), from the top:
| address | content |
|---|---|
| CAVE + 0x00 .. 0x1f | `VAR_BANK`, `VAR_BANKPREV`, `VAR_MASK`, `VAR_LOOPMASK`, `VAR_REBUILT`, `VAR_EXTRA`, `VAR_PRESSSLOT`, `VAR_MYREG` |
| CAVE + 0x20 .. 0x1dff | code (`hc4.s`) |
| CAVE + 0x1e00 / 0x1e80 | `TMPL16` / `TMPL17`: the deck's last engine commands 0x16 / 0x17 (0x70 bytes each) |
| CAVE + 0x1f00 | `MSTAB`: 8 cue positions in ms |
| CAVE + 0x1f20 .. 0x1f3f | `VAR_HAVEEXT`, `VAR_P8`, `VAR_DCDIS`, carry-over words `VAR_COHOOK` / `VAR_FOREIGN` / `VAR_MODELKEY` |
| CAVE + 0x1f40 | `MSGBUF`, scratch for engine commands |
| CAVE + 0x1fc0 .. 0x1fdf | `SLOTCUE`, `SLOTUSE`, `SLOTCTR`, `VAR_PRESSPEND`, `VAR_PRESSWAIT` |
| CAVE + 0x1fe0 | `COLTAB`: 8 RGB565 bar colours |
| CAVE + 0x1ff0 .. 0x1fff | `VAR_RECLET`, `VAR_DELLET`, `VAR_DELMODE`, `VAR_DCFRAMES` |

The tables and the compressed images are appended to the app image (pixel data from 0x091bd800): the image directory, `MKTAB` /
`OVSCR` (standalone build), `DELBUF` (the 0xa8-byte buffer for the 0x7d7 delete post; behind it `VAR_RECPEND`, `VAR_RECWAIT`,
`VAR_LOADED`, `VAR_BLKMASK`, `VAR_CALLMODE`, `VAR_BLINK`), `OURSTATE` (3 words), `LINKEXT` (5 x 0x38) and `LINKCOL` (8 words).
`build_hc4.py` puts every address into `<out>.syms.json`.
`VAR_P8` is 0 here. The 8 Hot Cue Preload builds of the DSP mod set it to 1, so records and deletes use the letter's own slot.
`VAR_COHOOK` is 0 here. The DSP mod sets it for the MK2's carry-over of pads at a load.

Hook points (700 v1.15 addresses):
| address | what |
|---|---|
| 0x08b29708 | image accessor (`LOOKUP_FN`): our images go through `ext_lookup` |
| 0x08dd0128 / 0x08d5278c | perform touch function and its pool word: `touch_wrapper` |
| 0x08dc217e | perform refresh (`REFRESH_FN`, `ui_wrapper`); pad-state literal 0x08dc255c -> `OURSTATE` |
| 0x08dc8d9c | pool word of the GUI state copy unlock: `loop_fix` |
| 0x08d8e05a | deck-list builder hook: `stub` |
| 0x08d2eaba / 0x08d2ecb8 | engine poster hook `eng_hook` (captures the deck's 0x16 / 0x17 into `TMPL16` / `TMPL17`) |
| 0x08d90ef0 / 0x08d81adc / 0x08d817e8 | record send, delete send, delete check literals |
| 0x08d302c4, 0x08d307f0, 0x08d309c8 | press state machine literals -> `reg_ack_wrapper` (a 0x17 reply of ours posts no 0x7d3) |
| 0x08b7a39c, 0x08b7a540, 0x08b7a12c | cue service: table memset (`lk_memset`), record dispatch (`lk_colour`), early stop |
| 0x08d8fdf0 | deck cue fetch memcpy literal (`lk_deck`) |
| 0x080d5d38 | stock perform touch region table (20-byte entries) |

Settings (saved in the settings record, `docs/hotcue_color_FINDINGS.md`): HOT CUE COLOR = bit 7 of record halfword 3 (byte 6
bit 7). HOT CUE AUTO LOAD = bits 0..1 of record byte 7 (0 = rekordbox SETTING, 1 = ON, 2 = OFF). Neither is written to the USB
stick.

## Docs

* `docs/cue_chain_FINDINGS.md` - the hot cue chain of the 700 vs the XDJ-1000MK2, and how the mod gets D-H and colours (USB and LINK).
* `docs/8cue_FINDINGS.md` - reverse-engineering notes of the 8-cue stage: pad architecture, banking, record / delete / call, auto
  load, pad look, DELETE-CALL button, half-frame rule.
* `docs/hotcue_color_FINDINGS.md` - the MK2 colour model and the saved option.
* `docs/8cue_PLAN.md` - the original plan for the PERFORM redesign.

## Variants that are not built

* `src/hc4_retired.py` is read by the verifiers when the DSP mod's builds removed the stock-DSP code of this stage.

## Limitations

* After a same-track reload, a cue that sits in none of the 3 DSP slots is registered but the press that should follow does not
  reach the engine. Cues already in a slot jump.
* Only the last 3 pressed cues jump instantly; other cues first register into a slot (short delay).
