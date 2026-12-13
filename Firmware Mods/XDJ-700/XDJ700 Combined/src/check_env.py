#!/usr/bin/env python3
"""check_env.py refuse | knobs : the environment a Combined build runs in.

The stage scripts read options from the environment, so a variable left exported in the caller's shell reaches the UPD
without a word.  This file is the one list of them (every os.environ read in the projects' build and verify scripts,
grepped), classified:
  TEST_ONLY  test shims, debug builds and removed options: never part of a build for a player
  RESEARCH   real code paths whose non-default value is a known-wrong / partial build: refused unless at the default
  MANAGED    set by make.sh itself, per stage call, where a stage needs one: a value from the caller's shell would leak
             into the calls that leave it unset (e.g. TW_HC8_SYMS into no8hc's stage 14)
  KNOBS      the real build options: the caller may set them; their values (or 'default') go into every MANIFEST
  DIAG       print-only diagnostics (label dumps, a temp folder): no effect on the bytes; recorded when set
  OTHER      read only by a script no Combined stage runs (no effect here)
  refuse  exit 1 with one line per offending variable (name, why) when a TEST_ONLY or MANAGED variable is set (even
          empty) or a RESEARCH one differs from its default; make.sh runs it before anything is built.  It also scans the .py files of the projects the build reads (PROJECTS; not their build / history /
          evidence / previous folders) for environment reads, and refuses while one is in none of the lists above: a new
          test switch must be classified here before the next build, instead of reaching a UPD silently
  knobs   one MANIFEST line per KNOBS / RESEARCH entry: 'knob NAME=value' as the stages see it, or 'knob NAME default
          (value)'; DIAG entries only when set"""
import os, re, sys

REMOVED_T1_13 = 'a removed transplant option (2026-11-10, audit T1-13; frozen in the DSP mod history/mk2core_generators_2026-11-10)'
TEST_ONLY = {
    'RGB_2EX_SELFLOAD': 'Colored Waveforms .2EX self-loader: re-installs the fopen hook behind the LINK-serving hang (removed 2026-11-10, T1-11)',
    'XDJ_2EX_FORCE_COLOR': 'Colored Waveforms .2EX test shim (removed 2026-11-10, T1-11)',
    'XDJ_2EX_FORCE4': 'Colored Waveforms .2EX test shim (removed 2026-11-10, T1-11)',
    'XDJ_2EX_NOGATE': 'Colored Waveforms .2EX test shim (removed 2026-11-10, T1-11)',
    'XDJ_LINK_FORCE4': 'build_link.py test shim: every LINK load forced to 3Band',
    # cpudec options no Combined variant uses: refused
    'CPUDEC_TARGET': 'DSP mod cpudec: the stock-engine target (CPUDEC_TARGET=stock, the Combined flac variant) was removed 2026-12-04',
    'CPUDEC_LIMIT': 'DSP mod cpudec: the stock-engine target\'s end limit, removed 2026-12-04 with the Combined flac variant',
    'XDJ_BAKE_PWV6': 'build_overview.py test path: a PWV6 baked into the image (removed 2026-11-10, T1-11)',
    'FILTER_TEST_OPEN': 'build_screen.py test shim: the screen opens when VARS+8 is written over gdb (the Filter project\'s FILTER_TEST build)',
    'FILTER_TEST_BPM': 'Filter test shim: every "on" sent BPM 130 +-6 % (removed 2026-11-10, T1-16)',
    'KS_TESTKEY': 'Key Shift stand-in key Am before the title hook read the track\'s key (removed 2026-11-10)',
    'KS_MT_LONG': 'Key Shift MASTER TEMPO long press in mapper calls (removed 2026-11-12, audit T3-11: now KS_MT_LONG_MS)',
    'KS_MT_PULSE': 'Key Shift MASTER TEMPO / PERFORM pulse in mapper calls (removed 2026-11-12, audit T3-11: now KS_MT_PULSE_MS / KS_MT_PULSE_CALLS)',
    'KS_MT_LONG_MS': 'Key Shift MASTER TEMPO long press in ms (removed 2026-11-13, user: the same timing as MENU -> UTILITY: the stock key state machine\'s long-press stage, 167 panel calls, read from the ROM)',
    'FAILSAFE_TEST': 'failsafe.py test build: the wrapper ignores the upload result and always enters the emergency updater (emulator only)',
    'MK2CORE_MIRROR_FILL': 'own8.py debug build: mirror_sync fills the old 4-slot engine records with 0xA5 (emulator only)',
    'MK2CORE_TEST8': REMOVED_T1_13, 'MK2CORE_OWN8': REMOVED_T1_13, 'MK2CORE_K8': REMOVED_T1_13, 'MK2CORE_P8': REMOVED_T1_13,
    'MK2CORE_LAYOUT': REMOVED_T1_13, 'MK2CORE_CODE': REMOVED_T1_13, 'MK2CORE_RAM': REMOVED_T1_13,
    'MK2CORE_RAM_END': REMOVED_T1_13, 'MK2CORE_ZERO_DEAD': REMOVED_T1_13, 'MK2CORE_GRID_US': REMOVED_T1_13,
    # MK2CORE_FLAC / MK2CORE_ALAC / CPUDEC_PASS_FLAC are MANAGED (make.sh dspcpu sets them for its stage 20 / 23 calls:
    # FLAC / ALAC on the 700's DSP); CPUDEC_LOSSLESS (FLAC on the main CPU) is set by make.sh dspcpuflac only, refused here
    'CPUDEC_LOSSLESS': 'DSP mod cpudec: FLAC / ALAC decoded on the main CPU (libFLAC, the frame-rate drops) - removed from Combined dspcpu 2026-12-05 (the DSP decodes them now: MK2CORE_FLAC / MK2CORE_ALAC + src/lldsp); the DSP mod make.sh no longer sets it either',
    'MK2CORE_LOOPREG': 'DSP mod own8.py o8_lreg (T5-12, the D..H loop section by a side pass behind 0x08db6374): removed 2026-11-23 (audit T5-12c), superseded by MK2CORE_LIST8 (T5-12b list8 l8_pass); backup in Claude Scratchpad/t4run/T5-12c/bak/rm_lreg_pre',
    'MIDB_ARRAYS': 'port8 research knob (sh4_midmgr.py; only with PORT8_PARTS midA / midB)',
    'MIDB_NO_MEMSET': 'port8 research knob (sh4_midmgr.py; only with PORT8_PARTS midB)',
    'SLOT9_SEEDS': 'verify_slot9.py T2: the random seeds per writer (default 300, T4-10e); a lower value only weakens the check, so a build refuses it',
    'TW_B6_EXTMASK': 'verify_hotcue.py: the old byte-6 colour mask (before the 2026-11-10 wfcolour-b6b3 fix; make.sh passes TW_B5_EXTMASK)',
    # the Colored Waveforms pool readout: rd_alloc on edbmalloc's MM_alloc pool word 0x08c52ab8 + rd_ver on the UTILITY version
    # getter pool word 0x08dd1a84, which is the Tweaks s15f VERSION TEXT's ("Ver 2.0 EVO") in Combined
    # the DSP mod's lossless readout test builds (make.sh flac): never in a player build
    'LLDSP_READOUT': 'DSP mod build_lldsp.py / make.sh: the TEST ONLY readout build (module counts DSP windows, UTILITY > VERSION No. pages, XDJ700M_LLDSP_READOUT_TEST.UPD)',
    'LLDSP_OVERLAY': 'DSP mod make.sh (with LLDSP_READOUT=1): the TEST ONLY readout as a live box over the top touch row (XDJ700M_LLDSP_OVERLAY_TEST.UPD)',
    'LINK_C2_READOUT': 'Colored Waveforms linklayout.py / build_link.py (T6-9): the edbmalloc pool readout in UTILITY > VERSION No. - a scratch TEST build only (its own make.sh refuses it too); in Combined it would displace the s15f VERSION TEXT on 0x08dd1a84',
}
RESEARCH = {
    'MARKERS_MK2GREEN': ('1', "Tweaks build_markers.py (s14, T5-12f): 0 = a hot cue without a stored colour in DEFCOL 0x1fe0 (24,255,0) on every row (before 2026-11-27); 1 = the XDJ-1000MK2's: main detail + PERFORM 0x07e0, overview upper 0x0700 (type 5), overview lower 0x07e0 (slot code 0x15)"),
    'MARKERS_LOWROW': ('1', "Tweaks build_markers.py (s14, T5-12f): 0 = both overview rows from one image set, the lower rows of the overview and main detail for every pad (before 2026-11-27: a carried pad / AUTO LOAD off shows the loaded track's boxes below, a colourless loop orange 0xfb80 below); 1 = the XDJ-1000MK2's deck-slot family: lower overview row in the slot colours (colourless loop 0xfc60), its images at LOWPIX 0x0952c000 (ram_map s14), lower rows only for hc4 VAR_MASK & VAR_LOADED - (T5-12f B1 fix) while a load's decision is pending (VAR_REBUILT, PERFORM not refreshed yet) the decision it will take: the auto-load byte INFO+0x3c, or on dsp / dspcpu the carry-over hook's CO_PEEK (DSP mod pre8.py co_peek, emitted with this same knob; 0 = pre8 byte for byte as before)"),
    'MARKERS_ZORDER': ('1', "Tweaks build_markers.py (s14, T5-12i, item (c)): 0 = the detail boxes drawn after the strips in letter order A..H, the strip cleared under every box (before 2026-11-28: a memory cue / the cue point to the right of a box hidden, an earlier letter under a later one whatever their columns, boxes clipped at the screen edges, the stock window ignored near the track end); 1 = the XDJ-1000MK2's order (FUN_095351ba / FUN_09532c62): boxes, memory cues and cue points by column / window entry / loop, the cue point's element without a box on the main screen, boxes only at columns 5..491, the stock window; per screen Z blocks + ZEV / ZMAP in the s14 area (no RAM gap; no ZMAP with the cue walk, see MARKERS_MK2CUES)"),
    'MARKERS_MK2CUES': ('1', "Tweaks build_markers.py (s14, T5-12j, item (d); needs MARKERS_ZORDER=1): 0 = the 700's own 9 x 5 memory cue / cue point images in its 5-row marker strips (before 2026-11-28: upper canvas rows 0..4, the cue point below plain orange at rows 137..141; overview 9 x 5 memory cues, 0x1e9 / 0x1d4), a 12-item list (a 13th item drawn the old way); 1 = the XDJ-1000MK2's own images (memory cue 0x3ba..0x3c3 11 x 6 by colour index, cue point above 0x3c1, below 0x3ac orange in white at canvas rows 135..140; overview the MK2's spans: memory 11 x 6 at x + 4, white 15 x 8 at (x + 2, 2), orange-in-white 15 x 8 at (x + 2, 51)) drawn by mk_zpost onto the canvas in the MK2's order, the stock images cleared from the strips, 24 items; its images painted once at run time into RAM CUEPIX 0x0952d400 and the 8 upper overview box images moved to RAM BOXPIX 0x0952ca00 (ram_map s14). Both knobs 1 (s12 in front) = the cue walk: the rasterizers' per-column cue calls skipped (FUN_08dc4136 / FUN_08dc2e56 no longer called), the post-pass walks the frame's cues once (mk_walk; s12's window literals -> mk_qwd / mk_qwp), no ERASE / ZMAP / strip clears, the strip overlays skipped"),
    'TW_TEMPO_FINE': ('1', "Tweaks build_tempo.py (s15j FINE TEMPO): 0 = the stage writes nothing (the stock 0.02 / 0.05 / 0.05 / 0.5 % fader steps whatever BPM WITH TWO DECIMALS says; the Tweaks standalone build takes it). Here owners_sites.json's hook row FUN_08d49e68:code (s15j) would vanish and the hook census fails, so it is no one-variable fallback: the fallback is the previous build"),
    'MK2CORE_INSTD': ('1','transplant.py: 0 = the XDJ-1000MK2\'s stock instant double: LINK stride and the wait loop offset unpatched (the engine then starts an instant double wrong)'),
    'MK2CORE_DESCFIX': ('1', "DSP mod transplant.py: 0 = the deck's sync phase-shift context word 0x08d4250c stays the 700 ctx (before 2026-11-21, audit T4-10b): the command goes to mirror_sync's shadow descriptor, the follow state stays 6, no phase lock after a sync-on load / instant double"),
    'MK2CORE_NBNONE': ('1', 'DSP mod transplant.py (with MK2CORE_FWDWALK=1): a next list track that fails to open (cpudec refuses an ALAC .m4a) = no next track - the fill walk 0x09326070 and the forward no-file skip 0x0932910a branch to their no-next-track paths (2026-11-28: a hot cue in the last second of a track whose next list row is ALAC failed the whole load, E-8305 / E-8302). 0 = the MK2 error branches'),
    'MK2CORE_IDSTART': ('0', "DSP mod transplant.py: 1 = the T4-10c start wait (0x09343f3a..0x09343f48 + bound 0x09343f18, copy 0x080357fa / 0x080357d8: start when the master reaches the park beat) on top of the MK2's; default 0 since T4-10d (the MK2's wait, the deck's hold places the copy, MK2CORE_HOLDSYNC): with it the start command already comes at the park beat and a late status packet makes the hold lock the copy one beat behind (T4-10c review: 5 of 17)"),
    'MK2CORE_HOLDSYNC': ('1', "DSP mod transplant.py: 0 = the copied MidManager FUN_09332b70 calls the deck's play-status getter 0x08d4d760 (word copy 0x080246e8) without mirror_sync (before T4-10d): it reads the shadow descriptor's stale play state, skips the deck's sync callback 0x08d42af4, no state-5 hold at the start of an instant double / sync-on LINK load - with the MK2's wait the copy then plays one beat ahead"),
    'MK2CORE_SLOT9': ('1', "DSP mod transplant.py / slot9.py: 0 = route B as before T4-10e v2: the renew table stays the 700's 4 slots (walk 2 x 48, LEAD2 0x08d4e030 indexes 0x0a8be3a0 by the current hot cue and reaches the deck record for D..H, compare unsynced), the core handler reads a never-written private 9-slot copy (no slot record renewed), the engine's hot cue notifications 0x0d5ae824/5 go to private bytes (A3)"),
    'MK2CORE_LIST8': ('1', "DSP mod list8.py: 0 = the GUI deck-slot list stays 3 entries (before T5-12b): the T4-10g s20 (45873bbd: a D..H hot loop draws no loop section); T5-12's MK2CORE_LOOPREG side pass removed in T5-12c"),
    'MK2CORE_SHADOWFIX': ('1', "DSP mod transplant.py: 0 = ctx status set B (+0x3f0..+0x424) and the SlipBack Tr (+0x430) never mirrored (beat-in-bar 0 / beat 0x1ff / LINK beat 0 during every armed jump; renew decisions on Tr 0), the 0x40f load start 0x08d3a0ec via co_ldhook without mirror_sync; needs MK2CORE_SLOT9=1 (F2 moved to MK2CORE_SLOT9)"),
    'MK2CORE_HINTISR': ('ack', "DSP mod transplant.py (2026-11-30, audit T5-16c, lead TR-25): the IRQ0 (DSP HINT) routine the thunk 0x08d2e13e's pool word 0x08d2e164 points at. ack = hint_ack (since T4-0): HPIC |= 4 only, the DSP's message stays in the mailbox 0x1183ffe8 until the copied InBufMng 7612 recovery wakes tsk_DJcontDspIsr late (>= 2 polls of up to 100 ms, status words differing; codes 3 / default in practice never) - the shipped bytes. mk2 = the copied XDJ-1000MK2 DspIsr (MK2 0x0934b5ec: HPIC |= 4, iwup_tsk(tsk_DJcontDspIsr) at once, as both stock firmwares); hint_ack then assembled but unreferenced. mk2 runs the MK2 DSP-event handlers on every message and is NOT cleared: it needs a HINT-wired emulator run and a player test first (Claude Scratchpad t4run/T5-16c/TR25_MEASURE.md); a scratch build outside make.sh only"),
    'MK2CORE_SYNCGUARD': ('1', "DSP mod transplant.py: 0 = mirror_sync as before T4-10e: the 24-byte tail merge unmasked (an interrupt wake + same-byte write can be lost, +0x14ec torn), no redo after a preemption, MACH/MACL not kept, no redo counters"),
    'LINK_ANLZFIX': ('1', "Colored Waveforms build_link.py (LINK_SEPMSG=1 only): 0 = the stock dbserver ANLZ tag cache (before 2026-11-22, T4-10f D1): a .2EX tag request (PWV6 / PWV7) answered empty after any EXT / DAT load of the same track (own USB 3Band overview after PWV7, LINK clients of this player alike), and the copy back FUN_08d048de dropping the cached entry's DAT / EXT tag buffers without a free (edbmalloc pool leak)"),
    'LINK_C1': ('1', "Colored Waveforms linklayout.py (build_rgb s04 / build_link s09; LINK_SEPMSG=1 only): 0 = the 3Band detail tag PWV7 in its own LINK slot BUF2EX 0x095a0000 (cap 0x5c000, 3-band detail to 13.96 min; before 2026-11-22, T4-10g) and the renderer's PWV7 copy room 0x60000, byte for byte the T4-10f s04 / s09; 1 = PWV7 shares the PWV5 slot RGBBUF (cap 0xbc000, 28.5 min), ROOM7 0xbc000 up to the PWV6 slot 0x095fc000"),
    'LINK_C2': ('1', "Colored Waveforms linklayout.py (build_rgb s04 TAG_MAX / build_link s09; T6-9 C2-lite, 2026-12-05; LINK_C1=1 only): 1 = c2_init on the boot pool word 0x08cb8970 takes ONE 0x420000 block from the edbmalloc pool at boot and rewrites the 10 C2_PATCH literals (detail slot + caps, the two renderer copies + rooms: colour detail RGB / 3Band to the stock 60:00 stop), all-or-nothing, else the C1 layout as built (C2_STATE 0x094ff088 says which); tg_guard on the dbserver tag read's memset pool word 0x08d033d8 (a dry pool = no tag, not a freeze); TAG_MAX 0x200000. 0 = s04 / s09 byte for byte the LINK_C1 build (RGB 42.8 / 3Band 28.5 min, no guard) - but then owners_sites.json's two s09 sites and the runtime-rewritten-literal class no longer match, so it is no one-variable fallback here: the fallback is the previous build (Claude Scratchpad/t4run/T6-9/prev, dspcpu 868c2dcc)"),
    'LINK_SEPMSG': ('1',"Colored Waveforms linklayout.py (build_rgb / build_overview / build_link): 0 = the 2026-11-13 LINK colour fetch inside the 0x3ff cue request (the 0x2b04 wrapper hook; before 2026-11-21, audit T4-9b): every load's cues wait for the four colour tags, no colour-change retrigger"),
    'PORT8_PARTS': ('tables,sites,hard,banks', 'port8.py / dsp_patch.py debugging aid: only a subset of the 9-slot DSP port'),
    'GREY_MK2': ('1', "audit T5-2 (2026-11-28, user: \"For t5-2 follow MK2/3000 behaviours for the equivalents\"): 1 = the XDJ-1000MK2 / CDJ-3000 greying - MY SETTINGS (lib/xdjtools/ms_engine.py, s16): WAVEFORM COLOR and PLAYHEAD POSITION greyed (attr 0x463) by the MK2's WAVEFORM COLOR row rule 0x304 (FUN_092b59f8), a push on them a no-op; SHORTCUT (build_shortcut.py, s17): the MK2's page context (UI source record 0 -> media record +0x7e) and enable rules (FUN_0954e394 / FUN_0951a034) for LOAD / SAVE / WAVEFORM COLOR + PLAYHEAD (CDJ-3000) / the browse jumps, disabled tiles idle, LOAD / SAVE to the context's (p0, slot), the media line / badge from the context; 0 = both stages byte for byte as before (no row / WAVEFORM COLOR / PLAYHEAD / browse jump greyed, every tile on this player's USB)"),
    'SC_PH_PLACE': ('media', "audit T5-3 (2026-11-29, user 2026-11-15: \"moving the playhead position switch button to the right of the shortcut screen\"; rule \"follow MK2/3000\"): media = the SHORTCUT PLAYHEAD tile in the right-hand MEDIA panel (the CDJ-3000's place for WAVEFORM CURRENT POSITION, its media group with WAVEFORM COLOR), right of MY SETTINGS SAVE at the MK2's LOAD -> SAVE pitch (screen: label image 476,118..548,131; button image 476,137..548,190, art 476..543, touch 476,137..544,190; build_shortcut.py s17), the left column the stock XDJ-1000MK2's again; since 2026-12-04 (PH-B, user \"B (side by side)\") the button's two segments side by side, CENTER | LEFT, in the WAVEFORM COLOR style: button image 476,137..596,190, art 476..594 (the media panel's 11-px margin before the divider at 605), touch 476,137..595,190 split at x 536 (left CENTER, right LEFT; a tap on the selected segment does nothing); phase = the layout before (right of PHASE METER at x 238, the stacked button, s17 byte for byte as 75596910's)"),
    'GREY_MK2_CATS': ('1', "audit T5-2 gap A (2026-11-28, user: \"Fix the 2 smaller gaps\"): 1 = the XDJ-1000MK2's browse category mask for the SHORTCUT TRACK / PLAYLIST / SEARCH / MATCHING tiles (FUN_0951a034's media record +0x9c; build_shortcut.py s17, an own table MASKTAB[0x45][6] in its block after the image). Own USB: the mount reply 0x138a +0x2c stored at its record calls (pool 0x08d7b5f4, cleared at 0x1390 / 0x1392: pools 0x08d7baf8 / 0x08d7aa1c). LINK peers: the MK2's root-menu walk FUN_092a7344 + connect poll in the 0x138c reply (pool 0x08b8294c, DB_Client), stored at 0x138c (pool 0x08d7a24c). own = own USB only (LINK sources keep every category). 0 = s17 byte for byte as with GREY_MK2 alone. Needs GREY_MK2=1 (ignored without it). The LINK walk asks the peer with the MK2's sort words 0x04ffffff / 0x04fdffff (FUN_092c35cc; bit 26 = MATCHING; fixed 2026-11-29, the first build sent the stock 0x00.. pair and greyed MATCHING for LINK sources). own / 0 are research values like GREY_MK2=0: make.sh refuses them here, and the hook census would also miss owners_sites.json's gap A rows (own: FUN_08b824e0:pool and FUN_08d799fa:pool's 0x08d7a24c word; 0: those and FUN_08d7aca4:pool), so they are no one-variable hardware fallback - the fallback is the previous build folder (t4run/T5-2/fallback_dspcpu_*)."),
}
MANAGED = ['CPUDEC_INSIDE',
           # dspcpu = FLAC / ALAC on the 700's DSP: make.sh sets these for its stage 20 (transplant, and its
           # verifier / reloc_scan) and stage 23 (cpudec PCM only, a FLAC file passed raw) calls only; dsp leaves them unset
           'MK2CORE_FLAC', 'MK2CORE_ALAC', 'CPUDEC_PASS_FLAC',
           'MK2CORE_GRID_POOL', 'MK2CORE_HC4_SYMS', 'MK2CORE_QV',
           'MK2CORE_DSP',  # make.sh build_dsp pins it at 0x09300000
           'TW_COLOURS_FROM_LIST', 'TW_HC_SYMS', 'TW_HC8_SYMS', 'HC4_OVERVIEW',
           'TW_QV', 'TW_WS', 'TW_BV', 'TW_FREE_ID', 'TW_B5_EXTMASK', 'TW_BJR_VAR', 'TW_RC_HOOK',
           'TW_MC',  # verify_hotcue.py: s15h's MONO code byte (make.sh passes s15h's syms MC)
           'TW_GATE',  # verify_hotcue.py: s15i's GATE CUE word (make.sh passes s15i's VAR_GATE)
    'TW_BP',  # verify_hotcue.py: bp19's BPM WITH TWO DECIMALS word (make.sh passes bp19's VAR_BP)
           # gated hot cues, make.sh: stage 3b's GATE button (build_range.py, and verify_range
           # building it again) and stage 20's own8 gate (transplant.py: stage 3b's syms with the GATE words)
           'BJR_GATE', 'MK2CORE_BJR_SYMS',
           # PHASE METER STACKED off (the third PHASE METER value): make.sh dspcpuflac sets TW_PM_STACKED=0 for its own
           # base chain (stage 10 build_phasemeter / mysettings_fields, s16 ms_engine pm_row via s10's syms, s17
           # build_shortcut) and their verifiers; every other variant leaves it unset (= 1)
           'TW_PM_STACKED',
           'BJ_CHAIN', 'BJR_CHAIN', 'BJA_CHAIN', 'BJA_CAVE',
           'RGB_FCAVE', 'RGB_UTILITY_SHARED', 'XDJ_BASE_PATCHED', 'RGB_VERIFY_TRK',
           'SC_TW_PMS', 'SC_TW_AUTOLD', 'SC_TW_QV', 'SC_TW_WS', 'SC_TW_WP_SET', 'SC_CW_WC_SET',
           'SC_DS_WRITE',  # s17's peer PLAYHEAD write: s12's ds_write (make.sh)
           'LINK_FCAVE']  # build_link.py: its far page (default the page after its input; make.sh never sets it)
# (default as the stage script has it, the script); exported by make.sh itself: the RAM map and the far caves
KNOBS = {
    'PREROLL': ('0 (stock)', '8 hot cues build_hc4.py'),
    'PERFORM_ROWS': ('55', 'Colored Waveforms build_perform.py'),
    'FILTER_KEY_LIT': ('list', 'Filter build_filter.py'),
    'FILTER_PERFORM': ('stock', 'Filter build_filter.py'),
    'VERSION_TEXT': ('2.0 EVO', 'Tweaks build_version.py'),
    'VERSION_UTILITY': ('1', 'Tweaks build_version.py'),
    'KS_MT_PULSE_MS': ('40', 'Key Shift build_keyshift.py (ms on P_TICK, audit T3-11)'),
    'KS_MT_PULSE_CALLS': ('2', 'Key Shift build_keyshift.py (the fewest mapper calls a pulse shows, audit T3-11)'),
    'KS_ONKEY_PCT': ('0.5', 'Key Shift build_keyshift.py'),
    'KS_LIMIT': ('0x092f4000', 'Key Shift build_keyshift.py / build_keyshift_dsp.py'),
    'BJA_SLOT': ('0x09500000', 'Beat Jump build_arrows.py'),
    'BJR_SLOT': ('0x09510000', 'Beat Jump build_range.py'),
    'BP_LOCK': ('0 (off)', 'Tweaks build_bpm2.py: info-bar frames the BPM tap stays ignored after a switch (debounce)'),
    'MK2CORE_CARRY': ('1', 'DSP mod transplant.py: hot cue carry-over, the XDJ-1000MK2\'s (0 = the pads empty at every load, as before 2026-11-13)'),
    'MK2CORE_LISTCTX': ('1', 'DSP mod pre8.py (audit T5-12h, 2026-11-27): the hot cue track identity includes the browse-list context, the XDJ-1000MK2\'s (FUN_09538264 / FUN_09445cea): co_load / co_peek take a carried pad of the loaded track as own only when its engine record\'s 7-word descriptor (key, id, list position, category, list ids) = INFO+0x20\'s - the same track loaded through another list keeps it a carried pad (MK2 T5-12f A3: no lower boxes); pe_jump re-registers (a CALL request) an own pad whose engine record is another list\'s (the MK2\'s CALL rewrites the record, T5-12h mD D3). 0 = the 2-word key only (pre8 byte for byte as before)'),
    'MK2CORE_CARRYFLAC': ('0','DSP mod transplant.py: 0 = loading a FLAC track drops every carried pad and a FLAC track\'s hot cues are never carried; 1 = FLAC like any other track (emulator scenario S13 first)'),
    'MK2CORE_FWDWALK': ('1', 'DSP mod transplant.py: GETTRACK by list position live for the forward walk (CONTINUE: the next list track pre-decoded, the DSP end status, seamless AUTO CUE off / dB), the resolve and the forward no-file skip (audit T3-17 forward half, 2026-11-14). 0 = every caller stubbed, as 2026-11-13 (MK2CORE_BACKWALK must then be 0 / unset). make.sh forces 0 for the dsp variant (no CPU lossless: a FLAC neighbour would reach port8 raw)'),
    'MK2CORE_BACKWALK': ('1', 'DSP mod transplant.py (with MK2CORE_FWDWALK=1): the backward (pos-1) callers live too - the previous list track pre-decoded behind a track start: reverse crossing in CONTINUE, the DSP start status &4 for SINGLE, as the stock 700 (audit T3-17 backward half, 2026-11-14). 0 = those callers on a no-track stub (reverse stops at 0:00, the forward half alone). make.sh forces 0 for the dsp variant'),
    'SH_TC': ('tools/toolchain/sh-elf/bin, else sh-elf-gcc on PATH', 'DSP mod cpudec/build_cpudec.py, Tweaks build_stacked.py (the SH compiler)'),
    'C6X_TC': ('tools/toolchain/tic6x-elf/bin, else tic6x-elf-gcc on PATH', 'Key Shift build_keyshift_dsp.py, DSP mod lldsp/build_lldsp.py (the C6x compiler)'),
    'C6XDIS': ('lib/bin/c6xdis_raw; Key Shift sets its own tools/c6xdis_raw (the same binary)', 'lib/xdjtools/c6x.py (the C6x decoder; DSP mod port8 / Key Shift)'),
    'HOTCUE_CLONE_BASE': ('set by make.sh', ''), 'HOTCUE_CLONE_END': ('set by make.sh', ''),
    'RGB_RGBBUF': ('set by make.sh', ''), 'FILTER_RAM_END': ('set by make.sh', ''),
    'RGB_BAND3': ('set by make.sh', ''), 'RGB_MSCAVE': ('set by make.sh', ''),
}
DIAG = ['XDJ_LINK_LABELS', 'RGB_LABELS', 'OV_LABELS', 'KS_DSP_TMP',
        'LLDSP_VERIFY_CACHE']   # DSP mod verify_lldsp.py's test-media cache folder (dspcpu runs it): no effect on the bytes
OTHER = {'REG_FLAGS': '8 hot cues build_hc3.py (the 3x3 layout): no Combined stage runs it'}
# the projects whose scripts the Combined build runs (make.sh srchash), relative to the XDJ-700 folder
PROJECTS = ['XDJ700 Combined', 'XDJ700 Tweaks', 'XDJ700 8 hot cues (stock DSP)', 'XDJ700 Beat Jump', 'XDJ700 Colored Waveforms',
            'XDJ700 Shortcut Screen + Matching', 'XDJ700 Filter', 'XDJ700 Key Shift', 'XDJ700 DSP mod - 8 hot cues + flac + key shift',
            'lib']           # the shared tools, lib/xdjtools
ENV_READ = re.compile(r"""(?:os\.environ(?:\.get|\.setdefault|\.pop)?\s*[\[(]\s*|os\.getenv\s*\(\s*)['"]([A-Za-z0-9_]+)['"]"""
                      r"""|['"]([A-Za-z0-9_]+)['"]\s+(?:not\s+)?in\s+os\.environ""")


def env_reads():
    """{NAME: [files]} of the literal environment reads in the PROJECTS' .py files"""
    root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
    names = {}
    for proj in PROJECTS:
        for dp, dns, fns in os.walk(os.path.join(root, proj)):
            dns[:] = [d for d in dns if d not in ('build', 'history', 'evidence', 'previous', '__pycache__') and not d.startswith('.')]
            for fn in fns:
                if fn.endswith('.py') and fn != os.path.basename(__file__):
                    p = os.path.join(dp, fn)
                    for m in ENV_READ.finditer(open(p, encoding='utf-8', errors='replace').read()):
                        names.setdefault(m.group(1) or m.group(2), []).append(os.path.relpath(p, root))
    return names


def refuse():
    bad = []
    known = set(TEST_ONLY) | set(RESEARCH) | set(MANAGED) | set(KNOBS) | set(DIAG) | set(OTHER)
    unclassified = [(k, files) for k, files in sorted(env_reads().items()) if k not in known]
    for k, files in unclassified:
        print('make.sh: %s is read by %s but not classified in src/check_env.py (TEST_ONLY / RESEARCH / MANAGED / KNOBS / '
              'DIAG / OTHER)' % (k, ', '.join(sorted(set(files))[:3])), file=sys.stderr)
    if unclassified:
        print('make.sh: refused (audit T3-3 review): classify %s in src/check_env.py first - a test switch must never reach a UPD'
              ' unnoticed' % ' '.join(k for k, f in unclassified), file=sys.stderr)
        sys.exit(1)
    for k, why in TEST_ONLY.items():
        if k in os.environ:
            bad.append('%s is a test-only / debug switch - %s' % (k, why))
    for k, (dflt, why) in RESEARCH.items():
        if k in os.environ and os.environ[k] != dflt:
            bad.append('%s=%s is a research setting - %s (the build uses %s)' % (k, os.environ[k], why, dflt))
    for k in MANAGED:
        if k in os.environ:
            bad.append('%s comes from your shell - make.sh sets it itself for the stages that need it (it would leak into the others)' % k)
    for b in bad:
        print('make.sh: ' + b, file=sys.stderr)
    if bad:
        print('make.sh: refused (audit T3-3): unset %s - a Combined build never ships them'
              % ' '.join(b.split(' ', 1)[0].split('=')[0] for b in bad), file=sys.stderr)
        sys.exit(1)


def knobs():
    for k, (dflt, where) in list(KNOBS.items()) + [(k, (d, w)) for k, (d, w) in RESEARCH.items()]:
        print('knob %s=%s' % (k, os.environ[k]) if k in os.environ else 'knob %s default (%s)' % (k, dflt))
    for k in DIAG:
        if k in os.environ:
            print('diag %s=%s' % (k, os.environ[k]))


if __name__ == '__main__':
    {'refuse': refuse, 'knobs': knobs}[sys.argv[1]]()
