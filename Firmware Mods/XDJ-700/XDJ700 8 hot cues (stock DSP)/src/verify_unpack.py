#!/usr/bin/env python3
"""The 8 hot cues' compressed images, in the SH-4 emulator through the firmware's own image lookup (FUN_08b29708).

usage: verify_unpack.py <app> <its .syms.json> <xdj1000mk2 app> [--hc4-overview=0]

--hc4-overview=0 (Combined passes it): the stage was built with HC4_OVERVIEW=0 (no overview
marker layer): the syms must say so, and in place of the marker image check exactly NZ new images and no MKTAB key.
Told, not detected: without it the 24 marker images are required and syms saying HC4_OVERVIEW 0 fail.

* every compressed id (pads, BANK, DELETE-CALL, the connector) unpacks into SLOT as the image build_hc4 composed;
* the pads are the XDJ-1000MK2's, on this verifier's own terms (MK2_ART / MK2_FILL below, from the MK2's group kids and its emulator captures): per state
  the MK2 art through the 120 -> 80 crop, with the MK2's colour bar (its 112x6 fill, pad cols 3..114 = crop cols 3..74,
  rows 3..8) navy on an empty pad (0 / 2), the default green on a hot cue (3 / 4), orange on a hot loop (1 / 5 held);
* with a COLTAB colour, a hot cue / hot loop pad (states 1, 3, 4, 5) gets its whole bar in it and no default-colour pixel
  is left; an empty pad (0, 2) keeps its navy bar; every other pixel as built;
* the same id again unpacks nothing, another id does; the lookup writes only SLOT, LAST and the records' runtime fields;
* every unpack purges the lines it wrote (ocbp after their last write, then synco) before LAST names the image: the 2D
  engine reads SLOT from RAM and the operand cache is copy-back;
* the 24 overview marker images stay raw (ov_recolour paints them in place), at the addresses MKTAB holds (with
  --hc4-overview=0: there are none);
* CALL mode's off phase (the MK2's blink): a VAR_BLKMASK letter's hot cue / hot loop pads get a black bar
  (art and loop arrow kept), whatever COLTAB says; every unpack, bar painted or not, is written back before LAST;
* paint_bars keeps the colours in COLTAB and empties the buffer (LAST = -1) only when a colour changed."""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import build_hc4 as h

B = h.BASE
args = [a for a in sys.argv[1:] if not a.startswith('--')]
opts = [a for a in sys.argv[1:] if a.startswith('--')]
assert len(args) == 3 and opts in ([], ['--hc4-overview=0']), __doc__
OV_OFF = bool(opts)                             # told by the caller, the syms must agree
app = open(args[0], 'rb').read()
SY = json.load(open(args[1]))
mk2 = open(args[2], 'rb').read()
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


def cpu():
    c = CPU(bytearray(app)); c.r[15] = 0x0fff0000
    c.ram.update({h.DATA_RAM + i: v for i, v in enumerate(app[h.DATA_ROM - B:h.DATA_ROM_END - B])})
    return c


# the images as build_hc4 composes them (same order): 8 letters x 6 states, BANK x3, DELETE-CALL x9, the connector
want = []
for L in range(8):
    want += [px for w, hh, px in h.pad_states(mk2, L)]
want += [h.image(mk2, h.IMGDIR_MK2, a)[2] for a in h.BANK_ART + h.DC_ART]
NZ, SLOT, SLOT_SZ, LAST, COLTAB = SY['NZ'], SY['SLOT'], SY['SLOT_SZ'], SY['LAST'], SY['COLTAB']
EXTDIR, FIRST = SY['EXTDIR'], 1019
check(len(want) == NZ - 1, f"{NZ} compressed images (the connector last)")


def look(c, i):
    c.writes.clear(); c.cacheops.clear(); c.steps = 0
    r = c.call(h.LOOKUP_FN, [i], max_steps=600000)
    return r


def cache_ok(c):
    last_wr, purged = {}, {}
    for k, (a, n, v) in enumerate(c.writes):
        if SLOT <= a < SLOT + SLOT_SZ:
            last_wr[a & ~31] = k
    for kind, a, k in c.cacheops:
        if kind == 'ocbp':
            purged[a & ~31] = k
    syn = [k for kind, a, k in c.cacheops if kind == 'synco']
    k_last = max(k for k, (a, n, v) in enumerate(c.writes) if a == LAST)
    return last_wr and not any(purged.get(l, -1) <= k for l, k in last_wr.items()) and syn and \
        max(purged.values()) <= syn[-1] <= k_last


# the XDJ-1000MK2's pads, on this verifier's own terms: per state its art (the MK2 group's kids for A..D +
# 23k / E..H + 9k: plain dark / light, loop dark / light; t23/pads/mk2_pad_states.json) and its bar's colour
MK2_ART = {0: (616, 711), 1: (628, 708), 2: (622, 712), 3: (616, 711), 4: (622, 712), 5: (629, 709)}
NAVY, CUE, LOOP = 0x10e6, 0x07e0, 0xfc60          # the MK2's (17,30,48) / (0,255,0) / (255,140,0)
MK2_FILL = {0: NAVY, 1: LOOP, 2: NAVY, 3: CUE, 4: CUE, 5: LOOP}
FROWS = range(3, 9)                               # the MK2 fill node: rows 3..8, pad cols 3..114 (through the crop)
FCOLS = [ox for ox, x in enumerate(h.KEEP) if 3 <= x <= 114]
assert len(h.KEEP) == 80 and len(FCOLS) == 72


def mk2_pad(L, s, colour):
    """the MK2 pad of letter L in state s through the 120 -> 80 crop, its bar (FROWS x FCOLS) in colour"""
    a = MK2_ART[s][0] + 23 * L if L < 4 else MK2_ART[s][1] + 9 * (L - 4)
    w, hh, px = h.image(mk2, h.IMGDIR_MK2, a)
    assert (w, hh) == (120, 63)
    out = bytearray(b''.join(px[(y * w + x) * 2:(y * w + x) * 2 + 2] for y in range(hh) for x in h.KEEP))
    for y in FROWS:
        for x in FCOLS:
            struct.pack_into('<H', out, (y * 80 + x) * 2, colour)
    return bytes(out)


# ---- every compressed image, no stored colours (COLTAB 0), then each letter in a colour of its own
c = cpu()
for k in range(16):
    c.wb(COLTAB + k, 0)
bad, cache_bad, stray, nslot, notmk2 = [], [], [], [], []
conn_px = None
for i in range(NZ):
    r = look(c, FIRST + i)
    w, hh = c.read(r + 4, 2), c.read(r + 6, 2)
    got = bytes(c.img[SLOT - B:SLOT - B + w * hh * 2])
    if i < NZ - 1:
        if got != want[i] or c.peek32(r + 12) != SLOT:
            bad.append(i)
        if i < 48 and ((w, hh) != (80, 63) or got != mk2_pad(i // 6, i % 6, MK2_FILL[i % 6])):
            notmk2.append((i // 6, i % 6))
    else:
        conn_px = got
    if not cache_ok(c):
        cache_bad.append(i)
    stray += [hex(a) for a, n, v in c.writes if a < 0x0f000000 and not (SLOT <= a <= SLOT + SLOT_SZ - n or a == LAST or
                                                                           EXTDIR <= a < EXTDIR + 44 * SY['CMAX'])]
check(not bad, f"all {NZ - 1} pads / BANK / DELETE-CALL images unpack exactly{'' if not bad else ' bad ' + str(bad[:6])}")
check(not notmk2, f"the 48 pads are the MK2's: art per state (0 / 3 dark, 2 / 4 light, 1 loop dark, 5 loop light), bar rows "
                  f"3..8 x cols 3..74 navy / orange / navy / green / green / orange{'' if not notmk2 else ' bad ' + str(notmk2[:6])}")
cw, ch, cpx = h.image(app, h.IMGDIR_700, h.CONN_IMG)
rows = [cpx[y * cw * 2:(y + 1) * cw * 2] for y in range(ch)]
check(conn_px == b''.join(rows[:21] + [rows[20]] * 5 + rows[21:]), "the connector (72x30) unpacks exactly")
check(not cache_bad, f"every unpack purges its lines after their last write, then synco, before LAST"
                     f"{'' if not cache_bad else ' bad ' + str(cache_bad[:4])}")
check(not stray, f"the lookup writes only SLOT {SLOT:#x}+{SLOT_SZ:#x}, LAST and the records' runtime fields"
                 f"{'' if not stray else ' ' + str(stray[:4])}")
look(c, FIRST + 7); n1 = sum(SLOT <= a < SLOT + SLOT_SZ for a, n, v in c.writes)
look(c, FIRST + 7); n2 = sum(SLOT <= a < SLOT + SLOT_SZ for a, n, v in c.writes)
check(n1 > 100 and n2 == 0, f"another id unpacks ({n1} pixel writes), the same id again nothing ({n2})")

COLS = [0xf800, 0x05e0, 0x001f, 0xffe0, 0xf81f + 0x20, 0x07ff, 0x8410, 0xfd20]   # none is a default (navy / green / orange)
assert not set(COLS) & {NAVY, CUE, LOOP}
for L in range(8):
    c.write(COLTAB + 2 * L, 2, COLS[L])
c.poke32(LAST, 0xffffffff)
bad, left, cbad = [], [], []
for L in range(8):
    for s in range(6):
        i = 6 * L + s
        look(c, FIRST + i)
        if not cache_ok(c):                       # the bar is painted before the write-back too
            cbad.append((L, s))
        got = bytes(c.img[SLOT - B:SLOT - B + 80 * 63 * 2])
        # a hot cue / hot loop (held or not) shows its stored colour on the whole bar, an empty pad its navy
        exp = mk2_pad(L, s, COLS[L] if s in (1, 3, 4, 5) else NAVY)
        if got != exp:
            bad.append((L, s))
        if s in (1, 3, 4, 5) and any(struct.unpack_from('<H', got, (y * 80 + x) * 2)[0] == MK2_FILL[s]
                                     for y in FROWS for x in range(80)):
            left.append((L, s))
check(not left, f"with a colour per letter: no pixel of the default green / orange left in a hot cue / loop pad's bar rows"
                f"{'' if not left else ' ' + str(left[:4])}")
check(not bad, f"with a colour per letter: the hot cue / hot loop pads (1, 3, 4, 5) get their whole bar in it, the empty "
               f"ones (0, 2) keep their navy, every other pixel as built{'' if not bad else ' bad ' + str(bad[:6])}")
check(not cbad, f"with a colour per letter: every unpack (bar painted) purges its lines after their last write, then synco"
                f"{'' if not cbad else ' bad ' + str(cbad[:4])}")

# ---- CALL mode's off phase (the XDJ-1000MK2's blink): a letter in VAR_BLKMASK keeps its art (a hot loop's
# arrow included) and gets a black (0,0,0) bar on its hot cue / hot loop pads, whatever COLTAB says; its empty pads keep
# their navy; the other letters as before (COLTAB colour, or the default with COLTAB 0)
BLK = SY['VAR_BLKMASK']
for tabname, tab in (('colours', COLS), ('none stored', [0] * 8)):
    for mask in (0x52, 0xad, 0xff):
        for L in range(8):
            c.write(COLTAB + 2 * L, 2, tab[L])
        c.poke32(BLK, mask); c.poke32(LAST, 0xffffffff)
        bad, cbad = [], []
        for L in range(8):
            for s in range(6):
                look(c, FIRST + 6 * L + s)
                got = bytes(c.img[SLOT - B:SLOT - B + 80 * 63 * 2])
                if s in (1, 3, 4, 5):
                    col = 0x0000 if (mask >> L) & 1 else (tab[L] or MK2_FILL[s])
                else:
                    col = NAVY
                if got != mk2_pad(L, s, col):
                    bad.append((L, s))
                if not cache_ok(c):
                    cbad.append((L, s))
        check(not bad and not cbad, f"CALL off phase, VAR_BLKMASK {mask:#04x}, COLTAB {tabname}: black bars on those letters' "
                                    f"lit pads (art kept), the rest as before, cache written back"
                                    f"{'' if not bad else ' bad ' + str(bad[:6])}{'' if not cbad else ' cache ' + str(cbad[:4])}")
c.poke32(BLK, 0)

# ---- the overview markers stay raw, where MKTAB says (or, with --hc4-overview=0, are not there at all)
check((SY.get('HC4_OVERVIEW', 1) == 0) == OV_OFF,
      f"overview layer mode: syms HC4_OVERVIEW {SY.get('HC4_OVERVIEW', 1)}, checked "
      f"{'with' if OV_OFF else 'without'} --hc4-overview=0")
mk = []
for L in (() if OV_OFF else range(8)):
    e = SY['MKTAB'] + 20 * L                    # {let pix, trib pix, trit pix, let id, trib id, trit id, pad}
    pl, pb, pt = (struct.unpack_from('<I', app, e + 4 * k - B)[0] for k in range(3))
    il, ib, it = (struct.unpack_from('<H', app, e + 12 + 2 * k - B)[0] for k in range(3))
    for pa, iid in ((pl, il), (pb, ib), (pt, it)):
        rec = EXTDIR + 44 * (iid - FIRST)
        if not (iid >= FIRST + NZ and h.IMGDIR_700 + struct.unpack_from('<I', app, rec + 32 - B)[0] == pa and
                not SLOT <= pa < SLOT + SLOT_SZ):
            mk.append((L, iid))
if OV_OFF:
    check(SY['CMAX'] - FIRST == NZ and 'MKTAB' not in SY and 'OVSCR' not in SY,
          f"no overview marker images (HC4_OVERVIEW=0): {SY['CMAX'] - FIRST} new images = NZ {NZ}, no MKTAB / OVSCR")
else:
    check(not mk and SY['CMAX'] - FIRST - NZ == 24, f"the 24 marker images raw, at the MKTAB addresses{'' if not mk else ' ' + str(mk[:4])}")

# ---- paint_bars: COLTAB from the colour stage's get_colours, LAST = -1 only on a change
if SY.get('COLOR_GET'):
    def run_pb(colours, last):
        c2 = cpu()
        for k in range(16):
            c2.wb(COLTAB + k, 0)
        for L, v in enumerate(prev_tab):
            c2.write(COLTAB + 2 * L, 2, v)
        c2.poke32(LAST, last)

        def get_colours(cc):
            for L, v in enumerate(colours):
                cc.poke32(cc.r[12] + 0x10 + 4 * L, v)
        c2.stubs[SY['COLOR_GET'] & 0x1fffffff] = get_colours
        c2.steps = 0
        c2.call(SY['paint_bars'], [], max_steps=20000)
        return [c2.read(COLTAB + 2 * L, 2) for L in range(8)], c2.peek32(LAST)
    rgb = [0x80000000 | (0xff << 16) | (0x10 << 8) | 0x20, 0, 0x80000000 | 0x00ff00] + [0] * 5
    to565 = lambda v: (((v >> 16) & 0xf8) << 8) | (((v >> 8) & 0xfc) << 3) | ((v & 0xf8) >> 3) if v else 0
    prev_tab = [0] * 8
    tab, last = run_pb(rgb, 5)
    check(tab == [to565(v) for v in rgb] and last == 0xffffffff, f"paint_bars: COLTAB {[hex(t) for t in tab[:3]]}, "
                                                                  f"a changed colour empties the buffer (LAST {last:#x})")
    prev_tab = tab
    tab2, last2 = run_pb(rgb, 5)
    check(tab2 == tab and last2 == 5, f"paint_bars with the same colours keeps the buffer (LAST {last2})")
else:
    check(True, "paint_bars: not chained behind the HOT CUE COLOR stage (no colours)")

print(f"RESULT: {'UNPACK OK' if not fails else str(fails) + ' FAILED'}  ({SY['RAW_BYTES']} B as {SY['LZ_BYTES']} B + a "
      f"{SLOT_SZ} B buffer)")
sys.exit(1 if fails else 0)
