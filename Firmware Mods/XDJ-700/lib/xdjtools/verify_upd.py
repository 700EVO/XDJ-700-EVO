#!/usr/bin/env python3
"""Independent check of a rebuilt XDJ-700 update.
usage: verify_upd.py <original.UPD> <modified XDJ700M.UPD> <expected_app.bin> <lzss.py dir>

The modified file must be main-only (XDJ700M.UPD: the MAIN section alone, which the updater reads as one section
starting with "XDJ-700     MAIN"): a full update with a PANL section erases and reprograms the button panel's M16C,
which our mods never do. A full file is still checked, but fails.
Each project's src/verify_upd.py forwards here (same command line)."""
import sys, binascii, importlib.util
orig, mod, app = (open(p, 'rb').read() for p in sys.argv[1:4])
spec = importlib.util.spec_from_file_location('lzss', sys.argv[4] + '/lzss.py'); lz = importlib.util.module_from_spec(spec); spec.loader.exec_module(lz)
ok = True
def chk(c, m):
    global ok
    print(('  ok   ' if c else '  FAIL ') + m); ok &= bool(c)
def sections(d):
    pos, sizes = 0, []
    while True:
        nl = d.index(b'\r\n', pos); tok = d[pos:nl]
        if not tok.isdigit(): break
        sizes.append(int(tok)); pos = nl + 2
    out = []
    for s in sizes: out.append(d[pos:pos + s]); pos += s
    assert pos == len(d)
    return out
so = sections(orig)
chk(len(so) == 2, "original: two sections (MAIN, PANL)")
if mod.startswith(b'XDJ-700     MAIN'):
    sm = [mod]
    chk(b'XDJ-700     PANL' not in mod, "main only (XDJ700M.UPD): one MAIN section, no PANL - the button panel is not written")
else:
    sm = sections(mod)
    chk(False, f"main only: this file has {len(sm)} sections incl. PANL - a full update rewrites the button panel")
chk(sm[0][:32] == so[0][:32], f"MAIN header unchanged: {sm[0][:32]!r}")
for name, sec in (('orig', so[0]), ('mod', sm[0])):
    chk(binascii.crc_hqx(sec[:-2], 0) == int.from_bytes(sec[-2:], 'little'), f"{name} MAIN CRC-16/XMODEM valid")
def records(sec):
    mem, recs = {}, []
    for ln in sec[32:-2].split(b'\r\n'):
        if not ln: continue
        raw = bytes.fromhex(ln[2:].decode())
        assert raw[0] == len(raw) - 1 and (sum(raw) & 0xff) == 0xff, ln
        recs.append(ln)
        if ln[:2] == b'S2':
            a = int.from_bytes(raw[1:4], 'big'); mem[a] = raw[4:-1]
    return mem, recs
mo, ro = records(so[0]); mm, rm = records(sm[0])
chk(True, f"all S-record checksums valid ({len(ro)} orig, {len(rm)} mod records)")
chk(ro[0] == rm[0] and ro[-1] == rm[-1], "S0 and S7 records unchanged")
low_o = {a: v for a, v in mo.items() if a < 0x40000}; low_m = {a: v for a, v in mm.items() if a < 0x40000}
chk(low_o == low_m, f"boot/updater records below 0x40000 unchanged ({len(low_o)} records)")
def flat(mem):
    addrs = sorted(a for a in mem if a >= 0x40000); lo = addrs[0]; hi = addrs[-1] + len(mem[addrs[-1]])
    b = bytearray(b'\xff' * (hi - lo))
    for a in addrs: b[a - lo:a - lo + len(mem[a])] = mem[a]
    return lo, b
lo, blob = flat(mm)
clen = int.from_bytes(blob[:4], 'little')
stream = blob[4:4 + clen]
s16 = int.from_bytes(blob[4 + clen:6 + clen], 'little')
chk(lo == 0x40000, "app blob starts at flash 0x40000")
chk(s16 == (sum(blob[:4 + clen]) & 0xffff), "blob 16-bit sum valid")
end = 0x40000 + 6 + clen
print(f"  blob: {clen} bytes compressed, flash 0x40000-{end:#x} (orig end {0x40000 + 6 + int.from_bytes(flat(mo)[1][:4],'little'):#x}), free to 0x7E0000: {0x7e0000 - end} bytes")
chk(end <= 0x7e0000, "blob ends at or below 0x7E0000 (the updater writes sectors 4..125 only; 126.. are data)")
out = lz.decode(bytes(stream))
chk(bytes(out) == app, f"decompressed app ({len(out)} bytes) equals the patched image")
print("RESULT:", "UPD OK" if ok else "UPD CHECK FAILED")
sys.exit(0 if ok else 1)
