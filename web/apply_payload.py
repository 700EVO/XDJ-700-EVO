#!/usr/bin/env python3
"""web/apply_payload.py <payload.bin> <stock 700 app> <stock MK2 app> <out app> : the reference implementation of the web
builder's recipe step (make_payload.py describes the format)."""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'Firmware Mods', 'XDJ-700', 'lib'))
from xdjtools import img_lz


def run(P, at, A, M, top):
    out = bytearray()

    def num():
        nonlocal at
        v = sh = 0
        while True:
            b = P[at]; at += 1; v |= (b & 0x7f) << sh; sh += 7
            if not b & 0x80:
                return v
    while True:
        op = P[at]; at += 1
        if op == 0:
            return out, at
        if op == 1:
            n = num(); out += A[len(out):len(out) + n]
        elif op in (2, 3):
            s = num(); n = num(); out += (A if op == 2 else M)[s:s + n]
        elif op == 4:
            b = P[at]; at += 1; out += bytes([b]) * num()
        elif op == 5:
            n = num(); out += P[at:at + n]; at += n
        elif op == 6:
            px, at = run(P, at, A, M, False)
            out += img_lz.encode(list(struct.unpack(f'<{len(px) // 2}H', px)))
        elif op == 7:
            s = num(); n = num()
            for k in range(n):
                out.append(out[s + k])
        else:
            raise ValueError(f'op {op}')


if __name__ == '__main__':
    P, A, M = (open(p, 'rb').read() for p in sys.argv[1:4])
    assert P[:6] == b'XDJWB1'
    out, at = run(P, 10, A, M, True)
    assert at == len(P) and len(out) == struct.unpack_from('<I', P, 6)[0]
    open(sys.argv[4], 'wb').write(out)
    import hashlib; print(len(out), hashlib.sha256(out).hexdigest())
