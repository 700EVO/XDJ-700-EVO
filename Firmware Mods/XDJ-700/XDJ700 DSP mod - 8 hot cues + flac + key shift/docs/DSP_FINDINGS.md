# DSP / engine findings

## Where things run
* SH7724 SH-4 MAIN app (Ghidra `xdj700`, base 0x08000000, runtime 0xA8000000). C6747 DSP program embedded in MAIN at +0xe770
  (= DDR 0xc0000000, byte-identical for 0x5f000 bytes), bootstrap at +0x1010 (= L2 0x11800010); uploader FUN_08c3777c.
* Emulator ~/cdj-nxs2 (qemu-system-sh4, model xdj700) runs the REAL DSP program on its C66x core + JIT (modified packets are
  interpreted). The engine commands 0x16/0x17/1/2 never reach the DSP directly: the SH4 "DJcont" task group consumes them
  (MidManager FUN_08c03c18 mailbox 0x3a, ctx 0x09d24340; SM FUN_08c11d52; TxDsp servicer FUN_08bebbe6) and talks to the DSP via HPI.

## DSP command channel and slots
* Command word L2 0x11837c9c = (slot+1)<<4 | op (op 1 set cue, params 0x11837ca0.. = {1, sample offset, half-frames, 1}; op 4 clear);
  second channel 0x11837cb0 (locate/play); per-slot status blocks 0x11837d60 + idx*0x84 (DSP writes them at 0xc003aa50..0xc003aba4,
  SH4 polls for 3). Load = clear 4 slots (0x14..0x44), 0x15..0x45, then 0x21/0x31/0x41 for hot cues A/B/C (DSP slot = hot + 1;
  slot 1 = cue point). Press = CMD2 + 0x11837c90 value.
* The 700 DSP has 4 cue slots (handler 0xc00476b0, tables above) and a pool of 10 pre-roll entries (0x1182da18, 10 x 20 bytes);
  re-setting an occupied slot does not free its entry.
* Slot decode table 0x1182e460 + slot*16: +0/+2/+4 cue frame index, +6 frames to decode, +8 decoded count, +0xa 1, +0xc remaining,
  +0xe state; filled by the copy at 0xc00399a0..e4 from the stream table 0x1182e340 + 22*slot (+6 decoded so far, +8 remaining;
  per-frame updates by the L2 ISR at 0x11804a24 / 0x11804a2a; initialised at 0xc003a340 from the request size).
* Pre-roll: the SH4 MidManager starts the stream 151 frames before the cue (clamp 0x96 = 150 at 0x08c12480 / 0x08c13206); the DSP's
  request is 201 frames far from the track start (40 near it) and the slot is ready when 150 frames are decoded = decoded up to the
  cue: ~125-145 ms = the first-call delay. 150 appears as compact `mvk 150` at 0xc00349ec, 0xc0034ac8, 0xc0034ba4, 0xc00371cc
  (halfwords d592 d592 d613 d692, dst a3/a3/b4/a5), 200 at 0xc0032d2c (6428). An SH4-only clamp change does nothing (the DSP still
  waits for 150 decoded frames).
* E-8302 code = (substate<<12) | (-ret): 000B = pre-read/cue request never completed (-11), 300D = -13.
* Ten registrations per load do not crash the DSP; a pool-0x30 leak of 0x7d3 messages does (see the 8 hot cues project).

## SH4 structures that are sized 3 / 4 (for an un-reduce)
* MidManager context 0x09d24340 (size 0xa9c): one static object, two banks of 4-slot per-slot arrays (records stride 0x68 at
  +0x44c / +0x5ec, array B stride 0x44 at +0x7b4 / +0x8c4, an 8-byte array at +0x78c and its bank-B mirror in the tail), fixed
  per-deck flags at +0xa84..+0xa9c. **Full map, access forms, and the three-phase 9-slot relocation design: `SH4_MIDMANAGER.md`.**
  Phase A (move the whole context to free RAM) is implemented in `src/sh4_midmgr.py`; it is staged behind
  `PORT8_PARTS=...,midA` and is not in the default build. ctx2 = *(ctx+0x20) request descriptor (+0x74 type, +0x78 slot, +0x98
  request 0x12 with +0x9c..+0xb0 fields: frames, start frame = cue frame - (clamp+1)).
* Hot-cue layer: deck list 0x0b6c4114 (stride 0x40), per-hot arrays 0x0b6c3c84 (hot*4 state, [4] = current-index var 0x0b6c3c94),
  0x0b6c3c64 (idx*4, 2 x 4 words), 0x0b6c3cb8 (stride 0x18), block 0x0b6c3d58 (stride 0x2c), scratch entry 0x0b6c3c20, HotCueRec
  staging 0x0ba2c0b8/0f8/138, deck cue list entries 10+hot (FUN_08d93fc6, hot <= 3), 0x7d6 handler (hot 1..3 else error 0x141).

## MK2 for reference
* MK2 DSP program differs structurally (shared struct base 0x11837620 vs 0x11837ba0, different field offsets, 233 vs 170 SH4-referenced
  DSP addresses): a program swap is not viable. MK2 SH4: HotCueRecTASK 0x094ece30, slot handler 0x094ed1ba (8-way), deck cmd proc
  0x094d8884, engine poster 0x09479af4, send/recv primitives 0x09589edc / 0x09589ffc. MK2 emulator model `xdj1000mk2` works
  (kernel extract/xdj1000mk2/main_unpacked.bin, load steps in models/xdj1000mk2.conf).

## Instrumentation (cdj-nxs2, hw/cdj/boards/cdj2000/dsp_c6747.c; rebuild: SKIP_PATCH_REGEN=1 ./scripts/build/build_main.sh)
* CDJ_C6747_WATCH=lo:hi[:max] (DSPW lines: DSP stores with pc/cycle), CDJ_C6747_WATCHSKIP=lo:hi, CDJ_C6747_HPIWATCH=lo:hi[:max] (HPIW),
  CDJ_C6747_HPISKIP, CDJ_C6747_TRACEPC=pc,..[:max] (DSPT; does not fire for compact sub-instructions), CDJ_C6747_COV=file:split_ms.
* SH4: CDJ_FWTRACE (TRACE= in the harness, <= 8 pcs), CDJ_FWDUMP=pc:reg:off:len, CDJ_MWATCH, CDJ_PPOKE=pc:addr:or[:and[:n]].
  Census modes: CDJ_RWATCH_UNIQ=1 turns CDJ_RWATCH=addr+len,.. into one RWATCHU line per (pc, ea) read, no line cap;
  CDJ_SWATCH=addr+len,.. is the store counterpart (SWATCHU). The read tap now fires BEFORE the load (so a getter's
  `mov.l @(r0,Rm),r0` logs the real address, not loaded+Rm), and the load/store opcode classifiers include the FPU forms.
  Harness `tools/census/run_census.sh`; map with `tools/census/formscan.py`.
* Disassembly: `tools/c6xdis_raw <profile/ram_2.bin>@0xc0000000 -r lo:hi` (ram_0.bin@0x11800000 for L2); compact fetch packets print
  one instruction per 4-byte address, so compact halfword pairs need a manual look at the raw halfwords.

## 8-slot port: the 700 engine is the MK2 engine built with N = 4 instead of N = 9
**Table placement.** The "unreferenced L2 gap" 0x1182f000.. is the MP3 decoder's working memory (tables there hang every
MP3 load). `port8.layout()` places the tables in their own old places and in the unused shared stretch
0x1183a6a0..0x1183bde0 (S6, S10 + S11), checked with DSP store watches (MP3 + AIFF). See ROUTE_B.md.
That stretch is the tail of input buffer 1 (16-bit 48 kHz chunks reach 0x1183a9e0, 24-bit ones the whole
buffer): S10 0x1183b680, S11 0x1183b878, S6 0x1183b9e0, NEW_BANK 0x1183ad20, all above `port8.PCM16_END`; 24-bit PCM
reaches the DSP as 16 bit (src/cpudec). ROUTE_B.md "24-bit WAV / AIFF".

N = cue point + hot cues. The engine keeps 2N+2 "streams" in two banks of N+1 (bank 1 = slots 0..N-1 (op 2 / "activate a4 > N"),
bank 2 = slots N+1..2N (op 1 set-cue / "activate a4 < N"); slots N and 2N+1 are rejected everywhere: 4 / 9 on the 700, 9 / 19 on the
MK2). Aligning the two programs instruction by instruction (tools/align_700_mk2.py on the halfword-accurate listings from
tools/dis2.py, mapping in docs/dsp_align_700_mk2.txt) gives every N-dependent constant and the growth of every L2 table.
The generator src/port8.py (toolkit src/c6x.py, every change decode-verified, report in build/dsp_port8_report.txt) does:
* **Tables** (relocated by `port8.layout()`, see above, stock order kept; the stock boundaries come from emulator L2
  dumps): S1 0x1182dadc (pre-increment base word + word per stream) 44->84, S2 0x1182db08 byte per stream 16->24, S3/S4
  0x1182db18/db68 16 x (N+1) 80->160, S5 0x1182dbb8 16 x (N+1) 80->160 (entry N 0x1182dbf8 is referenced on its own), S6
  0x1182dc08 48 x (2N+2) 480->960, S8 0x1182dee8 36 x (2N+2) 360->720, S9 0x1182e050 8 x (2N+2) 80->160 (walked from S9-8; entry
  N 0x1182e070 and entry 2N+1 0x1182e098 are referenced on their own), S10 0x1182e338 8-byte header + 22 x (2N+5) (its last entry
  runs into "S11+0..15"), S11 0x1182e450 = decode table base-16, 16 x (2N+2) from +16, then the halfwords 0x1182e500/e502
  (buffer-pool count 0x1a24) -> S11'+336/+338; S11' = S10' + 504 as in the MK2. 0x1182dde8..0x1182dee8 (earlier taken for a
  12 x N "S7") is a block of scalar state words read through the block base with fixed offsets; the MK2 keeps every offset below
  +120 unchanged (it inserts 60 bytes of MK2-only data at +120), so it stays where it is. Constants the MK2 keeps end-relative
  follow the MK2's offset (OVERRIDES in port8.py for the rest). No data word in the program points into the tables; every
  reference is a 32-bit mvk/mvkh pair (316 patched).
* **Immediates** (docs/dsp_port8_sites.txt, 144 sites): 4->9, 5->10, 10->20, 13->23, 3->8, 8->18, -5->-10, 16*N (-64->-144),
  16*(N+1) (-80->-160), 48*N (192->432), 48*(N+1) (240->480), 36*(N+1) (180->360), 132*(N+1) (660->1320). "slot == 2N+1" is
  `cmpeq 9` whose 5-bit field cannot hold 19: it becomes `cmpltu 18` (index > 2N, equivalent since indices are bounded). Compact
  5-bit `mvk .L` loop counts become compact 8-bit `mvk .S` (what the MK2 compiler emitted); where the S unit of the execute packet
  carries the table-address `mvk`, the count gets its own cycle ("split", MK2 order). Packet rewrites (hard sites H1..H14 in port8.py): c0037b8c (bnop 4->3 and
  the count after the mvkh), c003b628 (mvk/mv unit swap), c00367e4 (S1[N], S1[2N+1], S8[N], S8[2N+1] reset: register-indexed store),
  c0034bd0 (compact compare -> 32-bit, stw + compact Sbs7c bnop). H6..H10 in the engine core (slot + N+1), H11 the
  free-stream picker 0xc003b600 (local flag array: frame 24 -> 32 bytes as in the MK2), H12/H13 the decode-table and stream-table
  init loop counts (own cycle / filler nop -> second constant), H14 the S6 reset: the memset call goes through a 32-byte-aligned
  routine at 0xc0057c00 (0xff gap between DDR program sections, no constant points there) that also sets field +16 of entries
  10..19 to -1 (the stock code sets entries 0..9 with ten unrolled stores; the MK2 loops over 20).
* **Loop counts the alignment cannot pair** (Section F of the site list): the MK2 compiler unrolled several table loops x2, so their
  counts have no 1:1 counterpart. Found from the L2 dumps (entries past the stock count stay uninitialised: the free-stream picker
  then sees stream 0 as used and every stream index is one off, so presses do not locate). sploop trip count = ILC + ceil(4/ii)
  (checked on all pairs: S5 init ii=1 ILC 1 -> 5 entries, MK2 6 -> 10; stream table ii=7 ILC 12 -> 13, 22 -> 23; ...).
* **Per-slot status blocks**: shared block 0x11837ba0 = header (SH4 reads +32..+60/+88 every frame), live command/status words
  +224..+316 (+296/+308/+316 are DSP-written status the SH4 addresses), the per-slot block array at +320 (2N blocks x 132: bank 1
  = slots 0..N-1 at block slot, bank 2 = slots N+1..2N at block N+(slot-N-1); helper 0xc003b5ac, writers 0xc003a840.., state word
  at +128), then the SH4-written parameter tail +1376..+33864 (incl. a 15552-byte region at +17152) up to the top of L2. The tail
  cannot move and the DSP's .data (b14) sits right below the block (0x11837800, uploaded at DSP boot), so the array moves out:
  NEW_BANK (below), 18 blocks, bank 2 from block 9 (`bank_offset()`; 17 `mvk/addk` offsets become base-relative negatives,
  absolute 0x11837d60/0x11837f70 re-pointed). The SH4 reads five array fields through little-endian literals (0x11837d00/d40/d60,
  0x11837f10/f50; the MAIN app stores DSP addresses little-endian) - dsp_patch.py moves them too.
  **NEW_BANK = 0x1183ad20** (shared +12672..+15048, inside the unused region
  +11008..+16960 that the SH4 writes at boot and the DSP clears at init with memset(shared, 0, 33704) at 0xc003b4d4). The SH4
  reads the blocks in three ways, all handled in dsp_patch.py:
  1. block literals + bank-relative index * 0x84 (0x11837d00/d40/d60/f10/f50, six pool words);
  2. code regions that load the shared base 0x11837ba0 only to address block fields (base + 0x1a0..0x1c0 or 0x3b0/0x3d0 +
     idx * 0x84): FUN_08bebbe6 (pools 0x08bed75c, 0x08bed9e8, 0x08bedd70; bank 2 0x08bee2c0), FUN_08c103ba (0x08c1110c),
     FUN_08c1d5f0 (0x08c1d760) - their pool word is shifted by the block-0 / bank-2 displacement (d1 / d2 in `dsp_patch.py`);
  3. FUN_08c11d52 keeps the base on its stack also for the +300/+304 status words, so its two state reads are re-encoded in
     place: `mov #0x70,rN ; shll2` (+0x1c0) -> `mov #0x32,rN ; shll8` (+0x3200) at 0x08c12ca8/cb4 and 0x08c13a5e/a60 (NEW_BANK
     is chosen for exactly this).
  Found with the read census (CDJ_C6747_HPIRWATCH logs pc, pr and the word on the SH4 stack top = the caller of the generic
  reader FUN_08bf2bcc) and a static scan of all 48 functions that load the shared base (only the ones above add an offset in the
  array range). No SH4 read and no DSP write reaches the old array range; the SH4 reads the new blocks with the same
  values as stock.
* **Not N-dependent** (checked against the MK2): `mvk 600` (0xc003297c.., 0xc0035d98), `mvk 80` 0xc00460c8, `mvk 27` 0xc004666c,
  the command-code compares (op nibble 4/5/8/9), block-0 field offsets 296/308/316, the shared-block tail offsets.
* Emulator knob for the census: CDJ_C6747_HPIRWATCH=lo:hi[:max] ("HPIR" host-port reads); SH4 read/write census of the shared
  block: reads only +32..+60/+88, writes header/block 0/tail, never the array.
* **Two DSP segments in the MAIN app**: the DDR program at +0xe770 (0x5f000 bytes to 0xc0000000; code up to
  0xc004f160, more code at 0xc0050000..0xc0051e00 and 0xc0058000..0xc005a480 between 0xff padding, rodata after) and the
  L2-resident segment at +0x1010 (header at +0x1000 = {0x4010 size, 0, 0x11801da0, -0x1da0}; ISR and hot helpers, e.g. the
  per-frame stream-table updates at 0x11804a24 and the clear helper 0x11804440; data at its tail). The reset vector 0xc0000000
  branches into it. port8.py patches both (`SEGMENTS`); the alignment covers both (docs/dsp_align_700_mk2.txt). The engine
  core 0xc0000000..0xc0030000 holds many `slot + (N+1)` sites (bank-2 stream index) in compact 3-bit adds: see hard sites H6..H10.
* **Stream mapping** (stock -> port8): stock streams 0..3 -> 0..3, 4 -> 9, 5..8 -> 10..13, 9 -> 19; the new streams are
  uniformly initialised. After a track load S1, S2, S6, S8, S9, S11 equal stock entry for entry under this mapping.
* **Slots >= 4 (injected host-port commands; the stock main CPU registers only 1..3):** a set-cue for slot 5 is
  stored in the 9-slot tables (S6/S8 entry 5, cue 14450) and the activate reaches the slot-5 path. Two more missed sites came out
  of this (Section F): c003557c `cmpeq 4` (stream == N) and c004774c `add 5` (op-5 bank-2 stream = slot + N+1). A press on slot 5
  still does not locate: the decode entry for a slot (S11[slot], tested by the registration handler 0xc0047330 through
  0xc0038df0) is created only by the load-time walk (0xc0035e00 -> 0xc003bfc4 -> 0xc00398cc), which runs during the main CPU's
  load sequence (op 4 / op 5 / set-cue / registration activate for every slot). Injected after the load - playing or paused - the
  walk does not run for a new slot (stock does not create one either when slot 2 is re-set; it reuses the entry from the load).
  Slots 4..8 therefore need the main CPU to register them at load (SH4 un-reduce).
