"""xdjtools: the one copy of the XDJ-700 mods' shared tools. See lib/README.md.

The projects import these through small shims that keep their old file names (src/sh4asm.py, src/sh4emu.py, ...); a
shim puts this lib folder on sys.path (appended) and re-exports the module, so no build or verify script changed."""
import os

LIB_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
