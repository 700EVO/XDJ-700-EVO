"""XDJ-700 v1.15: the version text on the start-up screen (Tweaks stage 12).

Built on the output of the earlier stages (chainable).

How the stock player shows its version
--------------------------------------
* The app header (0x08000700: "PIONEER DJ", "XDJ-700", "1.15", "20241002"; 32-byte fields) holds the version. The getter
  FUN_08ddf518 returns a pointer to its version field (0xa8000740, "1.15"). Eleven callers: the start-up screen, the
  UTILITY row, the Pro DJ Link packet builders (FUN_08cfc02a reads it as digits: 1150), the service "VERSION
  INFORMATION" screen, the CmnErr / "rei" logs, the firmware update screen ("VerX.XX -> VerX.XX").
* The start-up screen (the Pioneer DJ and rekordbox logos, white text at the bottom right) is the app's: FUN_08dd2e74
  clears a 50-byte stack buffer, strcat()s "Ver " (RAM 0x0e736a64 -> 0xa80d62a4) and the getter's string onto it,
  converts the result to UTF-16 (at most 50 characters) and sets it on the screen's text node. The getter is called
  three times before the main screen, the third from 0x8dd2eaa with the buffer in r4.
* UTILITY > VERSION No.: FUN_08dd18e0 sprintf()s "Ver %s" (0x080d6294) into a 32-byte stack buffer and sets the row's
  value text (reached through the row table at 0x08e637c0, next to the "VERSION No." label).

What this patch does
--------------------
* A new getter in the stage's page returns a pointer to the text given (default "2.0 EVO"); the two pool words
  through which the start-up screen (0x08dd2fec) and the UTILITY row (0x08dd1a84) reach the stock getter point to it:
  both say "Ver 2.0 EVO". Nothing else changes: the header still reads 1.15, so the link packets, the update
  screen's version compare and the logs are the stock ones.
* VERSION_UTILITY=0 leaves the UTILITY row at the stock text (the start-up screen alone changes).
* The text: printable ASCII, at most 27 characters ("Ver %s" has to fit the UTILITY row's 32-byte buffer).
* Code / text: one 4 KB page after the input image (0x091e8000 on the Tweaks chain).

usage: build_version.py <in app (previous stage)> <out app> [text]      (env VERSION_TEXT, VERSION_UTILITY=0)
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000

# ------------------------------------------------------------------------------------------------ stock addresses
GETVER, GETVER_POOL = 0x08ddf518, 0x08ddf530            # mov.l @(5,pc),r0 / rts / nop ; .long 0xa8000740
HEADER_VER = 0x08000740                                 # the header's version field, "1.15" (32 bytes)
SPLASH_FN, SPLASH_MOVL, SPLASH_JSR, SPLASH_POOL = 0x08dd2e74, 0x08dd2e94, 0x08dd2eaa, 0x08dd2fec
SPLASH_CLR, SPLASH_MAX, SPLASH_EMPTY = 0x08dd2e82, 0x08dd2eea, 0x08dd2fd8   # mov #50,r0 / mov #50,r7 / .long 0xa80d62ac
VER_PREFIX_INIT, VER_PREFIX = 0x08e63b08, 0x080d62a4     # the .data initialiser of RAM 0x0e736a64 -> "Ver "
UTIL_FN, UTIL_MOVL, UTIL_JSR, UTIL_POOL = 0x08dd18e0, 0x08dd18ee, 0x08dd18f4, 0x08dd1a84
UTIL_FMT_POOL, VER_FMT = 0x08dd1a88, 0x080d6294          # .long 0xa80d6294 -> "Ver %s"
SPLASH_BUF, UTIL_BUF = 50, 32
PREFIX = "Ver "

TEXT = sys.argv[3] if len(sys.argv) > 3 else os.environ.get('VERSION_TEXT', '2.0 EVO')
UTIL = os.environ.get('VERSION_UTILITY', '1') != '0'
assert TEXT and all(32 <= ord(c) < 127 for c in TEXT), f"VERSION_TEXT must be printable ASCII: {TEXT!r}"
assert len(PREFIX + TEXT) < UTIL_BUF, f"VERSION_TEXT: at most {UTIL_BUF - len(PREFIX) - 1} characters ({TEXT!r})"
assert len(PREFIX + TEXT) < SPLASH_BUF

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
AREA = (B + len(img) + 0xfff) & ~0xfff          # the first 4 KB page after the input image
AREA_END = AREA + 0x1000
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


def movl_target(a):
    w = u16(a)
    assert w >> 12 == 0xd, f"{a:#x}: not mov.l @(disp,pc),rn ({w:04x})"
    return ((a + 4) & ~3) + (w & 0xff) * 4


def pool_users(pool):
    """every mov.l @(disp,pc) within reach that loads this pool word"""
    return [a for a in range(pool - 1020, pool, 2) if u16(a) >> 12 == 0xd and movl_target(a) == pool]


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 12 area not free"
# the stock getter and the header it points at
assert hw(GETVER, 3) == [0xd005, 0x000b, 0x0009] and u32(GETVER_POOL) == 0xa8000740, "FUN_08ddf518: the version getter"
assert img[HEADER_VER - B:HEADER_VER - B + 5] == b'1.15\0', "the header's version field"
# the start-up screen: 50-byte buffer cleared from an empty string, "Ver " + version, converted with a 50-character cap
assert hw(SPLASH_FN, 4) == [0x2fd6, 0x2fe6, 0x4f22, 0x7fcc], "FUN_08dd2e74: push r13, r14, pr / add #-52,r15"
assert u16(SPLASH_CLR) == 0xe000 | SPLASH_BUF and u16(SPLASH_MAX) == 0xe700 | SPLASH_BUF, "FUN_08dd2e74: the 50s"
assert u32(SPLASH_EMPTY) == 0xa80d62ac and img[0x080d62ac - B:0x080d62ac - B + 4] == b'\0\0\0\0', "the empty string"
assert u32(VER_PREFIX_INIT) == 0xa80d62a4 and img[VER_PREFIX - B:VER_PREFIX - B + 5] == PREFIX.encode() + b'\0', '"Ver "'
assert u16(SPLASH_MOVL) == 0xdd55 and movl_target(SPLASH_MOVL) == SPLASH_POOL and u16(SPLASH_JSR) == 0x4d0b, \
    "FUN_08dd2e74: mov.l @(..,pc),r13 / jsr @r13"
assert u32(SPLASH_POOL) == GETVER and pool_users(SPLASH_POOL) == [SPLASH_MOVL], "the start-up screen's getter pool word"
# the UTILITY row: "Ver %s" into a 32-byte buffer
assert hw(UTIL_FN, 7) == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x7f00 | (0x100 - UTIL_BUF)], \
    "FUN_08dd18e0: push r10..r14, pr / add #-32,r15"
assert u16(UTIL_MOVL) == 0xda65 and movl_target(UTIL_MOVL) == UTIL_POOL and u16(UTIL_JSR) == 0x4a0b, \
    "FUN_08dd18e0: mov.l @(..,pc),r10 / jsr @r10"
assert u32(UTIL_POOL) == GETVER and pool_users(UTIL_POOL) == [UTIL_MOVL], "the UTILITY row's getter pool word"
assert u32(UTIL_FMT_POOL) == 0xa80d6294 and img[VER_FMT - B:VER_FMT - B + 7] == b'Ver %s\0', '"Ver %s"'

cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ------------------------------------------------------------------------------------------------ text + getter
TEXT_A = alloc(len(TEXT) + 1)
put_bytes(TEXT_A, TEXT.encode() + b'\0')
asm = f"""
; the version getter of the start-up screen and the UTILITY row (stock: FUN_08ddf518 -> the header's "1.15"); leaf,
; r0 = the text
ver_get:
    mov.l V_text,r0
    rts
    nop
.align 4
V_text:
    .long {TEXT_A:#x}
"""
code_addr = alloc(0x10, 4)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x10, hex(len(code))
put_bytes(code_addr, code)
L = a.labels

# ------------------------------------------------------------------------------------------------ hooks: the pool words
put32(SPLASH_POOL, L['ver_get'])
if UTIL:
    put32(UTIL_POOL, L['ver_get'])

open(sys.argv[2], 'wb').write(img)
print(f"version text: \"{PREFIX}{TEXT}\" on the start-up screen{' and UTILITY > VERSION No.' if UTIL else ''} "
      f"(getter {L['ver_get']:#x}, text {TEXT_A:#x}, page {AREA:#x}; the header's 1.15 and its other readers unchanged)")
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'TEXT': TEXT_A, 'TEXT_STR': TEXT, 'PREFIX': PREFIX, 'UTILITY': UTIL, 'labels': L, 'GETVER': GETVER,
           'AREA': AREA, 'AREA_END': AREA_END, 'code': [code_addr, code_addr + len(code)],
           'pools': {'splash': SPLASH_POOL, 'utility': UTIL_POOL}, 'fns': {'splash': SPLASH_FN, 'utility': UTIL_FN}},
          open(sys.argv[2] + '.syms.json', 'w'), indent=1)
