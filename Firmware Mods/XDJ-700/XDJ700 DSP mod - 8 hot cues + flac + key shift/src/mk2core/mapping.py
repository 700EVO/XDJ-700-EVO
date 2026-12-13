"""mapping.py: where every outside MK2 address the copied code uses lands on the 700.
  ext   MK2 function -> 700 function, decided in this order:
          MANUAL_EXT (manual.py, checked by hand, with the reason)
          an exact twin (instruction shape with literals / branch displacements masked, unique in the 700)
          the position votes of the paired DJcont functions (pairing.py) when the voted function also has the shape
            (similarity >= 0.5)
          the best shape match between the nearest exact-twin anchors around it (similarity >= 0.85, clearly ahead)
        anything else stays OPEN and stops the build
  glob  MK2 RAM -> 700 RAM: MANUAL_GLOB / PRIVATE (manual.py), else the position votes (checked by hand in manual.py
        when they disagree)
`python3 -I mapping.py` prints every non-twin decision and the open items; writes build/mk2core/mapping.json."""
import bisect, difflib, json, os, sys, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, PROJ, phys
import pairing, manual

MASKED = (0xd, 0x9, 0xa, 0xb)


def sig(fw, e):
    n = fw.fn[e]['n'] // 2
    out = []
    for i in range(min(n, 600)):
        w = fw.u16(e + 2 * i); h = w >> 12
        if h in MASKED or (w & 0xff00) in (0x8900, 0x8b00, 0x8d00, 0x8f00, 0xc700):
            out.append(w & 0xff00)
        else:
            out.append(w)
    return (fw.fn[e]['n'], tuple(out))


class Matcher:
    def __init__(self, f7, fm):
        self.f7, self.fm = f7, fm
        idx = collections.defaultdict(list)
        for e in f7.fn:
            idx[sig(f7, e)].append(e)
        self.twin = {}
        for e in fm.fn:
            h = idx.get(sig(fm, e), [])
            if len(h) == 1:
                self.twin[e] = h[0]
        self.anch = {e: t for e, t in self.twin.items() if fm.fn[e]['n'] >= 24}
        self.ak = sorted(self.anch)

    def sim(self, a7, am):
        ta, tb = pairing.shape(self.f7, a7), pairing.shape(self.fm, am)
        if min(len(ta), len(tb)) / max(len(ta), len(tb), 1) < 0.4:
            return 0.0
        return difflib.SequenceMatcher(None, ta, tb, autojunk=False).ratio()

    def window(self, e):
        i = bisect.bisect_left(self.ak, e)
        lo = self.anch[self.ak[i - 1]] if i > 0 else None
        j = i + (1 if i < len(self.ak) and self.ak[i] == e else 0)
        hi = self.anch[self.ak[j]] if j < len(self.ak) else None
        if lo is None or hi is None or not lo < hi or hi - lo > 0x20000:
            return []
        return [x for x in self.f7.entries if lo < x < hi]

    def best(self, e):
        c = sorted(((self.sim(x, e), x) for x in self.window(e)), reverse=True)
        return c[:3]


def call_votes(f7, fm, pairs):
    """callee pairs from the paired DJcont functions' call sequences (callalign.py)"""
    import callalign
    cv = collections.defaultdict(collections.Counter)
    for a7, am, s in pairs:
        for a, b, op in callalign.align(f7, fm, am, a7):
            if a and b:
                cv[a[1]][b[1]] += 1
    return cv


def build(f7, fm, words, verbose=False):
    pairs, votes = pairing.load(f7, fm)
    cvotes = call_votes(f7, fm, pairs)
    M = Matcher(f7, fm)
    ext = sorted({w['a'] for w in words if w['cls'] == 'ext'})
    glob = sorted({w['a'] for w in words if w['cls'] == 'glob'})
    emap, how = {}, {}
    for e in ext:
        vt = votes.get(e) or votes.get(e | 0x80000000) or votes.get(e | 0xa0000000)
        top = phys(vt.most_common(1)[0][0]) if vt else None
        if e in manual.MANUAL_EXT:
            emap[e], how[e] = manual.MANUAL_EXT[e][0], 'manual: ' + manual.MANUAL_EXT[e][1]
            continue
        if e in M.twin:
            emap[e], how[e] = M.twin[e], 'twin'
            continue
        cv = cvotes.get(e)
        if cv:
            ctop, cn = cv.most_common(1)[0]
            if cn / sum(cv.values()) >= 0.6 and M.sim(ctop, e) >= 0.5:
                emap[e], how[e] = ctop, 'calls %d/%d sim %.2f' % (cn, sum(cv.values()), M.sim(ctop, e))
                continue
        if top is not None and top in f7.fn:
            s = M.sim(top, e)
            if s >= 0.5:
                emap[e], how[e] = top, 'votes %d/%d sim %.2f' % (vt.most_common(1)[0][1], sum(vt.values()), s)
                continue
        b = M.best(e)
        if b and b[0][0] >= 0.85 and (len(b) == 1 or b[0][0] - b[1][0] >= 0.1):
            emap[e], how[e] = b[0][1], 'window sim %.2f (next %.2f)' % (b[0][0], b[1][0] if len(b) > 1 else 0)
            continue
        emap[e], how[e] = None, 'OPEN votes %s window %s' % (
            vt and [(hex(k), n) for k, n in vt.most_common(2)], [(round(s, 2), hex(x)) for s, x in b])
    gmap, ghow = {}, {}
    for g in glob:
        vt = votes.get(g)
        if g in manual.MANUAL_GLOB:
            gmap[g], ghow[g] = manual.MANUAL_GLOB[g][0], 'manual: ' + manual.MANUAL_GLOB[g][1]
        elif g in manual.PRIVATE_GLOB_RANGES_LOOKUP():
            gmap[g], ghow[g] = 'private', 'private static (new RAM)'
        elif False:
            gmap[g], ghow[g] = manual.MANUAL_GLOB[g][0], 'manual: ' + manual.MANUAL_GLOB[g][1]
        elif vt and len(vt) == 1:
            gmap[g], ghow[g] = vt.most_common(1)[0][0], 'votes %d' % sum(vt.values())
        else:
            gmap[g], ghow[g] = None, 'OPEN votes %s' % (vt and [(hex(k), n) for k, n in vt.most_common(3)])
    # two MK2 words on one 700 word: the copied code would read one variable where it means another
    seen = {}
    for g in sorted(gmap):
        t = gmap[g]
        if isinstance(t, int):
            assert t not in seen, 'glob %#x and %#x both map to %#x (%s / %s)' % (seen[t], g, t, ghow[seen[t]], ghow[g])
            seen[t] = g
    return emap, how, gmap, ghow


if __name__ == '__main__':
    import inventory
    f7, fm = FW('700'), FW('mk2')
    tr, words = inventory.build(fm)
    emap, how, gmap, ghow = build(f7, fm, words)
    users = collections.defaultdict(set)
    for w in words:
        users[w['a']].add(w['fn'])
    print('== ext', len(emap), collections.Counter(h.split()[0].rstrip(':') for h in how.values()))
    for e in sorted(emap):
        if how[e] != 'twin':
            t = emap[e] if emap[e] is None or isinstance(emap[e], str) else hex(emap[e])
            print(f'  {e:#010x} ({fm.fn[e]["n"]:5d} B) -> {t} [{how[e]}] users '
                  f'{sorted(hex(u) for u in users[e] if u)[:3]}')
    print('== glob', len(gmap), collections.Counter(h.split()[0].rstrip(':') for h in ghow.values()))
    for g in sorted(gmap):
        if gmap[g] != 'private':
            t = gmap[g] if gmap[g] is None or isinstance(gmap[g], str) else hex(gmap[g])
            print(f'  {g:#010x} -> {t} [{ghow[g]}] users '
                  f'{sorted(hex(u) for u in users[g] if u)[:3]}')
    json.dump({'ext': {str(k): v for k, v in emap.items()}, 'glob': {str(k): v for k, v in gmap.items()}},
              open(os.path.join(PROJ, 'build', 'mk2core', 'mapping.json'), 'w'))
