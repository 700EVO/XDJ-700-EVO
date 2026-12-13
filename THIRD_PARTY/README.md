# Third-party material

Third-party material in XDJ-700 2.0 EVO Firmware 1.0.2. The author's own code in this repository is licensed
GPL-3.0-or-later (`../LICENSE`). The parts below keep their own licences.

## libFLAC 1.4.3 (Xiph.Org Foundation) - BSD-3-Clause
A subset of libFLAC is compiled into the FLAC decoder of the published build (`XDJ700 DSP mod - 8 hot cues + flac + key
shift/src/flacdsp/libFLAC/`). Licence: `libFLAC-COPYING.Xiph` (copied from that folder).

## Ruby's XDJ-1000MK2 mod - 3BAND button art + band scale (used with the author's approval)
Two pieces of a third-party XDJ-1000MK2 firmware mod by "Ruby" are shipped here as data, with the approval of this
repository's author:
- `XDJ700 Shortcut Screen + Matching/data/ruby_3band.bin`: the six 72 x 53 RGB565 "3BAND" WAVEFORM COLOR button images
  (Ruby's images 0x585..0x58a). `tools/extract.py` writes them over the stock XDJ-1000MK2 app to make
  `firmware/extracted/ruby_3band_app.bin`, which the Shortcut Screen stage reads.
- `XDJ700 Colored Waveforms/data/band_scale_256.bin`: the 256-byte 3-band waveform height table.
They remain Ruby's work; they are not covered by this repository's own licence.

## Other sources present in the tree but NOT in the XDJ-700 2.0 EVO Firmware build
- Apple ALAC decoder (Apache-2.0): `.../src/flacdsp/alac/` (LICENSE there).
- backspin-dj lossless decoder (Apache-2.0 per its LICENSE / NOTICE): `.../src/lldsp/lib/` (stage 25, not in the release build).
- Okumura LZSS (public domain LZSS.C, 1989): `lib/bin/lzss_enc.c` is a port, used at pack time only.

## cdj-nxs2 emulator: C66x instruction decoder (GPL-2.0-or-later) + GNU binutils tic6x tables (GPL-3.0-or-later)
`Firmware Mods/XDJ-700/lib/third_party/cdj-nxs2-c6x/`: `c66x_decode.c`, `c66x_decode.h`, `c66x_ext_table.h` from the
cdj-nxs2 emulator project (SPDX GPL-2.0-or-later; a structured port of binutils 2.42 opcodes/tic6x-dis.c), and
`binutils/` (tic6x.h, tic6x-insn-formats.h, tic6x-control-registers.h, tic6x-opcode-table.h: verbatim GNU binutils 2.42
tables, GPL-3.0-or-later; symcat-lite.h + README from the emulator project), unmodified. Licence texts:
`cdj-nxs2-LICENSE.GPL-2.0` (the emulator project's LICENSE) and `binutils-COPYING3.GPL-3.0`. `lib/bin/build.sh` compiles
them with `lib/bin/c6xdis_raw.c` into the build-time C6x disassembler `c6xdis_raw` (a checker; nothing of it goes into
the firmware).

## GNU cross toolchains: GCC + binutils (GPL-3.0-or-later; libgcc with the GCC Runtime Library Exception)
`tools/toolchain/sh-elf/` (GNU binutils 2.43 + GCC 14.2.0) and `tools/toolchain/tic6x-elf/` (GNU binutils 2.42 + GCC
13.3.0): the cross compilers the build runs, macOS Apple silicon binaries built from the unmodified GNU release sources
by `tools/toolchain/build_toolchain.sh` (source URLs, SHA-256 and configure options: `tools/toolchain/SOURCES.txt`). GMP,
MPFR, MPC (LGPL-3.0-or-later), isl (MIT) and GCC's libbacktrace (BSD-3-Clause) are linked into the compiler. Licence
texts in `tools/toolchain/licences/`: `COPYING3` (GPL-3.0), `COPYING.RUNTIME` (GCC Runtime Library Exception 3.1: libgcc,
crt files, GCC's headers), `COPYING3.LIB` (LGPL-3.0), `COPYING.LIB` (LGPL-2.1, libiberty), `binutils-COPYING.LIB`
(LGPL-2.0), `isl-LICENSE` (MIT), `libbacktrace-LICENSE` (BSD-3-Clause).
They are build tools: the DSP code links tic6x-elf's libgcc, and whatever it takes from it is covered by the Runtime
Library Exception; nothing else of them goes into the firmware.

## Pioneer DJ firmware
No Pioneer DJ firmware, code, pixels or data is included in this repository. The build reads the user's own copies of
the official XDJ-700 1.15 and XDJ-1000MK2 1.45 updates (see README.md) and derives everything from them at build time.
