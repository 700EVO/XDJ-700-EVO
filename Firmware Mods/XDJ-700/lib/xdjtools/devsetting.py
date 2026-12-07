"""devsetting.py: our one DEVSETTING.DAT byte writer, ds_write.

ds_write(r4 = player, r5 = slot, r6 = data byte, r7 = value) -> r0 = 1 when the byte went into the device block, else 0.
It is the stock XDJ-700 setter FUN_08cfac26 (= the XDJ-1000MK2's FUN_094454f8) with the byte as a parameter:
  * player == this player's own number -> 0 (the setter's own-number rule, 0x08cfac34..56: settings word 0x0a8be54c,
    [0x98] == 1 || [0] == 0 -> [0x9c] else [0])
  * ready check FUN_08cfaa94(player, slot) == 1 (slot 2..4 usable, the player advertises device settings: row +0x8b bit 7)
  * the target block (player row 0x0a8d0150 + p * 0x11c, USB block +0xd0, SD block +0xf0 for slot 2) must hold the magic
    0x12345678 (wp_set's old guard, kept: the stock setter has none)
  * lock; per-device flag 0x0a8be6a8 + p * 0x3fc + s * 0xa4 + 0xa0 |= 8 (pending: the 0x0a importer keeps the byte);
    block byte = value; unlock
  * request 0x0ba34c7c idle (+0x3c == 0xff, +0 == 0): lock; +0x3c = player, +0x40 = slot; set_flg(*0x0a8bcde8, 0x1000);
    unlock - the settings task then writes the own stick (player 0) or sends packet 0x48 with the block to the peer, whose
    own task writes its stick (stock machinery).
No value clamp (the stock clamp is byte 10's), no log calls (the stock ones are logging only).
Emitted as assembler text; the caller assembles it with its Asm (one copy of the text, here)."""

OWN_TAB = 0x0a8be54c        # settings word: own player number at [0] / [0x9c] (the setter's 0x08cfac78 / 0x08cfae68)
READY = 0x08cfaa94          # FUN_08cfaa94(player, slot) == 1
ROWS = 0x0a8d0150           # player rows (stride 0x11c): USB block +0xd0 (row 0 = live 0x0a8d0220), SD block +0xf0
ROW_STRIDE, USB_BLK, SD_BLK = 0x11c, 0xd0, 0xf0
TABLE = 0x0a8be6a8          # per-device table (+ p * 0x3fc + s * 0xa4, flag word +0xa0)
P_STRIDE, S_STRIDE, FLAGW = 0x3fc, 0xa4, 0xa0
REQ = 0x0ba34c7c            # settings request: +0 busy, +0x3c player (0xff idle), +0x40 slot
FLGID = 0x0a8bcde8          # RAM word: the settings task's event flag id
LOCK, UNLOCK = 0x08cfc160, 0x08cfc186
SETFLG = 0x08e009ac
EVENT = 0x1000
MAGIC = 0x12345678
SETTER = 0x08cfac26


def check_stock(u16, u32):
    """assert the stock setter / ready check still are what ds_write replays (their literal pools)"""
    assert [u16(SETTER + 2 * i) for i in range(6)] == [0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x4f12], "FUN_08cfac26 head"
    assert u32(0x08cfac78) == OWN_TAB and u32(0x08cfae68) == OWN_TAB, "setter own-number literals"
    assert (u32(0x08cfae6c), u32(0x08cfae70), u32(0x08cfae74), u32(0x08cfae84)) == \
        (TABLE, ROWS + SD_BLK + 10, ROWS + USB_BLK + 10, REQ), "setter pool (table, SD / USB byte 10, request)"
    assert u32(0x08cfac80) == ROWS, "ready check's player-row base"
    assert (u32(0x08cfae64), u32(0x08cfae78), u32(0x08cfae88), u32(0x08cfae8c)) == (LOCK, UNLOCK, FLGID, SETFLG)
    assert u16(0x08cfac5c) == 0xbf1a, "bsr FUN_08cfaa94 in the setter"
    assert [u16(READY + 2 * i) for i in range(5)] == [0x4f12, 0xd678, 0xe098, 0x600c, 0x006e], "FUN_08cfaa94 head"


def ds_write_asm(p='dw'):
    """the routine as assembler text; labels: ds_write and <p>_*"""
    return f"""
ds_write:                       ; (r4 player, r5 slot, r6 byte, r7 value) -> r0 = 1 when the byte went into the block
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov r4,r8
    mov r5,r9
    mov r6,r10
    mov r7,r11
    mov.l {p}_own,r1            ; own number -> 0 (FUN_08cfac26 0x08cfac34..56)
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r1),r0
    cmp/eq #1,r0
    bt {p}_alt
    mov.l @r1,r2
    tst r2,r2
    bf {p}_cmp
{p}_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r1),r2
{p}_cmp:
    cmp/eq r8,r2
    bf {p}_rdy
    mov #0,r8
{p}_rdy:
    mov r8,r4
    mov.l {p}_ready,r1
    jsr @r1                     ; FUN_08cfaa94(player, slot) == 1: device settings usable
    mov r9,r5
    cmp/eq #1,r0
    bf {p}_no
    mov.w {p}_rowsz,r12         ; the block: row p + (slot 2 ? SD : USB)
    mul.l r8,r12
    sts macl,r12
    mov.l {p}_rows,r1
    add r1,r12
    mov r9,r0
    cmp/eq #2,r0
    mov.w {p}_usb,r0
    bf {p}_blk
    mov.w {p}_sd,r0
{p}_blk:
    add r0,r12
    mov.l @r12,r0
    mov.l {p}_magic,r1
    cmp/eq r1,r0
    bf {p}_no                   ; no block loaded
    mov.l {p}_lock,r1
    jsr @r1
    nop
    mov r0,r13
    mov.w {p}_pstr,r1           ; flag word: table + p * 0x3fc + s * 0xa4 + 0xa0
    mul.l r8,r1
    sts macl,r2
    mov #-92,r1
    extu.b r1,r1
    mul.l r9,r1
    sts macl,r1
    add r1,r2
    mov.l {p}_table,r1
    add r1,r2
    mov #-96,r0
    extu.b r0,r0
    add r0,r2
    mov.l @r2,r0
    or #8,r0
    mov.l r0,@r2                ; pending (the 0x0a importer keeps the block byte)
    mov r12,r0
    add r10,r0
    mov r11,r1
    mov.b r1,@r0                ; the block byte
    mov.l {p}_unlock,r1
    jsr @r1
    mov r13,r4
    mov.l {p}_req,r1            ; request idle: post (player, slot), wake the settings task
    mov.l @(60,r1),r0
    mov.w {p}_ff,r2
    cmp/eq r2,r0
    bf {p}_yes
    mov.l @r1,r0
    tst r0,r0
    bf {p}_yes
    mov.l {p}_lock,r1
    jsr @r1
    nop
    mov r0,r13
    mov.l {p}_req,r1
    mov.l r8,@(60,r1)           ; +0x3c = player
    add #4,r1
    mov.l r9,@(60,r1)           ; +0x40 = slot
    mov.l {p}_flgid,r4
    mov.l @r4,r4
    mov.w {p}_evt,r5
    mov.l {p}_setflg,r1
    jsr @r1
    nop
    mov.l {p}_unlock,r1
    jsr @r1
    mov r13,r4
{p}_yes:
    bra {p}_out
    mov #1,r0
{p}_no:
    mov #0,r0
{p}_out:
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
.align 2
{p}_rowsz:
    .word {ROW_STRIDE:#x}
{p}_usb:
    .word {USB_BLK:#x}
{p}_sd:
    .word {SD_BLK:#x}
{p}_pstr:
    .word {P_STRIDE:#x}
{p}_ff:
    .word 0xff
{p}_evt:
    .word {EVENT:#x}
.align 4
{p}_own:
    .long {OWN_TAB:#x}
{p}_ready:
    .long {READY:#x}
{p}_rows:
    .long {ROWS:#x}
{p}_magic:
    .long {MAGIC:#x}
{p}_lock:
    .long {LOCK:#x}
{p}_unlock:
    .long {UNLOCK:#x}
{p}_table:
    .long {TABLE:#x}
{p}_req:
    .long {REQ:#x}
{p}_flgid:
    .long {FLGID:#x}
{p}_setflg:
    .long {SETFLG:#x}
"""
