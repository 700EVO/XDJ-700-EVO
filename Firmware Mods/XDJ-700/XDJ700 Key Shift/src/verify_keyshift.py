"""verify_keyshift.py <in app> <Key Shift app> <MK2 app> [<in syms>] : the Key Shift stage against its input (the Combined
stage 19 output, or the wide detail stage wd19 after it - then <in syms> = the Filter's s19 syms, which hold SLOT) and
against its Python models, on the SH-4 interpreter (sh4emu.py, profile 'ui').

1. the diff: only the declared hook words, node 8's record (x, image id), the PERFORM id table and the appended area
   differ from the input; every hook continues to what the input had there (the chain kept).
2. the row renderer (ks_row: base, pressed piece, lit bars, MK2 font text blended) equals ks_art.render_row565 for every
   shift, every pressed button and keys in both notations (and none).
3. the key parser (ks_parse) for every name the row can show, plus other spellings (G#m, C#m, A#, the flat sign).
4. the touch hit test (ks_hit) over the whole screen in both views equals its model.
5. the title hook (ks_title, the CDJ-3000 behaviour): the key read; the
   resulting key written at the stock's place (no mark, no leading space: "Bm"), KEY SHIFT's shift behind it in the
   build's TITLE_SHIFT_FMT while not 0 ("Bm (+2)", "Dbm (-12)"), off key (MASTER TEMPO off, the fader between two keys)
   the key line's colour index (entry +0x10) = the stock's grey (1), on key left as the copy wrote it (a stub copy
   writes a stock index every frame); MASTER TEMPO switched either way resets the shift; with it off the pitch fader's
   nearest semitone is added; the offset and direction kept for the row every frame (also in PERFORM); a new title
   resets the shift; a frame without a title and another screen leave the text and colour alone. ks_fader against a
   float model (nearest semitone, +50 cents to the next key, on key = within the build's ONKEY_PCT % of the semitone's
   speed) over a sweep of fader settings, the tempo setting word (TEMPO_SET) holding something else. The source is the
   PITCH FADER'S tempo (FADER_TEMPO): a jog bend (JOG_FLAG set, TEMPO_SET / FADER_BENT = the fader + the
   bend, as the stock's tempo task makes them) changes neither the key nor its colour, a fader move does; the pause
   case (the deck block's word 0 at 1.0 / 0) still keeps the key. The stock facts the build relies on
   are re-read from the input app (the setter's colour field, the colour table, the tempo setting's writers).
6. the load hook (ks_load): a load (kind 0x11) resets the shift and goes on to the previous hook, other kinds only go on.
7. the key mapper wrapper (ks_mapper): the physical MASTER TEMPO key hidden from the stock; a short press pulses its raw
   bit at the release (the stock toggles), a long press sets the KEY SHIFT view and pulses PERFORM's own key when not in
   PERFORM (the stock opens it) and does not toggle; the bit held while our touch holds the on-screen MASTER TEMPO
   button / injects it. The pulses are timed in ms on P_TICK: a scripted clock (P_TICK stubbed, one
   reading per call) at 100, 265 (the emulator's rate) and 1000 calls a second, with jitter, across the 2^32 ms wrap, a
   stalled panel task and 10 000 calls a second; every call against a Python model of the rule, plus the spec itself:
   the long press on the LONG_N-th held call (the stock touch keys' long-press stage, so the same calls
   as SHORTCUT / FILTER's long press at every rate), each pulse PULSE_MS or more and at least
   PULSE_CALLS calls, no toggle after a long press, the calls counted (CNT, LCALLS for a reporter build). The stock
   mapper's early-out (DBGKEY 0x0e709f30 == 1, the debug console's virtual key): the buffer kept as the
   call before left it - one toggle per short press however long it lasts (inside / after the pulse, inside PERFORM's
   pulse), no physical key read in it (HOLD / T0 kept, the press resolved after it), the console's own key to the stock.
8. the touch handler (ks_touch) without a track (player state 0x0b6c4264 == 0): '-' / RESET / '+' take the
   touch and show pressed, the shift stays; with a track they change it (+-12, RESET 0).
9. the SHIFT label (stream 'label', node 145) against the stock 700 images in the input app:
   HOT CUE's connector columns 64..95 kept; the text on HOT CUE's 8 text rows (27..34) ending at its right edge; every
   text pixel one of HOT CUE's text colours (the row labels' face); H and T HOT CUE's own pixels, F its E without the
   bottom bar, I H's left stem (2 px), S HOT CUE's C (upper bowl) and the same C turned half round (lower bowl); one
   empty column between the letters.
10. the shared tail: our buffers start at the Filter's SLOT (BUF8), the Filter's SLOT is the input's zero tail, grown
   (SLOT_EXT, zeros) to BUFEND when ours are larger, our AREA at or after BUFEND; the guard word at BUFEND (our VARS
   follow the buffers directly): no write by the row renderer ([2]) or by an unpack through the lookup head (every id
   of ours, here) lands on it, and every unpack writes only its own buffer."""
import sys, os, struct, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU, EmuError
import ks_art, img_lz

B = 0x08000000
inp, outp, mk2p = sys.argv[1:4]
A = open(inp, 'rb').read()
O = open(outp, 'rb').read()
S = json.load(open(outp + '.syms.json'))
mk2 = open(mk2p, 'rb').read()
V = S['V']
VARS, VARS2 = S['VARS'], S['VARS2']
F = S['FIELDS']
n_ok = n_bad = 0


def check(cond, msg):
    global n_ok, n_bad
    if cond:
        n_ok += 1
    else:
        n_bad += 1
        print("  FAIL", msg)


u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]

# ---------------------------------------------------------------- 1 the diff
print("[1] the diff against the input")
allowed = set()
for a, prev, label in S['HOOKS']:
    allowed.update(range(a, a + 4))
    check(u32(A, a) == prev, f"hook {label} at {a:#x}: the input holds {u32(A, a):#x}, ours continues to {prev:#x}")
    check(u32(O, a) == S[label], f"hook {label} at {a:#x} -> {u32(O, a):#x}, want {S[label]:#x}")
for a, n in S['PATCHES']:
    allowed.update(range(a, a + n))
check(len(O) >= len(A) and S['AREA'] - B >= len(A), "the appended area after the input's end")
diff = [B + i for i in range(len(A)) if A[i] != O[i] and B + i not in allowed]
check(not diff, f"{len(diff)} bytes changed outside the hooks / patches: {[hex(a) for a in diff[:8]]}")
check(len(O) == S['END'] - B, "the output ends where the syms say")

# ---------------------------------------------------------------- the interpreter
def cpu():
    c = CPU(bytearray(O))
    c.r[14] = S['FPMASK']
    return c


def poke(c, a, v):
    c.poke32(a, v & 0xffffffff)


def utf16(c, a, s):
    for i, ch in enumerate(s + '\0'):
        c.wb(a + 2 * i, ord(ch) & 0xff)
        c.wb(a + 2 * i + 1, ord(ch) >> 8)


def rd16(c, a, n):
    return ''.join(chr(c.rb(a + 2 * i) | c.rb(a + 2 * i + 1) << 8) for i in range(n))


# ---------------------------------------------------------------- 2 the row renderer
print("[2] the row renderer against ks_art.render_row565")
font = ks_art.MK2Font(mk2)
g = ks_art.glyph_table(font)


def stream_px(name):
    a, n, raw = S['streams'][name]
    return img_lz.decode(O[a - B:a - B + n], raw // 2)


base = stream_px('row')
pieces = [(ks_art.WB if k != 'reset' else ks_art.WR, stream_px('piece_' + k)) for k in ('minus', 'reset', 'plus')]
c = cpu()
NROW = ks_art.ROW_W * ks_art.ROW_H
GUARD = S['BUFEND']                                 # the word after the buffers: VARS + 0


def guard_hits(c_):
    return [(hex(a), n) for a, n, _ in c_.writes if a < GUARD + 4 and a + n > GUARD]


cases = [(sh, 0, (9, 1, 0)) for sh in range(-12, 13)] + [(sh, 0, (0, 0, 1)) for sh in (-12, -7, -1, 0, 1, 5, 12)] + \
        [(2, p, (6, 1, 0)) for p in (1, 2, 3, 4, 5)] + [(-3, 0, None), (0, 0, None), (11, 1, (11, 0, 0)),
                                                         (-11, 3, (3, 1, 1))]
for sh, pr, key in cases:
    poke(c, VARS + V['SHIFT'], sh)
    poke(c, VARS + V['TOT'], sh & 0xff)            # the resulting key's offset: the shift (no fader here)
    poke(c, VARS + V['PRESSED'], pr)
    poke(c, VARS + V['KEY'], 0 if key is None else 0x80 | key[2] << 5 | key[1] << 4 | key[0])
    poke(c, VARS + V['ROWSIG'], -1)
    c.r[9] = VARS
    c.steps = 0
    c.trace = []
    c.writes = []
    try:
        c.call(S['ks_row'], max_steps=5_000_000)
    except EmuError as e:                           # (an overrun into our VARS can derail the renderer: a failure too)
        check(False, f"row shift {sh} pressed {pr}: the renderer stopped: {e}")
        c = cpu()
        continue
    gh = guard_hits(c)
    check(not gh, f"row shift {sh} pressed {pr}: no write on the guard word at BUFEND {GUARD:#x} {gh[:4]}")
    stray = [hex(a) for a, n, _ in c.writes if S['BUF8'] <= a < GUARD and not S['ROWBUF'] <= a < GUARD]
    check(not stray, f"row shift {sh} pressed {pr}: only the row / scratch buffers written {stray[:4]}")
    got = [c.rb(S['ROWBUF'] + 2 * k) | c.rb(S['ROWBUF'] + 2 * k + 1) << 8 for k in range(NROW)]
    want = ks_art.render_row565(base, pieces, sh, pr if pr in (1, 2, 3) else 0, key, g)
    bad = [k for k in range(NROW) if got[k] != want[k]]
    check(not bad, f"row shift {sh} pressed {pr} key {key}: {len(bad)} pixels differ" +
          (f", first x {bad[0] % 504} y {bad[0] // 504}" if bad else ""))
    wb = [op for op in c.cacheops if op[0] == 'ocbp']
    check(wb and min(a for _, a, _ in wb) <= S['ROWBUF'] and max(a for _, a, _ in wb) >= S['ROWBUF'] + 2 * NROW - 32
          and c.cacheops[-1][0] == 'synco', f"row {sh}/{pr}: written back to RAM (ocbp over the buffer, synco)")
    c.cacheops = []

# ---------------------------------------------------------------- 3 the key parser
print("[3] the key parser")
SCR = 0x0c000000


def model_parse(s):
    if s[:1].isdigit():
        n = int(s[:2]) if s[1:2].isdigit() else int(s[0])
        L = s[2] if s[1:2].isdigit() else s[1]
        if not 1 <= n <= 12 or L not in 'AB':
            return 0
        minor = L == 'A'
        note = ((8 if minor else 11) + 7 * (n - 1)) % 12
        return 0x80 | 0x20 | minor << 4 | note
    if s[:1] and 'A' <= s[0] <= 'G':
        note = [9, 11, 0, 2, 4, 5, 7]['ABCDEFG'.index(s[0])]
        i = 1
        if s[1:2] == '#':
            note += 1; i = 2
        elif s[1:2] in ('b', '♭'):
            note += 11; i = 2
        return 0x80 | (s[i:i + 1] == 'm') << 4 | note % 12
    return 0


names = [ks_art.key_name(n, m, f) for f in (0, 1) for m in (0, 1) for n in range(12)]
extra = ['G#m', 'C#m', 'A#', 'D#m', 'Gb', 'B♭m', 'E♭', '13A', '0B', '12C', 'x', '', 'H']
for s_ in names + extra:
    c = cpu()
    utf16(c, SCR, s_)
    got = c.call(S['ks_parse'], [SCR], max_steps=2000)
    check(got == model_parse(s_), f"parse {s_!r}: {got:#x}, want {model_parse(s_):#x}")
for f in (0, 1):                       # every name the row shows parses back to its own note
    for m in (0, 1):
        for n in range(12):
            s_ = ks_art.key_name(n, m, f)
            check(model_parse(s_) == 0x80 | f << 5 | m << 4 | n, f"{s_}: back to note {n} minor {m} notation {f}")

# ---------------------------------------------------------------- 4 the touch hit test
print("[4] the touch hit test")
WB, WR, XR, XP = ks_art.WB, ks_art.WR, ks_art.XR, ks_art.XP
QY, MTY = S['Q_Y'], S['MT_Y']


def model_hit(x, y, view):
    if 0 <= x - 642 < 140 and 0 <= y - 68 < 44:
        return 5
    if not view:
        return 0
    if 0 <= y - 232 < 63:
        if 0 <= x - 116 < WB:
            return 1
        if 0 <= x - (116 + XR) < WR:
            return 2
        if 0 <= x - (116 + XP) < WB:
            return 3
    if 0 <= x - 715 < 67 and 0 <= y - MTY < 53:
        return 4
    if 0 <= y - 68 < 232 and 0 <= x - 14 < 772:
        if 0 <= x - 18 < 68 and 0 <= y - 78 < 53:
            return 0
        if 0 <= x - 642 < 67 and 0 <= y - QY < 53:
            return 0
        return 6
    return 0


c = cpu()
for view in (0, 1):
    poke(c, VARS + V['VIEW'], view)
    bad = []
    for y in range(0, 480, 3):
        for x in range(0, 800, 3):
            c.r[1] = VARS
            c.steps = 0
            c.trace = []
            got = c.call(S['ks_hit'], [0, x, y], max_steps=400)
            if got != model_hit(x, y, view):
                bad.append((x, y, got, model_hit(x, y, view)))
    check(not bad, f"hit test, view {view}: {len(bad)} points differ {bad[:4]}")
    # the edges exactly
    for x, y in ((642, 68), (781, 111), (782, 68), (641, 68), (116, 232), (116 + WB - 1, 294), (116 + WB, 260),
                 (116 + XR, 232), (116 + XR + WR - 1, 294), (116 + XP, 232), (116 + XP + WB - 1, 294), (715, MTY),
                 (781, MTY + 52), (642, QY), (708, QY + 52), (18, 78), (85, 130), (14, 68), (785, 299), (786, 299),
                 (14, 300)):
        c.r[1] = VARS
        c.steps = 0
        check(c.call(S['ks_hit'], [0, x, y], max_steps=400) == model_hit(x, y, view), f"hit ({x},{y}) view {view}")

# ---------------------------------------------------------------- 5 the title hook
print("[5] the title hook")
import math
TITLE_COPY = [p for a, p, n in S['HOOKS'] if n == 'ks_title'][0]
MODE, MTF = S['MODE_VAR'], S['MT_FLAG']
SPEEDW = VARS2 + 12                    # stage 2's SPEED (deck block word 0): not the title's source
# (the expected values where an older build's syms lack them, so that build fails the checks instead of stopping)
TEMPO = S.get('FADER_TEMPO', S['TEMPO_SET'])   # the pitch fader's tempo (0.01 %, signed): the title's source
TSET, JOGF, BENT = 0x0b6c2c58, S.get('JOG_FLAG', 0x0b6c4023), S.get('FADER_BENT', 0x0b6c4044)   # the tempo setting
KEY_COL, GREY = S.get('KEY_COL', S['KEY_TXT'] - 0x2a + 0x10), S.get('GREY_IX', 1)   # (jog bend included), the jog
FMT = S.get('TITLE_SHIFT_FMT', ' (%+d)')
S.setdefault('COLTAB', 0x0e734870)
S.setdefault('TITLE_WIDEST', [None, None])
S.setdefault('BAR_X1', 781)

# the stock facts behind the colour and the source, re-read from the input (the build asserts them too)
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
DROM, DRAM = 0x08e36fcc, 0x0e709f28
check(u32(A, 0x08db7cf0) == KEY_COL - 0x110c - 0x10 and u16(A, 0x08db7c98) == 0x5564 and u16(A, 0x08db7cb2) == 0xe501
      and u32(A, 0x08db7cf8) == S['COLTAB'], "the title text setter: entry +0x10 = the colour index, 1 forced for the "
      "greyed title, the colour table")
check(u32(A, S['COLTAB'] - DRAM + DROM + 8 * GREY) == 0xff808080 and u32(A, S['COLTAB'] - DRAM + DROM) == 0xffffffff,
      "the colour table: index 0 white, index 1 = the greyed title's 0xff808080")
check([u32(A, 0x08d44b10 + 4 * i) for i in range(4)] == [JOGF, BENT, TEMPO, TSET] and
      [u32(A, a) for a in (0x08d46288, 0x08d4626c, 0x08d462f8, 0x08d462fc)] == [JOGF, BENT, TEMPO, TSET],
      "the tempo setting = JOG_FLAG ? FADER_BENT : FADER_TEMPO (both stock writers)")
check(TEMPO == 0x0b6c4088 and TSET == 0x0b6c2c58, f"the title reads the fader's word {TEMPO:#x}, not the tempo setting")
check(S['TITLE_WIDEST'][0] is not None and S['TITLE_WIDEST'][0] <= S['BAR_X1'] - 2, f"the widest title text {S['TITLE_WIDEST']} inside the bar")
check(FMT % 2 == ' (+2)' and FMT % -3 == ' (-3)' and FMT % 12 == ' (+12)', f"the shift format (no space inside): {FMT!r}")
check(b'> \0\0< \0\0   \0' not in O[S['AREA'] - B:], "the old '> ' / '< ' / three-space marks are gone")


def speed_of(t):
    """the deck's own speed for a tempo setting t (FUN_08d36260): 2^20 x (1 + t / 10000)"""
    return 2 ** 20 * (1 + t / 10000)


def set_tempo(c, t, bend=0):
    """the fader at t (0.01 %); a jog bend as the stock's tempo task makes it: JOG_FLAG set, FADER_BENT and the tempo
    setting = the fader + the bend (clamped to +-100 %)"""
    c.wb(JOGF, 1 if bend else 0)
    tb = max(-10000, min(10000, t + bend))
    for a in (TEMPO, BENT, TSET):
        c.wb(a, (t if a == TEMPO else tb) & 0xff)
        c.wb(a + 1, ((t if a == TEMPO else tb) >> 8) & 0xff)


PCT = S.get('ONKEY_PCT', 0.5)
TOL_HI, TOL_LO = 1200 * math.log2(1 + PCT / 100), -1200 * math.log2(1 - PCT / 100)   # the window in cents, above / below


def fader_model(sp, mt):
    """-> (nearest semitone, direction): the CDJ-3000 rule in floats, the on-key window ONKEY_PCT % of the key's speed"""
    if mt or sp <= 0:
        return 0, 0
    c_ = 1200 * math.log2(sp / 2 ** 20)
    k = math.floor((c_ + 50) / 100)
    k = max(S['FAD_LO'], min(S['FAD_LO'] + S['FAD_N'] - 1, k))
    dev = c_ - 100 * k
    return k, (0 if -TOL_LO <= dev <= TOL_HI else (1 if dev > 0 else -1))


c = cpu()
# ks_fader's integer speed (t x 53687 >> 9 + 2^20) against the deck's float one, every tempo setting the fader can give
err = max(abs(((t * 53687) >> 9) + 2 ** 20 - speed_of(t)) for t in range(-10000, 10001))
check(err <= 3, f"the speed from the tempo setting within 3 / 2^20 (0.005 cent) of the deck's for t = -100.00 .. +100.00 %: {err:.2f}")
bad = []
pts = list(range(-9999, 10001, 7))
pts += [round((2 ** (k / 12) - 1) * 10000) + d for k in range(-24, 13) if 2 ** (k / 12) <= 2 for d in (-3, -1, 0, 1, 3)]
pts += [round((2 ** (k / 12) * (1 + s * PCT / 100) - 1) * 10000) + d for k in range(-24, 13) if 2 ** (k / 12) <= 2
        for s in (-1, 1) for d in (-2, 2)]
pts += [0, 1, -1, 600, -600, 1000, -1000, 1600, -1600, 10000, -10000, -9999]
pts = [t for t in pts if -10000 <= t <= 10000]
for i_, t in enumerate(pts):
    set_tempo(c, t, bend=(0, 700, -1300, 37)[i_ % 4])   # (the tempo setting / bent word: whatever they hold, ignored)
    poke(c, SPEEDW, 0x100000 if t % 2 else 0)        # (stage 2's word: whatever it holds, ignored now)
    sp = speed_of(t)
    for mt in (0, 1):
        poke(c, VARS + V['MT'], mt)
        c.r[9] = VARS
        c.steps = 0
        k = c.call(S['ks_fader'], max_steps=2000)
        d = c.r[1]
        k = k - (1 << 32) if k & 0x80000000 else k
        d = d - (1 << 32) if d & 0x80000000 else d
        want = fader_model(sp, mt) if t > -10000 else (0, 0)
        near_edge = False
        if sp > 0:
            cents = 1200 * math.log2(sp / 2 ** 20)
            m50 = (cents + 50) % 100
            dev_ = cents - 100 * round(cents / 100)
            near_edge = min(m50, 100 - m50) < 0.05 or abs(dev_ - TOL_HI) < 0.05 or abs(dev_ + TOL_LO) < 0.05
        if (k, d) != want and not near_edge:
            bad.append((t, mt, (k, d), want))
check(not bad, f"ks_fader against the model over {len(pts)} fader settings (jog bends in the tempo setting) x MT off / "
      f"on: {len(bad)} differ {bad[:4]}")
STOCKCOL = [0]                         # the colour index the stock's copy leaves in the key's entry this frame


def stub_copy(cpu_):
    cpu_.r[0] = 1
    cpu_.poke32(KEY_COL, STOCKCOL[0])


c.stubs[TITLE_COPY] = stub_copy


def frame(title, key, mode=1, mt=1, tempo=0, block=None, bend=0, col=0):
    """one title frame: tempo = the fader (0.01 %), bend = a jog bend in the tempo setting; block = stage 2's SPEED word
    (ignored by the title); col = the colour index the copy brings"""
    utf16(c, S['TITLE_TXT'], title)
    utf16(c, S['KEY_TXT'], key)
    poke(c, MODE, mode)
    poke(c, MTF, mt)
    set_tempo(c, tempo, bend)
    poke(c, SPEEDW, round(speed_of(tempo + bend)) if block is None else block)
    STOCKCOL[0] = col
    c.steps = 0
    return c.call(S['ks_title'], max_steps=20000)


def name(key_txt, total, sh):
    k = model_parse(key_txt)
    n = ((k & 15) + total) % 12
    return ks_art.key_name(n, (k >> 4) & 1, (k >> 5) & 1) + (FMT % sh if sh else '')


def text():
    return rd16(c, S['KEY_TXT'], 20).split('\0')[0]


def colour():
    return c.peek32(KEY_COL)


check(frame('Bermuda', 'Am') == 1, "ks_title returns the copy's result")
check(c.peek32(VARS + V['KEY']) == 0x99, f"the key read: {c.peek32(VARS + V['KEY']):#x}")
check(text() == 'Am' and c.read(S['KEY_LEN'], 2) == 2 and colour() == 0, f"no shift: the key alone, white: {text()!r}")
poke(c, VARS + V['SHIFT'], 2)
frame('Bermuda', 'Am')
check(text() == 'Bm (+2)' and c.read(S['KEY_LEN'], 2) == 7 and colour() == 0, f"shift 2, MT on: {text()!r}")
check(c.peek32(VARS + V['SHIFT']) == 2 and c.peek32(VARS + V['TOT']) == 2, "the shift kept on the same track, total 2")
frame('Bermuda', 'Am', col=5)
check(colour() == 5, f"on key the copy's colour index stays (5): {colour()}")
frame('Bermuda', '8A')
check(c.peek32(VARS + V['SHIFT']) == 0, "another key text (a new track): the shift reset")
poke(c, VARS + V['SHIFT'], -1)
frame('Bermuda', '8A')
check(text() == '1A (-1)', f"Camelot 8A, shift -1: {text()!r}")
bad5 = []
for sh in range(-12, 13):                       # every shift text, both notations
    for key_txt in ('Dbm', '12A', 'C', '1B'):
        frame('Bermuda', key_txt)
        poke(c, VARS + V['SHIFT'], sh)
        frame('Bermuda', key_txt)
        want = name(key_txt, sh, sh)
        if text() != want or c.read(S['KEY_LEN'], 2) != len(want) or text()[:1] in ' <>':
            bad5.append((key_txt, sh, text()))
check(not bad5, f"every shift -12..+12 x 4 keys: the key then FMT % shift ('' at 0): {bad5[:4]}")
check(name('Dbm', 0, -12) == 'Dbm (-12)' and name('12A', 0, 12) == '12A (+12)', "the user's longest cases' format")
frame('Bermuda', '8A', mt=0)
check(c.peek32(VARS + V['SHIFT']) == 0 and c.peek32(VARS + V['MT']) == 0, "MASTER TEMPO switched off: the shift reset")
poke(c, VARS + V['SHIFT'], 3)
frame('Bermuda', '8A', mt=0)
check(c.peek32(VARS + V['SHIFT']) == 3, "MASTER TEMPO staying off: the shift kept")
frame('Bermuda', '8A', mt=1)
check(c.peek32(VARS + V['SHIFT']) == 0 and c.peek32(VARS + V['MT']) == 1, "MASTER TEMPO switched on: the shift reset")
poke(c, VARS + V['SHIFT'], 5)
frame('Bermuda', '8A', mt=1, mode=7)
check(c.peek32(VARS + V['SHIFT']) == 5, "MASTER TEMPO staying on (PERFORM): the shift kept")
frame('Bermuda', '8A', mt=0, mode=7)
check(c.peek32(VARS + V['SHIFT']) == 0, "MASTER TEMPO switched off in PERFORM: the shift reset too")
frame('Bermuda', '8A', mt=0)
for key_txt, sh, tp in (('Am', 0, 600), ('Am', 0, 595), ('Am', 0, -100), ('Am', 0, -300), ('Am', 3, 600),
                        ('8A', -2, -1000), ('Fm', 12, 6000), ('C', -12, -3750), ('Am', 0, 2), ('Am', 0, 3),
                        ('Am', 0, 40), ('Am', -5, -40), ('Am', 0, 70), ('Dbm', -12, 120)):
    sp = speed_of(tp)
    poke(c, VARS + V['SHIFT'], sh)
    frame('Bermuda', key_txt, mt=0, tempo=tp)
    frame('Bermuda', key_txt, mt=0, tempo=tp)       # (the first frame of a new key text only resets)
    poke(c, VARS + V['SHIFT'], sh)
    frame('Bermuda', key_txt, mt=0, tempo=tp, col=0)
    k, d = fader_model(sp, 0)
    want, wcol = name(key_txt, k + sh, sh), (GREY if d else 0)
    tot = c.peek32(VARS + V['TOT'])
    check(text() == want and colour() == wcol and tot == (((k + sh) & 0xff) | ((d & 0xff) << 8)),
          f"{key_txt} shift {sh:+d} MT off fader {tp / 100:+.2f} %: {text()!r} colour {colour()} (want {want!r} "
          f"colour {wcol}), total word {tot:#x}")
    # a jog bend (the stock's tempo setting = the fader + the bend): nothing changes, key nor colour
    for bend in (-800, -60, 60, 800, 4200):
        frame('Bermuda', key_txt, mt=0, tempo=tp, bend=bend, col=0)
        check(text() == want and colour() == wcol and c.peek32(VARS + V['TOT']) == tot,
              f"{key_txt} shift {sh:+d} fader {tp / 100:+.2f} %, jog bend {bend / 100:+.2f} %: {text()!r} colour "
              f"{colour()} (want {want!r} colour {wcol})")
    poke(c, MTF, 1)
    poke(c, VARS + V['MT'], 1)                      # (MT on without a switch: no reset here)
    frame('Bermuda', key_txt, mt=1, tempo=tp, col=0)
    want = name(key_txt, sh, sh)
    check(text() == want and colour() == 0, f"{key_txt} shift {sh:+d} MT ON fader {tp / 100:+.2f} %: the fader "
          f"ignored, white: {text()!r} colour {colour()}")
    poke(c, VARS + V['MT'], 0)
# a jog bend against a fader move: the bend leaves the title, the same amount on the fader moves it
poke(c, VARS + V['SHIFT'], 0)
frame('Bermuda', 'Am', mt=0, tempo=0)
frame('Bermuda', 'Am', mt=0, tempo=0)
check(text() == 'Am' and colour() == 0, f"Am, fader 0 %: {text()!r}")
for amt in (300, 600, -600, 1200):
    frame('Bermuda', 'Am', mt=0, tempo=0, bend=amt)
    still = (text(), colour())
    frame('Bermuda', 'Am', mt=0, tempo=amt)
    k, d = fader_model(speed_of(amt), 0)
    moved = (name('Am', k, 0), GREY if d else 0)
    check(still == ('Am', 0) and (text(), colour()) == moved and moved != ('Am', 0),
          f"{amt / 100:+.2f} %: jog bend {still}, the fader there {(text(), colour())} (want {moved})")
    frame('Bermuda', 'Am', mt=0, tempo=0)
# the pause case: Fm at -10.00 % with MASTER TEMPO off reads a grey "Ebm" while playing and must not fall back to "Fm"
# on PAUSE - the XDJ-1000MK2 engine's deck block says 1.0 in its cases 5 / 6
k, d = fader_model(speed_of(-1000), 0)
want = name('Fm', k, 0)
check((want, d) == ('Ebm', 1), f"the model gives the photo's key for Fm at -10.00 %: {want!r} {d}")
for blk, state in ((round(speed_of(-1000)), 'playing (block 0.90)'), (0x100000, 'paused (block 1.0, cases 5 / 6)'),
                   (0, 'block 0')):
    frame('Bermuda', 'Fm', mt=0, tempo=-1000, block=blk)
    frame('Bermuda', 'Fm', mt=0, tempo=-1000, block=blk)
    check(text() == want and colour() == GREY, f"Fm at -10.00 %, MASTER TEMPO off, {state}: {text()!r} colour {colour()} "
          f"(want {want!r} grey)")
frame('Bermuda', 'Fm', mt=0, tempo=0, block=round(speed_of(-1000)))
check(text() == 'Fm' and colour() == 0, f"the fader back to 0.00 % (the block still 0.90): {text()!r} {colour()}")
poke(c, VARS + V['SHIFT'], 4)
frame('Another Track', '8A')
check(c.peek32(VARS + V['SHIFT']) == 0, "a new title: the shift reset")
poke(c, VARS + V['SHIFT'], 4)
frame('', '', col=7)
check(c.peek32(VARS + V['SHIFT']) == 4 and c.peek32(VARS + V['KEY']) != 0 and colour() == 7,
      "a frame without a title changes nothing (text, colour)")
frame('Another Track', '8A', mt=0)               # (MASTER TEMPO off first: the switch resets the shift)
poke(c, VARS + V['SHIFT'], 4)
frame('Another Track', '8A', mode=7, mt=0, tempo=650, col=7)
check(c.peek32(VARS + V['SHIFT']) == 4 and rd16(c, S['KEY_TXT'], 3) == '8A\0' and colour() == 7,
      "another screen: nothing written (text, colour)")
k_, d_ = fader_model(speed_of(650), 0)
check(d_ != 0 and c.peek32(VARS + V['TOT']) == (((4 + k_) & 0xff) | ((d_ & 0xff) << 8)),
      f"... but the total kept for the row: {c.peek32(VARS + V['TOT']):#x}")

# ---------------------------------------------------------------- 6 the load hook
print("[6] the load hook")
LPREV = [p for a, p, n in S['HOOKS'] if n == 'ks_load'][0]
for kind, reset in ((0x11, True), (0x10, False), (0x12, False)):
    c = cpu()
    seen = []
    c.stubs[LPREV] = lambda cpu_: seen.append(cpu_.r[15])
    c.r[15] = 0x0fff0000
    poke(c, c.r[15] + S['LOAD_KIND_AT'], kind)
    poke(c, VARS + V['SHIFT'], 5)
    c.call(S['ks_load'], max_steps=200)
    check(seen == [0x0fff0000], f"kind {kind:#x}: on to the previous hook with the frame as entered")
    check(c.peek32(VARS + V['SHIFT']) == (0 if reset else 5), f"kind {kind:#x}: shift {'reset' if reset else 'kept'}")

# ---------------------------------------------------------------- 7 the key mapper wrapper
print("[7] the key mapper wrapper (the long press in panel calls = MENU -> UTILITY; pulses in ms on P_TICK)")
MAP = [p for a, p, n in S['HOOKS'] if n == 'ks_mapper'][0]
RAW, RAW_PF, PF_BIT = S['RAWKEYS'] + 0x55, S['RAWKEYS'] + S['PF_RAW'], S['PF_BIT']
V3, W3 = S['VARS3'], S['W3']
P_TICK, LONG_N, PULSE_MS, PULSE_CALLS = S['P_TICK'], S['LONG_N'], S['PULSE_MS'], S['PULSE_CALLS']
# LONG_N = the stock key state machine's stage-2 threshold + 1, read from the original app: the same tick
# the touch keys' long press (SHORTCUT, FILTER's "- EDIT") fires on
check(LONG_N == u32(O, S['TOUCH_STAGES'] + 4) + 1 == 167 and u32(O, 0x08db2150) == 0xa80d460c and
      u32(O, 0x08d53a9c) == 0x08db1f82 and u32(O, 0x08d50b10) == 0x08d537f6,
      f"LONG_N {LONG_N} = the touch keys' long-press stage (ROM threshold {u32(O, S['TOUCH_STAGES'] + 4)} + 1, "
      "FUN_08db1f82 via the key scan FUN_08d537f6)")
DBGKEY = S['DBGKEY']
M32 = 0xffffffff
check(P_TICK == 0x08cfbf5c and A[P_TICK - B:P_TICK - B + 20] == O[P_TICK - B:P_TICK - B + 20] and
      u32(O, 0x08d50b34) == P_TICK, "P_TICK = FUN_08cfbf5c (unchanged), the panel task's own key-hold clock")
check(DBGKEY == 0x0e709f30 and u32(O, 0x08b2ac10) == DBGKEY and u32(O, 0x08d51ae0) == 0x08b2abd2 and
      A[0x08d51a56 - B:0x08d51a82 - B] == O[0x08d51a56 - B:0x08d51a82 - B],
      "DBGKEY = the word the stock mapper's early-out tests (FUN_08b2abd2 -> 0x0e709f30, its head unchanged)")


class Clock:
    """the scripted ms clock P_TICK returns: one reading per mapper call (the call's time), the 32-bit word"""
    def __init__(self, t=0):
        self.t = t
        self.reads = 0

    def tick(self, c):
        self.reads += 1
        c.r[0] = int(self.t) & M32
        for k in range(1, 8):                 # a real call leaves r1..r7 changed
            c.r[k] = 0xdead0000 | k


def mapper_cpu(mode=1, t=0):
    c = cpu()
    log = []
    clk = Clock(t)
    c.stubs[MAP] = lambda cpu_: (log.append('map'), [cpu_.r.__setitem__(k, 0xbeef0000 | k) for k in range(8)])
    c.stubs[P_TICK] = lambda cpu_: (log.append('tick'), clk.tick(cpu_))
    poke(c, S['MODE_VAR'], mode)
    return c, log, clk


def tick(c, held, base=0x21, skip=False, console=False):
    """one mapper call: the stock mapper's result (the physical key in bit 4, PERFORM's byte clear) poked, ours runs.
    skip = the stock mapper's early-out (DBGKEY == 1, the debug console's virtual key down): the buffer left as the
    call before left it (console = the console's own MASTER TEMPO key written into it)"""
    c.poke32(DBGKEY, 1 if skip else 0)
    if skip:
        if console:
            c.wb(RAW, c.rb(RAW) | 0x04)
    else:
        c.wb(RAW, base | (0x04 if held else 0))
        c.wb(RAW_PF, 0x10)
    c.steps = 0
    for k in range(8, 15):
        c.r[k] = 0x5a5a0000 | k
    c.call(S['ks_mapper'], max_steps=600)
    keep = all(c.r[k] == 0x5a5a0000 | k for k in range(8, 15))
    return c.rb(RAW), c.rb(RAW_PF), keep


class Model:
    """ks_mapper's rule: the long press on the LONG_N-th held call (calls of the early-out not counted), a pulse's
    bit set from its first call until a call that is its PULSE_CALLS-th or later and PULSE_MS or more after its first"""
    def __init__(self, mode):
        self.mode, self.hold, self.long, self.t0, self.view, self.cnt, self.lcalls = mode, 0, 0, 0, 0, 0, 0
        self.p = {'mt': [0, 0], 'pf': [0, 0]}
        self.buf = [False, False]           # the two bits as the call before left them in the buffer (MT, PERFORM)

    def step(self, now, held, skip=False, console=False):
        """skip = the stock mapper's early-out: no physical key read, the buffer's bits kept (+ the console's key)"""
        self.cnt += 1
        opn = False
        if skip:
            pass
        elif held:
            if not self.hold:
                self.t0 = now
            self.hold += 1
            if not self.long and self.hold >= LONG_N:
                self.long, self.lcalls, opn = 1, self.hold, True
        elif self.hold:
            self.hold, was, self.long = 0, self.long, 0
            if not was:
                self.p['mt'] = [1, now]
        if opn:
            self.view = 1
            if self.mode != 7:
                self.p['pf'] = [1, now]
        out = []
        for k in ('pf', 'mt'):
            n, t = self.p[k]
            if n:
                self.p[k] = [0 if n >= PULSE_CALLS and (now - t) & M32 >= PULSE_MS else n + 1, t]
            out.append(bool(n))
        if skip:
            out = [out[0] or self.buf[1], out[1] or self.buf[0] or console]
        self.buf = [out[1], out[0]]
        return out[1], out[0]


def run(mode, script, t=0x075bcd15, setup=None):
    """script = [(ms since the start, held[, skip[, console]])]: the emulated calls against the model, every call;
    returns the calls as (time, MASTER TEMPO bit to the stock, PERFORM's bit) plus the cpu"""
    c, log, clk = mapper_cpu(mode, t)
    if setup:
        setup(c)
    m = Model(mode)
    calls, bad = [], []
    for i, (ms, held, *sk) in enumerate(script):
        skip, console = (list(sk) + [False, False])[:2]
        clk.t = t + ms
        n0 = len(log)
        raw, pfb, keep = tick(c, held, skip=skip, console=console)
        mt, pfo = bool(raw & 0x04), bool(pfb & PF_BIT)
        wmt, wpf = m.step(int(t + ms) & M32, held, skip, console)
        if (mt, pfo) != (wmt, wpf) or log[n0:] != ['map', 'tick'] or not keep or raw & ~0x04 != 0x21 or \
                pfb & ~PF_BIT != 0x10 or c.peek32(VARS + V['VIEW']) != m.view:
            bad.append((i, ms, held, mt, wmt, pfo, wpf, log[n0:], keep))
        calls.append((ms, mt, pfo))
    check(not bad, f"mode {mode}, {len(script)} calls from {t:#x}: each call = the model (the mapper, then P_TICK once; "
                   f"r8..r14 kept): {bad[:3]}")
    check(c.peek32(V3 + W3['CNT']) == len(script) and c.peek32(V3 + W3['HOLD']) == m.hold and
          c.peek32(V3 + W3['LCALLS']) == m.lcalls, f"mode {mode}: calls {c.peek32(V3 + W3['CNT'])} counted, held "
          f"{c.peek32(V3 + W3['HOLD'])}, long after {c.peek32(V3 + W3['LCALLS'])} calls (model {m.lcalls})")
    return calls, c


def press(rate, held_ms, after_ms=300, jitter=0):
    """calls at `rate` a second: held from 0 for held_ms (the calls before held_ms), then released for after_ms"""
    per = 1000.0 / rate
    n = int(round((held_ms + after_ms) / per))
    out = []
    for k in range(n):
        ms = int(k * per + (jitter * ((k * 7919) % 5 - 2) / 4 if k else 0))     # +-jitter/2: still monotonic
        out.append((ms, k * per < held_ms))
    return out


def spans(calls, idx):
    """the runs of calls with the bit at idx set: [(first call no., calls, ms from its first call to the first call
    after it without the bit)]"""
    out, i = [], 0
    while i < len(calls):
        if calls[i][idx]:
            j = i
            while j < len(calls) and calls[j][idx]:
                j += 1
            out.append((i, j - i, calls[j][0] - calls[i][0] if j < len(calls) else None))
            i = j
        else:
            i += 1
    return out


def pulse_ok(sp, per):
    """one pulse: at least PULSE_CALLS calls and PULSE_MS shown, and no longer than its rule needs (its last call less
    than PULSE_MS + one period after its first, the next call one period later; +1 for the whole-ms clock)"""
    return len(sp) == 1 and sp[0][1] >= PULSE_CALLS and sp[0][2] is not None and \
        PULSE_MS <= sp[0][2] < PULSE_MS + 2 * per + 1


# the on-screen MASTER TEMPO button (our touch) holds the bit, the physical key not involved
for owner, pressed, inj, bit in ((1, 4, 0, True), (1, 1, 1, True), (1, 3, 1, True), (0, 4, 1, False),
                                 (1, 2, 0, False), (2, 4, 0, False), (1, 0, 0, False)):
    c, log, clk = mapper_cpu()
    poke(c, VARS + V['OWNER'], owner)
    poke(c, VARS + V['PRESSED'], pressed)
    poke(c, VARS2 + S['W']['MTINJ'], inj)
    raw, pfb, keep = tick(c, False)
    check(log == ['map', 'tick'] and keep, "the mapper itself runs first, then P_TICK; r8..r14 kept")
    check(raw == (0x25 if bit else 0x21) and pfb == 0x10, f"owner {owner} pressed {pressed} inject {inj}: raw byte {raw:#x}")

fire = {}
for rate in (100, 265, 1000):
    per = 1000.0 / rate
    # a short press (200 ms), and one call short of a long press: hidden while held, the toggle pulsed at its release
    for held_ms in (5 * per - 0.5, (LONG_N - 1) * per - 0.5):          # 5 calls, one call short of the long press
        calls, c = run(1, press(rate, held_ms))
        mt, pf = spans(calls, 1), spans(calls, 2)
        nheld = sum(1 for k in range(len(calls)) if k * per < held_ms)
        check(pulse_ok(mt, per) and mt[0][0] == nheld and not pf and c.peek32(VARS + V['VIEW']) == 0 and
              c.peek32(V3 + W3['LONG']) == 0, f"{rate}/s, held {held_ms:g} ms ({nheld} calls): no long; MASTER TEMPO "
              f"pulsed from the release: {mt} (calls, ms shown)")
    # a long press on the main screen, held 3 x LONG_N calls: the KEY SHIFT view on the LONG_N-th held call, PERFORM's
    # key pulsed, no toggle
    calls, c = run(1, press(rate, 3 * LONG_N * per))
    pf, mt = spans(calls, 2), spans(calls, 1)
    k_fire = pf[0][0] if pf else None
    fire[rate] = calls[k_fire][0] if pf else None
    check(pf and k_fire == LONG_N - 1 and pulse_ok(pf, per) and not mt and
          c.peek32(VARS + V['VIEW']) == 1 and c.peek32(V3 + W3['LCALLS']) == k_fire + 1,
          f"{rate}/s long press: fired at {fire[rate]} ms (call {k_fire}; LONG_N {LONG_N}), PERFORM's key {pf}, "
          f"no MASTER TEMPO pulse {mt}, calls to the long press {c.peek32(V3 + W3['LCALLS'])}")
    # the same with an uneven panel rate (+-1 period of jitter)
    calls, c = run(1, press(rate, 2 * LONG_N * per, jitter=per))
    pf = spans(calls, 2)
    check(pf and pf[0][0] == LONG_N - 1 and pulse_ok(pf, 2 * per),
          f"{rate}/s with jitter: long at {calls[pf[0][0]][0] if pf else None} ms, PERFORM's key {pf}")
    # from browse: the same; already in PERFORM: only the view
    calls, c = run(2, press(rate, (LONG_N + 50) * per))
    check(len(spans(calls, 2)) == 1 and c.peek32(VARS + V['VIEW']) == 1 and not spans(calls, 1), f"{rate}/s long in browse")
    calls, c = run(7, press(rate, (LONG_N + 50) * per))
    check(not spans(calls, 2) and not spans(calls, 1) and c.peek32(VARS + V['VIEW']) == 1 and
          c.peek32(V3 + W3['OPEN']) == 0, f"{rate}/s long in PERFORM: the view only")
check(all(fire[r] is not None and abs(fire[r] - (LONG_N - 1) * 1000.0 / r) <= 1 for r in fire),
      f"the long press counts calls, as the touch keys: {fire} ms at 100 / 265 / 1000 calls a second "
      f"(the {LONG_N}th held call each)")
# the clock's wrap (2^32 ms) inside a press and a pulse
calls, c = run(1, press(100, (LONG_N + 50) * 10), t=M32 - 600)
check(spans(calls, 2) and spans(calls, 2)[0][0] == LONG_N - 1, "long press across the ms clock's wrap: its LONG_N-th call")
calls, c = run(1, press(1000, 150, 200), t=M32 - 170)
check(pulse_ok(spans(calls, 1), 1.0), f"a pulse across the wrap: {spans(calls, 1)}")
# a stalled panel task (500 ms between calls after the release): the bit still on PULSE_CALLS calls
calls, c = run(1, [(0, True), (10, True)] + [(20 + 500 * k, False) for k in range(PULSE_CALLS + 2)])
check(spans(calls, 1) == [(2, PULSE_CALLS, 500 * PULSE_CALLS)], f"stalled calls: MASTER TEMPO on {PULSE_CALLS} calls: "
      f"{spans(calls, 1)}")
# calls faster than the clock (10 000 a second: ten per ms); a short press (one call short of the long press)
calls, c = run(1, [(k // 10, k < (LONG_N - 1) // 10 * 10) for k in range(10 * (30 + PULSE_MS + 50))])   # released on a whole ms
check(pulse_ok(spans(calls, 1), 0.1) and spans(calls, 1)[0][1] == PULSE_MS * 10 + 1,
      f"10000/s: MASTER TEMPO {spans(calls, 1)}")
# two short presses: two pulses, two toggles
calls, c = run(1, press(100, 150, 200) + [(t + 350, h) for t, h in press(100, 150, 200)])
check(len(spans(calls, 1)) == 2 and all(pulse_ok([s], 10.0) for s in spans(calls, 1)), f"two short presses: {spans(calls, 1)}")


# the stock mapper's early-out (DBGKEY == 1: the debug console's virtual key down): the buffer keeps the
# call before's bits, ours included - our pulse must not be read back as a press (it would toggle once per
# pulse for as long as the word stayed 1); the console's own key goes to the stock
def rises(calls, idx):
    n, prev = 0, False
    for x in calls:
        n += x[idx] and not prev
        prev = x[idx]
    return n


def seq(rate, parts):
    """parts = [(ms, held, skip[, console])] -> calls at `rate` a second, each part's flags on its calls"""
    per, out, t0 = 1000.0 / rate, [], 0.0
    k = 0
    for dur, *flags in parts:
        while k * per < t0 + dur:
            out.append((int(k * per), *flags))
            k += 1
        t0 += dur
    return out


for rate in (100, 265, 1000):
    per = 1000.0 / rate
    # a short press, the early-out from 2 calls after its release (inside the pulse) for 2 s: one toggle
    calls, c = run(1, seq(rate, [(5 * per, True, False), (2 * per, False, False), (2000, False, True), (400, False, False)]))
    check(rises(calls, 1) == 1 and not spans(calls, 2) and c.peek32(VARS + V['VIEW']) == 0 and
          c.peek32(V3 + W3['HOLD']) == 0 and c.peek32(V3 + W3['PULSE']) == 0,
          f"{rate}/s early-out inside the pulse: MASTER TEMPO raised {rises(calls, 1)} time(s) (one toggle)")
    # the early-out after the pulse: no more toggles
    calls, c = run(1, seq(rate, [(5 * per, True, False), (PULSE_MS + 3 * per, False, False), (2000, False, True),
                                 (400, False, False)]))
    check(rises(calls, 1) == 1 and len(spans(calls, 1)) == 1, f"{rate}/s early-out after the pulse: one toggle")
    # a long press with the early-out from inside PERFORM's pulse, the key held through it, released after: one open
    calls, c = run(1, seq(rate, [(LONG_N * per, True, False), (1000, True, True), (300, True, False),
                                 (300, False, False)]))
    check(rises(calls, 2) == 1 and rises(calls, 1) == 0 and c.peek32(VARS + V['VIEW']) == 1 and
          c.peek32(V3 + W3['HOLD']) == 0 and c.peek32(V3 + W3['LONG']) == 0,
          f"{rate}/s early-out inside PERFORM's pulse: one open, no toggle")
    # held into the early-out: HOLD / T0 kept through it, no long press inside it (its calls not counted, as the
    # touch keys' key scan does not run then either), the long press on the LONG_N-th normal held call after it
    scr = seq(rate, [((LONG_N // 2) * per, True, False), (1200, True, True), (LONG_N * per, True, False),
                     (200, False, False)])
    calls, c = run(1, scr)
    pf = spans(calls, 2)
    n, want = 0, None
    for i, (ms, held, skip) in enumerate(scr):
        if held and not skip:
            n += 1
            if n == LONG_N:
                want = i
                break
    check(len(pf) == 1 and pf[0][0] == want and rises(calls, 1) == 0,
          f"{rate}/s held through the early-out: the long press on the {LONG_N}th normal held call (call {want}): "
          f"{pf[0][0] if pf else None}, no toggle")
    # pressed during the early-out only (not seen), then a short (5 calls) press after it: one toggle, at that release
    calls, c = run(1, seq(rate, [(50, False, False), (500, True, True), (5 * per, True, False), (300, False, False)]))
    mt = spans(calls, 1)
    check(len(mt) == 1 and calls[mt[0][0]][0] >= 550 + 5 * per - 1 and pulse_ok(mt, per), f"{rate}/s pressed inside the early-out: "
          f"read after it, one toggle at the release {mt}")
    # the console's own MASTER TEMPO key during the early-out: to the stock as it is (one rise), nothing of ours
    calls, c = run(1, seq(rate, [(50, False, False), (300, False, True, True), (300, False, False)]))
    check(rises(calls, 1) == 1 and c.peek32(V3 + W3['HOLD']) == 0 and c.peek32(V3 + W3['PULSE']) == 0 and
          not spans(calls, 2), f"{rate}/s the console's MASTER TEMPO key: the stock's own (one rise), no pulse of ours")
# T0 kept through the early-out (the press time of the first held call)
c, log, clk = mapper_cpu(1, 5000)
tick(c, True)
t0 = c.peek32(V3 + W3['T0'])
for k in range(1, 50):
    clk.t = 5000 + 10 * k
    tick(c, True, skip=True)
check(t0 == 5000 and c.peek32(V3 + W3['T0']) == 5000 and c.peek32(V3 + W3['HOLD']) == 1 and
      c.peek32(V3 + W3['CNT']) == 50 and c.peek32(V3 + W3['LONG']) == 0,
      "the early-out keeps HOLD / T0 (no long press inside it), every call counted")

# ---------------------------------------------------------------- 8 the touch handler without a track
print("[8] ks_touch: no track = pressed look only")
PST = 0x0b6c4264


def ks_touch(pstate, x, y, shift):
    c = CPU(bytearray(O))
    c.r[15] = 0x0fff0000
    prev = []
    c.stubs[S['TOUCH_PREV'] & 0x1fffffff] = lambda cc: prev.append(1)
    c.poke32(S['MODE_VAR'], 7); c.poke32(PST, pstate); c.poke32(0x0c0e75bc, 0x1e)
    c.poke32(VARS + V['VIEW'], 1); c.poke32(VARS + V['OWNER'], 0); c.poke32(VARS + V['PRESSED'], 0)
    c.poke32(VARS + V['SHIFT'], shift & 0xffffffff)
    c.call(S['ks_touch'], args=(1, x, y, 0), max_steps=5000)
    sh = c.peek32(VARS + V['SHIFT']); sh = sh - (1 << 32) if sh >> 31 else sh
    return sh, c.peek32(VARS + V['PRESSED']), c.peek32(0x0c0e75bc), prev


for name, x, code in (("'-'", 150, 1), ("RESET", 366, 2), ("'+'", 560, 3)):
    for shift in (-12, -3, 0, 5, 12):
        sh, pr, reg, prev = ks_touch(0, x, 264, shift)
        check(sh == shift and pr == code and reg == 0x1d and not prev,
              f"{name} no track, shift {shift}: shift {sh} pressed {pr} region {reg:#x}")
        sh, pr, reg, prev = ks_touch(3, x, 264, shift)
        want = {1: max(shift - 1, -12), 2: 0, 3: min(shift + 1, 12)}[code]
        check(sh == want and pr == code and reg == 0x1d, f"{name} with a track, shift {shift}: {sh} want {want}")

# ---------------------------------------------------------------- 9 the SHIFT label
print("[9] the SHIFT label in the row labels' face")
lb = stream_px('label')
LW_, LH_ = ks_art.LBL_W, ks_art.LBL_H
hc_r = 0x08100000 + 44 * 0x170 - B
hw, hh = struct.unpack_from('<HH', A, hc_r + 4)
hc = struct.unpack_from(f'<{hw * hh}H', A, 0x08100000 + struct.unpack_from('<I', A, hc_r + 32)[0] - B)
check((len(lb), hw, hh) == (LW_ * LH_, 104, 63), "label 96 x 63, HOT CUE 0x170 104 x 63")
KEY = 0xf81f
check(all(lb[y * LW_ + x] == (0 if hc[y * hw + x] == KEY else hc[y * hw + x]) for y in range(LH_) for x in range(64, LW_)),
      "HOT CUE's connector line (columns 64..95) kept")
H_ink = [(x, y) for y in range(hh) for x in range(64) if hc[y * hw + x] != KEY]
pal = {hc[y * hw + x] for x, y in H_ink}
ink = [(x, y) for y in range(LH_) for x in range(64) if lb[y * LW_ + x] != 0]
check(ink and {y for _, y in ink} == set(range(27, 35)) == {y for _, y in H_ink} and
      max(x for x, _ in ink) == max(x for x, _ in H_ink) == 57, "SHIFT on HOT CUE's 8 text rows, ending at its right edge (57)")
check(ink and {lb[y * LW_ + x] for x, y in ink} <= pal and 0x6c33 in pal, "every SHIFT pixel one of HOT CUE's text colours")
glyph = lambda px, w, x0, x1: [[px[y * w + x] for x in range(x0, x1 + 1)] for y in range(27, 35)]
cols = sorted({x for x, _ in ink})
runs, x = [], cols[0] if cols else 0
for c_ in cols:
    if not runs or c_ != runs[-1][1] + 1:
        runs.append([c_, c_])
    else:
        runs[-1][1] = c_
check([b_ - a_ + 1 for a_, b_ in runs] == [7, 6, 2, 6, 7] and all(runs[k + 1][0] - runs[k][1] == 2 for k in range(4)),
      f"five letters 7 / 6 / 2 / 6 / 7 px, one empty column between them: {runs}")
if len(runs) == 5:
    S_, H_, I_, F_, T_ = (glyph(lb, LW_, a_, b_) for a_, b_ in runs)
    hH, hT, hE, hC = (glyph(hc, hw, a_, b_) for a_, b_ in ((14, 19), (28, 34), (52, 57), (37, 43)))
    k0 = lambda g_: [[0 if v == KEY else v for v in r] for r in g_]
    hH, hT, hE, hC = k0(hH), k0(hT), k0(hE), k0(hC)
    check(H_ == hH and T_ == hT, "H and T: HOT CUE's own pixels")
    check(F_[:5] == hE[:5] and all(r == hE[5][:2] + [0] * 4 for r in F_[5:]) and hE[5][2:] == [0] * 4,
          "F: HOT CUE's E without its bottom bar")
    check(all(r == [hH[0][0], hH[0][1]] for r in I_) and hH[0][0] == 0x6c33 and hH[0][1] not in (0, 0x6c33),
          "I: H's left stem, 2 px (the label colour + the face's edge)")
    check(S_[:3] == hC[:3] and S_[5:] == [r[::-1] for r in hC[2::-1]] and all(v in pal for r in S_[3:5] for v in r if v),
          "S: HOT CUE's C for the upper bowl, the C turned half round for the lower, the middle in the label palette")

print("[10] the shared tail (T4-5)")
SA = json.load(open(sys.argv[4] if len(sys.argv) > 4 else inp + '.syms.json'))     # (the Filter's, when the input is wd19)
FS0, FSZ = SA['SLOT'], SA['SLOT_SZ']
check(S['BUF8'] == FS0 == S['FL_SLOT'] and S['FL_SLOT_SZ'] == FSZ, f"BUF8 {S['BUF8']:#x} = the Filter's SLOT {FS0:#x}")
check(S['BUFEND'] <= S['AREA'], f"BUFEND {S['BUFEND']:#x} <= our AREA {S['AREA']:#x}")
check(S['SLOT_EXT'] == max(0, S['BUFEND'] - (FS0 + FSZ)), f"SLOT_EXT {S['SLOT_EXT']:#x}")
check(S['SLOT_EXT'] == 0 or FS0 + FSZ == B + len(A), "grown only when the Filter's SLOT is the input's tail")
check(not any(A[FS0 - B:FS0 + FSZ - B]) and len(A) >= FS0 + FSZ - B, "the input's SLOT: zeros")
check(not any(O[FS0 - B:max(S['BUFEND'], FS0 + FSZ) - B]), "the shared buffer incl. the extension: zeros in the file")
LOOKUP_HEAD = 0x08b29708
for i in range(S['KS0'], S['KSEND']):
    c = cpu()
    c.r[15] = 0x0fff0000
    c.writes = []
    c.call(LOOKUP_HEAD, [i], max_steps=60_000_000)
    gh = guard_hits(c)
    check(not gh, f"lookup {i:#x}: no write on the guard word at BUFEND {gh[:4]}")
    tgt = [hex(a) for a, n, _ in c.writes if FS0 <= a < GUARD]
    bufs = sorted([S['BUF8'], S['BUFL'], S['BUFM'], S['ROWBUF'], S['TMPBUF'], GUARD])
    spans = {(lo, hi) for lo, hi in zip(bufs, bufs[1:]) for a, n, _ in c.writes if lo <= a < hi}
    check(len(spans) <= 1, f"lookup {i:#x}: writes one buffer only {sorted(hex(lo) for lo, _ in spans)}")

print(f"{n_ok}/{n_ok + n_bad} checks passed")
print("RESULT:", "OK" if not n_bad else "FAIL")
sys.exit(1 if n_bad else 0)
