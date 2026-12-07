"""xdjtools shim: this project's sh4emu.py is the shared lib/xdjtools/sh4emu.py, profile 'colour' (this project's interpreter behaviour: call() keeps steps / trace, no cache ops, stc / ldc
sr kept in self.srx + self.imask, stc's default 0x40000000, ldc sr in a delay slot an EmuError).
Scripts run with python -I (their folder is not on sys.path): the lib
folder is appended to sys.path here, found upward from this file. A change goes into lib/xdjtools, never here."""
import os as _os, sys as _sys
_d = _os.path.dirname(_os.path.abspath(__file__))
while not _os.path.isdir(_os.path.join(_d, 'lib', 'xdjtools')):      # the XDJ-700 folder (2 levels up, 3 from mk2core)
    _p = _os.path.dirname(_d)
    if _p == _d:
        raise ImportError('xdjtools shim %s: no lib/xdjtools in any parent folder (a copied src folder needs the '
                          'XDJ-700 lib/ next to it)' % __file__)
    _d = _p
_LIB = _os.path.join(_d, 'lib')
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
from xdjtools import sh4emu as _m
globals().update({k: v for k, v in vars(_m).items() if not k.startswith('__')})
CPU = _m.profile('colour')
