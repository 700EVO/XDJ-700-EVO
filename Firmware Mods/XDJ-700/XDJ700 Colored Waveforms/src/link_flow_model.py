"""link_flow_model.py: the message order of the LINK colour fetch, as a model of the two tasks.

  MK2   the XDJ-1000MK2 1.45 (the authority): waveform task FUN_094e8874, DB task FUN_0929c0f8.  Per load of track K whose
        SOURCE media is set to colour c (1 BLUE / 3 RGB / 4 3Band):
          flag 1     0x4b3 (deck: colour flag 1)      -> 2004 (blue preview), PWV4            (FUN_092cb89e)
          flag 0x10  0x3ff (cues)                     -> 2b04
          flag 0x1000  length unknown -> later; >= 60 min -> no detail; cached(K, rgb) -> nothing;
                     rgb: 0x433 -> PWV5 (FUN_092cc320), null -> 'try blue' -> 0x432 -> 2904; else 0x432 -> 2904
        3-band (the MK2 has none; the CDJ-3000's views): a 3Band source asks PWV6 with the overview and
        PWV7 (then PWV5, then blue) for the detail, by the same messages.
        A colour change of the loaded track (own pick / its source): the MK2 sets flag 2 + 0x1000 for the deck key: the
        detail is asked again when its cache lacks that colour; a 3Band change also asks the overview (PWV6) again.
  700   the LINK_SEPMSG=1 build: flag 1 0x4b3 -> 2004 then ov_rel PWV4 (+ PWV6 for a 3Band source); 0x3ff -> 2b04;
        0x1000: the same exits, cc_wrap -> 0x433 (PWV5 / PWV7 + PWV5) unless held, then the stock mono cache: a cold
        cache asks 0x42f -> 2904 (the 700's PWV3 pipeline needs it; R3); wf_retrig on a colour change: 0x1000 (+ flag 1
        for 3Band on an RGB-fetched overview).
Asserted: per load the 700's requests without its 2904 equal the MK2's without its 2904, in the same order, and the 700's
2904 comes exactly when its mono cache is cold -- with one reported deviation (D1): the 700 keeps one track's detail colour
(the D group), the MK2 one per cached waveform, so a cached reload of another track (A -> B -> A) asks A's colour again; on a colour change the same requests (as a set: the two flags may be
served in either order).  The real code of each step runs on the interpreter in verify_link_sep.py (INTERP_SCENARIOS
drive cc_wrap and db_pre / h433 as two tasks sharing memory)."""
import struct

TAGNAME = {struct.unpack('<I', s.encode())[0]: s for s in ('PWV4', 'PWV5', 'PWV6', 'PWV7')}

# (serve tags, loads [(key word 0, id, colour)], expect [(tags the 0x433 asked, findtag {PWV5, PWV7})])
K, R1, R2 = 0x00010302, 0x1234, 0x2345
INTERP_SCENARIOS = [
    dict(name='fresh RGB', serve_tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'), loads=[(K, R1, 3)],
         expect=[(['PWV5'], {'PWV5': 'hit', 'PWV7': 'absent'})]),
    dict(name='fresh 3Band', serve_tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'), loads=[(K, R1, 4)],
         expect=[(['PWV7'], {'PWV5': 'absent', 'PWV7': 'hit'})]),
    dict(name='3Band source without PWV7', serve_tags=('PWV4', 'PWV5', 'PWV6'), loads=[(K, R1, 4)],
         expect=[(['PWV7', 'PWV5'], {'PWV5': 'hit', 'PWV7': 'absent'})]),
    dict(name='source without colour', serve_tags=(), loads=[(K, R1, 3)],
         expect=[(['PWV5'], {'PWV5': 'absent', 'PWV7': 'absent'})]),
    dict(name='same-track reload (held)', serve_tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'), loads=[(K, R1, 3), (K, R1, 3)],
         expect=[(['PWV5'], {'PWV5': 'hit', 'PWV7': 'absent'}), ([], {'PWV5': 'hit', 'PWV7': 'absent'})]),
    dict(name='A -> B -> A', serve_tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'), loads=[(K, R1, 3), (K, R2, 3), (K, R1, 3)],
         expect=[(['PWV5'], {'PWV5': 'hit', 'PWV7': 'absent'})] * 3),
    dict(name='RGB, then the colour 3Band (the retrigger rerun)', serve_tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'),
         loads=[(K, R1, 3), (K, R1, 4)],
         expect=[(['PWV5'], {'PWV5': 'hit', 'PWV7': 'absent'}), (['PWV7'], {'PWV5': 'absent', 'PWV7': 'hit'})]),
    dict(name='BLUE', serve_tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'), loads=[(K, R1, 1)],
         expect=[([], {'PWV5': 'absent', 'PWV7': 'absent'})]),
    dict(name='a 3Band reload of a failed PWV7 asks again', serve_tags=('PWV4', 'PWV5', 'PWV6'),
         loads=[(K, R1, 4), (K, R1, 4)],
         expect=[(['PWV7', 'PWV5'], {'PWV5': 'hit', 'PWV7': 'absent'})] * 2),
]


class Track:
    def __init__(self, key, tags=('PWV4', 'PWV5', 'PWV6', 'PWV7'), minutes=5, rb=True):
        self.key, self.tags, self.minutes, self.rb = key, set(tags), minutes, rb


# ------------------------------------------------------------------------------------------------ the MK2 (+ 3-band rule)
class MK2:
    def __init__(self):
        self.cache = {}                # key -> {'mono': bool, 'colour': mode or None}

    def detail(self, t, c, wire):
        if t.minutes is None or t.minutes >= 60 or not t.rb:
            return
        mode = c if c in (3, 4) else 1
        e = self.cache.setdefault(t.key, {'mono': False, 'colour': None})
        if mode == 1 and e['mono'] or mode != 1 and e['colour'] == mode:
            return
        got = None
        if mode == 4:
            wire.append('PWV7')
            got = 4 if 'PWV7' in t.tags else None
            if got is None:
                wire.append('PWV5')
                got = 3 if 'PWV5' in t.tags else None
        elif mode == 3:
            wire.append('PWV5')
            got = 3 if 'PWV5' in t.tags else None
        if got is None:                 # BLUE, or 'try blue'
            if not e['mono']:
                wire.append('2904')
            e['mono'] = True
        else:
            e['colour'] = mode

    def load(self, t, c):
        wire = ['2004', 'PWV4'] + (['PWV6'] if c == 4 else []) + ['2b04']
        self.detail(t, c, wire)
        return wire

    def cancelled(self, t, c):
        """(M4) a 0x1000 load while the cancel flag is set: FUN_094ea048(desc, colour) -- the
        colour-aware cache check, which builds the request on a hit -- then FUN_094ea050 (cancel) ends the load; on a miss
        FUN_094ea98a returns 0 at its own cancel test.  -> (wire, request built)"""
        mode = c if c in (3, 4) else 1
        e = self.cache.get(t.key, {'mono': False, 'colour': None})
        return [], bool(e['mono'] if mode == 1 else e['colour'] == mode)

    def change(self, t, c, ov_has6):
        wire = []
        if c == 4 and not ov_has6:
            wire += ['2004', 'PWV4', 'PWV6']
        self.detail(t, c, wire)
        return wire


# ------------------------------------------------------------------------------------------------ the 700
class X700:
    def __init__(self):
        self.mono = set()              # the stock waveform cache (FUN_08cfa48c)
        self.D = None                  # (key, mode, has5, has7)
        self.O = None                  # (key, mode)

    def cc_wrap(self, t, c, wire):
        if c not in (3, 4):
            return
        d = self.D
        if d and d[0] == t.key and d[1] == c and (d[2] if c == 3 else d[3]):
            return                     # held
        has7 = has5 = False
        if c == 4:
            wire.append('PWV7'); has7 = 'PWV7' in t.tags
            if not has7:
                wire.append('PWV5'); has5 = 'PWV5' in t.tags
        else:
            wire.append('PWV5'); has5 = 'PWV5' in t.tags
        self.D = (t.key, c, has5, has7)

    def w1000(self, t, c, wire):
        if t.minutes is None or t.minutes >= 60 or not t.rb:
            return
        self.cc_wrap(t, c, wire)
        if t.key not in self.mono:
            wire.append('2904')
            self.mono.add(t.key)

    def load(self, t, c):
        wire = ['2004', 'PWV4'] + (['PWV6'] if c == 4 else []) + ['2b04']
        self.O = (t.key, 4 if c == 4 else 1)
        self.w1000(t, c, wire)
        return wire

    def cancelled(self, t, c):
        """cc_wrap with the cancel flag set (M4): BLUE or held -> the stock cache check (builds on a mono hit), then the
        stock's cancel test ends the load; a colour mode not held -> no cache check (r0 = 0): nothing built"""
        if c in (3, 4):
            d = self.D
            held = bool(d and d[0] == t.key and d[1] == c and (d[2] if c == 3 else d[3]))
            if not held:
                return [], False
        return [], t.key in self.mono

    def change(self, t, c):
        wire = []
        if c == 4 and self.O == (t.key, 1):
            wire += ['2004', 'PWV4', 'PWV6']
            self.O = (t.key, 4)
        if c in (3, 4) and not (self.D and self.D[0] == t.key and self.D[1] == c):
            self.w1000(t, c, wire)
        return wire


def run_model():
    out, ok = [], True
    strip = lambda w: [x for x in w if x != '2904']
    A, Bt, L60, NC, N7 = (Track(1), Track(2), Track(3, minutes=61), Track(4, tags=()), Track(5, tags=('PWV4', 'PWV5', 'PWV6')))
    loads = [('fresh RGB', [(A, 3)]), ('fresh 3Band', [(A, 4)]), ('fresh BLUE', [(A, 1)]),
             ('source without colour (RGB)', [(NC, 3)]), ('3Band without PWV7', [(N7, 4)]),
             ('same-track reload', [(A, 3), (A, 3)]), ('A -> B -> A (RGB)', [(A, 3), (Bt, 3), (A, 3)]),
             ('A -> B -> A (3Band)', [(A, 4), (Bt, 4), (A, 4)]), ('>= 60 minutes', [(L60, 3)])]
    for name, seq in loads:
        mk, x = MK2(), X700()
        for t, c in seq:
            other = x.D is not None and x.D[0] != t.key
            wm, wx = mk.load(t, c), x.load(t, c)
            cold = wx.count('2904')
            good = strip(wm) == strip(wx) and cold <= 1
            dev = ''
            # the one deviation (D1): the 700 keeps ONE track's detail colour (the D group), the MK2 one per cached
            # waveform: a cached reload of another track (A -> B -> A) asks A's colour again, nothing else differs
            if not good and other and c in (3, 4) and cold == 0:
                extra = strip(wx)[len(strip(wm)):]
                if strip(wx)[:len(strip(wm))] == strip(wm) and extra in (['PWV5'], ['PWV7'], ['PWV7', 'PWV5']):
                    good, dev = True, f'  [D1: one colour slot -- the MK2 hits its cache, the 700 asks {extra} again]'
            ok &= good
            out.append(f"{'ok  ' if good else 'FAIL'} {name}: track {t.key} colour {c}: MK2 {wm} / 700 {wx}{dev}")
    for name, t, c0, cs in (('RGB -> 3Band', A, 3, [4]), ('3Band -> RGB', A, 4, [3]), ('RGB -> BLUE -> RGB', A, 3, [1, 3]),
                            ('RGB -> 3Band -> RGB -> 3Band', A, 3, [4, 3, 4])):
        mk, x = MK2(), X700()
        mk.load(t, c0); x.load(t, c0)
        has6 = c0 == 4
        for c in cs:
            wm, wx = mk.change(t, c, has6), x.change(t, c)
            has6 = has6 or c == 4
            good = sorted(strip(wm)) == sorted(strip(wx))
            ok &= good
            out.append(f"{'ok  ' if good else 'FAIL'} change {name}: -> {c}: MK2 {wm} / 700 {wx}")
    # (M4) a load cancelled (the stock 'ejecting' flag) after earlier loads: the request built
    # from a cache or not, the MK2's colour-aware check against the 700's (held = the D group, the D1 colour slot)
    for name, pre, (t, c), d1 in (('cancel, cold', [], (A, 3), False),
                                  ('cancel, BLUE cached, RGB wanted', [(A, 1)], (A, 3), False),
                                  ('cancel, BLUE cached, 3Band wanted', [(A, 1)], (A, 4), False),
                                  ('cancel, RGB held', [(A, 3)], (A, 3), False),
                                  ('cancel, BLUE wanted, BLUE cached', [(A, 1)], (A, 1), False),
                                  ('cancel, RGB held, 3Band wanted', [(A, 3)], (A, 4), False),
                                  ('cancel, A -> B -> A (RGB)', [(A, 3), (Bt, 3)], (A, 3), True)):
        mk, x = MK2(), X700()
        for tp, cp in pre:
            mk.load(tp, cp); x.load(tp, cp)
        (wm, bm), (wx, bx) = mk.cancelled(t, c), x.cancelled(t, c)
        good, dev = wm == wx and bm == bx, ''
        if not good and d1 and wm == wx and bm and not bx:
            good, dev = True, '  [D1: one colour slot -- the MK2 builds A from its colour cache; the 700 (A not held) builds nothing while ejecting]'
        ok &= good
        out.append(f"{'ok  ' if good else 'FAIL'} {name}: request built MK2 {bm} / 700 {bx}{dev}")
    return ok, out


if __name__ == '__main__':
    ok, out = run_model()
    print('\n'.join(out))
    print('RESULT:', 'OK' if ok else 'FAIL')
