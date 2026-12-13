"""Unit-test the RGB waveform renderer on the SH-4 interpreter: the detail screen (FUN_08dc39b6, also the KEY SHIFT
view) or the PERFORM screen (FUN_08dc2754, build_perform.py).

both screens run ONE shared body (build_rgb.py RGB_BODY = the far page + 0x1800) from their own
low-cave entry with a per-screen config; this one verifier covers both.  The view picks the entry, the stock
register contract at the hook, the row count / bottom-row offset (PERFORM: PERFORM_ROWS read back from the app) and the
stock fallback state.  The checks of the shared body's own layout (the caller's register saved at the detail entry,
r2 on the PERFORM fallback, the configs, the body, the freed reserve, VAR_COL gone) are counted separately and
printed as "+N new".

The patched app's own bytes are executed (entry = the screen's cave, exactly as the detour reaches it: after the
stock `mov.l pal,rX ; jmp @rX ; shll` sequence).  For every zoom window size and a spread of positions
and flag values the rows written are compared against a Python model of the XDJ-1000MK2 1.45 RGB branch
(FUN_095345da; PERFORM_ROWS=50 builds: its twin FUN_095320d4, 50 rows), and the registers at the EXIT against a row
loop's (r0 EXIT, r2 untouched, r3 step, r4, r5 colour, r6 flags base, r7 flag word, r8, r10 height, r11 config, r12 past
the top row, r13 0, r14 rows; r1 is scratch).  1500 random columns more (heights all 31 / all 0 / ties / random, junk
in the low bits, every flag kind, windows 1..16 to the track end) against the same model.  Every fallback path must
reach the screen's blue column (config +20 = build_rgb.py's blue_fast, the same for both screens) with its register
contract (r2 = &palette[shade], r9 = column * 2 + work base, r10 height, r8 flags index, r11 config) and the work buffer
untouched, and then draw the blue column there (bar = palette[shade], flag rows, GRAD14 background).

Request cache (the MK2 builds its waveform request WITH a private copy of the colour data): the stock tag list is read
once per new waveform request (key = request+8, PWV3 object, its column count) and copied; every later call of the same
request draws from the copy, whatever the stock code does to the list meanwhile (it clears and rebuilds it while the old
request is still drawn).  A new request with no usable colour data is blue at once (no timer).

usage: verify_rgb.py <patched app> [detail|perform]
       verify_rgb.py <patched app> --mutate     both views on the app, then twelve planted mutants of the shared-body code
                                                (configs, entries, the body's dispatch / draw, blue_fast), each must fail a view
"""
import sys, os, random, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

APP = sys.argv[1]
import symcheck                         # --syms <stage syms> cross-check
_ARGS = symcheck.positional(sys.argv, 2)
VIEW = _ARGS[0] if _ARGS else 'detail'
assert VIEW in ('detail', 'perform'), VIEW
B = 0x08000000
img = bytearray(open(APP, 'rb').read())
# --c2: run on the image as c2_init leaves it on the player (linklayout.c2_state_image: the private
# PWV5 copy R5 in the pool block, room 0x108000; the descriptor and the RGB body's literal rewritten)
C2STATE = '--c2' in sys.argv
if C2STATE:
    import linklayout as _LLc
    assert _LLc.image_c2(bytes(img)), "--c2: not a LINK_C2 image"
    img = bytearray(_LLc.c2_state_image(bytes(img), block=_LLc.TEST_BLOCK))

# the two screens: entry (the detour literal's target), the stock loop head / post-loop exit, the
# palette, the low cave the entry / finish / config live in; caller = the register the hook saves to @(8,r15) for the
# stock epilogue (detail r11, PERFORM r13), set to SAVED at the hook
VIEWS = {'detail': dict(CAVE=0x080fc020, RET=0x08dc3b9a, EXIT=0x08dc3bfe, PAL=0x0e736150, LO=0x080fc000, END=0x080fc300),
         'perform': dict(CAVE=0x080fe020, RET=0x08dc2942, EXIT=0x08dc29a6, PAL=0x0e735fa8, LO=0x080fe000, END=0x080fe200)}
_V = VIEWS[VIEW]
CAVE, RET, EXIT, PAL = _V['CAVE'], _V['RET'], _V['EXIT'], _V['PAL']
# the canvas row: 504 px (0x3f0 B) stock, 536 px (0x430 B) after the Combined's wide detail
# stage wd19 - read from the image (the main canvas' memset size, 143 rows)
ROW = struct.unpack_from('<I', img, 0x08dc3b4c - B)[0] // 143
assert ROW in (0x3f0, 0x430), f"canvas row {ROW:#x}: neither the stock's nor the wide stage's"
if VIEW == 'detail':
    ROWS, BASE, SAVED = 55, 70 * ROW, 0x11111111
else:
    ROWS = 55 if struct.unpack_from('<H', img, 0x08dc290e - B)[0] == 0xea37 else 50   # build_perform.py PERFORM_ROWS
    BASE, SAVED = (70 * ROW if ROWS == 55 else 65 * ROW), 0x13572468
ORIG_R13 = SAVED


# ---- self-location of the shared-body code (no syms, no environment: from the fixed entries and findtag's marker)
def _u16(im, a): return struct.unpack_from('<H', im, a - B)[0]
def _u32(im, a): return struct.unpack_from('<I', im, a - B)[0]


def far_page(im):
    """the far page (RGB_BAND3): findtag's stub at +0x1f00 starts with mov #-1,r2"""
    for a in range(0x080f8000, 0x0a000000, 0x1000):
        if a - B + 0x1f10 <= len(im) and _u16(im, a + 0x1f00) == 0xe2ff:
            return a
    return None


def find_word(im, lo, hi, w):
    hits = [a for a in range(lo, hi, 2) if _u16(im, a) == w]
    return hits[0] if hits else None


def lit_load(im, lo, hi, reg):
    """the first mov.l @(disp,PC),reg in [lo, hi): (pc, literal address)"""
    for pc in range(lo, hi, 2):
        w = _u16(im, pc)
        if w >> 12 == 0xd and (w >> 8) & 15 == reg:
            return pc, ((pc + 4) & ~3) + (w & 0xff) * 4
    return None, None


def locate(im):
    """{body, b3fb, d_cfg, p_cfg, d_finish, p_finish, blue, rampend, ...} or None entries where the code is not found.
    The finishes (the stock-loop route, no config points at them) follow their entry's `jmp @r0 ; nop`; blue = the detail
    config's +20 (blue_fast); rampend = the body's literal of band3's ramp table end (64 halfwords ramp(64)..ramp(1))"""
    L = {}
    fp = far_page(im)
    L['page'] = fp
    L['body'] = fp + 0x1800 if fp else None
    for v, e in (('d', 0x080fc020), ('p', 0x080fe020)):
        pc, la = lit_load(im, e, e + 0x20, 11)          # mov.l X_cfg,r11 in the entry
        L[v + '_cfgload'] = pc
        L[v + '_cfg'] = _u32(im, la) if la else None
        j = find_word(im, e, e + 0x20, 0x402b)          # jmp @r0 (to the body), its nop, then the finish
        L[v + '_finish'] = j + 4 if j and _u16(im, j + 2) == 0x0009 else None
    L['blue'] = _u32(im, L['d_cfg'] + 20) if L['d_cfg'] else None
    L['rampend'] = None
    if fp:
        ramp = [((k >> 3) << 11) | ((k >> 2) << 5) | (k >> 3) for k in range(64, 0, -1)]
        for a in range(fp + 0x1800, fp + 0x1c00, 4):
            v = _u32(im, a)
            if fp <= v - 128 < fp + 0x1800 and [_u16(im, v - 128 + 2 * i) for i in range(64)] == ramp:
                L['rampend'] = (a, v)
                break
    return L


if '--mutate' in sys.argv:
    # ---- planted mutants of the shared-body code: each must make at least one view fail (or run away / raise)
    import subprocess, tempfile
    L = locate(img)
    assert L['body'] and _u16(img, L['body']) >> 12 == 0xa and _u16(img, L['body'] + 2) == 0x0009, "no shared RGB body"
    BODY, DC, PC_ = L['body'], L['d_cfg'], L['p_cfg']
    BEND = BODY + 0x200
    muts = []

    def m32(name, a, v, views=('detail', 'perform')):
        m = bytearray(img); struct.pack_into('<I', m, a - B, v); muts.append((name, m, views))

    def m16(name, pairs, views=('detail', 'perform')):
        m = bytearray(img)
        for a, v in pairs:
            assert a, name
            struct.pack_into('<H', m, a - B, v)
        muts.append((name, m, views))
    m32('M1 d_cfg rows 55 -> 54', DC + 4, 54)
    m32('M2 p_cfg +20 = d_finish (PERFORM falls back through the detail\'s stock route)', PC_ + 20, L['d_finish'])
    m32('M3 d_cfg +12 = the PERFORM EXIT', DC + 12, VIEWS['perform']['EXIT'])
    m16('M4 draw_rgb: the rows and row-step loads swapped (+8 <-> +4)',
        [(find_word(img, BODY, BEND, 0x53b2), 0x53b1), (find_word(img, BODY, BEND, 0x5db1), 0x5db2)])
    m16('M5 rb_main cmp/eq #3 -> #2', [(find_word(img, BODY, BEND, 0x8803), 0x8802)])
    m16('M6 PERFORM entry without mov.l r13,@(8,r15)', [(find_word(img, 0x080fe020, 0x080fe040, 0x1fd2), 0x0009)])
    m16('M7 the body\'s mov r11,r14 (band3 config) -> nop', [(find_word(img, BODY, BEND, 0x6eb3), 0x0009)])
    m16('M8 rgb_b3fb without the r11 reload', [(BODY + 4, 0x0009), (find_word(img, BODY + 4, BODY + 12, 0x6bb2), 0x0009)])
    # M9: the detail stub's r11 save and its config load swapped (the literal displacement recomputed for the new pc)
    sv = find_word(img, 0x080fc020, 0x080fc040, 0x1fb2)
    ld, la = L['d_cfgload'], lit_load(img, 0x080fc020, 0x080fc040, 11)[1]
    disp = (la - ((sv + 4) & ~3)) // 4
    m16('M9 detail stub: r11 saved after the config load', [(sv, 0xdb00 | disp), (ld, 0x1fb2)])
    BF = L['blue']
    m16('M10 blue_fast: the bar colour not read (mov.w @r2,r2 -> nop)', [(find_word(img, BF, BF + 0x20, 0x6221), 0x0009)])
    m16('M11 blue_fast: the flag-8 row 0xb300 -> 0xb301', [(find_word(img, BF, BF + 0x80, 0xb300), 0xb301)])
    m32('M12 the RGB body\'s ramp table end + 2 (the background ramp one row off)', L['rampend'][0], L['rampend'][1] + 2)
    me = os.path.abspath(__file__)
    tmpd = tempfile.mkdtemp(prefix='verify_rgb_mut_')

    def runv(path, view):
        r = subprocess.run([sys.executable, '-I', me, path, view], capture_output=True, text=True)
        return r.returncode, (r.stdout.strip().splitlines() or ['(no output)'])[-1]
    ok = True
    base = os.path.join(tmpd, 'base.bin'); open(base, 'wb').write(img)
    for v in ('detail', 'perform'):
        rc, last = runv(base, v)
        print(f"  unmutated [{v}]: {last}")
        ok &= rc == 0
    caught, missed, equiv = 0, [], []
    for name, m, views in muts:
        p = os.path.join(tmpd, 'mut.bin'); open(p, 'wb').write(m)
        res = [(v,) + runv(p, v) for v in views]
        hit = [f"{v}: {last}" for v, rc, last in res if rc != 0]
        if hit:
            caught += 1
            print(f"  caught  {name}  ({'; '.join(hit)})")
        elif name.startswith('M8'):
            equiv.append(name)
            print(f"  equivalent  {name}  (band3 never touches r11 before a fallback: the reload is belt and braces)")
        else:
            missed.append(name)
            print(f"  MISSED  {name}")
    for f in os.listdir(tmpd):
        os.remove(os.path.join(tmpd, f))
    os.rmdir(tmpd)
    print(f"mutations: {caught}/{len(muts)} caught" + (f", {len(equiv)} equivalent (M8)" if equiv else "")
          + (f"; missed: {missed}" if missed else ""))
    sys.exit(0 if ok and not missed else 1)
_LOC = locate(img)
BLUE = _LOC['blue']                     # the blue column every fallback reaches: blue_fast (both screens' config +20)
VCFG = _LOC['d_cfg' if VIEW == 'detail' else 'p_cfg']
G14 = _u32(img, 0x08dc3bec)             # GRAD14 (the detail lookup's literal), the blue background's table
from trkmode import mode_byte
MODE = mode_byte(img)                   # the deck track's colour byte: DEVSET_COLOR (own media), or TRKCOL (RGB_VERIFY_TRK=1)
CC, BUF5, REFRESH_PTR = 0x080fff00, 0x09420000, 0x080fc01c
BUF7 = 0x09540000
if C2STATE:
    BUF5, BUF7 = _LLc.TEST_BLOCK + _LLc.C2_R5, _LLc.TEST_BLOCK + _LLc.C2_R7
CTX_PTR, REQ = 0x09826be4, 0x0c0ce408
FLAGS_PTR = 0x0ba3c050 + 0x2ee10
CTX, BLOCK, REQOBJ, FLAGBUF, WORK = 0x0d000000, 0x0d100000, 0x0d200000, 0x0d300000, 0x0d400000
STACK = 0x0d500000
STOCK_R11 = 0xffe7ffff                  # the fmask the finish leaves (detail r11, PERFORM r13)
STOCK_R13 = STOCK_R11
DECK = 0x0a8be60c                       # the deck's track key (word 0 = 0x000103pp, pp = the source player; word 1 = the id)
OWN, LINK = 0x00010300, 0x00010301      # key word 0: own media (player 0), player 1's USB
MYOWNER = 0x094ff048                    # +0 MYLIST's rekordbox id, +4 its key word 0 (build_link.py)


def setsrc(cpu, src):
    """key word 0 of the deck's track, of the waveform request built for it, and (as build_link.py writes it when it
    starts that track's fetch) of MYLIST's owner"""
    cpu.poke32(DECK, src); cpu.poke32(REQ, src); cpu.poke32(MYOWNER + 4, src)


def model_column(words, s, n, flag):
    """MK2 RGB branch for one screen column -> ROWS u16 (row 0 = centre row / bottom row)."""
    end = min(s + n, len(words))
    h = lambda i: ((words[i] >> 2) & 31) * 3 >> 1
    best, bi = h(s), s
    for i in range(s + 1, end):
        if h(i) > best:
            best, bi = h(i), i
    best = max(best, 1)
    v = words[bi]
    col = (v & 0xe000) | ((v >> 2) & 0x0700) | ((v >> 5) & 0x1c)
    rows = []
    for r in range(ROWS):
        if r < best:
            rows.append(col)
        elif flag & 8:
            rows.append(0xb300)
        elif flag & 16:
            rows.append(0x3186)
        else:
            k = ROWS - r
            rows.append(((k >> 3) << 11) | ((k >> 2) << 5) | (k >> 3))
    return rows


class Setup:
    def __init__(self):
        self.mode = 3
        self.ctx = CTX
        self.count_list = 1
        self.tag = b'PWV5'
        self.hdr = 0x18
        self.size_delta = 0
        self.ptr = BLOCK
        self.req_count_delta = 0
        self.req_obj = REQOBJ
        self.req_key = 0x0ba281f0
        self.words = []
        self.listtag = b'PWV5'
        self.tag_in_block = b'PWV5'
        self.stale_other = False
        self.req_id = 9                 # WF_REQ+4: the request's rekordbox id (MYLIST is read only for its owner, findtag)
        self.req_src = OWN              # WF_REQ+0: the request's key word 0 (own media: the stock list may answer)


def make_cpu(st):
    cpu = CPU(bytearray(img))
    populate(cpu, st)
    return cpu


def populate(cpu, st):
    """(re)write the stock state: mode byte, tag list + tag block, waveform request"""
    cpu.wb(MODE, st.mode)
    cpu.poke32(CTX_PTR, st.ctx)
    data = b''.join(w.to_bytes(2, 'big') for w in st.words)
    size = 0x18 + len(data) + st.size_delta
    # ext list: u32 count, then 16-byte entries {fileoff, tag, size, ptr}; the PWV5 entry first, PWV4 second
    lst = st.ctx + 0x13b8
    if 0 < st.ctx < 0x10000000:
        cpu.poke32(lst, st.count_list)
        cpu.poke32(lst + 4, 0); cpu.poke32(lst + 8, int.from_bytes(st.listtag, 'little'))
        cpu.poke32(lst + 12, size); cpu.poke32(lst + 16, st.ptr)
        cpu.poke32(lst + 20, 0); cpu.poke32(lst + 24, int.from_bytes(b'PWV4', 'little'))
        cpu.poke32(lst + 28, 0x1c38); cpu.poke32(lst + 32, 0x0d180000)
    blk = bytearray(0x18) + bytearray(data)
    blk[0:4] = st.tag_in_block
    blk[4:8] = st.hdr.to_bytes(4, 'big')
    blk[8:12] = size.to_bytes(4, 'big')
    blk[12:16] = (2).to_bytes(4, 'big')
    blk[16:20] = len(st.words).to_bytes(4, 'big')
    for i, b in enumerate(blk):
        cpu.wb(BLOCK + i, b)
    # waveform request: +8 changes with every load, +0xc -> PWV3 object, obj[0] = PWV3 column count
    cpu.poke32(REQ, st.req_src); cpu.poke32(DECK, st.req_src)
    cpu.poke32(REQ + 4, st.req_id)
    cpu.poke32(REQ + 8, st.req_key)
    cpu.poke32(REQ + 0xc, st.req_obj)
    if st.req_obj:
        cpu.poke32(st.req_obj, len(st.words) + st.req_count_delta)


def call(cpu, s, n, col, flag, shade=3, height=7, idx=None):
    """one call of the cave for screen column `col`, window [s, s+n)"""
    idx = s if idx is None else idx
    # flags buffer (8 bytes / entry; the cave reads the first u16)
    cpu.poke32(FLAGS_PTR, FLAGBUF)
    cpu.write(FLAGBUF + idx * 8, 2, flag)
    if VIEW == 'detail':
        # registers / stack as in FUN_08dc39b6 at 0x08dc3b82 (after `shll r8` of the delay slot)
        cpu.r[8] = idx * 8
        cpu.r[9] = col                                # local_34 (the cave does shll r9)
        cpu.r[1] = WORK                               # @(12,r15) = work buffer base
        cpu.r[11] = SAVED
    else:
        # FUN_08dc2754 at 0x08dc2926 (after the delay-slot `shll r9`)
        cpu.r[7] = idx * 4                            # local_2c after `shll2 r7` (the cave does the next shll)
        cpu.r[9] = col * 2                            # local_34 after the delay-slot `shll r9`
        cpu.r[14] = WORK                              # work buffer base (literal 0x0c09408c in the stock code)
        cpu.r[13] = SAVED
    cpu.r[2] = shade
    cpu.r[10] = height
    cpu.r[15] = STACK
    cpu.poke32(STACK + 16, n)
    cpu.poke32(STACK + 36, s)
    cpu.pc = CAVE
    steps = 0
    while cpu.pc not in (BLUE, EXIT):
        cpu.step(); steps += 1
        assert steps < 400000, "runaway"
    rows = [cpu.read(WORK + col * 2 + BASE - k * ROW, 2) for k in range(ROWS)]
    if VIEW == 'detail':      # the caller's r11 is in @(8,r15) for the stock epilogue, at BLUE and at EXIT
        check_new(cpu.peek32(STACK + 8) == SAVED, f"detail: the caller's r11 saved to @(8,r15) (stop {cpu.pc:#x}, "
                                                  f"got {cpu.peek32(STACK + 8):#x})")
    return cpu, rows


def run(st, s, n, col, flag, shade=3, height=7, idx=None):
    cpu = make_cpu(st)
    return call(cpu, s, n, col, flag, shade, height, idx)


fails = 0
total = 0
nfails = ntotal = 0


def check(cond, msg):
    global fails, total
    total += 1
    if not cond:
        fails += 1
        print("  FAIL", msg)


def check_new(cond, msg):
    """a check of the shared body's own layout: counted apart from the renderer checks"""
    global nfails, ntotal
    ntotal += 1
    if not cond:
        nfails += 1
        print("  FAIL (T4-4)", msg)


def model_exit(words, s, n, col, flag, shade, idx):
    """the registers a row loop leaves at EXIT (the old per-row body's, which the run-based body keeps): {reg: value}"""
    end = min(s + n, len(words))
    h = lambda i: ((words[i] >> 2) & 31) * 3 >> 1
    best, bi = h(s), s
    for i in range(s + 1, end):
        if h(i) > best:
            best, bi = h(i), i
    best = max(best, 1)
    v = words[bi]
    colour = (v & 0xe000) | ((v >> 2) & 0x0700) | ((v >> 5) & 0x1c)
    ramp = best < ROWS and not flag & 24
    return {0: EXIT, 2: PAL + 2 * shade, 3: -ROW & 0xffffffff, 4: 0 if ramp else v, 5: colour, 6: FLAGBUF,
            7: (flag - 0x10000 if flag & 0x8000 else flag) & 0xffffffff,
            8: idx * 8, 10: best, 11: VCFG, 12: (WORK + col * 2 + BASE - ROWS * ROW) & 0xffffffff, 13: 0, 14: ROWS,
            15: STACK}


def exit_ok(cpu, want):
    return all((cpu.r[k] & 0xffffffff) == v for k, v in want.items())


rnd = random.Random(1)
# ---------------------------------------------------------------- RGB path: all zoom windows
words = [rnd.randrange(0x10000) for _ in range(400)]
words[10] = 0x0380; words[11] = 0xe000 | (31 << 2)      # empty column, then max-height red
for n in (1, 2, 4, 8, 16):
    ok = 0
    for s in (0, 1, 7, 150, 16 * 3, 399 - n, 398, 399):
        for flag in (0, 8, 16):
            st = Setup(); st.words = words
            cpu, rows = run(st, s, n, col=5 + (s % 40), flag=flag, idx=s)
            exp = model_column(words, s, n, flag)
            ok += 1
            check(cpu.pc == EXIT, f"n={n} s={s} flag={flag}: should end at the post-loop exit, pc={cpu.pc:#x}")
            if VIEW == 'perform':
                check(cpu.peek32(STACK + 8) == ORIG_R13, f"n={n} s={s}: r13 saved to @(8,r15) for the stock epilogue")
            check(rows == exp, f"n={n} s={s} flag={flag}: rows differ from MK2 model")
            want = model_exit(words, s, n, 5 + (s % 40), flag, 3, s)
            check(exit_ok(cpu, want), f"n={n} s={s} flag={flag}: exit registers = a row loop's "
                                      f"{[(k, hex(cpu.r[k] & 0xffffffff), hex(v)) for k, v in want.items() if (cpu.r[k] & 0xffffffff) != v]}")
    print(f"  zoom window n={n:2d}: {ok} column cases")

# random columns over data variants (the run-based body's edges: bar = rows, bar = 1, ties, junk bits, flag kinds)
FLAGS_ANY = (0, 8, 16, 24, 0xffe7, 0x0400, 0x0018, 0x00ff)
VARIANTS = {'random': lambda i: rnd.randrange(0x10000),
            'all 31': lambda i: (rnd.randrange(0x10000) & ~0x7c) | (31 << 2),
            'all 0': lambda i: rnd.randrange(0x10000) & ~0x7c,
            'all 1': lambda i: (rnd.randrange(0x10000) & ~0x7c) | (1 << 2),
            'ties': lambda i: (rnd.randrange(0x10000) & ~0x7c) | (rnd.choice((7, 19, 30)) << 2),
            'junk low bits': lambda i: rnd.randrange(0x10000) | 3}
bad = []
nrand = 0
for vname, gen in VARIANTS.items():
    ws = [gen(i) for i in range(300)]
    st = Setup(); st.words = ws
    cpu = make_cpu(st)
    for i in range(250):
        n = rnd.choice((1, 2, 3, 4, 5, 8, 16))
        s = rnd.choice((rnd.randrange(300), 299, 300 - n, 298, 0, 1))
        flag = rnd.choice(FLAGS_ANY)
        col = rnd.randrange(0, 60)
        shade = rnd.randrange(8)
        for k in range(ROWS):
            cpu.write(WORK + col * 2 + BASE - k * ROW, 2, 0x5a5a)
        cpu2, rows = call(cpu, s, n, col, flag, shade=shade, idx=s)
        nrand += 1
        want = model_exit(ws, s, n, col, flag, shade, s)
        if cpu2.pc != EXIT or rows != model_column(ws, s, n, flag) or not exit_ok(cpu2, want):
            bad.append((vname, s, n, flag, col, hex(cpu2.pc)))
check(not bad, f"random columns: {nrand} over {len(VARIANTS)} data variants: rows + exit registers = the model; {bad[:3]}")
print(f"  random columns: {nrand} ({', '.join(VARIANTS)}), flags {[hex(f) for f in FLAGS_ANY]}")

# ---------------------------------------------------------------- fallback paths (stock palette loop)
def blue_rows(cpu, height, shade, flag):
    """the blue column blue_fast must draw (verify_blue.py proves it = the stock loop's): bar = palette[shade], then
    the flag-8 / flag-16 row colour or GRAD14[k >> 2], k = rows - row"""
    palc = cpu.read(PAL + 2 * shade, 2)
    return [palc if r < height else 0xb300 if flag & 8 else 0x3186 if flag & 16 else cpu.read(G14 + 2 * ((ROWS - r) >> 2), 2)
            for r in range(ROWS)]


def expect_fallback(name, st, s=3, n=4, col=7, shade=5, flag=0, height=7):
    idx_ = s
    cpu = make_cpu(st)
    for i in range(8):                       # a palette with 8 distinct colours (the RAM copy is not set up here)
        cpu.write(PAL + 2 * i, 2, 0x1041 * (i + 1))
    cpu, rows = call(cpu, s, n, col, flag, shade=shade, height=height)
    check(cpu.pc == BLUE, f"{name}: should fall back to the blue column {BLUE:#x}, pc={cpu.pc:#x}")
    # the blue column's register contract (build_rgb.py blue_fast; the finishes took the same inputs)
    check(cpu.r[2] == PAL + shade * 2, f"{name}: r2 = &palette[shade], got {cpu.r[2]:#x}")
    check(cpu.r[9] == WORK + col * 2, f"{name}: r9 = column * 2 + work base, got {cpu.r[9]:#x}")
    check(cpu.r[10] == height and cpu.r[8] == idx_ * 8, f"{name}: r10 = the height, r8 = idx*8 (got {cpu.r[10]}, {cpu.r[8]:#x})")
    check((cpu.r[11] & 0xffffffff) == VCFG, f"{name}: r11 = this view's config {VCFG:#x}, got {cpu.r[11]:#x}")
    if VIEW == 'perform':
        check(cpu.peek32(STACK + 8) == ORIG_R13, f"{name}: r13 saved")
    untouched = all(cpu.read(WORK + col * 2 + BASE - k * ROW, 2) == 0 for k in range(ROWS))
    check(untouched, f"{name}: work buffer must be untouched")
    # then the blue column itself, to EXIT
    n_ = 0
    while cpu.pc != EXIT:
        cpu.step(); n_ += 1
        assert n_ < 20000, "runaway (blue column)"
    rows = [cpu.read(WORK + col * 2 + BASE - k * ROW, 2) for k in range(ROWS)]
    check(rows == blue_rows(cpu, height, shade, flag) and cpu.r[15] == STACK and cpu.r[8] == idx_ * 8 and
          cpu.r[10] == height and cpu.peek32(STACK + 8) == SAVED,
          f"{name}: the blue column drawn at {BLUE:#x} (bar palette[shade], flag rows, GRAD14), EXIT with r8 / r10 / r15 kept")
    print(f"  fallback ok: {name}")


good = Setup(); good.words = words
for mode in (0, 1, 2, 255):
    st = Setup(); st.words = words; st.mode = mode; expect_fallback(f"mode byte = {mode} (BLUE)", st)
for flag, height in ((8, 9), (16, 30), (24, 1), (0, ROWS), (0, 1), (8, ROWS - 1)):
    st = Setup(); st.words = words; st.mode = 1
    expect_fallback(f"BLUE, flag {flag}, height {height}", st, flag=flag, height=height)
# 3Band (device byte 4) dispatches to band3, which reads PWV7; this harness has no PWV7 but DOES have valid PWV5, so
# band3 falls back to the RGB path (fs1) and renders RGB -- the required "3Band -> RGB -> blue" chain (real 3-band
# render with PWV7 is checked in verify_band3.py; the final blue fallback is checked there with no RGB data either).
st = Setup(); st.words = words; st.mode = 4
cpu, rows = run(st, 7, 4, col=5, flag=0, idx=7)
check(cpu.pc == EXIT and rows == model_column(words, 7, 4, 0), "mode byte 4 (3Band): no PWV7 -> RGB fallback render")
st = Setup(); st.words = words; st.ctx = 0; expect_fallback("no USB context", st)
st = Setup(); st.words = words; st.ctx = 0x20000000; expect_fallback("context outside RAM", st)
st = Setup(); st.words = words; st.count_list = 0; expect_fallback("empty tag list", st)
st = Setup(); st.words = words; st.count_list = 33; expect_fallback("tag count > 32", st)
st = Setup(); st.words = words; st.listtag = b'PWV3'; expect_fallback("PWV5 tag not in list", st)
st = Setup(); st.words = words; st.tag_in_block = b'PWV4'; expect_fallback("block does not start with PWV5", st)
st = Setup(); st.words = words; st.hdr = 0x1c; expect_fallback("bad header length", st)
st = Setup(); st.words = words; st.ptr = 0; expect_fallback("data pointer null", st)
st = Setup(); st.words = words; st.ptr = 0x20000000; expect_fallback("data pointer outside RAM", st)
st = Setup(); st.words = words; st.size_delta = 0x00200000; expect_fallback("size field absurd", st)
st = Setup(); st.words = []; expect_fallback("size < header", st)
# the PWV5 count may be the PWV3 count give or take NEAR = 2: rekordbox writes PWV5 = PWV3 + 1 for
# ~1 % of real tracks (31 of 3027 analysis sets), and the MK2 draws its RGB detail with no count cross-check.
# Further off: blue at once, no timer
for d in (1, -1, 2, -2):
    st = Setup(); st.words = words; st.req_count_delta = d
    cpu, rows = run(st, 7, 4, col=5, flag=0, idx=7)
    check(cpu.pc == EXIT and rows == model_column(words, 7, 4, 0),
          f"PWV5 count = the PWV3 count {-d:+d} (within NEAR): its colour, as the MK2")
st = Setup(); st.words = words; st.req_count_delta = 3; expect_fallback("PWV5 count differs from the PWV3 count by -3 (past NEAR): blue at once, no timer", st)
st = Setup(); st.words = words; st.req_count_delta = -3; expect_fallback("PWV5 count differs from the PWV3 count by +3 (past NEAR): blue at once, no timer", st)
st = Setup(); st.words = words; st.req_count_delta = 2      # PWV5 two entries short of the PWV3 columns: the last ones blue
expect_fallback("PWV5 two entries short (within NEAR): a column past its end is the stock blue", st, s=len(words))
st = Setup(); st.words = words; st.req_obj = 0; expect_fallback("no waveform request object", st)
st = Setup(); st.words = words; st.req_obj = 0x20000000; expect_fallback("request object outside RAM", st)
st = Setup(); st.words = words; expect_fallback("window start past the end", st, s=len(words) + 5)
st = Setup(); st.words = words; expect_fallback("window start == count", st, s=len(words))

# ---------------------------------------------------------------- request cache (the MK2's request-owned colour data)
def col_rows(cpu, s=3, n=4, col=7, flag=0):
    cpu2, rows = call(cpu, s, n, col, flag)
    return cpu2.pc, rows


def is_colour(cpu, ws, s=3, n=4, col=7, flag=0):
    pc, rows = col_rows(cpu, s, n, col, flag)
    return pc == EXIT and rows == model_column(ws, s, n, flag)


def is_blue(cpu, s=3, n=4, col=7, flag=0):
    pc, rows = col_rows(cpu, s, n, col, flag)
    return pc == BLUE


# (1) the private copy is exact, and the state block says so
st = Setup(); st.words = words
cpu = make_cpu(st)
check(is_colour(cpu, words), "cache: first call of a request draws colour")
blk = bytes(cpu.rb(BLOCK + i) for i in range(0x18 + 2 * len(words)))
cp = bytes(cpu.rb(BUF5 + i) for i in range(len(blk)))
check(cp == blk, "cache: BUF5 is a byte-exact copy of the PWV5 tag")
check(cpu.peek32(CC) == st.req_key and cpu.peek32(CC + 4) == REQOBJ and cpu.peek32(CC + 8) == len(words), "cache: key stored")
check(cpu.peek32(CC + 12) == 1 and cpu.peek32(CC + 20) == len(blk), "cache: state = colour, size stored")
check(cpu.peek32(REFRESH_PTR) >= 0x080fc020, "cache: refresh routine address published in the cave header")

# (2) the cached request survives the stock code clearing / rebuilding the tag list (else the detail flashes blue on every load)
for what, mutate in (
        ("tag count cleared (stock memset)", lambda c: c.poke32(CTX + 0x13b8, 0)),
        ("tag entry cleared", lambda c: [c.poke32(CTX + 0x13b8 + 4 + 4 * k, 0) for k in range(4)]),
        ("tag pointer freed (zero)", lambda c: c.poke32(CTX + 0x13b8 + 16, 0)),
        ("tag block overwritten", lambda c: [c.wb(BLOCK + k, 0xee) for k in range(64)]),
        ("USB context pointer null", lambda c: c.poke32(CTX_PTR, 0)),
        ("list rebuilt for the NEXT track (other count) while the old request is still drawn",
         lambda c: (populate(c, other := Setup()) if False else None))):
    st = Setup(); st.words = words
    cpu = make_cpu(st)
    check(is_colour(cpu, words, s=3), "cache: warm-up call")
    if what.startswith("list rebuilt"):
        nxt = Setup(); nxt.words = [rnd.randrange(0x10000) for _ in range(321)]
        nxt.req_obj = 0; nxt.req_key = 0                      # leave the waveform request alone
        cpu.poke32(CTX + 0x13b8, 1); cpu.poke32(CTX + 0x13b8 + 12, 0x18 + 2 * 321); cpu.poke32(CTX + 0x13b8 + 16, BLOCK + 0x8000)
        nb = bytearray(0x18) + b''.join(w.to_bytes(2, 'big') for w in nxt.words)
        nb[0:4] = b'PWV5'; nb[4:8] = (0x18).to_bytes(4, 'big'); nb[8:12] = (0x18 + 642).to_bytes(4, 'big'); nb[16:20] = (321).to_bytes(4, 'big')
        for i, b in enumerate(nb):
            cpu.wb(BLOCK + 0x8000 + i, b)
    else:
        mutate(cpu)
    ok = all(is_colour(cpu, words, s=ss, n=nn, col=cc, flag=ff) for ss, nn, cc, ff in ((3, 4, 7, 0), (0, 1, 9, 8), (150, 16, 12, 16), (398, 2, 3, 0)))
    check(ok, f"cache: request stays colour while: {what}")

# (3) a NEW request (key changes) re-reads the list
new_words = [rnd.randrange(0x10000) for _ in range(333)]
for what, field in (("request+8 changes", 'req_key'), ("PWV3 object moves", 'req_obj'), ("column count changes", None)):
    st = Setup(); st.words = words
    cpu = make_cpu(st)
    check(is_colour(cpu, words), f"cache({what}): warm-up")
    st2 = Setup(); st2.words = new_words if field is None else words
    if field == 'req_key': st2.req_key = 0x0ba27b30
    if field == 'req_obj': st2.req_obj = 0x0d280000
    populate(cpu, st2)
    check(is_colour(cpu, st2.words, s=3), f"cache: new request ({what}) draws the NEW track's colour data")
    check(cpu.peek32(CC + 20) == 0x18 + 2 * len(st2.words), f"cache: size follows the new request ({what})")

# (4) a new request without usable colour data is blue at once; the answer is final for that request
st = Setup(); st.words = words
cpu = make_cpu(st)
check(is_colour(cpu, words), "cache(no colour): warm-up with the old track")
st2 = Setup(); st2.words = new_words; st2.req_key = 0x0ba27b30; st2.count_list = 0           # new track, no PWV5 in the list
populate(cpu, st2)
check(is_blue(cpu), "cache: new request without a tag: stock blue immediately")
check(cpu.peek32(CC + 12) == 0, "cache: state = none for that request")
st2.count_list = 1; populate(cpu, st2)                                                    # data shows up late, same request
check(is_blue(cpu), "cache: a late tag does not flip the same request (decided once)")
st3 = Setup(); st3.words = new_words; st3.req_key = 0x0ba28888; populate(cpu, st3)         # the next request
check(is_colour(cpu, new_words), "cache: the next request picks the data up")

# (5) BLUE / RGB toggled while a request is cached: the cache is neither lost nor used in BLUE mode
st = Setup(); st.words = words
cpu = make_cpu(st)
check(is_colour(cpu, words), "toggle: warm-up")
cpu.wb(MODE, 1); check(is_blue(cpu), "toggle: BLUE mode draws the stock waveform")
cpu.wb(MODE, 3); check(is_colour(cpu, words), "toggle: back to RGB draws colour from the cache")
cpu.poke32(CTX + 0x13b8, 0); cpu.wb(MODE, 1); is_blue(cpu); cpu.wb(MODE, 3)
check(is_colour(cpu, words), "toggle: RGB again after the list was cleared meanwhile")

# (6) long tracks: the BE column count of the tag has to be byte-swapped as a full 32-bit value (> 65535 columns)
for cnt in (65535, 65536, 70000, 90000):
    big = [rnd.randrange(0x10000) for _ in range(cnt)]
    st = Setup(); st.words = big
    cpu = make_cpu(st)
    ok = is_colour(cpu, big, s=cnt - 9, n=4, col=5)
    check(ok, f"long track ({cnt} columns): colour")
    check(cpu.peek32(CC + 12) == 1, f"long track ({cnt} columns): cached")

# (7) LINK: a request decided WITHOUT colour is decided again once MYGEN (bumped by build_link.py on every publish) has
#     moved on -- a cached LINK reload makes its request visible before that track's tags have arrived in MYLIST
MYLIST, MYGEN = 0x094ff000, 0x094ff044


def put_mylist(cpu, words, owner=None):
    """MYLIST with this track's PWV5; owner = the rekordbox id it was fetched for (default: the request's, WF_REQ+4)"""
    cpu.poke32(MYLIST, 1); cpu.poke32(MYLIST + 4, 0); cpu.poke32(MYLIST + 8, int.from_bytes(b'PWV5', 'little'))
    cpu.poke32(MYLIST + 12, 0x18 + 2 * len(words)); cpu.poke32(MYLIST + 16, BLOCK)
    cpu.poke32(MYOWNER, cpu.peek32(REQ + 4) if owner is None else owner)
    cpu.poke32(MYOWNER + 4, cpu.peek32(REQ))


st = Setup(); st.words = words; st.count_list = 0              # over LINK the stock list holds nothing for this track
cpu = make_cpu(st); cpu.poke32(MYGEN, 5)
check(is_blue(cpu), "gen: no tags yet: stock blue")
put_mylist(cpu, words)
check(is_blue(cpu), "gen: tags arrive but MYGEN unchanged: the decision stands")
cpu.poke32(MYGEN, 6)
check(is_colour(cpu, words), "gen: MYGEN moved on: the same request takes this track's tags from MYLIST")
cpu.poke32(MYLIST, 0); cpu.poke32(MYGEN, 7)
check(is_colour(cpu, words), "gen: colour cached: kept when MYGEN moves again and the list empties")
st = Setup(); st.words = words; st.count_list = 0; st.req_count_delta = 3
cpu = make_cpu(st); cpu.poke32(MYGEN, 5); is_blue(cpu)
put_mylist(cpu, words); cpu.poke32(MYGEN, 6)
check(is_blue(cpu), "gen: MYGEN moved on but MYLIST's PWV5 is 3 entries off the request's count (past NEAR): stays blue")

# (8) one refresh routine for PWV5 and PWV7, a descriptor per tag {state block, tag,
#     private buffer, room} in the detail cave's pool; the copy is clamped to the room and the cached size is what was
#     copied (the draws stop there: the stock blue past it); a size >= 1 MB is still rejected ("size field absurd" above)
ROOM5 = 0x094fe000 - BUF5                # up to the LINK stage's locals (then MYLIST, the MY SETTINGS state, Beat Jump slots)
if C2STATE:
    ROOM5 = _LLc.ROOM5_C2                # C2: R5's room in the block (60:00 of PWV5), up to R7
pat5 = struct.pack('<III', CC, int.from_bytes(b'PWV5', 'little'), BUF5)
D5 = [a for a in range(0x080fc020, 0x080fc300, 4) if img[a - B:a - B + 12] == pat5]
check(len(D5) == 1 and struct.unpack_from('<I', img, D5[0] + 12 - B)[0] == ROOM5,
      f"clamp: one PWV5 descriptor {[hex(a) for a in D5]} with room {ROOM5:#x} (BUF5 .. 0x094fe000)")
if len(D5) == 1:
    room = 0x18 + 2 * 250                                     # a 400-column tag, room for 250 columns (poked into the RAM image)
    st = Setup(); st.words = words
    cpu = make_cpu(st)
    cpu.poke32(D5[0] + 12, room)
    for k in range(0, 64, 4):
        cpu.poke32(BUF5 + room + k, 0xa5a5a5a5)
    check(is_colour(cpu, words, s=3), "clamp: a column inside the room draws colour")
    check(cpu.peek32(CC + 12) == 1 and cpu.peek32(CC + 20) == room, f"clamp: cached size = the room ({cpu.peek32(CC + 20):#x})")
    check(all(cpu.peek32(BUF5 + room + k) == 0xa5a5a5a5 for k in range(0, 64, 4)), "clamp: nothing written past the room")
    tagb = bytes(cpu.rb(BLOCK + i) for i in range(room))
    check(bytes(cpu.rb(BUF5 + i) for i in range(room)) == tagb, "clamp: the copy = the tag's first room bytes")
    check(is_colour(cpu, words, s=246, n=4, col=11), "clamp: the last window inside the room (columns 246..249) draws colour")
    check(is_blue(cpu, s=250, n=4, col=12), "clamp: a window past the room: the stock blue")
# full-size PWV5 with the real room: a 0xd0000 B tag (~46 min) is copied whole, a 0xe8000 B one
# stops at the room (0xde000, ~50 min); neither reaches BUF2EX (0x095a0000, outside this
# room), the LINK locals SCR (0x094fe000), MYLIST (0x094ff000) or the Beat Jump slots (memcpy as a Python copy)
def pycopy(c):
    d, s, n = c.r[4], c.r[5], c.r[6]
    for i in range(n):
        c.wb(d + i, c.rb(s + i))
    c.r[0] = d
SIZES = (0xd0000, 0xe8000)
if C2STATE:     # 60:00 exactly (539,999 columns + 1 = the stock stop's count) copied whole; 0x110000 clamped at R5's room
    SIZES = (0x18 + 2 * _LLc.COLS_60, 0x110000)
for size in SIZES:
    n = (size - 0x18) // 2
    big = [(i * 37 + 11) & 0xffff for i in range(n)]
    st = Setup(); st.words = big
    cpu = make_cpu(st)
    cpu.stubs[0x08e1d2e0] = pycopy
    sent = [a + k for a in (0x094fe000, 0x094ff000, 0x09500000, 0x095a0000) + ((0x09420000, BUF7) if C2STATE else ())
            for k in range(0, 64, 4)]       # (C2: also the C1 room 0x09420000 and R7 right past R5's room)
    for a in sent:
        cpu.poke32(a, 0xa5a5a5a5)
    ok = is_colour(cpu, big, s=3)
    want = min(0x18 + 2 * n, ROOM5)
    check(ok and cpu.peek32(CC + 20) == want, f"full size {size:#x}: colour, cached size {cpu.peek32(CC + 20):#x} want {want:#x}")
    check(all(cpu.peek32(a) == 0xa5a5a5a5 for a in sent), f"full size {size:#x}: SCR / MYLIST / Beat Jump slots / BUF2EX untouched")
    if C2STATE and 0x18 + 2 * n <= ROOM5:
        check(is_colour(cpu, big, s=n - 4, n=4, col=13), f"(T6-9 C2) full size {size:#x}: the last columns ({n - 4}..{n - 1}) draw colour")

# the refresh's own rejections, not only the draw's bounds (two checks the fallback cases above cannot tell apart)
st = Setup(); st.words = []
cpu = make_cpu(st); is_blue(cpu)
check(cpu.peek32(CC + 12) == 0, "refresh: a tag shorter than 26 B is rejected (state stays 0)")
st = Setup(); st.words = words; st.ptr = 0x0ff00010              # a valid PWV5 block above the RAM bound 0x0ff00000
cpu = make_cpu(st)
for i in range(0x18 + 2 * len(words)):
    cpu.wb(st.ptr + i, cpu.rb(BLOCK + i))
check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, "refresh: a tag pointer at/above 0x0ff00000 is rejected, even with a valid tag there")

# (9) a LINK track never borrows the stock list's PWV5 (the .EXT parse of this player's own media,
#     which still holds the last USB track's tags).  findtag reads the stock list only when the deck key's low byte (the
#     player the track comes from) is 0; a LINK track's PWV5 is MYLIST's alone.  A stale PWV5 with this request's column
#     count would pass the count check and its colours would be drawn for the LINK track (and cached for that request,
#     so the track's own tags arriving later would never replace them).
MY5 = 0x0d1c0000                                         # this LINK track's PWV5 where the LINK stage copied it


def mylist_clear(cpu, gen, owner=None):
    """the LINK stage at a load: MYLIST count 0, four zero entries, its owner = the id it fetches for (default: the request's)"""
    for k in range(17):
        cpu.poke32(MYLIST + 4 * k, 0)
    cpu.poke32(MYGEN, gen)
    cpu.poke32(MYOWNER, cpu.peek32(REQ + 4) if owner is None else owner)
    cpu.poke32(MYOWNER + 4, cpu.peek32(REQ))


def publish(cpu, gen, ws=None, owner=None):
    """MYLIST as build_link.py publishes it: {4, PWV7, PWV6, PWV5, PWV4}; a tag that did not come back = a zero entry"""
    mylist_clear(cpu, gen - 1, owner)
    if ws is not None:
        blk = bytearray(0x18) + b''.join(w.to_bytes(2, 'big') for w in ws)
        blk[0:4] = b'PWV5'; blk[4:8] = (0x18).to_bytes(4, 'big'); blk[8:12] = len(blk).to_bytes(4, 'big')
        blk[12:16] = (2).to_bytes(4, 'big'); blk[16:20] = len(ws).to_bytes(4, 'big')
        for i, b in enumerate(blk):
            cpu.wb(MY5 + i, b)
        cpu.poke32(MYLIST + 40, int.from_bytes(b'PWV5', 'little')); cpu.poke32(MYLIST + 44, len(blk)); cpu.poke32(MYLIST + 48, MY5)
    cpu.poke32(MYLIST, 4)
    cpu.poke32(MYGEN, gen)


old_words = [rnd.randrange(0x10000) for _ in range(len(words))]     # the last USB track's PWV5: this request's column count
# (a) a LINK source without colour after a USB track: pending, then the all-zero list -> the stock blue, never the previous track's PWV5
st = Setup(); st.words = old_words
cpu = make_cpu(st); setsrc(cpu, LINK); cpu.poke32(DECK + 4, 9)
mylist_clear(cpu, 5)
check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, "T3-8 LINK, MYLIST not published: blue (pending), never the old USB track's PWV5")
publish(cpu, 6)
check(is_blue(cpu) and cpu.peek32(CC + 12) == 0 and cpu.peek32(CC + 16) == 6,
      "T3-8 LINK, all-zero list published: the stock blue, decided under the new MYGEN")
check(is_blue(cpu, s=150, n=16, col=12), "T3-8 LINK, all-zero list: stays blue")
# (b) LINK, pending, then this track's PWV5 arrives: its own colour from MYLIST (the previous track's PWV5 is never cached)
st = Setup(); st.words = old_words
cpu = make_cpu(st); setsrc(cpu, LINK); cpu.poke32(DECK + 4, 9)
mylist_clear(cpu, 5)
check(is_blue(cpu), "T3-8 LINK pending: blue (the old PWV5 of the same count is not taken)")
publish(cpu, 6, words)
check(is_colour(cpu, words) and is_colour(cpu, words, s=150, n=16, col=12, flag=16),
      "T3-8 LINK: this track's PWV5 published -> its own colour (MYLIST)")
check(bytes(cpu.rb(BUF5 + i) for i in range(0x18 + 2 * len(words))) == bytes(cpu.rb(MY5 + i) for i in range(0x18 + 2 * len(words))),
      "T3-8 LINK: the private copy is MYLIST's PWV5")
# (c) LINK, MYLIST published with another tag only (no PWV5): absent, the stock blue -- the stock list is not asked
st = Setup(); st.words = old_words
cpu = make_cpu(st); setsrc(cpu, LINK)
publish(cpu, 1); cpu.poke32(MYLIST + 8, int.from_bytes(b'PWV7', 'little'))
check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, "T3-8 LINK list without PWV5 + an old stock PWV5 of this count: the stock blue")
# (d) own media unchanged: MYLIST empty, or published all zero (the own dbserver answered nothing) -> the stock list's PWV5
for pub in (False, True):
    st = Setup(); st.words = words
    cpu = make_cpu(st); setsrc(cpu, OWN); cpu.poke32(DECK + 4, 9)
    if pub:
        publish(cpu, 1)
    check(is_colour(cpu, words), f"T3-8 own USB ({'all-zero MYLIST' if pub else 'MYLIST empty'}): the stock list's PWV5 (unchanged)")
print("  T3-8: LINK tracks take MYLIST's PWV5 only, own USB keeps the stock list")

# (10) colour fallback: the tag checks are the XDJ-1000MK2's own (FUN_092cbcc8: fourcc, header length < tag
#      length, count != 0, count x entry bytes <= tag length - header length), shared by every renderer (tagok in the far
#      cave's helper block), + the entry bytes the draw reads (2) and the header inside the bytes present.  An unusable tag
#      is the final answer for the request: the stock blue at once (the MK2 fetches the blue detail), state 0.
def tagfield(st, cpu, off, val):
    """overwrite one BE word of the PWV5 block in the CPU's RAM (after populate)"""
    for i, b in enumerate(val.to_bytes(4, 'big')):
        cpu.wb(BLOCK + off + i, b)


ntag = 0x18 + 2 * len(words)
for what, off, val in (("entry bytes 3 (not the PWV5 2 the draw reads)", 12, 3),
                       ("entry bytes 0x10002 (the MK2 reads the u16 at +0xe: 2 -> fine)", 12, 0x10002),
                       ("tag length = header length", 8, 0x18),
                       ("tag length < header length", 8, 0x10),
                       ("tag length one entry short (entry fit fails)", 8, ntag - 2),
                       ("tag length one byte short (entry fit fails)", 8, ntag - 1),
                       ("tag length 16 MB", 8, 0x01000000),
                       ("tag length larger than the bytes present (a capped copy: fits)", 8, ntag + 0x200),
                       ("header length 0x14 (the draws need 0x18)", 4, 0x14)):
    st = Setup(); st.words = words
    cpu = make_cpu(st)
    tagfield(st, cpu, off, val)
    good_ = what.endswith('fine)') or what.endswith('fits)')
    if good_:
        check(is_colour(cpu, words) and cpu.peek32(CC + 12) == 1, f"MK2 checks: {what}: colour")
    else:
        check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, f"MK2 checks: {what}: the stock blue, decided (state 0)")
st = Setup(); st.words = words; st.size_delta = -(0x18 + 2 * len(words) - 19)    # the list says 19 bytes
cpu = make_cpu(st)
check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, "MK2 checks: under 20 bytes present: the stock blue")
# a capped copy (MYLIST holds the first bytes of a longer tag): the tag's own header passes the MK2 checks, the draws stop at
# the bytes present (blue past them) -- a long track over the LINK cap draws colour as far as it was fetched
st = Setup(); st.words = words; st.size_delta = -(2 * 150)                 # 250 of the 400 entries present
cpu = make_cpu(st)
tagfield(st, cpu, 8, ntag)                                                 # the tag's own length: all 400
check(is_colour(cpu, words, s=200, n=4, col=9) and cpu.peek32(CC + 20) == ntag - 300,
      "capped copy: colour inside the bytes present, cached size = the bytes present")
check(is_blue(cpu, s=250, n=4, col=10), "capped copy: the stock blue past the bytes present")
print("  MK2 tag checks (tagok): entry bytes, header < tag length, entry fit, sizes")

# (11) MYLIST names its track (build_link.py writes the rekordbox id it fetches for, findtag reads MYLIST only
#      for the request with that id).  A MYLIST the LINK stage never cleared for this load (the 0x2b04 wrapper
#      skipped, the cave bailed) must not be taken as this track's: its PWV5 would be drawn when the count matched.
other_words = [rnd.randrange(0x10000) for _ in range(len(words))]
OTHER5 = 0x0d1d0000


def mylist_with(cpu, ws, owner, at=OTHER5):
    blk = bytearray(0x18) + b''.join(w.to_bytes(2, 'big') for w in ws)
    blk[0:4] = b'PWV5'; blk[4:8] = (0x18).to_bytes(4, 'big'); blk[8:12] = len(blk).to_bytes(4, 'big')
    blk[12:16] = (2).to_bytes(4, 'big'); blk[16:20] = len(ws).to_bytes(4, 'big')
    for i, b in enumerate(blk):
        cpu.wb(at + i, b)
    for k in range(17):
        cpu.poke32(MYLIST + 4 * k, 0)
    cpu.poke32(MYLIST + 40, int.from_bytes(b'PWV5', 'little')); cpu.poke32(MYLIST + 44, len(blk)); cpu.poke32(MYLIST + 48, at)
    cpu.poke32(MYLIST, 4)
    cpu.poke32(MYOWNER, owner)
    cpu.poke32(MYOWNER + 4, cpu.peek32(REQ))


for src, what in ((LINK, 'LINK'), (OWN, 'own USB')):
    # MYLIST holds another track's PWV5 (this request's count) -- a load whose fetch never ran
    st = Setup(); st.words = words; st.count_list = 0 if src == LINK else 1     # own media: the stock list has this track's
    cpu = make_cpu(st); setsrc(cpu, src); cpu.poke32(DECK + 4, 9)
    mylist_with(cpu, other_words, owner=4)
    if src == LINK:
        check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, "owner [LINK]: MYLIST of another track (id 4, same count): the stock blue, never its PWV5")
    else:
        check(is_colour(cpu, words), "owner [own USB]: MYLIST of another track: this track's PWV5 from the stock list")
    # owner 0 = MYLIST names no track (boot RAM, or a bail with id 0): never read
    st = Setup(); st.words = words; st.count_list = 0
    cpu = make_cpu(st); setsrc(cpu, src)
    mylist_with(cpu, other_words, owner=0)
    check(is_blue(cpu), f"owner [{what}]: MYLIST owner 0 (names no track): not read, the stock blue")
    # this track's MYLIST: its PWV5 (over a stock list holding other data)
    st = Setup(); st.words = other_words
    cpu = make_cpu(st); setsrc(cpu, src)
    mylist_with(cpu, words, owner=9)
    check(is_colour(cpu, words), f"owner [{what}]: MYLIST of this track (id 9): its PWV5")
# own USB, this track's fetch still running (count 0, owner = this id): the stock list's PWV5 at once (no pending wait)
st = Setup(); st.words = words
cpu = make_cpu(st); setsrc(cpu, OWN)
mylist_clear(cpu, 3)
check(is_colour(cpu, words) and cpu.peek32(CC + 12) == 1, "owner [own USB]: this track's fetch running: the stock list's PWV5 at once")
# the same rekordbox id from another source, another count: the stock blue (the count check alone already refuses it)
st = Setup(); st.words = words; st.count_list = 0; st.req_count_delta = 3
cpu = make_cpu(st); setsrc(cpu, LINK)
mylist_with(cpu, other_words, owner=9)
cpu.poke32(MYOWNER + 4, OWN)
check(is_blue(cpu), "owner: this id but another count (another source's track): the stock blue")
# MYLIST names the whole track key.  The same id from another source with the SAME column count
# (own USB #9, then a LINK #9 whose 0x2b04 wrapper is skipped): its PWV5 must not be drawn (the id matches, the count
# passes, but MYLIST is another track's) -> the stock blue; its own key -> its colour
for src, osrc, what in ((LINK, OWN, 'a LINK request, MYLIST own USB #9'), (LINK, 0x00010302, 'player 1 #9, MYLIST player 2 #9'),
                        (OWN, LINK, 'an own request, MYLIST a LINK #9 (empty stock list)')):
    st = Setup(); st.words = words; st.count_list = 0
    cpu = make_cpu(st); setsrc(cpu, src)
    mylist_with(cpu, other_words, owner=9)
    cpu.poke32(MYOWNER + 4, osrc)
    check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, f"key: {what}, same count: the stock blue, never its PWV5")
    st = Setup(); st.words = words; st.count_list = 0
    cpu = make_cpu(st); setsrc(cpu, src)
    mylist_with(cpu, words, owner=9)
    check(is_colour(cpu, words), f"key: {what.split(',')[0]}, MYLIST of its own key: its colour")
st = Setup(); st.words = words; st.count_list = 0
cpu = make_cpu(st); setsrc(cpu, LINK)
mylist_with(cpu, words, owner=9)
cpu.poke32(MYOWNER + 4, 0xffffffff)
check(is_blue(cpu), "key: MYLIST's key word 0 unknown (the hook could not read it): never read, the stock blue")
# own media, the stock list holds another track's parse (a cached reload A -> B -> A shows A's
# request over B's .EXT): its PWV5 has another count -> not this request's; MYLIST of this track (pending, then
# published) decides
st = Setup(); st.words = other_words; st.req_count_delta = 5           # the stock list: B's PWV5 (another column count)
cpu = make_cpu(st); setsrc(cpu, OWN)
mylist_clear(cpu, 3)
check(is_blue(cpu) and cpu.peek32(CC + 12) == 0, "stock identity: own, the stock list is another track's: blue while pending")
ws_a = [rnd.randrange(0x10000) for _ in range(len(words) + 5)]       # A: this request's own PWV5
publish(cpu, 4, ws_a)
check(is_colour(cpu, ws_a), "stock identity: own, this track's MYLIST published: its colour")
print("  owner: MYLIST read only for the request's track key (id + key word 0); the stock list only with its proof")

# (12) the helpers on their own: tagok's outputs and findtag's three answers
TAGOK = None
for a in range(0x080f8000, 0x0a000000, 0x1000):            # the far cave: findtag's stub at +0x1f00 jumps into the helpers
    if a - B + 0x1f10 <= len(img) and struct.unpack_from('<H', img, a + 0x1f00 - B)[0] == 0xe2ff:
        TAGOK = a + 0x1c00
        FIND = a + 0x1f00
        break
check(TAGOK is not None and struct.unpack_from('<H', img, TAGOK - B)[0] == 0x5302, "helpers: tagok at the far cave +0x1c00")
ENT = 0x0d0f0000


def tagok_call(cpu, tag, size, ptr, fourcc=b'PWV5', eb=2):
    cpu.poke32(ENT + 8, size); cpu.poke32(ENT + 12, ptr)
    cpu.r[0] = ENT; cpu.r[5] = int.from_bytes(fourcc, 'little'); cpu.r[6] = eb; cpu.r[15] = STACK
    r0 = cpu.call(TAGOK, (), max_steps=10_000_000)
    return r0, cpu.r[1], cpu.r[2], cpu.r[3], cpu.r[5]


def mktag(cpu, at, fourcc=b'PWV5', hdr=0x18, tlen=None, eb=2, cnt=10):
    tlen = hdr + eb * cnt if tlen is None else tlen
    h = bytearray(fourcc + hdr.to_bytes(4, 'big') + tlen.to_bytes(4, 'big') + eb.to_bytes(4, 'big') + cnt.to_bytes(4, 'big'))
    for i, b in enumerate(h):
        cpu.wb(at + i, b)
    return tlen


if TAGOK and struct.unpack_from('<H', img, TAGOK - B)[0] == 0x5302:
    T = 0x0d0e0000
    for what, kw, size_, ok_ in (("PWV5 10 entries", {}, None, True),
                                 ("PWV6 head (header 0x14, 3 B)", dict(fourcc=b'PWV6', hdr=0x14, eb=3, cnt=1200), None, True),
                                 ("count 0", dict(cnt=0, tlen=0x20), None, False),
                                 ("header 0x13", dict(hdr=0x13), None, False),
                                 ("header past the bytes present", dict(hdr=0x30, cnt=2), 0x2c, False),
                                 ("count x entry bytes = payload + 1", dict(tlen=0x18 + 19), None, False),
                                 ("count huge (count > payload)", dict(cnt=0x7fffffff, tlen=0x100), 0x100, False),
                                 ("count x 6 would wrap 32 bits", dict(eb=6, cnt=0x2aaaaaab, tlen=0x00ffffff), 0x100, False),
                                 ("19 bytes present", {}, 19, False)):
        cpu = CPU(bytearray(img))
        tl = mktag(cpu, T, **kw)
        eb_ = kw.get('eb', 2)
        r0, r1, r2, r3, r5 = tagok_call(cpu, T, tl if size_ is None else size_, T, fourcc=kw.get('fourcc', b'PWV5'), eb=eb_)
        if ok_:
            check(r0 == T and r1 == kw.get('hdr', 0x18) and r2 == kw.get('cnt', 10) and r3 == tl and r5 == int.from_bytes(kw.get('fourcc', b'PWV5'), 'little'),
                  f"tagok: {what}: usable, r1/r2/r3 = header / count / bytes present, r5 kept ({r0:#x} {r1:#x} {r2:#x} {r3:#x})")
        else:
            check(r0 == 0, f"tagok: {what}: unusable ({r0:#x})")
    for what, ptr in (("pointer 0", 0), ("pointer at 0x0ff00000", 0x0ff00000), ("pointer below 0x08000000", 0x07ff0000)):
        cpu = CPU(bytearray(img)); tl = mktag(cpu, T)
        check(tagok_call(cpu, T, tl, ptr)[0] == 0, f"tagok: {what}: unusable")
    cpu = CPU(bytearray(img)); tl = mktag(cpu, T)
    check(tagok_call(cpu, T, tl, T, eb=3)[0] == 0, "tagok: entry bytes not the caller's: unusable")
    check(tagok_call(cpu, T, tl, T, fourcc=b'PWV7')[0] == 0, "tagok: another fourcc: unusable")
    # TAG_MAX is the image's: 0x200000 in a LINK_C2 build (linklayout.py), else 0x100000
    import linklayout as _LL
    TMAX = _LL.TAG_MAX_C2 if _LL.image_c2(bytes(img)) else _LL.TAG_MAX_C1
    check(tagok_call(cpu, T, TMAX, T)[0] == 0, f"tagok: {TMAX:#x} present (TAG_MAX): unusable")
    if TMAX == _LL.TAG_MAX_C2:
        # a 60:00 PWV5 (539,999 columns) whole: under TAG_MAX, usable (C1 rejected 1 MB and more present)
        cpu = CPU(bytearray(img)); tl = mktag(cpu, T, cnt=539999)
        check(tagok_call(cpu, T, tl, T)[0] == T and tl > _LL.TAG_MAX_C1, f"tagok (C2): a 60:00 PWV5 of {tl:#x} B present: usable")

    # the tag head is read in words: a tag at an address that is not a multiple of 4 is unusable
    # (never an address error)
    for off in (1, 2, 3):
        cpu = CPU(bytearray(img)); tl = mktag(cpu, T + off)
        check(tagok_call(cpu, T + off, tl, T + off)[0] == 0, f"tagok: tag at +{off} (not word aligned): unusable")

    def find(cpu, tag=b'PWV5'):
        cpu.r[5] = int.from_bytes(tag, 'little'); cpu.r[15] = STACK
        cpu.r[6], cpu.r[7], cpu.r[8] = 0x66666666, 0x77777777, 0x88888888
        r0 = cpu.call(FIND, (), max_steps=10_000_000)
        check((cpu.r[6], cpu.r[7], cpu.r[8]) == (0x66666666, 0x77777777, 0x88888888), "findtag keeps r6..r8")
        return r0

    COLS = 10                       # the request's column count (its PWV3 object)
    SB = 0x0d0d0000                 # the stock list's PWV5 tag (the last own-media .EXT parse)

    def fstate(deck, owner, count, req=9, stock=True, tag5=True, req_src=None, own_src=None, scount=COLS, stag=b'PWV5',
               ssize=None, sptr=SB, reqobj=REQOBJ, stock2=None):
        """findtag's inputs: the deck key, the request (key word 0 req_src (default: the deck's), id req, PWV3 object with
        COLS columns), MYLIST (owner id + key word 0 own_src (default: the request's), count, a PWV5 entry) and the
        stock list (one entry stag: a PWV5 tag head with scount entries; stock2: a second entry (tag, ptr))"""
        cpu = CPU(bytearray(img))
        req_src = deck if req_src is None else req_src
        cpu.poke32(REQ, req_src); cpu.poke32(REQ + 4, req); cpu.poke32(DECK, deck); cpu.poke32(DECK + 4, req)
        cpu.poke32(REQ + 0xc, reqobj)
        if 0x08000000 <= reqobj < 0x10000000:
            cpu.poke32(reqobj, COLS)
        cpu.poke32(MYOWNER, owner); cpu.poke32(MYOWNER + 4, req_src if own_src is None else own_src)
        cpu.poke32(MYLIST, count)
        for k in range(16):
            cpu.poke32(MYLIST + 4 + 4 * k, 0)
        if tag5 and count:
            cpu.poke32(MYLIST + 40, int.from_bytes(b'PWV5', 'little'))
        cpu.poke32(CTX_PTR, CTX if stock else 0)
        tl = mktag(cpu, SB, cnt=scount)
        cpu.poke32(CTX + 0x13b8, 1 if stock2 is None else 2)
        cpu.poke32(CTX + 0x13b8 + 8, int.from_bytes(stag, 'little'))
        cpu.poke32(CTX + 0x13b8 + 12, tl if ssize is None else ssize); cpu.poke32(CTX + 0x13b8 + 16, sptr)
        if stock2 is not None:
            cpu.poke32(CTX + 0x13b8 + 24, int.from_bytes(stock2[0], 'little'))
            cpu.poke32(CTX + 0x13b8 + 28, 0x20); cpu.poke32(CTX + 0x13b8 + 32, stock2[1])
        return cpu
    STOCKENT = CTX + 0x13b8 + 4
    for what, args, kw, want in (
            ("LINK, MYLIST this id, published with PWV5", (LINK, 9, 4), {}, MYLIST + 36),
            ("LINK, MYLIST this id, published without PWV5", (LINK, 9, 4, 9, True, False), {}, 0),
            ("LINK, MYLIST this id, count 0 (fetch running)", (LINK, 9, 0), {}, -1),
            ("LINK, MYLIST another id, count 0", (LINK, 4, 0), {}, 0),
            ("LINK, MYLIST another id, published with PWV5", (LINK, 4, 4), {}, 0),
            ("LINK, owner 0, request id 0", (LINK, 0, 0, 0), {}, 0),
            ("LINK, MYLIST this id, count 33 (no list)", (LINK, 9, 33), {}, 0),
            ("own, MYLIST this id, published with PWV5", (OWN, 9, 4), {}, MYLIST + 36),
            ("own, MYLIST this id, published without PWV5: the stock list", (OWN, 9, 4, 9, True, False), {}, STOCKENT),
            ("own, MYLIST this id, count 0: the stock list", (OWN, 9, 0), {}, STOCKENT),
            ("own, MYLIST this id, count 0, no stock context: pending", (OWN, 9, 0, 9, False), {}, -1),
            ("own, MYLIST another id: the stock list", (OWN, 4, 4), {}, STOCKENT),
            ("own, MYLIST another id, no stock context: absent", (OWN, 4, 4, 9, False), {}, 0),
            # MYLIST names the whole track key -- the same id from another source is another track
            ("LINK, MYLIST this id but own media's (key word 0 differs): absent", (LINK, 9, 4), dict(own_src=OWN), 0),
            ("LINK, MYLIST this id, count 0, key word 0 differs: absent, not pending", (LINK, 9, 0), dict(own_src=OWN), 0),
            ("LINK, MYLIST this id from player 2 (word 0 0x00010302): absent", (LINK, 9, 4), dict(own_src=0x00010302), 0),
            ("LINK, MYLIST key word 0 unknown (0xffffffff): absent", (LINK, 9, 4), dict(own_src=0xffffffff), 0),
            ("own, MYLIST this id but a LINK track's: the stock list", (OWN, 9, 4), dict(own_src=LINK), STOCKENT),
            # the own-media test is the request's own key word 0, not the deck's
            ("deck LINK, request still own media: the stock list", (LINK, 4, 4), dict(req_src=OWN), STOCKENT),
            ("deck own, request still a LINK track's: no stock list", (OWN, 4, 4), dict(req_src=LINK), 0),
            # the stock list names no track -- only its PWV5 at the request's column count proves it
            ("own, stock PWV5 3 entries over the request's count: absent", (OWN, 4, 4), dict(scount=COLS + 3), 0),
            ("own, stock PWV5 3 entries under the request's count: absent", (OWN, 4, 4), dict(scount=COLS - 3), 0),
            ("own, stock PWV5 with another count, MYLIST this track pending: pending", (OWN, 9, 0), dict(scount=COLS - 3), -1),
            # (NEAR) rekordbox writes PWV5 = PWV3 + 1 for ~1 % of tracks: within 2 the stock list is this request's
            ("own, stock PWV5 = the request's count + 1: the stock list", (OWN, 4, 4), dict(scount=COLS + 1), STOCKENT),
            ("own, stock PWV5 = the request's count + 2: the stock list", (OWN, 4, 4), dict(scount=COLS + 2), STOCKENT),
            ("own, stock PWV5 = the request's count - 1: the stock list", (OWN, 4, 4), dict(scount=COLS - 1), STOCKENT),
            ("own, stock PWV5 = the request's count - 2: the stock list", (OWN, 4, 4), dict(scount=COLS - 2), STOCKENT),
            ("own, stock PWV5 + 1, MYLIST this track pending: the stock list at once", (OWN, 9, 0), dict(scount=COLS + 1), STOCKENT),
            ("own, stock PWV5 under 20 bytes present: absent", (OWN, 4, 4), dict(ssize=19), 0),
            ("own, stock PWV5 pointer not word aligned: absent", (OWN, 4, 4), dict(sptr=SB + 2), 0),
            ("own, stock PWV5 pointer outside RAM: absent", (OWN, 4, 4), dict(sptr=0x10000000), 0),
            ("own, request object outside RAM: absent", (OWN, 4, 4), dict(reqobj=0x20000000), 0),
            ("own, request object not word aligned: absent", (OWN, 4, 4), dict(reqobj=REQOBJ + 2), 0),
            ("own, stock list without PWV5 (PWV7 only): absent", (OWN, 4, 4), dict(stag=b'PWV7'), 0)):
        got = find(fstate(*args, **kw))
        check((got - (1 << 32) if got >= 1 << 31 else got) == want, f"findtag: {what}: {want if want <= 0 else hex(want)} (got {got:#x})")
    cpu = fstate(OWN, 9, 0)
    check(find(cpu, b'PWV7') == 0xffffffff, "findtag: own, this track's fetch running, a tag the stock list never holds (PWV7): pending")
    # MYLIST's key is its identity: its tags are not count-checked here (a count check would reject
    # real tracks: rekordbox writes PWV7 = PWV3 + 75 for one of 3027 analysis sets); the refresh's NEAR check decides the draw
    for tag, off in ((b'PWV5', 75), (b'PWV7', 75), (b'PWV5', -40)):
        cpu = fstate(LINK, 9, 4)
        at = 0x0d0d4000
        tl = mktag(cpu, at, fourcc=tag, eb=2 if tag == b'PWV5' else 3, cnt=COLS + 75 if off > 0 else 1)
        e = MYLIST + 36 if tag == b'PWV5' else MYLIST + 4
        cpu.poke32(e + 4, int.from_bytes(tag, 'little')); cpu.poke32(e + 8, tl); cpu.poke32(e + 12, at)
        check(find(cpu, tag) == e, f"findtag: LINK, MYLIST of this key with a {tag.decode()} {off:+d} entries off the request's: MYLIST's entry")
    # (B) a PWV4 in the stock list is this request's only with the list's PWV5 at its count (the overview's fingerprint)
    cpu = fstate(OWN, 4, 4, stock2=(b'PWV4', 0x0d0d8000))
    check(find(cpu, b'PWV4') == STOCKENT + 16, "findtag: own, stock PWV5 at this count + PWV4: the PWV4 entry")
    cpu = fstate(OWN, 4, 4, stock2=(b'PWV4', 0x0d0d8000), scount=COLS + 3)
    check(find(cpu, b'PWV4') == 0, "findtag: own, stock PWV5 at another count + PWV4: absent (another track's parse)")
    cpu = fstate(OWN, 4, 4, stag=b'PWV4')
    check(find(cpu, b'PWV4') == 0, "findtag: own, stock list with PWV4 only: absent (no proof it is this request's)")
print("  helpers: tagok / findtag answer as specified")

# (13) the shared body, this view's config and finish, the freed low-cave reserve, VAR_COL gone
L = locate(img)
BODY = L['body']
check_new(BODY is not None and _u16(img, BODY) >> 12 == 0xa and _u16(img, BODY + 2) == 0x0009
          and _u16(img, BODY + 4) >> 8 == 0xdb, f"T4-4: the shared RGB body at the far page + 0x1800 "
          f"({BODY or 0:#x}: bra rb_main ; nop ; rgb_b3fb mov.l L_cfgsave,r11)")
CFG = L['d_cfg' if VIEW == 'detail' else 'p_cfg']
check_new(CFG is not None and _V['LO'] <= CFG < _V['END'] and CFG % 4 == 0,
          f"T4-4 [{VIEW}]: the entry loads its config into r11 from its own low cave ({CFG or 0:#x})")
if CFG:
    cw = [_u32(img, CFG + 4 * i) for i in range(6)]
    check_new(cw[:4] == [BASE, ROWS, -ROW & 0xffffffff, EXIT],
              f"T4-4 [{VIEW}]: config +0..+12 = bottom-row offset {BASE:#x}, rows {ROWS}, step -{ROW:#x}, EXIT {EXIT:#x} "
              f"(got {[hex(x) for x in cw[:4]]})")
    check_new(BODY is not None and cw[4] == BODY + 4, f"T4-4 [{VIEW}]: config +16 = band3's RGB fallback rgb_b3fb "
                                                     f"(the body + 4), got {cw[4]:#x}")
    fin = L['d_finish' if VIEW == 'detail' else 'p_finish']
    check_new(fin is not None and CAVE < fin < CFG, f"T4-4 [{VIEW}]: the stock finish behind the entry, inside its low cave "
                                                    f"({fin or 0:#x}; the reference route, no config points at it)")
    pcf = L['p_cfg']
    check_new(L['page'] is not None and L['page'] < cw[5] < BODY and _u16(img, cw[5]) == 0x6cb2 and
              pcf is not None and _u32(img, L['d_cfg'] + 20) == _u32(img, pcf + 20) == cw[5],
              f"T4-4 [{VIEW}]: config +20 = blue_fast in the far page before the body ({cw[5]:#x}: mov.l @r11,r12), the "
              f"same word in both configs")
    check_new(L['rampend'] is not None and L['page'] <= L['rampend'][1] - 128 < BODY,
              f"T4-4 [{VIEW}]: the body's background ramp = band3's table (ramp(64)..ramp(1)) {L['rampend']}")
    # the end of this low cave's code: PERFORM = its config's end; detail = the refresh's PWV7 descriptor's end (the
    # refresh follows the config there); the rest up to the cave end stays the 0xff reserve
    if VIEW == 'perform':
        cend = CFG + 24
    else:
        pat7 = struct.pack('<III', 0x080fff60, int.from_bytes(b'PWV7', 'little'), BUF7)
        d7 = [a for a in range(0x080fc020, 0x080fc300, 4) if img[a - B:a - B + 12] == pat7]
        cend = d7[0] + 20 if len(d7) == 1 else _V['END']
        # s04's GRAD14 (the blue background rows' 14-entry table) lies right behind
        # the code, 4-aligned: the detail lookup's literal 0x08dc3bec names it, its 14 halfwords pack(0, 4j, 8j) in the
        # image (MONO's set 0); the reserve starts behind it
        g14 = _u32(img, 0x08dc3bec)
        check_new(len(d7) == 1 and g14 == (cend + 3) & ~3 and set(img[cend - B:g14 - B]) <= {0xff} and
                  [_u16(img, g14 + 2 * j) for j in range(14)] == [(j << 5) | j for j in range(14)],
                  f"T4-4 [{VIEW}]: GRAD14 right behind the low cave's code ({g14:#x}, 14 x pack(0, 4j, 8j))")
        cend = g14 + 28
    check_new(cend < _V['END'] and set(img[cend - B:_V['END'] - B]) == {0xff},
              f"T4-4 [{VIEW}]: the low cave's code ends at {cend:#x}; the rest to {_V['END']:#x} is the free reserve (0xff)")
lits = [B + o for o in range(0, len(img) - 3, 4) if struct.unpack_from('<I', img, o)[0] in (0x080fc004, 0x080fe004)]
check_new(not lits and _u32(img, 0x080fc004) == 0 and _u32(img, 0x080fe004) == 0,
          f"T4-4: VAR_COL gone (no literal to 0x080fc004 / 0x080fe004 {[hex(a) for a in lits[:4]]}, both words 0)")

# the constants above against the stage symbols, when Combined passes them (--syms)
symcheck.run(sys.argv, {'CC': CC, 'BUF5': BUF5, 'ROOM5': ROOM5, 'REFRESH_PTR': REFRESH_PTR, 'MYLIST': MYLIST,
                        'MYGEN': MYGEN, 'MYOWNER': MYOWNER, 'CC7': 0x080fff60, 'BUF7': BUF7}, check)
print(f"[{VIEW}] T4-4 additions: {ntotal - nfails}/{ntotal} new checks passed" + (f", {nfails} FAILED" if nfails else ""))
print(f"{total - fails}/{total} checks passed (+{ntotal} new: {ntotal - nfails}/{ntotal})" + (" [C2 state]" if C2STATE else ""))
sys.exit(1 if fails or nfails else 0)
