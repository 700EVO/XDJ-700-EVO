# src/lldsp - FLAC / ALAC on the XDJ-700's own DSP, the XDJ-1000MK2's way

The flac variant (`make.sh flac`) plays FLAC and ALAC the way the XDJ-1000MK2 does: the main CPU parses the file and
feeds the compressed stream into the DSP's input buffers; the DSP decodes. Nothing is decoded on the main CPU (a decoder
on the SH-4 makes the frame rate drop).

- SH-4 side: stage 20 with `MK2CORE_FLAC=1 MK2CORE_ALAC=1` (src/mk2core: the MK2's own FLAC / ALAC code) and stage 23
  with `CPUDEC_PASS_FLAC=1` (cpudec PCM only; a FLAC file goes to the engine raw).
- DSP side (this folder, stage 25): hooks in the DDR program and a module in DSP SDRAM, with the backspin-dj lossless
  decoder (`lib/`, Apache-2.0, upstream commit c4df474e, unmodified except one branch in `lossless_platform.h`;
  `lib/SOURCE.txt`) in "design B" (below). Measured on a player: FLAC16 382 / FLAC24 356 / ALAC16 479 / ALAC24 528 cycles
  per stereo sample at 389.5 MHz.

## Pieces

| file | what |
| --- | --- |
| `hooks.c`, `hooks.ld` | the hooks at 0xc005ae00 (the DDR program's 0xff gap after Key Shift, ends 0xc005f000). FLAC / ALAC requests (types 5 / 6) go to the engine as AAC (type 4); the module handle sits in B14+900. 13 engine calls are retargeted to them. The first FLAC / ALAC request checks the module (magic, API, size, CRC-32) and initialises it; a bad module = the request fails (the engine's error path) |
| `module.c`, `module.ld`, `lldm.h` | the module at 0xc1f40000 (DSP SDRAM): header (`.header`), the entries open / info / feed / decode / lookup / note_request / stats; each runs on the module's own 16 KB SDRAM stack (`stack.S`) |
| `flacdec.c/h` | the FLAC stream behind the engine's AAC decoder interface: metadata skip (STREAMINFO kept), frame assembly in a 96 KB FIFO, resync, the seek ring (newest record first) |
| `alacdec.c/h` | ALAC: the MK2's 7-byte packet header, the strict 'alac' cookie parse, resync, silence for a damaged packet |
| `frame.c` | design B: one frame decode with the library in L2. It saves what it borrows (L2 FIFO, library constants, state, private stack, the shared-RAM planes), runs the job, restores. Planes that are zero at rest are zeroed again |
| `lld_core.c`, `lld.h` | one frame: the library call (FLAC: resync by `find_next_header`), the planes to float. Built into the module and for the host tests |
| `libc.c`, `lldstr.h` | memcpy / memmove / memset / memcmp (the tic6x toolchain has no libc headers) |
| `build_lldsp.py` | `module <dir>`: builds the module (GCC tic6x; the library FLAC -O2 / ALAC -O3; no B14; header size + CRC-32). `stage <in> <out>`: stage 25 (below) |
| `verify_lldsp.py` | stage 25 static checks + the host test + the C66x hook test (`tests/lldsp/hooktest.c`, libc66x). `--mutants`: 12 source mutants + 2 uploader mutants |

## Stage 25 (make.sh, flac only)

1. The hooks go into the gap; the 13 engine call sites are retargeted (each a 32-bit `b` / `callp`, the old target checked
   first, re-decoded after). The branch word at 0xc004c914 stays stock.
2. The module is appended to the app (32-aligned), then `ll_up`. The uploader's state 3 calls the DDR size getter
   0x08d78abe through the literal 0x08c37910; that literal now points at `ll_up`, which writes the module to DSP SDRAM
   0xc1f40000 with the uploader's own block writer 0x08c3741a and then continues into the getter. No uploader
   instruction changes. dsp_up's clear (transplant.py `L_dhi`) is extended over the module and `ll_up`: they are needed
   only during the start-up upload.
3. Nothing else changes: no bootstrap / start-up / EMIF / SDRAM / PLL / MAR / cache byte, nothing runs at DSP start-up.
   brick_guard [chain] re-assembles `ll_up` and checks the module header (src/brick_guard.py `ll_upload`).

## Memory per frame (design B: save and restore)

| where | what |
| --- | --- |
| L2 0x1182ea00..0x11835e00 | input FIFO (a larger frame is decoded from SDRAM) |
| L2 0x11835e00..0x11836800 | library constants (`.lconst`, copied in per frame) |
| L2 0x11836800..0x11836a00 | state |
| L2 0x11836a00..0x11837568 | private stack |
| shared RAM 0x80002000 / +4608 x 4 | sample planes |
| SDRAM 0xc1f40000.. | the module: code, data, save areas, the 16 KB module stack |

The L2 areas are the 700's MP3 / AAC work area; every byte borrowed is saved first and restored before the hook returns.

## Checks

- `verify_lldsp.py <s24 app> <final app>` (make.sh, flac): only the gap, the 13 site words, the literal, `L_dhi` and the
  appended tail differ; the hooks and module are fresh builds; no peripheral / cache address is formed, the only control
  registers used are TSCL / ILC / RILC; the host test (`tests/lldsp/run_host_test.py`: ASan / UBSan, FLAC and ALAC
  bit-exact against the reference decoder, framing edge cases); the C66x hook test (20 cases: FLAC from the start and from
  a seek with data kept, ALAC, inert cases that must reach the originals, a bad CRC, a re-run): bit-exact, L2 and shared
  RAM restored byte for byte, SDRAM writes only in the module's and hooks' own areas.
- `--mutants`: every mutant must be caught.
