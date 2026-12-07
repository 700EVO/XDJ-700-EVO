"""own8.py: every hot cue its own slot in the 700 deck, the way the XDJ-1000MK2 deck does it (route B / mk2core with the
8-hot-cues UI).  See docs/MK2_TRANSPLANT.md section 7.

The 700 deck (play control, 0x08d2e000..0x08d4f000) keeps its hot cue state per slot in small tables indexed by the
slot number (0 = the memory cue / CUE point, 1..3 = A..C), a 3-entry registration queue and a 3-entry cue list; the
MK2's deck has the same per-slot state for 9 slots (one 0x6c record per slot, 0x0d5adf68, and a 9-entry queue).  Here
the 700's tables move to 9-entry copies (the cue list and the queue to 8: they hold hot cues only), the loops and
range checks that stop at 3 run to 8, and the engine mirror shows the deck all 9 slots of both banks.  Then:
  load     the deck registers every hot cue of the track itself (its own queue, 0x7da -> 0x16 / 0x17), as the MK2 does;
           the cue list entries for D..H come from the 8-cue model (dl_fill, after hc4's cue-source hook):
           their full records from hc4's LINKEXT when it matches the model, so hot LOOPS on D..H stay loops
  press    every pad is a key of its own: the deck's 3-key step FUN_08d44186 (A / B / C bits of its key
           copy) is replaced by o8_kstep, the same rules over slots 1..8, fed by o8_keyon (hc4's tw_keybit: the pad's
           slot held while its touch lasts) and still by the stock A / B / C bits (MIDI)
  REC      hc4 records straight into the letter's own slot (its VAR_P8 = 1; FUN_08d39940 with slot letter + 1)
  jump     cmd 1 subcommand for D..H = the MK2's 10..14 (o8_sub + msg_copy; the 700 builder would send 8..12, and
           9 is the 700's own subcommand of another command)
  loops    the same for the loop cmd 1 builder FUN_08d2eb70 (BEAT LOOP pads, LOOP 1/2X / 2X, loop out),
           whose subcommand is the CURRENT hot cue + 4: o8_sub2 notes current + 6 for a current D..H, msg_copy puts
           it in (the stock builder would send 8 = no slot for D and 9 = the decks' position command for E, and F..H
           would act on D..F's loops)
  cmd 3    the cmd 3 builder FUN_08d2f500 (slot + 4) too: msg_copy maps 8..12 to 10..14 (msg_lines)
  CALL     HOT CUE AUTO LOAD off: a CALL (pre8 pe_jump's request) is registered by the deck
           task through the deck's own queue (o8_callstep: FUN_08d3880a / FUN_08d38696 -> 0x7da -> 0x4b4 -> 0x16 / 0x17,
           pad state 5 / 6 while it registers), as the MK2's FUN_09485138 does; the engine jumps on the pair alone (the
           MK2's single jump op), so nothing of ours presses it afterwards (a deferred press would send a second jump
           op and could overwrite a user's pending key).  Every CALL's slot stays watched until the deck task sees its
           end (CFLY / RK): a reply that
           stamped another track's id (it came after a browse load, which leaves the queue) or a slot dropped from the
           queue is emptied; a queue head without progress for ~3 s while the deck is idle takes the MK2's error path
           (FUN_08d387a8); requests wait while a carried pad's switch is pending and are taken all at once with
           interrupts masked; a cue list entry must name its slot (o8_dlfill writes +8 last); the deck's slip release
           (0x0b6c3e7c / 0x0b6c3e80 -> FUN_08d2fab0) precedes a head start, as in FUN_08d3974a and the MK2's FUN_09485138
  CUE      the XDJ-1000MK2's PLAY MODE SINGLE rule: FUN_08d37952 -> o8_cue0 (a slot 0 of another track is
           no CUE point for the four CUE gates in SINGLE, so CUE after a carried switch does not switch back)
  stick    (P8) the deck processor's track record cache keeps hot 1..8 (19 cue entries a record, moved to
           NEWREC), its record path and the hot cue record task (USB writes) handle hot 4..8 themselves (hx_cue,
           hx_stage, o8_twait, o8_tslot); hc4 writes / deletes with the letter's own number
The RAM word 'rsvd0' (VARS) is a spare word kept in its place (no code refers to it), so vsub .. p8key1 do not move and
an stg8 overrun still lands on a spare word (verify_own8: no aligned word of the image holds its address).
Tables (stock address, entries -> here):
  0x0b6c3c64 pad state [4] (1 cue, 2 loop cue, 5 / 6 being registered)   0x0b6c3c74 loop state [4]
  0x0b6c3c84 link-track state [4]    0x0b6c3c94 registration queue [3]   0x0b6c3d58 cue / loop info [4] x 0x2c
  0x0b6c42cc track id [4] x 8        0x0b310490 [4]                       0x0ba14ae8 [3] x 0x10 (index slot - 1)
  0x0b6c4118 the deck's cue list [3] x 0x40 (index slot - 1)
  engine mirror: slot records 2 banks x 4 x 0x68 (0x09d2478c / 0x09d2492c), array B 2 x 4 x 0x44 (0x09d24af4 / 0x09d24c04)
  -> 2 x 9 each, filled from the MK2 context by o8_mirror on every mirror_sync.  Every code
  literal into the 4-slot arrays points at the 9-slot copies and nothing else addresses them (verify_own8: no literal /
  aligned word in the image points into them, no context-base load followed by their offsets), so mirror_sync no longer
  copies them (layout() clears ctxmap.OLD4): 131 words core -> deck instead of 475, as the MK2's deck, which reads its
  engine's 9-slot records directly.  MK2CORE_MIRROR_FILL=1 (DEBUG, no make.sh passes it): o8_fill writes
  0xA5 over the 4-slot arrays after every mirror_sync, so a reader that was missed shows up."""
import os, struct, sys
import ctxmap

# DEBUG: MK2CORE_MIRROR_FILL=1 -> mirror_sync ends with o8_fill (the 4-slot records + array B
# = 0xA5A5A5A5).  Named MK2CORE_* so the Combined make.sh's MANIFEST / source stamp record it if it is ever set.
MIRROR_FILL = os.environ.get('MK2CORE_MIRROR_FILL') == '1'
FILL_WORD = 0xa5a5a5a5

# P8: the deck processor's track record cache keeps hot cues 1..8 in its own cue table (entries 11..18), the record
# task stages and writes slots 0..7, the processor's record path handles hot 4..8 (no "hot 3" + letter rewrite, no
# forced delete check).
CACHE, NREC, OLDSZ, NEWSZ = 0x0ba201b0, 20, 0x6c0, 0x7d8      # 20 records; 14 -> 19 cue entries of 0x38 each
NEWREC = 0x09530000                                             # free RAM (phase meter ends 0x09530000, PWV7 copy 0x09540000)
assert NEWREC + NREC * NEWSZ <= 0x09540000, 'NEWREC runs into the PWV7 copy (Colored Waveforms BUF7)'
STAGE = 0x0ba2c0b0                                              # the record task's staging: slot x 0x40 = {key, entry}

# (stock base, stock size, name, new size)
RANGES = [(0x0b6c3c64, 4 * 4, 'pad', 9 * 4), (0x0b6c3c74, 4 * 4, 'loop', 9 * 4), (0x0b6c3c84, 4 * 4, 'st', 9 * 4),
          (0x0b6c3c94, 3 * 4, 'q', 8 * 4), (0x0b6c3d58, 4 * 0x2c, 'li', 9 * 0x2c), (0x0b6c42cc, 4 * 8, 'tid', 9 * 8),
          (0x0b310490, 4 * 4, 'w', 9 * 4), (0x0ba14ae8, 3 * 0x10, 'r', 8 * 0x10), (0x0b6c4118, 3 * 0x40, 'dl', 8 * 0x40),
          (0x09d2478c, 4 * 0x68, 'mra', 9 * 0x68), (0x09d2492c, 4 * 0x68, 'mrb', 9 * 0x68),
          (0x09d24af4, 4 * 0x44, 'mba', 9 * 0x44), (0x09d24c04, 4 * 0x44, 'mbb', 9 * 0x44),
          # P8: hot 4..8's staging slots (record task slots 3..7): an area of their own, size 0 on the stock side = no
          # literal moved.  The stock staging stays where it is: it is a 0x108-byte block (3 slots + the task's busy
          # words at +0xc0 / +0xc8 / +0xd0, cleared together by the task) and three stock functions read the busy word
          # as base + 0xc0 (0x08d528b2, 0x08d7e1d4, 0x08d7e6aa), so moving the base would split them from it.
          (STAGE, 0, 'stg8', 5 * 0x40)]
VARS = ['rsvd0', 'vsub', 'k8keys', 'k8prev', 'k8reg', 'k8fresh', 'p8key0', 'p8key1']   # (rsvd0: a spare word)
DESC = 0x0b6c41e4                                   # the deck's track descriptor (+0 = media / track type / ...)
FPM = 0xffe7ffff                                    # the deck's FPSCR mask after calls
# stock deck functions
F_PRESS, F_REC, F_ISCUE, F_RELEASE = 0x08d391e6, 0x08d39940, 0x08d3858c, 0x08d39696
F_PENDING, F_OTHERTRK, F_CLR, F_IDCMP = 0x08d3857a, 0x08d37952, 0x08d379ac, 0x08cfb37e
F_QADD, F_QSTART = 0x08d3880a, 0x08d38696          # (o8_callstep) the deck's queue add (8 wide here) / head start
# (o8_callstep) the deck's queued-slots clear FUN_08d387a8 (every queued slot's pad / loop state 0, the
# queue cleared: the watchdog's error path; a stock leaf, 8 entries here), its sub-9 cmd 1 builder FUN_08d2fab0 (the slip
# release before a head start, as FUN_08d3974a 0x08d398ee..); words: the LINK reload pending 0x0b31046c (FUN_08d3abe8 ->
# the engine's reply runs FUN_08d37c3a), player state 0x0b6c4264, SLIP on 0x0b6c3e7c (+4 the slip action 0x0b6c3e80, +8
# 0x0b6c3e84; MK2 0x0d5ae8dc / e4 / e8), the deck flag 0x0b6c4274, 0x0b310458 (+4 set after the release)
F_QERR, F_SUB9 = 0x08d387a8, 0x08d2fab0
LINKRL, PSTATE, SLIPON, DFLAG, W458 = 0x0b31046c, 0x0b6c4264, 0x0b6c3e7c, 0x0b6c4274, 0x0b310458


def layout(rc):
    # called by transplant.py only for an own8 build, before it asks ctxmap for the mirror
    # pairs: the 4-slot records / array B are read through the 9-slot copies (RANGES mra / mrb / mba / mbb) only
    ctxmap.OLD4 = False
    ram = {}
    for lo, n, name, nn in RANGES:
        rc = (rc + 15) & ~15
        ram[name] = rc
        rc += nn
    rc = (rc + 15) & ~15
    for v in VARS:
        ram[v] = rc
        rc += 4
    return ram, (rc + 15) & ~15


def remap(ram, v):
    """the new address of the stock address v, or None"""
    for lo, n, name, nn in RANGES:
        if lo <= v < lo + n:
            return ram[name] + (v - lo)
    return None


# ------------------------------------------------------------------ in-place patches of the stock deck
# (address, stock halfword, new halfword)
IMM = [
    (0x08d38f9c, 0xe203, 0xe208),   # press gate FUN_08d38f8e: slot 1..3 -> 1..8
    (0x08d38814, 0xe204, 0xe209),   # queue add FUN_08d3880a: slot < 4 -> < 9
    (0x08d3881a, 0xe403, 0xe408),   #   its 3 entries -> 8
    (0x08d38e9c, 0xea04, 0xea09),   # load check FUN_08d38e80: slots 1..3 -> 1..8 (also its inline queue add's range)
    (0x08d38f24, 0xe503, 0xe508),   #   inline queue add: 3 entries -> 8
    (0x08d384e8, 0xe603, 0xe608),   # FUN_08d384e0: clear loop state 1..3 -> 1..8
    (0x08d38744, 0xe603, 0xe608),   # FUN_08d38744: clear the queue
    (0x08d387ce, 0xe103, 0xe108),   # FUN_08d387cc: the queued slots' states
    (0x08d387ec, 0xe203, 0xe208),   #   loop state 1..3 -> 1..8
    (0x08d38922, 0xe103, 0xe108),   # FUN_08d388dc: the same two
    (0x08d38940, 0xe203, 0xe208),
    (0x08d38998, 0xe603, 0xe608),   # FUN_08d38962: clear loop state 1..3
    (0x08d38aec, 0xed03, 0xed08),   # FUN_08d38ab2: re-check slots 1..3 -> 1..8
    (0x08d38b0e, 0x6643, 0xe604),   #   its scan in pairs: 1 pair (+1) -> 4 pairs
    (0x08d38b38, 0xe204, 0xe209),   #   the odd slot after the pairs: < 4 -> < 9
    (0x08d38a88, 0xec04, 0xec09),   # FUN_08d38a7c: "a slot needs registering": 1..3 -> 1..8
    (0x08d385d0, 0xeb04, 0xeb09),   # registration reply FUN_08d385b4: slots 1..3 -> 1..8
    (0x08d37a80, 0x6ac3, 0xea09),   # REC reply FUN_08d37a64: slots 1..3 -> 1..8 (bound = 9, not the offset 4)
    (0x08d37a82, 0x60d3, 0xa00d),   #   slot -> slot (was 1..3 -> 1..3, else 0): bra 0x08d37aa0 ...
    (0x08d37a84, 0x8801, 0x6ed3),   #   ... mov r13,r14 (delay slot)
    (0x08d397e0, 0xe204, 0xe209),   # loop cue press FUN_08d3974a: queue add range
    (0x08d397e6, 0xe403, 0xe408),   #   queue entries
    (0x08d398a8, 0xe403, 0xe408),   #   link states of the other slots 1..3 -> 1..8
    (0x08d3998e, 0xe103, 0xe108),   # REC FUN_08d39940: the other slots 1..3 -> 1..8
    (0x08d30d3e, 0xe703, 0xe708),   # registration post FUN_08d30d22: slot > 3 -> slot - 3; now > 8
    (0x08d83312, 0xe804, 0xe809),   # FUN_08d832f6: "a slot holds a cue of this track": 0..3 -> 0..8
    (0x08d38512, 0xe603, 0xe608),   # FUN_08d38512 (Ghidra misses it): clear loop state 1..3 -> 1..8
    (0x08d38524, 0xe603, 0xe608),   # FUN_08d38524: clear link state 1..3 -> 1..8
    (0x08d387a8, 0xe403, 0xe408),   # FUN_08d387a8: the queued slots' states, 3 entries -> 8
    (0x08d4ca88, 0xe503, 0xe508),   # FUN_08d4ca34: the per-slot timers 0x0b310490[1..3] -> [1..8]
    (0x08d4b0bc, 0xe204, 0xe209),   # FUN_08d4b0bc, the current hot cue setter: slot < 4 -> < 9
    (0x08d3c2de, 0xe204, 0xe209),   # FUN_08d3c2d4(slot, slot): both < 4 -> < 9
    # the deck processor's cue request 0x7da (the deck's registration round trip: 0x7da -> processor -> 0x4b4 with the
    # cue entry unchanged -> the deck's registration FUN_08d37c3a): FUN_08d92d04 marks its track record (+0x20 = the cue
    # table index, 11..13 / 100..102, read only by two GUI functions that skip -1) for hot 1..3 and calls the CmnErr
    # handler FUN_08cfc7cc for any other hot - which never returns (the processor task stops; the load never ends).
    # Hot 4..8 now leave the mark unset (-1) and go on.
    (0x08d932b6, 0xa00c, 0xa014),   #   bra error 0x30b -> bra the join after the marks
    (0x08d93356, 0xa00c, 0xa014),   #   bra error 0x30d -> bra the join
]
# FUN_08d38bec (the cue list entry of a slot, for the load check): 1 -> 0, 2 -> 1, 3 -> 2, else none; now 1..8 -> slot - 1
BLOCKS = [
    (0x08d38bf8, [0x6043, 0x8801, 0x8d07, 0x6e43, 0x60e3, 0x8802, 0x8905, 0x8803],
     [0x6e43,          # mov r4,r14
      0x6243,          # mov r4,r2
      0x72ff,          # add #-1,r2
      0xe108,          # mov #8,r1
      0x3212,          # cmp/hs r1,r2
      0x8b1e,          # bf 0x08d38c42   (r2 = slot - 1)
      0xa134,          # bra 0x08d38e70  (return 0)
      0x0009]),
    # FUN_08d38bae: "loop state of slots 1..3 all 0 / 1 / 2 -> REC mode word 0" -> slots 1..8 (a loop)
    (0x08d38bb8, [0x5061, 0x2008, 0x8903, 0x8801, 0x8901, 0x8802, 0x8b10, 0x5062, 0x2008, 0x8903, 0x8801],
     [0xe108,          # mov #8,r1
      0xe202,          # mov #2,r2
      0x7604,          # lp: add #4,r6
      0x6062,          # mov.l @r6,r0
      0x3026,          # cmp/hi r2,r0
      0x8911,          # bt 0x08d38be8 (rts)
      0x4110,          # dt r1
      0x8bf9,          # bf lp
      0xe200,          # mov #0,r2
      0x000b,          # rts
      0x2522]),        # mov.l r2,@r5
    # FUN_08d37930: 1 -> 1, 2 -> 2, 3 -> 3, else 0; now 1..8 -> itself
    (0x08d37932, [0x8801, 0x8d06, 0xe200, 0x8802, 0x8905, 0x8803, 0x8905, 0xa005],
     [0x70ff,          # add #-1,r0
      0xe208,          # mov #8,r2
      0x3022,          # cmp/hs r2,r0
      0x8901,          # bt +1
      0x000b,          # rts
      0x6043,          # mov r4,r0
      0x000b,          # rts
      0xe000]),        # mov #0,r0
]
# calls into cave routines from the middle of a stock function: (address, stock halfwords, new halfwords, the label
# whose address goes into the literal word at the end)
CALLS = [
    # FUN_08d32cf2: "slot 1..3 holds a cue of this track" (unrolled) -> o8_any8 over 1..8; 0 -> 0x08d32d90, 1 -> de0
    (0x08d32d1e, [0xd52d, 0x450b, 0xe401, 0x026a, 0x2008, 0xd129, 0x2219, 0x8d0a],
     [0xd103, 0x410b, 0x0009, 0x2008, 0x8933, 0xa05a, 0x0009], 0x08d32d2c, 'o8_any8'),
    # FUN_08d4b0d0: "slot 1..3 is being registered for this track" (unrolled) -> o8_anypend8, its result returned
    (0x08d4b100, [0xd573, 0x450b, 0xe401, 0x026a, 0x2008, 0xd16e],
     [0xd102, 0x410b, 0x0009, 0x4f26, 0x000b, 0x0009], 0x08d4b10c, 'o8_anypend8'),
]
# whole functions replaced by cave routines: (entry, its first halfwords, label)
ENTRY = [(0x08d38848, [0xe701, 0x3473, 0x8f2b, 0x6143], 'o8_qrem'),      # queue remove (3 entries, shift by 2)
         (0x08d3837a, [0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22], 'o8_r837a'),   # track check 0..3, unrolled
         (0x08d38536, [0x2fd6, 0x2fe6, 0x4f22, 0xdd8c], 'o8_r8536'),   # clear 1..3, unrolled
         # the deck's hot cue key step (3 keys: A / B / C) -> o8_kstep (8 keys, the same rules)
         (0x08d44186, [0x2fd6, 0x2fe6, 0x4f22, 0xd672, 0x6062], 'o8_kstep'),
         # The XDJ-1000MK2's PLAY MODE SINGLE rule for CUE: FUN_08d37952(slot): "tid[slot] is on
         # this track's device" -> o8_cue0 (the same answer; for slot 0 from the four CUE gates also the MK2's full-key
         # check in SINGLE).  The stub + its literal cover the first 5 halfwords; the rest of the leaf stays, unused.
         (0x08d37952, [0x7ff8, 0xd22a, 0x4408, 0xd72a, 0x4400], 'o8_cue0')]
# o8_cue0: the four CUE gates, by their return address after `bsr FUN_08d37952` (r4 = 0): FUN_08d377d4 (the "CUE point
# valid" query, ~30 callers = the MK2's FUN_0948291c), FUN_08d38022 / FUN_08d3809a / FUN_08d38152 (back cue / CUE while
# playing: the check inlined, = the MK2's back cue FUN_094830e6 -> FUN_0948291c).  The fifth bsr (0x08d37aa0) and every
# jsr caller keep the stock answer, as the MK2's direct FUN_09482c8a users do.
CUE0_PR = (0x08d377e2, 0x08d38030, 0x08d380a8, 0x08d3818c)
PLAYMODE = 0x0a8be5c4                                  # PLAY MODE (0 CONTINUE / 1 SINGLE): getter FUN_08cf4488 = MK2 FUN_0943e678
F_KCUR, F_KOLD, KREC_MODE, KCURHC, REGION = 0x0b6c40b8, 0x0b6c40e4, 0x0b6c42ec, 0x0b6c41dc, 0x0c0e75bc
# prologue hooks: (entry, displaced halfwords, label; the routine re-does them and resumes after them).  (P8: the
# processor takes hot 4..8 itself, so the deck -> processor poster 0x08d31618 keeps its stock prologue: no o8_post.)
HOOKS = [(0x08d2fb6c, [0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], 'o8_sub'),    # cmd 1 builder (hot cue press)
         # the loop cmd 1 builder (BEAT LOOP pads, LOOP 1/2X / 2X, loop out): its subcommand is the CURRENT
         # hot cue + 4 (0x0b6c41dc via FUN_08d4b0ca, 2 for 0): D..H sent 8..12 to the MK2 core, which reads 10..14
         (0x08d2eb70, [0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], 'o8_sub2')]
# P8 in-place patches of the processor / record task / record cache: (address, stock halfwords, new halfwords)
P8_IMM = [
    # record size 0x6c0 (mov #7 / shll8 / add #-64) -> 0x7d8 (mov #8 / shll8 / add #-40), in every function that steps
    # through the 20 records (reset FUN_08d90110, alloc FUN_08d90262, find FUN_08d902f8, get FUN_08d906b0, FUN_08d907e4)
    (0x08d9011a, [0xec07], [0xec08]), (0x08d90122, [0x7cc0], [0x7cd8]),
    (0x08d9028c, [0xe807], [0xe808]), (0x08d90298, [0x78c0], [0x78d8]),
    (0x08d90334, [0xe207], [0xe208]), (0x08d90338, [0x72c0], [0x72d8]),
    (0x08d90344, [0xe107], [0xe108]), (0x08d90348, [0x71c0], [0x71d8]),
    (0x08d906c8, [0xe807], [0xe808]), (0x08d906d4, [0x78c0], [0x78d8]),
    (0x08d907fc, [0xea07], [0xea08]), (0x08d90806, [0x7ac0], [0x7ad8]),
    (0x08d90786, [0xe207], [0xe208]), (0x08d9078a, [0x72c0], [0x72d8]),   # FUN_08d9074a (no caller in the stock app,
    (0x08d90796, [0xe107], [0xe108]), (0x08d9079c, [0x71c0], [0x71d8]),   # kept consistent): its two record strides
    # the GUI's record lookup FUN_08dc7c1a (via FUN_08d9050e): the buffer word / size at +0x6b8 / +0x6bc -> +0x7d0 / +0x7d4
    # (a missed user gives no waveform at all: the GUI would read hot cue D's entry as the buffer)
    (0x08dc7ca8, [0xe007], [0xe008]), (0x08dc7cac, [0x70b8], [0x70d0]),
    # the two words after the cue table, +0x6b8 (a buffer pointer) / +0x6bc, move to +0x7d0 / +0x7d4 (record init
    # FUN_08d90144, FUN_08d907e4; 0x700 - 72 -> 0x800 - 48).  FUN_08d907e4 derives its CmnErr code 0x734 from the
    # offset (+124): it becomes 0x84c (a stale-pointer report only)
    (0x08d901ac, [0xe007], [0xe008]), (0x08d901b2, [0x70b8], [0x70d0]),
    (0x08d901c6, [0xe007], [0xe008]), (0x08d901ce, [0x70b8], [0x70d0]),
    (0x08d901d8, [0xe007], [0xe008]), (0x08d901de, [0x70b8], [0x70d0]),
    (0x08d901e2, [0xe007], [0xe008]), (0x08d901e8, [0x70bc], [0x70d4]),
    (0x08d90880, [0xe007], [0xe008]), (0x08d90886, [0x70b8], [0x70d0]),
    (0x08d9089e, [0xe007], [0xe008]), (0x08d908a4, [0x70b8], [0x70d0]),
    (0x08d908c0, [0xe007], [0xe008]), (0x08d908c6, [0x70b8], [0x70d0]),
    (0x08d908fe, [0xe007], [0xe008]), (0x08d9090a, [0x70b8], [0x70d0]),
    (0x08d9015c, [0xee0e], [0xee13]),   # record init: its cue entries 14 -> 19
    (0x08d93ffe, [0xe20e], [0xe213]),   # FUN_08d93fc6 (delete: "the record holds the cue"): index 10 + hot < 14 -> < 19
    # the processor's record path (USB): the cue table write 1 / 2 / 3 -> hot 3..8 via hx_cue (the hot-3 block's place)
    (0x08d80d44, [0x8803, 0x895e], [0xa05f, 0x0009]),   # cmp/eq #3 ; bt 0x08d80e06 -> bra 0x08d80e06 ; nop
]
# P8 pool words: (address, stock value, new value or label)
P8_LITS = [(0x08d903ac, CACHE, NEWREC),          # reset / alloc / find
           (0x08d9093c, CACHE, NEWREC),          # get / FUN_08d907e4
           (0x08d8f66c, 0x08d90144, 'o8_recinit'),   # the cache init's per-record init (its base word is shared)
           (0x08d906ac, 0x08e1d2e0, 'o8_tblcopy'),   # FUN_08d905ae's copy of the 14-entry cue table
           (0x08d90bd0, 0x08e00ce8, 'o8_twait')]     # the record task's event wait
# P8 stubs (mov.l @(lit),r1 ; jmp @r1): (address, stock halfwords covered, label)
P8_STUBS = [(0x08d80e06, [0xe107, 0xe068, 0x4118, 0xd736, 0x7180], 'hx_cue'),     # the hot-3 cue table write
            (0x08d80dc2, [0x8803, 0x8b01, 0xa09f, 0x0009, 0xa0cd], 'hx_stage'),  # the staging dispatch 3 / else
            (0x08d90d64, [0xd160, 0xe508, 0x4518, 0x64e3, 0x410b, 0x750c], 'o8_tslot')]   # FUN_08d90b6c else (0x80c)


def _entry_stub(e):
    """mov.l @(lit),r0 ; jmp @r0 ; nop [; nop] ; .long -> (halfwords, literal address)"""
    lit = ((e + 4) & ~3) + 4 if (e & 2) == 0 else (e & ~3) + 8
    disp = (lit - ((e & ~3) + 4)) // 4
    hw = [0xd000 | disp, 0x402b, 0x0009]
    while e + 2 * len(hw) < lit:
        hw.append(0x0009)
    return hw, lit


# ------------------------------------------------------------------ gated hot cues
# The CDJ-3000X's GATE: with the GATE button on (the Beat Jump stage 3b's VAR_GATE, BJR_GATE=1, HOT CUE mode) and the
# deck paused, holding a hot cue pad plays from it, releasing it stops and returns to it; PLAY while holding keeps it
# playing (latch); a deck already playing keeps the normal hot cue.  No new engine command: the press is the stock one
# (FUN_08d391e6: jump + play), the release is the stock CUE release's back-cue path (FUN_08d38022's body: the deck's
# stop FUN_08d37894, then the cmd 3 builder FUN_08d2f500) with the gate's hot cue as its slot (FUN_08d3fcec sends cmd 3
# for the current hot cue the same way; own8's msg_lines carry slots 4..8).  The session (G_STATE):
#   0 none; 1 armed by a press from pause; 2 the deck plays (seen in the key step).
#   arm (o8_garm, before the key step's press of slot s): GATE on, a track (state not 0 / 0xb), not playing (the stock
#     press's own test: state 3 / 4 / 8 and the pause byte 0x0b6c4282 clear), pad s a cue or a loop cue (pad state 1 / 2;
#     registering / empty pads stay normal), its cue of this track (FUN_08d37952(s) == 0), no CUE lock (FUN_08d4b0d0)
#     -> G_STATE 1, G_SLOT s.  In a session a cue / loop pad's press moves G_SLOT to it, any other pad's press ends it.
#   Loops: a loop pad held from pause plays its loop (the stock press, as on the CDJ-3000X); its release is the same back-cue: stop, back
#     to the loop's start (the slot's point), the loop kept on the pad (the stock back-cue's own loop branch, GLOOPF).
#   step (o8_gstep, every key step before the change test): no track / a load -> 0; 1 and playing -> 2; 2 and not
#     playing (CUE, the track's end, a stop) -> 0; while a session runs and no hot cue key is held: the engine free
#     (0x0b310424 != 0xff) -> the back-cue to G_SLOT, G_STATE 0, the step ends (the stock release FUN_08d39696 skipped);
#     busy -> the step ends and the next one tries again.
#   PLAY (g_playA..D, the Tweaks stage GATE CUE's - Tweaks src/build_gate.py, Combined s15i - on the
#     same G_STATE; own8 asserts them in place: every PLAY handler a deck state that counts as playing reaches - the deck state switch at
#     0x08d4be10 sends state 3 / 5 to FUN_08d4af30 (its two PLAY handler pool words 0x08d4b05c / 060), state 4 (a
#     loop) to FUN_08d4ae2e (pool 0x08d4af24 = FUN_08d48458), state 8 to FUN_08d4ad54 (pool 0x08d4aefc =
#     FUN_08d486d6); a gated loop paused with PLAY goes through FUN_08d48458, hence g_playC / D): a session (1 / 2) and
#     PLAY down -> G_STATE 3 (latched), PLAY consumed (the deck plays on); 3 and PLAY down -> consumed; 3 and PLAY up ->
#     0, then the stock handler; 0 -> the stock handler, registers untouched.  The key step treats 3 as no session (the
#     normal hot cue rules, so the release is the stock one) and sets 0 once PLAY is up.
GATE_PLAY_POOLS = [(0x08d4b05c, 0x08d47b4c, 'g_playA'), (0x08d4b060, 0x08d47db0, 'g_playB'),
                   (0x08d4af24, 0x08d48458, 'g_playC'), (0x08d4aefc, 0x08d486d6, 'g_playD')]
GPAUSE, GBUSY, GLOOPF, G4D0, G270, G283 = 0x0b6c4282, 0x0b310424, 0x0b6c41e0, 0x0b3104d0, 0x0b6c4270, 0x0b6c4283
F_BACKSTOP, F_CMD3, F_CUELOCK = 0x08d37894, 0x08d2f500, 0x08d4b0d0


def gate_routines(ram, gate):
    """o8_garm / o8_gstep (called from o8_kstep); the PLAY wrappers g_playA..D are the Tweaks stage GATE CUE's (s15i)"""
    fp = ['sts fpscr,r1', 'mov.l L_gfpm,r2', 'and r2,r1', 'lds r1,fpscr']
    L = ['.align 2', 'o8_garm:', 'sts.l pr,@-r15', 'mov.l L_gst,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt ga_idle',
         # in a session: a cue pad's press moves the return point to it, any other pad's ends the session
         'mov r8,r0', 'shll2 r0', 'mov.l L_gpad,r2', 'mov.l @(r0,r2),r0', 'add #-1,r0', 'mov #1,r2', 'cmp/hi r2,r0',
         'bt ga_end',
         'mov.l L_gslot,r2', 'bra ga_ret', 'mov.l r8,@r2',
         'ga_end:', 'mov #0,r0', 'bra ga_ret', 'mov.l r0,@r1',
         'ga_idle:', 'mov.l L_gvar,r1', 'mov.l @r1,r0', 'tst #1,r0', 'bt ga_ret',
         'mov.l L_gps,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt ga_ret', 'cmp/eq #11,r0', 'bt ga_ret',
         'cmp/eq #3,r0', 'bt ga_pl', 'cmp/eq #4,r0', 'bt ga_pl', 'cmp/eq #8,r0', 'bf ga_np',
         'ga_pl:', 'mov.l L_gpz,r1', 'mov.b @r1,r0', 'tst r0,r0', 'bt ga_ret',     # playing: the normal hot cue
         'ga_np:', 'mov r8,r0', 'shll2 r0', 'mov.l L_gpad,r2', 'mov.l @(r0,r2),r0', 'add #-1,r0', 'mov #1,r2',
         'cmp/hi r2,r0', 'bt ga_ret',                                   # pad state 1 (cue) / 2 (loop cue) only
         'mov r8,r4'] + fp + ['mov.l L_gothr,r1', 'jsr @r1', 'nop'] + fp + ['tst r0,r0', 'bf ga_ret',
         'mov.l L_glock,r1', 'jsr @r1', 'nop'] + fp + ['tst r0,r0', 'bf ga_ret',
         'mov.l L_gslot,r1', 'mov.l r8,@r1', 'mov.l L_gst,r1', 'mov #1,r0', 'mov.l r0,@r1',
         'ga_ret:', 'lds.l @r15+,pr', 'rts', 'nop',
         # o8_gstep(r10 = the key step's current key bits) -> r0 = 1: the step ends here
         '.align 2', 'o8_gstep:', 'mov.l L_gst,r1', 'mov.l @r1,r3', 'tst r3,r3', 'bt gs_no',
         # 3 = latched by PLAY: the normal key step; back to 0 once PLAY is up (the handlers may not run again)
         'mov r3,r0', 'cmp/eq #3,r0', 'bf gs_s', 'mov.l L_gkcur,r2', 'mov #0x23,r0', 'mov.b @(r0,r2),r0', 'tst #4,r0',
         'bf gs_no', 'bra gs_end', 'nop',
         'gs_s:',
         'mov.l L_gps,r2', 'mov.l @r2,r0', 'tst r0,r0', 'bt gs_end', 'cmp/eq #11,r0', 'bt gs_end',
         'mov #0,r2', 'cmp/eq #3,r0', 'bt gs_p', 'cmp/eq #4,r0', 'bt gs_p', 'cmp/eq #8,r0', 'bf gs_q',
         'gs_p:', 'mov.l L_gpz,r4', 'mov.b @r4,r0', 'tst r0,r0', 'movt r2',
         'gs_q:', 'mov r3,r0', 'cmp/eq #1,r0', 'bf gs_2', 'tst r2,r2', 'bt gs_k', 'mov #2,r0', 'bra gs_k',
         'mov.l r0,@r1',
         'gs_2:', 'tst r2,r2', 'bt gs_end',
         'gs_k:', 'mov r10,r0', 'shlr r0', 'tst r0,r0', 'bf gs_no',             # a hot cue key still held
         'mov.l L_gbusy,r2', 'mov.b @r2,r0', 'cmp/eq #-1,r0', 'bt gs_yes',       # the engine busy: the next step
         'sts.l pr,@-r15', 'mov.l L_glf,r2', 'mov.l @r2,r0', 'cmp/eq #1,r0', 'bf gs_s1',
         'mov.l L_g4d0,r2', 'mov.l @r2,r0', 'mov.l L_g270,r2', 'mov.l r0,@r2',
         'gs_s1:', 'mov.l L_g283,r2', 'mov #0,r0', 'mov.b r0,@r2'] + fp + [
         'mov.l L_gstop,r1', 'jsr @r1', 'nop'] + fp + [
         'mov.l L_gslot,r1', 'mov.l @r1,r4', 'mov #1,r5', 'mov.l L_gdfl,r1', 'mov.l @r1,r6',
         'mov.l L_gcmd3,r1', 'jsr @r1', 'nop'] + fp + [
         'mov.l L_gst,r1', 'mov #0,r0', 'mov.l r0,@r1', 'lds.l @r15+,pr',
         'gs_yes:', 'rts', 'mov #1,r0',
         'gs_end:', 'mov #0,r0', 'mov.l r0,@r1',
         'gs_no:', 'rts', 'mov #0,r0',
         '.align 4',
         'L_gst: .long %#x' % gate['G_STATE'], 'L_gslot: .long %#x' % gate['G_SLOT'],
         'L_gvar: .long %#x' % gate['VAR_GATE'], 'L_gpad: .long %#x' % ram['pad'], 'L_gps: .long %#x' % PSTATE,
         'L_gpz: .long %#x' % GPAUSE, 'L_gfpm: .long %#x' % FPM, 'L_gothr: .long %#x' % F_OTHERTRK,
         'L_glock: .long %#x' % F_CUELOCK, 'L_gbusy: .long %#x' % GBUSY, 'L_glf: .long %#x' % GLOOPF,
         'L_g4d0: .long %#x' % G4D0, 'L_g270: .long %#x' % G270, 'L_g283: .long %#x' % G283,
         'L_gstop: .long %#x' % F_BACKSTOP, 'L_gdfl: .long %#x' % DFLAG, 'L_gcmd3: .long %#x' % F_CMD3,
         'L_gkcur: .long %#x' % F_KCUR]
    return L


def routines(ram, hs, p8=None, co=None, gate=None):
    """the cave routines (transplant.py's shim area).  hs = the 8 hot cue stage's symbols; p8 = pre8's state block (the
    CALL request / pending press words, o8_callstep / o8_sub / o8_kstep); co = pre8's carry-over state block (o8_keyon);
    gate = the Beat Jump stage 3b's gate words (gated hot cues: o8_garm / o8_gstep in o8_kstep; PLAY latch = Tweaks s15i)."""
    L = []
    fpfix = lambda r: ['sts fpscr,%s' % r, 'and r13,%s' % r, 'lds %s,fpscr' % r]
    fpm = ['sts fpscr,r0', 'and r13,r0', 'lds r0,fpscr']
    # o8_keyon(r0 = the pad's cue 0..7, what pe_jump returned; hc4's press_pump calls it in place of tw_keybit once
    # the engine is not busy): that slot's key held from now on, as long as the touch stays on the region of its
    # pad (0x30 + cue & 3) and for at least one key step.  One touch point: the only key held.  r0-r3 used (r4 kept).
    # A press pe_jump let through on one track is cancelled when the loaded track
    # (INFO) changed before the engine was free for it: a load or a switch to a carried pad's track came in between
    # (pe_jump keeps INFO's key at the press: co + CO_PK).  A carried pad's press
    # (CO_PKF 1, its track CO_SWK) also goes when INFO is now that pad's track (the engine switched to it meanwhile: a
    # re-press on the playing track, as the MK2 plays both taps of a double tap); and when it goes out, the switch window
    # opens (CO_SW, BLINK in CO_SWT, counted in CO_NSW) - at the send, so a press cancelled here or never sent
    # (press_pump's 180-frame give-up) opens none
    import pre8
    assert pre8.CO_SW == 0
    chk = [] if co is None else (
        ['mov.l r4,@-r15', 'mov.l L_koco,r1', 'add #%d,r1' % pre8.CO_PK, 'mov.l L_koinfo,r2'] +
        pre8.keq('r1', 'r2', 'r0', 'r4', 'ko_c2') +
        ['ko_ok:', 'mov.l L_koco,r1', 'mov.l @(%d,r1),r0' % pre8.CO_PKF, 'tst r0,r0', 'bt ko_go',
         'mov.l L_koblink,r2', 'mov.l @r2,r2', 'mov.l r2,@(%d,r1)' % pre8.CO_SWT, 'mov #1,r0',
         'mov.l r0,@r1', 'mov.l @(%d,r1),r0' % pre8.CO_NSW, 'add #1,r0',
         'mov.l r0,@(%d,r1)' % pre8.CO_NSW,
         # an engine switch is no load: the auto-advance key goes (pre8 co_d2)
         'mov.l L_koaak,r2', 'mov #0,r0', 'mov.l r0,@r2', 'mov.l r0,@(4,r2)',
         'ko_go:', 'mov.l @r15+,r4', 'mov r3,r0'])
    can = [] if co is None else (
        ['ko_c2:', 'mov.l L_koco,r1', 'mov.l @(%d,r1),r0' % pre8.CO_PKF, 'tst r0,r0', 'bt ko_cx',
         'add #%d,r1' % pre8.CO_SWK] + pre8.keq('r1', 'r2', 'r0', 'r4', 'ko_cx') + ['bra ko_ok', 'nop',
         'ko_cx:', 'mov.l L_koco,r1', 'mov.l @(%d,r1),r0' % pre8.CO_NCAN, 'add #1,r0',
         'mov.l r0,@(%d,r1)' % pre8.CO_NCAN, 'rts', 'mov.l @r15+,r4'])
    pool = [] if co is None else ['L_koco: .long %#x' % co, 'L_koinfo: .long %#x' % pre8.INFO,
                                  'L_koblink: .long %#x' % hs['VAR_BLINK'], 'L_koaak: .long %#x' % (co + pre8.CO_AAK)]
    # No press follows a CALL's registration: the engine jumps on the pair alone (MK2: one jump op); a second jump op
    # would overwrite a user key pending in these words
    L += ['.align 2', 'o8_keyon:', 'mov #7,r1', 'cmp/hi r1,r0', 'bt ko_out', 'mov r0,r3'] + chk + ['and #3,r0',
          'add #0x30,r0', 'mov.l L_k8reg,r1', 'mov.l r0,@r1', 'mov.l L_k8fresh,r1', 'mov #1,r0', 'mov.l r0,@r1',
          'mov r3,r0', 'add #1,r0', 'mov #1,r2', 'shld r0,r2', 'mov.l L_k8keys,r1', 'mov.l r2,@r1',
          'ko_out:', 'rts', 'nop'] + can + ['.align 4',
          'L_k8reg: .long %#x' % ram['k8reg'], 'L_k8fresh: .long %#x' % ram['k8fresh'],
          'L_k8keys: .long %#x' % ram['k8keys']] + pool
    # kx_bits(r4 = a deck key copy, r5 = keys) -> r0 = keys | its A (bit 1), B (bit 2), C (bit 3); r1, r2 used
    L += ['.align 2', 'kx_bits:', 'mov #0x22,r0', 'mov.b @(r0,r4),r1', 'mov r1,r0', 'tst #0x40,r0', 'bt kb_1',
          'mov #2,r2', 'or r2,r5', 'kb_1:', 'mov r1,r0', 'tst #0x80,r0', 'bt kb_2', 'mov #4,r2', 'or r2,r5',
          'kb_2:', 'mov #0x23,r0', 'mov.b @(r0,r4),r0', 'tst #1,r0', 'bt kb_3', 'mov #8,r2', 'or r2,r5',
          'kb_3:', 'rts', 'mov r5,r0']
    # o8_kstep: the deck's hot cue key step FUN_08d44186 (keys A / B / C, its rules) for keys 1..8 (bit s = slot s:
    # the touch key + the stock A / B / C bits).  REC mode (0x0b6c42ec == 1): the first newly pressed key records
    # (FUN_08d39940).  Else, on any change, for s = 1..8: s released, held before, the current hot cue
    # (0x0b6c41dc), and no lower-priority key (> s) held now or before that is a cue (FUN_08d3858c) -> release
    # (FUN_08d39696(current)); s held, no higher-priority key (< s) held, a key <= s changed -> press
    # (FUN_08d391e6(s)).  The first action ends the step, as in the stock one.
    # first o8_callstep (the CALL requests / the end of a CALL's registration, below).  A press of the step does not
    # touch CPEND: it marks a CALL in flight until its reply, nothing else
    L += ['.align 2', 'o8_kstep:', 'mov.l r8,@-r15', 'mov.l r9,@-r15', 'mov.l r10,@-r15', 'mov.l r11,@-r15',
          'mov.l r12,@-r15', 'mov.l r13,@-r15', 'mov.l r14,@-r15', 'sts.l pr,@-r15'] + (
          [] if p8 is None else ['bsr o8_callstep', 'nop']) + ['mov.l L_kxfpm,r13',
          'mov.l L_kxkeys,r1', 'mov.l @r1,r8', 'tst r8,r8', 'bt kx_k', 'mov.l L_kxfresh,r2', 'mov.l @r2,r0',
          'tst r0,r0', 'bf kx_fresh', 'mov.l L_kxregw,r3', 'mov.l @r3,r3', 'mov.l L_kxreg,r2', 'mov.l @r2,r2',
          'cmp/eq r2,r3', 'bt kx_k', 'mov #0,r8', 'bra kx_k', 'mov.l r8,@r1',
          'kx_fresh:', 'mov #0,r0', 'mov.l r0,@r2',
          'kx_k:', 'mov.l L_kxprev,r1', 'mov.l @r1,r9', 'mov.l r8,@r1',
          'mov.l L_kxcur,r4', 'bsr kx_bits', 'mov r8,r5', 'mov r0,r10',
          'mov.l L_kxold,r4', 'bsr kx_bits', 'mov r9,r5', 'mov r0,r11',
          'mov.l L_kxrecm,r1', 'mov.l @r1,r0', 'cmp/eq #1,r0', 'bf kx_play',
          'not r11,r12', 'and r10,r12', 'mov #1,r8',
          'kx_recl:', 'mov #1,r2', 'shld r8,r2', 'tst r2,r12', 'bf kx_rec', 'add #1,r8', 'mov r8,r0',
          'cmp/eq #9,r0', 'bf kx_recl', 'bra kx_out', 'nop',
          'kx_rec:', 'mov r8,r4', 'mov.l L_kxfrec,r1'] + fpm + ['jsr @r1', 'nop', 'bra kx_out', 'nop',
          'kx_play:'] + ([] if gate is None else ['bsr o8_gstep', 'nop', 'tst r0,r0', 'bf kx_out']) + [
          'mov r10,r0', 'cmp/eq r11,r0', 'bt kx_out', 'mov r10,r12', 'xor r11,r12', 'mov #1,r8',
          'kx_loop:', 'mov #1,r9', 'shld r8,r9', 'tst r9,r10', 'bf kx_held',
          'tst r9,r11', 'bt kx_next', 'mov.l L_kxhc,r1', 'mov.l @r1,r0', 'cmp/eq r8,r0', 'bf kx_next',
          'mov r8,r14',
          'kx_rl:', 'add #1,r14', 'mov r14,r0', 'cmp/eq #9,r0', 'bt kx_rel', 'mov #1,r2', 'shld r14,r2',
          'mov r10,r0', 'or r11,r0', 'tst r2,r0', 'bt kx_rl', 'mov r14,r4', 'mov.l L_kxfcue,r1'] + fpm + [
          'jsr @r1', 'nop', 'cmp/eq #1,r0', 'bt kx_next', 'bra kx_rl', 'nop',
          'kx_rel:', 'mov.l L_kxhc,r1', 'mov.l @r1,r4', 'mov.l L_kxfrel,r1'] + fpm + [
          'jsr @r1', 'nop', 'bra kx_out', 'nop',
          'kx_held:', 'mov #-2,r2', 'mov r9,r0', 'add #-1,r0', 'and r2,r0', 'tst r0,r10', 'bf kx_next',
          'mov r9,r0', 'add r9,r0', 'add #-1,r0', 'and r2,r0', 'tst r0,r12', 'bt kx_next',
          ] + ([] if gate is None else ['bsr o8_garm', 'nop']) + [
          'mov r8,r4', 'mov.l L_kxfpress,r1'] + fpm + ['jsr @r1', 'nop', 'bra kx_out', 'nop',
          'kx_next:', 'add #1,r8', 'mov r8,r0', 'cmp/eq #9,r0', 'bf kx_loop',
          'kx_out:'] + fpm + ['lds.l @r15+,pr', 'mov.l @r15+,r14', 'mov.l @r15+,r13', 'mov.l @r15+,r12',
          'mov.l @r15+,r11', 'mov.l @r15+,r10', 'mov.l @r15+,r9', 'rts', 'mov.l @r15+,r8', '.align 4',
          'L_kxfpm: .long %#x' % FPM, 'L_kxkeys: .long %#x' % ram['k8keys'], 'L_kxfresh: .long %#x' % ram['k8fresh'],
          'L_kxregw: .long %#x' % REGION, 'L_kxreg: .long %#x' % ram['k8reg'], 'L_kxprev: .long %#x' % ram['k8prev'],
          'L_kxcur: .long %#x' % F_KCUR, 'L_kxold: .long %#x' % F_KOLD, 'L_kxrecm: .long %#x' % KREC_MODE,
          'L_kxhc: .long %#x' % KCURHC, 'L_kxfrec: .long %#x' % F_REC, 'L_kxfcue: .long %#x' % F_ISCUE,
          'L_kxfrel: .long %#x' % F_RELEASE, 'L_kxfpress: .long %#x' % F_PRESS]
    if gate is not None:
        L += gate_routines(ram, gate)
    # o8_callstep (the deck task, first thing in o8_kstep): a CALL registers through the deck's own
    # 8-entry queue, as the XDJ-1000MK2's deck does (its key handler FUN_094923da -> FUN_09485138: queue add FUN_094835a8,
    # head start FUN_09483c5c only when the add left it at the head -> FUN_094839ee posts 0x16 / 0x17; the 700's twins:
    # FUN_08d3880a, FUN_08d38696 -> 0x7da -> the processor's 0x4b4 -> FUN_08d37c3a -> 0x16 / 0x17 -> the reply's
    # FUN_08d388aa / FUN_08d385b4: pad 5 -> 1 / 6 -> 2, the track id stamped, the next queue entry started).
    #   (A) the slots of our CALLs in flight (CFLY bit s - 1, set at the start with RK[s] = INFO's key
    #     then): pad 5 / 6 and still queued -> waits; pad 5 / 6 in no queue entry (the deck dropped its queue: the stock
    #     0x17 error path, a stop / eject) -> pad = loop = 0 (an orphan, CNORPH); pad 1 / 2 -> ended: kept when its track
    #     id (stamped by the reply FUN_08d385b4 from INFO) is RK[s], else pad = loop = 0 (CNSTALE: the reply came after
    #     INFO changed - a browse load does not clear the deck's queue - so the deck took the old track's pair as INFO's:
    #     the engine slot holds the old track's cue; the next tap CALLs it again); any other state -> ended
    #   (B) the watchdog: while a CALL of ours is still queued, the queue head unchanged for SW_FRAMES (~3 s) with
    #     the deck idle (no load check / load / auto-advance chain / LINK reload 0x0b31046c, engine not busy 0x0b310424,
    #     player state not 2 = loading; any of them, or a gap of more than 24 frames since the watchdog's last step -
    #     o8_kstep does not run in every player state - restarts the clock) -> the MK2's error path (its FUN_0947bb2e: the
    #     slot +4 = 0, the queue cleared): the deck's own FUN_08d387a8 (every queued slot's pad / loop state 0, the queue
    #     cleared), CFLY 0, counted (CNERR).  Without it a lost 0x4b4 (FUN_08d30f8c's early returns) or a lost reply would leave
    #     its slot the head for good, every later CALL queued behind it
    #   (C) the last CALL started (CPEND = s): dropped when INFO is no longer the tap's track (CKEY) or after SW_FRAMES (an
    #     orphaned pad 5 / 6 in no queue entry gets pad = loop = 0); waits while pad[s] is 5 / 6; pad 1 / 2 with tid[s] =
    #     INFO -> done (CPEND = 0, counted in O_CNPRESS = registrations completed): no press - the engine jumped on the
    #     pair (the MK2's single jump op); else dropped
    #   (D) the requests (CREQ bits): too old (SW_FRAMES) -> all dropped even while deferred; wait while the deck's load
    #     check runs (0x0b6c42c8), its load waits for the engine (0x0b6c4284), its auto-advance chain runs (0x0b6c428c
    #     1..3), REC mode (0x0b6c42ec 1), the queue is full (q[7]: the stock add would add nothing and return 0) or
    #     a carried pad's switch is pending (CO_SW: the 0x4b4 of a CALL would rewrite INFO while the engine switches);
    #     then cs_take, interrupts masked: still too old or CKEY not INFO's track -> all dropped, else every bit
    #     taken at once (CREQ = 0: a tap the GUI makes meanwhile is never cleared unseen); each letter c (slot s = c + 1):
    #     dropped when its cue list entry is not INFO's track, empty (+8 = -1) or not s's (+8 bits 16..23, the
    #     slot the 0x4b4 handler registers: a cue list entry half rebuilt), pad[s] is 5 / 6 or s is queued; else pad[s] =
    #     loop[s] = 5 (a cue) / 6 (a loop: +8 bit 0, FUN_08d38bec's rule), CFLY / RK[s], FUN_08d3880a(s); when the add
    #     returned 0 (s at the head): the deck's slip release first when SLIP is on and a slip action runs
    #     (0x0b6c3e7c == 1, 0x0b6c3e80 != 0: 0x0b6c3e84 = 0, FUN_08d2fab0(0, 0, 0, 0x0b6c4274), 0x0b310458 +4 = 1 - the
    #     deck's own FUN_08d3974a 0x08d398ee.., the MK2's FUN_09485138), then FUN_08d38696(); CPEND = s, CT = BLINK
    # Keeps r8..r14 (r0..r7 clobbered; a call from o8_kstep's head); the FPSCR mask after every stock call, as the deck does
    if p8 is not None:
        P = pre8
        KA_ = P.O_CKEY                                  # r1 = p8 + 64: the CKEY area (CRT, the counters, CFLY / CQH / CQT)
        cnt = lambda off: ['mov r8,r1', 'add #%d,r1' % KA_, 'mov.l @(%d,r1),r0' % (off - KA_), 'add #1,r0',
                           'mov.l r0,@(%d,r1)' % (off - KA_)]
        ka = lambda r: ['mov r8,%s' % r, 'add #%d,%s' % (KA_, r)]
        isreg = lambda r, lab: ['mov %s,r2' % r, 'add #-5,r2', 'mov #1,r3', 'cmp/hi r3,r2', 'bf %s' % lab]
        empty = ['mov r9,r0', 'shll2 r0', 'mov #0,r2', 'mov.l L_cspad,r1', 'mov.l r2,@(r0,r1)', 'mov.l L_csloop,r1',
                 'mov.l r2,@(r0,r1)']
        D = lambda off: off - KA_                       # displacement from p8 + 64
        cosw = [] if co is None else ['mov.l L_csco,r1', 'mov.l @(%d,r1),r0' % P.CO_SW, 'tst r0,r0', 'bf cs_x']
        L += ['.align 2', 'o8_callstep:', 'mov.l L_cs0p8,r1', 'mov.l @(%d,r1),r0' % P.O_CREQ,
              'mov.l @(%d,r1),r2' % P.O_CPEND, 'or r2,r0', 'add #%d,r1' % KA_, 'mov.l @(%d,r1),r2' % D(P.O_CFLY),
              'or r2,r0', 'tst r0,r0', 'bf cs_go', 'rts', 'nop',
              'cs_go:', 'sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov.l r9,@-r15', 'mov.l r10,@-r15', 'mov.l r11,@-r15',
              'mov.l r12,@-r15', 'mov.l r13,@-r15', 'mov.l r14,@-r15',
              'mov.l L_cs0p8,r8', 'mov.l L_cs0fpm,r13', 'bra cs_g2', 'nop', '.align 4', 'L_cs0p8: .long %#x' % p8,
              'L_cs0fpm: .long %#x' % FPM,
              'cs_g2:'] + ka('r1') + [
              # ---- (A) the slots of our CALLs in flight
              'mov.l @(%d,r1),r10' % D(P.O_CFLY), 'tst r10,r10', 'bf cs_fa', 'bra cs_wd0', 'nop',
              'cs_fa:', 'mov #0,r11',
              'cs_fl:', 'mov #1,r14', 'shld r11,r14', 'tst r14,r10', 'bt cs_fn',
              'mov r11,r9', 'add #1,r9', 'mov r9,r0', 'shll2 r0', 'mov.l L_cspad,r1', 'mov.l @(r0,r1),r12'] + \
             isreg('r12', 'cs_fr') + [
              'mov r12,r2', 'add #-1,r2', 'mov #1,r3', 'cmp/hi r3,r2', 'bt cs_fc',
              'mov r9,r1', 'shll2 r1', 'shll r1', 'mov.l L_cstid,r0', 'add r0,r1',
              'mov r11,r2', 'shll2 r2', 'shll r2', 'mov.l L_csrk,r0', 'add r0,r2'] + \
             P.keq('r1', 'r2', 'r0', 'r3', 'cs_fst') + ['bra cs_fc', 'nop',
              'cs_fst:'] + empty + cnt(P.O_CNSTALE) + ['bra cs_fc', 'nop',
              'cs_fr:', 'mov r9,r4', 'bsr cs_inq', 'nop', 'tst r0,r0', 'bf cs_fn'] + empty + cnt(P.O_CNORPH) + [
              'cs_fc:', 'not r14,r14', 'and r14,r10',
              'cs_fn:', 'add #1,r11', 'mov r11,r0', 'cmp/eq #8,r0', 'bf cs_fl'] + ka('r1') + [
              'mov.l r10,@(%d,r1)' % D(P.O_CFLY), 'tst r10,r10', 'bt cs_wd0',
              # ---- (B) the watchdog: the head unchanged for SW_FRAMES with the deck idle -> the error path
              'mov.l L_csq,r1', 'mov.l @r1,r9', 'bsr cs_idle', 'nop'] + ka('r1') + [
              'mov.l L_csblink,r2', 'mov.l @r2,r2', 'mov.l @(%d,r1),r3' % D(P.O_CQS), 'mov.l r2,@(%d,r1)' % D(P.O_CQS),
              'sub r3,r2', 'mov #24,r3', 'cmp/hi r3,r2', 'bt cs_wdr',
              'tst r0,r0', 'bt cs_wdr', 'mov.l @(%d,r1),r0' % D(P.O_CQH), 'cmp/eq r9,r0', 'bf cs_wdr',
              'mov.l L_csblink,r2', 'mov.l @r2,r2', 'mov.l @(%d,r1),r3' % D(P.O_CQT), 'sub r3,r2', 'mov.l L_cssw,r3',
              'cmp/hs r3,r2', 'bf cs_cp',
              'mov.l L_csqerr,r0', 'jsr @r0', 'nop'] + fpfix('r2') + ka('r1') + [
              'mov #0,r0', 'mov.l r0,@(%d,r1)' % D(P.O_CFLY), 'mov.l r0,@(%d,r1)' % D(P.O_CQH)] + cnt(P.O_CNERR) + [
              'bra cs_cp', 'nop',
              'cs_wdr:', 'mov.l r9,@(%d,r1)' % D(P.O_CQH), 'mov.l L_csblink,r2', 'mov.l @r2,r2',
              'mov.l r2,@(%d,r1)' % D(P.O_CQT), 'bra cs_cp', 'nop',
              'cs_wd0:'] + ka('r1') + ['mov #0,r0', 'mov.l r0,@(%d,r1)' % D(P.O_CQH),
              # ---- (C) the last CALL started: its registration's end
              'cs_cp:', 'mov.l @(%d,r8),r9' % P.O_CPEND, 'tst r9,r9', 'bf cs_c1', 'bra cs_req', 'nop',
              'cs_c1:', 'mov r8,r1', 'add #%d,r1' % P.O_CKEY, 'mov.l L_csinfo,r2'] + P.keq('r1', 'r2', 'r0', 'r3', 'cs_pdrop') + [
              'mov.l L_csblink,r0', 'mov.l @r0,r0', 'mov.l @(%d,r8),r3' % P.O_CT, 'sub r3,r0', 'mov.l L_cssw,r3',
              'cmp/hs r3,r0', 'bt cs_pdrop',
              'mov r9,r0', 'shll2 r0', 'mov.l L_cspad,r1', 'mov.l @(r0,r1),r0'] + isreg('r0', 'cs_req') + [
              'add #-1,r0', 'cmp/hi r3,r0', 'bt cs_pgone',
              'mov r9,r1', 'shll2 r1', 'shll r1', 'mov.l L_cstid,r0', 'add r0,r1', 'mov.l L_csinfo,r2'] + \
             P.keq('r1', 'r2', 'r0', 'r3', 'cs_pgone') + [
              'mov #0,r0', 'mov.l r0,@(%d,r8)' % P.O_CPEND] + cnt(P.O_CNPRESS) + ['bra cs_req', 'nop',
              # stale (another track, or SW_FRAMES): dropped; an orphaned pad 5 / 6 (in no queue entry) emptied
              'cs_pdrop:', 'mov #0,r0', 'mov.l r0,@(%d,r8)' % P.O_CPEND] + cnt(P.O_CNDROP) + [
              'mov r9,r0', 'shll2 r0', 'mov.l L_cspad,r1', 'mov.l @(r0,r1),r0'] + isreg('r0', 'cs_porph') + [
              'bra cs_req', 'nop',
              'cs_porph:', 'mov r9,r4', 'bsr cs_inq', 'nop', 'tst r0,r0', 'bf cs_req'] + empty + cnt(P.O_CNORPH) + [
              'bra cs_req', 'nop',
              'cs_pgone:', 'mov #0,r0', 'mov.l r0,@(%d,r8)' % P.O_CPEND] + cnt(P.O_CNDROP) + [
              # ---- (D) the requests
              'cs_req:', 'mov.l @(%d,r8),r0' % P.O_CREQ, 'tst r0,r0', 'bt cs_x',
              'mov.l L_csblink,r0', 'mov.l @r0,r0'] + ka('r1') + [
              'mov.l @(%d,r1),r3' % D(P.O_CRT), 'sub r3,r0', 'mov.l L_cssw,r3', 'cmp/hs r3,r0', 'bf cs_dfr',
              'bsr cs_take', 'mov #0,r4', 'bra cs_x', 'nop',
              'cs_dfr:', 'mov.l L_cslchk,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cs_x',
              'mov.l L_csldb,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cs_x',
              'mov.l L_csaa,r1', 'mov.l @r1,r0', 'add #-1,r0', 'mov #2,r3', 'cmp/hs r0,r3', 'bt cs_x',
              'mov.l L_cskrec,r1', 'mov.l @r1,r0', 'cmp/eq #1,r0', 'bt cs_x',
              'mov.l L_csq,r1', 'mov.l @(28,r1),r0', 'tst r0,r0', 'bf cs_x'] + cosw + [
              'bsr cs_take', 'mov #1,r4', 'tst r10,r10', 'bf cs_r0',
              'cs_x:', 'bra cs_out', 'nop',
              'cs_r0:', 'mov #0,r11',
              'cs_rl:', 'mov #1,r14', 'shld r11,r14', 'tst r14,r10', 'bf cs_r1', 'bra cs_rn', 'nop',
              'cs_r1:', 'mov r11,r9', 'add #1,r9',
              'mov r11,r0', 'shll2 r0', 'shll2 r0', 'shll2 r0', 'mov.l L_csdl,r1', 'add r0,r1', 'mov.l L_csinfo,r2'] + \
             P.keq('r1', 'r2', 'r0', 'r3', 'cs_rd') + [
              'mov.l @(8,r1),r0', 'cmp/eq #-1,r0', 'bt cs_rd', 'mov r0,r12', 'shlr16 r0', 'extu.b r0,r0',
              'cmp/eq r9,r0', 'bf cs_rd', 'mov r12,r0', 'and #1,r0', 'add #5,r0', 'mov r0,r12',
              'mov r9,r0', 'shll2 r0', 'mov.l L_cspad,r1', 'mov.l @(r0,r1),r0'] + isreg('r0', 'cs_rd') + [
              'mov r9,r4', 'bsr cs_inq', 'nop', 'tst r0,r0', 'bf cs_rd',
              'mov r9,r0', 'shll2 r0', 'mov.l L_cspad,r1', 'mov.l r12,@(r0,r1)', 'mov.l L_csloop,r1',
              'mov.l r12,@(r0,r1)'] + ka('r1') + [
              'mov.l @(%d,r1),r0' % D(P.O_CFLY), 'or r14,r0', 'mov.l r0,@(%d,r1)' % D(P.O_CFLY),
              'mov r11,r1', 'shll2 r1', 'shll r1', 'mov.l L_csrk,r0', 'add r0,r1', 'mov.l L_csinfo,r2', 'mov.l @r2,r0',
              'mov.l r0,@r1', 'mov.l @(4,r2),r0', 'mov.l r0,@(4,r1)',
              'mov r9,r4', 'mov.l L_csqadd,r0', 'jsr @r0', 'nop'] + fpfix('r2') + ['tst r0,r0', 'bf cs_st',
              'mov.l L_csslp,r1', 'mov.l @r1,r0', 'cmp/eq #1,r0', 'bf cs_hs', 'mov.l @(4,r1),r0', 'tst r0,r0', 'bt cs_hs',
              'mov #0,r0', 'mov.l r0,@(8,r1)', 'mov #0,r4', 'mov #0,r5', 'mov #0,r6', 'mov.l L_csdfl,r1', 'mov.l @r1,r7',
              'mov.l L_cssub9,r0', 'jsr @r0', 'nop'] + fpfix('r2') + [
              'mov.l L_cs458,r1', 'mov #1,r0', 'mov.l r0,@(4,r1)',
              'cs_hs:', 'mov.l L_csqst,r0', 'jsr @r0', 'nop'] + fpfix('r2') + [
              'cs_st:', 'mov.l r9,@(%d,r8)' % P.O_CPEND, 'mov.l L_csblink,r0', 'mov.l @r0,r0',
              'mov.l r0,@(%d,r8)' % P.O_CT] + cnt(P.O_CNSTART) + ['bra cs_rn', 'nop',
              'cs_rd:'] + cnt(P.O_CNDROP) + [
              'cs_rn:', 'add #1,r11', 'mov r11,r0', 'cmp/eq #8,r0', 'bt cs_out', 'bra cs_rl', 'nop',
              'cs_out:'] + fpm + ['mov.l @r15+,r14', 'mov.l @r15+,r13', 'mov.l @r15+,r12', 'mov.l @r15+,r11',
              'mov.l @r15+,r10', 'mov.l @r15+,r9', 'mov.l @r15+,r8', 'lds.l @r15+,pr', 'rts', 'nop',
              '.align 4',
              'L_csp8: .long %#x' % p8, 'L_csfpm: .long %#x' % FPM, 'L_csinfo: .long %#x' % DESC,
              'L_csblink: .long %#x' % hs['VAR_BLINK'], 'L_cssw: .long %d' % P.SW_FRAMES,
              'L_cspad: .long %#x' % ram['pad'], 'L_csloop: .long %#x' % ram['loop'], 'L_cstid: .long %#x' % ram['tid'],
              'L_csq: .long %#x' % ram['q'], 'L_csdl: .long %#x' % ram['dl'], 'L_csrk: .long %#x' % (p8 + P.O_CRK),
              'L_cslchk: .long %#x' % P.LCHK, 'L_csldb: .long %#x' % P.LDBUSY, 'L_csaa: .long %#x' % P.AALOAD,
              'L_cskrec: .long %#x' % KREC_MODE, 'L_csqadd: .long %#x' % F_QADD, 'L_csqst: .long %#x' % F_QSTART,
              'L_csqerr: .long %#x' % F_QERR, 'L_csbusy: .long %#x' % P.BUSY, 'L_cslrl: .long %#x' % LINKRL,
              'L_cspst: .long %#x' % PSTATE, 'L_csslp: .long %#x' % SLIPON, 'L_csdfl: .long %#x' % DFLAG,
              'L_cssub9: .long %#x' % F_SUB9, 'L_cs458: .long %#x' % W458] + (
              [] if co is None else ['L_csco: .long %#x' % co])
        L += ['.align 2',
              # cs_inq(r4 = slot) -> r0 = 1 if the slot is in a queue entry q[0..7] (leaf: r0, r2, r3)
              'cs_inq:', 'mov.l L_hcq,r2', 'mov #8,r3',
              'ci_l:', 'mov.l @r2+,r0', 'cmp/eq r4,r0', 'bt ci_1', 'dt r3', 'bf ci_l', 'rts', 'mov #0,r0',
              'ci_1:', 'rts', 'mov #1,r0',
              # cs_idle -> r0 = 1 while the deck is idle for the watchdog (leaf: r0, r1, r3)
              'cs_idle:', 'mov.l L_hclchk,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cd_0',
              'mov.l L_hcldb,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cd_0',
              'mov.l L_hcaa,r1', 'mov.l @r1,r0', 'add #-1,r0', 'mov #2,r3', 'cmp/hs r0,r3', 'bt cd_0',
              'mov.l L_hcbusy,r1', 'mov.b @r1,r0', 'cmp/eq #-1,r0', 'bt cd_0',
              'mov.l L_hclrl,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cd_0',
              'mov.l L_hcpst,r1', 'mov.l @r1,r0', 'cmp/eq #2,r0', 'bt cd_0', 'rts', 'mov #1,r0',
              'cd_0:', 'rts', 'mov #0,r0',
              # cs_take(r4 = 1: take, 0: drop only) -> r10 = the request bits taken; interrupts masked (pe_jump sets
              # CREQ / CKEY / CRT from the GUI task with them masked): CREQ too old (SW_FRAMES since CRT) or CKEY not
              # INFO's track -> CREQ = 0, counted (CNDROP); else (r4 = 1) r10 = CREQ, CREQ = 0.  r0..r3, r5..r7
              'cs_take:', P._stc(7), 'mov r7,r0', 'or #240,r0', P._ldc(0), 'mov #0,r10',
              'mov.l @(%d,r8),r2' % P.O_CREQ, 'tst r2,r2', 'bt ct_x',
              'mov.l L_hcblink,r0', 'mov.l @r0,r0'] + ka('r1') + ['mov.l @(%d,r1),r5' % D(P.O_CRT), 'sub r5,r0',
              'mov.l L_hcsw,r5', 'cmp/hs r5,r0', 'bt ct_drop', 'mov.l L_hcinfo,r6'] + \
             P.keq('r1', 'r6', 'r0', 'r5', 'ct_drop') + [
              'tst r4,r4', 'bt ct_x', 'mov r2,r10', 'mov #0,r0', 'mov.l r0,@(%d,r8)' % P.O_CREQ, 'bra ct_x', 'nop',
              'ct_drop:', 'mov #0,r0', 'mov.l r0,@(%d,r8)' % P.O_CREQ] + cnt(P.O_CNDROP) + [
              'ct_x:', P._ldc(7), 'rts', 'nop', '.align 4',
              'L_hcq: .long %#x' % ram['q'], 'L_hclchk: .long %#x' % P.LCHK, 'L_hcldb: .long %#x' % P.LDBUSY,
              'L_hcaa: .long %#x' % P.AALOAD, 'L_hcbusy: .long %#x' % P.BUSY, 'L_hclrl: .long %#x' % LINKRL,
              'L_hcpst: .long %#x' % PSTATE, 'L_hcblink: .long %#x' % hs['VAR_BLINK'], 'L_hcsw: .long %d' % P.SW_FRAMES,
              'L_hcinfo: .long %#x' % DESC]
    # cmd 1 builder FUN_08d2fb6c(r4 = slot, ...): slot 4..8 -> msg_copy sends the MK2 subcommand slot + 6
    L += ['.align 2', 'o8_sub:', 'mov r4,r0', 'add #-4,r0', 'mov #5,r1', 'cmp/hs r1,r0', 'bt sb_go',
          'mov r4,r0', 'add #6,r0', 'mov.l L_o8vs,r1', 'mov.l r0,@r1',
          'sb_go:', 'mov.l r9,@-r15', 'mov.l r10,@-r15', 'mov.l r11,@-r15', 'mov.l r12,@-r15', 'mov.l r13,@-r15',
          'mov.l r14,@-r15', 'mov.l L_o8sr,r0', 'jmp @r0', 'nop', '.align 4',
          'L_o8vs: .long %#x' % ram['vsub'], 'L_o8sr: .long 0x08d2fb78']
    # the loop cmd 1 builder FUN_08d2eb70(r4 = the message, r5..r7 kept for it): its subcommand is the
    # current hot cue (0x0b6c41dc, what its FUN_08d4b0ca reads) + 4, so for a current 4..8 msg_copy sends the MK2
    # subcommand current + 6 (the MK2 deck's mapper FUN_09479a16: 10..14), as o8_sub does for the press.  Both callers
    # (FUN_08d2ed9e, FUN_08d2ecfc) post that cmd 1 right after it returns, nothing between posts another command, and
    # msg_copy clears VAR_SUB on every cmd 1: it never reaches another command (the deck's own sub 9, FUN_08d2fab0).
    # VAR_SUB is one global word (o8_sub's too): this holds only while every cmd 1 comes from the deck command task
    # FUN_08d4bbd4 - verify_own8's cmd 1 producer tripwire fails on any new code that refers to the producers' callers.
    # Uses r0 / r1 only (free at a call), then the six displaced pushes, then the builder from 0x08d2eb7c.
    L += ['.align 2', 'o8_sub2:', 'mov.l L_o8hc2,r1', 'mov.l @r1,r0', 'add #-4,r0', 'mov #5,r1', 'cmp/hs r1,r0',
          'bt s2_go', 'add #10,r0', 'mov.l L_o8vs3,r1', 'mov.l r0,@r1',
          's2_go:', 'mov.l r9,@-r15', 'mov.l r10,@-r15', 'mov.l r11,@-r15', 'mov.l r12,@-r15', 'mov.l r13,@-r15',
          'mov.l r14,@-r15', 'mov.l L_o8s2r,r0', 'jmp @r0', 'nop', '.align 4',
          'L_o8hc2: .long %#x' % KCURHC, 'L_o8vs3: .long %#x' % ram['vsub'], 'L_o8s2r: .long 0x08d2eb7c']
    # o8_any8 / o8_anypend8: r0 = 1 if a slot 1..8 is a cue (FUN_08d3858c) / being registered (FUN_08d3857a) and
    # holds this track's cue (FUN_08d37952 == 0), else 0; r1 = the FPSCR mask on return (as the stock code had it)
    L += ['.align 2', 'o8_anypend8:', 'mov.l r12,@-r15', 'mov.l L_o8f5,r12', 'bra o8_anyc', 'nop',
          'o8_any8:', 'mov.l r12,@-r15', 'mov.l L_o8f4,r12',
          'o8_anyc:', 'mov.l r13,@-r15', 'mov.l r14,@-r15', 'sts.l pr,@-r15', 'mov #1,r14', 'mov.l L_o8fpm,r13',
          'an_l:', 'mov r14,r4', 'jsr @r12', 'nop'] + fpfix('r2') + ['tst r0,r0', 'bt an_n',
          'mov r14,r4', 'mov.l L_o8f6,r0', 'jsr @r0', 'nop'] + fpfix('r2') + ['extu.b r0,r0', 'tst r0,r0',
          'bt an_yes', 'an_n:', 'add #1,r14', 'mov #9,r0', 'cmp/ge r0,r14', 'bf an_l', 'bra an_out', 'mov #0,r0',
          'an_yes:', 'mov #1,r0', 'an_out:', 'mov r13,r1', 'lds.l @r15+,pr', 'mov.l @r15+,r14', 'mov.l @r15+,r13',
          'rts', 'mov.l @r15+,r12', '.align 4', 'L_o8f4: .long %#x' % F_ISCUE, 'L_o8f5: .long %#x' % F_PENDING,
          'L_o8f6: .long %#x' % F_OTHERTRK, 'L_o8fpm: .long %#x' % FPM]
    # FUN_08d37952(r4 = slot) -> r0 = 0: tid[slot] is on this track's device (bytes 0 / 1 = INFO's: player, media slot),
    # 1: not - the stock leaf, read straight from INFO instead of a stack copy.  On top, the XDJ-1000MK2's
    # FUN_0948291c rule, for slot 0 asked by one of the four CUE
    # gates (pr in CUE0_PR): with INFO byte 1 != 1 and PLAY MODE = SINGLE ([PLAYMODE] == 1) a slot 0 of another track
    # (byte 2 or the id word +4 differ: the 700's 8-byte key, the MK2's FUN_09445cea compares its whole 28-byte id) is no
    # CUE point -> 1.  So after a carried switch CUE never switches back in SINGLE (it does in CONTINUE, as on the MK2).
    # Uses r0..r3 / r5..r7 (the stock leaf clobbers r4..r7), keeps pr, no FPSCR use.
    L += ['.align 2', 'o8_cue0:', 'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_cqtid,r2', 'add r2,r1',
          'mov.l L_cqinfo,r2', 'mov.b @r1,r0', 'mov.b @r2,r3', 'cmp/eq r3,r0', 'bf cq_1',
          'mov.b @(1,r1),r0', 'mov r0,r3', 'mov.b @(1,r2),r0', 'cmp/eq r0,r3', 'bf cq_1',
          'tst r4,r4', 'bf cq_0', 'cmp/eq #1,r0', 'bt cq_0',
          'mov.l L_cqpm,r3', 'mov.l @r3,r3', 'mov #1,r0', 'cmp/eq r0,r3', 'bf cq_0',
          'sts pr,r5', 'mov.l L_cqprt,r6', 'mov #%d,r7' % len(CUE0_PR),
          'cq_pl:', 'mov.l @r6+,r3', 'cmp/eq r3,r5', 'bt cq_key', 'dt r7', 'bf cq_pl', 'bra cq_0', 'nop',
          'cq_key:', 'mov.b @(2,r1),r0', 'mov r0,r3', 'mov.b @(2,r2),r0', 'cmp/eq r0,r3', 'bf cq_1',
          'mov.l @(4,r1),r3', 'mov.l @(4,r2),r0', 'cmp/eq r0,r3', 'bf cq_1',
          'cq_0:', 'rts', 'mov #0,r0',
          'cq_1:', 'rts', 'mov #1,r0', '.align 4',
          'L_cqtid: .long %#x' % ram['tid'], 'L_cqinfo: .long %#x' % DESC, 'L_cqpm: .long %#x' % PLAYMODE,
          'L_cqprt: .long L_cqpr', 'L_cqpr: .long ' + ', '.join('%#x' % a for a in CUE0_PR)]
    # FUN_08d3837a: every slot 0..8 whose track id is not this track's is cleared (FUN_08d379ac)
    L += ['.align 2', 'o8_r837a:', 'mov.l r11,@-r15', 'mov.l r12,@-r15', 'mov.l r13,@-r15', 'mov.l r14,@-r15',
          'sts.l pr,@-r15', 'mov.l L_o8ds,r11', 'mov.l L_o8tid,r14', 'mov #0,r12', 'mov.l L_o8fpm2,r13',
          'r7_l:', 'mov r11,r4', 'mov r14,r5', 'mov.l L_o8f7,r0', 'jsr @r0', 'nop'] + fpfix('r2') + [
          'tst r0,r0', 'bt r7_n', 'mov r12,r4', 'mov.l L_o8f8,r0', 'jsr @r0', 'nop'] + fpfix('r2') + [
          'r7_n:', 'add #8,r14', 'add #1,r12', 'mov #9,r0', 'cmp/ge r0,r12', 'bf r7_l',
          'lds.l @r15+,pr', 'mov.l @r15+,r14', 'mov.l @r15+,r13', 'mov.l @r15+,r12', 'rts', 'mov.l @r15+,r11',
          '.align 4', 'L_o8ds: .long %#x' % DESC, 'L_o8tid: .long %#x' % ram['tid'], 'L_o8fpm2: .long %#x' % FPM,
          'L_o8f7: .long %#x' % F_IDCMP, 'L_o8f8: .long %#x' % F_CLR]
    # FUN_08d38536: clear slots 1..8 (FUN_08d379ac), their loop and link states
    L += ['.align 2', 'o8_r8536:', 'mov.l r13,@-r15', 'mov.l r14,@-r15', 'sts.l pr,@-r15', 'mov #1,r14',
          'mov.l L_o8fpm3,r13',
          'r6_l:', 'mov r14,r4', 'mov.l L_o8f9,r0', 'jsr @r0', 'nop'] + fpfix('r2') + [
          'add #1,r14', 'mov #9,r0', 'cmp/ge r0,r14', 'bf r6_l',
          'mov.l L_o8lp,r1', 'add #4,r1', 'mov.l L_o8st,r2', 'add #4,r2', 'mov #8,r3', 'mov #0,r0',
          'r6_c:', 'mov.l r0,@r1', 'mov.l r0,@r2', 'add #4,r1', 'dt r3', 'bf/s r6_c', 'add #4,r2',
          'lds.l @r15+,pr', 'mov.l @r15+,r14', 'rts', 'mov.l @r15+,r13', '.align 4',
          'L_o8fpm3: .long %#x' % FPM, 'L_o8f9: .long %#x' % F_CLR, 'L_o8lp: .long %#x' % ram['loop'],
          'L_o8st: .long %#x' % ram['st']]
    # FUN_08d38848(r4 = slot): remove the slot from the registration queue (8 entries, 0 = empty), the rest moves up
    L += ['.align 2', 'o8_qrem:', 'mov r4,r0', 'add #-1,r0', 'mov #8,r1', 'cmp/hs r1,r0', 'bt qr_out',
          'mov.l L_o8q,r1', 'mov #0,r2',
          'qr_f:', 'mov.l @r1,r0', 'cmp/eq r4,r0', 'bt qr_sh', 'add #4,r1', 'add #1,r2', 'mov #8,r0', 'cmp/ge r0,r2',
          'bf qr_f', 'rts', 'nop',
          'qr_sh:', 'mov #7,r0',
          'qr_s:', 'cmp/ge r0,r2', 'bt qr_z', 'mov.l @(4,r1),r3', 'mov.l r3,@r1', 'add #4,r1', 'bra qr_s', 'add #1,r2',
          'qr_z:', 'mov #0,r3', 'mov.l r3,@r1',
          'qr_out:', 'rts', 'nop', '.align 4', 'L_o8q: .long %#x' % ram['q']]
    # dl_fill: after hc4's cue-source hook (the cue list builder, r15 = its frame: @r15 / @(4,r15) = the track key),
    # the deck's cue list entries of D..H (slots 4..8) from the 8-cue model, in the builder's form: key, then the cue
    # record; absent: +8 = -1.  The XDJ-1000MK2 copies its whole cue table, loops included, so:
    # a present hot h whose full record in hc4's LINKEXT (the cue service's, or the one rec_send recorded) holds the
    # model's hot number and ms -> its +0x00..+0x2f (loop bit, loop end, the exact half-frames, the service's words),
    # +0x30..+0x37 (the comment length / buffer) stay 0: never shared; else the model's {hot << 16 | 4, ms, loop end
    # -1, half-frames, 0...}.  Keeps every register, then the builder goes on.  Half-frames = floor(3 ms / 20)
    # = (3 ms * 0xcccccccd) >> 36 (exact while 3 ms < 2^32), the stock cue service's FUN_08cfb754 rule (ms / (20/3) in
    # double, truncated); ms * 4914 >> 15 would be 22 hf early at 10:00.
    # +8 (the slot number in bits 16..23, the kind) is each entry's LAST store: the deck task (own8
    # o8_callstep) starts a CALL only when +8 names the slot, so it never takes an entry this task is still writing
    L += ['.align 2', 'o8_dlfill:', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l r3,@-r15', 'mov.l r4,@-r15',
          'mov.l r5,@-r15', 'mov.l r6,@-r15', 'mov.l r7,@-r15', 'mov.l r8,@-r15', 'mov.l r9,@-r15',
          'mov.l @(36,r15),r5', 'mov.l @(40,r15),r6', 'mov.l L_o8dl,r1', 'mov.w L_o8c0,r0', 'add r0,r1',
          'mov.l L_o8mk,r2', 'mov.b @r2,r2', 'extu.b r2,r2', 'shlr2 r2', 'shlr r2', 'mov.l L_o8ms,r3', 'add #12,r3',
          'mov #4,r4', 'mov #5,r8', 'mov.l L_o8lx,r9',
          'df_l:', 'mov #0,r0'] + ['mov.l r0,@(%d,r1)' % (4 * i) for i in range(16)] + [
          'mov.l r5,@r1', 'mov.l r6,@(4,r1)', 'mov r2,r0', 'tst #1,r0', 'bt df_e',
          'mov.l @r3,r0', 'mov.l @(4,r9),r7', 'cmp/eq r0,r7', 'bf df_m', 'mov.l @r9,r7', 'shlr16 r7', 'cmp/eq r4,r7',
          'bf df_m'] + sum((['mov.l @(%d,r9),r0' % (4 * i), 'mov.l r0,@(%d,r1)' % (8 + 4 * i)] for i in
                            list(range(1, 12)) + [0]), []) + [
          'bra df_n', 'nop',
          'df_m:', 'mov.l @r3,r0', 'mov.l r0,@(12,r1)',
          'mov #-1,r7', 'mov.l r7,@(16,r1)', 'mov r0,r7', 'add r0,r7', 'add r0,r7', 'mov.l L_o8cd,r0',
          'dmulu.l r7,r0', 'sts mach,r0', 'shlr2 r0', 'shlr2 r0',
          'mov.l r0,@(20,r1)', 'mov r4,r0', 'shll16 r0', 'or #4,r0', 'mov.l r0,@(8,r1)', 'bra df_n', 'nop',
          'df_e:', 'mov #-1,r0', 'mov.l r0,@(8,r1)',
          'df_n:', 'add #64,r1', 'add #4,r3', 'add #1,r4', 'add #56,r9', 'shlr r2', 'dt r8', 'bf df_l',
          # P8: the record of this track (p8key) gets its hot 4..8 now (o8_recsync)
          'mov.l L_o8pk,r1', 'mov.l r5,@r1', 'mov.l r6,@(4,r1)', 'sts.l pr,@-r15', 'bsr o8_recsync', 'nop',
          'lds.l @r15+,pr'] + ([
          # (the load latch, pre8 CO_LDK) this cue list is the latched load's track (key bytes 0..2 and word
          # 1, as keq): its cue list is built (CO_LDS 1) - co_auto then tells a load whose decision the GUI never took
          # (PERFORM closed, a crossing's cue list came next) from one still waiting for its cue list.  Interrupts masked
          # (the deck / MidManager tasks set the latch); r7 is one of the saved registers
          # o8_recsync's stock FUN_08d902f8 / o8_recfill use r5 / r6: the key again from the frame
          'mov.l @(36,r15),r5', 'mov.l @(40,r15),r6',
          'mov.l L_o8ldk,r1', pre8._stc(7), 'mov r7,r0', 'or #240,r0', pre8._ldc(0),
          'mov.l @r1,r0', 'shll8 r0', 'tst r0,r0', 'bt df_ldx', 'mov r5,r2', 'shll8 r2', 'cmp/eq r0,r2', 'bf df_ldx',
          'mov.l @(4,r1),r0', 'cmp/eq r0,r6', 'bf df_ldx', 'mov #1,r0', 'mov.l r0,@(%d,r1)' % (pre8.CO_LDS - pre8.CO_LDK),
          'df_ldx:', pre8._ldc(7)] if co is not None else []) + [
          # (nothing to reset here: a CALL's request / press are dropped by the deck task itself when INFO is no longer
          # the tap's track (o8_callstep))
          'mov.l @r15+,r9',
          'mov.l @r15+,r8', 'mov.l @r15+,r7', 'mov.l @r15+,r6', 'mov.l @r15+,r5', 'mov.l @r15+,r4',
          'mov.l @r15+,r3', 'mov.l @r15+,r2', 'mov.l @r15+,r1', 'mov.l L_o8hr,r0', 'jmp @r0', 'nop',
          '.align 2', 'L_o8c0: .word 0xc0', '.align 4', 'L_o8cd: .long 0xcccccccd',
          'L_o8dl: .long %#x' % ram['dl'], 'L_o8mk: .long %#x' % hs['VAR_MASK'], 'L_o8ms: .long %#x' % hs['MSTAB'],
          'L_o8hr: .long %#x' % hs['HOOK_RESUME'], 'L_o8pk: .long %#x' % ram['p8key0'],
          'L_o8lx: .long %#x' % hs['LINKEXT']] + (
          ['L_o8ldk: .long %#x' % (co + pre8.CO_LDK)] if co is not None else [])
    L += p8_routines(ram, hs)
    # o8_mirror(r2 = MK2 context): the deck's 9-slot view of the engine, both banks: slot records 0x68 (MK2 0x80:
    # +0x00..+0x57 alike, the MK2 inserts 6 words at +0x58) and array B 0x44 (MK2 0x50: 12 bytes inserted after
    # +0x34).  Keeps every register but r0.  The MK2's two banks are contiguous (9 x 0x80 / 9 x 0x50 each); the deck's
    # copies are not: layout() aligns every range to 16 bytes, so mrb = mra + 0x3b0 (9 x 0x68 = 0x3a8) and mbb = mba +
    # 0x270 (9 x 0x44 = 0x264).  After bank A's 9 entries the destination moves to mrb / mbb - bank B written
    # straight after bank A would make every deck read of bank B (the loop OUT records: a hot loop recorded
    # while a loop plays takes its end from them) see its record 2 words early (array B: 3 words).
    L += ['.align 2', 'o8_mirror:', 'mov.l r4,@-r15', 'mov.l r5,@-r15', 'mov.l r6,@-r15', 'mov.l r7,@-r15',
          'mov.w L_o8508,r0', 'mov r2,r5', 'add r0,r5', 'mov.l L_o8mr,r6', 'mov #18,r7',
          'om_r:', 'mov #22,r4', 'om_r1:', 'mov.l @r5+,r0', 'mov.l r0,@r6', 'add #4,r6', 'dt r4', 'bf om_r1',
          'add #24,r5', 'mov #4,r4', 'om_r2:', 'mov.l @r5+,r0', 'mov.l r0,@r6', 'add #4,r6', 'dt r4', 'bf om_r2',
          'dt r7', 'bt om_rx', 'mov #9,r0', 'cmp/eq r0,r7', 'bf om_r',
          'mov.l L_o8mrb,r6', 'bra om_r', 'nop',
          'om_rx:',
          'mov.w L_o8e58,r0', 'mov r2,r5', 'add r0,r5', 'mov.l L_o8mb,r6', 'mov #18,r7',
          'om_b:', 'mov #13,r4', 'om_b1:', 'mov.l @r5+,r0', 'mov.l r0,@r6', 'add #4,r6', 'dt r4', 'bf om_b1',
          'add #12,r5', 'mov #4,r4', 'om_b2:', 'mov.l @r5+,r0', 'mov.l r0,@r6', 'add #4,r6', 'dt r4', 'bf om_b2',
          'dt r7', 'bt om_bx', 'mov #9,r0', 'cmp/eq r0,r7', 'bf om_b',
          'mov.l L_o8mbb,r6', 'bra om_b', 'nop',
          'om_bx:',
          'mov.l @r15+,r7', 'mov.l @r15+,r6', 'mov.l @r15+,r5', 'rts', 'mov.l @r15+,r4',
          '.align 2', 'L_o8508: .word 0x508', 'L_o8e58: .word 0xe58', '.align 4',
          'L_o8mr: .long %#x' % ram['mra'], 'L_o8mb: .long %#x' % ram['mba'],
          'L_o8mrb: .long %#x' % ram['mrb'], 'L_o8mbb: .long %#x' % ram['mbb']]
    return L


def msg_lines(ram):
    """msg_copy (r4 = the MK2-form command, r0..r3 free): cmd 1 of the builders hooked by o8_sub (subcommand slot + 4)
    and o8_sub2 (current hot cue + 4) -> the MK2's subcommand (VAR_SUB = slot / current + 6); VAR_SUB is cleared by the
    next cmd 1 in any case.
    cmd 3 -> its subcommand the MK2's for D..H too.  The deck builds cmd 3 in three places: FUN_08d2f500
    (+0x24 = slot ? slot + 4 : 2, slot = the current hot cue or 0 - its callers: the reply handler FUN_08d2fdd4 at
    0x08d2fe7e / 0x08d2fee8, FUN_08d37fd4, FUN_08d38022, FUN_08d3809a, FUN_08d38152, FUN_08d3fcec) and FUN_08d2f5aa /
    FUN_08d2f638 (+0x24 = 1).  The MK2's twin FUN_0947a766 maps the slot through FUN_09479a16 (its third user, with
    the press and the loop builder): D..H = 10..14.  So 8..12 can only be D..H and goes out + 2 (no state needed;
    VAR_SUB is not touched).  Interpreter: verify_pre8 'MK2 twin' (every slot, against FUN_0947a766 on the MK2 app)."""
    return ['mov.l @(8,r4),r0', 'cmp/eq #3,r0', 'bt o8m_3', 'cmp/eq #1,r0', 'bf o8m_x',
            'mov.l L_o8vs2,r1', 'mov.l @r1,r2', 'tst r2,r2',
            'bt o8m_x', 'mov #0,r0', 'mov.l r0,@r1', 'mov.l @(36,r4),r0', 'add #2,r0', 'cmp/eq r2,r0', 'bf o8m_x',
            'mov.l r2,@(36,r4)', 'bra o8m_x', 'nop',
            'o8m_3:', 'mov.l @(36,r4),r0', 'add #-8,r0', 'mov #5,r1', 'cmp/hs r1,r0', 'bt o8m_x', 'add #10,r0',
            'bra o8m_x', 'mov.l r0,@(36,r4)',
            '.align 4', 'L_o8vs2: .long %#x' % ram['vsub'], 'o8m_x:']


def old4_fill_spans():
    """the 4-slot arrays mirror_sync does not write: [(address, words)] = the records of both
    banks (mra + mrb, one run) and array B of both banks (mba + mbb, one run) = ctxmap.OLD4_RECS / OLD4_ARRB"""
    r = {name: (lo, n) for lo, n, name, nn in RANGES}
    out = []
    for a, b, (off, size) in (('mra', 'mrb', ctxmap.OLD4_RECS), ('mba', 'mbb', ctxmap.OLD4_ARRB)):
        assert r[a][0] + r[a][1] == r[b][0] and r[a][1] + r[b][1] == size and r[a][0] == 0x09d24340 + off
        out.append((r[a][0], size // 4))
    return out


def mirror_lines():
    """mirror_sync tail (r2 = MK2 context; r0, r1, r8 free).  MIRROR_FILL (debug): then o8_fill, which
    writes FILL_WORD over the 4-slot records + array B (old4_fill_spans) and keeps every register but r0"""
    L = ['mov.l L_o8om,r0', 'jsr @r0', 'nop']
    if not MIRROR_FILL:
        return L + ['bra o8ms_x', 'nop', '.align 4', 'L_o8om: .long o8_mirror', 'o8ms_x:']
    print('own8: MK2CORE_MIRROR_FILL=1 - DEBUG build, mirror_sync fills the 4-slot records + array B with 0x%08x '
          '(emulator test, not for the player)' % FILL_WORD, file=sys.stderr)
    (ra, rn), (ba, bn) = old4_fill_spans()
    return L + ['mov.l L_o8fl,r0', 'jsr @r0', 'nop', 'bra o8ms_x', 'nop', '.align 4', 'L_o8om: .long o8_mirror',
                'L_o8fl: .long o8_fill',
                'o8_fill:', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l L_o8fv,r0',
                'mov.l L_o8fa,r1', 'mov.w L_o8fn,r2',
                'of_a:', 'mov.l r0,@r1', 'dt r2', 'bf/s of_a', 'add #4,r1',
                'mov.l L_o8fb,r1', 'mov.w L_o8fm,r2',
                'of_b:', 'mov.l r0,@r1', 'dt r2', 'bf/s of_b', 'add #4,r1',
                'mov.l @r15+,r2', 'rts', 'mov.l @r15+,r1',
                '.align 2', 'L_o8fn: .word %d' % rn, 'L_o8fm: .word %d' % bn, '.align 4',
                'L_o8fa: .long %#x' % ra, 'L_o8fb: .long %#x' % ba, 'L_o8fv: .long %#x' % FILL_WORD,
                'o8_fill_end:', 'o8ms_x:']


def code_literals(img, B, skip):
    """(literal address, value) of every mov.l @(disp,pc) in the image outside the skipped ranges"""
    n = len(img)
    out = {}
    for off in range(0, n - 2, 2):
        pc = B + off
        if any(lo <= pc < hi for lo, hi in skip):
            continue
        op = img[off] | img[off + 1] << 8
        if op >> 12 != 0xd:
            continue
        t = (pc & ~3) + 4 + (op & 0xff) * 4
        if t - B + 4 > n or any(lo <= t < hi for lo, hi in skip):
            continue
        out.setdefault(t, (struct.unpack_from('<I', img, t - B)[0], pc))
    return out


def p8_routines(ram, hs):
    """the deck processor / record task for 8 hot cues (P8): see P8 above (o8_recfill, o8_recsync, o8_tblcopy,
    o8_recinit, hx_cue, hx_stage, o8_twait, o8_tslot)"""
    fpm = lambda m: ['sts fpscr,r2', 'and %s,r2' % m, 'lds r2,fpscr']
    L = []
    # o8_recfill(r4 = a record): its cue entries 14..18 = hot 4..8.  The track whose 8-cue model is current (p8key,
    # from dl_fill): a present hot h from its full record in hc4's LINKEXT when that holds the model's hot number and ms
    # (+0x00..+0x2f - loops kept; +0x30..+0x37 = the comment, 0: never shared, never freed twice),
    # else from the model (hot << 16 | 4, ms, loop end -1, half-frames, the rest 0); any other: absent (-1).
    # Half-frames = floor(3 ms / 20) as dl_fill's. Leaf; uses r0..r7, MACL / MACH kept.
    L += ['.align 2', 'o8_recfill:', 'sts.l macl,@-r15', 'sts.l mach,@-r15', 'mov.l L_rfkey,r1', 'mov.l @(20,r4),r0',
          'mov.l @r1,r2', 'mov #0,r7', 'cmp/eq r2,r0', 'bf rf_go', 'mov.l @(24,r4),r0', 'mov.l @(4,r1),r2',
          'cmp/eq r2,r0', 'movt r7',
          'rf_go:', 'mov.w L_rf6b8,r0', 'add r0,r4', 'mov #4,r5',
          'rf_l:', 'mov r4,r3', 'mov #14,r6', 'mov #0,r0', 'rf_z:', 'mov.l r0,@r3', 'dt r6', 'bf/s rf_z', 'add #4,r3',
          'mov #-1,r0', 'mov.l r0,@r4', 'tst r7,r7', 'bt rf_n',
          'mov.l L_rfmask,r1', 'mov.b @r1,r0', 'extu.b r0,r0', 'mov r5,r2', 'add #-1,r2', 'mov #0,r6', 'sub r2,r6',
          'shld r6,r0', 'tst #1,r0', 'bt rf_n',
          'mov.l L_rfms,r1', 'mov r2,r0', 'shll2 r0', 'mov.l @(r0,r1),r0',
          'mov r5,r6', 'add #-4,r6', 'mov r6,r1', 'shll2 r1', 'shll r1', 'shll2 r6', 'shll2 r6', 'shll2 r6', 'sub r1,r6',
          'mov.l L_rflx,r1', 'add r1,r6', 'mov.l @(4,r6),r1', 'cmp/eq r0,r1', 'bf rf_m', 'mov.l @r6,r1', 'shlr16 r1',
          'cmp/eq r5,r1', 'bf rf_m'] + sum((['mov.l @(%d,r6),r1' % (4 * i), 'mov.l r1,@(%d,r4)' % (4 * i)]
                                             for i in range(12)), []) + [
          'bra rf_n', 'nop',
          'rf_m:', 'mov r5,r0', 'shll16 r0', 'or #4,r0', 'mov.l r0,@r4',
          'mov.l L_rfms,r1', 'mov r2,r0', 'shll2 r0', 'mov.l @(r0,r1),r0', 'mov.l r0,@(4,r4)',
          'mov #-1,r1', 'mov.l r1,@(8,r4)', 'mov r0,r1', 'add r0,r1', 'add r0,r1', 'mov.l L_rfcd,r0',
          'dmulu.l r1,r0', 'sts mach,r0', 'shlr2 r0', 'shlr2 r0',
          'mov.l r0,@(12,r4)',
          'rf_n:', 'add #56,r4', 'add #1,r5', 'mov r5,r0', 'cmp/eq #9,r0', 'bf rf_l',
          'lds.l @r15+,mach', 'rts', 'lds.l @r15+,macl',
          '.align 2', 'L_rf6b8: .word 0x6b8', '.align 4', 'L_rfcd: .long 0xcccccccd',
          'L_rfkey: .long %#x' % ram['p8key0'], 'L_rfmask: .long %#x' % hs['VAR_MASK'], 'L_rfms: .long %#x' % hs['MSTAB'],
          'L_rflx: .long %#x' % hs['LINKEXT']]
    # o8_recsync: the record of the track dl_fill just built (find FUN_08d902f8(p8key)) gets its hot 4..8 now
    L += ['.align 2', 'o8_recsync:', 'sts.l pr,@-r15', 'mov.l L_rskey,r4', 'mov.l L_rsfpm,r1'] + fpm('r1') + [
          'mov.l L_rsfind,r1', 'jsr @r1', 'nop', 'tst r0,r0', 'bt rs_o', 'bsr o8_recfill', 'mov r0,r4',
          'rs_o:', 'lds.l @r15+,pr', 'rts', 'nop', '.align 4',
          'L_rskey: .long %#x' % ram['p8key0'], 'L_rsfpm: .long 0xffe7ffff', 'L_rsfind: .long 0x08d902f8']
    # o8_tblcopy(r4 = record + 0x3a8, r5 = a 14-entry cue table, r6 = 0x310): FUN_08d905ae's copy, then entries 14..18
    L += ['.align 2', 'o8_tblcopy:', 'sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov r4,r8', 'mov.l L_tcmc,r1', 'jsr @r1',
          'nop', 'mov.w L_tc3a8,r0', 'mov r8,r4', 'bsr o8_recfill', 'sub r0,r4',
          'mov.l @r15+,r8', 'lds.l @r15+,pr', 'rts', 'nop',
          '.align 2', 'L_tc3a8: .word 0x3a8', '.align 4', 'L_tcmc: .long 0x08e1d2e0']
    # o8_recinit(r4 = a record of the old cache): the cache init's per-record call -> the same record of the new one
    # (the first clears the whole new cache), then the stock record init FUN_08d90144 on it
    L += ['.align 2', 'o8_recinit:', 'sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov.l L_rio,r0', 'mov r4,r1', 'sub r0,r1',
          'mov.l L_rin,r8', 'mov.w L_rios,r2', 'mov.w L_rins,r3',
          'ri_l:', 'cmp/hs r2,r1', 'bf ri_f', 'sub r2,r1', 'bra ri_l', 'add r3,r8',
          'ri_f:', 'mov.l L_rin,r0', 'cmp/eq r0,r8', 'bf ri_c', 'mov r8,r4', 'mov #0,r5', 'mov.l L_risz,r6',
          'mov.l L_rifpm,r1'] + fpm('r1') + ['mov.l L_rims,r1', 'jsr @r1', 'nop',
          'ri_c:', 'mov r8,r4', 'mov.l @r15+,r8', 'lds.l @r15+,pr', 'mov.l L_rif,r1', 'jmp @r1', 'nop',
          '.align 2', 'L_rios: .word %#x' % OLDSZ, 'L_rins: .word %#x' % NEWSZ, '.align 4',
          'L_rio: .long %#x' % CACHE, 'L_rin: .long %#x' % NEWREC, 'L_risz: .long %#x' % (NREC * NEWSZ),
          'L_rifpm: .long 0xffe7ffff', 'L_rims: .long 0x08e1d954', 'L_rif: .long 0x08d90144']
    # hx_cue (the processor's record path, its cue table write, from 0x08d80d44: r0 = hot, r6 = the record,
    # @(104,r15) = the cue entry, r14 = the FPSCR mask): hot 3..8 -> entry 10 + hot (hot 3 = the stock +0x680)
    L += ['.align 2', 'hx_cue:', 'mov r0,r1', 'add #-3,r1', 'mov #5,r2', 'cmp/hi r2,r1', 'bt hc_j',
          'mov r0,r1', 'add #10,r1', 'mov r1,r2', 'shll2 r2', 'shll r2', 'shll2 r1', 'shll2 r1', 'shll2 r1', 'sub r2,r1',
          'mov.w L_hc3a8,r2', 'add r2,r1', 'add r1,r6', 'mov r6,r4', 'mov #104,r0', 'mov.l @(r0,r15),r5',
          'mov #56,r6'] + fpm('r14') + ['mov.l L_hcmc,r7', 'jsr @r7', 'nop'] + fpm('r14') + [
          'hc_j:', 'mov.l L_hcj,r1', 'jmp @r1', 'nop',
          '.align 2', 'L_hc3a8: .word 0x3a8', '.align 4', 'L_hcmc: .long 0x08e1d2e0', 'L_hcj: .long 0x08d80d48']
    # hx_stage (the processor's record path, staging, from 0x08d80dc2: r0 = hot, not 1 / 2): 3 -> the stock block,
    # 4..8 -> key + entry into our staging slot hot - 4, event 0x100 << (hot - 4) to the record task (error 0x140 as the
    # stock hot-3 block), then the stock join; else the stock error 0x141
    L += ['.align 2', 'hx_stage:', 'cmp/eq #3,r0', 'bt hs_3', 'mov r0,r1', 'add #-4,r1', 'mov #4,r2', 'cmp/hi r2,r1',
          'bt hs_e', 'mov r0,r1', 'add #-4,r1', 'shll2 r1', 'shll2 r1', 'shll2 r1', 'mov.l L_hsst,r14', 'add r1,r14',
          'mov.l @r15,r2', 'mov.l @(4,r15),r1', 'mov.l r2,@r14', 'mov.l r1,@(4,r14)',
          'mov r14,r4', 'add #8,r4', 'mov #104,r0', 'mov.l @(r0,r15),r5', 'mov #56,r6',
          'mov #120,r0', 'mov.l @(r0,r15),r13'] + fpm('r13') + ['mov.l L_hsmc,r1', 'jsr @r1', 'nop',
          'mov.l L_hsst,r1', 'mov r14,r5', 'sub r1,r5', 'shlr2 r5', 'shlr2 r5', 'shlr2 r5',
          'mov #1,r0', 'shll8 r0', 'shld r5,r0', 'mov r0,r5', 'mov.l L_hsev,r1', 'mov.l @r1,r4'] + fpm('r13') + [
          'mov.l L_hsset,r1', 'jsr @r1', 'nop', 'tst r0,r0', 'bt hs_ok', 'mov r0,r4', 'mov.w L_hs140,r5'] + fpm('r13') + [
          'mov.l L_hserr,r1', 'jsr @r1', 'nop',
          'hs_ok:'] + fpm('r13') + ['mov #120,r0', 'mov.l @(r0,r15),r13', 'mov.l L_hsj,r1', 'jmp @r1', 'nop',
          'hs_3:', 'mov.l L_hs3,r1', 'jmp @r1', 'nop', 'hs_e:', 'mov.l L_hse,r1', 'jmp @r1', 'nop',
          '.align 2', 'L_hs140: .word 0x140', '.align 4', 'L_hsst: .long %#x' % ram['stg8'], 'L_hsmc: .long 0x08e1d2e0',
          'L_hsev: .long 0x0a8bcdc8', 'L_hsset: .long 0x08e009ac', 'L_hserr: .long 0x08cfc7cc',
          'L_hsj: .long 0x08d80f54', 'L_hs3: .long 0x08d80f08', 'L_hse: .long 0x08d80f68']
    # o8_twait: the record task's event wait (r4 the event object, r5 -1, r6 1, r7 = &bits, @r15 the time-out): the
    # stock wait, then each of our bits 0x100..0x1000 -> FUN_08d90b6c(slot 3..7, r5 = the bits left), as the task's own
    # loop does with 1 / 2 / 4 and slots 0..2
    L += ['.align 2', 'o8_twait:', 'mov.l @r15,r0', 'sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov.l r9,@-r15', 'mov r7,r8',
          'mov.l r0,@-r15', 'mov.l L_twf,r0', 'jsr @r0', 'nop', 'add #4,r15', 'mov r0,r9',
          'tw_l:', 'mov.l @r8,r0', 'mov.w L_twm,r1', 'tst r1,r0', 'bt tw_o', 'mov #3,r4', 'mov #1,r2', 'shll8 r2',
          'tw_b:', 'tst r2,r0', 'bf tw_h', 'add #1,r4', 'bra tw_b', 'shll r2',
          'tw_h:', 'not r2,r2', 'and r2,r0', 'mov.l r0,@r8', 'mov r0,r5', 'mov.l L_twfpm,r1'] + fpm('r1') + [
          'mov.l L_twrec,r1', 'jsr @r1', 'nop', 'bra tw_l', 'nop',
          'tw_o:', 'mov r9,r0', 'mov.l @r15+,r9', 'mov.l @r15+,r8', 'lds.l @r15+,pr', 'rts', 'nop',
          '.align 2', 'L_twm: .word 0x1f00', '.align 4', 'L_twf: .long 0x08e00ce8', 'L_twfpm: .long 0xffe7ffff',
          'L_twrec: .long 0x08d90b6c']
    # o8_tslot (FUN_08d90b6c, the slot dispatch's else, 0x08d90d64: r14 = the slot, r13 = the FPSCR mask, @r15 = the
    # 0x404 message): slot 3..7 does what the slot 0..2 blocks do (lock, entry -> message + 0x70, key words -> +0x24 /
    # +0x28, unlock) with our staging slot r14 - 3; else the stock error 0x80c; then the stock join with r2 = FPSCR & mask
    L += ['.align 2', 'o8_tslot:', 'mov r14,r0', 'mov #3,r1', 'cmp/ge r1,r0', 'bf ts_e', 'mov #7,r1', 'cmp/gt r1,r0',
          'bt ts_e', 'add #-3,r0', 'shll2 r0', 'shll2 r0', 'shll2 r0', 'mov.l L_tsst,r12', 'add r0,r12'] + fpm('r13') + [
          'mov.l L_tslk,r1', 'jsr @r1', 'nop', 'mov.l r0,@(40,r15)',
          'mov.l @r15,r4', 'add #112,r4', 'mov r12,r5', 'add #8,r5', 'mov #56,r6'] + fpm('r13') + [
          'mov.l L_tsmc,r1', 'jsr @r1', 'nop',
          'mov r12,r4'] + fpm('r13') + ['mov.l L_tsk0,r1', 'jsr @r1', 'nop', 'mov.l @r15,r1', 'mov.l r0,@(36,r1)',
          'mov r12,r4'] + fpm('r13') + ['mov.l L_tsk1,r1', 'jsr @r1', 'nop', 'mov.l @r15,r1', 'mov.l r0,@(40,r1)',
          'mov.l @(40,r15),r4'] + fpm('r13') + ['mov.l L_tsul,r1', 'jsr @r1', 'nop', 'bra ts_j', 'nop',
          'ts_e:', 'mov r14,r4', 'mov.w L_ts80c,r5'] + fpm('r13') + ['mov.l L_tser,r1', 'jsr @r1', 'nop',
          'ts_j:', 'sts fpscr,r2', 'and r13,r2', 'mov.l L_tsj,r1', 'jmp @r1', 'nop',
          '.align 2', 'L_ts80c: .word 0x80c', '.align 4', 'L_tsst: .long %#x' % ram['stg8'], 'L_tslk: .long 0x08cfc160',
          'L_tsmc: .long 0x08e1d2e0', 'L_tsk0: .long 0x08cfb352', 'L_tsk1: .long 0x08cfb356', 'L_tsul: .long 0x08cfc186',
          'L_tser: .long 0x08cfc7cc', 'L_tsj: .long 0x08d90d74']
    return L


def _stub_r1(a):
    """mov.l @(lit),r1 ; jmp @r1 ; nop [; nop] ; .long -> (halfwords, literal address)"""
    lit = ((a + 4) & ~3) + 4 if (a & 2) == 0 else (a & ~3) + 8
    hw = [0xd100 | (lit - ((a & ~3) + 4)) // 4, 0x412b, 0x0009]
    while a + 2 * len(hw) < lit:
        hw.append(0x0009)
    return hw, lit


def apply(out, B, img_in, ram, L, hs, skip, R, gate=None):
    """patch the deck in out (bytearray, base B).  img_in = the input image (where the code literals are found),
    skip = [lo, hi) ranges that are not 700 code (the dead old core, the old DSP program area).  Returns the list of
    (address, bytes) changed outside the literal relocation, and the relocated literal addresses."""
    u16 = lambda a: struct.unpack_from('<H', out, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', out, a - B)[0]
    changed = []

    def put16(a, hw):
        struct.pack_into('<%dH' % len(hw), out, a - B, *hw)
        changed.append((a, 2 * len(hw)))

    def put32(a, v):
        struct.pack_into('<I', out, a - B, v)
        changed.append((a, 4))

    # 1. the tables: every code literal pointing into a stock table -> the same place in the new one
    lits = code_literals(img_in, B, skip)
    reloc = {}
    by = {}
    for t, (v, pc) in sorted(lits.items()):
        p = v & 0x1fffffff
        n = remap(ram, p)
        if n is None:
            continue
        assert u32(t) == v, 'literal %#x changed before own8 (%#x)' % (t, u32(t))
        nv = (v & 0xe0000000) | n if v >= 0x80000000 else n
        struct.pack_into('<I', out, t - B, nv)
        reloc[t] = (v, nv)
        name = [r[2] for r in RANGES if r[0] <= p < r[0] + r[1]][0]
        by[name] = by.get(name, 0) + 1
    R('own8: %d code literals moved to the 9-slot tables: %s' % (len(reloc), by))
    # 2. immediates and blocks
    for a, old, new in IMM:
        assert u16(a) == old, 'own8: %#x is %#06x, expected %#06x' % (a, u16(a), old)
        put16(a, [new])
    for a, old, new in BLOCKS:
        got = [u16(a + 2 * i) for i in range(len(old))]
        assert got == old, 'own8: block %#x is %s' % (a, [hex(x) for x in got])
        put16(a, new)
    for a, old, new, lit, lab in CALLS:
        got = [u16(a + 2 * i) for i in range(len(old))]
        assert got == old, 'own8: call site %#x is %s' % (a, [hex(x) for x in got])
        assert lit == a + 2 * len(new) and lit % 4 == 0
        put16(a, new)
        put32(lit, L[lab])
    for e, old, lab in ENTRY + HOOKS:
        got = [u16(e + 2 * i) for i in range(len(old))]
        assert got == old, 'own8: entry %#x is %s' % (e, [hex(x) for x in got])
        hw, lit = _entry_stub(e)
        if (e, old, lab) in HOOKS:          # the routine re-does exactly the displaced instructions
            assert lit + 4 == e + 2 * len(old), 'own8: hook at %#x does not cover its stub' % e
        put16(e, hw)
        put32(lit, L[lab])
    # 3. the 8-hot-cues stage: its cue-source hook resumes through dl_fill; its REC records straight into the letter's
    # own slot (hc4 VAR_P8 below), its rp_fn stays FUN_08d39940
    assert u32(hs['L_resume']) == hs['HOOK_RESUME'], 'hc4 L_resume changed'
    put32(hs['L_resume'], L['o8_dlfill'])
    assert u32(hs['rp_fn']) == F_REC, 'hc4 rp_fn changed'
    # 4. P8: the deck processor / record task / record cache for hot 1..8
    for a, old, new in P8_IMM:
        got = [u16(a + 2 * i) for i in range(len(old))]
        assert got == old, 'P8: %#x is %s' % (a, [hex(x) for x in got])
        put16(a, new)
    for a, old, new in P8_LITS:
        assert u32(a) == old, 'P8: pool word %#x is %#x' % (a, u32(a))
        put32(a, L[new] if isinstance(new, str) else new)
    for a, old, lab in P8_STUBS:
        got = [u16(a + 2 * i) for i in range(len(old))]
        assert got == old, 'P8: stub site %#x is %s' % (a, [hex(x) for x in got])
        hw, lit = _stub_r1(a)
        assert lit + 4 <= a + 2 * len(old), 'P8: stub at %#x does not fit' % a
        put16(a, hw)
        put32(lit, L[lab])
    # the bridge goes: hc4 records / deletes with the letter's own number, the processor checks its own records
    put32(hs['VAR_P8'], 1)
    assert u32(0x08d817e8) == hs['del_chk'] and u32(0x08d81adc) == hs['del_send'], 'P8: hc4 delete literals'
    put32(0x08d817e8, 0x08d93fc6)       # FUN_08d93fc6 itself (now hot 1..8), not hc4's del_chk
    put32(0x08d81adc, 0x08cfbd54)       # the stock send thunk, not hc4's del_send
    # 4b. (the load latch; carry builds: pre8 emits co_ldhook only with carry on) the deck's 0x40f handler
    # FUN_08d31c14 starts every browse / LINK load with FUN_08d3a0ec through the pool word 0x08d31e7c (its only reader
    # 0x08d31dc6, FUN_08d3a0ec's only caller): -> co_ldhook (the latch, then FUN_08d3a0ec)
    if 'co_ldhook' in L:
        import pre8
        assert u32(pre8.LD40F_LIT) == pre8.F_LOAD40F, 'own8: the 0x40f handler\'s load-start pool word changed'
        put32(pre8.LD40F_LIT, L['co_ldhook'])
        R('own8: the 0x40f handler\'s load start (pool word %#x) -> co_ldhook %#x (the load latch), then %#x' % (
            pre8.LD40F_LIT, L['co_ldhook'], pre8.F_LOAD40F))
    # 5. 8 keys: hc4's press_pump asserts its pad through tw_keybit(r0): -> o8_keyon (mov.l @(lit),r1 ; jmp @r1 ; nop ...)
    kb = hs['tw_keybit']
    assert u16(kb) == 0xd1 << 8 | u16(kb) & 0xff and u16(kb + 2) == 0x2008, 'hc4 tw_keybit changed'
    lit = ((kb + 4) & ~3) + 4 if (kb & 2) == 0 else (kb & ~3) + 8
    hw = [0xd100 | (lit - ((kb & ~3) + 4)) // 4, 0x412b, 0x0009]
    while kb + 2 * len(hw) < lit:
        hw.append(0x0009)
    put16(kb, hw)
    put32(lit, L['o8_keyon'])
    # 6. the gated hot cues: the PLAY handlers' pool words -> the latch wrappers, the engine
    # flag the GATE button (stage 3b) shows itself by
    if gate is not None:
        # the PLAY latch wrappers g_playA..D are the Tweaks stage GATE CUE's (Combined s15i,
        # on the same G_STATE): here only asserted in place (each pool word re-pointed off its stock handler)
        for a, old, lab in GATE_PLAY_POOLS:
            assert u32(a) != old and 0x08000000 <= u32(a) < 0x09300000, \
                'gate: pool word %#x is %#x - the Tweaks GATE CUE stage (s15i) did not wrap it' % (a, u32(a))
        assert u32(gate['GATE_ENG']) == 0 and u32(gate['VAR_GATE']) == 0, 'gate: stage 3b words not as built'
        put32(gate['GATE_ENG'], 1)
        R('own8: gated hot cues (T6-13): PLAY pool words %s wrapped by Tweaks s15i, o8_garm / o8_gstep in the key step, '
          'GATE_ENG %#x = 1 (VAR_GATE %#x, G_STATE %#x, G_SLOT %#x)' % (
              ', '.join('%#x' % a for a, _, _ in GATE_PLAY_POOLS), gate['GATE_ENG'], gate['VAR_GATE'],
              gate['G_STATE'], gate['G_SLOT']))
    R('own8: %d immediates, %d blocks, %d call sites, %d replaced functions, %d hooks (8 keys: key step -> o8_kstep, '
      'hc4 tw_keybit -> o8_keyon); hc4 cue-source resume -> o8_dlfill, REC -> FUN_08d39940 (P8); tables at %#x..%#x; '
      'P8: record cache -> %#x (%d x %#x), %d patches, %d pool words, %d stubs, the bridge off' % (
          len(IMM), len(BLOCKS), len(CALLS), len(ENTRY), len(HOOKS), min(ram.values()), max(ram.values()) + 4,
          NEWREC, NREC, NEWSZ, len(P8_IMM), len(P8_LITS), len(P8_STUBS)))
    return changed, reloc


# ------------------------------------------------------------------ hc4's dead stock-DSP paths
# The 8 hot cues stage (hc4, stage 2) is shared with the 'full' build, where its 3-slot LRU / register-on-press / delete
# bridge still runs; on route B (own8 / P8: VAR_P8 = 1, eng_jump -> pe_jump, the poster and the press literals stock again,
# the delete literals stock again, tw_keybit -> o8_keyon) those parts can never run.  Here, in s20 only (hc4.s and the
# 'full' build stay byte for byte as they are), they are zero-filled - a stray entry is a clean illegal-instruction
# exception - after asserting every byte of each range is the reviewed one (the stage-2 labels at these addresses and a
# SHA-256 of the input bytes: a changed stage 2 fails the build instead of zeroing live code), and the two VAR_P8 gates
# whose P8=0 branch leads into a filled range are folded into their P8 branch first (rec_cue, del_cue), so VAR_P8
# is no hidden jump into filler.  The tails of the next gates go too: rec_pump's
# refused tail + rp_padst, rec_send's rs_stock and rs_gate's &7 clamp, the stub's &7 clamp, their
# four VAR_P8 gates folded (each to its P8 branch, with the P8 path's r0 / T where its target does not overwrite them first),
# their VAR_P8 pool words rp_p8 / rs_p8 / L_p8; ui_wrapper's LRU seed + its ui_notauto stores (branched over / to
# ui_noextra) with the SLOT* pool words.  VAR_P8 then has no reader in the image: it stays 1, the P8-build marker the 8 hot
# cues stage's tests read (P8_BUILD).  transplant.py then checks (fw.dead_refs) that no word / pc-relative load / mova / bra /
# bsr / bt / bf of the output points into a filled range and (fw.fall_ins) that no code can run off
# into one; verify_own8.py checks both again, make.sh on the final app.
# the 8 hot cues stage's own interpreter tests (make.sh build_dsp runs them on the dsp* final app)
# skip their stock-DSP cases (verify_delete.py: VAR_P8 poked 0 into rec_pump / rec_send / the stub) and the seeded slot-cache
# parts (verify_padstate.py) only when the app's own syms 'retired' name these ranges and their bytes are zero (hc4_retired.py);
# on the full build they run in full.  Still kept: rec_cue's VAR_RECLET store (rec_pump's give-up path, rec_send
# and the DSP mod's verify_pre8 / verify_carry cases still use it), VAR_HAVEEXT's 0-branches (unreachable:
# build_hc4.py puts 1 in the image and nothing writes 0 - but kept; their
# retirement moves hc4 cave code, so every HC4_DEAD label / SHA row below must then be regenerated with exact new values).
# (lo, hi, label at lo, label at hi ('name+0xoff'), SHA-256[:16] of the input bytes, what)
HC4_DEAD = [
    (0x080fa43c, 0x080fa474, 'tw_keybit+0xc', 'paint_bars', 'c4d545ed1ed711dd',
     "tw_keybit's old body (tk_a / tk_b / tk_done + tk_keybuf): own8 put o8_keyon's stub over its head (HC4-03)"),
    (0x080fa524, 0x080fa55a, 'lru_victim', 'rec_cue', '424ac742eb85e05d',
     'lru_victim / lru_assign: called only by rec_cue\'s P8=0 branch (folded) and eng_jump (filled) (HC4-15)'),
    (0x080fa566, 0x080fa57a, 'rec_cue+0xc', 'rc_slot', 'cffef72591924f01',
     "rec_cue's VAR_P8 gate rest + its LRU branch (HC4-31: folded to bra rc_slot)"),
    (0x080fa5b8, 0x080fa5e8, 'del_cue+0x20', 'dc_p8post', '4cb61e54a22b6044',
     "del_cue's VAR_P8 gate rest + dc_slots .. dc_post (HC4-30, HC4-31: folded to bra dc_p8post)"),
    # the tails kept for the 8 hot cues stage's tests
    (0x080fa6d2, 0x080fa6ee, 'rp_fire+0x1c', 'rp_pop', '21c7df9ba3c39209',
     "rec_pump's VAR_P8 gate rest + its refused tail (HC4-28: the stock-DSP RECLET clear by the deck's pad state; folded to "
     'bra rp_pop ; clrt)'),
    (0x080fa712, 0x080fa716, 'rec_send+0x10', 'rec_send+0x14', '2cd061534471103a',
     "rec_send's VAR_P8 gate rest (folded to bra rec_send+0x14 ; mov #1,r0, the P8 path)"),
    (0x080fa71c, 0x080fa72c, 'rs_stock', 'rs_chk', '5e80f0213f9fe1ce',
     "rs_stock: the stock-DSP rewrite of the entry's hot to the parked letter (HC4-27)"),
    (0x080fa7e0, 0x080fa7ea, 'rs_gate+0x6', 'rs_pop', '0df5131a934c0d55',
     "rs_gate's VAR_P8 gate rest + the stock-DSP D..H loop-bit clamp &7 (HC4-29; folded to mov #1,r0 ; bra rs_pop ; clrt)"),
    (0x080fa7f4, 0x080fa844, 'del_send', 'rc_reclet', '04f30fb4d7e7bec4',
     'del_send / del_chk + dk_fn / dk_dellet, lv_slotuse / lv_slotcue / lv_slotctr, rc_p8 (HC4-13, O8-21: own8 put the '
     'deck processor\'s two literals back to stock; lru_* pools; rec_cue\'s folded gate word)'),
    (0x080fa864, 0x080fa86c, 'rp_p8', 'dc_loop', 'c860a05fd61b78cf',
     "rp_p8 / rp_padst (T5-16c): read only by rec_pump's folded gate and its refused tail (rp_padst no longer relocated to "
     "own8's 9-slot pad-state copy)"),
    (0x080fa87c, 0x080fa888, 'dc_p8', 'dc_buf', '531c91c303e7b72c',
     "dc_p8 / dc_slotcue / dc_dellet: read only by del_cue's folded gate and dc_slots .. dc_post"),
    (0x080fa8a8, 0x080fa8ac, 'rs_p8', 'rs_reclet', 'a77e6ecc43111ead', "rs_p8 (T5-16c): read only by rec_send's two folded gates"),
    (0x080fa8bc, 0x080fa8c0, 'rs_thunk', 'rs_next', 'e8b8bee8e5c45db1', "rs_thunk: read only by del_send's ds_go"),
    (0x080fa8c8, 0x080fa8cc, 'ds_dellet', 'dc_7d7', 'd35c305501882f76', 'ds_dellet: read only by del_send'),
    (0x080fa996, 0x080fa9cc, 'ui_seed', 'ui_noload', '030cf96b7322044c',
     "ui_wrapper's LRU seed (HC4-16: SLOTCUE / SLOTUSE / SLOTCTR at a load; folded to bra ui_noload ; nop)"),
    (0x080faa00, 0x080faa06, 'ui_notauto+0x4', 'ui_noextra', '0b2e0545bfe74383',
     "ui_notauto's SLOTCUE stores (HC4-16; folded to bra ui_noextra ; nop)"),
    (0x080facb4, 0x080facb8, 'ui_blink', 'ui_blkmask', '439a64677a39454f',
     'ui_blink (T5-16c): a pool word no instruction ever loaded (hc4.s), filled so that fw.fall_ins can prove the pool block '
     'before ui_slotcue (every other word of it is read)'),
    (0x080face4, 0x080facf0, 'ui_slotcue', 'ui_region', '18c430eb86951442',
     'ui_slotcue / ui_slotuse / ui_slotctr: read only by the seed and ui_notauto (folded)'),
    (0x080fad82, 0x080fad8c, 'sl_link+0x10', 'sl_lpok', 'ce7d73fcff8314c2',
     "the stub's VAR_P8 gate rest + its stock-DSP D..H loop-bit clamp &7 (folded to bra sl_lpok ; clrt)"),
    (0x080fae08, 0x080fae0c, 'L_p8', 'L_haveext', 'a77e6ecc43111ead', "L_p8 (T5-16c): read only by the stub's folded gate"),
    (0x080faf88, 0x080fafcc, 'eng_hook', 'eng_jump', '3b54543085d4ca2b',
     'eng_hook + eh_* pools: the poster entry is stock again (transplant), TMPL16 / TMPL17 never filled (HC4-07)'),
    (0x080fafd8, 0x080fb124, 'eng_jump+0xc', 'fpclr', '778e49dd698d2441',
     "eng_jump's body (LRU hit / register-on-press, ej_locate, ej_out) + ej_ident: its entry jumps to pe_jump (HC4-04, "
     'HC4-05)'),
    (0x080fb130, 0x080fb18c, 'ej_buf', 'fp_mask', '5ab8f3e22ff28e74',
     'ej_* pools, reg_ack_wrapper + raw_* (the press literals are stock again, HC4-08), ej_slotcue / use / ctr, ej_post '
     '(the poster literal, P8C-16); fpclr 0x080fb124 and fp_mask 0x080fb18c stay (rec_pump / rec_send / del_cue call it)'),
]
# VAR_P8 gate folds: (site, its input halfwords, the new ones, what); the halfwords after the new ones up to the
# end of the input list lie in an HC4_DEAD range.  the new ones end in an unconditional bra +
# its delay slot (any halfwords before them: no control transfer), the bra lands at HC4_FOLD_TO[site]; the folds
# keep the P8 path's r0 (VAR_P8 = 1) and T (0) where the target does not overwrite them before a read: rec_pump returns
# (T = 0 to its caller), rec_send's rs_chk / rs_go hand r0 to the send thunk / rc_hook, the stub resumes the
# stock builder (T = 0); ui_wrapper's two (r0 / r1 / T overwritten at ui_noload, at setvis) carry a nop - the seed's
# r2 = 3 / r3 = -2 are not read after it either: pre8's co_auto writes both before any read, setvis's C calls clobber them
HC4_FOLDS = [
    (0x080fa562, (0xd1b7, 0x6012, 0x2008, 0x8f07), (0xa00a, 0x6983), 'rec_cue: bra rc_slot ; mov r8,r9 (the P8 branch)'),
    (0x080fa5b4, (0xd1b1, 0x6012, 0x2008, 0x8901), (0xa018, 0x6983), 'del_cue: bra dc_p8post ; mov r8,r9 (the P8 branch)'),
    (0x080fa6ce, (0xd165, 0x6012, 0x2008, 0x8b0b), (0xa00e, 0x0008), 'rec_pump: bra rp_pop ; clrt (the P8 branch)'),
    (0x080fa70e, (0xd166, 0x6012, 0x2008, 0x8902), (0xa002, 0xe001), 'rec_send: bra rec_send+0x14 ; mov #1,r0 (the P8 path)'),
    (0x080fa7da, (0xd133, 0x6012, 0x2008, 0x8b03), (0xe001, 0xa005, 0x0008), 'rs_gate: mov #1,r0 ; bra rs_pop ; clrt (P8)'),
    (0x080fa992, (0xd1d4, 0xe200), (0xa01b, 0x0009), 'ui_wrapper: bra ui_noload ; nop (no LRU seed)'),
    (0x080fa9fc, (0xd1b9, 0xe0ff), (0xa003, 0x0009), 'ui_notauto: bra ui_noextra ; nop (no SLOTCUE stores)'),
    (0x080fad7e, (0xd122, 0x6012, 0x2008, 0x8b02), (0xa005, 0x0008), 'stub: bra sl_lpok ; clrt (the P8 branch)'),
]
HC4_FOLD_TO = {0x080fa562: 'rc_slot', 0x080fa5b4: 'dc_p8post', 0x080fa6ce: 'rp_pop', 0x080fa70e: 'rec_send+0x14',
               0x080fa7da: 'rs_pop', 0x080fa992: 'ui_noload', 0x080fa9fc: 'ui_noextra', 0x080fad7e: 'sl_lpok'}


def fold_target(site, new):
    """where the fold `new` at site goes: the target of its bra (new[-2]); None unless new ends
    in bra + a delay slot and nothing before them is a control transfer"""
    from fw import _transfer
    if len(new) < 2 or new[-2] >> 12 != 0xa or any(_transfer(op) for i, op in enumerate(new) if i != len(new) - 2):
        return None
    d = new[-2] & 0xfff
    return site + 2 * (len(new) - 2) + 4 + 2 * (d - 0x1000 if d & 0x800 else d)
# the hc4 code around the filled ranges (fw.dead_refs halfword scan): the cave's code up to CODE_USED_END and 4 KB on both
# sides; hc4's pad art / RAM words (CODE_USED_END .. 0x080fc000) are data
HC4_SCAN = [(0x080f9000, 0x080fb190), (0x080fc000, 0x080fd000)]
# the pool words in HC4_SCAN whose halfwords decode as a reference into a filled range
# (fw.dead_refs) or as a branch into the pool words before one (fw.fall_ins); both decode every other halfword:
# {addr: (label, value)}, each skipped only while it holds that value
HC4_SCAN_DATA = {
    0x080fa844: ('rc_reclet', 0x080fbff0),      # low half bff0 = bsr into 0x080fa828
    0x080fa85c: ('rp_reclet', 0x080fbff0),      # bff0 = bsr into 0x080fa840
    0x080fa8b4: ('rs_maskvar', 0x080fa008),     # a008 = bra into 0x080fa8c8
    0x080fa8c0: ('rs_next', 0x080f8fe0),        # 8fe0 = bf/s into 0x080fa884
    0x080fa914: ('pp_pend', 0x080fbfd4),        # bfd4 = bsr into rs_next 0x080fa8c0 (fall_ins)
    0x080fae5c: ('L_memset', 0x08e1d954),       # d954 = mov.l into 0x080fafb0
    # for the rec_pump / rec_send / ui_wrapper ranges
    0x080fa8c4: ('rs_cohook', 0x080fbf2c),      # bf2c = bsr into rs_stock 0x080fa720
    0x080faccc: ('ui_loopvar', 0x080fa00c),     # a00c = bra into ui_slotuse 0x080face8
    0x080fae28: ('L_modelkey', 0x080fbf34),     # bf34 = bsr into ui_origfn 0x080fac94 (fall_ins: the pool before ui_blink)
}
# what lies before each range start (fw.fall_ins): (lo, start, kind) - 'term': the last
# unconditional branch + delay slot before it (then only pool words / nop / pad), 'fill': pool words back to the end of
# another filled range
HC4_ENTRY = [
    (0x080fa43c, 0x080fa432, 'term'),   # tw_keybit's o8_keyon stub: jmp @r1 ; nop ; nop ; .long o8_keyon
    (0x080fa524, 0x080fa50c, 'term'),   # paint_bars' rts ; nop, its 5 pool words 0x080fa510..
    (0x080fa566, 0x080fa562, 'term'),   # rec_cue's fold: bra rc_slot ; mov r8,r9
    (0x080fa5b8, 0x080fa5b4, 'term'),   # del_cue's fold: bra dc_p8post ; mov r8,r9
    # + the rec_pump / rec_send / ui_wrapper ranges; 0x080fa87c / 0x080fa8bc follow the rp_p8 / rs_p8 fills
    (0x080fa6d2, 0x080fa6ce, 'term'),   # rec_pump's fold: bra rp_pop ; clrt
    (0x080fa712, 0x080fa70e, 'term'),   # rec_send's fold: bra rec_send+0x14 ; mov #1,r0
    (0x080fa71c, 0x080fa718, 'term'),   # the P8 path: bra rs_chk ; shlr16 r2
    (0x080fa7e0, 0x080fa7dc, 'term'),   # rs_gate's fold: (mov #1,r0 ;) bra rs_pop ; clrt
    (0x080fa7f4, 0x080fa7f0, 'term'),   # rs_go: jmp @r1 ; nop
    (0x080fa864, 0x080fa844, 'fill'),   # rc_reclet .. rp_fn (pool words) after the 0x080fa7f4 fill
    (0x080fa87c, 0x080fa86c, 'fill'),   # dc_loop .. rs_linkext (pool words) after the 0x080fa864 fill
    (0x080fa8a8, 0x080fa888, 'fill'),   # dc_buf .. dc_ccache (pool words) after the 0x080fa87c fill
    (0x080fa8bc, 0x080fa8ac, 'fill'),   # rs_reclet .. rs_loaded (pool words) after the 0x080fa8a8 fill
    (0x080fa8c8, 0x080fa8c0, 'fill'),   # rs_next, (pool word) after the 0x080fa8bc fill
    (0x080fa996, 0x080fa992, 'term'),   # ui_wrapper's fold: bra ui_noload ; nop
    (0x080faa00, 0x080fa9fc, 'term'),   # ui_notauto's fold: bra ui_noextra ; nop
    (0x080facb4, 0x080fac8e, 'term'),   # setvis_ret: rts ; nop, nop pad, ui_origfn .. ui_trkauto (pool words)
    (0x080face4, 0x080facb8, 'fill'),   # ui_blkmask .. ui_cohook (pool words) after the ui_blink fill
    (0x080faf88, 0x080faf6c, 'term'),   # lc_drop: jmp @r1 ; nop, then L_lcmax .. L_lcdrop (mov.w / mov.l pools)
    (0x080fad82, 0x080fad7e, 'term'),   # the stub's fold: bra sl_lpok ; clrt
    (0x080fae08, 0x080fadfa, 'term'),   # sl_orig: jmp @r0 ; nop, nop pad, L_maskvar / L_loopvar (pool words)
    (0x080fafd8, 0x080fafce, 'term'),   # eng_jump's pe_jump stub: jmp @r0 ; nop ; (pad) ; .long pe_jump
    (0x080fb130, 0x080fb12a, 'term'),   # fpclr: rts ; lds r2,fpscr ; nop
]


def hc4_dead_ranges():
    return [(lo, hi) for lo, hi, la, lb, h, w in HC4_DEAD]


def retire_hc4(out, B, hs, R):
    """Fold hc4's dead gates
    (HC4_FOLDS), then zero-fill HC4_DEAD (route B only); returns the filled ranges (for own8.apply's literal scan skip, the reference guard and the symbols)"""
    import hashlib

    def lab(x):
        n, _, o = x.partition('+')
        return hs[n] + (int(o, 16) if o else 0)
    for lo, hi, la, lb, h, what in HC4_DEAD:
        assert lab(la) == lo and lab(lb) == hi, 'T5-16: hc4 %s..%s moved (%#x..%#x, want %#x..%#x): review the retirement' % (
            la, lb, lab(la), lab(lb), lo, hi)
        got = hashlib.sha256(bytes(out[lo - B:hi - B])).hexdigest()[:16]
        assert got == h, 'T5-16: hc4 bytes %#x..%#x (%s) changed (sha %s, reviewed %s): review the retirement' % (
            lo, hi, la, got, h)
    for site, old, new, what in HC4_FOLDS:
        got = struct.unpack_from('<%dH' % len(old), out, site - B)
        assert got == old, 'T5-16: VAR_P8 gate %#x is %s' % (site, [hex(x) for x in got])
        assert any(lo <= site + 2 * len(new) < hi for lo, hi in hc4_dead_ranges()), 'T5-16: fold %#x not followed by a fill' % site
        # (fold_target, HC4_FOLD_TO) each fold to its own P8 branch
        t = fold_target(site, new)
        want = lab(HC4_FOLD_TO[site])
        assert t is not None and not any(lo <= t < hi for lo, hi in hc4_dead_ranges()) and t == want, \
            'T5-16: fold %#x lands at %s (want %#x)' % (site, t and hex(t), want)
    # the reviewed data words of the reference scan at their labels, one fall_ins entry
    # per range start (transplant checks both on the output)
    for a, (lb, v) in HC4_SCAN_DATA.items():
        assert hs[lb] == a, 'T5-16: hc4 data word %s at %#x, want %#x: review HC4_SCAN_DATA' % (lb, hs[lb], a)
    assert sorted(e[0] for e in HC4_ENTRY) == sorted(lo for lo, hi in hc4_dead_ranges()), 'T5-16: HC4_ENTRY != HC4_DEAD'
    assert sorted(HC4_FOLD_TO) == sorted(s for s, o, nw, w in HC4_FOLDS), 'T5-16c: HC4_FOLD_TO != HC4_FOLDS'
    for site, old, new, what in HC4_FOLDS:
        struct.pack_into('<%dH' % len(new), out, site - B, *new)
    for lo, hi, la, lb, h, what in HC4_DEAD:
        out[lo - B:hi - B] = bytes(hi - lo)
    n = sum(hi - lo for lo, hi in hc4_dead_ranges())
    R('T5-16: hc4\'s dead stock-DSP paths on route B: %d VAR_P8 / SLOT* gates folded to their P8 branch (%s), %d ranges zero-filled '
      '(%d B: %s); VAR_P8 left without a reader' % (
          len(HC4_FOLDS), ' '.join('%#x' % s for s, o, nw, w in HC4_FOLDS), len(HC4_DEAD), n,
          ' '.join('%#x..%#x' % r for r in hc4_dead_ranges())))
    return hc4_dead_ranges()
