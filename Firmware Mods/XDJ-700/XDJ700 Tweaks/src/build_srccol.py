"""XDJ-700 v1.15: the source buttons (rekordbox / LINK / USB) stretched up to the 30-row title bar (Combined stage 17b).

The MK2 SYSTEM FONT stage (stage 7, Combined 15) makes the title bars 30 rows high, grown 3 rows upward: their top is at
y 73, the stock bars' at 76. The source buttons in the left column stay at the stock bars' top, so the rekordbox button
starts 3 rows below the title bar. This stage moves the rekordbox button's top up to the bar's top and keeps the USB
button's bottom where it is: each of the three buttons gets one row more, the two 2-row gaps between them stay.

The stock column
----------------
* The nav panel (root record 7 at 0x08e7a994, origin (4,4), descriptor 0x08e37b64) holds the three buttons as its image
  nodes 0..2 ({1, 1, x, y, id}, panel-relative), each 72 x 81 (art columns 0..67, columns 68..71 the key colour):
      node 0 0x08e37b08  rekordbox  y 72  (screen 76)   0x35c..0x35f  art rows 0..79, row 80 black
      node 1 0x08e37af0  LINK       y 153 (screen 157)  0x358..0x35b  row 0 black, art rows 1..79, row 80 black
      node 2 0x08e37ad8  USB        y 234 (screen 238)  0x360..0x363  row 0 black, art rows 1..80
  i.e. rekordbox 76..155, LINK 158..236, USB 239..318 on the screen, gaps 156..157 and 237..238. Each button has four
  images (lit / unlit source bar x normal / pressed) that the nav refresh swaps; the rekordbox ones carry the Shortcut
  Screen stage's "- SHORTCUT" label (Combined stage 17, before this one).
* Touch regions 5 / 6 / 7 of the region table 0x080d5d38 ({x, y, w, h, handler}) are the buttons' image rectangles:
  (18,76 68x81), (18,157 68x81), (18,238 68x81), together the whole column 76..318.
* The panel ends in a panel-sized black fill: rows no image rectangle covers are black.

What this stage does
--------------------
* Every one of the 12 images keeps its size, its directory record and its pixel memory; its rows are re-laid in place:
  one black row is dropped (rekordbox: the bottom one, LINK: the bottom one, USB: the top one) and one art row is drawn
  twice (DUP: a row whose pixels match the rows two above and two below in all four states, i.e. only the dithered
  background, the borders and the straight part of the source bar). The extra row goes on the side of the label that
  keeps the label closest to the button's centre: above it for LINK (centred to 0 px) and USB (0.5 px above centre, stock
  1 px), below the logo / "- SHORTCUT" for rekordbox (2.5 px below centre, stock 3 px).
* Node 0 y 72 -> 69 (screen 73 = the title bar's top), node 1 y 153 -> 151 (screen 155: black row, art 156..235), node 2
  stays (screen 238: art 238..318). On the screen: rekordbox 73..153 (81 rows), LINK 156..235 (80), USB 238..318 (81),
  gaps 154..155 and 236..237 (the panel's fill), the USB bottom 318 unchanged.
* Touch regions 5 / 6 / 7 -> (18,73 68x82), (18,155 68x82), (18,237 68x82): the whole column 73..318 again, each gap
  shared between its two buttons.
* Only data: no code, no hook. The images are raw RGB565 in the image area (type 2, no compressed stream), data no code
  writes at run time, so the copy-back cache rule does not apply.

usage: build_srccol.py <in app (previous stage)> <out app>
"""
import sys, struct, json, hashlib

B = 0x08000000
IMGDIR = 0x08100000
KEY = 0xf81f
W, H, ART_W = 72, 81, 68
NAV_REC, NAV_DESC, NAV_ORG = 0x08e7a994, 0x08e37b64, (4, 4)
MAIN_REC = 0x08e7a958                           # the main panel (root record 4): its node 5, the title bar, at the panel's y 0
MAIN_BAR_NODE = 0x08e3bb94
REGIONS = 0x080d5d38                            # {x, y, w, h, handler} x 0x1d
STOCK_BAR_TOP = 76
# button -> (node, its image ids, stock node y, new node y, touch region, black rows dropped, DUP row (input numbering))
BUTTONS = {
    'rekordbox': (0x08e37b08, (0x35c, 0x35d, 0x35e, 0x35f), 72, 69, 5, 80, 75),
    'LINK':      (0x08e37af0, (0x358, 0x359, 0x35a, 0x35b), 153, 151, 6, 80, 17),
    'USB':       (0x08e37ad8, (0x360, 0x361, 0x362, 0x363), 234, 234, 7, 0, 17),
}
ORDER = ('rekordbox', 'LINK', 'USB')
STOCK_IMG_ID = {'rekordbox': 0x35e, 'LINK': 0x35a, 'USB': 0x362}   # the node data's initial images
STOCK_BLACK = {'rekordbox': (80,), 'LINK': (0, 80), 'USB': (0,)}
STOCK_REGIONS = {5: (18, 76, 68, 81, 0x08dd075c), 6: (18, 157, 68, 81, 0x08dd078e), 7: (18, 238, 68, 81, 0x08dd07c0)}
NEW_REGIONS = {5: (18, 73, 68, 82), 6: (18, 155, 68, 82), 7: (18, 237, 68, 82)}
# the screen rows each button's art covers after the stage (first, last), and the gaps
NEW_ART = {'rekordbox': (73, 153), 'LINK': (156, 235), 'USB': (238, 318)}
STOCK_ART = {'rekordbox': (76, 155), 'LINK': (158, 236), 'USB': (239, 318)}


def u16(a, d): return struct.unpack_from('<H', d, a - B)[0]
def u32(a, d): return struct.unpack_from('<I', d, a - B)[0]
def s16(a, d): return struct.unpack_from('<h', d, a - B)[0]


def image_at(app, i):
    """(pixel address, w, h) of stock image i (its directory record)"""
    r = IMGDIR + 44 * i - B
    w, h = struct.unpack_from('<HH', app, r + 4)
    assert app[r + 24] == 2, f"image {i:#x}: RGB565"
    return IMGDIR + struct.unpack_from('<I', app, r + 32)[0], w, h


def rows_of(app, i):
    pa, w, h = image_at(app, i)
    assert (w, h) == (W, H), f"image {i:#x}: {w} x {h}"
    px = struct.unpack_from(f'<{W * H}H', app, pa - B)
    return pa, [list(px[y * W:(y + 1) * W]) for y in range(H)]


def close(a, b):
    """two background pixels of the dithered gradient: within one 565 step (green two)"""
    if a == b:
        return True
    if KEY in (a, b):
        return False
    return abs((a >> 11) - (b >> 11)) <= 1 and abs((a >> 5 & 63) - (b >> 5 & 63)) <= 2 and abs((a & 31) - (b & 31)) <= 1


def plain(rows, y):
    """row y holds no label / logo / bar end: every art pixel matches the rows two above and two below"""
    return 2 <= y <= H - 3 and all(close(rows[y][x], rows[y - 2][x]) and close(rows[y][x], rows[y + 2][x])
                                   for x in range(ART_W))


def relay(name, rows):
    """the new rows of one image: the black row(s) dropped, DUP drawn twice"""
    _, _, _, _, _, drop, dup = BUTTONS[name]
    out = []
    for y in range(H):
        if y == drop:
            continue
        out.append(rows[y])
        if y == dup:
            out.append(rows[y])
    if name == 'LINK':                          # (its top black row stays: the image starts one row above the art)
        assert out[0] == [0] * ART_W + [KEY] * (W - ART_W)
    assert len(out) == H
    return out


def bar_top(app):
    """the main title bar's screen top: main panel (record 4) origin + its bar node 5's y"""
    assert u32(MAIN_REC, app) == 0x0d and u32(MAIN_BAR_NODE, app) == 1 and u16(MAIN_BAR_NODE + 12, app) == 0x3eb
    return s16(MAIN_REC + 10, app) + s16(MAIN_BAR_NODE + 10, app)


def apply(app):
    """patch app (bytearray) in place; returns the syms"""
    top = bar_top(app)
    assert top == STOCK_BAR_TOP - 3, f"the title bar's top is y {top}: this stage needs the font stage's 30-row bar (y 73)"
    assert u32(NAV_REC, app) == 0x0d and struct.unpack_from('<4h', app, NAV_REC + 8 - B) == (4, 4, 796, 476)
    syms = {'IDS': [], 'PIX': [], 'PIX_END': [], 'NODES': [], 'REGIONS': [], 'DUP': {}, 'DROP': {}, 'BAR_TOP': top,
            'ART': NEW_ART, 'NEW_SHA': {}}
    for name in ORDER:
        nd, ids, y0, y1, reg, drop, dup = BUTTONS[name]
        assert u32(nd, app) == 1 and u32(nd + 4, app) == 1 and (s16(nd + 8, app), s16(nd + 10, app)) == (14, y0) and \
            u16(nd + 12, app) == STOCK_IMG_ID[name], f"{name}: nav panel node {nd:#x} as stock"
        assert STOCK_ART[name] == (NAV_ORG[1] + y0 + (0 if name == 'rekordbox' else 1),
                                   NAV_ORG[1] + y0 + (79 if name == 'rekordbox' else 79 if name == 'LINK' else 80))
        imgs = {i: rows_of(app, i) for i in ids}
        for i, (pa, rows) in imgs.items():
            assert all(r[ART_W:] == [KEY] * (W - ART_W) for r in rows), f"{i:#x}: key columns"
            for y in range(H):
                black = rows[y][:ART_W] == [0] * ART_W
                assert black == (y in STOCK_BLACK[name]), f"{i:#x}: row {y} {'black' if black else 'art'}"
            assert plain(rows, dup), f"{i:#x}: row {dup} is not a plain row"
        for i, (pa, rows) in imgs.items():
            new = relay(name, rows)
            blob = struct.pack(f'<{W * H}H', *[v for r in new for v in r])
            app[pa - B:pa - B + W * H * 2] = blob
            syms['IDS'].append(i); syms['PIX'].append(pa); syms['PIX_END'].append(pa + W * H * 2)
            syms['NEW_SHA'][hex(i)] = hashlib.sha256(blob).hexdigest()
        struct.pack_into('<h', app, nd + 10 - B, y1)
        syms['NODES'].append([nd, y0, y1])
        r = REGIONS + 20 * reg
        assert struct.unpack_from('<4iI', app, r - B) == STOCK_REGIONS[reg], f"touch region {reg} ({name}) as stock"
        struct.pack_into('<4i', app, r - B, *NEW_REGIONS[reg])
        syms['REGIONS'].append([reg, r, *NEW_REGIONS[reg]])
        syms['DUP'][name], syms['DROP'][name] = dup, drop
        # the screen rows: the art where the stage says, the regions the art rectangles + the shared gaps
        first = NAV_ORG[1] + y1 + (1 if name == 'LINK' else 0)
        assert (first, first + (79 if name == 'LINK' else 80)) == NEW_ART[name], name
    assert NEW_ART['rekordbox'][0] == top and NEW_ART['USB'][1] == STOCK_ART['USB'][1]
    hs = [NEW_ART[n][1] - NEW_ART[n][0] + 1 for n in ORDER]
    assert hs == [STOCK_ART[n][1] - STOCK_ART[n][0] + 2 for n in ORDER] and max(hs) - min(hs) <= 1, "one row more each"
    assert [NEW_ART[ORDER[k + 1]][0] - NEW_ART[ORDER[k]][1] - 1 for k in range(2)] == \
        [STOCK_ART[ORDER[k + 1]][0] - STOCK_ART[ORDER[k]][1] - 1 for k in range(2)] == [2, 2], "the gaps"
    rs = [NEW_REGIONS[k] for k in (5, 6, 7)]
    assert rs[0][1] == top and all(rs[k][1] + rs[k][3] == rs[k + 1][1] for k in range(2)) and rs[2][1] + rs[2][3] == 319
    return syms


if __name__ == '__main__':
    src = open(sys.argv[1], 'rb').read()
    img = bytearray(src)
    syms = apply(img)
    assert len(img) == len(src)
    open(sys.argv[2], 'wb').write(img)
    json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=0)
    for name in ORDER:
        a, b = NEW_ART[name]
        print(f"srccol: {name:9s} art y {a}..{b} ({b - a + 1} rows; stock {STOCK_ART[name][0]}..{STOCK_ART[name][1]}), "
              f"row {syms['DUP'][name]} twice, black row {syms['DROP'][name]} dropped")
    print(f"srccol: the source buttons from the title bar's top y {syms['BAR_TOP']} to y 318 (12 images in place, nodes, "
          f"touch regions 5..7)")
    print("sha256", hashlib.sha256(img).hexdigest())
