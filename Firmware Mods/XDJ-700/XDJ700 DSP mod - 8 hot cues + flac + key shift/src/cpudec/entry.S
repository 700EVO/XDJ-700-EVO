/* entry.S - the engine's vfs calls into sh4glue.c, and the stack switch for decoding.
 *
 * e_*: the literal words of the engine's calls point here (build_cpudec.py).  Each keeps MACH / MACL (the 700's
 * compiler may hold values in them across a call; GCC code and libgcc do not keep them) and PR, re-pushes the
 * caller's stack arguments for the C function, and returns its r0.
 * run_on(top, fn, arg, busy): fn(arg) on the stack that ends at top, if `busy` (one byte per stack, TAS.B) was free
 * -> 1; else nothing -> 0.  r14 (callee-saved in both conventions) holds the caller's stack meanwhile.
 */
        .text
        .align  2

        .macro  ENTRY0 name, cfn                /* up to 4 register arguments */
        .global \name
\name:
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   1f,r0
        jsr     @r0
        nop
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        rts
        lds.l   @r15+,mach
        .align  2
1:      .long   \cfn
        .endm

        ENTRY0  _e_fclose, _c_fclose
        ENTRY0  _e_fseek, _c_fseek
        ENTRY0  _e_ftell, _c_ftell
        ENTRY0  _e_feof, _c_feof
        ENTRY0  _e_flen, _c_flen
        ENTRY0  _e_msgcp, _c_msgcp

/* fread(buf, size, n, f, ref): ref on the caller's stack */
        .global _e_fread
_e_fread:
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   @(12,r15),r0
        mov.l   r0,@-r15
        mov.l   1f,r0
        jsr     @r0
        nop
        add     #4,r15
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        rts
        lds.l   @r15+,mach
        .align  2
1:      .long   _c_fread

/* fopen(ref, a, b, c, d, e): d and e on the caller's stack */
        .global _e_fopen
_e_fopen:
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   @(16,r15),r0
        mov.l   r0,@-r15
        mov.l   @(16,r15),r0
        mov.l   r0,@-r15
        mov.l   1f,r0
        jsr     @r0
        nop
        add     #8,r15
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        rts
        lds.l   @r15+,mach
        .align  2
1:      .long   _c_fopen

        .global _run_on
_run_on:
        tas.b   @r7
        bf      2f
        mov.l   r14,@-r15
        sts.l   pr,@-r15
        mov     r15,r14
        mov     r4,r15
        mov.l   r7,@-r15
        jsr     @r5
        mov     r6,r4
        mov.l   @r15,r7
        mov     #0,r0
        mov.b   r0,@r7
        mov     r14,r15
        lds.l   @r15+,pr
        mov.l   @r15+,r14
        rts
        mov     #1,r0
2:      rts
        mov     #0,r0

/* the engine's stream-open switch (0x0801dcf8: 11 WAV, 12 AIFF, 1 MP3, 2/3/4 MP4, 6 ALAC (MP4), 5 FLAC on +8, a
 * record the 700 deck fills, not the message): a 10-byte head at 0x0801dd02 (build_cpudec.py TYPE_HEAD) jumps here.
 * Its five instructions, then a FLAC request (5) becomes an AIFF one (12) in the record (ALAC, 6, stays: the engine refuses it); back at
 * 0x0801dd0c, where the switch reads it.  r0 / r2 are free there (both set before use). */
#ifndef TYPE_K                          /* the moved `mov #k,r2` and the return address: route B's MK2 copy */
#define TYPE_K   -4
#define TYPE_RET 0x0801dd0c
#endif
        .global _e_type
_e_type:
        mov.l   @(4,r5),r6
        mov     #TYPE_K,r2
        extu.b  r2,r2
        mov     r4,r14
        mov     r4,r12
        mov.l   @(8,r6),r0
        cmp/eq  #5,r0
        bf      1f
        mov     #12,r0
        mov.l   r0,@(8,r6)
1:      mov.l   2f,r0
        jmp     @r0
        nop
        .align  2
2:      .long   TYPE_RET
