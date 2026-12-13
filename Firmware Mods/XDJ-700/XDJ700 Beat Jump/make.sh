#!/bin/zsh
# Rebuild and verify the XDJ-700 v1.15 HOT CUE / BEAT JUMP mod.
set -e
HERE=${0:A:h}
ROOT="$HERE/../../.."
PY=${PY:-python3}
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
APPMK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
OUT="$HERE/build"
mkdir -p "$OUT"
# stage 1: HOT CUE / BEAT JUMP mod (pads + toggle)
"$PY" -I "$HERE/src/build_mod.py" "$APP700" "$APPMK2" "$OUT/xdj700_app_beatjump.bin"
(cd "$HERE/src" && "$PY" -I verify_mod.py "$APP700" "$APPMK2" "$OUT/xdj700_app_beatjump.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_loader.py "$APP700" "$OUT/xdj700_app_beatjump.bin" | tail -1)
# stage 2: BEAT JUMP page 2 (8/16/32; page 1 = stage 1's 1/2/4) with the CDJ-3000-style [1 | 2] page button on the
# PERFORM screen (BEAT JUMP mode only), settings record byte 7 bit 7, jump table x8; chains onto stage 1
# (no UTILITY row)
"$PY" -I "$HERE/src/build_range.py" "$OUT/xdj700_app_beatjump.bin" "$OUT/xdj700_app_bj_range.bin" "$APP700" "$APPMK2"
(cd "$HERE/src" && "$PY" -I verify_range.py "$OUT/xdj700_app_beatjump.bin" "$OUT/xdj700_app_bj_range.bin" "$APP700" "$APPMK2" | tail -1)
# the pads whose jump is not buffered yet: greyed (rg_grey / bj_avail, part of stage 2)
(cd "$HERE/src" && "$PY" -I verify_grey.py "$OUT/xdj700_app_bj_range.bin" | tail -1)
# stage 3: the 1-beat jump arrow buttons beside the phase meter on the main screen (chains onto stage 2)
"$PY" -I "$HERE/src/build_arrows.py" "$OUT/xdj700_app_bj_range.bin" "$OUT/xdj700_app_bj_arrows.bin" "$APP700" "$APPMK2"
(cd "$HERE/src" && "$PY" -I verify_arrows.py "$OUT/xdj700_app_bj_range.bin" "$OUT/xdj700_app_bj_arrows.bin" | tail -1)
"$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$OUT/xdj700_app_bj_arrows.bin" "$OUT/XDJ700M.UPD"
"$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_bj_arrows.bin" "$LZ" | tail -1
shasum -a 256 "$OUT/XDJ700M.UPD"
