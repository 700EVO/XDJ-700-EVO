#!/usr/bin/env python3
"""XDJ-700 v1.15: BEAT JUMP page 2 (8/16/32 Beat) with a CDJ-3000-style page button on the PERFORM screen.

A chained stage of the Beat Jump project: it runs on an app that already has the beat-jump mod (build_mod.py's output,
whose pads are << 1 / >> 1 / << 2 / >> 2 / << 4 / >> 4 = page 1) -- or, for testing the storage alone, on the stock app.
PART 1 (always): a word VAR_RANGE (0 = page 1, 1 = page 2), kept in the flash settings record byte 7 bit 7 (free;
the other users of the record: waveform colour byte 5 bits 6..7, quantize byte 5 bits 3..5, playhead byte 7 bit 3, brake byte 7 bits 4..6) by
packer / unpacker hooks chained in front of whatever earlier stages installed. No MYSETTING / LINK. (There is no UTILITY
row for the range: the page button on the PERFORM screen sets it. The pages are 1/2/4 <-> 8/16/32, see PAGE2 below.)
PART 2 (with the stock + MK2 apps given): the pads' page 2 art, the page button, the jump distance:
* the 30 page-2 pad images (6 pads x 5 states) as deltas on build_mod's pads: the MK2's own << 8 / >> 8 / << 16 /
  >> 16 / << 32 / >> 32 art (a 64 can be made from them, range_art.pad64, unused).
* the page button [1 | 2] (range_art.page_button: the CDJ-3000's layout in the toggle's own colours, corners and the
  700's pad digit font), 72 x 26 at panel (14, 201): centred above the HOT CUE / BEAT JUMP toggle, as wide as its body
  (68 px), 5 px above it, in the toggle's colours and corner radius, only as high as its text needs. It is drawn by the
  row label's own nodes: the PERFORM
  tree's 141 ("BEAT LOOP ---", image 0x16e, 104 x 53 at (14, 150)) and 142 ("BEAT JUMP ---", 0x16d, 104 x 63 at
  (13, 145); the stock shows one or the other), whose images get a copy 24..37 rows taller with the button composed
  below the label. The descriptors stay stock; the refresh gives each node the label + page image in BEAT JUMP mode
  and the stock label back in HOT CUE mode (the page button shows in BEAT JUMP mode only).
  (The tree's one dormant image node, 220, is the 8 hot cues stage's connector line in the Combined build.)
* rg_touch (the touch chain head, in front of whatever is installed): on the PERFORM screen (UI mode 7) in BEAT JUMP
  mode a touch in the button takes the region (0x29), flips VAR_RANGE and writes the flash settings record (the
  packer FUN_08d69b92, as the Shortcut Screen's quick settings do); held it stays swallowed; everything else goes on.
* rg_ui (the PERFORM refresh, in front of build_mod's): after the previous refresh it sets the engine's jump table
  for the page shown (refresh_jtab x1 / x8 - the stock table holds 1 / 2 / 4 for the Rev1/2/4, Fwd1/2/4 keys, the
  pads say 1/2/4 and 8/16/32), on a page change swaps the 36 pad children's images (SetImage), and sets the two
  label nodes' images to label + page button (BEAT JUMP mode) or the stock label (HOT CUE mode) when they differ.
* refresh_jtab(r4 = multiplier): rescales the table copy when the multiplier differs from the one it holds (JT_CUR).
  The main screen's arrows (stage 3) call it with 1 from their refresh, so they jump one beat on any page.
* the pads whose jump is not buffered yet are greyed (rg_grey, at the end of rg_ui, after the table is set: the counts
  are the page shown's). bj_avail(direction) asks the beats available that way exactly as the deck's beat
  jump FUN_08d42f80 asks before it jumps or moves a loop (it refuses at 0x08d433aa when the count is larger): a loop on
  -> the loop-move getter FUN_08d2e876(direction, current hot cue, hot loop), else the jump getter
  FUN_08d2e856(direction, quantized). Both read the engine's buffer (min(buffered, track) + 2 frames in beats): the
  stock engine's, or on route B, through the stage-20 shims, the copied MK2 engine's streaming window (forward its
  read-ahead, backward the reverse buffer, about 25..29 s once it is full). A pad is greyed while a track is loaded,
  BEAT JUMP mode is on and its count (table entry pad + 1) is larger than what its direction has; greyed, its four lit
  states (normal, pressed, orange, orange pressed) show its faded image (the XDJ-1000MK2's own faded pad, the state
  build_mod shows with SLIP and a loop), set with SetImage only where a child's image differs. A press is not stopped:
  the deck's own guard refuses the jump as before (nothing happens, as on the XDJ-1000MK2), and a pad greyed a moment
  too long still jumps. bj_avail is exported for the arrows (stage 3).
PART 3 is the table: FUN_08d42f80 reads the beat-jump table at 0x080b7d18 (pool word 0x08d4343c, uncached alias),
8-byte entries, +0 = beat count, +4 = direction, +0 passed straight to the jump FUN_08d436ac; the pool word is
repointed at our writable copy.

usage: build_range.py <in app> <out app> [<stock app> <mk2 app>]
BJR_CHAIN=<build_mod's .syms.json> (environment; the Combined build): build_mod ran chained behind other stages.
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import range_art

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc                     # data ROM -> RAM offset
IMG_END = 0x091bd788                            # stock image end

# ---- stock addresses (settings record), as in the Tweaks project
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)          # mov.l @(1,pc),r0 / jmp @r0 / nop
MODE_VAR = 0x0ba371d4                           # UI mode (1 main, 7 perform)
GETNODE = 0x08db57b4                            # (screen, index) -> node object (0 if none); +0x44 its image id
IMG_OFF = 0x44

# ---- the beat jump's buffer check (the deck's beat jump FUN_08d42f80, its guard at 0x08d433aa)
JUMP_AVAIL = 0x08d2e856                         # (direction 1 back / 0 forward, quantized) -> beats available
LOOP_AVAIL = 0x08d2e876                         # (direction, current hot cue, hot loop) -> beats a loop can move
LOOP_ON = 0x08d3ba02                            # () -> a loop is on (0x0b6c3d4c)
HOTLOOP_ON = 0x08d3ba0e                         # (hot cue) -> its hot loop is on
QUANT_ON = 0x08cf4340                           # () -> QUANTIZE on
CUR_HC = 0x0b6c41dc                             # the current hot cue
LMODE, LSUB = 0x0b6c3e7c, 0x0b6c3e80            # mode 1 with sub 3 / 4 / 9 / 10: the deck's loop-move kind 5
PSTATE = 0x0b6c4264                             # the deck's state: 0 no track, 3 playing, 4 looping, 8 ...
QBLOCK = 0x0b6c4282                             # (byte) != 0: no quantized jump

# ---- the page button
PAGE_NODES = [141, 142]                         # the beat loop row's label nodes: "BEAT LOOP ---" / "BEAT JUMP ---"
LABEL_IMGS = [0x16e, 0x16d]                     # their stock images (104 x 53 at (14, 150) / 104 x 63 at (13, 145))
# The button's panel place: x 14 = the toggle's body (node 145 at x 14, its MK2 art's 68-px body at its column 0: on
# screen x 18..85), y 201..226 = 5 px above the toggle's top border (panel 232; the toggle art
# starts 4 rows into its image). The panel's origin on screen is (4, 4) (measured: node 220 at (18, 187) drew at
# (22, 191), the toggle's border at (18, 236)).
PAGE_X, PAGE_Y = 14, 201
PERF_ORIGIN = (4, 4)
PB_W, PB_H, PB_BODY = range_art.PB_W, range_art.PB_H, range_art.PB_BODY
REG_P = 0x29                                    # our touch region (build_mod's 0x20..0x26, the arrows' 0x27 / 0x28)
# Page 1 = build_mod's 1 2 4 (the stock jumps), page 2 = 8 16 32 (the table x8). There is no 64: the MK2-engine
# builds (8 Hot Cue Preload, route B) refuse a 64-beat jump: the deck's own guard (FUN_08d42f80 at 0x08d433aa: beats available in that direction, from
# the position model 0x09d24340 via FUN_08d2e856 / FUN_08d2e876 = min(remaining, buffer / 2) + 2 beats, must be >= the
# count) sees that engine's streaming window (16..30 s) and says no, both ways. The stock engine's window is the loaded
# track. range_art.pad64 stays in the source, unused.
PAGE2 = [8, 8, 16, 16, 32, 32]                  # page 2's pads
MULT = [1, 8]                                   # the jump table's multiplier per page (stock entries 1 / 2 / 4)
DIRS = ['<<', '>>'] * 3
# our images' unpack slot: free RAM above the image (build_mod's 13 KB buffer is too small for the 104 x 82 labels);
# BJR_SLOT (environment) moves it. Default 0x09510000: above the arrows' slot (0x09500000, 56 KB), below the Colored
# Waveforms tables at 0x09520000 (nothing of the stock or the other mods in between).
SLOT_R = int(os.environ.get('BJR_SLOT', '0x09510000'), 16)
# BJR_GATE=1 (environment; the Combined build): the GATE button of the gated hot cues. In HOT CUE
# mode the page button's place shows GATE (off: dark, on: lit) and a touch there toggles VAR_GATE and packs the flash
# settings record (remembered: byte 5 bit 7, packed / read by the Tweaks stage GATE CUE - Tweaks src/build_gate.py,
# Combined s15i - with the UTILITY row GATE CUE on the same word; a flash record without the bit reads OFF). The engine part
# is the DSP mod's own8 (stage 20): it reads VAR_GATE and writes GATE_ENG = 1; without it (the 'full' variant) GATE_ENG
# stays 0 and HOT CUE mode keeps the stock label (no button, no touch). Unset: no GATE code is built.
# The four words (VAR_GATE, GATE_ENG, G_STATE, G_SLOT) are this stage's (syms); the Tweaks stage takes them.
GATE = os.environ.get('BJR_GATE') == '1'
# The 4 GATE streams (~2.8 KB) do not fit the free end of this stage's page and one page more would move every later
# stage (the QUANTIZE BEAT VALUE page is pinned by stage 20): they go in two low cave runs no stage uses (0xff in
# every finished variant: the free tails of the arrows stage's runs 4 and 5, which make.sh takes out of its BJA_CAVE;
# 0x080ff000.. is the wide waveform's, 0x080fe200..0x080fe900 the LINK stage's reserve)
GATE_CAVE = [(0x080fc880, 0x080fd000), (0x080fe900, 0x080ff000)]

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B

DO_PADS = len(sys.argv) > 4
CHAIN = os.environ.get('BJR_CHAIN')
BM = BM_PAD_IDS = None
if DO_PADS:
    import build_mod as bm
    import img_lz
    _mk2 = open(sys.argv[4], 'rb').read()
    _stock = open(sys.argv[3], 'rb').read()
    if CHAIN:
        BM = json.load(open(CHAIN))
    else:
        _bm_app, _bm_info = bm.build(_stock, _mk2)
        assert bytes(_bm_app) == bytes(src), "build_range input is not this build_mod's output"
        BM = {**_bm_info['syms'], **_bm_info['labels']}
    # build_mod's image order: 6 pads x 5 states (normal, pressed, orange, orange-pressed, faded), then the toggles
    _first = BM.get('FIRST', bm.N_IMG_700)
    BM_PAD_IDS = [[_first + 5 * p + s for s in range(5)] for p in range(6)]
    assert BM['TOG0'] == _first + 30
    if not CHAIN:
        assert BM_PAD_IDS == _bm_info['pad_ids']
    assert [a[0] for a in bm.PAD_ART] == [765, 747, 768, 750, 774, 756], "build_mod's pads are not 1/2/4"

AREA = (B + len(img) + 0xfff) & ~0xfff          # our page: the first page after the input image
AREA_END = AREA + (0x8000 if DO_PADS else 0x1000)   # room for the page-2 pads (compressed) and the page button
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def p16(v): return (v & 0xffff).to_bytes(2, 'little')
def p32(v): return (v & 0xffffffff).to_bytes(4, 'little')


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "our cave page is not free"

cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur; cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ---- data
VAR_RANGE = alloc(4); put32(VAR_RANGE, 0)       # page 1 until the settings record is read at boot

# ---- settings-record packer / unpacker chain state
PACK_HOOKED = [u16(REC_PACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
UNPACK_HOOKED = [u16(REC_UNPACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
if not PACK_HOOKED:
    assert [u16(REC_PACK + 2 * i) for i in range(5)] == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "packer prologue"
if not UNPACK_HOOKED:
    assert [u16(REC_UNPACK + 2 * i) for i in range(6)] == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43], "unpacker prologue"
pack_next = u32(REC_PACK + 6) if PACK_HOOKED else 'rg_pack_replay'
unpack_next = u32(REC_UNPACK + 8) if UNPACK_HOOKED else 'rg_unpack_replay'

# ---- code PART 1: the storage
ASM = f"""
rg_pack:                            ; packer entry: byte 7 bit 7 of the CURRENT record = VAR_RANGE
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                         ; r2 = index * 40
    mov.l S_buf,r1
    add r1,r2                       ; r2 -> record buffer
    mov.l S_var,r1
    mov.l @r1,r3
    mov #1,r0
    and r0,r3                       ; r3 = VAR_RANGE & 1
    shll r3
    shll r3
    shll r3
    shll r3
    shll r3
    shll r3
    shll r3                         ; r3 <<= 7  (0x80 if set)
    mov.b @(7,r2),r0
    and #127,r0                     ; clear bit 7
    or r3,r0
    mov.b r0,@(7,r2)
    mov.l S_pack_next,r0
    jmp @r0
    nop
rg_pack_replay:                     ; (no earlier hook) the displaced pushes, then the packer body
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l S_pack_cont,r0
    jmp @r0
    nop

rg_unpack:                          ; reader: record bytes r4, flag r5 (0 = no record) -> VAR_RANGE = byte 7 bit 7
    mov #0,r3
    tst r5,r5
    bt rg_unpack_put
    mov.b @(7,r4),r0
    extu.b r0,r0
    shlr2 r0
    shlr2 r0
    shlr2 r0
    shlr r0                         ; r0 >>= 7
    and #1,r0
    mov r0,r3
rg_unpack_put:
    mov.l S_var,r1
    mov.l r3,@r1
    mov.l S_unpack_next,r0
    jmp @r0
    nop
rg_unpack_replay:                   ; (no earlier hook) push r13,r14,pr; tst r5; bt/s skip; mov r4,r13
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    tst r5,r5
    bt/s rg_unpack_skip
    mov r4,r13
    mov.l S_unpack_cont,r0
    jmp @r0
    nop
rg_unpack_skip:
    mov.l S_unpack_skip,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_var:
    .long {VAR_RANGE:#x}
S_pack_next:
    .long {pack_next if isinstance(pack_next, str) else hex(pack_next)}
S_pack_cont:
    .long {REC_PACK_CONT:#x}
S_unpack_next:
    .long {unpack_next if isinstance(unpack_next, str) else hex(unpack_next)}
S_unpack_cont:
    .long {REC_UNPACK_CONT:#x}
S_unpack_skip:
    .long {REC_UNPACK_SKIP:#x}
"""

code_addr = alloc(0x200, 4)
a = Asm(code_addr, {})
a.src(ASM)
code = a.assemble()
assert len(code) <= 0x200, hex(len(code))
put_bytes(code_addr, code)
L = a.labels

# ---- packer / unpacker hooks
assert REC_PACK % 4 == 2 and ((REC_PACK & ~3) + 8) == REC_PACK + 6 and REC_UNPACK % 4 == 0
if PACK_HOOKED:
    put32(REC_PACK + 6, L['rg_pack'])
else:
    put_bytes(REC_PACK, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['rg_pack']))
if UNPACK_HOOKED:
    put32(REC_UNPACK + 8, L['rg_unpack'])
else:
    put_bytes(REC_UNPACK, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L['rg_unpack']))

# ================================================================================================
# PART 2: page 2's pads (16/32/64), the page button, the jump distance (chained in front of build_mod)
# ================================================================================================
if DO_PADS:
    # the MK2 pad art (normal, pressed, orange, orange-pressed; faded = normal + 2) by direction and number
    ART = {('<<', 4): (774, 775, 588, 589), ('>>', 4): (756, 757, 570, 571),
           ('<<', 8): (777, 778, 591, 592), ('>>', 8): (759, 760, 573, 574),
           ('<<', 16): (762, 763, 576, 577), ('>>', 16): (744, 745, 558, 559),
           ('<<', 32): (771, 772, 585, 586), ('>>', 32): (753, 754, 567, 568)}
    assert bm.PAD_ART[4] == ART[('<<', 4)] and bm.PAD_ART[5] == ART[('>>', 4)]
    CMAX_M = BM['CMAX']                                  # build_mod's image count; our ids start here
    BM_LOOKUP = BM['ext_lookup']
    # the one literal holding build_mod's lookup: the lookup head's (standalone) or an earlier stage's continuation
    LK_LITS = [a_ for a_ in list(range(0x080f43b4, 0x08100000, 4)) + [bm.LOOKUP_FN + 8] if u32(a_) == BM_LOOKUP]
    assert len(LK_LITS) == 1, f"literal holding build_mod's lookup {BM_LOOKUP:#x} not unique: {[hex(x) for x in LK_LITS]}"
    assert CHAIN or LK_LITS == [bm.LOOKUP_FN + 8], "build_mod lookup patch not found"

    def cp(art, s, conn):
        """the MK2 pad art `art` in state s (0..4) composed for a pad with / without the connector: (w, h, pixels)"""
        a_ = (art + (art[0] + 2,))[s]
        w, h, px = bm.compose_pad(_mk2, a_, conn)
        return w, h, list(struct.unpack(f'<{w * h}H', px))

    def pad_pixels(p, s):
        """page 2's pad at position p (0..5) in state s: (w, h, pixels)"""
        d, n, conn = DIRS[p], PAGE2[p], bm.PAD_CONN[p]
        # page 2 is 8/16/32 (PAGE2); there is no 64-beat branch (the MK2-engine builds refuse 64-beat jumps, see PAGE2);
        # range_art.pad64 stays in the source, unused
        assert n in (8, 16, 32), f"page 2 pad {n}: only 8/16/32 (a 64 needs range_art.pad64, dropped 2026-11-08)"
        return cp(ART[(d, n)], s, conn)

    # compose the 30 images (6 pads x 5 states). Each is stored as a delta (img_lz.py) on build_mod's base pad of its
    # kind and state (whole there, see its PAD_DELTA_BASE): << on << 1, >> with the connector on >> 1, >> 32 on >> 4.
    # The page-2 art differs from it in the number and a few anti-aliased pixels of the top strip. Our lookup unpacks
    # the base (build_mod's stream), then the delta, into our own slot SLOT_R (RAM; build_mod's
    # buffer is too small for the labels below); the tag word LAST is shared with build_mod (our tags from TAG0_R on,
    # build_mod's are its indices 0..33), so the same id again unpacks nothing in either stage.
    R_BASE = [0, 1, 0, 1, 0, 5]
    TAG0_R = 0x40
    pad8_ids, new_imgs, deltas = [], [], []
    for p in range(6):
        ids = []
        for s in range(5):
            w, h, pix = pad_pixels(p, s)
            bw, bh, bpix = cp(bm.PAD_ART[R_BASE[p]], s, bm.PAD_CONN[R_BASE[p]])
            assert w % 8 == 0 and (bw, bh) == (w, h)
            bidx = BM_PAD_IDS[R_BASE[p]][s] - _first
            blist = u32(BM['CTAB'] + 4 * bidx)              # its stream list: one stream (stored whole), then 0
            assert u32(blist + 4) == 0, "the base pad is a delta itself"
            bstream = u32(blist)
            assert img_lz.decode(bytes(img[bstream - B:bstream - B + img_lz.stream_len(img, bstream - B)]),
                                 w * h) == bpix, "build_mod's base stream is not that pad"
            d = img_lz.encode(pix, bpix)
            assert img_lz.decode(d, w * h, base=bpix) == pix
            ids.append(CMAX_M + len(new_imgs))
            new_imgs.append((w, h, pix))
            deltas.append(([bstream], d))
        pad8_ids.append(ids)
    # the page button: the two row labels' images, taller, with the button composed at panel (PAGE_X, PAGE_Y): four
    # whole streams (mostly transparent: small). page_ids[k * 2 + page - 1] = label node k with page `page` selected.
    nodes = bm.perform_nodes(img)
    label_pos = []
    for k, (n, iid) in enumerate(zip(PAGE_NODES, LABEL_IMGS)):
        r, t = nodes[n]
        x, y, cur_img = struct.unpack_from('<hhH', img, r - B + 8)
        assert t == 1 and cur_img == iid and (x, y) in ((14, 150), (13, 145)), f"node {n}: {(t, x, y, cur_img)}"
        label_pos.append((x, y))
    page_ids = []
    tw, th, tpx = bm.compose_toggle(_mk2, _stock, bm.TOGGLE_ART[2], round_from=bm.TOGGLE_ART[0])   # the toggle, BEAT JUMP selected
    TOG = (tw, th, list(struct.unpack(f'<{tw * th}H', tpx)))
    for k, (iid, (lx, ly)) in enumerate(zip(LABEL_IMGS, label_pos)):
        lw, lh, lpx = bm.image(_stock, bm.IMGDIR_700, iid)
        lpx = list(struct.unpack(f'<{lw * lh}H', lpx))
        ox, oy = PAGE_X - lx, PAGE_Y - ly                # the button inside the label image
        assert lw == 104 and 0 <= ox and ox + PB_W <= lw and 0 < oy < lh and lw % 8 == 0
        assert all(lpx[y * lw + x] == range_art.KEY for y in range(oy, lh) for x in range(ox, ox + PB_W)), \
            f"label {iid:#x} has pixels where the button goes"
        for page in (1, 2):
            w, h, bpx = range_art.page_button(_stock, TOG, page)
            H = oy + h
            pix = lpx + [range_art.KEY] * (lw * (H - lh))
            for yy in range(h):
                for xx in range(w):
                    v = bpx[yy * w + xx]
                    if v != range_art.KEY:
                        pix[(oy + yy) * lw + ox + xx] = v
            s_ = img_lz.encode(pix)
            assert img_lz.decode(s_, lw * H) == pix
            page_ids.append(CMAX_M + len(new_imgs))
            new_imgs.append((lw, H, pix))
            deltas.append(([], s_))
    # The GATE button in the same place of the same two labels (gate_ids[k * 2 + on]): HOT CUE mode's look.
    # Stored as deltas on that label's page-1 image (only the button differs; whole streams would push the image a
    # page further): its base is named ('D', index in deltas) here and resolved when the streams are placed below.
    gate_ids = []
    gate_first = len(deltas)                            # the deltas from here on are the GATE streams (GATE_CAVE)
    if GATE:
        for k, (iid, (lx, ly)) in enumerate(zip(LABEL_IMGS, label_pos)):
            lw, lh, lpx = bm.image(_stock, bm.IMGDIR_700, iid)
            lpx = list(struct.unpack(f'<{lw * lh}H', lpx))
            ox, oy = PAGE_X - lx, PAGE_Y - ly
            for on in (0, 1):
                w, h, bpx = range_art.gate_button(_stock, TOG, on)
                assert (w, h) == (PB_W, PB_H)
                H = oy + h
                pix = lpx + [range_art.KEY] * (lw * (H - lh))
                for yy in range(h):
                    for xx in range(w):
                        v = bpx[yy * w + xx]
                        if v != range_art.KEY:
                            pix[(oy + yy) * lw + ox + xx] = v
                bi = page_ids[2 * k] - CMAX_M               # the label's page-1 image (whole stream)
                assert deltas[bi][0] == [] and new_imgs[bi][:2] == (lw, H)
                bpix = new_imgs[bi][2]
                s_ = img_lz.encode(pix, bpix)
                assert img_lz.decode(s_, lw * H, base=bpix) == pix
                gate_ids.append(CMAX_M + len(new_imgs))
                new_imgs.append((lw, H, pix))
                deltas.append(([('D', bi)], s_))
    SLOT_R_SZ = (max(w * h * 2 for w, h, _ in new_imgs) + 31) & ~31
    assert SLOT_R % 32 == 0 and SLOT_R >= B + len(img) and SLOT_R + SLOT_R_SZ <= 0x09520000, "the slot: free RAM above the image"
    PAGE_TAB = alloc(8 * len(PAGE_NODES))               # per label node: {node, stock image, page 1 image, page 2 image}
    put_bytes(PAGE_TAB, b''.join(p16(n) + p16(iid) + p16(page_ids[2 * k]) + p16(page_ids[2 * k + 1])
                                 for k, (n, iid) in enumerate(zip(PAGE_NODES, LABEL_IMGS))))
    GATE_TAB = None
    if GATE:                                            # per label node: {GATE off image, GATE on image}
        GATE_TAB = alloc(4 * len(PAGE_NODES))
        put_bytes(GATE_TAB, b''.join(p16(gate_ids[2 * k]) + p16(gate_ids[2 * k + 1]) for k in range(len(PAGE_NODES))))
    lists, streams = [], []
    gcave = [list(r) for r in GATE_CAVE]
    for r in gcave if GATE else []:
        assert set(img[r[0] - B:r[1] - B]) == {0xff}, f"GATE cave {r[0]:#x}..{r[1]:#x} is not free"
    for i_, (bases, d) in enumerate(deltas):
        bases = [streams[b[1]] if isinstance(b, tuple) else b for b in bases]   # ('D', i): delta i's stream
        if i_ >= gate_first:                            # a GATE stream: first fit in GATE_CAVE
            r = next(r for r in gcave if ((r[0] + 3) & ~3) + len(d) <= r[1])
            a_ = (r[0] + 3) & ~3; r[0] = a_ + len(d)
        else:
            a_ = alloc(len(d), 4)
        put_bytes(a_, d); streams.append(a_)
        l_ = alloc(4 * (len(bases) + 2)); put_bytes(l_, b''.join(p32(x) for x in bases) + p32(a_) + p32(0)); lists.append(l_)
    CTAB_R = alloc(4 * len(deltas))                     # per image its stream list
    put_bytes(CTAB_R, b''.join(p32(l_) for l_ in lists))
    LZ_R = sum(len(d) for _, d in deltas)
    pad_recs = bytearray(44 * len(new_imgs) + 4)
    for i, (w, h, pix) in enumerate(new_imgs):
        r = i * 44
        pad_recs[r + 4:r + 6], pad_recs[r + 6:r + 8] = p16(w), p16(h)
        pad_recs[r + 24] = 2
        pad_recs[r + 28:r + 32] = p32(i * 44)
        pad_recs[r + 32:r + 36] = p32(SLOT_R - bm.IMGDIR_700)
    EXTDIR_R = alloc(len(pad_recs))
    put_bytes(EXTDIR_R, bytes(pad_recs))
    CMAX_R = CMAX_M + len(new_imgs)
    # the PERFORM refresh word of the screen table the manager reads (not the ROM word
    # bm.MODETAB_PTR, dead once a later stage copies the table; here, before stage 17, they are the same word)
    UI_SLOT = bm.perform_refresh_slot(img)
    UI_PREV = u32(UI_SLOT)                              # the refresh installed: build_mod's ui_wrapper standalone
    assert CHAIN or UI_PREV == BM['ui_wrapper']
    TOUCH_PREV = u32(bm.TOUCH_LIT)                      # the touch chain head installed (build_mod's standalone)
    assert CHAIN or TOUCH_PREV == BM['touch_wrapper']

    # PADSWAP: 36 x (pad child node idx, build_mod's page-1 image, our page-2 image). Child order and
    # the 6-state layout [normal,pressed,orange,orange-pressed,faded,faded] match build_mod's pad loop.
    mem = sorted(nodes.items(), key=lambda kv: kv[1][0])
    posn = {i: k for k, (i, _) in enumerate(mem)}
    padswap = bytearray()
    for p, g in enumerate(bm.BJ_GROUPS):
        kids = [mem[posn[g] + 1 + k][0] for k in range(6)]
        s0 = [BM_PAD_IDS[p][i] for i in (0, 1, 2, 3, 4, 4)]
        s1 = [pad8_ids[p][i] for i in (0, 1, 2, 3, 4, 4)]
        for k, i0, i1 in zip(kids, s0, s1):
            padswap += p16(k) + p16(i0) + p16(i1)
    assert len(padswap) == 36 * 6
    PADSWAP = alloc(len(padswap)); put_bytes(PADSWAP, bytes(padswap))
    RANGE_PREV = alloc(4); put32(RANGE_PREV, 0)         # last page the refresh painted (0 = page 1, as built)

    PAGE_SX, PAGE_SY = PAGE_X + PERF_ORIGIN[0], PAGE_Y + PERF_ORIGIN[1]   # the touch rectangle, screen coordinates

    # PART 3: the jump DISTANCE. FUN_08d42f80 reads a beat-jump table at 0x080b7d18 (only reader;
    # pool word 0x08d4343c holds the uncached alias 0xa80b7d18): 8-byte entries, +0 = beat count
    # (1/2/4), +4 = direction, and +0 is passed straight to the jump FUN_08d436ac. We repoint that
    # pool word at a writable copy and scale +0 by the multiplier wanted (x1 page 1 and the main screen's arrows,
    # x8 page 2). The engine reads the table uncached, so the copy is written/read through P2.
    JTAB_ROM, JTAB_POOL = 0x080b7d18, 0x08d4343c
    assert u32(JTAB_POOL) == (0xa0000000 | JTAB_ROM), "beat-jump table pool word moved"
    JTAB = alloc(0x40, 32)                              # copy of the first 8 entries (64 B)
    put_bytes(JTAB, img[JTAB_ROM - B:JTAB_ROM - B + 0x40])
    JTAB_UNCACHED = 0xa0000000 | JTAB
    JT_CUR = alloc(4); put32(JT_CUR, 1)                 # the multiplier the copy holds (as built: the stock's x1)
    if GATE:                                            # the gate words (own8 reads / writes them, see GATE)
        VAR_GATE = alloc(4); put32(VAR_GATE, 0)         # GATE CUE: 0 off / 1 on (OFF until the record is read)
        GATE_ENG = alloc(4); put32(GATE_ENG, 0)         # 1 = the gated hot cue engine is installed (own8 writes it)
        G_STATE = alloc(4); put32(G_STATE, 0)           # own8's gate session: 0 none, 1 held from pause, 2 playing
        G_SLOT = alloc(4); put32(G_SLOT, 0)             # own8's gate session: the hot cue (1..8) it returns to

    # code: our image lookup (ids CMAX_M..CMAX_R-1 here, all others -> build_mod's), the touch head, the refresh
    # wrapper (build_mod's refresh, then the table, the pad swap on a page change, the page button's image).
    # GATE fragments (empty without BJR_GATE)
    GATE_T1 = GATE_T2 = GATE_T3 = GATE_U1 = GATE_U2 = ''
    if not GATE:
        GATE_T1 = "    bt rt_prev                      ; HOT CUE mode: no button\n"
        GATE_U1 = "    bt rg_ui_pi                     ; HOT CUE mode\n"
    else:
        GATE_T1 = ("""    bf rt_rect                      ; BEAT JUMP mode: the page button
    mov.l T_geng,r1
    mov.l @r1,r0
    tst r0,r0
    bt rt_prev                      ; HOT CUE mode without the gate engine: no button
rt_rect:
""")
        GATE_T2 = ("""    mov.l T_bj,r1
    mov.l @r1,r0
    tst r0,r0
    bf rt_page                      ; BEAT JUMP mode: the page
    mov.l T_gate,r1
    mov.l @r1,r0
    xor #1,r0                       ; HOT CUE mode: GATE on / off, then the flash settings record (gt_pack: byte 5 bit 7)
    bra rt_pack
    mov.l r0,@r1
rt_page:
""")
        # The GATE CUE bit of the flash settings record (byte 5 bit 7) is packed / read by the
        # Tweaks stage GATE CUE (Tweaks src/build_gate.py, Combined s15i gt_pack / gt_unpack, the head of the record chain);
        # this stage keeps the button and the four words (VAR_GATE, GATE_ENG, G_STATE, G_SLOT) the Tweaks stage and own8 use
        GATE_T3 = (f"""T_geng:
    .long {GATE_ENG:#x}
T_gate:
    .long {VAR_GATE:#x}
""")
        GATE_U1 = ("""    bf rg_ui_bjm                    ; BEAT JUMP mode
    mov.l U_geng,r0
    mov.l @r0,r0
    tst r0,r0
    bt rg_ui_pi                     ; HOT CUE mode, no gate engine: the stock label
    mov r13,r0
    shll2 r0
    mov.l U_gatetab,r2
    add r0,r2                       ; r2 -> {GATE off image, GATE on image} (r1 stays the PAGE_TAB entry)
    mov.l U_gate,r0
    mov.l @r0,r0
    tst #1,r0
    mov.w @r2,r0                    ; GATE off
    bt rg_ui_gt
    mov.w @(2,r2),r0                ; GATE on
rg_ui_gt:
    bra rg_ui_pi
    mov r0,r9
rg_ui_bjm:
""")
        GATE_U2 = (f"""U_geng:
    .long {GATE_ENG:#x}
U_gate:
    .long {VAR_GATE:#x}
U_gatetab:
    .long {GATE_TAB:#x}
""")
    P2 = bm.lookup_source(bm.EXT_LOOKUP_CHAINED, 'rz') + f"""
; ---- the touch chain head: r4 touching, r5 x, r6 y, r7 raw key buffer. On the PERFORM screen in BEAT JUMP mode a touch
; in the page button takes the region, flips the page and writes the flash record; held it is swallowed; all else goes on.
rg_touch:
    tst r4,r4
    bt rt_prev                      ; a release: the stock resets the region
    mov.l T_region,r1
    mov.l @r1,r0
    cmp/eq #{REG_P},r0
    bt rt_held                      ; still held on the button
    cmp/eq #0x1e,r0
    bf rt_prev                      ; held on another region
    mov.l T_mode,r1
    mov.l @r1,r0
    cmp/eq #7,r0
    bf rt_prev                      ; not the PERFORM screen
    mov.l T_bj,r1
    mov.l @r1,r0
    tst r0,r0
{GATE_T1}    mov.w T_py,r1
    mov r6,r2
    sub r1,r2
    mov #{PB_H},r1
    cmp/hs r1,r2
    bt rt_prev                      ; y outside
    mov r5,r2
    add #-{PAGE_SX},r2
    mov #{PB_BODY},r1
    cmp/hs r1,r2
    bt rt_prev                      ; x outside
    mov.l T_region,r1
    mov #{REG_P},r0
    mov.l r0,@r1                    ; ours
{GATE_T2}    mov.l T_var,r1
    mov.l @r1,r0
    xor #1,r0
    mov.l r0,@r1                    ; the other page
rt_pack:
    sts.l pr,@-r15
    mov.l r14,@-r15
    mov.l T_fpmask,r14
    mov.l T_recpack,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1                         ; the flash settings record (our rg_pack is on its entry chain)
    nop
    mov.l @r15+,r14
    lds.l @r15+,pr
rt_held:
    rts
    nop
rt_prev:
    mov.l T_prev,r1
    jmp @r1
    nop
.align 4
T_region:
    .long {bm.REGION_VAR:#x}
T_mode:
    .long {MODE_VAR:#x}
T_bj:
    .long {BM['VAR_BJ']:#x}
T_var:
    .long {VAR_RANGE:#x}
T_recpack:
    .long {REC_PACK:#x}
T_fpmask:
    .long 0xffe7ffff
T_prev:
    .long {TOUCH_PREV:#x}
T_py:
    .word {PAGE_SY}
.align 4
{GATE_T3}
rg_ui:                              ; perform refresh wrapper: build_mod's refresh, then the table, the pads, the button, the grey
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.l U_prev,r0
    jsr @r0
    nop
    mov.l U_fpmask,r14
    mov.l U_screen,r0
    mov.l @r0,r8
    tst r8,r8
    bt rg_ui_ret
    mov.l U_var,r0
    mov.l @r0,r0
    tst #1,r0
    mov #{MULT[0]},r4
    bt rg_ui_jt
    mov #{MULT[1]},r4
rg_ui_jt:
    bsr refresh_jtab                ; the engine's table for the page shown (rg_grey reads this page's counts)
    nop
    mov.l U_var,r0
    mov.l @r0,r0
    mov #1,r1
    and r1,r0
    mov.l U_prevrange,r1
    mov.l @r1,r2
    cmp/eq r0,r2
    bt rg_ui_page
    mov.l r0,@r1
    mov #0,r13
rg_ui_loop:
    mov r13,r0
    mov #6,r1
    mul.l r1,r0
    sts macl,r3
    mov.l U_padswap,r1
    add r1,r3
    mov.w @r3,r5
    extu.w r5,r5
    mov.l U_var,r1
    mov.l @r1,r0
    mov #1,r1
    and r1,r0
    mov r3,r1
    tst r0,r0
    bt rg_ui_lo
    add #4,r1
    bra rg_ui_ld
    nop
rg_ui_lo:
    add #2,r1
rg_ui_ld:
    mov.w @r1,r6
    extu.w r6,r6
    mov r8,r4
    mov.l U_setimage,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1
    nop
    add #1,r13
    mov r13,r0
    cmp/eq #36,r0
    bf rg_ui_loop
rg_ui_page:                         ; the two row label nodes: label + page button in BEAT JUMP mode, the stock label else
    mov #0,r13
rg_ui_pl:
    mov r13,r0
    shll2 r0
    shll r0
    mov.l U_pagetab,r1
    add r0,r1                       ; r1 -> the entry: node, stock image, page 1 image, page 2 image
    mov.l U_bj,r2
    mov.l @r2,r2
    mov.l U_var,r3
    mov.l @r3,r3
    mov.w @(2,r1),r0
    mov r0,r9                       ; the stock label
    tst r2,r2
{GATE_U1}    mov.w @(4,r1),r0
    mov r0,r9                       ; page 1
    mov #1,r0
    and r3,r0
    tst r0,r0
    bt rg_ui_pi
    mov.w @(6,r1),r0
    mov r0,r9                       ; page 2
rg_ui_pi:
    mov.w @r1,r5
    extu.w r5,r5
    mov r8,r4
    mov.l U_getnode,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1
    nop
    tst r0,r0
    bt rg_ui_pn
    mov r0,r2
    mov #{IMG_OFF},r0
    mov.l @(r0,r2),r1
    cmp/eq r9,r1
    bt rg_ui_pn                     ; already the image wanted
    mov r13,r0
    shll2 r0
    shll r0
    mov.l U_pagetab,r1
    add r0,r1
    mov.w @r1,r5
    extu.w r5,r5
    mov r8,r4
    mov r9,r6
    mov.l U_setimage,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1
    nop
rg_ui_pn:
    add #1,r13
    mov r13,r0
    cmp/eq #{len(PAGE_NODES)},r0
    bf rg_ui_pl
    mov r8,r4                       ; the pads whose jump is not buffered: greyed
    mov.l U_grey,r0
    jsr @r0
    nop
rg_ui_ret:
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 4
U_prev:
    .long {UI_PREV:#x}
U_fpmask:
    .long 0xffe7ffff
U_screen:
    .long {bm.SCREEN_VAR:#x}
U_var:
    .long {VAR_RANGE:#x}
U_bj:
    .long {BM['VAR_BJ']:#x}
U_prevrange:
    .long {RANGE_PREV:#x}
U_padswap:
    .long {PADSWAP:#x}
U_setimage:
    .long {bm.SETIMAGE:#x}
U_getnode:
    .long {GETNODE:#x}
U_pagetab:
    .long {PAGE_TAB:#x}
U_grey:
    .long RG_GREY
{GATE_U2}
refresh_jtab:                       ; r4 = multiplier wanted: rescale the beat-jump table's counts when it differs
    mov.l JT_cur,r1
    mov.l @r1,r0
    cmp/eq r0,r4
    bt rjt_ret
    mov.l r4,@r1
    mov r4,r7
    mov.l JT_orig,r2                ; original table (uncached)
    mov.l JT_mine,r3                ; our copy (uncached)
    mov #1,r4                       ; i = 1 (entries 1..6 are the Rev1/2/4, Fwd1/2/4 jumps)
rjt_loop:
    mov r4,r0
    shll2 r0
    shll r0                         ; r0 = i * 8
    mov r0,r6
    add r2,r6                       ; &orig[i]
    mov r0,r5
    add r3,r5                       ; &mine[i]
    mov.l @r6,r0                    ; orig beat count (+0)
    mul.l r7,r0
    sts macl,r0                     ; count * mult
    mov.l r0,@r5                    ; mine[i] +0 = scaled count
    mov.l @(4,r6),r0               ; orig direction (+4)
    mov.l r0,@(4,r5)
    add #1,r4
    mov #7,r0
    cmp/eq r0,r4
    bf rjt_loop
rjt_ret:
    rts
    nop
.align 4
JT_cur:
    .long {JT_CUR:#x}
JT_orig:
    .long {0xa0000000 | JTAB_ROM:#x}
JT_mine:
    .long {JTAB_UNCACHED:#x}
"""
    C2N = 0x700 if GATE else 0x600                      # (the gate branches)
    code2 = alloc(C2N, 4)
    # the grey: bj_avail (the deck's buffer question) and rg_grey (the pads' images), in a block of their own after code2
    P3 = f"""
; ---- rg_grey(r4 = the PERFORM screen object): the BEAT JUMP pads whose jump is not buffered show their faded image.
; Greyed: a track loaded, BEAT JUMP mode, the pad's count (the jump table entry pad + 1, this page's: rg_ui set the table
; first) larger than bj_avail(its direction). Each pad's children 0..3 (normal, pressed, orange, orange pressed) get the
; page's image of their own state, or greyed the pad's faded one (child 4's); SetImage only where a node's image differs.
rg_grey:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov r4,r8                       ; r8 = the screen object
    mov #0,r9                       ; r9 = the greyed pads (bit p = pad p)
    mov.l G_bj,r0
    mov.l @r0,r0
    tst r0,r0
    bt gr_paint                     ; HOT CUE mode: none (the pads are hidden; their own images go back)
    mov.l G_pstate,r0
    mov.l @r0,r0
    tst r0,r0
    bt gr_paint                     ; no track: none (the pads keep the XDJ-1000MK2's no-track look)
    mov #1,r4
    bsr bj_avail
    nop
    mov r0,r10                      ; r10 = beats available backwards
    mov #0,r4
    bsr bj_avail
    nop
    mov r0,r11                      ; r11 = forwards
    mov.l G_jtab,r12                ; entries 1..6 = pads 0..5 (Rev1, Fwd1, Rev2, Fwd2, Rev4, Fwd4): count, direction
    mov #1,r13                      ; r13 = the pad's bit
gr_mask:
    mov.l @r12+,r1                  ; the beat count
    mov.l @r12+,r0                  ; the direction (1 back)
    tst r0,r0
    bt/s gr_m1
    mov r11,r2
    mov r10,r2
gr_m1:
    cmp/gt r2,r1
    bf gr_m2                        ; count <= available: the jump goes
    or r13,r9
gr_m2:
    shll r13
    mov r13,r0
    cmp/eq #64,r0
    bf gr_mask
gr_paint:
    mov.l G_page,r0
    mov.l @r0,r0
    and #1,r0
    shll r0
    add #2,r0
    mov r0,r14                      ; r14 = the PADSWAP field of the page shown (+2 page 1, +4 page 2)
    mov.l G_swap,r12                ; r12 -> the pad's 6 PADSWAP entries (child node, page-1 image, page-2 image)
    mov #6,r10                      ; r10 = pads left
gr_pad:
    mov #0,r11                      ; r11 = the child (0..3)
gr_kid:
    mov r9,r0
    tst #1,r0
    bt/s gr_own
    mov r11,r1                      ; its own state's entry
    mov #4,r1                       ; greyed: child 4's entry (the faded image)
gr_own:
    mov r1,r0
    shll r0
    add r1,r0
    shll r0                         ; 6 x entry
    add r12,r0
    add r14,r0
    mov.w @r0,r13
    extu.w r13,r13                  ; r13 = the image wanted
    bsr gr_node                     ; r5 = the child's node index
    nop
    mov r8,r4
    mov.l G_getnode,r0
    bsr gr_call
    nop
    tst r0,r0
    bt gr_next
    mov r0,r2
    mov #{IMG_OFF},r0
    mov.l @(r0,r2),r1
    cmp/eq r13,r1
    bt gr_next                      ; already the image wanted
    bsr gr_node
    nop
    mov r8,r4
    mov r13,r6
    mov.l G_setimage,r0
    bsr gr_call
    nop
gr_next:
    add #1,r11
    mov r11,r0
    cmp/eq #4,r0
    bf gr_kid
    shlr r9
    add #36,r12                     ; the next pad's entries
    dt r10
    bf gr_pad
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
gr_node:                            ; r5 = the node index of child r11 of the pad at r12
    mov r11,r0
    shll r0
    add r11,r0
    shll r0
    mov.w @(r0,r12),r5
    rts
    extu.w r5,r5
gr_call:                            ; r0 = a firmware function, called in the FPU mode the firmware expects (PR, SZ clear)
    sts fpscr,r1
    mov.l G_fpmask,r2
    and r2,r1
    jmp @r0
    lds r1,fpscr

; ---- bj_avail(r4 = direction, 1 back / 0 forward, as the jump table's +4) -> r0 = the beats the deck has that way,
; asked as the deck's beat jump FUN_08d42f80 asks before it jumps / moves a loop (and refuses when the count is larger):
; a loop on (FUN_08d3ba02) -> FUN_08d2e876(direction, current hot cue, its hot loop on; 0 in the deck's kind 5: mode
; 0x0b6c3e7c = 1 with 0x0b6c3e80 = 3 / 4 / 9 / 10), else FUN_08d2e856(direction, quantized: QUANTIZE on, the deck's
; state 3 / 4 / 8 and the byte 0x0b6c4282 clear). r8..r14 kept.
bj_avail:
    mov.l r8,@-r15
    mov.l r9,@-r15
    sts.l pr,@-r15
    mov r4,r8                       ; r8 = the direction
    mov.l A_loopon,r0
    bsr gr_call
    nop
    tst r0,r0
    bt av_jump
    mov.l A_cur,r1
    mov.l @r1,r4
    mov.l A_hotloop,r0
    bsr gr_call
    nop
    mov #0,r9
    tst r0,r0
    bt av_mode
    mov #1,r9                       ; r9 = 1: the hot loop moves (the deck's kind 3), 0: the beat loop (kind 1)
av_mode:
    mov.l A_mode,r1
    mov.l @r1,r0
    cmp/eq #1,r0
    bf av_loop
    mov.l A_sub,r1
    mov.l @r1,r0
    cmp/eq #3,r0
    bt av_k5
    cmp/eq #4,r0
    bt av_k5
    cmp/eq #9,r0
    bt av_k5
    cmp/eq #10,r0
    bf av_loop
av_k5:
    mov #0,r9                       ; kind 5
av_loop:
    mov r8,r4
    mov.l A_cur,r1
    mov.l @r1,r5
    mov.l A_loopavail,r0
    bra av_end
    mov r9,r6
av_jump:
    mov #0,r9                       ; r9 = quantized
    mov.l A_qon,r0
    bsr gr_call
    nop
    tst r0,r0
    bt av_j
    mov.l A_pstate,r1
    mov.l @r1,r0
    cmp/eq #3,r0
    bt av_q
    cmp/eq #4,r0
    bt av_q
    cmp/eq #8,r0
    bf av_j
av_q:
    mov.l A_qblock,r1
    mov.b @r1,r0
    tst r0,r0
    bf av_j
    mov #1,r9
av_j:
    mov r8,r4
    mov r9,r5
    mov.l A_jumpavail,r0
av_end:
    bsr gr_call
    nop
    mov r0,r9
    sts fpscr,r1
    mov.l G_fpmask,r2
    and r2,r1
    lds r1,fpscr
    mov r9,r0
    lds.l @r15+,pr
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 4
G_bj:
    .long {BM['VAR_BJ']:#x}
G_pstate:
    .long {PSTATE:#x}
G_jtab:
    .long {JTAB_UNCACHED + 8:#x}
G_page:
    .long {VAR_RANGE:#x}
G_swap:
    .long {PADSWAP:#x}
G_getnode:
    .long {GETNODE:#x}
G_setimage:
    .long {bm.SETIMAGE:#x}
G_fpmask:
    .long 0xffe7ffff
A_loopon:
    .long {LOOP_ON:#x}
A_hotloop:
    .long {HOTLOOP_ON:#x}
A_cur:
    .long {CUR_HC:#x}
A_mode:
    .long {LMODE:#x}
A_sub:
    .long {LSUB:#x}
A_loopavail:
    .long {LOOP_AVAIL:#x}
A_qon:
    .long {QUANT_ON:#x}
A_pstate:
    .long {PSTATE:#x}
A_qblock:
    .long {QBLOCK:#x}
A_jumpavail:
    .long {JUMP_AVAIL:#x}
"""
    C3N = 0x200
    code3 = alloc(C3N, 4)
    a3 = Asm(code3, {})
    a3.src(P3)
    c3 = a3.assemble()
    assert len(c3) <= C3N, hex(len(c3))
    put_bytes(code3, c3)
    L3 = a3.labels
    a2 = Asm(code2, {'FIRST': CMAX_M, 'CMAX': CMAX_R, 'EXTDIR': EXTDIR_R, 'PREV_LOOKUP': BM_LOOKUP,
                     'RZ_CTAB': CTAB_R, 'RZ_LAST': BM['LAST'], 'RZ_SLOT': SLOT_R, 'RZ_TAG0': TAG0_R,
                     'RG_GREY': L3['rg_grey']})
    a2.src(P2)
    c2 = a2.assemble()
    assert len(c2) <= C2N, hex(len(c2))
    put_bytes(code2, c2)
    L2 = a2.labels
    put32(LK_LITS[0], L2['ext_lookup'])                 # our lookup in front of build_mod's
    put32(UI_SLOT, L2['rg_ui'])                         # our refresh wrapper in front of build_mod's
    put32(bm.TOUCH_LIT, L2['rg_touch'])                 # our touch head in front of whatever was installed
    put32(JTAB_POOL, JTAB_UNCACHED)                     # engine reads OUR (scalable) beat-jump table

# the image ends at the page after what we used (not at AREA_END: every 4 KB matters in the Combined
# build, whose Key Shift stage ends just under its fixed 0x092f4000); the verifier's scratch word needs 16 B past `cur`
END = (cur + 0x10 + 0xfff) & ~0xfff
assert END <= AREA_END and set(img[END - B:AREA_END - B]) <= {0xff}
img = img[:END - B]
AREA_END = END
open(sys.argv[2], 'wb').write(img)
syms = {'VAR_RANGE': VAR_RANGE, 'AREA': AREA, 'AREA_END': AREA_END, 'cur': cur, 'labels': L,
        'pack_next': pack_next if isinstance(pack_next, int) else L['rg_pack_replay'],
        'unpack_next': unpack_next if isinstance(unpack_next, int) else L['rg_unpack_replay']}
if DO_PADS:
    syms.update({'CMAX_M': CMAX_M, 'CMAX_R': CMAX_R, 'EXTDIR_R': EXTDIR_R, 'PADSWAP': PADSWAP,
                 'RANGE_PREV': RANGE_PREV, 'pad8_ids': pad8_ids, 'page_ids': page_ids, 'BM_PAD_IDS': BM_PAD_IDS,
                 'labels2': L2, 'ext_lookup': L2['ext_lookup'], 'rg_ui': L2['rg_ui'], 'rg_touch': L2['rg_touch'],
                 'CTAB_R': CTAB_R, 'TAG0_R': TAG0_R, 'LZ_R': LZ_R, 'RAW_R': sum(w * h * 2 for w, h, _ in new_imgs),
                 'SLOT': SLOT_R, 'SLOT_SZ': SLOT_R_SZ, 'SLOT_M': BM['SLOT'], 'SLOT_M_SZ': BM['SLOT_SZ'], 'LAST': BM['LAST'], 'LK_LIT': LK_LITS[0],
                 'UI_PREV': UI_PREV, 'TOUCH_PREV': TOUCH_PREV, 'FIRST_M': _first,
                 'JTAB': JTAB, 'JTAB_ROM': JTAB_ROM, 'JTAB_POOL': JTAB_POOL, 'JT_CUR': JT_CUR, 'MULT': MULT,
                 'refresh_jtab': L2['refresh_jtab'], 'PAGE_NODES': PAGE_NODES, 'LABEL_IMGS': LABEL_IMGS, 'PAGE_TAB': PAGE_TAB,
                 'PAGE_XY': (PAGE_X, PAGE_Y), 'PAGE_RECT': (PAGE_SX, PAGE_SY, PB_BODY, PB_H), 'REG_P': REG_P,
                 'VAR_BJ': BM['VAR_BJ'], 'PAGE2': PAGE2,
                 'labels_grey': L3, 'bj_avail': L3['bj_avail'], 'rg_grey': L3['rg_grey'], 'CODE3': (code3, len(c3)),
                 'PSTATE': PSTATE})
    if GATE:
        syms.update({'GATE': 1, 'VAR_GATE': VAR_GATE, 'GATE_ENG': GATE_ENG, 'G_STATE': G_STATE, 'G_SLOT': G_SLOT,
                     'gate_ids': gate_ids, 'GATE_TAB': GATE_TAB, 'LABEL_POS': label_pos, 'PB_WH': (PB_W, PB_H),
                     'GATE_CAVE': GATE_CAVE, 'GATE_STREAMS': streams[gate_first:],
                     'GATE_CAVE_USED': [[lo, r[0]] for (lo, hi), r in zip(GATE_CAVE, gcave) if r[0] > lo]})
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=0)
print(f"range: VAR_RANGE {VAR_RANGE:#x}, code {code_addr:#x}..{code_addr + len(code):#x}, cave to {cur:#x}"
      + (f"; page-2 pads {CMAX_M}..{CMAX_M + 29} ({syms['RAW_R']} B as {LZ_R} B: deltas on build_mod's pads + the labels "
         f"with the page button {page_ids}), EXTDIR_R {EXTDIR_R:#x}, slot {SLOT_R:#x} ({SLOT_R_SZ} B), button at panel "
         f"({PAGE_X}, {PAGE_Y}) in nodes {PAGE_NODES}, lookup+touch+ui chained, table x{MULT[0]} / x{MULT[1]}" if DO_PADS else ""))
print("sha256", hashlib.sha256(img).hexdigest())
