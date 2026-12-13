#!/usr/bin/env bash
# build_toolchain.sh - build the two bare-metal cross toolchains the firmware build uses.
#
#   sh-elf     binutils 2.43 + GCC 14.2.0  (C only, the SH-4 main CPU code)
#   tic6x-elf  binutils 2.42 + GCC 13.3.0  (C only, the C674x DSP code, with libgcc)
#
# Usage:   ./build_toolchain.sh <sh-elf | tic6x-elf | all> <output dir>
# Result:  <output dir>/<target>/{bin,lib,libexec,<target>}
#
# The trees are configured for --prefix=/opt/xdj700-toolchain/<target>, but they are relocatable:
# the compiler drivers find cc1, as and ld relative to their own location, so the result can live
# in any folder (point the build scripts at <output dir>/<target>/bin). Nothing is installed into
# /opt: "make install-strip" writes into a staging directory (DESTDIR), which is then moved to
# the output directory. No root rights are needed.
#
# Sources: official GNU release tarballs plus the GMP / MPFR / MPC / ISL versions that GCC's own
# contrib/download_prerequisites names (they are built inside the GCC tree and linked statically).
# A missing tarball is downloaded; every tarball is checked against the SHA-256 below.
#
# Environment (all optional):
#   SRC_DIR    where the tarballs are kept         (default: <script dir>/src)
#   BUILD_DIR  scratch build directory             (default: /tmp/xdj700-tc; wiped per target)
#   KEEP_BUILD "yes": keep <BUILD_DIR>/<target> after the build (it must not exist beforehand)
#   JOBS       parallel make jobs                  (default: number of CPUs)
#   LIBGCC     "yes" / "no": also build libgcc     (default: tic6x-elf yes, sh-elf no - the SH
#              code brings its own runtime helpers and links with -nostdlib, the DSP code links
#              libgcc.a)
#
# Host requirements: a C/C++ compiler (Apple clang or GCC), make, m4, curl or wget, a tar that
# unpacks .xz / .bz2 / .gz, and the zlib development files (GCC uses the system zlib, --with-system-zlib). On macOS the
# Xcode command line tools are enough. A build takes about 5 to 60 minutes per target, depending on the machine.

set -euo pipefail

# ---- versions, download locations and checksums -------------------------------------------------
GNU=https://ftp.gnu.org/gnu
INFRA=https://gcc.gnu.org/pub/gcc/infrastructure

sha256_of() {   # expected SHA-256 of a tarball
    case "$1" in
        binutils-2.42.tar.xz) echo f6e4d41fd5fc778b06b7891457b3620da5ecea1006c6a4a41ae998109f85a800 ;;
        binutils-2.43.tar.xz) echo b53606f443ac8f01d1d5fc9c39497f2af322d99e14cea5c0b4b124d630379365 ;;
        gcc-13.3.0.tar.xz)    echo 0845e9621c9543a13f484e94584a49ffc0129970e9914624235fc1d061a0c083 ;;
        gcc-14.2.0.tar.xz)    echo a7b39bc69cbf9e25826c5a60ab26477001f7c08d85cec04bc0e29cabed6f3cc9 ;;
        gmp-6.2.1.tar.bz2)    echo eae9326beb4158c386e39a356818031bd28f3124cf915f8c5b1dc4c7a36b4d7c ;;
        mpfr-4.1.0.tar.bz2)   echo feced2d430dd5a97805fa289fed3fc8ff2b094c02d05287fd6133e7f1f0ec926 ;;
        mpc-1.2.1.tar.gz)     echo 17503d2c395dfcf106b622dc142683c1199431d095367c6aacba6eec30340459 ;;
        isl-0.24.tar.bz2)     echo fcf78dd9656c10eb8cf9fbd5f59a0b6b01386205fe1934b3b287a0a1898145c0 ;;
        *) echo "unknown tarball $1" >&2; exit 1 ;;
    esac
}

url_of() {      # download location of a tarball
    case "$1" in
        binutils-*) echo "$GNU/binutils/$1" ;;
        gcc-*)      local v=${1#gcc-}; v=${v%.tar.xz}; echo "$GNU/gcc/gcc-$v/$1" ;;
        *)          echo "$INFRA/$1" ;;
    esac
}

# the prerequisites GCC 13.3.0 and 14.2.0 name in contrib/download_prerequisites (same for both)
PREREQS="gmp-6.2.1.tar.bz2 mpfr-4.1.0.tar.bz2 mpc-1.2.1.tar.gz isl-0.24.tar.bz2"

# per target: binutils version, GCC version, libgcc default
binutils_of() { case "$1" in sh-elf) echo 2.43 ;; tic6x-elf) echo 2.42 ;; esac; }
gcc_of()      { case "$1" in sh-elf) echo 14.2.0 ;; tic6x-elf) echo 13.3.0 ;; esac; }
libgcc_of()   { case "$1" in sh-elf) echo no ;; tic6x-elf) echo yes ;; esac; }

# ---- arguments -----------------------------------------------------------------------------------
if [ $# -ne 2 ]; then
    echo "usage: $0 <sh-elf | tic6x-elf | all> <output dir>" >&2
    exit 2
fi
case "$1" in
    sh-elf|tic6x-elf) TARGETS=$1 ;;
    all)              TARGETS="sh-elf tic6x-elf" ;;
    *) echo "unknown target '$1' (sh-elf, tic6x-elf or all)" >&2; exit 2 ;;
esac
mkdir -p "$2"
OUT=$(cd "$2" && pwd)

HERE=$(cd "$(dirname "$0")" && pwd)
SRC_DIR=${SRC_DIR:-$HERE/src}
BUILD_DIR=${BUILD_DIR:-/tmp/xdj700-tc}
mkdir -p "$SRC_DIR"
SRC_DIR=$(cd "$SRC_DIR" && pwd)

if [ -z "${JOBS:-}" ]; then
    JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)
fi

# A clean environment: on macOS only the system tools (no Homebrew / MacPorts libraries can slip
# into the binaries), and no compiler search paths from the caller's shell.
if [ "$(uname -s)" = Darwin ]; then
    export PATH=/usr/bin:/bin:/usr/sbin:/sbin
fi
unset CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH LIBRARY_PATH GCC_EXEC_PREFIX \
      CFLAGS CXXFLAGS CPPFLAGS LDFLAGS || true
export LC_ALL=C
# No documentation is built or installed: every make below gets MAKEINFO=true, so a missing
# makeinfo does not stop the build when the unpacked .texi files look newer than the .info files.

# ---- helpers -------------------------------------------------------------------------------------
sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

fetch() {       # make sure $SRC_DIR/$1 exists and has the right checksum
    local f=$1 want got
    want=$(sha256_of "$f")
    if [ ! -f "$SRC_DIR/$f" ]; then
        echo ">>> downloading $(url_of "$f")"
        if command -v curl >/dev/null 2>&1; then
            curl -fL --retry 3 -o "$SRC_DIR/$f.part" "$(url_of "$f")"
        else
            wget -O "$SRC_DIR/$f.part" "$(url_of "$f")"
        fi
        mv "$SRC_DIR/$f.part" "$SRC_DIR/$f"
    fi
    got=$(sha256 "$SRC_DIR/$f")
    if [ "$got" != "$want" ]; then
        echo "checksum mismatch for $f: $got (expected $want)" >&2
        exit 1
    fi
    echo ">>> $f: sha256 OK"
}

unpack() {      # unpack $SRC_DIR/$1 into the current directory (tar detects the compression)
    tar -xf "$SRC_DIR/$1"
}

# ---- one target ----------------------------------------------------------------------------------
build_target() {
    local t=$1
    local bv gv want_libgcc prefix work stage
    bv=$(binutils_of "$t")
    gv=$(gcc_of "$t")
    want_libgcc=${LIBGCC:-$(libgcc_of "$t")}
    prefix=/opt/xdj700-toolchain/$t
    work=$BUILD_DIR/$t
    stage=$work/stage

    [ ! -e "$OUT/$t" ] || { echo "$OUT/$t already exists: move it away first" >&2; exit 1; }
    echo "=== $t: binutils $bv + GCC $gv (libgcc: $want_libgcc), $JOBS jobs, build in $work"
    for f in binutils-$bv.tar.xz gcc-$gv.tar.xz $PREREQS; do fetch "$f"; done

    if [ "${KEEP_BUILD:-no}" = yes ]; then
        [ ! -e "$work" ] || { echo "$work exists (KEEP_BUILD=yes): move it away first" >&2; exit 1; }
    else
        rm -rf "$work"
    fi
    mkdir -p "$work"
    cd "$work"
    unpack binutils-$bv.tar.xz
    unpack gcc-$gv.tar.xz
    # GMP / MPFR / MPC / ISL inside the GCC tree, the way contrib/download_prerequisites links them
    for f in $PREREQS; do
        unpack "$f"
        local d=${f%.tar.*}
        ln -s "../$d" "gcc-$gv/${d%-*}"
    done

    # The source trees are referred to by RELATIVE paths (../binutils-x/configure), so the file
    # names compiled into the tools (assertion messages) carry no absolute build path.

    # -- binutils ---------------------------------------------------------------------------------
    mkdir build-binutils
    cd build-binutils
    ../binutils-$bv/configure --target="$t" --prefix="$prefix" \
        --disable-nls --disable-werror --without-zstd --with-system-zlib
    make MAKEINFO=true -j"$JOBS"
    make MAKEINFO=true install-strip DESTDIR="$stage"
    cd ..

    # GCC's configure looks for <target>-as / -ld on PATH (it probes their features) and the
    # build of libgcc runs them: put the staged binutils first.
    export PATH="$stage$prefix/bin:$PATH"

    # -- GCC (the configure line of the original toolchains, only the prefix differs) -------------
    mkdir build-gcc
    cd build-gcc
    ../gcc-$gv/configure --target="$t" --prefix="$prefix" --enable-languages=c --without-headers \
        --with-newlib --disable-nls --disable-libssp --disable-shared --disable-threads \
        --disable-libquadmath --disable-libatomic --disable-libgomp --with-system-zlib
    make MAKEINFO=true -j"$JOBS" all-gcc
    make MAKEINFO=true install-strip-gcc DESTDIR="$stage"
    if [ "$want_libgcc" = yes ]; then
        make MAKEINFO=true -j"$JOBS" all-target-libgcc
        make MAKEINFO=true install-strip-target-libgcc DESTDIR="$stage"
    fi
    cd ..

    # -- tidy the staged tree ---------------------------------------------------------------------
    local root=$stage$prefix
    # target libraries: drop the debug sections (they only record the build directory)
    find "$root/lib/gcc" -type f \( -name '*.a' -o -name '*.o' \) \
        -exec "$root/bin/$t-strip" --strip-debug {} \;
    # documentation (info / man pages) and the empty include directory are not needed to build
    rm -rf "$root/share" "$root/include"
    # gprof (a profiler; binutils, with its own BSD licence) is never used by the build: not shipped
    rm -f "$root/bin/$t-gprof"

    [ ! -e "$OUT/$t" ] || { echo "$OUT/$t already exists: move it away first" >&2; exit 1; }
    mv "$root" "$OUT/$t"
    cd "$OUT"
    [ "${KEEP_BUILD:-no}" = yes ] || rm -rf "$work"
    echo "=== $t done: $OUT/$t"
    "$OUT/$t/bin/$t-gcc" --version | head -1
    "$OUT/$t/bin/$t-as" --version | head -1
}

for t in $TARGETS; do
    ( build_target "$t" )
done
