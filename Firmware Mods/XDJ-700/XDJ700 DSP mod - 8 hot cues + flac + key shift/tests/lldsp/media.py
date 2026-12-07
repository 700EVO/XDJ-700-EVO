#!/usr/bin/env python3
"""media.py - test media for the lossless module (host test run_host_test.py, verify_lldsp.py): FLAC and ALAC files
encoded by afconvert (Apple's encoders) from signals written here, plus verbatim FLACs written here (1152 / 4608
blocks); the source WAV of each is its reference (lossless).  ALAC also as the stream the main CPU sends the DSP:
the 'alac' atom (the request's cookie) and the packets, each behind the MK2 MP4 reader's 7-byte header
(FF F0, rate index << 4 | channels, length incl. the header, big endian).

make(cache) -> [dict(name, kind 'flac' | 'alac', path, ref (wav path), rate, ch, bits, [cookie, stream, packets])]"""
import math, os, random, struct, subprocess, sys, wave, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SPECS = (('a16_44_st', 44100, 2, 16, 1.2), ('a24_48_st', 48000, 2, 24, 1.0),
         ('a16_48_mono', 48000, 1, 16, 0.8), ('a24_44_mono', 44100, 1, 24, 0.8))


def signal(n, rate, ch, bits, seed):
    """music-like: a few sines, a slow sweep and noise; 24-bit gets low-level detail"""
    rnd = random.Random(seed)
    amp = (1 << (bits - 1)) - 1
    out = []
    for c in range(ch):
        f1, f2 = 110.0 * (1 + c), 440.0 * (1 + 0.5 * c)
        x = []
        for i in range(n):
            t = i / rate
            v = 0.35 * math.sin(2 * math.pi * f1 * t) + 0.25 * math.sin(2 * math.pi * (f2 + 200 * t) * t) \
                + 0.08 * (rnd.random() - 0.5)
            x.append(max(-amp, min(amp, int(v * amp))))
        out.append(x)
    return out


def write_wav(path, chans, rate, bits):
    n, ch = len(chans[0]), len(chans)
    bw = bits // 8
    body = bytearray()
    for i in range(n):
        for c in range(ch):
            body += (chans[c][i] & ((1 << bits) - 1)).to_bytes(bw, 'little')
    with wave.open(path, 'wb') as w:
        w.setnchannels(ch); w.setsampwidth(bw); w.setframerate(rate); w.writeframes(bytes(body))


class Bits:
    def __init__(self):
        self.b, self.acc, self.n = bytearray(), 0, 0

    def put(self, v, n):
        for i in range(n - 1, -1, -1):
            self.acc = (self.acc << 1) | ((v >> i) & 1)
            self.n += 1
            if self.n == 8:
                self.b.append(self.acc); self.acc = self.n = 0

    def align(self):
        while self.n:
            self.put(0, 1)


def crc8(d):
    c = 0
    for x in d:
        c ^= x
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xff if c & 0x80 else (c << 1) & 0xff
    return c


def crc16(d):
    c = 0
    for x in d:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x8005) & 0xffff if c & 0x8000 else (c << 1) & 0xffff
    return c


def utf8(v):
    if v < 0x80:
        return bytes([v])
    if v < 0x800:
        return bytes([0xc0 | (v >> 6), 0x80 | (v & 0x3f)])
    return bytes([0xe0 | (v >> 12), 0x80 | ((v >> 6) & 0x3f), 0x80 | (v & 0x3f)])


def verbatim_flac(chans, rate, bps, bs):
    """verbatim subframes, fixed block size bs (cpudec's verify_cpudec.flac_file)"""
    total = len(chans[0])
    frames = (total + bs - 1) // bs
    si = Bits()
    si.put(bs, 16); si.put(bs, 16); si.put(0, 24); si.put(0, 24)
    si.put(rate, 20); si.put(len(chans) - 1, 3); si.put(bps - 1, 5); si.put(total, 36); si.put(0, 64); si.put(0, 64)
    out = bytearray(b'fLaC') + bytes([0x80, 0, 0, 34]) + si.b
    for f in range(frames):
        n = min(bs, total - f * bs)
        h = bytearray([0xff, 0xf8])
        code = {4096: 12, 1152: 3, 4608: 5}[bs] if n == bs else 7
        h.append((code << 4) | {44100: 9, 48000: 10}[rate])
        h.append(((len(chans) - 1) << 4) | ({16: 4, 24: 6}[bps] << 1))
        h += utf8(f)
        if code == 7:
            h += struct.pack('>H', n - 1)
        h.append(crc8(h))
        w = Bits()
        for ch in chans:
            w.put(0x02, 8)
            for i in range(f * bs, f * bs + n):
                w.put(ch[i] & ((1 << bps) - 1), bps)
        w.align()
        fr = h + w.b
        out += fr + struct.pack('>H', crc16(fr))
    return bytes(out)


def alac_track(d):
    """an .m4a's first ALAC track -> (the 'alac' atom, frame length, [packet bytes])"""
    def boxes(a, b):
        while a + 8 <= b:
            n, t = struct.unpack_from('>I4s', d, a)
            if n < 8 or a + n > b:
                return
            yield t, a + 8, a + n
            a += n

    def find(a, b, path):
        for t, x, y in boxes(a, b):
            if t == path[0]:
                return (x, y) if len(path) == 1 else find(x, y, path[1:])
    st = find(0, len(d), [b'moov', b'trak', b'mdia', b'minf', b'stbl'])
    sd = find(*st, [b'stsd'])
    atom = d[sd[0] + 8 + 36:sd[0] + 8 + 36 + 36]
    assert atom[4:8] == b'alac', 'ALAC sample entry atom'
    flen = struct.unpack_from('>I', atom, 12)[0]
    sz = find(*st, [b'stsz']); co = find(*st, [b'stco']); sc = find(*st, [b'stsc'])
    fixed, n = struct.unpack_from('>II', d, sz[0] + 4)
    sizes = [fixed] * n if fixed else list(struct.unpack_from('>%dI' % n, d, sz[0] + 12))
    offs = list(struct.unpack_from('>%dI' % struct.unpack_from('>I', d, co[0] + 4)[0], d, co[0] + 8))
    runs = [struct.unpack_from('>III', d, sc[0] + 8 + 12 * i) for i in range(struct.unpack_from('>I', d, sc[0] + 4)[0])]
    pk, k = [], 0
    for ci, off in enumerate(offs):
        per = [r[1] for r in runs if r[0] <= ci + 1][-1]
        for _ in range(per):
            if k < n:
                pk.append(d[off:off + sizes[k]]); off += sizes[k]; k += 1
    return atom, flen, pk


RATE_INDEX = {96000: 0, 88200: 1, 64000: 2, 48000: 3, 44100: 4, 32000: 5}


def alac_stream(packets, rate, ch):
    out = bytearray()
    for p in packets:
        out += bytes([0xff, 0xf0, (RATE_INDEX.get(rate, 15) << 4) | ch]) + struct.pack('>I', len(p) + 7) + p
    return bytes(out)


def make(cache):
    os.makedirs(cache, exist_ok=True)
    out = []
    for name, rate, ch, bits, secs in SPECS:
        wv = os.path.join(cache, name + '.wav')
        if not os.path.exists(wv):
            write_wav(wv, signal(int(rate * secs), rate, ch, bits, zlib.crc32(name.encode())), rate, bits)
        for kind, fmt, ext in (('flac', 'flac', '.flac'), ('alac', 'm4af', '.m4a')):
            p = os.path.join(cache, name + ext)
            if not os.path.exists(p):
                r = subprocess.run(['afconvert', '-f', fmt, '-d', kind, wv, p], capture_output=True, text=True)
                if r.returncode or not os.path.exists(p):
                    raise SystemExit('afconvert %s %s: %s' % (kind, name, r.stderr.strip()))
            m = dict(name=name + ('' if kind == 'flac' else ' alac'), kind=kind, path=p, ref=wv, rate=rate, ch=ch, bits=bits)
            if kind == 'alac':
                atom, flen, pk = alac_track(open(p, 'rb').read())
                m['cookie'] = os.path.join(cache, name + '.cookie')
                m['stream'] = os.path.join(cache, name + '.alacstream')
                m['packets'] = len(pk)
                open(m['cookie'], 'wb').write(atom)
                open(m['stream'], 'wb').write(alac_stream(pk, rate, ch))
            out.append(m)
    sig = lambda n, a, k: [int(a * ((i * k) % 997 - 498) / 498) for i in range(n)]
    for name, rate, bits, bs, chans in (
            ('verbatim16_44_st_1152', 44100, 16, 1152, [sig(1152 * 5 + 77, 30000, 7), sig(1152 * 5 + 77, -20000, 13)]),
            ('verbatim24_48_st_4608', 48000, 24, 4608, [sig(4608 * 2 + 500, 8000000, 5), sig(4608 * 2 + 500, -7000000, 11)])):
        p, wv = os.path.join(cache, name + '.flac'), os.path.join(cache, name + '.wav')
        if not os.path.exists(p):
            open(p, 'wb').write(verbatim_flac(chans, rate, bits, bs))
            write_wav(wv, chans, rate, bits)
        out.append(dict(name=name, kind='flac', path=p, ref=wv, rate=rate, ch=2, bits=bits))
    return out


if __name__ == '__main__':
    for m in make(sys.argv[1]):
        print(m)
