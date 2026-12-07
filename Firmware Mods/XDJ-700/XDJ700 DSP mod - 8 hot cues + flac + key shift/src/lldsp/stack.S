/* stack.S - int fm_on_stack(int (*fn)(int, int, int), int a, int b, int c, void *top)
 *
 * Calls fn(a, b, c) on the stack that ends at `top` (8-aligned) and returns its result.  The module runs every decode
 * this way: the 700 DSP program's stack is 3 KB (0x11804f00..0x11805afc, filled with 0xdeadbeef, live code right
 * below it) and a libFLAC frame decode needs more (read_frame_ alone has a 3.6 KB frame).
 * The old stack pointer and return address are kept in the top 8 bytes of the new stack; the call starts with B15 64
 * bytes below the top.  Interrupts stay enabled: B15 changes in one instruction each way (from the old stack straight
 * to top-64 and back), so at every instruction it points into a valid stack with the saved words above it, and an
 * interrupt during the call pushes onto the module's stack below them.  (Moving B15 to `top` and then
 * subtracting would not do: an interrupt in between would push over the saved stack pointer - a rare DSP fault after a
 * module call.)
 * In: A4 fn, B4 a, A6 b, B6 c, A8 top.  Uses only caller-saved registers (A0, A4, A6, B0, B3, B4) besides B15.
 */
        .section .text.fm_on_stack,"ax",@progbits
        .global fm_on_stack
        .type   fm_on_stack, @function
fm_on_stack:
        stw     .d1t2   b15, *-a8(8)
        stw     .d1t2   b3, *-a8(4)
        mv      .l2x    a8, b0
        addk    .s2     -64, b0
        mv      .l1     a4, a0
        mv      .l2     b0, b15
        mv      .l1x    b4, a4
        mv      .l2x    a6, b4
        mv      .l1x    b6, a6
        b       .s2x    a0
        mvkl    .s2     1f, b3
        mvkh    .s2     1f, b3
        nop     3
1:      ldw     .d2t2   *+b15(60), b3
        ldw     .d2t2   *+b15(56), b15
        nop     4
        b       .s2     b3
        nop     5
        .size   fm_on_stack, . - fm_on_stack
