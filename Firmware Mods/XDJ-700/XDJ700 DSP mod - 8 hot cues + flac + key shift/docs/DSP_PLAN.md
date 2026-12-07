# DSP plan

## Goal
Hot cue calls with no first-call delay for all 8 cues, with the stock pre-roll kept (reverse play after a jump must work at once).
Fallback / quick win: a shorter pre-roll (delay shrinks proportionally, less reverse-play buffer).

## Route A - shorten the pre-roll (small patch, measurable in the emulator)
1. Derive the compact (16-bit) C6x encoding of `mvk ucst8` used at the four `mvk 150` sites (0xc00349ec, 0xc0034ac8, 0xc0034ba4,
   0xc00371cc; halfwords d592 / d592 / d613 / d692) and `mvk 200` at 0xc0032d2c (6428): patch one halfword in a COPY of
   `profile/ram_2.bin`, disassemble with `c6xdis_raw`, adjust until the immediate reads back as intended (the dst-register bits are
   visible as a3 vs a5: d592 vs d692, so the immediate is in the remaining bits).
2. Patch the SH4 clamp (two `mov #-0x6a` sites 0x08c12480 / 0x08c13206, stream start = clamp + 1 frames before the cue) and the four
   DSP 150s to the same N, run `make.sh`, measure in the emulator: HPI set-cue word (CDJ_C6747_HPIWATCH=0x11837c9c:0x11837ca0) to
   slot status 3 (CDJ_C6747_WATCH=0x11837d60:0x11837e70) in DSP cycles, and that pad presses still land on the cue (play-pos proxy
   0x0b6c5130). Baseline: ~125-145 ms for 150 frames.
3. Decide N (reverse-play trade-off).

## Route B - 8 real DSP slots (the MK2 way) - implemented in src/port8.py (see DSP_FINDINGS.md "8-slot port")
Status: the DSP engine is ported (tables, immediates, hard sites H1..H14); slots 0..3 behave as stock. The steps of the plan:
1. Status-block array: done (shared +12672, SH4 readers patched).
2. SH4 un-reduce so registration and presses serve slots 4..8 (full map + design in `SH4_MIDMANAGER.md`; the builds do this
   with the MK2's engine on the SH-4, `MK2_TRANSPLANT.md`), then drop the LRU in
   `XDJ700 8 hot cues (stock DSP)`. The MidManager keeps all per-slot state in one static context 0x09d24340 (size 0xa9c), two banks of
   4-slot arrays (records 0x68, array B 0x44, an 8-byte array), that cannot grow in place. Three phases:
   - A (implemented): move the whole context to free RAM (NEW_CTX 0x09530000) by shifting its 302 pool literals;
     offsets unchanged. `src/sh4_midmgr.py` phase_a, staged behind PORT8_PARTS=...,midA (NOT in the default build).
   - B (designed): grow each per-slot array to 9 slots at a 0x100-aligned base; each access is `slot*stride + ctx + fieldconst`
     with fieldconst's high byte = a `mov #N` immediate, so a 0x100-multiple relocation is a one-byte edit per site (528 sites
     mapped in sh4_midmgr_origins.json); plus slot-count bounds 4->9 and the init memset.
   - C: grow the audio buffer pools (banks at 0x09d2c160 / 0x09d2e170, sub-buffers stride 0x804) to 9 slots, so slots >= 4
     actually pre-roll. Needs the buffer allocator / per-slot size (open).
3. B-channel activate parameter loop (ILC from `mvk 2`, entry words +236..+248) and A word / CMD positions for the extra slots,
   as far as the SH4 protocol for slots >= 4 needs them (MK2 moved the A word +20).

### original notes
DSP side (program inside MAIN at +0xe770; all addresses in DDR / L2):
* command handler 0xc00476b0: idx = (word >> 4) - 1; per-slot tables 0x1182db18/0x1182db68/0x1182dbb8/0x1182dc08 (stride 16 x5),
  0x1182dc18 (stride 48 x5), 0x1182dee8 (stride 36 x4), DDR 0xc0062268 (stride 4804), per-slot status blocks 0x11837d60 + idx*0x84
  (4; helper 0xc003b5ac maps internal slots 0-3 -> 0x11837d60 blocks, 5-8 -> 0x11837f70 blocks: the second block range already
  exists), stream table 0x1182e340 (stride 22), slot decode table 0x1182e460 (stride 16), pre-roll pool 0x1182da18 (10 x 20 bytes,
  searched at 0xc0032600) - the pool must grow or entries must be freed when a slot is re-set.
* every table bound (4 / 5 / 10) must be found in the code (compact instructions: derive encodings first), and relocated tables need
  free L2/DDR.
SH4 side:
* MidManager per-slot records ctx+0x44c (bank A) / ctx+0x5ec (bank B), stride 0x68, 4 slots -> 9; see SH4_MIDMANAGER.md.
* hot-cue layer un-reduce 3 -> 8: deck list 0x0b6c4114 (stride 0x40, ~45 sites), per-hot state arrays 0x0b6c3c84 / 0x0b6c3c64 /
  0x0b6c3cb8 (packed at 3), load loop FUN_08d92d04 (3 x 0x40c -> 0x4b4 -> 0x7d3), HotCueRec staging 0x0ba2c0b8 (3 x 0x40),
  deck cue list FUN_08d93fc6 bound (hot <= 3), 0x7d6 handler bound (hot 1..3). Scope: 343 literal users across ~94 functions.
* with 8 slots the `XDJ700 8 hot cues (stock DSP)` stage keeps its GUI/model but drops the LRU: letter = slot, registration at load only.
Verification: emulator (real C6747 program on the C66x core + JIT).
