#!/usr/bin/env python3
"""tools/extract.py - the build's only firmware input step.

Reads the two user-supplied Pioneer updates (not part of this repository):
    firmware/XDJ700.UPD    XDJ-700 v1.15
    firmware/XDJ1KMK2.UPD  XDJ-1000MK2 v1.45
checks their SHA-256, decodes the MAIN application of each (section 0: Motorola S-records; at flash offset 0x40000 a
u32 LE length + Okumura LZSS stream, ring fill 0x20) and checks the decoded apps' SHA-256. Writes
    firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin
    firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin
    firmware/extracted/ruby_3band_app.bin   (the XDJ-1000MK2 app with the six 3BAND button images of Ruby's XDJ-1000MK2
                                             mod written over images 0x585..0x58a, from
                                             XDJ700 Shortcut Screen + Matching/data/ruby_3band.bin - see THIRD_PARTY)
usage: extract.py [repo root]   (default: the folder above tools/; env XDJ_FW_DIR overrides the firmware/ folder)
Nothing is written unless every hash matches."""
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lzss

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(HERE)
FW = os.environ.get('XDJ_FW_DIR', os.path.join(ROOT, 'firmware'))
INPUTS = {   # name: (UPD file, UPD sha256, MAIN app sha256, output folder)
    '700': ('XDJ700.UPD', '73edec98', '1875381b', 'XDJ700_fw_extracted'),
    'mk2': ('XDJ1KMK2.UPD', '6fd2a500', '46aaaed9', 'XDJ1KMK2_fw_extracted'),
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main_app(upd):
    """the MAIN application of a .UPD: section 0's S-records -> flash image -> LZSS blob at 0x40000"""
    pos, sizes = 0, []
    while True:
        nl = upd.index(b'\r\n', pos)
        tok = upd[pos:nl]
        if not tok.isdigit():
            break
        sizes.append(int(tok)); pos = nl + 2
    sec = upd[pos:pos + sizes[0]]
    assert b'MAINVer' in sec[:32], 'section 0 is not MAIN'
    flash = bytearray()
    for line in sec[32:].split(b'\r\n'):
        if len(line) < 4 or line[:1] != b'S' or line[1:2] not in b'123':
            continue
        al = {b'1': 2, b'2': 3, b'3': 4}[line[1:2]]
        rec = bytes.fromhex(line[2:].decode())
        assert (sum(rec[:-1]) + rec[-1]) & 0xff == 0xff, 'S-record checksum'
        addr = int.from_bytes(rec[1:1 + al], 'big'); data = rec[1 + al:-1]
        if len(flash) < addr + len(data):
            flash.extend(b'\xff' * (addr + len(data) - len(flash)))
        flash[addr:addr + len(data)] = data
    clen = struct.unpack_from('<I', flash, 0x40000)[0]
    return bytes(lzss.decode(bytes(flash[0x40004:0x40004 + clen]), 0x20))


def main():
    apps, err = {}, []
    for k, (fn, hu, ha, _) in INPUTS.items():
        p = os.path.join(FW, fn)
        if not os.path.exists(p):
            err.append(f'missing {p}'); continue
        u = open(p, 'rb').read()
        if not sha(u).startswith(hu):
            err.append(f'{fn}: sha256 {sha(u)[:16]}.. is not the expected {hu}.. (wrong version?)'); continue
        a = main_app(u)
        if not sha(a).startswith(ha):
            err.append(f'{fn}: decoded MAIN app sha256 {sha(a)[:16]}.. is not {ha}..'); continue
        apps[k] = a
        print(f'{fn}: sha256 {sha(u)} OK, MAIN app {len(a)} B sha256 {sha(a)} OK')
    if err:
        sys.exit('extract.py: ' + '; '.join(err))
    for k, (_, _, _, d) in INPUTS.items():
        os.makedirs(os.path.join(FW, 'extracted', d), exist_ok=True)
        open(os.path.join(FW, 'extracted', d, 'MAIN_app_0xA8000000.bin'), 'wb').write(apps[k])
    rb = open(os.path.join(ROOT, 'Firmware Mods', 'XDJ-700', 'XDJ700 Shortcut Screen + Matching', 'data', 'ruby_3band.bin'),
              'rb').read()
    assert rb[:8] == b'RUBY3BND'
    ruby, at = bytearray(apps['mk2']), 10
    for _ in range(struct.unpack_from('<H', rb, 8)[0]):
        i, o = struct.unpack_from('<HI', rb, at); at += 6
        ruby[o:o + 72 * 53 * 2] = rb[at:at + 72 * 53 * 2]; at += 72 * 53 * 2
    open(os.path.join(FW, 'extracted', 'ruby_3band_app.bin'), 'wb').write(ruby)
    print('extracted to', os.path.join(FW, 'extracted'))


if __name__ == '__main__':
    main()
