"""XDJ-700 v1.15: HOT CUE COLOR - the XDJ-1000MK2 hot cue colour model on the 700.

MK2 semantics: rekordbox colours are ALWAYS shown, the option only decides the colour of hot cues created on the player.
The MK2's 8-colour palette and an 8-slot colour model are used, and the option is saved in the flash settings record
exactly like the MK2 does (bit 7 of record byte 6): set in the RAM record before the stock packer runs.

Everything is built on the STOCK 700 app; see ../docs/hotcue_color_FINDINGS.md for how each address was found.

What this patch does
--------------------
* UTILITY row "HOT CUE COLOR" (OFF / ON, default OFF like the MK2) at index 2, i.e. above AUTO CUE LEVEL like on the MK2 (same row
  machinery as the WAVEFORM COLOR row of the RGB project: a copy of the record array with display / commit functions cloned from
  SLIP FLASHING). The value is one word in the cave (ST+0); it is persisted the MK2 way -- bit 7 of byte 6 of the flash settings
  record (set in the RAM record before the stock packer runs, read back at boot), so it survives a power cycle.
* The colours come from the loaded track's hot cue list: the 700 parses PCO2/PCP2 and keeps, per hot cue, the PCP2 colour block (index,
  R, G, B) behind ctx+0x138c (entries of 0x38 bytes: u16 number @+0xe, size @+0x30, pointer @+0x34).  Index 0 / RGB 0 = "no colour".
* Every colour on screen is an image of the image directory (0x08100000, 44-byte records).  The accessor FUN_08b29708 rewrites record+0xc
  (pixel pointer) from record+0x20 on every call.  An ENTRY HOOK on the accessor therefore re-points `record+0x20` at a recoloured clone
  (built from per-image patch tables: pixel offset + 0..256 brightness of the stock green) or back at the stock pixels:
    - PERFORM pads  304/305 (A), 321/322 (B), 338/339 (C)          (the green bar)
    - overview letters 469 (A) / 477 (B) / 479 (C)
    - hot cue triangles 466 (top) / 482 (bottom): shared by the three cues, so the hook needs to know which cue is being drawn:
        * overview: wrapper around FUN_08db5c84 (literal 0x08dbae94) - the cue comes from the call site (return address)
        * detail waveform: pre-hook at the entry of FUN_08dc4136 (per column) - the cue comes from the flag bits 0x20/0x40/0x80
          of the entries in the column's window
* Clones live in free RAM (CLONE_BASE), are written through the uncached P2 mirror and the cached lines are invalidated (ocbi).

usage: build_hotcue.py <in app (stock)> <out app>
"""
import sys, os, struct, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc                    # data ROM -> RAM offset
STOCK_SHA = '1875381b56d065a2'

# ----------------------------------------------------------------------------------------------- stock addresses
ACC = 0x08b29708                               # FUN_08b29708(index) -> record  (image accessor)
ACC_RET0 = 0x08b297a4                          # its "invalid index" exit (mov #0,r0 / rts / lds macl)
ACC_CONT = 0x08b29714                          # first instruction behind the displaced prologue
DIRPTR = 0x0e709f28                            # RAM word: image directory base (0x08100000)
DIRBASE = 0x08100000
HELPER = 0x08db5c84                            # FUN_08db5c84(bitmap, x, y, imageIndex): overview marker helper
HELPER_LIT = 0x08dbae94                        # the literal FUN_08dbab58 loads the helper pointer from
HELPER_ACC_PR = 0x08db5c9a                     # return address of the helper's accessor call
DETAIL = 0x08dc4136                            # FUN_08dc4136(column, entry, n): detail waveform marker routine
DETAIL_CONT = 0x08dc4140                       # behind its first five register pushes
DETAIL_ACC_PR = (0x08dc42e2, 0x08dc449a)       # return addresses of its accessor calls for images 482 / 466
WFSTATE = 0x0ba3c050                           # waveform state: +0 entry count, +0x2ee10 -> per-entry flags (8 bytes each)
WF_FLAGS_OFF = 0x2ee10
CTXPTR = 0x09826be4                            # RAM word: track ctx pointer
HC_COUNT_OFF, HC_ARR_OFF = 0x1388, 0x138c      # ctx+: hot cue count / array pointer (entries of 0x38 bytes)
HC_FCC_OFF = 0x136c                            # ctx+: the cue block's list tag ('PCO2' = .EXT list with colours, 'PCOB' = none)
TRACKREC = 0x0b6c41e4                          # the deck's track record (+0 media, +4 track id): key of the remembered colours
DECKKEY = 0x0a8be60c                           # the deck's track key: low byte = the player the track comes from (0 = own media)
# overview call sites (return addresses of the `jsr @r1` into the helper, FUN_08dbab58): cue slot 1..3 = A,B,C
OV_SITES = [(0x08dbacfe, 1), (0x08dbadd4, 1), (0x08dbad48, 2), (0x08dbae1c, 2), (0x08dbad8c, 3), (0x08dbae64, 3)]

# flash settings record (4 halfwords; same format as the XDJ-1000MK2, whose HOT CUE COLOR option is bit 7 of byte 6 = 0x80 of halfword 3)
REC_PACK = 0x08d69b92                          # FUN_08d69b92: packs the Utility variables into the 8-byte record in RAM (double buffered) and,
REC_PACK_CONT = 0x08d69b9c                     #   when the record changed, sends it to the settings task, which appends it to flash (FUN_08c5bff4)
REC_BUF = 0x0b707dd0                           # record buffers: REC_BUF + index * 40, index = word REC_IDX (toggles on every pack)
REC_IDX = 0x0e7341ec
REC_UNPACK = 0x08d6a230                        # record bytes (r4) -> Utility variables, called at boot with the stored record
REC_UNPACK_CONT = 0x08d6a23c                   # the instruction behind the displaced prologue (fall-through)
REC_UNPACK_SKIP = 0x08d6a24a                   # target of the displaced `bt/s` (r5 == 0)
# HOT CUE AUTO LOAD: the deck's load handler copies the track's rekordbox auto-load flag (export.pdb autoload_hotcues, load
# message +0x54) into byte +0x3c of the deck's track descriptor 0x0b6c41e4; the deck registers / lights the hot cues at load
# when it is set (FUN_08d3a0ec copies the descriptor on to 0x0b6c4224). The MK2 overrides its track info's flag with its
# option the same way (OFF -> 0, ON -> 1, rekordbox SETTING -> the track's), at every track-info loader.
LOAD_FLAG, LOAD_FLAG_CONT = 0x08d31daa, 0x08d31db4   # mov #84,r0 / mov.l @(r0,r14),r2 / mov #60,r0 / mov.b r2,@(r0,r1) / mov #88,r0
LOAD_FLAG_STOCK = [0xe054, 0x02ee, 0xe03c, 0x0124, 0xe058]

# recording a hot cue (the MK2 way, see rc_hook / wr_hook): the hot-cue record task sends its DB record (cmd 0x404) through the
# send-thunk literal REC_SEND_LIT; the DB task's .EXT cue update FUN_08b79c5c builds a cue record from it and calls the writer
# FUN_08b75b1a through the literal WR_LIT (the record in r6)
REC_SEND_LIT, SEND_THUNK = 0x08d90ef0, 0x08cfbd54
WR_LIT, WR_FN = 0x08b7a06c, 0x08b75b1a
# the MK2 palette (FUN_0953d582, table at 0x080f9ae4 of the MK2 app): slot A..H -> (R, G, B); entry n is used for pad n
PALETTE = [(255, 0, 23), (0, 196, 255), (51, 255, 0), (77, 0, 255), (0, 255, 48), (255, 94, 0), (0, 0, 255), (255, 232, 0)]
NSLOT = 8                                      # the MK2 has 8 hot cues; the 700 GUI shows A..C (flag bits below), the model has 8
# per-entry flag bits (u16 at entry*8 of the waveform flags) that mark hot cue slot A..H on the detail waveform; the 700 only builds A..C
SLOT_FLAG_BITS = [0x20, 0x40, 0x80, 0, 0, 0, 0, 0]

# Utility menu (see build_toggle.py of the RGB project)
OLD_ARR_ROM, NREC, RECSZ = 0x08e634b4, 16, 0x34
INSERT_AT = 2                                  # above AUTO CUE LEVEL (index 2), like the MK2
SLIP_AT = 3                                    # record whose shared handlers the new row reuses
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
OLD_BASE_RAM, OLD_CNT_RAM = OLD_ARR_ROM + D, 0x0e736750
DISP_SRC, DISP_LEN = 0x08dd0ee4, 0xb0
COMMIT_SRC, COMMIT_LEN = 0x08dd1bf4, 0x28
OLD_GETTER, OLD_SETTER = 0x08cf43f8, 0x08cf43ec

# ----------------------------------------------------------------------------------------------- our layout
AREA = 0x080f6000                              # stock 0xFF padding 0x080f43b4..0x08100000 (beat jump 0x080f4400.., RGB 0x080fc000..)
AREA_END = 0x080fbf00
CLONE_BASE = 0x09560000                        # free RAM (image end 0x091bd788 .. BSS 0x09600000; RGB project uses ..0x09521000)
CLONE_END = 0x09600000
# stacked with mods that use that RAM (the combined build: the RGB project's PWV7 copy grows up from 0x09540000), the
# environment moves the clones: HOTCUE_CLONE_BASE / HOTCUE_CLONE_END (unset = the addresses above)
CLONE_BASE = int(os.environ.get('HOTCUE_CLONE_BASE', hex(CLONE_BASE)), 0)
CLONE_END = int(os.environ.get('HOTCUE_CLONE_END', hex(CLONE_END)), 0)

# image targets: (image index, hot cue slot 0..2, gmax (brightest stock green g6), kind)
TARGETS = [(304, 0), (305, 0), (321, 1), (322, 1), (338, 2), (339, 2),             # pads
           (469, 0), (477, 1), (479, 2)]                                           # letters
TRIS = [466, 482]                                                                  # shared triangles (per cue clones)

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
IS_STOCK = hashlib.sha256(src).hexdigest().startswith(STOCK_SHA)      # False when chained behind the RGB / beat jump stages


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def utf16z(s): return s.encode('utf-16le') + b'\0\0'


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "cave area not free"
assert u32(DIRPTR - D) == DIRBASE                                                  # directory base word (initial value)
# stock bytes the hooks rely on
assert [u16(ACC + 2 * i) for i in range(6)] == [0x4f12, 0x4411, 0x8b4a, 0xe204, 0x4218, 0x72fb], "accessor prologue moved"
assert u16(ACC + 12) == 0x3423 and u16(ACC_RET0) == 0xe000 and u16(ACC_RET0 + 2) == 0x000b
assert [u16(DETAIL + 2 * i) for i in range(5)] == [0x2f86, 0x2f96, 0x2fa6, 0x2fb6, 0x2fc6], "FUN_08dc4136 moved"
assert u16(DETAIL + 10) == 0x2fd6 and DETAIL_CONT == DETAIL + 10
assert u16(0x08dc3ef4) == 0xb11f                                                    # bsr FUN_08dc4136 (the only caller)
assert u32(HELPER_LIT) == HELPER
assert [u16(REC_PACK + 2 * i) for i in range(5)] == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6] and u16(REC_PACK_CONT) == 0x4f22
assert u32(0x08d69dd0) == REC_IDX and u32(0x08d69dd4) == REC_BUF                     # the literals the packer itself uses
assert [u16(REC_UNPACK + 2 * i) for i in range(6)] == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43] and u16(REC_UNPACK_CONT) == 0xd45f
assert [u16(LOAD_FLAG + 2 * i) for i in range(5)] == LOAD_FLAG_STOCK and u16(LOAD_FLAG_CONT) == 0x00ee, "load handler moved"
assert u16(LOAD_FLAG - 2) == 0xd128 and u32(0x08d31e4c) == 0x0b6c41e4                # r1 = the descriptor
# the record array: either the stock one (16 records, data ROM) or one an earlier stage already moved into a cave (e.g. the RGB
# project's WAVEFORM COLOR row) - the 8 literals tell which; this stage then inserts its row into whatever array it finds
assert len({u32(a) for a in LIT_BASE}) == 1 and len({u32(a) for a in LIT_CNT}) == 1, "Utility literals disagree"
if u32(LIT_BASE[0]) == OLD_BASE_RAM:
    assert u32(LIT_CNT[0]) == OLD_CNT_RAM and u32(OLD_CNT_RAM - D) == NREC
    CUR_ARR_FILE, CUR_N = OLD_ARR_ROM - B, NREC
else:
    CUR_ARR_FILE, CUR_N = u32(LIT_BASE[0]) - B, u32(u32(LIT_CNT[0]))
    assert 0 <= CUR_ARR_FILE < len(img) and 16 <= CUR_N <= 40
STOCK_LABELS = [struct.unpack_from('<I', img, OLD_ARR_ROM - B + i * RECSZ)[0] for i in range(NREC)]

cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ---------------------------------------------------------------------------------------------- image data (patch tables)
DIR_FILE = DIRBASE - B


def image_rec(idx):
    o = DIR_FILE + idx * 44
    w, h = struct.unpack_from('<HH', img, o + 4)
    fmt = img[o + 24]
    doff = struct.unpack_from('<I', img, o + 32)[0]
    assert fmt == 2, idx
    return w, h, doff


def is_green(v):
    r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
    return g >= 24 and g > 2 * r + 8 and g > 2 * b + 8


def patch_table(idx):
    """(offset in pixels, brightness 0..256) of every green pixel of the image; the brightest green maps to the full colour"""
    w, h, doff = image_rec(idx)
    base = DIRBASE - B + doff
    px = [struct.unpack_from('<H', img, base + 2 * k)[0] for k in range(w * h)]
    greens = [(k, (v >> 5) & 63) for k, v in enumerate(px) if is_green(v)]
    assert greens, idx
    gmax = max(g for _, g in greens)
    return w, h, doff, [(k, (256 * g + gmax // 2) // gmax) for k, g in greens]


# ---------------------------------------------------------------------------------------------- state / tables
ST = alloc(0x40, 0x20)                      # +0 enable, +4 ctx (overview), +8 ctx (detail), +0x10..0x2c colour words of slots A..H
NT = len(TARGETS) + 2 * 3
TGT = alloc(NT * 32, 0x20)                  # target records, 32 bytes each (see below)
MAP = alloc(1024, 0x20)                     # image index -> 0 none / 1+target (pads, letters) / 0xC0+which (triangles)
for a_, n_ in ((ST, 0x40), (TGT, NT * 32), (MAP, 1024)):
    put_bytes(a_, bytes(n_))                # the stock padding is 0xFF: every table starts zeroed
put32(ST + 0, 0)                            # HOT CUE COLOR: OFF (the MK2 default; the saved settings record overrides it at boot)

clone_cur = CLONE_BASE


def alloc_clone(n):
    global clone_cur
    a = clone_cur
    clone_cur += (n + 31) & ~31
    assert clone_cur <= CLONE_END
    return a


def add_target(k, idx, slot):
    w, h, doff, patches = patch_table(idx)
    pt = alloc(4 * len(patches), 4)
    for i, (off, t) in enumerate(patches):
        struct.pack_into('<HH', img, pt - B + 4 * i, off, t)
    nbytes = w * h * 2
    assert nbytes % 4 == 0
    t = TGT + 32 * k
    struct.pack_into('<HBB', img, t - B, idx, slot, 0)
    put32(t + 4, doff)                       # stock pixel offset (from 0x08100000)
    put32(t + 8, alloc_clone(nbytes))        # clone address (physical / P0)
    put32(t + 0xc, pt)
    put32(t + 0x10, len(patches))
    put32(t + 0x14, nbytes)
    put32(t + 0x18, 0)                       # colour word the clone currently holds (0 = none)


for k, (idx, slot) in enumerate(TARGETS):
    add_target(k, idx, slot)
    img[MAP - B + idx] = 1 + k
TRI_BASE = len(TARGETS)                       # triangle target k = TRI_BASE + 3 * which + (cue - 1)
for which, idx in enumerate(TRIS):
    for slot in range(3):
        add_target(TRI_BASE + 3 * which + slot, idx, slot)
    img[MAP - B + idx] = 0xC0 + which

# ---------------------------------------------------------------------------------------------- Utility strings, getter / setter
LABEL = alloc(len(utf16z("HOT CUE COLOR")), 2); put_bytes(LABEL, utf16z("HOT CUE COLOR"))
S_OFF = alloc(len(utf16z("OFF")), 2); put_bytes(S_OFF, utf16z("OFF"))
S_ON = alloc(len(utf16z("ON")), 2); put_bytes(S_ON, utf16z("ON"))
VALS = alloc(8); put_bytes(VALS, struct.pack('<II', 0xa0000000 | S_OFF & 0x1fffffff, 0xa0000000 | S_ON & 0x1fffffff))
# second row, HOT CUE AUTO LOAD (MK2 row order OFF / rekordbox SETTING / ON, above HOT CUE COLOR). Stored value word ST+0x30:
# 0 = rekordbox SETTING (default: a record written by stock firmware reads 0), 1 = ON, 2 = OFF; persisted in bits 0..1 of record byte 7
# (byte 7 is 0 in the stock default record 0179 403f 0495 0022 and never read by the stock unpacker; byte 6 bit 5 is in use).
# It takes effect at track load (w_autold at LOAD_FLAG): the deck's copy of the track's auto-load flag is overridden as on the
# MK2, so the stock deck itself loads (or leaves unloaded) the hot cues; the 8 hot cues stage reads the same flag.
LABEL2 = alloc(len(utf16z("HOT CUE AUTO LOAD")), 2); put_bytes(LABEL2, utf16z("HOT CUE AUTO LOAD"))
S_RB = alloc(len(utf16z("rekordbox SETTING")), 2); put_bytes(S_RB, utf16z("rekordbox SETTING"))
VALS2 = alloc(12); put_bytes(VALS2, struct.pack('<III', 0xa0000000 | S_OFF & 0x1fffffff, 0xa0000000 | S_RB & 0x1fffffff, 0xa0000000 | S_ON & 0x1fffffff))
AUTOLD = ST + 0x30
put32(AUTOLD, 0)

PAL = alloc(4 * NSLOT)
for i_, (r_, g_, b_) in enumerate(PALETTE):
    put32(PAL + 4 * i_, 0x80000000 | r_ << 16 | g_ << 8 | b_)
# the MK2's colour extension of a recorded hot cue, per slot (its builder FUN_0929af92 appends it behind the record's comment):
# u32 length 0x2c, then colour code 0, R, G, B, zeros -> PCP2 bytes 0x2c.. of the written entry (entry length 0x58, as on the
# MK2's stick; its 0x28 bytes after the colour carry uninitialised message words there, zeros here). Assembled into the code
# block (EXT_tab: the stage keeps its old end, the phase meter's UI cave follows at 0x080f9a00).
EXT_SRC = ''.join(f"    .long 0x2c\n    .byte 0, {r_}, {g_}, {b_}\n    .long 0, 0, 0, 0, 0, 0, 0, 0, 0, 0\n" for r_, g_, b_ in PALETTE)
assert u32(REC_SEND_LIT) == SEND_THUNK and u32(WR_LIT) == WR_FN, "record send / DB writer literals changed"
ALLBITS = 0
for v_ in SLOT_FLAG_BITS:
    ALLBITS |= v_

# ---------------------------------------------------------------------------------------------- get_colours, two forms
# TW_COLOURS_FROM_LIST=1: for the builds with the 8 hot cues stage after this one (Combined full,
# and the flac / dsp / dspcpu variants built from it; the 8 hot cues project's own build). There every track's colours come
# with its cue list - the 8 hot cues stage's col_link puts them in COLCACHE - so get_colours is assembled WITHOUT its reader
# of the deck's ANLZ cue block (gc_ctx..gc_save and its pool words, about 0xc0 B of this stage's 0x800): COLPEND over
# COLCACHE only (no later stage rewrites get_colours; build_hc4.py refuses a stage 1 that still has the reader).
# Unset or 0 (the Tweaks build on its own, Combined no8hc: nothing else fills COLCACHE): the reader is assembled.
_CFL = os.environ.get('TW_COLOURS_FROM_LIST', '0')
assert _CFL in ('0', '1'), f"TW_COLOURS_FROM_LIST={_CFL!r}: 0 or 1"
COLOURS_FROM_LIST = _CFL == '1'
GC_READ = f"""gc_ctx:
    mov.l L_deckkey,r1                 ; the deck's track key (word 0 = 0x000103pp, pp = the player the track comes from, 0 =
    mov.b @r1,r0                       ; this player's own media): a track loaded over LINK has no cue list of its own (the
    tst r0,r0                          ; block may still hold an earlier USB track's list): the remembered colours, which the
    bf gc_cache                        ; 8 hot cues stage sets from the dbserver's cue entries
    mov.l L_ctxp,r1
    mov.l @r1,r1
    tst r1,r1
    bt gc_cache                        ; no track context: the colours remembered for the loaded track
    mov.w L_hfcc,r0
    mov.l @(r0,r1),r2                  ; which list the deck's cue block holds
    mov.l L_pco2,r5
    cmp/eq r5,r2
    bf gc_cache                        ; not the .EXT's PCO2 (a PCOB has no colours): the remembered ones
    mov.w L_hcnt,r0
    mov.l @(r0,r1),r2                  ; hot cue count
    mov.w L_harr,r0
    mov.l @(r0,r1),r3                  ; array
    tst r2,r2
    bt gc_save                         ; an empty PCO2 list: no colours (remembered as such)
    mov #16,r5
    cmp/hi r5,r2
    bt gc_cache
    mov.l L_ram,r5
    cmp/hs r5,r3
    bf gc_cache
    mov.l L_ramhi,r5
    cmp/hs r5,r3                       ; array pointer outside the RAM: ignore (never touch peripheral space)
    bt gc_cache
gc_loop:
    mov.w @(14,r3),r0                  ; hot cue number
    extu.w r0,r0
    add #-1,r0                         ; slot
    mov #{NSLOT},r5
    cmp/hs r5,r0                       ; slot >= 8 : not a hot cue
    bt gc_next
    mov #0,r7                          ; a cue with a colour block: its own colour, or none (stock green)
    mov.l @(48,r3),r5                  ; tail size: no colour block = no colour (stock green)
    mov #4,r6
    cmp/hs r6,r5
    bf gc_next
    mov.l @(52,r3),r5                  ; tail pointer
    mov.l L_ram,r6
    cmp/hs r6,r5
    bf gc_next
    mov.l L_ramhi,r6
    cmp/hs r6,r5
    bt gc_next
    add #1,r5                          ; skip the colour index (RGB decides)
    mov.b @r5+,r8
    extu.b r8,r8                       ; R
    mov.b @r5+,r9
    extu.b r9,r9                       ; G
    mov.b @r5,r10
    extu.b r10,r10                     ; B
    mov r8,r7
    or r9,r7
    or r10,r7
    tst r7,r7                          ; RGB 0,0,0 = no colour stored (an index alone cannot be drawn; black would vanish)
    bt gc_set
    shll16 r8
    shll8 r9
    or r9,r8
    or r10,r8
    mov.l L_valid,r7
    or r8,r7
gc_set:
    shll2 r0
    mov.l r7,@(r0,r15)
gc_next:
    add #56,r3
    dt r2
    bf gc_loop
gc_save:                               ; remember the PCO2 colours for this track
    mov.l L_cache,r1
    mov r15,r3
    mov #{NSLOT},r2
gc_sv:
    mov.l @r3+,r0
    mov.l r0,@r1
    add #4,r1
    dt r2
    bf gc_sv
    mov.l L_trk,r3                     ; key: the deck's track record (+0 media, +4 track id)
    mov.l @r3,r0
    mov.l r0,@r1
    mov.l @(4,r3),r0
    mov.l r0,@(4,r1)
    mov #1,r0
    bra gc_store
    mov.l r0,@(8,r1)                   ; valid
"""
GC_READ_POOL1 = f"""L_hcnt:
    .word {HC_COUNT_OFF}
L_harr:
    .word {HC_ARR_OFF}
L_hfcc:
    .word {HC_FCC_OFF:#x}
.align 4
L_ctxp:
    .long {CTXPTR:#x}
L_deckkey:
    .long {DECKKEY:#x}
L_pco2:
    .long 0x324f4350
"""
GC_READ_POOL2 = """L_ram:
    .long 0x08000000
L_ramhi:
    .long 0x10000000
L_valid:
    .long 0x80000000
"""
if COLOURS_FROM_LIST:
    GC_READ = GC_READ_POOL1 = GC_READ_POOL2 = ''

# ---------------------------------------------------------------------------------------------- code
hits = "".join(f"    .long {pr:#x}\n    .long {slot}\n" for pr, slot in OV_SITES)
asm = f"""
; ------------------------------------------------------------------ Utility row
hc_get:
    mov.l L_st_g,r1
    mov.l @r1,r0
    rts
    nop
hc_set:
    mov r4,r0
    cmp/eq #1,r0
    movt r0
    mov.l L_st_g,r1
    mov.l r0,@r1
    rts
    nop
al_get:                                ; stored 0 rekordbox / 1 ON / 2 OFF -> row index 1 / 2 / 0
    mov.l L_al_g,r1
    mov.l @r1,r0
    add #1,r0
    cmp/eq #3,r0
    bf al_g_ok
    mov #0,r0
al_g_ok:
    rts
    nop
al_set:                                ; row index 0 OFF / 1 rekordbox / 2 ON -> stored 2 / 0 / 1
    mov r4,r0
    add #-1,r0
    cmp/pz r0
    bt al_s_ok
    mov #2,r0
al_s_ok:
    mov.l L_al_g,r1
    rts
    mov.l r0,@r1
.align 4
L_st_g:
    .long {ST:#x}
L_al_g:
    .long {AUTOLD:#x}

; ------------------------------------------------------------------ accessor entry hook
; entered by jmp from the patched start of FUN_08b29708 with r4 = image index, pr = the caller's return address
acc_hook:
    mov #4,r0
    shll8 r0
    cmp/hs r0,r4                       ; index >= 1024 (or negative): not ours
    bf acc_chk
    bra acc_orig
    nop
acc_chk:
    mov.l L_map,r1
    mov r4,r0
    mov.b @(r0,r1),r0
    tst r0,r0
    bf acc_slow
    bra acc_orig
    nop
acc_slow:
    sts.l macl,@-r15
    mov.l r13,@-r15
    mov.l r12,@-r15
    mov.l r11,@-r15
    mov.l r10,@-r15
    mov.l r9,@-r15
    mov.l r8,@-r15
    sts pr,r13                         ; the caller's return address (which draw site is asking)
    extu.b r0,r11                      ; map value (r11 survives get_colours, which clobbers r8-r10)
    mov.l L_st_a,r12
    bsr get_colours
    nop
    mov r11,r8
    mov #-64,r1
    extu.b r1,r1                       ; 0xC0
    cmp/hs r1,r8
    bt acc_tri
    mov r8,r0                          ; pad / letter: target = map - 1, its own cue slot
    add #-1,r0
    shll2 r0
    shll2 r0
    shll r0
    mov.l L_tgt_a,r11
    add r0,r11
    mov.b @(2,r11),r0
    extu.b r0,r9
    bra acc_have
    nop
acc_tri:                               ; triangle: which = map - 0xC0; the cue comes from the draw context
    sub r1,r8
    mov r8,r0
    shll r0
    add r8,r0
    add #{TRI_BASE},r0                 ; target index of this image's cue-A clone
    mov.l L_pr_h,r1
    cmp/eq r1,r13
    bf acc_tri_d
    mov.l @(4,r12),r9                  ; overview wrapper's cue (0 = none)
    bra acc_tri_c
    nop
acc_tri_d:
    mov.l L_pr_d1,r1
    cmp/eq r1,r13
    bt acc_tri_dd
    mov.l L_pr_d2,r1
    cmp/eq r1,r13
    bf acc_tri_n
acc_tri_dd:
    mov.l @(8,r12),r9                  ; detail pre-hook's cue (0 = none)
    bra acc_tri_c
    nop
acc_tri_n:
    mov #0,r9
acc_tri_c:
    mov r0,r11
    tst r9,r9
    bf acc_tri_k
    shll2 r11                          ; no cue: stock pixels (the A clone record carries the stock offset)
    shll2 r11
    shll r11
    mov.l L_tgt_a,r1
    add r1,r11
    mov #-1,r9
    bra acc_have
    nop
acc_tri_k:
    add r9,r11
    add #-1,r11                        ; target = base + cue - 1
    shll2 r11
    shll2 r11
    shll r11
    mov.l L_tgt_a,r1
    add r1,r11
    add #-1,r9                         ; slot = cue - 1
acc_have:                              ; r9 = slot (-1 = none), r11 = target record
    mov #0,r10
    cmp/pz r9
    bf acc_nocol
    mov r9,r0
    shll2 r0
    add #0x10,r0
    mov.l @(r0,r12),r10                ; colour word of the slot (0 = none stored)
acc_nocol:
    tst r10,r10
    bt acc_stock
    mov.l @(0x18,r11),r0
    cmp/eq r10,r0
    bt acc_built
    bsr regen
    nop
    mov.l L_st_a,r12
    mov.l r10,@(0x18,r11)
acc_built:
    mov.l @(8,r11),r0                  ; clone
    mov.l L_dir,r1
    sub r1,r0
    bra acc_put
    nop
acc_stock:
    mov.l @(4,r11),r0                  ; stock pixel offset
acc_put:
    mov.l L_dirp,r1
    mov.l @r1,r1                       ; directory base
    mov #44,r2
    mul.l r4,r2
    sts macl,r2
    add r2,r1
    mov.l r0,@(32,r1)                  ; record+0x20 := offset the accessor will turn into the pixel pointer
    lds r13,pr
    mov.l @r15+,r8
    mov.l @r15+,r9
    mov.l @r15+,r10
    mov.l @r15+,r11
    mov.l @r15+,r12
    mov.l @r15+,r13
    lds.l @r15+,macl
acc_orig:                              ; the displaced prologue of FUN_08b29708, then on into the original code
    sts.l macl,@-r15
    cmp/pz r4
    bt acc_ok
    mov.l L_ret0,r0
    jmp @r0
    nop
acc_ok:
    mov #4,r2
    shll8 r2
    add #-5,r2
    mov.l L_cont,r0
    jmp @r0
    nop
.align 4
L_map:
    .long {MAP:#x}
L_st_a:
    .long {ST:#x}
L_tgt_a:
    .long {TGT:#x}
L_pr_h:
    .long {HELPER_ACC_PR:#x}
L_pr_d1:
    .long {DETAIL_ACC_PR[0]:#x}
L_pr_d2:
    .long {DETAIL_ACC_PR[1]:#x}
L_dir:
    .long {DIRBASE:#x}
L_dirp:
    .long {DIRPTR:#x}
L_ret0:
    .long {ACC_RET0:#x}
L_cont:
    .long {ACC_CONT:#x}

; ------------------------------------------------------------------ colours of the hot cue slots A..H
; The MK2 way: a hot cue shows the colour stored with it, whatever HOT CUE COLOR says (the option only decides whether a cue
; recorded on the player gets one: rc_hook). A slot whose cue carries a colour block (the 700 keeps the PCP2 bytes behind the
; comment: colour code, R, G, B) shows the stored RGB; RGB 0,0,0, no colour block or no cue = 0 (stock green).
; The deck's cue block (ctx + 0x1368) holds whichever cue list was parsed last: the .EXT's PCO2 (colours) or a PCOB (the .DAT's,
; none). The pads would be coloured while loading, then green until another track had been loaded.
; So the colours of the PCO2 list are remembered for the track (COLCACHE: 8 words, key = the deck's track record
; 0x0b6c41e4 +0 / +4, valid) and shown while the block holds anything else; the 8 hot cues stage refreshes them when the deck
; builds its pads (its stub). Exported for the other stages: ST+0x38 = get_colours, ST+0x3c = COLCACHE.
; A cue just recorded with HOT CUE COLOR ON shows its colour at once, as on the MK2 (whose deck has it from the record): the
; deck's list only has it after the DB task has written it to the stick and the list was read again (without this, a new
; cue would be green for a moment, then coloured; the MK2 is coloured in its
; first frame). rc_hook keeps the colour per slot (COLPEND, for the deck's track) and it goes before the list's here.
; in: r12 = ST.  Fills ST+0x10..0x2c with (0x80000000 | R<<16 | G<<8 | B) or 0.  Clobbers r0-r3, r5-r10.
; TW_COLOURS_FROM_LIST=1: no reader of the deck's block (gc_ctx..gc_save, GC_READ below): COLPEND over COLCACHE,
; which the 8 hot cues stage fills from the track's cue list (col_link) for every track.
get_colours:
    add #-32,r15
    mov r15,r3
    mov #{NSLOT},r2
    mov #0,r0
gc_zl:
    mov.l r0,@r3
    add #4,r3
    dt r2
    bf gc_zl
{GC_READ}gc_cache:                              ; the remembered colours if they are this track's, else none
    mov.l L_cache,r1
    mov.l @(40,r1),r0
    tst r0,r0
    bt gc_store
    mov.l L_trk,r3
    mov.l @r3,r0
    mov.l @(32,r1),r2
    cmp/eq r2,r0
    bf gc_store
    mov.l @(4,r3),r0
    mov.l @(36,r1),r2
    cmp/eq r2,r0
    bf gc_store
    mov r15,r3
    mov #{NSLOT},r2
gc_cl:
    mov.l @r1+,r0
    mov.l r0,@r3
    add #4,r3
    dt r2
    bf gc_cl
gc_store:
    mov.l L_cache,r1
    add #44,r1                         ; COLPEND: the colours of cues just recorded (rc_hook), + key
    mov.l L_trk,r3
    mov.l @r3,r0
    mov.l @(32,r1),r2
    cmp/eq r2,r0
    bf gc_nop
    mov.l @(4,r3),r0
    mov.l @(36,r1),r2
    cmp/eq r2,r0
    bt gc_cp
gc_nop:
    mov r15,r1                         ; another track's: none
gc_cp:
    mov r15,r3
    mov #{NSLOT},r2
    mov r12,r5
    add #16,r5
gc_st:
    mov.l @r1+,r0                      ; a colour just recorded goes first
    tst r0,r0
    bf gc_w
    mov.l @r3,r0                       ; else the list's / the remembered one
gc_w:
    mov.l r0,@r5
    add #4,r3
    dt r2
    bf/s gc_st
    add #4,r5
    add #32,r15
    rts
    nop
.align 4
{GC_READ_POOL1}L_cache:
    .long COLCACHE
L_trk:
    .long {TRACKREC:#x}
{GC_READ_POOL2}
; ------------------------------------------------------------------ clone = stock pixels with the green recoloured
; in: r11 = target record, r10 = colour word.  Preserves r4, r10, r11, r13; clobbers r0-r3, r5-r9, r12.
regen:
    mov.l r4,@-r15
    sts.l macl,@-r15
    mov.l @(4,r11),r1
    mov.l L_dir2,r0
    add r0,r1                          ; stock pixels
    mov.l @(8,r11),r2
    mov.l L_p2,r0
    or r0,r2                           ; clone through the uncached mirror
    mov.l @(20,r11),r3
    shlr2 r3
rg_cp:
    mov.l @r1+,r0
    mov.l r0,@r2
    add #4,r2
    dt r3
    bf rg_cp
    mov r10,r5
    shlr16 r5
    extu.b r5,r5                       ; R
    mov r10,r6
    shlr8 r6
    extu.b r6,r6                       ; G
    mov r10,r7
    extu.b r7,r7                       ; B
    mov.l @(12,r11),r1
    mov.l @(16,r11),r3
    mov.l @(8,r11),r2
    mov.l L_p2,r0
    or r0,r2
    tst r3,r3
    bt rg_inv
rg_pl:
    mov.w @r1+,r0
    extu.w r0,r0
    shll r0                            ; byte offset of the pixel
    mov.w @r1+,r9
    extu.w r9,r9                       ; brightness 0..256
    mul.l r7,r9
    sts macl,r8
    shlr8 r8
    shlr2 r8
    shlr r8                            ; B5 = (B*t) >> 11
    mul.l r6,r9
    sts macl,r4
    shlr2 r4
    shlr2 r4
    shlr r4                            ; (G*t) >> 5
    mov.w L_07e0,r12
    and r12,r4
    or r4,r8
    mul.l r5,r9
    sts macl,r4
    mov.w L_f800,r12
    and r12,r4
    or r4,r8
    mov.w L_f81f,r12
    extu.w r12,r12
    cmp/eq r12,r8                      ; never produce the transparent key colour (rekordbox magenta 255,0,255)
    bf rg_key
    add #-1,r8
rg_key:
    mov.w r8,@(r0,r2)
    dt r3
    bf rg_pl
rg_inv:                                ; drop stale cached lines of the clone (the CPU reads clones, too)
    mov.l @(8,r11),r1
    mov.l @(20,r11),r3
    add #31,r3
    shlr2 r3
    shlr2 r3
    shlr r3
rg_oc:
    .word 0x0193                       ; ocbi @r1
    add #32,r1
    dt r3
    bf rg_oc
    .word 0x00ab                       ; synco: the uncached stores must have reached RAM before the 2DG engine reads the clone
    lds.l @r15+,macl
    mov.l @r15+,r4
    rts
    nop
.align 4
L_f800:
    .word 0xf800
L_07e0:
    .word 0x07e0
L_f81f:
    .word 0xf81f
.align 4
L_dir2:
    .long {DIRBASE:#x}
L_p2:
    .long 0xa0000000

; ------------------------------------------------------------------ overview wrapper (replaces the helper pointer literal)
; r4..r7 = helper arguments, pr = the call site; the cue of the site goes to ST+4 while the helper draws
w_helper:
    sts pr,r1
    mova ov_tbl,r0
    mov r0,r2
    mov #{len(OV_SITES)},r3
wh_l:
    mov.l @r2+,r0
    cmp/eq r1,r0
    bt wh_f
    add #4,r2
    dt r3
    bf wh_l
    bra wh_s
    mov #0,r0
wh_f:
    mov.l @r2,r0
wh_s:
    mov.l L_st_h,r2
    mov.l r0,@(4,r2)
    sts.l pr,@-r15
    mov.l L_helper,r1
    jsr @r1
    nop
    mov.l L_st_h,r2
    mov #0,r1
    mov.l r1,@(4,r2)
    lds.l @r15+,pr
    rts
    nop
.align 4
ov_tbl:
{hits}L_st_h:
    .long {ST:#x}
L_helper:
    .long {HELPER:#x}

; ------------------------------------------------------------------ detail waveform pre-hook (entry of FUN_08dc4136)
; r4 = column, r5 = entry index, r6 = entries per column.  Runs the displaced pushes, stores the hot cue slot (1..8) of the first
; entry in the column's window that carries a slot flag bit (u16 at entry*8, bits per slot in the SLOT_FLAG_BITS table) in ST+8.
w_detail:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l L_st_d,r12
    mov #0,r0
    mov.l r0,@(8,r12)
    mov r6,r8
    shlr r8
    mov r5,r9
    sub r8,r9                          ; first entry of the window
    mov.l L_wf,r10
    mov.l @r10,r11                     ; entry count
    mov.l L_wfo,r0
    mov.l @(r0,r10),r10                ; flags array
    tst r10,r10
    bt wd_go
    mov r6,r8
wd_l:
    cmp/pz r9
    bf wd_n
    cmp/gt r11,r9
    bt wd_n
    mov r9,r1
    shll2 r1
    shll r1
    add r10,r1                         ; flags of the entry
    mov.w @r1,r0
    extu.w r0,r3
    mov.w L_allb,r2
    extu.w r2,r2
    tst r2,r3
    bt wd_n                            ; no slot bit at all
    mova fbits,r0
    mov r0,r1
    mov #1,r2
wd_f:
    mov.w @r1+,r0
    extu.w r0,r0
    tst r0,r0
    bt wd_f2                           ; this slot has no flag bit (not built by the 700)
    tst r0,r3
    bf wd_s
wd_f2:
    add #1,r2
    mov r2,r0
    cmp/eq #{NSLOT + 1},r0
    bf wd_f
wd_n:
    add #1,r9
    dt r8
    bf wd_l
    bra wd_go
    nop
wd_s:
    mov.l r2,@(8,r12)
wd_go:
    mov.l L_dcont,r0
    jmp @r0
    nop
.align 4
fbits:
    .word {SLOT_FLAG_BITS[0]}, {SLOT_FLAG_BITS[1]}, {SLOT_FLAG_BITS[2]}, {SLOT_FLAG_BITS[3]}
    .word {SLOT_FLAG_BITS[4]}, {SLOT_FLAG_BITS[5]}, {SLOT_FLAG_BITS[6]}, {SLOT_FLAG_BITS[7]}
L_allb:
    .word {ALLBITS}
.align 4
L_st_d:
    .long {ST:#x}
L_wf:
    .long {WFSTATE:#x}
L_wfo:
    .long {WF_FLAGS_OFF:#x}
L_dcont:
    .long {DETAIL_CONT:#x}

; ------------------------------------------------------------------ settings record packer (entry of FUN_08d69b92)
; Runs the displaced pushes, then sets bit 7 of byte 6 of the CURRENT record buffer (REC_BUF + *REC_IDX * 40) from the option.  The stock
; packer keeps that bit, compares the record with the previous one and sends it to the settings task when it differs - so a change of
; HOT CUE COLOR is saved by the stock path (FUN_08c5bff4 appends the record to the flash sector), and the bit is part of every later record.
w_pack:
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l L_idx_p,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                            ; index * 40
    mov.l L_buf_p,r1
    add r1,r2
    mov.b @(6,r2),r0
    and #127,r0
    mov.l L_st_p,r1
    mov.l @r1,r1
    shll8 r1
    shlr r1                            ; enable << 7
    or r1,r0
    mov.b r0,@(6,r2)
    mov.b @(7,r2),r0
    and #252,r0                        ; byte 7 bits 0..1 = HOT CUE AUTO LOAD (0 rekordbox / 1 ON / 2 OFF)
    mov.l L_al_p,r1
    mov.l @r1,r1
    or r1,r0
    mov.b r0,@(7,r2)
    mov.l L_pcont,r0
    jmp @r0
    nop
.align 4
L_idx_p:
    .long {REC_IDX:#x}
L_buf_p:
    .long {REC_BUF:#x}
L_st_p:
    .long {ST:#x}
L_al_p:
    .long {AUTOLD:#x}
L_pcont:
    .long {REC_PACK_CONT:#x}

; ------------------------------------------------------------------ settings record reader (entry of the unpack function)
; r4 = the 8 record bytes, r5 = flag.  Reads HOT CUE COLOR from byte 6 bit 7 (the stock code ignores that bit), then runs the
; displaced prologue (push r13, r14, pr; tst r5,r5; bt/s +; mov r4,r13).
w_unpack:
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.b @(6,r4),r0
    tst #128,r0
    movt r0
    xor #1,r0
    mov.l L_st_u,r1
    mov.l r0,@r1
    mov.b @(7,r4),r0
    and #3,r0                          ; byte 7 bits 0..1: 0 rekordbox / 1 ON / 2 OFF (3 never written: treat as rekordbox)
    cmp/eq #3,r0
    bf wu_al_ok
    mov #0,r0
wu_al_ok:
    mov.l L_al_u,r1
    mov.l r0,@r1
    tst r5,r5
    mov r4,r13
    bt wu_skip
    mov.l L_ucont,r0
    jmp @r0
    nop
wu_skip:
    mov.l L_uskip,r0
    jmp @r0
    nop
.align 4
L_st_u:
    .long {ST:#x}
L_al_u:
    .long {AUTOLD:#x}
L_ucont:
    .long {REC_UNPACK_CONT:#x}
L_uskip:
    .long {REC_UNPACK_SKIP:#x}

; ------------------------------------------------------------------ HOT CUE AUTO LOAD (deck load handler, at LOAD_FLAG)
; r1 = the deck's track descriptor, r14 = the load message. Stores the track's auto-load flag (+0x54) into descriptor +0x3c
; as the stock code does, overridden by the Utility option as on the MK2: ON -> 1, OFF -> 0, rekordbox SETTING -> the track's,
; and for a track that is not a rekordbox one (descriptor byte +2, the track type the handler stored just before: 1 rekordbox,
; 2 plain file) 1: such a track has no flag of its own and the MK2 auto-loads its hot cues (A.HOT CUE shown).
; Leaves r0 = 88 for the stock code behind (mov.l @(r0,r14),r0); r2 is free there.
w_autold:
    mov #84,r0
    mov.l @(r0,r14),r2
    mov.l L_al_l,r0
    mov.l @r0,r0
    cmp/eq #1,r0
    bf wa_n1
    mov #1,r2
wa_n1:
    cmp/eq #2,r0
    bf wa_n2
    mov #0,r2
wa_n2:
    tst r0,r0
    bf wa_set
    mov.b @(2,r1),r0
    cmp/eq #1,r0
    bt wa_set
    mov #1,r2
wa_set:
    mov #60,r0
    mov.b r2,@(r0,r1)
    mov.l L_lcont,r2
    jmp @r2
    mov #88,r0
.align 4
L_al_l:
    .long {AUTOLD:#x}
L_lcont:
    .long {LOAD_FLAG_CONT:#x}

; ------------------------------------------------------------------ recording a hot cue: what the MK2 stores with it
; rc_hook replaces the hot-cue record task's send-thunk literal REC_SEND_LIT (r4 mailbox, r5 message; the 8 hot cues stage may
; sit in front of it). For a DB record (cmd 0x404) of hot cue 1..8 (cue entry at +0x70: u16 +2 hot cue, byte +0x24, +0x30 / +0x34
; comment size / pointer):
;   * entry byte +0x24 = 3: the DB task's builder FUN_08b79c5c copies it to PCP2 byte 0x1d, where the MK2's builder FUN_0929af92
;     writes the constant 3 for every cue it records;
;   * HOT CUE COLOR ON and no comment: the comment fields point at EXT[hot - 1] (0x30 bytes, the MK2's colour extension with the
;     pad's palette colour); the builder sizes the record for it and copies it behind the comment, wr_hook makes it the extension.
;     OFF: none (the MK2 stores no colour then);
;   * a hot LOOP (entry +0 bit 0: a REC while a loop plays; the bit the DB task's builder turns into PCP2 type 2 at
;     0x08b79d88, and the one the 8 hot cues stage's rec_send takes for its loop mask): no colour, whatever HOT CUE COLOR says
;     (the look for loop pads is copied from the MK2). The MK2's REC FUN_09485260 gives
;     a recorded loop the loop default {0x24, 255,140,0} (getter 0x0953d698, table 0x080f9a9c entry 4) instead of the
;     palette / green; its record builder FUN_0929af92 treats exactly that colour of a loop (and 0,255,0 of a plain cue) as
;     "no colour" and writes none. So the stick gets no colour block and the pads / markers draw their colourless-loop
;     orange - which the MK2 also draws for it after a reload (FUN_09482fae, stored RGB 0 -> the loop default). On the MK2
;     a loop recorded under COLOR OFF and ON is orange;
;   * COLPEND[hot - 1] = that colour (PAL[hot - 1]) or 0, for the deck's track (key 0x0b6c41e4 +0 / +4; another track's are
;     cleared first): get_colours shows it until the list read back from the stick has it.
; (The stage's 0x800-byte code block is full in the reader form; the +0x24 store below and wr_hook's length
; test each lack an instruction that did nothing - same stores, same results - to make room for the loop test.)
rc_hook:
    mov.l @(8,r5),r0
    mov.w K_rc404,r1
    cmp/eq r1,r0
    bf rc_go
    mov r5,r3
    add #0x70,r3                       ; r3 = cue entry
    mov.w @(2,r3),r0                   ; hot cue (sign-extended: 0x8000..0xffff stay >= 8 unsigned after the -1, like 0 and 9..)
    add #-1,r0                         ; slot
    mov #{NSLOT},r1
    cmp/hs r1,r0
    bt rc_go                           ; not hot cue 1..8
    mov r0,r2
    mov #0x24,r0
    mov #3,r1
    mov.b r1,@(r0,r3)                  ; entry byte +0x24 = 3
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l K_rcpend,r1                  ; COLPEND: 8 colours + key (the deck's track)
    mov.l K_rctrk,r6
    mov.l @r6,r0
    mov.l @(32,r1),r7
    cmp/eq r7,r0
    bf rc_pnew
    mov.l @(4,r6),r0
    mov.l @(36,r1),r7
    cmp/eq r7,r0
    bt rc_pok
rc_pnew:                               ; another track: forget its colours, then the key
    mov #0,r0
    mov #{NSLOT},r7
rc_pz:
    mov.l r0,@r1
    dt r7
    bf/s rc_pz
    add #4,r1                          ; ends at the key
    mov.l @r6,r0
    mov.l r0,@r1
    mov.l @(4,r6),r0
    mov.l r0,@(4,r1)
    add #-32,r1
rc_pok:
    mov #0,r7                          ; the colour to show at once: none
    mov.l @r3,r0
    tst #1,r0
    bf rc_pset                         ; a hot loop: no colour (the MK2's loop default, whatever HOT CUE COLOR says)
    mov.l K_rcst,r6
    mov.l @r6,r0
    tst r0,r0
    bt rc_pset                         ; HOT CUE COLOR OFF: no colour
    mov.l @(0x30,r3),r0
    tst r0,r0
    bf rc_pset                         ; a comment is there: leave the record alone (the player never writes one)
    mov #0x30,r0
    mov.l r0,@(0x30,r3)
    mov r2,r0
    shll2 r0
    shll2 r0
    mov.l K_rcext,r6
    add r0,r6
    add r0,r6
    add r0,r6                          ; EXT + slot * 0x30
    mov.l r6,@(0x34,r3)
    mov.l K_rcpal,r6
    mov r2,r0
    shll2 r0
    mov.l @(r0,r6),r7                  ; PAL[slot] = 0x80000000 | the pad's RGB
rc_pset:
    mov r2,r0
    shll2 r0
    mov.l r7,@(r0,r1)
    mov.l @r15+,r7
    mov.l @r15+,r6
rc_go:
    mov.l K_rcnext,r1
    jmp @r1
    nop

; wr_hook replaces the writer literal WR_LIT in FUN_08b79c5c (FUN_08b75b1a with r6 = the cue record: +4 u16 hot cue, +0x48 u16
; comment length, +0x4a comment). A record whose comment is its hot cue's EXT block (length 0x30, same first 8 bytes) gets comment
; length 0: the writer then emits the 0x30 bytes as the PCP2 extension (length word, colour code, R, G, B, zeros), as the MK2's
; record has it. Record size (+0) and tail size (+0x34) already count them. r4..r7 and the stack argument stay as they came.
wr_hook:
    tst r6,r6
    bt wr_go
    mov.w @(4,r6),r0
    extu.w r0,r0
    add #-1,r0
    mov #{NSLOT},r1
    cmp/hs r1,r0
    bt wr_go
    shll2 r0
    shll2 r0
    mov.l K_wrext,r2
    add r0,r2
    add r0,r2
    add r0,r2                          ; EXT[hot - 1]
    mov r6,r3
    add #0x48,r3
    mov.w @r3+,r0                      ; comment length; r3 = record + 0x4a (2-aligned: halfword reads only)
    cmp/eq #0x30,r0                    ; (sign-extended: equal to 0x30 exactly when the halfword is 0x30)
    bf wr_go
    mov.w @r3,r0
    mov.w @r2,r1
    cmp/eq r1,r0
    bf wr_go
    mov.w @(2,r3),r0
    mov r0,r1
    mov.w @(2,r2),r0
    cmp/eq r1,r0
    bf wr_go
    mov.w @(4,r3),r0
    mov r0,r1
    mov.w @(4,r2),r0
    cmp/eq r1,r0
    bf wr_go
    mov.w @(6,r3),r0
    mov r0,r1
    mov.w @(6,r2),r0
    cmp/eq r1,r0
    bf wr_go
    add #-2,r3
    mov #0,r0
    mov.w r0,@r3                       ; comment length 0: the bytes are the colour extension
wr_go:
    mov.l K_wrnext,r1
    jmp @r1
    nop
.align 2
K_rc404:
    .word 0x404
.align 4
K_rcst:
    .long {ST:#x}
K_rcext:
    .long EXT_tab
K_rcnext:
    .long {SEND_THUNK:#x}
K_rcpend:
    .long COLPEND
K_rctrk:
    .long {TRACKREC:#x}
K_rcpal:
    .long {PAL:#x}
K_wrext:
    .long EXT_tab
K_wrnext:
    .long {WR_FN:#x}
.align 4
EXT_tab:
{EXT_SRC}.align 4
COLCACHE:
    .long 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
COLPEND:
    .long 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
"""
code_addr = alloc(0x800)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x800, hex(len(code))
assert a.labels['COLPEND'] == a.labels['COLCACHE'] + 44, "get_colours finds COLPEND at COLCACHE + 44"
put_bytes(code_addr, code)
L = a.labels

# ---------------------------------------------------------------------------------------------- hooks into stock code
# 1. accessor entry:  mov.l @(1,pc),r0 / jmp @r0 / nop / nop / .long acc_hook   (literal at ACC+8 is 4-aligned)
assert ACC % 4 == 0
put_bytes(ACC, struct.pack('<HHHH', 0xd001, 0x402b, 0x0009, 0x0009) + struct.pack('<I', L['acc_hook']))
# 2. overview helper pointer literal -> wrapper
put32(HELPER_LIT, L['w_helper'])
# 3. detail marker routine entry
assert DETAIL % 4 == 2
put_bytes(DETAIL, struct.pack('<HHH', 0xd001, 0x402b, 0x0009))
# the literal slot is at the next 4-aligned address after DETAIL+6 = (DETAIL+6) ... check: base = (DETAIL & ~3) + 4 + 4 = DETAIL+6
assert ((DETAIL & ~3) + 4 + 4) == DETAIL + 6
put32(DETAIL + 6, L['w_detail'])
# 4. settings record packer entry (5 displaced pushes, literal at +6) and record unpack entry (6 displaced instructions, literal at +8)
assert REC_UNPACK % 4 == 0 and REC_PACK % 4 == 2
assert ((REC_PACK & ~3) + 4 + 4) == REC_PACK + 6                      # the literal of `mov.l @(1,pc),r0` is the 4-aligned word at REC_PACK+6
put_bytes(REC_PACK, struct.pack('<HHH', 0xd001, 0x402b, 0x0009) + struct.pack('<I', L['w_pack']))
put_bytes(REC_UNPACK, struct.pack('<HHHH', 0xd001, 0x402b, 0x0009, 0x0009) + struct.pack('<I', L['w_unpack']))
# 5. deck load handler: the auto-load flag store (5 instructions displaced, literal at +6)
assert LOAD_FLAG % 4 == 2 and ((LOAD_FLAG & ~3) + 4 + 4) == LOAD_FLAG + 6 and LOAD_FLAG + 10 == LOAD_FLAG_CONT
put_bytes(LOAD_FLAG, struct.pack('<HHH', 0xd001, 0x402b, 0x0009) + struct.pack('<I', L['w_autold']))
# 6. recording a hot cue: the record task's send-thunk literal and the DB task's writer literal (see rc_hook / wr_hook)
put32(REC_SEND_LIT, L['rc_hook'])
put32(WR_LIT, L['wr_hook'])
# 7. exports for the later stages (MK2 markers, 8 hot cues): get_colours and the remembered colours
put32(ST + 0x38, L['get_colours'])
put32(ST + 0x3c, L['COLCACHE'])

# ---------------------------------------------------------------------------------------------- Utility row machinery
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


DISP = clone(DISP_SRC, DISP_LEN, {OLD_GETTER: L['hc_get']})
COMMIT = clone(COMMIT_SRC, COMMIT_LEN, {OLD_SETTER: L['hc_set']})
DISP2 = clone(DISP_SRC, DISP_LEN, {OLD_GETTER: L['al_get']})
COMMIT2 = clone(COMMIT_SRC, COMMIT_LEN, {OLD_SETTER: L['al_set']})

old = [bytes(img[CUR_ARR_FILE + i * RECSZ:CUR_ARR_FILE + (i + 1) * RECSZ]) for i in range(CUR_N)]
labels = [struct.unpack_from('<I', r, 0)[0] for r in old]
assert labels.count(STOCK_LABELS[INSERT_AT]) == 1 and labels.count(STOCK_LABELS[SLIP_AT]) == 1
INSERT_AT = labels.index(STOCK_LABELS[INSERT_AT])                           # directly above AUTO CUE LEVEL
slip = old[labels.index(STOCK_LABELS[SLIP_AT])]
assert struct.unpack_from('<I', slip, 0)[0] == 0xa80d48d2                   # SLIP FLASHING label (its shared handlers)
new = bytearray(slip)
struct.pack_into('<I', new, 0x00, 0xa0000000 | LABEL & 0x1fffffff)
struct.pack_into('<I', new, 0x04, VALS)
struct.pack_into('<I', new, 0x08, 2)
struct.pack_into('<I', new, 0x0c, 0xffffffff)
struct.pack_into('<I', new, 0x10, 0xffffffff)
struct.pack_into('<I', new, 0x1c, DISP)
struct.pack_into('<I', new, 0x28, COMMIT)
new2 = bytearray(slip)
struct.pack_into('<I', new2, 0x00, 0xa0000000 | LABEL2 & 0x1fffffff)
struct.pack_into('<I', new2, 0x04, VALS2)
struct.pack_into('<I', new2, 0x08, 3)
struct.pack_into('<I', new2, 0x0c, 0xffffffff)
struct.pack_into('<I', new2, 0x10, 0xffffffff)
struct.pack_into('<I', new2, 0x1c, DISP2)
struct.pack_into('<I', new2, 0x28, COMMIT2)
recs = old[:INSERT_AT] + [bytes(new2), bytes(new)] + old[INSERT_AT:]   # HOT CUE AUTO LOAD, HOT CUE COLOR, AUTO CUE LEVEL (MK2 order)
ARR = alloc(len(recs) * RECSZ)
put_bytes(ARR, b''.join(recs))
CNT = alloc(4)
put32(CNT, len(recs))
for a_ in LIT_BASE:
    put32(a_, ARR)
for a_ in LIT_CNT:
    put32(a_, CNT)

open(sys.argv[2], 'wb').write(img)
print(f"hotcue: code {code_addr:#x}..{code_addr + len(code):#x}, tables to {cur:#x}, clones {CLONE_BASE:#x}..{clone_cur:#x}, "
      f"acc_hook {L['acc_hook']:#x}, w_helper {L['w_helper']:#x}, w_detail {L['w_detail']:#x}, ST {ST:#x}, TGT {TGT:#x}, MAP {MAP:#x}")
print("input:", "stock 700 v1.15 app" if IS_STOCK else "already modified app (chained)")
print("get_colours:", "COLPEND over COLCACHE only (TW_COLOURS_FROM_LIST=1: the colours come with the cue list)" if COLOURS_FROM_LIST
      else "with its reader of the deck's ANLZ cue block")
print("sha256", hashlib.sha256(img).hexdigest())
import json
json.dump({'ST': ST, 'get_colours': L['get_colours'], 'acc_hook': L['acc_hook'], 'PAL': PAL, 'NSLOT': NSLOT, 'AUTOLD': AUTOLD,
           'w_autold': L['w_autold'], 'rc_hook': L['rc_hook'], 'wr_hook': L['wr_hook'], 'EXT': L['EXT_tab'],
           'CACHE': L['COLCACHE'], 'PEND': L['COLPEND'], **({'COLOURS_FROM_LIST': 1} if COLOURS_FROM_LIST else {})},
          open(sys.argv[2] + '.syms.json', 'w'))
