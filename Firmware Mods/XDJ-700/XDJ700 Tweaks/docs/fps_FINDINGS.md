# SCREEN FRAME RATE (Tweaks stage 10) - findings

The GUI at a fixed 30 fps (stock 20). There is no UTILITY row for it (section 2).

## 1. How the stock screen works (XDJ-700 v1.15)

* **The panel refreshes at 60 Hz.** The SH7724 LCD controller (0xFE940000) is programmed as follows:
  * LDHCNR 0x00640084: 800 px shown, 1056 total;
  * LDVLNR 0x01e0020d: 480 lines shown, 525 total;
  * LDDCKR 0x00020040: the dot clock is the external clock pin, undivided.

  That is the standard 800x480 timing for a 33.3 MHz dot clock, i.e. 60 Hz. Its frame interrupt (LDINTR status bit 2,
  enable 0x400) runs FUN_08d78afa (interrupt table entry 0x080c8474, level 4).
* **Flips.** The GUI draws into the back buffer, then FUN_08d78b48 writes its address to the second register set
  (LDSA1R at 0xFE942430) and sets 0x0e734434 = 1. The frame interrupt then swaps register sets (LDRCNTR ^= 2) and clears
  the word. FUN_08c2ee22 alternates the two buffers.
* **The GUI loop**, gui_task (FUN_08d78f0e, task priority 7, stack 0x4000):
  1. it renders a frame (FUN_08db5e6a);
  2. it sleeps (dly_tsk, ms) until **50 ms** have passed since the render started. The 50 is `mov #50,r1` at
     0x08d78f10, kept in local +12;
  3. it waits for its flip: `while (0x0e734434 != 0) dly_tsk(1)`.

  So at most **20 frames per second**. A frame that takes longer than 50 ms to draw is shown as soon as it is done.
* **Factory mode 9** (link block 0x0a8bcdfc + 0x30 == 9) takes the period from 0x0b6c7a28 + 0x34 and counts frames
  per second (x10) into 0x0ba133bc. Pioneer measured this.
* **The GUI timers.** FUN_08db5a8c(id, .., period) starts a GUI timer; the render advances them all by a constant,
  `mov #50,r4` / jsr FUN_08d2027c at 0x08db697e (MK2 `mov #0x32,r4` at 0x09522baa), once per pass. So a timer counts
  passes, and it keeps real time only because every pass lasts at least 50 ms. The start-up splash is one: its step
  table (0x08e63ac0, Pioneer DJ logo 100 / 100 / 500, rekordbox logo 100 / 100 / 1400) runs on a period-100 timer, 23
  ticks = 46 passes = 2.3 s (measured: stock 700 2.38..2.43 s, stock MK2 2.41..2.45 s), then it switches to screen 0.
* **The XDJ-1000MK2** (FUN_094cffee) runs the same loop with the same 50 ms.
* **Task priorities.** Below gui_task there are only DBSA_Task / DB_Client (8, the rekordbox database / browsing),
  JpegMgrTask (9, artwork) and Idle. Audio, LINK, NFS, the player and the UI event tasks are all higher (1..6).

## 2. What stage 10 does

* **30 fps, always.**
  * The sleep test (0x08d790aa, 10 bytes) compares with 33 ms instead of the 50 ms period, so the loop renders, sleeps
    until 33 ms have passed since the render started, waits for its flip and renders again.
  * The render credits the GUI timers 33 per pass instead of 50 (0x08db697e `mov #33,r4`), so they keep real time.
  * The frame interrupt (0x08d78b22, 10 bytes) counts refreshes and shows a waiting frame only once 2 refreshes have
    passed since the last frame shown (`REFRESHES = 2` in the builder).
  * Frames therefore stay on the 60 Hz grid, with no drift against it.
  * The GUI never draws into the buffer on screen, because the stock loop still waits for each flip.
  * A frame that is not ready in time is shown at the next refresh after it is done, as in stock.
* **No UTILITY row.** The UTILITY array and its count literals are the input's: the rows and their order are what the
  earlier stages leave (VINYL BRAKE LENGTH, PLAY MODE, LOAD LOCK, QUANTIZE BEAT VALUE, HOT CUE AUTO LOAD, HOT CUE COLOR,
  AUTO CUE LEVEL, ...).
* **Counters for measuring** (nothing uses them): refreshes and frames shown since power-on, at 0x091e7004 /
  0x091e7008 on the Tweaks chain (0x091e7000 = refreshes since the last frame shown).
* **Area:** one page after the input (0x091e7000..0x091e8000), code 96 B.
* **Timer pacing.** A pass that requests no flip (nothing changed) does not wait at all, so without a floor those passes
  run a few ms each and every GUI timer runs fast: the start-up splash would last about 0.3 s instead of 2.4 s. Both words
  are needed: the 33 ms floor (the sleep test compares with 33, not 0) and the credit of 33. The credit alone leaves the
  no-flip passes unpaced; the floor alone credits 50 per 33 ms (the splash would last 1.5 s). The other GUI timers (periods
  125 / 200 / 75 / 30 / 125, at 0x08dbedb6 / 0x08dbee62 / 0x08dbf996 / 0x08dbfa16 / 0x08dc0c7c / 0x08dbfd58 /
  0x08dc01ba) keep stock speed this way too; a period below 33 (30) fires every pass. Timers on the 1 ms counter 0x0b31048c
  are not affected. The frame cadence is unchanged (the flip still waits for 2 refreshes).

## 3. Verification

* `src/verify_fps.py`:
  * only the two hook heads, the timer credit word and the page differ from the input; the UTILITY literals equal the
    input's and there is no SCREEN FRAME RATE label;
  * the timer credit: `mov #50,r4` -> `mov #33,r4`, its call target unchanged;
  * the sleep test sleeps exactly as the stock code does with a 33 ms period, whatever the stock period word holds
    (50, 33, 0), registers and FPSCR as the stock code leaves them (mutants: period 0, credit 50, credit 34 each fail);
  * the frame interrupt: with status bit 2 clear as the input's handler; a flip only once 2 refreshes have passed, and then
    exactly the stock flip;
  * a frame-by-frame run of the loop's pattern: a frame every 2 refreshes, slow renders at the next refresh;
  * the counters; delay slots.
* Counters: 586 refreshes and 106 frames in 10 s of emulated time. The emulated 700 cannot draw 30 frames per second, so the
  rate itself can only be judged on the player.

## 4. What to look for on the player

* The scrolling waveform and the overview playhead as smooth as with the row's 30 fps.
* Browsing speed (track lists, search) and artwork loading: these run below the GUI and get only what it leaves.
