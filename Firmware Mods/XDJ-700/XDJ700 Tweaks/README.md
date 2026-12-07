# XDJ-700 v1.15 - Tweaks

A chain of small GUI and behaviour tweaks for the XDJ-700 firmware v1.15. Each tweak is one build stage. A stage reads the
previous stage's app image, patches it and writes the next one. The first stage reads the stock app. The result is packed
into one main-only update, `build/XDJ700M.UPD`.

`XDJ700M.UPD` holds the MAIN section only. It has no PANL section, so the player's updater never erases or rewrites the
button / LED panel's M16C. Copy it to the root of the USB stick as `XDJ700M.UPD`.

The stock firmware and the other projects are never modified. The large mods (8 hot cues, Beat Jump, colored waveforms,
Key Shift, Filter, Shortcut screen) have their own folders. The `XDJ700 Combined` project builds all of them together with
these tweaks.

## Build

`./make.sh` runs all stages in order. Then it runs the checks and packs the update:

1. Every stage writes `build/stageN_*.bin` and `build/stageN_*.bin.syms.json` (its symbol and address table).
2. `verify_static.py` checks that only the intended byte ranges differ from the stock app.
3. Each stage has a `verify_*.py` test. Most run the patched SH-4 code on the interpreter in `src/sh4emu.py` and compare it
   with a model of the stock or XDJ-1000MK2 code. Mutation checks make sure a wrong byte fails the test.
4. `verify_dup.py` tests the MY SETTINGS fields end to end on the final app (the DUPLICATION sender, the SAVE / LOAD /
   LINK chains, one settings-record pack per LOAD).
5. `tools/pack_upd.py` packs `XDJ700M.UPD`. `src/verify_upd.py` checks that it decompresses to the patched app.
6. Output: `build/xdj700_app_tweaks.bin`, `build/XDJ700M.UPD`, `build/SHA256SUMS`.

Inputs (under `ROOT = ../../..`): `firmware/XDJ700.UPD`, the extracted stock apps
`firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin` and
`firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin` (the MK2 app is the source of the art and code that
stages 6..9, 11 and 15 copy). `PY=<python>` selects the interpreter. All stage scripts run with `python -I`.

The assembler `src/sh4asm.py` and the interpreter `src/sh4emu.py` are shims of the shared copy in `../lib/xdjtools`
(its README lists the profiles and rules). `tools/pack_upd.py` and `src/verify_upd.py` forward there too, with the same
command line. Tool changes go into `lib/xdjtools`, not into this folder.

## Stages

| # | Stage (script) | What it does on the player |
|---|---|---|
| 1 | HOT CUE COLOR (`build_hotcue.py`) | MK2 hot cue colour model; HOT CUE COLOR and HOT CUE AUTO LOAD UTILITY rows |
| 2 | PHASE METER (`build_phasemeter.py`) | PHASE METER TYPE 1 / TYPE 2 (NXS2 / MK2 look) |
| 3 | QUANTIZE BEAT VALUE (`build_qbv.py`) | 1/8 .. 1 beat quantize; MY SETTINGS / DUPLICATION fields table |
| 4 | PLAYHEAD POSITION (`build_wcp.py`) | detail waveform playhead LEFT (25 %) or CENTER |
| 5 | VINYL BRAKE LENGTH (`build_brake.py`) | 0.5x .. 50x brake time |
| 6 | MK2 HOT CUE MARKERS (`build_markers.py`) | MK2 letter boxes on the overview and the detail waveforms |
| 7 | MK2 SYSTEM FONT (`build_font.py`) | the MK2's anti-aliased font; 30-row title bars |
| 8 | NEEDLE COUNTDOWN (`build_needle.py`) | the MK2's needle countdown |
| 9 | INSTANT DOUBLES (`build_instd.py`) | the MK2's SYNC - INST.D. button |
| 10 | SCREEN FRAME RATE (`build_fps.py`) | GUI redrawn at a fixed 30 fps |
| 11 | UTILITY ROWS (`build_rows.py`) | the MK2's alternating row greys in UTILITY |
| 12 | VERSION TEXT (`build_version.py`) | "Ver 2.0 EVO" on the start-up screen and in UTILITY |
| 13 | MY SETTINGS ROWS (`build_myrows.py`) | PLAYHEAD POSITION and PHASE METER TYPE through the one MY SETTINGS engine |
| 14 | REKORDBOX LOGO (`build_logo.py`) | the rekordbox logo in pure white |
| 15 | GATE CUE (`build_gate.py`) | gated hot cues A..C and the GATE button |

Findings for each stage (how each address was found, hook points, MK2 behaviour) are in `docs/*_FINDINGS.md`. The
docstring at the top of each script describes what the stage patches. Stages 11 to 15 have no findings file; their script
docstring is the description.

### Settings storage

Most options live in the flash settings record (8 bytes, written by the stock packer at `0x08d69b92`, read at boot by
the unpacker at `0x08d6a230`). Each stage chains its pack / unpack hooks in front of the earlier stages' hooks. A record
written by stock firmware reads as all defaults.

| Record byte | Bits | Option | Stage |
|---|---|---|---|
| 5 | 3..5 | QUANTIZE BEAT VALUE (the MK2's place) | 3 |
| 5 | 6 | PHASE METER WAVEFORM (stacked), Combined only | s17 below |
| 5 | 7 | GATE CUE | 15 |
| 6 | 7 | HOT CUE COLOR (the MK2's bit) | 1 |
| 6 | 4..6, and byte 7 bit 3 | MONO WAVEFORM COLOR code, Combined only | s15 below |
| 7 | 0..1 | HOT CUE AUTO LOAD | 1 |
| 7 | 2 | PHASE METER TYPE 2 | 2 |
| 7 | 3 | PLAYHEAD POSITION LEFT (player copy; Combined uses the bit for MONO) | 4 |
| 7 | 4..6 | VINYL BRAKE LENGTH | 5 |
| 7 | 7 | Beat Jump page (Beat Jump project) | - |

Options that rekordbox and the other Pioneer players also know are carried on the stick too. MY SETTINGS SAVE writes
them to `MYSETTING.DAT`, LOAD and rekordbox over LINK read them, and UTILITY > DUPLICATION sends them to the other
players. The table is `src/mysettings_fields.py`:

| MYSETTING data byte | Body offset | DUPLICATION packet | Option | Codes |
|---|---|---|---|---|
| 16 | +0x18 | +0x3c | QUANTIZE BEAT VALUE | 0x80 = 1 beat .. 0x83 = 1/8 |
| 17 | +0x19 | +0x3d | HOT CUE AUTO LOAD | 0x80 OFF, 0x81 ON, 0x82 rekordbox SETTING |
| 18 | +0x1a | +0x3e | HOT CUE COLOR | 0x80 OFF, 0x81 ON |
| 29 | +0x25 | +0x49 not sent | PHASE METER | 0x80 TYPE 1, 0x81 TYPE 2 (0x82 WAVEFORM in Combined) |

SAVE writes the bytes. LOAD and LINK apply a byte only when bit 7 is set and the code is known. The stock callers pack the
settings record once after a successful apply (`0x08d98006`, `0x08d98434`, `0x08d9e2b6`), so the stages do not pack
themselves. The DUPLICATION sender is wrapped at its unlock pool word `0x08da4dd0` and puts bytes `+0x3c..+0x3e` into the
packet. A stock 700 ignores them. An MK2, NXS2 or modded 700 applies them. Stage 3 needs stage 1's symbols for this
(`TW_HC_SYMS`).

PLAYHEAD POSITION is stored in `PIONEER/DEVSETTING.DAT` payload byte 13 (0x01 CENTER, 0x02 LEFT), where rekordbox and the
CDJ-3000 keep "Waveform current position". A pick rewrites the file through the stock settings task, and a stick that
says LEFT or CENTER sets the option when it is mounted.

### Where the code lives

Most stages append their code and data after the stock image end. Each takes the first free 4 KB page after its input
image and records its area in its syms file. This keeps the stock padding free for the 8 hot cues stage
(`0x080fa000..`) and the RGB waveform project (`0x080fc000..`). `verify_static.py` lists the allowed regions. Stage 7 adds
the MK2's font data (about 94 KB).

### 1. HOT CUE COLOR (`src/build_hotcue.py`, `docs/hotcue_color_FINDINGS.md`)
The XDJ-1000MK2's hot cue colour model.
* UTILITY row **HOT CUE COLOR** (OFF / ON, default OFF), and row **HOT CUE AUTO LOAD** (OFF / rekordbox SETTING / ON,
  default rekordbox SETTING) above it, in the MK2's order.
* A hot cue shows the colour stored with it (PCP2 colour block in the `.EXT`) on the pad, the overview and the detail
  waveforms, whatever HOT CUE COLOR says. A cue without a colour is the stock green. A hot loop without a colour is
  orange `0xfb80`.
* HOT CUE COLOR decides the colour of a cue recorded on the player. ON stores the pad's MK2 palette colour (A red,
  B cyan, C green, D blue-violet, E green, F orange, G blue, H yellow) in the cue entry exactly as the MK2 writes it.
  OFF stores none. A loop recorded on the player never gets a colour. The new cue shows its colour at once.
* HOT CUE AUTO LOAD acts at every track load. The deck's load handler copies the track's rekordbox flag into the deck's
  track descriptor (`0x0b6c41e4 + 0x3c`, hook at `0x08d31daa`), and the option overrides it (ON = 1, OFF = 0). The stock
  deck then loads A..C itself. rekordbox SETTING also auto-loads a track that is not a rekordbox track, as the MK2 does.
* Colours come from the loaded track's cue list. Because the deck's cue block can hold a `.DAT` list without colours,
  `get_colours` remembers each track's colours (`COLCACHE`, key = the deck's track record). It exports them at `ST+0x38`
  and `ST+0x3c` for stage 6 and the 8 hot cues stage. With `TW_COLOURS_FROM_LIST=1` the 8 hot cues stage fills COLCACHE
  from its own cue list and `get_colours` has no reader of the ANLZ cue block.
* Images are recoloured through an entry hook on the image accessor `FUN_08b29708`: it points an image record at a
  recoloured clone in free RAM (`HOTCUE_CLONE_BASE`, stock `0x09560000`), written through P2 and invalidated with `ocbi`.
* To record a hot cue on the 700: REC, the pad, REC again.

### 2. PHASE METER (`src/build_phasemeter.py`, `docs/phasemeter_FINDINGS.md`)
* **BROWSE > MENU > MY SETTINGS > PHASE METER TYPE** with **TYPE 1** and **TYPE 2** (the current one ticked).
* TYPE 1 is the stock meter. TYPE 2 is the NXS2 / MK2 look: an orange master line and a blue own-deck line with the beats
  as ticks (red = first beat of a bar), the master's ticks hanging down and the own ticks pointing up, a white centre
  marker, 20 ms per pixel, scrolling right to left. It is drawn on the main and PERFORM screens in the stock meter's
  216 x 20 rows. Without a tempo master (not linked), like the MK2, only the line and the marker show.
* Storage: record byte 7 bit 2 and `MYSETTING.DAT` byte 29.

### 3. QUANTIZE BEAT VALUE (`src/build_qbv.py`, `docs/qbv_FINDINGS.md`)
* UTILITY row **QUANTIZE BEAT VALUE** third in the list, values 1/8, 1/4, 1/2, 1 Beat (default 1 Beat).
* The info bar shows `QUANTIZE : 1`, `: 1/2`, `: 1/4` or `: 1/8` right of REMAIN (x 352), red while QUANTIZE is on. While
  AUTO CUE is on, the label sits right of the 700's own A.CUE box.
* With QUANTIZE on, the quantized actions wait for the next sub-beat with the MK2's own arithmetic (`FUN_0934b2d0`,
  `FUN_0934b42a`): quantized hot cues, the loop handler, beat loops and REV / SLIP REV (six engine call sites).
* This stage also installs the MY SETTINGS / DUPLICATION fields table above.
* Not ported: the MK2's newer quantize paths in `FUN_0933720a` / `FUN_0933a254` and its beat-scheduled starts
  (`FUN_09345374`, `FUN_0934789a`).

### 4. PLAYHEAD POSITION (`src/build_wcp.py`, `docs/wcp_FINDINGS.md`)
* **BROWSE > MENU > MY SETTINGS > PLAYHEAD POSITION** with **LEFT** and **CENTER** (the CDJ-3000 calls it WAVEFORM CURRENT
  POSITION).
* CENTER is the stock detail waveform. LEFT puts the white playhead line at 25 % of the waveform window (column 125 of
  500): 125 columns of what has played, 375 of what is coming. Main and PERFORM screens, beat ticks, loop overlay and cue
  triangles follow.
* Storage: `DEVSETTING.DAT` byte 13 (see above) and record byte 7 bit 3 (the player copy, `PLAYER_COPY` in `build_wcp.py`).

### 5. VINYL BRAKE LENGTH (`src/build_brake.py`, `docs/brake_FINDINGS.md`)
* UTILITY row **VINYL BRAKE LENGTH** at the top of the list: **0.5x, 1x (stock, default), 2x, 4x, 8x, 15x, 25x, 50x**.
  The stock stop takes about 90 ms.
* The brake ramp length is `K / speed`, with `K = 6,000,000` in one literal at `0x08d3714c`. The row's setter writes
  `K * factor` there. Vinyl START is unchanged.
* Player only (record byte 7 bits 4..6). Other players have a physical brake control.

### 6. MK2 HOT CUE MARKERS (`src/build_markers.py`, `docs/markers_FINDINGS.md`)
* Hot cues on the overview and the detail waveforms are the MK2's boxes: 11 x 10 px in the cue's colour with the letter
  cut out in black. They sit above and below the main detail waveform, above the PERFORM waveform, and above and below
  the overview. The letter art is the MK2's (images 964..971).
* Colour: always the stored colour, else green; a loop without a colour is orange (see stage 1).
* Memory cues and the cue point use the MK2's images and rows too (`MARKERS_MK2CUES=1`), and the markers are drawn in the
  MK2's order (`MARKERS_ZORDER=1`).
* The detail waveforms draw a hot cue from two flag families: the cue list's (upper triangle) and the deck slot's (lower
  triangle). A cue recorded on the player can come in either one. The stage reads both and clears every stock hot cue
  triangle.
* The overview box sits at the marker x + 4 (box columns 1..11), like the MK2's drawer `FUN_09527926`.
* With `TW_HC8_SYMS=<the 8 hot cues stage's syms>` the boxes show all 8 letters from that stage's cue table.
* Options: `MARKERS_MK2GREEN` (the MK2's default colours for a cue without a colour), `MARKERS_LOWROW` (the lower overview
  row in the slot colours), `MARKERS_ZORDER`, `MARKERS_MK2CUES`. All default to 1; 0 gives the plain look.

### 7. MK2 SYSTEM FONT (`src/build_font.py`, `docs/font_FINDINGS.md`)
* All system-font text (browse lists, UTILITY, popups, track info) is drawn in the MK2's anti-aliased 27 px font. This
  covers the 14 language sets with a Latin or Cyrillic character set. Japanese, Chinese and Korean keep the 700's own
  fonts, because the MK2's CJK fonts (5.4 MB) do not fit. Text that is an image (button captions, labels) is unchanged.
* The browse labels' brackets 【 】 and the rating stars ☆ ★ of the TRACK FILTER screen are the MK2's glyphs (from its
  Korean font 3). Every other two-byte character is the 700's own glyph, widened from 1 to 2 bits per pixel.
* The 700's font engine is older than the MK2's. The stage adds:
  * an anti-aliasing pixel writer. The edge greys are the MK2's own fixed colours from its gradient table, picked by text
    colour and by whether the background is dark or light. Black text on the grey title bars, greyed text on the coloured
    bars, the playing green on light rows and the scrolling title all use the MK2's rows;
  * a taller clip for strings in the MK2 font (2 px at the top, 3 px at the bottom), because the 700's boxes are made for
    24 px glyphs and would cut the descenders. Boxes of 27 px or more keep their own clip;
  * the image lookup for the title bars (below).
* **Title bars of 30 rows.** The MK2's title bars are 30 rows high. The 700's bars are 27. The list panel's header, the
  right-hand panel's header and the main screen's title bar are all 30 rows at y 73..102. They grow 3 rows upward, nothing
  below y 102 moves, and each panel's other nodes move 3 rows down in the data ROM. The bars are built at run time by the
  stage's image lookup into the pixel memory of the stock main bars, so the image does not grow. Text and icons sit as on
  the MK2 relative to the bar (capitals bar + 5, bracket / icon ink bar + 4, the FILTER funnel bar + 7). The list's scrolling
  text layer is placed at the panel's new y. The category icon node moves from x 12 to x 15 (the MK2's).
* The header of an opened playlist folder shows the open folder icon (item type 53), as on the MK2. This is a hook in the
  title line drawer (`fh_ttl`, pool word `0x08dc152c`).
* Data: the MK2's font 0 (78 KB) with its glyph tables is appended at `0x091c3000..0x091da000`.
* The 700's own fonts stay. The CJK ones are the only way the 700 draws kana, kanji, Hangul and hanzi.

### 8. NEEDLE COUNTDOWN (`src/build_needle.py`, `docs/needle_FINDINGS.md`)
The MK2's needle countdown, ported from its code:
* While a track plays under NEEDLE LOCK, a touch on the overview sets a countdown point, snapped to the nearest bar start
  of the beat grid. Moving the finger moves the point.
* The second "Bars" row of the beat countdown counts bars.beats to the point in the MK2's green digits (main and PERFORM
  screens). It is red below 17 beats and shows "- . -" when the point is more than 400 beats away.
* A 3 px green line marks the point on the overview. While the finger is down, green ticks every 16 bars run from the point
  along the tick row.
* The countdown ends when the playhead passes the beat after the point, when a track loads, or when a needle search starts.
  It keeps running while paused.
* Not ported: the MK2's NEEDLE COUNTDOWN strip under the overview (it would sit behind the 700's enclosure), the detail
  waveform preview while touching, and the time-based count for a point before the first beat.

### 9. INSTANT DOUBLES (`src/build_instd.py`, `docs/instd_FINDINGS.md`)
The MK2's SYNC - INST.D. button:
* SYNC carries the MK2's "- INST.D." label (plain SYNC in PC control mode). A short touch toggles sync. With sync off,
  sync turns on at the release (the MK2 handler).
* A **1 s hold** on a player that is not the sync master loads the master's track over LINK and starts it at the master's
  position, with sync on or off, also while the master loops. With sync off, SYNC stays off and the copy follows the master
  hidden until it is locked to the master's beat (the MK2's own flag and code on the 700's twin of its sync-follow
  function). The hold is refused when this player is the master, there is no master, or the master's track is not a
  rekordbox track.
* Loading the master's track by hand over LINK also starts it at the master's position with sync off, as on the MK2.

### 10. SCREEN FRAME RATE (`src/build_fps.py`, `docs/fps_FINDINGS.md`)
* The GUI is redrawn at a fixed **30 fps** (stock 20 fps, one frame per 50 ms). The panel refreshes at 60 Hz. The GUI now
  draws its next frame as soon as the last one is on screen, and the frame interrupt shows one every 2nd refresh.
* The GUI timers are ticked by the render with a fixed credit per pass. Each pass has a 33 ms floor (`mov #33,r1`) and
  credits 33 (`mov #33,r4` at `0x08db697e`). Both are needed; without them the GUI timers run about 7 times fast and the
  start-up splash is too short.
* Trade-off: the GUI runs above the rekordbox database client and artwork loading, which get a little less CPU time.
* No UTILITY row.

### 11. UTILITY ROWS (`src/build_rows.py`)
* The UTILITY list's rows alternate in two greys, (49,48,49) and (24,28,24), the first row the lighter, as on the MK2. The
  700's list background image 0x357 has every row (24,28,24). The MK2's 0x59a alternates them. Below the header the two
  images are the same apart from that, so the build pastes the MK2's pixels into 0x357 in place (checked pixel by pixel).
* The cursor and edit rows' cells (images 0x3df, 0x3e0) are the MK2's 0x620 / 0x621: flat (222,222,230) label cells and
  (148,161,172) value cells.
* Pixels only, in place. No setting.

### 12. VERSION TEXT (`src/build_version.py`)
* The start-up screen and UTILITY > VERSION No. say **"Ver 2.0 EVO"**. `VERSION_TEXT="..."` sets another text (printable
  ASCII, up to 27 characters; the screens show "Ver " + the text). `VERSION_UTILITY=0` keeps the UTILITY row stock.
* The version is read from the app header (`0x08000740`, "1.15") through the getter `FUN_08ddf518`, which has eleven
  callers. The stage adds its own getter and points only the two display callers' pool words (`0x08dd2fec`, `0x08dd1a84`)
  at it. **The header stays 1.15 on purpose.** The updater installs a part only when its version is newer than the
  installed one, so a header saying 2.0 would make every later 1.15 file a downgrade. The Pro DJ Link packets, the update
  screen and the logs keep the real version.

### 13. MY SETTINGS ROWS (`src/build_myrows.py`, `docs/MYSETTINGS_ENGINE.md`)
* PLAYHEAD POSITION and PHASE METER TYPE in BROWSE > MENU > MY SETTINGS go through the one MY SETTINGS engine
  (`../lib/xdjtools/ms_engine.py`, modelled on the MK2's id-driven engine). Stages 2 and 4 keep only their values
  (`pm_get` / `pm_set`, `wp_get` / `wp_set` + `ds_write`). The engine is the only writer of the popup's three pool words.
* While browsing a LINK player's stick, PLAYHEAD POSITION reads and writes that stick's `DEVSETTING.DAT` byte 13 (the MK2's
  behaviour, packet 0x48 through the stock settings task). A peer that cannot be used makes the pick a silent no-op.
* Test: `../lib/xdjtools/verify_myrows.py`.

### 14. REKORDBOX LOGO (`src/build_logo.py`)
* The "rekordbox" logo is pure white (the hexagon mark and every letter), as on the CDJ-3000. Stock draws "rekor" and "ox"
  in red and the mark and "db" in light grey. The Pioneer DJ logo is unchanged.
* The pictures are three stock images, 400 x 88 RGB565: 0x10e and 0x10f are fade-in steps 1 and 2 of the start-up screen,
  0x110 is step 3 and the main screen's picture with no medium. Each artwork pixel's coverage (red letter pixel R5 / 18,
  grey pixel G6 / 51) becomes pure white times that coverage, so the antialias ramps keep their order. The fade steps use
  the stock fade factors. Pixels only, in place, 41,918 bytes. `build_logo.py` asserts the stock pixel hashes first and the
  result hashes after.

### 15. GATE CUE (`src/build_gate.py`)
* UTILITY row **GATE CUE** (OFF / ON) under QUANTIZE BEAT VALUE, stored in record byte 5 bit 7.
* With GATE CUE on and the deck paused, holding a hot cue pad plays from the cue. Letting go stops and returns to the cue.
  A hot loop pad loops while held and returns to the loop start on release. PLAY while holding latches: the deck plays
  on after the release. While the deck plays, a pad is the normal hot cue. OFF is stock.
* Engine here (`--engine stock`): the stock A..C key step. Its two pool words (`0x08d4aee8`, `0x08d4b07c`) go to `g_kstep`,
  the two press pool words (`0x08d4436c`, `0x08d443ec`) to `g_press`, and the four PLAY handler pool words are wrapped for
  the latch. In the Combined build (`--engine none`) the 8 hot cues stage's own engine does the gating, and the row is
  greyed in builds without it.
* The **GATE button** on PERFORM (HOT CUE mode, at the place of the BEAT JUMP [1|2] page button, x 18..85, y 205..230) is
  drawn by this stage when `--stock` and `--mk2` are given: the HOT CUE label images composed with the Beat Jump project's
  art, stored LZ-compressed. A PERFORM touch toggles the option and packs the record. In the Combined build the Beat Jump
  stage draws the button.

## Combined-only stages

These three stages live in this folder, but `make.sh` does not run them. They patch the Colored Waveforms and Beat Jump
stages, which only the `XDJ700 Combined` chain has. Their tests run in the Combined `make.sh`.

### MONO WAVEFORM COLOR (`src/build_mono.py`, `src/mono_colours.py`, `src/verify_mono.py`, `docs/mono_FINDINGS.md`)
* UTILITY row **MONO WAVEFORM COLOR** under QUANTIZE BEAT VALUE: PINK, RED, ORANGE, YELLOW, GREEN, AQUA, **BLUE (DEFAULT)**,
  PURPLE, USB BACKGROUND. It sets the base colour of the blue ("MONO") waveform look, keeping its gradients and shades.
  USB BACKGROUND uses the BACKGROUND COLOR of the loaded track's source medium (BLUE when it has none).
* Player only: record byte 6 bits 4..6 and byte 7 bit 3. The stock boot loader reads byte 6 bit 0 as "erase the settings"
  and bits 4..6 as the record version (0 or 1 migrates), so bit 0 is always 0 and the 3-bit field is always 2..7. The
  extra bit in byte 7 gives the ninth code.
* The colour sets are copied over the five tables the blue look reads, only when the set changes (`mono_sync`).

### WIDE DETAIL WAVEFORM (`src/build_wide.py`, `src/verify_wide.py`)
* The main detail window and the PERFORM half waveform are 534 columns at screen x 99..632 (the 1-beat arrows' outer
  edges; stock 500 at 116..615). Pixels per beat are unchanged at every zoom, so the window shows 34 columns more time.
  CENTER is at canvas column 267 (screen 365..367, where the stock playhead is), LEFT at 133.
* Canvas rows are 0x430 bytes. The three 5-row marker strips move to RAM `0x09517000..0x0951aed0`. The canvas to surface
  copies are one row-major copy in a cave at `0x080ff000`. Every renderer of the window follows (the blue rasterizers,
  the RGB / 3Band configs, PLAYHEAD POSITION's lines, the MK2 markers, Key Shift's view).

### PHASE METER STACKED / WAVEFORM (`src/build_stacked.py`, `src/stacked/`, `src/test_stacked.py`, `src/verify_stacked.py`)
* PHASE METER gets a third value, WAVEFORM (code name STACKED): record byte 5 bit 6, `MYSETTING.DAT` byte 29 = 0x82. It
  also appears in MY SETTINGS (through the engine) and on the SHORTCUT screen. A tap on the phase meter area
  (x 168..563, y 111..163) cycles TYPE 1 / TYPE 2 / WAVEFORM.
* The view is C code (`src/stacked/stacked.c`, linked at `0x092f4000` by `stacked.ld`, entered through `entry.S`). It draws
  into the Beat Jump arrows' image slot (node 56) between the 1-beat arrows: the other deck's badge and bar countdown,
  then one lane per other LINK deck (1..3) with its PWV3 waveform in orange at our detail's scale times its pitch ratio,
  PQTZ beat ticks, faded over 36 columns at both ends, and our playhead line.
* The data comes over LINK in the DbCli task (the stock dbserver beat grid `0x2204` and waveform detail `0x2904` requests,
  one at a time). A failed fetch is asked again about every 3 s, at most 20 times per track.
* The module is host-testable: `src/stacked/host.h` and `test_stacked.c` run it against a model of the display.

## Options

Unset, the chain builds the standard Tweaks update. The Combined build sets these.

| Option | Used by | Meaning |
|---|---|---|
| `HOTCUE_CLONE_BASE`, `HOTCUE_CLONE_END` | stage 1 | RAM block of the colour clones (stock `0x09560000`, which the RGB project's PWV7 copy grows over) |
| `TW_COLOURS_FROM_LIST=1` | stage 1 | `get_colours` without the ANLZ-block reader, for builds with the 8 hot cues stage after it |
| `TW_HC_SYMS=<stage 1 syms>` | stage 3 (required) | stage 1's HOT CUE COLOR / AUTO LOAD words for MY SETTINGS and DUPLICATION |
| `TW_HC8_SYMS=<8 hot cues syms>` | stage 6 | markers use the 8-cue table; the 8 hot cues stage's own overview markers are switched off |
| `MARKERS_*` | stage 6 | see stage 6 |
| `VERSION_TEXT`, `VERSION_UTILITY` | stage 12 | see stage 12 |
| `TW_FREE_ID`, `TW_QV`, `TW_WS`, `TW_BV`, `TW_GATE` ... | verifiers | where the verifier finds state words and the first free image id when other mods moved them |

Every stage is chainable: it takes any already-modified app, finds the UTILITY record array, the pool words and the pack /
unpack hooks wherever earlier stages left them, and chains its own hooks in front.

## Layout

* `make.sh` - the build.
* `src/` - `build_*.py` stage scripts, `verify_*.py` tests, `mysettings_fields.py`, the `sh4asm.py` / `sh4emu.py` shims,
  and `stacked/` (C source of the stacked view).
* `tools/` - `pack_upd.py` (shim of the shared packer).
* `docs/` - the findings per tweak (addresses, hooks, MK2 behaviour). Section numbers and headings are referred to from
  code comments.
* `build/` - the outputs (created by `make.sh`).
