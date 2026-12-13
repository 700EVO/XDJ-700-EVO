# Cross toolchains

The two bare-metal GNU cross compilers the build uses, ready to run:

| folder | contents | builds |
|---|---|---|
| `sh-elf/` | binutils 2.43 + GCC 14.2.0 (C) | the SH-4 code of the main CPU (Tweaks `build_stacked.py`, DSP mod `cpudec/build_cpudec.py`) |
| `tic6x-elf/` | binutils 2.42 + GCC 13.3.0 (C, with libgcc) | the C674x DSP code (Key Shift `build_keyshift_dsp.py`, DSP mod `lldsp/build_lldsp.py`) |

The binaries are for **macOS on Apple silicon** (arm64) and use only system libraries. They are built from the
unmodified GNU release sources with `build_toolchain.sh` (this folder). `SOURCES.txt` lists every source tarball (URL,
SHA-256, signature check) and the configure options. Each tree holds `bin/` (the `<target>-gcc`, `-as`, `-ld`, `-objcopy`,
... commands; binutils' profiler `gprof` is left out, the build does not use it), `libexec/` (cc1 and the other compiler passes), `lib/gcc/` (the compiler's headers, and libgcc for
tic6x-elf) and `<target>/` (the linker scripts). `gcc -v` names the prefix `/opt/xdj700-toolchain/<target>`: that
is only the configured name, the trees run from any folder.

## How the build finds them

Each build script picks its compiler in this order:

1. `SH_TC` / `C6X_TC` from the environment: the `bin` folder of your own sh-elf / tic6x-elf toolchain;
2. `tools/toolchain/sh-elf/bin` / `tools/toolchain/tic6x-elf/bin` (found from the script's own location);
3. `sh-elf-gcc` / `tic6x-elf-gcc` on the command search path (`PATH`).

With none of them the build stops with: set `SH_TC` / `C6X_TC` to the bin folder of your sh-elf / tic6x-elf toolchain.
The same message appears when `SH_TC` / `C6X_TC` is set to a folder without `sh-elf-gcc` / `tic6x-elf-gcc`.

## Downloaded as a zip?

macOS marks every file of a zip downloaded with a browser as quarantined, and then refuses to run the compilers
("cannot be opened because the developer cannot be verified"). Clear the mark once, from the repository folder:

```
xattr -dr com.apple.quarantine tools/toolchain
```

A `git clone` needs no such step.

## Rebuilding (Linux, Intel Mac, or to check the binaries)

`build_toolchain.sh` builds both trees from source. It downloads any missing tarball into `tools/toolchain/src/`
(`SRC_DIR` overrides), checks its SHA-256, builds in `/tmp/xdj700-tc` (`BUILD_DIR`) and needs no root rights.

```
tools/toolchain/build_toolchain.sh all ~/xdj700-toolchain
export SH_TC=~/xdj700-toolchain/sh-elf/bin C6X_TC=~/xdj700-toolchain/tic6x-elf/bin
```

(`sh-elf` or `tic6x-elf` instead of `all` builds one of them.) To replace the trees in this folder instead, move
`sh-elf/` and `tic6x-elf/` away first and give `tools/toolchain` as the output folder.

Needed on the host: a C and C++ compiler, `make`, `m4`, `curl` or `wget`, a `tar` that unpacks `.xz` / `.bz2` / `.gz`,
and the zlib development files (Debian / Ubuntu: `build-essential m4 curl xz-utils bzip2 zlib1g-dev`; macOS: the
Xcode command line tools). One toolchain takes about 5 to 60 minutes, depending on the machine.

The compilers generate the same code whichever host they were built on; `build.sh` checks the result against
`EXPECTED.sha256` in any case.

## Licences

- GCC and GNU binutils: GPL-3.0-or-later, `licences/COPYING3`.
- libgcc, libgcov, the `crt*.o` files and GCC's own headers: GPL-3.0-or-later with the GCC Runtime Library Exception
  3.1, `licences/COPYING.RUNTIME`.
- GMP 6.2.1, MPFR 4.1.0 and MPC 1.2.1 (linked into the compiler): LGPL-3.0-or-later, `licences/COPYING3.LIB`.
- libiberty (linked into the tools): LGPL-2.1-or-later, `licences/COPYING.LIB`; binutils parts under the LGPL 2.0:
  `licences/binutils-COPYING.LIB`.
- isl 0.24 (linked into the compiler): MIT, `licences/isl-LICENSE`.
- libbacktrace (part of GCC, linked into `cc1`, `lto1` and `lto-dump`): BSD-3-Clause, `licences/libbacktrace-LICENSE`.

The corresponding source is the unmodified tarballs listed in `SOURCES.txt` together with `build_toolchain.sh`.
