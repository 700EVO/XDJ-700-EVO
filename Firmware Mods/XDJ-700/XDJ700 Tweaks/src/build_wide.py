"""XDJ-700 v1.15: WIDE DETAIL WAVEFORM - a late Combined stage (wd19, after the Filter's stage 19, before Key Shift's
19b).

The detail waveform's viewing window is enlarged horizontally so it aligns with the outer edges of the 1-beat jump
buttons; the half-width detail waveform on the PERFORM screen gets the same length.

Geometry (the 1-beat arrows' visible pixels span x 99..632, the stock detail window draws x 116..615 = 500 columns of a
504-px surface at x 116):

                          stock                          wide (this stage)
  surface               x 116, 504 x 143 / 504 x 72       x 99, 536 x 143 / 536 x 72 (main y 170, PERFORM y 64 as stock)
  canvas row            504 px = 0x3f0 B                  536 px = 0x430 B
  drawn columns         500 (0..499) = screen 116..615    534 (0..533) = screen 99..632 (533 / 534..535 = black)
  CENTER playhead       L 250, line canvas 249..251       L 267, line canvas 266..268 = screen 365..367 (as stock)
  LEFT playhead         L 125 (25 %)                      L 133 (= 267 >> 1, 24.9 %: the CDJ-3000 rule, wcp's shift)
  scale                 entries per column 1 << (4 - zoom) at each zoom, unchanged: the window shows 34 columns more time
  main canvas           0x0c0a6fbc (143 rows)             0x0c0a6e0c (= the PERFORM canvas' new end), ends 0x0c0cc4dc
  PERFORM canvas        0x0c09408c (72 rows)              same base, ends 0x0c0a6e0c
  marker strips (5 rows) A 0x0c0ca2cc, B 0x0c0cb67c,       A 0x09517000, B 0x095184f0, P 0x095199e0 (free RAM gap
                        P 0x0c0a5c0c                      0x09516ee0..0x09520000; 0x14f0 B each, end 0x0951aed0): no reader
                                                          any more (stage 14's cue walk), their memsets are 0 bytes long

Every renderer that writes the detail canvases follows:
* stock sites (SITES): the main rasterizer FUN_08dc39b6 and its per-column cue routine FUN_08dc4136, the PERFORM rasterizer
  FUN_08dc2754 and FUN_08dc2e56, the two refreshes that make the surfaces (x, width): canvas / strip literals and clears
  (the strips' memsets 0 bytes: stage 14 walks the cues itself, nothing reads a strip), row steps (-0x3f0), grid line rows
  (11 / 14 rows down), the mirror (rows 70 / 71), the strip overlay (252 -> 268 pairs, rows 137 / 0; skipped since stage 14's
  cue walk, kept in step), the cue routines' strip row 4 (0xfc0) and last column (499 -> 533; the routines are no longer
  called, kept in step), the half window 250 -> 267 (a mov.w of a halfword this stage puts in Tweaks stage 12's dead
  window-block nops), the two canvas -> surface copies (column-major stock loops -> one row-major copy in the cave, aligned
  32-bit moves 4 x unrolled when the surface allows: faster than stock);
* grid speed-ups in the same two rasterizers (stock sites too, pixel for pixel the stock drawing): the 14 beat-grid / tick
  line loops (7 each) call the RGB565 packer once per line instead of once per row (their 7-word tails rewritten in place),
  and the per-column beat-grid window scan jumps to gs_scan in the cave (one clipped backward scan; main 0x08dc3c14 ->
  0x08dc3ce6, PERFORM 0x08dc29c0 -> 0x08dc2ab6);
* CROSS writes into the stages that own the rest: Colored Waveforms s04 / s07 (the RGB / 3Band configs' bottom-row offset and
  row step, the fallback finishes' offset), Tweaks s12 (PLAYHEAD POSITION's line offsets / row words, the main line's 2-row
  step), Tweaks s14 (MK2 markers: canvas width and pitch, the box clip 491 -> 525 / column + 8 < 534, the cue walk's item
  clip 491 -> 525, the sort key column << 22 (533 << 23 would not fit 32 bits); its column tables need no room per column
  any more: no ERASE / region maps since the cue walk).
Asserted: every old value, before it is replaced.  Not changed: the overview (its own 504-px surface), the RGB / 3Band body
(it takes its offsets from the configs), the waveform data, the DSP program (none of it).

usage: build_wide.py <in app (s19)> <out app> <stages dir>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
inp, outp, sdir = sys.argv[1:4]
img = bytearray(open(inp, 'rb').read())
SRC_LEN = len(img)


def sy(name):
    p = os.path.join(sdir, name + '.bin.syms.json')
    return json.load(open(p))


S04, S07, S12, S14 = sy('s04_rgb'), sy('s07_perform'), sy('s12_wcp'), sy('s14_markers')
L12, L14 = S12['labels'], S14['labels']

# ------------------------------------------------------------------------------------------------ geometry
ROW0, ROW = 0x3f0, 0x430                     # canvas row bytes: 504 -> 536 px
W0, W = 504, 536                             # canvas / surface width
HALF0, HALF = 250, 267                       # CENTER playhead column = half the drawn window (500 -> 534 columns)
LAST0, LAST = 2 * HALF0 - 1, 2 * HALF - 1    # last drawn column 499 -> 533
X0, X = 116, 99                              # surface x (the 1-beat arrows' outer edge)
P_CANVAS = 0x0c09408c                        # PERFORM canvas (72 rows), base kept
MAIN0, MAIN = 0x0c0a6fbc, P_CANVAS + 72 * ROW    # main canvas (143 rows) right after the wider PERFORM canvas
STRIP0 = dict(A=0x0c0ca2cc, B=0x0c0cb67c, P=0x0c0a5c0c)
STRIPN = 5 * ROW                             # 0x14f0
STRIP = dict(A=0x09517000, B=0x09517000 + STRIPN, P=0x09517000 + 2 * STRIPN)
STRIP_END = STRIP['P'] + STRIPN
RAM_FREE = (0x09516ee0, 0x09520000)          # the free runtime gap (Combined RAM_MAP: after s03c's LN_SLOT, before s06's OTAB)
assert MAIN == 0x0c0a6e0c and MAIN + 143 * ROW == 0x0c0cc4dc <= 0x0c0cca2c, "main canvas past the stock strip area's end"
assert RAM_FREE[0] <= STRIP['A'] and STRIP_END <= RAM_FREE[1]
assert W % 8 == 0 and X + 2 * HALF - 1 == 632 and X + HALF - 1 == X0 + HALF0 - 1, "screen x of the last column / playhead"
GEOM = dict(ROW=ROW, W=W, HALF=HALF, LAST=LAST, X=X, MAIN=MAIN, P_CANVAS=P_CANVAS, STRIP=STRIP, STRIP_END=STRIP_END,
            ROW0=ROW0, W0=W0, HALF0=HALF0, X0=X0, MAIN0=MAIN0, STRIP0=STRIP0)


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]


WRITES = {}                                  # owner ('stock' or a stage) -> [(lo, hi)]


def _note(owner, a, n):
    WRITES.setdefault(owner, []).append((a, a + n))


def h16(a, old, new, owner='stock'):
    assert u16(a) == old & 0xffff, f"{a:#x}: {u16(a):#06x}, expected {old & 0xffff:#06x}"
    struct.pack_into('<H', img, a - B, new & 0xffff)
    _note(owner, a, 2)


def l32(a, old, new, owner='stock'):
    assert u32(a) == old & 0xffffffff, f"{a:#x}: {u32(a):#010x}, expected {old & 0xffffffff:#010x}"
    struct.pack_into('<I', img, a - B, new & 0xffffffff)
    _note(owner, a, 4)


def imm(a, old, new, owner='stock'):
    """the 8-bit immediate of `mov #i,rn` (0xEnii) / `add #i,rn` (0x7nii) / `cmp/eq #i,r0` (0x88ii) at a: old -> new"""
    w = u16(a)
    assert w >> 12 in (0xe, 0x7) or w >> 8 == 0x88, f"{a:#x}: {w:#06x} is no mov / add / cmp/eq immediate"
    assert w & 0xff == old & 0xff, f"{a:#x}: immediate {w & 0xff:#x}, expected {old & 0xff:#x}"
    assert -128 <= new <= 127
    h16(a, w, (w & 0xff00) | (new & 0xff), owner)


NOP = 0x0009


def movw_pc(frm, lit, rn):
    d = lit - (frm + 4)
    assert d % 2 == 0 and 0 <= d // 2 < 256, (hex(frm), hex(lit))
    return 0x9000 | rn << 8 | d // 2


def movl_pc(frm, lit, rn):
    d = lit - ((frm + 4) & ~3)
    assert lit % 4 == 0 and d % 4 == 0 and 0 <= d // 4 < 256, (hex(frm), hex(lit))
    return 0xd000 | rn << 8 | d // 4


assert u32(0x08dc3b4c) == 143 * ROW0, "the main canvas size is not the stock one: wide stage twice?"

# ------------------------------------------------------------------------------------------------ cave: the two copies,
# the grid scans (gs_scan, after them)
CAVE, CAVE_END = 0x080ff000, 0x080ff400
assert set(img[CAVE - B:CAVE_END - B]) == {0xff}, "cave not free"
assert CAVE_END <= S04['CC'], "the RGB stage's CC block"
assert S14.get('ZORDER') and S14.get('MK2CUES') and S14.get('LOWROW'), "s14 not in the Combined form (ZORDER / MK2CUES / LOWROW)"
# stage 14's cue walk: its column tables (COLS: 8 letters + SEEN / LOOPS) hold nothing per column, no region maps (ZMAP)
assert S14.get('WALK') and S14['COLS_ERASE'] is None and S14['COLS_SIZE'] == 20 and S14.get('ZMAP') is None, \
    "s14 without its cue walk (the wide stage no longer widens ERASE / ZMAP)"
assert (S14['COLS_SEEN'], S14['COLS_LOOPS']) == (16, 17) and S14['PCOLS'] == S14['DCOLS'] + 20
asm = f"""
; xb_copy: the canvas -> the locked surface, row by row (r4 canvas, r5 surface, r6 its pitch in bytes, r7 rows; {W} px a
; row; 32-bit moves, 4 a loop, when the surface and its pitch are 4-aligned: the canvas pointer runs on from row to row, a
; canvas row being {W} px exactly).  Clobbers r0..r7.
xb_copy:
    mov r5,r0
    or r6,r0
    tst #3,r0
    bf xb_w
    mov r4,r1
xb_lr:
    mov r5,r2
    mov #{W // 8},r3
xb_l:
    mov.l @r1+,r0
    mov.l @r1+,r4
    mov.l r0,@r2
    mov.l r4,@(4,r2)
    mov.l @r1+,r0
    mov.l @r1+,r4
    mov.l r0,@(8,r2)
    mov.l r4,@(12,r2)
    dt r3
    bf/s xb_l
    add #16,r2
    dt r7
    bf/s xb_lr
    add r6,r5
    rts
    nop
xb_w:
    mov r4,r1
    mov r5,r2
    mov.w XB_nw,r3
xb_wl:
    mov.w @r1+,r0
    dt r3
    mov.w r0,@r2
    bf/s xb_wl
    add #2,r2
    mov.w XB_row,r0
    add r0,r4
    dt r7
    bf/s xb_w
    add r6,r5
    rts
    nop
; d_blit: from 0x08dc408e (FUN_08dc39b6, the surface locked: @r15 its pitch in bytes, @(4,r15) its pixels): 143 rows, then
; the stock unlock 0x08dc4118
d_blit:
    mov.l @r15,r6
    mov.l @(4,r15),r5
    mov.l DB_canvas,r4
    mov #-113,r7
    bsr xb_copy
    extu.b r7,r7
    mov.l DB_ret,r0
    jmp @r0
    nop
; p_blit: from 0x08dc2db8 (FUN_08dc2754, the same frame): 72 rows, then the stock unlock 0x08dc2e38
p_blit:
    mov.l @r15,r6
    mov.l @(4,r15),r5
    mov.l DB_pcanvas,r4
    bsr xb_copy
    mov #72,r7
    mov.l DB_pret,r0
    jmp @r0
    nop
.align 2
XB_nw:
    .word {W}
XB_row:
    .word {ROW}
.align 4
DB_canvas:
    .long {MAIN:#x}
DB_ret:
    .long 0x08dc4118
DB_pcanvas:
    .long {P_CANVAS:#x}
DB_pret:
    .long 0x08dc2e38
"""
assert W % 8 == 0 and W // 8 <= 127 and 2 * W == ROW, "xb_copy: 8 px a loop (mov #W/8), the canvas rows back to back"
a = Asm(CAVE)
a.src(asm)
code = a.assemble()
LC = a.labels
img[CAVE - B:CAVE - B + len(code)] = code
_note('wd19', CAVE, len(code))

# ================================================================================================ stock sites
# ---- main rasterizer FUN_08dc39b6
l32(0x08dc3b48, MAIN0, MAIN)                           # canvas (memset base, frame +12)
l32(0x08dc3b4c, 143 * ROW0, 143 * ROW)                 # its size (memset)
l32(0x08dc3b54, STRIP0['A'], STRIP['A'])               # strip A memset (0 bytes below: the base kept in step)
l32(0x08dc3b60, STRIP0['B'], STRIP['B'])               # strip B memset
for m, ad in ((0x08dc39e0, 0x08dc39e8), (0x08dc39f6, 0x08dc39fc)):   # strip size mov #20 / shll8 / add #-80 = 0x13b0
    imm(m, 20, 0)
    imm(ad, -80, 0)                                    # -> 0: no reader (the cue routines / overlays skipped, s14 walks)
# half window: `mov #-6,r4` (+ extu.b in the second division's delay slot) = 250 -> mov.w of HALF from s12's dead nop
D_HALF = 0x08dc3a64
assert [u16(0x08dc3a64 + 2 * i) for i in range(8)] == [NOP] * 8 and u32(0x08dc3a60) == L14['mk_qwd'] and \
    u32(L14['K_qw']) == L12['qw_win'] and S14['QW_PREV'] == L12['qw_win'], \
    "s12's detail window block (its literal at 0x08dc3a60 -> s14's mk_qwd -> qw_win, nops after it)"
h16(D_HALF, NOP, HALF, 's12')
h16(0x08dc3a40, 0xe4fa, movw_pc(0x08dc3a40, D_HALF, 4))
h16(0x08dc3a44, 0x644c, NOP)
imm(0x08dc3a88, -16, 48)                               # r11 = 0x3f0 (mov #4 / shll8 / add): the column row step
imm(0x08dc3bf6, 16, -48)                               # the blue rows' step -0x3f0 (mov #-4 / shll8 / add)
imm(0x08dc3cf2, -13, 21)                               # 499 (mov #2 / shll8 / add): the loop marker's last column
l32(0x08dc3d98, 70 * ROW0, 70 * ROW)                   # bottom drawn row (dead behind s04's detour, kept in step)
# grid lines: 11 rows down (0x2b50), 14 rows down (0x3720), the -0x3f0 steps
imm(0x08dc3de2, 43, 46); imm(0x08dc3df0, 80, 16)       # 0x2b50 -> 0x2e10
for a_ in (0x08dc3dfa, 0x08dc3e60, 0x08dc3e94, 0x08dc3ed0):
    imm(a_, 16, -48)
for m, ad in ((0x08dc3e48, 0x08dc3e56), (0x08dc3e7e, 0x08dc3e8a), (0x08dc3eb6, 0x08dc3ec4)):
    imm(m, 55, 59)
    imm(ad, 32, -96)                                   # 0x3720 -> 0x3aa0
# mirror: rows 70 -> 71.. (memcpy 0x3f0 a row, src up, dst down)
imm(0x08dc3f28, -16, 48)                               # r11 = row (dst step)
imm(0x08dc3f2c, -16, 48)                               # r10 = row (memcpy length)
l32(0x08dc4000, 70 * ROW0, 70 * ROW)
l32(0x08dc4004, 71 * ROW0, 71 * ROW)
imm(0x08dc3f40, 16, -48)                               # r7 = -row (src step)
# strip overlay (skipped: s14's mk_dpost comes back after it, at 0x08dc3f9e; kept in step): 252 -> 268 pairs
h16(0x08dc3f56, 0xe7fc, 0xe700 | (W // 8))             # mov #67,r7
h16(0x08dc3f5a, 0x677c, 0x4708)                        # extu.b r7,r7 -> shll2 r7 (268)
l32(0x08dc400c, STRIP0['B'], STRIP['B'])               # (dead behind s14: kept in step)
l32(0x08dc4010, STRIP0['A'], STRIP['A'])
l32(0x08dc4014, 137 * ROW0, 137 * ROW)
l32(0x08dc4018, 137 * ROW0 + 2, 137 * ROW + 2)
# the copy to the surface: jump to d_blit (the stock column loop after it is dead)
h16(0x08dc408e, 0x62f2, movl_pc(0x08dc408e, 0x08dc4094, 0))
h16(0x08dc4090, 0x4201, 0x402b)                        # jmp @r0
h16(0x08dc4092, 0x2f22, NOP)
l32(0x08dc4094, 0xed08ea00, LC['d_blit'])
l32(0x08dc4190, MAIN0, MAIN)                           # (the dead loop's canvas literal, kept in step)

# ---- the main per-column cue routine FUN_08dc4136 (strip A / B triangles; s01 / s14 hook its entry, their return-address
# checks keep every call site in place)
for a_ in (0x08dc41e6, 0x08dc42be, 0x08dc438a, 0x08dc4476, 0x08dc454a, 0x08dc4668, 0x08dc473a):
    imm(a_, -13, 21)                                   # 499 -> 533 (mov #2 / shll8 / add)
for a_ in (0x08dc4218, 0x08dc42e8, 0x08dc43b4, 0x08dc44a0, 0x08dc4574, 0x08dc4690, 0x08dc4782):
    imm(a_, 16, 17)                                    # strip row 4: 0xfc0 -> 0x10c0 (mov #16 / shll8 / add #-64)
for a_ in (0x08dc4298, 0x08dc4364, 0x08dc4430, 0x08dc4522, 0x08dc45fc, 0x08dc4710, 0x08dc4802):
    imm(a_, 16, -48)                                   # -row
l32(0x08dc4468, STRIP0['A'], STRIP['A'])
l32(0x08dc4754, STRIP0['B'], STRIP['B'])
l32(0x08dc4764, STRIP0['A'], STRIP['A'])
l32(0x08dc4a20, STRIP0['B'], STRIP['B'])               # (FUN_08dc4136's last pool word, past FUN_08dc4830's entry)

# ---- the main refresh FUN_08dc4830: the surface's x / y / width
imm(0x08dc48f2, X0, X)                                 # mov #116,r9 -> #99 (frame +28)
imm(0x08dc48fc, 54, 170 - X)                           # add #54,r9: y 170 kept
h16(0x08dc4a16, 0x0000, W)                             # the pool's alignment pad := 536
h16(0x08dc48f4, 0xed7e, movw_pc(0x08dc48f4, 0x08dc4a16, 13))   # mov #126,r13 -> mov.w (536)
h16(0x08dc48f8, 0x4d08, NOP)                           # shll2 r13 (jsr delay slot) -> nop

# ---- the PERFORM refresh FUN_08dc217e: its surface (x, width)
imm(0x08dc25b6, X0, X)                                 # mov #116,r8 -> #99
P_W = 0x08dc27f0                                       # a 4-aligned word in s12's dead PERFORM window-block nops
P_HALF = 0x08dc27ec
assert [u16(0x08dc27ec + 2 * i) for i in range(8)] == [NOP] * 8 and u32(0x08dc27e8) == L14['mk_qwp'] and \
    u32(L14['K_qw']) == L12['qw_win'], "s12's PERFORM window block (its literal at 0x08dc27e8 -> s14's mk_qwp, nops after it)"
l32(P_W, 0x00090009, W, 's12')
h16(0x08dc25c2, 0xe67e, movl_pc(0x08dc25c2, P_W, 6))   # mov #126,r6 -> mov.l (536)
h16(0x08dc25c4, 0x4608, NOP)                           # shll2 r6

# ---- the PERFORM rasterizer FUN_08dc2754 (P55: 55 rows up from row 70, s07)
l32(0x08dc2830, 72 * ROW0, 72 * ROW)                   # canvas size (memset; the base 0x08dc282c is kept)
imm(0x08dc277c, 20, 0); imm(0x08dc2786, -80, 0)       # strip P size 0x13b0 -> 0 (no reader)
l32(0x08dc2838, STRIP0['P'], STRIP['P'])
h16(P_HALF, NOP, HALF, 's12')
h16(0x08dc27ba, 0xe4fa, movw_pc(0x08dc27ba, P_HALF, 4))
h16(0x08dc27be, 0x644c, NOP)
imm(0x08dc2860, -16, 48)                               # r13 = row
imm(0x08dc299e, 16, -48)                               # the rows' step
imm(0x08dc2ac2, -13, 21)                               # 499 -> 533
imm(0x08dc2b8a, 43, 46); imm(0x08dc2b98, 80, 16)       # 0x2b50 -> 0x2e10
for a_ in (0x08dc2ba2, 0x08dc2c08, 0x08dc2c3c, 0x08dc2c94):
    imm(a_, 16, -48)
for m, ad in ((0x08dc2bf0, 0x08dc2bfe), (0x08dc2c26, 0x08dc2c32), (0x08dc2c7a, 0x08dc2c88)):
    imm(m, 55, 59)
    imm(ad, 32, -96)
h16(0x08dc2ce0, 0x6ccc, 0x4c08)                        # strip overlay count: extu.b r12,r12 -> shll2 r12 (skipped; in step)
l32(0x08dc2eac, STRIP0['P'], STRIP['P'])               # (dead: s14's mk_ppost sets r14; kept in step)
l32(0x08dc2eb4, P_CANVAS + 2 * (HALF0 - 1), P_CANVAS + 2 * (HALF - 1))   # (dead behind s12's line block; in step)
h16(0x08dc2db8, 0x62f2, movl_pc(0x08dc2db8, 0x08dc2dc0, 0))
h16(0x08dc2dba, 0xe900, 0x402b)                        # jmp @r0
h16(0x08dc2dbc, 0xe108, NOP)
h16(0x08dc2dbe, 0xeb7e, NOP)
l32(0x08dc2dc0, 0x2f224201, LC['p_blit'])

# ---- the PERFORM per-column cue routine FUN_08dc2e56 (strip P; s14 hooks its entry)
for a_ in (0x08dc2f12, 0x08dc2fec, 0x08dc30ba, 0x08dc31d2):
    imm(a_, -13, 21)
for a_ in (0x08dc2f46, 0x08dc3016, 0x08dc30e4, 0x08dc31fe):
    imm(a_, 16, 17)
for a_ in (0x08dc2fc6, 0x08dc3094, 0x08dc3162, 0x08dc3276):
    imm(a_, 16, -48)
l32(0x08dc3194, STRIP0['P'], STRIP['P'])
l32(0x08dc32ac, STRIP0['P'], STRIP['P'])

# ================================================================================================ grid speed-ups (stock sites)
# Both rasterizers draw the beat-grid / tick lines with 7 loops each: [constant arguments] jsr @rJ (the RGB565 packer
# FUN_08db6cd4) [slot]; sts fpscr,r2; mov.w r0,@rX; dt rC; add rS,rX; and rM,r2; bf.s top; lds r2,fpscr.  The arguments
# are immediates or r10, which the loop never writes, and the packer is register-only (no memory, no FPU, r0..r2 / r4..r7
# only): one call gives the colour of every row.  The 7-word tail is rewritten in place (same 14 bytes, the first word
# kept): sts fpscr,r2; and rM,r2; lds r2,fpscr; L: mov.w r0,@rX; dt rC; bf.s L; add rS,rX.  Same rows written, and the
# same registers, FPSCR and T at the exit (the last call's r0..r7, the masked FPSCR in r2, T = 1 from dt).
PACKER = 0x08db6cd4
PACKER_HEX = '5c6263674c61fde421420be64c4121421c6005e12c656c401c455c307c654c455c650b005c30'
assert bytes(img[PACKER - B:PACKER - B + len(PACKER_HEX) // 2]).hex() == PACKER_HEX, "the RGB565 packer is not the stock one"
_L1 = '00e5ac640b4853666a02012d104ebc3d9922f58f6a42'          # main: mov #0,r5 / extu.b r10,r4 / jsr @r8 / mov r5,r6 / tail
_L1P = '00e5ac640b4853666a02012c104edc3c9922f58f6a42'
_LR = '00e5{}ac640b4153666a02012e104{}9c3e8922f48f6a42'      # the 0x2e10-row loop: its callee in r1 (mov.l in the loop)
_LF = 'ac6443660b4843656a02012e104{}{}3e9922f58f6a42'        # extu.b r10,r4 / mov r4,r6 / jsr @r8 / mov r4,r5 / tail
_L6 = 'f8e660e46c6663650b48c8756a02012e104{}ac3e9922f38f6a42'  # mov #-8,r6 / mov #96,r4 / extu.b / mov / jsr / add #-56,r5
# (loop top, its tail, the callee's mov.l (the register loaded before the loop, or inside it), the loop's stock bytes)
GRID_LOOPS = [
    (0x08dc3d4c, 0x08dc3d54, 0x08dc3d46, _L1), (0x08dc3d7a, 0x08dc3d82, 0x08dc3d74, _L1),
    (0x08dc3dc6, 0x08dc3dce, 0x08dc3dc0, _L1), (0x08dc3dfc, 0x08dc3e06, 0x08dc3dfe, _LR.format('7dd1', 'd')),
    (0x08dc3e62, 0x08dc3e6a, 0x08dc3e54, _LF.format('d', 'cc')), (0x08dc3e96, 0x08dc3ea2, 0x08dc3e86, _L6.format('d')),
    (0x08dc3ed2, 0x08dc3eda, 0x08dc3ec6, _LF.format('d', 'cc')),
    (0x08dc2b18, 0x08dc2b20, 0x08dc2b12, _L1P), (0x08dc2b46, 0x08dc2b4e, 0x08dc2b40, _L1P),
    (0x08dc2b6e, 0x08dc2b76, 0x08dc2b68, _L1P), (0x08dc2ba4, 0x08dc2bae, 0x08dc2ba6, _LR.format('33d1', 'c')),
    (0x08dc2c0a, 0x08dc2c12, 0x08dc2bfc, _LF.format('c', 'bc')), (0x08dc2c3e, 0x08dc2c4a, 0x08dc2c2e, _L6.format('c')),
    (0x08dc2c96, 0x08dc2c9e, 0x08dc2c8a, _LF.format('c', 'bc'))]
for top, s, ld, pin in GRID_LOOPS:
    assert bytes(img[top - B:s + 14 - B]).hex() == pin, f"grid loop {top:#x}: not the stock bytes"
    t = [u16(s + 2 * i) for i in range(7)]
    assert t[0] == 0x026a and t[6] == 0x426a and t[1] & 0xf0ff == 0x2001 and t[2] & 0xf0ff == 0x4010
    assert t[3] & 0xf00f == 0x300c and t[4] & 0xff0f == 0x2209 and t[5] == 0x8f00 | ((top - (s + 14)) // 2 & 0xff)
    rx, rc, rs, rm = t[1] >> 8 & 15, t[2] >> 8 & 15, t[3] >> 4 & 15, t[4] >> 4 & 15
    assert t[3] >> 8 & 15 == rx and min(rx, rc, rs, rm) >= 8 and len({rx, rc, rs, rm}) == 4, f"{top:#x}: loop registers"
    jsr = u16(s - 4)
    rj = jsr >> 8 & 15
    assert jsr & 0xf0ff == 0x400b and u16(ld) >> 8 == 0xd0 | rj and rj not in (rx, rc), f"{top:#x}: the callee load"
    assert u32(((ld + 4) & ~3) + 4 * (u16(ld) & 0xff)) == PACKER, f"{top:#x}: the callee is not the packer"
    # nothing between the callee's load and the jsr names rJ as its first register field (so nothing writes it)
    assert all(u16(x) >> 8 & 15 != rj for x in range(ld + 2, s - 4, 2)), f"{top:#x}: rJ written before the jsr"
    new = [t[0], t[4], t[6], t[1], t[2], 0x8ffc, t[3]]     # sts / and / lds / L: mov.w / dt / bf.s L / add
    for i in range(1, 7):
        struct.pack_into('<H', img, s + 2 * i - B, new[i])
    _note('stock', s + 2, 12)

# Per column, the beat-grid byte of the column's window (n = @(16,r15) entries from s - n/2, those inside [0, count)):
# the stock code tests every entry's bounds in a forward loop and keeps the last nonzero byte.  gs_scan clips the window
# once and scans it backwards from its end to the first nonzero byte (the same byte, sign-extended as stock); n == 1 is
# the single bounds test.  Hooked at the scan's head (12 bytes: mov.l / jmp / nop / nop / .long; the n == INT_MIN path
# behind it is unreachable), back at the scan's end.  Main: s = r12, the byte into r13 (zeroed before); PERFORM: s = r11,
# into r12.  r0..r7 only (the stock scan uses r0..r8 / r14; none of them is read after it before being set).
GS_SITES = dict(
    main=dict(hook=0x08dc3c14, ret=0x08dc3ce6, s=12, r=13, pins=[(0x08dc3c00, 0x08dc3ce8, '1f4d560b329b188c')],
              lits=(0x08dc3da0, 0x08dc3db0)),
    perf=dict(hook=0x08dc29c0, ret=0x08dc2ab6, s=11, r=12,
              pins=[(0x08dc29a8, 0x08dc2a0c, 'd59f083c279ddc0b'), (0x08dc2a30, 0x08dc2ab8, '7b453625e96ab2f6')],
              lits=(0x08dc2a0c, 0x08dc2a2c)))
GS_WF, GS_GRIDOFF = 0x0ba3c050, 0x2ee14
GS = (CAVE + len(code) + 3) & ~3
gs_src = ''
for k, g in GS_SITES.items():
    for lo, hi, hx in g['pins']:
        assert hashlib.sha256(bytes(img[lo - B:hi - B])).hexdigest()[:16] == hx, f"gs {k}: {lo:#x}..{hi:#x} not stock"
    assert (u32(g['lits'][0]), u32(g['lits'][1])) == (GS_WF, GS_GRIDOFF)
    assert u16(g['ret']) == 0x620d | g['r'] << 4, f"gs {k}: extu.w r{g['r']},r2 at the return"
    p, S, R = 'gs' + k[0], 'r%d' % g['s'], 'r%d' % g['r']
    gs_src += f"""
{p}_scan:
    mov.l @(16,r15),r1       ; n
    mov r1,r0
    cmp/eq #1,r0
    bt {p}_one
    cmp/pl r1
    bf {p}_out               ; n <= 0: no entry
    mov.l {p}_wf,r5
    mov r1,r2
    shlr r2                  ; n / 2 (n > 0)
    mov {S},r3
    sub r2,r3                ; lo = s - n/2
    mov r3,r4
    add r1,r4                ; hi = lo + n
    mov.l @r5,r6             ; count
    cmp/gt r6,r4
    bf {p}_c1
    mov r6,r4                ; hi = min(hi, count)
{p}_c1:
    cmp/pz r3
    bt {p}_c2
    mov #0,r3                ; lo = max(lo, 0)
{p}_c2:
    cmp/gt r3,r4
    bf {p}_out               ; empty
    mov.l {p}_go,r0
    mov.l @(r0,r5),r7        ; grid
    mov r7,r6
    add r4,r6                ; grid + hi
    add r3,r7                ; grid + lo
{p}_l:
    add #-1,r6
    mov.b @r6,r0
    tst r0,r0
    bf {p}_hit               ; the last nonzero byte of the window
{p}_cmp:
    cmp/hi r7,r6
    bt {p}_l
    bra {p}_out
    nop
{p}_one:
    cmp/pz {S}
    bf {p}_out
    mov.l {p}_wf,r5
    mov.l @r5,r6
{p}_cnt:
    cmp/gt {S},r6            ; s < count
    bf {p}_out
    mov.l {p}_go,r0
    mov.l @(r0,r5),r7
    mov {S},r0
    mov.b @(r0,r7),r0
    tst r0,r0
    bt {p}_out
{p}_hit:
    mov r0,{R}
{p}_out:
    mov.l {p}_ret,r0
    jmp @r0
    nop
.align 4
{p}_wf:
    .long {GS_WF:#x}
{p}_go:
    .long {GS_GRIDOFF:#x}
{p}_ret:
    .long {g['ret']:#x}
"""
ga = Asm(GS)
ga.src(gs_src)
gs_code = ga.assemble()
GS_END = GS + len(gs_code)
assert GS_END <= CAVE_END and set(img[GS - B:GS_END - B]) == {0xff}, "gs_scan does not fit the cave"
img[GS - B:GS_END - B] = gs_code
_note('wd19', GS, len(gs_code))
LC.update(ga.labels)
for k, g in GS_SITES.items():
    h = g['hook']
    old = [u16(h + 2 * i) for i in range(4)]
    assert old == [0x5ef4, 0x65e3, 0x75ff, 0x3e57], f"gs {k}: the scan's head"
    for i, v in enumerate((movl_pc(h, h + 8, 0), 0x402b, NOP, NOP)):     # mov.l @(4,pc),r0 / jmp @r0 / nop / nop
        h16(h + 2 * i, old[i], v)
    l32(h + 8, u32(h + 8), ga.labels['gs%s_scan' % k[0]])

# ================================================================================================ CROSS: s04 / s07 (RGB / 3Band)
D_CFG, P_CFG = S04['d_cfg'], S07['p_cfg']
assert D_CFG == 0x080fc060 and P_CFG == 0x080fe064 and S07['PROWS'] == 55 and S07['BASE_OFF'] == 70 * ROW0
for cfg, owner in ((D_CFG, 's04'), (P_CFG, 's07')):
    l32(cfg, 70 * ROW0, 70 * ROW, owner)               # +0 bottom drawn row
    l32(cfg + 8, -ROW0, -ROW, owner)                   # +8 row step
# the fallback finishes' bottom-row literal (d_finish / p_finish: mov.l X_dst -> r12 / r14 = canvas + column + it)
for fin, owner in ((S04['d_finish'], 's04'), (S07['p_finish'], 's07')):
    hits = [x for x in range(fin & ~3, fin + 0x30, 4) if u32(x) == 70 * ROW0]
    assert len(hits) == 1, (hex(fin), hits)
    l32(hits[0], 70 * ROW0, 70 * ROW, owner)

# ================================================================================================ CROSS: s12 (PLAYHEAD POSITION)
for lbl, old, new in (('W_off_c', 2 * (HALF0 - 1), 2 * (HALF - 1)), ('W_off_l', 2 * (HALF0 // 2 - 1), 2 * (HALF // 2 - 1)),
                      ('W_row', ROW0, ROW), ('W_r13', ROW0 + 2 * (HALF0 - 1), ROW + 2 * (HALF - 1)),
                      ('W_p14', 2 * (HALF0 - 1), 2 * (HALF - 1)), ('W_2rows', 2 * ROW0, 2 * ROW)):
    h16(L12[lbl], old, new, 's12')
assert u32(L12['W_pcanvas']) == P_CANVAS
imm(0x08dc4048, -32, 96, 's12')                        # the main line's 2-row step 0x7e0 -> 0x860 (mov #8 / shll8 / add)

# ================================================================================================ CROSS: s14 (MK2 markers)
for lbl in ('X_w504',):
    h16(L14[lbl], W0, W, 's14')
for lbl in ('X_pitch', 'J_pitch'):
    h16(L14[lbl], ROW0, ROW, 's14')
BOT = S14['BOT_ROW']
assert BOT == 132
l32(L14['J_bot'], BOT * ROW0, BOT * ROW, 's14')
l32(L14['J_cbot'], (BOT + 3) * ROW0, (BOT + 3) * ROW, 's14')
assert u32(L14['Y_canvas']) == P_CANVAS
# the MK2 box clip: columns 5..491 (column + 8 < 500) -> 5..525 (column + 8 < 534); the items' clip 4..491 -> 4..525 (mk_item
# and the cue walk's scan, which takes the same clip)
h16(L14['U_491'], LAST0 - 8, LAST - 8, 's14')
l32(L14['K_clip'], LAST0 - 8, LAST - 8, 's14')
zl = L14['za_l']
assert [u16(zl + 0x18 + 2 * i) for i in range(4)] == [0xe37d, 0x4308, 0x6213, 0x7208], \
    "za_l: mov #125,r3 / shll2 r3 / mov r1,r2 / add #8,r2"
imm(zl + 0x1e, 8, 8 - (2 * HALF - 2 * HALF0), 's14')   # column + 8 - 34 >= 500  <=>  column + 8 >= 534
# the sort keys: column << 23 -> << 22 (533 << 23 overflows), the loop-2 bit 22 -> 21 (entry offsets << 4 stay below it)
for lbl, base in (('mi_z', L14['mi_z']), ('za_l', zl)):
    hit = [x for x in range(base, base + 0x60, 2) if [u16(x + 2 * i) for i in range(5)] in
           ([0x4128, 0x4108, 0x4108, 0x4108, 0x4100], [0x4228, 0x4208, 0x4208, 0x4208, 0x4200])]
    assert len(hit) == 1, (lbl, hit)
    h16(hit[0] + 8, u16(hit[0] + 8), NOP, 's14')
l32(L14['U_l2'], 0x00400000, 0x00200000, 's14')
# the cue walk's column tables stay where s14 put them (20 bytes each, nothing per column)
DCOLS, PCOLS = S14['DCOLS'], S14['PCOLS']

# ------------------------------------------------------------------------------------------------ out
assert len(img) == SRC_LEN, "the image must not grow (Key Shift: the Filter's SLOT is the input's zero tail)"
open(outp, 'wb').write(img)
SITES = sorted(WRITES.get('stock', []))
CROSS = {k: sorted(v) for k, v in WRITES.items() if k not in ('stock', 'wd19')}
syms = dict(stage='build_wide.py', GEOM=GEOM, CAVE=CAVE, CAVE_END=GS_END, CODE_END=CAVE + len(code), labels=LC,
            GS=GS, GS_END=GS_END, GS_SITES={k: dict(hook=g['hook'], ret=g['ret'], s=g['s'], r=g['r'])
                                                             for k, g in GS_SITES.items()},
            GRID_LOOPS=[[top, s] for top, s, ld, pin in GRID_LOOPS],
            DCOLS=DCOLS, PCOLS=PCOLS,
            STRIPS=[STRIP['A'], STRIP_END], SITES=SITES, CROSS=CROSS, OWN=sorted(WRITES['wd19']),
            D_HALF=D_HALF, P_HALF=P_HALF, P_W=P_W, D_W=0x08dc4a16)
json.dump(syms, open(outp + '.syms.json', 'w'), indent=1)
print(f"wide: window {2 * HALF} columns (x {X}..{X + 2 * HALF - 1}), canvas row {ROW:#x}, main canvas {MAIN:#x}, strips "
      f"{STRIP['A']:#x}..{STRIP_END:#x}, cave {CAVE:#x}..{GS_END:#x}; {len(SITES)} stock sites, cross "
      + ', '.join(f"{k} {len(v)}" for k, v in sorted(CROSS.items())))
print("sha256", hashlib.sha256(img).hexdigest())
