#!/usr/bin/env python3
"""verify_arrows.py <in app (build_range's output)> <out app> : build_arrows.py's output against its input.
1. the diff: only the three chain words, node 56's descriptor fields and the cave pieces it allocated differ (the image
   does not grow; the unpack slot is RAM above it);
2. the images: every stream chain (the base, then deltas) decodes (Python) to a 536 x 53 image whose two buttons are opaque, the middle transparent,
   and the records say so; the five greyed ids use their image's streams and the lookup dims their greyed button(s) to a
   third per channel ((c + 1) // 3, the key kept), the other button as it is; the lookup (sh4emu, entered as the stock
   enters it) unpacks each id into our slot, the greyed ones dimmed;
3. ma_touch on sh4emu: a touch in the left / right button on the main screen takes the region and sets BeatJumpRev1 /
   BeatJumpFwd1, a held one keeps setting it without calling on, releases / other places / other screens go on with
   the arguments intact;
4. ma_ui on sh4emu: the previous refresh first; build_range's refresh_jtab with r4 = 1 every time; with a track, the
   beats buffered back / forward from build_range's bj_avail(1 / 0), a button greyed when its 1-beat count is more; node
   56 set to the image for the pressed / greyed buttons only when it differs, the choice in SEL_A; no track: no
   bj_avail and no grey; nothing more without a screen object;
5. the connector line node 56 drew in the stock (0x16b: 1 x 17 px of 0x6c33 at screen x 748,
   y 211..227): the full lookup (the stock entry, nothing stubbed) gives each of the right CUE/LOOP CALL arrow's six ids
   as 72 x 78 = the input app's own arrow pixels with the stock 0x16b's 72 x 25 rows below, so that line lands on the
   main screen where stock node 56 drew it; ids in turn each get their own pixels; every other stock id and our three
   arrow ids are as in the input; an arrow record of another size passes through unchanged."""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import img_lz
B = 0x08000000
A = open(sys.argv[1], 'rb').read()
O = open(sys.argv[2], 'rb').read()
S = json.load(open(sys.argv[2] + '.syms.json'))
fails = 0


def check(c, m):
    global fails
    if not c:
        fails += 1
        print('  FAIL', m)


u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
W, H = S['IMG_WH']
FIRST, CMAX = S['FIRST_A'], S['CMAX_A']
check(CMAX - FIRST == 8 and S['LOOKS_A'] == [[0, 0], [1, 0], [0, 1], [2, 0], [2, 1], [0, 2], [1, 2], [2, 2]], 'eight images')
STREAM_OF, DIM_OF = S['STREAM_OF_A'], S['DIM_OF_A']
RIGHT_IX = S['ARROWS']['right'][0] - S['ARROWS']['left'][0]
REC_W = S['ARROWS']['left'][2]


def dim(px, which):
    px = list(px)
    for y in range(H):
        for x in list(range(REC_W) if which & 1 else []) + list(range(RIGHT_IX, W) if which & 2 else []):
            v = px[y * W + x]
            if v != 0xf81f:
                px[y * W + x] = ((v >> 11) + 1) // 3 << 11 | (((v >> 5) & 63) + 1) // 3 << 5 | ((v & 31) + 1) // 3
    return px


# 1 the diff
allowed = set()
for a in (S['LK_LIT_A'], S['UI_LIT_A'], 0x08d5278c):
    allowed.update(range(a - B, a - B + 4))
allowed.update(range(S['REC_A'] - B + 8, S['REC_A'] - B + 14))
for a, n in S['ALLOCS_A']:
    allowed.update(range(a - B, a - B + n))
    check(all(b == 0xff for b in A[a - B:a - B + n]), 'cave piece %#x (%d B) was free' % (a, n))
diff = [i for i in range(len(A)) if A[i] != O[i] and i not in allowed]
check(not diff, '%d bytes changed outside the declared places: %s' % (len(diff), [hex(B + i) for i in diff[:6]]))
check(len(O) == len(A), 'the image did not grow')
check(S['SLOT_A'] >= B + len(O) and S['SLOT_A'] + S['SLOT_A_SZ'] <= 0x09520000 and S['SLOT_A'] % 32 == 0, 'the slot in free RAM')
check(u32(O, S['LK_LIT_A']) == S['ma_lookup'] and u32(A, S['LK_LIT_A']) == S['ext_lookup'], 'lookup chained in front of build_range')
check(u32(O, 0x08d5278c) == S['ma_touch'] and u32(A, 0x08d5278c) == S['TOUCH_PREV_A'], 'touch head -> ma_touch')
check(u32(O, S['UI_LIT_A']) == S['ma_ui'] and u32(A, S['UI_LIT_A']) == S['UI_PREV_A'], 'main refresh -> ma_ui')
check(struct.unpack_from('<hhH', O, S['REC_A'] - B + 8) == (0, 35, FIRST), 'node 56 descriptor')

# 2 the images
(LSX, TY, BW, BH), (RSX, _, _, _) = S['ARROWS']['left'], S['ARROWS']['right']
LX, RX = LSX - 98, RSX - 98
decoded = []
for i in range(CMAX - FIRST):
    lst = u32(O, S['CTAB_A'] + 4 * i)
    chain = []
    while u32(O, lst + 4 * len(chain)):
        chain.append(u32(O, lst + 4 * len(chain)))
    want = []
    k, b = STREAM_OF[i], S['BASE_OF'][STREAM_OF[i]]
    while True:
        want.insert(0, S['STREAMS_A'][k])
        if b is None: break
        k, b = b, S['BASE_OF'][b]
    check(chain == want, 'image %d: its stream chain %s' % (i, [hex(a) for a in chain]))
    px = None
    for st in chain:
        px = img_lz.decode(O[st - B:st - B + img_lz.stream_len(O, st - B)], W * H, base=px)
    decoded.append(dim(px, DIM_OF[i]))
    rec = S['EXTDIR_A'] + 44 * i
    check(struct.unpack_from('<HH', O, rec - B + 4) == (W, H) and O[rec - B + 24] == 2 and
          u32(O, rec + 32) == S['SLOT_A'] - 0x08100000, 'image %d record' % i)
    mid = all(px[y * W + x] == 0xf81f for y in range(H) for x in range(LX + BW, RX, 7))
    lb = all(px[y * W + x] != 0xf81f for y in range(1, H - 1) for x in range(LX + 24, LX + BW, 6))
    rb = all(px[y * W + x] != 0xf81f for y in range(1, H - 1) for x in range(RX, RX + BW - 24, 6))
    check(mid and lb and rb, 'image %d: buttons opaque, middle transparent' % i)
check(len(set(map(tuple, decoded))) == 8, 'the eight images differ')
L_ = lambda px: [px[y * W + x] for y in range(H) for x in range(REC_W)]
R_ = lambda px: [px[y * W + x] for y in range(H) for x in range(RIGHT_IX, W)]
for i in range(8):
    l, r = S['LOOKS_A'][i]
    wl = L_(dim(decoded[0], 1)) if l == 2 else L_(decoded[l])
    wr = R_(dim(decoded[0], 2)) if r == 2 else R_(decoded[2 if r else 0])
    check(L_(decoded[i]) == wl and R_(decoded[i]) == wr, 'image %d %s: each button its own look (greyed = normal at a third)' % (i, (l, r)))
g = R_(decoded[5]); n = R_(decoded[0])
check(sum(1 for a, b in zip(g, n) if a != 0xf81f) > 2000 and max((v >> 11) for v in g if v != 0xf81f) <= 11,
      'a greyed button: dark (red at most 11 of 31)')
check([i for i in range(9) if i != 4 and S['SELTAB_A'][i] != S['LOOKS_A'].index([i % 3, i // 3])] == [],
      'the selection table: [left + 3 x right] -> the image with those looks')
check(decoded[1] != decoded[0] and decoded[2] != decoded[0] and decoded[1] != decoded[2], 'the lit variants differ')
check(decoded[1][:W * H // 2].count(0xf81f) == decoded[0][:W * H // 2].count(0xf81f), 'lit left: same shape')
side = lambda px, left: [px[y * W + x] for y in range(H) for x in (range(0, W // 2) if left else range(W // 2, W))]
check(side(decoded[1], False) == side(decoded[0], False) and side(decoded[2], True) == side(decoded[0], True),
      'a lit button changes its own side only')
# the lookup on the interpreter: entered as the stock does (its head: 'sts.l macl,@-r15' done, r4 = id)
for i in range(CMAX - FIRST):
    c = CPU(bytearray(O))
    c.r[15] = 0x0fff0000
    c.r[4] = FIRST + i
    reent = []
    c.stubs[0x08b29728] = lambda cpu_: reent.append(cpu_.r[4])     # the stock lookup's re-entry: the call ends there
    c.call(S['ma_lookup'], max_steps=12000000)
    check(reent == [i], 'lookup %d re-enters the stock with r4 = the index' % i)
    got = []
    for k in range(W * H // 2):
        w_ = c.peek32(S['SLOT_A'] + 4 * k)
        got += [w_ & 0xffff, w_ >> 16]
    check(got == decoded[i], 'lookup unpacks image %d into the slot' % i)
    check(c.peek32(S['LAST_A']) == S['TAG0_A'] + i, 'lookup: tag %d' % i)

# 3 ma_touch
REGION, MODE = 0x0c0e75bc, 0x0ba371d4
RAW = 0x0b6c7a28
def touch(touching, x, y, mode=1, region=0x1e):
    c = CPU(bytearray(O))
    log = []
    c.stubs[S['TOUCH_PREV_A']] = lambda cpu_: log.append((cpu_.r[4], cpu_.r[5], cpu_.r[6], cpu_.r[7]))
    c.poke32(MODE, mode); c.poke32(REGION, region)
    c.wb(RAW + 0x5e, 0x11); c.wb(RAW + 0x5d, 0x02)
    c.call(S['ma_touch'], args=(touching, x, y, RAW), max_steps=400)
    return log, c.peek32(REGION), c.rb(RAW + 0x5e), c.rb(RAW + 0x5d)

lg, rg, b5e, b5d = touch(1, LSX + 30, TY + 20)
check(lg == [] and rg == S['REG_L'] and b5e == 0x15 and b5d == 0x02, 'left button: region, Rev1 set: %s' % ((lg, hex(rg), hex(b5e), hex(b5d)),))
lg, rg, b5e, b5d = touch(1, RSX + 30, TY + 40)
check(lg == [] and rg == S['REG_R'] and b5e == 0x11 and b5d == 0x82, 'right button: region, Fwd1 set')
for x, y in ((LSX, TY), (LSX + BW - 1, TY + BH - 1), (RSX, TY), (RSX + BW - 1, TY + BH - 1)):
    lg, rg, _, _ = touch(1, x, y)
    check(lg == [] and rg in (S['REG_L'], S['REG_R']), 'edge (%d,%d) is ours' % (x, y))
for x, y, why in ((LSX - 1, 130, 'left of left'), (LSX + BW, 130, 'right of left'), (300, 130, 'phase meter'), (RSX - 1, 130, 'left of right'),
                  (RSX + BW, 130, 'right of right'), (120, TY - 1, 'above'), (120, TY + BH, 'below'), (712, 38, 'PERFORM button')):
    lg, rg, b5e, b5d = touch(1, x, y)
    check(lg == [(1, x, y, RAW)] and rg == 0x1e and b5e == 0x11 and b5d == 0x02, '%s: on to the previous handler' % why)
lg, rg, _, _ = touch(1, LSX + 30, 130, mode=7)
check(lg == [(1, LSX + 30, 130, RAW)], 'PERFORM screen: on')
lg, rg, b5e, b5d = touch(1, 300, 300, region=S['REG_L'])
check(lg == [] and rg == S['REG_L'] and b5e == 0x15, 'held on the left button (finger moved): the key stays pressed')
lg, rg, b5e, b5d = touch(1, 300, 300, region=S['REG_R'])
check(lg == [] and rg == S['REG_R'] and b5d == 0x82, 'held on the right button: the key stays pressed')
lg, rg, _, _ = touch(1, LSX + 30, 130, region=0x1d)
check(lg == [(1, LSX + 30, 130, RAW)], 'a dead region: on')
lg, rg, _, _ = touch(0, LSX + 30, 130, region=S['REG_L'])
check(lg == [(0, LSX + 30, 130, RAW)], 'the release: on (the stock resets the region)')

# 4 ma_ui
GETNODE, SETIMAGE = 0x08db57b4, 0x08db580a
def ui(region, cur_img, screen=0x0b206838, track=3, back=40, fwd=40):
    c = CPU(bytearray(O))
    log = []
    node = 0x0b20700c
    c.stubs[S['UI_PREV_A']] = lambda cpu_: log.append('prev')
    c.stubs[S['refresh_jtab']] = lambda cpu_: log.append(('jtab', cpu_.r[4]))
    def avail(cpu_):
        log.append(('avail', cpu_.r[4])); cpu_.r[0] = (back if cpu_.r[4] == 1 else fwd) & 0xffffffff
    c.stubs[S['bj_avail']] = avail
    c.poke32(S['PSTATE'], track)
    jt = 0xa0000000 | S['JTAB']
    for k, (n, d) in enumerate(((1, 1), (1, 0))):
        c.poke32(jt + 8 + 8 * k, n); c.poke32(jt + 12 + 8 * k, d)
    c.poke32(S['SEL_A'], 0x77)
    c.poke32(S['RANGE_PREV'], 0x55); c.poke32(S['JT_CUR'], 0x66)
    def getnode(cpu_):
        log.append(('getnode', cpu_.r[4], cpu_.r[5])); cpu_.r[0] = node
    def setimage(cpu_):
        log.append(('setimage', cpu_.r[4], cpu_.r[5], cpu_.r[6]))
    c.stubs[GETNODE] = getnode; c.stubs[SETIMAGE] = setimage
    c.poke32(S['MAIN_SCREEN_VAR'], screen); c.poke32(REGION, region)
    c.poke32(node + 0x44, cur_img)
    for i in range(8, 15): c.r[i] = 0x1000 + i
    c.call(S['ma_ui'], max_steps=800)
    keep = all(c.r[i] == 0x1000 + i for i in range(8, 15))
    check(c.peek32(S['RANGE_PREV']) == 0x55 and c.peek32(S['JT_CUR']) == 0x66, "ma_ui: build_range's own words untouched (the table is its refresh_jtab's)")
    if screen:
        check(c.peek32(S['SEL_A']) == (log[-1][3] if log[-1][0] == 'setimage' else cur_img) - FIRST, 'SEL_A = the image shown')
    return log, keep

SCR, N = 0x0b206838, S['MAIN_NODE']
AV = [('avail', 1), ('avail', 0)]
for region, want in ((0x1e, 0), (S['REG_L'], 1), (S['REG_R'], 2), (0x1d, 0), (0x29, 0)):
    lg, keep = ui(region, 0x16b)
    check(lg == ['prev', ('jtab', 1)] + AV + [('getnode', SCR, N), ('setimage', SCR, N, FIRST + want)] and keep,
          'region %#x: refresh_jtab(1), SetImage %d: %s' % (region, FIRST + want, lg))
    lg, keep = ui(region, FIRST + want)
    check(lg == ['prev', ('jtab', 1)] + AV + [('getnode', SCR, N)] and keep, 'region %#x: already right, no SetImage' % region)
    lg, keep = ui(region, 0x16b, track=0, back=0, fwd=0)
    check(lg == ['prev', ('jtab', 1), ('getnode', SCR, N), ('setimage', SCR, N, FIRST + want)] and keep,
          'region %#x, no track: no bj_avail, no grey' % region)
# the grey: (region, back, forward) -> (left look, right look); a count of 1 needs 1 beat buffered
LK = [tuple(v) for v in S['LOOKS_A']]
for region, back, fwd, want in ((0x1e, 0, 40, (2, 0)), (0x1e, 40, 0, (0, 2)), (0x1e, 0, 0, (2, 2)), (0x1e, 1, 1, (0, 0)),
                                (S['REG_L'], 0, 5, (2, 0)), (S['REG_L'], 5, 0, (1, 2)), (S['REG_L'], 0, 0, (2, 2)),
                                (S['REG_R'], 0, 5, (2, 1)), (S['REG_R'], 5, 0, (0, 2)), (S['REG_R'], 0, 0, (2, 2)),
                                (0x1e, -3, 40, (2, 0)), (0x1e, 40, -1, (0, 2))):
    lg, keep = ui(region, 0x16b, back=back, fwd=fwd)
    check(lg == ['prev', ('jtab', 1)] + AV + [('getnode', SCR, N), ('setimage', SCR, N, FIRST + LK.index(want))] and keep,
          'region %#x, %d back / %d forward buffered: looks %s: %s' % (region, back, fwd, want, lg))
lg, keep = ui(0x1e, 0x16b, screen=0)
check(lg == ['prev', ('jtab', 1)] and keep, 'no screen object: the previous refresh and the table only')

# 5 the CUE/LOOP CALL -> MEMORY - DELETE connector line
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
LOOKUP_FN, IMGDIR, KEY = 0x08b29708, 0x08100000, 0xf81f


def cpu_for(img):
    c = CPU(bytearray(img))
    c.r[15] = 0x0fff0000
    c.ram.update({DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])})
    return c


def lookup(c, i):
    c.r = [0] * 15 + [0x0fff0000]
    r = c.call(LOOKUP_FN, [i & 0xffffffff], max_steps=20_000_000)
    if r == 0:
        return None
    w, h, pix = c.read(r + 4, 2), c.read(r + 6, 2), c.peek32(r + 12)
    return r, w, h, pix, [c.read(pix + 2 * k, 2) for k in range(w * h)]


rom = lambda a: a - (DATA_RAM - DATA_ROM) if DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM) else a
mtab = rom(u32(O, 0x08e3be4c + 0x38))
nrec = lambda d, k: struct.unpack_from('<hhH', d, rom(u32(d, mtab + 4 * k)) - B + 8)
LN_W, LN_H = S['LN_WH']
lr = IMGDIR + 44 * S['LN_LINE_IMG']
LW, LH = struct.unpack_from('<HH', A, lr - B + 4)
LPX = list(struct.unpack_from('<%dH' % (LW * LH), A, IMGDIR + u32(A, lr + 32) - B))
check(nrec(A, 56) == (614, 131, 0x16b) and (LW, LH) == (72, 25) and
      [(k % LW, k // LW) for k, v in enumerate(LPX) if v != KEY] == [(36, y) for y in range(4, 21)] and
      {v for v in LPX if v != KEY} == {0x6c33}, 'stock node 56 = 0x16b: the 1 x 17 line, column 36, rows 4..20, 0x6c33')
check([nrec(O, k) for k in range(64, 70)] == [nrec(A, k) for k in range(64, 70)] and
      [nrec(O, k)[2] for k in range(64, 70)] == S['LN_IDS'] and {nrec(O, k)[:2] for k in range(64, 70)} == {(614, 78)},
      'main nodes 64..69 (the right CALL arrow) untouched, at panel (614, 78) = 53 rows above node 56\'s stock place')
cA, cO = cpu_for(A), cpu_for(O)
seq = S['LN_IDS'] + [S['LN_IDS'][0], S['LN_IDS'][3], S['LN_IDS'][0]]
for i in seq:
    a, o = lookup(cA, i), lookup(cO, i)
    ok = (a is not None and o is not None and (a[1], a[2]) == (72, 53) and (o[1], o[2]) == (LN_W, LN_H) == (72, 78) and
          o[3] == S['LN_SLOT'] and o[0] == S['LN_REC'] and o[4][:72 * 53] == a[4] and o[4][72 * 53:] == LPX)
    check(ok, 'id %#x: the arrow (as in the input) + the 0x16b line below, 72 x 78 in LN_SLOT' % i)
    if ok:
        ink = [(k % 72, k // 72) for k in range(72 * 53, 72 * 78) if o[4][k] != KEY]
        scr = sorted({(98 + 614 + x, 76 + 78 + y) for x, y in ink})
        check(scr == [(748, y) for y in range(211, 228)], 'id %#x: the line on screen at x 748, y 211..227' % i)
    check(cO.peek32(S['LN_LAST']) == i, 'id %#x: the tag' % i)
# the other ids: as in the input (every stock id and the earlier stages' ids; our three arrows: section 2)
bad = [i for i in range(FIRST) if i not in S['LN_IDS'] and lookup(cA, i) != lookup(cO, i)]
check(not bad, 'every other id as in the input: %s' % [hex(i) for i in bad[:8]])
check(lookup(cO, -1) is None and lookup(cO, 4000) is None, 'unknown ids: r0 = 0')
# an arrow record of another size: passed through untouched (no copy, no line)
O2 = bytearray(O)
struct.pack_into('<H', O2, IMGDIR + 44 * S['LN_IDS'][1] + 6 - B, 52)
c2 = cpu_for(O2)
o = lookup(c2, S['LN_IDS'][1])
check(o is not None and o[0] == IMGDIR + 44 * S['LN_IDS'][1] and (o[1], o[2]) == (72, 52) and c2.peek32(S['LN_LAST']) == 0xffffffff,
      'an arrow of another size: its own record, no line')
check(S['LN_SLOT'] % 32 == 0 and S['LN_SLOT'] >= B + len(O) and S['LN_SLOT'] + S['LN_SZ'] <= 0x09520000 and
      (S['LN_SLOT'] >= S['SLOT_A'] + S['SLOT_A_SZ'] or S['LN_SLOT'] + S['LN_SZ'] <= S['SLOT_A']) and
      (S['LN_SLOT'] >= S['SLOT'] + S['SLOT_SZ'] or S['LN_SLOT'] + S['LN_SZ'] <= S['SLOT']), 'LN_SLOT in free RAM, clear of both slots')

print('RESULT: ARROWS %s' % ('OK' if not fails else 'FAIL (%d)' % fails))
sys.exit(1 if fails else 0)
