"""reloc_scan.py <app> [--stock] [--mk2 <s20 syms>]: the P8 record cache relocation, as a machine
check (it catches a missed user, e.g. FUN_08dc7c1a still reading the buffer word at +0x6b8: no waveform).

own8's P8 moves the deck processor's track record cache (20 records of 0x6c0 at CACHE 0x0ba201b0) to NEWREC (20 x 0x7d8):
two base literals (P8_LITS) and the record-layout immediates (P8_IMM).  This scan looks for the users they could have
MISSED, in the whole image (no skip: our own code in the dead DSP area, cpudec, later shims included):
  literals  every `mov.l @(disp,pc)` literal whose value lies in
              [0x0ba200b0, CACHE)               the 0x100-byte string buffer below the cache: tracked accesses < +0x100
              [CACHE, CACHE + 20 x 0x6c0)       the old record array: only the declared BASE USERS (the literal is the
                                                base, every tracked access lies past the array, >= +0x8700) - any other
                                                (a moved P8_LITS word left at its old value, a new user) fails
              [CACHE + 0x8700, CACHE + 0xbc00)  the other processor structures (the 0x1788-byte table at 0x0ba288b0, ...):
                                                reported, accesses tracked
            our own code (an instruction not in a stock function, or changed from stock) may hold no address in the
            old array at all
  tracking  each use is followed a few instructions: @(disp,Rn), @Rn, @(r0,Rn) with a known r0, add #imm, add Rm with a
            known constant, mov Rn,Rm; a base passed to a call (r4..r7) is reported with the callee; a use the tracker
            cannot follow fails closed only for the old-array group ('declare')
  constants the record-layout constants 0x6b8 / 0x6bc / 0x6c0 (mov #imm ; shll8 ; add #k in one register, or a mov.w
            pool word) in the record-cache API (own8's functions + the literal users) and their callers to depth 2
            (the stock call graph): any one left = a missed P8_IMM site
--stock   no syms needed; the scan always runs on the given image.
--mk2     also the MK2 relocation residue of route B (stage 20's syms: its copy spans; it must be empty,
          the dead MK2 runs fw.DEAD_RUNS MK2 byte for byte and unreferenced, their literals fw.DEAD_LITS relocated,
          no untraced copied mov.l reading an unrelocated MK2 address anywhere but the 3 fw.DEAD_PINS, and the
          gridfix stub's MK2 tail zero: see mk2_residue below) and the dead 700 core guard (dead_core).
Prints 'ok' / 'FAIL' lines and RESULT; exit 1 on a failure."""
import os, sys, struct, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, phys
import own8

CACHE, NREC, OLDSZ = own8.CACHE, own8.NREC, own8.OLDSZ
ARR_END = CACHE + NREC * OLDSZ                      # 0x0ba288b0
BUF_LO = 0x0ba200b0                                 # the string buffer below the cache (0x100 B)
OTHER_END = CACHE + 0xbc00
# the record cache API (own8: reset, init, alloc, find, 08d9050e, table copy, get, find-with-buffer, 08d907e4) + the GUI's
# record lookup (P8_IMM 0x08dc7ca8)
API = {0x08d90110, 0x08d90144, 0x08d90262, 0x08d902f8, 0x08d9050e, 0x08d905ae, 0x08d906b0, 0x08d9074a, 0x08d907e4,
       0x08dc7c1a}
OLD_CONSTS = {0x6b8, 0x6bc, 0x6c0}
# the declared base users: literals that hold CACHE itself and reach only fields PAST the 20 records (checked
# with this tracker): literal address -> the field offsets they reach
BASE_USERS_MIN = 0x8700


def u16(d, a):
    return struct.unpack_from('<H', d, a - B)[0]


def u32(d, a):
    return struct.unpack_from('<I', d, a - B)[0]


def sx8(v):
    return v - 256 if v & 0x80 else v


def track(d, pc, reg, steps=14):
    """follow the base in `reg` from the instruction after pc; returns (accesses [(off, kind)], calls
    [(callee or None, {arg reg: offset})]); a delayed branch's slot is followed before the walk stops"""
    regs = {reg: 0}
    consts = {}
    acc, calls = [], []

    def step(a):
        """one instruction; returns 'stop', 'call' or None"""
        op = u16(d, a)
        n, m = (op >> 8) & 0xf, (op >> 4) & 0xf
        hi = op >> 12
        if hi == 0xd:                                           # mov.l @(disp,pc),Rn
            t = (a & ~3) + 4 + (op & 0xff) * 4
            consts[n] = u32(d, t) if t - B + 4 <= len(d) else None
            regs.pop(n, None)
        elif hi == 0x9:                                         # mov.w @(disp,pc),Rn
            v = u16(d, a + 4 + (op & 0xff) * 2)
            consts[n] = v - 0x10000 if v & 0x8000 else v
            regs.pop(n, None)
        elif hi == 0xe:                                         # mov #imm,Rn
            consts[n] = sx8(op & 0xff)
            regs.pop(n, None)
        elif hi == 0x7:                                         # add #imm,Rn
            if n in regs:
                regs[n] += sx8(op & 0xff)
            elif consts.get(n) is not None:
                consts[n] += sx8(op & 0xff)
        elif hi == 0x5:                                         # mov.l @(disp,Rm),Rn
            if m in regs:
                acc.append((regs[m] + (op & 0xf) * 4, 'l'))
            regs.pop(n, None); consts.pop(n, None)
        elif hi == 0x1:                                         # mov.l Rm,@(disp,Rn)
            if n in regs:
                acc.append((regs[n] + (op & 0xf) * 4, 'l'))
        elif op & 0xff00 in (0x8500, 0x8400):                   # mov.w / mov.b @(disp,Rm),r0
            if m in regs:
                sz = 2 if op & 0xff00 == 0x8500 else 1
                acc.append((regs[m] + (op & 0xf) * sz, 'wb'[sz == 1]))
            regs.pop(0, None); consts.pop(0, None)
        elif op & 0xff00 in (0x8100, 0x8000):                   # mov.w / mov.b r0,@(disp,Rn)
            if m in regs:
                sz = 2 if op & 0xff00 == 0x8100 else 1
                acc.append((regs[m] + (op & 0xf) * sz, 'wb'[sz == 1]))
        elif hi == 0x6 and op & 0xf in (0, 1, 2, 4, 5, 6):       # mov.b/w/l @Rm(+),Rn
            if m in regs:
                acc.append((regs[m], 'bwl'[op & 3]))
            regs.pop(n, None); consts.pop(n, None)
        elif hi == 0x2 and op & 0xf in (0, 1, 2):               # mov.b/w/l Rm,@Rn
            if n in regs:
                acc.append((regs[n], 'bwl'[op & 3]))
        elif hi == 0x0 and op & 0xf in (0xc, 0xd, 0xe):         # mov.x @(r0,Rm),Rn
            if m in regs:
                acc.append((regs[m] + consts[0], 'r0') if consts.get(0) is not None else (None, 'r0?'))
            regs.pop(n, None); consts.pop(n, None)
        elif hi == 0x0 and op & 0xf in (0x4, 0x5, 0x6):         # mov.x Rm,@(r0,Rn)
            if n in regs:
                acc.append((regs[n] + consts[0], 'r0') if consts.get(0) is not None else (None, 'r0?'))
        elif hi == 0x6 and op & 0xf == 3:                        # mov Rm,Rn
            if m in regs:
                regs[n] = regs[m]
            else:
                regs.pop(n, None)
            consts[n] = consts.get(m)
        elif hi == 0x3 and op & 0xf == 0xc:                      # add Rm,Rn
            if n in regs and consts.get(m) is not None:
                regs[n] += consts[m]
            elif m in regs and consts.get(n) is not None:
                regs[n] = regs[m] + consts[n]
            elif m in regs:                                     # base + an unknown register: fail closed
                regs.pop(n, None)
                acc.append((None, 'add?'))
            elif n in regs:
                regs.pop(n, None)
                acc.append((None, 'add?'))
            consts.pop(n, None)
        elif op & 0xf0ff in (0x400b, 0x0003):                    # jsr @Rn / bsrf Rn
            return 'call'
        elif op & 0xf000 == 0xb000:                              # bsr
            return 'call'
        elif op in (0x000b, 0x002b) or op & 0xf000 == 0xa000 or op & 0xf0ff in (0x402b, 0x0023):
            return 'stop'
        elif op & 0xff00 in (0x8d00, 0x8f00):                    # bt/s, bf/s: slot, then stop (two paths)
            return 'stop'
        elif op & 0xff00 in (0x8900, 0x8b00):                    # bt / bf: follow the fall-through
            pass
        else:
            # anything else that writes Rn ends the tracking of Rn (conservative)
            if hi in (0x3, 0x6) or (hi == 0x4 and op & 0xff in (0x00, 0x01, 0x04, 0x05, 0x08, 0x09, 0x18, 0x19,
                                                                0x28, 0x29, 0x24, 0x25, 0x20, 0x21)) or \
                    (hi == 0x0 and op & 0xf in (0x7, 0xf, 0xa, 0x9)):
                regs.pop(n, None)               # (an overwrite ends the tracking; it is not a use)
                consts.pop(n, None)
        return None
    a = pc + 2
    for _ in range(steps):
        if a - B + 4 > len(d):
            break
        op = u16(d, a)
        r = step(a)
        if r == 'call':
            callee = consts.get((op >> 8) & 0xf) if op & 0xf0ff == 0x400b else None
            step(a + 2)                                          # the delay slot
            args = {k: v for k, v in regs.items() if k in (4, 5)}
            if args:
                calls.append((callee, args))
            for k in range(8):                                   # the call returns: r0..r7 are the callee's
                regs.pop(k, None)
                consts.pop(k, None)
            a += 4
        elif r == 'stop':
            step(a + 2)                                          # the delay slot (if any)
            if op & 0xff00 not in (0x8d00, 0x8f00):
                break
            a += 4                                               # bt/s / bf/s: follow the fall-through
        else:
            a += 2
        if not regs:
            break
    return acc, calls


def own_code(img, stock, f, pc):
    """an instruction not inside a stock function, or changed from stock"""
    if pc - B + 2 > len(stock) or f.owner(pc) is None:
        return True
    return img[pc - B:pc - B + 2] != stock[pc - B:pc - B + 2]


def literal_users(img):
    out = []
    lits = own8.code_literals(img, B, [])
    for t, (v, pc) in lits.items():
        p = phys(v)
        if BUF_LO <= p < OTHER_END:
            # every mov.l that reads this literal (code_literals keeps the first)
            out.append((t, v, p))
    # all readers of each literal
    users = collections.defaultdict(list)
    want = {t for t, v, p in out}
    n = len(img)
    for off in range(0, n - 2, 2):
        op = img[off] | img[off + 1] << 8
        if op >> 12 == 0xd:
            pc = B + off
            t = (pc & ~3) + 4 + (op & 0xff) * 4
            if t in want:
                users[t].append((pc, (op >> 8) & 0xf))
    return [(t, v, p, users[t]) for t, v, p in out]


def api_closure(f, extra):
    clo, lvl = set(API) | set(extra), set(API) | set(extra)
    for _ in range(2):
        lvl = {c for e in lvl for c in f.callers.get(e, ())}
        clo |= lvl
    return {e for e in clo if e in f.fn}


def consts_scan(img, f, fns):
    hits = []
    for e in sorted(fns):
        r = f.fn[e]
        for a in range(r['lo'] & ~1, r['hi'] - 4, 2):
            h0, h1, h2 = u16(img, a), u16(img, a + 2), u16(img, a + 4)
            n = (h0 >> 8) & 0xf
            if h0 >> 12 == 0xe and h1 == 0x4018 | (n << 8) and h2 >> 8 == 0x70 | n:
                v = (sx8(h0 & 0xff) << 8) + sx8(h2 & 0xff)
                if v in OLD_CONSTS:
                    hits.append((a, v, 'mov #/shll8/add', e))
            if h0 >> 12 == 0x9:
                t = a + 4 + (h0 & 0xff) * 2
                if u16(img, t) in OLD_CONSTS:
                    hits.append((a, u16(img, t), 'mov.w', e))
    return hits


# a base user that passes the raw base as a call's pointer argument (r4 / r5) - checked by its call site
ARG_SITES = {0x08d8f518: 'FUN_08d8f506 (the processor block init): memset(CACHE, 0, 0xbf00) - clears the whole old block '
                         '(records + the structures past them); the records themselves are at NEWREC (o8_recinit)',
             0x08d8f532: 'FUN_08d8f506\'s loop: CACHE + k * 0x6c0 (r13 += r11) to the per-record init, whose pool word '
                         '0x08d8f66c P8_LITS points at o8_recinit (it maps the old record pointer to NEWREC + k * 0x7d8)'}


def scan(img, stock=None):
    """(lines, fails)"""
    f = FW('700')
    stock = stock if stock is not None else f.d
    lines, fails = [], 0

    def chk(c, m):
        nonlocal fails
        fails += not c
        lines.append(('  ok   ' if c else '  FAIL ') + m)
    users = literal_users(img)
    groups = collections.defaultdict(list)
    extra = set()
    for t, v, p, us in users:
        g = 'buffer' if p < CACHE else ('array' if p < ARR_END else 'other')
        for pc, reg in us:
            acc, calls = track(img, pc, reg)
            mine = own_code(img, stock, f, pc)
            groups[g].append((t, p, pc, reg, acc, calls, mine))
            if f.owner(pc):
                extra.add(f.owner(pc))
    # array group: only base users (value == CACHE) whose every access lies past the array
    bad = []
    base_users = []
    for t, p, pc, reg, acc, calls, mine in groups['array']:
        offs = [o for o, k in acc]
        if mine and not offs and not calls and t + 4 - B + 4 <= len(img) and u32(img, t + 4) == own8.NEWREC:
            base_users.append((t, pc, ['old->new record translation (own8 o8_recinit: CACHE, NEWREC pool pair)']))
            continue
        if pc in ARG_SITES:
            base_users.append((t, pc, ['declared: ' + ARG_SITES[pc]]))
            continue
        if p != CACHE or not offs or any(o is None or p - CACHE + o < BASE_USERS_MIN for o in offs):
            bad.append('%#x (%#x, used at %#x%s): reaches %s' % (t, p, pc, ', OUR code' if mine else '',
                       [hex(p - CACHE + o) if o is not None else '?' for o in offs]))
            continue
        ok = True
        for callee, args in calls:
            if any(p - CACHE + o < BASE_USERS_MIN for o in args.values()) and pc not in ARG_SITES:
                bad.append('%#x: passes base+%s into the array to %s (at %#x%s): declare it in ARG_SITES' % (
                    t, [hex(o) for o in args.values()], callee and hex(callee), pc, ', OUR code' if mine else ''))
                ok = False
        if ok:
            base_users.append((t, pc, sorted({hex(p - CACHE + o) for o in offs}) +
                               (['arg: ' + ARG_SITES[pc]] if pc in ARG_SITES else []) + (['ours'] if mine else [])))
    chk(not bad, 'no code literal reaches the OLD record array [%#x, %#x): %d base users, every tracked access past it '
        '(>= +%#x), our own code only as a base past it or the old->new translation %s' % (
            CACHE, ARR_END, len(base_users), BASE_USERS_MIN, bad[:4]))
    lines.append('       base users: ' + ', '.join('%#x@%#x %s' % (t, pc, '/'.join(o)) for t, pc, o in base_users[:20]))
    # the buffer below
    bad = []
    for t, p, pc, reg, acc, calls, mine in groups['buffer']:
        for o, k in acc:
            if o is not None and not (0 <= p - BUF_LO + o < 0x100):
                bad.append('%#x@%#x +%#x' % (t, pc, p - BUF_LO + o))
    chk(not bad, 'the %d users of the 0x100-byte buffer at %#x stay inside it %s' % (len(groups['buffer']), BUF_LO, bad[:4]))
    other = sorted({p for t, p, pc, reg, acc, calls, mine in groups['other']})
    lines.append('  info %d users of the other processor structures past the array: %s' % (
        len(groups['other']), ', '.join('%#x' % p for p in other)))
    # constants
    fns = api_closure(f, extra)
    hits = consts_scan(img, f, fns)
    chk(not hits, 'no record-layout constant 0x6b8 / 0x6bc / 0x6c0 left in the record-cache API + callers (depth 2, %d '
        'functions) %s' % (len(fns), ['%#x..%#x=%#x %s in FUN_%08x' % (h[0], h[0] + 4, h[1], h[2], h[3]) for h in hits]))
    return lines, fails


# ------------------------------------------------------------------ the MK2 relocation residue (route B, stage 20)
# MK2 code the transplant copies verbatim whose `mov.l` literal still holds an MK2 code address that was never relocated
# would, at run time, call into the LINK RGB buffer / RAM: a fatal CPU exception (or garbage executed first).
# The residue must be EMPTY.  transplant.py relocates the dead-only literal words of the dead MK2 runs (fw.DEAD_LITS) like
# every traced literal: 31 runs (8392 B), their literals (56; without a traced twin: fw.DEAD_EXT / RAM() / MD()),
# 3 pinned words (fw.DEAD_PINS), the gridfix tail zeroed, and the general check 6: every untraced copied mov.l, in a
# run or not.  The 21 sites below (MK2 address of the literal load) are those of the first dead runs, all in MK2 code
# the MK2 itself never runs; check 5 keeps them inside fw.DEAD_RUNS:
UNRELOC_MK2_2026_11_15 = (0x093201b8,                             # A, jsr through 0x0931df34
                          0x09324f7a,                             # B, jsr through 0x09329a90
                          0x0932500a, 0x09325032,                 # C, r = 0x0931a840 (before stage 21 only)
                          0x09332996,                             # D, r12 = 0x0931d424
                          0x0934b194, 0x0934b19a, 0x0934b224, 0x0934b22a,   # E, 0x0934c58c / 0x0934c57e / 0x0934cf12
                          0x093865ce, 0x093865ea, 0x093865f8, 0x0938660e, 0x09386628, 0x0938663a, 0x093866a4,
                          0x093866be, 0x093866c8, 0x093866e0, 0x093866f8, 0x09386708)   # F, the parser unit's helpers
REVIEW5 = (0x093201b8, 0x09324f7a, 0x09332996, 0x0934b194, 0x0934b224)   # five of the 21 sites (A, B, D, E head, E tail)


def mk2_residue(img, s20):
    """(lines, fails) on the FINAL app: no copied MK2 literal holds an MK2 code address of the copied ranges;
    each dead MK2 run (fw.DEAD_RUNS) untraced, MK2 byte for byte, entered by no fall-through and referred to by nothing;
    each dead-only literal (fw.DEAD_LITS) = the relocation the traced words with the same MK2 value hold; every literal a
    dead run reads covered; the 21 historical sites inside the runs.
    3. the value rule: the unique traced-twin value, else fw.DEAD_EXT (ext) / RAM() (bss, s20 'ram') / MD() (mdata,
    s20 'md'); 3b. the 3 fw.DEAD_PINS unchanged MK2 words; 6. general: no untraced copied `mov.l` (in a run or not) whose
    halfword is still the MK2's reads a word that still holds its MK2 address-class value (code / ext / bss / glob / mdata /
    rodata), the pins excepted; 7. the gridfix stub's MK2 tail and its literal zero, nothing pointing into the tail.
    The 'no referrer' proof covers aligned words (every mirror, even values), mova (traced, and
    every c7xx halfword that is an instruction) and pc-relative branches; a pointer computed as base + offset (a mov.w
    offset table, add #imm) is not ruled out (inventory.trace leaves 34 jmp @Rn unresolved in COPY)."""
    from fw import COPY, DEAD_RUNS, DEAD_LITS, DEAD_EXT, DEAD_PINS, uncond_delayed
    import inventory
    lines, fails = [], 0

    def chk(c, m):
        nonlocal fails
        fails += not c
        lines.append(('  ok   ' if c else '  FAIL ') + m)
    fm = FW('mk2')
    tr, mwords = inventory.build(fm)
    spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in s20['spans'].items()}
    to_copy = lambda m: next((n + (m - lo) for (lo, hi), n in spans.items() if lo <= m < hi), None)
    to_mk2 = lambda a: next((lo + (a - n) for (lo, hi), n in spans.items() if n <= a < n + (hi - lo)), None)
    copied = lambda m: any(lo <= m < hi for lo, hi in COPY)
    # 1. the residue: every mov.l in the copy whose literal is an MK2 code address of the copied ranges
    lits = own8.code_literals(img, B, [])
    found = {}
    for t, (v, pc) in lits.items():
        if to_mk2(pc) is None:
            continue
        if copied(phys(v)) and fm.in_image(phys(v)):
            # (a literal that IS relocated holds a copy address, never an MK2 one)
            for off in range(max(0, t - B - 1024), t - B, 2):
                op = img[off] | img[off + 1] << 8
                if op >> 12 == 0xd and ((B + off) & ~3) + 4 + (op & 0xff) * 4 == t and to_mk2(B + off) is not None:
                    found[to_mk2(B + off)] = (B + off, t, v)
    chk(not found, 'no copied MK2 `mov.l` literal still holds an MK2 code address of the copied ranges (the residue: '
        '19 sites in the final app (21 in the s20 output) before audit T5-1, now %d) %s' % (len(found), ['MK2 %#x (copy %#x, literal %#x) -> %#x%s' % (
            m, found[m][0], found[m][1], found[m][2], ' TRACED' if m in tr.code else '') for m in sorted(found)]))
    # 2. the dead runs
    tbl = {x for ta, ts in tr.tables.values() for x in range(ta, ta + 2 * len(ts))}
    traced = tr.code | set(tr.pool32) | {p + 2 for p in tr.pool32} | set(tr.pool16) | set(tr.mova.values()) | tbl
    GF_STUB, GF_TAIL, GF_LIT = 0x0932af08, (0x0932af20, 0x0932af52), 0x0932b14c    # the gridfix stub's MK2 tail
    _dl = set(DEAD_LITS) | set(DEAD_PINS) | {GF_LIT}
    poolhw = set(tr.pool32) | {p + 2 for p in tr.pool32} | set(tr.pool16) | _dl | {p + 2 for p in _dl}
    branch_t = {t for pc, k, t in tr.branches} | {t for pc, k, t in tr.calls if t} | \
        {x for pc, (ma, ts) in tr.tables.items() for x in ts}
    litvals = {phys(v) for t, (v, pc) in lits.items()}
    # every aligned WORD of the final app (P0 / P1 / P2), not only `mov.l` literals: a data table or callback of ours
    # pointing into a run would reach it.  Not counted: a word identical to the stock app's (the stock firmware never
    # pointed into the copy: that area held the 700's DSP program; the hits are stock instruction pairs such as
    # `lds r2,fpscr; cmp/eq #2,r0` = 0x8802426a and stock image data) and a word of the copy whose two halfwords are
    # traced MK2 instructions (an instruction pair, not data)
    # even values only: odd words are instruction pairs of ours, not pointers (3 hit B16b / B16c: 0x080fc32c =
    # 0xe8046803, 0x08052700 / 0x08052774 = 0xe8046903, no mov.l reads them).  Every mirror phys() folds (P0 .. P4) still
    # counts (a P0 / P1 / P2-only filter would drop an even P3 pointer into B16a; the two even
    # P4 words it would drop, 0x08db1670 / 0x08ba3ae4, are stock-identical)
    stock = FW('700').d
    words = {}
    for i, (w,) in enumerate(struct.iter_unpack('<I', img[:len(img) & ~3])):
        p = phys(w)
        if B <= p < B + len(img) and not w & 1:
            words.setdefault(p, []).append(B + 4 * i)
    # the halves of every word a `mov.l @(disp,pc)` INSTRUCTION of the final app reads are data: inside the copy
    # spans a traced MK2 instruction, outside them any halfword (the shim pool word 0x0804fb6c 'a830' decodes as a bra
    # into B01a).  (Narrower than every mov.l-shaped halfword: an untraced copied halfword's "literal" does not count.)
    litw = set()
    for off in range(0, len(img) - 2, 2):
        op = img[off] | img[off + 1] << 8
        if op >> 12 != 0xd:
            continue
        m = to_mk2(B + off)
        if m is not None and m not in tr.code:
            continue
        t = ((B + off) & ~3) + 4 + (op & 0xff) * 4
        litw.update((t, t + 2))
    ignored = collections.Counter()

    def data_ptrs(lo, hi, clo, chi):
        out = []
        for p in list(range(clo, chi)) + list(range(lo, hi)):
            for a in words.get(p, ()):
                m = to_mk2(a)
                if a - B + 4 <= len(stock) and img[a - B:a - B + 4] == stock[a - B:a - B + 4]:
                    ignored['stock'] += 1
                elif m is not None and m in tr.code and m + 2 in tr.code:
                    ignored['pair'] += 1
                else:
                    out.append(a)
        return sorted(out)

    def pcrel_into(clo, chi):
        """halfwords that are INSTRUCTIONS and decode as bra / bsr / bt / bf(/s), or as
        `mova @(disp,pc),r0` (c7xx: a pointer into it for a later jsr / jmp @r0 or a table read), into [clo, chi), from
        outside it.  Inside
        the copy spans an instruction is a traced MK2 one (by its copy address) or a halfword a later stage changed that
        is not a pool word; MK2 bytes there that are untraced (pool, data, dead code such as E head's own bf/s and bra
        into E tail) and the halves of traced pool32 / pool16 words and DEAD_LITS words are data and exempt (halves of
        relocated pool words decode as branches: e.g. 0x08012480 'bb00', 0x0803db26 / 0x0804255a 'a805').
        Pool halves are exempt even where inventory.trace also marks them code (B07: 0x08013e28 'b1e4', the
        0x89322558 seeds), and so is a half of a word a mov.l instruction reads (litw), inside the spans or not.
        Outside the spans every other halfword counts, data included.  Only sources in branch reach are read."""
        hits = []
        for off in range(max(0, clo - B - 4100) & ~1, min(len(img) - 1, chi - B + 4100), 2):
            a = B + off
            if clo <= a < chi:
                continue
            h = img[off] | img[off + 1] << 8
            if h >> 12 in (0xa, 0xb):
                d = h & 0xfff
                t = a + 4 + 2 * (d - 0x1000 if d & 0x800 else d)
            elif h >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
                d = h & 0xff
                t = a + 4 + 2 * (d - 0x100 if d & 0x80 else d)
            elif h >> 8 == 0xc7:
                t = (a & ~3) + 4 + 4 * (h & 0xff)
            else:
                continue
            if not clo <= t < chi:
                continue
            m = to_mk2(a)
            if a in litw:
                continue
            if m is not None and (m in poolhw or (m not in tr.code and h == fm.u16(m))):
                continue
            hits.append('%#x %04x%s' % (a, h, ' (MK2 %#x)' % m if m is not None else ''))
        return hits
    for lo, hi, gd, nm in DEAD_RUNS:
        clo = to_copy(lo)
        chi = clo + (hi - lo) if clo is not None else None
        cg = to_copy(gd)
        span = clo is not None and to_copy(hi - 2) == chi - 2 and cg == clo - (lo - gd)
        if not span:
            chk(False, 'run %s MK2 %#x..%#x: not in one copy span with its guard %#x' % (nm, lo, hi, gd))
            continue
        trc = sorted(set(range(lo, hi, 2)) & traced)
        ndiff = sum(1 for i in range(hi - lo) if img[clo - B + i] != fm.d[lo - B + i])
        gop = img[cg - B] | img[cg - B + 1] << 8
        # no fall-through: the guard (the unconditional delayed branch ending the traced code before the run) and its slot
        # are the MK2's in the final app, no traced code between guard + 4 and the run, and the untraced halfwords there
        # (pad, untraced words) the MK2's; traced pool words there (E tail: 6 relocated live words) are not compared
        gap = [m for m in range(gd + 4, lo, 2) if m not in poolhw and img[to_copy(m) - B:to_copy(m) - B + 2] != fm.d[m - B:m - B + 2]]
        fall = not uncond_delayed(gop) or img[cg - B:cg - B + 4] != fm.d[gd - B:gd - B + 4] or \
            bool(set(range(gd + 4, lo, 2)) & tr.code) or bool(gap)
        into = sorted(x for x in branch_t if lo <= x < hi)
        ptr = sorted(x for x in litvals if clo <= x < chi or lo <= x < hi)
        dptr = data_ptrs(lo, hi, clo, chi)
        br = pcrel_into(clo, chi)
        chk(not trc and not ndiff and not fall and not into and not ptr and not dptr and not br,
            'run %s MK2 %#x..%#x (copy %#x..%#x, %d B): %s, bytes = MK2 %s, %s; %s branch / table into it, %s literal '
            'pointing into it, %s data word pointing into it%s, %s pc-relative branch / mova from code into the copy%s' % (
                nm, lo, hi, clo, chi, hi - lo, 'untraced' if not trc else 'TRACED %s' % [hex(x) for x in trc[:4]],
                'yes' if not ndiff else 'NO (%d bytes differ)' % ndiff,
                'entered by no fall-through (guard %#x = %04x + slot, = MK2)' % (cg, gop) if not fall else
                'FALL-THROUGH possible (guard %#x = %04x, MK2 %04x %04x%s)' % (cg, gop, fm.u16(gd), fm.u16(gd + 2),
                                                                          ', gap changed %s' % [hex(x) for x in gap] if gap else ''),
                len(into) or 'no', len(ptr) or 'no', len(dptr) or 'no',
                ' ' + str([hex(x) for x in dptr[:4]]) if dptr else '', len(br) or 'no', ' ' + str(br[:4]) if br else ''))
    lines.append('  info aligned words pointing into the runs that are not references: %d stock-identical words, %d traced '
                 'MK2 instruction pairs' % (ignored['stock'], ignored['pair']))
    # 3. the dead-only literals: the relocation the traced words with the same MK2 value hold in the FINAL app (so route
    # B's xl_rd for 0x093250bc; the ext / bss words F 0x0938676c / C 0x093250c0, which the residue scan cannot see, too);
    # with no traced twin: fw.DEAD_EXT (ext), RAM() of s20's map (bss), MD() of s20's .data copies (mdata)
    RAM = lambda a: next((n + (a - lo) for lo, hi, n in s20.get('ram', ()) if lo <= a < hi), None)
    MD = lambda a: next((int(n, 16) + (a - int(lo, 16)) for lo, hi, n in s20.get('md', ()) if int(lo, 16) <= a < int(hi, 16)),
                        None)
    mir = lambda o, n: (o & 0xe0000000) | n if o >= 0x80000000 and n is not None else n
    bad, got = [], []
    rule = collections.Counter()
    for pa in DEAD_LITS:
        v = fm.u32(pa)
        cls, a = inventory.classify(fm, v)
        live = {u32(img, to_copy(w['pool'])) for w in mwords if w['v'] == v}
        now = u32(img, to_copy(pa))
        got.append('%#x=%#x' % (to_copy(pa), now))
        if live:
            want = next(iter(live)) if len(live) == 1 else None
            rule['twin'] += 1
        else:
            want = mir(v, {'ext': DEAD_EXT.get(a), 'bss': RAM(a), 'mdata': MD(a)}.get(cls))
            rule[{'ext': 'DEAD_EXT', 'bss': 'RAM', 'mdata': 'MD'}.get(cls, cls)] += 1
        if pa in tr.pool32 or want is None or now != want or now == v:
            bad.append('%#x (copy %#x) = %#x, MK2 %#x %s, traced words with that value hold %s, want %s' % (
                pa, to_copy(pa), now, v, cls, sorted(hex(x) for x in live), want and hex(want)))
    chk(not bad, 'the %d dead-only literals (fw.DEAD_LITS) hold the relocation of the traced words with the same MK2 value, '
        'else DEAD_EXT / RAM() / MD() (%s), none its MK2 value: %s' % (
            len(DEAD_LITS), ', '.join('%s %d' % kv for kv in sorted(rule.items())), bad or ' '.join(got)))
    # 3b. the pins: the MK2 word, unchanged, in no traced pool
    bad = ['%#x (copy %#x) = %#x, MK2 %#x, table %#x' % (pa, to_copy(pa), u32(img, to_copy(pa)), fm.u32(pa), v)
           for pa, v in DEAD_PINS.items() if pa in tr.pool32 or pa in DEAD_LITS or fm.u32(pa) != v or
           to_copy(pa) is None or u32(img, to_copy(pa)) != v]
    chk(not bad, 'the %d dead-only words with no 700 equivalent (fw.DEAD_PINS) hold their MK2 value, untraced: %s' % (
        len(DEAD_PINS), bad or ' '.join('%#x=%#x' % (to_copy(pa), v) for pa, v in DEAD_PINS.items())))
    # 4. coverage: every mov.l @(disp,pc) in a dead run reads a DEAD_LITS word, a DEAD_PINS word, a traced (relocated) pool
    # word or a dsp / const value; every DEAD_LITS / DEAD_PINS word is read by a dead run and by no traced code
    rd, unc = collections.defaultdict(list), []
    for lo, hi, gd, nm in DEAD_RUNS:
        for pc in range(lo, hi, 2):
            op = fm.u16(pc)
            if op >> 12 == 0xd:
                rd[(pc & ~3) + 4 + (op & 0xff) * 4].append(pc)
    other = {}
    for p in sorted(rd):
        if p in DEAD_LITS or p in DEAD_PINS or p in tr.pool32:
            continue
        c = inventory.classify(fm, fm.u32(p))[0] if to_copy(p) is not None else 'outside the copy'
        if c in ('dsp', 'const'):
            other[p] = '%#x = %#x (%s)' % (p, fm.u32(p), c)
        else:
            unc.append('%#x = %#x (%s) <- %s' % (p, fm.u32(p), c, [hex(x) for x in rd[p]]))
    unread = [hex(p) for p in list(DEAD_LITS) + list(DEAD_PINS) if p not in rd or p in tr.pool32]
    chk(not unc and not unread, 'every literal a dead run reads is covered: %d reads in all, %d of the %d DEAD_LITS words, '
        '%d of the %d DEAD_PINS, %d of traced (relocated) pool words, others dsp / const only (%s); every DEAD_LITS / '
        'DEAD_PINS word read by a dead run only %s' % (
            sum(map(len, rd.values())), sum(len(rd[p]) for p in DEAD_LITS if p in rd), len(DEAD_LITS),
            sum(len(rd[p]) for p in DEAD_PINS if p in rd), len(DEAD_PINS),
            sum(len(rd[p]) for p in rd if p in tr.pool32 and p not in DEAD_LITS), ', '.join(other.values()) or 'none',
            unc + unread))
    # 5. sanity: the 21 sites (and the five) lie inside the runs
    out = [hex(m) for m in UNRELOC_MK2_2026_11_15 + REVIEW5 if not any(lo <= m < hi for lo, hi, _, _ in DEAD_RUNS)]
    chk(not out, 'the %d historical residue sites (2026-11-15, the T4-5 review\'s 5 among them) lie inside fw.DEAD_RUNS %s' % (
        len(UNRELOC_MK2_2026_11_15), out))
    # 6. general: every COPY halfword that no trace covers (code or data) and that decodes as
    # `mov.l @(disp,pc)`, with its final copy halfword still the MK2's, must not read a word that still holds its MK2 value
    # when that value is an address (code / ext / bss / glob / mdata / rodata) - in a dead run or not; DEAD_PINS excepted.
    ADDR = ('code', 'ext', 'bss', 'glob', 'mdata', 'rodata')
    hits, nsite = [], 0
    for lo, hi in COPY:
        for pc in range(lo, hi, 2):
            if pc in traced:
                continue
            op = fm.u16(pc)
            if op >> 12 != 0xd:
                continue
            pa = (pc & ~3) + 4 + (op & 0xff) * 4
            cpc, cpa = to_copy(pc), to_copy(pa)
            if cpa is None or cpc is None or img[cpc - B:cpc - B + 2] != fm.d[pc - B:pc - B + 2]:
                continue
            nsite += 1
            v = u32(img, cpa)
            if v == fm.u32(pa) and pa not in DEAD_PINS and inventory.classify(fm, v)[0] in ADDR:
                hits.append('%#x (copy %#x) <- %#x = %#x %s%s' % (
                    pc, cpc, pa, v, inventory.classify(fm, v)[0],
                    next((' [run %s]' % nm for lo_, hi_, gd_, nm in DEAD_RUNS if lo_ <= pc < hi_), ' [in no run]')))
    chk(not hits, 'general: no untraced copied `mov.l` (%d sites, MK2 halfword kept) reads an unrelocated MK2 address '
        '(DEAD_PINS excepted): %d %s' % (nsite, len(hits), hits[:8]))
    # 7. the gridfix stub's dead MK2 tail: zero, its literal zero, nothing pointing or branching into it (literal,
    # aligned data word, pc-relative branch, mova), the stub's own literal (gc_own) set
    ct0 = to_copy(GF_TAIL[0])
    ct1 = ct0 + (GF_TAIL[1] - GF_TAIL[0])
    z = not any(img[ct0 - B:ct1 - B])
    zl = u32(img, to_copy(GF_LIT)) == 0
    dptr = data_ptrs(GF_TAIL[0], GF_TAIL[1], ct0, ct1)
    br = pcrel_into(ct0, ct1)
    ptr = sorted(x for x in litvals if ct0 <= x < ct1 or GF_TAIL[0] <= x < GF_TAIL[1])
    stub = u32(img, to_copy(GF_STUB) + 0x14)
    chk(z and zl and not dptr and not br and not ptr and stub != 0 and to_copy(GF_STUB) + 0x18 == ct0,
        'gridfix: the stub\'s MK2 tail %#x..%#x (copy %#x..%#x) zero %s, its literal %#x (copy %#x) zero %s; %s literal, '
        '%s data word, %s pc-relative branch / mova into it; stub literal %#x' % (
            GF_TAIL[0], GF_TAIL[1], ct0, ct1, 'yes' if z else 'NO', GF_LIT, to_copy(GF_LIT), 'yes' if zl else 'NO',
            len(ptr) or 'no', len(dptr) or 'no', len(br) or 'no', stub))
    return lines, fails


# ------------------------------------------------------------------ the dead 700 core (route B, stage 20)
# transplant.py zeroes the 700 DJcont core f7.core = [0x08be8d6c, 0x08c2125c) and puts its RAM block in the lower part.  A
# stock word left pointing at a routine there is a jump into zeros (or into our RAM), e.g. the IRQ0 thunk's pool
# word 0x08d2e164 = the 700 DspIsr 0x08c1f528: a fatal illegal-instruction exception at the first DSP message, the first
# loop wrap.  Every aligned word of the final app (outside the core itself, P0 / P1 / P2, even value) that points into it
# must be one of:
#   ours       not the stock word: inside the RAM block [ram_base, ram_end] (its end as a bound), or in the DSP program
#              (C6x code / data the SH-4 never reads as addresses: [dsp_base, image end))
#   declared   a stock word in DEAD_STOCK (reviewed: unreached, or not an address at all)
#   data       a stock word in DEAD_DATA_AREA that no `mov.l @(disp,pc)` outside that area reads and no Ghidra function holds
# Anything else FAILS: rewire it (as the IRQ0 word is) or check it and add it to DEAD_STOCK.  Plus the ISR census: every ISR
# descriptor the live stock code hands to cre_isr (0x08e03924) has a routine (through one `mov.l @(d,pc),Rn ; jmp @Rn`
# thunk) outside the core and not zero.
DEAD_DATA_AREA = (0x08f30000, 0x09160000)       # stock resource data (bitmaps / fonts) after the .data image: no code
_TT = ('the 700 engine\'s task / ISR table 0x0807a49c.. (records of 0x1c: the entry word): read only by the old core\'s own '
       'start-up 0x08c1fddc.. (pointers 0xa807a494.. at 0x08c200e8..0x08c20194, inside the zeroed core); the boot init call '
       'into it is rewired to init_shim (transplant n_init == 2), so no record is created')
# The pool of FUN_08ddf382 (five words, the flag read 0x08bf5c5a too) is not in DEAD_STOCK: the USB device side is the
# USB Audio Class streaming OUT pipe 1 (the 700 as a computer's sound card), its callback calls the copied MK2
# accessors (DF_WORDS below)
_IP = ('not data: two instructions of a live stock function (mov #0x%02x,r0 ; mov.l @(r0,r11),r8 = 0xe0%02x 0x08be), no '
       '`mov.l` reads it')
_DD = 'stock data (no `mov.l` reads it, no Ghidra function holds it): %s'
DEAD_STOCK = {
    0x0807a49c: _TT, 0x0807a4b8: _TT, 0x0807a4d4: _TT, 0x0807a4f0: _TT, 0x0807a50c: _TT, 0x0807a528: _TT,
    0x0807a544: _TT + ' (0x08bf5bd4 = the 700 DSP-message task)',
    0x0807a564: _TT + ' (the record 0x0807a558 = the old core\'s own ISR descriptor {0, 0, 0x43, 0x08c211b2})',
    # the five _DF words (0x08ddf464 / 470 / 474 / 478 / 47c) are not here: s20 points
    # them at the copied MK2 accessors (transplant DF_WORDS); dead_core checks their exact values instead (DF_WORDS below)
    0x08ce6454: _IP % (0x40, 0x40), 0x08d31ba8: _IP % (0x50, 0x50),
    0x0807fe14: _DD % 'an encoded block (the same 36 bytes at 0x080d6ee4)', 0x080d6ee4: _DD % 'the same block as 0x0807fe14',
    0x080b76ac: _DD % 'an ascending halfword table (.. 0x080c 0x0866 0x08c0 0x0910 ..)',
    0x080bc094: _DD % 'a table of halfword pairs (.. 0xfe9c 0xa8be 0xfe9c 0xa9b5 ..)',
    0x080ea9b4: _DD % 'a halfword table (0x88b8 0x88c0 0x88be ..)',
    0x08e657f0: _DD % 'the .data image: a halfword table 0x88b9..0x88c5', 0x08e657f4: _DD % 'the same table',
    0x08e6fd98: _DD % 'the .data image: a halfword table 0x88b9..0x88c6', 0x08e6fd9c: _DD % 'the same table',
    0x09161548: _DD % 'resource data just past DEAD_DATA_AREA',
}
DF_FN, DF_STUB = (0x08ddf382, 0x08ddf480), (0x08ddf0a2, 0x08ddf0ce)
# FUN_08ddf382's pool words -> the copies of the MK2 accessors its twin
# 0x09563eac calls (literal values on purpose, not taken from transplant.py); FUN_08ddf360's word 0x08ddf460 -> the
# api_08bf5d44 shim, whose MK2 helper 0x0931e168 (copy) returns 0x11837bf0 + n * 0x830 once route B ran (its literal word
# = the helper copy + 0x7c: the MK2 0x11837670 in stage 20 alone, the 700 twin's 0x11837bf0 from stage 21 on)
DF_WORDS = {0x08ddf464: 0x0931e0c8, 0x08ddf470: 0x0931e140, 0x08ddf474: 0x0931e0f0, 0x08ddf478: 0x0931e118,
            0x08ddf47c: 0x0931e0a0}
DF_BUF = (0x08ddf460, 0x08bf5d44, 0x0931e168, 0x7c, 0x11837670, 0x11837bf0)   # (word, API entry, helper, literal +, MK2, 700)
CRE_ISR, ISR_N = 0x08e03924, 22           # (ISR_N: the census count, pinned)


def dead_core(img, s20):
    """(lines, fails): no live word of the app points at a routine of the zeroed 700 core"""
    lines, fails = [], 0

    def chk(c, m):
        nonlocal fails
        fails += not c
        lines.append(('  ok   ' if c else '  FAIL ') + m)
    f = FW('700')
    st = f.d
    lo7, hi7 = f.core
    ram_lo, ram_hi, dsp = s20['ram_base'], s20['ram_end'], s20['dsp_base']
    readers = collections.defaultdict(list)
    for off in range(0, len(img) - 2, 2):
        op = img[off] | img[off + 1] << 8
        if op >> 12 == 0xd:
            pc = B + off
            readers[(pc & ~3) + 4 + (op & 0xff) * 4].append(pc)
    bad, decl, data, ours, dspn = [], set(), 0, 0, 0
    for i, (w,) in enumerate(struct.iter_unpack('<I', img[:len(img) & ~3])):
        a = B + 4 * i
        if lo7 <= a < hi7 or w >= 0xc0000000 or w & 1:
            continue
        p = phys(w)
        if not lo7 <= p < hi7:
            continue
        stock = a - B + 4 <= len(st) and img[a - B:a - B + 4] == st[a - B:a - B + 4]
        if not stock:
            if a >= dsp:
                dspn += 1
            elif ram_lo <= p <= ram_hi:
                ours += 1
            else:
                bad.append('%#x = %#x (ours, outside the RAM block %#x..%#x)' % (a, w, ram_lo, ram_hi))
        elif a in DEAD_STOCK:
            decl.add(a)
        elif DEAD_DATA_AREA[0] <= a < DEAD_DATA_AREA[1] and f.owner(a) is None and not [
                x for x in readers.get(a, ()) if not DEAD_DATA_AREA[0] <= x < DEAD_DATA_AREA[1]]:
            # (a `mov.l`-shaped halfword inside the resource data itself is data too)
            data += 1
        else:
            bad.append('%#x = %#x (stock word%s%s)' % (a, w, ', read by `mov.l` at ' + ' '.join(
                '%#x' % x for x in readers[a][:2]) if readers.get(a) else '', ', in FUN_%08x' % f.owner(a) if f.owner(a)
                else ''))
    chk(not bad, 'no word of the app points at a routine of the zeroed 700 core %#x..%#x: %d of ours into the RAM block, '
        '%d in the DSP program, %d declared stock words (DEAD_STOCK), %d stock resource words (no reader) %s' % (
            lo7, hi7, ours, dspn, len(decl), data, bad[:6]))
    # the declared words: still the stock words they were reviewed as (else the entry is stale) and FUN_08ddf382 unreached
    gone = sorted(set(DEAD_STOCK) - decl)
    chk(not gone, 'every DEAD_STOCK word is still there with its stock value (the review holds) %s' % [hex(x) for x in gone])
    # FUN_08ddf382 (its pool words are DF_WORDS): its referrers are exactly the reviewed chain - no word, only the stub's `bra` at
    # 0x08ddf0c6; the stub 0x08ddf0a2..0x08ddf0ce: only FUN_08ddefc8's pool word 0x08ddf1d8, no branch from outside it
    def refs(lo, hi):
        w = [B + 4 * i for i, (v,) in enumerate(struct.iter_unpack('<I', img[:len(img) & ~3]))
             if v < 0xc0000000 and lo <= phys(v) < hi]
        br = []
        for off in range(max(0, lo - B - 0x1004), min(len(img) - 2, hi - B + 0x1000), 2):
            op = img[off] | img[off + 1] << 8
            if op >> 12 in (0xa, 0xb):
                d = op & 0xfff
                t = B + off + 4 + 2 * (d - 0x1000 if d & 0x800 else d)
            elif op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
                d = op & 0xff
                t = B + off + 4 + 2 * (d - 0x100 if d & 0x80 else d)
            else:
                continue
            if lo <= t < hi and not lo <= B + off < hi:
                br.append(B + off)
        return w, br
    w1, b1 = refs(*DF_FN)
    w2, b2 = refs(*DF_STUB)
    chk((w1, b1, w2, b2) == ([], [0x08ddf0c6], [0x08ddf1d8], []), 'FUN_08ddf382 (FIXED 2026-11-30, T5-16c: the USB audio '
        'pipe-1 callback) has exactly its reviewed referrers: stub bra 0x8ddf0c6, stub address only in the pool word '
        '0x8ddf1d8 %s' % ([hex(x) for x in w1 + b1 + w2 + b2],))
    # its five pool words = the copied MK2 accessors (s20 spans), the BRDY
    # buffer word = the api_08bf5d44 shim, the helper copy's literal = the MK2's (stage 20) / the 700's (route B ran:
    # dsp_up's DSP-word clear L_dza filled by routeb.py)
    sp = {tuple(int(x, 16) for x in k.split('-')): v for k, v in s20['spans'].items()}
    Cm = lambda m: next((n + m - lo for (lo, hi), n in sp.items() if lo <= m < hi), None)
    u = lambda a: struct.unpack_from('<I', img, a - B)[0]
    rb = 'L_dza' in s20['labels'] and u(s20['labels']['L_dza']) != 0
    dfw = {a: (u(a), Cm(m)) for a, m in DF_WORDS.items()}
    hc = Cm(DF_BUF[2])
    blit = hc is not None and u(hc + DF_BUF[3])
    dfok = all(v == c and c is not None for v, c in dfw.values()) and \
        u(DF_BUF[0]) == s20.get('xref', {}).get('api', {}).get('%#x' % DF_BUF[1]) and \
        blit == (DF_BUF[5] if rb else DF_BUF[4])
    chk(dfok, 'FUN_08ddf382\'s pool words = the copied MK2 accessors %s, 0x8ddf460 = api_08bf5d44, the helper copy %s\'s '
        'literal = %#x (%s) %s' % (' '.join('%#x' % c for v, c in dfw.values()), hc and hex(hc), blit or 0,
                                   'route B ran: the 700 twin\'s' if rb else 'stage 20: the MK2\'s',
                                   {hex(a): hex(v) for a, (v, c) in dfw.items() if v != c}))
    lines.append('  info OPEN: %d stock words into the old core are NOT proven unreached (DEAD_STOCK, \'OPEN\'): %s' % (
        sum(1 for v in DEAD_STOCK.values() if v.startswith('OPEN')),
        ' '.join('%#x' % a for a, v in sorted(DEAD_STOCK.items()) if v.startswith('OPEN'))))
    # the ISR census
    isr, badisr = [], []
    for e, r in f.fn.items():
        if lo7 <= e < hi7 or CRE_ISR not in r['c']:
            continue
        for pc, pa, sz, v in r['l']:
            q = phys(v)
            if sz != 4 or q % 4 or not B <= q < B + len(st) - 16:
                continue
            rec = struct.unpack_from('<4I', img, q - B)
            if not (rec[0] == 0 and 0x20 <= rec[2] < 0x400 and B <= phys(rec[3]) < B + len(st)):
                continue
            rt = phys(rec[3])
            op0 = struct.unpack_from('<H', img, rt - B)[0]
            op1 = struct.unpack_from('<H', img, rt + 2 - B)[0]
            tgt = rt
            if op0 >> 12 == 0xd and op1 & 0xf0ff == 0x402b and (op0 >> 8) & 0xf == (op1 >> 8) & 0xf:
                tgt = phys(struct.unpack_from('<I', img, (rt & ~3) + 4 + (op0 & 0xff) * 4 - B)[0])
            ok = not lo7 <= tgt < hi7 and B <= tgt < B + len(img) and struct.unpack_from('<H', img, tgt - B)[0] != 0
            isr.append('int %#x %#x%s' % (rec[2], rt, ' -> %#x' % tgt if tgt != rt else ''))
            if not ok:
                badisr.append('descriptor %#x int %#x routine %#x -> %#x' % (q, rec[2], rt, tgt))
    hint = s20.get('hint')
    # MK2CORE_HINTISR: 'ack' (the default; an s20 without 'mode' is 'ack') -> hint_ack;
    # 'mk2' -> the copied MK2 DspIsr (hint 'isr'), hint_ack then listed unreferenced and no word of the app pointing at it
    hmode = hint and hint.get('mode', 'ack')
    hwant = hint and (hint['isr'] if hmode == 'mk2' else hint['ack'])
    hok = hint is not None and hmode in ('ack', 'mk2') and struct.unpack_from('<I', img, hint['lit'] - B)[0] == hwant and \
        struct.unpack_from('<3H', img, hint['thunk'] - B) == (0xd209, 0x422b, 0x0009) and \
        hint.get('unreferenced', []) == ([hint['ack']] if hmode == 'mk2' else [])
    if hok and hmode == 'mk2':
        hok = not [i for i, (v,) in enumerate(struct.iter_unpack('<I', img[:len(img) & ~3])) if v < 0xc0000000 and
                   phys(v) == hint['ack']]
    chk(not badisr and len(isr) == ISR_N and hok, 'ISR census: %d descriptors handed to cre_isr by live stock code, every '
        'routine outside the old core and not zero; IRQ0 (int 0x30, DSP HINT) thunk %s -> %s %s %s' % (
            len(isr), hint and hex(hint['thunk']), 'the copied MK2 DspIsr' if hmode == 'mk2' else 'hint_ack',
            hint and hex(hwant), badisr[:4]))
    return lines, fails


def flac_zero_final(img, s20, s20img):
    """(MK2CORE_FLAC) fw.FLAC_ZERO in the FINAL app: the ranges s20 zero-filled are still zero and no later
    stage made anything point, load, branch or run into them (fw.flac_zero_check; words inherited = the s20 output's or
    the staged DSP program's; halfwords = the traced MK2 code's copies as the final app holds them).  The build switch
    must match the s20 syms (a flac s20 checked without MK2CORE_FLAC=1 would miss the FLAC spans)."""
    import fw, inventory
    lines, fails = [], 0
    if bool(s20.get('flac')) != fw.FLAC:
        return ['  FAIL MK2CORE_FLAC=%d but the s20 syms %s a flac build: run reloc_scan with the build\'s switches' % (
            fw.FLAC, 'are' if s20.get('flac') else 'are not')], 1
    if not fw.FLAC:
        return lines, fails
    fm = FW('mk2')
    tr, _w = inventory.build(fm)
    spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in s20['spans'].items()}
    to_copy = lambda m: next((n + (m - lo) for (lo, hi), n in spans.items() if lo <= m < hi), None)
    tjump = {t for pc, k, t in tr.branches} | {t for pc, k, t in tr.calls if t} | \
        {x for pc, (ma, ts) in tr.tables.items() for x in ts}
    n20 = len(s20img) & ~3

    def inh(a, v):
        o = a - B
        if o + 4 <= n20 and struct.unpack_from('<I', s20img, o)[0] == v:
            return True
        return s20['dsp_base'] <= a < s20['end']
    chw = {to_copy(x) for x in tr.code if to_copy(x) is not None}
    dead, bad = fw.flac_zero_check(img, to_copy, inh, chw, tr.code, tjump)
    ok = not bad and s20['flac'].get('zero') == [list(r) for r in dead]
    lines.append(('  ok   ' if ok else '  FAIL ') + 'FLAC_ZERO: the %d ranges (%d B) s20 zero-filled are zero in the final app; no '
                 'word a later stage wrote points into one, no traced code loads / branches into one, nothing runs into '
                 'one %s' % (len(dead), sum(h - l for l, h in dead), bad[:6]))
    return lines, int(not ok)


def main():
    args = [a for i, a in enumerate(sys.argv[1:]) if not a.startswith('--') and sys.argv[i] != '--mk2']
    img = open(args[0], 'rb').read()
    lines, fails = scan(img)
    if '--mk2' in sys.argv:
        s20 = json.load(open(sys.argv[sys.argv.index('--mk2') + 1]))
        l2, f2 = mk2_residue(img, s20)
        lines += l2
        fails += f2
        l3, f3 = dead_core(img, s20)
        lines += l3
        fails += f3
        import fw as _fw                          # the flac variant only: other builds print nothing new
        if s20.get('flac') or _fw.FLAC:
            _sp = sys.argv[sys.argv.index('--mk2') + 1]
            _s20b = _sp[:-len('.syms.json')] if _sp.endswith('.syms.json') else None
            if _s20b and os.path.isfile(_s20b):
                l4, f4 = flac_zero_final(img, s20, open(_s20b, 'rb').read())
            else:
                l4, f4 = ['  FAIL the s20 image next to %s is missing (FLAC_ZERO needs it)' % _sp], 1
            lines += l4
            fails += f4
    for l in lines:
        print(l)
    print('RESULT reloc_scan %s: %d/%d' % (os.path.basename(args[0]), sum(1 for l in lines if l.startswith('  ok')),
                                           sum(1 for l in lines if l.startswith(('  ok', '  FAIL')))))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
