#!/bin/zsh
# build.sh - the whole build from this folder + the two user-supplied updates in firmware/ (README.md).
# 1. tools/extract.py: firmware/XDJ700.UPD + XDJ1KMK2.UPD -> the MAIN apps (hash-checked)
# 1b. lib/bin/build.sh: lzss_enc + c6xdis_raw from source
# 2. the standalone builds Combined's checks compare against (8 hot cues, Beat Jump, Filter)
# 3. XDJ700 Combined make.sh (the release build) -> copied to out/XDJ700M.UPD + out/xdj700_app.bin
set -e
set -o pipefail
R=${0:A:h}
export PY=${PY:-python3}
"$PY" -I "$R/tools/extract.py"
X="$R/Firmware Mods/XDJ-700"
zsh "$X/lib/bin/build.sh"     # lzss_enc + c6xdis_raw from source (every make below packs with lzss_enc)
for p in "XDJ700 8 hot cues (stock DSP)" "XDJ700 Beat Jump" "XDJ700 Filter"; do
  echo "######## $p"; (cd "$X/$p" && zsh make.sh)
done
cd "$X/XDJ700 Combined" && zsh make.sh dspcpuflac
# 4. the result against EXPECTED.sha256 (the expected XDJ-700 2.0 EVO Firmware 1.0.1 hashes)
B="$X/XDJ700 Combined/build/dspcpuflac"
O="$R/out"
mkdir -p "$O"
cp "$B/XDJ700M.UPD" "$O/XDJ700M.UPD"
cp "$B/xdj700_app_combined_dspcpuflac.bin" "$O/xdj700_app.bin"
shasum -a 256 "$O/XDJ700M.UPD" "$O/xdj700_app.bin"
if (cd "$O" && shasum -a 256 -c "$R/EXPECTED.sha256"); then echo "build.sh: OK - the checksums match XDJ-700 2.0 EVO Firmware 1.0.1"
else echo "build.sh: the checksums do NOT match XDJ-700 2.0 EVO Firmware 1.0.1 (EXPECTED.sha256) - do not install it" >&2; exit 1; fi
