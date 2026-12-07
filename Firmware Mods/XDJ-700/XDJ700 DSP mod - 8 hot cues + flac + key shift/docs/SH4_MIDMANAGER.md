# SH4 MidManager context — map and 9-slot relocation design

The control-CPU side of the hot-cue pre-roll. The DSP engine is already ported to nine streams per bank (see
`DSP_FINDINGS.md`, "8-slot port"); it only pre-rolls a slot when the MAIN-CPU DJcontMidManager requests and delivers that
slot's audio, so slots >= 4 cannot fire until the MidManager itself stops being reduced to four. This document is the inventory
and the relocation design for that un-reduce. Nothing here is in the builds; phase A is staged behind
`PORT8_PARTS=...,midA` and the default build does not use it.

## The context object
`tsk_DJcontMidManager` (same module name as the MK2) keeps all per-slot state in ONE static context:

* XDJ-700: `0x09d24340`, size `0xa9c`, cleared by `memset(ctx, 0, 0xa9c)` at the top of its init `FUN_08c1fddc`
  (the first access of the boot, emulator census). Immediately followed by an unrelated object at `0x09d24ddc` and the task
  stack at `0x09d24e5c`, so it CANNOT grow in place.
* XDJ-1000MK2 (reference): `0x0b5df450`, size `0x1580`. Same module, restructured records (strides 0x80 / 0x50 / 0x6c / 0x124
  instead of the 700's 0x68 / 0x44 / 8), so the MK2 context is NOT byte-portable; the 700 is un-reduced in its own layout.

## Per-slot layout (two banks A and B; verified by emulator census + CFG constant-propagation, cross-checked, 0 conflicts)
Offsets are from the context base. "slots" is the current count; the port raises each to 9 (matching the ported DSP, N=9).

| region | offset span | stride | slots | what |
|--------|-------------|--------|-------|------|
| head        | 0x000..0x44c | –      | –  | fixed, non-per-slot |
| rec1 (bank A records) | 0x44c..0x5ec | 0x68 | 4 | request/cue descriptor, fields 0x00..0x64 |
| rec2 (bank B records) | 0x5ec..0x78c | 0x68 | 4 | same record, bank B (rec1 + 4*0x68) |
| a8 bank A   | 0x78c..0x7b4 | 0x08   | 4  | {counter,flag} per slot |
| B1 (bank A array B) | 0x7b4..0x8c4 | 0x44 | 4 | per-slot array B, fields 0x00..0x40 |
| B2 (bank B array B) | 0x8c4..0x9d4 | 0x44 | 4 | array B bank B (B1 + 4*0x44) |
| tail        | 0x9d4..0xa9c | mixed  | –  | per-slot mirrors (a8 bank B at 0xa5c, stride 8) + fixed per-deck flags 0xa84..0xa9c |

Record fields actually touched (relative to a record base): every 4 bytes 0x00..0x64. Array-B fields: every 4 bytes 0x00..0x40.
The deck/GUI layers read the per-deck status flags at 0xa84..0xa98 through small getters (`FUN_08d2e828` returns `*(ctx+0x304)`,
etc.), so those are not slot-indexed.

## How an access is built (the key to the port)
Every per-slot address is `slot*stride + ctxreg + fieldconst`, where `ctxreg` is loaded from a literal pool word (one of the
302 that phase A moves) and `fieldconst` is a 16-bit constant built by the SH idiom `mov #hi; shll8; add #lo` (hi = field>>8,
lo = field&0xff). The high byte hi IS the `mov #N` immediate:

| array | origin `mov #N` immediates | sites |
|-------|----------------------------|-------|
| rec1  | #4, #5  | 183 |
| rec2  | #6, #7  | 168 |
| a8b1  | (#7)    | 17  |
| B1    | #8      | 61  |
| B2    | #9      | 99  |

(528 formation sites in total; `docs/sh4_midmgr_origins.json` lists each site's PC and the array it feeds.) Because the high byte
of the absolute field offset equals the `mov` immediate, **relocating an array by a multiple of 0x100 is a one-byte edit per
site**: new immediate = old + shift>>8, every `add #lo` unchanged, the stride multiply unchanged.

## Formation-site inventory (what phase B must rewrite) — COMPLETE
Every per-slot base address is formed in exactly one of two ways; both are enumerated and verified against the binary:

* **Form 1 — `ctxreg + fieldconst`**, fieldconst built `mov #N; shll8; add #lo`. 535 sites across the six arrays
  (rec1 183, rec2 168, a8A 17, B1 61, B2 99, a8B-in-tail 7). All 511 checked are genuine `mov #imm` (0xEnii) opcodes, so each
  is a one-byte immediate edit. Source: `docs/sh4_midmgr_origins.json` (per-site PC + array), produced by the CFG scanner and
  validated against the emulator census.
* **Form 2 — a pool literal equal to `ctx + <array field offset>`**, indexed by `slot*stride` with a fresh base (e.g. getter
  `FUN_08d2e214` loads `0x09d247a0` = ctx+0x460 and indexes `*4..` by slot*0x68; `FUN_08d3c5ae` loads `0x09d24af4`/`0x09d24c04`
  = B1/B2 bases). 95 of the 302 context literals land inside an array (rec1 52, rec2 20, B1 8, B2 15); the other 207 point at
  head/tail and are the ones phase A already moved and phase B leaves alone. 92 are slot-0-based; 3 (in `FUN_08d97e64`) point at
  a later slot, which the rigid-shift rule below still relocates correctly.

**The rule (proven):** each array moves as one rigid block by a delta that is a multiple of 0x100. Then form-1 `fieldconst += delta`
is just `mov #N` -> `#(N + delta>>8)` with `add #lo` unchanged, and form-2 `literal += delta`; the `slot*stride` multiply and all
small intra-record displacements are untouched. Slots 0..3 are therefore byte-for-byte behaviourally identical after relocation,
which is the emulator check (the same method as for phase A).

**Completeness & safety (important):** the form-1 list is control-flow-derived (the scanner tracks the ctx base register and the
immediate together over the 181 context functions). A purely syntactic `mov #N; shll8` scan over the code is NOT a usable
completeness check -- it produces ~2685 hits, almost all false (a `mov #5; shll8` that forms 0x500 against some OTHER base), so it
cannot distinguish a context-field formation from an unrelated one. Static completeness therefore cannot be proven; the guard is
the emulator differential (as for phase A): with the relocation applied and bounds still at 4, slots 0..3 must produce
identical field values and identical external behaviour (position proxy, pad landings) as stock, under the address remap. Any
missed or wrong site shows up there. Build midB behind its own flag and do not raise it to the default until that differential is
clean. The init clear must also be extended: `FUN_08c1fddc` clears 0xa9c via `mov #0xb; shll8; add #-0x64` -> change to cover the
relocated arrays (e.g. `mov #0x21; shll8; add #-0x5c` = 0x20a4), two one-byte edits, since the moved arrays fall outside the old
0xa9c span and are no longer zeroed.

**Chosen layout (relative to NEW_CTX, all deltas multiples of 0x100, sizes for 9 slots):**

| array | old off | stride | new off | delta | 9-slot size |
|-------|---------|--------|---------|-------|-------------|
| rec1 | 0x44c | 0x68 | 0x104c | 0xc00  | 0x3a8 |
| rec2 | 0x5ec | 0x68 | 0x14ec | 0xf00  | 0x3a8 |
| a8A  | 0x78c | 0x08 | 0x198c | 0x1200 | 0x48  |
| B1   | 0x7b4 | 0x44 | 0x1ab4 | 0x1300 | 0x264 |
| B2   | 0x8c4 | 0x44 | 0x1dc4 | 0x1500 | 0x264 |
| a8B  | 0xa5c | 0x08 | 0x205c | 0x1600 | 0x48 (old 0xa5c..0xa7c) |

All land inside the reserved 0x09530000..0x09540000. The five main arrays (0x44c..0x9d4) are contiguous and relocate cleanly; a8B
lives inside the tail and relocates out of it the same way.

**The tail:** 0x9d4..0xa18 and 0xa18..0xa5c are two PER-CHANNEL blocks (deck A / deck B, stride
0x44, indexed by bank 0/1 not by slot), so they do NOT scale with slot count and stay fixed. The only per-slot thing in the tail
is a8B at 0xa5c..0xa7c (bank-B 8-byte array, 4 slots), already in the table above. 0xa7c..0xa84 and 0xa84..0xa9c are fixed
per-deck fields/flags. So the six arrays above are the COMPLETE set of per-slot structures; nothing else in the context grows.

**Phase B relocation is implemented and does NOT work (do not use it).** `src/sh4_midmgr.py`
builds it behind `PORT8_PARTS=...,midB` (debug env `MIDB_ARRAYS=rec1,rec2,...` relocates a subset, `MIDB_NO_MEMSET=1` skips the
clear growth). The byte-level relocation is correct: with midB the emulator shows ZERO accesses to the old context and the
relocated records hold the right values (buffer pointers 09d2c18c/990/d194 present at the new base), old locations vacated. But:
* Full midB (rec+B banks) -> track fails to load, "E-8302 CANNOT PLAY TRACK" / "Media or File collapsed" (the file-read /
  InBufMng path breaks when the array-B banks move).
* Record-only midB -> track loads with all 8 cue markers, but cue recall is wrong: pads A and C do not jump (stay at the
  free-running position), B jumps to a DIFFERENT position than stock (0x41c8 vs 0x43bd). So moving the records corrupts the cue
  positions the recall path uses, even though every record field reads at the new base in the census.
Narrowing (record-only, cues matched by CONTENT not slot index -- the key control, since slot<->cue assignment
must not be assumed stable):
* Dumping all 4 record slots and matching cues by their +0x5c/+0x60 position: slots 2 and 3 register IDENTICALLY to stock
  (same cue doubles 0x3fefcea6_44b05af4 and 0x3fefdeef_4e0ad1eb). So the relocation is correct for most cues.
* Exactly ONE cue fails: the cue that occupies slot 1 (stock double 0x3fefce8d_0037e061) is absent from every slot in the
  relocated build; slot 1's fields +0x48/+0x4c read 0xffffffff (invalid marker) and persist (re-dumped 25 units later, still
  invalid -- not a transient per-frame compute). That missing registration is why the corresponding pad does nothing on recall
  (matches pads A/C not jumping). This is deterministic and slot-1-specific, not random reassignment.
* The emulator value-watches (MWATCH/SWATCH) did not surface the writer of +0x48/+0x4c in the load window, so the exact faulting
  store is not yet pinned. The slot-1-specific nature points at an init/assignment path that treats the first registered cue
  specially (e.g. FUN_08d97ca0, which reads slots 1/2/3 via three dedicated literals and checks cmp #5/#7 -- a slot match/validate
  that could reject slot 1 if its state reads wrong at assignment time).

Array-B bisection: relocating array-B bank 1 (rec1,rec2,B1) already throws E-8302 at load, same as full. Yet a
census of that build shows NO function reading the vacated old-B1 range except the memset -- so there is no simple missed
accessor. The file-read failure is early (before normal B1 access runs) and is driven by an INVARIANT the relocation violates
(a stored pointer / adjacency / size assumption in the InBufMng/discfread ring-buffer machinery), which address-level census
cannot see. Net of all angles: records-only breaks one cue's pre-roll gate (records moved, B not -> inconsistent pair); adding B
breaks the file path; and no single mis-relocated site explains either.

Allocation lever (the recompile angle): the MidManager has its own allocator (error strings "MM_malloc"/"MM_Alloc"/
"MM_FreeL"). The setup function (FUN around 08be7f.., entry via a request) computes a sub-object pointer as `base + 0x6c4` and
stores region pointers into +0x1c/+0x20 of the per-request object; the measured ctx+0x1c/+0x20 = 0x09d2825c / 0x09d28b04 are the
external working region. So the per-slot WORKING buffers are dynamically allocated and could in principle be grown by changing an
allocation size / count (no static-offset shift). BUT the cue METADATA (position doubles, active flags, the +0x24..+0x50 pre-roll
ranges) lives in the STATIC N=4 records at ctx+0x44c, and those cannot be grown by patching (pure move works, any growth breaks
offset + file-path + gate invariants). So even with the allocator lever the static records remain a hard wall, and the two are
coupled through the pre-roll state machine. Net: no binary-patch path gives a working, reliable 9-slot un-reduce.

FUNDAMENTAL: the 700 firmware was compiled with N=4 (the MK2 is the same module at N=9, context 0x1580 vs 0xa9c). Un-reducing by
binary patching is therefore equivalent to re-compiling the module at N=9 by hand: it is not a bounded relocation but a rewrite of
the per-slot layout and every offset/pointer/invariant that depends on it (records, both B banks, the InBufMng ring buffers, the
load-time pre-roll state machine, and the external 0x09d28xxx region reached via ctx+0x1c/+0x20). That is a major, high-risk effort
against the 100%-reliable-hot-cues bar. The 9-slot DSP engine alone does not give 8 pre-rolled cues; the builds take the
MK2's engine on the SH-4 instead (`MK2_TRANSPLANT.md`).

Gate analysis: the pre-roll loop in FUN_08be9054 decides per cue whether to build ranges. Two gates skip a cue:
0x08beb086 `cmp/hi r6,r2` (r2 = *(ctx+0x328)+2 vs r6 = a record/array-B field 0x8e8 or 0x624) and 0x08beb0e0 `cmp/hs r0,r6`
(r6 from a B2[cueidx] read built with `mov #9;shll8` = 0x8c4, i.e. a form-1 site). So the gate outcome depends on the CONTENTS of
relocated record/array-B fields. Record-only relocation leaves array-B at ctx+0x8c4 (rode the base shift) while records moved, so
a gate that compares a moved record field against a not-moved B field can see an inconsistent pair; full relocation moves both but
then breaks the file path (E-8302). After exhaustive tracing no single mis-relocated site explains it -- the failure emerges from
the interaction of relocation with a load-time state machine whose gate inputs are populated by the same machinery. CONCLUSION:
rigid relocation is not fixable by a bounded patch; a working un-reduce needs a larger structural change (consistently relocate
records + both B banks + fix the file-read path, and account for the ctx+0x1c/+0x20 external region at 0x09d28xxx), or a different
non-relocation strategy.

Deepest (emulator trace with CDJ_FWDUMP, guest-vms on MWATCH): the real divergence is that the PRE-ROLL SETUP loop
never runs in the relocated build. In stock, FUN_08be9054 loops over all 8 cues and calls FUN_08bf0466 once per cue (traced: 8
calls, r4=ctx, r6=beat grid 0x0cdc0e68, r7=cue idx 0..7, guard count r2=0x31a beats). In the relocated build FUN_08bf0466 is
called ZERO times, and the guard at 0x08beb110 is never even reached -- execution takes FUN_08be9054's "invalid cue" branch first
(decompile line ~119: `if (piVar24[1] < 2 && (*piVar24 < 2 || piVar24[2] < 2))` -> sets piVar24[0x3e/0x40/0x43/0x45/0x48/0x4a] =
-1 and skips the pre-roll). piVar24 = *(puVar4 + 0x20) is a POINTER chain that in stock lands on structures at 0x09d28xxx /
0x09d29164 -- OUTSIDE the 0xa9c context I relocated. So the pre-roll machinery reaches per-slot state through record+0x20 into a
SEPARATE region (plus it builds ranges in a STACK buffer that is later copied into the record, not written in place). The rigid
relocation of ctx+0x44c.. breaks this cross-structure link, so every cue reads as "invalid" and loses pre-roll.
**Implication:** the MidManager per-slot state is not the single contiguous array the relocation model assumed; it is cross-linked
to structures at ~0x09d28xxx and to stack scratch. Relocating only ctx+0x44c.. cannot be consistent. A correct relocation would
have to move (or re-point) that external region too -- materially larger scope. Given the 100%-reliable-hot-cues bar, this is the
evidence that the rigid-relocation strategy is likely the wrong path.

Deeper: the 0xffffffff markers are written by FUN_08bf0466(param_1..param_5), the per-record frame-range setup:
it sets record+0x24..+0x50 = -1, then overwrites each with a valid frame range only when its input frame values (uVar5/uVar8/
param_4 -- the cue window bounds) pass range checks. For the one failing cue every check failed, so its ranges stayed -1 and the
per-frame ratio compute (FUN_08bebbe6) then skips it -> no cue double -> dead pad. All of FUN_08bf0466's writes are relative to the
record pointer passed in, so the fault is in the INPUT frame values handed to it (further up the call chain, the pre-roll window
math), not in a record address. That input chain is the next place to trace if the relocation path is continued.

Root-cause trace (record-only build vs stock, value-level):
* The byte relocation is sound. Writes to a relocated record field happen at the CORRECT new address and from the SAME PCs on
  both builds (e.g. slot1 +0x20 and +0x5c are written by 08bedbd2/08c12bf6, 08bef630/08bedf3e). coeffscan confirms all 511
  form-1 movs are pure high-byte contributors (coefficient 256), so bumping each immediate adds exactly the delta.
* The records are SELF-REFERENTIAL. At 08c12bf6 (FUN_08c11d52) a record field is set to `ctx + <rec offset>` -- a pointer back
  into the record region -- and that self-pointer is relocated correctly (the dump shows slot1 +0x20 = NEW_CTX+0x1118, i.e. the
  relocated stock value). So within-array self-pointers survive.
* BUT comparing the two records field-by-field after load, the cue metadata differs: slot1 +0x5c/+0x60/+0x64 (a frame position,
  a double, and 0x7460) are populated on stock and ZERO on the relocated build, and +0x48/+0x4c are 0 vs 0xffffffff. The fields
  are written by the same PCs, so a VALUE feeding them (read from elsewhere) resolves wrong -- the cue data never lands.

The access-level census (loads/stores) is therefore NOT sufficient: the cue-recall and file-I/O paths consume record / array-B
data through something address relocation alone does not fix -- a value that is a stored pointer/offset, a copy made elsewhere, or
an accessor in a sub-task (tsk_DJcontInBufMng / discfread) that computes record addresses from a base other than the ctx literal
(so it reads the vacated, zeroed slot and only shows up when that path runs). **A further attempt would trace cue-recall and the
file-read request at the VALUE level** (dump a record on stock vs midB during recall; follow the cue-position field and the
buffer/ring pointers; find the consumer that still expects the old layout). Phase A (whole-context move, no array growth) works.

**Still open for phase B:** the loop-bound inventory (the 4/5 slot limits -> 9, separated from
state-machine constants by reading each per-slot function), the init memset size, and the audio buffer pools (phase C). The
relocation itself (the 535+95 rewrites + the a8B move out of the tail) is fully specified and can be built and emulator-checked
for slots-0..3-identical with bounds still at 4, before the bounds are raised.

## The audio buffer pools
`memset`-initialised by `FUN_08c036dc` before first read (so uninitialised RAM is safe). Two banks at `0x09d2c160` and
`0x09d2e170` (bank stride 0x2010), each holding per-slot sub-buffers at stride 0x804 (the record descriptor's +0x20 points at
one). Growing these to 9 slots is phase C; it is what actually lets a slot >= 4 pre-roll, and it is the remaining unknown
(allocator and exact per-slot size still to be pinned down).

## Relocation design
Free RAM between the image end (`0x091bd788`) and BSS (`0x09600000`) is shared by the other mods (images from 0x091bd800, RGB
0x09400000..0x09521000, 8-hot-cues clones 0x09560000..). This port reserves **0x09530000..0x09540000** (64 KB) for the context
and its grown arrays, and a later block for the buffer pools.

* **Phase A — move the context unchanged (implemented).** Shift every literal that points into
  `[0x09d24340, +0xa9c)` by `NEW_CTX - 0x09d24340` (302 words, all aligned, all in code pools; no P1/P2 mirrors, none
  unaligned). Offsets within the context are untouched. `src/sh4_midmgr.py` `phase_a()`; build with `PORT8_PARTS=...,midA`.
  With the move applied the emulator sees zero accesses to the old address and an identical access set
  (1796 (pc, offset) pairs) at the new address, through load + four pad presses + re-press (LRU) + play/pause.
* **Phase B — grow each per-slot array to 9 slots (the relocation exists as midB; raising the bounds is not implemented).** Keep head and the fixed tail fields where they
  are; relocate rec1/rec2/a8(A)/B1/B2 and the bank-B a8 mirror to 0x100-aligned bases inside the reserved region, each sized for
  9 slots (records 9*0x68 = 0x3a8, array B 9*0x44 = 0x264). Per origin site, rewrite `mov #N` to `#(N + shift>>8)`; raise every
  slot-count bound from 4 to 9 (the 4/5 comparisons that are slot limits, distinguished from state-machine constants by reading
  each of the ~16 record functions); grow the init memset. Re-encode risk is low because only the one-byte `mov` immediate
  changes and `shift` is chosen as a multiple of 0x100.
* **Phase C — grow the audio buffer pools to 9 slots** and the request/deliver path, so slots >= 4 actually pre-roll. Needs the
  buffer allocator and per-slot size first.

## Verification tooling
* Emulator census: `CDJ_RWATCH_UNIQ=1` + `CDJ_RWATCH=<addr>+<len>,...` logs each (pc, ea) read once, no line cap; `CDJ_SWATCH`
  is the store counterpart. The read tap is emitted before the load runs (so a getter's `mov.l @(r0,Rm),r0` reports the real
  address), and the FPU load/store opcode classes are included. `tools/census/run_census.sh`.
* `tools/census/formscan.py`: CFG constant-propagation over the Ghidra listings of the 181 context functions; validated against
  the census (174 indexed accesses matched, remainder are non-r0-indexed forms). Output `docs/sh4_midmgr_origins.json`.
* `docs/sh4_midmgr_census.txt`: per-region, per-function read/write counts.
