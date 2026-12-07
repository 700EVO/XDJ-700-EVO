# src/flacdsp: the decoder sources src/cpudec compiles

What is left here (2026-11-10) is what the "8 Hot Cue Preload + FLAC" build's main-CPU decoder (`src/cpudec`,
`CPUFLAC=1` in this project, Combined stage 23 with `CPUDEC_LOSSLESS=1`) builds from (`src/cpudec/build_cpudec.py`
`FL`):

* `libFLAC/` - libFLAC 1.4.3, the decoder subset (Xiph, BSD: `libFLAC/COPYING.Xiph`)
* `shim/` - the freestanding C headers it is compiled against (`config.h`, `stdio.h`, ...)
* `alac/` - Apple's ALAC decoder (Apache License 2.0, `alac/LICENSE`): on the include path of every cpudec build, but
  not compiled since ALAC was removed from the CPU build (2026-10-30; `vfile.c` keeps that code behind `CD_ALAC`, never
  defined) - kept so that code can come back
* `libc.c` - the few C library functions the decoder needs

The directory name is historical: it held the FLAC / ALAC module for the 700's own DSP program (`FLAC=1` /
`FLAC=1 ALAC=1`: `module.c`, `hooks.c`, `flacdec.c`, `alacdec.c`, `arena.c`, the linker scripts, `build_flacdsp.py`,
`flac_sh4.py`, `verify_flacdsp.py`). That module was not real time on the player (the 700's DSP SDRAM is uncached,
2026-10-28) and its build options were removed on 2026-11-10 (audit T1-13). Its sources and README are in
`history/flacdsp_module_2026-11-10/`; to rebuild it, put them back here and use the make.sh in
`history/mk2core_generators_2026-11-10/` with the generators kept there.
