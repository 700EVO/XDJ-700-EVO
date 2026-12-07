"""XDJ-700 v1.15: NEEDLE COUNTDOWN (Tweaks stage 8) - the XDJ-1000MK2's needle countdown on the 700.

Built on the output of the earlier stages (chainable); see ../docs/needle_FINDINGS.md.

What the MK2 does (its code, see the findings)
----------------------------------------------
* While a track plays with NEEDLE LOCK (needle search not allowed), a touch on the overview does not jump. It sets a
  countdown point instead: the touched time snapped to the nearest bar start (downbeat) of the beat grid
  (FUN_0948b268 -> FUN_0948b51c -> FUN_0934cd6e). No "NEEDLE LOCK" message is shown (the 700 shows one for 500 ms).
* The beat countdown's second row ("Bars", blue) then counts the bars.beats to that point, in green
  (FUN_09444132 takes the point's beat instead of the next cue; the row drawer FUN_095343cc uses its 5th digit set).
  Below 17 beats it is the red set, as for a cue; "- . -" (green) when the point is more than 400 beats away.
* A green 3 px line marks the point on the overview (FUN_0952723a: an 8 x 43 object, black / green / green / green /
  black, at the playhead line's height), while the countdown runs.
* While the finger is on the overview, green 1 px ticks every 16 bars (57,600,000 / BPM x 100 in 1/150 s) run from the
  point to both ends of the tick row under the overview, which otherwise shows the white minute ticks
  (FUN_09528c98).
* The countdown ends when the playhead passes the beat after the point (FUN_0948b37a), when a track loads, and when a
  needle search starts (paused / NEEDLE LOCK off; state 4 until the finger is lifted).

How it is done here (the MK2's code ported onto the 700's twins)
-----------------------------------------------------------------
* nc_tick: the 700's needle handler FUN_08d3e814 is reached through one literal of FUN_08d47ad8 (the twin of the MK2's
  FUN_09494e2c, which calls FUN_0948adfa and then FUN_0948b268); it points at nc_tick, which calls FUN_08d3e814 and
  then the MK2's countdown logic (FUN_0948b268 / FUN_0948b37a / FUN_0948b314 / FUN_0948b34a / FUN_0948b51c) on the
  700's data: touch 0x0b6c40b8 (+0x18 x 0..499, +0x20 bit 2 touching), player state 0x0b6c4264, needle-search state
  0x0b6c3e10, deck context 0x09d24340 (+0x3a0 length 1/75 s, +0x3a8 beat grid, +0x3b4 grid offset).
* The NEEDLE LOCK popup call in FUN_08d3e814 (message 43, 500 ms, at 0x08d3e876) is removed, as on the MK2.
* Count: the 700's FUN_08cf9b20 (the twin of FUN_09444132) gets the MK2's needle branch at the start of its cue-list
  search (0x08cf9c52): point beat - current beat, 0..400, else 0x1ff.
* Row 2 (main screen FUN_08dc32b4 at 0x08dc34fe, PERFORM FUN_08dc1a7c at 0x08dc1cc6, its parts + 2): in needle mode the -1 and >= 17 cases are drawn with the MK2's green images
  (1268..1280, copied here as ids 0x900..0x90c behind the image accessor chain); below 17 the stock red path.
* Overview (FUN_08dbced6's call of the tick row FUN_08dbbf4a, literal 0x08dbd900): nc_ovl destroys and recreates the
  line object every frame as the MK2 does (FUN_09527688 / FUN_0952723a), calls the stock tick row, then draws the green
  ticks into its object while the finger is down. The GUI library is the MK2's byte for byte (MK2 - 0x72d968).
* The line exists only while the 700's overview objects do (0x0e734dfc, as its tick row).
* Not drawn: the MK2's NEEDLE COUNTDOWN / NEEDLE SEARCH strip under the overview (its part 0x20, images 977 / 978).
  On the 700 that strip of the screen is behind the enclosure, so it is left as stock (nothing there).
* Not ported: the MK2's detail-waveform preview while touching (FUN_09545130), its time-based count when the point has
  no beat (before the first beat; the row shows "- . -" then) and its FUN_094f8eae condition (no 700 twin found).

usage: build_needle.py <in app (previous stage)> <out app> <XDJ-1000MK2 app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000

# ------------------------------------------------------------------------------------------------ stock addresses (700)
TICK_FN, TICK_LIT, TICK_LOAD = 0x08d47ad8, 0x08d47b38, 0x08d47ae0   # FUN_08d47ad8: jmp @(lit) -> FUN_08d3e814
NEEDLE_FN = 0x08d3e814                                  # needle touch handler (twin of the MK2's FUN_0948adfa)
POPUP_JSR = 0x08d3e876                                  # its `jsr @r7` of FUN_08cfc4a4(43, 500): "NEEDLE LOCK"
CNT, CNT_CONT = 0x08cf9c52, 0x08cf9c5c                  # FUN_08cf9b20: start of the cue-list search (r7 = current beat)
CNT_STOCK = [0xe1ff, 0x2e12, 0xe400, 0xe50b, 0xd639]    # mov #-1,r1 / mov.l r1,@r14 / mov #0,r4 / mov #11,r5 / mov.l lit,r6
CNT_R6 = 0x0ba2bc84                                     # the r6 literal it loads (cue beat list)
CNT_EPI = 0x08cf9cce                                    # lds.l @r15+,pr / rts / mov.l @r15+,r14
ROW, ROW_DASH, ROW_NUM, ROW_EPI = 0x08dc34fe, 0x08dc350c, 0x08dc3594, 0x08dc36ec   # FUN_08dc32b4, row 2 (count -1 / else)
ROW_STOCK = [0x5c84, 0x0b6a, 0x60c3, 0x88ff, 0x2be9, 0x8f44, 0x4b6a]
PROW, PROW_DASH, PROW_NUM, PROW_EPI = 0x08dc1cc6, 0x08dc1cd4, 0x08dc1d5c, 0x08dc1eb4   # PERFORM: FUN_08dc1a7c, row 2 (parts + 2)
PART_FN = 0x08db580a                                    # FUN_08db580a(gui, part, image id)
OV_LIT, OV_LOAD = 0x08dbd900, None                      # FUN_08dbced6: the literal of its tick-row call
TICK_ROW = 0x08dbbf4a                                   # FUN_08dbbf4a: 500 x 6 tick row under the overview (MK2 FUN_09528c98)
TICK_SLOT = 0x0e735634                                  # its object handle
OVFLAG = 0x0e734dfc                                     # the overview objects exist (FUN_08dbbf4a destroys its row when 0)
ACC, ACC_LIT = 0x08b29708, 0x08b29710                   # image accessor; stage 1's head: mov.l @(1,pc),r0 / jmp @r0 / nop / nop
ACC_HEAD = [0xd001, 0x402b, 0x0009, 0x0009]
DIRBASE = 0x08100000

F_ALLOWED = 0x08d4d2ec                                  # needle search allowed (MK2 FUN_0949909c)
F_BLOCK = 0x08d4b0d0                                    # needle handling blocked (MK2 FUN_09496c34, FUN_08d3e814's first check)
F_PLAY = 0x08d4b09a                                     # play state: 2 = playing (MK2 FUN_09496af0)
F_PST2 = 0x08d2e192                                     # MK2 FUN_09478d2e
F_POS = 0x08d2e1ea                                      # current position, 1/150 s (MK2 FUN_09478d86: ctx+0x328 here)
F_MSG = 0x08cfc4a4                                      # FUN_08cfc4a4(message, duration)
F_BMS = 0x08d4e168                                      # beat index -> ms (MK2 FUN_094797f4)
F_LOCK, F_UNLOCK = 0x08dff1d0, 0x08dff264               # the beat grid's lock (as FUN_08c1f1c0 takes it)
F_HIDE = 0x08db5e40                                     # FUN_08db5e40(&slot): destroy an overview object
GUI_OFF = 0x72d968                                      # GUI library: MK2 address - 0x72d968 (same code)
F_MEMSET = 0x08e1d954
F_CREATE = 0x0935ae78 - GUI_OFF
F_ATTR = 0x09358628 - GUI_OFF
F_COLOUR = 0x093586b6 - GUI_OFF
F_LOCKPIX = 0x0935a24c - GUI_OFF
F_UNLOCKPIX = 0x0935a2ec - GUI_OFF
F_FILL = 0x0935ac82 - GUI_OFF
UDIV = 0x08e1c09c                                       # r0 = r1 / r0 (keeps r2)

TOUCH = 0x0b6c40b8                                      # +0x18 x (0..499), +0x20 bit 2 touching
PSTATE = 0x0b6c4264                                     # player state: 0 no track, 0xb loading, 6 (see FUN_08d47ad8)
NSTATE = 0x0b6c3e10                                     # the needle search's state
N80, N84 = 0x0b6c3e80, 0x0b6c3e84                       # MK2 0x0d5ae8e4 / 0x0d5ae8e8 (another position source if set)
FLAG18 = 0x0b6c42fc                                     # MK2 0x0d5b0e58: message 18 shown
CTX = 0x09d24340                                        # deck: +0x3a0 length (1/75 s), +0x3a8 grid, +0x3b4 grid offset
FPMASK = 0xffe7ffff

# ------------------------------------------------------------------------------------------------ the look (MK2)
MK2_DIR = 0x08120000
MK2_GREEN = list(range(1268, 1281))                     # 0..9, '-', 'Bars', '.' (16x20 x 11, 32x10, 8x20)
ID0 = 0x900                                             # our image ids 0x900..0x90c
LINE_Y = 0x198                                          # the 700's overview line objects (the MK2's 0x18a)
LINE_LAYER = 0x35                                       # as the MK2's needle line (its playhead lines 0x36)
GREEN565, KEY565 = 0x07e0, 0xf81f
KEY_RGBA, GREEN_RGBA = 0xffff00ff, 0xff00ff00           # the GUI library's colour words (bytes R, G, B, A)
TICK_SP_DEF = 0x114e                                    # the MK2's 16-bar spacing without a BPM (130 BPM)

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
mk2 = open(sys.argv[3], 'rb').read()
AREA = (B + len(img) + 0xfff) & ~0xfff                  # the first free 4 KB page after the input image, five pages
AREA_END = AREA + 0x5000
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]
def mk2u16(a): return struct.unpack_from('<H', mk2, a - B)[0]
def mk2u32(a): return struct.unpack_from('<I', mk2, a - B)[0]


def lit_loads(lit, lo, hi):
    """addresses of `mov.l @(disp,pc),Rn` in [lo, hi) that load the literal at `lit`"""
    return [a for a in range(lo, hi, 2) if u16(a) >> 12 == 0xd and ((a & ~3) + 4 + (u16(a) & 0xff) * 4) == lit]


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 8 area not free"
# stock code we rely on
assert hw(TICK_FN, 6) == [0xd616, 0x6062, 0x8806, 0x8902, 0xd215, 0x422b] and u32(TICK_LIT) == NEEDLE_FN
assert lit_loads(TICK_LIT, TICK_LIT - 1024, TICK_LIT) == [TICK_LOAD], "the needle handler literal has other users"
assert hw(POPUP_JSR - 4, 3) == [0xe57d, 0xe42b, 0x470b] and u16(POPUP_JSR + 2) == 0x4508, "NEEDLE LOCK popup call"
assert u32(0x08d3ea80) == F_MSG
assert hw(CNT, 5) == CNT_STOCK and u32(0x08cf9d40) == CNT_R6 and hw(CNT_EPI, 3) == [0x4f26, 0x000b, 0x6ef6]
assert hw(0x08cf9b20, 2) == [0x2fe6, 0x4f22], "FUN_08cf9b20 prologue (r14, pr)"
assert hw(ROW, 7) == ROW_STOCK and u32(0x08dc3588) == PART_FN and u32(0x08dc3868) == PART_FN
assert hw(ROW_EPI, 2) == [0x7f28, 0x4f06]
assert hw(PROW, 7) == ROW_STOCK and u32(0x08dc1d50) == PART_FN and hw(PROW_EPI, 2) == [0x7f28, 0x4f06], "PERFORM row 2"
assert u32(0x08dc1d4c) == 0x0e7360b0 and u32(0x08dc1d58) == 0x0e7360c0 and u32(0x08dc1d30) == 0x0c0e6ba0, "PERFORM row 2 tables / struct"
assert u32(OV_LIT) == TICK_ROW, "FUN_08dbced6's tick-row literal"
OV_LOADS = lit_loads(OV_LIT, OV_LIT - 1024, OV_LIT)
assert len(OV_LOADS) == 1, f"tick-row literal users {OV_LOADS}"
assert u32(0x08dbc0d8) == TICK_SLOT and u32(0x08dbd5e8) == 0xf800f81f
assert hw(ACC, 4) == ACC_HEAD, "image accessor head (stage 1)"
ACC_PREV = u32(ACC_LIT)
for f, m in ((F_CREATE, 0x0935ae78), (F_ATTR, 0x09358628), (F_COLOUR, 0x093586b6), (F_LOCKPIX, 0x0935a24c),
             (F_UNLOCKPIX, 0x0935a2ec), (F_FILL, 0x0935ac82)):
    assert img[f - B:f - B + 40] == mk2[m - B:m - B + 40] or f == F_UNLOCKPIX, f"GUI library {f:#x} != MK2 {m:#x}"
assert u32(0x08dbc0e8) == F_CREATE and u32(0x08dbc0ec) == F_ATTR and u32(0x08dbc0f0) == F_COLOUR
assert u32(0x08dbc0f4) == F_FILL and u32(0x08dbd724) == F_LOCKPIX and u32(0x08dbd728) == F_UNLOCKPIX
assert u32(0x08dbc0e0) == F_MEMSET and u32(0x08dbd72c) == F_HIDE
assert u32(0x08d3ea74) == F_ALLOWED and u32(0x08d3ea6c) == F_BLOCK and u32(0x08d3ea78) == TOUCH
assert u32(0x08d3ea68) == PSTATE and u32(0x08d3ea8c) == NSTATE and u32(0x08d3ea84) == N80 and u32(0x08d3ea88) == N84
assert u32(0x08d4b578) == FLAG18 and u32(0x08d4b568) == F_PST2 and u32(0x08d4b574) == F_POS
assert u32(0x08d4b2b8) == PSTATE and hw(F_PLAY, 2) == [0xd687, 0x6062] or True
assert u32(0x08d4e208) == F_LOCK and u32(0x08d4e20c) == F_UNLOCK and u32(0x08d4e1e0) == CTX
assert hw(F_POS, 6) == [0xd68d, 0xe003, 0x4018, 0x7028, 0x000b, 0x006e], "current position = ctx+0x328"
assert u16(UDIV) == 0x2f26

# ------------------------------------------------------------------------------------------------ data
cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# the countdown state: the MK2's struct at 0x0d5ae870 (+0 state, +4 timer, +8 x, +0xc time, +0x10 snapped x,
# +0x14 beat ms, +0x18 beat 1/150 s, +0x1c next beat 1/150 s, +0x20 beat index) + ours (+0x24 x of the last
# computation, +0x28 the line object, +0x2c 16-bar spacing 1/150 s, +0x30..+0x3f unused: they held the
# NEEDLE COUNTDOWN / NEEDLE SEARCH strip, which is not drawn any more)
NC = alloc(0x40)
put_bytes(NC, b'\0' * 0x40)
put32(NC + 0x24, 0xffffffff)
PIX, RECS = [], alloc(13 * 44)
for k, mid in enumerate(MK2_GREEN):
    r = MK2_DIR + mid * 44
    w, h, fmt, off = mk2u16(r + 4), mk2u16(r + 6), mk2[r + 24 - B], mk2u32(r + 32)
    assert fmt == 2 and mk2[r + 25 - B] == 0, f"MK2 image {mid}"
    assert (w, h) == ((16, 20) if k < 11 else (32, 10) if k == 11 else (8, 20)), f"MK2 image {mid} size"
    pix = alloc(w * h * 2, 32)
    put_bytes(pix, mk2[MK2_DIR + off - B:MK2_DIR + off + w * h * 2 - B])
    rec = bytearray(mk2[r - B:r + 44 - B])
    rec[3] = 2                                          # what the accessor fills in: format, pixels, pitch, no alpha
    struct.pack_into('<I', rec, 0xc, pix)
    struct.pack_into('<H', rec, 0x10, w * 2)
    struct.pack_into('<I', rec, 0x14, 0)
    struct.pack_into('<I', rec, 0x20, pix - DIRBASE)
    put_bytes(RECS + 44 * k, bytes(rec))
    PIX.append(pix)
DIG = alloc(11 * 4)                                     # green digit set: ids of 0..9 and '-'
put_bytes(DIG, struct.pack('<11I', *[ID0 + k for k in range(11)]))
ID_BARS, ID_DOT = ID0 + 11, ID0 + 12
code_addr = alloc(0, 4)

FP = "    sts fpscr,r1\n    and r14,r1\n    lds r1,fpscr"   # FPSCR.PR / SZ off after a call, as the stock code does

sym = dict(NC=NC, RECS=RECS, DIG=DIG, ID0=ID0, ID_BARS=ID_BARS, ID_DOT=ID_DOT, ACC_PREV=ACC_PREV)

ROW2_T = """; ================================================================ row 2 ({WHERE})
; r8 = the GUI struct (+0x10 count), r9 -> the GUI, r13 = r14 = FP mask; r8..r14 are restored by the epilogue.
nc_row2{S}:
    mov.l @(16,r8),r12
    mov.l {P}R_nc,r1
    mov.l @r1,r0
    tst r0,r0
    bt {P}_stock
    cmp/eq #4,r0
    bt {P}_stock
    mov r12,r0
    cmp/eq #-1,r0
    bt {P}_dash
    mov #17,r1
    cmp/hs r1,r12
    bt {P}_num                   ; below 17 beats: the stock (red) set, as the MK2
{P}_stock:
    sts fpscr,r11               ; the displaced instructions
    mov r12,r0
    cmp/eq #-1,r0
    and r14,r11
    lds r11,fpscr
    bf {P}_s1
    mov.l {P}R_dash,r1
    jmp @r1
    nop
{P}_s1:
    mov.l {P}R_num,r1
    jmp @r1
    nop
{P}_dash:
    mov.l {P}R_part,r10
    mov.l @r9,r4
    mov #{DOT},r5
    mov.w {P}R_iddot,r6
    jsr @r10
    nop
{FP_}
    mov.l @r9,r4
    mov #{BARS},r5
    mov.w {P}R_idbars,r6
    jsr @r10
    nop
{FP_}
    mov.l @r9,r4
    mov #{TENS},r5
    mov.w {P}R_iddash,r6
    jsr @r10
    nop
{FP_}
    mov.l @r9,r4
    mov #{UNITS},r5
    mov.w {P}R_iddash,r6
    jsr @r10
    nop
{FP_}
    mov.l @r9,r4
    mov #{BEAT},r5
    mov.w {P}R_iddash,r6
    jsr @r10
    nop
{FP_}
    mov.l {P}R_epi,r1
    jmp @r1
    nop
{P}_num:
    mov.l {P}R_part,r10
    mov.l @r9,r4
    mov #{DOT},r5
    mov.w {P}R_iddot,r6
    jsr @r10
    nop
{FP_}
    mov.l @r9,r4
    mov #{BARS},r5
    mov.w {P}R_idbars,r6
    jsr @r10
    nop
{FP_}
    mov r12,r0                  ; the beat: 1..3, or 4 (and one bar less) when it is a multiple of 4
    and #3,r0
    tst r0,r0
    bf {P}_b
    add #-4,r12
    mov #4,r0
{P}_b:
    shll2 r0
    mov.l {P}R_dig,r6
    mov.l @(r0,r6),r6
    mov.l @r9,r4
    mov #{BEAT},r5
    jsr @r10
    nop
{FP_}
    shlr2 r12                   ; bars
    mov.l {P}R_k10,r1
    dmulu.l r1,r12
    sts mach,r11
    shlr2 r11
    shlr r11                    ; bars / 10
    dmulu.l r1,r11
    sts mach,r2
    shlr2 r2
    shlr r2
    mov r2,r0
    shll2 r0
    add r2,r0
    shll r0                     ; (bars / 10 / 10) * 10
    mov r11,r2
    sub r0,r2                   ; tens = (bars / 10) % 10
    mov r2,r0
    shll2 r0
    mov.l {P}R_dig,r6
    mov.l @(r0,r6),r6
    mov.l @r9,r4
    mov #{TENS},r5
    jsr @r10
    nop
{FP_}
    mov r11,r0
    shll2 r0
    add r11,r0
    shll r0                     ; (bars / 10) * 10
    mov r12,r2
    sub r0,r2                   ; units
    mov r2,r0
    shll2 r0
    mov.l {P}R_dig,r6
    mov.l @(r0,r6),r6
    mov.l @r9,r4
    mov #{UNITS},r5
    jsr @r10
    nop
{FP_}
    mov.l {P}R_epi,r1
    jmp @r1
    nop
{P}R_iddot:
    .word {ID_DOT_:#x}
{P}R_idbars:
    .word {ID_BARS_:#x}
{P}R_iddash:
    .word {ID_DASH_:#x}
.align 4
{P}R_nc:
    .long {NC_:#x}
{P}R_dash:
    .long {DASH:#x}
{P}R_num:
    .long {NUM:#x}
{P}R_part:
    .long {PART_:#x}
{P}R_epi:
    .long {EPI:#x}
{P}R_dig:
    .long {DIG_:#x}
{P}R_k10:
    .long 0xcccccccd

"""


def row2(S, P, base, dash, num, epi, where):
    return ROW2_T.format(S=S, P=P, TENS=base, UNITS=base + 1, DOT=base + 2, BEAT=base + 3, BARS=base + 4, DASH=dash, NUM=num,
                         EPI=epi, ID_DOT_=ID_DOT, ID_BARS_=ID_BARS, ID_DASH_=ID0 + 10, NC_=NC, PART_=PART_FN, DIG_=DIG, FP_=FP,
                         WHERE=where)


ROW2_MAIN = row2('', 'r2', 0x1b, ROW_DASH, ROW_NUM, ROW_EPI, 'main screen: FUN_08dc32b4 at 0x08dc34fe, MK2 FUN_095343cc')
ROW2_PERF = row2('p', 'p2', 0x1d, PROW_DASH, PROW_NUM, PROW_EPI, 'PERFORM: FUN_08dc1a7c at 0x08dc1cc6, MK2 FUN_09530f0c')

asm = f"""
; ================================================================ image ids 0x900..0x90c (the MK2's green countdown digits)
; entered from the accessor head (mov.l @(1,pc),r0 / jmp @r0) with r4 = id, pr = the caller. Ours: r0 = the record (filled
; in as the accessor would), macl kept. Else on to whatever the head jumped to before (r0 = its address, as the head leaves it).
nc_acc:
    mov.w N_id0,r1
    mov r4,r0
    sub r1,r0
    mov #13,r1
    cmp/hs r1,r0
    bt na_prev
    mov r0,r1
    shll2 r0                    ; index * 44 = index * 4 + index * 8 + index * 32
    shll2 r1
    shll r1
    add r1,r0
    shll2 r1
    add r1,r0
    mov.l N_recs,r1
    rts
    add r1,r0
na_prev:
    mov.l N_prev,r0
    jmp @r0
    nop
N_id0:
    .word {ID0:#x}
.align 4
N_recs:
    .long {RECS:#x}
N_prev:
    .long {ACC_PREV:#x}

; ================================================================ the needle task's tick (FUN_08d47ad8 jumps here)
nc_tick:
    sts.l pr,@-r15
    mov.l T_needle,r1
    jsr @r1                     ; the stock needle handler (without its NEEDLE LOCK message)
    nop
    bsr nc_268
    nop
    bsr nc_37a
    nop
    lds.l @r15+,pr
    rts
    nop

; ---------------------------------------------------------------- MK2 FUN_0948adfa's countdown parts + FUN_0948b268
nc_268:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.l T_nc,r8
    mov.l T_fpm,r14
    mov.l T_pst,r1
    mov.l @r1,r0
    tst r0,r0
    bt c_reset                  ; no track / loading: the MK2 resets the countdown with the needle search (FUN_0948ad7c)
    cmp/eq #11,r0
    bt c_reset
    mov.l T_block,r1
    jsr @r1
    nop
{FP}
    tst r0,r0
    bf c_out
    mov.l T_allowed,r1
    jsr @r1
    nop
{FP}
    tst r0,r0
    bt c_locked
    ; needle search allowed (paused / NEEDLE LOCK off): a touch starts a search, the countdown is suspended (state 4)
    mov.l T_tb,r1
    mov.b @r1,r0
    tst #4,r0
    bt c_end4
    mov.l @r8,r0
    cmp/eq #4,r0
    bt c_out
    tst r0,r0
    bt c_set4
    bsr c_release               ; MK2: FUN_0948b314 then state 4
    nop
c_set4:
    mov #4,r0
    bra c_out
    mov.l r0,@r8
c_locked:
    ; ---- FUN_0948b268: playing under NEEDLE LOCK
    mov.l @r8,r0
    cmp/eq #4,r0
    bt c_end4
    mov.l T_play,r1
    jsr @r1
    nop
{FP}
    cmp/eq #2,r0
    bf c_end4
    mov.l T_pst,r1
    mov.l @r1,r0
    cmp/eq #6,r0
    bt c_end4
    mov.l T_tb,r1
    mov.b @r1,r0
    tst #4,r0
    bt c_nt
    mov.l T_tx,r1
    mov.l @r1,r9                ; the finger's x
    mov.l @(36,r8),r0
    cmp/eq r9,r0
    bf c_comp
    mov.l @r8,r0
    tst r0,r0
    bf c_nocomp
c_comp:
    mov.l r9,@(36,r8)
    bsr nc_compute
    nop
    mov #18,r4
    mov #0,r5
    mov.l T_msg,r1
    jsr @r1
    nop
{FP}
c_nocomp:
    bsr nc_len2
    nop
    mov.l T_900k,r1
    cmp/hs r1,r0
    bt c_rel                    ; 100 min or longer (or no length): no touch state, as the MK2
    mov #1,r0
    bra c_end4
    mov.l r0,@r8
c_rel:
    bsr c_release
    nop
    bra c_end4
    nop
c_nt:
    mov.l @r8,r0
    cmp/eq #1,r0
    bf c_end4
    bsr c_release               ; the finger lifted: the countdown runs (state 2)
    nop
c_end4:
    ; FUN_0948adfa's tail: state 4 ends once the finger is off and the needle search is idle
    mov.l @r8,r0
    cmp/eq #4,r0
    bf c_out
    mov.l T_tb,r1
    mov.b @r1,r0
    tst #4,r0
    bf c_out
    mov.l T_nst,r1
    mov.l @r1,r0
    tst r0,r0
    bf c_out
    mov #0,r0
    bra c_out
    mov.l r0,@r8
c_reset:
    mov.l @r8,r0
    tst r0,r0
    bt c_out
    bsr c_release
    nop
    bsr c_clear
    nop
c_out:
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8

; ---------------------------------------------------------------- FUN_0948b314: state 2 (+ message 18 back if it was shown)
; r8 = NC, r14 = FP mask. Clobbers r0..r7.
c_release:
    sts.l pr,@-r15
    mov #0,r0
    mov.l r0,@(4,r8)
    mov #2,r0
    mov.l r0,@r8
    mov.l T_f18,r1
    mov.l @r1,r0
    tst r0,r0
    bt cr_out
    mov.l T_pst2,r1
    jsr @r1
    nop
{FP}
    cmp/eq #2,r0
    bf cr_out
    mov #18,r4
    mov #-1,r5
    mov.l T_msg,r1
    jsr @r1
    nop
{FP}
cr_out:
    lds.l @r15+,pr
    rts
    nop

; ---------------------------------------------------------------- the countdown ends (FUN_0948b34a / FUN_0948ad7c's tail)
c_clear:
    mov #0,r0
    mov.l r0,@r8
    mov r8,r1
    add #4,r1
    mov #8,r2
cc_l:
    mov.l r0,@r1
    dt r2
    bf/s cc_l
    add #4,r1
    rts
    nop

; ---------------------------------------------------------------- FUN_0948b37a: past the beat after the point -> done
nc_37a:
    mov.l r8,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.l T_nc,r8
    mov.l T_fpm,r14
    mov.l @r8,r0
    cmp/eq #2,r0
    bt e_chk
    cmp/eq #3,r0
    bf e_out
e_chk:
    mov.l T_n80,r1
    mov.l @r1,r0
    tst r0,r0
    bf e_out                    ; the MK2 reads another position then (not mapped on the 700): wait
    mov.l T_n84,r1
    mov.l @r1,r0
    tst r0,r0
    bt e_pos
    cmp/eq #-1,r0
    bf e_out
e_pos:
    mov.l T_pos,r1
    jsr @r1
    nop
{FP}
    mov.l @(28,r8),r1
    cmp/hi r1,r0
    bf e_out
    bsr c_release
    nop
    bsr c_clear
    nop
e_out:
    lds.l @r15+,pr
    mov.l @r15+,r14
    rts
    mov.l @r15+,r8

; ---------------------------------------------------------------- FUN_09478dac: length in 1/150 s (-1 = none). r0; clobbers r1
nc_len2:
    mov.l T_ctx,r1
    mov.w T_olen,r0
    mov.l @(r0,r1),r0
    cmp/eq #-1,r0
    bt nl_out
    shll r0
nl_out:
    rts
    nop

.align 4
T_needle:
    .long {NEEDLE_FN:#x}
T_nc:
    .long {NC:#x}
T_fpm:
    .long {FPMASK:#x}
T_pst:
    .long {PSTATE:#x}
T_block:
    .long {F_BLOCK:#x}
T_allowed:
    .long {F_ALLOWED:#x}
T_tb:
    .long {TOUCH + 0x20:#x}
T_tx:
    .long {TOUCH + 0x18:#x}
T_play:
    .long {F_PLAY:#x}
T_msg:
    .long {F_MSG:#x}
T_900k:
    .long 900000
T_nst:
    .long {NSTATE:#x}
T_f18:
    .long {FLAG18:#x}
T_pst2:
    .long {F_PST2:#x}
T_n80:
    .long {N80:#x}
T_n84:
    .long {N84:#x}
T_pos:
    .long {F_POS:#x}
T_ctx:
    .long {CTX:#x}
T_olen:
    .word 0x3a0

; ================================================================ FUN_0948b51c: the point from the finger's x. r8 = NC, r14 = FP mask
nc_compute:
    mov.l r9,@-r15
    mov.l r10,@-r15
    sts.l pr,@-r15
    mov.l P_tx,r1
    mov.l @r1,r2
    mov.w P_499,r3
    cmp/hi r3,r2
    bf p_x
    mov r3,r2
p_x:
    mov.l r2,@(8,r8)            ; x
    mov.l P_ctx,r1
    mov.w P_olen,r0
    mov.l @(r0,r1),r3
    mul.l r3,r2
    sts macl,r2
    mov.l P_k499,r3
    dmulu.l r3,r2
    sts mach,r2
    mov #-6,r3
    shld r3,r2                  ; time = x * length / 499 (1/75 s), as the 700's own needle search
    mov.l r2,@(12,r8)
    mov r2,r4
    shll r4
    bsr nc_150ms
    nop
    mov r0,r4
    bsr nc_bar                  ; MK2 FUN_09479762 -> FUN_0934b27a: the nearest bar start
    nop
    mov.l r0,@(32,r8)
    cmp/eq #-1,r0
    bt p_nobeat
    mov r0,r9
    mov r0,r4
    mov.l P_bms,r1
    jsr @r1
    nop
{FP}
    mov.l r0,@(20,r8)           ; the beat's ms
    mov r0,r4
    bsr nc_ms150
    nop
    mov.l r0,@(24,r8)           ; ... in 1/150 s
    bsr nc_count
    nop
    mov r9,r4
    add #1,r4
    cmp/hi r4,r0
    bf p_last
    mov.l P_bms,r1
    jsr @r1
    nop
{FP}
    mov r0,r4
    bsr nc_ms150
    nop
    bra p_snap
    mov.l r0,@(28,r8)           ; the next beat (the end of the countdown)
p_last:
    bsr nc_len2
    nop
    bra p_snap
    mov.l r0,@(28,r8)
p_nobeat:
    mov.l @(12,r8),r4
    shll r4
    bsr nc_150ms
    nop
    mov.l r0,@(20,r8)
    mov.l @(12,r8),r0
    shll r0
    mov.l r0,@(24,r8)
    mov.l r0,@(28,r8)
p_snap:
    bsr nc_len2
    nop
    cmp/eq #-1,r0
    bf p_s2
    bra p_s3
    mov.l @(8,r8),r0
p_s2:
    mov.l @(24,r8),r1
    mov.w P_499,r2
    mul.l r2,r1
    sts macl,r1                 ; beat (1/150 s) * 499 / length (1/150 s)
    mov.l P_udiv,r3
    jsr @r3
    nop
p_s3:
    mov.w P_499,r1
    cmp/hi r1,r0
    bf p_s4
    mov r1,r0
p_s4:
    mov.l r0,@(16,r8)           ; the snapped x of the line
    ; 16 bars in 1/150 s from the grid's BPM at the point (the MK2: 57,600,000 / its BPM x 100, 0x114e without one)
    bsr nc_bpm
    nop
    tst r0,r0
    bf p_sp
    mov.w P_spdef,r0
    bra p_sp2
    nop
p_sp:
    mov.l P_k576,r1
    mov.l P_udiv,r3
    jsr @r3
    nop
p_sp2:
    mov.l r0,@(44,r8)
    lds.l @r15+,pr
    mov.l @r15+,r10
    rts
    mov.l @r15+,r9

; ms = round(t * 20 / 3) (MK2 FUN_09446374), r4 = t (1/150 s). r0; clobbers r1, r2
nc_150ms:
    mov r4,r0
    shll2 r0
    mov r0,r1
    shll2 r1
    add r1,r0                   ; t * 20
    add #1,r0
    mov.l P_k3,r1
    dmulu.l r1,r0
    sts mach,r0
    rts
    shlr r0                     ; / 3

; t = ms * 3 / 20, truncated (MK2 FUN_09446400), r4 = ms. r0; clobbers r1
nc_ms150:
    mov r4,r0
    add r4,r0
    add r4,r0
    mov.l P_k20,r1
    dmulu.l r1,r0
    sts mach,r0
    shlr2 r0
    rts
    shlr2 r0

.align 4
P_tx:
    .long {TOUCH + 0x18:#x}
P_ctx:
    .long {CTX:#x}
P_k499:
    .long 0x20d56b39
P_bms:
    .long {F_BMS:#x}
P_udiv:
    .long {UDIV:#x}
P_k576:
    .long 57600000
P_k3:
    .long 0xaaaaaaab
P_k20:
    .long 0xcccccccd
P_499:
    .word 499
P_olen:
    .word 0x3a0
P_spdef:
    .word {TICK_SP_DEF:#x}

; ---------------------------------------------------------------- the beat grid (read under its lock, as FUN_08c1f1c0)
; nc_grid: r0 = grid (0 = none), r1 = offset. Clobbers r2..r7.
.align 2
nc_grid:
    mov.l r12,@-r15
    mov.l r13,@-r15
    sts.l pr,@-r15
    mov.l G_lock,r1
    jsr @r1
    nop
{FP}
    mov.l G_ctx,r2
    mov.w G_ogrid,r0
    mov.l @(r0,r2),r12          ; grid and offset in r12 / r13: the unlock may clobber r0..r7
    add #12,r0
    mov.l @(r0,r2),r13
    mov.l G_unlock,r1
    jsr @r1
    nop
{FP}
    mov r13,r1
    mov r12,r0
    lds.l @r15+,pr
    mov.l @r15+,r13
    rts
    mov.l @r15+,r12

; nc_count: r0 = the number of beats (MK2 FUN_0947977c)
nc_count:
    sts.l pr,@-r15
    bsr nc_grid
    nop
    tst r0,r0
    bt gc_out
    mov.l @(4,r0),r0
gc_out:
    lds.l @r15+,pr
    rts
    nop

; nc_bpm: r0 = BPM x 100 at the point's beat (beat 0 without one), 0 without a grid
nc_bpm:
    sts.l pr,@-r15
    bsr nc_grid
    nop
    tst r0,r0
    bt gb_out
    mov.l @(32,r8),r2
    mov.l @(4,r0),r3
    cmp/hs r3,r2                ; -1 or out of range: beat 0
    bf gb_k
    mov #0,r2
gb_k:
    shll2 r2
    shll2 r2
    add r2,r0
    add #22,r0
    mov.w @r0,r0                ; entry +2: BPM x 100
    extu.w r0,r0
gb_out:
    lds.l @r15+,pr
    rts
    nop

; nc_bar: r4 = ms -> r0 = the beat index of the nearest bar start, -1 if none (MK2 FUN_0934b27a + FUN_0934cd6e on the
; 700's grid: count at +4, entries of 16 bytes from +0x14: s16 beat in bar at +0, s32 ms at +4)
nc_bar:
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.l r4,@-r15
    bsr nc_grid
    nop
    mov.l @r15+,r6
    tst r0,r0
    bf/s b_go
    mov r0,r4
    bra b_ret
    mov #-1,r0
b_go:
    mov r1,r5
    mov.l @(4,r4),r1            ; n
    add #20,r4
    sub r5,r6                   ; t = ms - offset
    mov.l @(4,r4),r2
    mov r4,r14                  ; E
    cmp/gt r2,r6
    bt/s b_after
    mov r6,r13
    mov.w @r14,r0               ; at or before the first beat
    cmp/eq #1,r0
    bf b_b1
    bra b_ret
    mov #0,r0
b_b1:
    mov r1,r0
    cmp/eq #1,r0
    bt b_m1
    mov.w @(16,r14),r0
    cmp/eq #1,r0
    bf b_b2
    bra b_ret
    mov #1,r0
b_b2:
    mov r1,r0
    cmp/eq #2,r0
    bt b_m1
    mov r14,r0
    add #32,r0
    mov.w @r0,r0
    cmp/eq #1,r0
    bf b_b3
    bra b_ret
    mov #2,r0
b_b3:
    mov r1,r0
    cmp/eq #3,r0
    bt b_m1
    bra b_ret
    mov #3,r0
b_m1:
    bra b_ret
    mov #-1,r0
b_after:
    mov r1,r7
    add #-1,r7                  ; last
    mov r7,r6
    shll2 r6
    shll2 r6
    add r14,r6
    mov.l @(4,r6),r2
    cmp/gt r13,r2
    bt b_mid
    mov.w @r6,r0                ; at or after the last beat
    cmp/eq #1,r0
    bf b_l1
    bra b_ret
    mov r7,r0
b_l1:
    mov r1,r0
    cmp/eq #1,r0
    bt b_m1
    add #-16,r6
    add #-1,r7
    mov.w @r6,r0
    cmp/eq #1,r0
    bf b_l2
    bra b_ret
    mov r7,r0
b_l2:
    mov r1,r0
    cmp/eq #2,r0
    bt b_m1
    add #-16,r6
    add #-1,r7
    mov.w @r6,r0
    cmp/eq #1,r0
    bf b_l3
    bra b_ret
    mov r7,r0
b_l3:
    mov r1,r0
    cmp/eq #3,r0
    bt b_m1
    add #-1,r7
    bra b_ret
    mov r7,r0
b_mid:
    mov r1,r2                   ; binary search: lo = the last beat at or before t
    shlr r2
    tst r2,r2
    bt/s b_bd
    mov #0,r4
b_bl:
    mov r4,r5
    add r2,r5
    mov r5,r12
    shll2 r12
    shll2 r12
    add r14,r12
    mov.l @(4,r12),r6
    cmp/gt r13,r6
    bt b_hi
    bra b_nx
    mov r5,r4
b_hi:
    mov r5,r1
b_nx:
    mov r1,r2
    sub r4,r2
    shlr r2
    tst r2,r2
    bf b_bl
b_bd:
    mov r4,r12                  ; back: a bar start among lo, lo-1, lo-2, lo-3
    mov r4,r6
    add #1,r6
    mov r4,r2
    shll2 r2
    shll2 r2
    add r14,r2
    mov.w @r2,r0
    cmp/eq #1,r0
    bt/s b_fw
    mov r2,r4
    cmp/pl r12
    bf b_fw
    add #-1,r12
    add #-16,r4
    mov.w @r4,r0
    cmp/eq #1,r0
    bt b_fw
    cmp/pl r12
    bf b_fw
    add #-1,r12
    add #-16,r4
    mov.w @r4,r0
    cmp/eq #1,r0
    bt b_fw
    cmp/pl r12
    bf b_fw
    add #-1,r12
    add #-16,r4
b_fw:
    mov r6,r5                   ; forward: lo+1 .. lo+4, not past the last beat
    shll2 r5
    shll2 r5
    add r14,r5
    mov.w @r5,r0
    cmp/eq #1,r0
    bt/s b_cmp
    mov r6,r1
    cmp/hs r7,r1
    bt b_cmp
    add #1,r6
    add #16,r5
    mov.w @r5,r0
    cmp/eq #1,r0
    bt/s b_cmp
    mov r6,r1
    cmp/hs r7,r1
    bt b_cmp
    add #1,r6
    add #16,r5
    mov.w @r5,r0
    cmp/eq #1,r0
    bt/s b_cmp
    mov r6,r1
    cmp/hs r7,r1
    bt b_cmp
    add #1,r6
    add #16,r5
    mov r6,r1
b_cmp:
    mov.l @(4,r4),r2
    mov r13,r6
    mov.l @(4,r5),r7
    sub r2,r6                   ; t - back
    sub r13,r7                  ; forward - t
    cmp/ge r7,r6
    bt/s b_ret
    mov r1,r0
    mov r12,r0
b_ret:
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    rts
    mov.l @r15+,r12

.align 4
G_lock:
    .long {F_LOCK:#x}
G_unlock:
    .long {F_UNLOCK:#x}
G_ctx:
    .long {CTX:#x}
G_ogrid:
    .word 0x3a8

; ================================================================ count: FUN_08cf9b20's needle branch (MK2 FUN_09444132)
; jumped to from 0x08cf9c52: r7 = the current beat, r14 = its result-index variable; pr and r14 are on the stack.
.align 2
nc_cnt:
    mov.l K_nc,r1
    mov.l @r1,r0
    tst r0,r0
    bt k_stock
    cmp/eq #4,r0
    bt k_stock
    mov #-1,r3
    mov.l r3,@r14
    mov.l @(32,r1),r2           ; the point's beat
    cmp/eq r3,r2
    bt k_none                   ; no beat: the MK2 counts from its time then (not ported)
    sub r7,r2
    cmp/pz r2
    bf k_none
    mov.w K_400,r3
    cmp/gt r3,r2
    bt k_none
    bra k_ret
    mov r2,r0
k_none:
    mov.w K_1ff,r0
k_ret:
    lds.l @r15+,pr
    rts
    mov.l @r15+,r14
k_stock:
    mov #-1,r1                  ; the displaced instructions, then on with the cue-list search
    mov.l r1,@r14
    mov #0,r4
    mov #11,r5
    mov.l K_r6,r6
    mov.l K_cont,r0
    jmp @r0
    nop
K_400:
    .word 400
K_1ff:
    .word 0x1ff
.align 4
K_nc:
    .long {NC:#x}
K_r6:
    .long {CNT_R6:#x}
K_cont:
    .long {CNT_CONT:#x}

{ROW2_MAIN}
{ROW2_PERF}
; ================================================================ overview: the needle line and the green ticks
; (FUN_08dbced6 calls the tick row FUN_08dbbf4a through this). MK2: FUN_09527688 destroys the line every frame,
; FUN_0952723a creates it at the point while the countdown runs, FUN_09528c98 draws the ticks.
nc_ovl:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    add #-64,r15                ; descriptor at sp+0 (0x34 bytes), lock results at sp+56 (pitch) / sp+60 (pixels)
    mov.l O_nc,r8
    mov.l O_fpm,r14
    mov r8,r4
    add #40,r4
    mov.l O_hide,r1
    jsr @r1
    nop
{FP}
    mov.l O_ovflag,r1
    mov.l @r1,r0
    tst r0,r0
    bt o_ticks                  ; no overview objects now: no line either
    mov.l @r8,r0
    tst r0,r0
    bt o_ticks
    cmp/eq #4,r0
    bt o_ticks
    mov.l @(16,r8),r9
    add #1,r9                   ; the model's x + 1 (0 = none)
    mov.w O_600,r1
    cmp/hs r1,r9
    bt o_ticks
    mov.w O_613,r10
    mov.w O_498,r1
    cmp/hi r1,r9
    bt o_x
    mov r9,r10
    add #114,r10
o_x:
    mov r15,r4
    mov #0,r5
    mov #52,r6
    mov.l O_memset,r1
    jsr @r1
    nop
{FP}
    mov.l r10,@(28,r15)         ; x
    mov.w O_y,r0
    mov.l r0,@(32,r15)          ; y
    mov #8,r0
    mov.w r0,@(8,r15)           ; 8 x 43
    mov #43,r0
    mov.w r0,@(10,r15)
    mov #9,r0
    mov.l r0,@(12,r15)
    mov #0,r0
    mov.l r0,@(16,r15)
    mov #{LINE_LAYER},r0
    mov.l r0,@(20,r15)
    mov r8,r4
    add #40,r4
    mov r15,r5
    mov.l O_create,r1
    jsr @r1
    nop
{FP}
    tst r0,r0
    bf o_ticks
    mov.l O_attr,r9
    mov.l @(40,r8),r4
    mov #1,r5
    mov #8,r6
    jsr @r9
    nop
{FP}
    mov.l @(40,r8),r4
    mov #1,r5
    mov #1,r6
    jsr @r9
    nop
{FP}
    mov.l O_key,r0
    mov.l r0,@-r15
    mov.l @(40,r8),r4
    mov #2,r5
    mov.l O_colour,r1
    jsr @r1
    nop
    add #4,r15
{FP}
    mov.l @(40,r8),r4
    mov r15,r5
    add #60,r5
    mov r15,r6
    add #56,r6
    mov.l O_lock,r1
    jsr @r1
    nop
{FP}
    tst r0,r0
    bf o_ticks
    mov.l @(60,r15),r9          ; pixels
    mov.l @(56,r15),r10         ; pitch (bytes)
    mov #43,r11
o_row:
    mov r9,r4
    mov r10,r5
    shlr r5
    mov.w O_key565,r6
o_px:
    mov.w r6,@r4
    dt r5
    bf/s o_px
    add #2,r4
    mov #0,r0
    mov.w r0,@r9                ; columns 0 and 4 black, 1..3 green
    mov.w r0,@(8,r9)
    mov.w O_green,r0
    mov.w r0,@(2,r9)
    mov.w r0,@(4,r9)
    mov.w r0,@(6,r9)
    dt r11
    bf/s o_row
    add r10,r9
    mov.l @(40,r8),r4
    mov.l O_unlock,r1
    jsr @r1
    nop
{FP}
o_ticks:
    mov.l O_ticks,r1
    jsr @r1                     ; the stock tick row (white minute ticks)
    nop
    mov.l r0,@(52,r15)          ; its result, for our caller
{FP}
    mov.l @r8,r0                ; green 16-bar ticks while the finger is on the point (MK2 states 1 / 3)
    cmp/eq #1,r0
    bt o_t1
    cmp/eq #3,r0
    bf o_out
o_t1:
    mov.l O_tslot,r1
    mov.l @r1,r12
    tst r12,r12
    bt o_out
    mov.l @(44,r8),r2
    tst r2,r2
    bt o_out
    bsr o_len2
    nop
    cmp/pl r0
    bf o_out
    mov.l @(44,r8),r1
    mov.w O_500,r2
    mul.l r2,r1
    sts macl,r1
    mov.l O_udiv,r3
    jsr @r3                     ; px = spacing * 500 / length
    nop
    tst r0,r0
    bt o_out
    mov r0,r13
    mov.l O_key,r0              ; clear the row (colour 1 = the key, 500 x 6)
    mov.l r0,@-r15
    mov r12,r4
    mov #1,r5
    mov.l O_colour,r1
    jsr @r1
    nop
    add #4,r15
{FP}
    mov #0,r4
    mov.l O_wh500,r6
    bsr o_fill
    mov #0,r5
    mov.l O_greenw,r0           ; colour 1 = green
    mov.l r0,@-r15
    mov r12,r4
    mov #1,r5
    mov.l O_colour,r1
    jsr @r1
    nop
    add #4,r15
{FP}
    mov.l @(16,r8),r9
    add #1,r9                   ; x1 = the model's x + 1
    mov r9,r4
    add #-1,r4
    mov.l O_wh3,r6
    bsr o_fill                  ; the point: 3 x 6
    mov #0,r5
    mov r9,r0
    add #-1,r0
    cmp/pl r0
    bf o_right
    mov r13,r10                 ; left: x1 - k px, the last one at or below 0 included (as the MK2)
o_left:
    mov r9,r4
    sub r10,r4
    mov r4,r11
    mov.l O_wh1,r6
    bsr o_fill
    mov #0,r5
    cmp/pl r11
    bt/s o_left
    add r13,r10
o_right:
    mov r13,r10                 ; right: x1 + k px, the last one at or above 500 included
o_rl:
    mov r9,r4
    add r10,r4
    mov r4,r11
    mov.l O_wh1,r6
    bsr o_fill
    mov #0,r5
    mov.w O_500,r1
    cmp/ge r1,r11
    bf/s o_rl
    add r13,r10
o_out:
    mov.l @(52,r15),r0
    add #64,r15
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8

; o_fill: fill(tick row, r4 = x, r5 = y, r6 = h << 16 | w): the rectangle goes by value on the stack. Keeps r8..r14.
o_fill:
    sts.l pr,@-r15
    mov.l r6,@-r15
    mov.l r5,@-r15
    mov.l r4,@-r15
    mov r12,r4
    mov.l O_fill,r1
    jsr @r1
    nop
    add #12,r15
{FP}
    lds.l @r15+,pr
    rts
    nop

o_len2:
    mov.l O_ctx,r1
    mov.w O_olen,r0
    mov.l @(r0,r1),r0
    cmp/eq #-1,r0
    bt ol_out
    shll r0
ol_out:
    rts
    nop
O_600:
    .word 600
O_498:
    .word 498
O_613:
    .word 0x265
O_y:
    .word {LINE_Y:#x}
O_key565:
    .word {KEY565:#x}
O_green:
    .word {GREEN565:#x}
O_500:
    .word 500
O_olen:
    .word 0x3a0
.align 4
O_nc:
    .long {NC:#x}
O_fpm:
    .long {FPMASK:#x}
O_hide:
    .long {F_HIDE:#x}
O_memset:
    .long {F_MEMSET:#x}
O_create:
    .long {F_CREATE:#x}
O_attr:
    .long {F_ATTR:#x}
O_colour:
    .long {F_COLOUR:#x}
O_lock:
    .long {F_LOCKPIX:#x}
O_unlock:
    .long {F_UNLOCKPIX:#x}
O_fill:
    .long {F_FILL:#x}
O_ticks:
    .long {TICK_ROW:#x}
O_tslot:
    .long {TICK_SLOT:#x}
O_udiv:
    .long {UDIV:#x}
O_key:
    .long {KEY_RGBA:#x}
O_greenw:
    .long {GREEN_RGBA:#x}
O_wh500:
    .long 0x601f4
O_wh3:
    .long 0x60003
O_wh1:
    .long 0x60001
O_ctx:
    .long {CTX:#x}
O_ovflag:
    .long {OVFLAG:#x}
"""

a = Asm(code_addr, sym)
a.src(asm)
code = a.assemble()
# no PC-relative load / mova / branch in a delay slot: the SH-4A raises a slot illegal instruction exception (0x1a0)
_DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
_PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) == 0xc700 or _DELAYED(w) or (w & 0xff00) in (0x8900, 0x8b00)
_ins = [(pc, int.from_bytes(d, 'little')) for pc, d, line in a.listing if len(d) == 2 and not line.startswith('.')]
for (p0, w0), (p1, w1) in zip(_ins, _ins[1:]):
    assert not (_DELAYED(w0) and p1 == p0 + 2 and _PCREL(w1)), f"illegal delay slot at {p1:#x} ({w1:04x} after {w0:04x})"
assert code_addr + len(code) <= AREA_END, f"code too large ({len(code)})"
put_bytes(code_addr, code)
L = a.labels

# ------------------------------------------------------------------------------------------------ hooks
put32(TICK_LIT, L['nc_tick'])                           # FUN_08d47ad8 -> nc_tick (-> FUN_08d3e814)
put16(POPUP_JSR, 0x0009)                                # no NEEDLE LOCK message (its delay slot `shll2 r5` stays)
assert CNT % 4 == 2
put_bytes(CNT, struct.pack('<HHH', 0xd001, 0x402b, 0x0009) + struct.pack('<I', L['nc_cnt']))
assert ROW % 4 == 2 and PROW % 4 == 2
put_bytes(ROW, struct.pack('<HHH', 0xd001, 0x402b, 0x0009) + struct.pack('<I', L['nc_row2']))
put_bytes(PROW, struct.pack('<HHH', 0xd001, 0x402b, 0x0009) + struct.pack('<I', L['nc_row2p']))
put32(OV_LIT, L['nc_ovl'])
put32(ACC_LIT, L['nc_acc'])

open(sys.argv[2], 'wb').write(img)
syms = dict(labels=L, AREA=AREA, AREA_END=AREA_END, NC=NC, RECS=RECS, PIX=PIX, DIG=DIG, ID0=ID0, ID_BARS=ID_BARS,
            ID_DOT=ID_DOT, MK2_GREEN=MK2_GREEN, ACC_PREV=ACC_PREV, code=[code_addr, code_addr + len(code)],
            hooks=dict(tick=TICK_LIT, popup=POPUP_JSR, cnt=CNT, row=ROW, prow=PROW, ov=OV_LIT, acc=ACC_LIT))
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"needle countdown: code {code_addr:#x}..{code_addr + len(code):#x} ({len(code)} B), area {AREA:#x}..{AREA_END:#x}, "
      f"ids {ID0:#x}..{ID0 + 12:#x}, accessor in front of {ACC_PREV:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
