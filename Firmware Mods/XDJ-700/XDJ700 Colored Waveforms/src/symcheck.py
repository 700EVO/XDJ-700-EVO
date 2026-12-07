"""symcheck.py: the colour verifiers' optional cross-check of their hard-coded RAM / cave
constants against the stage symbols.  Only through an explicit argument, `--syms <stage .syms.json>` (repeatable):
Combined passes the stage files (s04 / s06 / s09); it never looks for a file next to the image (Combined runs the
verifiers on its final app, whose syms are Key Shift's).  Every listed key must exist in at least one given file and
equal the constant in every file that has it: a missing key FAILS (no silent skip).  Without --syms nothing changes."""
import json


def paths(argv):
    return [argv[i + 1] for i, a in enumerate(argv) if a == '--syms' and i + 1 < len(argv)]


def positional(argv, start=1):
    """argv[start:] without the --options and the files after --syms"""
    skip = {i + 1 for i, a in enumerate(argv) if a == '--syms'}
    return [a for i, a in enumerate(argv) if i >= start and i not in skip and not a.startswith('--')]


def run(argv, pairs, check):
    """pairs {syms key: the verifier's constant}; check(cond, msg) is the verifier's own"""
    ps = paths(argv)
    if not ps:
        return
    files = [(p, json.load(open(p))) for p in ps]
    # a key 'prefix:KEY' is looked up only in the files whose name starts with prefix (e.g. 's09_link:CAVE': every colour
    # stage has its own CAVE)
    split = lambda k: k.split(':', 1) if ':' in k else ('', k)
    sel = lambda k: [(p, S) for p, S in files if p.split('/')[-1].startswith(split(k)[0])]
    miss = [k for k in pairs if not any(split(k)[1] in S for p, S in sel(k))]
    bad = ['%s=%#x (%s says %#x)' % (k, v, p.split('/')[-1], S[split(k)[1]]) for k, v in pairs.items()
           for p, S in sel(k) if split(k)[1] in S and S[split(k)[1]] != v]
    check(not miss and not bad, 'syms match: %d constants = the stage symbols of %s%s%s' % (
        len(pairs), ', '.join(p.split('/')[-1] for p in ps), ' MISSING KEYS %s' % miss if miss else '',
        ' DIFFERING %s' % bad if bad else ''))
