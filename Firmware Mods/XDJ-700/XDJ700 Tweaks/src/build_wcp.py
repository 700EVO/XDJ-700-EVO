"""XDJ-700 v1.15: WAVEFORM CURRENT POSITION (LEFT / CENTER) - the CDJ-3000 option on the 700 (Tweaks stage 4).

Built on the output of the earlier stages (chainable: every hook it takes over keeps calling what was there before); see
../docs/wcp_FINDINGS.md for how each address was found.

What this patch does
--------------------
* BROWSE > MENU > MY SETTINGS > [PLAYHEAD POSITION] > LEFT / CENTER (the CDJ-3000's WAVEFORM CURRENT POSITION, named PLAYHEAD
  POSITION here; the 700's popup fits about 20 characters), a native sub-list like stage 2's PHASE METER TYPE.
* CENTER = the stock 700 detail waveform (playhead in the middle of the 500-column window). LEFT = the CDJ-3000 geometry: the
  playhead at 25 % of the window (column 125), so 125 columns of played audio on its left and 375 columns of what is coming
  on its right. Both detail rasterizers (main screen FUN_08dc39b6, PERFORM FUN_08dc2754) work out their window from the
  playhead column 250 (window start = position - 250, end = 500 or where the track ends) and paint the 3-px playhead line at
  canvas columns 249..251; both are rerouted to small routines that use column L = 250 (CENTER) or 125 (LEFT). Beat ticks, the
  loop overlay and the cue / hot cue triangles are drawn per screen column from the same window, so they follow by themselves.
* Storage, CDJ-3000 compatible:
    - on the stick: PIONEER/DEVSETTING.DAT data byte 13 (rekordbox "waveform current position": 0x01 CENTER, 0x02 LEFT; the
      layout of rekordcrate's DevSetting). The stock 700 already reads the whole 32-byte block into its live device block
      (0x0a8d0220) at mount and writes it back with the stock writer; it just never used byte 13. A pick writes byte 13 into
      the live block and posts the stock "device settings changed" request (the sequence of the waveform-colour setter
      FUN_08cfac26, but for byte 13), so the stock settings task rewrites DEVSETTING.DAT. A stick whose block says 0x01 / 0x02
      sets the option when it is mounted (as rekordbox's preference does on a CDJ-3000).
    - on the player: NOTHING: every boot starts at CENTER; flash record byte 7 bit 3 is MONO WAVEFORM COLOR's (the packer
      leaves the record alone); PLAYER_COPY = True keeps the option in that bit (= LEFT) instead (research only:
      build_mono.py refuses to build on top of it).
* Code / tables: 0x091bf000..0x091c0000, appended after the stock image end (after stage 3's area).

usage: build_wcp.py <in app (previous stage)> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
from xdjtools import devsetting                     # (lib/ is on sys.path once the sh4asm shim is imported)

B = 0x08000000
IMG_END = 0x091bd788
# AREA, AREA_END: this stage's 4 KB page, set when the input is read (0x091bf000.. on the Tweaks chain)

# ------------------------------------------------------------------------------------------------ stock addresses
# the detail rasterizers: window block (cmp/hi r4,r5 .. the merge) and playhead line block (.. the 2-row loop)
D_WIN, D_WIN_END = 0x08dc3a48, 0x08dc3a74          # main screen FUN_08dc39b6
D_LINE, D_LINE_END = 0x08dc402e, 0x08dc4050
P_WIN, P_WIN_END = 0x08dc27d4, 0x08dc27fc          # PERFORM FUN_08dc2754 (its literal pool follows; the merge is 0x08dc284c)
P_MERGE = 0x08dc284c
P_LINE, P_LINE_END = 0x08dc2d6e, 0x08dc2d86
P_CANVAS_LIT, P_LINE_LIT = 0x08dc2e9c, 0x08dc2eb4  # PERFORM canvas base, its playhead pointer (= base + 0x1f2)
ROW = 0x3f0                                        # canvas row: 504 px RGB565
# device settings (DEVSETTING.DAT): see the RGB project's PLAN.md and FUN_08cfac26
SETTER = 0x08cfac26                                # the stock waveform-colour setter (literals read below)
READY = 0x08cfaa94                                 # FUN_08cfaa94(player index, slot) == 1: device settings usable
LOCK, UNLOCK = 0x08cfc160, 0x08cfc186
SETFLG = 0x08e009ac                                # FUN_08e009ac(flag id, pattern): wake the settings task
SLOT_USB = 3
DEV_MAGIC = 0x12345678
BYTE_WCP = 13                                      # DevSetting.waveform_current_position
V_CENTER, V_LEFT = 1, 2
# settings record (see build_hotcue.py)
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a
REC_BIT = 0x08                                     # byte 7 bit 3 (stage 1: bits 0..1, stage 2: bit 2)
# MY SETTINGS popup: the row is the shared engine's (lib/xdjtools/ms_engine.py); this stage exports
# wp_get / wp_set for it and leaves the three pool words stock (asserted below)
POOL_SHOW, POOL_PUSH, POOL_BUILD = 0x08b8afe8, 0x08b91828, 0x08b998d0

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B
AREA = (B + len(img) + 0xfff) & ~0xfff          # this stage's page: the first 4 KB page after the input image (on the
AREA_END = AREA + 0x1000                        # Tweaks chain 0x091bf000; stacked behind other mods it moves up with them)
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


def utf16z(s):
    return b''.join(struct.pack('<H', {'[': 0xfffa, ']': 0xfffb}.get(ch, ord(ch))) for ch in s) + b'\0\0'


def bytes_src(b):
    return ', '.join(str(x) for x in b)


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 4 area not free"
# the stock instructions the patches replace
assert hw(D_WIN - 2, 23) == [0x076a, 0x3546, 0x6603, 0x27d9, 0x8d05, 0x476a, 0x6243, 0xe900, 0x1f95, 0xa004, 0x3258, 0x6a53,
                             0xe200, 0x3a48, 0x1fa5, 0x3658, 0x3642, 0x8b02, 0xe67d, 0xa002, 0x4608, 0x767f, 0x767a], "detail window"
assert hw(D_WIN - 8, 3) == [0xe4fa, 0x480b, 0x644c], "detail: r4 = 250 in the delay slot of the second division"
assert hw(D_LINE, 17) == [0x56f3, 0xee02, 0xed06, 0x4e18, 0x4d18, 0x6403, 0x7ef2, 0x6563, 0x426a, 0x7de2, 0xe208, 0x36ec,
                          0x1f63, 0x4218, 0x35dc, 0xe147, 0x72e0], "detail line"
assert hw(D_LINE_END, 3) == [0x4110, 0x2641, 0x8161], "detail line loop"
assert hw(P_WIN - 2, 21) == [0x0a6a, 0x3546, 0x6603, 0x2ad9, 0x8d05, 0x4a6a, 0x6243, 0xec00, 0x1fc5, 0xa004, 0x3258, 0x6d53,
                             0xe200, 0x3d48, 0x1fd5, 0x3658, 0x3642, 0x8b28, 0xe67d, 0xa028, 0x4608], "PERFORM window"
assert hw(P_MERGE - 4, 3) == [0x767f, 0x767a, 0x3262], "PERFORM window tail / merge"
assert hw(0x08dc27ba, 3) == [0xe4fa, 0xdb21, 0x644c], "PERFORM: r4 = 250"
# the PERFORM line comes in two forms: stock (33 steps x 2 rows = rows 0..65, under the stock 50-row waveform) or, after the
# Colored Waveforms PERFORM stage with PERFORM_ROWS=55 (the PERFORM waveform = the upper half of the main one),
# 71 steps of one row with both stores on the row-0 pointer (rows 0..70): r14 0x1f2, r1 0x3f0, r4 71. This stage keeps
# whichever geometry it finds (qw_pline's r6 / r1 / r14 and the count below).
P_LINE_STOCK = [0xee06, 0xd64a, 0x4e18, 0x6503, 0x7ee2, 0xe108, 0x4118, 0x36ec, 0xe421, 0x426a, 0xd24c, 0x71e0]
P_LINE_55 = [0xee02, 0xd64a, 0x4e18, 0x6503, 0x7ef2, 0xe104, 0x4118, 0x36ec, 0xe447, 0x426a, 0xd24c, 0x71f0]
assert hw(P_LINE, 12) in (P_LINE_STOCK, P_LINE_55), "PERFORM line"
P55 = hw(P_LINE, 12) == P_LINE_55
assert hw(P_LINE_END, 3) == [0x4410, 0x2251, 0x8121], "PERFORM line loop"
P_CANVAS = u32(P_CANVAS_LIT)
assert u32(P_LINE_LIT) == P_CANVAS + 0x1f2
# device settings: the live block and the request the stock setter uses (its literal pool)
LIVE = u32(0x08cfae74) - 10                        # USB slot 3/4, player index 0: byte 10 = 0x0a8d022a
assert LIVE == 0x0a8d0220 and u32(0x08cfae70) == 0x0a8d024a   # (SD slot 2 at 0x0a8d0240; the 700 has no SD slot)
TABLE = u32(0x08cfae6c)                            # per-device table 0x0a8be6a8 (+ slot * 0xa4, flag word +0xa0)
REQ = u32(0x08cfae84)                              # the settings-task request 0x0ba34c7c (+0 busy, +0x3c index (0xff idle), +0x40 slot)
FLGID = u32(0x08cfae88)                            # RAM word: the settings task's event flag id
assert (TABLE, REQ, FLGID) == (0x0a8be6a8, 0x0ba34c7c, 0x0a8bcde8)
assert (u32(0x08cfae64), u32(0x08cfae78), u32(0x08cfae8c)) == (LOCK, UNLOCK, SETFLG)
assert u16(0x08cfac5c) == 0xbf1a                   # bsr FUN_08cfaa94 in the stock setter
FLAG = TABLE + SLOT_USB * 0xa4 + 0xa0
assert (u32(POOL_SHOW), u32(POOL_PUSH), u32(POOL_BUILD)) == (0x08dcb850, 0x08b8ca40, 0x08b8a9f0), \
    "MY SETTINGS pool words already hooked: the engine (ms_engine) is their only writer (audit T4-6)"
devsetting.check_stock(u16, u32)
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)
PACK_HOOKED = hw(REC_PACK, 3) == list(ENTRY_PATCH)
UNPACK_HOOKED = hw(REC_UNPACK, 3) == list(ENTRY_PATCH)
if not PACK_HOOKED:
    assert hw(REC_PACK, 5) == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "packer prologue"
if not UNPACK_HOOKED:
    assert hw(REC_UNPACK, 6) == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43], "unpacker prologue"
pack_next = hex(u32(REC_PACK + 6)) if PACK_HOOKED else 'wp_pack_replay'
unpack_next = hex(u32(REC_UNPACK + 8)) if UNPACK_HOOKED else 'wp_unpack_replay'

# ------------------------------------------------------------------------------------------------ state (in our area, so it starts initialised)
WS = AREA                                          # +0 value (1 CENTER / 2 LEFT), +1 last live byte 13 seen, +2 our MY SETTINGS row, +3 sub-list open
# LINK track settings, the CDJ-3000's rule: the playhead position belongs to the media a track comes from: when
# the Colored Waveforms LINK stage is in the input (its TRK block in the detail cave's header + its load latch, at
# 0x08d8ed4a), the two rasterizer readers take the deck track's value: TRKPHO
# (1 CENTER / 2 LEFT, the source media's DEVSETTING byte 13) before WS -- only while TRKP (0x080fc00e, the source player,
# written by the latch alone) is non-zero: an own track always draws with WS, whatever a latch / sync interleaving left
# in TRKPHO).  WS itself stays this player's own option: the
# pick, the stick import (qw_win's write), the MY SETTINGS rows and the record hooks all keep using it.  Without that stage
# (the Tweaks chain) the code is the plain one, without the TRKPHO read.
TRKCOLP, TRKPHO, DEVSET_COLOR = 0x080fc008, 0x080fc00d, 0x0a8be93a
TRK = (u32(TRKCOLP) == DEVSET_COLOR and img[TRKPHO - B] == 0
       and hw(0x08d8ed4a, 3) == [0xd001, 0x402b, 0x0009] and 0x080fe200 <= u32(0x08d8ed50) < 0x080fe900)   # its load latch
put_bytes(WS, bytes([V_CENTER, 0, 0xff, 0]))
CODE = AREA + 0x10

# ------------------------------------------------------------------------------------------------ record hooks: player copy or fixed default
# The player keeps NO playhead position of its own.  wp_unpack sets CENTER at every boot whatever the record holds;
# byte 7 bit 3 is MONO WAVEFORM COLOR's 4th bit (Combined s15h, build_mono.py, which refuses PLAYER_COPY = True) and
# wp_pack leaves the record alone (same size as the copying packer: three nops); a stick's DEVSETTING.DAT byte 13 still sets the option at mount, and a
# pick still writes it to the stick - like the WAVEFORM COLOR (Colored Waveforms build_toggle.py, the same switch).  Why:
# the stock settings task repacks the record every 313 loop passes and at LINK join / leave, so a copy would follow the
# stick's value with a lag instead of the last pick.  PLAYER_COPY = True is the copying variant.  Both
# variants have the same size (nop padding behind the jmp), so no later address moves (asserted below).
PLAYER_COPY = False
_WP_PACK_COPY = f"""wp_pack:                        ; FUN_08d69b92 entry: byte 7 bit 3 of the CURRENT record buffer = LEFT
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; index * 40
    mov.l S_buf,r1
    add r1,r2
    mov.b @(7,r2),r0
    and #{0xff ^ REC_BIT},r0
    mov r0,r3
    mov.l S_ws,r1
    mov.b @r1,r0
    cmp/eq #{V_LEFT},r0
    bf wk_put
    mov #{REC_BIT},r0
    or r0,r3
wk_put:
    mov r3,r0
    mov.b r0,@(7,r2)
    mov.l S_pack_next,r0
    jmp @r0
    nop
"""
_WP_UNPACK_COPY = f"""wp_unpack:                      ; record bytes r4, flag r5 (0: no record): bit 3 -> LEFT, else CENTER
    mov #{V_CENTER},r3
    tst r5,r5
    bt wu_put
    mov.b @(7,r4),r0
    tst #{REC_BIT},r0
    bt wu_put
    mov #{V_LEFT},r3
wu_put:
    mov.l S_ws,r1
    mov r3,r0
    mov.b r0,@r1
    mov.l S_unpack_next,r0
    jmp @r0
    nop
"""
_WP_PACK_DEFAULT = f"""wp_pack:                        ; FUN_08d69b92 entry: no player copy - the record is not touched
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; index * 40
    mov.l S_buf,r1
    add r1,r2
    nop                         ; (stands where mov.b @(7,r2),r0 / and #0xf7,r0 / mov.b r0,@(7,r2) would clear byte 7 bit 3;
    nop                         ;  that bit is MONO WAVEFORM COLOR's (build_mono.py s15h, chained
    nop                         ;  in front of this hook), so this hook leaves it alone)
    mov.l S_pack_next,r0
    jmp @r0
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
"""
_WP_UNPACK_DEFAULT = f"""wp_unpack:                      ; boot: CENTER whatever the record holds (no player copy)
    mov.l S_ws,r1
    mov #{V_CENTER},r0
    mov.b r0,@r1
    mov.l S_unpack_next,r0
    jmp @r0
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
"""
WP_PACK_SRC = _WP_PACK_COPY if PLAYER_COPY else _WP_PACK_DEFAULT
WP_UNPACK_SRC = _WP_UNPACK_COPY if PLAYER_COPY else _WP_UNPACK_DEFAULT

QW_TRK_WIN = """    mov.l W_trk,r1
    mov r0,r3                   ; (the own option; r3 is set to L just below)
    mov.b @(1,r1),r0            ; TRKP: the deck track's source player, 0 = own media (TRKPHO counts
    tst r0,r0                   ; only for a LINK track -- a latch / sync interleaving can leave it set on an own track)
    bt qw_own
    mov.b @r1,r0                ; TRKPHO 1 / 2: the LINK track's source playhead
    tst r0,r0
    bf qw_trk
qw_own:
    mov r3,r0
qw_trk:
""" if TRK else ''
QW_TRK_OFF = """    mov.l W_trk,r2
    add #1,r2
    mov.b @r2,r2                ; TRKP: 0 = own media -> WS (r2 is scratch here, r0 must be kept)
    tst r2,r2
    bt qo_own
    mov.l W_trk,r2
    mov.b @r2,r2                ; TRKPHO of the LINK track
    tst r2,r2
    bt qo_own
    mov r2,r1
qo_own:
""" if TRK else ''
QW_TRK_LIT = f"""W_trk:
    .long {TRKPHO:#x}
""" if TRK else ''
asm = f"""
; ================================================================== the detail rasterizers
; ---- window: replaces `cmp/hi r4,r5 ...` of both rasterizers. In: r4 = 250 (stock half width), r5 = playhead column,
;      r6 = track length in columns, the caller's r1 pushed on top of its frame. Out: r2 = first screen column,
;      r6 = end column, frame +20 = first data column. Keeps r0, r1 (popped by the patch), r3..r5, r7..r14.
qw_win:
    mov.l r0,@-r15
    mov.l r3,@-r15
    mov.l r7,@-r15
    mov.l W_ws,r7
    mov.b @r7,r0                ; the option
{QW_TRK_WIN}    mov r4,r3                   ; L = 250
    cmp/eq #{V_LEFT},r0
    bf qw_l
    shlr r3                     ; LEFT: L = 125 (25 % of the 500 columns)
qw_l:
    ; ---- the stick's device block: a new byte 13 (mount / import) sets the option
    mov.l W_live,r1
    mov.l @r1,r0
    mov.l W_magic,r2
    cmp/eq r2,r0
    bf qw_noimp
    mov.b @({BYTE_WCP},r1),r0
    extu.b r0,r0
    mov r0,r2
    mov.b @(1,r7),r0
    extu.b r0,r0
    cmp/eq r2,r0
    bt qw_noimp                 ; unchanged
    mov r2,r0
    mov.b r0,@(1,r7)
    cmp/eq #{V_LEFT},r0
    bt qw_imp
    cmp/eq #{V_CENTER},r0
    bf qw_noimp                 ; 0 (not set by rekordbox) or unknown: keep the player's choice
qw_imp:
    mov.b r0,@r7                ; takes effect from the next frame
qw_noimp:
    ; ---- R = 500 - L, start / data start
    mov r4,r7
    add r4,r7
    sub r3,r7                   ; r7 = R
    cmp/hi r3,r5
    bt qw_late
    mov r3,r2
    sub r5,r2                   ; first screen column = L - position (track start in view)
    bra qw_ds
    mov #0,r0
qw_late:
    mov #0,r2
    mov r5,r0
    sub r3,r0                   ; first data column = position - L
qw_ds:
    mov.l r0,@(36,r15)          ; caller frame +20 (3 pushes + the patch's push of r1)
    sub r5,r6                   ; columns left in the track
    cmp/hs r7,r6
    bf qw_short
    mov r4,r6
    bra qw_out
    add r4,r6                   ; 500
qw_short:
    add r3,r6
    add #-1,r6                  ; the track ends inside the window
qw_out:
    mov.l @r15+,r7
    mov.l @r15+,r3
    rts
    mov.l @r15+,r0

; ---- the column of the playhead line (byte offset of its first pixel in a canvas row) -> r1; keeps everything else
qw_off:
    mov.l W_ws,r1
    mov.b @r1,r1
{QW_TRK_OFF}    mov #{V_LEFT},r2
    cmp/eq r2,r1
    mov.w W_off_c,r1
    bf qo_out
    mov.w W_off_l,r1
qo_out:
    rts
    nop

; ---- main screen line: in r6 = canvas; out r6 = row 0 pointer, r5 = row 1 pointer, r13 / r14 / frame +12 as stock
qw_dline:
    sts.l pr,@-r15
    mov.l r2,@-r15
    bsr qw_off
    nop
    mov.l @r15+,r2
    mov r6,r5
    mov.w W_off_c,r14           ; stock r14 = 0x1f2, frame +12 = canvas + 0x1f2
    add r14,r5
    mov.l r5,@(16,r15)          ; caller frame +12 (pr pushed)
    add r1,r6
    mov r6,r5
    mov.w W_row,r13
    add r13,r5
    mov.w W_r13,r13             ; stock r13 = 0x5e2
    lds.l @r15+,pr
    rts
    nop

; ---- PERFORM line: out r2 = row 0 pointer, r6 = row 1 pointer, r1 = 0x7e0, r14 = 0x5e2 as stock
;      (the 55-row PERFORM form, P55: r6 = r2 (row 0), r1 = 0x3f0, r14 = 0x1f2, as that form's own block)
qw_pline:
    sts.l pr,@-r15
    bsr qw_off
    nop
    mov.l W_pcanvas,r2
    add r1,r2
    {'mov #0,r6' if P55 else 'mov.w W_row,r6'}
    add r2,r6
    mov.w W_p14,r14
    mov.w {'W_row' if P55 else 'W_2rows'},r1
    lds.l @r15+,pr
    rts
    nop
.align 2
W_off_c:
    .word {2 * (250 - 1)}
W_off_l:
    .word {2 * (125 - 1)}
W_row:
    .word {ROW}
W_r13:
    .word {ROW + 2 * (250 - 1)}
W_p14:
    .word {(0 if P55 else ROW) + 2 * (250 - 1)}
W_2rows:
    .word {2 * ROW}
.align 4
W_ws:
    .long {WS:#x}
W_live:
    .long {LIVE:#x}
W_magic:
    .long {DEV_MAGIC:#x}
W_pcanvas:
    .long {P_CANVAS:#x}
{QW_TRK_LIT}
; ================================================================== settings record (chained in front of the earlier stages)
{WP_PACK_SRC}wp_pack_replay:
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l S_pack_cont,r0
    jmp @r0
    nop
{WP_UNPACK_SRC}wp_unpack_replay:
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    tst r5,r5
    bt/s wur_skip
    mov r4,r13
    mov.l S_unpack_cont,r0
    jmp @r0
    nop
wur_skip:
    mov.l S_unpack_skip,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_ws:
    .long {WS:#x}
S_pack_next:
    .long {pack_next}
S_pack_cont:
    .long {REC_PACK_CONT:#x}
S_unpack_next:
    .long {unpack_next}
S_unpack_cont:
    .long {REC_UNPACK_CONT:#x}
S_unpack_skip:
    .long {REC_UNPACK_SKIP:#x}

; ================================================================== the pick: player value, record, stick
; in: r4 = DEVSETTING value (1 / 2).  out: r0 = 1 when it went into the stick's block (the stick part is
; ds_write, our one DEVSETTING writer = the stock setter's sequence with the byte as a parameter).  Keeps r8..r14.
wp_set:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov r4,r8
    mov.l D_ws,r1
    mov r8,r0
    mov.b r0,@r1                ; the option
    mov.l D_pack,r1             ; the flash record (whole packer chain)
    jsr @r1
    nop
    mov #0,r4                   ; the stick: own player, USB, byte 13
    mov #{SLOT_USB},r5
    mov #{BYTE_WCP},r6
    mov.l D_dsw,r1
    jsr @r1
    mov r8,r7
    tst r0,r0
    bt ws_out
    mov r0,r9
    mov.l D_ws,r1
    mov r8,r0
    mov.b r0,@(1,r1)            ; seen: no re-import of our own value
    mov r9,r0
ws_out:
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
.align 4
D_ws:
    .long {WS:#x}
D_pack:
    .long {REC_PACK:#x}
D_dsw:
    .long ds_write

; ---- the MY SETTINGS engine's getter (lib/xdjtools/ms_engine.py): 2 LEFT if WS == 2, otherwise 1 CENTER
wp_get:
    mov.l G_ws,r1
    mov.b @r1,r0
    cmp/eq #{V_LEFT},r0
    bt wg_out
    mov #{V_CENTER},r0
wg_out:
    rts
    nop
.align 4
G_ws:
    .long {WS:#x}
""" + devsetting.ds_write_asm()

a = Asm(CODE)
a.src(asm)
code = a.assemble()
assert CODE + len(code) <= AREA_END, hex(len(code))
put_bytes(CODE, code)
L = a.labels
assert (L['wp_pack_replay'] - L['wp_pack'], L['wp_unpack_replay'] - L['wp_unpack']) == (46, 26), \
    "record hooks changed size (both PLAYER_COPY variants must stay 46 / 26 bytes)"
assert L['wp_set'] < L['wp_get'] < L['ds_write'], 'wp_get / ds_write after wp_set (verify_linkset: pick-side WS literals)'


# ------------------------------------------------------------------------------------------------ patches in the rasterizers
def ins(*ws):
    return b''.join(struct.pack('<H', w) for w in ws)


def bra(frm, to):
    d = (to - (frm + 4)) // 2
    assert (to - (frm + 4)) % 2 == 0 and -2048 <= d < 2048
    return 0xa000 | (d & 0xfff)


def movl_pc(frm, lit, rn):
    d = (lit - ((frm + 4) & ~3)) // 4
    assert lit % 4 == 0 and 0 <= d < 256 and (lit - ((frm + 4) & ~3)) % 4 == 0
    return 0xd000 | rn << 8 | d


NOP = 0x0009
# main screen window: mov r0,r6 / and r13,r7 / lds r7,fpscr / push r1 / mov.l qw_win,r1 / jsr / nop / bra merge / pop r1 ...
blk = ins(0x6603, 0x27d9, 0x476a, 0x2f16, movl_pc(D_WIN + 8, D_WIN + 0x18, 1), 0x410b, NOP,
          bra(D_WIN + 14, D_WIN_END), 0x61f6, NOP, NOP, NOP) + struct.pack('<I', L['qw_win'])
blk += ins(*[NOP] * ((D_WIN_END - D_WIN - len(blk)) // 2))
assert len(blk) == D_WIN_END - D_WIN
put_bytes(D_WIN, blk)
# PERFORM window: mov r0,r6 / and r13,r10 / lds r10,fpscr / push r1 / mov.l / jsr / nop / bra 0x08dc284c / pop r1 / nop / .long
blk = ins(0x6603, 0x2ad9, 0x4a6a, 0x2f16, movl_pc(P_WIN + 8, P_WIN + 0x14, 1), 0x410b, NOP,
          bra(P_WIN + 14, P_MERGE), 0x61f6, NOP) + struct.pack('<I', L['qw_win'])
blk += ins(*[NOP] * ((P_WIN_END - P_WIN - len(blk)) // 2))
assert len(blk) == P_WIN_END - P_WIN
put_bytes(P_WIN, blk)
# main screen line: canvas, colour, FPSCR as stock, then qw_dline, r2 = 0x7e0, r1 = 71
blk = ins(0x56f3, 0x6403, 0x426a, movl_pc(D_LINE + 6, D_LINE + 0x12, 1), 0x410b, NOP, bra(D_LINE + 12, D_LINE + 0x16), NOP,
          NOP) + struct.pack('<I', L['qw_dline']) + ins(0xe208, 0x4218, 0x72e0, 0xe147, NOP, NOP)
assert len(blk) == D_LINE_END - D_LINE, len(blk)
put_bytes(D_LINE, blk)
# PERFORM line: colour, FPSCR as stock, then qw_pline (r2, r6, r1, r14), r4 = 33 (the 55-row form: 71)
blk = ins(0x6503, 0x426a, movl_pc(P_LINE + 4, P_LINE + 0x0e, 1), 0x410b, NOP, bra(P_LINE + 10, P_LINE + 0x12), NOP) \
    + struct.pack('<I', L['qw_pline']) + ins(0xe447 if P55 else 0xe421, NOP, NOP)
assert len(blk) == P_LINE_END - P_LINE, len(blk)
put_bytes(P_LINE, blk)

# ------------------------------------------------------------------------------------------------ hooks
if PACK_HOOKED:
    put32(REC_PACK + 6, L['wp_pack'])
else:
    put_bytes(REC_PACK, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['wp_pack']))
if UNPACK_HOOKED:
    put32(REC_UNPACK + 8, L['wp_unpack'])
else:
    put_bytes(REC_UNPACK, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L['wp_unpack']))

open(sys.argv[2], 'wb').write(img)
print(f"wcp: state {WS:#x}{f', deck track TRKPHO {TRKPHO:#x}' if TRK else ''}, code {CODE:#x}..{CODE + len(code):#x}; detail {D_WIN:#x} / {D_LINE:#x}, PERFORM {P_WIN:#x} / {P_LINE:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'WS': WS, 'TRKPHO': TRKPHO if TRK else None, 'player_copy': PLAYER_COPY, 'labels': L, 'LIVE': LIVE, 'FLAG': FLAG, 'REQ': REQ, 'FLGID': FLGID, 'P_CANVAS': P_CANVAS,
           'chain': {'pack': int(pack_next, 16) if PACK_HOOKED else L['wp_pack_replay'],
                     'unpack': int(unpack_next, 16) if UNPACK_HOOKED else L['wp_unpack_replay']}},
          open(sys.argv[2] + '.syms.json', 'w'))
