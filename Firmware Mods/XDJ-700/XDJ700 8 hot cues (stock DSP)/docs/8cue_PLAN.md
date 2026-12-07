# XDJ-700 8 hot cues — PERFORM hot-cue redesign (MK2 controls)

Goal: rework the PERFORM hot-cue area to match the XDJ-1000MK2:
- 4 hot-cue pads per row (A–D or E–H), smaller width, original height — 2 banks.
- No separate REC/CALL buttons.
- Empty pad pressed => records the hot cue (MK2 behaviour; no REC needed).
- BANK button (right of the pads) switches A–D / E–H (copy MK2 graphics + switch code).
- Combined DELETE/CALL button (right of BANK), copied from the MK2:
  - short press => red "delete" mode (lets you delete hot cue points),
  - long press  => call (recall) the hot cues — like the stock XDJ-700 CALL but for all 8.
Builds on the colour stage (the 8-slot colour model in the Tweaks project's build_hotcue.py); this folder = the controls/layout redesign (+ colour).

## Investigation so far (700)
- Hot-cue engine cluster at ~0x08c0d920..0x08c183a6 (11+ functions), all referencing the deck hot-cue struct 0x0b6c4114 (24 refs). Cue struct stride appears to be 0x68 (same as the MK2's). Entry points dispatched from 0x08c079xx / 0x08c06xxx / 0x08c070xx tables.
- Loops bounded by **3** exist (e.g. in FUN_08c14240: `iVar12 == 3` / `!= 3`) — the 3 GUI pads — and some bounded by **8** (`iVar6 == 8`). So the 3-pad limit is in the engine/GUI, while 8-cue structures exist. This fits the observation that CALL touches only 3 cues.
- PERFORM pad artwork + screen positions (from the colour mod): pads A/B/C = images 304/321/338 (104×63), at A(165,252) B(280,252) C(395,252), REC(485,252) CALL(565,252). Image dir 0x08100000.
- Hot cue list per track: ctx(=*(0x09826be4))+0x1368 block (count +0x1388, array +0x138c, 0x38-byte entries, number u16 @+0xe, colour tail @+0x34). Colour mod already reads 8 slots.

## Stages (order: logic first, GUI last)
1. **Call all 8** — find the CALL (recall) loop (bound 3) and extend to 8. Small and testable; it answers whether CALL really touches only 3.
2. **Empty pad => auto-record** — in the PERFORM pad-press handler, when the pad's slot is empty, record directly (MK2) instead of requiring REC. Keep REC working until the GUI stage removes it.
3. **Bank switch (A–D / E–H)** — add a bank state (0/1); BANK button toggles it; the 4 pads map to slots 1–4 or 5–8. Copy the MK2 bank logic. Needs the 8-cue engine extension from stage 1/2.
4. **DELETE/CALL combined button** — a button with short/long-press detection: short => toggle red delete mode (delete the pressed cue; find the MK2 delete routine), long => the stage-1 call-all-8. Copy the MK2's button behaviour.
5. **GUI layout** — 4 resized pads (A–D/E–H) + BANK + DELETE/CALL, remove REC/CALL. Hardest: new/resized image records (the beat-jump mod adds 34 of its own), reposition the PERFORM node descriptors, copy MK2 pad/button graphics. 2 pad states per bank (letters A–H).

## MK2 sources to copy (to be mapped per stage)
- Hot-cue pad handler (empty => record), bank switch state + handler, DELETE/CALL button (short=delete, long=call), the delete routine, call-all-8 loop. The MK2 already has the 4-pad/bank/delete-call layout, so its GUI node descriptors + pad/button images are the reference for stage 5.

## Risks / open questions
- GUI (stage 5) is the biggest unknown (layout is node-descriptor + blit driven; resizing pads and adding 2 buttons is non-trivial). Logic stages (1–4) are more self-contained and independently testable in the emulator.
- Whether the 700 engine can cleanly drive 8 pads or assumes 3 in many places (needs per-stage RE).
- Interaction with the colour stage's accessor hook (pad/letter images change for 4-pad A–H).

## Directive
- For the logic, use as much of the XDJ-1000MK2 as possible: prefer transplanting/mirroring the MK2 hot-cue routines (call/record/delete/bank) over hand-editing the 700 engine, as was done for the RGB waveform block.
- Finding (see 8cue_FINDINGS.md, "Stage 1 investigation"): the 700 deck's hot-cue PAD model is small/fixed (~3 slots, matching the 3 GUI pads); all 8 rekordbox cues live only in the per-track cue list (ctx+0x1368). So "call all 8" is NOT a loop-bound tweak -- it needs an 8-slot deck pad model first (the same foundation banks/GUI need). Stage 1 therefore does not stand alone; the re-sequencing options are in 8cue_FINDINGS.md.
