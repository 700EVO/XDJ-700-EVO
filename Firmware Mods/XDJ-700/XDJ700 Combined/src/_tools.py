"""_tools.py: the one place the build-wide checks (check_owners.py, ram_map.py, hook_census.py, test_owners.py) find their
helpers: the shared library ../lib/xdjtools and the DSP-mod project's read-only
analysis modules (fw.py: the Ghidra call graphs, own8.py, sh4dis.py, inventory.py).  No new environment variable."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
XDJ = os.path.normpath(os.path.join(HERE, '..', '..'))                 # Firmware Mods/XDJ-700
ROOT = os.path.normpath(os.path.join(XDJ, '..', '..'))                 # the workspace root
LIB = os.path.join(XDJ, 'lib')
MK2CORE = os.path.join(XDJ, 'XDJ700 DSP mod - 8 hot cues + flac + key shift', 'src', 'mk2core')
COMBINED = os.path.normpath(os.path.join(HERE, '..'))
STOCK_APP = os.path.join(ROOT, 'firmware/extracted', 'XDJ700_fw_extracted', 'MAIN_app_0xA8000000.bin')
B = 0x08000000


def mk2core():
    """import path for fw / own8 / sh4dis / inventory (read-only use: none of them writes a file at import)"""
    if MK2CORE not in sys.path:
        sys.path.append(MK2CORE)


def sh4emu(profile='tweaks'):
    """the lib's SH-4 interpreter class in the given behaviour profile (check_combined's is 'tweaks')"""
    if LIB not in sys.path:
        sys.path.append(LIB)
    from xdjtools import sh4emu as e
    return e.profile(profile)
