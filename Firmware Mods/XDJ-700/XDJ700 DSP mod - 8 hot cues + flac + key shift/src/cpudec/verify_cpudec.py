#!/usr/bin/env python3
"""verify_cpudec.py <route B nocd app.bin> <out app.bin> [file ...] : checks build_cpudec.py's output, in the
mode it was built in (the .syms.json's 'lossless': CPUDEC_LOSSLESS=1 = FLAC / ALAC too, else 24-bit PCM only).

1. Only these differ from the input: the engine's 29 vfs literal words (-> entry.S), the appended code and, lossless
   only, the deck poster's word (-> e_msgcp) and the 10-byte head over the stream-open switch (-> e_type); the DSP
   program, the safety net and everything else are the input's bytes.
2. The appended code is byte for byte a fresh build of the sources (in that mode), whose assembly has no FPU / FPSCR
   instruction.
3. On the SH-4 interpreter (Tweaks sh4emu.py) with the 700's vfs and OS calls stubbed over a file in memory:
   - both modes: 24-bit WAV / AIFF files this script writes (PCM and WAVE_FORMAT_EXTENSIBLE, AIFF and AIFC 'NONE' /
     'twos' / 'in24' / 'sowt' (little-endian; the engine takes all four), stereo /
     mono, 44.1 / 48 kHz, odd chunks before the samples) read as the same container at 16 bit (an AIF source: a plain
     AIFF; the header, vf_to16's samples, sequential and random reads, the end of file); a 16-bit WAV and AIFF pass
     through untouched;
   - PCM only: a FLAC file is refused (fopen 0, errno -5; refusals below);
   - lossless, e_type: a FLAC (5) request leaves as AIFF (12), every other type (ALAC 6 too) unchanged; the moved instructions'
     (r6, r2 = 0xfc, r14, r12) and the return to 0x0801dd0c;
   - c_msgcp: a FLAC load message (cmd 2, file type 5) gets type 12; +0x4c (the list position = TRACK no.) is never
     changed (it is not a codec word), others only msg_copy's;
   - an .m4a named on the command line passes through untouched, an ALAC one is refused;
   - route B lossless: an ALAC .m4a (moov first / last, every slot taken, no OS pool) is refused at the
     open (fopen 0, errno -5, counted alac) unless the last load message was an ALAC track (vf_alac_load, set by c_msgcp
     for cmd 2 only: then it passes, counted alac_load, and its parse gives E-8305): an ALAC next list track is
     no neighbour, not a failed load; AAC .m4a and a broken MP4 pass raw; PCM only: an .m4a passes raw;
   - c_fopen / c_fread / c_fseek / c_ftell / c_feof / c_flen / c_fclose on FLAC files this script writes (verbatim
     subframes: 16-bit 48 kHz stereo, 24-bit 44.1 kHz stereo, 16-bit mono, a short last block): the AIFF header, the
     samples (24 bit through vf_to16's formula, recomputed here), sequential and random reads, the end of file
     (errno -14), a non-FLAC file passing through untouched;
   - each file named on the command line (FLAC lossless only; 24-bit WAV / AIFF): its virtual file against the host
     decoder (tests/cpudec, --dump) when that binary exists, else only that it decodes;
   - refusals (MultiRig: a handle per open, the real fclose recorded): a file this stage
     would make virtual (24-bit WAV / AIFF; lossless also FLAC) never reaches the engine raw - with all VF_SLOTS slots
     open, with the arena full (malloc until 0) and with no OS pool (acre_mpf fails) its fopen returns 0 with errno -5
     and the real file closed again with its record, counted (vf_st failed + slot_full / nomem); 16-bit WAV / MP3 (and
     PCM only, FLAC) pass raw; inuse / inuse_peak; a closed slot and freed memory are used again, all closed = arena 0;
     a stale slot on a handle the vfs hands out again is dropped (cd_stat[4]); the PCM verdicts follow route B's own
     WAV / AIF parsers: what they reject passes raw (6 channels, 32-bit integer, 24-in-32 and
     unconverted EXTENSIBLE, rate 0 / 96 kHz, 20-bit WAV / AIFF, 18-bit AIFC, AIF 88.2 kHz / COMM 24 in an AIFF / AIFC
     fl32, 8-bit, float, a fmt / COMM cut off by the end of the file; 16-bit AIFC sowt / twos, 24-bit sowt at 96 kHz),
     a 24-bit file they would stream raw that is not converted fails (wide: align != ch * 3, 0 channels, no / empty
     data, cut off before the samples, 0 frames, an AIFC sowt with 0 frames); a 24-bit AIFC sowt / in24 / twos is
     virtual (and refused like any other with every slot taken / no OS pool); vfs read errors fail (io_err: the magic, the chunk walk, lossless FLAC STREAMINFO and first
     frame); PCM only: a FLAC fails (nodec); lossless: the backward search window = STREAMINFO's max frame + 64, not
     64 KB (reverse reads equal), and the arena's free space stepped 0..152 KB: every FLAC open fails (nomem) or its
     first read works (libFLAC's output buffers come with the first frame, decoded at the open).
Exit status 1 on any failure."""
import os, sys, json, struct, random, subprocess, re, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '../../../XDJ700 Tweaks/src'))
from sh4emu import CPU, EmuError
import build_cpudec as bc


def msgcp_msg(cmd, pos, typ):
    """ a 0x70-byte deck -> engine message for the c_msgcp cases: cmd at +8, type at +0x3c, the list
    position (TRACK no.) at +0x4c; the other bytes a pattern, except +0x24 (subcommand) and +0x40 (QUANTIZE bits), left 0
    so the transplant's msg_copy has nothing to translate"""
    msg = bytearray((0x31 + 7 * i) & 0xff for i in range(0x70))
    for off, v in ((8, cmd), (0x24, 0), (0x3c, typ), (0x40, 0), (0x4c, pos)):
        struct.pack_into('<I', msg, off, v)
    return msg


def msgcp_rest(out, msg):
    """the offsets of the bytes c_msgcp changed besides the type word +0x3c (must be none)"""
    return [hex(i) for i in range(0x70) if not 0x3c <= i < 0x40 and out[i] != msg[i]]

B = 0x08000000
fails = 0


def check(c, msg):
    global fails
    if not c:
        fails += 1
        print('  FAIL', msg)


# ------------------------------------------------------------------ a verbatim FLAC writer
class Bits:
    def __init__(s): s.b = bytearray(); s.acc = 0; s.n = 0

    def put(s, v, n):
        for i in range(n - 1, -1, -1):
            s.acc = (s.acc << 1) | ((v >> i) & 1); s.n += 1
            if s.n == 8:
                s.b.append(s.acc); s.acc = 0; s.n = 0

    def align(s):
        while s.n:
            s.put(0, 1)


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


def utf8(n):
    if n < 0x80: return bytes([n])
    out, k = [], 0
    while True:
        out.insert(0, 0x80 | (n & 0x3f)); n >>= 6; k += 1
        if n < (1 << (6 - k)):
            return bytes([((0xff << (7 - k)) & 0xff) | n] + out)


def flac_file(chans, rate, bps, bs, frames):
    """chans: list of per-channel sample lists (same length); verbatim subframes, fixed block size bs"""
    total = len(chans[0])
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
            w.put(0x02, 8)                       # verbatim, no wasted bits
            for i in range(f * bs, f * bs + n):
                w.put(ch[i] & ((1 << bps) - 1), bps)
        w.align()
        fr = h + w.b
        out += fr + struct.pack('>H', crc16(fr))
    return bytes(out)


def to16(s, frame, ch):                          # vfile.c vf_to16
    x = (frame * 0x9e3779b1 + ch * 0x85ebca77) & 0xffffffff
    x ^= x >> 15; x = (x * 0x2c1b3c6d) & 0xffffffff; x ^= x >> 12
    d = (x & 0xff) - ((x >> 8) & 0xff)
    s = (s + d + 128) >> 8
    return max(-32768, min(32767, s))


def expect_aiff(chans, rate, bps):
    total, nch = len(chans[0]), len(chans)
    data = bytearray()
    for i in range(total):
        for c in range(nch):
            s = chans[c][i] if bps == 16 else to16(chans[c][i], i, c)
            data += struct.pack('>h', s)
    e = 0
    while rate >> (e + 1): e += 1
    pad = len(data) & 1
    size = 54 + len(data) + pad
    hdr = (b'FORM' + struct.pack('>I', size - 8) + b'AIFFCOMM' + struct.pack('>IHIH', 18, nch, total, 16)
           + struct.pack('>HII', 16383 + e, rate << (31 - e), 0) + b'SSND' + struct.pack('>III', 8 + len(data), 0, 0))
    return hdr + bytes(data) + bytes(pad)


def ext80(rate):
    e = 0
    while rate >> (e + 1): e += 1
    return struct.pack('>HII', 16383 + e, rate << (31 - e), 0)


def frames24(chans, be):
    out = bytearray()
    for i in range(len(chans[0])):
        for ch in chans:
            b = struct.pack('<i', ch[i])[:3]
            out += b[::-1] if be else b
    return bytes(out)


def chunk(tag, body, be):
    return tag + struct.pack('>I' if be else '<I', len(body)) + body + bytes(len(body) & 1)


def wav24(chans, rate, ext=False, extra=b''):
    nch = len(chans)
    fmt = struct.pack('<HHIIHH', 0xfffe if ext else 1, nch, rate, rate * nch * 3, nch * 3, 24)
    if ext:                                        # WAVE_FORMAT_EXTENSIBLE, KSDATAFORMAT_SUBTYPE_PCM
        fmt += struct.pack('<HHI', 22, 24, 3 if nch == 2 else 4) + bytes.fromhex('0100000000001000800000aa00389b71')
    body = b'WAVE' + chunk(b'fmt ', fmt, False) + extra + chunk(b'data', frames24(chans, False), False)
    return b'RIFF' + struct.pack('<I', len(body)) + body


AIFC_NAME = {b'NONE': b'not compressed', b'twos': b'big-endian', b'in24': b'24-bit integer', b'sowt': b'little-endian'}


def aiff24(chans, rate, aifc=False, extra=b'', comp=b'NONE'):
    """a 24-bit AIFF, or (aifc) an AIFC with that compression type and its Pascal-string name (Apple's layout); 'sowt':
    little-endian samples (converted like NONE / twos / in24, as the engine's parser takes all four)"""
    assert comp in AIFC_NAME and (aifc or comp == b'NONE')
    comm = struct.pack('>HIH', len(chans), len(chans[0]), 24) + ext80(rate)
    if aifc:
        name = AIFC_NAME[comp]
        comm += comp + bytes([len(name)]) + name + bytes(1 - len(name) % 2)
    body = (b'AIFC' + chunk(b'FVER', struct.pack('>I', 0xa2805140), True) if aifc else b'AIFF') + chunk(b'COMM', comm, True)
    body += extra + chunk(b'SSND', struct.pack('>II', 0, 0) + frames24(chans, comp != b'sowt'), True)
    return b'FORM' + struct.pack('>I', len(body)) + body


def pcm16(chans, rate, wav):
    d = b''.join(struct.pack('<h' if wav else '>h', ch[i]) for i in range(len(chans[0])) for ch in chans)
    if wav:
        fmt = struct.pack('<HHIIHH', 1, len(chans), rate, rate * len(chans) * 2, len(chans) * 2, 16)
        body = b'WAVE' + chunk(b'fmt ', fmt, False) + chunk(b'data', d, False)
        return b'RIFF' + struct.pack('<I', len(body)) + body
    comm = struct.pack('>HIH', len(chans), len(chans[0]), 16) + ext80(rate)
    body = b'AIFF' + chunk(b'COMM', comm, True) + chunk(b'SSND', bytes(8) + d, True)
    return b'FORM' + struct.pack('>I', len(body)) + body


def expect_wav(chans, rate):
    total, nch = len(chans[0]), len(chans)
    data = b''.join(struct.pack('<h', to16(chans[c][i], i, c)) for i in range(total) for c in range(nch))
    return (b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' +
            struct.pack('<IHHIIHH', 16, 1, nch, rate, rate * nch * 2, nch * 2, 16) + b'data' + struct.pack('<I', len(data))
            + data)


# ------------------------------------------------------------------ the interpreter rig
class Q(list):
    def append(self, x): pass


class CPU2(CPU):
    def exec(self, op, pc, in_delay=False):
        n = (op >> 8) & 15
        if op & 0xf0ff == 0x401b:                       # tas.b @Rn
            v = self.read(self.r[n], 1); self.T = int(v == 0); self.write(self.r[n], 1, v | 0x80); return pc + 2, None
        if op == 0x0028:                                # clrmac
            self.macl = self.mach = 0; return pc + 2, None
        if op & 0xf0ff == 0x406a:                       # lds rn -> fpscr (e_dtype moves the deck's own one)
            self.fpscr = self.r[n]; return pc + 2, None
        return CPU.exec(self, op, pc, in_delay)


class Rig:
    FH = 0x0a4fedec

    def __init__(s, app, cs):
        img = bytearray(open(app, 'rb').read())
        s.pool = (B + len(img) + 0xfff) & ~0xfff
        img += bytes(s.pool - B - len(img) + 0x120000 + 0x80000)
        s.buf = s.pool + 0x120000                         # host buffer (0x40000) + a stack (0x40000) in the image
        s.top = s.buf + 0x80000
        s.cs = cs
        s.c = CPU2(img); s.c.trace = Q(); s.c.writes = Q()
        s.errno = []
        stubs = {0x08de4aa0: s.fopen, 0x08ddfc96: s.fread, 0x08de00d6: s.fseek, 0x08de0e7a: s.flen,
                 0x08de0364: s.ftell, 0x08de0510: s.feof, 0x08ddf992: s.fclose, 0x08c65860: s.seterr,
                 0x08e02bc0: lambda c: s.ret(c, 1), 0x08e02ff8: s.getmpf}
        for a, f in stubs.items():
            s.c.stubs[a & 0x1fffffff] = f
        s.real = {}

    def ret(s, c, v): c.r[0] = v & 0xffffffff
    def seterr(s, c): s.errno.append(struct.unpack('<i', struct.pack('<I', c.r[4]))[0])
    def getmpf(s, c): c.poke32(c.r[5], s.pool); s.ret(c, 0)

    def fopen(s, c):
        s.real[s.FH] = [s.data, 0]; s.ret(c, s.FH)

    def fread(s, c):
        buf, size, n, f = c.r[4], c.r[5], c.r[6], c.r[7]
        d, p = s.real[f]
        chunk = d[p:p + size * n]
        c.img[buf - B:buf - B + len(chunk)] = chunk
        s.real[f][1] = p + len(chunk); s.ret(c, len(chunk) // size if size else 0)

    def fseek(s, c):
        f, off, wh = c.r[4], struct.unpack('<i', struct.pack('<I', c.r[5]))[0], c.r[6] & 0xff
        d, p = s.real[f]
        s.real[f][1] = off if wh == 0 else p + off if wh == 1 else len(d) + off; s.ret(c, 0)

    def flen(s, c): c.poke32(c.r[5], len(s.real[c.r[4]][0])); s.ret(c, 0)
    def ftell(s, c): s.ret(c, s.real[c.r[4]][1])
    def feof(s, c): s.ret(c, int(s.real[c.r[4]][1] >= len(s.real[c.r[4]][0])))
    def fclose(s, c): s.real.pop(c.r[4], None); s.ret(c, 0)

    def call(s, name, args, stack=()):
        c = s.c
        c.r[15] = s.top - 256
        for i, w in enumerate(stack):
            c.poke32(c.r[15] + 4 * i, w)
        return c.call(s.cs[name], args, max_steps=400_000_000)

    def read(s, f, n):
        r = s.call('e_fread', (s.buf, 1, n, f), (0x08bf0198,))
        return bytes(s.c.img[s.buf - B:s.buf - B + r]) if r <= 0x40000 else None, r

    def open(s, data):
        s.data = data
        return s.call('e_fopen', (0x08bed7c4, 0x08bed764, 5, 0x00020300), (0x00020300, 0xf4f))


def run_file(rig, data, want, label, rnd):
    f = rig.open(data)
    check(f == Rig.FH, '%s: fopen -> %#x' % (label, f))
    if not f:
        return b'', 0                                     # (refused: nothing to read; counted above)
    n = rig.call('e_flen', (f, rig.buf, 0x08bf0198))
    ln = rig.c.peek32(rig.buf)
    if want is not None:
        check(n == 0 and ln == len(want), '%s: filelen %d (want %d)' % (label, ln, len(want)))
    got, pos, steps = b'', 0, 0
    while True:
        d, r = rig.read(f, 0x2800)
        steps += rig.c.steps
        if r <= 0:
            break
        got += d
        if want is None and len(got) >= 0x10000:
            break
    if want is not None:
        check(got == want, '%s: sequential read differs (%d / %d bytes)' % (label, len(got), len(want)))
        check(rig.errno[-1:] == [-14], '%s: errno at the end %s' % (label, rig.errno[-3:]))
        check(rig.call('e_feof', (f, 0x08bf0198)) == 1, '%s: feof at the end' % label)
        for _ in range(12):
            q = rnd.randrange(0, len(want)); k = rnd.randrange(1, 0x3000)
            rig.call('e_fseek', (f, q, 0, 0x08bf0198))
            check(rig.call('e_ftell', (f, 0x08bf0198)) == q, '%s: ftell after fseek %d' % (label, q))
            d, r = rig.read(f, k)
            check(d == want[q:q + k], '%s: random read %d+%d' % (label, q, k))
    rig.call('e_fclose', (f, 0))
    return got, steps


# ------------------------------------------------------------------ refusals
REF = 0x08bed7c4                                          # the reference record Rig.open passes (fopen's first argument)


def vfile_h():
    """VF_SLOTS and the vf_stats word names from vfile.h (the layout the interpreter reads)"""
    h = open(os.path.join(HERE, 'vfile.h')).read()
    slots = int(re.search(r'#define VF_SLOTS (\d+)', h).group(1))
    body = re.sub(r'/\*.*?\*/', '', re.search(r'typedef struct vf_stats \{(.*?)\} vf_stats;', h, re.S).group(1), flags=re.S)
    names = [n.strip() for decl in body.split(';') if decl.strip() for n in decl.replace('uint32_t', '').split(',')]
    return slots, {n: i for i, n in enumerate(names)}


VF_SLOTS, VF_ST = vfile_h()


class MultiRig(Rig):
    """the rig with a handle per open (the vfs hands out distinct handles; `recycle` = the next open gets that one,
    as the vfs does with a closed handle), the real fclose calls recorded (f, x), pool_ok False = acre_mpf fails, and
    fail_at = a byte offset from which the real fread fails (returns 0, as the 700's vfs does on an error; a read across
    it returns the bytes before it)"""
    def __init__(s, app, cs, pool_ok=True):
        Rig.__init__(s, app, cs)
        s.n = 0; s.recycle = None; s.closed = []; s.fail_at = None
        if not pool_ok:
            s.c.stubs[0x08e02bc0 & 0x1fffffff] = lambda c: s.ret(c, 0xffffffff)
        s.c.stubs[0x08ddf992 & 0x1fffffff] = s.fclose_rec

    def fread(s, c):
        if s.fail_at is not None:
            p, size = s.real[c.r[7]][1], max(c.r[5], 1)
            if p >= s.fail_at:
                return s.ret(c, 0)
            if p + size * c.r[6] > s.fail_at:
                c.r[6] = (s.fail_at - p) // size
        Rig.fread(s, c)

    def fopen(s, c):
        if s.recycle:
            h, s.recycle = s.recycle, None
        else:
            s.n += 1; h = s.FH + 0x2000 * s.n
        s.real[h] = [s.data, 0]; s.ret(c, h)

    def fclose_rec(s, c):
        s.closed.append((c.r[4], c.r[5])); s.real.pop(c.r[4], None); s.ret(c, 0)

    def st(s, k): return s.c.peek32(s.cs['vf_st'] + 4 * VF_ST[k])
    def cd(s, i): return s.c.peek32(s.cs['cd_stat'] + 4 * i)

    def opn(s, data):
        e0 = len(s.errno)
        f = s.open(data)
        return f, s.errno[e0:]

    def refused(s, data, label, why):
        """fopen fails (0, errno -5), the real file closed again with its record, failed and `why` counted"""
        nc, fl0, w0 = len(s.closed), s.st('failed'), s.st(why)
        f, err = s.opn(data)
        check(f == 0, '%s: fopen -> %#x, want 0 (refused)' % (label, f))
        check(err == [-5], '%s: errno %s, want [-5]' % (label, err))
        check(len(s.closed) == nc + 1 and s.closed[-1][1] == REF, '%s: the real file not closed with its record: %s'
              % (label, s.closed[nc:]))
        check(s.st('failed') == fl0 + 1 and s.st(why) == w0 + 1, '%s: failed %d -> %d, %s %d -> %d'
              % (label, fl0, s.st('failed'), why, w0, s.st(why)))

    def passes(s, data, label):
        f, err = s.opn(data)
        if not f:
            return check(False, '%s: refused (errno %s), want it passed through raw' % (label, err))
        d, r = s.read(f, 0x400)
        check(f != 0 and d == data[:0x400], '%s: not passed through raw' % label)
        s.call('e_fclose', (f, REF))

    def virtual(s, data, want, label):
        f, err = s.opn(data)
        if not f:
            check(False, '%s: refused (errno %s), want the virtual file' % (label, err))
            return f
        d, r = s.read(f, 0x400)
        check(f != 0 and d == want[:0x400], '%s: not the virtual file (%r)' % (label, d[:4] if d else d))
        return f


def wav_fmt(nch, bits, align, tag=1, frames=100, ext_sub=None, rate=44100):
    """a WAV with any fmt (ext_sub: WAVE_FORMAT_EXTENSIBLE with that subformat, 1 PCM / 3 float) and pattern data"""
    fmt = struct.pack('<HHIIHH', 0xfffe if ext_sub is not None else tag, nch, rate, rate * align, align, bits)
    if ext_sub is not None:
        fmt += struct.pack('<HHIH', 22, bits, 3, ext_sub) + bytes.fromhex('000000001000800000aa00389b71')
    body = b'WAVE' + chunk(b'fmt ', fmt, False) + chunk(b'data', (bytes(range(256)) * (frames * align // 256 + 1)), False)
    return b'RIFF' + struct.pack('<I', len(body)) + body


def aif_comm(nch, bits, rate=44100, comp=None, form=None, frames=100, comm_extra=b''):
    """an AIFF / AIFC with any COMM (comp: the AIFC compression type; form: the FORM type, default from comp) and pattern
    samples"""
    comm = struct.pack('>HIH', nch, frames, bits) + ext80(rate) + (comp + bytes([0, 0]) if comp else b'') + comm_extra
    form = form or (b'AIFC' if comp else b'AIFF')
    body = form + chunk(b'COMM', comm, True) + chunk(b'SSND', bytes(8) + bytes(range(256)) * (frames * nch * 3 // 256 + 1),
                                                     True)
    return b'FORM' + struct.pack('>I', len(body)) + body


def refusal_files():
    sig = lambda n, a, k: [int(a * ((i * k) % 997 - 498) / 498) for i in range(n)]
    st2 = lambda n, k: [sig(n, 8000000, k), sig(n, -7000000, k + 6)]
    fl = [sig(9000, 30000, 7), sig(9000, -20000, 13)]
    return dict(w24=wav24(st2(3000, 5), 44100), w24x=expect_wav(st2(3000, 5), 44100),
                a24=aiff24(st2(3000, 3), 48000), a24x=expect_aiff(st2(3000, 3), 48000, 24),
                s24=aiff24(st2(3000, 9), 44100, True, comp=b'sowt'), s24x=expect_aiff(st2(3000, 9), 44100, 24),
                w16=pcm16([sig(3000, 30000, 7)] * 2, 44100, True), mp3=b'ID3\x04' + bytes(5000),
                fl=flac_file(fl, 48000, 16, 4096, 3), flx=expect_aiff(fl, 48000, 16))


def refusal_cases(dst, cs, lossless, pass_flac=False):
    """route B: nothing this stage would make virtual, nor PCM wider than 16 bit, reaches the engine raw"""
    F = refusal_files()
    w24, a24, fl = F['w24'], F['a24'], F['fl']
    # 1. every slot taken: the next 24-bit WAV / AIFF (and lossless FLAC) open fails; 16-bit / MP3 pass; a close frees one
    kinds = [('24-bit WAV', w24, F['w24x']), ('24-bit AIFF', a24, F['a24x']), ('24-bit AIFC sowt', F['s24'], F['s24x'])] + \
        ([('FLAC', fl, F['flx'])] if lossless else [])
    for label, data, want in kinds:
        rig = MultiRig(dst, cs)
        hs = [rig.virtual(data, want, '%s #%d' % (label, i)) for i in range(VF_SLOTS)]
        check(rig.st('inuse') == VF_SLOTS and rig.st('inuse_peak') == VF_SLOTS,
              '%s: inuse %d peak %d' % (label, rig.st('inuse'), rig.st('inuse_peak')))
        rig.refused(data, '%s with every slot taken' % label, 'slot_full')
        rig.refused(w24 if data is not w24 else a24, '24-bit (the other container) with every slot taken', 'slot_full')
        if lossless and data is not fl:
            rig.refused(fl, 'FLAC with every slot taken', 'slot_full')
        rig.passes(F['w16'], '16-bit WAV with every slot taken')
        rig.passes(F['mp3'], 'MP3 with every slot taken')
        if pass_flac:                                 # (CPUDEC_PASS_FLAC: the engine's own FLAC code)
            rig.passes(fl, 'FLAC (PCM only, passed raw) with every slot taken')
        elif not lossless:
            rig.refused(fl, 'FLAC (PCM only) with every slot taken', 'nodec')
        rig.call('e_fclose', (hs[0], REF))
        check(rig.st('inuse') == VF_SLOTS - 1, '%s: inuse after a close %d' % (label, rig.st('inuse')))
        hs[0] = rig.virtual(data, want, '%s after a close' % label)
        for h in hs:
            rig.call('e_fclose', (h, REF))
        check(rig.st('inuse') == 0 and rig.c.peek32(cs['arena_used']) == 0, '%s: all closed: inuse %d arena %d'
              % (label, rig.st('inuse'), rig.c.peek32(cs['arena_used'])))
        print('refusal, %s: %d slots open, the next open fails (fopen 0, errno -5, the real file closed); 16-bit / MP3 '
              'pass; a closed slot is used again' % (label, VF_SLOTS))
    # 2. no memory: the arena taken by test blocks
    rig = MultiRig(dst, cs)
    rig.passes(F['w16'], '16-bit WAV (the pool is created)')
    blocks = []
    while True:
        p = rig.call('malloc', (0x8000,))
        if not p:
            break
        blocks.append(p)
    check(blocks, 'no arena block taken')
    rig.refused(w24, '24-bit WAV, arena full', 'nomem')
    if pass_flac:
        rig.passes(fl, 'FLAC (passed raw), arena full')
    else:
        rig.refused(fl, 'FLAC, arena full', 'nomem' if lossless else 'nodec')
    rig.passes(F['w16'], '16-bit WAV, arena full')
    for p in blocks:
        rig.call('free', (p,))
    rig.call('e_fclose', (rig.virtual(w24, F['w24x'], '24-bit WAV, the arena free again'), REF))
    print('refusal, no memory: 24-bit WAV%s fails, 16-bit passes; virtual again once memory is back'
          % (' / FLAC' if lossless else ''))
    # 3. no OS pool (acre_mpf fails): classified without memory
    rig = MultiRig(dst, cs, pool_ok=False)
    rig.refused(w24, '24-bit WAV, no OS pool', 'nomem')
    rig.refused(a24, '24-bit AIFF, no OS pool', 'nomem')
    rig.refused(F['s24'], '24-bit AIFC sowt, no OS pool', 'nomem')
    if pass_flac:
        rig.passes(fl, 'FLAC (passed raw), no OS pool')
    else:
        rig.refused(fl, 'FLAC, no OS pool', 'nomem' if lossless else 'nodec')
    rig.passes(F['w16'], '16-bit WAV, no OS pool')
    rig.passes(F['mp3'], 'MP3, no OS pool')
    check(rig.cd(0) == 1, 'pool failures counted %d (want 1)' % rig.cd(0))
    print('refusal, no OS pool: 24-bit WAV / AIFF / AIFC sowt%s fail, 16-bit / MP3 pass' % (' / FLAC' if lossless else ''))
    # 4. a stale slot: the vfs reuses a handle the engine never closed through us
    rig = MultiRig(dst, cs)
    f = rig.virtual(w24, F['w24x'], '24-bit WAV (left stale)')
    rig.recycle = f
    f2, _ = rig.opn(F['w16'])
    d, r = rig.read(f2, 0x400)
    check(f2 == f and d == F['w16'][:0x400] and rig.cd(4) == 1 and rig.st('inuse') == 0,
          'stale slot: %#x %r stale drops %d inuse %d' % (f2, d[:4] if d else d, rig.cd(4), rig.st('inuse')))
    print('refusal, stale slot on a reused handle: dropped, the new file read raw')
    # 5. the engine's own parsers decide (route B WAV rb 0x08041a48.., AIF rb 0x08042684..): what they reject passes raw
    #    (they report it unplayable, as on the MK2); a 24-bit file they would stream raw that is not converted fails
    rig = MultiRig(dst, cs)
    sig1 = [int(8000000 * ((i * 5) % 997 - 498) / 498) for i in range(3000)]
    nodata = b'RIFF' + struct.pack('<I', 44) + b'WAVE' + chunk(b'fmt ', struct.pack('<HHIIHH', 1, 2, 44100, 44100 * 6, 6, 24),
                                                               False) + bytes(16)
    cut = wav24([sig1, sig1], 44100, extra=chunk(b'LIST', bytes(4000), False))
    cut = cut[:cut.index(b'LIST') + 100]                  # a LIST chunk cut off by the end of the file, before the samples
    for label, data in (('24-bit WAV align 8', wav_fmt(2, 24, 8)), ('24-bit WAV, no data chunk', nodata),
                        ('24-bit WAV, empty data', wav24([[], []], 44100)), ('24-bit WAV, cut off before the samples', cut),
                        ('24-bit WAV, 0 channels', wav_fmt(0, 24, 0)), ('24-bit AIFF, 0 frames', aif_comm(2, 24, frames=0)),
                        ('24-bit AIFC sowt, 0 frames', aif_comm(2, 24, comp=b'sowt', frames=0))):
        rig.refused(data, label, 'wide')
    for label, data in (('8-bit WAV', wav_fmt(1, 8, 1)), ('32-bit float WAV', wav_fmt(2, 32, 8, tag=3)),
                        ('float EXTENSIBLE', wav_fmt(2, 32, 8, ext_sub=3)), ('24-bit WAV 6 channels', wav_fmt(6, 24, 18)),
                        ('32-bit integer WAV', wav_fmt(2, 32, 8)), ('24-in-32 EXTENSIBLE', wav_fmt(2, 32, 8, ext_sub=1)),
                        ('24-bit EXTENSIBLE align 8', wav_fmt(2, 24, 8, ext_sub=1)), ('24-bit WAV rate 0', wav_fmt(2, 24, 6, rate=0)),
                        ('24-bit WAV 96 kHz', wav_fmt(2, 24, 6, rate=96000)), ('20-bit WAV (3-byte samples)', wav_fmt(2, 20, 6)),
                        ('20-bit AIFF', aif_comm(2, 20)), ('18-bit AIFC NONE', aif_comm(1, 18, comp=b'NONE')),
                        ('24-bit AIFF 6 channels', aif_comm(6, 24)), ('24-bit AIFF 88.2 kHz', aif_comm(2, 24, 88200)),
                        ('24-bit AIFF, COMM 24 in an AIFF form', aif_comm(2, 24, comp=b'NONE', form=b'AIFF')),
                        ('24-bit AIFC fl32', aif_comm(2, 24, comp=b'fl32')), ('16-bit AIFC sowt', aif_comm(2, 16, comp=b'sowt')),
                        ('16-bit AIFC twos', aif_comm(2, 16, comp=b'twos')),
                        ('24-bit AIFC sowt 96 kHz', aif_comm(2, 24, 96000, comp=b'sowt')),
                        ('WAV, fmt cut off by the end of the file', b'RIFF' + struct.pack('<I', 34) + b'WAVE' +
                         chunk(b'LIST', bytes(8), False) + b'fmt ' + struct.pack('<I', 16) + bytes(6)),
                        ('AIFF, COMM cut off by the end of the file', b'FORM' + struct.pack('>I', 34) + b'AIFF' +
                         chunk(b'NAME', bytes(10), True) + b'COMM' + struct.pack('>I', 18) + bytes(4))):
        rig.passes(data, label)
    check(rig.st('inuse') == 0 and rig.st('inuse_peak') == 0, 'wide: a slot left open')
    for comp in (b'NONE', b'twos', b'in24', b'sowt'):     # (all four converted, as the engine takes them)
        rig.call('e_fclose', (rig.virtual(aiff24([sig1], 44100, True, comp=comp), expect_aiff([sig1], 44100, 24),
                                          '24-bit AIFC %s' % comp.decode()), REF))
    check(rig.st('wide') == 7, 'wide counted %d (want 7: the refusals above, none for the AIFCs)' % rig.st('wide'))
    print('refusal, PCM: what the engine rejects passes (8 / 17..23 / 32 bit, float, EXTENSIBLE not converted, > 2 '
          'channels, rates, AIF COMM / compression); a 24-bit file it would stream raw and is not converted fails; '
          'AIFC NONE / twos / in24 / sowt virtual')
    # 6. vfs read errors: never the end of the file (rd_cb: ABORT), never "not ours"
    for label, data, at in (('FLAC, read error in STREAMINFO', fl, 20), ('FLAC, read error in the first frame', fl, 52),
                            ('24-bit WAV, read error in fmt', w24, 20), ('16-bit WAV, read error in the magic', F['w16'], 0),
                            ('24-bit AIFF, read error in the magic', a24, 6)):
        if data is fl and not lossless:
            continue
        rig = MultiRig(dst, cs)
        rig.fail_at = at
        rig.refused(data, label, 'io_err')
    print('refusal, vfs read errors: in the magic, the chunk walk%s -> fails (io_err)'
          % (', FLAC metadata and its first frame' if lossless else ''))
    if pass_flac:                                         # PCM only + CPUDEC_PASS_FLAC: raw, no slot, nothing counted
        rig = MultiRig(dst, cs)
        n0 = (rig.st('failed'), rig.st('nodec'))
        rig.passes(fl, 'FLAC (PCM only, CPUDEC_PASS_FLAC)')
        rig.passes(F['w16'], '16-bit WAV after a raw FLAC')
        check(rig.st('inuse') == 0 and (rig.st('failed'), rig.st('nodec')) == n0, 'PCM only + pass: a FLAC took a slot / '
              'was counted')
        print('PCM only + CPUDEC_PASS_FLAC: a FLAC passes raw ("fLaC" from 0; the engine\'s FLAC code and the DSP decode it)')
    elif not lossless:                                    # (main(): no virtual FLAC; here: none goes on raw either)
        rig = MultiRig(dst, cs)
        rig.refused(fl, 'FLAC (PCM only)', 'nodec')
        rig.passes(F['w16'], '16-bit WAV after a refused FLAC')
        check(rig.st('inuse') == 0, 'PCM only: a FLAC took a slot')
        print('refusal, PCM only: a FLAC fails (nodec), never "fLaC" bytes raw')
    alac_cases(dst, cs, lossless)


def mp4_file(codec, moov_last=False, broken=False):
    """ a minimal MP4: ftyp, moov > trak > mdia > minf > stbl > stsd with one `codec` sample entry (+ an
    'alac' cookie atom for ALAC), and an mdat; moov after mdat when moov_last; broken: a moov whose size runs past the
    end of the file"""
    bx = lambda t, p: struct.pack('>I', 8 + len(p)) + t + p
    entry = bytes(6) + struct.pack('>H', 1) + bytes(8) + struct.pack('>HHHH', 2, 16, 0, 0) + struct.pack('>I', 44100 << 16)
    if codec == b'alac':
        entry += bx(b'alac', bytes(4) + struct.pack('>IBBBBBBHIII', 4096, 0, 16, 40, 10, 14, 2, 255, 0, 0, 44100))
    else:
        entry += bx(b'esds', bytes(30))
    stsd = bx(b'stsd', bytes(4) + struct.pack('>I', 1) + bx(codec, entry))
    trak = bx(b'trak', bx(b'tkhd', bytes(84)) + bx(b'mdia', bx(b'mdhd', bytes(24)) + bx(b'hdlr', bytes(25)) +
                                                   bx(b'minf', bx(b'smhd', bytes(8)) + bx(b'stbl', stsd + bx(b'stts', bytes(8))))))
    moov = bx(b'moov', bx(b'mvhd', bytes(100)) + trak)
    if broken:
        moov = struct.pack('>I', len(moov) + 0x10000) + moov[4:]
    ftyp = bx(b'ftyp', b'M4A ' + bytes(4) + b'M4A mp42isom')
    mdat = bx(b'mdat', bytes(range(256)) * 24)
    return ftyp + (mdat + moov if moov_last else moov + mdat)


def alac_cases(dst, cs, lossless):
    """route B lossless: an ALAC .m4a is refused at the open (alac) unless the deck's last load message was an
    ALAC track (vf_alac_load, set by c_msgcp: that track's opens pass, its parse gives E-8305), so the fill walk
    takes an ALAC next list track as no neighbour instead of failing the load; AAC / a broken MP4 pass raw; no slot / no
    pool alike.  PCM only (no load-message hook, no forward walk): an ALAC .m4a passes raw"""
    alac, alac2, aac, bad = mp4_file(b'alac'), mp4_file(b'alac', True), mp4_file(b'mp4a'), mp4_file(b'alac', broken=True)
    rig = MultiRig(dst, cs)
    if not lossless:
        rig.passes(alac, 'PCM only: ALAC .m4a')
        rig.passes(aac, 'PCM only: AAC .m4a')
        check(rig.st('alac') == 0 and rig.st('failed') == 0, 'PCM only: an .m4a counted as refused')
        print('ALAC .m4a, PCM only: passes raw (no refusal: no load-message hook, no forward walk)')
        return
    rig.refused(alac, 'ALAC .m4a (moov first)', 'alac')
    rig.refused(alac2, 'ALAC .m4a (moov after mdat)', 'alac')
    rig.passes(aac, 'AAC .m4a')
    rig.passes(bad, 'MP4 with a moov cut off by the end of the file')
    check(rig.st('inuse') == 0 and rig.c.peek32(cs['arena_used']) == 0, 'ALAC cases took a slot / arena')
    rig.c.poke32(cs['vf_alac_load'], 1)                   # the deck is loading an ALAC track (c_msgcp, checked in main)
    a0 = rig.st('alac_load')
    rig.passes(alac, 'ALAC .m4a while an ALAC track is loaded')
    rig.passes(alac2, 'ALAC .m4a (moov last) while an ALAC track is loaded')
    check(rig.st('alac_load') == a0 + 2, 'alac_load %d -> %d (want +2)' % (a0, rig.st('alac_load')))
    rig.c.poke32(cs['vf_alac_load'], 0)
    rig.refused(alac, 'ALAC .m4a after a non-ALAC load', 'alac')
    F = refusal_files()
    hs = [rig.virtual(F['w24'], F['w24x'], '24-bit WAV #%d' % i) for i in range(VF_SLOTS)]
    rig.refused(alac, 'ALAC .m4a with every slot taken', 'alac')
    rig.passes(aac, 'AAC .m4a with every slot taken')
    for h in hs:
        rig.call('e_fclose', (h, REF))
    rig = MultiRig(dst, cs, pool_ok=False)
    rig.refused(alac, 'ALAC .m4a, no OS pool', 'alac')
    rig.passes(aac, 'AAC .m4a, no OS pool')
    print('refusal, ALAC .m4a: fails (alac; moov first / last, every slot taken, no OS pool) unless an ALAC track is being '
          'loaded (passes, alac_load); AAC .m4a and a broken MP4 pass raw')


def first_frame_nomem(dst, cs, label):
    """lossless: an open must also have the memory for libFLAC's output buffers (allocated at the first frame): with
    the arena's free space stepped from 0 up, every FLAC open either fails (nomem) or its first read works - never an
    open that then fails the engine's first read"""
    F = refusal_files()
    rig = MultiRig(dst, cs)
    rig.passes(F['w16'], '%s: 16-bit WAV (the pool is created)' % label)
    used0 = rig.c.peek32(cs['arena_used'])
    lo, hi = 0, 0x200000                                  # the largest block malloc gives
    while hi - lo > 8:
        mid = (lo + hi) // 2
        p = rig.call('malloc', (mid,))
        if p:
            rig.call('free', (p,)); lo = mid
        else:
            hi = mid
    refused = opened = 0
    for x in range(0, 0x28000, 0x2000):
        p = rig.call('malloc', (lo - x,)) if x < lo else 0
        nm, fl0 = rig.st('nomem'), rig.st('failed')
        f, err = rig.opn(F['fl'])
        if f:
            d, r = rig.read(f, 0x2000)
            check(d == F['flx'][:0x2000], '%s: free %#x: opened, but the first read failed (%r)' % (label, x, r))
            rig.call('e_fclose', (f, REF))
            opened += 1
        else:
            check(err == [-5] and rig.st('nomem') == nm + 1 and rig.st('failed') == fl0 + 1,
                  '%s: free %#x: refused without nomem (errno %s)' % (label, x, err))
            refused += 1
        if p:
            rig.call('free', (p,))
        check(rig.c.peek32(cs['arena_used']) == used0, '%s: free %#x: arena not back' % (label, x))
    check(refused and opened, '%s: refused %d, opened %d (the sweep must cross the need)' % (label, refused, opened))
    print('%s: FLAC with 0..%d KB free: %d refused (nomem), %d opened and read; never opened then failed'
          % (label, (0x28000 - 0x2000) >> 10, refused, opened))


def window_case(dst, cs):
    """lossless: the backward search window is the stream's max frame + 64 (STREAMINFO bytes 15..17), not 64 KB"""
    sig = lambda n, a, k: [int(a * ((i * k) % 997 - 498) / 498) for i in range(n)]
    ch = [sig(4096 * 12, 30000, 7), sig(4096 * 12, -20000, 13)]
    fl = bytearray(flac_file(ch, 48000, 16, 4096, 12))
    want = expect_aiff(ch, 48000, 16)
    maxfr = 4 * 4096 + 16                                 # (verbatim stereo 16-bit frames: 16384 B + header / CRC)
    fl[15:18] = maxfr.to_bytes(3, 'big')
    rig = MultiRig(dst, cs); c = rig.c
    f, _ = rig.opn(bytes(fl))
    pos = len(want) - 0x1000
    rig.call('e_fseek', (f, pos, 0, 0x08bf0198))
    d, r = rig.read(f, 0x1000)
    ok = d == want[pos:pos + 0x1000]
    u0, b0 = c.peek32(cs['arena_used']), rig.st('backs')
    pos -= 0x4000
    while pos > 54 + 4 * 4096 * 2:
        rig.call('e_fseek', (f, pos, 0, 0x08bf0198))
        d, r = rig.read(f, 0x1000)
        ok &= d == want[pos:pos + 0x1000]
        pos -= 0x4000
    grow, backs = c.peek32(cs['arena_used']) - u0, rig.st('backs') - b0
    check(ok, 'window: reverse reads differ')
    check(backs > 0, 'window: no frame found backwards')
    check(maxfr + 64 <= grow <= maxfr + 64 + 16, 'window: the arena grew %d B in reverse (want max frame + 64 = %d)'
          % (grow, maxfr + 64))
    rig.call('e_fclose', (f, REF))
    print('window: max frame %d -> a %d B backward window (%d frames found backwards, reads equal)' % (maxfr, grow, backs))


def main():
    src, dst = sys.argv[1], sys.argv[2]
    a, b = open(src, 'rb').read(), open(dst, 'rb').read()
    sy = json.load(open(dst + '.syms.json'))
    info = sy['cpudec']
    cs = info['syms']
    assert info.get('target') != 'stock', 'a stock-engine cpudec build: that target was removed 2026-12-04'
    base, end = info['base'], info['end']
    lossless = info.get('lossless', True)
    inside = info.get('inside', False)
    pass_flac = info.get('pass_flac', False)            # CPUDEC_PASS_FLAC
    check(not (pass_flac and lossless), 'pass_flac in a lossless build')
    print('mode: %s' % ('lossless (FLAC + 24-bit PCM; no ALAC)' if lossless else '24-bit PCM only' + (', FLAC passed raw (CPUDEC_PASS_FLAC)' if pass_flac else '')))
    # 1. the differences
    allowed = {}
    for t, ws in bc.VFS_WORDS.items():
        for w in ws:
            allowed[w] = cs[bc.VFS[t][1:]]
    if lossless:
        allowed[bc.MSG_LIT] = cs['e_msgcp']
    diffs = [i for i in range(len(a)) if a[i] != b[i]]
    words = {(B + i) & ~3 for i in diffs}
    head = set(range(bc.TYPE_HEAD, bc.TYPE_HEAD + 10)) if lossless else set()
    stray = sorted(w for w in words if w not in allowed and not any(x in head for x in range(w, w + 4))
                   and not (inside and base <= w < end))
    check(not stray, 'unexpected differences at %s' % [hex(w) for w in stray[:8]])
    for w, v in allowed.items():
        check(struct.unpack_from('<I', b, w - B)[0] == v, 'word %#x != %#x' % (w, v))
        check(struct.unpack_from('<I', a, w - B)[0] in bc.VFS or w == bc.MSG_LIT, 'input word %#x' % w)
    if lossless:
        check(b[bc.TYPE_HEAD - B:bc.TYPE_HEAD - B + 10] == struct.pack('<HHHI', 0xd201, 0x422b, 0x0009, cs['e_type']),
              'type head')
    else:
        check(b[bc.TYPE_HEAD - B:bc.TYPE_HEAD - B + 10] == bc.TYPE_ORIG and
              struct.unpack_from('<I', b, bc.MSG_LIT - B)[0] == info['msg_copy'], 'PCM only: type head / poster word')
    if inside:                                     # written into the zeroed dead code area after the safety net
        check(len(b) == len(a) and not any(a[base - B:end - B]) and base >= sy['failsafe_end'] and end <= sy['code_end'],
              'inside: length / area %#x..%#x not zero in the input / outside failsafe_end..code_end' % (base, end))
    else:
        check(len(b) == end - B and b[len(a):base - B] == bytes(base - B - len(a)), 'image tail / padding')
    print('differences: %d literal words%s, %d %s bytes' % (len(allowed), ', the type head' if lossless else '',
                                                            end - base, 'inside' if inside else 'appended'))
    # 2. the appended code is what the sources build to (build_cpudec.build: also no FPU instruction in their assembly)
    with tempfile.TemporaryDirectory() as tmp:
        blob, cs2, _ = bc.build(tmp, base, info['msg_copy'], lossless, pass_flac)
    check(b[base - B:end - B] == blob, 'the appended code differs from a fresh build of the sources')
    print('the %d code bytes = a fresh build of the sources (no FPU instruction in their assembly)' % len(blob))
    # 3. the interpreter
    rig = Rig(dst, cs)
    c = rig.c
    rnd = random.Random(7)
    sig = lambda n, a, k: [int(a * ((i * k) % 997 - 498) / 498) for i in range(n)]
    st2 = lambda n, k: [sig(n, 8000000, k), sig(n, -7000000, k + 6)]
    pcm = [('24-bit WAV 44.1k stereo', wav24(st2(9000, 5), 44100), expect_wav(st2(9000, 5), 44100)),
           ('24-bit WAV 48k mono, EXTENSIBLE, odd LIST chunk', wav24([sig(5001, 8300000, 7)], 48000, True,
                                                                    chunk(b'LIST', b'INFOabc', False)),
            expect_wav([sig(5001, 8300000, 7)], 48000)),
           ('24-bit AIFF 48k stereo', aiff24(st2(9000, 3), 48000), expect_aiff(st2(9000, 3), 48000, 24)),
           ('24-bit AIFC NONE 44.1k mono, odd NAME chunk', aiff24([sig(4097, -8388000, 11)], 44100, True,
                                                                 chunk(b'NAME', b'tone', True) + chunk(b'ANNO', b'abc', True)),
            expect_aiff([sig(4097, -8388000, 11)], 44100, 24)),
           # the other three compressions route B's AIF parser takes (sowt = little-endian samples)
           ('24-bit AIFC twos 48k stereo', aiff24(st2(5003, 4), 48000, True, comp=b'twos'), expect_aiff(st2(5003, 4), 48000, 24)),
           ('24-bit AIFC in24 44.1k mono, odd ANNO chunk', aiff24([sig(4099, 8388000, 13)], 44100, True,
                                                                 chunk(b'ANNO', b'abc', True), comp=b'in24'),
            expect_aiff([sig(4099, 8388000, 13)], 44100, 24)),
           ('24-bit AIFC sowt 44.1k stereo', aiff24(st2(6001, 6), 44100, True, comp=b'sowt'), expect_aiff(st2(6001, 6), 44100, 24)),
           ('24-bit AIFC sowt 48k mono', aiff24([sig(4097, -8388000, 17)], 48000, True, comp=b'sowt'),
            expect_aiff([sig(4097, -8388000, 17)], 48000, 24))]
    for label, data, want in pcm:
        got, steps = run_file(rig, data, want, label, rnd)
        print('%s: %d bytes as expected (%d SH-4 instructions)' % (label, len(want), steps))
    for label, data in (('16-bit WAV', pcm16([sig(3000, 30000, 7)] * 2, 44100, True)),
                        ('16-bit AIFF', pcm16([sig(3000, 30000, 9)], 48000, False))):
        rig.data = data
        f = rig.open(data)
        d, r = rig.read(f, 0x3000)
        check(d == data[:0x3000], '%s is not passed through' % label)
        check(rig.call('e_flen', (f, rig.buf, 0x08bf0198)) == 0 and rig.c.peek32(rig.buf) == len(data),
              '%s: length' % label)
        rig.call('e_fclose', (f, 0))
        print('%s: passes through' % label)
    if not lossless:
        for path in sys.argv[3:]:
            check(not path.endswith(('.flac', '.m4a')), '%s: a FLAC / ALAC file for a PCM-only build' % path)
    rig.data = bytes(range(256)) * 64                     # (an M4A request below: a file that is not an MP4)
    for t in ((5, 6, 12, 1, 4, 11) if lossless else ()):  # e_type
        rec = rig.buf + 0x100
        c.poke32(rec, 0x00020300); c.poke32(rec + 4, 0xf4f); c.poke32(rec + 8, t)
        c.poke32(rig.buf, 0); c.poke32(rig.buf + 4, rec)
        c.r[15] = rig.top - 256
        c.r[4], c.r[5] = 0x08befa2c, rig.buf
        c.pc = cs['e_type']; c.pr = 0x0801dc86; c.steps = 0
        while c.pc != 0x0801dd0c and c.steps < 5_000_000:      # (type 4 runs the ALAC probe on the file)
            c.step()
        check(c.pc == 0x0801dd0c and c.peek32(rec + 8) == (12 if t == 5 else t) and c.r[6] == rec and
              c.r[2] == 0xfc and c.r[14] == 0x08befa2c and c.r[12] == 0x08befa2c,
              'e_type type %d: pc %#x type %d r2 %#x' % (t, c.pc, c.peek32(rec + 8), c.r[2]))
    if lossless:
        print('e_type: 5 -> 12, others (6 = ALAC too) kept, the moved instructions')
    c.stubs[0x08e1d2e0 & 0x1fffffff] = lambda cc: (cc.img.__setitem__(slice(cc.r[4] - B, cc.r[4] - B + cc.r[6]),
                                                                       cc.img[cc.r[5] - B:cc.r[5] - B + cc.r[6]]),
                                                    rig.ret(cc, cc.r[4]))
    al_prev = 0
    for cmd, pos, typ, want in ((2, 6, 5, (6, 12)), (2, 7, 6, (7, 6)), (2, 1, 6, (1, 6)), (2, 2, 4, (2, 4)),
                                (2, 3, 12, (3, 12)), (2, 1, 1, (1, 1)), (3, 6, 5, (6, 5)), (2, 6, 12, (6, 12)),
                                (2, 4, 5, (4, 12)), (2, 9, 5, (9, 12))) if lossless else ():
        msg = msgcp_msg(cmd, pos, typ)
        struct.pack_into('<I', msg, 0x38, 0x00020300); struct.pack_into('<I', msg, 0x28, 0x564c)
        c.img[rig.buf + 0x400 - B:rig.buf + 0x470 - B] = msg
        rig.call('e_msgcp', (rig.buf, rig.buf + 0x400, 0x70))
        got = (c.peek32(rig.buf + 0x4c), c.peek32(rig.buf + 0x3c))
        rest = msgcp_rest(c.img[rig.buf - B:rig.buf + 0x70 - B], msg)
        check(got == want and not rest, 'c_msgcp cmd %d pos %d type %d -> %s, other bytes changed %s' % (cmd, pos, typ, got, rest))
        al = c.peek32(cs['vf_alac_load'])                 # every load (cmd 2) notes whether its track is ALAC
        if cmd == 2:
            check(al == int(typ == 6), 'c_msgcp cmd 2 type %d: vf_alac_load %d' % (typ, al))
        else:
            check(al == al_prev, 'c_msgcp cmd %d changed vf_alac_load %d -> %d' % (cmd, al_prev, al))
        al_prev = al
    if lossless:
        print('c_msgcp: FLAC loads relabelled, the list position +0x4c never changed, others (ALAC too) kept; '
              'vf_alac_load = the load\'s track is ALAC (cmd 2 only)')
    cases = [('16-bit 48k stereo', [sig(9000, 30000, 7), sig(9000, -20000, 13)], 48000, 16, 4096),
             ('24-bit 44.1k stereo', [sig(9000, 8000000, 5), sig(9000, -7000000, 11)], 44100, 24, 4096),
             ('16-bit 44.1k mono, 1152 blocks', [sig(5000, 25000, 3)], 44100, 16, 1152)]
    for label, ch, rate, bps, bs in cases if lossless else ():
        data = flac_file(ch, rate, bps, bs, (len(ch[0]) + bs - 1) // bs)
        want = expect_aiff(ch, rate, bps)
        got, steps = run_file(rig, data, want, label, rnd)
        print('FLAC %s: %d bytes as expected (%d SH-4 instructions)' % (label, len(want), steps))
    rig.data = b'ID3\x04' + bytes(5000)                   # not a FLAC: untouched
    f = rig.open(rig.data)
    d, r = rig.read(f, 100)
    check(d == rig.data[:100], 'a non-FLAC file is not passed through')
    rig.call('e_fclose', (f, 0))
    print('a non-FLAC file passes through')
    host = os.path.join(tempfile.gettempdir(), 'cpudec_host', 'test_vfile')
    for path in sys.argv[3:] if lossless else [p for p in sys.argv[3:] if not p.endswith(('.flac', '.m4a'))]:
        data = open(path, 'rb').read()
        if path.endswith('.m4a'):                       # an .m4a passes through untouched
            rig.data = data                             # (an ALAC one is refused at the open: alac_cases)
            f = rig.open(data)
            if not f:
                print('%s: refused at the open (ALAC)' % os.path.basename(path))
                continue
            d, r = rig.read(f, 0x3000)
            check(d == data[:0x3000], '%s: an .m4a is not passed through' % path)
            rig.call('e_fclose', (f, 0))
            print('%s: passes through (no ALAC)' % os.path.basename(path))
            continue
        want = None
        if os.path.exists(host):
            out = os.path.join(tempfile.gettempdir(), 'cpudec_verify.aif')
            subprocess.run([host, '--dump', path, out], capture_output=True)
            want = open(out, 'rb').read()
        got, steps = run_file(rig, data, want, os.path.basename(path), rnd)
        print('%s: %s (%d bytes read, %d SH-4 instructions)' % (os.path.basename(path),
              'as the host decoder' if want is not None else 'decodes', len(got), steps))
    refusal_cases(dst, cs, lossless, pass_flac)
    if lossless:
        window_case(dst, cs)
        first_frame_nomem(dst, cs, 'first frame')
    print('RESULT: %s' % ('OK' if not fails else 'FAIL (%d)' % fails))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
