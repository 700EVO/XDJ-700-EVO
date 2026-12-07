"""The shortcut panel's image compression: LZ77 on 16-bit pixels, decoded on the SH-4 by sc_unpack (build_shortcut.py).

A stream of little-endian u16 words, decoded into a pixel buffer from its start:
* t = 0                end of the image;
* 0 < t < 0x8000       t literal pixels follow;
* t >= 0x8000          a match: n = t & 0x7fff pixels copied from d pixels back (d = the next word, 1..0xffff), one
                       pixel at a time, so a match may overlap what it writes (d = 1: a run, d = 4: the buttons' 4-px
                       texture, d = the width: the row above).
Matches only reach back inside the same image: each image decodes on its own."""
import struct

MIN_MATCH = 3                   # a match costs 2 words: 2 pixels as literals cost no more
MAX_RUN = 0x7fff


def encode(px):
    """px: a list of 16-bit pixels -> the stream (bytes); greedy longest match, hash chains on 3-pixel keys"""
    n = len(px)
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
        if best_len >= MIN_MATCH:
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


def decode(data, n=None, exact=True):
    """the stream -> the pixels (what the lookup's unpacker writes); exact: nothing may follow the end mark"""
    w = struct.unpack(f'<{len(data) // 2}H', data)
    out, i = [], 0
    while True:
        t = w[i]; i += 1
        if t == 0:
            break
        if t < 0x8000:
            out.extend(w[i:i + t]); i += t
        else:
            m, d = t & 0x7fff, w[i]; i += 1
            assert 1 <= d <= len(out), "match before the start"
            for _ in range(m):
                out.append(out[-d])
    assert not exact or i == len(w), "data after the end mark"
    assert n is None or len(out) == n, f"decoded {len(out)} pixels, want {n}"
    return out
