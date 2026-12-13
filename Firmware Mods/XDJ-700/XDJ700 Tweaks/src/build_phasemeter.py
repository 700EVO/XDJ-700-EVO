"""PHASE METER TYPE 1 / TYPE 2 for the XDJ-700 v1.15 (the CDJ-2000NXS2 / XDJ-1000MK2 option), stage 2 of the Tweaks chain.

    MY SETTINGS                     PHASE METER TYPE
    [LOAD]                          ✓ TYPE 1
    [SAVE]                 push ->    TYPE 2
    [BACKGROUND COLOR]
    [PHASE METER TYPE] >

TYPE 1 is the stock 700 meter (two rows of four boxes); it is the default, matching the XDJ-1000MK2 (where TYPE 1 is
the meter with the boxes and the default).  TYPE 2 is the NXS2 / MK2 scroll meter, as the CDJ-2000NXS2 draws it
(two decks linked, deck 2 TYPE 2, master = deck 1):
  * per row a horizontal line (master orange 0x81c0 on top, own deck blue 0x0290 below), a white centre marker (3 px), and
    the beats of that deck as ticks: 1 px lavender (148,150,255) for a beat, 2 px red full height for the first beat of a bar.
    The master's beat ticks hang below its line, the own deck's point up, so in-phase ticks meet.
  * a fixed time scale of 20 ms per pixel for both rows (25 px per beat at 120 BPM; 27 px at 110.6 BPM whichever
    deck is master); the rows scroll right -> left as the decks play.
  * no master ticks while this deck is master or there is no master (the line and the marker stay); no own ticks either
    without a tempo master (the MK2 shows an empty own row when not linked, the NXS2 shows its own ticks as master too).
The NXS2 draws 216 x 25 canvases; the 700's rows are 216 x 20 images at the same place as its TYPE 1 rows, so TYPE 2 is
drawn 216 x 20: line rows 9-10, master beat ticks rows 11-19, own beat ticks rows 1-8, bar ticks and the marker 0-19.
The marker (x 107..109, centre 108 = 'now') sits over the detail waveform's 3 px playhead (screen x 365..367; the rows' image
starts at screen x 258 on both screens).

How it is drawn (the 700 composes the screen from images of the directory 0x08100000, blitted by the 2DG engine; the
accessor FUN_08b29708 rebuilds a record's pixel pointer from record+0x20 on every fetch, see stage 1):
  * the TYPE 1 rows are image groups: master row node 0x0c (images 779..783: empty, box 1..4 lit), own rows = three groups
    {0x2c, 0x32, 0x26} (blue / yellow / orange fills, entry 0 = 784 empty, entry 1 = 785) under parent 0x33; the PERFORM
    screen has the same with node ids + 2.  The views FUN_08dc32b4 (main) / FUN_08dc1a7c (PERFORM) run every GUI frame
    and set those groups from the state 0x0c0e6ba0 (+0 own beat in bar 0..4, +4 own group, +8 master player, +0xc master
    beat in bar).
  * TYPE 2 wraps both views: after the stock view it points records 779/780 (master entries 0/1) and 784/785 (own entries
    0/1) at four RAM canvases (two per row, double buffered), draws the hidden pair and sets the visible groups to it.
    Pixels are written through the uncached P2 mirror, the cached lines invalidated (ocbi) and synco'd, like stage 1's clones.
    TYPE 1 restores the stock record offsets.
  * own deck: the MidManager beat grid (object *(0x09d24340 + 0x3a8): count @+4, 16-byte entries @+0x10 = {bpm100 << 16 |
    beat in bar, ms, -1, -1}), the GRID offset (ms, ctx +0x3b4: a GRID edit shifts every beat by it, as the waveform's
    ticks and the needle countdown take it), the position in ms (GUI state copy 0x0c0e6b84) and the BPM shown (x10,
    0x0c0e6b74): x = 108 + (beat_ms + offset - pos) * grid_bpm100 / (bpm10 * 200).
  * master: the stock beat-packet handler FUN_08d40c14 keeps the master's last beat (0x0b6c3f10: +4 ms to the next beat =
    the beat length, +0x14 beat in bar, +0x15 player) and its arrival time (0x0b6c3f44, get_tim ms):
    beat k at x = 108 + (k * len - (now - arrival)) / 20.  More than two beat lengths without a packet (master stopped):
    the last beat stays at the marker.

Where the option lives (MK2 semantics, kept like WAVEFORM COLOR):
  * on the player: bit 2 of byte 7 of the flash settings record (stage 1 keeps HOT CUE COLOR in byte 6 bit 7 and HOT CUE
    AUTO LOAD in byte 7 bits 0..1); hooks chained in front of stage 1's packer / unpacker hooks (or installed on a stock app);
    the third value STACKED (the linked decks' waveforms in the phase meter's place, Tweaks
    build_stacked.py) = byte 5 bit 6 (WAVEFORM COLOR's reserved bit, always 0: its wc_pack clears
    bit 7 only) with byte 7 bit 2 = 0: a build without STACKED (and the stock 700) reads TYPE 1.  Codes: 0 TYPE 1
    (both 0), 1 TYPE 2 (byte 7 bit 2), 2 STACKED (byte 5 bit 6); both set never packs, reads TYPE 2;
  * on the stick: MY SETTINGS SAVE / LOAD carry it in MYSETTING.DAT data byte 29 (body +0x25), the standard PHASE METER byte
    (0x80 TYPE 1, 0x81 TYPE 2) that rekordbox and the NXS2 / MK2 use; STACKED saves 0x82 (an MK2 keeps
    value 2 in its type variable and shows TYPE 1 - its flag takes bit 0 only; the stock 700 does not read the byte).  The 700's builder FUN_08d994a8 writes 0 there and its
    appliers FUN_08d995b6 (stick) / FUN_08da4de0 (rekordbox over LINK) stop at byte 28.  The offset comes from the Tweaks
    MY SETTINGS field table (mysettings_fields.py).  LOAD / LINK apply it without packing the settings record
    themselves: their stock callers pack right after a successful apply, once for every field.
    UTILITY > DUPLICATION does not send it (packet +0x49 stays 0, as the MK2's sender leaves it); received, it is applied.

MY SETTINGS row: this stage exports only the row's getter / setter, pm_get (r0 = 0 TYPE 1 /
1 TYPE 2 / 2 STACKED) and pm_set (r4 = type 0..2: PMS, valid, record).  The renderer draws TYPE 2 for type 1 only, TYPE 1
for everything else (STACKED covers it with its own image: build_stacked.py).  The row itself, its sub-list and the three pool-word hooks are the
one MY SETTINGS engine (lib/xdjtools/ms_engine.py, modelled on the XDJ-1000MK2's), installed once by the last stage of a
build (Tweaks stage 13 build_myrows.py, Combined s16).  The type is a player (MY SETTINGS) value: it reaches a stick only
through MY SETTINGS SAVE (ms_save_tail), also when that stick is a LINK peer's (stock 0x37 remote SAVE).

usage: build_phasemeter.py <in app (stage 1 output)> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import mysettings_fields as MF

B = 0x08000000

# ------------------------------------------------------------------------------------------------ our layout
AREA1, AREA1_END = 0x080f5300, 0x080f6000        # renderer   (stock 0xFF padding; beat jump ends 0x080f52d8, stage 1 from 0x080f6000)
AREA2, AREA2_END = 0x080f9a00, 0x080fa000        # UI + storage (stage 1 ends 0x080f99e4; the 8 hot cue stage starts 0x080fa000)
CANV = 0x09522000                                # 4 canvases 216 x 20 RGB565 (free RAM 0x09521000..0x09530000 in every project)
CSZ = 216 * 20 * 2                               # 0x21c0, a multiple of the 32-byte cache line
M0, M1, O0, O1 = CANV, CANV + CSZ, CANV + 2 * CSZ, CANV + 3 * CSZ
PMS = 0x0952b000                                 # state: +0 type (1 = TYPE 2, 2 = STACKED), +1 0xa5 = type valid, +2/+3 free,
                                                 #        +4 records redirected, +5 parity, +8 SYSTIM buffer (8 bytes)
VALID = 0xa5

# ------------------------------------------------------------------------------------------------ stock addresses
DIRPTR = 0x0e709f28                              # RAM word: image directory base (0x08100000)
DIRBASE = 0x08100000
IMG_M0, IMG_M1, IMG_O0, IMG_O1 = 779, 780, 784, 785
SGI = 0x08db5858                                 # FUN_08db5858(screen, node, index): SetGroupIndex
GETTIM = 0x08e03318                              # FUN_08e03318(SYSTIM *): +4 = ms (low word)
STATE = 0x0c0e6ba0                               # GUI copy of the phase meter state
ST_BPM10 = 0x0c0e6b74                            # GUI copy: BPM shown x10
ST_POS = 0x0c0e6b84                              # GUI copy: position in ms
MIDCTX, GRID_OFF = 0x09d24340, 0x3a8             # MidManager ctx, beat grid object pointer
SELF_MASTER = 0x0a8be304                         # u32 == 1: this deck is the tempo master
MASTER_NUM = 0x0a8be308                          # u8: master player number
MREC = 0x0b6c3f10                                # master beat record (beat-packet handler FUN_08d40c14)
MTIME = 0x0b6c3f44                               # its arrival time (ms)
VIEW_MAIN_POOL, VIEW_MAIN = 0x08dc4d24, 0x08dc32b4
VIEW_PERF, VIEW_PERF_CONT = 0x08dc1a7c, 0x08dc1a88
SCR_MAIN, SCR_PERF = 0x0e73614c, 0x0e735fbc      # RAM words: the screens' node owners (the views' first SetGroupIndex argument)
NODES_MAIN, NODES_PERF = 0x080d5044, 0x080d5030  # the views' own-row group tables (3 x s16)
MNODE_MAIN, MNODE_PERF = 0x0c, 0x0e

# settings record (see build_hotcue.py)
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a
# MYSETTING.DAT
SAVE_TAIL = 0x08d995a6                           # FUN_08d994a8: `mov #0,r0; mov.b r0,@(2,r7) ...` (+0x25..+0x27 = 0), epilogue
LOAD_POOLS, LOAD_FN = (0x08d981e0, 0x08d98430), 0x08d995b6
LINK_POOL, LINK_FN = 0x08d9e3d4, 0x08da4de0
BODY_LINK = 0x0ba339ec                           # the body FUN_08da4de0 applies (rekordbox over LINK)
PM_BODY = MF.FIELD['PHASE METER'].myset          # MYSETTING body +0x25 (data byte 29); r7 = body + 0x23 in the SAVE tail
# TW_PM_STACKED (mysettings_fields.PM_STACKED, default 1): 0 builds TYPE 1 / TYPE 2 only (Combined dspcpuflac,
# no stage 26): pm_get never returns 2, pm_set stores 1 for r4 == 1 and 0 for anything else, MYSETTING +0x25 0x81 = TYPE 2
# and any other value = TYPE 1, SAVE writes 0x80 / 0x81 only; pm_pack still clears byte 5 bit 6 on every pack (an older
# STACKED record self-heals), pm_unpack reads TYPE 2 from byte 7 bit 2 and TYPE 1 otherwise (byte 5 bit 6 ignored).
# Knob 1: the bytes as before. Exported in the syms only when 0 ("PM_STACKED": 0)
PM_ST = MF.PM_STACKED
assert PM_BODY == 0x25 and MF.FIELD['PHASE METER'].codes == ((0, 1, 2) if PM_ST else (0, 1))       # (+ STACKED)
# MY SETTINGS popup (see the RGB project's build_mysettings.py)
POOL_SHOW, SHOW = 0x08b8afe8, 0x08dcb850
POOL_PUSH, PUSH = 0x08b91828, 0x08b8ca40
POOL_BUILD, BUILD = 0x08b998d0, 0x08b8a9f0
REFRESH, CLEAR, ROWSET, FINISH, STRCPY = 0x08b93862, 0x08b8bf28, 0x08b8bfb0, 0x08b8bb6a, 0x08dfb0c4
LIST, ST_MODE, ST_ITEM = 0x1a980, 0x6998, 0x6970
ST_SUB = 0x69fc
P3_ROW, P3_OPEN = 0x78, 0x7c

# colours (RGB565)
C_TRANS, C_ORANGE, C_BLUE, C_LAV, C_RED, C_WHITE = 0xf81f, 0x81c0, 0x0290, 0x94bf, 0xf800, 0xffff

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b


def utf16z(s):
    return b''.join(struct.pack('<H', {'[': 0xfffa, ']': 0xfffb}.get(ch, ord(ch))) for ch in s) + b'\0\0'


def bytes_src(b):
    return ', '.join(str(x) for x in b)


# (the renderer cave's free check is after assembly, on the bytes the code takes: the Beat Jump arrows stage of the Combined
#  build keeps pieces in the 0xff run after our renderer)
assert set(img[AREA2 - B:AREA2_END - B]) == {0xff}, "UI cave not free"
assert u32(DIRPTR - (0x0e709f28 - 0x08e36fcc)) == DIRBASE

# the stock records of the four images (216 x 20, format 2) and their pixel offsets, restored in TYPE 1
STOCK_OFF = {}
for idx in (IMG_M0, IMG_M1, IMG_O0, IMG_O1):
    r = DIRBASE + idx * 44
    assert u32(r + 4) == (20 << 16 | 216) and u32(r + 0x18) == 2, idx
    STOCK_OFF[idx] = u32(r + 0x20)
# the view tables and the stock bytes the hooks displace
assert struct.unpack_from('<3h', img, NODES_MAIN - B) == (0x2c, 0x32, 0x26)
assert struct.unpack_from('<3h', img, NODES_PERF - B) == (0x2e, 0x34, 0x28)
assert [u16(VIEW_PERF + 2 * i) for i in range(7)] == [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "PERFORM view prologue"
assert [u16(SAVE_TAIL + 2 * i) for i in range(8)] == [0xe000, 0x8072, 0x8073, 0x8074, 0x4f26, 0x6ef6, 0x000b, 0x6df6], "SAVE tail"
assert u32(LOAD_POOLS[0]) == u32(LOAD_POOLS[1]), "the two LOAD pool words differ"
assert u16(GETTIM) == 0x2fe6 and u16(SGI) != 0xffff

# chain targets (stock functions or an earlier stage's hooks)
VIEW_MAIN_NEXT = u32(VIEW_MAIN_POOL)
LOAD_NEXT = u32(LOAD_POOLS[0])
LINK_NEXT = u32(LINK_POOL)
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)          # mov.l @(1,pc),r0 / jmp @r0 / nop  (+ nop, literal)
PACK_HOOKED = [u16(REC_PACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
UNPACK_HOOKED = [u16(REC_UNPACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
if not PACK_HOOKED:
    assert [u16(REC_PACK + 2 * i) for i in range(5)] == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "packer prologue"
if not UNPACK_HOOKED:
    assert [u16(REC_UNPACK + 2 * i) for i in range(6)] == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43], "unpacker prologue"

# ================================================================================================ renderer (AREA1)
asm1 = f"""
; ------------------------------------------------------------------ view wrappers
pmv_main:                       ; = FUN_08dc32b4 (main screen phase meter view), called through its pool word
    sts.l pr,@-r15
    mov.l V_main_next,r1
    jsr @r1
    nop
    mov.l V_scr_main,r4
    mov #{MNODE_MAIN},r5
    mova V_nodes_main,r0
    bsr tp2
    mov r0,r6
    lds.l @r15+,pr
    rts
    nop
pmv_perf:                       ; entered by jmp from the patched entry of FUN_08dc1a7c (PERFORM view), pr = its caller
    sts.l pr,@-r15
    bsr pmv_perf_body           ; the displaced pushes, then the view; its rts comes back here
    nop
    mov.l V_scr_perf,r4
    mov #{MNODE_PERF},r5
    mova V_nodes_perf,r0
    bsr tp2
    mov r0,r6
    lds.l @r15+,pr
    rts
    nop
pmv_perf_body:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l V_perf_cont,r0
    jmp @r0
    nop
.align 4
V_main_next:
    .long {VIEW_MAIN_NEXT:#x}
V_scr_main:
    .long {SCR_MAIN:#x}
V_scr_perf:
    .long {SCR_PERF:#x}
V_perf_cont:
    .long {VIEW_PERF_CONT:#x}
V_nodes_main:
    .word 0x2c, 0x32, 0x26, 0
V_nodes_perf:
    .word 0x2e, 0x34, 0x28, 0

; ------------------------------------------------------------------ tp2(r4 = &screen word, r5 = master node, r6 = own-row group table)
tp2:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov r4,r12
    mov r5,r13
    mov r6,r14
    mov.l T_pms,r8
    mov.b @(1,r8),r0
    cmp/eq #{VALID - 256},r0
    bf tp_type1
    mov.b @r8,r0
    cmp/eq #1,r0
    bt tp_type2
tp_type1:                       ; TYPE 1: stock records (once), nothing else
    mov.b @(4,r8),r0
    tst r0,r0
    bt tp_out
    mov #0,r4
    bsr pm_redir
    nop
    mov #0,r0
    bra tp_out
    mov.b r0,@(4,r8)
tp_type2:
    mov.b @(4,r8),r0
    tst r0,r0
    bf tp_redirected
    mov #1,r4
    bsr pm_redir
    nop
    mov #1,r0
    mov.b r0,@(4,r8)
tp_redirected:
    mov.b @(5,r8),r0
    xor #1,r0
    and #1,r0
    mov.b r0,@(5,r8)
    mov r0,r11                  ; p: the pair we draw and show now
    mov.w T_csz,r9
    mul.l r0,r9
    sts macl,r9                 ; p * CSZ
    mov.l T_m0p2,r4
    bsr draw_master
    add r9,r4
    mov.l T_o0p2,r4
    bsr draw_own
    add r9,r4
    mov.l T_m0,r4
    bsr cv_ocbi
    add r9,r4
    mov.l T_o0,r4
    bsr cv_ocbi
    add r9,r4
    .word 0x00ab                ; synco: the uncached stores reach RAM before the 2DG engine reads the canvases
    mov.l T_state,r10
    mov.l @(12,r10),r0          ; master row shown by the stock view (beat in bar < 5)?
    mov #5,r1
    cmp/hs r1,r0
    bt tp_own
    mov.l @r12,r4
    mov r13,r5
    mov.l T_sgi,r1
    jsr @r1
    mov r11,r6
tp_own:
    mov.l @r10,r0               ; own rows shown (beat in bar < 5)?
    mov #5,r1
    cmp/hs r1,r0
    bt tp_out
    mov.l @(4,r10),r0           ; which of the three groups
    mov #3,r1
    cmp/hs r1,r0
    bt tp_out
    add r0,r0
    mov.w @(r0,r14),r5
    mov.l @r12,r4
    mov.l T_sgi,r1
    jsr @r1
    mov r11,r6
tp_out:
    mov.l @r15+,r14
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
T_csz:
    .word {CSZ}
.align 4
T_pms:
    .long {PMS:#x}
T_m0p2:
    .long {M0 | 0xa0000000:#x}
T_o0p2:
    .long {O0 | 0xa0000000:#x}
T_m0:
    .long {M0:#x}
T_o0:
    .long {O0:#x}
T_state:
    .long {STATE:#x}
T_sgi:
    .long {SGI:#x}

; ------------------------------------------------------------------ pm_redir(r4 = 1 canvases / 0 stock): the 4 records' pixel offsets
pm_redir:
    mov.l R_dirp,r1
    mov.l @r1,r1                ; directory base
    mova R_tab,r0
    mov r0,r2
    mov #4,r3
pr_loop:
    mov.l @r2+,r0               ; index * 44
    add r1,r0
    mov.l @r2+,r5               ; canvas
    mov.l @r2+,r6               ; stock offset
    tst r4,r4
    bt pr_stock
    mov r5,r6
    sub r1,r6                   ; canvas - base
pr_stock:
    mov.l r6,@(32,r0)
    dt r3
    bf pr_loop
    rts
    nop
.align 4
R_dirp:
    .long {DIRPTR:#x}
R_tab:
    .long {IMG_M0 * 44}, {M0:#x}, {STOCK_OFF[IMG_M0]:#x}
    .long {IMG_M1 * 44}, {M1:#x}, {STOCK_OFF[IMG_M1]:#x}
    .long {IMG_O0 * 44}, {O0:#x}, {STOCK_OFF[IMG_O0]:#x}
    .long {IMG_O1 * 44}, {O1:#x}, {STOCK_OFF[IMG_O1]:#x}

; ------------------------------------------------------------------ canvas primitives (leaf; r4 = canvas, P2 for drawing)
cv_clear:                       ; r5 = line colour: transparent background, line rows 9-10
    mov.w K_trans,r0
    extu.w r0,r0
    mov r0,r1
    shll16 r1
    or r0,r1
    mov r4,r2
    mov.w K_words,r3
cc_fill:
    mov.l r1,@r2
    dt r3
    bf/s cc_fill
    add #4,r2
    extu.w r5,r0
    mov r0,r1
    shll16 r1
    or r0,r1
    mov.w K_lineoff,r2
    add r4,r2
    mov #108,r3
    shll r3                     ; 2 rows x 216 px = 216 words
cc_line:
    mov.l r1,@r2
    dt r3
    bf/s cc_line
    add #4,r2
    rts
    nop
cv_vline:                       ; r5 = x, r6 = first row, r7 = last row, r0 = colour; keeps r4, r5, r6
    mov r0,r3
    mov.w K_stride,r2
    mul.l r2,r6
    sts macl,r1
    add r4,r1
    add r5,r1
    add r5,r1
    sub r6,r7
    add #1,r7
vl_loop:
    mov.w r3,@r1
    dt r7
    bf/s vl_loop
    add r2,r1
    rts
    nop
cv_tick2:                       ; red 2 px bar tick at x (r5), rows 0..19; keeps r4, r5
    sts.l pr,@-r15
    mov #0,r6
    mov #19,r7
    mov.w K_red,r0
    bsr cv_vline
    nop
    add #1,r5
    mov.w K_216,r1
    cmp/ge r1,r5
    bt ct_out
    mov #0,r6
    mov #19,r7
    mov.w K_red,r0
    bsr cv_vline
    nop
ct_out:
    add #-1,r5
    lds.l @r15+,pr
    rts
    nop
cv_marker:                      ; white centre marker x 107..109 (over the waveform's playhead), rows 0..19
    sts.l pr,@-r15
    mov #107,r5
cm_loop:
    mov #0,r6
    mov #19,r7
    mov.w K_white,r0
    bsr cv_vline
    nop
    add #1,r5
    mov r5,r0
    cmp/eq #110,r0
    bf cm_loop
    lds.l @r15+,pr
    rts
    nop
cv_ocbi:                        ; r4 = canvas (cacheable address): invalidate its 270 cache lines
    mov.w K_lines,r1
co_loop:
    .word 0x0493                ; ocbi @r4
    dt r1
    bf/s co_loop
    add #32,r4
    rts
    nop
.align 2
K_trans:
    .word {C_TRANS}
K_words:
    .word {CSZ // 4}
K_lineoff:
    .word {9 * 432}
K_stride:
    .word 432
K_red:
    .word {C_RED}
K_216:
    .word 216
K_white:
    .word {C_WHITE}
K_lines:
    .word {CSZ // 32}

; ------------------------------------------------------------------ draw_master(r4 = canvas P2)
draw_master:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov r4,r8
    mov.w D_orange,r5
    bsr cv_clear
    nop
    mov.l D_self,r1
    mov.l @r1,r0
    cmp/eq #1,r0
    bt dm_mark                  ; this deck is the master
    mov.l D_mnum,r1
    mov.b @r1,r9
    extu.b r9,r9                ; master player
    tst r9,r9
    bt dm_mark
    mov.l D_rec,r10
    mov r10,r1
    add #21,r1
    mov.b @r1,r0
    extu.b r0,r0
    cmp/eq r9,r0
    bf dm_mark                  ; the record is another player's (old master)
    mov.l D_mbar,r0             ; the master's bar length from its BPM x pitch, as the MK2 (not the beat
    jsr @r0                     ; packet's next-beat ms = the time at pitch 0, which lets a pitched master's ticks run apart)
    nop
    mov r0,r11                  ; bar length (ms), 0 = none or outside 600..8000 ms
    tst r0,r0
    bt dm_mark
    mov r10,r1
    add #20,r1
    mov.b @r1,r12
    extu.b r12,r12              ; beat in bar of that beat
    tst r12,r12
    bt dm_mark
    mov #4,r1
    cmp/hi r1,r12
    bt dm_mark
    mov.l D_gettim,r1
    mov.l D_tbuf,r10            ; (the record pointer is no longer needed; r10 survives the call)
    jsr @r1
    mov r10,r4
    mov.l @(4,r10),r13          ; now
    mov.l D_mtime,r1
    mov.l @r1,r0
    sub r0,r13                  ; e = now - arrival
    cmp/pz r13
    bt dm_e1
    mov #0,r13
dm_e1:
    mov r11,r0
    shlr r0                     ; two beat lengths = half a bar
    cmp/hi r0,r13
    bf dm_e2
    mov #0,r13                  ; no beat for two beat lengths: the last beat stays at the marker
dm_e2:
    mov #-16,r14                ; k
dm_loop:
    mov r14,r0
    mul.l r11,r0
    sts macl,r0
    add #2,r0
    shar r0
    shar r0                     ; round(k * bar / 4), the MK2's bar / 4.0 * k + 0.5
    sub r13,r0                  ; k * len - e (ms from now)
    mov.w D_inv20,r1
    mul.l r1,r0
    sts macl,r0
    mov #-16,r1
    shad r1,r0                  ; / 20
    add #108,r0                 ; the marker's x
    cmp/pz r0
    bf dm_next
    mov.w D_216,r1
    cmp/ge r1,r0
    bt dm_next
    mov r0,r5
    mov r12,r0
    add #-1,r0
    add r14,r0
    tst #3,r0
    bt dm_bar
    mov r8,r4
    mov #11,r6
    mov.w D_lav,r0
    bsr cv_vline
    mov #19,r7
    bra dm_next
    nop
dm_bar:
    bsr cv_tick2
    mov r8,r4
dm_next:
    add #1,r14
    mov r14,r0
    cmp/eq #17,r0
    bf dm_loop
dm_mark:
    bsr cv_marker
    mov r8,r4
    mov.l @r15+,r14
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
D_orange:
    .word {C_ORANGE}
D_inv20:
    .word 3277
D_216:
    .word 216
D_lav:
    .word {C_LAV}
.align 4
D_self:
    .long {SELF_MASTER:#x}
D_mnum:
    .long {MASTER_NUM:#x}
D_rec:
    .long {MREC:#x}
D_tbuf:
    .long {PMS + 8:#x}
D_gettim:
    .long {GETTIM:#x}
D_mtime:
    .long {MTIME:#x}
D_mbar:
    .long {AREA2:#x}                ; m_bar (the first routine of the UI area)

; ------------------------------------------------------------------ draw_own(r4 = canvas P2)
draw_own:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov r4,r8
    mov.w E_blue,r5
    bsr cv_clear
    nop
    mov.l E_state,r1
    mov.l @r1,r0                ; own beat in bar (0 = no beat info)
    tst r0,r0
    bt do_mark
    mov #4,r1
    cmp/hi r1,r0
    bt do_mark
    mov.l E_mnum,r1             ; like the MK2: no own ticks without a tempo master (this deck or another)
    mov.b @r1,r0
    tst r0,r0
    bf do_linked
    mov.l E_self,r1
    mov.l @r1,r0
    cmp/eq #1,r0
    bf do_mark
do_linked:
    mov.l E_ctx,r1
    mov.w E_gridoff,r0
    mov.l @(r0,r1),r9           ; beat grid object
    add #12,r0
    mov.l @(r0,r1),r13          ; the GRID offset (ms, ctx +0x3b4): a beat lies at its entry's ms + this offset
    bsr is_ram
    mov r9,r0
    bf do_mark
    mov.l @(4,r9),r10           ; count
    tst r10,r10
    bt do_mark
    mov.w E_cmax,r1
    cmp/hi r1,r10
    bt do_mark
    mov.l @(16,r9),r11          ; entries
    bsr is_ram
    mov r11,r0
    bf do_mark
    mov.l E_pos,r1
    mov.l @r1,r12               ; position (ms)
    sub r13,r12                 ; - the GRID offset: the entries' ms compare with it as they are
    mov #0,r1                   ; binary search: first entry with ms > pos
    mov r10,r2
bs_loop:
    cmp/hs r2,r1
    bt bs_done
    mov r1,r3
    add r2,r3
    shlr r3
    mov r3,r0
    shll2 r0
    shll2 r0
    add r11,r0
    mov.l @(4,r0),r0
    cmp/gt r12,r0
    bf bs_lo
    bra bs_loop
    mov r3,r2
bs_lo:
    mov r3,r1
    bra bs_loop
    add #1,r1
bs_done:
    mov r1,r13
    add #-1,r13                 ; i: the beat at or before pos (-1 = before the first)
    mov r13,r0
    cmp/pz r0
    bt do_ci
    mov #0,r0
do_ci:
    shll2 r0
    shll2 r0
    add r11,r0
    mov.l @r0,r4
    shlr16 r4                   ; the grid BPM x100 there
    mov.w E_def,r14             ; scale (x / 65536 px per ms): 1/20 at the grid's own speed
    mov.l E_bpm10,r1
    mov.l @r1,r5
    tst r5,r5
    bt do_scale
    tst r4,r4
    bt do_scale
    shll16 r4
    mov.w E_200,r1
    mul.l r1,r5
    bsr udiv                    ; (bpm100 << 16) / (bpm10 * 200)
    sts macl,r5
    mov r0,r14
    mov.w E_cmax,r1             ; (the scale limit: 0x4000 as the count limit)
    cmp/hi r1,r14
    bf do_scale
    mov r1,r14
do_scale:
    mov r13,r9
    add #-16,r9                 ; j
do_loop:
    cmp/pz r9
    bf do_next
    cmp/ge r10,r9
    bt do_mark
    mov r9,r0
    shll2 r0
    shll2 r0
    add r11,r0
    mov.l @(4,r0),r1
    sub r12,r1                  ; beat - pos (ms)
    mov.w E_dtmax,r2
    cmp/gt r2,r1
    bt do_mark
    neg r2,r2
    cmp/ge r2,r1
    bf do_next
    mul.l r14,r1
    sts macl,r1
    mov #-16,r2
    shad r2,r1
    add #108,r1                 ; the marker's x
    cmp/pz r1
    bf do_next
    mov.w E_216,r2
    cmp/ge r2,r1
    bt do_next
    mov r1,r5
    mov.w @r0,r0                ; beat in bar
    cmp/eq #1,r0
    bt do_bar
    mov r8,r4
    mov #1,r6
    mov.w E_lav,r0
    bsr cv_vline
    mov #8,r7
    bra do_next
    nop
do_bar:
    bsr cv_tick2
    mov r8,r4
do_next:
    add #1,r9
    mov r13,r0
    add #18,r0
    cmp/ge r0,r9
    bf do_loop
do_mark:
    bsr cv_marker
    mov r8,r4
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
is_ram:                         ; T = (0x0c000000 <= r0 < 0x10000000); clobbers r0, r1
    shlr16 r0
    shlr8 r0
    add #-12,r0
    mov #3,r1
    cmp/hi r1,r0
    movt r0
    rts
    cmp/eq #0,r0
udiv:                           ; r0 = r4 / r5 (unsigned, r5 != 0); clobbers r1-r4, r6
    mov #0,r0
    mov #0,r1
    mov #32,r2
    mov #-31,r6
ud_loop:
    shll r1
    mov r4,r3
    shld r6,r3
    or r3,r1
    shll r4
    shll r0
    cmp/hs r5,r1
    bf ud_next
    sub r5,r1
    add #1,r0
ud_next:
    dt r2
    bf ud_loop
    rts
    nop
.align 2
E_blue:
    .word {C_BLUE}
E_gridoff:
    .word {GRID_OFF}
E_cmax:
    .word 0x4000
E_def:
    .word 3277
E_200:
    .word 200
E_dtmax:
    .word 10000
E_216:
    .word 216
E_lav:
    .word {C_LAV}
.align 4
E_state:
    .long {STATE:#x}
E_ctx:
    .long {MIDCTX:#x}
E_pos:
    .long {ST_POS:#x}
E_bpm10:
    .long {ST_BPM10:#x}
E_mnum:
    .long {MASTER_NUM:#x}
E_self:
    .long {SELF_MASTER:#x}
"""

# ================================================================================================ UI + storage (AREA2)
pack_next_src = u32(REC_PACK + 6) if PACK_HOOKED else None
unpack_next_src = u32(REC_UNPACK + 8) if UNPACK_HOOKED else None

asm2 = f"""
; ------------------------------------------------------------------ m_bar(r9 = master player) -> r0 = bar length ms, 0 = none / not 600..8000
; The XDJ-1000MK2's master row (phase meter data model FUN_09545808 at 0x09545d24): its status record
; 0x0c7b6f04 + player * 0x124 gives bpm100_eff = pitch (+0x8c, 0x100000 = 0 %) * (+0x90 & 0x7fffffff, BPM x 100)
; / 0x100000 (64 bit), then bar = (60000000 / bpm100_eff * 400 + 500) / 1000 and a beat = bar / 4.0. The 700's status
; record (0x0a8d0150 + player * 0x11c, writer 0x08cf6b48) holds the same byte-swapped packet words at +0x8c / +0x90.
; Clobbers r1-r6. (In the UI area, at its start = AREA2: the renderer area is full in Combined - the 1-beat arrows
; use the bytes after it. udiv stays in the renderer, called through M_udiv.)
m_bar:
    sts.l pr,@-r15
    mov.l M_stat,r1
    mov.w M_size,r0
    mul.l r9,r0
    sts macl,r0
    add r0,r1                   ; the master player's status record
    mov.w M_o8c,r0
    mov.l @(r0,r1),r2           ; pitch
    add #4,r0
    mov.l @(r0,r1),r3
    mov.l M_mask,r0
    and r0,r3                   ; BPM x 100
    dmulu.l r2,r3
    sts macl,r4
    sts mach,r5
    shlr16 r4
    shlr2 r4
    shlr2 r4
    shll8 r5
    shll2 r5
    shll2 r5
    or r5,r4                    ; bpm100_eff = pitch * bpm100 >> 20
    tst r4,r4
    bt mb_none
    mov r4,r5
    mov.l M_60m,r4
    mov.l M_udiv,r0
    jsr @r0
    nop                         ; 60000000 / bpm100_eff (0.1 ms per beat)
    mov.w M_400,r1
    mul.l r1,r0
    sts macl,r4
    mov.w M_500,r1
    add r1,r4
    mov.w M_1000,r5
    mov.l M_udiv,r0
    jsr @r0
    nop                         ; bar length (ms)
    mov.w M_pmin,r1
    cmp/hs r1,r0
    bf mb_none
    mov.w M_pmax,r1
    cmp/hi r1,r0
    bt mb_none                  ; bar length limits 600..8000 ms
    lds.l @r15+,pr
    rts
    nop
mb_none:
    mov #0,r0
    lds.l @r15+,pr
    rts
    nop
.align 2
M_size:
    .word 0x11c
M_o8c:
    .word 0x8c
M_400:
    .word 400
M_500:
    .word 500
M_1000:
    .word 1000
M_pmin:
    .word 600
M_pmax:
    .word 8000
.align 4
M_stat:
    .long 0x0a8d0150
M_mask:
    .long 0x7fffffff
M_60m:
    .long 60000000
M_udiv:
    .long @@UDIV@@

; ------------------------------------------------------------------ settings record packer (chained in front of stage 1's hook)
pm_pack:                        ; FUN_08d69b92 entry: byte 7 bit 2 of the CURRENT record buffer = TYPE 2, byte 5 bit 6 =
    mov.l S_idx,r1              ; STACKED; r4.. untouched (the packer's arguments)
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; index * 40
    mov.l S_buf,r1
    add r1,r2
    mov.b @(5,r2),r0
    and #0xbf,r0
    mov.b r0,@(5,r2)            ; STACKED's bit cleared
    mov.b @(7,r2),r0
    and #251,r0
    mov r0,r3
    mov.l S_pms,r1
    mov.b @(1,r1),r0
    cmp/eq #{VALID - 256},r0
    bf pk_put
    mov.b @r1,r0
    cmp/eq #1,r0
{"""    bt pk_t2
    cmp/eq #2,r0
    bf pk_put
    mov.b @(5,r2),r0
    or #0x40,r0
    bra pk_put
    mov.b r0,@(5,r2)            ; STACKED: byte 5 bit 6
""" if PM_ST else """    bf pk_put                   ; (TW_PM_STACKED=0) TYPE 2 or TYPE 1; byte 5 bit 6 stays clear
"""}pk_t2:
    mov #4,r0
    or r0,r3
pk_put:
    mov r3,r0
    mov.b r0,@(7,r2)
    mov.l S_pack_next,r0
    jmp @r0
    nop
pm_pack_replay:                 ; (stock app without stage 1) the displaced pushes, then the packer
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l S_pack_cont,r0
    jmp @r0
    nop
; ------------------------------------------------------------------ settings record reader (boot), r4 = record bytes, r5 = flag
pm_unpack:
    mov #0,r0
    tst r5,r5
    bt pu_put                   ; no record applied: TYPE 1
    mov.b @(7,r4),r0
    tst #4,r0
{"""    bt pu_s
    bra pu_put
    mov #1,r0                   ; byte 7 bit 2: TYPE 2
pu_s:
    mov.b @(5,r4),r0
    tst #0x40,r0
    movt r0
    xor #1,r0
    add r0,r0                   ; byte 5 bit 6: STACKED (2), else TYPE 1
""" if PM_ST else """    movt r0
    xor #1,r0                   ; (TW_PM_STACKED=0) byte 7 bit 2: TYPE 2, else TYPE 1 (byte 5 bit 6 ignored)
"""}pu_put:
    mov.l S_pms,r1
    mov.b r0,@r1
    mov #{VALID - 256},r0
    mov.b r0,@(1,r1)
    mov #0,r0
    mov.b r0,@(4,r1)            ; PMS is uninitialised RAM at boot: clear the "records redirected" flag so the renderer
    mov.b r0,@(5,r1)            ; (and the double-buffer parity) start clean -- else the scroll meter skips pm_redir and the
    mov.l S_unpack_next,r0      ; stock box images stay wired up and flash
    jmp @r0
    nop
pm_unpack_replay:               ; (stock app without stage 1) push r13, r14, pr; tst r5,r5; bt/s skip; mov r4,r13
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    tst r5,r5
    bt/s pur_skip
    mov r4,r13
    mov.l S_unpack_cont,r0
    jmp @r0
    nop
pur_skip:
    mov.l S_unpack_skip,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_pms:
    .long {PMS:#x}
S_pack_next:
    .long {(pack_next_src if PACK_HOOKED else 'pm_pack_replay') if PACK_HOOKED else 'pm_pack_replay'}
S_pack_cont:
    .long {REC_PACK_CONT:#x}
S_unpack_next:
    .long {unpack_next_src if UNPACK_HOOKED else 'pm_unpack_replay'}
S_unpack_cont:
    .long {REC_UNPACK_CONT:#x}
S_unpack_skip:
    .long {REC_UNPACK_SKIP:#x}

; ------------------------------------------------------------------ MYSETTING.DAT
ms_save_tail:                   ; jmp from FUN_08d994a8's tail, r7 = body + 0x23: +0x25 = 0x80 | type, +0x26/+0x27 = 0
    mov.l F_pms,r1              ; (type 0..2; anything else saves TYPE 1)
    mov #0,r2
    mov.b @(1,r1),r0
    cmp/eq #{VALID - 256},r0
    bf st_put
    mov.b @r1,r0
{"""    and #3,r0
    cmp/eq #3,r0
    bt st_put
""" if PM_ST else """    and #1,r0                   ; (TW_PM_STACKED=0) 0x80 / 0x81 only
"""}    mov r0,r2
st_put:
    mov r2,r0
    or #128,r0
    mov.b r0,@({PM_BODY - 0x23},r7)
    mov #0,r0
    mov.b r0,@(3,r7)
    mov.b r0,@(4,r7)
    lds.l @r15+,pr
    mov.l @r15+,r14
    rts
    mov.l @r15+,r13
ms_load:                        ; = FUN_08d995b6(r4 = body): MY SETTINGS LOAD from the stick
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov r4,r8
    mov.l F_load_next,r1
    jsr @r1
    nop
    cmp/eq #1,r0
    bf ml_out
    mov.l r0,@-r15
    bsr pm_frombody
    mov r8,r4
    mov.l @r15+,r0
ml_out:
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
ms_link:                        ; = FUN_08da4de0(): MY SETTINGS from rekordbox over LINK (body 0x0ba339ec)
    sts.l pr,@-r15
    mov.l F_link_next,r1
    jsr @r1
    nop
    cmp/eq #1,r0
    bf mk_out
    mov.l r0,@-r15
    mov.l F_body,r4
    bsr pm_frombody
    nop
    mov.l @r15+,r0
mk_out:
    lds.l @r15+,pr
    rts
    nop
pm_frombody:                    ; r4 = MYSETTING body: apply +0x25 when it carries a value (bit 7: 0x81 TYPE 2, 0x82 STACKED,
                                ; else TYPE 1).
                                ; No pack here (not a `jmp` into the whole packer chain): the stock
                                ; callers pack the settings record right after a successful apply (0x08d98006, 0x08d98434,
                                ; 0x08d9e2b6), once, with every field (the MK2's callers do the same, pool 0x094fbcec)
    mov r4,r1
    add #{PM_BODY},r1
    mov.b @r1,r0
    tst #128,r0
    bt pf_out
    and #127,r0
    cmp/eq #1,r0
{"""    bt pf_set
    cmp/eq #2,r0
    bt pf_set
    mov #0,r0
""" if PM_ST else """    movt r0                     ; (TW_PM_STACKED=0) 0x81 TYPE 2, any other value TYPE 1
"""}pf_set:
    mov.l F_pms,r1
    mov.b r0,@r1
    mov #{VALID - 256},r0
    mov.b r0,@(1,r1)
pf_out:
    rts
    nop
.align 4
F_pms:
    .long {PMS:#x}
F_load_next:
    .long {LOAD_NEXT:#x}
F_link_next:
    .long {LINK_NEXT:#x}
F_body:
    .long {BODY_LINK:#x}

; ------------------------------------------------------------------ MY SETTINGS row: getter / setter for the one engine
; (the row, its sub-list and the push / build hooks are the shared MY SETTINGS engine
; lib/xdjtools/ms_engine.py, installed once by the last stage; this stage only owns the value)
pm_get:                         ; r0 = the current option: 1 = TYPE 2, 2 = STACKED (when set), else 0 = TYPE 1
    mov.l G_pms,r1
    mov.b @(1,r1),r0
    cmp/eq #{VALID - 256},r0
    bf pg_one
    mov.b @r1,r0
{"""    extu.b r0,r0
    mov #3,r1
    cmp/hs r1,r0
    bt pg_one
    rts
    nop
""" if PM_ST else """    cmp/eq #1,r0
    rts
    movt r0                     ; (TW_PM_STACKED=0) 1 = TYPE 2, else 0: never 2
"""}pg_one:
    rts
    mov #0,r0
pm_set:                         ; r4 = type 0 / 1 / 2: the type, valid, then the record (flash); r0 = 0 (never the stick)
    sts.l pr,@-r15
    mov.l G_pms,r1
    mov r4,r0
{"" if PM_ST else """    cmp/eq #1,r0
    movt r0                     ; (TW_PM_STACKED=0) r4 == 1: TYPE 2, anything else (2 STACKED incl.): TYPE 1
"""}    mov.b r0,@r1
    mov #{VALID - 256},r0
    mov.b r0,@(1,r1)
    mov.l G_pack,r1
    jsr @r1
    nop
    lds.l @r15+,pr
    rts
    mov #0,r0
.align 4
G_pms:
    .long {PMS:#x}
G_pack:
    .long {REC_PACK:#x}
"""

a1 = Asm(AREA1); a1.src(asm1); code1 = a1.assemble()
assert AREA1 + len(code1) <= AREA1_END, f"renderer {len(code1):#x} B"
assert set(img[AREA1 - B:AREA1 + len(code1) - B]) == {0xff}, "renderer cave not free"
a2 = Asm(AREA2); a2.src(asm2.replace('@@UDIV@@', f"{a1.labels['udiv']:#x}")); code2 = a2.assemble()
assert a2.labels['m_bar'] == AREA2, 'm_bar must open the UI area (D_mbar)'
assert AREA2 + len(code2) <= AREA2_END, f"UI {len(code2):#x} B"
put_bytes(AREA1, code1)
put_bytes(AREA2, code2)
L1, L2 = a1.labels, a2.labels

# ------------------------------------------------------------------------------------------------ hooks
put32(VIEW_MAIN_POOL, L1['pmv_main'])
assert VIEW_PERF % 4 == 0                        # the literal of `mov.l @(1,pc),r0` is the 4-aligned word at +8
put_bytes(VIEW_PERF, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L1['pmv_perf']))
if PACK_HOOKED:
    put32(REC_PACK + 6, L2['pm_pack'])
else:
    assert REC_PACK % 4 == 2 and ((REC_PACK & ~3) + 8) == REC_PACK + 6
    put_bytes(REC_PACK, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L2['pm_pack']))
if UNPACK_HOOKED:
    put32(REC_UNPACK + 8, L2['pm_unpack'])
else:
    assert REC_UNPACK % 4 == 0
    put_bytes(REC_UNPACK, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L2['pm_unpack']))
# SAVE tail: mov.l @(1,pc),r0 at SAVE_TAIL (literal at SAVE_TAIL+6, 4-aligned) / jmp @r0 / nop
assert SAVE_TAIL % 4 == 2 and ((SAVE_TAIL & ~3) + 8) == SAVE_TAIL + 6
put_bytes(SAVE_TAIL, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L2['ms_save_tail']))
for p in LOAD_POOLS:
    put32(p, L2['ms_load'])
put32(LINK_POOL, L2['ms_link'])
assert (u32(POOL_SHOW), u32(POOL_PUSH), u32(POOL_BUILD)) == (SHOW, PUSH, BUILD), \
    'MY SETTINGS pool words already hooked: the engine (ms_engine) is their only writer (audit T4-6)'

open(sys.argv[2], 'wb').write(img)
syms = {'AREA1': AREA1, 'AREA2': AREA2, 'PMS': PMS, 'CANV': CANV, 'CSZ': CSZ, 'VALID': VALID,
        'STOCK_OFF': STOCK_OFF, 'chain': {'view_main': VIEW_MAIN_NEXT, 'load': LOAD_NEXT, 'link': LINK_NEXT,
                                          'pack': pack_next_src or L2['pm_pack_replay'],
                                          'unpack': unpack_next_src or L2['pm_unpack_replay']}}
syms.update({k: v for k, v in L1.items()})
syms.update({k: v for k, v in L2.items()})
if not PM_ST:
    syms['PM_STACKED'] = 0                       # (TW_PM_STACKED=0) read by the later stages' builders / checks
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"phasemeter: renderer {AREA1:#x}..{AREA1 + len(code1):#x} ({len(code1)} B), UI {AREA2:#x}..{AREA2 + len(code2):#x} "
      f"({len(code2)} B); canvases {CANV:#x}..{CANV + 4 * CSZ:#x}, state {PMS:#x}; packer {'chained' if PACK_HOOKED else 'hooked'}, "
      f"unpacker {'chained' if UNPACK_HOOKED else 'hooked'}{'' if PM_ST else '; TYPE 1 / TYPE 2 only (TW_PM_STACKED=0)'}")
print("sha256", hashlib.sha256(img).hexdigest())
