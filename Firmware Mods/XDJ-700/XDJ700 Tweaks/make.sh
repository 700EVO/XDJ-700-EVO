#!/bin/zsh
# XDJ-700 v1.15 "Tweaks": a chain of small GUI / behaviour tweaks applied to the STOCK app, packed into one UPD.
# Stages run in order, each takes the previous stage's app and writes the next (every stage must be chainable):
#   1. src/build_hotcue.py      HOT CUE COLOR + HOT CUE AUTO LOAD (Utility rows, MK2 colour model, options in the settings record)
#   2. src/build_phasemeter.py  PHASE METER TYPE 1 / TYPE 2 (MY SETTINGS sub-list, NXS2 / MK2 TYPE 2 look, settings record +
#                               MYSETTING.DAT byte 29)
#   3. src/build_qbv.py         QUANTIZE BEAT VALUE 1/8..1 Beat (Utility row, "QUANTIZE : 1/4" in the info bar, MK2 sub-beat
#                               quantize for hot cue / loops / REV, settings record byte 5 + MYSETTING.DAT byte 16); the MY
#                               SETTINGS fields table (src/mysettings_fields.py): MYSETTING.DAT bytes 16..18 =
#                               QUANTIZE BEAT VALUE + stage 1's HOT CUE AUTO LOAD / HOT CUE COLOR (SAVE / LOAD / LINK), and the
#                               same three into UTILITY > DUPLICATION's packet, as the MK2 (TW_HC_SYMS = stage 1's syms)
#   4. src/build_wcp.py         PLAYHEAD POSITION LEFT / CENTER (CDJ-3000 WAVEFORM CURRENT POSITION; MY SETTINGS sub-list, detail waveform playhead at
#                               25 % or 50 %, settings record byte 7 bit 3 + DEVSETTING.DAT byte 13)
#   5. src/build_brake.py       VINYL BRAKE LENGTH 0.5x..50x (Utility row at the top, the brake ramp constant, settings
#                               record byte 7 bits 4..6)
#   6. src/build_markers.py     MK2 HOT CUE MARKERS: the hot cues on the overview and the detail waveforms (main + PERFORM) as the
#                               XDJ-1000MK2's coloured letter boxes (letter art from the MK2 app); every stock hot cue
#                               triangle of either flag family (cue list / deck slot) cleared from the detail
#   7. src/build_font.py        MK2 SYSTEM FONT: the XDJ-1000MK2's anti-aliased Latin font (from the MK2 app) for the Latin /
#                               Cyrillic languages, the browse labels' brackets 【 】 and the rating stars; every CJK character, and the
#                               Japanese / Chinese / Korean languages, in the 700's own fonts; an anti-aliasing pixel writer
#   8. src/build_needle.py      NEEDLE COUNTDOWN: the XDJ-1000MK2's needle countdown - a touch on the overview while
#                               playing under NEEDLE LOCK sets a bar-snapped point, the Bars row 2 counts to it in green
#                               (main + PERFORM), a green line marks it, green 16-bar ticks while touching (MK2 code and
#                               images; the MK2's strip under the overview is left out: it would sit behind the 700's
#                               enclosure)
#   9. src/build_instd.py       INSTANT DOUBLES: the XDJ-1000MK2's SYNC "- INST.D." button art and its long touch (1 s) on a
#                               non-master player: the master's track over LINK from the master's position (playing or
#                               looping), sync off or on; with sync off it follows the master hidden, SYNC unlit (the
#                               700's own SyncOnTrackDuplicate path with the MK2's touch, gate, position and follow code)
#  10. src/build_fps.py         SCREEN FRAME RATE: the GUI redrawn at a fixed 30 fps, every 2nd refresh of the 60 Hz panel
#                               (stock: one frame per 50 ms); no UTILITY row
#  11. src/build_rows.py        UTILITY ROWS: the UTILITY list's rows in two alternating greys, the MK2's (its list background
#                               image 0x59a pasted into the 700's 0x357 below the header; pixels only, in place)
#  12. src/build_version.py     VERSION TEXT: "Ver 2.0 EVO" on the start-up screen and in UTILITY > VERSION No. (a getter in the
#                               stage's page behind the two pool words; VERSION_TEXT=... sets the text, VERSION_UTILITY=0
#                               keeps the UTILITY row stock; the header's 1.15, the link packets, the update screen unchanged)
#  13. src/build_myrows.py      MY SETTINGS ROWS: PLAYHEAD POSITION + PHASE METER TYPE through the one
#                               MY SETTINGS engine (lib/xdjtools/ms_engine.py, the MK2's id-driven engine; stages 2 / 4 export
#                               only their getters / setters); its own page; verify_myrows (lib) on it
#  14. src/build_logo.py        REKORDBOX LOGO: the hexagon mark and
#                               every letter of the rekordbox pictures 0x10e / 0x10f / 0x110 (start-up fade-in, main screen
#                               without a medium) pure white (CDJ-3000 look), each antialias step kept, the fade steps scaled
#                               as the stock fade scales (pixels only, in place; verify_logo)
#  15. src/build_gate.py        GATE CUE: gated hot cues A..C - with the
#                               deck paused, a held hot cue (or hot loop) pad plays and its release stops and returns to the
#                               cue (PLAY while holding latches play); the UTILITY row GATE CUE (OFF / ON, under QUANTIZE
#                               BEAT VALUE), remembered in the settings record byte 5 bit 7; the stock A..C engine
#                               (--engine stock: the key step / press pool words) + the four PLAY handler wrappers; the GATE
#                               button on PERFORM (HOT CUE row, the Beat Jump stage's place and art: Beat Jump
#                               src/range_art + build_mod, imported read only; --stock / --mk2; in the Combined build the
#                               Beat Jump stage draws it); verify_gate
#  16. src/build_bpm2.py        BPM WITH TWO DECIMALS, switched by a tap on the BPM box (settings record byte 5 bit 5,
#                               default OFF = the stock bottom half, applied in the next frame): ON = the info bar's BPM
#                               readout to hundredths (BPM x 100 from the formatter's own product, a post-pass behind
#                               stage 3's info-bar wrapper), the overview row 16 px left (stage 8's needle line with it;
#                               the row above keeps its stock x), SYNC / MASTER 8 px wider and the BPM box 16 px wider
#                               (the wide images made at build time from the stock art, stored compressed, unpacked by
#                               its own lookup entry and cut back to the stock width while OFF); verify_bpm2
#  17. src/build_tempo.py       FINE TEMPO, switched with stage 16 (its VAR_BP from stage 16's syms): ON = the pitch
#                               fader in 0.01 % steps on every TEMPO RANGE outside the stock 0.00 band at the centre,
#                               OFF = the exact stock steps (0.02 / 0.05 / 0.05 / 0.5 %): the fader handler's steps
#                               table = its clamp table, its two range blocks rewritten in place (ON: |q| <
#                               {2,5,5,50}[range] -> 0, else q; OFF: q rounded toward zero to a multiple of
#                               {2,5,5,50}[range]; 79 halfwords + 16 table bytes, no hook; TW_TEMPO_FINE=0 = stock steps
#                               in both modes); verify_tempo (the real handler on the interpreter, both modes)
#   (the STACKED waveform tiles are NOT a standalone stage: they need the Beat Jump arrows, Key Shift's touch
#   chain and the Filter's screen table - Combined only, via build_stacked.py)
#   (add further tweaks here as new stages)
# then: verify_static (only intended byte ranges differ), verify_hotcue / verify_phasemeter / verify_qbv / verify_wcp (SH-4
# interpreter tests; verify_brake, verify_markers, verify_font, verify_needle, verify_instd, verify_fps, verify_rows, verify_version,
# verify_logo, verify_gate, verify_bpm2, verify_tempo),
# verify_dup (the MY SETTINGS fields end to end on the final app: DUPLICATION sender, SAVE / LOAD / LINK chains, one pack
# per LOAD), pack + verify the UPD.
# The original firmwares and all other projects are never modified.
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
OUT="$HERE/build"
mkdir -p "$OUT"
# stage 1: hot cue colour
"$PY" -I "$HERE/src/build_hotcue.py" "$APP700" "$OUT/stage1_hotcue_color.bin" | tail -3
# stage 2: phase meter
"$PY" -I "$HERE/src/build_phasemeter.py" "$OUT/stage1_hotcue_color.bin" "$OUT/stage2_phasemeter.bin" | tail -2
# stage 3: quantize beat value (+ the MY SETTINGS / DUPLICATION fields: stage 1's words from its syms)
TW_HC_SYMS="$OUT/stage1_hotcue_color.bin.syms.json" "$PY" -I "$HERE/src/build_qbv.py" "$OUT/stage2_phasemeter.bin" "$OUT/stage3_qbv.bin" | tail -2
# stage 4: waveform current position
"$PY" -I "$HERE/src/build_wcp.py" "$OUT/stage3_qbv.bin" "$OUT/stage4_wcp.bin" | tail -2
# stage 5: vinyl brake length
"$PY" -I "$HERE/src/build_brake.py" "$OUT/stage4_wcp.bin" "$OUT/stage5_brake.bin" | tail -2
# stage 6: MK2 hot cue markers
"$PY" -I "$HERE/src/build_markers.py" "$OUT/stage5_brake.bin" "$OUT/stage6_markers.bin" "$MK2" | tail -2
# stage 7: MK2 system font
"$PY" -I "$HERE/src/build_font.py" "$OUT/stage6_markers.bin" "$OUT/stage7_font.bin" "$MK2" | tail -2
# stage 8: needle countdown
"$PY" -I "$HERE/src/build_needle.py" "$OUT/stage7_font.bin" "$OUT/stage8_needle.bin" "$MK2" | tail -2
# stage 9: instant doubles
"$PY" -I "$HERE/src/build_instd.py" "$OUT/stage8_needle.bin" "$OUT/stage9_instd.bin" "$MK2" | tail -2
"$PY" -I "$HERE/src/build_fps.py" "$OUT/stage9_instd.bin" "$OUT/stage10_fps.bin" | tail -2
# stage 11: the UTILITY list's rows in the MK2's two alternating greys
"$PY" -I "$HERE/src/build_rows.py" "$OUT/stage10_fps.bin" "$OUT/stage11_rows.bin" "$MK2" | tail -2
# stage 12: the version text ("Ver 2.0 EVO"; VERSION_TEXT=... sets it, VERSION_UTILITY=0 keeps the UTILITY row stock)
"$PY" -I "$HERE/src/build_version.py" "$OUT/stage11_rows.bin" "$OUT/stage12_version.bin" | tail -2
# stage 13: the MY SETTINGS rows (PLAYHEAD POSITION, PHASE METER TYPE) through the one MY SETTINGS engine
"$PY" -I "$HERE/src/build_myrows.py" "$OUT/stage12_version.bin" "$OUT/stage13_myrows.bin" \
    "$OUT/stage2_phasemeter.bin.syms.json" "$OUT/stage4_wcp.bin.syms.json" | tail -2
# stage 14: the rekordbox logo's mark and letters pure white (pixels only, in place)
"$PY" -I "$HERE/src/build_logo.py" "$OUT/stage13_myrows.bin" "$OUT/stage14_logo.bin" | tail -2
# stage 15: GATE CUE (the stock A..C gate engine, the UTILITY row, the record bit, the PLAY wrappers)
"$PY" -I "$HERE/src/build_gate.py" "$OUT/stage14_logo.bin" "$OUT/stage15_gate.bin" --engine stock --stock "$APP700" --mk2 "$MK2" | tail -2
# stage 16: BPM WITH TWO DECIMALS, a tap on the BPM box switches it (stage 3's info-bar wrapper and record field, stage 8's
# needle line and stage 9's SYNC art from their syms; the record chain head and the touch head from stage 15's)
"$PY" -I "$HERE/src/build_bpm2.py" "$OUT/stage15_gate.bin" "$OUT/stage16_bpm2.bin" "$OUT/stage15_gate.bin.syms.json" \
    "$OUT/stage3_qbv.bin.syms.json" "$OUT/stage8_needle.bin.syms.json" "$OUT/stage9_instd.bin.syms.json" | tail -2
# stage 17: FINE TEMPO (the fader handler's steps in 0.01 % outside the stock 0.00 band while stage 16's setting is ON, the
# stock steps while OFF; stage 16's VAR_BP from its syms; TW_TEMPO_FINE=0 keeps the stock steps)
"$PY" -I "$HERE/src/build_tempo.py" "$OUT/stage16_bpm2.bin" "$OUT/stage17_tempo.bin" --bp "$OUT/stage16_bpm2.bin.syms.json" | tail -2
# final app = last stage
cp "$OUT/stage17_tempo.bin" "$OUT/xdj700_app_tweaks.bin"
(cd "$HERE/src" && "$PY" -I verify_static.py "$APP700" "$OUT/xdj700_app_tweaks.bin" "$OUT/stage16_bpm2.bin.syms.json")
TW_GATE=$("$PY" -I -c 'import json,sys; print(hex(json.load(open(sys.argv[1]))["VAR_GATE"]))' "$OUT/stage15_gate.bin.syms.json")
TW_BP=$("$PY" -I -c 'import json,sys; print(hex(json.load(open(sys.argv[1]))["bp"]["VAR_BP"]))' "$OUT/stage16_bpm2.bin.syms.json")
(cd "$HERE/src" && TW_GATE=$TW_GATE TW_BP=$TW_BP "$PY" -I verify_hotcue.py "$OUT/xdj700_app_tweaks.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_phasemeter.py "$OUT/stage2_phasemeter.bin" | tail -1)
(cd "$HERE/src" && TW_HC_SYMS="$OUT/stage1_hotcue_color.bin.syms.json" "$PY" -I verify_qbv.py "$OUT/stage3_qbv.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_wcp.py "$OUT/stage4_wcp.bin" "$APP700" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_brake.py "$OUT/stage5_brake.bin" "$APP700" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_markers.py "$OUT/stage6_markers.bin" "$APP700" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_font.py "$OUT/stage7_font.bin" "$APP700" "$MK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_needle.py "$OUT/stage8_needle.bin" "$OUT/stage7_font.bin" "$MK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_instd.py "$OUT/stage9_instd.bin" "$OUT/stage8_needle.bin" "$MK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_fps.py "$OUT/stage10_fps.bin" "$OUT/stage9_instd.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_rows.py "$OUT/stage11_rows.bin" "$OUT/stage10_fps.bin" "$MK2" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_version.py "$OUT/stage12_version.bin" "$OUT/stage11_rows.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_logo.py "$OUT/stage14_logo.bin" "$OUT/stage13_myrows.bin" | tail -1)
(cd "$HERE/src" && "$PY" -I verify_gate.py "$OUT/stage15_gate.bin" "$OUT/stage15_gate.bin.syms.json" --in "$OUT/stage14_logo.bin" --mutate \
    --stock "$APP700" --mk2 "$MK2" | tail -1)
"$PY" -I "$HERE/src/verify_bpm2.py" "$OUT/stage15_gate.bin" "$OUT/stage16_bpm2.bin" --stock "$APP700" | tail -1
"$PY" -I "$HERE/src/verify_tempo.py" "$OUT/stage17_tempo.bin" "$OUT/stage16_bpm2.bin" --bp "$OUT/stage16_bpm2.bin.syms.json" \
    --mutate | tail -1
"$PY" -I "$HERE/../lib/xdjtools/verify_myrows.py" "$OUT/stage13_myrows.bin" "$OUT/stage13_myrows.bin.syms.json" | tail -1
(cd "$HERE/src" && "$PY" -I verify_dup.py "$OUT/xdj700_app_tweaks.bin" "$OUT/stage1_hotcue_color.bin.syms.json" \
    "$OUT/stage2_phasemeter.bin.syms.json" "$OUT/stage3_qbv.bin.syms.json" "$APP700" | tail -1)
"$PY" -I "$HERE/tools/pack_upd.py" "$ORIG" "$OUT/xdj700_app_tweaks.bin" "$OUT/XDJ700M.UPD"
"$PY" -I "$HERE/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_tweaks.bin" "$LZ" | tail -3
shasum -a 256 "$OUT/XDJ700M.UPD" "$OUT/xdj700_app_tweaks.bin" | tee "$OUT/SHA256SUMS"
