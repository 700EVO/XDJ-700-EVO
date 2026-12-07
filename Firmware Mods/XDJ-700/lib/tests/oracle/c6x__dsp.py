"""Small C64x+/C674x code-patching toolkit for the XDJ-700 DSP program (little-endian words, DDR 0xc0000000.. inside the app).

What it knows:
* fetch packets (32 bytes); a packet whose last word starts with 0xe is a compact header: bit 21+i marks word i as a pair of 16-bit
  instructions, bits 0..13 are the p-bits ("next instruction is parallel") of the 14 halfwords, bits 14..20 expansion fields.
  32-bit words carry their own p-bit in bit 0.
* 32-bit immediate fields (patched by trial and verified by re-disassembling): L/S/D 5-bit constants at bits 13..17 (signed or
  unsigned), S-unit 16-bit constants at bits 7..22 (mvk/mvkh/addk), the L-unit compare opcodes (bits 5..11: cmpeq 0x52,
  cmpgtu 0x4e, cmpltu 0x5e).
* compact `mvk`: Smvk (S unit, ucst8) = v2 v1 v0 | v4 v3 | v7 | reg(3) | v6 v5 | 1001 | s ; Lx5 (L unit, scst5) =
  v2 v1 v0 | v4 v3 | 1 | reg(3) | 010011 | s   (derived from the stock programs, verified by the decoder).
* execute packets (chains of p-bits) and the functional unit of each member, to check unit conflicts before a change.

The decoder is the emulator's (c6xdis_raw, built from cdj-nxs2's c66x_decode.c; env C6XDIS names another binary): every
patched packet is re-decoded and compared with the expected text, so a wrong encoding fails the build instead of
reaching the hardware.
"""
import os, re, struct, subprocess, functools

DIS = os.environ.get('C6XDIS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'c6xdis_raw'))
UNIT_RE = re.compile(r' \.([LSDM][12])X?')
PRED_RE = re.compile(r'^(\[!?[ab]\d\] )?')


class Blob:
    """A DSP program image with helpers for words, halfwords, packet headers and p-bits."""

    def __init__(self, data, base=0xc0000000):
        self.d = bytearray(data)
        self.base = base

    # raw access ---------------------------------------------------------------------------------------------------
    def off(self, a):
        o = a - self.base
        assert 0 <= o < len(self.d), hex(a)
        return o

    def word(self, a):
        return struct.unpack_from('<I', self.d, self.off(a & ~3))[0]

    def half(self, a):
        return struct.unpack_from('<H', self.d, self.off(a & ~1))[0]

    def set_word(self, a, v):
        struct.pack_into('<I', self.d, self.off(a & ~3), v & 0xffffffff)

    def set_half(self, a, v):
        struct.pack_into('<H', self.d, self.off(a & ~1), v & 0xffff)

    # fetch packet structure --------------------------------------------------------------------------------------
    def header(self, a):
        """(packet address, header word) when the packet holding `a` has a compact header, else (packet address, None)."""
        fp = a & ~31
        h = self.word(fp + 28)
        return fp, (h if (h >> 28) == 0xe else None)

    def is_compact(self, a):
        fp, h = self.header(a)
        i = (a & 31) >> 2
        return h is not None and i < 7 and bool((h >> (21 + i)) & 1)

    def set_compact(self, a, flag):
        fp, h = self.header(a)
        assert h is not None, 'no compact header at %#x' % fp
        i = (a & 31) >> 2
        assert i < 7
        h = (h | (1 << (21 + i))) if flag else (h & ~(1 << (21 + i)))
        self.set_word(fp + 28, h)

    def pbit(self, a):
        """The "parallel with the next instruction" bit of the instruction at `a` (word or halfword address)."""
        if self.is_compact(a):
            fp, h = self.header(a)
            return (h >> ((a & 31) >> 1)) & 1
        return self.word(a) & 1

    def set_pbit(self, a, v):
        if self.is_compact(a):
            fp, h = self.header(a)
            k = (a & 31) >> 1
            h = (h | (1 << k)) if v else (h & ~(1 << k))
            self.set_word(fp + 28, h)
        else:
            w = self.word(a)
            self.set_word(a, (w | 1) if v else (w & ~1))

    def insn_addrs(self, lo, hi):
        """Instruction start addresses in [lo, hi) honouring compact pairs (header words are skipped)."""
        out = []
        for fp in range(lo & ~31, hi, 32):
            h = self.word(fp + 28)
            hb = (h >> 28) == 0xe
            for i in range(8):
                a = fp + 4 * i
                if a < lo or a >= hi:
                    continue
                if hb and i == 7:
                    continue
                if hb and (h >> (21 + i)) & 1:
                    out += [a, a + 2]
                else:
                    out.append(a)
        return out

    def next_insn(self, a):
        """Address of the instruction after `a`."""
        if self.is_compact(a) and not (a & 2):
            return a + 2
        n = (a & ~3) + 4
        fp, h = self.header(n)
        if h is not None and (n & 31) == 28:
            n += 4
        return n

    def prev_insn(self, a):
        if self.is_compact(a) and (a & 2):
            return a - 2
        p = (a & ~3) - 4
        fp, h = self.header(p)
        if h is not None and (p & 31) == 28:
            p -= 4
        if self.is_compact(p):
            p += 2
        return p


class Dis:
    """Batch disassembler around c6xdis_raw (the emulator's decoder)."""

    def __init__(self, blob):
        self.blob = blob
        self.tmp = None

    def _dump(self):
        import tempfile
        if self.tmp is None:
            fd, self.tmp = tempfile.mkstemp(prefix='dsp', suffix='.bin')
            os.close(fd)
        open(self.tmp, 'wb').write(self.blob.d)

    def decode(self, addrs):
        """{addr: text} for the given instruction addresses (texts without the '|| ' prefix)."""
        self._dump()
        inp = ''.join('0x%08x\n' % a for a in addrs)
        out = subprocess.run([DIS, '%s@0x%x' % (self.tmp, self.blob.base)], input=inp, capture_output=True, text=True).stdout
        res = {}
        for a, line in zip(addrs, out.splitlines()):
            t = line.split('\t', 1)[1] if '\t' in line else line
            if t.startswith('|| '):
                t = t[3:]
            res[a] = re.sub(r' \|\| nop \d$', '', t).strip()
        return res

    def text(self, a):
        return self.decode([a])[a]

    def ep(self, a):
        """The execute packet containing `a`: list of (addr, text, unit) in order."""
        b = self.blob
        start = a
        while True:
            p = b.prev_insn(start)
            if p < b.base or not b.pbit(p):
                break
            start = p
        members = [start]
        cur = start
        while b.pbit(cur):
            cur = b.next_insn(cur)
            members.append(cur)
        txt = self.decode(members)
        return [(m, txt[m], unit_of(txt[m])) for m in members]


def unit_of(text):
    m = UNIT_RE.search(text)
    return m.group(1) if m else None


def norm(text):
    return re.sub(r'\s+', ' ', text.strip())


# ---------------------------------------------------------------------------------------------------- encoders ----
def imm_candidates(w, old, new):
    """Candidate 32-bit words for replacing immediate `old` by `new` in word `w` (each verified by the caller)."""
    out = []
    fields = [(18, 5, True), (13, 5, True), (13, 5, False), (7, 16, True), (7, 16, False), (8, 5, False)]   # L-unit mvk keeps
    # its scst5 in the src2 field (18..22); compares/adds in src1 (13..17); S-unit 16-bit constants in 7..22
    for lo, width, signed in fields:
        mask = ((1 << width) - 1) << lo
        cur = (w & mask) >> lo
        if signed is True and cur >= (1 << (width - 1)):
            cur -= 1 << width
        if cur != old:
            continue
        v = new
        if signed is True:
            if not (-(1 << (width - 1)) <= v < (1 << (width - 1))):
                continue
            v &= (1 << width) - 1
        else:
            if not (0 <= v < (1 << width)):
                continue
        out.append((w & ~mask) | (v << lo))
    return out


def l_cmp_set(w, opcode, cst, cst_signed=False):
    """Rewrite an L-unit compare with a constant (keeps s, x, predicate, src2, dst): opcode in bits 5..11, cst in 13..17."""
    assert 0 <= opcode < 128
    w = (w & ~(0x7f << 5)) | (opcode << 5)
    if cst_signed:
        assert -16 <= cst < 16
        cst &= 0x1f
    else:
        assert 0 <= cst < 32
    return (w & ~(0x1f << 13)) | (cst << 13)


L_CMPEQ, L_CMPGT, L_CMPGTU, L_CMPLT, L_CMPLTU = 0x52, 0x46, 0x4e, 0x56, 0x5e


def smvk16(reg, side_b, val):
    """Compact S-unit `mvk ucst8,reg` (reg 0..7 of the side)."""
    assert 0 <= val < 256 and 0 <= reg < 8
    v = val
    h = (((v >> 2) & 1) << 15) | (((v >> 1) & 1) << 14) | ((v & 1) << 13) | (((v >> 4) & 1) << 12) | (((v >> 3) & 1) << 11) \
        | (((v >> 7) & 1) << 10) | (reg << 7) | (((v >> 6) & 1) << 6) | (((v >> 5) & 1) << 5) | 0x12 | (1 if side_b else 0)
    return h


def lx5_16(reg, side_b, val):
    """Compact L-unit `mvk scst5,reg`."""
    assert -16 <= val < 16 and 0 <= reg < 8
    v = val & 0x1f
    h = (((v >> 2) & 1) << 15) | (((v >> 1) & 1) << 14) | ((v & 1) << 13) | (((v >> 4) & 1) << 12) | (((v >> 3) & 1) << 11) \
        | 0x400 | (reg << 7) | 0x26 | (1 if side_b else 0)
    return h


def mvk32(reg_num, side_b, val, unit_s=True):
    """32-bit S-unit `mvk scst16,reg` (opcode 0x0a in bits 2..6) built from scratch: dst bits 23..27, cst bits 7..22, s bit 1."""
    assert -32768 <= val < 32768 or 0 <= val < 65536
    return ((reg_num & 0x1f) << 23) | ((val & 0xffff) << 7) | (0x0a << 2) | (2 if side_b else 0)


def mvkh32(reg_num, side_b, val):
    return ((reg_num & 0x1f) << 23) | (((val >> 16) & 0xffff) << 7) | (0x1a << 2) | (2 if side_b else 0)


def reg_num(name):
    """'b7' -> 7, 'a31' -> 31 (the side is separate)."""
    return int(name[1:])


def sx16(v):
    """Sign-extend a 16-bit value (how the decoder prints a mvk constant)."""
    v &= 0xffff
    return v - 0x10000 if v & 0x8000 else v
