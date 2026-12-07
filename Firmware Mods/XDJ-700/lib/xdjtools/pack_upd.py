#!/usr/bin/env python3
"""Build a main-only XDJ-700 update (XDJ700M.UPD) with a modified MAIN app image.

usage: pack_upd.py <original.UPD> <app_image.bin> <out XDJ700M.UPD>

Format (verified against XDJ-700 v1.15 / XDJ-1000MK2 v1.45):
  top header : decimal section sizes, one per CRLF line
  section    : 32-byte name header + Motorola S-records (CRLF) + u16 LE CRC-16/XMODEM
               over everything before the CRC
  MAIN S-recs: app blob at 0x40000 = u32 LE compressed length, Okumura LZSS stream,
               u16 LE (sum of length bytes + stream bytes), 0xFF pad to 32-byte record
Only the S2 records at/after 0x40000 in section 0 are regenerated; every other byte
of the MAIN section is kept as-is.

The output is the MAIN section alone, no top header and no PANL section: the 700's
updater reads XDJ700M.UPD as one section that starts with "XDJ-700     MAIN"
(FUN_08dd62f8), so the button panel's M16C is never erased or rewritten. A full
XDJ700.UPD always ends by erasing and reprogramming the panel (FUN_08ceb458); our mods
never write the panel.

Each project's tools/pack_upd.py forwards here (same command line); the encoder is lib/bin/lzss_enc.
"""
import sys, os, subprocess, binascii, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP_ADDR = 0x40000


def srec(addr, payload):
    raw = bytes([len(payload) + 4]) + addr.to_bytes(3, 'big') + payload
    return b'S2' + raw.hex().upper().encode() + b'%02X' % (~sum(raw) & 0xFF)


def lzss(app):
    with tempfile.TemporaryDirectory() as td:
        i, o = os.path.join(td, 'in'), os.path.join(td, 'out')
        open(i, 'wb').write(app)
        subprocess.run([os.path.join(HERE, '..', 'bin', 'lzss_enc'), i, o], check=True)
        return open(o, 'rb').read()


def build(orig, app):
    pos, sizes = 0, []
    while True:
        nl = orig.index(b'\r\n', pos)
        tok = orig[pos:nl]
        if not tok.isdigit():
            break
        sizes.append(int(tok)); pos = nl + 2
    secs = []
    for sz in sizes:
        secs.append(orig[pos:pos + sz]); pos += sz
    assert pos == len(orig)

    sec0 = secs[0]
    hdr, lines = sec0[:32], sec0[32:-2].split(b'\r\n')
    assert lines[-1] == b''
    lines = lines[:-1]
    keep_head = [l for l in lines if not (l.startswith(b'S2') and int(l[4:10], 16) >= APP_ADDR)]
    tail = [l for l in keep_head if l[:2] in (b'S7', b'S8', b'S9')]
    head = [l for l in keep_head if l[:2] not in (b'S7', b'S8', b'S9')]
    # app records must have been one contiguous run at the end, before the S7
    stream = lzss(app)
    blob = len(stream).to_bytes(4, 'little') + stream
    blob += (sum(blob) & 0xFFFF).to_bytes(2, 'little')
    blob += b'\xff' * (-len(blob) % 32)
    recs = [srec(APP_ADDR + k, blob[k:k + 32]) for k in range(0, len(blob), 32)]
    body = hdr + b''.join(l + b'\r\n' for l in head + recs + tail)
    new0 = body + binascii.crc_hqx(body, 0).to_bytes(2, 'little')
    assert new0.startswith(b'XDJ-700     MAIN') and b'XDJ-700     PANL' not in new0
    return new0, len(stream)


if __name__ == '__main__':
    orig = open(sys.argv[1], 'rb').read()
    app = open(sys.argv[2], 'rb').read()
    out, clen = build(orig, app)
    open(sys.argv[3], 'wb').write(out)
    print(f"wrote {sys.argv[3]}: {len(out)} bytes (MAIN only, no panel), app {len(app)} -> lzss {clen}")
