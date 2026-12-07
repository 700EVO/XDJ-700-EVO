# NEEDLE COUNTDOWN on the XDJ-700 v1.15 (stage 8, `src/build_needle.py`)

Notes behind the stage.

## What the MK2 does

Measured on a stock MK2, track "Live From Da Underground", 124.9 BPM.

* **Setting a point.** While a track plays with NEEDLE LOCK, a touch on the overview does not jump. It sets a countdown
  point instead. The MK2 shows no "NEEDLE LOCK" message; the 700 shows one for 500 ms.
* **The point snaps** to the nearest bar start (downbeat) of the beat grid.
* **Row 2 counts down.** The beat countdown's second "Bars" row (normally blue) shows bars.beats to the point, in green
  (15.3, 15.2, ...). Below 17 beats it uses the red set, as for a cue. It shows a green "- . -" when the point is more
  than 400 beats away. On the main screen and on PERFORM.
* **The overview line.** A 3 px green line marks the point while the countdown runs.
* **While the finger is down,** the tick row under the overview shows green 1 px ticks every 16 bars from the point,
  instead of the white minute ticks.
* **The strip** under the overview reads NEEDLE COUNTDOWN while a touch sets a countdown (playing under NEEDLE LOCK) and
  NEEDLE SEARCH while a touch searches (paused, or NEEDLE LOCK off). It is not shown without a track.
* **The end.** The countdown ends when the playhead passes the beat after the point, when a track loads, and when a
  needle search starts (it stays off until the finger is lifted). It keeps running while paused.

## The MK2's code

* **State machine** (MK2 only; the 700 has the same needle-search module without it):
  * `FUN_0948adfa` is the needle touch handler; its twin on the 700 is `FUN_08d3e814`. In the locked case the 700 posts
    message 43 for 500 ms ("NEEDLE LOCK"); the MK2 does not.
  * `FUN_0948b268` sets the point while touching under NEEDLE LOCK. It calls `FUN_0948b51c` when the finger's x changed
    or no point is set yet, and posts message 18 with duration 0.
  * `FUN_0948b314` is the release: state 2, and message 18 again (duration −1) if it was shown and `FUN_09478d2e() == 2`.
  * `FUN_0948b37a` ends the countdown once the position is past the next beat: state 0, struct cleared.
  * Both `FUN_0948adfa` and `FUN_0948b268` are called by `FUN_09494e2c`; the 700's twin is `FUN_08d47ad8`, which only
    calls `FUN_08d3e814`.
  * The countdown struct is at `0x0d5ae870`, laid out as below. Only the MK2 has it; it sits behind the needle-search
    struct `0x0d5ae840`, whose 700 twin is `0x0b6c3e10`.

  | Offset | Field |
  |---|---|
  | +0 | state: 0 none, 1 touching, 2 running, 3 timed, 4 blocked by a needle search |
  | +4 | timer |
  | +8 | x |
  | +0xc | time, 1/75 s |
  | +0x10 | snapped x |
  | +0x14 | beat, ms |
  | +0x18 | beat, 1/150 s |
  | +0x1c | next beat, 1/150 s |
  | +0x20 | beat index |

* **The point** (`FUN_0948b51c`):
  * x = min(touch x, 499); time = x × length / 499, with length in 1/75 s.
  * ms = round(time × 2 × 20 / 3), via `FUN_09446374`.
  * beat = `FUN_0934b27a(ctx, ms)` = `FUN_0934cd6e`: binary search for the beat at or before t, then the nearer downbeat
    among up to 3 back and 4 forward (ties to the later one). The 700's engine has only a plain next-beat search
    (`FUN_08c1e9ee`), so this function is ported.
  * The beat's ms is converted to 1/150 s (truncated); the end is the next beat (or the track's end).
  * The line's x = beat (1/150 s) / length (1/150 s) × 499.
* **Count** (`FUN_09444132`): its 700 twin is `FUN_08cf9b20`. The MK2 added one branch before the cue-list search: point
  beat − current beat, 0..400, else 0x1ff. It also has a time-based branch for a point without a beat (not ported).
* **Row 2** (`FUN_095343cc` main, `FUN_09530f0c` PERFORM):
  * The digit sets are: 0 red, 3 blue, 4 green (images 1268..1280, MK2 only).
  * In needle mode the −1 and ≥ 17 cases use set 4. The mode is the model's +0xcc = `FUN_09499b9c()`, i.e. state not 0 / 4.
* **The overview model** (`FUN_095467a0`):
  * [3] = snapped x + 1, or 0 for none.
  * [4] = 16 bars in 1/150 s while touching: 57,600,000 / BPM × 100 (0x114e without a BPM).
* **GUI** (`FUN_09529ba6`; its 700 twin is `FUN_08dbced6`):
  * Every frame `FUN_09527688` destroys the needle line object, and `FUN_0952723a` creates it again while a point is set.
  * The object is 8 × 43 at (x + 115, 394), layer 0x35: column 0 black, columns 1..3 0x07e0, column 4 black, the rest
    transparent.
  * The tick row `FUN_09528c98` (700 twin `FUN_08dbbf4a`, minus the touching branch) draws, while touching:
    * a 3 × 6 green tick at the point;
    * 1 × 6 green ticks at x1 ± k × px, where px = 16 bars × 500 / length.
* **The strip** is part 0x20 of the main layout (`FUN_09524d44`). Its image comes from the model's +0x98, set by
  `FUN_09543e50`:

  | Condition (checked in this order) | Mode | Strip |
  |---|---|---|
  | `FUN_09498afa()` (no track) | 0 | hidden |
  | `FUN_0949909c()` (needle search allowed) | 2 | 978 NEEDLE SEARCH |
  | `FUN_09499e82()` (flag `0x0d5ae8dc`) | 1 | 977 NEEDLE COUNTDOWN |
  | `FUN_0948b1e0()` (playing) | 4 | 977 NEEDLE COUNTDOWN |
  | otherwise | 0 | hidden |

  Mode 5 would also give NEEDLE SEARCH. Image 938 is an empty strip that the main screen does not use.
* **The GUI library** is byte-identical between the two apps: 700 address = MK2 address − 0x72d968 (create, attr,
  colour, lock, unlock, fill, destroy, move).

## The 700's twins used

| What | 700 |
|---|---|
| touch | `0x0b6c40b8`: +0x18 x (0..499), byte +0x20 bit 2 touching |
| player state | `0x0b6c4264` (0 no track, 0xb loading, 6) |
| needle search state | `0x0b6c3e10`; `0x0b6c3e80` / `0x0b6c3e84` (MK2 `0x0d5ae8e4` / `e8`) |
| search allowed / blocked / play state | `FUN_08d4d2ec` / `FUN_08d4b0d0` / `FUN_08d4b09a` |
| no track | `FUN_08d4cefa` |
| countdown flag | `0x0b6c3e7c` (MK2 `0x0d5ae8dc`; read at the same place of the needle handler) |
| message 18 flag / state | `0x0b6c42fc` / `FUN_08d2e192` |
| message poster | `FUN_08cfc4a4(id, duration)` |
| deck context `0x09d24340` | +0x328 position (1/150 s, `FUN_08d2e1ea`), +0x3a0 length (1/75 s), +0x3a8 grid, +0x3b4 grid offset |
| beat grid | count at +4; 16-byte entries from +0x14 (s16 beat in bar, u16 BPM × 100, s32 ms); MK2: 20-byte entries from +0x1c |
| beat ms | `FUN_08d4e168(i)` |
| grid lock | `FUN_08dff1d0` / `FUN_08dff264` |
| row 2 | main `FUN_08dc32b4` (parts 0x1b..0x1f), PERFORM `FUN_08dc1a7c` (parts 0x1d..0x21); both read the GUI struct `0x0c0e6ba0` +0x10; part setter `FUN_08db580a` |
| overview objects | flag `0x0e734dfc`, tick row slot `0x0e735634`, hide `FUN_08db5e40(&slot)`; the 700's overview lines are at y 0x198 |
| image accessor | `FUN_08b29708`, head owned by stage 1 (`mov.l @(1,pc),r0 / jmp @r0`) |

## The stage

* **The strip is not drawn.** The area under the overview, where the MK2 shows NEEDLE COUNTDOWN / NEEDLE SEARCH, is
  behind the 700's enclosure, so the strip (its object, the RLE images 977 / 978 and the mode routine) is not ported; the
  area is stock.
* **nc_tick.** The literal of `FUN_08d47ad8` points at nc_tick. It calls `FUN_08d3e814`, then the ported MK2 logic.
* **No NEEDLE LOCK message.** The `jsr` of message 43 / 500 ms at `0x08d3e876` is a `nop`.
* **Count.** At `0x08cf9c52` (5 displaced instructions), the MK2's needle branch.
* **Row 2.** Hooks at `0x08dc34fe` (main) and `0x08dc1cc6` (PERFORM). In needle mode, −1 and ≥ 17 are drawn with ids
  0x900..0x90c; otherwise the displaced instructions run and the stock code continues.
* **Images.** The MK2's 13 green images, copied pixel for pixel, behind the accessor chain as ids 0x900..0x90c. Other
  mods use 1019.., 0x800.. and 0xa00..
* **nc_ovl.** Through the tick-row literal of `FUN_08dbced6` (`0x08dbd900`):
  * it destroys the line;
  * it recreates the line (x + 115, 0x198) while active;
  * it calls the stock tick row;
  * it draws the green ticks while touching.

  The line exists only while `0x0e734dfc` is set.
* **Layers.** Each object on the plane needs its own layer; `FUN_08c2d510` returns 4 for a taken one. The overview and
  detail already use 0x33..0x3a, the needle line 0x35, the base 0x80.
* **16-bar spacing** is computed at point time from the grid's BPM at the point's beat. The MK2 uses its current-BPM
  getter `FUN_0943e048`, which has no 700 twin.
* **Data.** The state struct (the MK2's fields plus ours at +0x24..+0x2f; +0x30..+0x3f are unused), code and images fill
  five 4 KB pages after the input image (0x091da000..0x091df000 on the Tweaks chain).

## Pitfalls met

* **Registers across stock calls.** The grid's unlock clobbers r0..r7. Keeping the grid pointer in r6 / r7 across it gives
  the point beat −1, and a bad pointer takes the needle task down. The verifier's stubs clobber r0..r7.
* **Delay slots.** A PC-relative load (`mov.w @(disp,pc)`) in a delay slot raises a slot illegal instruction exception
  (EXPEVT 0x1a0). The 700's exception reporter then spins forever, and the whole player stops. The interpreter does
  not model this. The builder and the verifier scan the stage's code for it.

## Not ported

* The MK2's detail-waveform preview while touching (`FUN_09545130` shows the point's position then).
* Its time-based count for a point without a beat (before the first beat; the row shows "- . -").
* Its `FUN_094f8eae` condition in "playing" (no 700 twin found).
* Its alternative position source while `0x0d5ae8e4` / `e8` are set (the end check waits then).

## Tests

* `src/verify_needle.py`:
  * hooks, the only bytes changed, the delay-slot scan;
  * the 13 records and pixels, and the id hand-over;
  * `nc_bar` against a transcription of `FUN_0934cd6e`, on 600 random grids × 6 times;
  * `nc_compute` against `FUN_0948b51c`, 400 cases;
  * the state machine (touch, move, release, message 18, the end, the needle search, blocked / paused / state 6 /
    track load, long tracks);
  * no strip: the tick never writes the words +0x30..+0x3f, and the overview makes no object besides the line, whatever
    those words hold;
  * the count;
  * row 2 on both screens, every count class;
  * the overview: line object and pixels, ticks, the overview flag.
