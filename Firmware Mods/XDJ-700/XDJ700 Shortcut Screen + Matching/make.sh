#!/bin/zsh
# XDJ-700 v1.15 SHORTCUT SCREEN: the XDJ-1000MK2's quick-settings / browse launcher, as its own screen mode (as on the
# MK2): a long press of the REKORDBOX source button opens it, BACK returns to the screen it was opened from.
#   src/build_shortcut.py  the MK2's own SHORTCUT panel (108 nodes + a 3BAND WAVEFORM COLOR button + the PLAYHEAD
#                          option, in the media panel right of MY SETTINGS SAVE; 78 images behind an extended image lookup, stored compressed (src/img_lz.py) and
#                          unpacked into one shared buffer, the frame as 8 strips, segment buttons moved so they meet
#                          as on the MK2; a private copy of the 700 panel class) in the GUI's screen
#                          stack; screen 5 of the screen manager, display mode 24, UI mode 10; REKORDBOX / BACK on the
#                          key table; touch on the tiles (WAVEFORM COLOR, PLAYHEAD and the quick settings -> the Tweaks
#                          stages when present, MY SETTINGS LOAD / SAVE, SEARCH), the media name
#   src/wf_art.py          the WAVEFORM COLOR buttons MONO | RGB | 3BAND (MK2 + "Ruby" MK2 art)
#   src/ph_art.py          the PLAYHEAD label + button (MK2 label glyphs, HOT CUE / BEAT JUMP toggle)
#   src/mk2_font.py        the MK2's 11-px caption font, cut from its button images: 3BAND, MONO, CENTER, LEFT, WAVEFORM
#   src/rb_art.py          the rekordbox source button with a "- SHORTCUT" secondary label (its 4 stock images)
#   src/verify_panel.py    the firmware's GUI loader in the SH-4 emulator: stock objects, the panel, its nodes, the art,
#                          the lookup, an offline render drawn the 700's way against the MK2 panel
#   src/verify_mode.py     the firmware's key handling, mode mapping and screen manager driving the shortcut screen mode
#   src/verify_touch.py    the touch hook and the screen's refresh (tile states, WAVEFORM COLOR, PLAYHEAD, the quick
#                          settings, the launchers, the media name)
#   tools/chain_test.sh    (run separately, after the Combined build) this stage on the Combined build's own stage 16,
#                          the Tweaks addresses checked against its stages' symbols (SC_TW_*), the verifiers, a compare
#                          with its stage 17
#   src/verify_ctx.py      the page context picked as the XDJ-1000MK2 does: the rule by the
#                          mode left, the loaded track / the browse source against the MK2's own FUN_092ba8c4, the
#                          entry / re-entry / UPDATE_LIST picks
#   src/verify_catmask.py  the XDJ-1000MK2 browse category mask: the reader against the MK2's own
#                          FUN_0951a034, the record-call stubs, the LINK root-menu walk against a DB-client model and the
#                          MK2's own FUN_092a7344
# Standalone this builds on the STOCK app; in the Combined build it goes last (its tiles drive settings owned by
# Tweaks, Colored Waveforms and Beat Jump). The original firmwares and all other projects are never modified.
set -e
set -o pipefail
HERE=${0:A:h}
ROOT="$HERE/../../.."
PY=${PY:-python3}
[ -x "$PY" ] || PY=python3
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
APPMK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
APPRUBY="$ROOT/firmware/extracted/ruby_3band_app.bin"   # the 3BAND button art
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
OUT="$HERE/build"
mkdir -p "$OUT"
"$PY" -I "$HERE/src/build_shortcut.py" "$APP700" "$OUT/shortcut.bin" "$APPMK2" "$APPRUBY" | tail -2
(cd "$HERE/src" && "$PY" -I verify_panel.py "$APP700" "$OUT/shortcut.bin" "$APPMK2" "$APPRUBY" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_mode.py "$APP700" "$OUT/shortcut.bin" "$APPMK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_touch.py "$OUT/shortcut.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_ctx.py "$OUT/shortcut.bin" "$APPMK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_catmask.py "$OUT/shortcut.bin" "$APPMK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_matching.py "$OUT/shortcut.bin" "$APP700" | tail -1)
"$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$OUT/shortcut.bin" "$OUT/XDJ700M.UPD"
"$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$OUT/shortcut.bin" "$LZ" | tail -1
shasum -a 256 "$OUT/XDJ700M.UPD"
# The same stage on the Tweaks app (its build/xdj700_app_tweaks.bin, built by its own make.sh, read only): the quick
# settings (PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE) and PLAYHEAD then drive the Tweaks stages' settings.
TWAPP="$HERE/../XDJ700 Tweaks/build/xdj700_app_tweaks.bin"
if [ -f "$TWAPP" ]; then
  TW="$OUT/tweaks"
  mkdir -p "$TW"
  "$PY" -I "$HERE/src/build_shortcut.py" "$TWAPP" "$TW/shortcut_tweaks.bin" "$APPMK2" "$APPRUBY" | tail -2
  (cd "$HERE/src" && "$PY" -I verify_panel.py "$TWAPP" "$TW/shortcut_tweaks.bin" "$APPMK2" "$APPRUBY" | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_mode.py "$TWAPP" "$TW/shortcut_tweaks.bin" "$APPMK2" | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_touch.py "$TW/shortcut_tweaks.bin" | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_ctx.py "$TW/shortcut_tweaks.bin" "$APPMK2" | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_catmask.py "$TW/shortcut_tweaks.bin" "$APPMK2" | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_matching.py "$TW/shortcut_tweaks.bin" "$APP700" | tail -1)
  "$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$TW/shortcut_tweaks.bin" "$TW/XDJ700M.UPD"
  "$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$TW/XDJ700M.UPD" "$TW/shortcut_tweaks.bin" "$LZ" | tail -1
  shasum -a 256 "$TW/XDJ700M.UPD"
fi
