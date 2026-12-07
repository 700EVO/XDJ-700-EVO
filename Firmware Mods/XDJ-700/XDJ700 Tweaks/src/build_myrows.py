"""Tweaks stage 13: BROWSE > MENU > MY SETTINGS rows of this project, PLAYHEAD POSITION (stage 4)
and PHASE METER TYPE (stage 2), through the one MY SETTINGS engine (lib/xdjtools/ms_engine.py, modelled on the
XDJ-1000MK2's).  The engine is the only writer of the popup's three pool words (asserted: stages 2 / 4 leave them stock);
it gets its own 4 KB page right after the input image.  No row is greyed; a LINK peer's stick is
written through ds_write (PLAYHEAD POSITION, DEVSETTING byte 13) when the peer is usable, else the pick is a silent no-op.
The Combined build does not run this stage: there the Colored Waveforms build_mysettings.py installs the same engine with
all three rows (s16).

usage: build_myrows.py <in app> <out app> <stage2 syms.json> <stage4 syms.json>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
from xdjtools import ms_engine as ME, devsetting   # (lib/ is on sys.path once the sh4asm shim is imported)

B = 0x08000000
src = open(sys.argv[1], 'rb').read()
s2, s4 = (json.load(open(p)) for p in sys.argv[3:5])
PAGE = (B + len(src) + 0xfff) & ~0xfff
img = bytearray(src) + b'\xff' * (PAGE + 0x1000 - B - len(src))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)


ME.check_stock(u16, u32)
devsetting.check_stock(u16, u32)
pm_get, pm_set = s2['pm_get'], s2['pm_set']
wp_get, wp_set, dsw = s4['labels']['wp_get'], s4['labels']['wp_set'], s4['labels']['ds_write']
assert u16(pm_set) == 0x4f22 and [u16(dsw + 2 * i) for i in range(2)] == [0x4f22, 0x2f86] and u16(wp_get) >> 8 == 0xd1, \
    "stage 2 pm_set / stage 4 ds_write / wp_get not in the input"
rows = [ME.ph_row(wp_get, wp_set), ME.pm_row(pm_get, pm_set, stacked=s2.get('PM_STACKED', 1) != 0)]   # (TW_PM_STACKED)
page, L = ME.assemble(Asm, rows, PAGE, ds_write=dsw)
img[PAGE - B:PAGE - B + len(page)] = page
ME.install(img, L, put32, u32)
open(sys.argv[2], 'wb').write(img)
json.dump(dict(ME.syms(rows, L, PAGE), stage='build_myrows.py', PAGE=PAGE, CODE_END=PAGE + len(page), ds_write=dsw),
          open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"myrows: engine {PAGE:#x}..{PAGE + len(page):#x} ({len(page)} B), rows {', '.join(r.label for r in rows)}; "
      f"ms_show {L['ms_show']:#x}, ms_push {L['ms_push']:#x}, ms_build {L['ms_build']:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
