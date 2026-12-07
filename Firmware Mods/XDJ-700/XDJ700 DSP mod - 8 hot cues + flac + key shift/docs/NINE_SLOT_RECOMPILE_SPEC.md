# Source-level 9-slot MidManager build — scope and change map

Written for: an engineer who would implement a nine-slot hot-cue pre-roll by rebuilding the DJcontMidManager module (ideally from
source), or who needs the full scope of an equivalent binary rewrite. It assumes the findings in `SH4_MIDMANAGER.md`.

## Why this is a recompile, not a patch
The XDJ-700 firmware was compiled with the per-slot count N = 4. N is baked into a STATIC context layout (one 0xa9c object at
0x09d24340), so adding slots shifts every per-slot offset and the pointers/invariants that depend on them. Binary patching was
proven unworkable from every angle (whole-move works; any growth breaks offset, file-read, and gating invariants). The XDJ-1000MK2
is the SAME module compiled at N = 9 (context 0x1580), which confirms the module is N-parametric, but its per-slot structures are
LARGER (record 0x80 vs 0x68, array-B 0x50 vs 0x44, the 0x124 vs 0x11c stream struct), so the MK2 image is not a drop-in — it is a
reference for WHERE N appears, not a layout to copy.

## MK2 as reference — what it tells us (and its limit)
The XDJ-1000MK2 MidManager cluster is ~0x09470000..0x094a0000 (~99 ctx-referencing functions; 700 is 0x08be0000..0x08c30000).
Comparing the N=9 MK2 against the N=4 700:
* Per-slot structs are LARGER on the MK2, not just more numerous: record 0x80 vs 0x68, array-B 0x50 vs 0x44, the stream/slot
  struct 0x124 vs 0x11c. The extra 0x8/0x18 per entry are NEWER-VERSION fields, not N-scaling. So the MK2 is a newer build of the
  same module, not the 700 "with more slots."
* The MK2 frame-range builder is structured differently (looped clears, not the 700's 12-way unrolled -1 run at FUN_08bf0466).
**Consequence:** a function-by-function TRANSPLANT (the method that worked for the DSP engine via port8.py) is NOT viable here --
the two are different-sized, restructured versions, so MK2 code cannot be copied into the 700 and fixed up by address relocation.
The MK2 is a conceptual reference for WHERE N appears and how 9-slot handling behaves; the 700's N=9 must be synthesized in the
700's own (smaller) struct layout, which is the static-layout wall. This is why the recompile needs source.

## Complete per-slot region inventory (the MK2 comparison surfaced more than the context)
Per-slot state is spread across at least four regions, ALL of which an N=9 build must resize consistently:
1. Static context 0x09d24340 (records 0x68, array-B 0x44, two 8-byte arrays) -- the static wall (section 1 below).
2. MM_Alloc'd working region (~0x09d28xxx, via ctx+0x1c/+0x20; request setup sub-object at base+0x6c4, 0x694 clear) -- grows via
   allocation size/count.
3. A separate global stride-0x11c per-slot struct at 0x0a8d0150 (pool ptrs 0x08c17b94/0x08c17ba8/0x08c18204; field +0xa0 seen) --
   the MK2 twin is 0x124-stride. Resize 4->9 and the stride stays 0x11c on the 700.
4. The hot-cue GUI/model layer (0x0b6c4114 deck list stride 0x40, per-hot arrays, HotCueRec staging) -- the N=3/8 side.

## The N parameter — what to change
Target: N = 9 (matching the already-ported 9-slot DSP engine). Everywhere below, "4" is the current N.

### 1. Static per-slot arrays in the context (the hard wall) — resize 4 -> 9
| array            | ctx offset | stride | N=4 extent | N=9 extent | holds |
|------------------|-----------|--------|-----------|-----------|-------|
| records bank A   | 0x44c     | 0x68   | 0x1a0     | 0x3a8     | cue info, +0x24..+0x50 pre-roll frame ranges, +0x5c.. position double, +0x20 buffer/self ptr |
| records bank B   | 0x5ec     | 0x68   | 0x1a0     | 0x3a8     | bank-B records (= bank A + N*0x68) |
| 8-byte array A   | 0x78c     | 0x08   | 0x20      | 0x48      | {counter, flag} per slot |
| array-B bank A   | 0x7b4     | 0x44   | 0x110     | 0x264     | ring-buffer / read-request descriptors (file path) |
| array-B bank B   | 0x8c4     | 0x44   | 0x110     | 0x264     | bank-B array-B |
| 8-byte array B   | 0xa5c     | 0x08   | 0x20      | 0x48      | bank-B 8-byte array (lives in the tail today) |
Context size grows 0xa9c -> ~0x1580 (as the MK2). Head (0..0x44c) and the fixed tail fields (per-deck flags 0xa84..0xa9c, the two
per-CHANNEL blocks 0x9d4/0xa18 stride 0x44 which are NOT per-slot) stay, but at new absolute offsets because the arrays between
them grow. A recompile handles this automatically; a binary rewrite would have to re-encode all 535 form-1 `mov #N;shll8;add`
field-offset sites + 95 form-2 ctx-literal field pointers (enumerated in `sh4_midmgr_origins.json`) AND the two 8-byte arrays.

### 2. Loop/count bounds — raise 4 -> 9 (and 3 -> 9 in the hot-cue layer)
Slot-count comparisons to lift (source: `< 4`, `== 4`, `!= 4` that are slot limits, not state-machine values): FUN_08bebbe6
(`while (iVar27 < 4)`, `while (uVar14 < 4)` — the per-slot processing loops), FUN_08bf0906 / FUN_08bf0fd8 / FUN_08bf1322 /
FUN_08bf17f8 (`if (uVarX < 4)`), and the pre-roll setup loop in FUN_08be9054 (iterates cue index 0..7 but gated by per-slot state).
Separately, the `XDJ700 8 hot cues (stock DSP)` GUI/model layer runs an LRU over 3 DSP slots — that count is lifted once the MidManager feeds 9
(then the LRU is dropped: letter = slot, registration at load).

### 3. Dynamically allocated working region — grow allocation + count
The MidManager has its own allocator (MM_Alloc / MM_FreeL). The per-slot WORKING buffers live OUTSIDE the static context: the
request setup computes a sub-object at `base + 0x6c4`, clears 0x694 bytes at `param_1 + 0x1ac`, and stores region pointers into
the per-request object's +0x1c/+0x20 (measured ctx+0x1c/+0x20 = 0x09d2825c / 0x09d28b04). These sizes (0x694, 0x6c4, and the
MM_Alloc node sizes) scale with N and must grow. This is the ONE part that resizes cleanly (allocation, not static offsets), but it
is coupled to the static records through the pre-roll state machine, so it cannot be grown alone.

### 4. File-read path invariants (the E-8302 surface)
array-B (0x7b4/0x8c4) are the InBufMng / discfread ring-buffer descriptors. Relocating them alone throws E-8302 ("CANNOT PLAY
TRACK") at load with no observable missed read, i.e. a stored-pointer / adjacency / size invariant. A recompile re-derives these;
a rewrite must find and update every cached pointer to array-B in the InBufMng sub-task (tasks tsk_DJcontInBufMng / ...Sub, sem
discfread) — these are OUTSIDE the ~181 MidManager functions already mapped.

## Cross-cutting concerns
* Records are self-referential: +0x20 is written as `ctx + <rec offset>` (e.g. at 08c12bf6) — a pointer back into the context that
  must track the new layout.
* The pre-roll ranges are built in a STACK buffer by FUN_08bf0466 (reads the per-track beat grid: pointer `@ctx`-reachable, count
  at +4, 0x10-byte beat entries at +0x14) and copied into the record — the beat-grid interaction is N-independent but the copy
  targets the resized records.
* ctx+0x1c/+0x20 external region (section 3) and the DSP status blocks (moved to shared+0x3180 by port8).

## Verification
Use the emulator differential (as for the DSP port and phase A): for N=9, slots 0..3 must stay byte-for-byte behaviourally
identical to stock, then slots 4..8 must register, pre-roll, and recall. Tooling in `tools/census/` (run_census.sh unique read/
write census, formscan.py CFG const-prop, validate_fs.py) plus the virtual-ms MWATCH and CDJ_SWATCH of the emulator. The DSP
engine side is already N=9, so this is purely the SH4 MidManager + hot-cue layer.

## Effort & risk
Large: a full per-slot layout change touching ~181 MidManager functions, both banks of three array types, the allocator sizing, the
InBufMng file-read path, and the hot-cue GUI/model layer, all held to a 100%-reliable bar. With source it is a one-line N change
plus re-test; by binary rewrite it is effectively hand-recompiling and is not recommended. The builds use the MK2's engine on the SH-4
(`MK2_TRANSPLANT.md`) with the ported 9-slot DSP engine instead.
