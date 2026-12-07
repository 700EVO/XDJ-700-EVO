/* entry.S - PHASE METER STACKED: the three hook entries and two helpers.
 *
 * Each entry keeps MACH / MACL (the 700's compiler may hold values in them across a call; GCC code does not keep them)
 * and PR, as the DSP mod's cpudec entries.  The previous hooks' addresses are words build_stacked.py fills in
 * (_st_ui_prev, _st_touch_prev, _st_disp_prev): each entry continues the chain it was put in front of.
 *   st_ui     the MAIN screen refresh (the screen table's main entry): the previous refresh (Beat Jump's ma_ui) with the
 *             registers it was called with, then st_frame(); returns the previous refresh's r0
 *   st_touch  the touch chain head (r4 touching, r5 x, r6 y, r7 the raw key buffer): st_touch_c(r4, r5, r6) = 1 -> rts
 *             (taken), else the previous head with r4..r7 as they came
 *   st_disp   the DbCli loop's dispatcher word (r4 = the request): our message (+8 = 0x434, +0x2c = 'STKD') ->
 *             st_dbcli(r4), r0 = 0; anything else -> the previous dispatcher (Colored Waveforms' db_pre), PR untouched
 *   fpfix     FPSCR.PR / SZ = 0 (as every LINK / GUI cave does before a firmware call); r0 / r1 only
 *   cache_wb  ocbp over [r4, r4 + r5) in 32-byte lines, then synco: the 2D engine reads the slot by DMA (copy-back cache)
 */
        .text
        .align  2

        .global _st_ui
_st_ui:
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   1f,r0
        mov.l   @r0,r0
        jsr     @r0
        nop
        mov.l   r0,@-r15
        mov.l   2f,r0
        jsr     @r0
        nop
        mov.l   @r15+,r0
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        rts
        lds.l   @r15+,mach
        .align  2
1:      .long   _st_ui_prev
2:      .long   _st_frame

        .global _st_touch
_st_touch:
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   3f,r0
        jsr     @r0
        nop
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        lds.l   @r15+,mach
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        tst     r0,r0
        bf/s    5f
        mov.l   @r15+,r4
        mov.l   4f,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
5:      rts
        nop
        .align  2
3:      .long   _st_touch_c
4:      .long   _st_touch_prev

        .global _st_disp
_st_disp:
        mov.l   @(8,r4),r0
        mov.l   6f,r1
        cmp/eq  r1,r0
        bf      9f
        mov.l   @(44,r4),r0
        mov.l   7f,r1
        cmp/eq  r1,r0
        bf      9f
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   8f,r0
        jsr     @r0
        nop
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        lds.l   @r15+,mach
        rts
        mov     #0,r0
9:      mov.l   10f,r0
        mov.l   @r0,r0
        jmp     @r0
        nop
        .align  2
6:      .long   0x434
7:      .long   0x444b5453              /* 'STKD' */
8:      .long   _st_dbcli
10:     .long   _st_disp_prev

        .global _fpfix
_fpfix:
        .word   0x006a                  /* sts fpscr,r0 (as a word: the no-FPU assembler) */
        mov.l   11f,r1
        and     r1,r0
        rts
        .word   0x406a                  /* lds r0,fpscr */
        .align  2
11:     .long   0xffe7ffff

        .global _cache_wb
_cache_wb:
        mov     r4,r0
        mov     #-32,r1
        and     r1,r0                   /* first line */
        add     r4,r5                   /* end */
12:     ocbp    @r0
        add     #32,r0
        cmp/hs  r5,r0
        bf      12b
        rts
        .word   0x00ab                  /* synco (SH-4A) */

        .data
        .align  2
        .global _st_ui_prev, _st_touch_prev, _st_disp_prev
_st_ui_prev:    .long   0
_st_touch_prev: .long   0
_st_disp_prev:  .long   0
