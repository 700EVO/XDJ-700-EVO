#!/bin/zsh
# XDJ-700 v1.15 "8 hot cues": HOT CUE COLOR stage + 8-hot-cue stage (4 pads + BANK GUI, LRU over the 3 DSP slots,
# stock-routed presses) chained on the STOCK app, packed into one UPD. Originals and other projects are never modified.
#   stage 1  ../XDJ700 Tweaks/src/build_hotcue.py  Utility rows HOT CUE COLOR + HOT CUE AUTO LOAD, MK2 colour model, saved
#            options (cave 0x080f6000..); the Tweaks project's copy is the one source of stage 1; TW_COLOURS_FROM_LIST=1:
#            its get_colours shows the colours stage 2 brings with every track's cue list, no reader of the ANLZ block
#            (stage 2 refuses a stage 1 with the reader)
#   stage 2  src/build_hc4.py     8 hot cues (cave 0x080fa000..0x080fc000, chained behind stage 1's accessor hook)
set -e
set -o pipefail
HERE=${0:A:h}
ROOT="$HERE/../../.."
PY=${PY:-python3}
[ -x "$PY" ] || PY=python3
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
MK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
TW="$HERE/../XDJ700 Tweaks"
OUT="$HERE/build"
mkdir -p "$OUT"
TW_COLOURS_FROM_LIST=1 "$PY" -I "$TW/src/build_hotcue.py" "$APP700" "$OUT/stage1_hotcue_color.bin" | tail -2
(cd "$HERE/src" && "$PY" -I verify_static.py "$APP700" "$OUT/stage1_hotcue_color.bin")
(cd "$TW/src" && TW_COLOURS_FROM_LIST=1 "$PY" -I verify_hotcue.py "$OUT/stage1_hotcue_color.bin" | tail -1)
"$PY" -I "$HERE/src/build_hc4.py" "$OUT/stage1_hotcue_color.bin" "$MK2" "$OUT/xdj700_app_8hotcues.bin" | tail -2
(cd "$HERE/src" && "$PY" -I verify_ov.py "$OUT/xdj700_app_8hotcues.bin" "$OUT/xdj700_app_8hotcues.bin.syms.json")
(cd "$HERE/src" && "$PY" -I verify_padstate.py "$OUT/xdj700_app_8hotcues.bin" "$OUT/xdj700_app_8hotcues.bin.syms.json" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_delete.py "$OUT/xdj700_app_8hotcues.bin" "$OUT/xdj700_app_8hotcues.bin.syms.json" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_ident.py "$OUT/xdj700_app_8hotcues.bin" "$OUT/xdj700_app_8hotcues.bin.syms.json" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_unpack.py "$OUT/xdj700_app_8hotcues.bin" "$OUT/xdj700_app_8hotcues.bin.syms.json" "$MK2" | tail -1)   # the MK2 pad look + bar checks
"$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$OUT/xdj700_app_8hotcues.bin" "$OUT/XDJ700M.UPD"
"$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_8hotcues.bin" "$LZ" | tail -2
shasum -a 256 "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_8hotcues.bin" | tee "$OUT/SHA256SUMS"
