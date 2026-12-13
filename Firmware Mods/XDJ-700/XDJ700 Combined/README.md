# XDJ-700 v1.15 — Combined (all mods in one firmware)

> **Every build is a main-only update, `XDJ700M.UPD`: it never touches the button/LED panel.** Copy the file to the
> stick's root as `XDJ700M.UPD` and update as usual. A full `XDJ700.UPD` (Pioneer's own too) ends every update by
> erasing and reprogramming the panel's M16C controller, even when its firmware is unchanged. If that step goes wrong,
> the panel stays blank (no LEDs, no buttons). The player's updater also accepts the MAIN part alone as `XDJ700M.UPD`
> and then skips the panel entirely. Our mods never write the panel. To go back to stock, install Pioneer's own 1.15
> `XDJ700.UPD` (see the top-level README); `make.sh stock` also writes its MAIN part alone, byte for byte, as
> `build/stock/XDJ700M.UPD`.
> The update applies the file only when started with the same buttons as for any update: the updater skips a part whose
> version is not newer than the installed one unless the start-up key combination sets its force flag (all our files
> say 1.15).

> **Flash ceiling.** The packed app must end below **0x7E0000**. The settings record sector starts at 0x7F0000.
> `verify_upd.py` checks the ceiling on every packed UPD and prints the free bytes; `src/check_upds.py` checks that no
> flashable UPD in the mod build trees has a PANL section.

> **The DSP.** The 8 Hot Cue Preload builds (`dsp`, `dspcpu` and the release build) use the XDJ-1000MK2's main-CPU
> engine on the 700's own DSP program, enlarged to 9 cue slots. They never contain the XDJ-1000MK2's DSP program: its
> start-up code sets the DSP's SDRAM up for the MK2's board (32-bit), the 700's board is 16-bit, and a player that boots
> it stays dark. `brick_guard.py` (DSP-mod project) runs on every final app before it is packed. It checks that the
> 700's DSP bootstrap, start-up, EMIF / SDRAM / PLL / MAR / cache bytes and the uploader chain are stock, and that no
> MK2-only DSP block is in the image.

## What Combined is

`make.sh` builds all finished XDJ-700 mods of this repository into one firmware. It starts from the stock 1.15 MAIN app
(extracted from Pioneer's `XDJ700.UPD` by `tools/extract.py`), runs the other projects' own stage scripts one after
the other (each stage reads the previous stage's output and adds its code, images and hooks), and packs the last
output as a main-only `XDJ700M.UPD`. The projects' sources are only read. Where two projects would collide, their
scripts have stacking options (environment variables); `make.sh` sets them (see "How it is built").

The firmware still reports version 1.15 in its header (the updater's "newer version" rule). The start-up screen and
UTILITY > VERSION No. say "Ver 2.0 EVO".

## What you get

**XDJ700 Colored Waveforms**
* RGB and 3Band waveforms on the detail, overview and PERFORM waveforms. `.2EX` files load by themselves. Color over
  Pro DJ Link: a LINK track is drawn with its source medium's WAVEFORM COLOR and PLAYHEAD POSITION.
* MY SETTINGS > [WAVEFORM COLOR] (MONO / RGB / 3BAND).
* MONO (the stick's BLUE) looks like the XDJ-1000MK2's blue: the blue background gradient on the detail and PERFORM
  waveforms and the MK2's two-tone blue overview, in the base color of UTILITY > MONO WAVEFORM COLOR.
* Color detail waveforms up to the stock 60:00 stop (LINK_C2, see stage 9).

**XDJ700 Beat Jump**
* HOT CUE / BEAT JUMP toggle on the PERFORM screen: ◀◀1 ▶▶1 ◀◀2 ▶▶2 ◀◀4 ▶▶4 (loop move while a loop is active).
* A CDJ-3000-style [1 | 2] page button under the BEAT LOOP label (BEAT JUMP mode only): page 2 = ◀◀8 … ▶▶32. The page
  is kept in the settings record.
* The CDJ-2000NXS2's "1 Beat" arrows beside the phase meter on the main screen (one beat on either page).

**XDJ700 8 hot cues (stock DSP)** (full and no8hc differ here)
* 8 hot cues in 2 banks of 4 (A–D / E–H, BANK button), A–H overview markers, record into an empty pad, DELETE / CALL
  modes. On the stock DSP only the last 3 pressed cues jump instantly.
* The A–C pressed highlight is fixed.

**XDJ700 DSP mod - 8 hot cues + flac + key shift** (route B, the dsp variants)
* The XDJ-1000MK2's DJcont engine on the 700's own 9-slot DSP program: all 8 hot cues are pre-rolled at track load, so
  every pad press A–H is instant. QUANTIZE BEAT VALUE reaches the engine as its beat divisor. Hot cue carry-over,
  quantized beat jump, CONTINUE and GATE CUE work as on the MK2.
* FLAC: decoded on the DSP (dspcpu) or by libFLAC on the main CPU as a 16-bit AIFF stream (the release build, see
  `build.sh`). 24-bit WAV / AIFF play as 16 bit. See "Builds".

**XDJ700 Tweaks**
* UTILITY rows: VINYL BRAKE LENGTH (top), QUANTIZE BEAT VALUE (under LOAD LOCK), GATE CUE, MONO WAVEFORM COLOR (PINK ..
  AQUA, BLUE (DEFAULT), PURPLE, USB BACKGROUND = the track's stick's rekordbox BACKGROUND COLOR), HOT CUE AUTO LOAD,
  HOT CUE COLOR.
* MY SETTINGS rows: [PLAYHEAD POSITION], [PHASE METER TYPE] (TYPE 1 / TYPE 2, and STACKED in full and dspcpu: the
  other linked decks' waveforms stacked in the phase meter area).
* MK2-style hot cue markers: letter boxes A–H in the rekordbox colors on the overview and the detail waveforms.
* A wide detail waveform (534 columns) and the same on PERFORM.
* The XDJ-1000MK2's anti-aliased system font (English, European languages, Russian; browse labels as [ARTIST] etc.;
  Japanese / Chinese / Korean and every CJK character stay in the 700's own fonts), its UTILITY row greys and its
  NEEDLE COUNTDOWN (NEEDLE LOCK touch point, green Bars count).
* The screen at 30 fps (stock 20).
* FINE TEMPO, switched together with BPM WITH TWO DECIMALS (the tap on the BPM box): while it is ON the pitch fader
  sets the tempo in 0.01 % steps on every TEMPO RANGE; one step of the fader's A/D converter is about 0.012 / 0.02 /
  0.032 / 0.2 % around the centre. The centre keeps stock's 0.00 band, so the centre detent reads 0.00 % as on a stock
  player. While it is OFF (the default) the tempo is the stock one, bit for bit (0.02 / 0.05 / 0.05 / 0.5 % steps).
* The MK2's INSTANT DOUBLES (SYNC "- INST.D.": hold it to load the master's track at the master's position; with sync
  off the copy follows the master in the background, SYNC unlit).
* The rekordbox logo in white, "Ver 2.0 EVO" in the version text.
* The rekordbox / LINK / USB source buttons one row taller each, the rekordbox button's top at the 30-row title bar's.

**XDJ700 Shortcut Screen + Matching**
* The XDJ-1000MK2's SHORTCUT screen: long press REKORDBOX opens it, BACK returns. Quick settings PHASE METER,
  PLAYHEAD (CENTER | LEFT, in the media panel right of SAVE), HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE, MY SETTINGS
  LOAD / SAVE, WAVEFORM COLOR MONO / RGB / 3BAND, and the browse jumps TRACK / PLAYLIST / SEARCH / MATCHING. Tiles are
  greyed by the MK2's / CDJ-3000's rules.
* The MK2's MATCHING browse category: [MATCHING] in the Browse root, PLAYER n, the tracks matched in rekordbox to that
  player's track (also for LINK players).

**XDJ700 Filter**
* The XDJ-1000MK2's TRACK FILTER: a FILTER key in the top bar (tap: the track list filtered, the list's funnel and
  count, the key green while that list shows; long press: the TRACK FILTER screens).
* BPM KEY page (BPM ±%, KEY, RATING, COLOR, MASTER PLAYER), MY TAG page (the stick's My Tag columns and tags, CRITERIA
  AND / OR) and its info view. Loading from a filtered list loads the selected track.

**XDJ700 Key Shift**
* A TRANSPORT / KEY SHIFT toggle under PERFORM, the KEY SHIFT view (full-size waveform, the key shift row in the hot
  cue row, MASTER TEMPO button), the shifted key in the title bar, and the pitch shift itself on the 700's DSP.

MY SETTINGS (stick-side): LOAD, SAVE, BACKGROUND COLOR, **WAVEFORM COLOR** (MONO / RGB / 3BAND), **PLAYHEAD POSITION**,
**PHASE METER TYPE**.

## Builds

`zsh make.sh [full | no8hc | dsp | dspcpu | stock | all]` (default `all`). The release build is not in `all`: the root
`build.sh` makes it and copies its UPD to `out/XDJ700M.UPD`. Each target has its own folder under `build/` with the
UPD, the final app, `SHA256SUMS`, a `MANIFEST` (source hash, option values, check results, free flash) and the check
reports. `build/BUILDS.log` gets one line per packed UPD.

| Target | UPD | What is in it |
| --- | --- | --- |
| `full` | `build/XDJ700M.UPD` | everything in the lists above, on the stock DSP; Key Shift with the pitch shift; PHASE METER STACKED |
| `no8hc` | `build/no8hc/XDJ700M.UPD` | the same without the 8 hot cues and without PHASE METER STACKED: the stock row (A, B, C, REC, CALL) with the HOT CUE / BEAT JUMP toggle, and MK2 boxes for A–C |
| `dsp`: **8 Hot Cue Preload** | `build/dsp/XDJ700M.UPD` | full + route B (stages 20..24): the XDJ-1000MK2's engine on the 700's own 9-slot DSP program. 24-bit WAV / AIFF play as 16 bit (stage 23); Key Shift's pitch shift runs on the route B DSP program (stage 24). No FLAC / ALAC |
| `dspcpu`: **8 Hot Cue Preload + FLAC** | `build/dspcpu/XDJ700M.UPD` | dsp + FLAC and ALAC decoded on the 700's DSP the XDJ-1000MK2's way (stage 25): the MK2 code parses the file on the main CPU and feeds the compressed stream, a decoder module in the DSP's SDRAM decodes it. 16 / 24 bit, 44.1 / 48 kHz, mono or stereo. The main CPU decodes nothing. PHASE METER STACKED |
| the release build: **XDJ-700 2.0 EVO Firmware 1.0.2** | `out/XDJ700M.UPD` (made by the root `build.sh`) | dsp with FLAC decoded on the main CPU (libFLAC, "CPU FLAC") and handed to the engine as a regular 16-bit AIFF stream (24-bit sources are dithered to 16 bit); ALAC is refused (E-8305). No stage 25, no PHASE METER STACKED (PHASE METER TYPE 1 / TYPE 2 only, `TW_PM_STACKED=0`). This is the build the root `build.sh` and the web builder make. Its base chain (stages 1..19b with `TW_PM_STACKED=0`) is built in a `base` folder in its build folder and is checked, not packed |
| `stock` | `build/stock/XDJ700M.UPD` | Pioneer's 1.15 MAIN part, byte for byte: back to stock |

GATE CUE (UTILITY row, GATE button in HOT CUE mode) needs route B's engine: in full and no8hc the row is greyed and the
button hidden.

## How it is built

`make.sh` takes the stock 1.15 MAIN app (`firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin`, made by
`tools/extract.py`) and runs the stages below in order. Stage outputs are `build/stages/s<nn>_*.bin` with a
`.syms.json` next to each (the addresses a later stage chains onto). Stages that append code put it on the first free
4 KB page after their input; the stock app image ends at 0x091bd788. Before anything is built, `src/check_env.py
refuse` stops the build when a test-only switch, a research option at a non-default value, or a variable that
`make.sh` sets itself per stage is set in the shell (see "Checks").

| # | Project: script | What it does | Stacking option / placement |
| --- | --- | --- | --- |
| 1 | Tweaks: `build_hotcue.py` | HOT CUE COLOR + HOT CUE AUTO LOAD (UTILITY) | `HOTCUE_CLONE_BASE=0x093c0000` (`HOTCUE_CLONE_END=0x09400000`): the color clones move out of the RGB PWV7 copy's RAM (0x09540000..). In full / dsp builds it is built without its ANLZ-block reader (`TW_COLOURS_FROM_LIST=1`): the colors come with the cue list |
| 2 | 8 hot cues: `build_hc4.py` (not in no8hc) | 2 banks of 4 (A–D / E–H) on the stock DSP, LRU over the 3 slots, A–C highlight fix | `HC4_OVERVIEW=0`: no overview marker layer of its own, stage 14 draws every overview box (the overview drawer entry stays stock for it) |
| 3 | Beat Jump: `build_mod.py` | HOT CUE / BEAT JUMP toggle, jump pads ◀◀1 ▶▶1 … ▶▶4 | `BJ_CHAIN`: its image lookup goes in front of stage 2's (full) or stage 1's continuation at 0x08b29714 (no8hc); its touch and refresh wrappers call the earlier ones; its image ids and pixels follow stage 2's. REC and the spare dash stay hidden by stage 2 |
| 3b | Beat Jump: `build_range.py` | BEAT JUMP page 2 (8 / 16 / 32) and the [1 \| 2] page button (label nodes 141 / 142); jump table ×1 / ×8; HOT CUE mode's GATE button (`BJR_GATE=1`) | `BJR_CHAIN=<stage 3 syms>`: lookup, touch head and refresh in front of stage 3's; its page-2 pads are deltas on stage 3's pads, unpacked into its own RAM slot `BJR_SLOT` 0x09510000. Settings record byte 7 bit 7 |
| 3c | Beat Jump: `build_arrows.py` | the NXS2's 1-beat arrows beside the phase meter on the main screen (node 56 of the main panel) | `BJA_CHAIN=<stage 3b syms>`; `BJA_CAVE`: code and images in the 0xFF runs of the 0x080f.... caves that no later stage uses; unpack slot `BJA_SLOT` 0x09500000 (RAM). The main screen's refresh entry and the touch head are chained in front of the installed ones |
| 4–9 | Colored Waveforms: `build_rgb` .. `build_link` | RGB / 3Band detail, toggle, overview, PERFORM, `.2EX`, LINK | `RGB_BAND3`, `RGB_FCAVE`: the two far caves lie after the image. `RGB_RGBBUF=0x09300000`: the LINK RGB buffer goes above the longer image. `XDJ_BASE_PATCHED=1`. Stage 9 also holds the LINK track settings (a LINK track follows its source medium's WAVEFORM COLOR / PLAYHEAD POSITION, like the XDJ-1000MK2) and `LINK_C2` (C2-lite): `c2_init` on the boot pool word 0x08cb8970 takes ONE 0x420000 block from the edbmalloc pool at boot and rewrites the detail slot, the caps and the two renderer copies so color detail waveforms reach the stock 60:00 stop. It is all-or-nothing: without the block the C1 layout stays (`C2_STATE` 0x094ff088 says which). A guard on the dbserver tag read (0x08d033d8) turns a dry pool into "no tag" instead of a freeze |
| 10–13 | Tweaks: `build_phasemeter` / `build_qbv` / `build_wcp` / `build_brake` | PHASE METER TYPE, QUANTIZE BEAT VALUE, PLAYHEAD POSITION, VINYL BRAKE LENGTH | none: each takes the next free page |
| 14 | Tweaks: `build_markers.py` | MK2 hot cue markers: letter boxes A–H on the overview and detail (A–C in no8hc) | full: `TW_HC8_SYMS=<stage 2 syms>` (the eight letters come from stage 2's cue table). It hooks the stock overview drawer entry itself (`mk_ovtramp`). `MARKERS_MK2GREEN`, `MARKERS_LOWROW`, `MARKERS_ZORDER`, `MARKERS_MK2CUES` (default 1): the MK2's greens, its lower overview row (deck-slot family), its draw order and its memory cue / cue point images, painted once at run time into RAM (see the RAM maps). The cue walk (both last knobs 1, s12 in front): the rasterizers' per-column cue calls are skipped and the post-pass walks the frame's cues once (`mk_walk`); s12's two window literals point at its `mk_qwd` / `mk_qwp` (declared CHAIN) |
| 15 | Tweaks: `build_font.py` | MK2 system font; the main title bar, list header bar and right-hand panel in the font stage's 30-row layout ("option B") | none: next free page |
| 15b | Tweaks: `build_needle.py` | NEEDLE COUNTDOWN | next free pages; its image ids 0x900..0x90c go through the image lookup in front of stage 1's color hook |
| 15c | Tweaks: `build_instd.py` | INSTANT DOUBLES | next free pages; the SYNC images 898..901 through the lookup in front of stage 15b's |
| 15d | Tweaks: `build_fps.py` | SCREEN FRAME RATE: 30 fps fixed, no UTILITY row | next free page |
| 15e | Tweaks: `build_rows.py` | UTILITY ROWS in the MK2's two alternating greys (image 0x357's pixels, in place) | none |
| 15f | Tweaks: `build_version.py` | VERSION TEXT: "Ver 2.0 EVO" on the start-up screen and in UTILITY > VERSION No. | next free page (getter and text); the pool words 0x08dd2fec (start-up screen) and 0x08dd1a84 (UTILITY row) point at it. `VERSION_TEXT="..."` sets the text, `VERSION_UTILITY=0` keeps the UTILITY row stock |
| 15g | Tweaks: `build_logo.py` | REKORDBOX LOGO: the mark and the letters of images 0x10e / 0x10f / 0x110 in pure white (CDJ-3000 look); pixels only, in place | none: no page, no hook |
| 15h | Tweaks: `build_mono.py` | MONO WAVEFORM COLOR (UTILITY row, record byte 6 bits 0 / 4 / 5 / 6); recolors the blue look's five tables from the three blue renderers' memset pool words | next free page. Combined only. `RGB_MSCAVE` = the page after stage 15j (15i's page: 15j appends nothing) |
| 15i | Tweaks: `build_gate.py --bjr <s03b syms> --engine none` | GATE CUE: UTILITY row, record bit (byte 5 bit 7, the chain head), the four PLAY wrappers | next free page. The gate engine is stage 20's own8 (route B) |
| 15j | Tweaks: `build_tempo.py` | FINE TEMPO, switched on BPM WITH TWO DECIMALS (bit 0 of bp19's `VAR_BP`): the fader handler `FUN_08d49e68`'s steps table `0x080b7d50` = its clamp values, its two range blocks rewritten in place (79 halfwords). ON: the pitch fader in 0.01 % steps on every TEMPO RANGE, 0.00 while \|q\| < 2 / 5 / 5 / 50 (stock's zero band, position for position), else q. OFF: q rounded toward zero to a multiple of 2 / 5 / 5 / 50 = the stock tempo exactly (0.02 / 0.05 / 0.05 / 0.5 % steps). Each block's setting word holds a placeholder (fine steps) until bp19 writes `bp.VAR_BP` into it (owners.py CROSS) | none: no page, no hook, in place. `TW_TEMPO_FINE` (research, default 1; 0 = a no-op, refused here: the hook census would miss s15j's row). The panel's M16C is not touched |
| 16 | Colored Waveforms: `build_mysettings.py` | the one MY SETTINGS engine (`lib/xdjtools/ms_engine.py`): [WAVEFORM COLOR], [PLAYHEAD POSITION], [PHASE METER TYPE] under BACKGROUND COLOR | `RGB_MSCAVE`. The only writer of the popup's three pool words. A LINK player's stick is read / written when you browse it; an unusable peer is a silent no-op |
| 17 | Shortcut Screen: `build_shortcut.py` | the SHORTCUT screen, MATCHING, greying (`GREY_MK2`, `GREY_MK2_CATS`), PLAYHEAD tile (`SC_PH_PLACE`) | none: it finds and chains what is there. Its lookup goes in front of stage 1's color hook (ids 0x800.., compressed), its touch handler in front of Beat Jump's. Its quick settings use the Tweaks variables found by `make.sh` (`SC_TW_*`) |
| 17b | Tweaks: `build_srccol.py` | SOURCE BUTTONS: rekordbox / LINK / USB one row taller each, from the 30-row title bar's top (y 73) to the stock USB bottom (y 318), gaps kept; the 12 images 0x358..0x363 re-laid in place (one black row dropped, one plain row drawn twice), nav panel nodes 0 / 1 y, touch regions 5..7 | none: no page, no hook. After stage 17 (which relabels the rekordbox images); needs stage 15's title bar |
| 18 | Filter: `build_filter.py` | TRACK FILTER core, the FILTER key | none: it finds the lookup head, the touch handler, the key table init and the list screen's enter function and chains them. Its top bar art is cut from the stock images (checked) |
| 19 | Filter: `build_screen.py` | the TRACK FILTER screens (BPM KEY, MY TAG, info view) | `FILTER_RAM_END=0x09300000`. Last in the GUI chain: its panels go after the Shortcut Screen's (screens 6..8, display modes 25..27, UI modes 11..13), its lookup / touch / display-mode hooks in front of everything else. Unpack buffer SLOT 136 KB (`SPLIT_MAX` 0x28000) |
| wd19 | Tweaks: `build_wide.py` | wide detail waveform: 534 columns at screen x 99..632 (the 1-beat arrows' outer edges), CENTER at x 365..367, LEFT 133; PERFORM's half waveform the same; in both rasterizers the beat-grid line loops call the color packer once per line and the per-column grid window scan is one clipped backward scan (`gs_scan`), pixel for pixel the stock drawing | writes into s04 / s07 / s12 / s14 (declared in `owners.py`). Marker strips in RAM 0x09517000 (their memsets 0 bytes: no reader since s14's cue walk), the copies row-major (32-bit moves 4 a loop) and `gs_scan` in its cave 0x080ff000. Output `stages/wd19_wide.bin` |
| 19b | Key Shift: `build_keyshift.py` | KEY SHIFT, the GUI | its hooks go in front of the Filter's; its images in the Filter's SLOT, which it grows (`SLOT_EXT`); output `stages/ks19b_keyshift.bin` |
| bp19 | Tweaks: `build_bpm2.py` | BPM WITH TWO DECIMALS, switched by a tap on the info bar's BPM box (record byte 5 bit 5, default OFF = the stock bottom half; applied in the next frame): ON = the BPM to hundredths, the overview row 16 px left, SYNC / MASTER 8 px wider, the BPM box 16 px wider | `BP_LOCK=<frames>` (default 0): the tap ignored after a switch. Next free page; its lookup, info-bar pass, touch and record hooks head their chains; output `stages/bp19_bpm2.bin`; `bp.VAR_BP` in its syms is the setting word for later stages; it writes `bp.VAR_BP` into 15j's two setting words (`--tempo`, built before it) |
| 19c | Key Shift: `build_keyshift_dsp.py` | KEY SHIFT, the pitch shift (full / no8hc: on the 700's own DSP program): the master tempo path's stretcher runs at speed / r on the source resampled by r; its code in the DSP program's 0xFF gap, 7 sites (both block puller calls); MAIN sends the shift with the deck block writer's host-port writes | full writes `build/s19c_keyshift_dsp.bin` (no8hc: the final app). The dsp variants start from 19b and get the same pitch shift as stage 24 |
| 20 | DSP mod: `src/mk2core/transplant.py` | the XDJ-1000MK2 engine (route B): the MK2's DJcont code on the 700, own8 (own deck slot per hot cue), hot cue carry-over, the GATE CUE engine, quantized beat jump, CONTINUE | start from 19b. `MK2CORE_DSP=0x09300000` (pinned), `MK2CORE_HC4_SYMS` = stage 2's syms, `MK2CORE_BJR_SYMS`, `MK2CORE_QV` = stage 11's QUANTIZE BEAT VALUE word. dspcpu: `MK2CORE_FLAC=1 MK2CORE_ALAC=1` (the MK2's own FLAC / ALAC code, its heap the tail of the MP4 OS pool block). dsp: `MK2CORE_FWDWALK` / `MK2CORE_BACKWALK` forced to 0 (no CPU lossless) |
| 21 | DSP mod: `routeb.py` | route B: the 700's own 9-slot DSP program (port8) with the shared-memory layout translated | the DSP program is read once by the start-up uploader from 0x09300000 and cleared right after |
| 22 | DSP mod: `failsafe.py` | safety net: a DSP that does not start enters the emergency updater (USB recovery), not a dead player | |
| 23 | DSP mod: `cpudec/build_cpudec.py` | audio file front end inside the image, after the safety net | dsp / dspcpu: 24-bit WAV / AIFF as 16 bit (`CPUDEC_PASS_FLAC=1` in dspcpu: a FLAC file goes to the engine raw). The release build: `CPUDEC_LOSSLESS=1`, libFLAC on the SH-4 (FLAC + 24-bit PCM as 16-bit AIFF) |
| 24 | Key Shift: `build_keyshift_dsp.py` | the pitch shift on the route B DSP program, sent by the engine's deck block writer | the final app of dsp and the release build |
| 25 | DSP mod: `lldsp/build_lldsp.py` | FLAC / ALAC on the 700's own DSP: decoder hooks behind Key Shift's code and the module written to DSP SDRAM 0xc1f40000 during the start-up upload | dspcpu only. No DSP bootstrap / start-up / EMIF / SDRAM / PLL / MAR / cache change |
| 26 | Tweaks: `build_stacked.py --stock <stock app>` | PHASE METER STACKED: the other linked decks' waveforms stacked in the phase meter area; the third PHASE METER value (TYPE 1 / TYPE 2 / STACKED) | full (after 19c) and dspcpu (after 25) only. One C module in the zero gap 0x092f4000..0x092fc000 (`KS_LIMIT` up; full: the file is extended with zeros to 0x092fc000), hooks in front of the MAIN refresh in the Filter's screen-table copy, `TOUCH_LIT` (after Key Shift's touch) and the DbCli dispatcher word 0x08b7ab58. No DSP byte |

The real build options (the caller may set them; their values go into every MANIFEST as `knob` lines) are listed in
`src/check_env.py` (`KNOBS`), for example `VERSION_TEXT`, `VERSION_UTILITY`, `PERFORM_ROWS`, `MARKERS_*`, `LINK_C2`,
`MK2CORE_CARRY`. The toolchain paths `SH_TC` (SH compiler) and `C6X_TC` (C6x compiler) are also read there: unset,
the build uses `tools/toolchain/sh-elf/bin` / `tools/toolchain/tic6x-elf/bin` of this source, else `sh-elf-gcc` /
`tic6x-elf-gcc` on `PATH` (`tools/toolchain/README.md`); use a
Python with Pillow and capstone (`PY=...`).

## Where things are

* **Image areas.** A stage's own area is what it appends past its input's end plus what it claims in its syms (the model
  is described at the top of `src/owners.py` and checked by `src/check_owners.py`); the exact addresses of a build are
  in `build/stages/*.syms.json`. Stage 2's data and the Beat Jump stages come first
  (from 0x091bd800), then the Colored Waveforms far caves (`RGB_BAND3`, `RGB_FCAVE`), the Tweaks pages, the Shortcut
  Screen, the Filter core and screens, Key Shift. A stage that adds a page moves every later stage up one page.
* **Low caves in the stock image** (0xFF runs between 0x080f4000 and 0x08100000): Beat Jump code, the 1-beat arrows
  (first fit between the other caves), phase meter, hot cue color, 8 hot cues code, and the Colored Waveforms'
  detail / toggle / overview / PERFORM / LINK caves. The detail cave keeps only entry, finish, config and refresh
  (0x080fc000..0x080fc300 with its reserve), the WAVEFORM COLOR toggle 0x080fc300..0x080fc470, the overview
  0x080fd002..0x080fe000, the PERFORM cave 0x080fe000..0x080fe200 (with its reserve), the LINK cave
  0x080fe200..0x080fe900, the CC / CC7 state blocks 0x080fff00..0x080fff80. `check_combined.py` [9] fails when a
  Beat Jump arrows cave run or allocation overlaps a color area.
* **Main title bar and panels** (font stage): the main title bar's 688 x 30 slot, the list header bar's slot (ids
  0x328 / 0x3e1..0x3f2, list panel node 67), the right-hand panel's 360 x 246 slot (0x3c2, node 31) and the Filter's
  funnel bar are written at run time inside the stock main bars' pixel memory (0x084b7870..0x08509290), which nothing
  reads once column 2 of the bar-image table names the ids 0x980..0x989. The bytes in the image stay the stock bars.
* **Compressed images.** The images of the 8 hot cues, Beat Jump, BEAT JUMP page 2 and the Shortcut Screen are stored
  LZ / delta-compressed and unpacked by the image lookup into one buffer per project. The 2D engine reads by DMA and the
  cache is copy-back, so every unpack ends with `ocbp` + `synco`.
* **Settings record.** The 8-byte flash settings record and its bit owners: `docs/SETTINGS_RECORD.md`; checked by
  `src/check_settings.py`.
* **Route B memory.** Code lies in the 700's dead DSP program area, RAM in its dead DJcont core area. The DSP program
  is pinned at 0x09300000 (staging only: read once by the start-up uploader, cleared right after by `dsp_up`, the
  failsafe's target). After boot the run from the image end to 0x09300000 is free RAM for zero-initialised buffers. File
  bytes for a stage after stage 20 only fit in the zero run below the program (make.sh checks that at least 0x200 bytes
  are left for stage 24).

## RAM above the image

The RAM map is generated, not written by hand: `src/ram_map.py <variant>` builds it from the stage syms, make.sh's RAM
settings and route B's symbols, checks it (runtime regions pairwise disjoint, above the image proper and below BSS
0x09600000; the dsp variants' DSP program boot-only and below the color clones; every RAM number in any stage's syms
inside a region, else "classify") and writes the table to `build/RAM_MAP_full.md`, `build/dspcpu/RAM_MAP_dspcpu.md`
(and the same for the other variants) on every build. `--readme` (make.sh passes it) fails when the tables below
differ from the generated ones; paste the generated table here when a stage changes. The MANIFEST gets the line
`t41 RESULT ram_map ...`. The two tables as generated:

**full**
Generated by `src/ram_map.py full --markdown` from the stage syms of the last build. Image proper ends at 0x92f1044; BSS starts at 0x9600000.

| from | to | size | owner | kind | what |
|---|---|---|---|---|---|
| `0x08000000` | `0x092f1044` | 19,861,572 | stages | image | the app image proper (stage areas: check_owners.py) |
| `0x092f4000` | `0x092fc000` | 32,768 | s26 | runtime | PHASE METER STACKED module: code + state + reserve (T6-12, loaded with the image; KS_LIMIT .. FILTER_RAM_END) |
| `0x09300000` | `0x093c0000` | 786,432 | s09 | runtime | LINK detail + RGB overview buffer (PWV5 or PWV7 + PWV4 caps) - the detail part C1 layout / C2 fallback; PWV4 in both |
| `0x093c0000` | `0x09400000` | 262,144 | s01 | runtime | HOT CUE color clones (HOTCUE_CLONE_BASE..END) |
| `0x09400000` | `0x09420000` | 131,072 | s06 | runtime | overview scratch + staging (STAGE 0x9410000 + 7200) |
| `0x09420000` | `0x094fe000` | 909,312 | s04 | runtime | RGB PWV5 copy (BUF5 + ROOM5) - C1 layout / C2 fallback |
| `0x094fe000` | `0x094fe058` | 88 | s09 | runtime | LINK fetch locals SCR / SCR2 |
| `0x094ff000` | `0x094ff088` | 136 | s09 | runtime | tag list MYLIST / MYGEN / MYOWNER |
| `0x094ff088` | `0x094ff0b8` | 48 | s09 | runtime | C2_STATE: c2_init's state ('C2OK' / 'C1'+reason), block, -, guard hits |
| `0x094ff100` | `0x094ff1b0` | 176 | s08 | dead | .2EX self-loader words (dead stage, reserved) |
| `0x09500000` | `0x0950ddf0` | 56,816 | s03c | runtime | Beat Jump arrows unpack slot |
| `0x09510000` | `0x095142a0` | 17,056 | s03b | runtime | BEAT JUMP page 2 unpack slot |
| `0x09514300` | `0x09516ee0` | 11,232 | s03c | runtime | right CUE/LOOP CALL arrow + connector line (LN_SLOT) |
| `0x09517000` | `0x0951aed0` | 16,080 | wd19 | runtime | wide detail: marker strips A / B / P (3 x 5 rows x 0x430, T6-11) |
| `0x09520000` | `0x09520e10` | 3,600 | s06 | runtime | overview table (600 x 6) |
| `0x09521000` | `0x09521708` | 1,800 | s06 | runtime | 3Band overview table (600 x 3) |
| `0x09522000` | `0x0952a700` | 34,560 | s10 | runtime | phase meter canvases (4 x 216 x 20) |
| `0x0952b000` | `0x0952b010` | 16 | s10 | runtime | phase meter state PMS |
| `0x0952c000` | `0x0952ca00` | 2,560 | s14 | runtime | MK2 markers: lower overview row box images (8 x 16 x 10 RGB565) |
| `0x0952ca00` | `0x0952d400` | 2,560 | s14 | runtime | MK2 markers: upper overview row box images (8 x 16 x 10 RGB565, T5-12j) |
| `0x0952d400` | `0x0952dd80` | 2,432 | s14 | runtime | MK2 markers: MK2 memory cue / cue point images (painted once, T5-12j) |
| `0x09540000` | `0x095fc000` | 770,048 | s04 | runtime | RGB PWV7 copy (BUF7 + ROOM7) - C1 layout / C2 fallback |
| `0x095fc000` | `0x09600000` | 16,384 | s09 | runtime | LINK 3Band overview slot (PWV6 cap) |
| `0x0a4fbae4` | `0x0a4fbb08` | 36 | s09 | pool | edbmalloc pool object: c2_init takes ONE 0x420000 block from its arena at boot (C2: detail slot + PWV5 / PWV7 renderer copies), the address in C2_STATE+4; C1 rows above = the fallback |
Free gaps (runtime): `0x92f1044..0x92f4000` (12,220 B), `0x92fc000..0x9300000` (16,384 B), `0x94fe058..0x94ff000` (4,008 B), `0x94ff0b8..0x94ff100` (72 B), `0x94ff1b0..0x9500000` (3,664 B), `0x950ddf0..0x9510000` (8,720 B), `0x95142a0..0x9514300` (96 B), `0x9516ee0..0x9517000` (288 B), `0x951aed0..0x9520000` (20,784 B), `0x9520e10..0x9521000` (496 B), `0x9521708..0x9522000` (2,296 B), `0x952a700..0x952b000` (2,304 B), `0x952b010..0x952c000` (4,080 B), `0x952dd80..0x9540000` (74,368 B)


**dspcpu**
Generated by `src/ram_map.py dspcpu --markdown` from the stage syms of the last build. Image proper ends at 0x92f1044; BSS starts at 0x9600000.

| from | to | size | owner | kind | what |
|---|---|---|---|---|---|
| `0x08000000` | `0x092f1044` | 19,861,572 | stages | image | the app image proper (stage areas: check_owners.py) |
| `0x08be8d70` | `0x08c1c640` | 211,152 | s20 | dead-ram | route B RAM block (MK2 context, own8, greg, carry) |
| `0x08c061f4` | `0x08c062cc` | 216 | s20 | dead-ram | slot9 T9: the 9-slot renew table (MK2 0x0c7a4614) |
| `0x08c062cc` | `0x08c062e4` | 24 | s20 | dead-ram | slot9 T9 pad: reserved zero (the copied walk reads 10 entries) |
| `0x08c1b8d0` | `0x08c1b8d4` | 4 | s20 | pool | OS fixed memory pool block (acre_mpf / get_mpf at boot, 0x70010 B: MP4 area 0x10010 + grid buffer 1 + MK2 FLAC heap 0x4bfd0 at +0x24040); its address in this word |
| `0x08c1be10` | `0x08c1bf38` | 296 | s20 | dead-ram | slot9 RN9: vars, work area, staging T9 (rn9_w1..5) |
| `0x08c1bf40` | `0x08c1bfd0` | 144 | s20 | dead-ram | list8 G: the GUI current-loop record + 8-entry deck-slot list (MK2 0x0e31f4ac packing) |
| `0x08c1bfd0` | `0x08c1c130` | 352 | s20 | dead-ram | list8 F: the packed frame copy (current record, list, memory cue list, hot cue list) |
| `0x08c1c130` | `0x08c1c140` | 16 | s20 | dead-ram | ptn5: PNDR bit-5 dummy byte (MK2 TxDsp servicer, fw.PTN5_POOLS; the pin stays stock LOW) |
| `0x08c1c140` | `0x08c1c170` | 48 | s20 | dead-ram | MK2 FLAC statics 0xd739030..0xd739060 (PRIVATE_FLAC) |
| `0x08c1c180` | `0x08c1c1c0` | 64 | s20 | dead-ram | MK2 FLAC statics 0xed962c0..0xed96300 (PRIVATE_FLAC) |
| `0x08c1c1d0` | `0x08c1c620` | 1,104 | s20 | dead-ram | MK2 FLAC statics 0xcfcb8f0..0xcfcbd40 (PRIVATE_FLAC) |
| `0x08c1c630` | `0x08c1c640` | 16 | s20 | dead-ram | MK2 FLAC heap words {break, end} (flac_sbrk) |
| `0x092f4000` | `0x092fc000` | 32,768 | s26 | runtime | PHASE METER STACKED module: code + state + reserve (T6-12, loaded with the image; KS_LIMIT .. below the DSP program) |
| `0x09300000` | `0x0936cc30` | 445,488 | s20/s21 | boot-only | DSP program for the start-up upload (port8) |
| `0x09300000` | `0x093c0000` | 786,432 | s09 | runtime | LINK detail + RGB overview buffer (PWV5 or PWV7 + PWV4 caps) - the detail part C1 layout / C2 fallback; PWV4 in both |
| `0x0936cc30` | `0x0937bbec` | 61,372 | s25 | boot-only | DSP lossless module (61312 B -> DSP SDRAM 0xc1f40000) + ll_up, written during the start-up upload |
| `0x093c0000` | `0x09400000` | 262,144 | s01 | runtime | HOT CUE color clones (HOTCUE_CLONE_BASE..END) |
| `0x09400000` | `0x09420000` | 131,072 | s06 | runtime | overview scratch + staging (STAGE 0x9410000 + 7200) |
| `0x09420000` | `0x094fe000` | 909,312 | s04 | runtime | RGB PWV5 copy (BUF5 + ROOM5) - C1 layout / C2 fallback |
| `0x094fe000` | `0x094fe058` | 88 | s09 | runtime | LINK fetch locals SCR / SCR2 |
| `0x094ff000` | `0x094ff088` | 136 | s09 | runtime | tag list MYLIST / MYGEN / MYOWNER |
| `0x094ff088` | `0x094ff0b8` | 48 | s09 | runtime | C2_STATE: c2_init's state ('C2OK' / 'C1'+reason), block, -, guard hits |
| `0x094ff100` | `0x094ff1b0` | 176 | s08 | dead | .2EX self-loader words (dead stage, reserved) |
| `0x09500000` | `0x0950ddf0` | 56,816 | s03c | runtime | Beat Jump arrows unpack slot |
| `0x09510000` | `0x095142a0` | 17,056 | s03b | runtime | BEAT JUMP page 2 unpack slot |
| `0x09514300` | `0x09516ee0` | 11,232 | s03c | runtime | right CUE/LOOP CALL arrow + connector line (LN_SLOT) |
| `0x09517000` | `0x0951aed0` | 16,080 | wd19 | runtime | wide detail: marker strips A / B / P (3 x 5 rows x 0x430, T6-11) |
| `0x09520000` | `0x09520e10` | 3,600 | s06 | runtime | overview table (600 x 6) |
| `0x09521000` | `0x09521708` | 1,800 | s06 | runtime | 3Band overview table (600 x 3) |
| `0x09522000` | `0x0952a700` | 34,560 | s10 | runtime | phase meter canvases (4 x 216 x 20) |
| `0x0952b000` | `0x0952b010` | 16 | s10 | runtime | phase meter state PMS |
| `0x0952c000` | `0x0952ca00` | 2,560 | s14 | runtime | MK2 markers: lower overview row box images (8 x 16 x 10 RGB565) |
| `0x0952ca00` | `0x0952d400` | 2,560 | s14 | runtime | MK2 markers: upper overview row box images (8 x 16 x 10 RGB565, T5-12j) |
| `0x0952d400` | `0x0952dd80` | 2,432 | s14 | runtime | MK2 markers: MK2 memory cue / cue point images (painted once, T5-12j) |
| `0x09530000` | `0x09539ce0` | 40,160 | s20 | runtime | own8 P8 record cache NEWREC (20 x 0x7d8) |
| `0x09540000` | `0x095fc000` | 770,048 | s04 | runtime | RGB PWV7 copy (BUF7 + ROOM7) - C1 layout / C2 fallback |
| `0x095fc000` | `0x09600000` | 16,384 | s09 | runtime | LINK 3Band overview slot (PWV6 cap) |
| `0x0a4fbae4` | `0x0a4fbb08` | 36 | s09 | pool | edbmalloc pool object: c2_init takes ONE 0x420000 block from its arena at boot (C2: detail slot + PWV5 / PWV7 renderer copies), the address in C2_STATE+4; C1 rows above = the fallback |
Free gaps (runtime): `0x92f1044..0x92f4000` (12,220 B), `0x92fc000..0x9300000` (16,384 B), `0x94fe058..0x94ff000` (4,008 B), `0x94ff0b8..0x94ff100` (72 B), `0x94ff1b0..0x9500000` (3,664 B), `0x950ddf0..0x9510000` (8,720 B), `0x95142a0..0x9514300` (96 B), `0x9516ee0..0x9517000` (288 B), `0x951aed0..0x9520000` (20,784 B), `0x9520e10..0x9521000` (496 B), `0x9521708..0x9522000` (2,296 B), `0x952a700..0x952b000` (2,304 B), `0x952b010..0x952c000` (4,080 B), `0x952dd80..0x9530000` (8,832 B), `0x9539ce0..0x9540000` (25,376 B)

## Checks (all in make.sh)

Every build runs these. A failed check stops the build before the UPD is packed.

* **Environment** (`src/check_env.py refuse`, before anything is built). It is the one list of every environment
  variable the projects' build and verify scripts read: test-only switches, research options at a non-default value and
  the variables `make.sh` sets itself per stage are refused when they come from the shell; a variable that is in no list
  fails the build until it is classified. `check_env.py knobs` writes the real options into the MANIFEST.
* **Shared tools.** `../lib/bin/build.sh` builds the tools from source; `../lib/tests/run.sh --fast` checks the shared
  tools in `../lib/xdjtools` (assembler, interpreter, image compressor, packers) against their former copies.
* **Build-wide checks** on every variant's whole stage list (`src/owners.py` `ENFORCE`: full, dspcpu and the release
  build fail the build, no8hc and dsp print their result until they are built from current sources and their snapshot is
  reviewed). Reports are in `<out>/t41_*.txt`, RESULT lines in the MANIFEST.
  * `src/check_owners.py <variant>`: stage ownership. Every byte a stage changes lies in its own area (past its input's
    end, or claimed from its own syms), in stock 0xFF cave space nobody owns, at a declared stock site
    (`src/owners_sites.json`, field granularity), in one of its RULES, in a CHAIN word that lists it (ordered writer
    lists), in a stage-20 CLASS word whose value meets its exact predicate, or is a declared CROSS write (each with its
    reason). Claims may not cover another stage's bytes; only stage 21 may shorten the image; inherited syms keys keep
    their values.
  * `src/ram_map.py <variant>`: the RAM map above and its checks; `--readme` also compares the tables in this file.
  * `src/hook_census.py <variant>`: every stock function the stages patch (code, pool words), its callers and the tasks
    that reach it, against the reviewed table in `owners_sites.json`. A hook that is reachable from the LINK DB server
    code (0x08ba4a24..0x08be38d0), from DSListen / DBComm / DBMC / DBSMain / DBSA_Task / NFSD / MNTD / PMAP, or from no
    task at all needs a written justification in `owners.SERVER_OK`; an `owners.OPEN` row fails.
  * dsp variants: `reloc_scan.py` (DSP-mod project, also inside `verify_own8`) on the final app: the P8 record cache
    relocation (every literal into / around the old cache, tracked to the field it reaches) and the MK2 relocation
    residue (no unrelocated MK2 code address in the copied core; the dead MK2 runs are MK2 byte for byte with their
    guard and no referrer). dspcpu and the release build also run `src/test_owners.py`: planted mutants, each must fail.
  * The color verifiers get `--syms` (s04 / s06 / s09): their hard-coded RAM / cave constants must equal the syms.
* **`src/check_combined.py`** (full variant, stage outputs): what no single project's test can see.
  * [1] Stage overlaps: a byte rewritten by a later stage must be a declared chain word (a pool word or literal the
    later stage re-hooks, keeping the earlier hook as its continuation).
  * [2] The layout: image end below the moved LINK buffer, the color clones in their RAM block, the RGB far caves after
    the image, no code or data of one stage inside another stage's block.
  * [3] The real image lookup for all ids through the whole chain (Filter screens, Filter core, Shortcut Screen, color
    hook, BEAT JUMP page, Beat Jump, 8 hot cues, stock): the 1019 stock ids return the stock images (except the
    relabelled rekordbox button, the source buttons one row taller and the narrowed top bar), every project's ids
    return that project's images, the rekordbox logo pictures are the white ones, any other id returns 0.
  * [4] The touch chain (Filter screens, FILTER key, Shortcut Screen, arrows, BEAT JUMP page, wrappers). [5] The PERFORM
    refresh chain: node visibility in both modes, page 2's pad images, the page button.
  * [6] MY SETTINGS rows (the real chained hooks), [6b] the one MY SETTINGS engine. [7] UTILITY rows and their order.
    [8] SHORTCUT quick settings and PLAYHEAD drive the Tweaks stages' own variables. [9] The color stages' reserves
    against the Beat Jump arrows' cave runs. [10] MONO WAVEFORM COLOR.
* **The projects' own interpreter tests**, run on the final app or the stage output:
  * 8 hot cues: `verify_ov` (`--hc4-overview=0`), `verify_padstate`, `verify_delete`, `verify_ident`, `verify_unpack`.
  * Beat Jump: `verify_range` (stages 3 / 3b), `verify_arrows` (stages 3b / 3c).
  * Colored Waveforms: `verify_rgb` (with mutants), `verify_band3`, `verify_overview`, `verify_overview_band3`,
    `verify_toggle`, `verify_link`, `verify_anlzfix`, `verify_c2init`, `verify_linkset`, `verify_mysettings`,
    `verify_mode_byte`, `verify_blue`. The same again with the LINK track settings (`RGB_VERIFY_TRK=1`).
  * Tweaks: `verify_hotcue`, `verify_phasemeter`, `verify_qbv`, `verify_wcp`, `verify_brake`, `verify_markers`,
    `verify_font`, `verify_needle`, `verify_instd`, `verify_fps`, `verify_rows`, `verify_version`, `verify_logo`,
    `verify_srccol`, `verify_mono`, `verify_gate`, `verify_tempo`, `verify_dup`, `verify_wide`, `verify_stacked`.
  * Shortcut Screen: `verify_panel`, `verify_mode`, `verify_touch`, `verify_catmask`, `verify_ctx`, `verify_matching`.
  * Filter: `verify_tap`, `verify_info`, `verify_touch`, `verify_strips`. Key Shift: `verify_keyshift`,
    `verify_keyshift_dsp`.
  * DSP mod (dsp variants): `verify_transplant`, `verify_pre8`, `verify_own8`, `verify_slot9`, `verify_list8`,
    `verify_routeb`, `verify_failsafe`, `verify_cpudec`, `verify_lldsp` (dspcpu).
  Some get a stacking option: `verify_toggle` gets `RGB_UTILITY_SHARED` (the UTILITY menu is not stock here),
  `verify_hotcue` gets the stage 3..5 addresses, the first free image id and `TW_BJR_VAR` (stage 3b writes settings byte
  7 bit 7), `verify_wcp` takes the stage's input as its reference (the RGB hooks sit in the same rasterizers).
* **Settings record** (`src/check_settings.py`, see `docs/SETTINGS_RECORD.md`): one ownership table for every bit,
  every chained pack / unpack hook, the stock boot loader run on the record, and a random round trip through the whole
  chain on the SH-4 interpreter.
* **Never-brick checks** (dsp variants and full / no8hc): `brick_guard.py` (DSP-mod project) on the final app, last
  before the pack: SH-4 start-up, uploader, blob pointers, the DSP bootstrap and board constants, no MK2-only DSP
  block. full and no8hc run it with `--in-place` (the stock start-up uploads their DSP program with no safety net, and
  Key Shift 19c changes its DDR part).
* **Pack and verify.** `pack_upd.py` packs the main-only UPD; `verify_upd.py` checks it against Pioneer's file and the
  final app (flash ceiling 0x7E0000, free bytes reported). After the build
  `src/check_upds.py` checks every flashable UPD in the mod build trees: main-only (no PANL section) and the LINK
  serving fopen helper FUN_08c544a4 stock.

## Known limits

* full and no8hc run on the stock DSP: only the last 3 pressed hot cues jump instantly, the others take the DSP
  pre-roll (about 100 ms). The dsp variants pre-roll all 8.
* The release build (root `build.sh`) decodes FLAC on the main CPU: 16 / 24 bit FLAC and 24-bit PCM play as 16 bit, ALAC
  is refused (E-8305). `dspcpu` decodes FLAC and ALAC on the DSP. `dsp` has neither.
* GATE CUE works on the dsp variants only.
* The open items of each project are in that project's README.
