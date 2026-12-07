"""Reference model of the 3-band (3Band) detail/perform waveform draw, decoded from the Ruby MK2 cave at 0x0811a6b4.
Per screen column (zoom window [s, s+n)): take the max scaled height of each band (low/mid/high), envelope = max of the three;
each row 0..envelope-1 gets COLOUR8[(low>row)<<2 | (mid>row)<<1 | (high>row)]. Heights are PWV7 byte -> SCALE[byte] (0..46).
This is the Python twin used to verify the SH cave (like verify_rgb's model_column) and to confirm against real PWV7 data."""
import struct, os
HERE = os.path.dirname(os.path.abspath(__file__))
SCALE = open(os.path.join(HERE, '..', 'data', 'band_scale_256.bin'), 'rb').read()  # 256 bytes, byte->0..46
# 8-entry RGB565 band-mask palette @0x0811a808 (index = low<<2 | mid<<1 | high)
COLOUR8 = [0x0000, 0xffff, 0xfd20, 0xff9a, 0x02bc, 0xd6ff, 0xb341, 0xf75a]

def column_colours(pwv7, s, n, ncols):
    """pwv7: bytes, 3 per column. Returns the list of RGB565 pixels for screen column drawing window [s, s+n)."""
    lo = mi = hi = 0
    for c in range(s, min(s + n, ncols)):
        o = c * 3
        lo = max(lo, SCALE[pwv7[o]]); mi = max(mi, SCALE[pwv7[o + 1]]); hi = max(hi, SCALE[pwv7[o + 2]])
    env = max(lo, mi, hi)
    out = []
    for row in range(env):
        mask = ((lo > row) << 2) | ((mi > row) << 1) | (hi > row)
        out.append(COLOUR8[mask])
    return out

if __name__ == '__main__':
    import sys
    # self-test against real PWV7 from a stick image
    img = open(sys.argv[1], 'rb').read() if len(sys.argv) > 1 else open(os.path.expanduser('~/cdj-nxs2/extract/usbmedia3.img'), 'rb').read()
    i = img.find(b'PWV7'); hdrlen = struct.unpack_from('>I', img, i + 4)[0]
    bpc = struct.unpack_from('>I', img, i + 0x0c)[0]; ncols = struct.unpack_from('>I', img, i + 0x10)[0]
    assert bpc == 3, bpc
    data = img[i + hdrlen:]
    print("PWV7: ncols=%d, first columns (raw low,mid,high -> scaled):" % ncols)
    for c in range(4, 10):
        o = c * 3; raw = (data[o], data[o + 1], data[o + 2])
        print("  col %d raw=%s scaled=(%d,%d,%d)" % (c, raw, SCALE[raw[0]], SCALE[raw[1]], SCALE[raw[2]]))
    cols = column_colours(data, 100, 4, ncols)
    print("draw of window [100,104): %d rows, colours top..bottom:" % len(cols))
    print("  " + ' '.join('%04x' % v for v in cols))
