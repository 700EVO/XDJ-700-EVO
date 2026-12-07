"""xdjtools shim (forwarder): runs the shared lib/xdjtools/verify_upd.py with this command line - the
same arguments, output and exit code."""
import os as _os, runpy as _runpy
_d = _os.path.dirname(_os.path.abspath(__file__))
while not _os.path.isdir(_os.path.join(_d, 'lib', 'xdjtools')):      # the XDJ-700 folder (2 levels up, 3 from mk2core)
    _p = _os.path.dirname(_d)
    if _p == _d:
        raise ImportError('xdjtools shim %s: no lib/xdjtools in any parent folder (a copied src folder needs the '
                          'XDJ-700 lib/ next to it)' % __file__)
    _d = _p
_runpy.run_path(_os.path.join(_d, 'lib', 'xdjtools', 'verify_upd.py'), run_name='__main__')
