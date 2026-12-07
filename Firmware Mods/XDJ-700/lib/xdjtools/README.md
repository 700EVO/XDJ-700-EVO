# lib/xdjtools — the one copy of the XDJ-700 mods' shared tools (xdjtools)

Every shared tool exists once, here. The projects keep their old file names as **shims**, so no build script or
verifier names the lib directly.

```
lib/
  xdjtools/sh4asm.py     SH-4 assembler. Expressions (eval_expr): | ^ & << >> + - * / % unary - + ~ ( ) in C / Python
                         order, or a hard error - never a dropped character. A bitwise / shift operator next to
                         another level needs parentheses; / % >> refuse negatives; .long / .word / .byte refuse a value
                         that does not fit. Branch-range messages name the target; encode errors name the line.
  xdjtools/sh4emu.py     SH-4 interpreter with 5 behaviour profiles (below), profile(name)
  xdjtools/img_lz.py     image LZ (the 8 hot cues / Beat Jump packer: + deltas, chains, the SH-4 unpacker text)
  xdjtools/c6x.py        C64x+ patch toolkit; decoder lib/bin/c6xdis_raw (env C6XDIS overrides)
  xdjtools/nav_art.py    the top-bar art (FILTER key, PERFORM strip)
  xdjtools/pack_upd.py   main-only XDJ700M.UPD packer (encoder lib/bin/lzss_enc); asserts MAIN only
  xdjtools/verify_upd.py the UPD check (main only, flash ceiling 0x7E0000, decompressed app = image)
  xdjtools/ms_engine.py  the one MY SETTINGS engine: engine text + row table, install(); used by Tweaks stage 13,
                         Colored Waveforms stage 7 / Combined s16 (XDJ700 Tweaks/docs/MYSETTINGS_ENGINE.md)
  xdjtools/devsetting.py ds_write: our one DEVSETTING byte writer (the stock FUN_08cfac26 sequence, byte as a parameter)
  xdjtools/verify_myrows.py  the engine's + ds_write's interpreter test (run by the three builds that install it)
  bin/lzss_enc.c, bin/c6xdis_raw.c   the two C tools; bin/build.sh compiles them into lib/bin (no binaries are
                         shipped; the output of both is deterministic, so any C compiler gives the same firmware).
                         c6xdis_raw links the C66x decoder in third_party/cdj-nxs2-c6x (env CDJ_C6X may point to
                         another copy)
  tests/                 run.sh [--fast], test_sh4asm / test_sh4asm_expr / test_sh4emu / test_img_lz / test_tools /
                         test_shims, check_no_copies.py (the drift guard), oracle/ (the former copies of the tools,
                         frozen; never imported by a build)
```

## Shims

| project | sh4asm | sh4emu profile | img_lz | other |
|---|---|---|---|---|
| Tweaks | shim | `tweaks` | – | tools/pack_upd.py, src/verify_upd.py forwarders |
| 8 hot cues (stock DSP) | shim | `routeb` | shim | forwarders |
| Beat Jump | shim | `beatjump` | shim | forwarders |
| Colored Waveforms | shim | `colour` | – | forwarders |
| Shortcut Screen + Matching | shim | `ui` | shim | forwarders |
| Filter | shim | `ui` | shim | nav_art shim, forwarders |
| Key Shift | shim | `ui` | shim | c6x shim |
| DSP mod (src/mk2core) | shim | `routeb` | – | src/c6x.py shim, forwarders |

A module shim searches upward from its own file for `lib/xdjtools`, **appends** `lib/` to `sys.path` (the package name
`xdjtools` cannot shadow a project module), re-exports the lib module (`globals().update`, so `import`, `from .. import`
and `spec_from_file_location` all work) and, for sh4emu, sets `CPU = profile('<name>')`. A forwarder runs the lib file
with `runpy.run_path(..., run_name='__main__')`: same argv, output and exit code. The drift guard requires every
`lzss_enc` / `c6xdis_raw` binary found in a project to equal lib/bin's bytes.

## sh4emu profiles

Each profile is the behaviour of the project copy it replaced, exactly.

| profile | RESET_STEPS | RESET_TRACE | CACHE_OPS | SR_MODEL | used by |
|---|---|---|---|---|---|
| `tweaks` | 1 | 1 | `'nop'` | None | Tweaks (also Combined check_combined / check_settings, cpudec verify_cpudec) |
| `routeb` | 1 | 1 | `'log'` | `'sr'` (default 0x50000000) | 8 hot cues, DSP mod mk2core (routeb.py at build time), brick_guard, failsafe |
| `beatjump` | 1 | 0 | `'log'` | None | Beat Jump |
| `colour` | 0 | 0 | None | `'srx'` (default 0x40000000, + imask, delay-slot ldc an error) | Colored Waveforms |
| `ui` | 0 | 0 | `'log'` | None | Filter, Key Shift, Shortcut Screen |

`sr` / `srx` / `imask` / `mach` / `gbr` / `Q` / `M` stay lazy (absent until written) in every profile: verifiers probe
them with `getattr(c, 'sr', SR0)`. The profile classes are named `CPU` (messages as before), `__qualname__` CPU_<profile>.

## Rules

- A new opcode, mnemonic or tool feature goes into `lib/xdjtools` **with a test line** in lib/tests, never into a project
  copy. `tests/check_no_copies.py` (run by Combined make.sh) fails on a real copy under XDJ-700.
- After any lib change: `zsh lib/tests/run.sh` (full, ~2 min: all 65,536 opcodes per profile against the oracles, the
  mutations, the shim tree, the Combined dspcpu app packed again). Combined make.sh runs `run.sh --fast` (< 15 s) every
  build.
- A scratch rig that copies a project `src/` folder must also have `lib/` in a parent folder of the copy (or copy the
  whole XDJ-700 folder): a shim outside such a tree raises `ImportError: xdjtools shim ...`.
- Combined make.sh's source hash, port8 freshness (DSP make.sh p8_build too) and check_env.py include lib/.

## Open work

- `ui` should reset steps / trace per call; `beatjump` should reset the trace; `colour` should get cache ops.
- One SR model and one default for every profile (the verifiers' `getattr(c, 'sr', SR0)` probes, verify_linkset
  srx / imask, verify_carry, verify_failsafe `sr = ...` depend on today's split).
- Drop the profile table; golden vectors instead of tests/oracle.
