/* sh4rt.S - the GCC special functions the decoder calls (the sh-elf toolchain here has no libgcc).  Their contracts
 * are GCC's (sh.md / sh-mem.cc), narrower than a normal call:
 *   __udivsi3 (-mdiv=call-div1)  r0 = r4 / r5 unsigned; may change r1, r4, T, PR only
 *   __movmem_i4_even / _odd      copy 8 * (r6 + 1) (+ 4 for _odd) bytes from r5 to r4, word aligned; may change r0..r6,
 *                                T, PR
 * The division is the SH manual's 32 / 32 sequence: r1 = 0, then 32 times rotcl (dividend) + div1 (divisor). */
        .text
        .align  2
        .global ___udivsi3
___udivsi3:
        mov     #0,r1
        div0u
        .rept   32
        rotcl   r4
        div1    r5,r1
        .endr
        rotcl   r4
        rts
        mov     r4,r0

        .global ___movmem_i4_odd
___movmem_i4_odd:
        mov.l   @r5+,r0
        mov.l   r0,@r4
        add     #4,r4
        .global ___movmem_i4_even
___movmem_i4_even:
        add     #1,r6
1:      mov.l   @r5+,r0
        mov.l   @r5+,r1
        mov.l   r0,@r4
        mov.l   r1,@(4,r4)
        dt      r6
        bf/s    1b
        add     #8,r4
        rts
        nop
