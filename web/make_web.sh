#!/bin/zsh
# web/make_web.sh : the offline builder page from a finished build (run after ../build.sh):
#   find_streams.js (jsc) -> make_payload.py -> make_html.py -> test_jsc.js (must print RESULT OK 6262bcf1..)
# needs: PY (python3), JSC (default macOS JavaScriptCore), the build's app + the extracted stock apps + the two UPDs.
set -e
set -o pipefail
W=${0:A:h}; R="$W/.."
PY=${PY:-python3}
JSC=${JSC:-/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc}
APP="$R/out/xdj700_app.bin"
A="$R/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
M="$R/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
T=$(mktemp -d)
"$JSC" "$W/wb_core.js" "$W/find_streams.js" -- "$APP" "$A" > "$T/streams.txt"
"$PY" -I "$W/make_payload.py" "$APP" "$A" "$M" "$T/payload.bin" "$T/streams.txt"
"$PY" -I "$W/make_html.py" "$T/payload.bin" "$W/xdj700_2.0_evo_firmware_builder.html"
"$JSC" "$W/wb_core.js" "$W/test_jsc.js" -- "$R/firmware/XDJ700.UPD" "$R/firmware/XDJ1KMK2.UPD" "$T/payload.bin" | tee "$T/test.txt"
grep -q 'RESULT OK 6262bcf1d3729a88c6d1c9413d83a1fa2ea79fc9bb526e305ccd37aab75caa58' "$T/test.txt"
echo "make_web.sh: web/xdj700_2.0_evo_firmware_builder.html OK"
