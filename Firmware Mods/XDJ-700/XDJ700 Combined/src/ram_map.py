#!/usr/bin/env python3
"""ram_map.py <variant> [--build <dir>] [--report] [--markdown <out.md>] [--readme <README.md>]

One RAM map for a Combined variant, built from the stages' syms (the colour stages export theirs too),
make.sh's exported RAM settings (HOTCUE_CLONE_*, RGB_RGBBUF, FILTER_RAM_END: already classified in check_env.py) and the
route B symbols.  Region kinds:
  runtime    buffers in the RAM above the image (base, maximum end with the copy caps, owner)
  boot-only  the dsp variants' DSP program above the image: read once by the start-up uploader, then cleared; it may
             time-share with the LINK RGB buffer, but must end below the colour clones
  dead-ram   route B's RAM inside the dead 700 DJcont core (s20 ram / own8 / greg / carry / grid cache)
  dead       reserved RAM of a dead stage (s08's .2EX page)
  pool       a block a stage takes from an OS / edbmalloc pool at run time: no fixed address (the pool's
             arena lies above BSS); the row is the pool OBJECT, the name says what is taken and where its address is kept.
             Not part of the window checks; s09's C2 block also needs its state word C2_STATE (a runtime row) and the C1
             rows it replaces kept reserved (the fallback when c2_init cannot take the block)
Checks: runtime regions pairwise disjoint, above the image proper (and FILTER_RAM_END / KS_LIMIT where they apply) and
below 0x09600000 (BSS); the boot-only program below the clones; dead-ram regions inside the dead core and disjoint;
every number in any stage's syms that lands in the RAM above the image proper (or in the dead core's RAM block) is inside
a region - a new RAM symbol fails with 'classify' until it gets a region here (or a reviewed entry in RAM_IGNORE).
--markdown writes the table (docs/RAM_MAP_<variant>.md).
--readme   also checks that README.md's copy of the table (under its '**<variant>**' line) is the
           generated one: a pasted table cannot drift unnoticed."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import owners
from owners import B

BSS = 0x09600000
EDB_POOL = 0x0a4fbae4         # the DB server's edbmalloc pool object (Colored Waveforms linklayout.EDB_POOL)
# syms values that are not RAM addresses although they land in the window (reviewed): stage -> key paths
RAM_IGNORE = {}     # (none today: the image-end markers END / img_end / KS_END equal the image end, which is not in the window)
SKIP_KEYS = {'labels', 'labels2', 'labels3', 'labels_grey', 'fn', 'spans', 'xref', 'hc4_syms'}   # code labels / MK2 maps / paths


def regions(ctx):
    """[(lo, hi, owner, kind, name)]"""
    S = ctx.sy
    R = []
    add = lambda lo, hi, own, kind, name: R.append((lo, hi, own, kind, name))
    env = lambda k, d: int(os.environ.get(k, d), 0)
    clone = (env('HOTCUE_CLONE_BASE', '0x093c0000'), env('HOTCUE_CLONE_END', '0x09400000'))
    add(clone[0], clone[1], 's01', 'runtime', 'HOT CUE colour clones (HOTCUE_CLONE_BASE..END)')
    if S('s03b'):
        add(S('s03b')['SLOT'], S('s03b')['SLOT'] + S('s03b')['SLOT_SZ'], 's03b', 'runtime', 'BEAT JUMP page 2 unpack slot')
    if S('s03c'):
        s = S('s03c')
        add(s['SLOT_A'], s['SLOT_A'] + s['SLOT_A_SZ'], 's03c', 'runtime', 'Beat Jump arrows unpack slot')
        add(s['LN_SLOT'], s['LN_SLOT'] + s['LN_SZ'], 's03c', 'runtime', 'right CUE/LOOP CALL arrow + connector line (LN_SLOT)')
    s = S('s04')
    c2 = bool(S('s09').get('C2'))       # with C2OK the copies and the detail slot live in the pool block
    c1fb = ' - C1 layout / C2 fallback' if c2 else ''
    add(s['BUF5'], s['BUF5'] + s['ROOM5'], 's04', 'runtime', 'RGB PWV5 copy (BUF5 + ROOM5)' + c1fb)
    add(s['BUF7'], s['BUF7'] + s['ROOM7'], 's04', 'runtime', 'RGB PWV7 copy (BUF7 + ROOM7)' + c1fb)
    s = S('s06')
    if s:
        add(s['SCRATCH'], s['SCRATCH_END'], 's06', 'runtime', 'overview scratch + staging (STAGE %#x + %d)' % (s['STAGE'], s['STAGE_LEN']))
        add(s['OTAB'], s['OTAB'] + s['OTAB_LEN'], 's06', 'runtime', 'overview table (600 x 6)')
        add(s['BTAB6'], s['BTAB6'] + s['BTAB6_LEN'], 's06', 'runtime', '3Band overview table (600 x 3)')
    s = S('s08')
    if s:
        add(s['PATH_2EX'], s['RAM_END'], 's08', 'dead', '.2EX self-loader words (dead stage, reserved)')
    s = S('s09')
    if s.get('RGBBUF'):
        if s.get('C1'):
            # (LINK_C1) PWV7 shares the PWV5 slot (inside RGBBUF, cap PWV7_CAP); PWV6 alone at
            # PWV6_SLOT; the old PWV7 slot BUF2EX..PWV6_SLOT is s04's PWV7 copy room (its BUF7 + ROOM7 row above)
            add(s['RGBBUF'], s['RGBBUF'] + s['RGBBUF_CAP'], 's09', 'runtime', 'LINK detail + RGB overview buffer (PWV5 or PWV7 + PWV4 caps)'
                + (' - the detail part C1 layout / C2 fallback; PWV4 in both' if s.get('C2') else ''))
            add(s['PWV6_SLOT'], s['PWV6_SLOT'] + s['PWV6_CAP'], 's09', 'runtime', 'LINK 3Band overview slot (PWV6 cap)')
        else:
            add(s['RGBBUF'], s['RGBBUF'] + s['RGBBUF_CAP'], 's09', 'runtime', 'LINK RGB buffer (PWV5 + PWV4 caps)')
            add(s['BUF2EX'], s['BUF2EX'] + s['BUF2EX_CAP'], 's09', 'runtime', 'LINK 3-band buffer BUF2EX (PWV7 + PWV6 caps)')
        add(s['SCR'], s['SCR2'] + s['SCR2_LEN'], 's09', 'runtime', 'LINK fetch locals SCR / SCR2')
        add(s['MYLIST'], s['MYLIST'] + s['MYLIST_LEN'], 's09', 'runtime', 'tag list MYLIST / MYGEN / MYOWNER')
        if s.get('C2'):
            # (C2-lite) c2_init's state word in MYLIST's free tail: 'C2OK' or 'C1'|reason, the block, (the
            # readout's low-water: a test build only), the tag guard's hits; and the pool block itself (no fixed address)
            add(s['C2_STATE'], s['C2_STATE_END'], 's09', 'runtime', "C2_STATE: c2_init's state ('C2OK' / 'C1'+reason), block, -, guard hits")
            add(EDB_POOL, EDB_POOL + 0x24, 's09', 'pool',
                'edbmalloc pool object: c2_init takes ONE %#x block from its arena at boot (C2: detail slot + PWV5 / PWV7 '
                'renderer copies), the address in C2_STATE+4; C1 rows above = the fallback' % s['C2_BLOCK'])
    s = S('s10')
    add(s['CANV'], s['CANV'] + 4 * s['CSZ'], 's10', 'runtime', 'phase meter canvases (4 x 216 x 20)')
    add(s['PMS'], s['PMS'] + 0x10, 's10', 'runtime', 'phase meter state PMS')
    s = S('s14')
    if s.get('LOWPIX'):
        # MARKERS_LOWROW: the overview's lower-row box images, painted at run time (P2 + ocbi + synco)
        add(s['LOWPIX'], s['LOWPIX_END'], 's14', 'runtime', 'MK2 markers: lower overview row box images (8 x 16 x 10 RGB565)')
    if s.get('MK2CUES'):                 # MARKERS_MK2CUES: the upper box images moved to RAM + the MK2 cue images
        add(s['BOXPIX_RAM'], s['BOXPIX_RAM_END'], 's14', 'runtime', 'MK2 markers: upper overview row box images (8 x 16 x 10 RGB565, T5-12j)')
        add(s['CUEPIX'], s['CUEPIX_END'], 's14', 'runtime', 'MK2 markers: MK2 memory cue / cue point images (painted once, T5-12j)')
    s = S('wd19')
    if s:
        # the wide detail waveform's three 5-row marker strips (A / B main, P PERFORM; 0x430 a row):
        # the stock strips' place is the wider canvases' (main canvas 0x0c0a6e0c..0x0c0cc4dc, stock RAM)
        add(s['STRIPS'][0], s['STRIPS'][1], 'wd19', 'runtime', 'wide detail: marker strips A / B / P (3 x 5 rows x 0x430, T6-11)')
    # (s16, the one MY SETTINGS engine, keeps its state ME in its own page: no RAM row)
    if ctx.has('s20'):
        s = S('s20')
        L = S('s25').get('lldsp') if ctx.has('s25') else None
        if L:
            # (dspcpu: FLAC / ALAC on the 700's DSP) stage 25 appends the lossless module (written to DSP SDRAM
            # 0xc1f40000 by ll_up during the start-up's upload) and ll_up after the DSP program: boot-only like it, the
            # failsafe's / dsp_up's clear (L_dhi) reaches ll_up's end (checked below)
            add(s['dsp_base'], S('s24')['end'], 's20/s21', 'boot-only', 'DSP program for the start-up upload (port8)')
            add(L['image_end_before'], L['up_end'], 's25', 'boot-only',
                'DSP lossless module (%d B -> DSP SDRAM 0xc1f40000) + ll_up, written during the start-up upload' % L['module_len'])
        else:
            add(s['dsp_base'], S(ctx.names[-1])['end'], 's20/s21', 'boot-only', 'DSP program for the start-up upload (port8)')
        add(s['ram_base'], s['ram_end'], 's20', 'dead-ram', 'route B RAM block (MK2 context, own8, greg, carry)')
        # MK2CORE_SLOT9's parts of that block, listed on their own (inside it, so the dead-ram
        # check covers them): T9 = the live 9-slot renew table (MK2 0x0c7a4614; the copied walk / handler, LEAD2, rn9's
        # publish), its zero pad (the walk's 10th-entry over-read), rn9's vars / work area / staging copy (the block's end)
        s9 = s.get('slot9') or {}
        if s9.get('on'):
            add(s9['t9'], s9['t9'] + 9 * 0x18, 's20', 'dead-ram', 'slot9 T9: the 9-slot renew table (MK2 0x0c7a4614)')
            add(s9['pad'][0], s9['pad'][1], 's20', 'dead-ram', 'slot9 T9 pad: reserved zero (the copied walk reads 10 entries)')
            r = s9['rn9']
            add(r['base'], r['base'] + r['size'], 's20', 'dead-ram', 'slot9 RN9: vars, work area, staging T9 (rn9_w1..5)')
        # MK2CORE_LIST8: the GUI deck-slot list moved out of the 700's 3-entry area into the block's
        # end (after RN9): G = the current-loop record + the 8-entry list, F = the frame builder's packed copy of it
        l8 = s.get('list8') or {}
        if l8.get('on'):
            add(l8['G'], l8['G'] + l8['g_size'], 's20', 'dead-ram',
                'list8 G: the GUI current-loop record + 8-entry deck-slot list (MK2 0x0e31f4ac packing)')
            add(l8['F'], l8['F'] + l8['f_size'], 's20', 'dead-ram',
                'list8 F: the packed frame copy (current record, list, memory cue list, hot cue list)')
        # PTN5: the byte the MK2 TxDsp servicer's PNDR bit-5 writes go to (the block's end)
        if s.get('ptn5') is not None:
            add(s['ptn5'], s['ptn5'] + 16, 's20', 'dead-ram',
                'ptn5: PNDR bit-5 dummy byte (MK2 TxDsp servicer, fw.PTN5_POOLS; the pin stays stock LOW)')
        # (dspcpu: MK2CORE_FLAC / MK2CORE_ALAC) the copied MK2 FLAC code's private statics (manual.PRIVATE_FLAC)
        # and the heap words {break, end} of flac_sbrk, at the block's end after ptn5; the heap itself is the tail of the OS
        # pool block (pool row below)
        fl = s.get('flac') or {}
        if fl:
            for mk2lo, mk2hi, at in fl['private']:
                add(at, at + mk2hi - mk2lo, 's20', 'dead-ram', 'MK2 FLAC statics %#x..%#x (PRIVATE_FLAC)' % (mk2lo, mk2hi))
            add(fl['heap_words'], fl['heap_words'] + 16, 's20', 'dead-ram', 'MK2 FLAC heap words {break, end} (flac_sbrk)')
        mp = s.get('mp4') or {}
        if mp.get('pool'):
            # the OS fixed memory pool block init_shim takes at boot (acre_mpf id 0: the kernel's free memory; no fixed
            # address): the row is the word that keeps its address (inside the route B RAM block)
            add(mp['pool'], mp['pool'] + 4, 's20', 'pool',
                'OS fixed memory pool block (acre_mpf / get_mpf at boot, %#x B: MP4 area %#x%s%s); its address in this word'
                % (fl.get('block', mp['blk']) if fl else (mp['blk'] + ((s['grid_sz'] + 15) & ~15 if s.get('grid_pool') else 0)), mp['blk'],
                   ' + grid buffer 1' if s.get('grid_pool') else '',
                   ' + MK2 FLAC heap %#x at +%#x' % (fl['heap_size'], fl['heap_off']) if fl else ''))
        from _tools import mk2core
        mk2core()
        import own8 as O8
        add(O8.NEWREC, O8.NEWREC + O8.NREC * O8.NEWSZ, 's20', 'runtime', 'own8 P8 record cache NEWREC (20 x 0x7d8)')
    if ctx.has('s26'):
        # PHASE METER STACKED: the module (code + its state, zero in the file) and its reserve,
        # in the image file's zero gap between Key Shift's area and the pinned DSP program (dspcpu); in full
        # the same place, the file extended with zeros to ST_MAX by stage 26 (PADDED; the image proper = its input's end)
        st = S('s26')['stacked']
        add(st['ST_BASE'], st['ST_MAX'], 's26', 'runtime', 'PHASE METER STACKED module: code + state + reserve (T6-12, '
            'loaded with the image; KS_LIMIT .. ' + ('FILTER_RAM_END' if st.get('PADDED') else 'below the DSP program') + ')')
    return R


def image_end(ctx):
    if ctx.has('s24'):
        return ctx.sy('s24')['KS_END']
    if ctx.has('s26') and ctx.sy('s26')['stacked'].get('PADDED'):
        # (full) stage 26 extended the file with zeros to ST_MAX for its module: the image proper is its
        # input's end (s19c's); the module itself is the s26 runtime row (checked below)
        st = ctx.sy('s26')['stacked']
        assert st['IN_END'] == B + len(ctx.datas[-2]) and B + len(ctx.datas[-1]) == st['ST_MAX'], 's26 PADDED: IN_END / ST_MAX'
        return st['IN_END']
    return B + len(ctx.datas[-1])


def check(ctx):
    out, fails = [], 0

    def chk(c, m):
        nonlocal fails
        fails += not c
        out.append(('  ok   ' if c else '  FAIL ') + m)
    R = regions(ctx)
    iend = image_end(ctx)
    run = sorted((lo, hi, o, n) for lo, hi, o, k, n in R if k in ('runtime', 'dead'))
    for i in range(len(run)):
        for j in range(i + 1, len(run)):
            a, b = run[i], run[j]
            if a[0] < b[1] and b[0] < a[1]:
                chk(False, f"RAM regions overlap: {a[3]} ({a[2]}) {a[0]:#x}..{a[1]:#x} and {b[3]} ({b[2]}) {b[0]:#x}..{b[1]:#x}")
    chk(True, f"{len(run)} runtime regions pairwise disjoint")
    low = [r for r in run if r[0] < iend or r[1] > BSS]
    chk(not low, f"runtime regions above the image proper {iend:#x} and below BSS {BSS:#x} {[(hex(r[0]), r[3]) for r in low]}")
    fl = int(os.environ.get('FILTER_RAM_END', '0x09300000'), 0)
    ks = 0x092f4000
    chk(iend <= fl, f"the image proper ends {iend:#x} below FILTER_RAM_END {fl:#x} (the LINK RGB buffer starts there)")
    # LINK_C1: s04 and s09 built with the same layout (the room reaching the PWV6 slot needs PWV7 out
    # of BUF2EX; the region overlap check alone misses s04 LINK_C1=0 + s09 LINK_C1), PWV7 inside RGBBUF before the PWV4 slot
    s4, s9 = ctx.sy('s04'), ctx.sy('s09')
    if s9.get('C1'):
        chk(s4.get('C1') == 1 and s4.get('ROOM7_TOP') == s9['PWV6_SLOT'] and s4['BUF7'] + s4['ROOM7'] == s9['PWV6_SLOT'] and
            s9['PWV7_SLOT'] == s9['RGBBUF'] and s9['PWV7_CAP'] <= s9['PWV4_SLOT'] - s9['RGBBUF'] and s4['ROOM7'] >= s9['PWV7_CAP'],
            f"LINK_C1: PWV7 in RGBBUF {s9['PWV7_SLOT']:#x} (cap {s9['PWV7_CAP']:#x}, PWV4 at {s9['PWV4_SLOT']:#x}), s04's PWV7 room "
            f"{s4['BUF7']:#x}+{s4['ROOM7']:#x} up to the PWV6 slot {s9['PWV6_SLOT']:#x}, s04 C1={s4.get('C1')}")
    else:
        chk(not s4.get('C1'), f"LINK layout: s04 C1={s4.get('C1')} with s09's own PWV7 slot (LINK_C1=0)")
    # C2-lite: the block size, its state word in MYLIST's free tail (after the list, within 0x100), the
    # C1 rows kept (the fallback), s04 built with C2's TAG_MAX
    if s9.get('C2'):
        ok = (s9['C2_BLOCK'] == 0x420000 and s9['MYLIST'] + s9['MYLIST_LEN'] <= s9['C2_STATE'] < s9['C2_STATE_END'] <=
              s9['MYLIST'] + 0x100 and s9['C2_STATE_END'] - s9['C2_STATE'] == 0x30 and not s9.get('C2_READOUT'))
        chk(ok, f"LINK_C2: block {s9['C2_BLOCK']:#x} from the edbmalloc pool {EDB_POOL:#x} at boot, C2_STATE "
            f"{s9['C2_STATE']:#x}..{s9['C2_STATE_END']:#x} in MYLIST's free tail, the C1 slot / copies kept as the fallback, "
            f"no readout (C2_READOUT {s9.get('C2_READOUT')})")
    # the last image-area stage before stage 19c / 20: BPM with two decimals (its area after Key Shift's GUI stage)
    last = 'bp19' if ctx.has('bp19') else 'ks19b'
    kse = ctx.sy(last).get('END')
    chk(kse is not None and kse <= ks, f"{last}'s area ends {kse:#x} below KS_LIMIT {ks:#x}")
    if ctx.has('s26'):
        st = ctx.sy('s26')['stacked']
        if ctx.has('s20'):
            chk(ks <= st['ST_BASE'] < st['ST_END'] <= st['ST_MAX'] <= ctx.sy('s20')['dsp_base'],
                f"PHASE METER STACKED module {st['ST_BASE']:#x}..{st['ST_END']:#x} (reserve to {st['ST_MAX']:#x}) from KS_LIMIT "
                f"{ks:#x}, below the DSP program {ctx.sy('s20')['dsp_base']:#x}")
        else:
            # (full) no DSP program above the image: the module after the image proper (s19c's end) in the
            # zero extension the file ends with, below FILTER_RAM_END (the LINK RGB buffer)
            fin = ctx.datas[-1]
            chk(st.get('PADDED') and iend <= ks <= st['ST_BASE'] < st['ST_END'] <= st['ST_MAX'] == B + len(fin) <= fl and
                not any(fin[iend - B:st['ST_BASE'] - B]) and not any(fin[st['ST_END'] - B:]),
                f"PHASE METER STACKED module {st['ST_BASE']:#x}..{st['ST_END']:#x} (reserve to {st['ST_MAX']:#x}) from KS_LIMIT "
                f"{ks:#x} after the image proper {iend:#x}, the file's zero extension to its end {B + len(fin):#x}, below "
                f"FILTER_RAM_END {fl:#x}")
    boot = [(lo, hi, n) for lo, hi, o, k, n in R if k == 'boot-only']
    clone = [r for r in R if r[4].startswith('HOT CUE colour clones')][0]
    for lo, hi, n in boot:
        chk(hi <= clone[0], f"{n} {lo:#x}..{hi:#x} ends below the colour clones {clone[0]:#x} (cleared after the upload)")
    # (dspcpu: the DSP lossless module) the boot-only rows end exactly at the app's end, and dsp_up's clear
    # (L_dhi, the failsafe's target) reaches it: nothing of the module / ll_up stays in the RAM the LINK buffer and the
    # colour clones use after the start-up
    L = ctx.sy('s25').get('lldsp') if ctx.has('s25') else None
    if L:
        import struct
        fin = ctx.datas[-1]
        dhi = struct.unpack_from('<I', fin, L['dhi'] - B)[0]
        bend = max(hi for lo, hi, n in boot)
        ok = (bend == L['up_end'] == B + len(fin) and dhi == 0xa0000000 | L['up_end'] and
              L['image_end_before'] == ctx.sy('s24')['end'] and L['module_at'] >= L['image_end_before'])
        chk(ok, f"boot-only rows end {bend:#x} = ll_up's end {L['up_end']:#x} = the app's end {B + len(fin):#x}; dsp_up "
            f"clears to {dhi:#x} (L_dhi {L['dhi']:#x}); the module at {L['module_at']:#x} after the DSP program's end "
            f"{L['image_end_before']:#x} (s24 end {ctx.sy('s24')['end']:#x})")
        fl = ctx.sy('s20').get('flac') or {}
        g = (ctx.sy('s20')['grid_sz'] + 15) & ~15
        ok = bool(fl) and fl['block'] == ctx.sy('s20')['mp4']['blk'] + g + fl['heap_size'] and fl['heap_off'] == ctx.sy('s20')['mp4']['blk'] + g
        chk(ok, f"MK2 FLAC heap: the OS pool block {fl.get('block', 0):#x} = MP4 area {ctx.sy('s20')['mp4']['blk']:#x} + grid "
            f"buffer 1 {g:#x} + heap {fl.get('heap_size', 0):#x} (at +{fl.get('heap_off', 0):#x})")
    dead = [(lo, hi, n) for lo, hi, o, k, n in R if k == 'dead-ram']
    for lo, hi, n in dead:
        chk(owners.CORE700[0] <= lo and hi <= owners.CORE700[1], f"{n} {lo:#x}..{hi:#x} inside the dead DJcont core")
    # every RAM-looking number in the syms is covered
    cover = [(lo, hi) for lo, hi, o, k, n in R]
    dead_lo, dead_hi = (ctx.sy('s20')['ram_base'], ctx.sy('s20')['ram_end']) if ctx.has('s20') else (0, 0)
    miss = []

    def walk(st, o, path):
        if isinstance(o, bool) or o is None:
            return
        if isinstance(o, int):
            if (iend < o < BSS) or (dead_lo <= o < dead_hi):
                if not any(lo <= o <= hi for lo, hi in cover) and path not in RAM_IGNORE.get(st, ()):
                    miss.append(f"{st}:{path}={o:#x}")
        elif isinstance(o, dict):
            for k, v in o.items():
                if k not in SKIP_KEYS:
                    walk(st, v, f"{path}.{k}" if path else str(k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(st, v, path)
    for st in ctx.names[1:]:
        walk(st, ctx.sy(st), '')
    chk(not miss, f"every RAM number in the stages' syms lies in a region ({len(ctx.names) - 1} syms files) "
        + (f"- not covered, classify: {sorted(set(miss))[:8]}" if miss else ''))
    return fails, out, R


def markdown(ctx, R):
    lines = [f"# RAM map: {ctx.variant}", '',
             f"Generated by `src/ram_map.py {ctx.variant} --markdown` (audit T4-1) from the stage syms of the last build. "
             f"Image proper ends at {image_end(ctx):#x}; BSS starts at {BSS:#x}.", '',
             '| from | to | size | owner | kind | what |', '|---|---|---|---|---|---|',
             f"| `{B:#010x}` | `{image_end(ctx):#010x}` | {image_end(ctx) - B:,} | stages | image | the app image proper (stage areas: check_owners.py) |"]
    for lo, hi, o, k, n in sorted(R):
        lines.append(f"| `{lo:#010x}` | `{hi:#010x}` | {hi - lo:,} | {o} | {k} | {n} |")
    run = sorted((lo, hi) for lo, hi, o, k, n in R if k in ('runtime', 'dead'))
    gaps, cur = [], image_end(ctx)
    for lo, hi in run:
        if lo > cur:
            gaps.append((cur, lo))
        cur = max(cur, hi)
    if cur < BSS:
        gaps.append((cur, BSS))
    lines += ['', 'Free gaps (runtime): ' + ', '.join(f"`{a:#x}..{b:#x}` ({b - a:,} B)" for a, b in gaps), '']
    return '\n'.join(lines), gaps


def readme_table(text, variant):
    """the table rows + the free-gap line under README.md's '**<variant>**' line (up to the next bold line / heading)"""
    out, on = [], False
    for l in text.split('\n'):
        if l.strip() == f'**{variant}**':
            on = True
            continue
        if on and (l.startswith('**') or l.startswith('#')):
            break
        if on and (l.startswith('| `') or l.startswith('Free gaps')):
            out.append(l)
    return out


def main():
    args = sys.argv[1:]
    variant = args[0]
    build = args[args.index('--build') + 1] if '--build' in args else None
    report = '--report' in args or not owners.ENFORCE.get(variant)
    ctx = owners.Ctx(variant, build)
    try:
        fails, out, R = check(ctx)
    except KeyError as e:
        # a stage's syms lack a key the map needs: a build older than the map (no8hc's stale s03c has
        # no LN_SLOT); fails an enforced variant, printed by a report-mode one
        print(f"[ram_map] {variant}: syms key {e} missing - a stale build of this variant (rebuild it)")
        print(f"RESULT ram_map {variant}: 0/1, syms key {e} missing" + (" (report mode: unverified)" if report else ''))
        return 0 if report else 1
    md, gaps = markdown(ctx, R)
    if '--markdown' in args:
        open(args[args.index('--markdown') + 1], 'w').write(md)
    if '--readme' in args and readme_table(open(args[args.index('--readme') + 1]).read(), variant):
        # the README's copy of this table (under its '**<variant>**' line) must be the generated one
        doc = readme_table(open(args[args.index('--readme') + 1]).read(), variant)
        gen = [l for l in md.split('\n') if l.startswith('| `') or l.startswith('Free gaps')]
        diff = [l for l in gen if l not in doc] + [l for l in doc if l not in gen]
        fails += bool(diff)
        out.append(('  ok   ' if not diff else '  FAIL ') + f"README.md's {variant} table equals the generated one "
                   f"({len(gen)} lines)" + (f" - stale lines (paste build/.../RAM_MAP_{variant}.md): "
                                             f"{[l[:60] for l in diff[:4]]}" if diff else ''))
    print(f"[ram_map] {variant}: {len(R)} regions" + (" - REPORT MODE" if report else ''))
    for l in out:
        print(l)
    print(f"RESULT ram_map {variant}: {len(out) - fails}/{len(out)}, {len(R)} regions, {len(gaps)} free gaps "
          f"({sum(b - a for a, b in gaps):,} B)" + (" (report mode: unverified)" if report else ''))
    return 0 if (report or not fails) else 1


if __name__ == '__main__':
    sys.exit(main())
