"""pre8.py: the engine side of the eight hot cues in the MK2 DJcont engine (slots 1..8), the way the XDJ-1000MK2 deck
does it; the deck side (every hot cue its own deck slot, the deck registers all of a track's cues itself at load) is
own8.py.  See docs/MK2_TRANSPLANT.md section 7.
  msg_copy   (the deck's poster copy, deck task: msg_part)   every 0x16 marks its slot as held by the engine (REG; a new
             load, +0x24 bit 31, starts REG afresh); a REC marks its slot (0x12: +0x34, 0x13: +0x28).  REG
             is read only by pe_fchk (a carried pad's validity)
  pe_jump    hc4's eng_jump (its 3-slot LRU) -> cue c = engine slot c + 1 (one fixed slot per letter, as on the MK2);
             an own pad whose deck slot holds this track's cue (pad state 1 / 2, track id = INFO) -> the cue (own8's 8
             keys); a pad the deck is registering (5 / 6) or whose CALL is in flight -> -1; any other own pad is a CALL:
             its request (CREQ bit, CKEY, CRT) for the deck task, which registers it through the
             deck's own 8-entry queue and presses it once registered (own8 o8_callstep), -1 now
  ack_wrap   (entry hook of the MK2 reply routine, MidManager task)   the mirror brought up to date first, the engine's
             phase-10 report noted (CO_AAK, the load latch), then the real reply routine - always (every command the
             engine processes is the deck's own)
A CALL is registered by the deck task through the deck's own queue (FUN_08d3880a / FUN_08d38696, own8 o8_callstep), the
MK2 way (its FUN_09485138 -> queue 0x0d5ae338 -> FUN_09483c5c / FUN_094839ee); nothing outside the deck posts 0x16 /
0x17 (verify_transplant: no code of ours posts an engine command)."""

import os

# state block (RAM, 512 bytes; O_REMAP / O_RECMAP / O_MS / O_VK: unused fields, the layout is kept)
O_ST, O_SLOT, O_HELD, O_PEND, O_REMAP, O_REG, O_RECMAP, O_MS, O_LDF = 0, 4, 8, 12, 16, 20, 24, 28, 60
O_HMSG, O_VK, O_BUF = 64, 176, 400
SIZE = 512
# ST / SLOT / HELD / PEND / LDF and the O_HMSG / O_BUF message buffers are UNUSED: no code reads or writes them
# (verify_transplant).  REG (+20) is written by msg_part and read by
# pe_fchk.  The CALL request (the MK2's FUN_09485138 -> its deck queue) takes unused offsets, so the block keeps its size
# and base:
O_CREQ = 16          # bit c: letter c's CALL requested (pe_jump, GUI task, masked OR), not started yet (o8_callstep,
                     # deck task, masked AND)
O_CPEND = 24         # slot 1..8 of the last CALL the deck task started, until its registration ends (pad 1 / 2 with
                     # INFO's track id) or is dropped; 0 none (deck task only).  No press follows it
O_CT = 28            # BLINK when that CALL was started (deck task)
O_CKEY = 64          # 2 words, INFO's key at the last CALL request (pe_jump; read by the deck task)
O_CRT = 72           # BLINK at the last CALL request (pe_jump)
O_CNDROP, O_CNPRESS, O_CNSELF, O_CNORPH, O_CNSTART = 76, 80, 84, 88, 92   # counters (diagnostics): requests / CALLs
                     # in flight dropped, registrations completed (CNPRESS: no press follows), CNSELF unused (no
                     # writer), orphaned registering pads emptied, registrations started
# the CALLs in flight, deck task only (own8 o8_callstep; pe_jump / pe_fchk / co_callfl read CFLY):
O_CFLY = 96          # bit s - 1: our CALL of slot s started, its end not yet seen (o8_callstep (A)); pe_jump waits on
                     # its letter, pj_for refuses while any is set, pe_fchk / co_callfl treat it as in flight
O_CQH, O_CQT = 100, 104   # the watchdog: the queue head last seen, BLINK since when (or since the deck was last busy)
O_CQS = 116          # the watchdog: BLINK at its last step (a gap of more than 24 frames - o8_kstep does not run in
                     # every player state, e.g. 2 = loading - restarts its clock)
O_CNSTALE, O_CNERR = 108, 112   # counters: a CALL's slot ended with another track's id (emptied); watchdog error paths
O_CRK = 128          # 8 x 2 words (128..191, over the retired O_VK): INFO's key when slot s's CALL started (RK[s - 1])
INFO, INFO_F = 0x0b6c41e4, 0x0b6c41e0              # the deck's track descriptor (+0 0x10300, +4 3, +8 0xc ...), flag
MARK = 0x50380000                                  # no code of ours posts a command with this +0x14
BUSY = 0x0b310424                                  # the engine-busy byte (0xff: busy; the deck's press FUN_08d391e6 skips)

# hot cue carry-over (the XDJ-1000MK2's, HOT CUE AUTO LOAD off):
# its state block CO (transplant RAM, after the owned-grid registry: cleared at boot by init_shim, so nothing survives a
# power cycle, as on the MK2).  Offsets:
CO_SW, CO_SWK, CO_SWT = 0x00, 0x04, 0x0c           # switch pending (a carried pad's press went out: o8_keyon), the
                                                   # carried pad's track key (pj_for, at the press), BLINK at the send
CO_LI, CO_LIT = 0x10, 0x18                         # INFO's key as last seen (2 words), BLINK when it changed
CO_PK = 0x1c                                       # INFO's key at the last press pe_jump let through (o8_keyon)
CO_PLOOP = 0x24                                    # bit l: pad l's cue is a loop (the pad's own, carried or not)
CO_NSW, CO_NDROP, CO_NVAL, CO_NCAN, CO_NREC = 0x28, 0x2c, 0x30, 0x34, 0x38   # counters (diagnostics only; NSW = the
                                                   # carried presses sent, o8_keyon)
CO_PKF = 0x3c                                      # 1: that press is a carried pad's
                                                   # (pj_for; its track = CO_SWK), 0: an own pad's
CO_KEY, CO_COL, CO_TYPE, CO_SHOW = 0x40, 0x80, 0xa0, 0xc0   # per pad: its cue's track key (2 words), colour (get_colours'
CO_AAK = 0xe0                                               # format), file type (FLAC guard), the colour shown (co_col)
# CO_AAK: the track key (2 words, INFO's form) of the engine's last phase-10 report -
# the next track of the list it loads itself (ack_wrap); the deck builds INFO from the same two fields (0x0b6c42ac).
# co_d2 takes it as the load-time copy instead of desc2 (written by a browse load only); o8_keyon clears it when a
# carried pad's press goes out (an engine switch is not a load); co_load's co_aakend when a cue list for
# another track comes (a browse load, a seamless crossing forward or reverse: the deck left that track); co_ldhook at
# every browse / LINK load (FUN_08d3a0ec's call): a load ends it whatever the screen
# CO_LDK: the track key (2 words, INFO's form) of the last REAL load the
# GUI has not decided yet - set where a load happens, whatever the screen: co_ldhook (the deck's 0x40f handler, its call
# of FUN_08d3a0ec: every browse / LINK load, instant doubles) and ack_wrap (the engine's phase-10 report: the CONTINUE +
# MEMORY auto-advance, the deck's AALOAD chain); never by a seamless crossing or a carried switch (neither passes there).
# CO_LDS: 1 once a cue list for that track was built (own8 o8_dlfill, the cue-list task).  co_auto consumes it: the
# decision is a load only for the latched track's own cue list (the MK2 / stock 700: a crossing never loads hot cues).
# CO_NLD / CO_NLC: counters (loads latched / loads whose cue list the GUI never saw: PERFORM closed, collapsed)
CO_LDK, CO_LDS, CO_NLD, CO_NLC = 0xe8, 0xf0, 0xf4, 0xf8
CO_SIZE = 0x100
F_LOAD40F, LD40F_LIT = 0x08d3a0ec, 0x08d31e7c     # the 0x40f handler's load start (FUN_08d31c14 -> FUN_08d3a0ec, its
                                                   # only caller: jsr through the pool word 0x08d31e7c, read only at
                                                   # 0x08d31dc6); own8.apply points the word at co_ldhook (carry builds)
SW_FRAMES = 720                                    # the switch / load window: 720 panel frames (~240 a second), ~3 s
DESC2, LCHK, KREC = 0x0b6c4224, 0x0b6c42c8, 0x0b6c42ec   # the deck's load-time copy of INFO (0x40f), its load-check
                                                   # request (auto-load), REC mode
AALOAD = 0x0b6c428c                                # the deck's auto-advance load chain: 1 at the phase-10
                                                   # report (FUN_08d2fdd4), 2 after its 0x7dc (FUN_08d4bdb2), 3 at the
                                                   # 0x4b4 (FUN_08d30f8c), 0 at the engine's reply to its 0x17; 4 = another
                                                   # resting state.  LDBUSY is not set on this path
LDBUSY = 0x0b6c4284                                # the deck's load in progress: 1 from the 0x40f (FUN_08d3a0ec
                                                   # 0x08d3a1a4) to the engine's load reply (FUN_08d2fdd4) / 0x410 /
                                                   # 0x411; its follow FUN_08d36a82 waits meanwhile
FLAC_TYPE = 5                                      # desc2 +8 of a FLAC track
CO_OPS = dict(CO_LOAD=1, CO_AUTO=2, CO_COL=3, CO_TOUCH=4, CO_REC=5, CO_GUI=6)   # hc4.s's hook calls (r4)
# CO_PEEK 7: Tweaks build_markers.py's mk_lowm (stage 14, the MK2 markers' lower rows =
# the pads holding the LOADED track's cues) while hc4's load flag VAR_REBUILT is pending - hc4 decides a load's pads only
# in a PERFORM refresh (ui_have: CO_LOAD, then CO_AUTO), so after a boot load / a load with PERFORM closed VAR_LOADED is 0
# or the previous track's.  co_peek(r5 = the deck's auto-load byte, r6 = VAR_MASK) -> r0 = the VAR_LOADED that refresh
# WILL leave, read only (no latch consumed, no pad, VAR_FOREIGN, CO_AAK or switch word written).  Emitted with the same
# knob as stage 14's caller, MARKERS_LOWROW (default 1; 0 = no op 7, the dispatch's -1)
CO_PEEK = 7
PEEK = os.environ.get('MARKERS_LOWROW', '1') != '0'
# The XDJ-1000MK2's deck-slot identity is the deck's
# whole 7-word track descriptor, not the 2-word key: its GUI slot list / lower marker rows (FUN_09538264) take engine
# slot s only when the engine record's descriptor (0x0b5df958 + s*0x80: +0x18 key, +0x1c id, +0x14 list position, +0x00
# list category, +0x04 / +0x08 / +0x0c the list's parent ids) equals the current one by the full compare FUN_09445cea
# (word 0 bytes 0..2, words 1..6); the deck's FUN_094845f8 / FUN_09482d00 compare the same 7 words.  The 700 keeps the same
# descriptor at INFO+0x20 (0x0b6c4204: key, id, position, category, ids - the stock load FUN_08d3a0ec compares it with
# desc2+0x20, the deck follow FUN_08d36a82 writes it from the engine's status), and route B's engine records (own8 mra,
# 9 x 0x68) carry the descriptor of the load each cue was registered (0x16) or recorded under, e.g. TRACK Bermuda
# (3, 2, 4, 0, 0, 0), ARTIST (3, 1, 2, 5, 3, 0), 2025_4 (3, 1, 5, 3, 0, 0), = the MK2's 0x0d5b0e70.  The engine's
# own track compare stays the key (0x09445c62 only, in the DJcont core): a press / switch is key-based.  So co_load /
# co_peek's own-again pad additionally needs, when its key is INFO's (bytes 0..2 + id), its engine record's descriptor =
# INFO+0x20's (co_ectx): the same track loaded through another list (another category, position or playlist) leaves
# the carried pads another load's cues - not own (the MK2 shows no lower boxes then; the same list again: all).
# MK2CORE_LISTCTX=0: the key only.
LISTCTX = os.environ.get('MK2CORE_LISTCTX', '1') != '0'
INFO_DESC = 0x20                                   # INFO+0x20: the 7-word descriptor (the MK2's 0x0d5b0e70)
MRA_DESC = (0x18, 0x1c, 0x14, 0x00, 0x04, 0x08, 0x0c)   # engine record word for descriptor word 0..6 (FUN_09538264's order)


def keq(ra, rb, t1, t2, fail):
    """the track keys at @ra / @rb equal (word 0 bytes 0..2 - byte 3 is not part of it, as the deck's own compare
    0x08cfb37e - and word 1): falls through, else branches to fail; t1 / t2 clobbered"""
    return ['mov.l @%s,%s' % (ra, t1), 'shll8 %s' % t1, 'mov.l @%s,%s' % (rb, t2), 'shll8 %s' % t2,
            'cmp/eq %s,%s' % (t1, t2), 'bf %s' % fail, 'mov.l @(4,%s),%s' % (ra, t1), 'mov.l @(4,%s),%s' % (rb, t2),
            'cmp/eq %s,%s' % (t1, t2), 'bf %s' % fail]


def _stc(n):                                       # stc sr,Rn / ldc Rm,sr (as transplant.py's STC_SR / LDC_SR)
    return '.word %#06x' % (0x0002 | n << 8)


def _ldc(m):
    return '.word %#06x' % (0x400e | m << 8)


def msg_part():
    """msg_copy, after the set-cue translation (r4 = the MK2-form command; r0..r3 free); ends at mc_out.
    The deck registers all its cues itself and records into the letter's own slot (own8.py), so only REG is kept (0x16
    and REC mark their slot; a new load starts afresh)."""
    return ['mov.l @(8,r4),r0', 'cmp/eq #22,r0', 'bf mc_p8b',
            'mov.l @(36,r4),r0', 'extu.b r0,r0', 'bsr p8_bit', 'nop', 'mov r0,r2',
            'mov.l L_p8v,r1', 'mov.l @(36,r4),r0', 'cmp/pz r0', 'bf mc_p8n',
            'mov.l @(20,r1),r0', 'or r2,r0', 'bra mc_out', 'mov.l r0,@(20,r1)',
            'mc_p8n:', 'bra mc_out', 'mov.l r2,@(20,r1)',
            # the deck's new-load bit (+0x24 bit 31, 0x0b310464 set by the load handler
            # 0x08d31d7e) rides on the first of its 0x16 / cmd 2 / cmd 4 (builders 0x08d2f142 / 0x08d2efa8); with no hot
            # cue registered at the load it is cmd 2 or 4, which would leave REG holding the previous track's slots (with
            # HOT CUE AUTO LOAD off a pad could then play the previous track's cue) -> a new load empties REG there too
            'mc_p8b:', 'cmp/eq #2,r0', 'bt mc_p8l', 'cmp/eq #4,r0', 'bf mc_p8c',
            'mc_p8l:', 'mov.l @(36,r4),r0', 'cmp/pz r0', 'bt mc_out', 'mov.l L_p8v,r1', 'mov #0,r0', 'bra mc_out',
            'mov.l r0,@(20,r1)',
            'mc_p8c:', 'cmp/eq #18,r0', 'bt mc_p8s', 'cmp/eq #19,r0', 'bf mc_out',
            # a 0x13 (REC while a loop plays: FUN_08d2f9de, as the MK2's FUN_0947ad70) carries the slot at
            # +0x28 (+0x24 = the loop's source, +0x34 = the deck flag 0x0b6c4274); only 0x12 (FUN_08d2f402) has it at
            # +0x34.  Reading +0x34 for both would leave a loop REC's slot out of REG and mark slot 1 whenever the flag was 1.
            'mov.l @(40,r4),r0', 'bra mc_p8t', 'nop',
            'mc_p8s:', 'mov.l @(52,r4),r0', 'mc_p8t:', 'bsr p8_bit', 'nop', 'mov.l L_p8v,r1', 'mov.l @(20,r1),r2',
            'or r0,r2', 'mov.l r2,@(20,r1)']


def routines(p8, ack_lit, ack_resume, hc4, own8, co, carry=True, carryflac=False, ld_fn=None):
    """hc4: {'mask': VAR_MASK, 'mstab': MSTAB, ...} (the 8 hot cue stage's cue model).
    own8: the own8.py RAM layout (every hot cue its own deck slot) -> pe_jump presses the letter's own slot.
    co: the carry-over state block (CO_SIZE bytes of RAM, zero at boot); carry: hot cue carry-over on (co_hook keeps
    the pads at a load); carryflac: also for FLAC tracks (desc2 +8 == 5).
    No engine command of ours: the deck registers a CALL through its own queue (own8 o8_callstep)."""
    L = []
    # p8_bit: r0 = slot 1..8 -> 1 << (slot - 1), else 0 (clobbers r3; msg_part's REG)
    L += ['.align 2', 'p8_bit:', 'mov r0,r3', 'mov #8,r0', 'cmp/hi r0,r3', 'bt pbit_0', 'tst r3,r3', 'bt pbit_0',
          'mov #1,r0', 'pbit_l:', 'dt r3', 'bt pbit_r', 'bra pbit_l', 'shll r0',
          'pbit_0:', 'mov #0,r0', 'pbit_r:', 'rts', 'nop']
    # ack_wrap(r4 = the MK2 context, r5 = the processed command)
    # (the deck reads the engine's records right when a reply comes in -- REC: the recorded position -- so the
    # mirror is brought up to date first; mirror_sync keeps r1..r8)
    # every reply goes on to the deck's reply routine: every command the engine processes is the
    # deck's own (its poster), as on the stock 700 / MK2
    L += ['.align 2', 'ack_wrap:', 'sts.l pr,@-r15', 'mov.l L_msync,r0', 'jsr @r0', 'nop', 'lds.l @r15+,pr',
          'mov.l @(8,r5),r2',
          # the engine's phase-10 report (cmd 0, +0x2c 0, +0x30 10: the state-2
          # case MK2 0x09332274 acks ctx+0x104 with the next track's key word at +0x38 and its id at +0x28, the fields
          # the deck's FUN_08d2fdd4 builds 0x0b6c42ac -> INFO from) -> CO_AAK (r0 / r3 only)
          'tst r2,r2', 'bf aw_real', 'mov.l @(48,r5),r0', 'cmp/eq #10,r0', 'bf aw_real', 'mov.l @(44,r5),r0',
          'tst r0,r0', 'bf aw_real', 'mov.l L_awaak,r3'] + ([
          # (carry builds) the report is the engine's own load of the next list track: the
          # latch takes its key too (CO_LDK, its cue list not built yet: CO_LDS 0; counted), all with interrupts masked
          # (the GUI task consumes it: co_auto); r7 saved
          'mov.l r7,@-r15', _stc(7), 'mov r7,r0', 'or #240,r0', _ldc(0),
          'mov.l @(56,r5),r0', 'mov.l r0,@r3', 'mov.l r0,@(%d,r3)' % (CO_LDK - CO_AAK),
          'mov.l @(40,r5),r0', 'mov.l r0,@(4,r3)', 'mov.l r0,@(%d,r3)' % (CO_LDK + 4 - CO_AAK),
          'mov #0,r0', 'mov.l r0,@(%d,r3)' % (CO_LDS - CO_AAK), 'mov.l @(%d,r3),r0' % (CO_NLD - CO_AAK), 'add #1,r0',
          'mov.l r0,@(%d,r3)' % (CO_NLD - CO_AAK), _ldc(7), 'mov.l @r15+,r7'] if carry else [
          'mov.l @(56,r5),r0', 'mov.l r0,@r3', 'mov.l @(40,r5),r0', 'mov.l r0,@(4,r3)']) + [
          'aw_real:', 'mov.l r12,@-r15', 'mov.l r13,@-r15', 'mov.l r14,@-r15', 'sts.l pr,@-r15',
          'add #-8,r15', 'mov.l L_acklit,r1', 'mov.l @r1,r1', 'mov.l L_ackres,r0', 'jmp @r0', 'nop',
          '.align 4', 'L_acklit: .long %#x' % ack_lit, 'L_ackres: .long %#x' % ack_resume,
          'L_msync: .long mirror_sync', 'L_awaak: .long %#x' % (co + CO_AAK)]
    # pe_jump(r4 = cue 0..7) -> r0 = the cue (own8's 8 keys: o8_keyon holds that slot's key), or -1 (no press now);
    # replaces hc4's eng_jump (LRU).  Every letter has its own deck slot (own8.py).
    # Hot cue carry-over: every press is dropped (-1) first while a
    # load is not settled - the deck's load check is requested (0x0b6c42c8, the auto-load path), the deck's load waits
    # for the engine (0x0b6c4284: its follow of the engine waits too), the stub built a cue list
    # the GUI has not taken yet (VAR_REBUILT / VAR_EXTRA), a REC is queued (VAR_RECPEND), or the loaded track (INFO) is
    # not the one the 8-cue model is for (VAR_MODELKEY; for 720 panel frames, about 3 s, after INFO's key changed: a
    # load in progress, or an engine switch whose cue list is not in yet) - as a press during a load is on the MK2.
    # In that load window a carried pad of the track the engine switched to (its key = INFO, and no real load of INFO's
    # track is waiting for its decision: the load latch CO_LDK is not INFO's; comparing INFO with desc2 instead
    # would also hold a seamless crossing back into the browse-loaded track) is still pressed (a plain jump on the
    # playing track; the MK2 jumps at once).  While a switch to a carried pad's track is
    # pending (co_swchk: its press went out, o8_keyon) only the same track's carried pads are pressed (a plain re-press of
    # that track, MK2-legal); anything else waits for it.
    # As the XDJ-1000MK2's FUN_094923da: an own pad is pressed when its deck slot holds this
    # track's cue: pad state 1 / 2 (the deck's press gate FUN_08d38f8e, the MK2's slot type 1) and its track id = INFO
    # (the deck's compare 0x08cfb37e); a pad the deck is registering (5 / 6: the MK2's type 3) or one whose CALL of ours is
    # still in flight waits (-1, nothing written: the deck's press gate ignores it too); any other pad is a CALL
    # (pj_call): the deck registers it through its own queue (own8 o8_callstep, the deck task) and presses it once
    # registered.  REG and the deck's own registrations do not decide an own press.
    L += ['pj_drop:', 'mov.l L_pjco,r1', 'mov.l @(%d,r1),r0' % CO_NDROP, 'add #1,r0', 'mov.l r0,@(%d,r1)' % CO_NDROP,
          'bra pj_ret', 'mov #-1,r0',
          'pe_jump:', 'sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov r4,r8',
          'mov #7,r0', 'cmp/hi r0,r8', 'bt pj_drop',
          'mov.l L_pjlchk,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf pj_drop',
          'mov.l L_pjldb,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf pj_drop',
          # the deck's auto-advance load chain (0x0b6c428c 1..3; LDBUSY stays 0
          # there): its own 0x16 / 0x17 load pair may be in flight - no CALL or press of ours meanwhile
          'mov.l L_pjaa,r1', 'mov.l @r1,r0', 'add #-1,r0', 'mov #2,r3', 'cmp/hs r0,r3', 'bt pj_drop',
          'mov.l L_pjrp,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf pj_drop',
          'mov.l L_pjrb,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf pj_drop',
          'mov.l L_pjex,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf pj_drop',
          'bsr co_swchk', 'nop',
          'mov.l L_pjco,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt pj_nsw',
          'mov.l L_pjfor,r1', 'mov.l @r1,r0', 'mov #1,r2', 'shld r8,r2', 'tst r2,r0', 'bt pj_drop',
          'mov r8,r1', 'shll2 r1', 'shll r1', 'mov.l L_pjkey,r0', 'add r0,r1', 'mov.l L_pjswk,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'pj_drop') + ['bra pj_for', 'nop',
          'pj_nsw:', 'bsr co_ldwin', 'nop', 'tst r0,r0', 'bt pj_nlw',
          'mov.l L_pjfor,r1', 'mov.l @r1,r0', 'mov #1,r2', 'shld r8,r2', 'tst r2,r0', 'bt pj_drop',
          'mov r8,r1', 'shll2 r1', 'shll r1', 'mov.l L_pjkey,r0', 'add r0,r1', 'mov.l L_pjinfo,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'pj_drop') + ['mov.l L_pjldk,r1'] + keq('r1', 'r2', 'r0', 'r3', 'pj_lwf') + [
          'bra pj_drop', 'nop',
          'pj_lwf:', 'bra pj_for', 'nop',
          # a pad holding another track's cue (VAR_FOREIGN, carry-over) -> pj_for
          'pj_nlw:',
          'mov.l L_pjfor,r1', 'mov.l @r1,r0', 'mov #1,r2', 'shld r8,r2', 'tst r2,r0', 'bt pj_own', 'bra pj_for', 'nop',
          # an own pad: its CALL still in flight (requested: CREQ bit; or registering: CPEND = its slot) -> -1, nothing
          # new (the MK2: a tap on a registering slot, type 3, does nothing)
          'pj_own:', 'mov.l L_pjp8,r1', 'mov.l @(%d,r1),r0' % O_CREQ, 'mov #1,r2', 'shld r8,r2', 'tst r2,r0',
          'bf pj_busy', 'mov r1,r3', 'add #%d,r3' % O_CKEY, 'mov.l @(%d,r3),r0' % (O_CFLY - O_CKEY), 'tst r2,r0',
          'bf pj_busy', 'mov.l @(%d,r1),r0' % O_CPEND, 'mov r8,r3', 'add #1,r3', 'cmp/eq r3,r0', 'bt pj_busy',
          # the deck slot: pad state 1 / 2 and its track id = INFO -> held: the press (pj_k)
          'shll2 r3', 'mov.l L_o8pad,r1', 'add r3,r1', 'mov.l @r1,r0', 'add #-1,r0', 'mov #1,r2', 'cmp/hi r2,r0',
          'bt pj_nh', 'mov r8,r1', 'add #1,r1', 'shll2 r1', 'shll r1', 'mov.l L_pjtid,r2', 'add r1,r2',
          'mov.l L_pjinfo,r1'] + keq('r2', 'r1', 'r0', 'r3', 'pj_call') + \
         (['mov r8,r4', 'bsr co_ectx', 'nop', 'tst r0,r0', 'bt pj_call'] if LISTCTX and carry else []) + [
          # ... and its engine record holds INFO's descriptor (the list context, co_ectx): an own pad
          # whose engine slot still holds the cue registered under another list (CALL mode took a carried pad's letter:
          # co_fill) registers again - the MK2's CALL re-registers the slot (engine record 1 rewritten
          # with the [ARTIST] descriptor), so a later load through that list finds it own and the old list's not
          'bra pj_k', 'nop',
          # pad state 5 / 6: the deck registers it (its load-time queue, its loop re-registration, a CALL) -> waits
          'pj_nh:', 'add #-4,r0', 'cmp/hi r2,r0', 'bt pj_call',
          'pj_busy:', 'bra pj_drop', 'nop',
          # pj_call: a registration is for the 8-cue model's track only, whatever the
          # time: INFO = VAR_MODELKEY and no new cue list waiting, else dropped.  Then, interrupts masked (the deck task
          # clears CREQ bits): requests made on another track go (CKEY != INFO), CKEY = INFO, CRT = BLINK, CREQ |= the
          # letter's bit -> -1 (no press now: o8_callstep presses it once registered).  CO_PK / CO_PKF / CO_SW are not
          # touched (they describe the one press press_pump may still hold, perhaps a carried pad's)
          'pj_call:', 'mov.l L_pjinfo,r1', 'mov.l L_pjmk,r2'] + keq('r1', 'r2', 'r3', 'r4', 'pj_busy') + [
          'mov.l L_pjrb,r1', 'mov.l @r1,r3', 'tst r3,r3', 'bf pj_busy',
          'mov.l L_pjpp,r1', 'mov.l @r1,r3', 'tst r3,r3', 'bt pj_cok', 'mov.l L_pjco,r1',
          'mov.l @(%d,r1),r0' % CO_PKF, 'cmp/eq #1,r0', 'bt pj_busy',
          'pj_cok:', 'mov.l r9,@-r15', _stc(9), 'mov r9,r0', 'or #240,r0', _ldc(0),
          'mov.l L_pjp8,r1', 'mov r1,r2', 'add #%d,r2' % O_CKEY, 'mov.l L_pjinfo,r3'] + \
         keq('r2', 'r3', 'r0', 'r4', 'pj_cnew') + ['bra pj_cset', 'nop',
          'pj_cnew:', 'mov #0,r0', 'mov.l r0,@(%d,r1)' % O_CREQ, 'mov.l @r3,r0', 'mov.l r0,@r2', 'mov.l @(4,r3),r0',
          'mov.l r0,@(4,r2)',
          'pj_cset:', 'mov.l L_pjblink,r0', 'mov.l @r0,r0', 'mov.l r0,@(%d,r2)' % (O_CRT - O_CKEY),
          'mov.l @(%d,r1),r0' % O_CREQ, 'mov #1,r3', 'shld r8,r3', 'or r3,r0', 'mov.l r0,@(%d,r1)' % O_CREQ,
          _ldc(9), 'mov.l @r15+,r9', 'bra pj_ret', 'mov #-1,r0',
          # a press goes out: the key of the track it was made on, for o8_keyon (a load or switch before the deck
          # takes it cancels it), and whether it is a carried pad's (CO_PKF: r3 = 1, pj_for)
          'pj_k:', 'mov #0,r3',
          'pj_kf:', 'mov.l L_pjinfo,r1', 'mov.l L_pjco,r2', 'mov.l @r1,r0', 'mov.l r0,@(%d,r2)' % CO_PK,
          'mov.l @(4,r1),r0', 'mov.l r0,@(%d,r2)' % (CO_PK + 4), 'mov.l r3,@(%d,r2)' % CO_PKF,
          'mov r8,r0',                                                                       # the cue
          'pj_ret:', 'mov.l @r15+,r8', 'lds.l @r15+,pr', 'rts', 'nop',
          # pj_for (hot cue carry-over; the XDJ-1000MK2's FUN_094923da -> FUN_0949233e -> FUN_09484be8): a
          # pad holding another track's cue gets the same deck press as an own cue - cmd 1 into its slot, which still
          # holds that track's cue and pre-rolled audio; the MK2 DJcont switches its playing track to the slot's and the
          # deck follows (status publish -> INFO, the stub).  Never registers, never stamps a track id.  Refused (-1,
          # the pad stays): a CALL of ours in flight (CREQ / CPEND; its 0x4b4 rewrites INFO from the
          # processor while the engine would switch), the deck registering, REC mode, the slot's loop state 3 / 4 (the
          # deck's FUN_08d3974a would register it again for the loaded track), the engine slot no longer valid or holding
          # another cue (MK2: the press needs engine slot +0x14 != -1).  The deck slot dropped the cue (pe_fchk) -> the
          # pad empties.
          'pj_for:', 'mov.l L_pjp8,r1', 'mov.l @(%d,r1),r0' % O_CREQ, 'tst r0,r0', 'bf pj_fd',
          'mov.l @(%d,r1),r0' % O_CPEND, 'tst r0,r0', 'bf pj_fd',
          'add #%d,r1' % O_CKEY, 'mov.l @(%d,r1),r0' % (O_CFLY - O_CKEY), 'tst r0,r0', 'bf pj_fd',
          'mov.l L_p8pend,r1', 'jsr @r1', 'nop', 'tst r0,r0', 'bf pj_fd',
          'mov.l L_pjkrec,r1', 'mov.l @r1,r0', 'cmp/eq #1,r0', 'bt pj_fd',
          'mov r8,r0', 'add #1,r0', 'shll2 r0', 'mov.l L_pjloop,r1', 'mov.l @(r0,r1),r0', 'add #-3,r0', 'mov #1,r1',
          'cmp/hi r1,r0', 'bf pj_fd',
          'mov r8,r4', 'bsr pe_fchk', 'nop', 'tst r0,r0', 'bf pj_fv',
          'mov #1,r0', 'shld r8,r0', 'bsr co_fclr', 'nop',
          'pj_fd:', 'bra pj_drop', 'nop',
          'pj_fv:', 'mov r8,r0', 'add #1,r0', 'mov #104,r1', 'mul.l r1,r0', 'sts macl,r0', 'mov.l L_pjmra,r1',
          'add r0,r1', 'mov.l @(20,r1),r0', 'cmp/eq #-1,r0', 'bt pj_fd',                    # engine slot +0x14
          'add #24,r1', 'mov r8,r2', 'shll2 r2', 'shll r2', 'mov.l L_pjkey,r0', 'add r0,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'pj_fd') + [                                           # +0x18 / +0x1c = its key
          # the deck slot: a cue (1) / a loop cue (2) as the pad's cue (the deck's press sends the loop flag from it)
          'mov.l L_pjco,r1', 'mov.l @(%d,r1),r0' % CO_PLOOP, 'mov #0,r3', 'sub r8,r3', 'shld r3,r0', 'and #1,r0',
          'add #1,r0', 'mov r8,r3', 'add #1,r3', 'shll2 r3', 'mov.l L_o8pad,r1', 'add r1,r3', 'mov.l r0,@r3',
          # the press's track (CO_SWK): o8_keyon opens the switch window when the press goes out to the deck (until
          # INFO holds that track - the deck followed the engine - or 720 panel frames; a press
          # cancelled or never sent opens none)
          'mov.l L_pjco,r1', 'mov.l @r2,r0', 'mov.l r0,@(%d,r1)' % CO_SWK, 'mov.l @(4,r2),r0',
          'mov.l r0,@(%d,r1)' % (CO_SWK + 4), 'bra pj_kf', 'mov #1,r3', '.align 4',
          'L_o8pad: .long %#x' % own8['pad'], 'L_pjtid: .long %#x' % own8['tid'],
          'L_p8pend: .long o8_anypend8', 'L_pjco: .long %#x' % co, 'L_pjlchk: .long %#x' % LCHK,
          'L_pjrp: .long %#x' % hc4['recpend'], 'L_pjrb: .long %#x' % hc4['rebuilt'], 'L_pjex: .long %#x' % hc4['extra'],
          'L_pjfor: .long %#x' % hc4['foreign'], 'L_pjkey: .long %#x' % (co + CO_KEY), 'L_pjswk: .long %#x' % (co + CO_SWK),
          'L_pjinfo: .long %#x' % INFO, 'L_pjkrec: .long %#x' % KREC, 'L_pjloop: .long %#x' % own8['loop'],
          'L_pjmra: .long %#x' % own8['mra'], 'L_pjblink: .long %#x' % hc4['blink'], 'L_pjp8: .long %#x' % p8,
          'L_pjldb: .long %#x' % LDBUSY, 'L_pjmk: .long %#x' % hc4['modelkey'], 'L_pjaa: .long %#x' % AALOAD,
          'L_pjldk: .long %#x' % (co + CO_LDK), 'L_pjpp: .long %#x' % hc4['presspend']]
    L += carry_routines(p8, hc4, own8, co, carry, carryflac, ld_fn)
    return L


def carry_routines(p8, hc4, own8, co, carry, carryflac, ld_fn=None):
    """Hot cue carry-over, the XDJ-1000MK2's: with
    HOT CUE AUTO LOAD off a load keeps every pad; a pad whose cue belongs to another track (VAR_FOREIGN) looks like an own
    cue (its colour, its loop arrow) and its press is the plain deck press (pe_jump pj_for), after which the engine plays
    that slot's track and the deck follows; the deck's own clears decide when such a pad dies (pe_fchk, every refresh).
    co_hook(r4 = op, r5..r7) is hc4.s's VAR_COHOOK (transplant writes it): r0 (/ r1) back, r8..r14 kept.  With carry
    False (MK2CORE_CARRY=0, or a build whose hc4 overview markers still read COLTAB) the guards stay (co_touch, co_win,
    pe_jump) and the pads empty at every load.
    the load latch (CO_LDK / CO_LDS): co_ldhook (carry only; own8.apply hooks the 0x40f handler's load
    start) and ack_wrap set it at a real load, own8 o8_dlfill marks its cue list built, co_auto consumes it - a seamless
    crossing or a carried switch never loads hot cues, whatever PERFORM showed meanwhile."""
    PK, PC, PT, SH = co + CO_KEY, co + CO_COL, co + CO_TYPE, co + CO_SHOW
    push = lambda *rs: ['sts.l pr,@-r15'] + ['mov.l %s,@-r15' % r for r in rs]
    pop = lambda *rs: ['mov.l @r15+,%s' % r for r in reversed(rs)] + ['lds.l @r15+,pr']
    L = []
    # co_hook: the op dispatch (bra: the routines are out of bt reach)
    L += ['.align 2', 'co_hook:', 'mov r4,r0']
    for i, name in enumerate(('co_load', 'co_auto', 'co_col', 'co_touch', 'co_rec', 'co_gui') + (('co_peek',) if PEEK else ())):
        L += ['cmp/eq #%d,r0' % (i + 1), 'bf ch_%d' % i, 'bra %s' % name, 'nop', 'ch_%d:' % i]
    L += ['rts', 'mov #-1,r0']
    # co_rmw(r1 = word, r2 = and, r3 = or): @r1 = (@r1 & r2) | r3 with interrupts masked (the touch, GUI and record
    # tasks all change the pad masks); r0 used, r7 kept.  co_fclr / co_fset(r0 = bits): VAR_FOREIGN
    # &= ~bits / |= bits (r0..r3)
    L += ['co_rmw:', 'mov.l r7,@-r15', _stc(7), 'mov r7,r0', 'or #240,r0', _ldc(0),
          'mov.l @r1,r0', 'and r2,r0', 'or r3,r0', 'mov.l r0,@r1', _ldc(7), 'rts', 'mov.l @r15+,r7',
          'co_fclr:', 'mov.l L_cmfor,r1', 'not r0,r2', 'bra co_rmw', 'mov #0,r3',
          'co_fset:', 'mov.l L_cmfor,r1', 'mov #-1,r2', 'bra co_rmw', 'mov r0,r3',
          # co_swchk: the switch window ends when INFO holds the pressed pad's track or after SW_FRAMES (leaf, r0..r3)
          'co_swchk:', 'mov.l L_cmco,r2', 'mov.l @r2,r0', 'tst r0,r0', 'bt sw_x',
          'mov.l L_cminfo,r1', 'add #%d,r2' % CO_SWK] + keq('r1', 'r2', 'r0', 'r3', 'sw_t') + ['bra sw_clr', 'nop',
          'sw_t:', 'mov.l L_cmblink,r1', 'mov.l @r1,r0', 'mov.l L_cmco,r2', 'mov.l @(%d,r2),r3' % CO_SWT, 'sub r3,r0',
          'mov.l L_cm720,r3', 'cmp/hs r3,r0', 'bf sw_x',
          'sw_clr:', 'mov.l L_cmco,r2', 'mov #0,r0', 'mov.l r0,@r2',
          'sw_x:', 'rts', 'nop',
          # co_ldwin -> r0 = 1 while INFO is not the track the model is for, for SW_FRAMES after INFO's key changed (a
          # load in progress, or a switch whose cue list is not in yet; a track whose cue list never comes - none seen -
          # gets the presses back after that); notes INFO's key changes itself (leaf, r0..r3)
          'co_ldwin:', 'mov.l L_cminfo,r1', 'mov.l L_cmli,r2'] + keq('r1', 'r2', 'r0', 'r3', 'lw_new') + [
          'bra lw_cmp', 'nop',
          'lw_new:', 'mov.l @r1,r0', 'mov.l r0,@r2', 'mov.l @(4,r1),r0', 'mov.l r0,@(4,r2)', 'mov.l L_cmblink,r3',
          'mov.l @r3,r0', 'mov.l r0,@(8,r2)',
          'lw_cmp:', 'mov.l L_cmmk,r2'] + keq('r1', 'r2', 'r0', 'r3', 'lw_ne') + ['rts', 'mov #0,r0',
          'lw_ne:', 'mov.l L_cmblink,r1', 'mov.l @r1,r0', 'mov.l L_cmli,r1', 'mov.l @(8,r1),r3', 'sub r3,r0',
          'mov.l L_cm720,r3', 'cmp/hs r3,r0', 'movt r0', 'rts', 'xor #1,r0',
          # co_win -> r0 = 1 while the track is not settled (a switch pending, a cue list the GUI has not taken, a
          # load window): no REC, DELETE or CALL then (they act on the model's track; leaf)
          'co_win:', 'mov.l L_cmco,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cw_1', 'mov.l L_cmrb,r1', 'mov.l @r1,r0',
          'tst r0,r0', 'bf cw_1', 'mov.l L_cmex,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cw_1', 'bra co_ldwin', 'nop',
          'cw_1:', 'rts', 'mov #1,r0',
          # pe_fchk(r4 = letter) -> r0 = 1 while the deck slot still holds the pad's cue: its REG bit (the engine
          # holds the slot), no CALL of ours in flight for it (its CREQ bit clear and CPEND not its
          # slot), deck pad state 1 / 2 (a cue / loop cue: the deck's press
          # gate FUN_08d38f8e), its track id = the pad's key (not 0) - the deck's clears (o8_r837a / o8_r8536,
          # FUN_08d379ac, the REC / loop-press link clear) end it, as on the MK2 (leaf, r0..r3)
          'pe_fchk:', 'mov #7,r0', 'cmp/hi r0,r4', 'bt fk_no', 'mov #1,r2', 'shld r4,r2',
          'mov.l L_cmp8,r1', 'mov.l @(20,r1),r0', 'tst r2,r0', 'bt fk_no', 'mov.l @(%d,r1),r0' % O_CREQ, 'tst r2,r0',
          'bf fk_no', 'mov r1,r3', 'add #%d,r3' % O_CKEY, 'mov.l @(%d,r3),r0' % (O_CFLY - O_CKEY), 'tst r2,r0',
          'bf fk_no', 'mov.l @(%d,r1),r0' % O_CPEND, 'mov r4,r3', 'add #1,r3', 'cmp/eq r3,r0', 'bt fk_no',
          'mov r4,r0', 'add #1,r0', 'shll2 r0', 'mov.l L_cmpad,r1', 'mov.l @(r0,r1),r0', 'add #-1,r0', 'mov #1,r3',
          'cmp/hi r3,r0', 'bt fk_no',
          'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_cmkey,r2', 'add r1,r2', 'mov.l @r2,r0', 'shll8 r0', 'tst r0,r0',
          'bt fk_no', 'mov.l L_cmtid,r3', 'add #8,r1', 'add r3,r1', 'mov.l @r1,r3', 'shll8 r3', 'cmp/eq r0,r3',
          'bf fk_no', 'mov.l @(4,r1),r3', 'mov.l @(4,r2),r0', 'cmp/eq r0,r3', 'bf fk_no', 'rts', 'mov #1,r0',
          'fk_no:', 'rts', 'mov #0,r0',
          # co_callfl(r4 = letter) -> r0 = 1 while its CALL is in flight: requested (CREQ bit),
          # started and not yet registered (CPEND = its slot), or its deck slot being registered (pad state 5 / 6:
          # the MK2's slot type 3, on which DELETE does nothing - FUN_094923da).  Leaf, r0..r3
          'co_callfl:', 'mov.l L_cmp8,r1', 'mov #1,r2', 'shld r4,r2', 'mov.l @(%d,r1),r0' % O_CREQ, 'tst r2,r0',
          'bf cfl_1', 'mov r1,r3', 'add #%d,r3' % O_CKEY, 'mov.l @(%d,r3),r0' % (O_CFLY - O_CKEY), 'tst r2,r0',
          'bf cfl_1', 'mov.l @(%d,r1),r0' % O_CPEND, 'mov r4,r3', 'add #1,r3', 'cmp/eq r3,r0', 'bt cfl_1',
          'mov r3,r0', 'shll2 r0', 'mov.l L_cmpad,r1', 'mov.l @(r0,r1),r0', 'add #-5,r0', 'mov #1,r2', 'cmp/hi r2,r0',
          'bf cfl_1', 'rts', 'mov #0,r0',
          'cfl_1:', 'rts', 'mov #1,r0',
          # pe_fvalid(r4 = letter): pe_fchk, but 1 while a switch is pending (the deck follows the engine meanwhile)
          'pe_fvalid:', 'mov.l L_cmco,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt pe_fchk', 'rts', 'mov #1,r0',
          # co_d2 -> r1 = the deck's load-time copy of the loaded track: INFO when INFO is not desc2's track but the
          # one the engine's last phase-10 report loaded (CO_AAK, set: its key word bytes 0..2 not 0 - the CONTINUE
          # auto-advance, which writes no desc2: FUN_08d3a0ec is the browse load's), else desc2 (0x0b6c4224). +8 = the
          # file type in both. Keeps r2 and r4..r14 (r0 / r3 used); its callers (co_fill, co_load, co_auto's collapse,
          # co_rec: the file type / FLAC guard only) compare r1 with r2 by keq. desc2
          # itself is never written (the browse load reads it)
          'co_d2:', 'mov.l r2,@-r15', 'mov.l L_cminfo,r1', 'mov.l L_cmd2,r2'] + keq('r1', 'r2', 'r0', 'r3', 'd2_ne') + [
          'bra d2_d2', 'nop',
          'd2_ne:', 'mov.l L_cmaak,r2', 'mov.l @r2,r0', 'shll8 r0', 'tst r0,r0', 'bt d2_d2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'd2_d2') + ['bra d2_x', 'nop',
          'd2_d2:', 'mov.l L_cmd2,r1',
          'd2_x:', 'rts', 'mov.l @r15+,r2',
          '.align 4', 'L_cmd2: .long %#x' % DESC2, 'L_cmaak: .long %#x' % (co + CO_AAK), 'L_cmfor: .long %#x' % hc4['foreign'], 'L_cmco: .long %#x' % co, 'L_cminfo: .long %#x' % INFO,
          'L_cmblink: .long %#x' % hc4['blink'], 'L_cm720: .long %d' % SW_FRAMES, 'L_cmli: .long %#x' % (co + CO_LI),
          'L_cmmk: .long %#x' % hc4['modelkey'], 'L_cmrb: .long %#x' % hc4['rebuilt'], 'L_cmex: .long %#x' % hc4['extra'],
          'L_cmp8: .long %#x' % p8, 'L_cmpad: .long %#x' % own8['pad'], 'L_cmkey: .long %#x' % PK,
          'L_cmtid: .long %#x' % own8['tid']]
    # co_ectx(r4 = letter) -> r0 = 1 unless the pad's key is INFO's and its engine slot's (mra[letter + 1]) descriptor is
    # not INFO+0x20's (MK2CORE_LISTCTX: the MK2's FUN_09538264 / FUN_09445cea rule, see LISTCTX).
    # Leaf, r0..r3 only (no mul: macl untouched), r4..r14 kept
    if LISTCTX and carry:
        L += ['.align 2', 'co_ectx:', 'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_eckey,r0', 'add r0,r1',
              'mov.l L_ecinfo,r2'] + keq('r1', 'r2', 'r0', 'r3', 'ce_1') + [
              'mov r4,r0', 'add #1,r0', 'shll2 r0', 'shll r0', 'mov r0,r3', 'shll2 r0', 'add r0,r3', 'shll r0',
              'add r0,r3', 'mov.l L_ecmra,r1', 'add r3,r1', 'add #%d,r2' % INFO_DESC]       # r1 = mra[l+1], r2 = +0x20
        for i, off in enumerate(MRA_DESC):
            L += ['mov.l @(%d,r1),r0' % off, 'mov.l @(%d,r2),r3' % (4 * i)] + \
                 (['shll8 r0', 'shll8 r3'] if i == 0 else []) + ['cmp/eq r0,r3', 'bf ce_0']
        L += ['ce_1:', 'rts', 'mov #1,r0',
              'ce_0:', 'rts', 'mov #0,r0', '.align 4',
              'L_eckey: .long %#x' % PK, 'L_ecinfo: .long %#x' % INFO, 'L_ecmra: .long %#x' % own8['mra']]
    # co_fill(r4 = letter): the pad takes the 8-cue model's cue (auto-load, CALL): its key = the model's, colour 0 (the
    # live one shows: co_col), its type = desc2's when desc2 holds this track (a browse load), its loop bit = the model's.
    # r0..r3 (co_rmw), r4..r14 kept
    L += ['.align 2', 'co_fill:', 'sts.l pr,@-r15',
          'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_cfkey,r0', 'add r0,r1', 'mov.l L_cfmk,r2',
          'mov.l @r2,r0', 'mov.l r0,@r1', 'mov.l @(4,r2),r0', 'mov.l r0,@(4,r1)',
          'mov r4,r1', 'shll2 r1', 'mov.l L_cfcol,r0', 'add r0,r1', 'mov #0,r0', 'mov.l r0,@r1',
          'bsr co_d2', 'nop'] + keq('r1', 'r2', 'r0', 'r3', 'cf_nt') + ['bra cf_t', 'mov.l @(8,r1),r0',
          'cf_nt:', 'mov #0,r0',
          'cf_t:', 'mov r4,r1', 'shll2 r1', 'mov.l L_cftype,r2', 'add r2,r1', 'mov.l r0,@r1',
          'mov.l L_cflm,r1', 'mov.b @r1,r0', 'extu.b r0,r0', 'mov #0,r1', 'sub r4,r1', 'shld r1,r0', 'and #1,r0',
          'shld r4,r0', 'mov r0,r3', 'mov #1,r2', 'shld r4,r2', 'not r2,r2', 'mov.l L_cfco,r1', 'add #%d,r1' % CO_PLOOP,
          'bsr co_rmw', 'nop', 'lds.l @r15+,pr', 'rts', 'nop',
          '.align 4', 'L_cfkey: .long %#x' % PK, 'L_cfmk: .long %#x' % hc4['modelkey'], 'L_cfcol: .long %#x' % PC,
          'L_cftype: .long %#x' % PT, 'L_cflm: .long %#x' % hc4['loopmask'],
          'L_cfco: .long %#x' % co]
    # co_fdel(r4 = letter): DELETE on a pad holding another track's cue (the MK2's FUN_09485454 -> FUN_09482d3a): the pad
    # empties and its deck slot record is cleared (pad state 0, track id 0: what the deck's FUN_08d384fc clears; not
    # FUN_08d379ac, whose FUN_08d3c590 also resets the deck's current loop state); the engine slot stays.  No 0x7d7:
    # the MK2 sends one with the original track's identity but its stick keeps the cue - here nothing goes to
    # the stick, the same outcome without a delete the 700's DB path could apply to the loaded track's record
    L += ['.align 2', 'co_fdel:', 'sts.l pr,@-r15', 'mov.l r4,@-r15', 'mov #1,r0', 'shld r4,r0', 'bsr co_fclr', 'nop',
          'mov.l @r15+,r4', 'mov r4,r0', 'add #1,r0', 'shll2 r0', 'mov.l L_fdpad,r1', 'mov #0,r2', 'mov.l r2,@(r0,r1)',
          'shll r0', 'mov.l L_fdtid,r1', 'add r0,r1', 'mov.l r2,@r1', 'mov.l r2,@(4,r1)',
          'lds.l @r15+,pr', 'rts', 'nop', '.align 4',
          'L_fdpad: .long %#x' % own8['pad'], 'L_fdtid: .long %#x' % own8['tid']]
    # co_gui (CO_GUI, every refresh; r5 = lit, r6 = loop bits as hc4 has them) -> r0 / r1: INFO's key noted (co_ldwin),
    # the switch window; a carried pad whose deck slot dropped its cue empties (pe_fvalid); outside CALL mode the carried
    # pads are lit with their own loop bit (MK2: the GUI looks at the slot type only); in CALL mode they are off (a
    # stored cue of the loaded track on that letter shows instead, hc4: stored & not loaded = callable)
    L += ['.align 2', 'co_gui:'] + push('r8', 'r9', 'r10', 'r11') + ['mov r5,r10', 'mov r6,r11',
          'bsr co_ldwin', 'nop', 'bsr co_swchk', 'nop',
          'mov.l L_cgfor,r8', 'mov.l @r8,r9', 'tst r9,r9', 'bt cg_out', 'mov #0,r4',
          'cg_vl:', 'mov #1,r0', 'shld r4,r0', 'tst r0,r9', 'bt cg_vn', 'bsr pe_fvalid', 'nop', 'tst r0,r0', 'bf cg_vn',
          'mov #1,r0', 'shld r4,r0', 'bsr co_fclr', 'nop', 'mov.l L_cgco,r1', 'mov.l @(%d,r1),r0' % CO_NVAL, 'add #1,r0',
          'mov.l r0,@(%d,r1)' % CO_NVAL,
          'cg_vn:', 'add #1,r4', 'mov r4,r0', 'cmp/eq #8,r0', 'bf cg_vl',
          'mov.l @r8,r9', 'mov.l L_cgcm,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cg_out',
          'or r9,r10', 'mov.l L_cgco,r1', 'mov.l @(%d,r1),r0' % CO_PLOOP, 'and r9,r0', 'not r9,r1', 'and r1,r11',
          'or r0,r11',
          'cg_out:', 'mov r10,r0', 'mov r11,r1'] + pop('r8', 'r9', 'r10', 'r11') + ['rts', 'nop', '.align 4',
          'L_cgfor: .long %#x' % hc4['foreign'], 'L_cgco: .long %#x' % co, 'L_cgcm: .long %#x' % hc4['callmode']]
    # co_touch (CO_TOUCH, a pad of the row touched with a track loaded; r5 = the letter) -> -1 hc4's dispatch, 0 nothing,
    # 1 the press.  The MK2's pad dispatch FUN_094923da / FUN_0949233e by the slot's type: DELETE mode - a carried pad is
    # deleted here (co_fdel), an own one by hc4 (del_cue); CALL mode - an own pad jumps (hc4), a letter with a stored cue
    # of the loaded track takes it (the pad changes owner: co_fill, LOADED; then the press registers it for this track),
    # else nothing (a carried pad without one looks empty in CALL mode); normal - a carried pad is pressed (pe_jump
    # pj_for), an own one by hc4, an empty one records (hc4).  REC / DELETE / CALL wait while the track is not settled
    # (co_win: del_cue / rec_send act on the model's track).  An own pad's DELETE and the CALL conversion also need
    # INFO = VAR_MODELKEY whatever the
    # time (r11: del_cue builds its 0x7d7 from INFO and MSTAB, the CALL's pair registers for INFO); the expiring window
    # (r10) is enough for a REC (the deck labels the record by the track id it stamps at the request, co_rec) and for a
    # carried pad's DELETE (nothing goes to the stick)
    L += ['.align 2', 'co_touch:'] + push('r8', 'r9', 'r10', 'r11') + ['mov r5,r8', 'mov #1,r9', 'shld r8,r9',
          'bsr co_swchk', 'nop', 'bsr co_win', 'nop', 'mov r0,r10', 'mov r0,r11',
          'mov.l L_ctinfo,r1', 'mov.l L_ctmk,r2'] + keq('r1', 'r2', 'r0', 'r3', 'ct_ns') + ['bra ct_s', 'nop',
          'ct_ns:', 'mov #1,r11',
          'ct_s:', 'mov.l L_ctdel,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt ct_nd',
          'mov.l L_ctfor,r1', 'mov.l @r1,r0', 'tst r9,r0', 'bt ct_dn', 'tst r10,r10', 'bf ct_0',
          'bsr co_fdel', 'mov r8,r4', 'bra ct_0', 'nop',
          # an own pad whose CALL is in flight: DELETE does nothing (the MK2 on a slot of type 3)
          'ct_dn:', 'mov.l L_ctld,r1', 'mov.l @r1,r0', 'tst r9,r0', 'bt ct_m1', 'tst r11,r11', 'bf ct_0',
          'bsr co_callfl', 'mov r8,r4', 'tst r0,r0', 'bf ct_0', 'bra ct_m1', 'nop',
          'ct_nd:', 'mov.l L_ctcm,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt ct_nm',
          'mov.l L_ctld,r1', 'mov.l @r1,r0', 'tst r9,r0', 'bf ct_m1',
          'mov.l L_ctmask,r1', 'mov.b @r1,r0', 'tst r9,r0', 'bt ct_0', 'tst r11,r11', 'bf ct_0',
          'mov r9,r0', 'bsr co_fclr', 'nop', 'bsr co_fill', 'mov r8,r4',
          'mov.l L_ctld,r1', 'mov #-1,r2', 'bsr co_rmw', 'mov r9,r3', 'bra ct_out', 'mov #1,r0',
          'ct_nm:', 'mov.l L_ctfor,r1', 'mov.l @r1,r0', 'tst r9,r0', 'bf ct_1',
          'mov.l L_ctld,r1', 'mov.l @r1,r0', 'tst r9,r0', 'bf ct_m1', 'tst r10,r10', 'bt ct_m1',
          'ct_0:', 'bra ct_out', 'mov #0,r0',
          'ct_1:', 'bra ct_out', 'mov #1,r0',
          'ct_m1:', 'mov #-1,r0',
          'ct_out:'] + pop('r8', 'r9', 'r10', 'r11') + ['rts', 'nop', '.align 4',
          'L_ctdel: .long %#x' % hc4['delmode'], 'L_ctfor: .long %#x' % hc4['foreign'], 'L_ctld: .long %#x' % hc4['loaded'],
          'L_ctcm: .long %#x' % hc4['callmode'], 'L_ctmask: .long %#x' % hc4['mask'], 'L_ctinfo: .long %#x' % INFO,
          'L_ctmk: .long %#x' % hc4['modelkey']]
    if not carry:
        # carry-over off: the pads empty at every load (hc4's LOADED = 0), its colours / auto-load / records unchanged
        L += ['.align 2', 'co_load:', 'mov.l L_cxfor,r1', 'mov #0,r0', 'rts', 'mov.l r0,@r1',
              'co_auto:', 'rts', 'mov r5,r0',
              'co_col:', 'rts', 'mov r5,r0',
              'co_rec:', 'rts', 'mov #1,r0', '.align 4', 'L_cxfor: .long %#x' % hc4['foreign']]
        if PEEK:   # co_load 0, co_auto = the flag -> ui_dec: the flag set: VAR_MASK, clear: 0
            L += ['co_peek:', 'tst r5,r5', 'bt cpx_0', 'rts', 'mov r6,r0', 'cpx_0:', 'rts', 'mov #0,r0']
        return L
    # co_load (CO_LOAD, the GUI's first refresh after the stub built a cue list; r5 = the mask) -> r0 = LOADED: every pad
    # holding a cue keeps it (MK2, HOT CUE AUTO LOAD off: 0x411 flags 0 / 0 / 0, nothing cleared); one whose cue is this
    # track's (its key = VAR_MODELKEY) is an own pad again, the others hold another track's (VAR_FOREIGN).  The switch
    # window ends (the cue list of the track the engine plays came).  Own again only
    # while the model holds that letter (VAR_MASK, r5: LOADED stays inside it - pj_notreg registers a LOADED pad from
    # MSTAB, whose word for a letter the model lacks is another track's) and the deck slot still holds that track's cue
    # (its track id = the pad's key: a slot the deck cleared, eject / the 0x58 path, shows empty, as on the MK2); a pad
    # of this track that is not own stays a pad of its own (VAR_FOREIGN: pressed while its deck slot holds the cue, a
    # plain jump on this track; pe_fchk drops it when not).  carryflac False: no carried pad stays when the newly
    # loaded track is a FLAC (desc2 +8 == 5 and desc2 = the model's track), and no FLAC track's cue is ever carried
    # (the pad's type 5) - cpudec's file slots.
    # The auto-advance key ends here too: co_aakend (below)
    L += ['.align 2', 'co_load:'] + push('r8', 'r9', 'r10', 'r11', 'r12') + [
          'mov.l L_clco,r8', 'mov #0,r0', 'mov.l r0,@r8', 'bsr co_aakend', 'nop',
          'mov.l L_clld,r1', 'mov.l @r1,r9', 'mov.l L_clfor,r1', 'mov.l @r1,r0', 'or r0,r9',
          'mov #0,r10', 'mov #0,r11', 'mov #0,r12']
    if not carryflac:
        L += ['bsr co_d2', 'nop', 'mov.l L_clmk,r2'] + keq('r1', 'r2', 'r0', 'r3', 'cl_nf') + [
              'mov.l @(8,r1),r0', 'cmp/eq #%d,r0' % FLAC_TYPE, 'movt r12', 'cl_nf:']
    L += ['mov #0,r4',
          'cl_l:', 'mov #1,r0', 'shld r4,r0', 'tst r0,r9', 'bt cl_n',
          'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_clkey,r0', 'add r0,r1', 'mov.l L_clmk,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'cl_f') + ['mov #1,r0', 'shld r4,r0', 'tst r0,r5', 'bt cl_f',
          'mov r4,r2', 'add #1,r2', 'shll2 r2', 'shll r2', 'mov.l L_cltid,r0', 'add r0,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'cl_f') + \
         (['bsr co_ectx', 'nop', 'tst r0,r0', 'bt cl_f'] if LISTCTX else []) + [   # the list context
          'mov #1,r0', 'shld r4,r0', 'bra cl_n', 'or r0,r10',
          'cl_f:']
    if not carryflac:
        L += ['tst r12,r12', 'bf cl_n', 'mov r4,r0', 'shll2 r0', 'mov.l L_cltype,r1', 'mov.l @(r0,r1),r0',
              'cmp/eq #%d,r0' % FLAC_TYPE, 'bt cl_n']
    L += ['mov #1,r0', 'shld r4,r0', 'or r0,r11',
          'cl_n:', 'add #1,r4', 'mov r4,r0', 'cmp/eq #8,r0', 'bf cl_l',
          'mov.l L_clfor,r1', 'mov #0,r2', 'bsr co_rmw', 'mov r11,r3',
          'mov r10,r0'] + pop('r8', 'r9', 'r10', 'r11', 'r12') + ['rts', 'nop', '.align 4',
          'L_clco: .long %#x' % co, 'L_clld: .long %#x' % hc4['loaded'], 'L_clfor: .long %#x' % hc4['foreign'],
          'L_clmk: .long %#x' % hc4['modelkey'], 'L_clkey: .long %#x' % PK,
          'L_cltype: .long %#x' % PT, 'L_cltid: .long %#x' % own8['tid']]
    # co_auto (CO_AUTO; r5 = the deck's auto-load flag INFO+0x3c - the last browse load's, r6 = the mask) -> r0 = the
    # decision.  It is the LOAD LATCH (CO_LDK, set only where a real load
    # happens: co_ldhook / ack_wrap; CO_LDS from o8_dlfill), consumed here with interrupts masked (a test "INFO's key =
    # co_d2's" would be a state: true again at a seamless crossing / carried switch back INTO the browse-loaded track,
    # and wrong after a browse load made while PERFORM was closed):
    #   no latch -> 0: a seamless crossing (either way), a carried pad's switch, a rebuild of the same track never load
    #     hot cues - the MK2 (0x0949845c) / stock 700 (FUN_08d36a82) deck posts no hot cue load there, the pads stay
    #     (co_load: own again / carried);
    #   the latch's track = VAR_MODELKEY (this cue list is the load's own) -> consumed; the flag set: no carried pad
    #     stays (MK2: 0x411 +0x54 clears every slot without a cue of the new track) and every stored cue goes on its
    #     pad (co_fill) -> 1; flag clear -> 0 (MK2 AUTO LOAD off: nothing loaded, nothing cleared);
    #   the latch's track = INFO but not the model's (a cue list of the previous track landing during the load), or
    #     its cue list not built yet (CO_LDS 0: the auto-advance's report came, the deck's INFO follows later) -> 0,
    #     the latch kept for its own cue list;
    #   else (its cue list was built, then another one came - a crossing after a load made while PERFORM was closed:
    #     ui_have runs only on PERFORM refreshes, so both collapse into this one decision) -> consumed (CO_NLC); with
    #     the flag set the load had put that track's cues on the pads and the crossing carried them: they are the deck
    #     slots that hold that track's cue (pe_fchk: REG, no CALL in flight, pad state 1 / 2, track id = it) -> VAR_FOREIGN
    #     (key = it, colour 0: never shown, type desc2 +8 when desc2 is it, loop bit = pad state 2; the FLAC guards as
    #     co_load's), VAR_LOADED 0, every other pad empty -> 0.  Flag clear: co_load's result stands -> 0.
    # r8..r14 kept (pushed); co_fill / pe_fchk / co_rmw keep r4..r14
    L += ['.align 2', 'co_auto:'] + push('r8', 'r9', 'r10', 'r11', 'r12') + [
          'mov r5,r10', 'mov r6,r8', 'mov.l L_caldk,r9',
          _stc(7), 'mov r7,r0', 'or #240,r0', _ldc(0),
          'mov.l @r9,r0', 'shll8 r0', 'tst r0,r0', 'bt ca_keep',
          'mov.l L_camk,r2'] + keq('r9', 'r2', 'r0', 'r3', 'ca_nm') + [
          'mov #0,r0', 'mov.l r0,@r9', 'mov.l r0,@(4,r9)', 'mov.l r0,@(%d,r9)' % (CO_LDS - CO_LDK), _ldc(7),
          'tst r10,r10', 'bt ca_0',
          'mov.l L_cafor,r1', 'mov #0,r2', 'bsr co_rmw', 'mov #0,r3', 'mov #0,r9',
          'ca_l:', 'mov #1,r0', 'shld r9,r0', 'tst r0,r8', 'bt ca_n', 'bsr co_fill', 'mov r9,r4',
          'ca_n:', 'add #1,r9', 'mov r9,r0', 'cmp/eq #8,r0', 'bf ca_l', 'bra ca_out', 'mov #1,r0',
          'ca_nm:', 'mov.l L_cainfo,r2'] + keq('r9', 'r2', 'r0', 'r3', 'ca_ni') + ['bra ca_keep', 'nop',
          'ca_ni:', 'mov.l @(%d,r9),r0' % (CO_LDS - CO_LDK), 'tst r0,r0', 'bt ca_keep',
          'mov.l @r9,r11', 'mov.l @(4,r9),r12', 'mov #0,r0', 'mov.l r0,@r9', 'mov.l r0,@(4,r9)',
          'mov.l r0,@(%d,r9)' % (CO_LDS - CO_LDK), 'mov.l @(%d,r9),r0' % (CO_NLC - CO_LDK), 'add #1,r0',
          'mov.l r0,@(%d,r9)' % (CO_NLC - CO_LDK), _ldc(7),
          'tst r10,r10', 'bf ca_coll',
          'bra ca_0', 'nop',
          'ca_keep:', _ldc(7),
          'ca_0:', 'mov #0,r0',
          'ca_out:'] + pop('r8', 'r9', 'r10', 'r11', 'r12') + ['rts', 'nop',
          'ca_coll:', 'mov #0,r10', 'mov.l L_cad2,r1', 'mov.l @r1,r0', 'shll8 r0', 'mov r11,r2', 'shll8 r2', 'cmp/eq r0,r2',
          'bf cx_t', 'mov.l @(4,r1),r0', 'cmp/eq r0,r12', 'bf cx_t', 'mov.l @(8,r1),r10',
          'cx_t:', 'mov #0,r9']
    if not carryflac:
        L += ['mov r10,r0', 'cmp/eq #%d,r0' % FLAC_TYPE, 'bt cx_set', 'bsr co_d2', 'nop', 'mov.l L_camk,r2'] + \
             keq('r1', 'r2', 'r0', 'r3', 'cx_nf') + ['mov.l @(8,r1),r0', 'cmp/eq #%d,r0' % FLAC_TYPE, 'bt cx_set',
                                                     'cx_nf:']
    L += ['mov #0,r4',
          'cx_l:', 'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_cxkey,r0', 'add r0,r1', 'mov.l r11,@r1',
          'mov.l r12,@(4,r1)', 'bsr pe_fchk', 'nop', 'tst r0,r0', 'bt cx_n',
          'mov #1,r0', 'shld r4,r0', 'or r0,r9',
          'mov r4,r1', 'shll2 r1', 'mov.l L_cxcol,r0', 'add r0,r1', 'mov #0,r0', 'mov.l r0,@r1',
          'mov r4,r1', 'shll2 r1', 'mov.l L_cxtype,r0', 'add r0,r1', 'mov.l r10,@r1',
          'mov r4,r0', 'add #1,r0', 'shll2 r0', 'mov.l L_cxpad,r1', 'mov.l @(r0,r1),r0', 'cmp/eq #2,r0', 'movt r3',
          'shld r4,r3', 'mov #1,r2', 'shld r4,r2', 'not r2,r2', 'mov.l L_cxco,r1', 'add #%d,r1' % CO_PLOOP,
          'bsr co_rmw', 'nop',
          'cx_n:', 'add #1,r4', 'mov r4,r0', 'cmp/eq #8,r0', 'bf cx_l',
          'cx_set:', 'mov.l L_cafor,r1', 'mov #0,r2', 'bsr co_rmw', 'mov r9,r3',
          'mov.l L_cald,r1', 'mov #0,r2', 'bsr co_rmw', 'mov #0,r3', 'bra ca_0', 'nop', '.align 4',
          'L_caldk: .long %#x' % (co + CO_LDK), 'L_camk: .long %#x' % hc4['modelkey'], 'L_cainfo: .long %#x' % INFO,
          'L_cafor: .long %#x' % hc4['foreign'], 'L_cald: .long %#x' % hc4['loaded'], 'L_cad2: .long %#x' % DESC2,
          'L_cxkey: .long %#x' % PK, 'L_cxcol: .long %#x' % PC, 'L_cxtype: .long %#x' % PT,
          'L_cxpad: .long %#x' % own8['pad'], 'L_cxco: .long %#x' % co]
    # co_peek (CO_PEEK; r5 = the auto-load byte, r6 = the mask) -> r0 = the VAR_LOADED the pending load's GUI
    # decision will leave (hc4 ui_have: ui_ldset0 stores co_load's answer, ui_dec the mask when co_auto answers 1), read
    # only: own = co_load's own-again pads (a pad of LOADED | VAR_FOREIGN whose key is VAR_MODELKEY, inside the mask, its
    # deck slot's track id = that key; the FLAC guard only moves carried pads); then co_auto's latch rule - no latch: own;
    # the latch = VAR_MODELKEY: the flag set -> the mask, else own; the latch = INFO, or its cue list not built: own; else
    # (the collapse) the flag set -> 0, else own.  No interrupt mask (display only: a torn latch read lasts one frame);
    # r8 kept, r0..r7 used (the hook's convention), no call
    # With MK2CORE_LISTCTX the own pads also need co_ectx (the list context), as co_load: pr and r8
    # pushed (the stack only), co_ectx keeps r4..r7
    if PEEK:
        L += ['.align 2', 'co_peek:'] + (['sts.l pr,@-r15'] if LISTCTX else []) + ['mov.l r8,@-r15',
              'mov.l L_cpld,r1', 'mov.l @r1,r7', 'mov.l L_cpfor,r1', 'mov.l @r1,r0', 'or r0,r7',
              'mov #0,r8', 'mov #0,r4',
              'cp_l:', 'mov #1,r0', 'shld r4,r0', 'tst r0,r7', 'bt cp_n',
              'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_cpkey,r0', 'add r0,r1', 'mov.l L_cpmk,r2'] + \
             keq('r1', 'r2', 'r0', 'r3', 'cp_n') + ['mov #1,r0', 'shld r4,r0', 'tst r0,r6', 'bt cp_n',
              'mov r4,r2', 'add #1,r2', 'shll2 r2', 'shll r2', 'mov.l L_cptid,r0', 'add r0,r2'] + \
             keq('r1', 'r2', 'r0', 'r3', 'cp_n') + \
             (['bsr co_ectx', 'nop', 'tst r0,r0', 'bt cp_n'] if LISTCTX else []) + ['mov #1,r0', 'shld r4,r0', 'or r0,r8',
              'cp_n:', 'add #1,r4', 'mov r4,r0', 'cmp/eq #8,r0', 'bf cp_l',
              'mov.l L_cpldk,r1', 'mov.l @r1,r0', 'shll8 r0', 'tst r0,r0', 'bt cp_own',
              'mov.l L_cpmk,r2'] + keq('r1', 'r2', 'r0', 'r3', 'cp_nm') + [
              'tst r5,r5', 'bt cp_own', 'bra cp_out', 'mov r6,r0',
              'cp_nm:', 'mov.l L_cpinfo,r2'] + keq('r1', 'r2', 'r0', 'r3', 'cp_ni') + ['bra cp_own', 'nop',
              'cp_ni:', 'mov.l @(%d,r1),r0' % (CO_LDS - CO_LDK), 'tst r0,r0', 'bt cp_own',
              'tst r5,r5', 'bt cp_own', 'bra cp_out', 'mov #0,r0',
              'cp_own:', 'mov r8,r0'] + \
             (['cp_out:', 'mov.l @r15+,r8', 'lds.l @r15+,pr', 'rts', 'nop'] if LISTCTX else
              ['cp_out:', 'rts', 'mov.l @r15+,r8']) + ['.align 4',
              'L_cpld: .long %#x' % hc4['loaded'], 'L_cpfor: .long %#x' % hc4['foreign'], 'L_cpkey: .long %#x' % PK,
              'L_cpmk: .long %#x' % hc4['modelkey'], 'L_cptid: .long %#x' % own8['tid'],
              'L_cpldk: .long %#x' % (co + CO_LDK), 'L_cpinfo: .long %#x' % INFO]
    # co_col (CO_COL, paint_bars; r5 = get_colours' 8 words for the loaded track) -> r0 = the 8 words the pads show: a
    # pad holding a cue shows that cue's colour (MK2: the slot record's own colour, FUN_09482e22 for type 1) - the
    # loaded track's word while it is the pad's track and COLCACHE is that track's (PADCOL follows it), else the colour
    # it last had (PADCOL); every other letter (empty, CALL mode's callable cues) the loaded track's word
    L += ['.align 2', 'co_col:'] + push('r8', 'r9', 'r10', 'r11', 'r12') + ['mov r5,r8', 'mov #0,r12',
          'mov.l L_cccc,r1', 'tst r1,r1', 'bt cc_v', 'mov.l @(40,r1),r0', 'tst r0,r0', 'bt cc_v', 'add #32,r1',
          'mov.l L_ccinfo,r2'] + keq('r1', 'r2', 'r0', 'r3', 'cc_v') + ['mov #1,r12',
          'cc_v:', 'mov.l L_ccld,r1', 'mov.l @r1,r9', 'mov.l L_cccm,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf cc_h',
          'mov.l L_ccfor,r1', 'mov.l @r1,r0', 'or r0,r9',
          'cc_h:', 'mov.l L_ccshow,r10', 'mov.l L_cccol,r11', 'mov #0,r4',
          'cc_l:', 'mov.l @r8+,r6', 'mov #1,r0', 'shld r4,r0', 'tst r0,r9', 'bt cc_put', 'tst r12,r12', 'bt cc_pc',
          'mov r4,r1', 'shll2 r1', 'shll r1', 'mov.l L_cckey,r0', 'add r0,r1', 'mov.l L_ccinfo,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'cc_pc') + ['mov r4,r1', 'shll2 r1', 'add r11,r1', 'bra cc_put', 'mov.l r6,@r1',
          'cc_pc:', 'mov r4,r1', 'shll2 r1', 'add r11,r1', 'mov.l @r1,r6',
          'cc_put:', 'mov.l r6,@r10', 'add #4,r10', 'add #1,r4', 'mov r4,r0', 'cmp/eq #8,r0', 'bf cc_l',
          'mov.l L_ccshow,r0'] + pop('r8', 'r9', 'r10', 'r11', 'r12') + ['rts', 'nop', '.align 4',
          'L_cccc: .long %#x' % hc4['ccache'], 'L_ccinfo: .long %#x' % INFO, 'L_ccld: .long %#x' % hc4['loaded'],
          'L_cccm: .long %#x' % hc4['callmode'], 'L_ccfor: .long %#x' % hc4['foreign'], 'L_ccshow: .long %#x' % SH,
          'L_cccol: .long %#x' % PC, 'L_cckey: .long %#x' % PK]
    # co_rec (CO_REC, the record task's rec_send for hot 1..8; r5 = the letter, r6 = the record entry) -> r0 = 1: the
    # model's track (hc4 updates its model), 0: another track's (the engine switched to a carried pad's track between the
    # REC request and this record: the pad now holds that track's cue, the model stays).  The pad's
    # track = its deck slot's id, stamped by FUN_08d39940 at the REC request (none: the model's)
    L += ['.align 2', 'co_rec:'] + push('r8', 'r9', 'r10') + ['mov r5,r8', 'mov #1,r9', 'shld r8,r9', 'mov r6,r10',
          'mov r8,r1', 'add #1,r1', 'shll2 r1', 'shll r1', 'mov.l L_crtid,r0', 'add r0,r1', 'mov.l @r1,r0', 'shll8 r0',
          'tst r0,r0', 'bf cr_k', 'mov.l L_crmk,r1',
          'cr_k:', 'mov r8,r2', 'shll2 r2', 'shll r2', 'mov.l L_crkey,r0', 'add r0,r2',
          'mov.l @r1,r0', 'mov.l r0,@r2', 'mov.l @(4,r1),r0', 'mov.l r0,@(4,r2)',
          'mov r8,r1', 'shll2 r1', 'mov.l L_crcol,r0', 'add r0,r1', 'mov #0,r0', 'mov.l r0,@r1',
          'bsr co_d2', 'nop'] + keq('r1', 'r2', 'r0', 'r3', 'cr_nt') + ['bra cr_t', 'mov.l @(8,r1),r0',
          'cr_nt:', 'mov #0,r0',
          'cr_t:', 'mov r8,r1', 'shll2 r1', 'mov.l L_crtype,r3', 'add r3,r1', 'mov.l r0,@r1',
          'mov.l @r10,r0', 'and #1,r0', 'shld r8,r0', 'mov r0,r3', 'not r9,r2', 'mov.l L_crco,r1',
          'add #%d,r1' % CO_PLOOP, 'bsr co_rmw', 'nop',
          'mov.l L_crco,r1', 'mov.l @(%d,r1),r0' % CO_NREC, 'add #1,r0', 'mov.l r0,@(%d,r1)' % CO_NREC,
          'mov r8,r1', 'shll2 r1', 'shll r1', 'mov.l L_crkey,r0', 'add r0,r1', 'mov.l L_crmk,r2'] + \
         keq('r1', 'r2', 'r0', 'r3', 'cr_f') + ['mov r9,r0', 'bsr co_fclr', 'nop', 'bra cr_out', 'mov #1,r0',
          'cr_f:', 'mov r9,r0', 'bsr co_fset', 'nop', 'mov.l L_crld,r1', 'not r9,r2', 'bsr co_rmw', 'mov #0,r3',
          'mov #0,r0',
          'cr_out:'] + pop('r8', 'r9', 'r10') + ['rts', 'nop', '.align 4',
          'L_crtid: .long %#x' % own8['tid'], 'L_crmk: .long %#x' % hc4['modelkey'], 'L_crkey: .long %#x' % PK,
          'L_crcol: .long %#x' % PC, 'L_crtype: .long %#x' % PT, 'L_crco: .long %#x' % co,
          'L_crld: .long %#x' % hc4['loaded']]
    # co_aakend (co_load, every cue list the GUI takes; leaf, r0..r3 / r7, r5 kept):
    # a cue list for a track other than the auto-advance key's (CO_AAK) ends that key - the deck has left the track the
    # engine's phase-10 report loaded (a browse load, a seamless crossing either way, a carried switch: none is that
    # load), so a later return to it (a crossing, forward or reverse) is no load either; o8_keyon's clear at a carried
    # press stays.  Not while the deck's own auto-advance chain runs (0x0b6c428c 1..3, pe_jump's test): ack_wrap
    # (MidManager) writes the key at the report before the deck (FUN_08d2fdd4) sets 428c = 1, and the deck's periodic
    # FUN_08d4bdb2 writes INFO = that key only while 428c is 1 (then 2, 0x08d4c308..0x08d4c340) - a cue list of the old
    # track landing meanwhile must not take the new key away.  The tests and the clear run with interrupts masked (the
    # MidManager task writes the key); left open: the report's hand-off from ack_wrap to the deck task (428c still 0)
    L += ['.align 2', 'co_aakend:', _stc(7), 'mov r7,r0', 'or #240,r0', _ldc(0),
          'mov.l L_aeaa,r1', 'mov.l @r1,r0', 'add #-1,r0', 'mov #2,r3', 'cmp/hs r0,r3', 'bt ae_x',
          'mov.l L_aeinfo,r1', 'mov.l L_aeaak,r2'] + keq('r1', 'r2', 'r0', 'r3', 'ae_clr') + ['bra ae_x', 'nop',
          'ae_clr:', 'mov #0,r0', 'mov.l r0,@r2', 'mov.l r0,@(4,r2)',
          'ae_x:', _ldc(7), 'rts', 'nop', '.align 4',
          'L_aeaa: .long %#x' % AALOAD, 'L_aeinfo: .long %#x' % INFO, 'L_aeaak: .long %#x' % (co + CO_AAK)]
    # co_ldhook (the load latch): the deck's 0x40f handler FUN_08d31c14 calls FUN_08d3a0ec (the load start:
    # desc2, LDBUSY, the engine load) through the pool word 0x08d31e7c (own8.apply points it here; the only reader is
    # 0x08d31dc6): every browse / LINK load and instant double, in the deck task, whatever the screen, after the handler
    # wrote INFO (the new track, +0x3c its auto-load flag) and before the engine loads it or its cue list is built.  The
    # latch takes INFO's key (CO_LDS 0, counted) and the auto-advance key ends (CO_AAK 0: a browse load is not the
    # engine's own load, whatever the screen); interrupts masked (the
    # MidManager task's ack_wrap writes the same words).  Uses r0..r3 only, then FUN_08d3a0ec (no arguments) with the
    # caller's pr.  With MK2CORE_SHADOWFIX ld_fn: the label co_ldhook jumps to in place of
    # FUN_08d3a0ec - transplant.py's sync_08d3a0ec (mirror_sync, then FUN_08d3a0ec: the load start reads ctx +0x394 /
    # +0x3cc / +0x340 / +0x390 and the shadow descriptor, which the MK2's twin reads live); None = FUN_08d3a0ec itself
    L += ['.align 2', 'co_ldhook:', 'mov.l L_lhaak,r3', _stc(2), 'mov r2,r0', 'or #240,r0', _ldc(0),
          'mov.l L_lhinfo,r1', 'mov.l @r1,r0', 'mov.l r0,@(%d,r3)' % (CO_LDK - CO_AAK), 'mov.l @(4,r1),r0',
          'mov.l r0,@(%d,r3)' % (CO_LDK + 4 - CO_AAK), 'mov #0,r0', 'mov.l r0,@(%d,r3)' % (CO_LDS - CO_AAK),
          'mov.l r0,@r3', 'mov.l r0,@(4,r3)', 'mov.l @(%d,r3),r0' % (CO_NLD - CO_AAK), 'add #1,r0',
          'mov.l r0,@(%d,r3)' % (CO_NLD - CO_AAK), _ldc(2), 'mov.l L_lhfn,r0', 'jmp @r0', 'nop', '.align 4',
          'L_lhaak: .long %#x' % (co + CO_AAK), 'L_lhinfo: .long %#x' % INFO, 'L_lhfn: .long %s' % (ld_fn or '%#x' % F_LOAD40F)]
    return L
