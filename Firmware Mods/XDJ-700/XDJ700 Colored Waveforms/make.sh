#!/bin/zsh
# Rebuild + test the XDJ-700 v1.15 RGB-waveform firmware (separate from the beat-jump mod).
#   stage 1  build_rgb.py       detail waveform RGB cave (reads the stock BLUE/RGB byte of the device settings); BLUE:
#                               the MK2's blue background gradient (also stage 4 for PERFORM, stage 3 the MK2's blue overview)
#   stage 2  build_toggle.py    WAVEFORM COLOR getter/setter (the setter calls the stock MK2-style routine FUN_08cfac26,
#                               so the choice is saved to DEVSETTING.DAT on the stick and follows stick imports) + the
#                               two 3Band clamp fixes; the UTILITY menu stays stock
#   stage 3  build_overview.py  overview RGB (transplanted MK2 PWV4 conversion)
#   stage 4  build_perform.py   PERFORM-screen waveform RGB: its entry / finish / config (cave 0x080fe020); the drawing is
#                               stage 1's ONE shared RGB body in the far page (+0x1800), the detail's too
#   stage 5  build_2ex.py       the .2EX self-loader: dead code (its fopen hook would crash the DB server in 3Band), kept only
#                               as a page reservation; the 3-band tags come from stage 6
#   stage 6  build_link.py      colour for every track load (LINK, and own USB through the own dbserver): ask the source's
#                               dbserver for PWV5/PWV4 (RGB) and PWV7/PWV6 (3-band) with 0x2c04 requests -> MYLIST (the RGB
#                               renderers reach it through findtag in build_rgb.py).  LINK_SEPMSG=1 (default) does it as the
#                               XDJ-1000MK2, in separate waveform-task messages: the detail colour PWV5 / PWV7 in its own
#                               0x433 before the blue detail, the overview's PWV4 / PWV6 inside the deck's 0x4b3; the cue
#                               request 0x3ff is stock; a colour change of the loaded track asks again (wf_retrig).
#                               linklayout.py = the tag list's two groups; LINK_SEPMSG=0 = the one-list fetch in the 0x2b04
#                               wrapper.  Also LINK TRACK SETTINGS: the MK2's per-source DEVSETTING sync + a load latch: a
#                               LINK track is drawn with its source media's WAVEFORM COLOR / PLAYHEAD POSITION
#   stage 7  build_mysettings.py BROWSE > MENU > MY SETTINGS > [WAVEFORM COLOR] > MONO / RGB / 3BAND, a sub-list like the
#                               stock BACKGROUND COLOR one (and the MK2's); uses the stage-2 getter/setter, through the one MY
#                               SETTINGS engine (../lib/xdjtools/ms_engine.py, shared with the Tweaks and Combined builds);
#                               browsing a LINK player's stick writes that stick
#   tests    verify_rgb.py (detail+perform, --mutate), verify_band3.py (detail+perform), verify_overview.py, verify_overview_band3.py,
#            verify_toggle.py, verify_link.py (a LINK_SEPMSG=1 app: verify_link_sep.py + link_flow_model.py +
#            verify_anlzfix.py, the dbserver ANLZ tag cache fix; --mutate: the
#            planted faults, ~8 min), ../lib/xdjtools/verify_myrows.py (SH-4 interpreter), verify_mode_byte.py, verify_blue.py
#            (wiring); (LINK_C2) verify_c2init.py --mutate and the fetch / renderer suites in the C2 state
#            (--c2); then pack + verify the UPD
#   LINK_C2  = C2-lite, default 1 (linklayout.py): colour detail to the stock 60:00 stop (RGB and 3Band)
#            from ONE 0x420000 block of the edbmalloc pool taken at boot (c2_init, the boot pool word 0x08cb8970), else the
#            C1 layout as built; + the tag guard on the stock dbserver's tag read (a dry pool -> no tag, not a freeze).
#            LINK_C2=0 builds the C1 layout.  LINK_C2_READOUT=1 = a TEST build (refused here)
set -e
set -o pipefail
HERE=${0:A:h}
# LINK_C2_READOUT (the pool readout in UTILITY > VERSION No.) is a TEST knob: never into build/
[ "${LINK_C2_READOUT:-0}" = 0 ] || { echo "make.sh: LINK_C2_READOUT=1 is a test build (never in build/): build it into a scratch folder" >&2; exit 1; }
ROOT="$HERE/../../.."
PY=${PY:-python3}
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
APPMK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
OUT="$HERE/build"
mkdir -p "$OUT"
"$PY" -I "$HERE/src/build_rgb.py" "$APP700" "$OUT/_s1.bin" | head -1
"$PY" -I "$HERE/src/build_toggle.py" "$OUT/_s1.bin" "$OUT/_s2.bin" | head -1
"$PY" -I "$HERE/src/build_overview.py" "$OUT/_s2.bin" "$OUT/_s3.bin" "$APPMK2" | head -1
"$PY" -I "$HERE/src/build_perform.py" "$OUT/_s3.bin" "$OUT/_s4.bin" | head -1
"$PY" -I "$HERE/src/build_2ex.py" "$OUT/_s4.bin" "$OUT/_s5.bin" | head -1
"$PY" -I "$HERE/src/build_link.py" "$OUT/_s5.bin" "$OUT/_s6.bin" | head -1
"$PY" -I "$HERE/src/build_mysettings.py" "$OUT/_s6.bin" "$OUT/xdj700_app_rgb.bin" | head -1
rm -f "$OUT/_s1.bin" "$OUT/_s2.bin" "$OUT/_s3.bin" "$OUT/_s4.bin" "$OUT/_s5.bin" "$OUT/_s6.bin"
(cd "$HERE/src" && "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_band3.py "$OUT/xdj700_app_rgb.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_band3.py "$OUT/xdj700_app_rgb.bin" perform | tail -1)
(cd "$HERE/src" && "$PY" -I verify_overview.py "$OUT/xdj700_app_rgb.bin" "$APPMK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_overview_band3.py "$OUT/xdj700_app_rgb.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" perform | tail -1)
# twelve planted mutants of the per-screen entries / configs, the shared body and blue_fast
(cd "$HERE/src" && "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" --mutate | tail -1)
(cd "$HERE/src" && "$PY" -I verify_blue.py "$OUT/xdj700_app_rgb.bin" "$APP700" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_toggle.py "$OUT/xdj700_app_rgb.bin" "$OUT/_s2.bin.syms.json" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_link.py "$OUT/xdj700_app_rgb.bin" | tail -1)
# the dbserver ANLZ tag cache fix (build_link.py LINK_ANLZFIX, default 1 in a LINK_SEPMSG=1 build):
# verify_link.py runs verify_anlzfix.py already; here it must be in the image unless a knob turned it off
[ "${LINK_ANLZFIX:-1}" = 1 ] && [ "${LINK_SEPMSG:-1}" = 1 ] && (cd "$HERE/src" && "$PY" -I verify_anlzfix.py "$OUT/xdj700_app_rgb.bin" --require | tail -1)
# LINK_C2 (C2-lite, linklayout.py; default 1 with LINK_C1 / LINK_SEPMSG): c2_init, the patch table and
# the tag guard (+ 15 planted mutants), then the fetch and renderer suites again in the C2 state (--c2: the image as
# c2_init leaves it on the player: the detail slot and both private copies in the pool block, 60:00 caps / rooms)
if [ "${LINK_C2:-1}" = 1 ] && [ "${LINK_C1:-1}" = 1 ] && [ "${LINK_SEPMSG:-1}" = 1 ]; then
  (cd "$HERE/src" && "$PY" -I verify_c2init.py "$OUT/xdj700_app_rgb.bin" --mutate | grep -v '^    ' | tail -2)
  (cd "$HERE/src" && "$PY" -I verify_link.py "$OUT/xdj700_app_rgb.bin" --c2 | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" --c2 | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" perform --c2 | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_band3.py "$OUT/xdj700_app_rgb.bin" --c2 | tail -1)
  (cd "$HERE/src" && "$PY" -I verify_band3.py "$OUT/xdj700_app_rgb.bin" perform --c2 | tail -1)
fi
"$PY" -I "$HERE/../lib/xdjtools/verify_myrows.py" "$OUT/xdj700_app_rgb.bin" "$OUT/xdj700_app_rgb.bin.syms.json" | tail -1
(cd "$HERE/src" && "$PY" -I verify_mode_byte.py "$OUT/xdj700_app_rgb.bin" | tail -1)
# LINK track settings: sync + load latch (build_link.py), the readers on TRKCOLP; the renderers with TRKCOL driving
(cd "$HERE/src" && "$PY" -I verify_linkset.py "$OUT/xdj700_app_rgb.bin" --mutate | tail -2)
(cd "$HERE/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" | tail -1)
(cd "$HERE/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_band3.py "$OUT/xdj700_app_rgb.bin" | tail -1)
(cd "$HERE/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_band3.py "$OUT/xdj700_app_rgb.bin" perform | tail -1)
(cd "$HERE/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_overview.py "$OUT/xdj700_app_rgb.bin" "$APPMK2" | tail -1)
(cd "$HERE/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_overview_band3.py "$OUT/xdj700_app_rgb.bin" | tail -1)
(cd "$HERE/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_rgb.py "$OUT/xdj700_app_rgb.bin" perform | tail -1)
"$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$OUT/xdj700_app_rgb.bin" "$OUT/XDJ700M.UPD"
"$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_rgb.bin" "$LZ" | tail -3
shasum -a 256 "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_rgb.bin"
