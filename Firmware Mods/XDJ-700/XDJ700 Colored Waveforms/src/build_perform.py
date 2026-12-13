"""RGB waveform on the PERFORM screen (stage 4).

The 700's PERFORM screen has its own waveform renderer, FUN_08dc2754 (called from the perform refresh
FUN_08dc217e), a sibling of the main detail renderer FUN_08dc39b6: same 500 columns / zoom window / PWV3-style
[height, shade] buffer / flags buffer, but (stock) 50 rows, bottom aligned, no mirroring, bitmap 504 x 72 at the
PERFORM screen position (116,64).  The XDJ-1000MK2 does the same: its twin FUN_095320d4 contains exactly the same
RGB branch as FUN_095345da (PWV5 max-height pick, height = h*3>>1, colour = r3<<13|g3<<8|b3<<2, grey ramp
background), only with 50 rows (0x32).  This build draws PERFORM_ROWS rows (default 55, see below).

The RGB drawing itself is build_rgb.py's ONE shared body (RGB_BAND3 + 0x1800), the same code
the detail screen runs, and so is the blue column: build_rgb.py's blue_fast (the far page), which p_cfg +20 points at
as d_cfg +20 does.  This cave holds only this screen's ENTRY (the instructions the detour displaced, r11 = this
screen's config, jmp to the body), its FINISH (the stock PERFORM loop's register state, then the stock loop: r13 fmask,
r14 dest, r12 0, r11 PROWS; the reference route verify_blue.py runs side by side with blue_fast, no config points at it)
and its CONFIG p_cfg (bottom-row offset, PROWS, row step, EXIT, band3's RGB fallback, blue_fast).

Hook: literal 0x08dc2a18 (palette 0x0e735fa8, loaded only at 0x08dc2922) -> cave; 0x08dc2924 `shll r7` becomes
`jmp @r6` (its delay slot is the existing `shll r9`); the cave redoes the displaced instructions.

The PERFORM waveform is the upper half of the main detail waveform, grown on the lower side into the black gap above the
BEAT LOOP pads: PERFORM_ROWS=55 (the default) draws
the PERFORM waveform exactly like the upper half of the main detail renderer, in the same 72-row bitmap: 55 rows
upwards from row 70 (work offset 0x113a0, the detail's) instead of 50 from row 65 (0xfff0), height clip 55
(0x08dc2902 / 0x08dc290e), the background ramp k = 55 - row (the same counter), the grid-mode beat lines 71 rows
(0x08dc2b0c / 0x08dc2b36, the detail's 0x47), and the playhead rows 0..70 (the stock line loop 0x08dc2d6e: one row
per step, both stores on the same row, 71 steps; row 71 stays black like the gap below the upper half). Rows 0..15
(ticks, bar marks, cue strip) are the detail's in both. PERFORM_ROWS=50 keeps the MK2's own 50-row layout.

usage: build_perform.py <in app> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
img = bytearray(open(sys.argv[1], 'rb').read())


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]


CAVE = 0x080fe020
CAVE_END = 0x080fe200            # build_link.py's cave follows at 0x080fe200 (see build_overview.py)
LIT_PAL = 0x08dc2a18
HOOK = 0x08dc2924
RESUME = 0x08dc2942              # 50-row loop head (cmp/ge r10,r12)
EXIT = 0x08dc29a6                # first instruction after the 50-row loop
PAL = 0x0e735fa8
PROWS = int(os.environ.get('PERFORM_ROWS', '55'))   # 55 = the upper half of the main detail waveform; 50 = the MK2's layout
assert PROWS in (50, 55), PROWS
# p_cfg's rows feed the shared renderers' fixed-size parts (build_rgb.py): blue_fast's row block (BLUE_ROWS = 55 rows;
# h is clipped to PROWS by the stock code, asserted below) and the background ramp table (RAMP_N = 64 entries)
BLUE_ROWS, RAMP_N = 55, 64
assert PROWS <= BLUE_ROWS and PROWS <= RAMP_N, PROWS
BASE_OFF = 0x113a0 if PROWS == 55 else 0xfff0     # the bottom row of the drawn rows (row 70 / row 65) in the work bitmap

# stock bytes this patch relies on
assert u16(0x08dc2922) == 0xd63d and u32(LIT_PAL) == PAL            # mov.l pal,r6
assert u16(HOOK) == 0x4700 and u16(HOOK + 2) == 0x4900              # shll r7 ; shll r9
assert u16(RESUME) == 0x3ca3 and u16(EXIT) == 0xd120                # cmp/ge r10,r12 ; mov.l ..,r1
assert u16(0x08dc2928) == 0xe1f0 and u16(0x08dc2940) == 0xeb32      # mov #-16,r1 ; mov #50,r11
assert set(img[CAVE - B:CAVE_END - B]) == {0xff}, "PERFORM cave area not free"

# ---- this screen's entry, finish and config; the drawing is build_rgb.py's shared body
BAND3 = int(os.environ.get('RGB_BAND3', '0x080f8000'), 0)   # build_rgb.py's far page (RGB_BAND3 moves it, see there)
RGB_BODY = BAND3 + 0x1800                                   # build_rgb.py RGB_BODY: bra rb_main ; nop, then rgb_b3fb
assert u16(RGB_BODY) & 0xf000 == 0xa000 and u16(RGB_BODY + 2) == 0x0009, \
    "the shared RGB body (build_rgb.py, 2026-11-14) is missing: build the input with the current build_rgb.py"
assert u16(RGB_BODY + 4) >> 8 == 0xdb, \
    "rgb_b3fb (body + 4) must start with mov.l L_cfgsave,r11"
# blue_fast (build_rgb.py, the far page): d_cfg +20, d_cfg = the detail entry's `mov.l D_cfg,r11` literal
_dl = [pc for pc in range(0x080fc020, 0x080fc040, 2) if u16(pc) >> 8 == 0xdb]
assert len(_dl) == 1, "the detail entry's config load (mov.l D_cfg,r11)"
D_CFG = u32(((_dl[0] + 4) & ~3) + (u16(_dl[0]) & 0xff) * 4)
BLUE_FAST = u32(D_CFG + 20)
assert BAND3 <= BLUE_FAST < RGB_BODY and u16(BLUE_FAST) == 0x6cb2 and u32(D_CFG + 4) <= BLUE_ROWS, \
    "blue_fast (build_rgb.py) is missing: build the input with the current build_rgb.py"
TRKCOLP, DEVSET_COLOR = 0x080fc008, 0x0a8be93a              # build_rgb.py's header word -> the stock colour byte
assert u32(TRKCOLP) == DEVSET_COLOR, "TRKCOLP missing: build the detail stage (build_rgb.py) with the current sources"
assert set(img[0x080fe000 - B:CAVE - B]) == {0xff}
img[0x080fe000 - B:CAVE - B] = bytes(0x20)              # zero (build_overview.py's OV_END note); unused
asm = f"""
rgb_perform:
    shll r7
    mov r7,r8
    shll r2
    mov.l r13,@(8,r15)         ; the caller's r13 for the stock epilogue -- before anything else
    add r14,r9
    mov.l P_pal,r4
    add r4,r2
    mov.l P_cfg,r11            ; r11 = this screen's config (r11 is a dead compare constant here, 0x08dc2914)
    mov.l P_body,r0
    jmp @r0                    ; the shared body (far page)
    nop
p_finish:
    mov.l P_fmask,r13
    mov r9,r14
    mov.l P_dst,r1
    mov r2,r9
    add r1,r14
    mov #0,r12
    mov #{PROWS},r11
    mov.l P_ret,r0
    jmp @r0
    nop
.align 4
P_pal:
    .long {PAL:#x}
P_cfg:
    .long p_cfg
P_body:
    .long {RGB_BODY:#x}
P_dst:
    .long {BASE_OFF:#x}
P_fmask:
    .long 0xffe7ffff
P_ret:
    .long {RESUME:#x}
p_cfg:
    .long {BASE_OFF:#x}
    .long {PROWS}
    .long 0xfffffc10
    .long {EXIT:#x}
    .long {RGB_BODY + 4:#x}
    .long {BLUE_FAST:#x}            ; +20: the blue column (build_rgb.py's blue_fast, shared with the detail)
"""
code_asm = Asm(CAVE)
code_asm.src(asm)
code = code_asm.assemble()
assert code_asm.labels['rgb_perform'] == CAVE
assert CAVE + len(code) <= CAVE_END, len(code)
img[CAVE - B:CAVE - B + len(code)] = code
entry = code_asm.labels['rgb_perform']

# ---- detour
struct.pack_into('<I', img, LIT_PAL - B, entry)
struct.pack_into('<H', img, HOOK - B, 0x462b)            # jmp @r6   (delay slot = the existing shll r9)

# ---- the MK2's blue background (as build_rgb.py's for the detail): the stock 50-row PERFORM loop colours the
# rows above the column's height black (0, 0, 0); the MK2's twin (FUN_095320d4, 0x0953270c) uses (0, 50 - row, 100 - 2 * row).
# r11 counts PROWS - row in the 700 loop (the cave's finish loads it), so with 55 rows this is the detail's (0, 55 - row,
# 110 - 2 * row) exactly; the FPSCR tail is the flag-16 branch's at 0x08dc297c (same code).
# MONO: the packer call is replaced by the detail's lookup in ONE shared table, GRAD14 (build_rgb.py:
# GRAD14[k >> 2] = pack(0, k, 2k), the packer is integer-only).  GRAD14 is found in the INPUT image, not in s04's syms
# (this script reads none, and no new env knob): s04's detail patch at 0x08dc3bde must be the lookup, its literal at
# 0x08dc3bec is GRAD14, and the 14 halfwords there must be the packer's values.  PROWS 50: k <= 50, j <= 12; 55: j <= 13.
DBG_CALL, DBG_LIT = 0x08dc3bde, 0x08dc3bec
assert [u16(DBG_CALL + 2 * i) for i in range(7)] == [0x60d3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009], \
    "the detail's GRAD14 lookup (build_rgb.py, 2026-11-30) is missing: build the input with the current build_rgb.py"
GRAD14 = u32(DBG_LIT)
assert 0x080fc020 <= GRAD14 and GRAD14 + 28 <= 0x080fc300 and GRAD14 % 2 == 0, f"GRAD14 {GRAD14:#x} outside s04's cave"
assert [u16(GRAD14 + 2 * j) for j in range(14)] == [(j << 5) | j for j in range(14)], "GRAD14 != pack(0, 4j, 8j)"
assert (PROWS >> 2) < 14
BG_CALL = 0x08dc2986
assert [u16(BG_CALL + 2 * i) for i in range(9)] == [0xe400, 0xd726, 0x6643, 0x470b, 0x6543, 0x026a, 0x2e01, 0x22d9, 0x426a]
assert [u16(0x08dc297c + 2 * i) for i in range(5)] == [0x026a, 0x2e01, 0x22d9, 0xa009, 0x426a]   # the flag-16 tail
assert u16(0x08dc2940) == 0xeb32 and u16(0x08dc2998) == 0x4b10 and u32(0x08dc2a24) == 0x08db6cd4  # mov #50,r11 / dt r11
BG_LIT = BG_CALL + 0xe
assert BG_LIT % 4 == 0 and ((BG_CALL + 6) & ~3) + 4 + 4 * 1 == BG_LIT
struct.pack_into('<7HI', img, BG_CALL - B,
                 0x60b3,        # mov r11,r0         k = PROWS - row
                 0x4009,        # shlr2 r0           j = k >> 2
                 0x300c,        # add r0,r0
                 0xd101,        # mov.l @(1,pc),r1   GRAD14 (the literal at +0xe; r1 is dead here)
                 0x001d,        # mov.w @(r0,r1),r0  GRAD14[j] = pack(0, k, 2k)
                 0xaff4,        # bra 0x08dc297c     the flag-16 branch's FPSCR tail (stores r0 at @r14), then the loop
                 0x0009,        # nop
                 GRAD14)        # .long GRAD14
assert BG_CALL + 0xa + 4 + 2 * (0xff4 - 0x1000) == 0x08dc297c

# ---- 55 rows = the upper half of the main detail waveform, the stock parts of FUN_08dc2754 that still
# assume 50 rows from row 65 (the main renderer FUN_08dc39b6's twins in brackets):
if PROWS == 55:
    STOCK55 = [
        (0x08dc2902, 0xec32, 0xec37, 'height clip compare: mov #50,r12 -> #55 (0x08dc3b52-style 0x37)'),
        (0x08dc290e, 0xea32, 0xea37, 'height clip value:   mov #50,r10 -> #55'),
        (0x08dc2b0c, 0xee24, 0xee47, 'grid-mode beat line, zoom 1/2/4:  mov #36,r14 -> #71 rows (the detail 0x47)'),
        (0x08dc2b36, 0xee24, 0xee47, 'grid-mode beat line, zoom 8/16:   mov #36,r14 -> #71 rows'),
        # the playhead (stock: 33 steps x 2 rows from rows 0 / 1 = rows 0..65): one row per step with both stores on row 0's
        # pointer, 71 steps = rows 0..70 (row 71 stays black). r14 is dead after the loop (0x08dc2dc6 reloads it).
        (0x08dc2d6e, 0xee06, 0xee02, 'playhead: mov #6,r14 -> #2  (r14 = 0x1f2: r6 = row 0, column 249, as r2)'),
        (0x08dc2d76, 0x7ee2, 0x7ef2, 'playhead: add #-30,r14 -> #-14'),
        (0x08dc2d78, 0xe108, 0xe104, 'playhead: mov #8,r1 -> #4      (r1 = 0x3f0: one row a step)'),
        (0x08dc2d7e, 0xe421, 0xe447, 'playhead: mov #33,r4 -> #71    (steps)'),
        (0x08dc2d84, 0x71e0, 0x71f0, 'playhead: add #-32,r1 -> #-16'),
    ]
    for a, old, new, why in STOCK55:
        assert u16(a) == old, f"{a:#x}: {u16(a):#06x} != {old:#06x} ({why})"
    assert u16(0x08dc2d70) == 0xd64a and u32(0x08dc2e9c) == 0x0c09408c and u32(0x08dc2eb4) == 0x0c09408c + 0x1f2
    assert [u16(0x08dc2d86 + 2 * i) for i in range(10)] == [0x4410, 0x2251, 0x8121, 0x8122, 0x321c, 0x2651, 0x8161, 0x8162,
                                                            0x8ff6, 0x361c], "playhead loop body"
    assert u16(0x08dc2dc6) == 0x6e93, "r14 reloaded after the playhead loop (mov r9,r14)"
    assert u16(0x08dc2b0e) == 0xd958 and u16(0x08dc2b26) == 0x3cdc, "grid line loop (step r13)"
    assert (u16(0x08dc2dce), u16(0x08dc2dd0)) == (0xec47, 0xe848), "the bitmap copy: 72 rows (row 71 = black)"
    for a, old, new, why in STOCK55:
        struct.pack_into('<H', img, a - B, new)

# blue_fast draws h rows of bar and PROWS - h rows of background: the stock clip must hold h to 1..PROWS
assert [u16(0x08dc28fa), u16(0x08dc28fc), u16(0x08dc28fe), u16(0x08dc2910)] == [0xec01, 0x32c2, 0x8b07, 0xea01] and \
    u16(0x08dc2902) == 0xec00 | PROWS and u16(0x08dc2904) == 0x32c6 and u16(0x08dc290e) == 0xea00 | PROWS, \
    f"the PERFORM height clip: h < 1 -> 1, h > {PROWS} -> {PROWS}"
open(sys.argv[2], 'wb').write(img)
# the stage's addresses for later checks and for humans; the verifiers find p_cfg
# through the entry's literal themselves
json.dump({'stage': 'build_perform.py', 'CAVE': CAVE, 'CAVE_END': CAVE_END, 'CAVE_END_USED': CAVE + len(code),
           'rgb_perform': entry, 'p_cfg': code_asm.labels['p_cfg'], 'p_finish': code_asm.labels['p_finish'],
           'RGB_BODY': RGB_BODY, 'BAND3': BAND3, 'blue_fast': BLUE_FAST, 'PROWS': PROWS, 'BASE_OFF': BASE_OFF, 'RESUME': RESUME, 'EXIT': EXIT,
           'GRAD14': GRAD14, 'BG_CALL': BG_CALL, 'BG_LIT': BG_LIT},      # (s04's table)
          open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"PERFORM cave {len(code)} bytes at {CAVE:#x}..{CAVE + len(code):#x} (entry + finish + config; the shared body "
      f"{RGB_BODY:#x}), {PROWS} rows from +{BASE_OFF:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
