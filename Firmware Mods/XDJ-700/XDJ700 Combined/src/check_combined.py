"""Integration checks of the combined XDJ-700 build (make.sh): what no single project's test can see.

  1  stage overlaps: every byte a stage changes that an EARLIER stage had already changed must be one of the declared
     chain words (a literal / pool word that the later stage re-hooks, keeping the earlier hook as its continuation);
     the chain words come from owners.py, and check_owners.py runs the full ownership check
     over every stage of every variant (stages 19b .. 24 included)
  2  layout: image end below the moved LINK buffer, the colour clones in their moved RAM block (no pointer left at the
     stock places), the RGB far caves after the image, no code / data of one stage inside another stage's block; the
     overview drawer entry 0x08dbab58 stock before the MK2 markers stage (s14) and s14's own hook after it,
     stage 2 (full) built with HC4_OVERVIEW=0, its ids exactly its NZ compressed images
  3  image lookup (FUN_08b29708, the real chain: Filter screens -> Filter core -> Shortcut Screen -> colour hook -> BEAT
     JUMP RANGE -> Beat Jump -> 8 hot cues -> stock): all 1019 stock ids give the stock result (but the rekordbox
     button's 4, which the Shortcut Screen relabels, and the top bar's, which the Filter narrows), the 8 hot cues ids the
     8 hot cues build's images, the Beat Jump ids the Beat Jump build's images, the page-2 pads (8/16/32) and the page button the Beat Jump range
     build's, the Shortcut Screen ids its own build's images, the top bar and the Filter screens' ids the Filter build's
     (all unpacked by the lookups from their compressed streams), the SYNC ids 898..901 the INSTANT DOUBLES stage's
     (s15c) and the NEEDLE COUNTDOWN ids 0x900..0x90c the needle stage's (s15b), the main title bar ids 0x980..0x989
     (s15, column 2 of the bar-image table) the stock main bar of that colour as 688 x 30 in the font stage's slot (the
     stock main bars' own pixel memory, unchanged in the image), anything else 0; (option B) the list header
     bar ids 0x328 / 0x3e1..0x3f2 and the right-hand panel 0x3c2 as 688 x 30 / 360 x 246 (rows 0, 1, 2, 2, 2, 2, 3..) in
     the font stage's list / panel slots (nodes 67 / 31 at y 73), with the FILTER funnel shown the Filter's 688 x 30
     funnel bar in the font stage's reserve; the bar text: 30-row clip at y 73, the string 3 px up;
     the main title bar at y 73 too (the main panel 3 rows up, its nodes but the bar / the two icons 3 rows down, the
     main bar ids in option B's rows), the same text rule on every screen, the panel draws' origin getter literal stock
     (no dlg_y); the list's scrolling-text layer at the list panel's y 73 (FUN_08dbfd24's add #73); the
     rekordbox logo pictures 0x10e / 0x10f / 0x110 the REKORDBOX LOGO stage's (s15g): stock record,
     size and pixel memory, only the artwork pixels changed (the hexagon mark,
     "db" and the red letters pure white, the full ones 0xFFFF, no red left; background, key columns stock), the pinned
     sha256, still named by the start-up step table and nodes and the main panel's no-medium node
  4  touch chain (Filter screens -> Filter key -> Shortcut Screen -> arrows -> BEAT JUMP page -> Beat Jump wrapper -> 8 hot
     cues wrapper -> stock): the
     shortcut screen (UI mode 10) keeps the touches above the info bar, everything else goes on; BEAT JUMP mode keeps the
     pad row to itself, HOT CUE mode hands every touch to the 8 hot cues wrapper with its arguments intact, the toggle
     flips the mode
  5  perform refresh chain (the screen table in use: BEAT JUMP RANGE -> Beat Jump -> 8 hot cues -> stock; no stage from 17
     on writes the dead ROM table word 0x08e63804): node visibility in both modes (REC and
     the spare dash stay hidden in HOT CUE mode, the beat jump pads show only in BEAT JUMP mode, the 8 hot cue row only in
     HOT CUE mode); page 2 sets the 36 pad images to the 8/16/32 pads, 1/2/4 back; the row label nodes 141 / 142 show
     the label + page button in BEAT JUMP mode only
  6  MY SETTINGS (the real chained show hooks): LOAD, SAVE, BACKGROUND COLOR, [WAVEFORM COLOR], [PLAYHEAD POSITION],
     [PHASE METER TYPE]; (6b) WAVEFORM COLOR's options MONO / RGB / 3BAND (stick codes 1 / 3 / 4)
  7  UTILITY rows: VINYL BRAKE LENGTH first, QUANTIZE BEAT VALUE under LOAD LOCK, MONO WAVEFORM COLOR under it,
     then the hot cue rows (no BEAT JUMP RANGE row: the PERFORM screen's page button)
     (no SCREEN FRAME RATE row: 30 fps fixed)
  8  SHORTCUT wiring: the quick-setting tiles' variables (s17 TW, its OPTS table in the final app) and the PLAYHEAD
     tile's WS / wp_set are the Tweaks stages' own (s10 PMS, s01 AUTOLD, s11 QV, s12 WS / labels.wp_set)
  10 MONO: the 3 memset pool words -> s15h wrappers that tail-jump to the stock memset, nothing
     else points at the words; the two GRAD14 lookups (s04 / s07) and their literal = GRAD14 = pack(0, 4j, 8j); the blue
     look's tables stock in the final app = s15h's set 0; the beat state (T6-17) at its power-on values (LASTIDX
     0xffffffff, STEP 7, LASTPOS 0), the colour order table = s15h's SEQ; the record chain head = s15h's; the UTILITY row,
     its 11 values

usage: check_combined.py <stock app> <stages dir> <final app> <MK2 app> <8 hot cues app, or - without it> <beat jump app>
                         <shortcut screen app (its standalone build)> <beat jump range app (its standalone build)>
                         <filter app (its standalone build)>
"""
import sys, os, struct, json, glob, hashlib

TW_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'XDJ700 Tweaks', 'src')
sys.path.insert(0, TW_SRC)
from sh4emu import CPU  # noqa: E402

B = 0x08000000
STOCK = open(sys.argv[1], 'rb').read()
SD = sys.argv[2]
FINAL = open(sys.argv[3], 'rb').read()
HCAPP = None if sys.argv[5] == '-' else open(sys.argv[5], 'rb').read()   # '-': the variant without the 8 hot cues
BJAPP = open(sys.argv[6], 'rb').read()
SCAPP = open(sys.argv[7], 'rb').read()
RGAPP = open(sys.argv[8], 'rb').read()
RGSA = json.load(open(sys.argv[8] + '.syms.json'))   # the Beat Jump project's own range build
FLAPP = open(sys.argv[9], 'rb').read()             # the Filter project's own build (stages A + B on the stock app)
FB = json.load(open(sys.argv[3] + '.syms.json'))   # the final stage: the Filter's screens
STAGES = sorted(glob.glob(os.path.join(SD, 's[0-9][0-9]*_*.bin')))   # s01_ .. s03_, s03b_, s04_ ..
SY = {os.path.basename(p).split('_')[0]: json.load(open(p + '.syms.json')) for p in STAGES if os.path.exists(p + '.syms.json')}
HC, BJ, RG = SY.get('s02'), SY['s03'], SY['s03b']   # HC None: built without the 8 hot cues stage
AR = SY['s03c']                                    # the Beat Jump's main-screen arrows (stage 3c)
SC, FA = SY['s17'], SY['s18']                      # the Shortcut Screen, the Filter's core
NC, ID = SY['s15b'], SY['s15c']                    # NEEDLE COUNTDOWN, INSTANT DOUBLES (Tweaks 8 / 9)
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
LOOKUP_FN, TOUCH_LIT, TOUCH_FN, MODETAB_PTR, REFRESH_FN = 0x08b29708, 0x08d5278c, 0x08dd0128, 0x08e63804, 0x08dc217e
POOL_SHOW, POOL_PUSH, POOL_BUILD, SHOW, STRCPY = 0x08b8afe8, 0x08b91828, 0x08b998d0, 0x08dcb850, 0x08dfb0c4
REC_PACK, REC_UNPACK = 0x08d69b92, 0x08d6a230
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
MYSET_LOAD, MYSET_LINK, MYSET_SAVE = (0x08d981e0, 0x08d98430), 0x08d9e3d4, 0x08d995a6
REGION_VAR, MODE_VAR, SCREEN_VAR, SLIP_FLAG, LOOP_VAR = 0x0c0e75bc, 0x0ba371d4, 0x0e735fbc, 0x0b6c3e4c, 0x0b6c3d4c
GETNODE, SETGROUP, SETIMAGE = 0x08db57b4, 0x08db5858, 0x08db580a
RGBBUF, RGBBUF_LEN = int(os.environ.get('RGB_RGBBUF', '0x09300000'), 0), 0xc0000
CLONE_BASE = int(os.environ.get('HOTCUE_CLONE_BASE', '0x093c0000'), 0)
CLONE_END = int(os.environ.get('HOTCUE_CLONE_END', '0x09400000'), 0)
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
total = fails = 0


def check(cond, msg, quiet=False):
    global total, fails
    total += 1
    if not cond:
        fails += 1
    if not cond or not quiet:
        print(("  ok   " if cond else "  FAIL ") + msg)


def ranges(offs):
    out = []
    for o in sorted(offs):
        if out and o == out[-1][1]:
            out[-1][1] = o + 1
        else:
            out.append([o, o + 1])
    return [(B + a, B + b) for a, b in out]


# ------------------------------------------------------------------------------------------------ 1 stage overlaps
print("[1] stage overlaps (bytes an earlier stage had already changed)")
names = ['stock'] + [os.path.basename(p)[:-4] for p in STAGES] + ['final']
datas = [STOCK] + [open(p, 'rb').read() for p in STAGES] + [FINAL]
owner = {}
over = []                                         # (stage, range, earlier owners)
for k in range(1, len(datas)):
    I, O = datas[k - 1], datas[k]
    n = min(len(I), len(O))
    ch = []
    for off in range(0, n, 256):
        if I[off:off + 256] != O[off:off + 256]:
            ch += [i for i in range(off, min(off + 256, n)) if I[i] != O[i]]
    ch += list(range(n, len(O)))
    hit = [o for o in ch if o in owner]
    for a, b in ranges(hit):
        over.append((names[k], a, b, sorted({owner[o] for o in range(a - B, b - B)})))
    for o in ch:
        owner[o] = names[k]
# declared chain words: (address, why)
colour_cont = [a for a in range(0x080f6000, 0x080fa000, 4) if u32(datas[1], a) == 0x08b29714]
detail_cont = [a for a in range(0x080f6000, 0x080fa000, 4) if u32(datas[1], a) == 0x08dc4140]
check(len(colour_cont) == 1, f"stage 1's accessor continuation literal {[hex(a) for a in colour_cont]}")
# the declared chain words live in owners.py (each with its ORDERED writer list, resolved from the
# images / syms); check_owners.py checks the writer order and every later stage (19b .. 24) too.  Here: the overlap
# check over stages 1..19, the reasons from owners.CHAIN.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import owners as _own  # noqa: E402
SHORT = {nm.split('_')[0]: i for i, nm in enumerate(names)}


class _Ctx:                                       # owners' resolvers on this script's stage list
    has = staticmethod(lambda n: n in SHORT)
    img = staticmethod(lambda n: datas[SHORT[n]])
    sy = staticmethod(lambda n: SY.get(n, {}))
    u32 = staticmethod(lambda n, a: u32(datas[SHORT[n]], a))


CHAIN = {}
for _res, _writers, _why in _own.CHAIN:
    for _w in _res(_Ctx):
        CHAIN.setdefault(_w, _why)
assert colour_cont[0] in CHAIN and detail_cont[0] in CHAIN
# + the declared owners.CROSS writes (writer over owner, its exact ranges): s15 over s03c, main node 56's y
XCROSS = []
for _wr, _ov, _res, _why, _cnt in _own.CROSS:
    if _wr in SHORT and _ov in SHORT:
        try:
            XCROSS.append((_wr, _ov, _res(_Ctx), _why))
        except Exception:
            pass
for st, a, b, prev in over:
    words = sorted(w for w in CHAIN if a < w + 4 and w < b)
    ok = all(any(w <= x < w + 4 for w in words) for x in range(a, b))
    xc = [why for wr, ov, rs, why in XCROSS if st.split('_')[0] == wr and all(p_.split('_')[0] == ov for p_ in prev) and
          all(any(lo <= x < hi for lo, hi in rs) for x in range(a, b))]
    check(ok or xc, f"{st}: {a:#010x}..{b:#010x} over {prev}: " +
          (CHAIN[words[0]] if ok else 'CROSS: ' + xc[0] if xc else 'NOT A CHAIN WORD'))

# ------------------------------------------------------------------------------------------------ 2 layout
print("[2] layout")
end = B + len(FINAL)
check(end <= RGBBUF, f"image end {end:#x} below the LINK RGB buffer {RGBBUF:#x}..{RGBBUF + RGBBUF_LEN:#x}")
check(RGBBUF + RGBBUF_LEN <= CLONE_BASE and CLONE_END <= 0x09400000,
      f"colour clones {CLONE_BASE:#x}..{CLONE_END:#x} between the LINK buffer and the RGB overview scratch 0x09400000")
cave1 = [u32(FINAL, a) for a in range(0x080f6000, 0x080fa000, 4)]
check(any(CLONE_BASE <= v < CLONE_END for v in cave1) and not any(0x09560000 <= v < 0x09600000 for v in cave1),
      "stage 1 tables point into the moved clone block, none at the stock place (0x09560000, the RGB PWV7 copy's)")
_lf = SY['s09'].get('LINK_FCAVE')   # the LINK stage's far page (db_pre / h433 / ov_rel / cc_wrap / fetchtag)
check(not any(u32(FINAL, a) == 0x09200000 for a in list(range(0x080fe200, 0x080fff00, 4)) +
              (list(range(_lf, _lf + 0x1000, 4)) if _lf else [])), "no LINK code literal left at 0x09200000")
check(_lf is None or (u32(FINAL, 0x080fe200) == 0x324b4e4c and all(_lf <= u32(FINAL, w) < _lf + 0x1000 for w in
      (0x08b7ab58, 0x08b9da44, 0x08d8f024)) and u16(FINAL, 0x08d8f7a2) == 0x2fd6),
      f"T4-9b hooks into the LINK far page {_lf and hex(_lf)} (DbCli 0x08b7ab58, 0x4b3 release 0x08b9da44, cache check 0x08d8f024, push r13 0x08d8f7a2)")
band3 = int(os.environ.get('RGB_BAND3', '0'), 0)
check(band3 >= 0x091bd788 and u16(FINAL, band3 + 0x1f00) == 0xe2ff, f"RGB far cave at {band3:#x} (findtag at +0x1f00)")
check(set(FINAL[0x080f43b4 - B:0x080f4400 - B]) == {0xff}, "padding before Beat Jump's cave untouched")
# the overview drawer FUN_08dbab58 has one owner, the MK2 markers stage (s14): its entry is stock in
# every stage before it, then the 12-byte entry patch to mk_ov with s14's own trampoline (mk_ovtramp) as the continuation;
# with the 8 hot cues stage (full) that stage must say HC4_OVERVIEW 0 (Combined's configuration, required, not tolerated)
OVE = 0x08dbab58
i14 = names.index('s14_markers')
M14 = SY['s14']
pre = [names[k] for k in range(1, i14) if datas[k][OVE - B:OVE + 12 - B] != STOCK[OVE - B:OVE + 12 - B]]
own = FINAL[OVE - B:OVE + 12 - B] == bytes.fromhex('01d02b4009000900') + struct.pack('<I', M14['labels']['mk_ov'])
hc4ov = '' if not HC else ', stage 2 HC4_OVERVIEW %s' % HC.get('HC4_OVERVIEW')
check(not pre and own and M14['chain']['ov'] == M14['labels']['mk_ovtramp'] and
      (not HC or (HC.get('HC4_OVERVIEW') == 0 and 'ov_markers' not in HC and 'MKTAB' not in HC)),
      f"overview drawer entry: stock before s14 {pre or 'yes'}, then s14's mk_ov {own} with its own trampoline{hc4ov}")

# ------------------------------------------------------------------------------------------------ 3 image lookup
print("[3] image lookup chain")


def cpu_for(img):
    c = CPU(bytearray(img))
    c.r[15] = 0x0fff0000
    c.ram.update({DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])})
    return c


CPUS = {}


def lookup(img, i, steps=400000):
    c = CPUS.get(id(img)) or CPUS.setdefault(id(img), cpu_for(img))
    c.r = [0] * 15 + [0x0fff0000]
    r = c.call(LOOKUP_FN, [i & 0xffffffff], max_steps=steps)
    if r == 0:
        return None
    w, h, pix = c.read(r + 4, 2), c.read(r + 6, 2), c.peek32(r + 12)
    return r, w, h, pix, bytes(c.rb(pix + k) for k in range(w * h * 2))


RB = SC['RB_IDS']
NAV = list(range(0x364, 0x378))                  # the top bar's buttons (the Filter narrows them; MENU + FILTER)
SYNC = list(range(ID['SYNC_ID0'], ID['SYNC_ID0'] + 4))   # SYNC: the MK2's "- INST.D." (INSTANT DOUBLES)
ROWS = [0x357, 0x3df, 0x3e0]                     # the UTILITY list background (the MK2's alternating rows) and
                                                 # its cursor / edit row cells (the MK2's 0x620 / 0x621)
CALLR = AR.get('LN_IDS', [])                     # the right CUE/LOOP CALL arrow ids: 72 x 78 with
                                                 # stock 0x16b's connector line below (Beat Jump 3c's ln_lookup)
BAR30 = SY['s15']['LIST_IDS'] + [SY['s15']['PANEL_ID']]   # (option B) checked below: 30-row versions
LOGO = SY['s15g']['IDS']                         # the rekordbox logo: checked below
SRCCOL = SY['s17b']['IDS']                       # the source buttons one row taller (rekordbox / LINK / USB): checked below
bad = [i for i in range(1019) if i not in RB + NAV + SYNC + ROWS + CALLR + BAR30 + LOGO + SRCCOL and
       lookup(STOCK, i)[1:] != lookup(FINAL, i)[1:]]
check(not bad and RB == [0x35c, 0x35d, 0x35e, 0x35f] and SYNC == [898, 899, 900, 901] and len(BAR30) == 20 and
      LOGO == [0x10e, 0x10f, 0x110] and sorted(SRCCOL) == list(range(0x358, 0x364)),
      f"all 1019 stock ids: the stock image (colour option off), but the rekordbox button's {RB} (the Shortcut Screen's "
      f"\"- SHORTCUT\"), the top bar's, SYNC's, the UTILITY rows', the right CALL arrow's, the 30-row bars', the rekordbox "
      f"logo's and the source buttons' 0x358..0x363 (one row taller); differing: {bad[:10]}")
# the rekordbox logo (start-up fade-in 0x10e / 0x10f / 0x110, the main screen without a
# medium 0x110): the REKORDBOX LOGO stage's pictures - stock record, size and pixel memory, white letters, the rest stock
import build_logo as BLOGO  # noqa: E402  (the stage's pinned constants: stock records / sha256, result sha256, columns)
S15G = open(os.path.join(SD, 's15g_logo.bin'), 'rb').read()
# the result sha256 pinned here too: an edit of build_logo.NEW_SHA alone must not move this check
# option B: the mark and every letter pure white
LOGO_SHA = {0x10e: '978c632891aa081dcd8b001af295c5692c0a3d587e88852218549a02597251e7',
            0x10f: '5af6670e0df82b289e63f9e24c0691237d4a66b958ce300c7d83815f3c191245',
            0x110: '9e7efa07ff0e4846c5cedbfc6c81760cfeda53b3b0a98bfb03ad00a90a8755c2'}
_c = lambda p: (p >> 11, (p >> 5) & 63, p & 31)
_red = lambda p: p not in (0, BLOGO.KEY) and _c(p)[1] <= 1 and _c(p)[0] >= 1
st110 = struct.unpack(f'<{BLOGO.W * BLOGO.H}H', lookup(STOCK, 0x110)[4])
letters = {k for k, p in enumerate(st110) if _red(p)}
# option B: the whole artwork (mark, "db", letters) changes, not only the red letters
art = {k for k, p in enumerate(st110) if p not in (0, BLOGO.KEY)}
full = {k for k in art if (_c(st110[k])[0] == 18 if k in letters else _c(st110[k])[1] == 51)}
_nonneutral = lambda p: p not in (0, BLOGO.KEY) and _c(p)[0] != _c(p)[2]      # every stock red letter pixel has r != b
bad, nchg = [], []
for i in LOGO:
    st, fi, sg = lookup(STOCK, i), lookup(FINAL, i), lookup(S15G, i)
    r = BLOGO.IMGDIR + 44 * i - B
    if fi is None or st is None or sg is None or fi[1:] != sg[1:] or fi[1:4] != st[1:4] or fi[4] == st[4] or \
            FINAL[r:r + 44] != STOCK[r:r + 44] or hashlib.sha256(FINAL[r:r + 44]).hexdigest() != BLOGO.STOCK[i][1] or \
            fi[1:4] != (BLOGO.W, BLOGO.H, BLOGO.STOCK[i][0]):
        bad.append((hex(i), 'record / lookup'))
        continue
    sp, fp = struct.unpack(f'<{BLOGO.W * BLOGO.H}H', st[4]), struct.unpack(f'<{BLOGO.W * BLOGO.H}H', fi[4])
    chg = {k for k in range(len(sp)) if sp[k] != fp[k]}
    nchg.append(len(chg))
    if not chg <= art or any(_nonneutral(p) for p in fp) or any(sp[k] != fp[k] for k in range(len(sp)) if k not in art) or \
            (i == 0x110 and not all(fp[k] == 0xffff for k in full)):     # (option B)
        bad.append((hex(i), 'pixels outside the artwork changed, red left, or a full 0x110 pixel not white'))
    if hashlib.sha256(fi[4]).hexdigest() != LOGO_SHA[i] or LOGO_SHA[i] != BLOGO.NEW_SHA[i] or \
            hashlib.sha256(st[4]).hexdigest() != BLOGO.STOCK[i][2]:
        bad.append((hex(i), 'sha256'))
check(not bad and len(letters) == 3610 and all(BLOGO.inside(k % BLOGO.W, BLOGO.LETTERS) for k in letters) and
      len(art) == 7133 and len(full) == 5285 and
      nchg == [6885, 7039, 7127] == SY['s15g']['CHANGED'] and SY['s15g'].get('OPTION') == 'B',
      f"rekordbox logo {[hex(i) for i in LOGO]}: the REKORDBOX LOGO stage's (s15g) pictures, option B: stock record / 400 x "
      f"88 / pixel memory, only the {len(art)} artwork pixels of the stock art (mark, \"db\", {len(letters)} red letter "
      f"pixels) changed ({nchg} per picture: pure white, the {len(full)} full ones 0xFFFF, no red left; background, key "
      f"columns stock), sha256 the pinned ones {bad}")
_st = [struct.unpack_from('<HHHHI', FINAL, 0x08e63ac0 + 12 * k - B) for k in range(6)]
check([s_[:2] for s_ in _st] == [(2, 0x10b), (2, 0x10c), (2, 0x10d), (3, 0x10e), (3, 0x10f), (3, 0x110)] and
      [s_[2:] for s_ in _st[3:]] == [(202, 230, 100), (202, 230, 100), (202, 230, 1400)] and
      FINAL[0x08e63ac0 - B:0x08e63ac0 + 72 - B] == STOCK[0x08e63ac0 - B:0x08e63ac0 + 72 - B] and
      FINAL[0x08e7aaa0 - B:0x08e7aaa0 + 24 - B] == STOCK[0x08e7aaa0 - B:0x08e7aaa0 + 24 - B] and
      struct.unpack_from('<H', FINAL, 0x08e7aaa0 + 12 - B)[0] == 0x10e and
      struct.unpack_from('<HH', FINAL, 0x08e3bc34 + 8 - B)[0] == 70 and
      struct.unpack_from('<H', FINAL, 0x08e3bc34 + 12 - B)[0] == 0x110,
      "the start-up step table 0x08e63ac0 (node 3 fades 0x10e / 0x10f / 0x110 at (202,230), 100 / 100 / 1400 ms; stock), its "
      "rekordbox node 0x08e7aaa0 (0x10e, stock) and the main panel's no-medium node 0x08e3bc34 (x 70, 0x110) still name the "
      "logo pictures")
S15E = open(os.path.join(SD, 's15e_rows.bin'), 'rb').read()
bad = [i for i in ROWS if lookup(S15E, i)[1:] != lookup(FINAL, i)[1:] or lookup(FINAL, i)[1:] == lookup(STOCK, i)[1:]]
check(not bad, f"UTILITY list background {ROWS[0]:#x} + cursor / edit cells {ROWS[1]:#x} / {ROWS[2]:#x}: the UTILITY ROWS "
      f"stage's (the MK2's) {bad}")
bad = []
for i in CALLR:
    st, fi, ln = lookup(STOCK, i), lookup(FINAL, i), lookup(STOCK, AR['LN_LINE_IMG'])
    if fi is None or st is None or fi[1:3] != (st[1], st[2] + ln[2]) or fi[4] != st[4] + ln[4] or fi[3] != AR['LN_SLOT']:
        bad.append(i)
check(len(CALLR) == 6 and not bad and AR['LN_SLOT'] % 32 == 0 and B + len(FINAL) <= AR['LN_SLOT'] and
      RG['SLOT'] + RG['SLOT_SZ'] <= AR['LN_SLOT'] and AR['LN_SLOT'] + AR['LN_SZ'] <= 0x09520000,
      f"right CUE/LOOP CALL arrow ids {[hex(i) for i in CALLR]}: the stock arrow over the stock connector line "
      f"{AR['LN_LINE_IMG']:#x} in its own RAM slot {AR['LN_SLOT']:#x} (free, above the page stage's, below 0x09520000) {bad}")
S15C = open(os.path.join(SD, 's15c_instd.bin'), 'rb').read()
S15B = open(os.path.join(SD, 's15b_needle.bin'), 'rb').read()
bad = [i for i in SYNC if lookup(S15C, i)[1:] != lookup(FINAL, i)[1:] or lookup(FINAL, i)[1:] == lookup(STOCK, i)[1:]]
check(not bad, f"SYNC ids {SYNC[0]}..{SYNC[-1]}: the INSTANT DOUBLES stage's MK2 images {bad}")
nc_ids = range(NC['ID0'], NC['ID0'] + len(NC['PIX']))
bad = [i for i in nc_ids if lookup(S15B, i) is None or lookup(S15B, i)[1:] != lookup(FINAL, i)[1:]]
check(not bad and SC['CMAX'] <= nc_ids.start and nc_ids.stop <= FB['IMG0'],
      f"NEEDLE COUNTDOWN ids {nc_ids.start:#x}..{nc_ids.stop - 1:#x}: the needle stage's images {bad}")
bad = [i for i in NAV if lookup(FLAPP, i)[1:3] + lookup(FLAPP, i)[4:] != lookup(FINAL, i)[1:3] + lookup(FINAL, i)[4:]]
check(not bad, f"the top bar's ids {NAV[0]:#x}..{NAV[-1]:#x}: the Filter build's (narrowed, the FILTER key) {bad}")
S17 = open(os.path.join(SD, 's17_shortcut.bin'), 'rb').read()
S17B = open(os.path.join(SD, 's17b_srccol.bin'), 'rb').read()
bad = [i for i in RB if lookup(SCAPP, i)[1:] != lookup(S17, i)[1:]]
check(not bad, f"the rekordbox button's 4 ids: the Shortcut Screen stage's images = the Shortcut Screen build's {bad}")
bad = [i for i in SRCCOL if lookup(S17B, i)[1:] != lookup(FINAL, i)[1:] or lookup(S17B, i)[1:4] != lookup(STOCK, i)[1:4]]
check(not bad, f"the source buttons' 12 ids: the source buttons stage's (s17b) images, stock size and pixel memory {bad}")
if HC:
    check(HC['CMAX'] - 1019 == HC['NZ'] == 64, f"8 hot cues ids: exactly its NZ = {HC['NZ']} compressed images, no overview "
          f"marker images (HC4_OVERVIEW=0, T4-3): CMAX {HC['CMAX']:#x}")
    hc_ids = range(1019, HC['CMAX'])
    bad = [i for i in hc_ids if lookup(HCAPP, i)[1:] != lookup(FINAL, i)[1:]]
    check(not bad, f"8 hot cues ids {hc_ids.start}..{hc_ids.stop - 1}: the 8 hot cues build's images {bad[:10]}")
bj_ids = range(BJ['FIRST'], BJ['CMAX'])
bad = [i for i in bj_ids if lookup(BJAPP, i - BJ['FIRST'] + 1019)[1:3] + lookup(BJAPP, i - BJ['FIRST'] + 1019)[4:]
       != lookup(FINAL, i)[1:3] + lookup(FINAL, i)[4:]]
check(not bad and BJ['FIRST'] == (HC['CMAX'] if HC else 1019), f"Beat Jump ids {bj_ids.start}..{bj_ids.stop - 1}: the Beat Jump build's images {bad[:10]}")
GN = 4 if RG.get('GATE') else 0                   # the GATE images after them (BJR_GATE=1)
rg_ids = range(RG['CMAX_M'], RG['CMAX_R'] - GN)
sa = lambda i: i - RG['CMAX_M'] + RGSA['CMAX_M']
bad = [i for i in rg_ids if lookup(RGAPP, sa(i))[1:3] + lookup(RGAPP, sa(i))[4:] != lookup(FINAL, i)[1:3] + lookup(FINAL, i)[4:]]
check(not bad and RG['CMAX_M'] == BJ['CMAX'] and len(rg_ids) == 34,
      f"BEAT JUMP RANGE ids {rg_ids.start}..{rg_ids.stop - 1}: the range build's page-2 pads + page button {bad[:10]}")
if GN:
    # the 4 GATE images (label node k x off / on; their art pixel for pixel in verify_range): each the label + page button
    # image of its node outside the button's 72 x 26 rectangle, the button inside it different from the page button's,
    # off != on
    bad = []
    (gpx, gpy), (gbw, gbh) = RG['PAGE_XY'], RG['PB_WH']
    for k, (lx, ly) in enumerate(RG['LABEL_POS']):
        pg = lookup(FINAL, RG['page_ids'][2 * k])
        gs = [lookup(FINAL, RG['gate_ids'][2 * k + on]) for on in (0, 1)]
        if pg is None or any(g is None or g[1:3] != pg[1:3] for g in gs):
            bad.append((k, 'record'))
            continue
        w, h, ox, oy = pg[1], pg[2], gpx - lx, gpy - ly
        inr = lambda x, y: ox <= x < ox + gbw and oy <= y < oy + gbh
        for on, g in enumerate(gs):
            px_ = lambda img, x, y: img[2 * (y * w + x):2 * (y * w + x) + 2]
            if any(px_(g[4], x, y) != px_(pg[4], x, y) for y in range(h) for x in range(w) if not inr(x, y)):
                bad.append((k, on, 'outside'))
            if all(px_(g[4], x, y) == px_(pg[4], x, y) for y in range(oy, oy + gbh) for x in range(ox, ox + gbw)):
                bad.append((k, on, 'inside = page button'))
        if gs[0][4] == gs[1][4]:
            bad.append((k, 'off = on'))
    check(not bad and RG['gate_ids'] == list(range(RG['CMAX_R'] - 4, RG['CMAX_R'])),
          f"GATE ids {RG['gate_ids']}: the label nodes' page images with the GATE button (off / on) in the page button's "
          f"{gbw}x{gbh} place {bad[:6]}")
# the page-2 pads unpack into the range stage's own RAM slot (above the arrows' slot, below 0x09520000), Beat Jump's into
# its buffer; back and forth gives each its own pixels
seq = [BJ['FIRST'] + 7, RG['CMAX_M'] + 7, BJ['FIRST'] + 7, RG['CMAX_M'] + 7]
got = [lookup(FINAL, i)[4] for i in seq]
check(got[0] == got[2] and got[1] == got[3] and got[0] != got[1] and RG['SLOT'] != BJ['SLOT'] and RG['SLOT_M'] == BJ['SLOT'] and
      B + len(FINAL) <= RG['SLOT'] and RG['SLOT'] + RG['SLOT_SZ'] <= 0x09520000,
      f"Beat Jump and BEAT JUMP page pads in turn: each id its own pixels, the page stage's slot {RG['SLOT']:#x} in free RAM")
ar_ids = range(AR['FIRST_A'], AR['CMAX_A'])
sa_ar = lambda i: i - AR['FIRST_A'] + RGSA['FIRST_A']
bad = [i for i in ar_ids if lookup(RGAPP, sa_ar(i), 20_000_000)[1:3] + lookup(RGAPP, sa_ar(i), 20_000_000)[4:]
       != lookup(FINAL, i, 20_000_000)[1:3] + lookup(FINAL, i, 20_000_000)[4:]]
check(not bad and AR['FIRST_A'] == RG['CMAX_R'] and len(ar_ids) == 8 and AR['SLOT_A'] != BJ['SLOT'] and
      (AR['SLOT_A'] + AR['SLOT_A_SZ'] <= RG['SLOT'] or RG['SLOT'] + RG['SLOT_SZ'] <= AR['SLOT_A']),
      f"main-screen arrows ids {ar_ids.start}..{ar_ids.stop - 1}: the Beat Jump build's images (own slot {AR['SLOT_A']:#x}) {bad[:10]}")
sc_ids = range(SC['IMG0'], SC['CMAX'])
bad = [i for i in sc_ids if lookup(SCAPP, i)[1:3] + lookup(SCAPP, i)[4:] != lookup(FINAL, i)[1:3] + lookup(FINAL, i)[4:]]
check(not bad, f"Shortcut Screen ids {sc_ids.start:#x}..{sc_ids.stop - 1:#x}: its own build's images (unpacked) {bad[:10]}")
fl_ids = range(FB['IMG0'], FB['CMAX'])
bad = [i for i in fl_ids if lookup(FLAPP, i, 50_000_000)[1:3] + lookup(FLAPP, i, 50_000_000)[4:]
       != lookup(FINAL, i, 50_000_000)[1:3] + lookup(FINAL, i, 50_000_000)[4:]]
check(not bad and SC['CMAX'] <= FB['IMG0'], f"Filter screens ids {fl_ids.start:#x}..{fl_ids.stop - 1:#x}: its own build's "
      f"images (unpacked) {bad[:10]}")
check(all(lookup(FINAL, i) is None for i in (-1, -500, AR['CMAX_A'], AR['CMAX_A'] + 1, SC['IMG0'] - 1, SC['CMAX'], FB['CMAX'],
                                             nc_ids.start - 1, nc_ids.stop, 4000)), "other ids rejected (r0 = 0)")
# MAIN TITLE BAR 30 rows (Tweaks font stage, s15): column 2 of the bar-image table (data ROM
# 0x08e61e04, read only by the main refresh for main panel node 5) names the stage's ids MB_ID0..+9; through the whole
# chain each comes back 688 x 30 in the stage's slot, the stock main bar's rows MB_ROWS (option B's:
# 0, 1, 2, 2, 2, 2, 3..26). The slot is
# the pixel memory of the stock main bars 0x329..0x331 (nothing else reads them; written at run time only, so the
# 1019-id check above still sees them stock). A fresh interpreter: the composition writes into that memory.
MB = SY['s15']
MB_IDS = list(range(MB['MB_ID0'], MB['MB_ID0'] + MB['MB_NROW']))
cmb = cpu_for(FINAL)


def lookup_in(c, i):
    c.r = [0] * 15 + [0x0fff0000]
    r = c.call(LOOKUP_FN, [i & 0xffffffff], max_steps=2_000_000)
    if r == 0:
        return None
    w, h, pix = c.read(r + 4, 2), c.read(r + 6, 2), c.peek32(r + 12)
    return r, w, h, pix, bytes(c.rb(pix + k) for k in range(w * h * 2))


bad = []
for k in [0, 4, 9, 1, 2, 3, 5, 6, 7, 8, 4]:
    got, st = lookup_in(cmb, MB_IDS[k]), lookup(STOCK, MB['MB_STOCK'][k])
    want = b''.join(st[4][s * 1376:(s + 1) * 1376] for s in MB['MB_ROWS'])
    if got is None or got[1:4] != (688, 30, MB['MB_SLOT']) or got[4] != want:
        bad.append(hex(MB_IDS[k]))
tabw = lambda b_, k, j: u16(b_, MB['MB_TAB'] + 12 * k + 2 * j)
s1lo = 0x08100000 + u32(STOCK, 0x08100000 + 44 * 0x329 + 32)
check(not bad and MB['MB_ROWS'] == [0, 1, 2, 2, 2, 2] + list(range(3, 27)) and
      [tabw(FINAL, k, 2) for k in range(10)] == MB_IDS and [tabw(STOCK, k, 2) for k in range(10)] == MB['MB_STOCK'] and
      all(tabw(FINAL, k, j) == tabw(STOCK, k, j) for k in range(10) for j in (0, 1, 3, 4, 5)) and
      MB['MB_SET1'] == [s1lo, s1lo + 9 * 688 * 27 * 2] and MB['MB_SLOT'] % 32 == 0 and
      s1lo <= MB['MB_SLOT'] and MB['MB_SLOT'] + MB['MB_SZ'] <= MB['MB_SET1'][1] and
      FINAL[s1lo - B:MB['MB_SET1'][1] - B] == STOCK[s1lo - B:MB['MB_SET1'][1] - B] and
      nc_ids.stop <= MB_IDS[0] and MB_IDS[-1] < FB['IMG0'] and lookup(FINAL, MB_IDS[-1] + 1) is None and
      lookup(FINAL, MB_IDS[0] - 1) is None,
      f"main title bar ids {MB_IDS[0]:#x}..{MB_IDS[-1]:#x}: column 2 of the bar-image table, 688 x 30 in the slot "
      f"{MB['MB_SLOT']:#x} (the stock main bars' pixels, unchanged in the image), the stock rows 0, 1, 2, 2, 2, 2, 3..26 {bad}")
# its text: every bar box (y 78, h 24: the main title / key / "Not Loaded." as the main refresh sets them
# at run time - x only -, the list header, the right-hand header) gets the 30-row clip at y 73 and the string 3 px up, on every
# screen; y 81 (the former dlg_y header box) is a plain box (+2 / +3). The main refresh's box calls, FUN_08dc1426 and the
# screen-config read stay stock; the real draw-string chain of the final app gives exactly that
DM_VAR = 0x0ba39a64
draw_to = {u32(FINAL, a) for a in MB['DRAW_LITS']}
same = lambda a, n: FINAL[a - B:a + n - B] == STOCK[a - B:a + n - B]
cdr = cpu_for(FINAL)
drawn = []
cdr.stubs[MB['DRAW'] & 0x1fffffff] = lambda cc: (drawn.append(([cc.peek32(cc.r[15] + 4 * k) for k in range(7)],
                                                                tuple(cc.peek32(cc.peek32(cc.r[15] + 16) + 4 * k) for k in range(3)))),
                                                  cc.r.__setitem__(0, 0x77))
bad = []
for dm, x_, w_, by in ((2, 140, 488, 78), (2, 110, 518, 78), (2, 669, -146, 78), (2, 639, -116, 78), (2, 451, 309, 78),
                       (0, 140, 383, 78), (0, 140, 488, 78), (4, 669, -146, 78), (0x18, 110, 518, 78), (4, 451, 309, 78),
                       (2, 451, 309, 81), (4, 451, 309, 81), (2, 140, 488, 81), (0, 140, 383, 76)):
    drawn.clear()
    cdr.r = [0] * 15 + [0x0fff0000 - 28]
    cdr.poke32(0x0ff20000 + 0x20, MB['SLOT']); cdr.poke32(0x0ff20000 + 0x24, 3); cdr.poke32(DM_VAR, dm)
    cdr.poke32(0x0ff20100, x_ & 0xffffffff); cdr.poke32(0x0ff20104, by); cdr.poke32(0x0ff20108, 24 << 16 | w_ & 0xffff)
    for k, v in enumerate([0x0ba39ade, 0x1000b, 0x33, 0x44, 0x0ff20100, x_ + 3, by]):
        cdr.poke32(0x0fff0000 - 28 + 4 * k, v & 0xffffffff)
    cdr.call(next(iter(draw_to)), [0x09d35764, 0x0ff20000, 0x30000011, 7], max_steps=20000)
    want = ((x_ & 0xffffffff, 73, 30 << 16 | w_ & 0xffff), 75) if by == 78 else ((x_ & 0xffffffff, by - 2, 29 << 16 | w_ & 0xffff), by)
    if len(drawn) != 1 or (drawn[0][1], drawn[0][0][6]) != want:
        bad.append((dm, x_, w_, by, drawn[:1]))
check(len(draw_to) == 1 and not bad and all(k_ not in MB for k_ in ('MAIN_DMODE', 'MAIN_GAP', 'DLG')) and
      same(0x08dc4b0c, 0x56) and same(0x08dc4d04, 4) and same(0x08dc4d18, 8) and same(0x08dc1426, 0xe2) and same(0x08dc1534, 4) and
      same(0x08dc0fd4, 10) and same(0x08dc1214, 8) and same(0x08e397d8 + 12, 2) and same(0x08e3bbdc + 12, 2) and same(0x08e3bc08 + 12, 2),
      f"bar text (T5-9: the main title too, every screen): y 78 / h 24 boxes -> clip (x, 73, w, 30), the string at 75; y 81 / 76 "
      f"plain; the main refresh's box calls, FUN_08dc1426, the screen-config read stock {bad[:3]}")

# the panel draws' origin getter literal is stock in the final app (no dlg_y; no later stage hooks
# it): the right-hand panel's record (y 73) holds on every screen, its header on the main bar's rows 73..102
check(u32(FINAL, MB['PD'][0]) == u32(STOCK, MB['PD'][0]) == MB['PD'][1] == 0x08d28020 and same(0x08d22b0e, 0x2c) and
      same(0x08d2234a, 0x5c) and 'dlg_y' not in MB['labels'],
      "T5-9: the panel draws' origin getter literal 0x08d22d58 stock (FUN_08d28020), FUN_08d22b0e / FUN_08d2234a stock, no dlg_y")
# the list's scrolling text: FUN_08dbfd24 places its layer at (node x0 + 98, node y0 + 73): in the final app
# only that immediate (and its fg_draw literal) differ from the stock in FUN_08dbfd24, = the list panel's record (98, 73), so
# every list text node's layer y = its static screen y = the stock 700's; the node source / table literals stock
MQ = MB['MQL']
dif_ = [a for a in range(0x08dbfd24, 0x08dc0118, 2) if u16(FINAL, a) != u16(STOCK, a) and not 0x08dc00ac <= a < 0x08dc00b0]
rec5 = struct.unpack_from('<hh', FINAL, 0x08e7a96c + 8 - B)
check(dif_ == [MQ['INSN']] and u16(STOCK, MQ['INSN']) == 0x704c and u16(FINAL, MQ['INSN']) == 0x7000 | rec5[1] == 0x7049 and
      u16(FINAL, MQ['X_INSN']) == 0x7000 | rec5[0] == 0x7062 and same(MQ['OBJ_LIT'], 4) and same(0x08dc0098, 4) and
      all(same(a, 4) for a in MQ['TAB_LITS']) and u32(FINAL, MQ['OBJ_LIT']) == MQ['LIST_OBJ'],
      f"T5-10: the marquee layer at the list panel's origin {rec5}: add #73 at {MQ['INSN']:#x}, the rest of FUN_08dbfd24 stock "
      f"{[hex(a) for a in dif_]}")

# (option B) every browse / list / menu bar 30 rows, grown UPWARD (y 73..102): the list panel's
# header bar node 67 and the right-hand panel's background node 31 (record 2) 3 rows up in the data ROM, their images 3 rows
# taller from the font stage's lookup (kinds LIST / PANEL: the stock rows 0, 1, 2, 2, 2, 2, 3..), each in its own slot in
# the stock main bars' pixel memory; with the FILTER funnel shown (the Filter core's fi_lookup in front) the list bar ids
# come back as the Filter's 688 x 30 funnel bar (the same rows + the funnel at row 3) in the slot the font stage reserves
# at the block's end. A fresh interpreter for each run (the compositions write into that memory).
LROWS, PROWS = MB['LIST_ROWS'], MB['PANEL_ROWS']
cob = cpu_for(FINAL)
bad = []
for i in [0x328, 0x3c2, 0x3eb, 0x3e1, 0x3c2, MB_IDS[3], 0x3f2, 0x3ea] + MB['LIST_IDS']:
    got = lookup_in(cob, i)
    if i in MB_IDS:                              # (a main bar in between: the other slots keep theirs)
        continue
    st = lookup(STOCK, i)
    w_ = st[1]
    rows = PROWS if i == 0x3c2 else LROWS
    want = b''.join(st[4][s * 2 * w_:(s + 1) * 2 * w_] for s in rows)
    slot = MB['PB_SLOT'] if i == 0x3c2 else MB['LB_SLOT']
    if got is None or got[1:4] != (w_, len(rows), slot) or got[4] != want:
        bad.append(hex(i))
spans = sorted([(MB['MB_SLOT'], MB['MB_SZ']), (MB['LB_SLOT'], MB['LB_SZ']), (MB['PB_SLOT'], MB['PB_SZ']), tuple(MB['FILTER_RESERVE'])])
# the panels (records 5 / 2) at y 73 with 246 rows, the bar nodes and the category icon at their stock data ROM y (3 rows up
# on the screen), every other node of the two panels 3 rows down in the data ROM (the font stage's BAR30_SHIFTED, same
# screen place), as the font stage left them (no later stage moved them)
S15 = open(os.path.join(SD, 's15_font.bin'), 'rb').read()
# + the main panel (record 4 at y 73, 247 rows; its bar node 5 and the title icons 0x4c / 0x36 kept; its
# node 56 is Beat Jump's arrows image (stage 3c: y 35), so its y is 38 there, every other shifted word the stock + 3)
N56Y = 0x08e3b764 + 10
# the category icon node 0x08e39234 keeps its stock y / id but sits at x 15 (screen 113, the MK2's node x)
BIX = 0x08e39234
nodes_ok = (all(FINAL[a - B:a + 24 - B] == STOCK[a - B:a + 24 - B] for a in (0x08e38bd4, 0x08e394e4, 0x08e3bb94,
                                                                            0x08e3bbac, 0x08e3bbc4)) and
            FINAL[BIX - B:BIX + 8 - B] == STOCK[BIX - B:BIX + 8 - B] and FINAL[BIX + 10 - B:BIX + 24 - B] == STOCK[BIX + 10 - B:BIX + 24 - B]
            and struct.unpack_from('<hh', STOCK, BIX + 8 - B) == (12, 2) and struct.unpack_from('<h', FINAL, BIX + 8 - B)[0] == 15 and
            all(struct.unpack_from('<hhhh', FINAL, rr + 8 - B) == (x0, 73, 782, y1) and struct.unpack_from('<h', FINAL, d + 30 - B)[0] == h
                for rr, d, x0, y1, h in ((0x08e7a96c, 0x08e39480, 98, 319, 246), (0x08e7a930, 0x08e398d0, 429, 319, 246),
                                         (0x08e7a958, 0x08e3be4c, 98, 320, 247))) and
            len(MB['BAR30_SHIFTED']) == 72 + 64 and
            all(struct.unpack_from('<h', FINAL, y - B)[0] == (38 if y == N56Y else struct.unpack_from('<h', STOCK, y - B)[0] + 3) and
                FINAL[y - B:y + 2 - B] == S15[y - B:y + 2 - B] for _, _, ys in MB['BAR30_SHIFTED'] for y in ys) and
            # the two run-time cursor y tables (list / right-hand panel), + 3 with them
            all([struct.unpack_from('<h', FINAL, int(t, 16) + 2 * k - B)[0] for k in range(7)] == [y + 3 for y in ys] and
                u32(FINAL, lit) == u32(STOCK, lit) for t, (lit, ys) in MB['BAR30_TABLES'].items()) and len(MB['BAR30_TABLES']) == 2)
check(not bad and nodes_ok and LROWS == [0, 1, 2, 2, 2, 2] + list(range(3, 27)) and PROWS == [0, 1, 2, 2, 2, 2] + list(range(3, 243)) and
      all(a % 32 == 0 and MB['MB_SET1'][0] <= a and a + n <= MB['MB_SET1'][1] for a, n in spans) and
      all(spans[k][0] + spans[k][1] <= spans[k + 1][0] for k in range(3)),
      f"option B: the list header bar ids 0x328 / 0x3e1..0x3f2 688 x 30 in the list slot {MB['LB_SLOT']:#x}, 0x3c2 360 x 246 in "
      f"the panel slot {MB['PB_SLOT']:#x} (rows 0, 1, 2, 2, 2, 2, 3..), the list / right-hand / (T5-9) main panels at y 73 (nodes 67 / 31 / 5 there), the slots + the "
      f"Filter's reserve apart inside the stock main bars' pixels {bad}")
# an opened folder's list header: the title line drawer FUN_08dc1426's icon getter pool word 0x08dc152c
# (FUN_08db7ec4, one reader 0x08dc14a4) -> s15's fh_ttl (r4 type 1 -> 53: the open folder 0x30 = the MK2's 0xc4); later stages
# leave the drawer, the getter and fh_ttl alone; FUN_08db7f7e's pool word 0x08db84d8 is not hooked
FH = MB['FH']
check(FH['LIT'] == 0x08dc152c and u32(STOCK, FH['LIT']) == FH['FN'] == 0x08db7ec4 and
      u32(FINAL, FH['LIT']) == MB['labels']['fh_ttl'] == FH['CODE'] and
      FINAL[FH['CODE'] - B:FH['CODE'] + 0x20 - B] == S15[FH['CODE'] - B:FH['CODE'] + 0x20 - B] and
      FINAL[FH['CODE'] - B:FH['CODE'] + 0x14 - B] == bytes.fromhex('43600188008b35e401d12b4109000900c47edb08') and
      FINAL[0x08dc1426 - B:FH['LIT'] - B] == STOCK[0x08dc1426 - B:FH['LIT'] - B] and
      FINAL[FH['LIT'] + 4 - B:0x08dc1540 - B] == STOCK[FH['LIT'] + 4 - B:0x08dc1540 - B] and
      FINAL[0x08db7ec4 - B:0x08db7f70 - B] == STOCK[0x08db7ec4 - B:0x08db7f70 - B] and
      u32(FINAL, 0x08db84d8) == u32(STOCK, 0x08db84d8) == 0x08db4eb8,
      f"T5-fk: the title line drawer's icon getter pool word -> fh_ttl {FH['CODE']:#x} (type 1 -> 53: the open folder), drawer, "
      f"getter and FUN_08db7f7e's pool word 0x08db84d8 stock")
# the funnel bar (the Filter core, s18): option B seen, its slot = the font stage's reserve, the bar + the funnel at row 3
FV, FUI = FA['VARS'], 0x0ba371d4
ftab = [struct.unpack_from('<HH', FINAL, FA['FUNNEL_TAB'] + 4 * k - B) for k in range(FA['FNUM'])]
bad = []
for funnel, ui in ((1, 2), (0, 2), (1, 1)):
    cf = cpu_for(FINAL)
    cf.poke32(FV + FA['V']['FUNNEL'], funnel); cf.poke32(FV + FA['V']['ON'], 1); cf.poke32(FV + FA['V']['ARM'], 1); cf.poke32(FUI, ui)
    for i in (0x328, 0x3e1, 0x3eb, 0x3f2):
        got, st = lookup_in(cf, i), lookup(STOCK, i)
        want = bytearray(b''.join(st[4][s * 1376:(s + 1) * 1376] for s in LROWS))
        if funnel and ui == 2:
            for o, p in ftab:
                struct.pack_into('<H', want, 2 * o, p)
            ok = got is not None and got[0] == FA['FREC'] and got[1:4] == (688, 30, FA['FSLOT']) and got[4] == bytes(want)
        else:
            ok = got is not None and got[1:4] == (688, 30, MB['LB_SLOT']) and got[4] == bytes(want)
        if not ok:
            bad.append((funnel, ui, hex(i)))
frows = sorted({o // 688 for o, _ in ftab})
check(not bad and FA['OPTB'] and FA['FY'] == 3 and FA['BH_OUT'] == 30 and FA['FSLOT'] == MB['FILTER_RESERVE'][0] and
      FA['FSLOT_SZ'] == MB['FILTER_RESERVE'][1] and frows[0] >= 3 and frows[-1] < 30,
      f"option B + the FILTER funnel: on the browse screen the list bar ids -> the Filter's 688 x 30 funnel bar in the font "
      f"stage's reserve {FA['FSLOT']:#x} (the bar's 30 rows + the funnel, rows {frows[0]}..{frows[-1]}); off / elsewhere the "
      f"font stage's list bar {bad[:4]}")

# ------------------------------------------------------------------------------------------------ 4 touch chain
print("[4] perform touch chain")
NEXT_TW = HC['touch_wrapper'] if HC else TOUCH_FN
NEXT_NAME = 'the 8 hot cues wrapper' if HC else 'the stock handler'
fb_prev = [a for a in range(FB['CODE'], FB['CODE'] + 0x3000, 4) if u32(FINAL, a) == FA['ft_touch']]
check(u32(FINAL, TOUCH_LIT) == FB['fs_touch'] and len(fb_prev) == 1 and FA['TOUCH_PREV'] == SC['sc_touch'] and
      SC['TOUCH_PREV'] == AR['ma_touch'] and AR['TOUCH_PREV_A'] == RG['rg_touch'] and RG['TOUCH_PREV'] == BJ['touch_wrapper']
      and BJ['TW_ORIG'] == NEXT_TW,
      f"touch literal -> Filter screens -> Filter key -> Shortcut Screen -> arrows -> BEAT JUMP page -> Beat Jump wrapper -> {NEXT_NAME}")
# the main screen's refresh entry (screen table in use, entry 1): the arrows' refresh in front of the stock
mtab = u32(FINAL, 0x08dd2dc0)
mtab = mtab - (DATA_RAM - DATA_ROM) if DATA_RAM <= mtab < DATA_RAM + (DATA_ROM_END - DATA_ROM) else mtab
check(u32(FINAL, mtab + 0x10) == 1 and u32(FINAL, mtab + 0x18) == AR['ma_ui'] and AR['UI_PREV_A'] == 0x08dc4830,
      "main screen refresh: the arrows' refresh -> the stock main refresh (the table in use)")
if HC:
    tw_lit = [a for a in range(HC['touch_wrapper'], HC['touch_wrapper'] + 0x600, 4) if u32(FINAL, a) == TOUCH_FN]
    check(len(tw_lit) == 1, "8 hot cues wrapper -> stock handler")


def touch(touching, x, y, region, bj, mode=7):
    c = cpu_for(FINAL)
    c.poke32(REGION_VAR, region); c.poke32(MODE_VAR, mode); c.poke32(BJ['VAR_BJ'], bj)
    buf = 0x0b6c7a28
    for i in range(0x34, 0x60):
        c.wb(buf + i, 0)
    calls = []
    c.stubs[NEXT_TW] = lambda cc: calls.append((cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
    c.call(u32(FINAL, TOUCH_LIT), [touching, x, y, buf])
    keys = {i: c.rb(buf + i) for i in range(0x34, 0x60) if c.rb(buf + i)}
    return c.peek32(REGION_VAR), c.peek32(BJ['VAR_BJ']), keys, calls


r, bj, keys, calls = touch(1, 40, 260, 0x1e, 0)
check(bj == 1 and r == 0x20 and not calls, "toggle in HOT CUE mode -> BEAT JUMP, not passed on")
r, bj, keys, calls = touch(1, 40, 260, 0x1e, 1)
check(bj == 0 and not calls, "toggle in BEAT JUMP mode -> HOT CUE")
for x, key in ((150, {0x5e: 0x04}), (230, {0x5d: 0x80}), (400, {0x5d: 0x40}), (580, {0x5d: 0x20})):
    r, bj, keys, calls = touch(1, x, 260, 0x1e, 1)
    check(keys == key and not calls, f"BEAT JUMP mode x {x}: beat jump key {keys}, {NEXT_NAME} not called")
for x, y in ((150, 260), (300, 240), (480, 260), (560, 290), (650, 250), (100, 260)):
    r, bj, keys, calls = touch(1, x, y, 0x1e, 0)
    check(calls == [(1, x, y, 0x0b6c7a28)] and not keys, f"HOT CUE mode ({x}, {y}): to {NEXT_NAME}, args intact")
r, bj, keys, calls = touch(0, 0, 0, 0x31, 0)
check(calls and calls[0][0] == 0, f"release -> {NEXT_NAME}")
r, bj, keys, calls = touch(1, 650, 250, 0x1e, 1)
check(calls == [(1, 650, 250, 0x0b6c7a28)], "BEAT JUMP mode, right column (QUANTIZE / MEMORY): passed on")
r, bj, keys, calls = touch(1, 150, 260, 0x1e, 0, mode=10)
check(not calls and not keys and bj == 0, "shortcut screen open (UI mode 10): a touch on its tiles stays with it")
r, bj, keys, calls = touch(1, 150, 400, 0x1e, 0, mode=10)
check(calls == [(1, 150, 400, 0x0b6c7a28)], "shortcut screen open: a touch on the info bar goes on down the chain")

# ------------------------------------------------------------------------------------------------ 5 refresh chain
print("[5] perform refresh chain (node visibility)")
# the PERFORM refresh is entry 0 (+8) of the screen table the manager reads through its literal
# 0x08dd2dc0 - the ROM table up to stage 16, the Shortcut Screen's / Filter's copy from stage 17 on - not the ROM word
# MODETAB_PTR, dead from stage 17 on (stages 2 / 3 / 3b hook it while it is still the table in use, as build_hc4 /
# build_mod / build_range find it). A refresh hooked into the dead word after stage 16 would never run: no stage from 17
# on may write it.
def scr_table(img):
    t = u32(img, 0x08dd2dc0)
    return t - (DATA_RAM - DATA_ROM) if DATA_RAM <= t < DATA_RAM + (DATA_ROM_END - DATA_ROM) else t


PTAB = scr_table(FINAL)
PERF_REFRESH = PTAB + 8
check(u32(FINAL, PTAB) == 0 and u32(FINAL, PTAB + 4) == 0x13f, f"the screen table in use ({PTAB:#x}): entry 0 = the PERFORM screen")
_i17 = names.index('s17_shortcut')
_late = [names[k] for k in range(_i17, len(datas)) if u32(datas[k], MODETAB_PTR) != u32(datas[k - 1], MODETAB_PTR)]
check(not _late, f"no stage from 17 on writes the ROM screen table's dead PERFORM word {MODETAB_PTR:#x} {_late}")
check(u32(FINAL, PERF_REFRESH) == RG['rg_ui'] and RG['UI_PREV'] == BJ['ui_wrapper'] and
      BJ['UI_ORIG'] == (HC['ui_wrapper'] if HC else REFRESH_FN),
      "screen table in use (PERFORM) -> BEAT JUMP RANGE refresh -> Beat Jump refresh -> " + ("8 hot cues refresh" if HC else "stock refresh"))
NODE0, VTBL, SETVIS = 0x0c700000, 0x0c7f0000, 0x0c7f1000
NODE_SZ, IMG_OFF = 0x80, 0x44                   # a node object: the vtable at +0, its image id at +0x44 (SetImage keeps it)
# the deck's buffer questions BEAT JUMP RANGE's rg_grey asks (bj_avail, as the deck's beat jump FUN_08d42f80 asks them):
# loop on / hot loop on / QUANTIZE on, the beats a jump / loop move has backward (r4 = 1) or forward (r4 = 0)
JUMP_AVAIL, LOOP_AVAIL, LOOP_ON, HOTLOOP_ON, QUANT_ON = 0x08d2e856, 0x08d2e876, 0x08d3ba02, 0x08d3ba0e, 0x08cf4340
FULL = 0x7fffffff                               # the whole track buffered that way: no pad greyed
IMGSET = {}
LASTC = []


def refresh(bj, rng=0, back=FULL, fwd=FULL):
    c = cpu_for(FINAL)
    LASTC[:] = [c]
    vis, grp = {}, {}
    IMGSET.clear()
    for kid, i4, i8 in [struct.unpack_from('<HHH', FINAL, RG['PADSWAP'] - B + 6 * i) for i in range(36)]:
        c.poke32(NODE0 + kid * NODE_SZ + IMG_OFF, i4)  # the pad nodes as built: the page-1 images
    def avail(cc):
        cc.r[0] = back if cc.r[4] == 1 else fwd
    for a, f in ((JUMP_AVAIL, avail), (LOOP_AVAIL, avail), (LOOP_ON, 0), (HOTLOOP_ON, 0), (QUANT_ON, 0)):
        c.stubs[a] = f if callable(f) else (lambda cc, v=f: cc.r.__setitem__(0, v))
    c.poke32(RG['VAR_RANGE'], rng)
    c.poke32(SCREEN_VAR, 0x0c6f0000); c.poke32(BJ['VAR_BJ'], bj); c.poke32(REGION_VAR, 0x1e)
    c.wb(SLIP_FLAG, 0); c.poke32(BJ['SLIP_PREV'], 0); c.poke32(LOOP_VAR, 0)
    if HC:
        c.poke32(HC['VAR_BANK'], 0); c.poke32(HC['VAR_BANKPREV'], 0); c.wb(HC['VAR_MASK'], 0x0f)
        c.poke32(HC['VAR_HAVEEXT'], 1)                    # a track with an .EXT hot cue list
        c.poke32(0x0b6c4264, 3)                           # a track loaded (player state 3, playing): 0 = no track = empty pads
        c.poke32(HC['VAR_LOADED'], 0x0f); c.poke32(HC['VAR_REBUILT'], 0); c.poke32(HC['VAR_EXTRA'], 0)
        c.stubs[HC['paint_bars'] & 0x1fffffff] = lambda cc: None
    if (back, fwd) != (FULL, FULL):
        c.poke32(0x0b6c4264, 3)                           # the grey cases: a track loaded (rg_grey greys none without one)
    c.poke32(VTBL + 0x14, SETVIS)
    c.stubs[REFRESH_FN] = lambda cc: None

    def getnode(cc):
        node = NODE0 + cc.r[5] * NODE_SZ
        cc.poke32(node, VTBL)
        cc.r[0] = node
    def setimage(cc):
        IMGSET[cc.r[5]] = cc.r[6]
        cc.poke32(NODE0 + cc.r[5] * NODE_SZ + IMG_OFF, cc.r[6])
    c.stubs[GETNODE] = getnode
    c.stubs[SETVIS] = lambda cc: vis.__setitem__((cc.r[4] - NODE0) // NODE_SZ, cc.r[5])
    c.stubs[SETGROUP] = lambda cc: grp.__setitem__(cc.r[5], cc.r[6])
    c.stubs[SETIMAGE] = setimage
    c.call(u32(FINAL, PERF_REFRESH), max_steps=400000)
    return vis, grp


ROW8 = [164, 165, 184, 204, 205, 215]           # 8 hot cues: pads A-C, DELETE-CALL, pad D, BANK
vis, grp = refresh(0)
if HC:
    check(vis.get(140) == 0 and all(vis.get(n) == 1 for n in ROW8) and vis.get(211) == 0 and vis.get(185) == 0 and vis.get(97) == 1,
          f"HOT CUE mode: beat jump pads hidden, 8 hot cue row shown, REC / dash hidden {[(n, vis.get(n)) for n in [140, 97] + ROW8 + [211, 185]]}")
    check([grp.get(g) for g in (164, 184, 204)] == [3, 3, 3], f"HOT CUE mode: pads A-C lit {[grp.get(g) for g in (164, 184, 204)]}")
else:                                           # the stock row: A, dash, B, dash, C, dash, REC, CALL
    check(vis.get(140) == 0 and all(vis.get(n) == 1 for n in ROW8 + [185, 211]) and vis.get(97) == 1,
          f"HOT CUE mode: beat jump pads hidden, the stock hot cue row shown {[(n, vis.get(n)) for n in [140, 97] + ROW8 + [211, 185]]}")
vis, grp = refresh(1)
check(vis.get(140) == 1 and all(vis.get(n) == 0 for n in ROW8) and vis.get(211) == 0 and vis.get(185) == 0,
      f"BEAT JUMP mode: beat jump pads shown, the hot cue row hidden {[(n, vis.get(n)) for n in [140] + ROW8 + [211, 185]]}")
padswap = [struct.unpack_from('<HHH', FINAL, RG['PADSWAP'] - B + 6 * i) for i in range(36)]
kids36 = {k for k, i4, i8 in padswap}
check(not kids36 & set(IMGSET), "page 1 (as built): the pad images left alone")
PAGE_NODES, LABEL_IMGS = RG['PAGE_NODES'], RG['LABEL_IMGS']
pb = lambda: [IMGSET.get(n) for n in PAGE_NODES]
check(pb() == [RG['page_ids'][0], RG['page_ids'][2]], f"BEAT JUMP mode, page 1: the label nodes {PAGE_NODES} -> label + page button 1 ({pb()})")
refresh(1, rng=1)
set8 = {k: v for k, v in IMGSET.items() if k in kids36}
check(set8 == {k: i8 for k, i4, i8 in padswap} and all(RG['CMAX_M'] <= i < RG['CMAX_M'] + 30 for i in set8.values()),
      f"page 2: the 36 pad children get the 8/16/32 pads ({len(set8)} set)")
check(pb() == [RG['page_ids'][1], RG['page_ids'][3]], f"BEAT JUMP mode, page 2: the label nodes -> label + page button 2 ({pb()})")
refresh(0, rng=1)
check(pb() == LABEL_IMGS, f"HOT CUE mode: the label nodes -> the stock labels ({pb()})")
# the greyed pads (rg_grey at the end of the final chain's PERFORM refresh): a pad whose count (this page's jump table
# entry, rg_ui sets it first) is more than the beats its direction has shows its faded image (child 4's) in children
# 0..3, the others their own; HOT CUE mode: none
PADS = [padswap[6 * p:6 * p + 6] for p in range(6)]


def grey_case(rng, back, fwd, bj=1):
    refresh(bj, rng=rng, back=back, fwd=fwd)
    c = LASTC[0]
    jt = [(c.peek32(RG['JTAB'] + 8 + 8 * p), c.peek32(RG['JTAB'] + 12 + 8 * p)) for p in range(6)]
    f = 2 if rng else 1
    want, greyed = {}, []
    for p, (cnt, d) in enumerate(jt):
        g = bj and cnt > (back if d else fwd)
        greyed += [p] if g else []
        for ch in range(4):
            want[PADS[p][ch][0]] = PADS[p][4 if g else ch][f]
    now = {k: c.peek32(NODE0 + k * NODE_SZ + IMG_OFF) for k in want}
    return jt, greyed, now == want


jt, greyed, ok = grey_case(0, 3, FULL)
check(ok and [c for c, d in jt] == [1, 1, 2, 2, 4, 4] and [d for c, d in jt] == [1, 0] * 3 and greyed == [4],
      f"greyed pads, page 1, 3 beats back / all forward: <<4 faded, the others their own images (table {jt}, greyed {greyed})")
jt, greyed, ok = grey_case(1, FULL, 10)
check(ok and [c for c, d in jt] == [8, 8, 16, 16, 32, 32] and greyed == [3, 5],
      f"greyed pads, page 2, 10 beats forward: >>16 / >>32 faded, the others their own (table {jt}, greyed {greyed})")
jt, greyed, ok = grey_case(1, 0, 0)
check(ok and greyed == [0, 1, 2, 3, 4, 5], f"greyed pads, page 2, nothing buffered: all six faded (greyed {greyed})")
jt, greyed, ok = grey_case(0, 0, 0, bj=0)
check(ok and not greyed, f"greyed pads: HOT CUE mode, nothing buffered: none faded")

# ------------------------------------------------------------------------------------------------ 6 MY SETTINGS
print("[6] MY SETTINGS rows")
c = cpu_for(FINAL)
L = 0x0c100000 + 0x1a980
c.poke32(L, 3)
for k, t in enumerate(('[LOAD]', '[SAVE]', '[BACKGROUND COLOR]')):
    for j, ch in enumerate(t + '\0'):
        c.wb(L + 0x118 + k * 0x10c + 12 + 2 * j, {'[': 0xfa, ']': 0xfb}.get(ch, ord(ch)))
        c.wb(L + 0x118 + k * 0x10c + 13 + 2 * j, 0xff if ch in '[]' else 0)
shown = []
c.stubs[SHOW] = lambda cc: shown.append(cc.r[4])


def strcpy(cc):
    d, s = cc.r[4], cc.r[5]
    while True:
        ch = cc.read(s, 2); cc.wb(d, ch & 0xff); cc.wb(d + 1, ch >> 8)
        if ch == 0:
            break
        d += 2; s += 2


c.stubs[STRCPY] = strcpy
c.r[14], c.r[11] = L, 0x45
c.call(u32(FINAL, POOL_SHOW), [1], max_steps=400000)


def text(a):
    s = ''
    while c.read(a, 2):
        ch = c.read(a, 2); s += {0xfffa: '[', 0xfffb: ']'}.get(ch, chr(ch)); a += 2
    return s


rows = [text(L + 0x118 + k * 0x10c + 12) for k in range(c.peek32(L))]
check(rows == ['[LOAD]', '[SAVE]', '[BACKGROUND COLOR]', '[WAVEFORM COLOR]', '[PLAYHEAD POSITION]', '[PHASE METER TYPE]']
      and shown == [1], f"rows {rows}")

# ------------------------------------------------------------------------------------------------ 6b the MY SETTINGS engine
# one engine, one owner: the pool words written by s16 alone, its table = the stages' setters
print("[6b] the one MY SETTINGS engine")
ms = SY['s16']
s15f = open(os.path.join(SD, 's15f_version.bin'), 'rb').read()
s15g = open(os.path.join(SD, 's15g_logo.bin'), 'rb').read()      # (s16's input after s15g)
s15h = open(os.path.join(SD, 's15h_mono.bin'), 'rb').read()      # (s16's input after s15h)
# then s15i (GATE CUE) and s15j (FINE TEMPO, s16's input)
_s15ij = [(n_, open(os.path.join(SD, f_), 'rb').read()) for n_, f_ in (('s15i', 's15i_gate.bin'), ('s15j', 's15j_tempo.bin'))
          if os.path.exists(os.path.join(SD, f_))]
check(all(tuple(u32(x, a) for a in (POOL_SHOW, POOL_PUSH, POOL_BUILD)) == (SHOW, 0x08b8ca40, 0x08b8a9f0)
          for x in [s15f, s15g, s15h] + [d_ for n_, d_ in _s15ij]),
      "s15f, s15g, s15h" + "".join(", " + n_ for n_, d_ in _s15ij) + " still hold the stock pool words (no stage before s16 "
      "hooks MY SETTINGS)")
check(tuple(u32(FINAL, a) for a in (POOL_SHOW, POOL_PUSH, POOL_BUILD)) == (ms['ms_show'], ms['ms_push'], ms['ms_build'])
      and all(ms['ME'] <= ms[k] < ms['ME'] + 0x1000 for k in ('ms_show', 'ms_push', 'ms_build')),
      "the three pool words -> the s16 engine page")
want = [(0x304, 0x1000, SY['s05']['wc_get'], SY['s05']['wc_set'], 10, 1, [1, 3, 4]),
        (0x305, 0x1100, SY['s12']['labels']['wp_get'], SY['s12']['labels']['wp_set'], 13, 2, [2, 1]),
        (0x306, 0x1200, SY['s10']['pm_get'], SY['s10']['pm_set'], 0xff, 0, None)]
got = [(r['id'], r['sub'], r['get'], r['set'], r['dbyte'], r['pkind'], r['pcodes']) for r in ms['rows']]
check(got == want and ms['ds_write'] == SY['s12']['labels']['ds_write'], f"engine rows = s05 / s12 / s10 syms ({got})")
for k, w in enumerate(want):
    a = ms['MS_ROWS'] + k * 0x2c
    check(FINAL[a - B + 2] == w[4] and FINAL[a - B + 3] == w[5] and struct.unpack_from('<HHII', FINAL, a - B + 4)[:2] == w[:2]
          and u32(FINAL, a + 0x20) == w[2] and u32(FINAL, a + 0x24) == w[3], f"row record {k} in the final app")


def ustr16(a):
    a &= 0x1fffffff
    s_ = ''
    while u16(FINAL, a):
        s_ += chr(u16(FINAL, a)); a += 2
    return s_


# WAVEFORM COLOR's sub-list: MONO / RGB / 3BAND, the text only: its stick codes are 1 / 3 / 4 (MONO is the stick's BLUE)
_wo = u32(FINAL, ms['MS_ROWS'] + 0x10)
_wt = [ustr16(u32(FINAL, _wo + 4 * i)) for i in range(FINAL[ms['MS_ROWS'] - B])]
check(_wt == ['MONO', 'RGB', '3BAND'] and ms['rows'][0]['pcodes'] == [1, 3, 4] and ms['rows'][0].get('opts') == _wt,
      f"WAVEFORM COLOR options {_wt}, stick codes {ms['rows'][0]['pcodes']}")


print("[7] UTILITY rows")
arr, n = u32(FINAL, LIT_BASE[0]), u32(FINAL, u32(FINAL, LIT_CNT[0]))


def ustr(a):
    a &= 0x1fffffff
    s = ''
    while u16(FINAL, a):
        s += chr(u16(FINAL, a)); a += 2
    return s


labs = [ustr(u32(FINAL, arr + 0x34 * i)) for i in range(n)]
print("       " + ", ".join(labs))
check(all(u32(FINAL, a) == arr for a in LIT_BASE) and all(u32(FINAL, a) == u32(FINAL, LIT_CNT[0]) for a in LIT_CNT),
      "all four array / count literals agree")
# MONO WAVEFORM COLOR directly under QUANTIZE BEAT VALUE, GATE CUE between QUANTIZE BEAT VALUE and MONO (the Tweaks
# stage s15i): 22 rows
_GR = SY.get('s15i')
_top = ['VINYL BRAKE LENGTH', 'PLAY MODE', 'LOAD LOCK', 'QUANTIZE BEAT VALUE'] + (['GATE CUE'] if _GR else []) + \
       ['MONO WAVEFORM COLOR', 'HOT CUE AUTO LOAD']
check(labs[:len(_top)] == _top and labs.count('MONO WAVEFORM COLOR') == 1 and labs.count('GATE CUE') == bool(_GR)
      and len(labs) == 21 + bool(_GR)
      and 'HOT CUE COLOR' in labs and 'SCREEN FRAME RATE' not in labs and 'BEAT JUMP RANGE' not in labs,
      "VINYL BRAKE LENGTH on top, QUANTIZE BEAT VALUE under LOAD LOCK, " + ("GATE CUE, " if _GR else "") +
      f"MONO WAVEFORM COLOR under it, then the hot cue rows, {21 + bool(_GR)} rows, no SCREEN FRAME RATE / BEAT JUMP RANGE row")
if _GR:
    _gr = arr + 0x34 * labs.index('GATE CUE')
    check(u32(FINAL, _gr + 0x1c) == _GR['DISP'] and u32(FINAL, _gr + 0x28) == _GR['COMMIT']
          and u32(FINAL, _gr + 0x2c) == _GR['labels']['gt_grey'] and u32(FINAL, _gr + 8) == 2 and _GR['ENGINE'] == 'none'
          and not _GR['OWN_WORDS'] and _GR['VAR_GATE'] == RG['VAR_GATE'] and _GR['GATE_ENG'] == RG['GATE_ENG']
          and _GR['G_STATE'] == RG['G_STATE'] and _GR['G_SLOT'] == RG['G_SLOT'],
          "GATE CUE: 2 values (SLIP FLASHING's OFF / ON), s15i's display / commit / grey, engine none (own8's on route B), "
          "on s03b's GATE words")
_mr = arr + 0x34 * labs.index('MONO WAVEFORM COLOR')
_mv = [ustr(u32(FINAL, u32(FINAL, _mr + 4) + 4 * i)) for i in range(u32(FINAL, _mr + 8))]
check(_mv == ['PINK', 'RED', 'ORANGE', 'YELLOW', 'GREEN', 'AQUA', 'BLUE (DEFAULT)', 'PURPLE', 'USB BACKGROUND', 'DISCO',
              'VERIDIS QUO'] and [t for t, k in SY['s15h']['CODES']] == _mv and u32(FINAL, _mr + 8) == 11
      and u32(FINAL, _mr + 4) == SY['s15h']['VALS'] and u32(FINAL, _mr + 0x1c) == SY['s15h']['DISP']
      and u32(FINAL, _mr + 0x28) == SY['s15h']['COMMIT'],
      f"MONO WAVEFORM COLOR values (all caps, the user's list) {_mv}, s15h's display / commit clones")

# ------------------------------------------------------------------------------------------------ 8 SHORTCUT wiring
# the Shortcut Screen's quick-setting / PLAYHEAD tiles drive the Tweaks stages' own variables
print("[8] SHORTCUT quick settings / PLAYHEAD -> the Tweaks stages' own variables; WAVEFORM COLOR -> stage 5's wc_set")
TWV = {'PMS': SY['s10']['PMS'], 'AUTOLD': SY['s01']['AUTOLD'], 'QV': SY['s11']['QV']}
check(SC['TW'] == TWV, "quick settings: " + ", ".join(f"{k} {v:#x}" for k, v in TWV.items()) + " (stages 10 / 1 / 11)")
check(SC['PH_WS'] == SY['s12']['WS'] and SC['PH_SET'] == SY['s12']['labels']['wp_set'],
      f"PLAYHEAD: WS {SY['s12']['WS']:#x}, wp_set {SY['s12']['labels']['wp_set']:#x} (stage 12)")
check([u32(FINAL, SC['OPTS'] + 8 * i) for i in range(len(SC['QUICK']))] == [TWV[n] for n, _ in SC['QUICK']],
      "the tiles' option table in the final app holds those variables (none of the private OWNSET words)")
# the WAVEFORM COLOR tiles hand a tap to the Colored Waveforms setter wc_set, which also packs the settings
# record (record byte 5 bits 6..7 are cleared: no flash copy of the colour); sc_wfset's
# first literal (mov.l k_wcset) must be it
_wf = SC['sc_wfset']
if SC.get('GREY'):     # sc_wfset = mov.l k_wfpeer,r1 / jmp @r1 -> g_wfpeer (a LINK player's media), whose own path
    _pl = ((_wf + 4) & ~3) + 4 * (u16(FINAL, _wf) & 0xff)            # jumps to sc_wfset_own: the wc_set literal is there
    check(u16(FINAL, _wf) >> 8 == 0xd1 and u16(FINAL, _wf + 2) == 0x412b and u32(FINAL, _pl) == SC['g_wfpeer'],
          f"WAVEFORM COLOR tiles: sc_wfset -> g_wfpeer {SC['g_wfpeer']:#x} (T5-2: a LINK player's media), own -> sc_wfset_own")
    _wf = SC['sc_wfset_own']
_lit = ((_wf + 4) & ~3) + 4 * (u16(FINAL, _wf) & 0xff)
check(u16(FINAL, _wf) >> 8 == 0xd2 and SC.get('WC_SET') == SY['s05']['wc_set'] == u32(FINAL, _lit),
      f"WAVEFORM COLOR tiles -> wc_set {SY['s05']['wc_set']:#x} (stage 5; literal {_lit:#x} in the final app)")

# ------------------------------------------------------------------------------------------------ 9 colour reserves
# the RGB drawing is one body in the far page; the detail / PERFORM low caves keep only entry,
# finish and config, and the bytes that freed (to 0x080fc300 / 0x080fe200) stay the Colored Waveforms' reserve.  No Beat
# Jump arrows cave run (BJA_CAVE = s03c CAVE_RUNS_A) and no arrows allocation (ALLOCS_A) may overlap a colour stage's area,
# so a later BJA_CAVE edit fails here instead of sharing a cave.
def colour_reserves(band3):
    return [(0x080fc000, 0x080fc300, 'detail cave (entry / finish / config / refresh + reserve)'),
            (0x080fc300, 0x080fc470, 'WAVEFORM COLOR toggle'), (0x080fd002, 0x080fe000, 'overview'),
            (0x080fe000, 0x080fe200, 'PERFORM cave (entry / finish / config + reserve)'), (0x080fe200, 0x080fe900, 'LINK'),
            (0x080fff00, 0x080fff80, 'CC / CC7 state blocks'), (band3, band3 + 0x2000, 'far page (band3, the RGB body, helpers)')] + \
        ([(SY['s09']['LINK_FCAVE'], SY['s09']['LINK_FCAVE_END'], 'LINK far page (T4-9b)')] if SY['s09'].get('LINK_FCAVE') else [])


def reserve_overlaps(runs, allocs, band3):
    """[(what, lo, hi, reserve)] for every BJA cave run 'lo-hi,...' (hex) / allocation [addr, size] inside a reserve"""
    spans = [('cave run', int(a, 16), int(b, 16)) for a, b in (r.split('-') for r in runs.split(',') if r)]
    spans += [('allocation', a, a + n) for a, n in allocs]
    return [(w, lo, hi, nm) for w, lo, hi in spans for rlo, rhi, nm in colour_reserves(band3) if lo < rhi and rlo < hi]


print("[9] colour stages' reserves vs the Beat Jump arrows' cave runs / allocations (audit T4-4)")
_ov = reserve_overlaps(AR.get('CAVE_RUNS_A', ''), AR.get('ALLOCS_A', []), band3)
check('CAVE_RUNS_A' in AR and 'ALLOCS_A' in AR and not _ov,
      f"BJA_CAVE {AR.get('CAVE_RUNS_A')} and its {len(AR.get('ALLOCS_A', []))} allocations clear of every colour area "
      f"{[(w, hex(lo), hex(hi), nm) for w, lo, hi, nm in _ov]}")

# ------------------------------------------------------------------------------------------------ 10 MONO
# MONO WAVEFORM COLOR (s15h): the renderers reach mono_sync only through the three memset pool
# words; the blue look's tables in the final app are the stock look's (s15h's set 0: BLUE (DEFAULT) writes nothing)
print("[10] MONO WAVEFORM COLOR (s15h)")
MO = SY['s15h']
MEMSET_ = 0x08e1d954
for _p, (_w, _old) in sorted((int(k, 16), v) for k, v in MO['POOLS'].items()):
    _ws = [u16(FINAL, _w + 2 * i) for i in range(7)]
    _lit = ((_w + 8) & ~3) + 4 + 4 * (_ws[4] & 0xff)
    check(u32(FINAL, _p) == _w and u32(STOCK, _p) == MEMSET_ and _ws[0] == 0x4f22 and _ws[1] >> 12 == 0xb and
          _ws[3] == 0x4f26 and _ws[5] == 0x402b and u32(FINAL, _lit) == MEMSET_ == _old and MO['code'] <= _w < MO['code_end'],
          f"pool word {_p:#x} -> s15h wrapper {_w:#x} (push pr, bsr mono_sync, pop, jmp the stock memset {MEMSET_:#x})")
import array as _array
_wa = _array.array('I', bytes(FINAL[:len(FINAL) & ~3]))
_pt = {int(k, 16) for k in MO['POOLS']}
_hit = [hex(B + 4 * i) for i, v in enumerate(_wa) if v & 0x1fffffff in _pt]
check(not _hit, f"no word in the final app points at the three pool words {_hit[:4]}")
_g = MO['GRAD14']
check([u16(FINAL, 0x08dc3bde + 2 * i) for i in range(7)] == [0x60d3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009] and
      [u16(FINAL, 0x08dc2986 + 2 * i) for i in range(7)] == [0x60b3, 0x4009, 0x300c, 0xd101, 0x001d, 0xaff4, 0x0009] and
      u32(FINAL, 0x08dc3bec) == u32(FINAL, 0x08dc2994) == _g == SY['s04']['GRAD14'] == SY['s07']['GRAD14'] and
      [u16(FINAL, _g + 2 * j) for j in range(14)] == [(j << 5) | j for j in range(14)],
      f"the two GRAD14 lookups (s04 detail, s07 PERFORM), one table {_g:#x} = pack(0, 4j, 8j)")
_DR = 0x0e709f28 - 0x08e36fcc
_s0 = {f: [u16(FINAL, MO['SETS'] + off + 2 * i) for i in range(n)] for f, off, n in MO['LAYOUT']}
_im = {'pal': [u16(FINAL, MO['PAL_D'] - _DR + 2 * i) for i in range(8)], 'pal2': [u16(FINAL, MO['PAL_P'] - _DR + 2 * i) for i in range(8)],
       'fb': [u16(FINAL, MO['PAL_FB'] - _DR + 2 * i) for i in range(12)], 'r1': [u16(FINAL, MO['BLUE1'] + 2 * i) for i in range(8)],
       'r2': [u16(FINAL, MO['BLUE2'] + 2 * i) for i in range(8)], 'g14': [u16(FINAL, _g + 2 * i) for i in range(14)]}
check(_s0 == _im and FINAL[MO['APPLIED'] - B] == 0 and FINAL[MO['MC'] - B] == 7 and
      _im['pal'] == [u16(STOCK, MO['PAL_D'] - _DR + 2 * i) for i in range(8)] and
      _im['fb'] == [u16(STOCK, MO['PAL_FB'] - _DR + 2 * i) for i in range(12)] and
      MO['BLUE1'] == SY['s06']['BLUE1'] and MO['BLUE2'] == SY['s06']['BLUE2'],
      "the blue look's tables in the final app (palettes stock, BLUE1 / BLUE2 = s06's, GRAD14) = s15h's set 0, APPLIED 0, "
      "MC = BLUE (DEFAULT)")
check(u32(FINAL, MO['LASTIDX']) == 0xffffffff and FINAL[MO['STEP'] - B] == 7 and u32(FINAL, MO['LASTPOS']) == 0 and
      list(FINAL[MO['SEQ_A'] - B:MO['SEQ_A'] + 8 - B]) == MO['SEQ'] and sorted(MO['SEQ']) == list(range(1, 9)) and
      MO['AREA'] <= MO['LASTIDX'] < MO['SEQ_A'] < MO['AREA_END'] and MO['AREA_USED'] <= MO['AREA_END'] and
      (MO['K_DISCO'], MO['K_VQ']) == (10, 11) and [MO['VE'][str(k)] for k in (10, 11)] == [[6, 1], [7, 1]],
      f"T6-17 DISCO / VERIDIS QUO: beat state at power-on (LASTIDX 0xffffffff, STEP 7, LASTPOS 0), the colour order "
      f"{MO['SEQ_NAMES']} = s15h's, codes 10 / 11 = (6, 1) / (7, 1), inside s15h's page")
check(hashlib.sha256(bytes(FINAL[MO['SETS'] - B:MO['SETS'] + MO['SETLEN'] * 8 - B])).hexdigest() == MO['SETS_SHA'] ==
      'ae6f8893164e570b19a4ac78f6d264e9e62c641fa53593a09519acc0af54cb79', "the 8 colour sets (sha256 pinned here too)")
_GT = SY.get('s15i')                               # GATE CUE's gt_* in front of mn_*
check((u32(FINAL, 0x08d69b92 + 6), u32(FINAL, 0x08d6a230 + 8)) ==
      ((_GT['labels']['gt_pack'], _GT['labels']['gt_unpack']) if _GT else (MO['labels']['mn_pack'], MO['labels']['mn_unpack']))
      and (not _GT or (_GT['chain']['pack'], _GT['chain']['unpack']) == (MO['labels']['mn_pack'], MO['labels']['mn_unpack'])),
      "settings record chain head = " + ("s15i (gt_pack / gt_unpack), then s15h (mn_pack / mn_unpack)" if _GT else
                                         "s15h (mn_pack / mn_unpack)"))

print(f"check_combined: {total - fails}/{total} checks passed" + ("" if not fails else f", {fails} FAILED"))
sys.exit(1 if fails else 0)
