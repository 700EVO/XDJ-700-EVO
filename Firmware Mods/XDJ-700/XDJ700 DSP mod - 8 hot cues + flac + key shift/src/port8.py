"""port8.py - turn the XDJ-700's 4-slot DSP engine into the XDJ-1000MK2's 9-slot engine (cue point + 8 hot cues).

The MK2's DSP program is the same code base built with N = 9 instead of N = 4 (N = cue point + hot cues; the engine keeps
2N+2 "streams": N+1 per bank). This generator rewrites the 700 program site by site:

  1. L2 tables sized by N are relocated into the unused L2 gap with 9-slot sizes; every 32-bit mvk/mvkh constant pointing into
     a table is re-pointed, and constants that the MK2 keeps end-relative (last entry, "slot N" entry) follow the MK2's offset
     (docs/dsp_align_700_mk2.txt, made by tools/align_700_mk2.py).
  2. Immediates that are functions of N (loop bounds, index checks, strides x N, memset sizes) take the MK2's value
     (docs/dsp_port8_sites.txt, one line per site; each result is re-disassembled and compared).
  3. "index == 2N+1" checks (cmpeq 9) become "index > 2N" (cmpltu 18), because 19 does not fit the 5-bit field; every such
     index is bounded, so the test is equivalent (listed in the same file).
  4. Compact 5-bit `mvk .L` counts that cannot hold the new value are re-encoded as compact 8-bit `mvk .S` when the S unit of
     that execute packet is free (what the MK2 compiler did); "split" isolates the site into its own cycle when the S unit is
     taken by the table-address load (MK2 order, one extra cycle). The few remaining spots are packet rewrites (hard_sites).
  5. The per-slot status blocks (19 x 132 bytes: block 0 mirrors the live command block, then bank 1 = N+1 blocks, bank 2 = N
     blocks) move out of the SH4-shared block 0x11837ba0 into the L2 gap at NEW_BANK: every "base + offset" and absolute
     reference is re-pointed; the SH4-facing command words and the parameter tail stay where the SH4 expects them
     (the SH4 reads five bank fields through literals - patched on the SH4 side).

usage: port8.py <app in> <app out> [--report file]     (also importable: build_patches(app) -> [(ddr addr, old, new)], report)
"""
import hashlib
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c6x

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, '..', 'docs')
DSP_BLOB, DSP_DDR, DSP_LEN = 0xe770, 0xc0000000, 0x5f000
# the DSP image inside the MAIN app: the DDR program (uploaded to 0xc0000000) and the L2-resident segment (header at app
# +0x1000 = {size 0x4010, 0, load address 0x11801da0, -0x1da0}; ISR / hot helpers, references the stream tables)
SEGMENTS = [('ddr', DSP_BLOB, DSP_DDR, DSP_LEN), ('l2', 0x1010, 0x11801da0, 0x4010)]
N_OLD, N_NEW = 4, 9
OK = set()                 # instruction addresses whose text is allowed to differ from the stock program (final check)

# ------------------------------------------------------------------------------------------------- 1. L2 tables ----
CAVE = 0xc0057c00        # code cave: end of the 0xff gap 0xc0051e00..0xc0058000 between DDR program sections
NEW_BASE = 0x1182f000      # (the first layout; MP3 decoder memory - see layout())
# H18 (MK2 start wait, bounded): skipped-start counter and its limit.  2756 output blocks of 16 samples (the EDMA ISR's
# per-block call, ~2756/s at 44.1 kHz) = ~1 s, ~0.92 s at 48 kHz.  The counter word is free L2 between S8' (ends
# 0x1182ddb0), the 36 bytes a no-match S8[20] read touches (0x1182ddb0..0x1182ddd3) and the scalar block 0x1182dde8.
H18_LIMIT = 2756
H18_CNT = 0x1182ddd8
FREE = [(0x1182dadc, 0x1182dde8), (0x1182dee8, 0x1182e0a0), (0x1182e338, 0x1182e504),      # the tables' old places
        (0x1183a6a0, 0x1183aca8), (0x1183acb0, 0x1183bde0)]                               # the shared stretch (see PCM16_END)
# The "unused" shared stretch is the tail of the DSP's first input buffer (0x118381e0..0x1183bde0, shared +1600): the
# SH4 writes each PCM chunk there (4 CD frames: 16 bit 9408 B at 44.1 kHz, 10240 B at 48 kHz; 24 bit 14112 / 15360 B, the
# whole buffer).  MP3 / AAC chunks are <= 8192 B.  Nothing of ours may sit below the end of the largest 16-bit chunk;
# 24-bit PCM never reaches the DSP on route B (src/cpudec hands it to the engine as 16 bit).  A table in this
# stretch gets overwritten: with S6 at 0x1183a6a0 every 48 kHz chunk overwrites 832 bytes of it, and 24-bit chunks
# overwrite S6, the status blocks and S10 and the DSP stops: E-8302 (000B).
PCM16_END = 0x118381e0 + 2560 * 4
PLACE = {'S8': 0x1182dae0, 'S9': 0x1182df00, 'S3': 0x1182dfa0, 'S1': 0x1182e044,
         'S4': 0x1182e340, 'S5': 0x1182e3e0, 'S2': 0x1182e480,
         'S10': 0x1183b680, 'S6': 0x1183b9e0}                                             # S11 = S10 + 504
# (name, old start, old size, new size, MK2 start of the same table, notes)
TABLES = [
    ('S1', 0x1182dadc, 0x2c, 0x54, 0x1182c95c, 'word per stream (2N+2) after a pre-increment base word; MK2-relative refs (slot N, 2N+1)'),
    ('S2', 0x1182db08, 0x10, 0x18, 0x1182c9b0, 'byte per stream (2N+2), padded'),
    ('S3', 0x1182db18, 0x50, 0xa0, 0x1182c9c8, '16 x (N+1)'),
    ('S4', 0x1182db68, 0x50, 0xa0, 0x1182ca68, '16 x (N+1)'),
    ('S5', 0x1182dbb8, 0x50, 0xa0, 0x1182cb08, '16 x (N+1): init sploop at 0xc0032e38 writes ILC+4 = N+1 entries; entry N (0x1182dbf8) is '
                                              'referenced on its own (MK2 0x1182cb98)'),
    ('S6', 0x1182dc08, 0x1e0, 0x3c0, 0x1182cba8, '48 x (2N+2) (memset 480 -> 960 at 0xc0032da8)'),
    # 0x1182dde8..0x1182dee8 (incl. 0x1182de30..de68) is a block of scalar state words, NOT a per-slot table: the code reads it
    # through the block base with fixed offsets (+76..+136) and the MK2 keeps every offset below +120 unchanged (it inserts 60
    # bytes of MK2-only data at +120).  It stays where it is.
    ('S8', 0x1182dee8, 0x168, 0x2d0, 0x1182d0a0, '36 x (2N+2) (memset 360 -> 720); slot-N refs df78/df7c -> entry 9'),
    ('S9', 0x1182e050, 0x50, 0xa0, 0x1182d370, '8 x (2N+2) (memset 80 -> 160); walked from S9-8 (0x1182e048)'),
    ('S10', 0x1182e338, 0x118, 0x1f8, 0x1182d4a8, '8-byte header + 22 x (2N+5) (init sploop 0xc0038f68); entry 2N+4 runs 2 bytes into '
                                                '"S11+0..15", exactly as in the MK2 (S11 = S10 + 504 there)'),
    ('S11', 0x1182e450, 0xb2, 0x154, 0x1182d6a0, 'base-16 + decode table 16 x (2N+2) from +16 (init sploop 0xc0038ffc); +336/+338: the '
                                               'two halfwords 0x1182e500/e502 that follow the table (MK2 0x1182d7f0/d7f2)'),
]
OVERRIDES = {                       # constant -> (table, offset from that table's new start)
    0x1182e048: ('S9', -8),          # pre-increment walk of S9 (loop at 0xc0035d8c)
    0x1182db07: ('S2', -1),          # pre-increment byte walk of S2 (per-stream walk 0xc0034b0c, `ldb *++a14(1)`): stock S2 - 1
                                     # = the last byte of stock S1, and the MK2 keeps it at MK2 S2 - 1 (0x1182c9af) = MK2 S1's
                                     # last byte too, so the MK2-relative rule mapped it to S1' + 0x53 (0x1182e093): the walk
                                     # read 0x1182e094.. (and zeroed bytes of the busy block 0x1182e0a0..) instead of the S2
                                     # "re-registered while in service" flags, which nothing then cleared
    0x1182e070: ('S9', 9 * 8),       # S9 entry N (stream N), read when the walk reaches stream 2N+1 (0xc0035db8; MK2 0x1182d3b8)
    0x1182e098: ('S9', 19 * 8),      # S9 entry 2N+1, cleared in the same case (0xc0035dc8)
    0x1182df78: ('S8', 9 * 36),      # entry N of S8 (slot N = cue point), 0xc00367e8
    0x1182df7c: ('S8', 9 * 36 + 4),  # entry N of S8 + 4, 0xc0032874
    0x1182e500: ('S11', 336),        # halfword after the decode table (buffer-pool count, 0xc0038e24/ed8, L2 0x1180494c/68)
    0x1182e502: ('S11', 338),        # halfword after it (0xc0038854)
}


class Image:
    """All DSP segments of the app with their decoders."""

    def __init__(self, app):
        self.blobs = {}
        self.dis = {}
        for name, off, base, length in SEGMENTS:
            pad = (-length) % 32
            b = c6x.Blob(app[off:off + length] + b'\0' * pad, base)
            self.blobs[name] = b
            self.dis[name] = c6x.Dis(b)

    def seg(self, addr):
        for name, off, base, length in SEGMENTS:
            if base <= addr < base + length:
                return name
        raise KeyError('address %#x in no DSP segment' % addr)

    def blob(self, addr):
        return self.blobs[self.seg(addr)]

    def d(self, addr):
        return self.dis[self.seg(addr)]


def layout():
    """Where the enlarged tables go.  The first layout packed them into "the unreferenced L2 gap" at
    0x1182f000, which the MP3 decoder uses as working memory (DSP stores from 0x1182ea00 up while an MP3 plays: the
    player hung on every MP3).  Now only memory that is free in every mode (DSP store watch, stock program, MP3 + AIFF):
      * the tables' own old places, freed by the move: 0x1182dadc..0x1182dde8 (old S1..S6), 0x1182dee8..0x1182e0a0 (old
        S8/S9), 0x1182e338..0x1182e504 (old S10/S11, incl. the two halfwords after the decode table); the scalar block
        0x1182dde8..0x1182dee8 and the busy 0x1182e0a0..0x1182e338 between them stay as they are;
      * the shared stretch 0x1183a6a0..0x1183bde0 above PCM16_END (the input buffer's tail that only 24-bit PCM reaches;
        the DSP word pair at 0x1183aca8, port8's status blocks NEW_BANK 0x1183ad20..0x1183b668 and route B's DUMMY words
        0x1183aa00..0x1183aa70 sit there too).
    S11 stays at S10 + 504 (S10's last entry overlaps S11+0..15, as in the MK2).  S9 no longer follows S8: its walk only
    forms the address S9-8 and pre-increments before the first access (OVERRIDES)."""
    plan = {}
    for name, old, osz, nsz, mk2, note in TABLES:
        a = PLACE[name] if name != 'S11' else plan['S10'][2] + plan['S10'][3]
        plan[name] = (old, osz, a, nsz, mk2)
    spans = sorted((v[2], v[2] + v[3], k) for k, v in plan.items())
    for (a0, a1, n0), (b0, b1, n1) in zip(spans, spans[1:]):
        assert a1 <= b0 or n0 + n1 in ('S10S11', 'S11S10'), 'tables %s and %s overlap' % (n0, n1)
    for a0, a1, n in spans:
        # every table keeps its stock address modulo 8: the program accesses some of them with LDDW / STDW, which on the C674x
        # ignore address bits 2..0 (the emulator does not).  S1 is 4 mod 8 in the stock 700 (0x1182dadc) and the MK2
        # (0x1182c95c), so the reset's `stdw *+b8(0..32)` from S1+4 is aligned there; at 0x1182e040 (0 mod 8) those
        # stores would hit S1's base word..S1[8] on the real DSP and never S1[9].
        assert a0 % 8 == plan[n][0] % 8, 'table %s at %#x changes its address mod 8 (stock %#x)' % (n, a0, plan[n][0])
        assert (a0 % 32 == 0 or n in ('S11', 'S1')) and any(lo <= a0 and a1 <= hi for lo, hi in FREE), \
            'table %s %#x..%#x outside the free L2' % (n, a0, a1)
        assert not (a0 < NEW_BANK + 18 * 132 and NEW_BANK < a1), 'table %s overlaps the status blocks' % n
        assert a1 <= 0x1182f000 or a0 >= PCM16_END, 'table %s %#x..%#x is reached by 16-bit PCM input' % (n, a0, a1)
    assert NEW_BANK >= PCM16_END and NEW_BANK + 18 * 132 <= 0x1183bde0
    return plan


def mk2_images():
    img = {}
    for l in open(os.path.join(DOCS, 'dsp_align_700_mk2.txt')):
        m = re.match(r'([0-9a-f]{8}) -> ([0-9a-f]{8})', l)
        if m:
            img.setdefault(int(m.group(1), 16), set()).add(int(m.group(2), 16))
    return img


def consts():
    out = []
    for l in open(os.path.join(DOCS, 'dsp_consts_700.txt')):
        p = l.split()
        if len(p) >= 3:
            try:
                out.append((int(p[0], 16), p[1], int(p[2], 16)))
            except ValueError:
                pass
    return out


def new_table_addr(val, plan, img):
    if val in OVERRIDES:
        name, off = OVERRIDES[val]
        return plan[name][2] + off
    for name, (old, osz, new, nsz, mk2) in plan.items():
        if old <= val < old + osz:
            for m in sorted(img.get(val, ())):
                if 0 <= m - mk2 < nsz:
                    return new + (m - mk2)           # the MK2 keeps this constant at this offset (end-relative refs etc.)
            return new + (val - old)
    return None


def repoint(blob, pc, val, nv):
    """Re-point the 32-bit mvk/mvkh pair whose mvkh is at `pc` from `val` to `nv`; returns the mvk address."""
    w = blob.word(pc)
    assert (w >> 2) & 0x1f == 0x1a and ((w >> 7) & 0xffff) == (val >> 16), 'no mvkh for %#x at %#x' % (val, pc)
    dst = (w >> 23) & 0x1f
    blob.set_word(pc, (w & ~(0xffff << 7)) | ((nv >> 16) << 7))
    for back in range(4, 68, 4):
        p = pc - back
        w2 = blob.word(p)
        if (w2 >> 2) & 0x1f == 0x0a and (w2 >> 23) & 0x1f == dst and ((w2 >> 7) & 0xffff) == (val & 0xffff) and (w2 & 2) == (w & 2):
            blob.set_word(p, (w2 & ~(0xffff << 7)) | ((nv & 0xffff) << 7))
            OK.update((p, pc))
            return p
    raise AssertionError('no mvk partner for %#x before %#x' % (val, pc))


# Constants that are a table address at some sites and a scalar at others: re-pointed per site (mvkh pc).  0x1182dec4 is
# stock S8 - 36 (the base of `ldw *++bN(36)` walks over S8) in the S8 position-match function 0xc00360e4 (a [!a0] and an
# [a0] mvk/mvkh pair) and in the slot command handler's op-6 loop 0xc004778c, where the MK2 uses its own S8 - 36
# (0x1182d07c, MK2 0xc0036a40.. / 0xc0048f44, dsp_align_700_mk2.txt: delta -0xe48, not the scalar block's -0xe44); at
# c00003ac, c0001ff8, c00020b8, c00039f4, c0004060, c0004664, c000478c the same word is a real scalar flag (ldw *+aN(0),
# cmpeq 1) and stays.  Left unrelocated, those two walks would read 0x1182dee8 + 36k (S9, S3, S1 and the
# busy block with the EDMA audio buffers) instead of S8.
SITE_OVERRIDES = [(0xc0036108, 0x1182dec4, 'S8', -36), (0xc003610c, 0x1182dec4, 'S8', -36), (0xc0047790, 0x1182dec4, 'S8', -36)]


def relocate_tables(image, report):
    plan = layout()
    img = mk2_images()
    n = 0
    for pc, reg, val in consts():
        nv = new_table_addr(val, plan, img)
        if nv is None:
            continue
        p = repoint(image.blob(pc), pc, val, nv)
        report.append('TABLE   %08x/%08x  %s  %08x -> %08x' % (p, pc, reg, val, nv))
        n += 1
    for pc, val, name, off in SITE_OVERRIDES:
        nv = plan[name][2] + off
        p = repoint(image.blob(pc), pc, val, nv)
        report.append('TABLE   %08x/%08x  site  %08x -> %08x (%s%+d)' % (p, pc, val, nv, name, off))
        n += 1
    report.insert(0, 'tables: ' + ' '.join('%s %08x->%08x(%d)' % (nm, o, nw, nsz) for nm, (o, osz, nw, nsz, mk2) in plan.items())
                  + '  [%d constants]' % n)
    return plan


# ------------------------------------------------------------------------------------- 2./3./4. immediate sites ----
def load_sites():
    sites = []
    for l in open(os.path.join(DOCS, 'dsp_port8_sites.txt')):
        l = l.split('#', 1)[0].rstrip()
        if not l.strip():
            continue
        m = re.match(r'\s*([0-9a-f]{8})\s+(.*?)\s+=>\s+(.*?)(\s+split)?\s*$', l)
        assert m, 'bad site line: ' + l
        old = m.group(2)                 # 'sha:<16 hex>' = the stock text's hash (patch_site checks it)
        sites.append((int(m.group(1), 16), old if old.startswith('sha:') else c6x.norm(old), c6x.norm(m.group(3)),
                      bool(m.group(4))))
    return sites


NUM = re.compile(r'(?<![a-z0-9])(-?\d+)(?![a-z0-9])')
CMP_OPS = {'cmpeq': c6x.L_CMPEQ, 'cmpgt': c6x.L_CMPGT, 'cmpgtu': c6x.L_CMPGTU, 'cmplt': c6x.L_CMPLT, 'cmpltu': c6x.L_CMPLTU}
INSN = re.compile(r'(\[!?[ab]\d\] )?(\w+) \.([LSDM][12])(X?) (.*)$')


def isolate(blob, dis, addr, report):
    """Give the instruction at `addr` its own execute packet (used when a unit conflict appears after re-encoding)."""
    ep = dis.ep(addr)
    addrs = [a for a, t, u in ep]
    i = addrs.index(addr)
    if i > 0:
        blob.set_pbit(addrs[i - 1], 0)
    if blob.pbit(addr):
        blob.set_pbit(addr, 0)
    report.append('SPLIT   %08x  now its own execute packet (was with %s)' % (addr, ' / '.join(t for a, t, u in ep if a != addr)))


def patch_site(blob, dis, addr, old, new, split, report):
    cur = c6x.norm(dis.text(addr))
    if old.startswith('sha:'):          # the stock text is pinned by its hash: take it from the app
        assert hashlib.sha256(cur.encode()).hexdigest()[:16] == old[4:], 'site %08x: expected %s, found "%s"' % (addr, old, cur)
        old = cur
    assert cur == old, 'site %08x: expected "%s", found "%s"' % (addr, old, cur)
    OK.add(addr)
    po, pn = INSN.match(old), INSN.match(new)
    assert po and pn and po.group(1) == pn.group(1), (old, new)
    unit_change = po.group(3) != pn.group(3)
    if blob.is_compact(addr):
        h = blob.half(addr)
        assert po.group(2) == 'mvk' and pn.group(2) == 'mvk', 'no compact encoder for %08x: %s' % (addr, old)
        reg = re.search(r',([ab]\d+)$', new).group(1)
        val = int(NUM.findall(pn.group(5))[0])
        c = c6x.smvk16(c6x.reg_num(reg), reg[0] == 'b', val) if pn.group(3)[0] == 'S' else c6x.lx5_16(c6x.reg_num(reg), reg[0] == 'b', val)
        blob.set_half(addr, c)
        got = c6x.norm(dis.text(addr))
        assert got == new, 'compact encoding mismatch at %08x: got "%s" want "%s"' % (addr, got, new)
        report.append('IMM16   %08x  %04x->%04x  %s => %s' % (addr, h, c, old, new))
    else:
        w = blob.word(addr)
        cands = []
        if po.group(2) == 'mvk' and pn.group(2) == 'mvk' and unit_change and pn.group(3)[0] == 'S':
            reg = re.search(r',([ab]\d+)$', new).group(1)
            val = int(NUM.findall(pn.group(5))[0])
            cands.append((w & 0xf0000000) | c6x.mvk32(c6x.reg_num(reg), reg[0] == 'b', val) | (w & 1))
        if po.group(2) in CMP_OPS and pn.group(2) in CMP_OPS:
            cst = int(NUM.findall(pn.group(5))[0])
            if po.group(2) != pn.group(2) or not (-16 <= cst < 16):
                cands.append(c6x.l_cmp_set(w, CMP_OPS[pn.group(2)], cst, pn.group(2) in ('cmpeq', 'cmpgt', 'cmplt')))
        if po.group(2) == pn.group(2) and not unit_change:
            no = [int(x) for x in NUM.findall(po.group(5))]
            nn = [int(x) for x in NUM.findall(pn.group(5))]
            diff = [(a, b) for a, b in zip(no, nn) if a != b]
            assert len(diff) == 1, (old, new)
            cands += c6x.imm_candidates(w, diff[0][0], diff[0][1])
        for c in cands:
            blob.set_word(addr, c)
            if c6x.norm(dis.text(addr)) == new:
                report.append('IMM32   %08x  %08x->%08x  %s => %s' % (addr, w, c, old, new))
                break
        else:
            blob.set_word(addr, w)
            raise AssertionError('no encoding found for %08x: %s => %s' % (addr, old, new))
    if unit_change:
        others = [u for a, t, u in dis.ep(addr) if a != addr]
        if pn.group(3) in others:
            assert split, 'unit %s busy in the packet of %08x (%s) and no split allowed' % (pn.group(3), addr, others)
            isolate(blob, dis, addr, report)
        else:
            assert not split, 'split requested at %08x but no unit conflict' % addr


# ------------------------------------------------------------------------------------------------ 4b. hard sites ----
def probe(blob, dis, text, lo=0xc0000000, hi=0xc0050000, compact=None):
    """Find an instruction with exactly this text in the stock program; returns (addr, raw word or halfword)."""
    addrs = [a for a in blob.insn_addrs(lo, hi) if compact is None or blob.is_compact(a) == compact]
    txt = dis.decode(addrs)
    for a in addrs:
        if c6x.norm(txt[a]) == text:
            return a, (blob.half(a) if blob.is_compact(a) else blob.word(a))
    raise AssertionError('no instruction "%s" in the program' % text)


def hard_sites(blob, dis, report):
    def expect(addr, text):
        cur = c6x.norm(dis.text(addr))
        assert cur == c6x.norm(text), 'hard site %08x: expected "%s", found "%s"' % (addr, text, cur)

    def HI(addr):            # the 16-bit field of the mvkh at addr, as the disassembler prints it (the relocated table's high half)
        return ((blob.word(addr) >> 7) & 0xffff) << 16

    def check(addr, text):
        got = c6x.norm(dis.text(addr))
        assert got == c6x.norm(text), 'hard site %08x: got "%s", want "%s"' % (addr, got, text)

    # H1  0xc0037b8c: `[a0] bnop X,4 || [a0] mvk .S2 lo,b4 || [a0] mvk .L2 10,b2 ; [a0] mvkh hi,b4`  (32-bit words)
    #     -> `[a0] bnop X,3 || [a0] mvk .S2 lo,b4 ; [a0] mvkh hi,b4 ; [a0] mvk .S2 20,b2`   (the MK2 compiler's order:
    #     the 16-bit S form holds 20, the branch keeps 5 delay slots = 3 nops + the two single packets)
    expect(0xc0037b8c, '[a0] bnop .S1 0xc0037c58,4')
    expect(0xc0037b94, '[a0] mvk .L2 10,b2')
    expect(0xc0037b98, '[a0] mvkh .S2 %d,b4' % HI(0xc0037b98))   # high half of the relocated table address
    bnop, mvk10, mvkh = blob.word(0xc0037b8c), blob.word(0xc0037b94), blob.word(0xc0037b98)
    blob.set_word(0xc0037b8c, (bnop & ~(0x7 << 13)) | (3 << 13))
    blob.set_pbit(0xc0037b90, 0)
    blob.set_word(0xc0037b94, mvkh & ~1)
    blob.set_word(0xc0037b98, ((mvk10 & 0xf0000000) | c6x.mvk32(2, True, 20)) & ~1)
    check(0xc0037b8c, '[a0] bnop .S1 0xc0037c58,3')
    check(0xc0037b94, '[a0] mvkh .S2 %d,b4' % HI(0xc0037b94))
    check(0xc0037b98, '[a0] mvk .S2 20,b2')
    OK.update((0xc0037b8c, 0xc0037b94, 0xc0037b98))
    report.append('HARD    c0037b8c  bnop 4->3; mvk.L2 10,b2 -> mvk.S2 20,b2 after the mvkh (MK2 order)')

    # H3  0xc003b628: compact pair `mvk .L2 11,b4 | mv .S2 b4,b6` (ILC 11 -> 21 for the stream-table sploop; b6 must still get
    #     the OLD b4 in the same cycle) -> `mvk .S2 21,b4 | mv .L2 b4,b6` (units swapped, same packet).
    expect(0xc003b628, 'mvk .L2 11,b4')
    expect(0xc003b62a, 'mv .S2 b4,b6')
    _, mv_l2 = probe(blob, dis, 'mv .L2 b4,b6', compact=True)
    blob.set_half(0xc003b628, c6x.smvk16(4, True, 21))
    blob.set_half(0xc003b62a, mv_l2)
    check(0xc003b628, 'mvk .S2 21,b4')
    check(0xc003b62a, 'mv .L2 b4,b6')
    OK.update((0xc003b628, 0xc003b62a))
    report.append('HARD    c003b628  mvk.L2 11 | mv.S2 -> mvk.S2 21 | mv.L2')

    # H4  0xc00367e4..fa (reset of the special entries N and 2N+1 in S1 and S8):
    #     stock: stw 0,S1+16 ; a3 = S8+144 ; stw 0,*a3 ; [stw 0,S1+36 | mvk 180,b5] ; [add b5,a3,b5 | stw 0,*b5]
    #     new:   [stw 0,S1+36 | mvk .S1 90,a5] ; a3 = S8'+324 (table relocation) ; stw 0,*a3 ; stw 0,S1+76 ; stw 0,*+a3[a5]
    #     (S1 entries are words: N -> 9, 2N+1 -> 19; S8 entries are 36 bytes: +360 = 90 words via a register offset, since
    #     neither 360 nor 76 fits the compact forms the stock code uses; same cycle count)
    expect(0xc00367e4, 'stw .D2T2 b4,*+b5(16)')
    expect(0xc00367f0, 'stw .D1T2 b4,*+a3(0)')
    expect(0xc00367f4, 'stw .D2T2 b4,*+b5(36)')
    expect(0xc00367f6, 'mvk .S2 180,b5')
    expect(0xc00367f8, 'add .L2X b5,a3,b5')
    expect(0xc00367fa, 'stw .D2T2 b4,*+b5(0)')
    d_off = lambda w, nbytes: (w & ~(0x1f << 13)) | ((nbytes // 4) << 13)     # D-unit ucst5 word offset (bits 13..17)
    stw16 = blob.word(0xc00367e4)
    stw36_c = blob.half(0xc00367f4)
    _, stw_ix = probe(blob, dis, 'stw .D1T2 b4,*+a3[a4]', compact=False)
    blob.set_compact(0xc00367e4, True)
    blob.set_half(0xc00367e4, stw36_c)
    blob.set_half(0xc00367e6, c6x.smvk16(5, False, 90))
    blob.set_pbit(0xc00367e4, 1)
    blob.set_pbit(0xc00367e6, 0)
    blob.set_compact(0xc00367f4, False)
    blob.set_word(0xc00367f4, d_off(stw16, 76) & ~1)
    blob.set_compact(0xc00367f8, False)
    blob.set_word(0xc00367f8, ((stw_ix & ~(0x1f << 13)) | (5 << 13)) & ~1)
    check(0xc00367e4, 'stw .D2T2 b4,*+b5(36)')
    check(0xc00367e6, 'mvk .S1 90,a5')
    check(0xc00367f0, 'stw .D1T2 b4,*+a3(0)')
    check(0xc00367f4, 'stw .D2T2 b4,*+b5(76)')
    check(0xc00367f8, 'stw .D1T2 b4,*+a3[a5]')
    ep = [u for a, t, u in dis.ep(0xc00367e4)]
    assert sorted(ep) == ['D2', 'S1'], ep
    OK.update((0xc00367e4, 0xc00367e6, 0xc00367f4, 0xc00367f6, 0xc00367f8, 0xc00367fa))
    report.append('HARD    c00367e4  S1[N]/S1[2N+1]/S8[N]/S8[2N+1] reset rewritten for the 9-slot tables')

    # H5  0xc0034bd0: compact pair `cmpeq .L1 4,a3,a0 | stw .D2T1 a0,*+b15(8)` then `[a0] bnop X,5` (slot == N test; the compact
    #     compare holds 3 bits only) -> 32-bit `cmpeq .L1 9,a3,a0`, then the pair `stw | [a0] bnop X,5` (compact Sbs7c branch,
    #     displacement from the packet start; the packet header gets the BR bit). Same cycles, MK2 order (stw || bnop).
    expect(0xc0034bd0, 'cmpeq .L1 4,a3,a0')
    expect(0xc0034bd2, 'stw .D2T1 a0,*+b15(8)')
    expect(0xc0034bd4, '[a0] bnop .S1 0xc0034c0c,5')
    stw_h = blob.half(0xc0034bd2)
    fp, h = blob.header(0xc0034bd0)
    h = (h & ~(1 << 25) & ~0x3f00) | (1 << 26) | (1 << 15) | (1 << 10)     # word 4 32-bit, word 5 compact, BR, p[10]=1
    blob.set_word(fp + 28, h)
    cmp_t = 0x01908a58                      # stock `cmpeq .L1 4,a4,a3` (0xc0046ec8): dst 23..27, src2 18..22, scst5 13..17
    blob.set_word(0xc0034bd0, (cmp_t & ~((0x1f << 23) | (0x1f << 18) | (0x1f << 13) | 1)) | (3 << 18) | (9 << 13))
    blob.set_half(0xc0034bd4, stw_h)
    blob.set_half(0xc0034bd6, (5 << 13) | (((0xc0034c0c - fp) // 2) << 6) | 0x2a)
    for a, t in ((0xc0034bc0, 'ldw .D1T1 *+a13(0),a0'), (0xc0034bc4, '[!a0] mvk .L1 0,a11'), (0xc0034bc8, '[a0] mvk .L2 1,b5'),
                 (0xc0034bca, 'nop 1'), (0xc0034bcc, '[a0] or .L1X 0,b5,a11'), (0xc0034bd0, 'cmpeq .L1 9,a3,a0'),
                 (0xc0034bd4, 'stw .D2T1 a0,*+b15(8)'), (0xc0034bd6, '[a0] bnop .S1 0xc0034c0c,5')):
        check(a, t)
    assert blob.pbit(0xc0034bd4) == 1 and blob.pbit(0xc0034bd6) == 0 and blob.pbit(0xc0034bd0) == 0
    OK.update((0xc0034bd0, 0xc0034bd2, 0xc0034bd4, 0xc0034bd6))
    report.append('HARD    c0034bd0  compact cmpeq 4 | stw ; bnop -> 32-bit cmpeq 9 ; stw | compact bnop')

    # H6..H10  `slot + (N+1)` in the audio-engine core, where the stock code uses a compact 3-bit `add 5` whose field cannot
    #          hold 10 (the MK2 compiler emitted 32-bit adds). Each packet is rebuilt with identical cycle counts:
    # H6  0xc0008374: `[b0] ldw *+a4(0),a0` ; [nop 3 | mvk 0,b4] ... `[!a0] bnop | add 5,a3,a3` (0xc00083a6, also the target of
    #     `[!b0] bnop 0xc00083a6,1` at 0xc0008370): an extra `add .L1 5,a3,a3` goes into the branch's delay slots next to the load
    #     (compact pair, same cycle), so every path that reaches 0xc00083a6 arrives with a3 + 5 and leaves with a3 + 10.
    #     (The load loses its [b0] predicate: a4 is a valid record pointer on both paths and a0 is dead on the other one.)
    expect(0xc0008374, '[b0] ldw .D1T1 *+a4(0),a0')
    expect(0xc00083a6, 'add .L1 5,a3,a3')
    blob.set_compact(0xc0008374, True)
    blob.set_half(0xc0008374, 0x000c)        # compact `ldw .D1T1 *+a4(0),a0` (Doff4, from the encoding catalogue)
    blob.set_half(0xc0008376, 0xa5b0)        # compact `add .L1 5,a3,a3`
    blob.set_pbit(0xc0008374, 1)
    blob.set_pbit(0xc0008376, 0)
    check(0xc0008374, 'ldw .D1T1 *+a4(0),a0')
    check(0xc0008376, 'add .L1 5,a3,a3')
    check(0xc0008378, 'nop 3')
    OK.update((0xc0008374, 0xc0008376))
    report.append('HARD    c0008374  extra add 5,a3,a3 in the branch delay slots (slot + N+1 for all paths into c00083a6)')

    # H7  0xc0000ef4: [nop 2 | add .L1 5,a3,a4 || mvk b4] after `[!a0] bnop X,3`: the word becomes the 32-bit `add .L1 10,a3,a4`
    #     and the branch absorbs the two nop cycles (bnop ,5): the add still runs only on the fall-through path, same timing.
    expect(0xc0000ef0, '[!a0] bnop .S1 0xc0000fec,3')
    expect(0xc0000ef4, 'nop 2')
    expect(0xc0000ef6, 'add .L1 5,a3,a4')
    w = blob.word(0xc0000ef0)
    blob.set_word(0xc0000ef0, (w & ~(0x7 << 13)) | (5 << 13))
    blob.set_compact(0xc0000ef4, False)
    blob.set_word(0xc0000ef4, 0x020d4058 | 1)       # `add .L1 10,a3,a4` (MK2 word 0xc0000eb8), parallel with the mvk
    check(0xc0000ef0, '[!a0] bnop .S1 0xc0000fec,5')
    check(0xc0000ef4, 'add .L1 10,a3,a4')
    assert blob.pbit(0xc0000ef4) == 1
    OK.update((0xc0000ef0, 0xc0000ef4, 0xc0000ef6))
    report.append('HARD    c0000ef4  nop 2 | add 5 -> bnop ,5 + 32-bit add 10,a3,a4')

    # H8  0xc00014aa: the filler `nop 1` after `shl a3,4,a5` becomes `add .L1 5,a3,a3`, so the compact `add .L1 5,a3,a4` at
    #     0xc00014c0 yields slot + 10 (a3 is dead afterwards; the other path at 0xc00015d0 rewrites a3 first).
    expect(0xc00014a8, 'shl .S1 a3,4,a5')
    expect(0xc00014aa, 'nop 1')
    expect(0xc00014c0, 'add .L1 5,a3,a4')
    blob.set_half(0xc00014aa, 0xa5b0)
    check(0xc00014aa, 'add .L1 5,a3,a3')
    OK.add(0xc00014aa)
    report.append('HARD    c00014aa  filler nop -> add 5,a3,a3 (then add 5,a3,a4 = slot + 10)')

    # H9  0xc0001888/0xc000188c: `[a0] bnop X,5 ; ldw *+b11(0),b6 ; mvk b7 ; mvkh b7 ; [nop 2 | add .L2 5,b6,b4]`: the load moves
    #     in front of the branch (its 5 nops now cover the load latency), the pair becomes the 32-bit `add .L2 10,b6,b4`.
    #     The other path (0xc0001be0) calls out and leaves; b6 is caller-saved there.
    expect(0xc0001888, '[a0] bnop .S1 0xc0001be0,5')
    expect(0xc000188c, 'ldw .D2T2 *+b11(0),b6')
    expect(0xc0001898, 'nop 2')
    expect(0xc000189a, 'add .L2 5,b6,b4')
    wb, wl = blob.word(0xc0001888), blob.word(0xc000188c)
    blob.set_word(0xc0001888, wl & ~1)
    blob.set_word(0xc000188c, wb & ~1)
    blob.set_compact(0xc0001898, False)
    blob.set_word(0xc0001898, 0x0219405a)           # `add .L2 10,b6,b4` (MK2 word 0xc0001894)
    check(0xc0001888, 'ldw .D2T2 *+b11(0),b6')
    check(0xc000188c, '[a0] bnop .S1 0xc0001be0,5')
    check(0xc0001898, 'add .L2 10,b6,b4')
    OK.update((0xc0001888, 0xc000188c, 0xc0001898, 0xc000189a))
    report.append('HARD    c0001888  ldw before the bnop; nop 2 | add 5 -> 32-bit add 10,b6,b4')

    # H10 0xc0001af0: [mv a4,a0 | [a0] bnop X,5] ; ldw *+b10(0),b6 ; mvk b7 ; mvkh b7 ; [nop 2 | add .L2 5,b6,b4] -> the load
    #     moves in front of the pair (the compact branch displacement is packet-relative, so the pair can move inside its packet),
    #     the nop/add pair becomes the 32-bit `add .L2 10,b6,b4`.
    expect(0xc0001af0, 'mv .L1 a4,a0')
    expect(0xc0001af2, '[a0] bnop .S1 0xc0001be0,5')
    expect(0xc0001af4, 'ldw .D2T2 *+b10(0),b6')
    expect(0xc0001b04, 'nop 2')
    expect(0xc0001b06, 'add .L2 5,b6,b4')
    hmv, hbn, wl = blob.half(0xc0001af0), blob.half(0xc0001af2), blob.word(0xc0001af4)
    fp, h = blob.header(0xc0001af0)
    h = (h & ~(1 << 25) & ~(0xf << 8)) | (1 << 26)      # word 4 32-bit, word 5 compact, p-bits of halves 8..11 cleared
    blob.set_word(fp + 28, h)
    blob.set_word(0xc0001af0, wl & ~1)
    blob.set_half(0xc0001af4, hmv)
    blob.set_half(0xc0001af6, hbn)
    blob.set_compact(0xc0001b04, False)
    blob.set_word(0xc0001b04, 0x0219405a)
    check(0xc0001af0, 'ldw .D2T2 *+b10(0),b6')
    check(0xc0001af4, 'mv .L1 a4,a0')
    check(0xc0001af6, '[a0] bnop .S1 0xc0001be0,5')
    check(0xc0001b04, 'add .L2 10,b6,b4')
    OK.update((0xc0001af0, 0xc0001af2, 0xc0001af4, 0xc0001af6, 0xc0001b04, 0xc0001b06))
    report.append('HARD    c0001af0  ldw before the mv|bnop pair; nop 2 | add 5 -> 32-bit add 10,b6,b4')

    # H11 0xc003b600 (free-stream picker, returns the first stream no table uses): its local "stream in use" array holds one
    #     byte per stream (2N+2).  Stock: 24-byte frame, zeroed by `stdw b5:b4,*+b15(8)` (8 bytes) plus a sploopd 1 of
    #     ILC+4 = 5 byte stores at b15+16 -> b15+8..20, the scan (bound 13) reads 12 bytes.  The port's marking loops (H3,
    #     c003b66c) and the scan (c003b700, bound 23 -> 22 bytes) cover 20 streams: MK2 (c003c180) uses a 32-byte frame and
    #     zeroes b15+8..30.  Here: frame `subaw .D2 b15,8,b15` (32 bytes), ILC 1 -> 11 (15 byte stores at b15+16..30, the same
    #     bytes as the MK2), epilogue `addk .S2 32,b15`.
    expect(0xc003b600, 'subaw .D2 b15,6,b15')
    expect(0xc003b606, 'mvk .L2 1,b4')
    expect(0xc003b738, 'addk .S2 24,b15')
    assert blob.is_compact(0xc003b600) and blob.is_compact(0xc003b606) and not blob.is_compact(0xc003b738)
    blob.set_half(0xc003b600, 0x0df7)                       # compact `subaw .D2 b15,8,b15` (catalogue of 16-bit forms)
    blob.set_half(0xc003b606, c6x.lx5_16(4, True, 11))
    w = blob.word(0xc003b738)
    for cand in c6x.imm_candidates(w, 24, 32):
        blob.set_word(0xc003b738, cand)
        if c6x.norm(dis.text(0xc003b738)) == 'addk .S2 32,b15':
            break
    check(0xc003b600, 'subaw .D2 b15,8,b15')
    check(0xc003b606, 'mvk .L2 11,b4')
    check(0xc003b738, 'addk .S2 32,b15')
    OK.update((0xc003b600, 0xc003b606, 0xc003b738))
    report.append('HARD    c003b600  stream picker frame 24 -> 32 bytes, flag bytes b15+8..30 zeroed (ILC 1 -> 11), addk 32 (MK2 layout)')

    # H12 0xc0038fec/ff0 (decode-table init, sploopd 5 at 0xc0039000): ILC 9 -> 19 (2N+2 = 20 entries; trip count ILC+1).
    #     The packet is [mvkh .S2 hi,b9 || mvk .L2 9,b4 || 5 compact nop fillers]: S2 is taken and the L form holds at most 15,
    #     so the count gets its own cycle as the compact `mvk .S2 19,b4` (+1 cycle in an init routine, right before the sploop;
    #     the previous loop's epilogue only gets more time).  The MK2 unrolled this loop x2 (c0039a54 `mvk 9`, 32-byte stride).
    expect(0xc0038fec, 'mvkh .S2 %d,b9' % HI(0xc0038fec))
    expect(0xc0038ff0, 'mvk .L2 9,b4')
    assert blob.is_compact(0xc0038ff0) and not blob.is_compact(0xc0038fec)
    blob.set_pbit(0xc0038fec, 0)
    blob.set_half(0xc0038ff0, c6x.smvk16(4, True, 19))
    check(0xc0038ff0, 'mvk .S2 19,b4')
    assert [m for m, _, _ in dis.ep(0xc0038fec)] == [0xc0038fec], dis.ep(0xc0038fec)
    assert [u for _, _, u in dis.ep(0xc0038ff0) if u] == ['S2'], dis.ep(0xc0038ff0)
    OK.update((0xc0038fec, 0xc0038ff0))
    report.append('HARD    c0038ff0  decode-table init ILC 9 -> 19: own cycle, compact mvk.S2 19,b4 (S2 busy with the mvkh)')

    # H13 0xc0038f5c/f64 (stream-table init, sploopd 7 at 0xc0038f68): ILC 12 -> 22 (2N+5 = 23 entries; trip count ILC+1).
    #     Packets [mvk .S2 lo,b8 || nop 1] ; [mvkh .S2 hi,b8 || mvk .L2 12,b20]: S2 is taken in both and the L form holds at
    #     most 15, so the filler nop becomes `mvk .L2 11,b20` and the count `add .L2 11,b20,b20` (same cycles, same units).
    assert re.fullmatch(r'mvk \.S2 -?\d+,b8', c6x.norm(dis.text(0xc0038f58))), dis.text(0xc0038f58)   # S10+8 low half (relocated)
    expect(0xc0038f5c, 'nop 1')
    expect(0xc0038f64, 'mvk .L2 12,b20')
    assert not blob.is_compact(0xc0038f5c) and not blob.is_compact(0xc0038f64)
    assert blob.pbit(0xc0038f5c) == 0 and blob.pbit(0xc0038f64) == 0
    w = blob.word(0xc0038f64)
    mvk11 = [c for c in c6x.imm_candidates(w, 12, 11)]
    for c in mvk11:
        blob.set_word(0xc0038f5c, c)
        if c6x.norm(dis.text(0xc0038f5c)) == 'mvk .L2 11,b20':
            break
    check(0xc0038f5c, 'mvk .L2 11,b20')
    add = None
    for a in blob.insn_addrs(0xc0030000, 0xc0050000):
        if blob.is_compact(a):
            continue
        cw = blob.word(a)
        if (cw >> 28) != 0:                       # unconditional templates only
            continue
        txt = dis.text(a)
        if re.fullmatch(r'add \.L2 -?\d+,b\d+,b\d+', c6x.norm(txt)):
            add = cw
            break
    assert add is not None, 'no 32-bit add .L2 scst5 template'
    add = (add & ~((0x1f << 23) | (0x1f << 18) | (0x1f << 13) | 1)) | (20 << 23) | (20 << 18) | (11 << 13)
    blob.set_word(0xc0038f64, add)
    check(0xc0038f64, 'add .L2 11,b20,b20')
    assert [u for _, _, u in dis.ep(0xc0038f58) if u] == ['S2', 'L2'], dis.ep(0xc0038f58)
    assert [u for _, _, u in dis.ep(0xc0038f60) if u] == ['S2', 'L2'], dis.ep(0xc0038f60)
    OK.update((0xc0038f5c, 0xc0038f64))
    report.append('HARD    c0038f5c  stream-table init ILC 12 -> 22: filler nop -> mvk.L2 11,b20 ; mvk.L2 12 -> add.L2 11,b20,b20')

    # H14 0xc0032da4 (S6 reset): the stock code clears S6 with memset(S6, 0, 480 -> 960) and then sets field +16 of the 2N+2
    #     entries to -1 with ten unrolled stores (0xc0032dd4..e24).  Those stores now cover entries 0..9 only; the MK2 runs a
    #     loop over all 20.  The memset call goes through a small routine in the 0xff gap between the DDR program sections
    #     (CAVE, no constant points there): it calls memset with the caller's arguments, then stores -1 to field +16 of entries
    #     10..19 and returns.  32-bit instructions only, one per execute packet, built from stock templates, decode-verified.
    plan = layout()
    s6 = plan['S6'][2]
    fp_call = 0xc0032da0
    expect(0xc0032da4, 'callp .S2 0xc003ccc0,b3')
    assert not blob.is_compact(0xc0032da4)
    def tmpl(regex, lo=0xc0030000, hi=0xc0050000):
        for a in blob.insn_addrs(lo, hi):
            if blob.is_compact(a):
                continue
            w = blob.word(a)
            if (w >> 28) != 0:
                continue
            if re.fullmatch(regex, c6x.norm(dis.text(a))):
                return a, w
        raise AssertionError('no 32-bit template for ' + regex)
    def with_disp(w, fp, target):
        d = (target - fp) >> 2
        assert -(1 << 20) <= d < (1 << 20)
        return (w & ~(0x1fffff << 7)) | ((d & 0x1fffff) << 7)
    callp_w = blob.word(0xc0032da4)                                          # the stock memset call itself (32-bit callp)
    _, stw_push = tmpl(r'stw \.D2T2 b3,\*b15--\(\d+\)')
    _, ldw_pop = tmpl(r'ldw \.D2T2 \*\+\+b15\(\d+\),b3')
    _, stw_post = tmpl(r'stw \.D1T1 a\d+,\*a\d+\+\+\(\d+\)')
    _, bnop_b3 = tmpl(r'bnop \.S2 b3,5')
    off = lambda w, k: (w & ~((0x1f << 13) | 1)) | ((k & 0x1f) << 13)          # ucst5 offset field (words), p-bit cleared
    words = [
        off(stw_push, 2),                                                     # stw  b3,*b15--(8)
        None,                                                                 # callp memset (filled below)
        c6x.mvk32(3, False, (s6 + 10 * 48 + 16) & 0xffff),                    # mvk  lo(&S6[10].f16),a3
        c6x.mvkh32(3, False, s6 + 10 * 48 + 16),                              # mvkh hi,a3
        c6x.mvk32(4, False, -1),                                              # mvk  -1,a4
    ]
    st = (stw_post & ~((0x1f << 23) | (0x1f << 18) | (0x1f << 13) | 1)) | (4 << 23) | (3 << 18) | (12 << 13)
    words += [st] * 10                                                        # stw  a4,*a3++(48)  x10 (entries 10..19)
    # the reset's own stores clear S1 / S2 for streams 0..9 only (stock count); the MK2 reset clears 0..19.
    # Streams 10..19 (bank 2) also get S1 = 0 (out of service) and S2 = 0 (no re-registration pending) here.
    s1_10, s2_10 = plan['S1'][2] + 4 + 4 * 10, plan['S2'][2] + 10
    _, stb_t = tmpl(r'stb \.D1T1 a\d+,\*\+a\d+\(\d+\)')
    stw1 = (stw_post & ~((0x1f << 23) | (0x1f << 18) | (0x1f << 13) | 1)) | (4 << 23) | (3 << 18) | (1 << 13)
    stbk = lambda k: (stb_t & ~((0x1f << 23) | (0x1f << 18) | (0x1f << 13) | 1)) | (4 << 23) | (3 << 18) | (k << 13)
    words += [c6x.mvk32(3, False, s1_10 & 0xffff), c6x.mvkh32(3, False, s1_10), c6x.mvk32(4, False, 0)]
    words += [stw1] * 10                                                      # stw  a4,*a3++(4)  x10 (S1[10..19] = 0)
    words += [c6x.mvk32(3, False, s2_10 & 0xffff), c6x.mvkh32(3, False, s2_10)]
    words += [stbk(k) for k in range(10)]                                     # stb  a4,*+a3(k)  (S2[10..19] = 0)
    words += [off(ldw_pop, 2), 0x00006000, bnop_b3 & ~1]                      # ldw *++b15(8),b3 ; nop 4 ; bnop b3,5
    while len(words) % 8:
        words.append(0)                                                       # nop 1 fillers up to the packet end
    cave = CAVE
    for a in range(cave, cave + 4 * len(words), 4):
        assert blob.word(a) == 0xffffffff, 'cave not free at %#x' % a
    for a in range(cave - 32, cave, 4):                                       # the packet before: nops, so no 0xff word
        assert blob.word(a) == 0xffffffff                                     # chains into the routine (p-bit)
        blob.set_word(a, 0)
    for i, w in enumerate(words):
        a = cave + 4 * i
        if w is None:
            w = with_disp(callp_w, a & ~31, 0xc003ccc0) & ~1
        blob.set_word(a, w)
    want = ['stw .D2T2 b3,*b15--(8)', 'callp .S2 0xc003ccc0,b3', 'mvk .S1 %d,a3' % c6x.sx16((s6 + 496) & 0xffff),
            'mvkh .S1 %d,a3' % ((s6 + 496) & 0xffff0000), 'mvk .S1 -1,a4'] + ['stw .D1T1 a4,*a3++(48)'] * 10 + \
           ['mvk .S1 %d,a3' % c6x.sx16(s1_10 & 0xffff), 'mvkh .S1 %d,a3' % (s1_10 & 0xffff0000), 'mvk .S1 0,a4'] + \
           ['stw .D1T1 a4,*a3++(4)'] * 10 + \
           ['mvk .S1 %d,a3' % c6x.sx16(s2_10 & 0xffff), 'mvkh .S1 %d,a3' % (s2_10 & 0xffff0000)] + \
           ['stb .D1T1 a4,*+a3(%d)' % k for k in range(10)] + \
           ['ldw .D2T2 *++b15(8),b3', 'nop 4', 'bnop .S2 b3,5']
    for i, t in enumerate(want):
        check(cave + 4 * i, t)
        assert blob.pbit(cave + 4 * i) == 0
    blob.set_word(0xc0032da4, with_disp(blob.word(0xc0032da4), fp_call, cave))
    check(0xc0032da4, 'callp .S2 0x%08x,b3' % cave)
    OK.update([0xc0032da4] + [cave + 4 * i for i in range(-8, len(words))])
    h14_end = cave + 4 * len(words)
    report.append('HARD    c0032da4  S6 memset via cave %08x: memset, then S6[10..19].f16 = -1, S1[10..19] = 0, S2[10..19] = 0 '
                  '(stock stores cover 0..9; MK2 reset clears 0..19)' % cave)

    # H15 0xc004a020 (PCM input loop, docs/ROUTE_B.md "freeze"): a PCM request may ask to drop its first N frames
    #     (descriptor +0xc -> state +136 -> b12 at the chunk start; the chunk's count books frames - N).  The 700 program
    #     skips those frames (no pool frame taken) only on its resampling path: at 44.1 kHz `[a0] bnop` jumps straight to
    #     the frame taker 0xc004a07c, so the dropped frame still gets a pool frame that the count leaves out - one frame
    #     leaks out of the free list per such chunk and the list ends early after ~90 of them (frames cross-linked, the
    #     deck freezes).  The 700 engine always sends N = 0; the MK2 engine (route B) sends N = 1 for every backward chunk
    #     and the first chunk of each pre-roll.  The MK2 program runs the skip test on every PCM frame (c004b460); here the
    #     44.1 kHz branch goes to the skip test 0xc004a058 (`cmpgtu b12,a13` -> skip to 0xc004a294, else 0xc004a07c).
    expect(0xc004a01c, 'cmpeq .L1 a4,a31,a0')
    expect(0xc004a020, '[a0] bnop .S1 0xc004a07c,5')
    expect(0xc004a058, 'cmpgtu .L2X b12,a13,b0')
    expect(0xc004a060, '[!b0] b .S1 0xc004a07c')
    expect(0xc004a064, '[b0] bnop .S1 0xc004a294,4')
    assert not blob.is_compact(0xc004a020) and blob.header(0xc004a020)[1] is None
    w = blob.word(0xc004a020)
    disp = (0xc004a058 - (0xc004a020 & ~31)) >> 2
    blob.set_word(0xc004a020, (w & ~(0xfff << 16)) | (disp << 16))
    check(0xc004a020, '[a0] bnop .S1 0xc004a058,5')
    assert blob.word(0xc004a020) & 1 == w & 1
    OK.add(0xc004a020)
    report.append('HARD    c004a020  44.1 kHz PCM: bnop -> the skip test c004a058 (drop the frames the request skips, MK2 c004b460)')

    # H16 + H17 (recorded hot loops): the two MK2-only rules for the LOOP SIDE of a hot cue (streams N+2..2N =
    #     11..18: op 2 registers slot s's loop end as stream s+N+1).  A hot loop recorded with REC while a hot loop plays is
    #     made by the engine's copy command 0x33, and the copy handler (0xc0034f40, the same in the MK2) moves the source's
    #     loop side only when that stream holds decoded frames (gate 0xc0038df0 = decode entry +0xa).  The 700 program defers
    #     a loop side registered right after its hot cue (b15(16) < 300), so without this patch the recorded slot gets no loop side
    #     and plays as a plain cue until a reload.  The stock XDJ-1000MK2 (its own DSP program) decodes those loop
    #     sides at once with a 1-frame forward window (decode entry +0xa = 1) and its recorded loops loop in the same session.
    # H16 0xc0032510 (set-cue, first instruction of the defer path, reached from both the far branch 0xc00324ea and the
    #     near tests 0xc003250c): `mvk .L2 1,b5` -> `callp CAVE_A`.  CAVE_A = the MK2's extra branch (MK2 0xc0032c78..
    #     0xc0032ccc): a stream 10 < s < 19 with |dist| < 1200 and b15(12) >= 80 and b15(16) > 0 is decoded at once (b to
    #     0xc0032568, the stock decode-now path); every other stream defers as before (`mvk .L2 1,b5`, b to 0xc0032514).
    #     Registers: a0, a3, b0, b5, b6 (the MK2's; b4 = the state word read at 0xc00325a4 and a10..a14 stay untouched); b3 is
    #     saved / restored by set-cue's prologue / epilogue and set again before each of its calls.
    # H17 0xc0034c08 (per-stream walk, the window sizes before the window call 0xc003480c): `bnop .S1 0xc0034c14,5` ->
    #     `callp CAVE_B`.  CAVE_B = MK2 0xc00354f0..0xc003550c: streams 10 < s < 19 get the forward window b12 = 1 (back
    #     window b10 stays 150); b to 0xc0034c14.  a0 / b0 are dead there (the walk calls 0xc00344e0 next); b3 as in H16.
    #     One instruction per execute packet, 32-bit only, padded with nop words to whole fetch packets (as H14).
    NOP4, NOP5 = 0x00006000, 0x00008000
    PRED = {'a0': 6, 'a1': 4, 'a2': 5, 'b0': 1, 'b1': 2, 'b2': 3}
    fld = lambda w, lo, v: (w & ~(0x1f << lo)) | ((v & 0x1f) << lo)

    def pred(w, p):
        return (w & 0x0fffffff) | (PRED[p.lstrip('!')] << 29) | ((1 if p.startswith('!') else 0) << 28)

    _, b_t = tmpl(r'b \.S1 0x[0-9a-f]+')
    _, ldwb_t = tmpl(r'ldw \.D2T2 \*\+b15\(\d+\),b\d+')
    _, ldwa_t = tmpl(r'ldw \.D2T1 \*\+b15\(\d+\),a\d+')
    _, cmplt_t = tmpl(r'cmplt \.L2 b\d+,b\d+,b\d+')
    callp_t = blob.word(0xc0032da4)                       # the 32-bit callp of H14 (callp .S2 <cave>,b3)
    CMPLTU = 0x01b94bd8                                   # MK2 0xc0032c9c `cmpltu .L1 10,a14,a3`
    CMPGTU = 0x033a79da                                   # MK2 0xc0032c78 `[!a2] cmpgtu .L2X 19,a14,b6`, unpredicated
    ABS = 0x0318035a                                      # MK2 0xc0032ca8 `abs .L2 b6,b6`
    CMPLT0 = 0x00140ada                                   # MK2 0xc0032cc8 `[!a0] cmplt .L2 0,b5,b0`, unpredicated
    MVK1B12 = 0x2604a35a                                  # MK2 0xc003550c `[a0] mvk .L2 1,b12` with the predicate b0
    mvk1b5 = blob.word(0xc0032510)
    expect(0xc0032510, 'mvk .L2 1,b5')
    expect(0xc0034c08, 'bnop .S1 0xc0034c14,5')
    expect(0xc0032514, 'stw .D1T2 b5,*+a13(0)')
    expect(0xc0032568, 'mvk .S1 %d,a3' % c6x.sx16(blob.word(0xc0032568) >> 7))
    expect(0xc0034c14, 'b .S1 0xc00344e0')

    def branch(target, p=None):
        def f(at, labels):
            w = with_disp(b_t, at & ~31, labels.get(target, target))
            return pred(w, p) if p else w
        return f

    def place(base, items):
        """items: (expected text, word | f(addr, labels)) or ('label', name); writes them from `base` (cave words must be
        free), pads with nop 1 to the fetch packet end, checks every decode; returns the end address."""
        labels, a = {}, base
        for it in items:
            if it[0] == 'label':
                labels[it[1]] = a
            else:
                a += 4
        end = (a + 31) & ~31
        for x in range(base, end, 4):
            assert blob.word(x) == 0xffffffff, 'cave not free at %#x' % x
        a = base
        for it in items:
            if it[0] == 'label':
                continue
            w = it[1](a, labels) if callable(it[1]) else it[1]
            blob.set_word(a, w & ~1)
            a += 4
        for x in range(a, end, 4):
            blob.set_word(x, 0)                                                   # nop 1 fillers
        a = base
        for it in items:
            if it[0] == 'label':
                continue
            t = it[0]
            for k, v in labels.items():
                t = t.replace(k, '0x%08x' % v)
            check(a, t)
            assert blob.pbit(a) == 0
            a += 4
        OK.update(range(base, end, 4))
        return end

    cave_a = h14_end                                      # right after H14's routine
    assert cave_a % 32 == 0 and blob.word(cave_a - 4) != 0xffffffff     # H14 ends right before (its nop fillers)
    end_a = place(cave_a, [
        ('cmpltu .L1 10,a14,a0', fld(CMPLTU, 23, 0)),
        ('[!a0] b .S1 A_DEF', branch('A_DEF', '!a0')), ('nop 5', NOP5),
        ('cmpgtu .L2X 19,a14,b0', fld(CMPGTU, 23, 0)),
        ('[!b0] b .S1 A_DEF', branch('A_DEF', '!b0')), ('nop 5', NOP5),
        ('ldw .D2T2 *+b15(8),b6', fld(fld(ldwb_t, 13, 2), 23, 6)), ('nop 4', NOP4),
        ('abs .L2 b6,b6', ABS),
        ('mvk .S2 1200,b5', c6x.mvk32(5, True, 1200)),
        ('cmplt .L2 b6,b5,b0', fld(fld(fld(cmplt_t, 13, 6), 18, 5), 23, 0)),
        ('[!b0] b .S1 A_DEF', branch('A_DEF', '!b0')), ('nop 5', NOP5),
        ('ldw .D2T1 *+b15(12),a3', fld(fld(ldwa_t, 13, 3), 23, 3)), ('nop 4', NOP4),
        ('mvk .S2 80,b5', c6x.mvk32(5, True, 80)),
        ('cmplt .L1X a3,b5,a0', (fld(fld(fld(cmplt_t, 13, 3), 18, 5), 23, 0) & ~2) | (1 << 12)),
        ('[a0] b .S1 A_DEF', branch('A_DEF', 'a0')), ('nop 5', NOP5),
        ('ldw .D2T2 *+b15(16),b5', fld(fld(ldwb_t, 13, 4), 23, 5)), ('nop 4', NOP4),
        ('cmplt .L2 0,b5,b0', CMPLT0),
        ('[!b0] b .S1 A_DEF', branch('A_DEF', '!b0')), ('nop 5', NOP5),
        ('b .S1 0xc0032568', branch(0xc0032568)), ('nop 5', NOP5),          # decode now (stock path)
        ('label', 'A_DEF'),
        ('mvk .L2 1,b5', mvk1b5),                                             # the replaced instruction: defer
        ('b .S1 0xc0032514', branch(0xc0032514)), ('nop 5', NOP5),
    ])
    cave_b = end_a
    end_b = place(cave_b, [
        ('cmpltu .L1 10,a10,a0', fld(fld(CMPLTU, 23, 0), 18, 10)),
        ('[!a0] b .S1 B_RET', branch('B_RET', '!a0')), ('nop 5', NOP5),
        ('cmpgtu .L2X 19,a10,b0', fld(fld(CMPGTU, 23, 0), 18, 10)),
        ('[b0] mvk .L2 1,b12', MVK1B12),
        ('label', 'B_RET'),
        ('b .S1 0xc0034c14', branch(0xc0034c14)), ('nop 5', NOP5),
    ])
    assert end_b <= 0xc0058000
    for site, cave in ((0xc0032510, cave_a), (0xc0034c08, cave_b)):
        assert not blob.is_compact(site) and blob.header(site)[1] is None and blob.pbit(site) == 0
        blob.set_word(site, with_disp(callp_t, site & ~31, cave) & ~1)
        check(site, 'callp .S2 0x%08x,b3' % cave)
        assert [t for _, t, _ in dis.ep(site)] == ['callp .S2 0x%08x,b3' % cave]
        OK.add(site)
    report.append('HARD    c0032510  defer path -> cave %08x: MK2 rule, hot-cue loop sides (streams 11..18) near the decoder '
                  'decode at once (b15(16) > 0 instead of >= 300)' % cave_a)
    report.append('HARD    c0034c08  window sizes -> cave %08x: MK2 rule, loop sides 11..18 get a 1-frame forward window'
                  % cave_b)

    # H19: the cue-point stream setup 0xc00326f0 (streams N = 9 and 2N+1 = 19; run after the
    #     cue-point reset from the per-block code when the SH4's transport word 0x11837ba4 is 98) has the 700's 4-slot
    #     immediates: it tests / sets S1[4] and S1[9], the S9[4] / S9[9] flags and writes S8[14] (state 2) - streams of hot
    #     cue D - instead of 9 and 19.  Port of the MK2's values (MK2 0xc0032eb0..0xc0033240: S1 +36 / +76, S9 72 / +76 and
    #     152 / +156, S1[N] = S1+4+36, S1[2N+1] = S1[N]+40, S8[2N+1]+4 absolute).  No route B command is known to reach it (CUE,
    #     back cue, memory cue store / CALL, hot cues, loops, REC, loads: the SH4 only ever writes 1 there); it is fixed so
    #     that it cannot touch hot cue D if one does.  In place where the field holds the value; the two that do
    #     not fit (+364 from the S8[N] base, +156 = word 39 for the S9[2N+1] channel) go through callp detours.
    s8_19 = plan['S8'][2] + 19 * 36 + 4
    s9_19c = plan['S9'][2] + 19 * 8 + 4
    edits = [                                  # (address, expected stock text, field lo bit, new value, new text)
        (0xc0032718, 'ldw .D1T1 *+a3(16),a0', 13, 9, 'ldw .D1T1 *+a3(36),a0'),
        (0xc0032728, '[!a0] ldw .D1T1 *+a3(36),a0', 13, 19, '[!a0] ldw .D1T1 *+a3(76),a0'),
        (0xc0032938, 'stw .D2T2 b4,*+b11(36)', 13, 19, 'stw .D2T2 b4,*+b11(76)'),
        (0xc0032a6c, 'addaw .D1 a13,5,a4', 13, 10, 'addaw .D1 a13,10,a4'),
    ]
    for a, old, lo, v, new in edits:
        expect(a, old)
        assert not blob.is_compact(a)
        blob.set_word(a, fld(blob.word(a), lo, v))
        check(a, new)
        OK.add(a)
    for a, old, v in ((0xc003292c, 'mvk .S2 32,b4', 72), (0xc0032a58, 'mvk .S2 72,b4', 152)):
        expect(a, old)
        assert not blob.is_compact(a)
        blob.set_word(a, (blob.word(a) & ~(0xffff << 7)) | (v << 7))
        check(a, 'mvk .S2 %d,b4' % v)
        OK.add(a)
    expect(0xc003294c, 'addad .D1 a4,2,a13')                                  # S1[N] address: +16 (addad 2) -> +36
    addaw_t = blob.word(0xc0032a6c) & ~1                                      # `addaw .D1 a13,10,a4` (32-bit)
    w = fld(fld(fld(addaw_t, 23, 13), 18, 4), 13, 9) | (blob.word(0xc003294c) & 1)
    blob.set_word(0xc003294c, w)
    check(0xc003294c, 'addaw .D1 a4,9,a13')
    OK.add(0xc003294c)
    _, stw12_t = tmpl(r'stw \.D1T2 b\d+,\*\+a\d+\(\d+\)')
    expect(0xc003296c, 'addad .D1 a9,23,a11')
    expect(0xc0032970, 'stw .D1T1 a4,*+a11(0)')
    expect(0xc0032a68, 'stw .D2T2 b4,*+b11(76)')                               # the S9[2N+1] channel store (stock word 19)
    cave_e = end_b
    end_e = place(cave_e, [
        ('mvk .S1 %d,a11' % c6x.sx16(s8_19 & 0xffff), c6x.mvk32(11, False, s8_19 & 0xffff)),
        ('mvkh .S1 %d,a11' % (s8_19 & 0xffff0000), c6x.mvkh32(11, False, s8_19)),
        ('b .S1 0xc0032970', branch(0xc0032970)), ('nop 5', NOP5),
        ('label', 'F'),
        ('mvk .S1 %d,a5' % c6x.sx16(s9_19c & 0xffff), c6x.mvk32(5, False, s9_19c & 0xffff)),
        ('mvkh .S1 %d,a5' % (s9_19c & 0xffff0000), c6x.mvkh32(5, False, s9_19c)),
        ('stw .D1T2 b4,*+a5(0)', fld(fld(fld(stw12_t, 23, 4), 18, 5), 13, 0)),
        ('b .S1 0xc0032a6c', branch(0xc0032a6c)), ('nop 5', NOP5),
    ])
    assert end_e <= 0xc0058000
    cave_f = cave_e + 16
    for site, cave in ((0xc003296c, cave_e), (0xc0032a68, cave_f)):
        # 32-bit word, own execute packet; 0xc0032a68's fetch packet has a compact header (16-bit pairs at a70/a72, a78/a7a):
        # a 32-bit callp there keeps its own p-bit and the displacement is relative to the fetch packet as everywhere
        assert not blob.is_compact(site) and blob.pbit(site) == 0
        assert len(dis.ep(site)) == 1                                         # a single-instruction execute packet
        blob.set_word(site, with_disp(callp_t, site & ~31, cave) & ~1)
        check(site, 'callp .S2 0x%08x,b3' % cave)
        OK.add(site)
    report.append('HARD    c00326f0  cue-point setup: S1 +36/+76, S9 72/+76/152, S1[N] addaw 9, S1[2N+1] addaw 10; S8[2N+1]+4 '
                  'and S9[2N+1]+4 via caves %08x / %08x (MK2 0xc0032eb0..; was 4-slot: streams 4 / 14)' % (cave_e, cave_f))

    # H18 0xc0003938, main loop mode 4: the
    #     start of the pending current stream (0x1182de88).  The MK2 DSP (0xc0003a94..0xc0003aaa + scan 0xc0037fe0) starts
    #     it only when NO stream is in S8 state 2 (decoding) and otherwise retries on the next output block; the stock 700 /
    #     port8 start as soon as the current stream itself is ready.  Here the same scan, plus a limit: after H18_LIMIT
    #     skipped blocks (~1 s) it starts anyway, because a stream can stay in state 2 for good in both programs (an
    #     orphaned decode, or a window retry while nothing plays) and the MK2's unbounded wait would then block PLAY.
    #     The start branch `b .S1 0xc0007704` keeps its word, p-bit (parallel with `mvk .S2 -22592,b5`) and its five
    #     delay-slot packets (a4 = 0, b4 = 0x1182a7b0, a6 = b5 = 0x1182a7c0, b3 = 0xc0003960); only its displacement moves
    #     to the cave.  The cave uses a0 / a3 / a5 / a7 / b1 (dead: 0xc0007704 reads a4 / b4 / a6 / b3 and overwrites b5;
    #     the join 0xc0003994 (= MK2 0xc0003b2c) writes a3 / a0 / a6 / b4 / a4 / b3 before reading them).
    s8n = plan['S8'][2]
    for name, (old, osz, new, nsz, mk2) in plan.items():
        assert not new <= H18_CNT < new + nsz, 'H18 counter inside table %s' % name
    assert s8n + 21 * 36 <= H18_CNT and H18_CNT + 4 <= 0x1182dde8          # past S8[20], before the scalar block
    expect(0xc0003920, '[!b0] bnop .S1 0xc0003938,5')                     # the only branch to the site
    expect(0xc0003938, 'b .S1 0xc0007704')
    expect(0xc000393c, 'mvk .S2 -22592,b5')
    expect(0xc0003994, 'mvk .S1 -7976,a3')
    assert not blob.is_compact(0xc0003938) and blob.header(0xc0003938)[1] is None and blob.pbit(0xc0003938) == 1
    assert [c6x.norm(t) for _, t, _ in dis.ep(0xc0003938)] == ['b .S1 0xc0007704', 'mvk .S2 -22592,b5']
    _, ldwpi_t = tmpl(r'ldw \.D1T1 \*a\d+\+\+\(\d+\),a\d+')                  # post-increment form (ucst5 in words)
    _, cmpeq1_t = tmpl(r'cmpeq \.L1 -?\d+,a\d+,a\d+')
    _, addl2_t = tmpl(r'add \.L2 -?\d+,b\d+,b\d+')
    _, ldw0_t = tmpl(r'ldw \.D1T1 \*\+a\d+\(\d+\),a\d+')
    _, stw0_t = tmpl(r'stw \.D1T1 a\d+,\*\+a\d+\(\d+\)')
    _, addl1_t = tmpl(r'add \.L1 -?\d+,a\d+,a\d+')
    _, cmpltu_t = tmpl(r'cmpltu \.L1 a\d+,a\d+,a\d+')
    stw_a5 = fld(fld(fld(stw0_t, 13, 0), 18, 3), 23, 5)
    assert 0 < H18_LIMIT < 32768
    # An ORPHAN does not count - a stream in S8 state 2
    #     whose service word S1[s] is 0.  Only the decode walk's prepare failure leaves that (0xc0035f2c: S1 = 0, its S9
    #     flag 0, S8 left at 2) and nothing services such a stream again, so waiting for it would only delay every slot start
    #     by the limit (+~1 s per hot cue at each load).  A live decode always has S1 = 1 first: set-cue stores S1[s]
    #     (0xc0032594) before S8 = 2 (0xc003259c), the walk / give-up clear S8 before S1 (c0034c64, c0034e0c / c0034e44).
    s1n = plan['S1'][2] + 4                                                   # S1[0] (after the pre-increment base word)
    assert s1n + 4 * 20 <= plan['S1'][2] + plan['S1'][3]
    cave_c = end_e
    end_c = place(cave_c, [
        ('mvk .S1 %d,a3' % c6x.sx16(s8n), c6x.mvk32(3, False, s8n & 0xffff)),
        ('mvkh .S1 %d,a3' % (s8n & 0xffff0000), c6x.mvkh32(3, False, s8n)),
        ('mvk .S1 %d,a7' % c6x.sx16(s1n), c6x.mvk32(7, False, s1n & 0xffff)),
        ('mvkh .S1 %d,a7' % (s1n & 0xffff0000), c6x.mvkh32(7, False, s1n)),
        ('mvk .S2 20,b1', c6x.mvk32(1, True, 20)),                            # 2N+2 streams
        ('label', 'C_LOOP'),
        ('ldw .D1T1 *a3++(36),a5', fld(fld(fld(ldwpi_t, 13, 9), 18, 3), 23, 5)), ('nop 4', NOP4),
        ('cmpeq .L1 2,a5,a0', fld(fld(fld(cmpeq1_t, 13, 2), 18, 5), 23, 0)),
        ('ldw .D1T1 *a7++(4),a5', fld(fld(fld(ldwpi_t, 13, 1), 18, 7), 23, 5)), ('nop 4', NOP4),
        ('[a0] add .L1 0,a5,a0', pred(fld(fld(fld(addl1_t, 13, 0), 18, 5), 23, 0), 'a0')),   # decoding: busy iff S1[s] != 0
        ('[a0] b .S1 C_BUSY', branch('C_BUSY', 'a0')), ('nop 5', NOP5),
        ('add .L2 -1,b1,b1', fld(fld(fld(addl2_t, 13, -1), 18, 1), 23, 1)),
        ('[b1] b .S1 C_LOOP', branch('C_LOOP', 'b1')), ('nop 5', NOP5),
        ('label', 'C_GO'),                                                    # no stream decoding (or the limit hit):
        ('mvk .S1 %d,a3' % c6x.sx16(H18_CNT), c6x.mvk32(3, False, H18_CNT & 0xffff)),
        ('mvkh .S1 %d,a3' % (H18_CNT & 0xffff0000), c6x.mvkh32(3, False, H18_CNT)),
        ('mvk .S1 0,a5', c6x.mvk32(5, False, 0)),
        ('stw .D1T1 a5,*+a3(0)', stw_a5),                                     # counter = 0 at every start
        ('b .S1 0xc0007704', branch(0xc0007704)), ('nop 5', NOP5),            # start (returns to 0xc0003960 as before)
        ('label', 'C_BUSY'),
        ('mvk .S1 %d,a3' % c6x.sx16(H18_CNT), c6x.mvk32(3, False, H18_CNT & 0xffff)),
        ('mvkh .S1 %d,a3' % (H18_CNT & 0xffff0000), c6x.mvkh32(3, False, H18_CNT)),
        ('ldw .D1T1 *+a3(0),a5', fld(fld(fld(ldw0_t, 13, 0), 18, 3), 23, 5)), ('nop 4', NOP4),
        ('add .L1 1,a5,a5', fld(fld(fld(addl1_t, 13, 1), 18, 5), 23, 5)),
        ('stw .D1T1 a5,*+a3(0)', stw_a5),
        ('mvk .S1 %d,a7' % H18_LIMIT, c6x.mvk32(7, False, H18_LIMIT)),
        ('cmpltu .L1 a7,a5,a0', fld(fld(fld(cmpltu_t, 13, 7), 18, 5), 23, 0)),  # limit < count (unsigned: a garbage
        ('[a0] b .S1 C_GO', branch('C_GO', 'a0')), ('nop 5', NOP5),             # boot value starts at once)
        ('b .S1 0xc0003994', branch(0xc0003994)), ('nop 5', NOP5),            # skip the start this block (MK2 0xc0003b2c)
    ])
    assert end_c <= 0xc0058000
    w = blob.word(0xc0003938)
    blob.set_word(0xc0003938, with_disp(w, 0xc0003920, cave_c))               # displacement only: p-bit / creg / unit kept
    check(0xc0003938, 'b .S1 0x%08x' % cave_c)
    assert blob.pbit(0xc0003938) == 1 and (blob.word(0xc0003938) ^ w) & ~(0x1fffff << 7) == 0
    OK.add(0xc0003938)
    report.append('HARD    c0003938  start of a ready current stream -> cave %08x: MK2 start wait (no start while any S8 '
                  'stream decodes, MK2 0xc0003aa0 -> 0xc0037fe0; orphans S8 2 / S1 0 ignored), gives up after %d skipped '
                  'blocks (counter %08x)' % (cave_c, H18_LIMIT, H18_CNT))


# ------------------------------------------------------------------------------------- 5. per-slot status blocks ----
SHARED_BASE = 0x11837ba0          # the SH4-shared block: header, live command words (+224..) and status words (+296..+316)
ARRAY_OFF, BLOCK = 320, 132       # per-slot status blocks: bank 1 = N blocks (slots 0..N-1), bank 2 = N blocks (slots N+1..2N)
NEW_BANK = 0x1183ad20             # shared +12672: 2N = 18 blocks x 132 bytes (+12672..+15048), above PCM16_END
#   +11008..+16960 (the input buffer's tail, see PCM16_END; the DSP uses 8 bytes at +12552). Chosen so the bank-1 state
#   words (block +128) sit at shared + 0x3200 + idx * 0x84: FUN_08c11d52 builds that offset in place as `mov #0x32 ;
#   shll8` (dsp_patch.py, SH4 side of the move)
# code sites: `mvk/addk <offset>` added to the shared base (offset inside the block array)
BANK_IMM_SITES = [0xc003a8a4, 0xc003a8e8, 0xc003a928, 0xc003a978, 0xc003aa40, 0xc003aa88, 0xc003aad0, 0xc003ab28, 0xc003b238,
                  0xc0047660, 0xc0047678, 0xc0047744, 0xc0047760, 0xc00477c4, 0xc0047824, 0xc00487d0, 0xc00487e0]
# absolute constants into the array (mvkh pc from docs/dsp_consts_700.txt): slot-0 state word, bank-2 state word
BANK_ABS_SITES = [0x11837d60, 0x11837f70]


def bank_offset(off):
    """Shared-block offset of a per-slot block field -> offset of the same field in the relocated array (rel. to SHARED_BASE)."""
    assert ARRAY_OFF <= off < ARRAY_OFF + 2 * N_OLD * BLOCK, off
    k, f = divmod(off - ARRAY_OFF, BLOCK)
    k2 = k if k < N_OLD else k + (N_NEW - N_OLD)        # bank 2 moves from block N_OLD to block N_NEW
    return (NEW_BANK - SHARED_BASE) + k2 * BLOCK + f


def relocate_banks(image, report):
    for addr in BANK_IMM_SITES:
        blob, dis = image.blob(addr), image.d(addr)
        old = c6x.norm(dis.text(addr))
        m = INSN.match(old)
        assert m and m.group(2) in ('mvk', 'addk'), (hex(addr), old)
        off = int(NUM.findall(m.group(5))[0])
        nv = bank_offset(off)
        new = old.replace(' %d,' % off, ' %d,' % nv, 1)
        w = blob.word(addr)
        for c in c6x.imm_candidates(w, off, nv):
            blob.set_word(addr, c)
            if c6x.norm(dis.text(addr)) == new:
                OK.add(addr)
                report.append('BANK    %08x  %s => %s' % (addr, old, new))
                break
        else:
            raise AssertionError('bank site %08x: %s' % (addr, old))
    cs = consts()
    for val in BANK_ABS_SITES:
        nv = SHARED_BASE + bank_offset(val - SHARED_BASE)
        pcs = [pc for pc, reg, v in cs if v == val]
        assert pcs, hex(val)
        for pc in pcs:
            p = repoint(image.blob(pc), pc, val, nv)
            report.append('BANK    %08x/%08x  %08x -> %08x' % (p, pc, val, nv))


# ---------------------------------------------------------------------------------------------------- driver ----
def verify(stock, blob, dis, report, base):
    """Every instruction in a changed packet must decode as in the stock program unless it is a recorded change."""
    sdis = c6x.Dis(stock)
    changed = sorted({(o & ~31) for o in range(0, len(blob.d), 4) if blob.d[o:o + 4] != stock.d[o:o + 4]})
    bad = []
    for o in changed:
        fp = base + o
        old_a = stock.insn_addrs(fp, fp + 32)
        new_a = blob.insn_addrs(fp, fp + 32)
        old_t = sdis.decode(old_a)
        new_t = dis.decode(new_a)
        for a in sorted(set(old_a) | set(new_a)):
            if a in OK:
                continue
            if a not in old_a or a not in new_a or c6x.norm(old_t[a]) != c6x.norm(new_t[a]):
                bad.append('%08x: %s -> %s' % (a, old_t.get(a, '<none>'), new_t.get(a, '<none>')))
    assert not bad, 'unintended changes:\n' + '\n'.join(bad)
    report.append('verified %#x: %d packets changed, every other instruction in them decodes as stock' % (base, len(changed)))


def build(app):
    parts = os.environ.get('PORT8_PARTS', 'tables,sites,hard,banks').split(',')     # debugging aid: apply a subset
    stock = Image(app)
    image = Image(app)
    report = ['parts: ' + ','.join(parts)]
    if 'tables' in parts:
        relocate_tables(image, report)
    if 'sites' in parts:
        for addr, old, new, split in load_sites():
            patch_site(image.blob(addr), image.d(addr), addr, old, new, split, report)
    if 'hard' in parts:
        hard_sites(image.blobs['ddr'], image.dis['ddr'], report)
    if 'banks' in parts:
        relocate_banks(image, report)
    for name, off, base, length in SEGMENTS:
        verify(stock.blobs[name], image.blobs[name], image.dis[name], report, base)
    return image, report


def build_patches(app):
    """[(app offset, old 4 bytes, new 4 bytes, dsp address)] for every changed word of every segment."""
    image, report = build(app)
    out = []
    for name, off, base, length in SEGMENTS:
        new = image.blobs[name].d
        for o in range(0, length, 4):
            if new[o:o + 4] != app[off + o:off + o + 4]:
                out.append((off + o, bytes(app[off + o:off + o + 4]), bytes(new[o:o + 4]), base + o))
    return out, report


if __name__ == '__main__':
    app = bytearray(open(sys.argv[1], 'rb').read())
    patches, report = build_patches(bytes(app))
    for o, old, new, addr in patches:
        assert app[o:o + 4] == old
        app[o:o + 4] = new
    open(sys.argv[2], 'wb').write(app)
    if '--report' in sys.argv:
        open(sys.argv[sys.argv.index('--report') + 1], 'w').write('\n'.join(report) + '\n')
    print('port8: %d words changed, %d report lines' % (len(patches), len(report)))
