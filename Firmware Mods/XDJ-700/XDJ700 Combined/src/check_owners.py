#!/usr/bin/env python3
"""check_owners.py <variant> [--build <dir>] [--report] [--snapshot] [--owner-map <out.json>]

Stage ownership over a variant's WHOLE stage list (stock -> s01 .. s19 -> ks19b -> s19c, or -> s20 .. s24 for dsp /
dspcpu), with the declarations of owners.py and the reviewed owners_sites.json:
  * every byte a stage changes is in its own area (past its input's end, or claimed), in cave space nobody owns (a stage
    owns the unchanged 0xff bytes inside its own cave code too: runs <= CAVE_GAP between two bytes it changed), at a
    stock site it declares (SITES), in one of its RULES, a CHAIN word that lists it, a stage-20 CLASS word whose value
    meets the class predicate exactly, or a declared CROSS write
  * a byte another stage owns may change only as a CHAIN word listing both stages (in order) or a CROSS entry
  * claims may not cover another stage's bytes (CROSS aside); only SHRINK stages may shorten the image, to their end
  * every inherited syms key keeps the input stage's value (INHERITS); every CHAIN word's actual writers are an ordered
    subsequence of its declared list; stage 20's class counts are the pinned ones; a CROSS with a pinned count has it
Prints 'ok' lines like check_combined [1] (one per overlap range, with the reason) and, for a FAIL, the declaration line
to paste.  RESULT line last; exit 1 on a failure (in --report mode: exit 0, 'owners: unverified').
--snapshot     write the SITES of this variant's stages into owners_sites.json (field granularity, labelled); review it
--owner-map    write {offset ranges -> stage} as JSON for hook_census.py"""
import sys, os, json, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import owners
from owners import B, Ranges

total = fails = 0
OUT = []
CAVE_GAP = 8          # unchanged 0xff bytes inside a stage's cave code (see run)


def check(cond, msg, quiet=False):
    global total, fails
    total += 1
    if not cond:
        fails += 1
    if not cond or not quiet:
        OUT.append(("  ok   " if cond else "  FAIL ") + msg)


def ranges_of(offs):
    out = []
    for o in sorted(offs):
        if out and o == out[-1][1]:
            out[-1][1] = o + 1
        else:
            out.append([o, o + 1])
    return out


def changed(I, O):
    n = min(len(I), len(O))
    ch = []
    for off in range(0, n, 4096):
        if I[off:off + 4096] != O[off:off + 4096]:
            e = min(off + 4096, n)
            ch.extend(i for i in range(off, e) if I[i] != O[i])
    return ch


_FW = None


def fw700():
    global _FW
    if _FW is None:
        from _tools import mk2core
        mk2core()
        from fw import FW, phys
        f = FW('700')
        pool = {}
        for e, r in f.fn.items():
            for pc, pa, sz, v in r['l']:
                pa = phys(pa)
                for k in range(sz):
                    pool[pa + k] = (pa, sz, e)
        _FW = (f, pool)
    return _FW


def field(a):
    """(lo, hi, label) of the stock field the byte a belongs to: a pool word, an instruction, a data-ROM halfword"""
    f, pool = fw700()
    if a in pool:
        pa, sz, e = pool[a]
        return pa, pa + sz, 'pool FUN_%08x' % e
    e = f.owner(a)
    if e is not None:
        return a & ~1, (a & ~1) + 2, 'code FUN_%08x' % e
    if owners.DATA_ROM[0] <= a < owners.DATA_ROM[1]:
        return a & ~1, (a & ~1) + 2, 'data ROM'
    return a & ~1, (a & ~1) + 2, 'image data'


def run(ctx, sites=None, snapshot=None, quiet_ok=False, chain=None, cross=None):
    """the ownership check over ctx (owners.Ctx); returns (fails, owner bytearray).  snapshot: a dict filled with the
    stage -> [lo, hi, label] SITES this chain needs (instead of checking them)"""
    global total, fails
    chain = owners.CHAIN if chain is None else chain
    cross = owners.CROSS if cross is None else cross
    sites = owners.load_sites()['sites'] if sites is None else sites
    names, datas = ctx.names, ctx.datas
    idx = {n: i for i, n in enumerate(names)}
    stock = ctx.stock
    NST = len(stock)
    maxl = max(len(d) for d in datas)
    owner = bytearray(maxl)
    cave = Ranges([(lo - B, hi - B) for lo, hi in owners.cave_space(stock)])
    # CHAIN words -> declared writer lists (resolved on this chain; a resolver that needs an absent stage drops out)
    cw = {}
    for res, writers, why in chain:
        try:
            ws = res(ctx)
        except (KeyError, ValueError, AssertionError, TypeError):
            if all(ctx.has(w) for w in writers[:1]):
                raise
            continue
        for w in ws:
            for b in range(w, w + 4):
                cw[b] = (w, writers, why)
    actual = collections.defaultdict(list)       # chain word -> its writers in this chain
    # CROSS per writer
    cr = collections.defaultdict(list)
    for ci, (wr, ov, res, why, cnt) in enumerate(cross):
        if ctx.has(wr) and (ov == '*' or ctx.has(ov)):
            try:
                rs = Ranges([(lo - B, hi - B) for lo, hi in res(ctx)])
            except (KeyError, AssertionError):
                check(False, f"CROSS {wr} over {ov}: its symbols are missing ({why})")
                continue
            cr[wr].append((ov, rs, why, ci))
    cross_hits = collections.Counter()
    site_r = {st: Ranges([(lo - B, hi - B) for lo, hi, lab in rs]) for st, rs in sites.items()}
    over_rows = []
    for k in range(1, len(names)):
        nm, I, O = names[k], datas[k - 1], datas[k]
        # inherited syms keys
        inh = owners.INHERITS.get(nm)
        if inh and inh[0] not in ctx.syms and nm in owners.INHERITS_ALT:
            inh = owners.INHERITS_ALT[nm]           # s26 in full: its input is s19c
        if inh and inh[0] in ctx.syms:
            par, exc = inh
            P, S = ctx.syms[par], ctx.syms[nm]
            if P and S:
                miss = [key for key in P if key not in S]
                moved = [key for key in P if key in S and S[key] != P[key] and key not in exc]
                check(not miss and not moved, f"{nm}: every syms key inherited from {par} kept ({len(P)} keys; "
                      f"declared to change: {list(exc)}) missing {miss[:5]} moved {moved[:5]}")
        ch = changed(I, O)
        # length
        if len(O) < len(I):
            want = owners.SHRINK.get(nm)
            ok = want is not None and B + len(O) == want(ctx)
            check(ok, f"{nm}: shortens the image {B + len(I):#x} -> {B + len(O):#x}" +
                  (" (declared SHRINK to its syms end)" if ok else ": UNDECLARED SHRINK - declare it in owners.SHRINK"))
            for o in range(len(O), len(I)):
                owner[o] = 0
        # claims
        own = []
        if nm in owners.CLAIMS:
            try:
                own = [(lo - B, hi - B) for lo, hi in owners.CLAIMS[nm](ctx)]
            except KeyError as e:
                check(False, f"{nm}: claim symbol missing {e}")
        bad = collections.defaultdict(list)
        for lo, hi in own:
            for o in range(max(lo, 0), min(hi, maxl)):
                j = owner[o]
                if j not in (0, k):
                    hit = [ci for ov, rs, why, ci in cr[nm] if ov in (names[j], '*') and o in rs]
                    if hit:
                        cross_hits[hit[0]] += 1
                        over_rows.append((nm, names[j], B + o, 'CROSS (claim): ' + cross[hit[0]][3]))
                    else:
                        bad[names[j]].append(o)
                owner[o] = k
        for j, offs in bad.items():
            for a, b in ranges_of(offs):
                check(False, f"{nm}: its claim {B + a:#010x}..{B + b:#010x} covers {j}'s bytes - FEATURE LOSS / overlap, "
                      f"not declared: add  ('{nm}', '{j}', lambda c: [({B + a:#x}, {B + b:#x})], '<why>', None)  to owners.CROSS")
        ownR = Ranges(own)
        rules = Ranges([(lo - B, hi - B) for lo, hi in owners.RULES[nm](ctx)]) if nm in owners.RULES else Ranges([])
        cls = owners.s20_classes(ctx) if nm == 's20' else {}
        clsc = collections.Counter()
        undecl = collections.defaultdict(list)       # (kind, other owner) -> offsets
        snap = []
        for o in ch:
            a = B + o
            j = owner[o]
            if a in cw and j != k:
                w = cw[a][0]
                if not actual[w] or actual[w][-1] != nm:
                    actual[w].append(nm)
            if j == k or o in ownR:
                pass
            elif a in cw:
                if nm in cw[a][1] and (j == 0 or names[j] in cw[a][1]):
                    if j:
                        over_rows.append((nm, names[j], a, cw[a][2]))
                else:
                    undecl[('chain', names[j], cw[a][0])].append(o)
            elif j == 0 and (o in cave or o in rules or (a & ~3) in cls):
                if (a & ~3) in cls:
                    clsc[(a & ~3, cls[a & ~3])] = 1
            elif j == 0 and o < NST and snapshot is not None:
                snap.append(a)
            elif j == 0 and nm in site_r and o in site_r[nm]:
                pass
            else:
                hit = [(ci, why) for ov, rs, why, ci in cr[nm] if ov in (names[j], '*') and o in rs]
                if hit:
                    cross_hits[hit[0][0]] += 1
                    over_rows.append((nm, names[j], a, 'CROSS: ' + hit[0][1]))
                else:
                    undecl[('site' if j == 0 else 'cross', names[j], None)].append(o)
            owner[o] = k
        for o in range(len(I), len(O)):
            owner[o] = k
        # cave code that keeps a stock 0xff byte (the low byte of `mov #-1,rN`, a .word 0xffff, a
        # 0xffffffff literal) leaves that byte unchanged, so it would stay "cave space nobody owns" and a later stage could
        # rewrite it unnoticed: a run of at most CAVE_GAP unowned cave bytes between two bytes this stage changed is its own
        kc = sorted(o for o in ch if o in cave and owner[o] == k)
        for p, q in zip(kc, kc[1:]):
            if 1 < q - p <= CAVE_GAP + 1 and not any(owner[x] for x in range(p + 1, q)):
                for x in range(p + 1, q):
                    owner[x] = k
        # stage 20's classes: exact counts
        if nm == 's20':
            got = collections.Counter(cls.values())
            ins = collections.Counter(c for (w, c) in clsc)
            for c, n in owners.CLASS_COUNT.items():
                check(got[c] == n, f"s20 class '{c}': {got[c]} rewired words meet its exact-value predicate (pinned {n}; "
                      f"{ins[c]} of them stock pool words, the rest in declared CROSS areas)")
            # every word the transplant reports rewired must meet its class predicate (wherever it lies)
            x = ctx.sy('s20').get('xref', {})
            want = set(x.get('api_words', [])) | set(x.get('init_words', [])) | {a for a, o7, m in x.get('ctx', [])} | \
                set(ctx.sy('s20').get('own8', {}).get('reloc', []))
            missing = sorted(w for w in want if w not in cls)
            check(not missing, f"s20: every rewired word meets its class predicate ({len(want)} words) {[hex(w) for w in missing[:6]]}")
        if snapshot is not None and snap:
            rs = []
            for a in sorted(set(snap)):
                lo, hi, lab = field(a)
                if rs and lo <= rs[-1][1] and rs[-1][2] == lab:
                    rs[-1][1] = max(rs[-1][1], hi)
                elif not rs or lo >= rs[-1][1]:
                    rs.append([lo, hi, lab])
            snapshot[nm] = rs
        for (kind, j, w), offs in sorted(undecl.items(), key=lambda kv: kv[1][0]):
            for a, b in ranges_of(offs):
                if kind == 'chain':
                    check(False, f"{nm}: {B + a:#010x}..{B + b:#010x} over {j}: chain word {w:#x} does not list {nm}"
                          f"{' after ' + j if j != 'stock' else ''} - add '{nm}' to its owners.CHAIN writer list")
                elif kind == 'site':
                    lo, hi, lab = field(B + a)
                    check(False, f"{nm}: {B + a:#010x}..{B + b:#010x} stock bytes ({lab}) not declared - run "
                          f"check_owners.py --snapshot and review, or add  [{B + a:#x}, {B + b:#x}, \"{lab}\"]  to "
                          f"owners_sites.json sites.{nm}")
                else:
                    check(False, f"{nm}: {B + a:#010x}..{B + b:#010x} over {j}: NOT DECLARED - add  ('{nm}', '{j}', "
                          f"lambda c: [({B + a:#x}, {B + b:#x})], '<why>', None)  to owners.CROSS")
    # runtime-rewritten literals (owners.RUNTIME): the stage's table as its syms say, the
    # pinned counts, every word's build-time value kept by every later stage, the table and its hook words to the end
    for st, fn in owners.RUNTIME.items():
        if not ctx.has(st):
            continue
        try:
            ents = fn(ctx)
        except (KeyError, AssertionError, struct.error) as e:
            check(False, f"{st}: runtime-rewritten literals: its table / syms unreadable ({e!r})")
            continue
        if not ents:
            check(True, f"{st}: no runtime-rewritten literals in this build (not a LINK_C2 build)")
            continue
        k0, S = idx[st], ctx.sy(st)
        nent, nrw = owners.RUNTIME_COUNT[st]
        rw = [e for e in ents if e[3]]
        check(len(ents) == nent and len(rw) == nrw and all(e[4] for e in ents) and
              sorted(S['C2_PATCH'].values()) == sorted(e[0] for e in ents),
              f"{st}: runtime-rewritten literals: {len(ents)} table entries / {len(rw)} rewritten at run time "
              f"(pinned {nent} / {nrw}), every address named in its syms C2_PATCH")
        tlo = S['C2_TABLE'] - 8 - B
        thi = S['C2_TABLE'] + 16 * len(ents) + 4 - B
        bad = []
        for k in range(k0 + 1, len(names)):
            D = datas[k]
            for a, v1, v2, kind, nm in ents:
                if struct.unpack_from('<I', D, a - B)[0] != v1:
                    bad.append(f"{names[k]} changed {nm} {a:#x}")
            if D[tlo:thi] != datas[k0][tlo:thi]:
                bad.append(f"{names[k]} changed the table")
        hk, hn = owners.RUNTIME_HOOKS[st]
        for h in hn:
            a = S[hk][h]
            if struct.unpack_from('<I', datas[-1], a - B)[0] != struct.unpack_from('<I', datas[k0], a - B)[0]:
                bad.append(f"hook word {h} {a:#x} changed after {st}")
        check(not bad, f"{st}: the {len(ents)} runtime-rewritten / checked words keep their build-time (C1) values in every "
              f"later stage ({len(names) - 1 - k0} stages), the table {B + tlo:#x}..{B + thi:#x} and the hook words "
              f"{', '.join(hn)} unchanged to {names[-1]} (else c2_init falls back to C1 on the player) {bad[:4]}")
    # run-time switched words (owners.RUNTIME_WORDS): the pinned count, every word's build-time value from the stage's
    # own image to the last, its hook words unchanged to the last image
    for st, fn in owners.RUNTIME_WORDS.items():
        if not ctx.has(st):
            continue
        try:
            ents = fn(ctx)
            keep = owners.RUNTIME_WORDS_KEEP[st](ctx)
        except (KeyError, AssertionError, struct.error) as e:
            check(False, f"{st}: run-time switched words: its syms unreadable ({e!r})")
            continue
        k0 = idx[st]
        n_ = owners.RUNTIME_WORDS_COUNT[st]
        check(len(ents) == n_ and all(e[1] in (2, 4) and e[3] in ('image', 'ram', 'read') for e in ents),
              f"{st}: run-time switched words: {len(ents)} (pinned {n_})")
        bad = []
        for k in range(k0, len(names)):
            D = datas[k]
            for a, sz, v, kind, nm in ents:
                if int.from_bytes(D[a - B:a - B + sz], 'little') != v:
                    bad.append(f"{names[k]} changed {nm} {a:#x}")
        for a, lab in keep:
            if struct.unpack_from('<I', datas[-1], a - B)[0] != struct.unpack_from('<I', datas[k0], a - B)[0]:
                bad.append(f"hook word {lab} {a:#x} changed after {st}")
        check(not bad, f"{st}: the {len(ents)} run-time switched words keep their build-time values from {st} to "
              f"{names[-1]} ({len(names) - k0} images), its {len(keep)} hook words unchanged to {names[-1]} {bad[:4]}")
    # CHAIN writer order
    for w, ws in sorted(actual.items()):
        dec = cw[w][1]
        pos = [dec.index(s) for s in ws if s in dec]
        check(pos == sorted(pos) and len(pos) == len(ws), f"chain word {w:#x}: writers {ws} in the declared order {dec}",
              quiet=True)
    # CROSS pinned counts
    for ci, (wr, ov, res, why, cnt) in enumerate(cross):
        if cnt is not None and ctx.has(wr) and ctx.has(ov):
            got = cross_hits[ci]
            check(got == cnt, f"CROSS {wr} over {ov}: {got} bytes (pinned {cnt}): {why}")
    # the overlap rows (merged per stage / owner / reason)
    rows = collections.defaultdict(list)
    for nm, j, a, why in over_rows:
        rows[(nm, j, why)].append(a - B)
    for (nm, j, why), offs in sorted(rows.items(), key=lambda kv: (idx[kv[0][0]], kv[1][0])):
        rs = ranges_of(offs)
        lst = ' '.join(f"{B + a:#010x}+{b - a}" for a, b in rs[:4]) + (' ...' if len(rs) > 4 else '')
        check(True, f"{nm} over {j}: {sum(b - a for a, b in rs)} B in {len(rs)} ranges ({lst}): {why}", quiet=quiet_ok)
    return owner


def main():
    args = sys.argv[1:]
    variant = args[0]
    build = args[args.index('--build') + 1] if '--build' in args else None
    report = '--report' in args or not owners.ENFORCE.get(variant)
    ctx = owners.Ctx(variant, build)
    print(f"[owners] {variant}: stage ownership over {len(ctx.names) - 1} stages ({' '.join(ctx.names[1:])})"
          + (" - REPORT MODE (no reviewed snapshot for this variant: owners unverified)" if report else ''))
    if '--snapshot' in args:
        snap = {}
        run(ctx, snapshot=snap)
        data = owners.load_sites()
        for st, rs in snap.items():
            data['sites'][st] = rs
        data.setdefault('meta', {})['sites_from'] = data.get('meta', {}).get('sites_from', []) + [variant]
        json.dump(data, open(owners.SITES_PATH, 'w'), indent=0, sort_keys=True)
        print(f"snapshot: {sum(len(v) for v in snap.values())} ranges for {len(snap)} stages -> {owners.SITES_PATH}")
        return 0
    owner = run(ctx)
    for l in OUT:
        print(l)
    if '--owner-map' in args:
        p = args[args.index('--owner-map') + 1]
        rs, cur = [], None
        for o, v in enumerate(owner):
            if v:
                if cur and cur[1] == o and cur[2] == v:
                    cur[1] = o + 1
                else:
                    cur = [o, o + 1, v]
                    rs.append(cur)
        json.dump({'names': ctx.names, 'ranges': [[B + a, B + b, ctx.names[v]] for a, b, v in rs]}, open(p, 'w'))
    print(f"RESULT owners {variant}: {total - fails}/{total}" + (" (report mode: owners unverified)" if report else ''))
    return 0 if (report or not fails) else 1


if __name__ == '__main__':
    sys.exit(main())
