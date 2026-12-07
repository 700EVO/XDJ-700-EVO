#!/bin/zsh
# lib/bin/build.sh : build lzss_enc and c6xdis_raw from their sources into lib/bin (no binaries are
# shipped; Combined make.sh runs this first). The outputs of both are deterministic, so the firmware build is byte
# identical with any C compiler. c6xdis_raw links the C66x instruction decoder of the cdj-nxs2 emulator, shipped in
# lib/third_party/cdj-nxs2-c6x (GPL-2.0-or-later, its binutils/ tables GPL-3.0-or-later; THIRD_PARTY/README.md);
# CDJ_C6X may point to another copy.
# --force rebuilds even when the binaries exist.
set -e
HERE=${0:A:h}
C6=${CDJ_C6X:-$HERE/../third_party/cdj-nxs2-c6x}
if [ "$1" = --force ] || [ ! -x "$HERE/lzss_enc" ]; then
  cc -O2 -o "$HERE/lzss_enc" "$HERE/lzss_enc.c"; echo "lib/bin: lzss_enc built"
fi
if [ "$1" = --force ] || [ ! -x "$HERE/c6xdis_raw" ]; then
  [ -f "$C6/c66x_decode.c" ] || { echo "lib/bin/build.sh: no $C6/c66x_decode.c (lib/third_party/cdj-nxs2-c6x missing?)" >&2; exit 1; }
  cc -O2 -I"$C6" -o "$HERE/c6xdis_raw" "$HERE/c6xdis_raw.c" "$C6/c66x_decode.c"; echo "lib/bin: c6xdis_raw built"
fi
