; XDJ-700 v1.15 HOT CUE / BEAT JUMP mod - code placed in the unused 0xFF
; padding before the image directory. Assembled by sh4asm.py (build_mod.py).
;
; Symbols from build_mod.py: EXTDIR CMAX VAR_BJ IDX_HCROW IDX_BJCONT IDX_TOGGLE P0..P5 H0..H<HCN-1> HCN TW_ORIG UI_ORIG

; ---------------------------------------------------------------------------
; ext_lookup: replacement body of the image lookup FUN_08b29708.
; Entered from the patched function head with macl already pushed, r4 = id.
; ids < 1019 use the stock directory, 1019..CMAX-1 use the mod's records.
; Continues the stock code at 0x08b29728 with r0=24, r5=0x08100000, r6=record.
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
    ; @UNPACK (build_mod.py: img_lz.unpack_body, the image into SLOT)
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
; @UNPACK_SUB (build_mod.py: img_lz.unpack_sub)

; ---------------------------------------------------------------------------
; touch_wrapper(r4 = touching, r5 = x, r6 = y, r7 = raw key buffer)
; Replaces the perform-screen touch handler pointer. Handles the toggle and,
; in beat jump mode, the six pads; everything else goes to the stock handler.
; Regions: 0x20 toggle, 0x21..0x26 pads 0..5, 0x1d dead (gap between pads).
; ---------------------------------------------------------------------------
touch_wrapper:
    tst     r4, r4
    bt      tw_orig                 ; release: stock code resets the region
    mov.l   tw_region, r1
    mov.l   @r1, r0
    mov     #0x20, r2
    cmp/ge  r2, r0
    bf      tw_notours
    mov     #0x27, r2
    cmp/ge  r2, r0
    bt      tw_notours
    add     #-0x21, r0              ; held on our region: pad index, -1 = toggle
    cmp/pz  r0
    bt      tw_setkey
    rts
    nop
tw_notours:
    cmp/eq  #0x1e, r0
    bf      tw_orig                 ; held on a stock region
    mov.l   tw_mode, r1
    mov.l   @r1, r0
    cmp/eq  #7, r0
    bf      tw_orig                 ; not the perform screen
    mov.w   tw_c232, r1             ; y in [232, 295) ?
    mov     r6, r2
    sub     r1, r2
    mov     #63, r1
    cmp/hs  r1, r2
    bt      tw_orig
    mov     r5, r2                  ; toggle: x in [18, 86) ?
    add     #-18, r2
    mov     #68, r1
    cmp/hs  r1, r2
    bt      tw_nottoggle
    mov.l   tw_bjvar, r1
    mov.l   @r1, r0
    xor     #1, r0
    mov.l   r0, @r1
    mov.l   tw_region, r1
    mov     #0x20, r0
    rts
    mov.l   r0, @r1
tw_nottoggle:
    mov.l   tw_bjvar, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      tw_orig                 ; hot cue mode: stock behaviour
    mov     r5, r2                  ; pad row: x in [115, 617) ?
    mov     #115, r1
    sub     r1, r2
    mov.w   tw_c502, r1
    cmp/hs  r1, r2
    bt      tw_orig                 ; QUANTIZE, MEMORY etc. stay stock
    mov     r5, r2
    mov.w   tw_c288, r1
    cmp/ge  r1, r2
    bt      tw_ge288
    mov.w   tw_c271, r1
    cmp/ge  r1, r2
    bt      tw_dead
    mov.w   tw_c193, r1
    cmp/ge  r1, r2
    bra     tw_hit
    movt    r3                      ; pad 0 or 1
tw_ge288:
    mov.w   tw_c461, r1
    cmp/ge  r1, r2
    bt      tw_ge461
    mov.w   tw_c444, r1
    cmp/ge  r1, r2
    bt      tw_dead
    mov.w   tw_c366, r1
    cmp/ge  r1, r2
    movt    r3
    bra     tw_hit
    add     #2, r3                  ; pad 2 or 3
tw_ge461:
    mov.w   tw_c539, r1
    cmp/ge  r1, r2
    movt    r3
    add     #4, r3                  ; pad 4 or 5
tw_hit:
    mov     r3, r0
    add     #0x21, r0
    mov.l   tw_region, r1
    mov.l   r0, @r1
    mov     r3, r0
tw_setkey:                          ; r0 = pad index, r7 = raw key buffer
    shll    r0
    mov     r0, r3
    mova    tw_keytab, r0
    add     r3, r0
    mov.b   @r0+, r1
    mov.b   @r0, r2
    extu.b  r1, r0
    mov.b   @(r0,r7), r3
    or      r2, r3
    rts
    mov.b   r3, @(r0,r7)
tw_dead:
    mov.l   tw_region, r1
    mov     #0x1d, r0
    rts
    mov.l   r0, @r1
tw_orig:
    mov.l   tw_origfn, r1
    jmp     @r1
    nop
    .align 4
tw_region:
    .long 0x0c0e75bc
tw_mode:
    .long 0x0ba371d4
tw_bjvar:
    .long VAR_BJ
tw_origfn:
    .long TW_ORIG                   ; stock handler 0x08dd0128 (or the previous mod's wrapper)
tw_keytab:                          ; raw buffer byte, bit (debug names BeatJumpRev/Fwd)
    .byte 0x5e, 0x04                ; << 1  BeatJumpRev1
    .byte 0x5d, 0x80                ; >> 1  BeatJumpFwd1
    .byte 0x5e, 0x02                ; << 2  BeatJumpRev2
    .byte 0x5d, 0x40                ; >> 2  BeatJumpFwd2
    .byte 0x5e, 0x01                ; << 4  BeatJumpRev4
    .byte 0x5d, 0x20                ; >> 4  BeatJumpFwd4
tw_c232:
    .word 232
tw_c502:
    .word 502
tw_c288:
    .word 288
tw_c271:
    .word 271
tw_c193:
    .word 193
tw_c461:
    .word 461
tw_c444:
    .word 444
tw_c366:
    .word 366
tw_c539:
    .word 539
    .align 4

; ---------------------------------------------------------------------------
; ui_wrapper: replaces the perform screen refresh in the mode table.
; Runs the stock refresh, then applies the HOT CUE / BEAT JUMP state using the
; firmware's own GUI calls on stock node indices (the tree is unchanged):
;   container 140 (beat jump pads)  visible = bj
;   A, B, C, REC, CALL and dashes   visible = !bj
;   label node 145 (toggle)         image = TOG0 + 2*bj + pressed
;   pad groups                      state = (loop ? 2 : 0) + pressed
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
    mov.l   @r1, r8                 ; r8 = perform screen object
    tst     r8, r8
    bf      ui_have                 ; ui_ret is now too far for a conditional branch
    bra     ui_ret
    nop
ui_have:
    mov.l   ui_bjvar, r1
    mov.l   @r1, r9                 ; r9 = beat jump mode (0/1)
    mov.l   ui_region, r1
    mov.l   @r1, r10                ; r10 = touch region
    mov.l   ui_getnode, r11
    mov.l   ui_setgroup, r12
    ; beat jump pad row: visible = bj
    mov     r8, r4
    mov.w   ui_idx_bjrow, r5
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r11
    nop
    tst     r0, r0
    bt      ui_s1
    mov     r0, r4
    mov.l   @r4, r1
    mov.l   @(0x14,r1), r1
    mov     r9, r5
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
ui_s1:
    ; normal beat loop row (node 97): force visible = 1. SLIP mode hides 97 and shows
    ; node 140, but 140 now carries the beat jump pads, so keep 97 as the beat loop row.
    mov     r8, r4
    mov.w   ui_idx_bloop, r5
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r11
    nop
    tst     r0, r0
    bt      ui_swap
    mov     r0, r4
    mov.l   @r4, r1
    mov.l   @(0x14,r1), r1
    mov     #1, r5
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
ui_swap:
    ; SLIP beat-loop values: node 97 shows the normal values (1/2..16); when SLIP is
    ; active repaint its six columns with node 140's slip values (1/8,1/4,1/2,1,1/3,3/4).
    ; Only on a change of the slip flag. Table at SWAPTAB: 36 x (idx, norm_img, slip_img).
    mov.l   ui_slipflag, r1
    mov.b   @r1, r0
    extu.b  r0, r0
    mov.l   ui_slipprev, r1
    mov.l   @r1, r2
    cmp/eq  r0, r2
    bt      ui_s2
    mov.l   r0, @r1
    mov     #0, r13
ui_swaploop:
    mov     r13, r0
    mov     #6, r2
    mul.l   r2, r0
    sts     macl, r3
    mov.l   ui_swaptab, r2
    add     r2, r3                  ; r3 -> table entry (idx, norm, slip)
    mov.w   @r3, r5                 ; r5 = node index
    extu.w  r5, r5
    mov.l   ui_slipflag, r1
    mov.b   @r1, r0
    mov     r3, r1
    tst     r0, r0
    bt      ui_usenorm
    add     #4, r1                  ; slip image field
    bra     ui_ld
    nop
ui_usenorm:
    add     #2, r1                  ; normal image field
ui_ld:
    mov.w   @r1, r6
    extu.w  r6, r6
    mov     r8, r4
    mov.l   ui_setimage, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
    add     #1, r13
    mov     r13, r0
    cmp/eq  #36, r0
    bf      ui_swaploop
ui_s2:
    ; hot cue row items: visible = !bj
    mov     #0, r13
ui_hcloop:
    mova    ui_hcidx, r0
    add     r13, r0
    add     r13, r0
    mov.w   @r0, r5
    mov     r8, r4
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r11
    nop
    tst     r0, r0
    bt      ui_hcnext
    mov     r0, r4
    mov.l   @r4, r1
    mov.l   @(0x14,r1), r1
    mov     #1, r5
    sub     r9, r5
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
ui_hcnext:
    add     #1, r13
    mov     r13, r0
    cmp/eq  #HCN, r0
    bf      ui_hcloop
    ; toggle image = TOG0 + 2*bj + pressed
    mov     r10, r0
    cmp/eq  #0x20, r0
    movt    r6
    add     r9, r6
    add     r9, r6
    mov.w   ui_tog0, r1
    add     r1, r6
    mov     r8, r4
    mov.w   ui_idx_label, r5
    mov.l   ui_setimage, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1
    nop
    ; SLIP beat-loop highlight: the stock refresh highlights the ACTIVE row's columns; in SLIP
    ; it updates node 140 (via its own index table) and leaves node 97 stale. Node 97 is our
    ; visible row, so copy each of node 140's six group indices onto node 97. Node 140 group =
    ; 104+7*col, node 97 group = 96-7*col (both left->right). Runs before the pad loop, which
    ; later overwrites node 140's groups with pad states.
    mov.l   ui_slipflag, r1
    mov.b   @r1, r0
    tst     r0, r0
    bt      ui_nohl
    mov     #0, r13
ui_hlloop:
    mov     r13, r0
    mov     #7, r1
    mul.l   r1, r0
    sts     macl, r2                ; r2 = 7*col
    mov     r2, r3
    add     #104, r3                ; node 140 group index
    mov.l   @(0x30,r8), r1          ; screen node array base
    shll2   r3
    add     r3, r1
    mov.l   @r1, r1                 ; node 140 group object
    tst     r1, r1
    bt      ui_hlnext
    add     #0x2c, r1
    mov.b   @r1, r6                 ; r6 = its selected index (stock's slip highlight)
    extu.b  r6, r6
    mov     #96, r5
    sub     r2, r5                  ; node 97 group index
    mov     r8, r4
    mov.l   ui_setgroup, r1
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r1                     ; SetGroupIndex(screen, 96-7*col, node140 index)
    nop
ui_hlnext:
    add     #1, r13
    mov     r13, r0
    cmp/eq  #6, r0
    bf      ui_hlloop
ui_nohl:
    tst     r9, r9
    bt      ui_ret
    ; pad state base while a loop is active: SLIP -> 4 (faded/disabled), else -> 2 (orange,
    ; loop move); no loop -> 0 (normal). In SLIP the beat jump pads are disabled, not moving.
    mov.l   ui_loopvar, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      ui_base0
    mov.l   ui_slipflag, r1
    mov.b   @r1, r0
    tst     r0, r0
    bt      ui_base2
    mov     #4, r13
    bra     ui_padstart
    nop
ui_base2:
    mov     #2, r13
    bra     ui_padstart
    nop
ui_base0:
    mov     #0, r13
ui_padstart:
    mov     #0, r9
ui_padloop:
    mov     r9, r0
    add     #0x21, r0
    cmp/eq  r10, r0
    movt    r6
    add     r13, r6
    mova    ui_padidx, r0
    add     r9, r0
    add     r9, r0
    mov.w   @r0, r5
    mov     r8, r4
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    jsr     @r12
    nop
    add     #1, r9
    mov     r9, r0
    cmp/eq  #6, r0
    bf      ui_padloop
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
    .align 4
ui_origfn:
    .long UI_ORIG                   ; stock refresh 0x08dc217e (or the previous mod's wrapper)
ui_fpmask:
    .long 0xffe7ffff
ui_screen:
    .long 0x0e735fbc
ui_bjvar:
    .long VAR_BJ
ui_region:
    .long 0x0c0e75bc
ui_getnode:
    .long 0x08db57b4
ui_setgroup:
    .long 0x08db5858
ui_setimage:
    .long 0x08db580a
ui_loopvar:
    .long 0x0b6c3d4c
ui_slipflag:
    .long SLIP_FLAG
ui_slipprev:
    .long SLIP_PREV
ui_swaptab:
    .long SWAPTAB
ui_padidx:
    .word P0, P1, P2, P3, P4, P5
    .align 4
ui_hcidx:
    .word H0, H1, H2, H3, H4, H5, H6, H7
ui_idx_bjrow:
    .word IDX_BJROW
ui_idx_bloop:
    .word IDX_BLOOP
ui_idx_label:
    .word IDX_LABEL
ui_tog0:
    .word TOG0
    .align 4
