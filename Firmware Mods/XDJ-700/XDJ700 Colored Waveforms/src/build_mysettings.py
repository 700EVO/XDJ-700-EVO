"""BROWSE > MENU > MY SETTINGS: our rows, through the one MY SETTINGS engine (lib/xdjtools/ms_engine.py;
modelled on the XDJ-1000MK2's, which has BACKGROUND COLOR and WAVEFORM COLOR in the same menu):

    MY SETTINGS                     WAVEFORM COLOR
    [LOAD]                          ✓ MONO      (the stick code of MONO is 1 = BLUE; the base colour is
    [SAVE]                 push ->    RGB        the UTILITY row MONO WAVEFORM COLOR of the Combined s15h)
    [BACKGROUND COLOR]                3BAND
    [WAVEFORM COLOR]  >
    ([PLAYHEAD POSITION] >, [PHASE METER TYPE] > in Combined)

This stage installs the engine, the only writer of the popup's three pool words (0x08b8afe8 show, 0x08b91828 push,
0x08b998d0 build): the earlier stages export only their getters / setters.  How the stock popup works and what each hook
does: ms_engine.py's docstring and XDJ700 Tweaks/docs/MYSETTINGS_ENGINE.md.  In this engine:
  * the rows follow the BROWSED device (MK2 getSelPlayerAndDevice): browsing a LINK player's stick, WAVEFORM COLOR and
    PLAYHEAD POSITION read and write that stick's DEVSETTING (the stock setter / ds_write -> packet 0x48 -> the peer's own
    settings task writes it); own USB / no browse item / rekordbox on a computer = this player
  * no row is greyed: an OWN
    target works without a stick; a LINK peer that is not usable (not ready, no block broadcast, no address)
    makes the pick a silent no-op (no write, no 15 s wait, no message)

usage: build_mysettings.py <in app> <out app>                          (stage 7: WAVEFORM COLOR alone)
       build_mysettings.py <in app> <out app> <s05.syms> <s12.syms> <s10.syms>   (Combined s16: all three rows)
env:   RGB_MSCAVE=<addr>  the engine's 4 KB page elsewhere (Combined: the page after the input image; extended)
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
from xdjtools import ms_engine as ME, devsetting   # (lib/ is on sys.path once the sh4asm shim is imported)

B = 0x08000000
WC_GET, WC_SET = 0x080fc300, 0x080fc314        # build_toggle.py (stage 2): index 0/1/2 <-> BLUE/RGB/3Band
CAVE, CAVE_END = 0x080fb000, 0x080fc000        # free 0xff flash (between the 2ex cave and the band3/toggle caves)
if os.environ.get('RGB_MSCAVE'):
    CAVE = int(os.environ['RGB_MSCAVE'], 0)
    CAVE_END = CAVE + 0x1000
src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
if len(img) < CAVE_END - B:
    img += b'\xff' * (CAVE_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)


assert set(img[CAVE - B:CAVE_END - B]) == {0xff}, "MY SETTINGS engine page not free"
ME.check_stock(u16, u32)                       # incl. the three pool words still stock: no other stage hooks them
devsetting.check_stock(u16, u32)
# the WAVEFORM COLOR options are MONO / RGB / 3BAND (the stock "BLUE" string is no option any more;
# the stick codes stay 1 / 3 / 4: MONO is the stick's BLUE)
assert ME.WC_OPTS == ['MONO', 'RGB', '3BAND'] and ME.wc_row(0, 0).opts == ['MONO', 'RGB', '3BAND'] \
    and ME.wc_row(0, 0).pcodes == [1, 3, 4], "WAVEFORM COLOR options"
if len(sys.argv) == 6:
    s05, s12, s10 = (json.load(open(p)) for p in sys.argv[3:6])
    wc_get, wc_set = s05['wc_get'], s05['wc_set']
    rows = [ME.wc_row(wc_get, wc_set), ME.ph_row(s12['labels']['wp_get'], s12['labels']['wp_set']),
            ME.pm_row(s10['pm_get'], s10['pm_set'], stacked=s10.get('PM_STACKED', 1) != 0)]   # (TW_PM_STACKED)
    dsw = s12['labels']['ds_write']
    assert [u16(dsw + 2 * i) for i in range(2)] == [0x4f22, 0x2f86], "s12 ds_write not in the input"
    assert u16(s10['pm_set']) == 0x4f22 and u16(s12['labels']['wp_get']) >> 8 == 0xd1, "s10 pm_set / s12 wp_get not in the input"
else:
    assert len(sys.argv) == 3, __doc__
    wc_get, wc_set, dsw = WC_GET, WC_SET, None
    rows = [ME.wc_row(wc_get, wc_set)]
# build_toggle.py's getter / setter (wc_get: mov.l L_tab,r1 / mov.b @r1,r0 / cmp/eq #4,r0; wc_set: push pr, r8, r9)
assert (u16(wc_get) & 0xff00) == 0xd100 and u16(wc_get + 2) == 0x6010 and u16(wc_get + 4) == 0x8804, "wc_get not found"
assert [u16(wc_set + 2 * i) for i in range(4)] == [0x4f22, 0x2f86, 0x2f96, 0x6043], "wc_set not found"

page, L = ME.assemble(Asm, rows, CAVE, ds_write=dsw)
assert struct.pack('<I', 0x0a8be93a) not in page, "the engine must not read DEVSET_COLOR (verify_linkset's census)"
img[CAVE - B:CAVE - B + len(page)] = page
ME.install(img, L, put32, u32)
sy = dict(ME.syms(rows, L, CAVE), stage='build_mysettings.py', MSCAVE=CAVE, CAVE_END=CAVE_END, CODE_END=CAVE + len(page),
          ds_write=dsw)
json.dump(sy, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
open(sys.argv[2], 'wb').write(img)
print(f"mysettings: engine {CAVE:#x}..{CAVE + len(page):#x} ({len(page)} B), rows "
      f"{', '.join(r.label for r in rows)}; ms_show {L['ms_show']:#x}, ms_push {L['ms_push']:#x}, ms_build {L['ms_build']:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
