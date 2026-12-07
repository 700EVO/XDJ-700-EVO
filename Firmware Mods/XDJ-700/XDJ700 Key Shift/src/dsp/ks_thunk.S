/* ks_thunk.S - the puller's SPEED load at its hop start (0xc001cc34: `ldw .D2T2 *+b14(316),b6`) becomes
   `callp .S2 ks_speed_thunk,b3`: b6 = ks_speed(). Every caller-saved register is dead there (the puller has just made a
   call itself, 0xc001cb80); b3 is the return address (0xc001cc38), the puller keeps its own on its stack. */
        .text
        .global ks_speed_thunk
        .type   ks_speed_thunk, @function
ks_speed_thunk:
        stw     .d2t2   b3, *b15--[2]
        callp   .s2     ks_speed, b3
        ldw     .d2t2   *++b15[2], b3
        nop     4
        mv      .l2x    a4, b6
||      b       .s2     b3
        nop     5
        .size   ks_speed_thunk, . - ks_speed_thunk
