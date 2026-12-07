"""callalign.py <mk2 fn> <700 fn> : the two functions' calls in code order (literal function pointers), aligned by the
callee's shape and the 6 instructions before the call, to read which 700 callee stands for which MK2 callee."""
import difflib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, phys
import pairing


def calls(fw, e):
    out = []
    for pc, pa, sz, v in sorted(fw.fn[e]['l']):
        t = phys(v)
        if sz == 4 and t in fw.fn:
            ctx = tuple(pairing.shape(fw, t)[:6]) + (fw.fn[t]['n'],)
            out.append((pc, t, ctx))
    return out


def align(f7, fm, em, e7):
    cm, c7 = calls(fm, em), calls(f7, e7)
    sm = difflib.SequenceMatcher(None, [c[2] for c in cm], [c[2] for c in c7], autojunk=False)
    res = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal' or (op == 'replace' and i2 - i1 == j2 - j1):
            for i, j in zip(range(i1, i2), range(j1, j2)):
                res.append((cm[i], c7[j], op))
        else:
            for i in range(i1, i2): res.append((cm[i], None, op))
            for j in range(j1, j2): res.append((None, c7[j], op))
    return res


if __name__ == '__main__':
    fm, f7 = FW('mk2'), FW('700')
    em, e7 = int(sys.argv[1], 16), int(sys.argv[2], 16)
    want = {int(x, 16) for x in sys.argv[3:]}
    for a, b, op in align(f7, fm, em, e7):
        if want and not ((a and a[1] in want) or (b and b[1] in want)):
            continue
        print(f'{op:8s} ' + (f'{a[0]:#x} -> {a[1]:#x} ({fm.fn[a[1]]["n"]})' if a else ' ' * 30) + '   |   ' +
              (f'{b[0]:#x} -> {b[1]:#x} ({f7.fn[b[1]]["n"]})' if b else ''))
