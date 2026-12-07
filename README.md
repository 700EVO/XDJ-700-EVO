# XDJ-700 2.0 EVO Firmware 1.0.1

**[Open the firmware builder](https://700evo.github.io/XDJ-700-EVO/)** · **[Support this project on Ko-fi](https://ko-fi.com/700evo)**

XDJ-700 2.0 EVO is a custom firmware for the Pioneer DJ XDJ-700. It keeps the player's core functionality
and adds many features of its bigger brothers, plus a few extras. Everything stays compatible with other
players over PRO DJ LINK and with rekordbox.

No Pioneer DJ firmware is included in this repository, and the built firmware file is not published either: you
build it yourself from your own copies of the official updates (see [Download & installation](#download--installation)).
The player's start-up screen reads "Ver 2.0 EVO".

![Main screen: 3-band waveform, 1 beat jump arrows, hot cue letters A-H, key in the title bar](docs/screenshots/04_main_screen_loaded.png)

## Features

### Beat Jump
- Single-beat jump arrows on the main playback screen.
- BEAT JUMP pads in the PERFORM screen, on two pages: 1, 2 and 4 beats, or 8, 16 and 32 beats.

### Waveform colours: MONO, RGB and 3Band
- The three waveform colour modes of the XDJ-1000MK2 and the CDJ-3000.
- The stock BLUE waveform becomes MONO, with a choice of colours.
- Pick a fixed colour from the list, or follow the background colour of the USB stick.
- The setting loads correctly from a rekordbox USB stick (DEVSETTING.DAT), over LINK and so on.

### Key Shift
- Shift the key up or down in semitones from the PERFORM screen.
- Works independently of MASTER TEMPO.
- The title bar of the main playback screen shows the current key, including the shift.
- Hold the MASTER TEMPO button to open the Key Shift view directly.

### 8 instant hot cues
- Hot cues A to H on 2 banks of 4 pads (A-D and E-H), with the XDJ-1000MK2 workflow: one combined DELETE/CALL
  button (long press to delete).
- Gated hot cues (GATE CUE).
- A full port of the XDJ-1000MK2's playback engine, including its 8 hot cue system.
- Hot cue colours and XDJ-1000MK2-style hot cue flags on the overview waveform.
- The DSP memory has been reworked so all 8 hot cues are truly preloaded, for instant jumps.

### TRACK FILTER
- The TRACK FILTER edit screen and the MY TAG screen, fully ported.
- A new FILTER button in the top menu bar: short press to switch the filter on or off, long press to edit it.

### SHORTCUT screen
Long press the rekordbox source button to open it. It holds:
- PHASE METER type (TYPE 1 / TYPE 2)
- HOT CUE AUTO LOAD
- QUANTIZE beat value
- MY SETTINGS load
- Waveform colour
- Playhead position

### FLAC playback
- FLAC files are decoded by the main CPU and fed to the DSP as a regular 16-bit AIFF stream.
- This puts some extra load on the main CPU, which can cause small drops in the screen's frame rate. Audio has the
  highest priority and is not affected.
- ALAC is not supported.

### Tweaks
- PHASE METER: 2 types.
- QUANTIZE beat value: 1/8, 1/4, 1/2 or 1 beat.
- Waveform playhead position: LEFT or CENTER.
- Adjustable vinyl brake length.
- The XDJ-1000MK2's anti-aliased font throughout the system.
- Needle countdown on the overview waveform.
- Instant doubles: long press SYNC.
- Screen refresh rate raised to 30 fps.
- A new MATCHING browse category: shows the tracks you matched manually in rekordbox.

| | |
|---|---|
| ![MONO waveform](docs/screenshots/06_waveform_mono_blue_mk2.png) | ![RGB waveform](docs/screenshots/07_waveform_rgb.png) |
| ![8 hot cues](docs/screenshots/12_perform_hot_cues_A-D.png) | ![Key Shift](docs/screenshots/17_key_shift.png) |
| ![SHORTCUT screen](docs/screenshots/11_shortcut_screen.png) | ![TRACK FILTER](docs/screenshots/27_track_filter_bpm_key.png) |

All 32 screenshots with captions: [`docs/screenshots/`](docs/screenshots/README.md).

## Changes

- **1.0.1** (2026-12-07): PHASE METER TYPE 2: the master row's bar spacing now follows the master's tempo
  (its BPM x pitch, as on the XDJ-1000MK2). Before, a pitched master's red bar ticks ran apart from your own
  towards the edges of the meter.
- **1.0.0** (2026-12-07): first release.

## On the roadmap
- Stacked waveforms: a third option next to the two PHASE METER types.
- FLAC and ALAC decoding on the DSP.
- exFAT support.
- Multiple TAG LISTs.
- An extended grid edit mode: change the BPM and more, and save it to the USB stick?
- Memory cue comments?
- Hot cue comments?
- A GUI revamp (kept optional in the builds).

## Support

If you like what you see and if you want to support further development of this firmware, consider buying me a coffee
(or some tokens): https://ko-fi.com/700evo

## Download & installation

### 1. Build the firmware file in your browser
1. Open the builder: **https://700evo.github.io/XDJ-700-EVO/**
   (or download `xdj700_2.0_evo_firmware_builder.html` from the
   [latest release](https://github.com/700EVO/XDJ-700-EVO/releases/latest) and open it from your computer).
2. Pick your own copies of the two official Pioneer DJ updates: the `.zip` files as downloaded, or the `.UPD` files
   inside them (the page unpacks the zips itself):

   | file | firmware | sha256 |
   |---|---|---|
   | `XDJ700.UPD` | XDJ-700 1.15 | `73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c` |
   | `XDJ1KMK2.UPD` | XDJ-1000MK2 1.45 | `6fd2a5002b297b86fb8a5931d3debf1b607ff6abaf9d49cd737d3a530002dbcd` |

3. Press Build. The page runs entirely in your browser: the files you pick are never uploaded, and it works offline. It offers `XDJ700M.UPD` only when the result has
   the expected checksum, sha256 `6262bcf1d3729a88c6d1c9413d83a1fa2ea79fc9bb526e305ccd37aab75caa58`.

You can also build the same file from this source (see [Building from source](#building-from-source)).

### 2. Install it on the player
1. Copy `XDJ700M.UPD` to the root of a FAT32 USB stick, keeping that name.
2. With the player off, hold IN, RELOOP/EXIT and USB STOP together and switch the player on. If the stick is not in
   yet, the player asks for it: insert it then. With the stick already inserted, the update starts straight away.
3. Wait until the update finishes and the player restarts.

Why the forced update: the file carries the same version number as the official 1.15, so a normal update would skip
it. Going back to stock works the same way with Pioneer's own 1.15 file (`XDJ700.UPD`).

The file holds the MAIN section only: it never writes the panel (M16C) controller.

## Building from source

This folder builds ONE firmware file, `XDJ700M.UPD` (main CPU only), byte-identical for everyone.

### Inputs (put them in `firmware/`)
| file | firmware | sha256 |
|---|---|---|
| `firmware/XDJ700.UPD` | XDJ-700 1.15 | `73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c` |
| `firmware/XDJ1KMK2.UPD` | XDJ-1000MK2 1.45 | `6fd2a5002b297b86fb8a5931d3debf1b607ff6abaf9d49cd737d3a530002dbcd` |

`tools/extract.py` checks both hashes and the decoded MAIN apps (`1875381b56d065a2b0a97a63b64ead5ce71397c521b7a62713c5bb4a0e055939`
and `46aaaed98179157c523cd2797ecd3223862387a8baec21c9d4dffba87a1237df`) and refuses anything else.
(`XDJ_FW_DIR` may point to another folder holding the two files.)

### Tools
- macOS or Linux with `zsh`, a C compiler (`cc`).
- Python 3 with Pillow and capstone (`PY=/path/to/python`, default `python3`).
- SH cross toolchain `sh-elf-gcc` / binutils (`SH_TC`, default `~/Development/sh2a-toolchain/bin`).
- TI C6x toolchain (`C6X_TC`, default `~/Development/c6x-toolchain/bin`).
- `lib/bin/build.sh` (run by `build.sh`) compiles the two build helpers: `lzss_enc` from `lzss_enc.c` and `c6xdis_raw`
  from `c6xdis_raw.c` + the cdj-nxs2 emulator's C66x decoder shipped in `lib/third_party/cdj-nxs2-c6x/`.

### Build
```
PY=/path/to/python3-with-pillow-and-capstone zsh build.sh
```
`build.sh` runs `tools/extract.py`, the three standalone builds that Combined's checks compare against
(8 hot cues, Beat Jump, Filter), then the release build in `XDJ700 Combined/`, copies the result to `out/` and
compares its hashes with `EXPECTED.sha256`. A whole build takes about two hours (all stages, then every check).
The result:

- `out/XDJ700M.UPD`
  sha256 `6262bcf1d3729a88c6d1c9413d83a1fa2ea79fc9bb526e305ccd37aab75caa58`
- the app inside it: `out/xdj700_app.bin`
  sha256 `d62e15c5ce55b9f2908ca6df28d36d2f7a88283fdd0e1273fb077dfb58b93d9d`

If your hashes differ, do not install the file.

### Layout
- `tools/` - `extract.py` (UPD -> MAIN apps), `lzss.py`, `parse_upd.py`
- `Firmware Mods/XDJ-700/` - one folder per mod project, `lib/` (shared assembler, interpreter, packers), and
  `XDJ700 Combined/` (the build that chains them: `make.sh`, checks in `src/`)
- `XDJ700 DSP mod .../tools/cg/cg*.recipe.gz` - static call-graph recipes (function bounds, callees, literal sites);
  literal values are read from your extracted firmware, the build never needs Ghidra
- the `gh-pages` branch - the web builder as `index.html`, served at https://700evo.github.io/XDJ-700-EVO/
- `web/` - the offline one-page builder `xdj700_2.0_evo_firmware_builder.html`: open it in a browser, pick the two official updates,
  press Build; it checks every hash and offers `XDJ700M.UPD` only when it is byte-identical to the build above. It holds
  the mod's own bytes plus references into your own firmware files (no Pioneer bytes). Remake it after `build.sh` with
  `web/make_web.sh` (make_payload.py, find_streams.js, make_html.py; test_jsc.js runs the same core in JavaScriptCore).
  `unzip.js` takes the `.UPD` out of an official `.zip` (`test_unzip.js` tests it in JavaScriptCore);
  `feat/*.webp` are the page's feature cutouts, cut from `docs/screenshots/` by `make_feat.py` (needs Pillow; rerun only
  when a screenshot changes)
- `docs/screenshots/` - the feature screenshots (emulator, 800 x 480) and their captions
- `THIRD_PARTY/` - the third-party licences and credits (libFLAC, Ruby, cdj-nxs2 C66x decoder, binutils tables)

## Licence
`LICENSE` - GNU General Public License v3; the author's own code is GPL-3.0-or-later. Third-party parts keep their
own licences (`THIRD_PARTY/README.md`: libFLAC BSD-3-Clause, Ruby's 3BAND art, the cdj-nxs2 C66x decoder
GPL-2.0-or-later with GNU binutils tables GPL-3.0-or-later).
