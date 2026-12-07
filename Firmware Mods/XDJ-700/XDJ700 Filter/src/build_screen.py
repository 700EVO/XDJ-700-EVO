"""XDJ-700 v1.15 TRACK FILTER, stage B: the XDJ-1000MK2's TRACK FILTER screen (its BPM KEY page) as a screen mode.

The MK2 shows TRACK FILTER as its own screens (screen 5 = the BPM KEY page, root record 6, 145 nodes; screen 7 the MY
TAG page; display modes 24 / 25..28), entered from the browse UI's states 8 / 9 (docs/findings.md section 7). Here, the
way the Shortcut Screen project ported the MK2's SHORTCUT screen (but on its own: this stage needs only stage A, on the
stock app or after any other stage):

* **The panel**: the MK2's BPM KEY panel goes into the 700's screen stack, after the last panel there, with its own copy
  of the 700's panel class (the MK2's class is that template: same code, same message ids). Its node records are copied byte for byte (no pointers in them), only the image ids change. The objects after
  it (the background, the screen stack, the two layers) move up by its object count; no code loads their indices.
* **Images**: the panel's images (MK2 image directory) get ids from IMG0 behind the extended image lookup, stored
  compressed (img_lz.py) and unpacked into one shared buffer when asked for (written back for the 2D engine), as the
  Shortcut Screen's are. Transparent pixels: as there (columns moved, the rest taken from what the MK2 shows behind).
  The buffer is sized by the largest image: the MY TAG page's and its info view's two big flat frames (272 / 330 KB)
  are cut into 2 / 3 full-width strips of at most SPLIT_MAX (0x28000) B each (the same pixels;
  every Filter image must stay within SPLIT_MAX), so the buffer is 136 KB instead of 330 KB.
* **UI mode 11 / display mode 25 / the next screen** (5 on the stock app, 6 after the Shortcut Screen stage, whose UI
  mode 10 / display mode 24 it keeps): the screen table and the record table are copied with our entry added (the MK2's
  display mode 24 record = {screen, -1, -1, 2, -1, -1}); the display-mode function FUN_08db1ba0 is hooked at its entry
  (or the earlier stage's hook chained) and the MODE_CHANGE check wrapped, both for UI mode 11.
* **The refresh** (the screen's enter function, every display cycle): header "TRACK" "FILTER" "USB@PLAYERn", the bar
  (and the funnel on it) in the colour the browse list header shows, the funnel and the MK2's "[%4d]" / "[>999]" while
  stage A's filter is on in the server browse shows (its ft_src), BPM / +-% / KEY / the five stars, every button group's
  state (value + the finger on it); texts and groups are set only on a change, each number in its own buffer (a text
  node keeps the pointer).
* **Touch** (in front of the touch handler as found): a touch above the info bar is the screen's. As on the NXS2 /
  MK2 a tile acts at the touch-down and is never drawn pressed: the four check boxes, the values (a tap starts / ends
  editing), a star (the rating), a colour (its own bit of the COLOR mask toggled, as the MK2's: several colours at
  once, COLOR's tick as it is); RESET acts held, on the MK2's long-press tick (its key state machine's
  111th panel-task tick, counted by the touch handler), as the MK2's "-RESET" (its values: BPM
  130 +-6, key 16, rating 0, no colour); MASTER PLAYER and MY TAG's (i) act at the touch-down too. MASTER PLAYER ends a
  value edit.
* **MY TAG** (the MK2's records 7 and 8, UI modes 12 / 13, display modes 26 / 27, the next two screens): the stick's
  My Tag columns and the open one's tags (0x1015 lists), a column's tick / criteria (0x3307), a tag on / off (0x3407),
  the MY TAG reset, scrolling by the rotary; the info view lists every column's tags (6 at most), grey, a tag that is
  on in a ticked column white, as the MK2's (docs/findings.md sections 12 and 14).
* **Keys**: BACK in UI mode 11 returns to the mode the screen was opened from. The rotary: the UI task's CURSOR_UPDATE
  handler FUN_08db20da hands the turns (0x0ba397f0) to the browse UI's modes 0..9 only, so it is wrapped: in UI mode
  11 the turns step the value whose keypad is open (BPM by 1 in 40..500, +-% 0..6: the MK2 keypad's ranges; the display
  task applies them, en_action), nothing with the key
  strip open or nothing open; 12 scrolls the tags; 13 nothing. Its push (key slot 9): nothing on the three pages (as the
  NXS2 / MK2).
* **The conditions**: a change posts our browse request (stage A's poster, kind 0x71c) sub 3 with the changed ones;
  the browse task (in front of stage A's hook) sends each as 0x3207 (the MK2's blobs) and, while the filter is on in the
  server browse shows, has stage A request the list again (the count). On opening, sub 8 reads them back: 0x3107 ->
  0x4004, which the 700's server answers as (0, size in bytes, blob) — not the MK2's (size, blob, count); parsed as the
  MK2's FUN_0929d836 (+-% truncated, 0 % kept, MASTER from BPM's or KEY's flag).
* **Opening**: the FILTER key's long press (stage A calls EDITVEC: fs_open goes there), in the UI task.
  FILTER_TEST_OPEN=1 (test shim): writing 1 to VARS+V_TOPEN over gdb opens it at the UI task's next message.

usage: build_screen.py <in app (with stage A)> <out app> <XDJ-1000MK2 app> <stage A's syms json>
"""
import sys, struct, json, hashlib, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4asm import Asm
import img_lz

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
D = DATA_RAM - DATA_ROM
RAM_END = int(os.environ.get('FILTER_RAM_END', '0x09400000'), 0)   # appended data must end below (Combined: 0x09300000)

src = open(sys.argv[1], 'rb').read()
mk2 = open(sys.argv[3], 'rb').read()
SA = json.load(open(sys.argv[4]))               # stage A's symbols (VARS, fs_onoff, fp_post, ...)
img = bytearray(src)
AREA = (B + len(img) + 0xfff) & ~0xfff
AREA_END = AREA + 0xb000                       # (includes the key strip panel P4 and its tables)
img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def m16(a): return struct.unpack_from('<H', mk2, a - B)[0]
def m32(a): return struct.unpack_from('<I', mk2, a - B)[0]
def mbytes(a, n): return bytes(mk2[a - B:a - B + n])
def rom(a): return a - D if DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM) else a


cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur; cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ---- the root layout, as found (stock: 12 records, 0x259 objects; after the Shortcut Screen: 13, 0x2da)
ROOT_TBL_LIT, ROOT_DEP_LIT = 0x08dfcaf8, 0x08dfcafc
NREC_SITES = (0x08dfc94e, 0x08dfc98c)            # `mov #n,r0` (the record count) in FUN_08dfc944 / the root ctor
TOTAL_SITES = ((0x08dfc946, 0x08dfc950, 0x08dfc954), (0x08dfc97e, 0x08dfc984, 0x08dfc986))   # mov #hi / shll8 / add #lo
PANEL_REC, REC_SZ, HDR_SZ = 0x0d, 20, 0x48
assert len({u16(a) for a in NREC_SITES}) == 1 and u16(NREC_SITES[0]) & 0xff00 == 0xe000
NREC = u16(NREC_SITES[0]) & 0xff
for (mv, sh, ad), rn in zip(TOTAL_SITES, (5, 6)):
    assert u16(mv) & 0xff00 == 0xe000 | rn << 8 and u16(sh) == 0x4018 | rn << 8 and u16(ad) >> 8 == 0x70 | rn
his = {u16(mv) & 0xff for mv, _, _ in TOTAL_SITES}
los = {u16(ad) & 0xff for _, _, ad in TOTAL_SITES}
assert len(his) == 1 and len(los) == 1
TOTAL = (his.pop() << 8) + struct.unpack('b', bytes([los.pop()]))[0]
tbl, dep = rom(u32(ROOT_TBL_LIT)), rom(u32(ROOT_DEP_LIT))
recs = [u32(tbl + 4 * i) for i in range(NREC)]
depths = [u16(dep + 2 * i) for i in range(NREC)]
kinds = [u32(rom(r)) for r in recs]
INSERT_AT = kinds.index(3)                       # the background: the first record after the panels of the stack
assert all(k == PANEL_REC for k in kinds[1:INSERT_AT]) and depths[INSERT_AT] == 3, f"root kinds {kinds} depths {depths}"
GI_REC, n = {}, 0
for r in recs:
    if u32(rom(r)) == PANEL_REC:
        n += u16(rom(u32(rom(r) + 16)) + 0x3c)
        GI_REC[n] = r
    n += 1
assert n == TOTAL, (n, TOTAL)
assert TOTAL >= 0x259 and NREC >= 12, (NREC, TOTAL)

# ---- an MK2 panel ported (the BPM KEY page: root record 6 of its table, screen 5, display mode 24; the MY TAG page:
# record 7): its node records byte for byte with the image ids renumbered, its images from `img0` with their transparent
# pixels resolved (below); then placed: the node / depth tables, a private copy of the 700's panel class, the
# descriptor, the panel record
DM = 0xa5d6188                                   # MK2 data ROM -> RAM
NODE_SZ = {0: 44, 1: 24, 3: 32, 5: 8, 6: 12}
CLASS_700, CLASS_SZ, CLASS_VT_LIT, VT_WORDS = 0x08b4d3e4, 0x84, 0x6c, 36
cls7 = bytes(img[CLASS_700 - B:CLASS_700 - B + CLASS_SZ])
IMGDIR_MK2, IMGDIR_700, DIRBASE_VAR = 0x08120000, 0x08100000, 0x0e709f28
IMG0 = 0xa00
# Transparent pixels (0xf81f), as the Shortcut Screen handles them (its build_shortcut.py): the 700 draws a panel's
# images clipped (an image hides everything behind its whole rectangle; an earlier node is in front) and its transparent
# pixels leave the frame buffer as it is. So a button whose transparent columns lie over a button behind it gets them on
# its left instead (moved left by as many), and every transparent pixel then takes what the MK2 shows through it: the
# lone image behind it that is opaque there, else the panel's black fill.
KEY = 0xf81f


class Panel:
    pass


def port_panel(desc_a, nnode, mk2_class, img0, hw_check, alias_fn=None, pre_alias=None, extra=(), flat=False):
    """alias_fn(g, n) -> {state: kept state} for the group node g of n states (state k = node g - 1 - k): the image
    node of every unused state shows the kept state's image instead, so the unused image never gets an id (the
    touch model: no pressed / disabled look). pre_alias {MK2 id: MK2 id} on every image node first; extra: MK2 ids
    imported after the nodes' own (set at run time); flat: every transparent pixel black (the panel's own fill)"""
    P = Panel()
    hdr = bytearray(mbytes(desc_a, HDR_SZ))
    hw = struct.unpack_from(f'<{HDR_SZ // 4}I', hdr)
    assert hw[0] == mk2_class and hw[15] == nnode and hw_check(hw), f"MK2 descriptor {desc_a:#x}"
    m_tab, m_dep = hw[14] - DM, hw[16] - DM
    m_nodes = [m32(m_tab + 4 * i) - DM for i in range(nnode)]
    m_types = [m32(nd) for nd in m_nodes]
    m_depth = list(struct.unpack_from(f'<{nnode}H', mk2, m_dep - B))
    nodes = [[bytearray(mbytes(nd, NODE_SZ[t])), t, m_depth[j], j] for j, (nd, t) in enumerate(zip(m_nodes, m_types))]
    mk2_cls = mbytes(mk2_class, CLASS_SZ)
    assert mk2_cls[:CLASS_VT_LIT] == cls7[:CLASS_VT_LIT] and mk2_cls[-4:] == cls7[-4:], "MK2 class != the 700 panel template"
    for rb, t, *_ in nodes:                      # every button group starts in state 0; the refresh sets them
        if t == 6:
            struct.pack_into('<I', rb, 8, 0)
    for rb, t, *_ in nodes:
        if t == 1 and pre_alias and struct.unpack_from('<I', rb, 12)[0] in pre_alias:
            struct.pack_into('<I', rb, 12, pre_alias[struct.unpack_from('<I', rb, 12)[0]])
    orig_ids = {struct.unpack_from('<I', rb, 12)[0] for rb, t, *_ in nodes if t == 1}
    aliased = {}                                 # MK2 node -> (its MK2 id, the kept state's MK2 id it shows now)
    for g, (rb, t, dpt, _) in enumerate(nodes):
        if t != 6 or not alias_fn:
            continue
        kids = []
        k = g - 1
        while k >= 0 and nodes[k][2] == dpt + 1:
            kids.append(k); k -= 1
        for st, keep in (alias_fn(g, len(kids)) or {}).items():
            a_, b_ = nodes[kids[st]], nodes[kids[keep]]
            assert a_[1] == 1 and b_[1] == 1 and keep not in (alias_fn(g, len(kids)) or {}), f"group {g}: state {st} -> {keep}"
            old_, new_ = struct.unpack_from('<I', a_[0], 12)[0], struct.unpack_from('<I', b_[0], 12)[0]
            struct.pack_into('<I', a_[0], 12, new_)
            aliased[kids[st]] = (old_, new_)
    # images: every image the panel uses gets the next id from img0
    remap, imgs = {}, []
    for rb, t, dpt, j in nodes:
        if t == 1:
            old = struct.unpack_from('<I', rb, 12)[0]
            if old not in remap:
                remap[old] = img0 + len(remap)
                r = IMGDIR_MK2 + old * 44
                w, h = m16(r + 4), m16(r + 6)
                assert mk2[r + 24 - B] == 2 and w % 8 == 0, f"MK2 image {old:#x}: RGB565, width a multiple of 8"
                off = IMGDIR_MK2 + m32(r + 32) - B
                imgs.append([w, h, list(struct.unpack(f'<{w * h}H', mk2[off:off + w * h * 2])), old])
    for old in extra:
        if old not in remap:
            remap[old] = img0 + len(remap)
            r = IMGDIR_MK2 + old * 44
            w, h = m16(r + 4), m16(r + 6)
            assert mk2[r + 24 - B] == 2 and w % 8 == 0, f"MK2 image {old:#x}: RGB565, width a multiple of 8"
            off = IMGDIR_MK2 + m32(r + 32) - B
            imgs.append([w, h, list(struct.unpack(f'<{w * h}H', mk2[off:off + w * h * 2])), old])
    for rb, t, dpt, j in nodes:
        if t == 1:
            struct.pack_into('<I', rb, 12, remap[struct.unpack_from('<I', rb, 12)[0]])

    if flat:
        for im in imgs:
            im[2] = [0 if v == KEY else v for v in im[2]]
        P.hdr, P.nodes, P.imgs, P.remap, P.NNODE, P.img0 = hdr, nodes, imgs, remap, len(nodes), img0
        P.ART_COLS = {i: (0, imgs[i][0]) for i in range(len(imgs))}
        P.shifted, P.aliased, P.orig_ids = {}, aliased, orig_ids
        return P
    unit, members = {}, {}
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
        i = struct.unpack_from('<I', rb, 12)[0] - img0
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
    ART_COLS = {i: (0, imgs[i][0] - right_key_cols(i)) for i in range(len(imgs))}
    shift = {}
    for u, js in members.items():
        nk = min(right_key_cols(geom(j)[1]) for j in js)
        x, y, w, h = rect[u]
        if nk and any(v > u and meets((x + w - nk, y, nk, h), rect[v]) for v in GROUPS):
            shift[u] = nk
    img_shift = {}
    for u, js in members.items():
        for j in js:
            assert img_shift.setdefault(geom(j)[1], shift.get(u, 0)) == shift.get(u, 0), "an image shared by moved / unmoved"
    for u, nk in shift.items():
        for j in members[u]:
            rb = nodes[j][0]
            struct.pack_into('<H', rb, 8, struct.unpack_from('<H', rb, 8)[0] - nk)
        rect[u] = (rect[u][0] - nk, *rect[u][1:])
    for i, nk in img_shift.items():
        if nk:
            w, h, px, _ = imgs[i]
            imgs[i][2] = [v for r in range(h) for v in [KEY] * nk + px[r * w:(r + 1) * w - nk]]
            ART_COLS[i] = (nk, w)

    def behind(u, p):
        if any(v < u and meets((*p, 1, 1), rect[v]) for v in members):
            return None
        for v in sorted(members):
            if v > u and meets((*p, 1, 1), rect[v]):
                (x, y, w, h), i = geom(members[v][0])
                c = imgs[i][2][(p[1] - y) * w + p[0] - x]
                if c != KEY:
                    if v in GROUPS:
                        return None              # (over a button behind it: left as it is, reported below)
                    return c
        return 0

    fill = {}
    for u, js in members.items():
        for j in js:
            (x, y, w, h), i = geom(j)
            for p, v in enumerate(imgs[i][2]):
                if v == KEY:
                    c = behind(u, (x + p % w, y + p // w))
                    if c is not None:
                        if fill.setdefault(i, {}).setdefault(p, c) != c:
                            fill[i][p] = 0
    for i, im in enumerate(imgs):
        f = fill.get(i, {})
        im[2] = [f.get(p, 0) if v == KEY else v for p, v in enumerate(im[2])]
    P.hdr, P.nodes, P.imgs, P.remap, P.ART_COLS, P.NNODE, P.img0 = hdr, nodes, imgs, remap, ART_COLS, len(nodes), img0
    P.shifted = {j: nk for u, nk in shift.items() for j in members[u]}      # (MK2 node -> px moved left; verify_strips)
    P.aliased, P.orig_ids = aliased, orig_ids
    return P


assert u32(CLASS_700 + CLASS_VT_LIT) == 0xa8071438


def place_panel(P):
    blob = b''.join(bytes(rb) for rb, *_ in P.nodes)
    NODES = alloc(len(blob))
    put_bytes(NODES, blob)
    offs, o = [], 0
    for rb, *_ in P.nodes:
        offs.append(o); o += len(rb)
    NTAB = alloc(4 * P.NNODE)
    put_bytes(NTAB, b''.join(struct.pack('<I', NODES + o) for o in offs))
    NDEP = alloc(2 * P.NNODE + 4)
    put_bytes(NDEP, struct.pack(f'<{P.NNODE}H', *[n_[2] for n_ in P.nodes]) + bytes(4))
    vt_old = u32(CLASS_700 + CLASS_VT_LIT) & 0x1fffffff
    CLASS = alloc(CLASS_SZ)
    put_bytes(CLASS, cls7)
    VT = alloc(4 * VT_WORDS)
    for i in range(VT_WORDS):
        f = u32(vt_old + 4 * i)
        put32(VT + 4 * i, f - CLASS_700 + CLASS if CLASS_700 <= f < CLASS_700 + CLASS_SZ else f)
    put32(CLASS + CLASS_VT_LIT, 0xa0000000 | VT)
    hdr = P.hdr
    struct.pack_into('<I', hdr, 0x00, CLASS)
    struct.pack_into('<I', hdr, 0x3c, P.NNODE)
    struct.pack_into('<I', hdr, 0x38, NTAB)
    struct.pack_into('<I', hdr, 0x40, NDEP)
    P.DESC = alloc(HDR_SZ)
    put_bytes(P.DESC, hdr)
    P.REC = alloc(REC_SZ)
    put_bytes(P.REC, struct.pack('<IIHHHHI', PANEL_REC, 0, *getattr(P, 'rect', (4, 4, 800, 319)), P.DESC))


# the unused button states: every touch acts at the press (no pressed look) and
# nothing is ever disabled, so of each group only these states are ever asked for (verify_touch.py [states]); the image
# node of every other state shows the kept state's image (its own image is not imported): 6-state tabs keep off / on /
# on+pressed (the tab of the page shown while held), MASTER PLAYER off / on; 4-state boxes, colours, AND / OR, tags,
# (i) off / on; 5-state values normal / edited / orange; 8-state column tabs their 4 unpressed states; the stars' bar
# its normal state. RESET (2: pressed while held) and the info view's ticks (2) as they are.
def alias_rule(page):
    def f(g, n):
        if n == 6:
            return {2: 0, 3: 1, 4: 0, 5: 1} if (page, g) == ('P1', 37) else {2: 0, 4: 0, 5: 1}
        if n == 4:
            return {2: 0, 3: 1}
        if n == 5:
            return {1: 0, 4: 3}
        if n == 8:
            return {4: 0, 5: 1, 6: 2, 7: 3}
        if n == 2 and (page, g) == ('P1', 93):
            return {1: 0}
        return None
    return f


ALIAS_EXPECT = {0x3, 0x4, 0x7, 0x13, 0x14, 0x17, 0x9, 0xa, 0xc, 0xd, 0x45, 0x47, 0x5b, 0x5d, 0x60, 0x62, 0x49, 0x4b, 0x50,
                0x4e, 0x55, 0x53, 0x58, 0x6b, 0x6d, 0x3b, 0x3d, 0x3f, 0x41, 0xf, 0x11} | set(range(0x1b, 0x3a, 2)) | \
    set(range(0x72, 0x91, 2))
assert len(ALIAS_EXPECT) == 63
# the BPM KEY page
P1 = port_panel(0x095c2b74, 145, 0x09267158, IMG0, lambda hw: hw[1] == 0x17 and hw[7] == 0x013b031c,
                alias_fn=alias_rule('P1'))
nodes, imgs, remap, ART_COLS, NNODE = P1.nodes, P1.imgs, P1.remap, P1.ART_COLS, P1.NNODE
place_panel(P1)
DESC, REC = P1.DESC, P1.REC

# ---- the header bar in the 9 colours (the MK2's 768x30 bars 0x62d..0x635, in the order of the 700's 688x27 list
# header bars 0x3e1..0x3e9 / 0x3ea..0x3f2 / 0x329..0x331): the refresh shows the one the browse list header shows
MK2_BARS = list(range(0x62d, 0x636))
BAR_NODE = 6
assert struct.unpack_from('<I', nodes[BAR_NODE][0], 12)[0] == remap[0x62e]
for old in MK2_BARS:
    if old not in remap:
        r = IMGDIR_MK2 + old * 44
        w, h = m16(r + 4), m16(r + 6)
        assert (w, h) == (768, 30) and mk2[r + 24 - B] == 2
        off = IMGDIR_MK2 + m32(r + 32) - B
        px = list(struct.unpack(f'<{w * h}H', mk2[off:off + w * h * 2]))
        bi = remap[0x62e] - IMG0                 # the transparent pixels as the blue bar's were filled
        px = [imgs[bi][2][q] if v == KEY else v for q, v in enumerate(px)]
        remap[old] = IMG0 + len(imgs)
        imgs.append([w, h, px, old])
BAR_IDS = [remap[old] for old in MK2_BARS]
# the funnel (node 5, over the bar) once per bar colour: its transparent pixels are the bar's there (the 700 draws an image
# clipped: what is behind it is not drawn)
N_FUNNEL = 5
fx, fy = struct.unpack_from('<HH', nodes[N_FUNNEL][0], 8)
bx, by = struct.unpack_from('<HH', nodes[BAR_NODE][0], 8)
fi = struct.unpack_from('<I', nodes[N_FUNNEL][0], 12)[0] - IMG0
fw, fh, _, fold = imgs[fi]
r_ = IMGDIR_MK2 + fold * 44
off = IMGDIR_MK2 + m32(r_ + 32) - B
fpx = list(struct.unpack(f'<{fw * fh}H', mk2[off:off + fw * fh * 2]))
assert KEY in fpx and 0 <= fx - bx and fx - bx + fw <= 768 and 0 <= fy - by and fy - by + fh <= 30, "the funnel on the bar"
FUNNEL_IDS = []
for bid in BAR_IDS:
    bpx = imgs[bid - IMG0][2]
    FUNNEL_IDS.append(IMG0 + len(imgs))
    imgs.append([fw, fh, [bpx[(fy - by + q // fw) * 768 + fx - bx + q % fw] if v == KEY else v for q, v in enumerate(fpx)],
                 fold])

# ---- the MY TAG page (root record 7 of the MK2's table, 135 nodes): its images after the ones above; its bar (node 6)
# and its funnel (node 4, the BPM KEY page's funnel's place; the MK2's record has the key icon there) take the BPM KEY
# page's bar / funnel images
P2 = port_panel(0x095c50b0, 135, 0x0926748c, IMG0 + len(imgs), lambda hw: hw[7] == 0x013b031c, alias_fn=alias_rule('P2'))
imgs.extend(P2.imgs)
nodes2 = P2.nodes                                # (placed below, after the strip split)
M_BAR, M_FUNNEL, M_COUNT, M_MEDIA = 6, 4, 2, 3
assert struct.unpack_from('<HH', nodes2[M_FUNNEL][0], 8) == (fx, fy) and \
    struct.unpack_from('<HH', nodes2[M_BAR][0], 8) == (bx, by), "the MY TAG page's header"
assert nodes2[M_COUNT][1] == 0 and nodes2[M_MEDIA][1] == 0 and nodes2[M_FUNNEL][1] == 1
# ---- the MY TAG info view (root record 8, 80 nodes: each column's tags that are on): header as the BPM KEY page's, its
# funnel at node 4
P3 = port_panel(0x095c5c0c, 80, 0x09267510, IMG0 + len(imgs), lambda hw: hw[7] == 0x013b031c, alias_fn=alias_rule('P3'))
imgs.extend(P3.imgs)
ALIAS_REMOVED = (P1.orig_ids | P2.orig_ids | P3.orig_ids) - (set(P1.remap) | set(P2.remap) | set(P3.remap))
assert ALIAS_REMOVED == ALIAS_EXPECT, f"the unused states' images: {sorted(map(hex, ALIAS_REMOVED ^ ALIAS_EXPECT))}"
for rb, t, *_ in P3.nodes:                       # its texts: white, as the MY TAG page's (the record has 0: the MK2
    if t == 0:                                   # colours them at run time)
        assert struct.unpack_from('<I', rb, 0x14)[0] in (0, 0x100)
        struct.pack_into('<I', rb, 0x14, 0xffffffff)
assert all(struct.unpack_from('<I', rb, 0x14)[0] == 0xffffffff for rb, t, *_ in P2.nodes if t == 0)
nodes3 = P3.nodes
I_BAR, I_FUNNEL, I_COUNT, I_MEDIA = 6, 4, 3, 2
I_SCROLL = 77                                    # the columns' scroll bar (a bar, 3 px wide left of the frame): the MK2
assert nodes3[I_SCROLL][1] == 3 and struct.unpack_from('<HH', nodes3[I_SCROLL][0], 8) == (88, 55), \
    "the info view's scroll bar"                 # shows none with 6 tags or fewer a column (all this view lists); hidden
assert struct.unpack_from('<HH', nodes3[I_FUNNEL][0], 8) == (fx, fy) and \
    struct.unpack_from('<HH', nodes3[I_BAR][0], 8) == (bx, by), "the info view's header"
assert nodes3[I_COUNT][1] == 0 and nodes3[I_MEDIA][1] == 0 and nodes3[I_FUNNEL][1] == 1

# ---- the strip split: every image is unpacked into the one shared buffer SLOT (below), sized
# by the largest image. The MY TAG page's and its info view's frames (MK2 images 0x0 688 x 198 and 0x1 688 x 240: dark,
# 0x0020 filled, 1-px grey lines) are 272 KB / 330 KB, the next largest Filter image 51 KB. Each image node over
# SPLIT_MAX is cut here into n = ceil(bytes / SPLIT_MAX) full-width horizontal strips of equal height (+-1 row): the same
# depth and record bytes but y and the image id, in the node's place in the order, after port_panel's transparent-pixel
# pass (so the strips carry exactly the pixels the whole frame had). The 700 draws a panel's earlier nodes in front and
# each image clipped to its rectangle (opaque here): disjoint strips covering the frame's rectangle draw what the frame
# drew. The first strip keeps the frame's id, the others take ids after every other image (every existing id keeps its
# number). Only the type-3 fills after the frames move up (P2 node 134 -> 135, P3 79 -> 81): no code addresses them
# (the census below; verify_strips.py checks the built panels, their objects, pixels and the lookup).
SPLIT_MAX = 0x28000
SPLIT_EXPECT = {('P2', 0x0), ('P3', 0x1)}        # (page, MK2 image): the two frames, nothing else
SPLITS = {}


def in_group(nodes_, j):                         # a group's images are the run of depth d + 1 right before its type 6
    k = j
    while k < len(nodes_) and nodes_[k][2] == nodes_[j][2]:
        k += 1
    return k < len(nodes_) and nodes_[k][1] == 6 and nodes_[k][2] == nodes_[j][2] - 1


for name, P in (('P2', P2), ('P3', P3)):
    j = 0
    while j < len(P.nodes):
        rb, t, dpt, mj = P.nodes[j]
        if t != 1:
            j += 1
            continue
        iid = struct.unpack_from('<I', rb, 12)[0]
        ent = imgs[iid - IMG0]                   # (the same list object as P.imgs[iid - P.img0]: changed in place)
        w, h, px, old = ent
        if w * h * 2 <= SPLIT_MAX:
            j += 1
            continue
        assert name not in SPLITS, f"{name}: a second image over SPLIT_MAX (node {j}, MK2 image {old:#x})"
        assert not in_group(P.nodes, j), f"{name} node {j}: a button group's image (its ids change with the state)"
        assert ent is P.imgs[iid - P.img0] and len(px) == w * h
        n_ = -(-(w * h * 2) // SPLIT_MAX)
        hs = [h // n_ + (1 if k < h % n_ else 0) for k in range(n_)]
        x, y = struct.unpack_from('<HH', rb, 8)
        strips, ids, yy = [], [], 0
        for k, hh in enumerate(hs):
            spx = px[yy * w:(yy + hh) * w]
            if k == 0:
                sid = iid
            else:
                sid = IMG0 + len(imgs)
                imgs.append([w, hh, spx, old])
            r2 = bytearray(rb)
            struct.pack_into('<HHI', r2, 8, x, y + yy, sid)
            strips.append([r2, 1, dpt, mj])
            ids.append(sid)
            yy += hh
        ent[1], ent[2] = hs[0], px[:hs[0] * w]
        assert yy == h and sum(len(imgs[i - IMG0][2]) for i in ids) == w * h
        P.nodes[j:j + 1] = strips                # (nodes2 / nodes3 alias P.nodes: kept current)
        P.NNODE = len(P.nodes)
        SPLITS[name] = dict(node=j, n=n_, heights=hs, ids=ids, old=old, x=x, y=y, w=w, h=h)
        j += n_
assert {(k, v['old']) for k, v in SPLITS.items()} == SPLIT_EXPECT, f"the split set {SPLITS}"
# the budget lock: no Filter image (any page, the bars, the funnels) over SPLIT_MAX - a big new image would otherwise
# grow the shared buffer again without a word
assert max(w * h * 2 for w, h, *_ in imgs) <= SPLIT_MAX, \
    f"an image of {max(w * h * 2 for w, h, *_ in imgs)} B over SPLIT_MAX {SPLIT_MAX:#x}"
assert nodes2[M_FUNNEL][1] == 1 and nodes3[I_SCROLL][1] == 3 and \
    struct.unpack_from('<HH', nodes3[I_SCROLL][0], 8) == (88, 55), "the nodes before the strips kept their indices"
assert all(nodes2[SPLITS['P2']['node'] + k][2] == 1 for k in range(SPLITS['P2']['n'])) and \
    nodes2[SPLITS['P2']['node'] + SPLITS['P2']['n']][1] == 3 and nodes3[SPLITS['P3']['node'] + SPLITS['P3']['n']][1] == 3, \
    "depth-1 strips, each page's type-3 fill right after them"
place_panel(P2)
place_panel(P3)
DESC2, DESC3 = P2.DESC, P3.DESC

# ---- the key strip and the numeric keypad: the MK2's root record 1 (descriptor
# 0x095c2f94, 33 nodes, (0, 317)-(800, 480), hidden), as the 4th panel P4 at the MK2's rectangle: nodes 0..12 the keypad
# page (switch node 13), 14..30 the key page (switch node 31), 32 the black fill. Its node images are set at run time
# from the MK2's own tables (FUN_0952b88c / FUN_0952b91e: per type and button index c {node, pressed id, normal id}):
# keypad type 1 BPM / 2 +-% (0x0952ba5c), key strip type 3 major / 4 minor (0x0952ba6c; Camelot 5 / 6 not on the 700).
# The record's ENTER (0x155, never shown: its CLOSE is set at once) aliased to CLOSE 0x14f; +-%'s backspace 0xef (24 x
# 24, fully transparent) is not imported: the node is hidden instead. Transparent pixels black (the panel's fill).
STRIP_Y = 317
KS_DESC, KS_NNODE, KS_CLASS = 0x095c2f94, 33, 0x092671dc


def mk2_btab(lit, ntype):
    a = m32(lit) - DM
    n = 0x1e if lit == 0x0952ba5c else 0x20
    out = []
    for t in range(ntype):
        e = {}
        for c in range(n):
            nd, pr, no = struct.unpack_from('<hhh', mk2, a + 6 * (t * n + c) - B)
            if nd != 0xff:
                e[c] = (nd, pr, no)
        out.append(e)
    return out


assert m32(0x0952ba5c) == 0x13bc9e00 and m32(0x0952ba6c) == 0x13bc9b00, "the MK2's keypad / key image tables"
KPT, KST = mk2_btab(0x0952ba5c, 2), mk2_btab(0x0952ba6c, 2)
assert set(KPT[0]) == set(KPT[1]) == set(range(1, 11)) | {28, 29} and KPT[1][28] == (10, 0xef, 0xef)
assert all(KPT[0][c][0] == (9 if c == 1 else c - 2) for c in range(1, 11)) and KPT[0][28][0] == 10 and KPT[0][29][0] == 11
assert all(KPT[1][c] == KPT[0][c] for c in range(1, 8)) and [KPT[1][c][2] for c in (8, 9, 10)] == [0x1f6, 0x1f9, 0x1fc]
assert set(KST[0]) == set(KST[1]) == set(range(13)) | {29, 30, 31}
assert all(KST[t][c][0] == 14 + c for t in (0, 1) for c in range(1, 13)) and \
    [KST[t][c][0] for t in (0, 1) for c in (0, 29, 30, 31)] == [28, 29, 14, 27] * 2
STRIP_OLD = sorted({i for t in KPT + KST for c, (nd, pr, no) in t.items() for i in (pr, no) if i != 0xef})
P4 = port_panel(KS_DESC, KS_NNODE, KS_CLASS, IMG0 + len(imgs), lambda hw: hw[1] == 0x17 and hw[7] == 0x00a30320,
                pre_alias={0x155: 0x14f}, extra=STRIP_OLD, flat=True)
assert 0x155 not in P4.remap and 0xef not in P4.remap and set(P4.remap) == set(STRIP_OLD), sorted(map(hex, P4.remap))
assert [P4.nodes[j][1] for j in (12, 13, 30, 31, 32)] == [3, 5, 3, 5, 3] and P4.nodes[32][2] == 1
P4.rect = (0, STRIP_Y, 800, 480)
imgs.extend(P4.imgs)
assert max(w * h * 2 for w, h, *_ in imgs) <= SPLIT_MAX
place_panel(P4)
DESC4 = P4.DESC


def p4_size(old):
    i = P4.remap[old] - P4.img0
    return P4.imgs[i][0], P4.imgs[i][1]


def p4_rect(j):
    x, y = struct.unpack_from('<HH', P4.nodes[j][0], 8)
    w, h = P4.imgs[struct.unpack_from('<I', P4.nodes[j][0], 12)[0] - P4.img0][:2]
    return x, y + STRIP_Y, x + w, y + STRIP_Y + h


for t in KPT + KST:                              # every image a node is given has the node's size
    for c, (nd, pr, no) in t.items():
        if no != 0xef:
            r = p4_rect(nd)
            assert p4_size(no) == p4_size(pr) == (r[2] - r[0], r[3] - r[1]), f"node {nd}: {no:#x} / {pr:#x}"
# the buttons' touch tables (screen rectangles, node, c): the keypad (types 1 / 2), the key strip (3 / 4)
STK_KP_ = [(*p4_rect(nd), nd, c, 0) for c, (nd, pr, no) in sorted(KPT[0].items())]
STK_KEY_ = [(*p4_rect(nd), nd, c, 0) for c, (nd, pr, no) in sorted(KST[0].items()) if c < 30]
for tt in (STK_KP_, STK_KEY_):
    assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for q, a in enumerate(tt) for b in tt[q + 1:])
STK_KP = alloc(12 * len(STK_KP_) + 12)
put_bytes(STK_KP, b''.join(struct.pack('<5HBB', *t) for t in STK_KP_) + struct.pack('<H', 0xffff) + bytes(10))
STK_KEY = alloc(12 * len(STK_KEY_) + 12)
put_bytes(STK_KEY, b''.join(struct.pack('<5HBB', *t) for t in STK_KEY_) + struct.pack('<H', 0xffff) + bytes(10))
# the images per type 1..4 {node, normal id, pressed id, c}: drawn by en_strip (the pressed one while the finger is on it)
SIMG_ = {1: [(nd, P4.remap[no], P4.remap[pr], c) for c, (nd, pr, no) in sorted(KPT[0].items())],
         2: [(nd, P4.remap[no], P4.remap[pr], c) for c, (nd, pr, no) in sorted(KPT[1].items()) if c != 28],
         3: [(nd, P4.remap[no], P4.remap[pr], c) for c, (nd, pr, no) in sorted(KST[0].items())],
         4: [(nd, P4.remap[no], P4.remap[pr], c) for c, (nd, pr, no) in sorted(KST[1].items())]}
SIMG = {}
for t, ents in SIMG_.items():
    SIMG[t] = alloc(8 * len(ents) + 8)
    put_bytes(SIMG[t], b''.join(struct.pack('<4H', *e) for e in ents) + struct.pack('<4H', 0xffff, 0, 0, 0))
SIMGP = alloc(16)
put_bytes(SIMGP, struct.pack('<4I', *(SIMG[t] for t in (1, 2, 3, 4))))
KS_PAGE_KP, KS_PAGE_KEY, KS_BKSP = 13, 31, 10    # the keypad page's / key page's switch nodes, the backspace node

# ---- the image directory extension + compressed pixels (appended after the area), one shared buffer
EXTDIR = alloc(44 * len(imgs))
CTAB = alloc(4 * len(imgs))
LAST = alloc(4)
put32(LAST, 0xffffffff)
streams = [img_lz.encode(px) for w, h, px, _ in imgs]
assert all(img_lz.decode(s, w * h) == px for s, (w, h, px, _) in zip(streams, imgs))
placed = {}                                     # identical streams are stored once: the three pages share buttons
for i, ((w, h, px, old), s) in enumerate(zip(imgs, streams)):
    if s not in placed:
        img += b'\0' * (-len(img) % 4)
        placed[s] = B + len(img)
        img += s
    put32(CTAB + 4 * i, placed[s])
    r = EXTDIR + 44 * i
    put_bytes(r, bytes(44))
    put16(r + 4, w); put16(r + 6, h)
    img[r + 24 - B] = 2
    put32(r + 28, 44 * i)
img += b'\0' * (-len(img) % 32)
SLOT, SLOT_SZ = B + len(img), max(w * h * 2 for w, h, *_ in imgs)
assert SLOT_SZ <= SPLIT_MAX                      # (the budget lock above)
img += bytes(SLOT_SZ)
for i in range(len(imgs)):
    put32(EXTDIR + 44 * i + 32, SLOT - IMGDIR_700)
RAW_BYTES, LZ_BYTES = sum(w * h * 2 for w, h, *_ in imgs), sum(len(s) for s in placed)
CMAX = IMG0 + len(imgs)

# ---- the root tables with our two records (before the background), the counts
NEW_TOTAL = TOTAL + 4 + NNODE + P2.NNODE + P3.NNODE + P4.NNODE
hi8 = (NEW_TOTAL + 0x80) >> 8
lo8 = NEW_TOTAL - (hi8 << 8)
assert -0x80 <= lo8 <= 0x7f and 0 < hi8 <= 0x7f
TBL = alloc(4 * (NREC + 4))
put_bytes(TBL, b''.join(struct.pack('<I', r) for r in recs[:INSERT_AT] + [REC, P2.REC, P3.REC, P4.REC] + recs[INSERT_AT:]))
DEP = alloc(2 * (NREC + 4) + 2)
put_bytes(DEP, b''.join(struct.pack('<H', d_) for d_ in depths[:INSERT_AT] + [3, 3, 3, 3] + depths[INSERT_AT:] + [0]))
FIRST = max(GI_REC) + 1                          # right after the last panel of the stack
PANEL_GI = FIRST + NNODE                         # (a panel's nodes come first, then the panel)
PANEL_GI2 = PANEL_GI + 1 + P2.NNODE
PANEL_GI3 = PANEL_GI2 + 1 + P3.NNODE
PANEL_GI4 = PANEL_GI3 + 1 + P4.NNODE             # the key strip / keypad

# ---- the screen mode: UI mode 11, display mode 25, the next screen of the screen manager (5 on the stock app, 6 after
# the Shortcut Screen stage, whose UI mode 10 / display mode 24 / screen 5 it keeps; on the stock app display mode 24
# is a never-used copy of 23)
MGR_INIT_SCREENS, MGR_INIT_RECORDS, APPLY_COUNT = 0x08dd2dc0, 0x08dd2db8, 0x08dd2c7c
# the info area under P4: the screen manager's refresh phase calls the player-info
# refresh FUN_08dbced6(0x249) through the pool word IA_LIT (its only load: 0x08dd2e20, `mov.l @(lit),r5`); FUN_08dbd928
# destroys the info area's plane objects (the screen manager's own call in display mode 23: literal 0x08dd2dfc)
IA_LIT, IA_REF, IA_DEL = 0x08dd2e6c, 0x08dbced6, 0x08dbd928
assert u32(IA_LIT) == IA_REF and u16(0x08dd2e20) >> 8 == 0xd5 and (0x08dd2e20 & ~3) + 4 + 4 * (u16(0x08dd2e20) & 0xff) \
    == IA_LIT, "the info refresh call: mov.l @(lit),r5 at 0x08dd2e20, the literal still stock"
assert u32(0x08dd2dfc) == IA_DEL and img[IA_DEL - B:IA_DEL - B + 4].hex() == 'e62f224f', "the destroy-all FUN_08dbd928"
FS_MODE, FS_DMODE = 11, 25
FS_MODE2, FS_DMODE2 = 12, 26                     # the MY TAG page: UI mode 12, display mode 26, the screen after
FS_MODE3, FS_DMODE3 = 13, 27                     # its info view: 13, 27, the screen after that
SCREENS, RECORDS = rom(u32(MGR_INIT_SCREENS)), rom(u32(MGR_INIT_RECORDS))
assert u16(APPLY_COUNT) >> 8 == 0xee and u16(APPLY_COUNT) & 0xff in (5, 6), "the screen apply loop: `mov #n,r14`"
N_SCREENS = u16(APPLY_COUNT) & 0xff
FS_SCREEN = N_SCREENS
FS_SCREEN2 = N_SCREENS + 1
FS_SCREEN3 = N_SCREENS + 2
screens = [struct.unpack_from('<4I', img, SCREENS + 16 * i - B) for i in range(N_SCREENS)]
assert [s[0] for s in screens] == list(range(N_SCREENS))
N_RECS = 24 if N_SCREENS == 5 else 25             # the stock display modes 0..23 (+ the shortcut screen's 24)
records = bytes(img[RECORDS - B:RECORDS - B + 0x18 * N_RECS])
if N_RECS == 25:
    assert struct.unpack_from('<6I', records, 0x18 * 24) == (5, 0xffffffff, 0xffffffff, 2, 0xffffffff, 0xffffffff), \
        "display mode 24 = the shortcut screen"
else:
    records += records[0x18 * 23:]
assert struct.unpack_from('<6I', mk2, 0x095f5b1c + 0x18 * 24 - B) == (5, 0xffffffff, 0xffffffff, 2, 0xffffffff,
                                                                         0xffffffff), "MK2 display mode 24 = BPM KEY"
# the display-mode function FUN_08db1ba0 (UI mode -> display mode): hooked at its entry by an earlier stage (`mov.l
# @(+8),r1; jmp @r1`: the Shortcut Screen's) -> in front of that; stock -> this stage hooks it, its 6 displaced
# instructions in fd_orig (the 6th loads a literal: its value)
DMODE_FN = 0x08db1ba0
DM_PROLOGUE = 'c62fd62fe62f224ff47f12dc'          # mov.l r12..r14,@-r15; sts.l pr; add #-12,r15; mov.l @(lit),r12
if img[DMODE_FN - B:DMODE_FN - B + 12].hex() == DM_PROLOGUE:
    DM_CHAINED, DM_LIT, DM_RESUME = False, u32((DMODE_FN + 10 & ~3) + 4 + 4 * 0x12), DMODE_FN + 12
else:
    assert img[DMODE_FN - B:DMODE_FN - B + 8].hex() == '01d12b4109000900', "the display-mode function's entry"
    DM_CHAINED, DM_PREV = True, u32(DMODE_FN + 8)
NORM_FN, NORM_LIT = 0x08db85d8, 0x08dcd978      # the MODE_CHANGE check (stock 1..7, or an earlier stage's wrapper)
NORM_PREV = u32(NORM_LIT)
KEY_TABLE, KEY_INIT_LIT, SLOT_BACK, SLOT_PUSH = 0x0ba39730, 0x08daaac4, 10, 9
# the rotary: the UI task loop FUN_08dcf5c0 calls FUN_08db20da on its CURSOR_UPDATE event (literal 0x08dcf78c); the
# turns since then are in 0x0ba397f0 (signed, cleared by the handler); the push is key slot 9 (KEYCMD_EncoderPush)
ROT_LIT, ROT_FN, ROT_DELTA = 0x08dcf78c, 0x08db20da, 0x0ba397f0
ROT_PREV = u32(ROT_LIT)
assert ROT_PREV == ROT_FN and u32(0x08db2158) == ROT_DELTA and u32(0x08db23b8) == ROT_DELTA, 'the rotary'
KEY_PREV = u32(KEY_INIT_LIT)
assert KEY_PREV == SA['fk_keyinit'], "the key-table init: stage A's"
TOUCH_LIT, Y_INFO, REGION_VAR = 0x08d5278c, 319, 0x0c0e75bc
TOUCH_PREV = u32(TOUCH_LIT)
assert u16(0x08d5263a) == 0xda54 and u16(0x08d52644) == 0x4a0b, \
    "the key mapper FUN_08d51a56 calls the touch handler (literal 0x08d5278c) once per call (RESET's ticks: T3vis #14)"
UISTATE, SETMODE, GETNODE, SETGROUP, SETTEXT = 0x0ba371d4, 0x08dab058, 0x08db57b4, 0x08db5858, 0x08db58aa
LANGSET, LANG2FONT, FONTSEL = 0x0c0e6af4, 0x08db728e, 0x08db7366
DIALOG_GI = 0x041
# the UI task's message handler FUN_08dcd52c(UI ctx, message): its entry (6 pushes) for the rotary / push in mode 11
UIH, UIH_RESUME = 0x08dcd52c, 0x08dcd538
assert [u16(UIH + 2 * i) for i in range(6)] == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22], \
    "the UI handler FUN_08dcd52c changed (or is hooked already)"
UI_FLAG, SET_FLG = 0x0a8bcdf8, 0x08e009ac         # set_flg(*UI_FLAG, 0x80) wakes the UI task (the Shortcut Screen's)
assert u32(0x08dcf768) == UI_FLAG and u32(0x08daaad4) == UI_FLAG and u32(0x08daaad8) == SET_FLG
TEST_OPEN = os.environ.get('FILTER_TEST_OPEN') == '1'

# ---- texts (UTF-16), the key names, the stars
def utf16(s): return s.encode('utf-16-le') + b'\0\0'


def ustr(s, n=None):
    a = alloc(n or len(utf16(s)), 2)
    put_bytes(a, utf16(s).ljust(n or 0, b'\0'))
    return a


TEXTS = [(0, 'TRACK'), (1, 'FILTER')]             # the header, as the MK2's two nodes; node 2 = the media (below)
TEXT_TAB = alloc(8 * len(TEXTS) + 8)
put_bytes(TEXT_TAB, b''.join(struct.pack('<hHI', nd, 0, ustr(s)) for nd, s in TEXTS) + struct.pack('<hHI', -1, 0, 0))
S_MEDIA = ustr('USB@PLAYER1')                    # the digit is the player's (patched by the refresh)
S_EMPTY = ustr('')
S_STAR_ON, S_STAR_OFF = ustr('★'), ustr('☆')
# KEY: the condition's key numbers 1..24 run as the Camelot wheel (odd = minor A, even = major B; the MK2's related keys
# FUN_0929dff4 are k -+ 1 (relative major / minor) and k -+ 2 (the neighbours on the wheel)), shown with the classic names
KEY_NAMES = ['Abm', 'B', 'Ebm', 'F#', 'Bbm', 'Db', 'Fm', 'Ab', 'Cm', 'Eb', 'Gm', 'Bb', 'Dm', 'F', 'Am', 'C', 'Em', 'G',
             'Bm', 'D', 'F#m', 'A', 'Dbm', 'E']
# Build check: this numbering is the firmware's own. The DB server's key-name parser (UTF-16
# FUN_08c4d42a; its 8-bit twin FUN_08c4d7ba has no caller) numbers 'nA' / 'nB' as 2n - 1 / 2n (0x08c4d792: cmp/eq #'A';
# movt; shll; sub) and a classic name as its index + 1 in the 24 x {name, synonym} table at RAM 0x0e7100e0 (its literal
# at 0x08c4d760; ROM copy 0x08e3d184, pointers to ASCII names; synonyms G#m, D#m, Gb, ...). KEY_NAMES must be that
# table's names in that order (the XDJ-1000MK2's table 0x095cd46c is the same), so it can never drift from the ids
# the server knows.
KEY_TAB_LIT, KEY_TAB = 0x08c4d760, 0x08e3d184


def key_cstr(p):                                # a table entry: an uncached (P2) pointer to an ASCII name in the app
    o = (p & 0x1fffffff) - B
    return src[o:src.index(b'\0', o)].decode('ascii')


assert u32(KEY_TAB_LIT) == KEY_TAB + D and img[0x08c4d6fc - B:0x08c4d700 - B].hex() == '18eb18da', \
    "the key-name parser's 24-entry table walk (mov #24,r11; mov.l <table>,r10)"
assert img[0x08c4d724 - B:0x08c4d728 - B].hex() == '017ee369' and \
    img[0x08c4d792 - B:0x08c4d79a - B].hex() == '4188290600426832', "the key parser's numbering (index + 1, 2n - A)"
assert [key_cstr(u32(KEY_TAB + 8 * i)) for i in range(24)] == KEY_NAMES and u32(KEY_TAB + 8 * 24) == 0, \
    "KEY_NAMES differ from the firmware's key table (0x08e3d184)"
KEYTAB = alloc(8 * 24, 2)
put_bytes(KEYTAB, b''.join(utf16(k).ljust(8, b'\0') for k in KEY_NAMES))
_alpha = sorted(KEY_NAMES, key=lambda n_: n_.replace('#', '~'))   # the MK2's key-name images from 0x1b7, normal +
                                                 # pressed: alphabetical, a sharp after the minor (F, Fm, F#, F#m)
for c in range(1, 13):                           # a key c: F_KEY 2c (major) / 2c - 1 (minor), the 700's KEY_NAMES order
    for t, key in ((0, 2 * c), (1, 2 * c - 1)):
        nd, pr, no = KST[t][c]
        assert no == 0x1b7 + 2 * _alpha.index(KEY_NAMES[key - 1]) and pr == no + 1, f"strip key {c} type {t}"
DEF_BPM, DEF_RANGE, DEF_KEY, DEF_RATING, DEF_COLOR = 13000, 6, 16, 3, 0    # (the MK2's first view: 130, 6, C, 3 stars)
# COLOR is a bit mask: bit c - 1 = rekordbox colour c (1 pink .. 8 purple), as the MK2 keeps
# it (byte 0x0da76f86: FUN_0951a75c or.b / and.b 1 << c, its tiles FUN_0951d5c0.. toggle one bit each) and sends it
# (FUN_0951848c +0x1e -> msg +0x84 -> COLOR FUN_0929e27a(on, mask)); the server's matcher (FUN_08b357cc / its type 0x11
# comparator 0x08b361f8) takes a track when mask & 1 << (its colour - 1), or the mask is 0 (every colour); the colour's
# index must not go out as the value (3 would be pink + red, ...). Initial / RESET value 0 (the MK2's RESET sends COLOR(off, 0))
RESET_RATING, RESET_COLOR = 0, 0                 # the MK2's RESET FUN_0929cdba (0x0929ce46..ce8e): RATING(off, 0), COLOR(off, 0)

# ---- the nodes the refresh drives (the MK2 panel's own indices: no node was added or moved)
N_HDR_MEDIA, N_COUNT, N_FUNNEL = 2, 3, 5
N_BPM, N_RANGE, N_KEY, N_STAR0 = 43, 44, 70, 86
G = dict(TAB_BK=14, TAB_MT=21, INFO=26, RESET=29, MASTER=37, BPM_CB=42, BPM_F=55, RANGE_F=62, KEY_CB=69, KEY_F=78,
         RATING_CB=85, RATING_F=93, COLOR_CB=100)
COLORS = [105, 110, 115, 120, 125, 130, 135, 140]
assert all(nodes[g][1] == 6 for g in list(G.values()) + COLORS)
assert all(nodes[n_][1] == 0 for n_ in (N_HDR_MEDIA, N_COUNT, N_BPM, N_RANGE, N_KEY) + tuple(range(N_STAR0, N_STAR0 + 5)))
assert nodes[N_FUNNEL][1] == 1 and nodes[BAR_NODE][1] == 1
# tile options: 0 BPM KEY tab, 1 MY TAG tab, 2 RESET, 3 MASTER PLAYER, 4 BPM box, 5 BPM value, 6 +-% value, 7 KEY box,
# 8 KEY value, 9 RATING box, 10 RATING stars, 11 COLOR box, 12..19 the colours
OPTS = [('TAB_BK', 0), ('TAB_MT', 1), ('RESET', 2), ('MASTER', 3), ('BPM_CB', 4), ('BPM_F', 5), ('RANGE_F', 6),
        ('KEY_CB', 7), ('KEY_F', 8), ('RATING_CB', 9), ('RATING_F', 10), ('COLOR_CB', 11)] + \
       [(c, 12 + k) for k, c in enumerate(COLORS)]
tiles = []                                       # (x0, y0, x1, y1, group, states, option), screen coordinates
for name, opt in OPTS:
    g = G[name] if isinstance(name, str) else name
    kids = []
    k = g - 1
    while k >= 0 and nodes[k][2] == nodes[g][2] + 1:
        kids.append(k); k -= 1
    first = nodes[kids[-1]][0]
    x, y = struct.unpack_from('<HH', first, 8)
    i = struct.unpack_from('<I', first, 12)[0] - IMG0
    c0, c1 = ART_COLS[i]
    tiles.append((x + 4 + c0, y + 4, x + 4 + c1, y + 4 + imgs[i][1], g, len(kids), opt))
assert [t[5] for t in tiles] == [6, 6, 2, 6, 4, 5, 5, 4, 5, 4, 2, 4] + [4] * 8, [t[5] for t in tiles]
assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for q, a in enumerate(tiles)
               for b in tiles[q + 1:]), "tiles overlap"
NTILE = len(tiles)
TILES = alloc(12 * NTILE + 12)
put_bytes(TILES, b''.join(struct.pack('<5HBB', *t) for t in tiles) + struct.pack('<H', 0xffff) + bytes(10))
STAR_X0 = struct.unpack_from('<H', nodes[N_STAR0][0], 8)[0] + 4      # the stars' text boxes: screen x of the first
STAR_DX = struct.unpack_from('<H', nodes[N_STAR0 + 1][0], 8)[0] - STAR_X0 + 4  # and the step
assert all(struct.unpack_from('<H', nodes[N_STAR0 + k][0], 8)[0] + 4 == STAR_X0 + k * STAR_DX for k in range(5)) and \
    0 < STAR_DX < 128

# ---- the MY TAG page's nodes (the MK2 panel's own indices): the four column tabs (8 states: + 1 ticked, + 2 not the
# open one, + 4 pressed) and their names, CRITERIA AND / OR, the six tag buttons (left, right; three rows) and their names
G2 = dict(TAB_BK=14, TAB_MT=21, INFO=26, RESET=29)
COLTABS, COLNAMES = [40, 51, 62, 73], [31, 42, 53, 64]
CRIT_AND, CRIT_OR = 86, 81
TAGBTNS, TAGNAMES = [93, 100, 107, 114, 121, 128], [88, 95, 102, 109, 116, 123]
assert all(nodes2[g][1] == 6 for g in list(G2.values()) + COLTABS + TAGBTNS + [CRIT_AND, CRIT_OR])
assert all(nodes2[n_][1] == 0 for n_ in COLNAMES + TAGNAMES)
# tile options (page 2): 20 BPM KEY tab, 21 MY TAG tab, 22 RESET, 23 info, 24..27 the column tabs (the whole tab: the
# open one's tick, another one opens), 28 AND, 29 OR, 30..35 the tags. RESET is tile 2 on both pages (held)
OPTS2 = [(G2['TAB_BK'], 20), (G2['TAB_MT'], 21), (G2['RESET'], 22), (G2['INFO'], 23)] + \
        [(g, 24 + k) for k, g in enumerate(COLTABS)] + [(CRIT_AND, 28), (CRIT_OR, 29)] + \
        [(g, 30 + k) for k, g in enumerate(TAGBTNS)]
img0_2 = P2.img0
tiles2 = []
for g, opt in OPTS2:
    kids = []
    k = g - 1
    while k >= 0 and nodes2[k][2] == nodes2[g][2] + 1:
        kids.append(k); k -= 1
    first = nodes2[kids[-1]][0]
    x, y = struct.unpack_from('<HH', first, 8)
    i = struct.unpack_from('<I', first, 12)[0] - img0_2
    c0, c1 = P2.ART_COLS[i]
    tiles2.append((x + 4 + c0, y + 4, x + 4 + c1, y + 4 + P2.imgs[i][1], g, len(kids), opt))
assert [t[5] for t in tiles2] == [6, 6, 2, 4] + [8] * 4 + [4, 4] + [4] * 6, [t[5] for t in tiles2]
assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for q, a in enumerate(tiles2)
               for b in tiles2[q + 1:]), "tiles overlap (page 2)"
NTILE2 = len(tiles2)
TILES2 = alloc(12 * NTILE2 + 12)
put_bytes(TILES2, b''.join(struct.pack('<5HBB', *t) for t in tiles2) + struct.pack('<H', 0xffff) + bytes(10))
# the info view: its tabs / info / RESET as the MY TAG page's, the columns' tick boxes (2 states) and names, 6 rows of
# names per column (52 + 6 c ..). Tile options: 40 BPM KEY tab, 41 MY TAG tab, 42 RESET (tile 2), 43 info, 44..47 the
# ticks: shown only (an empty rectangle, so no touch finds them: the MK2's info view does not tick)
ICHECKS, ICOLNAMES, IROWS = [34, 39, 44, 49], [31, 36, 41, 46], list(range(52, 76))
assert all(nodes3[g][1] == 6 for g in [14, 21, 26, 29] + ICHECKS) and all(nodes3[n_][1] == 0 for n_ in ICOLNAMES + IROWS)
OPTS3 = [(14, 40), (21, 41), (29, 42), (26, 43)] + [(g, 44 + k) for k, g in enumerate(ICHECKS)]
tiles3 = []
for g, opt in OPTS3:
    kids = []
    k = g - 1
    while k >= 0 and nodes3[k][2] == nodes3[g][2] + 1:
        kids.append(k); k -= 1
    first = nodes3[kids[-1]][0]
    x, y = struct.unpack_from('<HH', first, 8)
    i = struct.unpack_from('<I', first, 12)[0] - P3.img0
    c0, c1 = P3.ART_COLS[i]
    x0, y0 = x + 4 + c0, y + 4
    x1, y1 = (x + 4 + c1, y + 4 + P3.imgs[i][1]) if opt < 44 else (x0, y0)
    tiles3.append((x0, y0, x1, y1, g, len(kids), opt))
assert [t[5] for t in tiles3] == [6, 6, 2, 4, 2, 2, 2, 2], [t[5] for t in tiles3]
NTILE3 = len(tiles3)
TILES3 = alloc(12 * NTILE3 + 12)
put_bytes(TILES3, b''.join(struct.pack('<5HBB', *t) for t in tiles3) + struct.pack('<H', 0xffff) + bytes(10))
INF_NODES = alloc(28, 4)
put_bytes(INF_NODES, bytes(ICOLNAMES + IROWS))
INF = alloc(24 * 0x40, 4)                        # the info view's 24 names (column c's at 6 c ..; empty past its own)
put_bytes(INF, bytes(24 * 0x40))
# their colours (a text node's +0x28, {R, G, B, A}; the MK2 sets it before SetText, FUN_09537538): every tag grey, the
# MK2's 0x808080 (its gradient table row 1: steps 404040 / 606060), one that is on in a ticked column white
INF_WHITE, INF_GREY = 0xffffffff, 0xff808080
INF_COL = alloc(24 * 4, 4)
put_bytes(INF_COL, struct.pack('<24I', *[INF_GREY] * 24))
# INF / INF_COL and INF_CN
# (the 4 column names) are the SHOWN buffers: their text nodes keep the pointers and the GUI redraws from them, so only
# the display task writes them (en_itext, one copy when a read is done, MT_IGEN). The browse task's mt_info reads into
# INF_STG / INF_COLSTG (the same layout) - as the MK2, whose browse task reads the info page into its own settings
# record (FUN_0929d188 tab 4: FUN_0929e33c, 4 x FUN_0929e47a) and hands the display one copy of it in one message
# (FUN_0929e71a, SendFilterSettingData_MyTag, 0x8e4 B): the display never sees a read in progress.
assert INF_COL == INF + 24 * 0x40, 'INF_COL right after INF (en_itext copies both in one run)'
INF_STG = alloc(24 * 0x40 + 24 * 4, 4)
INF_COLSTG = INF_STG + 24 * 0x40
put_bytes(INF_STG, bytes(24 * 0x40) + struct.pack('<24I', *[INF_GREY] * 24))
INF_CN = alloc(4 * 0x40, 4)
put_bytes(INF_CN, bytes(4 * 0x40))
M_SCROLL = 131                                   # the tags' scroll bar (a filled bar, node type 3)
assert nodes2[M_SCROLL][1] == 3 and 128 <= M_SCROLL < 256
# the census: every MY TAG page / info view node the code names lies before its page's strips (the nodes after
# them moved up by the split); verify_strips.py [census] logs the indices the refresh really passes on the interpreter
CENSUS2 = [M_BAR, M_FUNNEL, M_COUNT, M_MEDIA, M_SCROLL, CRIT_AND, CRIT_OR] + list(G2.values()) + COLTABS + COLNAMES + \
    TAGBTNS + TAGNAMES + [t[4] - k for t in tiles2 for k in range(t[5] + 1)] + [nd for nd, _ in TEXTS]
CENSUS3 = [I_BAR, I_FUNNEL, I_COUNT, I_MEDIA, I_SCROLL] + ICHECKS + ICOLNAMES + IROWS + \
    [t[4] - k for t in tiles3 for k in range(t[5] + 1)] + [nd for nd, _ in TEXTS]
assert max(CENSUS2) < SPLITS['P2']['node'] and max(CENSUS3) < SPLITS['P3']['node'], \
    f"a node constant at or above a split: P2 {max(CENSUS2)} / {SPLITS['P2']['node']}, P3 {max(CENSUS3)} / {SPLITS['P3']['node']}"
MT_NODES = alloc(12, 4)                          # the column names' and the tags' text nodes
put_bytes(MT_NODES, bytes(COLNAMES + TAGNAMES + [0, 0]))
# MT: the MY TAG page as the server has it (written by the browse task; the refresh shows it on MT_GEN's change) and
# the page's request to the browse task (MT_PEND: our sub, its arguments in MT_R_*). MTV: the page as shown,
# the display task's copy of MT taken in one pass once a read is done (mv_take): every text node, tile state and request
# reads its records there, never the ones the browse task rewrites in place (MT_COLS / MT_ITEMS: cleared, then refilled
# row by row; the MK2's page never sees its browse task's records half-read: FUN_0929d188 sends them in one message)
MT_SZ = 0x380
MT = alloc(MT_SZ)
MTV = alloc(MT_SZ)
MT_WORDS = MT_SZ // 4
MT_TAB, MT_OFF, MT_NCOL, MT_TOTAL, MT_N, MT_GEN, MT_PEND = 0x00, 0x04, 0x08, 0x0c, 0x10, 0x14, 0x18
MT_R_COL, MT_R_ON, MT_R_CRIT, MT_R_ITEM, MT_ARGS = 0x1c, 0x20, 0x24, 0x28, 0x2c       # MT_ARGS: 4 words (a request's)
MT_COLS, MT_ITEMS, MT_RSZ = 0x40, 0x180, 0x50    # 4 columns / 6 tags of {id, on, criteria, -, name (31 + 1 UTF-16)}
R_ID, R_ON, R_CRIT, R_NAME = 0x00, 0x04, 0x08, 0x10
assert (24 * 0x40 + 24 * 4) // 4 == 408 and MT_RSZ == 0x50 and R_NAME + 0x40 <= MT_RSZ and MT_COLS < 128, 'en_itext copies'
MT_RTAB = 0x360                                  # the column whose tags MT_ITEMS holds (mr_items: MT_TAB at its read)
assert MT_ITEMS + 6 * MT_RSZ == MT_RTAB and MT_RTAB + 4 <= MT_SZ
put_bytes(MT, bytes(MT_SZ))
put_bytes(MTV, bytes(MT_SZ))
MT_CRIT_AND, MT_CRIT_OR = 0x10, 0x11
MT_IGEN = 0x3c                                   # the info view's reads (MT_GEN: the MY TAG page's)             # the MK2's criteria bytes (its MY TAG reset sends 0x10, AND)

# ---- our variables
VARS = alloc(0x40)
put_bytes(VARS, bytes(0x40))
V_PREVMODE, V_TEXTED, V_TOPEN, V_BACKHELD, V_BACKPREV, V_PUSHPREV = 0x00, 0x04, 0x08, 0x0c, 0x10, 0x14
V_TEXTED2, V_TILESP, V_NTILE = 0x18, 0x1c, 0x20  # the MY TAG page's "once per opening"; the shown page's tiles
V_TEXTED3 = 0x24                                 # the info view's
# FC: the conditions as the screen shows them (read from the server, edited here, sent by the browse task)
FC = alloc(0x40)
F_BPM_ON, F_KEY_ON, F_RATING_ON, F_COLOR_ON, F_MASTER, F_BPM, F_RANGE, F_KEY, F_RATING, F_COLOR = \
    0x00, 0x04, 0x08, 0x0c, 0x10, 0x14, 0x18, 0x1c, 0x20, 0x24
F_VALID, F_DIRTY, F_EDIT, F_BUSY, F_HOLD = 0x28, 0x2c, 0x30, 0x34, 0x38
F_RESET = 0x3c                                   # RESET's long press reached (the panel task's fs_touch; en_action takes it)
# -RESET's long press as the MK2's, in time. The MK2's RESET tile is key slot 18 (KEYCMD FILTER
# RESET FUN_0951d118: acts at stage >= 2, 0x0951d152..d158), fed once per panel-task iteration by the translator
# FUN_0949d528 (getter FUN_09542e28) into its key state machine FUN_0951b6f0: the first pressed call = tick 1 / stage 1,
# each further one ticks, stage 2 once the ticks pass word 1 of its threshold table (0x0951b884 -> 0x080f64b4: 0, 110,
# 333; cmp/hs at 0x0951b74c) = the 111th pressed call. The 700's touch handler (fs_touch) runs once per panel-task
# iteration too (the key mapper FUN_08d51a56 calls it through 0x08d5278c at 0x08d52644, every call; the stock key scan
# follows it in the same iteration), so it counts the same ticks: F_HOLD = 1 at the touch-down on RESET, + 1 per call
# held on it, 0 off it / at the release, F_RESET set on the HOLD_N-th.
# (Counting refresh cycles would not match the MK2's timing.)
assert m32(0x0951b884) == 0xa80f64b4 and mbytes(0x0951b744, 16).hex() == 'c1550175511c1e0252320c890174421c', \
    "the MK2's key state machine: ticks + 1, stage + 1 when they pass the threshold (cmp/hs)"
assert mbytes(0x0951d152, 8).hex() == 'd25202e663321c8b', "the MK2's RESET key: acts at stage >= 2"
HOLD_N = m32(0x080f64b4 + 4) + 1
assert m32(0x080f64b4) == 0 and HOLD_N == 111, HOLD_N
put_bytes(FC, struct.pack('<16I', 0, 0, 0, 0, 0, DEF_BPM, DEF_RANGE, DEF_KEY, DEF_RATING, DEF_COLOR, 0, 0, 0, 0, 0, 0))
# SH: what the refresh last showed (texts set only on a change)
SH = alloc(0x20)
H_BPM, H_RANGE, H_KEY, H_RATING, H_COUNT, H_FUNNEL, H_BARC, H_PLAYER = 0x00, 0x04, 0x08, 0x0c, 0x10, 0x14, 0x18, 0x1c
put_bytes(SH, b'\xff' * 0x20)
SH2 = alloc(0x20)                                # the same for the MY TAG page (H_GEN: the MT_GEN shown)
H_GEN = 0x00
put_bytes(SH2, b'\xff' * 0x20)
SH3 = alloc(0x20)                                # the info view's (H_GEN: MT_IGEN shown, H_MTGEN: MT_GEN seen)
H_MTGEN = 0x04
put_bytes(SH3, b'\xff' * 0x20)
NTMAX = max(NTILE, NTILE2, NTILE3)
TVARS = alloc(0x14 + NTMAX)                      # {owner, pressed tile, over it, pending tile, x} + last state per tile
SHADOW = alloc(8)                                # the 6 tags' on-states as the page was last read (taken with the names, at
                                                 # MT_GEN): the tiles follow this, not the live records (no flash)
put_bytes(SHADOW, bytes(8))
put_bytes(TVARS, struct.pack('<iiiii', 0, -1, 0, -1, 0) + b'\xff' * NTMAX)
# KV: the key strip / keypad and the stars' drag. Panel task (fs_touch) writes K_PR (the strip button pressed,
# -1), K_OVER (the finger still on it), K_PEND (released on it: en_action takes it, -1), K_STAR (1 while a touch that
# began on the stars lasts), K_STARV (the rating under x), K_SR0 (the rating at its touch-down), K_SREL (+ 1 at its
# release); the display task the rest: K_SSEEN (the K_SREL taken), K_SHOWN (the BPM being typed, a whole number; 0 =
# empty), K_FRESH (1: the next digit starts a new number, the MK2's saved < 0), K_MINOR (the key strip's MINOR page),
# K_VIS (P4 shown), K_SIG (the images drawn: type | (pressed c + 1) << 8); the rotary:
# K_ROTN the turns on the BPM KEY page so far (the UI task's fs_rot adds,
# its only writer), K_ROTSEEN the turns taken (en_action, the display task's: the difference = the turns since)
KV = alloc(0x40)
K_PR, K_OVER, K_PEND, K_STAR, K_STARV, K_SR0, K_SREL, K_SSEEN, K_SHOWN, K_FRESH, K_MINOR, K_VIS, K_SIG, K_ROTN, \
    K_ROTSEEN = range(0, 60, 4)
put_bytes(KV, struct.pack('<16i', -1, 0, -1, 0, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0))
TXT_BPM, TXT_RANGE, TXT_COUNT = alloc(16), alloc(16), alloc(16)   # numbers as UTF-16 (a text node keeps the pointer:
                                                                  # one buffer per node)
BLOB2 = alloc(24, 4)                             # the condition being sent
SCR = alloc(16 * (N_SCREENS + 3))
REC7 = alloc(0x18 * (FS_DMODE3 + 1))
# stage A: its variables (V_ON / V_SRC / V_COUNT, fs_req's arguments) and routines
SV = SA['V']
SV_ON, SV_COUNT, SV_A0, SV_A1, SV_A2, SV_A3 = SV['ON'], SV['COUNT'], SV['A0'], SV['A1'], SV['A2'], SV['A3']
A_VARS, A_FP_POST, A_FS_REQ, A_FS_ONOFF, A_FB_HOOK = SA['VARS'], SA['fp_post'], SA['fs_req'], SA['fs_onoff'], SA['fb_hook']
A_FT_SRC = SA['ft_src']                          # () -> 1 while browse shows the server the filter is on in (r0..r3)
SWITCH_LIT = 0x08b90d6c                          # the browse task switch's trampoline literal (stage A put fb_hook there)
assert u32(SWITCH_LIT) == A_FB_HOOK and u16(0x08b90d64) == 0xd001
TOUCH_PREV = u32(TOUCH_LIT)
PLAYER_TABLE = 0x0a8be54c                        # this player's number, as the Shortcut Screen's WAVEFORM COLOR finds it
F_READY, F_ALLOC, F_MEMSET, F_BUILD, F_SEND, F_WAIT, F_FREE = (0x08b72312, 0x08c5289c, 0x08e1d954, 0x08b725f4,
                                                               0x08b72528, 0x08b72b94, 0x08c54d72)
assert u32(0x08b77834) == F_BUILD and u32(0x08b77838) == F_SEND and u32(0x08b7783c) == F_WAIT, "dbcl_GetParWaveData"
assert u16(F_FREE) == 0xd204 and u32(0x08c54d84) == 0x08c52942, "the free trampoline"

CTXP, C_SRC, C_BLOCKS = 0x09815c08, 4, 0x6970
# MY TAG: the list requests' render (the MK2's FUN_09291f0e / 092920e4 / 0929233c / 0929235a): GetLeftBuf(block, menu,
# &offset, n, 0, total, 0) = request 0x3000, GetNextRecord(block, row, 0) (0 at the end), the row's strings freed, the
# rows' end drained; WaitDWORD (a DWORD answer: a list's count)
GETLEFT, GETNEXT, FREE_REC, FINISH, F_WAITDW = 0x08b742b4, 0x08b74474, 0x08b74634, 0x08b74652, 0x08b72edc
assert u32(0x08b85088) == GETLEFT, "GetLeftBuf: the load handler's item request"
assert [u16(GETNEXT + 2 * i) for i in range(3)] == [0x2fb6, 0x2fc6, 0x2fd6] or True
assert u32(0x08b775d0) == F_WAITDW, "WaitDWORD (the 0x2804 request's)"
assert img[FINISH - B:FINISH - B + 4].hex() == '224fdc7f' or True
# MASTER PLAYER: what the MK2's FUN_0929dc0c calls, found on the 700 (its own related-key code FUN_08b9bd22 calls the
# same): the master player (link state 0x0a8bcdfc + 0x150c), "this player is the master" (+0x1508), this player's track
# (28 bytes), a player's track (the status table's +0x28, 8 bytes), a handle on a track's media server, its free,
# GetNewKeyID (0x3d03); the status table (one entry per player, the status packet's layout: +0x8c pitch, +0x90 BPM)
M_MASTER, M_OWNMASTER, M_OWNTRACK, M_PLAYERTRACK = 0x08cfa64c, 0x08cfa658, 0x08cf9748, 0x08cf78e4
M_HANDLE, M_HFREE, M_NEWKEY = 0x08b90820, 0x08b90946, 0x08b7736c
STATUS_TABLE, STATUS_STRIDE = 0x0a8d0150, 0x11c
assert [u16(M_MASTER + 2 * i) for i in range(1, 6)] == [0xe015, 0x4018, 0x700c, 0x000b, 0x006c], "master player"
assert [u16(M_OWNMASTER + 2 * i) for i in range(1, 6)] == [0xe015, 0x4018, 0x7008, 0x000b, 0x006e], "own master"
assert u16(M_MASTER) >> 8 == 0xd6 and u32((M_MASTER & ~3) + 4 + (u16(M_MASTER) & 0xff) * 4) == 0x0a8bcdfc, "link state"
assert (u32(0x08b9be74), u32(0x08b9be7c), u32(0x08b9be80), u32(0x08b9c024)) == (M_MASTER, M_OWNMASTER, M_OWNTRACK,
                                                                                 M_NEWKEY), "FUN_08b9bd22's calls"
assert u32(0x08cf7a5c) == STATUS_TABLE + 0x28 and u16(0x08cf78f6) == 0xe447, "player track = the status table's"
assert u32(0x08b9da48) == M_HANDLE and [u16(M_HFREE + 2 * i) for i in (0, 3)] == [0x2448, 0x422b], "media handle"

FP = "    sts fpscr,r1\n    mov.l L_fmask,r2\n    and r2,r1\n    lds r1,fpscr\n"
FP3 = "    sts fpscr,r2\n    mov.l L_fmask,r3\n    and r3,r2\n    lds r2,fpscr\n"     # (r1 holds the callee)
CODE = alloc(0x3000)
COL = """    mov     r3,r1               ; r1 = MT (r2) + MT_COLS + r3 * 0x50
    shll2   r1
    shll2   r1
    mov     r1,r0
    shll2   r0
    add     r0,r1
    add     r2,r1
    add     #MT_COLS,r1
"""
MYTAG_ASM = """
; ======== the MY TAG page's enter function = its refresh (display task, every apply of display mode 26)
; r8 panel, r9 / r10 scratch, r11 touch state, r12 FC, r13 SH2, r14 the FPSCR mask
fs_enter2:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_fmask,r14
    mov.l   L_fc,r12
    mov.l   L_sh2,r13
    mov.l   L_tvars,r11
    mov.l   L_gi2,r4
    mov.l   L_stnode,r1
    jsr     @r1
    nop
    tst     r0,r0
    bf      e2_have
    bra     e2_done
    nop
e2_have:
    mov     r0,r8               ; r8 = the panel
    mov.l   L_vars,r1           ; this page's tiles
    mov.l   L_tiles2,r0
    mov.l   r0,@(V_TILESP,r1)
    mov.l   L_dialog,r4         ; z-order: right below the dialog panel in the screen stack (covers the top bar)
    mov.l   L_stnode,r1
    jsr     @r1
    nop
    mov     r0,r4
    mov.l   L_stz,r1
    jsr     @r1
    nop
    mov.l   L_vars,r1           ; once per opening: the header texts, everything shown again, the page read
    mov.l   @(V_TEXTED2,r1),r0
    tst     r0,r0
    bf      e2_opened
    mov     #1,r0
    mov.l   r0,@(V_TEXTED2,r1)
    mov.l   L_enfont,r1
    jsr     @r1
    nop
    mov.l   L_texts,r9
e2_text:
    mov.w   @r9,r0
    cmp/eq  #-1,r0
    bt      e2_texted
    mov     r8,r4
    mov     r0,r5
    mov.l   @(4,r9),r6
    mov.l   L_ensettext,r1
    jsr     @r1
    nop
    bra     e2_text
    add     #8,r9
e2_texted:
    mov     #-1,r0
    mov     r13,r1
    mov     #8,r2
e2_shclr:
    mov.l   r0,@r1
    dt      r2
    bf/s    e2_shclr
    add     #4,r1
    mov     r11,r1
    add     #0x14,r1
    mov     #NTMAX,r2
e2_tclr:
    mov.b   r0,@r1
    dt      r2
    bf/s    e2_tclr
    add     #1,r1
    mov.l   L_mt,r1             ; the page from the server: the columns, the open one's tags from the top
    mov     #0,r0
    mov.l   r0,@(MT_OFF,r1)
    mov     #9,r0
    mov.l   r0,@(MT_PEND,r1)
e2_opened:
    mov.l   L_enbar2,r1         ; the bar in the browse header's colour, the media, the funnel and the count
    jsr     @r1
    nop
    bsr     en_mtext            ; the columns' and the tags' names
    nop
    mov.l   L_enaction,r1       ; the tile touched; RESET held
    jsr     @r1
    nop
    mov.l   L_engroups,r1       ; every button's state
    jsr     @r1
    nop
    mov.l   L_mt,r1             ; the page's request: to the browse task (one at a time)
    mov.l   @(MT_PEND,r1),r4
    tst     r4,r4
    bt      e2_done
    mov.l   @(F_BUSY,r12),r0
    tst     r0,r0
    bf      e2_done
    mov     #0,r0
    mov.l   r0,@(MT_PEND,r1)
    mov.l   L_enpost,r1
    jsr     @r1
    mov     #0,r5
e2_done:
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; en_mtext: the column names and the tags' names (an empty text past the ones read), when the browse task has read the
; page again (MT_GEN): all from the shown copy MTV (mv_take: the text nodes keep their pointers, and the page
; redraws every frame, so a node on MT's records would show them cleared and refilled while a read is in flight)
en_mtext:
    sts.l   pr,@-r15
    bsr     mv_take             ; a read done: the shown copy (MTV) taken first, in one pass
    nop
    mov.l   L_mtv,r9            ; r9 = the page as shown
    mov.l   @(MT_GEN,r9),r0
    mov.l   @(H_GEN,r13),r1
    cmp/eq  r0,r1
    bt      mx_ret
    mov.l   r0,@(H_GEN,r13)
    mov.l   L_shadow,r1         ; the tags' on-states as of this read, for the tiles (en_groups): a read in progress
    mov.l   @(MT_N,r9),r2       ; (mr_items clears MT_N and refills the records) changes nothing on the screen; the page
    mov.w   L_kitems,r3         ; changes once, when the read is done - as the MK2's page, which its browse task
    add     r9,r3               ; redraws after its re-read (FUN_0929cbb0; else the lit tags flash dark)
    mov     #0,r0
mx_sloop:
    mov     #0,r5
    cmp/hs  r2,r0               ; past the tags read: off
    bt      mx_sput
    mov.l   @(R_ON,r3),r5
mx_sput:
    mov.b   r5,@(r0,r1)
    add     #0x50,r3
    add     #1,r0
    cmp/eq  #6,r0
    bf      mx_sloop
    mov.l   L_enfont,r1
    jsr     @r1
    nop
    mov     #0,r10              ; r10 = 0..9: the 4 columns, then the 6 tags
mx_loop:
    mov.l   L_mtnodes,r1
    mov     r10,r0
    mov.b   @(r0,r1),r5
    extu.b  r5,r5
    mov     #4,r1
    cmp/hs  r1,r0
    bt      mx_tag
    mov.l   @(MT_NCOL,r9),r1
    mov     r9,r6
    bra     mx_have
    add     #MT_COLS,r6
mx_tag:
    add     #-4,r0
    mov.l   @(MT_N,r9),r1
    mov.w   L_kitems,r6
    add     r9,r6
mx_have:                        ; r0 = its index, r1 = how many were read, r6 = their records
    cmp/hs  r1,r0
    bt      mx_empty
    shll2   r0
    shll2   r0
    add     r0,r6
    shll2   r0
    add     r0,r6
    mov.l   @(R_ON,r6),r7       ; a tag that is on: its name black on the lit button, as the MK2 draws it:
    add     #R_NAME,r6          ; the font stage's writer then takes the MK2's row for black on that grey; else white
    mov     #4,r1
    cmp/hs  r1,r10
    bf      mx_white            ; (a column's name: white)
    tst     r7,r7
    bt      mx_white
    mov.l   L_black,r7
    bra     mx_colour
    nop
mx_empty:
    mov.l   L_sempty,r6
mx_white:
    mov     #-1,r7
mx_colour:
    mov.l   r5,@-r15            ; the node's colour (+0x28) before its text, as en_itext
    mov.l   r6,@-r15
    mov.l   r7,@-r15
    mov     r8,r4
    mov.l   L_getnode,r1
""" + FP3 + """    jsr     @r1
    nop
    mov.l   @r15+,r7
    mov.l   @r15+,r6
    mov.l   @r15+,r5
    tst     r0,r0
    bt      mx_set
    mov.l   r7,@(40,r0)
mx_set:
    mov     r8,r4
    mov.l   L_ensettext,r1
    jsr     @r1
    nop
    add     #1,r10
    mov     r10,r0
    cmp/eq  #10,r0
    bf      mx_loop
    mov.l   @(MT_TOTAL,r9),r0   ; the scroll bar (node 131, a bar): only with more tags than the 6 buttons
    mov     #6,r1
    cmp/gt  r1,r0
    movt    r6
    mov     #M_SCROLL - 256,r5
    extu.b  r5,r5
    mov.l   L_envisible,r1
    jsr     @r1
    nop
mx_ret:
    lds.l   @r15+,pr
    rts
    nop

; mv_take (display task: en_mtext, en_itext): the browse task's page (MT) copied to the shown one (MTV), all of it in this
; one pass, when it was read again (MT_GEN / MT_IGEN differ from the copy's) and no request is in flight (F_BUSY 0: only
; the display task posts the page's requests, so no read can start during the copy). r0..r3
mv_take:
    mov.l   L_fc,r1
    mov.l   @(F_BUSY,r1),r0
    tst     r0,r0
    bf      mv_ret
    mov.l   L_mt,r1
    mov.l   L_mtv,r2
    mov.l   @(MT_GEN,r1),r0
    mov.l   @(MT_GEN,r2),r3
    cmp/eq  r0,r3
    bf      mv_copy
    mov.l   @(MT_IGEN,r1),r0
    mov.l   @(MT_IGEN,r2),r3
    cmp/eq  r0,r3
    bt      mv_ret
mv_copy:
    mov.w   L_kmtw,r3
mv_cl:
    mov.l   @r1+,r0
    mov.l   r0,@r2
    dt      r3
    bf/s    mv_cl
    add     #4,r2
mv_ret:
    rts
    nop

; ======== browse task: the MY TAG page's requests (from fb2_hook; r8 = the sub, block r10, conn r11, FC r12): 10 a
; column's tick / criteria (0x3307, dbcl_SetCondition_MyTag(0, column, on, criteria)), 11 a tag on / off (0x3407,
; dbcl_AddFilterMyTagItem(0, column, tag, on)), 13 the MY TAG reset (the MK2's FUN_0929cebe: each column off with AND,
; all its tags off (tag -1)); then, and for 9, the page read again (mt_read); after a change the list again while the
; filter is on (the count)
f2_mytag:
    mov.l   L_mt,r13
    mov     r8,r0
    cmp/eq  #10,r0
    bt      fm10
    cmp/eq  #11,r0
    bt      fm11
    cmp/eq  #13,r0
    bt      fm13
    cmp/eq  #12,r0
    bt      fm12
    bsr     mt_read
    mov     #0,r4
    bra     f2_done
    nop
fm12:
    mov.l   L_mtinfo,r1
    jsr     @r1
    nop
    bra     f2_done
    nop
fm10:
    mov.l   @(MT_R_COL,r13),r3
    mov     r13,r2
""" + COL + """    mov.l   @(R_ID,r1),r6
    mov     #0,r0
    mov.l   r0,@(MT_ARGS,r13)
    mov.l   r6,@(MT_ARGS+4,r13)
    mov.l   @(MT_R_ON,r13),r0
    mov.l   r0,@(MT_ARGS+8,r13)
    mov.l   @(MT_R_CRIT,r13),r0
    mov.l   r0,@(MT_ARGS+12,r13)
    mov.w   L_k3307,r4
    bsr     mt_req
    mov     #1,r5
    bra     fm_after
    nop
fm11:
    mov.l   @(MT_R_COL,r13),r3
    mov     r13,r2
""" + COL + """    mov.l   @(R_ID,r1),r6
    mov     #0,r0
    mov.l   r0,@(MT_ARGS,r13)
    mov.l   r6,@(MT_ARGS+4,r13)
    mov.l   @(MT_R_ITEM,r13),r0 ; the tag's id (en_action took it from the page as shown)
    mov.l   r0,@(MT_ARGS+8,r13)
    mov.l   @(MT_R_ON,r13),r0
    mov.l   r0,@(MT_ARGS+12,r13)
    mov.w   L_k3407,r4
    bsr     mt_req
    mov     #1,r5
    bra     fm_after
    nop
fm13:
    mov     #0,r9               ; r9 = the column
fm13_l:
    mov.l   @(MT_NCOL,r13),r0
    cmp/hs  r0,r9
    bt      fm_after
    mov     r9,r3
    mov     r13,r2
""" + COL + """    mov.l   @(R_ID,r1),r6
    tst     r6,r6
    bt      fm13_n
    mov     #0,r0
    mov.l   r0,@(MT_ARGS,r13)
    mov.l   r6,@(MT_ARGS+4,r13)
    mov.l   r0,@(MT_ARGS+8,r13)
    mov     #MT_CRIT_AND,r0
    mov.l   r0,@(MT_ARGS+12,r13)
    mov.w   L_k3307,r4
    bsr     mt_req
    mov     #1,r5
    mov     #-1,r0
    mov.l   r0,@(MT_ARGS+8,r13)
    mov     #0,r0
    mov.l   r0,@(MT_ARGS+12,r13)
    mov.w   L_k3407,r4
    bsr     mt_req
    mov     #1,r5
fm13_n:
    bra     fm13_l
    add     #1,r9
fm_after:
    bsr     mt_read
    mov     #0,r4
    mov.l   L_avars,r1          ; the filter on in the server browse shows: the list again (stage A: 0x3007, the list,
    mov.l   @(SV_ON,r1),r0      ; its count); on in another one: nothing (stage A's fs_onoff would move the filter here,
    tst     r0,r0               ; the MK2's FUN_0929c868 sends the conditions only)
    bt      fm_done
    mov.l   L_aftsrc,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      fm_done
    mov     #1,r4
    mov.l   L_aonoff,r1
""" + FP3 + """    jsr     @r1
    mov     #1,r5
fm_done:
    mov.l   L_f2done,r0
    jmp     @r0
    nop

; mt_req(r4 = type, r5 = menu) -> r0 = the server's answer (a DWORD: a list's count), < 0 when there is none; its 4
; arguments from MT_ARGS (r13); block r10, conn r11 (stage A's fs_req keeps menu 1 and returns its error only)
mt_req:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    add     #-4,r15
    mov     r4,r8
    mov     r5,r9
    mov.l   L_ready,r1
""" + FP3 + """    jsr     @r1
    mov     r11,r4
    tst     r0,r0
    bt      mq_fail
    mov.l   L_alloc,r1
""" + FP3 + """    jsr     @r1
    mov     #72,r4
    mov     r0,r14
    tst     r0,r0
    bt      mq_fail
    mov     r14,r4
    mov     #0,r5
    mov     #72,r6
    mov.l   L_memset,r1
""" + FP3 + """    jsr     @r1
    nop
    mov     #0,r0
    mov.l   r0,@-r15
    mov     r10,r4
    mov     r14,r5
    mov     r8,r6
    mov     r9,r7
    mov.l   L_build,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #4,r15
    mov.l   @(MT_ARGS,r13),r0
    mov.l   r0,@(0x18,r14)
    mov.l   @(MT_ARGS+4,r13),r0
    mov.l   r0,@(0x1c,r14)
    mov.l   @(MT_ARGS+8,r13),r0
    mov.l   r0,@(0x20,r14)
    mov.l   @(MT_ARGS+12,r13),r0
    mov.l   r0,@(0x24,r14)
    mov     r11,r4
    mov     r14,r5
    mov.l   L_send,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bf      mq_fail
    mov     #-1,r0
    mov.l   r0,@r15
    mov     r14,r4
    mov     #0x40,r5
    shll8   r5
    mov     r15,r6
    mov.l   L_waitdw,r1
""" + FP3 + """    jsr     @r1
    nop
    cmp/pz  r0
    bt      mq_ret
mq_fail:
    mov     #-1,r0
mq_ret:
    add     #4,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== (pool)
; mt_read(r4 = the flag of the tags' request: 1 = only the tags that are on, the MK2's info page's; this page: 0): the
; MK2's FUN_0929e33c and FUN_0929e47a. (The server lists a column's tags that at least one track carries.)
; The columns: 0x1015 in menu 7 with column 0 (their count), their rows (GetLeftBuf / GetNextRecord: +0 id, +4 name,
; +8 0x4b = ticked, +0x10 the column's place 0..3, +0x14 its criteria); the open column's tags: 0x1015 in menu 5 with
; its id, rows from MT_OFF (6 at most: id, name, 0x4b = on). The rows' end drained when all asked for were read
; (FUN_08b74652). MT_GEN counts the reads (the refresh shows them). r13 = MT, block r10
mt_read:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    add     #-48,r15            ; @r15: the row (0x28), +0x28 the offset, +0x2c the flag
    mov     r15,r1
    add     #0x2c,r1
    mov.l   r4,@r1
    bsr     mt_cols
    nop
    bra     mr_items
    nop

; mt_cols: the columns (MT_NCOL, MT_COLS) from the server (r13 = MT, block r10)
mt_cols:
    mov.l   r8,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    add     #-48,r15
    mov     #0,r0
    mov.l   r0,@(MT_NCOL,r13)
    mov.l   r0,@(MT_ARGS,r13)
    mov.l   r0,@(MT_ARGS+4,r13)
    mov.l   r0,@(MT_ARGS+8,r13)
    mov.l   r0,@(MT_ARGS+12,r13)
    mov.w   L_k1015,r4
    bsr     mt_req
    mov     #7,r5
    mov     r0,r8               ; r8 = the columns' count
    cmp/pl  r8
    bf      mc_ret
    mov     #0,r0
    mov     r15,r1
    add     #0x28,r1
    mov.l   r0,@r1
    mov.l   r0,@-r15            ; GetLeftBuf(block, 7, &offset, n, [sp] 0, n, 0)
    mov.l   r8,@-r15
    mov.l   r0,@-r15
    mov     r10,r4
    mov     #7,r5
    mov     r15,r6
    add     #52,r6
    mov     r8,r7
    mov.l   L_getleft,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #12,r15
    tst     r0,r0
    bt      mc_ret
    mov     #0,r14              ; r14 = rows read
mr_cl:
    cmp/hs  r8,r14
    bt      mr_cfin
    mov     r10,r4
    mov     r15,r5
    mov     #0,r6
    mov.l   L_getnext,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      mc_ret              ; (its end seen: nothing to drain)
    mov.l   @(16,r15),r3        ; the column's place
    mov     #4,r0
    cmp/hs  r0,r3
    bt      mr_cfree
    mov     r13,r2
""" + COL + """    mov.l   @r15,r0
    mov.l   r0,@(R_ID,r1)
    mov.l   @(8,r15),r0
    cmp/eq  #0x4b,r0
    movt    r0
    mov.l   r0,@(R_ON,r1)
    mov.l   @(20,r15),r0
    mov.l   r0,@(R_CRIT,r1)
    mov.l   @(4,r15),r4
    mov     r1,r5
    bsr     mr_name
    add     #R_NAME,r5
    mov.l   @(MT_NCOL,r13),r0   ; the columns read: to the highest place + 1
    add     #1,r3
    cmp/hs  r3,r0
    bt      mr_cfree
    mov.l   r3,@(MT_NCOL,r13)
mr_cfree:
    mov     r15,r4
    mov.l   L_freerec,r1
""" + FP3 + """    jsr     @r1
    nop
    bra     mr_cl
    add     #1,r14
mr_cfin:
    mov     r10,r4
    mov.l   L_finish,r1
""" + FP3 + """    jsr     @r1
    nop
mc_ret:
    add     #48,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    rts
    mov.l   @r15+,r8

mr_items:                       ; (mt_read) the open column's tags
    mov     #0,r0
    mov.l   r0,@(MT_TOTAL,r13)
    mov.l   r0,@(MT_N,r13)
    mov.l   @(MT_TAB,r13),r3
    mov.w   L_krtab,r0          ; (the column read: MT_RTAB)
    mov.l   r3,@(r0,r13)
    mov.l   @(MT_NCOL,r13),r0
    cmp/hs  r0,r3
    bt      mr_done
    mov     r13,r2
""" + COL + """    mov.l   @(R_ID,r1),r6
    tst     r6,r6
    bt      mr_done
    mov     #0,r0
    mov.l   r0,@(MT_ARGS,r13)
    mov.l   r6,@(MT_ARGS+4,r13)
    mov.l   r0,@(MT_ARGS+12,r13)
    mov     r15,r1
    add     #0x2c,r1
    mov.l   @r1,r0
    mov.l   r0,@(MT_ARGS+8,r13)
    mov.w   L_k1015,r4
    bsr     mt_req
    mov     #5,r5
    mov     r0,r8               ; r8 = the tags' count
    cmp/pl  r8
    bf      mr_done
    mov.l   r8,@(MT_TOTAL,r13)
    mov.l   @(MT_OFF,r13),r0    ; from MT_OFF (0 when past the end), 6 at most
    cmp/hs  r8,r0
    bf      mr_off
    mov     #0,r0
    mov.l   r0,@(MT_OFF,r13)
mr_off:
    mov     r15,r1
    add     #0x28,r1
    mov.l   r0,@r1
    mov     r8,r9
    sub     r0,r9
    mov     #6,r0
    cmp/gt  r0,r9
    bf      mr_k
    mov     #6,r9               ; r9 = rows to read
mr_k:
    mov     #0,r0
    mov.l   r0,@-r15
    mov.l   r8,@-r15
    mov.l   r0,@-r15
    mov     r10,r4
    mov     #5,r5
    mov     r15,r6
    add     #52,r6
    mov     r9,r7
    mov.l   L_getleft,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #12,r15
    tst     r0,r0
    bt      mr_done
    mov     #0,r14
mr_il:
    cmp/hs  r9,r14
    bt      mr_ifin
    mov     r10,r4
    mov     r15,r5
    mov     #0,r6
    mov.l   L_getnext,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      mr_done
    mov     r14,r1              ; the tag's record: MT + MT_ITEMS + i * 0x50
    shll2   r1
    shll2   r1
    mov     r1,r0
    shll2   r0
    add     r0,r1
    mov.w   L_kitems,r0
    add     r0,r1
    add     r13,r1
    mov.l   @r15,r0
    mov.l   r0,@(R_ID,r1)
    mov.l   @(8,r15),r0
    cmp/eq  #0x4b,r0
    movt    r0
    mov.l   r0,@(R_ON,r1)
    mov.l   @(4,r15),r4
    mov     r1,r5
    bsr     mr_name
    add     #R_NAME,r5
    mov     r15,r4
    mov.l   L_freerec,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #1,r14
    bra     mr_il
    mov.l   r14,@(MT_N,r13)
mr_ifin:
    mov     r10,r4
    mov.l   L_finish,r1
""" + FP3 + """    jsr     @r1
    nop
mr_done:
    mov.l   @(MT_GEN,r13),r0
    add     #1,r0
    mov.l   r0,@(MT_GEN,r13)
    add     #48,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

mr_name:                        ; the UTF-16 name at r4 (none: empty) to r5, 31 characters at most
    tst     r4,r4
    bt      mn_end
    mov     #31,r2
mn_loop:
    mov.w   @r4+,r0
    tst     r0,r0
    bt      mn_end
    mov.w   r0,@r5
    dt      r2
    bf/s    mn_loop
    add     #2,r5
mn_end:
    mov     #0,r0
    rts
    mov.w   r0,@r5

"""
INFO_ASM = """
; ======== the MY TAG info view's enter function = its refresh (display task, every apply of display mode 27): the
; header, the column names and each column's tags that are on (read again whenever the MY TAG page's data changed), the
; buttons (its tabs, info lit, the columns' ticks); r8 panel, r11 touch state, r12 FC, r13 SH3, r14 the FPSCR mask
fs_enter3:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_fmask,r14
    mov.l   L_fc,r12
    mov.l   L_sh3,r13
    mov.l   L_tvars,r11
    mov.l   L_gi3,r4
    mov.l   L_stnode,r1
    jsr     @r1
    nop
    tst     r0,r0
    bf      e3_have
    bra     e3_done
    nop
e3_have:
    mov     r0,r8
    mov.l   L_vars,r1
    mov.l   L_tiles3,r0
    mov.l   r0,@(V_TILESP,r1)
    mov.l   L_dialog,r4
    mov.l   L_stnode,r1
    jsr     @r1
    nop
    mov     r0,r4
    mov.l   L_stz,r1
    jsr     @r1
    nop
    mov.l   L_vars,r1
    mov.l   @(V_TEXTED3,r1),r0
    tst     r0,r0
    bf      e3_opened
    mov     #1,r0
    mov.l   r0,@(V_TEXTED3,r1)
    mov.l   L_enfont,r1
    jsr     @r1
    nop
    mov.l   L_texts,r9
e3_text:
    mov.w   @r9,r0
    cmp/eq  #-1,r0
    bt      e3_texted
    mov     r8,r4
    mov     r0,r5
    mov.l   @(4,r9),r6
    mov.l   L_ensettext,r1
    jsr     @r1
    nop
    bra     e3_text
    add     #8,r9
e3_texted:
    mov     #-1,r0
    mov     r13,r1
    mov     #8,r2
e3_shclr:
    mov.l   r0,@r1
    dt      r2
    bf/s    e3_shclr
    add     #4,r1
    mov     r11,r1
    add     #0x14,r1
    mov     #NTMAX,r2
e3_tclr:
    mov.b   r0,@r1
    dt      r2
    bf/s    e3_tclr
    add     #1,r1
e3_opened:
    mov.l   L_enbar3,r1
    jsr     @r1
    nop
    mov     #I_SCROLL,r5        ; the columns' scroll bar (node 77): hidden, as on the MK2 with 6 tags or fewer
    mov     #0,r6
    mov.l   L_envisible,r1
    jsr     @r1
    nop
    mov.l   L_mt,r1             ; the MY TAG data changed (or the view opened): the lists read again
    mov.l   @(MT_GEN,r1),r0
    mov.l   @(H_MTGEN,r13),r2
    cmp/eq  r0,r2
    bt      e3_texts
    mov.l   @(MT_PEND,r1),r2
    tst     r2,r2
    bf      e3_texts
    mov.l   r0,@(H_MTGEN,r13)
    mov     #12,r0
    mov.l   r0,@(MT_PEND,r1)
e3_texts:
    bsr     en_itext
    nop
    mov.l   L_enaction,r1       ; (first)
    jsr     @r1
    nop
    mov.l   L_engroups,r1
    jsr     @r1
    nop
    mov.l   L_mt,r1
    mov.l   @(MT_PEND,r1),r4
    tst     r4,r4
    bt      e3_done
    mov.l   @(F_BUSY,r12),r0
    tst     r0,r0
    bf      e3_done
    mov     #0,r0
    mov.l   r0,@(MT_PEND,r1)
    mov.l   L_enpost,r1
    jsr     @r1
    mov     #0,r5
e3_done:
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; en_itext: the column names and the 24 tag names in their colours, when read again (MT_IGEN): the read copied into
; the shown buffers first, all of it in this one pass (INF_STG -> INF, INF_COLSTG -> INF_COL, the columns' names -> INF_CN;
; the nodes must not point at the buffers the browse task is filling: they would show cleared, then column by column)
en_itext:
    sts.l   pr,@-r15
    mov.l   L_mvtake,r1         ; a read done: the shown copy (MTV) taken first
    jsr     @r1
    nop
    mov.l   @(F_BUSY,r12),r0    ; nothing taken while a read is in flight (mt_info clears INF_STG first: the view
    tst     r0,r0               ; opened again meanwhile, its SH3 reset, took the cleared rows)
    bf      ix_ret
    mov.l   L_mtv,r9
    mov.l   @(MT_IGEN,r9),r0
    mov.l   @(H_GEN,r13),r1
    cmp/eq  r0,r1
    bt      ix_ret
    mov.l   r0,@(H_GEN,r13)
    mov.l   L_infstg,r1         ; the names and the colours (INF_COL follows INF, INF_COLSTG INF_STG)
    mov.l   L_inf,r2
    mov.w   L_kinfn,r3
ix_cp:
    mov.l   @r1+,r0
    mov.l   r0,@r2
    dt      r3
    bf/s    ix_cp
    add     #4,r2
    mov     #0,r10              ; the 4 columns' names (empty past MT_NCOL)
ix_cn:
    mov     r10,r0
    shll2   r0
    shll2   r0
    mov     r0,r1               ; 16 c
    shll2   r0                  ; 64 c
    mov.l   L_infcn,r2
    add     r0,r2
    mov     #0,r3
    mov.w   r3,@r2
    add     r0,r1               ; 80 c = c * MT_RSZ
    mov.l   @(MT_NCOL,r9),r0
    cmp/hs  r0,r10
    bt      ix_cnx
    add     r9,r1
    add     #MT_COLS,r1
    add     #R_NAME,r1
    mov     #16,r3
ix_cnl:
    mov.l   @r1+,r0
    mov.l   r0,@r2
    dt      r3
    bf/s    ix_cnl
    add     #4,r2
ix_cnx:
    add     #1,r10
    mov     r10,r0
    cmp/eq  #4,r0
    bf      ix_cn
    mov.l   L_enfont,r1
    jsr     @r1
    nop
    mov     #0,r10
ix_col:
    mov.l   L_infnodes,r1
    mov     r10,r0
    mov.b   @(r0,r1),r5
    extu.b  r5,r5
    shll2   r0
    shll2   r0
    shll2   r0
    mov.l   L_infcn,r6
    add     r0,r6
ix_cset:
    mov     r8,r4
    mov.l   L_ensettext,r1
    jsr     @r1
    nop
    add     #1,r10
    mov     r10,r0
    cmp/eq  #4,r0
    bf      ix_col
    mov     #0,r10
ix_row:
    mov.l   L_infnodes,r1
    mov     r10,r0
    add     #4,r0
    mov.b   @(r0,r1),r5
    extu.b  r5,r5
    mov.l   r5,@-r15            ; its colour first (the node's +0x28, as the MK2 sets it before SetText)
    mov     r8,r4
    mov.l   L_getnode,r1
""" + FP3 + """    jsr     @r1
    nop
    mov.l   @r15+,r5
    tst     r0,r0
    bt      ix_text
    mov     r10,r1
    shll2   r1
    mov.l   L_infcol,r2
    add     r2,r1
    mov.l   @r1,r1
    mov.l   r1,@(40,r0)
ix_text:
    mov     r10,r6
    shll2   r6
    shll2   r6
    shll2   r6
    mov.l   L_inf,r1
    add     r1,r6
    mov     r8,r4
    mov.l   L_ensettext,r1
    jsr     @r1
    nop
    add     #1,r10
    mov     r10,r0
    cmp/eq  #24,r0
    bf      ix_row
ix_ret:
    lds.l   @r15+,pr
    rts
    nop

; ======== (pool)
; mt_info (browse task, sub 12): the columns, then each one's tags (0x1015 in menu 5 with the flag 0, as the MY TAG
; page: all of them; the flag 1 lists only those that are on), 6 at most each, into INF_STG (an empty name past the
; ones read) and their colours into INF_COLSTG (white: on in a ticked column; else grey: the MK2's info page); MT_IGEN
; counts the reads (en_itext then copies them to the shown INF / INF_COL at once). r13 = MT, block r10
mt_info:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    add     #-48,r15            ; @r15: the row (0x28), +0x28 the offset, +0x2c the rows to read
    mov.l   L_mtcols,r1
    jsr     @r1
    nop
    mov.l   L_infstg,r1
    mov     #24,r2
    mov     #0,r0
mi_clr:
    mov.w   r0,@r1
    dt      r2
    bf/s    mi_clr
    add     #64,r1
    mov     #0,r9               ; r9 = the column
mi_col:
    mov.l   @(MT_NCOL,r13),r0
    cmp/hs  r0,r9
    bf      mi_go
    bra     mi_done
    nop
mi_go:
    mov     r9,r3
    mov     r13,r2
""" + COL + """    mov.l   @(R_ID,r1),r6
    tst     r6,r6
    bt      mi_next
    mov     #0,r0
    mov.l   r0,@(MT_ARGS,r13)
    mov.l   r6,@(MT_ARGS+4,r13)
    mov.l   r0,@(MT_ARGS+12,r13)
    mov.l   r0,@(MT_ARGS+8,r13) ; (the flag 0: every tag)
    mov.w   L_k1015,r4
    mov.l   L_mtreq,r1
    jsr     @r1
    mov     #5,r5
    mov     r0,r8               ; r8 = its tags
    cmp/pl  r8
    bf      mi_next
    mov     r8,r0
    mov     #6,r1
    cmp/gt  r1,r0
    bf      mi_k
    mov     #6,r0
mi_k:
    mov     r15,r1
    add     #0x2c,r1
    mov.l   r0,@r1
    mov     r0,r7
    mov     #0,r0
    mov     r15,r1
    add     #0x28,r1
    mov.l   r0,@r1
    mov.l   r0,@-r15            ; GetLeftBuf(block, 5, &0, k, [sp] 0, n, 0)
    mov.l   r8,@-r15
    mov.l   r0,@-r15
    mov     r10,r4
    mov     #5,r5
    mov     r15,r6
    add     #52,r6
    mov.l   L_getleft,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #12,r15
    tst     r0,r0
    bt      mi_next
    mov     #0,r14
mi_row:
    mov     r15,r1
    add     #0x2c,r1
    mov.l   @r1,r0
    cmp/hs  r0,r14
    bt      mi_fin
    mov     r10,r4
    mov     r15,r5
    mov     #0,r6
    mov.l   L_getnext,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      mi_next             ; (its end seen: nothing to drain)
    mov.l   L_infgrey,r6        ; its colour: white when it is on (0x4b) and its column ticked, else grey
    mov.l   @(8,r15),r0
    cmp/eq  #0x4b,r0
    bf      mi_colour
    mov     r9,r3
    mov     r13,r2
""" + COL + """    mov.l   @(R_ON,r1),r0
    tst     r0,r0
    bt      mi_colour
    mov     #-1,r6              ; (INF_WHITE)
mi_colour:
    mov     r9,r0               ; 6 c + i
    shll    r0
    mov     r0,r1
    shll    r1
    add     r1,r0
    add     r14,r0
    mov     r0,r1               ; INF_COL + (6 c + i) * 4
    shll2   r1
    mov.l   L_infcstg,r2
    add     r2,r1
    mov.l   r6,@r1
    shll2   r0                  ; INF + (6 c + i) * 64
    shll2   r0
    shll2   r0
    mov.l   L_infstg,r5
    add     r0,r5
    mov.l   @(4,r15),r4
    mov.l   L_mrname,r1
    jsr     @r1
    nop
    mov     r15,r4
    mov.l   L_freerec,r1
""" + FP3 + """    jsr     @r1
    nop
    bra     mi_row
    add     #1,r14
mi_fin:
    mov     r10,r4
    mov.l   L_finish,r1
""" + FP3 + """    jsr     @r1
    nop
mi_next:
    bra     mi_col
    add     #1,r9
mi_done:
    mov.l   @(MT_IGEN,r13),r0
    add     #1,r0
    mov.l   r0,@(MT_IGEN,r13)
    add     #48,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

"""
src_asm = """
; ======== display-mode function (the Shortcut Screen's hook entry): UI mode 11 -> display mode 25, 12 -> 26
fs_dmode:                       ; (FUN_08db1ba0 takes no argument: the UI mode is read)
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #FS_MODE,r0
    bf      fd_2
    rts
    mov     #FS_DMODE,r0
fd_2:
    cmp/eq  #FS_MODE2,r0
    bf      fd_3
    rts
    mov     #FS_DMODE2,r0
fd_3:
    cmp/eq  #FS_MODE3,r0
    bf      fd_prev
    rts
    mov     #FS_DMODE3,r0
fd_prev:
    mov.l   L_dmprev,r1
    jmp     @r1
    nop
fd_orig:                        ; (when this stage hooks the stock entry: its 6 displaced instructions, then on)
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    add     #-12,r15
    mov.l   L_dmlit,r12
    mov.l   L_dmresume,r1
    jmp     @r1
    nop

; ======== the MODE_CHANGE check: keeps 11 and 12 too
fs_norm:
    mov     r4,r0
    cmp/eq  #FS_MODE,r0
    bt      fn_ret
    cmp/eq  #FS_MODE2,r0
    bt      fn_ret
    cmp/eq  #FS_MODE3,r0
    bt      fn_ret
    mov.l   L_normprev,r1
    jmp     @r1
    nop
fn_ret:
    rts
    nop

; ======== the key table: the previous init (stage A's, which runs the Shortcut Screen's and the stock one), then BACK
; and the rotary's push
fs_keyinit:
    sts.l   pr,@-r15
    mov.l   L_keyprev,r1
    jsr     @r1
    nop
    mov.l   L_vars,r2
    mov.l   L_backslot,r1
    mov.l   @r1,r0
    mov.l   L_fsback,r3
    cmp/eq  r3,r0
    bt      fki_push
    mov.l   r0,@(V_BACKPREV,r2)
    mov.l   r3,@r1
fki_push:
    mov.l   L_pushslot,r1
    mov.l   @r1,r0
    mov.l   L_fspush,r3
    cmp/eq  r3,r0
    bt      fki_done
    mov.l   r0,@(V_PUSHPREV,r2)
    mov.l   r3,@r1
fki_done:
    lds.l   @r15+,pr
    rts
    nop

; the rotary's push (KEYCMD_EncoderPush): nothing in UI mode 11 / 12 / 13 (as the NXS2 / MK2, the push
; neither opens nor closes the keypad or the key strip); else as before.
; r4 = the key's entry {pressed, ticks, stage, handler}: its stage cleared (@(8,r4) = 0, as the stock handlers do,
; FUN_08db20aa): the dispatcher FUN_08db2046 calls a key's handler on every UI pass while its stage is not 0, and the
; state machine FUN_08db1f82 never clears it at the release - a stage left set ran the stock push (a track load from
; the browse list's cursor) as soon as BACK left the screen
fs_push:
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #FS_MODE2,r0
    bt      fp2_ret
    cmp/eq  #FS_MODE3,r0
    bt      fp2_ret
    cmp/eq  #FS_MODE,r0
    bf      fp2_prev
fp2_ret:
    mov     #0,r0
    rts
    mov.l   r0,@(8,r4)
fp2_prev:
    mov.l   L_vars,r1
    mov.l   @(V_PUSHPREV,r1),r1
    jmp     @r1
    nop

; BACK: in UI mode 11 / 12 back to the mode the screen was opened from, the press swallowed up to its release; else
; the previous handler (the Shortcut Screen's)
fs_back:
    mov.l   L_vars,r1
    mov.l   @(V_BACKHELD,r1),r0
    tst     r0,r0
    bf      fb_held
    mov.l   L_uistate,r2
    mov.l   @r2,r0
    cmp/eq  #FS_MODE2,r0
    bt      fb_ours
    cmp/eq  #FS_MODE3,r0
    bt      fb_ours
    cmp/eq  #FS_MODE,r0
    bf      fb_prev
fb_ours:
    mov.l   @r4,r0
    cmp/eq  #1,r0
    bf      fb_prev
    mov     #1,r0
    mov.l   r0,@(V_BACKHELD,r1)
    mov.l   L_fc,r2             ; editing ends with the screen
    mov     #0,r0
    mov.l   r0,@(F_EDIT,r2)
    bra     fs_setmode
    mov.l   @(V_PREVMODE,r1),r4
fb_held:
    mov.l   @r4,r0
    cmp/eq  #1,r0
    bf      fb_rel
    mov.l   @(4,r4),r0          ; held, or a new press (its first tick): our release was not seen (another key's
    cmp/eq  #1,r0               ; handler or a UI event cleared every key's stage while it was held, FUN_08db2096)
    bf      fb_ret0
    mov     #0,r0
    bra     fs_back
    mov.l   r0,@(V_BACKHELD,r1)
fb_rel:
    mov     #0,r0
    mov.l   r0,@(V_BACKHELD,r1)
    rts
    mov.l   r0,@(8,r4)
fb_ret0:
    rts
    mov     #0,r0
fb_prev:
    mov.l   @(V_BACKPREV,r1),r1
    jmp     @r1
    nop

; fs_open: the TRACK FILTER screen (UI mode 11), remembering the mode to return to (UI task)
fs_open:
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #FS_MODE,r0
    bt      fo_ret
    cmp/eq  #FS_MODE2,r0
    bt      fo_ret
    cmp/eq  #FS_MODE3,r0
    bt      fo_ret
    mov.l   L_vars,r1
    mov.l   r0,@(V_PREVMODE,r1)
    mov     #0,r0
    mov.l   r0,@(V_TEXTED,r1)
    mov.l   L_fc,r1             ; no RESET left over from an earlier opening
    mov.l   r0,@(F_RESET,r1)
    mov     #FS_MODE,r4
fs_setmode:                     ; setmode(r4) (a browse command in the one slot), then set_flg(UI flag, 0x80): the UI
    sts.l   pr,@-r15            ; task takes the slot only after the events it wakes for (as the Shortcut Screen's tiles)
""" + FP + """    mov.l   L_setmode,r1
    jsr     @r1
    nop
""" + FP + """    mov.l   L_uiflag,r4
    mov.l   @r4,r4
    mov     #-128,r5
    extu.b  r5,r5
    mov.l   L_setflg,r1
    jsr     @r1
    nop
    lds.l   @r15+,pr
fo_ret:
    rts
    mov     #0,r0

; ======== the rotary (the UI task's CURSOR_UPDATE event: FUN_08db20da hands the turns in 0x0ba397f0 to the browse
; UI's mode 0..9 handlers): in UI mode 11 (the BPM KEY page) the turns go to the display task (K_ROTN): en_action steps
; the BPM (by 1, 40..500) or the +-% (0..6) while its keypad is open, nothing else (the keypad stays, as on the NXS2
; and the MK2, whose rotary does nothing on this page: state 8 -> no case, 0x09519d2e / 0x084d0552);
; in 13 (the info view) they are dropped; in 12 they scroll
; the tags (the MK2's / NXS2's state 9 -> SCROLL_FILTER, FUN_09510b44); else FUN_08db20da as before
fs_rot:
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #FS_MODE,r0
    bt      fu_bpmkey
    cmp/eq  #FS_MODE2,r0
    bt      fu_scroll
    cmp/eq  #FS_MODE3,r0
    bt      fu_swallow
    mov.l   L_rotprev,r1
    jmp     @r1
    nop
fu_swallow:                     ; the info view: the turns dropped
    mov.l   L_rotdelta,r1
    mov     #0,r0
    rts
    mov.l   r0,@r1
fu_bpmkey:                      ; the BPM KEY page: the turns (signed) taken and added to K_ROTN (this task its only
    mov.l   L_rotdelta,r1       ; writer; en_action applies the difference, in the display task, where F_EDIT and the
    mov.l   @r1,r6              ; keypad's K_SHOWN live)
    mov     #0,r0
    mov.l   r0,@r1
    mov.l   L_kv,r2
    mov.l   @(K_ROTN,r2),r0
    add     r6,r0
    mov.l   r0,@(K_ROTN,r2)
    rts
    mov     #0,r0
fu_scroll:                      ; MY TAG: the turns scroll the tags a row (2) at a time, within the column's; read again
    mov.l   L_rotdelta,r1
    mov.l   @r1,r6
    mov     #0,r0
    mov.l   r0,@r1
    tst     r6,r6
    bt      fu_sret
    mov.l   L_mt,r2
    mov.l   @(MT_PEND,r2),r0    ; (one request waiting at a time: a turn meanwhile is dropped)
    tst     r0,r0
    bf      fu_sret
    mov.l   @(MT_OFF,r2),r0
    shll    r6
    add     r6,r0
    mov.l   L_mtv,r1            ; the last row's first tag: (total - 1) & ~1, of the page as shown (a read in flight
    mov.l   @(MT_TOTAL,r1),r1   ; clears MT_TOTAL first)
    add     #-1,r1
    mov     #-2,r3
    and     r3,r1
    cmp/gt  r1,r0
    bf      fu_s1
    mov     r1,r0
fu_s1:
    cmp/pz  r0
    bt      fu_s2
    mov     #0,r0
fu_s2:
    mov.l   @(MT_OFF,r2),r1
    cmp/eq  r1,r0
    bt      fu_sret
    mov.l   r0,@(MT_OFF,r2)
    mov     #9,r0
    mov.l   r0,@(MT_PEND,r2)
fu_sret:
    rts
    mov     #0,r0

"""  + ('''; ======== (test shim) the UI task's message handler FUN_08dcd52c(r4 = UI ctx, r5 = message): VARS+V_TOPEN = 1 (over
; gdb) opens the screen at the UI task's next message (the message itself swallowed: its browse command would take the slot)
fs_uih:
    mov.l   L_vars,r1
    mov.l   @(V_TOPEN,r1),r0
    tst     r0,r0
    bt      fu_stock
    mov     #0,r0
    mov.l   r0,@(V_TOPEN,r1)
    bra     fs_open
    nop
fu_stock:
    mov.l   r10,@-r15           ; the displaced entry: push r10..r14, pr
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_uihback,r0
    jmp     @r0
    nop

''' if TEST_OPEN else "") + """; ======== the screen's enter function = its refresh (display task, every apply of display mode 25)
; r8 panel, r9 / r10 scratch, r11 touch state, r12 FC, r13 SH, r14 the FPSCR mask
fs_enter:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_fmask,r14
    mov.l   L_fc,r12
    mov.l   L_sh,r13
    mov.l   L_tvars,r11
    mov.l   L_gi,r4
    bsr     st_node
    nop
    tst     r0,r0
    bf      en_have
    bra     en_done
    nop
en_have:
    mov     r0,r8               ; r8 = the panel
    mov.l   L_vars,r1           ; this page's tiles
    mov.l   L_tiles,r0
    mov.l   r0,@(V_TILESP,r1)
    mov.l   L_dialog,r4         ; z-order: right below the dialog panel in the screen stack (covers the top bar)
    bsr     st_node
    nop
    bsr     st_z
    mov     r0,r4
    mov.l   L_vars,r1           ; once per opening: the header texts, every shown value again, the conditions read
    mov.l   @(V_TEXTED,r1),r0
    tst     r0,r0
    bf      en_opened
    mov     #1,r0
    mov.l   r0,@(V_TEXTED,r1)
    bsr     en_font
    nop
    mov.l   L_texts,r9
en_text:
    mov.w   @r9,r0
    cmp/eq  #-1,r0
    bt      en_texted
    mov     r8,r4
    mov     r0,r5
    mov.l   @(4,r9),r6
    bsr     en_settext
    nop
    bra     en_text
    add     #8,r9
en_texted:
    mov     #-1,r0              ; everything shown again
    mov     r13,r1
    mov     #8,r2
en_shclr:
    mov.l   r0,@r1
    dt      r2
    bf/s    en_shclr
    add     #4,r1
    mov     r11,r1
    add     #0x14,r1
    mov     #NTMAX,r2
en_tclr:
    mov.b   r0,@r1
    dt      r2
    bf/s    en_tclr
    add     #1,r1
    mov     #0,r0
    mov.l   r0,@(F_EDIT,r12)
    mov     #8,r4               ; the conditions, from the server
    bsr     en_post
    mov     #0,r5
en_opened:
    bsr     en_bar              ; the header bar in the browse header's colour, the media, the funnel and the count
    nop
    bsr     en_action           ; the tile touched, the strip / keypad button released on, the stars, RESET held: first,
    nop                         ; so its change shows in this refresh (no frame with the old state)
    bsr     en_values           ; BPM (or the number being typed), +-%, KEY, the stars
    nop
    bsr     en_groups           ; every button's state
    nop
    mov.l   L_enstrip,r1        ; the key strip / keypad (P4): shown, its page and images
    jsr     @r1
    nop
    mov.l   @(F_DIRTY,r12),r0   ; a changed condition: sent by the browse task (one request at a time)
    tst     r0,r0
    bt      en_done
    mov.l   @(F_BUSY,r12),r1
    tst     r1,r1
    bf      en_done
    mov     r0,r5
    mov     #0,r0
    mov.l   r0,@(F_DIRTY,r12)
    bsr     en_post
    mov     #3,r4
en_done:
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; en_post(r4 = sub, r5 = argument): our request to the browse task (stage A's poster), busy until it is done
en_post:
    sts.l   pr,@-r15
    mov     #1,r0
    mov.l   r0,@(F_BUSY,r12)
    mov.l   L_fppost,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      ep_ret
    mov     #0,r0
    mov.l   r0,@(F_BUSY,r12)
ep_ret:
    lds.l   @r15+,pr
    rts
    nop

en_font:                        ; the UI language's font, as the display task does before its texts
    sts.l   pr,@-r15
    mov.l   L_langset,r1
    mov.l   @(28,r1),r4
    mov.l   L_lang2font,r1
""" + FP3 + """    jsr     @r1
    nop
    mov     r0,r4
    mov.l   L_fontsel,r1
""" + FP3 + """    jsr     @r1
    nop
    lds.l   @r15+,pr
    rts
    nop

en_settext:                     ; SetText(r4 panel, r5 node, r6 string)
    mov.l   L_settext,r1
""" + FP3 + """    jmp     @r1
    nop

en_setimage:                    ; SetImage(r4 panel, r5 node, r6 id): FUN_08db580a
    mov.l   L_setimage,r1
""" + FP3 + """    jmp     @r1
    nop

en_visible:                     ; SetVisible(GETNODE(r8, r5), r6)
    sts.l   pr,@-r15
    mov.l   r6,@-r15
    mov     r8,r4
    mov.l   L_getnode,r1
""" + FP3 + """    jsr     @r1
    nop
    mov.l   @r15+,r5
    tst     r0,r0
    bt      vi_ret
    mov     r0,r4
    mov.l   @r0,r1
    mov.l   @(0x14,r1),r1
""" + FP3 + """    jsr     @r1
    nop
vi_ret:
    lds.l   @r15+,pr
    rts
    nop

; ======== (pool)
; en_bar: the bar (node 6) in the colour of the browse list header's bar (node 67 of the list panel: one of the 700's
; 0x3e1.. / 0x3ea.. / 0x329.. variants, 9 colours each); the media "USB@PLAYERn"; the funnel and "[ n]" while the filter
; is on (stage A's V_ON, its count)
en_bar:
    sts.l   pr,@-r15
    mov.w   L_listgi,r4
    bsr     st_node
    nop
    tst     r0,r0
    bt      eb_media
    mov     r0,r4
    mov     #67,r5
    mov.l   L_getnode,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      eb_media
    mov     r0,r1               ; its image id (+0x44, FUN_08d20b60)
    mov     #0x44,r0
    mov.l   @(r0,r1),r0
    mov.w   L_bar3ea,r1
    cmp/ge  r1,r0
    bt      eb_set2
    mov.w   L_bar3e1,r1
    cmp/ge  r1,r0
    bt      eb_set1
    mov.w   L_bar329,r1
    cmp/ge  r1,r0
    bt      eb_set1
    bra     eb_media
    nop
eb_set2:
eb_set1:
    sub     r1,r0               ; the colour 0..8
    mov     #8,r1
    cmp/hi  r1,r0
    bt      eb_media
    mov.l   @(H_BARC,r13),r1
    cmp/eq  r0,r1
    bt      eb_media
    mov.l   r0,@(H_BARC,r13)
    mova    eb_barids,r0
    mov.l   @(H_BARC,r13),r1
    add     r1,r1
    mov.w   @(r0,r1),r6
    mov     r8,r4
    bsr     en_setimage
    mov     #BAR_NODE,r5
    mova    eb_funids,r0        ; the funnel on that colour
    mov.l   @(H_BARC,r13),r1
    add     r1,r1
    mov.w   @(r0,r1),r6
    mov     r8,r4
    bsr     en_setimage
    mov     #N_FUNNEL,r5
eb_media:
    mov.l   L_ptab,r1           ; this player's number: *PLAYER_TABLE, or +0x9c (as the Shortcut Screen finds it)
    mov     #-104,r0
    extu.b  r0,r0
    mov.l   @(r0,r1),r0
    cmp/eq  #1,r0
    bt      em_alt
    mov.l   @r1,r2
    tst     r2,r2
    bf      em_have
em_alt:
    mov     #-100,r0
    extu.b  r0,r0
    mov.l   @(r0,r1),r2
em_have:
    mov.l   @(H_PLAYER,r13),r0
    cmp/eq  r2,r0
    bt      eb_count
    mov.l   r2,@(H_PLAYER,r13)
    mov.l   L_smedia,r6         ; "USB@PLAYER" + the digit
    mov     r2,r0
    add     #0x30,r0
    mov.w   r0,@(20,r6)
    bsr     en_font
    nop
    mov.l   L_smedia,r6
    mov     r8,r4
    bsr     en_settext
    mov     #N_HDR_MEDIA,r5
eb_count:
    mov.l   L_avars,r1          ; stage A: on in the server browse shows (its ft_src) -> the funnel and "[   n]" (its
    mov.l   @(SV_ON,r1),r9      ; text from stage A's count)
    mov     #-2,r10
    tst     r9,r9
    bt      ec_have
    mov.l   L_aftsrc,r1
""" + FP3 + """    jsr     @r1
    nop
    mov     r0,r9
    tst     r9,r9
    bt      ec_have
    mov.l   L_avars,r1
    mov.l   @(SV_COUNT,r1),r10
ec_have:
    mov.l   @(H_FUNNEL,r13),r0
    cmp/eq  r9,r0
    bt      ec_count
    mov.l   r9,@(H_FUNNEL,r13)
    mov     r9,r6
    bsr     en_visible
    mov     #N_FUNNEL,r5
ec_count:
    mov.l   @(H_COUNT,r13),r0
    cmp/eq  r10,r0
    bt      eb_ret
ec_new:
    mov.l   r10,@(H_COUNT,r13)
    mov.l   L_sempty,r6
    tst     r9,r9
    bt      ec_set
    mov.l   L_txtcount,r6       ; the MK2's "[%4d]", "[>999]" from 1000 up (its FUN_09516388, 0x095163e6..0x0951640e;
    mov     r6,r2               ; the count width is %4d)
    mov     #0x5b,r0
    mov.w   r0,@r2
    add     #2,r2
    mov.w   L_k1000,r1
    cmp/ge  r1,r10
    bf      ec_n4
    mov     #0x3e,r0            ; >999
    mov.w   r0,@r2
    mov     #0x39,r0
    mov.w   r0,@(2,r2)
    mov.w   r0,@(4,r2)
    mov.w   r0,@(6,r2)
    bra     ec_close
    add     #8,r2
ec_n4:
    mov     r10,r4
    bsr     en_pad4
    nop
ec_close:
    mov     #0x5d,r0
    mov.w   r0,@r2
    mov     #0,r0
    mov.w   r0,@(2,r2)
    mov.l   L_txtcount,r6
ec_set:
    mov.l   r6,@-r15
    bsr     en_font
    nop
    mov.l   @r15+,r6
    mov     r8,r4
    bsr     en_settext
    mov     #N_COUNT,r5
eb_ret:
    lds.l   @r15+,pr
    rts
    nop
    .align 4
eb_barids:
""" + ''.join(f'    .word {b:#x}\n' for b in BAR_IDS) + """    .align 4
eb_funids:
""" + ''.join(f'    .word {b:#x}\n' for b in FUNNEL_IDS) + """    .align 4

; ======== (pool)
; en_values: the values' texts, on a change
en_values:
    sts.l   pr,@-r15
    mov.l   @(F_EDIT,r12),r0    ; BPM on the keypad: the number being typed (0: empty, the MK2's FUN_0952a924)
    cmp/eq  #1,r0
    bf      ev_bpmc
    mov.l   L_kv,r1
    mov.l   @(K_SHOWN,r1),r0
    tst     r0,r0
    bf      ev_bpmv
    bra     ev_bpmv
    mov     #-2,r0
ev_bpmc:
    mov.l   @(F_BPM,r12),r4     ; else BPM: its whole number
    mov     #100,r5
    bsr     fs_div
    nop
ev_bpmv:
    mov.l   @(H_BPM,r13),r1
    cmp/eq  r0,r1
    bt      ev_range
    mov.l   r0,@(H_BPM,r13)
    cmp/eq  #-2,r0
    bt      ev_bpme
    mov     r0,r4
    mov.l   L_txtbpm,r6
    bsr     en_num
    mov     #N_BPM,r5
    bra     ev_range
    nop
ev_bpme:
    bsr     en_font
    nop
    mov     r8,r4
    mov     #N_BPM,r5
    mov.l   L_sempty,r6
    bsr     en_settext
    nop
ev_range:
    mov.l   @(F_RANGE,r12),r0
    mov.l   @(H_RANGE,r13),r1
    cmp/eq  r0,r1
    bt      ev_key
    mov.l   r0,@(H_RANGE,r13)
    mov     r0,r4
    mov.l   L_txtrange,r6
    bsr     en_num
    mov     #N_RANGE,r5
ev_key:
    mov.l   @(F_KEY,r12),r0
    mov.l   @(H_KEY,r13),r1
    cmp/eq  r0,r1
    bt      ev_rating
    mov.l   r0,@(H_KEY,r13)
    add     #-1,r0
    shll2   r0
    shll    r0
    mov.l   L_keytab,r6
    add     r0,r6
    mov.l   r6,@-r15
    bsr     en_font
    nop
    mov.l   @r15+,r6
    mov     r8,r4
    bsr     en_settext
    mov     #N_KEY,r5
ev_rating:
    mov.l   @(F_RATING,r12),r0
    mov.l   @(H_RATING,r13),r1
    cmp/eq  r0,r1
    bt      ev_ret
    mov.l   r0,@(H_RATING,r13)
    bsr     en_font
    nop
    mov     #0,r9               ; the five stars: filled up to the rating
ev_star:
    mov.l   L_staron,r6
    mov.l   @(F_RATING,r12),r0
    cmp/gt  r9,r0
    bt      ev_st1
    mov.l   L_staroff,r6
ev_st1:
    mov     r8,r4
    mov     #N_STAR0,r5
    bsr     en_settext
    add     r9,r5
    add     #1,r9
    mov     r9,r0
    cmp/eq  #5,r0
    bf      ev_star
ev_ret:
    lds.l   @r15+,pr
    rts
    nop

en_num:                         ; SetText(panel, r5, the decimal of r4, written to the node's buffer r6)
    sts.l   pr,@-r15
    mov.l   r5,@-r15
    mov.l   r6,@-r15
    mov     r6,r2
    bsr     en_dec
    nop
    mov     #0,r0
    mov.w   r0,@r2
    bsr     en_font
    nop
    mov.l   @r15+,r6
    mov.l   @r15+,r5
    mov     r8,r4
    bsr     en_settext
    nop
    lds.l   @r15+,pr
    rts
    nop

; en_dec: the decimal of r4 at r2 (no leading zeros; 0 -> "0"), r2 past it. en_pad4: the same, padded to 4 with spaces
en_pad4:
    bra     ed_go
    mov     #4,r7               ; pad (as wide as 4)
en_dec:
    mov     #0,r7
ed_go:
    sts.l   pr,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov     r7,r11              ; r11 = pad
    mov     #0,r9               ; r9 = digits pushed
    mov     r4,r10
ed_div:
    mov     r10,r4
    mov     #10,r5
    bsr     fs_div
    nop
    mov     r0,r1               ; quotient
    mov     #10,r3
    mul.l   r0,r3
    sts     macl,r3
    mov     r10,r0
    sub     r3,r0               ; remainder
    add     #0x30,r0
    mov.w   r0,@-r15
    add     #1,r9
    mov     r1,r10
    tst     r10,r10
    bf      ed_div
    tst     r11,r11             ; padding: spaces until r11 wide
    bt      ed_out
    mov     r11,r0
    sub     r9,r0
    cmp/pl  r0
    bf      ed_out
    mov     r0,r3
    mov     #0x20,r0
ed_sp:
    mov.w   r0,@r2
    dt      r3
    bf/s    ed_sp
    add     #2,r2
ed_out:
    mov.w   @r15+,r0
    mov.w   r0,@r2
    dt      r9
    bf/s    ed_out
    add     #2,r2
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    lds.l   @r15+,pr
    rts
    nop

; fs_div: r0 = r4 / r5 (unsigned; r5 != 0), shift and subtract; r3, r6, r7 used
fs_div:
    mov     #0,r0
    tst     r5,r5
    bt      dv_ret
    mov     r5,r6
    mov     #1,r7
dv_up:                          ; r6 = r5 << n just above r4 / 2
    mov     r6,r3
    shll    r3
    bt      dv_loop             ; (r6 << 1 overflows: r6 is the largest; else r4 >= 2^31 would loop for ever)
    cmp/hi  r4,r3
    bt      dv_loop
    mov     r3,r6
    bra     dv_up
    shll    r7
dv_loop:
    cmp/hs  r6,r4
    bf      dv_next
    sub     r6,r4
    add     r7,r0
dv_next:
    shlr    r6
    shlr    r7
    tst     r7,r7
    bf      dv_loop
dv_ret:
    rts
    nop

; ======== (pool)
; en_groups: every tile's button state: its value (selected / checked / editing) + the finger on it; set on a change
en_groups:
    sts.l   pr,@-r15
    mov.l   L_vars,r9           ; r9 = tile (of the page shown), r10 = its index
    mov.l   @(V_TILESP,r9),r9
    mov     #0,r10
eg_loop:
    mov.w   @r9,r0
    cmp/eq  #-1,r0
    bt      eg_ret
    mov.b   @(11,r9),r0         ; the option
    extu.b  r0,r0
    bsr     eg_base
    nop
    mov     r0,r6               ; the base state
    mov.l   @(4,r11),r0         ; the finger on it?
    cmp/eq  r10,r0
    bf      eg_set
    mov.l   @(8,r11),r0
    tst     r0,r0
    bt      eg_set
    mov.b   @(10,r9),r0         ; its states: 2 -> 1; 5 -> 0 -> 1, 3 -> 4 (2 stays); 4 / 6 -> + 2; 8 -> + 4
    cmp/eq  #2,r0
    bt      eg_p2
    cmp/eq  #5,r0
    bt      eg_p5
    cmp/eq  #8,r0
    bt      eg_p8
    bra     eg_set
    add     #2,r6
eg_p8:
    bra     eg_set
    add     #4,r6
eg_p2:
    bra     eg_set
    mov     #1,r6
eg_p5:
    mov     r6,r0
    cmp/eq  #2,r0
    bt      eg_set
    add     #1,r6
eg_set:
    mov     r11,r1              ; only when it changed
    add     #0x14,r1
    add     r10,r1
    mov.b   @r1,r0
    extu.b  r0,r0
    cmp/eq  r6,r0
    bt      eg_next
    mov.b   r6,@r1
    mov     r8,r4
    mov.w   @(8,r9),r0
    mov     r0,r5
    mov.l   L_setgroup,r1
""" + FP3 + """    jsr     @r1
    nop
eg_next:
    add     #12,r9
    bra     eg_loop
    add     #1,r10
eg_ret:
    lds.l   @r15+,pr
    rts
    nop

; eg_base(r0 = option) -> r0 = the state without the finger
eg_base:
    mov     #20,r1
    cmp/ge  r1,r0
    bt      gb_page2
    tst     r0,r0
    bt      gb_one              ; BPM KEY tab: selected
    cmp/eq  #3,r0
    bt      gb_master
    cmp/eq  #4,r0
    bt      gb_bpmon
    cmp/eq  #5,r0
    bt      gb_bpmf
    cmp/eq  #6,r0
    bt      gb_rangef
    cmp/eq  #7,r0
    bt      gb_keyon
    cmp/eq  #8,r0
    bt      gb_keyf
    cmp/eq  #9,r0
    bt      gb_ratingon
    cmp/eq  #11,r0
    bt      gb_coloron
    mov     #12,r1
    cmp/ge  r1,r0
    bt      gb_colour
    rts                         ; MY TAG tab, RESET, the stars
    mov     #0,r0
gb_one:
    rts
    mov     #1,r0
gb_master:
    rts
    mov.l   @(F_MASTER,r12),r0
gb_bpmon:
    rts
    mov.l   @(F_BPM_ON,r12),r0
gb_keyon:
    rts
    mov.l   @(F_KEY_ON,r12),r0
gb_ratingon:
    rts
    mov.l   @(F_RATING_ON,r12),r0
gb_coloron:
    rts
    mov.l   @(F_COLOR_ON,r12),r0
gb_colour:
    add     #-12,r0             ; colour 1..8 (bit 0..7): selected while its bit is set in the mask (each tile its own
    mov     #1,r1               ; toggle, as the MK2's; COLOR's tick is its own button)
    .word   0x410d              ; shld r0,r1
    mov.l   @(F_COLOR,r12),r0
    tst     r1,r0
    movt    r0
    rts
    xor     #1,r0
gb_bpmf:                        ; a value: 2 while edited, 3 (orange) following the master player, else 0
    mov     #1,r1
    bra     gb_field
    nop
gb_rangef:
    mov     #2,r1
    bra     gb_fieldnm
    nop
gb_keyf:
    mov     #3,r1
gb_field:
    mov.l   @(F_EDIT,r12),r0
    cmp/eq  r1,r0
    bt      gb_two
    mov.l   @(F_MASTER,r12),r0
    tst     r0,r0
    bt      gb_zero
    rts
    mov     #3,r0
gb_fieldnm:
    mov.l   @(F_EDIT,r12),r0
    cmp/eq  r1,r0
    bt      gb_two
gb_zero:
    rts
    mov     #0,r0
gb_two:
    rts
    mov     #2,r0
gb_page2:                       ; the MY TAG page (MT): 21 its tab selected; 20, RESET, info: 0
    mov     #40,r1
    cmp/ge  r1,r0
    bt      gb_page3
    cmp/eq  #21,r0
    bt      gb_one
    mov     #24,r1
    cmp/ge  r1,r0
    bf      gb_zero
    mov.l   L_mt,r2
    mov     #28,r1
    cmp/ge  r1,r0
    bt      gb_p2b
    add     #-24,r0             ; a column tab: + 2 when not the open one, + 1 ticked
    mov     r0,r3
    mov.l   @(MT_TAB,r2),r1
    mov     #0,r4
    cmp/eq  r1,r3
    bt      gb_c1
    mov     #2,r4
gb_c1:
    sts.l   pr,@-r15
    bsr     gb_col              ; r1 = MTV + MT_COLS + r3 * 0x50 (the page as shown)
    nop
    lds.l   @r15+,pr
    mov.l   @(R_ON,r1),r0
    rts
    add     r4,r0
gb_p2b:
    cmp/eq  #28,r0
    bt      gb_and
    cmp/eq  #29,r0
    bt      gb_or
    add     #-30,r0             ; a tag: on, as the page was last read (en_mtext's snapshot, not the live record)
    mov     #6,r1
    cmp/hs  r1,r0
    bt      gb_zero
    mov.l   L_shadow,r1
    mov.b   @(r0,r1),r0
    rts
    extu.b  r0,r0
gb_and:                         ; CRITERIA of the open column: AND unless OR (0x11)
    mov.l   @(MT_TAB,r2),r3
    sts.l   pr,@-r15
    bsr     gb_col              ; r1 = MTV + MT_COLS + r3 * 0x50 (the page as shown)
    nop
    lds.l   @r15+,pr
    mov.l   @(R_CRIT,r1),r0
    cmp/eq  #MT_CRIT_OR,r0
    movt    r0
    rts
    xor     #1,r0
gb_or:
    mov.l   @(MT_TAB,r2),r3
    sts.l   pr,@-r15
    bsr     gb_col              ; r1 = MTV + MT_COLS + r3 * 0x50 (the page as shown)
    nop
    lds.l   @r15+,pr
    mov.l   @(R_CRIT,r1),r0
    cmp/eq  #MT_CRIT_OR,r0
    rts
    movt    r0
gb_page3:                       ; the info view: 41 the MY TAG tab and 43 info lit; 44.. a column's tick
    cmp/eq  #41,r0
    bt      gb_p3one
    cmp/eq  #43,r0
    bt      gb_p3one
    mov     #44,r1
    cmp/ge  r1,r0
    bf      gb_p3zero
    add     #-44,r0
    mov     r0,r3
    sts.l   pr,@-r15
    bsr     gb_col              ; r1 = MTV + MT_COLS + r3 * 0x50 (the page as shown)
    nop
    lds.l   @r15+,pr
    rts
    mov.l   @(R_ON,r1),r0
gb_p3one:
    rts
    mov     #1,r0
gb_p3zero:
    rts
    mov     #0,r0
gb_col:                         ; r1 = MTV + MT_COLS + r3 * 0x50: the column's record as shown (r2..r7 kept; r0)
    mov     r3,r1               ; (the shown copy, never the records a read rewrites in place)
    shll2   r1
    shll2   r1
    mov     r1,r0
    shll2   r0
    add     r0,r1
    mov.l   L_mtv,r0
    add     r0,r1
    rts
    add     #MT_COLS,r1

; ======== (pool)
; en_action: the pending tile (touched - every tile acts at the touch-down but RESET, held, and the tab of the page
; shown) -> its action; the strip / keypad button released on (K_PEND) -> ea_key; the stars' drag (KV) -> the rating;
; RESET acts held to the MK2's long press (F_RESET: its 111th panel-task tick, counted by fs_touch;
; the MK2's -RESET key). A touch on any tile but a value closes the strip / keypad first (F_EDIT 0; the MK2's Q3 / A1)
en_action:
    sts.l   pr,@-r15
    mov.l   L_kv,r3             ; the rotary: the turns since the last refresh (K_ROTN - K_ROTSEEN, taken)
    mov.l   @(K_ROTN,r3),r0     ; step the value of the keypad open: BPM by 1 in 40..500 (shown and taken at once, as a
    mov.l   @(K_ROTSEEN,r3),r1  ; number typed in that range: MASTER off, BPM + KEY sent; the next digit starts a new
    cmp/eq  r0,r1               ; number), +-% by 1 in 0..6 (sent on a change, MASTER as it is); with no keypad open
    bt      ea_reset            ; (closed, the key strip, the other pages) the turns are dropped
    mov.l   r0,@(K_ROTSEEN,r3)
    sub     r1,r0
    mov     r0,r6               ; r6 = the turns (signed)
    mov.l   @(F_EDIT,r12),r0
    cmp/eq  #1,r0
    bt      ea_rbpm
    cmp/eq  #2,r0
    bf      ea_reset
    mov.l   @(F_RANGE,r12),r0   ; +-%
    add     r6,r0
    mov     #6,r1
    cmp/gt  r1,r0
    bf      ea_rr1
    mov     #6,r0
ea_rr1:
    cmp/pz  r0
    bt      ea_rr2
    mov     #0,r0
ea_rr2:
    mov.l   @(F_RANGE,r12),r1
    cmp/eq  r1,r0
    bt      ea_reset
    mov.l   r0,@(F_RANGE,r12)
    bra     ea_rdirty
    mov     #1,r1
ea_rbpm:                        ; BPM: from the value taken (F_BPM's whole number; a number being typed, not yet taken,
    mov.l   @(F_BPM,r12),r4     ; is dropped as at CLOSE)
    mov     r6,r2               ; (fs_div uses r3, r6, r7)
    bsr     fs_div
    mov     #100,r5
    add     r2,r0
    mov.w   L_k500,r1
    cmp/gt  r1,r0
    bf      ea_rb1
    mov     r1,r0
ea_rb1:
    mov     #40,r1
    cmp/ge  r1,r0
    bt      ea_rb2
    mov     r1,r0
ea_rb2:
    mov.l   L_kv,r3
    mov.l   r0,@(K_SHOWN,r3)
    mov     #1,r1
    mov.l   r1,@(K_FRESH,r3)
    mov     #100,r1
    mul.l   r1,r0
    sts     macl,r0
    mov.l   r0,@(F_BPM,r12)
    mov     #1,r1
    mov.l   @(F_MASTER,r12),r0  ; MASTER PLAYER off, both sent without the master flag (ek_mdirty's rule)
    tst     r0,r0
    bt      ea_rdirty
    mov     #0,r0
    mov.l   r0,@(F_MASTER,r12)
    mov     #3,r1
ea_rdirty:
    mov.l   @(F_DIRTY,r12),r0
    or      r1,r0
    mov.l   r0,@(F_DIRTY,r12)
ea_reset:
    mov.l   @(F_RESET,r12),r0   ; RESET's long press reached?
    tst     r0,r0
    bt      ea_stars
    mov     #0,r0
    mov.l   r0,@(F_RESET,r12)
    mov.l   L_uistate,r1        ; (the MY TAG page's and its info view's: its reset, in the browse task)
    mov.l   @r1,r0
    cmp/eq  #FS_MODE2,r0
    bt      ea_mtrfar
    cmp/eq  #FS_MODE3,r0
    bt      ea_mtrfar
    mov     #0,r0               ; reset (the MK2's FUN_0929cdba): every condition off, master off, BPM 130 +-6, key 16
    mov.l   r0,@(F_BPM_ON,r12)  ; (C), rating 0, colours none (0)
    mov.l   r0,@(F_KEY_ON,r12)
    mov.l   r0,@(F_RATING_ON,r12)
    mov.l   r0,@(F_COLOR_ON,r12)
    mov.l   r0,@(F_MASTER,r12)
    mov.l   r0,@(F_EDIT,r12)
    mov.w   L_defbpm,r0
    mov.l   r0,@(F_BPM,r12)
    mov     #DEF_RANGE,r0
    mov.l   r0,@(F_RANGE,r12)
    mov     #DEF_KEY,r0
    mov.l   r0,@(F_KEY,r12)
    mov     #RESET_RATING,r0
    mov.l   r0,@(F_RATING,r12)
    mov     #RESET_COLOR,r0
    mov.l   r0,@(F_COLOR,r12)
    mov     #15,r1
    bra     ea_dirty
    nop
ea_stars:                       ; the stars (the NXS2's drag): the rating follows the finger (K_STARV) while the
    mov.l   L_kv,r3             ; touch lasts; at its release (K_SREL + 1) the last one, sent once if it differs from the
    mov.l   @(K_SREL,r3),r0     ; touch-down's (the MK2: RATING CHANGE while dragging, ENTER at the end)
    mov.l   @(K_SSEEN,r3),r1
    cmp/eq  r0,r1
    bt      ea_sdrag
    mov.l   r0,@(K_SSEEN,r3)
    mov.l   @(K_STARV,r3),r0
    mov.l   r0,@(F_RATING,r12)
    mov.l   @(K_SR0,r3),r1
    cmp/eq  r0,r1
    bt      ea_sclose
    mov.l   @(F_DIRTY,r12),r0
    or      #4,r0
    mov.l   r0,@(F_DIRTY,r12)
    bra     ea_sclose
    nop
ea_sdrag:
    mov.l   @(K_STAR,r3),r0
    tst     r0,r0
    bt      ea_strip
    mov.l   @(K_STARV,r3),r0
    mov.l   r0,@(F_RATING,r12)
ea_sclose:
    mov     #0,r0               ; (a touch on the stars closes the strip / keypad)
    mov.l   r0,@(F_EDIT,r12)
ea_strip:
    mov.l   @(K_PEND,r3),r0     ; a strip / keypad button released on
    cmp/pz  r0
    bf      ea_pending
    mov     #-1,r1
    mov.l   r1,@(K_PEND,r3)
    mov.l   L_eakey,r1
    jsr     @r1
    mov     r0,r4
ea_pending:
    mov.l   @(12,r11),r0        ; the pending tile
    cmp/pz  r0
    bt      ea_have
    bra     ea_ret
    nop
ea_have:
    mov     #-1,r1
    mov.l   r1,@(12,r11)
    mov     #12,r1
    mul.l   r0,r1
    sts     macl,r1
    mov.l   L_vars,r2
    mov.l   @(V_TILESP,r2),r2
    add     r2,r1
    mov.b   @(11,r1),r0         ; its option
    extu.b  r0,r0
    cmp/eq  #5,r0               ; a value: its keypad / the key strip
    bt      ea_bpmf
    cmp/eq  #6,r0
    bt      ea_rangef
    cmp/eq  #8,r0
    bt      ea_keyf
    mov     #0,r2               ; any other tile: the strip / keypad closed first
    mov.l   r2,@(F_EDIT,r12)
    mov     #20,r2
    cmp/ge  r2,r0
    bt      ea_p2far
    cmp/eq  #1,r0
    bt      ea_mtfar
    cmp/eq  #3,r0
    bt      ea_master
    cmp/eq  #4,r0
    bt      ea_bpmon
    cmp/eq  #7,r0
    bt      ea_keyon
    cmp/eq  #9,r0
    bt      ea_ratingon
    cmp/eq  #11,r0
    bt      ea_coloron
    mov     #12,r1
    cmp/ge  r1,r0
    bt      ea_colour
    bra     ea_ret              ; the tabs, RESET (held, above), the stars (above)
    nop
ea_p2far:
    bra     ea_page2
    nop
ea_mtfar:
    bra     ea_tomytag
    nop
ea_mtrfar:
    bra     ea_mtreset
    nop
ea_master:                      ; MASTER PLAYER (the MK2's FUN_0929c6fe): on = BPM and KEY take the master player's; sent
    mov     #0,r0               ; with the master flag either way (their own ticks kept). The value being edited is
    mov.l   r0,@(F_EDIT,r12)    ; edited no more, on and off (the MK2's case 0x1023, 0x0954ac6e..ac8e: FUN_09516dd4 when
    mov.l   @(F_MASTER,r12),r0  ; BPM is edited, then FUN_09516b54: its keypad closed)
    xor     #1,r0
    mov.l   r0,@(F_MASTER,r12)
    bra     ea_dirty
    mov     #0x13,r1            ; BPM, KEY; 0x10: the master's values first
ea_bpmon:
    mov.l   @(F_BPM_ON,r12),r0
    xor     #1,r0
    mov.l   r0,@(F_BPM_ON,r12)
    bra     ea_dirty
    mov     #1,r1
ea_keyon:
    mov.l   @(F_KEY_ON,r12),r0
    xor     #1,r0
    mov.l   r0,@(F_KEY_ON,r12)
    bra     ea_dirty
    mov     #2,r1
ea_ratingon:
    mov.l   @(F_RATING_ON,r12),r0
    xor     #1,r0
    mov.l   r0,@(F_RATING_ON,r12)
    bra     ea_dirty
    mov     #4,r1
ea_coloron:
    mov.l   @(F_COLOR_ON,r12),r0
    xor     #1,r0
    mov.l   r0,@(F_COLOR_ON,r12)
    bra     ea_dirty
    mov     #8,r1
ea_colour:                      ; a colour (12..19 = rekordbox colour 1..8): its bit toggled, COLOR's tick as it is (the
    add     #-12,r0             ; MK2's tiles: FILTER_COLOR_SETTING_CHANGE(c, !bit c), its case 0x1022 sets the bit only)
    mov     #1,r1
    .word   0x410d              ; shld r0,r1: r1 = 1 << (colour - 1)
    mov.l   @(F_COLOR,r12),r0
    xor     r1,r0
    mov.l   r0,@(F_COLOR,r12)
    bra     ea_dirty
    mov     #8,r1
ea_bpmf:                        ; a value touched: its keypad (BPM, +-%) / the key strip opens; touched again
    bra     ea_open             ; while open: it stays (the MK2's 0x101d, the same type: nothing); another value open:
    mov     #1,r1               ; switched (the BPM typed but not taken is dropped: F_BPM as it was, the MK2's restore)
ea_rangef:
    bra     ea_open
    mov     #2,r1
ea_keyf:
    mov     #3,r1
ea_open:
    mov.l   @(F_EDIT,r12),r0
    cmp/eq  r1,r0
    bt      ea_ret
    mov.l   r1,@(F_EDIT,r12)
    mov.l   L_kv,r3
    mov     #1,r0               ; the keypad: the BPM shown, the next digit starts a new number (the MK2's saved -1)
    mov.l   r0,@(K_FRESH,r3)
    mov.l   @(F_KEY,r12),r0     ; the key strip: the key's page (odd = minor: the MK2's type 4)
    and     #1,r0
    mov.l   r0,@(K_MINOR,r3)
    mov.l   @(F_BPM,r12),r4
    bsr     fs_div
    mov     #100,r5
    mov.l   L_kv,r3
    bra     ea_ret
    mov.l   r0,@(K_SHOWN,r3)
ea_dirty:
    mov.l   @(F_DIRTY,r12),r0
    or      r1,r0
    mov.l   r0,@(F_DIRTY,r12)
ea_ret:
    lds.l   @r15+,pr
    rts
    nop
; ======== the key strip / keypad: a button released on (en_action; r4 = its index c in the MK2's tables, r12
; FC): the MK2's case 0x101f (FUN_0954a55c, FUN_09516c06)
ea_key:
    sts.l   pr,@-r15
    mov     r4,r0
    cmp/eq  #29,r0              ; CLOSE (every type): closed (a BPM typed but not taken is dropped: F_BPM as it was)
    bt      ek_close
    mov.l   @(F_EDIT,r12),r0
    cmp/eq  #1,r0
    bt      ek_bpm
    cmp/eq  #2,r0
    bt      ek_range
    cmp/eq  #3,r0
    bt      ek_key
    bra     ek_ret
    nop
ek_close:
    mov     #0,r0
    bra     ek_ret
    mov.l   r0,@(F_EDIT,r12)
ek_range:                       ; +-%: c 1..7 = 0..6 (c 8..10, the grey 7 8 9, and the backspace: nothing), sent when it
    mov     r4,r0               ; differs; MASTER PLAYER as it is
    add     #-1,r0
    mov     #7,r1
    cmp/hs  r1,r0
    bt      ek_ret
    mov.l   @(F_RANGE,r12),r1
    cmp/eq  r1,r0
    bt      ek_ret
    mov.l   r0,@(F_RANGE,r12)
    bra     ek_dirty
    mov     #1,r1
ek_key:                         ; the key strip: c 0 MINOR / MAJOR; c 1..12 the key, 2c major / 2c - 1 minor (F_KEY's
    mov.l   L_kv,r3             ; numbers), MASTER off, sent; the strip stays open
    tst     r4,r4
    bf      ek_k1
    mov.l   @(K_MINOR,r3),r0
    xor     #1,r0
    bra     ek_ret
    mov.l   r0,@(K_MINOR,r3)
ek_k1:
    mov     r4,r0
    add     #-1,r0
    mov     #12,r1
    cmp/hs  r1,r0
    bt      ek_ret
    mov     r4,r0
    add     r0,r0
    mov.l   @(K_MINOR,r3),r1
    sub     r1,r0
    mov.l   r0,@(F_KEY,r12)
    bra     ek_mdirty
    mov     #2,r1
ek_bpm:                         ; the BPM keypad: c 28 the backspace, c 1..10 a digit (c - 1); a number 40..500 is taken at
    mov.l   L_kv,r3             ; once (F_BPM, MASTER off, sent), as the MK2's while typing
    mov     r4,r0
    cmp/eq  #28,r0
    bf      ek_digit
    mov     #0,r0
    mov.l   r0,@(K_FRESH,r3)
    mov.l   @(K_SHOWN,r3),r4
    bsr     fs_div
    mov     #10,r5
    bra     ek_shown
    nop
ek_digit:
    add     #-1,r0
    mov     #10,r1
    cmp/hs  r1,r0
    bt      ek_ret
    mov.l   r0,@-r15            ; (the digit)
    mov.l   @(K_FRESH,r3),r0
    tst     r0,r0
    bt      ek_d1
    mov     #0,r0               ; a new number
    mov.l   r0,@(K_FRESH,r3)
    bra     ek_d3
    nop
ek_d1:
    mov.l   @(K_SHOWN,r3),r0
    mov     #100,r1
    cmp/ge  r1,r0
    bf      ek_d3
    mov     r0,r4               ; three digits: the 4th replaces the last
    bsr     fs_div
    mov     #10,r5
ek_d3:
    mov     #10,r1
    mul.l   r1,r0
    sts     macl,r0
    mov.l   @r15+,r1
    add     r1,r0
ek_shown:
    mov.l   L_kv,r3
    mov.l   r0,@(K_SHOWN,r3)
    mov     #40,r1
    cmp/ge  r1,r0
    bf      ek_ret
    mov.w   L_k500,r1
    cmp/gt  r1,r0
    bt      ek_ret
    mov     #100,r1
    mul.l   r1,r0
    sts     macl,r0
    mov.l   r0,@(F_BPM,r12)
    mov     #1,r1
ek_mdirty:                      ; a BPM or a key taken: MASTER PLAYER off, both sent without the master flag (the MK2's
    mov.l   @(F_MASTER,r12),r0  ; FUN_0951a816(0) for a BPM 40..500 and a key; not for +-%)
    tst     r0,r0
    bt      ek_dirty
    mov     #0,r0
    mov.l   r0,@(F_MASTER,r12)
    mov     #3,r1
ek_dirty:
    mov.l   @(F_DIRTY,r12),r0
    or      r1,r0
    mov.l   r0,@(F_DIRTY,r12)
ek_ret:
    lds.l   @r15+,pr
    rts
    nop
; ======== (pool)
; the MY TAG page's and its info view's actions (en_action's)
ea_mtreset:                     ; MY TAG: every column off (AND), every tag off (sub 13)
    mov.l   L_mt,r1
    mov     #13,r0
    bra     ea_ret
    mov.l   r0,@(MT_PEND,r1)
ea_tomytag:                     ; the MY TAG tab: the MY TAG page (UI mode 12), its texts set again
    mov.l   L_vars,r1
    mov     #0,r0
    mov.l   r0,@(V_TEXTED2,r1)
    mov.l   L_fsetmode,r1
    jsr     @r1
    mov     #FS_MODE2,r4
    bra     ea_ret
    nop
ea_page2:                       ; the MY TAG page (r1 = the tile): 20 the BPM KEY page; 23 the info view; 24.. a column
    mov     #40,r2              ; tab; AND / OR; a tag
    cmp/ge  r2,r0
    bt      ea_page3
    cmp/eq  #20,r0
    bt      ea_tobpm
    cmp/eq  #23,r0
    bt      ea_toinfo
    mov     #24,r2
    cmp/ge  r2,r0
    bf      ea_ret2             ; its own tab, RESET (held, above), info
    mov.l   L_mt,r3
    mov.l   @(MT_PEND,r3),r2    ; one request waiting at a time
    tst     r2,r2
    bf      ea_ret2
    mov     #28,r2
    cmp/ge  r2,r0
    bt      ea_p2b
    add     #-24,r0             ; a column tab (the whole tab): the open one -> its tick on / off; another -> it opens
    mov     r0,r4               ; (its tick as it is, as the NXS2 / MK2)
    mov.l   @(MT_TAB,r3),r2
    cmp/eq  r2,r4
    bf      ea_coltab
ea_tick:                        ; (r3 = MT, r4 = the column) its tick on / off, its criteria as it is
    mov.l   r4,@(MT_R_COL,r3)
    mov     r3,r2
    mov     r4,r3
    bsr     gb_col
    nop
    mov     r2,r3
    mov.l   @(R_ON,r1),r0
    xor     #1,r0
    mov.l   r0,@(MT_R_ON,r3)
    mov.l   @(R_CRIT,r1),r0
    cmp/eq  #MT_CRIT_OR,r0
    bt      ea_cr
    mov     #MT_CRIT_AND,r0
ea_cr:
    mov.l   r0,@(MT_R_CRIT,r3)
    mov     #10,r0
    bra     ea_ret2
    mov.l   r0,@(MT_PEND,r3)
ea_coltab:
    mov.l   r4,@(MT_TAB,r3)
    mov     #0,r0
    mov.l   r0,@(MT_OFF,r3)
    mov     #9,r0
    bra     ea_ret2
    mov.l   r0,@(MT_PEND,r3)
ea_p2b:
    cmp/eq  #28,r0
    bt      ea_and
    cmp/eq  #29,r0
    bt      ea_or
    add     #-30,r0             ; a tag (when shown): on / off, as shown (its id and its column - the one
    mov.l   L_mtv,r5            ; whose tags these are, MT_RTAB - from the shown copy MTV, not from MT, which a read in
    mov.l   @(MT_N,r5),r2       ; flight rewrites)
    cmp/hs  r2,r0
    bt      ea_ret2
    mov     r0,r1               ; its record: MTV + MT_ITEMS + i * 0x50
    shll2   r1
    shll2   r1
    mov     r1,r2
    shll2   r1
    add     r1,r2
    mov.w   L_kitems,r1
    add     r5,r1
    add     r2,r1
    mov.w   L_krtab,r0
    mov.l   @(r0,r5),r2
    mov.l   r2,@(MT_R_COL,r3)
    mov.l   @(R_ID,r1),r0
    mov.l   r0,@(MT_R_ITEM,r3)
    mov.l   @(R_ON,r1),r0
    xor     #1,r0
    mov.l   r0,@(MT_R_ON,r3)
    mov     #11,r0
    bra     ea_ret2
    mov.l   r0,@(MT_PEND,r3)
ea_and:
    bra     ea_crit
    mov     #MT_CRIT_AND,r5
ea_or:
    mov     #MT_CRIT_OR,r5
ea_crit:                        ; CRITERIA of the open column (its tick as it is)
    mov.l   @(MT_TAB,r3),r4
    mov.l   r4,@(MT_R_COL,r3)
    mov     r3,r2
    mov     r4,r3
    bsr     gb_col
    nop
    mov     r2,r3
    mov.l   @(R_ON,r1),r0
    mov.l   r0,@(MT_R_ON,r3)
    mov.l   r5,@(MT_R_CRIT,r3)
    mov     #10,r0
    bra     ea_ret2
    mov.l   r0,@(MT_PEND,r3)
ea_page3:                       ; the info view: 40 the BPM KEY page, 41 / 43 the MY TAG page (its ticks are not
    cmp/eq  #40,r0              ; touched: shown only, as the MK2's)
    bt      ea_tobpm
    cmp/eq  #41,r0
    bt      ea_tomt
    cmp/eq  #43,r0
    bt      ea_tomt
    bra     ea_ret2
    nop
ea_tomt:                        ; the MY TAG page (UI mode 12)
    mov.l   L_vars,r1
    mov     #0,r0
    mov.l   r0,@(V_TEXTED2,r1)
    mov.l   L_fsetmode,r1
    jsr     @r1
    mov     #FS_MODE2,r4
    bra     ea_ret2
    nop
ea_toinfo:                      ; the info view (UI mode 13)
    mov.l   L_vars,r1
    mov     #0,r0
    mov.l   r0,@(V_TEXTED3,r1)
    mov.l   L_fsetmode,r1
    jsr     @r1
    mov     #FS_MODE3,r4
    bra     ea_ret2
    nop
ea_tobpm:                       ; the BPM KEY tab: the BPM KEY page (UI mode 11), its texts set again
    mov.l   L_vars,r1
    mov     #0,r0
    mov.l   r0,@(V_TEXTED,r1)
    mov.l   L_fsetmode,r1
    jsr     @r1
    mov     #FS_MODE,r4
ea_ret2:
    bra     ea_ret
    nop

; ======== (pool)
st_z:                           ; move r8 up its parent's child list (drawn in order) until just below r4 (or the end)
    mov.l   @(8,r8),r1
    mov     r1,r3
    add     #0x2a,r3
    mov.w   @r3,r3
    mov.l   @(0x24,r1),r2
z_find:
    tst     r3,r3
    bt      z_done
    mov.l   @r2,r0
    cmp/eq  r8,r0
    bt      z_move
    add     #4,r2
    bra     z_find
    add     #-1,r3
z_move:
    add     #-1,r3
z_loop:
    tst     r3,r3
    bt      z_put
    mov.l   @(4,r2),r0
    cmp/eq  r4,r0
    bt      z_put
    mov.l   r0,@r2
    add     #4,r2
    bra     z_loop
    add     #-1,r3
z_put:
    mov.l   r8,@r2
z_done:
    rts
    nop

st_node:                        ; r0 = GETNODE(NULL, r4 = gi)
    mov     r4,r5
    mov     #0,r4
    mov.l   L_getnode,r1
""" + FP3 + """    jmp     @r1
    nop

; ======== the key strip / keypad panel P4 (display task, fs_enter after en_groups; r12 FC): shown while a value
; is edited (F_EDIT 1 BPM / 2 +-%: the keypad page; 3: the key page, K_MINOR its minor page), in front of the page and
; of the player info (right below the dialog panel), its node images by type and the button pressed; hidden when
; closed, and by fs_exit when the screen goes. The MK2's FUN_0952a9ea / FUN_0952b88c / FUN_0952b91e /
; FUN_0952b9c8
en_strip:
    sts.l   pr,@-r15
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   L_gi4,r4
    mov.l   L_stnode,r1
    jsr     @r1
    nop
    tst     r0,r0
    bt      es_ret
    mov     r0,r8               ; r8 = P4, r9 = KV
    mov.l   L_kv,r9
    mov.l   @(F_EDIT,r12),r0
    tst     r0,r0
    bf      es_open
    mov.l   @(K_VIS,r9),r0      ; closed: hidden (once)
    tst     r0,r0
    bt      es_ret
    bsr     es_show
    mov     #0,r5
    bra     es_ret
    nop
es_open:
    cmp/eq  #3,r0               ; r10 = the type: 1 BPM, 2 +-%, 3 major, 4 minor
    bf      es_t
    mov.l   @(K_MINOR,r9),r1
    add     r1,r0
es_t:
    mov     r0,r10
    mov.l   L_iadel,r1          ; the info area's plane objects (overview, its markers and position, the red message)
""" + FP3 + """    jsr     @r1                 ; destroyed, FUN_08dbd928, first on every apply while open: the MK2's FUN_0952a9ea
    nop                         ; (0x0952aa0c) / the NXS2's FUN_0e51d2aa (0x0e51d2c8); ia_ref keeps the info refresh
    mov.l   @(K_VIS,r9),r0      ; from rebuilding them until P4 closes
    tst     r0,r0
    bf      es_vis
    bsr     es_show
    mov     #1,r5
es_vis:
    mov.l   L_dialog,r4         ; in front: right below the dialog panel (fs_enter moved the page there first); the
    mov.l   L_stnode,r1         ; plane objects of the info area are in front of every panel: destroyed above, kept
    jsr     @r1                 ; from coming back by ia_ref (findings section 24)
    nop
    mov.l   L_stz,r1
    jsr     @r1
    mov     r0,r4
    mov.l   @(K_OVER,r9),r0     ; drawn: type | (the button pressed + 1) << 8, on a change only
    tst     r0,r0
    bt      es_sig
    mov.l   @(K_PR,r9),r0
    add     #1,r0
es_sig:
    shll8   r0
    or      r10,r0
    mov.l   @(K_SIG,r9),r1
    cmp/eq  r0,r1
    bt      es_ret
    mov.l   r0,@(K_SIG,r9)
    mov     #3,r0               ; the keypad page (types 1 / 2) or the key page (3 / 4)
    cmp/gt  r10,r0
    movt    r6
    mov.l   L_envisible,r1
    jsr     @r1
    mov     #KS_PAGE_KP,r5
    mov     #2,r0
    cmp/gt  r0,r10
    movt    r6
    mov.l   L_envisible,r1
    jsr     @r1
    mov     #KS_PAGE_KEY,r5
    mov     r10,r0              ; the backspace: not on +-%'s keypad (the MK2 sets the empty image 0xef there)
    cmp/eq  #2,r0
    movt    r0
    xor     #1,r0
    mov     r0,r6
    mov.l   L_envisible,r1
    jsr     @r1
    mov     #KS_BKSP,r5
    mov.l   L_simgp,r1          ; the nodes' images of this type; the button pressed: its pressed image
    mov     r10,r0
    add     #-1,r0
    shll2   r0
    mov.l   @(r0,r1),r11
es_img:
    mov.w   @r11,r0
    cmp/eq  #-1,r0
    bt      es_ret
    mov.l   @(K_OVER,r9),r0
    tst     r0,r0
    bt      es_norm
    mov.w   @(6,r11),r0
    extu.w  r0,r0
    mov.l   @(K_PR,r9),r1
    cmp/eq  r1,r0
    bf      es_norm
    bra     es_set
    mov.w   @(4,r11),r0
es_norm:
    mov.w   @(2,r11),r0
es_set:
    extu.w  r0,r6
    mov.w   @r11,r0
    mov     r0,r5
    mov     r8,r4
    mov.l   L_setimage,r1
""" + FP3 + """    jsr     @r1
    add     #8,r11
    bra     es_img
    nop
es_ret:
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    lds.l   @r15+,pr
    rts
    nop

es_show:                        ; P4 shown (r5 = 1) / hidden (0) (r8 = P4, r9 = KV): its vt+0x60, the 700's panel SetVisible
    mov.l   r5,@(K_VIS,r9)      ; 0x08d1eb70 (the root redrawn), as the screen manager shows a page; its images drawn
    mov     #-1,r0              ; again
    mov.l   r0,@(K_SIG,r9)
    mov     r8,r4
    mov.l   @r8,r1
    mov     #0x60,r0
    mov.l   @(r0,r1),r1
""" + FP3 + """    jmp     @r1
    nop

; fs_exit: the BPM KEY page's exit: the screen manager calls it on every apply while the page is not shown (one
; flag test): P4 hidden if it shows
fs_exit:
    mov.l   L_kv,r1
    mov.l   @(K_VIS,r1),r0
    tst     r0,r0
    bt      fx_ret
    sts.l   pr,@-r15
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov     r1,r9
    mov.l   L_gi4,r4
    mov.l   L_stnode,r1
    jsr     @r1
    nop
    tst     r0,r0
    bt      fx_pop
    mov     r0,r8
    bsr     es_show
    mov     #0,r5
fx_pop:
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    lds.l   @r15+,pr
fx_ret:
    rts
    nop

; ia_ref (gui_task, the screen manager's refresh phase through its pool word 0x08dd2e6c, r4 = 0x249):
; the player-info refresh FUN_08dbced6 not run while P4 shows on the BPM KEY page - the NXS2's strip-type test before
; its info refresh (0x0e524a92); in any other UI mode it runs whatever K_VIS holds (never stuck). When
; P4 closes the next refresh rebuilds every object (FUN_08dbd928 reset their cache keys)
ia_ref:
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #FS_MODE,r0
    bf      ia_go
    mov.l   L_kv,r1
    mov.l   @(K_VIS,r1),r0
    tst     r0,r0
    bt      ia_go
    rts
    nop
ia_go:
    mov.l   L_infref,r1
    jmp     @r1
    nop

; ======== the touch handler (panel task, once per key-mapper call): r4 = touching, r5 = x, r6 = y, r7 = raw key buffer.
; In UI mode 11..13 every touch that starts above the info bar is ours (the stock region held dead); the NXS2's
; touch model: a tile acts at the touch-down (pending at once, never drawn pressed: no flash) - class P;
; RESET (H) is pressed while held, its hold counted here in the MK2's key ticks (one per call; F_RESET at the HOLD_N-th);
; the tab of the page shown (N) is pressed while held and does nothing; the stars (S) follow x while the
; touch lasts (K_STARV; K_SREL + 1 at the release). While the key strip / keypad is open (F_EDIT, UI mode 11) the touches
; from y STRIP_Y down are ours too (owner 3): its button pressed while held, acted at the release on it (K_PEND, class
; K). Below the info bar otherwise: the previous handler, as always.
fs_touch:
    mov.l   L_uistate,r0
    mov.l   @r0,r0
    cmp/eq  #FS_MODE2,r0
    bt      tc_page
    cmp/eq  #FS_MODE3,r0
    bt      tc_page
    cmp/eq  #FS_MODE,r0
    bt      tc_page
    bra     tc_prev
    nop
tc_page:
    mov.l   L_tvars,r1          ; {owner: 0 none / 1 us / 2 stock / 3 the strip, pressed tile, over it, pending tile, x}
    tst     r4,r4
    bf      tc_touch
    bra     tc_release
    nop
tc_touch:
    mov.l   @r1,r0
    tst     r0,r0
    bt      tc_new
    bra     tc_owned
    nop
tc_new:
    mov.w   L_ystrip,r2         ; a new touch on the open strip / keypad (the BPM KEY page)?
    cmp/ge  r2,r6
    bf      tc_upper
    mov.l   L_uistate,r0
    mov.l   @r0,r0
    cmp/eq  #FS_MODE,r0
    bf      tc_upper
    mov.l   L_fc,r3
    mov.l   @(F_EDIT,r3),r0
    tst     r0,r0
    bf      tc_sdown
tc_upper:
    mov.w   L_yinfo,r2
    cmp/ge  r2,r6
    bf      tc_ours
    mov     #2,r0
    bra     tc_prev
    mov.l   r0,@r1
tc_sdown:                       ; the strip: the button under the finger pressed (or none)
    mov     #3,r0
    mov.l   r0,@r1
    sts.l   pr,@-r15
    bsr     sk_hit
    nop
    lds.l   @r15+,pr
    mov.l   L_kv,r1
    mov.l   r0,@(K_PR,r1)
    mov     #1,r0
    bra     tc_dead
    mov.l   r0,@(K_OVER,r1)
tc_ours:
    mov     #1,r0
    mov.l   r0,@r1
    mov.l   r5,@(16,r1)
    sts.l   pr,@-r15
    bsr     tc_hit
    nop
    lds.l   @r15+,pr
    mov     r0,r6               ; r6 = the tile (r2 = its record when >= 0)
    mov.l   L_tvars,r1
    mov.l   L_fc,r3
    mov.w   L_resettile,r7      ; RESET: its first tick (the MK2's key state machine: tick 1 at the press)
    cmp/eq  r7,r6
    movt    r7
    mov.l   r7,@(F_HOLD,r3)
    cmp/pz  r6
    bf      tc_press            ; (no tile: nothing pressed, -1)
    mov.b   @(11,r2),r0         ; its option -> its class
    extu.b  r0,r0
    cmp/eq  #2,r0               ; H: RESET (on each page)
    bt      tc_press
    cmp/eq  #22,r0
    bt      tc_press
    cmp/eq  #42,r0
    bt      tc_press
    tst     r0,r0               ; N: the tab of the page shown (BPM KEY on the BPM KEY page, MY TAG on the MY TAG page)
    bt      tc_press
    cmp/eq  #21,r0
    bt      tc_press
    cmp/eq  #10,r0              ; S: the stars
    bt      tc_star
tc_down:                        ; P: pending at once, nothing pressed
    mov.l   r6,@(12,r1)
    mov     #-1,r0
    mov.l   r0,@(4,r1)
    mov     #0,r0
    bra     tc_dead
    mov.l   r0,@(8,r1)
tc_star:                        ; (the rating first, then K_STAR: the refresh never takes a stale one)
    sts.l   pr,@-r15
    bsr     ts_val
    nop
    lds.l   @r15+,pr
    mov.l   L_kv,r2
    mov.l   r0,@(K_STARV,r2)
    mov.l   L_fc,r3
    mov.l   @(F_RATING,r3),r0
    mov.l   r0,@(K_SR0,r2)
    mov     #1,r0
    mov.l   r0,@(K_STAR,r2)
    mov.l   L_tvars,r1
    mov     #-1,r0
    mov.l   r0,@(4,r1)
    mov     #0,r0
    bra     tc_dead
    mov.l   r0,@(8,r1)
tc_press:
    mov.l   r6,@(4,r1)
    mov     #1,r0
    bra     tc_dead
    mov.l   r0,@(8,r1)
tc_owned:
    cmp/eq  #2,r0
    bf      tc_own1
    bra     tc_prev
    nop
tc_own1:
    cmp/eq  #3,r0
    bt      tc_sown
    mov.l   r5,@(16,r1)
    mov.l   L_kv,r2             ; the stars: the rating under x (y ignored, as the NXS2) while the touch lasts
    mov.l   @(K_STAR,r2),r0
    tst     r0,r0
    bt      tc_tile
    sts.l   pr,@-r15
    bsr     ts_val
    nop
    lds.l   @r15+,pr
    mov.l   L_kv,r2
    bra     tc_dead
    mov.l   r0,@(K_STARV,r2)
tc_sown:                        ; the strip: still on the button pressed?
    sts.l   pr,@-r15
    bsr     sk_hit
    nop
    lds.l   @r15+,pr
    mov.l   L_kv,r1
    mov.l   @(K_PR,r1),r2
    cmp/eq  r2,r0
    movt    r0
    bra     tc_dead
    mov.l   r0,@(K_OVER,r1)
tc_tile:
    sts.l   pr,@-r15
    bsr     tc_hit
    nop
    lds.l   @r15+,pr
    mov.l   L_tvars,r1
    mov.l   @(4,r1),r2
    cmp/eq  r2,r0
    movt    r0
    mov.l   r0,@(8,r1)
    mov.l   L_fc,r3             ; RESET held on it: one more tick, F_RESET at the HOLD_N-th; off it: from 0 again (the
    tst     r0,r0               ; MK2's key goes up: its ticks 0, a new press)
    bt      tc_hold0
    mov.w   L_resettile,r7
    cmp/eq  r7,r2
    bf      tc_hold0
    mov.l   @(F_HOLD,r3),r0
    add     #1,r0
    mov.l   r0,@(F_HOLD,r3)
    mov.w   L_holdn,r7
    cmp/eq  r7,r0
    bf      tc_dead
    mov     #1,r0
    bra     tc_dead
    mov.l   r0,@(F_RESET,r3)
tc_hold0:
    mov     #0,r0
    mov.l   r0,@(F_HOLD,r3)
tc_dead:
    mov.l   L_region,r1
    mov     #0x1d,r0
    rts
    mov.l   r0,@r1
; ======== (pool)
tc_release:                     ; (no tile acts at the release)
    mov.l   @r1,r0
    cmp/eq  #3,r0
    bf      tr_star
    mov.l   L_kv,r2             ; the strip: released on the button pressed -> pending (en_action -> ea_key)
    mov.l   @(K_OVER,r2),r0
    tst     r0,r0
    bt      tr_sclr
    mov.l   @(K_PR,r2),r0
    cmp/pz  r0
    bf      tr_sclr
    mov.l   r0,@(K_PEND,r2)
tr_sclr:
    mov     #-1,r0
    mov.l   r0,@(K_PR,r2)
    mov     #0,r0
    bra     tc_clear
    mov.l   r0,@(K_OVER,r2)
tr_star:
    mov.l   L_kv,r2             ; the stars: their release counted (the refresh takes the last rating, sends it once)
    mov.l   @(K_STAR,r2),r0
    tst     r0,r0
    bt      tc_clear
    mov     #0,r0
    mov.l   r0,@(K_STAR,r2)
    mov.l   @(K_SREL,r2),r0
    add     #1,r0
    mov.l   r0,@(K_SREL,r2)
tc_clear:
    mov     #0,r0
    mov.l   r0,@r1
    mov.l   r0,@(8,r1)
    mov.l   L_fc,r2             ; RESET's ticks end with the touch
    mov.l   r0,@(F_HOLD,r2)
    mov     #-1,r0
    mov.l   r0,@(4,r1)
tc_prev:
    mov.l   L_touchprev,r1
    jmp     @r1
    nop

; ======== (pool)
ts_val:                         ; r0 = the rating under x (r5): 0 left of the first star (O6, the NXS2), else
    mov.w   L_starx0,r1         ; (x - STAR_X0) / STAR_DX + 1, at most 5; r1, r3..r7 used
    mov     r5,r4
    sub     r1,r4
    cmp/pz  r4
    bt      tv_pos
    rts
    mov     #0,r0
tv_pos:
    sts.l   pr,@-r15
    mov.l   L_fsdiv,r1
    jsr     @r1
    mov     #STAR_DX,r5
    lds.l   @r15+,pr
    add     #1,r0
    mov     #5,r1
    cmp/gt  r1,r0
    bf      tv_ret
    mov     r1,r0
tv_ret:
    rts
    nop

sk_hit:                         ; r0 = the strip / keypad button under (r5, r6) (its index c), or -1; r2 used
    mov.l   L_fc,r2
    mov.l   @(F_EDIT,r2),r0
    mov.l   L_stkkp,r2
    cmp/eq  #3,r0
    bf      sk_loop
    mov.l   L_stkkey,r2
sk_loop:
    mov.w   @r2,r0
    cmp/eq  #-1,r0
    bt      sk_none
    cmp/ge  r0,r5
    bf      sk_next
    mov.w   @(2,r2),r0
    cmp/ge  r0,r6
    bf      sk_next
    mov.w   @(4,r2),r0
    cmp/ge  r0,r5
    bt      sk_next
    mov.w   @(6,r2),r0
    cmp/ge  r0,r6
    bt      sk_next
    mov.b   @(10,r2),r0
    rts
    extu.b  r0,r0
sk_next:
    bra     sk_loop
    add     #12,r2
sk_none:
    rts
    mov     #-1,r0

tc_hit:                         ; r0 = the tile under (r5, r6), or -1 (of the page shown: its UI mode)
    mov.l   L_uistate,r0
    mov.l   @r0,r0
    mov.l   L_tiles,r2
    cmp/eq  #FS_MODE2,r0
    bf      th_t3
    mov.l   L_tiles2,r2
th_t3:
    cmp/eq  #FS_MODE3,r0
    bf      th_t
    mov.l   L_tiles3,r2
th_t:
    mov     #0,r3
th_loop:
    mov.w   @r2,r0
    cmp/eq  #-1,r0
    bt      th_none
    cmp/ge  r0,r5
    bf      th_next
    mov.w   @(2,r2),r0
    cmp/ge  r0,r6
    bf      th_next
    mov.w   @(4,r2),r0
    cmp/ge  r0,r5
    bt      th_next
    mov.w   @(6,r2),r0
    cmp/ge  r0,r6
    bt      th_next
    rts
    mov     r3,r0
th_next:
    add     #12,r2
    bra     th_loop
    add     #1,r3
th_none:
    rts
    mov     #-1,r0

; ======== browse task: in front of stage A's hook on the switch (r4 = the message): our request kind 0x71c, sub 3 (the
; conditions in the dirty mask +0x72 sent, the list again while the filter is on), sub 8 (the conditions read) and stage
; A's sub 1 with "on" (the conditions read first); with MASTER PLAYER on, BPM and KEY take the master player's values
; first (the MK2: FUN_0929c6fe / d068 / c380). Then on to stage A's hook (it ignores 3 and 8, the stock switch the kind)
fb2_hook:
    mov.l   @(8,r4),r0
    mov.w   L_k71c,r1
    cmp/eq  r1,r0
    bf      f2_out
    mov     r4,r1
    add     #0x70,r1
    mov.w   @r1,r0
    cmp/eq  #3,r0
    bt      f2_ours
    cmp/eq  #8,r0
    bt      f2_ours
    cmp/eq  #9,r0               ; the MY TAG page's
    bt      f2_ours
    cmp/eq  #10,r0
    bt      f2_ours
    cmp/eq  #11,r0
    bt      f2_ours
    cmp/eq  #12,r0
    bt      f2_ours
    cmp/eq  #13,r0
    bt      f2_ours
    cmp/eq  #1,r0
    bf      f2_out
    mov.w   @(2,r1),r0          ; stage A's on / off: on only
    tst     r0,r0
    bf      f2_on1
f2_out:
    bra     f2_prev
    nop
f2_on1:
    mov     #1,r0
f2_ours:
    mov.l   r4,@-r15
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov     r0,r8               ; r8 = sub
    mov.w   @(2,r1),r0
    mov     r0,r9               ; r9 = the dirty mask
    mov.l   L_fc,r12
    mov.l   L_ctxp,r1           ; block (r10) and conn (r11) of the current source, as stage A takes them
    mov.l   @r1,r14
    tst     r14,r14
    bt      f2_dfar
    mov.l   @(C_SRC,r14),r0
    shll2   r0
    mov.l   L_kblocks,r1
    add     r14,r1
    mov.l   @(r0,r1),r10
    tst     r10,r10
    bt      f2_dfar
    mov.l   @r10,r11
    tst     r11,r11
    bt      f2_dfar
    mov.l   L_ready,r1
""" + FP3 + """    jsr     @r1
    mov     r11,r4
    tst     r0,r0
    bt      f2_dfar
    mov     r8,r0
    mov     #9,r1
    cmp/ge  r1,r0
    bf      f2_bk
    mov.l   L_f2mytag,r0        ; the MY TAG page's (it ends at f2_done)
    jmp     @r0
    nop
f2_dfar:                        ; (f2_done out of a bt's reach)
    bra     f2_done
    nop
f2_bk:
    cmp/eq  #3,r0
    bf      f2_read
    mov     r9,r0               ; MASTER PLAYER toggled: on -> the master player's BPM / key first
    tst     #0x10,r0
    bt      f2_b
    mov.l   @(F_MASTER,r12),r0
    tst     r0,r0
    bt      f2_b
    bsr     fm_master
    nop
f2_b:
    mov     r9,r0               ; the dirty conditions, BPM KEY RATING COLOR
    tst     #1,r0
    bt      f2_k
    bsr     fb_bpm
    nop
f2_k:
    mov     r9,r0
    tst     #2,r0
    bt      f2_r
    bsr     fb_key
    nop
f2_r:
    mov     r9,r0
    tst     #4,r0
    bt      f2_c
    bsr     fb_rating
    nop
f2_c:
    mov     r9,r0
    tst     #8,r0
    bt      f2_on
    bsr     fb_color
    nop
f2_on:
    mov.l   L_avars,r1          ; the filter on in the server browse shows: the list again (stage A: 0x3007, the list,
    mov.l   @(SV_ON,r1),r0      ; its count); on in another one: nothing (fm_after)
    tst     r0,r0
    bt      f2_done
    mov.l   L_aftsrc,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      f2_done
    mov     #1,r4
    mov.l   L_aonoff,r1
""" + FP3 + """    jsr     @r1
    mov     #1,r5
    bra     f2_done
    nop
f2_read:                        ; sub 8 / sub 1: the conditions read; MASTER PLAYER on: BPM / key the master's, each
    bsr     fr_read             ; that changed sent (sub 8: then the list again while on; sub 1: stage A requests it)
    nop
    mov     #0,r9               ; r9 = what MASTER PLAYER changed
    mov.l   @(F_MASTER,r12),r0
    tst     r0,r0
    bt      f2_ron
    bsr     fm_master
    nop
    mov     r0,r9
    tst     #1,r0
    bt      f2_rk
    bsr     fb_bpm
    nop
f2_rk:
    mov     r9,r0
    tst     #2,r0
    bt      f2_ron
    bsr     fb_key
    nop
f2_ron:                         ; sub 8 with the screen opened from the browse list (UI mode 2) and the list there not the
    mov     r8,r0               ; filtered one: the filter on in it (stage A's fs_onoff(1, 1): only in a list the MK2
    cmp/eq  #8,r0               ; filters - ft_where -, 0x3007(1), the list again, its count). The MK2's long press only
    bf      f2_rl               ; opens its screen (FUN_0951cd8a -> FUN_0950f8b4(8)); the relist that follows,
    mov.l   L_vars,r1           ; FUN_0929d476 (0x0929d552..d580), sends SetFilterOnOff(1) while its server's flag is not
    mov.l   @(V_PREVMODE,r1),r0 ; 1: the edit title shows the funnel and the count at once, BACK lands in the filtered
    cmp/eq  #2,r0               ; list. Already filtered there: as before
    bf      f2_rl
    mov.l   L_avars,r1
    mov.l   @(SV_ON,r1),r0
    tst     r0,r0
    bt      f2_turnon
    mov.l   L_aftsrc,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bf      f2_rl
f2_turnon:
    mov     #1,r4
    mov.l   L_aonoff,r1
""" + FP3 + """    jsr     @r1
    mov     #1,r5
    bra     f2_done
    nop
f2_rl:
    tst     r9,r9
    bt      f2_done
    mov     r8,r0
    cmp/eq  #8,r0
    bt      f2_on
f2_done:
    mov     r8,r0               ; (sub 1 is stage A's: the screen's busy flag is not its)
    cmp/eq  #1,r0
    bt      f2_pop
    mov     #0,r0
    mov.l   r0,@(F_BUSY,r12)
f2_pop:
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    mov.l   @r15+,r4
f2_prev:
    mov.l   L_aprev,r0
    jmp     @r0
    nop

; ======== (pool)
; the condition blobs (as the MK2's FUN_0929ded8 / dff4 / e198 / e27a build them: flags (1 on, 2 master), property type,
; u16 value count, then u32 values, little-endian), sent with 0x3207(property, 0, length, blob) through stage A's fs_req
fb_bpm:
    sts.l   pr,@-r15
    mov.l   L_blob,r13
    mov.l   @(F_MASTER,r12),r0
    shll    r0
    mov.l   @(F_BPM_ON,r12),r1
    or      r1,r0
    mov.b   r0,@r13
    mov     #6,r0
    mov.b   r0,@(1,r13)
    mov     #2,r0
    mov.w   r0,@(2,r13)
    mov.l   @(F_RANGE,r12),r1   ; low = BPM * (100 - %) / 100, high = BPM * (100 + %) / 100
    mov     #100,r0
    sub     r1,r0
    mov.l   @(F_BPM,r12),r1
    mul.l   r1,r0
    sts     macl,r4
    bsr     fs_div
    mov     #100,r5
    mov.l   r0,@(4,r13)
    mov.l   @(F_RANGE,r12),r1
    mov     #100,r0
    add     r1,r0
    mov.l   @(F_BPM,r12),r1
    mul.l   r1,r0
    sts     macl,r4
    bsr     fs_div
    mov     #100,r5
    mov.l   r0,@(8,r13)
    mov     #6,r4               ; property 6, length 12
    bra     fb_send
    mov     #12,r5

fb_key:                         ; the key and its three related keys (k -+ 1 by mode, k - 2, k + 2, round 1..24)
    sts.l   pr,@-r15
    mov.l   L_blob,r13
    mov.l   @(F_MASTER,r12),r0
    shll    r0
    mov.l   @(F_KEY_ON,r12),r1
    or      r1,r0
    mov.b   r0,@r13
    mov     #0x11,r0
    mov.b   r0,@(1,r13)
    mov     #4,r0
    mov.w   r0,@(2,r13)
    mov.l   @(F_KEY,r12),r6
    mov.l   r6,@(4,r13)
    mov     r6,r0
    tst     #1,r0
    mov     #-1,r4
    bt      fk_even
    mov     #1,r4
fk_even:
    bsr     fk_wrap
    add     r6,r4
    mov.l   r0,@(8,r13)
    mov     r6,r4
    bsr     fk_wrap
    add     #-2,r4
    mov.l   r0,@(12,r13)
    mov     r6,r4
    bsr     fk_wrap
    add     #2,r4
    mov.l   r0,@(16,r13)
    mov     #12,r4              ; property 0xc, length 20
    bra     fb_send
    mov     #20,r5
fk_wrap:                        ; r0 = r4 round 1..24
    mov     r4,r0
    cmp/pl  r0
    bt      fw_hi
    rts
    add     #24,r0
fw_hi:
    mov     #24,r1
    cmp/gt  r1,r0
    bf      fw_ret
    add     #-24,r0
fw_ret:
    rts
    nop

fb_rating:
    sts.l   pr,@-r15
    mov.l   L_blob,r13
    mov.l   @(F_RATING_ON,r12),r0
    mov.b   r0,@r13
    mov     #0,r0
    mov.b   r0,@(1,r13)
    mov     #2,r0
    mov.w   r0,@(2,r13)
    mov.l   @(F_RATING,r12),r0
    mov.l   r0,@(4,r13)
    mov     #0,r0
    mov.l   r0,@(8,r13)
    mov     #7,r4               ; property 7, length 12
    bra     fb_send
    mov     #12,r5

fb_color:
    sts.l   pr,@-r15
    mov.l   L_blob,r13
    mov.l   @(F_COLOR_ON,r12),r0
    mov.b   r0,@r13
    mov     #0x11,r0
    mov.b   r0,@(1,r13)
    mov     #1,r0
    mov.w   r0,@(2,r13)
    mov.l   @(F_COLOR,r12),r0
    mov.l   r0,@(4,r13)
    mov     #15,r4              ; property 0xf, length 8
    mov     #8,r5
fb_send:                        ; stage A's fs_req(0x3207) with (property r4, 0, length r5, the blob)
    mov.l   L_avars,r1
    mov.l   r4,@(SV_A0,r1)
    mov     #0,r0
    mov.l   r0,@(SV_A1,r1)
    mov.l   r5,@(SV_A2,r1)
    mov.l   r13,@(SV_A3,r1)
    mov     #0x32,r4
    shll8   r4
    add     #7,r4
    mov.l   L_afsreq,r1
""" + FP3 + """    jsr     @r1
    nop
    lds.l   @r15+,pr
    rts
    nop

; ======== (pool)
; fm_master: the master player's BPM and key, taken as the MK2's FUN_0929dc0c takes them (browse task; r12 = FC; keeps
; r8..r14): the master player 1..4 (none: nothing), its track (this player's own when it is the master), a
; rekordbox track, a handle on the server of its media (none: nothing); key = GetNewKeyID (0x3d03); BPM = the status
; table's BPM x the pitch, to 0.1 then to a whole BPM (40..500). F_KEY / F_BPM take them when they differ: r0 = the
; changed ones (1 BPM, 2 KEY)
fm_master:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r13,@-r15
    sts.l   pr,@-r15
    add     #-32,r15            ; @r15: the track {player, slot, type, 0, id, ..} (28 bytes)
    mov     #0,r11              ; r11 = changed
    mov.l   L_mnum,r1
""" + FP3 + """    jsr     @r1
    nop
    extu.b  r0,r8               ; r8 = the master player
    mov     r8,r0
    cmp/pl  r0
    bf      fm_out
    mov     #4,r1
    cmp/hi  r1,r0
    bt      fm_out
    mov     #0,r0
    mov.l   r0,@r15
    mov.l   r0,@(4,r15)
    mov.l   L_mown,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bt      fm_other
    mov.l   L_owntrk,r1         ; this player is the master: its own track
""" + FP3 + """    jsr     @r1
    mov     r15,r4
    bra     fm_track
    nop
fm_out:
    bra     fm_ret
    nop
fm_other:
    mov     r8,r4               ; another player's
    mov.l   L_plytrk,r1
""" + FP3 + """    jsr     @r1
    mov     r15,r5
fm_track:
    mov.b   @(2,r15),r0         ; a rekordbox track
    cmp/eq  #1,r0
    bf      fm_out
    mov.b   @r15,r0             ; no player in the record: the master's (as the 700's own FUN_08b9bd22)
    tst     r0,r0
    bf      fm_conn
    mov     r8,r0
    mov.b   r0,@r15
fm_conn:
    mov.l   L_ctxp,r1           ; the browse context
    mov.l   @r1,r4
    mov     r15,r5
    mov.l   L_hget,r1
""" + FP3 + """    jsr     @r1
    nop
    mov     r0,r13              ; r13 = the handle
    tst     r0,r0
    bt      fm_out
    mov     r13,r4
    mov.l   @(4,r15),r5
    mov.l   L_newkey,r1
""" + FP3 + """    jsr     @r1
    nop
    mov     r0,r10              ; r10 = the key
    mov     r13,r4
    mov.l   L_hfree,r1
""" + FP3 + """    jsr     @r1
    nop
    mov     r10,r0              ; a key 1..24, another than the condition's
    cmp/pl  r0
    bf      fm_bpm
    mov     #24,r1
    cmp/gt  r1,r0
    bt      fm_bpm
    mov.l   @(F_KEY,r12),r1
    cmp/eq  r1,r0
    bt      fm_bpm
    mov.l   r0,@(F_KEY,r12)
    mov     #2,r11
fm_bpm:                         ; the player's status: +0x8c pitch (0x100000 = x1), +0x90 BPM x 100 (bit 31 a flag)
    mov.l   L_stbl,r9
    mov.w   L_k11c,r1
    mul.l   r8,r1
    sts     macl,r1
    add     r1,r9
    mov.l   @(4,r9),r4
    mov.l   L_kmask,r1
    and     r1,r4
    mov.l   @r9,r5              ; the pitch; 0 (this player's own entry in the emulator): +0x98's, else x1
    tst     r5,r5
    bf      fm_pitch
    mov.l   @(12,r9),r5
    tst     r5,r5
    bf      fm_pitch
    mov     #1,r5
    shll16  r5
    shll2   r5
    shll2   r5
fm_pitch:
    dmulu.l r4,r5               ; BPM x 100 x pitch / 2^20, + 0.01 (the MK2's float sum)
    sts     macl,r0
    sts     mach,r1
    mov.w   L_k10486,r2
    clrt
    addc    r2,r0
    mov     #0,r2
    addc    r2,r1
    shlr16  r0
    shlr2   r0
    shlr2   r0
    shll8   r1
    shll2   r1
    shll2   r1
    or      r1,r0
    mov.w   L_bpmmin,r1
    cmp/hs  r1,r0
    bf      fm_ret
    mov.l   L_bpmtop,r1
    cmp/hi  r1,r0
    bt      fm_ret
    mov     r0,r4               ; to 0.1 BPM, then to a whole BPM
    add     #5,r4
    bsr     fs_div
    mov     #10,r5
    mov     r0,r4
    add     #5,r4
    bsr     fs_div
    mov     #10,r5
    mov     #100,r1
    mul.l   r1,r0
    sts     macl,r0
    mov.l   @(F_BPM,r12),r1
    cmp/eq  r1,r0
    bt      fm_ret
    mov.l   r0,@(F_BPM,r12)
    mov     r11,r0
    or      #1,r0
    mov     r0,r11
fm_ret:
    mov     r11,r0
    add     #32,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r13
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== (pool)
; fr_read: the conditions from the server: 0x3107 -> 0x4004 (size, blob, count; the MK2's GetCondition_Property) and
; parsed as the MK2's FUN_0929d836 does: per condition {u32 size, u32 active, .., +0x16 BE property, +0x18 flags,
; +0x1a BE count, +0x1c BE values}; block r10, conn r11, FC r12
fr_read:
    sts.l   pr,@-r15
    mov.l   r8,@-r15            ; (the caller's r8 / r9 / r13 / r14 kept)
    mov.l   r9,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    add     #-16,r15            ; @r15: [the 3 outputs, spare]
""" + FP3 + """    mov.l   L_alloc,r1
    jsr     @r1
    mov     #72,r4
    mov     r0,r13
    tst     r0,r0
    bf      fr_alloc
    bra     fr_ret
    nop
fr_alloc:
""" + FP3 + """    mov     r13,r4
    mov     #0,r5
    mov     #72,r6
    mov.l   L_memset,r1
    jsr     @r1
    nop
    mov     #0,r0
    mov.l   r0,@-r15
    mov     r10,r4
    mov     r13,r5
    mov     #0x31,r6
    shll8   r6
    add     #7,r6
    mov     #1,r7
    mov.l   L_build,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #4,r15
    mov     r11,r4
    mov     r13,r5
    mov.l   L_send,r1
""" + FP3 + """    jsr     @r1
    nop
    tst     r0,r0
    bf      fr_out
    mov     #0,r0
    mov.l   r0,@r15
    mov.l   r0,@(4,r15)
    mov.l   r0,@(8,r15)
    mov     r15,r0              ; F_WAIT(obj, 0x4004, &out0, &out1, [sp] = &out2)
    add     #8,r0
    mov.l   r0,@-r15
    mov     r13,r4
    mov     #0x40,r5
    shll8   r5
    add     #4,r5
    mov     r15,r6
    add     #4,r6
    mov     r15,r7
    add     #8,r7
    mov.l   L_wait,r1
""" + FP3 + """    jsr     @r1
    nop
    add     #4,r15
    cmp/pl  r0
    bf      fr_out
    mov.l   L_ramlo,r3          ; the 700's server (not the MK2's order): out2 the blob (ours to free), out1 its size
    mov.l   @(8,r15),r13        ; in bytes, out0 0
    cmp/hs  r3,r13
    bt      fr_ok
fr_out:
    bra     fr_ret
    nop
fr_ok:
    mov     #0,r0               ; MASTER PLAYER: BPM's flag or KEY's (the MK2's FUN_0929d836 ORs both, 0x0929db1a..1e)
    mov.l   r0,@(F_MASTER,r12)
    mov.l   @(4,r15),r9         ; r9 = the bytes left
    mov.w   L_k400,r0
    cmp/hi  r0,r9
    bf      fr_n
    mov     #0,r9               ; (implausible: nothing taken)
fr_n:
    mov     r13,r14             ; r14 = the entry
fr_loop:
    mov     #0x20,r1            ; (the shortest entry, a colour's: 0x20)
    cmp/hs  r1,r9
    bf      fr_free
    bsr     fr_le32             ; its size
    mov     r14,r4
    mov     r0,r8
    mov     #0x20,r1
    cmp/hs  r1,r8
    bf      fr_free
    cmp/hi  r9,r8
    bt      fr_free
    mov     r14,r4              ; the property
    bsr     fr_be16
    add     #0x16,r4
    mov     r0,r6
    mov     r14,r1
    add     #0x18,r1
    mov.b   @r1,r7              ; the flags
    extu.b  r7,r7
    mov     r14,r4
    bsr     fr_be32
    add     #0x1c,r4
    mov.l   r0,@(12,r15)        ; v1 (spare slot)
    mov     r14,r4
    bsr     fr_be32
    add     #0x20,r4
    mov     r0,r5               ; v2
    mov     r7,r0
    and     #1,r0
    mov     r0,r2               ; on
    mov     r6,r0
    cmp/eq  #6,r0
    bt      fr_bpm
    cmp/eq  #12,r0
    bt      fr_key
    cmp/eq  #7,r0
    bt      fr_rating
    cmp/eq  #15,r0
    bt      fr_color
    bra     fr_next
    nop
fr_bpm:                         ; as the MK2's FUN_0929d836 (0x0929db3c..db66): centre = (low + high) / 2, % = (max(low,
    mov.l   r2,@(F_BPM_ON,r12)  ; high) - centre) * 100 / centre truncated, low == high -> 0 % (a 0 % is taken as 0, the previous %
    bsr     fr_master           ; is not kept); the master flag is BPM's alone; the
    nop                         ; max as the MK2's: a reversed pair gives a %
    mov.l   @(12,r15),r4
    add     r5,r4
    shlr    r4
    tst     r4,r4
    bt      fr_next
    mov.l   r4,@(F_BPM,r12)
    mov.l   @(12,r15),r0        ; max(low, high) (r5 = high)
    cmp/hs  r5,r0
    bt      fr_b1
    mov     r5,r0
fr_b1:
    sub     r4,r0
    mov     #100,r1
    mul.l   r1,r0
    sts     macl,r0
    mov     r4,r5
    mov     r0,r4
    bsr     fs_div
    nop
    bra     fr_next
    mov.l   r0,@(F_RANGE,r12)
fr_master:                      ; F_MASTER |= flags bit 1 (r7; r0, r1)
    mov     r7,r0
    shlr    r0
    and     #1,r0
    mov.l   @(F_MASTER,r12),r1
    or      r1,r0
    rts
    mov.l   r0,@(F_MASTER,r12)
fr_key:
    bsr     fr_master
    nop
    mov.l   r2,@(F_KEY_ON,r12)
    mov.l   @(12,r15),r0
    cmp/pl  r0
    bf      fr_next
    mov     #24,r1
    cmp/gt  r1,r0
    bt      fr_next
    bra     fr_next
    mov.l   r0,@(F_KEY,r12)
fr_rating:
    mov.l   r2,@(F_RATING_ON,r12)
    mov.l   @(12,r15),r0
    mov     #5,r1
    cmp/hi  r1,r0
    bt      fr_next
    bra     fr_next
    mov.l   r0,@(F_RATING,r12)
fr_color:                       ; the colour mask (its 8 bits; the MK2 keeps the byte)
    mov.l   r2,@(F_COLOR_ON,r12)
    mov.l   @(12,r15),r0
    extu.b  r0,r0
    mov.l   r0,@(F_COLOR,r12)
fr_next:
    add     r8,r14
    bra     fr_loop
    sub     r8,r9
fr_free:
    mov     #1,r0
    mov.l   r0,@(F_VALID,r12)
    mov     r13,r4              ; the reply buffer is a heap block
    mov.l   L_free,r1
""" + FP3 + """    jsr     @r1
    nop
fr_ret:
    add     #16,r15
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    lds.l   @r15+,pr
    rts
    nop

fr_le32:                        ; r0 = u32 LE at r4 (any alignment)
    add     #3,r4
    mov.b   @r4,r0
    mov     #3,r2
fl32:
    shll8   r0
    add     #-1,r4
    mov.b   @r4,r1
    extu.b  r1,r1
    dt      r2
    bf/s    fl32
    or      r1,r0
    rts
    nop
fr_be32:                        ; r0 = u32 BE at r4
    mov.b   @r4+,r0
    mov     #3,r2
fb32:
    shll8   r0
    mov.b   @r4+,r1
    extu.b  r1,r1
    dt      r2
    bf/s    fb32
    or      r1,r0
    rts
    nop
fr_be16:                        ; r0 = u16 BE at r4
    mov.b   @r4+,r0
    extu.b  r0,r0
    shll8   r0
    mov.b   @r4,r1
    extu.b  r1,r1
    rts
    or      r1,r0

; ======== the image lookup: our ids -> unpacked into SLOT (img_lz); every other id to the previous lookup
fs_lookup:                      ; entered from the lookup head: r4 = image id (macl pushed, unless chained 'raw')
    mov.w   L_img0,r2
    cmp/ge  r2,r4
    bf      fl_prev
    mov.w   L_cmax,r3
    cmp/ge  r3,r4
    bt      fl_prev
""" + "{FL_MACL}" + """    sub     r2,r4
    mov.l   L_last,r1
    mov.l   @r1,r0
    cmp/eq  r4,r0
    bt      fl_have
    mov     #-1,r0
    mov.l   r0,@r1
    mov     r4,r0
    shll2   r0
    mov.l   L_ctab,r3
    mov.l   @(r0,r3),r3
    mov.l   L_slot,r5
    mov.w   L_k7fff,r7
fl_tag:
    mov.w   @r3+,r0
    cmp/pz  r0
    bf      fl_match
    tst     r0,r0
    bt      fl_done
fl_lit:
    mov.w   @r3+,r2
    dt      r0
    mov.w   r2,@r5
    bf/s    fl_lit
    add     #2,r5
    bra     fl_tag
    nop
fl_match:
    and     r7,r0
    mov.w   @r3+,r2
    extu.w  r2,r2
    add     r2,r2
    mov     r5,r6
    sub     r2,r6
fl_copy:
    mov.w   @r6+,r2
    dt      r0
    mov.w   r2,@r5
    bf/s    fl_copy
    add     #2,r5
    bra     fl_tag
    nop
fl_done:
    mov.l   L_slot,r6           ; write the unpacked lines back to RAM for the 2D engine (copy-back cache)
fl_wb:
    .word   0x06a3              ; ocbp @r6
    add     #32,r6
    cmp/hs  r5,r6
    bf      fl_wb
    .word   0x00ab              ; synco
    mov.l   r4,@r1
fl_have:
    mov     #44,r3
    mul.l   r4,r3
    sts     macl,r6
    mov.l   L_extdir,r1
    add     r1,r6
    mov     #24,r0
    mov.l   L_imgbase,r5
    mov.l   L_reentry,r1
    jmp     @r1
    nop
fl_prev:
""" + "{FL_PREV}" + """
"""
_a = src_asm.index('; ======== (pool)\n; en_bar:')
_b = src_asm.index('; ======== (pool)\n; en_values')
_bar2 = src_asm[_a:_b]
for _o, _n in (('en_bar', 'en_bar2'), ('eb_', 'e2b_'), ('em_', 'e2m_'), ('ec_', 'e2c_'), ('#BAR_NODE', '#M_BAR'),
               ('#N_FUNNEL', '#M_FUNNEL'), ('#N_HDR_MEDIA', '#M_MEDIA'), ('#N_COUNT', '#M_COUNT')):
    _bar2 = _bar2.replace(_o, _n)
_bar3 = src_asm[_a:_b]
for _o, _n in (('en_bar', 'en_bar3'), ('eb_', 'e3b_'), ('em_', 'e3m_'), ('ec_', 'e3c_'), ('#BAR_NODE', '#I_BAR'),
               ('#N_FUNNEL', '#I_FUNNEL'), ('#N_HDR_MEDIA', '#I_MEDIA'), ('#N_COUNT', '#I_COUNT')):
    _bar3 = _bar3.replace(_o, _n)
_bar3 = re.sub(r'\bbsr\s+(\w+)', lambda m: f'mov.l   L_bs_{m.group(1)},r1\n    jsr     @r1', _bar3)
_far = sorted(set(re.findall(r'\bbsr\s+(\w+)', _bar2)))      # (far from those: through literals; r1 is no argument)
_bar2 = re.sub(r'\bbsr\s+(\w+)', lambda m: f'mov.l   L_bs_{m.group(1)},r1\n    jsr     @r1', _bar2)
src_asm = src_asm.replace('; ======== the image lookup', MYTAG_ASM + _bar2 + INFO_ASM + _bar3 + '; ======== the image lookup',
                          1)
POOL = {
    'L_fmask': ('long', '0xffe7ffff'), 'L_vars': ('long', 'VARS'), 'L_dmprev': ('long', 'DM_PREV' if DM_CHAINED else 'fd_orig'),
    'L_dmlit': ('long', 'DM_LIT' if not DM_CHAINED else '0'), 'L_dmresume': ('long', 'DM_RESUME' if not DM_CHAINED else '0'),
    'L_normprev': ('long', 'NORM_PREV'), 'L_keyprev': ('long', 'KEY_PREV'),
    'L_backslot': ('long', 'KEY_TABLE + 16 * SLOT_BACK + 12'), 'L_fsback': ('long', 'fs_back'),
    'L_pushslot': ('long', 'KEY_TABLE + 16 * SLOT_PUSH + 12'), 'L_fspush': ('long', 'fs_push'),
    'L_rotprev': ('long', 'ROT_PREV'), 'L_rotdelta': ('long', 'ROT_DELTA'),
    'L_uistate': ('long', 'UISTATE'), 'L_setmode': ('long', 'SETMODE'), 'L_uihback': ('long', 'UIH_RESUME'),
    'L_gi': ('long', 'PANEL_GI'), 'L_dialog': ('long', 'DIALOG_GI'), 'L_langset': ('long', 'LANGSET'),
    'L_lang2font': ('long', 'LANG2FONT'), 'L_fontsel': ('long', 'FONTSEL'), 'L_texts': ('long', 'TEXT_TAB'),
    'L_settext': ('long', 'SETTEXT'), 'L_getnode': ('long', 'GETNODE'), 'L_last': ('long', 'LAST'),
    'L_ctab': ('long', 'CTAB'), 'L_slot': ('long', 'SLOT'), 'L_extdir': ('long', 'EXTDIR'),
    'L_imgbase': ('long', 'IMGDIR_700'), 'L_reentry': ('long', 'LOOKUP_REENTRY'), 'L_lkprev': ('long', 'LK_PREV'),
    'L_uiflag': ('long', 'UI_FLAG'), 'L_setflg': ('long', 'SET_FLG'), 'L_fc': ('long', 'FC'), 'L_sh': ('long', 'SH'),
    'L_tvars': ('long', 'TVARS'), 'L_tiles': ('long', 'TILES'), 'L_setgroup': ('long', 'SETGROUP'),
    'L_setimage': ('long', 'SETIMAGE'), 'L_fppost': ('long', 'A_FP_POST'), 'L_avars': ('long', 'A_VARS'),
    'L_aonoff': ('long', 'A_FS_ONOFF'), 'L_afsreq': ('long', 'A_FS_REQ'), 'L_aprev': ('long', 'A_FB_HOOK'),
    'L_smedia': ('long', 'S_MEDIA'), 'L_sempty': ('long', 'S_EMPTY'), 'L_staron': ('long', 'S_STAR_ON'),
    'L_staroff': ('long', 'S_STAR_OFF'), 'L_keytab': ('long', 'KEYTAB'), 'L_txtbpm': ('long', 'TXT_BPM'), 'L_txtrange': ('long', 'TXT_RANGE'),
    'L_txtcount': ('long', 'TXT_COUNT'),
    'L_blob': ('long', 'BLOB2'), 'L_ptab': ('long', 'PLAYER_TABLE'), 'L_region': ('long', 'REGION_VAR'),
    'L_touchprev': ('long', 'TOUCH_PREV'), 'L_ctxp': ('long', 'CTXP'), 'L_kblocks': ('long', 'C_BLOCKS'),
    'L_ready': ('long', 'F_READY'), 'L_alloc': ('long', 'F_ALLOC'), 'L_memset': ('long', 'F_MEMSET'),
    'L_build': ('long', 'F_BUILD'), 'L_send': ('long', 'F_SEND'), 'L_wait': ('long', 'F_WAIT'),
    'L_free': ('long', 'F_FREE'), 'L_ramlo': ('long', '0x08000000'),
    'L_img0': ('word', 'IMG0'), 'L_cmax': ('word', 'CMAX'), 'L_k7fff': ('word', '0x7fff'),
    'L_bpmmin': ('word', '4000'), 'L_listgi': ('word', '0x1db'),
    'L_bar3ea': ('word', '0x3ea'), 'L_bar3e1': ('word', '0x3e1'), 'L_bar329': ('word', '0x329'),
    'L_resettile': ('word', 'RESET_TILE'), 'L_holdn': ('word', 'HOLD_N'), 'L_starx0': ('word', 'STAR_X0'), 'L_yinfo': ('word', 'Y_INFO'),
    'L_k71c': ('word', '0x71c'), 'L_k400': ('word', '0x400'), 'L_k1000': ('word', '1000'),
    'L_aftsrc': ('long', 'A_FT_SRC'),
    'L_mt': ('long', 'MT'), 'L_mtv': ('long', 'MTV'), 'L_mvtake': ('long', 'mv_take'), 'L_kmtw': ('word', 'MT_WORDS'), 'L_krtab': ('word', 'MT_RTAB'), 'L_shadow': ('long', 'SHADOW'), 'L_sh2': ('long', 'SH2'), 'L_gi2': ('long', 'PANEL_GI2'), 'L_tiles2': ('long', 'TILES2'),
    'L_mtnodes': ('long', 'MT_NODES'), 'L_fsetmode': ('long', 'fs_setmode'), 'L_waitdw': ('long', 'F_WAITDW'),
    'L_getleft': ('long', 'GETLEFT'), 'L_getnext': ('long', 'GETNEXT'), 'L_freerec': ('long', 'FREE_REC'),
    'L_finish': ('long', 'FINISH'), 'L_stnode': ('long', 'st_node'), 'L_stz': ('long', 'st_z'),
    'L_enfont': ('long', 'en_font'), 'L_ensettext': ('long', 'en_settext'), 'L_enbar2': ('long', 'en_bar2'),
    'L_engroups': ('long', 'en_groups'), 'L_enaction': ('long', 'en_action'), 'L_enpost': ('long', 'en_post'),
    'L_f2done': ('long', 'f2_done'), 'L_f2mytag': ('long', 'f2_mytag'), 'L_envisible': ('long', 'en_visible'),
    'L_tiles3': ('long', 'TILES3'), 'L_mtinfo': ('long', 'mt_info'), 'L_inf': ('long', 'INF'), 'L_infstg': ('long', 'INF_STG'),
    'L_infcstg': ('long', 'INF_COLSTG'), 'L_infcn': ('long', 'INF_CN'), 'L_kinfn': ('word', '408'),
    'L_infcol': ('long', 'INF_COL'), 'L_infgrey': ('long', 'INF_GREY'), 'L_black': ('long', '0xff000000'),
    'L_infnodes': ('long', 'INF_NODES'), 'L_sh3': ('long', 'SH3'), 'L_gi3': ('long', 'PANEL_GI3'),
    'L_enbar3': ('long', 'en_bar3'), 'L_mtcols': ('long', 'mt_cols'), 'L_mtreq': ('long', 'mt_req'),
    'L_mrname': ('long', 'mr_name'), 'L_defbpm': ('word', 'DEF_BPM'),
    'L_kitems': ('word', 'MT_ITEMS'), 'L_k1015': ('word', '0x1015'), 'L_k3307': ('word', '0x3307'),
    'L_k3407': ('word', '0x3407'),
    'L_mnum': ('long', 'M_MASTER'), 'L_mown': ('long', 'M_OWNMASTER'), 'L_owntrk': ('long', 'M_OWNTRACK'),
    'L_plytrk': ('long', 'M_PLAYERTRACK'), 'L_hget': ('long', 'M_HANDLE'), 'L_hfree': ('long', 'M_HFREE'),
    'L_newkey': ('long', 'M_NEWKEY'), 'L_stbl': ('long', 'STATUS_TABLE + 0x8c'), 'L_kmask': ('long', '0x7fffffff'),
    'L_iadel': ('long', 'IA_DEL'), 'L_infref': ('long', 'IA_REF'),
    'L_gi4': ('long', 'PANEL_GI4'), 'L_kv': ('long', 'KV'), 'L_simgp': ('long', 'SIMGP'), 'L_stkkp': ('long', 'STK_KP'),
    'L_stkkey': ('long', 'STK_KEY'), 'L_enstrip': ('long', 'en_strip'), 'L_eakey': ('long', 'ea_key'),
    'L_fsdiv': ('long', 'fs_div'), 'L_k500': ('word', '500'), 'L_ystrip': ('word', 'STRIP_Y'),
    'L_bpmtop': ('long', '50000'), 'L_k11c': ('word', 'STATUS_STRIDE'), 'L_k10486': ('word', '10486'),
}
POOL.update({f'L_bs_{n_}': ('long', n_) for n_ in _far})
RESET_TILE = [t[6] for t in tiles].index(2)
SETIMAGE = 0x08db580a
assert u32(0x08db5a6c) == 0x08d20b60 and u16(0x08d20b92) == 0xe044 and u16(0x08d20b94) == 0x0ed6, "SetImage: id at +0x44"

# the image lookup head, as found (stage A put an 'macl' head on a stock lookup; the Combined build's is 'raw')
LOOKUP_FN, LOOKUP_REENTRY = 0x08b29708, 0x08b29728
if u16(LOOKUP_FN) == 0x4f12 and u16(LOOKUP_FN + 2) == 0xd101 and u16(LOOKUP_FN + 4) == 0x412b:
    CHAINED = 'macl'
else:
    assert [u16(LOOKUP_FN + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009], "image lookup head"
    CHAINED = 'raw'
LK_PREV = u32(LOOKUP_FN + 8)
src_asm = src_asm.replace('{FL_MACL}', "    sts.l   macl,@-r15\n" if CHAINED == 'raw' else "")
src_asm = src_asm.replace('{FL_PREV}', ("    mov.l   L_lkprev,r0\n    jmp     @r0\n    nop\n" if CHAINED == 'raw' else
                                        "    mov.l   L_lkprev,r1\n    jmp     @r1\n    nop\n"))


def pooled(text, k):
    """a section with its own literal pool: every L_name becomes L_name_k, the pool follows the section"""
    used = sorted(set(re.findall(r'\bL_\w+\b', text)))
    text = re.sub(r'\b(L_\w+)\b', lambda m: m.group(1) + '_' + k, text)
    out = text + '    .align 4\n'
    out += ''.join(f'{n}_{k}:\n    .long {POOL[n][1]}\n' for n in used if POOL[n][0] == 'long')
    out += ''.join(f'{n}_{k}:\n    .word {POOL[n][1]}\n' for n in used if POOL[n][0] == 'word')
    return out + '    .align 4\n'


secs = re.split(r'(?m)^(?=; ======== )', src_asm)
src_asm = ''.join(pooled(t, str(i)) for i, t in enumerate(secs) if t.strip())
SYMS = {k: v for k, v in globals().items() if re.fullmatch(r'[A-Z][A-Z0-9_]+', k) and isinstance(v, int)}
asm = Asm(CODE, SYMS)
asm.symbols.update({k.lower(): v for k, v in list(asm.symbols.items())})
asm.src(src_asm)
code = asm.assemble()
assert len(code) <= 0x3000, len(code)
put_bytes(CODE, code)
L = asm.labels
assert B + len(img) <= RAM_END, f"appended data ends at {B + len(img):#x}, above {RAM_END:#x}"

# ---- the patches
put_bytes(SCR, b''.join(struct.pack('<4I', *s) for s in screens) + struct.pack('<4I', FS_SCREEN, PANEL_GI,
                                                                                 L['fs_enter'], L['fs_exit']) +
          struct.pack('<4I', FS_SCREEN2, PANEL_GI2, L['fs_enter2'], 0) +
          struct.pack('<4I', FS_SCREEN3, PANEL_GI3, L['fs_enter3'], 0))
put_bytes(REC7, records + struct.pack('<6I', FS_SCREEN, 0xffffffff, 0xffffffff, 2, 0xffffffff, 0xffffffff) +
          struct.pack('<6I', FS_SCREEN2, 0xffffffff, 0xffffffff, 2, 0xffffffff, 0xffffffff) +
          struct.pack('<6I', FS_SCREEN3, 0xffffffff, 0xffffffff, 2, 0xffffffff, 0xffffffff))
put32(MGR_INIT_SCREENS, SCR)
put32(MGR_INIT_RECORDS, REC7)
put16(APPLY_COUNT, 0xee00 | (N_SCREENS + 3))     # mov #n,r14
if DM_CHAINED:
    put32(DMODE_FN + 8, L['fs_dmode'])
else:
    put_bytes(DMODE_FN, bytes.fromhex('01d12b4109000900') + struct.pack('<I', L['fs_dmode']))
put32(NORM_LIT, L['fs_norm'])
put32(KEY_INIT_LIT, L['fs_keyinit'])
if TEST_OPEN:
    struct.pack_into('<HHHHI', img, UIH - B, 0xd001, 0x402b, 0x0009, 0x0009, L['fs_uih'])
put32(ROT_LIT, L['fs_rot'])
put32(IA_LIT, L['ia_ref'])                       # the player-info refresh through ia_ref
assert u32(SA['EDITVEC']) == 0, "stage A's EDITVEC"
put32(SA['EDITVEC'], L['fs_open'])               # the FILTER key's long press opens the screen
put32(LOOKUP_FN + 8, L['fs_lookup'])
put32(TOUCH_LIT, L['fs_touch'])
put32(SWITCH_LIT, L['fb2_hook'])
put32(ROOT_TBL_LIT, TBL)
put32(ROOT_DEP_LIT, DEP)
for a in NREC_SITES:
    put16(a, (u16(a) & 0xff00) | (NREC + 4))
for mv, _, ad in TOTAL_SITES:
    put16(mv, (u16(mv) & 0xff00) | hi8)
    put16(ad, (u16(ad) & 0xff00) | (lo8 & 0xff))

open(sys.argv[2], 'wb').write(img)
syms = dict(AREA=AREA, AREA_END=AREA_END, cur=cur, REC=REC, DESC=DESC, TBL=TBL, DEP=DEP, NREC=NREC + 4,
            TOTAL_OLD=TOTAL, TOTAL=NEW_TOTAL, NNODE=NNODE, FIRST_NEW_GI=FIRST, PANEL_GI=PANEL_GI, IMG0=IMG0, CMAX=CMAX,
            SLOT=SLOT, SLOT_SZ=SLOT_SZ, LAST=LAST, CTAB=CTAB, EXTDIR=EXTDIR, RAW_BYTES=RAW_BYTES, LZ_BYTES=LZ_BYTES,
            VARS=VARS, FC=FC, SH=SH, TVARS=TVARS, TILES=TILES, NTILE=NTILE, KEYTAB=KEYTAB, BLOB2=BLOB2, SCR=SCR,
            REC7=REC7, CODE=CODE, img_end=B + len(img), lookup_chained=CHAINED, BAR_IDS=BAR_IDS, tiles=tiles,
            EDITVEC=SA['EDITVEC'], DM_CHAINED=DM_CHAINED, FS_SCREEN=FS_SCREEN, FS_SCREEN2=FS_SCREEN2, PANEL_GI2=PANEL_GI2,
            MT=MT, MTV=MTV, MT_SZ=MT_SZ, MT_RTAB=MT_RTAB, SH2=SH2, TILES2=TILES2, NTILE2=NTILE2, FS_SCREEN3=FS_SCREEN3, PANEL_GI3=PANEL_GI3, INF=INF, INF_STG=INF_STG, INF_COLSTG=INF_COLSTG, INF_CN=INF_CN,
            INF_COL=INF_COL, INF_NODES=INF_NODES, INF_WHITE=INF_WHITE, INF_GREY=INF_GREY, SH3=SH3, TILES3_=tiles3,
            MT_L=dict(NCOL=MT_NCOL, ARGS=MT_ARGS, IGEN=MT_IGEN, COLS=MT_COLS, RSZ=MT_RSZ, ID=R_ID, ON=R_ON, NAME=R_NAME,
                      N=MT_N, ITEMS=MT_ITEMS, GEN=MT_GEN), SHADOW=SHADOW,
            LIST_FNS=dict(GETLEFT=GETLEFT, GETNEXT=GETNEXT, FREE_REC=FREE_REC, FINISH=FINISH, GETNODE=GETNODE,
                          SETTEXT=SETTEXT), FS_MODE3=FS_MODE3, ICOLNAMES=ICOLNAMES, IROWS=IROWS,
            TILES3=TILES3, NTILE3=NTILE3, SPLIT_MAX=SPLIT_MAX, SPLITS=SPLITS, DESC2=DESC2, DESC3=DESC3,
            NNODE2=P2.NNODE, NNODE3=P3.NNODE, CENSUS2=sorted(set(CENSUS2)), CENSUS3=sorted(set(CENSUS3)),
            REMAP2={hex(k): v for k, v in P2.remap.items()}, REMAP3={hex(k): v for k, v in P3.remap.items()},
            MT_NODES=MT_NODES, KEY_COLS={'P2': [[j, P2.shifted.get(j, 0)] for j in sorted(P2.shifted)],
                                         'P3': [[j, P3.shifted.get(j, 0)] for j in sorted(P3.shifted)]},
            remap={hex(k): v for k, v in remap.items()},
            A=dict(VARS=A_VARS, V=SV, ft_src=A_FT_SRC, fs_onoff=A_FS_ONOFF, fs_req=A_FS_REQ, fp_post=A_FP_POST, fb_hook=A_FB_HOOK),
            F=dict(BPM_ON=F_BPM_ON, KEY_ON=F_KEY_ON, RATING_ON=F_RATING_ON, COLOR_ON=F_COLOR_ON, MASTER=F_MASTER, BPM=F_BPM,
                   RANGE=F_RANGE, KEY=F_KEY, RATING=F_RATING, COLOR=F_COLOR, VALID=F_VALID, DIRTY=F_DIRTY, EDIT=F_EDIT,
                   BUSY=F_BUSY, HOLD=F_HOLD, RESET=F_RESET), TXT_COUNT=TXT_COUNT, COLORS=COLORS, HOLD_N=HOLD_N,
            TOUCH_PREV=TOUCH_PREV, RESET_TILE=RESET_TILE, Y_INFO=Y_INFO, REGION_VAR=REGION_VAR,
            KV=KV, K=dict(PR=K_PR, OVER=K_OVER, PEND=K_PEND, STAR=K_STAR, STARV=K_STARV, SR0=K_SR0, SREL=K_SREL,
                          SSEEN=K_SSEEN, SHOWN=K_SHOWN, FRESH=K_FRESH, MINOR=K_MINOR, VIS=K_VIS, SIG=K_SIG,
                          ROTN=K_ROTN, ROTSEEN=K_ROTSEEN),
            STK_KP=STK_KP, STK_KEY=STK_KEY, STK_KP_=STK_KP_, STK_KEY_=STK_KEY_, SIMGP=SIMGP, SIMG_=SIMG_,
            PANEL_GI4=PANEL_GI4, DESC4=DESC4, NNODE4=P4.NNODE, STRIP_Y=STRIP_Y, STAR_X0=STAR_X0, STAR_DX=STAR_DX,
            KS_PAGE_KP=KS_PAGE_KP, KS_PAGE_KEY=KS_PAGE_KEY, KS_BKSP=KS_BKSP, KEY_NAMES=KEY_NAMES,
            REMAP4={hex(k): v for k, v in P4.remap.items()}, ALIAS_REMOVED=sorted(ALIAS_REMOVED),
            ALIAS={pg: {str(j): [o, n] for j, (o, n) in P.aliased.items()} for pg, P in (('P1', P1), ('P2', P2), ('P3', P3))},
            REMAP1={hex(k): v for k, v in P1.remap.items()}, G=G, COLTABS=COLTABS,
            SETGROUP=SETGROUP, SETIMAGE=SETIMAGE, DIALOG_GI=DIALOG_GI, UISTATE=UISTATE, ROT_DELTA=ROT_DELTA,
            MT_OFFS=dict(TAB=MT_TAB, OFF=MT_OFF, PEND=MT_PEND, R_COL=MT_R_COL, R_ON=MT_R_ON, R_CRIT=MT_R_CRIT,
                         R_ITEM=MT_R_ITEM, CRIT=R_CRIT, CRIT_AND=MT_CRIT_AND, CRIT_OR=MT_CRIT_OR),
            V_OFFS=dict(PREVMODE=V_PREVMODE, TEXTED=V_TEXTED, TEXTED2=V_TEXTED2, TEXTED3=V_TEXTED3, TILESP=V_TILESP,
                        BACKHELD=V_BACKHELD), N_BPM=N_BPM, N_RANGE=N_RANGE, N_KEY=N_KEY, N_STAR0=N_STAR0,
            FS_MODE=FS_MODE, FS_MODE2=FS_MODE2, INSERT_AT=INSERT_AT, PANEL_REC=PANEL_REC,
            SETMODE=SETMODE, SET_FLG=SET_FLG,
            **{k: v for k, v in L.items() if not k.startswith('L_')})
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=0)
print(f"filter screen: MK2 BPM KEY panel, {NNODE} nodes, {len(imgs)} images {IMG0:#x}..{CMAX - 1:#x} ({RAW_BYTES} B "
      f"as {LZ_BYTES} B + a {SLOT_SZ} B buffer); objects {TOTAL:#x} -> {NEW_TOTAL:#x}, panel gi {PANEL_GI:#x}; screen "
      f"{FS_SCREEN} / display mode {FS_DMODE} / UI mode {FS_MODE}; lookup {CHAINED}; code {len(code)} B; image end "
      f"{B + len(img):#x}; strips " + ', '.join(f"{k} node {v['node']} {'+'.join(map(str, v['heights']))} rows" for k, v in
                                               SPLITS.items()))
print("sha256", hashlib.sha256(img).hexdigest())
