#!/bin/zsh
# run_host_test.sh [<file.flac | .m4a | .aif | .wav>... [--refuse <file>...]] : src/cpudec/vfile.c (CD_LOSSLESS) + the
# libFLAC subset + Apple's ALAC decoder on the host (references: libFLAC; macOS afconvert for ALAC and 24-bit PCM; a
# 24-bit AIFC sowt through an in24 copy: CoreAudio reads sowt as 16 bit).
# Always first: test_vfile --cases (the open verdicts) on the lossless build and, with vfile.c built without
# CD_LOSSLESS, test_vfile_pcm --cases --pcm; hostmem.c gives both a malloc budget (no-memory cases).
set -e
H=${0:A:h}; S=$H/../../src/cpudec; F=$H/../../src/flacdsp; O=${TMPDIR:-/tmp}/cpudec_host; mkdir -p $O $O/pcm; rm -f $O/*.o(N) $O/pcm/*.o(N)
SRC=(bitmath bitreader cpu crc fixed float format lpc md5 memory stream_decoder)
for f in $SRC; do cc -O2 -w -DHAVE_CONFIG_H -I$H/../flacdsp/host -I$F/libFLAC/include -I$F/libFLAC/src/include -I$F/libFLAC/src -c $F/libFLAC/src/$f.c -o $O/$f.o; done
for f in ag_dec dp_dec matrix_dec ALACBitUtilities alac_decoder; do cc -O2 -w -I$F/alac -c $F/alac/$f.c -o $O/alac_$f.o; done
cc -O2 -Wall -Wextra -DHAVE_CONFIG_H -DCD_LOSSLESS -I$H/../flacdsp/host -I$S -I$F/alac -I$F/libFLAC/include -c $S/vfile.c -o $O/vfile.o
cc -O2 -Wall -DHAVE_CONFIG_H -I$H/../flacdsp/host -I$S -I$F/libFLAC/include -c $H/test_vfile.c -o $O/test_vfile.o
cc -O2 -Wall -Wextra -c $H/hostmem.c -o $O/hostmem.o
cc -o $O/test_vfile $O/*.o
cc -O2 -Wall -Wextra -DHAVE_CONFIG_H -I$H/../flacdsp/host -I$S -I$F/libFLAC/include -c $S/vfile.c -o $O/pcm/vfile.o
cc -o $O/test_vfile_pcm $O/pcm/vfile.o $O/test_vfile.o $O/hostmem.o $O/${^SRC}.o $O/alac_*.o
$O/test_vfile --cases
$O/test_vfile_pcm --cases --pcm
if (( $# )); then $O/test_vfile "$@"; fi
