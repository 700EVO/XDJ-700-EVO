# XDJ-700 Key Shift

KEY SHIFT for the XDJ-700 (firmware 1.15), as a view of the PERFORM screen, copied from the CDJ-3000's key shift
performance function. It is built on top of the Combined firmware (after the Filter stages) and is a Combined stage:
19b (GUI, keys, state) and 19c (pitch shift) in full / no8hc, 19b and 24 in the 8 Hot Cue Preload variants (dsp /
dspcpu). Mod updates are main-only `XDJ700M.UPD` files; nothing is ever written to the panel board.

## What it does on the player

* A one-block **TRANSPORT / KEY SHIFT** toggle sits right below the PERFORM button, the same width as PERFORM (x
  642..781). TRANSPORT shows the normal loop, hot cue and beat jump controls. KEY SHIFT shows the key shift controls.
  PERFORM itself is the stock button.
* The KEY SHIFT view shows the main screen's full-size detail waveform (own 2D surface at y 64). The key shift row sits
  in the hot cue row (y 232..294), drawn in the 700's style: a "-" button (key one semitone down), 12 level bars, a
  RESET block (current key, shift value, RESET strip), 12 level bars and a "+" button (key one semitone up). A SHIFT
  label with a connector line sits left of the row, in the stock row labels' face.
* Key names, the shift value and +/- use the XDJ-1000MK2 system font. RESET and MASTER TEMPO use the 700's button font.
* QUANTIZE keeps its place in both views. An on-screen MASTER TEMPO button sits at MEMORY - DELETE's place.
* The physical MASTER TEMPO key: a long press opens the KEY SHIFT view (without switching MASTER TEMPO; PERFORM is
  opened through its own key, so the PERFORM button returns to the screen it came from); a short press switches MASTER
  TEMPO at its release. The long press fires on the same tick as the stock touch keys' long press (MENU -> UTILITY).
  Switching MASTER TEMPO either way (key or on-screen button) resets the shift.
* The shift works with MASTER TEMPO on or off, as on the CDJ-3000: tempo = the pitch fader, pitch = the fader x
  2^(shift/12). It is reset on every track load. The range is +-12 semitones. With no track loaded the buttons do not
  change the shift.
* The main screen's title bar keeps the key icon and shows the resulting key at the stock's place, the shift behind it
  while not 0: "Bm (+2)", "Dbm (-12)" (`TITLE_SHIFT_FMT` in `src/build_keyshift.py`, the one place for the format).
  With MASTER TEMPO off and the pitch fader outside the on-key window (0.5 % of the key's speed, `KS_ONKEY_PCT`) the
  key and the shift are drawn GREY, the stock's greyed-title color. The key follows the pitch fader only (0x0b6c4088),
  not a jog bend.

## How it works

1. GUI, keys and state (`src/build_keyshift.py`, Combined stage 19b; art in `src/ks_art.py`). Hooks in front of the
   Filter's: refresh / exit of the PERFORM screen, touch, image lookup, the title copy, the key mapper, the load
   handler. Images are compressed (img_lz) into the Filter's shared SLOT. The key mapper (`ks_mapper`) hides the
   physical MASTER TEMPO key from the stock and pulses it itself (pulses timed in ms on the stock's own clock P_TICK:
   `KS_MT_PULSE_MS` 40, `KS_MT_PULSE_CALLS` 2).
2. The pitch shift (`src/build_keyshift_dsp.py`, Combined stage 19c, or stage 24 in dsp / dspcpu; `docs/stage2_dsp.md`):
   the 700's own DSP program is patched (master tempo's stretcher runs at speed / r on the source resampled by r), the
   shift is sent by MAIN over the host port through the deck block writer (`ks_blk`). In the dsp / dspcpu variants the
   DSP program is the 700's own enlarged to 9 slots, identical in the master tempo path; the shift goes out through the
   XDJ-1000MK2 engine's deck block writer.

Status and every firmware address: `docs/findings.md`; the DSP side: `docs/stage2_dsp.md`.

## Build

Combined's `make.sh` runs both stages (stage 19b after the Filter's stage 19). Alone:

```sh
python3 -I src/build_keyshift.py <in app> <out app> <stock 700 app> <MK2 app> [<in syms.json>]
python3 -I src/build_keyshift_dsp.py <in app> <out app> [<stage 1 syms.json> [<route B syms.json> --stock <stock app>]]
```

The DSP stage needs the C6x cross compiler (`tic6x-elf-gcc`: env `C6X_TC`, else `tools/toolchain/tic6x-elf/bin`) and
`lib/bin/c6xdis_raw` (built by `lib/bin/build.sh`; env `C6XDIS` overrides). Build knobs: `KS_ONKEY_PCT`, `KS_MT_PULSE_MS`,
`KS_MT_PULSE_CALLS`, `KS_LIMIT` (the end limit of the area, 0x092f4000), `KS_DSP_TMP`.

## Folders

* `src/`: the build scripts (`dsp/`: the DSP code, `ks_dsp.c` + `ks_thunk.S` + `ks_dsp.ld`) and the verifiers
  (`verify_keyshift.py`, `verify_keyshift_dsp.py`, run by Combined's make.sh on the stage outputs). `src/ks_art.py`
  uses the Filter project's `src/nav_art.py`.
* `tests/`: `ks_dsp_test.c` (the DSP resampler on the host).
* `tools/`: helpers (`dump_perform.py` lists the PERFORM panel's nodes).
* `docs/`: `findings.md` (firmware facts, design, pitfalls), `stage2_dsp.md` (the DSP patch).

## Shared tools

`src/sh4asm.py`, `src/sh4emu.py` (profile `ui`), `src/img_lz.py` and `src/c6x.py` are shims of the one shared copy in
`../lib/xdjtools` (its README: the profiles, the rules). A tool change goes into lib/xdjtools with a test line, never
into this project.
