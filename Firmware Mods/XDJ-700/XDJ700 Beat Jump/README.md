# XDJ-700 v1.15 — HOT CUE / BEAT JUMP mod

> **The build writes a main-only update, `build/XDJ700M.UPD`** (the MAIN section alone, no PANL section): the
> player's updater then never erases or rewrites the button/LED panel's M16C, which a full `XDJ700.UPD` does at the
> end of every update. Copy it to the stick's root as `XDJ700M.UPD`. Details: **XDJ700 Combined** README.

Adds the XDJ-1000MK2 style HOT CUE / BEAT JUMP toggle to the XDJ-700 perform screen.

- The "HOT CUE ——" label left of the lower pad row is a HOT CUE / BEAT JUMP toggle button.
- In BEAT JUMP mode the row shows ◀◀1 ▶▶1 — ◀◀2 ▶▶2 — ◀◀4 ▶▶4 instead of A, B, C, REC, CALL.
- A pad lights while pressed. While a loop is active the tabs turn orange, because the pads then move the loop (loop move).
- **Page 2:** a CDJ-3000-style **[1 | 2]** page button between the BEAT LOOP label and the HOT CUE / BEAT JUMP toggle,
  shown in BEAT JUMP mode only. Page 1 is the pads above, page 2 is ◀◀8 ▶▶8 — ◀◀16 ▶▶16 — ◀◀32 ▶▶32 (the MK2's art).
  The page is kept in the player's settings record, so it survives power-off. There is no 64-beat jump (see the
  page 2 section).
- **1-beat arrows on the main screen:** the CDJ-2000NXS2's "1 Beat" buttons left and right of the phase meter (own
  drawing in the NXS2's look, `src/beat_art.py`). A tap jumps one beat back / forward, on either page.
- **Greyed while not buffered:** a pad or arrow whose jump the player cannot make yet (not enough of the track buffered
  that way) shows faded, and comes back as soon as the buffer has it. A tap on a faded one does nothing, as before.
- Everything else on the screen is unchanged. The mode starts as HOT CUE after power-on.

Output: `build/XDJ700M.UPD`. The firmware still reports version 1.15.

## Install and revert

Install it like an official Pioneer XDJ-700 firmware update, with the file in the stick's root as `XDJ700M.UPD`.
To go back to stock, use the Combined project's `build/stock/XDJ700M.UPD` (Pioneer's own 1.15 MAIN part)
(SHA-256 `73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c`).

Only the app image changes. The boot code, the USB updater (flash 0x0–0x3ffff) and the panel MCU
section are byte-identical to stock.

## Testing

`src/verify_*.py` check each stage (see "Rebuild and verify").

Notes for jump tests:

- Test with QUANTIZE off. With QUANTIZE on the engine rounds a jump to the beat grid, so a series of fast taps seems to
  lose some back taps and double some forward taps, for arrows and pads alike.
- The emulator's test tracks have no beat grid.
- The emulator has no cache model, so it cannot show a missing cache write-back (see "Compressed images").
- Origins: the main panel's origin on screen is (98, 76), the PERFORM panel's is (4, 4) (the toggle's border is at
  screen (18, 236) for panel (14, 232)).

## How it works

The GUI node tree keeps its stock size and order. The GUI looks panels up by global node index,
so adding nodes shifts those indices and crashes at boot. This build only retargets existing nodes.
All addresses are XDJ-700 v1.15 app addresses (decompressed image at 0x08000000).

| Change | Where |
| --- | --- |
| Beat jump keys: the pads set the existing engine keys BeatJumpRev1/2/4 (raw byte 0x5e bits 4/2/1) and BeatJumpFwd1/2/4 (byte 0x5d bits 0x80/0x40/0x20), handled by the stock engine routine 0x08d42f80 | `touch_wrapper` |
| Touch handler pointer 0x08dd0128 at literal 0x08d5278c points to `touch_wrapper` | literal patch |
| Perform screen refresh pointer 0x08dc217e points to `ui_wrapper`; it is patched in the screen table the manager reads (the ROM table's word 0x08e63804 in a stock build) | data patch |
| Pads: the perform screen's second beat-loop row (container 140, six groups of six images, shown by the XDJ-700 only in SLIP mode) moved into the hot cue row with the MK2 pad art | data, node descriptors |
| Toggle: the "HOT CUE ——" label image node (145) shows the toggle; `ui_wrapper` switches its image with the firmware's SetImage | data 0x08e3a298 |
| In BEAT JUMP mode `ui_wrapper` hides A, B, C, REC, CALL and their dashes (nodes 164, 165, 184, 185, 204, 205, 211, 215) | `ui_wrapper` |
| Node 97 (normal beat-loop row) is forced visible and is the beat-loop row in both modes. When SLIP turns on/off, `ui_wrapper` repaints its six columns with node 140's slip values (1/8,1/4,1/2,1,1/3,3/4) or the normal values (1/2,1,2,4,8,16), from a 36-entry table in the cave | `ui_wrapper`, SWAPTAB |
| Image lookup 0x08b29708 extended: ids 1019–1052 come from a new directory; the lookup unpacks them (below) | function head |
| New code and image records in unused 0xFF padding 0x080f4400–0x080f52d8 | cave |
| 34 new RGB565 images (MK2 pad states incl. faded, connectors and toggle), stored compressed after the image end from 0x091bd800, plus the one buffer they are unpacked into | appended |

### Pitfalls the code handles

- **Image widths must be a multiple of 8 px.** Every one of the 1019 stock images has a 16-byte row pitch; the SH7724 2D
  blitter reads with that rounded pitch, so a 102-px image skews row by row into diagonal lines. The ◀◀/▶▶ "1" and "2"
  pads carry the group connector (102 px), so they are padded to 104 px (the extra columns are transparent).
  `build_mod.py` asserts every image width is a multiple of 8.
- **Node 140 is the SLIP beat-loop row, not a dormant one.** The beat-loop row would disappear when SLIP is on, and
  show the wrong (normal) values. So node 97 is forced visible as the single beat-loop row, and `ui_wrapper` swaps its six
  column images to the slip values while SLIP is active and back to the normal values when it clears (slip flag
  0x0b6c3e4c; table and transition tracking in the cave). Beat jump still works with SLIP on.
- **The toggle keeps rounded corners in beat jump mode.** The MK2's BEAT-JUMP-selected art squares the corners;
  `compose_toggle` copies the rounded-corner pixels of the HOT CUE art onto the beat jump toggle.
- **With SLIP on, a pressed (slip) loop fades the pads out** (the MK2 disables the beat jump pads, greyed); the
  normal-mode "loop move" state is orange. Each pad has a fifth image, the MK2 faded art (normal art id + 2), and
  `ui_wrapper` picks the pad state base from loop + slip: loop && slip → 4 (faded), loop → 2 (orange), else → 0 (normal).
- **The beat-loop button that lights in SLIP.** The stock refresh (`FUN_08dc217e`) highlights the active row's columns:
  in SLIP it updates node 140 via its own index table (node 140 group = 104+7·col, state→index 4→0/5→2/6→3/7→4) and
  leaves node 97 stale. Since node 97 is the visible row, `ui_wrapper` copies each of node 140's six group highlight
  indices onto node 97 (node 97 group = 96−7·col) while SLIP is active, before the pad loop overwrites node 140. This
  reuses the stock slip highlight unchanged, so a 1-beat loop lights the SLIP "1" (a different column), and lengths
  absent from the slip row light nothing.

## Page 2 and the [1 | 2] page button (stage 2, `src/build_range.py`)

A chained stage on build_mod's output. Page 1 = 1/2/4 (stage 1's pads), page 2 = 8/16/32. The page button shows in
BEAT JUMP mode only.

**No 64-beat jump.** The 8 Hot Cue Preload builds (route B, the XDJ-1000MK2 engine) never jump 64 beats, either way,
while 2..32 and the arrows work. The refusal is the deck's own guard in the key handler `FUN_08d42f80` (at 0x08d433aa):
before a beat jump it asks the position model (0x09d24340, `FUN_08d2e856` / `FUN_08d2e876` by direction) how many beats
are available that way, roughly min(beats remaining, buffer / 2) + 2, and gives up when the count is larger. On the
stock engine that buffer is the loaded track; on the MK2 engine it is that engine's streaming window, 16..30 s, so 64
beats (32 s at 120 BPM) can never pass. Lifting it would mean turning far beat jumps into engine seeks, which this mod
does not do. So the pages are 1/2/4 and 8/16/32. `range_art.pad64` can still make the missing ◀◀64 ▶▶64 pads from the
MK2's 16 and 4; it is unused.

**Greyed pads.** The same guard makes a far jump do nothing for a while: backward until the MK2 engine's reverse
buffer has filled (about 25..29 s after a load or a jump, less near the track start), forward near the track end or
while the read-ahead refills; on the stock engine only at the track's ends. So the pads show it: at the end of the
PERFORM refresh `rg_grey` asks `bj_avail(direction)` for the beats available back and forward, the way
`FUN_08d42f80` asks before it jumps (a loop on: the loop-move getter `FUN_08d2e876(direction, current hot cue,
hot loop)`, else the jump getter `FUN_08d2e856(direction, quantized)`; on route B both reach the MK2 engine through the
stage-20 shims), and greys every pad whose count (this page's table entry) is larger. Greyed, all four lit states of
the pad show its faded image (the XDJ-1000MK2's faded pad, the one SLIP + loop shows); the images are set only where a
node's image differs, so a steady screen costs two getter calls and 24 node reads per frame. Only with a track loaded
and in BEAT JUMP mode; a press is not blocked (the deck's guard refuses it, nothing happens). The XDJ-1000MK2 refuses
the same way but never greys its pads; the CDJ-3000's beat jump has no disabled look either: this is the 700's own.

| Part | What it does |
| --- | --- |
| Page button | `src/range_art.py` `page_button`: 72 × 26 (the body 68 px, as the toggle's, cols 68..71 transparent), in the toggle's own look: its 1-px border and anti-aliased corner cells, the selected half the toggle's solid light fill with black digits, the other half its dark gradient with its light grey text color; "1" and "2" in the 700's own pad digit font (the beat loop pads' "1" and "2", read as coverage from their orange state: black digits on a solid orange). It sits at panel (14, 201): centred above the toggle, x 18..85 on screen like the toggle's body, 5 px above its top border. |
| Where it is drawn | The PERFORM tree has one dormant image node (220), but the 8 hot cues stage uses it for its connector line in the Combined build. So the button is part of the row label's own nodes: 141 ("BEAT LOOP ———", image 0x16e, 104 × 53 at (14, 150)) and 142 ("BEAT JUMP ———", 0x16d, 104 × 63 at (13, 145)), of which the stock shows one or the other. Each gets two copies of its image, taller than the stock one, with the button composed below the label (page 1 / page 2 selected); the descriptors stay stock. `rg_ui` sets each node's image to label + page button in BEAT JUMP mode and back to the stock label in HOT CUE mode (SetImage only when it differs). |
| Tap | `rg_touch` in front of the touch chain: on the PERFORM screen (UI mode 7) in BEAT JUMP mode a touch inside the button takes region 0x29, flips the page word and runs the settings record packer `FUN_08d69b92` (the flash record follows, as for the Shortcut Screen's quick settings); held it stays swallowed; everything else goes on to the previous handler with its arguments intact. |
| Storage | Byte 7 bit 7 of the player's settings record (free; the bits the other mods use in the same record are listed in the header of `build_range.py`). The packer / reader hooks chain in front of whatever earlier stages installed. Not in MYSETTING.DAT, not sent over LINK. |
| Page 2's pads | 30 more images: the MK2's ◀◀8 ▶▶8 ◀◀16 ▶▶16 ◀◀32 ▶▶32 art (5 states each), stored as deltas on stage 1's pads. `rg_ui` wraps the perform refresh: when the page changes it sets the 36 pad children's images (SetImage) from a table of (child, page-1 image, page-2 image). |
| Jump distance | The engine's beat jump (`FUN_08d42f80`) reads its jump table at 0x080b7d18 through one pool word (0x08d4343c, the uncached alias). That word points at a writable copy; `refresh_jtab(multiplier)` rescales its six beat counts (the stock 1 / 2 / 4 for the Rev1/2/4, Fwd1/2/4 keys; the direction words kept) when the multiplier differs from the one the copy holds: the PERFORM refresh asks for ×1 (page 1) or ×8 (page 2), the main screen's refresh (stage 3) for ×1, so the arrows jump one beat on either page. The copy is read and written through the uncached P2 alias, as the engine reads it. |
| GATE button | `BJR_GATE=1` (the Combined build): in HOT CUE mode the page button's place shows a GATE button (off: dark, on: lit; `range_art.gate_button`) for the gated hot cues. A touch there toggles `VAR_GATE`; the engine part is the DSP mod's own8, which reads `VAR_GATE` and writes `GATE_ENG`. Without that engine (`GATE_ENG` = 0) HOT CUE mode keeps the stock label, with no button and no touch. The GATE CUE bit (settings record byte 5 bit 7) is packed / read by the Tweaks stage GATE CUE. |

## 1-beat arrows beside the phase meter (stage 3, `src/build_arrows.py`)

The CDJ-2000NXS2's main screen has a "< 1 Beat" and a "1 Beat >" button on either side of the phase meter. The 700's
main screen gets the same buttons: own art drawn in the NXS2's look (`src/beat_art.py`), 72 × 53
px as on the NXS2's 800 × 480 screen, black with a grey outline and the pointed outer end, at screen x 98..167 and
564..633, y 111..163 (both 198 px from the phase meter's centre, centred on it vertically). A tap jumps one beat back /
forward: the button sets the engine key of the ◀◀1 / ▶▶1 pad (BeatJumpRev1 / BeatJumpFwd1) for as long as it is held, and
shows the pressed art while held; the main screen's refresh keeps the engine's jump table at ×1 (stage 2's
`refresh_jtab(1)`), so the arrows jump one beat whichever page the PERFORM pads are on. During a
loop the engine moves the loop, as the pads do. A chained stage on stage 2's output.

How the NXS2 does it (seen on the NXS2 emulator, firmware 1.87): its arrows are always "1 Beat"; its
[BEAT JUMP] touch button at the top right opens a pad row ◀◀2 ▶▶2 ◀◀4 ▶▶4 ◀◀8 ▶▶8 ◀◀16 ▶▶16 under the waveform
(firmware 1.70's "2/4/8/16 added, press [BEAT JUMP] to select length"), and its UTILITY menu and SHORTCUT screen have no
beat jump setting. The 700's arrows work the same way: always one beat.

| Part | What it does |
| --- | --- |
| Node | Node 56 of the main panel (its descriptor record is found through the panel's node table; the panel's origin on screen is (98, 76)) is placed at (0, 35) in the panel = screen (98, 111) and shows the first of our images. One 536 × 53 image spans both buttons; the middle is transparent, so the phase meter between them is untouched. Node 56 is not dormant: its stock image 0x16b draws the CUE/LOOP CALL → MEMORY - DELETE connector line (see the next row). |
| Connector line | Stock node 56 = image 0x16b, 72 × 25 at panel (614, 131): 17 pixels of 0x6c33 = (106, 133, 156) in column 36, rows 4..20 = the 1 × 17 px line at screen x 748, y 211..227 between the right CUE/LOOP CALL arrow and MEMORY - DELETE. With node 56 taken the line would be gone from the main screen (PERFORM keeps its own). No main-panel image node is free (every one of the 84 draws ink) and no other node covers that spot, so the right CUE/LOOP CALL arrow draws it: its six images (nodes 64..69 of switch group 70, 72 × 53 at panel (614, 78), ids 0x15a 0x158 0x159 0x157 0x11b 0x11a) end exactly where 0x16b starts, and `ln_lookup` (the chain's head, in front of `ext_lookup`) hands each of them out as one 72 × 78 image: the arrow's own pixels (from the rest of the lookup chain) with 0x16b's 25 rows copied below them, into an 11,232 B RAM slot of its own right after stage 2's (`LN_SLOT`, below 0x09520000; refilled only when another of the six ids comes). The result is pixel for pixel the stock picture in every state of the arrow. The PERFORM panel draws the same six ids with its own 0x16b node at the same offset (the 8 hot cues stage lengthens that line), so there the copy lands on the line already drawn; the KEY SHIFT view covers the column in black. |
| Art | `src/beat_art.py` draws the four "1 BEAT" buttons (pointing left / right, normal / pressed) as own art in the look of the CDJ-2000NXS2's buttons: a supersampled pentagon with a 1-px border and the caption in the XDJ-1000MK2 font (read from your extracted MK2 firmware). None of the NXS2's pixels ship. |
| Images | Eight 536 × 53 ids on three stored images: normal / left pressed / right pressed. The base (nothing pressed) is stored in full, the pressed ones as deltas on it (one button differs). Each id's stream chain is unpacked in turn by the lookup into a slot in free RAM (`BJA_SLOT`, default 0x09500000, 56 KB), in front of stage 2's lookup. The other five ids are the greyed looks (left, left + right pressed, right, right + left pressed, both): they reuse the streams of the image with the other button's state, and after the unpack `ma_dim` darkens the greyed button(s) to a third, each channel (c + 1) / 3 (the MK2's faded pads are its normal ones at about a third), the transparent color kept. |
| Grey | `ma_ui` asks stage 2's `bj_avail` for the beats buffered back and forward (with a track loaded) and greys a button when its 1-beat count is more: as the pads, a tap on a greyed arrow does nothing. The id shown is also in `SEL_A` (0..7), which the PHASE METER STACKED stage (Tweaks) uses when it draws over the same node. |
| Touch | `ma_touch` in front of the touch chain: on the main screen (UI mode 1) a touch inside a button takes region 0x27 / 0x28 and sets the key bit on every call while it is held (the stock clears the region at the release); everything else goes to the previous handler with its arguments intact. |
| Refresh | `ma_ui` in front of the main screen's refresh (screen table entry 1, in place of 0x08dc4830): after the stock refresh it calls stage 2's `refresh_jtab(1)` (a compare and return while the table already is ×1; the PERFORM refresh sets ×1 / ×8 for its pads), then sets node 56's image for the held button (SetImage only on a change). |
| Placement | No new bytes after the image: the code, the streams, the records and a word are allocated first fit in the 0xFF runs of the padding before the image directory (0x080f4400..0x08100000; `BJA_CAVE="lo-hi,.."` limits the runs, the Combined build names five runs no later stage uses). The image keeps its size. |

## Compressed images

All appended images are stored compressed and unpacked by the image lookup itself. This keeps the RAM the pads need
small: stage 1 unpacks into one 13 KB buffer, stage 2 into its own RAM slot (`BJR_SLOT`, default 0x09510000; its area
ends at the page after what it uses), stage 3 into the 56 KB slot above.

* `src/img_lz.py`: LZ77 on 16-bit pixels (the Shortcut Screen project's format), plus deltas: a match with distance 0
  keeps the pixels the buffer holds. Each image is a list of streams, unpacked in turn: ◀◀2, ▶▶2 and ◀◀4 are stored as
  deltas on ◀◀1, ▶▶1 and ◀◀1 of the same state. All 30 8/16/32 pads are deltas on those base pads. A delta holds only
  the number and the few anti-aliased pixels of the top strip that differ in the MK2 art. So the pads are one blank pad
  per direction with the number drawn in, without changing the node tree, and pixel-exact.
* The lookup unpacks an id of ours into one buffer (`SLOT`) unless the buffer holds it already (`LAST`). Stages 1 and 2
  share the tag word: stage 2's tags start at 0x40. Every record points at the buffer.
* One buffer is enough because the 700 reads an image's pixels only right after looking it up, in the same call. The
  image draw `FUN_08d255d2` → `FUN_08c2ee6c` hands an RGB565 image to the SH7724 2D engine. It builds the engine's
  command list (`FUN_08c938b0`), starts it (`FUN_08c92d46`) and waits for its end (`FUN_08c9408e`, infinite timeout)
  before it returns.
* The engine reads the buffer by DMA, from RAM. The app runs with a copy-back operand cache (CCR = 0x105, set at
  0x08000886), so the unpacker writes every line it wrote back to RAM (`ocbp` per 32 bytes, as the stock DMA flush
  0x08b3bdb0 does) and then `synco`. Only then does LAST name the image. The emulator has no cache model; it cannot
  show this.
* `verify_mod.py` / `verify_range.py` check, in the SH-4 emulator through the firmware's own lookup:
  * every image unpacks exactly;
  * the same id again unpacks nothing;
  * the two stages' ids in turn each get their own pixels;
  * the lookup writes nothing but the buffer, LAST and the records' runtime fields;
  * every line written is purged after its last write, then synco, before LAST is set.

## Rebuild and verify

```
./make.sh
```

This needs a Python with capstone, pillow and numpy (`PY=<python> ./make.sh`). `make.sh` runs these steps:

1. `src/build_mod.py` patches the decompressed app (`src/patch.s` is assembled by `src/sh4asm.py`; the unpacker comes
   from `src/img_lz.py`).
2. `src/verify_mod.py` cross-checks the code with capstone and emulates the routines (`src/sh4emu.py`), including the
   compressed images. `src/verify_loader.py` runs the firmware's own GUI tree loader on the stock and patched images and
   compares every object by its global index. It then drives the new code through the real GUI and touch code.
3. `src/build_range.py` adds page 2 and the page button on stage 1's output (stock + MK2 apps given: with the pad
   relabel and the jump distance), and `src/verify_range.py` checks the row, the storage, the 8/16/32 pads, the relabel and
   the table. `src/verify_grey.py` checks the greyed pads on the interpreter: `bj_avail` asks the deck's getters as
   `FUN_08d42f80` does (loop / hot loop / kind 5 / QUANTIZE / state cases, FPU mode), `rg_grey` sets each pad's four
   children to its own or its faded image per page and threshold, nothing in HOT CUE mode or without a track, and no
   SetImage on an unchanged frame.
4. `src/build_arrows.py` adds the 1-beat arrows on stage 2's output, and `src/verify_arrows.py` checks the diff (only
   the three chain words, node 56's record and the allocated cave pieces), the eight images (the greyed ones dimmed by
   the lookup) on the SH-4 interpreter, `ma_touch` and `ma_ui` (pressed / greyed per buffer, `SEL_A`), and the connector line: the full lookup gives the six
   right CUE/LOOP CALL arrow ids as the input's arrow + stock 0x16b below (ink only at screen x 748, y 211..227), ids in
   turn, every other id unchanged, an arrow of another size passed through.
5. `tools/pack_upd.py` packs the UPD (from stage 3), and `src/verify_upd.py` re-parses and decompresses it.

## Stacking option (for `XDJ700 Combined`)

`BJ_CHAIN=<the previous stage's .syms.json>` builds this mod on top of the 8 hot cues stage (`build_hc4.py`) instead of the
stock app:
* Image ids continue after that stage's ids (its CMAX), and the pixels go after its appended data.
* Our image lookup runs first and hands every other id to the previous lookup. The one literal that holds the previous
  lookup is repointed to ours.
* `touch_wrapper` / `ui_wrapper` call the wrappers already installed (symbols `TW_ORIG` / `UI_ORIG`).
* The row items that stage keeps hidden (REC 211, dash 185) are left out of our HOT CUE-mode visibility list (`HCN` items).
* Only our own cave (0x080f4400..0x080f5300) must be free.
* The output gets a `.syms.json`.

`BJR_CHAIN=<stage 1's .syms.json>` does the same for `build_range.py`:
* stage 1's layout (image ids, buffer, stream table, lookup, refresh) comes from that file instead of a rebuild;
* its lookup goes in front of whatever literal holds stage 1's lookup;
* its refresh wrapper goes in front of the one installed.

`BJA_CHAIN=<stage 2's .syms.json>` does the same for `build_arrows.py` (stage 2's lookup literal, image ids after its
CMAX, `refresh_jtab` / `VAR_RANGE`); `BJA_CAVE="lo-hi,lo-hi,.."` restricts its cave pieces to those 0xFF runs (hex, app
addresses), `BJA_SLOT=<addr>` moves its unpack slot (32-byte aligned RAM above the image). The Combined build gives it the
five runs no later stage uses. The Colored Waveforms detail / toggle / overview / PERFORM stages and the
Tweaks phase meter check only the bytes they write as free (not the whole padding), which makes those runs usable.

Without the variables all three stages build as standalone.

The previous stage can also be the Tweaks hot cue color stage alone: a syms file
`{"ext_lookup": 0x08b29714, "CMAX": 1019}` puts our lookup in front of that stage's lookup continuation. Image ids then
start at 1019 and the pixels at 0x091bd800, as on the stock app. `XDJ700 Combined`'s no8hc build uses this.

**Shared tools:** `src/sh4asm.py`, `src/sh4emu.py` (profile `beatjump`) and `src/img_lz.py` are shims of the one shared copy in `../lib/xdjtools` (its README: the profiles, the rules); `tools/pack_upd.py` and `src/verify_upd.py` forward there (same command line). A tool change goes into lib/xdjtools, never into this project.

