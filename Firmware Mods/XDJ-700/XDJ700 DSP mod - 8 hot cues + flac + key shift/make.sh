#!/bin/zsh
# XDJ-700 v1.15 "8 Hot Cue Preload + Key Shift" (route B): all eight hot cues pre-rolled in the audio engine, like the
# XDJ-1000MK2, and KEY SHIFT (the CDJ-3000's, on the PERFORM screen), on the stock 1.15 app.
#
#   zsh make.sh [preload | flac | both]   (default both; CPUFLAC=1 = flac)
#     preload -> build/XDJ700M_8HOTCUE_PRELOAD_KEYSHIFT.UPD        "8 Hot Cue Preload + Key Shift"
#     flac    -> build/XDJ700M_8HOTCUE_PRELOAD_FLAC_KEYSHIFT.UPD   "8 Hot Cue Preload + FLAC + Key Shift": FLAC and ALAC
#                the XDJ-1000MK2's way: the main CPU parses the file and feeds the compressed stream
#                (stage 20 with MK2CORE_FLAC=1 MK2CORE_ALAC=1: the MK2's own FLAC / ALAC code), the 700's own DSP decodes
#                it (stage 25, src/lldsp: the backspin-dj decoder behind the hooks build_lldsp.py installs); the CPU
#                decodes nothing (stage 23 PCM only, CPUDEC_PASS_FLAC=1: a FLAC file goes to the engine raw).
#   Main-only updates (no PANL section: the panel's M16C is never written); copy one to the stick's root as XDJ700M.UPD.
#
# The stages - the same scripts, in the same order and with the same settings as the Combined dsp / dspcpu variants,
# without the Combined-only stages (Beat Jump, Colored Waveforms, Tweaks 10..13 / 15.., MY SETTINGS, Shortcut, Filter):
#    1  ../XDJ700 Tweaks/src/build_hotcue.py      HOT CUE COLOR + HOT CUE AUTO LOAD (TW_COLOURS_FROM_LIST=1: the colours
#                                                 come with every track's cue list, as in Combined full)
#    2  ../XDJ700 8 hot cues (stock DSP)/src/build_hc4.py   the 8-pad row, HC4_OVERVIEW=0 (no own overview layer: route B pins
#                                                 this layout, and its carry-over needs it)
#   14  ../XDJ700 Tweaks/src/build_markers.py     MK2 HOT CUE MARKERS, all 8 (TW_HC8_SYMS = stage 2's syms): the overview /
#                                                 detail boxes A..H (route B's co_peek feeds their lower rows)
#   ks  src/ks_base.py                            the entry Key Shift's GUI takes from the Filter in Combined (SCR, SLOT,
#                                                 LAST, CMAX, the load handler hook); Key Shift itself unchanged
#  19b  ../XDJ700 Key Shift/src/build_keyshift.py  KEY SHIFT, the GUI (TRANSPORT / KEY SHIFT toggle, KEY SHIFT view, title)
#   20  src/mk2core/transplant.py                 the XDJ-1000MK2's DJcont engine, 9 slots (pre8, own8, slot9, list8);
#                                                 MK2CORE_HC4_SYMS = stage 2's syms; preload: both list walks OFF (no
#                                                 lossless: a FLAC neighbour would reach the DSP raw - as Combined dsp);
#                                                 flac: + MK2CORE_FLAC=1 MK2CORE_ALAC=1 (the MK2's FLAC / ALAC code, the
#                                                 allocator heap in the MP4 OS pool block), list walks on (as the MK2)
#   21  src/mk2core/routeb.py                     the 700's OWN DSP program enlarged to 9 slots (port8), layout translated
#   22  src/failsafe.py                           a DSP that does not start -> the emergency updater
#   23  src/cpudec/build_cpudec.py                24-bit WAV / AIFF as 16 bit (both; PCM only); flac: CPUDEC_PASS_FLAC=1 (a
#                                                 FLAC file passes raw instead of being refused); its code INSIDE the dead
#                                                 DSP program area (CPUDEC_INSIDE=1, as Combined)
#   24  ../XDJ700 Key Shift/src/build_keyshift_dsp.py   KEY SHIFT, the pitch shift on the port8 DSP program (8 Hot Cue
#                                                 Preload target), sent by the MK2 engine's deck block writer
#   25  src/lldsp/build_lldsp.py stage            flac only: the hooks in the DDR program's 0xff gap
#                                                 after Key Shift (0xc005ae00..0xc005f000) + the 13 engine calls retargeted;
#                                                 the module (FLAC + ALAC, design B) appended and written to DSP SDRAM
#                                                 0xc1f40000 by ll_up at the uploader's state 3;
#                                                 no bootstrap / start-up / EMIF / SDRAM / PLL / MAR / cache change
# then the verifiers of every stage on its output and on the final app, the old-engine-record / PTN5 / retired-range /
# reloc_scan checks Combined runs on dsp / dspcpu, src/brick_guard.py on the final app, the RAM / flash limits, pack,
# verify_upd.
# ROUTE=port8 (the 700's DSP program enlarged to 9 slots, SH4 side unchanged: route B's DSP side) is built on demand by
# p8_build; ROUTE=mk2core and FLAC=1 / ALAC=1 are refused.
set -e
set -o pipefail
if [ "${FLAC:-0}" = 1 ] || [ "${ALAC:-0}" = 1 ]; then
  echo "FLAC=1 / ALAC=1 (the October 2026 libFLAC module on the 700's DSP) were removed 2026-11-10 (not real time on the"
  echo "player); use 'make.sh flac' (since 2026-12-05 the backspin-dj decoder on the DSP).  Old sources: history/flacdsp_module_2026-11-10"; exit 1
fi
# the flac variant's own switches: make.sh sets them for its stage calls only - from the caller's shell they
# would reach the preload variant's stages too
for v in MK2CORE_FLAC MK2CORE_ALAC CPUDEC_LOSSLESS CPUDEC_PASS_FLAC; do
  if [ -n "${(P)v+x}" ]; then
    echo "make.sh: $v comes from your shell - make.sh sets it itself for the flac variant's stages; unset it" >&2; exit 1
  fi
done
if [ "${MK2CORE_MIRROR_FILL:-0}" != 0 ]; then
  echo "MK2CORE_MIRROR_FILL is a debug option (emulator test build, run transplant.py by hand): unset it for make.sh"; exit 1
fi
case "${ROUTE:-routeb}" in
  routeb|port8) ;;
  mk2core)
    echo "make.sh: ROUTE=mk2core was retired 2026-11-12 (audit T3-3): the XDJ-1000MK2's DSP program bricked a real XDJ-700" >&2
    echo "  (2026-10-25). Reference copy only: history/mk2dsp_route_2026-11-12/README.txt" >&2
    exit 1 ;;
  *)
    echo "make.sh: unknown ROUTE='$ROUTE' - use ROUTE=routeb (default) or ROUTE=port8; nothing was built" >&2
    exit 1 ;;
esac
HERE=${0:A:h}
ROOT="$HERE/../../.."
PY=${PY:-python3}
[ -x "$PY" ] || PY=python3
"$PY" -c 'import PIL' 2>/dev/null || { echo "make.sh: $PY has no Pillow (PIL) - Key Shift's art needs it" >&2; exit 1; }
HC="$HERE/../XDJ700 8 hot cues (stock DSP)"
TW="$HERE/../XDJ700 Tweaks"
KS="$HERE/../XDJ700 Key Shift"
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
MK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
OUT="$HERE/build"
S="$OUT/stages"
mkdir -p "$S"
P8BIN="$OUT/xdj700_app_8hotcues_port8.bin"
M="$HERE/src/mk2core"
brick_guard() {   # brick_guard <app> [--in-place] : the never-brick check on a final app before its pack
  local p8="$P8BIN" m=()
  [ "$2" = --in-place ] && { p8=-; m=(--in-place); }
  "$PY" -I "$HERE/src/brick_guard.py" $m "$1" "$APP700" "$MK2" "$p8" "$ORIG" > "$1.brick_guard.txt" ||
    { grep -E '^  FAIL|^RESULT' "$1.brick_guard.txt"; echo "make.sh: brick_guard FAILED - $1:t not packed" >&2; exit 1; }
  echo "  brick_guard $(tail -1 "$1.brick_guard.txt")"
}
# the port8 program (route B's DSP side), rebuilt when one of its inputs is newer (as Combined make.sh port8_app)
p8_build() {
  local s
  for s in "$HERE/src/port8.py" "$HERE/src/dsp_patch.py" "$HERE/src/c6x.py" "$HERE/src/sh4_midmgr.py" \
           "$HERE/docs/dsp_align_700_mk2.txt" "$HERE/docs/dsp_consts_700.txt" "$HERE/docs/dsp_port8_sites.txt" \
           "$HERE/docs/sh4_midmgr_origins.json" "$HERE/../lib/xdjtools/c6x.py" "$HERE/../lib/bin/c6xdis_raw"; do
    [ -f "$s" ] || { echo "make.sh: port8 input $s missing" >&2; exit 1; }
    [ -f "$P8BIN" ] && [ "$P8BIN" -nt "$s" ] || { ROUTE=port8 PY="$PY" zsh "$HERE/make.sh" >/dev/null; return; }
  done
}
pack() {   # pack <final app> <UPD>
  echo "== pack"
  "$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$1" "$2"
  local VU; VU=$("$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$2" "$1" "$LZ"); print -r -- "$VU" | tail -3
  print -r -- "$VU" | grep -q 'free to 0x7E0000' || { echo "make.sh: verify_upd printed no flash ceiling line" >&2; exit 1; }
  shasum -a 256 "$2" "$1" | tee "$2:r.SHA256SUMS"
}

if [ "${ROUTE:-routeb}" = port8 ]; then
  # the 700's own DSP program enlarged to 9 slots on the 8 hot cues app (route B's DSP side; only its DSP area is used)
  export PORT8_PARTS=${PORT8_PARTS:-tables,sites,hard,banks}
  [ -f "$HC/build/xdj700_app_8hotcues.bin" ] || (cd "$HC" && PY="$PY" ./make.sh)
  "$PY" -I "$HERE/src/dsp_patch.py" "$HC/build/xdj700_app_8hotcues.bin" "$P8BIN" "$OUT/dsp_port8_report.txt"
  brick_guard "$P8BIN" --in-place
  pack "$P8BIN" "$OUT/XDJ700M_8HOTCUES_PORT8.UPD"
  exit 0
fi

WHAT=${1:-both}
[ "${CPUFLAC:-0}" = 1 ] && WHAT=flac
case "$WHAT" in preload|flac|both) ;; *) echo "usage: make.sh [preload | flac | both]" >&2; exit 2 ;; esac

# ---- the shared stages (1, 2, 14, ks, 19b): every run, from the stock app (seconds; no stale input can be picked up)
base() {
  echo "== 1 Tweaks: HOT CUE COLOR + HOT CUE AUTO LOAD"
  TW_COLOURS_FROM_LIST=1 "$PY" -I "$TW/src/build_hotcue.py" "$APP700" "$S/s01_hotcue.bin" | tail -1
  (cd "$TW/src" && TW_COLOURS_FROM_LIST=1 "$PY" -I verify_hotcue.py "$S/s01_hotcue.bin" | tail -1)
  echo "== 2 8 hot cues (2 x 4), no own overview layer"
  HC4_OVERVIEW=0 "$PY" -I "$HC/src/build_hc4.py" "$S/s01_hotcue.bin" "$MK2" "$S/s02_hc4.bin" | head -1
  (cd "$HC/src" && "$PY" -I verify_ov.py "$S/s02_hc4.bin" "$S/s02_hc4.bin.syms.json" --hc4-overview=0 | tail -1)
  # (verify_unpack.py has no HC4_OVERVIEW=0 mode - it reads MKTAB - and Combined does not run it either)
  echo "== 14 Tweaks: MK2 hot cue markers (all 8)"
  TW_HC8_SYMS="$S/s02_hc4.bin.syms.json" "$PY" -I "$TW/src/build_markers.py" "$S/s02_hc4.bin" "$S/s14_markers.bin" "$MK2" | head -1
  (cd "$TW/src" && TW_HC8_SYMS="$S/s02_hc4.bin.syms.json" "$PY" -I verify_markers.py "$S/s14_markers.bin" "$APP700" "$MK2" | tail -1)
  echo "== ks Key Shift's entry (what the Filter gives it in Combined)"
  "$PY" -I "$HERE/src/ks_base.py" "$S/s14_markers.bin" "$S/s02_hc4.bin.syms.json" "$S/ks_base.bin" | head -1
  echo "== 19b Key Shift: the GUI"
  "$PY" -I "$KS/src/build_keyshift.py" "$S/ks_base.bin" "$S/ks19b_keyshift.bin" "$APP700" "$MK2" "$S/ks_base.bin.syms.json" | head -1
  "$PY" -I "$KS/src/verify_keyshift.py" "$S/ks_base.bin" "$S/ks19b_keyshift.bin" "$MK2" | tail -1
}

# ---- route B + Key Shift's pitch shift: preload (LL=0) or flac (LL=1)
routeb() {
  local LL=$1 V=preload NAME=XDJ700M_8HOTCUE_PRELOAD_KEYSHIFT
  [ $LL = 1 ] && { V=flac; NAME=XDJ700M_8HOTCUE_PRELOAD_FLAC_KEYSHIFT; }
  local D="$OUT/$V" IN="$S/ks19b_keyshift.bin" H2="$S/s02_hc4.bin.syms.json"
  local CORE="$OUT/$V/s20_mk2core.bin" RB="$OUT/$V/s21_routeb.bin" FS="$OUT/$V/s22_failsafe.bin" CD="$OUT/$V/s23_cpudec.bin"
  local FINAL="$OUT/xdj700_app_$V.bin" UPD="$OUT/$NAME.UPD"
  local -a WALK=() LLX=()
  [ $LL = 1 ] || WALK=(MK2CORE_FWDWALK=0 MK2CORE_BACKWALK=0)
  # flac: the MK2's FLAC / ALAC code in stage 20 (its verifier reads the same switches)
  [ $LL = 1 ] && LLX=(MK2CORE_FLAC=1 MK2CORE_ALAC=1)
  mkdir -p "$D"
  echo "######## $V"
  # the DSP program for the start-up upload PINNED at 0x09300000, as in Combined dsp / dspcpu (brick_guard checks the
  # upload chain): stage 24's ks_blk goes into the zero run between stage 19b's end and it, and its
  # scan wants nothing else there (so stage 23 goes INSIDE the dead DSP program area, as in Combined; flac needs the
  # grid buffer in an OS pool block for that room, MK2CORE_GRID_POOL=1, as dspcpu)
  local DSPB=0x09300000 GP=$LL
  echo "== 20 the XDJ-1000MK2 engine (transplant), DSP program at $DSPB"
  # the copy tool's guards and their test: no false entry may turn live MK2 code into a relocated literal
  (cd "$M" && env $LLX "$PY" -I test_inventory.py) > "$D/test_inventory.txt" ||
    { cat "$D/test_inventory.txt"; echo "make.sh: test_inventory FAILED - $V not built" >&2; exit 1; }
  tail -1 "$D/test_inventory.txt"
  (cd "$M" && MK2CORE_DSP=$DSPB MK2CORE_GRID_POOL=$GP MK2CORE_HC4_SYMS="$H2" env $WALK $LLX "$PY" -I transplant.py "$IN" "$CORE") | tail -1
  "$PY" -I -c 'import json, os, sys; d = json.load(open(sys.argv[1]))["dsp_base"]; e = 0x08000000 + os.path.getsize(sys.argv[2])
room = d - e; ok = d == 0x09300000 and room >= 0x200
print(("  ok  " if ok else "  FAIL") + " DSP program pinned at %#x, input end %#x, %d B below it for stage 24 (needs >= 512)" % (d, e, room)); sys.exit(0 if ok else 1)' \
      "$CORE.syms.json" "$IN"
  "$PY" -I -c 'import json, sys; c = json.load(open(sys.argv[1]))["carry"]; ok = c is not None and c["on"]
print(("  ok  " if ok else "  FAIL") + " hot cue carry-over %s" % ("on" if ok else "OFF")); sys.exit(0 if ok else 1)' "$CORE.syms.json"
  echo "== 21 route B: the 700's own 9-slot DSP program"
  (cd "$M" && "$PY" -I routeb.py "$CORE" "$P8BIN" "$RB") | tail -1
  echo "== 22 safety net"
  "$PY" -I "$HERE/src/failsafe.py" "$ORIG" "$RB" "$FS"
  echo "== 23 cpudec (PCM only; flac: FLAC passed raw)"
  CPUDEC_INSIDE=1 CPUDEC_PASS_FLAC=$LL "$PY" -I "$HERE/src/cpudec/build_cpudec.py" "$FS" "$CD" | sed -n 1p
  echo "== 24 Key Shift: the pitch shift on the port8 DSP program"
  local KSO="$FINAL"
  [ $LL = 1 ] && KSO="$D/s24_keyshift.bin"
  "$PY" -I "$KS/src/build_keyshift_dsp.py" "$CD" "$KSO" "$S/ks19b_keyshift.bin.syms.json" "$CD.syms.json" \
      --stock "$APP700" | grep "^MAIN:\|^the free run"
  if [ $LL = 1 ]; then
    echo "== 25 the DSP lossless decoder (October hooks + the backspin-dj module, uploaded at the start-up's upload)"
    "$PY" -I "$HERE/src/lldsp/build_lldsp.py" stage "$KSO" "$FINAL" | tail -2
  fi
  echo "== checks"
  (cd "$M" && MK2CORE_GRID_POOL=$GP env $WALK $LLX "$PY" -I verify_transplant.py "$IN" "$CORE") | tail -1
  (cd "$M" && "$PY" -I verify_pre8.py "$CORE") | tail -1
  (cd "$M" && MK2CORE_HC4_SYMS="$H2" "$PY" -I verify_own8.py "$IN" "$CORE") | tail -1
  (cd "$M" && "$PY" -I verify_slot9.py "$CORE") | tail -1
  (cd "$M" && "$PY" -I verify_list8.py "$IN" "$CORE") | tail -1
  (cd "$M" && "$PY" -I verify_list8.py "$IN" "$FINAL") | tail -1
  (cd "$M" && "$PY" -I verify_routeb.py "$CORE" "$P8BIN" "$RB") | tail -1
  "$PY" -I "$HERE/src/verify_failsafe.py" "$ORIG" "$RB" "$FS" | tail -1
  "$PY" -I "$HERE/src/cpudec/verify_cpudec.py" "$FS" "$CD" | tail -1
  "$PY" -I "$KS/src/verify_keyshift_dsp.py" "$CD" "$KSO" | tail -1
  [ $LL = 1 ] && "$PY" -I "$HERE/src/lldsp/verify_lldsp.py" "$KSO" "$FINAL" | tail -1
  (cd "$HC/src" && "$PY" -I verify_padstate.py "$FINAL" "$H2" | tail -1)
  (cd "$HC/src" && "$PY" -I verify_delete.py "$FINAL" "$H2" | tail -1)
  (cd "$HC/src" && "$PY" -I verify_ident.py "$FINAL" "$H2" | tail -1)
  # (Combined dsp / dspcpu's own lines, the same code) no word points into the old 4-slot engine records; no PNDR
  # word, the 6 MK2 PNDR pool words -> the ptn5 byte (PTN5); s20's zero-filled ranges unreferenced and zero
  "$PY" -I -c 'import array, sys; d = open(sys.argv[1], "rb").read(); w = array.array("I", d[:len(d) & ~3]); assert sys.byteorder == "little"
h = [hex(0x08000000 + 4 * i) for i, v in enumerate(w) if 0x09d2478c <= (v & 0x1fffffff) < 0x09d24d14]
print(("  ok  " if not h else "  FAIL") + " no word in the final app points into the old 4-slot engine records / array B (audit T2-4) %s" % h[:4]); sys.exit(1 if h else 0)' "$FINAL"
  "$PY" -I -c 'import array, json, sys; d = open(sys.argv[1], "rb").read(); w = array.array("I", d[:len(d) & ~3]); assert sys.byteorder == "little"
S = json.load(open(sys.argv[2] + ".syms.json")); sp = {tuple(int(x, 16) for x in k.split("-")): v for k, v in S["spans"].items()}
C = lambda a: next(n + a - lo for (lo, hi), n in sp.items() if lo <= a < hi)
h = [hex(0x08000000 + 4 * i) for i, v in enumerate(w) if v & 0x1fffffff == 0x04050138]
p = S.get("ptn5"); bad = [hex(m) for m in (0x09314960, 0x09315e28, 0x093160a0, 0x0931633c, 0x09316afc, 0x09316c80) if p is None or w[(C(m) - 0x08000000) // 4] != p]
ok = not h and not bad
print(("  ok  " if ok else "  FAIL") + " PTN5: no PNDR word in the final app, the 6 MK2 PNDR pool words -> the ptn5 byte %s %s %s" % (hex(p) if p else None, h[:4], bad)); sys.exit(0 if ok else 1)' "$FINAL" "$CORE"
  "$PY" -I -c 'import json, sys; sys.path.insert(0, sys.argv[3]); import fw, own8, transplant as T
d = open(sys.argv[1], "rb").read(); R = json.load(open(sys.argv[2] + ".syms.json"))["retired"]
h = [tuple(r) for r in R["hc4"]]; q = [tuple(r) for r in R["s11"]]
dd = {a: v for a, (l, v) in own8.HC4_SCAN_DATA.items()} if h else {}; dd.update(T.QBV_SCAN_DATA if q else {})
sc = (own8.HC4_SCAN if h else []) + (T.QBV_SCAN if q else []); en = (own8.HC4_ENTRY if h else []) + (T.QBV_ENTRY if q else [])
bad = fw.dead_refs(d, h + q, sc, data=dd) + fw.fall_ins(d, h + q, en, sc, data=dd) + ["%#x not zero" % lo for lo, hi in h + q if any(d[lo - fw.B:hi - fw.B])]
bad += ["%#x fold" % s for s, o, n, w in (own8.HC4_FOLDS if h else []) if [int.from_bytes(d[s - fw.B + 2 * i:s - fw.B + 2 * i + 2], "little") for i in range(len(n))] != list(n)]
ok = h == own8.hc4_dead_ranges() and q in ([], [T.QBV_DEAD[:2]]) and not bad
print(("  ok  " if ok else "  FAIL") + " T5-16: no reference into, no run-off into the %d ranges s20 zero-filled in the final app, all still zero, the %d folds as s20 wrote them %s" % (len(h + q), len(own8.HC4_FOLDS) if h else 0, bad[:4])); sys.exit(0 if ok else 1)' "$FINAL" "$CORE" "$M"
  env $LLX "$PY" -I "$M/reloc_scan.py" "$FINAL" --mk2 "$CORE.syms.json" > "$D/reloc_scan.txt" ||
    { grep -v "^  ok\|^  info\|^       " "$D/reloc_scan.txt"; echo "make.sh: reloc_scan FAILED - $V not packed" >&2; exit 1; }
  echo "  $(tail -1 "$D/reloc_scan.txt")"
  # RAM: the final app (the DSP program - staging only, cleared after the upload - and cpudec included) ends below every RAM
  # user above the image: stage 14's pixel buffers (LOWPIX .. CUEPIX_END, 0x0952c000..0x0952dd80) and stage 1's colour
  # clones (0x09560000.., free RAM up to the BSS at 0x09600000)
  "$PY" -I -c 'import json, os, sys; e = 0x08000000 + os.path.getsize(sys.argv[1]); m = json.load(open(sys.argv[2]))
lo = min(m["LOWPIX"], m["BOXPIX"], m["BOXPIX_RAM"], m["CUEPIX"]); hi = max(m["LOWPIX_END"], m["BOXPIX_RAM_END"], m["CUEPIX_END"])
cb = json.load(open(sys.argv[3])).get("CLONE_BASE", 0x09560000); ok = e <= lo < hi <= cb
print(("  ok  " if ok else "  FAIL") + " the final app ends at %#x, below stage 14 RAM %#x..%#x (%d B free) and stage 1 colour clones %#x" % (e, lo, hi, lo - e, cb)); sys.exit(0 if ok else 1)' \
      "$FINAL" "$S/s14_markers.bin.syms.json" "$S/s01_hotcue.bin.syms.json"
  brick_guard "$FINAL"
  pack "$FINAL" "$UPD"
}

p8_build
base
[ $WHAT = flac ] || routeb 0
[ $WHAT = preload ] || routeb 1
echo "RESULT: UPD OK"
