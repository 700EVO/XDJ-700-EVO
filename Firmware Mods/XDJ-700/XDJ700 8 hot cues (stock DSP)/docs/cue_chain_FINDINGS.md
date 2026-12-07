# The hot cue chain: XDJ-700 vs XDJ-1000MK2

Static analysis of both firmwares (5 maps of the chain, a synthesis, the key claims re-derived from the binaries), then
checked in the emulator.

## One chain for USB AND LINK tracks

There is no separate "LINK cue service". For every track - this player's own USB as well as another player's over
LINK - the deck asks a database client task, which asks a dbserver (its own one for an own track) for the track's
extended cue list:

1. deck task `FUN_08d8dc90` (Tot_CueWaveGetTASK) -> `FUN_08d8fb98(0x0ba2a2c4, key)`: request cmd 0x3ff to DbCli_MBX
   (*0x09813c00), waits for the reply (id 0x13a5).
2. DB client task `FUN_08b7a984` -> dispatcher `FUN_08b90d64` (in dspcpu behind two Filter-stage hooks that pass 0x3ff
   through): reply = a DbCli_MPF block (8 x 0x1000, zeroed), case 0x3ff -> `FUN_08b79aec` (DbReqUsbSdCue_Ext); a
   nonzero return falls back to the non-Ext `FUN_08b77d58` -> `FUN_08b77fe8` (dbserver 0x2104, hot 1..3 only).
3. `FUN_08b79aec` sends dbserver 0x2b04 (response 0x4e02) to the player in the key; the server (`FUN_08d05c08`, the same
   code on the MK2: `FUN_094505f0`, only pool words differ) loads .DAT and .EXT and emits DAT memory, EXT memory, DAT
   hot, EXT hot - items with a PCO2 match carry a tail (comment, colour code, R, G, B).
4. `FUN_08b7a088` turns the list into a 14 x 0x38 table at reply + 0x70 (0x310): memory 0..9 (max 10, dedupe mask
   0xffff0003), hot 1..3 at entry hot + 10 (first one wins), **hot > 3 dropped** (0x08b7a57a); the walk stops once
   memory >= 10 and hot >= 3 (0x08b7a124..0x08b7a134, `mov #3` at 0x08b7a12c). It never reads the colour.
5. `FUN_08d8fb98` checks 0x13a5 and copies 0x310 bytes into the deck block 0x0ba2a2c4 (A..C = the three slots at
   0x0ba2a52c); the block is directly followed by DISC table B (0x0ba2a5d4, in use): it cannot grow in place.
6. The deck-list builder copies A..C into its hot cue list (our hc4 stub hooks it at 0x08d8e05a).

**Seen in the emulator (Bermuda from this player's USB):** the Ext handler runs with key 00 03 01 00 (player 0, USB);
the service sees hot 1..8 (D..H at 80338 .. 240339 ms) with all 8 rekordbox colours, the stock slots hold A..C. So the
stock 700 receives all 8 hot cues with colours for USB tracks too and throws D..H away.

## XDJ-1000MK2

The same chain, 8 wide: the deck sends 0x401 (reply 0x13a6); `DbReqUsbSdCue_Ext` builds an 18 x 100-byte table (memory
0..9, hot 1..8 at entry hot + 9, 0x708 bytes; record +0x60 colour code, +0x61..+0x63 R, G, B); the merge
`FUN_09299d5a` drops only hot > 8, first one wins, no early stop; the deck copies 0x708 bytes into its block 0x0da6137c
and its hot store holds 8 x 0x6c records. **This is why the MK2 takes A..C from the .DAT** (DAT hot comes first, first
one wins) **and the colours from the .EXT** (PCO2 tails) - confirmed on the MK2 emulator with a stick whose .DAT and
.EXT disagree.

## Our mod in this chain

The 8-cue model takes A..C from the stock slots, D..H and all colours from LINKEXT / LINKCOL for every track (own USB
and LINK). The DB client's cue service is patched to keep hot 1..8 and their colours in its reply, and the deck's cue
fetch copies them out in the deck task (section "Implemented", below). The deck's ANLZ cue block (ctx+0x1368, whichever
list was parsed last) is not read.

## Problems of the stock chain that the mod has to handle

1. **The stock writes the raw item's tail pointer `[r15+0xf8]` only for items with a tail** (0x08b7a1be..0x08b7a1dc). A
   hot cue without a PCO2 match (an older export, or .DAT and .EXT disagreeing) leaves a stale or uninitialised pointer
   there. A colour reader must take the raw record `@(0xf4,r15)` and use its tail only when rec + 0x34 != 0.
2. **Early stop**: with 10 or more memory cues (plus A..C), D..H are never parsed (they come last). 0x08b7a12c
   `mov #3` -> `mov #8` lifts it.
3. **Cross-task globals**: a store written in the DB client task and read later in the deck task can be paired with the
   wrong track by a save reply (0x404 / 0x405 / 0x407 parse) or a reply-id mismatch in between; the non-Ext fallback
   (`FUN_08b77fe8`, 4 callers incl. cmd 0x405 -> 0x13aa) never clears such a store (stale D..H).
4. Stock pattern: dropped records' comments (malloc'd) are never freed (hot > 3, duplicates, memory overflow).

## Design options

- **A** keep hooks in the DB client task that write cross-task globals, and fix problems 1-3 (~25 instructions).
- **B (chosen)** the MK2 idea in the 700's entry format: the service stores hot 4..8 into reply entries 14..18
  (reply + 0x380..+0x497, inside the zeroed 0x1000 block, past the 0x310 the deck copies; lk_memset marks them empty),
  colours to reply + 0x498..+0x4b7; one hook on the deck's memcpy pool word 0x08d8fdf0 (loaded only at 0x08d8fc5a,
  after the 0x13a5 check) copies those 0x138 bytes into LINKEXT + LINKCOL (contiguous). No stock object moves; one
  writer, in the same task as the readers, just before them; problems 2 and 3 are solved by construction.
- **C** widen the stock chain to 19 x 0x38 (deck block must move: 6 pool words, 2 stack-carried pointers, 5
  FUN_08d905ae callers fed by 3 builders) - a relocation of the kind that breaks the waveform; little gain over B
  because the 8-cue model owns the pads anyway.
- **D** literal MK2 port (100-byte records everywhere) - far too much work and not safe.

With B the same path serves USB tracks too: the stub takes A..C from the slots and D..H + colours from the reply for
every track, as the MK2 does, and does not read the ANLZ block for cues.

## Implemented: option B for USB and LINK

hc4.s / build_hc4.py (stage 2 of the Combined build; the 8 hot cue stock-DSP project shares the source):
- **lk_memset** (pool word 0x08b7a39c): the service's table memset (r6 0x310) also marks reply entries 14..18 empty
  (+0 = -1) and zeroes the 8 colour words at reply+0x498.
- **lk_colour** (record dispatch 0x08b7a540): bound 8; the colour of a hot cue 1..8 the stock is about to store
  (entry h + 10 still -1: first one wins, as the stock store and the MK2 merge) goes to reply+0x498 + (h-1)*4; the tail
  is read from the raw item (@(0xf4,r15); +0x34 tail size, +0x48 comment length, R at +0x4f + L); none for no tail, a
  tail too short for B, L > 0x200, RGB 0.
- **early stop** 0x08b7a12c `mov #3` -> `mov #8` (the server sends the .EXT's hot cues last).
- The drop at 0x08b7a57a is the stock's (it drops hot 9+).
- **lk_deck** (the deck cue fetch's memcpy pool word 0x08d8fdf0, loaded only at 0x08d8fc5a after the 0x13a5 check):
  copies reply entries 14..18 + the colour words into LINKEXT + LINKCOL in the deck task, right before the stub; keeps an
  entry only if it holds its own hot number 4..8 and a colour word only as 0x80RRGGBB (RGB != 0) - the non-Ext fallback
  builder FUN_08b77fe8 (older servers) stores at entry 10 + its raw hot# and does not run lk_memset.
- **stub**: for EVERY track A..C from the stock slots, D..H from LINKEXT, colours via col_link (LINKCOL -> COLCACHE, key =
  the deck's track record); the ANLZ cue block (ctx+0x1368) is not read.
- **get_colours** (HOT CUE COLOR stage, when chained before hc4): built without its ANLZ reader
  (`TW_COLOURS_FROM_LIST=1`), so it always shows COLCACHE (+ COLPEND); a reader would re-stamp COLCACHE from the block
  every frame. hc4 refuses a stage 1 that still has the reader.

Verifiers: verify_delete (static sites; lk_memset / lk_deck / lk_colour interpreter cases incl. first-wins, no tail
with a stale [0xf8], a zeroed stock L, the L bound, routing; the stub for every deck key with a real cue list in the
ANLZ block (ignored); the WHOLE stock service FUN_08b7a088 on a synthetic list with 12 memory cues, .DAT A..C without
tails, .EXT hot 1..9 with colours -> hot 1..8 kept, A..C from the .DAT, D..H colours, hot 9 dropped), verify_ident
(col_link), and the Tweaks verify_hotcue / verify_markers.

## Hot LOOPS on D..H, the loop pad look, REC booked from the record

- **Records.** The cue service's 0x38-byte record (FUN_08b7a088): +0 = hot << 16 | flags (bit 0 = a loop: raw item +6
  == 2; bit 1 = item +0x18 & 4; bit 2 = ms units: item +0xa == 1000), +4 start ms, +8 loop end ms, +0xc start
  half-frames, +0x10 loop end half-frames (FUN_08cfb754, exact), +0x14..+0x23 = item +0x24..+0x33, +0x24..+0x2f
  halfwords, +0x30 comment length (u16), +0x34 the comment buffer (malloc'd). The deck's builder FUN_08d2f142 (0x16 /
  0x17): +0x24 = hot | 0x10000 when +0 bit 0 | 0x40000000 when +0 bit 4; the 0x17's +0x28 = the loop end (from +8 through
  FUN_08cfbc2e for ms records, else +0x10), +0x34 / +0x40 = +0x18 / +0x20. The XDJ-1000MK2's twin FUN_0947a25c does
  exactly the same from its 100-byte record (flags at +0xc, loop end ms at +0x14).
- **D..H** are rebuilt by own8's o8_dlfill / o8_recfill. LINKEXT is the D..H full-record store (lk_deck at every cue
  fetch, rec_send after a REC, del_cue marks -1) and both copy a present cue's +0x00..+0x2f from it when it holds the
  model's hot number and ms (+0x30..+0x37 stay 0: the comment buffer is never shared or freed twice); else they build
  the model's plain record {hot << 16 | 4, ms, -1, hf}, no loop.
- **Loop bit** VAR_LOOPMASK (CAVE + 0xc) per letter; D..H bits only in P8 builds. ui_wrapper: lit + loop -> state 1 (MK2
  loop art + bar, coloured by the lookup like 3 / 4), held -> 5. The MK2's pad group has dedicated loop kids (6 loop, 7
  loop pressed, 8 loop faded; images 628 / 629 / 617 for A) and draws the cue colour over the pad from another node.
- **REC**: P8 rec_send books the record's own hot number (1..8, else nothing), VAR_RECLET cleared; stock-DSP
  rec_pump clears VAR_RECLET when FUN_08d39940 left the slot's pad state (0x0b6c3c64) not 5 / 6 (REC refused). A REC
  while a loop plays (FUN_08d3ba02() != 0) records a hot loop (pad state 6, record bit 0).
