# MK2 HOT CUE MARKERS on the XDJ-700 v1.15 (stage 6, `src/build_markers.py`)

Notes behind the stage. The reference is a stock XDJ-1000MK2.

## What the MK2 draws

* Each hot cue is an **11 x 10 box** filled with the cue color. The MK2 letter image (964 + letter, A..H = 964..971, 16 x 9
  RGB565, color 0x0841, key 0xf81f) is drawn over it at the same top-left corner. Row 0 and columns 0-1 / 9-10 of the image
  are transparent, so the black letter sits inside a 1 px top / 2 px side border.
* **Detail waveform, main screen:** one box above and one below the waveform at the cue (screen rows 170..179 and
  302..311). The 2 px bar tick under a box on a bar sits at box columns 4..5.
* **PERFORM detail:** above only (rows 64..73).
* **Overview:** one box above and one below the waveform.
* Memory cues and the cue point are drawn in the MK2's look as well (section "The MK2's memory cue / cue point look").
* The MK2's HOT CUE COLOR option only drives the pad LEDs: its on-screen boxes always use the rekordbox color. This stage
  does the same. The pads follow HOT CUE COLOR.

## Why "above and below"

The stock 700 also draws every hot cue twice:

* Detail: the per-column routine paints its triangles into two 504 x 5 strips. One goes over canvas rows 0..4, the other
  over rows 137..141.
* Overview: the drawer places triangle + letter at y 4 and y 0x33 of the 60-row overview bitmap.

The MK2 does the same with boxes, and on PERFORM it draws the top row only. These positions are the firmware's own.

## How the 700 draws hot cues (stock)

* **Detail, main screen:** the rasterizer FUN_08dc39b6 calls FUN_08dc4136(column, entry, entries per column) for every screen
  column, when *(0x0e734e00) != 0.
  * The routine scans the column's entry window [entry - n/2, entry - n/2 + n) of the 8-byte-per-entry flag table:
    last index at 0x0ba3c050, array at *(0x0ba3c050 + 0x2ee10).
  * The u16 at +0 carries the slot bits 0x20 / 0x40 / 0x80 (A / B / C).
  * It copies 9 x 5 triangles into the strips 0x0c0ca2cc / 0x0c0cb67c: byte +2 bit 0 = 482, bit 1 = 483 (hot loop),
    bit 2 = 466, bit 3 = 467.
  * After the column loop and the mirror copy, the strips are laid onto the canvas (set-up at 0x08dc3f4a). The playhead line
    comes after that.
* **PERFORM:** FUN_08dc2754 / FUN_08dc2e56 work the same way, with one strip (0x0c0a5c0c, canvas 0x0c09408c, set-up at
  0x08dc2cd4).
* **Overview:** the drawer FUN_08dbab58 walks the marker list 0x0ba6ca8c (101 x 16 bytes, flags u16 at +0, x at +4).
  * Bits 0x20 / 0x40 / 0x80 and 0x100 / 0x200 / 0x400 = A / B / C.
  * It draws triangles through the helper FUN_08db5c84(bitmap, x, y, image), with the bitmap at *(0x0e735638).
  * Letters are queued and drawn later.
  * The cue point (flags 2 / 4) is drawn in a last pass.
* **Entry units:** 150 entries per second, entry = floor(3 * ms / 20) = ms * 150 // 1000.
  The flag builder FUN_08db5e6a does not convert hot cues itself: it takes the half-frames of the deck's cue list (record
  +8 there), and the stock cue service FUN_08b7a088 fills those with FUN_08cfb754 = trunc(ms / 6.666...) in double (the
  constant 0x401aaaaaaaaaaaaa, 20/3 rounded down, so a multiple of 20 ms lands on its entry; simulated for both FPU
  rounding modes: equal to ms * 150 // 1000 everywhere). The MK2's cue service converts with FUN_0944608c, the same code
  and constant. The beat ticks use the same rule: the builder's beat-grid list 0x0ba3c060 ({ms, beat} pairs, copied at
  0x08db4c3e) goes to the per-entry beat byte at +0x2ee14 (read per column by the detail drawer, 0x08dc3c2c) at entry
  (ms + the signed grid offset, the halfword at 0x0ba3c054) * 150 * 0x10624dd3 >> 38 = floor((ms + offset) * 150 / 1000);
  the MK2 has the identical loop at 0x09522b5a. Neither app has an ms * 4914 conversion (no 4914 code literal in either;
  the only aligned 32-bit 4914 is an MK2 data-table word at 0x095ca5ac that no code loads as a constant). The stock list
  holds 0x12f2 = 4850 for a cue at 32338 ms. This stage and the 8 hot cues stage use the stock rule.
* **Overview x:** the same builder sets a list entry's x (+4) to hf * 500 / length
  (0x08db617e: `mov #125; shll2` = 500, `mul.l` by hf, udiv 0x08e1c09c by the length at 0x0ba6d0dc; the MK2 at 0x095210ba
  the same), no shift after the divide. (A computation of ((hf * 125) / length) << 2 would drop the two low bits and put
  the box 0..3 px left of the stock x for 3 in 4 positions.)

## The stage

* **Capture.**
  * The main column routine's entry belongs to stage 1 (its color pre-hook). The stage chains behind it: stage 1's
    continuation literal (0x08dc4140) points at `mk_dcol`.
  * FUN_08dc2e56 gets its own entry hook (5 pushes displaced, replayed).
  * `mk_cap` notes, per letter, the column whose window holds the cue. Without an 8-cue table that is the stock flag bits;
    with one, the cue entries computed once per frame.
* **Two flag families.** A cue recorded on the player must not leave the old arrow flag. The stock detail draws a hot cue
  from two families of flags per entry:
  * the cue list: u16 bits 0x20 / 0x40 / 0x80 = A / B / C, byte +2 bit 0 (green down triangle 482, the upper strip) or bit 1
    (orange 483, a hot loop);
  * the deck's cue slots: u16 bits 0x100 / 0x200 / 0x400 = slots 1..3, byte +2 bit 2 (green up triangle 466, the lower strip)
    or bit 3 (orange 467). With the 8 hot cues stage's LRU a slot can hold another letter (D in slot 1 showed 0x100).

  A capture that takes the letter from the list family only fails for a cue recorded on the player: its slot family can sit
  in another column (apart far enough to show) or come alone. The slot's triangle then stays on screen, and a slot-only cue
  gets no box at all. So:
  * stock path: a letter comes from either family; a letter the list family named in this frame keeps that column
    (SEEN bits), else the slot family's column;
  * every column whose window holds byte +2 bits 0..3 is marked in a 504-bit ERASE map, with or without the 8-cue table
    (there the letters still come from the table only: a slot's letter can be wrong);
  * the post-pass clears both strips (PERFORM: its one strip) at every marked column, 11 px from the column - 4 as under a
    box, then resets ERASE / SEEN.

  So no stock hot cue triangle is left on the detail waveforms. Per screen block: COLS (8 x u16) + SEEN (+16) + ERASE (+20,
  63 bytes). The overview already took both families.
* **Post-pass.** It runs at 0x08dc3f4a (main) / 0x08dc2cd4 (PERFORM), 6 instructions each, which are replayed afterwards with
  the same registers. For every captured letter it:
  * clears the 11 x 5 strip pixels under the box, which removes the stock triangle drawn at the same column;
  * draws the box on the canvas: left edge = column - 4, rows 0..9 (and 132..141 on the main screen), clipped to 0..503.

  Then it clears the ERASE columns (`mk_erase`). The playhead line still comes after, so it stays on top.
* **Overview.** A wrapper sits in front of whatever owns the drawer's entry:
  * It notes the stock A / B / C positions and saves the flags, clearing the hot cue bits (mask 0xf81f).
  * It runs the drawer, then restores the flags.
  * It draws the box images at (x + 4, 0) and (x + 4, 50): column 0 black, the box in columns 1..11, so the box covers
    x + 5 .. x + 15. This is the MK2's overview drawer FUN_09527926: a black 12 x 10 rect at x + 4 (0x09527c1a / 0x09527c22
    `mov.l @(4,r9),r2` / `add #4,r2`), the color 11 x 10 at x + 5 (0x09527daa `add #1`), and the letter image at x + 5
    (0x09527de0 / 0x09527dec `add #5,r5`). The triangle's centre is x + 8.
  * The boxes go through the helper body after its image lookup (entered at 0x08db5c9a with r0 = our record). The record is a
    copy of the stock record 469 with w 16, h 10, pitch 32 and our pixels. No new image ids are needed.
  * Each box image (16 x 10: column 0 black, the box in columns 1..11, columns 12..15 transparent) is repainted only when
    the letter's color changes, through P2 + ocbi + synco.
  * Last, it draws the cue point markers again on top.
* **Colors.** `mk_colours` reads the loaded track's hot cue list itself (ctx = *(0x09826be4); count at ctx + 0x1388, entries
  of 0x38 bytes at *(ctx + 0x138c): +14 hot cue number, +48 tail size, +52 tail pointer -> color index, R, G, B, the PCP2
  color block). This is the same parsing as stage 1, without its option and palette.
  * A hot cue 1..8 with a color block gets that RGB as RGB565.
  * A cue without one (made on the player), or with 0,0,0, is green 0x1fe0 (24,255,0).
  * The transparency key 0xf81f is moved one step off.
* **Eight cues** (`TW_HC8_SYMS=<the 8 hot cues stage's .syms.json>`, used by `XDJ700 Combined`):
  * The letters come from that stage's table: VAR_MASK, and MSTAB in ms. Entries = floor(3 * ms / 20) (`mk_ent`:
    (3 * ms) * 0xcccccccd >> 36, exact while 3 * ms < 2^32, i.e. up to 397 h), the stock rule above. (A conversion of ms * 4914 >> 15 would put every box 3
    entries early at 1:00, 11 at 5:00, 22 at 10:00 against the beat ticks, memory cues and stock flags.) verify_markers
    checks mk_ent at the 20-ms edges and up to 397 h, and the capture / overview cases against ms * 150 // 1000.
  * Overview x (`mk_ovx8`) = entries * 500 / length, at most 500 (unsigned compare), with the length at 0x0ba6d0dc: the
    stock builder's x above, so a box sits where a stock A / B / C at the same entry would. verify_markers checks mk_ovx8 at
    the x steps, past the track end and with the unsigned clamp.
  * That stage's own overview markers (`ov_markers`) are switched off (rts) - when it has them: Combined builds it with
    `HC4_OVERVIEW=0` (its syms say so, no `ov_markers`), the overview drawer entry stays stock and this stage hooks it
    itself with `mk_ovtramp` (as in a build without the 8 hot cues stage). The decision is taken from
    the syms (`HC8_OV`, exported), with asserts: syms and `ov_markers` agree; layer off -> entry stock; layer on -> the
    entry leads to that stage's `ov_wrapper`.
  * Without an .EXT cue list (mask 0) the stock A / B / C are used.
* **Code / tables:** two 4 KB pages after the input image (0x091c1000..0x091c3000 on the Tweaks chain).

## Hot loops

The loop look is copied from the MK2. For the markers that means:

* **What the MK2 draws.** A hot LOOP gets exactly the box of a plain hot cue: the same 11 x 10 fill, the same letter image
  964 + k, the same places (detail above / below, PERFORM above, overview above / below). No loop span and no loop-end
  marker for a stored loop; the orange span appears only while a loop plays (live-loop range bits, not the marker code).
  (On the stock MK2 a loop B is magenta and E red with no span when not looping; a G recorded during the E loop is orange.)
* **The only difference: the color of a loop without a stored color.** The MK2's detail routines FUN_095351ba (main) /
  FUN_09532c62 (PERFORM) fill a loop box (kind byte bit 1 / bit 3) with 0xfb80 (literals 0x0953552c / 0x095357b8 /
  0x095330b0) and a plain box with 0x07e0, unless the entry's color word is type 9 (RGB). Its overview FUN_09527926:
  loop -> color type 3 (255,113,0) = 0xfb80, plain -> type 5 (0,227,0). 0xfb80 is also the stock 700's own orange loop
  triangles 467 / 483.
* **The change (`LOOPCOL = 0xfb80`).** `mk_colours` takes the loop letters in r4: a letter without a stored color gets
  LOOPCOL when it is a loop, DEFCOL when not; a stored color always wins (the get_colours form tests the loop bit only on
  its "no color" path; the list form pre-fills LOOPCOL / DEFCOL and the list walk overwrites). It saves r4 itself.
  The plain-cue default DEFCOL stays 0x1fe0 (the MK2's 0x07e0 / (0,227,0) is a separate decision).
* **Where the loop letters come from (`mk_lp`, r5 = the stock byte).**
  * With the 8-cue table (VAR_HAVEEXT non-zero, the same test as `mk_cap` / `mk_ov`): the 8 hot cues stage's
    VAR_LOOPMASK (a byte at VAR_MASK + 4 = 0x080fa00c; bit n = hot cue n + 1 is a loop; its stub, rec_send and del_cue keep
    it, its pads take the loop look from it). The build asserts that TW_HC8_SYMS has it and that it is VAR_MASK + 4.
  * Else the stock flags. Detail: the capture keeps byte +2 next to the u16 flags and ORs into LOOPS (COLS + 17, a free
    byte; reset with SEEN by `mk_erase`) the letters of a family whose loop bit is set: byte +2 bit 1 = the cue list's
    (0x20 / 0x40 / 0x80; the 700's flag builder FUN_08db5e6a sets it for a record with +4 & 0x20), bit 3 = the deck slots'
    (0x100 / 0x200 / 0x400). Overview: the walk zeroes OVL and ORs in the letters of every list entry with +8 bit 0 (the
    same builder sets it from the same record bit; the stock drawer draws its orange 483 / 467 from it).
  * Callers: `mk_dpost` (DCOLS + 17), `mk_ppost` (PCOLS + 17), `mk_ov` at ov_have (OVL), each right before `mk_colours`.
* **Safety.** Only the drawing path changes: fixed addresses (VAR_HAVEEXT word, VAR_LOOPMASK byte, OVL, COLS + 17, list
  entry + 8, which the stock drawer reads too), fixed 8-step loops, no new pointers, nothing in the hot cue registration
  path. A one-frame color flicker is possible while hc4's stub rebuilds VAR_LOOPMASK at a load.
* **Limits.** The stock-DSP 8-cue builds (full / flac) keep no D..H bits in VAR_LOOPMASK (they play D..H loops as plain
  cues), so a colorless rekordbox loop on D..H stays green there (matches their pads / playback, not the MK2). The MK2
  colors its rows from two families: in the same session its lower rows of a REC-recorded colorless loop are
  (255,141,0) (the record message's default), ours 0xfb80 on every row; what the MK2 shows there after a reload is not
  known. A loop recorded with HOT CUE COLOR ON gets whatever stage 1's rc_hook stores (the MK2: always orange).

## Tests

`src/verify_markers.py` (it runs on this chain, on a chain with the 8-cue table and on the stock app):
* hooks and untouched stock code; where this stage owns the overview drawer entry (`chain.ov == mk_ovtramp`): the 12-byte
  entry patch to `mk_ov`, `mk_ovtramp` = the 6 stock pushes + jmp 0x08dbab64, the drawer body 0x08dbab64..0x08dbae94 stock
  (stage 1's helper literal at 0x08dbae94 excluded), and the drawer stub pops its 6 pushes back into r13..r8 (25 frames);
  with the 8-cue table the syms say `HC8_OV` false;
* 300 random capture windows per screen, against a Python model, with registers / stack / continuation (both families,
  triangle bits);
* 40 frames of columns per screen with the state kept between columns (the list family's priority, ERASE);
* the recorded-on-the-player cases: slot family alone, list and slot apart;
* both post-passes pixel by pixel (boxes, clipping, strip clears) and their register replay;
* 25 random overview lists: what the drawer sees, the restore, the draw calls, the box pixels, the cue point redraw;
* repaint only on a color change;
* with the 8-cue table: 200 capture cases, 20 overview cases, the ov_markers patch, `mk_ent` at the 20-ms edges and
  `mk_ovx8` at the x steps;
* hot loops: `mk_colours` with r4 = 0 / 0xff / 0x12 / 0xa5 / 0x80 / 0xffffffa5 (mk_lp's sign-extended byte): a loop without
  a stored color LOOPCOL, a stored color wins, r4 kept; the stage's LOOPCOL = the MK2's 0xfb80 (fixed in the verifier,
  not read from the syms); the capture model's LOOPS (byte +2 bit 1 = the list's letters, bit 3 = the slots'); the
  post-passes with (loops, have): VAR_LOOPMASK against COLS + 17 holding the opposite bits; the overview's +8 bits (OVL
  value, box pixels, the drawer sees +8 unchanged, a stale OVL from the previous frame cleared); with the 8-cue table a
  random VAR_LOOPMASK decides the box colors and a stock +8 loop bit is ignored; mk_lp's literals = hc4's VAR_LOOPMASK
  (VAR_MASK + 4) / VAR_HAVEEXT.

Mutation checks: a wrong letter color, a 1 px detail shift, a 1 px overview shift, the slot family not read, the list
family's priority dropped, ERASE not marked, ERASE columns not cleared, a wrong LOOPCOL constant, a loop default over a
stored color, the list's loop bit read from bit 3 / bits 1 and 3 swapped, byte +2 not kept, LOOPS not reset, mk_lp always
the stock byte / always VAR_LOOPMASK, OVL not zeroed, mk_colours not saving r4, a nopped push in `mk_ovtramp`.

## MK2 default colors and the lower row

Reference: the stock XDJ-1000MK2 (the MK2's track hot cue list 0x0e31f5ec, its deck-slot list 0x0e31f4cc = R<<24|G<<16|B<<8|9, slot records 0x0d5adf68 + s * 0x6c).

* The overview has two families: the UPPER row = the track's hot cue list (FUN_09527926: type 9 = stored RGB, else type 3
  (255,113,0) 0xfb80 for a loop, type 5 (0,227,0) 0x0700 for a plain cue); the LOWER row = the deck slots that hold the
  LOADED track's cues (the handler drops another track's slot, 0x09538522..46), in the slot's color: the stored RGB, else
  (0,255,0) 0x07e0 (code 0x15) for a plain cue and (255,140,0) 0xfc60 (code 0x24, on screen (255,141,0)) for a loop - for
  every cue without a stored color, recorded on the player or a colorless stick cue (the slots rebuilt from the stick get
  the same defaults; the MK2's own "recorded on the player" state plays no part, so no VAR_SLOTREC).
* Main detail (both rows) and PERFORM: the stored RGB, else 0x07e0 / 0xfb80. A column shared by the two families shows the
  hot cue list's color (the list pass rewrites element +8).
* HOT CUE AUTO LOAD off, pads carried from another track, a track loaded: lower overview row and main detail lower row empty;
  upper rows and PERFORM show the loaded track's stored cues.
* What the MK2 stores: a plain cue recorded with COLOR ON = the palette color; with OFF = none; a loop recorded with ON or
  OFF = none (its slot alone holds (255,140,0)). Stage 1 stores the same (COLPEND) - no stage 1 change.

The port (GUI only; knobs default 1, both 0 = the plain look):
* `MARKERS_MK2GREEN=1`: a plain cue without a color 0x07e0 on the detail / PERFORM (COL565), 0x0700 on the overview's upper
  row, 0x07e0 on its lower row (0 = DEFCOL 0x1fe0 = (24,255,0) everywhere).
* `MARKERS_LOWROW=1`: the overview's lower row from its own 8 box images (they are color-baked and read by DMA, so they
  cannot be repainted between the two blits): LOWPIX 0x0952c000..0x0952ca00 in runtime RAM (free gap after stage 10's PMS,
  below route B's NEWREC; Combined ram_map region s14), records BOXREC2 and painted colors LASTCOL2 (start KEY: the first
  frame paints them) in this stage's area, mk_pix -> mk_pixr with two table sets (PIXSET), P2 writes + ocbi + synco as for
  the upper images; a colorless loop 0xfc60 there. With the 8-cue table (HAVE) mk_lowm = VAR_MASK & VAR_LOADED (hc4: the
  pads holding this track's cue; = VAR_MASK with AUTO LOAD on, 0 for carried pads): the lower overview blit and the main
  detail's lower box (and the clearing of the bottom strip under it) only for those letters; on the stock flags every
  letter, as before.
* "Stored color" = the 0x80000000 valid bit of stage 1's get_colours words (`cmp/pz`), never a 565 compare (a stored
  (26,255,0) is 0x1fe0 = DEFCOL); the stage-1-less form keeps its RGB 0,0,0 rule. COL565 is computed as before; COLOV +0 /
  +16 are the overview's upper / lower tables.
* Area: Combined s14 code 0x091e7f90..0x091e8820, in the area 0x091e7000..0x091e9000.

verify_markers covers both knob settings, each with and without the 8-cue table and in the form built on the stock input.
Mutation checks: presence from MASK only / LOADED only / without the HAVE test / ignored on the overview / ignored on the
detail / bit order k+1 (both), the bottom strip cleared without a lower box, lower loop 0xfb80, loop / cue defaults swapped
below, the lossy DEFCOL test, the upper default over a stored color, the valid bit as a non-zero test, wrong upper /
detail / lower defaults, the lower blit from BOXREC, mk_pix2 reading the upper colors, the upper reading the lower colors,
LASTCOL2 aliased to LASTCOL, the sentinel = DEF_L, no ocbi, LOWPIX inside NEWREC.

### The lower rows on the load path
hc4 decides a load's pads (VAR_LOADED) only in
a PERFORM refresh - ui_have, the first refresh after the deck task's stub set VAR_REBUILT (ui_ldset0 = CO_LOAD's answer, 0
without the hook; ui_dec = VAR_MASK when the auto-load byte INFO + 0x3c / CO_AUTO says so). After a boot load or any load
with PERFORM closed VAR_LOADED is 0 or the previous track's.
* mk_lowm: VAR_REBUILT clear -> VAR_MASK & VAR_LOADED (as before); set (the decision still to come) -> the decision that
  refresh WILL take: without the hook (full) the auto-load byte set -> VAR_MASK, clear -> none; with the 8 Hot Cue Preload
  builds' carry-over hook (VAR_COHOOK) its new op CO_PEEK 7 (DSP mod pre8.py co_peek: co_load's own-again pads + co_auto's
  load-latch rule, read only, nothing consumed) & VAR_MASK. VAR_REBUILT is read again after VAR_LOADED / VAR_MASK (a load
  landing in between = pending). r2..r7 / pr kept round the hook. pre8 emits co_peek with the same knob (MARKERS_LOWROW=0:
  no co_peek; an older hook answers -1 = every letter).
* MK2 reference (stock XDJ-1000MK2): the lower rows right after a load on the
  main screen = the slot list 0x0e31f4cc = the deck slots holding cues whose identity is the loaded track's - AUTO LOAD ON
  (empty or carried pads) and rekordbox SETTING with the track's flag set: every cue; OFF with empty pads, or with pads of
  another track: none; OFF over pads holding this track's cues loaded through the SAME browse list: every one of them
  (B5); through ANOTHER list: none (A3: the MK2's slot identity +0x10..+0x1c holds the list position, the 700's track key
  only +0 / +4 - ours shows them, a known deviation of the carry-over key, pads alike); a CALL on a carried pad adds its
  box (A6). PERFORM having been used before makes no difference.
* Tests: verify_markers (mk_lowm on a table of states, a hook stub that clobbers r1..r7 / pr, the stub landing between the
  reads, no write, the post-pass and overview while pending); verify_padstate LIFECYCLE (the real stub, no refresh: mk_lowm
  = the coming decision; then ui_wrapper); DSP mod verify_carry LIFECYCLE (every load decision of its scenarios: mk_lowm
  before the refresh = VAR_MASK & VAR_LOADED after it; a 400-state fuzz of pads / keys / slots / latch / flag; co_peek
  writes nothing).

## The MK2's drawing order on the detail waveforms

The D..H hot cue bits are not in the 700's per-column flag table (the MK2's 12-byte elements carry all 8 letters
in two families; the 700's static 540,000 x 8 B array at 0x0bc74f30, set up in FUN_08db6ba8 and cleared every frame at
0x08db60e6, has room only for A..C; widening it would need +2.16 MB). Every reader of both arrays was listed (Ghidra +
literal scans): apart from the frame builders, the allocation and the waveform bodies
(flags 8 / 16 only: orange loop, grey rows; Colored Waveforms the same) the hot cue bits are read only by the per-column marker
routines (700 FUN_08dc4136 / FUN_08dc2e56, MK2 FUN_095351ba / FUN_09532c62) and, on the 700, by this stage's capture and
stage 1's color pre-hook; the overview uses the marker list. Nothing outside the drawing (beat jump, needle, LINK) reads them.
Since this stage draws D..H from the 8-cue table, the bits themselves change nothing; what matters are the places
where the drawing differs from the MK2's per-column drawing:

* **Order of overlapping boxes.** The MK2 draws a box INTO its marker strip column by column (left to right) and in the
  column's window entry by entry: the later column / entry is on top. Boxes drawn after the strips in letter order A..H
  would differ: with C moved to D + 125 ms the MK2 has C over D, letter order would give D over C (main detail both rows,
  PERFORM, default zoom and widest zoom).
* **Memory cues and the cue point against a box.** The MK2 draws them in the same strip in the same order (the cue points in
  the routine's loop 2, after every box of their column): one in a later column, or the cue point in the box's own column,
  lies on top of the box. (Clearing the strip under every box would hide them: on the MK2 a memory cue + cue point one beat
  after G at the widest zoom are on top of G.)
* **The cue point's element (main screen).** FUN_095351ba draws no upper box (and no memory cue) at an element whose bit 1 (the
  cue point above) is set, no lower box where bit 2 is set; FUN_09532c62 (PERFORM) has no such rule.
* **Screen edges.** The MK2 draws a box only at columns 5..491 (4 < column, column - 4 >= 0, column + 8 < 500); this stage
  clipped boxes at 0..503.
* **The window near the track end.** Both stock routines extend a column's window to the last entry when fewer than its width
  remain after it, and draw nothing for the column whose window ends exactly at the last entry; the capture used the plain
  window. The MK2 also has no element past the last entry: no box for such a cue.

The overview needs nothing: the memory cue and the cue point are drawn over the boxes there on both, and the boxes go in
list order = letter order. (The 700's stock memory cue and cue point images differ from the MK2's; see the next section.)

**The change (`MARKERS_ZORDER=1`, default; 0 = the earlier drawing).** GUI only, no RAM gap: per
screen a Z block (LOFF, CUEB, NITEM, 12 items) and the shared ZEV (28 events) / ZMAP (two 504-bit maps) in this stage's
area; code 0x091e8210..0x091e8f64 on the Combined chain (in the area 0x091e7000..0x091e9000).
* `mk_win` (after both window set-ups in `mk_cap`): the stock window.
* `mk_le` / `mk_le8`: wherever a letter's column is noted, its entry - window start (LOFF) and its element's cue point bits
  (CUEB). With the 8-cue table no letter past the last entry.
* `mk_item` (in the window scan): what the stock routine draws there - a memory cue (bit 0, color index 0..8), the cue point
  above (bit 1) and below (bit 2) - as items {key, column, type, arg}, columns 4..491, at most 12 (a full list keeps the rest
  as before: cleared under a box).
* `mk_zpost` (in place of the box loop + `mk_erase` of `mk_dpost` / `mk_ppost`): box events for the letters at columns 5..491
  (main: none on a row whose CUEB bit is set), the items (PERFORM: not the lower cue point), sorted by the key column << 23 |
  loop 2 << 22 | LOFF << 4 | sub (0 memory cue, letter + 1 box, 1 lower cue point); the region = every box span (11 px from
  the column - 4) on its strip + every ERASE span on both strips; the region's strip pixels := 0; then in key order a box clears
  its span and is drawn on the canvas as before, an item's stock image (ACCESSOR: the stock memory table's id, 0x1e8, 0x1d4)
  is copied into its strip at the region's columns only (KEY transparent; outside the region the stock pixels stay).
  Composited by the stock overlay, that is the MK2's order.
* Not MK2-exact (documented): a cue in the last few entries of the track is drawn once at its last window's column where
  the MK2 draws it at both overlapping windows (1 px wider box at the very end); more than 12 memory cues / cue points in
  one frame's view (the 13th behaves as before).

Tests: the capture's window, LOFF / CUEB / items (random windows with memory color indexes 0 / 3 / 8 / 9 / -1), 14 fixed
post-pass cases per screen (order of overlapping / same-column / same-element boxes, edges 4 / 5 / 491 / 492, memory cue
right / left / same element / later entry, cue points in the column / one column left, the cue point's element, ERASE +
memory cue, an item off every region, an item between two boxes), 120 random frames per screen against the model, and end
to end 24 frames per screen (stock 700 strips modelled + our capture over all 504 columns + our post-pass, composited)
against a painter in the MK2's order. Mutation checks: no sort, no item replay, no edge rule, no cue point rule, the plain
window, items not clipped to the region, no loop-2 bit, box sub 0, ERASE not in the region, cues past the last entry, LOFF
of the 8-cue letters 0, CUEB & 2 only, NITEM not reset, memory sub after the box.

## The MK2's memory cue / cue point look

The 700's own memory cue and cue point images are smaller than the MK2's, and the main waveform shows no lower-row memory
cue. Reference: the stock XDJ-1000MK2.

| element | screen / row | stock XDJ-1000MK2 | stock XDJ-700 |
|---|---|---|---|
| memory cue (element +0 bit 0, color index 0..8) | main detail, above | images *(0x13bcad48 + 4 i) = 3bf 3bd 3bf 3bc 3c3 3bb 3c0 3ba 3be (RAM table; ROM init 0x095f4bc0): 11 x 6 down-triangle in the index color (f800, f818, f800, fb80, ffe0, 0700, 061f, 029f, 985f), canvas rows 0..5, left = column - 4 | *(0x0e736128 + 4 i) = 1e6 1e4 1e6 1e3 1ef 1e2 1e7 1e1 1e5: 9 x 5, rows 0..4 (upper strip), left = column - 4 |
| memory cue | main detail, below | nothing (FUN_095351ba draws no lower image for bit 0) | nothing |
| memory cue | PERFORM | the same 11 x 6 (*(0x13bcac48 + 4 i)), rows 0..5 | the same 9 x 5 (*(0x0e736100 + 4 i)) |
| memory loop | detail / PERFORM | a plain memory cue at its start (no loop-specific mark); the orange span only while it plays | the same |
| cue point above (bit 1: the memory list's entry that is the cue point) | main + PERFORM | 0x3c1: white 11 x 6, rows 0..5 (loop 1 and loop 2) | 0x1e8: white 9 x 5, rows 0..4 |
| cue point below (bit 2: the deck's cue record, one element) | main only | 0x3ac: orange 0xfb80 in a white outline, 11 x 6 with a white base row, lower strip rows 3..8 = canvas 135..140 | 0x1d4: plain orange 9 x 5, canvas rows 137..141 |
| memory cue | overview | spans: the same 11 x 6 triangle in the index color at (x + 4, 4) (color types 0 / 2 / >= 10 red, 1 (255,0,198), 3 (255,113,0), 4 (255,255,0), 5 (0,227,0), 6 (0,195,255), 7 (0,81,255), 8 (156,8,255)) | 9 x 5 image (table 0x0e7355f8) at (x + 4, 4) |
| cue point above | overview | white 15 x 8 down-triangle at (x + 2, 2) (inner color only for a color code 1..9; the builder leaves +0xc 0 for these entries: solid white) | 0x1e9: white 13 x 7 at (x + 2, 2) |
| cue point below | overview | white 15 x 8 up-triangle with an orange (255,113,0) 11 x 6 inside, at (x + 2, 51) | 0x1d4: orange 9 x 5 at (x + 4, 51) |
| order | all | per column / entry with the boxes (item (c)); overview: memory entries come before the hot cue entries in the list (builder order: deck cue, memory list, A..C, deck slots), so boxes lie over memory cues; bits 1 / 2 in a last pass on top | the same order; images as above |

The "lower-row memory cue" the MK2 shows is the cue point's lower image: a recorded memory cue becomes the cue point (CALL /
MEMORY at the cue), and its lower orange-in-white 0x3ac sits under it. A plain memory cue (cue point elsewhere) has no lower
image on either model (FUN_095351ba: bit 0 is read only in the upper branch; both flag builders set bit 2 only from the deck's
cue record +4 & 0x40, the memory list sets bits 0 / 1).

**The port (`MARKERS_MK2CUES=1`, default, needs `MARKERS_ZORDER=1`; 0 = the stock 700 look).** GUI only.
* Detail (main + PERFORM): every item's 11-px span joins the post-pass region (the stock 9 x 5 image is cleared from its
  strip); `mk_zpost` draws the item in its key order with the boxes straight onto the canvas with the MK2 image (`zc_blit`,
  11 px x 6 rows from the column - 4, KEY transparent): above at rows 0..5, the cue point below at rows 135..140. `ZITEMS` 24
  >= the most a frame holds (10 memory records + the deck cue point, each in at most two windows), so no item falls back to
  the stock look.
* Overview: `mk_ov` hides bits 0..2 from the stock drawer too (mask 0xf818), `mk_ovmem` draws the memory cues before the boxes
  (records `MREC` by color slot `MSLOT`, index > 8 -> 0 = red), the cue point pass draws `OCUREC` at (x + 2, 2) and `OCLREC`
  at (x + 2, 51) through `mk_blit`.
* Images: `mk_cpaint` paints them once (`CPAINTED`) into runtime RAM `CUEPIX` 0x0952d400..0x0952dd80 from masks + colors
  taken at build time from the MK2's own images (3ba..3c3, 3c1, 3ac; asserted to be exact) and, for the two overview cue point
  shapes, from FUN_09527926's spans (its span words asserted); P2 writes, then ocbi over every line + synco (the 2D engine
  reads the overview images by DMA). To make room in the stage's area the 8 upper overview box images moved to RAM
  `BOXPIX` 0x0952ca00 (LASTCOL starts at KEY: painted before the first blit, as LOWPIX). Combined ram_map: two s14 rows.
  Code 0x091e7bf8..0x091e89f0 on the Combined chain (in the area 0x091e7000..0x091e9000).

Tests: the RAM placement, `mk_cpaint` (every image = the MK2's own pixels read from the MK2 app, P2 writes, CPAINTED, no
second paint, ocbi on every line after the last write then synco), the post-pass model with the MK2 images on the canvas
and the item spans cleared in the strips (14 fixed cases + 120 random frames per screen + the 24-frame end to end against
the MK2 painter), a 22-item frame per screen, the overview trials with memory cues (color indexes incl. 9 / 12 / 17 /
0x100 / -1), cue points, order and pixels, the RAM box images painted over garbage and not repainted. Mutation checks: the
lower cue point at rows 137.., item spans not in the region, wrong color slot, the stock drawer still drawing bits 0..2,
memory cues after the boxes, overview cue point x / y off, no ocbi, KEY not transparent, 12 items, cue points above /
below swapped, index not clamped, repaint every frame, P1 writes, a 5-row memory cue, the lower cue point drawn above.

## The cue walk (once per frame instead of once per column)

With `MARKERS_ZORDER=1` and `MARKERS_MK2CUES=1` (the defaults) every box, memory cue and cue point on the detail waveforms is
drawn by `mk_zpost` straight onto the canvas, and every image the stock per-column routines drew into the marker strips was
cleared again by the post-pass (items' spans, the ERASE columns). So the stock routines FUN_08dc4136 / FUN_08dc2e56 only
cost time: about two thirds of a main-screen frame at zoom 0. With both knobs on (and Tweaks stage 4, PLAYHEAD POSITION, in
front - s12 in the Combined build: its window blocks give the frame's columns) the stage no longer calls them:

* **The calls.** Each rasterizer's per-column call block (main 0x08dc3ee8, PERFORM 0x08dc2cac: the gate word load / test,
  two frame loads, the `bsr`, its delay slot) starts with `bra` to the FPSCR mask after the call + `nop` (4 bytes each; the
  rest of the block stays stock and is never reached). The routines keep their bytes; the main routine's entry stays as
  stage 1 left it (its color pre-hook, never reached), the PERFORM routine's entry stays stock. Stage 1's per-column
  pre-scan (`w_detail`, its result ST+8 read only by `acc_hook` for the two image lookups inside the stock body) is not
  reached either.
* **The frame's columns.** Stage 4's window routine `qw_win` returns the frame's first column (r2) and end column (r6). Its
  two literals in the rasterizers' window blocks (0x08dc3a60 / 0x08dc27e8) point at `mk_qwd` / `mk_qwp`, which call
  `qw_win` with the same registers and stack and keep start / end per screen (QWD / QWP). The rasterizer's own frame words
  cannot tell an empty frame from a stale one (@(32) / @(36) are written on the loop path only).
* **`mk_walk`** (first in `mk_dpost` / `mk_ppost`, with the rasterizer's frame: @(16) = n, @(20) = the data offset) gives
  what `mk_cap` on every column start..end-1 gave, in the same order: the letters' columns (COLS), LOFF / CUEB, the items,
  SEEN / LOOPS (stock letters), ENT / ENTOK. Only when the gate word 0x0e734e00 is set and start < end (unsigned), as the
  column loop calls the routine (the gate is read once per frame: only the flag builder writes it, in the same task).
  * Column c's entry is (c - start + offset) * n and its window [entry - n/2, entry - n/2 + n): the windows tile one span,
    so every entry belongs to at most one column.
  * Items (and stock letters): one scan of the flag table over the entries the windows of columns max(start, 4) ..
    min(end - 1, 525) can hold (stock letters: every column), clipped to 0 .. count; an entry with u16 & 7 (stock letters:
    also the hot cue families, `K_stk` 0x7e7) gives its column by division and runs `mk_item` (and `wk_let`, the stock
    letters taken out of `mk_cap`) as `mk_cap` ran them. Five instructions per entry without a hit.
  * The 8-cue table's letters: per letter, the column whose window holds ENT[k] (mask bit, ENT <= count), then `mk_le8`.
  * A frame where some column's window takes the stock track-end rule (`mk_win`: fewer than n entries left after it), an
    n outside 1..64 or more than 4096 columns runs `mk_cap` per column (the old capture, kept). On the player the last
    column's entry is (loaded / n - 2) * n, so the rule never fires there; the fallback is for safety only.
* **No strip work.** Nothing draws into the marker strips any more, so the ERASE map (`cp_mark`, the walk in `mk_zpost`),
  the region maps (ZMAP), the strip clears (`mk_clr`, `mk_erase`) and the per-column entry routines (`mk_dcol`, `mk_pcol`)
  are not built; the post-passes return after the stock strip overlays (main 0x08dc3f9e, PERFORM 0x08dc2d0a; every
  register the rasterizers read after them is loaded there first). In the Combined build the wide stage sets the strips'
  memsets to 0 bytes.
* **Unchanged:** the boxes, items and their order (`mk_zpost`), the colors (`mk_colours` / stage 1's `get_colours`, called
  in the post-pass), the overview, the hot cue / CALL blink. A frame with more than `ZITEMS` items (more than 10 memory
  records in view: the flag builder cannot make it) now shows the extra items not at all, where it showed their stock
  9 x 5 image before.
* Either knob 0, or no stage 4 in front, builds the per-column capture behind the stock routines as before.

Tests (`verify_markers.py`, cue walk section): 160 random frames per screen and letter source (track start / end / past
it, n 0..65, no column, gate 0, no flag table, stale ENT) against the per-column capture model over every column, with
r8..r15 / MACL / MACH kept and no write outside COLS / Z / ENT / ENTOK; fixed edges (extended / empty windows at the track
end, 30 items, more than 4096 columns, letters at the item clip's columns, every cue deleted); the 24-frame end to end per
screen through the post-pass with its walk (strips filled with a pattern: never written, never shown). The Combined chain's
marker bench runs 165 frames (edges, overlaps, loops, 8 letters, track start / end, short / long tracks, random) of the
whole rasterizers against the build before the walk: identical.

## VAR_HAVEEXT from boot
The 8 hot cues stage puts VAR_HAVEEXT (syms HAVE) = 1 in the image, so on the 8-cue chains the markers come from the 8-cue
table from boot (MASK 0 before the first deck list: no boxes, stock A / B hidden) and the stock-flag branches are
unreachable (kept). verify_markers: `cpu()` pokes HAVE = 0 for the stock-flag cases (capture, post-passes, overview,
repaint), the state they were written for; two cases run the image's own HAVE (1): the overview with stock flags set (no
box, stock A / B hidden, flags restored) and the repaint frames (two frames over garbage RAM, stock flags set: no box on
either, no write to BOXPIX / LOWPIX, flags restored). A build without the hc4 stage (no HAVE) runs neither.
