"""ms_engine.py: the one MY SETTINGS engine of the XDJ-700 mods, modelled on the XDJ-1000MK2's.

BROWSE > MENU > MY SETTINGS keeps LOAD, SAVE, BACKGROUND COLOR (stock) and gets our rows (WAVEFORM COLOR, PLAYHEAD POSITION,
PHASE METER TYPE in Combined).  ONE engine owns the popup's three pool words (installed once, by the last stage of a
build; the stages do not chain hooks), table-driven like the MK2's id-driven engine
(FUN_092b59f8 main list, FUN_092b66b0 select, FUN_092b3de8 sub-list; map in XDJ700 Tweaks/docs/MYSETTINGS_ENGINE.md):

  pool word   hook       MK2 counterpart
  0x08b8afe8  ms_show    FUN_092b59f8's row writes: each table row appended {style, attr 1, 0, label}, then the stock
                         show.  With GREY_MK2=1 (default) a DEVSETTING row (WAVEFORM COLOR, PLAYHEAD) gets
                         attr 0x463 (greyed) when the MK2's 0x304 rule fails (ms_devok), and ms_push ignores a push on
                         it; PHASE METER TYPE never greys.  GREY_MK2=0: no row greyed; either way an unusable PEER
                         target is a silent no-op at the pick (ms_push)
  0x08b91828  ms_push    FUN_092b66b0: depth 0 on one of our rows -> open = its sub-list id (the MK2's 0x1000 for
                         WAVEFORM COLOR), target (tp, ts) = the browsed device (ms_target = FUN_08b8c320, the MK2's
                         getSelPlayerAndDevice, own number -> 0; a LINK player's USB / SD = PEER, its other devices = PEER with ts 0 (never usable), rekordbox on a
                         computer / nothing selected = OWN), then the
                         stock BACKGROUND COLOR entry (0x69fc = 1, refresh, 0x6a04 / 0x6a00 = row); depth 1 with open ->
                         option i = L[1] + row: OWN = the row's setter(vals[i]) (message 0x7b when it returns 1 and the row
                         asks for it); PEER = the stock setter FUN_08cfac26 (byte 10) or ds_write (other bytes) on the
                         browsed player's stick (MK2: FUN_094454f8(p, s, v)), message 0x7b when the request was idle -
                         only when the peer is usable: a USB / SD slot, ready (FUN_08cfaa94 == 1), its block broadcast
                         (magic), its address known (FUN_08cf44ec's table word != 0) and the settings request idle;
                         otherwise nothing (no write, no post, so no 15 s wait, no message); then the stock option tail (0x6a04 = 0x69fc = 0x6a00 = 0, refresh)
  0x08b998d0  ms_build   FUN_092b3de8: while one of our sub-lists is open, its options with the current one ticked (0x5e):
                         OWN = the row's getter, PEER = the browsed block's byte (mirror row tp) in the row's stick codes
                         (the row's default option when the code is unknown or no block is loaded)
Anything else goes to the stock function.  A row whose dbyte is 0xff (PHASE METER TYPE: a MY SETTINGS player value) is
always OWN; it reaches a stick through MY SETTINGS SAVE (stock, already targets the browsed device).

Row record (0x2c bytes, 4-aligned; byte fields first for the short mov.b displacements):
  +0 u8 n  +1 u8 flags (bit 0: message when set() returns 1; bits 4..6: the PEER default option)  +2 u8 dbyte (0xff =
  player setting)  +3 u8 pkind (0 none, 1 stock setter FUN_08cfac26, 2 ds_write)  +4 u16 id (0x304..)  +6 u16 sub
  (sub-list id; option k = sub + 1 + k)  +8 label  +0xc title  +0x10 opts (n pointers)  +0x14 vals (n bytes: getter /
  setter codes)  +0x18 / +0x1c label0 (the label's first 8 bytes: the identity guard)  +0x20 get  +0x24 set  +0x28 pcodes
  (n bytes: the stick codes, or 0)
Engine state ME at the page start (its own 32-byte line; the code starts at +0x20): +0 u8 first (our first row's popup
index, 0xff none) +1 u8 count +2 u16 open (sub-list id, 0 none) +4 u8 tp (0 = OWN) +5 u8 ts.
Text only: the caller assembles it with its xdjtools Asm and installs it with install()."""
import struct
from collections import namedtuple

B = 0x08000000
POOL_SHOW, SHOW = 0x08b8afe8, 0x08dcb850       # main list shown: (*[0x08b8afe8])(1), r14 = L, r11 = row style
POOL_PUSH, PUSH = 0x08b91828, 0x08b8ca40       # FUN_08b8ca40(ctx, p2, p3): push in a browse popup
POOL_BUILD, BUILD = 0x08b998d0, 0x08b8a9f0     # FUN_08b8a9f0(ctx, p2, p3): the MY SETTINGS builder
REFRESH = 0x08b93862                           # re-render (runs the builder); with the state cleared it closes the popup
CLEAR = 0x08b8bf28                             # FUN_08b8bf28(ctx): empties L
ROWSET = 0x08b8bfb0                            # FUN_08b8bfb0(slot, style, attr, 0, [sp] = text)
FINISH = 0x08b8bb6a                            # FUN_08b8bb6a(ctx, p2, p3): draws L
STRCPY = 0x08dfb0c4                            # UTF-16 copy
MESSAGE = 0x08cfc2a2                           # FUN_08cfc2a2(id, ms)
MSG_SAVED, MSG_MS = 0x7b, 5000                 # "Your settings have been saved to USB/SD."
GETSEL = 0x08b8c320                            # FUN_08b8c320(ctx, &player, &slot) = MK2 FUN_092b5d90 getSelPlayerAndDevice
READY, SETTER = 0x08cfaa94, 0x08cfac26
ADDR = 0x08cf44ec                              # FUN_08cf44ec(p) = *(TABLE + p * 0x3fc): the peer's address (0 = none);
                                               # the 0x48 sender FUN_08d9a36c sends nothing (no 15 s wait) without it
TABLE, P_STRIDE = 0x0a8be6a8, 0x3fc
OWN_TAB, ROWS_BASE, REQ, MAGIC = 0x0a8be54c, 0x0a8d0150, 0x0ba34c7c, 0x12345678
LIST, ST_MODE, ST_ITEM = 0x1a980, 0x6998, 0x6970
ST_SUB, ST_ROWB, ST_PARENT = 0x69fc, 0x6a00, 0x6a04
P3_ROW, P3_OPEN = 0x78, 0x7c
ATTR_SUB = 1
REC = 0x2c
# GREY_MK2=1 (default): a
# DEVSETTING row (pkind != 0: WAVEFORM COLOR, PLAYHEAD POSITION) greys as the XDJ-1000MK2 greys its WAVEFORM COLOR row
# 0x304 in FUN_092b59f8 (attr 0x463, the stock 700's own greyed-row value, LOAD while playing), and a push on a greyed
# row of ours does nothing (MK2: the popup stays, no sub-list); PHASE METER TYPE (a player value) never greys.
# PLAYHEAD POSITION has no MK2 row: the CDJ-3000 greys its WAVEFORM CURRENT POSITION exactly with WAVEFORM COLOR (its
# SHORTCUT "media" group). GREY_MK2=0: no row greyed.
import os as _os
GREY = _os.environ.get('GREY_MK2', '1') != '0'
ATTR_GREY = 0x463
MEDIA_REC = 0x0a8be6b4                         # FUN_08cf490a(p, s) = MEDIA_REC + p * 0x3fc + s * 0xa4 (MK2 FUN_0943ebdc:
                                               # 0x0c7a49e0 + p * 0x414 + s * 0xa8; the same fields below 0x80)
M_STRIDE, M_FLAG = 0xa4, 0x7e                  # +0x7e = 1: the media's library is usable (the MK2 has 1 on a
                                               # rekordbox stick); the 700's FUN_08cf4e7e reads +0x7f as the MK2's
LINK_TOP, LINK_ITEM = 0x10c7c, 0x64ca          # the LINK side's list: kind byte of item (top + cursor) (MK2 0x1a82c /
                                               # 0x1a830 / 0x665a, stride 0x18 -> 0x14: the stock LOAD / SAVE twin reads
                                               # 0x10c80 / 0x64c8 / 0x14 where the MK2 reads 0x1a830 / 0x6658 / 0x18)
ME_INIT = bytes([0xff, 0, 0, 0, 0, 3]) + bytes(0x20 - 6)
CODE_OFF = 0x20

Row = namedtuple('Row', 'id sub label title opts vals get set msg dbyte pkind pcodes pdef')
# opts: list of str (our UTF-16 text) or int (a stock UTF-16 string's address); vals / pcodes: lists of byte values;
# pdef: the option ticked for a PEER whose byte is unknown / not loaded (WAVEFORM COLOR MONO = the stick's BLUE, PLAYHEAD CENTER)


def utf16z(s):
    return b''.join(struct.pack('<H', {'[': 0xfffa, ']': 0xfffb}.get(ch, ord(ch))) for ch in s) + b'\0\0'


def label0(s):
    return struct.unpack_from('<II', utf16z(s))


STOCK_LABELS = ('[LOAD]', '[SAVE]', '[BACKGROUND COLOR]')


def check_rows(rows):
    assert 1 <= len(rows) <= 4, len(rows)
    l0 = [label0(r.label) for r in rows] + [label0(s) for s in STOCK_LABELS]
    assert len(set(l0)) == len(l0), "row labels' first 8 bytes not unique"
    assert len({r.id for r in rows}) == len(rows) and len({r.sub for r in rows}) == len(rows) and all(r.sub for r in rows)
    for r in rows:
        n = len(r.opts)
        assert 1 <= n <= 7 and len(r.vals) == n and len(set(r.vals)) == n and 0 <= r.pdef < n
        assert r.pkind in (0, 1, 2) and (r.pkind == 0) == (r.dbyte == 0xff) and 0 <= r.dbyte <= 0xff
        assert (r.pcodes is None) == (r.pkind == 0) and (r.pcodes is None or len(r.pcodes) == n and len(set(r.pcodes)) == n)
        assert r.pkind != 1 or r.dbyte == 10, "the stock setter writes byte 10 only"
        assert r.dbyte == 0xff or r.dbyte < 0x20, "a DEVSETTING data byte lies in the 32-byte block"


def _bytes(b):
    return ', '.join(str(x) for x in b)


def engine_asm(rows, ds_write=None):
    """assembler text for the engine (ME at the page start is NOT in it: write ME_INIT there, assemble at page + 0x20)"""
    check_rows(rows)
    assert ds_write or all(r.pkind != 2 for r in rows), "a ds_write row needs ds_write's address"
    n = len(rows)
    t = f"""
; ================================================================== ms_show (pool 0x08b8afe8; MK2 FUN_092b59f8's row writes)
ms_show:                        ; r4 = 1, r14 = L (count stored), r11 = row style; ends in the stock show
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r12,@-r15
    mov.l r4,@-r15
    mov.l K_me,r8
    mov #0,r0
    mov.b r0,@(1,r8)            ; count = 0
    mov.w r0,@(2,r8)            ; open = 0: the main list is up
    mov.b r0,@(4,r8)            ; tp = OWN
    mov #-1,r0
    mov.b r0,@r8                ; first = none
    mov.l @r14,r9               ; n = the stock rows (LOAD, SAVE [, BACKGROUND COLOR])
    mov #6,r0
    cmp/hi r0,r9
    bt sh_out                   ; popup full (7 rows)
    mov r9,r0
    mov.b r0,@r8                ; first = n
    mov.l K_rows,r10
    mov #0,r12                  ; k
sh_row:
    mov #6,r0
    cmp/hi r0,r9
    bt sh_done                  ; full
    mov.w K_rowsz,r3
    mul.l r9,r3
    sts macl,r3
    mov.w K_row0,r0
    add r0,r3
    add r14,r3                  ; slot = L + 0x118 + n * 0x10c
    mov.l r11,@r3               ; style, as the stock rows
    mov #{ATTR_SUB},r1
    mov.l r1,@(4,r3)            ; attr 1 = a row with a sub-list (as BACKGROUND COLOR); never greyed
    mov #0,r0
    mov.l r0,@(8,r3)
    mov r3,r4
    add #12,r4
    mov.l @(8,r10),r5           ; the label
    mov.l K_strcpy,r1
    jsr @r1
    nop
    add #1,r9
    add #1,r12
    add #{REC},r10
    mov #{n},r0
    cmp/eq r0,r12
    bf sh_row
sh_done:
    mov.l r9,@r14               ; count
    mov.b @r8,r0
    extu.b r0,r0
    mov r9,r1
    sub r0,r1
    mov r1,r0
    mov.b r0,@(1,r8)            ; rows appended
sh_out:
    mov.l @r15+,r4
    mov.l @r15+,r12
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    mov.l K_show,r1
    jmp @r1
    nop
.align 2
K_rowsz:
    .word 0x10c
K_row0:
    .word 0x118
.align 4
K_me:
    .long ME
K_rows:
    .long MS_ROWS
K_strcpy:
    .long {STRCPY:#x}
K_show:
    .long {SHOW:#x}

; ---- ms_target(r4 = ctx): ME tp / ts = the browsed device (MK2 FUN_092b5d90); keeps r8..r14
ms_target:
    sts.l pr,@-r15
    mov #0,r1
    mov.l r1,@-r15              ; slot
    mov.l r1,@-r15              ; player
    mov.l @(4,r4),r0            ; the item (FUN_08b8c320 dereferences it unchecked)
    shll2 r0
    add r4,r0
    mov.l T_item,r1
    mov.l @(r0,r1),r0
    tst r0,r0
    bt tg_own
    mov r15,r5
    mov r15,r6
    add #4,r6
    mov.l T_getsel,r1
    jsr @r1                     ; FUN_08b8c320(ctx, &player, &slot)
    nop
    mov.l @r15,r4
    mov.l @(4,r15),r5
    mov.l T_own,r1              ; own number -> OWN (FUN_08cfac26's rule)
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r1),r0
    cmp/eq #1,r0
    bt tg_alt
    mov.l @r1,r2
    tst r2,r2
    bf tg_cmp
tg_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r1),r2
tg_cmp:
    cmp/eq r4,r2
    bt tg_own
    tst r4,r4
    bt tg_own
    mov #17,r0
    cmp/hs r0,r4
    bt tg_own                   ; >= 0x11: rekordbox on a computer (OWN fallback)
    mov r5,r0
    cmp/eq #3,r0
    bt tg_peer
    cmp/eq #2,r0
    bt tg_peer
    mov #0,r5                   ; a LINK player's other device (CD, ...): a PEER without a stick, ts 0 = never usable
tg_peer:                        ; a LINK player's USB (3) / SD (2)
    mov.l T_me,r1
    mov r4,r0
    mov.b r0,@(4,r1)
    mov r5,r0
    bra tg_out
    mov.b r0,@(5,r1)
tg_own:
    mov.l T_me,r1
    mov #0,r0
    mov.b r0,@(4,r1)
    mov #3,r0
    mov.b r0,@(5,r1)
tg_out:
    add #8,r15
    lds.l @r15+,pr
    rts
    nop

; ---- ms_tps: r4 = tp, r5 = ts (leaf, r0 / r1)
ms_tps:
    mov.l T_me,r1
    mov.b @(4,r1),r0
    extu.b r0,r4
    mov.b @(5,r1),r0
    rts
    extu.b r0,r5

; ---- ms_block(r4 player, r5 slot) -> r0 = the device block in the player rows (leaf, r0 / r1)
ms_block:
    mov.w T_rowsz,r1
    mul.l r4,r1
    sts macl,r1
    mov.l T_prow,r0
    add r0,r1
    mov r5,r0
    cmp/eq #2,r0
    mov.w T_usb,r0
    bf bk_usb
    mov.w T_sd,r0
bk_usb:
    rts
    add r1,r0
.align 2
T_rowsz:
    .word 0x11c
T_usb:
    .word 0xd0
T_sd:
    .word 0xf0
.align 4
T_me:
    .long ME
T_item:
    .long {ST_ITEM:#x}
T_getsel:
    .long {GETSEL:#x}
T_own:
    .long {OWN_TAB:#x}
T_prow:
    .long {ROWS_BASE:#x}

; ================================================================== ms_push (pool 0x08b91828; MK2 FUN_092b66b0)
ms_push:                        ; = FUN_08b8ca40(r4 = ctx, r5 = p2, r6 = p3)
    mov.l @r4,r0
    cmp/eq #2,r0
    bf mp_stock                 ; not a MY SETTINGS popup
    mov.l @(4,r4),r0
    shll2 r0
    add r4,r0
    mov.l P_mode,r1
    mov.l @(r0,r1),r0
    mov #2,r1
    cmp/hs r1,r0
    bt mp_stock                 ; not its top level
    mov.l P_me,r2
    mov.l P_sub,r0
    mov.l @(r0,r4),r1           ; depth (ctx+0x69fc)
    mov #{P3_ROW},r0
    mov.w @(r0,r6),r3
    extu.w r3,r3                ; the pushed row
    tst r1,r1
    bf mp_depth
    mov.b @r2,r0                ; depth 0: k = row - first, unsigned k < count
    extu.b r0,r0
    mov r3,r7
    sub r0,r7
    mov.b @(1,r2),r0
    extu.b r0,r0
    cmp/hs r0,r7
    bt mp_notours
    mov #{REC},r0
    mul.l r7,r0
    sts macl,r7
    mov.l P_rows,r0
    add r0,r7                   ; its record
    mov.w P_rowsz,r0
    mul.l r3,r0
    sts macl,r1
    mov.w P_text0,r0
    add r0,r1
    mov.l P_list,r0
    add r0,r1
    add r4,r1                   ; text = L + 0x118 + row * 0x10c + 12
    mov.l @r1,r0                ; ... is our label (an index from an older list cannot claim another popup's row)
    mov.l @(24,r7),r2
    cmp/eq r2,r0
    bf mp_notours
    mov.l @(4,r1),r0
    mov.l @(28,r7),r2
    cmp/eq r2,r0
    bf mp_notours
    mov.l P_me,r2
    mov.w @(6,r7),r0
    mov.w r0,@(2,r2)            ; open = the row's sub-list id
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov r4,r8
    mov r5,r10
    mov r6,r11
    mov r3,r9
    bsr ms_target               ; tp / ts before the refresh (it runs the builder at once)
    nop
    mov.l P_sub,r0              ; the stock BACKGROUND COLOR entry
    mov #1,r1
    mov.l r1,@(r0,r8)           ; 0x69fc = 1
    mov r8,r4
    mov r10,r5
    mov r11,r6
    mov.l P_refresh,r1
    jsr @r1
    nop
    mov.l P_sub,r0
    add #8,r0
    mov.l r9,@(r0,r8)           ; 0x6a04 = parent row
    add #-4,r0
    mov.b r9,@(r0,r8)           ; 0x6a00 = row
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    mov #0,r0
mp_notours:
    mov.l P_me,r2
    mov #0,r0
    mov.w r0,@(2,r2)            ; a stock row: none of ours is (going to be) open
mp_stock:
    mov.l P_push,r1
    jmp @r1
    nop
mp_depth:
    mov r1,r0
    cmp/eq #1,r0
    bf mp_stock                 ; another depth: stock, open kept
    mov.w @(2,r2),r0
    extu.w r0,r0
    tst r0,r0
    bt mp_stock                 ; the BACKGROUND COLOR list
    mov r0,r1
    mov.l P_rows,r7
    mov #{n},r2
mp_find:
    mov.w @(6,r7),r0
    extu.w r0,r0
    cmp/eq r1,r0
    bt mp_found
    add #{REC},r7
    dt r2
    bf mp_find
    bra mp_close                ; no row has it (cannot happen): close without a set
    nop
mp_found:
    mov.l P_list,r0             ; option i = list top (L[1]) + row
    add #4,r0
    mov.l @(r0,r4),r0
    add r0,r3
    mov.b @r7,r0
    extu.b r0,r0
    cmp/hs r0,r3
    bt mp_close                 ; no such option
    bra mp_pick
    nop
.align 2
P_rowsz:
    .word 0x10c
P_text0:
    .word 0x124
.align 4
P_me:
    .long ME
P_mode:
    .long {ST_MODE:#x}
P_sub:
    .long {ST_SUB:#x}
P_rows:
    .long MS_ROWS
P_list:
    .long {LIST:#x}
P_refresh:
    .long {REFRESH:#x}
P_push:
    .long {PUSH:#x}

mp_pick:                        ; r4 ctx, r5 p2, r6 p3, r7 record, r3 option i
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
    mov r3,r12
    mov.l Q_me,r1
    mov.b @(4,r1),r0
    tst r0,r0
    bt mp_own                   ; OWN target
    mov.b @(2,r11),r0
    cmp/eq #-1,r0
    bt mp_own                   ; a player setting
    mov.b @(5,r1),r0
    tst r0,r0
    bt mp_done                  ; ts 0: the peer's device has no stick (silent no-op)
    bsr ms_tps                  ; PEER (MK2 0x092b6c8c: setter(p, s, v), message): usable device ...
    nop
    mov.l Q_ready,r1
    jsr @r1
    nop
    cmp/eq #1,r0
    bf mp_done
    bsr ms_tps
    nop
    bsr ms_block                ; ... with its block loaded
    nop
    mov.l @r0,r0
    mov.l Q_magic,r1
    cmp/eq r1,r0
    bf mp_done
    bsr ms_tps                  ; ... and its address known (FUN_08cf44ec: TABLE + p * 0x3fc; without it the 0x48
    nop                         ; sender skips the request: no write, no wait, no message here either)
    mov.w Q_pstr,r0
    mul.l r4,r0
    sts macl,r0
    mov.l Q_tab,r1
    mov.l @(r0,r1),r0
    tst r0,r0
    bt mp_done
    mov.l Q_req,r1              ; ... and the settings request idle: busy, the stock setter would only mark the
    mov.l @(60,r1),r0           ; byte pending (bit 8, mirror byte changed) without a post, so the peer's block
    mov.w Q_ff,r2               ; stops refreshing with a value its stick never got: a silent no-op instead
    cmp/eq r2,r0                ; (the MK2 writes + shows the message there)
    bf mp_done
    mov.l @r1,r0
    tst r0,r0
    bf mp_done
    bsr ms_tps
    nop
    mov.l @(40,r11),r1
    mov r12,r0
    mov.b @(r0,r1),r6
    extu.b r6,r6                ; option i's stick code
    mov.b @(3,r11),r0
    cmp/eq #1,r0
    bf mp_pk2
    mov.l Q_setter,r1
    jsr @r1                     ; FUN_08cfac26(p, s, code): flag, block byte 10, post -> packet 0x48 to the peer
    nop
    bra mp_pmsg
    nop
mp_pk2:
    mov r6,r7
    mov.b @(2,r11),r0
    extu.b r0,r6
    mov.l Q_dsw,r1
    jsr @r1                     ; ds_write(p, s, byte, code)
    nop
mp_pmsg:
    bra mp_msg                  ; idle: the setter posted (packet 0x48)
    nop
mp_own:
    mov.l @(20,r11),r1          ; vals
    mov r12,r0
    mov.b @(r0,r1),r4
    extu.b r4,r4
    mov r9,r5
    mov r10,r6
    mov.l @(36,r11),r1
    jsr @r1                     ; the row's setter: r0 = 1 when it went to the stick
    nop
    tst r0,r0
    bt mp_done
    mov.b @(1,r11),r0
    tst #1,r0
    bt mp_done
mp_msg:
    mov.w Q_ms,r5
    mov.l Q_msg,r1
    jsr @r1                     ; "Your settings have been saved to USB/SD."
    mov #{MSG_SAVED},r4
mp_done:
    mov r8,r4
    mov r9,r5
    mov r10,r6
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
mp_close:                       ; the stock option tail: open = 0x6a04 = 0x69fc = 0x6a00 = 0, re-render (closes)
    mov.l Q_me,r1
    mov #0,r0
    mov.w r0,@(2,r1)
    mov.l Q_sub,r0
    mov #0,r1
    mov.l r1,@(r0,r4)
    add #8,r0
    mov.l r1,@(r0,r4)
    add #-4,r0
    mov.b r1,@(r0,r4)
    sts.l pr,@-r15
    mov.l Q_refresh,r1
    jsr @r1
    nop
    lds.l @r15+,pr
    rts
    mov #0,r0
.align 2
Q_ms:
    .word {MSG_MS}
Q_ff:
    .word 0xff
Q_pstr:
    .word {P_STRIDE:#x}
.align 4
Q_me:
    .long ME
Q_sub:
    .long {ST_SUB:#x}
Q_refresh:
    .long {REFRESH:#x}
Q_msg:
    .long {MESSAGE:#x}
Q_ready:
    .long {READY:#x}
Q_magic:
    .long {MAGIC:#x}
Q_req:
    .long {REQ:#x}
Q_setter:
    .long {SETTER:#x}
Q_tab:
    .long {TABLE:#x}
Q_dsw:
    .long {ds_write or 0:#x}

; ================================================================== ms_build (pool 0x08b998d0; MK2 FUN_092b3de8)
ms_build:                       ; = FUN_08b8a9f0(r4 = ctx, r5 = p2, r6 = p3)
    mov.l B_me,r2
    mov.w @(2,r2),r0
    extu.w r0,r0
    tst r0,r0
    bt mb_stock                 ; none of our sub-lists is open
    mov r0,r3
    mov.l B_sub,r0
    mov.l @(r0,r4),r0
    cmp/eq #1,r0
    bf mb_drop                  ; the stock closed / left the sub-list
    mov #{P3_OPEN},r0
    mov.w @(r0,r6),r0
    cmp/eq #1,r0
    bt mb_drop                  ; popup just opened: the stock resets the sub-list state
    mov.l @(4,r4),r0
    shll2 r0
    add r4,r0
    mov.l B_mode,r1
    mov.l @(r0,r1),r0
    mov #2,r1
    cmp/hs r1,r0
    bt mb_drop
    mov.l B_rows,r7
    mov #{n},r1
mb_find:
    mov.w @(6,r7),r0
    extu.w r0,r0
    cmp/eq r3,r0
    bt mb_found
    add #{REC},r7
    dt r1
    bf mb_find
mb_drop:
    mov #0,r0
    mov.w r0,@(2,r2)
mb_stock:
    mov.l B_build,r1
    jmp @r1
    nop
mb_found:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov r4,r8
    mov r5,r9
    mov r6,r10
    mov r7,r13
    mov.l B_clear,r1
    jsr @r1                     ; FUN_08b8bf28(ctx): empty the list
    nop
    mov.l B_list,r11
    add r8,r11                  ; L
    mov.l @(4,r8),r0            ; row style = the item's +0x10 (as the BACKGROUND COLOR options)
    shll2 r0
    add r8,r0
    mov.l B_item,r1
    mov.l @(r0,r1),r1
    mov.l @(16,r1),r12
    mov.l B_me,r1
    mov.b @(4,r1),r0
    tst r0,r0
    bt mb_owncur
    mov.b @(2,r13),r0
    cmp/eq #-1,r0
    bt mb_owncur
    bsr ms_tps                  ; PEER: the browsed block's byte as a stick code (0 = unknown / no block)
    nop
    bsr ms_block
    nop
    mov r0,r1
    mov.b @(1,r13),r0           ; the row's PEER default option (flags bits 4..6)
    shlr2 r0
    shlr2 r0
    and #7,r0
    mov r0,r14
    mov.l B_me,r2
    mov.b @(5,r2),r0
    tst r0,r0
    bt mb_title                 ; ts 0: no stick on that device, the default option
    mov.l @r1,r0
    mov.l B_magic,r2
    cmp/eq r2,r0
    bf mb_title
    mov.b @(2,r13),r0
    extu.b r0,r0
    mov.b @(r0,r1),r3
    extu.b r3,r3
    mov.l @(40,r13),r2
    bra mb_search
    nop
mb_owncur:
    mov.l @(32,r13),r1
    jsr @r1                     ; the row's getter: the current value code
    nop
    mov r0,r3
    mov.l @(20,r13),r2
    mov #-1,r14
mb_search:                      ; r14 = the index of r3 in r2[0..n)
    mov.b @r13,r0
    extu.b r0,r1
    mov #0,r0
mb_s1:
    mov.b @(r0,r2),r5
    extu.b r5,r5
    cmp/eq r3,r5
    bt mb_hit
    add #1,r0
    cmp/eq r1,r0
    bf mb_s1
    bra mb_title
    nop
mb_hit:
    mov r0,r14
mb_title:
    mov.l @(12,r13),r0
    mov.l r0,@-r15
    mov r11,r4
    add #12,r4
    mov #0,r5
    mov #0,r6
    mov.l B_rowset,r1
    jsr @r1                     ; the title
    mov #0,r7
    add #4,r15
    mov.l r10,@-r15             ; (p3)
    mov #0,r10                  ; k
mb_row:
    mov.l @(16,r13),r1
    mov r10,r0
    shll2 r0
    mov.l @(r0,r1),r0
    mov.l r0,@-r15              ; text
    mov.w B_rowsz,r4
    mul.l r10,r4
    sts macl,r4
    mov.w B_row0,r0
    add r0,r4
    add r11,r4                  ; slot = L + 0x118 + k * 0x10c
    mov r12,r5
    mov #100,r6                 ; an option ...
    cmp/eq r14,r10
    bf mb_attr
    mov #0x5e,r6                ; ... ticked if it is the current one
mb_attr:
    mov.l B_rowset,r1
    jsr @r1
    mov #0,r7
    add #4,r15
    add #1,r10
    mov.b @r13,r0
    extu.b r0,r0
    cmp/eq r0,r10
    bf mb_row
    mov.l @r15+,r6
    mov.l r0,@r11               ; count
    mov #0,r0
    mov.l r0,@(4,r11)           ; top
    mov.l r0,@(8,r11)
    mov r8,r4
    mov r9,r5
    mov.l B_finish,r1
    jsr @r1                     ; FUN_08b8bb6a: draws the list
    nop
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    mov #0,r0
.align 2
B_rowsz:
    .word 0x10c
B_row0:
    .word 0x118
.align 4
B_me:
    .long ME
B_sub:
    .long {ST_SUB:#x}
B_mode:
    .long {ST_MODE:#x}
B_rows:
    .long MS_ROWS
B_build:
    .long {BUILD:#x}
B_clear:
    .long {CLEAR:#x}
B_list:
    .long {LIST:#x}
B_item:
    .long {ST_ITEM:#x}
B_magic:
    .long {MAGIC:#x}
B_rowset:
    .long {ROWSET:#x}
B_finish:
    .long {FINISH:#x}

; ================================================================== the row table (table order = menu order)
.align 4
MS_ROWS:
"""
    for i, r in enumerate(rows):
        a, b = label0(r.label)
        t += f"""    .byte {len(r.opts)}, {(1 if r.msg else 0) | r.pdef << 4}, {r.dbyte}, {r.pkind}
    .word {r.id:#x}, {r.sub:#x}
    .long R{i}_label, R{i}_title, R{i}_opts, R{i}_vals
    .long {a:#x}, {b:#x}
    .long {r.get:#x}, {r.set:#x}
    .long {f'R{i}_pc' if r.pcodes else 0}
"""
    for i, r in enumerate(rows):
        t += f"R{i}_opts:\n" + ''.join(f"    .long {o:#x}\n" if isinstance(o, int) else f"    .long R{i}_o{k}\n"
                                        for k, o in enumerate(r.opts))
    for i, r in enumerate(rows):
        t += f"R{i}_vals:\n    .byte {_bytes(r.vals)}\n"
        if r.pcodes:
            t += f"R{i}_pc:\n    .byte {_bytes(r.pcodes)}\n"
    # an odd total (PHASE METER's 3 values) gets one pad byte: .align pads with nops only
    if sum(len(r.vals) + len(r.pcodes or ()) for r in rows) % 2:
        t += "    .byte 0\n"
    t += ".align 2\n"
    for i, r in enumerate(rows):
        t += f"R{i}_label:\n    .byte {_bytes(utf16z(r.label))}\nR{i}_title:\n    .byte {_bytes(utf16z(r.title))}\n"
        for k, o in enumerate(r.opts):
            if not isinstance(o, int):
                t += f"R{i}_o{k}:\n    .byte {_bytes(utf16z(o))}\n"
    if GREY:
        t = _grey(t)
    return t


def _grey(t):
    """ms_show greys the DEVSETTING rows with the MK2's 0x304 rule (ms_devok), ms_push ignores a greyed row"""
    def rep(old, new):
        nonlocal t
        assert t.count(old) == 1, old
        t = t.replace(old, new)
    rep("""    mov.l r4,@-r15
    mov.l K_me,r8
""", """    mov.l r4,@-r15
    mov.l r13,@-r15             ; r13 = 1: the DEVSETTING rows are enabled (ms_devok)
    mov.l K_me,r8
""")
    rep("""    mov.l K_rows,r10
    mov #0,r12                  ; k
""", """    mov r14,r4
    mov.l K_list,r1
    sub r1,r4                   ; ctx = L - LIST
    bsr ms_devok
    nop
    mov r0,r13
    mov.l K_rows,r10
    mov #0,r12                  ; k
""")
    rep("""    mov #{ATTR_SUB},r1
    mov.l r1,@(4,r3)            ; attr 1 = a row with a sub-list (as BACKGROUND COLOR); never greyed
""".format(ATTR_SUB=ATTR_SUB), """    mov #{ATTR_SUB},r1          ; attr 1 = a row with a sub-list (as BACKGROUND COLOR)
    mov.b @(3,r10),r0
    tst r0,r0
    bt sh_attr                  ; a player setting (PHASE METER TYPE): never greyed
    tst r13,r13
    bf sh_attr
    mov.w K_grey,r1             ; a DEVSETTING row while the MK2's 0x304 rule fails: greyed, 0x463
sh_attr:
    mov.l r1,@(4,r3)
""".format(ATTR_SUB=ATTR_SUB))
    rep("""sh_out:
    mov.l @r15+,r4
""", """sh_out:
    mov.l @r15+,r13
    mov.l @r15+,r4
""")
    rep("""K_row0:
    .word 0x118
""", """K_row0:
    .word 0x118
K_grey:
    .word {ATTR_GREY:#x}
""".format(ATTR_GREY=ATTR_GREY))
    rep("""K_strcpy:
""", """K_list:
    .long {LIST:#x}
K_strcpy:
""".format(LIST=LIST))
    # ms_push: our row, label checked -> greyed (attr bit 10) = nothing at all, as the MK2 (the popup stays)
    rep("""    mov.l @(4,r1),r0
    mov.l @(28,r7),r2
    cmp/eq r2,r0
    bf mp_notours
    mov.l P_me,r2
""", """    mov.l @(4,r1),r0
    mov.l @(28,r7),r2
    cmp/eq r2,r0
    bf mp_notours
    mov r1,r2                   ; the slot's attr (text - 8): greyed (0x463, bit 10) -> no-op, as the MK2
    add #-8,r2
    mov.l @r2,r0
    shlr8 r0
    shlr2 r0
    tst #1,r0
    bt mp_on
    rts
    mov #0,r0
mp_on:
    mov.l P_me,r2
""")
    rep("""; ---- ms_target(r4 = ctx)""", """; ---- ms_devok(r4 = ctx) -> r0 = 1: the MK2's WAVEFORM COLOR row 0x304 is enabled (FUN_092b59f8): the side's
;      source record src = ctx[0x6970 + side * 4] and *src exist, on the LINK side (side 0) the cursor item's kind byte
;      ((ctx[0x10c7c] + ctx[0x10c80]) * 0x14 + 0x64ca) is not 'V' / 'W', the player p (= (*src)+4 ? (*src)+8 : 0; own
;      number -> 0) has row +0x8b bit 7 (FUN_09444f8c), and the media record (p, s = src[1]) +0x7e == 1 (FUN_0943ebdc:
;      p < 0x45, s < 6 signed, else none); r0..r7 change, r8..r15 kept, no call
ms_devok:
    mov.l @(4,r4),r7            ; side
    mov r7,r0
    shll2 r0
    add r4,r0
    mov.l V_item,r1
    mov.l @(r0,r1),r5           ; src
    tst r5,r5
    bt dv_no
    mov.l @r5,r6                ; *src
    tst r6,r6
    bt dv_no
    tst r7,r7
    bf dv_side
    mov.l V_top,r0              ; the LINK side: the cursor item's kind
    mov.l @(r0,r4),r2
    add #4,r0
    mov.l @(r0,r4),r3
    add r3,r2
    mov #20,r3
    mul.l r3,r2
    sts macl,r2
    add r4,r2
    mov.w V_kind,r0
    mov.b @(r0,r2),r0
    cmp/eq #86,r0
    bt dv_no
    cmp/eq #87,r0
    bt dv_no
dv_side:
    mov #0,r2                   ; r2 = p
    mov.l @(4,r6),r0
    tst r0,r0
    bt dv_p
    mov.l @(8,r6),r2
dv_p:
    mov.l @(4,r5),r3            ; r3 = s
    mov.l V_own,r1              ; the own number (FUN_08cfaa94's rule)
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r1),r0
    cmp/eq #1,r0
    bt dv_alt
    mov.l @r1,r0
    tst r0,r0
    bf dv_cmp
dv_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r1),r0
dv_cmp:
    mov r2,r6
    cmp/eq r2,r0
    bf dv_row
    mov #0,r6                   ; r6 = p0
dv_row:
    mov.w V_rowsz,r0
    mul.l r6,r0
    sts macl,r1
    mov.l V_prow,r0
    add r0,r1
    mov.w V_b8b,r0
    mov.b @(r0,r1),r0
    cmp/pz r0
    bt dv_no                    ; row +0x8b bit 7 clear
    mov #69,r0
    cmp/hs r0,r2
    bt dv_no                    ; p >= 0x45: no media record
    mov #6,r0
    cmp/ge r0,r3
    bt dv_no                    ; s >= 6
    mov.w V_pstride,r0
    mul.l r2,r0
    sts macl,r1
    mov.w V_sstride,r0
    mul.l r3,r0
    sts macl,r0
    add r0,r1
    mov.l V_media,r0
    add r0,r1
    mov #{M_FLAG},r0
    mov.b @(r0,r1),r0
    cmp/eq #1,r0
    rts
    movt r0
dv_no:
    rts
    mov #0,r0
.align 2
V_kind:
    .word {LINK_ITEM:#x}
V_rowsz:
    .word 0x11c
V_b8b:
    .word 0x8b
V_pstride:
    .word {P_STRIDE:#x}
V_sstride:
    .word {M_STRIDE:#x}
.align 4
V_item:
    .long {ST_ITEM:#x}
V_top:
    .long {LINK_TOP:#x}
V_own:
    .long {OWN_TAB:#x}
V_prow:
    .long {ROWS_BASE:#x}
V_media:
    .long {MEDIA_REC:#x}

; ---- ms_target(r4 = ctx)""".format(M_FLAG=M_FLAG, LINK_ITEM=LINK_ITEM, P_STRIDE=P_STRIDE, M_STRIDE=M_STRIDE,
                                  ST_ITEM=ST_ITEM, LINK_TOP=LINK_TOP, OWN_TAB=OWN_TAB, ROWS_BASE=ROWS_BASE,
                                  MEDIA_REC=MEDIA_REC))
    return t


def assemble(Asm, rows, page, ds_write=None):
    """-> (page bytes from the page start: ME + code, labels).  Asm = the caller's xdjtools Asm class."""
    text = engine_asm(rows, ds_write).replace('    .long ME\n', f'    .long {page:#x}\n')
    a = Asm(page + CODE_OFF)
    a.src(text)
    code = a.assemble()
    L = dict(a.labels)
    L['ME'] = page
    assert L['MS_ROWS'] % 4 == 0
    assert CODE_OFF + len(code) <= 0x1000, f"engine {len(code):#x} B does not fit its page"
    return ME_INIT + code, L


def check_stock(u16, u32):
    """the stock routines the engine calls / jumps to are where it expects them"""
    assert u32(POOL_SHOW) == SHOW and u32(POOL_PUSH) == PUSH and u32(POOL_BUILD) == BUILD, \
        "MY SETTINGS pool words not stock: another stage hooks them (the engine must be their only writer)"
    assert u32(0x08b8afd8) == STRCPY and u32(0x08b8c264) == STRCPY and u32(0x08b8afb4) == LIST and u32(0x08b8bfac) == LIST
    assert u32(0x08b8d074) == REFRESH and u32(0x08b8d338) == REFRESH and u32(0x08b8d32c) == MESSAGE
    assert u32(0x08b8ace0) == CLEAR and u32(0x08b8bc9c) == LIST
    assert [u16(ROWSET + 2 * i) for i in range(4)] == [0x4f22, 0x2448, 0x6143, 0x8d09], "FUN_08b8bfb0 moved"
    assert [u16(GETSEL + 2 * i) for i in range(8)] == [0x2fe6, 0x4f22, 0x5141, 0xe269, 0x4218, 0x6753, 0x7270, 0x6e63], \
        "FUN_08b8c320 (getSelPlayerAndDevice)"
    assert u32(0x08b8afc4) == GETSEL, "the stock builder's getSelPlayerAndDevice literal"
    assert [u16(ADDR + 2 * i) for i in range(5)] == [0xe244, 0x3426, 0x8d06, 0xe000, 0xd507] and u32(0x08cf4514) == TABLE, \
        "FUN_08cf44ec (the peer's address word)"
    assert u32(0x08d9a634) == ADDR, "the 0x48 sender FUN_08d9a36c's address check"
    if GREY:                                   # the MK2 0x304 rule's 700 data
        assert u32(0x08cfac80) == ROWS_BASE and u32(0x08cfac78) == OWN_TAB, "FUN_08cfaa94's player rows / own number"
        assert u32(0x08cf5100) == MEDIA_REC and u16(0x08cf4e86) == 0xe244, "FUN_08cf4e7e's media records (+0x7f)"
        assert u32(0x08b8afc0) == LINK_TOP + 4 and u32(0x08b93454) == LINK_TOP, \
            "the LINK list cursor / top words (stock LOAD / SAVE check, FUN_08b930fc)"

def install(img, labels, put32, u32):
    """the three pool words -> the engine (each word is loaded once in the stock code: asserted by the caller's census)"""
    assert (u32(POOL_SHOW), u32(POOL_PUSH), u32(POOL_BUILD)) == (SHOW, PUSH, BUILD)
    put32(POOL_SHOW, labels['ms_show'])
    put32(POOL_PUSH, labels['ms_push'])
    put32(POOL_BUILD, labels['ms_build'])


# ------------------------------------------------------------------------------------------------ our rows
STOCK_BLUE = 0xa8076c60                        # the 700's own UTF-16 "BLUE" (BACKGROUND COLOR option 7; only a
                                               # stock-image landmark)
WC_OPTS = ['MONO', 'RGB', '3BAND']             # the text only: the stick codes are 1 / 3 / 4 (MONO = BLUE)


def wc_row(get, set_):
    """WAVEFORM COLOR (Colored Waveforms s05 wc_get / wc_set: index 0 MONO / 1 RGB / 2 3BAND); DEVSETTING byte 10, the
    MK2's own row (id 0x304, sub-list 0x1000); a peer stick through the stock setter (codes 1 / 3 / 4: MONO is the stick's
    BLUE, so other players read BLUE); message when saved"""
    return Row(0x304, 0x1000, '[WAVEFORM COLOR]', 'WAVEFORM COLOR', list(WC_OPTS), [0, 1, 2], get, set_,
               True, 10, 1, [1, 3, 4], 0)


def ph_row(get, set_):
    """PLAYHEAD POSITION (Tweaks s12 wp_get / wp_set: 2 LEFT / 1 CENTER); DEVSETTING byte 13 (ds_write for a peer)"""
    return Row(0x305, 0x1100, '[PLAYHEAD POSITION]', 'PLAYHEAD POSITION', ['LEFT', 'CENTER'], [2, 1], get, set_,
               False, 13, 2, [2, 1], 1)


def pm_row(get, set_, stacked=True):
    """PHASE METER TYPE (Tweaks s10 pm_get / pm_set: 0 TYPE 1 / 1 TYPE 2 / 2 WAVEFORM = STACKED; the option reads WAVEFORM
    as the CDJ-3000's tile: the linked decks' waveforms, Tweaks build_stacked.py): a MY SETTINGS player value (always
    OWN).  stacked = False (s10 built with TW_PM_STACKED=0, its syms "PM_STACKED": 0): TYPE 1 / TYPE 2 only"""
    if not stacked:
        return Row(0x306, 0x1200, '[PHASE METER TYPE]', 'PHASE METER TYPE', ['TYPE 1', 'TYPE 2'], [0, 1], get, set_,
                   False, 0xff, 0, None, 0)
    return Row(0x306, 0x1200, '[PHASE METER TYPE]', 'PHASE METER TYPE', ['TYPE 1', 'TYPE 2', 'WAVEFORM'], [0, 1, 2], get, set_,
               False, 0xff, 0, None, 0)


def syms(rows, L, page):
    return {'ME': page, 'MS_ROWS': L['MS_ROWS'], 'ms_show': L['ms_show'], 'ms_push': L['ms_push'], 'ms_build': L['ms_build'],
            **({'grey': True, 'ms_devok': L['ms_devok']} if GREY else {}),
            'REC': REC, 'rows': [dict(id=r.id, sub=r.sub, label=r.label, title=r.title, vals=list(r.vals), get=r.get, set=r.set,
                                      opts=list(r.opts),     # (the option texts / stock string addresses)
                                      msg=bool(r.msg), dbyte=r.dbyte, pkind=r.pkind,
                                      pcodes=list(r.pcodes) if r.pcodes else None, pdef=r.pdef) for r in rows]}
