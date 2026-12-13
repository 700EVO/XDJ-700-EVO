"""inventory.py: every 32-bit literal word the MK2 DJcont code reads (found by sh4trace's recursive descent from the
Ghidra function entries, the code pointers anywhere in the image, and the in-range literals, to a fixpoint), classified:
  code    inside the MK2 DJcont range (moves with the code)
  rodata  MK2 image data outside the code (strings, OS object tables, ...): copied with the code
  bss     the MK2 DJcont's own static RAM: moved to the new RAM block
  ext     an MK2 function outside the module: called through the 700 counterpart (map)
  glob    other MK2 RAM (deck / link / hot cue structures): the 700 counterpart (map)
  dsp     C6747 L2 / shared memory: unchanged (the MK2 DSP program comes along)
  mdata   MK2 initialized data (.data at 0x13b96e0c.., RAM the 700 does not have): an initialized copy in the image
  const   anything else: unchanged
`python3 -I inventory.py` prints the summary and writes build/mk2core/inventory.json."""
import json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, PROJ, COPY, phys, FLAC, FLAC_CONSTS, NOT_PTRS
from sh4trace import Trace


def copied(a):
    return any(lo <= a < hi for lo, hi in COPY)


def classify(fm, v):
    if 0x08000000 <= v < 0x10000000:
        a = v
    elif 0x88000000 <= v < 0x90000000 or 0xa8000000 <= v < 0xb0000000:
        a = v & 0x1fffffff
        if not (fm.in_image(a) or fm.bss[0] <= a < fm.bss[1]):
            return 'const', v
    elif 0x11800000 <= v < 0x11900000:
        return 'dsp', v
    elif fm.data[0] <= phys(v) < fm.data[1] and (v < 0x20000000 or 0x80000000 <= v < 0xc0000000):
        return 'mdata', phys(v)       # MK2 initialized data (RAM above the 700's): an initialized copy in the image
    else:
        return 'const', v
    if copied(a):
        return 'code', a
    if a in fm.fn:
        return 'ext', a
    if fm.in_image(a):
        return 'rodata', a
    if fm.bss[0] <= a < fm.bss[1]:
        return 'bss', a
    return 'glob', a


def trace(fw, scan=True):
    """recursive descent over the copied code; returns the Trace.  scan=False: the reference trace - Ghidra entries
    and code pointers in traced literals only, without the image-wide pointer scan (whose lone matches can be any
    two instructions or data that happen to read as an address)"""
    ent = set(e for e in fw.fn if copied(e))
    for p, v in NOT_PTRS.items():
        assert fw.u32(p) == v and not copied(p) and copied(phys(v)), 'NOT_PTRS %#x = %#x' % (p, fw.u32(p))
    for p in range(B, B + len(fw.d) - 3, 4) if scan else ():
        v = phys(fw.u32(p))
        if copied(v) and not v & 1 and not copied(p) and p not in NOT_PTRS:
            ent.add(v)
    tr = Trace(fw.d, COPY)
    while True:
        tr.run(sorted(ent))
        new = {phys(tr.w(a)) for a in tr.pool32 if copied(phys(tr.w(a)))} - tr.code
        new = {v for v in new if not v & 1} - ent
        if not new:
            return tr
        ent |= new


def literals(fm, tr):
    """the literal words the trace reads, classified"""
    words = []
    for pa in sorted(tr.pool32):
        v = fm.u32(pa)
        c, a = classify(fm, v)
        if FLAC and pa in FLAC_CONSTS:             # (MK2CORE_FLAC) numbers that look like addresses: fw.FLAC_CONSTS
            assert v == FLAC_CONSTS[pa], 'FLAC const word %#x = %#x' % (pa, v)
            c, a = 'const', v
        words.append({'pool': pa, 'pcs': tr.pool32[pa], 'v': v, 'cls': c, 'a': a, 'fn': fm.owner(tr.pool32[pa][0])})
    return words


def pool_guard(tr, words):
    """a literal is only real if some real instruction reads it: one read only by halfwords that are themselves literal
    words came from a pool decoded as code (a false entry) and may be live code; relocating it would rewrite code"""
    pool = set(tr.pool32)
    bad = [w['pool'] for w in words if w['cls'] != 'const' and all((r & ~3) in pool for r in w['pcs'])]
    assert not bad, 'literals read only from inside literal words (a pool decoded as code): %s' % [hex(p) for p in bad]


def code_guard(fm, tr, words):
    """no relocated literal may lie on code the reference trace decodes (instructions reached from Ghidra entries and
    literal code pointers only): a relocated word there rewrites two live instructions"""
    ref = trace(fm, scan=False)
    assert ref.code <= tr.code, 'reference trace not contained in the full trace'
    oncode = [w['pool'] for w in words if w['cls'] != 'const' and (w['pool'] in ref.code or w['pool'] + 2 in ref.code)]
    assert not oncode, 'relocated literals on reference-traced code: %s' % [hex(p) for p in oncode]


def build(fm):
    tr = trace(fm)
    words = literals(fm, tr)
    pool_guard(tr, words)
    code_guard(fm, tr, words)
    return tr, words

if __name__ == '__main__':
    fm = FW('mk2')
    tr, words = build(fm)
    cnt = collections.Counter(w['cls'] for w in words)
    print('code bytes', 2 * len(tr.code), 'literal words:', len(words), dict(cnt))
    for c in ('rodata', 'bss', 'ext', 'glob', 'code'):
        tg = sorted({w['a'] for w in words if w['cls'] == c})
        print(f'  {c}: {len(tg)} distinct, {min(tg):#x}..{max(tg):#x}')
    print('switch tables', len(tr.tables), ' unresolved indirect jumps (tail calls through a far literal)', len(tr.unresolved))
    os.makedirs(os.path.join(PROJ, 'build', 'mk2core'), exist_ok=True)
    json.dump({'words': words, 'tables': {str(k): v for k, v in tr.tables.items()},
               'code': sorted(tr.code), 'pool16': sorted(tr.pool16)},
              open(os.path.join(PROJ, 'build', 'mk2core', 'inventory.json'), 'w'))
