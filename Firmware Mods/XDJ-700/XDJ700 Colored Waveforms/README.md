# XDJ700 Colored Waveforms

Color waveforms for the Pioneer XDJ-700 (firmware v1.15), copied from the XDJ-1000MK2 (1.45) and the CDJ-3000. The
update is built from the stock v1.15 main application. It touches the main application only (no panel section).

## What it does on the player

The 700 draws blue waveforms. This mod adds a WAVEFORM COLOR setting with three options:

| Option | Stick value (DEVSETTING byte 10) | Detail and PERFORM waveform | Overview |
|---|---|---|---|
| MONO | 1 | stock mono data, drawn with the MK2's blue look | rekordbox color overview (PWV4) in the MK2's blue |
| RGB | 3 | rekordbox RGB waveform (PWV5) | rekordbox RGB overview (PWV4) |
| 3BAND | 4 | low / mid / high band waveform (PWV7) | stacked band overview (PWV6) |

* The setting is in BROWSE > MENU > MY SETTINGS > WAVEFORM COLOR. It is saved to `DEVSETTING.DAT` on the stick, the same
  way the MK2 does it. It follows a rekordbox export on the stick. A pick shows when the menu closes.
* The main detail waveform (also the KEY SHIFT view), the PERFORM waveform and the overview are patched. Each view falls
  back on its own data: 3BAND, then RGB, then the stock blue.
* The color data comes from the track's analysis files on the stick. On a LINK, the deck draws each track with the
  color and playhead settings of the player that serves it. The 3-band tags live in the `.2EX` file. The 700 cannot read
  that file itself, so the update fetches the tags from the dbserver of the source (own USB or LINK player) with the
  `0x2c04` request.
* The browse menu follows the browsed device: browsing a LINK player's stick reads and writes that stick's settings.

## Build

Run `./make.sh` (zsh). It needs the stock files in the repository root: `firmware/XDJ700.UPD`, the extracted XDJ-700 app
and the extracted XDJ-1000MK2 app (the overview converter is transplanted from it). `PY=...` selects the Python
interpreter. Output in `build/`:

* `XDJ700M.UPD` is the update, `xdj700_app_rgb.bin` the patched application. `make.sh` prints their sha256.

The build is seven stages, each reads the previous stage's image:

| Stage | Script | What it does |
|---|---|---|
| 1 | `src/build_rgb.py` | detail RGB cave, the 3-band cave `band3` in a far page, the blue column `blue_fast`, the shared RGB body, tag checks (`tagok`, `findtag`, `reqstale`) |
| 2 | `src/build_toggle.py` | WAVEFORM COLOR getter / setter (the setter calls the stock `FUN_08cfac26`), the two clamp fixes that let value 4 through, settings-record hooks |
| 3 | `src/build_overview.py` | overview: RGB (transplanted MK2 PWV4 converter), the MK2 blue look, stacked 3-band |
| 4 | `src/build_perform.py` | PERFORM waveform: entry, finish and config; the drawing is stage 1's shared body and `blue_fast` |
| 5 | `src/build_2ex.py` | reserves a dead 4 KB page (the old `.2EX` self-loader is not installed) |
| 6 | `src/build_link.py` | color fetch from the dbserver, LINK track settings, ANLZ tag cache fix, the C1 / C2 memory layouts (`src/linklayout.py`) |
| 7 | `src/build_mysettings.py` | the MY SETTINGS rows, through the shared engine `../lib/xdjtools/ms_engine.py` |

After the stages `make.sh` runs the verifiers, then packs and checks the update (`tools/pack_upd.py`, `src/verify_upd.py`).
The verifiers run the patched code on an SH-4 interpreter (`src/sh4emu.py`) against Python models. `make.sh` stops on the
first failure.

| Verifier | Checks |
|---|---|
| `verify_rgb.py` (detail, `perform`, `--mutate`) | RGB draw against the MK2 algorithm (rows and exit registers, random data variants), fallbacks into `blue_fast`, planted faults |
| `verify_band3.py` (detail, `perform`) with `band3_model.py` | 3-band draw (rows and exit registers, random data variants), long tracks, request cache |
| `verify_overview.py`, `verify_overview_band3.py` | overview pixels, tables, caches |
| `verify_blue.py`, `verify_toggle.py`, `verify_mode_byte.py` | blue look (the stock loops and `blue_fast` against them, every height / shade / flag), setter / getter, the color byte readers |
| `verify_link.py` (with `verify_link_sep.py`, `link_flow_model.py`, `verify_anlzfix.py`) | the fetch watcher, message flow, ANLZ cache fix |
| `verify_c2init.py --mutate`, the `--c2` runs | the large-slot layout and its boot code |
| `verify_linkset.py --mutate` | LINK track settings: sync and load latch |
| `../lib/xdjtools/verify_myrows.py` | the MY SETTINGS rows |

Build options (environment variables):

| Variable | Default | Meaning |
|---|---|---|
| `LINK_SEPMSG` | 1 | 1: the color tags travel in separate waveform-task messages, as on the MK2 (`0x433` detail, `0x4b3` overview). 0: one list in the `0x2b04` wrapper |
| `LINK_C1` | 1 | PWV7 shares PWV5's slot (needs `LINK_SEPMSG=1`) |
| `LINK_C2` | 1 | color detail up to the stock 60:00 stop: one 0x420000 block of the dbserver pool, taken at boot (needs `LINK_C1=1`) |
| `LINK_ANLZFIX` | 1 | fix for the dbserver's ANLZ tag cache (only with `LINK_SEPMSG=1`) |
| `PERFORM_ROWS` | 55 | PERFORM waveform rows: 55 = the upper half of the detail waveform, 50 = the MK2's layout |
| `RGB_BAND3`, `RGB_FCAVE`, `RGB_MSCAVE`, `LINK_FCAVE`, `RGB_RGBBUF` | stock addresses | move the far page, the dead page, the MY SETTINGS page, the LINK far cave and the RGB tag buffer, for a build that stacks on a larger image |
| `XDJ_BASE_PATCHED` | unset | allow an input that is not the stock v1.15 app |

`LINK_C2_READOUT=1` is a test build and `make.sh` refuses it. `RGB_VERIFY_TRK=1` is for the verifiers only (it drives the
color byte through the pointer the renderers use).

## Where things are

Flash (caves in the stock padding):

| Address | Content |
|---|---|
| `RGB_BAND3` (stock `0x080f8000`, 8 KB) | `band3` at `+0`, the shared RGB body at `+0x1800`, `tagok` at `+0x1c00`, `findtag` at `+0x1f00`, `reqstale` at `+0x1f80` |
| `0x080fc000` | detail cave: the `TRK` block (`TRKCOLP` at `0x080fc008`), entry, refresh routines |
| `0x080fc300` / `0x080fc314` | `wc_get` / `wc_set` |
| `0x080fd002` | overview wrapper `ov_wrap`, `o3`, the MK2 converter |
| `0x080fe020` | PERFORM cave |
| `0x080fe200` | LINK low cave: watcher, sync, load latch |

Settings: the color byte of this player is `DEVSET_COLOR` at `0x0a8be93a` (table `0x0a8be6a8 + slot * 0x3fc + 0x292`);
the renderers read it through `TRKCOLP`, which a LINK track points at its source's byte. For a LINK track the PLAYHEAD
POSITION byte (DEVSETTING byte 13) is taken from the source too. The player stores no color of its own: it boots BLUE
and the stick decides at mount.

RAM (free range between the stock image and BSS): `0x09200000` LINK color tags, `0x09420000` private PWV5 copy,
`0x094ff000` the LINK tag list, `0x09520000` / `0x09521000` converted overview tables, `0x09540000` private PWV7 copy.
The full map is in `PLAN.md` section 7.

## Files

* `PLAN.md`: reverse-engineering reference (tags, stock firmware, the setting, renderers, LINK, memory map, pitfalls).
* `3BAND_WAVEFORM.md`: the 3-band setting flag, the Ruby-modified MK2 reference, the draw algorithm and fallbacks.
* `SHORTCUT_PAGE_MK2.md`: how the MK2's SHORTCUT page sets WAVEFORM COLOR.
* `src/`: the stage builders, `sh4asm.py` (assembler), `sh4emu.py` (interpreter), the verifiers and models.
* `tools/`: `pack_upd.py` (a forwarder to the shared packer in `lib/xdjtools`).
* `data/band_scale_256.bin`: the 256-entry byte-to-height table for the three bands (0 to 46).

## Known limits

* A 3BAND stick needs the source to answer the `0x2c04` fetch. An older source whose dbserver returns no 3-band tags shows
  RGB.
* Without `LINK_C2`, tracks longer than the slot caps fall back from 3BAND to RGB and from RGB to blue.
* The own color needs a mounted stick to be saved; without one the pick lives in RAM only.
