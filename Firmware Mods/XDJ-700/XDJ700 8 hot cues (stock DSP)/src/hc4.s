; XDJ-700 v1.15 4-pad HOT CUE row (A-D / E-H + BANK + DELETE-CALL) - cave code.
; Assembled by sh4asm.py from build_hc4.py. Stock node tree count/order unchanged.
;
; Model: an 8-cue model (VAR_MASK / MSTAB / VAR_LOADED) owns the pads; the stub
; fills it for EVERY track from the deck's cue fetch (the cue service's reply: A..C in the
; stock slots, D..H + colours in LINKEXT / LINKCOL via lk_deck - the MK2's way, "option B",
; docs/cue_chain_FINDINGS.md). A pad press goes through eng_jump: in the stock-DSP builds a
; 3-slot LRU over the 700 DSP's three hot cue slots (register on a miss, from the captured
; 0x16 / 0x17 templates of eng_hook); in the 8 Hot Cue Preload builds (route B) the DSP mod's
; transplant replaces eng_jump by pe_jump (every cue its own deck slot) and puts the stock
; bytes back over eng_hook and reg_ack_wrapper. BANK is a pure remap (A..D / E..H).
;
; Hot cue carry-over (the XDJ-1000MK2's: HOT CUE AUTO LOAD off keeps the pads at a load, a press of a
; pad holding another track's cue switches the engine to that track): VAR_COHOOK, 0 here, is the hook the 8 Hot Cue
; Preload builds' transplant sets (pre8.py co_hook). Called with r4 = the op (r5..r7 its arguments; r0 / r1 back;
; r8..r14 kept) at: a load (CO_LOAD 1, ui_have: which pads keep a cue of this track), the auto-load decision (CO_AUTO
; 2, ui_dec), the pad colours (CO_COL 3, paint_bars), a pad touch (CO_TOUCH 4, tw_hit: -1 = the dispatch below, 0 =
; nothing, 1 = the press), a record (CO_REC 5, rec_send: 0 = another track's, the model stays), the pad masks (CO_GUI
; 6, ui_wrapper: lit / loop). VAR_FOREIGN = the pads holding another track's cue (the hook keeps it; tw_dcrel reads
; it); VAR_MODELKEY = the key the model was built for (the stub, from the deck-list builder's own key). With the
; hook 0 there is no carry-over: every path is the stock-DSP one.
;
; Symbols from build_hc4.py: EXTDIR CMAX VAR_BANK VAR_BANKPREV VAR_MASK VAR_REBUILT VAR_EXTRA
;   PADIMG KIDS DCIMG G0 G1 G2 ND GBANK NDC NREC NDASH HOOK_RESUME
;   TMPL16 TMPL17 MSTAB MSGBUF ENG_LIT ENG_RESUME VAR_LOOPMASK (hot loops, see rec_send / ui_wrapper)
;   VAR_COHOOK VAR_FOREIGN VAR_MODELKEY (hot cue carry-over)

; ---------------------------------------------------------------------------
; ext_lookup: replacement body of the image lookup FUN_08b29708 (ids >= 1019 use
; the mod's records at EXTDIR). Entered with macl pushed, r4 = id.
; ---------------------------------------------------------------------------
ext_lookup:
    cmp/pz  r4
    bf      el_fail
    mov.w   el_c1019, r2
    cmp/ge  r2, r4
    bt      el_ext
    mov.l   el_dirvar, r2
    mov.l   @r2, r1
    mov     #44, r3
    mul.l   r4, r3
    sts     macl, r6
    bra     el_back
    add     r1, r6
el_ext:
    mov.w   el_cmax, r3
    cmp/ge  r3, r4
    bt      el_fail
    sub     r2, r4
    mov     #NZ, r0                 ; images 0..NZ-1 are stored compressed: unpack into SLOT (the markers after are raw)
    cmp/ge  r0, r4
    bt      el_raw
    ; @UNPACK (build_hc4.py: img_lz.unpack_body, the image into SLOT, then its bar in the cue colour)
el_raw:
    mov     #44, r3
    mul.l   r4, r3
    sts     macl, r6
    mov.l   el_extdir, r1
    add     r1, r6
el_back:
    mov     #24, r0
    mov.l   el_imgbase, r5
    mov.l   el_reentry, r1
    jmp     @r1
    nop
el_fail:
    mov     #0, r0
    rts
    lds.l   @r15+, macl
    .align 4
el_dirvar:
    .long 0x0e709f28
el_extdir:
    .long EXTDIR
el_imgbase:
    .long 0x08100000
el_reentry:
    .long 0x08b29728
el_c1019:
    .word 1019
el_cmax:
    .word CMAX
    .align 4
; @UNPACK_SUB (build_hc4.py: img_lz.unpack_sub + the bar literals)

; ---------------------------------------------------------------------------
; touch_wrapper(r4 = touching, r5 = x, r6 = y, r7 = raw key buffer)
; Regions (0x0c0e75bc): 0x30..0x33 pads A-D, 0x34 BANK, 0x35 DELETE-CALL, 0x1d dead.
; ---------------------------------------------------------------------------
touch_wrapper:
    sts.l   pr, @-r15               ; every panel frame (touched or not): run the deferred
    bsr     press_pump              ; stock pad press (the key buffer is cleared per frame)
    nop
    bsr     rec_pump                ; and the deferred record request
    nop
    lds.l   @r15+, pr
    mov.l   tw_blink, r1
    mov.l   @r1, r0
    add     #1, r0
    mov.l   r0, @r1                 ; panel frame counter (unread: CALL mode blinks on the 1 ms counter)
    tst     r4, r4
    bf      tw_touch
    bra     tw_release              ; release: DELETE-CALL short/long, then stock resets the region
    nop
tw_touch:
    mov.l   tw_region, r1
    mov.l   @r1, r0
    mov     #0x30, r2
    cmp/ge  r2, r0
    bf      tw_notours
    mov     #0x36, r2
    cmp/ge  r2, r0
    bt      tw_notours
    mov     #0x34, r2
    cmp/ge  r2, r0
    bf      tw_rts
    bra     tw_held                 ; BANK / DELETE-CALL held
    nop
tw_rts:
    rts
    nop
tw_toorig:
    bra     tw_orig                 ; (tw_orig is out of bt/bf reach from here)
    nop
tw_notours:
    cmp/eq  #0x1e, r0
    bf      tw_toorig                 ; held on a stock region
    mov.l   tw_mode, r1
    mov.l   @r1, r0
    cmp/eq  #7, r0
    bf      tw_toorig                 ; not the perform screen
    mov     #116, r1
    shll    r1                      ; 232 (immediates: the .word pool is out of mov.w reach)
    mov     r6, r2
    sub     r1, r2
    mov     #63, r1
    cmp/hs  r1, r2
    bt      tw_toorig                 ; y outside [232, 295)
    mov     r5, r2
    mov     #116, r1
    sub     r1, r2                  ; r2 = x - 116
    mov     #123, r1
    shll2   r1
    add     #2, r1                  ; 494
    cmp/hs  r1, r2
    bt      tw_toorig                 ; left of the row / right of DELETE-CALL: stock
    mov     #0, r3
tw_scan:
    mova    tw_xtab, r0
    mov     r3, r1
    shll2   r1
    add     r1, r0
    mov.w   @r0, r1                 ; start
    extu.w  r1, r1
    cmp/ge  r1, r2
    bf      tw_dead                 ; before this element: gap
    add     #2, r0
    mov.w   @r0, r1                 ; end
    extu.w  r1, r1
    cmp/ge  r1, r2
    bf      tw_hit                  ; start <= x < end
    add     #1, r3
    mov     r3, r0
    cmp/eq  #6, r0
    bf      tw_scan
tw_dead:
    mov.l   tw_region, r1
    mov     #0x1d, r0
    rts
    mov.l   r0, @r1
tw_hit:
    mov     r3, r0
    add     #0x30, r0
    mov.l   tw_region, r1
    mov.l   r0, @r1
    mov     r3, r0
    cmp/eq  #4, r0
    bt      tw_bank
    cmp/eq  #5, r0
    bt      tw_dc                   ; DELETE-CALL pressed: start the press timer
    mov.l   tw_pstate, r1           ; no track loaded (player state 0): as on the XDJ-1000MK2 the pad only shows its
    mov.l   @r1, r0                 ; pressed state - no record, jump or delete (a press would queue a
    tst     r0, r0                  ; record into its letter that the next real record then took)
    bt      tw_rts
    ; pad r3 (0..3): slot = bank*4 + pad + 1; locate the engine to it if the cue exists
    mov.l   tw_bankvar, r1
    mov.l   @r1, r0
    shll2   r0
    add     r3, r0
    add     #1, r0
    add     #-1, r0
    mov     r0, r3                  ; r3 = cue index 0..7
    mov.l   tw_cohook, r1           ; (hot cue carry-over) the 8 Hot Cue Preload builds decide carried pads and
    mov.l   @r1, r1                 ; the switch window first (CO_TOUCH): -1 = the dispatch below, 0 = nothing, 1 = the
    tst     r1, r1                  ; press; 0 here: no hook
    bt      tw_nohook
    sts.l   pr, @-r15
    mov.l   r3, @-r15
    mov     #4, r4                  ; CO_TOUCH
    jsr     @r1
    mov     r3, r5                  ; the letter
    mov.l   @r15+, r3
    lds.l   @r15+, pr
    cmp/eq  #-1, r0
    bt      tw_nohook
    tst     r0, r0
    bt      tw_rts2
    bra     tw_jump
    nop
tw_nohook:
    mov.l   tw_maskvar, r1
    mov.b   @r1, r2
    extu.b  r2, r2
    mov     #0, r0
    sub     r3, r0
    shld    r0, r2                  ; mask >> cue
    mov     r2, r0
    and     #1, r0                  ; r0 = present
    mov.l   tw_loaded, r1
    mov.l   @r1, r2
    mov     #0, r1
    sub     r3, r1
    shld    r1, r2
    mov     #1, r1
    and     r1, r2                  ; r2 = loaded
    mov.l   tw_delmode, r1
    mov.l   @r1, r1
    tst     r1, r1
    bf      tw_delpad               ; DELETE mode: the press deletes the cue instead
    mov.l   tw_callmode, r1
    mov.l   @r1, r1
    tst     r1, r1
    bf      tw_callpad              ; CALL mode: load a stored cue into the pad, then jump
    tst     r2, r2
    bt      tw_empty                ; empty (or stored but unloaded) pad: record (MK2)
tw_jump:
    sts.l   pr, @-r15
    mov     r3, r4
    mov.l   tw_ej, r1               ; (out of bsr reach: the carry-over hook calls)
    jsr     @r1                     ; eng_jump: r0 = DSP slot 0..2 holding the cue (registers on a miss)
    nop
    cmp/eq  #-1, r0                 ; -1: could not register it (no templates yet) - no press
    bt      tw_jdone
    mov.l   tw_pressslot, r1
    mov.b   r0, @r1
    mov.l   tw_presspend, r1        ; queue a stock pad press of that slot: the deck's own
    mov     #1, r0                  ; press SM then does quantize, play-on-pause, LEDs...
    mov.l   r0, @r1
    mov     #0, r0
    mov.l   tw_presswait, r1
    mov.l   r0, @r1
tw_jdone:
    lds.l   @r15+, pr               ; (press_pump fires it from the next dispatcher call)
    rts
    nop
tw_bank:
    mov.l   tw_bankvar, r1
    mov.l   @r1, r0
    xor     #1, r0
    rts
    mov.l   r0, @r1
tw_dc:                              ; DELETE-CALL pressed (the XDJ-1000MK2's FUN_094921aa)
    mov.l   tw_dcframes, r1
    mov.l   tw_ms600, r2
    mov.l   @r2, r0
    mov.l   r0, @r1                 ; the press time on the stock 1 ms counter 0..600 (0x0b31048c)
    mov.l   tw_delmode, r1          ; a mode on: the press leaves it at once (the button shows its pressed DELETE -CALL)
    mov.l   @r1, r0                 ; and this touch can start no other one (MK2 0x094922ac..0x094922d6)
    mov.l   tw_callmode, r2
    mov.l   @r2, r3
    or      r3, r0
    tst     r0, r0
    bt      tw_dcarm
    mov     #0, r0
    mov.l   r0, @r1
    mov.l   r0, @r2
    mov     #1, r0
    mov.l   tw_dcdis, r1
    mov.l   r0, @r1                 ; disarmed until this touch ends
tw_dcarm:
    rts
    nop
tw_empty:
    mov.l   tw_pressslot, r1
    mov     #-1, r0
    mov.b   r0, @r1
    sts.l   pr, @-r15
    mov     r3, r4
    bsr     rec_cue                 ; record the current position into this letter
    nop
    lds.l   @r15+, pr
    rts
    nop
tw_callpad:
    tst     r2, r2
    bf      tw_jump                 ; loaded: a normal press
    tst     r0, r0
    bt      tw_rts2                 ; nothing stored
    mov.l   tw_loaded, r1
    mov.l   @r1, r0
    mov     #1, r2
    shld    r3, r2
    or      r2, r0
    mov.l   r0, @r1                 ; loaded: the pad lights, the press jumps like any other
    bra     tw_jump
    nop
tw_delpad:
    tst     r2, r2
    bt      tw_rts2                 ; nothing (loaded) to delete
    sts.l   pr, @-r15
    mov     r3, r4
    bsr     del_cue
    nop
    lds.l   @r15+, pr
tw_rts2:
    rts
    nop
tw_held:
    cmp/eq  #0x35, r0
    bt      tw_heldc
    rts
    nop
tw_heldc:                           ; DELETE-CALL held: held 500 ms, armed, no mode (MK2 0x094922da..0x09492314) ->
    mov.l   tw_dcdis, r1            ; CALL mode while still held, when a stored cue is not on its pad (FUN_09484400);
    mov.l   @r1, r0                 ; the button then shows CALL pressed (595)
    tst     r0, r0
    bf      tw_hrts
    mov.l   tw_delmode, r1
    mov.l   @r1, r0
    mov.l   tw_callmode, r1
    mov.l   @r1, r2
    or      r2, r0
    tst     r0, r0
    bf      tw_hrts
    mov.l   tw_pstate, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      tw_hrts                 ; no track: nothing to call
    mov.l   tw_ms600, r1
    mov.l   @r1, r0
    mov.l   tw_dcframes, r1
    mov.l   @r1, r2
    sub     r2, r0                  ; elapsed = now - press (the counter wraps at 601)
    cmp/pz  r0
    bt      tw_hpos
    mov     #75, r2
    shll2   r2
    shll    r2
    add     #1, r2                  ; 601: the counter's period (0..600)
    add     r2, r0
tw_hpos:
    mov     #125, r2
    shll2   r2                      ; 500 ms held = long press (MK2: > 500 ms)
    cmp/ge  r2, r0
    bf      tw_hrts
    mov.l   tw_maskvar, r2
    mov.b   @r2, r0
    extu.b  r0, r0
    mov.l   tw_loaded, r2
    mov.l   @r2, r2
    mov     #-1, r3
    xor     r3, r2
    and     r2, r0                  ; present & ~loaded
    tst     r0, r0
    bt      tw_hrts                 ; nothing to call: the release enters DELETE mode (MK2)
    mov.l   tw_callmode, r1
    mov     #1, r0
    mov.l   r0, @r1
tw_hrts:
    rts
    nop
tw_release:
    mov.l   tw_region, r1
    mov.l   @r1, r0
    mov     #0x30, r2
    cmp/ge  r2, r0
    bf      tw_relstock
    mov     #0x36, r2
    cmp/ge  r2, r0
    bt      tw_relstock
    mov     r0, r2
    mov     #0x1e, r0
    mov.l   r0, @r1                 ; one of ours released: back to the idle region (stock leaves it alone)
    mov     r2, r0
    cmp/eq  #0x35, r0
    bt      tw_dcrel
tw_relstock:
    bra     tw_orig                 ; (too far for bf)
    nop
tw_dcrel:                           ; DELETE-CALL released (MK2 0x094921be..0x09492206): no mode on and armed (this touch
    mov.l   tw_dcdis, r1            ; left none) -> DELETE mode, unless no pad holds a cue (MK2 FUN_09484062: every
    mov.l   @r1, r0                 ; slot empty; here: no pad loaded, or no track); then armed again
    mov     #0, r2
    mov.l   r2, @r1                 ; armed
    tst     r0, r0
    bf      tw_orig                 ; this touch left a mode
    mov.l   tw_callmode, r1
    mov.l   @r1, r0
    mov.l   tw_delmode, r1
    mov.l   @r1, r2
    or      r2, r0
    tst     r0, r0
    bf      tw_orig                 ; CALL mode came on during this hold
    mov.l   tw_pstate, r2
    mov.l   @r2, r0
    tst     r0, r0
    bt      tw_orig                 ; no track
    mov.l   tw_loaded, r2
    mov.l   @r2, r0
    mov.l   tw_foreign, r2          ; a pad holding another track's cue (carry-over) holds a cue too: MK2
    mov.l   @r2, r2                 ; FUN_09484062 tests every slot's type 1
    or      r2, r0
    tst     r0, r0
    bt      tw_orig                 ; every pad empty
    mov     #1, r0
    bra     tw_orig
    mov.l   r0, @r1                 ; DELETE mode
tw_orig:
    mov.l   tw_origfn, r1
    jmp     @r1
    nop
    .align 4
tw_region:
    .long 0x0c0e75bc
tw_mode:
    .long 0x0ba371d4
tw_bankvar:
    .long VAR_BANK
tw_maskvar:
    .long VAR_MASK
tw_origfn:
    .long 0x08dd0128
tw_pressslot:
    .long VAR_PRESSSLOT
tw_presspend:
    .long VAR_PRESSPEND
tw_presswait:
    .long VAR_PRESSWAIT
tw_dcframes:
    .long VAR_DCFRAMES              ; the press time on the 1 ms counter, not frames
tw_dcdis:
    .long VAR_DCDIS
tw_ms600:
    .long 0x0b31048c
tw_delmode:
    .long VAR_DELMODE
tw_callmode:
    .long VAR_CALLMODE
tw_loaded:
    .long VAR_LOADED
tw_blink:
    .long VAR_BLINK
tw_pstate:
    .long PSTATE
tw_cohook:
    .long VAR_COHOOK
tw_foreign:
    .long VAR_FOREIGN
tw_ej:
    .long eng_jump
tw_xtab:                            ; [start, end) of x-116 per element
    .word 0, 80                     ; A    116..195 (under 1/2)
    .word 85, 165                   ; B    201..280 (under 1)
    .word 169, 249                  ; C    285..364 (under 2)
    .word 253, 333                  ; D    369..448 (under 4)
    .word 353, 421                  ; BANK body 469..536
    .word 426, 494                  ; DELETE-CALL body 542..609 (centred under 16)
tw_c232:
    .word 232
tw_c116:
    .word 116
tw_cend:
    .word 494
tw_dclong:
    .word DC_LONG                   ; (unused; kept so the pool layout stays)
    .align 4
tw_keybit:                          ; r0 = slot 0..2 -> raw key bit (A 0x56&0x40, B 0x56&0x80, C 0x57&1)
    mov.l   tk_keybuf, r1
    tst     r0, r0
    bt      tk_a
    cmp/eq  #1, r0
    bt      tk_b
    cmp/eq  #2, r0
    bf      tk_done
    mov     #0x57, r0
    mov.b   @(r0,r1), r2
    or      #1, r0                  ; (r0 is the index; set bit on r2 instead)
    mov     #0x57, r0
    mov     r2, r3
    mov     #1, r2
    or      r3, r2
    rts
    mov.b   r2, @(r0,r1)
tk_a:
    mov     #0x56, r0
    mov.b   @(r0,r1), r2
    mov     #0x40, r3
    or      r3, r2
    rts
    mov.b   r2, @(r0,r1)
tk_b:
    mov     #0x56, r0
    mov.b   @(r0,r1), r2
    mov     #-128, r3
    extu.b  r3, r3
    or      r3, r2
    rts
    mov.b   r2, @(r0,r1)
tk_done:
    rts
    nop
    .align 4
tk_keybuf:
    .long 0x0b6c7a28

; paint_bars: when chained behind the HOT CUE COLOR stage (COLOR_GET != 0) ask its get_colours
; (r12 = its state block ST; fills ST+0x10..0x2c with 0x80000000|R<<16|G<<8|B per hot cue A..H,
; 0 = none stored; the stored colour whatever the option says) and keep each letter's colour (RGB565) in COLTAB. The images are
; stored compressed: the lookup paints the bar (the MK2's, rows 3..8, cols 3..74) of a hot cue / hot loop pad
; (states 1, 3, 4, 5) in its letter's COLTAB colour when it unpacks one (0: the default it is built with, the MK2's cue
; green / loop orange), so a changed colour only empties the unpack buffer
; (LAST = -1: it may hold a pad in the old colour). Preserves r8-r12.
paint_bars:
    mov.l   pb_get, r1
    tst     r1, r1
    bt      pb_rts0
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    sts.l   pr, @-r15
    mov.l   pb_st, r12
    jsr     @r1                     ; get_colours (clobbers r0-r3, r5-r10)
    nop
    mov     r12, r9
    add     #0x10, r9               ; r9 = its colour words (ST+0x10..0x2c)
    mov.l   pb_cohook, r1           ; (hot cue carry-over) the 8 Hot Cue Preload builds: a pad holding another
    mov.l   @r1, r1                 ; track's cue shows that cue's colour (CO_COL: r0 = the 8 words to show)
    tst     r1, r1
    bt      pb_nohook
    mov     #3, r4                  ; CO_COL
    jsr     @r1
    mov     r9, r5
    mov     r0, r9
pb_nohook:
    mov     #0, r11                 ; no colour changed yet
    mov     #0, r8                  ; letter 0..7
pb_loop:
    mov     r8, r0
    shll2   r0
    mov.l   @(r0,r9), r1            ; colour word
    tst     r1, r1
    bt      pb_green
    mov     r1, r0
    shlr16  r0
    and     #0xf8, r0
    shll8   r0                      ; (R & 0xf8) << 8
    mov     r0, r3
    mov     r1, r0
    shlr8   r0
    and     #0xfc, r0
    shll2   r0
    shll    r0                      ; (G & 0xfc) << 3
    or      r0, r3
    mov     r1, r0
    and     #0xf8, r0
    shlr2   r0
    shlr    r0                      ; B >> 3
    or      r0, r3
    bra     pb_paint
    nop
pb_green:
    bra     pb_col
    mov     #0, r0                  ; COLTAB entry 0 = none stored (pads: the default they are built with; markers: their own)
pb_paint:
    mov     r3, r0
pb_col:
    mov.l   pb_coltab, r1
    mov     r8, r2
    shll    r2
    add     r2, r1
    mov.w   @r1, r2
    extu.w  r0, r0
    extu.w  r2, r2
    cmp/eq  r0, r2
    bt      pb_same
    mov.w   r0, @r1                 ; COLTAB[letter] = RGB565 (0 = stock)
    mov     #1, r11
pb_same:
    add     #1, r8
    mov     r8, r0
    cmp/eq  #8, r0
    bf      pb_loop
    tst     r11, r11
    bt      pb_kept
    mov.l   pb_last, r1             ; a colour changed: the unpack buffer may hold a pad in the old one
    mov     #-1, r0
    mov.l   r0, @r1
pb_kept:
    lds.l   @r15+, pr
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    mov.l   @r15+, r8
pb_rts0:
    rts
    nop
; @OV_BEGIN (build_hc4.py: left out with HC4_OVERVIEW=0)
cache_inv:                          ; r4 = addr, r5 = bytes: drop every cached line touching [r4, r4+r5), then synco.
    mov     r4, r0                  ; clobbers r0, r4, r5
    and     #31, r0
    add     r0, r5
    add     #31, r5
    shlr2   r5
    shlr2   r5
    shlr    r5                      ; lines
    mov     #-32, r0
    and     r0, r4
ci_loop:
    .word   0x0493                  ; ocbi @r4
    add     #32, r4
    dt      r5
    bf      ci_loop
    .word   0x00ab                  ; synco: the uncached stores must have reached RAM before the 2DG engine reads
    rts
    nop
; @OV_END
    .align 4
pb_get:
    .long COLOR_GET
pb_st:
    .long COLOR_ST
pb_coltab:
    .long COLTAB
pb_last:
    .long HZ_LAST
pb_cohook:
    .long VAR_COHOOK
    .align 4

; @OV_BEGIN
; ---------------------------------------------------------------------------
; ov_wrapper: replaces the first 12 bytes of the overview drawer FUN_08dbab58.
; 1. strip the stock hot cue bits (0x20/0x40/0x80 bottom, 0x100/0x200/0x400 top) from the
;    101 entries of the marker table 0x0ba6ca8c (they would show A/B/C for whatever cues
;    sit in the 3 DSP slots), 2. run the stock drawer (trampoline = its displaced pushes),
; 3. draw our own markers for hot cues A..H: triangle + letter below and above the bar,
;    exactly where stock puts them, in the cue colour (COLTAB) or the stock green.
; ---------------------------------------------------------------------------
ov_wrapper:
    sts.l   pr, @-r15
    mov.l   r8, @-r15
    mov.l   ov_tab, r1
    mov.w   ov_keep, r3             ; 0xf81f: everything but the hot cue bits
    mov     #101, r2
ov_strip:
    mov.w   @r1, r0
    and     r3, r0
    mov.w   r0, @r1
    add     #16, r1
    dt      r2
    bf      ov_strip
    mov.l   @r15+, r8
    bsr     ov_tramp
    nop
    bsr     ov_markers
    nop
    lds.l   @r15+, pr
    rts
    nop
ov_tramp:                           ; the 6 displaced pushes, then the rest of the stock drawer
    mov.l   r8, @-r15               ; (its own sts.l pr saves our return address)
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   ov_resume, r1
    jmp     @r1
    nop
ov_markers:
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    mov.l   ov_bitmap, r1
    mov.l   @r1, r14                ; r14 = overview bitmap
    tst     r14, r14
    bt      ov_done1
    mov.l   ov_lenp, r1
    mov.l   @r1, r13                ; r13 = track length (half-frames)
    tst     r13, r13
    bt      ov_done1
    mov.l   ov_n, r1
    mov     #0, r0
    mov.l   r0, @r1                 ; n = 0
    mov.l   ov_maskvar, r1
    mov.b   @r1, r11
    extu.b  r11, r11                ; r11 = present mask
    mov     #0, r8                  ; r8 = letter 0..7
    ; ---- phase 1: marker x of every present letter (OVX), letters sorted by x (ORD)
ov_loop:
    mov     r11, r0
    mov     #0, r1
    sub     r8, r1
    shld    r1, r0
    and     #1, r0
    tst     r0, r0
    bt      ov_next
    ; x = hf * 500 / len = the stock flag builder FUN_08db5e6a (0x08db617e: mov #125; shll2; mul.l hf; udiv by the length
    ; 0x0ba6d0dc) and the MK2's (0x095210ba), at most 500 (unsigned compare); hf = floor(3 * ms / 20) = the stock cue
    ; service's FUN_08cfb754 (ms / (20/3) in double, truncated; MK2 FUN_0944608c) that fills the deck list's half-frames.
    ; hf = (3 * ms) * 0xcccccccd >> 36, exact while 3 * ms < 2^32 (397 h)
    mov     r8, r0
    shll2   r0
    mov.l   ov_mstab, r1
    add     r0, r1
    mov.l   @r1, r2                 ; ms
    mov     r2, r0
    add     r2, r0
    add     r2, r0                  ; 3 * ms
    mov.l   ov_cd, r3               ; 0xcccccccd = ceil(2^36 / 20)
    dmulu.l r0, r3
    sts     mach, r0
    shlr2   r0
    shlr2   r0                      ; hf = 3 * ms / 20 (mach >> 4)
    mov     #125, r3
    shll2   r3                      ; 500, as stock: the multiply comes before the divide
    mul.l   r0, r3
    sts     macl, r1                ; r1 = hf * 500 (dividend)
    mov     r13, r0                 ; r0 = len (divisor)
    mov.l   ov_udiv, r3
    jsr     @r3                     ; r0 = r1 / r0 (unsigned)
    nop
    mov.w   ov_500, r1
    cmp/hi  r1, r0                  ; T = x > 500 (unsigned: a quotient >= 2^31 is clamped too)
    bf      ov_xok
    mov     r1, r0
ov_xok:
    mov     r0, r12                 ; r12 = x
    mov.l   ov_ovx, r1
    mov     r8, r0
    shll2   r0
    mov.l   r12, @(r0,r1)           ; OVX[letter] = x
    mov.l   ov_n, r1
    mov.l   @r1, r3                 ; j = n
ov_ins:                             ; insertion sort: shift the letters right of x up by one
    tst     r3, r3
    bt      ov_insput
    mov.l   ov_ord, r1
    mov     r3, r0
    add     #-1, r0
    mov.b   @(r0,r1), r5            ; r5 = ORD[j-1]
    mov     r5, r0
    shll2   r0
    mov.l   ov_ovx, r1
    mov.l   @(r0,r1), r2            ; OVX[ORD[j-1]]
    cmp/gt  r12, r2                 ; T if it lies right of x
    bf      ov_insput
    mov.l   ov_ord, r1
    mov     r3, r0
    mov.b   r5, @(r0,r1)            ; ORD[j] = ORD[j-1]
    add     #-1, r3
    bra     ov_ins
    nop
ov_insput:
    mov.l   ov_ord, r1
    mov     r3, r0
    mov     r8, r2
    mov.b   r2, @(r0,r1)            ; ORD[j] = letter
    mov.l   ov_n, r1
    mov.l   @r1, r0
    add     #1, r0
    mov.l   r0, @r1                 ; n++
ov_next:
    add     #1, r8
    mov     r8, r0
    cmp/eq  #8, r0
    bt      ov_phase2
    bra     ov_loop
    nop
    .align 4                        ; near pool: mov.w literals reach only 510 bytes
ov_cd:
    .long 0xcccccccd
ov_500:
    .word 500
ov_keep:
    .word 0xf81f
ov_done1:                           ; bt reaches only 256 bytes
    bra     ov_done
    nop
    ; ---- phase 2: letter x (LX). Stock rule: lx = x + 7, letters at least 9 px apart (pushed right in x
    ; order); when the rightmost letter would pass 0x1ed the trailing chain of touching letters is stacked
    ; to the LEFT of its last marker instead (x - 13, x - 22, ...), growing the chain while it collides.
ov_phase2:
    mov.l   ov_n, r1
    mov.l   @r1, r7                 ; r7 = n
    tst     r7, r7
    bt      ov_done1
    mov     #-100, r6               ; r6 = previous lx
    mov     #0, r5                  ; r5 = k
ov_p2a:
    mov.l   ov_ord, r1
    mov     r5, r0
    mov.b   @(r0,r1), r2            ; letter
    mov     r2, r0
    shll2   r0
    mov.l   ov_ovx, r1
    mov.l   @(r0,r1), r3
    add     #7, r3                  ; lx = x + 7
    mov     r6, r2
    add     #9, r2
    cmp/gt  r3, r2                  ; T if prev + 9 > lx
    bf      ov_p2b
    mov     r2, r3
ov_p2b:
    mov.l   ov_lx, r1
    mov.l   r3, @(r0,r1)            ; LX[letter] = lx
    mov     r3, r6
    add     #1, r5
    cmp/eq  r5, r7
    bf      ov_p2a
    ; right edge?
    mov     r7, r0
    add     #-1, r0
    mov.l   ov_ord, r1
    mov.b   @(r0,r1), r2            ; last letter
    mov     r2, r0
    shll2   r0
    mov.l   ov_lx, r1
    mov.l   @(r0,r1), r3
    mov.w   ov_1ed, r1
    cmp/gt  r1, r3                  ; T if lx(last) > 0x1ed
    bf      ov_phase3
    mov     r7, r5
    add     #-1, r5                 ; r5 = c (first letter of the chain)
ov_p2c:                             ; extend the chain backwards while the letters touch (gap <= 9)
    tst     r5, r5
    bt      ov_p2place
    bsr     ov_pair                 ; r3 = LX[ORD[c-1]] + 9, r2 = LX[ORD[c]]
    nop
    cmp/gt  r3, r2                  ; T if LX[c] > LX[c-1] + 9: chain broken
    bt      ov_p2place
    add     #-1, r5
    bra     ov_p2c
    nop
ov_p2place:                         ; LX[ORD[k]] = x(last) - 13 - 9 * (n-1-k) for k = n-1 .. c
    mov     r7, r0
    add     #-1, r0
    mov.l   ov_ord, r1
    mov.b   @(r0,r1), r2
    mov     r2, r0
    shll2   r0
    mov.l   ov_ovx, r1
    mov.l   @(r0,r1), r6
    add     #-13, r6                ; r6 = running lx
    mov     r7, r4
    add     #-1, r4                 ; r4 = k
ov_p2pl:
    mov     r4, r0
    mov.l   ov_ord, r1
    mov.b   @(r0,r1), r2
    mov     r2, r0
    shll2   r0
    mov.l   ov_lx, r1
    mov.l   r6, @(r0,r1)
    add     #-9, r6
    cmp/eq  r4, r5
    bt      ov_p2chk
    add     #-1, r4
    bra     ov_p2pl
    nop
ov_p2chk:                           ; the stacked chain collides with the letter before it? then it joins the chain
    tst     r5, r5
    bt      ov_phase3
    bsr     ov_pair
    nop
    cmp/gt  r2, r3                  ; T if LX[c-1] + 9 > LX[c]
    bf      ov_phase3
    add     #-1, r5
    bra     ov_p2place
    nop
    .align 4
ov_1ed:                             ; pool for phase 2 (forward reach only)
    .word 0x1ed
    .align 4
ov_pair:                            ; r5 = c (> 0): r3 = LX[ORD[c-1]] + 9, r2 = LX[ORD[c]]; clobbers r0, r1
    mov     r5, r0
    add     #-1, r0
    mov.l   ov_ord, r1
    mov.b   @(r0,r1), r2
    mov     r2, r0
    shll2   r0
    mov.l   ov_lx, r1
    mov.l   @(r0,r1), r3
    add     #9, r3
    mov     r5, r0
    mov.l   ov_ord, r1
    mov.b   @(r0,r1), r2
    mov     r2, r0
    shll2   r0
    mov.l   ov_lx, r1
    rts
    mov.l   @(r0,r1), r2
    ; ---- phase 3: recolour + draw, in x order
ov_phase3:
    mov     #0, r8                  ; r8 = k
ov_loop3:
    mov.l   ov_n, r1
    mov.l   @r1, r0
    cmp/ge  r0, r8                  ; T if k >= n
    bt      ov_phase4
    mov.l   ov_ord, r1
    mov     r8, r0
    mov.b   @(r0,r1), r11           ; r11 = letter
    mov     r11, r0
    shll2   r0
    mov.l   ov_ovx, r1
    mov.l   @(r0,r1), r12           ; r12 = x
    mov.l   ov_lx, r1
    mov.l   @(r0,r1), r10
    add     #8, r10                 ; r10 = letter x (stock draws at lx + 8)
    ; colour: COLTAB[letter] or the stock green; recolour the 3 marker images
    mov.l   ov_coltab, r1
    mov     r11, r0
    shll    r0
    mov.w   @(r0,r1), r0
    extu.w  r0, r3
    tst     r3, r3
    bf      ov_havecol
    mov.w   ov_green, r3
ov_havecol:
    mov.l   ov_mktab, r9
    mov     r11, r0
    mov     #20, r1                 ; entry = 3 x u32 + 4 x u16 = 20 bytes
    mul.l   r1, r0
    sts     macl, r0
    add     r0, r9                  ; r9 = &MKTAB[letter] {let pix, trib pix, trit pix, let id, trib id, trit id, pad}
    mov.l   @r9, r4
    mov     #72, r5                 ; 8x9 letter
    bsr     ov_recolour
    nop
    mov.l   @(4,r9), r4
    mov     #80, r5                 ; 16x5 triangles
    bsr     ov_recolour
    nop
    mov.l   @(8,r9), r4
    mov     #80, r5
    bsr     ov_recolour
    nop
    bsr     fpclr
    nop
    mov     r14, r4                 ; bottom triangle at (x+4, 4)
    mov     r12, r5
    add     #4, r5
    mov     #4, r6
    bsr     ov_draw                 ; MKTAB +14 = bottom triangle id
    mov     #14, r0
    mov     r14, r4                 ; bottom letter at (lx, 0)
    mov     r10, r5
    mov     #0, r6
    bsr     ov_draw
    mov     #12, r0
    mov     r14, r4                 ; top triangle at (x+4, 0x33)
    mov     r12, r5
    add     #4, r5
    mov     #0x33, r6
    bsr     ov_draw
    mov     #16, r0
    mov     r14, r4                 ; top letter at (lx, 0x33)
    mov     r10, r5
    mov     #0x33, r6
    bsr     ov_draw
    mov     #12, r0
    add     #1, r8
    bra     ov_loop3
    nop
    ; ---- phase 4: stock draws the cue point markers (table flags 2 / 4) in a last pass AFTER the hot cue
    ; letters (white over green). Ours came after that pass, so redo it on top.
ov_phase4:
    bsr     fpclr
    nop
    mov.l   ov_tab, r8
    mov     #101, r9
ov_p4:
    mov.w   @r8, r0
    tst     #2, r0
    bt      ov_p4b
    mov     r14, r4
    mov.l   @(4,r8), r5             ; cue point: image 489 at (x, 0)
    mov     #0, r6
    mov.w   ov_489, r7              ; (never PC-relative in a delay slot)
    mov.l   ov_helper, r1
    jsr     @r1
    nop
ov_p4b:
    mov.w   @r8, r0
    tst     #4, r0
    bt      ov_p4c
    mov     r14, r4
    mov.l   @(4,r8), r5             ; image 468 at (x+4, 0x33)
    add     #4, r5
    mov     #0x33, r6
    mov.w   ov_468, r7
    mov.l   ov_helper, r1
    jsr     @r1
    nop
ov_p4c:
    add     #16, r8
    dt      r9
    bf      ov_p4
ov_done:
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    mov.l   @r15+, r8
    rts
    nop
ov_draw:                            ; r4 bitmap, r5 x, r6 y, r0 = MKTAB offset of the image id (u16); helper(bitmap,x,y,img)
    mov.w   @(r0,r9), r7
    extu.w  r7, r7
    mov.l   ov_helper, r1
    jmp     @r1                     ; tail call: returns to our caller
    nop
ov_recolour:                        ; r4 = pixels, r5 = count, r3 = colour: every non-key pixel := colour.
    sts.l   pr, @-r15               ; writes through P2, then drops the cached lines. Clobbers r0-r2, r4-r7.
    mov     r4, r6                  ; P0 base
    mov     r5, r7
    shll    r7                      ; bytes
    mov.l   ov_p2, r2
    or      r2, r4
    mov.w   ov_key, r1
    extu.w  r1, r1                  ; mov.w sign-extends: 0xf81f -> 0xfffff81f otherwise
ov_rc:
    mov.w   @r4, r0
    extu.w  r0, r0
    cmp/eq  r1, r0
    bt      ov_rcskip
    mov.w   r3, @r4
ov_rcskip:
    add     #2, r4
    dt      r5
    bf      ov_rc
    mov     r6, r4
    bsr     cache_inv
    mov     r7, r5
    lds.l   @r15+, pr
    rts
    nop
    .align 4
ov_tab:
    .long 0x0ba6ca8c
ov_resume:
    .long OV_RESUME
ov_bitmap:
    .long 0x0e735638
ov_lenp:
    .long 0x0ba6d0dc
ov_maskvar:
    .long VAR_MASK
ov_mstab:
    .long MSTAB
ov_udiv:
    .long 0x08e1c09c
ov_coltab:
    .long COLTAB
ov_mktab:
    .long MKTAB
ov_helper:
    .long 0x08db5c84
ov_p2:
    .long 0xa0000000
ov_n:
    .long OVSCR
ov_ovx:
    .long OVSCR + 4
ov_lx:
    .long OVSCR + 36
ov_ord:
    .long OVSCR + 68
ov_green:
    .word 0x0700
ov_489:
    .word 489
ov_468:
    .word 468
ov_key:
    .word 0xf81f
    .align 4

; @OV_END
; ---------------------------------------------------------------------------
; RECORD / DELETE (XDJ-1000MK2 workflow on the stock 700 machinery).
; Record (empty pad press): FUN_08d2f402(hot = DSP slot + 1) = the stock REC-mode pad press
; request (cmd 0x12): the engine side captures the (quantized) position, the deck registers the
; cue in that DSP slot (deck list + 0x16/0x17) and the hot-cue record task writes it to the
; USB (.EXT PCO2) with cmd 0x404. rec_send sits on that task's send (literal 0x08d90ef0) and
; rewrites the entry's hot number 1..3 -> letter+1 (4..8 for E..H) so the FILE gets the real
; letter; the deck-side 3-slot bookkeeping only ever sees slots 1..3.
; Delete (pad press in DELETE mode): post deck cmd 0x7d7 with the cue entry {slot<<16|4, ms,
; 0, hf} like the stock poster FUN_08d3173e / the MK2's FUN_0947cb4a; the deck processor drops
; its slot record and forwards cmd 0x407 to the DB task; del_send (literal 0x08d81adc) rewrites
; the hot number to the letter there. The deck forwards only when it still holds a record of
; that slot (FUN_08d93fc6, slots 1..3): del_chk (literal 0x08d817e8) answers "held" for our
; deletes, and a letter in no DSP slot is posted as hot 4, which touches no deck record.
; ---------------------------------------------------------------------------
lru_victim:                         ; r0 = DSP slot (0..2) with the smallest age stamp; clobbers r1-r3
    mov.l   lv_slotuse, r1
    mov.l   @r1, r2
    mov     #0, r0
    mov.l   @(4,r1), r3
    cmp/hs  r2, r3                  ; age1 >= age0 ?
    bt      lv_chk2
    mov     r3, r2
    mov     #1, r0
lv_chk2:
    mov.l   @(8,r1), r3
    cmp/hs  r2, r3
    bt      lv_done
    mov     #2, r0
lv_done:
    rts
    nop
lru_assign:                         ; r4 = slot, r5 = cue: SLOTCUE[slot] = cue, SLOTUSE[slot] = ++SLOTCTR; clobbers r0-r2
    mov.l   lv_slotcue, r1
    mov     r4, r0
    mov.b   r5, @(r0,r1)
    mov.l   lv_slotctr, r1
    mov.l   @r1, r0
    add     #1, r0
    mov.l   r0, @r1
    mov.l   lv_slotuse, r1
    mov     r4, r2
    shll2   r2
    add     r2, r1
    rts
    mov.l   r0, @r1
rec_cue:                            ; r4 = letter 0..7 (empty pad): record the current position into it
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    sts.l   pr, @-r15
    mov     r4, r8
    mov.l   rc_p8, r1               ; P8 (the 8 Hot Cue Preload builds): every letter has its own deck slot
    mov.l   @r1, r0                 ; and the deck processor 8 hot cue entries - record straight into slot letter + 1
    tst     r0, r0
    bf/s    rc_slot
    mov     r8, r9
    bsr     lru_victim
    nop
    mov     r0, r9                  ; r9 = DSP slot
    mov     r9, r4
    mov     r8, r5
    bsr     lru_assign              ; the slot now belongs to this letter
    nop
rc_slot:
    mov.l   rc_reclet, r1
    mov     r8, r0
    add     #1, r0
    mov.l   r0, @r1                 ; rec_send: entry hot -> letter + 1
    mov.l   rc_recpend, r1
    mov     r9, r0
    add     #1, r0
    mov.l   r0, @r1                 ; rec_pump fires FUN_08d39940(hot = slot + 1) once the engine is idle
    mov.l   rc_recwait, r1
    mov     #0, r0
    mov.l   r0, @r1
    lds.l   @r15+, pr
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8
del_cue:                            ; r4 = letter 0..7 (stored): delete it (DELETE mode pad press)
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    sts.l   pr, @-r15
    mov     r4, r8
    mov.l   dc_ccache, r1           ; as on the MK2 (hot cue engine, 8 slots, colour):
    tst     r1, r1                  ; a deleted cue's colour goes with it - the slot's remembered colour (COLCACHE) and
    bt      dc_nocol                ; pending one (COLPEND = COLCACHE + 44) = none (nothing without the HOT CUE COLOR stage)
    mov     r8, r0
    shll2   r0
    mov     #0, r2
    mov.l   r2, @(r0,r1)
    add     #44, r1
    mov.l   r2, @(r0,r1)
dc_nocol:
    mov.l   dc_p8, r1               ; P8: the deck processor keeps all 8 hot cues - delete hot letter + 1 itself
    mov.l   @r1, r0
    tst     r0, r0
    bt      dc_slots
    bra     dc_p8post
    mov     r8, r9
dc_slots:
    mov.l   dc_slotcue, r1
    mov     #0, r9
dc_find:                            ; DSP slot holding the letter?
    mov     r9, r0
    mov.b   @(r0,r1), r2
    extu.b  r2, r2
    cmp/eq  r2, r8
    bt      dc_found
    add     #1, r9
    mov     r9, r0
    cmp/eq  #3, r0
    bf      dc_find
    bra     dc_post                 ; in no DSP slot: hot 4, past the deck's 3 slot records (a slot
    mov     #3, r9                  ; number would drop the record of whatever cue sits there)
dc_found:
    mov     r9, r0
    mov     #-1, r2
    mov.b   r2, @(r0,r1)            ; SLOTCUE[slot] = none
dc_post:
    mov.l   dc_dellet, r1
    mov     r8, r0
    add     #1, r0
    mov.l   r0, @r1                 ; del_send: entry hot -> letter + 1
dc_p8post:
    mov.l   dc_buf, r4
    mov     #0, r5
    mov     #84, r6
    shll    r6                      ; 0xa8
    mov.l   dc_memset, r1
    jsr     @r1                     ; memset(DELBUF, 0, 0xa8)
    nop
    mov.l   dc_buf, r4
    mov.l   dc_7d7, r0              ; (mov.l: the pool is past mov.w's reach)
    mov.l   r0, @(8,r4)             ; deck cmd 0x7d7 = delete cue
    mov.l   dc_cueglob, r1
    mov.l   @r1, r0
    mov.l   r0, @(36,r4)            ; +0x24/+0x28: track key
    mov.l   @(4,r1), r0
    mov.l   r0, @(40,r4)
    mov     r4, r10
    add     #0x70, r10              ; r10 = cue entry
    mov     r9, r0
    add     #1, r0
    shll16  r0
    or      #4, r0
    mov.l   r0, @r10                ; slot<<16 | type 4 (as a recorded hot cue)
    mov.l   dc_mstab, r1
    mov     r8, r0
    shll2   r0
    mov.l   @(r0,r1), r2            ; ms
    mov.l   r2, @(4,r10)
    mov     r2, r0                  ; half-frames = floor(3 * ms / 20), as the stock cue service (FUN_08cfb754) filled
    add     r2, r0                  ; the entry this deletes
    add     r2, r0                  ; 3 * ms
    mov.l   dc_cd, r3               ; 0xcccccccd
    dmulu.l r0, r3
    sts     mach, r0
    shlr2   r0
    shlr2   r0                      ; (3 * ms * 0xcccccccd) >> 36
    mov.l   r0, @(12,r10)           ; half-frames
    ; the model drops the cue at once (pad empties, marker goes)
    mov.l   dc_mstab, r1
    mov     r8, r0
    shll2   r0
    mov     #0, r2
    mov.l   r2, @(r0,r1)
    mov.l   dc_maskvar, r1
    mov.b   @r1, r0
    mov     #1, r2
    shld    r8, r2
    mov     #-1, r3
    xor     r3, r2
    and     r2, r0
    mov.b   r0, @r1
    mov.l   dc_loaded, r1
    mov.l   @r1, r0
    and     r2, r0
    mov.l   r0, @r1
    ; its loop bit goes too, and a D..H record in LINKEXT is marked empty (+0 = -1, as lk_deck's)
    mov.l   dc_loop, r1
    mov.b   @r1, r0
    and     r2, r0
    mov.b   r0, @r1
    mov     r8, r0
    add     #-3, r0
    cmp/pz  r0
    bf      dc_nolx
    mov     r0, r3
    shll2   r3
    shll    r3                      ; * 8
    shll2   r0
    shll2   r0
    shll2   r0                      ; * 64
    sub     r3, r0                  ; * 56
    mov.l   dc_linkext, r1
    add     r0, r1
    mov     #-1, r0
    mov.l   r0, @r1
dc_nolx:
    bsr     fpclr
    nop
    mov.l   dc_buf, r4
    mov.l   dc_poster, r1
    jsr     @r1                     ; FUN_08d31618(buf): alloc + copy + send to the deck task
    nop
    lds.l   @r15+, pr
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8
rec_pump:                           ; per frame: the stock REC-mode pad handler FUN_08d39940(hot) drops the
    mov.l   rp_pend, r1             ; request while the engine-busy byte is 0xff, so wait for it (<= 180 frames)
    mov.l   @r1, r0
    tst     r0, r0
    bt      rp_rts
    mov.l   rp_busy, r1
    mov.b   @r1, r0
    cmp/eq  #-1, r0
    bf      rp_fire
    mov.l   rp_wait, r1
    mov.l   @r1, r0
    add     #1, r0
    mov.l   r0, @r1
    mov.l   rp_maxwait, r2
    cmp/ge  r2, r0
    bf      rp_rts
    mov.l   rp_reclet, r1           ; give up: no record, nothing to rewrite
    mov     #0, r0
    mov.l   r0, @r1
    bra     rp_clear
    nop
rp_fire:
    mov.l   r4, @-r15               ; (touch_wrapper's arguments live in r4-r7)
    mov.l   r5, @-r15
    mov.l   r6, @-r15
    mov.l   r7, @-r15
    sts.l   pr, @-r15
    mov.l   rp_pend, r1
    mov.l   @r1, r4                 ; hot
    bsr     fpclr
    nop
    mov.l   rp_fn, r1
    jsr     @r1                     ; FUN_08d39940(hot): sets the current hot index and posts the
    nop                             ; record request (cmd 0x12 paused / 0x13 playing)
    ; the stock-DSP builds book the record to VAR_RECLET; FUN_08d39940 returns early in
    ; several deck states (busy, FUN_08d39182() != 1, the track checks) - it entered REC only if it set the slot's pad
    ; state to 5 (a cue) or 6 (a loop) in 0x0b6c3c64. Refused: nothing may stay parked for the next record of any kind.
    ; (P8 builds: rec_send takes the letter from the record itself, RECLET is not used there)
    mov.l   rp_p8, r1
    mov.l   @r1, r0
    tst     r0, r0
    bf      rp_pop
    mov.l   rp_pend, r1
    mov.l   @r1, r0                 ; hot = slot + 1 (1..3)
    shll2   r0
    mov.l   rp_padst, r1
    mov.l   @(r0,r1), r0
    cmp/eq  #5, r0
    bt      rp_pop
    cmp/eq  #6, r0
    bt      rp_pop
    mov.l   rp_reclet, r1
    mov     #0, r0
    mov.l   r0, @r1                 ; refused: no record, nothing to rewrite
rp_pop:
    lds.l   @r15+, pr
    mov.l   @r15+, r7
    mov.l   @r15+, r6
    mov.l   @r15+, r5
    mov.l   @r15+, r4
rp_clear:
    mov.l   rp_pend, r1
    mov     #0, r0
    mov.l   r0, @r1
rp_rts:
    rts
    nop
rec_send:                           ; replaces the hot-cue record task's send thunk literal (r4 mbx, r5 msg); every record
    mov     r5, r3                  ; that task sends passes here (0x404 / 0x405: memory and hot cues, ours or not)
    add     #0x70, r3               ; r3 = cue entry
    mov.l   rs_reclet, r1
    mov.l   @r1, r2                 ; r2 = letter + 1 parked by rec_cue (0 = none)
    mov     #0, r0
    mov.l   r0, @r1                 ; one-shot
    mov.l   rs_p8, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      rs_stock
    ; P8: the deck recorded into the letter's own slot, so the entry's own hot number IS letter
    ; + 1 - taken from the record, as the XDJ-1000MK2's record message carries its slot, never from the parked letter
    ; (the parked letter would book two quick RECs' first record to the second pad, and a refused REC's next record of any kind)
    mov.l   @r3, r2
    bra     rs_chk
    shlr16  r2                      ; r2 = hot (0 = a memory cue)
rs_stock:
    tst     r2, r2
    bt      rs_go                   ; stock-DSP builds: no REC of ours parked, not ours
    mov.l   @r3, r0
    extu.w  r0, r0
    mov     r2, r1
    shll16  r1
    or      r1, r0
    mov.l   r0, @r3                 ; hot = letter + 1
rs_chk:
    add     #-1, r2                 ; r2 = letter
    mov     #8, r1
    cmp/hs  r1, r2
    bt      rs_go                   ; hot 0 (a memory cue) or > 8: no model update
    mov.l   r6, @-r15
    mov.l   r7, @-r15
    ; (hot cue carry-over) the 8 Hot Cue Preload builds: CO_REC notes the pad's track (the deck slot's, stamped
    ; at the REC request) and answers 0 when it is not the model's track any more (an engine switch to a carried pad's
    ; track landed meanwhile): then the pad holds another track's cue and the model stays as it is
    mov.l   rs_cohook, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      rs_own
    sts.l   pr, @-r15
    mov.l   r2, @-r15
    mov.l   r3, @-r15
    mov.l   r4, @-r15
    mov.l   r5, @-r15
    mov     r2, r5                  ; the letter
    mov     r3, r6                  ; its record
    jsr     @r1
    mov     #5, r4                  ; CO_REC
    mov.l   @r15+, r5
    mov.l   @r15+, r4
    mov.l   @r15+, r3
    mov.l   @r15+, r2
    lds.l   @r15+, pr
    tst     r0, r0
    bt      rs_pop
rs_own:
    ; The letter's remembered colour (COLCACHE) goes with the cue it overwrites (a REC on a stored
    ; pad not called yet, HOT CUE AUTO LOAD off), as del_cue's: the new record's colour is its pending one (the HOT CUE
    ; COLOR stage's rc_hook, next: COLPEND), and with none (a hot loop, or HOT CUE COLOR OFF) the pad and markers show the
    ; MK2's orange / green until the cue list comes back with the record - not the overwritten cue's colour
    mov.l   dc_ccache, r1
    tst     r1, r1
    bt      rs_nocol                ; no HOT CUE COLOR stage
    mov     r2, r0
    shll2   r0
    mov     #0, r7
    mov.l   r7, @(r0,r1)
rs_nocol:
    mov     #1, r6
    shld    r2, r6                  ; r6 = the letter's bit
    mov.l   @(4,r3), r0             ; recorded position (ms)
    mov.l   rs_mstab, r1
    mov     r2, r7
    shll2   r7
    add     r7, r1
    mov.l   r0, @r1                 ; MSTAB[letter] = ms
    mov.l   rs_maskvar, r1
    mov.b   @r1, r0
    or      r6, r0
    mov.b   r0, @r1                 ; present
    mov.l   rs_loaded, r1
    mov.l   @r1, r0
    or      r6, r0
    mov.l   r0, @r1                 ; and loaded
    ; The letter's loop bit = the record's (+0 bit 0: a REC while a loop plays records a hot
    ; loop, the deck's pad state 6); hot 4..8 keep the whole record in LINKEXT, the D..H store o8_dlfill / o8_recfill
    ; copy (+0x00..+0x2f: loop bit, loop end, the exact half-frames; +0x30..+0x37 = the comment, never shared: 0), the
    ; head word last (a reader that checks the head and ms against the model never takes a half-written record)
    mov.l   rs_loop, r1
    mov.b   @r1, r0
    mov     #-1, r7
    xor     r6, r7
    and     r7, r0
    mov.l   @r3, r7
    shlr    r7                      ; T = the loop bit
    bf      rs_nolp
    or      r6, r0
rs_nolp:
    mov.b   r0, @r1
    mov     r2, r0
    add     #-3, r0
    cmp/pz  r0
    bf      rs_gate                 ; A..C: the stock slots hold their records
    mov     r0, r7
    shll2   r7
    shll    r7                      ; * 8
    shll2   r0
    shll2   r0
    shll2   r0                      ; * 64
    sub     r7, r0                  ; * 56
    mov.l   rs_linkext, r1
    add     r0, r1                  ; r1 = LINKEXT[letter - 3]
    mov     #11, r6
    mov     r3, r7
    add     #4, r7
    add     #4, r1
rs_cp:                              ; +0x04..+0x2f
    mov.l   @r7+, r0
    mov.l   r0, @r1
    dt      r6
    bf/s    rs_cp
    add     #4, r1
    mov     #0, r0
    mov.l   r0, @r1                 ; +0x30
    mov.l   r0, @(4,r1)             ; +0x34
    add     #-48, r1
    mov.l   @r3, r0
    mov.l   r0, @r1                 ; +0x00, last
rs_gate:                            ; the stock-DSP builds register D..H as plain cues (eng_jump): no D..H loop bits there
    mov.l   rs_p8, r1
    mov.l   @r1, r0
    tst     r0, r0
    bf      rs_pop
    mov.l   rs_loop, r1
    mov.b   @r1, r0
    and     #7, r0
    mov.b   r0, @r1
rs_pop:
    mov.l   @r15+, r7
    mov.l   @r15+, r6
rs_go:
    mov.l   rs_next, r1             ; what the literal held before: the stock send thunk, or the HOT CUE COLOR stage's
    jmp     @r1                     ; record hook (rc_hook: the MK2 colour / byte 0x1d), which goes on to the thunk
    nop
del_send:                           ; replaces the deck processor's DB send thunk literal (0x7d7 path)
    mov.l   ds_dellet, r1
    mov.l   @r1, r2
    tst     r2, r2
    bt      ds_go
    mov     #0, r0
    mov.l   r0, @r1
    mov     r5, r3
    add     #0x70, r3
    mov.l   @r3, r0
    extu.w  r0, r0
    shll16  r2
    or      r2, r0
    mov.l   r0, @r3                 ; hot = letter + 1
ds_go:
    mov.l   rs_thunk, r1
    jmp     @r1
    nop
del_chk:                            ; replaces the deck processor's literal to FUN_08d93fc6 (0x7d7 path):
    sts.l   pr, @-r15               ; r4 deck, r5 cue entry, r6 = 1: drops the deck's record of the
    mov.l   dk_fn, r0               ; entry's slot, r0 = 1 if it held one (else no DB delete)
    jsr     @r0
    nop
    lds.l   @r15+, pr
    mov.l   dk_dellet, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      dk_rts
    mov     #1, r0                  ; our delete: the cue is in the file whatever the deck's 3 slots hold
dk_rts:
    rts
    nop
    .align 4
dk_fn:
    .long DELCHK_FN
dk_dellet:
    .long VAR_DELLET
lv_slotuse:
    .long SLOTUSE
lv_slotcue:
    .long SLOTCUE
lv_slotctr:
    .long SLOTCTR
rc_p8:
    .long VAR_P8
rc_reclet:
    .long VAR_RECLET
rc_recpend:
    .long VAR_RECPEND
rc_recwait:
    .long VAR_RECWAIT
rp_pend:
    .long VAR_RECPEND
rp_wait:
    .long VAR_RECWAIT
rp_busy:
    .long 0x0b310424
rp_reclet:
    .long VAR_RECLET
rp_fn:
    .long 0x08d39940
rp_p8:
    .long VAR_P8
rp_padst:
    .long 0x0b6c3c64                ; the deck's pad state per slot (0 = the CUE point, 1..3 = A..C): 5 / 6 = in REC
dc_loop:
    .long VAR_LOOPMASK
dc_linkext:
    .long LINKEXT
rs_loop:
    .long VAR_LOOPMASK
rs_linkext:
    .long LINKEXT
dc_p8:
    .long VAR_P8
dc_slotcue:
    .long SLOTCUE
dc_dellet:
    .long VAR_DELLET
dc_buf:
    .long DELBUF
dc_memset:
    .long 0x08e1d954
dc_cueglob:
    .long 0x0b6c41e4
dc_mstab:
    .long MSTAB
dc_maskvar:
    .long VAR_MASK
dc_loaded:
    .long VAR_LOADED
dc_poster:
    .long 0x08d31618
dc_ccache:
    .long COLOR_CACHE
rs_p8:
    .long VAR_P8
rs_reclet:
    .long VAR_RECLET
rs_mstab:
    .long MSTAB
rs_maskvar:
    .long VAR_MASK
rs_loaded:
    .long VAR_LOADED
rs_thunk:
    .long 0x08cfbd54
rs_next:
    .long REC_NEXT
rs_cohook:
    .long VAR_COHOOK
ds_dellet:
    .long VAR_DELLET
dc_7d7:
    .long 0x7d7
rp_maxwait:
    .long 180
dc_cd:
    .long 0xcccccccd
    .align 4

; press_pump: per frame. While a pad press is queued (VAR_PRESSPEND) and the deck's
; engine-busy byte 0x0b310424 is 0xff (a command of ours or the deck's awaits its
; reply; the deck drops pad presses meanwhile), wait (<= 180 frames). Then assert the
; stock key bit of VAR_PRESSSLOT for one frame = one stock pad tap. Clobbers r0-r3.
press_pump:
    mov.l   pp_pend, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      pp_rts
    mov.l   pp_busy, r1
    mov.b   @r1, r0                 ; sign-extended: 0xff -> -1
    cmp/eq  #-1, r0                 ; busy = 0xff
    bf      pp_fire
    mov.l   pp_wait, r1
    mov.l   @r1, r0
    add     #1, r0
    mov.l   r0, @r1
    mov.w   pp_maxwait, r2
    cmp/ge  r2, r0
    bf      pp_rts
    bra     pp_cancel
    nop
pp_fire:
    sts.l   pr, @-r15
    mov.l   pp_slot, r1
    mov.b   @r1, r0
    extu.b  r0, r0
    bsr     tw_keybit
    nop
    lds.l   @r15+, pr
    ; one frame is one stock tap (the deck edge-detects; 3 frames gave 3 presses)
pp_cancel:
    mov.l   pp_pend, r1
    mov     #0, r0
    mov.l   r0, @r1
pp_rts:
    rts
    nop
    .align 4
pp_pend:
    .long VAR_PRESSPEND
pp_wait:
    .long VAR_PRESSWAIT
pp_slot:
    .long VAR_PRESSSLOT
pp_busy:
    .long 0x0b310424
pp_maxwait:
    .word 180
    .align 4

; ---------------------------------------------------------------------------
; ui_wrapper: perform screen refresh, then the hot cue row from the 8-cue model.
;   r8 screen, r9 bank, r10 touch region, r11 present mask, r14 fpscr mask
; Pad A-C states go to OURSTATE[0..2]: the stock refresh reads them there instead of its own array (its one pad-state
; literal is repointed), so a refresh from any other path shows the same states, pressed highlight included.
; ---------------------------------------------------------------------------
ui_wrapper:
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    mov.l   ui_origfn, r1
    jsr     @r1
    nop
    mov.l   ui_fpmask, r14
    mov.l   ui_screen, r1
    mov.l   @r1, r8
    tst     r8, r8
    bf      ui_have
    bra     ui_ret
    nop
ui_have:
    bsr     paint_bars              ; pad bars in the cue colours (HOT CUE COLOR stage), every refresh
    nop
    mov.l   ui_bankvar, r1
    mov.l   @r1, r9
    mov.l   ui_region, r1
    mov.l   @r1, r10
    ; track load (the builder stub sets VAR_REBUILT): clear the pads, then decide auto-load
    ; (VAR_EXTRA) in this refresh, below
    ; The flag is consumed BEFORE the mask is read: the stub stores the new mask once and sets
    ; the flag after it, so a mask read after taking the flag is that track's (or a later one's, whose flag then comes
    ; again) - read before it, a load landing in between would leave the old track's mask in this decision
    mov.l   ui_rebuilt, r1
    mov.l   @r1, r12                ; r12 = the load flag (r12 is free until the bank re-image below)
    tst     r12, r12
    bt      ui_rdmask
    mov     #0, r0
    mov.l   r0, @r1
ui_rdmask:
    mov.l   ui_maskvar, r1
    mov.b   @r1, r11
    extu.b  r11, r11
    tst     r12, r12
    bt      ui_noload
    mov.l   ui_extra, r1
    mov     #1, r0                  ; decide in this refresh (below): the deck's auto-load flag is set by
    mov.l   r0, @r1                 ; the load handler, before the cue list is built
    mov     #0, r0                  ; pads empty until then -
    mov.l   ui_cohook, r1           ; (hot cue carry-over) the 8 Hot Cue Preload builds keep every pad that
    mov.l   @r1, r1                 ; holds a cue (CO_LOAD: r0 = the ones holding this track's; the others now hold
    tst     r1, r1                  ; another track's, VAR_FOREIGN), as the XDJ-1000MK2 does with HOT CUE AUTO LOAD off
    bt      ui_ldset0
    mov     #1, r4                  ; CO_LOAD
    jsr     @r1
    mov     r11, r5
ui_ldset0:
    mov.l   ui_loaded, r1
    mov.l   r0, @r1
    mov     #0, r0
    mov.l   ui_callmode, r1
    mov.l   r0, @r1
    mov.l   ui_delmode, r1
    mov.l   r0, @r1
    ; seed the DSP slot cache: stock registered cues 0..2 into slots 1..3 (0xff = empty)
    mov.l   ui_slotcue, r1
    mov     #0, r2
ui_seed:
    mov     r11, r0
    mov     #0, r3
    sub     r2, r3
    shld    r3, r0
    and     #1, r0
    tst     r0, r0
    bf      ui_seed_has
    mov     #-1, r0
    bra     ui_seed_put
    nop
ui_seed_has:
    mov     r2, r0
ui_seed_put:
    mov.b   r0, @r1
    add     #1, r1
    add     #1, r2
    mov     r2, r0
    cmp/eq  #3, r0
    bf      ui_seed
    mov.l   ui_slotuse, r1          ; ages: slot 1 oldest .. slot 3 newest, counter = 3
    mov     #1, r0
    mov.l   r0, @r1
    mov     #2, r0
    mov.l   r0, @(4,r1)
    mov     #3, r0
    mov.l   r0, @(8,r1)
    mov.l   ui_slotctr, r1
    mov     #3, r0
    mov.l   r0, @r1
ui_noload:
    mov.l   ui_extra, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      ui_noextra
    add     #-1, r0
    mov.l   r0, @r1
    tst     r0, r0
    bf      ui_noextra
    ; decision, as on the MK2: the deck's HOT CUE AUTO LOAD flag for this track (descriptor byte
    ; +0x3c = the track's rekordbox flag, which stage 1 overrides with the Utility option at load).
    ; Set -> every present cue is loaded (and stock registered A..C into slots 1..3); clear -> the
    ; pads stay empty until CALL mode loads them and the DSP slot cache must not assume stock
    ; filled the slots. (It does not depend on A..C: a track with only D..H auto-loads too.)
    mov.l   ui_trkauto, r1
    mov.b   @r1, r0
    mov.l   ui_cohook, r1           ; (hot cue carry-over) CO_AUTO: r0 = the decision (0 for an engine switch
    mov.l   @r1, r1                 ; to a carried pad's track; with auto-load the carried pads go and the pads take
    tst     r1, r1                  ; this track's cues)
    bt      ui_dec
    mov     r0, r5
    mov     #2, r4                  ; CO_AUTO
    jsr     @r1
    mov     r11, r6
ui_dec:
    tst     r0, r0
    bt      ui_notauto
    mov.l   ui_loaded, r1
    mov.l   r11, @r1
ui_ldset:                           ; (test hook: CDJ_PPOKE here simulates a track without auto-load)
    bra     ui_noextra
    nop
ui_notauto:
    mov.l   ui_slotcue, r1
    mov     #-1, r0
    mov.b   r0, @r1
    mov.b   r0, @(1,r1)
    mov.b   r0, @(2,r1)
ui_noextra:
    ; hide the stock REC group and the spare dash
    mov.w   ui_idx_rec, r5
    mov     #0, r6
    bsr     setvis
    nop
    mov.w   ui_idx_dash, r5
    mov     #0, r6
    bsr     setvis
    nop
    ; pad letters follow the bank: re-image the 18 group kids on a bank change
    mov.l   ui_bankprev, r1
    mov.l   @r1, r0
    cmp/eq  r0, r9
    bt      ui_pads
    mov.l   r9, @r1
    mov     #0, r12                 ; pad 0..2
ui_letloop:
    mov     #0, r13                 ; state 0..5
ui_stloop:
    mov     r12, r0
    mov     #6, r1
    mul.l   r1, r0
    sts     macl, r0
    add     r13, r0                 ; pad*6 + state
    shll    r0
    mov.l   ui_kids, r1
    add     r0, r1
    mov.w   @r1, r5
    extu.w  r5, r5                  ; r5 = kid node index
    mov     r9, r0
    shll2   r0
    add     r12, r0                 ; bank*4 + pad = letter
    mov     #6, r1
    mul.l   r1, r0
    sts     macl, r0
    add     r13, r0
    shll    r0
    mov.l   ui_padimg, r1
    add     r0, r1
    mov.w   @r1, r6
    extu.w  r6, r6                  ; r6 = image id
    bsr     setimg
    nop
    add     #1, r13
    mov     r13, r0
    cmp/eq  #6, r0
    bf      ui_stloop
    add     #1, r12
    mov     r12, r0
    cmp/eq  #3, r0
    bf      ui_letloop
ui_pads:
    ; CALL mode (HOT CUE AUTO LOAD off) blinks as the XDJ-1000MK2 does (MK2 captures): a stored pad
    ; not called yet keeps its lit look (its art, a hot loop's arrow included) and only its bar blinks, its colour / black
    ; (0,0,0), 300 ms each (the MK2's 601 ms cycle). VAR_BLKMASK = the letters whose bar is black in this phase (the
    ; lookup's BAR_POST paints them 0x0000); a change empties the unpack buffer (LAST = -1: it may hold a pad with the
    ; other phase's bar).
    ; CALL mode ends by itself once no stored cue is off its pad (MK2: FUN_09484400's mode 2 clears when the last one is
    ; called; measured)
    mov.l   ui_callmode, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      ui_cmok
    mov.l   ui_loaded, r2
    mov.l   @r2, r2
    mov     #-1, r3
    xor     r3, r2
    and     r11, r2                 ; stored & not loaded
    tst     r2, r2
    bf      ui_cmok
    mov     #0, r0
    mov.l   r0, @r1
ui_cmok:
    mov     #0, r2                  ; r2 = the new VAR_BLKMASK
    mov.l   ui_pstate, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      ui_blkset               ; no track: no blink
    mov.l   ui_callmode, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      ui_blkset
    mov.l   ui_ms600, r1
    mov.l   @r1, r0                 ; the stock 1 ms counter 0..600 (0x0b31048c, FUN_08d4ca34 on the TMU1 interrupt; the
    mov     #75, r1                 ; MK2's 0x0d1fa7a4, which its CALL blink FUN_0947e15c tests the same way, as do the
    shll2   r1                      ; stock 700's own pad blinks FUN_08d32762): 0..299 colour, 300..600 black
    cmp/hs  r1, r0
    bf      ui_blkset
    mov.l   ui_loaded, r1
    mov.l   @r1, r0
    and     r11, r0
    mov     r11, r2
    xor     r0, r2                  ; stored, not loaded
ui_blkset:
    mov.l   ui_blkmask, r1
    mov.l   @r1, r0
    cmp/eq  r0, r2
    bt      ui_blkkept
    mov.l   r2, @r1
    mov.l   ui_hzlast, r1
    mov     #-1, r0
    mov.l   r0, @r1
ui_blkkept:
    ; the lit pads and their loop bits, once per refresh (hot cue carry-over): lit = loaded, and in CALL mode
    ; every stored cue too (stored but not loaded: lit, its bar blinking - VAR_BLKMASK above; only the bar blinks,
    ; the arrow and the art stay); a lit pad's loop look = VAR_LOOPMASK. The 8 Hot Cue Preload
    ; builds' hook adds the pads holding another track's cue (CO_GUI: lit outside CALL mode, with their own loop bit).
    mov.l   ui_loaded, r1
    mov.l   @r1, r5                 ; r5 = lit: loaded
    mov.l   ui_callmode, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      ui_lmnc
    or      r11, r5                 ; CALL mode: | stored
ui_lmnc:
    mov.l   ui_loopvar, r1
    mov.b   @r1, r6
    extu.b  r6, r6                  ; r6 = their loop bits
    mov.l   ui_cohook, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      ui_lmset
    jsr     @r1
    mov     #6, r4                  ; CO_GUI: r0 = lit, r1 = loop bits
    mov     r0, r5
    mov     r1, r6
ui_lmset:
    mov     r5, r11                 ; r11 = the lit pads from here on (the stored mask is not read again)
    mov.l   r6, @-r15               ; @r15 = their loop bits (popped after the pad loop)
    mov.l   ui_pstate, r1
    mov.l   @r1, r0
    tst     r0, r0
    movt    r13                     ; r13 = 1: no track loaded (player state 0)
    mov     #0, r12                 ; pad 0..3
ui_padloop:
    tst     r13, r13
    bf      ui_isempty              ; no track: every pad empty, its pressed state shown (XDJ-1000MK2)
    mov     r9, r0
    shll2   r0
    add     r12, r0                 ; n = bank*4 + pad
    mov     #0, r1
    sub     r0, r1                  ; r1 = -n
    mov     r11, r0
    shld    r1, r0                  ; lit >> n
    tst     #1, r0
    bt      ui_isempty
ui_islit:
    mov     #1, r2
    bra     ui_padst
    nop
ui_isempty:
    mov     #0, r2
ui_padst:
    mov     r12, r0
    add     #0x30, r0
    cmp/eq  r10, r0
    movt    r3                      ; r3 = pressed
    tst     r2, r2
    bt      ui_notpres
    mov     #3, r6
    add     r3, r6                  ; hot cue (3) / held (4)
    ; a stored hot LOOP (its loop bit) shows the XDJ-1000MK2's loop pad: state 1, its loop art ("A" + loop arrow) with the
    ; bar in the cue colour, the same idle / looping / after EXIT / paused (MK2 captures);
    ; held, state 5: the MK2's loop-light art with the same bar
    mov     r9, r0
    shll2   r0
    add     r12, r0                 ; n = bank*4 + pad
    neg     r0, r1
    mov.l   @r15, r0                ; the lit pads' loop bits (above)
    shld    r1, r0
    tst     #1, r0
    bt      ui_havest               ; a hot cue
    mov     #1, r6                  ; a hot loop
    tst     r3, r3
    bt      ui_havest
    bra     ui_havest
    mov     #5, r6                  ; a hot loop, held
ui_notpres:
    mov     r3, r6
    shll    r6                      ; empty (0) / pressed (2)
ui_havest:
    mov     r12, r0
    cmp/eq  #3, r0
    bt      ui_padD
    tst     r13, r13
    bf      ui_store                ; no track: our state (A-C showed no pressed state from the stock array)
    mov.l   ui_haveext, r1
    mov.l   @r1, r1
    tst     r1, r1
    bf      ui_store                ; (not the mask: it is 0 once every cue is deleted)
    mov.l   ui_stockst, r1          ; no .EXT cue list: the stock pad states stand
    shll2   r0                      ; (r0 = pad)
    mov.l   @(r0,r1), r6
    ; ... 0..4 only: our kid 5 is the held hot loop, and kids 6..17 of the stock 18-kid group still hold
    ; the stock 104-px A/B/C art at the stock x. (This path is unreachable: build_hc4.py puts VAR_HAVEEXT = 1 in the
    ; image (1 from boot) and nothing writes 0.)
    mov     #5, r1
    cmp/hs  r1, r6                  ; a stock state >= 5 (unsigned) ...
    bf      ui_store
    mov     #0, r6                  ; ... shows empty
ui_store:
    mov.l   ui_ourst, r1
    mov     r12, r0
    shll2   r0
    mov.l   r6, @(r0,r1)            ; OURSTATE[pad]: what every stock refresh draws (A-C highlight)
    mova    ui_gidx, r0
    mov     r12, r1
    shll    r1
    add     r1, r0
    mov.w   @r0, r5
    extu.w  r5, r5
    bsr     setgrp
    nop
    bra     ui_padnext
    nop
ui_idx_rec:                         ; near pool (mov.w reaches 510 bytes forward only)
    .word NREC
ui_idx_dash:
    .word NDASH
ui_padD:
    mov     r9, r0
    shll2   r0
    add     #3, r0                  ; letter = bank*4 + 3
    mov     #6, r1
    mul.l   r1, r0
    sts     macl, r0
    add     r6, r0
    shll    r0
    mov.l   ui_padimg, r1
    add     r0, r1
    mov.w   @r1, r6
    extu.w  r6, r6
    mov.w   ui_idx_nd, r5
    bsr     setimg
    nop
ui_padnext:
    add     #1, r12
    mov     r12, r0
    cmp/eq  #4, r0
    bf      ui_padloop
    add     #4, r15                 ; (the loop bits pushed before the pad loop)
    ; BANK button: state 1 while pressed
    mov     r10, r0
    cmp/eq  #0x34, r0
    movt    r6
    mov.w   ui_idx_gbank, r5
    bsr     setgrp
    nop
    ; DELETE-CALL: image DCIMG (+1 while pressed)
    mov     r10, r0
    cmp/eq  #0x35, r0
    movt    r6
    mov.w   ui_dcimg, r1
    add     r1, r6
    mov.l   ui_delmode, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      ui_dcnotdel
    add     #3, r6                  ; DELETE mode: red DELETE (604/605)
    bra     ui_dcplain
    nop
ui_dcnotdel:
    mov.l   ui_callmode, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      ui_dcplain
    add     #9, r6                  ; CALL mode: the MK2's CALL (594 / 595; its group kids 9 / 10; the plain
                                    ; DELETE 607 / 608 is shown by the MK2 only in its PC control mode)
ui_dcplain:
    mov.w   ui_idx_ndc, r5
    bsr     setimg
    nop
ui_ret:
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

; ---------------------------------------------------------------------------
; loop_fix (the MK2's behaviour on all pads): the pool word of the unlock the GUI state copy
; calls right after it copied the deck's state block into the GUI copy (0x08dc8ba0 -> 0x08dc8d9c, one user). Without a
; track (player state 0) the stock gives the six BEAT LOOP pads state 1 (+4 in its second mode): its greyed image. The
; XDJ-1000MK2 shows them normal and orange while held, so: state 1 -> 0, or 2 for the pad held on the row (touch region
; 0x16, pad index 0x0c0e75c0). Every refresh path draws the GUI copy. r4 (the lock) is kept for the unlock.
; ---------------------------------------------------------------------------
loop_fix:
    mov.l   lf_pstate, r1
    mov.l   @r1, r0
    tst     r0, r0
    bf      lf_go                   ; a track loaded: stock
    mov.l   lf_region, r1
    mov.l   @r1, r0
    cmp/eq  #0x16, r0
    movt    r3                      ; r3 = 1: a BEAT LOOP pad is held
    mov.l   lf_padidx, r1
    mov.l   @r1, r7                 ; r7 = that pad (0..5)
    mov.l   lf_states, r1           ; the six pad states in the GUI copy
    mov     #0, r5
lf_loop:
    mov.l   @r1, r2
    mov     r2, r0
    and     #3, r0
    cmp/eq  #1, r0
    bf      lf_next                 ; only the greyed (no track) state
    add     #-1, r2                 ; normal
    tst     r3, r3
    bt      lf_put
    cmp/eq  r5, r7
    bf      lf_put
    add     #2, r2                  ; held: orange, as the MK2's pressed pad
lf_put:
    mov.l   r2, @r1
lf_next:
    add     #4, r1
    add     #1, r5
    mov     r5, r0
    cmp/eq  #6, r0
    bf      lf_loop
lf_go:
    mov.l   lf_unlock, r1
    jmp     @r1
    nop
    .align 4
lf_pstate:
    .long PSTATE
lf_region:
    .long 0x0c0e75bc
lf_padidx:
    .long 0x0c0e75c0
lf_states:
    .long 0x0c0e6c2c
lf_unlock:
    .long 0x08cfc186

; --- GUI helpers: r8 = screen, r14 = fpscr mask -------------------------------
setgrp:                             ; SetGroupIndex(screen, r5, r6)
    sts.l   pr, @-r15
    mov     r8, r4
    mov.l   ui_setgroup, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
    lds.l   @r15+, pr
    rts
    nop
setimg:                             ; SetImage(screen, r5, r6)
    sts.l   pr, @-r15
    mov     r8, r4
    mov.l   ui_setimage, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
    lds.l   @r15+, pr
    rts
    nop
setvis:                             ; node(r5)->vtbl[0x14](node, r6)
    sts.l   pr, @-r15
    mov.l   r6, @-r15
    mov     r8, r4
    mov.l   ui_getnode, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
    mov.l   @r15+, r5
    tst     r0, r0
    bt      setvis_ret
    mov     r0, r4
    mov.l   @r4, r1
    mov.l   @(0x14,r1), r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
setvis_ret:
    lds.l   @r15+, pr
    rts
    nop
    .align 4
ui_origfn:
    .long 0x08dc217e
ui_fpmask:
    .long 0xffe7ffff
ui_screen:
    .long 0x0e735fbc
ui_bankvar:
    .long VAR_BANK
ui_delmode:
    .long VAR_DELMODE
ui_loaded:
    .long VAR_LOADED
ui_callmode:
    .long VAR_CALLMODE
ui_trkauto:
    .long 0x0b6c4220                ; deck track descriptor 0x0b6c41e4 + 0x3c: auto-load flag (byte)
ui_blink:
    .long VAR_BLINK
ui_blkmask:
    .long VAR_BLKMASK
ui_ms600:
    .long 0x0b31048c
ui_hzlast:
    .long HZ_LAST
ui_bankprev:
    .long VAR_BANKPREV
ui_maskvar:
    .long VAR_MASK
ui_loopvar:
    .long VAR_LOOPMASK
ui_haveext:
    .long VAR_HAVEEXT
ui_pstate:
    .long PSTATE
ui_rebuilt:
    .long VAR_REBUILT
ui_extra:
    .long VAR_EXTRA
ui_cohook:
    .long VAR_COHOOK
ui_slotcue:
    .long SLOTCUE
ui_slotuse:
    .long SLOTUSE
ui_slotctr:
    .long SLOTCTR
ui_region:
    .long 0x0c0e75bc
ui_getnode:
    .long 0x08db57b4
ui_setgroup:
    .long 0x08db5858
ui_setimage:
    .long 0x08db580a
ui_kids:
    .long KIDS
ui_padimg:
    .long PADIMG
ui_ourst:
    .long OURSTATE
ui_stockst:
    .long STOCK_PADST
ui_gidx:
    .word G0, G1, G2
ui_idx_nd:
    .word ND
ui_idx_gbank:
    .word GBANK
ui_idx_ndc:
    .word NDC
ui_dcimg:
    .word DCIMG
    .align 4

; ---------------------------------------------------------------------------
; col_link: the colours of the track's hot cues 1..8 come with its cue list (the MK2's way, USB + LINK:
; the deck's cue fetch FUN_08d8fb98 asks the DB client, which asks a dbserver - this player's own one for a USB track -
; for the extended cue list; lk_colour keeps each stored hot cue's colour in the reply, lk_deck copies them into LINKCOL
; in the deck task right before the stub). They become this track's remembered colours (COLCACHE [0..7], +32/+36 = the
; key = the deck's track record +0/+4, +40 = valid), which the HOT CUE COLOR stage's get_colours shows (its own reading
; of the ANLZ block is switched off by build_hc4.py: it would re-stamp COLCACHE every frame from whichever list the block
; held). As on the MK2 a slot's colour goes with its cue: del_cue clears a deleted cue's remembered and pending colour
; at once, a recorded cue shows its pending colour (COLPEND). Nothing without the HOT CUE COLOR stage (COLOR_GET 0).
; Clobbers r0-r3 only. (get_colours does not read the ANLZ block.)
; ---------------------------------------------------------------------------
col_link:
    mov.l   cl_get, r1
    tst     r1, r1
    bt      ck_rts
    mov.l   cl_cache, r1
    mov.l   ck_lkcol, r2
    mov     #8, r3
ck_cp:
    mov.l   @r2+, r0
    mov.l   r0, @r1
    dt      r3
    bf/s    ck_cp
    add     #4, r1
    mov.l   ck_trk, r2
    mov.l   @r2, r0
    mov.l   r0, @r1                 ; +32: the key (media)
    mov.l   @(4,r2), r0
    mov.l   r0, @(4,r1)             ; +36: the key (track id)
    mov     #1, r0
    mov.l   r0, @(8,r1)             ; +40: valid
ck_rts:
    rts
    nop
    .align 4
cl_get:
    .long COLOR_GET
cl_cache:
    .long COLOR_CACHE
ck_lkcol:
    .long LINKCOL
ck_trk:
    .long 0x0b6c41e4

; ---------------------------------------------------------------------------
; stub: cue-source hook inside the deck-list builder (FUN_08d8dc90 @ 0x08d8e05a), right after the deck's cue fetch.
; The track's hot cues 1..8 go into VAR_MASK (bit n-1) and their positions (ms) into MSTAB[n-1] - for EVERY track, own
; USB and LINK alike, from the fetched cue list as on the XDJ-1000MK2:
; hot 1..3 from the stock's three source slots (the fetched table's entries 11..13 at 0x0ba2a52c; the dbserver sends
; the .DAT's hot cues before the .EXT's and the first one wins, so A..C are the .DAT's - as the MK2 and the stock 700),
; hot 4..8 from LINKEXT (lk_deck: entries 14..18 of the same reply), the colours from LINKCOL (col_link). The deck's
; ANLZ cue block (ctx+0x1368) is not read: it holds whichever list was parsed last (.DAT or .EXT).
; An empty slot is 0xffffffff (the stock) or 0 (a fallback reply): both skipped. Then flag VAR_REBUILT, re-create the
; five replaced instructions and resume.
; VAR_HAVEEXT = 1 for every track: the 8-cue model owns the pads and markers as on the MK2, also for a
; track with no cues (mask 0). The stock 3-slot pad states are never shown (phantom lit pads after record / delete).
; ---------------------------------------------------------------------------
stub:
    sts.l   pr, @-r15
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    bsr     col_link                ; the colours that came with the cue list
    nop
    mov.l   L_maskvar, r1           ; no letter while the table is rebuilt (MSTAB below) ...
    mov     #0, r0
    mov.b   r0, @r1
    mov     #0, r8                  ; ... the new mask is built in r8 and stored once at the end (a reader never
    mov     #0, r9                  ; sees a half-built one), its loop bits in r9
    mov.l   L_haveext, r1
    mov     #1, r2
    mov.l   r2, @r1
sl_link:
    mov.l   L_src, r4               ; hot cues 1..3: the stock's three source slots
    bsr     sl_scan
    mov     #3, r6
    mov.l   L_linkext, r4           ; hot cues 4..8: LINKEXT
    bsr     sl_scan
    mov     #5, r6
    mov.l   L_p8, r1                ; the stock-DSP builds register D..H as plain cues (eng_jump's templates): no D..H
    mov.l   @r1, r0                 ; loop bits there (A..C loops are the stock's own, in its DSP slots)
    tst     r0, r0
    bf      sl_lpok
    mov     r9, r0
    and     #7, r0
    mov     r0, r9
sl_lpok:
    mov.l   L_loopvar, r1
    mov.b   r9, @r1
    mov.l   L_maskvar, r1
    mov.b   r8, @r1                 ; the mask, last
    mov.l   @r15+, r9
    mov.l   @r15+, r8
    bra     sl_orig
    lds.l   @r15+, pr
sl_scan:                            ; r4 = cue records (0x38 each), r6 = how many: every hot# 1..8 -> mask bit in r8 (+ its
                                    ; loop bit in r9 for a loop, +0 bit 0), MSTAB[h] = ms
    mov.l   @r4, r2
    mov     r2, r0
    cmp/eq  #-1, r0
    bt      sl_lknext
    tst     r2, r2
    bt      sl_lknext
    shlr16  r2                      ; hot# 1..8
    add     #-1, r2
    mov     r2, r0
    cmp/pz  r0
    bf      sl_lknext
    mov     #8, r1
    cmp/ge  r1, r0
    bt      sl_lknext
    mov     #1, r1
    shld    r0, r1
    or      r1, r8                  ; the letter's mask bit
    mov.l   @r4, r0
    tst     #1, r0
    bt      sl_noloop
    or      r1, r9                  ; its loop bit
sl_noloop:
    mov     r2, r0
    shll2   r0
    mov.l   L_mstab, r1
    add     r0, r1
    mov.l   @(4,r4), r2             ; position (ms)
    mov.l   r2, @r1
sl_lknext:
    add     #56, r4
    add     #-1, r6
    tst     r6, r6
    bf      sl_scan
    rts
    nop
sl_orig:
    mov.l   L_modelkey, r1          ; (hot cue carry-over) the key of the track this model is for:
    mov.l   @r15, r0                ; the deck-list builder's own (its frame's first two words, the key it fetched the
    mov.l   r0, @r1                 ; cue list for; own8's o8_dlfill keeps the same as p8key), before the flag
    mov.l   @(4,r15), r0
    mov.l   r0, @(4,r1)
    mov.l   L_rebuilt, r1           ; tell ui_wrapper a deck list was built (track load)
    mov     #1, r0
    mov.l   r0, @r1
    mov.l   L_list4, r7
    mov     #80, r3
    mov.l   L_src, r4
    add     r15, r3
    mov.l   @r15, r13
    mov.l   L_resume, r0
    jmp     @r0
    nop
    .align 4
L_maskvar:
    .long VAR_MASK
L_loopvar:
    .long VAR_LOOPMASK
L_p8:
    .long VAR_P8
L_haveext:
    .long VAR_HAVEEXT
L_mstab:
    .long MSTAB
L_src:
    .long 0x0ba2a52c
L_linkext:
    .long LINKEXT
L_list4:
    .long 0x0b6c4118
L_resume:
    .long HOOK_RESUME
L_rebuilt:
    .long VAR_REBUILT
L_modelkey:
    .long VAR_MODELKEY
    .align 4

; ---------------------------------------------------------------------------
; The DB client's cue service FUN_08b7a088 (DB client task; it builds the 0x13a5 reply's cue table at reply+0x70 for the
; deck's cue fetch, own-USB AND LINK tracks) keeps hot cues 1..8 as the XDJ-1000MK2's does (the MK2's table is
; 18 x 100 bytes, hot h at entry h + 9): hot h at entry h + 10 of the 700's 0x38-byte
; table, i.e. hot 4..8 in entries 14..18 = reply+0x380..+0x497 - past the 0x310 bytes the deck copies, inside the zeroed
; 0x1000-byte reply block (DbCli_MPF) - and the colours at reply+0x498 + (h-1)*4. lk_colour's bound 3 -> 8, the walk's
; early stop at 0x08b7a12c mov #3 -> mov #8 (build_hc4.py; the dbserver sends the .EXT's hot cues last, so with 10 memory
; cues + A..C they were never read), the drop at 0x08b7a57a is the stock's (hot 9+). Hot 4..8 reach LINKEXT in the deck
; task (lk_deck), not cross-task from the DB client task.
; lk_memset (the service's memset pool word 0x08b7a39c; its table memset has r4 = reply+0x70, r6 = 0x310): also marks
; entries 14..18 empty (+0 = -1, the stock's "free" mark its store tests) and zeroes the colour words. r0-r3 only, then
; the memset with r4 / r5 / r6 unchanged (the two 0x38 memsets of its parsed record pass straight on).
; ---------------------------------------------------------------------------
lk_memset:
    mov.w   L_w310, r0
    cmp/eq  r0, r6
    bf      lk_mgo
    mov     r4, r1
    add     r0, r1                  ; reply+0x380: entry 14
    mov     #78, r3                 ; 0x138 bytes: entries 14..18 + the 8 colour words
    mov     #0, r2
lk_mz:
    mov.l   r2, @r1
    dt      r3
    bf/s    lk_mz
    add     #4, r1
    mov     r4, r1
    add     r0, r1
    mov     #-1, r2
    mov     #5, r3
lk_mm:
    mov.l   r2, @r1                 ; +0 = -1: empty
    dt      r3
    bf/s    lk_mm
    add     #56, r1
lk_mgo:
    mov.l   L_memset, r0
    jmp     @r0
    nop
L_w310:
    .word 0x0310
    .align 4
L_memset:
    .long 0x08e1d954

; ---------------------------------------------------------------------------
; lk_deck (the deck's cue fetch FUN_08d8fb98: its memcpy pool word 0x08d8fdf0, loaded only at 0x08d8fc5a, after the reply
; id check; r4 = the deck block, r5 = reply+0x70, r6 = 0x310): the reply's entries 14..18 (hot 4..8) -> LINKEXT and its
; 8 colour words -> LINKCOL (LINKCOL = LINKEXT + 0x118: one copy), in the deck task, right before the stub reads them.
; Only what the cue service put there is kept: the non-Ext fallback builder FUN_08b77fe8 (an older
; server) never runs lk_memset and stores a record at entry 10 + its RAW hot number (its converter renumbers raw 4..6 to
; hot 1..3) and memory cues without a bound - so an entry is kept only if it holds its own hot number (4..8, else +0 =
; -1 = empty), a colour word only in lk_colour's format (0x80 RR GG BB, RGB not 0; else 0). Then the memcpy with r4 / r5 /
; r6 unchanged. r0-r3 (+ r7, saved).
; ---------------------------------------------------------------------------
lk_deck:
    mov.w   L_dk310, r0
    cmp/eq  r0, r6
    bf      dk_go
    mov.l   r7, @-r15
    mov     r5, r1
    add     r0, r1                  ; reply+0x380
    mov.l   L_dkext, r2
    mov     #70, r3                 ; 0x118 bytes: entries 14..18
dk_c1:
    mov.l   @r1+, r0
    mov.l   r0, @r2
    dt      r3
    bf/s    dk_c1
    add     #4, r2
    mov.l   L_dkext, r2             ; (r1 = reply+0x498 now)
    mov     #4, r3
dk_f:
    mov.l   @r2, r0
    shlr16  r0
    cmp/eq  r3, r0
    bt      dk_fok
    mov     #-1, r0
    mov.l   r0, @r2                 ; not its own hot number: empty
dk_fok:
    add     #56, r2
    add     #1, r3
    mov     r3, r0
    cmp/eq  #9, r0
    bf      dk_f
    mov     #8, r3                  ; r2 = LINKCOL
dk_c2:
    mov.l   @r1+, r7                ; a colour word
    mov     r7, r0
    shlr16  r0
    shlr8   r0
    add     #-128, r0
    tst     r0, r0
    bf      dk_none                 ; its top byte is not 0x80
    mov     r7, r0
    shll8   r0
    tst     r0, r0
    bf      dk_k                    ; 0x80 RR GG BB with RGB != 0
dk_none:
    mov     #0, r7
dk_k:
    mov.l   r7, @r2
    dt      r3
    bf/s    dk_c2
    add     #4, r2
    mov.l   @r15+, r7
dk_go:
    mov.l   L_dkmc, r0
    jmp     @r0
    nop
L_dk310:
    .word 0x0310
    .align 4
L_dkext:
    .long LINKEXT
L_dkmc:
    .long 0x08e1d2e0

; ---------------------------------------------------------------------------
; lk_colour: the cue service's record dispatch (0x08b7a540, every parsed item; r5 = r6 = the hot number, 0 = a memory
; cue; r14 = the reply, r15 = the service frame: the parsed 0x38-byte record at @r15, the raw dbserver item at
; @(0xf4,r15)). The raw item (extended cue list): +0 its length (u32), +4 hot#, +0xc ms, +0x34 the size of its tail at
; +0x38 (0 = no tail: no PCO2 match, e.g. an older export, or a .DAT cue the .EXT list does not have), +0x48 the
; comment's length L (u16; the stock's copy at @(0xdc,r15) is zeroed when the comment does not fit), +0x4a the comment,
; then 4 bytes, then the colour code, R, G, B at +0x4e + L. The 700 never reads the colour; here a hot cue 1..8 the
; stock is about to store (its entry h + 10 still -1: the first one wins, as the stock's store and the MK2's merge) gets
; its colour in the reply (reply+0x498 + (h-1)*4, get_colours' word format 0x80000000 | RGB; 0 = none: no tail, a tail
; too short to hold B, an implausible L, or RGB 0 - black would vanish). The tail is read from the raw item,
; not from @(0xf8,r15), which the stock writes only for items WITH a tail (a stale or uninitialised pointer otherwise);
; the colour goes into the reply (lk_deck copies it to LINKCOL in the deck task). Then the six displaced stock instructions with the bound 8:
; memory cue -> 0x08b7a584, hot > 8 -> 0x08b7a57a (the stock drop), else extu.w r6,r9 and on at 0x08b7a54c.
; r0-r2 are free here (the stock overwrites them on every path), r3 and r7 are saved; r4, r5, r6, r14 kept.
; ---------------------------------------------------------------------------
lk_colour:
    mov     r5, r0
    add     #-1, r0                 ; slot 0..7 (a memory cue: 0xffffffff)
    mov     #8, r1
    cmp/hs  r1, r0
    bt      lc_go
    mov.l   r3, @-r15
    mov.l   r7, @-r15               ; (r15 offsets below: +8)
    mov     r0, r7                  ; the slot h - 1
    mov     r0, r1
    shll2   r1
    shll2   r1
    shll2   r1                      ; * 64
    mov     r0, r2
    shll2   r2
    shll    r2                      ; * 8
    sub     r2, r1                  ; * 56
    mov.w   L_lc2d8, r0
    add     r0, r1
    add     r14, r1                 ; its entry: reply + 0x70 + (h + 10) * 0x38
    mov.l   @r1, r0
    cmp/eq  #-1, r0
    bf      lc_pop                  ; taken already: the stock drops this one, the first one's colour stays
    mov     #63, r0
    shll2   r0                      ; 0xfc = 0xf4 + 8
    mov.l   @(r0,r15), r1           ; the raw item
    tst     r1, r1
    bt      lc_none
    mov.l   @(52,r1), r2            ; +0x34: its tail's size (0 = no tail)
    tst     r2, r2
    bt      lc_none
    mov     r1, r0
    add     #72, r0                 ; +0x48: L (u16 LE)
    mov.b   @r0+, r3
    extu.b  r3, r3
    mov.b   @r0, r0
    extu.b  r0, r0
    shll8   r0
    or      r0, r3                  ; r3 = L
    mov.w   L_lcmax, r0
    cmp/hi  r0, r3
    bt      lc_none                 ; an implausible comment length
    mov     r3, r0
    add     #26, r0                 ; the tail must reach B: 0x1a + L bytes (0x38 + 0x1a = 0x52 = B + 1)
    cmp/hs  r0, r2
    bf      lc_none
    add     r3, r1
    add     #79, r1                 ; R = raw + 0x4f + L
    mov.b   @r1+, r0
    extu.b  r0, r3
    shll8   r3
    mov.b   @r1+, r0
    extu.b  r0, r0
    or      r0, r3
    shll8   r3
    mov.b   @r1, r0
    extu.b  r0, r0
    or      r0, r3                  ; 0x00RRGGBB
    tst     r3, r3
    bt      lc_store                ; RGB 0,0,0 = none
    mov.l   L_lcvalid, r0
    bra     lc_store
    or      r0, r3
lc_none:
    mov     #0, r3
lc_store:
    mov     r7, r0
    shll2   r0
    mov.w   L_lc498, r1
    add     r14, r1
    mov.l   r3, @(r0,r1)            ; reply + 0x498 + (h-1)*4
lc_pop:
    mov.l   @r15+, r7
    mov.l   @r15+, r3
lc_go:                              ; the displaced stock instructions (0x08b7a540..0x08b7a54b), bound 8 (stock: 3)
    tst     r5, r5
    bt      lc_mem
    mov     #8, r2
    cmp/gt  r2, r5
    bt      lc_drop
    mov.l   L_lccont, r1
    jmp     @r1
    extu.w  r6, r9
lc_mem:
    mov.l   L_lcmem, r1
    jmp     @r1
    nop
lc_drop:
    mov.l   L_lcdrop, r1
    jmp     @r1
    nop
L_lcmax:
    .word 0x0200
L_lc2d8:
    .word 0x02d8
L_lc498:
    .word 0x0498
    .align 4
L_lcvalid:
    .long 0x80000000
L_lccont:
    .long 0x08b7a54c
L_lcmem:
    .long 0x08b7a584
L_lcdrop:
    .long 0x08b7a57a

; ---------------------------------------------------------------------------
; eng_hook: entry hook of the engine poster FUN_08d2eaba (r4 = 0x70-byte command).
; Keeps the latest cmd 0x16 ("set hot cue") and 0x17 messages as templates, then
; re-creates the five replaced instructions and resumes at 0x08d2eac4 (r1 = ENG_LIT).
; ---------------------------------------------------------------------------
eng_hook:
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    add     #-4, r15
    mov.l   @(8,r4), r0
    cmp/eq  #0x16, r0
    bf      eh_try17
eh_is16:
    mov.l   eh_t16, r1
    bra     eh_copy
    nop
eh_try17:
    cmp/eq  #0x17, r0
    bf      eh_done
    mov.l   eh_t17, r1
eh_copy:
    mov     r4, r2
    mov     #28, r3                 ; 0x70 bytes
eh_loop:
    mov.l   @r2+, r0
    mov.l   r0, @r1
    add     #4, r1
    add     #-1, r3
    tst     r3, r3
    bf      eh_loop
eh_done:
    mov.l   eh_lit, r1
    mov.l   eh_resume, r0
    jmp     @r0
    nop
    .align 4
eh_t16:
    .long TMPL16
eh_t17:
    .long TMPL17
eh_lit:
    .long ENG_LIT
eh_resume:
    .long ENG_RESUME
    .align 4

; ---------------------------------------------------------------------------
; eng_jump(r4 = cue index 0..7): the 700's DSP has 3 hot-cue slots, used here as an LRU
; cache of the last pressed cues. A cue already resident -> plain stock press (cmd 1,
; locate slot). A new cue -> registered into the least-recently-used slot first (the same
; 0x16/0x17 pair stock registers with; position via the stock ms->hf converter).
; Cache: SLOTCUE[3] (cue index or 0xff), SLOTUSE[3] (age stamp), SLOTCTR.
; ---------------------------------------------------------------------------
eng_jump:
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    sts.l   pr, @-r15
    add     #-8, r15                ; locals: hf @r15, sample offset @r15+4
    mov     r4, r8                  ; r8 = cue index
    ; hit? r10 = slot index 0..2 holding this cue, else the LRU slot
    mov     #0, r10                 ; default: slot 0
    mov.l   ej_slotcue, r1
    mov.b   @r1, r0
    extu.b  r0, r0
    cmp/eq  r0, r8
    bt      ej_hit0
    mov.b   @(1,r1), r0
    extu.b  r0, r0
    cmp/eq  r0, r8
    bt      ej_hit1
    mov.b   @(2,r1), r0
    extu.b  r0, r0
    cmp/eq  r0, r8
    bt      ej_hit2
    ; miss: pick the slot with the smallest age stamp
    bsr     lru_victim
    nop
    mov     r0, r10
    ; no captured 0x16 / 0x17 pair yet (the deck has registered nothing since boot, e.g. a first
    ; track with D..H only): nothing to replay - the press is dropped (tw_jump) rather than
    ; posting two zeroed commands to the engine
    mov.l   ej_t16, r1
    mov.l   @(8,r1), r0
    cmp/eq  #0x16, r0
    bf      ej_none
    mov.l   ej_t17, r1
    mov.l   @(8,r1), r0
    cmp/eq  #0x17, r0
    bt      ej_register
ej_none:
    bra     ej_out
    mov     #-1, r0                 ; no slot: nothing registered, nothing to press
ej_register:
    ; keep the deck's own per-slot record in step (display/markers): pos ms at 0x0b6c4114+slot*0x40+0x10
    mov     r8, r0
    shll2   r0
    mov.l   ej_ms, r1
    add     r0, r1
    mov.l   @r1, r2
    mov     r10, r0
    shll2   r0
    shll2   r0
    shll2   r0
    shll2   r0
    shll2   r0
    shll     r0                     ; slot*0x40
    mov.l   ej_decklist, r1
    add     r0, r1
    mov.l   r2, @r1
    mov.l   ej_myreg, r1            ; count our registrations in flight: their forwarded 0x17
    mov.l   @r1, r0                 ; replies must not post 0x7d3 (see reg_ack_wrapper)
    add     #1, r0
    mov.l   r0, @r1
    ; MSTAB[cue] -> stock converter -> hf, sample offset
    mov     r8, r0
    shll2   r0
    mov.l   ej_ms, r1
    add     r0, r1
    mov.l   @r1, r4
    mov     r15, r5
    mov     r15, r6
    add     #4, r6
    bsr     fpclr
    nop
    mov.l   ej_conv, r1
    jsr     @r1
    nop
    ; cmd 0x16 from the template: flags = (slot+1) ONLY (a stock re-registration after
    ; load carries no 0x02000000 "loading" bit; keeping it from the load-time template
    ; sends the MidManager down its load path and leaks a DSP pre-roll pool entry)
    mov.l   ej_buf, r4
    mov.l   ej_t16, r5
    mov     #0x70, r6
    mov.l   ej_memcpy, r1
    jsr     @r1
    nop
    mov.l   ej_buf, r9
    mov     #0, r0
    mov     r10, r1
    add     #1, r1
    or      r1, r0
    mov.l   r0, @(0x24,r9)
    mov.l   @r15, r0
    mov.l   r0, @(0x28,r9)
    mov.l   @(0x2c,r9), r0
    mov.l   ej_lo16, r1
    and     r1, r0
    mov.l   @(4,r15), r1
    shll16  r1
    or      r1, r0
    mov.l   ej_hibit, r1
    or      r1, r0
    mov.l   r0, @(0x2c,r9)
    bsr     ej_ident                ; the track it belongs to = the deck's current track, not the template's
    nop
    mov     r9, r4
    bsr     fpclr
    nop
    mov.l   ej_post, r1
    jsr     @r1
    nop
    ; cmd 0x17 pair (the MidManager blocks until the message after a 0x16 arrives, so the
    ; pair must be sent at once). The deck turns a forwarded 0x17 into a 0x7d3 message for
    ; the hot-cue record task, which only drains them during a track load; that leaked a
    ; pool-0x30 block per registration and froze the deck at the 10th. VAR_MYREG=1 makes
    ; reg_ack_wrapper swallow exactly this one 0x17 reply instead.
    mov.l   ej_buf, r4
    mov.l   ej_t17, r5
    mov     #0x70, r6
    mov.l   ej_memcpy, r1
    jsr     @r1
    nop
    mov.l   @(0x24,r9), r0
    mov.l   ej_hi24, r1
    and     r1, r0
    mov     r10, r1
    add     #1, r1
    or      r1, r0
    mov.l   r0, @(0x24,r9)
    bsr     ej_ident
    nop
    mov     r9, r4
    bsr     fpclr
    nop
    mov.l   ej_post, r1
    jsr     @r1
    nop
    ; remember the cue in this slot
    mov.l   ej_slotcue, r1
    mov     r10, r0
    mov     r8, r2
    mov.b   r2, @(r0,r1)
    bra     ej_locate
    nop
ej_hit0:
    mov     #0, r10
    bra     ej_locate
    nop
ej_hit1:
    mov     #1, r10
    bra     ej_locate
    nop
ej_hit2:
    mov     #2, r10
ej_locate:
    ; age stamp: SLOTUSE[slot] = ++SLOTCTR
    mov.l   ej_slotctr, r1
    mov.l   @r1, r0
    add     #1, r0
    mov.l   r0, @r1
    mov.l   ej_slotuse, r1
    mov     r10, r2
    shll2   r2
    add     r2, r1
    mov.l   r0, @r1
    ; no direct engine locate any more: the caller presses the stock pad of this slot
    mov     r10, r0                 ; return the slot
ej_out:
    add     #8, r15
    lds.l   @r15+, pr
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

; ej_ident(r9 = 0x16 / 0x17 message): the track identity words, filled the way the deck's own builder
; FUN_08d2f142 fills them (both branches) from its pending-track record 0x0b6c41e4 when the flag word in
; front of it is set (MK2 FUN_0947a25c likewise asks the current track). The templates are only the last
; registration the deck posted: after loading a track without stored cues that was the PREVIOUS track's,
; and a cue registered with it made the deck load that track ("hot cue of another track"). Clobbers r0-r2.
ej_ident:
    mov.l   ej_desc, r1             ; r1 = 0x0b6c41e0: flag, then the record (record +X = @(X+4,r1))
    mov.l   @r1, r0
    tst     r0, r0
    bt      ei_rts                  ; no current track record: leave the template's words
    mov     r9, r2
    add     #0x30, r2               ; r2 = message + 0x30
    mov.l   @(8,r1), r0
    mov.l   r0, @(0x00,r2)          ; +0x30 track id      = record +0x04
    mov.l   @(4,r1), r0
    mov.l   r0, @(0x08,r2)          ; +0x38 device        = record +0x00 (FUN_08cfb352)
    mov.l   @(12,r1), r0
    mov.l   r0, @(0x0c,r2)          ; +0x3c track type    = record +0x08
    mov.l   @(32,r1), r0
    mov.l   r0, @(0x18,r2)          ; +0x48               = record +0x1c
    mov.l   @(16,r1), r0
    mov.l   r0, @(0x1c,r2)          ; +0x4c               = record +0x0c
    mov.l   @(20,r1), r0
    mov.l   r0, @(0x20,r2)          ; +0x50               = record +0x10
    mov.l   @(52,r1), r0
    mov.l   r0, @(0x24,r2)          ; +0x54               = record +0x30
    mov.l   @(56,r1), r0
    mov.l   r0, @(0x28,r2)          ; +0x58               = record +0x34
    mov.l   @(60,r1), r0
    mov.l   r0, @(0x2c,r2)          ; +0x5c               = record +0x38
ei_rts:
    rts
    nop

fpclr:                              ; clear FPSCR.PR/SZ like the stock callers do (keeps r1-r7)
    mov.l   fp_mask, r0
    sts     fpscr, r2
    and     r0, r2
    rts
    lds     r2, fpscr
    .align 4
ej_buf:
    .long MSGBUF
ej_t16:
    .long TMPL16
ej_t17:
    .long TMPL17
ej_ms:
    .long MSTAB
ej_conv:
    .long 0x08cfbc2e
ej_memcpy:
    .long 0x08e1d2e0
ej_hi24:
    .long 0xffffff00
ej_lo16:
    .long 0x0000ffff
ej_hibit:
    .long 0x80000000
ej_decklist:
    .long 0x0b6c4124
ej_myreg:
    .long VAR_MYREG
ej_desc:
    .long 0x0b6c41e0

; ---------------------------------------------------------------------------
; reg_ack_wrapper: replaces FUN_08d30ec6 in the press SM's literal pool. The stock
; routine posts a 0x7d3 "registration done" to the hot-cue record task for every
; forwarded 0x17 reply; for our own registrations (VAR_MYREG set) nobody is waiting
; for it, so skip it and clear the flag. Stock registrations pass through untouched.
; ---------------------------------------------------------------------------
reg_ack_wrapper:
    mov.l   raw_flag, r1
    mov.l   @r1, r0
    cmp/pl  r0
    bf      raw_stock               ; no registration of ours in flight: stock
    add     #-1, r0
    rts
    mov.l   r0, @r1
raw_stock:
    mov.l   raw_orig, r1
    jmp     @r1
    nop
    .align 4
raw_flag:
    .long VAR_MYREG
raw_orig:
    .long 0x08d30ec6

ej_slotcue:
    .long SLOTCUE
ej_slotuse:
    .long SLOTUSE
ej_slotctr:
    .long SLOTCTR
ej_post:
    .long 0x08d2eaba
fp_mask:
    .long 0xffe7ffff
    .align 4
