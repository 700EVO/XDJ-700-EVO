"""XDJ-700 v1.15: QUANTIZE BEAT VALUE (1/8, 1/4, 1/2, 1 Beat) - the XDJ-1000MK2 option on the 700 (Tweaks stage 3).

Built on the output of the earlier stages (chainable: every hook it takes over keeps calling what was there before); see
../docs/qbv_FINDINGS.md for how each address was found.

What this patch does
--------------------
* UTILITY row "QUANTIZE BEAT VALUE" at the 3rd position (under LOAD LOCK, like the MK2), values in the MK2 order 1/8 Beat,
  1/4 Beat, 1/2 Beat, 1 Beat (default 1 Beat). Same row machinery as stage 1 (display / commit functions cloned from SLIP
  FLASHING with our getter / setter). The value lives in the word QV of this stage's cave with the MK2 meaning
  (0 = 1 Beat, 1 = 1/2, 2 = 1/4, 3 = 1/8; MK2 variable 0x0c7a48c8).
* Info bar: the stock 700 already carries the MK2 art and nodes: group 42 (red: QUANTIZE, QUANTIZE : 1, : 1/2, : 1/4,
  : 1/8 = images 751..755) is what the info bar shows while QUANTIZE is on, group 48 the dim set (746..750); stock never
  moves them off child 0 (plain "QUANTIZE"). A wrapper of the info-bar part FUN_08db8864 (pool word 0x08dbd0f0) selects child
  1 + QV in both groups after the stock code ran: "QUANTIZE : 1/4" etc., the MK2 art. Position as on the MK2: the MK2 puts the
  label at x 352, right after REMAIN (same 88/96-px art, text columns 1..84 -> screen x 353..436); the 700 has it at x 408
  because its own "A.CUE" box (node 35, 48 px at x 353, shown by FUN_08db8864 while auto cue is on) sits there - the MK2
  shows A.CUE / A.HOTCUE beside TRACK, where the 700 has its TIME / A.CUE touch key. So the wrapper puts the ten value images
  at x 352 while the A.CUE box is hidden and back at the stock 408 while it is shown (node box +0x18 / +0x1c and the screen's
  redraw flag, as the node SetPosition method FUN_08d215a0 does).
* Engine: the MK2 replaced, at a handful of places of the MidManager, "the next / previous BEAT" by "the next / previous
  SUB-BEAT" (FUN_0934b2d0 / FUN_0934b42a, sub = 2 / 4 / 8). On the 700 each of these places converts that beat time to a
  sample position through FUN_08c1f6c2 (via its own pool word); those pool words point at qb_conv, which recognises the call
  site by its return address, replaces the beat time by the sub-beat time with the MK2 arithmetic and continues into the
  stock convert. Only while QUANTIZE is on (command flag ctx+0x64 bit 1, the flag the MK2 turns into its subdivision) and
  QV != 1 Beat; every other call of those pool words gets the stock result.
    - hot cue, quantized (FUN_08c0aaa4, MK2 FUN_0933543e): the delayed jump (mode 2) waits for the next sub-beat
      (reverse play: the previous one) instead of the next beat; mode 1 (pressed right on a beat) stays as it is
    - loop handler (FUN_08c0d920, MK2 FUN_09338b44, beat loop 1/2X / 2X / exit): its mode-2 target
    - beat loop (FUN_08c09c78, MK2 FUN_093345e0): the quantized target
    - REV / SLIP REV (FUN_08c0ee50, MK2 FUN_0933a748): both targets, direction from r9 as in the stock code
* Storage, the MK2 way:
    - flash settings record byte 5 bits 3..4 = QV (MK2 packer FUN_094b842e: +0x80 & 7 << 3, its values 0..3 never set
      bit 5; the 700 packer never writes those bits, a stock record reads 0 = 1 Beat; bit 5 is BPM WITH TWO DECIMALS'):
      packer / unpacker hooks chained in front of the earlier stages'
    - PIONEER/MYSETTING.DAT data byte 16 (body +0x18) = 0x80 | QV (rekordbox's "quantize beat value": 0x80 = 1 Beat ..
      0x83 = 1/8; the stock 700 writes 0 there and never reads it): SAVE builder tail, LOAD and LINK apply wrappers chained
      in front of stage 2's
* MY SETTINGS fields of the hot cue stage too (the MK2 way): MYSETTING.DAT data byte 17 HOT CUE
  AUTO LOAD (0x80 OFF / 0x81 ON / 0x82 rekordbox SETTING = 0x80 | (2 - stage 1's AUTOLD)) and data byte 18 HOT CUE COLOR
  (0x80 | stage 1's ST) are written by SAVE and applied by LOAD / LINK (bit 7 set and a known code only; a file from
  a stock player has 0 there). One table for the three fields, MF_tab (mysettings_fields.py: data byte, state word, codes), walked by
  mf_put (SAVE tail, DUPLICATION) and mf_get (LOAD, LINK). The LOAD / LINK wrappers do not run the settings packer
  themselves: their stock callers pack right after a successful apply (0x08d98006 / 0x08d98434 / 0x08d9e2b6), once.
  Stage 1's ST / AUTOLD come from its syms: TW_HC_SYMS=<stage 1 output>.syms.json (required).
* UTILITY > DUPLICATION sends them, as the MK2's sender does: the 700's sender FUN_08da4aae
  writes 0 into packet +0x3c..+0x43; a wrapper on its single-use unlock pool word 0x08da4dd0 (called right after the last
  packet store) puts the MF_tab fields at +0x3c QUANTIZE BEAT VALUE, +0x3d HOT CUE AUTO LOAD, +0x3e HOT CUE COLOR (0x80 |
  code), then unlocks; PHASE METER +0x49 stays 0 (the MK2's sender sends none; its receiver and stage 2's apply one).
* Code / tables: 0x091be000..0x091bf000, appended after the stock image end (see AREA below).

usage: TW_HC_SYMS=<stage 1 syms.json> build_qbv.py <in app (previous stage)> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import mysettings_fields as MF

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc                    # data ROM -> RAM offset

# ------------------------------------------------------------------------------------------------ our layout
# Code and tables go into a region appended after the stock image end (0x091bd788; the boot loader copies the whole file to
# RAM, the stock code never touches the RAM above it - the beat jump mod keeps its pixels there): the stock 0xFF padding before
# the image directory is taken by stage 1 / 2 (0x080f5300..0x080fa000), the 8 hot cue stage (0x080fa000..0x080fc000) and the
# RGB project (0x080fc000..).
IMG_END = 0x091bd788                            # stock image end
# AREA, AREA_END: this stage's 4 KB page, set when the input is read (0x091be000.. on the Tweaks chain; stage 4 follows)

# ------------------------------------------------------------------------------------------------ stock addresses
MIDCTX = 0x09d24340                             # the MidManager context (r4 of every handler below)
CTX_FLAGS, CTX_POS = 0x64, 0x334                # command flags (bit 1 = QUANTIZE), position in ms
CONVERT = 0x08c1f6c2                            # FUN_08c1f6c2(ms, &hi, &lo): beat time -> sample position (keeps r0, mach, macl)
# the call sites: (pool word, the pc of every `mov.l` that loads it, [(return address, kind, prev, next, pos, mode)])
# kind: 1 = next sub-beat, 0 = previous sub-beat, 2 = by r9 (r9 != 0: next); +4: pos = ctx+0x334 instead of a frame slot;
#       +8: only when the frame word `mode` == 2. Offsets are relative to the caller's r15 at the call.
K_NEXT, K_PREV, K_R9, K_CTXPOS, K_MODE = 1, 0, 2, 4, 8
SITES = [
    # hot cue, quantized (FUN_08c0aaa4): LAB_08c0b014 (next beat) and LAB_08c0b040 (previous beat), s90 = mode at r15+0xb8
    (0x08c0b0f8, (0x08c0b014, 0x08c0b042), [(0x08c0b022, K_NEXT | K_MODE, 0x18, 0x2c, 0x7c, 0xb8),
                                            (0x08c0b05a, K_PREV | K_MODE, 0x18, 0x2c, 0x7c, 0xb8)]),
    # loop handler (FUN_08c0d920): mode 2 at 0x08c0e488 (mode 1 at 0x08c0e474 keeps the stock target)
    (0x08c0e61c, (0x08c0e474, 0x08c0e492), [(0x08c0e4a0, K_NEXT, 0x30, 0x44, 0xc0, 0)]),
    # beat loop (FUN_08c09c78): the quantized target (the other convert at 0x08c09ee2 is not a beat)
    (0x08c0a16c, (0x08c09fae,), [(0x08c09fbc, K_NEXT, 0x18, 0x2c, 0x60, 0)]),
    # REV (FUN_08c0ee50): two places, target = r9 ? next (+0x18 = ctx+0x368) : previous (+0x14 = ctx+0x378)
    (0x08c0f01c, (0x08c0ef06,), [(0x08c0ef1c, K_R9 | K_CTXPOS, 0x14, 0x18, 0, 0)]),
    (0x08c0f318, (0x08c0f066,), [(0x08c0f078, K_R9 | K_CTXPOS, 0x14, 0x18, 0, 0)]),
]
# info bar (screen *(0x0e73561c)): FUN_08db8864 shows group 42 (QUANTIZE on) / group 48 (dim) / neither; called through a pool word
INFO_POOL, INFO_FN = 0x08dbd0f0, 0x08db8864
INFO_SCR = 0x0e73561c
SGI = 0x08db5858                                # FUN_08db5858(screen, node, index): SetGroupIndex
GETNODE = 0x08db57b4                            # FUN_08db57b4(screen, index) -> node object (+0xc visible, +0x18 x, y, +0x1c x2, y2)
G_RED, G_DIM = 42, 48
N_ACUE = 35                                     # the A.CUE box (images 370 / 371) at x 353
X_MK2, X_STOCK = 352, 408                       # the MK2's label x (its node 0x095c1560) / the 700's
VALUE_NODES = [41, 40, 39, 38, 37, 47, 46, 45, 44, 43]   # the children of groups 42 and 48
# settings record (see build_hotcue.py)
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a
# MYSETTING.DAT (see build_phasemeter.py)
SAVE_TAIL = 0x08d995a6                          # FUN_08d994a8 tail, r7 = body + 0x23
LOAD_POOLS = (0x08d981e0, 0x08d98430)
LINK_POOL, BODY_LINK = 0x08d9e3d4, 0x0ba339ec
BODY_QBV = MF.FIELD['QUANTIZE BEAT VALUE'].myset   # data byte 16 (+0x18)
assert BODY_QBV == 0x18
# UTILITY > DUPLICATION: the sender FUN_08da4aae fills the packet at DUP_PKT (r12) field by field,
# its last store at 0x08da4d24, then calls the unlock DUP_UNLOCK through the pool word DUP_POOL (loaded once, at
# DUP_LOAD; jsr @r5 at DUP_CALL, r4 = its handle r14 in the delay slot), then copies the packet out (memcpy, 76 bytes)
DUP_FN, DUP_POOL, DUP_UNLOCK, DUP_LOAD, DUP_CALL = 0x08da4aae, 0x08da4dd0, 0x08cfc186, 0x08da4d12, 0x08da4d26
DUP_PKT_LIT, DUP_LOG_LIT = 0x08da4d90, 0x08da4dd4   # the packet address literal; the log string 'デュプリケーション情報送信(DUPLICATION)'
# Utility menu (see build_hotcue.py)
OLD_ARR_ROM, NREC, RECSZ = 0x08e634b4, 16, 0x34
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
OLD_BASE_RAM, OLD_CNT_RAM = OLD_ARR_ROM + D, 0x0e736750
DISP_SRC, DISP_LEN = 0x08dd0ee4, 0xb0
COMMIT_SRC, COMMIT_LEN = 0x08dd1bf4, 0x28
OLD_GETTER, OLD_SETTER = 0x08cf43f8, 0x08cf43ec
LABEL_LOADLOCK, LABEL_SLIP = 0xa80d48a0, 0xa80d48d2
VALUES = ["1/8 Beat", "1/4 Beat", "1/2 Beat", "1 Beat"]  # MK2 list order (its getter FUN_09551502: index = 3 - variable)

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B
AREA = (B + len(img) + 0xfff) & ~0xfff          # this stage's page: the first 4 KB page after the input image (on the
AREA_END = AREA + 0x1000                        # Tweaks chain 0x091be000; stacked behind other mods it moves up with them)
if len(img) < AREA_END - B:                     # extend the image (0xFF, like the stock padding) up to the end of our area
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def utf16z(s): return s.encode('utf-16le') + b'\0\0'


def pc_loads(pool):
    """every `mov.l @(disp,pc),Rn` that loads the literal at `pool` (searched 1 KB back)"""
    out = []
    for a in range(pool - 1024, pool, 2):
        w = u16(a)
        if (w & 0xf000) == 0xd000 and ((a + 4) & ~3) + (w & 0xff) * 4 == pool:
            out.append(a)
    return out


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 3 cave not free"
# the engine call sites: stock convert pool words, loaded only where we expect, each followed by its jsr
for pool, loads, sites in SITES:
    assert u32(pool) == CONVERT, hex(pool)
    assert tuple(pc_loads(pool)) == loads, (hex(pool), [hex(x) for x in pc_loads(pool)])
    for pr, *_ in sites:
        assert (u16(pr - 4) & 0xf0ff) == 0x400b, hex(pr)          # jsr @Rn right before the return address
assert u16(0x08c0e48a) == 0xe202 and u16(0x08c0e46e) == 0xe201    # loop handler: mode 2 / mode 1 stores
assert u16(0x08c0afe2) == 0xe102 and u16(0x08c0b03e) == 0xe102    # hot cue: the two `mode = 2` paths
assert u32(INFO_POOL) == INFO_FN, "info bar pool word"
assert u16(SGI) != 0xffff
# the info bar's QUANTIZE groups: panel node table 0x08e384ec (descriptor 0x08e38780, 109 nodes); 42 / 48 are groups of five images
PANEL_TAB = 0x08e384ec
assert u32(0x08e38780 + 0x38) == PANEL_TAB + D and u32(0x08e38780 + 0x3c) == 109


def node(i):
    return u32(PANEL_TAB + 4 * i) - D


for g, imgs in ((G_RED, range(751, 756)), (G_DIM, range(746, 751))):
    assert img[node(g) - B] == 6, g
    for k, im in enumerate(imgs):
        r = node(g - 1 - k)
        assert img[r - B] == 1 and u32(r + 12) == im and struct.unpack_from('<HH', img, r + 8 - B) == (408, 21), (g, k)
assert u32(node(36) + 12) == 744                                   # the plain QUANTIZE image node stock hides while QUANTIZE is on
assert img[node(N_ACUE) - B] == 1 and u32(node(N_ACUE) + 12) == 370 and struct.unpack_from('<HH', img, node(N_ACUE) + 8 - B) == (353, 21)
assert sorted(VALUE_NODES) == [37, 38, 39, 40, 41, 43, 44, 45, 46, 47]
assert u16(GETNODE) != 0xffff
# chain targets (stock code or an earlier stage's hooks)
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)          # mov.l @(1,pc),r0 / jmp @r0 / nop  (+ nop, literal)
PACK_HOOKED = [u16(REC_PACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
UNPACK_HOOKED = [u16(REC_UNPACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
TAIL_HOOKED = [u16(SAVE_TAIL + 2 * i) for i in range(3)] == list(ENTRY_PATCH)
if not PACK_HOOKED:
    assert [u16(REC_PACK + 2 * i) for i in range(5)] == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "packer prologue"
if not UNPACK_HOOKED:
    assert [u16(REC_UNPACK + 2 * i) for i in range(6)] == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43], "unpacker prologue"
if not TAIL_HOOKED:
    assert [u16(SAVE_TAIL + 2 * i) for i in range(8)] == [0xe000, 0x8072, 0x8073, 0x8074, 0x4f26, 0x6ef6, 0x000b, 0x6df6], "SAVE tail"
assert u32(LOAD_POOLS[0]) == u32(LOAD_POOLS[1]), "the two LOAD pool words differ"
LOAD_NEXT, LINK_NEXT = u32(LOAD_POOLS[0]), u32(LINK_POOL)
# the DUPLICATION sender, as stock: the unlock pool word unhooked and loaded only at DUP_LOAD, the
# call `jsr @r5; mov r14,r4` right after the packet's last store, the packet = the r12 literal, +0x3c..+0x3e and +0x49
# stored 0 by the stock code (r5 = 0 / r4 = 0)
assert u32(DUP_POOL) == DUP_UNLOCK, "the DUPLICATION sender's unlock pool word is hooked already (another stage?)"
assert tuple(pc_loads(DUP_POOL)) == (DUP_LOAD,) and u16(DUP_LOAD) == 0xd52f, [hex(x) for x in pc_loads(DUP_POOL)]
assert not [x for x in range(DUP_POOL - 1024, DUP_POOL, 2) if u16(x) >> 8 == 0xc7 and ((x + 4) & ~3) + (u16(x) & 0xff) * 4 == DUP_POOL], "mova"
assert [u16(DUP_CALL - 2 * k) for k in (2, 1, 0)] == [0xe04b, 0x0c44, 0x450b] and u16(DUP_CALL + 2) == 0x64e3, "the unlock call"
assert u32(DUP_PKT_LIT) == MF.DUP_PKT and u16(0x08da4b7e) == 0xdc84 and u32(DUP_LOG_LIT) == 0xa80d2124, "the packet / log literals"
assert [u16(0x08da4c60 + 2 * k) for k in range(6)] == [0xe03c, 0x0c54, 0xe03d, 0x0c54, 0xe03e, 0x0c54], "+0x3c..+0x3e stores"
assert [u16(0x08da4d1a + 2 * k) for k in range(2)] == [0xe049, 0x0c44] and u16(0x08da4d0e) == 0xe400, "+0x49 store (0)"
DUP_NEXT = u32(DUP_POOL)
# stage 1's HOT CUE COLOR / HOT CUE AUTO LOAD words (build_hotcue.py) from its symbols
if not os.environ.get('TW_HC_SYMS'):
    raise SystemExit("build_qbv: TW_HC_SYMS not set: <stage 1 output>.syms.json (build_hotcue.py) names the HOT CUE COLOR / "
                     "HOT CUE AUTO LOAD words that MY SETTINGS and DUPLICATION carry")
HC1 = json.load(open(os.environ['TW_HC_SYMS']))
ST, AUTOLD = HC1['ST'], HC1['AUTOLD']
assert AUTOLD == ST + 0x30 and ST % 0x20 == 0 and B <= ST < AREA, (hex(ST), hex(AUTOLD))
assert u32(ST) <= 1 and u32(AUTOLD) <= 2, "stage 1's power-on values"
# ... and they are this image's: stage 1's code loads each through at least four literals (getter / setter, pack,
# unpack, the load flag / the accessor) in its block 0x080f6000..0x08100000
_lits = [u32(x) for x in range(0x080f6000, 0x08100000, 4)]
assert _lits.count(ST) >= 4 and _lits.count(AUTOLD) >= 4, f"TW_HC_SYMS does not match this image (ST {_lits.count(ST)}, AUTOLD {_lits.count(AUTOLD)} literals)"
# the Utility record array: stock (data ROM) or the one an earlier stage built
assert len({u32(a) for a in LIT_BASE}) == 1 and len({u32(a) for a in LIT_CNT}) == 1, "Utility literals disagree"
if u32(LIT_BASE[0]) == OLD_BASE_RAM:
    assert u32(LIT_CNT[0]) == OLD_CNT_RAM and u32(OLD_CNT_RAM - D) == NREC
    CUR_ARR, CUR_N = OLD_ARR_ROM, NREC
else:
    CUR_ARR, CUR_N = u32(LIT_BASE[0]), u32(u32(LIT_CNT[0]))
    assert B <= CUR_ARR < B + len(img) and 16 <= CUR_N <= 40

cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ------------------------------------------------------------------------------------------------ data
QV = alloc(4)                                   # = AREA (verify_hotcue.py's QV3; TW_QV when it is elsewhere)
put32(QV, 0)                                    # 1 Beat until the settings record is read at boot
LABEL = alloc(len(utf16z("QUANTIZE BEAT VALUE")), 2); put_bytes(LABEL, utf16z("QUANTIZE BEAT VALUE"))
STR = []
for s_ in VALUES:
    a_ = alloc(len(utf16z(s_)), 2); put_bytes(a_, utf16z(s_)); STR.append(a_)
VALS = alloc(4 * len(VALUES))
put_bytes(VALS, b''.join(struct.pack('<I', 0xa0000000 | a_ & 0x1fffffff) for a_ in STR))
NODE_LIST = alloc(len(VALUE_NODES))
put_bytes(NODE_LIST, bytes(VALUE_NODES))
SITE_TAB = alloc(12 * (sum(len(s[2]) for s in SITES) + 1), 4)
o_ = SITE_TAB
for _, _, sites in SITES:
    for pr, kind, prev, nxt, pos, mode in sites:
        put_bytes(o_, struct.pack('<IBBBBBxxx', pr, kind, prev, nxt, pos, mode))
        o_ += 12
put_bytes(o_, bytes(12))                        # end marker (pr = 0)

pack_next = u32(REC_PACK + 6) if PACK_HOOKED else 'qb_pack_replay'
unpack_next = u32(REC_UNPACK + 8) if UNPACK_HOOKED else 'qb_unpack_replay'
tail_next = u32(SAVE_TAIL + 6) if TAIL_HOOKED else 'qb_tail_stock'

asm = f"""
; ------------------------------------------------------------------ the sub-beat convert (in place of FUN_08c1f6c2 at the sites)
; in: r4 = the beat time the stock code chose, r5 / r6 = the out pointers, pr = return address in the caller.
; Like FUN_08c1f6c2 it keeps r0, r8..r14, mach and macl; it ends by jumping into FUN_08c1f6c2 with r4 = the sub-beat time.
qb_conv:
    mov.l r0,@-r15
    sts.l macl,@-r15
    mov.l r8,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov r15,r12
    add #32,r12                 ; r12 = the caller's r15 (8 words pushed)
    mov.l C_qv,r1
    mov.l @r1,r14               ; v: 0 = 1 Beat .. 3 = 1/8
    mov #3,r1
    cmp/hi r1,r14
    bt qc_out                   ; (never) out of range: stock
    tst r14,r14
    bt qc_out                   ; 1 Beat: stock
    mov.l C_ctx,r1
    mov #{CTX_FLAGS},r0
    mov.l @(r0,r1),r0
    tst #2,r0
    bt qc_out                   ; QUANTIZE off for this command: stock
    sts pr,r3
    mov.l C_sites,r7            ; the site table
qc_find:
    mov.l @r7,r1
    tst r1,r1
    bt qc_out                   ; not one of our call sites: stock
    cmp/eq r1,r3
    bt qc_found
    bra qc_find
    add #12,r7
qc_found:
    mov.b @(4,r7),r0
    extu.b r0,r0
    mov r0,r2                   ; r2 = kind
    mov.b @(5,r7),r0
    extu.b r0,r0
    mov.l @(r0,r12),r8          ; prev (beat before)
    mov.b @(6,r7),r0
    extu.b r0,r0
    mov.l @(r0,r12),r10         ; next (beat after)
    mov r2,r0
    tst #{K_CTXPOS},r0
    bt qc_posframe
    mov.l C_pos,r1
    bra qc_posok
    mov.l @r1,r11
qc_posframe:
    mov.b @(7,r7),r0
    extu.b r0,r0
    mov.l @(r0,r12),r11         ; pos
qc_posok:
    mov r2,r0
    tst #{K_MODE},r0
    bt qc_mode_ok
    mov.b @(8,r7),r0
    extu.b r0,r0
    mov.l @(r0,r12),r0
    cmp/eq #2,r0
    bf qc_out                   ; mode 1 (right on a beat): stock
qc_mode_ok:
    mov r2,r0
    and #1,r0
    mov r0,r13                  ; r13 = 1: next sub-beat, 0: previous
    mov r2,r0
    tst #{K_R9},r0
    bt qc_dir_ok
    tst r9,r9                   ; the stock code's own choice: r9 != 0 -> next
    movt r13
    mov #1,r0
    xor r0,r13
qc_dir_ok:
    cmp/hi r8,r10
    bf qc_out                   ; no beat interval: stock
    mov r10,r7
    sub r8,r7                   ; r7 = L = next - prev
    mov #1,r2
    shld r14,r2                 ; r2 = sub = 1 << v
    neg r14,r14                 ; r14 = -v (right shift count)
    tst r13,r13
    bt qc_prev
    ; ---- next sub-beat (MK2 FUN_0934b2d0): p = max(pos, prev); pos > next -> next; k = floor((p - prev) * sub / L) + 1;
    ;      k < sub -> prev + k * L / sub, else next
    cmp/hi r10,r11
    bt qc_take_next
    mov r11,r1
    cmp/hs r8,r1
    bt qc_n_p
    mov r8,r1
qc_n_p:
    sub r8,r1
    mul.l r2,r1
    sts macl,r1                 ; r1 = d = (p - prev) * sub
    mov #1,r3                   ; k
qc_n_loop:
    cmp/hs r2,r3
    bt qc_take_next             ; k = sub: the next beat itself
    mul.l r3,r7
    sts macl,r0                 ; k * L
    cmp/hi r1,r0
    bt qc_n_hit                 ; k * L > d: the first sub-beat after p
    bra qc_n_loop
    add #1,r3
qc_n_hit:
    shld r14,r0
    add r8,r0
    bra qc_set
    mov r0,r4
qc_take_next:
    bra qc_set
    mov r10,r4
    ; ---- previous sub-beat (MK2 FUN_0934b42a): pos < prev -> prev; p = min(pos, next); j = floor((p - prev) * sub / L);
    ;      j = 0 -> prev, else prev + j * L / sub
qc_prev:
    cmp/hs r8,r11
    bf qc_take_prev
    mov r11,r1
    cmp/hi r10,r1
    bf qc_p_p
    mov r10,r1
qc_p_p:
    sub r8,r1
    mul.l r2,r1
    sts macl,r1                 ; d
    mov r2,r3                   ; j = sub .. 1
qc_p_loop:
    tst r3,r3
    bt qc_take_prev
    mul.l r3,r7
    sts macl,r0
    cmp/hi r1,r0
    bf qc_p_hit                 ; j * L <= d: the last sub-beat at or before p
    bra qc_p_loop
    add #-1,r3
qc_p_hit:
    shld r14,r0
    add r8,r0
    bra qc_set
    mov r0,r4
qc_take_prev:
    mov r8,r4
qc_set:
qc_out:
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r8
    lds.l @r15+,macl
    mov.l C_convert,r1
    jmp @r1
    mov.l @r15+,r0
.align 4
C_qv:
    .long {QV:#x}
C_ctx:
    .long {MIDCTX:#x}
C_pos:
    .long {MIDCTX + CTX_POS:#x}
C_sites:
    .long {SITE_TAB:#x}
C_convert:
    .long {CONVERT:#x}

; ------------------------------------------------------------------ info bar: "QUANTIZE : <value>" where the MK2 shows it
qb_info:                        ; = FUN_08db8864 (called through its pool word): stock first, then the value child of both groups
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l I_next,r1
    jsr @r1
    nop
    mov.l I_scr,r1
    mov.l @r1,r4
    tst r4,r4
    bt qi_out
    mov.l I_qv,r1
    mov.l @r1,r8
    mov #3,r1
    cmp/hi r1,r8
    bf qi_v
    mov #0,r8
qi_v:
    add #1,r8                   ; child 1..4 = : 1, : 1/2, : 1/4, : 1/8
    mov r8,r6
    mov #{G_RED},r5
    mov.l I_sgi,r1
    jsr @r1
    nop
    mov.l I_scr,r1
    mov.l @r1,r4
    mov r8,r6
    mov #{G_DIM},r5
    mov.l I_sgi,r1
    jsr @r1
    nop
    ; ---- position: x 352 (MK2), or the stock 408 while the A.CUE box is shown
    mov.l I_scr,r1
    mov.l @r1,r4
    mov #{N_ACUE},r5
    mov.l I_getnode,r1
    jsr @r1
    nop
    tst r0,r0
    bt qi_out
    mov.l @(12,r0),r1           ; A.CUE box visible?
    mov.w I_x_mk2,r9
    tst r1,r1
    bt qi_x
    mov.w I_x_stock,r9
qi_x:
    mov.l I_nodes,r10
    mov #{len(VALUE_NODES)},r8
qi_loop:
    mov.l I_scr,r1
    mov.l @r1,r4
    mov.b @r10+,r5
    mov.l I_getnode,r1
    jsr @r1
    nop
    tst r0,r0
    bt qi_next
    mov r0,r1                   ; r1 = node
    mov.w @(24,r1),r0
    extu.w r0,r2                ; x
    cmp/eq r9,r2
    bt qi_next                  ; already there
    mov.w @(28,r1),r0
    extu.w r0,r3
    sub r2,r3                   ; width = x2 - x
    mov r9,r0
    mov.w r0,@(24,r1)
    add r3,r0
    mov.w r0,@(28,r1)
    mov r1,r2                   ; redraw: the first ancestor of kind 0x14 gets +0x58 = 1 (as SetPosition does)
qi_up:
    mov.b @(4,r2),r0
    cmp/eq #20,r0
    bt qi_mark
    mov.l @(8,r2),r2
    tst r2,r2
    bf qi_up
    bra qi_next
    nop
qi_mark:
    mov #88,r0
    mov #1,r3
    mov.l r3,@(r0,r2)
qi_next:
    dt r8
    bf qi_loop
qi_out:
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
I_x_mk2:
    .word {X_MK2}
I_x_stock:
    .word {X_STOCK}
.align 4
I_next:
    .long {INFO_FN:#x}
I_scr:
    .long {INFO_SCR:#x}
I_qv:
    .long {QV:#x}
I_sgi:
    .long {SGI:#x}
I_getnode:
    .long {GETNODE:#x}
I_nodes:
    .long {NODE_LIST:#x}

; ------------------------------------------------------------------ Utility row
qb_get:                         ; -> row index: 1/8 Beat (0) .. 1 Beat (3) = 3 - v
    mov.l G_qv,r1
    mov.l @r1,r1
    mov #3,r0
    cmp/hi r0,r1
    bf qg_ok
    mov #0,r1
qg_ok:
    rts
    sub r1,r0
qb_set:                         ; row index r4 -> v = 3 - index
    mov #3,r0
    cmp/hi r0,r4
    bf qs_ok
    mov #3,r4                   ; (never) out of range: 1 Beat
qs_ok:
    sub r4,r0
    mov.l G_qv,r1
    rts
    mov.l r0,@r1
.align 4
G_qv:
    .long {QV:#x}

; ------------------------------------------------------------------ settings record packer / reader (chained in front of the earlier stages)
qb_pack:                        ; FUN_08d69b92 entry: byte 5 bits 3..4 of the CURRENT record buffer = v (bit 5 kept)
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; index * 40
    mov.l S_buf,r1
    add r1,r2
    mov.l S_qv,r1
    mov.l @r1,r3
    mov #3,r0
    and r0,r3
    shll2 r3
    shll r3
    mov.b @(5,r2),r0
    and #231,r0                 ; clear bits 3..4
    or r3,r0
    mov.b r0,@(5,r2)
    mov.l S_pack_next,r0
    jmp @r0
    nop
qb_pack_replay:                 ; (no earlier hook) the displaced pushes, then the packer
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l S_pack_cont,r0
    jmp @r0
    nop
qb_unpack:                      ; record bytes r4, flag r5 (0: no record): v = byte 5 bits 3..4 (no record: 1 Beat)
    mov #0,r3
    tst r5,r5
    bt qu_put
    mov.b @(5,r4),r0
    shlr2 r0
    shlr r0
    and #3,r0
    mov r0,r3
    mov #3,r0
    cmp/hi r0,r3                ; (never true since bits 3..4 only: kept, so no address moves)
    bf qu_put
    mov #0,r3
qu_put:
    mov.l S_qv,r1
    mov.l r3,@r1
    mov.l S_unpack_next,r0
    jmp @r0
    nop
qb_unpack_replay:               ; (no earlier hook) push r13, r14, pr; tst r5,r5; bt/s skip; mov r4,r13
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    tst r5,r5
    bt/s qur_skip
    mov r4,r13
    mov.l S_unpack_cont,r0
    jmp @r0
    nop
qur_skip:
    mov.l S_unpack_skip,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_qv:
    .long {QV:#x}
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

; ------------------------------------------------------------------ MYSETTING.DAT
qb_save_tail:                   ; jmp from FUN_08d994a8's tail, r7 = body + 0x23 (pr free: the epilogue reloads it): the MF_tab
                                ; fields = 0x80 | code (+0x18 QUANTIZE BEAT VALUE, +0x19 HOT CUE AUTO LOAD, +0x1a HOT CUE COLOR,
                                ; as the MK2's builder 0x094f66c0 / 0x094f66ca / 0x094f66d6), then the previous tail
                                ; (the stock builder writes 0 into +0x19 / +0x1a)
    mov r7,r4
    bsr mf_put
    add #{MF.MYSET0 - 0x23},r4
    mov.l F_tail_next,r1
    jmp @r1
    nop
qb_tail_stock:                  ; (no earlier hook) the stock tail: +0x25..+0x27 = 0, epilogue
    mov #0,r0
    mov.b r0,@(2,r7)
    mov.b r0,@(3,r7)
    mov.b r0,@(4,r7)
    lds.l @r15+,pr
    mov.l @r15+,r14
    rts
    mov.l @r15+,r13
qb_load:                        ; = FUN_08d995b6(r4 = body): MY SETTINGS LOAD from the stick
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov r4,r8
    mov.l F_load_next,r1
    jsr @r1
    nop
    cmp/eq #1,r0
    bf ql_out
    bsr qb_frombody
    mov r8,r4
    mov #1,r0
ql_out:
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
qb_link:                        ; = FUN_08da4de0(): MY SETTINGS from rekordbox over LINK (body 0x0ba339ec)
    sts.l pr,@-r15
    mov.l F_link_next,r1
    jsr @r1
    nop
    cmp/eq #1,r0
    bf qk_out
    mov.l F_body,r4
    bsr qb_frombody
    nop
    mov #1,r0
qk_out:
    lds.l @r15+,pr
    rts
    nop
qb_frombody:                    ; r4 = body: apply the MF_tab fields that carry a value (bit 7 and a known code; +0x18 QV
                                ; 0x80..0x83, +0x19 AUTO LOAD 0x80..0x82, +0x1a COLOR 0x80 / 0x81), the others stay.
                                ; No pack here (not a `jmp` into the whole packer chain): every stock
                                ; caller packs the settings record right after a successful apply (0x08d98006, 0x08d98434,
                                ; 0x08d9e2b6), once, with all the fields - as the MK2's callers do (pool 0x094fbcec)
    bra mf_get
    add #{MF.MYSET0},r4

; ------------------------------------------------------------------ the MY SETTINGS fields
; MF_tab (mysettings_fields.py, QBV_FIELDS): {MF.MF_ENT} bytes per field = u32 state word; u8 data byte, u8 n codes, 0, 0;
; u8 codes[4] (state k <-> code codes[k]). r4 = where data byte 0 lies (MYSETTING body + {MF.MYSET0}, DUPLICATION packet
; + {MF.DUP0:#x}); r4, r8..r14 and pr kept.
mf_put:                         ; every field's byte = 0x80 | codes[state] (a state >= n: state 0). Clobbers r0..r3, r5, r6
    mova MF_tab,r0
    mov r0,r5
    mov #{len(MF.QBV_FIELDS)},r6
mp_loop:
    mov.l @r5,r1
    mov.l @r1,r2                ; state
    mov.b @(5,r5),r0
    extu.b r0,r0                ; n
    cmp/hs r0,r2
    bf mp_ok
    mov #0,r2                   ; (never: the setters / readers keep it in range) out of range: state 0
mp_ok:
    mov r5,r0
    add #8,r0
    mov.b @(r0,r2),r1           ; codes[state]
    mov #-128,r0
    or r0,r1                    ; 0x80 | code
    mov.b @(4,r5),r0
    extu.b r0,r0                ; data byte
    mov.b r1,@(r0,r4)
    dt r6
    bf/s mp_loop
    add #{MF.MF_ENT},r5
    rts
    nop
mf_get:                         ; every field's byte with bit 7 and a code in codes[0..n-1] -> state = its index; any other
    mova MF_tab,r0              ; byte leaves the state. Clobbers r0..r3, r5..r7
    mov r0,r5
    mov #{len(MF.QBV_FIELDS)},r6
mg_loop:
    mov.b @(4,r5),r0
    extu.b r0,r0
    mov.b @(r0,r4),r0           ; the byte
    tst #128,r0
    bt mg_next                  ; no value
    and #127,r0
    mov r0,r1                   ; code
    mov.b @(5,r5),r0
    extu.b r0,r2                ; n
    mov r5,r3
    add #8,r3                   ; codes
    mov #0,r7                   ; k
mg_find:
    cmp/hs r2,r7
    bt mg_next                  ; not a code of this field: leave it
    mov.b @r3+,r0
    cmp/eq r1,r0
    bt mg_hit
    bra mg_find
    add #1,r7
mg_hit:
    mov.l @r5,r0
    mov.l r7,@r0                ; state = k
mg_next:
    dt r6
    bf/s mg_loop
    add #{MF.MF_ENT},r5
    rts
    nop

; ------------------------------------------------------------------ UTILITY > DUPLICATION
qb_dup:                         ; = the unlock FUN_08cfc186 through its single-use pool word {DUP_POOL:#x}: the DUPLICATION sender
                                ; FUN_08da4aae calls it right after its last packet store, r4 = its handle. The MF_tab fields
                                ; into the packet (+0x3c QUANTIZE BEAT VALUE, +0x3d HOT CUE AUTO LOAD, +0x3e HOT CUE COLOR =
                                ; 0x80 | code, as the MK2's sender 0x09503f0e / 0x09503f1e / 0x09503f2e; +0x49 PHASE METER
                                ; stays 0, as there), then the unlock with r4..r7 and pr as the sender left them (it returns
                                ; to the sender, which then copies the packet out and sends it)
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    sts.l pr,@-r15
    mov.l D_pkt,r4
    bsr mf_put
    add #{MF.DUP0},r4
    lds.l @r15+,pr
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l D_next,r1
    jmp @r1
    mov.l @r15+,r4
.align 4
D_pkt:
    .long {MF.DUP_PKT:#x}
D_next:
    .long {DUP_NEXT:#x}
F_tail_next:
    .long {tail_next if isinstance(tail_next, str) else hex(tail_next)}
F_load_next:
    .long {LOAD_NEXT:#x}
F_link_next:
    .long {LINK_NEXT:#x}
F_body:
    .long {BODY_LINK:#x}
MF_tab:
{MF.mf_tab_src(MF.QBV_FIELDS, {'QV': QV, 'AUTOLD': AUTOLD, 'ST': ST})}"""
code_addr = alloc(0x600, 4)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x600, hex(len(code))
put_bytes(code_addr, code)
L = a.labels


# ------------------------------------------------------------------------------------------------ Utility row (as stage 1)
def clone(start, length, repl):
    body = bytearray(img[start - B:start - B + length])
    pool = {}
    dst = alloc(length + 4 * 16)
    patches = []
    for off in range(0, length, 2):
        w = struct.unpack_from('<H', body, off)[0]
        if (w & 0xf000) == 0xd000:
            tgt = ((start + off) & ~3) + 4 + (w & 0xff) * 4
            assert tgt >= start + length, "literal inside the function body"
            val = repl.get(u32(tgt), u32(tgt))
            pool.setdefault(val, None)
            patches.append((off, w, val))
        assert (w & 0xf000) != 0x9000 and (w >> 8) != 0xc7, f"unsupported pc-relative op at {start + off:#x}"
    pool_base = (dst + length + 3) & ~3
    order = list(pool)
    for i, v in enumerate(order):
        pool[v] = pool_base + 4 * i
    for off, w, val in patches:
        pc = dst + off
        d = (pool[val] - ((pc & ~3) + 4)) // 4
        assert 0 <= d < 256 and (pool[val] - ((pc & ~3) + 4)) % 4 == 0
        struct.pack_into('<H', body, off, (w & 0xff00) | d)
    put_bytes(dst, bytes(body))
    for v, pa in pool.items():
        put32(pa, v)
    assert pool_base + 4 * len(order) <= dst + length + 4 * 16
    return dst


DISP = clone(DISP_SRC, DISP_LEN, {OLD_GETTER: L['qb_get']})
COMMIT = clone(COMMIT_SRC, COMMIT_LEN, {OLD_SETTER: L['qb_set']})
old = [bytes(img[CUR_ARR - B + i * RECSZ:CUR_ARR - B + (i + 1) * RECSZ]) for i in range(CUR_N)]
labels = [struct.unpack_from('<I', r, 0)[0] for r in old]
assert labels.count(LABEL_LOADLOCK) == 1 and labels.count(LABEL_SLIP) == 1
INSERT_AT = labels.index(LABEL_LOADLOCK) + 1                    # under LOAD LOCK = the 3rd row, like the MK2
slip = old[labels.index(LABEL_SLIP)]
new = bytearray(slip)
struct.pack_into('<I', new, 0x00, 0xa0000000 | LABEL & 0x1fffffff)
struct.pack_into('<I', new, 0x04, VALS)
struct.pack_into('<I', new, 0x08, len(VALUES))
struct.pack_into('<I', new, 0x0c, 0xffffffff)
struct.pack_into('<I', new, 0x10, 0xffffffff)
struct.pack_into('<I', new, 0x1c, DISP)
struct.pack_into('<I', new, 0x28, COMMIT)
recs = old[:INSERT_AT] + [bytes(new)] + old[INSERT_AT:]
ARR = alloc(len(recs) * RECSZ)
put_bytes(ARR, b''.join(recs))
CNT = alloc(4)
put32(CNT, len(recs))
for a_ in LIT_BASE:
    put32(a_, ARR)
for a_ in LIT_CNT:
    put32(a_, CNT)

# ------------------------------------------------------------------------------------------------ hooks
for pool, _, _ in SITES:
    put32(pool, L['qb_conv'])
put32(INFO_POOL, L['qb_info'])
assert REC_PACK % 4 == 2 and ((REC_PACK & ~3) + 8) == REC_PACK + 6 and REC_UNPACK % 4 == 0
if PACK_HOOKED:
    put32(REC_PACK + 6, L['qb_pack'])
else:
    put_bytes(REC_PACK, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['qb_pack']))
if UNPACK_HOOKED:
    put32(REC_UNPACK + 8, L['qb_unpack'])
else:
    put_bytes(REC_UNPACK, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L['qb_unpack']))
assert ((SAVE_TAIL & ~3) + 8) == SAVE_TAIL + 6
if TAIL_HOOKED:
    put32(SAVE_TAIL + 6, L['qb_save_tail'])
else:
    put_bytes(SAVE_TAIL, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['qb_save_tail']))
for p in LOAD_POOLS:
    put32(p, L['qb_load'])
put32(LINK_POOL, L['qb_link'])
put32(DUP_POOL, L['qb_dup'])                    # the DUPLICATION sender's unlock
assert img[L['MF_tab'] - B:L['MF_tab'] - B + MF.MF_ENT * len(MF.QBV_FIELDS)] == \
    MF.mf_tab_bytes(MF.QBV_FIELDS, {'QV': QV, 'AUTOLD': AUTOLD, 'ST': ST}) and all(MF.FIELD[n].dup for n in MF.QBV_FIELDS)

open(sys.argv[2], 'wb').write(img)
print(f"qbv: code {code_addr:#x}..{code_addr + len(code):#x}, tables to {cur:#x}, QV {QV:#x}, Utility row {INSERT_AT} of {len(recs)}, "
      f"sites {sum(len(s[2]) for s in SITES)}; MY SETTINGS / DUPLICATION fields QV, AUTO LOAD {AUTOLD:#x}, COLOR {ST:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'QV': QV, 'SITE_TAB': SITE_TAB, 'NODE_LIST': NODE_LIST, 'VALUE_NODES': VALUE_NODES, 'X_MK2': X_MK2, 'X_STOCK': X_STOCK, 'labels': L, 'ARR': ARR, 'CNT': CNT, 'NREC': len(recs), 'INSERT_AT': INSERT_AT,
           'DISP': DISP, 'COMMIT': COMMIT, 'VALS': VALS, 'LABEL': LABEL,
           'SITES': [[pool, list(loads), [list(s) for s in sites]] for pool, loads, sites in SITES],
           # the MY SETTINGS fields: stage 1's words, the table, the DUPLICATION hook
           'ST': ST, 'AUTOLD': AUTOLD, 'MF_tab': L['MF_tab'], 'MF_FIELDS': list(MF.QBV_FIELDS), 'DUP_POOL': DUP_POOL,
           'chain': {'pack': pack_next if isinstance(pack_next, int) else L['qb_pack_replay'],
                     'unpack': unpack_next if isinstance(unpack_next, int) else L['qb_unpack_replay'],
                     'tail': tail_next if isinstance(tail_next, int) else L['qb_tail_stock'],
                     'load': LOAD_NEXT, 'link': LINK_NEXT, 'dup': DUP_NEXT}},
          open(sys.argv[2] + '.syms.json', 'w'))
