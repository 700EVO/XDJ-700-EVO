"""hc4_retired.py: which of this stage's stock-DSP code the DSP mod's stage 20 removed from an app.

The 8 Hot Cue Preload builds (Combined dsp / dspcpu, route B) run this stage's interpreter tests on their final app
(Combined make.sh build_dsp).  There the DSP mod's own8.retire_hc4 (stage 20) folds hc4's VAR_P8 / SLOT* gates to their P8
branch and zero-fills the stock-DSP code behind them: rec_pump's refused tail, rec_send's rs_stock and rs_gate's &7 clamp,
the stub's &7 clamp, ui_wrapper's LRU seed and ui_notauto's SLOTCUE stores.  A case that pokes VAR_P8 = 0 into one of
those, or checks the slot-cache seed, then has no code left to run, so the tests skip it (and count it) - only when:
  * the app's own symbols (<app>.syms.json, key 'retired': transplant.py writes it, stages 21..24 inherit it) list a fold
    at the gate site and one zero-filled hc4 range covering the code behind it, and
  * that code's bytes are all zero in the app and the gate site no longer holds the stage's mov.l of its pool word.
Anything else (the full / no8hc / flac builds, stage 2's own output, an app without those symbols) runs every case.
This module changes no build bytes; nothing here reads the environment."""
import json, os, struct

B = 0x08000000


class Retired:
    def __init__(self, app_path, app):
        self.app = app
        self.skipped = 0
        p = app_path + '.syms.json'
        r = {}
        if os.path.isfile(p):
            r = json.load(open(p)).get('retired') or {}
        self.ranges = [tuple(x) for x in r.get('hc4', [])]
        self.folds = {s: n for s, n in r.get('folds', [])}

    def gone(self, gate, lo, hi):
        """True when the gate at `gate` is a listed fold (no mov.l @(disp,pc) there any more) and [lo, hi) lies in one
        listed zero-filled range and is all zero in the app"""
        if gate not in self.folds or lo >= hi or len(self.app[gate - B:gate - B + 2]) != 2:
            return False
        op = struct.unpack_from('<H', self.app, gate - B)[0]
        return (op >> 12 != 0xd and any(a <= lo and hi <= b for a, b in self.ranges)
                and not any(self.app[lo - B:hi - B]))

    def skip(self, n=1):
        self.skipped += n
        return True

    def note(self, what):
        return '' if not self.skipped else ' (%d %s skipped: retired on this app by the DSP mod\'s stage 20, audit T5-16c)' % (
            self.skipped, what)
