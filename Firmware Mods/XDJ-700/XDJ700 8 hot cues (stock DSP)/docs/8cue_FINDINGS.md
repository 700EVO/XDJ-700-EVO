# Hot cue mods - XDJ-700 v1.15

Scope:
1. Hot cue colours from rekordbox (PCP2) on pads / overview / detail waveform (stage 1, `docs/hotcue_color_FINDINGS.md`).
2. The MK2 behaviour "newly created hot cues get a colour when HOT CUE COLOR is ON".
3. The HOT CUE COLOR on/off option is saved, on the 700 the same way as on the MK2.
4. Everything is implemented on the MK2's 8 hot cue model (A..H, 8-colour palette) although the stock 700 GUI has only A, B, C.
5. The PERFORM hot cue row is rebuilt as 4 pads + BANK + DELETE-CALL (stage 2, the rest of this file).

## MK2 facts
* New hot cue colours: when a hot cue is created on the player, FUN_09485260(pad n) runs (caller FUN_0949233e / FUN_094923da / FUN_094925ec).
  It calls the option getter FUN_0943e716; ON -> colour = FUN_0953d582(n) (palette entry n = 1..8), OFF -> default green FUN_0953d686.
  The RGB is sent to the cue (and the panel). The pad colour on screen is the cue's stored colour. Seen in the emulator with the option switched on via the
  Utility menu BEFORE creating the cues: A red, B cyan, C lime, D violet (OFF: all green).
* Palette = table of 12-byte entries {0, rekordbox colour index, 0x00BBGGRR}, ROM 0x080f9ae4 + 12*(n-1):
  | n | idx  | RGB          |
  |---|------|--------------|
  | 1 | 0x2b | 255,0,23     |
  | 2 | 0x08 | 0,196,255    |
  | 3 | 0x17 | 51,255,0     |
  | 4 | 0x3c | 77,0,255     |
  | 5 | 0x13 | 0,255,48     |
  | 6 | 0x26 | 255,94,0     |
  | 7 | 0x01 | 0,0,255      |
  | 8 | 0x20 | 255,232,0    |
  default (OFF / no colour) idx 0x15, 0,255,0 (green).
* Persistence: the MK2 DOES save the option. Both firmwares keep their Utility settings as an 8-byte record (4 halfwords) appended to a
  NOR flash settings sector (MK2 sector 0xf20000 in the emulator flash image, 700 0x7f0000). Toggling HOT CUE COLOR ON changes
  halfword 3 from 0x0022 to 0x00a2, i.e. bit 7 (0x80) of the 4th halfword = HOT CUE COLOR. Not written to the USB stick.
* 700: the same record format. Stock record after a SLIP FLASHING change: 0x0179 0x403b 0x0495 0x0022. The record writer is
  FUN_08c5bff4(hw0,hw1,hw2,hw3) (appends only if different from the last record, cached at 0x0a4fd0f4+0x24..), called from pr=0x08c5ef68
  (pack function in 0x08c5ee02..); flash primitives FUN_08c5bd2c (halfword write), FUN_08c5d9ba (program), FUN_08c5dab0 (AMD command).
  Emulator flash: attach `-drive if=pflash,format=raw,file=<16 MiB 0xFF file>,snapshot=off`.

## Results
* 700 cue list: a hot cue created on the player appears in the track's cue list (ctx+0x1368 block) with tail size 0 / pointer 0; a rekordbox cue
  has the PCP2 colour block. A hot cue present only in the DAT (PCP2 tag unknown/renamed) has no list entry at all. All three mean "no stored colour".
* Packer FUN_08d69b92: builds the 8-byte settings record in RAM (REC_BUF 0x0b707dd0 + idx*40, idx = word 0x0e7341ec, double buffered), keeps byte 6 bit 7,
  compares with the previous buffer and sends the record to the settings task (message type 2), which calls FUN_08c5bff4 (flash append). Stock Utility
  commit calls it when the row's commit function returns 1 (0x08dd2974). Unpack at boot: 0x08d6a230 (called from 0x08d69b0e).
* Flash settings sector (700): sector 127 = 0x7f0000 (8 KB), magic "FBOK" in the last 4 bytes, records of 8 bytes from offset 8; default record in ROM
  0x0807e0ac = 0x0179 0x403f 0x0495 0x0022. The emulator's init always reformats it (so no cross-boot restore test is possible there).
* MK2 default OFF; palette, record bit and unpack code: see above. In the MK2 emulator the option has to be switched on through the Utility menu BEFORE creating
  cues (a poke at boot is overwritten by the boot code).

## Stage 1 ("Call all 8") investigation

**Gating question:** does the 700 deck store 8 hot-cue pad slots (GUI shows 3) or only ~3?
**Answer (static evidence): the 700 deck cue model is small/fixed, NOT 8.** Two candidate arrays exist (see below);
either way it would have to be grown to 8 for the MK2 design.
All 8 rekordbox cues live only in the per-track cue list (`ctx+0x1368`, array `+0x138c`), which
the colour stage already reads. "Call" copies track-list cues -> the small pad array.

Evidence (raw SH-4 disassembly, which cuts through the decompiler's FPSCR fdiv artifact noise that makes the
decompiled control flow unreadable):
- Slot accessor `FUN_08c16884(base, idx, type)` : `iVar11 = idx*0x68 + base`; hot-cue fields read at
  `iVar11 + 0x5ec .. +0x628`, memory-cue branch uses `idx*0x44 + base` at `+0x8c4/+0x8cc`. 10 callers,
  all in the 0x08c03xxx..0x08c0bxxx engine (branchy state machines, computed calls), none a clean
  `for i<N` loop — the slot index is set up per-action, not iterated to a visible bound.
- `FUN_08c103ba` (per-cue set/clear): computes `idx*0x68 + base` ONCE (no `add #0x68` stride-advance,
  no 0x68 loop) and writes element subfields `+0x470/+0x474/+0x478`, state `+0x47c` (vals 2,3),
  `+0x4a4`, `+0x480`. So it edits ONE slot by index — not an all-slots loop. Its only `dt` loops are
  r13=4 inner loops (unrelated, likely 4-byte field work).
- Two 0x68-stride per-cue arrays off the deck base: `+0x470` and `+0x5ec`. `0x5ec-0x470 = 0x17c`
  (= 3.6 * 0x68) => the first array holds ~3 elements before the next region begins. Matches the
  3 stock GUI pads. Memory-cue array (stride 0x44) at `+0x8c4`.
  The accessor's HOT array (param_3==0) is the `+0x5ec` one, and
  `+0x8c4 - 0x5ec = 0x2d8 = exactly 7 * 0x68` -> the `+0x5ec` hot array has room for up to 7 slots
  before the memory-cue array at `+0x8c4`. The `+0x470` array (3 elements, stride 0x68) is a SEPARATE,
  smaller table (likely the 3 GUI pad slots / pad->cue mapping). So the count is ambiguous between
  "3 pad slots (+0x470)" and "up to 7 hot cues (+0x5ec)". Offsets here are synthesized inline
  (mov #n; shll8; add #m), not pool constants, so value-scanning can't locate the twin accessor.

**Implication:** "call all 8" is NOT a loop-bound tweak. The 700 has nowhere to put cues
4-8 (only ~3 pad slots in the deck struct, only 3 pads in the GUI). Extending "call" to 8 requires an
8-slot deck pad model first (allocate 8 x 0x68 slots without colliding with the adjacent `+0x5ec` /
`+0x8c4` arrays, and update every accessor's base/bound). That is effectively the same foundation the
bank-switch (Stage 3) and GUI (Stage 5) need. So Stage 1 does not stand alone on stock hardware.

**Options:**
1. Fold "call all 8" into the 8-slot deck model: transplant/mirror the MK2's larger cue-slot handling
   (MK2 deck already has 8 hot slots + bank + call-all) as the foundation, then call-8 falls out.
   Biggest up-front RE, but it is the MK2-faithful path and unblocks Stages 3-5.
2. Build an internal 8-slot pad array + 8-iteration call loop, with NO GUI (cues 4-8 invisible,
   verifiable only by RAM inspection in the emulator). Smaller, but invasive deck-struct surgery whose
   result is not visible until the GUI stage, so limited standalone value.

## Stock 700 hot-cue PAD architecture

Deck cue struct base global: `0x0b6c4114` (24 xrefs). GUI hot-cue context: RAM `0x09d28c88` (passed as a
pointer constant to the GUI builders; "guiCtx" below).

GUI pad OBJECTS are `0x804` bytes each, in two parallel arrays off guiCtx:
- `FUN_08c03226(guiCtx, i)` = `*(guiCtx+0x20) + i*0x804`   (pad object A-set, 75 callers)
- `FUN_08c03236(guiCtx, i)` = `*(guiCtx+0x24) + i*0x804`   (pad object B-set, 50 callers)
- `FUN_08c02d90(guiCtx)`    = "current" pad = `*(guiCtx+0x14)*0x804 + *(guiCtx+0x1c)` (when `guiCtx+0xc != 0`)
These accessors have NO bound check -> the pad COUNT is set by (a) the pad-array allocation size and
(b) the loop bounds in callers.

Populate routine `FUN_08c183a6(guiCtx)` — hot-cue handler dispatched from the handler table at
`0x08c0783c` (table region ~0x08c077f0+; neighbours 0x08c03456/0x08c03ca4/0x08c1ccf4/0x08dff1d0):
- `while (i < 4)` loop copies from a RAM source table `0x0a8be3a0` (stride `0x18`, three (flag,value)
  pairs per entry) into the deck cue-slot field-groups (`base+0x450..` via piVar9 +0x68/iter, and
  `base+0x5ec..0x600` via +0x68/iter) AND the GUI pads (FUN_08c03226/36(guiCtx,i), pad fields +0x18,
  +0x14, +0x8). **STOCK BOUND = 4.** (GUI shows 3 pads; deck/populate works in 4s.)

Deck cue slot arrays (slot accessor `FUN_08c16884(base, i, type)`): stride `0x68`, parallel field
groups at `base+0x450` and `base+0x5ec..0x628`; MEMORY cues at `base+0x8c4` (stride `0x44`).
Capacity `+0x5ec..+0x8c4 = 0x2d8 = 7*0x68` (room for up to 7) but stock fills 4.

Other pad-field evidence: `PTR_DAT_08d8f640 + 0x1808/0x180c` and `puVar2+0x1808/0x180c`
= per-pad state fields (0x180c = 3*0x804).

### Knobs to reach 8 pads (MK2-style) — the Stage-1/foundation work
1. **Pad-object allocation**: grow the `0x804`-object arrays at `guiCtx+0x20` / `+0x24` from ~3-4 to 8
   (find the page-construction alloc that sizes them; search N*0x804 = 0x2010/0x4020).
2. **Loop bounds**: `FUN_08c183a6` `i<4` -> `i<8`; check the other pad loops across the ~75 FUN_08c03226
   call sites for 3/4 bounds.
3. **Deck cue slot arrays**: 8*0x68 = 0x340; `+0x5ec+0x340 = 0x92c` COLLIDES with the memory array at
   `+0x8c4` -> must relocate the hot (or memory) array to a cave / enlarge the deck struct. Biggest risk.
4. **Source table** `0x0a8be3a0`: 4*0x18 -> 8*0x18.
5. **Bank state + GUI**: show 4 of 8 (A-D / E-H), BANK button; GUI layout stage.

The MK2 (which already has 8 pads + banks) is the spec for the exact field semantics and the bank/
call/delete behaviour.

## Model: 4 pads + BANK, not 8 native slots

The populate loop (`FUN_08c183a6`, `while i<4`) writes the SAME cue value to
TWO parallel 0x68-stride arrays (`base+0x450` and `base+0x5f0`) — two mirrored 4-element copies
(display + engine), NOT an 8-element array. So the 700 deck is a **4-slot** model (GUI shows 3 of them).

The target design (the MK2) is **4 on-screen pads + a BANK button**
(A-D / E-H) that multiplex the track's 8 cues onto 4 pads — NOT 8 physical pads.

**=> The risky deck-struct relocation (knob 3 above) is NOT needed.** The engine already works in 4s.
Foundation plan:
1. **Bank-aware population**: the source table `0x0a8be3a0` (4 x 0x18) is filled from the track cue list by
   the perform/GUI builders (writers: FUN_08d97054, FUN_08d97370, FUN_08d962a4, FUN_08d95110,
   FUN_08d95b9c, FUN_08cf321c). Make that selection load cues `[bank*4 .. bank*4+3]` (1-based A-D/E-H)
   instead of the first few. `FUN_08c183a6` then loads them onto the 4 slots unchanged.
2. **Bank state (0/1)** + a BANK button that toggles it and re-populates.
3. **GUI**: show the 4th pad (stock shows 3; engine already does 4) + add BANK + DELETE/CALL buttons;
   pad letters A-D/E-H per bank.
4. **DELETE/CALL button**: short press => red delete mode (delete the pressed cue); long press => call
   (load/recall) — with banks, "call all 8" = populate is bank-aware so all 8 are reachable across the
   two banks.
5. **Empty-pad auto-record** (MK2): pressing an empty pad records the cue.

MK2 remains the behavioural spec (bank toggle semantics, delete/call button, auto-record).

## Milestone 1: firmware reads the 8 .EXT cues and rewrites the deck list
A per-frame hook (the mk_clearlist hook at 0x08db4b5e, cave 0x080fc000) does the runtime .EXT lookup and rewrites the deck hot-cue list from the parsed PCO2 — MK2-faithful (PCO2 present -> use it; else leave the stock .DAT list = fallback).
Runtime path (Bermuda, 8 cues): ctx=*(0x09826be4); desc=ctx+0x1368; if *(desc+0x04)==0x324f4350 ('PCO2'): array=*(desc+0x24) (fixed 0x38 stride); entry +0x0c=hot#<<16, +0x14=pos(ms). Deck list 0x0b6c4114 + i*0x40: +0x0c=(hot#<<16)|4, +0x10=pos. With a bank offset of 3 the list showed hot 5/4/3 at 0x17852/0x139d2/0x7e52 (matches PCP2).
- PCP2 array is ordered hot8..hot1 (descending). To show hot i on pad, index array[count-1-(i-1)] (reverse).
- Deck list +0x18 = position in **half-frames = floor(ms * 3 / 20)** (150/sec; 338ms->0x32, 16338->0x992, 32338->0x12f2). Pad seek / display need it; compute it from ms (mul 3, div 20).
- Rewriting every frame with a mismatched +0x18 glitches the pad display (B/C blank), so rewrite once after load (and on a BANK change) and set +0x18.

## Milestone 2: data layer (position + hot# + frame, robust order)
The deck list is rebuilt from the parsed PCO2 with:
- Robust ordering: iterate the array, place each cue on pad (hot# - 1 - NSKIP); the array's physical order (hot8..hot1) does not matter.
- Deck list entry: +0x0c=(hot#<<16)|4, +0x10=pos(ms), **+0x18=half-frames=(ms*3*1638)>>15** (shld; mul.l only gives low32, so the 1638/2^15 magic: exact for cues 1,2; -1 on cue 3 = 7ms). With NSKIP=0 this reproduces the stock list (0x32/0x992/0x12f1 ~ stock 0x32/0x992/0x12f2); NSKIP=3 shows hot 4/5/6 at the correct pos+frame. (The exact stock rule is in the section "ms -> half-frames = the stock rule".)
- MK2-faithful: only acts when ctx+0x1368 == 'PCO2' (else the stock .DAT list stands = fallback).
- The pads auto-load from the list ONCE at track load, so a later list rewrite is not reflected until a re-populate (CALL re-reads).

## Milestone 3: clean builder-source hook
The deck-list builder (FUN_08d8dc90) is hooked right before its source->list copy
(HOOK 0x08d8e05a, RESUME 0x08d8e064; re-creates the 5 replaced insns in the cave 0x080fc000)
and overwrites the SOURCE cue buffer (0x0ba2a52c, 0x38 stride: +0=hot#<<16|4, +4=pos(ms),
+8=0xffffffff, +0xc=half-frames) from the parsed PCO2, bank-indexed (NSKIP). The builder then
copies our cues into the deck list -> the display uses them naturally (no per-frame hack).
- NSKIP=0 (cues 1/2/3) = clean, full display.
- NSKIP>=~3 (all-deep cues, e.g. 4/5/6) breaks the LOAD (REMAIN/BPM/pads blank, no crash) as long as the injected cues keep their real hot numbers (cause below).
- sh4asm lacks dmulu.l/mulu.w; half-frames via mul.l magic (ms*3*1638)>>15 (shld), ~±1-6 hf.
- Source buffer +0x30/+0x34 are colour-idx / a colour-RGB ptr (NOT comment) -- writing the wrong
  ptr there blanks the display; left stock.
A track always LOADS at bank 0 (cue 1 at start -> normal load). The 8-cue benefit is BANK SWITCHING, which must be
**POST-LOAD** (re-populate pads from PCO2[bank*4..] + redraw, no re-load).

## Deep hot cues injected at load break the display
Disco 2000 (NO memory cues, 2 auto-loop hot cues) with the NSKIP=3 builder-hook also breaks (REMAIN/BPM blank, DETAIL waveform black) ->
memory cues are not the cause. The playhead stays at the START (not seeked to a deep cue) and long-pressing TIME/A.CUE does not recover
the display, so it is not an auto-cue stall either; the cause is the hot number (see "FIX FOUND" below).
Loop cues (from a Disco 2000 dump): deck list entry type = low byte of +0x0c (4=point, 5=loop); a loop
stores loop-end at +0x14 (point cues have 0xffffffff there). The PCO2->source hook must carry type +
loop-end through so auto-loop hot cues survive.

## The deck-list coupling obstacle — display layer
Post-load list-rewrite tests (hook 0x08db4b5e):
- **Once (cmp/eq) post-load: display stays CLEAN** (REMAIN/BPM/detail all fine) -> a one-shot rewrite
  does NOT break anything. BUT the list reverts to bank 0 by the next dump -> **the firmware REBUILDS
  the deck list periodically after load** (not only at load), overwriting a one-shot change.
- **Continuous (cmp/gt) post-load: list stays bank 1 but the display BREAKS** (REMAIN/BPM blank, detail
  black; markers stay at bank-0 positions) while the injected cues keep their real hot numbers.

### Architecture fork
A) Fix the deep-cue render break (a targeted disable) so simple deck-list-rewrite banking works (rewrite on the periodic rebuild via a builder hook).
B) Build INDEPENDENT 4-pad+BANK widgets that read the PCO2 array directly and seek directly, leaving the
   stock 3-cue deck list (and overview markers) untouched -> fully decoupled, but a bigger GUI build (new widgets, layout, pad-press seek).
The data layer (reading the 8 .EXT cues) is the same either way. Option A won (see "FIX FOUND").

## Break investigation — not auto-cue; deep coupling
- In the broken (deep-cue) state the PLAYHEAD is at the START (not seeked to a deep cue), yet the detail waveform is black + time blank.
  So the deep cues break the DISPLAY code directly, independent of play position.
- A per-cue display/count fn FUN_08d37c3a (incrementer FUN_08d4b0bc writes the secondary count
  0x0b6c41dc) runs 3x for shallow cues (count 1->2->3) but 0x for deep cues (count stays 0). Callers
  FUN_08d2fdd4 / FUN_08d30f8c iterate the cues; for the deep set they iterate 0.
- MK2 reference: it is a native 8-cue player, renders markers from the full cue set and handles deep cues
  fine; but its RAM structures are at DIFFERENT addresses (0x09826be4 etc. are garbage on MK2), so
  mapping its exact logic to transplant is expensive (a separate full investigation).
### Assessment
Overview markers of the stock stay 3 in a v1; the pads give all 8 via banking.

## *** FIX FOUND: renumber bank cues as hot 1/2/3 ***
ROOT CAUSE: the 700 GUI hard-rejects hot cues numbered > 3 (A/B/C design). Injecting hot 4/5/6 ->
the per-cue display routine FUN_08d37c3a runs 0x -> 0 cues -> detail waveform + time display break.
FIX: in the PCO2->source hook, write the DISPLAY hot# = (pad+1) = 1/2/3 (A/B/C), NOT the real hot#,
while keeping the real deep position + frame. With NSKIP=3: cues 4/5/6 shown as
A/B/C at their DEEP positions, display FULLY CLEAN (REMAIN/BPM/detail all fine, markers at the right
spots). So deep positions are totally OK — the ONLY issue was the hot-number filter. NOT auto-cue.
=> CLEAN ARCHITECTURE (works WITH the firmware):
- The builder hook rebuilds the deck list each time the firmware rebuilds it (periodic), from
  PCO2[bank*nPads + pad] renumbered to hot (pad+1). Persistent (re-applied every rebuild).
- bank = a runtime global; the BANK button increments it; the next periodic rebuild auto-refreshes the
  pads + markers. No manual refresh needed, no deck-struct surgery.

## *** CORE BANKING PROVEN END-TO-END ***
The builder-hook (0x08d8e05a) reads a runtime bank global
(0x080fffdc in the test build) each time FUN_08d8dc90 rebuilds the list (periodic -> auto-refresh), and rewrites the
source buffer from PCO2[bank*3 + pad], DISPLAY-renumbered to hot (pad+1)=1/2/3 with the real deep
position + computed half-frame. A runtime bank 0->1 switch: list follows -> **display fully clean**,
overview markers A/B/C at cues 4/5/6 deep positions, REMAIN/BPM/detail all fine. No break, no re-cue.
Test-build addresses: bank global 0x080fffdc; builder-hook cave 0x080fc000; bumper cave 0x080fc200; bumper
counter 0x080fffd8.
The BANK control increments the bank global mod nBanks (nBanks = ceil(cueCount/3), cueCount from the PCO2 descriptor +0x20); wrap 2->0.

## BANK BUTTON works + the widget-refresh gap
A touch wrapper (adapts the BEAT-JUMP mod's perform touch hook -- TOUCH_FN 0x08dd0128 via literal 0x08d5278c; regions tracked in 0x0c0e75bc, perform mode
*(0x0ba371d4)==7) intercepts a tap in the CALL region (y[232,295), x[520,617)), bumps the bank global
(0x080fffdc) mod 3 and sets a dirty flag (0x080fffd4). A per-frame hook (0x08db4b5e) sees dirty -> rewrites
the deck list (0x0b6c4114) from PCO2[bank] renumbered to hot1/2/3 -> clears dirty. A tap on the BANK button
switched the list bank 0 (cue1 @0x152) -> bank 1 (cue4 @0x139d2), display stayed CLEAN.
GAP: the deck LIST is not what the pad-press reads. Pressing pad A after the switch seeked to the START
(cue 1), i.e. the pad WIDGET (0x804 @ guiCtx+0x1c/+0x20/+0x24) still holds bank-0 cues. Widgets +
overview markers are populated ONCE at track load (builder FUN_08d8dc90 is load-only; it does NOT re-run
on bank change, view toggle, or after 25s). So banking needs to refresh the WIDGETS, not (only) the list.
Candidate triggers for the list->widgets re-populate: the stock CALL action
(it recalls cues onto pads) via its raw-key-buffer bit (buffer 0x0b6c7a28 per beatjump), or the pad
populate fn FUN_08c183a6(guiCtx=0x09d28c88). Then also the overview/detail markers (drawn with the
waveform). GUI infra from the beat-jump mod: GetNode 0x08db57b4, SetGroupIndex 0x08db5858,
SetImage 0x08db580a, perform refresh FUN_08dc217e, descriptor 0x08e3b4dc, "never add nodes - retarget".

## MK2 bank + widget-refresh investigation
MK2: pressing BANK (left, ~50,180) cleanly switches the 4 pads A/B/C/D -> E/F/G/H (coloured), display
intact, all 8 A-H markers stay on the overview. So the MK2 markers show all 8 always; only the PADS
bank. The MK2's refresh function is in the SHARED widget framework but at MK2 addresses (its globals
aren't where the 700's are) -> transplanting needs a full MK2 map (expensive).
700 widget-refresh facts:
- Pad PRESS does NOT write the pad widget (0x09d29148) -> it READS it to seek; the widget still holds
  the load-time (bank-0) cue after a list rewrite. So the list rewrite alone doesn't change what a pad
  seeks to.
- Pad A press updates a POINTER at 0x0b6c7a08 (0x0ba12718 -> 0x0ba127c4, +0xAC) -> the cue-trigger path is a
  record/ring, not a simple key bit (unlike beat-jump's 0x0b6c7a28 bits).
- Widgets are populated ONCE at load (framework-driven: fill FUN_08bffe3c <- per-pad FUN_08bfe8d2 <-
  table 0x08bfb068); no re-populate on bank change / view toggle / CALL.
Candidate paths for refreshing the pad widgets: (a) re-trigger the LOAD-time pad populate after the list rewrite
(the builder FUN_08d8dc90 is dispatched from table 0x080d01e8 -> find the message and re-post it, which rebuilds list+widgets),
(b) re-issue a track reload of the current track on bank change (full refresh, maybe a brief flash),
(c) update the widget cue fields directly (needs the widget's seek-position field; press reads it).

---

## PERFORM mode, dynamic display banking, and the seek-store gap

### CRITICAL: the hot-cue pads live in PERFORM mode
- After loading a track the XDJ-700 is on the **default play screen** (mode var `*(0x0ba371d4) == 1`).
  The 3 HOT CUE pads (A/B/C) + REC + CALL and the 6 BEAT LOOP pads are only shown/active in
  **PERFORM mode** (`*(0x0ba371d4) == 7`), entered by tapping the **PERFORM** button top-right (~712,38).
  Pad taps on the default screen do nothing.
- Perform-mode touch regions (table at **0x080d5d38**, 0x14-byte entries `{x0,y0,w,h,handler}`,
  dispatched by FUN_08dd0128 when `FUN_08db0df4(0x0b6c7b5c)==7`):
  - 0x17 x116-215 y232-295 = **pad A** -> FUN_08dd0ba4 sets `keybuf+0x56 |= 0x40`
  - 0x18 x231-330 = **pad B** -> `keybuf+0x56 |= 0x80`
  - 0x19 x345-444 = **pad C** -> `keybuf+0x57 |= 0x01`
  - 0x1a x460-538 = **REC**   -> `keybuf+0x56 |= 0x20`
  - 0x1b x538-616 = **CALL**  -> `keybuf+0x5b |= 0x01`
  (keybuf base 0x0b6c7a28; pad handlers only SET bits, a consumer does the action.)

### Thread table at 0x080d01b0 (0x1c-byte entries {entry_fn,prio,stack,buf,name,0,0})
- 0x08d8dc90 **Tot_CueWaveGetTASK** (builds cue DISPLAY + waveform; the builder hook is in it)
- 0x08d90978 **Tot_HotCueRecTASK** (record/call: FUN_08d90b6c cmd 0x404, FUN_08d912e2 cmd 0x406;
  per-slot staging buffers 0x0ba2c0b8/0f8/138 are EMPTY for ANLZ-loaded cues = record staging only)
- 0x08da8040 Tot_WaveWatcherTASK, 0x08d9cf8c Tot_SentinelTASK, +others

### CueWaveGetTASK is an event-flag task
- Waits on flag group `*0x0a8bcdc0` via recv fn 0x08e00ce8; dispatch on low nibble (bits0-3) and
  high nibble (bits4-7) of the received flags. Self-reschedules with bit **0x10000** (FUN_08cfa3fa).
- **Post a flag**: `setflags(handle=*(0x0a8bcdc0), bits)` via fn **0x08e009ac**.
- **Bit 0x10 = rebuild the cue DISPLAY.** Posting 0x10 re-runs the build; with the source
  hook active, it re-injects PCO2[bank] -> **overview markers + pad list + REMAIN refresh to
  the new bank dynamically**. Bit 0x10000 alone does nothing (continuation).

### WORKING dynamic display banking (RBIT=0x10)
- base = the builder hook (source hook @0x08d8e05a injecting PCO2[bank], renumbered hot 1/2/3)
- BANK button = touch wrapper hijacking the CALL region (gated on perform mode==7): bumps bank
  global 0x080fffdc mod 3, then posts setflags(*(0x0a8bcdc0),0x10). Deck list 0x0b6c4114 cue A pos
  flips 0x152(bank0) <-> 0x139d2(bank1); overview markers move. Display banking works.

### THE GAP: the hot-cue SEEK store is in the deck playback engine, not refreshed by CueWaveGet
- The deck list 0x0b6c4114 is a **write-only intermediate** (0 reads after the builder writes it);
  display + seek both read downstream copies. The pad-press SEEK target comes from a store the deck
  engine keeps, populated only by a **full track LOAD** (not by any CueWaveGet flag; 0x10/0x20/0x30 tried).
- Play-position proxy = **0x0b6c5130** (after a pad press it holds the seek target in ms).
- After a bit-0x10 rebuild to bank1: display=bank1 but pad A still seeks to 0x152 (bank0) -> stale store.
- A full reload fixes it: set bank=1, then re-issue load (browse 0x13 + load 0x11, no nav) ->
  whole pipeline re-runs with the source hook -> list cueA=0x139d2 AND pad A play-pos=0x13bc8 (=bank1
  cue A 1:20). So a reload refreshes BOTH display and the deck-engine seek store. Downside: a reload
  re-cues/stops the deck (disruptive mid-mix). A lighter in-place engine cue-update (the cmd the
  HotCueRec record path uses, 0x404/0x406) or a direct-seek-from-the-touch-hook are the alternatives.

### In-place seek fix path: engine cue update
- The pad SEEK uses the deck playback engine's own cue copy, synced from host array **0x0ba288b0**
  (stride 0x38; same data as 0x0ba28800, which bit 0x10 DOES refresh to the new bank).
- Engine cue-sync code = **FUN_08d80a6c cmd 0x13a9** (deck command processor): scans 0x0ba288b0
  (0x8d81504-0x8d815e0), memcpy each 0x38 entry, pushes to engine via cmds 0x132/0x133 to mailbox
  0x0ba133dc. It reads the GLOBAL array, not much from the message.
- Dispatched by deck task **FUN_08d79170**: receives messages from mailbox `*0x0a8bcd5c`
  (recv fn 0x08e0148c), command code at msg+8, calls FUN_08d80a6c(cmd, msg).
- cmd 0x404(record)/0x406 build 0xa8-byte cmds from slot buffer 0x0ba2c0b8 + CURRENT position
  (fn 0x08cfbebc) -> record captures current pos, NOT settable; so the record cmd is NOT a clean
  "set slot to position P". The LOAD-time cue-load (cmd 0x13a9, reads the array) IS the right primitive.
- Plan A: BANK button -> bump bank global -> post CueWaveGet flag 0x10 (refresh display+array)
  -> post a deck message with msg+8=0x13a9 to mailbox `*0x0a8bcd5c` (re-sync engine from array).
  Open: the send fn for that mailbox + the minimal 0x13a9 message fields; whether 0x13a9 is
  host-postable (vs engine-originated). Reload (browse 0x13 + load 0x11) is the fallback.
- Useful addrs: CueWaveGet flag group *0x0a8bcdc0, HotCueRec *0x0a8bcdc8, deck mbox *0x0a8bcd5c,
  setflags 0x08e009ac, play-pos proxy (ms) 0x0b6c5130, host cue array 0x0ba288b0 (also 0x0ba28800).

### Approach: capture & replay the jump cmd (chosen); the engine un-reduce (kept in mind)
- Hot-cue jump/record/delete is executed by a SEPARATE engine/DSP (no 0x401/0x404/0x406 dispatch exists
  in the main app binary). Main app only SENDS commands carrying cue data. MK2 is identical, just 8 slots.
- **A (chosen):** capture the exact jump message of a stock recorded cue in the emulator (instrument the engine
  command-send), then replay it with the bank's cue (PCO2[bank*4+pad]) on a deep-bank pad press.
  MK2-faithful (jump carries the cue, per-press), non-disruptive, incremental/testable.
- **B (later):** un-reduce the 700 to 8 slots like the MK2 — patch HotCueRecTASK init 3->8
  (buf 0x108->0x3f8, loop 3->8), extend the per-slot handlers (700 FUN_08d912e2/FUN_08d90b6c vs MK2
  FUN_094ed1ba 8-way / FUN_094eda3e), populate 8 slots at load, and map 4 pads + BANK -> slot index.
  MK2 slot array = 0x0da652bc (8 entries); 700 analog slot buffers 0x0ba2c0b8/0f8/138 (3, empty=staging).
  More invasive but removes any per-switch work. MK2 refs: HotCueRecTASK 0x094ece30, slot handler
  0x094ed1ba, deck cmd proc 0x094d8884, thread table name ptrs @0x080f1248+.

### Approach A: emulator architecture + the real hot-cue handler
- Engine = separate **C6x DSP** (TI C6747; xdj700.conf MODEL_DSP_IDLE=0xC004C8CC). The emulator's
  C6x is a generated idle stub; the deck **position is MODELLED time-based** by the nxs2 standin
  (standin_engine.c: first_audio + elapsed*pitch, + CUE-key parking). It does NOT emulate a hot-cue
  audio seek -> in the emulator only MAIN's DISPLAY (REMAIN/overview) reflects a hot-cue press, not a
  real audio jump. On real HW the same MAIN handler also commands the DSP, so display == correct target.
- Emulator instrumentation (qemu-src target/sh4/op_helper.c): **CDJ_FWTRACE=<pc>[,<pc>...]** prints
  `FWTRACE pc pr r0 r4 r5` per execution (stderr); **CDJ_FWDUMP=<pc>:<reg>:<off>:<len>[:i]** dumps mem
  at a PC; CDJ_FWLOG, CDJ_PPOKE. Keyboard (monitor sendkey): Space=play/pause, C=cue, Enter=load.
  MWATCH MISSES the hot-cue writes (cached-alias stores) -> use FWTRACE/FWDUMP, not MWATCH, for this path.
  FWTRACE only fires on branch targets (max 32 PCs).
- **Real hot-cue press handler = FUN_08dc7f30** (perform input processor, 2912B). Per-frame it calls
  FUN_08dcf984(evt=0x0c0e6d78, prev=0x0c0e6c90) which maps keybuf (0x0b6c7a28) bits to press events,
  then consumes them (reads 0x0c0e6c90 @0x08dc8530) and acts. A pad press does
  NOT call FUN_08d912e2/FUN_08d90b6c/FUN_08d80a6c (those cmd 0x404/0x406 builders are dead for CALL;
  slot buffers 0x0ba2c0b8 stay empty). So the jump/seek + cue-read is inside FUN_08dc7f30's event path.

### Approach A: the stale press-store
- The press-store is a load-set, bank-dependent copy that bit-0x10 does NOT refresh:
  at a fixed bank at load it is set (pad A seeks 0x139d2), but after a bit-0x10
  rebuild to bank1 the press still uses bank0 (pad C -> 0x8048 = bank0 cueC 0x7e52 quantized).
- Ruled out (all refresh to bank1 on bit-0x10, so not the stale store):
  deck list 0x0b6c4114; host array 0x0ba28800; source 0x0ba2a52c; ANLZ-parse copies
  0x0cd99464/0x0cd99680/0x0cd9a384 (all -> 0x139d2 after rebuild). EMPTY (not it): slot buffers
  0x0ba2c0b8; memory-cue store deck_ctx+0x3a8 (ctx base 0x0ba201b0, stride 0x6c0, from FUN_08d906b0).
  No hot-cue positions in deck_ctx 0x0ba201b0..+0x6c0.
- Press handler path: keybuf 0x0b6c7a28 -> FUN_08dcf984 (event builder @0x08dcf984, per-frame) ->
  caller @0x08dc8b8a dispatches to screen handlers (0x08dca530 GUI-refresh / 0x08dca6c8 mem-cue).
  Neither is the hot-cue seek; FUN_08d912e2/FUN_08d90b6c/FUN_08d80a6c are NOT on the CALL path.
- Play-pos proxy 0x0b6c5130 holds the seek target (ms, quantized) after a press.

### Approach A: the full hot-cue seek path and the stale store
- FWTRACE/FWDUMP work only through the emulator driver's TRACE= variable (setting CDJ_FWTRACE directly is overridden to empty).
- Full CALL path (verified with FWTRACE/FWDUMP, press-conditional hit counts):
  pad press -> FUN_08dc7f30 block @0x08dc89ea (fires on press) builds an action struct ->
  deck mailbox -> deck task FUN_08d79170 -> **deck-command executor FUN_08d2fdd4**. The hot-cue
  jump arrives as a command with sub-code **0x02** at msg+0x24 and **cue# at msg+0x28** (pad C -> 3).
  FUN_08d2fdd4's cmd-0x02 branch is at **0x08d30ad4**; the cue-store index math is at 0x08d30a44-0x08d30a66
  (base **0x0b6c3d58**, stride 0x2c, index from *(0x0b6c41dc); the entry is a pointer/indirect).
- **The stale store:** diffing a bank1 full load against a bit-0x10 rebuild, the only bank-dependent field that
  stays bank0 is **0x0b6c3c24 = cueC pos** (bank1 full-load 0x2b0d3, rebuild stale 0x7e52) and its
  half-frames 0x0b6c3c2c. Entry base 0x0b6c3c20 = {hot#|type, pos, loopend, hf}. This is the hot-3 entry
  the pad-C seek read. It is set at load, NOT refreshed by bit-0x10 (why the press stays bank0).
  The hot-1/hot-2 per-pad entries were not located in 0x0b6c2000..0x0b6c4000 (the seek may read the indirect store at 0x0b6c3d58,
  or A/B read the deck list while C uses this cache).

---

## Overview markers for A..H, record / DELETE / CALL the MK2 way

### Overview markers (8 letters, hc4.s `ov_wrapper` / `ov_markers`)

(This layer is built only in the standalone 8 hot cues build. The Combined build uses
`HC4_OVERVIEW=0`: no `ov_*` code, no marker images / MKTAB / OVSCR, the drawer entry stock; its MK2 markers stage
draws the boxes. See README, 'image lookup'.)
- Stock drawer FUN_08dbab58 (6 displaced pushes, resume 0x08dbab64) draws from the 101-entry marker table 0x0ba6ca8c
  (0x10/entry: flags u16 +0, x +4): flag bits 0x20/0x40/0x80 = bottom A/B/C triangle 482 at (x+4, 4), 0x100/0x200/0x400 = top
  triangle 466 at (x+4, 0x33); the letters are collected and placed by FUN_08dbca8a (same blit helper FUN_08db5c84, 5th arg
  0xffe7ffff): letter x = x+7 then drawn at +8, letters pushed 9 px apart in x order, and when the rightmost letter would pass
  0x1ed the touching chain is stacked LEFT of its last marker (x-13, x-22, ...), growing the chain while it collides. Letter y:
  0 (bottom), 0x33 (top). A final pass draws the cue point / memory markers (flags 2 / 4: image 489 at (x, 0), 468 at (x+4, 0x33))
  AFTER the letters.
- Ours: strip the hot-cue flag bits (mask 0xf81f) from the table before the stock body runs, run the stock body, then draw all
  present letters (VAR_MASK/MSTAB) with the same rule (verify_ov.py checks 300 random cue sets against a Python reference) and
  redo the final cue-point pass on top. Images: per letter 8x9 letter (A-C copied from 469/477/479, D-H hand drawn), copies of
  482/466; recoloured in place (COLTAB = cue colour when HOT CUE COLOR is ON, else stock green 0x0700) through the P2 mirror +
  ocbi/synco (the 2DG engine reads RAM). Pixel-exact vs stock for A/B/C.
- Pitfalls: `mov.w` sign-extends the 0xf81f key (use extu.w); MKTAB entry is 20 bytes; a PC-relative `mov.w` in a jsr delay slot
  fetches the neighbouring pool word (never put PC-relative loads in delay slots); 32-bit `ms*4914` overflows past 874 s (use
  dmulu.l, also in the load stub).

### Record on an empty pad (MK2 behaviour) — stock machinery, letter rewritten at the DB send
- Stock REC+pad chain: panel handler -> **FUN_08d39940(hot)** (GUI side: sets the current hot index *0x0b6c41dc via
  FUN_08d4b0bc, then FUN_08d2f402(hot) = engine block cmd 0x12 (+0x34 = hot) when paused, FUN_08d2f9de (cmd 0x13) when playing;
  returns silently while the engine-busy byte 0x0b310424 is 0xff) -> MidManager captures the (quantized) position into the
  per-hot struct 0x09d2478c + hot*0x68 (+0x38 hf) and forwards sub-cmd 0x12 to the press SM -> FUN_08d37a64(*0x0b6c41dc) ->
  FUN_08d319bc(hot, loop, delete) posts deck cmd **0x7d6** (0xa8 msg via FUN_08d31618 to mbx 0x2d; entry at +0x70 =
  {hot<<16|type 4, ms, loopend, hf}) -> deck processor FUN_08d80a6c: hot 1..3 only (else error 0x141), updates its slot records,
  registers the DSP slot (0x16/0x17 via FUN_08d37c3a), copies the entry into the HotCueRec staging 0x0ba2c0b8+slot*0x40 and sets
  flag 1<<slot on 0x0a8bcdc8 -> Tot_HotCueRecTASK FUN_08d90b6c(slot) builds cmd **0x404** (0x405 when entry bit 3) with
  +0x24/+0x28 = track key (0x0b6c41e4 words 0/1), +0x70 entry, sends it to mailbox 0x32 (DB task FUN_08b7a984 ->
  FUN_08b79c5c "DbUpdateUsbSdCue_Ext": writes the PCP2 record, hot number taken from the entry) and waits for the 0x13a9 reply on
  mailbox 0x25, then refreshes the display. 12 stock records in a row: no pool leak.
- Ours (`rec_cue`, `rec_pump`, `rec_send`): empty pad -> LRU victim slot s (SLOTCUE[s] = letter) -> wait for the engine-busy
  byte -> FUN_08d39940(s+1). The record task's send-thunk literal 0x08d90ef0 points at `rec_send`, which rewrites the entry's hot
  number to letter+1 (E..H = 5..8; the DB accepts them) and stores the recorded ms into MSTAB / sets the
  present+loaded bits. The deck-side 3-slot bookkeeping only ever sees slots 1..3.
- Recorded positions are beat-aligned with QUANTIZE on (engine capture), e.g. 7341 ms = beat 14 of the test track.

### DELETE mode (MK2 workflow: short press = DELETE mode, pad press deletes, mode stays, long press leaves it)
- MK2 traced in the emulator (model xdj1000mk2, DELETE/CALL at (52,104), pads at y 184 x 174/302/430/558): the delete is pure
  SH4: GUI -> its 0x7d7 poster FUN_0947cb4a(hot) (deck cmd task mbx 0x30) -> deck SM -> HotCueRec analog FUN_094ed1ba -> DB
  (mbx 0x35) -> file layer; no engine command; the MK2's deck state word (0x0da435cc) never becomes 0x17 (the 0x17 compares in the
  MK2 are GUI mode words 0x0da71494/0x0da71518, 0x16 -> 0x17 in delete mode).
- The 700 has the same path: **deck cmd 0x7d7** (poster FUN_08d3173e(hot), used by stock for memory-cue delete with hot 0) ->
  FUN_08d80a6c 0x7d7 branch: hot != 0 -> FUN_08d93fc6 drops deck cue-list entry 10+hot (bound hot <= 3), state 7/8, forwards
  the block as **cmd 0x407** (0x409 when entry bit 3) to the DB via thunk literal 0x08d81adc; reply 0x13ac.
- Ours (`del_cue`, `del_send`): post the 0x7d7 message ourselves (FUN_08d31618(DELBUF): +8 0x7d7, +0x24/+0x28 track key,
  +0x70 {slot<<16|4, MSTAB ms, 0, hf}) with slot = the DSP slot holding the letter (else any), SLOTCUE[slot] = none, clear the
  present/loaded bits at once; `del_send` (literal 0x08d81adc) rewrites the hot number to letter+1 before the DB send. Delete E (hot 5)
  -> after reload E is gone; record E -> after reload E is back at the new position. The forced deck state 0x17 (a poke) is NOT a usable delete
  switch on the 700: FUN_08d36a82 rewrites the status word (4) every frame.
- The stock 700 GUI cannot delete hot cues at all (REC/CALL long presses only toggle REC mode).

### CALL mode and auto-load
- The stock 700 has no HOT CUE AUTO LOAD Utility item (16 rows: PLAY MODE .. VERSION No.); it follows the track's rekordbox auto-load flag
  (the test track auto-loads). Detection: load-time registrations carry the 0x02000000 bit in the 0x16 block -> `eng_hook` sets
  VAR_AUTOLD; the perform refresh after a load decides at once (or within 20 refreshes): auto -> VAR_LOADED = present mask, else
  VAR_LOADED = 0 and the DSP slot cache is emptied (stock registered nothing). (The current decision rule is in the section "HOT CUE AUTO LOAD the MK2 way".)
- Pads show only LOADED cues; markers show all PRESENT cues. A long press of DELETE-CALL with stored-but-unloaded cues -> CALL mode:
  those pads blink (the MK2's 300 / 301 ms, see "the pads look like the XDJ-1000MK2's"); pressing one loads it (and jumps like a normal press);
  a short press leaves CALL mode. Pressing an unloaded pad outside CALL mode records (overwrites the stored cue), as on the MK2.
  Without auto-load this was simulated with a poke at `ui_ldset`.
- Known cosmetic: after a long press the touch region word 0x0c0e75bc keeps 0x35 for a moment (button looks pressed) until stock
  resets it.

### Utility row HOT CUE AUTO LOAD
- MK2 row: label HOT CUE AUTO LOAD, values OFF / rekordbox SETTING / ON (ROM values array 0x095f2fbc), display fn 0x095515d6 maps the
  stored word to the row index (0->0, 1->2, 2->1), commit fn 0x09552654 the other way; it sits directly above HOT CUE COLOR.
- 700 (stage 1, `build_hotcue.py`): second cloned SLIP-FLASHING row inserted above HOT CUE COLOR, getter `al_get` / setter `al_set` on
  ST+0x30 (stored 0 = rekordbox SETTING, 1 = ON, 2 = OFF; 0 is the default so a record written by stock firmware reads as rekordbox
  SETTING). Persisted in bits 0..1 of settings-record byte 7 (the stock default record is 0179 403f 0495 0022: byte 6 bit 5 is in use,
  byte 7 is 0 and never read by the stock unpacker FUN_08d6a230; the stock packer leaves it alone and the record compare covers it, so a
  change is flashed by the stock path). `syms.json` exports AUTOLD = ST+0x30; verify_hotcue.py covers pack/unpack of both bits.
- Stage 2 decision (ui_wrapper, after a load): option ON -> every present cue loaded, OFF -> none loaded (pads empty, CALL mode loads
  them), rekordbox SETTING -> the track's own flag (load-time registrations seen).
- In the Tweaks build (stage 1 alone) the row is stored but has no effect: the stock 700 always auto-loads its 3 pads.

### DSP pre-roll: where the numbers live
- Stream start: the SH4 MidManager (FUN_08c11d52) clamps `frames before the cue` to 0x96 = 150 (two `mov #-0x6a` sites 0x08c12480 /
  0x08c13206 = the PREROLL knob) and starts the stream 151 frames before the cue.
- DSP: the pre-read request per slot (stream table 0x1182e340 + 22*slot: +6 decoded so far, +8 remaining, written by the L2 ISR at
  0x11804a24/0x11804a2a per frame; initialised at 0xc003a340 from b10) is 201 frames far from the start / 40 near it, and the slot is
  reported ready once 150 frames are decoded: the four `mvk 150` sites 0xc00349ec, 0xc0034ac8, 0xc0034ba4, 0xc00371cc (and `mvk 200`
  at 0xc0032d2c) are COMPACT 16-bit instructions (halfwords d592/d613/d692 inside compact fetch packets), not the 32-bit MVK, so a patch must rewrite the 8-bit immediate of the right halfword. The DSP program is the app image at +0xe770 (byte-identical to
  DDR 0xc0000000 for 0x5f000 bytes), so a DSP patch ships inside the UPD.
- Keeping the pre-roll size = keeping the delay: the ready point IS "decoded up to the cue". Shortening needs both the SH4 clamp and the
  DSP 150s (and costs reverse-play buffer); the alternative that keeps the full pre-roll is 8 real DSP slots (pre-roll at load).

## 3-pad banks (A-C / D-F / G-H) and why a background preload is impossible on this engine
Design: 3 pads per bank so each bank fits the 3 DSP hot-cue slots; buffer the visible bank on load / BANK with the
pads greyed meanwhile; stock pad size and connector lines; BANK shows "1 2 3" (current bold). It was built and tried
next to the 2x4 variant (`hc4`), then dropped for the reason below.
* Layout: renders at the stock places; BANK -> preload_pump registers the bank's cues one
  per engine reply (eng_register = the 0x16/0x17 pair, VAR_MYREG / reg_ack_wrapper as in hc4); pads faded ~1.5 s, then
  lit; presses then jump instantly through the stock pad press with the pressed highlight.
* Highlight problem of the 2x4 build (A-C never light, D does): the stock perform refresh FUN_08dc217e reads the
  3 pad-group states from 0x0c0e6c44 through ONE literal (0x08dc255c, load at 0x08dc23e4); that array is written by the
  stock state copier (pc 0x08e1c354 from 0x08dc8ba6) and any refresh outside our ui_wrapper paints the stock state over
  ours. hc3 repoints the literal to OURSTATE.
* **Every registration moves playback to the registered cue.** Position word 0x0b6c5130 (a stack local of the MidManager
  beat tracker FUN_08be9054 = current beat time; the beat grid at ctx+0x354.. holds {bpm<<16|beat, ms}) jumps
  pos -> D -> E -> F during one BANK preload and keeps playing from F; with the 0x02000000 loading bit the same, and the
  deck parks. The deck posts no locate in between (engine-poster log: only our 0x16/0x17 pairs). Cause: the MidManager
  set-cue handler FUN_08c11d52 re-starts the stream 151 frames before the cue (clamp 0x96, the PREROLL sites) so the DSP
  can capture the slot's pre-roll from the playing stream; stock only does that while parked (load, then cmd 2 + cmd 1 to
  the CUE point) or at the current position (REC). TxDspDEC (FUN_08c209c4) has ONE compressed input (two ping-pong halves
  of one buffer); 0x11838140 = base 0x11837ba0 + 0x5a0 is an error-status word written only on failure, not a second
  doorbell; doorbell A 0x11838100 is rung once per registration and per press. => no background preload while playing.
* The other developer's bundle (XDJ700 MOD STUDIO, tools/hotcue8) pages A-C / D-F / G-H by rewriting only the deck list
  0x0b6c4118 (no engine registration; tested only on their HLE DSP, never on hardware) - on the real engine the pads then
  keep the old DSP positions.
Options on record: preload only while cued (+ locate back to the CUE point), register
on first press, or all 8 registered at load via the 4->9 slot work (DSP mod project).

## A-C highlight fix in the 2x4 build
* hc3's fix is in `hc4.s` / `build_hc4.py`: the refresh's pad-state literal
  0x08dc255c (the only word in the app holding 0x0c0e6c44; loaded once, at 0x08dc23e4) points at OURSTATE (3 x u32 at
  the end of the appended tables). ui_wrapper writes each A-C state there before its SetGroupIndex; without an .EXT cue
  list it copies the stock array (the stock state copier still writes 0x0c0e6c44), so stock behaviour is unchanged there.
  Pad D (SetImage on node 205) is not affected.
* `src/verify_padstate.py` (every bank x touch region x random present / loaded masks, pad D image,
  the no-.EXT pass-through) is in make.sh.

## DELETE: deleted A-C come back and stick; D-H deletes never reach the stick
Symptom: with a track of more than 3 hot cues, delete them one by one; all of a sudden the first 3 come back and stick, they can't
be deleted. (Combined full, Bermuda with 8 cues, writable copy of the stick; delete A B C D,
BANK, E F G H.) Two separate faults:
1. **The comeback.** After the last delete the present mask VAR_MASK is 0, and a mask of 0 was also how ui_wrapper (pads
   A-C) and the Tweaks MK2 markers (`build_markers.py`, detail + overview, Combined stage 14) recognised "no .EXT cue list":
   they fell back to the stock pad states / stock A-C marker flags. Those still hold the deck's own 3-slot view of the
   track (A-C as loaded), so pads 1-3 lit again and A / B / C boxes came back. A DELETE press acts only on our loaded
   cues, so they could not be deleted. Fix: the load stub sets **VAR_HAVEEXT** (CAVE+0x1f20) when the track has an .EXT
   hot cue list; the stock fallback tests that flag, not the mask.
2. **Deletes that never reach the stick.** Hot cue edits ARE written to the stick at once: the deck processor forwards
   the 0x7d7 delete as cmd 0x407 to the DB task, which rewrites the track's `ANLZ0000.DAT` (PCOB) and `ANLZ0000.EXT`
   (PCOB + PCO2) and touches `export.pdb` / `exportExt.pdb`. But FUN_08d80a6c forwards only when FUN_08d93fc6(deck, entry, 1)
   returns 1 = "the deck held a record of the entry's slot" (slot records ctx+0x3a8 + (10+hot)*0x38, hot 1..3 only; it drops
   the record). We post the DSP slot holding the letter, or for a letter in no slot the LRU victim's. Once A-C were deleted
   their records were gone, so D-H were dropped silently (del_send ran 3 times for 8 deletes; the stick kept D-H). And a
   letter in no slot dropped the record of whatever cue sat in the LRU slot, so that cue's later delete was dropped too. Fix:
   literal 0x08d817e8 (FUN_08d93fc6, loaded only at 0x08d816b0 in the 0x7d7 branch) -> **del_chk**: runs it, and returns
   1 while one of our deletes is in flight (VAR_DELLET set); a letter in no DSP slot is posted as hot 4, past the 3 slot
   records (del_send still rewrites the hot number to the letter before the DB send).
3. **A track without A, B or C never finished loading** (title shown, no detail waveform / time / BPM; stock firmware loads
   it). The load stub cleared the three stock cue source entries (0x0ba2a52c, 3 x 0x38) to zero and filled only the letters
   present; stock marks an empty entry with +0 = 0xffffffff, an all-zero entry reads as a cue "hot 0, type 0". Affects every
   track with an .EXT list lacking one of A-C (not only deleted ones; rekordbox writes the empty PCO2 tag too). Fix: the
   stub sets +0 of the three entries to 0xffffffff after clearing them.
* Checks: delete A..D, BANK, E..H -> del_send 8 times, pads / markers stay empty, stick: .DAT PCOB 0, .EXT PCOB 0 / PCO2 0;
  delete E (no DSP slot) then A, record A and E again -> both deletes and both records on the stick, reload shows all 8;
  the all-deleted track loads and plays (empty pads, no markers).
* `src/verify_delete.py` (literal, del_chk with/without our delete, del_cue for every letter with cached / uncached
  slots, del_send one-shot) and cases in `verify_padstate.py` (mask 0 with an .EXT list: pads empty, not stock) and
  the Tweaks `verify_markers.py` (no boxes, stock A-C flags ignored) are in the make files.

## HOT CUE AUTO LOAD the MK2 way
The pads' "loaded" decision comes from the track's auto-load flag and the option, as on the MK2 (a track with only D-H
shows its pads loaded when flagged auto-load).
* MK2: option word 0x0c7a48cc (getter 0x0943e6f6, setter 0x0943e6e6; stored 0 OFF / 1 ON / 2 rekordbox SETTING). Its
  track-info loaders (0x092ab..0x092b5, 8 sites) do `opt = get(); if opt == 0 info.autoload = 0; else if opt == 1
  info.autoload = 1` (bytes +0x8a / +0x228 of their records); rekordbox SETTING keeps the export.pdb value. The deck then
  just follows that byte.
* 700: the track's flag is export.pdb `autoload_hotcues` ("ON"); the deck's load handler stores it (load message +0x54)
  as a byte into its track descriptor 0x0b6c41e4 + 0x3c at 0x08d31db0 (found with a memory watch on the copy 0x0b6c4260,
  which FUN_08d3a0ec makes right after); stock registers / lights A-C at load only when it is set (a stick copy
  with Bermuda's string emptied -> stock pads unlit). Every track source goes through this handler.
* Stage 1 (`build_hotcue.py`, both copies): hook `w_autold` at 0x08d31daa applies the option there (ON 1, OFF 0,
  rekordbox SETTING the track's) -> the stock deck itself follows it, also in builds without stage 2.
* Stage 2 (`hc4.s` ui_wrapper): loaded = present when that descriptor byte is set, else none (CALL); decided in the
  load refresh (the handler runs before the cue list builder: order w_autold, stub). VAR_AUTOLD is not read.
* Cases: only D-H + flag ON -> D and E-H lit; flag OFF + rekordbox SETTING -> none; flag
  OFF + option ON -> A-D lit; flag ON + option OFF -> none. Verifiers: `verify_hotcue.py` (6 option x flag cases),
  `verify_padstate.py` (load decision from the byte, slot cache).

## Reload = MK2
Symptom in route B and this build alike: set A and B while playing a folder track, reload it, press B / A -> no jump; each
first press recorded a new cue at the current position. Reference, the stock XDJ-1000MK2 emulator with its default HOT CUE
AUTO LOAD = rekordbox SETTING (word 0x0c7a48cc = 2): the same folder track shows "A.HOT CUE" from its first load, the
reload lights A / B and every press jumps.
* **Folder tracks auto-load (MK2 rule), stage 1 `w_autold` (both copies of `build_hotcue.py`, Tweaks too):** the deck's
  track descriptor +0 holds the track type in byte +2 (0x00010300 rekordbox, 0x00020300 plain file), written by
  the load handler before the flag. The 700 stores 0 for a plain file (no export.pdb flag) -> stock never
  loaded its cues. With rekordbox SETTING a type other than 1 auto-loads, as on the MK2; ON / OFF unchanged.
  `verify_hotcue.py`: 3 options x 2 flags x 4 descriptor types.
* **The 8-cue model owns the pads for every track (`stub`):** VAR_HAVEEXT is 1 at every load. A track
  without an .EXT PCO2 list at load (every folder track before its first REC) would fall back to the stock 3-slot pad states
  for A-C, which REC / DELETE / BANK leave stale: phantom lit pads (E, F, G after BANK, C after REC E) and a deleted A
  that stays lit. A .DAT PCOB list (a track without .EXT) fills VAR_MASK / MSTAB too (stock fills its own three
  source slots from it); no list = an empty model. `verify_delete.py`: no list, 30 PCOB, 40 PCO2 cases.
* Route B (the folder session REC A, REC B, jumps, DELETE A, REC A, BANK, REC E / H, jumps, pause + B, reload,
  E / H, REC C / D / G and jumps): every pad row as on the MK2, every jump lands; engine commands and stick writes equal
  to the stock MK2's (route B docs/MK2_TRANSPLANT.md section 7).
* **Known limitation in THIS build (stock DSP):** after a same-track reload a cue that is in none of the 3 DSP slots is registered
  (0x16 / 0x17) but the press that should follow never reaches the engine (folder session: E, H, A after the reload; the
  deck then sends a stray cmd 2 + cmd 1 after H's registration). Cues already in a DSP slot jump. Without a reload the
  register-then-press path works (Bermuda: D, E, H, F, G ... all jump). Folder tracks reach this path since they
  auto-load; rekordbox tracks with auto-load do too. Route B does not use this path.

## The pads without a track (XDJ-1000MK2 behaviour)
The stock pad states for A-C ignore a press without a track (A-C / E-G would show no pressed state, D / H would), so the model
must own the pads before the first load too. Stock MK2 reference (emulator, no track): hot cue, BEAT LOOP and BEAT JUMP pads look
normal and show their pressed state while held; nothing else happens (no disabled art). The mod does the same (hc4.s):
* ui_wrapper: player state 0x0b6c4264 == 0 -> every pad empty (state 0) / pressed (2), A-C from our state too.
* touch_wrapper (tw_hit): no track -> the region is taken (pressed look) and nothing else (no rec_cue: a D press would
  set VAR_RECLET / VAR_RECPEND, which the next real record's send would rewrite to D).
* loop_fix: the stock touch table 0x080d5d38 (20-byte {x, y, w, h, handler}; the region word 0x0c0e75bc indexes it,
  0x1e = none, 0x1d = dead) has the BEAT LOOP row as one region 0x16 (116,154,500,53), its handler 0x08dd08f2 keeps the
  pad (0..5) in 0x0c0e75c0. The refresh draws the six loop groups from the GUI copy 0x0c0e6c2c (states 0 normal, 1 the
  greyed no-track look, 2 orange; +4 in its second mode, 0x0c0e6c04). The GUI copy is a 0x180-byte movmem 0x0c0e6c90 ->
  0x0c0e6af4 at 0x08dc8ba6, then the unlock 0x08cfc186 from the one-user pool word 0x08dc8d9c, which points at
  loop_fix: no track -> state 1 becomes 0, or 2 for the held pad; then the unlock.

## The pads look like the XDJ-1000MK2's (loop pads)
Reference: the stock MK2 emulator (hot-loop and all-loops sticks) and the MK2 code / images (node dump, state table, disassembly).
* **How the MK2 draws a pad.** Each pad is a 26-kid group on the PERFORM panel (root record [3], groups 231/260/289/318);
  its refresh FUN_0953139c picks one of 9 images per letter (plain / loop / blue outline, each dark / light / faded). None
  of them has a coloured bar: a separate fill node (204/233/262/291), 112x6 at pad cols 3..114, rows 3..8, in front of
  the image and always shown, covers the art's bevelled slot; every refresh writes its colour (3 bytes per pad).
* **Colours.** Empty pad: navy (17,30,48) = 0x10e6 (ROM colour table 0x080f9a9c entry [2]). A hot cue / hot loop: its
  stored colour; none stored: cue green (0,255,0) = 0x07e0, loop orange (255,140,0) = 0xfc60 (entries [3] / [4]).
  HOT CUE COLOR on / off and DELETE mode change nothing on the pads. A hot loop RECORDED while a loop plays shows orange
  under both HOT CUE COLOR settings (MK2 REC FUN_09485260 stores no palette colour for a loop); a recorded plain cue
  green (OFF) or its palette colour (ON).
* **Loop pad.** The MK2's loop art (letter + white loop arrow, centred together) with the bar, pixel-identical idle,
  looping, after RELOOP/EXIT and paused in the loop. Held: the loop-light art (A 629 .. D 698, E 709 .. H 736), the same
  bar colour, the arrow kept. A held plain cue: the light art, the same bar.
* **Implementation (build_hc4.py / hc4.s).** No new images, nodes or tables; every image id stays (later stages unchanged):
  * `PAD_BASE` = (dark, light, loop dark, loop light); the faded art (state 5, never shown) is dropped.
  * `fill_bar` paints the MK2 fill into every pad image: rows 3..8 (`FILL_ROWS`), crop cols 3..74 (`FILL_COLS` = the MK2
    fill's cols 3..114 through KEEP). States: 0 empty dark + NAVY, 1 hot loop = loop dark + LOOP, 2 empty held light +
    NAVY, 3 hot cue dark + CUE, 4 hot cue held light + CUE, 5 hot loop held = loop light + LOOP.
  * The lookup's `BAR_POST` repaints the bar of states 1, 3, 4, 5 (`HZ_BARL`) in COLTAB (6 rows x 72 cols from
    (3 * 80 + 3) * 2; its numbers come from FILL_ROWS / FILL_COLS); COLTAB 0 = none stored: the built-in default.
  * Compression: A's states 1 / 3 are deltas on A empty, 4 / 5 on A empty held.
  * `ui_wrapper`: a lit pad with its loop bit shows 1, held 5; a cue 3 / held 4. The stock-state fallback (before
    the first deck list after boot, VAR_HAVEEXT 0) clamps a stock state >= 5 (unsigned) to 0: our kid 5 is the held loop,
    and the stock 700's pad groups have 18 kids (164 <- 146..163, 184 <- 166..183, 204 <- 186..203), of which hc4
    re-targets 0..5; kids 6..17 still hold the stock 104-px A/B/C art at the stock x.
* **Not seen on screen:** the MK2's faded (4/8/12/16) and blue-outline (10..13) states. (Tweaks stage 1
  `rc_hook` stores no colour for a recorded hot loop, whatever HOT CUE COLOR says: orange, the MK2's.)
* **CALL mode blink = the MK2's.** The MK2 blinks a stored, not yet called pad between
  its colour and black (0,0,0), keeping its art and a hot loop's arrow. `ui_wrapper` keeps such a pad lit (3 / 1, held 4 / 5)
  in CALL mode and sets `VAR_BLKMASK` (DELBUF + 0xb4) = stored & not loaded in the off phase, else 0. The phase is the MK2's
  exactly: its CALL blink FUN_0947e15c shows the colour while the 1 ms counter 0x0d1fa7a4 (0..600, TMU1 interrupt ->
  FUN_09498610) is below 300, black from 300 (300 / 301 ms); the 700 has the same timer, handler and counter at 0x0b31048c
  (FUN_08d4ca34, gate byte 0x0b6c41d9 open from boot), which its own pad blinks FUN_08d32762 test the same way - ui_wrapper
  reads it. A change sets LAST = -1. The MK2's bank button does not blink in CALL mode on screen. The
  lookup's BAR_POST paints a VAR_BLKMASK letter's bar 0x0000 on its lit images (states 1 / 3 / 4 / 5),
  whatever COLTAB says, before the cache write-back. Tests: verify_padstate (CALL on / off x 6 counter values 0 / 1 / 299 / 300 / 301 / 600 x
  mask / loaded / loop bits / regions, BLKMASK and LAST, no track); verify_unpack: the lit pads of 3 masks x COLTAB set /
  none = the MK2 art with a black bar, the rest as before, and the write-back after every painted bar.
* **HOT CUE DELETE / CALL button = the MK2's.** The MK2's button (PERFORM node 25, x 14 y 74, under HOT CUE / BEAT JUMP) is one
  group of 12 kids: 601 602 603 DELETE -CALL n / p / f, 604 605 606 red DELETE (DELETE mode), 607 608 609 plain DELETE,
  594 595 596 CALL with a lit white strip. Its builder FUN_0954ee50 (state at 0x0e3416c0[8], copied to 0x0e3414d0) and
  the refresh FUN_0953180c (setidx node 0x19 at 0x09531ec8) pick: idle 0 (601), held 1 (602), DELETE mode 3 (604; held
  4 = 605, in practice never seen - the press leaves the mode), CALL mode 9 (594), held 10 (595); 6 / 7 (plain DELETE)
  only when 0x0c7a4760 == 4 (likely its PC control mode); the faded kids are never chosen; hidden in BEAT JUMP mode. Its
  key handler FUN_094921aa: a press while in DELETE or CALL mode leaves it at once and that touch starts no mode; held
  > 500 ms (armed, no mode) -> CALL mode while still held, only if a stored cue is off its pad (FUN_09484400), the
  button then shows 595; a release with no mode, armed, and not every pad empty (FUN_09484062) -> DELETE mode; CALL mode
  ends by itself when the last cue is called. All measured on the stock MK2 emulator except the plain-DELETE condition
  (forced by poke) and 605 (code only). Ours: DC_ART has the MK2's 12 kids in its order (CALL = DCIMG + 9 / + 10), tw_dc
  leaves a mode at the press and disarms the touch (VAR_DCDIS, CAVE + 0x1f28), tw_heldc enters CALL mode after 500 ms on the
  stock 1 ms counter 0x0b31048c (the press time in VAR_DCFRAMES; the counter's 601 ms wrap handled), tw_dcrel enters
  DELETE mode only with no mode, armed, a track and some pad loaded ("every pad empty" read as no pad loaded: inferred
  from FUN_09484062, not traced to the end), ui_wrapper ends CALL mode when no stored cue is off its pad. Tests:
  verify_padstate (button image per mode / pressed, CALL auto-exit, 9 press / hold / release sequences incl. the
  counter wrap, a touch that left a mode followed by a new tap). Not ported: the plain-DELETE PC-control state.
* **A REC over a stored pad not called yet.** Only del_cue cleared a letter's remembered colour
  (COLCACHE); rc_hook's pending colour (COLPEND) is 0 for a hot loop or with HOT CUE COLOR OFF, and get_colours would then fall
  back to the overwritten cue's COLCACHE colour until the list came back. `rec_send` clears the letter's COLCACHE slot
  for every hot cue record it books (before rc_hook sets COLPEND): orange / green as on the MK2. verify_delete checks it for
  P8 and stock-DSP records (COLPEND, key and the other slots kept).

## ms -> half-frames = the stock rule
The stock cue service FUN_08b7a088 fills a cue entry's half-frames (+0xc, loop end +0x10) with FUN_08cfb754 =
trunc(ms / 6.666...) in double (constant 0x401aaaaaaaaaaaaa = 20/3 rounded down, so a multiple of 20 ms lands exactly on
its entry): floor(3 * ms / 20) = ms * 150 // 1000 (simulated for both FPU rounding modes; the stock 0x12f2 = 4850 for C at
32338 ms, see "Deck list +0x18"). The MK2's cue service uses FUN_0944608c, the same code and
constant. ms * 4914 >> 15 (the first stub's magic) is 3 hf early at 1:00, 22 at 10:00, 44 at 20:00 and must not be used.
hc4.s computes the stock value, (3 * ms) * 0xcccccccd >> 36 (exact while 3 * ms < 2^32, 397 h), in `ov_markers`
(overview x of this project's own markers) and `del_cue` (the 0x7d7 entry's half-frames, the value the stock service
gave the cue being deleted); the DSP mod's own8 (dl_fill / o8_recfill, the D..H entries from the model) and the Tweaks
markers stage (`mk_ent`, the boxes) likewise. `ov_markers` also takes the stock overview x: the flag builder
FUN_08db5e6a sets x = hf * 500 / length (0x08db617e: `mov #125; shll2`, `mul.l`, udiv by 0x0ba6d0dc; the MK2 at
0x095210ba the same); a variant ((hf * 125) / length) << 2 drops the two low bits (0..3 px left for 3 in 4
positions); the clamp to 500 compares unsigned. The Tweaks `mk_ovx8` likewise. verify_ov / verify_delete expect
ms * 150 // 1000 and verify_ov the stock x (the delete test's FUN_08cfb754 stand-in too; its P8 cases include the 20-ms
edges up to 397 h; verify_ov adds 200 cases at the x steps, past the end and with the unsigned clamp). hc3.s (the 3x3 layout, built by no make.sh)
keeps the old magic and the old x (and its deck-list stub writes (ms * 4914) >> 15 into the deck list itself): port both if it is revived.

## VAR_HAVEEXT = 1 from boot
The stub stores VAR_HAVEEXT = 1 on every deck-list build and nothing ever clears it, so its 0-branches (ui_wrapper's stock
pad states 0x0c0e6c44, clamped below 5; the Tweaks markers' stock waveform flags, mk_lowm every letter) would run only in one
window: the first track load after each boot, from the load start (FUN_08d4b6a6: player state 0x0b6c4264 = 0xb) until the
_CUEWAV_ task FUN_08d8dc90 reaches the stub after its DB cue fetch (sub-second on own USB; longer over LINK, or until a
later stub run when that one is skipped). The stock producer FUN_08d32762 gives 0 for every pad while loading, so a held
A-C (E-G) would show no pressed highlight there; the XDJ-1000MK2 has no fallback (its model owns the pads at all times, the
pressed state with no track too). build_hc4.py puts 1 in the image (after the TMPL16 zero-fill that covers
CAVE + 0x1f20, at 0x080fbf20) and asserts it; verify_padstate reads it from the built image (not poked) and runs a 'loading' case (player
state 0xb, stock array 3 / 3 / 3, pad A..C held or none: OURSTATE = the model's 0 / 2, never the stock 3), holding every pad A..H
in turn, both banks - A-C (E-G) by their group state, D / H by the SetImage image - and none. The
0-branches are unreachable but kept (removing them moves cave code - the DSP mod's own8 HC4_DEAD
label / SHA rows would need regenerating).
