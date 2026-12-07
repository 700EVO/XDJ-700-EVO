#!/bin/zsh
# run_census.sh <tag> <kernel>: boot, load the test track, press hot cue pads (incl. recording a 4th cue), log every SH4 read
# (RWATCHU) and store (SWATCHU) of the MidManager ctx and the audio buffer area, once per (pc, ea).
set -u
cd "${CENSUS_WORK:-$(mktemp -d)}"
PY="$(cat pypath)"
tag=$1; kernel=$2
export CDJ_RWATCH_UNIQ=1 CDJ_RWATCH=${RANGES:-0x09d24340+0xb1c,0x09d2c000+0x5000} CDJ_SWATCH=${RANGES:-0x09d24340+0xb1c,0x09d2c000+0x5000}
"$PY" -I emu/drive_hc8.py "$kernel" emu/$tag "wait 30; mark BOOTED; key 0x13:0x04:300; wait 10; key 0x0e:1:0:rot; wait 2; key 0x0e:1:0:rot; wait 2; mark LOAD; key 0x11:0x01:300; wait 12; key 0x11:0x01:300; wait 12; tap 712 38; wait 4; mark PA; tap 156 263; wait 5; mark PB; tap 240 263; wait 5; mark PC; tap 324 263; wait 5; mark PD; tap 408 263; wait 5; mark PA2; tap 156 263; wait 5; mark PD2; tap 408 263; wait 5; mark PC2; tap 324 263; wait 5; mark PAUSE; key 0x0d:0x01:300; wait 4; mark PLAY; key 0x0d:0x01:300; wait 4; shot end; mark END" > emu/$tag.out 2>&1
echo "DONE $tag" >> emu/$tag.out
