"""inventory guards: the build passes them, and each one alone catches a false entry that turns live code into a
relocated literal.  The case on record: without fw.NOT_PTRS the image word 0x09567578 (two instructions reading as
0x89313420) made the literal pool of FUN_09312f76 an entry, and the code at 0x093134f8 was relocated as a literal."""
import collections, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inventory
from fw import FW

fm = FW('mk2')
n = collections.Counter()


def check(ok, what):
    n['pass' if ok else 'FAIL'] += 1
    print('  ok  ' if ok else 'FAIL  ', what)


def raises(fn, *a):
    try:
        fn(*a)
    except AssertionError as e:
        return str(e)
    return None


tr, words = inventory.build(fm)
check(True, 'build: %d literal words, guards pass' % len(words))

saved = dict(inventory.NOT_PTRS)
inventory.NOT_PTRS.clear()
try:
    mt = inventory.trace(fm)
    mw = inventory.literals(fm, mt)
    e = raises(inventory.pool_guard, mt, mw)
    check(e is not None and '0x93134f8' in e, 'pool_guard catches the false entry: %s' % e)
    e = raises(inventory.code_guard, fm, mt, mw)
    check(e is not None and '0x93134f8' in e, 'code_guard catches the false entry: %s' % e)
finally:
    inventory.NOT_PTRS.update(saved)

print('%d/%d inventory guard checks passed' % (n['pass'], n['pass'] + n['FAIL']))
raise SystemExit(1 if n['FAIL'] else 0)
