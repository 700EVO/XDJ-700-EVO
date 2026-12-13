"""verify_tempo.py <stage out app> <stage in app> [--bp <syms with bp.VAR_BP>] [--final <final app>] [--final-only]
                 [--mutate] [--quick]
FINE TEMPO (build_tempo.py) on the SH-4 interpreter, the real patched FUN_08d49e68 in both modes of its switch (the byte
at VAR_BP, BPM WITH TWO DECIMALS: bit 0 clear = OFF, set = ON) against the input app (the stock handler) and the models,
and the byte rules.

  bytes      the output differs from the input only in the two rewritten range blocks of FUN_08d49e68 (fresh
             0x08d4a03a..0x08d4a089, recompute 0x08d4a3e6..0x08d4a433) and the 16 TBL bytes (TW_TEMPO_FINE=0: output =
             input); the clamp table, the coarse copy's `mov #50,r1`, the speed function FUN_08d37032 and the unsigned
             divide FUN_08e1c09c unchanged; TBL / q (0x0b6c4090) only read by the handler; each block's VAR_BP word =
             bp.VAR_BP (the stage was given it) or the placeholder (its own MUL[1] byte: the later stage fills it)
  blocks     each block decoded on its own: the MUL table {2, 5, 5, 50} 4-aligned (mova's target), the VAR_BP word after
             it (read by mov.l @(4,r0)), every branch to the clamp or inside the code, no PC-relative load / branch in a
             delay slot, the pool loads = &q / &FADER_TEMPO, the padding all nops; in the whole image only the stock
             branches to the block's first instruction lead into the blocks, no word points into them (the placeholder
             word aside)
  domain     (model, every centre word 0..0xFFFF, every range, both sides at the fader's extreme word): T = trunc(LIM *
             |d| / span) stays <= 32767 (32768 negative) - OFF = stock exactly - for every centre word but
             0x0301..0x0451 / 0xFBAE..0xFCFE (below 0x0300 / above 0xFCFF one divide gives 0, the other T <= 10120);
             the nested floor identity trunc(trunc(LIM X / s) / MUL) = trunc(TBL X / s)
             on 200000 random (X, s) and on every X for 64 spans
  block      each block alone (from its first instruction to the clamp) for every q -32768..32767, every range, VAR_BP 0
             and 1: OFF q - sign(q) (|q| mod MUL), ON 0 if |q| < MUL else q; FADER_TEMPO the only write; a range word
             > 3 writes nothing
  the handler in both modes (VAR_BP 0 = OFF, 1 = ON):
  recompute  every raw position 0x0200..0xFDFC in steps of 4, the four TEMPO RANGEs, centre words 0x7F00 / 0x8000 /
             0x8100 and odd ones: OFF tempo / coarse / speed = the input (stock) app's, and = the stock model; ON
             FADER_TEMPO = 0 if |q| < MUL[r] else clamp(q), q = trunc(LIM[r] * d / span) (the model), the zero region =
             stock's, monotonic, the sign of p - c, +-LIM at the ends, 0 <= |ON| - |OFF| < MUL, coarse = the input's,
             speed = FUN_08d37032(tempo)
  band edge  every position (step 1) within +-400 counts of the centre, recompute and fresh path (from above and below
             onto the same tracked word): ON the model, the stock zero region, the first value out of the band = +-MUL;
             OFF the input app's
  fresh      the fresh-report path (hysteresis 96 / 48): the tracked word; ON the model, OFF the input app's
  sweeps     A/D steps up and down with the hysteresis: ON every step outside the band changes the tempo; OFF every step
             = the input app on the same report sequence
  detent     the fader back at the centre word from above and below on every range and centre: FADER_TEMPO 0 in both
             modes; A/D noise around the centre: ON zero exactly where stock is, OFF = the input app's
  switch     the mode switched with the fader standing still (the recompute pass that runs while no report moves the
             fader): the next pass writes the new mode's tempo and speed from the same tracked words, and back
  values     VAR_BP 2 / 3 / 0x80 / 0xff / 0x100 / 0x101 / 0xfffffffe (BPM WITH TWO DECIMALS stores only 0 / 1): bit 0 of
             the low byte decides (quick recompute grid)
  range > 3  a range word outside 0..3, both modes: FADER_TEMPO not written: tempo / coarse / speed = the input app's
  reset      TEMPO RESET on, both modes: tempo 0 and speed 1.0 on both paths
  --bp       the VAR_BP the stage got (Tweaks) or the later stage writes (Combined): the suite runs on the output with
             both block words = bp.VAR_BP (a stage holding the placeholder: a copy with the words filled as build_bpm2
             --tempo fills them; the unfilled output is checked to give the fine steps); without --bp a scratch address
  --final    the final app's handler (0x08d49e68..0x08d4a6d2) and TBL = the stage output's but the two VAR_BP words =
             bp.VAR_BP, nothing reads q / TBL, the blocks decoded, and the quick suite on the final app itself
  --final-only  the byte rules, the --final checks and their quick suite only (the full suite already ran on the stage)
  --mutate   planted mutants (a TBL entry, a MUL byte, the band compare, the abs, the range guard, the table offset, the
             zero value, the store register, the switch inverted / on the wrong bit / reading the wrong word, the OFF
             division's divisor / loop end / sign / subtraction ...): each must fail
FUN_08d37032 (the speed word) uses the FPU, which the interpreter lacks: it is a stub computing trunc(2^20 * (1 + t /
10000)) in double precision, and its code is checked unchanged; the six stock functions of the range-change branch
(0x08d4a4e2..) are stubs returning 0 (the range word is held, so that branch does not run its range change)."""
import sys, os, struct, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU, EmuError

B = 0x08000000
FN, FN_END = 0x08d49e68, 0x08d4a6d2
TBL, LIM = 0x080b7d50, 0x080b7d60
LIMV = (600, 1000, 1600, 10000)
TBL_STOCK = (300, 200, 320, 200)
MUL = (2, 5, 5, 50)
FT, Q, COARSE, SPEED, RANGE, RANGE_OLD, RCHG, RESET, FRESH, FIRST = (0x0b6c4088, 0x0b6c4090, 0x0b6c4092, 0x0b6c408c,
                                                                     0x0b6c4014, 0x0b6c40b0, 0x0b6c4010, 0x0b6c4300,
                                                                     0x0b6c4110, 0x0e733d4c)
FILT_P, FILT_C, TRK_P, TRK_C = 0x0b6c4094, 0x0b6c4098, 0x0b6c40a8, 0x0b6c40ac
SPDFN, DIVFN = 0x08d37032, 0x08e1c09c
STUBS0 = (0x08d4dc5e, 0x08d4dc8c, 0x08d4dcea, 0x08d42e24, 0x08d42db0, 0x08cfc2a2)
CENTRES = (0x8000, 0x7f00, 0x8100, 0x7f3c, 0x80c4, 0x7e80, 0x8124)
SCRATCH_VAR = 0x0c3ff000                     # VAR_BP for a stage verified without --bp (outside every image)
BAD = (None, None, None, None)               # a run that raised (step limit, address error): fails every comparison

ok = True
ncases = 0


def chk(c, m):
    global ok
    print(('  ok   ' if c else '  FAIL ') + m)
    ok &= bool(c)
    return bool(c)


def s16(v):
    v &= 0xffff
    return v - 0x10000 if v & 0x8000 else v


def spd(t):
    return int(1048576.0 * (t / 10000.0) + 1048576.0) & 0xffffffff


def model(p, c, r, steps=LIMV, mul=None):
    """(tempo, q) as FUN_08d49e68 computes them (q before the band and the clamp; s16 stores). mul None: this stage ON
    (the 0.00 band |q| < MUL[r], then q itself); mul given: stock (tempo = q * mul[r])"""
    if p > c:
        q = (steps[r] * (p - c)) // (0xfcff - c)
    else:
        q = -((steps[r] * (c - p)) // (c - 0x300))
    q = s16(q)
    if mul is None:
        t = 0 if abs(q) < MUL[r] else q
    else:
        t = s16(q * mul[r])
    return max(-LIMV[r], min(LIMV[r], t)), q


def stock_t(p, c, r):
    return model(p, c, r, TBL_STOCK, MUL)[0]


def blk_model(q, r, on):
    """one block's FADER_TEMPO for q (s16) and range r: ON the band, OFF q rounded toward zero to a multiple of MUL"""
    m = MUL[r]
    if on:
        return s16(0 if abs(q) < m else q)
    return s16(q - (abs(q) % m) * (1 if q >= 0 else -1))


def mk(img):
    c = CPU(bytearray(img))

    def sp(c):
        c.r[0] = spd(s16(c.r[4]))
    c.stubs[SPDFN] = sp
    for s in STUBS0:
        c.stubs[s] = lambda c: c.r.__setitem__(0, 0)
    return c


def run(c, p, ctr, r, fresh=None, reset=0, ft=None, var=None, mode=None):
    """the recompute path (fresh None: tracked = (p, ctr), no fresh report) or the fresh path (fresh = the position
    filter's old value: the hysteresis moves it when p is >= 0x60 away); mode: the long at var (None: left as it is);
    returns tempo, q, coarse, speed (BAD when the run raised)"""
    if mode is not None:
        c.poke32(var, mode)
    c.poke32(RANGE, r); c.poke32(RANGE_OLD, r); c.poke32(RCHG, 0)
    c.wb(RESET, reset)
    c.wb(FIRST, 0)
    if ft is not None:
        c.write(FT, 2, ft)
    if fresh is None:
        c.wb(FRESH, 0); c.poke32(TRK_P, p); c.poke32(TRK_C, ctr)
    else:
        c.wb(FRESH, 1); c.poke32(FILT_P, fresh); c.poke32(FILT_C, ctr)
    c.r = [0] * 15 + [0x0fff0000]
    c.writes = []
    try:
        c.call(FN, (p, ctr), max_steps=5000)
    except EmuError:
        return BAD
    return s16(c.read(FT, 2)), s16(c.read(Q, 2)), s16(c.read(COARSE, 2)), c.peek32(SPEED)


def refs(img, lo, hi):
    out = []
    a = memoryview(img).cast('I') if len(img) % 4 == 0 else memoryview(img[:len(img) & ~3]).cast('I')
    for i, v in enumerate(a):
        if lo <= v & 0x1fffffff < hi:
            out.append(B + 4 * i)
    return out


_IMGS = {}


def rec_centre(job):
    """the recompute-path checks for one centre word and mode (a worker process: the images come from _IMGS)"""
    ctr, step, on = job
    var = _IMGS['var']
    co, ci = mk(_IMGS['out']), mk(_IMGS['in'])
    bad, n = [], 0
    first = []                                     # (range, side, |first value out of the band| on this grid)
    for r in range(4):
        prev = None
        ts = []
        for p in range(0x0200, 0xfe00, step):
            t, q, cs, s = run(co, p, ctr, r, var=var, mode=on)
            t0, q0, cs0, s0 = run(ci, p, ctr, r)
            n += 1
            st = stock_t(p, ctr, r)
            why = []
            if t is None:
                why.append('the run raised')
            elif not on:
                if (t, cs, s) != (t0, cs0, s0):
                    why.append(f'OFF tempo / coarse / speed {t} / {cs} / {s:#x} != input app {t0} / {cs0} / {s0:#x}')
            else:
                mt, mq = model(p, ctr, r)
                if (t, q) != (mt, mq):
                    why.append(f'tempo/q {t}/{q} != model {mt}/{mq}')
                if cs != cs0:
                    why.append(f'coarse {cs} != input {cs0}')
                if s != spd(t):
                    why.append(f'speed {s:#x} != FUN_08d37032({t}) {spd(t):#x}')
                if prev is not None and t < prev:
                    why.append(f'not monotonic ({prev} -> {t})')
                if (t == 0) != (t0 == 0):
                    why.append(f'zero region: tempo {t}, stock {t0}')
                if (p == ctr and t != 0) or (p > ctr and t < 0) or (p < ctr and t > 0):
                    why.append(f'sign / zero: p - c = {p - ctr}, tempo {t}')
                if (p <= 0x300 and t != -LIMV[r]) or (p >= 0xfcff and t != LIMV[r]) or abs(t) > LIMV[r]:
                    why.append(f'clamp: tempo {t} at {p:#x}')
                if not (0 <= abs(t) - abs(t0) < MUL[r]) or (t and t0 and (t > 0) != (t0 > 0)):
                    why.append(f'more than one stock step from the stock value ({t0} -> {t})')
            if t0 != st:
                why.append(f'input app tempo {t0} != stock model {st}')
            if why:
                bad.append((hex(p), hex(ctr), r, on, why))
            prev = t
            ts.append((p, t))
        if on:
            up = [t for p, t in ts if p > ctr and t]
            dn = [t for p, t in ts if p < ctr and t]
            first += [(r, '+', up[0] if up else None), (r, '-', dn[-1] if dn else None)]
    return n, bad, first


def emu_suite(out, inp, var, quick=False, quiet=False):
    """the interpreter checks in both modes; returns the number of failed cases (quiet: no output, for the mutants)"""
    global ncases
    co, ci = mk(out), mk(inp)
    step = 64 if quick else 4
    centres = CENTRES[:1] if quick else CENTRES
    _IMGS['out'], _IMGS['in'], _IMGS['var'] = out, inp, var
    nfail = 0
    # the recompute path, both modes
    jobs = [(c, step, on) for on in (0, 1) for c in centres]
    if len(jobs) > 2 and not quiet:
        import multiprocessing as mp
        with mp.get_context('fork').Pool(min(len(jobs), os.cpu_count() or 1)) as pool:
            res = pool.map(rec_centre, jobs)
    else:
        res = [rec_centre(j) for j in jobs]
    for on in (0, 1):
        n, bad, firsts = 0, [], []
        for (c_, s_, o_), (n_, b_, f_) in zip(jobs, res):
            if o_ == on:
                n += n_; bad += b_; firsts += f_
        ncases += 2 * n
        nfail += len(bad)
        if quiet:
            continue
        if not on:
            chk(not bad, f"OFF recompute path: {n} positions x 2 apps (0x0200..0xFDFC step {step}, ranges 0..3, centres "
                         f"{', '.join(hex(c) for c in centres)}): tempo, coarse 0x0b6c4092 and speed = the input "
                         f"(stock) app's, the stock model {bad[:3]}")
        else:
            chk(not bad, f"ON recompute path: {n} positions x 2 apps: tempo = 0 if |q| < MUL[r] else clamp(q), q = "
                         f"trunc(LIM[r] * d / span) unclamped, zero region = the stock app's, monotonic, 0 at the centre / "
                         f"sign of p - c, +-LIM at the ends, within one stock step of the stock value, coarse = the input "
                         f"app's, speed = FUN_08d37032(tempo) {bad[:3]}")
            fb_ = [f for f in firsts if f[2] is None or not MUL[f[0]] <= abs(f[2]) <= MUL[f[0]] + 1 or
                   (f[0] < 3 and abs(f[2]) != MUL[f[0]])]
            ex = {r: sorted(set(abs(f[2]) for f in firsts if f[0] == r and f[2])) for r in range(4)}
            if step == 4:
                chk(not fb_, f"ON: on that grid the first value out of the band is +-MUL: +-6 {ex[0]}, +-10 {ex[1]}, "
                             f"+-16 {ex[2]}, WIDE {ex[3]} x 0.01 % (WIDE: one 4-count step can be 1.25 fine steps) {fb_[:3]}")
            nfail += len(fb_)
    # the band edge, every position (step 1) within +-400 counts of the centre: ON the model, the stock zero region,
    # the first value out of the band exactly +-MUL; OFF the input app's; both paths
    for on in (0, 1):
        eb = []
        m = 0
        for ctr in (CENTRES[:1] + (0x7f3c,) if quick else CENTRES):
            for r in range(4):
                ts = []
                for p in range(ctr - 400, ctr + 401, 3 if quick else 1):
                    t, q, cs, s = run(co, p, ctr, r, var=var, mode=on)
                    t0, q0, cs0, s0 = run(ci, p, ctr, r)
                    m += 1
                    if t is None or (on and ((t, q) != model(p, ctr, r) or (t == 0) != (t0 == 0) or s != spd(t))) or \
                            (not on and (t, cs, s) != (t0, cs0, s0)):
                        eb.append((on, hex(p), hex(ctr), r, t, t0))
                    ts.append((p, t))
                    # the fresh path on the same tracked word (the report 48 counts further, from above / below)
                    for side in (1, -1):
                        tf, qf, csf, sf = run(co, p - side * 0x30, ctr, r, fresh=p + side * 0x30, var=var, mode=on)
                        tf0 = run(ci, p - side * 0x30, ctr, r, fresh=p + side * 0x30)[0]
                        m += 1
                        if (tf, sf) != (t, s) or (tf == 0) != (tf0 == 0) or co.peek32(TRK_P) != p or \
                                (not on and tf != tf0):
                            eb.append(('fresh', on, hex(p), hex(ctr), r, side, tf, t))
                if on and not quick:
                    up = [t for p, t in ts if t and t > 0]
                    dn = [t for p, t in ts if t and t < 0]
                    if not up or not dn or up[0] != MUL[r] or dn[-1] != -MUL[r]:
                        eb.append(('first', hex(ctr), r, up[:1], dn[-1:]))
        ncases += 2 * m
        nfail += len(eb)
        if not quiet:
            chk(not eb, f"{'ON' if on else 'OFF'} band edge: {m} runs x 2 apps (every position within +-400 counts of "
                        f"the centre, recompute path and fresh path from both sides on the same tracked word): " +
                        ("the model, zero exactly where stock is zero, the first value out of the band = +-MUL "
                         f"({MUL} x 0.01 %) on both sides " if on else "tempo / coarse / speed = the input app's ") +
                        f"{eb[:3]}")
    # per A/D step (64 codes) on the A/D grid around 0x8000: ON distinct values outside the band, OFF = the input app
    if not quiet:
        for r in range(4):
            vals = [run(co, p, 0x8000, r, var=var, mode=1)[0] for p in range(0x8000 - 64 * 40, 0x8000 + 64 * 41, 64)]
            offs = [run(co, p, 0x8000, r, var=var, mode=0)[0] for p in range(0x8000 - 64 * 40, 0x8000 + 64 * 41, 64)]
            vals0 = [run(ci, p, 0x8000, r)[0] for p in range(0x8000 - 64 * 40, 0x8000 + 64 * 41, 64)]
            ncases += 3 * len(vals)
            d = [b - a for a, b in zip(vals, vals[1:]) if a and b]          # the steps outside the band
            d0 = [b - a for a, b in zip(vals0, vals0[1:])]
            zb = sum(1 for v in vals if v == 0)
            good = None not in vals and all(x > 0 for x in d) and [v == 0 for v in vals] == [v == 0 for v in vals0] and \
                zb == sum(1 for v in vals0 if v == 0) and offs == vals0
            nfail += not good
            chk(good, f"range {r}: 81 A/D steps around 0x8000: OFF = stock on all 81 ({sum(1 for x in d0 if x)} of "
                      f"{len(d0)} steps change it, by {sorted(set(x for x in d0 if x))} x 0.01 %); ON 0.00 on the same "
                      f"{zb} positions as stock, every step outside the band changes the tempo (steps "
                      f"{min(d) if d else '-'}..{max(d) if d else '-'} x 0.01 %, mean {sum(d) / len(d) if d else 0:.2f})")
    # the fresh path: the hysteresis moves the tracked word to p -/+ 0x30, then the same model / the input app
    for on in (0, 1):
        fb = []
        m = 0
        for ctr in ((0x8000,) if quick else (0x8000, 0x7f00, 0x8100)):
            for r in range(4):
                for p in range(0x0200 + 0x60, 0xfe00 - 0x60, 64 if quick else 16):
                    for old, trk in ((p - 0x60, p - 0x30), (p + 0x60, p + 0x30)):
                        t, q, cs, s = run(co, p, ctr, r, fresh=old, var=var, mode=on)
                        t0, q0, cs0, s0 = run(ci, p, ctr, r, fresh=old)
                        m += 1
                        mt, mq = model(trk, ctr, r)
                        if t is None or co.peek32(TRK_P) != trk or cs != cs0 or t0 != stock_t(trk, ctr, r) or \
                                (on and (t, q, s) != (mt, mq, spd(mt))) or (not on and (t, s) != (t0, s0)):
                            fb.append((on, hex(p), hex(ctr), r, t, mt, t0, hex(co.peek32(TRK_P))))
        ncases += 2 * m
        nfail += len(fb)
        if not quiet:
            chk(not fb, f"{'ON' if on else 'OFF'} fresh path: {m} reports x 2 apps (filter moved by the hysteresis to "
                        f"p -/+ 0x30): " + ("tempo / q / speed = the model on the tracked word, coarse = the input "
                                             "app's " if on else "tempo / coarse / speed = the input app's ") + f"{fb[:3]}")
    # sweeps in A/D steps with the hysteresis (as the panel sends a moving fader): up from the centre, then down
    for on in (0, 1):
        sw = []
        for r in range(4):
            for ctr in ((0x8000,) if quick else (0x8000, 0x7f00)):
                run(co, ctr, ctr, r, var=var, mode=on)               # tracked = the centre
                run(ci, ctr, ctr, r)
                co.poke32(FILT_P, ctr); ci.poke32(FILT_P, ctr)
                seq = list(range(ctr + 64, ctr + 64 * 60, 64)) + list(range(ctr + 64 * 58, ctr - 64 * 60, -64))
                last = None
                for k, p in enumerate(seq):
                    t = run(co, p, ctr, r, fresh=co.peek32(FILT_P))[0]
                    t0 = run(ci, p, ctr, r, fresh=ci.peek32(FILT_P))[0]
                    ncases += 2
                    if t is None or (p == ctr and t != 0):
                        sw.append((r, hex(ctr), 'centre on the way down / raised', t))
                    if not on and t != t0:
                        sw.append(('OFF', r, hex(ctr), hex(p), t, t0))
                    # (ON: the hysteresis holds the first step after the start and the first two after the turn; the
                    # 0.00 band holds the steps around the centre, as stock)
                    if on and last is not None and k not in (0, 59, 60) and t == last and t != 0:
                        sw.append((r, hex(ctr), hex(p), t))
                    last = t
        nfail += len(sw)
        if not quiet:
            chk(not sw, f"{'ON' if on else 'OFF'} fader sweeps with the hysteresis, 4 ranges x 2 centres, 59 A/D steps "
                        f"up then 117 down: " + ("every A/D step changes the tempo (but the first after the start and "
                                                  "the first two after the turn, held by the 96-count hysteresis, and a "
                                                  "step inside the 0.00 band)" if on else
                                                  "every step = the input app on the same report sequence") +
                        f"; back at the centre on the way down: 0 {sw[:4]}")
    # the centre detent: the fader brought back to the centre word from above and from below (the hysteresis moves
    # the tracked word to 48 counts short of it): FADER_TEMPO 0 always; then A/D noise around the centre
    for on in (0, 1):
        db = []
        nd = 0
        for ctr in (CENTRES[:1] if quick else CENTRES):
            for r in range(4):
                for k in range(2, 61, 4 if quick else 1):
                    for side in (1, -1):
                        start = ctr + side * 64 * k
                        t, q, cs, s = run(co, ctr, ctr, r, fresh=start, var=var, mode=on)
                        t0 = run(ci, ctr, ctr, r, fresh=start)[0]
                        nd += 1
                        if t != 0 or t0 != 0 or co.peek32(TRK_P) != ctr + side * 0x30 or s != 1 << 20:
                            db.append((on, hex(ctr), r, side * k, t, t0, hex(co.peek32(TRK_P))))
                for j in range(-16, 17):
                    for side in (1, -1):
                        p = ctr + 4 * j
                        t = run(co, p, ctr, r, fresh=p + side * 0x60, var=var, mode=on)[0]
                        t0 = run(ci, p, ctr, r, fresh=p + side * 0x60)[0]
                        nd += 1
                        if t is None or (t == 0) != (t0 == 0) or (on and t != model(p + side * 0x30, ctr, r)[0]) or \
                                (not on and t != t0):
                            db.append((on, hex(ctr), r, 'noise', hex(p), side, t, t0))
        ncases += 2 * nd
        nfail += len(db)
        if not quiet:
            chk(not db, f"{'ON' if on else 'OFF'} centre detent: {nd} reports x 2 apps, the fader back at the centre "
                        f"word from above / below on every range (tracked word = centre -/+ 0x30): FADER_TEMPO 0 and "
                        f"speed 1.0 always, as stock; A/D noise +-64 counts around the centre: " +
                        ("zero exactly where stock is zero " if on else "= the input app's ") + f"{db[:3]}")
    # the switch with the fader standing still: a fresh report in one mode, then recompute passes (no report moves the
    # fader) in the other mode and back: each pass = that mode's value on the same tracked word
    xs = []
    nx = 0
    for ctr in ((0x8000,) if quick else (0x8000, 0x7f3c, 0x8124)):
        for r in range(4):
            for p in range(0x0400, 0xfc00, 0x1240 if quick else 0x2c4):
                for first in (0, 1):
                    trk = p - 0x30
                    t1 = run(co, p, ctr, r, fresh=p - 0x60, var=var, mode=first)[0]
                    seq = [first, 1 - first, first, 1 - first]
                    got = []
                    for md in seq:
                        co.poke32(var, md)
                        co.wb(FRESH, 0)
                        co.r = [0] * 15 + [0x0fff0000]
                        try:
                            co.call(FN, (p, ctr), max_steps=5000)
                            got.append((s16(co.read(FT, 2)), co.peek32(SPEED), co.peek32(TRK_P)))
                        except EmuError:
                            got.append(None)
                    nx += 1
                    want = [(model(trk, ctr, r)[0] if md else stock_t(trk, ctr, r)) for md in seq]
                    if t1 != want[0] or [g and g[0] for g in got] != want or \
                            any(g is None or g[1] != spd(w) or g[2] != trk for g, w in zip(got, want)):
                        xs.append((hex(ctr), r, hex(p), first, t1, got[:2], want[:2]))
    ncases += 5 * nx
    nfail += len(xs)
    if not quiet:
        chk(not xs, f"the switch with the fader still: {nx} cases (a fresh report, then four recompute passes alternating "
                    f"the mode, no report): each pass = that mode's tempo and speed on the same tracked word {xs[:2]}")
    # VAR_BP values other than 0 / 1 (BPM WITH TWO DECIMALS stores only 0 / 1): bit 0 of the low byte decides
    vb = []
    for v in (2, 3, 0x80, 0xff, 0x100, 0x101, 0xfffffffe):
        for r in range(4):
            for p in range(0x0200, 0xfe00, 0x3c4 if quick else 0x124):
                t = run(co, p, 0x8000, r, var=var, mode=v)[0]
                t1 = run(co, p, 0x8000, r, var=var, mode=v & 1)[0]
                ncases += 1
                if t is None or t != t1:
                    vb.append((hex(v), r, hex(p), t, t1))
    nfail += len(vb)
    if not quiet:
        chk(not vb, f"VAR_BP 2 / 3 / 0x80 / 0xff / 0x100 / 0x101 / 0xfffffffe: the mode of bit 0 (of the low byte) {vb[:3]}")
    # a range word outside 0..3: FADER_TEMPO not written (as stock): tempo / coarse / speed = the input app's
    xb = []
    for on in (0, 1):
        for r in (4, 5, 7, 0xffffffff, 0x80000000):
            for p in (0x0200, 0x7e00, 0x8000, 0x8240, 0xfdfc):
                for fresh in (None, p - 0x60, p + 0x60):
                    for ft in (4660, -3333, 0):
                        o = run(co, p, 0x8000, r, fresh=fresh, ft=ft, var=var, mode=on)
                        i = run(ci, p, 0x8000, r, fresh=fresh, ft=ft)
                        ncases += 2
                        if (o[0], o[2], o[3]) != (i[0], i[2], i[3]):
                            xb.append((on, hex(r), hex(p), fresh, ft, o, i))
    nfail += len(xb)
    if not quiet:
        chk(not xb, f"range word 4 / 5 / 7 / 0xffffffff / 0x80000000, both modes: FADER_TEMPO not written, tempo / "
                    f"coarse / speed = the input app's (450 cases) {xb[:2]}")
    # TEMPO RESET
    rb = []
    for on in (0, 1):
        for r in range(4):
            for p in (0x0200, 0x4000, 0x7f00, 0x8040, 0xc000, 0xfdfc):
                for fresh in (None, p - 0x60):
                    t, q, cs, s = run(co, p, 0x8000, r, fresh=fresh, reset=1, var=var, mode=on)
                    ncases += 1
                    if t != 0 or s != 1 << 20:
                        rb.append((on, r, hex(p), t, s))
    nfail += len(rb)
    if not quiet:
        chk(not rb, f"TEMPO RESET on, both modes: tempo 0 and speed 0x100000 on both paths (96 cases) {rb[:3]}")
    return nfail


# the two rewritten blocks: (first, clamp = end, range register, &q pool, &FT pool), and the stock branches to their
# first instruction (the only ones allowed into them)
BLK = ((0x08d4a03a, 0x08d4a08a, 2, 0x08d4a198, 0x08d4a1a4), (0x08d4a3e6, 0x08d4a434, 14, 0x08d4a4b0, 0x08d4a4b8))
ENTRY_FROM = {0x08d4a03a: {0x08d49fc4, 0x08d49fce, 0x08d4a02e}, 0x08d4a3e6: {0x08d4a374, 0x08d4a37e, 0x08d4a3da}}


def btarget(h, pc):
    """the target of a pc-relative branch halfword (bt / bf / bt/s / bf/s / bra / bsr), else None"""
    if h >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
        d = h & 0xff
        return pc + 4 + 2 * (d - 256 if d & 0x80 else d)
    if h >> 12 in (0xa, 0xb):
        d = h & 0xfff
        return pc + 4 + 2 * (d - 4096 if d & 0x800 else d)
    return None


def block_tab(img, lo, clamp):
    """the MUL table of a block: mova's target (None when the block has no mova)"""
    u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
    for pc in range(lo, clamp, 2):
        if u16(pc) >> 8 == 0xc7:
            return (pc & ~3) + 4 + 4 * (u16(pc) & 0xff)
    return None


def block_checks(img, name, words):
    """each rewritten block decoded on its own (independent of the builder's syms); words: the expected VAR_BP word of
    each block ('placeholder' = its own MUL[1] byte); returns the tables"""
    u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    tabs = []
    for (lo, clamp, rr, pq, pft), want in zip(BLK, words):
        why = []
        tab = block_tab(img, lo, clamp)
        if tab is None or tab % 4 or not lo < tab <= clamp - 8:
            chk(False, f"{name}: block {lo:#x}: no 4-aligned table inside it ({tab})")
            tabs.append(None)
            continue
        if lo == 0x08d4a03a and u16(lo) != 0x62c2:
            why.append('fresh block does not start with the stock range load mov.l @r12,r2')
        # the code ends with the last bra to the clamp and its delay slot; nops up to the table
        bras = [pc for pc in range(lo, tab, 2) if u16(pc) >> 12 == 0xa and btarget(u16(pc), pc) == clamp]
        end = bras[-1] + 4 if bras else None
        if end is None:
            why.append('no bra to the clamp')
            end = tab
        for pc in range(lo, end, 2):
            h = u16(pc)
            t = btarget(h, pc)
            if t is not None and not (t == clamp or lo <= t < end):
                why.append(f'branch {pc:#x} -> {t:#x} leaves the block but not to the clamp')
            if h >> 12 in (0xa, 0xb) or h >> 8 in (0x8d, 0x8f) or h == 0x000b or (h & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003):
                d = u16(pc + 2)
                if d >> 12 in (0x9, 0xd) or d >> 8 == 0xc7 or btarget(d, pc + 2) is not None:
                    why.append(f'delay slot {pc + 2:#x} holds a PC-relative load or a branch')
            if h >> 12 == 0xd:
                w = (pc & ~3) + 4 + 4 * (h & 0xff)
                if (w, u32(w)) not in ((pq, Q), (pft, FT)):
                    why.append(f'pool load {pc:#x} -> [{w:#x}] = {u32(w):#x}, not &q / &FADER_TEMPO')
            if h >> 12 == 0x9:
                why.append(f'mov.w @(disp,pc) at {pc:#x}')
        if any(u16(x) != 0x0009 for x in range(end, tab, 2)) or any(u16(x) != 0x0009 for x in range(tab + 8, clamp, 2)):
            why.append('the padding is not all nops')
        if [pc for pc in range(lo, end, 2) if u16(pc) >> 8 == 0xc7] != [pc for pc in range(lo, end, 2) if u16(pc) >> 8 == 0xc7][:1]:
            why.append('more than one mova')
        if not any(u16(pc) == (0x000c | rr << 4 | 4 << 8) for pc in range(lo, end, 2)):
            why.append(f'no mov.b @(r0,r{rr}),r4')
        if sum(1 for pc in range(lo, end, 2) if u16(pc) == 0x5501) != 1:
            why.append('not exactly one mov.l @(4,r0),r5 (the VAR_BP word)')
        if tuple(img[tab - B:tab - B + 4]) != MUL:
            why.append(f'MUL table at {tab:#x}: {tuple(img[tab - B:tab - B + 4])}')
        w = u32(tab + 4)
        exp = tab + 1 if want == 'placeholder' else want
        if w != exp:
            why.append(f'VAR_BP word {tab + 4:#x} = {w:#x}, not {exp:#x}')
        chk(not why, f"{name}: block {lo:#x}..{clamp - 1:#x} decoded: code {lo:#x}..{end - 1:#x}, branches to the clamp "
                     f"{clamp:#x} or inside, no PC-relative load / branch in a delay slot, pool loads = &q / "
                     f"&FADER_TEMPO, MUL {MUL} 4-aligned at {tab:#x} (= mova's target), the VAR_BP word {tab + 4:#x} = "
                     f"{exp:#x}{' (placeholder: its MUL[1] byte)' if want == 'placeholder' else ''}, padding nops {why[:3]}")
        tabs.append(tab)
    # the whole image: only the stock branches to the first instruction lead into the blocks, no word points into them
    hw = memoryview(img[:len(img) & ~1]).cast('H')
    into = []
    for i, h in enumerate(hw):
        if h >> 8 in (0x89, 0x8b, 0x8d, 0x8f) or h >> 12 in (0xa, 0xb):
            pc = B + 2 * i
            t = btarget(h, pc)
            for lo, clamp, rr, pq, pft in BLK:
                if lo <= t < clamp and not lo <= pc < clamp and not (t == lo and pc in ENTRY_FROM[lo]):
                    into.append((hex(pc), hex(t)))
    allowed = {tab + 4 for tab, want in zip(tabs, words) if tab is not None and want == 'placeholder'}
    words_ = [hex(B + 2 * i) for i in range(len(hw) - 1)
              if any(lo <= ((hw[i] | hw[i + 1] << 16) & 0x1fffffff) < clamp for lo, clamp, rr, pq, pft in BLK)
              and B + 2 * i not in allowed]
    src = sorted(hex(x) for v in ENTRY_FROM.values() for x in v)
    chk(not into and not words_, f"{name}: in the whole image only the stock branches {src} lead into the blocks (to "
        f"their first instruction), no word points into them{' (the placeholder words aside)' if allowed else ''} "
        f"{into[:4]} {words_[:4]}")
    return tabs


def blk_job(job):
    """one block alone over a q list for one range and mode (a worker process): the failing cases"""
    bi, r, on, qs = job
    lo, clamp, rr, pq, pft = BLK[bi]
    var = _IMGS['var']
    c = CPU(bytearray(_IMGS['out']))
    bad = []
    for q in qs:
        c.poke32(var, on)
        c.write(Q, 2, q & 0xffff)
        c.write(FT, 2, 0x5a5a)
        c.poke32(RANGE, r)
        c.r = [0x13579bdf ^ (0x01010101 * i) for i in range(15)] + [0x0fff0000]
        c.r[12] = RANGE
        c.r[rr] = r
        c.writes = []
        try:
            c.call(lo, (), max_steps=400, pr=clamp)
        except EmuError as e:
            bad.append((bi, r, on, q, str(e)[:40]))
            continue
        t = s16(c.read(FT, 2))
        if t != blk_model(q, r, on) or c.writes != [(FT & 0x1fffffff, 2, t & 0xffff)] or c.r[rr] != r:
            bad.append((bi, r, on, q, t, blk_model(q, r, on), c.writes[:2]))
    return bad


def block_suite(out, var, quick=False, quiet=False):
    """each block alone for every q (quick: a spread of q incl. the extremes), ranges 0..3, both modes; and a range
    word > 3 (no FADER_TEMPO write)"""
    global ncases
    _IMGS['out'], _IMGS['var'] = out, var
    if quick:
        qs = sorted(set(list(range(-32768, 32768, 37)) + [-32768, -32767, 32767, 0, 1, -1] +
                        [s * (m * k + d) for m in MUL for k in (1, 2, 199, 200, 201, 320, 600, 655) for d in (-1, 0, 1)
                         for s in (1, -1) if abs(m * k + d) <= 32767]))
    else:
        qs = list(range(-32768, 32768))
    jobs = [(bi, r, on, qs[k::4]) for bi in (0, 1) for r in range(4) for on in (0, 1) for k in range(4)]
    if not quiet:
        import multiprocessing as mp
        with mp.get_context('fork').Pool(os.cpu_count() or 1) as pool:
            res = pool.map(blk_job, jobs)
    else:
        res = [blk_job(j) for j in jobs]
    bad = [b for r_ in res for b in r_]
    ncases += 16 * len(qs)
    # a range word > 3: the guard sends it to the clamp without a write
    gx = []
    c = CPU(bytearray(out))
    for bi, (lo, clamp, rr, pq, pft) in enumerate(BLK):
        for r in (4, 5, 0x7fffffff, 0x80000000, 0xffffffff):
            for on in (0, 1):
                c.poke32(var, on)
                c.poke32(RANGE, r)
                c.write(FT, 2, 0x5a5a)
                c.r = [0] * 15 + [0x0fff0000]
                c.r[12] = RANGE
                c.r[rr] = r
                c.writes = []
                try:
                    c.call(lo, (), max_steps=400, pr=clamp)
                    if c.writes or c.read(FT, 2) != 0x5a5a:
                        gx.append((bi, hex(r), on, c.writes[:2]))
                except EmuError as e:
                    gx.append((bi, hex(r), on, str(e)[:40]))
    if not quiet:
        chk(not bad, f"each block alone, {len(qs)} q values{' (a spread incl. the extremes)' if quick else ' (every s16)'} "
                     f"x 4 ranges x 2 modes x 2 blocks: OFF FADER_TEMPO = q - sign(q) (|q| mod MUL), ON 0 if |q| < MUL "
                     f"else q; reads q / MUL / VAR_BP, writes FADER_TEMPO only, the range register kept {bad[:3]}")
        chk(not gx, f"each block alone, range word 4 / 5 / 0x7fffffff / 0x80000000 / 0xffffffff, both modes: no write "
                    f"(straight to the clamp) {gx[:2]}")
    return len(bad) + len(gx)


def domain_checks():
    """the OFF = stock argument on the model: the domain of centre words where T fits the 16-bit store for every fader
    word, and the nested floor identity"""
    bad = set()
    out_ok, out_max = True, 0                               # centre words below 0x0300 / above 0xFCFF
    for c in range(0x10000):
        for L in LIMV:
            span = (c - 0x300) & 0xffffffff                 # p <= c: X = c - p <= c (p = 0)
            t_lo = (L * c) // span if span else None
            if span and t_lo > 32768:
                bad.add(c)
            span = (0xfcff - c) & 0xffffffff                # p > c: X = p - c <= 0xffff - c
            t_hi = (L * (0xffff - c)) // span if span and c < 0xffff else None
            if t_hi is not None and t_hi > 32767:
                bad.add(c)
            if c < 0x300 or c > 0xfcff:                     # one span wraps: that divide gives 0, the other stays small
                zero, other = (t_lo, t_hi) if c < 0x300 else (t_hi, t_lo)
                out_ok &= zero in (0, None) and (other is None or other <= 32767)
                out_max = max(out_max, other or 0)
    lo_ = sorted(c for c in bad if c < 0x8000)
    hi_ = sorted(c for c in bad if c >= 0x8000)
    chk(lo_ == list(range(0x0301, 0x0452)) and hi_ == list(range(0xfbae, 0xfcff)),
        f"domain: for every fader word 0..0xFFFF and range, T = trunc(LIM * |d| / span) fits the 16-bit store (OFF = stock "
        f"exactly) for every centre word but {lo_[0]:#06x}..{lo_[-1]:#06x} / {hi_[0]:#06x}..{hi_[-1]:#06x} "
        f"(1.2 to 1.7 % from either end of the A/D scale)")
    chk(out_ok and out_max <= 10120,
        f"domain: centre words below 0x0300 / above 0xFCFF: one of the two divides gives 0 (its span wraps), the other "
        f"stays at T <= {out_max} on every range")
    # the identity, and OFF on the model = the stock model for every fader word at 64 centre words in the domain
    rnd = random.Random(7)
    nb = 0
    for i in range(200000):
        X, s, r = rnd.randrange(0x10000), rnd.randrange(1, 0x10000), rnd.randrange(4)
        nb += ((LIMV[r] * X) // s) // MUL[r] != (TBL_STOCK[r] * X) // s
    for s in [rnd.randrange(1, 0x10000) for _ in range(60)] + [1, 0x7c00, 0x7cff, 0xfcff - 0x0452]:
        for r in range(4):
            nb += sum(((LIMV[r] * X) // s) // MUL[r] != (TBL_STOCK[r] * X) // s for X in range(0x10000))
    mb = 0
    for c in [0x0452, 0xfbad] + [rnd.randrange(0x0452, 0xfbae) for _ in range(62)]:
        for r in range(4):
            for p in range(0, 0x10000, 4):
                t = model(p, c, r, mul=None)                # (ON model only for its q)
                q = t[1]
                off = max(-LIMV[r], min(LIMV[r], blk_model(q, r, 0)))
                mb += off != stock_t(p, c, r)
    chk(nb == 0 and mb == 0, f"domain: trunc(trunc(LIM X / s) / MUL) = trunc(TBL X / s) on 200000 random (X, s, range) "
        f"and on every X for 64 spans x 4 ranges; the OFF block on the model = the stock model for every fader word (step "
        f"4) at 64 centre words in the domain (incl. 0x0452 / 0xFBAD) x 4 ranges ({nb} / {mb} differ)")
    return nb + mb


def find_line(sy, name, text, k=0):
    """the address of the k-th listing line `text` of block `name` (build syms)"""
    hits = [pc for pc, h, line in sy['BLOCKS'][name]['listing'] if line.split(';')[0].strip() == text]
    return hits[k]


def mut_run(i):
    """one planted mutant (a worker process): the number of failing cases of the quick suites"""
    out, inp, var, muts = _IMGS['muts']
    m = bytearray(out)
    for a, b in muts[i][1]:
        m[a - B:a - B + len(b)] = b
    m = bytes(m)
    n = emu_suite(m, inp, var, quick=True, quiet=True)
    _IMGS['out'], _IMGS['var'] = m, var
    return n + block_suite(m, var, quick=True, quiet=True)


def main():
    args = [a for a in sys.argv[1:]]
    opt = {}
    for k in ('--final', '--bp'):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            del args[i:i + 2]
    args = [a for a in args if not a.startswith('--')]
    out = open(args[0], 'rb').read()
    inp = open(args[1], 'rb').read()
    final = open(opt['--final'], 'rb').read() if '--final' in opt else None
    sy = json.load(open(args[0] + '.syms.json'))
    bpv = json.load(open(opt['--bp']))['bp']['VAR_BP'] if '--bp' in opt else None
    print(f"verify_tempo: {os.path.basename(args[0])} (input {os.path.basename(args[1])}), FINE {sy['FINE']}, VAR_BP "
          f"{'%#x' % sy['VAR_BP'] if sy.get('VAR_BP') else 'placeholder'}" + (f", --bp {bpv:#x}" if bpv else ''))
    if not sy['FINE']:
        chk(out == inp, "TW_TEMPO_FINE=0: the output is the input byte for byte")
        if final:
            chk(final[FN - B:FN_END - B] == inp[FN - B:FN_END - B] and final[TBL - B:TBL - B + 16] == inp[TBL - B:TBL - B + 16],
                "final app: the handler and TBL = the input's (stock)")
        print(f"RESULT: {'OK' if ok else 'FAIL'}")
        return 0 if ok else 1
    stage_var = sy.get('VAR_BP')
    if stage_var is not None and bpv is not None:
        chk(stage_var == bpv, f"the stage's VAR_BP {stage_var:#x} = --bp's bp.VAR_BP {bpv:#x}")
    edits = {a: (old, new) for a, old, new, what in sy['EDITS']}
    chk(len(out) == len(inp), f"same length ({len(out)} bytes)")
    diff = [i for i in range(len(inp)) if inp[i] != out[i]]
    allowed = set()
    for a in edits:
        allowed |= {a - B, a - B + 1}
    allowed |= set(range(TBL - B, TBL - B + 16))
    chk(sorted(edits) == [lo + 2 * i for lo, clamp, rr, pq, pft in BLK for i in range((clamp - lo) // 2)],
        "the stage's edits are exactly the two blocks 0x08d4a03a..0x08d4a089 and 0x08d4a3e6..0x08d4a433 (79 halfwords)")
    chk(all(i in allowed for i in diff), f"{len(diff)} changed bytes, all in the two range blocks and TBL "
        f"{[hex(B + i) for i in diff if i not in allowed][:6]}")
    u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
    u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
    chk(all(u16(inp, a) == old and u16(out, a) == new for a, (old, new) in edits.items()),
        "each block halfword: the stock instruction in the input, the stage's in the output")
    chk([u16(inp, a) for a in (0x08d4a03a, 0x08d4a03c, 0x08d4a088, 0x08d4a3e6, 0x08d4a3e8, 0x08d4a432)] ==
        [0x62c2, 0x2228, 0x27c1, 0x2ee8, 0x8908, 0x2471], "the input holds the stock range dispatch at both blocks")
    pools = sy['BP_POOL']
    words_out = [stage_var] * 2 if stage_var is not None else ['placeholder'] * 2
    tabs = block_checks(out, 'output', words_out)
    chk(pools == [t + 4 for t in tabs if t] and sy['BP_PLACEHOLDER'] == [t + 1 for t in tabs if t],
        f"syms BP_POOL {[hex(x) for x in pools]} / BP_PLACEHOLDER = the decoded tables' + 4 / + 1")
    if stage_var is None:
        chk(all(all(out[w - B + i] != inp[w - B + i] for i in range(4)) for w in pools),
            "the placeholder words differ from the stock code in all 4 bytes (the later writer changes only this stage's "
            "bytes)")
    chk(struct.unpack_from('<4I', inp, TBL - B) == TBL_STOCK and struct.unpack_from('<4I', out, TBL - B) == LIMV,
        "TBL 0x080b7d50: {300, 200, 320, 200} -> {600, 1000, 1600, 10000} (= the clamp table)")
    chk(struct.unpack_from('<4h', out, LIM - B) == LIMV, "the clamp table 0x080b7d60 unchanged {600, 1000, 1600, 10000}")
    chk(all(out[a - B:a - B + n] == inp[a - B:a - B + n] for a, n in ((SPDFN, 0x60), (DIVFN, 0x40))),
        "FUN_08d37032 (speed word) and FUN_08e1c09c (unsigned divide) unchanged")
    chk(all(u16(out, a) == 0xe132 for a in (0x08d49faa, 0x08d4a020, 0x08d4a360, 0x08d4a3ca)),
        "the coarse copy's four `mov #50,r1` kept")
    for name, img in (('output', out),) + ((('final app', final),) if final else ()):
        rq = refs(img, Q, Q + 2)
        rt = refs(img, TBL, TBL + 16)
        chk(sorted(rq) == [0x08d4a198, 0x08d4a4b0] and sorted(rt) == [0x08d4a18c, 0x08d4a4a4],
            f"{name}: q 0x0b6c4090 and TBL only in the handler's pool words (q {[hex(x) for x in rq]}, TBL "
            f"{[hex(x) for x in rt]})")
    # the image the suite runs on: the output with VAR_BP in both words (the stage's own, --bp's as the later stage
    # writes it, or a scratch address)
    var = stage_var if stage_var is not None else (bpv if bpv is not None else SCRATCH_VAR)
    suite_img = bytearray(out)
    if stage_var is None:
        for w in pools:
            struct.pack_into('<I', suite_img, w - B, var)
    suite_img = bytes(suite_img)
    if final:
        fw = bpv if bpv is not None else stage_var
        same = final[FN - B:FN_END - B] == suite_img[FN - B:FN_END - B] if fw == var else False
        chk(fw is not None and same and final[TBL - B:TBL - B + 16] == out[TBL - B:TBL - B + 16] and
            final[LIM - B:LIM - B + 8] == out[LIM - B:LIM - B + 8] and all(u32(final, w) == fw for w in pools),
            f"final app: FUN_08d49e68 (0x08d49e68..0x08d4a6d2), TBL and the clamp table = this stage's output, both VAR_BP "
            f"words {[hex(w) for w in pools]} = bp.VAR_BP {fw if fw is None else hex(fw)}")
        block_checks(final, 'final app', [fw] * 2)
    if '--final-only' not in sys.argv:
        domain_checks()
        if stage_var is None:
            # the unfilled output (no later stage): the placeholder byte (5) selects the fine steps
            co, ci = mk(out), mk(inp)
            pb = []
            for r in range(4):
                for p in range(0x0200, 0xfe00, 0x124):
                    t = run(co, p, 0x8000, r)[0]
                    if t != model(p, 0x8000, r)[0]:
                        pb.append((r, hex(p), t))
            chk(not pb, f"the output as built (placeholder words, no later stage): the fine steps (ON model) {pb[:3]}")
        block_suite(suite_img, var, quick='--quick' in sys.argv)
        emu_suite(suite_img, inp, var, quick='--quick' in sys.argv)
    if final:
        # the final app itself (its own VAR_BP words), both modes, against the stage input (the stock handler)
        nf = emu_suite(final, inp, bpv if bpv is not None else stage_var, quick=True, quiet=True)
        _IMGS['out'], _IMGS['var'] = final, bpv if bpv is not None else stage_var
        nf += block_suite(final, bpv if bpv is not None else stage_var, quick=True, quiet=True)
        chk(nf == 0, f"final app: the quick suites (both modes: recompute / band edge / fresh / sweeps / detent / switch "
                     f"/ VAR_BP values / range > 3 / reset, each block alone) on its own handler: {nf} failing cases")
    if '--mutate' in sys.argv:
        F, R = 0x08d4a03a, 0x08d4a3e6                                      # the fresh / recompute block
        P = lambda v: struct.pack('<H', v)
        fl = lambda n, t, k=0: find_line(sy, n, t, k)
        tf, tr = tabs
        muts = [('TBL[1] back to 200', [(TBL + 4, struct.pack('<I', 200))]),
                ('TBL[3] back to 200', [(TBL + 12, struct.pack('<I', 200))]),
                ('clamp table range 0 -> 601', [(LIM, struct.pack('<h', 601))]),
                ('fresh MUL byte range 1: 5 -> 4', [(tf + 1, b'\x04')]),
                ('recompute MUL byte range 3: 50 -> 49', [(tr + 3, b'\x31')]),
                ('recompute MUL byte range 0: 2 -> 3', [(tr, b'\x03')]),
                ('fresh band compare cmp/gt for cmp/ge', [(fl('fresh', 'cmp/ge r4,r7'), P(0x3747))]),
                ('recompute band compare cmp/gt for cmp/ge', [(fl('recompute', 'cmp/ge r4,r7'), P(0x3747))]),
                ('fresh abs: neg missing', [(fl('fresh', 'neg r7,r7'), P(0x0009))]),
                ('recompute abs: neg missing', [(fl('recompute', 'neg r7,r7'), P(0x0009))]),
                ('fresh range guard gone (range > 3 writes FADER_TEMPO)', [(F + 6, P(0x0009))]),
                ('recompute range guard cmp/hs (range 3 not written)', [(R + 2, P(0x3e12))]),
                ('fresh table offset -4 (mova)', [(fl('fresh', 'mova TAB,r0'), P(u16(out, fl('fresh', 'mova TAB,r0')) - 1))]),
                ('recompute table offset +4 (mova)', [(fl('recompute', 'mova TAB,r0'),
                                                       P(u16(out, fl('recompute', 'mova TAB,r0')) + 1))]),
                ('fresh zero value 1', [(fl('fresh', 'mov #0,r6'), P(0xe601))]),
                ('recompute stores |q| (mov.w r7,@r1)', [(fl('recompute', 'mov.w r6,@r1'), P(0x2171))]),
                ('fresh MUL indexed by r1, not the range', [(fl('fresh', 'mov.b @(r0,r2),r4'), P(0x041c))]),
                ('recompute block back to stock', [(R, inp[R - B:0x08d4a434 - B])]),
                # the switch
                ('fresh switch inverted (bf for bt)', [(fl('fresh', 'bt L_on'), P(u16(out, fl('fresh', 'bt L_on')) ^ 0x0200))]),
                ('recompute switch inverted (bf for bt)', [(fl('recompute', 'bt L_on'),
                                                            P(u16(out, fl('recompute', 'bt L_on')) ^ 0x0200))]),
                ('fresh switch on bit 31 (shll for shlr)', [(fl('fresh', 'shlr r5'), P(0x4500))]),
                ('recompute switch on r5 > 0 (cmp/pl for shlr: VAR_BP 2 = ON)', [(fl('recompute', 'shlr r5'), P(0x4515))]),
                ('fresh VAR_BP word + 4 (the next word)', [(tf + 4, struct.pack('<I', var + 4))]),
                ('recompute VAR_BP word -> the MUL table (always ON)', [(tr + 4, struct.pack('<I', tr + 1))]),
                ('recompute VAR_BP word -> MUL[0] (always OFF)', [(tr + 4, struct.pack('<I', tr))]),
                # the OFF division
                ('fresh OFF divisor MUL << 8 (shll8 for shll16)', [(fl('fresh', 'shll16 r5'), P(0x4518))]),
                ('recompute OFF divisor MUL << 2 (shll2 for shll16)', [(fl('recompute', 'shll16 r5'), P(0x4508))]),
                ('fresh OFF loop ends before the divisor MUL (cmp/hi)', [(fl('fresh', 'cmp/hs r4,r5'), P(0x3546))]),
                ('recompute OFF subtract test cmp/hi (|q| = k * MUL kept)', [(fl('recompute', 'cmp/hs r5,r7'), P(0x3756))]),
                ('fresh OFF sign: remainder not negated', [(fl('fresh', 'neg r7,r7', 1), P(0x0009))]),
                ('recompute OFF add for sub', [(fl('recompute', 'sub r7,r6'), P(0x367c))]),
                ('fresh OFF sign test on |q| (cmp/pz r7)', [(fl('fresh', 'cmp/pz r6'), P(0x4711))]),
                ('recompute OFF stores q unrounded (no subtract)', [(fl('recompute', 'sub r7,r6'), P(0x0009))])]
        _IMGS['muts'] = (suite_img, inp, var, muts)
        import multiprocessing as mp
        with mp.get_context('fork').Pool(min(len(muts), os.cpu_count() or 1)) as pool:
            res = pool.map(mut_run, range(len(muts)))
        caught = 0
        for (name, ws), nb in zip(muts, res):
            caught += nb > 0
            print(f"  mutant {name}: {nb} failing cases")
        chk(caught == len(muts), f"mutants: {caught}/{len(muts)} caught")
    print(f"{ncases} interpreter runs")
    print(f"RESULT: {'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
