#!/usr/bin/env python3
"""Verify build_range.py: the storage (packer / unpacker hooks + logic); with the pads built (stock + MK2 apps given):
the chained image lookup, the page-2 pads and the page button, the PERFORM refresh (pad swap + page button image), the
touch head (the page button's tap), the jump table (x1 / x2 / x16) and node 220's descriptor.
usage: verify_range.py <in app> <out app> [<stock app> <mk2 app>]"""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import build_range as br
B = br.B
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


out = bytearray(open(sys.argv[2], 'rb').read())
syms = json.load(open(sys.argv[2] + '.syms.json'))
L = syms['labels']


def u32(a): return struct.unpack_from('<I', out, a - B)[0]
def u16(a): return struct.unpack_from('<H', out, a - B)[0]


# ---- hooks installed
check(u16(br.REC_PACK) == 0xd001 and u16(br.REC_PACK + 2) == 0x402b, "packer hooked")
check(u16(br.REC_UNPACK) == 0xd001 and u16(br.REC_UNPACK + 2) == 0x402b, "unpacker hooked")
# with BJR_GATE=1 the record hooks are still rg_* here: GATE CUE's gt_pack / gt_unpack are the Tweaks stage
# GATE CUE's (Combined s15i, in front of the later stages' hooks; its own tests: Tweaks src/verify_gate.py)
check(u32(br.REC_PACK + 6) == L['rg_pack'] and u32(br.REC_UNPACK + 8) == L['rg_unpack'] and 'gt_pack' not in syms,
      "hook targets = ours")

# ---- run the logic. Point the chain-continue literals at a scratch rts so the funcs return cleanly.
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
SCRATCH_RTS = (syms['cur'] + 0xf) & ~0xf
struct.pack_into('<HH', out, SCRATCH_RTS - B, 0x000b, 0x0009)   # rts; nop
struct.pack_into('<I', out, L['S_pack_next'] - B, SCRATCH_RTS)
struct.pack_into('<I', out, L['S_unpack_next'] - B, SCRATCH_RTS)


def cpu():
    c = CPU(bytearray(out)); c.r[15] = 0x0fff0000
    c.ram.update({DATA_RAM + i: v for i, v in enumerate(out[DATA_ROM - B:DATA_ROM_END - B])})
    return c


VAR = syms['VAR_RANGE']
# packer: VAR -> record byte 7 bit 7 (index 0: REC_BUF)
REC_IDX, REC_BUF = br.REC_IDX, br.REC_BUF
for v in (0, 1):
    c = cpu(); c.poke32(VAR, v); c.poke32(REC_IDX, 0)
    for i in range(40):
        c.wb(REC_BUF + i, 0x5a)                      # fill with a pattern; only bit 7 of byte 7 should change
    c.call(L['rg_pack'], [])
    b7 = c.rb(REC_BUF + 7)
    check((b7 >> 7) == v and (b7 & 0x7f) == (0x5a & 0x7f), f"rg_pack(VAR={v}): byte7={b7:#04x} (bit7={b7 >> 7}, low kept)")
# unpacker: record byte 7 bit 7 -> VAR
for v in (0, 1):
    c = cpu()
    buf = 0x0b700000
    c.wb(buf + 7, (v << 7) | 0x2a)
    c.call(L['rg_unpack'], [buf, 1])
    check(c.peek32(VAR) == v, f"rg_unpack(byte7 bit7={v}) -> VAR {c.peek32(VAR)}")
c = cpu(); c.poke32(VAR, 1)
c.call(L['rg_unpack'], [0, 0])                        # flag 0 = no record -> default 0
check(c.peek32(VAR) == 0, "rg_unpack(no record) -> VAR 0 (page 1)")
# ================================================================================================
# PART 2: image-lookup chain, the page-2 pads + page button, the refresh, the touch head, the table
# ================================================================================================
if 'CMAX_M' in syms:
    import build_mod as bm
    import range_art
    CMAX_M, CMAX_R = syms['CMAX_M'], syms['CMAX_R']
    GATE = bool(syms.get('GATE'))                       # built with BJR_GATE=1
    check(GATE == br.GATE, f"GATE build {GATE} = this run's BJR_GATE {br.GATE}")
    PAGE_IDS = syms['page_ids']
    # ---- the chained image lookup serves stock, build_mod and our ids, rejects past the end
    c = cpu()
    FIRST_M = syms['FIRST_M']
    for iid, where in ((5, 'stock'), (368, 'stock'), (FIRST_M, 'bm'), (CMAX_M, 'range'),
                       (CMAX_R - 1, 'range'), (CMAX_R, None), (4000, None)):
        c.steps = 0
        r = c.call(bm.LOOKUP_FN, [iid], max_steps=400000)
        if where is None:
            check(r == 0, f"lookup id {iid}: rejected")
        else:
            w, h = c.read(r + 4, 2), c.read(r + 6, 2)
            data = bm.IMGDIR_700 + c.peek32(r + 32)
            check(r != 0 and 0 < w <= 800 and 0 < h <= 400 and (B <= data < B + len(out) or (where == 'range' and data == syms['SLOT'])),
                  f"lookup id {iid} ({where}): record {r:#x} {w}x{h} data {data:#x}")

    # ---- the page-2 pads: deltas on build_mod's pads, unpacked by our lookup into our own slot (RAM; build_mod's ids
    #      into build_mod's buffer; one tag word LAST for both): each equals the art composed (the MK2's 16 / 32, our 64),
    #      the labels their art + the page button, build_mod's ids around them give theirs, the same id again unpacks
    #      nothing, and every unpack writes its lines back (ocbp, synco) before LAST names it
    mk2 = open(sys.argv[4], 'rb').read()
    stock = open(sys.argv[3], 'rb').read()
    SLOT, SLOT_SZ, LAST = syms['SLOT'], syms['SLOT_SZ'], syms['LAST']
    SLOT_M, SLOT_M_SZ = syms['SLOT_M'], syms['SLOT_M_SZ']
    check(SLOT != SLOT_M and SLOT % 32 == 0 and SLOT >= B + len(out) and SLOT + SLOT_SZ <= 0x09520000 and
          (SLOT >= 0x09500000 + 536 * 53 * 2 or SLOT + SLOT_SZ <= 0x09500000), f"our slot {SLOT:#x} ({SLOT_SZ} B): own, free RAM, clear of the arrows' default slot")
    in_slot = lambda a: SLOT <= a < SLOT + SLOT_SZ or SLOT_M <= a < SLOT_M + SLOT_M_SZ
    want = {}
    for p in range(6):
        for s in range(5):
            w, h, pix = br.pad_pixels(p, s)
            want[syms['pad8_ids'][p][s]] = struct.pack(f'<{w * h}H', *pix)
    for p, art in enumerate(bm.PAD_ART):
        for s, a in enumerate(art + (art[0] + 2,)):
            want[syms['BM_PAD_IDS'][p][s]] = bm.compose_pad(mk2, a, bm.PAD_CONN[p])[2]
    # the labels with the page button: the stock label's pixels on top, transparent below but the button at (PAGE_X, PAGE_Y)
    PX_, PY_ = syms['PAGE_XY']
    tw, th, tpx = bm.compose_toggle(mk2, stock, bm.TOGGLE_ART[2], round_from=bm.TOGGLE_ART[0])
    TOG = (tw, th, list(struct.unpack(f'<{tw * th}H', tpx)))
    for k, (n, iid) in enumerate(zip(syms['PAGE_NODES'], syms['LABEL_IMGS'])):
        lw, lh, lpx = bm.image(stock, bm.IMGDIR_700, iid)
        r, t = bm.perform_nodes(out)[n]
        lx, ly, cur = struct.unpack_from('<hhH', out, r - B + 8)
        check(t == 1 and cur == iid and (lx, ly) == struct.unpack_from('<hh', stock, r - B + 8), f"node {n}: the stock label {iid:#x} at ({lx}, {ly}), untouched")
        for page in (1, 2):
            w, h, bpx = range_art.page_button(stock, TOG, page)
            pid = PAGE_IDS[2 * k + page - 1]
            rec = c.call(bm.LOOKUP_FN, [pid], max_steps=400000)
            H = PY_ - ly + h
            check(rec and c.read(rec + 4, 2) == lw and c.read(rec + 6, 2) == H, f"label {n} + page button {page}: id {pid} record {lw}x{H}")
            pix = list(struct.unpack(f'<{lw * lh}H', lpx)) + [range_art.KEY] * (lw * (H - lh))
            for yy in range(h):
                for xx in range(w):
                    if bpx[yy * w + xx] != range_art.KEY:
                        pix[(PY_ - ly + yy) * lw + PX_ - lx + xx] = bpx[yy * w + xx]
            want[pid] = struct.pack(f'<{lw * H}H', *pix)
        # (BJR_GATE builds) the same label with the GATE button (off / on) in the page button's place
        for on in ((0, 1) if GATE else ()):
            w, h, bpx = range_art.gate_button(stock, TOG, on)
            gid = syms['gate_ids'][2 * k + on]
            H = PY_ - ly + h
            pix = list(struct.unpack(f'<{lw * lh}H', lpx)) + [range_art.KEY] * (lw * (H - lh))
            for yy in range(h):
                for xx in range(w):
                    if bpx[yy * w + xx] != range_art.KEY:
                        pix[(PY_ - ly + yy) * lw + PX_ - lx + xx] = bpx[yy * w + xx]
            want[gid] = struct.pack(f'<{lw * H}H', *pix)
    seq = list(range(CMAX_M, CMAX_R)) + [FIRST_M + 7, CMAX_M + 7, CMAX_M + 7, FIRST_M + 7, FIRST_M + 7, CMAX_R - 1]
    bad, late, nslot = [], [], []
    for iid in seq:
        c.writes.clear(); c.cacheops.clear(); c.steps = 0
        rec = c.call(bm.LOOKUP_FN, [iid], max_steps=400000)
        px = want[iid]
        data = bm.IMGDIR_700 + c.peek32(rec + 32)              # the record says where the pixels are (its stage's slot)
        got = b''.join(struct.pack('<I', c.peek32(data + 4 * k)) for k in range(len(px) // 4))   # RAM beyond the image: peek
        if not ((CMAX_M <= iid < CMAX_R and data == SLOT) or (iid < CMAX_M and data == SLOT_M)) or got != px:
            bad.append(iid)
        wr = [x for x in c.writes if in_slot(x[0])]
        nslot.append(len(wr))
        if wr:
            last_wr, purged = {}, {}
            for i, (a, n, v) in enumerate(c.writes):
                if in_slot(a):
                    last_wr[a & ~31] = i
            for kind, a, i in c.cacheops:
                if kind == 'ocbp':
                    purged[a & ~31] = i
            syn = [i for kind, a, i in c.cacheops if kind == 'synco']
            i_last = max(i for i, (a, n, v) in enumerate(c.writes) if a == LAST)
            if any(purged.get(l, -1) <= i for l, i in last_wr.items()) or not syn or \
                    not max(purged.values()) <= syn[-1] <= i_last:
                late.append(iid)
    n_r = CMAX_R - CMAX_M
    check(not bad, f"the 30 page-2 pads + 4 label/page images{' + 4 label/GATE images' if GATE else ''} unpack to their art, build_mod's pads around them to theirs"
                   f"{'' if not bad else ' bad ' + str(bad[:6])}")
    check(nslot[-4] == 0 and nslot[-2] == 0 and min(nslot[:n_r] + [nslot[-6], nslot[-5], nslot[-3]]) > 100,
          f"the same id again unpacks nothing, another id (either stage) unpacks: {nslot[n_r:]}")
    check(not late, f"every unpack purges its lines after their last write, then synco, before LAST"
                    f"{'' if not late else ' late ' + str(late[:4])}")
    check(syms['LZ_R'] < syms['RAW_R'] // 10, f"stored as deltas: {syms['RAW_R']} B as {syms['LZ_R']} B")
    check(syms['cur'] <= syms['AREA_END'], f"the stage fits its area: {syms['cur'] - syms['AREA']} of {syms['AREA_END'] - syms['AREA']} B")

    # ---- the page table: {node, stock image, page 1 image, page 2 image} per label node
    tab = [struct.unpack_from('<HHHH', out, syms['PAGE_TAB'] - B + 8 * k) for k in range(len(syms['PAGE_NODES']))]
    check(tab == [(n, iid, PAGE_IDS[2 * k], PAGE_IDS[2 * k + 1]) for k, (n, iid) in enumerate(zip(syms['PAGE_NODES'], syms['LABEL_IMGS']))],
          f"the page table: {tab}")
    if GATE:
        GIDS = syms['gate_ids']
        gtab = [struct.unpack_from('<HH', out, syms['GATE_TAB'] - B + 4 * k) for k in range(len(syms['PAGE_NODES']))]
        check(gtab == [(GIDS[2 * k], GIDS[2 * k + 1]) for k in range(len(syms['PAGE_NODES']))] and
              GIDS == [CMAX_M + 34 + k for k in range(4)] and CMAX_R == CMAX_M + 38, f"the GATE table: {gtab}, ids {GIDS}")
        check([u32(syms[k]) for k in ('VAR_GATE', 'GATE_ENG', 'G_STATE', 'G_SLOT')] == [0, 0, 0, 0] and
              len({syms[k] for k in ('VAR_GATE', 'GATE_ENG', 'G_STATE', 'G_SLOT')}) == 4 and
              all(syms['AREA'] <= syms[k] < syms['cur'] for k in ('VAR_GATE', 'GATE_ENG', 'G_STATE', 'G_SLOT')),
              "the gate words: 4 own words in the stage's area, all 0 as built (GATE off, no engine until stage 20)")
        _gin = open(sys.argv[1], 'rb').read()
        check(all(any(lo <= a < hi for lo, hi in br.GATE_CAVE) for a in syms['GATE_STREAMS']) and
              all(set(_gin[lo - B:hi - B]) == {0xff} for lo, hi in br.GATE_CAVE) and
              all(set(out[hi_u - B:hi - B]) <= {0xff} for (lo, hi), (lo_u, hi_u) in zip(br.GATE_CAVE, syms['GATE_CAVE_USED'])) and
              len(out) == syms['AREA_END'] - B,
              f"the GATE streams {[hex(a) for a in syms['GATE_STREAMS']]} in the cave runs {[(hex(a), hex(b)) for a, b in br.GATE_CAVE]} "
              f"(free in the input, used {[(hex(a), hex(b)) for a, b in syms['GATE_CAVE_USED']]}, the rest still 0xff)")
    else:
        check(CMAX_R == CMAX_M + 34 and 'VAR_GATE' not in syms, "no GATE (BJR_GATE unset): 34 images, no gate words")

    # ---- the refresh wrapper: the 36 pad children swap page 1 <-> 2, the label nodes get the page button in BEAT JUMP mode
    ROOT, POOL, POOLSZ = 0x0c800000, 0x0b1f8a48, 0x100000
    padswap = [struct.unpack_from('<HHH', out, syms['PADSWAP'] - B + 6 * i) for i in range(36)]
    lc = cpu()
    lc.call(0x08d290e6, [0, POOL, POOLSZ]); lc.call(0x08dfc96c, [ROOT])
    lc.call(0x08d29634, [ROOT], max_steps=50_000_000)
    tot = lc.read(ROOT + 0x34, 2); arr = lc.peek32(ROOT + 0x30)
    perf = next(o for o in (lc.peek32(arr + 4 * i) for i in range(tot))
                if o and lc.rb(o + 4) in (0x17, 0x18) and lc.read(o + 0x34, 2) == bm.PERF_COUNT)
    b1 = lc.peek32(perf + 0x30)
    img_of = lambda idx: lc.peek32(lc.peek32(b1 + 4 * idx) + 0x44)
    ui = syms['rg_ui']
    VAR_BJ, PAGE_NODES, LABEL_IMGS = syms['VAR_BJ'], syms['PAGE_NODES'], syms['LABEL_IMGS']
    lc.stubs[bm.REFRESH_FN] = lambda c: None                 # stock refresh needs live player state
    lc.poke32(bm.SCREEN_VAR, perf)
    check([img_of(n) for n in PAGE_NODES] == LABEL_IMGS, f"the label nodes built with the stock labels ({[hex(img_of(n)) for n in PAGE_NODES]})")
    for rng, bj, field in ((1, 1, 2), (0, 1, 1), (1, 0, 2), (0, 0, 1)):   # VAR_RANGE 1 -> img1 (field +4), 0 -> img0 (+2)
        lc.poke32(VAR, rng); lc.poke32(VAR_BJ, bj)
        lc.call(ui, [0x13f], max_steps=5_000_000)
        want = {e[0]: e[field] for e in padswap}             # field: 1=img0 (page 1), 2=img1 (page 2)
        got = {e[0]: img_of(e[0]) for e in padswap}
        check(got == want, f"page {rng + 1}: pad children images {'8/16/32' if rng else '1/2/4'} "
                            f"({sum(1 for k in want if got[k] != want[k])} mismatched)")
        want_pb = [PAGE_IDS[2 * k + rng] if bj else LABEL_IMGS[k] for k in range(len(PAGE_NODES))]
        check([img_of(n) for n in PAGE_NODES] == want_pb, f"page {rng + 1}, {'BEAT JUMP' if bj else 'HOT CUE'} mode: label nodes -> "
                                                           f"{'label + page button ' + str(rng + 1) if bj else 'the stock labels'} ({[img_of(n) for n in PAGE_NODES]})")
        check(lc.peek32(syms['JT_CUR']) == syms['MULT'][rng], f"page {rng + 1}: the jump table at x{lc.peek32(syms['JT_CUR'])}")
    # with the gate engine (GATE_ENG 1, stage 20's own8): HOT CUE mode shows GATE off / on, BEAT JUMP mode the page
    if GATE:
        for geng, gv, bj, rng in ((1, 0, 0, 0), (1, 1, 0, 1), (1, 1, 1, 0), (1, 0, 1, 1), (0, 1, 0, 0), (1, 0, 0, 1)):
            lc.poke32(syms['GATE_ENG'], geng); lc.poke32(syms['VAR_GATE'], gv); lc.poke32(VAR, rng); lc.poke32(VAR_BJ, bj)
            lc.call(ui, [0x13f], max_steps=5_000_000)
            want_pb = [(PAGE_IDS[2 * k + rng] if bj else syms['gate_ids'][2 * k + gv] if geng else LABEL_IMGS[k])
                       for k in range(len(PAGE_NODES))]
            check([img_of(n) for n in PAGE_NODES] == want_pb,
                  f"GATE_ENG {geng}, GATE {gv}, {'BEAT JUMP' if bj else 'HOT CUE'} mode, page {rng + 1}: label nodes -> {want_pb}")
        lc.poke32(syms['GATE_ENG'], 0); lc.poke32(syms['VAR_GATE'], 0); lc.poke32(VAR_BJ, 0)
        lc.call(ui, [0x13f], max_steps=5_000_000)
    # a pad child at page 2 really points at one of our new images
    first = padswap[0][0]
    lc.poke32(VAR, 1); lc.poke32(syms['RANGE_PREV'], 0); lc.call(ui, [0x13f], max_steps=5_000_000)
    check(CMAX_M <= img_of(first) < CMAX_M + 30, f"page 2: pad child {first} -> page-2 image {img_of(first)}")
    check(all(syms['pad8_ids'][p][s] == CMAX_M + 5 * p + s for p in range(6) for s in range(5)) and PAGE_IDS == [CMAX_M + 30 + k for k in range(4)],
          "ids: 30 pads then the 4 label / page images")

    # ---- the touch head: a tap on the page button (PERFORM, BEAT JUMP mode) flips the page and writes the record
    REGION, MODE, RAW = bm.REGION_VAR, br.MODE_VAR, 0x0b6c7a28
    TOUCH_PREV, REG_P = syms['TOUCH_PREV'], syms['REG_P']
    (PX, PY, PW, PH) = syms['PAGE_RECT']

    def touch(touching, x, y, mode=7, region=0x1e, bj=1, var=0):
        c = cpu()
        log = []
        c.stubs[TOUCH_PREV] = lambda cpu_: log.append((cpu_.r[4], cpu_.r[5], cpu_.r[6], cpu_.r[7]))
        c.stubs[br.REC_PACK] = lambda cpu_: log.append('pack')
        c.poke32(MODE, mode); c.poke32(REGION, region); c.poke32(VAR_BJ, bj); c.poke32(VAR, var)
        for i in range(8, 15): c.r[i] = 0x1000 + i
        c.call(syms['rg_touch'], args=(touching, x, y, RAW), max_steps=400)
        keep = all(c.r[i] == 0x1000 + i for i in range(8, 15))
        return log, c.peek32(REGION), c.peek32(VAR), keep

    check(u32(bm.TOUCH_LIT) == syms['rg_touch'], "touch head -> rg_touch")
    for x, y in ((PX, PY), (PX + PW - 1, PY + PH - 1), (PX + 30, PY + 20)):
        lg, rg, v, keep = touch(1, x, y)
        check(lg == ['pack'] and rg == REG_P and v == 1 and keep, f"tap ({x},{y}) page 1: region ours, page 2, the record written: {lg}")
    lg, rg, v, keep = touch(1, PX + 30, PY + 20, var=1)
    check(lg == ['pack'] and v == 0, "tap on page 2: page 1")
    for x, y, why in ((PX - 1, PY + 20, 'left of it'), (PX + PW, PY + 20, 'right of it'), (PX + 30, PY - 1, 'above'),
                      (PX + 30, PY + PH, 'below'), (150, 260, 'a beat jump pad'), (50, 262, 'the HOT CUE / BEAT JUMP toggle')):
        lg, rg, v, keep = touch(1, x, y)
        check(lg == [(1, x, y, RAW)] and rg == 0x1e and v == 0 and keep, f"{why} ({x},{y}): on to the previous handler")
    lg, rg, v, keep = touch(1, PX + 30, PY + 20, mode=1)
    check(lg == [(1, PX + 30, PY + 20, RAW)] and v == 0, "main screen: on")
    lg, rg, v, keep = touch(1, PX + 30, PY + 20, bj=0)
    check(lg == [(1, PX + 30, PY + 20, RAW)] and v == 0, "HOT CUE mode: on (no button)")
    lg, rg, v, keep = touch(1, PX + 30, PY + 20, region=REG_P, var=1)
    check(lg == [] and rg == REG_P and v == 1, "held on the button: swallowed, the page stays")
    lg, rg, v, keep = touch(1, 300, 300, region=0x21)
    check(lg == [(1, 300, 300, RAW)], "held on another region: on")
    lg, rg, v, keep = touch(0, PX + 30, PY + 20, region=REG_P)
    check(lg == [(0, PX + 30, PY + 20, RAW)] and v == 0, "the release: on (the stock resets the region)")

    # ---- the GATE button: with the gate engine (GATE_ENG 1) a tap on the page button's place in
    #      HOT CUE mode takes the region and toggles VAR_GATE (RAM only: no record written, the page kept); BEAT JUMP mode
    #      flips the page as without GATE (GATE kept); without the engine HOT CUE mode passes it on (above)
    if GATE:
        def gtouch(touching, x, y, mode=7, region=0x1e, bj=0, var=0, gate=0, geng=1):
            c = cpu()
            log = []
            c.stubs[TOUCH_PREV] = lambda cpu_: log.append((cpu_.r[4], cpu_.r[5], cpu_.r[6], cpu_.r[7]))
            c.stubs[br.REC_PACK] = lambda cpu_: log.append('pack')
            c.poke32(MODE, mode); c.poke32(REGION, region); c.poke32(VAR_BJ, bj); c.poke32(VAR, var)
            c.poke32(syms['VAR_GATE'], gate); c.poke32(syms['GATE_ENG'], geng)
            for i in range(8, 15): c.r[i] = 0x1000 + i
            c.call(syms['rg_touch'], args=(touching, x, y, RAW), max_steps=400)
            keep = all(c.r[i] == 0x1000 + i for i in range(8, 15))
            return log, c.peek32(REGION), c.peek32(VAR), c.peek32(syms['VAR_GATE']), keep
        for x, y in ((PX, PY), (PX + PW - 1, PY + PH - 1), (PX + 30, PY + 20)):
            for g0 in (0, 1):
                lg, rg, v, g, keep = gtouch(1, x, y, gate=g0, var=g0)
                check(lg == ['pack'] and rg == REG_P and v == g0 and g == 1 - g0 and keep,
                      f"HOT CUE mode tap ({x},{y}), GATE {g0}: region ours, GATE {1 - g0}, page kept, the record packed: {lg}")
        for x, y, why in ((PX - 1, PY + 20, 'left of it'), (PX + PW, PY + 20, 'right of it'), (PX + 30, PY - 1, 'above'),
                          (PX + 30, PY + PH, 'below'), (150, 260, 'a hot cue pad'), (50, 262, 'the HOT CUE / BEAT JUMP toggle')):
            lg, rg, v, g, keep = gtouch(1, x, y)
            check(lg == [(1, x, y, RAW)] and rg == 0x1e and g == 0 and keep, f"HOT CUE mode {why} ({x},{y}): on, GATE kept")
        lg, rg, v, g, keep = gtouch(1, PX + 30, PY + 20, mode=1)
        check(lg == [(1, PX + 30, PY + 20, RAW)] and g == 0, "GATE: the main screen: on, GATE kept")
        lg, rg, v, g, keep = gtouch(1, PX + 30, PY + 20, geng=0)
        check(lg == [(1, PX + 30, PY + 20, RAW)] and g == 0, "GATE: HOT CUE mode without the engine: on (no button)")
        lg, rg, v, g, keep = gtouch(1, PX + 30, PY + 20, bj=1, gate=1)
        check(lg == ['pack'] and rg == REG_P and v == 1 and g == 1 and keep, "GATE on, BEAT JUMP mode: the page flips, GATE kept")
        lg, rg, v, g, keep = gtouch(1, PX + 30, PY + 20, region=REG_P, gate=1)
        check(lg == [] and rg == REG_P and g == 1, "GATE: held on the button: swallowed, no second toggle")
        lg, rg, v, g, keep = gtouch(0, PX + 30, PY + 20, region=REG_P, gate=1)
        check(lg == [(0, PX + 30, PY + 20, RAW)] and g == 1, "GATE: the release: on, GATE kept")

    # ---- PART 3: the jump distance. The engine's table pool word points at our copy; refresh_jtab(r4) scales the 6
    #      beat counts by the multiplier given when it differs from the one held (JT_CUR; the count *piVar4 is passed
    #      straight to the jump fn).
    JTAB, JROM = syms['JTAB'], syms['JTAB_ROM']
    check(struct.unpack_from('<I', out, syms['JTAB_POOL'] - B)[0] == (0xa0000000 | JTAB),
          "beat-jump table pool word -> our copy")
    orig = [(struct.unpack_from('<I', out, JROM - B + i * 8)[0],
             struct.unpack_from('<I', out, JROM - B + i * 8 + 4)[0]) for i in range(8)]
    init = [(struct.unpack_from('<I', out, JTAB - B + i * 8)[0],
             struct.unpack_from('<I', out, JTAB - B + i * 8 + 4)[0]) for i in range(8)]
    check(init == orig and u32(syms['JT_CUR']) == 1, "our table starts as a copy of the stock table (x1)")
    check([o[0] for o in orig[1:7]] == [1, 2, 4, 1, 2, 4] or sorted(o[0] for o in orig[1:7]) == [1, 1, 2, 2, 4, 4],
          f"the stock counts are 1 / 2 / 4: {[o[0] for o in orig[1:7]]}")
    cc = cpu()
    for mult in (2, 16, 1, 16, 2):
        cc.call(syms['refresh_jtab'], [mult])
        got = [(cc.peek32(JTAB + i * 8), cc.peek32(JTAB + i * 8 + 4)) for i in range(1, 7)]
        want = [(orig[i][0] * mult, orig[i][1]) for i in range(1, 7)]
        check(got == want and cc.peek32(syms['JT_CUR']) == mult,
              f"refresh_jtab({mult}): counts {[g[0] for g in got]} (want {[w[0] for w in want]}), dirs kept")
    cc.writes.clear()
    cc.call(syms['refresh_jtab'], [2])
    check(not [w for w in cc.writes if JTAB <= (w[0] & 0x1fffffff) < JTAB + 0x40], "refresh_jtab(2) again: no table writes")

print("RESULT:", "RANGE OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
