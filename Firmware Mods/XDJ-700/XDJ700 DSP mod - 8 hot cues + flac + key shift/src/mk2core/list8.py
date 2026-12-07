"""list8.py: the XDJ-1000MK2's 8-entry GUI deck-slot list on route B (MK2CORE_LIST8; the MK2 has the list 8 wide, the 700
only 3).
See docs/ROUTE_B.md "the GUI deck-slot list".

The 700 GUI draws the active hot loop's section (the orange part of the detail / PERFORM waveform) and the A..C deck-slot
markers from its deck-slot list: the cue message handler FUN_08dc5124 (0x08dc539c..0x08dc5590) fills 3 entries {+0, +4 flags
(0x40 valid, 0x20 loop, 8 active loop, 1 kind 0x17), +8 in, +0xc out} at 0x0c0cca48 from deck slots 1..3, after the init
FUN_08dc4d64 ({0, 0, -1, -1}); the frame builder FUN_08db5e6a (gui_task) copies the current-loop record 0x0c0cca38 and the
list into its frame copy 0x0ba6d0e0 / 0x0ba6d0f0, and its deck-slot pass FUN_08db4d30 (pool word 0x08db6374, jsr at
0x08db629c) marks the columns.  The XDJ-1000MK2 has the same chain 8 wide: handler FUN_09538264 (slots 1..8, list
0x0e31f4cc, 0x80 bytes), init 0x09537cc6 (mov #4: 2 entries a turn), builder copy 0x09522a74 (0x0daac9c8) and builder pass
FUN_09520c72 0x09520e34 (8 entries, the 101-marker cap).  The 700's list has no room (its memory cue list follows), so:
  G   the GUI current-loop record + an 8-entry list (0x90 B, MK2 packing) in the transplant RAM block, last (after RN9)
  F   the whole packed frame copy (current record F+0, list F+0x10, memory cue list F+0x90, hot cue list F+0x130 = 0x160 B):
      the frame clear at 0x08db68c8 spans current record .. hot cue list from one base, so all of it moves together
  words the 19 pool words of every reader / writer of [0x0c0cca38, 0x0c0cca78) and [0x0ba6d0e0, 0x0ba6d1f0) (POOLS; their
      loader sets asserted), 5 immediates (IMMS: handler slots 1..8 = MK2 FUN_09538264, init 8 entries = the MK2's mov #4,
      builder copies 112 + 32 = the MK2's 16 + 0x80, frame clear 0x160), the deck-slot pass pool word -> l8_pass
  l8_pass  FUN_08db4d30 for entries 0..2 (stock, from F+0x10), then the stock loop-section rule for entries 3..7 with the
      101-marker cap (the MK2's 8-entry pass); D..H entries get no column marker bits / no marker list entry (the 700's
      16-bit column flag word has no room for them; Tweaks stage 14 draws the D..H letters from hc4's tables)
Not ported (no 700 twin): the MK2's REC-time OR path / flag 0x80 (FUN_09498cec), its entry colour word +0, its previous-state
block 0x0e31f66c (memcmp + stamps); the 700's alternate handler FUN_08dc57d8 (no MK2 twin) keeps its 3-slot loop.
The header words (0x0c0cca2c..+0xb, 0x0ba6d0dc), the memory cue / hot cue lists of the GUI block stay where they are.
MK2CORE_LIST8=0 (transplant.py): none of this, byte for byte (the stock pass)."""
import os
import struct

LIST8_ENV = os.environ.get('MK2CORE_LIST8', '1')
assert LIST8_ENV in ('0', '1'), 'MK2CORE_LIST8: 0 or 1'
LIST8 = LIST8_ENV == '1'

# ------------------------------------------------------------------ the stock 700 structures (f2569ed8 = stock values)
GUI_HDR, GUI_CUR, GUI_LIST, GUI_MEM, GUI_HC, GUI_END = 0x0c0cca2c, 0x0c0cca38, 0x0c0cca48, 0x0c0cca78, 0x0c0ccb18, 0x0c0ccb48
FRM_HDR, FRM_CUR, FRM_LIST, FRM_MEM, FRM_HC, FRM_END = 0x0ba6d0dc, 0x0ba6d0e0, 0x0ba6d0f0, 0x0ba6d120, 0x0ba6d1c0, 0x0ba6d1f0
OLD_GUI = (GUI_CUR, GUI_MEM)            # dead after the move (FUN_08dc4d4c's 0x11c clear still covers it, harmless)
OLD_FRM = (FRM_CUR, FRM_END)            # dead after the move
NSLOT, ESZ = 8, 0x10
G_SIZE = 0x10 + NSLOT * ESZ             # 0x90: current-loop record + 8 entries
F_LIST, F_MEM, F_HC = 0x10, 0x10 + NSLOT * ESZ, 0x10 + NSLOT * ESZ + 0xa0
F_SIZE = F_HC + 3 * ESZ                 # 0x160
assert (F_LIST, F_MEM, F_HC, F_SIZE) == (0x10, 0x90, 0x130, 0x160) and FRM_HC - FRM_MEM == F_HC - F_MEM == 0xa0
PASS, PASS_POOL, PASS_READER = 0x08db4d30, 0x08db6374, 0x08db629c   # FUN_08db4d30 and its only call
MEMCPY, MEMSET = 0x08e1d2e0, 0x08e1d954
WF_CNT, COL_OFF = 0x0ba3c050, 0x0002ee10                          # the column count / its +0x2ee10 column array pointer
PASS_CNT_POOL, PASS_OFF_POOL = 0x08db4f90, 0x08db4f94             # the stock pass's own words for them (asserted)
CAP = 101                                                         # the marker list 0x0ba6ca8c holds 101 x 16 B

# POOLS: (pool word, old value, loaders, (base 'G' / 'F', offset), role)
POOLS = [
    (0x08db6090, GUI_CUR, {0x08db6012}, ('G', 0), 'builder copy #1 source (current record + entries 0..5)'),
    (0x08dc4f78, GUI_CUR, {0x08dc4d64}, ('G', 0), 'init FUN_08dc4d64: the current record'),
    (0x08dc535c, GUI_CUR, {0x08dc52c4, 0x08dc52ee}, ('G', 0), 'handler FUN_08dc5124 fills the current record'),
    (0x08dc57c0, GUI_CUR, {0x08dc5694}, ('G', 0), 'handler memory-cue walk compares record +8'),
    (0x08dc5c6c, GUI_CUR, {0x08dc5afe}, ('G', 0), 'alternate handler FUN_08dc57d8: the current record'),
    (0x08dc4f7c, GUI_LIST, {0x08dc4d6a}, ('G', 0x10), 'init FUN_08dc4d64: the list (8 entries)'),
    (0x08dc55e0, GUI_LIST, {0x08dc550a}, ('G', 0x10), 'handler FUN_08dc5124: list + i x 16 (slots 1..8)'),
    (0x08dc5c70, GUI_LIST, {0x08dc5b1a}, ('G', 0x10), 'alternate handler FUN_08dc57d8: the list (its 3 slots)'),
    (0x08db6330, GUI_LIST, {0x08db609a}, ('G', 0x70), 'builder copy #2 source (entries 6..7)'),
    (0x08db608c, FRM_CUR, {0x08db600a}, ('F', 0), 'builder r10: copy #1 destination, the current-record pass base'),
    (0x08db6b30, FRM_CUR, {0x08db68ce}, ('F', 0), 'builder frame clear base (current record .. hot cue list)'),
    (0x08db4f88, FRM_LIST, {0x08db4d58}, ('F', F_LIST), 'stock deck-slot pass FUN_08db4d30: entries 0..2'),
    (0x08db6334, FRM_LIST, {0x08db609c}, ('F', 0x70), 'builder copy #2 destination (entries 6..7)'),
    (0x08db633c, FRM_MEM, {0x08db60aa, 0x08db62de}, ('F', F_MEM), 'builder: memory cue list copy / pass'),
    (0x08db6620, FRM_MEM, {0x08db63fa, 0x08db6430, 0x08db65ae, 0x08db65d2}, ('F', F_MEM), 'builder: memory cue list pass'),
    (0x08db6378, FRM_MEM + 8, {0x08db62be}, ('F', F_MEM + 8), 'builder: memory cue list +8'),
    (0x08db6344, FRM_HC, {0x08db60ba}, ('F', F_HC), 'builder: hot cue list copy'),
    (0x08db6890, FRM_HC, {0x08db6664, 0x08db670a, 0x08db6750, 0x08db6840, 0x08db687a}, ('F', F_HC),
     'builder: hot cue list pass (A..C)'),
    (0x08db688c, FRM_HC + 8, {0x08db664c}, ('F', F_HC + 8), 'builder: hot cue list +8'),
]
assert len(POOLS) == 19
# IMMS: (address, old, new, role); none in a delay slot, none PC-relative (verify_list8 V4 / V9)
IMMS = [
    (0x08db6018, 0xe610, 0xe670, 'builder copy #1: mov #16,r6 -> mov #112,r6 (current record + entries 0..5)'),
    (0x08db609e, 0xe630, 0xe620, 'builder copy #2: mov #48,r6 -> mov #32,r6 (entries 6..7)'),
    (0x08db68c8, 0xe644, 0xe658, 'builder frame clear: mov #68,r6 -> mov #88,r6 (x 4 = 0x160)'),
    (0x08dc4d6c, 0xe401, 0xe404, 'init: mov #1,r4 -> mov #4,r4 (8 entries, 2 a turn = MK2 0x09537ccc)'),
    (0x08dc539e, 0xeb03, 0xeb08, 'handler: mov #3,r11 -> mov #8,r11 (slots 1..8 = MK2 FUN_09538264)'),
]
# UNCHANGED (asserted, verify_list8 V11): (address, halfword, why)
UNCHANGED16 = [
    (0x08dc4d50, 0xe647, 'FUN_08dc4d4c GUI clear: 71 words (header .. hot cue list; G is rewritten by the init)'),
    (0x08dc5b16, 0xec03, 'FUN_08dc57d8 alternate loop: 3 slots (no MK2 twin)'),
    (0x08db4e96, 0xee03, 'the stock deck-slot pass: entries 0..2 (l8_pass does 3..7)'),
    (0x08db670e, 0xe203, 'the builder\'s hot cue list pass bound 3 (cmp/ge before the read at 0x08db6726)'),
    (0x08dc570a, 0xe603, 'the handler\'s hot cue walk: A..C (mov #3,r6 / cmp/gt)'),
    (0x08db4d5e, 0xee65, 'the stock pass\'s 101-marker cap'),
]
# the handler's 8-slot inputs (own8 tables; transplant asserts them against own8's layout)
HANDLER_REC_POOLS = (0x08dc55c0, 0x08dc5c54)   # -> own8 'mra' (9 x 0x68)
HANDLER_KIND_POOL = 0x08dc55cc                 # -> own8 'r' (8 x 0x10)
HANDLER_SLOTID = (0x08dc55b4, 0x08d37930)      # FUN_08d37930: identity for 1..8 in the Combined app


def layout(rc):
    """G and F at rc (16-aligned) -> ({'G', 'F', ...}, the next free RAM)"""
    g = (rc + 15) & ~15
    f = g + G_SIZE
    assert g % 16 == 0 and f % 16 == 0
    return {'G': g, 'F': f, 'g_size': G_SIZE, 'f_size': F_SIZE, 'end': f + F_SIZE}, f + F_SIZE


def new_value(l8, where):
    base, off = where
    return l8[base] + off


def routines(l8):
    """l8_pass (the shim area, emitted last).  The ABI of FUN_08db4d30: r4 = &the marker counter (s16).  FUN_08db4d30 for
    entries 0..2 exactly as stock (it reads F+0x10 now), then entries 3..7 with the stock pass's loop-section rule: the
    101-marker cap per entry, flag 0x40 and flag 8, out <= the column count, in < out, column flag 8 over in..out
    inclusive (the count and the array pointer re-read each column; a count 0 writes nothing, as the stock spin).
    Keeps r8..r15, pr, MACH / MACL, GBR; no FPU use (the caller re-masks FPSCR after the call)."""
    if not LIST8:
        return []
    return ['.align 4', 'l8_pass:', 'sts.l pr,@-r15', 'mov.l r12,@-r15', 'mov.l r13,@-r15', 'mov.l r14,@-r15', 'mov r4,r14',
            'mov.l L8_stock,r0', 'jsr @r0', 'nop',                              # entries 0..2: the stock pass (r4 kept)
            'mov.w @r14,r0', 'cmp/pz r0', 'bf l8_out',                         # counter < 0: the stock pass did nothing
            'mov.l L8_list,r12', 'add #48,r12', 'mov #3,r13',
            'l8_e:', 'mov.w @r14,r0', 'mov #%d,r1' % CAP, 'cmp/ge r1,r0', 'bt l8_out',   # cap (stock 0x08db4d5e)
            'mov.b @(4,r12),r0', 'tst #64,r0', 'bt l8_n', 'tst #8,r0', 'bt l8_n',
            'mov.l @(8,r12),r5', 'mov.l @(12,r12),r6', 'mov.l L8_cnt,r1', 'mov.l @r1,r2',
            'cmp/hi r2,r6', 'bt l8_n',                                         # out > count (stock 0x08db4e54)
            'cmp/hi r5,r6', 'bf l8_n',                                         # out > in (stock 0x08db4e58 / 5c)
            'mov r5,r7', 'shll2 r7', 'shll r7',
            'l8_c:', 'mov.l @r1,r2', 'tst r2,r2', 'bt l8_n',
            'mov.l L8_off,r0', 'mov.l @(r0,r1),r3', 'add r7,r3', 'mov.w @r3,r0', 'or #8,r0', 'mov.w r0,@r3',
            'add #1,r5', 'add #8,r7', 'cmp/hi r6,r5', 'bf l8_c',               # in..out inclusive
            'l8_n:', 'add #1,r13', 'add #16,r12', 'mov r13,r0', 'cmp/eq #%d,r0' % NSLOT, 'bf l8_e',
            'l8_out:', 'mov.l @r15+,r14', 'mov.l @r15+,r13', 'mov.l @r15+,r12', 'lds.l @r15+,pr', 'rts', 'nop',
            '.align 4', 'L8_stock: .long %#x' % PASS, 'L8_list: .long %#x' % (l8['F'] + F_LIST),
            'L8_cnt: .long %#x' % WF_CNT, 'L8_off: .long %#x' % COL_OFF]


def pc_loaders(img, base, pool):
    """every `mov.l @(disp,pc),Rn` in the image that loads the word at `pool` -> {pc: n}"""
    out = {}
    lo = max(base, (pool - 4 - 255 * 4) & ~1)
    for pc in range(lo, pool, 2):
        op = struct.unpack_from('<H', img, pc - base)[0]
        if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 == pool:
            out[pc] = (op >> 8) & 15
    return out


def apply(out, B, L, R, l8, ram8):
    """the 19 pool words, the 5 immediates and the pass pool word; every old value, every loader set, the unchanged
    halfwords and the handler's own8 inputs asserted first.  -> {'sites': {pool: [old, new, role]}, 'imm': {...}}"""
    u16 = lambda a: struct.unpack_from('<H', out, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', out, a - B)[0]
    for a, v, why in UNCHANGED16:
        assert u16(a) == v, 'list8: %#x is %#06x, not %#06x (%s)' % (a, u16(a), v, why)
    for p in HANDLER_REC_POOLS:
        assert u32(p) == ram8['mra'], 'list8: the handler\'s record table word %#x is %#x, not own8 mra' % (p, u32(p))
    assert u32(HANDLER_KIND_POOL) == ram8['r'], 'list8: the handler\'s kind-0x17 table word is %#x' % u32(HANDLER_KIND_POOL)
    assert u32(HANDLER_SLOTID[0]) == HANDLER_SLOTID[1], 'list8: the handler\'s slot id getter changed'
    assert u32(PASS_CNT_POOL) == WF_CNT and u32(PASS_OFF_POOL) == COL_OFF, 'list8: the stock pass\'s column words changed'
    assert u32(0x08db6088) == MEMCPY and u32(0x08db6b2c) == MEMSET, 'list8: the builder\'s memcpy / memset words changed'
    assert set(pc_loaders(out, B, PASS_POOL)) == {PASS_READER} and u16(PASS_READER + 2) == 0x430b, \
        'list8: the deck-slot pass pool word\'s readers changed'
    assert u32(PASS_POOL) == PASS, 'list8: the deck-slot pass pool word %#x is %#x (changed by another stage?)' % (
        PASS_POOL, u32(PASS_POOL))
    sites, imm = {}, {}
    for pool, old, lds, where, role in POOLS:
        got = pc_loaders(out, B, pool)
        assert u32(pool) == old, 'list8: %#x is %#x, not %#x (%s)' % (pool, u32(pool), old, role)
        assert set(got) == lds, 'list8: %#x loaders %s, not %s' % (pool, sorted(map(hex, got)), sorted(map(hex, lds)))
    for a, old, new, role in IMMS:
        assert u16(a) == old, 'list8: %#x is %#06x, not %#06x (%s)' % (a, u16(a), old, role)
    for pool, old, lds, where, role in POOLS:
        nv = new_value(l8, where)
        struct.pack_into('<I', out, pool - B, nv)
        sites[pool] = [old, nv, role]
    for a, old, new, role in IMMS:
        struct.pack_into('<H', out, a - B, new)
        imm[a] = [old, new, role]
    struct.pack_into('<I', out, PASS_POOL - B, L['l8_pass'])
    sites[PASS_POOL] = [PASS, L['l8_pass'], 'the builder\'s deck-slot pass -> l8_pass (entries 0..2 stock, 3..7)']
    R('list8 (T5-12b): G %#x (current record + 8 entries), F %#x (the packed frame copy, 0x160); %d pool words, %d '
      'immediates (handler slots 1..8, init 8 entries, copies 112 + 32, clear 0x160); pass pool %#x -> l8_pass %#x' % (
          l8['G'], l8['F'], len(POOLS), len(IMMS), PASS_POOL, L['l8_pass']))
    return {'sites': sites, 'imm': imm}
