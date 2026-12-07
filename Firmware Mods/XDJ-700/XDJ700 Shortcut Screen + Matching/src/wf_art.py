"""The WAVEFORM COLOR buttons MONO | RGB | 3BAND, composed from
the MK2's and the "Ruby" MK2's art.
All are 72 x 53 RGB565 images, six states each (ids 0x585..0x58a BLUE / Ruby 3BAND, 0x58b..0x590 RGB). In their frames:
* BLUE (left): rounded left corners, a straight 1-px right border at x69 (the line between two buttons), x70..71
  transparent;
* RGB (right on the MK2): no left border (x0 is interior: BLUE's border is the line), a right border at x68 rounded at
  rows 0, 1, 51, 52 (x67 / x68), x69..71 transparent.
Unselected states draw a light border round a dark interior; selected states a border in the interior's colour. Every
interior is a vertical gradient with a 4-px periodic texture in x.

Composed here (all three captions in the MK2's own caption font):
* MONO  = the MK2's BLUE frame and blue swatch bar unchanged, its caption erased (ERASE, as for 3BAND) and "MONO" drawn
  in the MK2's caption font (M / O from MEMORY, N from BANK; cap top row 31, centred on column 34, the state's text colour
  from BLUE's own caption); the caption is MONO and the blue swatch is kept;
* RGB   = the MK2's RGB with a straight right border, as BLUE's (it is the middle button now): its corner pixels x67 /
  x68 at rows 0, 1, 51, 52 become the interior (x63, the same texture phase) and BLUE's x69 border;
* 3BAND = the MK2's RGB frame (right button: rounded right corners) with the Ruby app's 3BAND bar (BAR: the only pixels
  above the caption where Ruby's 3BAND and the MK2's RGB images differ), and "3BAND" in the MK2's caption font
  (mk2_font.py; Ruby's own 3BAND caption is another, rounder font): RGB's caption erased with the row's own texture
  (ERASE; texture from the clean columns TEX_X..TEX_X+3), the word blended from that background to the state's text
  colour (the mean of RGB's caption's fully inked pixels), cap top on row 31 and centred on column 34, as BLUE's and
  RGB's captions.
The transparent columns (0xf81f) stay; the build decides where they may stay transparent."""
import struct
import mk2_font

B, IMGDIR = 0x08000000, 0x08120000
W, H, KEY = 72, 53, 0xf81f
BLUE_IDS, RGB_IDS = list(range(0x585, 0x58b)), list(range(0x58b, 0x591))   # Ruby's 3BAND = its BLUE ids
ERASE = (9, 29, 62, 44)                         # x0, y0, x1, y1 (exclusive): RGB's caption and 3BAND's
TEX_X = 2
BAR = (10, 13, 59, 22)
CAP_TOP, CX = 31, 34
CORNER_ROWS = (0, 1, 51, 52)


def image(app, i):
    r = IMGDIR + 44 * i - B
    w, h = struct.unpack_from('<HH', app, r + 4)
    assert (w, h) == (W, H) and app[r + 24] == 2, f"image {i:#x}"
    return list(struct.unpack_from(f'<{w * h}H', app, IMGDIR + struct.unpack_from('<I', app, r + 32)[0] - B))


to888, to565 = mk2_font.to888, mk2_font.to565


def opaque_cols(px):
    return [x for x in range(W) if any(px[y * W + x] != KEY for y in range(H))]


def erase(px):
    """The caption box filled with each row's texture (period 4 in x)."""
    out = list(px)
    x0, y0, x1, y1 = ERASE
    for y in range(y0, y1):
        for x in range(x0, x1):
            out[y * W + x] = px[y * W + TEX_X + (x - TEX_X) % 4]
    return out


def text_colour(origs, bgs):
    """The text colour of a state: the mean of its old captions' pixels inked >= 90 % (the farthest from the background)."""
    x0, y0, x1, y1 = ERASE
    pts = []
    for px, bg in zip(origs, bgs):
        for y in range(y0, y1):
            for x in range(x0, x1):
                a, b = to888(px[y * W + x]), to888(bg[y * W + x])
                pts.append((sum((p - q) ** 2 for p, q in zip(a, b)), a))
    dmax = max(d for d, _ in pts)
    sel = [a for d, a in pts if d >= 0.81 * dmax]                   # distance >= 0.9 x the farthest
    return tuple(sum(a[k] for a in sel) / len(sel) for k in range(3))


def compose(mk2, ruby):
    """{(source, image id): 72 x 53 pixels} for the re-composed WAVEFORM COLOR images ('mk2' BLUE -> MONO, 'mk2' RGB,
    'ruby' 3BAND)"""
    apps = {'mk2': mk2, 'ruby': ruby}
    for t in ('3BAND', 'MONO'):
        ww, _ = mk2_font.word(apps, t)
        assert ERASE[0] <= CX - ww // 2 and CX - ww // 2 + ww <= ERASE[2], f"{t}: outside ERASE"
    out = {}
    for k in range(6):
        blue, rgb, band = image(mk2, BLUE_IDS[k]), image(mk2, RGB_IDS[k]), image(ruby, BLUE_IDS[k])
        assert opaque_cols(blue) == opaque_cols(band) == list(range(70)) and opaque_cols(rgb) == list(range(69)), \
            "BLUE (and Ruby's 3BAND in BLUE's frame) x0..69, RGB x0..68 opaque"
        # RGB in the middle: 4 sharp corners
        mid = list(rgb)
        for y in CORNER_ROWS:
            mid[y * W + 67] = rgb[y * W + 63]
            mid[y * W + 68] = blue[y * W + 69]
        # 3BAND on the right: RGB's frame, Ruby's bar, "3BAND" in the MK2's caption font
        right = list(rgb)
        x0, y0, x1, y1 = BAR
        for y in range(y0, y1):
            right[y * W + x0:y * W + x1] = band[y * W + x0:y * W + x1]
        right = erase(right)
        mk2_font.letter(right, W, '3BAND', apps, CX, CAP_TOP, text_colour((rgb,), (erase(rgb),)))
        # MONO on the left: BLUE's frame and swatch, its caption replaced
        left = erase(blue)
        mk2_font.letter(left, W, 'MONO', apps, CX, CAP_TOP, text_colour((blue,), (left,)))
        out[('mk2', BLUE_IDS[k])] = left
        out[('mk2', RGB_IDS[k])] = mid
        out[('ruby', BLUE_IDS[k])] = right
    return out
