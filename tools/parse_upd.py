#!/usr/bin/env python3
"""Parse a Pioneer DJ .UPD (multi-section Motorola S-record) firmware file."""
import sys, os, struct, hashlib

path, outdir = sys.argv[1], sys.argv[2]
data = open(path, 'rb').read()

# Top header: one decimal size per line, until the first non-numeric line
pos, sizes = 0, []
while True:
    nl = data.index(b'\r\n', pos)
    tok = data[pos:nl]
    if not tok.isdigit():
        break
    sizes.append(int(tok))
    pos = nl + 2
print(f"file size {len(data)}, top header {pos} bytes, section sizes {sizes}, sum+hdr={pos+sum(sizes)}")

for i, sz in enumerate(sizes):
    sec = data[pos:pos + sz]
    pos += sz
    hdr = sec[:32]
    print(f"\n=== section {i}: {sz} bytes, header {hdr!r}")
    body, tail = sec[32:], b''
    # trailing bytes after the last CRLF
    last = body.rfind(b'\r\n')
    tail = body[last + 2:]
    body = body[:last + 2]
    print(f"  trailer bytes after last record: {tail.hex()} ({len(tail)} bytes)")

    # Checksum candidates over the section
    for name, blob in (('sec[:-2]', sec[:-2]), ('body', body), ('hdr+body', hdr + body)):
        s16 = sum(blob) & 0xFFFF
        print(f"  sum16({name}) = {s16:04x}  (be trailer={int.from_bytes(tail,'big'):04x} le={int.from_bytes(tail,'little'):04x})" if len(tail) == 2 else '')

    mem = {}
    types = {}
    start = None
    for ln in body.split(b'\r\n'):
        if not ln:
            continue
        t = ln[:2].decode()
        types[t] = types.get(t, 0) + 1
        raw = bytes.fromhex(ln[2:].decode())
        cnt = raw[0]
        assert cnt == len(raw) - 1, ln
        assert (sum(raw) & 0xFF) == 0xFF, f"bad checksum {ln!r}"
        alen = {'S0': 2, 'S1': 2, 'S2': 3, 'S3': 4, 'S7': 4, 'S8': 3, 'S9': 2, 'S5': 2}[t]
        addr = int.from_bytes(raw[1:1 + alen], 'big')
        payload = raw[1 + alen:-1]
        if t == 'S0':
            print(f"  S0 name: {payload!r}")
        elif t in ('S1', 'S2', 'S3'):
            mem[addr] = payload
        elif t in ('S7', 'S8', 'S9'):
            start = addr
    print(f"  record types {types}, entry/start addr = {start:#x}")
    addrs = sorted(mem)
    # contiguous ranges
    ranges, rs, re_ = [], addrs[0], addrs[0] + len(mem[addrs[0]])
    for a in addrs[1:]:
        if a == re_:
            re_ += len(mem[a])
        else:
            ranges.append((rs, re_)); rs, re_ = a, a + len(mem[a])
    ranges.append((rs, re_))
    for a, b in ranges:
        print(f"  range {a:#08x}-{b:#08x} ({b - a} bytes)")
    lo, hi = ranges[0][0], ranges[-1][1]
    img = bytearray(b'\xff' * (hi - lo))
    for a in addrs:
        img[a - lo:a - lo + len(mem[a])] = mem[a]
    name = hdr[:16].decode(errors='replace').split()[-1]
    out = os.path.join(outdir, f"sec{i}_{name}_{lo:#x}.bin")
    open(out, 'wb').write(img)
    print(f"  wrote {out} ({len(img)} bytes) sha256={hashlib.sha256(img).hexdigest()[:16]}")
