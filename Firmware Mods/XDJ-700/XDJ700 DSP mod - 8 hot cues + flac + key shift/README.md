# XDJ-700 v1.15 - DSP mod: 8 hot cues + FLAC + Key Shift

All eight hot cues are pre-rolled in the audio engine when a track loads, so every pad press is instant. This is how
the XDJ-1000MK2 does it. The stock 700 keeps only the last three pressed cues instant. The same build adds KEY SHIFT
(the CDJ-3000's) and, in the second variant, FLAC and ALAC playback.

> **Safety.** A build that carried the XDJ-1000MK2's own DSP program bricked a real XDJ-700 (its start-up sets up the
> DSP's SDRAM for the MK2 board). No build here uses it. `make.sh` refuses `ROUTE=mk2core`, and `src/brick_guard.py`
> checks every final app before it is packed. Never flash anything that carries the MK2's DSP program.

## What it does on the player

| feature | preload | flac |
| --- | --- | --- |
| Hot cues A..H (both banks) all pre-rolled at load; pad press, REC, DELETE, CALL, hot loops D..H as on the MK2 | yes | yes |
| Hot cue carry-over with HOT CUE AUTO LOAD off (pads keep the previous track's cues, as on the MK2) | yes | yes |
| Quantized BEAT JUMP / LOOP MOVE with QUANTIZE on (the MK2 engine's grid-aligned path) | yes | yes |
| Instant doubles, 9-slot renew table, 8-entry GUI deck-slot list | yes | yes |
| 24-bit WAV / AIFF play (delivered to the engine as 16 bit, dithered) | yes | yes |
| KEY SHIFT: TRANSPORT / KEY SHIFT toggle under PERFORM, shifted key in the title, pitch shift in the DSP | yes | yes |
| Seamless list walks: CONTINUE advance, reverse into the previous track | no | yes |
| FLAC and ALAC, decoded on the 700's own DSP (16 / 24 bit, 44.1 / 48 kHz) | no | yes |
| Failsafe: a DSP that does not start hands over to Pioneer's emergency updater | yes | yes |

The preload variant has no decoder for FLAC / ALAC and turns the list walks off: a FLAC neighbour would reach the DSP
raw. ALAC files are refused there (E-8305).

## How it works

* **SH-4 side** ("mk2core", `src/mk2core/`): the XDJ-1000MK2's DJcont engine (the same module, built for 9 cue slots) is
  copied into the 700 app. The 700 deck is rewired to it: API shims, a 700-layout mirror of the engine context, message
  translation, one deck slot per hot cue, the MK2's carry-over and list logic. `docs/MK2_TRANSPLANT.md` describes it.
* **DSP side, "route B"** (`src/port8.py`, `src/dsp_patch.py`, `src/mk2core/routeb.py`): the 700's OWN DSP program with
  its slot tables enlarged to 9 slots. Its start-up code, SDRAM set-up and PLL are untouched. This is the "8 Hot Cue
  Preload" build. `docs/ROUTE_B.md` describes it.
* **Lossless on the DSP** (flac variant, `src/lldsp/`): the main CPU parses the file and feeds the compressed stream
  to the engine, as on the MK2. A module in DSP SDRAM, with hooks in the DDR program, decodes it. `src/lldsp/README.md`.
* **24-bit PCM** (`src/cpudec/`): a stage that hands 24-bit WAV / AIFF to the engine as 16 bit. `src/cpudec/README.md`.
* **Key Shift**: the GUI (stage 19b) and the DSP pitch shift (stage 24) come from `../XDJ700 Key Shift`. `src/ks_base.py`
  gives its GUI the screen entry that the Filter provides in Combined.
* **Safety net** (`src/failsafe.py`): if the DSP upload fails, the start-up enters Pioneer's emergency updater (red
  "MAIN CPU ERROR" screen, reinstall from a stick with the stock `XDJ700.UPD`) instead of stopping.

## Build

    zsh make.sh [preload | flac | both]        (default both; CPUFLAC=1 = flac)
      build/XDJ700M_8HOTCUE_PRELOAD_KEYSHIFT.UPD        preload: 8 Hot Cue Preload + Key Shift
      build/XDJ700M_8HOTCUE_PRELOAD_FLAC_KEYSHIFT.UPD   flac: + FLAC / ALAC on the DSP

The outputs are main-only updates (no PANL section: the panel's M16C is never written). Copy one to the stick's root as
`XDJ700M.UPD`. `PY=<python>` selects the interpreter (Pillow is needed for Key Shift's art). `ROUTE=port8 zsh make.sh`
builds only the port8 DSP program (`build/xdj700_app_8hotcues_port8.bin`, `build/XDJ700M_8HOTCUES_PORT8.UPD`); route B
takes its DSP side from it, and make.sh rebuilds it when one of its inputs changed. `FLAC=1` / `ALAC=1` are refused.

Every run starts from the stock 1.15 app (`firmware/XDJ700.UPD` and its extracted `MAIN_app_0xA8000000.bin`) and the
XDJ-1000MK2 app. The stages, in order:

| stage | script | what |
| --- | --- | --- |
| 1 | `../XDJ700 Tweaks/src/build_hotcue.py` (`TW_COLOURS_FROM_LIST=1`) | HOT CUE COLOR, HOT CUE AUTO LOAD |
| 2 | `../XDJ700 8 hot cues (stock DSP)/src/build_hc4.py` (`HC4_OVERVIEW=0`) | the 8-pad UI (2 x 4), no own overview layer |
| 14 | `../XDJ700 Tweaks/src/build_markers.py` (`TW_HC8_SYMS`) | MK2 hot cue markers A..H on overview and detail |
| ks | `src/ks_base.py` | the screen entry / unpack slot Key Shift's GUI needs (slot at `0x092c0000`) |
| 19b | `../XDJ700 Key Shift/src/build_keyshift.py` | Key Shift GUI |
| 20 | `src/mk2core/transplant.py` | the MK2 engine on the SH-4 (DSP program pinned at `0x09300000`; flac: `MK2CORE_FLAC=1 MK2CORE_ALAC=1`, `MK2CORE_GRID_POOL=1`) |
| 21 | `src/mk2core/routeb.py` | the 700's 9-slot DSP program and its layout translation |
| 22 | `src/failsafe.py` | the safety net |
| 23 | `src/cpudec/build_cpudec.py` (`CPUDEC_INSIDE=1`; flac: `CPUDEC_PASS_FLAC=1`) | 24-bit WAV / AIFF as 16 bit; in flac a FLAC file passes raw |
| 24 | `../XDJ700 Key Shift/src/build_keyshift_dsp.py` | Key Shift pitch shift on the port8 DSP program |
| 25 | `src/lldsp/build_lldsp.py stage` | flac only: DSP hooks + the decoder module |

Then the verifiers of every stage run on its output and on the final app (`verify_transplant`, `verify_pre8`,
`verify_own8`, `verify_slot9`, `verify_list8`, `verify_routeb`, `verify_failsafe`, `verify_cpudec`, the Key Shift DSP
check, `verify_lldsp`, the 8 hot cue stage's `verify_padstate` / `verify_delete` / `verify_ident`, `reloc_scan`), the
never-brick check, the RAM and flash limits, `pack_upd.py` and `verify_upd.py`. make.sh sets the flac variant's own
switches (`MK2CORE_FLAC`, `MK2CORE_ALAC`, `CPUDEC_PASS_FLAC`) itself and stops if they come from your shell. The shared
tools (`sh4asm`, `sh4emu`, `c6x`, `pack_upd`, `verify_upd`) are thin shims of `../lib/xdjtools`: a tool change goes
there.

## Where things are

| what | where |
| --- | --- |
| Engine copy, relocation, rewiring, mirror, beat grid, message translation | `src/mk2core/transplant.py`, `docs/MK2_TRANSPLANT.md` |
| 8 cues on the engine side (REG, carry-over, CALL, quantize) | `src/mk2core/pre8.py` |
| 8 cues on the deck side (one deck slot per hot cue, 8 keys, record cache) | `src/mk2core/own8.py` |
| 9-slot renew table / 8-entry GUI deck-slot list | `src/mk2core/slot9.py`, `src/mk2core/list8.py` |
| DSP program enlarged to 9 slots (stream tables, hard sites H14..H19) | `src/port8.py`, `src/dsp_patch.py`, `docs/dsp_port8_sites.txt` |
| C6x assembler / disassembler support | `src/c6x.py`, `../lib/bin/c6xdis_raw.c` |
| Never-brick check | `src/brick_guard.py` |
| Emergency-updater hand-over | `src/failsafe.py`, `src/verify_failsafe.py` |
| UPD pack / check | `tools/pack_upd.py`, `src/verify_upd.py` |

Memory the build relies on:

| what | where |
| --- | --- |
| DSP program for the start-up upload (staging only, cleared after the upload) | pinned at `0x09300000` |
| Key Shift's unpack slot | `0x092c0000` |
| MK2 context (the copied MK2 .bss lands here) | `0x08beadb0` |
| Stage 14's pixel buffers | `0x0952c000..` (the final app must end below them) |
| Stage 1's colour clones | `0x09560000..` |
| App flash ceiling | `0x7E0000` |
| DSP shared RAM (port8): per-slot status blocks (18 blocks of `0x84`) | `0x1183ad20`; the tables start above the largest 16-bit PCM chunk (`PCM16_END` `0x1183a9e0`) |
| Lossless decoder (flac): module / hooks | DSP SDRAM `0xc1f40000` / DDR gap `0xc005ae00..0xc005f000` |

## Docs

* `docs/MK2_TRANSPLANT.md` - the SH-4 engine transplant: what is copied, relocation, rewiring, the context mirror, beat
  grid, message translation, the 8-cue load / press / REC logic, the list walks, verification, limits.
* `docs/ROUTE_B.md` - the DSP side and the layout translation, MP3 / AAC / 24-bit behaviour, the freeze fix, carry-over,
  instant doubles, the renew table.
* `docs/DSP_FINDINGS.md`, `docs/DSP_PLAN.md` - what is known about the engine (SH-4 DJcont layer, DSP command channel,
  slot tables, pre-roll mechanics) and the two routes that were considered.
* `docs/SH4_MIDMANAGER.md`, `docs/NINE_SLOT_RECOMPILE_SPEC.md` - why the 700's own SH-4 engine cannot be enlarged by binary patching, and the source-level
  plan.
* `docs/FLAC_ALAC_NOTES.md` - how the MK2 handles FLAC and ALAC, and the findings behind the lossless work.
* `docs/dsp_consts_700.txt`, `docs/dsp_align_700_mk2.txt`, `docs/sh4_midmgr_origins.json` - folded DSP constants and the
  alignment tables `port8.py` reads.
* `src/lldsp/README.md`, `src/cpudec/README.md`, `src/flacdsp/README.md` - the decoder pieces.

## Tests and tools

* `tests/lldsp` (host decoder tests, C66x hook test), `tests/cpudec` (host tests), `tests/cleanroom`.
* `tools/census`, `tools/cg`, `tools/dis2.py`, `tools/fold_consts.py`, `tools/nsites.py`, `tools/align_700_mk2.py` -
  call-graph and census helpers used for the reverse engineering.

## Licences

The lossless decoder module uses the backspin-dj library (Apache License 2.0, `src/lldsp/lib/`). `src/flacdsp/` holds
libFLAC (Xiph's BSD licence) and Apple's ALAC decoder (Apache License 2.0, `src/flacdsp/alac/LICENSE`).
