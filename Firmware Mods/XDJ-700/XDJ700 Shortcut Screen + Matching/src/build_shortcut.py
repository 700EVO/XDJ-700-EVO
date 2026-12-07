#!/usr/bin/env python3
"""XDJ-700 v1.15 SHORTCUT SCREEN: the XDJ-1000MK2's quick-settings / browse launcher, opened on the 700 by a long press
of the REKORDBOX source button. Stage 2 (the MK2's shortcut panel in the 700 GUI) + stage 3 (open / close).

How the 700 GUI tree is built (see ../docs/findings.md):
* The root window (ctor FUN_08dfc96c, re-init FUN_08dfc944) holds a RECORD table (+0x38, via the literal 0x08dfcaf8),
  a u16 DEPTH table (+0x40, literal 0x08dfcafc), the record count (+0x3c, `mov #12` in both functions) and the total
  object count (+0x34, 0x259 = (`mov #2` << 8) + `add #89`, r5 in FUN_08dfc944 and r6 in the ctor).
* Records are in POST-ORDER with depths. Stock: [0] layer | [1..7] the 7 panels, [8] the background, all children of
  [9] the screen stack | [10] layer around it | [11] layer. A panel record is 20 bytes: type 0x0d, flag (1 = shown from
  boot), box x0,y0,x1,y1 (u16 x4), pointer to the panel's descriptor (node table +0x38, node count +0x3c).
* The loader FUN_08d29634 fills the flat object array from the last slot backwards while walking the records from the
  end: the global object index is the post-order record index (perform panel = 0x13f, ...).
* The root takes exactly 3 children, the layers 0..2: the loader keeps them in a 3-slot array at local_38[2 - n], so a
  4th root child (an appended record) wraps n to 0xffff and is written ~256 KB below that array.
* Only what is inside a screen stack is drawn: SetVisible flags the nearest type-0x14 ancestor for redraw (+0x58).

So the shortcut panel goes INTO the screen stack, as on the MK2: its record is inserted before the background record
[8], at depth 3. Every object of records [0..7] keeps its global index (all 7 panels and their nodes, 0x000..0x254);
only the 4 objects after it - background 0x255, screen stack 0x256, layers 0x257 / 0x258 - move up by the panel's
object count (its nodes + 1: 129, to 0x2d6..0x2d9). No code refers to those 4 by a constant index (the layers stay the
last two objects). The new record + root tables live in this stage's area after the image; the two literals are
repointed, the count goes 12 -> 13 and the total 0x259 -> 0x2da.

The panel is the XDJ-1000MK2's own SHORTCUT panel (its root record [9], descriptor 0x095c9960, 108 nodes), as data:
* the 108 node records (types 0 text / 1 image / 3 fill / 5 container / 6 selector group; no pointers in them) are
  copied byte for byte, with every image id remapped to the ids below;
* its 67 images (0x552..0x590, the 24x24 media badge 0xfe and the badges of players 2..4,
  0x101 / 0x104 / 0x107, set by the refresh from this player's number) are appended after the area, with their own image
  directory, reached through an extended image lookup: ids IMG0.. here, all others to the previous lookup (the stock
  one, or an earlier stage's lookup that hangs off the literal at LOOKUP_FN+8). On the 700 an image hides everything
  behind its whole rectangle and its transparent pixels show the screen before, so a segment button's transparent right
  columns (over the next segment) go to its left (the button moves left as many) and every transparent pixel becomes
  what the MK2 shows through it (here always black); the 768 x 288 frame image (442 KB) is cut down to the strips
  that hold its grey lines (its black is the panel's fill behind it); WAVEFORM COLOR's never-used disabled states show
  state 0's image; every image is stored compressed (img_lz.py) and the lookup unpacks it into one shared buffer;
* the WAVEFORM COLOR buttons are MONO | RGB | 3BAND (MONO = the MK2's BLUE with the caption MONO),
  re-composed from the MK2's and the "Ruby" MK2's art (wf_art.py);
* the panel class: the MK2 shortcut class is the same code template as the 700's panel classes (same message ids
  0x1000b/8/9/a/15), so the panel gets a private copy of the 700 nav panel's class (code + its 36-entry vtable) - its
  own identity, stock behaviour;
* the descriptor header is the MK2's (size 796x315, no focus node), with our class, node table and depth table.
The panel record is the MK2's: box 4,4,800,319 (the area above the info bar) and flag 0 = hidden at boot.

Open / close (stage 3): see the comments at the key code below. The texts (TRACK / PLAYLIST / SEARCH / MATCHING, the
media name), the tiles' states and actions (quick settings, WAVEFORM COLOR, PLAYHEAD, MY SETTINGS LOAD / SAVE, SEARCH)
and touch while it is open are stage 4.

usage: build_shortcut.py <in app> <out app> <xdj1000mk2 app> <"Ruby" xdj1000mk2 app (the 3BAND button art)>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm  # noqa: E402
import wf_art  # noqa: E402
import ph_art  # noqa: E402
import st_art  # noqa: E402  (PHASE METER STACKED)
import rb_art  # noqa: E402
import img_lz  # noqa: E402
import matching  # noqa: E402
# GREY_MK2=1 (default): the tiles grey as the XDJ-1000MK2 / CDJ-3000 grey their equivalents (docs/findings.md section 14): the
# MK2's page context (the browsed source's media), its enable rules for LOAD / SAVE / WAVEFORM COLOR / the browse jumps,
# PLAYHEAD with WAVEFORM COLOR (CDJ-3000), disabled tiles do nothing. GREY_MK2=0: the older rules (LOAD / SAVE grey with
# the stick state only, the browse jumps never).
GREY = os.environ.get('GREY_MK2', '1') != '0'
# TW_PM_STACKED (the Tweaks phase meter stage's build knob, set by the Combined make.sh; default 1): 0 = PHASE
# METER TYPE 1 / TYPE 2 only (no stage 26) - no STACKED (WAVEFORM) tile, TYPE 2 keeps its MK2 art (the group's rounded
# end), the area 0x4000, QUICK without ('PMS', 2); syms "PM_STACKED": 0
assert os.environ.get('TW_PM_STACKED', '1') in ('0', '1'), 'TW_PM_STACKED must be 0 or 1'
PM_ST = os.environ.get('TW_PM_STACKED', '1') != '0'

B = 0x08000000
IMG_END = 0x091bd788                            # stock image end
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
D = DATA_RAM - DATA_ROM                         # data ROM -> RAM offset
RGB_RAM = 0x09400000                            # Colored Waveforms' scratch RAM: appended data must end below it

ROOT_TBL_LIT, ROOT_DEP_LIT = 0x08dfcaf8, 0x08dfcafc
ROOT_FNS = ((0x08dfc944, 0x08dfc96c), (0x08dfc96c, 0x08dfc9b0))   # FUN_08dfc944, root ctor FUN_08dfc96c
TOTAL_SITES = ((0x08dfc946, 0x08dfc950, 0x08dfc954),             # mov #hi,r5 / shll8 r5 / add #lo,r5
               (0x08dfc97e, 0x08dfc984, 0x08dfc986))             # mov #hi,r6 / shll8 r6 / add #lo,r6
PANEL_REC = 0x0d                                # record type of a panel reference
REC_SZ = 20
HDR_SZ = 0x48                                   # panel descriptor header
INSERT_AT, INSERT_DEPTH = 8, 3                  # before the background record, inside the screen stack

# image lookup (the only accessor of the image directory): stock head `sts.l macl,@-r15; cmp/pz r4; bf; ...`,
# re-entered at +0x20 with r6 = directory record, r0 = 24, r5 = directory base
LOOKUP_FN = 0x08b29708
LOOKUP_STOCK = '124f11444a8b04e21842fb7223344589'
LOOKUP_REENTRY = 0x08b29728
IMGDIR_700, N_IMG_700, DIRBASE_VAR = 0x08100000, 1019, 0x0e709f28
IMG0 = 0x800                                    # our image ids: 0x800.. (far above every other stage's 1019..)

# the 700 panel class we copy (nav / top bar): code block (3 functions + stubs + literal pool), 36-word vtable
CLASS_700, CLASS_SZ, CLASS_VT_LIT = 0x08b4d3e4, 0x84, 0x6c
VT_WORDS = 36

# XDJ-1000MK2 (main app, base 0x08000000; data ROM -> RAM offset DM)
DM = 0xa5d6188
MK2_REC = 0x0960da98                            # root record [9]: the SHORTCUT panel
MK2_DESC = 0x095c9960
MK2_NNODE = 108
MK2_CLASS = 0x0926769c
IMGDIR_MK2 = 0x08120000
NODE_SZ = {0: 44, 1: 24, 3: 32, 5: 8, 6: 12}    # node record size by type

src = open(sys.argv[1], 'rb').read()
mk2 = open(sys.argv[3], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B
AREA = (B + len(img) + 0xfff) & ~0xfff          # this stage's area: the first 4 KB pages after the input image
AREA_END = AREA + (0x5000 if PM_ST else 0x4000)  # the STACKED tile's 4 images take 0x1000 more
img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def m16(a): return struct.unpack_from('<H', mk2, a - B)[0]
def m32(a): return struct.unpack_from('<I', mk2, a - B)[0]
def mbytes(a, n): return bytes(mk2[a - B:a - B + n])


def rom(a):
    """a data address as stored in the tables: .data RAM -> its ROM copy; anything else is already in the image"""
    return a - D if DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM) else a


cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur; cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ---- the current root layout (stock only)
movs = [a for lo, hi in ROOT_FNS for a in range(lo, hi, 2) if (u16(a) & 0xf0ff) == 0xe00c]
assert len(movs) == 2, f"expected the two `mov #12,Rn` (record count), found {[hex(a) for a in movs]}"
for (mv, sh, ad), rn in zip(TOTAL_SITES, (5, 6)):
    assert u16(mv) == 0xe000 | rn << 8 | 2 and u16(sh) == 0x4018 | rn << 8 and u16(ad) >> 8 == 0x70 | rn, \
        f"total-count sequence at {mv:#x} (mov #2,r{rn} / shll8 / add #imm,r{rn})"
adds = [u16(ad) & 0xff for _, _, ad in TOTAL_SITES]
assert len(set(adds)) == 1
NREC = u16(movs[0]) & 0xff
TOTAL = 0x200 + adds[0]
tbl, dep = u32(ROOT_TBL_LIT), u32(ROOT_DEP_LIT)
recs = [u32(rom(tbl) + 4 * i) for i in range(NREC)]
depths = [u16(rom(dep) + 2 * i) for i in range(NREC)]
assert NREC == 12 and TOTAL == 0x259 and depths == [1, 3, 3, 3, 3, 3, 3, 3, 3, 2, 1, 1], \
    f"unexpected root layout: {NREC} records, total {TOTAL:#x}, depths {depths}"
kinds = [u32(rom(r)) for r in recs]
assert kinds == [4] + [PANEL_REC] * 7 + [3, 0x11, 4, 4], f"root record kinds {kinds}"
GI_REC, n = {}, 0                               # the stock panels' global index -> record (post-order)
for r in recs:
    if u32(rom(r)) == PANEL_REC:
        n += u16(rom(u32(rom(r) + 16)) + 0x3c)
        GI_REC[n] = r
    n += 1
assert n == TOTAL and sorted(GI_REC) == [0x01f, 0x041, 0x13f, 0x194, 0x1db, 0x249, 0x254]

# ---- the MK2 shortcut panel, as found in its root table
assert struct.unpack_from('<IIHHHHI', mk2, MK2_REC - B) == (PANEL_REC, 0, 4, 4, 800, 319, MK2_DESC + DM), \
    "XDJ-1000MK2 root record [9] (the SHORTCUT panel)"
hdr = bytearray(mbytes(MK2_DESC, HDR_SZ))
hw = struct.unpack_from(f'<{HDR_SZ // 4}I', hdr)
assert hw[0] == MK2_CLASS and hw[1] == 0x17 and hw[7] == 0x013b031c and hw[15] == MK2_NNODE and \
    hw[17] == 0xffffffff, "XDJ-1000MK2 shortcut descriptor header"
assert all(hw[i] == 0 for i in (2, 4, 5, 6, 8, 9, 10, 12, 13)) and hw[3] == 1 and hw[11] == 1
m_tab, m_dep = hw[14] - DM, hw[16] - DM
m_nodes = [m32(m_tab + 4 * i) - DM for i in range(MK2_NNODE)]
m_types = [m32(nd) for nd in m_nodes]
assert all(t in NODE_SZ for t in m_types)
lo = min(m_nodes)
hi = max(nd + NODE_SZ[t] for nd, t in zip(m_nodes, m_types))
assert sum(NODE_SZ[t] for t in m_types) == hi - lo, "MK2 node records are not one contiguous block"
# the MK2 shortcut class is the 700's panel-class template: same code, same message ids, only the literals move
mk2_cls, cls7 = mbytes(MK2_CLASS, CLASS_SZ), bytes(img[CLASS_700 - B:CLASS_700 - B + CLASS_SZ])
assert mk2_cls[:CLASS_VT_LIT] == cls7[:CLASS_VT_LIT] and mk2_cls[-4:] == cls7[-4:] == struct.pack('<I', 0x1000b), \
    "XDJ-1000MK2 shortcut class differs from the 700 panel-class template"

# ---- the node list: the MK2's 108 nodes, plus a third WAVEFORM COLOR button (3BAND)
# The "Ruby" XDJ-1000MK2 app (a third-party mod by Ruby; its six images ship in data/ruby_3band.bin, see THIRD_PARTY) differs from the stock MK2 in exactly 6 images: the six
# states 0x585..0x58a of the BLUE button (group 72) show 3BAND. Here BLUE and RGB stay, and a copy of the BLUE group
# (images 66..71 + group 72) goes right after RGB's right border (RGB's 69 opaque columns, as RGB follows BLUE's 70)
# with Ruby's images re-composed into a right-hand button (wf_art.py); its 7 records go right after the RGB group
# (79), inside the same container, so the panel-local indices from 80 on move by 7.
m_depth = list(struct.unpack_from(f'<{MK2_NNODE}H', mk2, m_dep - B))
assert mbytes(m_dep + 2 * MK2_NNODE, 4) == b'\0\0\0\0'      # the MK2's 0 terminator / pad
nodes = [[bytearray(mbytes(nd, NODE_SZ[t])), t, m_depth[j], ('mk2', j)] for j, (nd, t) in enumerate(zip(m_nodes, m_types))]
BLUE_G, RGB_G, WF_PITCH, RGB_W = 72, 79, 70, 69
assert m_types[BLUE_G] == m_types[RGB_G] == 6 and m_types[BLUE_G - 6:BLUE_G] == [1] * 6 and m_types[RGB_G + 1] == 5
x_blue, x_rgb = m16(m_nodes[BLUE_G - 1] + 8), m16(m_nodes[RGB_G - 1] + 8)
assert (x_blue, x_rgb) == (0x144, 0x144 + WF_PITCH), "the WAVEFORM COLOR buttons at x 324 / 394"
BAND3_X = x_rgb + RGB_W                           # 463
ruby = open(sys.argv[4], 'rb').read()
def r16(a): return struct.unpack_from('<H', ruby, a - B)[0]
def r32(a): return struct.unpack_from('<I', ruby, a - B)[0]
RUBY_3BAND = list(range(0x585, 0x58b))
for i in RUBY_3BAND:                              # same images as the MK2's BLUE states, other pixels
    r = IMGDIR_MK2 + i * 44
    assert ruby[r - B:r - B + 28] == mk2[r - B:r - B + 28], f"Ruby image record {i:#x}"
    assert ruby[IMGDIR_MK2 + r32(r + 32) - B:][:72 * 53 * 2] != mk2[IMGDIR_MK2 + m32(r + 32) - B:][:72 * 53 * 2]
band3 = []
for j in range(BLUE_G - 6, BLUE_G + 1):
    rb, t, dpt, _ = nodes[j]
    rb = bytearray(rb)
    if t == 1:
        assert struct.unpack_from('<H', rb, 8)[0] == x_blue and struct.unpack_from('<I', rb, 12)[0] in RUBY_3BAND
        struct.pack_into('<H', rb, 8, BAND3_X)
    band3.append([rb, t, dpt, ('ruby', j)])
nodes[RGB_G + 1:RGB_G + 1] = band3

# ---- the PLAYHEAD option: a label + a button (art: ph_art.py). SC_PH_PLACE=media (the default) puts them in the
# right-hand MEDIA panel, the CDJ-3000's place for its WAVEFORM CURRENT POSITION (skin16 5.7_shortCut: the "media"
# group, with WAVEFORM COLOR). The 700 / MK2 media panel has no room under WAVEFORM COLOR (17 px), so they go into the
# MY SETTINGS row, right of SAVE at the MK2's own LOAD -> SAVE pitch (324 -> 398 -> 472, gap 9 px as LOAD -> SAVE), the
# label on the MY SETTINGS label's line (y 114), the button on LOAD / SAVE's row (y 133). They sit inside the MY SETTINGS
# section (container record 64, its children's depths 2 / 3 = the PHASE METER section's), right before the container's
# record: nothing of the MK2 moves, shrinks or is covered, and the left column is the MK2's (PHASE METER without
# PLAYHEAD).
# The button's two segments sit SIDE BY SIDE, CENTER | LEFT (ph_art.py compose(side=True)), as the WAVEFORM COLOR /
# PHASE METER groups: node (472,133), a 120 x 53 image, its art at screen x 476..594 (119 columns: border, 58,
# separator, 58, border), y 137..189. Its right end keeps the media panel's own inner margin to the divider (x 605 - 11
# = 594, as divider 317 -> LOAD 328 on its left and 11 px at every other panel edge of the frame; the WAVEFORM COLOR
# group's right end 535 would leave 59 px for two segments); its left end keeps the 9-px gap after SAVE (467 -> 476,
# LOAD -> SAVE's). Touch: the left half (x 476..535, CENTER's columns with the separator, as a segment owns its right
# border) selects CENTER, the right half (536..594) LEFT (PH_MID; sc_touch keeps the half in VARS+0x1a, the refresh's
# rf_ph toggles only when the half tapped is not the one shown: the same setting byte and writes, ph_toggle).
# SC_PH_PLACE=phase (research only, refused by the Combined make.sh) puts them right of PHASE METER, in its section
# (container record 11): the label on the PHASE METER label's line, the button on its buttons' row, both at x 234, the
# 4th column of the section grid (25 / 95 / 165 / 234, QUANTIZE BEAT VALUE's "1"). The label's record is a copy of the
# PHASE METER label's, the images' of a TYPE 1 image's, the group's of TYPE 1's group; the 6 records go right before
# the container's record, so the panel-local indices from 11 on move by 6. That place keeps the stacked 72 x 53 button
# (it would not fit side by side) and the tap that toggles.
PH_PLACE = os.environ.get('SC_PH_PLACE', 'media')
if PH_PLACE not in ('media', 'phase'):
    raise SystemExit(f"build_shortcut: SC_PH_PLACE={PH_PLACE!r}: media (default) or phase")
PH_SIDE = PH_PLACE == 'media'                     # the side-by-side button
PH_W, PH_H = ph_art.size(PH_SIDE)
PH_LABEL, PH_GROUP = 4, -1                        # node sources ('ph', 0..3 = button state / 4 = label / -1 = group)
if PH_PLACE == 'phase':
    PH_SECTION, PH_X, PH_Y, PH_LABEL_Y = 11, 234, 46, 27
    assert m_types[PH_SECTION] == 5 and m_depth[PH_SECTION] == 1 and m_types[:PH_SECTION] == [1] + ([1] * 4 + [6]) * 2
    assert [(m16(m_nodes[j] + 8), m16(m_nodes[j] + 10)) for j in (0, 1)] == [(25, PH_LABEL_Y), (25, PH_Y)]
else:
    PH_SECTION, MS_LABEL_N, MS_LOAD_N, MS_SAVE_N = 64, 55, 56, 60
    assert m_types[54] == 5 and m_types[55:PH_SECTION + 1] == [1] + ([1] * 3 + [6]) * 2 + [5] and \
        m_depth[PH_SECTION] == m_depth[11] == 1 and m_depth[55:PH_SECTION] == [m_depth[0]] + ([m_depth[1]] * 3 + [m_depth[5]]) * 2, \
        "the MK2's MY SETTINGS section: container 64 = label 55, LOAD 56..59, SAVE 60..63 (the PHASE METER section's depths)"
    (lx, ly), (ax, ay), (bx, by) = [(m16(m_nodes[j] + 8), m16(m_nodes[j] + 10)) for j in (MS_LABEL_N, MS_LOAD_N, MS_SAVE_N)]
    assert (lx, ly, ax, ay, bx, by) == (324, 114, 324, 133, 398, 133) and \
        all((m16(m_nodes[j] + 8), m16(m_nodes[j] + 10)) == ((ax, ay) if j < 60 else (bx, by)) for j in (56, 57, 58, 60, 61, 62)), \
        "the MK2's MY SETTINGS label (324,114), LOAD (324,133), SAVE (398,133)"
    PH_X, PH_Y, PH_LABEL_Y = bx + (bx - ax), by, ly   # 472, 133, 114: SAVE + the LOAD -> SAVE pitch, their rows
    # the side-by-side button's art: x 476..594, y 137..189 - the 9-px gap after SAVE's art (its
    # last column 466, the LOAD -> SAVE gap), the media panel's inner margin before the divider at x 605 (11 px:
    # 605 - 11 = 594, as divider 317 -> LOAD 328), the 53 rows of LOAD / SAVE
    PANEL_DIV, PANEL_MARGIN = 605, 11
    assert (PH_W, PH_H, ph_art.SIDE_ART_W) == (120, 53, 119) and PH_X + 4 + ph_art.SIDE_ART_W - 1 == PANEL_DIV - PANEL_MARGIN \
        and PH_X + 4 + PH_W <= PANEL_DIV - 1 and PH_X + 4 - (bx + 4 + 65) == 9, \
        "PH-B: PLAYHEAD's art x 476..594 (the panel margin before the divider at x 605), 9 px after SAVE"
ph = ph_art.compose(mk2, grey=GREY, side=PH_SIDE)
ph_nodes = [[bytearray(nodes[0][0]), 1, m_depth[0], ('ph', PH_LABEL)]]
PH_DIS = 5                                        # the disabled image's node source ('ph', 5) = ph_art's state 4
for s in ((PH_DIS, 3, 2, 1, 0) if GREY else (3, 2, 1, 0)):   # a group shows its kid g-1-s in state s (GREY: 4 = PH_DIS)
    ph_nodes.append([bytearray(nodes[1][0]), 1, m_depth[1], ('ph', s)])
ph_nodes.append([bytearray(nodes[5][0]), 6, m_depth[5], ('ph', PH_GROUP)])
PH_DROP = {2: 0, 3: 1} if PH_SIDE else {}         # the pressed states (never shown: a setting) show 0 / 1's image
for rb, t, dpt, (_, k) in ph_nodes:
    if t == 1:
        struct.pack_into('<HHI', rb, 8, PH_X, PH_LABEL_Y if k == PH_LABEL else PH_Y, PH_DROP.get(k, k))
at = [n[3] for n in nodes].index(('mk2', PH_SECTION))
nodes[at:at] = ph_nodes

# ---- PHASE METER STACKED: a third 4-state segment right of TYPE 2 in the PHASE METER section, at the section grid's
# third column x 165 (25 / 95 / 165 / 234: SC_PH_PLACE=phase puts PLAYHEAD in the fourth, the media place leaves the
# column free). Its 4 image records and its group record are copies of TYPE 2's (MK2 nodes 6..9 / 10), inserted right
# before the section's container record 11 (the panel-local indices from there on move by 5, as PLAYHEAD's 'phase'
# place moves them by 6). Art: st_art.py - STACKED
# from TYPE 2's art (its rounded right end), and TYPE 2 itself made the middle segment (its right corners squared, the
# images 0x566..0x569 re-composed as WAVEFORM COLOR's RGB is). The tile's option is QUICK ('PMS', 2) below.
ST_SECTION, ST_X = 11, 165
assert m_types[ST_SECTION] == 5 and m_types[6:11] == [1, 1, 1, 1, 6] and \
    [(m16(m_nodes[j] + 8), m16(m_nodes[j] + 10)) for j in (1, 6)] == [(25, 46), (95, 46)] and \
    sorted(m32(m_nodes[j] + 12) for j in range(6, 10)) == list(range(st_art.TYPE2, st_art.TYPE2 + 4)), \
    "the MK2's PHASE METER section: TYPE 1 (25,46), TYPE 2 (95,46) images 0x566..0x569 + group 10, container 11"
ST_GROUP = -1                                     # node sources ('st', MK2 image id) = STACKED's art; ('st', -1) = group
st_nodes = []
for j in range(6, 10):
    rb = bytearray(nodes[j][0])
    struct.pack_into('<H', rb, 8, ST_X)
    st_nodes.append([rb, 1, m_depth[j], ('st', struct.unpack_from('<I', rb, 12)[0])])
st_nodes.append([bytearray(nodes[10][0]), 6, m_depth[10], ('st', ST_GROUP)])
if PM_ST:                                         # (TW_PM_STACKED=0: no STACKED tile)
    at = [n[3] for n in nodes].index(('mk2', ST_SECTION))
    nodes[at:at] = st_nodes
    st_px = st_art.compose(mk2)

for rb, t, *_ in nodes:                           # every button group starts unpressed / unselected: the screen's
    if t == 6:                                    # refresh sets them from the settings and the touch
        struct.pack_into('<I', rb, 8, 0)
NNODE = len(nodes)
NODE_AT = {n[3]: g for g, n in enumerate(nodes)}  # source -> panel-local node index
BLUE_P, RGB_P, BAND3_G, PH_G = (NODE_AT[s] for s in (('mk2', BLUE_G), ('mk2', RGB_G), ('ruby', BLUE_G), ('ph', PH_GROUP)))
ST_G = NODE_AT[('st', ST_GROUP)] if PM_ST else None   # the STACKED tile's group

# The media name: the MK2's refresh moves its text node 0x33 to x 0x162 once the badge is set (FUN_09537790:
# 0x0952221a(panel, 0x33, 0x162); 0x144 without a badge), its record says 0x15b. The badge always shows here (the
# panel's "1"), so the record gets 0x162: "USB" then starts at x 359, as on the MK2.
MEDIA_X = 0x162
assert [m16(0x09537b9a + 2 * i) for i in (0, 2, 5)] == [0xec01, 0x4c18, 0x7c62] and m16(0x09537bf6) == 0xe533, \
    "the MK2 refresh: r12 = (1 << 8) + 98 for 0x0952221a(panel, 51, r12)"
mrb, mt_, *_ = nodes[NODE_AT[('mk2', 0x33)]]
assert mt_ == 0 and struct.unpack_from('<H', mrb, 8)[0] == 0x15b, "the MK2's media name node 0x33 at x 0x15b"
struct.pack_into('<H', mrb, 8, MEDIA_X)

# WAVEFORM COLOR's disabled states 4 / 5 (the MK2 greys these buttons without a stick) are never set here: a tap works
# without a stick (section "WAVEFORM COLOR" below). Their nodes show state 0's image, so their art is not stored
# (the disabled states that are not needed are dropped; LOAD / SAVE and the browse jumps keep theirs).
WF_DROP, wf_dropped = {}, set()                  # node -> the state-0 node whose image it shows; the images dropped
for g in (BLUE_P, RGB_P, BAND3_G):
    kids = [k for k in range(g - 6, g) if nodes[k][2] == nodes[g][2] + 1]
    assert nodes[g][1] == 6 and len(kids) == 6 and nodes[g - 7][2] != nodes[g][2] + 1, "WAVEFORM COLOR: 6-state groups"
    for s in ((5,) if GREY else (4, 5)):            # GREY: state 4 = the MK2's disabled look, kept
        k = g - 1 - s
        wf_dropped.add((nodes[k][3][0], struct.unpack_from('<I', nodes[k][0], 12)[0]))
        struct.pack_into('<I', nodes[k][0], 12, struct.unpack_from('<I', nodes[g - 1][0], 12)[0])
        WF_DROP[k] = g - 1
assert len(wf_dropped) == (3 if GREY else 6)
# The browse jumps TRACK / PLAYLIST / SEARCH / MATCHING (MK2 groups 85 / 91 / 97 / 103, 3 states: 0 normal, 1 pressed, 2
# disabled): all four act now (src/matching.py, the category jump), so they are never shown disabled - a tap without a
# stick does nothing, as on a disabled one - and the art of state 2 (one 160 x 55 set the four share) is not stored
# (LOAD / SAVE keep theirs).
BR_GROUPS = [NODE_AT[('mk2', g)] for g in (85, 91, 97, 103)]
BR_DROP, br_dropped = {}, set()
for g in ([] if GREY else BR_GROUPS):             # GREY: the MK2 greys them, state 2 kept
    kids = [k for k in range(g - 3, g) if nodes[k][2] == nodes[g][2] + 1]
    assert nodes[g][1] == 6 and len(kids) == 3 and nodes[g - 4][2] != nodes[g][2] + 1 and \
        all(nodes[k][1] == 1 for k in kids), "the browse jumps: 3-state groups of images"
    k = g - 3                                     # state 2 (post-order: state s = g - 1 - s)
    br_dropped.add((nodes[k][3][0], struct.unpack_from('<I', nodes[k][0], 12)[0]))
    struct.pack_into('<I', nodes[k][0], 12, struct.unpack_from('<I', nodes[g - 1][0], 12)[0])
    BR_DROP[k] = g - 1
assert len(br_dropped) == (0 if GREY else 1), br_dropped

# ---- images: every image the panel uses, in node order, gets the next id from IMG0
art = wf_art.compose(mk2, ruby)                   # the WAVEFORM COLOR buttons MONO | RGB | 3BAND (wf_art.py)
remap, imgs = {}, []                              # (source, MK2 id) -> our id
for rb, t, dpt, (src_, j) in nodes:
    if t == 1:
        key = (src_, struct.unpack_from('<I', rb, 12)[0])
        if key not in remap:
            remap[key] = IMG0 + len(remap)
assert not br_dropped & set(remap), "the browse jumps' disabled art is not used"
assert not wf_dropped & set(remap) and set(art) - set(remap) == wf_dropped - {k for k in wf_dropped if k not in art}, \
    "the re-composed WAVEFORM COLOR art: all used but the dropped states 4 / 5"
art = {k: v for k, v in art.items() if k in remap}
for k in range(4 if PM_ST else 0):                # TYPE 2 = the middle segment (st_art.middle)
    art[('mk2', st_art.TYPE2 + k)] = st_px[('mid', k)]
for (src_, old) in remap:
    if src_ == 'st':                              # the STACKED tile (st_art.py)
        imgs.append([st_art.W, st_art.H, list(st_px[('st', old - st_art.TYPE2)]), (src_, old)])
        continue
    if src_ == 'ph':                              # the PLAYHEAD label / button (ph_art.py)
        w, h = (ph_art.LABEL_W, ph_art.LABEL_H) if old == PH_LABEL else (PH_W, PH_H)
        imgs.append([w, h, list(ph['label' if old == PH_LABEL else 4 if old == PH_DIS else old]), (src_, old)])
        assert len(imgs[-1][2]) == w * h and w % 8 == 0
        continue
    app_ = mk2 if src_ == 'mk2' else ruby
    r = IMGDIR_MK2 + old * 44
    w, h = struct.unpack_from('<HH', app_, r + 4 - B)
    assert app_[r + 24 - B] == 2 and w % 8 == 0, f"{src_} image {old:#x}: RGB565, width a multiple of 8 px"
    off = IMGDIR_MK2 + struct.unpack_from('<I', app_, r + 32 - B)[0] - B
    px = art.get((src_, old)) or list(struct.unpack(f'<{w * h}H', app_[off:off + w * h * 2]))
    imgs.append([w, h, px, (src_, old)])
for rb, t, dpt, (src_, j) in nodes:
    if t == 1:
        struct.pack_into('<I', rb, 12, remap[(src_, struct.unpack_from('<I', rb, 12)[0])])

# Transparent pixels (0xf81f) and overlapping buttons. The 700 draws a panel's images with clipping: an image hides
# everything behind its whole rectangle (an earlier node is in front: BLUE before RGB before 3BAND), and its transparent
# pixels leave the frame buffer as it is, so they show the screen before (where the MK2 shows the image behind).
# Every image here is transparent only in whole columns on its right (2..7: the art's width rounded up to 8 px; the
# media badge also elsewhere), and a segment button's columns lie over the first ones of the next segment, behind it
# (the black gaps at PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE and WAVEFORM COLOR). So:
# * a button whose transparent columns lie over a button behind it gets them on its left instead and moves left by as
#   many: there they are behind the segment in front of it, or over static art (the panel's frame image);
# * every transparent pixel then takes what the MK2 shows through it: the static art behind it (lone images), else the
#   black fill. Nothing visible is left transparent, and no button behind shows through anywhere (asserted).
KEY = 0xf81f
unit, members = {}, {}                            # image node -> its button group (or itself); unit -> image nodes
for g, (rb, t, dpt, _) in enumerate(nodes):
    if t == 6:
        k = g - 1
        while k >= 0 and nodes[k][2] == dpt + 1:
            unit[k] = g; k -= 1
for j, (rb, t, *_) in enumerate(nodes):
    if t == 1:
        members.setdefault(unit.get(j, j), []).append(j)
GROUPS = {u for u in members if nodes[u][1] == 6}


def geom(j):
    rb = nodes[j][0]
    i = struct.unpack_from('<I', rb, 12)[0] - IMG0
    return (*struct.unpack_from('<HH', rb, 8), imgs[i][0], imgs[i][1]), i


def right_key_cols(i):
    w, h, px, _ = imgs[i]
    n = 0
    while n < w and all(px[y * w + w - 1 - n] == KEY for y in range(h)):
        n += 1
    return n


def meets(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


rect = {u: geom(js[0])[0] for u, js in members.items()}
assert all(geom(j)[0] == rect[u] for u, js in members.items() for j in js), "a group's images share one rectangle"
ART_COLS = {i: (0, imgs[i][0] - right_key_cols(i)) for i in range(len(imgs))}    # image -> its art's columns
shift = {}                                        # unit -> columns moved from its right to its left
for u, js in members.items():
    n = min(right_key_cols(geom(j)[1]) for j in js)
    x, y, w, h = rect[u]
    if n and any(v > u and meets((x + w - n, y, n, h), rect[v]) for v in GROUPS):
        shift[u] = n
img_shift = {}
for u, js in members.items():
    for j in js:
        assert img_shift.setdefault(geom(j)[1], shift.get(u, 0)) == shift.get(u, 0), "an image shared by moved / unmoved"
for u, n in shift.items():
    for j in members[u]:
        rb = nodes[j][0]
        struct.pack_into('<H', rb, 8, struct.unpack_from('<H', rb, 8)[0] - n)
    rect[u] = (rect[u][0] - n, *rect[u][1:])
for i, n in img_shift.items():
    if n:
        w, h, px, _ = imgs[i]
        imgs[i][2] = [v for r in range(h) for v in [KEY] * n + px[r * w:(r + 1) * w - n]]
        ART_COLS[i] = (n, w)


def behind(u, p):
    """What the MK2 shows behind unit u at panel pixel p: the first lone image behind it that is opaque there, else
    the black fill; None if u's pixel there is hidden by a unit in front of it."""
    if any(v < u and meets((*p, 1, 1), rect[v]) for v in members):
        return None
    for v in sorted(members):
        if v > u and meets((*p, 1, 1), rect[v]):
            assert v not in GROUPS, f"a transparent pixel of {u} over the button {v} behind it at {p}"
            (x, y, w, h), i = geom(members[v][0])
            c = imgs[i][2][(p[1] - y) * w + p[0] - x]
            if c != KEY:
                return c
    return 0


fill = {}                                         # image -> {pixel: value}, the same for every node that shows it
for u, js in members.items():
    for j in js:
        (x, y, w, h), i = geom(j)
        for p, v in enumerate(imgs[i][2]):
            if v == KEY:
                c = behind(u, (x + p % w, y + p // w))
                if c is not None:
                    assert fill.setdefault(i, {}).setdefault(p, c) == c, f"image {i:#x} differs per node at {p}"

# ---- the media badge of each player. The MK2's refresh FUN_09537790 sets the badge, node 0x35,
# to FUN_09524318(icon, 0, 0) through FUN_09523e26(panel, 0x35, image): its 6-byte icon table (state 0 / 1 / 2; ROM copy
# of RAM 0x13bc879c) gives icon 0x50 + n - 1 = player n's badge, 0xfe / 0x101 / 0x104 / 0x107 for n = 1..4, each 24 x 24
# with its own transparent digit. The panel record shows 0xfe ("1"). The other three are appended after every other
# image (after the frame strips below: no id before them moves) with their transparent pixels filled the way node
# 0x35's own image is (what the MK2 shows through it there); the refresh (q_badge) picks one by this player's number.
BADGE_SRC = (0xfe, 0x101, 0x104, 0x107)          # players 1..4 (icons 0x50..0x53, state 0)
MK2_ICON_FN, MK2_ICON_TBL, MK2_SETIMAGE, ICON_PLAYER1 = 0x09524318, 0x13bc879c, 0x09523e26, 0x50
assert m32(0x09537c6c) == MK2_ICON_FN and m32(0x09537c7c) == MK2_SETIMAGE and m16(0x09537ba0) == 0x85da and \
    m16(0x09537bd6) == 0xe535 and m32(0x09524514) == MK2_ICON_TBL, \
    "the MK2 refresh: FUN_09523e26(panel, 53, FUN_09524318(*(short *)(media + 0x14), 0, 0)), state 0's table"
assert [m16(MK2_ICON_TBL - DM + 6 * (ICON_PLAYER1 + k)) for k in range(4)] == list(BADGE_SRC), \
    "the MK2 icon table: icons 0x50..0x53 = the player badges 0xfe / 0x101 / 0x104 / 0x107"
BADGE_J = NODE_AT[('mk2', 0x35)]
(BX, BY, BW, BH), BI = geom(BADGE_J)
assert nodes[BADGE_J][1] == 1 and unit.get(BADGE_J, BADGE_J) == BADGE_J and BADGE_J not in shift and \
    imgs[BI][3] == ('mk2', BADGE_SRC[0]) and (BW, BH) == (24, 24), "node 0x35: a lone image, the 24 x 24 badge 0xfe"
badge_px = {}
for s_ in BADGE_SRC:
    r = IMGDIR_MK2 + s_ * 44
    assert struct.unpack_from('<HH', mk2, r + 4 - B) == (BW, BH) and mk2[r + 24 - B] == 2, f"MK2 badge {s_:#x}"
    off = IMGDIR_MK2 + struct.unpack_from('<I', mk2, r + 32 - B)[0] - B
    px = struct.unpack_from(f'<{BW * BH}H', mk2, off)
    badge_px[s_] = [(lambda c: 0 if c is None else c)(behind(BADGE_J, (BX + p % BW, BY + p // BW))) if v == KEY else v
                    for p, v in enumerate(px)]
assert badge_px[BADGE_SRC[0]] == [fill.get(BI, {}).get(p, 0) if v == KEY else v for p, v in enumerate(imgs[BI][2])], \
    "badge 1 filled as node 0x35's own image"
for i, im in enumerate(imgs):
    f = fill.get(i, {})
    im[2] = struct.pack(f'<{im[0] * im[1]}H', *[f.get(p, 0) if v == KEY else v for p, v in enumerate(im[2])])
NONBLACK_FILL = sum(v != 0 for f in fill.values() for v in f.values())

# ---- the panel frame as strips (saves RAM). The MK2's frame image (node 106: 768 x 288 at 14, 8, right in
# front of the panel's black fill) is black but its grey lines, and as one image it takes 442 KB, more than the chain
# with the Colored Waveforms project leaves (its RGB buffer starts right after the image). It becomes its non-black
# pixels only: per 8-px column block (every image is a multiple of 8 wide), each run of rows with any non-black pixel,
# neighbouring blocks with the same run joined. The strips take the frame's place in the node list (behind every
# button, in front of the fill) and do not overlap, so the frame shows as before: its lines from the strips, its black
# from the fill. (After the transparent pixels above: those took the frame's pixels behind them.)
FRAME_NODE, FRAME_IMG = 106, 0x552
fj = NODE_AT[('mk2', FRAME_NODE)]
frb, ft, fdep, _ = nodes[fj]
fi = struct.unpack_from('<I', frb, 12)[0] - IMG0
FX, FY = struct.unpack_from('<HH', frb, 8)
fw, fh = imgs[fi][:2]
fpx = struct.unpack(f'<{fw * fh}H', imgs[fi][2])
assert ft == 1 and fj == NNODE - 2 and nodes[-1][1] == 3 and fi == len(imgs) - 1 and imgs[fi][3] == ('mk2', FRAME_IMG) \
    and (FX, FY, fw, fh) == (14, 8, 768, 288) and KEY not in fpx, "the MK2 panel frame: the last image, before the fill"
runs = []
for cx in range(fw // 8):
    on = [any(fpx[y * fw + 8 * cx:y * fw + 8 * cx + 8]) for y in range(fh)] + [False]
    y0 = None
    for y, v in enumerate(on):
        if v and y0 is None:
            y0 = y
        elif not v and y0 is not None:
            runs.append((cx, y0, y)); y0 = None
rects = []                                        # [first block, end block, first row, end row]
for cx, y0, y1 in runs:
    r = next((r for r in rects if r[1] == cx and r[2:] == [y0, y1]), None)
    if r:
        r[1] = cx + 1
    else:
        rects.append([cx, cx + 1, y0, y1])
FRAME = [(8 * a, y0, 8 * (b - a), y1 - y0) for a, b, y0, y1 in rects]    # frame-local x, y, w, h
cover = [0] * (fw * fh)
for x, y, w, h in FRAME:
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            cover[yy * fw + xx] += 1
assert max(cover) == 1 and all(cover[p] for p in range(fw * fh) if fpx[p]), "frame strips: disjoint, every line pixel"
del remap[('mk2', FRAME_IMG)]
imgs.pop()
strips = []
for k, (x, y, w, h) in enumerate(FRAME):
    remap[('frame', k)] = IMG0 + len(imgs)
    imgs.append([w, h, struct.pack(f'<{w * h}H', *[fpx[(y + yy) * fw + x + xx] for yy in range(h) for xx in range(w)]),
                 ('frame', k)])
    rb = bytearray(frb)
    struct.pack_into('<HHI', rb, 8, FX + x, FY + y, remap[('frame', k)])
    strips.append([rb, 1, fdep, ('frame', k)])
nodes[fj:fj + 1] = strips
NNODE = len(nodes)
NODE_AT = {n[3]: g for g, n in enumerate(nodes)}
# the other players' badges: the last ids; node 0x35 keeps the record's "1" (0xfe)
for s_ in BADGE_SRC[1:]:
    remap[('mk2', s_)] = IMG0 + len(imgs)
    imgs.append([BW, BH, struct.pack(f'<{BW * BH}H', *badge_px[s_]), ('mk2', s_)])
BADGE_NODE = NODE_AT[('mk2', 0x35)]
BADGES = [remap[('mk2', s_)] for s_ in BADGE_SRC]   # image id of player 1..4's badge
assert BADGE_NODE == BADGE_J and struct.unpack_from('<I', nodes[BADGE_NODE][0], 12)[0] == BADGES[0]

# ---- node records + node / depth tables
blob = b''.join(bytes(rb) for rb, *_ in nodes)
NODES = alloc(len(blob))
put_bytes(NODES, blob)
offs, o = [], 0
for rb, *_ in nodes:
    offs.append(o); o += len(rb)
NTAB = alloc(4 * NNODE)
put_bytes(NTAB, b''.join(struct.pack('<I', NODES + o) for o in offs))
NDEP = alloc(2 * NNODE + 4)
put_bytes(NDEP, struct.pack(f'<{NNODE}H', *[n[2] for n in nodes]) + bytes(4))

# ---- private panel class: the nav class code (literal pool included, same 4-byte phase) + its vtable
assert CLASS_700 % 4 == 0 and u32(CLASS_700 + CLASS_VT_LIT) == 0xa8071438
vt_old = u32(CLASS_700 + CLASS_VT_LIT) & 0x1fffffff
CLASS = alloc(CLASS_SZ)
put_bytes(CLASS, cls7)
VT = alloc(4 * VT_WORDS)
for i in range(VT_WORDS):
    f = u32(vt_old + 4 * i)
    put32(VT + 4 * i, f - CLASS_700 + CLASS if CLASS_700 <= f < CLASS_700 + CLASS_SZ else f)
assert sum(CLASS_700 <= u32(vt_old + 4 * i) < CLASS_700 + CLASS_SZ for i in range(VT_WORDS)) == 6
put32(CLASS + CLASS_VT_LIT, 0xa0000000 | VT)

# ---- descriptor header + panel record
struct.pack_into('<I', hdr, 0x00, CLASS)
struct.pack_into('<I', hdr, 0x3c, NNODE)
struct.pack_into('<I', hdr, 0x38, NTAB)
struct.pack_into('<I', hdr, 0x40, NDEP)
DESC = alloc(HDR_SZ)
put_bytes(DESC, hdr)
REC = alloc(REC_SZ)
put_bytes(REC, struct.pack('<IIHHHHI', PANEL_REC, 0, 4, 4, 800, 319, DESC))

# ---- image directory extension + compressed pixels (appended after the area)
# Every image is stored compressed (img_lz.py: LZ77 on 16-bit pixels, about 1/7 of the raw size) and unpacked by the
# lookup into ONE shared buffer, SLOT, when it is asked for an image other than the one SLOT holds (LAST, an index;
# -1 while unpacking). Every record of ours points at SLOT. One buffer is enough because the 700 reads an image's pixels
# only right after looking it up, in the same call: the image object's draw FUN_08d255d2 looks up its id (+0x44) and
# blits it (FUN_08c2d3b4 -> FUN_08c36326 -> FUN_08c30fb8 -> FUN_08c2ee6c); the loader FUN_08d22082 and SetImage
# FUN_08d20b60 only read the size. FUN_08c2ee6c hands an RGB565 image to the SH7724 2D engine (command list
# FUN_08c938b0: source 0x4c, pitch 0x58, colour key 0x80; start FUN_08c92d46) and waits for its end (FUN_08c9408e,
# infinite timeout) before it returns: the engine reads SLOT by DMA, from RAM. The app runs with a copy-back operand
# cache (CCR 0x105, set at 0x08000886), so the unpacker writes its lines back (ocbp + synco) before it returns. (The
# raw images took 584 KB; this is the streams + one image of the largest size.)
EXTDIR = alloc(44 * len(imgs))
CTAB = alloc(4 * len(imgs))                     # index -> its stream
LAST = alloc(4)
put32(LAST, 0xffffffff)
streams = [img_lz.encode(list(struct.unpack(f'<{w * h}H', px))) for w, h, px, _ in imgs]
assert all(img_lz.decode(s, w * h) == list(struct.unpack(f'<{w * h}H', px)) for s, (w, h, px, _) in zip(streams, imgs))
for i, ((w, h, px, old), s) in enumerate(zip(imgs, streams)):
    img += b'\0' * (-len(img) % 4)
    put32(CTAB + 4 * i, B + len(img))
    img += s
    r = EXTDIR + 44 * i
    put_bytes(r, bytes(44))
    put16(r + 4, w); put16(r + 6, h)
    img[r + 24 - B] = 2                         # RGB565, no alpha plane
    put32(r + 28, 44 * i)
img += b'\0' * (-len(img) % 32)
SLOT, SLOT_SZ = B + len(img), max(w * h * 2 for w, h, *_ in imgs)
img += bytes(SLOT_SZ)
for i in range(len(imgs)):
    put32(EXTDIR + 44 * i + 32, SLOT - IMGDIR_700)   # relative to the stock directory base (the lookup adds it)
RAW_BYTES, LZ_BYTES = sum(w * h * 2 for w, h, *_ in imgs), sum(len(s) for s in streams)
assert B + len(img) <= RGB_RAM, f"appended data ends at {B + len(img):#x}, inside the RGB scratch RAM"
CMAX = IMG0 + len(imgs)

# ---- extended image lookup
# The head: stock (`sts.l macl,@-r15; ...`: we patch it to `sts.l macl; mov.l @(+8),r1; jmp @r1`), an earlier stage's
# head of that same form ('macl': entered with macl pushed), or the Tweaks project's `mov.l @(+8),r0; jmp @r0; nop;
# nop` ('raw': entered as the lookup itself, macl not pushed; its hook replays the displaced prologue). Chained, we go
# in front of the literal at LOOKUP_FN+8 and hand every other id on in the state we got it.
if img[LOOKUP_FN - B:LOOKUP_FN - B + 16].hex() == LOOKUP_STOCK:
    chained = False
elif u16(LOOKUP_FN) == 0x4f12 and u16(LOOKUP_FN + 2) == 0xd101 and u16(LOOKUP_FN + 4) == 0x412b:
    chained = 'macl'
else:
    assert [u16(LOOKUP_FN + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009], \
        "image lookup: neither stock nor an earlier stage's `mov.l @(+8),r1 / r0; jmp` head"
    chained = 'raw'
prev = u32(LOOKUP_FN + 8) if chained else 0
lsrc = """
sc_lookup:                  ; entered from the lookup head: r4 = image id (macl pushed, unless chained 'raw')
    mov.w   sc_img0, r2
    cmp/ge  r2, r4
    bf      sc_prev
    mov.w   sc_cmax, r3
    cmp/ge  r3, r4
    bt      sc_prev
""" + ("""    sts.l   macl, @-r15     ; (what the stock head does: the stock code we re-enter pops it)
""" if chained == 'raw' else "") + """    sub     r2, r4          ; r4 = our index (kept to the end)
sc_ours:
    mov.l   sc_last, r1     ; SLOT holds it already?
    mov.l   @r1, r0
    cmp/eq  r4, r0
    bt      sc_have
    mov     #-1, r0         ; SLOT is no image while it is unpacked
    mov.l   r0, @r1
    mov     r4, r0
    shll2   r0
    mov.l   sc_ctab, r3
    mov.l   @(r0,r3), r3    ; r3 = the stream (img_lz.py)
    mov.l   sc_slot, r5     ; r5 = where the next pixel goes
    mov.w   sc_k7fff, r7
sc_tag:
    mov.w   @r3+, r0        ; tag: 0 end, 1..0x7fff literals, 0x8000 + n a match
    cmp/pz  r0
    bf      sc_match
    tst     r0, r0
    bt      sc_done
sc_lit:
    mov.w   @r3+, r2
    dt      r0
    mov.w   r2, @r5
    bf/s    sc_lit
    add     #2, r5
    bra     sc_tag
    nop
sc_match:
    and     r7, r0          ; n pixels
    mov.w   @r3+, r2        ; from d pixels back
    extu.w  r2, r2
    add     r2, r2
    mov     r5, r6
    sub     r2, r6
sc_copy:
    mov.w   @r6+, r2
    dt      r0
    mov.w   r2, @r5
    bf/s    sc_copy
    add     #2, r5
    bra     sc_tag
    nop
sc_done:
    mov.l   sc_slot, r6     ; the 2D engine reads the pixels from RAM, the operand cache is copy-back: write the
sc_wb:                      ; lines just unpacked back (r5 = their end), as the stock DMA flush 0x08b3bdb0 does
    .word   0x06a3          ; ocbp @r6
    add     #32, r6
    cmp/hs  r5, r6
    bf      sc_wb
    .word   0x00ab          ; synco: written back before the engine is started
    mov.l   r4, @r1         ; SLOT holds image r4
sc_have:
    mov     #44, r3
    mul.l   r4, r3
    sts     macl, r6
    mov.l   sc_extdir, r1
    bra     sc_back
    add     r1, r6
sc_prev:
""" + ("""    mov.l   sc_prevfn, r0   ; the Tweaks lookup hook, entered as its head enters it (r0 = its address)
    jmp     @r0
    nop
""" if chained == 'raw' else """    mov.l   sc_prevfn, r1   ; an earlier stage's lookup, same state as on entry
    jmp     @r1
    nop
""" if chained else """    cmp/pz  r4              ; the stock lookup: ids 0..1018 from the stock directory
    bf      sc_fail
    mov.w   sc_n700, r2
    cmp/ge  r2, r4
    bt      sc_fail
    mov.l   sc_dirvar, r2
    mov.l   @r2, r1
    mov     #44, r3
    mul.l   r4, r3
    sts     macl, r6
    add     r1, r6
""") + """sc_back:
    mov     #24, r0
    mov.l   sc_imgbase, r5
    mov.l   sc_reentry, r1
    jmp     @r1
    nop
sc_fail:
    mov     #0, r0
    rts
    lds.l   @r15+, macl
    .align 4
sc_extdir:
    .long EXTDIR
sc_imgbase:
    .long IMGDIR_700
sc_reentry:
    .long REENTRY
sc_dirvar:
    .long DIRBASE_VAR
sc_prevfn:
    .long PREV
sc_last:
    .long LAST
sc_ctab:
    .long CTAB
sc_slot:
    .long SLOT
sc_img0:
    .word IMG0
sc_cmax:
    .word CMAX
sc_n700:
    .word N700
sc_k7fff:
    .word 0x7fff
    .align 4
"""
CODE = alloc(0x100)
asm = Asm(CODE, dict(EXTDIR=EXTDIR, IMGDIR_700=IMGDIR_700, REENTRY=LOOKUP_REENTRY, DIRBASE_VAR=DIRBASE_VAR,
                     PREV=prev, IMG0=IMG0, CMAX=CMAX, N700=N_IMG_700, LAST=LAST, CTAB=CTAB, SLOT=SLOT))
asm.src(lsrc)
code = asm.assemble()
assert len(code) <= 0x100
put_bytes(CODE, code)
LK, asm_lk_ours = asm.labels['sc_lookup'], asm.labels['sc_ours']
if not chained:
    put_bytes(LOOKUP_FN + 2, bytes.fromhex('01d12b410900'))   # mov.l @(+8),r1; jmp @r1; nop
put32(LOOKUP_FN + 8, LK)

# ---- the new record in the root tables
NEW_TOTAL = TOTAL + 1 + NNODE
hi8 = (NEW_TOTAL + 0x80) >> 8                   # total = (hi8 << 8) + lo8, lo8 a signed byte
lo8 = NEW_TOTAL - (hi8 << 8)
assert -0x80 <= lo8 <= 0x7f and 0 < hi8 <= 0x7f
TBL = alloc(4 * (NREC + 1))
put_bytes(TBL, b''.join(struct.pack('<I', r) for r in recs[:INSERT_AT] + [REC] + recs[INSERT_AT:]))
DEP = alloc(2 * (NREC + 1) + 2)
put_bytes(DEP, b''.join(struct.pack('<H', d) for d in depths[:INSERT_AT] + [INSERT_DEPTH] + depths[INSERT_AT:] + [0]))
put32(ROOT_TBL_LIT, TBL)
put32(ROOT_DEP_LIT, DEP)
for a in movs:
    put16(a, (u16(a) & 0xff00) | (NREC + 1))
for mv, _, ad in TOTAL_SITES:
    put16(mv, (u16(mv) & 0xff00) | hi8)
    put16(ad, (u16(ad) & 0xff00) | (lo8 & 0xff))
# post-order: the objects of the records before the insertion, then the panel's nodes, then the panel object
FIRST = max(GI_REC) + 1                         # 0x255: right after the last panel of the stack
PANEL_GI = FIRST + NNODE
SHIFT = NNODE + 1                           # the background, the screen stack and the 2 layers move up by this

# ---- stage 3: a screen mode for the shortcut screen, as on the XDJ-1000MK2
# How the 700 (and MK2) GUI picks what is on screen:
# * the UI task's mode, MODE_VAR (getmode FUN_08db0df4; setmode FUN_08dab058 queues BROWSE_CMD MODE_CHANGE): 1 main,
#   2 browse, 3 tag list, 6 utility, 7 perform, ...; the UI task copies its display state to the display task, with the
#   display mode at +4 computed by FUN_08db1ba0 from the UI mode (main 2, browse 0..12, perform 0x15, ...; unknown -> 2);
# * the display task's screen manager (0x0e7369e8) applies it (FUN_08dd2c0e): a record table (0x18 bytes per display
#   mode, +0x14) gives the screen of the display mode; for each entry of the screen table ({id, panel gi, enter, exit},
#   +0x10) the screen's panel is shown and its enter function called if it is that screen, else hidden and its exit
#   function called. Only the active screen refreshes, so nothing of the other screens draws (browse list, waveforms).
# The MK2 has 9 screens (6 = the shortcut, gi 0x438) and 31 display modes (30 = {6, -1, -1, 2, -1, -1}); its SHORTCUT
# key toggles UI mode 10 <-> the previous mode, and its mapping gives display mode 30 for UI mode 10. Here likewise:
# screen 5 = the shortcut panel (screen table copied + 1 entry, loop count 5 -> 6), display mode 24 = the MK2's record 30
# (record table copied + 1 record), FUN_08db1ba0 returns 24 for UI mode 10 (entry hook), and the keys:
# * key table (0x0BA39730: 12 x {pressed, ticks, stage, handler}, filled by FUN_08db1f40 through the one literal
#   KEY_INIT_LIT): sc_keyinit runs it and puts sc_key in slot 0 (REKORDBOX) and sc_back in slot 10 (BACK), keeping the
#   stock handlers. The state machine (FUN_08db1f82) reports the press (stage 1), stage 2 after 166 ticks, 3 after 333
#   and the release (only while the stage is not 0); the dispatcher (FUN_08db2046) calls every handler whose stage != 0.
#   The stock handlers clear EVERY key's stage (FUN_08db2096), so the stock REKORDBOX handler FUN_08db2266 (pre-step,
#   source select FUN_08dab0d8(4), the clear) runs once, at the press; its release never reaches it. So does the UI
#   task's GO_TOP_DIRECTORY event (always), and its GO_PLAYMODE event when the mode is not 1 already (in mode 1 it
#   skips both its setmode(1) and the clear, 0x08dcf81e); then a held key gets no event at all, not even its release.
# * sc_key decides a press by its stage: a short press (released at
#   stage 1) runs the stock handler once, at its RELEASE, and the button's "pressed" look comes with it (rb_state below);
#   a long press (stage 2) opens the shortcut screen (prev mode = mode; setmode(10)) once, and nothing of the key's
#   own (no stock handler, no pressed look, no source) at any later release, also not after BACK. A press seen first at
#   its release with stage 2+ (the UI task late) opens then. 'fired' (VARS+0) is the opening of THIS press: stage 1
#   held is always a new press and clears it, and rb_state clears it once the key is up with no stage left (a release
#   that never came: another key or a UI event cleared the stages while it was held).
# * sc_back: in UI mode 10, BACK returns to the previous mode (setmode(prev)) and swallows that press; otherwise stock.
#   Its 'held' flag (VARS+0x10) has the same lost-release twin: besides its first-tick rule, rb_state clears it once
#   BACK is up with no stage left (a UI task that first looks at the next BACK press after its first tick still sees
#   a new press).
# * every other key works as in stock: BROWSE, TAG LIST, MENU, PERFORM, ... switch the mode away from 10, which closes
#   the shortcut screen by itself.
# The screen's enter function (display task) moves the panel up the screen stack's child list to just below the dialog
# panel (a stack draws its children in list order), so it covers the nav / top bar as on the MK2 while dialogs and the
# keyboard still come on top.
KEY_TABLE, KEY_INIT, KEY_INIT_LIT = 0x0ba39730, 0x08db1f40, 0x08daaac4
SLOT_RB, SLOT_BACK = 0, 10
GETNODE = 0x08db57b4                            # GETNODE(NULL, gi) = the root's global object lookup
GETMODE, SETMODE = 0x08db0df4, 0x08dab058
SC_MODE, SC_DMODE, SC_SCREEN = 10, 24, 5
MGR_INIT_SCREENS, MGR_INIT_RECORDS = 0x08dd2dc0, 0x08dd2db8   # literals of the manager init (screen table, records)
APPLY_COUNT = 0x08dd2c7c                        # `mov #5,r14`: the screen loop of FUN_08dd2c0e
DMODE_FN = 0x08db1ba0                           # display mode of the UI mode (one caller, a bsr at 0x08db1748)
# The UI task applies a MODE_CHANGE (message 0x1002, FUN_08dcd52c) with the mode passed through FUN_08db85d8, which keeps
# 1..7 and turns anything else into 0 (the MK2's keeps its modes up to 10): its literal in that handler gets sc_norm,
# which also keeps 10. (The other literal of FUN_08db85d8, in the list code FUN_08daff84, is left alone: that function
# does nothing for a mode it does not know.)
NORM_FN, NORM_LIT = 0x08db85d8, 0x08dcd978
DIALOG_GI = 0x041

assert u32(KEY_INIT_LIT) == KEY_INIT and u16(0x08daaa04) == 0xd12f, "the UI task's key-table init call"
assert [B + o for o in range(0, IMG_END - B, 4) if struct.unpack_from('<I', img, o)[0] == KEY_INIT] == \
    [KEY_INIT_LIT], "the key-table init literal is not unique"
assert u32(0x08db211c) == KEY_TABLE and u32(0x08db2120) == 0x08db2266 and u32(0x08db2148) == 0x08db2e18, \
    "key table slot 0 = REKORDBOX, slot 10 = BACK"
UISTATE = u32(0x08db0ffc)
assert UISTATE == 0x0ba371d4 and u16(GETMODE) == 0xd681 and (GETMODE & ~3) + 4 + 4 * 0x81 == 0x08db0ffc, \
    "getmode = mov.l @(0x08db0ffc),r6; rts; mov.l @r6,r0 (MODE_VAR)"
# the screen manager's tables, as the manager init loads them
SCREENS, RECORDS = rom(u32(MGR_INIT_SCREENS)), rom(u32(MGR_INIT_RECORDS))
assert (SCREENS, RECORDS) == (0x08e637fc, 0x08e6384c)
screens = [struct.unpack_from('<4I', img, SCREENS + 16 * i - B) for i in range(5)]
assert [s[0] for s in screens] == [0, 1, 2, 3, 4] and [s[1] for s in screens] == [0x13f, 0x194, 0x1db, 0xffff, 0xffff]
assert u16(APPLY_COUNT) == 0xee05, "the apply loop count `mov #5,r14`"
assert u32(NORM_LIT) == NORM_FN and [B + o for o in range(0, IMG_END - B, 4)
                                     if struct.unpack_from('<I', img, o)[0] == NORM_FN] == [0x08db02c4, NORM_LIT]
records = bytes(img[RECORDS - B:RECORDS - B + 0x18 * SC_DMODE])
assert struct.unpack_from('<6I', records, 0x18 * 2) == (1,) + (0xffffffff,) * 5, "display mode 2 = the main screen"
assert struct.unpack_from('<6I', mk2, 0x095f5b1c + 0x18 * 30 - B) == (6, 0xffffffff, 0xffffffff, 2, 0xffffffff,
                                                                         0xffffffff), "MK2 display mode 30 = shortcut"
DM_PROLOGUE = 'c62fd62fe62f224ff47f12dc'           # mov.l r12..r14,@-r15; sts.l pr; add #-12,r15; mov.l @(lit),r12
assert img[DMODE_FN - B:DMODE_FN - B + 12].hex() == DM_PROLOGUE
DM_LIT = u32((DMODE_FN + 10 & ~3) + 4 + 4 * 0x12)   # what that `mov.l @(lit),r12` loads

# ---- stage 4: touch on the shortcut screen
# The panel task's touch handler (FUN_08dd0128(touching, x, y, raw key buffer), through the one literal TOUCH_LIT; the
# Beat Jump mod chains its perform wrapper on the same literal) maps a touch to a region of the region table 0x080d5d38
# ({x, y, w, h, handler} x 0x1d; 0x1e = none, 0x1d = dead) for the current UI mode, and the region's handler only sets
# a bit in the raw key buffer (BROWSE = +0x67 bit 3, ...), i.e. a touch is a key press. In UI mode 10 the "other modes"
# path would still hit the top bar, the source buttons and the main screen's buttons under the panel. So sc_touch, in
# UI mode 10, owns every touch that starts above the info bar (y < 319): the stock region is held dead, the tile under
# the finger is recorded, and the release over that same tile leaves the tile as the pending action. A touch that
# starts on the info bar (TIME, VINYL BRAKE, SLIP, SYNC, MASTER, the needle strip) goes to the stock handler as always.
# A finger that is already down when the screen takes the touch - the stock handler still
# holds a region for it (REGION_VAR != 0x1e, which the stock handler stores at every report without a touch,
# 0x08dd0184): the button that was long-pressed, a slide off it, the PERFORM tap that set UI mode 10 back (PERFORM
# restores the mode it saved, 0x08db25c6) - is ours on NO tile until it lifts, wherever it is (else the tile under it
# acts at once). A lift outside UI mode 10 ends a touch of ours too (the screen left with the finger down kept its
# owner flag until the first report without a touch back in mode 10: harmless with the stock parser, which calls the
# chain on every report, but the state is clean at once).
# The screen's refresh (sc_enter, the display task, about 10x a second) sets each tile's button group: selected (from
# its setting) + pressed (finger on it), only when it changes; then it runs the pending action.
#   group states: 4- and 6-state tiles 0 normal, 1 selected, 2 pressed, 3 selected + pressed (4/5 disabled, unused);
#                 3-state tiles (LOAD / SAVE, TRACK / PLAYLIST / SEARCH / MATCHING) 0 normal, 1 pressed (2 disabled)
#   actions: WAVEFORM COLOR BLUE / RGB / 3BAND = the stock routines the MK2 tap uses (see the Colored Waveforms project):
#     the device-ready check FUN_08cfaa94(player, USB), then FUN_08cfac26(player, USB, 1 | 3 | 4) (the settings task
#     applies it and writes DEVSETTING.DAT), or with no stick the device byte DEVSET_COLOR directly; the selected tile
#     follows DEVSET_COLOR. With the Colored Waveforms stage in the input the tap goes to its wc_set
#     instead, which does the same, waits for the settings task and packs the settings record (WC_SET below). The other tiles (PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE - Tweaks; MY SETTINGS
#     LOAD / SAVE; the browse jumps) are described below.
TOUCH_LIT, TOUCH_FN, REGION_VAR, Y_INFO = 0x08d5278c, 0x08dd0128, 0x0c0e75bc, 319
SETGROUP = 0x08db5858                           # SETGROUP(panel, node index, state) = GETNODE(panel, i)->vt[0x38](state)
DEVSET_COLOR, WF_SETTER, WF_READY, PLAYER_TABLE, USB_SLOT = 0x0a8be93a, 0x08cfac26, 0x08cfaa94, 0x0a8be54c, 3
assert u32(0x08dd0350) == REGION_VAR, "the touch handler's region variable"
REGION_NONE = 0x1e                              # REGION_VAR with no stock region held: the stock handler
                                                # stores it at every report without a touch
assert [u16(a) for a in (0x08dd0134, 0x08dd013a, 0x08dd013c, 0x08dd0184, 0x08dd0188, 0x08dd018e)] == \
    [0x2448, 0xdb85, 0x8f25, 0xe200 | REGION_NONE, 0x2b22, 0x8800 | REGION_NONE], \
    "FUN_08dd0128: no touch -> REGION_VAR = 0x1e (mov #30,r2; mov.l r2,@r11); a touch with 0x1e = a new one"
assert [B + o for o in range(0, IMG_END - B, 4) if struct.unpack_from('<I', img, o)[0] == u32(TOUCH_LIT)] == \
    [TOUCH_LIT], "the touch handler literal is not unique"
TOUCH_PREV = u32(TOUCH_LIT)                     # the stock handler, or a mod's wrapper in front of it
assert TOUCH_PREV == TOUCH_FN or not (0x08d00000 <= TOUCH_PREV < IMG_END)
assert [u16(WF_SETTER + 2 * i) for i in range(6)] == [0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x4f12], "FUN_08cfac26"
assert [u16(WF_READY + 2 * i) for i in range(5)] == [0x4f12, 0xd678, 0xe098, 0x600c, 0x006e], "FUN_08cfaa94"
assert u32(0x08cfac78) == PLAYER_TABLE
#     PLAYHEAD (tile option 4, selected = LEFT): a tap toggles CENTER / LEFT. It is the Tweaks project's WAVEFORM CURRENT
#     POSITION (its build_wcp.py): its option byte WS (1 CENTER / 2 LEFT; both detail rasterizers read it) and its pick
#     wp_set(r4 = value) (the byte, the flash settings record, the stick's DEVSETTING.DAT byte 13), found in the input by
#     wp_set's head: `sts.l pr; mov.l r8; mov.l r9; mov r4,r8; mov.l WS,r1; mov r8,r0; mov.b r0,@r1; mov.l
#     <record packer>,r1`. Without that stage (the stock app) the tile keeps a byte of its own: it shows and toggles,
#     and nothing else reads it.
OPT = {BLUE_P: 1, RGB_P: 2, BAND3_G: 3, PH_G: 4}  # tile option: WAVEFORM COLOR 1 BLUE / 2 RGB / 3 3BAND, 4 PLAYHEAD
PH_OPT, PH_LEFT, PH_CENTER, REC_PACK = 4, 2, 1, 0x08d69b92
wcp = []
for o in range(IMG_END - B, len(src) - 16, 2):
    h = struct.unpack_from('<8H', src, o)
    if h[:4] == (0x4f22, 0x2f86, 0x2f96, 0x6843) and h[4] >> 8 == 0xd1 and h[5:7] == (0x6083, 0x2100) and h[7] >> 8 == 0xd1:
        lit = lambda at, d: struct.unpack_from('<I', src, ((B + o + at + 4) & ~3) + 4 * (d & 0xff) - B)[0]
        if lit(14, h[7]) == REC_PACK:
            wcp.append((B + o, lit(8, h[4])))
assert len(wcp) <= 1, "WAVEFORM CURRENT POSITION's wp_set found more than once"
PH_SET, PH_WS = wcp[0] if wcp else (0, None)      # (PH_WS without it: our own byte, VARS + 0x14)
#     WAVEFORM COLOR's flash copy (the tile saves the colour like MY SETTINGS): the Colored
#     Waveforms stage's wc_set(index 0 BLUE / 1 RGB / 2 3BAND) does what sc_wfset does (the device-ready check, then the
#     stock setter, or without a stick the byte itself), then waits until the settings task has applied the value (task
#     delay 2 ms at a time, at most 25 times) and runs the settings record packer, which keeps the colour in the player's
#     flash record (the record keeps no colour: the packer clears record byte 5 bits 6..7, boot = BLUE
#     - so the tile and MY SETTINGS stay the same path). With it in the input, sc_wfset hands every tap to it (the SEARCH tile
#     already waits in this display task with the same task delay); without it (the stock app, the Tweaks app) sc_wfset keeps its own
#     code and there is no flash copy (nothing would read one). Found by its head (sts.l pr; mov.l r8 / r9; mov r4,r0;
#     mov #2,r1; cmp/eq r1,r0; bt; cmp/eq #1,r0; movt r0; shll r0; add #1,r0) and its pool (DEVSET_COLOR, the stock setter,
#     the ready check, the record packer). SC_CW_WC_SET (the Combined build: stage 5's wc_set) must be what the search finds.
WC_HEAD = (0x4f22, 0x2f86, 0x2f96, 0x6043, 0xe102, 0x3010, None, 0x8801, 0x0029, 0x4000, 0x7001)
wcs, at = [], -1
while True:
    at = src.find(struct.pack('<4H', *WC_HEAD[:4]), at + 1)
    if at < 0:
        break
    if at % 2 or at + 22 > len(src):
        continue
    hw = struct.unpack_from('<11H', src, at)
    if not all(w is None and h >> 8 == 0x89 or h == w for h, w in zip(hw, WC_HEAD)):
        continue
    pool = {struct.unpack_from('<I', src, p)[0] for p in range((at + 0x40) & ~3, min(at + 0x140, len(src) - 3), 4)}
    if {DEVSET_COLOR, WF_SETTER, WF_READY, REC_PACK} <= pool:
        wcs.append(B + at)
assert len(wcs) <= 1, f"Colored Waveforms' wc_set found more than once: {[hex(a) for a in wcs]}"
WC_SET = wcs[0] if wcs else 0
if 'SC_CW_WC_SET' in os.environ:
    try:
        want = int(os.environ['SC_CW_WC_SET'], 0)
    except ValueError:
        raise SystemExit(f"build_shortcut: SC_CW_WC_SET={os.environ['SC_CW_WC_SET']!r} is not an address (stage 5's syms missing?)")
    if WC_SET != want:
        raise SystemExit(f"build_shortcut: the WAVEFORM COLOR tile's setter disagrees with the Colored Waveforms stage: "
                         f"SC_CW_WC_SET {want:#x}, the input's code gives {hex(WC_SET) if WC_SET else 'nothing'} "
                         f"(wc_set's head or pool changed? update WC_HEAD here)")
elif not WC_SET:
    print("build_shortcut: note: no Colored Waveforms wc_set in the input: the WAVEFORM COLOR tile sets the colour "
          "without a flash copy", file=sys.stderr)
tiles = []                                      # (x0, y0, x1, y1, group node, states, option), screen coordinates
for g, (rb, t, dpt, _) in enumerate(nodes):
    if t != 6:
        continue
    kids = []
    k = g - 1
    while k >= 0 and nodes[k][2] == dpt + 1:
        kids.append(k); k -= 1
    assert kids and all(nodes[c][1] == 1 for c in kids)
    first = nodes[kids[-1]][0]
    x, y = struct.unpack_from('<HH', first, 8)
    i = struct.unpack_from('<I', first, 12)[0] - IMG0
    c0, c1 = ART_COLS[i]                        # the button's art, without its transparent columns
    assert all(struct.unpack_from('<HH', nodes[c][0], 8) == (x, y) for c in kids)
    tiles.append((x + 4 + c0, y + 4, x + 4 + c1, y + 4 + imgs[i][1], g, len(kids), OPT.get(g, 0)))
_NQ = 11 if PM_ST else 10                       # (TW_PM_STACKED=0: 19 tiles)
assert len(tiles) == 9 + _NQ and [tl[5] - (1 if GREY and tl[4] == PH_G else 0) for tl in tiles] == \
    ([4] * _NQ + [3, 3] if PH_PLACE == 'phase' else [4] * (_NQ - 1) + [3, 3] + [4]) + [6] * 3 + [3] * 4, \
    "the tiles' states (T5-2 GREY: PLAYHEAD 5, its disabled state 4; T5-3: PLAYHEAD after LOAD / SAVE; T6-12: STACKED)"
PH_TILE = [tl[:4] for tl in tiles if tl[4] == PH_G]
assert PH_TILE == [(238, 50, 306, 103) if PH_PLACE == 'phase' else (476, 137, 595, 190)], \
    f"the PLAYHEAD tile {PH_TILE} (T5-3: SC_PH_PLACE={PH_PLACE}; 2026-12-04, PH-B: media side by side, x 476..594)"
# the tap's half: x < PH_MID the left segment (CENTER: its 58 columns, the left border and the
# separator), x >= PH_MID the right one (LEFT); 0 = no split (SC_PH_PLACE=phase: any tap toggles)
PH_MID = PH_TILE[0][0] + ph_art.SPLIT if PH_SIDE else 0
assert PH_MID in (0, 536)
tiles = [(x0, y0, min([x1] + [b[0] for b in tiles if b[1] == y0 and x0 < b[0] < x1]), y1, g, n, o)
         for x0, y0, x1, y1, g, n, o in tiles]  # (segments meet: the right border is the left segment's)
assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for i, a in enumerate(tiles)
               for b in tiles[i + 1:]), "tiles overlap"
assert all(tl[3] <= Y_INFO for tl in tiles)
# The quick settings (MK2 order): PHASE METER TYPE 1 / TYPE 2, HOT CUE AUTO LOAD ON / SETTINGS / OFF, QUANTIZE BEAT VALUE
# 1/8 / 1/4 / 1/2 / 1. They belong to the Tweaks project (stages 2, 1, 3), found in the input by their code:
#   PMS     stage 2's state (+0 type: 1 = TYPE 2, +1 0xa5 = valid), from its MY SETTINGS pick
#           `mov.l PMS,r1; mov r3,r0; mov.b r0,@r1; mov #0xa5,r0; mov.b r0,@(1,r1)`
#   AUTOLD  stage 1's HOT CUE AUTO LOAD word (0 rekordbox SETTING / 1 ON / 2 OFF), from its Utility setter al_set
#           `mov r4,r0; add #-1,r0; cmp/pz r0; bt; mov #2,r0; mov.l AUTOLD,r1; rts; mov.l r0,@r1`
#   QV      stage 3's QUANTIZE BEAT VALUE word (0 = 1 Beat .. 3 = 1/8), from its Utility setter qb_set
#           `mov #3,r0; cmp/hi r0,r4; bf; mov #3,r4; sub r4,r0; mov.l QV,r1; rts; mov.l r0,@r1`
# A tap writes the value (PMS: and its valid byte) and runs the settings record packer FUN_08d69b92 (no arguments; the
# Tweaks stages' pack hooks are chained on its entry), exactly what those stages' own picks do: the flash record follows.
# Without a stage (the stock app) the tiles keep a word of their own: they show and switch, nothing else reads it.
# PMS: the phase meter's MY SETTINGS pick is stage 2's pm_set (`mov r4,r0` = 0x6043, the
# one MY SETTINGS engine passes the type in r4); an older inline pick (`mov r3,r0` = 0x6033) is also accepted
# (each form at most once; both forms -> refused)
TW_SIGS = {
    'PMS': ([None, 0x6043, 0x2100, 0xe0a5, 0x8011], [None, 0x6033, 0x2100, 0xe0a5, 0x8011])
           + (() if PM_ST else ([None, 0x6043, 0x8801, 0x0029, 0x2100, 0xe0a5, 0x8011],)),
    # (TW_PM_STACKED=0: pm_set maps r4 to 0 / 1 first - `cmp/eq #1,r0; movt r0` between the move and the store)
    'AUTOLD': [0x6043, 0x70ff, 0x4011, 0x8900, 0xe002, None, 0x000b, 0x2102],
    'QV': [0xe003, 0x3406, 0x8b00, 0xe403, 0x3048, None, 0x000b, 0x2102],
}
PM_VALID = 0xa5


def tw_find(sig):
    hw = struct.unpack_from('<%dH' % (len(src) // 2), src)
    k = sig.index(None)
    hits = []
    for o in range(len(hw) - len(sig)):
        if all((hw[o + j] & 0xff00) == 0xd100 if w is None else hw[o + j] == w for j, w in enumerate(sig)):
            pc = B + 2 * (o + k)
            hits.append(struct.unpack_from('<I', src, ((pc + 4) & ~3) + 4 * (hw[o + k] & 0xff) - B)[0])
    assert len(hits) <= 1, f"a Tweaks setting found more than once: {[hex(h) for h in hits]}"
    return hits[0] if hits else None


def tw_find_any(sigs):
    if isinstance(sigs, list):
        return tw_find(sigs)
    hits = [h for h in (tw_find(sg) for sg in sigs) if h is not None]
    assert len(hits) <= 1, f"a Tweaks setting found in more than one form: {[hex(h) for h in hits]}"
    return hits[0] if hits else None


TW = {k: tw_find_any(v) for k, v in TW_SIGS.items()}
# The Tweaks addresses from the environment: the Combined build passes the stages' own symbols,
#   SC_TW_PMS (stage 10's PMS), SC_TW_AUTOLD (stage 1's AUTOLD), SC_TW_QV (stage 11's QV), SC_TW_WS and SC_TW_WP_SET
#   (stage 12's WS and labels.wp_set),
# all five or none. Given, the code search above must find exactly these: a search that finds nothing (a setter's head
# changed) or another address fails the build, instead of leaving a tile on a private byte (OWNSET / VARS + 0x14) that
# nothing reads. Without them (a standalone build: the stock app, the Tweaks app) the search alone decides, as before,
# and a tile left on its own byte is reported on stderr. (The bytes built are the same either way.)
SC_TW_ENV = {'SC_TW_PMS': 'PMS', 'SC_TW_AUTOLD': 'AUTOLD', 'SC_TW_QV': 'QV', 'SC_TW_WS': 'WS', 'SC_TW_WP_SET': 'wp_set'}
TW_FOUND = dict(TW, WS=PH_WS, wp_set=PH_SET or None)
TW_GIVEN = [e for e in SC_TW_ENV if e in os.environ]
if TW_GIVEN:
    if len(TW_GIVEN) != len(SC_TW_ENV):
        raise SystemExit(f"build_shortcut: {', '.join(e for e in SC_TW_ENV if e not in TW_GIVEN)} not set (with "
                         f"{', '.join(TW_GIVEN)}): pass all five Tweaks addresses or none")
    tw_bad = []
    for e, k in SC_TW_ENV.items():
        try:
            want = int(os.environ[e], 0)
        except ValueError:
            raise SystemExit(f"build_shortcut: {e}={os.environ[e]!r} is not an address (its stage's syms missing?)")
        if TW_FOUND[k] != want:
            tw_bad.append(f"{k}: {e} {want:#x}, the input's code gives "
                          f"{'nothing' if TW_FOUND[k] is None else hex(TW_FOUND[k])}")
    if tw_bad:
        raise SystemExit("build_shortcut: the SHORTCUT tiles' Tweaks wiring disagrees with the Tweaks stages' symbols "
                         "(a setter changed? update TW_SIGS / the wp_set head here): " + "; ".join(tw_bad))
elif not all(TW_FOUND.values()):
    print("build_shortcut: note: " + ", ".join(k for k, v in TW_FOUND.items() if not v) + " not in the input: their "
          "tiles keep a byte of their own (nothing else reads it); no SC_TW_* given to check against", file=sys.stderr)
OWNSET = alloc(12)                              # [PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE] without the stages
put_bytes(OWNSET, bytes(12))                    # (allocated in every build: the layout after it stays the same)
SETTINGS = {                                    # name -> (variable, size, flags: bit 0 valid byte at +1, bit 1 pack)
    'PMS': (TW['PMS'], 1, 3) if TW['PMS'] else (OWNSET, 4, 0),
    'AUTOLD': (TW['AUTOLD'], 4, 2) if TW['AUTOLD'] else (OWNSET + 4, 4, 0),
    'QV': (TW['QV'], 4, 2) if TW['QV'] else (OWNSET + 8, 4, 0),
}
QUICK = [('PMS', 0), ('PMS', 1)] + ([('PMS', 2)] if PM_ST else []) + [   # TYPE 1, TYPE 2, STACKED (not with TW_PM_STACKED=0)
         ('AUTOLD', 1), ('AUTOLD', 0), ('AUTOLD', 2),           # ON, SETTINGS (rekordbox), OFF
         ('QV', 3), ('QV', 2), ('QV', 1), ('QV', 0)]            # 1/8, 1/4, 1/2, 1
OPT_Q0 = 5                                      # tile options 5.. = QUICK[option - 5]
quick = [i for i, tl in enumerate(tiles) if tl[5] == 4 and tl[4] != PH_G]
assert [tiles[i][1] for i in quick] == [50] * (3 if PM_ST else 2) + [137] * 3 + [228] * 4, "the quick-setting rows (T6-12: PHASE METER 3)"
assert not PM_ST or ([tiles[i][4] for i in quick][2] == ST_G and tiles[quick[2]][0] == ST_X + 4), "the third PHASE METER tile is STACKED"
assert all(tiles[a][0] < tiles[b][0] for a, b in zip(quick, quick[1:]) if tiles[a][1] == tiles[b][1]), "left to right"
for k, i in enumerate(quick):
    tiles[i] = tiles[i][:6] + (OPT_Q0 + k,)
# The launchers: MY SETTINGS LOAD / SAVE and the browse jumps TRACK / PLAYLIST / SEARCH / MATCHING, as on the
# MK2 (FUN_0951ed8e / FUN_0951eea0 / FUN_0951e588..e778). A tap does nothing while one can't act; LOAD / SAVE are shown
# disabled then (their 3-state group's state 2, as the MK2 greys them), the browse jumps are not (their disabled art is
# not stored: BR_DROP).
#   LOAD      the MY SETTINGS poster FUN_08d9c9ce(0 = this player, USB) (the MK2's FUN_094f9e3a, byte for byte; the 700's
#             MENU popup calls it for its LOAD row), enabled while FUN_08cf4e7e(0, USB) says the stick's MY SETTINGS can be
#             loaded (the MK2's FUN_0943f0a4: the stick's MY SETTINGS found, and not while the deck is busy - FUN_08d86b24;
#             LOAD is greyed while a track plays, back once it is paused)
#   SAVE      FUN_08d9ca42(0, USB) (FUN_094f9eae), enabled while the stick is ready (FUN_08cfaa94, as WAVEFORM COLOR)
#   SEARCH    browse (SETMODE 2, the BROWSE key's own call), then FUN_08dab1dc: the 700's GO_SEARCH_CATEGORY, what holding
#             BROWSE does; enabled while the stick is ready
#   TRACK / PLAYLIST / MATCHING  the SEARCH sequence with the category TRACK (4) / PLAYLIST (5) / MATCHING (26)
#             instead of SEARCH (18), as the MK2's tiles post browse command 3 with their category (below: JKIND, jreq,
#             kconv / lbuild; MATCHING's list itself: src/matching.py); enabled while the stick is ready
OPT_L0 = OPT_Q0 + len(QUICK)                    # 15
LAUNCH = ['LOAD', 'SAVE', 'TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING']
L_MASK = {'LOAD': 2, 'SAVE': 1, 'SEARCH': 1, 'TRACK': 1, 'PLAYLIST': 1, 'MATCHING': 1}   # needs: bit 0 stick
L_SHOW = {'LOAD': 1, 'SAVE': 1, 'SEARCH': 0, 'TRACK': 0, 'PLAYLIST': 0, 'MATCHING': 0}   # shown disabled (else just idle)
if GREY:                                        # q_avail's bits (the MK2's rules), every launcher greys
    L_MASK = {'LOAD': 2, 'SAVE': 4, 'TRACK': 8, 'PLAYLIST': 16, 'SEARCH': 32, 'MATCHING': 64}
    L_SHOW = {n: 1 for n in L_MASK}
MS_LOAD, MS_SAVE, MS_LOADABLE, GO_SEARCH = 0x08d9c9ce, 0x08d9ca42, 0x08cf4e7e, 0x08dab1dc        # ready, bit 1 loadable
# SETMODE and GO_SEARCH_CATEGORY are both browse commands in ONE slot (BCMD: 1 MODE_CHANGE, 3 GO_SEARCH_CATEGORY, the
# browse task clears it when it takes the command): GO_SEARCH waits until the mode change is taken (the task delay
# DLY_TSK, 10 ms steps, at most 200 ms), as holding BROWSE gives the browse task time between the two (posted
# back to back, the mode change is lost).
# The browse task does not run on its own: the UI task (FUN_08dcf5c0) takes the slot (FUN_08daaa98) after each event it
# wakes for (wai_flg(UI flag, any bit, OR + clear)); the key handlers get that for free, the display task (where the
# refresh runs) does not. So each command is followed by set_flg(UI flag, 0x80): a bit the UI task has no handler for
# (it tests 1, 2, 4, 8, 0x10, 0x20, 0x100, 0x200, 0x400 and 0x10000+), it only wakes it. (Without it, MODE_CHANGE
# sits in the slot for seconds.)
BCMD, DLY_TSK, UI_FLAG, SET_FLG, UI_WAKE = 0x0ba371a8, 0x08e0335c, 0x0a8bcdf8, 0x08e009ac, 0x80
assert u32(0x08dab1c0) == BCMD and u32(0x08dab458) == BCMD, "the browse command slot (SETMODE / GO_SEARCH_CATEGORY)"
assert u32(0x08b5e8a0) == DLY_TSK and u32(0x08dcd150) == DLY_TSK, "the task delay"
assert u32(0x08dcf768) == UI_FLAG and u32(0x08daaad4) == UI_FLAG and u32(0x08daaad8) == SET_FLG, "the UI task's flag / set_flg"
assert u32(0x08dcf980) == 0x08daaa98, "the UI task takes the browse command after each event"

assert u32(0x08b8d080) == MS_LOAD and u32(0x08b8d07c) == MS_SAVE, "the MENU popup's MY SETTINGS LOAD / SAVE"
assert u32(0x08db2688) == GO_SEARCH and u32(0x08db2684) == SETMODE, "the BROWSE key's GO_SEARCH_CATEGORY / mode setter"
# The category jump (TRACK / PLAYLIST). On the MK2 browse command 3 carries the category (its slot +4) and the display
# side requests "jump to category" from the database task (message 0x709, type 13, +0x76 the category). The 700 has the
# same request with the category fixed to SEARCH, at both ends:
# * UI side: the receiver's GO_SEARCH_CATEGORY (message 0x100a, FUN_08dcd52c) calls FUN_08db0784 through the literal
#   0x08dce2ac (loaded only at 0x08dce0ea), which requests FUN_08db083c(ctx, 13, 8, 18, 0, 0, 0) and on success shows
#   the list (FUN_08dac480(ctx, 13, FUN_08db0dfa(), FUN_08db0df4())). jreq is that function with the category from
#   JKIND (18 = SEARCH unless a tile set it; one shot, jreq puts 18 back);
# * database side: the type-13 handler FUN_08b9427e converts the category (FUN_08b9dc36, literal 0x08b943a4, loaded
#   only at 0x08b94294), refuses anything but 18 (cmp/eq #18 at 0x08b942a2) and builds the list with 18 as the 5th
#   argument (FUN_08b7c628, literal 0x08b94648, loaded only at 0x08b94426, after `mov #18,r1; mov.l r1,@-r15`).
#   kconv keeps the converted category in KVAR and answers 18 for TRACK / PLAYLIST too; lbuild puts KVAR in the 5th
#   argument (the MK2's FUN_092bb018 passes its category the same way). The 700 then opens
#   [TRACK] (all tracks) and [PLAYLIST] (the playlist tree), with zero media context, as SEARCH.
#   lbuild also sets the database context's list state *ctx = 2 for these categories (r4 = the
#   handler's ctx, r14 at 0x08b94428), before the list and the reply are built, as the MK2's handler does. The 700's
#   handler writes 2 only after the reply (0x08b944aa / 0x08b944b2); the reply's title artwork id (FUN_08b96c74) gets
#   its kind byte only in state 2 (cmp/eq #2 at 0x08b96cba), and the UI (FUN_08dad01e -> FUN_08dacd18) forces TRACK
#   INFO on for a track list whose title kind byte is not 1 / 3 / 4: the first jump after boot (state not yet 2)
#   would open [TRACK] in the INFO view (display mode 6), docs/findings.md section 13.
DB_STATE_LATE = (0x08b944a6, 0x08b944b0)       # the handler's own `mov #2,r2; mov.l r2,@r14` (after the reply)
DB_TITLE_ID, DB_TITLE_TEST = 0x08b96c74, 0x08b96cb8   # FUN_08b96c74: mov.l @r7,r0; cmp/eq #2,r0 (r7 = ctx)
JREQ_LIT, JREQ, JREQ_DB, JREQ_F1, JREQ_F2, JREQ_SHOW = 0x08dce2ac, 0x08db0784, 0x08db083c, 0x08db0dfa, 0x08db0df4, 0x08dac480
DB_CONV_LIT, DB_CONV, DB_BUILD_LIT, DB_BUILD = 0x08b943a4, 0x08b9dc36, 0x08b94648, 0x08b7c628
assert u32(JREQ_LIT) == JREQ and u16(0x08dce0ea) == 0xd670, "the receiver's GO_SEARCH_CATEGORY request"
assert hashlib.sha256(img[JREQ - B:JREQ - B + 0x64]).hexdigest()[:16] == 'e1e54d0be12ae75c' and \
    (u32(0x08db081c), u32(0x08db0820), u32(0x08db0824)) == (JREQ_F1, JREQ_F2, JREQ_SHOW), "FUN_08db0784 (stock)"
assert u32(DB_CONV_LIT) == DB_CONV and u16(0x08b94294) == 0xd143 and u16(0x08b942a2) == 0x8812, "type-13 category test"
assert u32(DB_BUILD_LIT) == DB_BUILD and img[0x08b94422 - B:0x08b94428 - B].hex() == '12e1162f88d8', "type-13 list build"
assert img[0x08b94428 - B:0x08b9442a - B].hex() == 'e364', "the build's r4 = the handler's ctx (mov r14,r4)"
assert all(img[a - B:a - B + 2].hex() == '02e2' for a in DB_STATE_LATE) and \
    img[0x08b944aa - B:0x08b944ac - B].hex() == '222e' and img[0x08b944b2 - B:0x08b944b4 - B].hex() == '222e', \
    "the type-13 handler sets *ctx = 2 only after the reply"
assert u16(DB_TITLE_ID) == 0x2f96 and img[DB_TITLE_TEST - B:DB_TITLE_TEST + 4 - B].hex() == '72600288', \
    "FUN_08b96c74: the title artwork id's kind byte only in list state 2"
JKIND = alloc(4); put32(JKIND, 18)
KVAR = alloc(4); put32(KVAR, 18)
JCODE = alloc(0xd0)
jasm = Asm(JCODE, dict(JKIND=JKIND, KVAR=KVAR, JREQ_DB=JREQ_DB, JREQ_F1=JREQ_F1, JREQ_F2=JREQ_F2, JREQ_SHOW=JREQ_SHOW,
                       DB_CONV=DB_CONV, DB_BUILD=DB_BUILD))
jasm.src("""
jreq:                       ; FUN_08db0784 (UI task), the category from JKIND
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    mov     r4, r14
    mov     #0, r1
    mov.l   r1, @-r15
    mov.l   r1, @-r15
    mov.l   r1, @-r15
    mov.l   j_kind, r2
    mov.l   @r2, r7
    mov     #18, r1
    mov.l   r1, @r2
    mov     #8, r6
    mov.l   j_mask, r12
    mov.l   j_db, r1
    jsr     @r1
    mov     #13, r5
    sts     fpscr, r11
    mov     r0, r13
    and     r12, r11
    lds     r11, fpscr
    tst     r0, r0
    bf/s    jr_done
    add     #12, r15
    mov.l   j_f1, r1
    jsr     @r1
    nop
    sts     fpscr, r4
    mov.l   j_f2, r5
    mov     r0, r11
    and     r12, r4
    jsr     @r5
    lds     r4, fpscr
    sts     fpscr, r2
    mov.l   j_show, r1
    mov     r0, r7
    mov     r14, r4
    mov     #13, r5
    mov     r11, r6
    and     r12, r2
    jsr     @r1
    lds     r2, fpscr
jr_done:
    mov.l   @(16,r14), r2
    mov     r13, r0
    add     #1, r2
    mov.l   r2, @(16,r14)
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    rts
    mov.l   @r15+, r11

kconv:                      ; FUN_08b9dc36 (database task): TRACK / PLAYLIST / MATCHING pass the type-13 test as SEARCH
    sts.l   pr, @-r15
    mov.l   j_conv, r0
    jsr     @r0
    nop
    mov.l   j_kvar, r1
    mov.l   r0, @r1
    cmp/eq  #4, r0
    bt      kc_ok
    cmp/eq  #5, r0
    bt      kc_ok
    cmp/eq  #26, r0             ; (MATCHING: src/matching.py)
    bf      kc_ret
kc_ok:
    mov     #18, r0
kc_ret:
    lds.l   @r15+, pr
    rts
    nop

lbuild:                     ; FUN_08b7c628 with its 5th argument (the category) from KVAR
    mov.l   j_kvar, r1
    mov.l   @r1, r1
    mov.l   r1, @r15
    mov     r1, r0              ; TRACK / PLAYLIST / MATCHING: the database context's list
    cmp/eq  #18, r0             ; state *ctx = 2 now, before the list and its reply are built, as the MK2's type-13
    bt      lb_go               ; handler FUN_092bb018 does (the 700's sets it after the reply: the first jump after
    mov     #2, r0              ; boot built the title's artwork id without its kind byte -> TRACK INFO forced on);
    mov.l   r0, @r4             ; SEARCH (18) as stock
lb_go:
    mov.l   j_build, r1
    jmp     @r1
    nop
    .align 4
j_kind:
    .long JKIND
j_mask:
    .long 0xffe7ffff
j_db:
    .long JREQ_DB
j_f1:
    .long JREQ_F1
j_f2:
    .long JREQ_F2
j_show:
    .long JREQ_SHOW
j_conv:
    .long DB_CONV
j_kvar:
    .long KVAR
j_build:
    .long DB_BUILD
""")
jcode = jasm.assemble()
assert len(jcode) <= 0xd0, len(jcode)
put_bytes(JCODE, jcode)
put32(JREQ_LIT, jasm.labels['jreq'])
put32(DB_CONV_LIT, jasm.labels['kconv'])
put32(DB_BUILD_LIT, jasm.labels['lbuild'])
# MATCHING in the browse task (src/matching.py: the root mask, category 26's fetch, the PLAYER rows)
MSYMS = matching.build(img, B, alloc, Asm)
mid = [i for i, tl in enumerate(tiles) if tl[5] == 3 and tl[1] == 137]
right = sorted((i for i, tl in enumerate(tiles) if tl[5] == 3 and tl[0] >= 600), key=lambda i: tiles[i][1])
assert len(mid) == 2 and tiles[mid[0]][0] < tiles[mid[1]][0] and len(right) == 4, "the launcher tiles"
for name, i in zip(LAUNCH, mid + right[:2] + right[2:]):
    tiles[i] = tiles[i][:6] + (OPT_L0 + LAUNCH.index(name),)
LMASK = alloc(16)                               # [the needs x 8][shown disabled x 8]
put_bytes(LMASK, bytes(L_MASK[n] for n in LAUNCH) + bytes(8 - len(LAUNCH)) + bytes(L_SHOW[n] for n in LAUNCH) +
          bytes(8 - len(LAUNCH)))
MEDIA_NODE = NODE_AT[('mk2', 0x33)]             # the media name (the MK2's 0x0952ab88(panel, 0x33, name))
assert nodes[MEDIA_NODE][1] == 0
# The media badge (node 0x35: this player's number instead of the record's "1"). As the MK2's
# refresh: SETIMAGE(panel, node, image) = FUN_08db7b58, the 700's twin of the MK2's FUN_09523e26 (the same code, only its
# literal pool placed elsewhere: GETNODE, the image lookup, FUN_08d23c16 / FUN_08d1e556, SetImage FUN_08d20b60; the
# 700's own panels call it 18 times): shows the node and sets its image (+0x44), the screen stack redraws.
# The number is this player's own, from q_player (the stock own-player-number getter FUN_08cf9520's logic, 76 callers,
# among them the LINK packet builder 0x08de6172, which sends it at +0x24): SET = 0x0a8be548,
#   SET+0x04 = UTILITY PLAYER No. (0 AUTO, 1..4: its row reads it through FUN_08cf3f66 (0x08dd12dc) and its commit
#              0x08dd1d0e writes it through FUN_08cf3f5a; options "AUTO" "1".."4");
#   SET+0x9c = on the LINK (FUN_08cf94b4(v) stores v and (v == 1); the LINK-up code 0x08d7bd56 calls it);
#   SET+0xa0 = the number the LINK-up code 0x08d7bc40 assigns (FUN_08cf953c; it copies it into SET+0x04 too when
#              PLAYER No. is not AUTO), record default 1;
#   number = SET+0xa0 on the LINK, else SET+0x04, else (AUTO) SET+0xa0.
# The badge shows player 1..4; any other number gives "1" (as before). The MK2 takes its icon from its media record
# (*(short *)(0x0da77de4 + 0x14)); here the tiles act on this player's own USB only, so its number is the media's.
SETIMAGE = 0x08db7b58
assert img[SETIMAGE - B:SETIMAGE - B + 0xf2] == bytes(b if not 0x26 <= k < 0x28 and not 0x46 <= k < 0x48 and
                                                      not 0x5a <= k < 0x5c and not 0x5e <= k < 0x60 else img[SETIMAGE - B + k]
                                                      for k, b in enumerate(mbytes(MK2_SETIMAGE, 0xf2))) and \
    [u32(a) for a in (0x08db7cdc, 0x08db7ce0, 0x08db7ce4, 0x08db7ce8, 0x08db7cec)] == \
    [GETNODE, LOOKUP_FN, 0x08d23c16, 0x08d1e556, 0x08d20b60], "SETIMAGE FUN_08db7b58 = the MK2's FUN_09523e26"
assert img[0x08cf9520 - B:0x08cf953c - B].hex() == '9dd598e00c605e000188028952622822028b9ce00c605e020b002360' and \
    u32(0x08cf9798) == PLAYER_TABLE, "the own player number getter FUN_08cf9520 (q_player's model)"
S_USB = alloc(8, 2); put_bytes(S_USB, 'USB'.encode('utf-16-le') + b'\0\0')
# without a stick the MK2 writes its media-info name "Not Loaded." into node 0x33 (stock MK2
# no-media shot). The string is the MK2's (and the 700's own main-screen / MATCHING text),
# drawn through the same SetText + MK2 font path as "USB".
S_NONE = alloc(24, 2); put_bytes(S_NONE, 'Not Loaded.'.encode('utf-16-le') + b'\0\0')
# line 2 of the media area, node 0x34: the MK2's refresh sets it to the media's name (its
# media-info struct 0x0da77de4 + 0x24a = 0x0da7802e, through 0x0952ab88(panel, 0x34, name, 1): colour, the UI font,
# SetText, show - the same record colour / flags as node 0x33, whose plain SetText already draws "USB" pixel-identical).
# The 700 keeps the same name in its media table, the one its own USB device panel shows first ("Emulator USB"):
# FUN_08cf490a(device, slot) = 0x0a8be6b4 + device * 0x3fc + slot * 0xa4, +0 the name (UTF-16, at most 0x40 bytes;
# +0x40 the date) - the device preview (FUN_08b99b50) passes it to its item writer FUN_08b91dbe as a UTF-16 string.
# Device 0 = this player's own media: WF_READY (FUN_08cfaa94) maps this player's number to 0 and reads its state
# from the same table 4 bytes before the record (0x0a8be6b0 + ...); the unmount clears the record (FUN_08cf4938).
# q_avail: no stick -> "" (as the MK2's empty line); stick ready -> the name, compared each refresh (a late-filled or
# other stick's name is picked up) and copied into NAMEBUF (at most NAME_MAX chars, so a full field still ends).
MEDIA2_NODE = NODE_AT[('mk2', 0x34)]
assert nodes[MEDIA2_NODE][1] == 0 and nodes[MEDIA2_NODE][0][:8] == nodes[MEDIA_NODE][0][:8] and \
    nodes[MEDIA2_NODE][0][16:] == nodes[MEDIA_NODE][0][16:], "node 0x34 = a text node like 0x33 (only its box differs)"
MEDIA_REC, NAME_MAX = 0x08cf490a, 32
assert img[MEDIA_REC - B:MEDIA_REC - B + 0x2e].hex() == \
    '124f44e226340f8906e223350c89a4e143661c6147d0570118461a02483608462c366c300b00164f00e00b00164f' and \
    u32(0x08cf4a3c) == 0x0a8be6b4 and u32(0x08cfac7c) == 0x0a8be6b0 and u32(0x08b99ea8) == MEDIA_REC, \
    "the media table getter FUN_08cf490a (the device preview's own), 4 bytes after WF_READY's state words"
S_EMPTY = alloc(2, 2); put_bytes(S_EMPTY, b'\0\0')
NAMEBUF = alloc(2 * NAME_MAX + 2, 2); put_bytes(NAMEBUF, bytes(2 * NAME_MAX + 2))
OPTS = alloc(8 * len(QUICK))
put_bytes(OPTS, b''.join(struct.pack('<IBBBB', SETTINGS[n][0], v, SETTINGS[n][1], SETTINGS[n][2], 0) for n, v in QUICK))
NTILE = len(tiles)
TILES = alloc(12 * NTILE + 12)
put_bytes(TILES, b''.join(struct.pack('<5HBB', *tl) for tl in tiles) + struct.pack('<H', 0xffff) + bytes(10))
TVARS = alloc(16 + NTILE)                       # [touch owner, pressed tile, over it, pending tile, last state x NTILE]
put_bytes(TVARS, struct.pack('<iiii', 0, -1, 0, -1) + b'\xff' * NTILE)
WFREQ = alloc(4)                                # {WAVEFORM COLOR option a tap asked for, refreshes it is shown for}
put_bytes(WFREQ, bytes(4))
WF_HOLD = 8                                     # (the settings task applies a stick's setting within a refresh or two)
VARS = alloc(0x1c)                              # [fired, stock REKORDBOX handler, stock BACK handler, prev mode, back held,
put_bytes(VARS, bytes(0x14) + bytes([PH_CENTER, 0, 0, 0]) + bytes(4))  # PLAYHEAD (own byte: without the Tweaks stage),
                                                # texts set, availability {bit 0 stick ready, bit 1 MY SETTINGS
                                                # loadable}, media name shown (0 not yet / 1 none / 2 USB),
                                                # +0x18 the badge shown (0..3 = player 1..4; 0 = the record's "1",
                                                # kept over openings: the node keeps its image),
                                                # +0x19 the rekordbox button's pressed-look pulse (display cycles
                                                # left: set by sc_key, counted by rb_state),
                                                # +0x1a the half of the last PLAYHEAD tap
                                                # (0 left = CENTER, 1 right = LEFT; set by sc_touch before the
                                                # tile is pending, read by the refresh's rf_ph)]
PH_HALF = VARS + 0x1a
# The texts (the MK2's refresh FUN_09537790 / FUN_09537538): the browse buttons' labels are constant UTF-16 strings,
# "TRACK" / "PLAYLIST" / "SEARCH" / "MATCHING" in the MK2's text nodes 81 / 87 / 93 / 99, set with SetText
# (0x09521fa0 on the MK2 = FUN_08db58aa here, byte for byte: GETNODE(panel, node), its vt+0x48(0xffff), vt+0x3c(text)).
# sc_enter sets them on its first refresh after each opening (VARS+0x15, cleared by sc_open).
SETTEXT = 0x08db58aa
assert img[SETTEXT - B:SETTEXT - B + 12].hex() == 'd62fe62f224f6826636d028f', "SetText FUN_08db58aa"
# The font: as the MK2 (FUN_09523506 / FUN_095235e0 before each SetText) and as the 700's display task does each
# cycle (FUN_08db36d4: its literals 0x08db38fc / 0x08db3904 / 0x08db3910): FONTSEL(LANG2FONT(*(LANGSET + 0x1c))),
# the UI language's font (English 1 -> 0xff -> font set 0, as the MK2's 0x108). Without it the labels come out in
# whatever font the last drawing left selected (a thinner, wider one).
LANGSET, LANG2FONT, FONTSEL = 0x0c0e6af4, 0x08db728e, 0x08db7366
assert (u32(0x08db38fc), u32(0x08db3904), u32(0x08db3910)) == (LANGSET, LANG2FONT, FONTSEL), "the display task's font"
TEXT_NODES = [(('mk2', 81), 'TRACK'), (('mk2', 87), 'PLAYLIST'), (('mk2', 93), 'SEARCH'), (('mk2', 99), 'MATCHING')]
assert all(nodes[NODE_AT[s]][1] == 0 for s, _ in TEXT_NODES), "the browse labels are text nodes"
TEXTS = alloc(8 * len(TEXT_NODES) + 8)
tbl = b''
for s, text in TEXT_NODES:
    a = alloc(2 * len(text) + 2)
    put_bytes(a, text.encode('utf-16-le') + b'\0\0')
    tbl += struct.pack('<hHI', NODE_AT[s], 0, a)
put_bytes(TEXTS, tbl + struct.pack('<hHI', -1, 0, 0))
if PH_WS is None:
    PH_WS = VARS + 0x14
SCR = alloc(16 * 6)                             # screen table + the shortcut screen
REC6 = alloc(0x18 * (SC_DMODE + 1))             # record table + display mode 24
# the rekordbox button's look. FUN_08dcf984 (display task, once a cycle; its only caller,
# FUN_08dc7f30, takes it from the literal RB_BUILD_LIT and uses none of its registers after it) builds the nav buttons'
# state words; the rekordbox one (+8, FUN_08dcfef0) = lit (its source, *(0x0c0ccb84)) + 2 x pressed (the raw key bit
# +0x66 & 0x10, live: from the touch / the key going down to its release). rb_state (on that literal) keeps lit and
# shows "pressed" only for RB_PULSE display cycles after a short press's release (sc_key sets VARS+0x19): the pressed
# look comes with the stock function, at the release; a long press never looks pressed. The button is touch region
# RB_REGION of the table 0x080d5d38 (18,76 68x81; its handler 0x08dd075c sets +0x66 bit 0x10 = key slot 0 while the
# finger is on it); a finger still on it (or anywhere: a stock region held) when the screen opens is held on no
# tile by sc_touch until it lifts (stage 4 above).
RB_BUILD_LIT, RB_BUILD, RB_PULSE, RB_REGION = 0x08dc8d88, 0x08dcf984, 3, 5
RB_BUILD_PREV = u32(RB_BUILD_LIT)               # the stock builder, or a mod's wrapper in front of it
assert RB_BUILD_PREV == RB_BUILD or not (0x08d00000 <= RB_BUILD_PREV < IMG_END), f"literal {RB_BUILD_LIT:#x}: {RB_BUILD_PREV:#x}"
assert [B + o for o in range(0, IMG_END - B, 4) if struct.unpack_from('<I', img, o)[0] == RB_BUILD_PREV] == \
    [RB_BUILD_LIT], "the nav button state builder literal is not unique"
assert u16(0x08dc8b76) == 0xda84 and u16(0x08dc8b8a) == 0x4a0b and u16(0x08dc8b92) == 0x4b0b, \
    "FUN_08dc7f30: mov.l RB_BUILD_LIT,r10 ... jsr @r10 (r4 = the state words) ... jsr @r11 (no registers of it used)"
assert u16(0x08dcf9ca) == 0xe066 and u16(0x08dcf9d0) == 0xc810 and u16(0x08dcf9de) == 0x7408 and \
    u16(0x08dcf9e6) == 0xb283, "FUN_08dcf984: the rekordbox word (+8) = FUN_08dcfef0(lit, raw +0x66 & 0x10)"
assert struct.unpack_from('<4iI', img, 0x080d5d38 + 20 * RB_REGION - B) == (18, 76, 68, 81, 0x08dd075c), \
    "touch region 5 = the rekordbox source button"
# (VARS+0x19, the pulse, starts at 0 with the rest of VARS; nothing else uses VARS+0x19..0x1b:
# VARS+0x18 = the badge, byte accesses only; VARS+0x1a = PH_HALF, its byte accesses only (sc_touch, rf_ph); +0x1b is
# unused)
KSRC_QAVAIL_GREY = '''q_avail:                    ; (GREY_MK2=1) r4 = panel: CTXV = the XDJ-1000MK2's SHORTCUT page
    mov.l   r8, @-r15       ; context (q_ctx; its FUN_09515fc8 reads it at page entry, here each refresh) and VARS+0x16 =
    mov.l   r9, @-r15       ; the MK2's enable bits (its updater FUN_0954e394, 0x0954eb98..0x0954ed16): bit 0 WAVEFORM
    mov.l   r10, @-r15      ; COLOR / PLAYHEAD, 1 LOAD, 2 SAVE, 3 TRACK, 4 PLAYLIST, 5 SEARCH, 6 MATCHING; the media name
    sts.l   pr, @-r15       ; "USB" / "SD" / "Not Loaded." when the context comes or goes (and once after each opening)
    mov     r4, r8
    bsr     q_ctx
    nop
    mov.l   g_kctxv, r10        ; r10 = CTXV {+1 valid, +2 player, +3 slot, +4 flag, +5 p0}
    mov     #0, r9              ; r9 = the bits
    mov.b   @(1,r10), r0
    tst     r0, r0
    bt      qa_browse           ; no context: no LOAD / SAVE / WAVEFORM COLOR (the browse jumps: their own rule)
    mov.l   g_kbusy4, r1        ; LOAD / SAVE: not while FUN_08cfa630 (the MK2's FUN_09444d92: state 4)
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bf      qa_wf
    mov.b   @(5,r10), r0        ; LOAD: FUN_08cf4e7e(p0, slot) == 1 (the MK2's FUN_0943f0a4)
    extu.b  r0, r4
    mov.b   @(3,r10), r0
    extu.b  r0, r5
    mov.l   g_kloadable, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bf      qa_save
    mov     #2, r9
qa_save:                        ; SAVE (the MK2's FUN_094432a8 = the 700 MY SETTINGS popup's own SAVE rule): slot >= 2,
    mov.b   @(3,r10), r0        ; FUN_08cf8e60(p0) != 0 and not FUN_08cf51b0(p0, slot) (a write-protected SD)
    extu.b  r0, r0
    mov     #2, r1
    cmp/hs  r1, r0
    bf      qa_wf
    mov.b   @(5,r10), r0
    extu.b  r0, r4
    mov.l   g_ksavedev, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bt      qa_wf
    mov.b   @(5,r10), r0
    extu.b  r0, r4
    mov.b   @(3,r10), r0
    extu.b  r0, r5
    mov.l   g_ksaveprot, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bf      qa_wf
    mov     r9, r0
    or      #4, r0
    mov     r0, r9
qa_wf:                          ; WAVEFORM COLOR / PLAYHEAD: flag 1 and FUN_08cfaa94(player, slot) == 1 (the MK2's
    mov.b   @(4,r10), r0        ; FUN_0944533c), this player's media or a LINK player's (written to that player's
    cmp/eq  #1, r0              ; stick, g_wfpeer / g_phpeer, as the MK2's FUN_094454f8(player, slot, v))
    bf      qa_browse
    mov.b   @(2,r10), r0
    extu.b  r0, r4
    mov.b   @(3,r10), r0
    extu.b  r0, r5
    mov.l   g_kready, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bf      qa_browse
    mov     r9, r0
    or      #1, r0
    mov     r0, r9
qa_browse:                      ; TRACK / PLAYLIST / SEARCH / MATCHING (the MK2's FUN_0951a034): flag 1 (the 700's media
    mov.b   @(4,r10), r0        ; records have no category mask: every category present); TRACK: +0x78 > 0, PLAYLIST:
    cmp/eq  #1, r0              ; +0x80 > 0
    bf      qa_bits
    mov     r9, r0
    or      #96, r0
    mov     r0, r9
    bsr     q_mrec
    nop
    mov     r0, r3
    add     #120, r3            ; r3 = record + 0x78
    mov.l   @r3, r1
    cmp/pl  r1
    bf      qa_pl
    mov     r9, r0
    or      #8, r0
    mov     r0, r9
qa_pl:
    mov.l   @(8,r3), r1         ; + 0x80
    cmp/pl  r1
    bf      qa_bits
    mov     r9, r0
    or      #16, r0
    mov     r0, r9
qa_bits:
    mov.l   g_kvars, r1
    add     #22, r1
    mov     r9, r0
    mov.b   r0, @r1
    mov.b   @(1,r10), r0        ; the media name: 2 = a context, 1 = none
    tst     r0, r0
    movt    r2
    mov     #2, r0
    sub     r2, r0
    add     #1, r1
    mov.b   @r1, r2
    cmp/eq  r2, r0
    bt      qa_same
    mov.b   r0, @r1
    mov     r0, r9              ; r9 = 1 none / 2 a context
    cmp/eq  #2, r0
    bf      qa_none
    mov.b   @(3,r10), r0        ; the slot's name, as the MK2's media-info one: USB 3 / SD 2 / else none
    mov.l   g_kusb, r6
    cmp/eq  #3, r0
    bt      qa_name
    mov.l   g_ksd, r6
    cmp/eq  #2, r0
    bt      qa_name
    mov.l   g_kempty, r6
    bra     qa_name
    nop
qa_none:
    mov.l   g_knone, r6         ; "Not Loaded.", as the MK2 (and the CDJ-3000) without a context
qa_name:
    mov     r8, r4
    mov.l   g_knode, r5
    mov.l   g_ksettext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r9, r0
    cmp/eq  #2, r0
    bt      qa_same             ; a context: its media's name (line 2) below
    mov.l   g_knamebuf, r1      ; none: line 2 empty, and the next name is set anew
    mov     #0, r0
    mov.w   r0, @r1
    mov     r8, r4
    mov.l   g_knode2, r5
    mov.l   g_kempty, r6
    mov.l   g_ksettext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    bra     qa_out
    nop
qa_same:
    mov.l   g_kvars, r1
    add     #23, r1
    mov.b   @r1, r0
    cmp/eq  #2, r0
    bf      qa_out
    bsr     q_name
    nop
qa_out:
    lds.l   @r15+, pr
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

q_ctx:                      ; CTXV = the MK2's SHORTCUT page context (FUN_09515fc8): player / slot = CTXV +2 / +3
    sts.l   pr, @-r15       ; as ctx_pick (UI task) set them at the entry;
    mov.l   g_kctxv, r1     ; p0 = the player, 0 when it is this player's number; flag = the media
    mov.w   @(2,r1), r0     ; record (p0, slot) +0x7e, read each refresh (none when p0 >= 0x45 or slot >= 6); valid =
    extu.b  r0, r2          ; player, slot and flag all non-zero (r0..r6 change). Player / slot are read as the one
    shlr8   r0              ; halfword ctx_pick writes and are not written back here: an UPDATE_LIST re-pick in the
    extu.b  r0, r3              ; UI task may change them between this read and a write-back. r3 = slot
    bsr     q_player            ; r0 = this player's number (r1 changes)
    nop
    mov     r2, r4              ; r4 = p0
    cmp/eq  r2, r0
    bf      qc_p0
    mov     #0, r4
qc_p0:
    mov.l   g_kctxv, r1
    mov     r4, r0
    mov.b   r0, @(5,r1)
    mov     #0, r5              ; r5 = flag
    mov     #69, r0
    cmp/hs  r0, r4
    bt      qc_flag
    mov     #6, r0
    cmp/hs  r0, r3
    bt      qc_flag
    mov     r2, r6              ; (q_mrec changes r1 / r2)
    bsr     q_mrec
    nop
    mov     r6, r2
    mov     r0, r6
    mov     #126, r0
    mov.b   @(r0,r6), r0
    extu.b  r0, r5
qc_flag:
    mov.l   g_kctxv, r1
    mov     r5, r0
    mov.b   r0, @(4,r1)
    mov     #0, r6              ; valid
    tst     r5, r5
    bt      qc_v
    tst     r2, r2
    bt      qc_v
    tst     r3, r3
    bt      qc_v
    mov     #1, r6
qc_v:
    mov     r6, r0
    mov.b   r0, @(1,r1)
    lds.l   @r15+, pr
    rts
    nop

q_mrec:                     ; r0 = the context's media record, FUN_08cf490a's table: + p0 * 0x3fc + slot * 0xa4
    mov.l   g_kctxv, r1     ; (r1, r2 change)
    mov.b   @(5,r1), r0
    extu.b  r0, r2
    mov.b   @(3,r1), r0
    extu.b  r0, r0
    mov     #82, r1
    shll    r1                  ; 0xa4
    mul.l   r1, r0
    sts     macl, r0
    mov     #1, r1
    shll8   r1
    shll2   r1
    add     #-4, r1             ; 0x3fc
    mul.l   r1, r2
    sts     macl, r2
    add     r2, r0
    mov.l   g_kmtab, r1
    rts
    add     r1, r0

q_bplayer:                  ; the badge's number: the context's player (the MK2's media record +0x14), else
    mov.l   g_kctxv, r1     ; this player's
    mov.b   @(1,r1), r0
    tst     r0, r0
    bf      qb_ctx
    bra     q_player
    nop
qb_ctx:
    mov.b   @(2,r1), r0
    rts
    extu.b  r0, r0

et_colour:                  ; r8 = panel, r9 = the TEXTS entry: the label's text colour (+0x28, ARGB8888 on the
    sts.l   pr, @-r15       ; 700) as the MK2 shows it: its grey while the button shows disabled (TVARS last state 2),
    mov     r8, r4          ; else white (r0..r7 change)
    mov.w   @r9, r0
    mov     r0, r5
    mov.l   g_kgetnode, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r0, r3              ; r3 = the label's node object
    mov     r9, r2
    mov.l   g_ktexts, r1
    sub     r1, r2
    shlr2   r2
    shlr    r2                  ; r2 = the label's index
    mov.l   g_ktxttile, r1
    add     r2, r1
    mov.b   @r1, r1
    extu.b  r1, r1              ; its tile
    mov.l   g_ktvars, r2
    add     #16, r2
    add     r1, r2
    mov.b   @r2, r0
    cmp/eq  #2, r0
    mov     #-1, r0             ; white 0xffffffff (the labels' own colour, the 700 table's FUN_08db7f3a(0, 0))
    bf      et_col
    mov.l   g_klabelgrey, r0    ; the MK2's disabled label colour
et_col:
    tst     r3, r3
    bt      et_out
    mov.l   r0, @(40,r3)
et_out:
    lds.l   @r15+, pr
    rts
    nop

rf_label:                   ; r9 = the tile: a browse jump (TRACK / PLAYLIST / SEARCH / MATCHING) -> VARS+0x15 =
    mov.b   @(11,r9), r0    ; 0, the texts (and their colours) are set again on the next refresh (r0, r1 change)
    extu.b  r0, r0
    mov     #OPTTRACK, r1
    sub     r1, r0
    mov     #4, r1
    cmp/hs  r1, r0
    bt      rl_out
    mov.l   g_kvars, r1
    add     #21, r1
    mov     #0, r0
    mov.b   r0, @r1
rl_out:
    rts
    nop

    .align 4                    ; this block's own literals; the shared pool below is out of reach
g_kbusy4:
    .long BUSY4
g_kctxv:
    .long CTXV
g_kempty:
    .long S_EMPTY
g_kgetnode:
    .long GETNODE
g_kloadable:
    .long MS_LOADABLE
g_kmtab:
    .long MEDIA_TAB
g_knamebuf:
    .long NAMEBUF
g_knode:
    .long MEDIA_NODE
g_knode2:
    .long MEDIA2_NODE
g_knone:
    .long S_NONE
g_kready:
    .long WF_READY
g_ksavedev:
    .long SAVE_DEV
g_ksaveprot:
    .long SAVE_PROT
g_ksd:
    .long S_SD
g_ksettext:
    .long SETTEXT
g_ktexts:
    .long TEXTS
g_ktvars:
    .long TVARS
g_ktxttile:
    .long TXTTILE
g_kusb:
    .long S_USB
g_kvars:
    .long VARS
g_klabelgrey:
    .long LABEL_GREY
g_kptab:
    .long PLAYER_TABLE

g_block:                    ; r0 = the context player's DEVSETTING block in the player rows (the MY SETTINGS
    mov.l   h_kctxv, r1     ; engine's ms_block): ROWS + p0 * 0x11c + (slot 2 SD: 0xf0, else 0xd0) (r1, r2 change)
    mov.b   @(5,r1), r0
    extu.b  r0, r2
    mov.l   h_k11c, r0
    mul.l   r0, r2
    sts     macl, r2
    mov.b   @(3,r1), r0
    mov.l   h_kprows, r1
    add     r1, r2
    cmp/eq  #2, r0
    mov     #-48, r0            ; 0xd0
    extu.b  r0, r0
    bf      gb_usb
    add     #32, r0             ; 0xf0
gb_usb:
    rts
    add     r2, r0

g_peerbyte:                 ; r4 = a DEVSETTING data byte -> r0 = that byte of the context player's block as the
    sts.l   pr, @-r15       ; player rows hold it (what the tiles show for a LINK player's stick, as the MY SETTINGS
    mov     r4, r3          ; rows tick it), 1 (BLUE / CENTER, the rows' default) without the block's magic
    bsr     g_block
    nop
    mov.l   @r0, r1
    mov.l   h_kmagic, r2
    cmp/eq  r1, r2
    bf      gpb_def
    add     r3, r0
    mov.b   @r0, r0
    lds.l   @r15+, pr
    rts
    extu.b  r0, r0
gpb_def:
    lds.l   @r15+, pr
    rts
    mov     #1, r0

g_wfbyte:                   ; r0 = the WAVEFORM COLOR code shown: this player's device byte, or (a LINK player's
    mov.l   h_kctxv, r1     ; media) its block's byte 10
    mov.b   @(5,r1), r0
    tst     r0, r0
    bf      gwb_peer
    mov.l   h_kdevset, r1
    rts
    mov.b   @r1, r0
gwb_peer:
    bra     g_peerbyte
    mov     #10, r4

g_phbyte:                   ; r0 = the PLAYHEAD code shown (1 CENTER, 2 LEFT): WS, or a LINK player's byte 13
    mov.l   h_kctxv, r1
    mov.b   @(5,r1), r0
    tst     r0, r0
    bf      gph_peer
    mov.l   h_kphws, r1
    rts
    mov.b   @r1, r0
gph_peer:
    bra     g_peerbyte
    mov     #13, r4

g_usable:                   ; r0 = 1: the context's LINK player can take a write - the MY SETTINGS engine's PEER
    sts.l   pr, @-r15       ; rule: a USB / SD slot, FUN_08cfaa94 == 1, its block's magic, its address word
    mov.l   h_kctxv, r1     ; (TABLE + p * 0x3fc, FUN_08cf44ec) and the settings request idle; else a silent no-op
    mov.b   @(3,r1), r0
    cmp/eq  #3, r0
    bt      gu_slot
    cmp/eq  #2, r0
    bf      gu_no
gu_slot:
    extu.b  r0, r5
    mov.b   @(5,r1), r0
    extu.b  r0, r4
    mov.l   h_kready, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bf      gu_no
    bsr     g_block
    nop
    mov.l   @r0, r1
    mov.l   h_kmagic, r2
    cmp/eq  r1, r2
    bf      gu_no
    mov.l   h_kctxv, r1
    mov.b   @(5,r1), r0
    extu.b  r0, r2
    mov.l   h_k3fc, r0
    mul.l   r0, r2
    sts     macl, r2
    mov.l   h_ktable, r1
    add     r1, r2
    mov.l   @r2, r0
    tst     r0, r0
    bt      gu_no
    mov.l   h_kreq, r1
    mov.l   @(60,r1), r0
    mov     #-1, r2
    extu.b  r2, r2
    cmp/eq  r2, r0
    bf      gu_no
    mov.l   @r1, r0
    tst     r0, r0
    bf      gu_no
    mov     #1, r0
    lds.l   @r15+, pr
    rts
    nop
gu_no:
    mov     #0, r0
    lds.l   @r15+, pr
    rts
    nop

g_wfpeer:                   ; sc_wfset's entry: r4 = 1 / 3 / 4. A LINK player's media: the stock setter
    mov.l   h_kctxv, r1     ; FUN_08cfac26(p, slot, code) when usable (the MK2's FUN_094454f8(player, slot, v), the
    mov.b   @(5,r1), r0     ; MY SETTINGS rows' PEER path: packet 0x48 to that player), no message (the MK2's tile
    tst     r0, r0          ; shows none); this player's: on in sc_wfset
    bf      gw_peer
    mov.l   h_kwfown, r1
    jmp     @r1
    nop
gw_peer:
    sts.l   pr, @-r15
    mov.l   r8, @-r15
    mov     r4, r8
    bsr     g_usable
    nop
    tst     r0, r0
    bt      gw_out
    mov.l   h_kctxv, r1
    mov.b   @(5,r1), r0
    extu.b  r0, r4
    mov.b   @(3,r1), r0
    extu.b  r0, r5
    mov     r8, r6
    mov.l   h_ksetter, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
gw_out:
    mov.l   @r15+, r8
    lds.l   @r15+, pr
    rts
    nop

g_phpeer:                   ; ph_toggle's entry. A LINK player's media: its byte 13 toggled (LEFT 2 <-> CENTER 1)
    mov.l   h_kctxv, r1     ; through ds_write(p, slot, 13, code) when usable (the MY SETTINGS rows' PEER path; the
    mov.b   @(5,r1), r0     ; CDJ-3000 keeps its WAVEFORM CURRENT POSITION with WAVEFORM COLOR); this player's: on in
    tst     r0, r0          ; ph_toggle
    bf      gp_peer
    mov.l   h_kphown, r1
    jmp     @r1
    nop
gp_peer:
    sts.l   pr, @-r15
    mov.l   r8, @-r15
    bsr     g_phbyte
    nop
    cmp/eq  #PHLEFT, r0
    mov     #PHLEFT, r8
    bf      gp_new
    mov     #PHCENTER, r8
gp_new:
    mov.l   h_kdsw, r1          ; (no ds_write in the input - a standalone build: nothing)
    tst     r1, r1
    bt      gp_out
    bsr     g_usable
    nop
    tst     r0, r0
    bt      gp_out
    mov.l   h_kctxv, r1
    mov.b   @(5,r1), r0
    extu.b  r0, r4
    mov.b   @(3,r1), r0
    extu.b  r0, r5
    mov     #13, r6
    mov     r8, r7
    mov.l   h_kdsw, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
gp_out:
    mov.l   @r15+, r8
    lds.l   @r15+, pr
    rts
    nop
    .align 4                    ; the peer routines' literals
h_k11c:
    .long 0x11c
h_k3fc:
    .long 0x3fc
h_kctxv:
    .long CTXV
h_kdevset:
    .long DEVSET_COLOR
h_kdsw:
    .long DS_WRITE
h_kmagic:
    .long PEER_MAGIC
h_kphown:
    .long ph_toggle_own
h_kphws:
    .long PH_WS
h_kprows:
    .long PEER_ROWS
h_kready:
    .long WF_READY
h_kreq:
    .long PEER_REQ
h_ksetter:
    .long WF_SETTER
h_ktable:
    .long PEER_TABLE
h_kwfown:
    .long sc_wfset_own


'''
KCODE = alloc(0xd00 if GREY else 0x900)          # (the last code; 0xd00 with GREY)
# the MK2 page context and enable rules on the 700 (docs/findings.md section 14):
REC0 = 0x0ba3726c                               # FUN_08db0dbe(0): record 0 of the UI source records (+4 player, +5 slot),
MEDIA_TAB = 0x0a8be6b4                          # the MK2's 0x0da74cb0; FUN_08cf490a's table (+0x7e flag, +0x78 / +0x80)
BUSY4, SAVE_DEV, SAVE_PROT = 0x08cfa630, 0x08cf8e60, 0x08cf51b0
if GREY:
    assert u32(0x08db1014) == REC0 and [u16(0x08db0dbe + 2 * i) for i in range(4)] == [0xe208, 0x3422, 0x8d06, 0xe000], \
        "FUN_08db0dbe (the UI source records, the MK2's FUN_0951954e)"
    assert (u32(0x08b8afbc), u32(0x08b8afc8), u32(0x08b8afcc), u32(0x08b8afd0)) == \
        (BUSY4, MS_LOADABLE, SAVE_DEV, SAVE_PROT), "the 700 MY SETTINGS popup's LOAD / SAVE rule (FUN_08b8a9f0)"
    assert img[BUSY4 - B:BUSY4 + 16 - B].hex() == '7cd616e0184074706e0004880b002900' and \
        u32(0x08cfa824) == u32(0x08cf5104), "FUN_08cfa630 = state +0x1674 == 4 (the word FUN_08cf4e7e checks too)"
    CTXV = alloc(8)                              # {+0 BASE, +1 valid, +2 player, +3 slot, +4 flag, +5 p0; +6 / +7 unused}
    put_bytes(CTXV, bytes([1]) + bytes(7))       # (+0 BASE, see CTX_PICK below)
    S_SD = alloc(6, 2); put_bytes(S_SD, 'SD'.encode('utf-16-le') + b'\0\0')
    TXTTILE = alloc(4)                           # the browse labels' tiles, in TEXTS' order (TRACK, PLAYLIST, SEARCH,
    assert [t for _, t in TEXT_NODES] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING']        # MATCHING)
    put_bytes(TXTTILE, bytes(next(i for i, tl in enumerate(tiles) if tl[6] == OPT_L0 + LAUNCH.index(n))
                             for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')))
else:
    CTXV = S_SD = TXTTILE = 0
# WHICH medium the page context names. The
# MK2 does not read "the browsed source": at every entry to page 10 its UI task (FUN_0954a55c case 0x1002) calls
# FUN_09517e80(ctx, the page it leaves): page 1 / 4 / 5 / 7 -> MODE 0, 3 -> 1, any other -> 2, sent to its browse engine as
# the shortcut-target request (0x709 cmd 0xe, FUN_092ba8c4), whose reply (list type 0x1f) becomes record 0 and then the
# context (FUN_09515fc8). MODE 0 = the medium of the track loaded on this deck (FUN_09443d56: track id 0 -> "Not Loaded.",
# FUN_09444414(0) == 1 -> "NO DEVICE", else player = byte 0 (0 -> the own number), slot = FUN_092cc438(byte 1): 1..5 kept,
# else 0); MODE 1 / 2 = the engine's current source (its side word ctx+4: 1 / 2 / 3 -> own USB / SD / DISC slot 3 / 2 / 1;
# 0 LINK / 4 rekordbox -> the root-list row at top + cursor, or own / slot 4 under a 'V' (CONTROL MODE) root list); the
# reply carries a descriptor only for player != 0x21 and slot != 0. The 700 has no shortcut-target request (its DB
# dispatcher FUN_08b90d64 stops at cmd 0xd), and the 700's record 0 (the first browse-list row, cleared by every
# MODE_CHANGE) does not name the medium (from the main screen every media tile would grey with the stick in). Record 0
# is not read for the context at all (sc_open is stock there).
# The UI task picks the context as the MK2's engine would answer, at every entry to mode 10 (ctx_mode, from sc_norm's
# first call of each MODE_CHANGE: UISTATE is still the mode being left there) and at UPDATE_LIST in mode 10 (sc_upd, M1:
# the MK2's case 0x1008 page 10 re-sends the request with its base page 0x0da77b1c). Its 700 inputs:
#   MODE 0  FUN_08cf9660 (the 700's twin of FUN_09443d56: the same lock and state tests, DECK_KEY 0x0a8be60c loaded /
#           the request 0x0ba14a24 with its id zeroed while a load runs / 0x0ba15474) and FUN_08cf9d58(0) (FUN_09444414's
#           twin: the own deck's word +0x108). The 700 has no INFO player (no 0x709 cmd 0xf, no INFO_PLAYER_CHANGE): the
#           MK2's FUN_09441c52 branch never applies.
#   MODE 1/2 the engine only, as the MK2 (no record-0 / SNAP
#           precedence): the DB server's context *0x09815c08 (the ctx every 0x709 command gets): side ctx+4, the LINK /
#           rekordbox root rows ctx+0x64c4 / ctx+0x674c (count, then 0x14-byte rows {+0 player u16, +2 kind, +4 slot}),
#           the side's depth-0 list block ctx+0x10c78 + side * 0x1920 {+4 top, +8 cursor, +0x10 kind}: FUN_092ba8c4's
#           own fields at the 700's offsets (the MK2 0x6654 / 0x69bc / 0x1a828, 0x18-byte rows). Not ported: the MK2's MIDI CONTROL case
#           (the 700 has no such mode: no "MIDI CONTROL" string) and its media-present byte for sides 1..3 (a medium that
#           is not there has media record +0x7e 0: q_ctx finds no context either way; only the MK2's "NO USB" text
#           differs, the media line says "Not Loaded.").
# BASE (CTXV +0) = the MK2's 0x0da77b1c as page 10 sees it: the page left, but for UTILITY (MK2 page 6, which never
# becomes the base) the mode UTILITY returns to (the 700's 0x0ba397f4, its MENU key's store).
CTX_PICK = GREY
if CTX_PICK:
    LDESC, NODEV, DBCTXP, RET700 = 0x08cf9660, 0x08cf9d58, 0x09815c08, 0x0ba397f4
    NORM1_RET = 0x08dcd75e                       # FUN_08dcd52c case 0x1002: the return of its FIRST mode check
    UPD_LIT, UPD_FN = 0x08dce5bc, 0x08daec64      # case 0x1008 (UPDATE_LIST): FUN_08daec64(getmode()) via this literal
    ROWS_LINK, ROWS_RB, BLK0, SIDE_STRIDE, ROW_STRIDE = 0x64c4, 0x674c, 0x10c78, 0x1920, 0x14
    sha16 = lambda d, a, b: hashlib.sha256(bytes(d[a - B:b - B])).hexdigest()[:16]
    assert sha16(img, LDESC, LDESC + 0xe8) == '1e145d65f9a9f269' and \
        [u32(a) for a in (0x08cf979c, 0x08cf97ac, 0x08cf97b0, 0x08cf97b8, 0x08cf97bc, 0x08cf97c0, 0x08cf97c4,
                          0x08cf97c8, 0x08cf97cc)] == \
        [0x0a8bcdfc, 0x08cfc160, 0x0ba14a10, 0x0ba2c2bc, 0x0ba15464, 0x0ba14a24, 0x0a8be60c, 0x0ba15474, 0x08cfc186], \
        "FUN_08cf9660 (the loaded-track descriptor, the MK2's FUN_09443d56) and its pool"
    assert sha16(img, 0x08cfc160, 0x08cfc194) == '3cc5519d8700b012', "FUN_08cfc160 / FUN_08cfc186 (dispatch off / on)"
    assert sha16(img, NODEV, NODEV + 0x66) == 'e482488cc2e02add' and u32(0x08cfa010) == 0x0a8be54c, \
        "FUN_08cf9d58 (the MK2's FUN_09444414 'NO DEVICE'; r4 = 0: the own block's +0x108)"
    assert sha16(mk2, 0x09517e80, 0x09517eb6) == 'af454084a188bd28' and \
        sha16(mk2, 0x092ba8c4, 0x092bab20) == '1a155e82f94ac1c2' and sha16(mk2, 0x092bab4c, 0x092bad8c) == '1d76dc26418ebc9c' and \
        sha16(mk2, 0x092cc438, 0x092cc470) == '29cffe7a2c3d453e' and \
        [m32(a) for a in (0x092bab28, 0x092bab34, 0x092bab38, 0x092bab3c, 0x092bad94, 0x0954ca0c, 0x0954c3f4, 0x0954c3fc)] == \
        [0x09443d56, 0x09444414, 0x09443bb4, 0x092cc438, 0x1a828, 0x09517e80, 0x0951b960, 0x09517e80], \
        "the MK2's rule: FUN_09517e80 (1/4/5/7 -> 0, 3 -> 1, else 2), FUN_092ba8c4, FUN_092cc438, its 0x1002 / 0x1008 calls"
    assert u32(0x08b914e8) == DBCTXP == u32(0x08b91028), "the 0x709 dispatcher's ctx pointer 0x09815c08"
    assert [u16(0x08b96e6a + 2 * i) for i in range(3)] == [0xe265, 0x4218, 0x72c4] and \
        [u16(0x08b96e7c + 2 * i) for i in range(3)] == [0xe267, 0x4218, 0x724c] and \
        [u16(0x08b96e60 + 2 * i) for i in range(3)] == [0x5421, 0x5622, 0x346c] and \
        [m16(0x092c3202 + 2 * i) for i in range(3)] == [0xe266, 0x4218, 0x7254], \
        "the root rows: 700 ctx+0x64c4 / +0x674c (side 0 / 4) at the MK2's 0x6654 / 0x69bc twin, index top + cursor"
    assert [u16(0x08b931e4 + 2 * i) for i in range(4)] == [0xe619, 0x4618, 0x39c7, 0x7620] and \
        (u32(0x08b9344c), u32(0x08b93454), u32(0x08b8afc0)) == (BLK0, BLK0 + 4, BLK0 + 8), \
        "the side list blocks: ctx + 0x10c78 + side * 0x1920 (+4 top, +8 cursor)"
    assert [u16(0x08b80d32 + 2 * i) for i in range(3)] == [0x25e1, 0x8151, 0x15e1] and \
        [u16(0x08b80d78 + 2 * i) for i in range(5)] == [0x26c1, 0x752a, 0x8161, 0x345c, 0x16d1], \
        "the LINK root rows (FUN_08b80b08's 'V' / 'W' rows): +0 player u16, +2 kind, +4 slot, 0x14 bytes"
    assert [u16(NORM1_RET - 10 + 2 * i) for i in range(5)] == [0xd288, 0x27e9, 0x476a, 0x420b, 0x546a] and \
        [u16(0x08dcd76e + 2 * i) for i in range(5)] == [0xd582, 0x22e9, 0x426a, 0x450b, 0x547a] and \
        u16(0x08dcd780) == 0x460b and u32(0x08dcd980) == 0x08db1462 and \
        [u16(0x08db1462 + 2 * i) for i in range(3)] == [0xd237, 0x000b, 0x2242] and u32(0x08db1540) == UISTATE, \
        "case 0x1002: two mode checks through 0x08dcd978 (the first returns to 0x08dcd75e), UISTATE stored after both"
    assert u32(UPD_LIT) == UPD_FN and [u16(0x08dce4b0 + 2 * i) for i in range(6)] == \
        [0xd642, 0x6d03, 0x24e9, 0x446a, 0x460b, 0x6403] and u32(0x08dce5b8) == 0x08db0df4 and \
        [a for a in range(UPD_LIT - 1020, UPD_LIT, 2) if u16(a) >> 12 == 0xd and
         ((a & ~3) + 4 + (u16(a) & 0xff) * 4) == UPD_LIT] == [0x08dce4b0], \
        "case 0x1008 (UPDATE_LIST): FUN_08daec64(getmode()) through 0x08dce5bc, its only load"
    assert (u16(0x08db2954), u16(0x08db2956), u16(0x08db295c), u32(0x08db2b6c)) == (0xd685, 0x26e2, 0xe406, RET700), \
        "the MENU key stores the mode it leaves in 0x0ba397f4 before setmode(6)"
# a disabled button's label: the MK2's FUN_09537538 writes its text node's +0x28 from 0x13bcaeec {0x1600
# disabled, 0 enabled} - values of its own text class; the 700's text node +0x28 is the ARGB8888 colour itself (its own
# writer 0x08dc0aec takes FUN_08db7f3a's table 0x0e734870: 0xffffffff white, 0xff808080 grey, ...; 0 / 0x1600
# would draw the labels invisible), so the MK2's look as its capture shows it: the disabled labels' solid pixels (57, 64, 65)
# (stock MK2, SHORTCUT without a source), the enabled ones white. The word's low byte is RED and bits 16..23
# BLUE on the screen (0xff394041 shows (65, 64, 57)), so (57, 64, 65) = 0xff414039
LABEL_GREY, LABEL_WHITE = 0xff414039, 0xffffffff
# A LINK player's media as the context, as on the MK2: the
# WAVEFORM COLOR / PLAYHEAD tiles write that player's stick through the MY SETTINGS engine's PEER path
# (lib/xdjtools/ms_engine.py): its rule and data, the stock setter for byte 10, ds_write (Tweaks s12) for byte 13
from xdjtools import ms_engine as _ME  # noqa: E402
PEER_ROWS, PEER_MAGIC, PEER_TABLE, PEER_REQ = _ME.ROWS_BASE, _ME.MAGIC, _ME.TABLE, _ME.REQ
assert (u32(0x08cfac80), u32(0x08cf4514)) == (PEER_ROWS, PEER_TABLE), "FUN_08cfaa94's rows / FUN_08cf44ec's table"
DS_WRITE = 0
if GREY and 'SC_DS_WRITE' in os.environ:         # Combined: the s12 syms' ds_write (make.sh); its head checked
    DS_WRITE = int(os.environ['SC_DS_WRITE'], 0)
    assert [u16(DS_WRITE + 2 * i) for i in range(2)] == [0x4f22, 0x2f86], f"SC_DS_WRITE {DS_WRITE:#x}: no ds_write there"
# GREY_MK2_CATS=1 (default, needs GREY_MK2=1): the
# XDJ-1000MK2's per-media browse category mask for the TRACK / PLAYLIST / SEARCH / MATCHING tiles (its FUN_0951a034 reads
# FUN_0943fa68(p0, slot) = media record +0x9c, written by FUN_0943fa3c; docs/findings.md section 14). The 700's media
# record has no such field, so the mask lives in an own table MASKTAB[0x45][6] (u32, zero at boot as the MK2's record),
# in a block CAT appended after this stage's image (the SLOT buffer), with the code that fills it at the MK2's messages:
#   A1 0x138a own-USB mount (FUN_08d7aca4, FUN_08cf4876's pool slot 0x08d7b5f4, its two record calls (0, 3, 2) and
#      (own#, 3, 2)): mask = the message's +0x2c (the DB server's FUN_08c3956c = the MK2's FUN_09366d5c, from export.pdb
#      djdbCategory; the MK2 stores it at 0x094d25de / 0x094d261a)                                       -> cm_own
#   A2 0x1390 own-USB unmount (FUN_08cf4938's pool slot 0x08d7baf8): mask 0 (MK2 0x094d2adc / 0x094d2b10) -> cm_clr
#   A3 0x1392 peer unmount (FUN_08d799fa, FUN_08cf4938's pool slot 0x08d7aa1c): mask 0 (MK2 0x094d1ac4)   -> cm_clr
#   A4 0x138c peer mount (FUN_08d799fa, FUN_08cf4876's pool slot 0x08d7a24c, the call returning to 0x08d7a174 only; the
#      slot's 0x3f2 call returns to 0x08d7a0ee and only passes): mask = the message's +0x30 (MK2 0x094d1302) -> cm_peer
#   A5 the 0x138c reply's producer FUN_08b824e0 (DB_Client, 0x3f3; FUN_08b923bc's pool slot 0x08b8294c, its send):
#      reply +0x30 = the MK2's FUN_092a75a6 mask: 0x2000 for players 1..4, else 0; for a successful reply of a
#      rekordbox medium (record +0x7e == 1) of players 1..4 / 0x11..0x12 / 0x29..0x2c its connect poll (51 x dbcl_Connect
#      FUN_08b72312 with the task delay(100) between) and root-menu walk FUN_092a7344 with the 700's own dbcl twins
#      (FUN_08b9078c / FUN_08b7494c / FUN_08b742b4 / FUN_08b74474 / FUN_08b90946)                          -> cm_link
#   reader: q_avail's qa_browse -> cm_bits (the MK2's FUN_0951a034 rule on the mask and the counts)
# GREY_MK2_CATS=own: A1..A3 only (a LINK source keeps every category); 0 = this stage byte for byte as with GREY_MK2
# alone. Every hook site, its context bytes and the callees' heads are checked on the input image below.
CATS = os.environ.get('GREY_MK2_CATS', '1')
if CATS not in ('0', '1', 'own'):
    raise SystemExit(f"GREY_MK2_CATS={CATS!r}: 1 (default), own or 0")
if not GREY and CATS != '0':
    print(f"shortcut: GREY_MK2_CATS={CATS} ignored (GREY_MK2=0: the stage as before T5-2)")
    CATS = '0'
CAT_HOOKS = []
if CATS != '0':
    STATE_FN, CLEAR_FN, SEND_FN = 0x08cf4876, 0x08cf4938, 0x08b923bc
    CAT_SLOTS = {   # slot: (stock value, the PC-relative loads of it, what)
        0x08d7b5f4: (STATE_FN, [0x08d7b48c, 0x08d7b4b6], 'A1 0x138a own mount (FUN_08d7aca4)'),
        0x08d7baf8: (CLEAR_FN, [0x08d7b95e, 0x08d7b98a], 'A2 0x1390 own unmount (FUN_08d7aca4)'),
        0x08d7aa1c: (CLEAR_FN, [0x08d7a91c], 'A3 0x1392 peer unmount (FUN_08d799fa)'),
        0x08d7a24c: (STATE_FN, [0x08d7a0e2, 0x08d7a168], 'A4 0x3f2 / 0x138c (FUN_08d799fa)'),
        0x08b8294c: (SEND_FN, [0x08b8290e], 'A5 the 0x138c reply send (FUN_08b824e0)')}
    # every load of each slot: a PC-relative mov.l / mova can only sit in the 1 KB before it; the one mov.w that
    # decodes onto 0x08d7aa1c (from 0x08d7a850) is the literal 0x08cf9de4 that 0x08d7a6fe's mov.l reads
    PSEUDO = {0x08d7a850: (0x08cf9de4, 0x08d7a6fe)}
    for slot, (val, loads, what) in CAT_SLOTS.items():
        assert u32(slot) == val, f"{what}: slot {slot:#x} = {u32(slot):#x}, not {val:#x}"
        hits = []
        for pc in range(slot - 1032, slot, 2):
            h = u16(pc)
            if h >> 12 == 0xd and (pc & ~3) + 4 + (h & 0xff) * 4 == slot:
                hits.append(pc)
            elif h >> 8 == 0xc7 and (pc & ~3) + 4 + (h & 0xff) * 4 == slot:
                hits.append(pc)
            elif h >> 12 == 0x9 and pc + 4 + (h & 0xff) * 2 in (slot, slot + 2):
                d, rd = PSEUDO.get(pc, (None, None))
                assert d is not None and u32(pc) == d and u16(rd) >> 12 == 0xd and \
                    (rd & ~3) + 4 + (u16(rd) & 0xff) * 4 == pc, f"{what}: a mov.w at {pc:#x} reads the slot"
                continue
            else:
                continue
        assert hits == loads, f"{what}: the slot's loads {[hex(a) for a in hits]}, not {[hex(a) for a in loads]}"
    # the call sites, the context the stubs read and the callees' heads as checked (stock bytes;
    # A1: mov r5,r14 at 0x08d7acba and no r14 write in 0x08d7b420..0x08d7b4c6; A4: the message at @(44,r15) from
    # 0x08d79a10 and no stack change to 0x08d7a170; A5: ctx at @r15 from 0x08b824fc, +0x2c in the delay slot 0x08b82912;
    # FUN_08b74474's arg-3 branch 0x08b744c4 / kind store 0x08b744ea)
    CAT_RANGES = [(0x08d7acb4, 0x08d7acce), (0x08d7b420, 0x08d7b4d0), (0x08d7b950, 0x08d7b994), (0x08d7a8f8, 0x08d7a92a),
                  (0x08d799fa, 0x08d79a34), (0x08d7a0e0, 0x08d7a0ee), (0x08d7a14a, 0x08d7a176), (0x08b824e0, 0x08b82506),
                  (0x08b828f8, 0x08b82928), (0x08b74474, 0x08b744ec)] + \
        [(f, f + 16) for f in (0x08cf4876, 0x08cf4938, 0x08b9078c, 0x08b72312, 0x08b7494c, 0x08b742b4, 0x08cf490a,
                               0x08cf5578, 0x08cf54fc, 0x08e0335c, 0x08b923bc)] + [(0x08b90946, 0x08b90954)]
    assert hashlib.sha256(b''.join(bytes(img[a - B:b - B]) for a, b in CAT_RANGES)).hexdigest()[:16] == \
        'd8c80e33510bc215', "gap A: a hook site's context or a callee is not the reviewed stock code"
    assert (u16(0x08d7acba), u16(0x08d79a10), u16(0x08b824fc), u16(0x08b82912), u16(0x08b744c4), u16(0x08b744ea)) == \
        (0x6e53, 0x1f5b, 0x2f42, 0x142b, 0x2998, 0x1a72), "gap A: the context instructions"
    # the MK2's kind -> bit table (FUN_092a7344: kind = buf+8, add #-128 / mov #42 / cmp/hi / braf over the jump table
    # 0x092a7478, each case `mov.b @(4..6,r15),r0; or #v,r0` into its little-endian local mask), decoded here from the MK2
    assert [m16(0x092a740c + 2 * i) for i in range(12)] == [0x52f4, 0xe72a, 0x7280, 0x3276, 0x8b01, 0xa0ad, 0x0009,
                                                          0x4200, 0xc716, 0x002d, 0x0023, 0x0009], \
        "MK2 FUN_092a7344's kind switch (0x092a740c..0x092a7422)"
    KIND_BITS = {}
    for k in range(43):
        t = 0x092a7424 + struct.unpack_from('<h', mk2, 0x092a7478 + 2 * k - B)[0]
        i1, i2 = m16(t), m16(t + 2)
        if t == 0x092a7574:
            continue
        assert i1 & 0xff00 == 0x8400 and (i1 >> 4) & 15 == 15 and 4 <= i1 & 15 <= 6 and i2 & 0xff00 == 0xcb00, hex(t)
        KIND_BITS[0x80 + k] = (i2 & 0xff) << 8 * ((i1 & 15) - 4)
    assert KIND_BITS == {0x80: 0x100, 0x81: 0x100000, 0x82: 0x80000, 0x83: 0x40000, 0x84: 0x10000, 0x85: 0x800,
                         0x86: 0x10, 0x87: 2, 0x88: 8, 0x89: 0x40, 0x8a: 0x20, 0x8b: 0x20000, 0x8e: 0x400, 0x90: 0x2000,
                         0x91: 0x4000, 0x92: 4, 0x93: 0x1000, 0x94: 0x200, 0x95: 0x8000, 0x98: 0x80, 0xaa: 1}, KIND_BITS
    # the LINK walk's root-menu sort word = the MK2's FUN_092c35cc (FUN_092a7344's): 0x04ffffff,
    # or 0x04fdffff on the same rule, its loads 0x092c35d6 / 0x092c3608 of the literals 0x092c37b8 / 0x092c37c8, decoded
    # here from the MK2. Bit 26 asks the peer for category 26 (MATCHING): with the stock 0x00ffffff / 0x00fdffff the peer
    # returns no kind 0xaa row and the MATCHING tile greys for every LINK source. The 700's own root-menu callers carry
    # the same pair (matching.build above, matching.MASK_PAIRS), checked too: the walk asks the peer exactly what this
    # player's own BROWSE asks it.
    assert (m16(0x092c35d6), m16(0x092c3608)) == (0xde78, 0xde6f), "MK2 FUN_092c35cc's sort word loads"
    SORT, SORT_ALT = m32(0x092c37b8), m32(0x092c37c8)
    assert (SORT, SORT_ALT) == (0x04ffffff, 0x04fdffff), (hex(SORT), hex(SORT_ALT))
    assert all((u32(a), u32(b)) == (SORT, SORT_ALT) for a, b in matching.MASK_PAIRS), \
        "gap A: the 700's own root-menu sort words are not the MK2's (matching.build not applied?)"
    img += b'\0' * (-len(img) % 32)
    CATBLK = B + len(img)                        # the block: code, KIND_BIT[0x80..0xaa], MASKTAB
    CSRC = '''
cm_set:                     ; mask[r4 = p][r5 = s] = r6 with the MK2's FUN_0943fa3c bounds p <= 0x44, s < 6
    mov     #68, r0         ; (unsigned) (r0, r1 change; shifts, MACL untouched)
    cmp/hi  r0, r4
    bt      cs_out
    mov     #6, r0
    cmp/hs  r0, r5
    bt      cs_out
    mov     r4, r0
    shll2   r0
    shll    r0              ; p * 8
    mov     r0, r1
    add     r0, r0
    add     r1, r0          ; p * 24
    mov     r5, r1
    shll2   r1
    add     r1, r0          ; + s * 4
    mov.l   s_ktab, r1
    mov.l   r6, @(r0,r1)
cs_out:
    rts
    nop

cm_own:                     ; (A1) FUN_08cf4876's slot 0x08d7b5f4, the 0x138a own-USB mount's record calls (0, 3, 2) /
    mov.l   r8, @-r15       ; (own#, 3, 2): the original, then mask[p][s] = the message's +0x2c (r14 = the message
    mov.l   r9, @-r15       ; since 0x08d7acba; the MK2's FUN_0943fa3c(p, 3, +0x2c) at 0x094d25de / 0x094d261a); r0 kept
    sts.l   pr, @-r15
    mov     r4, r8
    mov     r5, r9
    mov.l   o_kstate, r1
    jsr     @r1
    nop
    mov     r0, r7
    mov     r8, r4
    mov     r9, r5
    bsr     cm_set
    mov.l   @(44,r14), r6
    mov     r7, r0
    lds.l   @r15+, pr
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

cm_clr:                     ; (A2 / A3) FUN_08cf4938's slots 0x08d7baf8 (0x1390, (0, 3) / (own#, 3)) and 0x08d7aa1c (0x1392,
    mov.l   r8, @-r15       ; (p, s)): the original, then mask[p][s] = 0 (MK2 0x094d2adc / 0x094d2b10 / 0x094d1ac4)
    mov.l   r9, @-r15
    sts.l   pr, @-r15
    mov     r4, r8
    mov     r5, r9
    mov.l   o_kclear, r1
    jsr     @r1
    nop
    mov     r0, r7
    mov     r8, r4
    mov     r9, r5
    bsr     cm_set
    mov     #0, r6
    mov     r7, r0
    lds.l   @r15+, pr
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8
'''
    if CATS == '1':
        CSRC += '''
cm_peer:                    ; (A4) FUN_08cf4876's slot 0x08d7a24c (FUN_08d799fa): the original; then for its 0x138c call
    mov.l   @(44,r15), r0   ; only (return 0x08d7a174; the 0x3f2 call returns to 0x08d7a0ee and only passes) mask[p][s]
    mov.l   r8, @-r15       ; = the message's +0x30 (the message: FUN_08d799fa's frame word @(44,r15), 0x08d79a10; the
    mov.l   r9, @-r15       ; MK2's FUN_0943fa3c(p, s, +0x30) at 0x094d1302); r0 kept
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    sts.l   pr, @-r15
    mov     r4, r8
    mov     r5, r9
    mov     r0, r10
    sts     pr, r11
    mov.l   p_kstate, r1
    jsr     @r1
    nop
    mov     r0, r7
    mov.l   p_kret, r1
    cmp/eq  r1, r11
    bf      cp_out
    mov     r8, r4
    mov     r9, r5
    bsr     cm_set
    mov.l   @(48,r10), r6
cp_out:
    mov     r7, r0
    lds.l   @r15+, pr
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

cm_link:                    ; (A5) FUN_08b923bc's slot 0x08b8294c: FUN_08b824e0 (DB_Client, 0x3f3 -> the 0x138c reply)
    mov.l   @r15, r0        ; sends its reply r4 (request r5) there. reply +0x30 = the XDJ-1000MK2's mask (FUN_092a75a6):
    mov.l   r8, @-r15       ; 0x2000 for players 1..4, else 0; for a successful reply (+0x2c 0 = its status 1) of a
    mov.l   r9, @-r15       ; rekordbox medium of players 1..4 / 0x11..0x12 / 0x29..0x2c its connect poll (0x092a7aba..
    mov.l   r10, @-r15      ; 0x092a7aea) and root-menu walk FUN_092a7344; then on to FUN_08b923bc with r4 / r5 / r15 /
    mov.l   r11, @-r15      ; pr as they came. ctx = the caller's frame word 0 (FUN_08b824e0's r4, 0x08b824fc)
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    mov.l   r4, @-r15
    mov.l   r5, @-r15
    add     #-48, r15       ; @r15 the left-buffer offset, @(8,r15) the record buffer (0x28 bytes)
    mov     r0, r8          ; r8 = ctx
    mov     r4, r9          ; r9 = the reply
    mov.l   @(36,r4), r11   ; r11 = the player
    mov.l   @(40,r4), r12   ; r12 = the slot
    mov.l   l_kfpm, r14     ; r14 = the FPSCR mask (SZ / PR clear around every call, as the stock callers)
    mov     #0, r10         ; r10 = the mask: 0x2000 for players 1..4 (local_50, 0x092a75ec), else 0
    mov     r11, r0
    add     #-1, r0
    mov     #4, r1
    cmp/hs  r1, r0
    bt      cl_def
    mov     #32, r10
    shll8   r10
cl_def:
    mov.l   @(44,r9), r0    ; a failed reply (+0x2c != 0): no walk (the MK2: status != 1 at 0x092a78f6)
    tst     r0, r0
    bt      cl_go
cl_x:
    bra     cl_out
    nop
cl_go:
    mov     r11, r0         ; the walk's players (FUN_092a7344's test; not 0x21, 0x092a7a9a)
    add     #-1, r0
    mov     #4, r1
    cmp/hs  r1, r0
    bf      cl_pl
    mov     r11, r0
    add     #-17, r0
    mov     #2, r1
    cmp/hs  r1, r0
    bf      cl_pl
    mov     r11, r0
    add     #-41, r0
    mov     #4, r1
    cmp/hs  r1, r0
    bt      cl_x
cl_pl:
    mov     r11, r4         ; a rekordbox medium: media record (player, slot) +0x7e == 1 (FUN_08cf490a; the MK2's entry
    mov     r12, r5         ; +4 = FUN_0943ebdc's record +0x7e at 0x092a792e, tested at 0x092a7aa4)
    mov.l   l_kmrec, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bt      cl_x
    mov     #126, r1
    mov.b   @(r0,r1), r0
    cmp/eq  #1, r0
    bf      cl_x
    mov     r8, r4          ; rmif = FUN_08b9078c(ctx, player, slot, 1) (the MK2's FUN_092bbe64)
    mov     r11, r5
    mov     r12, r6
    mov     #1, r7
    mov.l   l_kcreate, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r0, r13         ; r13 = rmif
    tst     r13, r13
    bf      cl_rmif
    bra     cl_out
    mov     #0, r10         ; none: mask 0 (FUN_092a7344's *mask = 0)
cl_rmif:
    mov.l   @r13, r1        ; its player info not connected (+0x8e0 != 1): the MK2's connect poll
    mov     #9, r0
    shll8   r0
    add     #-32, r0
    mov.l   @(r0,r1), r0
    cmp/eq  #1, r0
    bt      cl_conn
    mov     #0, r8          ; r8 = the rounds
cl_poll:
    mov.l   @r13, r4        ; dbcl_Connect FUN_08b72312(info) (the MK2's FUN_0928fd2c) > 0: connected
    mov.l   l_kconnect, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/pl  r0
    bt      cl_conn
    mov     #100, r4        ; else the task delay(100) (the MK2's FUN_0958becc(100)); after round 51 given up
    mov.l   l_kdelay, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    add     #1, r8
    mov     #50, r1
    cmp/gt  r1, r8
    bf      cl_poll
    bra     cl_free         ; never connected: the default mask (the MK2 skips FUN_092a7344)
    nop
cl_conn:
    mov     #0, r10         ; the walk's mask from 0 (FUN_092a7344's local)
    mov.l   @r13, r1        ; the sort word = the MK2's FUN_092c35cc (and this build's own root-menu callers, FUN_08b7c628
    mov.l   @(8,r1), r4     ; 0x08b7c658..0x08b7c6a4 after matching.py): 0x04fdffff when info+8 is 1..4 and FUN_08cf5578(
    mov.l   l_ksort, r8     ; info+8, rmif[1]) == 1, or 0x29..0x2c and FUN_08cf54fc() == 1; else 0x04ffffff (bit 26 MATCHING)
    mov     r4, r0
    add     #-1, r0
    mov     #4, r1
    cmp/hs  r1, r0
    bt      cl_s29
    mov.l   @(4,r13), r5
    mov.l   l_k5578, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bt      cl_alt
    bra     cl_sort
    nop
cl_s29:
    mov     r4, r0
    add     #-41, r0
    mov     #4, r1
    cmp/hs  r1, r0
    bt      cl_sort
    mov.l   l_k54fc, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bf      cl_sort
cl_alt:
    mov.l   l_ksortalt, r8
cl_sort:
    mov     r13, r4         ; n = dbcl_GetRootMenuItems FUN_08b7494c(rmif, 7, sort) (MK2 FUN_09292668) > 0
    mov     #7, r5
    mov     r8, r6
    mov.l   l_kroot, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/pl  r0
    bf      cl_free
    mov     r0, r7          ; dbcl_GetLeftBuf FUN_08b742b4(rmif, 7, &off = 0, n, 0, n, 0) > 0 (MK2 FUN_09291f0e, its
    mov     #0, r1          ; push order)
    mov.l   r1, @r15
    mov.l   r1, @-r15
    mov.l   r7, @-r15
    mov.l   r1, @-r15
    mov     r13, r4
    mov     #7, r5
    mov     r15, r6
    add     #12, r6
    mov.l   l_kleft, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    add     #12, r15
    cmp/pl  r0
    bf      cl_free
cl_next:
    mov     r13, r4         ; each dbcl_GetNextRecord FUN_08b74474(rmif, buf, -1) > 0 (MK2 FUN_092920e4; -1: the
    mov     r15, r5         ; names stay the record's, the same branch on both players): mask |= KIND_BIT[kind], kind
    add     #8, r5          ; = buf+8, 0x80..0xaa (the MK2's switch; any other kind nothing)
    mov     #-1, r6
    mov.l   l_knext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/pl  r0
    bf      cl_free
    mov.l   @(16,r15), r0
    add     #-128, r0
    mov     #42, r1
    cmp/hi  r1, r0
    bt      cl_next
    shll2   r0
    mov.l   l_kbits, r1
    mov.l   @(r0,r1), r0
    bra     cl_next
    or      r0, r10
cl_free:
    mov     r13, r4         ; the rmif freed (FUN_08b90946, the MK2's FUN_092bc01e)
    mov.l   l_kfree, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
cl_out:
    mov.l   r10, @(48,r9)   ; reply +0x30 = the mask (the MK2's 0x092a7b5c)
    sts     fpscr, r0
    and     r14, r0
    lds     r0, fpscr
    add     #48, r15
    mov.l   @r15+, r5
    mov.l   @r15+, r4
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    mov.l   l_ksend, r1
    jmp     @r1
    mov.l   @r15+, r8
'''
    CSRC += '''
cm_bits:                    ; (the GUI's q_avail, flag 1: p0 < 0x45 / slot < 6 by q_ctx) r0 = TRACK 8 / PLAYLIST 16
    mov.l   b_kctxv, r1     ; / SEARCH 32 / MATCHING 64, the MK2's FUN_0951a034 on m = mask[p0][slot] (its FUN_0943fa68)
    mov.b   @(5,r1), r0     ; and the media record (p0, slot): SEARCH m & 0x4000, MATCHING m & 1, TRACK m & 0x40000
    extu.b  r0, r2          ; and +0x78 > 0, PLAYLIST m & 0x10000 and +0x80 > 0 (r0..r3 change; no MACL)
    mov.b   @(3,r1), r0
    extu.b  r0, r3
    mov     r2, r0
    shll2   r0
    shll    r0
    mov     r0, r1
    add     r0, r0
    add     r1, r0          ; p0 * 24
    mov     r3, r1
    shll2   r1
    add     r1, r0          ; + slot * 4
    mov.l   b_ktab, r1
    mov.l   @(r0,r1), r1    ; r1 = m
''' + ('''    tst     r2, r2          ; (GREY_MK2_CATS=own) a LINK source: every category
    bt      cb_own
    mov     #-1, r1
cb_own:
''' if CATS == 'own' else '') + '''    mov     r2, r0          ; the media record: MEDIA_TAB + p0 * 0x3fc + slot * 0xa4
    shll8   r0
    shll2   r0
    shll2   r2
    sub     r2, r0
    mov     r3, r2
    shll2   r2
    add     r2, r0
    shll2   r2
    shll    r2
    add     r2, r0
    shll2   r2
    add     r2, r0
    mov.l   b_kmtab, r2
    add     r0, r2          ; r2 = the record
    mov     #0, r3          ; r3 = the bits
    mov     r1, r0          ; SEARCH: m & 0x4000
    shlr8   r0
    tst     #64, r0
    bt      cb_m
    mov     #32, r3
cb_m:
    mov     r1, r0          ; MATCHING: m & 1
    tst     #1, r0
    bt      cb_t
    mov     r3, r0
    or      #64, r0
    mov     r0, r3
cb_t:
    swap.w  r1, r1          ; TRACK: m & 0x40000 and +0x78 > 0
    mov     r1, r0
    tst     #4, r0
    bt      cb_p
    mov     #120, r0
    mov.l   @(r0,r2), r0
    cmp/pl  r0
    bf      cb_p
    mov     r3, r0
    or      #8, r0
    mov     r0, r3
cb_p:
    mov     r1, r0          ; PLAYLIST: m & 0x10000 and +0x80 > 0
    tst     #1, r0
    bt      cb_out
    mov     #-128, r0
    extu.b  r0, r0
    mov.l   @(r0,r2), r0
    cmp/pl  r0
    bf      cb_out
    mov     r3, r0
    or      #16, r0
    mov     r0, r3
cb_out:
    rts
    mov     r3, r0

    .align 4
s_ktab:
    .long MASKTAB
b_ktab:
    .long MASKTAB
b_kctxv:
    .long CTXV
b_kmtab:
    .long MEDIA_TAB
o_kstate:
    .long 0x08cf4876
o_kclear:
    .long 0x08cf4938
''' + ('''p_kstate:
    .long 0x08cf4876
p_kret:
    .long 0x08d7a174
l_kfpm:
    .long 0xffe7ffff
l_kmrec:
    .long 0x08cf490a
l_kcreate:
    .long 0x08b9078c
l_kconnect:
    .long 0x08b72312
l_kdelay:
    .long DLY_TSK
l_ksort:
    .long SORT
l_ksortalt:
    .long SORT_ALT
l_k5578:
    .long 0x08cf5578
l_k54fc:
    .long 0x08cf54fc
l_kroot:
    .long 0x08b7494c
l_kleft:
    .long 0x08b742b4
l_knext:
    .long 0x08b74474
l_kfree:
    .long 0x08b90946
l_kbits:
    .long KIND_BIT
l_ksend:
    .long 0x08b923bc
''' if CATS == '1' else '')

    def cat_asm(base, kb, mt):
        a = Asm(base, dict(MASKTAB=mt, KIND_BIT=kb, CTXV=CTXV, MEDIA_TAB=MEDIA_TAB, DLY_TSK=0x08e0335c, SORT=SORT,
                            SORT_ALT=SORT_ALT))
        a.src(CSRC)
        return a.assemble(), a.labels
    code, _ = cat_asm(CATBLK, 0, 0)               # (sizes first: the table and MASKTAB follow the code)
    KIND_BIT = CATBLK + ((len(code) + 3) & ~3)
    MASKTAB = KIND_BIT + 43 * 4
    code, CL = cat_asm(CATBLK, KIND_BIT, MASKTAB)
    assert KIND_BIT >= CATBLK + len(code)
    blk = bytearray(code) + b'\0' * (KIND_BIT - CATBLK - len(code))
    blk += b''.join(struct.pack('<I', KIND_BITS.get(0x80 + k, 0)) for k in range(43))
    blk += bytes(0x45 * 6 * 4)                    # MASKTAB: zero at boot (the MK2's record +0x9c)
    img += blk
    CATEND = B + len(img)
    assert CATEND <= RGB_RAM, hex(CATEND)
    CM_BITS = CL['cm_bits']
    for slot, (val, loads, what) in CAT_SLOTS.items():
        new = {0x08d7b5f4: 'cm_own', 0x08d7baf8: 'cm_clr', 0x08d7aa1c: 'cm_clr', 0x08d7a24c: 'cm_peer',
               0x08b8294c: 'cm_link'}[slot]
        if new in CL:
            put32(slot, CL[new])
            CAT_HOOKS.append([slot, val, CL[new]])
    assert len(CAT_HOOKS) == (5 if CATS == '1' else 3), CAT_HOOKS
    # the reader: qa_browse -> cm_bits (the four mask tests and the counts)
    _old = '''qa_browse:                      ; TRACK / PLAYLIST / SEARCH / MATCHING (the MK2's FUN_0951a034): flag 1 (the 700's media
    mov.b   @(4,r10), r0        ; records have no category mask: every category present); TRACK: +0x78 > 0, PLAYLIST:
    cmp/eq  #1, r0              ; +0x80 > 0
    bf      qa_bits
    mov     r9, r0
    or      #96, r0
    mov     r0, r9
    bsr     q_mrec
    nop
    mov     r0, r3
    add     #120, r3            ; r3 = record + 0x78
    mov.l   @r3, r1
    cmp/pl  r1
    bf      qa_pl
    mov     r9, r0
    or      #8, r0
    mov     r0, r9
qa_pl:
    mov.l   @(8,r3), r1         ; + 0x80
    cmp/pl  r1
    bf      qa_bits
    mov     r9, r0
    or      #16, r0
    mov     r0, r9
qa_bits:
'''
    assert KSRC_QAVAIL_GREY.count(_old) == 1
    KSRC_QAVAIL_GREY = KSRC_QAVAIL_GREY.replace(_old, '''qa_browse:                      ; TRACK / PLAYLIST / SEARCH / MATCHING (the MK2's FUN_0951a034): flag 1, then
    mov.b   @(4,r10), r0        ; cm_bits: the context's category mask (SEARCH 0x4000, MATCHING 1) and, with the counts,
    cmp/eq  #1, r0              ; +0x80 > 0
    bf      qa_bits
    mov.l   g_kcmbits, r1       ; (TRACK 0x40000 and +0x78 > 0, PLAYLIST 0x10000 and the record's
    jsr     @r1
    nop
    or      r0, r9
qa_bits:
''')
    _old = '''g_klabelgrey:
    .long LABEL_GREY
'''
    assert KSRC_QAVAIL_GREY.count(_old) == 1
    KSRC_QAVAIL_GREY = KSRC_QAVAIL_GREY.replace(_old, _old + '''g_kcmbits:
    .long CM_BITS
''')
else:
    CATBLK = CATEND = KIND_BIT = MASKTAB = CM_BITS = 0
    CL = {}
ksrc = """
sc_keyinit:                 ; replaces the UI task's call of the key-table init
    sts.l   pr, @-r15
    mov.l   ki_init, r1
    jsr     @r1
    nop
    mov.l   ki_table, r1
    mov.l   ki_vars, r2
    mov.l   @(RBOFF,r1), r0     ; REKORDBOX: keep the stock handler (not on a second init), put sc_key in
    mov.l   ki_key, r3
    cmp/eq  r3, r0
    bt      ki_back
    mov.l   r0, @(4,r2)
    mov.l   r3, @(RBOFF,r1)
ki_back:
    mov.l   ki_backslot, r1     ; BACK: the same with sc_back
    mov.l   @r1, r0
    mov.l   ki_bk, r3
    cmp/eq  r3, r0
    bt      ki_done
    mov.l   r0, @(8,r2)
    mov.l   r3, @r1
ki_done:
    lds.l   @r15+, pr
    rts
    nop
    .align 4                    ; (its own literals: the shared pool below is out of reach)
ki_init:
    .long KEY_INIT
ki_table:
    .long KEY_TABLE
ki_vars:
    .long VARS
ki_key:
    .long sc_key
ki_backslot:
    .long KEY_TABLE + BACKOFF
ki_bk:
    .long sc_back

sc_key:                     ; REKORDBOX, r4 = the key's entry {pressed, ticks, stage, handler}; r5, r6 = dispatcher args.
                            ; a press is decided by its STAGE: 1 = short (so far), 2.. = long
                            ; (166 ticks); VARS+0 'fired' = this press opened the shortcut screen
    mov.l   p_vars, r1          ; @r1 = fired
    mov.l   @(8,r4), r2         ; r2 = stage
    mov.l   @r4, r0
    cmp/eq  #1, r0
    bf      sk_release
    mov     r2, r0              ; held
    cmp/eq  #1, r0
    bf      sk_long
    mov     #0, r0              ; stage 1 is always a NEW press: a 'fired' whose release never came (another key or a
    rts                         ; UI event cleared the stages while it was held) is cleared here, whatever
    mov.l   r0, @r1             ; ticks the press has when the UI task first sees it
sk_long:
    mov.l   @r1, r0             ; the long-press stage (2, then 3): the shortcut screen, once per press
    tst     r0, r0
    bf      sk_ret0
    mov     #1, r0
    bra     sc_open
    mov.l   r0, @r1
sk_release:
    mov     #2, r0
    cmp/ge  r0, r2
    bt      sk_lrel
    mov     #0, r0              ; a SHORT press, at its release: the stock handler (selects the source; clears every
    mov.l   r0, @r1             ; key's stage) and the button's pressed look for RBPULSE display cycles (rb_state):
    mov.l   p_pulse, r2         ; function and look both at the release, once
    mov     #RBPULSE, r0
    mov.b   r0, @r2
    mov.l   @(4,r1), r1
    jmp     @r1
    nop
sk_lrel:                        ; a LONG press, at its release: swallowed, its stage cleared. Stage 2+ but not opened yet
    mov.l   @r1, r2             ; (the UI task first looked at this press after its release): the screen opens now.
    mov     #0, r0              ; ('fired' is read BEFORE the stage goes: rb_state clears it once the stage is 0, and
    mov.l   r0, @(8,r4)         ; read after, a clear in between would open the screen again, also after BACK)
    tst     r2, r2
    bt      sc_open
    rts
    mov.l   r0, @r1
sk_ret0:
    rts
    mov     #0, r0

sc_open:                    ; UI mode 10 (the shortcut screen), remembering the mode to return to
    mov.l   p_uistate, r1
    mov.l   @r1, r0
    cmp/eq  #SCMODE, r0
    bt      sk_ret0             ; open already
    mov.l   p_vars, r1
    mov.l   r0, @(12,r1)
    mov     #0, r0
    add     #21, r1
    mov.b   r0, @r1             ; VARS+0x15: the texts are set again on the next refresh
    add     #2, r1
    mov.b   r0, @r1             ; VARS+0x17: the media name too
    mov.l   p_namebuf, r1       ; and line 2 (node 0x34): NAMEBUF emptied, so the first
    mov.w   r0, @r1             ; refresh sets it again under the font just selected, as node 0x33 and the 4 labels
    mov.l   p_wfreq, r1         ; no WAVEFORM COLOR request left from an earlier opening
    mov     #0, r0
    mov.l   r0, @r1
    mov.l   p_tvars, r1         ; a fresh touch state; every tile is set again on the next refresh
    mov     #0, r0
    mov.l   r0, @r1
    mov.l   r0, @(8,r1)
    mov     #-1, r0
    mov.l   r0, @(4,r1)
    mov.l   r0, @(12,r1)        ; (the finger that long-pressed the button, if still down: sc_touch holds it on no tile)
    add     #16, r1             ; (r0 = -1: the last states below)
    mov     #NTILE, r2
so_last:
    mov.b   r0, @r1
    dt      r2
    bf/s    so_last
    add     #1, r1
    mov     #SCMODE, r4
sc_setmode:                 ; tail call setmode(r4), returns 0 to the dispatcher
    sts.l   pr, @-r15
    mov.l   r14, @-r15
    mov.l   p_fpmask, r14
    mov.l   p_setmode, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov.l   @r15+, r14
    lds.l   @r15+, pr
    rts
    mov     #0, r0

sc_back:                    ; BACK: in UI mode 10 back to the previous mode, the press swallowed; else stock
    mov.l   p_vars, r1
    mov.l   @(16,r1), r0        ; this press closed the shortcut screen: swallow it up to its release
    tst     r0, r0
    bf      bk_held
    mov.l   p_uistate, r2
    mov.l   @r2, r0
    cmp/eq  #SCMODE, r0
    bf      bk_stock
    mov.l   @r4, r0
    cmp/eq  #1, r0
    bf      bk_stock
    mov     #1, r0
    mov.l   r0, @(16,r1)
    bra     sc_setmode
    mov.l   @(12,r1), r4
bk_held:
    mov.l   @r4, r0
    cmp/eq  #1, r0
    bf      bk_rel
    mov.l   @(4,r4), r0         ; held, or a new press (its first tick): the release of ours never came. The stock key
    cmp/eq  #1, r0              ; handlers clear every key's stage (FUN_08db2096) and a key whose stage is 0 gets no
    bf      sk_ret0             ; handler call at its release; a still-held key is not seen as a new press (only the
    mov     #0, r0              ; stage is cleared, not the pressed flag)
    bra     sc_back
    mov.l   r0, @(16,r1)
bk_rel:
    mov     #0, r0              ; its release: stage cleared, armed again
    mov.l   r0, @(16,r1)
    rts
    mov.l   r0, @(8,r4)
bk_stock:
    mov.l   @(8,r1), r1
    jmp     @r1
    nop

sc_dmode:                   ; FUN_08db1ba0's entry: the display mode of the UI mode
    mov.l   p_uistate, r1
    mov.l   @r1, r0
    cmp/eq  #SCMODE, r0
    bf      dm_orig
    rts
    mov     #SCDMODE, r0
dm_orig:                    ; the 6 instructions the entry patch replaced, then on in the stock function
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    add     #-12, r15
    mov.l   p_dmlit, r12
    mov.l   p_dmresume, r1
    jmp     @r1
    nop

sc_norm:                    ; the mode check of the UI task's MODE_CHANGE: as FUN_08db85d8, but keeps mode 10 too
    mov     r4, r0
    cmp/eq  #SCMODE, r0
    bt      nm_ret
    mov.l   p_norm, r1
    jmp     @r1
    nop
nm_ret:
    rts
    nop

rb_state:                   ; the nav buttons' state words, r4 = the words: FUN_08dcf984 through the literal
    sts.l   pr, @-r15           ; 0x08dc8d88 (display task, every cycle) as before, then the rekordbox button's word
    mov.l   r4, @-r15           ; (+8 = lit + 2 x its raw key bit) without the held key's pressed look: pressed only
    mov.l   p_build, r1         ; while the pulse of a short press runs (sc_key sets it at the release). Lit (its source)
    jsr     @r1                 ; as before
    nop
    mov.l   @r15+, r4
    mov.l   @(8,r4), r0
    and     #1, r0
    mov.l   p_pulse, r1
    mov.b   @r1, r2
    tst     r2, r2
    bt      rs_put
    add     #-1, r2
    mov.b   r2, @r1
    or      #2, r0
rs_put:
    mov.l   r0, @(8,r4)
    mov.l   p_key0, r1          ; the key up with no stage left: no event of its press can come any more (the
    mov.l   @(8,r1), r0         ; state machine reports a release only with a stage), so a 'fired' left by a release
    mov.l   @r1, r2             ; that never came is cleared, also when the UI task first sees the next press at
    or      r2, r0              ; stage 2+ (a release that did come keeps its stage until sc_key has handled it)
    tst     r0, r0
    bf      rs_back
    mov.l   p_vars, r1
    mov.l   r0, @r1
rs_back:
    mov.l   p_kback, r1         ; the same for BACK's 'held' (VARS+0x10, sc_back): BACK up with no stage
    mov.l   @(8,r1), r0         ; left = its release can no longer come; cleared here also when the UI task first sees
    mov.l   @r1, r2             ; the next BACK press after its first tick (sc_back's own rule needs ticks 1)
    or      r2, r0
    tst     r0, r0
    bf      rs_ret
    mov.l   p_vars, r1
    mov.l   r0, @(16,r1)
rs_ret:
    lds.l   @r15+, pr
    rts
    nop

    .align 4                    ; (the routines above take their literals from here: the shared pool is out of reach)
p_build:
    .long RB_BUILD
p_pulse:
    .long VARS + 0x19
p_key0:
    .long KEY_TABLE + KEY0OFF
p_kback:
    .long KEY_TABLE + KSLOTBK
p_dmlit:
    .long DM_LIT
p_dmresume:
    .long DM_RESUME
p_fpmask:
    .long 0xffe7ffff
p_norm:
    .long NORM_FN
p_setmode:
    .long SETMODE
p_tvars:
    .long TVARS
p_uistate:
    .long UISTATE
p_vars:
    .long VARS
p_wfreq:
    .long WFREQ
p_namebuf:
    .long NAMEBUF

sc_enter:                   ; the shortcut screen's enter function = its refresh (display task, every apply of mode 24)
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
en_top:
    mov.l   k_fpmask, r14
    mov.l   k_gi, r4
    bsr     st_node
    nop
    tst     r0, r0
    bf      en_have
    bra     en_done
    nop
en_have:
    mov     r0, r8              ; r8 = the shortcut panel
    mov.l   k_dialog, r4        ; z-order: right below the dialog panel in the screen stack
    bsr     st_node
    nop
    bsr     st_z
    mov     r0, r4
    mov.l   k_vars, r1          ; the texts, once per opening (as the MK2's refresh sets them): SetText(panel,
    add     #21, r1             ; node, UTF-16 string) for each {node, string} of TEXTS (VARS+0x15: done)
    mov.b   @r1, r0
    tst     r0, r0
    bf      en_texted
    mov     #1, r0
    mov.b   r0, @r1
    mov.l   k_langset, r1       ; the UI language's font first, as the MK2 does before each text (FUN_09537538)
    mov.l   @(28,r1), r4        ; and the display task each cycle: FONTSEL(LANG2FONT(language))
    mov.l   k_lang2font, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r0, r4
    mov.l   k_fontsel, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov.l   k_texts, r9
en_text:
    mov.w   @r9, r0
    cmp/eq  #-1, r0
    bt      en_texted
    mov     r8, r4
    mov     r0, r5
    mov.l   @(4,r9), r6
    mov.l   k_settext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    bra     en_text
    add     #8, r9
en_texted:
    mov.l   k_tvars, r11        ; r11 = the touch state
    mov.l   @(12,r11), r0       ; a pending action first: the tiles below then show its result in this same
    cmp/pz  r0                  ; refresh. (The other order sets them from the old value first and runs the action after
    bf      en_states           ; them: pressed -> the old selection again -> the new one, a few redraws)
    bra     rf_action
    nop
en_states:
    bsr     wf_current
    nop
    mov     r0, r12             ; r12 = the WAVEFORM COLOR option in use (1..3)
    mov.l   k_phws, r1
    mov.b   @r1, r0
    cmp/eq  #PHLEFT, r0
    movt    r13                 ; r13 = 1: the PLAYHEAD is LEFT
    bsr     q_avail             ; the launchers' availability + the media name
    mov     r8, r4
    bsr     q_badge             ; the media badge: this player's number
    mov     r8, r4
    mov.l   k_tiles, r9         ; r9 = tile, r10 = its index
    mov     #0, r10
rf_loop:
    mov.w   @r9, r0
    cmp/eq  #-1, r0
    bt      rf_action
    mov     #0, r6              ; r6 = the state: selected ...
    mov.b   @(11,r9), r0
    extu.b  r0, r0
    tst     r0, r0
    bt      rf_press
    cmp/eq  #PHOPT, r0
    bt/s    rf_press            ; PLAYHEAD: selected = LEFT
    mov     r13, r6
    mov     #OPTL0, r1
    cmp/hs  r1, r0
    bt      rf_launch
    mov     #OPTQ0, r1
    cmp/hs  r1, r0
    bt      rf_quick
    cmp/eq  r12, r0
    bra     rf_press
    movt    r6
rf_launch:                  ; a launcher: disabled (state 2) while it can't act (if it shows that), else normal / pressed
    bsr     l_shown
    nop
    bt      rf_dis
    bra     rf_press
    mov     #0, r6
rf_dis:
    bra     rf_set
    mov     #2, r6
rf_quick:                   ; a quick setting: selected = its variable holds the tile's value
    bsr     q_entry
    nop
    bsr     q_read
    nop
    mov     r0, r3
    mov.b   @(4,r1), r0
    extu.b  r0, r0
    cmp/eq  r3, r0
    movt    r6
rf_press:
    mov.l   @(4,r11), r0        ; ... + pressed (the finger on it)
    cmp/eq  r10, r0
    bf      rf_set
    mov.l   @(8,r11), r0
    tst     r0, r0
    bt      rf_set
    mov.b   @(10,r9), r0
    cmp/eq  #3, r0
    bt      rf_p3
    bra     rf_set
    add     #2, r6
rf_p3:
    mov     #1, r6
rf_set:
    mov     r11, r1             ; only when it changed
    add     #16, r1
    add     r10, r1
    mov.b   @r1, r0
    extu.b  r0, r0
    cmp/eq  r6, r0
    bt      rf_next
    mov.b   r6, @r1
    mov     r8, r4
    mov.w   @(8,r9), r0
    mov     r0, r5
    mov.l   k_setgroup, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
rf_next:
    add     #12, r9
    bra     rf_loop
    add     #1, r10
rf_action:                  ; the tile a touch was released on
    mov.l   @(12,r11), r0
    cmp/pz  r0
    bf      en_done
    mov     #-1, r1
    mov.l   r1, @(12,r11)
    mov     #12, r1
    mul.l   r0, r1
    sts     macl, r1
    mov.l   k_tiles, r2
    add     r2, r1
    mov.b   @(11,r1), r0        ; its option
    extu.b  r0, r0
    tst     r0, r0
    bt      en_done
    cmp/eq  #PHOPT, r0
    bt      rf_ph
    mov     #OPTL0, r1
    cmp/hs  r1, r0
    bt      rf_lact
    mov     #OPTQ0, r1
    cmp/hs  r1, r0
    bt      rf_qset
    mov.l   k_wfreq, r2         ; the option asked for, shown until the device byte has it (wf_current)
    mov.b   r0, @r2
    mov     r0, r3
    mov     #WF_HOLD, r0
    mov.b   r0, @(1,r2)
    mov     r3, r0
    mov     r0, r1              ; WAVEFORM COLOR option 1 / 2 / 3 -> value 1 / 3 / 4
    mova    k_wfval, r0
    mov.b   @(r0,r1), r4
    bsr     sc_wfset
    nop
    bra     en_top              ; the tiles, now with the new value
    nop
rf_ph:
PHHALF_GATE
    bsr     ph_toggle
    nop
rf_phx:
    bra     en_top
    nop
rf_lact:
    bsr     l_act
    nop
    bra     en_top              ; (LOAD / SAVE stay on the screen: their pressed look and the loaded values at once)
    nop
rf_qset:
    bsr     q_set
    nop
    bra     en_top
    nop
en_done:
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

sc_touch:                   ; the touch handler (panel task): r4 = touching, r5 = x, r6 = y, r7 = raw key buffer
    mov.l   k_uistate, r0
    mov.l   @r0, r0
    mov.l   k_tvars, r1         ; {owner: 0 none / 1 us / 2 stock, pressed tile, over it, pending tile}
    cmp/eq  #SCMODE, r0
    bt      tc_scr
    tst     r4, r4              ; not the shortcut screen: as before; a lift there ends a touch of ours
    bf      tc_prev             ; too (the screen left with the finger down kept its owner flag until the first report
    bra     tc_clear            ; without a touch back in mode 10, e.g. after PERFORM's return without sc_open)
    nop
tc_scr:
    tst     r4, r4
    bt      tc_release
    mov.l   @r1, r0
    tst     r0, r0
    bf      tc_owned
    mov.l   k_yinfo, r2         ; a new touch: ours above the info bar, the stock handler's below
    cmp/ge  r2, r6
    bf      tc_ours
    mov     #2, r0
    bra     tc_prev
    mov.l   r0, @r1
tc_ours:
    mov     #1, r0
    mov.l   r0, @r1
    mov.l   k_region, r2        ; a finger already down when the screen took the touch (the stock
    mov.l   @r2, r0             ; handler still holds a region for it: the long-pressed button, a slide off it, the
    cmp/eq  #REGIONNONE, r0     ; PERFORM tap that set the screen back): ours on NO tile until it lifts (else the
    bt      tc_new              ; tile under it would act at once)
    bra     tc_btn
    mov     #-1, r0
tc_new:
    sts.l   pr, @-r15
    bsr     tc_hit
    nop
    lds.l   @r15+, pr
    mov.l   k_tvars, r1
    cmp/pz  r0
    bf      tc_btn              ; no tile
    mov     r0, r3              ; r3 = the tile; its option: TILES[tile] + 11
    shll2   r0
    mov     r0, r2
    shll    r0
    add     r0, r2              ; tile * 12
    mov.l   k_tiles, r0
    add     r0, r2
    mov.b   @(11,r2), r0
    extu.b  r0, r0
    tst     r0, r0
    bt      tc_btn3             ; no action
PHHALF_STORE
    mov.l   r3, @(12,r1)        ; every tile acts on the touch, as on the MK2, where a tile is a key press (its KEYCMD
    mov     #OPTL0, r2          ; handlers act on the press; the settings, MY SETTINGS
    cmp/hs  r2, r0              ; LOAD and TRACK all act at touch-down); the next refresh runs it before it sets the tiles
    bt      tc_btn3             ; a launcher (LOAD / SAVE / the browse jumps) shows its pressed look while held, as the MK2's
    mov     #-1, r0             ; a setting (WAVEFORM COLOR, PLAYHEAD, a quick setting) never looks pressed (the MK2's
    mov.l   r0, @(4,r1)         ; groups only switch their selection)
    mov     #0, r0
    bra     tc_dead
    mov.l   r0, @(8,r1)
tc_btn3:
    mov     r3, r0
tc_btn:
    mov.l   r0, @(4,r1)
    mov     #1, r0
    bra     tc_dead
    mov.l   r0, @(8,r1)
tc_owned:
    cmp/eq  #2, r0
    bt      tc_prev
    sts.l   pr, @-r15           ; ours, held: is the finger still on the pressed tile?
    bsr     tc_hit
    nop
    lds.l   @r15+, pr
    mov.l   k_tvars, r1
    mov.l   @(4,r1), r2
    cmp/eq  r2, r0
    movt    r0
    mov.l   r0, @(8,r1)
tc_dead:                    ; no stock region under our touch
    mov.l   k_region, r1
    mov     #0x1d, r0
    rts
    mov.l   r0, @r1
tc_release:                 ; the release: nothing to do (every tile acted on its touch, as the MK2's); the pressed look ends
tc_clear:
    mov     #0, r0
    mov.l   r0, @r1
    mov.l   r0, @(8,r1)
    mov     #-1, r0
    mov.l   r0, @(4,r1)
tc_prev:                    ; the stock handler (or the mod in front of it), same arguments
    mov.l   k_touchprev, r1
    jmp     @r1
    nop

tc_hit:                     ; r0 = the tile under (r5, r6), or -1
    mov.l   k_tiles, r2
    mov     #0, r3
th_loop:
    mov.w   @r2, r0             ; x0 (-1: the end)
    cmp/eq  #-1, r0
    bt      th_none
    cmp/ge  r0, r5
    bf      th_next
    mov.w   @(2,r2), r0
    cmp/ge  r0, r6
    bf      th_next
    mov.w   @(4,r2), r0
    cmp/ge  r0, r5
    bt      th_next
    mov.w   @(6,r2), r0
    cmp/ge  r0, r6
    bt      th_next
    rts
    mov     r3, r0
th_next:
    add     #12, r2
    bra     th_loop
    add     #1, r3
th_none:
    rts
    mov     #-1, r0

wf_current:                 ; r0 = the WAVEFORM COLOR shown: 1 BLUE, 2 RGB, 3 3BAND (the device byte: 1 / 3 / 4); after a
    mov.l   k_wfbyte, r1        ; tap, the option asked for until the byte has it (with a stick the settings task applies
    mov.b   @r1, r0             ; it a refresh or two later; the MK2's tile switches at once) or WF_HOLD refreshes passed
    mov     #1, r2
    cmp/eq  #3, r0
    bf      wfc_a
    mov     #2, r2
wfc_a:
    cmp/eq  #4, r0
    bf      wfc_b
    mov     #3, r2
wfc_b:                      ; r2 = the byte's option
    mov.l   k_wfreq, r1
    mov.b   @(1,r1), r0
    tst     r0, r0
    bt      wfc_byte
    add     #-1, r0
    mov.b   r0, @(1,r1)
    mov.b   @r1, r0             ; the option asked for
    cmp/eq  r2, r0
    bf      wfc_req
    mov     #0, r0              ; the byte has it: done
    mov.b   r0, @(1,r1)
wfc_byte:
    rts
    mov     r2, r0
wfc_req:
    rts
    nop

sc_wfset:                   ; WAVEFORM COLOR = r4 (1 / 3 / 4), the way the MK2's tap does it (FUN_0951ef92 / f0a8)
    mov.l   k_wcset, r2         ; with the Colored Waveforms stage its wc_set does it all and also keeps the colour in
    tst     r2, r2              ; the player's flash record; 0 = not in the input: our own code below
    bt      wf_own
    shlr    r4                  ; value 1 / 3 / 4 -> wc_set's index 0 / 1 / 2
    sts     fpscr, r0
    and     r14, r0
    jmp     @r2                 ; wc_set(index): returns to sc_enter
    lds     r0, fpscr
wf_own:
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    sts.l   pr, @-r15
    mov     r4, r8
    mov.l   k_ptab, r1          ; this player's number, as FUN_08cfaa94 / FUN_08cfac26 derive it
    mov     #-104, r0
    extu.b  r0, r0
    mov.l   @(r0,r1), r0
    cmp/eq  #1, r0
    bt      wf_alt
    mov.l   @r1, r9
    tst     r9, r9
    bf      wf_have
wf_alt:
    mov     #-100, r0
    extu.b  r0, r0
    mov.l   @(r0,r1), r9
wf_have:
    mov     r9, r4              ; the USB device ready?
    mov     #USBSLOT, r5
    mov.l   k_wfready, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bf      wf_nostick
    mov     r9, r4              ; the setter (the settings task applies it, DEVSETTING.DAT on the stick)
    mov     #USBSLOT, r5
    mov     r8, r6
    mov.l   k_wfset, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    bra     wf_out
    nop
wf_nostick:                 ; no stick: the device byte itself (what the renderers read)
    mov.l   k_wfbyte, r1
    mov.b   r8, @r1
wf_out:
    lds.l   @r15+, pr
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

ph_toggle:                  ; PLAYHEAD: CENTER <-> LEFT, through the Tweaks stage's wp_set (or our own byte)
    mov.l   k_phws, r1
    mov.b   @r1, r0
    cmp/eq  #PHLEFT, r0
    mov     #PHLEFT, r4
    bf      pt_set
    mov     #PHCENTER, r4
pt_set:
    mov.l   k_phset, r2
    tst     r2, r2
    bt/s    pt_own
    mov     r4, r0
    sts     fpscr, r0
    and     r14, r0
    jmp     @r2                 ; wp_set(r4): returns to sc_enter
    lds     r0, fpscr
pt_own:
    rts
    mov.b   r0, @r1

st_z:                       ; move r8 up its parent's child list (drawn in order) until just below r4 (or the end)
    mov.l   @(8,r8), r1
    mov     r1, r3
    add     #0x2a, r3
    mov.w   @r3, r3             ; r3 = child count
    mov.l   @(0x24,r1), r2      ; r2 = the child list
z_find:
    tst     r3, r3
    bt      z_done
    mov.l   @r2, r0
    cmp/eq  r8, r0
    bt      z_move
    add     #4, r2
    bra     z_find
    add     #-1, r3
z_move:
    add     #-1, r3             ; r3 = children after it
z_loop:
    tst     r3, r3
    bt      z_put
    mov.l   @(4,r2), r0
    cmp/eq  r4, r0
    bt      z_put
    mov.l   r0, @r2
    add     #4, r2
    bra     z_loop
    add     #-1, r3
z_put:
    mov.l   r8, @r2
z_done:
    rts
    nop

st_node:                    ; r0 = GETNODE(NULL, r4 = gi)
    mov     r4, r5
    mov     #0, r4
    mov.l   k_getnode, r1
    sts     fpscr, r0
    and     r14, r0
    jmp     @r1
    lds     r0, fpscr
    .align 4
k_init:
    .long KEY_INIT
k_table:
    .long KEY_TABLE
k_key:
    .long sc_key
k_back:
    .long sc_back
k_backslot:
    .long KEY_TABLE + BACKOFF
k_vars:
    .long VARS
k_uistate:
    .long UISTATE
k_setmode:
    .long SETMODE
k_getnode:
    .long GETNODE
k_fpmask:
    .long 0xffe7ffff
k_norm:
    .long NORM_FN
k_dmlit:
    .long DM_LIT
k_dmresume:
    .long DM_RESUME
k_tvars:
    .long TVARS
k_tiles:
    .long TILES
k_region:
    .long REGION_VAR
k_touchprev:
    .long TOUCH_PREV
k_setgroup:
    .long SETGROUP
k_wfbyte:
    .long DEVSET_COLOR
k_wfreq:
    .long WFREQ
k_wfset:
    .long WF_SETTER
k_wfready:
    .long WF_READY
k_ptab:
    .long PLAYER_TABLE
k_gi:
    .long PANEL_GI
k_dialog:
    .long DIALOG_GI
k_yinfo:
    .long Y_INFO
k_phws:
    .long PH_WS
k_phset:
    .long PH_SET
k_wcset:
    .long WC_SET
k_texts:
    .long TEXTS
k_settext:
    .long SETTEXT
k_langset:
    .long LANGSET
k_lang2font:
    .long LANG2FONT
k_fontsel:
    .long FONTSEL
k_wfval:
    .byte 0, 1, 3, 4
PHHALF_CODE

q_entry:                    ; r0 = tile option (>= OPTQ0) -> r1 = its OPTS entry {variable, value, size, flags}
    add     #-OPTQ0, r0
    shll2   r0
    shll    r0
    mov.l   q_kopts, r1
    rts
    add     r0, r1

q_read:                     ; r1 = entry -> r0 = the setting's current value (r1 kept; PMS without its valid byte: 0)
    mov.l   @r1, r2
    mov.b   @(5,r1), r0
    cmp/eq  #1, r0
    bt      qr_byte
    rts
    mov.l   @r2, r0
qr_byte:
    mov.b   @(6,r1), r0
    tst     #1, r0
    bt      qr_b
    mov.b   @(1,r2), r0
    cmp/eq  #PMVALID, r0
    bt      qr_b
    rts
    mov     #0, r0
qr_b:
    mov.b   @r2, r0
    rts
    extu.b  r0, r0

q_set:                      ; r0 = tile option: its value into the variable (+ valid byte), then the record packer
    sts.l   pr, @-r15
    bsr     q_entry
    nop
    mov.l   @r1, r2
    mov.b   @(4,r1), r0
    extu.b  r0, r3
    mov.b   @(5,r1), r0
    cmp/eq  #1, r0
    bt      qs_byte
    bra     qs_pack
    mov.l   r3, @r2
qs_byte:
    mov     r3, r0
    mov.b   r0, @r2
    mov.b   @(6,r1), r0
    tst     #1, r0
    bt      qs_pack
    mov     #PMVALID, r0
    mov.b   r0, @(1,r2)
qs_pack:
    lds.l   @r15+, pr
    mov.b   @(6,r1), r0
    tst     #2, r0
    bt      qs_out
    mov.l   q_krecpack, r1       ; the flash record, as the Tweaks stages' own picks (tail call: returns to sc_enter)
    sts     fpscr, r0
    and     r14, r0
    jmp     @r1
    lds     r0, fpscr
qs_out:
    rts
    nop
    .align 4
q_kopts:
    .long OPTS
q_krecpack:
    .long REC_PACK

q_player:                   ; r0 = this player's number, as FUN_08cfaa94 / FUN_08cfac26 derive it (r1 changes)
    mov.l   q_kptab, r1
    mov     #-104, r0
    extu.b  r0, r0
    mov.l   @(r0,r1), r0
    cmp/eq  #1, r0
    bt      qp_alt
    mov.l   @r1, r0
    tst     r0, r0
    bf      qp_out
qp_alt:
    mov     #-100, r0
    extu.b  r0, r0
    mov.l   @(r0,r1), r0
qp_out:
    rts
    nop

q_avail:                    ; r4 = panel: VARS+0x16 = {bit 0 the USB stick ready, bit 1 MY SETTINGS loadable}; the media
    mov.l   r8, @-r15       ; name "USB" / "" when the stick comes or goes (and once after each opening)
    mov.l   r9, @-r15
    sts.l   pr, @-r15
    mov     r4, r8
    bsr     q_player
    nop
    mov     r0, r4
    mov     #USBSLOT, r5
    mov.l   q_kready, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    movt    r9
    mov     #0, r4
    mov     #USBSLOT, r5
    mov.l   q_kloadable, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    movt    r0
    shll    r0
    or      r0, r9
    mov.l   q_kvars, r1
    add     #22, r1
    mov     r9, r0
    mov.b   r0, @r1
    and     #1, r0
    add     #1, r0              ; 1 no stick / 2 stick
    add     #1, r1
    mov.b   @r1, r2
    cmp/eq  r2, r0
    bt      qa_same
    mov.b   r0, @r1
    mov     r0, r9              ; r9 = 1 no stick / 2 stick
    cmp/eq  #2, r0
    mov.l   q_kusb, r6
    bt      qa_name
    mov.l   q_knone, r6         ; "Not Loaded.", as the MK2
qa_name:
    mov     r8, r4
    mov.l   q_knode, r5
    mov.l   q_ksettext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r9, r0
    cmp/eq  #2, r0
    bt      qa_same             ; a stick: its name (line 2) below
    mov.l   q_knamebuf, r1      ; no stick: line 2 empty, and the next stick's name is set anew
    mov     #0, r0
    mov.w   r0, @r1
    mov     r8, r4
    mov.l   q_knode2, r5
    mov.l   q_kempty, r6
    mov.l   q_ksettext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    bra     qa_out
    nop
qa_same:
    mov.l   q_kvars, r1
    add     #23, r1
    mov.b   @r1, r0
    cmp/eq  #2, r0
    bf      qa_out
    bsr     q_name
    nop
qa_out:
    lds.l   @r15+, pr
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

q_name:                     ; r8 = panel: line 2 = the stick's name, node 0x34, as the MK2's
    sts.l   pr, @-r15       ; refresh (0x0952ab88(panel, 0x34, its media-info name)): the name of this player's own
    mov     #0, r4          ; USB media (FUN_08cf490a(0, USB) + 0) compared with NAMEBUF, copied (at most NAME_MAX
    mov     #USBSLOT, r5    ; chars) and set (SetText) only when it differs
    mov.l   q_kmediarec, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bt      qn_out
    mov.l   q_knamebuf, r2
    mov     #NAMEMAX, r3
    mov     #0, r6              ; r6 = 1: it differs
qn_loop:
    mov.w   @r0+, r1
    mov.w   @r2, r7
    cmp/eq  r1, r7
    bt      qn_same
    mov     #1, r6
    mov.w   r1, @r2
qn_same:
    tst     r1, r1
    bt      qn_end
    dt      r3
    bf/s    qn_loop
    add     #2, r2
    mov.w   @r2, r7             ; NAME_MAX chars and no end in the field: end it here
    tst     r7, r7
    bt      qn_end
    mov     #0, r1
    mov.w   r1, @r2
    mov     #1, r6
qn_end:
    tst     r6, r6
    bt      qn_out
    mov     r8, r4
    mov.l   q_knode2, r5
    mov.l   q_knamebuf, r6
    mov.l   q_ksettext, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
qn_out:
    lds.l   @r15+, pr
    rts
    nop

q_badge:                    ; r4 = panel: the media badge, node 0x35, = this player's number, as
    mov.l   r8, @-r15       ; the MK2's refresh sets it (FUN_09523e26(panel, 0x35, icon 0x50 + n - 1)): SETIMAGE with
    sts.l   pr, @-r15       ; player n's badge (n = 1..4; any other number: "1"), only when it changes (VARS+0x18 = the
    mov     r4, r8          ; badge shown, 0 = "1", the node's image from its record)
    bsr     q_player
    nop
    add     #-1, r0         ; r0 = n - 1
    mov     #4, r1
    cmp/hs  r1, r0          ; (unsigned: n = 0 too)
    bf      qb_have
    mov     #0, r0
qb_have:
    mov.l   q_kvars, r1
    add     #24, r1
    mov.b   @r1, r2
    cmp/eq  r2, r0
    bt      qb_out
    mov.b   r0, @r1
    add     r0, r0
    mov     r0, r1
    mova    q_kbadges, r0
    mov.w   @(r0,r1), r6        ; its image id
    mov     r8, r4
    mov.l   q_kbnode, r5
    mov.l   q_ksetimage, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
qb_out:
    lds.l   @r15+, pr
    rts
    mov.l   @r15+, r8

l_disabled:                 ; r0 = launcher option -> T = 1: disabled (r0, r1 change)
    add     #-OPTL0, r0
    mov.l   q_klmask, r1
    mov.b   @(r0,r1), r1
    extu.b  r1, r1
    mov.l   q_kvars, r0
    add     #22, r0
    mov.b   @r0, r0
    and     r1, r0
    cmp/eq  r1, r0
    movt    r0
    rts
    cmp/eq  #0, r0

l_shown:                    ; r0 = launcher option -> T = 1: shown disabled (it can't act and greys then; r0..r2 change)
    mov     r0, r2
    sts.l   pr, @-r15
    bsr     l_disabled
    nop
    bf      ls_out
    mov     r2, r0
    add     #-OPTL0, r0
    mov.l   q_klmask, r1
    add     #8, r1
    mov.b   @(r0,r1), r0
    tst     r0, r0
    movt    r0
    cmp/eq  #0, r0
ls_out:
    lds.l   @r15+, pr
    rts
    nop

l_act:                      ; r0 = launcher option: MY SETTINGS LOAD / SAVE, TRACK / PLAYLIST / SEARCH (nothing while
    mov.l   r8, @-r15           ; disabled)
    sts.l   pr, @-r15
    mov     r0, r8
    bsr     l_disabled
    nop
    bt      la_out
    mov     r8, r0
    cmp/eq  #OPTLOAD, r0
    bt      la_load
    cmp/eq  #OPTSAVE, r0
    bt      la_save
    cmp/eq  #OPTSEARCH, r0
    bt      la_search
    mov     #4, r1              ; TRACK / PLAYLIST / MATCHING: the category for jreq, then as SEARCH
    cmp/eq  #OPTTRACK, r0
    bt      la_kind
    mov     #5, r1
    cmp/eq  #OPTPLAYLIST, r0
    bt      la_kind
    mov     #26, r1
    cmp/eq  #OPTMATCHING, r0
    bf      la_out
la_kind:
    mov.l   q_kjkind, r2
    mov.l   r1, @r2
la_search:
    mov     #2, r4              ; SEARCH: browse (UI mode 2, as the BROWSE key), then GO_SEARCH_CATEGORY (BROWSE held)
    mov.l   q_ksetmode, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    bsr     l_wake              ; the UI task takes it
    nop
    mov     #20, r8             ; once the mode change is taken (one command slot)
la_wait:
    mov.l   q_kbcmd, r1
    mov.l   @r1, r0
    tst     r0, r0
    bt      la_go
    mov     #10, r4
    mov.l   q_kdly, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    dt      r8
    bf      la_wait
la_go:
    mov.l   q_kgosearch, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    bsr     l_wake
    nop
    mov     #30, r8             ; jreq takes the category (puts SEARCH back): wait for it, at most 300 ms, then put
la_taken:                       ; SEARCH back anyway (GO_SEARCH_CATEGORY refused: no later BROWSE hold may jump)
    mov.l   q_kjkind, r1
    mov.l   @r1, r0
    cmp/eq  #18, r0
    bt      la_out
    mov     #10, r4
    mov.l   q_kdly, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    dt      r8
    bf      la_taken
    mov.l   q_kjkind, r1
    mov     #18, r0
    bra     la_out
    mov.l   r0, @r1
la_load:
    mov.l   q_kload, r1
    bra     la_ms
    nop
la_save:
    mov.l   q_ksave, r1
la_ms:
    mov     #0, r4              ; (this player, the USB stick)
    mov     #USBSLOT, r5
la_call:
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
la_out:
    lds.l   @r15+, pr
    rts
    mov.l   @r15+, r8

l_wake:                     ; set_flg(UI flag, 0x80): the UI task wakes and takes the browse command
    mov.l   q_kuiflag, r4
    mov.l   @r4, r4
    mov.l   q_kwake, r5
    mov.l   q_ksetflg, r1
    sts     fpscr, r0
    and     r14, r0
    jmp     @r1
    lds     r0, fpscr
    .align 4
q_kptab:
    .long PLAYER_TABLE
q_kready:
    .long WF_READY
q_kloadable:
    .long MS_LOADABLE
q_kvars:
    .long VARS
q_kusb:
    .long S_USB
q_knone:
    .long S_NONE
q_knode:
    .long MEDIA_NODE
q_knode2:                   ; line 2: the media's name
    .long MEDIA2_NODE
q_kempty:
    .long S_EMPTY
q_knamebuf:
    .long NAMEBUF
q_kmediarec:
    .long MEDIA_REC
q_ksettext:
    .long SETTEXT
q_klmask:
    .long LMASK
q_ksetmode:
    .long SETMODE
q_kgosearch:
    .long GO_SEARCH
q_kload:
    .long MS_LOAD
q_ksave:
    .long MS_SAVE
q_kbcmd:
    .long BCMD
q_kjkind:
    .long JKIND
q_kdly:
    .long DLY_TSK
q_kuiflag:
    .long UI_FLAG
q_kwake:
    .long UI_WAKE
q_ksetflg:
    .long SET_FLG
q_kbnode:
    .long BADGE_NODE
q_ksetimage:
    .long SETIMAGE
q_kbadges:                  ; the badge image of player 1..4
    .word BADGE1, BADGE2, BADGE3, BADGE4
"""
# The side-by-side PLAYHEAD: sc_touch keeps the half tapped (PH_HALF) before the tile is pending (the
# refresh runs in the display task and may take it at once); rf_ph toggles (ph_toggle, unchanged: the same byte, the same
# writes, this player's or a LINK player's) only when that half is not the option shown (with GREY the shown code is
# g_phbyte's: WS, or the LINK player's byte 13) - a tap on the selected segment does nothing, as in a segment group.
# The half is the tile's own: 2x >= x0 + x1 (its TILES record) = x >= PH_MID. The two routines sit after the k_ pool (the
# code before it is at the pool's reach; only a bra / bsr is added there). Without PH_SIDE (SC_PH_PLACE=phase) none of
# it: any tap toggles.
assert not PH_SIDE or (PH_TILE[0][0] + PH_TILE[0][2] + 1) // 2 == PH_MID, "PH-B: the tile's midpoint = PH_MID"
PH_ASM = {
    'PHHALF_STORE\n': '''    cmp/eq  #PHOPT, r0          ; PLAYHEAD: the half tapped, kept before the tile is pending
    bf      tc_noph
    bra     ph_half
    nop
tc_noph:
''',
    'PHHALF_GATE\n': '''    bsr     ph_gate             ; the segment tapped is the one shown: nothing (no write)
    nop
    bt      rf_phx
''',
    'PHHALF_CODE\n': '''
ph_half:                    ; from tc_new: r2 = the PLAYHEAD tile's record, r5 = x -> PH_HALF = 1 for
    mov.w   @r2, r4             ; the right segment (2x >= x0 + x1: x >= PH_MID, LEFT), 0 for the left one (CENTER); back
    mov.w   @(4,r2), r0         ; to tc_noph with r0 = the option again (r2, r4 change)
    add     r0, r4
    mov     r5, r0
    shll    r0
    cmp/ge  r4, r0
    movt    r4
    mov.l   ph_khalf, r2
    mov.b   r4, @r2
    bra     tc_noph
    mov     #PHOPT, r0

ph_gate:                    ; from rf_ph: T = 1 when the half tapped (PH_HALF) is the option shown (r0..r2 change)
    sts.l   pr, @-r15
''' + ('''    bsr     g_phbyte            ; r0 = the code shown (1 CENTER / 2 LEFT: WS, or a LINK player's byte 13)
    nop
''' if GREY else '''    mov.l   ph_kws, r1          ; r0 = the code shown (1 CENTER / 2 LEFT)
    mov.b   @r1, r0
''') + '''    cmp/eq  #PHLEFT, r0
    movt    r2                  ; r2 = 1: LEFT shown
    mov.l   ph_khalf, r1
    mov.b   @r1, r1             ; r1 = 1: the right half (LEFT) tapped
    lds.l   @r15+, pr
    rts
    cmp/eq  r1, r2
    .align 4
ph_khalf:
    .long PH_HALF
ph_kws:
    .long PH_WS
'''}
for k, v in PH_ASM.items():
    assert ksrc.count(k) == 1, k
    ksrc = ksrc.replace(k, v if PH_SIDE else '')
if GREY:                                        # the MK2's page context and enable rules (q_avail below)
    def krep(old, new):
        global ksrc
        assert ksrc.count(old) == 1, old[:60]
        ksrc = ksrc.replace(old, new)
    a0, a1 = ksrc.index('\nq_avail:'), ksrc.index('\nq_name:')
    ksrc = ksrc[:a0 + 1] + KSRC_QAVAIL_GREY + ksrc[a1 + 1:]
    krep('''    mov     #0, r4          ; USB media (FUN_08cf490a(0, USB) + 0) compared with NAMEBUF, copied (at most NAME_MAX
    mov     #USBSLOT, r5    ; chars) and set (SetText) only when it differs
''', '''    mov.l   q_kctxv, r1     ; the context's media: FUN_08cf490a(p0, slot) + 0 compared with NAMEBUF, copied (at
    mov.b   @(5,r1), r0     ; most NAME_MAX chars) and set (SetText) only when it differs
    extu.b  r0, r4
    mov.b   @(3,r1), r0
    extu.b  r0, r5
''')
    krep('''    bsr     q_player
    nop
    add     #-1, r0         ; r0 = n - 1''', '''    bsr     q_bplayer       ; the context's player
    nop
    add     #-1, r0         ; r0 = n - 1''')
    krep('''    mov.b   @(11,r9), r0
    extu.b  r0, r0
    tst     r0, r0
    bt      rf_press
''', '''    mov.b   @(11,r9), r0
    extu.b  r0, r0
    tst     r0, r0
    bt      rf_press
    mov     #OPTQ0, r1          ; WAVEFORM COLOR / PLAYHEAD (options 1..4) while not available (VARS+0x16 bit 0):
    cmp/hs  r1, r0              ; disabled, state 4 (the MK2's look: no selection, never pressed)
    bt      rf_g
    mov     r0, r3
    mov.l   k_vars, r1
    add     #22, r1
    mov.b   @r1, r1
    mov     #1, r2
    tst     r2, r1
    mov     r3, r0
    bf      rf_g
    bra     rf_set
    mov     #4, r6
rf_g:
''')
    krep('''    mov.b   @(11,r1), r0        ; its option
    extu.b  r0, r0
    tst     r0, r0
    bt      en_done
''', '''    mov.b   @(11,r1), r0        ; its option
    extu.b  r0, r0
    tst     r0, r0
    bt      en_done
    mov.l   r0, @-r15           ; the availability as of now (the MK2's handlers re-check the device at the
    bsr     q_avail             ; tap; the bits of the last refresh may be one refresh old), then WAVEFORM COLOR /
    mov     r8, r4              ; PLAYHEAD not available: the tap does nothing (the MK2's dispatcher skips a disabled
    mov.l   @r15+, r0           ; entry); a launcher: l_act's own check on these bits
    mov     #OPTQ0, r2
    cmp/hs  r2, r0
    bt      ra_g
    mov.l   k_vars, r2
    add     #22, r2
    mov.b   @r2, r2
    mov     #1, r1
    tst     r1, r2
    bf      ra_g
    bra     en_top
    nop
ra_g:
''')
    # sc_open does not read record 0 (it is 0 from the main screen); the context is picked at the MODE_CHANGE (ctx_mode / ctx_pick below)
    krep('''q_player:                   ; r0 = this player's number, as FUN_08cfaa94 / FUN_08cfac26 derive it (r1 changes)
    mov.l   q_kptab, r1
''', '''q_player:                   ; r0 = this player's number, as FUN_08cfaa94 / FUN_08cfac26 derive it (r1 changes)
    mov.l   g_kptab, r1         ; (the GREY block's literal, the shared pool is out of reach)
''')
    krep('''wf_current:                 ; r0 = the WAVEFORM COLOR shown: 1 BLUE, 2 RGB, 3 3BAND (the device byte: 1 / 3 / 4); after a
    mov.l   k_wfbyte, r1        ; tap, the option asked for until the byte has it (with a stick the settings task applies
    mov.b   @r1, r0             ; it a refresh or two later; the MK2's tile switches at once) or WF_HOLD refreshes passed
''', '''wf_current:                 ; r0 = the WAVEFORM COLOR shown: 1 BLUE, 2 RGB, 3 3BAND (the device byte: 1 / 3 / 4); after a
    sts.l   pr, @-r15           ; tap, the option asked for until the byte has it (with a stick the settings task applies
    bsr     g_wfbyte            ; it a refresh or two later; the MK2's tile switches at once) or WF_HOLD refreshes passed
    nop                         ; (a LINK player's media: its block's byte 10, g_wfbyte)
    lds.l   @r15+, pr
''')
    krep('''    mov     r0, r12             ; r12 = the WAVEFORM COLOR option in use (1..3)
    mov.l   k_phws, r1
    mov.b   @r1, r0
''', '''    mov     r0, r12             ; r12 = the WAVEFORM COLOR option in use (1..3)
    bsr     g_phbyte            ; WS, or a LINK player's byte 13
    nop
''')
    krep('''sc_wfset:                   ; WAVEFORM COLOR = r4 (1 / 3 / 4), the way the MK2's tap does it (FUN_0951ef92 / f0a8)
''', '''sc_wfset:                   ; a LINK player's media first (g_wfpeer); this player's: on below
    mov.l   k_wfpeer, r1
    jmp     @r1
    nop
sc_wfset_own:               ; WAVEFORM COLOR = r4 (1 / 3 / 4), the way the MK2's tap does it (FUN_0951ef92 / f0a8)
''')
    krep('''ph_toggle:                  ; PLAYHEAD: CENTER <-> LEFT, through the Tweaks stage's wp_set (or our own byte)
''', '''ph_toggle:                  ; a LINK player's media first (g_phpeer); this player's: on below
    mov.l   k_phpeer, r1
    jmp     @r1
    nop
ph_toggle_own:              ; PLAYHEAD: CENTER <-> LEFT, through the Tweaks stage's wp_set (or our own byte)
''')
    krep('''k_wcset:
''', '''k_wfpeer:
    .long g_wfpeer
k_phpeer:
    .long g_phpeer
k_wcset:
''')
    krep('''p_namebuf:
    .long NAMEBUF
''', '''p_namebuf:
    .long NAMEBUF
p_norm1:
    .long NORM1_RET
p_ctxmode:
    .long ctx_mode
''')
    krep('''sc_norm:                    ; the mode check of the UI task's MODE_CHANGE: as FUN_08db85d8, but keeps mode 10 too
    mov     r4, r0
''', '''sc_norm:                    ; the mode check of the UI task's MODE_CHANGE: as FUN_08db85d8, but keeps mode 10 too
    sts     pr, r0              ; its FIRST call (returns to 0x08dcd75e; UISTATE is still the mode being left):
    mov.l   p_norm1, r1         ; ctx_mode (the page context at an entry to mode 10); the second call (0x08dcd778) and any
    cmp/eq  r1, r0              ; other caller: the check alone
    bf      nm_chk
    sts.l   pr, @-r15
    mov.l   r4, @-r15
    mov.l   p_ctxmode, r1
    jsr     @r1
    nop
    mov.l   @r15+, r4
    lds.l   @r15+, pr
nm_chk:
    mov     r4, r0
''')
    krep('''en_text:
    mov.w   @r9, r0
    cmp/eq  #-1, r0
    bt      en_texted
    mov     r8, r4
''', '''en_text:
    mov.w   @r9, r0
    cmp/eq  #-1, r0
    bt      en_texted
    bsr     et_colour           ; the label's colour as the MK2's FUN_09537538 sets it
    nop
    mov.w   @r9, r0
    mov     r8, r4
''')
    krep('''    cmp/eq  r6, r0
    bt      rf_next
    mov.b   r6, @r1
    mov     r8, r4
''', '''    cmp/eq  r6, r0
    bt      rf_next
    mov.b   r6, @r1
    bsr     rf_label            ; a browse jump's state changed: its label is set again (colour) next refresh
    nop
    mov     r8, r4
''')
    krep('''    mov     #0, r4              ; (this player, the USB stick)
    mov     #USBSLOT, r5
''', '''    mov.l   q_kctxv, r4         ; the context's media (p0, slot), as the MK2's tiles (and the 700's MENU popup)
    mov.b   @(3,r4), r0
    extu.b  r0, r5
    mov.b   @(5,r4), r0
    extu.b  r0, r4
''')
    krep('''q_ksetimage:
    .long SETIMAGE
''', '''q_ksetimage:
    .long SETIMAGE
q_kctxv:
    .long CTXV
''')
if CTX_PICK:                                    # the context pick, its own block after the
    img += b'\0' * (-len(img) % 32)             # image (the 16 KB area is full): code + literals, no data
    CTXBLK = B + len(img)
    KSRC_CTX = '''
ctx_mode:                   ; sc_norm's FIRST check of a MODE_CHANGE (UI task, FUN_08dcd52c case
    mov     r4, r0          ; 0x1002): r4 = the new UI mode, UISTATE still the mode it leaves. An entry to mode 10 picks the
    cmp/eq  #SCMODE, r0     ; page context by the mode it leaves, as the MK2's case 0x1002 -> FUN_09517e80(ctx, page left),
    bf      cm_out          ; and sets BASE (the MK2's 0x0da77b1c as page 10 sees it); any other MODE_CHANGE: nothing
    sts.l   pr, @-r15
    mov.l   r8, @-r15
    mov.l   i_uistate, r1
    mov.l   @r1, r8             ; r8 = the mode it leaves
    mov     r8, r0
    cmp/eq  #SCMODE, r0
    bt      cm_done             ; (open already: no entry)
    cmp/eq  #6, r0
    bf      cm_base
    mov.l   i_ret700, r1        ; UTILITY (MK2 page 6 never becomes the base): the mode UTILITY returns to, 0x0ba397f4
    mov.l   @r1, r0
cm_base:
    mov.l   i_ctxv, r1
    mov.b   r0, @r1             ; BASE (CTXV +0)
    bsr     ctx_pick
    mov     r8, r4
cm_done:
    mov.l   @r15+, r8
    lds.l   @r15+, pr
cm_out:
    rts
    nop

sc_upd:                     ; case 0x1008 UPDATE_LIST's FUN_08daec64(getmode()) (UI task, literal 0x08dce5bc):
    mov     r4, r0          ; in mode 10 the MK2's case 0x1008 sends the shortcut-target request again with its base page
    cmp/eq  #SCMODE, r0     ; (FUN_09517e80(ctx, FUN_0951b960())): ctx_pick(BASE); then on to FUN_08daec64, r4 as it came
    bf      su_on
    sts.l   pr, @-r15
    mov.l   r4, @-r15
    mov.l   i_ctxv, r1
    mov.b   @r1, r4
    bsr     ctx_pick
    extu.b  r4, r4
    mov.l   @r15+, r4
    lds.l   @r15+, pr
su_on:
    mov.l   i_updprev, r1
    jmp     @r1
    nop

ctx_pick:                   ; r4 = the page the context is picked for (the mode left, or BASE) -> CTXV +2 / +3 =
    mov.l   r8, @-r15       ; (player, slot) in ONE halfword store: the MK2's shortcut target (FUN_092ba8c4 and its reply's
    mov.l   r9, @-r15       ; descriptor, read back by FUN_09515fc8): mode 1 / 4 / 5 / 7 -> MODE 0, the medium of the track
    mov.l   r14, @-r15      ; loaded on this deck; any other mode -> MODE 1 / 2, the browse source (r0..r7 change)
    sts.l   pr, @-r15
    add     #-8, r15
    mov.l   i_fpmask, r14
    mov     #0, r8              ; r8 = player
    mov     #0, r9              ; r9 = slot
    mov     r4, r0
    cmp/eq  #1, r0
    bt      cp_load
    cmp/eq  #4, r0
    bt      cp_load
    cmp/eq  #5, r0
    bt      cp_load
    cmp/eq  #7, r0
    bf      cp_eng
cp_load:                        ; MODE 0: FUN_08cf9660(&desc), the MK2's FUN_09443d56 (the 700 has no INFO player)
    mov     r15, r4
    mov.l   i_ldesc, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    mov.l   @(4,r15), r0        ; the track id 0: "Not Loaded."
    tst     r0, r0
    bt      cp_put
    mov     #0, r4              ; FUN_08cf9d58(0) == 1: "NO DEVICE" (the MK2's FUN_09444414)
    mov.l   i_nodev, r1
    sts     fpscr, r0
    and     r14, r0
    jsr     @r1
    lds     r0, fpscr
    cmp/eq  #1, r0
    bt      cp_put
    mov.b   @(1,r15), r0        ; slot = FUN_092cc438(byte 1): 1..5, else 0
    extu.b  r0, r9
    mov     r9, r0
    add     #-1, r0
    mov     #5, r1
    cmp/hs  r1, r0
    bf      cp_lp
    mov     #0, r9
cp_lp:
    mov.b   @r15, r0            ; player = byte 0, 0 = this player's number (the MK2's FUN_09443bb4)
    extu.b  r0, r8
    tst     r8, r8
    bf      cp_fin
    bra     cp_own
    nop
cp_eng:                         ; MODE 1 / 2: the DB server's current source, FUN_092ba8c4's fields at the 700's offsets
                                ; (the engine only, as the MK2: record 0 is never read for the context)
    mov.l   i_dbctx, r1
    mov.l   @r1, r2             ; r2 = ctx (*0x09815c08)
    tst     r2, r2
    bt      cp_put
    mov     #3, r0
    tst     r0, r2              ; (a word-aligned context only)
    bf      cp_put
    mov.l   @(4,r2), r3         ; r3 = side
    mov     r3, r0
    cmp/eq  #1, r0
    bt      cp_usb
    cmp/eq  #2, r0
    bt      cp_sd
    cmp/eq  #3, r0
    bt      cp_cd
    tst     r3, r3
    bt      cp_link
    cmp/eq  #4, r0
    bf      cp_put
cp_link:                        ; LINK (0) / rekordbox (4): the root list's row at top + cursor
    mov.w   i_rows0, r1
    tst     r3, r3
    bt      cp_rows
    mov.w   i_rows4, r1
cp_rows:
    add     r2, r1              ; r1 = the rows: {count, 0x14-byte rows}
    mov.l   @r1, r5             ; r5 = count
    cmp/pl  r5
    bf      cp_put
    mov     #32, r0             ; (more than the 32 rows the 700 keeps there: no list)
    cmp/gt  r0, r5
    bt      cp_put
    mov.w   i_side, r0
    mul.l   r3, r0
    sts     macl, r6
    mov.l   i_blk, r0
    add     r0, r6
    add     r2, r6              ; r6 = the side's depth-0 list block {+4 top, +8 cursor, +0x10 kind}
    mov.w   @(16,r6), r0
    cmp/eq  #86, r0             ; a 'V' (CONTROL MODE) list: this player, slot 4
    bf      cp_row
    bra     cp_own
    mov     #4, r9
cp_row:
    mov.l   @(4,r6), r0
    mov.l   @(8,r6), r7
    add     r7, r0              ; top + cursor
    cmp/hs  r5, r0              ; (not a row of the list: none)
    bt      cp_put
    mov     #20, r7
    mul.l   r7, r0
    sts     macl, r0
    add     r0, r1
    mov.w   @(4,r1), r0         ; the row: player u16 (+0), slot (+4)
    extu.w  r0, r8
    bra     cp_fin
    mov.l   @(8,r1), r9
cp_usb:                         ; own USB / SD / DISC: slot 3 / 2 / 1
    bra     cp_own
    mov     #3, r9
cp_sd:
    bra     cp_own
    mov     #2, r9
cp_cd:
    mov     #1, r9
cp_own:
    mov.l   i_qplayer, r1       ; (q_player: r0 = this player's number, r1 changes)
    jsr     @r1
    nop
    mov     r0, r8
cp_fin:                         ; the reply's descriptor rule: player 0x21 (the DJM) or slot 0 -> none
    mov     r8, r0
    cmp/eq  #33, r0
    bt      cp_none
    tst     r9, r9
    bf      cp_put
cp_none:
    mov     #0, r8
    mov     #0, r9
cp_put:
    extu.b  r8, r8
    extu.b  r9, r9
    shll8   r9
    or      r9, r8
    mov.l   i_ctxv, r1
    mov     r8, r0
    mov.w   r0, @(2,r1)
    add     #8, r15
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8
    .align 4                    ; (the context pick's literals)
i_ctxv:
    .long CTXV
i_uistate:
    .long UISTATE
i_ret700:
    .long RET700
i_fpmask:
    .long 0xffe7ffff
i_ldesc:
    .long LDESC
i_nodev:
    .long NODEV
i_dbctx:
    .long DBCTXP
i_blk:
    .long BLK0
i_updprev:
    .long UPD_FN
i_qplayer:
    .long Q_PLAYER
i_rows0:
    .word ROWS_LINK
i_rows4:
    .word ROWS_RB
i_side:
    .word SIDE_STRIDE
    .align 4
'''

    def ctx_asm(qp):
        a = Asm(CTXBLK, dict(CTXV=CTXV, UISTATE=UISTATE, RET700=RET700, LDESC=LDESC, NODEV=NODEV, DBCTXP=DBCTXP,
                             BLK0=BLK0, UPD_FN=UPD_FN, ROWS_LINK=ROWS_LINK, ROWS_RB=ROWS_RB, SIDE_STRIDE=SIDE_STRIDE,
                             Q_PLAYER=qp))
        a.src(KSRC_CTX.replace('#SCMODE', '#%d' % SC_MODE))
        return a.assemble(), a.labels
    ctxcode, CXL = ctx_asm(0)
    img += bytes(len(ctxcode))
    CTXEND = B + len(img)
    assert CTXEND <= RGB_RAM, hex(CTXEND)
else:
    CTXBLK = CTXEND = 0
    CXL = {}
kasm = Asm(KCODE, dict(KEY_INIT=KEY_INIT, KEY_TABLE=KEY_TABLE, VARS=VARS, UISTATE=UISTATE, SETMODE=SETMODE,
                       GETNODE=GETNODE, NORM_FN=NORM_FN, DM_LIT=DM_LIT, DM_RESUME=DMODE_FN + 12, PANEL_GI=PANEL_GI,
                       DIALOG_GI=DIALOG_GI, TVARS=TVARS, TILES=TILES, REGION_VAR=REGION_VAR, TOUCH_PREV=TOUCH_PREV,
                       SETGROUP=SETGROUP, DEVSET_COLOR=DEVSET_COLOR, WF_SETTER=WF_SETTER, WF_READY=WF_READY, WFREQ=WFREQ, WF_HOLD=WF_HOLD,
                       PLAYER_TABLE=PLAYER_TABLE, Y_INFO=Y_INFO, PH_WS=PH_WS, PH_SET=PH_SET, PH_HALF=PH_HALF, WC_SET=WC_SET, TEXTS=TEXTS,
                       SETTEXT=SETTEXT, LANGSET=LANGSET, LANG2FONT=LANG2FONT, FONTSEL=FONTSEL, OPTS=OPTS,
                       REC_PACK=REC_PACK, MS_LOADABLE=MS_LOADABLE, S_USB=S_USB, S_NONE=S_NONE, MEDIA_NODE=MEDIA_NODE,
                       MEDIA2_NODE=MEDIA2_NODE, S_EMPTY=S_EMPTY, NAMEBUF=NAMEBUF, MEDIA_REC=MEDIA_REC,
                       LMASK=LMASK, GO_SEARCH=GO_SEARCH, MS_LOAD=MS_LOAD, MS_SAVE=MS_SAVE, BCMD=BCMD,
                       DLY_TSK=DLY_TSK, UI_FLAG=UI_FLAG, UI_WAKE=UI_WAKE, SET_FLG=SET_FLG, JKIND=JKIND,
                       SETIMAGE=SETIMAGE, BADGE_NODE=BADGE_NODE, RB_BUILD=RB_BUILD_PREV,
                       **(dict(CTXV=CTXV, REC0=REC0, TXTTILE=TXTTILE, LABEL_GREY=LABEL_GREY, MEDIA_TAB=MEDIA_TAB,
                               PEER_ROWS=PEER_ROWS, PEER_MAGIC=PEER_MAGIC, PEER_TABLE=PEER_TABLE, PEER_REQ=PEER_REQ,
                               DS_WRITE=DS_WRITE, BUSY4=BUSY4, SAVE_DEV=SAVE_DEV,
                               SAVE_PROT=SAVE_PROT, S_SD=S_SD, RET700=RET700, LDESC=LDESC, NODEV=NODEV, DBCTXP=DBCTXP,
                               BLK0=BLK0, UPD_FN=UPD_FN, ROWS_LINK=ROWS_LINK, ROWS_RB=ROWS_RB, SIDE_STRIDE=SIDE_STRIDE,
                               NORM1_RET=NORM1_RET, ctx_mode=CXL.get('ctx_mode', 0)) if GREY else {}),
                       **({'CM_BITS': CM_BITS} if CM_BITS else {}),
                       **{f'BADGE{k + 1}': b for k, b in enumerate(BADGES)}))
kasm.src(ksrc.replace('RBOFF', str(16 * SLOT_RB + 12)).replace('BACKOFF', str(16 * SLOT_BACK + 12))  # (operands are
         .replace('KEY0OFF', str(16 * SLOT_RB)).replace('KSLOTBK', str(16 * SLOT_BACK))
         .replace('#SCMODE', '#%d' % SC_MODE).replace('#SCDMODE', '#%d' % SC_DMODE)
         .replace('#RBPULSE', '#%d' % RB_PULSE).replace('#REGIONNONE', '#%d' % REGION_NONE)
         .replace('#NTILE', '#%d' % NTILE).replace('#USBSLOT', '#%d' % USB_SLOT)                # lower-cased)
         .replace('#NAMEMAX', '#%d' % NAME_MAX)
         .replace('#PHOPT', '#%d' % PH_OPT).replace('#PHLEFT', '#%d' % PH_LEFT).replace('#PHCENTER', '#%d' % PH_CENTER)
         .replace('#-OPTQ0', '#%d' % -OPT_Q0).replace('#OPTQ0', '#%d' % OPT_Q0).replace('#PMVALID', '#%d' % (PM_VALID - 256))
         .replace('#-OPTL0', '#%d' % -OPT_L0).replace('#OPTL0', '#%d' % OPT_L0)
         .replace('#OPTLOAD', '#%d' % (OPT_L0 + LAUNCH.index('LOAD'))).replace('#OPTSAVE', '#%d' % (OPT_L0 + LAUNCH.index('SAVE')))
         .replace('#OPTSEARCH', '#%d' % (OPT_L0 + LAUNCH.index('SEARCH')))
         .replace('#OPTTRACK', '#%d' % (OPT_L0 + LAUNCH.index('TRACK')))
         .replace('#OPTPLAYLIST', '#%d' % (OPT_L0 + LAUNCH.index('PLAYLIST')))
         .replace('#OPTMATCHING', '#%d' % (OPT_L0 + LAUNCH.index('MATCHING'))))
kcode = kasm.assemble()
if CTX_PICK:
    ctx2, CXL2 = ctx_asm(kasm.labels['q_player'])
    assert len(ctx2) == len(ctxcode) and CXL2 == CXL, "the context block moved between its two passes"
    put_bytes(CTXBLK, ctx2)
assert len(kcode) <= (0xd00 if GREY else 0x900), len(kcode)
put_bytes(KCODE, kcode)
L = kasm.labels
# the screen table + the shortcut screen (enter = sc_enter, no exit), the record table + display mode 24
put_bytes(SCR, b''.join(struct.pack('<4I', *s) for s in screens) + struct.pack('<4I', SC_SCREEN, PANEL_GI,
                                                                                 L['sc_enter'], 0))
put_bytes(REC6, records + struct.pack('<6I', SC_SCREEN, 0xffffffff, 0xffffffff, 2, 0xffffffff, 0xffffffff))
put32(MGR_INIT_SCREENS, SCR)
put32(MGR_INIT_RECORDS, REC6)
put16(APPLY_COUNT, 0xee06)                      # mov #6,r14
# FUN_08db1ba0's entry -> sc_dmode: mov.l @(+8),r1; jmp @r1; nop; nop; .long sc_dmode (replaces 6 instructions)
put_bytes(DMODE_FN, bytes.fromhex('01d12b4109000900') + struct.pack('<I', L['sc_dmode']))
put32(KEY_INIT_LIT, L['sc_keyinit'])
put32(NORM_LIT, L['sc_norm'])
if CTX_PICK:                                    # UPDATE_LIST in mode 10: the context again
    put32(UPD_LIT, CXL['sc_upd'])
put32(TOUCH_LIT, L['sc_touch'])
put32(RB_BUILD_LIT, L['rb_state'])              # the rekordbox button's look

# ---- the rekordbox source button gets a "- SHORTCUT" secondary label, as BROWSE "- SEARCH" marks its
# long press: its 4 stock images (rb_art.py) are redrawn in place, same size, same directory records
RB_STOCK = '47d681d7144ce70c'                   # sha256 prefix of the 4 images' stock pixels
rb_px = {}
for i in rb_art.IDS:
    r = IMGDIR_700 + 44 * i
    w, h = u16(r + 4), u16(r + 6)
    rb_px[i] = (IMGDIR_700 + u32(r + 32), w * h * 2)
assert hashlib.sha256(b''.join(bytes(src[a - B:a - B + n]) for a, n in rb_px.values())).hexdigest()[:16] == RB_STOCK, \
    "the rekordbox button images are not the stock ones"
for i, px in rb_art.compose(src).items():
    a, n = rb_px[i]
    put_bytes(a, struct.pack(f'<{n // 2}H', *px))

open(sys.argv[2], 'wb').write(img)
syms = dict(AREA=AREA, AREA_END=AREA_END, cur=cur, REC=REC, DESC=DESC, TBL=TBL, DEP=DEP, NREC=NREC + 1,
            TOTAL_OLD=TOTAL, TOTAL=NEW_TOTAL, NNODE=NNODE, BAND3_G=BAND3_G, BAND3_DX=BAND3_X - x_blue,
            PH_G=PH_G, **(dict(ST_G=ST_G, ST_X=ST_X) if PM_ST else dict(PM_STACKED=0)), PH_WS=PH_WS, PH_SET=PH_SET, WC_SET=WC_SET, PH_X=PH_X, PH_Y=PH_Y, PH_LABEL_Y=PH_LABEL_Y, PH_LABEL=PH_LABEL,
            PH_PLACE=PH_PLACE, PH_SECTION=PH_SECTION, PH_TILE=list(PH_TILE[0]),
            PH_SIDE=PH_SIDE, PH_MID=PH_MID, PH_HALF=PH_HALF, PH_DROP={str(k): v for k, v in PH_DROP.items()}, PH_W=PH_W,
            RB_IDS=list(rb_art.IDS), TEXTS=TEXTS, SETTEXT=SETTEXT, LANGSET=LANGSET, LANG2FONT=LANG2FONT,
            FONTSEL=FONTSEL,
            text_nodes=[[NODE_AT[s], t] for s, t in TEXT_NODES],
            shift={str(j): n for u, n in shift.items() for j in members[u]}, NONBLACK_FILL=NONBLACK_FILL,
            node_src=[list(n[3]) for n in nodes], FIRST_NEW_GI=FIRST, PANEL_GI=PANEL_GI, SHIFT=SHIFT,
            FRAME=[list(r) for r in FRAME], FRAME_NODE=FRAME_NODE, FRAME_IMG=FRAME_IMG,
            NODES=NODES, NTAB=NTAB, NDEP=NDEP, CLASS=CLASS, VT=VT, EXTDIR=EXTDIR, IMG0=IMG0, CMAX=CMAX,
            sc_lookup=LK, PREV_LOOKUP=prev, lookup_chained=chained, img_end=B + len(img),
            SLOT=SLOT, SLOT_SZ=SLOT_SZ, LAST=LAST, CTAB=CTAB, RAW_BYTES=RAW_BYTES, LZ_BYTES=LZ_BYTES,
            sc_ours=asm_lk_ours, MEDIA_X=MEDIA_X,
            BADGE_NODE=BADGE_NODE, BADGES=BADGES, BADGE_SRC=list(BADGE_SRC), SETIMAGE=SETIMAGE,
            WF_DROP={str(k): v for k, v in WF_DROP.items()}, BR_DROP={str(k): v for k, v in BR_DROP.items()},
            BR_GROUPS=BR_GROUPS,
            remap=[[k[0], k[1], v] for k, v in remap.items()], VARS=VARS, WFREQ=WFREQ, WF_HOLD=WF_HOLD, KCODE=KCODE, SCR=SCR, REC6=REC6,
            SC_MODE=SC_MODE, SC_DMODE=SC_DMODE, SC_SCREEN=SC_SCREEN, UISTATE=UISTATE, TILES=TILES, TVARS=TVARS,
            tiles=[list(t) for t in tiles], TOUCH_PREV=TOUCH_PREV, OPTS=OPTS, OPT_Q0=OPT_Q0, QUICK=QUICK,
            SETTINGS={k: list(v) for k, v in SETTINGS.items()}, TW={k: v for k, v in TW.items()}, OWNSET=OWNSET,
            PM_VALID=PM_VALID, REC_PACK=REC_PACK, OPT_L0=OPT_L0, LAUNCH=LAUNCH, L_MASK=L_MASK, LMASK=LMASK, L_SHOW=L_SHOW,
            MS_LOAD=MS_LOAD, MS_SAVE=MS_SAVE, MS_LOADABLE=MS_LOADABLE, GO_SEARCH=GO_SEARCH, SETMODE=SETMODE,
            MEDIA_NODE=MEDIA_NODE, S_USB=S_USB, S_NONE=S_NONE, WF_READY=WF_READY,
            MEDIA2_NODE=MEDIA2_NODE, S_EMPTY=S_EMPTY, NAMEBUF=NAMEBUF, MEDIA_REC=MEDIA_REC, NAME_MAX=NAME_MAX,
            USB_SLOT=USB_SLOT, BCMD=BCMD, DLY_TSK=DLY_TSK,
            UI_FLAG=UI_FLAG, UI_WAKE=UI_WAKE, SET_FLG=SET_FLG, JKIND=JKIND, KVAR=KVAR, JREQ_LIT=JREQ_LIT, JREQ=JREQ,
            JREQ_DB=JREQ_DB, JREQ_F1=JREQ_F1, JREQ_F2=JREQ_F2, JREQ_SHOW=JREQ_SHOW, DB_CONV_LIT=DB_CONV_LIT,
            DB_CONV=DB_CONV, DB_BUILD_LIT=DB_BUILD_LIT, DB_BUILD=DB_BUILD,
            **{k: jasm.labels[k] for k in ('jreq', 'kconv', 'lbuild')}, **MSYMS,
            GREY=GREY, **(dict(PH_DIS=PH_DIS, DS_WRITE=DS_WRITE, PEER_ROWS=PEER_ROWS, PEER_MAGIC=PEER_MAGIC,
                               PEER_TABLE=PEER_TABLE, PEER_REQ=PEER_REQ, LABEL_GREY=LABEL_GREY, LABEL_WHITE=LABEL_WHITE, TXTTILE=TXTTILE, CTXV=CTXV, REC0=REC0, MEDIA_TAB=MEDIA_TAB, BUSY4=BUSY4, SAVE_DEV=SAVE_DEV, SAVE_PROT=SAVE_PROT,
                               S_SD=S_SD, **{k: L[k] for k in ('q_ctx', 'q_mrec', 'q_bplayer', 'sc_wfset_own', 'ph_toggle_own',
                                                                'g_wfpeer', 'g_phpeer', 'g_usable')}) if GREY else {}),
            CTX_PICK=CTX_PICK, **(dict(LDESC=LDESC, NODEV=NODEV, DBCTXP=DBCTXP, RET700=RET700, NORM1_RET=NORM1_RET,
                                       UPD_LIT=UPD_LIT, UPD_FN=UPD_FN, ROWS_LINK=ROWS_LINK, ROWS_RB=ROWS_RB, BLK0=BLK0,
                                       SIDE_STRIDE=SIDE_STRIDE, ROW_STRIDE=ROW_STRIDE,
                                       CTXBLK=CTXBLK, CTXEND=CTXEND,
                                       **{k: CXL[k] for k in ('ctx_pick', 'ctx_mode', 'sc_upd')}) if CTX_PICK else {}),
            CATS=CATS, **(dict(CATBLK=CATBLK, CATEND=CATEND, KIND_BIT=KIND_BIT, MASKTAB=MASKTAB, CM_BITS=CM_BITS,
                               CAT_HOOKS=CAT_HOOKS, **{k: CL[k] for k in CL if k.startswith('cm_')}) if CATS != '0' else {}),
            RB_BUILD_LIT=RB_BUILD_LIT, RB_BUILD_PREV=RB_BUILD_PREV, RB_PULSE=RB_PULSE, RB_PULSE_VAR=VARS + 0x19, RB_REGION=RB_REGION,
            **{k: L[k] for k in ('sc_keyinit', 'sc_key', 'sc_back', 'sc_open', 'rb_state', 'sc_dmode', 'sc_norm', 'sc_enter', 'sc_touch', 'tc_hit', 'sc_wfset', 'wf_current', 'ph_toggle', 'q_entry', 'q_read', 'q_set', 'q_avail', 'l_disabled', 'l_act', 'q_player', 'q_badge')})
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=0)
print(f"shortcut: XDJ-1000MK2 shortcut panel (+ 3BAND, + PLAYHEAD) in the screen stack, {NNODE} nodes + {len(imgs)} "
      f"images {IMG0:#x}..{CMAX - 1:#x} ({RAW_BYTES} B as {LZ_BYTES} B compressed + a {SLOT_SZ} B buffer); objects {TOTAL:#x} -> {NEW_TOTAL:#x}, panel gi {PANEL_GI:#x} (0x255..0x258 -> "
      f"{0x255 + SHIFT:#x}..{0x258 + SHIFT:#x}); screen {SC_SCREEN} / display mode {SC_DMODE} / UI mode {SC_MODE}: "
      f"long press REKORDBOX opens it, BACK closes it; quick settings -> "
      f"{', '.join(f'{k} {v:#x}' for k, v in TW.items() if v) or 'own words (no Tweaks stages)'}; PLAYHEAD -> "
      f"{f'the Tweaks stage (wp_set {PH_SET:#x}, WS {PH_WS:#x})' if PH_SET else 'its own byte (no Tweaks stage)'}"
      f" at {('the MEDIA panel, right of SAVE' if PH_PLACE == 'media' else 'PHASE METER')} {PH_TILE[0]}"
      f"{' (= SC_TW_*)' if TW_GIVEN else ''}; WAVEFORM COLOR -> "
      f"{f'wc_set {WC_SET:#x} (+ flash copy)' if WC_SET else 'its own code (no flash copy)'}; image lookup {chained or 'stock'}; image end {B + len(img):#x}")
print("sha256", hashlib.sha256(img).hexdigest())
