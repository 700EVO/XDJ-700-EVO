#!/usr/bin/env python3
"""Build the XDJ-700 v1.15 HOT CUE / BEAT JUMP mod into a patched app image.

usage: build_mod.py <xdj700_app.bin> <xdj1000mk2_app.bin> <out_app.bin>

Inputs are the decompressed MAIN app images (base 0x08000000). The output is the
patched XDJ-700 app image, to be packed with tools/pack_upd.py.

Design rule: the GUI node tree keeps exactly its stock node count and order, so
every node index -- per panel and global -- means what it means in stock
firmware (the GUI code looks panels up by global index). The beat jump pads
reuse the perform screen's dormant second beat-loop row (container 140, never
shown by the XDJ-700), the toggle reuses the "HOT CUE --" label image node.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sh4asm import Asm  # noqa: E402
import img_lz  # noqa: E402

BASE = 0x08000000

# ---------------------------------------------------------------- firmware facts
IMGDIR_700 = 0x08100000          # image directory (44-byte records, w@+4 h@+6 fmt@+24 doff@+32)
IMGDIR_MK2 = 0x08120000
N_IMG_700 = 1019
LOOKUP_FN = 0x08b29708           # image lookup (only accessor of the directory)
TOUCH_FN = 0x08dd0128            # perform-screen touch handler
TOUCH_LIT = 0x08d5278c           # literal holding TOUCH_FN (single user at 0x08d5263a)
REFRESH_FN = 0x08dc217e          # perform-screen refresh
MODETAB_PTR = 0x08e63804         # .data ROM word holding REFRESH_FN: the ROM screen table's PERFORM entry +8 (see
#                                  perform_refresh_slot: the builders hook the table the manager reads, not this word)
SCRTAB_LIT = 0x08dd2dc0          # the screen manager's (FUN_08dd2c0e) table literal: entries {id, panel gi, refresh, exit}
PERF_DESC = 0x08e3b4dc           # .data ROM perform screen descriptor
REGION_VAR = 0x0c0e75bc          # current touch region (0x1e none, 0x1d dead)
MODE_VAR = 0x0ba371d4            # screen mode, 7 = perform
SCREEN_VAR = 0x0e735fbc          # perform screen object
LOOP_VAR = 0x0b6c3d4c            # != 0 while a loop is active (beat jump -> loop move)
GETNODE = 0x08db57b4
SETIMAGE = 0x08db580a
SETGROUP = 0x08db5858
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
PERF_COUNT = 253

# perform screen node indices (stock tree)
IDX_LABEL = 145                  # "HOT CUE --" label image -> toggle
IDX_BJROW = 140                  # second beat-loop row (shown only in SLIP) -> beat jump pads
IDX_BLOOP = 97                   # normal beat-loop row; SLIP hides it and shows 140, so with
#                                  140 taken for pads, ui_wrapper forces 97 visible instead
BJ_GROUPS = [104, 111, 118, 125, 132, 139]      # its 6 groups, x = 112..533 (left to right)
HC_ITEMS = [164, 165, 184, 185, 204, 205, 211, 215]  # A, dash, B, dash, C, dash, REC, CALL

CAVE = 0x080f4400                # unused 0xFF padding before the image directory
CAVE_END = 0x080fff00
VAR_BJ = CAVE
SLIP_PREV = CAVE + 4             # last slip state ui_wrapper acted on (transition tracking)
CODE = CAVE + 0x10
EXTDIR = CAVE + 0x800
SWAPTAB = CAVE + 0xe00           # 36 x (idx, norm_img, slip_img) u16 = 216 bytes, after the records
APPEND = 0x091bd800              # pixel data appended after the image end (0x091bd788)

NORMAL_GROUPS = [61, 68, 75, 82, 89, 96]   # node 97's six groups (normal beat-loop 1/2..16)
SLIP_FLAG = 0x0b6c3e4c           # per-deck flag, != 0 while SLIP is active (found by mem-diff)

ROW_Y = 228                      # panel y of the hot cue row (screen y = 232)
PAD_X = [111, 189, 284, 362, 457, 535]          # panel x, left to right
CONN_OFF = 78                    # MK2 connector 834 sits 78 px right of >>1 / >>2
# MK2 art per pad: (white normal, white pressed, orange normal, orange pressed); +2 = faded.
# The pads say 1 / 2 / 4 (page 1 = the stock's jump distances; page 2 = build_range.py's 8 / 16 / 32, the table x8).
# There is no 64-beat jump: the MK2-engine (8 Hot Cue Preload) builds refuse it (the deck's beats-available guard reads
# that engine's streaming window).
PAD_ART = [(765, 766, 579, 580),   # << 1
           (747, 748, 561, 562),   # >> 1  (+ connector)
           (768, 769, 582, 583),   # << 2
           (750, 751, 564, 565),   # >> 2  (+ connector)
           (774, 775, 588, 589),   # << 4
           (756, 757, 570, 571)]   # >> 4
PAD_CONN = [False, True, False, True, False, False]
CONN_ART = 834
TOGGLE_ART = (610, 611, 613, 614)  # HC sel, HC sel pressed, BJ sel, BJ sel pressed
LABEL_700 = 368                    # "HOT CUE --" label, source of the connector line
MAGENTA = b'\x1f\xf8'

# BJ_CHAIN=<the previous stage's .syms.json> (environment) stacks this mod behind one that already extends the image lookup
# and wraps the perform touch handler / refresh (the 8 hot cues stage, build_hc4.py): our image ids follow its ids (from its
# CMAX), our pixels follow its appended data, our lookup runs first and hands every other id to its lookup (the one literal
# that holds it is repointed), our touch / refresh wrappers call the ones installed, and the row items that stage keeps
# hidden (its NREC / NDASH) are left to it. Unset: the stock app as input, as always.
CHAIN = os.environ.get('BJ_CHAIN')
EXT_LOOKUP_CHAINED = """ext_lookup:                         ; (BJ_CHAIN) ids FIRST..CMAX-1 here, all others to the previous lookup
    mov.w   el_c1019, r2
    cmp/ge  r2, r4
    bf      el_prev
    mov.w   el_cmax, r3
    cmp/ge  r3, r4
    bt      el_prev
    sub     r2, r4
    ; @UNPACK (build_mod.py: img_lz.unpack_body, the image into SLOT)
    mov     #44, r3
    mul.l   r4, r3
    sts     macl, r6
    mov.l   el_extdir, r1
    add     r1, r6
    mov     #24, r0
    mov.l   el_imgbase, r5
    mov.l   el_reentry, r1
    jmp     @r1
    nop
el_prev:
    mov.l   el_prevfn, r1           ; same state as on entry (macl pushed, r4 = id)
    jmp     @r1
    nop
    .align 4
el_prevfn:
    .long PREV_LOOKUP
el_extdir:
    .long EXTDIR
el_imgbase:
    .long 0x08100000
el_reentry:
    .long 0x08b29728
el_c1019:
    .word FIRST
el_cmax:
    .word CMAX
    .align 4
; @UNPACK_SUB (build_mod.py: img_lz.unpack_sub)

"""
UNPACK_MARK = '    ; @UNPACK (build_mod.py: img_lz.unpack_body, the image into SLOT)\n'
UNPACK_SUB_MARK = '; @UNPACK_SUB (build_mod.py: img_lz.unpack_sub)\n'
# The pads stored as a delta on another pad (same state): they differ from it only in the number (and a few
# anti-aliased pixels of the top strip). pad -> base pad; the base pads 0 (<< 1), 1 (>> 1, connector), 5 (>> 4) whole.
PAD_DELTA_BASE = {2: 0, 3: 1, 4: 0}


def lookup_source(source, P='bz'):
    """the lookup source with the unpacker of prefix P put in at its two marks"""
    assert source.count(UNPACK_MARK) == 1 and source.count(UNPACK_SUB_MARK) == 1
    return source.replace(UNPACK_MARK, img_lz.unpack_body(P)).replace(UNPACK_SUB_MARK, img_lz.unpack_sub(P))


def u32(b, a):
    return int.from_bytes(b[a - BASE:a - BASE + 4], 'little')


def u16(b, a):
    return int.from_bytes(b[a - BASE:a - BASE + 2], 'little')


def put(b, a, data):
    o = a - BASE
    assert 0 <= o and o + len(data) <= len(b), hex(a)
    b[o:o + len(data)] = data


def p32(v):
    return (v & 0xffffffff).to_bytes(4, 'little')


def p16(v):
    return (v & 0xffff).to_bytes(2, 'little')


def ram2rom(a):
    assert DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM), hex(a)
    return a - DATA_RAM + DATA_ROM


def perform_refresh_slot(app):
    """The word holding the PERFORM screen's refresh in the screen table the manager reads.
    The manager loads its table through the literal SCRTAB_LIT: the ROM table 0x08e637fc (through its .data RAM address)
    on the stock app and up to stage 16 of the Combined build - there this is MODETAB_PTR, the same bytes as before - and
    the Shortcut Screen's / Filter's copy from stage 17 on, where the ROM word is dead. Entry 0 = {0, 0x13f, refresh, exit}."""
    t = u32(app, SCRTAB_LIT)
    if DATA_RAM <= t < DATA_RAM + (DATA_ROM_END - DATA_ROM):
        t = ram2rom(t)
    assert u32(app, t) == 0 and u32(app, t + 4) == 0x13f, f"screen table {t:#x}: entry 0 is not the PERFORM screen"
    return t + 8


def image(buf, dirbase, idx):
    rec = dirbase + idx * 44
    w, h = u16(buf, rec + 4), u16(buf, rec + 6)
    assert buf[rec + 24 - BASE] == 2, "expected RGB565"
    doff = u32(buf, rec + 32)
    px = bytes(buf[dirbase + doff - BASE: dirbase + doff - BASE + w * h * 2])
    return w, h, px


def overlay(dst, dw, src, sw, sh, ox, oy):
    """Copy the non-magenta pixels of src (sw x sh) into dst (dw wide) at (ox, oy)."""
    for y in range(sh):
        for x in range(sw):
            o = (y * sw + x) * 2
            if src[o:o + 2] != MAGENTA:
                d = ((y + oy) * dw + x + ox) * 2
                dst[d:d + 2] = src[o:o + 2]


def compose_pad(mk2, art, conn):
    w, h, px = image(mk2, IMGDIR_MK2, art)
    assert (w, h) == (80, 63), (art, w, h)
    if not conn:
        return w, h, px
    cw, ch, cpx = image(mk2, IMGDIR_MK2, CONN_ART)
    assert (cw, ch) == (24, 63)
    # Round the width up to a multiple of 8 px (16-byte row pitch). Every stock image
    # obeys this; the SH7724 2D blitter reads a rounded pitch, so a 102-px (204-byte)
    # image skews into diagonal lines on real hardware. The extra columns are transparent.
    W = (CONN_OFF + cw + 7) & ~7
    out = bytearray(MAGENTA * (W * h))
    overlay(out, W, px, w, h, 0, 0)
    overlay(out, W, cpx, cw, ch, CONN_OFF, 0)
    return W, h, bytes(out)


def round_corners(tpx, tw, th, src):
    """Copy the 3-px rounded-corner pixels of `src` (same size) into `tpx`, at all four
    corners of the 68-px-wide button (cols 68..71 are the transparent connector gutter).
    The MK2's BEAT-JUMP-selected art (613/614) squares off these corners; the HOT CUE art
    (610/611) rounds them. This gives the beat jump toggle the same rounded corners."""
    out = bytearray(tpx)
    x1 = 67  # right edge of the button body
    for cx, cy, dx, dy in ((0, 0, 1, 1), (x1, 0, -1, 1), (0, th - 1, 1, -1), (x1, th - 1, -1, -1)):
        for px, py in ((cx, cy), (cx + dx, cy), (cx, cy + dy)):
            o = (py * tw + px) * 2
            out[o:o + 2] = src[o:o + 2]
    return bytes(out)


def compose_toggle(mk2, app, art, round_from=None):
    """96x63: MK2 toggle (72x55) at (0,4) + the connector line of the 700 HOT CUE label.
    round_from: an HC art id whose rounded corners are copied onto a square BJ art."""
    W, H = 96, 63
    out = bytearray(MAGENTA * (W * H))
    tw, th, tpx = image(mk2, IMGDIR_MK2, art)
    assert (tw, th) == (72, 55)
    if round_from is not None:
        rw, rh, rpx = image(mk2, IMGDIR_MK2, round_from)
        assert (rw, rh) == (tw, th)
        tpx = round_corners(tpx, tw, th, rpx)
    overlay(out, W, tpx, tw, th, 0, 4)
    lw, lh, lpx = image(app, IMGDIR_700, LABEL_700)
    assert (lw, lh) == (104, 63)
    cols = [x for x in range(64, lw) for y in range(lh) if lpx[(y * lw + x) * 2:(y * lw + x) * 2 + 2] != MAGENTA]
    assert cols and min(cols) >= 68 and max(cols) < W, "label line must sit right of the toggle"
    for y in range(lh):
        for x in range(64, W):
            o = (y * lw + x) * 2
            if lpx[o:o + 2] != MAGENTA:
                out[(y * W + x) * 2:(y * W + x) * 2 + 2] = lpx[o:o + 2]
    return W, H, bytes(out)


def perform_nodes(app):
    """{index: (rom address, type)} of the stock perform screen tree."""
    tab = ram2rom(u32(app, PERF_DESC + 0x38))
    out = {}
    for i in range(PERF_COUNT):
        r = ram2rom(u32(app, tab + 4 * i))
        out[i] = (r, app[r - BASE])
    return out


def build(app_in, mk2_in):
    app = bytearray(app_in)
    mk2 = bytes(mk2_in)
    chain = None
    if not CHAIN:
        assert len(app) == 0x091bd788 - BASE, "unexpected XDJ-700 image size"

        # ---- sanity: original bytes at patch sites
        assert app[LOOKUP_FN - BASE:LOOKUP_FN - BASE + 16].hex() == '124f11444a8b04e21842fb7223344589'
        assert u32(app, TOUCH_LIT) == TOUCH_FN
        assert u32(app, perform_refresh_slot(app)) == REFRESH_FN
        assert set(app[0x080f43b4 - BASE:0x08100000 - BASE]) == {0xff}
        first_id, append, hc_items, tw_orig, ui_orig = N_IMG_700, APPEND, HC_ITEMS, TOUCH_FN, REFRESH_FN
    else:
        import json
        chain = json.load(open(CHAIN))
        assert len(app) >= 0x091bd788 - BASE, "BJ_CHAIN: not an XDJ-700 v1.15 app"
        assert set(app[CAVE - BASE:0x080f5300 - BASE]) == {0xff}, "our cave (0x080f4400..0x080f5300) not free"
        prev_lookup = chain['ext_lookup']
        lits = [a for a in range(0x080f43b4, 0x08100000, 4) if u32(app, a) == prev_lookup]
        assert len(lits) == 1, f"literal holding the previous lookup {prev_lookup:#x} not unique: {[hex(x) for x in lits]}"
        first_id = chain['CMAX']
        append = (BASE + len(app) + 0xff) & ~0xff
        hidden = {chain[k] for k in ('NREC', 'NDASH') if k in chain}
        hc_items = [h for h in HC_ITEMS if h not in hidden]
        tw_orig, ui_orig = u32(app, TOUCH_LIT), u32(app, perform_refresh_slot(app))
    assert u32(app, PERF_DESC + 0x3c) == PERF_COUNT
    nodes = perform_nodes(app)
    lab_rom, lab_t = nodes[IDX_LABEL]
    assert lab_t == 1 and app[lab_rom - BASE:lab_rom - BASE + 24].hex() == \
        '01000000010000000e00e40070010000ff00ffff01000000', "label node"
    assert nodes[IDX_BJROW][1] == 5 and all(nodes[g][1] == 6 for g in BJ_GROUPS)
    assert nodes[216][1] == 5 and all(nodes[i][1] in (1, 6) for i in HC_ITEMS)

    # ---- new images (ids 1019..)
    imgs = []                                  # (w, h, pixels, name)
    pad_ids = []
    for p, art in enumerate(PAD_ART):
        ids = []
        for a in art + (art[0] + 2,):   # +2 = the MK2 faded/disabled art (normal, +1 pressed, +2 faded)
            w, h, px = compose_pad(mk2, a, PAD_CONN[p])
            ids.append(first_id + len(imgs))
            imgs.append((w, h, px, f'pad{p}_mk2_{a}'))
        pad_ids.append(ids)             # [normal, pressed, orange, orange-pressed, faded]
    tog_ids = []
    # HC toggles keep their art; BJ toggles (613/614) borrow the rounded corners of the
    # matching HC art (610/611) so the button looks the same in both modes.
    round_src = {TOGGLE_ART[2]: TOGGLE_ART[0], TOGGLE_ART[3]: TOGGLE_ART[1]}
    for a in TOGGLE_ART:
        w, h, px = compose_toggle(mk2, app, a, round_from=round_src.get(a))
        tog_ids.append(first_id + len(imgs))
        imgs.append((w, h, px, f'toggle_mk2_{a}'))

    # every image width must be a multiple of 8 px (16-byte pitch), as all 1019 stock
    # images are; otherwise the hardware 2D blitter skews the image into diagonal lines.
    assert all(w % 8 == 0 and len(px) == w * h * 2 for w, h, px, _ in imgs), \
        [(w, h, n) for w, h, px, n in imgs if w % 8]

    # ---- append the images compressed (img_lz.py) and build the extension directory.
    # Each image is a stream, the pads of PAD_DELTA_BASE a delta on their base pad's stream (the lookup unpacks the
    # base, then the delta); the lookup unpacks an id of ours into ONE buffer, SLOT, unless SLOT holds it already
    # (LAST). One buffer is enough: the 700 reads an image's pixels only right after looking it up, in the same call
    # (the image draw FUN_08d255d2 -> FUN_08c2ee6c hands them to the 2D engine and waits for its end). Every record
    # points at SLOT. Record i lives at EXTDIR + i*44 with the stock layout: w@+4 h@+6 fmt@+24 doff@+32 (doff is
    # relative to the stock directory base, as the lookup adds 0x08100000).
    pix = [list(struct.unpack(f'<{w * h}H', px)) for w, h, px, _ in imgs]
    base_of = [None] * len(imgs)
    for p, bp in PAD_DELTA_BASE.items():
        for s in range(5):
            base_of[pad_ids[p][s] - first_id] = pad_ids[bp][s] - first_id
    assert all(b is None or (base_of[b] is None and len(pix[b]) == len(pix[i])) for i, b in enumerate(base_of))
    streams = [img_lz.encode(pix[i], pix[b] if b is not None else None) for i, b in enumerate(base_of)]
    slists = img_lz.chains(streams, base_of)
    for i in range(len(imgs)):
        assert img_lz.decode_chain(streams, slists[i], len(pix[i])) == pix[i], imgs[i][3]
    app += b'\x00' * (append - BASE - len(app))
    saddr = []
    for s in streams:
        app += b'\x00' * (-len(app) % 4)
        saddr.append(BASE + len(app))
        app += s
    app += b'\x00' * (-len(app) % 4)
    lists = []                                 # per image its stream list: the base's stream, then its own; 0 ends it
    for c in slists:
        lists.append(BASE + len(app))
        app += b''.join(p32(saddr[k]) for k in c) + p32(0)
    ctab = BASE + len(app)                     # per image its stream list
    app += b''.join(p32(a) for a in lists)
    last = BASE + len(app)                     # the tag of the image SLOT holds, -1 none
    app += p32(0xffffffff)
    app += b'\x00' * (-len(app) % 32)
    slot, slot_sz = BASE + len(app), max(w * h * 2 for w, h, *_ in imgs)
    app += bytes(slot_sz)
    recs = bytearray(44 * len(imgs) + 4)
    for i, (w, h, px, name) in enumerate(imgs):
        r = i * 44
        recs[r + 4:r + 6], recs[r + 6:r + 8] = p16(w), p16(h)
        recs[r + 24] = 2                       # RGB565, no alpha plane
        recs[r + 28:r + 32] = p32(i * 44)
        recs[r + 32:r + 36] = p32(slot - IMGDIR_700)
    raw_bytes, lz_bytes = sum(len(px) for _, _, px, _ in imgs), sum(len(s) for s in streams)
    assert BASE + len(app) < 0x09600000 - 0x100000, "appended data must stay well below BSS"
    put(app, EXTDIR, recs)
    assert EXTDIR + len(recs) <= CAVE_END

    # ---- retarget existing nodes (.data initial values; same count, same order)
    # toggle: the label image node shows the 96x63 toggle (bounds come from this image)
    put(app, lab_rom + 12, p32(tog_ids[0]))
    # beat jump pads: container 140's six groups, each with six image children
    mem = sorted(nodes.items(), key=lambda kv: kv[1][0])
    pos = {i: k for k, (i, _) in enumerate(mem)}

    def group_kids(g):
        return [mem[pos[g] + 1 + k][0] for k in range(6)]

    # ---- slip beat-loop swap table, built FIRST from the stock descriptors (before the pad
    #      retargeting below overwrites container 140's children). node 97 serves as the beat
    #      loop row in both modes; when SLIP is active ui_wrapper repaints its six columns with
    #      container 140's slip values (1/8,1/4,1/2,1,1/3,3/4). 36 entries (idx, norm, slip),
    #      paired by column x so highlight state carries over.
    def col_sorted(groups):
        return sorted(groups, key=lambda g: u16(app, nodes[group_kids(g)[0]][0] + 8))

    swap = bytearray()
    for ng, sg in zip(col_sorted(NORMAL_GROUPS), col_sorted(BJ_GROUPS)):
        nk, sk = group_kids(ng), group_kids(sg)
        assert u16(app, nodes[nk[0]][0] + 8) == u16(app, nodes[sk[0]][0] + 8)   # same x column
        for n, s in zip(nk, sk):
            assert nodes[n][1] == 1 and nodes[s][1] == 1
            swap += p16(n) + p16(u32(app, nodes[n][0] + 12)) + p16(u32(app, nodes[s][0] + 12))
    assert len(swap) == 36 * 6
    assert SWAPTAB >= EXTDIR + len(recs) and SWAPTAB + len(swap) <= CAVE_END
    put(app, SWAPTAB, swap)

    for p, g in enumerate(BJ_GROUPS):
        kids = [mem[pos[g] + 1 + k][0] for k in range(6)]
        assert [nodes[k][1] for k in kids] == [1] * 6
        # states 0..3 = normal/pressed/orange/orange-pressed; 4,5 = faded (SLIP + loop active)
        states = [pad_ids[p][0], pad_ids[p][1], pad_ids[p][2], pad_ids[p][3], pad_ids[p][4], pad_ids[p][4]]
        for k, img_id in zip(kids, states):
            r = nodes[k][0]
            assert u16(app, r + 10) == 150      # stock y of the dormant row
            put(app, r + 8, p16(PAD_X[p]) + p16(ROW_Y) + p32(img_id))

    # ---- code
    syms = dict(EXTDIR=EXTDIR, CMAX=first_id + len(imgs), VAR_BJ=VAR_BJ, TOG0=tog_ids[0],
                IDX_LABEL=IDX_LABEL, IDX_BJROW=IDX_BJROW, IDX_BLOOP=IDX_BLOOP,
                SLIP_PREV=SLIP_PREV, SLIP_FLAG=SLIP_FLAG, SWAPTAB=SWAPTAB,
                **{f'P{i}': g for i, g in enumerate(BJ_GROUPS)},
                **{f'H{i}': h for i, h in enumerate(hc_items)}, HCN=len(hc_items),
                TW_ORIG=tw_orig, UI_ORIG=ui_orig,
                BZ_CTAB=ctab, BZ_LAST=last, BZ_SLOT=slot, BZ_TAG0=0, SLOT=slot, SLOT_SZ=slot_sz, LAST=last, CTAB=ctab,
                RAW_BYTES=raw_bytes, LZ_BYTES=lz_bytes)
    source = open(os.path.join(HERE, 'patch.s')).read()
    if chain is not None:
        syms.update(FIRST=first_id, PREV_LOOKUP=prev_lookup)
        a0 = source.index('ext_lookup:\n')
        a1 = source.index('; ---------------------------------------------------------------------------\n; touch_wrapper(')
        source = source[:a0] + EXT_LOOKUP_CHAINED + source[a1:]
        hl = '    .word H0, H1, H2, H3, H4, H5, H6, H7\n'
        assert source.count(hl) == 1
        source = source.replace(hl, '    .word ' + ', '.join(f'H{i}' for i in range(len(hc_items))) + '\n')
    source = lookup_source(source)
    asm = Asm(CODE, syms)
    asm.src(source)
    code = asm.assemble()
    assert CODE + len(code) <= EXTDIR, "code too large"
    put(app, CODE, code)
    put(app, VAR_BJ, p32(0) * 4)        # VAR_BJ at CAVE+0, SLIP_PREV at CAVE+4, both start 0
    L = asm.labels

    # ---- patches
    # 1. image lookup -> extended lookup (keep 'sts.l macl,@-r15'); chained: in front of the previous one
    if chain is None:
        put(app, LOOKUP_FN + 2, bytes.fromhex('01d1') + bytes.fromhex('2b41') + bytes.fromhex('0900'))
        put(app, LOOKUP_FN + 8, p32(L['ext_lookup']))
    else:
        put(app, lits[0], p32(L['ext_lookup']))
    # 2. touch handler literal -> wrapper
    put(app, TOUCH_LIT, p32(L['touch_wrapper']))
    # 3. perform refresh (the screen table in use) -> wrapper
    put(app, perform_refresh_slot(app), p32(L['ui_wrapper']))

    info = dict(labels=L, listing=asm.listing, code=code, pad_ids=pad_ids, tog_ids=tog_ids,
                imgs=imgs, syms=syms, streams=streams, stream_addr=saddr, base_of=base_of)
    return app, info


if __name__ == '__main__':
    app_in = open(sys.argv[1], 'rb').read()
    mk2_in = open(sys.argv[2], 'rb').read()
    out, info = build(app_in, mk2_in)
    open(sys.argv[3], 'wb').write(out)
    if CHAIN:
        import json
        json.dump({**info['syms'], **info['labels']}, open(sys.argv[3] + '.syms.json', 'w'), indent=0)
    print(f"wrote {sys.argv[3]}: {len(out)} bytes (+{len(out) - len(app_in)}), "
          f"{len(info['imgs'])} new images ({info['syms']['RAW_BYTES']} B as {info['syms']['LZ_BYTES']} B compressed "
          f"+ a {info['syms']['SLOT_SZ']} B buffer), code {len(info['code'])} bytes, node tree count unchanged")
    for k in ('ext_lookup', 'touch_wrapper', 'ui_wrapper'):
        print(f"  {k} @ {info['labels'][k]:#010x}")
