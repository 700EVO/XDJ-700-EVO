#!/usr/bin/env python3
"""verify_strips.py <app> <stage B syms.json> <XDJ-1000MK2 app> [--quick] [--mask out.json] : the strip split of the MY
TAG page's and its info view's frames (build_screen.py 'the strip split').

Stage B unpacks every Filter image into one shared buffer (SLOT), sized by the largest image. The two big flat frames
(MK2 images 0x0, 688 x 198, P2 node 133; 0x1, 688 x 240, P3 node 78) are cut into full-width horizontal strips of at most
SPLIT_MAX bytes each; the strips sit in the frame's place in the node order (the 700 draws earlier nodes in front, every
image clipped to its rectangle). This checks the built app, not the build's own data:

[nodes]   from the app's descriptors (DESC2 / DESC3 -> node / depth tables): every node equals the MK2 panel's record
          except the fields the port changes on purpose (an image's id: the page's remap - for an unused button state
          (the build's ALIAS: verify_touch [alias] checks the states) its kept state's image; a button group's state word
          (+8, 0); x of the group images moved left by their transparent columns; P3's text colour (+0x14, white)); the
          strips: consecutive, depth 1, the MK2 node's record but y / id, heights summing to the MK2 image's, disjoint,
          covering exactly its rectangle; the type-3 fill right after them; no node index the code names (the build's
          census, the tile tables, MT_NODES / INF_NODES in the app) at or above the page's split
[census]  the refresh of both pages on the interpreter (fs_enter2 / fs_enter3: first opening, refreshes, a finger on
          each tile, each tile's action, RESET held), every routine outside stage B's area stubbed: every node index
          passed with the page's panel to GETNODE / SETTEXT / SETIMAGE / SETGROUP is below the page's split (catches a
          literal index the static census cannot see; only on the paths these runs reach)
[pixels]  the strips decoded from CTAB / EXTDIR and stacked equal the MK2 image read from its own directory, its 6-px
          transparent right column as 0 (exactly 6 x h such pixels, x 682..687)
[lookup]  through the image lookup head 0x08b29708 for every id IMG0..CMAX-1: size and pixels = the Python decode, the
          pointer = SLOT, a guard word at SLOT + SLOT_SZ intact after every unpack, SLOT_SZ = the largest image <=
          SPLIT_MAX, CMAX not one of ours
[loader]  (not with --quick) the firmware's own GUI loader FUN_08d29634: the object total = the syms' TOTAL; the P2 / P3
          objects (as many as NNODE2 / NNODE3, each of its record's type) with the strips as image objects (0x0a) at the
          strip boxes with the strip ids, children of their panel; the GUI pool under half full
[render]  (not with --quick) both pages composed the 700's way from the LOADER's objects (boxes, ids, order: earlier in
          front) and the emulated LOOKUP's pixels, every group in state 0 and in 3 seeded random state sets, against the
          same composition with the strip objects replaced by the whole MK2 frame from the MK2's image directory
--mask F  (with [loader]) writes per page the screen pixels where a frame strip is the frontmost drawing node (the frame
          rectangle minus every text / image / fill node in front of it; panel at (4, 4)) and the MK2 frame's RGB565
          value there: a screenshot check can compare against it
--quick   [nodes] [census] [pixels] [lookup] only (the Combined final app: stages 20-24 do not touch the GUI tables)"""
import sys, os, json, struct, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU, EmuError
import img_lz

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
ROOT, POOL, POOLSZ, POOL_USED = 0x0c800000, 0x0b1f8a48, 0x100000, 0x0e733868
LOOKUP_FN, IMGDIR_700, IMGDIR_MK2, DM = 0x08b29708, 0x08100000, 0x08120000, 0xa5d6188
GETNODE, SETGROUP, SETTEXT, SETIMAGE = 0x08db57b4, 0x08db5858, 0x08db58aa, 0x08db580a
UISTATE = 0x0ba371d4
NODE_SZ = {0: 44, 1: 24, 3: 32, 5: 8, 6: 12}
OBJ_T = {0: 0x09, 1: 0x0a, 3: 0x03, 5: 0x0e, 6: 0x0b}
KEY = 0xf81f
MK2_PANELS = {'P2': (0x095c50b0, 135, 0x0, 'DESC2', 'NNODE2', 'REMAP2'),
              'P3': (0x095c5c0c, 80, 0x1, 'DESC3', 'NNODE3', 'REMAP3')}

args = [a for a in sys.argv[1:] if not a.startswith('--')]
QUICK = '--quick' in sys.argv
MASK = sys.argv[sys.argv.index('--mask') + 1] if '--mask' in sys.argv else None
if MASK:
    args.remove(MASK)
app_path, syms_path, mk2_path = args[:3]
app = open(app_path, 'rb').read()
S = json.load(open(syms_path))
mk2 = open(mk2_path, 'rb').read()
n_ok = n_bad = 0


def check(c, m):
    global n_ok, n_bad
    if c:
        n_ok += 1
    else:
        n_bad += 1
    print(('  ok   ' if c else '  FAIL ') + m)


u16 = lambda a: struct.unpack_from('<H', app, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', app, a - B)[0]
m16 = lambda a: struct.unpack_from('<H', mk2, a - B)[0]
m32 = lambda a: struct.unpack_from('<I', mk2, a - B)[0]
IMG0, CMAX, CTAB, EXTDIR, SLOT, SLOT_SZ = (S[k] for k in ('IMG0', 'CMAX', 'CTAB', 'EXTDIR', 'SLOT', 'SLOT_SZ'))
SPLITS, SPLIT_MAX = S['SPLITS'], S['SPLIT_MAX']


def mk2_image(old):
    r = IMGDIR_MK2 + old * 44
    w, h = m16(r + 4), m16(r + 6)
    off = IMGDIR_MK2 + m32(r + 32)
    return w, h, list(struct.unpack_from(f'<{w * h}H', mk2, off - B))


def decoded(i):
    k = i - IMG0
    w, h = u16(EXTDIR + 44 * k + 4), u16(EXTDIR + 44 * k + 6)
    a = u32(CTAB + 4 * k)
    return w, h, img_lz.decode(app[a - B:], w * h, exact=False)


# ---------------------------------------------------------------- [nodes]
print('[nodes] the built panels against the MK2 records')
pages = {}
for pg, (desc_m, nn_m, old, kd, kn, kr) in MK2_PANELS.items():
    sp = SPLITS[pg]
    j0, n, hs, ids = sp['node'], sp['n'], sp['heights'], sp['ids']
    remap = {int(k, 16): v for k, v in S[kr].items()}
    desc = S[kd]
    ntab, nnode, ndep = u32(desc + 0x38), u32(desc + 0x3c), u32(desc + 0x40)
    check(nnode == S[kn] == nn_m + n - 1, f"{pg}: {nnode} nodes = the MK2's {nn_m} + {n - 1} (its frame as {n} strips)")
    recs = [u32(ntab + 4 * j) for j in range(nnode)]
    types = [u32(r) for r in recs]
    depth = [u16(ndep + 2 * j) for j in range(nnode)]
    rb = [bytes(app[r - B:r - B + NODE_SZ[t]]) for r, t in zip(recs, types)]
    hw = struct.unpack_from('<18I', mk2, desc_m - B)
    mtab, mdep = hw[14] - DM, hw[16] - DM
    mrecs = [m32(mtab + 4 * j) - DM for j in range(nn_m)]
    mtypes = [m32(r) for r in mrecs]
    mrb = [bytes(mk2[r - B:r - B + NODE_SZ[t]]) for r, t in zip(mrecs, mtypes)]
    mdepth = list(struct.unpack_from(f'<{nn_m}H', mk2, mdep - B))
    src = lambda j: j if j < j0 else (j0 if j < j0 + n else j - (n - 1))
    shifted = {j: nk for j, nk in S['KEY_COLS'][pg]}
    alias = {int(j): v for j, v in S.get('ALIAS', {}).get(pg, {}).items()}
    mids = {struct.unpack_from('<I', mk2, r - B + 12)[0] for r, t in zip(mrecs, mtypes) if t == 1}
    mrb_id = lambda i: i if i in mids else None             # (an alias target is one of the page's own MK2 images)
    bad = []
    for j in range(nnode):
        m = src(j)
        a, b = bytearray(rb[j]), bytearray(mrb[m])
        if types[j] != mtypes[m] or depth[j] != mdepth[m] or len(a) != len(b):
            bad.append((j, 'type / depth'))
            continue
        t = types[j]
        if j0 <= j < j0 + n:
            continue                                     # (the strips: below)
        if t == 1:
            mid = struct.unpack_from('<I', b, 12)[0]
            al = alias.get(m)                            # (an unused button state's node shows its kept state's
            if al is not None and (al[0] != mid or mrb_id(al[1]) is None):   # image: exactly the build's ALIAS list)
                bad.append((j, 'alias'))
            if struct.unpack_from('<I', a, 12)[0] != remap.get(al[1] if al else mid):
                bad.append((j, 'image id'))
            struct.pack_into('<I', a, 12, mid)
            xa, xb = struct.unpack_from('<H', a, 8)[0], struct.unpack_from('<H', b, 8)[0]
            if xa != xb - shifted.get(m, 0):
                bad.append((j, 'x'))
            struct.pack_into('<H', a, 8, xb)
        elif t == 6:
            if struct.unpack_from('<I', a, 8)[0] != 0:
                bad.append((j, 'group state'))
            struct.pack_into('<I', a, 8, struct.unpack_from('<I', b, 8)[0])
        elif t == 0 and pg == 'P3':
            if struct.unpack_from('<I', a, 0x14)[0] != 0xffffffff or struct.unpack_from('<I', b, 0x14)[0] not in (0, 0x100):
                bad.append((j, 'text colour'))
            struct.pack_into('<I', a, 0x14, struct.unpack_from('<I', b, 0x14)[0])
        if a != b:
            bad.append((j, 'record bytes'))
    check(not bad, f"{pg}: every node but the strips = the MK2 record (+ the port's id / group state / x / text colour "
                   f"changes): {len(bad)} differ {bad[:4]}")
    check(all(shifted.get(m, 0) == 0 or any(mtypes[k] == 6 for k in range(m + 1, min(m + 12, nn_m))) for m in shifted),
          f"{pg}: x moved only for group images ({len(shifted)})")
    # the strips
    mr = mrb[j0]
    mx, my, mid = struct.unpack_from('<HHI', mr, 8)
    w, h, mpx = mk2_image(mid)
    check(mid == old and mtypes[j0] == 1 and mdepth[j0] == 1 and (w, h) == (sp['w'], sp['h']),
          f"{pg}: MK2 node {j0} is image {old:#x} ({w} x {h}) at depth 1")
    ys, okr, y = [], True, my
    for k in range(n):
        a = bytearray(rb[j0 + k])
        sx, sy, sid = struct.unpack_from('<HHI', a, 8)
        ys.append(sy)
        okr &= types[j0 + k] == 1 and depth[j0 + k] == 1 and sx == mx and sy == y and sid == ids[k]
        struct.pack_into('<HI', a, 10, my, mid)
        okr &= bytes(a) == mr
        y += hs[k]
    check(okr and ids[0] == remap[old] and sum(hs) == h and max(hs) - min(hs) <= 1 and y == my + h,
          f"{pg}: strips {j0}..{j0 + n - 1} consecutive, depth 1, the MK2 record but y / id; y {ys}, heights {hs} (sum "
          f"{sum(hs)} = {h}), ids {[hex(i) for i in ids]} (the first = the frame's {remap[old]:#x})")
    cover = [0] * h
    for k in range(n):
        for yy in range(ys[k] - my, ys[k] - my + hs[k]):
            if 0 <= yy < h:
                cover[yy] += 1
    check(cover == [1] * h, f"{pg}: the strips are disjoint and cover exactly the MK2 node's rectangle "
                            f"({mx},{my})..({mx + w},{my + h})")
    check(types[j0 + n] == 3 and src(j0 + n) == j0 + 1 and all(src(j) == j - n + 1 for j in range(j0 + n, nnode)),
          f"{pg}: node {j0 + n} (the type-3 fill) and the rest follow the strips")
    pages[pg] = dict(j0=j0, n=n, hs=hs, ids=ids, ys=ys, x=mx, y=my, w=w, h=h, mid=mid, mpx=mpx, types=types,
                     depth=depth, nnode=nnode, mtypes=mtypes)


def table_nodes(a, size, gat):
    out = []
    while u16(a) != 0xffff:
        out.append(app[a + gat - B])
        a += size
    return out


T2 = [app[S['TILES2'] + 12 * k + 8 - B] for k in range(S['NTILE2'])]
T3 = [app[S['TILES3'] + 12 * k + 8 - B] for k in range(S['NTILE3'])]
MTN = [v for v in app[S['MT_NODES'] - B:S['MT_NODES'] + 10 - B]]
INFN = list(app[S['INF_NODES'] - B:S['INF_NODES'] + 28 - B])
check(max(S['CENSUS2'] + T2 + MTN) < pages['P2']['j0'] and max(S['CENSUS3'] + T3 + INFN) < pages['P3']['j0'],
      f"no named node at or above a split: P2 max {max(S['CENSUS2'] + T2 + MTN)} < {pages['P2']['j0']}, P3 max "
      f"{max(S['CENSUS3'] + T3 + INFN)} < {pages['P3']['j0']} (build census, tile tables, MT_NODES, INF_NODES)")

# ---------------------------------------------------------------- [census]
print('[census] node indices the refresh passes (interpreter, everything outside stage B stubbed)')
OWN_LO, OWN_HI = S['AREA'], S['AREA_END']
FAKE_PANEL = {S['PANEL_GI']: 0x0d000000, S['PANEL_GI2']: 0x0d100000, S['PANEL_GI3']: 0x0d200000}
PAGE_OF = {0x0d100000: 'P2', 0x0d200000: 'P3'}
FAKE_OBJ, FAKE_VT, FAKE_FN = 0x0d400000, 0x0d800000, 0x0d900000
NODE_FNS = {GETNODE: 'GETNODE', SETGROUP: 'SETGROUP', SETTEXT: 'SETTEXT', SETIMAGE: 'SETIMAGE'}


class Cen(CPU):
    """every call that leaves stage B's area returns at once (r0 by the rules below); node calls logged"""
    def __init__(s, image):
        super().__init__(image)
        s.log, s.calls = [], 0
        for k in range(64):
            s.poke32(FAKE_VT + 4 * k, FAKE_FN)

    def step(s):
        p = s.phys(s.pc)
        if OWN_LO <= p < OWN_HI or s.pc == 0x0ffffff0:
            return super().step()
        s.calls += 1
        r4, r5 = s.r[4], s.r[5]
        r0 = 0
        if p in NODE_FNS:
            if p == GETNODE and r4 == 0:
                r0 = FAKE_PANEL.get(r5, FAKE_OBJ + 0x1000 * (r5 & 0x3ff))
            elif r4 in PAGE_OF:
                s.log.append((PAGE_OF[r4], NODE_FNS[p], r5))
                if p == GETNODE:
                    r0 = r4 + 0x100 * (r5 & 0x3ff) + 0x80
            if r0:
                s.poke32(r0, FAKE_VT)
        s.r[0] = r0
        s.pc = s.pr
        s.steps += 1


def census_runs():
    c = Cen(bytearray(app))
    c.r[15] = 0x0fff0000
    V, MT, ML, TV = S['VARS'], S['MT'], S['MT_L'], S['TVARS']
    runs = ok = 0

    def go(entry, mode, gen):
        nonlocal runs, ok
        runs += 1
        c.poke32(UISTATE, mode)
        c.poke32(MT + ML['GEN'], gen)
        c.poke32(MT + ML['IGEN'], gen)
        c.poke32(MT + ML['NCOL'], 4)
        c.poke32(MT + ML['N'], 6)
        c.poke32(MT + 0x0c, 9)                          # MT_TOTAL: more tags than buttons (the scroll bar shown)
        c.r = [0] * 15 + [0x0fff0000]
        try:
            c.call(entry, max_steps=3_000_000)
            ok += 1
        except EmuError as e:
            print(f"    (run {runs} stopped: {e})")
    gen = 1
    for entry, mode, ntile, tiles, texted in ((S['fs_enter2'], S['FS_MODE3'] - 1, S['NTILE2'], S['TILES2'], 0x18),
                                              (S['fs_enter3'], S['FS_MODE3'], S['NTILE3'], S['TILES3'], 0x24)):
        c.poke32(V + texted, 0)                         # the first opening
        go(entry, mode, gen); gen += 1
        go(entry, mode, gen); gen += 1
        for t in range(ntile):                          # a finger on each tile, then its release = its action
            c.poke32(TV + 4, t); c.poke32(TV + 8, 1); c.poke32(TV + 12, 0xffffffff)
            go(entry, mode, gen); gen += 1
            c.poke32(TV + 8, 0); c.poke32(TV + 12, t)
            go(entry, mode, gen)
        c.poke32(TV + 12, 0xffffffff)
        c.poke32(S['FC'] + S['F']['RESET'], 1)          # RESET held to its long press
        go(entry, mode, gen); gen += 1
        c.poke32(V + texted, 0)
        go(entry, mode, gen); gen += 1
    return c, runs, ok


cc, runs, ok = census_runs()
seen = {pg: sorted({i for p_, f_, i in cc.log if p_ == pg}) for pg in ('P2', 'P3')}
hi = {pg: [i for i in seen[pg] if i >= pages[pg]['j0']] for pg in seen}
check(ok == runs and ok >= 20 and seen['P2'] and seen['P3'],
      f"{ok} of {runs} refresh runs completed, {len(cc.log)} node calls on the two pages ({cc.calls} stubbed calls)")
check(not hi['P2'] and not hi['P3'],
      f"every node index passed is below its page's split: P2 {len(seen['P2'])} indices, max "
      f"{max(seen['P2'], default=None)} < {pages['P2']['j0']}; P3 {len(seen['P3'])}, max {max(seen['P3'], default=None)} "
      f"< {pages['P3']['j0']}{'' if not (hi['P2'] or hi['P3']) else ' - AT OR ABOVE: ' + str(hi)}")

# ---------------------------------------------------------------- [pixels]
print('[pixels] the strips against the MK2 frames')
for pg, P in pages.items():
    w, h, mpx = P['w'], P['h'], P['mpx']
    keys = [p for p in range(w * h) if mpx[p] == KEY]
    want = [0 if v == KEY else v for v in mpx]
    got = []
    for i in P['ids']:
        sw, sh, px = decoded(i)
        got += px if sw == w else [None]
    check(len(keys) == 6 * h and {p % w for p in keys} == set(range(w - 6, w)),
          f"{pg}: MK2 image {P['mid']:#x}: {len(keys)} transparent pixels = 6 x {h}, x {w - 6}..{w - 1}")
    check(got == want, f"{pg}: the {P['n']} strips stacked = the MK2 frame (transparent column as 0), {w} x {h}")

# ---------------------------------------------------------------- [lookup]
print('[lookup] every Filter id through the lookup head')
cl = CPU(bytearray(app))
cl.ram.update({DATA_RAM + i: v for i, v in enumerate(app[DATA_ROM - B:DATA_ROM_END - B])})
GUARD = SLOT + SLOT_SZ
cl.poke32(GUARD, 0xdeadbeef)
sizes, bad, ptrs = [], [], set()


def lookup(c, i):
    c.r = [0] * 15 + [0x0fff0000]
    c.steps = 0
    r = c.call(LOOKUP_FN, [i & 0xffffffff], max_steps=60_000_000)
    return r


for i in range(IMG0, CMAX):
    r = lookup(cl, i)
    w, h, pix = cl.read(r + 4, 2), cl.read(r + 6, 2), cl.peek32(r + 12)
    dw, dh, dpx = decoded(i)
    got = struct.unpack(f'<{w * h}H', bytes(cl.rb(pix + k) for k in range(w * h * 2)))
    sizes.append(w * h * 2)
    ptrs.add(pix & 0x1fffffff)
    if (w, h) != (dw, dh) or list(got) != dpx or r != EXTDIR + 44 * (i - IMG0) or cl.peek32(GUARD) != 0xdeadbeef:
        bad.append(hex(i))
check(not bad, f"{CMAX - IMG0} ids {IMG0:#x}..{CMAX - 1:#x}: our record, size and pixels = the decode, guard after the "
               f"slot intact{'' if not bad else ' - bad ' + str(bad[:6])}")
check(ptrs == {SLOT}, f"every unpack at SLOT {SLOT:#x} ({[hex(p) for p in ptrs][:3]})")
check(SLOT_SZ == max(sizes) <= SPLIT_MAX, f"SLOT_SZ {SLOT_SZ} = the largest image {max(sizes)} <= SPLIT_MAX {SPLIT_MAX}")
r = lookup(cl, CMAX)
check(not EXTDIR <= r < EXTDIR + 44 * (CMAX - IMG0), f"CMAX {CMAX:#x} is not one of ours ({r:#x})")

if not QUICK:
    # ------------------------------------------------------------ [loader]
    print('[loader] the firmware GUI loader FUN_08d29634')
    img = bytearray(app)
    c = CPU(img)
    c.ram.update({DATA_RAM + i: v for i, v in enumerate(app[DATA_ROM - B:DATA_ROM_END - B])})
    c.r[15] = 0x0fff0000
    c.call(0x08d290e6, [0, POOL, POOLSZ])
    c.call(0x08dfc96c, [ROOT])
    okl = c.call(0x08d29634, [ROOT], max_steps=120_000_000)
    total, arr = c.read(ROOT + 0x34, 2), c.peek32(ROOT + 0x30)
    objs = [c.peek32(arr + 4 * i) for i in range(total)]
    gi_of = {o: i for i, o in enumerate(objs)}
    check(okl == 1 and total == S['TOTAL'] and all(objs), f"loader returned {okl}, {total:#x} objects (syms {S['TOTAL']:#x})")

    def snap(o):
        t = c.rb(o + 4)
        s = dict(t=t, parent=gi_of.get(c.peek32(o + 8)), box=tuple(c.read(o + k, 2) for k in (0x18, 0x1a, 0x1c, 0x1e)))
        if t == 0x0a:
            s['img'] = c.peek32(o + 0x44)
        if t == 0x0b:
            s['sel'] = c.rb(o + 0x2c)
        if t == 0x17:
            s['ndesc'] = c.read(o + 0x34, 2)
        return s

    first = {'P2': S['PANEL_GI'] + 1, 'P3': S['PANEL_GI2'] + 1}
    pgi = {'P2': S['PANEL_GI2'], 'P3': S['PANEL_GI3']}
    sn = {}
    for pg, P in pages.items():
        f0, pn = first[pg], pgi[pg]
        s = [snap(objs[f0 + j]) for j in range(P['nnode'])]
        sn[pg] = s
        ps = snap(objs[pn])
        check(pn - f0 == P['nnode'] and ps['t'] == 0x17 and ps.get('ndesc') == P['nnode'],
              f"{pg}: panel object {pn:#x} (type {ps['t']:#x}, {ps.get('ndesc')} nodes) after its {pn - f0} node objects")
        badt = [j for j in range(P['nnode']) if s[j]['t'] != OBJ_T[P['types'][j]]]
        check(not badt, f"{pg}: every node object of its record's type{'' if not badt else ' bad ' + str(badt[:5])}")
        okb = True
        for k in range(P['n']):
            o = s[P['j0'] + k]
            okb &= o['t'] == 0x0a and o['img'] == P['ids'][k] and o['parent'] == pn and \
                o['box'] == (P['x'], P['y'] + sum(P['hs'][:k]), P['x'] + P['w'], P['y'] + sum(P['hs'][:k + 1]))
        check(okb, f"{pg}: strip objects {P['j0']}..{P['j0'] + P['n'] - 1}: image objects at "
                   f"{[s[P['j0'] + k]['box'] for k in range(P['n'])]}, ids {[hex(s[P['j0'] + k].get('img', 0)) for k in range(P['n'])]}, "
                   f"children of the panel")
        check(all(isinstance(x['parent'], int) and f0 <= x['parent'] <= pn for x in s),
              f"{pg}: every node object in the panel's subtree")
    pu = c.peek32(POOL_USED)
    check(pu < POOLSZ // 2, f"GUI pool use {pu:#x} of {POOLSZ:#x}")

    # ------------------------------------------------------------ [render]
    print('[render] the pages composed from the loader objects + the lookup pixels vs the whole MK2 frame')
    pix_cache = {}

    def lpx(i):
        if i not in pix_cache:
            r_ = lookup(cl, i)
            w_, h_, p_ = cl.read(r_ + 4, 2), cl.read(r_ + 6, 2), cl.peek32(r_ + 12)
            pix_cache[i] = (w_, h_, struct.unpack(f'<{w_ * h_}H', bytes(cl.rb(p_ + k) for k in range(w_ * h_ * 2))))
        return pix_cache[i]

    def groups_of(P, s):
        mem = {}
        for g in range(P['nnode']):
            if P['types'][g] == 6:
                k = g - 1
                while k >= 0 and P['depth'][k] == P['depth'][g] + 1:
                    mem.setdefault(g, []).insert(0, k)
                    k -= 1
        return mem

    def compose(P, s, states, mem, whole):
        W_, H_ = 800, 320
        cv = [None] * (W_ * H_)
        hidden = {k for g, ks in mem.items() for i_, k in enumerate(ks) if i_ != states.get(g, 0) % len(ks)}
        draw = []
        for j in range(P['nnode']):
            if j in hidden or s[j]['t'] != 0x0a:
                continue
            if P['j0'] <= j < P['j0'] + P['n']:
                if whole:
                    if j == P['j0']:
                        draw.append(((P['x'], P['y'], P['x'] + P['w'], P['y'] + P['h']),
                                     (P['w'], P['h'], [0 if v == KEY else v for v in P['mpx']])))
                    continue
            draw.append((s[j]['box'], lpx(s[j]['img'])))
        for (x0, y0, x1, y1), (w_, h_, px) in draw:          # (front first: a pixel once set stays)
            for yy in range(max(0, y0), min(H_, y0 + h_, y1)):
                row = yy * W_
                for xx in range(max(0, x0), min(W_, x0 + w_, x1)):
                    if cv[row + xx] is None:
                        cv[row + xx] = px[(yy - y0) * w_ + xx - x0]
        return cv

    rnd = random.Random(20261114)
    for pg, P in pages.items():
        s = sn[pg]
        mem = groups_of(P, s)
        sets = [{}] + [{g: rnd.randrange(len(ks)) for g, ks in mem.items()} for _ in range(3)]
        res = []
        for st in sets:
            a, b = compose(P, s, st, mem, False), compose(P, s, st, mem, True)
            res.append(sum(1 for u, v in zip(a, b) if u != v))
        check(not any(res), f"{pg}: {len(mem)} groups, state 0 + 3 random sets: differing pixels {res}")

    if MASK:
        out = {}
        for pg, P in pages.items():
            s = sn[pg]
            front = [s[j]['box'] for j in range(P['j0']) if s[j]['t'] in (0x09, 0x0a, 0x03)]
            fx, fy, fw, fh = P['x'], P['y'], P['w'], P['h']
            mp = [0 if v == KEY else v for v in P['mpx']]
            px = []
            for yy in range(fy, fy + fh):
                for xx in range(fx, fx + fw):
                    if not any(x0 <= xx < x1 and y0 <= yy < y1 for x0, y0, x1, y1 in front):
                        px.append([xx + 4, yy + 4, mp[(yy - fy) * fw + xx - fx]])
            seams = [y + 4 for y in P['ys'][1:]]
            out[pg] = dict(frame=[fx + 4, fy + 4, fx + fw + 4, fy + fh + 4], seams=seams, n=len(px),
                           seam_px=sum(1 for p in px if p[1] in seams or p[1] + 1 in seams), pixels=px)
            check(len(px) > 1000 and out[pg]['seam_px'] > 100,
                  f"{pg} mask: {len(px)} frontmost frame pixels, {out[pg]['seam_px']} on the seam rows {seams}")
        json.dump(out, open(MASK, 'w'))
        print(f"  mask -> {MASK}")

print(f"{n_ok}/{n_ok + n_bad} checks passed")
print("RESULT:", "OK" if not n_bad else "FAIL")
sys.exit(1 if n_bad else 0)
