"""verify_myrows.py <patched app> <engine syms.json> [--quiet]: unit test of the one MY SETTINGS engine (ms_engine.py)
and of ds_write (devsetting.py) on the SH-4 interpreter.  Shared by the three builds that install the
engine (Tweaks stage 13, Colored Waveforms stage 7, Combined s16).

The app's own bytes run: the three pool words -> ms_show / ms_push / ms_build; FUN_08b8bfb0 (row writer) runs for real;
stubbed: the stock show / push / builder, re-render, list clear / draw, message, UTF-16 copy, FUN_08b8c320
(getSelPlayerAndDevice: the target matrix), FUN_08cfaa94 (ready), the stock setter FUN_08cfac26, ds_write and every
row's getter / setter.  Checked per row config:
  show    slots {style, attr 1 (no row greyed), 0, label}, count, ME first / count / open 0 / tp 0, a
          full popup untouched, the stock show with r4 = 1 and r14 = L
  grey    (syms 'grey') the XDJ-1000MK2's WAVEFORM COLOR row rule 0x304 (FUN_092b59f8) on every
          DEVSETTING row (pkind != 0), never on PHASE METER TYPE: attr 0x463 when the side's source record or its
          device is missing, the player row +0x8b bit 7 is clear (own number -> row 0, a peer -> its row), the media
          record (p, s) +0x7e != 1 (p raw, p >= 0x45 / s >= 6 = none), or on the LINK side the cursor item's kind byte
          is 'V' / 'W'; a push on a greyed row of ours does nothing (no refresh, no stock push, ME / 0x69fc untouched)
  push    each row opens (0x69fc = 1 and ME open = sub during the refresh, then 0x6a04 / 0x6a00 = row); a wrong label or
          a stock row -> stock (open dropped); option i = L[1] + row -> set(vals[i]) and the message only when set
          returned 1 and the row asks; out of range -> closed without a set; open = 0 in a sub-list -> stock; another
          depth -> stock with open kept
  target  FUN_08b8c320 -> (0, 3), (own, 3), (0x11, 4), untouched (OppInf), item NULL = OWN: the row setter exactly as
          before; (2, 3), (2, 2), (3, 3), (4, 2) = PEER: FUN_08cfac26(p, s, code) (byte 10) / ds_write(p, s, 13, code),
          never the row setter, the message; (5, 1), (2, 4), (2, 0) = a peer device without a stick (ME ts 0): a
          silent no-op; a busy settings request = a silent no-op; PHASE METER always OWN
  no-use  a PEER that is not usable - not ready, no block (magic), no address, ready 2, request busy (two forms), a
          device without a stick - NO setter / ds_write call, no RAM write outside the popup state, no message, the
          popup closed by the stock tail, no crash
  build   the drop conditions; title, options and the tick for every getter value; PEER tick from the mirror block
          (every stick code, an unknown code and a missing block -> the row's default option)
  regs    callee-saved r8..r14 and the stack on every path
  ds_write  a differential against the stock FUN_08cfac26 (byte 10, v in {1, 3, 4}, or {1, 2, 3} without the s05 clamp
          patch) over p in {0, own, 2, 3}, s in
          {2, 3}, ready 0 / 1, request idle / busy: the same RAM writes and lock / unlock / set_flg calls (the stock
          log calls excluded); with the block's magic absent ds_write writes nothing (its own guard)
"""
import sys, os, json, struct
_LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _LIB not in sys.path:
    sys.path.append(_LIB)
from xdjtools import sh4emu, ms_engine as ME, devsetting as DS

CPU = sh4emu.profile('ui')
B = 0x08000000
CTX, P2, P3 = 0x0c100000, 0x0e024800, 0x0c300000
L = CTX + ME.LIST
ITEM, ITEMDEV, STYLE = 0x0c380000, 0x0c381000, 0x45
SUB, ROWB, PARENT = CTX + ME.ST_SUB, CTX + ME.ST_ROWB, CTX + ME.ST_PARENT
OWN = 1                                         # this player's number in the fixtures
LOG = 0x08d860bc                                # the stock log (printf)
SENT = {i: 0x5e000000 + 0x111 * i for i in range(8, 15)}


def utf(c, a, n=40):
    s = ''
    for i in range(n):
        ch = c.read(a + 2 * i, 2)
        if ch == 0:
            break
        s += {0xfffa: '[', 0xfffb: ']'}.get(ch, chr(ch))
    return s


def block(p, s):
    return ME.ROWS_BASE + p * 0x11c + (0xf0 if s == 2 else 0xd0)


class T:
    def __init__(self, quiet=False):
        self.total = self.fails = 0
        self.quiet = quiet

    def check(self, cond, msg):
        self.total += 1
        if not cond:
            self.fails += 1
            if not self.quiet:
                print('  FAIL:', msg)


class Rig:
    """one popup state; target: None = item NULL, 'opp' = FUN_08b8c320 leaves p / s, else (p, s)"""
    def __init__(self, img, sy, stock=3, sub=0, kind=2, mode=0, row=0, top=0, opening=0, target=(0, 3), get=None,
                 set_rc=1, ready=1, magic=True, addr=0x0a000002, busy=False, code=None):
        c = self.c = CPU(bytearray(img))
        self.sy, self.log, self.set_rc = sy, [], set_rc
        c.poke32(CTX, kind); c.poke32(CTX + 4, 1)
        c.poke32(CTX + ME.ST_MODE + 4, mode)
        c.poke32(CTX + ME.ST_ITEM + 4, 0 if target is None else ITEM)
        c.poke32(ITEM, ITEMDEV); c.poke32(ITEM + 0x10, STYLE)
        c.poke32(ITEM + 4, 3)                       # src[1] = USB, own row +0x8b bit 7, media (0, USB) +0x7e = 1:
        c.wb(ME.ROWS_BASE + 0x8b, 0x80)             # the MK2's 0x304 rule passes unless a test says otherwise
        c.wb(ME.MEDIA_REC + 3 * ME.M_STRIDE + ME.M_FLAG, 1)
        c.poke32(SUB, sub); c.poke32(L, stock); c.poke32(L + 4, top)
        for k, t in enumerate(ME.STOCK_LABELS[:stock]):
            self.text(L + 0x118 + k * 0x10c + 12, t)
        c.wb(P3 + 0x78, row & 0xff); c.wb(P3 + 0x79, row >> 8)
        c.wb(P3 + 0x7c, opening); c.wb(P3 + 0x7d, 0)
        c.poke32(ME.OWN_TAB, OWN); c.poke32(ME.OWN_TAB + 0x98, 0); c.poke32(ME.OWN_TAB + 0x9c, OWN)
        c.poke32(ME.REQ + 0x3c, 2 if busy is True else 0xff); c.poke32(ME.REQ, 1 if busy == 2 else 0)
        self.target, self.ready, self.get = target, ready, get or {}
        for p in range(0, 0x12):
            c.poke32(ME.TABLE + p * ME.P_STRIDE, addr if p else 0)
            for s in (2, 3):
                if magic:
                    c.poke32(block(p, s), ME.MAGIC)
                if code is not None:
                    for r in sy['rows']:
                        if r['dbyte'] != 0xff:
                            c.wb(block(p, s) + r['dbyte'], code)
        S = lambda a, f: c.stubs.__setitem__(a & 0x1fffffff, f)
        for name, a in (('show', ME.SHOW), ('push', ME.PUSH), ('build', ME.BUILD), ('refresh', ME.REFRESH),
                        ('clear', ME.CLEAR), ('finish', ME.FINISH), ('message', ME.MESSAGE), ('setter', ME.SETTER)):
            S(a, self.stub(name))
        if sy.get('ds_write'):
            S(sy['ds_write'], self.stub('ds_write'))
        for i, r in enumerate(sy['rows']):
            S(r['set'], self.stub('set%d' % i))
            S(r['get'], self.s_get(i))
        S(ME.STRCPY, self.s_strcpy)
        S(ME.GETSEL, self.s_getsel)
        S(ME.READY, self.s_ready)
        for i, v in SENT.items():
            c.r[i] = v
        c.r[15] = 0x0fff0000

    def text(self, a, t):
        for j, ch in enumerate(t + '\0'):
            v = {'[': 0xfffa, ']': 0xfffb}.get(ch, ord(ch))
            self.c.wb(a + 2 * j, v & 0xff); self.c.wb(a + 2 * j + 1, v >> 8)

    def clob(self, c):
        for i in range(0, 8):
            c.r[i] = 0xdeadbee0 + i

    def stub(self, name):
        def f(c):
            me = self.sy['ME']
            snap = dict(r4=c.r[4], r5=c.r[5], r6=c.r[6], r7=c.r[7], r14=c.r[14], sub=c.peek32(SUB),
                        parent=c.peek32(PARENT), rowb=c.rb(ROWB), open=c.read(me + 2, 2), tp=c.rb(me + 4), ts=c.rb(me + 5))
            self.log.append((name, snap))
            self.clob(c)
            if name.startswith('set'):
                c.r[0] = self.set_rc
        return f

    def s_get(self, i):
        def f(c):
            self.log.append(('get%d' % i, {}))
            self.clob(c)
            c.r[0] = self.get.get(i, self.sy['rows'][i]['vals'][0])
        return f

    def s_strcpy(self, c):
        d, s = c.r[4], c.r[5]
        while True:
            ch = c.read(s, 2)
            c.wb(d, ch & 0xff); c.wb(d + 1, ch >> 8)
            if ch == 0:
                break
            d += 2; s += 2
        self.clob(c)

    def s_getsel(self, c):
        self.log.append(('getsel', dict(r4=c.r[4])))
        pp, ps = c.r[5], c.r[6]
        if self.target not in (None, 'opp'):
            c.poke32(pp, self.target[0]); c.poke32(ps, self.target[1])
        self.clob(c)

    def s_ready(self, c):
        self.log.append(('ready', dict(r4=c.r[4], r5=c.r[5])))
        self.clob(c)
        c.r[0] = self.ready

    def run(self, entry, r14=None, r11=None):
        c = self.c
        c.r[4], c.r[5], c.r[6] = CTX, P2, P3
        if r14 is not None:
            c.r[14], c.r[4] = r14, 1
        if r11 is not None:
            c.r[11] = r11
        saved = {i: c.r[i] for i in range(8, 15)}
        rv = c.call(entry, max_steps=500000)
        self.kept = all(c.r[i] == saved[i] for i in range(8, 15))
        return rv

    def names(self, drop=('get0', 'get1', 'get2', 'get3', 'getsel', 'ready')):
        return [n for n, _ in self.log if n not in drop]


def engine_tests(img, sy, t):
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    rows = sy['rows']
    n = len(rows)
    SHOW_E, PUSH_E, BUILD_E = u32(ME.POOL_SHOW), u32(ME.POOL_PUSH), u32(ME.POOL_BUILD)
    t.check((SHOW_E, PUSH_E, BUILD_E) == (sy['ms_show'], sy['ms_push'], sy['ms_build']), 'pool words -> the engine')
    me = sy['ME']
    t.check(bytes(img[me - B:me - B + 6]) == ME.ME_INIT[:6], 'ME initial image (first 0xff, open 0, tp 0, ts 3)')
    rec = sy['MS_ROWS']
    for i, r in enumerate(rows):
        a = rec + i * ME.REC - B
        t.check(img[a] == len(r['vals']) and img[a + 2] == r['dbyte'] and img[a + 3] == r['pkind']
                and struct.unpack_from('<HH', img, a + 4) == (r['id'], r['sub'])
                and img[a + 1] == (1 if r['msg'] else 0) | r.get('pdef', 0) << 4, f"row record {i} ({r['label']})")

    # the option texts in the image: WAVEFORM COLOR's sub-list = MONO / RGB / 3BAND (its stick codes are 1 / 3 / 4),
    # the others as their rows declare
    def ustr(p):
        p &= 0x1fffffff
        out = ''
        while struct.unpack_from('<H', img, p - B)[0]:
            out += chr(struct.unpack_from('<H', img, p - B)[0]); p += 2
        return out
    for i, r in enumerate(rows):
        a = rec + i * ME.REC
        op = u32(a + 0x10)
        got = [ustr(u32(op + 4 * k)) for k in range(img[a - B])]
        want = [o if isinstance(o, str) else ustr(o) for o in r.get('opts', got)]
        t.check(got == want and (r['id'] != 0x304 or got == ['MONO', 'RGB', '3BAND'] and list(r['pcodes']) == [1, 3, 4]),
                f"row {i} ({r['label']}) options in the image {got}" + (" = MONO / RGB / 3BAND, codes 1 / 3 / 4"
                                                                       if r['id'] == 0x304 else ""))
    # ---------------------------------------------------------------- show
    for stock in (2, 3, 5, 6, 7):
        R = Rig(img, sy, stock=stock)
        R.c.wb(me + 4, 9); R.c.write(me + 2, 2, 0x1234)
        R.run(SHOW_E, r14=L, r11=STYLE)
        c = R.c
        k = min(n, max(0, 7 - stock)) if stock <= 6 else 0
        t.check(c.peek32(L) == stock + k, f'show stock {stock}: count {c.peek32(L)}')
        for j in range(k):
            s = L + 0x118 + (stock + j) * 0x10c
            t.check((c.peek32(s), c.peek32(s + 4), c.peek32(s + 8)) == (STYLE, 1, 0) and utf(c, s + 12) == rows[j]['label'],
                    f'show stock {stock} row {j}: {c.peek32(s + 4):#x} {utf(c, s + 12)!r}')
        t.check(c.rb(me) == (stock if stock <= 6 else 0xff) and c.rb(me + 1) == k and c.read(me + 2, 2) == 0
                and c.rb(me + 4) == 0, f'show stock {stock}: ME {[c.rb(me + i) for i in range(6)]}')
        t.check(R.names() == ['show'] and R.log[0][1]['r4'] == 1 and R.log[0][1]['r14'] == L and R.kept,
                f'show stock {stock}: {R.names()}')

    def shown(**kw):
        R = Rig(img, sy, **kw)
        R.run(SHOW_E, r14=L, r11=STYLE)
        R.log.clear()
        return R
    # ---------------------------------------------------------------- push: open / stock rows
    for j, r in enumerate(rows):
        R = shown(row=3 + j)
        rv = R.run(PUSH_E)
        sn = [s for nm, s in R.log if nm == 'refresh']
        t.check(R.names() == ['refresh'] and sn and sn[0]['sub'] == 1 and sn[0]['open'] == r['sub'] and rv == 0 and R.kept,
                f"push row {j}: {R.log}")
        t.check(R.c.peek32(PARENT) == 3 + j and R.c.rb(ROWB) == 3 + j, f'push row {j}: 0x6a04 / 0x6a00')
    for row in (0, 1, 2, 3 + n):
        R = shown(row=row)
        R.c.write(me + 2, 2, 0x1234)
        R.run(PUSH_E)
        t.check(R.names() == ['push'] and R.c.read(me + 2, 2) == 0, f'push stock row {row}: {R.names()}')
    R = shown(row=3)
    R.text(L + 0x118 + 3 * 0x10c + 12, '[SOMETHING ELSE]')
    R.run(PUSH_E)
    t.check(R.names() == ['push'], 'push: a stale index with another label -> stock')
    R = shown(stock=5, row=3)                       # row < first (k < 0): never ours, even if the bytes in front of
    R.text(L + 0x118 + 3 * 0x10c + 12, rows[0]['label'])        # the table looked like a record (unsigned k < count)
    a = rec - 2 * ME.REC
    l0 = ME.label0(rows[0]['label'])
    R.c.poke32(a + 0x18, l0[0]); R.c.poke32(a + 0x1c, l0[1]); R.c.write(a + 6, 2, rows[0]['sub'])
    R.run(PUSH_E)
    t.check(R.names() == ['push'], f'push row 3 < first 5 -> stock ({R.names()})')
    R = Rig(img, sy, row=0)                                     # first = 0xff (no show): row 0 is not ours (unsigned)
    R.run(PUSH_E)
    t.check(R.names() == ['push'], 'push before any show -> stock')
    for kind, mode in ((1, 0), (2, 2)):
        R = shown(row=3, kind=kind, mode=mode)
        R.run(PUSH_E)
        t.check(R.names() == ['push'], f'push kind {kind} mode {mode} -> stock')
    # ---------------------------------------------------------------- push: options (OWN)
    for j, r in enumerate(rows):
        for top, row in ((0, 0), (0, len(r['vals']) - 1), (1, 0), (0, len(r['vals']))):
            for rc in (0, 1):
                R = shown(row=3 + j)
                R.run(PUSH_E)
                R.log.clear()
                R.c.poke32(L + 4, top); R.c.wb(P3 + 0x78, row); R.set_rc = rc
                rv = R.run(PUSH_E)
                i = top + row
                if i < len(r['vals']):
                    want = ['set%d' % j] + (['message'] if rc and r['msg'] else []) + ['refresh']
                    t.check(R.names() == want and R.log[0][1]['r4'] == r['vals'][i], f'pick row {j} i {i} rc {rc}: {R.log}')
                    if rc and r['msg']:
                        m = R.log[1][1]
                        t.check((m['r4'], m['r5']) == (ME.MSG_SAVED, ME.MSG_MS), 'message args')
                else:
                    t.check(R.names() == ['refresh'], f'pick row {j} out of range: {R.names()}')
                sn = R.log[-1][1]
                t.check((sn['sub'], sn['parent'], sn['rowb'], sn['open']) == (0, 0, 0, 0) and rv == 0 and R.kept,
                        f'pick row {j}: stock tail {sn}')
    R = shown(row=0, sub=1)
    R.run(PUSH_E)
    t.check(R.names() == ['push'], 'push in the BACKGROUND COLOR list -> stock')
    R = shown(row=3)
    R.run(PUSH_E)
    R.c.poke32(SUB, 2); R.log.clear()
    R.run(PUSH_E)
    t.check(R.names() == ['push'] and R.c.read(me + 2, 2) == rows[0]['sub'], 'push at depth 2 -> stock, open kept')
    # ---------------------------------------------------------------- target matrix + no-target safe no-ops
    OWNT = [(0, 3), (OWN, 3), (0x11, 4), 'opp', None]
    PEER = [(2, 3), (2, 2), (3, 3), (4, 2)]
    DEAD = [(5, 1), (2, 4), (2, 0)]                      # a LINK player's device without a stick: PEER, ts 0
    for j, r in enumerate(rows):
        nv = len(r['vals'])
        for tg in OWNT + PEER + DEAD:
            for i in range(nv):
                for busy in (False, True):
                    R = shown(row=3 + j, target=tg, busy=busy)
                    R.run(PUSH_E)
                    me_t = (R.c.rb(me + 4), R.c.rb(me + 5))
                    first = R.names()
                    R.log.clear()
                    R.c.wb(P3 + 0x78, i)
                    R.run(PUSH_E)
                    peer = tg in PEER + DEAD and r['dbyte'] != 0xff
                    if sy.get('grey') and tg is None and r['dbyte'] != 0xff:     # no source record: greyed:
                        t.check(first == [] and me_t[0] == 0 and R.names() == ['push'],  # the open push did nothing,
                                f'row {j} target None (greyed): no-op {first}, then {R.names()}, ME {me_t}')  # row i stays stock
                        continue
                    t.check(me_t == ((tg[0], tg[1]) if tg in PEER else (tg[0], 0) if tg in DEAD else (0, 3)),
                            f'target {tg}: ME tp/ts {me_t}')
                    if not peer:
                        want = ['set%d' % j] + (['message'] if r['msg'] else []) + ['refresh']
                        a = next((sn for nm, sn in R.log if nm == 'set%d' % j), {})
                        t.check(R.names() == want and a.get('r4') == r['vals'][i], f'row {j} OWN {tg} i {i}: {R.log}')
                        continue
                    if tg in DEAD or busy:
                        t.check(R.names() == ['refresh'], f'row {j} PEER {tg} i {i} busy {busy}: no-op {R.names()}')
                        continue
                    code = r['pcodes'][i]
                    call = 'setter' if r['pkind'] == 1 else 'ds_write'
                    want = [call, 'message', 'refresh']
                    t.check(R.names() == want, f'row {j} PEER {tg} i {i} busy {busy}: {R.names()}')
                    a = next((sn for nm, sn in R.log if nm == call), dict(r4=-1, r5=-1, r6=-1, r7=-1))
                    args = (a['r4'], a['r5'], a['r6']) if call == 'setter' else (a['r4'], a['r5'], a['r6'], a['r7'])
                    t.check(args == ((tg[0], tg[1], code) if call == 'setter' else (tg[0], tg[1], r['dbyte'], code)),
                            f'row {j} PEER {tg} i {i}: args {args}')
                    t.check(not any(n.startswith('set') and n != 'setter' for n in R.names()), 'PEER never the row setter')
        if r['dbyte'] == 0xff:
            continue
        for what, kw in (('not ready', dict(ready=0)), ('no block (magic)', dict(magic=False)),
                         ('no address', dict(addr=0)), ('ready 2', dict(ready=2)), ('request busy', dict(busy=True)),
                         ('request busy (+0)', dict(busy=2)), ('no stick on the device', dict())):
            for tg in (DEAD if what == 'no stick on the device' else PEER):
                R = shown(row=3 + j, target=tg, **kw)
                R.run(PUSH_E)
                R.log.clear()
                R.c.wb(P3 + 0x78, 0)
                w0 = len(R.c.writes)
                rv = R.run(PUSH_E)
                ram = [w for w in R.c.writes[w0:] if not (0x0f000000 <= w[0] < 0x10000000) and w[0] not in
                       (SUB & 0x1fffffff, PARENT & 0x1fffffff, ROWB & 0x1fffffff, (me + 2) & 0x1fffffff)]
                t.check(R.names() == ['refresh'] and rv == 0 and R.kept and not ram,
                        f'row {j} PEER {tg} {what}: silent no-op ({R.names()}, writes {ram})')
                sn = R.log[-1][1]
                t.check((sn['sub'], sn['open']) == (0, 0), f'row {j} PEER {what}: popup closed by the stock tail')
    # ---------------------------------------------------------------- build
    for what, kw, pre in (('0x69fc 0', dict(sub=0), None), ('just opened', dict(opening=1), None),
                          ('mode 2', dict(mode=2), None), ('open 0', dict(), 0), ('open unknown', dict(), 0x7777)):
        R = shown(row=3, **kw)
        if pre is None:
            R.c.write(me + 2, 2, rows[0]['sub'])
            if 'sub' not in kw:
                R.c.poke32(SUB, 1)
        else:
            R.c.poke32(SUB, 1); R.c.write(me + 2, 2, pre)
        R.log.clear()
        R.run(BUILD_E)
        t.check(R.names() == ['build'] and R.c.read(me + 2, 2) == 0, f'build {what} -> stock, open dropped ({R.names()})')
    for j, r in enumerate(rows):
        nv = len(r['vals'])
        cases = [(('own', v), dict(get={j: v}), r['vals'].index(v)) for v in r['vals']]
        if r['dbyte'] != 0xff:
            for tg in DEAD:
                cases.append(((tg, 'no stick'), dict(target=tg, code=r['pcodes'][(r.get('pdef', 0) + 1) % nv]),
                              r.get('pdef', 0)))               # a code in the USB block that must NOT be ticked
            for tg in ((2, 3), (2, 2)):
                for k, code in enumerate(r['pcodes']):
                    cases.append(((tg, code), dict(target=tg, code=code), k))
                cases.append(((tg, 'unknown 0x77'), dict(target=tg, code=0x77), r.get('pdef', 0)))
                cases.append(((tg, 'no block'), dict(target=tg, magic=False, code=r['pcodes'][-1]), r.get('pdef', 0)))
        for what, kw, want in cases:
            R = shown(row=3 + j, **kw)
            R.run(PUSH_E)                                       # open: the refresh stub does not build; build now
            R.log.clear()
            rv = R.run(BUILD_E)
            c = R.c
            t.check(R.names() == ['clear', 'finish'] and rv == 0 and R.kept, f'build row {j} {what}: {R.names()}')
            t.check(c.peek32(L) == nv and c.peek32(L + 4) == 0 and c.peek32(L + 8) == 0 and utf(c, L + 24) == r['title'],
                    f'build row {j}: header / title {utf(c, L + 24)!r}')
            attrs = [c.peek32(L + 0x118 + k * 0x10c + 4) for k in range(nv)]
            t.check(attrs == [0x5e if k == want else 100 for k in range(nv)], f'build row {j} {what}: ticks {attrs}')
            t.check(all(c.peek32(L + 0x118 + k * 0x10c) == STYLE for k in range(nv)), 'build: option style = item +0x10')
            peer = isinstance(what[0], tuple) and r['dbyte'] != 0xff
            t.check(('get%d' % j in [nm for nm, _ in R.log]) == (not peer), f'build row {j} {what}: getter only for OWN')


def grey_tests(img, sy, t):
    """the MK2 0x304 rule: attr per row for each condition, and the no-op push on a greyed row"""
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    rows, me = sy['rows'], sy['ME']
    SHOW_E, PUSH_E = u32(ME.POOL_SHOW), u32(ME.POOL_PUSH)
    rec = lambda p, s: ME.MEDIA_REC + p * ME.P_STRIDE + s * ME.M_STRIDE
    row8b = lambda p: ME.ROWS_BASE + p * 0x11c + 0x8b
    kindb = lambda c: CTX + ME.LINK_ITEM + (c.peek32(CTX + ME.LINK_TOP) + c.peek32(CTX + ME.LINK_TOP + 4)) * 0x14

    def side0(c, kind):                         # the LINK side: src at ctx[0x6970], cursor item top 2 + cursor 3
        c.poke32(CTX + 4, 0); c.poke32(CTX + ME.ST_ITEM, ITEM)
        c.poke32(CTX + ME.LINK_TOP, 2); c.poke32(CTX + ME.LINK_TOP + 4, 3)
        c.wb(kindb(c), kind)

    def peer(p, s, flag=1, bit=0x80):
        def f(c):
            c.poke32(ITEMDEV + 4, 1); c.poke32(ITEMDEV + 8, p); c.poke32(ITEM + 4, s)
            if p < 0x45 and s < 6:
                c.wb(rec(p, s) + ME.M_FLAG, flag)
            c.wb(row8b(p if p != OWN else 0), bit)
        return f
    CASES = [  # (what, setup, enabled)
        ('default (own USB, flag 1, bit 7)', lambda c: None, True),
        ('no source record (side item NULL; a device-like word at 0)',          # (the MK2 tests src itself: *0
         lambda c: (c.poke32(CTX + ME.ST_ITEM + 4, 0), c.poke32(0, ITEMDEV), c.poke32(4, 3)), False),  # is no record)
        ('no device (*src NULL)', lambda c: c.poke32(ITEM, 0), False),
        ('own row +0x8b bit 7 clear', lambda c: c.wb(ME.ROWS_BASE + 0x8b, 0x7f), False),
        ('media flag 0', lambda c: c.wb(rec(0, 3) + ME.M_FLAG, 0), False),
        ('media flag 2 (MK2 emulator: greyed)', lambda c: c.wb(rec(0, 3) + ME.M_FLAG, 2), False),
        ('slot 2 without flag', lambda c: c.poke32(ITEM + 4, 2), False),
        ('slot 2 with flag', lambda c: (c.poke32(ITEM + 4, 2), c.wb(rec(0, 2) + ME.M_FLAG, 1)), True),
        ('peer 2 USB ok', peer(2, 3), True),
        ('peer 2 USB flag 2', peer(2, 3, flag=2), False),
        ('peer 2 USB row bit clear', peer(2, 3, bit=0x40), False),
        ('peer 0x44 slot 5 ok', peer(0x44, 5), True),
        ('peer 0x45 = no media record (flag 1 planted there)',
         lambda c: (peer(0x45, 3)(c), c.wb(rec(0x45, 3) + ME.M_FLAG, 1)), False),
        ('slot 6 = no media record (flag 1 planted there)', lambda c: (peer(2, 6)(c), c.wb(rec(2, 6) + ME.M_FLAG, 1)), False),
        ('own number as the player: row 0, media record of p raw (1)',
         lambda c: (peer(OWN, 3)(c), c.wb(row8b(OWN), 0), c.wb(rec(0, 3) + ME.M_FLAG, 0)), True),
        ('own number: media record (1, 3) flag 0 -> grey (p not mapped there)',
         lambda c: (peer(OWN, 3, flag=0)(c), c.wb(rec(0, 3) + ME.M_FLAG, 1)), False),
        ('own number: row 0 bit clear -> grey (row of p0)',
         lambda c: (peer(OWN, 3)(c), c.wb(row8b(0), 0), c.wb(row8b(OWN), 0x80)), False),
        ('LINK side, cursor kind V', lambda c: side0(c, 0x56), False),
        ('LINK side, cursor kind W', lambda c: side0(c, 0x57), False),
        ('LINK side, cursor kind X', lambda c: side0(c, 0x58), True),
        ('LINK side, kind U', lambda c: side0(c, 0x55), True),
        ('own side 1, a V at the LINK item (not checked)', lambda c: (side0(c, 0x56), c.poke32(CTX + 4, 1),
                                                                     c.poke32(CTX + ME.ST_ITEM + 4, ITEM)), True),
    ]
    for what, setup, ok in CASES:
        R = Rig(img, sy)
        setup(R.c)
        R.run(SHOW_E, r14=L, r11=STYLE)
        c = R.c
        attrs = [c.peek32(L + 0x118 + (3 + j) * 0x10c + 4) for j in range(len(rows))]
        want = [1 if (ok or r['pkind'] == 0) else ME.ATTR_GREY for r in rows]
        t.check(attrs == want and R.kept and R.names() == ['show'], f'grey {what}: attrs {[hex(a) for a in attrs]}')
        for j, r in enumerate(rows):                  # the push on each row: greyed = nothing, else it opens
            R.log.clear(); R.c.poke32(SUB, 0); R.c.write(me + 2, 2, 0)
            R.c.wb(P3 + 0x78, 3 + j)
            w0 = len(R.c.writes)
            rv = R.run(PUSH_E)
            greyed = attrs[j] == ME.ATTR_GREY
            if greyed:
                ram = [w for w in R.c.writes[w0:] if not (0x0f000000 <= w[0] < 0x10000000)]
                t.check(R.names() == [] and rv == 0 and R.kept and not ram and R.c.read(me + 2, 2) == 0,
                        f'grey {what}: push row {j} no-op ({R.names()}, writes {ram})')
            else:
                t.check(R.names() == ['refresh'] and R.c.read(me + 2, 2) == r['sub'], f'grey {what}: push row {j} opens')


def dswrite_tests(img, sy, t):
    dsw = sy.get('ds_write')
    if not dsw:
        return
    LOCK, UNLOCK, SETFLG = DS.LOCK, DS.UNLOCK, DS.SETFLG

    def rig(p, s, v, ready, busy, magic=True):
        c = CPU(bytearray(img))
        log = []
        c.poke32(DS.OWN_TAB, OWN); c.poke32(DS.OWN_TAB + 0x98, 0); c.poke32(DS.OWN_TAB + 0x9c, OWN)
        c.poke32(DS.FLGID, 0x33)
        q = 0 if p == OWN else p
        for pp in {q, p}:
            for ss in (2, 3):
                c.poke32(DS.TABLE + 8 + pp * DS.P_STRIDE + ss * DS.S_STRIDE, 2 if ready else 1)
                if magic:
                    c.poke32(block(pp, ss), DS.MAGIC)
                c.wb(block(pp, ss) + 10, 0x55)
            c.wb(DS.ROWS + pp * DS.ROW_STRIDE + 0x8b, 0x80)
            c.wb(DS.ROWS + pp * DS.ROW_STRIDE + 0x6b, 0)
            c.poke32(DS.TABLE + 0xa0 + pp * DS.P_STRIDE + 3 * DS.S_STRIDE, 0x100)
        c.poke32(DS.REQ + 0x3c, 1 if busy == 1 else 0xff); c.poke32(DS.REQ, 1 if busy == 2 else 0)
        c.stubs[LOCK & 0x1fffffff] = lambda cc: (log.append(('lock',)), cc.r.__setitem__(0, 0x5a5a))
        c.stubs[UNLOCK & 0x1fffffff] = lambda cc: log.append(('unlock', cc.r[4]))
        c.stubs[SETFLG & 0x1fffffff] = lambda cc: (log.append(('setflg', cc.r[4], cc.r[5])), cc.r.__setitem__(0, 0))
        c.stubs[LOG & 0x1fffffff] = lambda cc: None
        c.r[15] = 0x0fff0000
        return c, log

    def ram(c):
        return [w for w in c.writes if not (0x0f000000 <= w[0] < 0x10000000)]
    n = 0
    # the stock setter's clamp {1, 2, 3}; the Colored Waveforms s05 patches its `cmp/eq #2` (0x08cfac96) to 4 (3Band)
    vals = (1, 3, 4) if struct.unpack_from('<H', img, 0x08cfac96 - B)[0] == 0x8804 else (1, 2, 3)
    for p in (0, OWN, 2, 3):
        for s in (2, 3):
            for v in vals:
                for ready in (0, 1):
                    for busy in (0, 1, 2):
                        a, la = rig(p, s, v, ready, busy)
                        a.call(ME.SETTER, (p, s, v), max_steps=200000)
                        b, lb = rig(p, s, v, ready, busy)
                        rv = b.call(dsw, (p, s, 10, v), max_steps=200000)
                        n += 1
                        t.check(sorted(set(ram(a))) == sorted(set(ram(b))) and la == lb,
                                f'ds_write vs FUN_08cfac26 p {p} s {s} v {v} ready {ready} busy {busy}:\n'
                                f'    stock {ram(a)} {la}\n    ours  {ram(b)} {lb}')
                        t.check(rv == (1 if ready else 0), f'ds_write r0 {rv} (ready {ready})')
    for p in (0, 2):
        b, lb = rig(p, 3, 2, 1, 0, magic=False)
        rv = b.call(dsw, (p, 3, 13, 2), max_steps=200000)
        t.check(rv == 0 and not ram(b) and lb == [], f'ds_write p {p}: block magic absent -> nothing written')
    for byte in (13, 10, 0x1f):
        b, lb = rig(2, 3, 2, 1, 0)
        b.call(dsw, (2, 3, byte, 9), max_steps=200000)
        t.check(b.rb(block(2, 3) + byte) == 9, f'ds_write byte {byte} lands in the block')
    return n


def run(img, sy, quiet=False):
    t = T(quiet)
    engine_tests(img, sy, t)
    if sy.get('grey'):
        grey_tests(img, sy, t)
    dswrite_tests(img, sy, t)
    return t


if __name__ == '__main__':
    img = open(sys.argv[1], 'rb').read()
    sy = json.load(open(sys.argv[2]))
    t = run(img, sy, '--quiet' in sys.argv)
    rows = ', '.join(r['label'] for r in sy['rows'])
    print(f"RESULT verify_myrows {os.path.basename(sys.argv[1])} [{rows}]{' + ds_write' if sy.get('ds_write') else ''}: "
          f"{t.total - t.fails}/{t.total} {'PASS' if not t.fails else 'FAIL'}")
    sys.exit(1 if t.fails else 0)
