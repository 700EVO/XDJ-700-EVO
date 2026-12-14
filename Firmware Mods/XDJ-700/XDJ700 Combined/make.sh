#!/bin/zsh
# XDJ-700 "Combined": the finished XDJ-700 mods in one firmware, built from the STOCK 1.15 app by running the other
# projects' own stage scripts in one chain (their sources are only read; the stacking options they offer are set here).
#
#   zsh make.sh [full | no8hc | dsp | dspcpu | dspcpuflac | stock | all]     (default: all; dspcpuflac is not in 'all')
#
# Every build is a main-only update, XDJ700M.UPD (the MAIN section alone, no PANL): the player's updater then never
# erases or rewrites the button panel's M16C. Copy it to the stick's root as XDJ700M.UPD. The packed app must stay
# below the flash ceiling 0x7E0000 (verify_upd.py checks it).
#
# Targets (build/<target>/ holds the UPD, the final app, SHA256SUMS, MANIFEST and the check reports):
#   full       build/XDJ700M.UPD               Colored Waveforms + Beat Jump + 8 hot cues (2 banks of 4, on the stock
#                                              DSP) + Tweaks + Shortcut Screen + Filter + Key Shift + PHASE METER STACKED
#   no8hc      build/no8hc/XDJ700M.UPD         the same without the 8 hot cues stage (the stock 3 hot cues) and without
#                                              PHASE METER STACKED
#   dsp        build/dsp/XDJ700M.UPD           "8 Hot Cue Preload": full + stages 20..24, route B: the XDJ-1000MK2's
#                                              engine on the 700's own 9-slot DSP program, all 8 hot cues pre-rolled at
#                                              load (DSP-mod project "XDJ700 DSP mod - 8 hot cues + flac + key shift",
#                                              src/mk2core/transplant.py). Code lies in the 700's dead DSP program area,
#                                              RAM in its dead DJcont core area. The DSP program is read once by the
#                                              start-up uploader from the pinned address 0x09300000 and cleared right
#                                              after. MK2CORE_HC4_SYMS = stage 2's symbols, MK2CORE_QV = stage 11's
#                                              QUANTIZE BEAT VALUE word (the MK2 engine takes it as the beat divisor).
#                                              Stage 23 (DSP-mod src/cpudec, PCM only): 24-bit WAV / AIFF reach the engine
#                                              as 16 bit (route B's DSP stops on 24-bit PCM), its code inside the image
#                                              after the safety net (CPUDEC_INSIDE=1). Stage 24 (Key Shift's
#                                              build_keyshift_dsp.py): the pitch shift on the port8 DSP program, ks_blk on
#                                              the XDJ-1000MK2 engine's deck block writer.
#   dspcpu     build/dspcpu/XDJ700M.UPD        "8 Hot Cue Preload + FLAC": dsp + FLAC and ALAC the XDJ-1000MK2's way. The
#                                              main CPU parses the file and feeds the compressed stream (stage 20 with
#                                              MK2CORE_FLAC=1 MK2CORE_ALAC=1: the MK2's own FLAC / ALAC code, its heap the
#                                              tail of the MP4 OS pool block, MK2CORE_GRID_POOL=1). The 700's own DSP
#                                              decodes it (stage 25, DSP-mod src/lldsp: the decoder behind hooks in the
#                                              port8 program's gap after Key Shift, its module written to DSP SDRAM
#                                              0xc1f40000 during the start-up upload). The CPU decodes nothing (stage 23
#                                              PCM only, CPUDEC_PASS_FLAC=1: a FLAC file goes to the engine raw). No DSP
#                                              bootstrap / start-up / EMIF / SDRAM / PLL / MAR / cache change.
#   dspcpuflac build/dspcpuflac/XDJ700M.UPD    "8 Hot Cue Preload + CPU FLAC", the release build (build.sh and the web
#                                              builder make it): dspcpu without PHASE METER STACKED and with FLAC decoded
#                                              on the main CPU. Its own base chain (stages 1..19b as full's with
#                                              TW_PM_STACKED=0: PHASE METER TYPE 1 / TYPE 2 only, no stage 26) lies in
#                                              build/dspcpuflac/base (checked, not packed). Then stage 20 without
#                                              MK2CORE_FLAC / MK2CORE_ALAC, stage 23 with CPUDEC_LOSSLESS=1 (libFLAC on
#                                              the SH-4: FLAC + 24-bit PCM as 16-bit AIFF; ALAC is refused, E-8305), stage
#                                              24 = the final app; no stage 25 / 26.
#   stock      build/stock/XDJ700M.UPD         back to stock: the MAIN section of Pioneer's own XDJ700.UPD, byte for byte
#
# Stages (the number is the file name s<nn>_*.bin in build/stages; the project in front owns the script):
#    1  Tweaks           build_hotcue.py       HOT CUE COLOR + HOT CUE AUTO LOAD (Utility); colour clones moved below the
#                                              RGB RAM (HOTCUE_CLONE_BASE), the RGB PWV7 copy grows over their stock place
#    2  8 hot cues       build_hc4.py          (full only) 2 banks of 4 (A-D / E-H), stock DSP, LRU over the 3 slots,
#                                              A-C highlight fix; HC4_OVERVIEW=0: built without its own overview marker
#                                              layer (stage 14 draws every overview box)
#    3  Beat Jump        build_mod.py          HOT CUE / BEAT JUMP toggle; BJ_CHAIN: ids, pixels, lookup, touch and refresh
#                                              stacked in front of stage 2's (full) or stage 1's lookup / the stock (no8hc)
#    3c Beat Jump        build_arrows.py       the 1-beat jump arrows beside the phase meter on the main screen (node 56
#                                              of the main panel; its code and images in cave runs, its unpack slot in RAM
#                                              0x09500000; the touch head and the main screen's refresh entry chained)
#    3b Beat Jump        build_range.py        BEAT JUMP page 2 (8/16/32; page 1 = stage 3's 1/2/4) with the CDJ-3000-style
#                                              [1 | 2] page button on the PERFORM screen (label nodes 141 / 142), settings
#                                              record byte 7 bit 7, jump table x8; BJR_CHAIN: stage 3's syms, its lookup /
#                                              touch / refresh in front of stage 3's, its pads in stage 3's unpack buffer
#    4-9 Colored Waveforms build_rgb .. build_link   RGB / 3Band detail, overview, PERFORM, .2EX, LINK; their far caves
#                                              (RGB_BAND3, RGB_FCAVE) lie after the image, the LINK RGB buffer (RGB_RGBBUF)
#                                              above the longer image. LINK_C2 = C2-lite: colour detail RGB / 3Band to the
#                                              stock 60:00 stop from ONE 0x420000 block of the edbmalloc pool taken at boot
#                                              (s09 c2_init on the boot pool word 0x08cb8970, all-or-nothing, else the C1
#                                              layout as built; C2_STATE 0x094ff088), the dbserver tag read's empty-pool
#                                              guard (tg_guard, 0x08d033d8). The pool readout (LINK_C2_READOUT) is a test
#                                              build only: check_env refuses it.
#   10-13 Tweaks         build_phasemeter / build_qbv / build_wcp / build_brake   PHASE METER TYPE, QUANTIZE BEAT VALUE,
#                                              PLAYHEAD POSITION, VINYL BRAKE LENGTH (each on the next free 4 KB page)
#   14  Tweaks           build_markers.py      MK2 HOT CUE MARKERS: all 8 cues (full, TW_HC8_SYMS: stage 2's cue table; the
#                                              stage hooks the stock overview drawer entry itself, mk_ovtramp, as in
#                                              no8hc) or the stock A-C (no8hc); the cue walk: the stock per-column cue
#                                              routines are no longer called (s12's window literals -> mk_qwd / mk_qwp),
#                                              the post-pass walks the frame's cues once (mk_walk)
#   15  Tweaks           build_font.py         MK2 SYSTEM FONT: the MK2's anti-aliased Latin font for the Latin / Cyrillic
#                                              languages, the browse labels' brackets the MK2's, every CJK character the 700's
#   15b Tweaks           build_needle.py       NEEDLE COUNTDOWN: the XDJ-1000MK2's needle countdown (NEEDLE LOCK touch point,
#                                              Bars row 2 count, green line / ticks)
#   15c Tweaks           build_instd.py        INSTANT DOUBLES: the MK2's SYNC "- INST.D." art and its hold (the master's
#                                              track at the master's position, playing or looping; sync off = the hidden
#                                              follow, SYNC unlit)
#   15d Tweaks           build_fps.py          SCREEN FRAME RATE: the screen at 30 fps (stock 20), fixed - no UTILITY row
#   15e Tweaks           build_rows.py         UTILITY ROWS: the UTILITY list's rows in the MK2's two alternating greys (its
#                                              list background 0x59a pasted into the 700's 0x357; pixels only, in place)
#   15f Tweaks           build_version.py      VERSION TEXT: "Ver 2.0 EVO" on the start-up screen and in UTILITY > VERSION No.
#                                              (a getter in its page behind the two pool words; VERSION_TEXT=... sets the
#                                              text, VERSION_UTILITY=0 keeps the UTILITY row stock; the header's 1.15, the
#                                              link packets and the update screen unchanged)
#   15g Tweaks           build_logo.py         REKORDBOX LOGO: the hexagon mark and every letter of the rekordbox pictures
#                                              0x10e / 0x10f / 0x110 (start-up fade-in, main screen without a medium) pure
#                                              white (CDJ-3000 look), each antialias step kept, the fade steps scaled as
#                                              the stock fade scales (99 / 206, 49 / 206; pixels only, in place)
#   15h Tweaks           build_mono.py         MONO WAVEFORM COLOR (Combined only - it recolours the Colored Waveforms' blue
#                                              look): a UTILITY row under QUANTIZE BEAT VALUE, PINK .. AQUA, BLUE (DEFAULT),
#                                              PURPLE, USB BACKGROUND (the loaded track's source medium's BACKGROUND COLOR),
#                                              DISCO / VERIDIS QUO (T6-17: the colour steps per beat / per 1/4 beat, beat
#                                              clock in mono_sync); settings record byte 6 bits 0 / 4..6 + byte 7 bit 3
#                                              (the field is full); the blue look's five tables
#                                              (palettes, BLUE1 / BLUE2, s04's GRAD14) overwritten in place by mono_sync
#                                              from the three blue renderers' memset pool words (BLUE (DEFAULT) writes
#                                              nothing: the stock look byte for byte)
#   15i Tweaks           build_gate.py         GATE CUE: the UTILITY row (under QUANTIZE BEAT VALUE, above MONO), the record
#                                              bit (byte 5 bit 7, the chain head) and the four PLAY wrappers, on stage 3b's
#                                              words; --engine none: the gate engine is stage 20's own8 on route B
#   15j Tweaks           build_tempo.py        FINE TEMPO, run-time on BPM WITH TWO DECIMALS (bp19's VAR_BP): ON = the pitch
#                                              fader in 0.01 % steps on every TEMPO RANGE outside the stock 0.00 band at the
#                                              centre, OFF = the exact stock steps (0.02 / 0.05 / 0.05 / 0.5 %): the fader
#                                              handler FUN_08d49e68's steps table = its clamp table, its two range blocks
#                                              rewritten in place (ON: |q| < {2,5,5,50}[range] -> 0, else q; OFF: q rounded
#                                              toward zero to a multiple of {2,5,5,50}[range] = the stock value; 79
#                                              halfwords + 16 table bytes, no hook, nothing appended). Each block's VAR_BP
#                                              word holds a placeholder (fine steps) until stage bp19 writes bp.VAR_BP into
#                                              it (--tempo, owners.py CROSS). TW_TEMPO_FINE=0, a no-op, is refused by
#                                              check_env here. The panel's M16C is never touched
#   16  Colored Waveforms build_mysettings.py  the one MY SETTINGS engine (lib/xdjtools/ms_engine.py, the MK2's id-driven
#                                              engine): [WAVEFORM COLOR], [PLAYHEAD POSITION], [PHASE METER TYPE] under
#                                              BACKGROUND COLOR, the only writer of the popup's three pool words (s10 / s12
#                                              export only their getters / setters, passed as syms arguments); browsing a
#                                              LINK player's stick reads / writes that stick (MK2); no row greyed; a peer
#                                              that is not usable = silent no-op
#   17  Shortcut Screen  build_shortcut.py     the XDJ-1000MK2's SHORTCUT screen (long press REKORDBOX, BACK returns; PLAYHEAD
#                                              in the media panel right of SAVE, SC_PH_PLACE): its quick settings drive the
#                                              Tweaks stages, WAVEFORM COLOR Colored Waveforms'
#   17b Tweaks           build_srccol.py       SOURCE BUTTONS: rekordbox / LINK / USB one row taller each, the rekordbox top at
#                                              the 30-row title bar's (stage 15), the USB bottom kept; the 12 images re-laid in
#                                              place (after stage 17: it relabels the rekordbox ones), nav nodes, touch 5..7
#   18  Filter           build_filter.py       TRACK FILTER, the core: the FILTER key in the top bar (tap on / off in
#                                              [TRACK], long press the edit screens), the list's funnel and count, loading
#                                              from a filtered list; its image lookup / touch / key init in front
#   19  Filter           build_screen.py       TRACK FILTER, the screens: BPM KEY (MASTER PLAYER), MY TAG and its info view
#                                              (the next three screens after the Shortcut Screen's); last: its lookup, touch,
#                                              display-mode and browse hooks in front of everything else
#   wd19 Tweaks          build_wide.py         WIDE DETAIL WAVEFORM: the main detail window and PERFORM's half waveform 534
#                                              columns wide, screen x 99..632 (the 1-beat arrows' outer edges; stock 500 at
#                                              116..615), same pixels per beat, CENTER at the playhead x 365..367 as stock,
#                                              LEFT 133 (the CDJ-3000's 25 %); canvas rows 0x430, the marker strips in RAM
#                                              0x09517000 (memsets 0 bytes: no reader since s14's cue walk), the copies
#                                              row-major in its cave 0x080ff000 (32-bit moves 4 a loop); in both
#                                              rasterizers the grid line loops call the colour packer once per line and
#                                              the grid window scan is gs_scan in the same cave (the stock pixels);
#                                              writes into s04 / s07 / s12 / s14 (owners.py CROSS). stages/wd19_wide.bin:
#                                              outside check_combined's s<nn>_ names, like ks19b
#   19b Key Shift        build_keyshift.py     KEY SHIFT, the GUI: the TRANSPORT / KEY SHIFT toggle under PERFORM, the KEY
#                                              SHIFT view (full-size waveform, the key shift row in the hot cue row, MASTER
#                                              TEMPO button), the shifted key in the title bar; its hooks in front of the
#                                              Filter's (refresh / exit, touch, lookup, the title copy, the key mapper, the
#                                              load handler), its images in the Filter's SLOT. check_combined.py checks the
#                                              Filter-final app (stage 19); Key Shift's own verify_keyshift.py checks that
#                                              only its hooks differ from it.
#   bp19 Tweaks          build_bpm2.py         BPM WITH TWO DECIMALS, switched by a tap on the BPM box (its head in front of
#                                              the touch chain; settings record byte 5 bit 5, bp_pack / bp_unpack at the
#                                              head of the record chain; default OFF = the stock bottom half, every node
#                                              record / touch word / plane immediate of the image stock). ON, applied by
#                                              the info-bar pass in the next frame: the overview row 16 px left (the
#                                              ruler, the badges, the overview's plane objects - moved by the stock mover,
#                                              later creates through its wrapped create / move literals, stage 15b's
#                                              needle literal too (owners.py CROSS) - touch #13; the row above keeps its
#                                              stock x), SYNC / MASTER 8 px wider, the BPM box 16 px wider, BPM x 100 from
#                                              the formatter's product in a post-pass behind stage 11's info-bar wrapper.
#                                              The wide images and the ".d" images (point + first decimal) made at build
#                                              time, stored compressed and unpacked by an own lookup entry (cut back to the
#                                              stock width while OFF). stages/bp19_bpm2.bin: outside check_combined's
#                                              s<nn>_ names; its syms carry Key Shift's on (19c / 24 read them), END moved
#                                              to its area's end; its VAR_BP is the setting word for later stages, and it
#                                              writes VAR_BP into stage 15j's two words (FINE TEMPO, built before it)
#   19c Key Shift        build_keyshift_dsp.py KEY SHIFT, the pitch shift (full / no8hc: the 700's own DSP program): the master
#                                              tempo path's stretcher runs at speed / r on the source resampled by r (its
#                                              code in the DSP program's 0xff gap, 7 sites); MAIN sends the shift with the
#                                              deck block writer's host-port writes. The dsp / dspcpu / dspcpuflac
#                                              variants start from stage bp19 and get the same pitch shift as their stage 24
#                                              (stages/ks19b_keyshift.bin: outside check_combined's s<nn>_ stage names).
#   20-25                                      route B (dsp and its variants): described under the targets above
#   26  Tweaks           build_stacked.py      PHASE METER STACKED: the other linked decks' waveforms stacked in the phase meter
#                                              area; the third PHASE METER value (TYPE 1 / TYPE 2 / STACKED). full and dspcpu
#                                              only; one C module in the zero gap 0x092f4000..0x092fc000, hooks in
#                                              front of the MAIN refresh in the Filter's screen-table copy, TOUCH_LIT and
#                                              the DbCli dispatcher word. No DSP byte.
#
# then: src/check_combined.py (stage overlaps, RAM map, image lookup / touch / refresh chains, menu order), the projects'
# own interpreter tests on the stage outputs, the DSP-mod project's src/brick_guard.py on the final app (dsp variants;
# full / no8hc with --in-place), pack + verify the main-only XDJ700M.UPD. Before all that src/check_env.py refuses
# test-only switches from the shell.

set -e
set -o pipefail
HERE=${0:A:h}
ROOT="$HERE/../../.."
# the Python with Pillow + capstone (a python3 without Pillow would let a build die half-way and leave new and old
# stages mixed)
PY=${PY:-python3}
[ -x "$PY" ] || PY=python3
"$PY" -c 'import PIL' 2>/dev/null || { echo "make.sh: $PY has no Pillow (PIL) - set PY to a Python with Pillow + capstone" >&2; exit 1; }
# the environment before anything is built: src/check_env.py refuses the test-only / debug switches
# (FAILSAFE_TEST, MK2CORE_MIRROR_FILL, RGB_2EX_SELFLOAD, XDJ_LINK_FORCE4, FILTER_TEST_OPEN, ...),
# the research knobs at a non-default value and the settings this script sets itself per stage, when they come from the
# caller's shell (they would reach the UPD silently); its list of the real knobs goes into every MANIFEST (knob lines)
"$PY" -I "$HERE/src/check_env.py" refuse || exit 1
# one copy of each shared tool (sh4asm, sh4emu, img_lz, c6x, nav_art, pack_upd, verify_upd) in
# ../lib/xdjtools, the projects' files are shims: the drift guard (no real copy back in a project, kept binaries = lib/bin)
# and the lib's fast self-test (each profile against the former interpreters, the packers) before anything is built
zsh "$HERE/../lib/bin/build.sh" || exit 1     # lzss_enc + c6xdis_raw from source (no binaries shipped)
PY="$PY" zsh "$HERE/../lib/tests/run.sh" --fast || { echo "make.sh: lib self-test FAILED (../lib/tests/run.sh)" >&2; exit 1; }
APP700="$ROOT/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin"
MK2="$ROOT/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
ORIG="$ROOT/firmware/XDJ700.UPD"
LZ="$ROOT/tools"
TW="$HERE/../XDJ700 Tweaks"
HC="$HERE/../XDJ700 8 hot cues (stock DSP)"
BJ="$HERE/../XDJ700 Beat Jump"
RGB="$HERE/../XDJ700 Colored Waveforms"
SC="$HERE/../XDJ700 Shortcut Screen + Matching"
FL="$HERE/../XDJ700 Filter"
KS="$HERE/../XDJ700 Key Shift"
RUBY="$ROOT/firmware/extracted/ruby_3band_app.bin"   # the Shortcut's 3BAND button art
page() { "$PY" -I -c 'import os, sys; print(hex((0x08000000 + os.path.getsize(sys.argv[1]) + 0xfff) & ~0xfff))' "$1" }
TWSYM() { "$PY" -I -c 'import json, sys; print(hex(json.load(open(sys.argv[1]))[sys.argv[2]]))' "$1" "$2" }
TWLBL() { "$PY" -I -c 'import json, sys; print(hex(json.load(open(sys.argv[1]))["labels"][sys.argv[2]]))' "$1" "$2" }   # a stage's labels.<name> (stage 12 exports wp_set only there)
# what goes into a build. SRCHASH = every source / tool / asset file of the projects that build
# stages (not their build/ or history/ folders, no caches or logs) + this make.sh + the env knobs the stage builders read.
DSPPROJ="$HERE/../XDJ700 DSP mod - 8 hot cues + flac + key shift"
# (+ ../lib, the shared tools every stage imports)
srchash() { "$PY" -I - "$HERE" "$TW" "$HC" "$BJ" "$RGB" "$SC" "$FL" "$KS" "$DSPPROJ" "$HERE/../lib" <<'PYH'
import hashlib, os, sys
h = hashlib.sha256()
for proj in sys.argv[1:]:
    for dp, dns, fns in os.walk(proj):
        dns[:] = sorted(d for d in dns if d not in ('build', 'history', 'evidence', '__pycache__', 'previous') and not d.startswith('.'))
        for fn in sorted(fns):
            if fn.endswith(('.pyc', '.log', '.out', '.UPD', '.DS_Store')) or fn.startswith('.'):
                continue
            p = os.path.join(dp, fn)
            h.update(os.path.relpath(p, os.path.dirname(proj)).encode()); h.update(open(p, 'rb').read())
for k in sorted(os.environ):     # (the stage options, the toolchain paths, port8's knobs, the failsafe / overview ones)
    if k.split('_')[0] in ('TW', 'RGB', 'HC4', 'HOTCUE', 'BJ', 'BJA', 'BJR', 'SC', 'FILTER', 'KS', 'VERSION', 'PERFORM', 'XDJ',
                           'MK2CORE', 'CPUDEC', 'PREROLL', 'HC8', 'SH', 'C6X', 'C6XDIS', 'PORT8', 'MIDB', 'FAILSAFE', 'OV',
                           'LINK'):     # (LINK_*: the Colored Waveforms layout knobs LINK_C2 / LINK_C1 / ..)
        h.update(('%s=%s;' % (k, os.environ[k])).encode())
print(h.hexdigest()[:16])
PYH
}
# MANIFEST next to SHA256SUMS + one line per packed UPD in build/BUILDS.log: variant, UPD / app sha256, source hash, free flash,
# the env knobs the stages saw (env lines: every exported one of the stage prefixes) and one
# 'knob' line per real build option (src/check_env.py KNOBS: its value or 'default'); dsp / dspcpu add the brick_guard line
manifest() {   # manifest <variant> <out dir> <UPD> <final app> <verify_upd output>
  local U=$(shasum -a 256 "$3" | cut -c1-16) A=$(shasum -a 256 "$4" | cut -c1-16) F=$(print -r -- "$5" | grep -o 'free to 0x7E0000: [0-9]* bytes')
  { echo "variant $1"; echo "date $(date '+%Y-%m-%d %H:%M')"; echo "UPD $U"; echo "app $A"; echo "sources $SRC"; echo "$F";
    env | grep -E '^(TW|RGB|HC4|HOTCUE|BJ|BJA|BJR|SC|FILTER|KS|VERSION|PERFORM|XDJ|MK2CORE|CPUDEC|PREROLL|HC8|PORT8|SH|C6X|C6XDIS|LINK)(_|=)' | sort | sed 's/^/env /'
    "$PY" -I "$HERE/src/check_env.py" knobs; } > "$2/MANIFEST"
  echo "$(date '+%Y-%m-%d %H:%M') $1 UPD $U app $A sources $SRC ($F)" >> "$HERE/build/BUILDS.log"
}
SRC=$(srchash)
echo "sources $SRC"
# the never-brick check for the variants that keep the 700's DSP program in place - full and
# no8hc: uploaded by the stock start-up with NO safety net, and Key Shift stage 19c changes its DDR part. The DSP-mod
# project's src/brick_guard.py --in-place on the final app, last before the pack: SH-4 start-up, uploader, blob pointers
# and the program's L2 part (its DSP start-up / EMIF set-up) stock, the peripheral constants at their stock sites, no MK2
# board constant or MK2-only DSP block. Report: <out>/brick_guard.txt (its RESULT line also goes into the MANIFEST).
guard_inplace() {   # guard_inplace <variant> <out dir> <final app>
  "$PY" -I "$DSPPROJ/src/brick_guard.py" --in-place "$3" "$APP700" "$MK2" - "$ORIG" > "$2/brick_guard.txt" ||
    { cat "$2/brick_guard.txt"; echo "make.sh: brick_guard FAILED - $1 not packed" >&2; exit 1; }
  echo "  brick_guard $(tail -1 "$2/brick_guard.txt")"
}

# the build-wide checks (src/owners.py + the reviewed src/owners_sites.json): stage ownership over
# the variant's WHOLE stage list (check_owners.py: own areas, cave space, SITES, CHAIN writer order, CROSS, stage 20's class
# predicates, the shrink, inherited syms keys), the one RAM map (ram_map.py; its table -> <out>/RAM_MAP_<variant>.md) and
# the hook census (hook_census.py: callers, tasks, the LINK-server rule; OPEN rows are reported).  no8hc / dsp run
# in report mode until a reviewed snapshot exists (owners.ENFORCE): they print, they do not fail.  Reports: <out>/t41_*.txt,
# their RESULT lines go into the MANIFEST (t41_manifest).
t41() {   # t41 <variant> <out dir>
  local c
  for c in check_owners ram_map hook_census; do
    if [ $c = ram_map ]; then "$PY" -I "$HERE/src/$c.py" $1 --markdown "$2/RAM_MAP_$1.md" --readme "$HERE/README.md" > "$2/t41_$c.txt"
    else "$PY" -I "$HERE/src/$c.py" $1 > "$2/t41_$c.txt"; fi ||
      { grep -v "^  ok" "$2/t41_$c.txt"; echo "make.sh: $c FAILED ($1) - $1 not packed (src/owners.py: declare what the stage may change)" >&2; exit 1; }
    echo "  $(tail -1 "$2/t41_$c.txt")"
  done
}
t41_manifest() { local c; for c in check_owners ram_map hook_census; do echo "t41 $(tail -1 "$2/t41_$c.txt")" >> "$2/MANIFEST"; done; }

# RAM above the image (the image itself ends below RGBBUF; check_combined.py checks the whole map)
export HOTCUE_CLONE_BASE=0x093c0000 HOTCUE_CLONE_END=0x09400000
export RGB_RGBBUF=0x09300000
export FILTER_RAM_END=0x09300000                 # the Filter's screens (its images, unpack buffer) end below the LINK buffer

build_variant() {
  local V=$1 OUT S FINAL UPD
  # dspcpuflac's base chain: full's stages and checks with TW_PM_STACKED=0 (PHASE METER TYPE 1 / TYPE 2 only)
  # in its own folder, no stage 26, not packed, no full.stamp (base.stamp instead); its t41 checks run on the dspcpuflac
  # chain (owners.py: these stages + s20..s24)
  local PMB=0
  if [ "$V" = dspcpuflac ]; then
    PMB=1; V=full; OUT="$HERE/build/dspcpuflac/base"; FINAL="$OUT/xdj700_app_base_s19c.bin"; UPD=
    local -x TW_PM_STACKED=0
  elif [ "$V" = full ]; then OUT="$HERE/build"; FINAL="$OUT/xdj700_app_combined.bin"; UPD="$OUT/XDJ700M.UPD"
  else OUT="$HERE/build/no8hc"; FINAL="$OUT/xdj700_app_combined_no8hc.bin"; UPD="$OUT/XDJ700M.UPD"; fi
  S="$OUT/stages"
  mkdir -p "$S"
  [ $PMB = 1 ] && echo "building" > "$OUT/base.stamp"      # (a half-finished base chain is never current)
  echo "######## variant: $V$([ $PMB = 1 ] && echo " (dspcpuflac base chain: TW_PM_STACKED=0, no stage 26, $OUT)")"

  echo "== 1 Tweaks: hot cue colour"
  # with the 8 hot cues stage (full, and the dsp / dspcpu variants built from it) stage 1's
  # get_colours is built without its ANLZ-block reader: every track's colours come with its cue list (hc4 col_link ->
  # COLCACHE); build_hc4.py refuses a stage 1 that still has it. no8hc keeps the reader (nothing else fills COLCACHE there).
  local CFL=0
  [ "$V" = full ] && CFL=1
  TW_COLOURS_FROM_LIST=$CFL "$PY" -I "$TW/src/build_hotcue.py" "$APP700" "$S/s01_hotcue.bin" | tail -1
  if [ "$V" = full ]; then
    echo "== 2 8 hot cues (2 x 4, stock DSP)"
    # HC4_OVERVIEW=0: no hc4 overview marker layer (ov_wrapper / ov_markers / its 24 images,
    # MKTAB, OVSCR, cache_inv); the overview drawer entry stays stock for stage 14 (check_env: MANAGED)
    HC4_OVERVIEW=0 "$PY" -I "$HC/src/build_hc4.py" "$S/s01_hotcue.bin" "$MK2" "$S/s02_hc4.bin" | head -1
    echo "== 3 Beat Jump (chained behind the 8 hot cues)"
    BJ_CHAIN="$S/s02_hc4.bin.syms.json" "$PY" -I "$BJ/src/build_mod.py" "$S/s02_hc4.bin" "$MK2" "$S/s03_bj.bin" | head -1
    PREV="$S/s03_bj.bin"
  else
    echo "== 3 Beat Jump (chained behind stage 1's image lookup)"
    # stage 1's colour hook continues the lookup at the stock 0x08b29714 (ids < 1019): Beat Jump goes in front of that
    "$PY" -I -c 'import json, sys; json.dump({"ext_lookup": 0x08b29714, "CMAX": 1019}, open(sys.argv[1], "w"))' "$S/s01_lookup.json"
    BJ_CHAIN="$S/s01_lookup.json" "$PY" -I "$BJ/src/build_mod.py" "$S/s01_hotcue.bin" "$MK2" "$S/s03_bj.bin" | head -1
  fi
  echo "== 3b Beat Jump: BEAT JUMP page 2 + the page button (chained behind stage 3)"
  # BJR_GATE=1: HOT CUE mode's GATE button in the page button's place (gated hot cues; its
  # engine is stage 20's own8, which writes GATE_ENG = 1: in the full / no8hc variants the button stays hidden, inert).
  # Its record bit and the UTILITY row GATE CUE are the Tweaks stage s15i's, on this stage's four words
  BJR_GATE=1 BJR_CHAIN="$S/s03_bj.bin.syms.json" "$PY" -I "$BJ/src/build_range.py" "$S/s03_bj.bin" "$S/s03b_range.bin" "$APP700" "$MK2" | head -1
  echo "== 3c Beat Jump: the 1-beat arrow buttons beside the phase meter (main screen)"
  # its code / streams / records in cave runs no later stage uses (0xff in the finished full and no8hc images, and
  # outside every later stage's free-space check: the Colored Waveforms detail / toggle / overview / PERFORM stages and the
  # Tweaks phase meter check the bytes they write, the LINK stage keeps its 0x080fe200..0x080fe900 reserve),
  # its unpack slot in free RAM (0x09500000; the Colored Waveforms' tables start at 0x09520000): the image does not grow
  # the third run starts behind the 8 hot cues stage's code (full: its CODE_USED_END, 4-aligned; it grows with that stage)
  local HCEND=80fb230
  [ -f "$S/s02_hc4.bin.syms.json" ] && HCEND=$("$PY" -I -c 'import json, sys; e = json.load(open(sys.argv[1])).get("CODE_USED_END"); print("%x" % max(0x80fb230, (e + 3) & ~3) if e else "80fb230")' "$S/s02_hc4.bin.syms.json")
  # runs 4 and 5 lose their free tails 0x080fc880..0x080fd002 / 0x080fe900..0x080ff000 to stage
  # 3b's GATE streams (build_range.py GATE_CAVE; this stage never reached them: its pieces end at 0x080fc870)
  BJA_CHAIN="$S/s03b_range.bin.syms.json" BJA_CAVE="80f47e8-80f4c00,80f57cc-80f6000,$HCEND-80fbe00,80fc470-80fc880,80ff000-80fff00" \
      "$PY" -I "$BJ/src/build_arrows.py" "$S/s03b_range.bin" "$S/s03c_arrows.bin" "$APP700" "$MK2" | head -1
  echo "== 4-9 Colored Waveforms"
  export RGB_BAND3=$(page "$S/s03c_arrows.bin")
  XDJ_BASE_PATCHED=1 "$PY" -I "$RGB/src/build_rgb.py" "$S/s03c_arrows.bin" "$S/s04_rgb.bin" | head -1
  "$PY" -I "$RGB/src/build_toggle.py" "$S/s04_rgb.bin" "$S/s05_toggle.bin" | head -1
  "$PY" -I "$RGB/src/build_overview.py" "$S/s05_toggle.bin" "$S/s06_overview.bin" "$MK2" | head -1
  "$PY" -I "$RGB/src/build_perform.py" "$S/s06_overview.bin" "$S/s07_perform.bin" | head -1
  RGB_FCAVE=$(page "$S/s07_perform.bin") "$PY" -I "$RGB/src/build_2ex.py" "$S/s07_perform.bin" "$S/s08_2ex.bin" | head -1
  "$PY" -I "$RGB/src/build_link.py" "$S/s08_2ex.bin" "$S/s09_link.bin" | head -1
  echo "== 10-13 Tweaks"
  "$PY" -I "$TW/src/build_phasemeter.py" "$S/s09_link.bin" "$S/s10_phasemeter.bin" | tail -2 | head -1
  # (stage 11 carries stage 1's HOT CUE AUTO LOAD / HOT CUE COLOR in MY SETTINGS and DUPLICATION)
  TW_HC_SYMS="$S/s01_hotcue.bin.syms.json" "$PY" -I "$TW/src/build_qbv.py" "$S/s10_phasemeter.bin" "$S/s11_qbv.bin" | tail -2 | head -1
  "$PY" -I "$TW/src/build_wcp.py" "$S/s11_qbv.bin" "$S/s12_wcp.bin" | tail -2 | head -1
  "$PY" -I "$TW/src/build_brake.py" "$S/s12_wcp.bin" "$S/s13_brake.bin" | tail -2 | head -1
  echo "== 14 Tweaks: MK2 hot cue markers"
  if [ "$V" = full ]; then
    TW_HC8_SYMS="$S/s02_hc4.bin.syms.json" "$PY" -I "$TW/src/build_markers.py" "$S/s13_brake.bin" "$S/s14_markers.bin" "$MK2" | head -1
  else
    "$PY" -I "$TW/src/build_markers.py" "$S/s13_brake.bin" "$S/s14_markers.bin" "$MK2" | head -1
  fi
  echo "== 15 Tweaks: MK2 system font"
  "$PY" -I "$TW/src/build_font.py" "$S/s14_markers.bin" "$S/s15_font.bin" "$MK2" | head -1
  echo "== 15b-15j Tweaks: needle countdown, instant doubles, screen at 30 fps, UTILITY rows, version text, rekordbox logo, MONO, GATE CUE, FINE TEMPO"
  "$PY" -I "$TW/src/build_needle.py" "$S/s15_font.bin" "$S/s15b_needle.bin" "$MK2" | tail -2 | head -1
  "$PY" -I "$TW/src/build_instd.py" "$S/s15b_needle.bin" "$S/s15c_instd.bin" "$MK2" | tail -2 | head -1
  "$PY" -I "$TW/src/build_fps.py" "$S/s15c_instd.bin" "$S/s15d_fps.bin" | tail -2 | head -1
  "$PY" -I "$TW/src/build_rows.py" "$S/s15d_fps.bin" "$S/s15e_rows.bin" "$MK2" | tail -2 | head -1
  "$PY" -I "$TW/src/build_version.py" "$S/s15e_rows.bin" "$S/s15f_version.bin" | tail -2 | head -1
  "$PY" -I "$TW/src/build_logo.py" "$S/s15f_version.bin" "$S/s15g_logo.bin" | tail -2 | head -1
  # MONO WAVEFORM COLOR: its inputs found in s15g itself (s04's GRAD14 lookup, s06's ramp literals,
  # the palettes' literals, the TRK block, the UTILITY array, the record chain), no env knob
  "$PY" -I "$TW/src/build_mono.py" "$S/s15g_logo.bin" "$S/s15h_mono.bin" | head -1
  # GATE CUE: the UTILITY row (under QUANTIZE BEAT VALUE, above MONO), the
  # record bit (byte 5 bit 7, the chain head) and the four PLAY wrappers, on stage 3b's words; --engine none: the gate
  # engine is stage 20's own8 on route B (dsp / dspcpu: GATE_ENG = 1), the full / no8hc variants have none (hc4 taps a
  # pad for one frame: no hold to gate) - the row greyed, the button hidden there
  "$PY" -I "$TW/src/build_gate.py" "$S/s15h_mono.bin" "$S/s15i_gate.bin" --bjr "$S/s03b_range.bin.syms.json" --engine none | head -1
  # FINE TEMPO: the fader handler's steps in 0.01 % outside the stock 0.00 band while BPM WITH TWO DECIMALS is ON, the
  # stock steps while OFF (in place, no hook; its two VAR_BP words get bp19's VAR_BP from stage bp19's --tempo)
  "$PY" -I "$TW/src/build_tempo.py" "$S/s15i_gate.bin" "$S/s15j_tempo.bin" | head -1
  echo "== 16 Colored Waveforms: MY SETTINGS (the one engine, all three rows; audit T4-6)"
  export RGB_MSCAVE=$(page "$S/s15j_tempo.bin")            # (s16's input is s15j)
  "$PY" -I "$RGB/src/build_mysettings.py" "$S/s15j_tempo.bin" "$S/s16_mysettings.bin" \
      "$S/s05_toggle.bin.syms.json" "$S/s12_wcp.bin.syms.json" "$S/s10_phasemeter.bin.syms.json" | head -2
  echo "== 17 Shortcut Screen"
  # the quick-setting / PLAYHEAD tiles' Tweaks variables and setter from the stages' syms: build_shortcut.py fails when
  # its own code search finds anything else or nothing (a tile never falls back to a private byte)
  SC_TW_PMS=$(TWSYM "$S/s10_phasemeter.bin.syms.json" PMS) SC_TW_AUTOLD=$(TWSYM "$S/s01_hotcue.bin.syms.json" AUTOLD) \
  SC_TW_QV=$(TWSYM "$S/s11_qbv.bin.syms.json" QV) SC_TW_WS=$(TWSYM "$S/s12_wcp.bin.syms.json" WS) \
  SC_TW_WP_SET=$(TWLBL "$S/s12_wcp.bin.syms.json" wp_set) SC_CW_WC_SET=$(TWSYM "$S/s05_toggle.bin.syms.json" wc_set) \
  SC_DS_WRITE=$(TWLBL "$S/s12_wcp.bin.syms.json" ds_write) \
      "$PY" -I "$SC/src/build_shortcut.py" "$S/s16_mysettings.bin" "$S/s17_shortcut.bin" "$MK2" "$RUBY" | head -1
  echo "== 17b Tweaks: the source buttons up to the 30-row title bar"
  "$PY" -I "$TW/src/build_srccol.py" "$S/s17_shortcut.bin" "$S/s17b_srccol.bin" | tail -2 | head -1
  echo "== 18 Filter: the core, the FILTER key"
  "$PY" -I "$FL/src/build_filter.py" "$S/s17b_srccol.bin" "$S/s18_filter.bin" "$MK2" | tail -1
  echo "== 19 Filter: the TRACK FILTER screens (last)"
  "$PY" -I "$FL/src/build_screen.py" "$S/s18_filter.bin" "$S/s19_screen.bin" "$MK2" "$S/s18_filter.bin.syms.json" | tail -2 | head -1
  echo "== wd19 Tweaks: the wide detail waveform (the window to the 1-beat arrows' outer edges, PERFORM the same)"
  "$PY" -I "$TW/src/build_wide.py" "$S/s19_screen.bin" "$S/wd19_wide.bin" "$S" | head -1
  echo "== 19b Key Shift: the GUI (its hooks in front of the Filter's)"
  # on the wide stage's output (its KEY SHIFT view makes the main renderer's surface itself:
  # x / width read from its input); the Filter's syms (SLOT, LAST, SCR) are passed unchanged - wd19 moves none of them
  "$PY" -I "$KS/src/build_keyshift.py" "$S/wd19_wide.bin" "$S/ks19b_keyshift.bin" "$APP700" "$MK2" "$S/s19_screen.bin.syms.json" | head -1
  echo "== bp19 Tweaks: BPM with two decimals (the info bar's overview row 16 px left, SYNC / MASTER / BPM box wider)"
  "$PY" -I "$TW/src/build_bpm2.py" "$S/ks19b_keyshift.bin" "$S/bp19_bpm2.bin" "$S/ks19b_keyshift.bin.syms.json" \
      "$S/s11_qbv.bin.syms.json" "$S/s15b_needle.bin.syms.json" "$S/s15c_instd.bin.syms.json" \
      --s19 "$S/s19_screen.bin.syms.json" --s03c "$S/s03c_arrows.bin.syms.json" --tempo "$S/s15j_tempo.bin.syms.json" | head -1
  # full: stage 19c writes build/s19c_keyshift_dsp.bin (outside stages/: not a stage-glob file),
  # stage 26 PHASE METER STACKED then writes the final app; no8hc has no stage 26 (19c = its final app)
  local S19C="$FINAL"
  [ "$V" = full ] && [ $PMB = 0 ] && S19C="$OUT/s19c_keyshift_dsp.bin"
  echo "== 19c Key Shift: the pitch shift (the 700's own DSP program)"
  "$PY" -I "$KS/src/build_keyshift_dsp.py" "$S/bp19_bpm2.bin" "$S19C" "$S/bp19_bpm2.bin.syms.json" | tail -2 | head -1
  if [ "$V" = full ] && [ $PMB = 0 ]; then
    # PHASE METER STACKED in full too: the same module at the same place as dspcpu's
    # (0x092f4000..0x092fc000; full's image ends at 19c's area, ~0x092e01b4: build_stacked extends it with zeros to
    # 0x092fc000, the module in that gap), its hooks in front of the same three heads (the MAIN refresh in the Filter's
    # screen-table copy, TOUCH_LIT after Key Shift's ks_touch, the DbCli dispatcher word). No DSP byte
    echo "== 26 PHASE METER STACKED (the other decks' waveforms in the phase meter area; tap there = TYPE 1 / 2 / STACKED; last)"
    "$PY" -I "$TW/src/build_stacked.py" "$S19C" "$FINAL" "$S" --stock "$APP700" | tail -1
  fi

  echo "== checks"
  # check_combined compares the Shortcut Screen ids with the Shortcut project's own build of the same sources: the
  # dspcpuflac base chain (TW_PM_STACKED=0, no STACKED tile / art) gets that reference built with the same knob, here
  local SCREF="$SC/build/shortcut.bin"
  if [ $PMB = 1 ]; then
    SCREF="$OUT/shortcut_pm0.bin"
    "$PY" -I "$SC/src/build_shortcut.py" "$APP700" "$SCREF" "$MK2" "$RUBY" | tail -1 | sed 's/^/shortcut reference (TW_PM_STACKED=0): /'
  fi
  if [ "$V" = full ]; then
    # (check_combined on the Filter-final app: its chain heads are the Filter's; Key Shift's own check follows)
    "$PY" -I "$HERE/src/check_combined.py" "$APP700" "$S" "$S/s19_screen.bin" "$MK2" "$HC/build/xdj700_app_8hotcues.bin" "$BJ/build/xdj700_app_beatjump.bin" \
        "$SCREF" "$BJ/build/xdj700_app_bj_arrows.bin" "$FL/build/filter.bin"
    # (verify_ov on stage 2's output, told --hc4-overview=0: it checks the layer is really absent -
    # entry stock, no ov_* / MKTAB / OVSCR syms, no word pointing at the drawer - instead of running the routine)
    (cd "$HC/src" && "$PY" -I verify_ov.py "$S/s02_hc4.bin" "$S/s02_hc4.bin.syms.json" --hc4-overview=0 | tail -1)
    (cd "$HC/src" && "$PY" -I verify_padstate.py "$FINAL" "$S/s02_hc4.bin.syms.json" | tail -1)
    (cd "$HC/src" && "$PY" -I verify_delete.py "$FINAL" "$S/s02_hc4.bin.syms.json" | tail -1)
    (cd "$HC/src" && "$PY" -I verify_ident.py "$FINAL" "$S/s02_hc4.bin.syms.json" | tail -1)
  else
    "$PY" -I "$HERE/src/check_combined.py" "$APP700" "$S" "$S/s19_screen.bin" "$MK2" - "$BJ/build/xdj700_app_beatjump.bin" \
        "$SCREF" "$BJ/build/xdj700_app_bj_arrows.bin" "$FL/build/filter.bin"
  fi
  [ $PMB = 1 ] || t41 $V "$OUT"             # (dspcpuflac's base: checked on its whole chain, in build_dsp)
  # the Beat Jump project's tests on stages 3 / 3b (verify_range rebuilds stage 3b from stage 3: the same bytes)
  # (verify_range builds stage 3b again when it imports build_range: into a scratch file, then compared)
  (cd "$BJ/src" && BJR_GATE=1 BJR_CHAIN="$S/s03_bj.bin.syms.json" "$PY" -I verify_range.py "$S/s03_bj.bin" "$S/vr_s03b.bin" "$APP700" "$MK2" | tail -1)
  cmp "$S/vr_s03b.bin" "$S/s03b_range.bin" && rm -f "$S/vr_s03b.bin" "$S/vr_s03b.bin.syms.json"
  (cd "$BJ/src" && "$PY" -I verify_arrows.py "$S/s03b_range.bin" "$S/s03c_arrows.bin" | tail -1)
  (cd "$BJ/src" && "$PY" -I verify_grey.py "$S/s03b_range.bin" | tail -1)
  if [ "$V" = full ]; then
    (cd "$HC/src" && "$PY" -I verify_unpack.py "$S/s02_hc4.bin" "$S/s02_hc4.bin.syms.json" "$MK2" --hc4-overview=0 | tail -1)
  fi
  # the projects' own interpreter tests, on the stage outputs (or the final app where the code under test is unchanged)
  # --syms: each verifier's hard-coded RAM / cave constants must equal the colour stages' symbols
  local CWS=(--syms "$S/s04_rgb.bin.syms.json" --syms "$S/s06_overview.bin.syms.json" --syms "$S/s09_link.bin.syms.json")
  (cd "$RGB/src" && "$PY" -I verify_rgb.py "$FINAL" $CWS | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_band3.py "$FINAL" $CWS | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_band3.py "$FINAL" perform $CWS | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_overview.py "$FINAL" "$MK2" | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_overview_band3.py "$FINAL" $CWS | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_rgb.py "$FINAL" perform $CWS | tail -1)
  # the one RGB body (far page + 0x1800) and the per-screen entries / finishes / configs: ten
  # planted mutants, each must fail a view
  (cd "$RGB/src" && "$PY" -I verify_rgb.py "$FINAL" --mutate | tail -1)
  (cd "$RGB/src" && RGB_UTILITY_SHARED=1 "$PY" -I verify_toggle.py "$FINAL" "$S/s05_toggle.bin.syms.json" | tail -1)
  # verify_link / verify_anlzfix find s09's db_pre through the DbCli dispatcher word 0x08b7ab58;
  # in full stage 26 (STACKED) heads that word (st_disp, s09's db_pre in its _prev word), so they run on stage 26's
  # input $S19C - as dspcpu's LINK colour path is checked on this full app, not on its own final (whose s26 hooks the same
  # word). verify_stacked below proves FINAL = $S19C + the module + the 3 hook words, each old value in its _prev word
  (cd "$RGB/src" && "$PY" -I verify_link.py "$S19C" $CWS | tail -1)
  # verify_link.py above already ran verify_anlzfix.py --require (s09 syms ANLZFIX=1); here its
  # 20 planted mutants on $S19C (as above), each must fail a named check
  (cd "$RGB/src" && "$PY" -I verify_anlzfix.py "$S19C" --require --mutate | tail -1)
  # (C2-lite, Colored Waveforms LINK_C2, default 1) c2_init on the boot pool word 0x08cb8970 (the EDB_SEM
  # boot-semaphore rule: pool + 0x20 held at 0 across its edbmalloc / free, restored), the patch table (13 words: 10
  # runtime-rewritten literals + 3 checked, every C1 value the image's; no loaded literal of RGBBUF / BUF5 / BUF7 outside
  # it), tagok's TAG_MAX 0x200000, tg_guard on the memset pool word 0x08d033d8; + its planted mutants (the standalone's
  # unchanged, incl. the two EDB_SEM ones); then the fetch / renderer suites again in the C2 state (--c2: the image as
  # c2_init leaves it on the player; no --syms there: the C2 state moves BUF5 / BUF7 off the stage symbols, which the C1 runs
  # above check).  The readout (LINK_C2_READOUT) is a test build: check_env refuses it, and
  # verify_c2init checks edbmalloc's MM_alloc pool word and the UTILITY version getter word are not its (s15f owns 0x08dd1a84)
  if [ "$("$PY" -I -c 'import json, sys; print(json.load(open(sys.argv[1])).get("C2", 0))' "$S/s09_link.bin.syms.json")" = 1 ]; then
    (cd "$RGB/src" && "$PY" -I verify_c2init.py "$FINAL" --mutate | grep -v '^    ' | tail -2)
    (cd "$RGB/src" && "$PY" -I verify_link.py "$S19C" --c2 | tail -1)          # ($S19C, see above)
    (cd "$RGB/src" && "$PY" -I verify_rgb.py "$FINAL" --c2 | tail -1)
    (cd "$RGB/src" && "$PY" -I verify_rgb.py "$FINAL" perform --c2 | tail -1)
    (cd "$RGB/src" && "$PY" -I verify_band3.py "$FINAL" --c2 | tail -1)
    (cd "$RGB/src" && "$PY" -I verify_band3.py "$FINAL" perform --c2 | tail -1)
  fi
  # LINK track settings (build_link.py): the sync (0x08da1ce0) and the load latch (FUN_08cfa48c), every per-track
  # reader on TRKCOLP / TRKPHO, the pick side on the own values, the conditions mutation-checked; then the five renderer
  # tests again with the LINK track's colour TRKCOL driving them (RGB_VERIFY_TRK=1: TRKCOLP -> TRKCOL)
  (cd "$RGB/src" && "$PY" -I verify_linkset.py "$FINAL" "$S/s12_wcp.bin.syms.json" --mutate | tail -2)
  (cd "$RGB/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_rgb.py "$FINAL" | tail -1)
  (cd "$RGB/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_band3.py "$FINAL" | tail -1)
  (cd "$RGB/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_band3.py "$FINAL" perform | tail -1)
  (cd "$RGB/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_overview.py "$FINAL" "$MK2" | tail -1)
  (cd "$RGB/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_overview_band3.py "$FINAL" | tail -1)
  (cd "$RGB/src" && RGB_VERIFY_TRK=1 "$PY" -I verify_rgb.py "$FINAL" perform | tail -1)
  # the one MY SETTINGS engine on the final app: rows, target matrix (own / LINK peer / fallbacks),
  # the not-usable-peer silent no-ops, ticks, and ds_write against the stock setter FUN_08cfac26
  "$PY" -I "$HERE/../lib/xdjtools/verify_myrows.py" "$FINAL" "$S/s16_mysettings.bin.syms.json" | tail -1
  (cd "$RGB/src" && "$PY" -I verify_mode_byte.py "$FINAL" | tail -1)
  # TW_B5_EXTMASK=0xc0: the Colored Waveforms waveform-colour hook owns byte 5 bits 6..7 of the shared settings record
  (cd "$TW/src" && TW_COLOURS_FROM_LIST=$CFL TW_QV=$(TWSYM "$S/s11_qbv.bin.syms.json" QV) TW_WS=$(TWSYM "$S/s12_wcp.bin.syms.json" WS) \
      TW_BV=$(TWSYM "$S/s13_brake.bin.syms.json" BV) TW_FREE_ID=$(TWSYM "$S/s03c_arrows.bin.syms.json" CMAX_A) TW_B5_EXTMASK=0xc0 \
      TW_BJR_VAR=$(TWSYM "$S/s03b_range.bin.syms.json" VAR_RANGE) TW_RC_HOOK=$(TWSYM "$S/s01_hotcue.bin.syms.json" rc_hook) \
      TW_MC=$(TWSYM "$S/s15h_mono.bin.syms.json" MC) TW_GATE=$(TWSYM "$S/s15i_gate.bin.syms.json" VAR_GATE) \
      TW_BP=$("$PY" -I -c 'import json,sys; print(hex(json.load(open(sys.argv[1]))["bp"]["VAR_BP"]))' "$S/bp19_bpm2.bin.syms.json") \
      "$PY" -I verify_hotcue.py "$FINAL" | tail -1)          # (TW_MC: the s15h MONO code byte; TW_BP: bp19's BPM bit word)
  # the flash settings record on the final app: ownership table, every chained pack / unpack hook, random round trips
  # (docs/SETTINGS_RECORD.md). Strict: the waveform colour sits in byte 5 bits 6..7 and overlaps no other field
  "$PY" -I "$HERE/src/check_settings.py" "$FINAL" "$S" --stock "$APP700" | tail -1
  # the Filter's own logic tests (the FILTER key, MY TAG) on the Combined stage
  (cd "$FL/src" && "$PY" -I verify_tap.py "$S/s19_screen.bin" "$S/s18_filter.bin.syms.json" | tail -1)
  (cd "$FL/src" && "$PY" -I verify_info.py "$S/s19_screen.bin" "$S/s19_screen.bin.syms.json" | tail -1)
  # the TRACK FILTER screen's touch model (the NXS2's), its key strip and BPM / +-% keypad
  (cd "$FL/src" && "$PY" -I verify_touch.py "$S/s19_screen.bin" "$S/s19_screen.bin.syms.json" | tail -1)
  # the Filter's MY TAG / info view frames as strips (its shared buffer 136 KB, Key Shift grows
  # it to its own 162 KB): nodes vs the MK2 records, the refresh's node indices, pixels, lookup, GUI loader, render
  (cd "$FL/src" && "$PY" -I verify_strips.py "$S/s19_screen.bin" "$S/s19_screen.bin.syms.json" "$MK2" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_phasemeter.py "$S/s10_phasemeter.bin" | tail -1)
  (cd "$TW/src" && TW_HC_SYMS="$S/s01_hotcue.bin.syms.json" "$PY" -I verify_qbv.py "$S/s11_qbv.bin" | tail -1)
  # (the reference app of verify_wcp = the stage's input: the RGB hooks sit inside the same two rasterizers, so "unchanged
  #  between the blocks" means unchanged by this stage; the window / line blocks there are still the stock ones)
  (cd "$TW/src" && "$PY" -I verify_wcp.py "$S/s12_wcp.bin" "$S/s11_qbv.bin" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_brake.py "$S/s13_brake.bin" "$APP700" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_markers.py "$S/s14_markers.bin" "$APP700" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_font.py "$S/s15_font.bin" "$APP700" "$MK2" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_needle.py "$S/s15b_needle.bin" "$S/s15_font.bin" "$MK2" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_instd.py "$S/s15c_instd.bin" "$S/s15b_needle.bin" "$MK2" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_fps.py "$S/s15d_fps.bin" "$S/s15c_instd.bin" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_rows.py "$S/s15e_rows.bin" "$S/s15d_fps.bin" "$MK2" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_version.py "$S/s15f_version.bin" "$S/s15e_rows.bin" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_logo.py "$S/s15g_logo.bin" "$S/s15f_version.bin" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_srccol.py "$S/s17b_srccol.bin" "$S/s17_shortcut.bin" | tail -1)
  # MONO WAVEFORM COLOR on its stage (record hooks incl. the boot unpack over all 256 byte-6
  # values, mono_sync per code / TRKP / TRKS / ColorID, the wrappers against the stock memset, the UTILITY row and the font
  # widths) and on the final app (nothing after s15h moved its words); the blue loops' GRAD14 lookup = the packer path
  # (Colored Waveforms verify_blue, side by side with its reference twin, FPSCR incl., each MONO set poked)
  (cd "$TW/src" && "$PY" -I verify_mono.py "$S/s15h_mono.bin" "$S/s15g_logo.bin" "$S" | tail -1)
  (cd "$TW/src" && "$PY" -I verify_mono.py "$FINAL" "$S/s15g_logo.bin" "$S" --final | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_blue.py "$FINAL" "$APP700" --mono "$S/s15h_mono.bin.syms.json" | tail -1)
  # GATE CUE on its stage (row, record bits, PLAY wrappers + mutants) and on the final app
  (cd "$TW/src" && "$PY" -I verify_gate.py "$S/s15i_gate.bin" "$S/s15i_gate.bin.syms.json" --in "$S/s15h_mono.bin" --mutate | tail -1)
  (cd "$TW/src" && "$PY" -I verify_gate.py "$FINAL" "$S/s15i_gate.bin.syms.json" --final --in "$S/s15i_gate.bin" \
      --bp "$S/bp19_bpm2.bin.syms.json" | tail -1)
  # FINE TEMPO on its stage with bp19's VAR_BP in its two words (the real fader handler on the interpreter in both modes:
  # OFF = the input's stock handler, ON = the fine model; every raw position in steps of 4, four ranges, seven centre
  # words, the 0.00 band edge, the fresh path, sweeps, the centre detent, the switch with the fader still, TEMPO RESET,
  # each block alone for every q, the domain, mutants) and on the final app (handler / tables = s15j's with bp19's
  # VAR_BP words, nothing reads q or the steps table; the quick suite on its own handler)
  "$PY" -I "$TW/src/verify_tempo.py" "$S/s15j_tempo.bin" "$S/s15i_gate.bin" --bp "$S/bp19_bpm2.bin.syms.json" \
      --final "$FINAL" --mutate | tail -1
  # the MY SETTINGS fields end to end on the final app: the real DUPLICATION sender
  # against the stock one, the SAVE tail, LOAD / LINK, one settings pack per LOAD through the stock callers
  (cd "$TW/src" && "$PY" -I verify_dup.py "$FINAL" "$S/s01_hotcue.bin.syms.json" "$S/s10_phasemeter.bin.syms.json" \
      "$S/s11_qbv.bin.syms.json" "$APP700" | tail -1)
  # the Shortcut Screen against its input (every stock object, image and mode as there), its touch and tiles on its stage
  # (the Filter stages after it add their own panels, screens and hooks in front: check_combined.py follows the chains)
  (cd "$SC/src" && "$PY" -I verify_panel.py "$S/s16_mysettings.bin" "$S/s17_shortcut.bin" "$MK2" "$RUBY" | tail -1)
  (cd "$SC/src" && "$PY" -I verify_mode.py "$S/s16_mysettings.bin" "$S/s17_shortcut.bin" "$MK2" | tail -1)
  (cd "$SC/src" && "$PY" -I verify_touch.py "$S/s17_shortcut.bin" | tail -1)
  (cd "$SC/src" && "$PY" -I verify_catmask.py "$S/s17_shortcut.bin" "$MK2" | tail -1)   # (the category mask)
  # the page context the XDJ-1000MK2's way: the rule by the mode left (its FUN_09517e80), the
  # loaded track (the 700's own FUN_08cf9660 / FUN_08cf9d58 run) and the browse source against the MK2's own FUN_092ba8c4,
  # the entry / re-entry / UPDATE_LIST picks
  (cd "$SC/src" && "$PY" -I verify_ctx.py "$S/s17_shortcut.bin" "$MK2" | tail -1)
  (cd "$SC/src" && "$PY" -I verify_matching.py "$S/s17_shortcut.bin" "$APP700" | tail -1)
  # Key Shift against the Filter-final app: only its hooks differ, every chain kept; its renderer, key parser, touch
  # areas, title / load / key mapper hooks on the interpreter against their models
  "$PY" -I "$KS/src/verify_keyshift.py" "$S/wd19_wide.bin" "$S/ks19b_keyshift.bin" "$MK2" "$S/s19_screen.bin.syms.json" | tail -1
  # the wide detail waveform against the Filter-final app: the byte diff = its declared writes,
  # the surfaces / copies / constants, Key Shift's own surface (S6), the grid line loops and gs_scan against the stock
  # code (S8 / S9); the whole main and PERFORM rasterizers with the MK2 markers on the interpreter against the stock
  # geometry column for column (16 cases x 3 alignments, again with gs_scan's exits poisoned: D5), and its mutants
  (cd "$TW/src" && "$PY" -I verify_wide.py "$S/s19_screen.bin" "$S/wd19_wide.bin" "$S" --ks "$S/ks19b_keyshift.bin" --mutate | tail -1)
  # BPM with two decimals against Key Shift's GUI stage, in both modes: the byte diff = its hooks, area and zero-filled
  # art (OFF = the stock records / touch table / plane immediates); the switch, the tap, the record bit, the plane
  # creates / moves, the image lookup (OFF = the stock art, ON = wide; slots, cache pushes) and the digits on the
  # interpreter; mutants
  "$PY" -I "$TW/src/verify_bpm2.py" "$S/ks19b_keyshift.bin" "$S/bp19_bpm2.bin" --stock "$APP700" | tail -1
  # Key Shift stage 2 against its input (bp19): only the DSP gap / sites, the deck block literal and its MAIN code differ;
  # the sites re-decoded, ks_blk on the interpreter, the resampler bookkeeping on the host
  "$PY" -I "$KS/src/verify_keyshift_dsp.py" "$S/bp19_bpm2.bin" "$S19C" | tail -1
  if [ "$V" = full ] && [ $PMB = 0 ]; then
    # STACKED on full: its unit tests (module on the interpreter + mutants) and the stage check
    # (byte diff = the module + 3 hook words, the zero extension, the hooks' chains, the module's calls)
    "$PY" -I "$TW/src/test_stacked.py" > "$OUT/test_stacked.txt" ||
      { grep -v "^  caught" "$OUT/test_stacked.txt"; echo "make.sh: test_stacked FAILED - $V not packed" >&2; exit 1; }
    tail -1 "$OUT/test_stacked.txt"
    "$PY" -I "$TW/src/verify_stacked.py" "$S19C" "$FINAL" "$S" --stock "$APP700" | tail -1
  fi
  guard_inplace $V "$OUT" "$FINAL"
  if [ $PMB = 1 ]; then
    # dspcpuflac's base: checked, not packed (its stage 19c output is no deliverable); stamp = the sources
    # with TW_PM_STACKED=0 (srchash sees it: SRC is dspcpuflac's own, set in build_dsp)
    echo "$SRC" > "$OUT/base.stamp"
    echo "(dspcpuflac base chain checked: $OUT)"
    return 0
  fi

  echo "== pack"
  "$PY" -I "$TW/tools/pack_upd.py" "$ORIG" "$FINAL" "$UPD"
  local VU; VU=$("$PY" -I "$TW/src/verify_upd.py" "$ORIG" "$UPD" "$FINAL" "$LZ"); print -r -- "$VU" | tail -4
  shasum -a 256 "$UPD" "$FINAL" | tee "$OUT/SHA256SUMS"
  manifest $V "$OUT" "$UPD" "$FINAL" "$VU"
  echo "brick_guard --in-place $(tail -1 "$OUT/brick_guard.txt")" >> "$OUT/MANIFEST"
  t41_manifest $V "$OUT"
  [ "$V" = full ] && echo "stacked $(tail -1 "$OUT/test_stacked.txt"); module $("$PY" -I -c 'import json, sys; y = json.load(open(sys.argv[1]))["stacked"]; print("%#x..%#x sha256 %s" % (y["ST_BASE"], y["ST_END"], y["blob_sha256"][:16]))' "$FINAL.syms.json")" >> "$OUT/MANIFEST"
  [ "$V" = full ] && echo "$SRC" > "$HERE/build/full.stamp"
  return 0
}

# the full build's stages / checks are current only if its stamp (written after its last check
# and its pack) holds the current source hash; else dsp / dspcpu rebuild full first (a half-finished or older full
# build must never be reused and mixed with new symbols)
full_current() {
  [ -f "$HERE/build/xdj700_app_combined.bin" ] && [ -f "$HERE/build/stages/s02_hc4.bin.syms.json" ] && \
    [ -f "$HERE/build/stages/bp19_bpm2.bin" ] && [ "$(cat "$HERE/build/full.stamp" 2>/dev/null)" = "$SRC" ] && \
    { echo "(full build current: sources $SRC)"; return 0; }
  echo "(full build stale or missing: rebuilding it first)"; return 1
}

# dspcpuflac's base chain (build_variant dspcpuflac) is current only if its stamp holds dspcpuflac's source
# hash (SRC with TW_PM_STACKED=0, set by build_dsp cpuflac): never mixed with full's build/stages / full.stamp
base_current() {
  local O="$HERE/build/dspcpuflac/base"
  [ -f "$O/xdj700_app_base_s19c.bin" ] && [ -f "$O/stages/s02_hc4.bin.syms.json" ] && [ -f "$O/stages/bp19_bpm2.bin" ] && \
    [ "$(cat "$O/base.stamp" 2>/dev/null)" = "$SRC" ] && { echo "(dspcpuflac base chain current: sources $SRC)"; return 0; }
  echo "(dspcpuflac base chain stale or missing: rebuilding it first)"; return 1
}

# the DSP-mod project's port8 program (route B's DSP side), built there; rebuilt when its sources are newer than it (they include
# the docs files port8.py reads - the alignment, the constant listing, the site list - and dsp_patch.py's
# sh4_midmgr.py with its origins table; the same list as that project's make.sh p8_build)
port8_app() {
  local P8="$1" D="${1:h:h}" s
  for s in "$D/src/port8.py" "$D/src/dsp_patch.py" "$D/src/c6x.py" "$D/src/sh4_midmgr.py" "$D/docs/dsp_align_700_mk2.txt" \
           "$D/docs/dsp_consts_700.txt" "$D/docs/dsp_port8_sites.txt" "$D/docs/sh4_midmgr_origins.json" \
           "$D/../lib/xdjtools/c6x.py" "$D/../lib/bin/c6xdis_raw"; do        # (src/c6x.py: a shim)
    [ -f "$s" ] || { echo "make.sh: port8 input $s missing" >&2; exit 1; }
    [ -f "$P8" ] && [ "$P8" -nt "$s" ] || { (cd "$D" && CPUFLAC=0 FLAC=0 ROUTE=port8 PY="$PY" zsh ./make.sh) >/dev/null; return; }
  done
}

# stage 20 on the full build (its stages and final app are reused when present)
build_dsp() {
  local FULL="$HERE/build" OUT="$HERE/build/dsp" S="$HERE/build/stages" DSPP="$HERE/../XDJ700 DSP mod - 8 hot cues + flac + key shift/src/mk2core"
  local V=dsp GP=0 LL=0 CL=0
  if [ "$1" = cpuflac ]; then
    # dspcpuflac: its own base chain (TW_PM_STACKED=0, exported for every stage builder / verifier below and
    # in the source hash: MANIFEST, base.stamp), CPU lossless (CL=1: stage 23 CPUDEC_LOSSLESS=1), no stage 25 / 26
    V=dspcpuflac; GP=1; CL=1; OUT="$HERE/build/dspcpuflac"; S="$OUT/base/stages"
    local -x TW_PM_STACKED=0
    local SRC; SRC=$(srchash)
    echo "sources $SRC (dspcpuflac: TW_PM_STACKED=0)"
    base_current || build_variant dspcpuflac
  else
    full_current || build_variant full
  fi
  [ "$1" = cpu ] && { V=dspcpu; GP=1; LL=1; OUT="$HERE/build/dspcpu"; }
  # the DbComm list walk (transplant.py MK2CORE_FWDWALK / MK2CORE_BACKWALK)
  # pre-opens the previous / next list track inside the fill job, past the deck's load message: without lossless (LL=0,
  # the dsp variant: no MK2 FLAC code, no DSP decoder) a FLAC neighbour would reach the port8 DSP raw as the MK2-only
  # request type 5. So dsp builds both walks off (the GETTRACK stub), whatever the shell says; dspcpu takes
  # the knobs as set (default: both on; its DSP takes request types 5 / 6, the MK2 way). Passed to transplant.py and to
  # its verifier.
  # LLX: dspcpu's FLAC / ALAC the XDJ-1000MK2's way - the MK2's own FLAC / ALAC code in stage 20 (its
  # verifier and reloc_scan read the same switches; check_env MANAGED), the DSP decoder in stage 25
  # dspcpuflac (CL=1): the walks at their knobs (default on) - a FLAC neighbour is decoded on the CPU
  local -a WALK=() LLX=()
  [ $LL = 1 ] || [ $CL = 1 ] || WALK=(MK2CORE_FWDWALK=0 MK2CORE_BACKWALK=0)
  [ $LL = 1 ] && LLX=(MK2CORE_FLAC=1 MK2CORE_ALAC=1)
  mkdir -p "$OUT"
  echo "######## variant: $V"
  # route B (DSP-mod project docs/ROUTE_B.md): the XDJ-1000MK2's DJcont engine on the 700's OWN DSP program enlarged to 9
  # cue slots (port8) - the MK2's DSP program bricked a real player (its start-up code sets the DSP's SDRAM up for the
  # MK2 board).  The port8 DSP program comes from the DSP-mod project's port8 build (only its DSP area is used).
  local P8APP="$DSPP/../../build/xdj700_app_8hotcues_port8.bin"
  port8_app "$P8APP"
  echo "== 20 DSP mod (8 hot cues): the XDJ-1000MK2 engine (transplant)"
  # (from the full build's stage bp19, after the Key Shift screens: its pitch shift comes last here, stage 24, once the
  # port8 DSP program and the XDJ-1000MK2 engine's deck block writer are in place)
  cp "$S/bp19_bpm2.bin" "$OUT/combined_full.bin"
  local FINAL="$OUT/xdj700_app_combined_$V.bin" UPD="$OUT/XDJ700M.UPD" CORE="$OUT/s20_mk2core.bin"
  local RBOUT="$OUT/s21_routeb.bin" FS="$OUT/s22_failsafe.bin" CD23="$OUT/s23_cpudec.bin" KSO="$FINAL"
  [ $LL = 1 ] && KSO="$OUT/s24_keyshift.bin"           # (dspcpu: stage 25 -> LLO, stage 26 writes the final app)
  local LLO="$OUT/s25_lldsp.bin"
  # the DSP program for the start-up upload is PINNED at 0x09300000. Moving it (to the image end rounded up, 0x092d0000)
  # would give +23 KB of flash but no extra RAM (0x09300000.. is the LINK RGB buffer after boot) and cut the room for
  # stages 21..24 from ~219 KB to 27 KB. Pinned, every DSP-side byte and the upload chain (4 uploader blob pointers,
  # version literal, the failsafe's clear range - brick_guard [chain]) stay as route B has them; the free run below it
  # is zeros in the file.
  # check_env MANAGED: a value from the shell is refused.
  local DSPB=0x09300000
  # the copy tool's guards and their test: no false entry may turn live MK2 code into a relocated literal
  (cd "$DSPP" && env $LLX "$PY" -I test_inventory.py) > "$OUT/test_inventory.txt" ||
    { cat "$OUT/test_inventory.txt"; echo "make.sh: test_inventory FAILED - $V not built" >&2; exit 1; }
  tail -1 "$OUT/test_inventory.txt"
  (cd "$DSPP" && MK2CORE_DSP=$DSPB MK2CORE_GRID_POOL=$GP MK2CORE_HC4_SYMS="$S/s02_hc4.bin.syms.json" \
      MK2CORE_BJR_SYMS="$S/s03b_range.bin.syms.json" MK2CORE_QV=$(TWSYM "$S/s11_qbv.bin.syms.json" QV) env $WALK $LLX "$PY" -I transplant.py "$OUT/combined_full.bin" "$CORE") | tail -1
  "$PY" -I -c 'import json, os, sys; d = json.load(open(sys.argv[1]))["dsp_base"]; e = 0x08000000 + os.path.getsize(sys.argv[2])
room = d - e; ok = d == int(sys.argv[3], 16) == 0x09300000 and room >= 0x200
print(("  ok  " if ok else "  FAIL") + " DSP program pinned at %#x (MK2CORE_DSP %s, audit T4-5), input end %#x, %d B below it for stage 24 (needs >= 512)" % (d, sys.argv[3], e, room)); sys.exit(0 if ok else 1)' \
      "$CORE.syms.json" "$OUT/combined_full.bin" "$DSPB"
  # carry-over must be what MK2CORE_CARRY asks for (default on): a stage 2 whose syms made the
  # transplant think hc4's own overview markers still run would turn it off without a word
  "$PY" -I -c 'import json, os, sys; c = json.load(open(sys.argv[1]))["carry"]; want = os.environ.get("MK2CORE_CARRY", "1") != "0"
ok = c is not None and c["on"] == want
print(("  ok  " if ok else "  FAIL") + " hot cue carry-over %s, MK2CORE_CARRY asks %s%s" % ("on" if c and c["on"] else "off", "on" if want else "off", "" if ok else ": carry-over silently off"))
sys.exit(0 if ok else 1)' "$CORE.syms.json"
  echo "== 21 route B: the 700's own 9-slot DSP program, shared-memory layout translated"
  (cd "$DSPP" && "$PY" -I routeb.py "$CORE" "$P8APP" "$RBOUT") | tail -1
  echo "== 22 safety net: a DSP that does not start enters the emergency updater (USB recovery), not a dead player"
  "$PY" -I "$DSPP/../failsafe.py" "$ORIG" "$RBOUT" "$FS"
  local -a CD=(CPUDEC_PASS_FLAC=$LL)
  if [ $CL = 1 ]; then
    # dspcpuflac: libFLAC on the SH-4, a FLAC file handed to the engine as a 16-bit AIFF
    # (ALAC refused, E-8305: vfile.c's CD_ALAC never defined)
    CD=(CPUDEC_LOSSLESS=1)
    echo "== 23 FLAC + 24-bit WAV / AIFF decoded on the main CPU as 16-bit AIFF (libFLAC), inside the image after the safety net"
  elif [ $LL = 1 ]; then
    echo "== 23 24-bit WAV / AIFF as 16 bit, a FLAC file passed raw (the DSP decodes it), inside the image after the safety net"
  else
    echo "== 23 24-bit WAV / AIFF as 16 bit (route B's DSP stops on 24-bit PCM), inside the image after the safety net"
  fi
  # PCM only in both variants (the CPU decodes nothing): dspcpu passes a FLAC file raw (CPUDEC_PASS_FLAC=1)
  env CPUDEC_INSIDE=1 $CD "$PY" -I "$DSPP/../cpudec/build_cpudec.py" "$FS" "$CD23" | sed -n '1p;3p'
  echo "== 24 Key Shift: the pitch shift on the port8 DSP program, sent by the XDJ-1000MK2 engine's deck block writer"
  "$PY" -I "$KS/src/build_keyshift_dsp.py" "$CD23" "$KSO" "$S/bp19_bpm2.bin.syms.json" "$CD23.syms.json" \
      --stock "$APP700" | grep "^MAIN:\|^the free run"
  if [ $LL = 1 ]; then
    # the DSP mod's stage 25, as its make.sh flac: the October hooks in the port8 DDR program's 0xff gap after
    # Key Shift's code (0xc005ae00..0xc005f000) + the 13 engine calls retargeted; the module (backspin-dj FLAC + ALAC,
    # design B) appended and written to DSP SDRAM 0xc1f40000 by ll_up at the uploader's state 3 (literal 0x08c37910);
    # dsp_up's clear extended over it. No bootstrap / start-up / EMIF / SDRAM / PLL / MAR / cache byte (brick_guard)
    echo "== 25 FLAC / ALAC on the 700's own DSP (the October hooks + the backspin-dj module, uploaded at the start-up's upload)"
    "$PY" -I "$DSPP/../lldsp/build_lldsp.py" stage "$KSO" "$LLO" | tail -2
    # PHASE METER STACKED: the other linked decks' waveforms stacked in the phase meter area
    # (Tweaks src/stacked: one C module in the zero gap 0x092f4000..0x092fc000 between Key Shift's area and the pinned DSP
    # program, hooks in front of the MAIN refresh in the Filter's screen-table copy, TOUCH_LIT and the DbCli dispatcher
    # word); the setting's third value is stage 10's, its MY SETTINGS row s16's, its SHORTCUT tile s17's. No DSP byte
    echo "== 26 PHASE METER STACKED (the other decks' waveforms in the phase meter area; tap there = TYPE 1 / 2 / STACKED)"
    "$PY" -I "$TW/src/build_stacked.py" "$LLO" "$FINAL" "$S" --stock "$APP700" | tail -1
  fi
  echo "== checks"
  (cd "$DSPP" && MK2CORE_GRID_POOL=$GP env $WALK $LLX "$PY" -I verify_transplant.py "$OUT/combined_full.bin" "$CORE") | tail -1
  (cd "$DSPP" && "$PY" -I verify_pre8.py "$CORE") | tail -1
  (cd "$DSPP" && MK2CORE_HC4_SYMS="$S/s02_hc4.bin.syms.json" "$PY" -I verify_own8.py "$OUT/combined_full.bin" "$CORE") | tail -1
  (cd "$DSPP" && "$PY" -I verify_slot9.py "$CORE") | tail -1          # (the 9-slot renew table)
  (cd "$DSPP" && "$PY" -I verify_list8.py "$OUT/combined_full.bin" "$CORE") | tail -1          # (the 8-entry GUI deck-slot list)
  (cd "$DSPP" && "$PY" -I verify_list8.py "$OUT/combined_full.bin" "$FINAL") | tail -1          # (the list8 checks on the final app)
  (cd "$DSPP" && "$PY" -I verify_routeb.py "$CORE" "$P8APP" "$RBOUT") | tail -1
  "$PY" -I "$DSPP/../verify_failsafe.py" "$ORIG" "$RBOUT" "$FS" | tail -1
  "$PY" -I "$DSPP/../cpudec/verify_cpudec.py" "$FS" "$CD23" | tail -1
  "$PY" -I "$KS/src/verify_keyshift_dsp.py" "$CD23" "$KSO" | tail -1
  # dspcpu, stage 25: only the gap, the 13 site words, the uploader literal, L_dhi and the appended tail
  # differ from stage 24; hooks and module fresh builds (no B14, no peripheral / cache address, TSCL / ILC / RILC only);
  # the host test and the C66x hook test (bit-exact FLAC / ALAC, L2 / shared RAM restored); --mutants run in the DSP mod
  [ $LL = 1 ] && "$PY" -I "$DSPP/../lldsp/verify_lldsp.py" "$KSO" "$LLO" | tail -1
  # stage 26: the module's host unit tests + mutants, then the stage's static checks on the final
  [ $LL = 1 ] && { "$PY" -I "$TW/src/test_stacked.py" > "$OUT/test_stacked.txt" ||
    { grep -v "^  caught" "$OUT/test_stacked.txt"; echo "make.sh: test_stacked FAILED - $V not packed" >&2; exit 1; }; tail -1 "$OUT/test_stacked.txt"; }
  [ $LL = 1 ] && "$PY" -I "$TW/src/verify_stacked.py" "$LLO" "$FINAL" "$S" --stock "$APP700" | tail -1
  # no word in the final app points into the stock 4-slot engine records / array B (mirror_sync does not
  # fill them; a MK2CORE_MIRROR_FILL debug build fails here, so it can never be packed)
  "$PY" -I -c 'import array, sys; d = open(sys.argv[1], "rb").read(); w = array.array("I", d[:len(d) & ~3]); assert sys.byteorder == "little"
h = [hex(0x08000000 + 4 * i) for i, v in enumerate(w) if 0x09d2478c <= (v & 0x1fffffff) < 0x09d24d14]
print(("  ok  " if not h else "  FAIL") + " no word in the final app points into the old 4-slot engine records / array B (audit T2-4) %s" % h[:4]); sys.exit(1 if h else 0)' "$FINAL"
  # PTN5: no word in the final app holds PNDR 0xa4050138 in any mirror (the stock 700 keeps
  # pin PTN5 LOW and has none), and the six copied MK2 PNDR pool words still point at s20's private 'ptn5' byte
  "$PY" -I -c 'import array, json, sys; d = open(sys.argv[1], "rb").read(); w = array.array("I", d[:len(d) & ~3]); assert sys.byteorder == "little"
S = json.load(open(sys.argv[2] + ".syms.json")); sp = {tuple(int(x, 16) for x in k.split("-")): v for k, v in S["spans"].items()}
C = lambda a: next(n + a - lo for (lo, hi), n in sp.items() if lo <= a < hi)
h = [hex(0x08000000 + 4 * i) for i, v in enumerate(w) if v & 0x1fffffff == 0x04050138]
p = S.get("ptn5"); bad = [hex(m) for m in (0x09314960, 0x09315e28, 0x093160a0, 0x0931633c, 0x09316afc, 0x09316c80) if p is None or w[(C(m) - 0x08000000) // 4] != p]
ok = not h and not bad
print(("  ok  " if ok else "  FAIL") + " PTN5: no PNDR word in the final app, the 6 MK2 PNDR pool words -> the ptn5 byte %s %s %s" % (hex(p) if p else None, h[:4], bad)); sys.exit(0 if ok else 1)' "$FINAL" "$CORE"
  # stages 21..24 add no reference into s20's zero-filled ranges and run no code into
  # them: fw.dead_refs / fw.fall_ins on the final app over the ranges s20's syms 'retired' name (= own8.HC4_DEAD /
  # transplant.QBV_DEAD, pinned again here and by verify_transplant), and the fills are still zero
  # and the 8 VAR_P8 / SLOT* gate folds (own8.HC4_FOLDS, their halfwords pinned by
  # verify_own8 on s20) are still those halfwords in the final app: the r0 / T hand-offs as s20 wrote them
  "$PY" -I -c 'import json, sys; sys.path.insert(0, sys.argv[3]); import fw, own8, transplant as T
d = open(sys.argv[1], "rb").read(); R = json.load(open(sys.argv[2] + ".syms.json"))["retired"]
h = [tuple(r) for r in R["hc4"]]; q = [tuple(r) for r in R["s11"]]
dd = {a: v for a, (l, v) in own8.HC4_SCAN_DATA.items()} if h else {}; dd.update(T.QBV_SCAN_DATA if q else {})
sc = (own8.HC4_SCAN if h else []) + (T.QBV_SCAN if q else []); en = (own8.HC4_ENTRY if h else []) + (T.QBV_ENTRY if q else [])
bad = fw.dead_refs(d, h + q, sc, data=dd) + fw.fall_ins(d, h + q, en, sc, data=dd) + ["%#x not zero" % lo for lo, hi in h + q if any(d[lo - fw.B:hi - fw.B])]
bad += ["%#x fold" % s for s, o, n, w in (own8.HC4_FOLDS if h else []) if [int.from_bytes(d[s - fw.B + 2 * i:s - fw.B + 2 * i + 2], "little") for i in range(len(n))] != list(n)]
ok = h == own8.hc4_dead_ranges() and q in ([], [T.QBV_DEAD[:2]]) and not bad
print(("  ok  " if ok else "  FAIL") + " T5-16: no reference into, no run-off into the %d ranges s20 zero-filled in the final app, all still zero, the %d folds as s20 wrote them %s" % (len(h + q), len(own8.HC4_FOLDS) if h else 0, bad[:4])); sys.exit(0 if ok else 1)' "$FINAL" "$CORE" "$DSPP"
  # the 8 hot cues stage's interpreter tests on the final app: VAR_P8 reads 1 here, so they run
  # hc4's P8 record / delete paths (rec_cue, rec_pump, rec_send, del_cue; eng_jump -> pe_jump) and skip the stock-DSP cases
  # (s20 zero-fills hc4's dead LRU / register-on-press / delete bridge and folds rec_cue's / del_cue's VAR_P8 gates -
  # 8 folds, own8.HC4_DEAD / own8.HC4_FOLDS; verify_delete / verify_padstate skip exactly the stock-DSP cases (rec_pump,
  # rec_send, the stub, the slot-cache seed) when the app's syms 'retired' list them (hc4_retired.py) and print the count;
  # full runs them all)
  (cd "$HC/src" && "$PY" -I verify_padstate.py "$FINAL" "$S/s02_hc4.bin.syms.json" | tail -1)
  (cd "$HC/src" && "$PY" -I verify_delete.py "$FINAL" "$S/s02_hc4.bin.syms.json" | tail -1)
  (cd "$HC/src" && "$PY" -I verify_ident.py "$FINAL" "$S/s02_hc4.bin.syms.json" | tail -1)
  (cd "$FL/src" && "$PY" -I verify_tap.py "$FINAL" "$S/s18_filter.bin.syms.json" | tail -1)
  (cd "$FL/src" && "$PY" -I verify_info.py "$FINAL" "$S/s19_screen.bin.syms.json" | tail -1)
  (cd "$FL/src" && "$PY" -I verify_touch.py "$FINAL" "$S/s19_screen.bin.syms.json" | tail -1)
  # the strips on the final app: nodes, census, pixels, lookup (20-24 leave the GUI tables alone)
  (cd "$FL/src" && "$PY" -I verify_strips.py "$FINAL" "$S/s19_screen.bin.syms.json" "$MK2" --quick | tail -1)
  "$PY" -I "$HERE/src/check_settings.py" "$FINAL" "$S" --stock "$APP700" | tail -1
  (cd "$TW/src" && "$PY" -I verify_dup.py "$FINAL" "$S/s01_hotcue.bin.syms.json" "$S/s10_phasemeter.bin.syms.json" \
      "$S/s11_qbv.bin.syms.json" "$APP700" | tail -1)
  (cd "$RGB/src" && "$PY" -I verify_linkset.py "$FINAL" "$S/s12_wcp.bin.syms.json" | tail -1)   # (LINK track settings)
  (cd "$TW/src" && "$PY" -I verify_mono.py "$FINAL" "$S/s15g_logo.bin" "$S" --final | tail -1)
  (cd "$TW/src" && "$PY" -I verify_gate.py "$FINAL" "$S/s15i_gate.bin.syms.json" --final --in "$S/s15i_gate.bin" \
      --bp "$S/bp19_bpm2.bin.syms.json" | tail -1)
  # FINE TEMPO: stages 20..24 leave the fader handler, its tables, its VAR_BP words, q and TBL alone (its interpreter
  # suite ran on s15j; the quick suite on this app's own handler)
  "$PY" -I "$TW/src/verify_tempo.py" "$S/s15j_tempo.bin" "$S/s15i_gate.bin" --bp "$S/bp19_bpm2.bin.syms.json" \
      --final "$FINAL" --final-only | tail -1
  # the colour verifiers run on the full FINAL only: stages 20..24 must not rewrite one colour word,
  # so this app equals its stage-20 input (combined_full.bin, the full build's stage 19b) in the detail / PERFORM low caves,
  # the far page (band3, the shared RGB body, the helpers) and the CC / CC7 state blocks.
  # The far page is stage 4's BAND3 symbol (s04_rgb.bin.syms.json); findtag's marker scan and the body's bra/nop marker
  # must agree with it, so a stray `mov #-1,r2` on an earlier page cannot make this line compare the wrong 8 KB.
  "$PY" -I -c 'import sys, struct, json; a = open(sys.argv[1], "rb").read(); f = open(sys.argv[2], "rb").read(); B = 0x08000000
y = json.load(open(sys.argv[3])); b3 = y["BAND3"]; body = y["RGB_BODY"]
scan = next((p for p in range(0x080f8000, 0x0a000000, 0x1000) if p - B + 0x1f10 <= len(f) and struct.unpack_from("<H", f, p + 0x1f00 - B)[0] == 0xe2ff), None)
w0, w1 = struct.unpack_from("<HH", f, body - B)
if scan != b3 or body != b3 + 0x1800 or (w0 & 0xf000) != 0xa000 or w1 != 0x0009:
    print("  FAIL the far page: BAND3 %#x, RGB_BODY %#x, marker scan %s, body words %04x %04x" % (b3, body, scan and hex(scan), w0, w1)); sys.exit(1)
rs = [(0x080fc000, 0x080fc300), (0x080fe000, 0x080fe200), (b3, b3 + 0x2000), (0x080fff00, 0x080fff80)]
bad = [hex(lo) for lo, hi in rs if a[lo - B:hi - B] != f[lo - B:hi - B] or len(a[lo - B:hi - B]) != hi - lo]
print(("  ok  " if not bad else "  FAIL") + " the colour regions equal the stage-20 input (low caves, far page %#x = BAND3, CC / CC7) %s" % (b3, bad)); sys.exit(1 if bad else 0)' \
      "$FINAL" "$OUT/combined_full.bin" "$S/s04_rgb.bin.syms.json"
  # (C2-lite) verify_c2init on the FINAL app (static + c2_init / tg_guard units; its mutants run on full):
  # stages 20..24 add no loaded literal of RGBBUF / BUF5 / BUF7 (the C1 addresses the block replaces - the pinned DSP
  # program at 0x09300000 = RGBBUF is uploaded through other words), the table's 13 words and the two hooks as s09 left them
  # (check_owners' RUNTIME rows pin those across every stage too), the UTILITY version getter s15f's, not a readout
  if [ "$("$PY" -I -c 'import json, sys; print(json.load(open(sys.argv[1])).get("C2", 0))' "$S/s09_link.bin.syms.json")" = 1 ]; then
    (cd "$RGB/src" && "$PY" -I verify_c2init.py "$FINAL" | grep -v '^    ' | tail -2)
  fi
  # the build-wide checks: ownership over stock .. s19, 19b, 20 .. 24, the RAM map (its boot-only rule:
  # the DSP program lies above the image only until the start-up has uploaded it and must end below the colour clones),
  # the hook census; then the relocation scan on the FINAL app (stages 21..24 and later shims could add users of the old
  # record cache) with the MK2 relocation residue (unrelocated MK2 code addresses in the copied core: must be empty; the
  # dead MK2 runs fw.DEAD_RUNS (31 runs) are MK2 byte for byte and unreferenced, their literals fw.DEAD_LITS (56) relocated,
  # the 3 fw.DEAD_PINS unchanged, no untraced copied mov.l anywhere reading an unrelocated MK2 address, the gridfix stub's
  # MK2 tail zero); dspcpu / dspcpuflac also run the mutation tests (test_owners.py: full + dspcpu chains, ~5.5 min)
  t41 $V "$OUT"
  env $LLX "$PY" -I "$DSPP/reloc_scan.py" "$FINAL" --mk2 "$CORE.syms.json" > "$OUT/t41_reloc_scan.txt" ||
    { grep -v "^  ok\|^  info\|^       " "$OUT/t41_reloc_scan.txt"; echo "make.sh: reloc_scan FAILED - $V not packed" >&2; exit 1; }
  echo "  $(tail -1 "$OUT/t41_reloc_scan.txt")"
  if [ $V = dspcpu ] || [ $V = dspcpuflac ]; then
    "$PY" -I "$HERE/src/test_owners.py" --variant $V > "$OUT/t41_test_owners.txt" ||
      { grep -v "^  ok" "$OUT/t41_test_owners.txt"; echo "make.sh: test_owners FAILED" >&2; exit 1; }
    echo "  $(tail -1 "$OUT/t41_test_owners.txt")"
  fi
  # the never-brick rule on the final app, last before the pack: the DSP program the start-up
  # uploads is the 700's own (start-up / EMIF set-up stock, SDCR 0x0080C621, only the 18 declared port8 words in its L2
  # part, no MK2 board constant or MK2-only DSP block), the SH-4 start-up stock but for the failsafe literal, the failsafe
  # not the test build; a missing reference fails it. Its report: $OUT/brick_guard.txt. (The flash ceiling and main-only
  # are checked on the packed file: verify_upd.py below, check_upds.py at the end.)
  "$PY" -I "$DSPP/../brick_guard.py" "$FINAL" "$APP700" "$MK2" "$P8APP" "$ORIG" > "$OUT/brick_guard.txt" ||
    { cat "$OUT/brick_guard.txt"; echo "make.sh: brick_guard FAILED - $V not packed" >&2; exit 1; }
  echo "  brick_guard $(tail -1 "$OUT/brick_guard.txt")"
  echo "== pack"
  "$PY" -I "$TW/tools/pack_upd.py" "$ORIG" "$FINAL" "$UPD"
  local VU; VU=$("$PY" -I "$TW/src/verify_upd.py" "$ORIG" "$UPD" "$FINAL" "$LZ"); print -r -- "$VU" | tail -4
  shasum -a 256 "$UPD" "$FINAL" | tee "$OUT/SHA256SUMS"
  manifest $V "$OUT" "$UPD" "$FINAL" "$VU"
  echo "brick_guard $(tail -1 "$OUT/brick_guard.txt")" >> "$OUT/MANIFEST"
  t41_manifest $V "$OUT"
  echo "t41 $(tail -1 "$OUT/t41_reloc_scan.txt")" >> "$OUT/MANIFEST"
  { [ $V = dspcpu ] || [ $V = dspcpuflac ]; } && echo "t41 $(tail -1 "$OUT/t41_test_owners.txt")" >> "$OUT/MANIFEST"
  [ $CL = 1 ] && echo "lossless CPUDEC_LOSSLESS=1 (main CPU), no stage 25 / 26: $(sed -n 3p "$CD23.cpudec.txt")" >> "$OUT/MANIFEST"
  [ $CL = 1 ] && echo "pm_stacked 0 (TW_PM_STACKED=0: PHASE METER TYPE 1 / TYPE 2 only; base chain $OUT/base, stamp $(cat "$OUT/base/base.stamp"))" >> "$OUT/MANIFEST"
  [ $LL = 1 ] || [ $CL = 1 ] || echo "walk ${WALK[*]} (forced: no lossless, audit T3-17; the knob lines above are the shell's)" >> "$OUT/MANIFEST"
  [ $LL = 1 ] && echo "lossless ${LLX[*]} CPUDEC_PASS_FLAC=1 + stage 25: $(grep -o 'module [0-9]* B (CRC-32 [0-9a-f]*)' "$LLO.lldsp.txt")" >> "$OUT/MANIFEST"
  [ $LL = 1 ] && echo "stacked $(tail -1 "$OUT/test_stacked.txt"); module $("$PY" -I -c 'import json, sys; y = json.load(open(sys.argv[1]))["stacked"]; print("%#x..%#x sha256 %s" % (y["ST_BASE"], y["ST_END"], y["blob_sha256"][:16]))' "$FINAL.syms.json")" >> "$OUT/MANIFEST"
  [ "$V" = full ] && echo "$SRC" > "$HERE/build/full.stamp"
  return 0
}

# back to stock without touching the panel: the MAIN section of Pioneer's own XDJ700.UPD, byte for byte, as XDJ700M.UPD
build_stock() {
  local OUT="$HERE/build/stock"
  mkdir -p "$OUT"
  echo "######## stock: the MAIN part of $ORIG:t"
  "$PY" -I -c 'import sys
d = open(sys.argv[1], "rb").read(); pos, sizes = 0, []
while True:
    nl = d.index(b"\r\n", pos); tok = d[pos:nl]
    if not tok.isdigit(): break
    sizes.append(int(tok)); pos = nl + 2
main = d[pos:pos + sizes[0]]
assert main.startswith(b"XDJ-700     MAIN") and b"XDJ-700     PANL" not in main
open(sys.argv[2], "wb").write(main)' "$ORIG" "$OUT/XDJ700M.UPD"
  "$PY" -I "$TW/src/verify_upd.py" "$ORIG" "$OUT/XDJ700M.UPD" "$APP700" "$LZ" | tail -3
  shasum -a 256 "$OUT/XDJ700M.UPD" | tee "$OUT/SHA256SUMS"
}

# no flashable UPD in a mod build tree may write the panel or carry the LINK-serving hang's hook
check_upds() { "$PY" -I "$HERE/src/check_upds.py" "$HERE/.." "$APP700" "$HERE/build/check_upds_cache.json" | tail -1; }

case "${1:-all}" in
  full) build_variant full ;;
  no8hc) build_variant no8hc ;;
  dsp) build_dsp ;;
  dspcpu) build_dsp cpu ;;
  dspcpuflac) build_dsp cpuflac ;;     # (not in 'all')
  stock) build_stock ;;
  all) build_variant full; build_variant no8hc; build_dsp; build_dsp cpu; build_stock ;;
  *) echo "usage: make.sh [full | no8hc | dsp | dspcpu | dspcpuflac | stock | all]" >&2; exit 2 ;;
esac
check_upds
