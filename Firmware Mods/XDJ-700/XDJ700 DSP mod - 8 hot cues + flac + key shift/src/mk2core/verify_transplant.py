"""verify_transplant.py <input app> <output app> : static checks of an app built by transplant.py.
  code      the copied MK2 spans equal the MK2 image except at relocated literal words and the listed hook sites
            the dead MK2 runs (fw.DEAD_RUNS) untraced and hook-free, their dead-only literals
            (fw.DEAD_LITS) = the relocation of the traced words with the same MK2 value
            31 runs / 8392 B; a literal with no traced twin = fw.DEAD_EXT (ext) / RAM() (bss) / MD() (mdata);
            the 3 fw.DEAD_PINS unchanged MK2 words read by dead runs only; the gridfix stub's MK2 tail + literal zero
  literals  no word the copied code reads still points at MK2-only code / RAM; every relocated literal lands in the new
            code, rodata, RAM block, the 700 image (mapped functions / globals) or a stub
  700 side  outside the new code and the dead old core, no literal word still points at a 700 DJcont API entry; the boot
            init literals, the poster's memcpy literal, the vfs task-id literals and the DSP uploader pool are rewired
  layout    compact: code / rodata (/ grid 1) in the old DSP area, RAM block + grid 0 in the old core area, the DSP
            program after the input image, end <= 0x09600000
  grid      (on the SH-4 interpreter) grid_conv: counts 0 / 1 / 4096 / 4097 (header, every entry,
            the rest of the buffer zero over a fill pattern, no write outside the buffer / cache), three grids
            alternating (two-entry LRU), an in-place edit rebuilt, the pool word 0 (buffer 0 only, slot 1 never set);
            grid_back inside and outside the grids; FUN_0932af52's MK2 code on the converted grid = the stock MK2 on its
            own layout of the same grid; dsp_up here writes nothing to the host port (route B fills L_dzn / L_dza)
  owned     (one owned grid per DB reply) static: the gridfix stub -> gc_own, gfree at the three MK2 grid-
            handle frees (no other edbfree word), the registry inside the cleared RAM block below 0x08c1e2b6, the
            sweep's 33 reference words; on the interpreter with a fake edb heap (every alloc / free recorded, freed
            blocks poisoned, calls with interrupts masked caught): gc_own's fill = grid_conv's + a zero end entry
            (1 / 2 / 750 / 4096 / 4097 beats; claimed masked, conv written last), FUN_0932af52 on an owned grid = the
            stock MK2, gfree (RELEASED + stamp, masked; pass-through), the sweep (kept while any reference word points
            into either block / LIVE / < 2 passes / BUSY; else conv then 700 grid freed once, unpublished first),
            registry full / no memory / misaligned / refused grids -> grid_conv, grid_back through the registry,
            mirror_sync's BUSY / PASS, a 200-reply soak (no leak, no double free, never full).  Also:
            gfree_a at A_free3's word (hit = gfree's; a miss never reaches edbfree; a late A_free3 of a grid the
            sweep is freeing, at every interruptible boundary of gc_own with a heap that reuses addresses: freed once,
            and through gfree twice = the window it closes), the BUSY skip counter, init_shim leaving BUSY alone (a
            mirror_sync preempted by it ends at 0), grid_conv's cache keys as reference words; the real copied AnaMgr
            code (A7_* / A8_* / A9_* / A_free3) with DB_anal_rx's fragment: AUTO LOAD ON, carried pads + the switch,
            the switch window, a 260-step random soak
  autoadv   (CONTINUE auto-advance) the GETTRACK request 0x3fe -> 0x3fc (static; the builder's callers the
            state-2 case and GETTRACK's own bsr - dead with MK2CORE_FWDWALK=0, live with 1), the case's list context words -> 0x0a8be614 / 0x0a8be60c, MK2 0x09443eee -> 0x08cf98e8;
            on the interpreter the route B builder = the stock 700 builder 0x08c0082c (0x70 bytes) and the route B case =
            the stock 700 case 0x08c078c0 on a 0x3fc reply and on an id -1 answer (list context, status, ack block)
            Also the deck's own list record MK2 0x0c7a46ec = the 700's 0x0a8be400 (record 2 of 0x0a8be3a0),
            the count setter 0x09443f06 = 0x08cf9900, the list flag scan's slot walk = the 700's 4 slots; on the
            interpreter the load handler's deck record fragments = the stock 700 handler's (ctx+0x78 / +0x7c, ctx+0x428 /
            +0x470 / +0x464 = +0x394 / +0x3c8 / +0x3bc, holder, 0x0a8be614 / 0x0a8be618.. / 0x0a8be630) and the scan
            0x09312f76 = 0x08bebcc2 (found exactly when one of the 18 flags of records 0..2 is set)
  fwdwalk   (MK2CORE_FWDWALK=1) GETTRACK by position 0x0932b76a = the real MK2
            body (only its pool words differ), the 4 forward / resolve callers on it, the 2 backward (pos-1) callers on the
            shim gt_none; gt_none on the interpreter (id -1, r0 0, nothing else); the route B GETTRACK = the stock 700 twin
            0x08c011be on the interpreter in 5 cases (id 1234, id -1, position past the count, CD source, reply timeout +
            caller abort: request, param_4, r0, sequence / pending, ctx+0xa4, release, reply wait); the 6 call sites run
            from the caller's `mov r0,r6` to just after its `add #20,r15` (forward / resolve: one 0x3fc request with
            the position and the list context, the reply's key / id back; backward: gt_none, no request).
            MK2CORE_FWDWALK=0: the stub checks
  backwalk  (MK2CORE_BACKWALK=1, the default) all 6 callers on the real GETTRACK,
            no gt_none in the image (the symbol file's gettrack fwd / backwalk = this run's knobs); the two backward call
            sites send one 0x3fc request for position - 1 (list position 5 -> 4, 2 -> 1) and take the reply's key / id;
            their guards on the interpreter: list position 0 / 1 -> no request, the id slot -1 (the 'no neighbour' path,
            LAB_09328538 / LAB_09328fb6), 2 / 5 -> the call; the serial - 1 after a hit (fill walk 0x09327712.., skip
            0x09328b62..) = the stock 700's FUN_08bfbafa / FUN_08bfe8d2 fragments (1 wraps to 0xff, 2 -> 1, 0xff -> 0xfe;
            position - 1; the reply's key / id copied).  MK2CORE_BACKWALK=0: the forward-half checks unchanged (gt_none)
  descfix   the deck's sync state 4 (FUN_08d41db8) context pool word 0x08d4250c = the MK2 ctx
            (MK2CORE_DESCFIX=1, the default; = the MK2's twin 0x0949017c), its 3 pc-relative users r6 / r7 / r4, the
            descriptor load, no other word holding its address, the two API call words + the helper's on their shims
            (compare-and-replace); on the interpreter the state-4 fragment writes the phase-shift command (+0x40 = 8,
            +0x44, the helper's +0x48 / +0x4c) into the MK2 engine's descriptor, as the stock 700 into its own and the
            MK2's twin fragment; the old word (mutant) puts it into the mirror_sync shadow and fails that check
  instd     the LINK wait loop's offset add #52 -> #60 at 0x0934388c with the stride patch (#52
            without it), the give-up 0x093439e0 = the MK2's, the symbol file's knob; a register-reuse
            guard from each of the 4 stride sites (every path until the register is redefined: only its shll2 / mul.l
            and the one declared add) with a self-test (the undeclared add and two planted reads are found); the copied
            loop block on the interpreter, players 1..4: word read at MK2 base + 0x158, the beat word = the 700 twin's
  idstart   the LINK start of an instant double / sync-on load of the master's track: the
            start wait MK2 0x09343f3a..0x09343f48 starts when the table beat is past slot + 1 (the master reached the park
            beat) and its bound 0x09343f18 shlr r2 -> nop (MK2CORE_IDSTART=1, research only; the hook allows
            those bytes only then);
            the MK2 pattern, the copy's context, the symbol file's knob; the copied sync-master loop 0x09343ce0..0x09343e56
            on the interpreter = the stock MK2's (park target master beat + 1, 9 cases; mutants add #0 (one beat
            behind when the master crosses during the seek) / add #2 fail it); the copied wait
            0x09343ef6..0x09343fa0 on the interpreter against a model (12 cases: the park beat, a late table, -1, the
            bound, the sync master changing, a beat going back, no beat in the slot, players 1..4 / none) and the stock
            MK2's own wait against the MK2 model; mutants (the MK2 wait, the single bound, cmp/hs, add #2) fail it.
            MK2CORE_IDSTART=0 (the default: the deck's sync hold, holdsync below, places the
            copy): the MK2's wait and bound byte for byte (8 halfwords + shlr r2 against the MK2 image AND literal
            values, the symbol file's ops), the MK2 expectation on the interpreter, the route B wait as the mutant
  holdsync  the copied MidManager FUN_09332b70's call of the deck's play-status getter
            0x08d4d760 (word MK2 0x09332e28) through sync_08d4d760 (mirror_sync first; MK2CORE_HOLDSYNC=1, the default):
            the shim's bytes and literals, no other copied word on the getter, the symbol file's knob; on the
            interpreter the copied FUN_09332b70 with the getter modelled on a stale shadow reaches the deck's sync
            callback 0x08d42af4 (argument 1) like the stock MK2's own FUN_09332b70; the old word (mutant) does not.
            MK2CORE_HOLDSYNC=0: the word on the getter, no callback.  And transplant.py's source defaults: HOLDSYNC
            '1', IDSTART '0' (both on puts every start one beat behind)
  gridoff   the GRID offset (a GRID edit, signed ms): gc_off (the gridfix stub's callee) copies the DB record's +0x88
            low half into the converted grid +0x14 (owned grid, buffer, cache hit; never into a refused / missing grid
            or the 700 grid); FUN_0932af52's run above with 7 offsets: analysis +0x110 = the signed offset (exts.w at
            0x0932b070; the extu.w mutant reads -100 as 0xff9c)
  deck      the census of "deck context + fixed offset" sites in the copied DJcont module (deckoffs.py: MK2 / ours /
            the 700 twin): the base-literal sites >= 0x1400 = transplant's DECK_FIX, each at the 700 twin's offset
            (event 3 +0x1640, the grid word +0x1854 twice, the +0x1544 halfword); field-literal sites on reviewed
            literals only; a mutant (event 3 at the MK2's +0x162c) is caught
Prints PASS/FAIL per check and 'RESULT: n/n'.
A symbol file that is not the compact layout fails outright."""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, COPY, phys, DEAD_RUNS, DEAD_LITS, DEAD_EXT, DEAD_PINS
import inventory, reach
import transplant as T

src, dst = sys.argv[1], sys.argv[2]
S = json.load(open(dst + '.syms.json'))
L = S['labels']
a_in = open(src, 'rb').read()
a_out = open(dst, 'rb').read()
fm, f7 = FW('mk2'), FW('700')
res = []


def check(name, cond, detail=''):
    res.append(bool(cond))
    print('%s  %s%s' % ('PASS' if cond else 'FAIL', name, ('  (' + str(detail)[:300] + ')') if detail and not cond else ''))


u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in S['spans'].items()}


def C(a):
    for (lo, hi), nlo in spans.items():
        if lo <= a < hi:
            return nlo + (a - lo)
    return None


tr, words = inventory.build(fm)
# + the dead MK2 runs' dead-only literal words (relocated like the traced ones; the runs themselves
# are NOT exceptions: the identity check below keeps proving them MK2 byte for byte)
pool_words = {w['pool'] for w in words} | set(DEAD_LITS)
# ------------------------------------------------------------------ code spans
hooks = set()
for i in range(0, 12):
    hooks.add(T.ACK_FN + i) if S['p8'] else None
for i in range(4):
    hooks.add(0x0932b054 + i)
for i in range(0x4a):                         # (the stub + the zeroed MK2 tail up to 0x0932af52)
    hooks.add(0x0932af08 + i)
for i in range(4):                            # the tail's only literal, zeroed
    hooks.add(0x0932b14c + i)
for a in T.LINK_STRIDE:                       # (the immediate byte of each `mov #imm,Rn`: little-endian low byte)
    hooks.add(a)
if T.LINK_STRIDE_ON:                          # the LINK wait loop's offset: add #52 -> #60 (the immediate byte)
    hooks.add(T.LINK_OFFS)                    # (the give-up at 0x093439e0 is no hook: byte for byte the MK2's)
if getattr(T, 'IDSTART_ON', False):           # the LINK start's wait: 8 halfwords + the bound's shlr
    for i in range(16):                       # (literal addresses on purpose, the checks below assert T's)
        hooks.add(0x09343f3a + i)
    hooks.add(0x09343f18)
    hooks.add(0x09343f19)
for i in range(18):                           # GETTRACK by position -> the "no track" stub
    hooks.add(T.GT_STUB + i)
for i in range(2):                            # the GETTRACK request number 0x3fe -> 0x3fc (CONTINUE auto-advance)
    hooks.add(T.GT_REQ + i)
hooks.add(T.LIST_SCAN_CNT)                    # the list flag scan's slot walk: mov #5 -> #2,r4
for _site in T.DECK_FIX:                      # the deck context offsets >= 0x1400: the add #imm,r0 immediate byte
    hooks.add(_site)
hooks.add(T.GRID_SIGN[0])                     # the grid offset's extu.w -> exts.w (the low byte)
_NB = ((0x09326070, 0x6583, 0x09326d5c), (0x0932910a, 0xa2d3, 0x09329752))   # literal on purpose
for _site, _old, _tgt in _NB:                 # an unplayable next list track = no next track: two branch halfwords
    hooks.add(_site)
    hooks.add(_site + 1)
# MK2CORE_FLAC: fw.FLAC_ZERO: the FLAC spans' untraced code with stale MK2 literals, zero-filled (its own check
# below); every other byte of the FLAC spans stays under this identity check
import fw as _fwz
_fz = set()
for _l, _h, _s, _k in (_fwz.FLAC_ZERO if T.FLACV else ()):
    _fz.update(range(_l, _h))
diff = []
for (lo, hi), nlo in spans.items():
    for a in range(lo, hi):
        if a_out[nlo + (a - lo) - B] != fm.d[a - B]:
            if (a & ~3) in pool_words or a in hooks or a in _fz:
                continue
            diff.append(hex(a))
check('copied MK2 code identical except literals and hook sites%s' % (' (and the %d FLAC_ZERO ranges)' % len(
    _fwz.FLAC_ZERO) if T.FLACV else ''), not diff, diff[:10])
# the MK2 code the stock MK2 never runs (fw.DEAD_RUNS) and its dead-only literals (fw.DEAD_LITS):
# the runs hold no traced byte (the identity check above covers their bytes, no hook lies in them); each literal holds what
# every traced word with the same MK2 value holds in this output (computed here from a_out, not from transplant's code),
# never the MK2 value itself (0x093250bc: C(0x0931a840) here, route B's xl_rd after stage 21)
_tbl = {x for ta, ts in tr.tables.values() for x in range(ta, ta + 2 * len(ts))}
_trc = tr.code | set(tr.pool32) | {p + 2 for p in tr.pool32} | set(tr.pool16) | set(tr.mova.values()) | _tbl
_bad = ['%s %#x..%#x' % (nm, lo, hi) for lo, hi, gd, nm in DEAD_RUNS if set(range(lo, hi, 2)) & _trc or
        not (C(lo) is not None and C(hi - 2) == C(lo) + (hi - 2 - lo)) or (set(range(lo, hi)) & hooks)]
check('T5-1: the %d dead MK2 runs (%d B) are untraced (code / pool32 / pool16 / mova / tables), each in one span, no hook '
      'site in them; pinned at 31 runs / 8392 B (T5-1 7 + T5-1b 24)' % (len(DEAD_RUNS), sum(h - l for l, h, _, _ in DEAD_RUNS)),
      not _bad and (len(DEAD_RUNS), sum(h - l for l, h, _, _ in DEAD_RUNS)) == (31, 8392), _bad)
# the value rule, from a_out and the symbol file (not from transplant's code): the unique value the traced words
# with the same MK2 value hold; with no traced twin: fw.DEAD_EXT (ext), the RAM map (bss), the .data copies S['md'] (mdata)
_mir = lambda o, n: (o & 0xe0000000) | n if o >= 0x80000000 and n is not None else n
_RAM = lambda a: next((n + (a - lo) for lo, hi, n in S['ram'] if lo <= a < hi), None)
_MD = lambda a: next((int(n, 16) + (a - int(lo, 16)) for lo, hi, n in S.get('md', ()) if int(lo, 16) <= a < int(hi, 16)), None)
_bad, _got = [], []
for _pa in DEAD_LITS:
    _v = fm.u32(_pa)
    _cls, _a = inventory.classify(fm, _v)
    _live = {u32(a_out, C(w['pool'])) for w in words if w['v'] == _v}
    _now = u32(a_out, C(_pa))
    _got.append('%#x=%#x' % (_pa, _now))
    if _live:
        _want = next(iter(_live)) if len(_live) == 1 else None
    else:
        _want = _mir(_v, {'ext': DEAD_EXT.get(_a), 'bss': _RAM(_a), 'mdata': _MD(_a)}.get(_cls))
    if _pa in tr.pool32 or _want is None or _now != _want or _now == _v:
        _bad.append('%#x (copy %#x) = %#x, MK2 %#x %s, traced words with that value hold %s, want %s' % (
            _pa, C(_pa), _now, _v, _cls, sorted(hex(x) for x in _live), _want and hex(_want)))
check('T5-1: the %d dead-only literals hold the relocation of the traced words with the same MK2 value, else (T5-1b) '
      'DEAD_EXT / RAM() / MD() (none traced, none left at its MK2 value)' % len(DEAD_LITS), not _bad, _bad or _got)
# the pins: the MK2 word, unchanged, in no traced pool, every MK2 mov.l reader of it inside a dead run
_rd = lambda pa: [pc for pc in range((pa - 1024 - 4) & ~1, pa, 2)
                  if fm.u16(pc) >> 12 == 0xd and (pc & ~3) + 4 + (fm.u16(pc) & 0xff) * 4 == pa]
_inrun = lambda x: any(lo <= x < hi for lo, hi, gd, nm in DEAD_RUNS)
_bad = ['%#x (copy %#x) = %#x, readers %s' % (pa, C(pa), u32(a_out, C(pa)), [hex(x) for x in _rd(pa)])
        for pa, pv in DEAD_PINS.items()
        if pa in tr.pool32 or pa in DEAD_LITS or fm.u32(pa) != pv or u32(a_out, C(pa)) != pv or not _rd(pa) or
        not all(_inrun(x) for x in _rd(pa))]
check('T5-1b: the %d DEAD_PINS are unchanged MK2 words read by dead runs only' % len(DEAD_PINS),
      not _bad and len(DEAD_PINS) == 3, _bad)
# the gridfix stub (24 B at 0x0932af08, the hooked dead MK2 function's entry) is followed by zeros up to the next
# entry 0x0932af52 (the MK2 tail, which would pop a frame it never pushed), and the tail's literal word is zero too
_t0, _t1 = C(0x0932af08) + 0x18, C(0x0932af08) + 0x4a
check('gridfix: the stub\'s MK2 tail 0x0932af20..0x0932af52 (copy %#x..%#x) and its literal 0x0932b14c (copy %#x) are '
      'zero' % (_t0, _t1, C(0x0932b14c)),
      not any(a_out[_t0 - B:_t1 - B]) and u32(a_out, C(0x0932b14c)) == 0 and fm.u32(0x0932b14c) == 0x0958bca0 and
      a_out[_t1 - B:_t1 - B + 2] == fm.d[0x0932af52 - B:0x0932af52 - B + 2] and u32(a_out, C(0x0932af08) + 0x14) != 0)
# the LINK player table stride: MK2 `mov #73,Rn` (x 4 = 292 bytes a player) -> the 700's `mov #71,Rn` (284)
# at the load function's four sites; the 700's own twin FUN_08c172ba has mov #71 at the matching sites
twin = (0x08c17954, 0x08c17a78, 0x08c17d2c, 0x08c17f72)
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
want = T.LINK_IMM_700 if T.LINK_STRIDE_ON else T.LINK_IMM_MK2       # (on with MK2CORE_INSTD, the default; INSTD=0: MK2's)
stride_ok = all(u16(a_out, C(a)) == (fm.u16(a) & 0xff00) | want and fm.u16(a) & 0xf0ff == 0xe000 | T.LINK_IMM_MK2
                for a in T.LINK_STRIDE)
twin_ok = all(f7.u16(a) & 0xf0ff == 0xe000 | T.LINK_IMM_700 for a in twin)
check('LINK player table stride: the 4 MK2 sites mov #%d (%s)' % (want, 'MK2CORE_INSTD on: the 700 twin\'s 284 bytes a '
      'player' if T.LINK_STRIDE_ON else 'off: unchanged'), stride_ok and twin_ok, [hex(u16(a_out, C(a))) for a in T.LINK_STRIDE])
# the LINK branch's wait loop (0x0934387c..0x093438aa) takes its word offset from the stride
# register: `add #52,r6` after `mov #73,r6; shll2; mul.l` = MK2 +0x158 (the DSP's "blocks behind" of the playing stream;
# 700 +0x130 through routeb's map = the 700 twin's loop word). With the stride at #71 the offset must be #60 (else the loop
# polls +0x150 = 700 +0x128, the free block-pool count, never 0, and the accessor after it reads 0: the quiet give-up).
_isy = S.get('instd')
check('instant double: the symbol file\'s knob = this run\'s (MK2CORE_INSTD %s), its sites = the copies' % ('on' if T.INSTD_ON else 'off'),
      _isy is not None and _isy.get('on') == T.INSTD_ON and _isy.get('offs') == C(T.LINK_OFFS) and
      _isy.get('stride') == [C(a) for a in T.LINK_STRIDE] and _isy.get('giveup') == C(T.INSTD_GIVEUP), _isy)
_ow = 0x763c if T.LINK_STRIDE_ON else 0x7634          # (literal halfwords on purpose: not taken from transplant.py)
check('LINK wait loop offset at %#x (copy %#x): %s (MK2 pattern mov #73,r6 / shll2 r6 / mul.l r1,r6 / add #52,r6 at '
      '0x0934387e / 86 / 88 / 8c; the non-LINK branch\'s loop polls mov #86 x 4 = 0x158)' % (T.LINK_OFFS, C(T.LINK_OFFS) or 0, 'add #60,r6 (stride 284 + 60 = 0x158)' if T.LINK_STRIDE_ON
      else 'add #52,r6 unchanged (stride off)'),
      T.LINK_OFFS == 0x0934388c and C(T.LINK_OFFS) is not None and u16(a_out, C(T.LINK_OFFS)) == _ow and
      [fm.u16(a) for a in (0x0934387e, 0x09343886, 0x09343888, 0x0934388c)] == [0xe649, 0x4608, 0x0617, 0x7634] and
      # (the same load's other branch, no LINK master: its wait loop 0x0934392a polls mov #86 x 4 = 0x158 itself)
      [fm.u16(a) for a in (0x0934392c, 0x09343930, 0x09343934, 0x09343938)] == [0xe656, 0x4608, 0x3c6c, 0x64c3] and
      C(0x093438aa) == C(0x0934387c) + 0x2e, hex(u16(a_out, C(T.LINK_OFFS) or B)))
_gu = C(0x093439e0)
check('instant double: the DSP-ready give-up at 0x093439e0 (copy %#x) is the MK2\'s mov #3,r0 / shll8 r0, no bypass '
      '(INSTD_READY removed 2026-11-20)' % (_gu or 0),
      _gu is not None and (u16(a_out, _gu), u16(a_out, _gu + 2)) == (fm.u16(0x093439e0), fm.u16(0x093439e2)) == (0xe003, 0x4018)
      and not any(a in hooks for a in range(0x093439e0, 0x093439e4))    # (so the code-identity check above covers it)
      and T.INSTD_GIVEUP == 0x093439e0 and not hasattr(T, 'INSTD_READY'),
      [hex(u16(a_out, _gu + 2 * i)) for i in range(2)] if _gu else None)


def sh4_ru(op):
    """general registers an SH-4 instruction reads / writes and its flow kind: (R, W, kind, target delta) - kind None
    (falls through), 'bc' / 'bcs' (conditional; /S delayed), 'bra', 'call' (bsr / jsr / bsrf: delayed), 'jmp' / 'braf',
    'rts' (rts / rte), '?' (not decoded: the guard fails on it)"""
    n, m, hi, lo, l8 = (op >> 8) & 15, (op >> 4) & 15, op >> 12, op & 15, op & 0xff
    s8 = lambda v: v - 256 if v & 0x80 else v
    s12 = lambda v: v - 4096 if v & 0x800 else v
    if hi == 0:
        if lo == 2 or lo == 0xa:
            return set(), {n}, None, 0
        if lo == 3:
            return ({n}, set(), 'call', 0) if m == 0 else ({n}, set(), 'braf', 0) if m == 2 else \
                ({n}, set(), None, 0) if m in (8, 9, 10, 11) else ({0, n}, set(), None, 0) if m == 12 else (set(), set(), '?', 0)
        if lo in (4, 5, 6):
            return {0, m, n}, set(), None, 0
        if lo == 7:
            return {m, n}, set(), None, 0
        if lo == 8:
            return set(), set(), None, 0
        if lo == 9:
            return (set(), {n}, None, 0) if m == 2 else (set(), set(), None, 0) if m in (0, 1) and n == 0 else (set(), set(), '?', 0)
        if lo == 0xb:
            return (set(), set(), 'rts', 0) if l8 in (0x0b, 0x2b) else (set(), set(), '?', 0)
        if lo in (0xc, 0xd, 0xe):
            return {0, m}, {n}, None, 0
        return {m, n}, {m, n}, None, 0                          # mac.l @Rm+,@Rn+
    if hi == 1:
        return {m, n}, set(), None, 0
    if hi == 2:
        if lo in (0, 1, 2, 7, 8, 0xc, 0xe, 0xf):
            return {m, n}, set(), None, 0
        if lo in (4, 5, 6, 9, 0xa, 0xb, 0xd):
            return {m, n}, {n}, None, 0
        return set(), set(), '?', 0
    if hi == 3:
        if lo in (0, 2, 3, 5, 6, 7, 0xd):
            return {m, n}, set(), None, 0
        if lo in (4, 8, 0xa, 0xb, 0xc, 0xe, 0xf):
            return {m, n}, {n}, None, 0
        return set(), set(), '?', 0
    if hi == 4:
        if lo in (0xc, 0xd):
            return {m, n}, {n}, None, 0
        if lo == 0xf:
            return {m, n}, {m, n}, None, 0
        if l8 in (0x00, 0x01, 0x04, 0x05, 0x08, 0x09, 0x10, 0x18, 0x19, 0x20, 0x21, 0x24, 0x25, 0x28, 0x29):
            return {n}, {n}, None, 0
        if l8 in (0x11, 0x15):
            return {n}, set(), None, 0
        if lo in (2, 3, 6, 7):
            return {n}, {n}, None, 0
        if lo in (0xa, 0xe) or l8 == 0x1b:
            return {n}, set(), None, 0
        if l8 == 0x0b:
            return {n}, set(), 'call', 0
        if l8 == 0x2b:
            return {n}, set(), 'jmp', 0
        return set(), set(), '?', 0
    if hi == 5:
        return {m}, {n}, None, 0
    if hi == 6:
        return ({m}, {m, n}, None, 0) if lo in (4, 5, 6) else ({m}, {n}, None, 0)
    if hi == 7:
        return {n}, {n}, None, 0
    if hi == 8:
        if n in (0, 1):
            return {0, m}, set(), None, 0
        if n in (4, 5):
            return {m}, {0}, None, 0
        if n == 8:
            return {0}, set(), None, 0
        if n in (9, 0xb):
            return set(), set(), 'bc', s8(l8)
        if n in (0xd, 0xf):
            return set(), set(), 'bcs', s8(l8)
        return set(), set(), '?', 0
    if hi in (9, 0xd, 0xe):
        return set(), {n}, None, 0
    if hi == 0xa:
        return set(), set(), 'bra', s12(op & 0xfff)
    if hi == 0xb:
        return set(), set(), 'call', s12(op & 0xfff)
    if hi == 0xc:
        if n == 3:
            return set(), set(), '?', 0
        if n in (4, 5, 6, 7):
            return set(), {0}, None, 0
        if n in (9, 0xa, 0xb):
            return {0}, {0}, None, 0
        return {0}, set(), None, 0
    # 0xf: FPU - the general registers of the moves only
    if lo == 6:
        return {0, m}, set(), None, 0
    if lo == 7:
        return {0, n}, set(), None, 0
    if lo == 8:
        return {m}, set(), None, 0
    if lo == 9:
        return {m}, {m}, None, 0
    if lo == 0xa:
        return {n}, set(), None, 0
    if lo == 0xb:
        return {n}, {n}, None, 0
    return set(), set(), None, 0


def stride_uses(h16, site, uses, limit=4000):
    """register-reuse guard: from the `mov #imm,Rn` at site, every path (both arms of each branch, delay slots,
    bra targets) until Rn is redefined; a read of Rn anywhere but at `uses` ({pc: 'c' (the value stays the stride) / 'e'
    (consumed into a new value: the path ends)}) is a finding, and so are: Rn live into a call as an argument (r4..r7),
    out of the function (r0 at rts, r4..r7 at jmp / braf), an instruction it cannot decode, a path longer than limit.
    -> sorted [(pc, why)].  h16(a) = the halfword at a."""
    op0 = h16(site)
    assert op0 >> 12 == 0xe, 'stride site %#x: %#06x is not mov #imm,Rn' % (site, op0)
    rn, bad, seen, work = (op0 >> 8) & 15, set(), set(), [site + 2]
    while work:
        pc = work.pop()
        if pc in seen:
            continue
        seen.add(pc)
        if len(seen) > limit:
            bad.add((pc, 'path too long'))
            break

        def eff(a):                                 # -> 'dead' / 'live' after the instruction at a (a finding noted)
            R, W, _, _ = sh4_ru(h16(a))
            if rn in R:
                u = uses.get(a)
                if u is None:
                    bad.add((a, 'reads r%d' % rn))
                    return 'dead'
                return 'dead' if u == 'e' else 'live'   # 'c': the stride itself (shll2 r6 / mul.l r1,r6)
            return 'dead' if rn in W else 'live'
        R, W, kind, d = sh4_ru(h16(pc))
        if kind == '?':
            bad.add((pc, 'undecoded %#06x' % h16(pc)))
            continue
        if kind in ('bra', 'call', 'jmp', 'braf', 'rts', 'bcs'):
            if rn in R and pc not in uses:              # the branch itself reads Rn (jsr @Rn, jmp @Rn, ...)
                bad.add((pc, 'branch reads r%d' % rn))
                continue
            ds = sh4_ru(h16(pc + 2))
            if ds[2] is not None:
                bad.add((pc + 2, 'branch in a delay slot'))
                continue
            if eff(pc + 2) == 'dead':
                continue
            if kind == 'bra':
                work.append(pc + 4 + 2 * d)
            elif kind == 'bcs':
                work += [pc + 4 + 2 * d, pc + 4]
            elif kind == 'call':
                if 4 <= rn <= 7:
                    bad.add((pc, 'r%d live into a call (argument)' % rn))
                elif rn >= 8:                           # callee-saved: still live after the call
                    work.append(pc + 4)
            elif kind in ('jmp', 'braf'):
                if 4 <= rn <= 7 or kind == 'braf':
                    bad.add((pc, 'r%d live at %s' % (rn, kind)))
            elif kind == 'rts' and rn == 0:
                bad.add((pc, 'r0 live at rts'))
            continue
        if eff(pc) == 'dead':
            continue
        if kind == 'bc':
            work += [pc + 4 + 2 * d, pc + 2]
        else:
            work.append(pc + 2)
    return sorted(bad)


# the uses each stride site may make of its register (the verifier's own table, read off the MK2 code)
STRIDE_USES = {0x09343744: {0x09343748: 'c', 0x0934374a: 'c'},
               0x0934387e: {0x09343886: 'c', 0x09343888: 'c', 0x0934388c: 'e'},      # + the wait loop's add (LINK_OFFS)
               0x09343ce2: {0x09343ce8: 'c', 0x09343cf0: 'c'},
               0x09343f06: {0x09343f0a: 'c', 0x09343f0e: 'c'}}
_g_mk2 = {a: stride_uses(fm.u16, a, STRIDE_USES[a]) for a in T.LINK_STRIDE}
_g_out = {a: stride_uses(lambda x: u16(a_out, x), C(a), {C(p): k for p, k in STRIDE_USES[a].items()}) for a in T.LINK_STRIDE}
check('LINK stride register reuse guard: from each of the 4 stride sites (MK2 and copy) the register is read only by its '
      'shll2 / mul.l and, at 0x0934387e, by the wait loop\'s add 0x0934388c (the only patched reuse) before it is redefined',
      sorted(STRIDE_USES) == sorted(T.LINK_STRIDE) and not any(_g_mk2.values()) and not any(_g_out.values()) and
      [p for u in STRIDE_USES.values() for p, k in u.items() if k == 'e'] == [T.LINK_OFFS], (_g_mk2, _g_out))
# the guard's own test: without the known add it must find exactly that add; a read planted after the mul.l (and a stride
# register passed to a call) must be found at the other sites too
_self1 = stride_uses(fm.u16, 0x0934387e, {0x09343886: 'c', 0x09343888: 'c'})
_plant = dict((a, fm.u16(a)) for a in range(0x09343744, 0x09343760, 2))
_plant[0x0934374c] = 0x306c                                           # sts macl,r0 -> add r6,r0
_self2 = stride_uses(lambda x: _plant.get(x, fm.u16(x)), 0x09343744, STRIDE_USES[0x09343744])
_plant3 = {0x0934374c: 0x6363}                                        # sts macl,r0 -> mov r6,r3
_self3 = stride_uses(lambda x: _plant3.get(x, fm.u16(x)), 0x09343744, STRIDE_USES[0x09343744])
check('reuse guard self-test: it finds the wait loop\'s add 0x0934388c when that add is not declared, and a planted read '
      'of the stride register after the mul.l (add r6,r0 / mov r6,r3 at 0x0934374c)',
      [p for p, _ in _self1] == [0x0934388c] and [p for p, _ in _self2] == [0x0934374c] and
      [p for p, _ in _self3] == [0x0934374c], (_self1, _self2, _self3))

# the copied wait-loop block on the interpreter, players 1..4: r4 at the word read = the MK2 base + 0x158, r11 (the
# master's beat word in the LINK player table) = the 700 table literal + player x stride + 0xa0, and the same table word
# as the 700 twin's block 0x08c17a6c..0x08c17a9a (its r9) - and that block's r4 = the 700 base + 0x130
from sh4emu import CPU as _GCPU


class _LoopStop(Exception):
    pass


def _loop_run(img, entry, slot, base, player, delta=0):
    c = _GCPU(bytearray(img))
    c.r[15] = 0x0c001000
    c.poke32(0x0c001000 + slot, base)
    c.r[1], c.r[12], c.r[13] = player, 0x0c0e0e0e, 0x0c00f000
    got = {}

    def stop(cc):
        got.update(r4=cc.r[4], r9=cc.r[9], r11=cc.r[11])
        raise _LoopStop()
    c.stubs[0x0c00f000] = stop
    c.pc = entry
    try:
        while c.steps < 200:
            c.step()
    except _LoopStop:
        return got, c.steps
    return None, c.steps


_stride = 284 if T.LINK_STRIDE_ON else 292
_lit = u32(a_out, C(0x093439b4))
_lr, _ok = [], _lit == 0x0a8d0150 and fm.u32(0x093439b4) == 0x0c7b6f04 and f7.u32(0x08c17ba8) == 0x0a8d0150
for _p in (1, 2, 3, 4):
    _rb, _ = _loop_run(a_out, C(0x0934387c), 0xb8, 0x11837620, _p)
    _st, _ = _loop_run(f7.d, 0x08c17a6c, 0xac, 0x11837ba0, _p)
    _lr.append((_p, _rb and hex(_rb['r4']), _rb and hex(_rb['r11']), _st and hex(_st['r4']), _st and hex(_st['r9'])))
    _ok = _ok and _rb is not None and _st is not None and _rb['r4'] == 0x11837620 + 0x158 and \
        _rb['r11'] == _lit + _p * _stride + 0xa0 and _st['r4'] == 0x11837ba0 + 0x130 and \
        (not T.LINK_STRIDE_ON or _rb['r11'] == _st['r9'])
check('LINK wait loop on the interpreter (copy %#x..%#x, players 1..4): the word read gets MK2 base + 0x158, the beat word '
      'table + player x %d + 0xa0%s' % (C(0x0934387c), C(0x093438aa), _stride, ' = the 700 twin\'s (whose read is 700 base + '
      '0x130)' if T.LINK_STRIDE_ON else ''), _ok, (hex(_lit), _lr))

# the LINK start: the start wait MK2 0x09343f3a..0x09343f48 waits for the master to reach the
# park beat (table beat > slot + 1) and its bound 0x09343f18 `shlr r2` -> nop (MK2CORE_IDSTART; default 0:
# the MK2's bytes, verified byte for byte below); the sync-master
# loop and its park target (add #1,r12 at 0x09343d40) stay the MK2's.  Static: the copy's halfwords, the MK2 pattern
# (literal halfwords on purpose: not taken from transplant.py), the copy's context, the symbol file's knob.
_IDS, _IDB = 0x09343f3a, 0x09343f18
_IDS_MK2 = [0x6023, 0x88ff, 0x892f, 0xe0c8, 0x600c, 0x06fe, 0x3620, 0x8b20]
_IDS_NEW = [0x70c4, 0x06fe, 0x7601, 0x6023, 0x88ff, 0x892c, 0x3266, 0x8920]
_IDS_CTX = [(0x09343d3e, 0x6ca3), (0x09343d40, 0x7c01), (0x09343e54, 0x0fa6), (0x09343f1e, 0x2422), (0x09343f32, 0xe041),
            (0x09343f34, 0x4008), (0x09343f36, 0x01fe), (0x09343f38, 0x6212), (0x09343f4a, 0xe0f8), (0x09343f4c, 0x7d01),
            (0x09343f8c, 0xd56b), (0x09343f8e, 0x450b), (0x09343f90, 0xe40a), (0x09343f96, 0xa003), (0x09343fa0, 0xe003)]
_ids_on = getattr(T, 'IDSTART_ON', None)
_idsy = S.get('idstart')
_idc, _idbc = C(_IDS), C(_IDB)
_idw = _IDS_NEW if _ids_on else _IDS_MK2
_idbw = 0x0009 if _ids_on else 0x4201
_idgot = [u16(a_out, _idc + 2 * i) for i in range(8)] if _idc else None
check('LINK start wait at %#x (copy %#x): %s; bound at %#x (copy %#x) %s; the MK2 pattern (the loop\'s mov r10,r12 / '
      'add #1,r12, the slot store, the bound store, the table pointer, the timeout count, the 10-tick sleep, the start) '
      'and the copy\'s context unchanged' % (
          _IDS, _idc or 0, 'add #-0x3c,r0 / mov.l @(r0,r15),r6 / add #1,r6 / mov r2,r0 / cmp/eq #-1,r0 / bt / cmp/hi r6,r2 / '
          'bt (MK2CORE_IDSTART on: start at the park beat)' if _ids_on else 'the MK2\'s (MK2CORE_IDSTART=0)',
          _IDB, _idbc or 0, 'nop (2 beats)' if _ids_on else 'shlr r2 (the MK2\'s)'),
      _ids_on is not None and getattr(T, 'IDSTART', None) == _IDS and getattr(T, 'IDSTART_BOUND', None) == _IDB and
      _idc is not None and _idbc == _idc + (_IDB - _IDS) and _idgot == _idw and u16(a_out, _idbc) == _idbw and
      [fm.u16(_IDS + 2 * i) for i in range(8)] == _IDS_MK2 and fm.u16(_IDB) == 0x4201 and
      all(fm.u16(a) == h for a, h in _IDS_CTX) and all(C(a) == _idc + (a - _IDS) for a, _ in _IDS_CTX) and
      all(u16(a_out, C(a)) == h for a, h in _IDS_CTX) and C(0x09343ce0) == _idc - 0x25a and C(0x09343ef6) == _idc - 0x44,
      ([hex(h) for h in _idgot] if _idgot else None, hex(u16(a_out, _idbc)) if _idbc else None))
check('LINK start wait: the symbol file\'s knob = this run\'s (MK2CORE_IDSTART %s), its sites / halfwords = the image\'s'
      % ('on' if _ids_on else 'off'),
      _idsy is not None and _idsy.get('on') == _ids_on and _idsy.get('site') == _idc and _idsy.get('ops') == _idgot == _idw
      and _idsy.get('bound') == _idbc and _idsy.get('bound_op') == u16(a_out, _idbc) == _idbw, _idsy)


# on the interpreter (1): the copied sync-master loop from 0x09343ce0 (the stride multiply, the stack slots) to the start
# wait 0x09343e56, against the stock MK2's own loop with the same inputs - the loop is the MK2's on both settings.  A
# 0-based MK2-layout grid (header 0x1c, 20-byte entries, entry k at 341 + 500 k ms = beat k + 1, Bermuda's),
# FUN_0934c57e -> the entry's ms, FUN_093329c8 -> 0, the seek FUN_09332db8 records its target (r6, 1/150 s) and answers
# 1 (re-seek: the master moved on to the next beat in the table) and then 0 (done).  Want: the master's beat + 1 (the
# park beat N + 2), clamped to the last entry, the stale-beat and no-master paths the same rule on r10.
def ids_run(img, mk2, player, beats, count, r10=7, r12=0x5a5a):
    """beats: the master's table beat word per seek (the first read before the first seek); r10 = the slot +0xc8
    (the previous beat).  Returns (seek targets, entries, stored r10, steps) or an error string."""
    c = _GCPU(bytearray(img))
    A = (lambda a: a) if mk2 else C
    rd = lambda a: struct.unpack_from('<I', img, A(a) - B)[0]
    tbl, gmaster, kfn, f29c8, fseek = rd(0x09343ec8), rd(0x09343ec0), rd(0x09343ecc), rd(0x09343ed0), rd(0x09343ed4)
    SP, CTX, P5, G = 0x0c001000, 0x0c004000, 0x0c005000, 0x0c006000
    stride = (struct.unpack_from('<H', img, A(0x09343ce2) - B)[0] & 0xff) * 4
    c.r[15], c.r[4] = SP, SP + 0xc8
    c.r[9], c.r[11], c.r[12], c.r[14] = player, 0x0c00e000, r12, 0xffffffff
    c.poke32(SP + 0xc8, r10)
    c.poke32(SP + 0xa4, CTX)
    c.poke32(CTX + 0xd4, P5)
    c.poke32(P5 + 0x124, G)
    c.poke32(G + 4, count)
    for k in range(count + 2):
        c.poke32(G + 0x1c + 20 * k + 4, 341 + 500 * k)
    c.poke32(gmaster, player)                    # the sync master = this player: the loop re-seeks while it holds
    bi = iter(beats)
    if player != 0xff:
        c.poke32(phys(tbl) + player * stride, next(bi))
    seeks, ents = [], []

    def kstub(cc):
        ents.append((cc.r[4] - (G + 0x1c)) // 20 if (cc.r[4] - (G + 0x1c)) % 20 == 0 else ('odd', hex(cc.r[4])))
        cc.r[0] = cc.peek32(cc.r[4] + 4)

    def seek(cc):
        seeks.append(cc.r[6])
        nb = next(bi, None)
        if nb is None or player == 0xff:
            cc.r[0] = 0
        else:
            cc.poke32(phys(tbl) + player * stride, nb)
            cc.r[0] = 1
    c.stubs[phys(kfn)] = kstub
    def z29c8(cc):
        cc.r[0] = 0
    c.stubs[phys(f29c8)] = z29c8
    c.stubs[phys(fseek)] = seek
    c.pc = A(0x09343ce0)
    stop = A(0x09343e56)
    try:
        while c.pc != stop:
            c.step()
            if c.steps > 2000:
                return 'step limit'
    except Exception as e:
        return repr(e)
    return seeks, ents, c.peek32(SP + 0xc8), c.steps


_ms150 = lambda k: ((3 * (341 + 500 * k) * 0xcccccccd) >> 32) >> 4      # the loop's ms x 3 / 20 (1/150 s)
# (player, master beats per seek, grid count, slot r10): mid-track, a re-seek, beat 1, the last beats / past the end
# (clamp), a -1 beat word (the slot's r10 instead), no sync master (0xff: r10 alone)
IDS_CASES = [(1, (147, 148), 794, 7), (2, (75, 76), 794, 7), (3, (1, 2), 794, 0), (4, (0, 1), 794, 0),
             (2, (792, 793), 794, 7), (2, (793, 794), 794, 7), (1, (900, 901), 794, 7),
             (3, (0xffffffff,), 794, 5), (0xff, (), 794, 9)]


def ids_want(case, shift=1):
    """the entries the loop must seek: the master beat (or r10) + 1, clamped to the last entry"""
    p, beats, n, r10 = case
    src = [r10] if p == 0xff or beats == (0xffffffff,) else list(beats)
    return [min(b + shift, n - 1) for b in src]


def ids_ok(img, mk2=False):
    rows, ok = [], True
    for case in IDS_CASES:
        r = ids_run(img, mk2, case[0], case[1], case[2], case[3])
        w = ids_want(case)
        last = (case[3] if case[0] == 0xff or case[1] == (0xffffffff,) else case[1][-1])
        good = not isinstance(r, str) and r[1] == w and r[0] == [_ms150(k) for k in w] and r[2] == last
        rows.append((case[0], case[1][:2], r if isinstance(r, str) else r[1], w))
        ok = ok and good
    return ok, rows


_ids_mk2ok, _ids_mk2 = ids_ok(fm.d, True)
_ids_rb, _ids_rows = ids_ok(a_out)
check('LINK start park target on the interpreter (copy %#x..%#x, %d cases: players 1..4 / none, a re-seek, beat 0 / 1, '
      'the last entries and past the end, a -1 beat word): the copied loop and the stock MK2\'s own seek the entry of the '
      'master beat + 1 (= ms x 3 / 20 of 341 + 500 k, the park beat N + 2); the slot keeps the last beat' % (
          C(0x09343ce0), C(0x09343e56), len(IDS_CASES)),
      _ids_rb and _ids_mk2ok, (_ids_rows, _ids_mk2))
# mutants: add #0 (one beat behind when the master crosses during the seek) and
# add #2 in the copy's loop must fail the same check
_ids_mut = []
for _h in (0x7c00, 0x7c02):
    _m = bytearray(a_out)
    struct.pack_into('<H', _m, C(0x09343d40) - B, _h)
    _ids_mut.append((hex(_h), ids_ok(bytes(_m))[0]))
check('LINK start park target mutants (%s at copy %#x) fail the interpreter check' % (
          ' / '.join(h for h, _ in _ids_mut), C(0x09343d40)), _ids_mut and not any(ok for _, ok in _ids_mut), _ids_mut)


# on the interpreter (2): the start wait from 0x09343ef6 (the bound from r2 = 2 beats in ms, the slots, the table
# pointer) to the start 0x09343fa0, the copy against the route B model (MK2CORE_IDSTART on) and the stock MK2's own wait
# against the MK2 model.  Time = the sum of the sleep FUN_0934413c ticks; the sleep stub moves the master's table beat
# word along a schedule and can hand the sync master to another player; FUN_09344138 -> 0.  Models: -1 = start at once
# (no sleep); MK2: table != slot -> the 10-tick sleep, start; route B: table > slot + 1 (unsigned) -> the same; else
# count + 1, past the bound (MK2 r2 / 2, route B r2) start, else a 2-tick sleep, the sync master gone -> start.
def idw_run(img, mk2, player, a0, sched, gm_at=None, bound=1000):
    c = _GCPU(bytearray(img))
    A = (lambda a: a) if mk2 else C
    rd = lambda a: struct.unpack_from('<I', img, A(a) - B)[0]
    gmaster, tbl, fpoll, fsleep = rd(0x09344130), rd(0x09344134), rd(0x09344138), rd(0x0934413c)
    stride = (struct.unpack_from('<H', img, A(0x09343f06) - B)[0] & 0xff) * 4
    SP = 0x0c001000
    c.r[15], c.r[2], c.r[9], c.r[11], c.r[13], c.r[14] = SP, bound, player, 0x0c00e000, 0, 0xffffffff
    c.poke32(SP + 0xc8, a0)
    c.poke32(gmaster, player)
    word = phys(tbl) + (player & 0xff) * stride + 0xa0
    st = {'t': 0, 'sl': []}

    def beat_at(t):
        return [b for t0, b in sched if t0 <= t][-1]
    c.poke32(word, beat_at(0))

    def sleep(cc):
        st['sl'].append(cc.r[4])
        st['t'] += cc.r[4]
        cc.poke32(word, beat_at(st['t']))
        if gm_at is not None and st['t'] >= gm_at:
            cc.poke32(gmaster, (player + 1) & 0xff)
        cc.r[0] = 0

    def poll(cc):
        cc.r[0] = 0
    c.stubs[phys(fsleep)] = sleep
    c.stubs[phys(fpoll)] = poll
    c.pc = A(0x09343ef6)
    stop = A(0x09343fa0)
    try:
        while c.pc != stop:
            c.step()
            if c.steps > 60000:
                return 'step limit'
    except Exception as e:
        return repr(e)
    return st['t'], (st['sl'][-1] if st['sl'] else None), c.r[13]


def idw_model(rb, player, a0, sched, gm_at=None, bound=1000):
    if player == 0xff:
        return 0, None, 0
    t, n, last = 0, 0, None
    lim = bound if rb else bound >> 1
    while True:
        tb = [b for t0, b in sched if t0 <= t][-1]
        if tb == 0xffffffff:
            return t, last, n
        if (tb > ((a0 + 1) & 0xffffffff)) if rb else (tb != a0):
            return t + 10, 10, n
        n += 1
        if n > lim:
            return t, last, n
        t += 2
        last = 2
        if gm_at is not None and t >= gm_at:
            return t, last, n


M1 = 0xffffffff
# (player, slot beat a0, [(t from, table beat)], sync master gone at t)
IDW_CASES = [(1, 147, [(0, 147), (100, 148), (600, 149)], None),    # the park beat 149 at 600 (MK2: 148 at 100)
             (2, 147, [(0, 147), (100, 148), (600, 149)], None),
             (3, 147, [(0, 147), (100, 148), (600, 149)], None),
             (4, 147, [(0, 147), (100, 148), (600, 149)], None),
             (2, 147, [(0, 148), (300, 149)], None),                  # the table one beat on at entry
             (2, 147, [(0, 149)], None),                              # already at the park beat: at once
             (2, 147, [(0, M1)], None),                               # no master beat: at once, no sleep
             (2, 147, [(0, 147)], None),                              # the master never moves: the bound
             (2, 147, [(0, 147)], 50),                                # the sync master changes
             (2, 147, [(0, 147), (100, 146), (800, 149)], None),      # the beat goes back (MK2 starts, route B waits)
             (2, M1, [(0, 0), (200, 1)], None),                       # no beat in the slot, table 0 then 1
             (0xff, 147, [(0, 147)], None)]                           # no sync master


def idw_ok(img, mk2, rb):
    rows, ok = [], True
    for p, a0, sch, gm in IDW_CASES:
        r = idw_run(img, mk2, p, a0, sch, gm)
        w = idw_model(rb, p, a0, sch, gm)
        rows.append((p, a0, sch[-1][1], r, w))
        ok = ok and r == w
    return ok, rows


_idw_mk2ok, _idw_mk2 = idw_ok(fm.d, True, False)
_idw_rbok, _idw_rows = idw_ok(a_out, False, bool(_ids_on))
# the models differ where they must: the park beat case, the bound, the beat going back, table 0 with no slot beat
_idw_diff = [i for i, (p, a0, sch, gm) in enumerate(IDW_CASES) if idw_model(True, p, a0, sch, gm) != idw_model(False, p, a0, sch, gm)]
check('LINK start wait on the interpreter (copy %#x..%#x, %d cases: the park beat, players 1..4 / none, a late table, '
      'already there, -1, the bound, the sync master changing, a beat going back, no slot beat): the copy = the %s model, '
      'the stock MK2\'s own wait = the MK2 model; the models differ in cases %s' % (
          C(0x09343ef6), C(0x09343fa0), len(IDW_CASES), 'route B (start at the park beat, bound 2 beats)' if _ids_on
          else 'MK2', _idw_diff),
      _idw_rbok and _idw_mk2ok and _idw_diff == [0, 1, 2, 3, 4, 7, 9, 10], (_idw_rows, _idw_mk2))
# mutants (on): the MK2's wait, the single bound, cmp/hs (start at the master's next beat), add #2,r6 (one beat late);
# off: the route B wait must fail the MK2 model
_idw_mut = []
_muts = ([('mk2 wait', [(_IDS + 2 * i, h) for i, h in enumerate(_IDS_MK2)]), ('bound shlr', [(_IDB, 0x4201)]),
          ('cmp/hs', [(_IDS + 12, 0x3262)]), ('add #2', [(_IDS + 4, 0x7602)])] if _ids_on
         else [('route B wait', [(_IDS + 2 * i, h) for i, h in enumerate(_IDS_NEW)] + [(_IDB, 0x0009)])])
for _name, _pl in _muts:
    _m = bytearray(a_out)
    for _a, _h in _pl:
        struct.pack_into('<H', _m, C(_a) - B, _h)
    _idw_mut.append((_name, idw_ok(bytes(_m), False, bool(_ids_on))[0]))
check('LINK start wait mutants (%s) fail the interpreter check' % ' / '.join(n for n, _ in _idw_mut),
      _idw_mut and not any(ok for _, ok in _idw_mut), _idw_mut)
# GETTRACK by list position. MK2CORE_FWDWALK=0: the stub (id -1, return 0, no DB request) over
# the function, its 6 callers still on it. MK2CORE_FWDWALK=1: the MK2 body, the forward /
# resolve callers on it, the 2 backward (pos-1) callers on the shim gt_none (the same stub); the stub test runs on that
from sh4emu import CPU as _GCPU
gt = tuple(u16(a_out, C(T.GT_STUB) + 2 * i) for i in range(9))
gsrc = tuple(fm.u16(T.GT_STUB + 2 * i) for i in range(9))
gref = [a for (lo, hi), nlo in spans.items() for a in range(nlo, nlo + (hi - lo) - 3, 4)
        if struct.unpack_from('<I', a_out, a - B)[0] == C(T.GT_STUB)]
_gpool = {pc: C(p) for pc, p in T.GT_CALLERS.items()}
# The symbol file records the knobs the image was built with: a verify run with other ones
# fails here instead of checking the wrong expectations
_gsy = S.get('gettrack') or {}
_gknob = _gsy.get('fwd') == T.FWD_ON and bool(_gsy.get('backwalk')) == T.BACK_ON
_gn = []
if T.FWD_ON:
    _gnone = L.get('gt_none')
    if _gnone is not None:
        _gn = [a for (lo, hi), nlo in spans.items() for a in range(nlo, nlo + (hi - lo) - 3, 4)
               if struct.unpack_from('<I', a_out, a - B)[0] == _gnone]
    _glive = [p for p in T.GT_CALLERS if p not in T.GT_INERT]
    _body = [hex(a) for a in range(T.GT_STUB, 0x0932b914)
             if a_out[C(a) - B] != fm.d[a - B] and not (0x0932b826 <= a < 0x0932b84c)]
    check('GETTRACK by position %#x (copy %#x): the real MK2 body (MK2CORE_FWDWALK=1; only its pool words differ), its '
          'callers %s on it, %s' % (
              T.GT_STUB, C(T.GT_STUB), ' '.join('%#x' % p for p in _glive),
              'the backward (pos-1) callers %s on gt_none %s' % (' '.join('%#x' % p for p in T.GT_INERT),
                                                                  '(missing)' if _gnone is None else hex(_gnone))
              if T.GT_INERT else 'no gt_none (MK2CORE_BACKWALK=1: the backward walk live, all 6 as the stock 700)'),
          gsrc == T.GT_OLD and gt == T.GT_OLD and not _body and _gknob and
          sorted(gref) == sorted(_gpool[p] for p in _glive) and
          sorted(_gn) == sorted(_gpool[p] for p in T.GT_INERT) and (_gnone is None) == (not T.GT_INERT) and
          all(fm.u32(T.GT_CALLERS[p]) == T.GT_STUB for p in T.GT_CALLERS),
          (_body[:6], [hex(a) for a in gref], [hex(a) for a in _gn], _gsy.get('fwd'), _gsy.get('backwalk')))
    _gentry = _gnone
else:
    check('GETTRACK by position %#x: stub (id -1, ret 0), its 6 callers still on it' % T.GT_STUB,
          gsrc == T.GT_OLD and gt == T.GT_NEW and len(gref) == 6 and _gknob, (gt, [hex(a) for a in gref]))
    _gentry = C(T.GT_STUB)
if _gentry is not None:                    # (MK2CORE_BACKWALK=1: no stub in the image; the backward checks below)
    _g = _GCPU(bytearray(a_out))
    _P = 0x0c000100
    for _i in range(4):
        _g.poke32(_P - 4 + 4 * _i, 0xaaaaaaaa)
    _g.r[15] = 0x0c001000
    _g.writes.clear()
    try:
        _r = _g.call(_gentry, (0x0c002000, 2, 0x55, _P), max_steps=40)
    except Exception as _e:                # (not a stub: an image built with other MK2CORE_FWDWALK / BACKWALK knobs)
        _r = repr(_e)
    _w = [w for w in _g.writes if not (0x0c000c00 <= w[0] < 0x0c001000)]
    check('GETTRACK "no track" stub (%s %#x) on the interpreter: r0 0, writes [P] = 0x00020100 (bytes 00 01 02 00), [P+4] = '
          '-1, nothing else' % ('gt_none' if T.FWD_ON else 'GT_STUB', _gentry),
          _r == 0 and _w == [(_P, 4, 0x00020100), (_P + 4, 4, 0xffffffff)] and _g.peek32(_P - 4) == 0xaaaaaaaa and
          _g.peek32(_P + 8) == 0xaaaaaaaa and _g.steps <= 9, (_r, _w, _g.steps))

# CONTINUE auto-advance: the MidManager state-2
# case (MK2 0x093321f4) asks the 700 DB server for the list's next track: request 0x3fc (the MK2's 0x3fe is the 700's CD
# 'first song'), the builder's callers the case and GETTRACK's own bsr (dead behind GT_STUB's rts with MK2CORE_FWDWALK=0,
# live with 1: the same request), the list context it writes = the 700's 0x0a8be60c.. (manual.py MANUAL_GLOB), the list
# position setter MK2 0x09443eee = the 700's 0x08cf98e8
_aab = C(T.AA_BUILDER)
import array as _array
_wo = _array.array('I', a_out[:len(a_out) & ~3])
assert sys.byteorder == 'little'
_lit = [B + 4 * i for i, v in enumerate(_wo) if v == _aab]
_bsr = []
for (lo, hi), nlo in spans.items():
    for a in range(nlo, nlo + (hi - lo) - 1, 2):
        op = u16(a_out, a)
        if op >> 12 == 0xb:
            d = op & 0xfff
            if a + 4 + 2 * (d - 0x1000 if d & 0x800 else d) == _aab:
                _bsr.append(a)
check('GETTRACK request %#x: MK2 0x71fe (msg+8 = 0x3fe) -> 0x71fc (0x3fc, the 700 server\'s GETTRACK) for every live '
      'caller (%s)' % (T.GT_REQ, 'both walks' if T.BACK_ON else 'the backward walk on gt_none' if T.FWD_ON else 'GT_STUB'),
      fm.u16(T.GT_REQ) == T.GT_REQ_OLD == 0x71fe and u16(a_out, C(T.GT_REQ)) == T.GT_REQ_NEW == 0x71fc and
      ((gt == T.GT_OLD and sorted(_gn) == sorted(_gpool[p] for p in T.GT_INERT)) if T.FWD_ON else gt == T.GT_NEW),
      hex(u16(a_out, C(T.GT_REQ))))
check('the builder %#x (copy %#x): referenced only by the case\'s pool word %#x and the bsr at %#x in GETTRACK (live: '
      'MK2CORE_FWDWALK / dead behind GT_STUB\'s rts)' % (T.AA_BUILDER, _aab, T.AA_CALLERS[0], T.AA_GT_BSR),
      _lit == [C(a) for a in T.AA_CALLERS] and _bsr == [C(T.AA_GT_BSR)] and
      C(T.GT_STUB) < C(T.AA_GT_BSR) < C(T.GT_STUB) + 0x1aa and fm.u16(T.AA_GT_BSR) >> 12 == 0xb and
      u16(a_out, C(T.AA_GT_BSR)) == fm.u16(T.AA_GT_BSR),
      ([hex(a) for a in _lit], [hex(a) for a in _bsr]))
_lc = (u32(a_out, C(0x093323cc)), u32(a_out, C(0x093323d0)), u32(a_out, C(0x093449e0)))
check('the case\'s list context words -> 0x0a8be614 (position) / 0x0a8be60c (key); the load handler\'s list position setter '
      '(MK2 0x09443eee) -> the 700\'s 0x08cf98e8', fm.u32(0x093323cc) == 0x0c7a493c and fm.u32(0x093323d0) == 0x0c7a4934 and
      fm.u32(0x093449e0) == 0x09443eee and _lc == (0x0a8be614, 0x0a8be60c, 0x08cf98e8), [hex(x) for x in _lc])
from fw import APP as _APP
_s7 = open(_APP['700'], 'rb').read()
_AA_OS = dict(get_mpf=0x08e02ff8, memset=0x08e1d954, tid=0x08dff95c, time=0x08e03318, snd=0x08e0136c)
_AB, _AO, _ASP = 0x0c010000, 0x0c020000, 0x0c03f000


def aa_req(img, entry, seq_off):
    """the GETTRACK builder on the interpreter: the one message it sends (0x70 bytes), sequence word, pending flag"""
    c = _GCPU(bytearray(img))
    sent = []

    def get_mpf(c):
        ok = c.r[4] == 0x77 and c.r[6] == 10000
        c.poke32(c.r[5], _AB); c.r[0] = 0 if ok else 0xffffffce

    def memset(c):
        for i in range(c.r[6]):
            c.wb(c.r[4] + i, c.r[5])
        c.r[0] = c.r[4]

    def tid(c):
        c.poke32(c.r[4], 0x1d); c.r[0] = 0

    def tim(c):
        c.poke32(c.r[4], 0x1111); c.poke32(c.r[4] + 4, 0x2222); c.r[0] = 0

    def snd(c):
        sent.append((c.r[4], [c.peek32(c.r[5] + o) for o in range(0, 0x70, 4)])); c.r[0] = 0
    c.stubs = {_AA_OS['get_mpf']: get_mpf, _AA_OS['memset']: memset, _AA_OS['tid']: tid, _AA_OS['time']: tim,
               _AA_OS['snd']: snd}
    for i in range(0x70):
        c.wb(_AB + i, 0xa5)
    c.poke32(_AO + 0x18, 0x77); c.poke32(_AO + 0x1c, 0x66); c.poke32(_AO + seq_off, 41)
    c.r[15] = _ASP
    for i, v in enumerate((0x3c0, 0x3c4, 0x3c8, 0x3cc)):
        c.poke32(_ASP + 4 * i, v)
    r0 = c.call(entry, (_AO, 7, 0x00020103), max_steps=2000)
    return r0, sent, c.peek32(_AO + seq_off), c.peek32(_AO + seq_off + 4)


_q7 = aa_req(_s7, 0x08c0082c, 0x78c)
_qr = aa_req(a_out, C(T.AA_BUILDER), 0x790)
check('GETTRACK builder on the interpreter: route B (%#x) sends the stock 700 builder 0x08c0082c\'s message word for word '
      '(0x70 bytes, msg+8 = 0x3fc), to the same mailbox, the same sequence (42) and pending flag' % C(T.AA_BUILDER),
      len(_q7[1]) == len(_qr[1]) == 1 and _qr[1] == _q7[1] and _qr[1][0][1][2] == 0x3fc and
      (_qr[0], _qr[2], _qr[3]) == (_q7[0], _q7[2], _q7[3]) == (0, 42, 1),
      (_qr[0], _q7[0], [(i * 4, hex(a), hex(b)) for i, (a, b) in enumerate(zip(_qr[1][0][1], _q7[1][0][1])) if a != b]
       if _qr[1] and _q7[1] else (_qr[1], _q7[1])))
# MK2CORE_FWDWALK=1: the real GETTRACK and its six call sites on the interpreter
if T.FWD_ON:
    # (a) the real GETTRACK = the stock 700's twin 0x08c011be (same code, its builder 0x08c0082c / reply wait
    # 0x08c00cc6): one 0x70-byte request (msg+8 = 0x3fc, +0x24 key type, +0x2c position, +0x30.. list context), the
    # reply's key / id into param_4 (id -1 past the list's count), the message block released, ctx+0xa4 13 -> 0; the CD
    # source answer -0x18 without a request; a reply timeout with the caller's abort callback -> its r0 back, param_4
    # untouched, ctx+0xa4 left 13 (the stock's own stale-slot path)
    _OS2 = dict(_AA_OS, rcv=0x08e0148c, rel=0x08e03130)
    assert u32(a_out, C(0x0932b408)) == f7.u32(0x08c00e5c) == _OS2['rcv'] and \
        u32(a_out, C(0x0932b404)) == f7.u32(0x08c00e58) == _OS2['rel'] and \
        u32(a_out, C(0x0932b828)) == f7.u32(0x08c0127c) == 0x08cf9d10, 'GETTRACK: OS / deck mappings'
    _GO, _GSP, _GOUT, _GCB, _GAB, _GREP = 0x0c020000, 0x0c03f000, 0x0c030000, 0x0c0e0000, 0x0c010000, 0x0c018000

    def gt_cpu(img, reply, log, cd=0):
        """an interpreter on img with the builder's OS calls, the reply wait (one reply, or E_TMOUT for None), the
        message release and the caller's abort callback (r0 1) stubbed; ctx 0x0a8bcdfc+0x1858 (CD source) = cd"""
        c = _GCPU(bytearray(img))
        log.update(sent=[], rel=[], rcv=[], cb=0)

        def get_mpf(c):
            c.poke32(c.r[5], _GAB); c.r[0] = 0

        def memset(c):
            for i in range(c.r[6]):
                c.wb(c.r[4] + i, c.r[5])
            c.r[0] = c.r[4]

        def tid(c):
            c.poke32(c.r[4], 0x1d); c.r[0] = 0

        def tim(c):
            c.poke32(c.r[4], 0x1111); c.poke32(c.r[4] + 4, 0x2222); c.r[0] = 0

        def snd(c):
            log['sent'].append((c.r[4], [c.peek32(c.r[5] + o) for o in range(0, 0x70, 4)])); c.r[0] = 0

        def rcv(c):
            log['rcv'].append((c.r[4], c.r[6]))
            if reply is None:
                c.r[0] = 0xffffffce                              # E_TMOUT
                return
            for i, v in enumerate(reply):
                c.poke32(_GREP + 4 * i, v)
            c.poke32(c.r[5], _GREP); c.r[0] = 0

        def rel(c):
            log['rel'].append((c.r[4], c.r[5])); c.r[0] = 0

        def cb(c):
            log['cb'] += 1; c.r[0] = 1
        c.stubs = {_OS2['get_mpf']: get_mpf, _OS2['memset']: memset, _OS2['tid']: tid, _OS2['time']: tim,
                   _OS2['snd']: snd, _OS2['rcv']: rcv, _OS2['rel']: rel, _GCB: cb}
        c.poke32(0x0a8bcdfc + 0x1858, cd)
        c.poke32(_GO + 0x18, 0x77); c.poke32(_GO + 0x1c, 0x66)
        c.r[15] = _GSP
        return c

    def gt_run(img, entry, seq_off, pos, reply, cd=0):
        log = {}
        c = gt_cpu(img, reply, log, cd)
        c.poke32(_GO + seq_off, 41); c.poke32(_GO + 0xa4, 0x5a)
        for i in range(3):
            c.poke32(_GOUT + 4 * i, 0xaaaaaaaa + 0x11111111 * i)
        for i, v in enumerate((0x3c0, 0x3c4, 0x3c8, 0x3cc, _GCB)):
            c.poke32(_GSP + 4 * i, v)
        r0 = c.call(entry, (_GO, pos, 0x00020103, _GOUT), max_steps=5000)
        return (r0, log['sent'], tuple(c.peek32(_GOUT + 4 * i) for i in range(3)), c.peek32(_GO + seq_off),
                c.peek32(_GO + seq_off + 4), c.peek32(_GO + 0xa4), log['rel'], log['rcv'], log['cb'])
    _rq1 = [0] * 28
    _rq1[2], _rq1[6] = 0x3fd, 0x99
    _rq1[9:16] = [0x00010302, 1234, 0x4444, 8, 12, 0xbbbb, 0xdddd]
    _rq2 = [0] * 28
    _rq2[2], _rq2[6], _rq2[9], _rq2[10] = 0x3fd, 0x99, 0x00020100, 0xffffffff
    _rq3 = list(_rq1)
    _rq3[13] = 7                                          # count 7 < position 8: the id is dropped to -1
    _want = {'id 1234': (0, (0x00010302, 1234)), 'id -1': (0, (0x00020100, 0xffffffff)),
             'position past the count': (0, (0x00010302, 0xffffffff)), 'CD source': (0xffffffe8, None),
             'reply timeout, caller aborts': (1, None)}
    for _nm, _rp, _cd in (('id 1234', _rq1, 0), ('id -1', _rq2, 0), ('position past the count', _rq3, 0),
                          ('CD source', _rq1, 1), ('reply timeout, caller aborts', None, 0)):
        _a = gt_run(_s7, 0x08c011be, 0x78c, 8, _rp, _cd)
        _b = gt_run(a_out, C(T.GT_STUB), 0x790, 8, _rp, _cd)
        _wr, _wo2 = _want[_nm]
        _ok = (_a == _b and _b[0] == _wr and
               (_b[2][:2] == _wo2 if _wo2 else _b[2][:2] == (0xaaaaaaaa, 0xbbbbbbbb)) and _b[2][2] == 0xcccccccc and
               (len(_b[1]) == (0 if _cd else 1)) and
               (not _b[1] or (_b[1][0][1][2] == 0x3fc and _b[1][0][1][11] == 8 and _b[1][0][1][9] == 0x00020103 and
                              _b[1][0][1][12:16] == [0x3c0, 0x3c4, 0x3c8, 0x3cc])) and
               _b[5] == (0x5a if _cd else 13 if _rp is None else 0))
        check('GETTRACK on the interpreter, %s: route B (%#x) = the stock 700 twin 0x08c011be (request, param_4, r0, '
              'sequence / pending, ctx+0xa4, release, reply wait)' % (_nm, C(T.GT_STUB)), _ok,
              (hex(_b[0]), [hex(x) for x in _b[2]], hex(_b[5]), [i for i in range(9) if _a[i] != _b[i]]))
    # (b) the six call sites, each run from the caller's `mov r0,r6` (after FUN_09445c36's key type) to just after its
    # stack clean-up: the forward ones (fill walk pos+1, forward no-file skip pos+1) and the resolve ones (the job's own
    # position) send one 0x3fc request with that position and take the reply's key / id; the backward ones (fill walk
    # pos-1, backward skip pos-1): MK2CORE_BACKWALK=1 the same with position - 1 (list position 5 and 2), =0 gt_none: no
    # request, id -1, r0 0
    _CTXW = [0x3c0, 0x3c4, 0x3c8, 0x3cc]
    # site: (start, end, kind, obj reg, fpscr mask reg, callback reg, position (where), param_4 (where), list context)
    _SF = {0x09325b6e: (0x09325b46, 0x09325b7c, 'resolve', 14, 12, None, ('obj', 0xcc), ('sp', 8), ('reg', 13)),
           0x09326006: (0x09325fda, 0x09326014, 'forward', 8, 11, 10, ('reg', 14), ('sp', 0x7c), ('obj', 0x40)),
           0x093276f6: (0x093276c8, 0x09327704, 'backward', 9, 13, None, ('sp', 0x158), ('ptr', 0x144), ('obj', 0x40)),
           0x09328852: (0x09328828, 0x09328870, 'resolve', 11, 14, None, ('obj', 0xcc), ('sp', 0x3c), ('reg', 12)),
           0x09328b46: (0x09328b20, 0x09328b54, 'backward', 9, 13, 11, ('reg', 14), ('reg', 10), ('obj', 0x40)),
           0x0932909a: (0x09329074, 0x093290a8, 'forward', 9, 13, 11, ('reg', 14), ('reg', 10), ('obj', 0x40))}
    assert set(_SF) == set(T.GT_CALLERS) and {p for p in _SF if _SF[p][2] == 'backward'} == set(T.GT_BACK)
    _GPOS = {'forward': 1, 'resolve': 0, 'backward': -1}
    for _site, _pos in sorted((s_, p_) for s_ in _SF for p_ in ((5, 2) if _SF[s_][2] == 'backward' and T.BACK_ON else (5,))):
        _st, _en, _kind, _ro, _rm, _rc, _ph, _oh, _ch = _SF[_site]
        _live = _kind != 'backward' or T.BACK_ON
        _log = {}
        c = gt_cpu(a_out, _rq1, _log)
        c.r[0] = 0x00020103; c.r[_ro] = _GO; c.r[_rm] = 0xffe7ffff
        if _rc is not None:
            c.r[_rc] = _GCB
        c.poke32(_GO + 0x790, 41)
        _cb = _GO + _ch[1] if _ch[0] == 'obj' else _GO + 0x200
        if _ch[0] == 'reg':
            c.r[_ch[1]] = _cb
        for i, v in enumerate(_CTXW):
            c.poke32(_cb + 4 * i, v)
        {'obj': lambda: c.poke32(_GO + _ph[1], _pos), 'reg': lambda: c.r.__setitem__(_ph[1], _pos),
         'sp': lambda: c.poke32(_GSP + _ph[1], _pos)}[_ph[0]]()
        _op = _GSP + _oh[1] if _oh[0] == 'sp' else _GOUT
        if _oh[0] == 'ptr':
            c.poke32(_GSP + _oh[1], _GOUT)
        elif _oh[0] == 'reg':
            c.r[_oh[1]] = _GOUT
        c.poke32(_op, 0xaaaaaaaa); c.poke32(_op + 4, 0xbbbbbbbb)
        c.call(C(_st), (), max_steps=6000, pr=C(_en))
        _out = (c.peek32(_op), c.peek32(_op + 4))
        if not _live:
            _ok = (not _log['sent'] and not _log['rcv'] and _out == (0x00020100, 0xffffffff) and c.r[0] == 0 and
                   L.get('gt_none', -1) in c.trace and C(T.GT_STUB) not in c.trace and c.r[5] == _pos - 1)
            _det = ([hex(x) for x in _out], hex(c.r[5]))
        else:
            _m = _log['sent'][0][1] if len(_log['sent']) == 1 else None
            _ok = (_m is not None and _m[2] == 0x3fc and _m[9] == 0x00020103 and _m[11] == _pos + _GPOS[_kind]
                   and _m[12:16] == _CTXW and _out == (0x00010302, 1234) and C(T.GT_STUB) in c.trace and
                   L.get('gt_none') not in c.trace)
            _det = ([hex(x) for x in _out], _m and [hex(x) for x in _m[8:16]])
        check('GETTRACK caller %#x (copy %#x, %s, list position %d) on the interpreter: %s' % (
            _site, C(_site), _kind, _pos, 'gt_none: no request, id -1, r0 0 (position %d passed)' % (_pos - 1)
            if not _live else 'one 0x3fc request for position %d with the job\'s list context, the reply\'s key / id 1234 '
            'back' % (_pos + _GPOS[_kind])), _ok and c.r[15] == _GSP, _det)
    if T.BACK_ON:
        # (c) the backward callers' guards, run from
        # the list position load to the call preparation or the 'no neighbour' join: position 0 / 1 = the first list
        # track (positions are 1-based) -> no request, the id slot -1 (LAB_09328526/30 -> 09328538 in the fill walk,
        # LAB_09328fa4/ae -> 09328fb6 in the skip: +0x30 = 1 / the reply, no backward data); 2 / 5 -> the GETTRACK call
        def frag_run(c, start, stops, steps=200):
            c.pc, c.pr, c.steps, c.trace = start, 0x0ffffff0, 0, []
            while c.pc not in stops:
                c.step()
                if c.steps > steps:
                    raise RuntimeError('fragment %#x: step limit at %#x' % (start, c.pc))
            return c.pc
        # site: (fragment start, call preparation, position 1 label, position 0 label, 'no neighbour' join, id slot)
        _BG = {0x093276f6: (0x09327694, 0x093276a8, 0x09328526, 0x09328530, 0x09328538, 0xbc),
               0x09328b46: (0x09328ae6, 0x09328b04, 0x09328fa4, 0x09328fae, 0x09328fb6, 0x94)}
        assert set(_BG) == set(T.GT_BACK)
        for _site, (_st, _call, _l1, _l0, _join, _ids) in sorted(_BG.items()):
            _res = {}
            for _pos in (0, 1, 2, 5):
                c = _GCPU(bytearray(a_out))
                c.r[15] = _GSP
                c.poke32(_GSP + 56, _pos); c.poke32(_GSP + _ids, 0x12345678)
                _end = frag_run(c, C(_st), {C(_call), C(_join)})
                _res[_pos] = (_end, c.peek32(_GSP + _ids), C(_l1) in c.trace, C(_l0) in c.trace)
            _ok = (_res[0] == (C(_join), 0xffffffff, False, True) and _res[1] == (C(_join), 0xffffffff, True, False) and
                   _res[2] == _res[5] == (C(_call), 0x12345678, False, False))
            check('GETTRACK backward caller %#x (copy %#x): its guard on the interpreter - list position 0 / 1 -> no '
                  'request, id slot -1 (the \'no neighbour\' join %#x); 2 / 5 -> the call (%#x)' % (
                      _site, C(_site), C(_join), C(_call)), _ok,
                  {k: (hex(v[0]), hex(v[1]), v[2], v[3]) for k, v in _res.items()})
        # (d) after a hit: serial - 1 (1 wraps to 0xff), position - 1, the reply's key / id into the walk record =
        # the stock 700's own fragments (FUN_08bfbafa's fill walk 0x08bfd906.., FUN_08bfe8d2's skip 0x08bfed82..)
        # site: (rb fragment MK2 start, end, stock start, end, reply key/id at sp+, needs r8 = 1)
        _SW = {0x093276f6: (0x09327712, 0x09327744, 0x08bfd906, 0x08bfd938, 0xb8, False),
               0x09328b46: (0x09328b62, 0x09328b8c, 0x08bfed82, 0x08bfedac, 0x90, True)}
        assert set(_SW) == set(T.GT_BACK)

        def sw_run(img, start, end, serial, r8, kid):
            c = _GCPU(bytearray(img))
            c.r[15] = _GSP
            if r8:
                c.r[8] = 1
            c.poke32(_GSP + 52, serial); c.poke32(_GSP + 56, 9)
            c.poke32(_GSP + kid, 0x00010302); c.poke32(_GSP + kid + 4, 1234)
            c.poke32(_GSP + 60, 0xaaaaaaaa); c.poke32(_GSP + 64, 0xbbbbbbbb)
            frag_run(c, start, {end})
            return (c.peek32(_GSP + 52), c.peek32(_GSP + 56), c.peek32(_GSP + 60), c.peek32(_GSP + 64), c.r[15])
        for _site, (_ms, _me, _ss, _se, _kid, _r8) in sorted(_SW.items()):
            _rr = {}
            for _ser in (1, 2, 0x80, 0xff):
                _rr[_ser] = (sw_run(a_out, C(_ms), C(_me), _ser, _r8, _kid), sw_run(_s7, _ss, _se, _ser, _r8, _kid))
            _ok = (all(a == b for a, b in _rr.values()) and
                   all(_rr[k][0] == (v, 8, 0x00010302, 1234, _GSP) for k, v in ((1, 0xff), (2, 1), (0x80, 0x7f), (0xff, 0xfe))))
            check('GETTRACK backward caller %#x (copy %#x): after a hit, serial - 1 (1 -> 0xff, 2 -> 1, 0x80 -> 0x7f, 0xff -> '
                  '0xfe), position 9 -> 8, the reply\'s key / id into the walk record = the stock 700 fragment %#x' % (
                      _site, C(_site), _ss), _ok,
                  {k: ([hex(x) for x in a], [hex(x) for x in b]) for k, (a, b) in _rr.items()})
_RC, _RSP, _RREP, _RSUB, _LCX =0x0c100000, 0x0c13f000, 0x0c120000, 0x0c110000, (0x0a8be600, 0x0a8be660)


def aa_case(img, start, wait, rel, ack, loop, phase_off, reply):
    """the state-2 case after its request (the reply wait on): list context writes, status words, the ack block"""
    c = _GCPU(bytearray(img))
    out = {}

    def w(c):
        c.poke32(c.r[6], _RREP); out['wait'] = (c.r[4], c.r[5]); c.r[0] = 0

    def lock(c):
        out['lock'] = 1; c.r[0] = 0x5a

    def unlock(c):
        out['unlock'] = c.r[4]; c.r[0] = 0

    def release(c):
        out['rel'] = (c.r[4], c.r[5]); c.r[0] = 0

    def a(c):
        out['ack'] = (c.r[4] - _RC, c.r[5] - _RC, [c.peek32(c.r[5] + o) for o in range(0, 0x70, 4)])
        c.pr = 0x0ffffff0

    def lp(c):
        out['loop'] = 1
    c.stubs = {wait: w, 0x08cfc160: lock, 0x08cfc186: unlock, rel: release, ack: a, loop: lp}
    for o in range(0, 0x600, 4):
        c.poke32(_RC + o, 0xc0000000 | o)
    for o in range(0x104, 0x174, 4):
        c.poke32(_RC + o, 0x5ca1e000 | o)
    c.poke32(_RC + 28, _RSUB)
    for i, v in enumerate(reply):
        c.poke32(_RREP + 4 * i, v)
    for x in range(_LCX[0], _LCX[1], 4):
        c.poke32(x, 0xeeeeeeee)
    c.r[15] = _RSP; c.r[13] = _RC; c.r[12] = 8; c.r[10] = 0; c.r[11] = 0xffe7ffff
    c.writes.clear()
    c.call(start, (), max_steps=3000)
    lc = sorted((x, n, v) for x, n, v in c.writes if _LCX[0] <= x < _LCX[1])
    st = [c.peek32(_RC + o) for o in (0x10c, 0x12c, 0x130, 0x134, 0x13c, 0x144, phase_off)]
    other = sorted({hex(x) for x, n, v in c.writes if not (_RC <= x < _RC + 0x600 or _RSP - 0x400 <= x < _RSP + 0x40 or
                                                         _LCX[0] <= x < _LCX[1])})
    return out, lc, st, other


# a 700-format 0x3fc reply (FUN_08b885ac fills it): +0x24 key word (player 2, slot 3 USB, type 1), +0x28 id 1234, +0x2c attr
# word, +0x30 new position, +0x34 count, +0x38 / +0x3c attributes; and the server's id -1 answer (no next track)
_rp1 = [0] * 28
_rp1[2], _rp1[6] = 0x3fd, 0x99
_rp1[9:16] = [0x00010302, 1234, 0x4444, 8, 12, 0xbbbb, 0xdddd]
_rp2 = [0] * 28
_rp2[2], _rp2[6], _rp2[9], _rp2[10] = 0x3fd, 0x99, 0x00020100, 0xffffffff
for _nm, _rp in (('a 700 0x3fc reply (id 1234, position 8)', _rp1), ('the server\'s id -1 answer', _rp2)):
    _c7 = aa_case(_s7, 0x08c078c0, 0x08c00d56, 0x08c00d8a, 0x08c080c8, 0x08c03ca4, 0x264, _rp)
    _cr = aa_case(a_out, C(0x09332274), C(0x0932b302), C(0x0932b336), C(T.ACK_FN), C(0x0932e590), 0x294, _rp)
    _keys = ('ack', 'rel', 'unlock', 'lock', 'wait')
    _ok = (_cr[1] == _c7[1] and {w[0] for w in _c7[1]} >= {0x0a8be60c, 0x0a8be610, 0x0a8be614} and _cr[2] == _c7[2] and
           _c7[2][-1] == 10 and all(_cr[0].get(k) == _c7[0].get(k) for k in _keys) and _c7[0]['ack'][1] == 0x104 and
           not _cr[3] and not _c7[3])
    check('the state-2 case on the interpreter, %s: route B (%#x) = the stock 700 case 0x08c078c0 - the same list context '
          'writes 0x0a8be60c..0x0a8be650 (halfword included), status words and phase 10, ack block ctx+0x104, release / '
          'lock / unlock, no write outside the context, stack and list context' % (_nm, C(0x09332274)), _ok,
          ([(hex(x), n, hex(v)) for x, n, v in _cr[1]], [(hex(x), n, hex(v)) for x, n, v in _c7[1]],
           [hex(x) for x in _cr[2]], [hex(x) for x in _c7[2]], _cr[3], _c7[3],
           [k for k in _keys if _cr[0].get(k) != _c7[0].get(k)]))

# The deck's own list record: MK2 0x0c7a46ec = the 700's 0x0a8be400 (record 2 of
# 0x0a8be3a0: the deck writer 0x08d97200 fills it at a load, after clearing every flag of records 0..2), the load
# handler 0x093441d8's reads of it = the stock 700 handler 0x08c183a6's (position / count -> ctx+0x428 / +0x470 /
# +0x464 = the 700's ctx+0x394 / +0x3c8 / +0x3bc, the setters 0x09443eee / 0x09443f06 = 0x08cf98e8 / 0x08cf9900), and
# the 'any list flag' scan 0x09312f76 = the 700's 0x08bebcc2 (records 0..2 of 0x0a8be3a0, nothing else)
_DR, _SLOTS7 = 0x0a8be400, 0x0a8be3a0
_lr = {a: u32(a_out, C(a)) for a in (0x09344704, 0x093449dc, 0x09313110, 0x09313114, 0x0934470c, 0x093449c8,
                                     0x093449e0, 0x093449e4, 0x09344cc4)}
_ram_lo = S['ram_base']
# MK2CORE_SLOT9: the walk keeps the MK2's words (T9 = the handler's 9-slot copy, mov #5) - the
# 700-shaped checks below hold for SLOT9=0; with SLOT9 the walk / T9 / pad facts and the walk on the interpreter against
# the MK2 are verify_slot9.py's (S4 / T4)
S9ON = bool((S.get('slot9') or {}).get('on'))
check('the deck list record (MK2CORE_SLOT9 %d): the handler\'s and the scan\'s 0x0c7a46ec words -> 0x0a8be400; the scan\'s '
      'slot walk -> %s; the handler\'s 9-slot words -> its private copy (T9); the position / count setters -> 0x08cf98e8 / '
      '0x08cf9900' % (S9ON, 'T9 with the MK2\'s mov #5,r4 (T2 + 9 slots + the pad)' if S9ON else '0x0a8be3a0 with mov #2,r4'),
      all(fm.u32(a) == 0x0c7a46ec for a in (0x09344704, 0x093449dc, 0x09313110)) and
      all(_lr[a] == _DR for a in (0x09344704, 0x093449dc, 0x09313110)) and
      fm.u32(0x09313114) == 0x0c7a4614 and
      (_lr[0x09313114] == _lr[0x0934470c] == S['slot9']['t9'] and u16(a_out, C(T.LIST_SCAN_CNT)) == 0xe405 if S9ON else
       _lr[0x09313114] == _SLOTS7 and u16(a_out, C(T.LIST_SCAN_CNT)) == 0xe402) and
      fm.u16(T.LIST_SCAN_CNT) == 0xe405 and
      _lr[0x0934470c] == _lr[0x093449c8] and _ram_lo <= _lr[0x0934470c] < S['ram_end'] and
      _lr[0x093449e0] == 0x08cf98e8 and _lr[0x093449e4] == _lr[0x09344cc4] == 0x08cf9900,
      {hex(k): hex(v) for k, v in _lr.items()})
_w7all = [B + 4 * i for i, v in enumerate(_wo) if v in (0x0a8be3a0, 0x0a8be400)]
_in_copy = [a for a in _w7all if any(nlo <= a < nlo + (hi - lo) for (lo, hi), nlo in spans.items())]
check('no other copied word points at the list records 0x0a8be3a0 / 0x0a8be400 (%s)' % (
      'SLOT9: the scan\'s and the handler\'s three deck record words, none at 0x0a8be3a0' if S9ON else
      'only the scan\'s two and the handler\'s two deck record words'),
      sorted(_in_copy) == sorted(C(a) for a in ((0x09313110, 0x09344704, 0x093449dc) if S9ON else
                                                (0x09313110, 0x09313114, 0x09344704, 0x093449dc))),
      [hex(a) for a in _in_copy])
_LSP, _LCTX, _LHOLD, _LMASK = 0x0c210000, 0x0c220000, 0x0c230000, 0xffe7ffff


def lrun(c, start, stops, steps=4000):
    """run a fragment from start until the pc reaches one of stops; calls run the image's code (stubs: c.stubs)"""
    c.pc, c.pr, c.steps = start, 0x0ffffff0, 0
    while c.pc not in stops:
        c.step()
        if c.steps > steps:
            raise RuntimeError('fragment %#x: step limit at %#x' % (start, c.pc))
    return c.pc


def lrec(c, rec):
    """records 0..2 of 0x0a8be3a0 + the words after them: rec = {offset: word}, the rest a pattern that is never 0"""
    for o in range(0, 0xa0, 4):
        c.poke32(_SLOTS7 + o, rec.get(o, 0xbad00000 | o))


def lhandler(img, rb, rec, hold, frag):
    """the load handler's deck record fragments: 'slots' (ctx+0x78 / +0x7c from the record's two 24-byte halves, MK2
    0x0934453c..0x09344580 / 700 0x08c186a8..0x08c1872a), 'slots2' (the same from words +16 / +40, 0x0934469c / 0x08c187aa),
    'pos' (position / count / +20 -> ctx, the holder, the setters, the copy of ctx+0x3b8 / +0x460 to 0x0a8be618,
    0x09344928..0x09344a2c / 0x08c18968..0x08c18aa4) -> ({field: value}, holder writes, 0x0a8be600.. writes, other)"""
    c = _GCPU(bytearray(img))
    lrec(c, rec)
    if rb:
        f = {0x78: 'w0', 0x7c: 'w3', 0x428: 'pos', 0x470: 'cnt', 0x464: 'e2'}
        fr = {'slots': (C(0x0934453c), C(0x09344580), 0x84), 'slots2': (C(0x0934469c), C(0x093446ce), 0x84),
              'pos': (C(0x09344928), C(0x09344a2c), 124)}[frag]
        c.stubs = {u32(img, C(0x09344700)): lambda c: None}
        cp = 0x460
    else:
        f = {0x78: 'w0', 0x7c: 'w3', 0x394: 'pos', 0x3c8: 'cnt', 0x3bc: 'e2'}
        fr = {'slots': (0x08c186a8, 0x08c1872a, 108), 'slots2': (0x08c187aa, 0x08c187da, 108),
              'pos': (0x08c18968, 0x08c18aa4, 100)}[frag]
        cp = 0x3b8
    for o in range(0, 0x600, 4):
        c.poke32(_LCTX + o, 0xc0000000 | o)
    for i in range(4):
        c.poke32(_LCTX + cp + 4 * i, 0x11110000 + i)            # the 16 bytes 0x08cf98a8 copies (same both sides)
    c.r[15] = _LSP
    for o in range(0, 0x100, 4):
        c.poke32(_LSP + o, 0x5e000000 | o)
    c.poke32(_LSP + fr[2], _LCTX)
    c.r[14] = _LMASK
    c.r[13 if not rb else 6] = _LHOLD if hold else 0
    c.writes.clear()
    lrun(c, fr[0], {fr[1]})
    ctxw, hw, lw, oth = {}, [], [], []
    for x, n, v in c.writes:
        if _LCTX <= x < _LCTX + 0x600:
            ctxw[f.get(x - _LCTX, hex(x - _LCTX))] = v
        elif _LHOLD <= x < _LHOLD + 0x40:
            hw.append((x - _LHOLD, v))
        elif 0x0a8be600 <= x < 0x0a8be640:
            lw.append((x, v))
        elif not (_LSP <= x < _LSP + 0x100):
            oth.append((hex(x), hex(v)))
    return ctxw, hw, lw, oth


_F, _V = 0, 4
_lcases = [('a load (position 7, count 12, +16 word 0x333)', {0x60: 1, 0x64: 7, 0x68: 1, 0x6c: 12, 0x70: 1, 0x74: 0x333,
                                                             0x78: 0, 0x80: 0, 0x88: 0}),
           ('position only', {0x60: 1, 0x64: 7, 0x68: 0, 0x70: 1, 0x74: 0x333, 0x78: 1, 0x7c: 0x44, 0x88: 1, 0x8c: 0x55}),
           ('count only', {0x60: 0, 0x68: 1, 0x6c: 12, 0x70: 0, 0x78: 0, 0x88: 0}),
           ('+16 word only', {0x60: 0, 0x68: 0, 0x70: 1, 0x74: 0x333}),
           ('no flag', {0x60: 0, 0x68: 0, 0x70: 0, 0x78: 0, 0x80: 0, 0x88: 0})]
_bad = []
_pos_after = None
for _nm, _rc in _lcases:
    for _hold in (1, 0):
        for _fr in ('slots', 'slots2', 'pos'):
            _a = lhandler(_s7, False, _rc, _hold, _fr)
            _b = lhandler(a_out, True, _rc, _hold, _fr)
            if _a != _b or _a[3] or (_fr == 'pos' and _rc[0x60] and _a[0].get('pos') != 7):
                _bad.append('%s / holder %d / %s: rb %s 700 %s' % (_nm, _hold, _fr, _b, _a))
            if _fr == 'pos' and _hold and _rc is _lcases[0][1]:
                _pos_after = dict(_b[2])
check('the load handler on the interpreter: route B (MK2 0x093441d8\'s deck record fragments 0x0934453c / 0x0934469c / '
      '0x09344928) = the stock 700 handler 0x08c183a6 (0x08c186a8 / 0x08c187aa / 0x08c18968) on the same deck record '
      '(records 0 / 1 full of other flags and values): ctx+0x78 / +0x7c, ctx+0x428 / +0x470 / +0x464 = the 700\'s '
      '+0x394 / +0x3c8 / +0x3bc, the holder, 0x0a8be614 / 0x0a8be618.. / 0x0a8be630 (5 records x holder / none)',
      not _bad and _pos_after is not None and _pos_after.get(0x0a8be614) == 7 and _pos_after.get(0x0a8be630) == 12,
      '; '.join(_bad)[:600] or _pos_after)


def lscan(img, rb, rec, slots=None):
    c = _GCPU(bytearray(img))
    lrec(c, rec)
    if slots is not None:
        for o in range(0, 0xd8, 4):
            c.poke32(slots + o, 0x77000000 | o)
    c.r[14] = _LMASK
    c.r[15] = _LSP
    c.writes.clear()
    if rb:
        st = (C(0x0931304e), {C(0x09313118): 1, C(0x093130ba): 0})
    else:
        st = (0x08bebcc2, {0x08bebd88: 1, 0x08bebd2e: 0})
    return st[1][lrun(c, st[0], set(st[1]))], [w for w in c.writes if not (_LSP - 0x100 <= w[0] < _LSP + 0x100)]


_FL = list(range(0, 0x90, 8))                                    # the 18 flag words of records 0..2
_zero = {o: 0 for o in _FL}
_scases = [('no flag', dict(_zero))] + [('flag +%#x' % o, {**_zero, o: 1}) for o in _FL]
_bad = []
for _nm, _rc in (_scases if not S9ON else []):
    _a = lscan(_s7, False, _rc)
    _b = lscan(a_out, True, _rc, slots=_lr[0x0934470c])
    if _a != _b or _a[0] != (1 if any(_rc[o] for o in _FL) else 0) or _a[1]:
        _bad.append('%s: rb %s 700 %s' % (_nm, _b, _a))
check('the list flag scan on the interpreter: route B (MK2 0x09312f76, %#x..) = the stock 700 0x08bebcc2 on records 0..2 '
      'of 0x0a8be3a0 (no flag / each of the 18 flags alone; the words after them, the values and route B\'s private 9 '
      'slots all non-zero): found exactly when a flag is set, no write%s' % (C(0x0931304e), ' - MK2CORE_SLOT9: not this '
      'walk; verify_slot9 T4 runs it against the MK2\'s on T2 + T9' if S9ON else ''), not _bad, '; '.join(_bad)[:500])

# ------------------------------------------------------------------ literal targets
bad = []
lits7 = {phys(v) for e in f7.fn for pc, pa, sz, v in f7.fn[e]['l'] if sz == 4}   # identity globals: the 700 uses them too
assert S.get('layout') == 'compact' and not S.get('flac_tail') and bool(S.get('alac_len')) == T.ALACV and \
    bool(S.get('flac')) == T.FLACV, 'not a compact-layout build (the only one transplant.py makes since 2026-11-10), or ' \
    'its MK2CORE_FLAC / MK2CORE_ALAC symbols differ from this run\'s environment'
new_lo, new_hi = S['code_base'], S['code_end']
in_new = lambda p: new_lo <= p < new_hi
in_ram = lambda p: S['ram_base'] <= p < S['ram_end']
for w in words:
    v = u32(a_out, C(w['pool']))
    p = phys(v)
    c = w['cls']
    if c in ('code', 'rodata'):
        ok = in_new(p)
    elif c == 'bss':
        ok = in_ram(p)
    elif c == 'ext':
        ok = in_new(p) or (B <= p < B + len(a_in) and not (f7.core[0] <= p < f7.core[1]))
    elif c == 'glob':
        ok = (B <= p < 0x10000000) and (v != w['v'] or p == 0x0fffffff or in_ram(p) or p in lits7)
    elif c == 'dsp':
        ok = v == w['v']
    else:
        ok = True
    if not ok:
        bad.append('%x:%x->%x(%s)' % (w['pool'], w['v'], v, c))
check('relocated literals: code/rodata -> new code, bss -> RAM block, ext -> 700 functions (not the dead core) or '
      'stubs, globals -> 700 RAM, DSP addresses unchanged', not bad, bad[:10])
# PTN5: no word of the output holds PNDR 0xa4050138 in any mirror (the stock 700 has none:
# it keeps PTN5 LOW); the six MK2 PNDR words (literal addresses on purpose) point at the private byte in the RAM block,
# which nothing else references
_P5 = (0x09314960, 0x09315e28, 0x093160a0, 0x0931633c, 0x09316afc, 0x09316c80)
_p5 = S.get('ptn5')
_pnw = [hex(a) for a in range(B, B + len(a_out) - 3, 4) if u32(a_out, a) & 0x1fffffff == 0x04050138]
_p5w = [a for a in range(B, B + len(a_out) - 3, 4) if _p5 is not None and phys(u32(a_out, a)) == phys(_p5)]
check('PTN5: no PNDR word left (any mirror); the 6 MK2 PNDR words -> the private RAM byte %s, nothing else points at it'
      % (hex(_p5) if _p5 else None),
      _p5 is not None and not _pnw and all(fm.u32(p) == 0xa4050138 for p in _P5) and
      sorted(_p5w) == sorted(C(p) for p in _P5) and S['ram_base'] <= _p5 and _p5 + 16 <= S['ram_end'],
      (_pnw[:6], [hex(a) for a in _p5w]))

# ------------------------------------------------------------------ 700 side
api, inb = reach.api_pairs(f7, fm)
lo7, hi7 = f7.core
left = []
for a in range(B, B + len(a_in) - 3, 4):
    if lo7 <= a < hi7:
        continue
    v = u32(a_out, a)
    p = phys(v)
    if p in api and p not in (T.OLD_INIT, T.OLD_INIT2) and v in (p, p | 0x80000000, p | 0xa0000000):
        left.append(hex(a))
check('no 700 literal still points at a DJcont API entry', not left, left[:10])
init_ok = all(u32(a_out, a) not in (T.OLD_INIT, T.OLD_INIT2) for a in range(B, B + len(a_in) - 3, 4)
              if not lo7 <= a < hi7 and u32(a_in, a) in (T.OLD_INIT, T.OLD_INIT2))
n_init = sum(1 for a in range(B, B + len(a_in) - 3, 4) if not lo7 <= a < hi7 and
             phys(u32(a_out, a)) in (phys(L['init_shim']), C(T.MK2_INIT2)) and u32(a_in, a) in (T.OLD_INIT, T.OLD_INIT2))
check('boot: the two DJcont init literals -> init shim / MK2 second init', init_ok and n_init == 2, n_init)
check('poster memcpy literal -> msg_copy', u32(a_out, 0x08d2ecc8) == L['msg_copy'])
# the MP4 reader's area (transplant.py MP4_*): its base word relocated as built, both sizes 0 until mp4_set (init shim,
# OS pool block) writes them; mp4_set's word table names exactly these six words
M = S['mp4']
mp4_words = [(a, u32(a_out, a)) for a in M['base'] + M['aac'] + M['alac']]
set_tab = [u32(a_out, M['set'] + o) for o in range(0, 0x80, 4)]
check('MP4 area: sizes 0 at build, base word relocated, mp4_set writes the six words (ALAC size %s)' % (
      '%#x: MK2CORE_ALAC, request type 6 to the DSP' % T.MP4_ALAC if T.ALACV else '0: ALAC files are refused'),
      [C(a) for a in T.MP4_LIT_BASE + T.MP4_LIT_AAC + T.MP4_LIT_ALAC] == M['base'] + M['aac'] + M['alac'] and
      all(v == 0 for a, v in mp4_words[2:]) and all(in_ram(phys(v)) for a, v in mp4_words[:2]) and
      all(a in set_tab for a in M['base'] + M['aac'] + M['alac']) and
      T.MP4_AAC in set_tab and M['alac_size'] in set_tab and T.MP4_BLK in set_tab and
      M['alac_size'] == (T.MP4_ALAC if T.ALACV else 0) and
      T.MP4_BLK >= max(T.MP4_AAC, T.MP4_ALAC) and T.MP4_ALAC >= 0x23fc + 2 * (4096 * 2 * 3 + 8), mp4_words)
# the 700 file info's MP4 length calls (the two pool words of FUN_08c5ab5e's callers; only the ALAC build hooks
# them) stay stock
INFO_LEN_FN, INFO_LEN_LITS = 0x08c5ab5e, (0x08c56288, 0x08c564f8)
if T.ALACV:
    # MK2CORE_ALAC: the two pool words -> alac_len; run on the interpreter with
    # an info block: codec 5 scales the packet count by packet size / 1024 (64-bit), anything else passes it on unchanged
    from sh4emu import CPU as _ACPU
    AL = S.get('alac_len')
    lits_ok = AL and all(u32(a_out, a) == AL['wrapper'] == L['alac_len'] and u32(a_in, a) == INFO_LEN_FN
                         for a in INFO_LEN_LITS) and (INFO_LEN_FN, INFO_LEN_LITS) == (T.INFO_LEN_FN, T.INFO_LEN_LITS)

    def _al_run(img):
        got_ = []
        for codec, frames, count, want in ((5, 4096, 2116, 8464), (5, 4096, 1000000, 4000000), (5, 4352, 1000, 4250),
                                           (5, 0, 7, 7), (4, 1024, 2116, 2116), (4, 4096, 2116, 2116), (0, 4096, 9, 9),
                                           (5, 4096, 0, 0), (5, 0x100000, 0x12345678, 0x48d159e000)):
            c = _ACPU(bytearray(img))
            c.r[15] = 0x0fff0000
            info = 0x0ff00000
            c.poke32(info + T.INFO_CODEC, codec)
            c.poke32(info + T.INFO_FRAMES, frames)
            seen = {}
            c.stubs[T.INFO_LEN_FN & 0x1fffffff] = lambda cc: seen.update(r4=cc.r[4], r5=cc.r[5], r6=cc.r[6], r7=cc.r[7])
            c.r[6], c.r[7] = 0x6666, 0x7777
            try:
                c.call(L['alac_len'], [count, info + T.INFO_LEN_BLK])
            except Exception:
                pass
            got_.append(seen == dict(r4=want & 0xffffffff, r5=info + T.INFO_LEN_BLK, r6=0x6666, r7=0x7777))
        return got_
    got = _al_run(a_out)
    check('ALAC: the file info\'s MP4 length calls -> alac_len (codec 5: count x packet size / 1024)',
          lits_ok and all(got), (lits_ok, got))
    # mutants: shlr2 r4 dropped (count / 256), sts mach,r0 -> sts macl,r0 (the high word lost),
    # cmp/eq #5 -> cmp/eq #4 (the codec test): each must fail a case
    _alo = (L['alac_len'] & 0x1fffffff) - B
    _alc = [struct.unpack_from('<H', a_out, _alo + 2 * i)[0] for i in range(24)]
    _am = []
    for n_, old_, new_ in (('shlr2 dropped', 0x4409, 0x0009), ('mach -> macl', 0x000a, 0x001a), ('codec 4', 0x8805, 0x8804)):
        if old_ in _alc:
            m_ = bytearray(a_out)
            struct.pack_into('<H', m_, _alo + 2 * _alc.index(old_), new_)
            _am.append((n_, not all(_al_run(m_))))
        else:
            _am.append((n_, False))
    check('ALAC mutants (%s) each fail a case' % ', '.join(n_ for n_, _ in _am), all(ok for _, ok in _am), _am)
else:
    check('no ALAC: the file info\'s MP4 length calls unchanged',
          all(u32(a_out, a) == INFO_LEN_FN for a in INFO_LEN_LITS) and not S.get('alac_len'))
check('vfs task-id literals -> MK2 RAM', all(S['ram_base'] <= u32(a_out, a) < S['ram_end'] for a in (0x08de6068, 0x08de606c)))
# ------------------------------------------------------------------ descfix
# The deck's sync state 4 (FUN_08d41db8, 0x08d42376..0x08d423c4) writes the phase-shift command (+0x44 direction, +0x48 /
# +0x4c via the helper, +0x40 = 8) into the request descriptor *(ctx + 0x20), ctx from the pool word 0x08d4250c.  Route B:
# that word = the MK2 ctx (the engine's live descriptor, as the MK2's twin word 0x0949017c); the 700 ctx would give the
# mirror_sync shadow 0x09d28b04, where the command is lost (the follow state stays 6, no phase lock).  Literal values on
# purpose (not taken from transplant.py).
# E-8305 / E-8302 on a playable track: the fill walk's failed open of the NEXT list track and the
# directional job's forward no-file skip -> their own no-next-track paths (MK2CORE_NBNONE=1 with MK2CORE_FWDWALK): each
# site is a bra whose target is the MK2's no-track path (first halfword mov #-100,r0), knob 0 = the MK2's halfword
_nbsy = S.get('nbnone') or {}
_nbon = T.NBNONE_ON and T.FWD_ON
_nbok, _nbdet = T.NB_FILL == _NB[0] and T.NB_SKIP == _NB[1], []
for _site, _old, _tgt in _NB:
    _cs, _ct = C(_site), C(_tgt)
    _h = u16(a_out, _cs)
    if _nbon:
        _d = _h & 0xfff
        _d = _d - 0x1000 if _d & 0x800 else _d
        _ok = _h >> 12 == 0xa and _cs + 4 + 2 * _d == _ct and u16(a_out, _ct) == 0xe09c == fm.u16(_tgt) and \
            u16(a_out, _cs + 2) == fm.u16(_site + 2)
    else:
        _ok = _h == _old == fm.u16(_site)
    _nbok &= _ok
    _nbdet.append('%#x: %#06x%s' % (_cs, _h, '' if _ok else ' BAD'))
check('nbnone: an unplayable next list track = no next track (%s): %s' % (
    'bra to the no-next-track paths' if _nbon else "the MK2's error branches", ', '.join(_nbdet)),
    _nbok and _nbsy.get('on') == _nbon and len(_nbsy.get('patched', [])) == (2 if _nbon else 0), _nbsy)
_DP, _DP_MK2, _OCTX, _MCTX, _SCTX = 0x08d4250c, 0x0949017c, 0x09d24340, 0x0b5df450, 0x09d28b04
_DUSERS = {0x08d42346: 6, 0x08d42376: 7, 0x08d42440: 4}
_dsy = S.get('descfix') or {}
_don = T.DESCFIX_ON
check('descfix: the symbol file\'s knob = this run\'s (MK2CORE_DESCFIX %s), its pool word / value / users = the image\'s'
      % ('on' if _don else 'off'),
      _dsy.get('on') == _don and _dsy.get('pool') == _DP and _dsy.get('value') == u32(a_out, _DP) and
      'mk2_pool' not in _dsy and _dsy.get('users') == {'%#x' % k: v for k, v in _DUSERS.items()} and
      T.DESC_POOL == _DP, _dsy)


def _pc_users(img, pool):
    out = {}
    for pc in range((pool - 4 - 255 * 4) & ~1, pool, 2):
        op = struct.unpack_from('<H', img, pc - B)[0]
        if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 == pool:
            out[pc] = (op >> 8) & 15
    return out


_dwant = S['new_ctx'] if _don else _OCTX
_dalias = [hex(B + 4 * i) for i, (w,) in enumerate(struct.iter_unpack('<I', a_out[:len(a_out) & ~3]))
           if w < 0xc0000000 and phys(w) == _DP]
check('descfix: pool word %#x %s (input: the 700 ctx %#x); its pc-relative users exactly %s (the MK2 twin %#x = its own '
      'ctx %#x, users r6 / r7 / r4 alike); 0x08d4237c still mov.l @(32,r7),r5; no word of the app holds its address'
      % (_DP, '= the MK2 ctx %#x' % S['new_ctx'] if _don else 'kept the 700 ctx (MK2CORE_DESCFIX=0)', _OCTX,
         ' '.join('%#x r%d' % kv for kv in sorted(_DUSERS.items())), _DP_MK2, _MCTX),
      u32(a_in, _DP) == _OCTX and f7.u32(_DP) == _OCTX and u32(a_out, _DP) == _dwant and
      S['new_ctx'] != _OCTX and _pc_users(a_out, _DP) == _DUSERS and _pc_users(a_in, _DP) == _DUSERS and
      fm.u32(_DP_MK2) == _MCTX and sorted(_pc_users(fm.d, _DP_MK2).values()) == [4, 6, 7] and
      u16(a_out, 0x08d4237c) == 0x5578 == fm.u16(0x0948ffe4) and not _dalias,
      (hex(u32(a_out, _DP)), {hex(k): v for k, v in _pc_users(a_out, _DP).items()}, _dalias[:4]))
# its two other users hand the word to API shims (r6 -> 0x08bf0906's, r4 -> 0x08bf1146's): compare-and-replace (the 700
# ctx -> the MK2 one; anything else, the MK2 ctx included, passes unchanged); the helper's word -> 0x08c1f6c2's shim
_dsh = []
for _lit, _api, _r in ((0x08d42508, 0x08bf0906, 6), (0x08d42538, 0x08bf1146, 4), (0x08d42524, 0x08c1f6c2, None)):
    _nm = 'api_%08x' % _api
    _ok = f7.u32(_lit) == _api and _nm in L and u32(a_out, _lit) == L[_nm] and \
        u32(a_out, L['L_old_' + _nm]) == _OCTX and u32(a_out, L['L_new_' + _nm]) == S['new_ctx']
    if _r is not None:
        _n = L['%s_n%d' % (_nm, _r)]
        _ld = u16(a_out, _n - 2)                    # cmp/eq r0,rN ; bf _n ; mov.l L_new,rN ; _n:
        _ok = _ok and u16(a_out, _n - 6) == 0x3000 | (_r << 8) and u16(a_out, _n - 4) == 0x8b00 and \
            _ld & 0xff00 == 0xd000 | (_r << 8) and ((_n - 2) & ~3) + 4 + (_ld & 0xff) * 4 == L['L_new_' + _nm]
    _dsh.append((_nm, _ok))
check('descfix: the call words 0x08d42508 / 0x08d42538 / 0x08d42524 -> the API shims, whose r6 / r4 slots are '
      'compare-and-replace (700 ctx -> MK2 ctx, the MK2 ctx passes through)', all(o for n, o in _dsh), _dsh)


class _DStop(Exception):
    pass


def desc_run(img, start, end, ctx, plant, count):
    """the state-4 fragment start..end on the interpreter: ctx + 0x20 = plant, the deck word @(28, deck record) = count
    (the phase error in blocks; its sign picks the branch), the helper stubbed (r4 / r5 / r6 recorded) -> (writes into
    0x0c500000..0x0c600000 (the planted descriptors) as (offset from its base, size, value), helper args, the other
    writes but the stack's)"""
    c = _GCPU(bytearray(img))
    c.r[15] = 0x0c001000
    c.r[12] = 0x0c0e0e00
    op = struct.unpack_from('<H', c.img, start - B)[0]
    assert op >> 12 == 0xd and (op >> 8) & 15 == 5, 'desc_run: %#x is not mov.l @(disp,pc),r5' % start
    deck = struct.unpack_from('<I', c.img, (start & ~3) + 4 + (op & 0xff) * 4 - B)[0]
    c.poke32(deck + 28, count & 0xffffffff)
    for a in (_OCTX, _MCTX, S['new_ctx']):
        if a != ctx:
            c.poke32(a + 0x20, 0x0c5f0000)           # any other context's +0x20: a decoy descriptor
    c.poke32(ctx + 0x20, plant)
    hp = []
    helper = struct.unpack_from('<I', c.img, (0x08d42524 if start < 0x09000000 else 0x09490194) - B)[0]
    c.stubs[phys(helper)] = lambda cc: hp.append((s32x(cc.r[4]), cc.r[5], cc.r[6]))
    c.pc = start
    while c.pc != end and c.steps < 120:
        c.step()
    if c.pc != end:
        return None
    d = sorted(((a - 0x0c500000, n, v) for a, n, v in c.writes if 0x0c500000 <= a < 0x0c600000))
    o = sorted((a, n, v) for a, n, v in c.writes if not 0x0c500000 <= a < 0x0c600000 and not
               0x0c000000 <= a < 0x0c002000)
    return d, hp, o


s32x = lambda v: v - (1 << 32) if v & 0x80000000 else v
_DM, _DS = 0x0c500000, 0x0c5f0000                    # the live descriptor / the shadow (decoy)


def desc_ok(img, live):
    """True when the fragment writes the command into the descriptor of `live`'s context +0x20 (and nowhere else in the
    planted area) for a positive and a negative phase error, as the stock 700 does into its own engine's descriptor"""
    res = []
    for cnt in (3, -2):
        st = desc_run(f7.d, 0x08d42372, 0x08d423c6, _OCTX, _DM, cnt)           # stock 700: the engine's descriptor
        mk = desc_run(fm.d, 0x0948ffda, 0x0949002e, _MCTX, _DM, cnt)           # the XDJ-1000MK2's twin
        rb = desc_run(img, 0x08d42372, 0x08d423c6, live, _DM, cnt)
        good = st is not None and mk is not None and rb is not None and st[0] == mk[0] == rb[0] and \
            st[0] == [(0x40, 4, 8), (0x44, 4, 0 if cnt > 0 else 1)] and st[1] == [(cnt if cnt > 0 else -cnt, _DM + 0x4c,
            _DM + 0x48)] == rb[1] == mk[1] and st[2] == mk[2] == rb[2] == [(0x0c0e0e00, 4, 6)]
        res.append((cnt, good, rb and rb[0], rb and [(a, hex(b), hex(cc)) for a, b, cc in rb[1]]))
    return all(g for c_, g, x, y in res), res


_dg, _dres = desc_ok(a_out, S['new_ctx'] if _don else _OCTX)
check('descfix on the interpreter (state 4 0x08d42372..0x08d423c6, phase error +3 / -2): the direction (+0x44 = 0 / 1), '
      'the helper (r5 / r6 = +0x4c / +0x48) and the command (+0x40 = 8) go to the descriptor at *(%s + 0x20), exactly as '
      'the stock 700 into its engine\'s and the MK2 twin 0x0948ffda into its own' % (
          'the MK2 ctx' if _don else 'the 700 ctx = the mirror_sync shadow (MK2CORE_DESCFIX=0)'), _dg, _dres)
if _don:
    # the defect, reproduced: the 700 ctx word -> the command lands in the shadow, not in
    # the engine's descriptor: the check above fails on it
    _dm = bytearray(a_out)
    struct.pack_into('<I', _dm, _DP - B, _OCTX)
    _r = desc_run(_dm, 0x08d42372, 0x08d423c6, _OCTX, _DS, 3)
    _rl = desc_run(_dm, 0x08d42372, 0x08d423c6, S['new_ctx'], _DM, 3)
    check('descfix mutant (pool word %#x = the 700 ctx, as before T4-10b): the command lands in the 700 ctx\'s +0x20 '
          '(the shadow), not in the MK2 engine\'s descriptor, and the interpreter check fails on it' % _DP,
          _r is not None and _rl is not None and not any(a < 0xf0000 for a, n, v in _rl[0]) and
          (0xf0040, 4, 8) in _r[0] and not desc_ok(bytes(_dm), S['new_ctx'])[0], (_r and _r[0], _rl and _rl[0]))
dsp = S['dsp_base']
check('DSP uploader pool -> the MK2 DSP blob', u32(a_out, 0x08c378f8) & 0x1fffffff == dsp + 0 and
      u32(a_out, 0x08c3790c) & 0x1fffffff == dsp + (T.MK2_DSP_DDR_HDR - T.MK2_DSP[0]) and
      (u32(a_out, 0x08d78ac4), u32(a_out, 0x08d78ac8)) == T.MK2_DSP_SIZES)
check('MK2 DSP blob copied', a_out[dsp - B:dsp - B + (T.MK2_DSP[1] - T.MK2_DSP[0])] ==
      fm.d[T.MK2_DSP[0] - B:T.MK2_DSP[1] - B])
if S['p8']:
    ack = C(T.ACK_FN)
    check('reply routine hooked -> ack_wrap', struct.unpack_from('<HHHHI', a_out, ack - B) ==
          (0xd001, 0x402b, 0x0009, 0x0009, L['ack_wrap']))
if S['hc4']:
    ej = S['hc4']['eng_jump']
    lit = (ej + 6 + 3) & ~3
    check('hc4 eng_jump -> pe_jump', u32(a_out, lit) == L['pe_jump'] and
          struct.unpack_from('<H', a_out, ej + 2 - B)[0] == 0x402b)
    lv = S['hc4'].get('lru_victim')
    assert S.get('own8'), 'an hc4 build without own8 (every hot cue its own deck slot): no longer made'
    # under P8 nothing calls lru_victim; own8.retire_hc4
    # zero-fills it with lru_assign (0x080fa524..0x080fa55a, the input bytes the reviewed ones: verify_own8)
    import own8 as _o8
    check('hc4 lru_victim / lru_assign filled (P8: rec_cue never calls them, its gate folded; T5-16)',
          lv and (lv, lv + 54) in _o8.hc4_dead_ranges() and (lv, lv + 54) in [tuple(r) for r in (S.get('retired') or {}).get('hc4', [])] and
          not any(a_out[lv - B:lv + 54 - B]) and a_in[lv - B:lv + 4 - B] == bytes.fromhex('c3d11262'))
    # hc4's hooks are off the route B path: the stock poster entry and press-state reply literals
    f7s = FW('700')
    check('deck command poster 0x08d2eaba: the stock entry again (eng_hook off)',
          a_out[0x08d2eaba - B:0x08d2eaba - B + 10] == f7s.d[0x08d2eaba - B:0x08d2eaba - B + 10] and
          a_in[0x08d2eaba - B:0x08d2eaba - B + 6] == bytes.fromhex('01d02b400900'))
    check('press-state reply literals -> FUN_08d30ec6 again (reg_ack_wrapper off)',
          all(u32(a_out, a) == 0x08d30ec6 for a in (0x08d302c4, 0x08d307f0, 0x08d309c8)))
# outside the new code and the patched words, the input image is unchanged
changed = [a for a in range(B, B + len(a_in), 4) if a_out[a - B:a - B + 4] != a_in[a - B:a - B + 4]
           and not (T.DSP700[0] <= a < T.DSP700[1])]
allowed_pages = {0x08d2ec, 0x08de60, 0x08c378, 0x08c379, 0x08d78a, 0x08c376}
hooks = [(S['hc4']['eng_jump'], 12), (S['hc4'].get('lru_victim', 0), 16)] if S['hc4'] else []
if S['hc4'] and S.get('own8'):      # the stock bytes put back (eng_hook / reg_ack_wrapper off)
    hooks += [(0x08d2eaba, 12), (0x08d302c4, 4), (0x08d307f0, 4), (0x08d309c8, 4)]
if S.get('own8'):
    # every hot cue its own deck slot (own8.py): its listed patches, and the code literals moved to its tables
    # (verify_own8.py checks both in detail)
    hooks += [(a, n) for a, n in S['own8']['changed']] + [(a, 4) for a in S['own8']['reloc']]
if (S.get('descfix') or {}).get('on'):     # the deck sync phase shift's context word (checked above)
    hooks += [(0x08d4250c, 4)]
# the zero-filled dead ranges of hc4 / QBV and the folded VAR_P8 gates (verify_own8 / the
# QBV checks below) - taken from the reviewed constants (own8.HC4_DEAD / HC4_FOLDS, transplant.QBV_DEAD),
# not from the syms: the build's syms 'retired' must equal them exactly, so a syms entry cannot widen this allowlist
import own8 as _o8r
_hc4r = _o8r.hc4_dead_ranges() if S.get('own8') else []
_s11r = [T.QBV_DEAD[:2]] if S.get('qv') else []
_fold = [(s_, 2 * len(n_)) for s_, o_, n_, w_ in _o8r.HC4_FOLDS] if _hc4r else []
_rwant = {'hc4': [list(r) for r in _hc4r], 's11': [list(r) for r in _s11r], 'folds': [list(f) for f in _fold]}
check('T5-16: syms retired = the reviewed ranges and folds exactly (%d hc4 ranges, %d QBV, folds %s)' % (
      len(_hc4r), len(_s11r), ['%#x+%d' % f for f in _fold]), S.get('retired') == _rwant, S.get('retired'))
hooks += [(lo, hi - lo) for lo, hi in _hc4r + _s11r] + _fold
if S9ON:                                   # the gate's 15 halfwords and LEAD2's base (= T9, RAM)
    hooks += [(S['slot9']['gate'][0], 30)] + [(int(a, 16), 4) for a in S['slot9']['sites']]
if (S.get('list8') or {}).get('on'):     # the 19 G / F pool words + the 5 immediates (verify_list8 V1 / V4)
    hooks += [(int(a, 16), 4) for a in S['list8']['sites']] + [(int(a, 16), 2) for a in S['list8']['imm']]
# FUN_08ddf382 (the USB audio pipe-1 callback): its five pool words = the
# copies of the MK2 accessors its twin 0x09563eac calls (literal values on purpose, not taken from transplant.py), the
# input's = the 700 accessors in the zeroed core; the syms xref 'df' = the same; exactly these words join the allowlist
_DFW = {0x08ddf464: (0x08bf5c5a, 0x0931e0c8), 0x08ddf470: (0x08bf5d1c, 0x0931e140), 0x08ddf474: (0x08bf5ccc, 0x0931e0f0),
        0x08ddf478: (0x08bf5cf4, 0x0931e118), 0x08ddf47c: (0x08bf5c32, 0x0931e0a0)}
check('OPEN-USB: FUN_08ddf382\'s pool words %s: input = the zeroed 700 accessors, output = the copied MK2 accessors %s '
      '(MK2 0x09563eac\'s pool 0x09563f1c..0x09563f30 in its call order), syms xref df the same' % (
          ' '.join('%#x' % a for a in sorted(_DFW)), ' '.join('%#x' % (C(m) or 0) for a, (t, m) in sorted(_DFW.items()))),
      all(u32(a_in, a) == t and u32(a_out, a) == C(m) and C(m) is not None and lo7 <= t < hi7 for a, (t, m) in _DFW.items()) and
      [fm.u32(p) for p in (0x09563f1c, 0x09563f20, 0x09563f28, 0x09563f2c, 0x09563f30)] ==
      [0x0931e0c8, 0x0931e140, 0x0931e0f0, 0x0931e118, 0x0931e0a0] and
      (S.get('xref') or {}).get('df') == {'%#x' % a: C(m) for a, (t, m) in _DFW.items()},
      [(hex(a), hex(u32(a_out, a))) for a in sorted(_DFW)])
hooks += [(a, 4) for a in _DFW]
# MK2CORE_HINTISR=mk2 (this run's knob, not the syms): the IRQ0 pool word holds the
# copied DspIsr (code, not a label); its exact value is pinned by the static HINTISR check below
if T.HINTISR_MK2:
    hooks += [(T.HINT_LIT, 4)]
odd = [hex(a) for a in changed if not (lo7 <= a < hi7) and (a >> 8) not in allowed_pages and
       phys(u32(a_out, a)) not in {phys(v) for v in L.values()} | {C(T.MK2_INIT2)} and
       not any(h < a + 4 and a < h + n for h, n in hooks)]
check('input image changed only at rewired literals and the listed hooks', not odd, odd[:10])

# ------------------------------------------------------------------ QBV's dead converter
# transplant.QBV_DEAD (SITE_TAB, qb_conv, C_qv .. C_convert) zero-filled after the reviewed input bytes, before the API
# rewire: C_convert 0x091e41fc is no API word (0, not the api_08c1f6c2 shim), the 5 hook words in the old core
# are zero, nothing refers to the range, QV / VALS / NODE_LIST and qb_info.. are the input's; the api_08c1f6c2 shim keeps
# its live user (FUN_08d41db8's DESC_HELPER pool word)
if S.get('qv'):
    import hashlib as _hl
    from fw import dead_refs as _dead_refs, fall_ins as _fall_ins
    _ql, _qh, _qs = T.QBV_DEAD
    _cc = 0x091e41fc
    _shim = S['xref']['api'].get('%#x' % 0x08c1f6c2)
    # + fall_ins: nothing branches into QBV's data before SITE_TAB (T.QBV_ENTRY, pinned below)
    _dr = _dead_refs(a_out, [(_ql, _qh)], T.QBV_SCAN, data=T.QBV_SCAN_DATA) + \
        _fall_ins(a_out, [(_ql, _qh)], T.QBV_ENTRY, T.QBV_SCAN, data=T.QBV_SCAN_DATA)
    check('QBV (T5-16): %#x..%#x zero-filled (%d B; input bytes the reviewed ones), C_convert %#x = 0 (not the API shim %s, '
          'no API word: %d API words), the 5 old-core hook words 0, QV / VALS / NODE_LIST and qb_info.. kept, no word / load '
          '/ branch into it %s' % (_ql, _qh, _qh - _ql, _cc, _shim and hex(_shim), len(S['xref']['api_words']), _dr[:4]),
          S['qv'] == T.QBV_QV and (S.get('retired') or {}).get('s11') == [[_ql, _qh]] and not any(a_out[_ql - B:_qh - B]) and
          _hl.sha256(a_in[_ql - B:_qh - B]).hexdigest()[:16] == _qs and u32(a_out, _cc) == 0 and u32(a_in, _cc) == 0x08c1f6c2 and
          _cc not in S['xref']['api_words'] and _shim is not None and u32(a_out, T.DESC_HELPER[0]) == _shim and
          not any(u32(a_out, w) for w in T.QBV_SITES) and
          a_out[T.QBV_QV - B:_ql - B] == a_in[T.QBV_QV - B:_ql - B] and a_out[_qh - B:_qh + 0x600 - B] == a_in[_qh - B:_qh + 0x600 - B]
          and not _dr, _dr[:4])

# ------------------------------------------------------------------ dead regions
lo7, hi7 = f7.core
refs = []
for e, fn in f7.fn.items():
    if lo7 <= e < hi7:
        continue
    for pc, pa, sz, v0 in fn['l']:
        pa = phys(pa)
        if sz != 4 or not B <= pa < B + len(a_out) - 3:
            continue
        p = phys(u32(a_out, pa))
        if (lo7 <= p < hi7 or T.DSP700[0] <= p < T.DSP700[1]) and not (in_new(p) or in_ram(p)):
            refs.append('%x:%x' % (pa, p))
check('no 700 code literal points into the old DJcont core or the old DSP program (other than the new code / RAM '
      'block placed there)', not refs, refs[:10])
check('DSP version getter -> the MK2 DSP header', u32(a_out, T.DSP_VER_LIT) & 0x1fffffff == dsp)
check('startup upload literal -> dsp_up (upload, then clear the program area)',
      u32(a_out, T.UPLOAD_CALL_LIT) == L['dsp_up'] and u32(a_in, T.UPLOAD_CALL_LIT) == T.UPLOADER)
# code, shims, rodata end before the second grid buffer (MK2CORE_GRID_POOL: that buffer is in an OS pool, the code ends
# at code_used)
used = S['grid_buf'][1] if S['grid_buf'][1] != 'pool' else S['code_used']
check('compact: the old core area (RAM block) and the old DSP area after the rodata are zero in the image',
      not any(a_out[lo7 - B:hi7 - B]) and not any(a_out[used - B:T.DSP700[1] - B]))

# ------------------------------------------------------------------ layout
gb = S['grid_buf']
code_top = S['code_used'] if gb[1] == 'pool' else gb[1] + 0x1c + 4096 * 20 + 16
check('layout (compact): code / rodata / grid 1 (MK2CORE_GRID_POOL: in an OS pool) in the old DSP area, RAM block + '
      'grid 0 in the old core area, the MK2 DSP program after the input image',
      S['code_base'] == T.DSP700[0] and code_top <= T.DSP700[1] and
      lo7 <= S['ram_base'] < S['ram_end'] <= hi7 and S['ram_base'] <= gb[0] < S['ram_end'] and
      S['dsp_base'] >= B + len(a_in) and S['end'] <= 0x09600000,
      (hex(S['code_base']), hex(code_top), hex(S['ram_base']), hex(S['ram_end']), hex(S['dsp_base']), hex(S['end'])))
check('output size = end', B + len(a_out) >= S['end'])

# ------------------------------------------------------------------ beat grid conversion on the interpreter
# grid_conv / grid_back, the pool-less fallback, the buffer tail, and what the MK2 code reads (FUN_0932af52)
from sh4emu import CPU, EmuError
GC, GB = L['grid_conv'], L['grid_back']
GCACHE = S.get('grid_cache') or u32(a_out, L['L_gcache'])
GSZ, GMAX = S.get('grid_sz', 0x1c + 4096 * 20 + 16), S.get('grid_max', 4096)
POOLED = S['grid_buf'][1] == 'pool'
GB0 = S['grid_buf'][0]
GB1 = 0x0e000000 + S['grid_pool']['off'] if POOLED else S['grid_buf'][1]   # (pooled: a block address of the test's)
STACK = 0x0c7f0000
KEEP = (1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14)


class GRig:
    """a fresh interpreter on the output app: the RAM block as the init shim leaves it (cache zero), the grid buffers
    holding a pattern (uncleared RAM on the player), the pool word set (pool=True) or 0 (the allocation failed).
    edbmalloc returns 0 here (no memory: gc_own takes grid_conv's path)."""
    def __init__(self, pool=True, fill=True):
        self.cpu = c = CPU(bytearray(a_out))
        c.r[15] = STACK
        c.stubs[0x08c5289c] = lambda c_: c_.r.__setitem__(0, 0)
        c.stubs[0x08c52942] = lambda c_: c_.r.__setitem__(0, 0)
        self.bufs = [GB0] + ([GB1] if pool or not POOLED else [])
        for buf in self.bufs if fill else ():
            for o in range(0, GSZ, 4):
                c.poke32(buf + o, 0xa5a5a5a5)
        if POOLED:
            c.poke32(S['grid_pool']['word'], GB1 if pool else 0)
        self.grids = {}

    def grid(self, at, n, seed, flag=0, first=1):
        """a 700 beat grid at `at`: header 0x14 {0x00080000, n, n*16, flag, entries} + {beat | tempo << 16, ms, -1, -1}"""
        c = self.cpu
        ents = at + 0x14
        for k, v in enumerate((0x00080000, n, n * 16, flag, ents)):
            c.poke32(at + 4 * k, v)
        E = []
        for i in range(n):
            w = [((first - 1 + i) % 4 + 1) | (12800 + seed) << 16, seed * 1000 + i * 469 + (i * seed) % 3,
                 0xffffffff, 0xffffffff]
            for k, v in enumerate(w):
                c.poke32(ents + 16 * i + 4 * k, v)
            E.append(w)
        self.grids[at] = (n, flag, E)
        return at

    def conv(self, src):
        c = self.cpu
        for r_ in KEEP:
            c.r[r_] = 0x1000 + r_
        c.r[15] = STACK
        n0 = len(c.writes)
        v = c.call(GC, (src,), max_steps=3000000)
        kept = all(c.r[r_] == 0x1000 + r_ for r_ in KEEP) and c.r[4] == src
        return v, kept, c.writes[n0:]

    def back(self, p):
        c = self.cpu
        for r_ in KEEP + (4,):
            c.r[r_] = 0x2000 + r_
        c.r[0] = p
        c.r[15] = STACK
        v = c.call(GB, (), max_steps=20000)
        return v if all(c.r[r_] == 0x2000 + r_ for r_ in KEEP + (4,)) else ('regs changed', v)

    def holds(self, buf, src):
        """buf holds src's grid in the MK2 layout, and zero from its end to GSZ"""
        c = self.cpu
        n, flag, E = self.grids[src]
        m = min(n, GMAX)
        if [c.peek32(buf + 4 * k) for k in range(7)] != [0x00140000, m, m * 20, flag, 0x00010000, 0, buf + 0x1c]:
            return False
        for i in range(m):
            if [c.peek32(buf + 0x1c + 20 * i + 4 * k) for k in range(5)] != E[i] + [0]:
                return False
        return all(c.peek32(a) == 0 for a in range(buf + 0x1c + 20 * m, buf + GSZ, 4))


def inside(writes, *ranges):
    return all(any(lo <= a and a + n <= hi for lo, hi in ranges) for a, n, v in writes)


STK = (STACK - 64, STACK)
CACHE = (GCACHE, GCACHE + 48)
# counts and contents
for n, flag in ((1, 0), (5, 1), (4096, 0), (4097, 1)):
    g = GRig()
    src = g.grid(0x0c900000, n, 3, flag)
    v, kept, w = g.conv(src)
    check('grid_conv count %d: buffer 0, header {0x00140000, %d, size, flag %d, 0x00010000, 0, entries}, every entry, '
          'the rest of the buffer zero, nothing written outside it / the cache, r1..r14 kept' % (n, min(n, GMAX), flag),
          v == GB0 and g.holds(GB0, src) and kept and inside(w, (GB0, GB0 + GSZ), CACHE, STK),
          '%#x kept %s' % (v, kept))
g = GRig()
src = g.grid(0x0c900000, 3, 1)
g.cpu.poke32(src + 4, 0)
v, kept, w = g.conv(src)
check('grid_conv count 0: the input back, nothing written (the MK2 code tests the count before the hook)',
      v == src and kept and inside(w, STK))
v, kept, w = g.conv(0)
check('grid_conv null grid: 0 back, nothing written', v == 0 and kept and inside(w, STK))

# three grids alternating: each result holds its grid; the buffer the previous call returned is never the one rebuilt
g = GRig()
A, Bg, Cg = g.grid(0x0c900000, 40, 1), g.grid(0x0c910000, 70, 2, 1), g.grid(0x0c920000, 25, 3, 0, 3)
seq = [A, Bg, A, Cg, A, Bg, Cg, Cg, Bg, A, Cg]
log, ok, prev = [], True, None
for s_ in seq:
    v, kept, w = g.conv(s_)
    built = any(GB0 <= a < GB0 + GSZ or GB1 <= a < GB1 + GSZ for a, n_, x in w)
    ok &= kept and v in (GB0, GB1) and g.holds(v, s_)
    if prev is not None:
        ok &= v == prev[0] if prev[1] == s_ else g.holds(prev[0], prev[1])     # the previous result untouched
    log.append('%s->%s%s' % ({A: 'A', Bg: 'B', Cg: 'C'}[s_], 'b0' if v == GB0 else 'b1', '*' if built else ''))
    prev = (v, s_)
want = ['A->b0*', 'B->b1*', 'A->b0', 'C->b1*', 'A->b0', 'B->b1*', 'C->b0*', 'C->b0', 'B->b1', 'A->b0*', 'C->b1*']
check('grid_conv three grids alternating (A B A C A B C C B A C): two-entry LRU, hits write no buffer, the previous '
      'result never rebuilt, every result right', ok and log == want, ' '.join(log))
# the same grid edited in place (same address, count, first beat; a later beat moves) is converted anew
g = GRig()
src = g.grid(0x0c900000, 30, 4)
v1, _, _ = g.conv(src)
n_, flag_, E = g.grids[src]
E[-1][1] += 7
g.cpu.poke32(src + 0x14 + 16 * 29 + 4, E[-1][1])
v2, kept, w = g.conv(src)
check('grid_conv: a grid edited in place (last beat moved) is rebuilt, not a stale hit',
      v2 != v1 and g.holds(v2, src) and kept)
# no pool block (the boot-time allocation failed): only slot 0 / buffer 0, never slot 1
if POOLED:
    g = GRig(pool=False)
    A, Bg, Cg = g.grid(0x0c900000, 40, 1), g.grid(0x0c910000, 70, 2, 1), g.grid(0x0c920000, 25, 3)
    ok, log = True, []
    for s_ in (A, Bg, A, Cg, Cg, A):
        v, kept, w = g.conv(s_)
        ok &= v == GB0 and g.holds(GB0, s_) and kept and inside(w, (GB0, GB0 + GSZ), CACHE, STK)
        ok &= all(g.cpu.peek32(GCACHE + o) == 0 for o in range(16, 32, 4))
        ok &= g.back(GB0) == s_
        log.append(hex(v))
    check('grid_conv without the pool block (word 0): every grid in buffer 0, rebuilt each time it changes (A B A C C A), '
          'cache slot 1 never set, grid_back -> the grid buffer 0 holds now', ok, ' '.join(log))
else:
    check('grid_conv without MK2CORE_GRID_POOL: buffer 1 = the static one %#x' % GB1,
          u32(a_out, L['L_gbuf1']) == GB1 and GB1 + GSZ <= T.DSP700[1])

# grid_back, inside and outside the grids
g = GRig()
A, Bg = g.grid(0x0c900000, 40, 1), g.grid(0x0c910000, 4097, 2)
vA, _, _ = g.conv(A)
vB, _, _ = g.conv(Bg)
eA, eB = A + 0x14, Bg + 0x14
cases = [(vA, A), (vB, Bg),                                                      # the headers
         (vA + 0x1c, eA), (vA + 0x1c + 20 * 7, eA + 16 * 7), (vA + 0x1c + 20 * 39, eA + 16 * 39),
         (vA + 0x1c + 20 * 7 + 4, eA + 16 * 7), (vA + 0x1c + 20 * 7 + 16, eA + 16 * 7),   # inside an entry: its start
         (vA + 0x1c + 20 * 40, eA + 16 * 40),                                    # the end: the 700 grid's end
         (vB + 0x1c + 20 * 4095, eB + 16 * 4095), (vB + 0x1c + 20 * 4096, eB + 16 * 4096),
         (vA + 0x1c + 20 * 40 + 4, None), (vA + 0x1c + 20 * 41, None), (vA + GSZ - 4, None),   # past the end
         (vA + 4, None), (vA + 0x18, None),                                      # inside the header
         (0, None), (0x0c123456, None), (A, None), (eA + 16, None), (vA - 4, None)]
bad = []
for p, want_ in cases:
    got = g.back(p)
    if got != (p if want_ is None else want_):
        bad.append('%#x -> %s (want %#x)' % (p, got if isinstance(got, tuple) else hex(got), p if want_ is None else want_))
check('grid_back: headers -> the 700 grids, entries (and inside them) -> the 700 entries, the end -> the 700 end, '
      'past the end / inside a header / other pointers unchanged, r1..r14 kept (%d cases)' % len(cases), not bad, bad[:4])
g = GRig()
A = g.grid(0x0c900000, 40, 1)
g.conv(A)
check('grid_back: a pointer into buffer 1 before any grid is there: unchanged', g.back(GB1 + 0x1c) == GB1 + 0x1c)

# what the MK2 code reads from the converted grid: FUN_0932af52 from 0x0932b01e (the record's +0x78 / +0x7c, the hook at
# 0x0932b054) to 0x0932b18a, on this app with a 700 grid and on the stock MK2 app with the MK2's own layout of the same
# grid ({0x00140000, n, n*20, flag, 0x00010000, 0, entries} + {beat | tempo << 16, ms, -1, -1, us 0}): the context words
# +0x100..+0x13f must agree (but +0x108, the grid pointer itself)
FRAG = (0x0932b01e, 0x0932b18a)


def af52(c, at, stop, grid, roff=0):
    """run the fragment on CPU c (the grid already in its memory; roff = the DB record's GRID offset word +0x88) ->
    the context words +0x100..+0x13f"""
    c.r[15] = STACK
    rec, ctx = 0x0c800000, 0x0c810000
    c.poke32(rec + 0x78, 0x11223344)
    c.poke32(rec + 0x7c, grid)
    c.poke32(rec + T.GRID_REC_OFF, roff & 0xffffffff)
    for o in range(0x100, 0x140, 4):
        c.poke32(ctx + o, 0xdeadbeef)
    c.r[1], c.r[4], c.r[6], c.r[7], c.r[13], c.r[14] = 0, 0xffffffff, 0x104, 0, ctx, rec
    c.call(at, (), max_steps=1000000, pr=stop)
    return [c.peek32(ctx + o) for o in range(0x100, 0x140, 4)]


bad = []
skip = (0x108 - 0x100) // 4
GOFF = (0x110 - 0x100) // 4                   # analysis +0x110: the GRID offset (the MK2 reads its grid header +0x14)
# (offset, the record word): the GRID offset in ms as the DB record carries it - a positive one, a negative one as a
# 32-bit signed word and with only its low half set, the extremes of the .DAT's int16
OFFS = ((0, 0), (280, 280), (-100, -100), (-100, 0xff9c), (530, 530), (32767, 32767), (-32768, -32768))
for n, flag, first in ((1, 0, 1), (2, 1, 3), (5, 0, 4), (300, 1, 2)):
  for off, roff in (OFFS if n == 5 else OFFS[:3]):
    g = GRig()
    src = g.grid(0x0c900000, n, 5, flag, first)
    got = af52(g.cpu, C(FRAG[0]), C(FRAG[1]), src, roff)
    m2 = CPU(bytearray(fm.d))                 # the stock MK2 with its own layout of the same grid (+0x14 = the offset)
    mg = 0x0c900000
    for k, v in enumerate((0x00140000, n, n * 20, flag, 0x00010000, off & 0xffff, mg + 0x1c)):
        m2.poke32(mg + 4 * k, v)
    for i, e in enumerate(g.grids[src][2]):
        for k, v in enumerate(e + [0]):
            m2.poke32(mg + 0x1c + 20 * i + 4 * k, v)
    ref = af52(m2, FRAG[0], FRAG[1], mg)
    # ours: the signed offset (exts.w); the stock MK2: the same halfword zero-extended (extu.w), the rest equal
    if [x for i, x in enumerate(got) if i not in (skip, GOFF)] != [x for i, x in enumerate(ref) if i not in (skip, GOFF)] or \
            got[skip] != GB0 or ref[skip] != mg or got[GOFF] != off & 0xffffffff or ref[GOFF] != off & 0xffff or \
            ((g.cpu.peek32(GB0 + 0x14) & 0xffff) ^ 0x8000) - 0x8000 != off or \
            g.cpu.peek32(src + 0x14) != g.grids[src][2][0][0]:
        bad.append('n %d offset %d: %s / MK2 %s' % (n, off, [hex(x) for x in got], [hex(x) for x in ref]))
check('FUN_0932af52 (MK2 code, 0x0932b01e..0x0932b18a) reads the converted grid as the stock MK2 reads its own: context '
      '+0x100..+0x13f equal (count, flag +0xc, entry 0, entry count-1; 4 grids; no memory: gc_own -> grid_conv\'s '
      'buffer 0); the GRID offset: the DB record +0x88 -> converted grid +0x14 (gc_off) -> analysis +0x110 = the signed '
      'offset (exts.w; the stock MK2 = the same halfword unsigned), %d offsets incl. -100 / -32768, the 700 grid '
      'untouched' % len(OFFS), not bad, '; '.join(bad)[:300])
# the patched halfword without the patch (mutant): -100 reads as 65436
g = GRig()
src = g.grid(0x0c900000, 5, 5)
_ng = C(T.GRID_SIGN[0])
g.cpu.wb(_ng, T.GRID_SIGN[1] & 0xff)
g.cpu.wb(_ng + 1, T.GRID_SIGN[1] >> 8)
_mut = af52(g.cpu, C(FRAG[0]), C(FRAG[1]), src, -100)
check('mutant: the grid offset read back as extu.w (the MK2\'s) gives -100 as %#x (the check above catches it)' % _mut[GOFF],
      _mut[GOFF] == 0xff9c and u16(a_out, _ng) == T.GRID_SIGN[2])

# ------------------------------------------------------------------ owned grids (the slot analysis lifetime
# fix): gc_own (the gridfix stub's callee), its sweep, gfree (the copied core's frees of a grid handle), grid_back's
# registry, mirror_sync's BUSY / PASS - on the interpreter with edbmalloc / edbfree stubbed by a fake heap that records
# every allocation and free and poisons freed blocks
G = S['greg']
GO, GSW, GFR, GFA, MS = L['gc_own'], L['go_sweep'], L['gfree'], L['gfree_a'], L['mirror_sync']
GH, GE, GN, GES = G['hdr'], G['ent'], G['n'], G['esz']
GFIELDS = ('conv', 'cend', 'g700', 'ent700', 'm', 'gsz', 'state', 'stamp')
HDRF = ('busy', 'pass', 'own', 'freed', 'fb', 'rel', 'full', 'nomem', 'amiss', 'bskip')    # header words +0..+0x24
FREE_, CLAIMED, LIVE, RELEASED, FREEING = 0, 1, 2, 3, 4
EDBMALLOC, EDBFREE = T.EDBMALLOC_700, T.EDBFREE_700
HEAP0, SR0 = 0x0d000000, 0x40000000           # (SR: MD = 1, IMASK 0, as a task runs)
CTX_N, CTX_O = S['new_ctx'], T.OLD_CTX


def RAMMAP(a):
    for lo, hi, nlo in S['ram']:
        if lo <= a < hi:
            return nlo + (a - lo)
    return None


# static: the hooks, the gfree sites (and no other edbfree word), the registry's place, the reference table
stub_lit = C(0x0932af08) + 0x14
GOF = L['gc_off']
check('owned grids: the gridfix stub calls gc_off (%#x) -> gc_own (%#x), gc_own\'s fallback is grid_conv' % (GOF, GO),
      u32(a_out, stub_lit) == GOF and u32(a_out, L['L_gf_own']) == GO and u16(a_out, L['L_gf_off']) == T.GRID_REC_OFF and
      u32(a_out, L['L_go_conv']) == L['grid_conv'] and
      u32(a_out, L['L_go_malloc']) == EDBMALLOC and u32(a_out, L['L_go_free']) == EDBFREE)


def gf_run(g, grid, roff, rec=0x0c800000):
    """gc_off as the stub calls it (r4 = the 700 grid, r14 = the DB record with its GRID offset word) -> (r0, regs
    kept, r4 back, the writes)"""
    c = g.cpu
    c.poke32(rec + T.GRID_REC_OFF, roff & 0xffffffff)
    for r_ in (1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13):
        c.r[r_] = 0x3000 + r_
    c.r[14] = rec
    c.r[15] = STACK
    n0 = len(c.writes)
    v = c.call(GOF, (grid,), max_steps=3000000)
    return v, all(c.r[r_] == 0x3000 + r_ for r_ in (1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13)) and c.r[14] == rec, \
        c.r[4] == grid, c.writes[n0:]


# gc_off on the interpreter: a converted grid gets the record's offset in its header +0x14 (also on a cache hit, a
# second record's offset), the 700 grid and the record are never written; a refused grid (count 0) and no grid come
# back unchanged with nothing written into them
bad = []
g = GRig()
src = g.grid(0x0c900000, 5, 5)
img0 = [g.cpu.peek32(src + 4 * k) for k in range(5 + 4 * 5)]
for roff, want in ((-100, 0xff9c), (280, 280), (0xff9c, 0xff9c), (0, 0)):
    v, kept, r4b, wr = gf_run(g, src, roff)
    if v != GB0 or not kept or not r4b or g.cpu.peek32(GB0 + 0x14) & 0xffff != want or \
            any(src <= a < src + 4 * len(img0) or 0x0c800000 <= a < 0x0c800100 for a, n_, x in wr):
        bad.append('offset %#x: r0 %#x kept %s r4 %s +0x14 %#x' % (roff, v, kept, r4b, g.cpu.peek32(GB0 + 0x14)))
z = g.grid(0x0c980000, 0, 7)
v, kept, r4b, wr = gf_run(g, z, 0x1234)
if v != z or not kept or not r4b or any(z <= a < z + 0x20 for a, n_, x in wr):
    bad.append('count 0: r0 %#x, writes %s' % (v, [(hex(a), x) for a, n_, x in wr if z <= a < z + 0x20]))
v, kept, r4b, wr = gf_run(g, 0, 0x1234)
if v != 0 or not kept or any(a < 0x100 for a, n_, x in wr):
    bad.append('no grid: r0 %#x' % v)
check('gc_off: the DB record\'s GRID offset (+%#x, low half) -> the converted grid +0x14 (4 offsets incl. -100 as a '
      'word and as a halfword, a cache hit included), r0 = the converted grid, r1..r3 / r6..r14 kept, r4 = the 700 grid; '
      'the 700 grid / record never written; count 0 / no grid: back unchanged, nothing written' % T.GRID_REC_OFF,
      not bad and [g.cpu.peek32(src + 4 * k) for k in range(len(img0))] == img0, bad)
ef = {w['pool']: u32(a_out, C(w['pool'])) for w in words if w['cls'] == 'ext' and w['a'] == T.EDBFREE_MK2}
gf_sites = sorted(p for p, v in ef.items() if v == GFR)
gfa_sites = sorted(p for p, v in ef.items() if v == GFA)
check('gfree_a at A_free3\'s grid-handle free (MK2 %#x), gfree at the two failed opens (MK2 %s), the other %d edbfree '
      'pool words still edbfree' % (T.GFREE_A3, ' '.join('%#x' % a for a in T.GFREE_LITS if a != T.GFREE_A3), len(ef) - 3),
      gfa_sites == [T.GFREE_A3] == [0x0932d040] and gf_sites == sorted(a for a in T.GFREE_LITS if a != T.GFREE_A3) and
      all(v == EDBFREE for p, v in ef.items() if p not in T.GFREE_LITS) and
      sorted(G['gfree_at']) == sorted(C(a) for a in T.GFREE_LITS) and G['gfree_a_at'] == C(T.GFREE_A3),
      {hex(p): hex(v) for p, v in ef.items()})
reg_end = GE + GN * GES
check('registry %#x..%#x: %d entries of %#x after a %#x header, inside the RAM block init_shim clears (L_ram1 = %#x), '
      'below the stray-pointer zone %#x, zero in the image' % (GH, reg_end, GN, GES, GE - GH, u32(a_out, L['L_ram1']),
                                                               T.RAM_STRAY_FLOOR),
      S['ram_base'] <= GH and GE == GH + T.GREG_HDR and reg_end <= S['ram_end'] == u32(a_out, L['L_ram1']) and
      S['ram_end'] <= T.RAM_STRAY_FLOOR and S['ram_end'] <= S['ram_end_cap'] and not any(a_out[GH - B:reg_end - B]))
SFON = bool((S.get('shadowfix') or {}).get('on'))
want_refs = [CTX_N + o for o in (0x440, 0x3e8, 0x3ec) + ((0x4ac, 0x4b0) if SFON else ())]
for base, cnt in ((0x0b5e4f3c, 5), (0x0b5e7778, 10), (0x0b5ec7f0, 9)):
    want_refs += [RAMMAP(base) + 0x80c * i + 0x124 for i in range(cnt)]
want_refs += [CTX_O + o for o in (0x3a8, 0x35c, 0x360) + ((0x3f8, 0x3fc) if SFON else ())] + [0x09d29164 + 0x104,
                                                                                         0x0a8be650, 0x0c0ce41c]
want_refs += [GCACHE, GCACHE + 16]
tab = []
a_ = L['gc_refs']
while u32(a_out, a_):
    tab.append(u32(a_out, a_)); a_ += 4
check('sweep reference table: %d words (MK2 ctx +0x440/+0x3e8/+0x3ec (+ set B +0x4ac/+0x4b0 with MK2CORE_SHADOWFIX), the 24 AnaMgr pool entries\' grid handle +0x124, '
      '700 ctx +0x3a8/+0x35c/+0x360, the shadow analysis +0x104, the deck word 0x0a8be650, the waveform request '
      '0x0c0ce41c, grid_conv\'s two cache keys)' % len(want_refs), tab == want_refs == G['refs'],
      [hex(x) for x in tab[:6]])
# init_shim's boot clear: L_ram0..L_ram1 (the whole block) but the BUSY word (L_rbusy = GREG +0)
check('init_shim clears %#x..%#x but the registry\'s BUSY word (%#x, zero in the image): L_rbusy' % (
      S['ram_base'], S['ram_end'], GH), u32(a_out, L['L_ram0']) == S['ram_base'] and
      u32(a_out, L['L_ram1']) == S['ram_end'] and u32(a_out, L['L_rbusy']) == GH and u32(a_out, GH) == 0)
check('shim area: %#x of %#x bytes used' % (G['shim_used'], T.SHIM_SIZE), G['shim_used'] <= T.SHIM_SIZE)


class Heap:
    """the fake edb heap: blocks from HEAP0 up, filled with 0xA5 (uncleared heap memory); free -> poisoned (0xdeadbeef);
    a free of anything that is not a live block lands in .bad (the real edbfree rejects it); calls made with
    interrupts masked land in .masked"""
    def __init__(self, c, fail=0, misalign=0, reuse=False):
        self.c, self.top, self.live, self.allocs, self.frees, self.bad, self.masked = c, HEAP0, {}, [], [], [], []
        self.fail, self.misalign, self.free_at, self.freed_ever = fail, misalign, [], set()
        self.reuse, self.freel = reuse, []          # (reuse: freed blocks handed out again, first fit, newest first)
        c.stubs[EDBMALLOC] = self.malloc
        c.stubs[EDBFREE] = self.free

    def imask(self):
        return (getattr(self.c, 'sr', SR0) >> 4) & 15

    def block(self, n):
        a = self.top + (2 if self.misalign else 0)
        self.misalign = max(0, self.misalign - 1)
        self.top = (a + n + 0x40 + 15) & ~15
        for o in range(0, n, 4):
            self.c.poke32(a + o, 0xa5a5a5a5)
        self.live[a] = n
        return a

    def malloc(self, c):
        if self.imask():
            self.masked.append(('malloc', c.r[4]))
        if self.fail:
            self.fail -= 1
            c.r[0] = 0
            return
        for i in range(len(self.freel) - 1, -1, -1):
            a, sz = self.freel[i]
            if sz >= c.r[4]:
                del self.freel[i]
                for o in range(0, c.r[4], 4):
                    c.poke32(a + o, 0xa5a5a5a5)
                self.live[a] = sz
                self.allocs.append((a, c.r[4]))
                c.r[0] = a
                return
        a = self.block(c.r[4])
        self.allocs.append((a, c.r[4]))
        c.r[0] = a

    def free(self, c):
        p = c.r[4]
        if self.imask():
            self.masked.append(('free', p))
        self.free_at.append((p, len(c.writes)))
        if p in self.live:
            n = self.live.pop(p)
            self.frees.append(p)
            self.freed_ever.add(p)
            for o in range(0, n & ~3, 4):
                c.poke32(p + o, 0xdeadbeef)
            if self.reuse:
                self.freel.append((p, n))
        else:
            self.bad.append(p)
        c.r[0] = 0


class ORig(GRig):
    """GRig + the fake heap (edbmalloc / edbfree), a task's SR"""
    def __init__(self, fail=0, misalign=0, pool=True, fill=True, reuse=False):
        GRig.__init__(self, pool, fill)
        c = self.cpu
        c.sr = SR0
        self.h = Heap(c, fail, misalign, reuse)
        self.wm = {}                               # registry / header word -> the IMASK of each write to it
        w0 = c.write

        def w(a, n, v, c=c, w0=w0):
            p = a & 0x1fffffff
            if GH <= p < GE + GN * GES:
                self.wm.setdefault(p, []).append(((getattr(c, 'sr', SR0) >> 4) & 15, v & 0xffffffff))
            w0(a, n, v)
        c.write = w

    def hgrid(self, n, seed, flag=0, first=1):
        """a 700 grid in a heap block of its own (the DB's reply grid)"""
        at = self.h.block(0x14 + 16 * n)
        return self.grid(at, n, seed, flag, first)

    def call(self, fn, args, keep=KEEP, steps=3000000):
        c = self.cpu
        for r_ in keep:
            c.r[r_] = 0x3000 + r_
        c.r[15] = STACK
        n0 = len(c.writes)
        v = c.call(fn, args, max_steps=steps)
        kept = all(c.r[r_] == 0x3000 + r_ for r_ in keep) and getattr(c, 'sr', SR0) == SR0
        return v, kept, c.writes[n0:]

    def own(self, g):
        v, kept, w = self.call(GO, (g,), keep=(1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14))
        return v, kept and self.cpu.r[4] == g, w

    def gfree(self, p):
        return self.call(GFR, (p,), keep=(8, 9, 10, 11, 12, 13, 14))

    def gfa(self, p):
        return self.call(GFA, (p,), keep=(8, 9, 10, 11, 12, 13, 14))

    def ms(self):
        return self.call(MS, (), keep=tuple(range(1, 15)), steps=400000)

    def ent(self, i):
        return dict(zip(GFIELDS, [self.cpu.peek32(GE + GES * i + 4 * k) for k in range(8)]))

    def hdr(self):
        return dict(zip(HDRF, [self.cpu.peek32(GH + 4 * k) for k in range(len(HDRF))]))

    def used(self):
        return [i for i in range(GN) if self.ent(i)['state'] != FREE_ or self.ent(i)['conv']]

    def owned_ok(self, v, g):
        """v = g's converted grid in the MK2 layout, + the zero end entry"""
        c = self.cpu
        n, flag, E = self.grids[g]
        m = min(n, GMAX)
        if [c.peek32(v + 4 * k) for k in range(7)] != [0x00140000, m, m * 20, flag, 0x00010000, 0, v + 0x1c]:
            return False
        if any([c.peek32(v + 0x1c + 20 * i + 4 * k) for k in range(5)] != E[i] + [0] for i in range(m)):
            return False
        return all(c.peek32(v + 0x1c + 20 * m + 4 * k) == 0 for k in range(5))


def ok_writes(w, *ranges):
    return inside(w, (STACK - 128, STACK), *ranges)


HDR_R = (GH, GE)
# fill: as grid_conv's buffer (same words but the entries pointer) + the zero end entry, an allocation of exactly
# 0x1c + 20 (m + 1) bytes, the registry entry, r1..r14 kept, SR as it was, nothing else written
bad = []
for n, flag in ((1, 0), (2, 1), (750, 0), (4096, 1), (4097, 0)):
    r = ORig()
    g = r.hgrid(n, 7, flag, 2)
    v, kept, w = r.own(g)
    m = min(n, GMAX)
    a_, sz = r.h.allocs[-1] if r.h.allocs else (None, None)
    gv, _, _ = r.conv(g)                              # grid_conv on the same grid -> buffer 0
    same = all(r.cpu.peek32(v + o) == r.cpu.peek32(gv + o) for o in range(0, 0x1c + 20 * m, 4) if o != 0x18)
    e = r.ent(0)
    ew = [a for a, n_, x in w if GE <= a < GE + GES]
    order = ew[:1] == [GE + 0x18] and ew[-1] == GE and ew.count(GE) == 1        # claimed first, conv last
    masks = r.wm.get(GE + 0x18) == [(15, CLAIMED), (0, LIVE)] and r.wm.get(GE) == [(0, v)]
    if not (v == a_ and sz == 0x1c + 20 * (m + 1) and r.owned_ok(v, g) and same and kept and order and masks and
            e == {'conv': v, 'cend': 0x1c + 20 * m, 'g700': g, 'ent700': g + 0x14, 'm': m, 'gsz': 0x14 + 16 * n + 1,
                  'state': LIVE, 'stamp': 0} and r.hdr()['own'] == 1 and r.h.frees == [] and r.h.bad == [] and
            ok_writes(w, (v, v + sz), (GE, GE + GES), HDR_R)):
        bad.append('n %d: v %#x alloc %s same %s kept %s order %s masks %s ent %s' % (n, v, (a_, sz), same, kept, order,
                                                                                    r.wm.get(GE + 0x18), e))
check('gc_own counts 1 / 2 / 750 / 4096 / 4097: an edbmalloc block of exactly 0x1c + 20 x (m + 1) bytes (m = min(n, '
      '4096)) holding grid_conv\'s words (header, every entry) + a zero end entry, the registry entry {conv, cend, g700, '
      'ent700, m, gsz, LIVE, 0} (claimed with interrupts masked, conv written last), r1..r14 + SR kept, nothing else '
      'written', not bad, '; '.join(bad))
r = ORig()
g = r.hgrid(3, 1)
r.cpu.poke32(g + 4, 0)
v, kept, w = r.own(g)
v0, kept0, w0 = r.own(0)
check('gc_own count 0 / null: the input back through grid_conv, no allocation, no registry entry',
      v == g and v0 == 0 and kept and kept0 and r.h.allocs == [] and r.used() == [] and r.hdr()['fb'] == 2 and
      ok_writes(w + w0, HDR_R))
# the copied core's DB reply code on an owned grid = the stock MK2 on its own layout of the same grid
bad = []
for n, flag, first in ((1, 0, 1), (5, 1, 4), (300, 0, 2)):
    r = ORig()
    src = r.hgrid(n, 5, flag, first)
    got = af52(r.cpu, C(FRAG[0]), C(FRAG[1]), src)
    m2 = CPU(bytearray(fm.d))
    mg = 0x0c900000
    for k, v in enumerate((0x00140000, n, n * 20, flag, 0x00010000, 0, mg + 0x1c)):
        m2.poke32(mg + 4 * k, v)
    for i, e_ in enumerate(r.grids[src][2]):
        for k, v in enumerate(e_ + [0]):
            m2.poke32(mg + 0x1c + 20 * i + 4 * k, v)
    ref = af52(m2, FRAG[0], FRAG[1], mg)
    own_ = r.h.allocs[0][0] if r.h.allocs else None
    if [x for i, x in enumerate(got) if i != skip] != [x for i, x in enumerate(ref) if i != skip] or \
            got[skip] != own_ or r.ent(0)['conv'] != own_ or not r.owned_ok(own_, src):
        bad.append('n %d: %s / MK2 %s' % (n, [hex(x) for x in got], [hex(x) for x in ref]))
check('FUN_0932af52 (0x0932b01e..0x0932b18a) with gc_own: +0x108 = the reply\'s own grid, the other context words = the '
      'stock MK2\'s on its own layout (3 grids)', not bad, '; '.join(bad)[:300])

# release / sweep
HOLD = []                                          # (reference word, value maker) pairs: every word, both blocks
for i, a in enumerate(G['refs']):
    HOLD.append((a, ('conv', 'conv_in', 'conv_end', 'g700', 'g700_in', 'g700_end')[i % 6]))
    HOLD.append((a, ('g700_in', 'g700', 'g700_end', 'conv_end', 'conv', 'conv_in')[i % 6]))


def val(kind, v, g, n=8):
    return {'conv': v, 'conv_in': v + 0x1c + 20 * 3 + 8, 'conv_end': v + 0x1c + 20 * n, 'g700': g,
            'g700_in': g + 0x14 + 16 * 5 + 4, 'g700_end': g + 0x14 + 16 * n}[kind]


def released(r, n=8):
    g = r.hgrid(n, 9)
    v = r.own(g)[0]
    r.gfree(v)
    return v, g


r = ORig()
v, g = released(r)
e = r.ent(0)
r.cpu.poke32(GH + 4, 3)
x, kept, w = r.gfree(v)
e2 = r.ent(0)
check('gfree on a registered grid: RELEASED, stamp = PASS (0, then 3 on a second release), nothing freed, the releases '
      'counted, only the entry\'s state / stamp and the counter written (interrupts masked), r8..r14 + SR kept',
      e['state'] == RELEASED and e['stamp'] == 0 and e2['state'] == RELEASED and e2['stamp'] == 3 and kept and
      r.h.frees == [] and r.h.bad == [] and r.hdr()['rel'] == 2 and
      sorted(a_ for a_, n_, x_ in w) == [GH + 0x14, GE + 0x18, GE + 0x1c] and
      all(m_ == 15 for a_ in (GH + 0x14, GE + 0x18, GE + 0x1c) for m_, x_ in r.wm[a_][-1:]), (e, e2, kept, w))
bad = []
for case in ('live', 'pass0', 'pass1', 'busy'):
    r = ORig()
    g = r.hgrid(8, 9)
    v = r.own(g)[0]
    if case != 'live':
        r.gfree(v)
    r.cpu.poke32(GH + 4, {'live': 9, 'pass0': 0, 'pass1': 1, 'busy': 2}[case])
    if case == 'busy':
        r.cpu.poke32(GH, 1)
    r.own(r.hgrid(4, 3))
    if r.h.frees or r.ent(0)['conv'] != v:
        bad.append(case)
check('sweep keeps a grid: LIVE (never released) / 0 or 1 mirror_sync passes since the release / a mirror_sync running '
      '(BUSY 1)', not bad, bad)
bad = []
for a, kind in HOLD:
    r = ORig()
    v, g = released(r)
    r.cpu.poke32(GH + 4, 2)
    old = r.cpu.peek32(a)
    r.cpu.poke32(a, val(kind, v, g))
    r.own(r.hgrid(3, 4))
    held = r.h.frees == [] and r.ent(0)['state'] == RELEASED and r.ent(0)['conv'] == v
    r.cpu.poke32(a, old)
    r.own(r.hgrid(3, 5))
    if not held or r.h.frees != [v, g]:
        bad.append('%#x %s: held %s frees %s' % (a, kind, held, [hex(x) for x in r.h.frees]))
check('sweep keeps a released grid while any of the %d reference words points into the converted grid or its 700 grid '
      '(header, inside an entry, the end entry; %d cases), frees both once it is gone' % (len(G['refs']), len(HOLD)),
      not bad, '; '.join(bad[:4]))
r = ORig()
v, g = released(r)
r.cpu.poke32(GH + 4, 2)
outside = [v - 4, v + 0x1c + 20 * 9, g - 4, g + 0x14 + 16 * 8 + 1, 0, 0x0c123456]
for a, x in zip(G['refs'], outside):
    r.cpu.poke32(a, x)
w0 = len(r.cpu.writes)
vn = r.own(r.hgrid(3, 6))[0]
ew = [(i, a_ - GE, x) for i, (a_, n_, x) in enumerate(r.cpu.writes[w0:]) if GE <= a_ < GE + GES]
conv_clr = [i for i, o, x in ew if o == 0 and x == 0]
first_free = [k - w0 for p, k in r.h.free_at if p == v]
last_free = [k - w0 for p, k in r.h.free_at if p == g]
after = [(o, x) for i, o, x in ew if last_free and i >= last_free[0]]
check('sweep frees a released, unreferenced grid (words just outside both blocks are no reference): the entry\'s state '
      'FREEING and conv 0 first, then edbfree(conv), edbfree(700 grid), each once, with interrupts as the caller had '
      'them, then every other field 0 and the state FREE last; the free counted, SR kept; the same call\'s new grid '
      'then takes the entry', r.h.frees == [v, g] and r.h.bad == [] and not r.h.masked and conv_clr and first_free and
      [(o, x) for i, o, x in ew if i < first_free[0]] == [(0x18, FREEING), (0, 0)] and
      after[:8] == [(4, 0), (8, 0), (12, 0), (16, 0), (20, 0), (28, 0), (24, FREE_), (24, CLAIMED)] and
      r.hdr()['freed'] == 1 and r.cpu.sr == SR0 and r.ent(0)['conv'] == vn and r.ent(0)['state'] == LIVE and
      (15, FREEING) in r.wm[GE + 0x18] and (15, 0) in r.wm[GE] and (0, FREE_) in r.wm[GE + 0x18],
      (r.h.frees, r.h.bad, r.h.masked, ew[:12], first_free, last_free))
r = ORig()
v, g = released(r)
r.cpu.poke32(GH + 4, 5)
r.gfree(v)
st = r.ent(0)['stamp']
r.cpu.poke32(GH + 4, 6)
r.own(r.hgrid(3, 7))
kept6 = r.h.frees == []
r.cpu.poke32(GH + 4, 7)
r.own(r.hgrid(3, 8))
check('gfree twice: the stamp refreshed (the later release counts), freed once', st == 5 and kept6 and
      r.h.frees == [v, g] and r.h.bad == [] and r.hdr()['rel'] == 2)
# the same 700 grid in two replies (not seen from the 700 DB; a guard): each reply its own converted grid, the 700
# grid freed once, by the last entry that holds it
r = ORig()
g = r.hgrid(8, 9)
v1 = r.own(g)[0]
v2 = r.own(g)[0]
r.gfree(v1)
r.cpu.poke32(GH + 4, 2)
r.own(r.hgrid(2, 1))
f1 = list(r.h.frees)
r.gfree(v2)
r.cpu.poke32(GH + 4, 4)
r.own(r.hgrid(2, 2))
check('the same 700 grid in two replies: two converted grids; the first release frees only its conv (the 700 grid '
      'is still registered), the second frees its conv and then the 700 grid - each block once',
      v1 != v2 and f1 == [v1] and r.h.frees == [v1, v2, g] and r.h.bad == [], [hex(x) for x in r.h.frees])
# gfree of what is not a registered grid -> edbfree, the pointer unchanged; the registry untouched
r = ORig()
g = r.hgrid(8, 9)
v = r.own(g)[0]
before = [r.ent(i) for i in range(GN)]
res_ = [r.gfree(p) for p in (0x0c123450, 0, GB0, v + 0x1c, g)]
check('gfree pass-through: a non-registry pointer, 0, the fallback buffer, a pointer inside an owned grid, a 700 grid '
      '-> edbfree with that pointer (r8..r14 + SR kept), the registry unchanged',
      r.h.bad == [0x0c123450, 0, GB0, v + 0x1c] and r.h.frees == [g] and all(k for _, k, _ in res_) and
      [r.ent(i) for i in range(GN)] == before, [hex(x) for x in r.h.bad])
# registry full / no memory / misaligned / refused grids -> grid_conv (buffer 0), nothing owned, nothing leaked
r = ORig()
vs = [r.own(r.hgrid(4, k))[0] for k in range(GN)]
g33 = r.hgrid(6, 40)
v33, kept, w = r.own(g33)
full_ok = (len(set(vs)) == GN and all(r.ent(i)['state'] == LIVE for i in range(GN)) and v33 == GB0 and
           r.holds(GB0, g33) and len(r.h.allocs) == GN and r.hdr()['full'] == 1 and r.hdr()['fb'] == 1 and kept)
r.gfree(vs[3])
r.cpu.poke32(GH + 4, 2)
v34 = r.own(r.hgrid(6, 41))[0]
check('registry full (32 LIVE): the 33rd reply -> grid_conv\'s buffer 0, no allocation, counted; after one release + '
      'sweep the next reply is owned again (in the freed entry)',
      full_ok and len(r.h.frees) == 2 and r.h.frees[0] == vs[3] and r.ent(3)['conv'] == v34 and
      v34 not in (GB0, GB1), (full_ok, [hex(x) for x in r.h.frees], hex(v34)))
r = ORig(fail=1)
g = r.hgrid(6, 1)
v, kept, w = r.own(g)
v2 = r.own(r.hgrid(5, 2))[0]
check('no memory (edbmalloc 0): grid_conv\'s buffer 0, the claimed entry FREE again, counted; the next reply owned',
      v == GB0 and r.holds(GB0, g) and kept and r.hdr()['nomem'] == 1 and r.hdr()['fb'] == 1 and
      r.ent(0)['conv'] == v2 and len(r.h.allocs) == 1 and r.used() == [0])
r = ORig()
g = r.hgrid(6, 1)
r.h.misalign = 1
v, kept, w = r.own(g)
check('a misaligned edbmalloc block: freed again, grid_conv\'s buffer 0, the entry FREE, counted',
      v == GB0 and r.holds(GB0, g) and kept and len(r.h.allocs) == 1 and r.h.frees == [r.h.allocs[0][0]] and
      r.h.allocs[0][0] % 4 == 2 and r.hdr()['nomem'] == 1 and r.used() == [])
r = ORig()
g1 = r.hgrid(6, 1)
r.cpu.poke32(g1 + 16, g1 + 0x18)                  # entries not right after the header
g2 = r.hgrid(2, 2)
r.cpu.poke32(g2 + 4, 0x01000000)                  # count over 0xffffff (the conversion would cut it; key reads none)
v1, k1, _ = r.own(g1)
v2, k2, _ = r.own(g2)
check('grids gc_own does not own (entries not right after the header; count > 0xffffff): grid_conv\'s path, no '
      'allocation', v1 in (GB0, GB1) and v2 in (GB0, GB1) and k1 and k2 and r.h.allocs == [] and r.used() == [] and
      r.hdr()['fb'] == 2)
# grid_back: owned LIVE / RELEASED grids through the registry, a fallback grid through the cache, freed -> unchanged
bad = []
r = ORig()
A = r.hgrid(40, 1)
Bg = r.hgrid(4097, 2)
vA, vB = r.own(A)[0], r.own(Bg)[0]
r.cpu.poke32(GH + 4, 0)
eA, eB = A + 0x14, Bg + 0x14
for phase in ('live', 'released'):
    cases = [(vA, A), (vB, Bg), (vA + 0x1c, eA), (vA + 0x1c + 20 * 7, eA + 16 * 7), (vA + 0x1c + 20 * 7 + 4, eA + 16 * 7),
             (vA + 0x1c + 20 * 7 + 16, eA + 16 * 7), (vA + 0x1c + 20 * 40, eA + 16 * 40),
             (vB + 0x1c + 20 * 4095, eB + 16 * 4095), (vB + 0x1c + 20 * 4096, eB + 16 * 4096),
             (vA + 0x1c + 20 * 40 + 4, None), (vA + 0x1c + 20 * 41, None), (vA + 4, None), (vA + 0x18, None),
             (vA - 4, None), (0, None), (A, None), (0x0c123456, None)]
    for p, want_ in cases:
        got = r.back(p)
        if got != (p if want_ is None else want_):
            bad.append('%s %#x -> %s' % (phase, p, got if isinstance(got, tuple) else hex(got)))
    r.gfree(vA); r.gfree(vB)
Cg = r.hgrid(30, 3)
r.cpu.stubs[EDBMALLOC] = lambda c_: c_.r.__setitem__(0, 0)
vC = r.own(Cg)[0]
if not (vC == GB0 and r.back(vC) == Cg and r.back(vC + 0x1c + 20 * 30) == Cg + 0x14 + 16 * 30):
    bad.append('fallback %#x' % vC)
r.cpu.stubs[EDBMALLOC] = r.h.malloc
r.cpu.poke32(GH + 4, 2)
r.own(r.hgrid(2, 4))
if r.h.frees[:4] != [vA, A, vB, Bg] or r.back(vA) != vA or r.back(vB + 0x1c) != vB + 0x1c:
    bad.append('after the free: %s %s' % ([hex(x) for x in r.h.frees], hex(r.back(vA))))
check('grid_back through the registry (LIVE and RELEASED; 40 and 4097 beats): header -> the 700 grid, entries and '
      'inside them -> the 700 entries, the end entry -> the 700 end (4097: entry 4096), past it / inside the header / '
      'others unchanged; a fallback grid through the cache; a freed grid unchanged; r1..r14 kept', not bad,
      '; '.join(bad[:4]))
# mirror_sync: BUSY 1 while it runs (o8_mirror stubbed to look), 0 after, PASS + 1, SR kept; the 700 grid words through
# the registry
r = ORig()
g = r.hgrid(40, 2)
v = r.own(g)[0]
c = r.cpu
c.poke32(CTX_N + 0x440, v)
c.poke32(CTX_N + 0x3e8, v + 0x1c + 20 * 5)
c.poke32(CTX_N + 0x3ec, v + 0x1c + 20 * 40)
seen = []
if 'o8_mirror' in L:
    c.stubs[phys(L['o8_mirror'])] = lambda c_: seen.append((c_.peek32(GH), (getattr(c_, 'sr', SR0) >> 4) & 15))
x, kept, w = r.ms()
check('mirror_sync: BUSY 1 while it runs (interrupts on), 0 after, PASS 1 (both written with interrupts masked); 700 ctx +0x3a8 / +0x35c / +0x360 = the 700 '
      'grid / entry 5 / its end through the registry; r1..r14 + SR kept',
      kept and r.hdr()['busy'] == 0 and r.hdr()['pass'] == 1 and (seen == [(1, 0)] or 'o8_mirror' not in L) and
      r.wm[GH] == [(15, 1), (15, 0)] and r.wm[GH + 4] == [(15, 1)] and
      [c.peek32(CTX_O + o) for o in (0x3a8, 0x35c, 0x360)] == [g, g + 0x14 + 16 * 5, g + 0x14 + 16 * 40],
      (kept, r.hdr(), seen, [hex(c.peek32(CTX_O + o)) for o in (0x3a8, 0x35c, 0x360)]))
# the soak: 200 replies, each released after the next one (its ring entry and the MK2 context +0x440 move on), two
# mirror_syncs per reply - nothing leaks, nothing is freed twice or while held, the registry never fills
r = ORig()
c = r.cpu
ring = G['refs'][3:8]
prev, convs, grids, occ, wrong = None, [], [], 0, []
for i in range(200):
    g = r.hgrid(1 + (i * 7) % 40, 1 + i % 50, i & 1, 1 + i % 4)
    v, kept, w = r.own(g)
    if not (kept and r.owned_ok(v, g) and v not in (GB0, GB1)):
        wrong.append(i)
    convs.append(v); grids.append(g)
    c.poke32(ring[i % 5], v)
    c.poke32(CTX_N + 0x440, v)
    if prev is not None:
        c.poke32(ring[(i - 1) % 5], 0)
        r.gfa(prev)                                # (A_free3's word: gfree_a)
    r.ms(); r.ms()
    if c.peek32(CTX_O + 0x3a8) != g:
        wrong.append(('3a8', i))
    occ = max(occ, len(r.used()))
    prev = v
fr = r.h.frees
h_ = r.hdr()
check('soak, 200 replies released one reply later: conv + 700 grid of replies 0..197 freed exactly once each (in pairs, '
      'conv first), 198 released and 199 live still held, no other free, no free with interrupts masked, the registry '
      'at most %d entries (never full), no fallback; counters own 200 / freed 198 / released 199' % occ,
      not wrong and fr == [x for k in range(198) for x in (convs[k], grids[k])] and r.h.bad == [] and
      not r.h.masked and occ <= 3 and h_['own'] == 200 and h_['freed'] == 198 and h_['rel'] == 199 and
      h_['fb'] == 0 and h_['full'] == 0 and set(r.h.live) >= {convs[198], convs[199], grids[198], grids[199]} and
      len(r.h.live) == 4, (wrong[:4], len(fr), r.h.bad[:4], occ, h_))

# ------------------------------------------------------------------ gfree_a (A_free3's grid
# word: a miss is never passed on to edbfree), init_shim leaves BUSY alone, the BUSY skip counter, grid_conv's cache
# keys as reference words; then the real copied AnaMgr code (A7_next / A7_push / A7_drain / A7_retireC / A8_copy /
# A8_clr / A9_copy / A9_clr / A_free3) and DB_anal_rx's fragment driving gc_own / gfree_a / the sweep
from sh4emu import RET_SENTINEL
STACK2 = 0x0c6f0000


def snap(c):
    return (list(c.r), c.pc, c.pr, c.T, getattr(c, 'Q', 0), getattr(c, 'M', 0), c.macl, getattr(c, 'mach', 0),
            getattr(c, 'sr', SR0), c.fpscr, getattr(c, 'gbr', 0), c.steps, list(c.trace))


def restore(c, s_):
    c.r[:] = s_[0]
    c.pc, c.pr, c.T, c.Q, c.M, c.macl, c.mach, c.sr, c.fpscr, c.gbr, c.steps = s_[1:12]
    c.trace = s_[12]


def other_call(r, fn, args=(), steps=3000000):
    """fn run to completion as another task (its own stack, a task's SR); the caller restores the registers"""
    c = r.cpu
    c.r[15] = STACK2
    c.sr = SR0
    return c.call(fn, args, max_steps=steps)


def run_pre(r, fn, args, k, other, steps=3000000):
    """fn on r.cpu, preempted once at instruction boundary k (or the next with SR.IMASK 0: an interrupt is taken only
    there) by other(), with every register / T / SR / MAC / FPSCR saved and restored around it -> (r0, fired, n)"""
    c = r.cpu
    for i, v in enumerate(args):
        c.r[4 + i] = v
    c.r[15], c.sr, c.pr, c.pc, c.steps, c.trace = STACK, SR0, RET_SENTINEL, fn, 0, []
    fired, n = False, 0
    while c.pc != RET_SENTINEL:
        if n >= k and not fired and (c.sr >> 4) & 15 == 0:
            s_ = snap(c)
            other()
            restore(c, s_)
            fired = True
        c.step()
        n += 1
        if n > steps:
            raise EmuError('step limit')
    assert c.r[15] == STACK, 'stack imbalance'
    return c.r[0], fired, n


# gfree_a: a registered conv -> gfree's hit path; anything else -> no edbfree at all, counted
r = ORig()
g = r.hgrid(8, 9)
v = r.own(g)[0]
r.cpu.poke32(GH + 4, 4)
x, kept, w = r.gfa(v)
e = r.ent(0)
check('gfree_a (A_free3\'s grid word) on a registered grid = gfree: RELEASED, stamp = PASS, nothing freed, the release '
      'counted, only the entry\'s state / stamp and the counter written (interrupts masked), r8..r14 + SR kept',
      e['state'] == RELEASED and e['stamp'] == 4 and kept and not r.h.free_at and r.hdr()['rel'] == 1 and
      r.hdr()['amiss'] == 0 and sorted(a_ for a_, n_, x_ in w) == [GH + 0x14, GE + 0x18, GE + 0x1c] and
      all(m_ == 15 for a_ in (GH + 0x14, GE + 0x18, GE + 0x1c) for m_, x_ in r.wm[a_][-1:]), (e, kept, w))
r = ORig()
g = r.hgrid(8, 9)
v = r.own(g)[0]
gx = r.hgrid(8, 3)
vx = r.own(gx)[0]
r.gfa(vx)
r.cpu.poke32(GH + 4, 2)
r.own(r.hgrid(2, 1))                               # the sweep frees vx + gx
swept = r.h.frees == [vx, gx]
before = [r.ent(i) for i in range(GN)]
nf = len(r.h.free_at)
res_ = [r.gfa(p) for p in (0x0c123450, GB0, GB1, v + 0x1c, g, vx, 0)]
check('gfree_a never passes a pointer on: a non-registry pointer, buffer 0 / 1, a pointer inside an owned grid, a 700 '
      'grid, a conv the sweep already freed (a late second A_free3 of it), 0 -> no edbfree call, the registry unchanged, '
      '6 misses counted (not 0; interrupts masked), r8..r14 + SR kept',
      swept and len(r.h.free_at) == nf and all(k_ for _, k_, _ in res_) and [r.ent(i) for i in range(GN)] == before and
      r.hdr()['amiss'] == 6 and [m_ for m_, x_ in r.wm[GH + 0x20]] == [15] * 6 and
      all(a_ == GH + 0x20 for _, _, w_ in res_ for a_, n_, x_ in w_), (swept, r.hdr(), r.h.free_at[nf:]))
# the window gfree_a closes: the sweep freeing X (gc_own of the next reply), preempted at every boundary where
# interrupts are on by another task's late A_free3 of X (an A8_clr / A9_clr / drain preempted between clearing its
# field and its A_free3): X and its 700 grid freed exactly once - at once, or by a later sweep when the late release
# came first (its stamp) - never twice, never another block (the heap hands freed blocks out again); the reply owned.
# Negative control: the same through gfree (pass-through, the failed-open words) frees X twice at some boundaries.


def late_free(fn, collect):
    nk, bad_, dbl = 0, [], []
    for k in range(0, 100000):
        r = ORig(fill=False, reuse=True)
        c = r.cpu
        gX = r.hgrid(8, 1)
        vX = r.own(gX)[0]
        r.gfa(vX)
        c.poke32(GH + 4, 5)
        gN = r.hgrid(6, 2)
        v, fired, n = run_pre(r, GO, (gN,), k, lambda r=r, vX=vX: other_call(r, fn, (vX,)))
        if not fired:
            nk = k
            break
        c.poke32(G['refs'][3], v)                  # DB_anal_rx stores the reply's grid in its ring entry
        c.poke32(GH + 4, c.peek32(GH + 4) + 2)
        r.own(r.hgrid(3, 3))                       # a later reply's sweep
        twice = r.h.frees.count(vX) > 1 or r.h.frees.count(gX) > 1 or r.h.bad
        if twice:
            dbl.append(k)
        if collect and (twice or r.h.frees.count(vX) != 1 or r.h.frees.count(gX) != 1 or not r.owned_ok(v, gN) or
                        v not in r.h.live or r.h.masked):
            bad_.append((k, [hex(x_) for x_ in r.h.frees], [hex(x_) for x_ in r.h.bad]))
    return nk, bad_, dbl


nk, bad, _ = late_free(GFA, True)
nk2, _, dbl = late_free(GFR, False)
check('a late A_free3 of a grid the sweep is freeing (gfree_a, at each of %d boundaries of gc_own, the heap reusing '
      'addresses): conv + 700 grid freed exactly once, the new reply owned and kept; through gfree (pass-through) the '
      'same frees twice at %d boundaries (the window gfree_a closes)' % (nk, len(dbl)),
      not bad and nk > 500 and dbl, bad[:3])
# BUSY: a check the sweep skips for a running mirror_sync is counted (header +0x24), nothing freed until BUSY is 0
r = ORig()
g = r.hgrid(8, 9)
v = r.own(g)[0]
r.gfa(v)
r.cpu.poke32(GH + 4, 2)
r.cpu.poke32(GH, 1)
r.own(r.hgrid(2, 1))
k1 = (list(r.h.frees), r.hdr()['bskip'])
r.cpu.poke32(GH, 0)
r.own(r.hgrid(2, 2))
check('sweep stopped by BUSY 1: nothing freed, the skip counted (+0x24 = 1, written with interrupts masked); BUSY 0: '
      'conv + 700 grid freed, no new skip', k1 == ([], 1) and r.h.frees == [v, g] and r.hdr()['bskip'] == 1 and
      [m_ for m_, x_ in r.wm[GH + 0x24]] == [15], (k1, r.h.frees, r.hdr()))
# init_shim: the whole RAM block cleared but BUSY (zero in the image); a mirror_sync running across it ends at BUSY 0
INIT_L = u32(a_out, L['L_init'])


def init_rig(busy, pattern=True):
    r = ORig(fill=False)
    c = r.cpu
    if pattern:                                    # (uncleared RAM; the straddle cases keep the image's zeros)
        c.img[S['ram_base'] - B:S['ram_end'] - B] = b'\xa5' * (S['ram_end'] - S['ram_base'])
    c.poke32(GH, busy)
    c.stubs[phys(INIT_L)] = lambda c_: c_.r.__setitem__(0, 0)          # the MK2 init
    c.stubs[phys(T.CRE_MPF)] = lambda c_: c_.r.__setitem__(0, 0)       # no pool block (the MP4 part skipped)
    return r


bad = []
for busy in (0, 1):
    r = init_rig(busy)
    c = r.cpu
    c.stubs[phys(MS)] = lambda c_: None                                # (the boot's first mirror: its own check below)
    n0 = len(c.writes)
    c.r[15] = STACK
    c.call(L['init_shim'], (), max_steps=3000000)
    blk = bytes(c.img[S['ram_base'] - B:S['ram_end'] - B])
    nz = [S['ram_base'] + o for o in range(0, len(blk), 4) if blk[o:o + 4] != b'\0\0\0\0']
    if nz != ([GH] if busy else []) or c.peek32(GH) != busy or \
            not inside(c.writes[n0:], (S['ram_base'], S['ram_end']), (STACK - 64, STACK)):
        bad.append((busy, [hex(x_) for x_ in nz[:4]]))
r = init_rig(0, False)
_, fired, nms = run_pre(r, MS, (), 10 ** 9, lambda: None)
ks = [0, nms // 4, nms // 2, nms - 40]
for k in ks:
    r = init_rig(0, False)
    c = r.cpu
    _, fired, _ = run_pre(r, MS, (), k, lambda r=r: other_call(r, L['init_shim']))
    if not fired or c.peek32(GH) != 0:
        bad.append(('straddle', k, fired, hex(c.peek32(GH))))
# MK2CORE_FLAC: the FLAC heap: the MP4 area's pool block grows by FLAC_HEAP after grid buffer 1; init_shim
# stores {break, end} in fl_w (after ptn5, inside the cleared block); flac_sbrk moves the break, -1 past the end or with
# no block; every literal of the copied MK2 sbrk -> flac_sbrk; the FLAC code's private statics after ptn5; the two MD5
# constants (fw.FLAC_CONSTS) unchanged
if T.FLACV:
    import fw as _fw
    FI = S['flac']
    _g1 = (S["grid_sz"] + 15) & ~15
    _bad = []
    if not (FI['block'] == T.MP4_BLK + _g1 + T.FLAC_HEAP == 0x70010 and FI['heap_off'] == T.MP4_BLK + _g1 and
            FI['heap_size'] == T.FLAC_HEAP and S['ptn5'] + 16 <= FI['heap_words'] and FI['heap_words'] + 16 <= S['ram_end']
            and S['grid_pool'] and FI['sbrk'] == L['flac_sbrk']):
        _bad.append(('layout', FI, hex(S['ptn5'])))
    _pr = [tuple(x) for x in FI['private']]
    if [tuple(x[:2]) for x in _pr] != [tuple(x) for x in T.manual.PRIVATE_FLAC] or \
            any(not (S['ptn5'] + 16 <= n and n + (hi - lo) <= FI['heap_words']) for lo, hi, n in _pr) or \
            any(C(w['pool']) is None for w in words if w['cls'] == 'glob' and any(lo <= w['a'] < hi for lo, hi, n in _pr)):
        _bad.append(('private', _pr))
    for lo, hi, n in _pr:
        for w in words:
            if w['cls'] == 'glob' and lo <= w['a'] < hi and phys(u32(a_out, C(w['pool']))) != n + (w['a'] - lo):
                _bad.append(('private word', hex(w['pool'])))
    _sb = [w for w in words if w['cls'] == 'ext' and w['a'] == 0x094b13c6]
    if not _sb or any(phys(u32(a_out, C(w['pool']))) != L['flac_sbrk'] for w in _sb):
        _bad.append(('sbrk words', [hex(w['pool']) for w in _sb]))
    for pa, v in _fw.FLAC_CONSTS.items():
        if fm.u32(pa) != v or u32(a_out, C(pa)) != v:
            _bad.append(('const', hex(pa)))
    BLK = 0x0d000000

    def _fl_interp(img):
        """init_shim with and without a pool block, then flac_sbrk, on the interpreter over img -> list of faults"""
        global a_out
        a_keep, a_out = a_out, bytes(img)
        bad_ = []
        try:
            for pool in (True, False):
                r = init_rig(0, False)
                c = r.cpu
                seen = {}
                c.stubs[phys(MS)] = lambda c_: None
                if pool:
                    c.stubs[phys(T.CRE_MPF)] = lambda c_: (seen.update(pk=c_.r[5]), c_.r.__setitem__(0, 7))
                    c.stubs[phys(T.GET_MPF)] = lambda c_: (c_.poke32(c_.r[5], BLK), c_.r.__setitem__(0, 0))
                c.r[15] = STACK
                c.call(L['init_shim'], (), max_steps=3000000)
                hb, he = c.peek32(FI['heap_words']), c.peek32(FI['heap_words'] + 4)
                if pool:
                    if c.peek32(seen['pk'] + 8) != FI['block'] or hb != BLK + FI['heap_off'] or \
                            he != hb + T.FLAC_HEAP or c.peek32(S['grid_pool']['word']) != BLK + T.MP4_BLK or \
                            [c.peek32(a) for a in M['alac']] != [T.MP4_ALAC if T.ALACV else 0] * 2:
                        bad_.append(('init pool', hex(hb), hex(he)))
                    sb = []
                    for inc in (0x100, 0x2000, 0, T.FLAC_HEAP, T.FLAC_HEAP - 0x2100, 1):
                        c.r[15] = STACK
                        sb.append(c.call(L['flac_sbrk'], (inc,)))
                    want = [hb, hb + 0x100, hb + 0x2100, 0xffffffff, hb + 0x2100, 0xffffffff]
                    if sb != want or c.peek32(FI['heap_words']) != he:
                        bad_.append(('sbrk', [hex(x) for x in sb], [hex(x) for x in want]))
                else:
                    c.r[15] = STACK
                    if (hb, he) != (0, 0) or c.call(L['flac_sbrk'], (16,)) != 0xffffffff:
                        bad_.append(('no pool', hb, he))
        except Exception as e:                     # (a mutant may run off: that is a caught mutant)
            bad_.append(('run', type(e).__name__, str(e)[:80]))
        finally:
            a_out = a_keep
        return bad_

    _bad += _fl_interp(a_out)

    def _op_at(img, a, op, new):
        """img with the 16-bit opcode op at a replaced by new (None if op is not there)"""
        o = a - B
        if struct.unpack_from('<H', img, o)[0] != op:
            return None
        m = bytearray(img)
        struct.pack_into('<H', m, o, new)
        return m

    def _find_op(img, lo, hi, seq):
        """the address of the first 16-bit opcode sequence seq (masks allowed: (value, mask)) in [lo, hi)"""
        for a in range(lo, hi - 2 * len(seq) + 2, 2):
            if all(struct.unpack_from('<H', img, a - B + 2 * i)[0] & mk == v for i, (v, mk) in enumerate(seq)):
                return a
        return None

    # mutants of the new glue (each must fail _fl_interp): flac_sbrk's end test cmp/hi -> cmp/hs (an exact fit
    # refused), its break store (the delay slot's mov.l r2,@r1 -> nop), init_shim's heap-word store (mov.l r0,@r3 ->
    # nop).  (Dropping the no-pool test `bt fs_fail` is an equivalent mutant: without a block both words are 0 and the
    # end test refuses every increment > 0; flac_sbrk(0) is never called by the copied allocator.)
    _fs = phys(L['flac_sbrk'])
    _ish = _find_op(a_out, phys(L['init_shim']), phys(L['init_shim']) + 0x400,
                    [(0xd000, 0xff00), (0x302c, 0xffff), (0xd300, 0xff00), (0x2302, 0xffff)])
    _muts = [('sbrk cmp/hs', _op_at(a_out, _fs + 14, 0x3236, 0x3232)),
             ('sbrk break not stored', _op_at(a_out, _fs + 20, 0x2122, 0x0009)),
             ('init_shim heap store dropped', _op_at(a_out, _ish + 6, 0x2302, 0x0009) if _ish else None)]
    _mres = [(n_, m_ is not None and bool(_fl_interp(m_))) for n_, m_ in _muts]
    check('MK2CORE_FLAC mutants (%s) each fail the interpreter check' % ', '.join(n_ for n_, _ in _muts),
          all(ok for _, ok in _mres), _mres)
    # fw.FLAC_ZERO on this stage's output: zero, nothing this build wrote points into a range, no traced
    # code's copy loads / branches into one, nothing runs or jumps into the bytes before one (fw.flac_zero_check; words
    # inherited = the input's, the MK2 original's at that copy position, or the staged DSP program's); the syms say so
    _tjump = {t_ for pc_, k_, t_ in tr.branches} | {t_ for pc_, k_, t_ in tr.calls if t_} | \
        {x for pc_, (ma_, ts_) in tr.tables.items() for x in ts_}
    _spl = sorted((n_, n_ + (hi_ - lo_), lo_) for (lo_, hi_), n_ in spans.items())

    def _inh(a_, v_):
        if a_ - B + 4 <= len(a_in) and u32(a_in, a_) == v_:
            return True
        if S['dsp_base'] <= a_ < S['end']:
            return True
        for n_, e_, lo_ in _spl:
            if n_ <= a_ and a_ + 4 <= e_:
                return fm.u32(lo_ + (a_ - n_)) == v_
        return False
    _chw = {C(x) for x in tr.code if C(x) is not None}

    def _fz_run(img):
        try:
            return _fwz.flac_zero_check(img, C, _inh, _chw, tr.code, _tjump)
        except Exception as e:
            return [], ['run %s %s' % (type(e).__name__, e)]
    _fzd, _fzb = _fz_run(a_out)
    check('FLAC_ZERO: %d ranges (%d B) of untraced FLAC-span code zero; no word this build wrote points into one, no '
          'traced code loads / branches into one, no traced code or jump target before one; syms = the ranges' % (
              len(_fzd), sum(h - l for l, h in _fzd)),
          not _fzb and FI.get('zero') == [list(r) for r in _fzd], _fzb[:4])
    # mutants: a range left with its MK2 bytes; a word pointing into a range (a relocated literal's slot); a traced
    # halfword before range 0 turned into a bra into it - each must fail
    _l0, _h0 = _fzd[0]
    _m1 = bytearray(a_out)
    _m1[_l0 - B:_h0 - B] = fm.d[_fwz.FLAC_ZERO[0][0] - B:_fwz.FLAC_ZERO[0][1] - B]
    _m2 = bytearray(a_out)
    struct.pack_into('<I', _m2, ((L['flac_sbrk'] + 0x30) & ~3) - B, _l0 + 4)
    _m3 = bytearray(a_out)
    _tb = max(x for x in _chw if x < _l0 and _l0 - x < 0x800 and u16(a_out, x) & 0xf000 not in (0xa000, 0xb000))
    struct.pack_into('<H', _m3, _tb - B, 0xa000 | (((_l0 - _tb - 4) // 2) & 0xfff))
    _fzm = [('range not zero', _m1), ('word into a range', _m2), ('bra into a range', _m3)]
    _fzr = [(n_, bool(_fz_run(m_)[1])) for n_, m_ in _fzm]
    check('FLAC_ZERO mutants (%s) each fail' % ', '.join(n_ for n_, _ in _fzm), all(ok for _, ok in _fzr), _fzr)
    check('MK2CORE_FLAC: pool block %#x B = MP4 + grid 1 + heap %#x; init_shim sets the heap words %#x {break, end}; '
          'flac_sbrk moves the break, -1 past the end / without a block; the MK2 sbrk words (%d) -> flac_sbrk; %d private '
          'statics after ptn5; the MD5 constants kept' % (FI['block'], T.FLAC_HEAP, FI['heap_words'], len(_sb), len(_pr)),
          not _bad, _bad[:4])
check('init_shim clears the RAM block %#x..%#x but BUSY (left 0 / 1 as found), writes nothing else; a mirror_sync '
      'preempted by it (at boundaries %s of %d) still ends with BUSY 0' % (S['ram_base'], S['ram_end'], ks, nms),
      not bad, bad[:3])
# grid_conv's cache key holding an owned 700 grid (the same reply grid owned once and converted by grid_conv once - not
# seen from the 700 DB): its owned pair is kept until the cache key moves on
r = ORig()
g = r.hgrid(8, 9)
v = r.own(g)[0]
r.cpu.stubs[EDBMALLOC] = lambda c_: c_.r.__setitem__(0, 0)
vb = r.own(g)[0]                                   # no memory: grid_conv, cache key = g
r.cpu.stubs[EDBMALLOC] = r.h.malloc
r.gfa(v)
r.cpu.poke32(GH + 4, 2)
r.own(r.hgrid(2, 1))
kept_ = r.h.frees == []
r.cpu.stubs[EDBMALLOC] = lambda c_: c_.r.__setitem__(0, 0)
r.own(r.hgrid(3, 2)); r.own(r.hgrid(4, 3))         # two other grid_conv grids push g out of the two-entry cache
r.cpu.stubs[EDBMALLOC] = r.h.malloc
r.own(r.hgrid(2, 4))
check('a released owned grid whose 700 grid is grid_conv\'s cache key: kept; freed (conv + 700 grid once) after the '
      'key moved on', vb in (GB0, GB1) and kept_ and r.h.frees == [v, g] and not r.h.bad, (kept_, r.h.frees))


# the real AnaMgr code
MGR = RAMMAP(0x0b5e4a6c)
P7, P8, P9 = RAMMAP(0x0b5e4f3c), RAMMAP(0x0b5e7778), RAMMAP(0x0b5ec7f0)
AF = {k: C(v_) for k, v_ in dict(A8_copy=0x0932dc64, A8_clr=0x0932db38, A9_copy=0x0932dca4, A9_clr=0x0932dbce,
                                  A7_drain=0x0932dcf4, A7_next=0x0932d940, A7_push=0x0932d9c6,
                                  A7_retireC=0x0932d82e).items()}
RELMPL, MEMCPY_R = 0x08e02a24, 0x08e1c2a8


class ARig(ORig):
    """ORig + the AnaMgr as the MK2 init FUN_0934bf5c leaves it (ring 5, pool 8 10, pool 9 9, every entry's three
    flags -1), rel_mpl and the 700 register memcpy stubbed"""
    def __init__(self):
        ORig.__init__(self, fill=False)
        c = self.cpu
        self.relmpl = []
        c.stubs[RELMPL] = lambda c_: (self.relmpl.append((c_.r[4], c_.r[5])), c_.r.__setitem__(0, 0))
        c.stubs[MEMCPY_R] = self.memcpy_r
        for k, v_ in enumerate((5, 10, 9, 0, 0, 0, 0, P7, P8, P9)):
            c.poke32(MGR + 4 * k, v_)
        for base, n in ((P7, 5), (P8, 10), (P9, 9)):
            for i in range(n):
                e_ = base + 0x80c * i
                c.img[e_ - B:e_ + 0x80c - B] = bytes(0x80c)
                for o in (0x11c, 0x15c, 0x168):
                    c.poke32(e_ + o, 0xffffffff)

    def memcpy_r(self, c):                         # 0x08e1c2a8: r1 = dst, r2 = src, r0 = bytes
        for o in range(0, c.r[0], 4):
            c.write(c.r[1] + o, 4, c.peek32(c.r[2] + o))

    def fn(self, f, args=()):
        c = self.cpu
        c.r[15], c.sr = STACK, SR0
        return c.call(f, args, max_steps=4000000)

    def reply(self, entry, n, seed):
        """an open's reply into ring entry `entry`: flags -1 (the open), DB_anal_rx's fragment with the gridfix ->
        gc_own, plus a heap table / preview as the reply brings them (flag -2)"""
        c = self.cpu
        for o in (0x11c, 0x15c, 0x168):
            c.poke32(entry + o, 0xffffffff)
        an = entry + 0x1c
        for o, v_ in ((0x104, 0), (0x108, 0), (0x100, 0xffffffff), (0x10c, 0), (0x110, 0), (0x114, 0)):
            c.poke32(an + o, v_)
        g_ = self.hgrid(n, seed)
        msg = 0x0c800000
        c.poke32(msg + 0x78, 0x14 + 16 * n)
        c.poke32(msg + 0x7c, g_)
        c.r[15], c.sr = STACK, SR0
        c.r[1], c.r[4], c.r[6], c.r[7], c.r[13], c.r[14] = 0, 0xffffffff, 0x104, 0, an, msg
        c.call(C(FRAG[0]), (), max_steps=4000000, pr=C(FRAG[1]))
        t_, p_ = self.h.block(0x644), self.h.block(0x388)
        for o, v_ in ((0x140, 0xfffffffe), (0x144, 0x644), (0x148, t_), (0x14c, 0xfffffffe), (0x150, 0x388),
                      (0x154, p_)):
            c.poke32(an + o, v_)
        return c.peek32(an + 0x108), g_

    def open_(self, n, seed):
        e_ = self.fn(AF['A7_next'], (MGR,))
        assert e_, 'ring full'
        cv, g_ = self.reply(e_, n, seed)
        self.fn(AF['A7_push'], (MGR,))
        return e_, cv, g_

    def ms2(self, k=1):
        for _ in range(k):
            self.fn(MS)

    def slot(self, s_, bank=8):
        return (P8 if bank == 8 else P9) + 0x80c * s_

    def reg(self):
        return {self.ent(i)['conv']: self.ent(i) for i in range(GN) if self.ent(i)['state']}


# AUTO LOAD ON, 12 loads: 8 slots re-registered from each (A8_copy), the ring retiring (A7_retireC) - a grid is
# released by the real A_free3 only when no ring / slot entry holds it; conv + 700 grid then freed together, once
r = ARig()
loads = []
for k in range(12):
    if r.cpu.peek32(MGR + 0xc) >= 4:
        r.fn(AF['A7_retireC'], (MGR, 0x7fff0000 + k))
    e_, cv, g_ = r.open_(40 + k, k + 1)
    r.cpu.poke32(e_, 0x1000 + k)
    loads.append((cv, g_))
    for s_ in range(8):
        r.fn(AF['A8_copy'], (MGR, s_, e_))
    r.cpu.poke32(CTX_N + 0x440, cv)
    r.ms2(2)
convs_ = [cv for cv, g_ in loads]
g700s = [g_ for cv, g_ in loads]
ring_held = {r.cpu.peek32(P7 + 0x80c * i + 0x124) for i in range(5)}
other_fr = [p_ for p_ in r.h.frees if p_ not in convs_ and p_ not in g700s]
check('AnaMgr code, AUTO LOAD ON, 12 loads (A7_next / A8_copy x 8 / A7_retireC / A_free3 -> gfree_a): every reply owned; '
      'the 4 loads still in the ring kept, the 8 older loads\' conv + 700 grid freed once each; their 16 tables / '
      'previews freed by edbfree at once (the stock path); no bad / masked free, no A_free3 miss',
      all(cv not in (GB0, GB1) for cv in convs_) and [cv for cv in convs_ if cv in r.h.freed_ever] == convs_[:8] and
      [g_ for g_ in g700s if g_ in r.h.freed_ever] == g700s[:8] and set(convs_[8:]) <= ring_held and
      len(r.h.frees) == len(set(r.h.frees)) and len(other_fr) == 16 and not r.h.bad and not r.h.masked and
      r.hdr()['amiss'] == 0, ([hex(x_) for x_ in r.h.bad], len(other_fr), r.hdr()))
# carried pads D..H (AUTO LOAD OFF): slots 3..7 from track A, 5 more loads (the ring retires A's entry: the slot copies
# hold A's grid), then the switch to slot 4 (FUN_0934201c: A7_drain, memcpy(A7_next, A8_slot(4)), A7_push) and the
# MidManager's install: A's own conv in ctx +0x440, mirror_sync -> A's 700 grid / entry 5 / end; A never freed; the
# drained loads freed at the next reply
r = ARig()
eA, cA, gA = r.open_(64, 7)
r.cpu.poke32(eA, 0x2000)
for s_ in range(3, 8):
    r.fn(AF['A8_copy'], (MGR, s_, eA))
others = []
for k in range(5):
    if r.cpu.peek32(MGR + 0xc) >= 4:
        r.fn(AF['A7_retireC'], (MGR, 0x7ffe0000 + k))
    e_, cv, g_ = r.open_(30 + k, 20 + k)
    r.cpu.poke32(e_, 0x2100 + k)
    others.append((cv, g_))
    r.cpu.poke32(CTX_N + 0x440, cv)
    r.ms2(2)
stA = [r.ent(i)['state'] for i in range(GN) if r.ent(i)['conv'] == cA]
r.fn(AF['A7_drain'], (MGR,))
nxt = r.fn(AF['A7_next'], (MGR,))
r.cpu.img[nxt - B:nxt + 0x80c - B] = r.cpu.img[r.slot(4) - B:r.slot(4) + 0x80c - B]
r.fn(AF['A7_push'], (MGR,))
cs = r.cpu.peek32(nxt + 0x124)
for o, v_ in ((0x440, cs), (0x3e8, cs + 0x1c + 20 * 5), (0x3ec, cs + 0x1c + 20 * 64)):
    r.cpu.poke32(CTX_N + o, v_)
r.ms2(3)
o3 = [r.cpu.peek32(CTX_O + o) for o in (0x3a8, 0x35c, 0x360)]
r.open_(10, 99)
fr_ = r.h.freed_ever
check('AnaMgr code, carried pads D..H + 5 loads + the switch to slot 4: A\'s conv LIVE through the ring retire, installed '
      'by the switch, 700 ctx +0x3a8 / +0x35c / +0x360 = A\'s 700 grid / entry 5 / end, A never freed; the 5 later '
      'loads (the last one current until the install) freed at the next reply',
      stA == [LIVE] and cs == cA and o3 == [gA, gA + 0x14 + 16 * 5, gA + 0x14 + 16 * 64] and cA not in fr_ and
      gA not in fr_ and all(cv in fr_ and g_ in fr_ for cv, g_ in others) and not r.h.bad and not r.h.masked,
      (stA, [hex(x_) for x_ in o3], hex(gA), [(cv in fr_, g_ in fr_) for cv, g_ in others]))
# the switch window: A7_drain releases the current grid while ctx +0x440 (then only the deck word) still holds it
r = ARig()
e1, c1, g1 = r.open_(50, 1)
r.cpu.poke32(e1, 0x3000)
for o, v_ in ((0x440, c1), (0x3e8, c1 + 0x1c + 20 * 3), (0x3ec, c1 + 0x1c + 20 * 50)):
    r.cpu.poke32(CTX_N + o, v_)
r.ms2(2)
r.fn(AF['A7_drain'], (MGR,))
st = [r.ent(i)['state'] for i in range(GN) if r.ent(i)['conv'] == c1]
r.ms2(3)
cx, gx = r.reply(r.fn(AF['A7_next'], (MGR,)), 8, 5)      # a reply while ctx +0x440 still holds c1
kept1 = c1 not in r.h.freed_ever and g1 not in r.h.freed_ever
for o, v_ in ((0x440, cx), (0x3e8, 0), (0x3ec, 0)):
    r.cpu.poke32(CTX_N + o, v_)
r.cpu.poke32(0x0a8be650, g1)
r.ms2(2)
r.reply(r.fn(AF['A7_next'], (MGR,)), 8, 6)
kept2 = c1 not in r.h.freed_ever and g1 not in r.h.freed_ever
r.cpu.poke32(0x0a8be650, r.cpu.peek32(CTX_O + 0x3a8))
r.reply(r.fn(AF['A7_next'], (MGR,)), 8, 7)
check('AnaMgr code, the switch window: a grid A7_drain released while ctx +0x440 (then only the deck word 0x0a8be650) '
      'still holds it survives passes + replies; freed once nothing holds it', st == [RELEASED] and kept1 and kept2 and
      r.h.frees.count(c1) == 1 and r.h.frees.count(g1) == 1 and not r.h.bad, (st, kept1, kept2))
# the random soak on the AnaMgr code: loads (+ retire), AUTO LOAD, pad copies bank A / B, clears, switches, passes;
# nothing freed is still held by a pool entry (+0x124 / +0x164 / +0x170) or a reference word, no double / bad / masked
# free, never full; then every holder dropped, two passes and one reply: only that reply's blocks left
import random
rnd = random.Random(1112)
r = ARig()
viol, cur, maxreg = [], None, 0
for step in range(260):
    op = rnd.random()
    if op < 0.30:
        if r.cpu.peek32(MGR + 0xc) >= 4:
            r.fn(AF['A7_retireC'], (MGR, 0x7fff0000 + step))
        e_, cv, g_ = r.open_(rnd.choice((1, 2, 7, 40, 300)), step)
        r.cpu.poke32(e_, 0x5000 + step)
        cur = e_
        r.cpu.poke32(CTX_N + 0x440, cv)
        if rnd.random() < 0.5:
            for s_ in range(8):
                r.fn(AF['A8_copy'], (MGR, s_, e_))
    elif op < 0.45 and cur:
        r.fn(AF['A8_copy'], (MGR, rnd.randrange(9), cur))
    elif op < 0.55:
        s_ = rnd.randrange(9)
        r.fn(AF['A9_copy'], (MGR, s_, r.slot(s_)))
    elif op < 0.62:
        r.fn(AF['A8_clr'] if rnd.random() < 0.7 else AF['A9_clr'], (MGR, rnd.randrange(9)))
    elif op < 0.72:
        src_ = r.slot(rnd.randrange(9))
        if r.cpu.peek32(src_ + 0x124):
            r.fn(AF['A7_drain'], (MGR,))
            nxt = r.fn(AF['A7_next'], (MGR,))
            r.cpu.img[nxt - B:nxt + 0x80c - B] = r.cpu.img[src_ - B:src_ + 0x80c - B]
            r.fn(AF['A7_push'], (MGR,))
            cur = nxt
            if rnd.random() < 0.7:
                r.cpu.poke32(CTX_N + 0x440, r.cpu.peek32(nxt + 0x124))
    else:
        r.ms2(rnd.choice((1, 1, 2, 3)))
    held = {r.cpu.peek32(a_) for a_ in G['refs']}
    for base, n in ((P7, 5), (P8, 10), (P9, 9)):
        for i in range(n):
            held |= {r.cpu.peek32(base + 0x80c * i + o) for o in (0x124, 0x164, 0x170)}
    stale = [hex(p_) for p_ in held if p_ in r.h.freed_ever and p_ not in r.h.live]
    maxreg = max(maxreg, len(r.reg()))
    if stale or r.h.bad or r.h.masked:
        viol.append((step, stale[:3], [hex(x_) for x_ in r.h.bad[:3]], r.h.masked[:2]))
        break
soak_ok = not viol and r.hdr()['full'] == 0 and r.hdr()['fb'] == 0 and r.hdr()['amiss'] == 0
for s_ in range(10):
    r.fn(AF['A8_clr'], (MGR, s_))
for s_ in range(9):
    r.fn(AF['A9_clr'], (MGR, s_))
r.fn(AF['A7_drain'], (MGR,))
for o in (0x440, 0x3e8, 0x3ec):
    r.cpu.poke32(CTX_N + o, 0)
r.ms2(2)
r.cpu.poke32(0x0a8be650, 0)
r.ms2(1)
e_, cl, gl = r.open_(4, 4242)
left = [hex(a_) for a_ in r.h.live if a_ not in {cl, gl, r.cpu.peek32(e_ + 0x164), r.cpu.peek32(e_ + 0x170)}]
check('AnaMgr code, 260-step random soak (loads, AUTO LOAD, pad copies A / B, clears, switches, passes): nothing freed '
      'is held by a pool entry or a reference word, no double / bad / masked free, no fallback, no A_free3 miss, at most '
      '%d registry entries; every holder dropped + 2 passes + one reply -> only that reply\'s blocks left (registry 1)'
      % maxreg, soak_ok and left == [] and list(r.reg()) == [cl] and len(r.h.frees) == len(set(r.h.frees)) and
      not r.h.bad, (viol[:2], left[:6], r.hdr()))

# dsp_up: the DSP-word clear is route B's (routeb.py fills L_dzn / L_dza); here it writes nothing to the host port
cpu = CPU(bytearray(a_out))
cpu.r[15] = STACK
cpu.stubs[T.UPLOADER] = lambda c: c.r.__setitem__(0, 0)
v = cpu.call(L['dsp_up'], (), max_steps=3000000)
hpi = [(a, x) for a, n_, x in cpu.writes if a in (0x18040000, 0x180c0000, 0x18080000)]
dz = (u32(a_out, L['L_dzn']), u32(a_out, L['L_dza'])) if 'L_dzn' in L and 'L_dza' in L else None
check('dsp_up (no route B): a good upload, no host-port write (L_dzn / L_dza %s), result 0 kept' % (dz,),
      v == 0 and not hpi and dz == (0, 0))

# IRQ0 = the DSP's HINT: the stock thunk's pool word -> hint_ack (the 700 DspIsr 0x08c1f528 is in
# the zeroed core; the player's fatal exception at the first loop wrap, EXPEVT 0x180 at SPC 0x08c1f528, r2 = 0x08c1f528)
HN = S.get('hint') or {}
HA = L.get('hint_ack')
H16 = lambda d, a, n: list(struct.unpack_from('<%dH' % n, d, a - B))
# MK2CORE_HINTISR: 'ack' (default; a symbol file without 'mode' means 'ack') = the checks below;
# 'mk2' = the pool word on the copied MK2 DspIsr (its own checks after them).  The symbol file's mode = this run's.
HMODE = HN.get('mode', 'ack')
check('TR-25: the symbol file\'s IRQ0 routine mode %s = this run\'s MK2CORE_HINTISR %s' % (HMODE, T.HINTISR_ENV),
      HMODE == T.HINTISR_ENV and HMODE in ('ack', 'mk2'))
def irq0_run(img, hpic):
    """the kernel's IRQ0 stub calls the routine of descriptor 0x080b74dc: jsr @r2 = the thunk, r4 = exinf 0, interrupt
    context (r0..r7 the stub's own).  -> (outcome, HPIC writes, r0)"""
    c_ = CPU(bytearray(img))
    c_.r[15] = STACK
    for k in range(8, 15):
        c_.r[k] = 0x5a5a0000 + k
    c_.poke32(T.HPIC, hpic)
    try:
        r0_ = c_.call(T.HINT_THUNK, (0,), max_steps=40)
    except EmuError as e_:
        return 'EXC %s' % e_, c_.writes, None
    kept = all(c_.r[k] == 0x5a5a0000 + k for k in range(8, 15))
    return ('ret' if kept else 'ret, r8..r14 changed'), c_.writes, r0_


def irq0_ok(img):
    out = []
    for hp in (0x00000005, 0x00000001, 0x00000007):          # HINT set (as raised) / read 0 / with DSPINT
        o_, w_, r0_ = irq0_run(img, hp)
        out.append((hp, o_, w_, r0_))
    good = all(o_ == 'ret' and len(w_) == 1 and w_[0][0] == T.HPIC & 0x1fffffff and w_[0][1] == 4 and
               w_[0][2] == hp | 4 and r0_ == hp | 4 for hp, o_, w_, r0_ in out)
    return good, out


if HMODE != 'mk2':
    check('T4-0 static: IRQ0 descriptor %#x = {.., 0x30, thunk %#x}, the thunk = the input\'s (mov.l @(%#x),r2 ; jmp @r2 ; nop), '
          'its pool word %#x = hint_ack %#x (input: the 700 DspIsr %#x, zeroed here); hint_ack = mov.l L,r1 ; mov.l @r1,r0 ; '
          'or #4,r0 ; mov.l r0,@r1 ; rts ; mov.l @r1,r0 with L = HPIC 0xb8000000; no word of the app holds %#x'
          % (T.HINT_DESC, T.HINT_THUNK, T.HINT_LIT, T.HINT_LIT, HA or 0, T.HINT_ISR_700, T.HINT_ISR_700),
          HA is not None and HN.get('ack') == HA and HN.get('lit') == T.HINT_LIT and
          HN.get('target', HA) == HA and HN.get('unreferenced', []) == [] and
          list(struct.unpack_from('<4I', a_out, T.HINT_DESC - B))[2:] == [0x30, T.HINT_THUNK] and
          H16(a_out, T.HINT_THUNK, 3) == H16(a_in, T.HINT_THUNK, 3) == list(T.HINT_THUNK_OPS) and
          u32(a_in, T.HINT_LIT) == T.HINT_ISR_700 and u32(a_out, T.HINT_LIT) == HA and HA % 4 == 0 and
          H16(a_out, HA, 6) == [0xd100 | ((((HA & ~3) + 0xc) - ((HA & ~3) + 4)) // 4), 0x6012, 0xcb04, 0x2102, 0x000b, 0x6012] and
          u32(a_out, HA + 0xc) == T.HPIC and not any(a_out[T.HINT_ISR_700 - B:T.HINT_ISR_700 - B + 0x18]) and
          not [i for i, (w_,) in enumerate(struct.iter_unpack('<I', a_out[:len(a_out) & ~3]))
               if w_ < 0xc0000000 and phys(w_) == T.HINT_ISR_700], (HN, HA))
    g_, det = irq0_ok(a_out)
    check('T4-0 on the interpreter: the IRQ0 routine (thunk %#x -> hint_ack) returns after exactly one 32-bit write to HPIC '
          '(= the value read | 4: HINT write-1-to-clear, as both stock DspIsrs) for HPIC 5 / 1 / 7, reads it back, touches no '
          'HPIA / HPID / RAM, keeps r8..r14' % T.HINT_THUNK, g_, det)
    # the faulty path, reproduced: the input's pool word -> the zeroed DspIsr
    m_ = bytearray(a_out)
    struct.pack_into('<I', m_, T.HINT_LIT - B, T.HINT_ISR_700)
    o_, w_, r0_ = irq0_run(m_, 5)
    check('T4-0 mutant (the old pool word %#x = %#x): the interpreter stops on opcode 0000 at %#x = the player\'s screen '
          '(EXPEVT 0x180 illegal instruction, SPC 0x08C1F528), and the check above fails on it' % (
              T.HINT_LIT, T.HINT_ISR_700, T.HINT_ISR_700),
          o_.startswith('EXC') and 'opcode 0000' in o_ and ('%#x' % T.HINT_ISR_700) in o_ and not irq0_ok(m_)[0], o_)
    # hint_ack mutants: `or #0` (HINT not acked when it reads 0) and the HPIA address 0xb8000004 instead of HPIC
    m2 = bytearray(a_out)
    struct.pack_into('<H', m2, HA + 4 - B, 0xcb00)
    m3 = bytearray(a_out)
    struct.pack_into('<I', m3, HA + 0xc - B, T.HPIC + 4)
    check('T4-0 mutants of hint_ack: `or #0,r0` and the HPIA address (0xb8000004) both fail the interpreter check',
          not irq0_ok(m2)[0] and not irq0_ok(m3)[0])
else:
    # MK2CORE_HINTISR=mk2: the pool word = the copied MK2 DspIsr (literal values on
    # purpose): its 10 halfwords = MK2 0x0934b5ec's, pool +0x20 = the copied task-id word (= the copied init's r14 literal
    # for its `mov.l r0,@r14`), +0x24 = the stock 700 DspIsr's iwup_tsk 0x08dffecc; exactly one referrer (the IRQ0 pool
    # word); hint_ack still assembled, listed unreferenced, nothing points at it
    _HI = C(0x0934b5ec)
    _TID = u32(a_out, C(0x0934c310))
    _refs = lambda d, t: [B + 4 * i for i, (w_,) in enumerate(struct.iter_unpack('<I', d[:len(d) & ~3]))
                          if w_ < 0xc0000000 and phys(w_) == t]
    check('TR-25 static (mk2): IRQ0 descriptor %#x = {.., 0x30, thunk %#x}, the thunk = the input\'s, its pool word %#x = the '
          'copied MK2 DspIsr %#x (= MK2 0x0934b5ec: e1b8 d507 4118 d207 4128 6012 cb04 2102 422b 6452), pool +0x20 = the '
          'task-id word %#x (the copied init\'s r14 literal, MK2 0x0b5e4a94), +0x24 = 0x08dffecc (the stock 700 DspIsr\'s '
          'iwup_tsk); the only referrer of either the ISR or hint_ack %#x is that pool word / none' % (
              T.HINT_DESC, T.HINT_THUNK, T.HINT_LIT, _HI or 0, _TID, HA or 0),
          _HI is not None and HN.get('isr') == _HI == HN.get('target') and HN.get('lit') == T.HINT_LIT and
          HN.get('unreferenced') == [HA] and HA is not None and
          list(struct.unpack_from('<4I', a_out, T.HINT_DESC - B))[2:] == [0x30, T.HINT_THUNK] and
          H16(a_out, T.HINT_THUNK, 3) == H16(a_in, T.HINT_THUNK, 3) == list(T.HINT_THUNK_OPS) and
          u32(a_in, T.HINT_LIT) == T.HINT_ISR_700 and u32(a_out, T.HINT_LIT) == _HI and
          H16(a_out, _HI, 10) == [fm.u16(0x0934b5ec + 2 * i) for i in range(10)] ==
          [0xe1b8, 0xd507, 0x4118, 0xd207, 0x4128, 0x6012, 0xcb04, 0x2102, 0x422b, 0x6452] and
          fm.u32(0x0934b60c) == fm.u32(0x0934c310) == 0x0b5e4a94 and fm.u16(0x0934c362) == 0x2e02 and
          u32(a_out, _HI + 0x20) == _TID and 0x08be8d6c <= _TID < 0x08c2125c and
          u32(a_out, _HI + 0x24) == 0x08dffecc == f7.u32(0x08c1f554) and
          H16(a_out, C(0x0934c362), 1) == [0x2e02] and
          _refs(a_out, _HI) == [T.HINT_LIT] and _refs(a_out, HA) == [] and _refs(a_out, T.HINT_ISR_700) == [] and
          not any(a_out[T.HINT_ISR_700 - B:T.HINT_ISR_700 - B + 0x18]), (HN, HA, _HI and hex(_HI), hex(_TID)))

    def irq0_mk2(img, hpic, tid_val=0x00000017):
        """the IRQ0 routine on the interpreter up to the iwup_tsk tail-jump (stubbed) -> (outcome, HPIC-area writes, r4)"""
        c_ = CPU(bytearray(img))
        c_.r[15] = STACK
        for k in range(8, 15):
            c_.r[k] = 0x5a5a0000 + k
        c_.poke32(T.HPIC, hpic)
        c_.poke32(_TID, tid_val)
        got = []
        c_.stubs[0x08dffecc] = lambda cc: got.append(cc.r[4])
        try:
            c_.call(T.HINT_THUNK, (0,), max_steps=40)
        except EmuError as e_:
            return 'EXC %s' % e_, c_.writes, None
        kept = all(c_.r[k] == 0x5a5a0000 + k for k in range(8, 15))
        return ('ret' if kept and len(got) == 1 else 'ret, r8..r14 changed or iwup %s' % got), c_.writes, got and got[0]

    def irq0_mk2_ok(img):
        out = []
        for hp in (0x00000005, 0x00000001, 0x00000007):
            o_, w_, r4_ = irq0_mk2(img, hp)
            out.append((hp, o_, w_, r4_))
        good = all(o_ == 'ret' and len(w_) == 1 and w_[0][0] == T.HPIC & 0x1fffffff and w_[0][1] == 4 and
                   w_[0][2] == hp | 4 and r4_ == 0x17 for hp, o_, w_, r4_ in out)
        return good, out

    g_, det = irq0_mk2_ok(a_out)
    check('TR-25 on the interpreter (mk2): the IRQ0 routine (thunk %#x -> the copied DspIsr) does exactly one 32-bit write to '
          'HPIC (= the value read | 4) for HPIC 5 / 1 / 7, no HPIA / HPID / RAM write, then iwup_tsk (0x08dffecc, stubbed) with '
          'r4 = the task id read from %#x, r8..r14 kept' % (T.HINT_THUNK, _TID), g_, det)
    # mutants: the pool word left at hint_ack; the ISR's task-id literal = the old 700 word 0x09d28cb0; `or #0`; HPIC
    # address 0xb8000004 (the ISR builds it with mov #-72 / shll8 / shll16: + `add #4` in place of the first shll16 -> a
    # different word); the old zeroed 0x08c1f528
    mm = []
    m_ = bytearray(a_out); struct.pack_into('<I', m_, T.HINT_LIT - B, HA); mm.append(('pool word = hint_ack', m_))
    m_ = bytearray(a_out); struct.pack_into('<I', m_, _HI + 0x20 - B, 0x09d28cb0); mm.append(('task id word 0x09d28cb0', m_))
    m_ = bytearray(a_out); struct.pack_into('<H', m_, _HI + 0xc - B, 0xcb00); mm.append(('or #0', m_))
    m_ = bytearray(a_out); struct.pack_into('<H', m_, _HI + 0x8 - B, 0x7104); mm.append(('HPIC address -> 0xb8000004 + ..', m_))
    m_ = bytearray(a_out); struct.pack_into('<I', m_, T.HINT_LIT - B, T.HINT_ISR_700); mm.append(('old zeroed 0x08c1f528', m_))
    _mres = [(nm_, irq0_mk2_ok(bytes(d_))[0], u32(d_, T.HINT_LIT) == _HI and H16(d_, _HI, 10) == H16(a_out, _HI, 10) and
              u32(d_, _HI + 0x20) == _TID) for nm_, d_ in mm]
    check('TR-25 mutants (mk2): %s - each fails the interpreter check or the static pins' % ', '.join(n_ for n_, *x in _mres),
          all(not g2 or not st2 for n_, g2, st2 in _mres) and not any(g2 for n_, g2, st2 in _mres[:1] + _mres[1:4]),
          _mres)
    m_ = mm[-1][1]
# the class guard (reloc_scan.dead_core, also run on the FINAL app by make.sh): passes here, fails the old pool word
import reloc_scan
dl, dn = reloc_scan.dead_core(a_out, S)
ml, mn = reloc_scan.dead_core(bytes(m_), S)
check('T4-0 guard: no word of the app points at a routine of the zeroed 700 core (reloc_scan.dead_core: %d lines) and it '
      'FAILS the old IRQ0 pool word' % len(dl), dn == 0 and mn > 0 and any('0x8d2e164' in x for x in ml if 'FAIL' in x),
      ([x for x in dl if 'FAIL' in x][:2], [x for x in ml if 'FAIL' in x][:2]))
# ------------------------------------------------------------------ holdsync
# The copied MidManager FUN_09332b70 (MK2; copy C(0x09332b70)) asks the deck's play-status getter 0x08d4d760 (MK2 twin
# 0x094997c4, pool word MK2 0x09332e28) right after the engine started the copy; == 2 -> the deck's sync callback
# 0x08d42af4 (MK2 0x09490764: 'wait' -> follow state 5, the stock MK2's hold).  The getter reads the descriptor through
# the 700 ctx + 0x20 = mirror_sync's shadow, so route B calls it through sync_08d4d760 (mirror_sync first), as the MK2's
# twin reads its live descriptor.  Literal values on purpose (not taken from transplant.py).
_HG, _HW, _HM, _HCB, _HE2C = 0x08d4d760, 0x09332e28, 0x094997c4, 0x08d42af4, 0x08d4d978
_hsy = S.get('holdsync') or {}
_hon = T.HOLDSYNC_ON
_hw = C(_HW)
_hsh = L.get('sync_%08x' % _HG)
check('holdsync: the symbol file\'s knob = this run\'s (MK2CORE_HOLDSYNC %s), its word / value = the image\'s; the MK2 word '
      '%#x = the getter\'s twin %#x' % ('on' if _hon else 'off', _HW, _HM),
      _hsy.get('on') == _hon and _hsy.get('word') == _hw and _hsy.get('value') == u32(a_out, _hw) and
      fm.u32(_HW) == _HM and T.HOLDSYNC_FN == _HG, _hsy)
_HSHIM = (0x4f22, 0xd003, 0x400b, 0x0009, 0x4f26, 0xd002, 0x402b, 0x0009)
_hshok = _hsh is not None and _hsh % 4 == 0 and \
    tuple(struct.unpack_from('<8H', a_out, _hsh - B)) == _HSHIM and \
    struct.unpack_from('<II', a_out, _hsh + 0x10 - B) == (L['mirror_sync'], _HG)
_hdirect = [hex(a) for a in range(S['code_base'], S['code_end'], 4) if u32(a_out, a) == _HG and
            not (_hsh is not None and a == _hsh + 0x14)]
check('holdsync: the copied word %#x -> %s; %s' % (
          _hw, 'sync_08d4d760 (sts.l pr / jsr mirror_sync / lds.l pr / jmp 0x08d4d760, literals mirror_sync + the getter)'
          if _hon else 'the getter itself (MK2CORE_HOLDSYNC=0)',
          'no other word of the copied code / shims / rodata holds the getter' if _hon else 'no sync_08d4d760 shim'),
      (u32(a_out, _hw) == _hsh and _hshok and not _hdirect) if _hon else
      (u32(a_out, _hw) == _HG and _hsh is None and _hdirect == [hex(_hw)]),
      (hex(u32(a_out, _hw)), _hsh and hex(_hsh), _hdirect[:4]))


def hold_run(img, shadow_fresh_by_sync):
    """the copied FUN_09332b70 on the interpreter as the LINK start calls it (r4 = the MK2 ctx, r5 = 1 = the callback's
    argument, as traced on the stock MK2; r6 = 0: the e18 / e20 flag block skipped, the flag stays 0 there), e0c = 1,
    follow state 4: the getter
    stubbed as the shadow model (2 = playing once mirror_sync ran in this call, 1 before), mirror_sync / e2c / the
    callback stubbed -> (event order with the callback's r4, e0c after, r0)"""
    c = _GCPU(bytearray(img))
    c.r[15] = 0x0c001000
    ev = []
    st = {'fresh': False}
    def ms(cc):
        ev.append('mirror_sync'); st['fresh'] = True
    def gt(cc):
        ev.append('getter'); cc.r[0] = 2 if (st['fresh'] or not shadow_fresh_by_sync) else 1
    def cb(cc):
        ev.append('callback r4=%#x' % cc.r[4]); cc.r[0] = 2
    c.stubs[phys(L['mirror_sync'])] = ms
    c.stubs[_HG] = gt
    c.stubs[_HE2C] = lambda cc: ev.append('e2c')
    c.stubs[_HCB] = cb
    c.stubs[0x08d4d714] = lambda cc: (ev.append('e18'), cc.r.__setitem__(0, 0))
    c.poke32(0x0b6c3ed4, 1)          # e0c (MK2 0x0d5ae934): the request
    c.poke32(0x0b6c3eb8, 4)          # follow state (MK2 0x0d5ae918)
    c.poke32(0x0b6c3eb4, 1)
    r0 = c.call(C(0x09332b70), (S['new_ctx'], 1, 0))
    return ev, c.peek32(0x0b6c3ed4), r0


_hev = hold_run(a_out, True)
_hexp = (['mirror_sync', 'getter', 'e2c', 'callback r4=0x1'], 0, 2) if _hon else (['getter'], 0, 0)
check('holdsync on the interpreter: the copied FUN_09332b70 (%#x) after the engine started the copy, the shadow stale '
      'until a mirror_sync: %s' % (C(0x09332b70), 'mirror_sync, the getter (2 = playing), e2c, the sync callback with the '
      'request argument 1 (the MK2\'s path to follow state 5: 0x08d42af4(1) -> API 0x093185b6), e0c cleared' if _hon else 'the getter answers 1, no callback (the '
      'deck\'s state-4 branch then sets state 6: MK2CORE_HOLDSYNC=0)'), (_hev[0], _hev[1], _hev[2]) == _hexp, _hev)
# the stock MK2 on its own: the twin reads the live descriptor, so its getter (stubbed: 2) leads to the callback
_mev = []
_mc = _GCPU(bytearray(fm.d))
_mc.r[15] = 0x0c001000
_mc.stubs[_HM] = lambda cc: (_mev.append('getter'), cc.r.__setitem__(0, 2))
_mc.stubs[0x094999cc] = lambda cc: _mev.append('e2c')
_mc.stubs[0x0949972c] = lambda cc: (_mev.append('e18'), cc.r.__setitem__(0, 0))
_mc.stubs[0x09490764] = lambda cc: (_mev.append('callback r4=%#x' % cc.r[4]), cc.r.__setitem__(0, 2))
_mc.poke32(0x0d5ae934, 1)
_mc.poke32(0x0d5ae918, 4)
_mc.poke32(0x0d5ae914, 1)
_mr0 = _mc.call(0x09332b70, (0x0b5df450, 1, 0))
check('holdsync: the stock MK2 FUN_09332b70 on the same planted state: the getter, e2c, the sync callback (1), '
      'e0c cleared, r0 2 - the route B copy above does the same',
      _mev == ['getter', 'e2c', 'callback r4=0x1'] and _mc.peek32(0x0d5ae934) == 0 and _mr0 == 2, (_mev, _mr0))
if _hon:
    # the defect, reproduced: the word back on the getter itself -> the stale shadow answers 1, no callback
    _hm = bytearray(a_out)
    struct.pack_into('<I', _hm, _hw - B, _HG)
    _hmev = hold_run(bytes(_hm), True)
    check('holdsync mutant (the copied word back on 0x08d4d760, e3e50775 and before): the getter answers 1 from the stale '
          'shadow, no callback - the check above fails on it', _hmev[0] == ['getter'] and _hmev[2] == 0, _hmev)
# ------------------------------------------------------------------ shadowfix (F1 / F3 / F4) and
# syncguard (mirror_sync v3); slot9 has its own verifier (verify_slot9.py)
import ctxmap as _cm
from sh4emu import CPU as _SCPU
_SF = S.get('shadowfix') or {}
_SG = S.get('syncguard') or {}
_SFON, _SGON = bool(_SF.get('on')), bool(_SG.get('on'))
_tab, _a = [], L['ms_tdeck']
while u16(a_out, _a) != 0xffff and len(_tab) < 2000:
    _tab.append((u16(a_out, _a), u16(a_out, _a + 2))); _a += 4
_want = _cm.pairs(old4=False, shadowfix=_SFON)[0]
_added = sorted((m, o) for o, m in list(_cm.SETB.items()) + list(_cm.CTX430.items()))
check('shadowfix: the knob (%s) = the image: ms_tdeck = ctxmap.pairs(shadowfix) (%d words; + set B 12 + CTX430 1 = %s); '
      'sync_08d3a0ec %s; the symbols\' pairs / grid / gref lists' % (_SFON, len(_tab), sorted(_added) if _SFON else '-',
                                                                     'present' if _SFON else 'absent'),
      _tab == _want and ('sync_08d3a0ec' in L) == _SFON and
      (not _SFON or (sorted(map(tuple, _SF['pairs_added'])) == _added and set(_added) <= set(_tab) and
                     _SF['grid'] == [list(x) for x in _cm.SETB_GRID] and _SF['mirror_words'] == len(_tab))) and
      (_SFON or len(_tab) == 131), (len(_tab), len(_want)))
_LDF, _LDP = T.LDSYNC_FN, T.LDSYNC_POOL
_ldl = S9_loaders = None
def _loaders(img_, pool):
    out = {}
    for pc in range(max(B, (pool - 4 - 255 * 4) & ~1), pool, 2):
        op = u16(img_, pc)
        if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 == pool:
            out[pc] = (op >> 8) & 15
    return out
def _tpl(t):
    a = L['sync_%08x' % t]
    h = struct.unpack_from('<8H', a_out, a - B)
    lit = lambda i: ((a + 2 * i) & ~3) + 4 + (h[i] & 0xff) * 4
    return (h[0], h[1] & 0xff00, h[2], h[3], h[4], h[5] & 0xff00, h[6], h[7]) == \
        (0x4f22, 0xd000, 0x400b, 0x0009, 0x4f26, 0xd000, 0x402b, 0x0009) and lit(1) == L['L_sb1_%08x' % t] and \
        lit(5) == L['L_sb2_%08x' % t] and u32(a_out, lit(1)) == L['mirror_sync'] and u32(a_out, lit(5)) == t
if _SFON:
    _refs = [B + 4 * i for i, v in enumerate(_wo) if v == _LDF]
    _shim_refs = [B + 4 * i for i, v in enumerate(_wo) if v == L['sync_%08x' % _LDF]]
    check('F1: sync_08d3a0ec has the SYNC_BEFORE template (mirror_sync, then 0x08d3a0ec); 0x08d3a0ec is referenced only by '
          'its literal; the shim only by co_ldhook\'s L_lhfn (carry) / the pool word %#x (no co_ldhook); the pool\'s only '
          'loader is 0x08d31dc6 (the 0x40f handler)' % _LDP,
          _tpl(_LDF) and _refs == [L['L_sb2_%08x' % _LDF]] and
          _shim_refs == ([L['L_lhfn']] if 'co_ldhook' in L else [_LDP]) and
          set(_loaders(a_out, _LDP)) == {0x08d31dc6} and
          (u32(a_out, _LDP) == (L['co_ldhook'] if 'co_ldhook' in L else L['sync_%08x' % _LDF])),
          ([hex(x) for x in _refs], [hex(x) for x in _shim_refs]))
else:
    check('F1 off: L_lhfn / the pool word = FUN_08d3a0ec itself, no sync shim for it',
          'sync_08d3a0ec' not in L and (u32(a_out, L['L_lhfn']) == _LDF if 'co_ldhook' in L else u32(a_out, _LDP) == _LDF))
# the writers that settle the pairing (stock 700 FUN_08be9054 / MK2 FUN_0930fe08), the twin readers, CTX430's writers
f7_ = FW('700')
check('F3 / F4 evidence (the pairing): stock 0x08beae9a mov #4 / shll8 / add #0xf0 (+0x3f0), 16-byte entry copies (add #16 '
      'at 0x08beaeda / 0x08beaf06) against MK2 0x093121a8 mov #5 / shll8 / add #0xa4 (+0x4a4), 20-byte copies (add #20 at '
      '0x093121ee / 0x0931222a); CTX430: stock 0x08bea366 +0x430 = +0x394 against MK2 0x09311182 +0x4ec = +0x428',
      (f7_.u16(0x08beae9a), f7_.u16(0x08beae9e), f7_.u16(0x08beaea0), f7_.u16(0x08beaeda), f7_.u16(0x08beaf06)) ==
      (0xe104, 0x4118, 0x71f0, 0x7110, 0x7210) and
      (fm.u16(0x093121a8), fm.u16(0x093121ac), fm.u16(0x093121b2), fm.u16(0x093121ee), fm.u16(0x0931222a)) ==
      (0xe105, 0x4118, 0x71a4, 0x7114, 0x7214) and
      [f7_.u16(0x08bea366 + 2 * i) for i in range(4)] == [0xe004, 0x4018, 0x7030, 0x0c16] and
      [fm.u16(0x09311182 + 2 * i) for i in range(4)] == [0xe005, 0x4018, 0x70ec, 0x0cb6])
if _SFON:
    _ms2 = [L.get('L_x4ac'), L.get('L_x3f8'), L.get('L_x4b0'), L.get('L_x3fc')]
    check('F3: mirror_sync\'s set B entry pointers go through grid_back (L_x4ac / L_x3f8 / L_x4b0 / L_x3fc = 0x4ac / 0x3f8 / '
          '0x4b0 / 0x3fc, each used by a mov.w r0 load in mirror_sync)',
          None not in _ms2 and [u16(a_out, a) for a in _ms2] == [0x4ac, 0x3f8, 0x4b0, 0x3fc] and
          all(any(u16(a_out, pc) >> 12 == 0x9 and pc + 4 + 2 * (u16(a_out, pc) & 0xff) == a
                  for pc in range(L['mirror_sync'], L['md_cp'], 2)) for a in _ms2))


def _ms_cpu():
    c = _SCPU(bytearray(a_out))
    c.sr = 0x40000000
    c.r[15] = 0x0c7e0000
    return c
# F3 / F4 on the interpreter: mirror_sync copies set B and +0x430 (the entry pointers through a registered owned grid)
_CONV, _G700, _M = 0x0d100000, 0x0d200000, 40
def _setb_run(null=False):
    c = _ms_cpu()
    ge = G['ent']
    for k, v in enumerate((_CONV, 0x1c + 20 * _M, _G700, _G700 + 0x14, _M, 0x14 + 16 * _M + 16, 2, 0)):
        c.poke32(ge + 4 * k, v)
    vals = {}
    if null:
        vals = {0x4a4: 0xffffffff, 0x4a8: 0xffffffff, 0x4ac: 0, 0x4b0: 0}
    else:
        vals = {0x4a4: 7, 0x4a8: 6, 0x4ac: _CONV + 0x1c + 20 * 7, 0x4b0: _CONV + 0x1c + 20 * 6, 0x4dc: 0x1234, 0x4e0: 1,
                0x4ec: 37}
        for i in range(5):
            vals[0x4b4 + 4 * i] = 0x70000000 + i
            vals[0x4c8 + 4 * i] = 0x60000000 + i
    for o, v in vals.items():
        c.poke32(CTX_N + o, v)
    c.call(L['mirror_sync'], max_steps=200000)
    return [c.peek32(CTX_O + o) for o in range(0x3f0, 0x428, 4)] + [c.peek32(CTX_O + 0x430)]
if _SFON:
    _got = _setb_run()
    _exp = [7, 6, _G700 + 0x14 + 16 * 7, _G700 + 0x14 + 16 * 6] + [0x70000000 + i for i in range(4)] + \
           [0x60000000 + i for i in range(4)] + [0x1234, 1] + [_got[14], 37]
    _gn = _setb_run(null=True)
    check('F3 / F4 on the interpreter: mirror_sync with an owned grid registered: 700 +0x3f0..+0x424 = 7, 6, the 700 grid\'s '
          'entries 7 / 6 (grid_back), the two 4-word entry copies (the MK2\'s 5th, microsecond word not copied), 0x1234, 1; '
          '+0x430 = MK2 +0x4ec (37); the null branch (-1, -1, 0, 0) -> -1, -1, 0, 0',
          _got[:14] == _exp[:14] and _got[14] == 37 and _gn[:4] == [0xffffffff, 0xffffffff, 0, 0],
          ([hex(x) for x in _got], [hex(x) for x in _gn[:4]]))
    # F1 on the interpreter: co_ldhook (carry) -> sync_08d3a0ec -> the stub: the 700 ctx is the MK2's at the load start
    c = _ms_cpu()
    seen = []
    c.stubs[_LDF] = lambda cc: seen.append((cc.pr, tuple(cc.r[4:8]), [cc.peek32(CTX_O + o) for o in (0x394, 0x3cc, 0x340, 0x390)], cc.sr))
    for o, v in ((0x394, 0xa1), (0x3cc, 0), (0x340, 0), (0x390, 0xa2)):
        c.poke32(CTX_O + o, v)
    for o, v in ((0x428, 0xb1), (0x474, 1), (0x3c0, 3), (0x424, 0xb2)):
        c.poke32(CTX_N + o, v)
    c.sr = 0x40000000
    tgt = u32(a_out, _LDP)
    c.call(tgt, (0x4444, 0x5555, 0x6666, 0x7777), max_steps=200000, pr=0x0ffffff0)
    check('F1 on the interpreter: the 0x40f handler\'s call (pool %#x -> %s) reaches FUN_08d3a0ec with the 700 ctx = the MK2\'s '
          '(+0x394 / +0x3cc / +0x340 / +0x390 = 0xb1 / 1 / 3 / 0xb2, planted stale 0xa1 / 0 / 0 / 0xa2), pr and r4..r7 the '
          'caller\'s, SR back' % (_LDP, 'co_ldhook' if 'co_ldhook' in L else 'sync_08d3a0ec'),
          len(seen) == 1 and seen[0][0] == 0x0ffffff0 and seen[0][1] == (0x4444, 0x5555, 0x6666, 0x7777) and
          seen[0][2] == [0xb1, 1, 3, 0xb2] and seen[0][3] == 0x40000000, seen)
    # GREF: a RELEASED conv held only by MK2 +0x4ac survives the sweep; cleared, it is freed once
    def _gref_run(held):
        c = _ms_cpu()
        ge = G['ent']
        for k, v in enumerate((_CONV, 0x1c + 20 * _M, _G700, _G700 + 0x14, _M, 0x14 + 16 * _M + 16, 3, 0)):
            c.poke32(ge + 4 * k, v)
        c.poke32(GH + 4, 5)                               # PASS 5, stamp 0: >= 2 passes since the release
        if held:
            c.poke32(CTX_N + 0x4ac, _CONV + 0x1c + 20 * 3)
        freed = []
        c.stubs[T.EDBFREE_700] = lambda cc: freed.append(cc.r[4])
        c.call(L['go_sweep'], max_steps=200000)
        return c.peek32(ge + 24), freed
    _h, _f = _gref_run(True), _gref_run(False)
    check('F3 GREF: a RELEASED converted grid whose only reference is MK2 ctx +0x4ac is not freed by the sweep; without it '
          'the sweep frees it (conv and its 700 grid) once', _h == (3, []) and _f[0] == 0 and _f[1] == [_CONV, _G700],
          (_h, _f))

# ------------------------------------------------------------------ syncguard
_MS0, _MD = L['mirror_sync'], L['md_cp']
_msops = [(pc, u16(a_out, pc)) for pc in range(_MS0, _MD, 2)]
# (literal pools inside mirror_sync: the .word constants come after md_cp, so [mirror_sync, md_cp) is code; o8_mirror's
# bra over its own literal is skipped by the pool test)
_pool = set()
for pc, op in _msops:
    if op >> 12 in (0x9, 0xd):
        t = (pc + 4 + 2 * (op & 0xff)) if op >> 12 == 0x9 else ((pc & ~3) + 4 + 4 * (op & 0xff))
        _pool |= {t, t + 2} if op >> 12 == 0xd else {t}
_code = [(pc, op) for pc, op in _msops if pc not in _pool]
_stc7 = [pc for pc, op in _code if op == 0x0702]
_ldc = [(pc, op) for pc, op in _code if (op & 0xf0ff) == 0x400e]
_w7 = [pc for pc, op in _code if (op >> 8) & 15 == 7 and op >> 12 in (0x5, 0x6, 0x7, 0x9, 0xd, 0xe) and op != 0x67f6]
if _SGON:
    _tl = (L['mt_l'], L['ms_d1'])
    _sec2 = sorted(_stc7)[1] if len(_stc7) == 3 else None
    _next_ldc = min([pc for pc, op in _ldc if _sec2 and pc > _sec2 and op == 0x470e] or [0])
    check('syncguard static: mirror_sync v3 has exactly 3 masked sections, each `stc sr,r7` followed by mov r7,r0 / or '
          '#240,r0 / ldc r0,sr; every other ldc to sr restores r7; nothing in mirror_sync writes r7 but the stc\'s and the '
          'epilogue pop; the tail merge (mt_l..) lies entirely in section 2; pr, r1..r8, MACL, MACH pushed and popped; '
          'the budget mov #3 (3 passes)',
          len(_stc7) == 3 and all([u16(a_out, pc + 2), u16(a_out, pc + 4), u16(a_out, pc + 6)] == [0x6073, 0xcbf0, 0x400e]
                                  for pc in _stc7) and
          all(op in (0x400e, 0x470e) for pc, op in _ldc) and
          all(any(s < pc and u16(a_out, s + 6) == 0x400e for s in _stc7) for pc, op in _ldc) and not _w7 and
          _sec2 is not None and _sec2 < _tl[0] and _tl[0] < _next_ldc <= _tl[1] and
          [u16(a_out, _MS0 + 2 * i) for i in range(12)] == [0x4f22, 0x2f16, 0x2f26, 0x2f36, 0x2f86, 0x2f46, 0x2f56, 0x2f66,
                                                            0x2f76, 0x4f12, 0x4f02, 0x0702] and
          0xe003 in [op for pc, op in _code] and 0x4f06 in [op for pc, op in _code] and 0x4f16 in [op for pc, op in _code],
          ([hex(x) for x in _stc7], [(hex(p), hex(o)) for p, o in _ldc], [hex(x) for x in _w7]))
    # the redo / exhausted counters: GREG +0x28 / +0x2c addressed by nothing outside mirror_sync in the shim area
    # every load of the GREG header literal in the shim area, followed until its register is rewritten: its +0x28 / +0x2c
    # accesses (mov.l @(40 / 44,Rn) / mov.l Rm,@(40 / 44,Rn))
    _cnt = []
    for pc in range(S['shim_base'], S['shim_base'] + G['shim_used'], 2):
        op = u16(a_out, pc)
        if op >> 12 == 0xd and u32(a_out, (pc & ~3) + 4 + 4 * (op & 0xff)) == GH:
            rn = (op >> 8) & 15
            for q in range(pc + 2, pc + 120, 2):
                o2 = u16(a_out, q)
                if (o2 >> 12 == 0x5 and (o2 >> 4) & 15 == rn and o2 & 15 in (10, 11)) or \
                        (o2 >> 12 == 0x1 and (o2 >> 8) & 15 == rn and o2 & 15 in (10, 11)):
                    _cnt.append(q)
                if (o2 >> 8) & 15 == rn and o2 >> 12 in (0x5, 0x6, 0x7, 0x9, 0xd, 0xe) or o2 == 0x000b or \
                        (o2 & 0xf0ff) in (0x402b, 0x400b):
                    break
    check('syncguard counters: GREG +0x28 (redo) / +0x2c (exhausted) loaded / stored only inside mirror_sync (%d sites); '
          'symbols redo %#x / exhausted %#x' % (len(_cnt), _SG['redo'], _SG['exhausted']),
          _cnt and all(_MS0 <= pc < _MD for pc in _cnt) and _SG['redo'] == GH + 0x28 and _SG['exhausted'] == GH + 0x2c and
          _SG['passes'] == 3, [hex(x) for x in _cnt])
else:
    check('syncguard off: mirror_sync = the 58b03a39 text (stc sr,r8 twice, no MAC push, r7 not pushed)',
          len([pc for pc, op in _code if op == 0x0802]) == 2 and not _stc7 and
          [u16(a_out, _MS0 + 2 * i) for i in range(9)] == [0x4f22, 0x2f16, 0x2f26, 0x2f36, 0x2f86, 0x2f46, 0x2f56, 0x2f66, 0x0802])
# no FPU instruction in mirror_sync, grid_back, md_cp, o8_mirror (float results in fr0 survive a sync)
def _fpu(lo, hi):
    return [pc for pc in range(lo, hi, 2) if pc not in _pool and (u16(a_out, pc) >> 12 == 0xf or
                                                                (u16(a_out, pc) & 0xf0ff) in (0x406a, 0x006a, 0x405a, 0x005a, 0x4066, 0x4062, 0x4052, 0x4056))]
_gb_end = min(v for k, v in L.items() if v > L['grid_back'] and k.startswith('L_'))
_om = L['o8_mirror']
check('no FPU / FPSCR / FPUL instruction in mirror_sync, md_cp, grid_back and o8_mirror',
      not _fpu(_MS0, _MD + 14) and not _fpu(L['grid_back'], _gb_end) and not _fpu(_om, _om + 0x60))
# interrupt levels: the kernel's mask image IMASK 10; every IPR / INTPRI level written <= 10 (IMASK 15 = 10 then)
check('interrupt levels: the kernel SR image at 0x080b3030 = 0x400000a0 (IMASK 10); INTPRI00 IRQ0 / IRQ1 level 4 '
      '(0x08d2e0e0 mov #0x40 << 24, 0x08d2e104 mov #4 << 24), IPRE / IPRF 4 (0x08b5d93a = 0x4000), IPRB 8 (0x08bd42b0 = '
      '0x8000): all <= 10',
      u32(a_out, 0x080b3030) == 0x400000a0 and u16(a_out, 0x08d2e0e0) == 0xe240 and u16(a_out, 0x08d2e104) == 0xe204 and
      u16(a_out, 0x08b5d93a) == 0x4000 and u32(a_out, 0x08bd42b0) == 0x8000)


# mirror_sync on the interpreter: SR exact, registers / MAC kept, BUSY 0, PASS + 1, the masked runs, the stack peak
class _MCPU(_SCPU):
    def __init__(self, *a):
        super().__init__(*a)
        self.sr = 0x40000000
        self.mt = []
        self.hook = None
        self.minsp = 1 << 32

    def step(self):
        if self.hook:
            self.hook(self)
        super().step()
        self.mt.append((self.sr >> 4) & 15)
        self.minsp = min(self.minsp, self.r[15])
import random as _rnd
_TAIL7, _TAILM, _TAILS = CTX_O + 0xa84, CTX_N + 0x14e8, S['tail_shadow']
def _ms_state(c, seed=3):
    r = _rnd.Random(seed)
    for o in range(0, 0x1600, 4):
        if not 0x14e8 <= o < 0x1500 and o not in (0x20, 0x440, 0x3e8, 0x3ec, 0x4ac, 0x4b0):
            c.poke32(CTX_N + o, r.getrandbits(32))
    c.poke32(CTX_N + 0x20, 0)
    for i in range(24):
        v = r.getrandbits(8)
        c.wb(_TAIL7 + i, v); c.wb(_TAILM + i, v); c.wb(_TAILS + i, v)
def _runs(mt):
    out, n = [], 0
    for m in mt:
        if m == 15:
            n += 1
        elif n:
            out.append(n); n = 0
    return out
_sgt1 = []
for _sr0 in (0x40000000, 0x40000040, 0x400000a0):
    c = _MCPU(bytearray(a_out)); _ms_state(c); c.sr = _sr0
    for i in range(1, 15):
        c.r[i] = 0x11110000 + i
    c.mach, c.macl = 0xaaaa5555, 0x5555aaaa
    c.r[15] = 0x0c7e0000
    p0 = c.peek32(GH + 4)
    c.call(_MS0, max_steps=200000)
    ok = c.sr == _sr0 and all(c.r[i] == 0x11110000 + i for i in range(1, 15) if i != 0) and \
        (c.mach, c.macl) == (0xaaaa5555, 0x5555aaaa) and c.peek32(GH) == 0 and c.peek32(GH + 4) == p0 + 1
    # the knob-off contract of the unguarded text: SR back, r1..r6 / r8 kept, BUSY 0, PASS + 1
    ok_off = c.sr == _sr0 and all(c.r[i] == 0x11110000 + i for i in (1, 2, 3, 4, 5, 6, 8)) and c.peek32(GH) == 0 and \
        c.peek32(GH + 4) == p0 + 1
    _sgt1.append((hex(_sr0), ok, _runs(c.mt), 0x0c7e0000 - c.minsp, len(c.mt), ok_off))
_peak = max(x[3] for x in _sgt1)
# the longest tail path: all 24 MK2 tail bytes changed (MK2 -> 700 + shadow, 14 steps a byte); the
# masked run above (no byte changed) is the shortest; both sides must hold the MK2 bytes after it
c = _MCPU(bytearray(a_out)); _ms_state(c); c.r[15] = 0x0c7e0000
for i in range(24):
    c.wb(CTX_N + 0x14e8 + i, c.rb(CTX_N + 0x14e8 + i) ^ 0xa5)
_wv = [c.rb(CTX_N + 0x14e8 + i) for i in range(24)]
c.call(_MS0, max_steps=200000)
_sgw = (_runs(c.mt), all(c.rb(CTX_O + 0xa84 + i) == _wv[i] == c.rb(CTX_N + 0x14e8 + i) == c.rb(S['tail_shadow'] + i)
                         for i in range(24)))
if _SGON:
    check('syncguard T1: mirror_sync returns SR exactly (entry IMASK 0 / 4 / 10), r1..r14 and MACH / MACL kept, BUSY 0, '
          'PASS + 1; masked runs %s, all 24 MK2 tail bytes changed %s (<= 340); stack peak %d B (pr, r1..r8, MAC, stamp, '
          'budget + grid_back / o8_mirror: <= 72)' % (_sgt1[0][2], _sgw[0], _peak),
          all(x[1] for x in _sgt1) and len(_sgt1[0][2]) == 3 and max(_sgt1[0][2]) <= 340 and len(_sgw[0]) == 3 and
          max(_sgw[0]) <= 340 and _sgw[1] and _peak <= 72, (_sgt1, _sgw))
else:
    check('mirror_sync (syncguard off) on the interpreter: SR back, r1..r6 / r8 kept, BUSY 0, PASS + 1; all 24 MK2 tail '
          'bytes changed: both sides updated; stack peak %d B' % _peak, all(x[5] for x in _sgt1) and _sgw[1], (_sgt1, _sgw))


def _outer(c, events, sync=_MS0):
    """the outer mirror_sync, stepped; events [(k, fn)]: at boundary k, or the next one with IMASK 0 (a masked interrupt
    waits), a higher-priority task runs fn (its own mirror_sync and / or writes) on its own stack"""
    SENT = 0x0ffffff0
    c.pc, c.pr = sync, SENT
    sp0 = c.r[15]
    n, todo, at = 0, sorted(events, key=lambda x: x[0]), []
    while c.pc != SENT:
        while todo and n >= todo[0][0] and (c.sr >> 4) & 15 == 0:
            k, fn = todo.pop(0)
            at.append(c.pc)
            save = (list(c.r), c.pc, c.pr, c.T, c.sr, getattr(c, 'mach', 0), c.macl)
            c.r[15] = 0x0c6f0000
            c.sr = 0x40000000
            fn(c)
            (c.r, c.pc, c.pr, c.T, c.sr, c.mach, c.macl) = save
        c.step()
        n += 1
        if n > 300000:
            raise RuntimeError('outer mirror_sync did not end')
    assert c.r[15] == sp0
    return n, at
def _inner(c):
    c.call(_MS0, max_steps=200000)
if _SGON:
    # T2 tail: the deck (700) or the engine (MK2) writes all 24 tail bytes at a boundary of the outer's tail phase,
    # after an inner sync; after the outer + one more sync both sides hold the new bytes
    _vals = [(_rnd.Random(9).getrandbits(8) | 1) ^ i for i in range(24)]
    _lost = 0
    _tested = 0
    for side in ('deck', 'eng'):
        for k in range(0, 160):
            c = _MCPU(bytearray(a_out)); _ms_state(c); c.r[15] = 0x0c7e0000
            def ev(cc, side=side):
                _inner(cc)
                for i, v in enumerate(_vals):
                    cc.wb((_TAIL7 if side == 'deck' else _TAILM) + i, v)
            _outer(c, [(k, ev)])
            c.r[15] = 0x0c7e0000; c.call(_MS0, max_steps=200000)
            _tested += 1
            _lost += sum(1 for i in range(24) if (c.rb(_TAIL7 + i), c.rb(_TAILM + i)) != (_vals[i], _vals[i]))
    # T2 words: the engine changes its context words and an inner sync copies them; after the outer returns a fresh
    # sync changes nothing (no destination left older than the inner wrote it)
    _stale = 0
    c0 = _MCPU(bytearray(a_out)); _ms_state(c0); c0.r[15] = 0x0c7e0000
    _ntot, _ = _outer(c0, [])
    for k in range(0, _ntot, 41):
        c = _MCPU(bytearray(a_out)); _ms_state(c); c.r[15] = 0x0c7e0000
        def ev(cc, k=k):
            r = _rnd.Random(k)
            for o in range(0, 0x1600, 4):
                if not 0x14e8 <= o < 0x1500 and o not in (0x20, 0x440, 0x3e8, 0x3ec, 0x4ac, 0x4b0):
                    cc.poke32(CTX_N + o, r.getrandbits(32))
            _inner(cc)
        _outer(c, [(k, ev)])
        snap = {o: c.peek32(CTX_O + o) for m, o in _tab}
        c.r[15] = 0x0c7e0000; c.call(_MS0, max_steps=200000)
        _stale += sum(1 for m, o in _tab if c.peek32(CTX_O + o) != snap[o])
    check('syncguard T2 races: the tail - deck / engine writes of all 24 bytes after an inner sync at each of the outer\'s '
          'first 160 boundaries (interrupts only where IMASK is 0): %d runs, %d bytes lost; the words - an engine write + '
          'inner sync every 41 boundaries of the %d-step outer: %d words left stale' % (_tested, _lost, _ntot, _stale),
          _lost == 0 and _stale == 0)
    # T2 round robin: a same-priority task B starts its own mirror_sync after the engine changed its words and is sliced
    # out mid-copy (it has not finished when the outer resumes); when the outer returns, every word it mirrors must hold
    # the engine's current value (the stamp PASS + BUSY sees B's start; a PASS-only stamp does not and returns stale)
    _rr_stale, _rr_runs = 0, 0
    for k in range(0, _ntot, 97):
        c = _MCPU(bytearray(a_out)); _ms_state(c); c.r[15] = 0x0c7e0000
        def ev_rr(cc, k=k):
            r = _rnd.Random(k + 1)
            for o in range(0, 0x1600, 4):
                if not 0x14e8 <= o < 0x1500 and o not in (0x20, 0x440, 0x3e8, 0x3ec, 0x4ac, 0x4b0):
                    cc.poke32(CTX_N + o, r.getrandbits(32))
            cc.pc, cc.pr = _MS0, 0x0ffffff4                      # B: 900 steps of its own mirror_sync, then sliced out
            n_ = 0
            while n_ < 900 or (cc.sr >> 4) & 15:
                cc.step(); n_ += 1
        _outer(c, [(k, ev_rr)])
        _rr_runs += 1
        _rr_stale += sum(1 for m, o in _tab if c.peek32(CTX_O + o) != c.peek32(CTX_N + m))
    check('syncguard T2 round robin: a same-priority sync started after an engine write and sliced out mid-copy (not '
          'finished when the outer resumes), every 97 boundaries: %d runs, %d words stale at the outer\'s return' % (
              _rr_runs, _rr_stale), _rr_stale == 0 and _rr_runs > 10)
    # T3 the counters: preempted (a started sync) in every pass -> redo 2, exhausted 1; unpreempted -> 0 / 0
    c = _MCPU(bytearray(a_out)); _ms_state(c); c.r[15] = 0x0c7e0000
    _outer(c, [])
    r0_ = (c.peek32(GH + 0x28), c.peek32(GH + 0x2c))
    c = _MCPU(bytearray(a_out)); _ms_state(c); c.r[15] = 0x0c7e0000
    _p1 = _ntot // 2
    passes = []
    def ev2(cc):
        passes.append(1)
        _inner(cc)
    # one preemption in the word phase of each pass (the word phase starts after ~400 steps; 3 passes)
    evs = [(200, ev2)]
    n_, at_ = _outer(c, [(200, ev2), (200 + _ntot, ev2), (200 + 2 * _ntot, ev2)])
    r1_ = (c.peek32(GH + 0x28), c.peek32(GH + 0x2c))
    check('syncguard T3 counters: unpreempted redo %d / exhausted %d (0 / 0); preempted in every pass redo %d / exhausted %d '
          '(2 / 1); BUSY 0 after' % (r0_ + r1_), r0_ == (0, 0) and r1_ == (2, 1) and c.peek32(GH) == 0, (r0_, r1_, at_))

# The build defaults, read from transplant.py's source (a Combined build sets neither knob:
# check_env.py refuses a RESEARCH value other than its default, so the source default is what ships): MK2CORE_HOLDSYNC
# '1' and MK2CORE_IDSTART '0' (the MK2's wait bytes).  Both on: every start one beat behind.
import re as _re
_tsrc = open(T.__file__, encoding='utf-8').read()
_tdef = {k: _re.findall(r"""os\.environ\.get\(\s*['"]%s['"]\s*,\s*['"]([^'"]*)['"]\s*\)""" % k, _tsrc)
         for k in ('MK2CORE_HOLDSYNC', 'MK2CORE_IDSTART')}
check('holdsync / idstart defaults in transplant.py: MK2CORE_HOLDSYNC %s, MK2CORE_IDSTART %s (want 1 / 0: the deck\'s sync '
      'hold places the copy, the MK2\'s start wait - T4-10d)' % (_tdef['MK2CORE_HOLDSYNC'], _tdef['MK2CORE_IDSTART']),
      _tdef == {'MK2CORE_HOLDSYNC': ['1'], 'MK2CORE_IDSTART': ['0']}, _tdef)
# ------------------------------------------------------------------ deck / link context offsets (deckoffs.py)
# The census of every "deck context + fixed offset" access in the copied DJcont module (MK2 / ours / the 700 twin).
# Sites built on the context's base literal with an offset >= 0x1400 (where the layouts differ): exactly transplant's
# DECK_FIX sites, each now at the 700 twin's offset.  Sites built on a field literal (relocated by the literal map, the
# offset after it unchanged): only the reviewed literals, and differing from the 700 twin only at the list flag scan
# (LIST_SCAN: the deck's own record 0x0a8be400, deliberately).
import deckoffs, pairing
_pairs, _votes = pairing.load(f7, fm)
DECK_ACCESS = {0x0931276e: 0x09312770, 0x093131d6: 0x093131de, 0x0933c054: 0x0933c058, 0x09343194: 0x09343198}
FIELD_LITS = {0x15f0: 'the deck list record 0x0c7a46ec -> 0x0a8be400 (manual.MANUAL_GLOB)',
              0x1518: 'the 9 player slots 0x0c7a4614 (private RAM, slot9)',
              0x187c: 'the deck grid word 0x0c7a4978 -> 0x0a8be650'}
FIELD_TWIN_DIFF = {0x09313054, 0x0931305c}        # the list flag scan (transplant LIST_SCAN)


def deck_census(img):
    rows = deckoffs.census(fm, f7, _pairs, img, C)
    base = {r['mk2_pc']: r for r in rows if r['lit'] == 0}
    field = [r for r in rows if r['lit'] != 0]
    return rows, base, field


_rows, _base, _field = deck_census(a_out)
_bad = []
if set(_base) != set(DECK_ACCESS.values()):
    _bad.append('base sites %s' % sorted(hex(x) for x in _base))
for _site, _acc in DECK_ACCESS.items():
    r = _base.get(_acc)
    _pat, _tpat = T.DECK_FIX[_site][2], T.DECK_FIX[_site][6]      # (their last entries: the access, MK2 / 700 twin)
    if r is None or r['ours'] != r['twin'] or _pat[-1][0] != _acc or r['twin_pc'] != _tpat[-1][0] or \
            r['mk2'] == r['ours'] or r['copy_pc'] != C(_acc):
        _bad.append('%#x: %s' % (_acc, r))
for r in _field:
    if r['lit'] not in FIELD_LITS or (r['twin'] is not None and r['ours'] != r['twin'] and
                                       r['mk2_pc'] not in FIELD_TWIN_DIFF) or r['mk2'] is None:
        _bad.append('field site %#x lit %s: %s' % (r['mk2_pc'], r['lit'] and hex(r['lit']), r))
print('    deck context census: %s' % '; '.join('%#x +%#x->+%#x (700 +%#x)' % (
    r['mk2_pc'], r['mk2'], r['ours'], r['twin']) for r in _base.values()))
check('deck context census: %d base-literal sites with an offset >= 0x1400 = the DECK_FIX sites, each at the 700 '
      'twin\'s offset (+0x14b8 -> +0x1544, +0x162c -> +0x1640, 2 x +0x187c -> +0x1854); %d field-literal sites on the '
      'reviewed literals only, = the 700 twin but the list flag scan' % (len(_base), len(_field)), not _bad, _bad[:4])
# mutant: the event-3 site back at the MK2's add #44 -> the census finds it (ours +0x162c, the 700 twin +0x1640)
_m = bytearray(a_out)
struct.pack_into('<H', _m, C(0x093131d6) - B, T.DECK_FIX[0x093131d6][0])
_mb = deck_census(bytes(_m))[1].get(0x093131de)
check('mutant: event 3 back at add #44 -> the census reports ours +0x162c against the 700 twin +0x1640',
      _mb is not None and _mb['ours'] == 0x162c and _mb['twin'] == 0x1640)

print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
