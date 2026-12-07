"""dump_perform.py <app> : the PERFORM panel's node records (descriptor 0x08e3b4dc, ROM data section), one per line:
index, depth, type, raw fields; images with x, y, image id (+ stock size), texts / fills / groups with their fields.
Record kinds (Shortcut Screen findings): 0 text 44 B, 1 image 24 B, 3 fill 32 B, 5 container 8 B, 6 group 12 B."""
import sys, struct
B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
D = DATA_RAM - DATA_ROM
PERF_DESC, IMGDIR, NSTOCK = 0x08e3b4dc, 0x08100000, 1019
app = open(sys.argv[1], 'rb').read()
u16 = lambda a: struct.unpack_from('<H', app, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', app, a - B)[0]
rom = lambda a: a - D if DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM) else a
tab, n, dep = rom(u32(PERF_DESC + 0x38)), u32(PERF_DESC + 0x3c), rom(u32(PERF_DESC + 0x40))
print(f"descriptor {PERF_DESC:#x}: table {tab:#x} count {n} depths {dep:#x}")
SIZE = {0: 44, 1: 24, 3: 32, 5: 8, 6: 12}
for i in range(n):
    r = rom(u32(tab + 4 * i)); t = app[r - B]; d = u16(dep + 2 * i) if dep else -1
    raw = app[r - B:r - B + SIZE.get(t, 16)]
    if t == 1:
        x, y, iid = struct.unpack_from('<hhH', raw, 8)
        sz = ''
        if iid < NSTOCK:
            w, h = struct.unpack_from('<HH', app, IMGDIR + 44 * iid + 4 - B); sz = f'{w}x{h}'
        vis = struct.unpack_from('<I', raw, 4)[0]
        print(f"{i:3d} d{d} IMG   screen x={x + 4:<4d} y={y + 4:<4d} id={iid:#05x} {sz:8s} vis={vis} {raw[16:].hex()}")
    elif t == 6:
        print(f"{i:3d} d{d} GROUP {raw.hex()}")
    elif t == 5:
        print(f"{i:3d} d{d} CONT  {raw.hex()}")
    elif t == 3:
        print(f"{i:3d} d{d} FILL  {raw.hex()}")
    elif t == 0:
        print(f"{i:3d} d{d} TEXT  {raw.hex()}")
    else:
        print(f"{i:3d} d{d} t{t}    {raw.hex()}")
