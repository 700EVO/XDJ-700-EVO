#!/usr/bin/env python3
"""Verify the shortcut panel with the firmware's own GUI loader (FUN_08d29634) in the SH-4 emulator:
* every stock object is loaded as in stock: the 597 objects up to the last panel (0x000..0x254) at the same global
  index, the 4 after it (background, screen stack, 2 layers) at index + SHIFT, all with the same type, visibility,
  box, image, ... and parent (by index);
* the shortcut panel is the screen stack's child right above the background, hidden, with the private class;
* every node object matches its MK2 record (type, image id, position, size, selector state);
* the loader leaves our descriptor, node records and tables alone, and the GUI pool has room;
* the WAVEFORM COLOR art (wf_art.py) changes only what it should: BLUE only its caption (MONO: frame and blue swatch kept); RGB its 4 right corner pixels (now
  BLUE's straight border); 3BAND = RGB's frame with Ruby's bar and its own caption; the PLAYHEAD art (ph_art.py) is
  (SC_PH_PLACE=media) the side-by-side CENTER | LEFT made of the WAVEFORM COLOR frames (BLUE's left
  edge and separator, RGB's right edge, each row's own texture) but its captions, or (SC_PH_PLACE=phase) the stacked
  HOT CUE / BEAT JUMP toggle but its captions; its label the MK2's label glyphs; its place: x 476..594, the
  media panel's margin before the divider, the divider and the panel right of x 594 as the stock MK2 panel;
* the extended image lookup serves our ids with the source pixels (a transparent pixel transparent or black) and every
  stock id as before;
* the panel rendered offline from the loaded objects through the emulated lookup, the 700's way (transparent pixels
  leave the frame buffer alone; a later node lies beneath), equals the MK2 panel drawn from its own directory (with the
  re-composed WAVEFORM COLOR buttons) in every tried combination of button states, and no pixel of any image's
  rectangle is left unpainted (nothing of a screen before can show through).
usage: verify_panel.py <stock app> <patched app> <xdj1000mk2 app> <"Ruby" xdj1000mk2 app> [--render out.png]
       [--render-ph DIR] (DIR/ph_usb_center.png, ph_usb_left.png, ph_nomedia.png - the loaded panel rendered with
       PLAYHEAD CENTER / LEFT and with no media: WAVEFORM COLOR + PLAYHEAD disabled, the launchers greyed)
       (reads <patched app>.syms.json)"""
import os, sys, json, struct, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import wf_art
import ph_art
import rb_art
import st_art

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
ROOT, POOL, POOLSZ = 0x0c800000, 0x0b1f8a48, 0x100000   # the GUI pool as the firmware sets it up (0x08d1e060)
POOL_USED = 0x0e733868
LOOKUP_FN, IMGDIR_700, N_IMG_700 = 0x08b29708, 0x08100000, 1019
MK2_DESC, DM, IMGDIR_MK2 = 0x095c9960, 0xa5d6188, 0x08120000
OBJ_T = {0: 0x09, 1: 0x0a, 3: 0x03, 5: 0x0e, 6: 0x0b}  # node record type -> object type
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


def load(path):
    img = bytearray(open(path, 'rb').read())
    cpu = CPU(img)
    cpu.ram.update({DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])})
    cpu.r[15] = 0x0fff0000
    cpu.call(0x08d290e6, [0, POOL, POOLSZ])          # node pool
    cpu.call(0x08dfc96c, [ROOT])                      # root window ctor
    ok = cpu.call(0x08d29634, [ROOT], max_steps=80_000_000)
    total = cpu.read(ROOT + 0x34, 2)
    arr = cpu.peek32(ROOT + 0x30)
    objs = [cpu.peek32(arr + 4 * i) for i in range(total)]
    return cpu, ok, total, objs


def snap(cpu, objs, o):
    gi = {x: i for i, x in enumerate(objs)}
    t = cpu.rb(o + 4)
    par = cpu.peek32(o + 8)
    s = dict(t=t, vis=cpu.peek32(o + 0xc), parent=gi.get(par, 'ROOT' if par == ROOT else hex(par)),
             box=tuple(cpu.read(o + k, 2) for k in (0x18, 0x1a, 0x1c, 0x1e)), gi=cpu.read(o + 6, 2))
    if t == 0x0a:
        s['img'] = cpu.peek32(o + 0x44); s['key'] = cpu.peek32(o + 0x48)
    if t in (0x0b, 0x0e, 0x11, 0x14, 0x17):
        s['nkids'] = cpu.read(o + 0x2a, 2)
    if t == 0x0b:
        s['sel'] = cpu.rb(o + 0x2c)
    if t in (0x17, 0x18):
        s['ndesc'] = cpu.read(o + 0x34, 2)
    return s


syms = json.load(open(sys.argv[2] + '.syms.json'))
c0, ok0, t0, o0 = load(sys.argv[1])
c1, ok1, t1, o1 = load(sys.argv[2])
check(ok0 == 1 and ok1 == 1, f"loader returned {ok0} (stock) / {ok1} (patched)")
check(t0 == syms['TOTAL_OLD'] and t1 == syms['TOTAL'] and all(o1),
      f"totals {t0:#x} -> {t1:#x} (want {syms['TOTAL']:#x}), no NULL object slots")
print(f"  steps stock {c0.steps}, patched {c1.steps}")

F, P, N, SH = syms['FIRST_NEW_GI'], syms['PANEL_GI'], syms['NNODE'], syms['SHIFT']
new = lambda g: g if g < F else g + SH                  # where a stock object is in the patched tree
s0 = [snap(c0, o0, o) for o in o0]
s1 = [snap(c1, o1, o) for o in o1]


def moved(s):
    s = dict(s)
    if isinstance(s['parent'], int):
        s['parent'] = new(s['parent'])
    s['gi'] = new(s['gi']) if s['gi'] < 0xffff else s['gi']
    return s


STACK = new(0x256)
diff = []
for g in range(t0):
    a, b = moved(s0[g]), s1[new(g)]
    if g == 0x256:                                      # the screen stack: one child more
        a['nkids'] += 1
    if a != b:
        diff.append(g)
check(not diff, f"all {t0} stock objects as in stock (0x000..{F - 1:#x} in place, {F:#x}..{t0 - 1:#x} at +{SH}): "
                f"{len(diff)} differ{'' if not diff else ' e.g. ' + hex(diff[0])}")
for gi, nd, what in ((0x13f, 253, 'perform'), (0x249, 109, 'info bar'), (0x254, 10, 'top bar / nav')):
    check(s1[gi]['t'] == 0x17 and s1[gi].get('ndesc') == nd, f"{what} panel still at {gi:#x} ({nd} nodes)")
check(s1[STACK]['t'] == 0x14 and s1[STACK]['nkids'] == 9 and s1[t1 - 1]['t'] == s1[t1 - 2]['t'] == 0x11,
      f"the screen stack at {STACK:#x} with 9 children; the 2 layers are still the last objects")

p = s1[P]
check(p['t'] == 0x17 and p.get('ndesc') == N and p['parent'] == STACK and p['vis'] == 0 and p['box'] == (4, 4, 800, 319),
      f"shortcut panel at {P:#x}: type {p['t']:#x}, {p.get('ndesc')} nodes, in the screen stack, hidden, box {p['box']}")
kids = c1.peek32(o1[STACK] + 0x24)
order = [o1.index(c1.peek32(kids + 4 * k)) for k in range(9)]
check(order[:2] == [new(0x255), P], f"drawn right above the background (stack children {[hex(g) for g in order]})")
check(all(F <= s1[i]['parent'] <= P for i in range(F, P) if isinstance(s1[i]['parent'], int)) and
      all(isinstance(s1[i]['parent'], int) for i in range(F, P)), f"objects {F:#x}..{P - 1:#x} are the panel's subtree")
vt = c1.peek32(o1[P])
check(vt == 0xa0000000 | syms['VT'], f"panel object's class vtable {vt:#x} = the private copy {syms['VT']:#x}")
check(c1.peek32(o1[0x254]) == 0xa8071438, "the stock nav panel keeps its own class")

mk2 = open(sys.argv[3], 'rb').read()
ruby = open(sys.argv[4], 'rb').read()
APPS = {'mk2': mk2, 'ruby': ruby}
m16 = lambda a: struct.unpack_from('<H', mk2, a - B)[0]
m32 = lambda a: struct.unpack_from('<I', mk2, a - B)[0]
remap = {(src, old): new for src, old, new in syms['remap']}
IMG0, CMAX, EXTDIR = syms['IMG0'], syms['CMAX'], syms['EXTDIR']
KEY = 0xf81f
art = wf_art.compose(mk2, ruby)
# PHASE METER STACKED: TYPE 2 is the middle segment (st_art.middle), the third tile STACKED
# TW_PM_STACKED=0 (s17 syms "PM_STACKED": 0): no STACKED tile, TYPE 2 its MK2 art - checked that way
PM_ST = syms.get('PM_STACKED', 1) != 0
ST_PX = st_art.compose(mk2) if PM_ST else {}     # (the STACKED icon data is optional, TW_PM_STACKED=0 never uses it)
for _k in range(4 if PM_ST else 0):
    art[('mk2', st_art.TYPE2 + _k)] = ST_PX[('mid', _k)]


FRAME, FRAME_NODE, FRAME_IMG = [tuple(r) for r in syms['FRAME']], syms['FRAME_NODE'], syms['FRAME_IMG']


def source_pixels(old, app='mk2'):
    """(w, h, pixels) of a source image: the MK2's / Ruby's (the WAVEFORM COLOR ones re-composed), PLAYHEAD's, or a
    strip of the MK2's panel frame"""
    if app == 'ph':
        return (ph_art.LABEL_W, ph_art.LABEL_H, ph['label']) if old == PH_LABEL else \
            (*ph_art.size(PH_SIDE), ph[4 if GREY and old == PH_DIS else old])
    if app == 'st':
        return st_art.W, st_art.H, ST_PX[('st', old - st_art.TYPE2)]
    if app == 'frame':
        fw, _, fp = source_pixels(FRAME_IMG)
        x, y, w, h = FRAME[old]
        return w, h, [fp[(y + yy) * fw + x + xx] for yy in range(h) for xx in range(w)]
    im = APPS[app]
    mr = IMGDIR_MK2 + old * 44
    w, h = struct.unpack_from('<HH', im, mr + 4 - B)
    raw = struct.unpack_from(f'<{w * h}H', im, IMGDIR_MK2 + struct.unpack_from('<I', im, mr + 32 - B)[0] - B)
    return w, h, art.get((app, old)) or list(raw)

# node objects (post-order: descriptor node j = object F + j) against their sources: the MK2's shortcut panel; the
# 3BAND button = a copy of the MK2's BLUE button (records 66..72) right after RGB (139 px right of BLUE) with the Ruby
# app's images; the PLAYHEAD label + button (ph_art.py): SC_PH_PLACE=media (default) right of MY SETTINGS
# SAVE in the media panel (MY SETTINGS section), SC_PH_PLACE=phase (research) right of PHASE METER, in its section
tab = m32(MK2_DESC + 0x38) - DM
src = [tuple(x) for x in syms['node_src']]
PH_LABEL, PH_GROUP = syms['PH_LABEL'], -1
GREY, PH_DIS = syms.get('GREY', False), syms.get('PH_DIS')     # GREY_MK2=1: PLAYHEAD state 4 (disabled), the
PH_SIDE = syms.get('PH_SIDE', False)                            # WAVEFORM COLOR state 4 / browse jumps' state 2 art kept
PH_DROP = {int(k): v for k, v in syms.get('PH_DROP', {}).items()}   # side by side: states 2 / 3 show 0 / 1's art
ph = ph_art.compose(mk2, grey=GREY, side=PH_SIDE)


WF_DROP = {int(k): v for k, v in syms['WF_DROP'].items()}    # WAVEFORM COLOR states 4 / 5 -> state 0's node
WF_GROUPS = {v + 1 for v in WF_DROP.values()}
BR_DROP = {int(k): v for k, v in syms['BR_DROP'].items()}    # the browse jumps' state 2 -> state 0's node


def want(j):
    """node j's source: (record type, x, y, image (source, id)); x, y, image None if it is no image"""
    if j in WF_DROP or j in BR_DROP:
        return want(WF_DROP.get(j, BR_DROP.get(j)))
    s_, k = src[j]
    if s_ == 'ph':
        return (6, None, None, None) if k == PH_GROUP else \
            (1, syms['PH_X'], syms['PH_LABEL_Y'] if k == PH_LABEL else syms['PH_Y'], ('ph', PH_DROP.get(k, k)))
    if s_ == 'st':                                  # STACKED: TYPE 2's record (node 6..9 / group 10) at x 165
        if k == -1:
            return 6, None, None, None
        r = next(m32(tab + 4 * j) - DM for j in range(6, 10) if m32(m32(tab + 4 * j) - DM + 12) == k)
        return 1, 165, m16(r + 10), ('st', k)
    if s_ == 'frame':
        r = m32(tab + 4 * FRAME_NODE) - DM
        return 1, m16(r + 8) + FRAME[k][0], m16(r + 10) + FRAME[k][1], ('frame', k)
    r = m32(tab + 4 * k) - DM
    if m32(r) != 1:
        return m32(r), None, None, None
    return 1, m16(r + 8) + (syms['BAND3_DX'] if s_ == 'ruby' else 0), m16(r + 10), (s_, m32(r + 12))


wants = [want(j) for j in range(N)]
mt = [w[0] for w in wants]
check(syms['BAND3_DX'] == 139, "3BAND 139 px right of BLUE: right after RGB's 69 columns, as RGB follows BLUE's 70")
at = {s_: i for i, s_ in enumerate(src)}
NF = len(FRAME)
PHN = [PH_LABEL] + ([PH_DIS] if GREY else []) + [3, 2, 1, 0, PH_GROUP]
# where PLAYHEAD goes: SC_PH_PLACE=media (default) the end of the MK2's MY SETTINGS section
# (container 64), right of SAVE at the MK2's LOAD -> SAVE pitch on the MY SETTINGS label's line / LOAD + SAVE's row, all
# read here from the MK2's own records 55 / 56 / 60; phase (research) the end of the PHASE METER section (container 11)
# at x 234
PH_PLACE = syms.get('PH_PLACE', 'phase')
check(PH_PLACE == os.environ.get('SC_PH_PLACE', 'media'), f"(2026-12-04, PH-B) the build's PLAYHEAD place {PH_PLACE} = SC_PH_PLACE's ({os.environ.get('SC_PH_PLACE', 'media')}; default media: the side-by-side button)")
_xy = lambda j: (m16(m32(tab + 4 * j) - DM + 8), m16(m32(tab + 4 * j) - DM + 10))
if PH_PLACE == 'media':
    PH_SEC = 64
    (_lx, _ly), (_ax, _ay), (_bx, _by) = _xy(55), _xy(56), _xy(60)
    PH_WANT = (_bx + (_bx - _ax), _by, _ly)
    check(m32(m32(tab + 4 * PH_SEC) - DM) == 5 and m32(m32(tab + 4 * 54) - DM) == 5 and
          [m32(m32(tab + 4 * j) - DM + 12) for j in (55, 56, 60)] == [0x581, 0x555, 0x57c] and
          PH_WANT == (472, 133, 114) and (syms['PH_X'], syms['PH_Y'], syms['PH_LABEL_Y']) == PH_WANT,
          f"T5-3 PLAYHEAD in the MEDIA panel: label node ({syms['PH_X']},{syms['PH_LABEL_Y']}) on the MK2's MY SETTINGS "
          f"label line, button ({syms['PH_X']},{syms['PH_Y']}) = SAVE ({_bx},{_by}) + the LOAD -> SAVE pitch {_bx - _ax}")
else:
    PH_SEC = 11
    check(PH_PLACE == 'phase' and (syms['PH_X'], syms['PH_Y'], syms['PH_LABEL_Y']) == (234, 46, 27),
          f"PLAYHEAD right of PHASE METER (SC_PH_PLACE={PH_PLACE}, research): x 234, y 46 / 27")
STN = [('st', st_art.TYPE2 + k) for k in range(4)]
if PM_ST:
    check(sorted(src[at[('mk2', 11)] - 5:at[('mk2', 11)] - 1]) == STN and src[at[('mk2', 11)] - 1] == ('st', -1) and
          syms.get('ST_G') == at[('st', -1)] and syms.get('ST_X') == 165,
          "(T6-12) the STACKED tile's 4 images + group right before the PHASE METER section's container (MK2 node 11), x 165")
else:
    check(syms.get('PM_STACKED') == 0 and not any(s_ == 'st' for s_, _ in src) and 'ST_G' not in syms and 'ST_X' not in syms
          and [m for m in src if m[0] == 'mk2' and m[1] in range(6, 12)] == [('mk2', j) for j in range(6, 12)],
          "(TW_PM_STACKED=0) no STACKED tile: no 'st' node, no ST_G / ST_X, the MK2's PHASE METER nodes 6..11 in order")
check(len(src) == N == (125 if PM_ST else 120) + GREY + NF and [src[at[('mk2', 79)] + 1 + i] for i in range(7)] == [('ruby', j) for j in range(66, 73)]
      and [src[at[('mk2', PH_SEC)] - len(PHN) + i] for i in range(len(PHN))] == [('ph', k) for k in PHN]
      and src[at[('mk2', FRAME_NODE - 1)] + 1:][:NF + 1] == [('frame', k) for k in range(NF)] + [('mk2', FRAME_NODE + 1)]
      and sum(s_ == 'mk2' for s_, _ in src) == 107 and ('mk2', FRAME_NODE) not in at and syms['PH_G'] == at[('ph', PH_GROUP)],
      f"{N} nodes: the MK2's 108 + the 3BAND button (7) right after the RGB button + the PLAYHEAD label and button "
      f"({len(PHN)}) "
      f"at the end of the {'MY SETTINGS' if PH_SEC == 64 else 'PHASE METER'} section, the frame image (node {FRAME_NODE}) as {NF} strips in its place")
# the frame strips: whole 8-px blocks inside the frame, disjoint, holding every non-black pixel of the MK2's frame (so
# the strips over the black fill are the frame; the offline render below draws the MK2's whole frame image to compare)
fw, fh, fp = source_pixels(FRAME_IMG)
cover = [0] * (fw * fh)
for x, y, w, h in FRAME:
    for p in (yy * fw + xx for yy in range(y, y + h) for xx in range(x, x + w)):
        cover[p] += 1
check((fw, fh) == (768, 288) and all(x % 8 == w % 8 == 0 and w and h and x + w <= fw and y + h <= fh for x, y, w, h in FRAME)
      and max(cover) == 1 and all(cover[p] for p in range(fw * fh) if fp[p]),
      f"panel frame: {NF} strips of whole 8-px blocks, disjoint, every non-black pixel of the MK2's 768 x 288 frame; "
      f"{2 * sum(w * h for _, _, w, h in FRAME)} bytes instead of {2 * fw * fh}")
bad = [j for j in range(N) if s1[F + j]['t'] != OBJ_T[mt[j]]]
check(not bad, f"all {N} node objects have the type of their source record (text {mt.count(0)}, image {mt.count(1)}, "
               f"fill {mt.count(3)}, container {mt.count(5)}, group {mt.count(6)}){'' if not bad else ' bad ' + str(bad[:5])}")
shift = {int(j): n for j, n in syms['shift'].items()}  # segment buttons moved left (their transparent columns too)
bad = []
for j in range(N):
    t, x, y, key = wants[j]
    if t != 1:
        continue
    s = s1[F + j]
    w, h, _ = source_pixels(key[1], key[0])
    x0, y0, x1, y1 = s['box']
    if s['img'] != remap[key] or (x1 - x0, y1 - y0) != (w, h) or (x0, y0) != (x - shift.get(j, 0), y):
        bad.append(j)
check(not bad, f"every image object: remapped id, source position (the {len(shift)} images of the segment buttons "
               f"before another one {len(shift) and min(shift.values())}..{len(shift) and max(shift.values())} px "
               f"left), size of its image{'' if not bad else ' bad ' + str(bad[:5])}")
bad = []
for j in range(N):                                      # text nodes: the MK2 record's box; the media name at the x the
    if mt[j] != 0:                                      # MK2's refresh gives it once its badge is set (0x162)
        continue
    r = m32(tab + 4 * src[j][1]) - DM
    box = (syms['MEDIA_X'] if j == syms['MEDIA_NODE'] else m16(r + 8), m16(r + 10), m16(r + 12), m16(r + 14))
    if s1[F + j]['box'] != box:
        bad.append((j, s1[F + j]['box'], box))
check(not bad and syms['MEDIA_X'] == 0x162, f"every text node in its MK2 box, the media name moved to x 0x162 as the "
                                            f"MK2's refresh does{'' if not bad else ' bad ' + str(bad[:3])}")
M1, M2 = syms['MEDIA_NODE'], syms['MEDIA2_NODE']        # line 2 of the media area
check(src[M1] == ('mk2', 0x33) and src[M2] == ('mk2', 0x34) and mt[M2] == 0 and
      s1[F + M2]['box'] == (0x144, 0x36, 0x25a, 0x51) and s1[F + M2]['vis'] == s1[F + M1]['vis'] and
      s1[F + M2]['t'] == s1[F + M1]['t'],
      f"line 2 of the media area (the stick's name, T3vis #11): the MK2's text node 0x34, its box x 0x144..0x25a y "
      f"0x36..0x51, shown as node 0x33 {s1[F + M2]['box']} vis {s1[F + M2]['vis']}")
bad = [j for j in range(N) if mt[j] == 6 and s1[F + j]['sel'] != 0]
check(not bad, f"every button group starts in state 0 (the refresh sets them){'' if not bad else ' bad ' + str(bad[:5])}")

# the loader leaves our descriptor, node records and tables alone (it only fills the image directory's runtime
# fields, as it does in the stock directory, and the unpacker its LAST word)
SLOT, SLOT_SZ, LAST = syms['SLOT'], syms['SLOT_SZ'], syms['LAST']
ours = [w for w in c1.writes if syms['AREA'] <= w[0] < syms['AREA_END']]
hit = [w for w in ours if not EXTDIR <= w[0] < EXTDIR + 44 * (CMAX - IMG0) and w[0] != LAST]
check(not hit, f"loader writes into the area: {len(ours)}, all inside the image directory runtime fields or LAST"
               f"{'' if not hit else ' - also at ' + hex(hit[0][0])}")
pu0, pu1 = c0.peek32(POOL_USED), c1.peek32(POOL_USED)
check(pu1 < POOLSZ // 2, f"GUI pool use {pu0:#x} -> {pu1:#x} of {POOLSZ:#x}")


# the WAVEFORM COLOR art, against the source images it is made of
W, H = wf_art.W, wf_art.H


def inside(p, box):
    return box[0] <= p % W < box[2] and box[1] <= p // W < box[3]


bad = []
for k in range(6):
    blue, rgb, band = (wf_art.image(a, i) for a, i in ((mk2, 0x585 + k), (mk2, 0x58b + k), (ruby, 0x585 + k)))
    nr, n3 = art[('mk2', 0x58b + k)], art[('ruby', 0x585 + k)]
    # MONO = BLUE's frame and blue swatch unchanged outside the caption box, the caption box
    # erased with the row's texture and "MONO" inked into it (>= 100 pixels away from that texture, as a 4-letter MK2
    # caption has: about 260 measured), nothing else changed
    nm = art.get(('mk2', 0x585 + k))
    if nm is None:
        bad.append((k, 'MONO missing'))
    else:
        er = wf_art.erase(blue)
        if any(nm[p] != blue[p] for p in range(W * H) if not inside(p, wf_art.ERASE)):
            bad.append((k, 'MONO: frame / swatch changed'))
        if sum(nm[p] != er[p] for p in range(W * H) if inside(p, wf_art.ERASE)) < 100:
            bad.append((k, 'MONO caption'))
        if nm == blue:
            bad.append((k, 'MONO = BLUE'))
    corner = {y * W + x for y in (0, 1, 51, 52) for x in (67, 68)}
    for p in range(W * H):
        cap = inside(p, wf_art.ERASE)
        ok = nr[p] == (blue[p + 1] if p % W == 68 and p in corner else rgb[p - 4] if p in corner else rgb[p]) and \
            (cap or n3[p] == (band[p] if inside(p, wf_art.BAR) else rgb[p]))
        if not ok:
            bad.append((k, p % W, p // W))
    # 3BAND's caption: inked pixels inside the erased box, as many as an MK2 caption of 5 letters has
    if sum(n3[p] != n3[(p // W) * W + 2 + (p % W - 2) % 4] for p in range(W * H) if inside(p, wf_art.ERASE)) < 150:
        bad.append((k, 'caption'))
check(not bad, "WAVEFORM COLOR art: MONO = the MK2's BLUE + its caption MONO (T6-5); RGB = the MK2's but its right corners (BLUE's straight border); "
               "3BAND = RGB's frame + Ruby's bar + its caption in the MK2's caption font"
               f"{'' if not bad else ' bad ' + str(bad[:4])}")

# the PLAYHEAD art: the button = the MK2's HOT CUE / BEAT JUMP toggle of its state (two rows dropped), but its two
# captions (each half's box: one colour per row, plus the new word's ink) and, LEFT-selected, the HOT-CUE-selected
# art's 3-px corners; the selected half (CENTER = top, LEFT = bottom) is the light one; the label = the MK2's label
# glyphs, column for column
if not PH_SIDE:                                 # (SC_PH_PLACE=phase: the stacked button)
    bad = []
    for s in range(4):
        _, _, src_ = ph_art.image(mk2, ph_art.TOGGLE[s])
        _, _, rnd = ph_art.image(mk2, ph_art.CORNERS_FROM.get(s, ph_art.TOGGLE[s]))
        px = ph[s]
        aw, sh = ph_art.ART_W, ph_art.SRC_H
        corners = {(x, y) for cx, cy, dx, dy in ((0, 0, 1, 1), (aw - 1, 0, -1, 1), (0, sh - 1, 1, -1), (aw - 1, sh - 1, -1, -1))
                   for x, y in ((cx, cy), (cx + dx, cy), (cx, cy + dy))}
        boxes = [(x0, y0, x1, y1) for _, x0, y0, x1, y1, _ in ph_art.HALVES]
        ink = [0, 0]
        for k, y in enumerate(ph_art.SRC_ROWS):
            for x in range(W):
                v, o = px[k * W + x], src_[y * W + x]
                hit = [b for b in range(2) if boxes[b][0] <= x < boxes[b][2] and boxes[b][1] <= y < boxes[b][3]]
                if hit:
                    ink[hit[0]] += v != src_[y * W + ph_art.TEX_X]
                elif v != ((rnd[y * W + x]) if (x, y) in corners else o):
                    bad.append((s, 'frame', x, y))
        if min(ink) < 60:
            bad.append((s, 'captions', ink))
        top, bot = (ph_art.lum(px[(b[1] + 1) * W + ph_art.TEX_X]) for b in boxes)
        if (top > bot) != (s % 2 == 0):
            bad.append((s, 'selected half'))
    if GREY:                                        # state 4: no half selected, the MK2 toggle's disabled colours: the
        _, _, tp = ph_art.image(mk2, ph_art.DIS_TOP)    # frame = 0x267 above row 28, 0x264 from it, the top corners 0x264's
        _, _, bp = ph_art.image(mk2, ph_art.DIS_BOTTOM)
        px = ph[4]
        aw, sh = ph_art.ART_W, ph_art.SRC_H
        corners = {(x, y) for cx, cy, dx, dy in ((0, 0, 1, 1), (aw - 1, 0, -1, 1)) for x, y in ((cx, cy), (cx + dx, cy), (cx, cy + dy))}
        boxes = [(x0, y0, x1, y1) for _, x0, y0, x1, y1, _ in ph_art.HALVES]
        ink = [0, 0]
        for k, y in enumerate(ph_art.SRC_ROWS):
            o = tp if y < ph_art.DIS_SPLIT else bp
            for x in range(W):
                v = px[k * W + x]
                hit = [b for b in range(2) if boxes[b][0] <= x < boxes[b][2] and boxes[b][1] <= y < boxes[b][3]]
                if hit:
                    ink[hit[0]] += v != o[y * W + ph_art.TEX_X]
                elif v != (bp[y * W + x] if (x, y) in corners else o[y * W + x]):
                    bad.append((4, 'frame', x, y))
        if min(ink) < 60:
            bad.append((4, 'captions', ink))
        sel = [ph_art.lum(ph[0][(b[1] + 1) * W + ph_art.TEX_X]) for b in boxes]       # CENTER selected: top light
        dis = [ph_art.lum(px[(b[1] + 1) * W + ph_art.TEX_X]) for b in boxes]
        if not (max(dis) < min(sel[0], sel[1]) and abs(dis[0] - dis[1]) < 0.1 * max(sel)):
            bad.append((4, 'both halves dark and alike', dis, sel))
else:
    # SC_PH_PLACE=media: the side-by-side button, recomputed here from the MK2's WAVEFORM COLOR images (not
    # with ph_art's code): 120 x 53, art columns 0..118, column 119 transparent; outside the two caption boxes every pixel =
    # x 0..3 BLUE's own, 4..58 BLUE's row texture (its columns 4..7, period 4), 59 BLUE's right border x69 (the separator),
    # 60..114 RGB's row texture in RGB column x - 50's phase, 115..118 RGB's columns 65..68 (right border, rounded corners);
    # BLUE / RGB state k 3 = selected (the light fill), k 0 = unselected (the dark fill), k 2 = disabled (GREY). Inside
    # each box (CENTER: columns 1..58, LEFT: 60..117, rows 20..32) the texture plus the word's ink: >= 60 inked pixels, all
    # on the cap rows 21..31 (LOAD / SAVE's), centred in its half within 1 px, dark on the selected segment, light on an
    # unselected / disabled one, as wide as its word (CENTER left, LEFT right); the selected segment is the light one;
    # disabled: both dark and alike
    SEGK = {0: (3, 0), 1: (0, 3), 4: (2, 2)}            # state -> (BLUE k, RGB k)
    SW_, SH_ = 120, 53


    def side_want(lp, rp, y, x):
        tex = lambda q, xx: q[y * 72 + 4 + (xx - 4) % 4]
        return lp[y * 72 + x] if x < 4 else tex(lp, x) if x < 59 else lp[y * 72 + 69] if x == 59 else \
            tex(rp, x - 50) if x < 115 else rp[y * 72 + x - 50] if x < 119 else KEY


    bad = []
    if not (ph_art.size(True) == (SW_, SH_) and PH_DROP == {2: 0, 3: 1} and
            sorted(k for k in ph if k != 'label') == ([0, 1, 4] if GREY else [0, 1])):
        bad.append(('images', ph_art.size(True), PH_DROP, sorted(k for k in ph if k != 'label')))
    lums = {}
    for s, (lk, rk) in SEGK.items():
        if s not in ph:
            continue
        lp, rp = wf_art.image(mk2, 0x585 + lk), wf_art.image(mk2, 0x58b + rk)
        px = ph[s]
        if len(px) != SW_ * SH_:
            bad.append((s, 'size'))
            continue
        boxes = ((1, 59), (60, 118))
        inkp = [[], []]
        for y in range(SH_):
            for x in range(SW_):
                v, w_ = px[y * SW_ + x], side_want(lp, rp, y, x)
                b = [i for i, (a0, a1) in enumerate(boxes) if a0 <= x < a1 and 20 <= y < 33]
                if b:
                    if v != w_:
                        inkp[b[0]].append((x, y, v, w_))
                elif v != w_:
                    bad.append((s, 'frame', x, y))
        for i, pts in enumerate(inkp):
            if len(pts) < 60:
                bad.append((s, 'caption ink', i, len(pts)))
                continue
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if not (21 <= min(ys) and max(ys) <= 31):
                bad.append((s, 'caption rows', i, min(ys), max(ys)))
            if abs((min(xs) + max(xs)) / 2 - (29.5, 88.5)[i]) > 1:
                bad.append((s, 'caption centre', i, min(xs), max(xs)))
            if abs(max(xs) - min(xs) + 1 - ph_art.word({'mk2': mk2}, ('CENTER', 'LEFT')[i])[0]) > 1:    # the word's width
                bad.append((s, 'caption word', i, max(xs) - min(xs) + 1))
            far = max(pts, key=lambda p: abs(ph_art.lum(p[2]) - ph_art.lum(p[3])))
            dark_text = ph_art.lum(far[2]) < ph_art.lum(far[3])
            if dark_text != ((lk, rk)[i] == 3):
                bad.append((s, 'text colour', i))
        lums[s] = (ph_art.lum(px[5 * SW_ + 10]), ph_art.lum(px[5 * SW_ + 70]))
    if 0 in lums and 1 in lums and not (lums[0][0] > lums[0][1] and lums[1][1] > lums[1][0]):
        bad.append(('selected segment light', lums))
    if 4 in lums and not (max(lums[4]) < min(lums[0][0], lums[1][1]) and abs(lums[4][0] - lums[4][1]) < 0.1 * lums[0][0]):
        bad.append(('disabled: both dark and alike', lums))
lab, x = ph['label'], ph_art.LABEL_X0
for k, (i, g0, g1) in enumerate(ph_art.LABEL_GLYPHS):
    w, h, g = ph_art.image(mk2, i)
    if any(lab[y * ph_art.LABEL_W + x + c - g0] != (0 if g[y * w + c] == KEY else g[y * w + c])
           for y in range(h) for c in range(g0, g1 + 1)):
        bad.append(('label', k))
    x += g1 - g0 + 1 + (ph_art.LABEL_GAPS[k] if k < len(ph_art.LABEL_GAPS) else 0)
check(not bad and KEY not in lab, ("PLAYHEAD art (2026-12-04, PH-B): the button side by side, CENTER | LEFT = the MK2's "
                                   "WAVEFORM COLOR frames (BLUE's left edge + separator, RGB's right edge, each row's "
                                   "texture; selected = the light fill) but the captions in the MK2's caption font, "
                                   "centred, on LOAD / SAVE's cap rows" if PH_SIDE else
                                   "PLAYHEAD art: the button = the MK2's HOT CUE / BEAT JUMP toggle but its captions "
                                   "(CENTER / LEFT, the option in use filled)") +
                                  f"{'; disabled = its disabled halves, neither selected' if GREY else ''}"
                                  "; the label = the MK2's label glyphs "
                                  f"P L A Y H E A D{'' if not bad else ' bad ' + str(bad[:4])}")


def look(c, i):
    c.steps = 0
    return c.call(LOOKUP_FN, [i & 0xffffffff], max_steps=400_000)


img_shift = {s1[F + j]['img']: n for j, n in shift.items()}
bad, keyed = [], 0
for i in range(IMG0, CMAX):
    r = look(c1, i)
    app, old = [k for k, v in remap.items() if v == i][0]
    w, h = c1.read(r + 4, 2), c1.read(r + 6, 2)
    a = IMGDIR_700 + c1.peek32(r + 32)
    mw, mh, mp = source_pixels(old, app)
    n = img_shift.get(i, 0)
    ours = struct.unpack_from(f'<{w * h}H', c1.img, a - B) if (w, h) == (mw, mh) else ()
    keyed += sum(v == KEY for v in ours)
    if r != EXTDIR + 44 * (i - IMG0) or (w, h) != (mw, mh) or \
            any(m != KEY and ours[y * w + x + n] != m for y in range(h) for x in range(w - n) for m in [mp[y * w + x]]) or \
            any(mp[y * w + x] != KEY for y in range(h) for x in range(w - n, w)):
        bad.append(i)
check(not bad and keyed == 0, f"lookup ids {IMG0:#x}..{CMAX - 1:#x}: our records, the source images' size and art (a "
      f"moved button's art as many columns right as it moved left), no transparent pixel left"
      f"{'' if not bad else ' bad ' + hex(bad[0])}")
# the stock images: all unchanged but the rekordbox source button's 4 (rb_art.py: "- SHORTCUT"), and in those only the
# interior right of the source bar changed (the frame, the bar and the transparent columns as stock)
rb = rb_art.compose(bytes(c0.img))
bad = []
for i in range(N_IMG_700):
    r = IMGDIR_700 + 44 * i
    w, h, off = c0.read(r + 4, 2), c0.read(r + 6, 2), c0.peek32(r + 32)
    a = IMGDIR_700 + off - B
    s, p = c0.img[a:a + w * h * 2], c1.img[a:a + w * h * 2]
    if c1.img[r - B:r - B + 44] != c0.img[r - B:r - B + 44]:
        bad.append((i, 'record'))
    elif i in syms['RB_IDS']:
        sp, pp = struct.unpack(f'<{w * h}H', s), struct.unpack(f'<{w * h}H', p)
        if list(pp) != rb[i] or any(sp[k] != pp[k] for k in range(w * h)
                                   if not (rb_art.X0 <= k % w < rb_art.X1 and rb_art.Y0 <= k // w < rb_art.Y1)):
            bad.append((i, 'rekordbox'))
    elif s != p:
        bad.append((i, 'pixels'))
check(not bad, f"stock images: all {N_IMG_700} as stock but the rekordbox button's {len(syms['RB_IDS'])} "
               f"({', '.join(hex(i) for i in syms['RB_IDS'])}: \"- SHORTCUT\", only their interior changed)"
               f"{'' if not bad else ' bad ' + str(bad[:4])}")
probe = [0, 1, 254, 368, 1000, N_IMG_700 - 1, N_IMG_700, IMG0 - 1, CMAX, 0x7fff, -1]
got = [(look(c0, i), look(c1, i)) for i in probe]
check(all(a == b for a, b in got), f"stock ids and out-of-range ids unchanged: {[hex(b) for a, b in got]}")
big = [w for w in c1.writes if syms['AREA_END'] <= w[0] < B + len(c1.img) and not SLOT <= w[0] <= SLOT + SLOT_SZ - w[1]]
check(not big, f"nothing writes into the appended data but the unpacker into its buffer {SLOT:#x}+{SLOT_SZ:#x}")
# the images are stored compressed (img_lz.py) and unpacked by the lookup into the one buffer SLOT (build_shortcut.py)
import img_lz
streams = [c1.peek32(syms['CTAB'] + 4 * i) for i in range(CMAX - IMG0)]
bad = []
for i in range(CMAX - IMG0):
    r = EXTDIR + 44 * i
    w, h = c1.read(r + 4, 2), c1.read(r + 6, 2)
    a = streams[i] - B
    end = min([s - B for s in streams if s - B > a] + [SLOT - B])
    try:
        px = img_lz.decode(bytes(c1.img[a:end]), w * h, exact=False)
    except AssertionError as e:
        bad.append((i, str(e)))
        continue
    if c1.peek32(r + 32) != SLOT - IMGDIR_700 or w * h * 2 > SLOT_SZ:
        bad.append((i, 'record'))
check(not bad and syms['LZ_BYTES'] < syms['RAW_BYTES'] // 4,
      f"images stored compressed: {syms['RAW_BYTES']} B as {syms['LZ_BYTES']} B + one {SLOT_SZ} B buffer, every record "
      f"pointing at it{'' if not bad else ' bad ' + str(bad[:3])}")
# the lookup unpacks a different image only (LAST), and back and forth gives the same pixels
def slot_writes():
    return sum(SLOT <= w[0] < SLOT + SLOT_SZ for w in c1.writes)


c1.writes.clear(); c1.cacheops.clear()
a1 = look(c1, IMG0 + 3); n1 = slot_writes()
# the 2D engine reads SLOT from RAM (the operand cache is copy-back): every line written is purged after its last write,
# then synco, all before LAST says the image is there
wr, ops = list(c1.writes), list(c1.cacheops)
last_wr = {}
for k, (a, n, v) in enumerate(wr):
    if SLOT <= a < SLOT + SLOT_SZ:
        last_wr[a & ~31] = k
purged = {}
for kind, a, k in ops:
    if kind == 'ocbp':
        purged[a & ~31] = k
syn = [k for kind, a, k in ops if kind == 'synco']
k_last = max(k for k, (a, n, v) in enumerate(wr) if a == LAST)
late = [hex(l) for l, k in last_wr.items() if purged.get(l, -1) <= k]
check(last_wr and not late and syn and max(purged.values()) <= syn[-1] <= k_last,
      f"the unpacker writes its {len(last_wr)} cache lines back (ocbp after the last write of each, then synco) before "
      f"it sets LAST{'' if not late else ' not purged ' + str(late[:4])}")
look(c1, IMG0 + 3); n2 = slot_writes() - n1
p3 = bytes(c1.img[SLOT - B:SLOT - B + 2 * c1.read(a1 + 4, 2) * c1.read(a1 + 6, 2)])
look(c1, IMG0 + 4); look(c1, IMG0 + 3)
p3b = bytes(c1.img[SLOT - B:SLOT - B + len(p3)])
check(n1 > 100 and n2 == 0 and p3 == p3b and c1.peek32(LAST) == 3,
      f"the lookup unpacks only another image ({n1} buffer writes, then {n2} for the same one) and the same pixels again")

# offline render, the 700's way: the loaded image objects through the emulated lookup, an earlier
# node in front, each image hiding everything behind its whole rectangle, a transparent pixel leaving the screen before
# (None); the black fill everywhere else; a button group shows one of its images. Against the MK2 panel from its own
# directory (the WAVEFORM COLOR buttons re-composed) composited back to front on its black fill, a transparent pixel
# showing what is behind it. They must be equal, with nothing of the screen before left.
group = {}                                              # image node -> (its group node, its index among the kids)
for g in range(N):
    if mt[g] == 6:
        kids = []
        k = g - 1
        while k >= 0 and s1[F + k]['parent'] == F + g:
            kids.insert(0, k); k -= 1
        group.update({c: (g, n, 4 if g in WF_GROUPS else len(kids)) for n, c in enumerate(kids)})
pix = {}


def ours_px(j):
    if j not in pix:
        r = look(c1, s1[F + j]['img'])
        w, h = c1.read(r + 4, 2), c1.read(r + 6, 2)
        pix[j] = (w, h, list(struct.unpack_from(f'<{w * h}H', c1.img, IMGDIR_700 + c1.peek32(r + 32) - B)))
    return pix[j]


def blit(cv, x, y, w, h, px, key):
    """key 'skip': a transparent pixel shows what is behind; 'stale': it shows the screen before (None)"""
    for yy in range(h):
        row = cv[y + yy]
        for xx in range(w):
            v = px[yy * w + xx]
            if v != KEY:
                row[x + xx] = v
            elif key == 'stale':
                row[x + xx] = None


def render(state, stock=False):
    """state(group node, number of states) -> the shown state; returns (ours, the MK2's, pixels of the screen before);
    stock: the MK2's without our nodes (no PLAYHEAD, no 3BAND: the stock XDJ-1000MK2 panel)"""
    mine = [[0] * 800 for _ in range(480)]
    ref = [[0] * 800 for _ in range(480)]
    for j in reversed(range(N)):
        if mt[j] != 1 or (j in group and group[j][1] != state(group[j][0], group[j][2])):
            continue
        s = s1[F + j]
        w, h, px = ours_px(j)
        blit(mine, 4 + s['box'][0], 4 + s['box'][1], w, h, px, 'stale')
        _, x, y, key = wants[j]
        if stock and key[0] in ('ph', 'ruby', 'st'):
            continue
        if key[0] == 'frame':                           # the MK2's: its whole frame image, at the strips' place
            if key[1] == NF - 1:
                r = m32(tab + 4 * FRAME_NODE) - DM
                blit(ref, 4 + m16(r + 8), 4 + m16(r + 10), fw, fh, fp, 'skip')
            continue
        mw, mh, mp = source_pixels(key[1], key[0])
        blit(ref, 4 + x, 4 + y, mw, mh, mp, 'skip')
    stale = sum(v is None for row in mine for v in row)
    return [[0 if v is None else v for v in row] for row in mine], ref, stale


rnd = random.Random(700)
tries = [('all buttons in state %d' % s, lambda g, n, s=s: min(s, n - 1)) for s in range(6)]
tries += [('mixed states #%d' % t, lambda g, n: rnd.randrange(n)) for t in range(6)]
bad, drawn = [], 0
for name, st in tries:
    seen = {}
    mine, ref, stale = render(lambda g, n: seen[g] if g in seen else seen.setdefault(g, st(g, n)))
    if mine != ref or stale:
        bad.append(f"{name}: {stale} px of the screen before, "
                   f"{sum(a != b for ra, rb in zip(mine, ref) for a, b in zip(ra, rb))} differ")
    if name.endswith('state 0'):
        drawn, shown = sum(v != 0 for row in mine for v in row), mine
check(not bad and drawn > 50_000, f"offline render of the loaded panel, the 700's way = the MK2 shortcut panel + 3BAND + PLAYHEAD, "
                                  f"in {len(tries)} combinations of button states, nothing of the screen before "
                                  f"({drawn} non-black px in state 0){'' if not bad else ' - ' + bad[0]}")

# SC_PH_PLACE=media: the left column (PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE,
# screen x 0..317, up to the media panel's divider) is the stock XDJ-1000MK2 panel's pixel for pixel in every tried
# combination of button states (no PLAYHEAD there any more), and PLAYHEAD's two images lie in the media panel (x 318..604),
# meeting no other image's rectangle but the frame strips (no MK2 element covered, moved or shrunk: their places are
# their MK2 records', checked above)
# the PHASE METER group's TYPE 2 (the middle segment) and STACKED tiles: screen
# x 99..241, y 50..102 (the MK2's TYPE 2 at (95, 46) + 4, STACKED at (165, 46) + 4, 72 x 53 each) differ from the
# stock panel by design; the st_art checks below pin how
# (TW_PM_STACKED=0: no exception - the whole left column must be the stock MK2 panel's, TYPE 2 included)
ST_RECT = (lambda x, y: 4 + 95 <= x < 4 + 165 + st_art.W and 4 + 46 <= y < 4 + 46 + st_art.H) if PM_ST else (lambda x, y: False)
for _k in range(4 if PM_ST else 0):
    _w, _h, _t2 = st_art.image(mk2, st_art.TYPE2 + _k)
    _, _, _t1 = st_art.image(mk2, st_art.TYPE1 + _k)
    _mid, _st = ST_PX[('mid', _k)], ST_PX[('st', _k)]
    _corner = lambda p: p % _w in st_art.CORNER_COLS and p // _w in st_art.CORNER_ROWS
    _box = lambda p: st_art.ERASE[0] <= p % _w < st_art.ERASE[1] and (st_art.ICON[0] <= p // _w < st_art.ICON[1] or
                                                                    st_art.CAPTION_TOP - 1 <= p // _w <= st_art.CAPTION_TOP + 11)
    check(all(_mid[p] == (_t1[p] if _corner(p) else _t2[p]) for p in range(_w * _h)) and
          all(_st[p] == _t2[p] for p in range(_w * _h) if not _box(p)) and
          sum(_st[p] != _t2[p] for p in range(_w * _h) if _box(p)) > 150,
          f"(T6-12) state {_k}: TYPE 2 as the middle segment = TYPE 2 with TYPE 1's (square) right corners; STACKED = TYPE 2 "
          f"outside its icon / caption box (its rounded right end, borders, texture), redrawn inside")
if PH_PLACE == 'media':
    bad = []
    for name, st in tries:
        seen = {}
        mine, ref, _ = render(lambda g, n: seen[g] if g in seen else seen.setdefault(g, st(g, n)), stock=True)
        d = sum(mine[y][x] != ref[y][x] for y in range(480) for x in range(318) if not ST_RECT(x, y))
        if d:
            bad.append(f"{name}: {d} px")
    check(not bad, f"T5-3 the left column (screen x 0..317) = the stock XDJ-1000MK2 panel in {len(tries)} combinations of "
                   f"button states{'' if not bad else ' - ' + bad[0]}")
    rects = {}
    for j in range(N):
        if mt[j] == 1:
            w, h, _ = ours_px(j)
            rects[j] = (4 + s1[F + j]['box'][0], 4 + s1[F + j]['box'][1], w, h)
    phj = [j for j in rects if src[j][0] == 'ph']
    hit = [(j, k) for j in phj for k in rects if src[k][0] not in ('ph', 'frame') and
           rects[j][0] < rects[k][0] + rects[k][2] and rects[k][0] < rects[j][0] + rects[j][2] and
           rects[j][1] < rects[k][1] + rects[k][3] and rects[k][1] < rects[j][1] + rects[j][3]]
    inside = all(318 <= rects[j][0] and rects[j][0] + rects[j][2] <= 605 for j in phj)
    check(len(phj) == len(PHN) - 1 and inside and not hit and
          {rects[j][:2] for j in phj} == {(syms['PH_X'] + 4, syms['PH_LABEL_Y'] + 4), (syms['PH_X'] + 4, syms['PH_Y'] + 4)},
          f"T5-3 PLAYHEAD's {len(phj)} images inside the media panel (x 318..604) at screen "
          f"{sorted({rects[j][:2] for j in phj})}, over no other image{'' if not hit else ' - meets ' + str(hit[:3])}")
    check(PH_SIDE and PH_DROP == {2: 0, 3: 1}, f"PH-B (2026-12-04) SC_PH_PLACE=media builds the side-by-side button "
          f"(syms PH_SIDE {PH_SIDE}, pressed states 2 / 3 -> 0 / 1's images {PH_DROP})")
    if True:
        # The side-by-side button's place, against the panel's own art: the media panel's two vertical
        # frame lines (the MK2's frame image's full columns over y 137..259, the button's rows to WAVEFORM COLOR's, between
        # x 300 and 620) at x 317 / 605; LOAD's art starts 11 px
        # after the left one (328, the panel's inner margin) and the button's art (ph_art's opaque columns) ends 11 px
        # before the right one (594); it starts 9 blank columns after SAVE's art, as SAVE after LOAD's (the MK2's images'
        # opaque columns); the tile (476,137,595,190) and its split PH_MID 536 (CENTER's columns with the separator)
        fr = m32(tab + 4 * FRAME_NODE) - DM
        fx, fy = 4 + m16(fr + 8), 4 + m16(fr + 10)
        vlines = [fx + x for x in range(fw) if 300 <= fx + x <= 620 and all(fp[(y - fy) * fw + x] for y in range(137, 260))]
        def art_cols(j, ph_k=None):
            w, h, px = source_pixels(ph_k, 'ph') if ph_k is not None else source_pixels(m32(m32(tab + 4 * j) - DM + 12))
            cols = [x for x in range(w) if any(px[y * w + x] != KEY for y in range(h))]
            return (4 + syms['PH_X'] + cols[0], 4 + syms['PH_X'] + cols[-1]) if ph_k is not None else \
                (4 + _xy(j)[0] + cols[0], 4 + _xy(j)[0] + cols[-1])
        (l0, l1), (s0_, s1_), (p0, p1) = art_cols(56), art_cols(60), art_cols(None, 0)
        PHT = [tuple(t[:4]) for t in syms['tiles'] if t[6] == 4]
        geo = dict(vlines=vlines, load=(l0, l1), save=(s0_, s1_), ph=(p0, p1), tile=PHT, mid=syms.get('PH_MID'))
        check(vlines == [317, 605] and l0 - vlines[0] == vlines[1] - p1 == 11 and (p0, p1) == (476, 594) and
              p0 - s1_ - 1 == s0_ - l1 - 1 == 9 and PHT == [(476, 137, 595, 190)] and syms.get('PH_MID') == 536 == p0 + 60 and
              all(ph_art.size(True) == (rects[j][2], rects[j][3]) for j in phj if src[j] != ('ph', PH_LABEL)),
              f"PH-B (2026-12-04) PLAYHEAD side by side at x 476..594: the media panel's margin before the divider (frame "
              f"lines {vlines}, LOAD's art from {l0}), 9 px after SAVE's art (as LOAD -> SAVE), tile {PHT}, split x "
              f"{syms.get('PH_MID')} {'' if vlines == [317, 605] else geo}")
        # the divider and everything right of the button (x 595..799) as the stock MK2 panel in every tried state
        bad = []
        for name, st in tries:
            seen = {}
            mine, ref, _ = render(lambda g, n: seen[g] if g in seen else seen.setdefault(g, st(g, n)), stock=True)
            d = sum(mine[y][x] != ref[y][x] for y in range(480) for x in range(595, 800))
            if d:
                bad.append(f"{name}: {d} px")
        check(not bad, f"PH-B the divider (x 605) and the panel right of the button (x 595..799) = the stock XDJ-1000MK2 "
                       f"panel in {len(tries)} combinations of button states{'' if not bad else ' - ' + bad[0]}")

# --render-ph DIR: the loaded panel with PLAYHEAD CENTER / LEFT (USB: TYPE 1, SETTINGS, 1 and 3BAND
# selected) and with no media (WAVEFORM COLOR + PLAYHEAD state 4, the
# launchers state 2)
if '--render-ph' in sys.argv:
    from PIL import Image
    rdir = sys.argv[sys.argv.index('--render-ph') + 1]
    os.makedirs(rdir, exist_ok=True)
    nk = {}
    for c_, (g_, _, _) in group.items():
        nk[g_] = nk.get(g_, 0) + 1
    T = syms['tiles']
    opt = {t[4]: t[6] for t in T}
    QOPT = syms.get('OPT_Q0', 5)
    sel_q = {QOPT + 0, QOPT + 3, QOPT + 8}

    def gstate(g_, ph_s, media):
        o = opt.get(g_, 0)
        if o == 4:
            return ph_s if media else 4
        if 1 <= o <= 3:
            return (1 if o == 3 else 0) if media else 4
        if o >= syms.get('OPT_L0', 14):
            return 0 if media else 2
        return 1 if o in sel_q else 0
    for fn, ph_s, media in (('ph_usb_center.png', 0, True), ('ph_usb_left.png', 1, True), ('ph_nomedia.png', 0, False)):
        mine, _, _ = render(lambda g_, n: nk[g_] - 1 - gstate(g_, ph_s, media))
        im = Image.new('RGB', (800, 480), (0, 0, 0))
        im.putdata([((v >> 11 & 31) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for row in mine for v in row])
        im.save(os.path.join(rdir, fn))
        print("  rendered", os.path.join(rdir, fn))

# the media badge: the firmware's own SETIMAGE (FUN_08db7b58, the 700's twin of the MK2's
# FUN_09523e26, which the MK2's refresh uses for it) on the loaded panel sets node 0x35 to each player's badge (the MK2's
# 0xfe / 0x101 / 0x104 / 0x107: icons 0x50..0x53) and flags the screen stack for a redraw; the panel then renders as the
# MK2 panel with that badge (its transparent digit showing what the MK2 shows through it)
BN, BADGES, BSRC = syms['BADGE_NODE'], syms['BADGES'], syms['BADGE_SRC']
bobj = o1[F + BN]
check(src[BN] == ('mk2', 0x35) and BSRC == [0xfe, 0x101, 0x104, 0x107] and s1[F + BN]['img'] == BADGES[0] and
      [remap.get(('mk2', s_)) for s_ in BSRC] == BADGES and BADGES[1:] == list(range(CMAX - 3, CMAX)),
      f"node {BN} = the MK2's badge node 0x35, loaded with player 1's badge {BADGES[0]:#x} (0xfe); players 2..4 = the "
      f"last ids {[hex(b) for b in BADGES[1:]]}")
bad = []
for k, (bid, s_) in enumerate(list(zip(BADGES, BSRC))[1:] + [(BADGES[0], BSRC[0])]):
    c1.poke32(o1[STACK] + 0x58, 0)
    c1.steps = 0
    r = c1.call(syms['SETIMAGE'], [o1[P], BN, bid], max_steps=2_000_000)
    after = snap(c1, o1, bobj)
    if r != 1 or after['img'] != bid or after['box'] != s1[F + BN]['box'] or after['vis'] != s1[F + BN]['vis'] or \
            c1.peek32(o1[STACK] + 0x58) != 1:
        bad.append((s_, 'set', r, after))
    s1[F + BN] = after
    pix.pop(BN, None)
    wants[BN] = wants[BN][:3] + (('mk2', s_),)
    mine, ref, stale = render(lambda g, n: 0)
    if mine != ref or stale:
        bad.append((s_, 'render', stale, sum(a != b for ra, rb in zip(mine, ref) for a, b in zip(ra, rb))))
check(not bad, f"SETIMAGE(panel, {BN}, badge) on the loaded panel: node 0x35's image, same box, shown, the screen stack "
               f"redraws; rendered = the MK2 panel with badge 2 / 3 / 4 / 1 (0x101 / 0x104 / 0x107 / 0xfe)"
               f"{'' if not bad else ' bad ' + str(bad[:2])}")
if '--render' in sys.argv:
    from PIL import Image
    out = sys.argv[sys.argv.index('--render') + 1]
    im = Image.new('RGB', (800, 480), (0, 0, 0))
    im.putdata([((v >> 11 & 31) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for row in shown for v in row])
    im.save(out)
    print("  rendered", out)
print("RESULT:", "PANEL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
