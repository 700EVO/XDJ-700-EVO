#!/usr/bin/env python3
"""web/make_payload.py <final app> <stock 700 app> <stock MK2 app> <out payload.bin> <streams.txt>

streams.txt: the img_lz streams, from `jsc web/wb_core.js web/find_streams.js -- <final app> <stock 700 app>` (the
same search in Python, find_streams() below, takes hours).

Expresses a finished build's app as a recipe over the two stock apps the user supplies, for the offline web builder
(web/xdj700_2.0_evo_firmware_builder.html). The payload holds NO firmware bytes copied from the stock apps: every run that also exists
in the XDJ-700 or XDJ-1000MK2 app becomes a reference (offset + length) into the user's own copy. What is left are the
mod's own bytes (code, tables, re-coloured pixels, Ruby's approved 3BAND art).
img_lz pixel streams (lib/xdjtools/img_lz.py) are stored as their DECODED pixels, again as references + the sparse
pixels that differ, and re-encoded by the builder with the same deterministic encoder (checked here: encode(decode(s))
must give s back byte for byte, else the stream stays as plain bytes).

Format (all numbers unsigned LEB128):  b'XDJWB1' + u32 app length + ops
  0 END | 1 SAME n (= the 700 app at the same offset) | 2 COPY700 src n | 3 COPYMK2 src n | 4 FILL byte n
  5 LIT n bytes | 6 IMG <pixel-buffer ops ... END> (then img_lz-encode the buffer, append) | 7 COPYOUT src n (own output)
Inside IMG: 2 / 3 / 4 / 5 / 7 (7 = copy from the pixel buffer itself) and 0 END."""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'Firmware Mods', 'XDJ-700', 'lib'))
from xdjtools import img_lz

B = 0x08000000
K, STRIDE, MINCOPY, MINSAME, MINFILL = 16, 8, 12, 8, 12


def leb(n):
    out = bytearray()
    while True:
        b = n & 0x7f; n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


class Index:
    def __init__(self, data, tag):
        self.d, self.tag, self.h = data, tag, {}
        for p in range(0, len(data) - K, STRIDE):
            k = data[p:p + K]
            if k.count(k[0]) == K:      # uniform runs: FILL handles them
                continue
            self.h.setdefault(k, p)


K2 = 12
EXACT = {}
LITS = []          # second pass: 12-gram -> (tag, position) for every 12-gram the first pass left as literal bytes


def best(T, i, idxs):
    """the longest reference match covering T[i..] (sampled index: try the K-grams at i - s .. i; then EXACT)"""
    bl, bt, bs = 0, None, 0
    hit = EXACT.get(bytes(T[i:i + K2])) if EXACT else None
    if hit:
        tag, p = hit
        d = idxs[0].d if tag == '700' else idxs[1].d
        n = K2
        while i + n < len(T) and p + n < len(d) and d[p + n] == T[i + n]:
            n += 1
        bl, bt, bs = n, tag, p
    for idx in idxs:
        d = idx.d
        for s in range(STRIDE):
            if i + s + K > len(T):
                break
            p = idx.h.get(bytes(T[i + s:i + s + K]))
            if p is None or p - s < 0:
                continue
            p -= s
            if d[p:p + MINCOPY] != T[i:i + MINCOPY]:
                continue
            n = MINCOPY
            step = 4096
            while step:
                while i + n + step <= len(T) and p + n + step <= len(d) and d[p + n:p + n + step] == T[i + n:i + n + step]:
                    n += step
                step //= 2
            if n > bl:
                bl, bt, bs = n, idx.tag, p
    return bl, bt, bs


def encode_range(T, idxs, same=None, imgs=None, base_off=0):
    """ops for the bytes T; same: the 700 app (SAME at the same offset); imgs: {offset: (len, pixel bytes)}"""
    out, lit = bytearray(), bytearray()
    stats = {'lit': 0, 'img': 0}

    def flush():
        if lit:
            out.extend(b'\x05' + leb(len(lit)) + lit); stats['lit'] += len(lit); LITS.append(bytes(lit)); lit.clear()
    i, n = 0, len(T)
    while i < n:
        if imgs and i in imgs:
            L, px = imgs[i]
            flush()
            sub, st = encode_range(px, idxs)
            out.extend(b'\x06' + sub); stats['lit'] += st['lit']; stats['img'] += 1
            i += L
            continue
        if same is not None and i + MINSAME <= len(same) and T[i:i + MINSAME] == same[i:i + MINSAME]:
            j = i + MINSAME
            lim = min(n, len(same))
            nxt = min([o for o in (imgs or {}) if o > i] or [lim])
            lim = min(lim, nxt)
            while j < lim and T[j] == same[j]:
                j += 1
            flush(); out.extend(b'\x01' + leb(j - i)); i = j
            continue
        b0 = T[i]
        j = i
        lim = min([o for o in (imgs or {}) if o > i] or [n]) if imgs else n
        while j < lim and T[j] == b0:
            j += 1
        if j - i >= MINFILL:
            flush(); out.extend(b'\x04' + bytes([b0]) + leb(j - i)); i = j
            continue
        bl, bt, bs = best(T, i, idxs) if i + K <= n else (0, None, 0)
        if imgs:
            bl = min(bl, lim - i)
        if bl >= MINCOPY:
            flush(); out.extend(bytes([2 if bt == '700' else 3]) + leb(bs) + leb(bl)); i += bl
            continue
        lit.append(T[i]); i += 1
    flush()
    out.append(0)
    return bytes(out), stats


def stream_len_capped(F, t, cap=1 << 21):
    """img_lz.stream_len, but None for anything that is not a plausible stream (past the app, > 2 MB, < 16 B)"""
    i, end = t // 2, min(len(F), t + cap) // 2
    while i < end:
        w = F[2 * i] | F[2 * i + 1] << 8; i += 1
        if w == 0:
            L = 2 * i - t
            return L if L >= 16 else None
        i += w if w < 0x8000 else 1
    return None


def find_streams(F, A):
    """img_lz streams of the appended / changed area: targets of 4-aligned pointer words that decode and re-encode exactly"""
    cand = set()
    for o in range(0, len(F) - 3, 4):
        v = struct.unpack_from('<I', F, o)[0]
        if B <= v < B + len(F) and not v & 1:
            t = v - B
            if t >= len(A) or F[t:t + 64] != A[t:t + 64]:
                cand.add(t)
    imgs = {}
    for t in sorted(cand):
        try:
            L = stream_len_capped(F, t)
            if L is None:
                continue
            s = bytes(F[t:t + L])
            px = img_lz.decode(s)
            if len(px) < 16 or img_lz.encode(px) != s:
                continue
        except (AssertionError, struct.error, IndexError):
            continue
        imgs[t] = (L, struct.pack(f'<{len(px)}H', *px))
    # drop overlaps (keep the first)
    keep, end = {}, -1
    for t in sorted(imgs):
        if t >= end:
            keep[t] = imgs[t]; end = t + imgs[t][0]
    return keep


def main():
    F, A, M = (open(p, 'rb').read() for p in sys.argv[1:4])
    imgs = {}
    for ln in open(sys.argv[5]):
        if ln.startswith('#') or not ln.strip():
            continue
        t, L = map(int, ln.split())
        px = img_lz.decode(bytes(F[t:t + L]))
        imgs[t] = (L, struct.pack(f'<{len(px)}H', *px))
    print(f'img_lz streams: {len(imgs)}, {sum(v[0] for v in imgs.values())} B -> {sum(len(v[1]) for v in imgs.values())} B pixels')
    idxs = [Index(A, '700'), Index(M, 'mk2')]
    print('indexed', flush=True)
    ops, st = encode_range(F, idxs, same=A, imgs=imgs)
    print(f'pass 1: own literal bytes {st["lit"]}; looking up their 12-byte pieces in the stock apps', flush=True)
    want = set()
    for l in LITS:
        for k in range(len(l) - K2 + 1):
            g = l[k:k + K2]
            if g.count(g[0]) != K2:
                want.add(g)
    for tag, d in (('700', A), ('mk2', M)):
        for p in range(len(d) - K2 + 1):
            g = d[p:p + K2]
            if g in want and g not in EXACT:
                EXACT[g] = (tag, p)
    print(f'{len(EXACT)} of {len(want)} pieces found; pass 2', flush=True)
    LITS.clear()
    ops, st = encode_range(F, idxs, same=A, imgs=imgs)
    pay = b'XDJWB1' + struct.pack('<I', len(F)) + ops
    open(sys.argv[4], 'wb').write(pay)
    print(f'payload {len(pay)} B, own literal bytes {st["lit"]}, images {st["img"]}')


if __name__ == '__main__':
    main()
