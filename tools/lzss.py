#!/usr/bin/env python3
"""Okumura-style LZSS decoder (N=4096, F=18, THRESHOLD=2) for Pioneer MAIN blobs.

Blob layout: u32 LE compressed length, then the LZSS stream.
usage: lzss.py <image.bin> <offset> <out.bin> [fill_byte, default 0x20 as on device]
"""
import sys

def decode(src, fill=0x20):
    N, F, TH = 4096, 18, 2
    ring = bytearray([fill]) * N
    r = N - F
    out = bytearray()
    i, flags = 0, 0
    n = len(src)
    while i < n:
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xFF00
            i += 1
            if i >= n:
                break
        if flags & 1:
            c = src[i]; i += 1
            out.append(c); ring[r] = c; r = (r + 1) & (N - 1)
        else:
            if i + 1 >= n:
                break
            lo, hi = src[i], src[i + 1]; i += 2
            pos = lo | ((hi & 0xF0) << 4)
            ln = (hi & 0x0F) + TH + 1
            for k in range(ln):
                c = ring[(pos + k) & (N - 1)]
                out.append(c); ring[r] = c; r = (r + 1) & (N - 1)
    return out

if __name__ == '__main__':
    img = open(sys.argv[1], 'rb').read()
    off = int(sys.argv[2], 0)
    fill = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x20
    clen = int.from_bytes(img[off:off + 4], 'little')
    out = decode(img[off + 4:off + 4 + clen], fill)
    open(sys.argv[3], 'wb').write(out)
    print(f"blob @{off:#x}: compressed {clen} -> {len(out)} bytes ({len(out)/clen:.2f}x)")
