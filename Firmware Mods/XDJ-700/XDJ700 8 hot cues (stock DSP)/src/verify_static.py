"""Static check of the built app against the stock app: only the intended byte ranges may differ.
usage: verify_static.py <stock app> <built app>"""
import sys, struct
B = 0x08000000
a = open(sys.argv[1], 'rb').read()
b = open(sys.argv[2], 'rb').read()
ok = True


def chk(c, m):
    global ok
    print(('  ok   ' if c else '  FAIL ') + m)
    ok &= bool(c)


chk(len(a) == len(b), f"same size ({len(a)} bytes)")
diff = [i for i in range(len(a)) if a[i] != b[i]]
ranges = []
for i in diff:
    if ranges and i <= ranges[-1][1] + 1:
        ranges[-1][1] = i
    else:
        ranges.append([i, i])
allowed = {
    'accessor entry (FUN_08b29708, 12 bytes)': (0x08b29708, 0x08b29714),
    'overview helper pointer literal': (0x08dbae94, 0x08dbae98),
    'settings record packer entry (FUN_08d69b92, 10 bytes)': (0x08d69b92, 0x08d69b9c),
    'settings record unpack entry (0x08d6a230, 12 bytes)': (0x08d6a230, 0x08d6a23c),
    'deck load handler: HOT CUE AUTO LOAD flag store (0x08d31daa, 10 bytes)': (0x08d31daa, 0x08d31db4),
    'detail marker routine entry (FUN_08dc4136, 10 bytes)': (0x08dc4136, 0x08dc4140),
    'Utility array base literals': [(x, x + 4) for x in (0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec)],
    'Utility array count literals': [(x, x + 4) for x in (0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8)],
    'cave (padding 0x080f6000..0x080fbf00)': (0x080f6000, 0x080fbf00),
    'hot-cue record task send-thunk literal (rc_hook: the MK2 colour of a recorded cue)': (0x08d90ef0, 0x08d90ef4),
    'DB .EXT cue update: writer literal (wr_hook)': (0x08b7a06c, 0x08b7a070),
}
flat = []
for k, v in allowed.items():
    for r in (v if isinstance(v, list) else [v]):
        flat.append((k, r[0] - B, r[1] - B))
spans = sorted((s_, e_) for _, s_, e_ in flat)
stray = sorted({i for i in diff if not any(s_ <= i < e_ for s_, e_ in spans)})
stray = [(hex(i + B),) for i in stray]
chk(not stray, f"{len(diff)} changed bytes in {len(ranges)} ranges, all inside the allowed set" + (f"; STRAY {stray[:6]}" if stray else ""))
for k, v in allowed.items():
    rs = v if isinstance(v, list) else [v]
    touched = [r for r in rs if any(lo < r[1] - B and hi >= r[0] - B for lo, hi in ranges)]
    chk(len(touched) == len(rs), f"touched: {k}")
# the cave area was 0xFF padding before
cave_was_free = set(a[0x080f6000 - B:0x080fbf00 - B]) == {0xff}
chk(cave_was_free, "cave area was free (0xFF) in the stock app")
sys.exit(0 if ok else 1)
