# VINYL BRAKE LENGTH on the XDJ-700 v1.15 (stage 5, `src/build_brake.py`)

Notes behind the stage.

## Where the idea and the address come from

A third-party mod bundle for the same stock app (MOD STUDIO) has a vinyl brake length setting (1X / 2X / 4X / 8X / 15X / 0.5X, a
RAM patch). Its notes name the knob: the brake ramp constant. This stage is an own implementation in the Tweaks chain, as a
UTILITY row, checked against the stock app:

* `FUN_08d36f60` (only caller: `bsr` at `0x08d37586`, no pointer to it) computes the ramp length `N = K / speed`: speed =
  `trunc(U * (pitch + 10000) / 10000)` (U = a u16 the firmware keeps up to date), `K` = **6,000,000**, one literal at
  `0x08d3714c`, loaded only by `mov.l` at `0x08d37024` straight into r1 before the `jsr` to the divide helper `0x08e1c09c`
  (literal `0x08d37148`). Nothing else reads the word (other 6,000,000 words in the app are separate literals).
* With VINYL BRAKE on, PAUSE makes the main CPU lower the speed word it sends to the DSP (`0x0b6c2c50`, `0x100000` = 1.0) in
  equal steps; `FUN_08d36f60` runs once per step (N = 500 at 1x, step `0x1893`, 168 steps).
  Vinyl START uses another path and is not affected.

## The stage

* UTILITY row "VINYL BRAKE LENGTH", the first row (above PLAY MODE), values 0.5x, 1x, 2x, 4x, 8x, 15x, 25x, 50x (default
  1x); row machinery as stages 1 / 3 (SLIP FLASHING's display / commit cloned with our
  getter / setter; the stock commit range-checks the index, ignores the setter's return value and returns 1, which runs the
  packer).
* The setter (and the record reader at boot) writes `K = 6,000,000 x factor` into the literal; the image keeps the stock value.
* Player only: flash settings record byte 7 bits 4..6 = code (0 = 1x, 1 = 2x, 2 = 4x, 3 = 8x, 4 = 15x, 5 = 0.5x, 6 = 25x,
  7 = 50x; a stock record reads 1x). Not on the USB stick: other players have physical brake / start controls, rekordbox has no such field.
* The ramp length follows the factor: 0.5x / 1x / 4x / 15x give ramps of 85 / 168 / 668 / 2516 steps (N = 250 / 500 / 2000 /
  7500). The stock stop takes about 90 ms, so 0.5x is about 45 ms and 15x about 1.35 s.
* Code / tables: `0x091c0000..0x091c1000` (appended region, after stage 4).
