"""SH4 side of the 9-slot port: the DJcontMidManager context (docs/SH4_MIDMANAGER.md).

The XDJ-700 MidManager keeps all per-slot state in one static context of 0xa9c bytes at OLD_CTX = 0x09d24340, cleared by
`memset(ctx, 0, 0xa9c)` in its init FUN_08c1fddc (the first access of the boot). It is boxed in by another object and the task
stack, so it cannot grow in place.

Two staged variants (mutually exclusive; both NOT in the default build):
  midA  move the whole context unchanged to NEW_CTX (302 literal-pool words shifted). Offsets stay.
  midB  midA + relocate the four large per-slot arrays (record banks rec1/rec2, array-B banks B1/B2) to 0x100-aligned bases with
        room for 9 slots, so later phases can raise the slot bounds. The two small 8-byte arrays (a8A at +0x78c, a8B at +0xa5c)
        ride the context base shift and stay 4-wide for now. Bounds are NOT raised here, so slots 0..3 stay byte-identical (the check for midB, as for midA). See the doc for the completeness/safety argument.

Per-slot addresses are formed two ways (both enumerated):
  form 1  ctxreg + fieldconst, fieldconst = `mov #N; shll8; add #lo`  -> relocation adds delta>>8 to the mov immediate (one byte).
  form 2  a pool literal = ctx + field offset, indexed by slot*stride -> relocation adds delta to the literal.
A relocation delta is a multiple of 0x100 so form-1 touches only the mov's immediate byte and `add #lo` is unchanged.
"""
import struct, os, json

APP_BASE = 0x08000000
DSP_IMAGE = (0x1000, 0x6d770)          # app offsets of the embedded DSP segments (never touched)
OLD_CTX, CTX_SIZE = 0x09d24340, 0xa9c
NEW_CTX = 0x09530000
REGION_END = 0x09540000

# relocated arrays: name, old ctx offset, stride, new ctx offset (0x100-aligned delta), 9-slot size. Only the four large arrays;
# a8A/a8B stay in place (ride the base shift). Deltas: new - old, each a multiple of 0x100.
_ALL_ARRAYS = [
    ('rec1', 0x44c, 0x68, 0x104c, 0x3a8),
    ('rec2', 0x5ec, 0x68, 0x14ec, 0x3a8),
    ('B1',   0x7b4, 0x44, 0x1ab4, 0x264),
    ('B2',   0x8c4, 0x44, 0x1dc4, 0x264),
]
_sel = os.environ.get('MIDB_ARRAYS')
ARRAYS = _ALL_ARRAYS if not _sel else [a for a in _ALL_ARRAYS if a[0] in _sel.split(',')]
RELOC_END = 0x2028                     # end of the highest relocated array (B2 new 0x1dc4 + 0x264) -> memset must cover this
# init clear FUN_08c1fddc: mov #0xb,r6 (0x08c1fdee) ; shll8 r6 ; add #-0x64,r6 (0x08c1fdf6)  -> 0xa9c
MEMSET_MOV = 0x08c1fdee                # mov #imm,r6 : low byte = imm
MEMSET_ADD = 0x08c1fdf6                # add #imm,r6 : low byte = imm


def _array_delta_for_offset(off):
    """Extra delta for a context offset inside a relocated array's OLD 4-slot span, else 0."""
    for _, old, st, new, _ in ARRAYS:
        if old <= off < old + st * 4:
            return new - old
    return 0


def _origins():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'sh4_midmgr_origins.json')
    return json.load(open(p))


def _array_of_value(v):
    """(name, delta) if v is a field offset inside a relocated array's OLD 4-slot span, else None."""
    for name, old, st, new, _ in ARRAYS:
        if old <= v < old + st * 4:
            return name, new - old
    return None


def _ctx_literals(app):
    out = []
    for o in range(0, len(app) - 3, 4):
        if DSP_IMAGE[0] <= o < DSP_IMAGE[1]:
            continue
        v = struct.unpack_from('<I', app, o)[0]
        if OLD_CTX <= v < OLD_CTX + CTX_SIZE:
            out.append((o, v))
    return out


def _move_literals(app, with_array_delta):
    """Context base move (NEW_CTX - OLD_CTX) for every ctx literal, plus the array delta when with_array_delta and the literal
    points inside a relocated array."""
    base_d = NEW_CTX - OLD_CTX
    hits = _ctx_literals(app)
    assert 300 <= len(hits) <= 330, 'unexpected context literal count %d' % len(hits)
    assert not any(NEW_CTX <= struct.unpack_from('<I', app, o)[0] < REGION_END for o in range(0, len(app) - 3, 4)
                   if not DSP_IMAGE[0] <= o < DSP_IMAGE[1]), 'NEW_CTX region already referenced'
    out = []
    for o, v in hits:
        off = v - OLD_CTX
        d = base_d + (_array_delta_for_offset(off) if with_array_delta else 0)
        out.append((o, struct.pack('<I', v), struct.pack('<I', v + d),
                    'ctx literal %08x -> %08x (ctx+%#x%s)' % (v, v + d, off, '' if d == base_d else ' [array]')))
    return out


def _form1(app):
    """Relocate the four large arrays' form-1 sites: bump each mov immediate by delta>>8."""
    org = _origins()
    out = []
    for xs, d in org.items():
        pc = int(xs, 16)
        arrs = set()
        for _, lst in d.items():
            for _, _, v in lst:
                a = _array_of_value(v)
                if a:
                    arrs.add(a)
        if not arrs:
            continue
        assert len(arrs) == 1, 'mixed-array origin %s: %s' % (xs, arrs)
        name, delta = next(iter(arrs))
        o = pc - APP_BASE
        w = struct.unpack_from('<H', app, o)[0]
        assert (w & 0xf000) == 0xe000, 'form-1 site %08x is not mov#imm (%04x)' % (pc, w)
        imm = w & 0xff
        new_imm = imm + (delta >> 8)
        assert 0 <= new_imm <= 0x7f, 'new imm out of range at %08x: %#x' % (pc, new_imm)
        nw = (w & 0xff00) | new_imm
        out.append((o, struct.pack('<H', w), struct.pack('<H', nw),
                    'form1 %08x mov #%#x -> #%#x (%s)' % (pc, imm, new_imm, name)))
    return out


def _memset(app):
    """Grow the init clear from 0xa9c to RELOC_END so the relocated arrays are zeroed."""
    out = []
    o1 = MEMSET_MOV - APP_BASE
    w1 = struct.unpack_from('<H', app, o1)[0]
    assert (w1 & 0xff00) == 0xe600, 'memset mov not mov #imm,r6 (%04x)' % w1   # r6 -> nibble 6
    o2 = MEMSET_ADD - APP_BASE
    w2 = struct.unpack_from('<H', app, o2)[0]
    assert (w2 & 0xff00) == 0x7600, 'memset add not add #imm,r6 (%04x)' % w2
    old_len = ((w1 & 0xff) << 8) + ((w2 & 0xff) - (0x100 if w2 & 0x80 else 0))
    assert old_len == 0xa9c, 'memset length %#x != 0xa9c' % old_len
    hi = RELOC_END >> 8
    lo = RELOC_END - (hi << 8)
    assert 0 <= hi <= 0x7f and -0x80 <= lo <= 0x7f
    out.append((o1, struct.pack('<H', w1), struct.pack('<H', (w1 & 0xff00) | hi),
                'memset len hi %#x -> %#x' % (w1 & 0xff, hi)))
    out.append((o2, struct.pack('<H', w2), struct.pack('<H', (w2 & 0xff00) | (lo & 0xff)),
                'memset len lo %#x -> %#x (total %#x)' % (w2 & 0xff, lo & 0xff, RELOC_END)))
    return out


def patches(app, parts):
    """[(app offset, old bytes, new bytes, note)] for the SH4 MidManager relocation."""
    assert NEW_CTX + RELOC_END <= REGION_END
    if 'midB' in parts:
        ms = [] if os.environ.get('MIDB_NO_MEMSET') else _memset(app)
        return _move_literals(app, with_array_delta=True) + _form1(app) + ms
    if 'midA' in parts:
        return _move_literals(app, with_array_delta=False)
    return []
