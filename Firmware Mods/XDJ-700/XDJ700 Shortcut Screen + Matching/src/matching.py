"""MATCHING (the XDJ-1000MK2's browse category 26) on the XDJ-700 - the browse-task half the 700 leaves out.

The 700 keeps everything below its browse task: the root menu item ([MATCHING], kind 26, column 0xaa, from the stick's
export.pdb), the database server's MATCHING request (0x1017: FUN_08bc77fa case 0x17 -> FUN_08c4c074, the
djdbexRecommendLike rows that name the track, both ways round; it answers linked players), the client's request builder
(FUN_08b737c0, which every list request goes through) and the per-device loaded-track records (FUN_08cf78e4). What it
leaves out, against the MK2 (findings section 7):
  1. the root list asks the server for the categories in a mask, 0x00ffffff (or 0x00fdffff): bit 26 (MATCHING) is not
     in it. The MK2 asks with 0x04ffffff / 0x04fdffff (FUN_092c35cc). Four functions carry the mask as a literal pair.
  2. the per-category fetch (FUN_08b9ba74: depth = the list on screen, root = 1; it fetches what the cursor row opens,
     for the preview and the next list) has a case for categories 1..24 only. The MK2's (FUN_092c8xxx) has 26: its
     MATCHING case FUN_092ca09c - depth 1 (cursor on [MATCHING]): the PLAYER rows, counted (FUN_092c3284), no request;
     depth 2 (cursor on PLAYER n): the 0x1017 request with player n's loaded track (its source must be the media being
     browsed); depth 3 (cursor on a matched track): the track's metadata (0x2002).
  3. the list renderer (FUN_08b95f80, the MK2's FUN_092c2498) fetches the visible rows from the server. For the
     MATCHING list (its header column 0xaa, depth 2) the MK2 builds them itself: one row per player whose state block
     (browse context + 0xc4 + p * 0x914 on the 700, 0x938 on the MK2) is 1 - icon 0x4f + n (the player badge), text
     "PLAYER n", id = that player's loaded track (FUN_092c32b2 + its device record).
  4. the root row's column -> category converter (FUN_08b9dc36, the MK2's FUN_092cc4be) passes 1..0x18 (and a few
     more) and answers 0 for 26, so the fetch never sees MATCHING; the MK2's passes 0x19 and 0x1a too. Its entry
     jumps to mconv: 26 -> 26, the rest back into its range check.
  5. the count of the list being entered (FUN_08b9528a, the MK2's FUN_092c158a) has a second per-category switch for
     1..24; the MK2's has 26: FUN_092c5b18 - depth 2 (the MATCHING list): the title of the row entered, the PLAYER
     rows' count; depth 3 (PLAYER n entered): the title = n's loaded track (GetOneData_SongInfo through a temporary
     handle on its media; "Not Loaded." without one), its id kept in depth 2's state, the 0x1017 request's count. Same
     hook as 2.: the out-of-range branch to category 24's case block, whose function pointer becomes kc.
  6. the request builder (FUN_08b737c0, dbcl_GetULong) puts its id in the request's third argument only for the types
     it lists; the MK2's (FUN_092913a4) lists 0x1015 and 0x1017 as well, and the server reads MATCHING's track from the
     third argument (the second is a flag). The 700's own goes on putting it in the second (the server then gets
     track 0 and caches the empty answer). MATCHING's requests go through a copy of it (REQ1017: its code and literal
     pools, position independent but for one bsr, which goes through a trampoline) whose type test always takes the
     third-argument path (and clears the second), so a linked MK2 / NXS2 serving the stick reads them right too.
"""
import re
import struct

class _Pin:
    """expected stock bytes kept as length + SHA-256 only: equal to exactly those bytes"""
    def __init__(self, n, h): self.n, self.h = n, h
    def __len__(self): return self.n
    def __eq__(self, o):
        import hashlib as _h
        return isinstance(o, (bytes, bytearray, memoryview)) and len(o) == self.n and _h.sha256(bytes(o)).hexdigest() == self.h
    __hash__ = None



# ---- the 700 (v1.15) browse task
CTX_SRC, CTX_DEPTH, CTX_LIST, CTX_U16 = 4, 0x6998, 0x6970, 0x6a22   # +4 source, depth[src], list[src], a list-type word
CTX_STATE = 0x10c78                             # + src * 0x1920 + depth * 0x218: the per-depth state (+0xc id,
CTX_HDR = CTX_STATE + 0x218                     # +0x10 icon, +0x12, +0x14, +0x118 text); depth 1's +0x10 = the column
CTX_ROWS, CTX_COL2 = 0x88f0, 0xe6dc            # + src * 0x9b8: [count][rows of 0x114]; the second column's count
CTX_BLOCKS, BLOCK_SZ = 0xc4, 0x914              # the 4 player state blocks: +0 state (1 = there), +8 the player
ROW_SZ, ROWS_MAX = 0x114, 9
COL_MATCHING, KIND_MATCHING, ICON_PLAYER0 = 0xaa, 26, 0x4f
MASK_PAIRS = [(0x08b7c32c, 0x08b7c338), (0x08b7c844, 0x08b7c854), (0x08b84798, 0x08b847a4), (0x08b97178, 0x08b97188)]
MASK_LOADS = {0x08b7c32c: 0x08b7c136, 0x08b7c338: 0x08b7c178, 0x08b7c844: 0x08b7c658, 0x08b7c854: 0x08b7c6a4,
              0x08b84798: 0x08b846b4, 0x08b847a4: 0x08b846fa, 0x08b97178: 0x08b96f04, 0x08b97188: 0x08b96f52}
ROOTMENU = 0x08b7494c                           # dbcl_GetRootMenuItems: each pair is its third argument
FETCH, SW_RANGE, SW_OUT, SW_K24, SW_K24_LIT, K24_FN = 0x08b9ba74, 0x08b9bba6, 0x08b9bbb0, 0x08b9bc00, 0x08b9be0c, 0x08b9d414
RENDER = 0x08b95f80
CONV, CONV_IN = 0x08b9dc36, 0x08b9dc46            # the converter, and its table dispatch (r2 = value - 1, r6 = 0)
REQ, META, DEVREC, PLAYER_TABLE, COPY16 = 0x08b737c0, 0x08b74d80, 0x08cf78e4, 0x0a8be54c, 0x08dfb18a
CSW_RANGE, CSW_OUT, CSW_K24, CSW_K24_LIT, CK24_FN = 0x08b95664, 0x08b9566c, 0x08b95a74, 0x08b95c74, 0x08b9935c
REQ_HI, REQ_CHAIN, REQ_ARG3, REQ_BSR, REQ_BSR_T = 0x08b73b6c, 0x08b7382c, 0x08b73a2c, 0x08b73ace, 0x08b72edc
LOAD_LIT, LOAD_RET, LOAD_PREP = 0x08b84d78, 0x08b84ae8, 0x08b74c48   # FUN_08b95256 on it; the generic branch
PV_GLB_LIT, PV_GNR_LIT, PV_FIN_LIT = 0x08b9b164, 0x08b9b170, 0x08b9b420
GETLEFT, GETNEXT, FINISH, EDBMALLOC, CTXP = 0x08b742b4, 0x08b74474, 0x08b74652, 0x08c5289c, 0x09815c08
CTX_KIND = CTX_HDR + 0xc                        # + src * 0x1920: the entered list's category (column, raw)
DEPTH_IDX, OPEN_H, SONGINFO, FREE_REC, CLOSE_H, MEMSET = 0x08b924c4, 0x08b908a6, 0x08b7f298, 0x08b74634, 0x08b90946, \
    0x08e1d954
REQ_MATCHING = 0x1017


def bra(at, to):
    d = to - (at + 4)
    assert d % 2 == 0 and -4096 <= d <= 4094
    return 0xa000 | ((d // 2) & 0xfff)


def build(img, B, alloc, Asm):
    u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    put16 = lambda a, v: struct.pack_into('<H', img, a - B, v & 0xffff)
    put32 = lambda a, v: struct.pack_into('<I', img, a - B, v & 0xffffffff)

    def loads(lit):                             # the mov.l sites that load the literal at lit
        return [a for a in range(lit - 1020, lit, 2) if u16(a) >> 12 == 0xd and (a & ~3) + 4 + (u16(a) & 0xff) * 4 == lit]

    # 1. the root list's category mask
    for lo, lo2 in MASK_PAIRS:
        assert (u32(lo), u32(lo2)) == (0x00ffffff, 0x00fdffff), "the root menu category masks"
        assert loads(lo) == [MASK_LOADS[lo]] and loads(lo2) == [MASK_LOADS[lo2]], "the category mask loads"
    assert sum(u32(a) == ROOTMENU for a in range(0x08b7c000, 0x08b98000, 4)) == 4, "the four root menu requests"

    # 2. the per-category fetch: its switch `add #-1,r10; mov #23,r6; cmp/hi r6,r10; bf/s; mov r10,r2; bra <default>`
    #    sends categories past 24 to the default (-1). That bra goes to category 24's case block instead (`mov.l
    #    <fn>,r2; jsr @r2; mov r11,r4; bra <join>; mov r0,r9`), whose function pointer becomes kw: category 24 -> its
    #    own function, 26 -> m_fetch, the rest -1 as before (r10 = category - 1 is callee-saved, so live in kw).
    assert [u16(SW_RANGE + 2 * i) for i in range(5)] == [0x7aff, 0xe617, 0x3a66, 0x8f02, 0x62a3], "the category switch"
    assert u16(SW_OUT) == 0xa093 and u16(SW_OUT + 2) == 0x0009, "the switch's out-of-range branch"
    assert [u16(SW_K24 + 2 * i) for i in range(5)] == [0xd282, 0x420b, 0x64b3, 0xa068, 0x6903], "category 24's case"
    assert u32(SW_K24_LIT) == K24_FN and loads(SW_K24_LIT) == [SW_K24], "category 24's function"
    assert img[FETCH - B:FETCH - B + 2] == _Pin(2, '280c011dad758953a759f5fd10e33a2f016f02ade43d6098c670132cdb8f4290'), "FUN_08b9ba74"
    # 3. the renderer's entry: 6 register pushes (position independent), replaced by a jump to mrend
    assert [u16(RENDER + 2 * i) for i in range(7)] == [0x2f96, 0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22], \
        "FUN_08b95f80's entry"
    assert RENDER % 4 == 0
    # 4. the converter's entry: `extu.w r4,r2; mov #50,r5; add #-1,r2; cmp/hi r5,r2; bf/s <dispatch>; mov #0,r6;
    #    bra <return r6>` -> mov.l / jmp / nop / literal over its first 10 bytes (it starts at 2 mod 4)
    assert [u16(CONV + 2 * i) for i in range(8)] == [0x624d, 0xe532, 0x72ff, 0x3256, 0x8f02, 0xe600, 0xa073, 0x0009] \
        and [u16(CONV_IN + 2 * i) for i in range(4)] == [0x4200, 0xc701, 0x002d, 0x0023], "FUN_08b9dc36"
    assert CONV % 4 == 2 and u16(0x08b9dd2c) == 0x000b and u16(0x08b9dd2e) == 0x6063
    # 5. the count switch: `add #-1,r2; mov #23,r6; cmp/hi r6,r2; bf <dispatch>; bra <default>; nop`, category 24's
    #    case block `... mov.l <fn>,r1; mov.l @(12,r15),r6; exts.b r8,r7; mov r10,r4; mov r9,r5; mov #76,r0; mov.l
    #    @(r0,r15),r14; and r12,r11; mov.l r14,@r15; jsr @r1 ...` (r4 ctx, r5 list, r6 title, r7 flag, @r15 source)
    assert [u16(CSW_RANGE + 2 * i) for i in range(6)] == [0x72ff, 0xe617, 0x3266, 0x8b01, 0xa216, 0x0009], "the count switch"
    assert CSW_OUT == CSW_RANGE + 8 and [u16(CSW_K24 + 2 * i) for i in range(17)] == [
        0xdd7b, 0x4d0b, 0xe400, 0x7ffc, 0xdc7a, 0x0b6a, 0xd17c, 0x56f3, 0x678e, 0x64a3, 0x6593, 0xe04c, 0x0efe, 0x2bc9,
        0x2fe2, 0x410b, 0x4b6a], "the count switch's category 24 case"
    assert u32(CSW_K24_LIT) == CK24_FN and loads(CSW_K24_LIT) == [CSW_K24 + 12], "category 24's count function"
    assert u32(0x08b956a0) == CTX_KIND and u32(0x08b956a4) == CONV, "the count switch's category"
    assert [u16(DEPTH_IDX + 2 * i) for i in range(3)] == [0x74ff, 0xe609, 0x3466], "FUN_08b924c4"
    assert u32(0x08b7ef60) == OPEN_H and u32(0x08b85fa8) == SONGINFO and u32(0x08b7c874) == FREE_REC
    assert u32(0x08b77fbc) == CLOSE_H and u32(0x08b96280) == MEMSET
    # 7. the load handler's generic branch: `mov #3,r8; mov.l <FUN_08b95256>,r1; shll8 r8; mov #0,r5; add #120,r8;
    #    mov #3,r6; add r15,r8; mov.l @r8,r4; jsr @r1; mov.l @(24,r8),r7; mov.l r0,@(12,r8)`; its SEARCH case reads
    #    the rows (0x88f4) and calls FUN_08b74c48
    assert u32(LOAD_LIT) == 0x08b95256 and loads(LOAD_LIT) == [0x08b84ad6, 0x08b84afc, 0x08b84bde, 0x08b84c2c], \
        "the load handler's literal"
    assert [u16(LOAD_RET - 20 + 2 * i) for i in range(11)] == [0xe803, 0xd1a8, 0x4818, 0xe500, 0x7878, 0xe603, 0x38fc,
        0x6482, 0x410b, 0x5786, 0x1803], "the load handler's generic branch"
    assert u32(0x08b84d80) == CTX_ROWS + 4 and u32(0x08b84d84) == LOAD_PREP, "the load handler's SEARCH case"
    # 8. the preview builder's row reads, each loaded once
    assert (u32(PV_GLB_LIT), u32(PV_GNR_LIT), u32(PV_FIN_LIT)) == (GETLEFT, GETNEXT, FINISH), "the preview's reads"
    assert loads(PV_GLB_LIT) == [0x08b9af8c] and loads(PV_GNR_LIT) == [0x08b9b060] and loads(PV_FIN_LIT) == [0x08b9b2ac]
    assert [u16(0x08b9af7e + 2 * i) for i in range(3)] == [0x2f56, 0x2fa6, 0x2f56], "the preview's GetLeftBuf arguments"
    assert [u16(0x08b9a894 + 2 * i) for i in range(5)] == [0xe004, 0x4018, 0x70e8, 0x00fe, 0x880c], \
        "the preview's category at r15 + 0x3e8"
    assert u32(0x08b90304) == CTXP, "the browse context pointer"
    # (the callees, as the stock code calls them)
    assert u32(0x08b74e7c) == REQ and u32(0x08b9c318) == META and u32(0x08d9eb98) == DEVREC
    assert u32(0x08b96314) == COPY16 and u32(0x08b96310) == CTX_STATE and u32(0x08b96274) == CTX_ROWS
    assert u32(0x08b96278) == CTX_COL2 and u32(0x08b7c840) == CTX_HDR and u32(0x08b9c304) == CTX_STATE

    # 6. the request builder: its extent (code to 0x08b73b40, literals to REQ_HI), the type test's start (`mov.l
    #    @(8,r15),r6`, after the header's jsr), the third-argument store (`mov.l @(4,r15),r1; bra; mov.l r11,@(28,r1)`)
    #    and the one branch out of it (`bsr FUN_08b72edc; shll8 r5`)
    assert u16(REQ_CHAIN) == 0x56f2 and u16(REQ_CHAIN - 4) == 0x430b, "the request builder's type test"
    assert [u16(REQ_ARG3 + 2 * i) for i in range(3)] == [0x51f1, 0xa00d, 0x11b7], "the third-argument store"
    assert u16(REQ_BSR) == 0xba05 and u16(REQ_BSR + 2) == 0x4518, "the request builder's bsr"
    for x in range(REQ, 0x08b73b40, 2):
        w = u16(x)
        if w >> 12 in (0xa, 0xb):
            t = x + 4 + (((w & 0xfff) ^ 0x800) - 0x800) * 2
            assert REQ <= t < 0x08b73b40 or x == REQ_BSR, f"a branch out of the request builder at {x:#x}"
        elif w >> 12 == 0xd or w >> 8 == 0xc7:
            assert (x & ~3) + 4 + (w & 0xff) * 4 + 4 <= REQ_HI, f"a literal past the request builder at {x:#x}"
        elif w >> 12 == 0x9:
            assert x + 4 + (w & 0xff) * 2 + 2 <= REQ_HI
    REQ1017 = alloc(REQ_HI - REQ + 0x30, 4)
    img[REQ1017 - B:REQ1017 - B + REQ_HI - REQ] = img[REQ - B:REQ_HI - B]
    q = Asm(REQ1017 + REQ_HI - REQ, dict(ARG3=REQ1017 + REQ_ARG3 - REQ, EDC=REQ_BSR_T))
    q.src("""
q_chain:                    ; (the copy's type test) -> the third argument, the second 0
    mov.l   @(4,r15), r1
    mov     #0, r0
    mov.l   r0, @(24,r1)
    sts     fpscr, r0
    mov.l   q_mask, r1
    and     r1, r0
    lds     r0, fpscr
    bra     ARG3
    nop
q_tramp:                    ; (the copy's bsr FUN_08b72edc)
    mov.l   q_edc, r0
    jmp     @r0
    nop
    .align 4
q_mask:
    .long 0xffe7ffff
q_edc:
    .long EDC
""")
    qcode = q.assemble()
    assert REQ_HI - REQ + len(qcode) <= REQ_HI - REQ + 0x30
    img[REQ1017 + REQ_HI - REQ - B:REQ1017 + REQ_HI - REQ - B + len(qcode)] = qcode
    put16(REQ1017 + REQ_CHAIN - REQ, bra(REQ1017 + REQ_CHAIN - REQ, q.labels['q_chain']))
    put16(REQ1017 + REQ_CHAIN - REQ + 2, 0x0009)
    d = q.labels['q_tramp'] - (REQ1017 + REQ_BSR - REQ + 4)
    assert d % 2 == 0 and -4096 <= d <= 4094
    put16(REQ1017 + REQ_BSR - REQ, 0xb000 | ((d // 2) & 0xfff))

    S_PLAYER = alloc(16, 4)
    img[S_PLAYER - B:S_PLAYER - B + 16] = 'PLAYER '.encode('utf-16-le') + b'\0\0'
    PV = alloc(8, 4)                            # the preview's own read: [the next player block, blocks left]
    img[PV - B:PV - B + 8] = bytes(8)
    S_NOTLOADED = alloc(24, 4)                  # (the MK2's string, as the 700's main screen shows it)
    img[S_NOTLOADED - B:S_NOTLOADED - B + 24] = 'Not Loaded.'.encode('utf-16-le') + b'\0\0'
    CODE = alloc(0x800)
    a = Asm(CODE, dict(K24_FN=K24_FN, REQ=REQ, META=META, DEVREC=DEVREC, PLAYER_TABLE=PLAYER_TABLE, COPY16=COPY16,
                       S_PLAYER=S_PLAYER, CTX_STATE=CTX_STATE, CTX_HDR=CTX_HDR, CTX_DEPTH=CTX_DEPTH, CTX_LIST=CTX_LIST,
                       CTX_ROWS=CTX_ROWS, CTX_COL2=CTX_COL2, RENDER_BACK=RENDER + 12, CONV_IN=CONV_IN,
                       CK24_FN=CK24_FN, CTX_KIND=CTX_KIND, CONV=CONV, DEPTH_IDX=DEPTH_IDX, OPEN_H=OPEN_H,
                       SONGINFO=SONGINFO, FREE_REC=FREE_REC, CLOSE_H=CLOSE_H, MEMSET=MEMSET, S_NOTLOADED=S_NOTLOADED,
                       REQ1017=REQ1017, LOAD_RET=LOAD_RET, LOAD_FN=0x08b95256, LOAD_PREP=LOAD_PREP, GETLEFT=GETLEFT,
                       GETNEXT=GETNEXT, FINISH=FINISH, EDBMALLOC=EDBMALLOC, CTXP=CTXP, PV=PV))
    MSRC = """
mconv:                      ; FUN_08b9dc36's entry: column 26 (MATCHING) -> category 26, the rest as before
    extu.w  r4, r2
    mov     r2, r0
    cmp/eq  #26, r0
    bt      mcv_26
    mov     #50, r5
    add     #-1, r2
    cmp/hi  r5, r2
    bt/s    mcv_out
    mov     #0, r6
    mov.l   m_convin, r0
    jmp     @r0
    nop
mcv_26:
    rts
    mov     #26, r0
mcv_out:
    rts
    mov     #0, r0

kw:                         ; category 24's case block -> here (r10 = category - 1)
    mov     r10, r0
    cmp/eq  #23, r0
    bf      kw_26
    mov.l   m_k24, r1
    jmp     @r1
    nop
kw_26:
    cmp/eq  #25, r0
    bt      m_fetch
    rts
    mov     #-1, r0

m_fetch:                    ; FUN_092ca09c: r4 = ctx -> the number of rows the cursor row opens (or -1)
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    sts.l   pr, @-r15
    sts.l   macl, @-r15
    add     #-8, r15            ; the device record
    mov.l   m_mask, r12
    mov     r4, r8              ; ctx
    mov.l   @(4,r8), r9         ; source
    mov     r9, r0
    shll2   r0
    mov.l   m_odepth, r1
    add     r8, r1
    mov.l   @(r0,r1), r10       ; depth
    mov.l   m_olist, r1
    add     r8, r1
    mov.l   @(r0,r1), r11       ; list
    mov     r10, r0
    cmp/eq  #1, r0
    bt      mf_d1
    cmp/eq  #2, r0
    bt      mf_d2
    cmp/eq  #3, r0
    bt      mf_d3
    bra     mf_out
    mov     #-1, r0
mf_d1:                      ; cursor on [MATCHING]: the PLAYER rows
    bsr     m_count
    mov     r8, r4
    bra     mf_out
    nop
mf_d2:                      ; cursor on PLAYER n: the tracks matched to n's loaded track
    mov     r8, r4
    mov     r9, r5
    bsr     m_state
    mov     r10, r6
    mov.l   @(20,r0), r4        ; (+0x14 = the PLAYER row's player)
    mov     r15, r5
    mov.l   m_devrec, r1
    sts     fpscr, r0
    and     r12, r0
    jsr     @r1
    lds     r0, fpscr
    mov.w   m_o6a22, r0
    mov     #4, r1
    mov.w   r1, @(r0,r8)
    mov.b   @r15, r0            ; the record's player (0: this one)
    extu.b  r0, r0
    tst     r0, r0
    bf      mf_pl
    bsr     m_own
    nop
mf_pl:
    mov.l   @r11, r1            ; the list's media: its player ...
    mov.l   @(8,r1), r1
    extu.b  r1, r1
    cmp/eq  r1, r0
    bf      mf_zero
    mov.b   @(1,r15), r0        ; ... and slot
    extu.b  r0, r0
    mov.l   @(4,r11), r1
    extu.b  r1, r1
    cmp/eq  r1, r0
    bf      mf_zero
    mov     r11, r4
    mov.w   m_t1017, r5
    mov     #2, r6
    mov.l   @(4,r15), r7        ; the track
    mov.l   m_req, r1
    sts     fpscr, r0
    and     r12, r0
    jsr     @r1
    lds     r0, fpscr
    bra     mf_abort
    nop
mf_zero:
    bra     mf_out
    mov     #0, r0
mf_d3:                      ; cursor on a matched track: its metadata
    mov.w   m_o6a22, r0
    mov     #-1, r1
    mov.w   r1, @(r0,r8)
    mov     r8, r4
    mov     r9, r5
    bsr     m_state
    mov     r10, r6
    mov.l   @(12,r0), r6        ; (+0xc = the track)
    mov     r11, r4
    mov     #2, r5
    mov.l   m_meta, r1
    sts     fpscr, r0
    and     r12, r0
    jsr     @r1
    lds     r0, fpscr
mf_abort:                   ; (0 if the request was cut short)
    mov     r0, r1
    mov.b   @(12,r8), r0
    tst     r0, r0
    bt/s    mf_out
    mov     r1, r0
    mov     #0, r0
mf_out:
    add     #8, r15
    lds.l   @r15+, macl
    lds.l   @r15+, pr
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

m_count:                    ; FUN_092c3284: r4 = ctx -> the player blocks in state 1
    mov     #0, r0
    mov     r4, r1
    add     #127, r1
    add     #69, r1
    mov     #4, r2
    mov.w   m_kblock, r3
    mov     #1, r6
mc_l:
    mov.l   @r1, r5
    cmp/eq  r6, r5
    bf      mc_n
    add     #1, r0
mc_n:
    dt      r2
    bf/s    mc_l
    add     r3, r1
    rts
    nop

m_state:                    ; r4 = ctx, r5 = source, r6 = depth -> r0 = that depth's state (macl changes)
    mov.w   m_k1920, r1
    mul.l   r5, r1
    sts     macl, r0
    mov.w   m_k218, r1
    mul.l   r6, r1
    sts     macl, r1
    add     r1, r0
    mov.l   m_ostate, r1
    add     r1, r0
    rts
    add     r4, r0

m_own:                      ; r0 = this player's number (r1 changes)
    mov.l   m_ptab, r1
    mov     #-104, r0
    extu.b  r0, r0
    mov.l   @(r0,r1), r0
    cmp/eq  #1, r0
    bt      mo_alt
    mov.l   @r1, r0
    tst     r0, r0
    bf      mo_out
mo_alt:
    mov     #-100, r0
    extu.b  r0, r0
    mov.l   @(r0,r1), r0
mo_out:
    rts
    nop
    .align 2
m_o6a22:
    .word 0x6a22
m_t1017:
    .word 0x1017
m_kblock:
    .word 0x914
m_k1920:
    .word 0x1920
m_k218:
    .word 0x218
    .align 4
m_convin:
    .long CONV_IN
m_k24:
    .long K24_FN
m_mask:
    .long 0xffe7ffff
m_odepth:
    .long CTX_DEPTH
m_olist:
    .long CTX_LIST
m_ostate:
    .long CTX_STATE
m_devrec:
    .long DEVREC
m_req:
    .long REQ1017
m_meta:
    .long META
m_ptab:
    .long PLAYER_TABLE

mrend:                      ; FUN_08b95f80's entry: the MATCHING list (header column 0xaa, depth 2) -> m_rows
    sts.l   macl, @-r15
    mov.l   @(4,r4), r1         ; source
    mov.w   m_k1920b, r0
    mul.l   r1, r0
    sts     macl, r2
    mov.l   m_ohdr, r0
    add     r4, r0
    add     r2, r0
    mov.w   @(16,r0), r0
    extu.w  r0, r0
    mov.w   m_kcol, r2
    cmp/eq  r2, r0
    bf      mr_stock
    shll2   r1
    mov.l   m_odepth_r, r0
    add     r4, r0
    mov.l   @(r0,r1), r0
    cmp/eq  #2, r0
    bt      mr_ours
mr_stock:
    lds.l   @r15+, macl
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    mov.l   m_rback, r0
    jmp     @r0
    nop
mr_ours:
    lds.l   @r15+, macl

m_rows:                     ; FUN_092c2498's MATCHING rows: r4 = ctx, r7 = the cursor row -> the row count
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    sts.l   macl, @-r15
    add     #-8, r15            ; the device record
    mov     r4, r8              ; ctx
    mov     r7, r13             ; cursor row
    mov.l   @(4,r8), r9         ; source
    mov.w   m_k9b8, r0
    mul.l   r9, r0
    sts     macl, r10
    mov.l   m_orows, r0
    add     r0, r10
    add     r8, r10             ; the rows: [count][9 x 0x114]
    mov     #0, r0
    mov.l   r0, @r10
    mov     r10, r1
    add     #4, r1
    mov     #9, r2
mr_clr:                     ; (as the renderer: id 0, icon 99, no text)
    mov     #0, r0
    mov.l   r0, @r1
    mov.w   r0, @(20,r1)
    mov     #99, r0
    mov.w   r0, @(4,r1)
    mov.w   m_krow, r0
    dt      r2
    bf/s    mr_clr
    add     r0, r1
    mov.l   m_ocol2, r0
    mov     #0, r1
    mov.l   r1, @(r0,r8)
    mov     r8, r11             ; the player blocks
    add     #127, r11
    add     #69, r11
    mov     #4, r12
    mov     #0, r14             ; rows made
mr_pl:
    mov.l   @r11, r0
    cmp/eq  #1, r0
    bf      mr_next
    mov.w   m_krow, r0          ; row = rows + 4 + n * 0x114
    mul.l   r14, r0
    sts     macl, r4
    add     #4, r4
    add     r10, r4
    mov.l   @(8,r11), r5        ; the player
    bsr     m_mkrow
    nop
    mov.l   @(8,r11), r4
    mov     r15, r5
    mov.l   m_devrec_r, r1
    mov.l   m_mask_r, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov.w   m_krow, r0
    mul.l   r14, r0
    sts     macl, r1
    add     r10, r1
    mov.l   @(4,r15), r0        ; id = the player's loaded track
    mov.l   r0, @(4,r1)
    add     #1, r14
mr_next:
    mov.w   m_kblockb, r0
    dt      r12
    bf/s    mr_pl
    add     r0, r11
    mov.l   r14, @r10           ; the count, then the cursor row into the depth state (the renderer's tail)
    mov     #8, r0
    cmp/hi  r0, r13
    bf      mr_sel
    mov     #8, r13
mr_sel:
    mov.w   m_krow, r0
    mul.l   r13, r0
    sts     macl, r11
    add     #4, r11
    add     r10, r11            ; the cursor row
    mov     r8, r4
    mov     r9, r5
    bsr     m_state
    mov     #2, r6
    mov     r0, r12             ; depth 2's state
    mov.l   @r11, r1
    mov.l   r1, @(12,r12)
    mov.w   @(6,r11), r0
    mov.w   r0, @(18,r12)
    mov.w   @(4,r11), r0
    mov.w   r0, @(16,r12)
    mov.w   @(12,r11), r0
    extu.w  r0, r0
    mov.l   r0, @(20,r12)
    mov     r12, r4
    mov.w   m_k118, r0
    add     r0, r4
    mov     r11, r5
    add     #20, r5
    mov     #127, r6
    mov.l   m_copy16, r1
    mov.l   m_mask_r, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r14, r0
    add     #8, r15
    lds.l   @r15+, macl
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

m_mkrow:                    ; FUN_092c32b2: r4 = row, r5 = player -> the PLAYER n row (r0..r3, r6 change)
    mov     r4, r1
    mov.w   m_krow, r2
    shlr2   r2
    mov     #0, r0
mk_clr:
    mov.l   r0, @r1
    dt      r2
    bf/s    mk_clr
    add     #4, r1
    mov     r5, r0
    mov.w   r0, @(12,r4)        ; (the player, for the depth state's +0x14)
    add     #79, r0
    mov.w   r0, @(4,r4)         ; the player badge
    mov     r4, r1
    add     #20, r1
    mov.l   m_splayer, r2
mk_cpy:
    mov.w   @r2, r0
    tst     r0, r0
    bt      mk_num
    mov.w   r0, @r1
    add     #2, r2
    bra     mk_cpy
    add     #2, r1
mk_num:
    mov     r5, r0
    add     #48, r0
    mov.w   r0, @r1
    mov     #0, r0
    rts
    mov.w   r0, @(2,r1)

    .align 2
m_kblockb:
    .word 0x914
m_k1920b:
    .word 0x1920
m_k9b8:
    .word 0x9b8
m_krow:
    .word 0x114
m_k118:
    .word 0x118
m_kcol:
    .word 0xaa
    .align 4
m_odepth_r:
    .long CTX_DEPTH
m_ohdr:
    .long CTX_HDR
m_orows:
    .long CTX_ROWS
m_ocol2:
    .long CTX_COL2
m_devrec_r:
    .long DEVREC
m_mask_r:
    .long 0xffe7ffff
m_copy16:
    .long COPY16
m_splayer:
    .long S_PLAYER
m_rback:
    .long RENDER_BACK

kc:                         ; the count switch's category 24 case -> here (r4 ctx, r5 list, r6 title, r7 flag, @r15 src)
    mov.l   r4, @-r15
    mov.l   r5, @-r15
    mov.l   r6, @-r15
    mov.l   r7, @-r15
    sts.l   pr, @-r15
    sts.l   macl, @-r15
    mov.l   @(24,r15), r1       ; the source
    mov.w   m_k1920c, r0
    mul.l   r1, r0
    sts     macl, r0
    mov.l   m_okind, r1
    add     r1, r0
    mov.l   @(r0,r4), r4        ; the list's category, raw
    mov.l   m_conv, r1
    jsr     @r1
    nop
    lds.l   @r15+, macl
    lds.l   @r15+, pr
    mov.l   @r15+, r7
    mov.l   @r15+, r6
    mov.l   @r15+, r5
    mov.l   @r15+, r4
    cmp/eq  #26, r0
    bt      m_lcount
    cmp/eq  #24, r0             ; 24, or 12 shown as 24: category 24's own function
    bt      kc_24
    cmp/eq  #12, r0
    bt      kc_24
    rts
    mov     #-1, r0
kc_24:
    mov.l   m_ck24, r1
    jmp     @r1
    nop

m_lcount:                   ; FUN_092c5b18: r4 ctx, r5 list, r6 title, r7 flag, @r15 src -> the entered list's count
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    mov.l   r11, @-r15
    mov.l   r12, @-r15
    mov.l   r13, @-r15
    mov.l   r14, @-r15
    sts.l   pr, @-r15
    sts.l   macl, @-r15
    mov.l   @(36,r15), r12      ; source
    add     #-48, r15           ; [0] the record lo, [4] its id ... the song info at +8 (0x28)
    mov     r4, r8
    mov     r5, r9
    mov     r6, r10
    mov     r7, r11
    mov     r12, r0
    shll2   r0
    mov.l   m_odepthb, r1
    add     r8, r1
    mov.l   @(r0,r1), r13       ; depth
    mov     r13, r4
    add     #-1, r4
    mov.l   m_didx, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r0, r6              ; the row entered: depth - 1's state
    mov     r8, r4
    bsr     m_state
    mov     r12, r5
    mov     r0, r14
    mov.l   @(12,r14), r0
    cmp/eq  #-1, r0
    bt      lc_t
    mov.w   @(16,r14), r0       ; the header icon: its +0x10
    extu.b  r0, r1
    mov.w   m_o6a1c, r0
    mov.w   r1, @(r0,r8)
lc_t:
    mov     #0, r0
    mov.w   r0, @r10
    mov     r13, r0
    cmp/eq  #2, r0
    bf      lc_3
    mov     r10, r4             ; the MATCHING list: the title of the row entered, the PLAYER rows
    mov.w   m_k118b, r5
    add     r14, r5
    bsr     m_copy
    nop
    bsr     m_count
    mov     r8, r4
    bra     lc_out
    nop
lc_3:
    cmp/eq  #3, r0
    bt      lc_d3
    bra     lc_out
    mov     #-1, r0
lc_d3:                      ; PLAYER n entered: n's loaded track
    mov.l   @(20,r14), r4
    mov     r15, r5
    mov.l   m_devrecb, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov.l   @(4,r15), r0
    tst     r0, r0
    bf      lc_title
    mov     r10, r4
    mov.l   m_snot, r5
    bsr     m_copy
    nop
    bra     lc_keep
    nop
lc_title:                   ; its title: GetOneData_SongInfo(ctx, handle on its media, 4, info, record, id)
    mov     r8, r4
    mov.b   @r15, r0
    extu.b  r0, r5
    mov.b   @(1,r15), r0
    extu.b  r0, r6
    mov.l   m_openh, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bt      lc_keep
    mov     r0, r13             ; (the handle; depth is 3 from here)
    mov     r15, r4
    add     #8, r4
    mov     #0, r5
    mov     #40, r6
    mov.l   m_memset, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov.l   @(4,r15), r1
    mov.l   r1, @-r15           ; the id
    mov.l   @(4,r15), r1
    mov.l   r1, @-r15           ; the record lo
    mov     r8, r4
    mov     r13, r5
    mov     #4, r6
    mov     r15, r7
    add     #16, r7
    mov.l   m_songinfo, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    add     #8, r15
    tst     r0, r0
    bf      lc_free
    mov     r10, r4
    mov.l   @(12,r15), r5       ; (info + 4: the text)
    bsr     m_copy
    nop
lc_free:
    mov     r15, r4
    add     #8, r4
    mov.l   m_freerec, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r13, r4
    mov.l   m_closeh, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
lc_keep:
    mov     r8, r4              ; depth 2's state +0xc = the track; the list-type word 4
    mov     r12, r5
    bsr     m_state
    mov     #2, r6
    mov.l   @(4,r15), r1
    mov.l   r1, @(12,r0)
    mov.w   m_o6a1e, r0
    mov     #4, r1
    mov.w   r1, @(r0,r8)
    mov     r11, r0
    cmp/eq  #1, r0
    bf      lc_src
    mov.l   @(16,r9), r1        ; (flag 1: as the MK2)
    mov.w   m_o6a10, r0
    mov.l   r1, @(r0,r8)
    mov     #1, r2
    cmp/hi  r2, r1
    bt      lc_869c
    mov.w   m_o6a20, r0
    mov.w   r2, @(r0,r8)
lc_869c:
    mov.l   m_o869c, r0         ; (0x869c: past mov.w's signed range)
    mov.l   r2, @(r0,r8)
lc_src:                     ; its source must be the media being browsed: then the 0x1017 request
    mov.l   @r9, r1
    mov.l   @(8,r1), r1
    extu.b  r1, r1
    mov.b   @r15, r0
    extu.b  r0, r0
    cmp/eq  r1, r0
    bf      lc_none
    mov.l   @(4,r9), r1
    extu.b  r1, r1
    mov.b   @(1,r15), r0
    extu.b  r0, r0
    cmp/eq  r1, r0
    bf      lc_none
    mov     r9, r4
    mov.w   m_t1017b, r5
    exts.b  r11, r6
    mov.l   @(4,r15), r7
    mov.l   m_reqb, r1
    mov.l   m_maskb, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    mov     r0, r1
    mov.b   @(12,r8), r0
    tst     r0, r0
    bt/s    lc_out
    mov     r1, r0
    bra     lc_out
    mov     #0, r0
lc_none:
    mov     #-1, r0
lc_out:
    add     #48, r15
    lds.l   @r15+, macl
    lds.l   @r15+, pr
    mov.l   @r15+, r14
    mov.l   @r15+, r13
    mov.l   @r15+, r12
    mov.l   @r15+, r11
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8

m_copy:                     ; r4 = UTF-16 destination, r5 = source: at most 0x7f characters + 0 (r0..r2 change)
    mov     #127, r2
mcp_l:
    mov.w   @r5+, r0
    tst     r0, r0
    bt      mcp_end
    mov.w   r0, @r4
    dt      r2
    bf/s    mcp_l
    add     #2, r4
    mov     #0, r0
mcp_end:
    rts
    mov.w   r0, @r4

    .align 2
m_k1920c:
    .word 0x1920
m_o6a1c:
    .word 0x6a1c
m_o6a1e:
    .word 0x6a1e
m_o6a10:
    .word 0x6a10
m_o6a20:
    .word 0x6a20
m_t1017b:
    .word 0x1017
m_k118b:
    .word 0x118
    .align 4
m_okind:
    .long CTX_KIND
m_o869c:
    .long 0x869c
m_conv:
    .long CONV
m_ck24:
    .long CK24_FN
m_odepthb:
    .long CTX_DEPTH
m_didx:
    .long DEPTH_IDX
m_maskb:
    .long 0xffe7ffff
m_devrecb:
    .long DEVREC
m_snot:
    .long S_NOTLOADED
m_openh:
    .long OPEN_H
m_memset:
    .long MEMSET
m_songinfo:
    .long SONGINFO
m_freerec:
    .long FREE_REC
m_closeh:
    .long CLOSE_H
m_reqb:
    .long REQ1017

mload:                      ; FUN_08b95256 for the load handler: its generic branch with category 26 -> the MK2's case
    mov.l   ml_ret, r0
    sts     pr, r1
    cmp/eq  r0, r1
    bf      ml_stock
    mov.l   @(20,r8), r0
    cmp/eq  #26, r0
    bt      ml_26
ml_stock:
    mov.l   ml_fn, r0
    jmp     @r0
    nop
ml_26:
    sts.l   pr, @-r15
    sts.l   macl, @-r15
    mov.l   @(24,r8), r1        ; the cursor row's id: rows + 4 + src * 0x9b8 + (cursor - first) * 0x114
    mov.w   ml_k9b8, r0
    mul.l   r1, r0
    sts     macl, r2
    mov.l   @(40,r8), r1
    mov.l   @(4,r1), r1
    mov.l   @(16,r15), r3
    sub     r1, r3
    mov.w   ml_k114, r0
    mul.l   r3, r0
    sts     macl, r3
    add     r3, r2
    mov.l   ml_orows4, r0
    add     r0, r2
    mov.l   @r8, r0
    add     r0, r2
    mov.l   @r2, r6
    mov     #0, r0
    mov.l   r0, @(16,r15)       ; (the cursor local, as the MK2)
    mov.l   @(32,r8), r1
    mov     #26, r0
    mov.l   r0, @(4,r1)         ; the load: category 0x1a
    mov.l   @(28,r8), r4
    mov     #3, r5
    mov.l   ml_prep, r1
    mov.l   ml_mask, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    lds.l   @r15+, macl
    lds.l   @r15+, pr
    rts
    nop

pgl:                        ; GetLeftBuf in the preview: category 26 at depth 1 -> our read of the player blocks
    mov.l   pv_var, r2
    mov     #0, r0
    mov.l   r0, @r2             ; (no read of ours unless this one)
    mov.w   pv_kcat, r0
    mov.l   @(r0,r15), r0
    cmp/eq  #26, r0
    bf      pg_stock
    mov.l   pv_ctxp, r1
    mov.l   @r1, r1             ; ctx
    mov.l   @(4,r1), r0
    shll2   r0
    mov.l   pv_odepth, r2
    add     r1, r2
    mov.l   @(r0,r2), r0
    cmp/eq  #1, r0
    bf      pg_stock
    mov.l   pv_var, r2
    add     #127, r1
    add     #69, r1
    mov.l   r1, @r2             ; the first block
    mov     #4, r0
    mov.l   r0, @(4,r2)         ; blocks left
    rts
    mov     #1, r0
pg_stock:
    mov.l   pv_getleft, r0
    jmp     @r0
    nop

pgn:                        ; GetNextRecord in the preview: during our read, the next player in state 1 -> a record
    mov.l   pv_var, r2
    mov.l   @r2, r0
    tst     r0, r0
    bt      pn_stock
    mov.l   r8, @-r15
    mov.l   r9, @-r15
    mov.l   r10, @-r15
    sts.l   pr, @-r15
    mov     r2, r8
    mov     r5, r9              ; the record
pn_l:
    mov.l   @(4,r8), r0
    tst     r0, r0
    bt      pn_end
    add     #-1, r0
    mov.l   r0, @(4,r8)
    mov.l   @r8, r1
    mov.w   pv_kblock, r0
    add     r1, r0
    mov.l   r0, @r8
    mov.l   @r1, r0
    cmp/eq  #1, r0
    bf      pn_l
    mov.l   @(8,r1), r10        ; the player
    mov     #18, r4
    mov.l   pv_malloc, r1
    mov.l   pv_mask, r2
    sts     fpscr, r0
    and     r2, r0
    jsr     @r1
    lds     r0, fpscr
    tst     r0, r0
    bt      pn_end
    mov.l   r0, @(4,r9)         ; its text: "PLAYER n"
    mov.l   pv_splayer, r2
pn_cpy:
    mov.w   @r2+, r1
    tst     r1, r1
    bt      pn_num
    mov.w   r1, @r0
    bra     pn_cpy
    add     #2, r0
pn_num:
    mov     r10, r1
    add     #48, r1
    mov.w   r1, @r0
    add     #2, r0
    mov     #0, r1
    mov.w   r1, @r0
    mov     r10, r0
    add     #79, r0
    mov.l   r0, @(8,r9)         ; its icon: the player badge
    mov     #1, r0
    bra     pn_out
    nop
pn_end:
    mov     #0, r0
    mov.l   r0, @(4,r8)         ; (our read is over)
pn_out:
    lds.l   @r15+, pr
    mov.l   @r15+, r10
    mov.l   @r15+, r9
    rts
    mov.l   @r15+, r8
pn_stock:
    mov.l   pv_getnext, r0
    jmp     @r0
    nop

pfin:                       ; FUN_08b74652 in the preview: after our read, nothing to drain
    mov.l   pv_var, r2
    mov.l   @r2, r0
    tst     r0, r0
    bt      pf_stock
    mov     #0, r0
    mov.l   r0, @r2
    rts
    mov.l   r0, @(4,r2)
pf_stock:
    mov.l   pv_finish, r0
    jmp     @r0
    nop
    .align 2
ml_k9b8:
    .word 0x9b8
ml_k114:
    .word 0x114
pv_kcat:
    .word 0x3f4
pv_kblock:
    .word 0x914
    .align 4
ml_ret:
    .long LOAD_RET
ml_fn:
    .long LOAD_FN
ml_orows4:
    .long CTX_ROWS + 4
ml_prep:
    .long LOAD_PREP
ml_mask:
    .long 0xffe7ffff
pv_ctxp:
    .long CTXP
pv_odepth:
    .long CTX_DEPTH
pv_var:
    .long PV
pv_getleft:
    .long GETLEFT
pv_malloc:
    .long EDBMALLOC
pv_mask:
    .long 0xffe7ffff
pv_splayer:
    .long S_PLAYER
pv_getnext:
    .long GETNEXT
pv_finish:
    .long FINISH
"""
    a.src(MSRC)
    code = a.assemble()
    assert len(code) <= 0x800, len(code)
    # (mov.w sign-extends: every 16-bit constant here is an offset or a count, so must stay below 0x8000)
    assert all(int(v, 0) < 0x8000 for v in re.findall(r'\.word\s+(0x[0-9a-f]+|\d+)', MSRC)), "a .word past 0x7fff"

    img[CODE - B:CODE - B + len(code)] = code
    L = a.labels
    for lo, lo2 in MASK_PAIRS:
        put32(lo, 0x04ffffff)
        put32(lo2, 0x04fdffff)
    put16(SW_OUT, bra(SW_OUT, SW_K24))
    put32(SW_K24_LIT, L['kw'])
    img[RENDER - B:RENDER - B + 12] = bytes.fromhex('01d02b40090009000000 0000'.replace(' ', ''))
    put32(RENDER + 8, L['mrend'])
    img[CONV - B:CONV - B + 6] = bytes.fromhex('01d02b400900')       # (mov.l reads CONV + 6, 4-aligned)
    put32(CONV + 6, L['mconv'])
    put16(CSW_OUT, bra(CSW_OUT, CSW_K24))
    put32(CSW_K24_LIT, L['kc'])
    put32(LOAD_LIT, L['mload'])
    put32(PV_GLB_LIT, L['pgl'])
    put32(PV_GNR_LIT, L['pgn'])
    put32(PV_FIN_LIT, L['pfin'])

    # 9. [MATCHING] > PLAYER n without matches: the stock MK2 leaves the preview blank, the stock
    #    700 draws its "EMPTY". The MK2's preview builder (FUN_092c64fc, 0x092c757a) tests ctx+0x6d02 == 4 - set only by the
    #    MATCHING fetch at depth 2 (cursor on PLAYER n) - and then ORs 8 into the message's flags (+0x82, FUN_092bd936),
    #    which keeps its GUI from drawing EMPTY. The 700's preview message (FUN_08b91d7e) has no such flag; its EMPTY is
    #    the list panel's node 1 (image 916 "EMPTY", at 509,126), shown by FUN_08dbdb30 (0x08dbe29c) while the display
    #    byte 0x0ba39a60 bit 1 is set = UI state +0x14 (FUN_08db15e0, 0x08db1704), which the UI task's preview-reply
    #    handler sets (0x08dcf316, through the literal 0x08dcf408, its only load) from FUN_08dacd9a: browse mode 2, list
    #    0 with rows, the preview (list 1) empty, the cursor row's type not 0x91. pv_empty wraps it: 0 when the browse
    #    context's twin word ctx+0x6a22 == 4 - reset to 99 by every fetch (FUN_08b9ba74, 0x08b9ba8e / 0x08b9baa2) and set
    #    to 4 only by m_fetch's depth 2 (mf_d2) - so exactly the MK2's case; every other EMPTY stays.
    PV_EMPTY_LIT, PV_EMPTY_FN = 0x08dcf408, 0x08dacd9a
    assert u32(PV_EMPTY_LIT) == PV_EMPTY_FN and loads(PV_EMPTY_LIT) == [0x08dcf316], "the preview reply's EMPTY test"
    assert img[PV_EMPTY_FN - B:PV_EMPTY_FN - B + 0x52].hex() == (
        'e62f224f6dd10b4100ee6a04028867d119241c8f6a4469d70b4700e46a0500e6663062d11925128f6a4564d50b4501e46a0208205ed1'
        '1922098f6a4261d10b41090091e60d646c666034008901eee360264f'), "FUN_08dacd9a (the EMPTY condition)"
    assert [u16(0x08b9ba8e)] == [0xe563] and [u16(0x08b9ba9c + 2 * i) for i in range(4)] == \
        [0xe06a, 0x4018, 0x7022, 0x0455], "every fetch resets ctx+0x6a22 to 99"
    PVE = alloc(0x30, 4)
    e = Asm(PVE, dict(PV_EMPTY_FN=PV_EMPTY_FN, CTXP=CTXP))
    e.src("""
pv_empty:                   ; FUN_08dacd9a (UI task): the stock EMPTY condition, but not for MATCHING's PLAYER n
    sts.l   pr, @-r15       ; (FPSCR as the caller set it; only r0..r2 used)
    mov.l   pe_fn, r1
    jsr     @r1
    nop
    tst     r0, r0
    bt      pe_out
    mov.l   pe_ctxp, r1
    mov.l   @r1, r1
    tst     r1, r1
    bt      pe_out
    mov.w   pe_o6a22, r0
    mov.w   @(r0,r1), r0
    cmp/eq  #4, r0
    movt    r0
    xor     #1, r0
pe_out:
    lds.l   @r15+, pr
    rts
    nop
    .align 2
pe_o6a22:
    .word 0x6a22
    .align 4
pe_fn:
    .long PV_EMPTY_FN
pe_ctxp:
    .long CTXP
""")
    ecode = e.assemble()
    assert len(ecode) <= 0x30, len(ecode)
    img[PVE - B:PVE - B + len(ecode)] = ecode
    put32(PV_EMPTY_LIT, e.labels['pv_empty'])
    return dict(M_CODE=CODE, M_S_PLAYER=S_PLAYER, M_S_NOTLOADED=S_NOTLOADED, M_REQ1017=REQ1017, M_PV=PV,
                M_PV_EMPTY=e.labels['pv_empty'], M_PV_EMPTY_LIT=PV_EMPTY_LIT, M_PV_EMPTY_FN=PV_EMPTY_FN,
                **{k: L[k] for k in
                ('mconv', 'kw', 'kc', 'm_lcount', 'm_copy', 'mload', 'pgl', 'pgn', 'pfin', 'm_fetch', 'm_count', 'm_state', 'm_own', 'mrend', 'm_rows', 'm_mkrow')})
