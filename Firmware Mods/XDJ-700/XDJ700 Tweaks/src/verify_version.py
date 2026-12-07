"""Unit-test the version text stage (build_version.py) on the SH-4 interpreter.

  * only the getter pool word(s) and the stage's own page differ from the input app; the stock getter, the header's
    "1.15", the "Ver " prefix and the "Ver %s" format are unchanged
  * the new getter, run: returns the text's address; the text there is the one built in (NUL-terminated, in the page)
  * FUN_08dd2e74 (the start-up screen), run with the string helpers real and the conversion / GUI calls stubbed: the
    buffer handed to the conversion reads "Ver <text>" with its length and the 50-character cap, the GUI set-text call
    gets the UTF-16 buffer with "Ver <text>"
  * FUN_08dd18e0 (UTILITY > VERSION No.), run with sprintf stubbed (FUN_08e1dd0c: the buffer in r4, the format and its
    arguments pushed on the stack): the format is "Ver %s", its argument the text (or the stock header's field when the
    row was left stock); the row's value text and length

usage: verify_version.py <patched app> <input app>   (reads <patched app>.syms.json)
"""
import sys, os, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, EmuError

APP, INP = sys.argv[1], sys.argv[2]
B = 0x08000000
IMG = open(APP, 'rb').read()
INIMG = open(INP, 'rb').read()
SY = json.load(open(APP + '.syms.json'))
L = SY['labels']
TEXT, PREFIX, UTIL = SY['TEXT_STR'], SY['PREFIX'], SY['UTILITY']
TEXT_A, GETVER, AREA, AREA_END = SY['TEXT'], SY['GETVER'], SY['AREA'], SY['AREA_END']
SPLASH_POOL, UTIL_POOL = SY['pools']['splash'], SY['pools']['utility']
SPLASH_FN, UTIL_FN = SY['fns']['splash'], SY['fns']['utility']
HEADER_VER, VER_PREFIX_RAM, VER_PREFIX, VER_FMT = 0x08000740, 0x0e736a64, 0xa80d62a4, 0x080d6294
STRCAT, STRLEN, MEMSET, MEMCPY, SPRINTF = 0x08e1dd7c, 0x08e1ddb4, 0x08e1d954, 0x08e1d2e0, 0x08e1dd0c
CONVERT, SETTEXT, SHOW = 0x08db70f8, 0x08db58aa, 0x08db5a8c          # start-up screen: ASCII -> UTF-16, set, show
WCSLEN, TOUTF16 = 0x08dfb2c4, 0x08dfb66e                            # UTILITY row: label length, ASCII -> UTF-16
BUF16, BUF16_MAX = 0x0e736a74, 50
u32 = lambda a: struct.unpack_from('<I', IMG, a - B)[0]
in32 = lambda a: struct.unpack_from('<I', INIMG, a - B)[0]

total = fails = 0


def check(cond, msg):
    global total, fails
    total += 1
    if not cond:
        fails += 1
        print("  FAIL:", msg)


def cstr(c, a, n=64):
    s = bytearray()
    while len(s) < n:
        b = c.rb(a + len(s))
        if b == 0:
            break
        s.append(b)
    return s.decode('latin-1')


def wstr(c, a, n=64):
    s = ''
    while len(s) < n:
        w = c.rb(a + 2 * len(s)) | c.rb(a + 2 * len(s) + 1) << 8
        if w == 0:
            break
        s += chr(w)
    return s


def cpu():
    c = CPU(bytearray(IMG))
    c.r[15] = 0x0fff0000
    for i in range(8, 15):
        c.r[i] = 0x5e000000 + 0x111 * i
    return c


def stub(c, a, f): c.stubs[a & 0x1fffffff] = f


# ------------------------------------------------------------------------------------------------ 1 static
print("[1] the bytes")
allowed = [(SPLASH_POOL, SPLASH_POOL + 4)] + ([(UTIL_POOL, UTIL_POOL + 4)] if UTIL else []) + [(AREA, AREA_END)]
n = min(len(IMG), len(INIMG))
diff = []
for off in range(0, n, 256):
    if IMG[off:off + 256] != INIMG[off:off + 256]:
        diff += [i + B for i in range(off, min(off + 256, n)) if IMG[i] != INIMG[i]]
diff += list(range(n + B, len(IMG) + B))
stray = [hex(a) for a in diff if not any(lo <= a < hi for lo, hi in allowed)]
check(not stray, f"bytes changed outside the pool word(s) and the page: {stray[:6]}")
check(set(INIMG[AREA - B:min(AREA_END, B + len(INIMG)) - B]) <= {0xff}, "the page was free in the input")
check(IMG[GETVER - B:GETVER - B + 6] == INIMG[GETVER - B:GETVER - B + 6] and u32(0x08ddf530) == 0xa8000740, "stock getter unchanged")
check(IMG[HEADER_VER - B:HEADER_VER - B + 32] == INIMG[HEADER_VER - B:HEADER_VER - B + 32] == b'1.15\0' + b' ' * 27,
      "the header's version field unchanged (1.15)")
check(IMG[(VER_PREFIX & 0x1fffffff) - B:][:5] == b'Ver \0', '"Ver " unchanged')
check(IMG[VER_FMT - B:VER_FMT - B + 7] == b'Ver %s\0', '"Ver %s" unchanged')
check(u32(SPLASH_POOL) == L['ver_get'] and in32(SPLASH_POOL) == GETVER, "start-up screen pool word -> the new getter")
check(u32(UTIL_POOL) == (L['ver_get'] if UTIL else GETVER) and in32(UTIL_POOL) == GETVER,
      "UTILITY row pool word -> " + ("the new getter" if UTIL else "the stock getter (VERSION_UTILITY=0)"))
check(AREA <= TEXT_A < AREA_END and AREA <= L['ver_get'] < AREA_END and L['ver_get'] % 4 == 0, "getter and text in the page")
check(IMG[TEXT_A - B:TEXT_A - B + len(TEXT) + 1] == TEXT.encode() + b'\0', "the text, NUL-terminated")
check(len(PREFIX + TEXT) < 32 and len(PREFIX + TEXT) < 50, "the text fits both buffers")

# ------------------------------------------------------------------------------------------------ 2 the getter
print("[2] the getter")
c = cpu()
r0 = c.call(L['ver_get'])
check(r0 == TEXT_A and cstr(c, r0) == TEXT, f"ver_get -> {r0:#x} {cstr(c, r0)!r}")
check(c.steps <= 4, f"leaf, {c.steps} steps")

# ------------------------------------------------------------------------------------------------ 3 the start-up screen
print("[3] FUN_08dd2e74: the start-up screen")
c = cpu()
c.poke32(VER_PREFIX_RAM, VER_PREFIX)                # .data: the "Ver " pointer
got = {}


def st_memset(c):
    for i in range(c.r[6]):
        c.wb(c.r[4] + i, c.r[5] & 0xff)
    c.r[0] = c.r[4]


def st_convert(c):
    src, ln, dst, mx = c.r[4], c.r[5], c.r[6], c.r[7]
    got['convert'] = (cstr(c, src), ln, dst, mx, c.peek32(c.r[15]))
    s = cstr(c, src)[:mx]
    for i, ch in enumerate(s):
        c.wb(dst + 2 * i, ord(ch)); c.wb(dst + 2 * i + 1, 0)
    c.r[0] = len(s)


def st_settext(c):
    got['settext'] = (c.r[4], c.r[5], c.r[6], wstr(c, c.r[6]))
    c.r[0] = 0x0ffe0000


def st_show(c):
    got['show'] = (c.r[4] & 0xffffffff, c.r[5], c.r[6])
    c.r[0] = 0


stub(c, MEMSET, st_memset)
stub(c, CONVERT, st_convert)
stub(c, SETTEXT, st_settext)
stub(c, SHOW, st_show)
try:
    r0 = c.call(SPLASH_FN, max_steps=20000)
    check(r0 == 0, f"returns 0 ({r0:#x})")
    want = PREFIX + TEXT
    cv = got.get('convert')
    check(cv is not None and cv[0] == want and cv[1] == len(want) and cv[2] == BUF16 and cv[3] == BUF16_MAX and cv[4] == 1,
          f"conversion gets {cv!r} (want {want!r}, {len(want)}, {BUF16:#x}, {BUF16_MAX}, flag 1)")
    stx = got.get('settext')
    check(stx is not None and stx[:3] == (0, 1, BUF16) and stx[3] == want, f"set-text gets {stx!r}")
    check(got.get('show') == (0xffffffff, 0, 100), f"show gets {got.get('show')!r}")
    check(c.peek32(0x0e736a68) == 0x0e736a1c and c.peek32(0x0e736a6c) == 0 and c.peek32(0x0e736a70) == 0, "the screen words")
    check(GETVER not in c.trace and L['ver_get'] in c.trace, "the new getter ran, the stock one did not")
except EmuError as e:
    check(False, f"start-up screen run: {e}")

# ------------------------------------------------------------------------------------------------ 4 the UTILITY row
print("[4] FUN_08dd18e0: UTILITY > VERSION No.")
c = cpu()
LABEL, P1, P2, NODE0, NODE1 = 0x0ffd0000, 0x0ffd0100, 0x0ffd0110, 0x0ffd1000, 0x0ffd1400
label = "VERSION No."
for i, ch in enumerate(label):
    c.wb(LABEL + 2 * i, ord(ch)); c.wb(LABEL + 2 * i + 1, 0)
c.wb(LABEL + 2 * len(label), 0); c.wb(LABEL + 2 * len(label) + 1, 0)
c.poke32(P1, LABEL)
c.poke32(P2, NODE0); c.poke32(P2 + 4, NODE1)
for a in (NODE0, NODE1):
    for i in range(0x220):
        c.wb(a + i, 0xee)
c.wb(NODE0, 0x40)
got = {}


def st_wcslen(c):
    got['wcslen'] = c.r[4]
    c.r[0] = len(wstr(c, c.r[4]))


def st_memcpy(c):
    got.setdefault('memcpy', []).append((c.r[4], c.r[5], c.r[6]))
    for i in range(c.r[6]):
        c.wb(c.r[4] + i, c.rb(c.r[5] + i))
    c.r[0] = c.r[4]


def st_sprintf(c):
    # FUN_08e1dd0c: r4 = the buffer, the format and its arguments on the stack ([sp], [sp + 4], ..), as the callers push them
    fmt, arg = cstr(c, c.peek32(c.r[15])), c.peek32(c.r[15] + 4)
    got['sprintf'] = (c.r[4], fmt, arg, cstr(c, arg))
    s = fmt.replace('%s', cstr(c, arg))
    for i, ch in enumerate(s):
        c.wb(c.r[4] + i, ord(ch))
    c.wb(c.r[4] + len(s), 0)
    c.r[0] = len(s)


def st_toutf16(c):
    s = cstr(c, c.r[5])
    got['toutf16'] = (c.r[4], s)
    for i, ch in enumerate(s):
        c.wb(c.r[4] + 2 * i, ord(ch)); c.wb(c.r[4] + 2 * i + 1, 0)
    c.r[0] = len(s)


stub(c, MEMSET, st_memset)
stub(c, WCSLEN, st_wcslen)
stub(c, MEMCPY, st_memcpy)
stub(c, SPRINTF, st_sprintf)
stub(c, TOUTF16, st_toutf16)
try:
    r0 = c.call(UTIL_FN, (P1, P2), max_steps=20000)
    check(r0 == 0, f"returns 0 ({r0:#x})")
    sp = got.get('sprintf')
    want_arg = TEXT_A if UTIL else 0xa8000740
    want_txt = TEXT if UTIL else "1.15"
    check(sp is not None and sp[1] == "Ver %s" and sp[2] == want_arg and sp[3] == want_txt,
          f"sprintf gets {sp!r} (want 'Ver %s', {want_arg:#x} {want_txt!r})")
    check(sp is not None and 0x0fff0000 - 64 <= sp[0] < 0x0fff0000, f"sprintf's buffer on the stack ({sp and hex(sp[0])})")
    tu = got.get('toutf16')
    check(tu == (NODE1 + 0x1e, PREFIX + want_txt), f"row value text: {tu!r}")
    check(wstr(c, NODE1 + 0x1e) == PREFIX + want_txt and c.rb(NODE1 + 0x1c) == len(PREFIX + want_txt) and c.rb(NODE1 + 0x1d) == 0,
          f"node 1: {wstr(c, NODE1 + 0x1e)!r}, length {c.rb(NODE1 + 0x1c)}")
    check(wstr(c, NODE0 + 0x1e) == label and c.rb(NODE0 + 0x1c) == len(label) and c.rb(NODE0) == 0x41,
          f"node 0: the label {wstr(c, NODE0 + 0x1e)!r}, flag {c.rb(NODE0):#x}")
    check(got.get('wcslen') == LABEL and got.get('memcpy') == [(NODE0 + 0x1e, LABEL, 2 * len(label))], "label copy as stock")
    check((L['ver_get'] in c.trace) == UTIL and (GETVER in c.trace) != UTIL, "the getter run is the expected one")
except EmuError as e:
    check(False, f"UTILITY row run: {e}")

print(f"{total - fails}/{total} checks passed")
sys.exit(1 if fails else 0)
