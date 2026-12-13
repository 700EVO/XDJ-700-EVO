# FINE TEMPO - findings (Tweaks stage 17, Combined stage 15j)

All addresses are the stock XDJ-700 v1.15 MAIN app (little-endian SH-4, loaded at 0x08000000).

## 1. From the fader to the tempo

1. **Panel (M16C, not changed).** The tempo fader and its centre reference are two A/D inputs (10-bit). The panel keeps a
   16-sample running sum of each and sends `sum << 2` in every report: bytes 4..5 = the fader, bytes 6..7 = the centre
   reference, 0..0xFFC0 in steps of 4. One A/D step = 64 counts, about 500 steps per half travel.
2. **Report decoder** `FUN_08d51a56` (at `0x08d51b0a`): the two big-endian words into the panel message at `0x0b6c7a5c`
   (+8 position, +0xc centre). The copier at `0x08d4a798` moves them to `0x0b6c40c0` / `0x0b6c40c4` and sets the
   fresh-report byte `0x0b6c4110`.
3. **`FUN_08d4bdb2`** calls the fader handler **`FUN_08d49e68(pos, centre)`**.
4. **Hysteresis** (fresh report only, skipped for the first report, byte `0x0e733d4c` = 1): a word moves its filter
   (`0x0b6c4094` position, `0x0b6c4098` centre) only when the new value is at least 0x60 away, and then to 0x30 short of
   it (`mov #96` at `0x08d49e98` / `0x08d49eaa`, `add #-48` / `#48`). A fader moving steadily moves the tracked value by
   one A/D step per A/D step; a reversal needs 1.5 A/D steps. Tracked words: `0x0b6c40a8` (position), `0x0b6c40ac`
   (centre).
5. **Conversion**, twice: the fresh-report copy `0x08d49f56..0x08d4a0c6` and the recompute copy
   `0x08d4a2f8..0x08d4a4e0` (no fresh report, a range change):

       p > c:   q =  trunc(TBL[r] * (p - c) / (0xFCFF - c))
       p <= c:  q = -trunc(TBL[r] * (c - p) / (c - 0x0300))

   `r` = TEMPO RANGE (`0x0b6c4014`: 0 = +-6 %, 1 = +-10 %, 2 = +-16 %, 3 = WIDE), **TBL** = longs at `0x080b7d50`
   {300, 200, 320, 200} (pool words `0x08d4a18c`, `0x08d4a4a4`, the only references), the divide `FUN_08e1c09c`
   (unsigned). `q` -> halfword `0x0b6c4090` (written by the two copies only, read by nothing).
   **FADER_TEMPO** (halfword `0x0b6c4088`, signed, 0.01 %) = `q * {2, 5, 5, 50}[r]`, clamped to +-**LIM**[r] (halfwords at
   `0x080b7d60` {600, 1000, 1600, 10000}; also read by the range finder `FUN_08d42db0`), 0 while TEMPO RESET is on (byte
   `0x0b6c4300` = 1). The speed word `0x0b6c408c` = `FUN_08d37032(tempo)` = trunc(2^20 * (1 + tempo / 10000)) (double).
6. The **coarse copy** `0x0b6c4092` = +-(trunc(200 * d / span) * 50), clamped to +-10000 (0.5 % steps), from the literal
   200 (`mov #-56` / `extu.b`) and `mov #50,r1`; it drives the takeover arrows (messages 0x94..0x96, a +-300 band).

The range dispatch after each conversion (stock): fresh `0x08d4a03a..0x08d4a089`, recompute `0x08d4a3e6..0x08d4a433`,
one branch per range, then the merge into the clamp at `0x08d4a08a` / `0x08d4a434`. The multiplies per copy:

| range | fresh copy | recompute copy |
|---|---|---|
| 0 x2 | `0x08d4a058` shll r6 | `0x08d4a402` shll r6 |
| 1 x5 | `0x08d4a066` shll2 r4, `0x08d4a068` add r6,r4 | `0x08d4a410` shll2 r2, `0x08d4a412` add r6,r2 |
| 2 x5 | `0x08d4a076` shll2 r14, `0x08d4a078` add r6,r14 | `0x08d4a420` shll2 r2, `0x08d4a422` add r6,r2 |
| 3 x50 | `0x08d4a084` muls.w r11,r1, `0x08d4a086` sts macl,r12 | `0x08d4a42e` muls.w r6,r1, `0x08d4a430` sts macl,r7 |

Range 3 multiplies by r1 = 50, the value the coarse copy loaded just before.

**Resolution (stock).** Every raw value 0x0200..0xFDFF on the interpreter: +-6 % 601 values in 0.02 % steps, +-10 % 401
in 0.05 %, +-16 % 641 in 0.05 %, WIDE 401 in 0.5 % (Pioneer's published resolution). Around the centre one A/D step is
0.012 / 0.02 / 0.032 / 0.2 % of tempo, so the stock table throws away resolution the panel delivers. The XDJ-1000MK2
(table `0x080d5dc0`, clamp `0x080d5dd0`) and the CDJ-2000NXS2 have the same algorithm and tables.

## 2. The patch

* TBL = LIM: {600, 1000, 1600, 10000} (16 bytes), so `q = trunc(LIM[r] * d / span)` is the tempo in 0.01 %.
* Both range-dispatch blocks are rewritten in place (40 + 39 halfwords), one path for every range, switched at run time
  on BPM WITH TWO DECIMALS (bit 0 of the low byte of its word `VAR_BP`; 0 OFF / 1 ON):

      range > 3 (unsigned):   to the clamp, FADER_TEMPO not written                (as stock)
      ON:   FADER_TEMPO = 0                       if |q| < MUL[r],  MUL = {2, 5, 5, 50}
                          q                       otherwise
      OFF:  FADER_TEMPO = q - sign(q) * (|q| mod MUL[r])   (q rounded toward zero to a multiple of MUL[r])
      -> the stock clamp to +-LIM[r], TEMPO RESET, the speed word

* **OFF = stock, exactly.** TBL_stock = LIM / MUL exactly (300 = 600 / 2, 200 = 1000 / 5, 320 = 1600 / 5, 200 = 10000 /
  50), and for integers trunc(trunc(a / s) / m) = trunc(a / (s * m)), so

      trunc(trunc(LIM * X / s) / MUL) = trunc(LIM * X / (s * MUL)) = trunc(TBL_stock * X / s)

  i.e. OFF's MUL * trunc(T / MUL) (T = trunc(LIM * X / s), the value the new table gives) is stock's q_stock * MUL,
  provided T reaches the block unchanged. q is stored as a signed halfword; T fits it (<= 32767, 32768 on the negative
  side) for every fader word 0..0xFFFF on every range unless the centre word is in 0x0301..0x0451 or 0xFBAE..0xFCFE
  (computed for every centre word at the fader's extreme words; below 0x0300 / above 0xFCFF one of the two divides gives
  0 - its span wraps - and the other stays at or below 10120, far below 32767; 0x0300 / 0xFCFF leave the handler before
  the blocks). Those windows are 1.2 to 1.7 % from either end of the A/D scale; there the tempo value itself reaches
  the 16-bit limit: at the window edges only on WIDE (T up to 32789 while stock's 32750 still fits), deeper inside
  stock's own value wraps too. The panel's centre reference is near 0x8000.
  The coarse copy and the speed word follow from FADER_TEMPO as in stock, so tempo, coarse copy and speed word equal the
  stock app's (verify_tempo runs the stock handler and this one on the same inputs).
* **The OFF division** has no multiply: MACH / MACL are callee-saved in the SHC convention and the handler saves only
  MACL, so `dmulu.l` (which writes MACH) is out. A restoring division of |q| by MUL << 16, the divisor halved 17 times
  (`cmp/hs`, `sub`, `shlr` until the divisor drops below MUL), leaves |q| mod MUL; exact for |q| <= 32768 (the divisor
  starts above every |q| because MUL >= 2). Then the remainder takes q's sign and is subtracted from q.
* **The 0.00 band (ON) = stock's zero region.** Stock's tempo is 0 exactly when trunc(TBL * |d| / span) = 0, i.e.
  TBL * |d| < span, i.e. LIM * |d| < MUL * span, i.e. trunc(LIM * |d| / span) < MUL. The band test is therefore stock's
  own, position for position, on every range and centre word: |d| < span / TBL, about 106 / 160 / 100 / 160 counts (1.7
  / 2.5 / 1.6 / 2.5 A/D steps) on either side.
* ON outside the band: the first value is the fine value at that position, at least the stock first step and less than
  two. It is exactly +-MUL (0.02 / 0.05 / 0.05 / 0.5 %) only within the first fine step past the edge (on the 4-count
  raw grid WIDE's first value there is 0.50 or 0.51 %, one raw step being 1.25 fine steps); a slow move steps the
  tracked word by 48 counts, so it typically shows 0.02 / 0.05-0.06 / 0.07 / 0.6 %. Then fine steps. Everywhere |ON| -
  |OFF| is in 0 .. MUL - 1: never more than one stock step from the stock value.
* Overflow: LIM * d <= 10000 * 0xFFFF < 2^31 (the stock unsigned divide). The end stops (p >= 0xFCFF: +LIM, p <= 0x0300:
  -LIM), the clamp, TEMPO RESET, the hysteresis, the coarse copy (`mov #50,r1` stays, before the block) and the speed
  word computation are unchanged.
* **The setting's address.** Each block has a 4-byte word after its MUL table holding the address of `VAR_BP`. The
  Tweaks chain builds this stage after BPM WITH TWO DECIMALS and writes the address directly (`--bp <stage 16 syms>`).
  The Combined chain builds it before (s15j, bp19 later): the word holds a placeholder, the address of the block's own
  MUL[1] byte (5, bit 0 set: the fine steps), and bp19 (`--tempo <s15j syms>`) writes `bp.VAR_BP` over it (owners.py:
  a CROSS of bp19 over s15j; the placeholder differs from the stock bytes in all four places, so all of them are s15j's).

The fresh block (instruction words; the recompute block is the same with the range in r14 instead of r2, without the
first load, its pool words `0x08d4a4b0` / `0x08d4a4b8`, code to `0x08d4a429`, a nop at `0x08d4a42a`, the table at
`0x08d4a42c`, the setting word at `0x08d4a430`):

    0x08d4a03a  62c2  mov.l @r12,r2         ; the range word (as stock)
    0x08d4a03c  e103  mov #3,r1
    0x08d4a03e  3216  cmp/hi r1,r2          ; range > 3 unsigned
    0x08d4a040  8923  bt 0x08d4a08a         ; -> the clamp, FADER_TEMPO not written
    0x08d4a042  d555  mov.l @(0x08d4a198),r5  ; &q
    0x08d4a044  d157  mov.l @(0x08d4a1a4),r1  ; &FADER_TEMPO
    0x08d4a046  6651  mov.w @r5,r6          ; q (sign-extended)
    0x08d4a048  c70d  mova 0x08d4a080,r0    ; MUL table (4-aligned)
    0x08d4a04a  042c  mov.b @(r0,r2),r4     ; MUL[r] (2 / 5 / 5 / 50: positive bytes)
    0x08d4a04c  6763  mov r6,r7
    0x08d4a04e  4711  cmp/pz r7
    0x08d4a050  8900  bt 0x08d4a054
    0x08d4a052  677b  neg r7,r7             ; |q|
    0x08d4a054  5501  mov.l @(4,r0),r5      ; &VAR_BP (the word after the table)
    0x08d4a056  6550  mov.b @r5,r5          ; its low byte
    0x08d4a058  4501  shlr r5               ; T = bit 0
    0x08d4a05a  890c  bt 0x08d4a076         ; ON -> the band
    0x08d4a05c  6543  mov r4,r5             ; OFF: divisor MUL << 16
    0x08d4a05e  4528  shll16 r5
    0x08d4a060  3752  cmp/hs r5,r7          ; |q| >= divisor?
    0x08d4a062  8b00  bf 0x08d4a066
    0x08d4a064  3758  sub r5,r7             ;   subtract it
    0x08d4a066  4501  shlr r5               ; divisor / 2
    0x08d4a068  3542  cmp/hs r4,r5          ; until it drops below MUL
    0x08d4a06a  89f9  bt 0x08d4a060
    0x08d4a06c  4611  cmp/pz r6             ; r7 = |q| mod MUL, with q's sign
    0x08d4a06e  8900  bt 0x08d4a072
    0x08d4a070  677b  neg r7,r7
    0x08d4a072  a003  bra 0x08d4a07c
    0x08d4a074  3678  sub r7,r6             ; (delay slot) q - remainder
    0x08d4a076  3743  cmp/ge r4,r7          ; ON: |q| >= MUL: outside the band
    0x08d4a078  8900  bt 0x08d4a07c
    0x08d4a07a  e600  mov #0,r6             ; inside: 0.00
    0x08d4a07c  a005  bra 0x08d4a08a        ; -> the clamp
    0x08d4a07e  2161  mov.w r6,@r1          ; (delay slot) FADER_TEMPO
    0x08d4a080  .byte 2, 5, 5, 50           ; MUL
    0x08d4a084  .long VAR_BP                ; (Combined s15j: 0x08d4a081 until bp19 fills it)
    0x08d4a088  0009  nop                   ; (padding up to the clamp)

**Registers.** The block reads only the range register (fresh r2, loaded from `@r12` exactly as stock - r12 = &range on
both the p > c and p <= c paths; recompute r14, loaded before the block on both paths), the two pool words, the table,
the setting word and the setting byte. It writes r0, r1, r4..r7 and T, each of which some stock range path wrote too.
At the clamp every one of them is rewritten before it is read: r7 / r11 (LIM pointer), r1 (&FADER_TEMPO), r0 (index), r6
(limit), r5 (FADER_TEMPO), r2 on the negative-limit path; r4 is next written by `exts.w r5,r4` before the speed call, r7
(recompute) by the fpscr mask load. The range register is kept for the clamp's index. T is dead (the clamp's `shll r2` /
`shll r14` sets it before anything reads it); MACH / MACL are not written (unlike the stock range-3 path, the block does not write MACL, and nothing reads it after the merge). No
PC-relative load and no branch in a delay slot. The only branches into the blocks are the stock ones to their first
instruction (fresh: `0x08d49fc4`, `0x08d49fce`, `0x08d4a02e` and the fall through from `0x08d4a038`; recompute:
`0x08d4a374`, `0x08d4a37e`, `0x08d4a3da` and the fall through from `0x08d4a3e4`); no word in the image points into them
but the Combined placeholder words before bp19 (verify_tempo scans the whole output and final app). The longest path
(OFF, the division loop 17 times) is at most 128 instructions per block, once per handler call.

**Switching with the fader still.** `FUN_08d4bdb2` calls the handler on every pass (unconditionally at `0x08d4c054`);
with no fresh report (or a report the hysteresis holds) the handler takes the recompute copy from the tracked words.
So a tap on the BPM box changes the tempo on the next pass: OFF -> ON moves it from the stock value to the fine value
at the same position (less than one stock step), ON -> OFF back. At the centre it stays 0.00 in both modes.

Per A/D step around the centre (0x8000), from the interpreter, ON: 0.00 on the same 3 / 5 / 3 / 5 positions as stock (+-6 /
+-10 / +-16 / WIDE), then +-6 % 1..2 (mean 1.2) x 0.01 %, +-10 % 2, +-16 % 3..4 (mean 3.2), WIDE 20; every A/D step
outside the band changes the tempo (stock: 48 / 32 / 50 / 32 of 80 steps change it).

## 3. The readers of the tempo (checked; none needed a change)

* Stock pool readers of `0x0b6c4088` (15 words): the tempo setting writers (`0x08d44920`, `0x08d4628c`: JOG ? FADER_BENT :
  FADER_TEMPO -> `0x0b6c2c58` -> `FUN_08d36260` speed), the jog bend task `FUN_08d45700` (FADER_BENT = tempo +- bend, an
  equality compare with `0x0b6c2c54` as a change test), the change test at `0x08d367d8`, sign / limit tests at
  `0x08d36f80` / `0x08d37622`, the BPM arithmetic at `0x08d32558` / `0x08d45634`, and the getter `FUN_08d4d3cc` (callers:
  the BPM formatter `FUN_08dc9348`, the TEMPO readout builder `0x08dc8456`, `0x08cf3dd4`, the takeover test
  `FUN_08d9cab6`). All of them already take any 0.01 % value (the jog bend makes arbitrary values).
* **Takeover / pick-up** (after a range change, sync off, an instant double): `FUN_08d9cab6` ends it when
  `FUN_08d4dc5e(bpm, fader)` (the fader's BPM in 0.1) equals `FUN_08d4dc8c(bpm, held tempo 0x0b6c3ec0)`; the handler's
  range-change branch (`0x08d4a4e2..`, its twin `0x08d4a0c8..`) does the same test; the arrows use the coarse copy and a
  +-300 band. The takeover also ends when the fader's 0.1 BPM value crosses the held one (fresh path
  `0x08d4a1e0..0x08d4a23e`: previous `0x0b6c409c` < held <= current, or previous > held >= current), which is what
  makes the pick-up reliable with any step size; the equality tests alone could miss a target (on WIDE one fine
  step is 0.2 %, about 0.24 BPM at 120 BPM, wider than the 0.1 BPM grid). With finer steps the fader passes every
  0.1 BPM value more densely (stock WIDE skipped values). The range finder `FUN_08d42db0` reads only LIM.
* **TEMPO readout** (`0x08dc8456..0x08dc8516`): +-6 / +-10 / +-16 show the value in 0.01 %; WIDE shows trunc(tempo / 10)
  in 0.1 % (signed divide by 10 toward zero): with fine steps WIDE's readout moves in 0.1 % while the BPM shows the exact
  value.
* **Mod code**: Key Shift's title (the key window, +-0.5 % of the semitone's speed) reads FADER_TEMPO (`L_tempo`); finer
  steps only let the fader land closer to a semitone. BPM WITH TWO DECIMALS shows BPM x 100 from the formatter's product,
  so the hundredths follow the fader; it is also the switch of this stage (ON = fine steps, OFF = stock steps).
  Instant doubles use the stock takeover above. Nothing reads `0x0b6c4090` or TBL (verify_tempo checks it on the final
  app).

## 4. Hardware expectations

The A/D is 10-bit with a 16x average: a fader at rest may dither by one A/D step; the 96-count hysteresis (1.5 steps)
keeps that from reaching the tempo, as on stock. Moving the fader by one step changes the tempo by the amounts above.

**The centre.** The hysteresis leaves the tracked position 0x30 (48 counts) short of where the fader stopped, on the side
it came from. 48 counts are always inside the stock zero band (106 / 160 / 100 / 160 counts on +-6 / +-10 / +-16 /
WIDE), and this stage keeps that band exactly, so a fader brought back to the centre shows 0.00 % on every range, as on
stock (verify_tempo: the centre approached from both sides on every range and centre word, both modes). Leaving the band, the
first value is the fine value at that position: at least the stock first step and less than two (a slow move
typically shows 0.02 / 0.05-0.06 / 0.07 / 0.6 %), then the fine steps. TEMPO RESET still gives exactly 0.
