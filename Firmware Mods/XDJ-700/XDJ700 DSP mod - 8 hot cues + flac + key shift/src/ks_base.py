"""ks_base.py <in app> <in syms.json> <out app> : the entry Key Shift's stage 1 expects, on a build without the Filter.

In Combined, Key Shift's GUI stage (../XDJ700 Key Shift/src/build_keyshift.py, Combined 19b) is built on the Filter's
last stage and takes from its syms: SCR (the screen table entry 0 = PERFORM, whose refresh / exit it chains), SLOT /
SLOT_SZ / LAST (the shared unpack buffer its images go into, and the word that says the Filter used it since), CMAX
(the first free image id), fs_lookup / fs_touch (the chain heads it checks it chains to), and the load handler hook at
0x08b84dee in the Filter's form `mov.l @(4,pc),r0; jmp @r0; nop; .long X` (it puts its ks_load in X and goes on to the
old X).  This project's standalone build has no Filter: this stage gives Key Shift the same entry on the 8 hot cues
stage's app (stage 1 + stage 2, ../XDJ700 8 hot cues (stock DSP)), without changing Key Shift:

* SCR  = the screen table the manager reads, entry 0 (PERFORM) - the stock ROM table (its .data RAM copy is made from it
         at boot), as the 8 hot cues stage finds it (perform_refresh_slot - 8: its ui_wrapper is the refresh there);
* SLOT = SLOT_AT 0x092c0000 (zeros up to it: see SLOT_AT below), SLOT_SZ = 0: Key Shift grows it to its buffers (its zero-tail rule: the
         SLOT must be the input's zero tail to grow it); nothing else unpacks into it;
* LAST = a word of this stage holding -1, never written by anything else (Key Shift's 'the Filter unpacked since' test
         then never fires; it writes -1 itself);
* CMAX = the 8 hot cues stage's CMAX (its new ids 1019..CMAX-1; stage 1's colour hook adds none);
* fs_lookup / fs_touch = the lookup chain head's / the touch handler literal's targets as they are (stage 1's acc_hook,
         the 8 hot cues stage's touch_wrapper);
* the load handler hook: the 14 stock bytes at 0x08b84dee (`mov #4,r0; shll8 r0; add #-116,r0; mov.l @(r0,r15),r0;
  cmp/eq #17,r0; bt 0x08b84e1e; movt r11`) -> the Filter's jump form to ld_base, which redoes them exactly as the
  Filter's fl_load ends (kind @(0x38c,r15) == 0x11 -> 0x08b84e1e, else r11 = 0 -> 0x08b84dfc; r0 is overwritten by
  `mov #4,r0` first thing on both paths).
Checked here: the input bytes (stock load handler, raw lookup head, screen table entry 0), ld_base on the SH-4
interpreter for kind 0x11 and three other kinds (target, r11, r15 and the frame unchanged), the output = the input but
for the 10 hook bytes and the appended area.  Writes <out app> and <out app>.syms.json (only the keys above + ld_base,
AREA, END and the input syms' path: the 8 hot cues stage's own syms stay in their file, MK2CORE_HC4_SYMS).
"""
import json
import os
import struct
import sys
import hashlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mk2core'))
from sh4asm import Asm                  # the xdjtools shims (lib/xdjtools)
import sh4emu

B = 0x08000000
inp, syms_in, outp = sys.argv[1:4]
img = bytearray(open(inp, 'rb').read())
A = bytes(img)
H = json.load(open(syms_in))
u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]

DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
LOAD_HOOK, LOAD_NEXT, LOAD_K11, LOAD_KIND_AT = 0x08b84dee, 0x08b84dfc, 0x08b84e1e, 0x38c
LOOKUP_FN, TOUCH_LIT = 0x08b29708, 0x08d5278c
SCRTAB_LIT = 0x08dd2dc0                      # the manager init's literal of the screen table (Filter: MGR_INIT_SCREENS)
PERF_EXIT = 0x08dc2740

# ---- the input
assert img[LOAD_HOOK - B:LOAD_HOOK - B + 14].hex() == '04e01840' + '8c70fe00' + '11881189' + '290b', \
    "the load handler's kind 0x11 check (changed, or hooked already: a Filter in the input?)"
assert LOAD_HOOK % 4 == 2
assert [u16(LOOKUP_FN + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009], "image lookup head ('raw')"
t = u32(SCRTAB_LIT)
SCR = t - DATA_RAM + DATA_ROM if DATA_RAM <= t < DATA_RAM + (DATA_ROM_END - DATA_ROM) else t
assert DATA_ROM <= SCR < DATA_ROM_END, f"screen table {SCR:#x}: not the stock ROM table (a Shortcut / Filter copy?)"
assert u32(SCR) == 0 and u32(SCR + 4) == 0x13f and u32(SCR + 12) == PERF_EXIT, "screen table entry 0: PERFORM"
assert u32(SCR + 8) == H['ui_wrapper'], "the PERFORM refresh: the 8 hot cues stage's ui_wrapper"
CMAX = H['CMAX']
assert 1019 < CMAX < 0x7fff and H.get('HC4_OVERVIEW') == 0, "the 8 hot cues stage's syms (CMAX, HC4_OVERVIEW 0)"
FS_LOOKUP, FS_TOUCH = u32(LOOKUP_FN + 8), u32(TOUCH_LIT)
assert FS_TOUCH == H['touch_wrapper'], "the touch head: the 8 hot cues stage's touch_wrapper"

# ---- our area after the image: LAST, ld_base
AREA = (B + len(img) + 15) & ~15
img += bytes(AREA - B - len(img))
LAST = AREA
img += struct.pack('<I', 0xffffffff) + bytes(12)
CODE = B + len(img)
asm = Asm(CODE, {})
asm.src(f"""
ld_base:
    mov.w   L_kind,r0           ; the displaced 14 bytes: kind 0x11 -> its own request, else on with r11 = 0 (its movt)
    mov.l   @(r0,r15),r0
    cmp/eq  #17,r0
    bt      ld_k11
    mov     #0,r11
    mov.l   L_next,r0
    jmp     @r0
    nop
ld_k11:
    mov.l   L_k11,r0
    jmp     @r0
    nop
    .align 4
L_next:
    .long {LOAD_NEXT:#x}
L_k11:
    .long {LOAD_K11:#x}
L_kind:
    .word {LOAD_KIND_AT:#x}
    .align 4
""")
code = asm.assemble()
LD_BASE = asm.labels['ld_base']
img += code
# SLOT_AT: Key Shift's buffers and area where they lie in Combined (its stage 19b ends at ~0x092f3000 there): stage 24
# (build_keyshift_dsp.py, 8 Hot Cue Preload target) scans the zero run from stage 19b's end up to 0x09300000 (RUN_TOP,
# the pinned DSP program) for words pointing into it, with Combined's known non-pointers; started right after this
# stage (0x091ffbf0) the run is 1 MB and 29 constants of the copied MK2 engine / the markers stage look like pointers
# into it. Zeros up to SLOT_AT: the same ~62 KB run as Combined, nothing else changes.
SLOT_AT = 0x092c0000
assert B + len(img) <= SLOT_AT, f"ks_base: the input ends at {B + len(img):#x}, above SLOT_AT {SLOT_AT:#x}"
SLOT = SLOT_AT
img += bytes(SLOT - B - len(img))
END = B + len(img)

# ---- the hook
struct.pack_into('<HHHI', img, LOAD_HOOK - B, 0xd001, 0x402b, 0x0009, LD_BASE)

# ---- checks
diff = [B + i for i in range(len(A)) if A[i] != img[i]]
assert diff and min(diff) >= LOAD_HOOK and max(diff) < LOAD_HOOK + 10, [hex(d) for d in diff[:8]]
assert not any(img[SLOT - B:]) and SLOT == END
n = 0
for kind in (0x11, 0x00, 0x33, 0x12, 0x111):
    cpu = sh4emu.CPU(bytearray(img))
    fr = 0x0c000000
    cpu.r[15] = fr
    cpu.poke32(fr + LOAD_KIND_AT, kind)
    for i in range(16):
        if i != 15:
            cpu.r[i] = 0x5a5a0000 + i
    cpu.pc, cpu.T = LOAD_HOOK, 1
    steps = 0
    while cpu.pc not in (LOAD_NEXT, LOAD_K11):
        cpu.step()
        steps += 1
        assert steps < 40, "ld_base: no way out"
    want = LOAD_K11 if kind == 0x11 else LOAD_NEXT
    assert cpu.pc == want and cpu.r[15] == fr and cpu.peek32(fr + LOAD_KIND_AT) == kind, (hex(kind), hex(cpu.pc))
    assert cpu.r[11] == (0x5a5a000b if kind == 0x11 else 0), (hex(kind), hex(cpu.r[11]))
    assert all(cpu.r[i] == 0x5a5a0000 + i for i in range(1, 11)) and all(cpu.r[i] == 0x5a5a0000 + i for i in (12, 13, 14))
    assert not [w for w in cpu.writes], "ld_base writes nothing"
    n += 1

open(outp, 'wb').write(img)
syms = dict(SCR=SCR, SLOT=SLOT, SLOT_SZ=0, LAST=LAST, CMAX=CMAX, fs_lookup=FS_LOOKUP, fs_touch=FS_TOUCH,
            ld_base=LD_BASE, LOAD_HOOK=LOAD_HOOK, AREA=AREA, END=END, img_end=END, hc4_syms=os.path.abspath(syms_in))
json.dump(syms, open(outp + '.syms.json', 'w'), indent=0)
print(f"ks_base: SCR {SCR:#x}, SLOT {SLOT:#x} (0 B, Key Shift grows it), LAST {LAST:#x} = -1, CMAX {CMAX:#x}, "
      f"lookup {FS_LOOKUP:#x}, touch {FS_TOUCH:#x}, load hook -> ld_base {LD_BASE:#x}; {n} kinds on the interpreter OK; "
      f"end {END:#x} (+{END - AREA} B)")
print("sha256", hashlib.sha256(img).hexdigest())
