"""Image compression for the appended images (the Shortcut project's img_lz format, plus deltas): LZ77 on 16-bit pixels,
decoded on the SH-4 by the image lookup itself (unpack_asm below) into one shared buffer.

A stream of little-endian u16 words, decoded into a pixel buffer from its start:
* t = 0                end of the image;
* 0 < t < 0x8000       t literal pixels follow;
* t >= 0x8000          a match: n = t & 0x7fff pixels copied from d pixels back (d = the next word), one pixel at a
                       time, so a match may overlap what it writes (d = 1: a run, d = the width: the row above);
                       d = 0 KEEPS the n pixels the buffer holds (a delta on a base image decoded there first).
An image is a list of streams unpacked in turn into the same buffer: its own, or a base image's list followed by a delta
stream (the pads that differ from another pad only in their number: the base is unpacked, then the delta writes the
number). Matches only reach back inside the image."""
import struct

MIN_MATCH = 3                   # a match costs 2 words: 2 pixels as literals cost no more
MAX_RUN = 0x7fff


def encode(px, base=None):
    """px: a list of 16-bit pixels -> the stream (bytes); greedy longest match, hash chains on 3-pixel keys.
    base: the pixels the buffer holds before this stream (same size): runs equal to it are kept (d = 0)."""
    n = len(px)
    assert base is None or len(base) == n
    out, lit = [], []
    heads = {}
    prev = [-1] * n

    def flush():
        while lit:
            k = min(len(lit), MAX_RUN)
            out.append(k); out.extend(lit[:k]); del lit[:k]

    def insert(i):
        if i + 2 < n:
            key = (px[i], px[i + 1], px[i + 2])
            prev[i] = heads.get(key, -1)
            heads[key] = i

    i = 0
    while i < n:
        best_len, best_d = 0, 0
        if base is not None:
            while i + best_len < n and best_len < MAX_RUN and px[i + best_len] == base[i + best_len]:
                best_len += 1
        if i + 2 < n:
            j = heads.get((px[i], px[i + 1], px[i + 2]), -1)
            tries = 0
            while j >= 0 and tries < 256 and i - j <= 0xffff:
                m = 0
                while i + m < n and m < MAX_RUN and px[j + m] == px[i + m]:
                    m += 1
                if m > best_len:
                    best_len, best_d = m, i - j
                j = prev[j]
                tries += 1
        if best_len >= MIN_MATCH or (best_len and best_d == 0 and i + best_len == n):
            flush()
            out.extend((0x8000 | best_len, best_d))
            for k in range(i, i + best_len):
                insert(k)
            i += best_len
        else:
            lit.append(px[i])
            insert(i)
            i += 1
    flush()
    out.append(0)
    return struct.pack(f'<{len(out)}H', *out)


def decode(data, n=None, exact=True, base=None):
    """the stream -> the pixels (what the lookup's unpacker writes); base: the buffer before (a delta);
    exact: nothing may follow the end mark"""
    w = struct.unpack(f'<{len(data) // 2}H', data)
    out = list(base) if base is not None else []
    i = p = 0
    while True:
        t = w[i]; i += 1
        if t == 0:
            break
        if t < 0x8000:
            if p + t > len(out):
                out.extend([0] * (p + t - len(out)))
            out[p:p + t] = w[i:i + t]; i += t; p += t
        else:
            m, d = t & 0x7fff, w[i]; i += 1
            if d == 0:
                assert p + m <= len(out), "keep past the base"
            else:
                assert 1 <= d <= p, "match before the start"
            for _ in range(m):
                v = out[p - d] if d else out[p]
                if p < len(out):
                    out[p] = v
                else:
                    out.append(v)
                p += 1
    assert not exact or i == len(w), "data after the end mark"
    assert p == len(out), "stream ends before the image"
    assert n is None or len(out) == n, f"decoded {len(out)} pixels, want {n}"
    return out


def stream_len(data, at=0):
    """the length in bytes of the stream starting at byte offset `at` of data"""
    i = at // 2
    while True:
        t = struct.unpack_from('<H', data, 2 * i)[0]; i += 1
        if t == 0:
            return 2 * i - at
        i += t if t < 0x8000 else 1


# ---- the unpacker, inlined into an image lookup -------------------------------------------------------------------
# unpack_body(P): entered with r4 = the image's index in its stage's table (kept), r15 the lookup's stack (macl pushed);
# falls through with r4 unchanged once the buffer SLOT holds the image. Uses r0-r3, r5-r7 and the stack; pr is saved.
# CTAB: per index its stream list (0-terminated, bases first); LAST: the tag of the image SLOT holds (-1 while
# unpacking); TAG0: this stage's first tag (stages sharing one SLOT use different tags). The lines written are purged
# from the operand cache (copy-back, CCR 0x105): the image is read by the SH7724 2D engine, by DMA from RAM
# (FUN_08c2ee6c -> FUN_08c938b0). post: code run after unpacking, with the index at @r15 and r5 = the end of the pixels
# (must keep r5).
def unpack_body(P, post=''):
    return f"""    mov.l   {P}_last, r1
    mov.l   @r1, r0
    mov.w   {P}_tag0, r2
    add     r4, r2              ; r2 = this image's tag
    cmp/eq  r2, r0
    bt      {P}_have            ; SLOT holds it already
    sts.l   pr, @-r15
    mov.l   r2, @-r15
    mov.l   r4, @-r15
    mov     #-1, r0             ; SLOT is no image while it is unpacked
    mov.l   r0, @r1
    mov     r4, r0
    shll2   r0
    mov.l   {P}_ctab, r1
    mov.l   @(r0,r1), r1        ; r1 = this image's stream list (bases first, 0 ends it)
{P}_next:
    mov.l   @r1+, r3
    tst     r3, r3
    bt      {P}_unpacked
    bsr     {P}_dec
    nop
    bra     {P}_next
    nop
{P}_unpacked:
{post}    mov.l   {P}_slot, r6        ; write the lines back to RAM for the 2D engine (as the stock DMA flush 0x08b3bdb0)
{P}_wb:
    .word   0x06a3              ; ocbp @r6
    add     #32, r6
    cmp/hs  r5, r6
    bf      {P}_wb
    .word   0x00ab              ; synco
    mov.l   @r15+, r4
    mov.l   @r15+, r2
    mov.l   {P}_last, r1
    mov.l   r2, @r1             ; SLOT holds this image
    lds.l   @r15+, pr
{P}_have:
"""


def chains(streams, base_of):
    """per image its stream list (indices): the base image's list, then its own stream (base_of[i]: None or an index)"""
    out = {}

    def ch(i):
        if i not in out:
            out[i] = ([] if base_of[i] is None else ch(base_of[i])) + [i]
        return out[i]
    return [ch(i) for i in range(len(streams))]


def decode_chain(streams, chain, n):
    """the pixels the unpacker leaves for a stream list (streams: bytes, chain: indices)"""
    px = None
    for k in chain:
        px = decode(streams[k], n, base=px)
    return px


def unpack_sub(P):
    """the stream decoder {P}_dec (r3 = stream -> SLOT; leaves r5 = the end of the pixels; keeps r1, r4) + literals"""
    return f"""{P}_dec:
    mov.l   {P}_slot, r5
    mov.w   {P}_k7fff, r7
{P}_tag:
    mov.w   @r3+, r0            ; 0 end, 1..0x7fff literals, 0x8000 + n a match / keep
    cmp/pz  r0
    bf      {P}_match
    tst     r0, r0
    bt      {P}_done
{P}_lit:
    mov.w   @r3+, r2
    dt      r0
    mov.w   r2, @r5
    bf/s    {P}_lit
    add     #2, r5
    bra     {P}_tag
    nop
{P}_match:
    and     r7, r0              ; n pixels
    mov.w   @r3+, r2            ; from d pixels back
    extu.w  r2, r2
    tst     r2, r2
    bt      {P}_keep
    add     r2, r2
    mov     r5, r6
    sub     r2, r6
{P}_copy:
    mov.w   @r6+, r2
    dt      r0
    mov.w   r2, @r5
    bf/s    {P}_copy
    add     #2, r5
    bra     {P}_tag
    nop
{P}_keep:                       ; d = 0: the buffer holds these n pixels already
    shll    r0
    bra     {P}_tag
    add     r0, r5
{P}_done:
    rts
    nop
    .align 4
{P}_last:
    .long {P.upper()}_LAST
{P}_ctab:
    .long {P.upper()}_CTAB
{P}_slot:
    .long {P.upper()}_SLOT
{P}_tag0:
    .word {P.upper()}_TAG0
{P}_k7fff:
    .word 0x7fff
    .align 4
"""
