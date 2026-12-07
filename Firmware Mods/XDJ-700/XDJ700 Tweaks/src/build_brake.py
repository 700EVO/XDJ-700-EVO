"""XDJ-700 v1.15: VINYL BRAKE LENGTH (0.5x .. 50x) as a UTILITY row (Tweaks stage 5).

Built on the output of the earlier stages (chainable); see ../docs/brake_FINDINGS.md.

What this patch does
--------------------
* UTILITY row "VINYL BRAKE LENGTH" at the top of the list (above PLAY MODE), values 0.5x, 1x, 2x, 4x, 8x, 15x, 25x, 50x (default 1x = stock). The same
  idea as the brake-length setting of the MOD STUDIO bundle (own implementation).
* How the stock brake works: with VINYL BRAKE on, PAUSE ramps the playing speed down to 0 over N ticks, N = K / speed, computed
  once per stop by FUN_08d36f60 (its only caller is the bsr at 0x08d37586); K = 6,000,000 is ONE literal at 0x08d3714c, loaded
  only by the `mov.l` at 0x08d37024. The ramp length scales with K; vinyl START is not affected. The row's setter (and the
  record reader at boot) writes K = 6,000,000 x factor into that literal; nothing else changes.
* Kept on the player only (other players have a physical brake / start knob, so it is not a USB / MY SETTINGS setting): flash
  settings record byte 7 bits 4..6 (code 0 = 1x, so a record written by stock firmware reads the stock length).
* Code / tables: 0x091c0000..0x091c1000, appended after the stock image end (after stage 4's area).

usage: build_brake.py <in app (previous stage)> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
D = 0x0e709f28 - 0x08e36fcc
IMG_END = 0x091bd788
# AREA, AREA_END: this stage's 4 KB page, set when the input is read (0x091c0000.. on the Tweaks chain)

# ------------------------------------------------------------------------------------------------ stock addresses
K_LIT, K_SITE, K_STOCK = 0x08d3714c, 0x08d37024, 6000000
UDIV_LIT, UDIV = 0x08d37148, 0x08e1c09c
BRAKE_FN, BRAKE_CALL = 0x08d36f60, 0x08d37586
# (label, factor, record code): list order = UTILITY order; code 0 = 1x so that a stock record (byte 7 = 0) reads 1x.
# 8 lengths, codes 0..7 fill byte 7 bits 4..6.
VALUES = [('0.5x', 0.5, 5), ('1x', 1, 0), ('2x', 2, 1), ('4x', 4, 2), ('8x', 8, 3), ('15x', 15, 4), ('25x', 25, 6), ('50x', 50, 7)]
REC_SHIFT, REC_MASK = 4, 0x70                      # byte 7 bits 4..6 (stage 1: 0..1, stage 2: 2, stage 4: 3)
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a
# Utility menu (see build_hotcue.py / build_qbv.py)
OLD_ARR_ROM, NREC, RECSZ = 0x08e634b4, 16, 0x34
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
OLD_BASE_RAM, OLD_CNT_RAM = OLD_ARR_ROM + D, 0x0e736750
DISP_SRC, DISP_LEN = 0x08dd0ee4, 0xb0
COMMIT_SRC, COMMIT_LEN = 0x08dd1bf4, 0x28
OLD_GETTER, OLD_SETTER = 0x08cf43f8, 0x08cf43ec
LABEL_SLIP = 0xa80d48d2
LABEL_TEXT = "VINYL BRAKE LENGTH"

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B
AREA = (B + len(img) + 0xfff) & ~0xfff          # this stage's page: the first 4 KB page after the input image (on the
AREA_END = AREA + 0x1000                        # Tweaks chain 0x091c0000; stacked behind other mods it moves up with them)
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def utf16z(s): return s.encode('utf-16le') + b'\0\0'
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


def pc_loads(pool):
    return [a for a in range(pool - 1024, pool, 2)
            if (u16(a) & 0xf000) == 0xd000 and ((a + 4) & ~3) + (u16(a) & 0xff) * 4 == pool]


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 5 area not free"
# the brake constant: stock value, one load (into r1, right before the jsr to the divide helper), one caller
assert u32(K_LIT) == K_STOCK and pc_loads(K_LIT) == [K_SITE] and u16(K_SITE) == 0xd149, "brake constant"
assert u32(UDIV_LIT) == UDIV and u16(K_SITE + 2) == 0x450b and pc_loads(UDIV_LIT) == [0x08d37016], "divide helper call"
assert u16(BRAKE_CALL) == 0xb000 | ((BRAKE_FN - (BRAKE_CALL + 4)) // 2 & 0xfff), "the bsr to FUN_08d36f60"
assert not [a for a in range(0, len(src) - 3, 2) if struct.unpack_from('<I', src, a)[0] == BRAKE_FN], "FUN_08d36f60 has a pointer user"
KS = [round(K_STOCK * f) for _, f, _ in VALUES]
assert max(KS) < 2 ** 31 and len({c for *_, c in VALUES}) == len(VALUES) and max(c for *_, c in VALUES) <= (REC_MASK >> REC_SHIFT)
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)
PACK_HOOKED, UNPACK_HOOKED = hw(REC_PACK, 3) == list(ENTRY_PATCH), hw(REC_UNPACK, 3) == list(ENTRY_PATCH)
if not PACK_HOOKED:
    assert hw(REC_PACK, 5) == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "packer prologue"
if not UNPACK_HOOKED:
    assert hw(REC_UNPACK, 6) == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43], "unpacker prologue"
pack_next = hex(u32(REC_PACK + 6)) if PACK_HOOKED else 'bk_pack_replay'
unpack_next = hex(u32(REC_UNPACK + 8)) if UNPACK_HOOKED else 'bk_unpack_replay'
assert len({u32(a) for a in LIT_BASE}) == 1 and len({u32(a) for a in LIT_CNT}) == 1, "Utility literals disagree"
if u32(LIT_BASE[0]) == OLD_BASE_RAM:
    assert u32(LIT_CNT[0]) == OLD_CNT_RAM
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
BV = alloc(4)                                       # the record code (0 = 1x), read by the getter / packer; = AREA
                                                    # (verify_hotcue.py's BV5; TW_BV when it is elsewhere)
put32(BV, 0)
LABEL = alloc(len(utf16z(LABEL_TEXT)), 2); put_bytes(LABEL, utf16z(LABEL_TEXT))
STR = []
for t, _, _ in VALUES:
    a_ = alloc(len(utf16z(t)), 2); put_bytes(a_, utf16z(t)); STR.append(a_)
VALS = alloc(4 * len(VALUES))
put_bytes(VALS, b''.join(struct.pack('<I', 0xa0000000 | a_ & 0x1fffffff) for a_ in STR))
CODE2IDX = alloc(8)                                 # record code -> row index (unknown codes: 1x)
c2i = [1] * 8
for i, (_, _, c) in enumerate(VALUES):
    c2i[c] = i
put_bytes(CODE2IDX, bytes(c2i))
IDX2CODE = alloc(8)
put_bytes(IDX2CODE, bytes([c for *_, c in VALUES] + [0] * (8 - len(VALUES))))
KTAB = alloc(4 * len(VALUES))                       # row index -> K
put_bytes(KTAB, b''.join(struct.pack('<I', k) for k in KS))

asm = f"""
; ------------------------------------------------------------------ Utility row
bk_get:                         ; -> row index of the current length
    mov.l G_bv,r1
    mov.l @r1,r0
    and #7,r0
    mov.l G_c2i,r1
    rts
    mov.b @(r0,r1),r0
bk_set:                         ; row index r4 -> code + K
    mov #{len(VALUES)},r0
    cmp/hs r0,r4
    bf bs_ok
    mov #{[i for i, v in enumerate(VALUES) if v[2] == 0][0]},r4   ; (never) out of range: 1x
bs_ok:
    mov.l G_i2c,r1
    mov r4,r0
    mov.b @(r0,r1),r0
    mov.l G_bv,r1
    mov.l r0,@r1
    bra bk_apply                ; K for the code (tail call, returns to the commit)
    nop
; ---- K literal <- the table entry of code @BV (r0..r2 clobbered)
bk_apply:
    mov.l G_bv,r1
    mov.l @r1,r0
    and #7,r0
    mov.l G_c2i,r1
    mov.b @(r0,r1),r0
    shll2 r0
    mov.l G_ktab,r1
    mov.l @(r0,r1),r2
    mov.l G_klit,r1
    rts
    mov.l r2,@r1
.align 4
G_bv:
    .long {BV:#x}
G_c2i:
    .long {CODE2IDX:#x}
G_i2c:
    .long {IDX2CODE:#x}
G_ktab:
    .long {KTAB:#x}
G_klit:
    .long {K_LIT:#x}

; ------------------------------------------------------------------ settings record (chained in front of the earlier stages)
bk_pack:                        ; FUN_08d69b92 entry: byte 7 bits 4..6 of the CURRENT record buffer = code
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                     ; index * 40
    mov.l S_buf,r1
    add r1,r2
    mov.l S_bv,r1
    mov.l @r1,r3
    mov #7,r0
    and r0,r3
    shll2 r3
    shll2 r3                    ; << 4
    mov.b @(7,r2),r0
    and #{0xff ^ REC_MASK},r0
    or r3,r0
    mov.b r0,@(7,r2)
    mov.l S_pack_next,r0
    jmp @r0
    nop
bk_pack_replay:
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l S_pack_cont,r0
    jmp @r0
    nop
bk_unpack:                      ; record bytes r4, flag r5 (0: no record): code = byte 7 bits 4..6, then K
    mov #0,r3
    tst r5,r5
    bt bu_put
    mov.b @(7,r4),r0
    shlr2 r0
    shlr2 r0
    and #7,r0
    mov r0,r3
bu_put:
    mov.l S_bv,r1
    mov.l r3,@r1
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    bsr bk_apply
    nop
    mov.l @r15+,r5
    mov.l @r15+,r4
    lds.l @r15+,pr
    mov.l S_unpack_next,r0
    jmp @r0
    nop
bk_unpack_replay:
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    tst r5,r5
    bt/s bur_skip
    mov r4,r13
    mov.l S_unpack_cont,r0
    jmp @r0
    nop
bur_skip:
    mov.l S_unpack_skip,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_bv:
    .long {BV:#x}
S_pack_next:
    .long {pack_next}
S_pack_cont:
    .long {REC_PACK_CONT:#x}
S_unpack_next:
    .long {unpack_next}
S_unpack_cont:
    .long {REC_UNPACK_CONT:#x}
S_unpack_skip:
    .long {REC_UNPACK_SKIP:#x}
"""
code_addr = alloc(0x300, 4)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x300, hex(len(code))
put_bytes(code_addr, code)
L = a.labels


# ------------------------------------------------------------------------------------------------ Utility row (as stage 1 / 3)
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


DISP = clone(DISP_SRC, DISP_LEN, {OLD_GETTER: L['bk_get']})
COMMIT = clone(COMMIT_SRC, COMMIT_LEN, {OLD_SETTER: L['bk_set']})
old = [bytes(img[CUR_ARR - B + i * RECSZ:CUR_ARR - B + (i + 1) * RECSZ]) for i in range(CUR_N)]
labels = [struct.unpack_from('<I', r, 0)[0] for r in old]
assert labels.count(LABEL_SLIP) == 1
INSERT_AT = 0                                                   # the first row (above PLAY MODE)
new = bytearray(old[labels.index(LABEL_SLIP)])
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
if PACK_HOOKED:
    put32(REC_PACK + 6, L['bk_pack'])
else:
    put_bytes(REC_PACK, struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', L['bk_pack']))
if UNPACK_HOOKED:
    put32(REC_UNPACK + 8, L['bk_unpack'])
else:
    put_bytes(REC_UNPACK, struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', L['bk_unpack']))

open(sys.argv[2], 'wb').write(img)
print(f"brake: code {code_addr:#x}..{code_addr + len(code):#x}, tables to {cur:#x}, BV {BV:#x}, Utility row {INSERT_AT} of {len(recs)}")
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'BV': BV, 'labels': L, 'ARR': ARR, 'CNT': CNT, 'NREC': len(recs), 'INSERT_AT': INSERT_AT, 'DISP': DISP, 'COMMIT': COMMIT,
           'VALUES': VALUES, 'KS': KS, 'K_LIT': K_LIT, 'K_STOCK': K_STOCK,
           'chain': {'pack': int(pack_next, 16) if PACK_HOOKED else L['bk_pack_replay'],
                     'unpack': int(unpack_next, 16) if UNPACK_HOOKED else L['bk_unpack_replay']}},
          open(sys.argv[2] + '.syms.json', 'w'))
