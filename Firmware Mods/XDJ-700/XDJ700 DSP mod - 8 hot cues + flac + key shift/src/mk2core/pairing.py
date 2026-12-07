"""pairing.py: pair the 700's DJcont functions with the MK2's (order-preserving alignment on a fuzzy instruction-shape
similarity), then pair the literal words of paired functions by position -> MK2 value -> 700 value votes.
Cached in build/mk2core/pairing.json (delete it to recompute; ~30 s)."""
import difflib, json, os, sys, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, PROJ, phys


def shape(fw, e):
    out = []
    for i in range(fw.fn[e]['n'] // 2):
        w = fw.u16(e + 2 * i); h = w >> 12
        if h in (0x7, 0xe, 0xd, 0x9, 0xa, 0xb, 0xc, 0x5, 0x1, 0x8):
            out.append(w & 0xf000 | (w & 0x0f00 if h in (0x8, 0xc) else 0))
        else:
            out.append(w & 0xf00f)
    return out


def align(f7, fm, L7, LM, band=120, thr=0.6):
    T7 = {e: shape(f7, e) for e in L7}; TM = {e: shape(fm, e) for e in LM}
    cache = {}
    def sim(a, b):
        k = (a, b)
        if k not in cache:
            ta, tb = T7[a], TM[b]
            if min(len(ta), len(tb)) / max(len(ta), len(tb), 1) < 0.5:
                cache[k] = 0.0
            else:
                cache[k] = difflib.SequenceMatcher(None, ta, tb, autojunk=False).ratio()
        return cache[k]
    n, m = len(L7), len(LM)
    NEG = -1e9; GAP = -0.05
    S = [[NEG] * (m + 1) for _ in range(n + 1)]; P = [[None] * (m + 1) for _ in range(n + 1)]
    S[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            if abs(i * m / max(n, 1) - j) > band:
                continue
            best, bp = NEG, None
            if i > 0 and S[i-1][j] > NEG / 2 and S[i-1][j] + GAP > best: best, bp = S[i-1][j] + GAP, 'u'
            if j > 0 and S[i][j-1] > NEG / 2 and S[i][j-1] + GAP > best: best, bp = S[i][j-1] + GAP, 'l'
            if i > 0 and j > 0 and S[i-1][j-1] > NEG / 2:
                s = sim(L7[i-1], LM[j-1])
                if s >= thr and S[i-1][j-1] + s > best: best, bp = S[i-1][j-1] + s, 'd'
            S[i][j], P[i][j] = best, bp
    i, j = n, m; pairs = []
    while i > 0 or j > 0:
        bp = P[i][j]
        if bp == 'd': pairs.append((L7[i-1], LM[j-1], round(sim(L7[i-1], LM[j-1]), 3))); i -= 1; j -= 1
        elif bp == 'u': i -= 1
        else: j -= 1
    return pairs[::-1]


def kind(fw, v):
    a = phys(v)
    if a in fw.fn: return 'F'
    if fw.in_image(a): return 'S'
    if 0x08000000 <= v < 0x10000000: return 'R'
    return 'C%x' % v


def literal_votes(f7, fm, pairs):
    votes = collections.defaultdict(collections.Counter)
    for a7, am, s in pairs:
        l7 = [v for pc, pa, sz, v in sorted(f7.fn[a7]['l']) if sz == 4]
        lm = [v for pc, pa, sz, v in sorted(fm.fn[am]['l']) if sz == 4]
        k7 = [kind(f7, v) for v in l7]; km = [kind(fm, v) for v in lm]
        sm = difflib.SequenceMatcher(None, km, k7, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == 'equal' or (op == 'replace' and i2 - i1 == j2 - j1):
                for i, j in zip(range(i1, i2), range(j1, j2)):
                    votes[lm[i]][l7[j]] += 1
    return votes


def load(f7=None, fm=None):
    path = os.path.join(PROJ, 'build', 'mk2core', 'pairing.json')
    if os.path.exists(path):
        j = json.load(open(path))
        return [tuple(p) for p in j['pairs']], {int(k): collections.Counter({int(a): n for a, n in v.items()})
                                                 for k, v in j['votes'].items()}
    f7 = f7 or FW('700'); fm = fm or FW('mk2')
    pairs = align(f7, fm, f7.core_fns(), fm.core_fns())
    votes = literal_votes(f7, fm, pairs)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({'pairs': pairs, 'votes': {str(k): {str(a): n for a, n in v.items()} for k, v in votes.items()}},
              open(path, 'w'))
    return pairs, votes


if __name__ == '__main__':
    pairs, votes = load()
    print(len(pairs), 'pairs;', sum(1 for p in pairs if p[2] == 1.0), 'identical')
