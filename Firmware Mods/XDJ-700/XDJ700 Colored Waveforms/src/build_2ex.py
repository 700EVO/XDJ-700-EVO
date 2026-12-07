"""Stage 5: the old .2EX self-loader - DEAD CODE, kept only as a 4 KB page reservation.

Nothing calls this code: the fopen hook is never installed (see below), and the 3-band tags (PWV7 / PWV6) come from
the LINK stage's dbserver fetch (build_link.py), for USB tracks too.  The stage still assembles the old cave into its
page (RGB_FCAVE; the Combined build: the page after stage 4's image) so the page's bytes and every later stage's
address stay exactly as they are; the page could be left 0xff, or the stage dropped and the later
pages moved down 4 KB, at a planned re-layout.  There is no switch to install the hook.  The
fopen helper staying stock is checked on the finished app by verify_link.py (and on every UPD by the Combined
check_upds.py).

What the dead code would do: it hooks the fopen helper FUN_08c544a4.  When the WAVEFORM COLOR is 3Band
(device byte 0x0a8be93a == 4) and the path being opened ends ".EXT" (the per-track analysis file), it opens the
".2EX" sibling (same drive = live ctx+8, mode and flags reused from the .EXT call), reads it into BUF2EX, walks its
ANLZ tags for PWV7 (detail/perform) and PWV6 (overview), and publishes a 2-entry mini tag-list at MYLIST.

File API (confirmed on USB, flags arg ignored by fstat/fread):
  open   FUN_08c544a4(drive_ptr, _, path, mode, [sp]=flags) -> FILE*
  fstat  FUN_08de0e7a(fp, &size)            -> writes size
  fread  FUN_08ddfc96(buf, 1, count, fp, flags) -> bytes read
  fclose FUN_08ddf992(fp, flags)

usage: build_2ex.py <in app (after stages 1-4)> <out app>

THE HOOK IS NOT INSTALLED.
Why: with a stock XDJ-700 loading a track from the modded player over LINK, the modded player's display
hangs (playback goes on, then stops) and the other player's load never finishes.  The cause: the
fopen helper is also used by the DB server's cue cache (FUN_08d01524, "DB/cache/cue", reached from the server's cue
request handler FUN_08bacb38): a client's cue request that misses the cache opens the track's .EXT, and in 3BAND this
loader then reads the .2EX and walked its ANLZ sections with 32-bit loads at each section start - which sit at odd
offsets in most .2EX files (any PPTH / PWV7 length that is not a multiple of 4). The SH-4 raises an address error
(EXPEVT 0xe0, SPC in the walk), the stock fatal handler stops the GUI; the DSP plays on until
its data runs out. It would also publish the CLIENT's track into MYLIST / BUF2EX (raw, unaligned pointers) and is not
re-entrant. The deck's own loads never come through here: their 3-band tags come from the LINK stage's 0x2c04
fetch (build_link.py), which asks the own dbserver for a USB track, byte-copies each tag to an aligned buffer and
publishes MYLIST. So the trampoline is left out; the cave stays in the image (dead code), so no address moves.
"""
import sys, os, struct, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
img = bytearray(open(sys.argv[1], 'rb').read())
def u16(a): return struct.unpack_from('<H', img, a - B)[0]

RESUME, FCAVE = 0x08c544b0, 0x080fa000          # (RESUME: where the dead code's tail would have jumped back to)
OPENFN, FSTATFN, FREADFN, FCLOSEFN = 0x08c544a4, 0x08de0e7a, 0x08ddfc96, 0x08ddf992
COLB = 0x0a8be93a
MYLIST, BUF2EX, SIZECAP = 0x094ff000, 0x095a0000, 0x60000   # (dead stage; BUF2EX kept equal to build_link's)
PATH_2EX, SIZE, FP, SVFL = 0x094ff100, 0x094ff180, 0x094ff184, 0x094ff188
SCR, SAV = 0x094ff190, 0x094ff1a0
PMAI_LE, PWV7_LE, PWV6_LE = 0x49414d50, 0x37565750, 0x36565750

# the fopen helper's stock prologue (the dead code once displaced it): it must be stock in the input, and this stage leaves it
for a, v in [(0x08c544a4,0x2fd6),(0x08c544a6,0x2fe6),(0x08c544a8,0x4f22),
             (0x08c544aa,0x93be),(0x08c544ac,0x3f3c),(0x08c544ae,0x6d73),(0x08c544b0,0xd7bd)]:
    assert u16(a) == v, f"stock prologue changed at {a:#x}"
FCAVE_END = 0x080fc000
if os.environ.get('RGB_FCAVE'):       # RGB_FCAVE: a 4 KB block elsewhere (the combined build: after the image), image extended
    FCAVE = int(os.environ['RGB_FCAVE'], 0)
    FCAVE_END = FCAVE + 0x1000
    if len(img) < FCAVE_END - B:
        img += b'\xff' * (FCAVE_END - B - len(img))
assert set(img[FCAVE - B:FCAVE - B + 0x600]) == {0xff}, "fetch cave area not free"

a = Asm(FCAVE, symbols=dict(RESUME=RESUME, COLB=COLB, MYLIST=MYLIST, BUF2EX=BUF2EX, SIZECAP=SIZECAP,
        PATH_2EX=PATH_2EX, SIZE=SIZE, FP=FP, SVFL=SVFL, SCR=SCR, SAV=SAV,
        PMAI_LE=PMAI_LE, PWV7_LE=PWV7_LE, PWV6_LE=PWV6_LE,
        OPENFN=OPENFN, FSTATFN=FSTATFN, FREADFN=FREADFN, FCLOSEFN=FCLOSEFN))
a.src("""
hk:
    mov.l L_scr,r0
    mov.l r2,@r0
    mov.l r3,@(4,r0)
    mov.l L_colb,r0
    mov.b @r0,r1
    mov #4,r2
    cmp/eq r2,r1
    bt col4
    bra skip
    nop
col4:
    mov r6,r5
w1:
    mov.w @r5,r1
    tst r1,r1
    bt w1d
    add #2,r5
    bra w1
    nop
w1d:
    add #-8,r5
    mov.w @r5,r0
    mov #0x2e,r2
    cmp/eq r2,r0
    bf nope
    mov.w @(2,r5),r0
    mov #0x45,r2
    cmp/eq r2,r0
    bf nope
    mov.w @(4,r5),r0
    mov #0x58,r2
    cmp/eq r2,r0
    bf nope
    mov.w @(6,r5),r0
    mov #0x54,r2
    cmp/eq r2,r0
    bt match
nope:
    bra skip
    nop
match:
    mov r6,r1
    mov.l L_p2ex,r2
cp:
    mov.w @r1,r0
    mov.w r0,@r2
    tst r0,r0
    bt cpd
    add #2,r1
    add #2,r2
    bra cp
    nop
cpd:
    add #-6,r2
    mov #0x32,r0
    mov.w r0,@r2
    mov #0x45,r0
    mov.w r0,@(2,r2)
    mov #0x58,r0
    mov.w r0,@(4,r2)
    mov.l L_mylist,r1
    mov #0,r0
    mov.l r0,@r1
    mov.l L_scr,r0
    mov.l @r0,r2
    mov.l @(4,r0),r3
    mov.l L_sav,r0
    mov.l r2,@r0
    mov.l r4,@(4,r0)
    mov.l r6,@(8,r0)
    mov.l r7,@(12,r0)
    sts pr,r1
    mov.l r1,@(16,r0)
    mov.l @r15,r1
    mov.l L_svfl,r0
    mov.l r1,@r0
    mov.l L_openfn,r0
    mov.l L_svfl,r1
    mov.l @r1,r1
    mov.l L_p2ex,r6
    mov #0,r5
    mov.l L_sav,r2
    mov.l @(4,r2),r4
    mov.l @(12,r2),r7
    add #-16,r15
    mov.l r1,@r15
    jsr @r0
    nop
    add #16,r15
    mov.l L_fp,r1
    mov.l r0,@r1
    tst r0,r0
    bf openok
    bra frestore
    nop
openok:
    mov.l L_fstatfn,r2
    mov r0,r4
    mov.l L_size,r5
    mov.l L_svfl,r0
    mov.l @r0,r6
    jsr @r2
    nop
    mov.l L_size,r0
    mov.l @r0,r6
    mov.l L_cap,r1
    cmp/hs r1,r6
    bf sizeok
    mov r1,r6
sizeok:
    mov.l L_buf,r4
    mov #1,r5
    mov.l L_fp,r0
    mov.l @r0,r7
    mov.l L_svfl,r0
    mov.l @r0,r0
    add #-16,r15
    mov.l r0,@r15
    mov.l L_freadfn,r0
    jsr @r0
    nop
    add #16,r15
    mov.l L_fp,r0
    mov.l @r0,r4
    mov.l L_svfl,r0
    mov.l @r0,r5
    mov.l L_fclosefn,r0
    jsr @r0
    nop
    mov.l L_buf,r1
    mov.l @r1,r0
    mov.l L_pmai,r2
    cmp/eq r2,r0
    bt pmai_ok
    bra frestore
    nop
pmai_ok:
    mov.l L_mylist,r3
    mov #0,r0
    mov.l r0,@(8,r3)
    mov.l r0,@(16,r3)
    mov.l r0,@(24,r3)
    mov.l r0,@(32,r3)
    mov #2,r0
    mov.l r0,@r3
    mov.l @(4,r1),r0
    swap.b r0,r0
    swap.w r0,r0
    swap.b r0,r0
    mov r1,r2
    add r0,r2
    mov.l @(8,r1),r0
    swap.b r0,r0
    swap.w r0,r0
    swap.b r0,r0
    mov r1,r4
    add r0,r4
walk:
    mov r2,r0
    add #12,r0
    cmp/hi r4,r0
    bt walkdone
    mov.l @r2,r0
    mov.l L_pwv7,r5
    cmp/eq r5,r0
    bt is7
    mov.l L_pwv6,r5
    cmp/eq r5,r0
    bt is6
    bra adv
    nop
is7:
    mov.l L_mylist,r3
    mov.l L_pwv7,r0
    mov.l r0,@(8,r3)
    mov.l @(8,r2),r0
    swap.b r0,r0
    swap.w r0,r0
    swap.b r0,r0
    mov.l r0,@(12,r3)
    mov.l r2,@(16,r3)
    bra adv
    nop
is6:
    mov.l L_mylist,r3
    mov.l L_pwv6,r0
    mov.l r0,@(24,r3)
    mov.l @(8,r2),r0
    swap.b r0,r0
    swap.w r0,r0
    swap.b r0,r0
    mov.l r0,@(28,r3)
    mov.l r2,@(32,r3)
    bra adv
    nop
adv:
    mov.l @(8,r2),r0
    swap.b r0,r0
    swap.w r0,r0
    swap.b r0,r0
    mov #12,r5
    cmp/hs r5,r0
    bf walkdone
    add r0,r2
    bra walk
    nop
walkdone:
frestore:
    mov.l L_sav,r0
    mov.l @r0,r2
    mov.l @(4,r0),r4
    mov.l @(8,r0),r6
    mov.l @(12,r0),r7
    mov.l @(16,r0),r1
    lds r1,pr
    bra disp
    nop
skip:
    mov.l L_scr,r0
    mov.l @r0,r2
    mov.l @(4,r0),r3
disp:
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.l L_ff00,r3
    add r3,r15
    mov r7,r13
    mov.l L_back,r0
    jmp @r0
    nop
    .align 4
L_scr:
    .long SCR
L_sav:
    .long SAV
L_colb:
    .long COLB
L_p2ex:
    .long PATH_2EX
L_mylist:
    .long MYLIST
L_size:
    .long SIZE
L_fp:
    .long FP
L_svfl:
    .long SVFL
L_buf:
    .long BUF2EX
L_cap:
    .long SIZECAP
L_pmai:
    .long PMAI_LE
L_pwv7:
    .long PWV7_LE
L_pwv6:
    .long PWV6_LE
L_openfn:
    .long OPENFN
L_fstatfn:
    .long FSTATFN
L_freadfn:
    .long FREADFN
L_fclosefn:
    .long FCLOSEFN
L_ff00:
    .long 0xffffff00
L_back:
    .long RESUME
""")
code = a.assemble()
assert FCAVE + len(code) <= FCAVE_END, f"fetch cave too big ({len(code)})"
img[FCAVE - B:FCAVE - B + len(code)] = code
# no trampoline: the hook would crash the DB server's cue cache
# in 3BAND (see the docstring).  The helper is still the stock one in what this stage writes:
assert img[0x08c544a4 - B:0x08c544b2 - B] == bytes.fromhex('d62fe62f224fbe933c3f736dbdd7'), "fopen helper 0x08c544a4 not stock"
print("build_2ex: the fopen hook is NOT installed (since 2026-11-09; this page is dead code, kept as a reservation)")
# symbols for Combined's checks: the dead page and the RAM words its dead code names (reserved)
import json
json.dump({'stage': 'build_2ex.py', 'dead': True, 'FCAVE': FCAVE, 'FCAVE_END': FCAVE_END, 'CODE_END': FCAVE + len(code),
           'MYLIST': MYLIST, 'BUF2EX': BUF2EX, 'SIZECAP': SIZECAP, 'PATH_2EX': PATH_2EX, 'SIZE': SIZE, 'FP': FP,
           'SVFL': SVFL, 'SCR': SCR, 'SAV': SAV, 'RAM_END': SAV + 0x10}, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
open(sys.argv[2], 'wb').write(img)
print(f"2EX fetch cave {len(code)} bytes at {FCAVE:#x}..{FCAVE + len(code):#x}; MYLIST {MYLIST:#x} BUF2EX {BUF2EX:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
