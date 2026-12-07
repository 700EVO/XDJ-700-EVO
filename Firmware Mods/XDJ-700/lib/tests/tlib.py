"""Helpers for the xdjtools tests (lib/tests): load a module from a file under its own name, a mutated copy of one, the
check / RESULT printing all the tests share."""
import importlib.util, os, sys

TESTS = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(TESTS)
ORACLE = os.path.join(TESTS, 'oracle')
XT = os.path.join(LIB, 'xdjtools')
XDJ = os.path.dirname(LIB)                      # the XDJ-700 folder
if LIB not in sys.path:
    sys.path.append(LIB)

_n = [0]


def load(path, name=None):
    """the module in `path`, loaded under its own (unique) name: never the one a shim or another test loaded"""
    _n[0] += 1
    name = name or 't4_%d_%s' % (_n[0], os.path.splitext(os.path.basename(path))[0])
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def load_text(text, name):
    """a module from source text (the mutation tests: a lib file with one change)"""
    m = type(sys)(name)
    exec(compile(text, '<%s>' % name, 'exec'), m.__dict__)
    return m


def mutate(path, old, new, name):
    s = open(path).read()
    assert s.count(old) >= 1, 'mutation anchor not found: %r' % old
    return load_text(s.replace(old, new, 1), name)


class Report:
    def __init__(self, title):
        self.title, self.ok, self.n = title, 0, 0

    def check(self, cond, msg):
        self.n += 1
        self.ok += bool(cond)
        print(('  ok   ' if cond else '  FAIL ') + msg)
        return bool(cond)

    def done(self):
        print('RESULT %s: %d/%d' % (self.title, self.ok, self.n))
        sys.exit(0 if self.ok == self.n else 1)
