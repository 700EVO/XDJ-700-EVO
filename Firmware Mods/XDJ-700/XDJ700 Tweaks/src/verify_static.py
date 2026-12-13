"""Static check of the built app against the stock app: only the intended byte ranges may differ.
usage: verify_static.py <stock app> <built app> [stage 16 syms]
(the stage 16 syms, BPM with two decimals: its create / move literals and zero-filled art are read from them;
verify_bpm2 checks each word's old and new value)"""
import sys, os, struct, json
B = 0x08000000
a = open(sys.argv[1], 'rb').read()
b = open(sys.argv[2], 'rb').read()
ok = True


def chk(c, m):
    global ok
    print(('  ok   ' if c else '  FAIL ') + m)
    ok &= bool(c)


# stages 3+ append their code after the stock image end (0x091bd788): the built app may be longer, the extra bytes form the
# appended region; everything up to the stock end is compared byte for byte
APPEND_LO = 0x091bd788
# (incl. stage 13's MY SETTINGS engine page, stage 15's page and its GATE button's 6 more pages; stage 16's area after them)
APPEND_HI = 0x091f1000
BP = json.load(open(sys.argv[3]))['bp'] if len(sys.argv) > 3 else None
if BP:
    APPEND_HI = BP['AREA_END']
chk(len(a) == APPEND_LO - B and len(a) <= len(b) <= APPEND_HI - B,
    f"stock size {len(a)} bytes, built {len(b)} bytes (appended region {APPEND_LO:#x}..{B + len(b):#x})")
diff = [i for i in range(len(a)) if a[i] != b[i]]
# stage 6's cue walk (MARKERS_ZORDER + MARKERS_MK2CUES with stage 4 in front): the rasterizers' per-column call blocks skipped
# (bra to their FPSCR mask / nop), the PERFORM routine's entry stock; else that entry is hooked
WALK = b[0x08dc3ee8 - B:0x08dc3eec - B] == bytes.fromhex('06a00900')
ranges = []
for i in diff:
    if ranges and i <= ranges[-1][1] + 1:
        ranges[-1][1] = i
    else:
        ranges.append([i, i])
# OPTION B (build_font.py BAR30_PANELS): computed from the stock node tables
DR_, DRE_, DRAM_ = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
rom_ = lambda x: x - DRAM_ + DR_ if DRAM_ <= x < DRAM_ + (DRE_ - DR_) else x
a32 = lambda x: struct.unpack_from('<I', a, x - B)[0]
OPTB_WORDS = []
# + the main panel (record 4): its bar node 5 and its two title icons kept; its switch groups (type 6, 12
# bytes) have no place
for rr_, dsc_, n_ in ((0x08e7a96c, 0x08e39480, 70), (0x08e7a930, 0x08e398d0, 33), (0x08e7a958, 0x08e3be4c, 84)):
    OPTB_WORDS += [(rr_ + 10, rr_ + 12), (dsc_ + 30, dsc_ + 32)]
    for j in range(n_):
        nd_ = rom_(a32(rom_(a32(dsc_ + 0x38)) + 4 * j))
        t_ = a32(nd_)
        if t_ in (5, 6) or nd_ in (0x08e38bd4, 0x08e394e4, 0x08e39234, 0x08e3bb94, 0x08e3bbac, 0x08e3bbc4):
            continue                             # (type 5 container / 6 switch group: no place of their own)
        OPTB_WORDS += [(y_, y_ + 2) for y_ in ([nd_ + 10] if t_ == 1 else [nd_ + 10, nd_ + 14])]
OPTB_WORDS += [(0x08e629b8, 0x08e629b8 + 14), (0x08e6303e, 0x08e6303e + 14)]   # the two cursor y tables (+ 3)
allowed = {
    'accessor entry (FUN_08b29708, 12 bytes)': (0x08b29708, 0x08b29714),
    'overview helper pointer literal': (0x08dbae94, 0x08dbae98),
    'settings record packer entry (FUN_08d69b92, 10 bytes)': (0x08d69b92, 0x08d69b9c),
    'settings record unpack entry (0x08d6a230, 12 bytes)': (0x08d6a230, 0x08d6a23c),
    'deck load handler: HOT CUE AUTO LOAD flag store (0x08d31daa, 10 bytes)': (0x08d31daa, 0x08d31db4),
    'detail marker routine entry (FUN_08dc4136, 10 bytes)': (0x08dc4136, 0x08dc4140),
    'Utility array base literals': [(x, x + 4) for x in (0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec)],
    'Utility array count literals': [(x, x + 4) for x in (0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8)],
    'cave (padding 0x080f6000..0x080fbf00)': (0x080f6000, 0x080fbf00),
    'hot-cue record task send-thunk literal (rc_hook: the MK2 colour of a recorded cue)': (0x08d90ef0, 0x08d90ef4),
    'DB .EXT cue update: writer literal (wr_hook)': (0x08b7a06c, 0x08b7a070),
    # stage 2: PHASE METER (build_phasemeter.py)
    'phase meter renderer cave (padding 0x080f5300..0x080f6000)': (0x080f5300, 0x080f6000),
    'main screen phase meter view pool word': (0x08dc4d24, 0x08dc4d28),
    'PERFORM phase meter view entry (FUN_08dc1a7c, 12 bytes)': (0x08dc1a7c, 0x08dc1a88),
    'MYSETTING builder tail (FUN_08d994a8, 10 bytes)': (0x08d995a6, 0x08d995b0),
    'MYSETTING LOAD pool words': [(x, x + 4) for x in (0x08d981e0, 0x08d98430)],
    'MYSETTING LINK apply pool word': (0x08d9e3d4, 0x08d9e3d8),
    'MY SETTINGS popup pool words (show / push / build)': [(x, x + 4) for x in (0x08b8afe8, 0x08b91828, 0x08b998d0)],
    # stage 3: QUANTIZE BEAT VALUE (build_qbv.py); its cave 0x080f9e40.. lies inside the stage 1 range above
    'engine convert pool words (hot cue, loop, beat loop, REV x2)': [(x, x + 4) for x in (0x08c0b0f8, 0x08c0e61c, 0x08c0a16c, 0x08c0f01c, 0x08c0f318)],
    'info bar QUANTIZE pool word (FUN_08db8864)': (0x08dbd0f0, 0x08dbd0f4),
    # (the MY SETTINGS fields into the DUPLICATION packet, qb_dup)
    'DUPLICATION sender FUN_08da4aae: its unlock pool word': (0x08da4dd0, 0x08da4dd4),
    # stage 4: WAVEFORM CURRENT POSITION (build_wcp.py)
    'detail waveform window block (FUN_08dc39b6, 44 bytes)': (0x08dc3a48, 0x08dc3a74),
    'detail waveform playhead line block (34 bytes)': (0x08dc402e, 0x08dc4050),
    'PERFORM waveform window block (FUN_08dc2754, 40 bytes)': (0x08dc27d4, 0x08dc27fc),
    'PERFORM waveform playhead line block (24 bytes)': (0x08dc2d6e, 0x08dc2d86),
    # stage 6: MK2 HOT CUE MARKERS (build_markers.py); the main column routine is reached through stage 1's entry hook, or
    # (the cue walk) neither column routine is called: the two call blocks' first 4 bytes; stage 4's window literals
    # (inside its window blocks above) -> the walk's window wrappers
    **({'detail / PERFORM rasterizers: the per-column call blocks (bra / nop, 4 bytes each)':
        [(0x08dc3ee8, 0x08dc3eec), (0x08dc2cac, 0x08dc2cb0)]} if WALK else
       {'PERFORM marker routine entry (FUN_08dc2e56, 10 bytes)': (0x08dc2e56, 0x08dc2e60)}),
    'detail marker strip overlay set-up (10 bytes)': (0x08dc3f4a, 0x08dc3f54),
    'PERFORM marker strip overlay set-up (12 bytes)': (0x08dc2cd4, 0x08dc2ce0),
    'overview drawer entry (FUN_08dbab58, 12 bytes)': (0x08dbab58, 0x08dbab64),
    # stage 7: MK2 SYSTEM FONT (build_font.py)
    'format-3 handler record: metrics / glyph pointers': (0x0807b454, 0x0807b45c),
    'font data table entry 9 (initialiser of 0x0e7335f4)': (0x08e60704, 0x08e60710),
    # (OPTION B: the list header bar icon's own y word is stock) the list panel
    # (root record 5) and the right-hand panel (record 2) 3 rows up (y0 76 -> 73), their descriptors 3 rows taller, every
    # node of theirs but the two bar nodes and the category icon 3 rows down (their screen place kept): OPTB_WORDS below
    'OPTION B: the list / right-hand / (T5-9) main panels\' records, descriptors and node y words': OPTB_WORDS,
    # (the panel draws' origin getter literal 0x08d22d58 is stock)
    # the list's scrolling-text layer at the list panel's y 73: FUN_08dbfd24's add #76,r0 -> add #73,r0
    'marquee layer y immediate (FUN_08dbfd24, 0x08dbfed6)': (0x08dbfed6, 0x08dbfed8),
    # the list's category icon node x 12 -> 15 (screen 113, the MK2's node x; its y word stays stock)
    'category icon node x (0x08e39234 + 8)': (0x08e3923c, 0x08e3923e),
    # an opened folder's header: the title line drawer FUN_08dc1426's FUN_08db7ec4 pool word -> fh_ttl (type 1
    # -> 53, the open folder 0x30 = the MK2's 0xc4; fh_ttl in the appended region)
    'title line drawer: the icon getter pool word (0x08dc152c -> fh_ttl)': (0x08dc152c, 0x08dc1530),
    # MAIN TITLE BAR 30 rows: column 2 of the bar-image table (initialiser of 0x0e734d60, 10 rows x
    # 12 bytes) names the stage's ids 0x980.. (its accessor goes through the accessor entry above; the slot is the stock main
    # bars' pixel memory, written at run time only)
    'bar-image table column 2: the main title bar ids (10 x 2 bytes)': [(0x08e61e08 + 12 * k, 0x08e61e0a + 12 * k) for k in range(10)],
    'Latin / Cyrillic language set descriptors (initialiser of 0x0e73366c)':
        [(0x08e60710 + 16 * s, 0x08e60710 + 16 * s + 16) for s in (0, 2, 3, 4, 5, 6, 7, 8, 12, 13, 14, 15, 16, 17)],
    'pixel-writer getter literal (0x08c2f92c)': (0x08c2f92c, 0x08c2f930),
    'draw-string references (FUN_08c2d19c, 11 literals)': [(x, x + 4) for x in (0x08d272c8, 0x08d2762c, 0x08db3f10, 0x08db5780,
                                                          0x08dbb8bc, 0x08dc00ac, 0x08dc03e0, 0x08dc668c, 0x08dc6a3c,
                                                          0x08dc6cf8, 0x08dccee8)],
    # stage 8: NEEDLE COUNTDOWN (build_needle.py); its image ids go through the accessor entry above
    'needle task literal (FUN_08d47ad8 -> FUN_08d3e814)': (0x08d47b38, 0x08d47b3c),
    'NEEDLE LOCK message call (0x08d3e876)': (0x08d3e876, 0x08d3e878),
    'beat countdown cue-list search (FUN_08cf9b20, 10 bytes)': (0x08cf9c52, 0x08cf9c5c),
    'row 2 drawer, main screen (FUN_08dc32b4, 10 bytes)': (0x08dc34fe, 0x08dc3508),
    'row 2 drawer, PERFORM (FUN_08dc1a7c, 10 bytes)': (0x08dc1cc6, 0x08dc1cd0),
    'overview tick-row literal (FUN_08dbced6)': (0x08dbd900, 0x08dbd904),
    # stage 9: INSTANT DOUBLES (build_instd.py); its SYNC images go through the accessor entry above
    'SYNC handler touch branch (0x08d5322c: tst -> clrt)': (0x08d5322c, 0x08d5322e),
    'load start: the same-track test without the sync condition (0x08d3a1d0)': (0x08d3a1d0, 0x08d3a1d2),
    'load start: the master\'s player state test, 3 or 4 (0x08d3a1fa, 10 bytes)': (0x08d3a1fa, 0x08d3a204),
    'load start: the hidden-follow flag after the same-track test (0x08d3a34e, 10 bytes)': (0x08d3a34e, 0x08d3a358),
    'record clear FUN_08d3ac6a: the flag steps (0x08d3ac6a, 10 bytes)': (0x08d3ac6a, 0x08d3ac74),
    'follow function: the MK2\'s flag block before its unlock (0x08d41284, 12 bytes)': (0x08d41284, 0x08d41290),
    'deck task sync state gate (0x08d9ea52, 4 bytes)': (0x08d9ea52, 0x08d9ea56),
    # stage 10: SCREEN FRAME RATE (build_fps.py): fixed 30 fps, no UTILITY row (only these two sites)
    'gui_task: the sleep test (0x08d790aa, 10 bytes)': (0x08d790aa, 0x08d790b4),
    'frame interrupt: the flip test (0x08d78b22, 10 bytes)': (0x08d78b22, 0x08d78b2c),
    # the render's GUI timer credit `mov #50,r4` -> `mov #33,r4` (verify_fps checks it)
    'render: the GUI timer credit (0x08db697e, mov #33,r4)': (0x08db697e, 0x08db6980),
    # stage 11: UTILITY ROWS (build_rows.py): image 0x357's pixels, in place
    'UTILITY list background image 0x357: the MK2\'s alternating rows (pixels 0x087a6000..)': (0x087a6000, 0x087f7a20),
    # the UTILITY cursor / edit row cells 0x3df / 0x3e0 = the MK2's 0x620 / 0x621 (672 x 30, in place)
    'UTILITY cursor row cell image 0x3df: the MK2\'s 0x620 (pixels 0x08a617c0..)': (0x08a617c0, 0x08a617c0 + 672 * 30 * 2),
    'UTILITY edit row cell image 0x3e0: the MK2\'s 0x621 (pixels 0x08a6b540..)': (0x08a6b540, 0x08a6b540 + 672 * 30 * 2),
    # stage 12: VERSION TEXT (build_version.py); its getter and text sit in the appended region (0x091e8000..)
    'start-up screen: the version getter pool word (FUN_08dd2e74)': (0x08dd2fec, 0x08dd2ff0),
    **({'UTILITY > VERSION No.: the version getter pool word (FUN_08dd18e0)': (0x08dd1a84, 0x08dd1a88)}
       if os.environ.get('VERSION_UTILITY', '1') != '0' else {}),
    # stage 14: REKORDBOX LOGO (build_logo.py): the three logo pictures' pixels, in place
    # (each block must be touched; verify_logo checks that only the artwork pixels inside them changed: the hexagon mark
    # and every letter pure white, black and key columns as stock)
    'rekordbox logo images 0x10e / 0x10f / 0x110: mark + letters white (pixels 0x08216fd0..0x0824a8d0)': [
        (0x08216fd0, 0x082282d0), (0x082282d0, 0x082395d0), (0x082395d0, 0x0824a8d0)],
    # stage 15: GATE CUE (build_gate.py): its page is appended; the record chain words lie in the
    # packer / unpack entries above, the UTILITY literals above; verify_gate checks every word's value
    'GATE CUE: the four PLAY handler pool words (deck states 3 / 5, 4, 8)': [(x, x + 4) for x in (0x08d4b05c, 0x08d4b060, 0x08d4af24, 0x08d4aefc)],
    'GATE CUE: the key step pool words (FUN_08d44186)': [(x, x + 4) for x in (0x08d4aee8, 0x08d4b07c)],
    'GATE CUE: the hot cue press pool words (FUN_08d391e6)': [(x, x + 4) for x in (0x08d4436c, 0x08d443ec)],
    # the GATE button: its images through the accessor entry above; the PERFORM
    # touch head literal (FUN_08dd0128's, single user 0x08d5263a) and the PERFORM refresh word of the ROM screen table
    'GATE CUE button: the PERFORM touch literal 0x08d5278c': (0x08d5278c, 0x08d52790),
    'GATE CUE button: the PERFORM refresh word 0x08e63804 (the ROM screen table, the one the manager reads here)': (0x08e63804, 0x08e63808),
}
if os.environ.get('TW_TEMPO_FINE', '1') != '0':
    # stage 17: FINE TEMPO (build_tempo.py): the fader handler's steps table (= its clamp table) and its two range
    # blocks, rewritten in place (on stage 16's setting: ON the 0.00 band, then the fine value; OFF the stock value; each
    # block's MUL table and setting word inside it; verify_tempo checks each old and new value)
    allowed['FINE TEMPO: the fader steps table 0x080b7d50 (4 longs)'] = (0x080b7d50, 0x080b7d60)
    allowed['FINE TEMPO: the two range blocks of FUN_08d49e68 (fresh / recompute, 79 halfwords)'] = \
        [(0x08d4a03a, 0x08d4a08a), (0x08d4a3e6, 0x08d4a434)]
if BP:
    # stage 16: BPM WITH TWO DECIMALS (build_bpm2.py); its lookup entry goes through the accessor entry above, its info
    # pass through stage 3's info-bar pool word, its tap through the touch literal above, its record field through the
    # packer / unpack entries above; every node record, touch word and plane immediate stays stock (OFF is the image: the
    # code applies ON at run time); here: the overview's 8 plane create literals and the position lines' move literal
    # (one pool word each), the stock art of the images it stores wide (zero-filled; the instant doubles art in stage 9's
    # area likewise, inside APPEND)
    allowed['BPM with two decimals: the 8 overview plane create literals'] = \
        [(x, x + 4) for x in BP['CREATE_LITS']]
    allowed['BPM with two decimals: the position lines\' move literal 0x08dbd720'] = (BP['MOVE_LIT'], BP['MOVE_LIT'] + 4)
    allowed['BPM with two decimals: the narrow SYNC / MASTER / BPM frame art it stores wide (zero-filled)'] = \
        [tuple(z) for z in BP['ZERO']]
    assert len(BP['CREATE_LITS']) == 8 and BP['MOVE_LIT'] == 0x08dbd720
flat = []
for k, v in allowed.items():
    for r in (v if isinstance(v, list) else [v]):
        flat.append((k, r[0] - B, r[1] - B))
spans = sorted((s_, e_) for _, s_, e_ in flat)
stray = sorted({i for i in diff if not any(s_ <= i < e_ for s_, e_ in spans)})
stray = [(hex(i + B),) for i in stray]
chk(not stray, f"{len(diff)} changed bytes in {len(ranges)} ranges, all inside the allowed set" + (f"; STRAY {stray[:6]}" if stray else ""))
for k, v in allowed.items():
    rs = v if isinstance(v, list) else [v]
    touched = [r for r in rs if any(lo < r[1] - B and hi >= r[0] - B for lo, hi in ranges)]
    chk(len(touched) == len(rs), f"touched: {k}")
# the cave area was 0xFF padding before
cave_was_free = set(a[0x080f6000 - B:0x080fbf00 - B]) == {0xff} and set(a[0x080f5300 - B:0x080f6000 - B]) == {0xff}
chk(cave_was_free, "cave areas were free (0xFF) in the stock app")
# the 8 hot cue stage (0x080fa000..0x080fc000) and the RGB project (0x080fc000..) must find their caves untouched
chk(b[0x080fa000 - B:0x08100000 - B] == a[0x080fa000 - B:0x08100000 - B], "0x080fa000..0x08100000 untouched (8 hot cue stage / RGB project)")
ext = b[len(a):]
chk(len(ext) == 0 or ext[:0x091be000 - APPEND_LO] == b'\xff' * (0x091be000 - APPEND_LO), "padding 0x091bd788..0x091be000 is 0xFF")
sys.exit(0 if ok else 1)
