#!/usr/bin/env python3
"""test_owners.py [--build <dir>]: the build-wide checks on the current build plus planted mutants; every
mutant must FAIL its check with the expected message.  Runs on the full + dspcpu chains (in memory: no file is written).
  ownership (check_owners.run)  a  today's full and dspcpu chains pass
                                b  a 1-byte change by s20 in the Shortcut area -> 's20 ... over s17'
                                c  s15 writes the y field of the bar-icon node (0x08e3923e; s15 owns only its x halfword)
                                c7 s15 writes the neighbour pool word 0x08dc1528 (s15 owns only the title line
                                   drawer's icon getter pool word 0x08dc152c)
                                c8 s17 (dspcpu) rewrites s15's title icon pool word 0x08dc152c back to FUN_08db7ec4 -> over s15
                                c2 a stage writes into the LINK stage's claimed reserve 0x080fe200..0x080fe900: a later
                                   one (s10) -> over s09; an earlier one (s05) -> s09's claim covers s05's byte
                                c3 s21 truncated 0x100 below its end -> undeclared shrink; s22 shorter -> undeclared shrink
                                c4 an inherited syms key changed in s23 (code_base)
                                c5 s20's dead-core wipe of an extra planted s11 literal -> FEATURE LOSS, not declared
                                d  ks19b dropped from TOUCH_LIT's writer list
                                e  the s20-over-s11 CROSS entry removed -> QBV's dead converter fill (from SITE_TAB, s11 syms)
                                   over s11 not declared
                                f  FUN_08de5fca's old-context word rewired to another s20 label; an api word whose OLD value
                                   is outside every class
                                g  ks19b's screen-table copy words dropped from CHAIN
                                c6 s24 (dspcpu) / s19c (full) rewrite the unchanged 0xff byte inside s03's cave code
                                l1 / l2 (dspcpu DSP lossless) s25 changes the probe site's word (port8, outside its
                                   hooks / 13 sites) -> over s21; s25 changes a byte next to its uploader literal -> undeclared
                                r1..r4 owners.RUNTIME, s09's c2_init table: s20 writes the C2 value into
                                   J5_cap; s19c changes a table entry; s15f puts the stock memset back on tg_guard's word;
                                   the table one entry short of the pinned 13 / 10
                                r5..r7 owners.RUNTIME_WORDS, bp19's run-time switched words: s20 changes a touch word;
                                   a late stage changes a node record's x; a late stage puts the stock create function
                                   back on a bp19 create literal
  RAM map (ram_map.check)       BTAB6 back at 0x09590000; LN_SZ + 0x9200; LN_SLOT 0x09513000; the DSP program end past the
                                clones; an unknown RAM number in a syms file; (dspcpu DSP lossless) dsp_up's clear
                                end L_dhi back at the DSP program's end (the module + ll_up left in the LINK buffer); the
                                module's end past the clones; the FLAC heap size not the pool block's tail
  census (hook_census)          every SERVER_OK entry used; the LINK-hang patch (FUN_08c544a4, 13 callers, DBSA_Task); the
                                same patch at DBSA_Task's Ghidra-less entry 0x08bad374; a byte in the dead run 0x08d38524;
                                a word of ours pointing into the UNREFERENCED run 0x08d38512; FUN_08b9dc36 without its
                                reviewed entry, and listed OPEN; FUN_08de5fca folded into a class row; a Ghidra-less pool
                                word planted (0x08ba0768); FUN_08d2eaba's caller count changed in the table (full);
                                FUN_08c55bf4 (alac_len, DBSA_Task) without its reviewed entry
  relocation (reloc_scan)       one of our routines' pool words = 0x0ba201b0; a P8_IMM pair reverted; a P8_LITS base
                                back at 0x0ba201b0; the saved p8_nowave app (0x08dc7ca8); the MK2 residue (the final app passes; M1 a data word of ours into dead run A's copy; M2 A's
                                literal back at 0x0931df34 (residue + DEAD_LITS); M3 F's memcpy literal back at
                                0x095a6618 and M4 C's .bss literal back at 0x0b5df7b8 (DEAD_LITS: the ext / bss blind
                                spots); M5 a halfword in run D; M6 the live rts before run E head -> nop (fall-through on
                                the final app); M7 B16's log() literal back at 0x095a61de
                                (DEAD_EXT rule), M8 B14's .bss literal (RAM rule), M9 B14's .data literal (MD rule), each
                                + the general line; M10 the pin 0x0924cda0 "fixed" to the unsigned compare; M11 a gridfix
                                tail halfword back to the MK2's; M12 a P0 data word of ours into B16d; M13 a real bra into
                                B07; M14 a traced word read by untraced code in no run back at its MK2 value (the general
                                class); M15 B02's rodata literal back at its MK2 value; M16 a mova
                                planted in the gridfix stub pointing into its zeroed tail; M17 a traced MK2 instruction
                                turned into a mova into B07; M18 an even P3 data word of ours into B16a)
RESULT line last; exit 1 on any unexpected outcome."""
import sys, os, json, copy, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# the dspcpu chain is always the DSP lossless build (stage 25, MK2CORE_FLAC=1 MK2CORE_ALAC=1): the MK2
# core's fw tables (FLAC_COPY spans, FLAC_ZERO, the DEAD_EXT filter) follow that environment, as make.sh's reloc_scan
# call does (env $LLX); set here before fw / own8 / reloc_scan are imported
# --variant dspcpuflac: the same tests on the dspcpuflac chain (no s25 / s26, stage 20 without MK2CORE_FLAC /
# ALAC: the fw tables then as make.sh's reloc_scan call sees them, nothing set here); its chain also stands in for the
# full-chain cases (it has s01 .. ks19b; s24 where full has s19c) - full / dspcpu are not built in that tree
_a = sys.argv[1:]
DV = _a[_a.index('--variant') + 1] if '--variant' in _a else 'dspcpu'
assert DV in ('dspcpu', 'dspcpuflac'), DV
FULLV = 'full' if DV == 'dspcpu' else DV
LATE = 's19c' if FULLV == 'full' else 's24'      # the full chain's last stage before the final / its stand-in
LATE_DV = 's24'                                  # a late stage of the DV chain itself (dspcpu and dspcpuflac both have s24)
if DV == 'dspcpu':
    os.environ['MK2CORE_FLAC'] = '1'
    os.environ['MK2CORE_ALAC'] = '1'
import owners, check_owners, ram_map, hook_census
from owners import B
from _tools import ROOT, mk2core
mk2core()
import reloc_scan, own8

args = sys.argv[1:]
BUILD = args[args.index('--build') + 1] if '--build' in args else None
res = []


def expect(name, ok, detail=''):
    res.append(ok)
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '  -> ' + str(detail)[:400]))


def own(ctx, **kw):
    check_owners.total = check_owners.fails = 0
    check_owners.OUT = []
    check_owners.run(ctx, quiet_ok=True, **kw)
    return [l for l in check_owners.OUT if l.startswith('  FAIL')]


def plant(ctx, frm, addr, data, upto=None):
    """write data at addr into stage frm's image and every later one (up to stage upto, inclusive)"""
    i0 = ctx.names.index(frm)
    i1 = ctx.names.index(upto) if upto else len(ctx.names) - 1
    for i in range(i0, i1 + 1):
        d = bytearray(ctx.datas[i])
        d[addr - B:addr - B + len(data)] = data
        ctx.datas[i] = bytes(d)


def has(fails, *subs):
    return any(all(s in l for s in subs) for l in fails)


FULL, DSP = owners.Ctx(FULLV, BUILD), owners.Ctx(DV, BUILD)
print('[ownership]')
if FULLV != DV:
    f = own(FULL); expect('a  full chain passes (%d stages)' % (len(FULL.names) - 1), not f, f)
f = own(DSP); expect('a  %s chain passes (%d stages)' % (DV, len(DSP.names) - 1), not f, f)

c = owners.Ctx(DV, BUILD)
a = c.sy('s17')['AREA'] + 0x100
plant(c, 's20', a, bytes([c.datas[c.names.index('s20')][a - B] ^ 0x5a]))
f = own(c); expect('b  s20 changes 1 byte in the Shortcut area %#x -> FAIL s20 over s17' % a, has(f, 's20', 'over s17'), f)

c = owners.Ctx(FULLV, BUILD)
plant(c, 's15', 0x08e3923e, bytes([c.datas[c.names.index('s15')][0x08e3923e - B] ^ 1]))
f = own(c); expect('c  s15 writes the y field of the bar-icon node (0x08e3923e; T5-11: its x is s15\'s) -> FAIL', has(f, 's15', '0x08e3923e'), f)
# s15 owns the title line drawer's icon getter pool word 0x08dc152c only
c = owners.Ctx(FULLV, BUILD)
plant(c, 's15', 0x08dc1528, bytes([c.datas[c.names.index('s15')][0x08dc1528 - B] ^ 1]))
f = own(c); expect('c7 s15 writes the neighbour pool word 0x08dc1528 (T5-fk: s15 owns only 0x08dc152c) -> FAIL', has(f, 's15', '0x08dc1528'), f)
c = owners.Ctx(DV, BUILD)
plant(c, 's17', 0x08dc152c, struct.pack('<I', 0x08db7ec4))
f = own(c); expect('c8 s17 rewrites s15\'s title icon pool word 0x08dc152c -> FAIL over s15', has(f, 's17', 'over s15', '0x08dc152c'), f)

c = owners.Ctx(FULLV, BUILD)
plant(c, 's10', 0x080fe8f0, b'\x00')
f = own(c); expect('c2 s10 writes into s09\'s claimed reserve (0x080fe8f0, unchanged by s09) -> FAIL over s09',
                   has(f, 's10', 'over s09'), f)
c = owners.Ctx(FULLV, BUILD)
plant(c, 's05', 0x080fe8f0, b'\x00')
f = own(c); expect('c2 s05 (earlier) writes there -> FAIL: s09\'s claim covers s05\'s byte', has(f, 's09', 'claim', 's05'), f)
# owners.RUNTIME: s09's c2_init table words keep their C1 value in every later stage, the
# table and its two hook words stay as s09 left them (else c2_init falls back to C1 on the player, silently)
if FULL.sy('s09').get('C2'):
    _rt = owners.RUNTIME['s09'](FULL)
    _j5 = [e for e in _rt if e[4] == 'J5_cap'][0]
    c = owners.Ctx(DV, BUILD)
    plant(c, 's20', _j5[0], struct.pack('<I', _j5[2]))
    f = own(c); expect('r1 s20 (dspcpu) writes the C2 value into the runtime-rewritten J5 cap %#x -> FAIL (s09 runtime words)' % _j5[0],
                       has(f, 's09', 'build-time (C1) values', 'J5_cap'), f)
    c = owners.Ctx(FULLV, BUILD)
    _ta = FULL.sy('s09')['C2_TABLE'] + 8
    plant(c, LATE, _ta, struct.pack('<I', 0x12345678))
    f = own(c); expect('r2 %s (%s) changes a C2 table entry %#x -> FAIL (the table changed)' % (LATE, FULLV, _ta),
                       has(f, 's09', 'changed the table'), f)
    c = owners.Ctx(FULLV, BUILD)
    _tg = FULL.sy('s09')['C2_SITES']['tg_guard']
    plant(c, 's15f', _tg, struct.pack('<I', 0x08e1d954))
    f = own(c); expect('r3 s15f puts the stock memset back on the tg_guard word %#x -> FAIL (hook word changed)' % _tg,
                       has(f, 's09', 'hook word tg_guard'), f)
    c = owners.Ctx(FULLV, BUILD)
    _keep = owners.RUNTIME['s09']
    _f = lambda ctx: _keep(ctx)[:-1]
    owners.RUNTIME['s09'] = _f
    try:
        f = own(c); expect('r4 the table read one entry short (12 / 10 vs the pinned 13 / 10) -> FAIL (pinned counts)',
                           has(f, 's09', 'pinned 13 / 10'), f)
    finally:
        owners.RUNTIME['s09'] = _keep

# owners.RUNTIME_WORDS: bp19's run-time switched words (the OFF values its code writes back) keep their build-time
# values to the last image, and its hook words stay
if DSP.has('bp19'):
    _rw = owners.RUNTIME_WORDS['bp19'](DSP)
    _tw = [e for e in _rw if e[3] == 'image'][-1]
    c = owners.Ctx(DV, BUILD)
    plant(c, 's20', _tw[0], struct.pack('<I', _tw[2] - 16))
    f = own(c); expect('r5 s20 (%s) changes bp19\'s run-time switched %s %#x -> FAIL (bp19 run-time words)' % (DV, _tw[4], _tw[0]),
                       has(f, 'bp19', 'run-time switched', 'changed ' + _tw[4]), f)
    _nx = [e for e in _rw if e[3] == 'ram'][0]
    c = owners.Ctx(DV, BUILD)
    plant(c, LATE_DV, _nx[0], struct.pack('<H', _nx[2] - 16))
    f = own(c); expect('r6 %s changes the data ROM x of %s %#x -> FAIL (bp19 run-time words)' % (LATE_DV, _nx[4], _nx[0]),
                       has(f, 'bp19', 'run-time switched', 'changed ' + _nx[4]), f)
    _hk = [(at, lab) for at, old, lab in DSP.sy('bp19')['bp']['HOOKS'] if lab == 'bp_create'][0]
    c = owners.Ctx(DV, BUILD)
    plant(c, LATE_DV, _hk[0], struct.pack('<I', 0x08c2d510))
    f = own(c); expect('r7 %s puts the stock create function back on bp19\'s create literal %#x -> FAIL (hook word changed)' % (
                       LATE_DV, _hk[0]), has(f, 'bp19', 'hook word bp_create'), f)

c = owners.Ctx(DV, BUILD)
i = c.names.index('s21')
end = c.sy('s21')['end']
for k in range(i, len(c.names)):
    c.datas[k] = c.datas[k][:end - B - 0x100]
f = own(c); expect('c3 s21 0x100 below its end -> FAIL undeclared shrink', has(f, 's21', 'UNDECLARED SHRINK'), f)
c = owners.Ctx(DV, BUILD)
for k in range(c.names.index('s22'), len(c.names)):
    c.datas[k] = c.datas[k][:-0x10]
f = own(c); expect('c3 s22 shortens the image -> FAIL undeclared shrink', has(f, 's22', 'UNDECLARED SHRINK'), f)

c = owners.Ctx(DV, BUILD)
c.syms['s23'] = dict(c.syms['s23'], code_base=c.syms['s23']['code_base'] + 0x10)
f = own(c); expect('c4 an inherited key (code_base) changed in s23\'s syms -> FAIL', has(f, 's23', 'inherited', 'code_base'), f)

c = owners.Ctx(DV, BUILD)
PRE20 = c.names[c.names.index('s20') - 1]        # the last stage before stage 20 (its input: bp19)
X = 0x08c10000
plant(c, 's11', X, bytes([c.stock[X - B] ^ 0x33]), upto=PRE20)
sites = copy.deepcopy(owners.load_sites()['sites'])
sites['s11'] = sites.get('s11', []) + [[X, X + 4, 'planted']]
f = own(c, sites=sites)
expect('c5 an extra s11 literal in the dead core, wiped by s20 -> FAIL feature loss', has(f, 's20', 'FEATURE LOSS', 's11'), f)

ch = [(r, [x for x in wr if x != 'ks19b'], w) if w.startswith('touch handler') else (r, wr, w) for r, wr, w in owners.CHAIN]
f = own(owners.Ctx(DV, BUILD), chain=ch)
expect('d  ks19b dropped from TOUCH_LIT\'s writer list -> FAIL', has(f, 'ks19b', '0x08d5278c'), f)

cr = [x for x in owners.CROSS if not (x[0] == 's20' and x[1] == 's11')]
c = owners.Ctx(DV, BUILD)
# s20 zero-fills QBV's dead converter SITE_TAB .. C_convert (+ 4) instead of rewiring C_convert:
# the first undeclared byte is SITE_TAB's
_cc = f"{c.sy('s11')['SITE_TAB']:#010x}"
f = own(c, cross=cr)
expect(f'e  the s20-over-s11 CROSS removed -> FAIL at {_cc} (QBV\'s dead converter fill)', has(f, 's20', _cc, 'over s11'), f)

c = owners.Ctx(DV, BUILD)
lab = c.sy('s20')['labels']['init_shim']
plant(c, 's20', 0x08de6068, struct.pack('<I', lab))
f = own(c); expect('f  FUN_08de5fca\'s word -> another s20 label (init_shim) -> FAIL (class predicate)',
                   has(f, 's20', '0x08de6068') or has(f, "class 'oldctx'"), f)
c = owners.Ctx(DV, BUILD)
w = sorted(c.sy('s20')['xref']['api_words'])[0]
plant(c, PRE20, w, struct.pack('<I', 0x08e1d2e0), upto=PRE20)     # its OLD value: memcpy, not an API entry
f = own(c); expect('f  an api word whose old value is outside every class (%#x) -> FAIL' % w,
                   has(f, "class 'api'") or has(f, 's20', hex(w)[2:]), f)

ch = [(r, wr, wh) for r, wr, wh in owners.CHAIN if 'COPY of the screen table' not in wh]
f = own(owners.Ctx(DV, BUILD), chain=ch)
expect('g  ks19b\'s screen-table copy words dropped from CHAIN -> FAIL', has(f, 'ks19b', 'over s19'), f)

# a later stage rewrites a stock 0xff byte INSIDE an earlier stage's cave code (s03's `mov #-1,r0` at
# 0x080f4430: the 0xff low byte is unchanged by s03, so it was "cave space nobody owns")
for v, st in ((DV, 's24'),) + ((('full', 's19c'),) if FULLV != DV else ()):
    c = owners.Ctx(v, BUILD)
    plant(c, st, 0x080f4430, b'\x00')
    f = own(c)
    expect('c6 %s writes 0x00 over the 0xff byte of s03\'s `mov #-1,r0` (0x080f4430) -> FAIL over s03' % st,
           has(f, st, 'over s03', '0x080f4430'), f)

# (dspcpu: FLAC / ALAC on the 700's DSP, stage 25) its DSP-side writes are exactly the hooks, the 13 site
# words and L_dhi (CROSS over s21), its SH-4 site only the uploader literal 0x08c37910
if DSP.has('s25'):
    c = owners.Ctx(DV, BUILD)
    _L = c.sy('s25')['lldsp']
    _ps = _L['ddr_blob'] + (0xc004c914 - 0xc0000000)          # the probe's branch word: stays stock
    plant(c, 's25', _ps, bytes([c.datas[c.names.index('s25')][_ps - B] ^ 0x80]))
    f = own(c); expect('l1 s25 changes the probe site word %#x (port8 program, not a hook / site) -> FAIL over s21' % _ps,
                       has(f, 's25', 'over s21', 'NOT DECLARED'), f)
    c = owners.Ctx(DV, BUILD)
    plant(c, 's25', 0x08c37914, bytes([c.datas[c.names.index('s25')][0x08c37914 - B] ^ 0x01]))
    f = own(c); expect('l2 s25 changes the byte after its uploader literal (0x08c37914) -> FAIL', has(f, 's25', '0x08c37914'), f)

print('[RAM map]')
for v in sorted({FULLV, DV}):
    n, out, R = ram_map.check(owners.Ctx(v, BUILD))
    expect('%s RAM map passes (%d regions)' % (v, len(R)), not n, [l for l in out if 'FAIL' in l])


def ram(mut):
    c = owners.Ctx(DV, BUILD)
    mut(c)
    n, out, R = ram_map.check(c)
    return [l for l in out if l.startswith('  FAIL')]


def set_(stage, **kv):
    return lambda c: c.syms.__setitem__(stage, dict(c.syms[stage], **kv))


f = ram(set_('s06', BTAB6=0x09590000)); expect('BTAB6 back at 0x09590000 -> FAIL (in BUF7\'s room)', has(f, 'overlap', '3Band overview'), f)
f = ram(lambda c: set_('s03c', LN_SZ=c.sy('s03c')['LN_SZ'] + 0x9200)(c)); expect('LN_SZ + 0x9200 -> FAIL (OTAB)', has(f, 'overlap', 'overview table'), f)
f = ram(set_('s03c', LN_SLOT=0x09513000)); expect('LN_SLOT 0x09513000 -> FAIL (page-2 slot)', has(f, 'overlap', 'page 2'), f)
f = ram(set_('s24', end=0x093c1000)); expect('DSP program end past the clones -> FAIL', has(f, 'DSP program', 'clones'), f)
f = ram(set_('s10', NEWBUF=0x0953c000)); expect('an unknown RAM number in s10\'s syms -> FAIL not covered', has(f, 'classify', 'NEWBUF'), f)
if DSP.has('s25'):
    def _dhi_old(c):
        L = c.sy('s25')['lldsp']
        d = bytearray(c.datas[-1]); struct.pack_into('<I', d, L['dhi'] - B, L['dhi_old']); c.datas[-1] = bytes(d)
    f = ram(_dhi_old); expect('L_dhi back at the DSP program\'s end (module + ll_up not cleared) -> FAIL', has(f, 'dsp_up', 'clears'), f)
    f = ram(lambda c: c.syms.__setitem__('s25', dict(c.syms['s25'], lldsp=dict(c.sy('s25')['lldsp'], up_end=0x093c0040))))
    expect('the lossless module + ll_up end past the clones -> FAIL', has(f, 'DSP lossless module', 'clones'), f)
    f = ram(lambda c: c.syms.__setitem__('s20', dict(c.syms['s20'], flac=dict(c.sy('s20')['flac'], heap_size=0x50000))))
    expect('the FLAC heap 0x50000 (not the pool block\'s tail) -> FAIL', has(f, 'MK2 FLAC heap', 'OS pool block'), f)

print('[census]')


def census(variant, final=None, table=None, server_ok=None, open_=None):
    c = owners.Ctx(variant, BUILD)
    check_owners.total = check_owners.fails = 0
    owner = check_owners.run(c, quiet_ok=True)
    fin = final if final is not None else c.datas[-1]
    base = c.datas[-1]
    on = lambda o: 'patch' if (o >= len(base) or base[o] != fin[o]) else c.names[owner[o]]
    excl = owners.Ranges(([owners.DSP700, owners.CORE700] if c.has('s20') else []) + [(B + len(c.stock), B + 0x10000000)])
    rows = hook_census.census(c, on, bytes(fin), excl)
    out = []
    tab = table if table is not None else owners.load_sites()['hooks'][variant]
    hook_census.compare(rows, tab, owners.SERVER_OK if server_ok is None else server_ok,
                        owners.OPEN if open_ is None else open_, lambda ok, m: out.append(('  ok   ' if ok else '  FAIL ') + m))
    return [l for l in out if l.startswith('  FAIL')], rows


srows = {}
for v in sorted({FULLV, DV}):
    f, rows = census(v)
    expect('%s census passes (%d hooks)' % (v, len(rows)), not f, f)
    srows[v] = {k for k, r in rows.items() if r['server']}
if DV == 'dspcpu':
    stale = sorted(set(owners.SERVER_OK) - srows['full'] - srows['dspcpu'])
    expect('every SERVER_OK entry is a server-rule row of full or dspcpu (no stale justification)', not stale, stale)
else:
    # full / dspcpu are not built here: their server rows from the reviewed tables (owners_sites.json hooks)
    _tabs = owners.load_sites()['hooks']
    _rev = {k for v in ('full', 'dspcpu') for k, r in _tabs.get(v, {}).items() if isinstance(r, dict) and r.get('server')}
    stale = sorted(set(owners.SERVER_OK) - srows[DV] - _rev)
    expect('every SERVER_OK entry is a server-rule row of %s or of the reviewed full / dspcpu tables (no stale justification)'
           % DV, not stale, stale)
c = owners.Ctx(DV, BUILD)
fin = bytearray(c.datas[-1])
fin[0x08c544a4 - B:0x08c544b0 - B] = bytes.fromhex('01d02b400900090000301e09')
f, rows = census(DV, fin)
r = rows.get('FUN_08c544a4:code', {})
expect('the LINK-hang patch -> FUN_08c544a4, 13 callers, server-span ancestors, reaches DBSA_Task, undeclared -> FAIL',
       r.get('callers') == 13 and r.get('server_anc', 0) > 0 and 'DBSA_Task' in r.get('tasks', ())
       and has(f, 'FUN_08c544a4', 'server rule') and has(f, 'FUN_08c544a4', 'NOT IN THE TABLE'), (r.get('callers'), r.get('server'), f[:2]))
# the same 12-byte entry patch in code Ghidra put in no function: DBSA_Task's own entry 0x08bad374
fin = bytearray(c.datas[-1])
fin[0x08bad374 - B:0x08bad380 - B] = bytes.fromhex('01d02b400900090000301e09')
f, rows = census(DV, fin)
expect('the LINK-hang patch at the Ghidra-less DB server code 0x08bad374 (DBSA_Task) -> FAIL blk_08bad374 server rule',
       has(f, 'blk_08bad374', 'server rule') and has(f, 'blk_08bad374', 'NOT IN THE TABLE'), f[:3])
# a change in code nothing walks to: its own row (never skipped as image data)
fin = bytearray(c.datas[-1])
fin[0x08d38530 - B] ^= 0x01
f, rows = census(DV, fin)
expect('a byte changed in the dead run 0x08d38524 -> FAIL fn_unknown@08d38524 (stages differ)',
       has(f, 'fn_unknown@08d38524', 'DECLARED'), f[:3])
# an UNREFERENCED justification holds only while nothing refers to the run: a word of ours pointing into it
fin = bytearray(c.datas[-1])
struct.pack_into('<I', fin, (len(fin) - 4) & ~3, 0x08d38512)          # the app's last word (our own area)
f, rows = census(DV, fin)
expect('a word of ours pointing into the UNREFERENCED run 0x08d38512 -> FAIL (says unreferenced; referrers pinned)',
       has(f, 'fn_unknown@08d38512', 'unreferenced'), f[:3])
so = {k: v for k, v in owners.SERVER_OK.items() if k != 'FUN_08b9dc36:code'}
f, rows = census(DV, server_ok=so)
expect('FUN_08b9dc36 without its review entry -> FAIL', has(f, 'FUN_08b9dc36', 'server rule'), f)
f, rows = census(DV, server_ok=so, open_={'FUN_08b9dc36:code': 'planted OPEN'})
expect('FUN_08b9dc36 listed OPEN (not reviewed OK) -> FAIL in an enforced variant', has(f, 'OPEN FUN_08b9dc36'), f)
if DSP.has('s25'):
    so = {k: v for k, v in owners.SERVER_OK.items() if k != 'FUN_08c55bf4:pool'}
    f, rows = census(DV, server_ok=so)
    expect('FUN_08c55bf4 (alac_len on the file info, DBSA_Task) without its review entry -> FAIL', has(f, 'FUN_08c55bf4', 'server rule'), f)
tab = copy.deepcopy(owners.load_sites()['hooks'][DV])
tab.pop('FUN_08de5fca:pool')
tab.setdefault('class:oldctx', {'members': [], 'n': 0})
tab['class:oldctx']['members'].append('FUN_08de5fca:pool')
tab['class:oldctx']['n'] += 1
f, rows = census(DV, table=tab)
expect('FUN_08de5fca folded into a class row -> FAIL server member hidden', has(f, 'FUN_08de5fca', 'HIDDEN'), f)
fin = bytearray(c.datas[-1])
fin[0x08ba0768 - B] ^= 0x40
f, rows = census(DV, fin)
expect('a hook at the Ghidra-less pool word 0x08ba0768 -> FAIL fn unknown, undeclared', has(f, 'fn_unknown@08ba0768', 'NOT IN THE TABLE'), f)
tab = copy.deepcopy(owners.load_sites()['hooks'][FULLV])
k = 'FUN_08d2eaba:code' if 'FUN_08d2eaba:code' in tab else next(x for x in tab if x.startswith('FUN_08d2eaba'))
tab[k]['callers'] += 1
f, rows = census(FULLV, table=tab)
expect('FUN_08d2eaba\'s caller count changed in the table (%s) -> FAIL' % FULLV, has(f, 'FUN_08d2eaba', 'DECLARED'), f)

print('[relocation scan]')
fin = DSP.datas[-1]
l, n = reloc_scan.scan(fin)
expect('the final dspcpu app passes the relocation scan', not n, [x for x in l if 'FAIL' in x])
L = DSP.sy('s20')['labels']
w = L['L_rin']                                   # o8_recinit's NEWREC literal
m = bytearray(fin)
struct.pack_into('<I', m, w - B, own8.CACHE)
l, n = reloc_scan.scan(bytes(m)); expect('our routine\'s pool word (o8_recinit L_rin %#x) = 0x0ba201b0 -> FAIL' % w, n > 0, l)
m = bytearray(fin)
for a, o, nw in own8.P8_IMM:
    if a in (0x08d90334, 0x08d90338):
        struct.pack_into('<H', m, a - B, o[0])
l, n = reloc_scan.scan(bytes(m)); expect('P8_IMM pair 0x08d90334 / 0x08d90338 reverted -> FAIL', n > 0 and any('0x8d90334' in x for x in l), l)
m = bytearray(fin)
struct.pack_into('<I', m, 0x08d903ac - B, own8.CACHE)
l, n = reloc_scan.scan(bytes(m)); expect('P8_LITS base 0x08d903ac back at 0x0ba201b0 -> FAIL (record accesses)', n > 0, l)
p8 = os.path.join(ROOT, 'Claude Scratchpad', 'excshow', 'dspcpu_p8_NOWAVE_DO_NOT_FLASH_2026-11-09', 'app_dspcpu_exc.bin')
if os.path.exists(p8):
    l, n = reloc_scan.scan(open(p8, 'rb').read())
    expect('the saved p8_nowave app -> FAIL listing 0x08dc7ca8 / 0x08dc7cac', n > 0 and any('0x8dc7ca8..0x8dc7cac' in x for x in l), l)
else:
    print('  (the saved p8_nowave app is not here: that acceptance case skipped)')
# the MK2 residue on the FINAL app: passes (residue empty, the dead runs (31) MK2 byte
# for byte and unreferenced, the dead-only literals (56) relocated, 3 pinned); planted mutants each fail their line.  The copy addresses come
# from the stage-20 spans (the MK2 addresses of fw.DEAD_RUNS / DEAD_LITS written out here on purpose)
s20 = DSP.sy('s20')
spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in s20['spans'].items()}
cp = lambda a: next(n + (a - lo) for (lo, hi), n in spans.items() if lo <= a < hi)
fl = lambda l: [x for x in l if x.startswith('  FAIL')]
l, n = reloc_scan.mk2_residue(fin, s20)
expect('the final dspcpu app passes the MK2 residue (empty) + dead-run + dead-literal checks (+ T5-1b: pins, general, '
       'gridfix tail)', not n, fl(l))
blk = cp(0x09320114)
m = bytearray(fin)
struct.pack_into('<I', m, (len(m) - 4) & ~3, blk | 0x80000000)        # M1: the app's last word (our own area), P1 form
l, n = reloc_scan.mk2_residue(bytes(m), s20)
expect('M1 a data word of ours = the copy of dead run A 0x09320114 (%#x, P1) -> FAIL run A, 1 data word' % blk,
       n > 0 and any('run A ' in x and '1 data word' in x for x in fl(l)), fl(l)[:2])
m = bytearray(fin)
struct.pack_into('<I', m, cp(0x09320208) - B, 0x0931df34)             # M2: A's literal back at its MK2 value
l, n = reloc_scan.mk2_residue(bytes(m), s20)
expect('M2 literal %#x (MK2 0x09320208) back at 0x0931df34 -> FAIL residue MK2 0x93201b8 + DEAD_LITS' % cp(0x09320208),
       n > 0 and any('MK2 0x93201b8' in x and 'residue' in x for x in fl(l)) and
       any('DEAD_LITS' in x and '0x9320208' in x for x in fl(l)), fl(l)[:2])
m = bytearray(fin)
struct.pack_into('<I', m, cp(0x0938676c) - B, 0x095a6618)             # M3: F's ext literal (MK2 memcpy) unrelocated
l, n = reloc_scan.mk2_residue(bytes(m), s20)
expect('M3 literal %#x (MK2 0x0938676c) back at the MK2 memcpy 0x095a6618 -> FAIL DEAD_LITS (the ext blind spot)' %
       cp(0x0938676c), n > 0 and any('DEAD_LITS' in x and '0x938676c' in x for x in fl(l)), fl(l)[:2])
m = bytearray(fin)
struct.pack_into('<I', m, cp(0x093250c0) - B, 0x0b5df7b8)             # M4: C's bss literal (MK2 .bss) unrelocated
l, n = reloc_scan.mk2_residue(bytes(m), s20)
expect('M4 literal %#x (MK2 0x093250c0) back at the MK2 .bss 0x0b5df7b8 -> FAIL DEAD_LITS (the bss blind spot)' %
       cp(0x093250c0), n > 0 and any('DEAD_LITS' in x and '0x93250c0' in x for x in fl(l)), fl(l)[:2])
m = bytearray(fin)
struct.pack_into('<H', m, cp(0x09332986) - B, 0x0009)                 # M5: a later writer inside run D
l, n = reloc_scan.mk2_residue(bytes(m), s20)
expect('M5 halfword %#x (run D\'s first) = 0009 -> FAIL run D bytes = MK2 NO' % cp(0x09332986),
       n > 0 and any('run D ' in x and 'bytes = MK2 NO' in x for x in fl(l)), fl(l)[:2])
m = bytearray(fin)
struct.pack_into('<H', m, cp(0x0934b130) - B, 0x0009)                 # M6: the live rts before run E head -> nop
l, n = reloc_scan.mk2_residue(bytes(m), s20)
expect('M6 the live rts %#x before run E head = 0009 -> FAIL run E head FALL-THROUGH (on the FINAL app)' % cp(0x0934b130),
       n > 0 and any('run E head ' in x and 'FALL-THROUGH' in x for x in fl(l)), fl(l)[:2])
# nine more (+ M16..M18, below): the three no-twin rules, the pins, the gridfix tail, the even data-word filter, the
# narrowed pc-relative exemption, the general check 6 (untraced code outside every run) and the rodata class
DL = lambda x, a: 'dead-only literals (fw.DEAD_LITS)' in x and a in x
GEN = lambda x, a: x.startswith('  FAIL general:') and a in x
def mut(f):
    m = bytearray(fin); f(m)
    return reloc_scan.mk2_residue(bytes(m), s20)
W32 = lambda a, v: (lambda m: struct.pack_into('<I', m, a - B, v))
W16 = lambda a, v: (lambda m: struct.pack_into('<H', m, a - B, v))
l, n = mut(W32(cp(0x0938c134), 0x095a61de))
expect('M7 literal %#x (MK2 0x0938c134, B16) back at the MK2 log() 0x095a61de -> FAIL DEAD_LITS (DEAD_EXT rule) + general'
       % cp(0x0938c134), n > 0 and any(DL(x, '0x938c134') for x in fl(l)) and any(GEN(x, '0x938c134') for x in fl(l)),
       fl(l)[:3])
l, n = mut(W32(cp(0x0934bf40), 0x0b5dd444))
expect('M8 literal %#x (MK2 0x0934bf40, B14) back at the MK2 .bss 0x0b5dd444 -> FAIL DEAD_LITS (RAM rule) + general' %
       cp(0x0934bf40), n > 0 and any(DL(x, '0x934bf40') for x in fl(l)) and any(GEN(x, '0x934be32') for x in fl(l)),
       fl(l)[:3])
l, n = mut(W32(cp(0x0934bf48), 0x13ba00ec))
expect('M9 literal %#x (MK2 0x0934bf48, B14) back at the MK2 .data 0x13ba00ec -> FAIL DEAD_LITS (MD rule) + general' %
       cp(0x0934bf48), n > 0 and any(DL(x, '0x934bf48') for x in fl(l)) and any(GEN(x, '0x934bf48') for x in fl(l)),
       fl(l)[:3])
l, n = mut(W32(cp(0x0924cda0), 0x08e1c584))
expect('M10 the pin %#x (MK2 0x0924cda0, B01b) "fixed" to the unsigned compare 0x08e1c584 -> FAIL DEAD_PINS' %
       cp(0x0924cda0), n > 0 and any('(fw.DEAD_PINS)' in x and '0x924cda0' in x for x in fl(l)), fl(l)[:3])
l, n = mut(W16(cp(0x0932af20), 0x6603))
expect('M11 gridfix tail halfword %#x (MK2 0x0932af20) back at the MK2 0x6603 -> FAIL gridfix tail' % cp(0x0932af20),
       n > 0 and any(x.startswith('  FAIL gridfix:') and 'zero NO' in x for x in fl(l)), fl(l)[:3])
l, n = mut(W32(B + ((len(fin) - 4) & ~3), cp(0x0938bb30)))   # the app's last word (our own area)
expect('M12 a data word of ours = the copy of dead run B16d (%#x, P0) -> FAIL run B16d, 1 data word' % cp(0x0938bb30),
       n > 0 and any('run B16d ' in x and '1 data word' in x for x in fl(l)), fl(l)[:3])
l, n = mut(W16(cp(0x0932295a), 0xa000 | (((cp(0x093228ae) - (cp(0x0932295a) + 4)) // 2) & 0xfff)))
expect('M13 the live entry %#x (MK2 0x0932295a) = bra into run B07 -> FAIL run B07, 1 pc-relative branch' % cp(0x0932295a),
       n > 0 and any('run B07 ' in x and '1 pc-relative branch' in x for x in fl(l)), fl(l)[:3])
l, n = mut(W32(cp(0x0931e3ac), 0x0958becc))
expect('M14 the traced word %#x (MK2 0x0931e3ac, read by the untraced 0x0931e1ec in no run) back at dly_tsk 0x0958becc -> '
       'FAIL general (in no run) + DEAD_LITS (2 twin values)' % cp(0x0931e3ac),
       n > 0 and any(GEN(x, '0x931e1ec') and 'in no run' in x for x in fl(l)) and any(DL(x, '0x931e680') for x in fl(l)),
       fl(l)[:3])
l, n = mut(W32(cp(0x09317bd0), 0xa80967d4))
expect('M15 literal %#x (MK2 0x09317bd0, B02) back at the MK2 rodata 0xa80967d4 -> FAIL DEAD_LITS + general (rodata)' %
       cp(0x09317bd0), n > 0 and any(DL(x, '0x9317bd0') for x in fl(l)) and
       any(GEN(x, '0x9317bd0') and 'rodata' in x for x in fl(l)), fl(l)[:3])
# mova @(disp,pc),r0 is a referrer too (a pointer for jsr @r0), and an even word counts in every
# mirror phys() folds (P3 / P4 as well as P0 / P1 / P2)
def MOVA(src, dst):
    d = (dst - ((src & ~3) + 4)) // 4
    assert 0 <= d < 256 and (src & ~3) + 4 + 4 * d == dst
    return W16(src, 0xc700 | d)
l, n = mut(MOVA(cp(0x0932af08) + 0x12, cp(0x0932af28)))
expect('M16 a mova at %#x (the gridfix stub + 0x12) into its zeroed MK2 tail %#x -> FAIL gridfix, 1 pc-relative branch / '
       'mova' % (cp(0x0932af08) + 0x12, cp(0x0932af28)),
       n > 0 and any(x.startswith('  FAIL gridfix:') and '1 pc-relative branch / mova' in x for x in fl(l)), fl(l)[:3])
l, n = mut(MOVA(cp(0x0932286a), cp(0x093228b0)))
expect('M17 the traced %#x (MK2 0x0932286a) = mova into run B07 %#x -> FAIL run B07, 1 pc-relative branch / mova' % (
       cp(0x0932286a), cp(0x093228b0)),
       n > 0 and any('run B07 ' in x and '1 pc-relative branch / mova' in x for x in fl(l)), fl(l)[:3])
l, n = mut(W32(B + ((len(fin) - 4) & ~3), (cp(0x0938b320) & 0x1fffffff) | 0xc0000000))   # the app's last word (ours)
expect('M18 a data word of ours = the copy of dead run B16a (%#x, P3 form) -> FAIL run B16a, 1 data word' % (
       (cp(0x0938b320) & 0x1fffffff) | 0xc0000000),
       n > 0 and any('run B16a ' in x and '1 data word' in x for x in fl(l)), fl(l)[:3])
# the dead-core guard on the FINAL app: passes; the IRQ0 thunk's pool word back at the zeroed 700
# DspIsr (the player's fatal exception) fails it, and so does a data word of ours pointing at a routine of the old core
l, n = reloc_scan.dead_core(fin, s20)
expect('the final dspcpu app passes the dead-core guard (IRQ0 -> hint_ack, ISR census)', not n, [x for x in l if 'FAIL' in x])
m = bytearray(fin)
struct.pack_into('<I', m, 0x08d2e164 - B, 0x08c1f528)
l, n = reloc_scan.dead_core(bytes(m), s20)
expect('IRQ0 pool word 0x08d2e164 back at 0x08c1f528 (T4-0) -> FAIL (stock word + ISR census)',
       n >= 2 and any('0x8d2e164' in x for x in l if 'FAIL' in x), [x for x in l if 'FAIL' in x][:2])
m = bytearray(fin)
struct.pack_into('<I', m, s20['labels']['hint_ack'] + 0x10 - B, 0x88c1f528)   # the free shim area after hint_ack
l, n = reloc_scan.dead_core(bytes(m), s20)
expect('a word of ours (shim area) = the zeroed DspIsr 0x88c1f528 (P1, above the RAM block) -> FAIL', n > 0 and any('ours' in x for x in l if 'FAIL' in x),
       [x for x in l if 'FAIL' in x][:2])
print('RESULT test_owners%s: %d/%d' % ('' if DV == 'dspcpu' else ' ' + DV, sum(res), len(res)))
sys.exit(0 if all(res) else 1)
