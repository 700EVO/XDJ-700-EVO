#!/bin/zsh
# XDJ-700 v1.15 TRACK FILTER: the XDJ-1000MK2's TRACK FILTER (docs/findings.md, README.md).
#   src/build_filter.py   stage A, the core: a FILTER key in the top bar (src/nav_art.py: BROWSE / TAG LIST / INFO /
#                         MENU narrowed to 118, FILTER after MENU with the group's rounded end, PERFORM stock;
#                         FILTER_PERFORM=narrow: PERFORM narrowed too; lit green only while the funnel shows, i.e. the
#                         filter on in the track list on the browse screen (FILTER_KEY_LIT=never: no green);
#                         a tap = filter
#                         on / off in a track list ([TRACK], a playlist, ...: the MK2's short press of TRACK FILTER), the
#                         list requested again and redrawn in place, the header's funnel + "[ n]", the filter switched off
#                         in the server on the way out; a long press = the TRACK FILTER screen (stage B); a track loaded from the
#                         filtered list = the selected one (the MK2's offset mapping in the load handler)
#   src/verify_tap.py     the FILTER key's logic on the interpreter (the tap at any time, the lists it filters, the
#                         filter going on when a track list shows, off on the way out, the key following the server)
#   src/verify_info.py    the MY TAG info view on the interpreter (every tag of every column, grey; white = on in a
#                         ticked column, as the MK2's; its ticks shown only)
#   src/verify_touch.py   the screens' touch model as the CDJ-2000NXS2's (every tile acts at the press, the
#                         stars drag, the column tabs' whole tab), the key strip and the BPM / +-% keypad (the MK2's,
#                         in its blue), the button states that can be reached
#   src/verify_strips.py  the MY TAG page's / info view's frames cut into strips (the shared
#                         unpack buffer is 136 KB instead of 330 KB): the panels against the MK2's, the refresh's node
#                         indices, the pixels, the lookup, the GUI loader's objects, a render against the whole frames
#   src/build_screen.py   stage B, the TRACK FILTER screens: the MK2's BPM KEY page (BPM +-%, KEY, RATING, COLOR, RESET,
#                         MASTER PLAYER, UI mode 11, opened by the FILTER key's long press), its MY TAG page (12) and
#                         that page's info view (13)
# Independent of the other projects: the chain starts from the stock app; in the Combined build it can go after any
# stage (the hooks it takes are taken as found, the Shortcut Screen's screen mode kept). The original firmware and other
# projects' outputs are never modified.
#   FILTER_TEST=1  also build build/test/filter_testopen.bin: stage B with FILTER_TEST_OPEN=1 (VARS+8 = 1 over gdb
#                  opens the screen at the UI task's next message)
set -e
set -o pipefail
HERE=${0:A:h}
ROOT="$HERE/../../.."
PY=${PY:-python3}
[ -x "$PY" ] || PY=python3
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
APPMK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
OUT="$HERE/build"
S="$OUT/stages"
mkdir -p "$S"
rm -rf "$OUT/core"
echo "== A: the core, the FILTER key"
"$PY" -I "$HERE/src/build_filter.py" "$APP700" "$S/a_core.bin" "$APPMK2" | tail -1
echo "== B: the TRACK FILTER screen"
"$PY" -I "$HERE/src/build_screen.py" "$S/a_core.bin" "$OUT/filter.bin" "$APPMK2" "$S/a_core.bin.syms.json" | tail -2
"$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$OUT/filter.bin" "$OUT/XDJ700M.UPD"
"$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$OUT/filter.bin" "$LZ" | tail -1
(cd "$HERE/src" && "$PY" -I verify_tap.py "$OUT/filter.bin" "$S/a_core.bin.syms.json" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_info.py "$OUT/filter.bin" "$OUT/filter.bin.syms.json" | tail -1)
# the NXS2's touch model, the key strip, the numeric keypad, the reachable button states
(cd "$HERE/src" && "$PY" -I verify_touch.py "$OUT/filter.bin" "$OUT/filter.bin.syms.json" | tail -1)
# the MY TAG / info view frames as strips: nodes, census, pixels, lookup, GUI loader, render
(cd "$HERE/src" && "$PY" -I verify_strips.py "$OUT/filter.bin" "$OUT/filter.bin.syms.json" "$APPMK2" | tail -1)
shasum -a 256 "$OUT/XDJ700M.UPD"
if [ "$FILTER_TEST" = 1 ]; then
  mkdir -p "$OUT/test"
  FILTER_TEST_OPEN=1 "$PY" -I "$HERE/src/build_screen.py" "$S/a_core.bin" "$OUT/test/filter_testopen.bin" "$APPMK2" \
      "$S/a_core.bin.syms.json" | tail -1
fi
