#!/bin/zsh
# Chain test: this project's stage on the Combined build's OWN stage 16 output, as
# the Combined make.sh runs it (stage 17), with the Tweaks addresses from the Combined stages' symbols (SC_TW_*:
# build_shortcut.py fails when its own code search finds something else or nothing), then this project's verifiers on
# it, and a byte compare with the Combined build's stage 17.
# It copies no other stage and packs no UPD (the Combined build's own UPD is the one to test). Build the Combined
# (full) first: it writes the stages read here.
#   CHAIN_STAGES  the Combined stages folder (default: ../../XDJ700 Combined/build/stages)
#   CHAIN_OUT     where the stage is written (default: ../build/chain)
set -e
set -o pipefail
HERE=${0:A:h}
ROOT="$HERE/../../../.."
PY=${PY:-python3}   # (needs Pillow: rb_art)
[ -x "$PY" ] || PY=python3
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
MK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
RUBY="$ROOT/firmware/extracted/ruby_3band_app.bin"
SC="$HERE/.."
S=${CHAIN_STAGES:-"$SC/../XDJ700 Combined/build/stages"}
OUT=${CHAIN_OUT:-"$SC/build/chain"}
TWSYM() { "$PY" -I -c 'import json, sys; print(hex(json.load(open(sys.argv[1]))[sys.argv[2]]))' "$1" "$2" }
TWLBL() { "$PY" -I -c 'import json, sys; print(hex(json.load(open(sys.argv[1]))["labels"][sys.argv[2]]))' "$1" "$2" }
for f in s16_mysettings.bin s17_shortcut.bin s01_hotcue.bin.syms.json s10_phasemeter.bin.syms.json s11_qbv.bin.syms.json \
         s12_wcp.bin.syms.json; do
  [ -f "$S/$f" ] || { echo "chain_test: $S/$f is missing: build the Combined (full) first" >&2; exit 2; }
done
mkdir -p "$OUT"
# the Combined build's RAM map (its make.sh exports these before stage 17)
export HOTCUE_CLONE_BASE=0x093c0000 HOTCUE_CLONE_END=0x09400000 RGB_RGBBUF=0x09300000 FILTER_RAM_END=0x09300000
FINAL="$OUT/s17_shortcut.bin"

echo "== Shortcut Screen on the Combined stage 16 (the Tweaks addresses from the stages' symbols)"
SC_TW_PMS=$(TWSYM "$S/s10_phasemeter.bin.syms.json" PMS) SC_TW_AUTOLD=$(TWSYM "$S/s01_hotcue.bin.syms.json" AUTOLD) \
SC_TW_QV=$(TWSYM "$S/s11_qbv.bin.syms.json" QV) SC_TW_WS=$(TWSYM "$S/s12_wcp.bin.syms.json" WS) \
SC_TW_WP_SET=$(TWLBL "$S/s12_wcp.bin.syms.json" wp_set) \
    "$PY" -I "$SC/src/build_shortcut.py" "$S/s16_mysettings.bin" "$FINAL" "$MK2" "$RUBY" | head -1

echo "== Shortcut Screen checks (as the Combined make.sh runs them)"
(cd "$SC/src" && "$PY" -I verify_panel.py "$S/s16_mysettings.bin" "$FINAL" "$MK2" "$RUBY" | tail -1)
(cd "$SC/src" && "$PY" -I verify_mode.py "$S/s16_mysettings.bin" "$FINAL" "$MK2" | tail -1)
(cd "$SC/src" && "$PY" -I verify_touch.py "$FINAL" | tail -1)
(cd "$SC/src" && "$PY" -I verify_matching.py "$FINAL" "$APP700" | tail -1)

echo "== against the Combined build's stage 17"
if cmp -s "$FINAL" "$S/s17_shortcut.bin"; then
  echo "  identical to $S:t/s17_shortcut.bin"
else
  echo "  DIFFERENT from the Combined build's stage 17: this project changed since that build (rebuild the Combined)"
fi
shasum -a 256 "$FINAL"
