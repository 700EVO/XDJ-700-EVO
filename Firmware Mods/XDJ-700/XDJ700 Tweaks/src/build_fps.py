"""XDJ-700 v1.15: the GUI at 30 frames per second (Tweaks stage 10).

Built on the output of the earlier stages (chainable); see ../docs/fps_FINDINGS.md.

How the stock screen works
--------------------------
* The panel: the SH7724 LCDC (0xFE940000) is programmed for 800 / 1056 x 480 / 525 with the dot clock taken undivided
  from its external clock pin (LDDCKR 0x00020040): the standard 800x480 timing for 60 Hz. Its frame interrupt (status
  bit 2, handler FUN_08d78afa, entry in the interrupt table at 0x080c8474) swaps to the other frame buffer
  (LDRCNTR ^= 2) when a flip is waiting (word 0x0e734434 == 1, set by FUN_08d78b48 with the buffer address).
* The GUI: gui_task (FUN_08d78f0e, priority 7, below everything but the database client, artwork and idle) renders a
  frame (FUN_08db5e6a, which draws into the back buffer and requests the flip), sleeps until 50 ms have passed since the
  render started (`mov #50,r1` at 0x08d78f10, local +12), then waits for the flip. So at most 20 frames per second, on
  a 60 Hz panel. The XDJ-1000MK2's gui_task (FUN_094cffee) is the same code with the same 50 ms.

What this patch does
--------------------
* 30 fps, always: there is no UTILITY row for the frame rate (the UTILITY menu is the input's).
* The loop's sleep period becomes 33 ms (0x08d790aa: the period it compares with; stock 50 ms), so it renders, sleeps
  until 33 ms have passed since the render started, waits for its flip and renders again; the frame interrupt
  (0x08d78b22) shows a waiting frame only once 2 refreshes have passed since the last one shown.
* The GUI timers (FUN_08db5a8c's, ticked only by the render: FUN_08d2027c(50) at 0x08db697e, one credit per pass) get
  33 per pass (0x08db697e `mov #50,r4` -> `mov #33,r4`), so they keep real time, as stock's 50 per 50 ms pass
  (a pass that requests no flip runs unpaced, a few ms, so it must not be credited 50: otherwise every GUI timer would
  run fast, e.g. the start-up splash - 23 ticks of a period-100 timer, 2.3 s on stock and the MK2). The frames stay on
  the 60 Hz grid (no drift against it), and the GUI still never draws into the buffer on
  screen (the stock loop waits for each flip). When a frame takes longer than its slot to draw, it is shown at the next
  refresh after it is done, as in stock.
* Two counters for measuring (not used by anything): refreshes and frames shown since power-on.
* Code / tables: one 4 KB page after the input image (0x091e7000 on the Tweaks chain).

usage: build_fps.py <in app (previous stage)> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc
IMG_END = 0x091bd788

# ------------------------------------------------------------------------------------------------ stock addresses
GUI_TASK, GUI_PERIOD = 0x08d78f0e, 0x08d78f10          # gui_task; `mov #50,r1` / `mov.l r1,@(12,r15)`
PACE, PACE_BACK = 0x08d790aa, 0x08d790b4               # sts fpscr,r12 / mov.l @(12,r15),r1 / sub r13,r6 / cmp/hs r1,r6 / and r14,r12
PACE_STOCK = [0x456a, 0x56f1, 0x0c6a, 0x51f3, 0x36d8, 0x3612, 0x2ce9, 0x8d06]   # 0x08d790a6..0x08d790b4
ISR, ISR_HOOK, ISR_FLIP, ISR_NONE = 0x08d78afa, 0x08d78b22, 0x08d78b2c, 0x08d78b3e
ISR_STOCK = [0x6042, 0x8801, 0x8b0a, 0xe604, 0xe100, 0x4618, 0x7678, 0x6063]   # 0x08d78b22.. (mov.l @r4,r0 .. mov r6,r0)
FLIP_FLAG, FLIP_REQ = 0x0e734434, 0x08d78b48            # the waiting-flip word and its setter
GUI_TASK_DEF = 0x080c8450                               # {2, 0, entry, priority 7, stack 0x4000, .., "gui_task"}
LCDC_IRQ_DEF = 0x080c8474                               # {0x7a, FUN_08d78afa, 4}
REFRESHES = 2                                           # refreshes of the 60 Hz panel per frame: 30 fps
PERIOD = 1000 // (60 // REFRESHES)                      # a pass's floor in ms (33), = the GUI timers' credit per pass
TIMER_CREDIT = 0x08db697e                               # render FUN_08db5e6a: `mov #50,r4` before jsr FUN_08d2027c
TIMER_STOCK = [0xd277, 0xe432, 0xde77, 0x21d9, 0x420b]  # 0x08db697c..: mov.l @(..),r2 / mov #50,r4 / .. / jsr @r2

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B
AREA = (B + len(img) + 0xfff) & ~0xfff          # the first 4 KB page after the input image (0x091e7000 on the Tweaks chain)
AREA_END = AREA + 0x1000
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def utf16z(s): return s.encode('utf-16le') + b'\0\0'
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 10 area not free"
# the GUI task and its 50 ms
assert hw(GUI_TASK, 3) == [0x7ff0, 0xe132, 0x1f13], "gui_task: add #-16,r15 / mov #50,r1 / mov.l r1,@(12,r15)"
assert struct.unpack_from('<5I', img, GUI_TASK_DEF - B) == (2, 0, GUI_TASK, 7, 0x4000), "gui_task definition"
assert img[(u32(GUI_TASK_DEF + 24) & 0x1fffffff) - B:][:9] == b'gui_task\0', "gui_task name"
assert hw(PACE - 4, 8) == PACE_STOCK and PACE % 4 == 2, "gui_task: the sleep test (0x08d790a6..)"
assert u32(0x08d79138) == 0x08e0335c and u32(0x08d7915c) == 0x08e03318 and u32(0x08d79160) == 0x08db5e6a, \
    "gui_task literals: dly_tsk, get time, render"
assert hw(0x08d790c4, 2) == [0xd727, 0xe006] and u32(0x08d79164) == FLIP_FLAG, "gui_task: the flip wait after the sleep"
# the frame interrupt
assert struct.unpack_from('<3I', img, LCDC_IRQ_DEF - B) == (0x7a, ISR, 4), "LCDC interrupt definition"
assert hw(ISR, 12) == [0x7ffc, 0xe5ff, 0xe004, 0x4518, 0x7594, 0x4018, 0x4528, 0x7068, 0x005e, 0xc804, 0x8d19, 0x2f02], \
    "FUN_08d78afa: LDINTR status bit 2 test"
assert hw(ISR_HOOK, 8) == ISR_STOCK and ISR_HOOK % 4 == 2 and u16(ISR_HOOK - 14) == 0xd44b and u32(0x08d78c44) == FLIP_FLAG
assert hw(0x08d78b32, 7) == [0x005e, 0xca02, 0x6703, 0x6063, 0x0576, 0x2412, 0xe20f], "the flip (LDRCNTR ^= 2, flag = 0)"
assert hw(ISR_NONE, 4) == [0xe20f, 0x4210, 0x8bfd, 0x000b], "the short delay and return"
assert hw(FLIP_REQ, 6) == [0xd13f, 0xe501, 0xd63d, 0x1146, 0x000b, 0x2652], "FUN_08d78b48: LDSA1R (set 2) and the flag"
cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ------------------------------------------------------------------------------------------------ data
VS = alloc(4)                                       # refreshes since the last frame shown
CNT_VS = alloc(4)                                   # refreshes since power-on (for measuring)
CNT_FR = alloc(4)                                   # frames shown since power-on (for measuring)
for a_ in (VS, CNT_VS, CNT_FR):
    put32(a_, 0)

asm = f"""
; ------------------------------------------------------------------ gui_task: the sleep test (0x08d790aa)
; r6 = the render's end time, r13 = its start, r14 = the FPSCR mask, r12 / r1 / r0 free. The period it compares with
; is PERIOD (stock: local +12, 50 ms): the stock code after the bt/s at 0x08d790b4 sleeps r1 - (end - start) when the
; render was quicker (T = no sleep), then waits for the flip; the displaced instructions, back to that bt/s.
fr_pace:
    sts fpscr,r12
    mov #{PERIOD},r1
    sub r13,r6
    cmp/hs r1,r6
    and r14,r12
    mov.l P_back,r0
    jmp @r0
    nop
.align 4
P_back:
    .long {PACE_BACK:#x}

; ------------------------------------------------------------------ frame interrupt (FUN_08d78afa at 0x08d78b22)
; status bit 2 was set and is cleared; r4 = the waiting-flip word, r5 = the LCDC; r0..r2, r6, r7 free (the stock code
; sets them before use), leaf. A waiting frame is shown (stock flip at 0x08d78b2c with r6 = 4, r1 = 0) once REFRESHES
; refreshes have passed since the last one; else it waits for the next refresh (0x08d78b3e).
fr_isr:
    mov.l I_cvs,r1
    mov.l @r1,r2
    add #1,r2
    mov.l r2,@r1
    mov.l I_vs,r1
    mov.l @r1,r2
    add #1,r2
    mov.l r2,@r1
    mov.l @r4,r0
    cmp/eq #1,r0
    bf fi_none
    mov #{REFRESHES},r0
    cmp/hs r0,r2
    bf fi_none
    mov #0,r2
    mov.l r2,@r1
    mov.l I_cfr,r1
    mov.l @r1,r2
    add #1,r2
    mov.l r2,@r1
    mov #4,r6
    mov #0,r1
    mov.l I_flip,r0
    jmp @r0
    nop
fi_none:
    mov.l I_none,r0
    jmp @r0
    nop
.align 4
I_cvs:
    .long {CNT_VS:#x}
I_vs:
    .long {VS:#x}
I_cfr:
    .long {CNT_FR:#x}
I_flip:
    .long {ISR_FLIP:#x}
I_none:
    .long {ISR_NONE:#x}
"""
code_addr = alloc(0x180, 4)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x180, hex(len(code))
# no PC-relative load / mova / branch in a delay slot: the SH-4A raises a slot illegal instruction exception (0x1a0)
_DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
_PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) == 0xc700 or _DELAYED(w) or (w & 0xff00) in (0x8900, 0x8b00)
_ins = [(pc, int.from_bytes(d, 'little')) for pc, d, line in a.listing if len(d) == 2 and not line.startswith('.')]
for (p0, w0), (p1, w1) in zip(_ins, _ins[1:]):
    assert not (_DELAYED(w0) and p1 == p0 + 2 and _PCREL(w1)), f"illegal delay slot at {p1:#x} ({w1:04x} after {w0:04x})"
put_bytes(code_addr, code)
L = a.labels


# ------------------------------------------------------------------------------------------------ hooks
HEAD2 = lambda t: struct.pack('<HHH', 0xd101, 0x412b, 0x0009) + struct.pack('<I', t)   # at 2 mod 4: mov.l @(1,pc),r1 / jmp @r1 / nop
put_bytes(PACE, HEAD2(L['fr_pace']))
put_bytes(ISR_HOOK, HEAD2(L['fr_isr']))
assert hw(TIMER_CREDIT - 2, 5) == TIMER_STOCK and u32(0x08db6b5c) == 0x08d2027c, "the render's GUI timer credit"
assert 0 < PERIOD < 128
put16(TIMER_CREDIT, 0xe400 | PERIOD)                   # mov #PERIOD,r4

open(sys.argv[2], 'wb').write(img)
print(f"frame rate: {60 // REFRESHES} fps, code {code_addr:#x}..{code_addr + len(code):#x} ({len(code)} B), "
      f"counters {CNT_VS:#x} / {CNT_FR:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'VS': VS, 'CNT_VS': CNT_VS, 'CNT_FR': CNT_FR, 'REFRESHES': REFRESHES, 'PERIOD': PERIOD, 'labels': L,
           'AREA': AREA, 'AREA_END': AREA_END, 'code': [code_addr, code_addr + len(code)],
           'hooks': {'pace': PACE, 'isr': ISR_HOOK}, 'timer_credit': TIMER_CREDIT},
          open(sys.argv[2] + '.syms.json', 'w'), indent=1)
