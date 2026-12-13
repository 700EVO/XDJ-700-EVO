# Stage 2: the pitch shift on the 700's own DSP program

Goal: with a shift of n semitones, the output keeps the deck's tempo and its pitch moves by r = 2^(n/12). The stock 700
DSP (TI C674x) has no pitch control, so its program (in the app at 0x0800e770 = DSP DDR 0xc0000000, 0x5f4c0 bytes) gets
a small patch: C code (GCC tic6x-elf, `-msdata=none`, no B14) in the program's 0xff gap and seven changed instructions.
It is in every Combined build: full / no8hc (stage 19c) and the 8 Hot Cue Preload builds dsp / dspcpu (stage 24, last
section). Main-only XDJ700M.UPD as always.

Build: `src/build_keyshift_dsp.py`, Combined stage 19c / 24. Check: `src/verify_keyshift_dsp.py` (the diff against stage 1,
the sites re-decoded, ks_blk on the SH-4 interpreter, `tests/ks_dsp_test.c` on the host). In the v12 emulator (the real
DSP program interpreted) the shifts +3, -5 and +12 measure +3.00, -5.00 and +12.00 semitones with the tempo display
unchanged.

## How it works

### The master tempo path (stock 1.15)
Per 16-frame output block the dispatcher (0xc0008a98) takes the MT path when MASTER TEMPO is on. There are two master
tempo routines, 0xc00088f4 and 0xc0008524 (both called from the same task function, 0xc0003418 / 0xc00040e0), each
with the same puller call and dequeue: 0xc0008d64 / 0xc0008d74 in the first, 0xc0008728 / 0xc0008738 in the second.
Which one runs is the stock's choice (in the emulator the second runs while playing with MASTER TEMPO on; on the player
most likely in the CDJ-mode pause loop); both must be hooked. The first one's sites:
* 0xc0008d64 `b 0xc001cbf4`: the block puller. Its block number BLOCKNO (b14+510 = 0x11806afe) runs 0..31; at block 0
  (a hop of 512 output frames) it turns SPEED (b14+316 = 0x11806a3c, 1.0 = 2^20, clamped by the stock to 5242..0x200000)
  into the hop's input frame count N = 512 x speed (b14+496, the fraction carried in b14+500 / +504; the float ratio
  b14+452), runs the stretcher hop (0xc0012d08, an FFT phase vocoder: L2 kernels 0x11803500.., DDR scratch via EDMA sets
  40..47) and from then copies its 512 output frames, 16 per block, from DDR 0xc0062000 (L) / 0xc0062800 (R) into
  0x1182e780 (L) / 0x1182e7c0 (R).
* Every block the puller moves N / 32 (+1 for the first N % 32 blocks) frames from the staging FIFO (0x1182ad70,
  float L/R) into the stretcher's input ring (shared RAM 0x80000000 L / 0x80001000 R; block 0 via 0x11816500) and
  returns that count.
* 0xc0008d74 `b 0xc00056d0`: the FIFO dequeue of that many frames (descriptor 0x1182ad58 {cap 32, fill, 0, write}).
  The producer 0xc0006cd4 tops the FIFO up to 32 before each block (from decoded packets of 294 frames).
* The common tail (0xc0009a20, 0xc0004a00..) writes the McASP ring 0x1182e138..0x1182e237 (2 x 16 frames, L words then
  R words), sent by EDMA sets 3 / 32 / 33 to McASP1 (0x01d06000, the DAC); 0x1182e238.. to McASP2.
(Found with a store map of the emulator's DSP: every store by pc and 4 KB page.)

### The method (input side)
* The stretcher runs at speed / r: the puller's one SPEED load at its hop start (0xc001cc34) becomes
  `callp ks_speed_thunk` (b6 = SPEED / r).
* Its input is the source resampled by r: the puller's two staging addresses (0xc001cd40/98, 0xc001ce34/48:
  mvk/mvkh 0x1182ad70) point to RS (0x11804d80, 40 frames), which ks_pull fills before calling the puller (cubic,
  Catmull-Rom). ks_pull replaces both puller calls (0xc0008d64 and 0xc0008728) and returns the number of SOURCE frames
  used (floor(position + k x r) - 1: the frame before the next position stays in the FIFO as the interpolation's
  history), which the stock dequeues. Since the staging addresses are moved for every caller, a puller call that does
  not go through ks_pull reads RS unfilled: the same 16 stale frames every block, a 2.76 kHz tone (44100 / 16). The
  build checks the whole DDR program: no direct call to the puller is left.
* Source per block stays 16 x speed (the tempo), the stretcher's input and so its output are r times higher.
* Shift 0: RS is a plain copy of the whole 32-frame staging buffer (filled or not: the stock puller reads it directly,
  past the fill too when the FIFO runs short, e.g. in the pause loop) and the puller's own count is returned uncapped
  (the stock dequeue 0xc00056d0 takes nothing when the count exceeds the fill): the stock bit for bit. When a shift ends,
  the one history frame is skipped once. r is latched per hop (block 0), and limited so SPEED / r stays within 2.0 (the
  stretcher's ring holds 1024 frames per hop): at fast tempos very low shifts are limited, the tempo never.
* The DSP stack has 1384 bytes of never-used fill below its deepest MT use (0x11804f00..0x11805468); ks_pull's frame is
  24 bytes. RS, KS_WORD and the state (0x11804ec8..0x11804ef8, with counters: calls, shifted blocks, holds, last k / m /
  fill) live in the 384-byte 0xff padding at the end of the program's L2 image (app 0x08003ff0.., L2 0x11804d80..
  0x11804f00), never on the stack.

### MAIN -> DSP: the shift
* The DSP's deck words 0x11837bc0..0x11837bdc (SPEED at +0, a copy at +0x18) are written about 330 times a second by
  FUN_08bf3720 (one call, through the literal 0x08bef2a4) with bare HPIA / HPID pairs (0xb8040000 / 0xb80c0000) under the
  host-port semaphore: FUN_08bf2a48 takes it (handle 0x09d28cb0 + 8, in-use flag + 20), FUN_08e04aa0 gives it back.
  (FUN_08ddf382 and its helpers 0x08bf5c32.. are the USB Audio Class pipe-1 callback - the 700 as a computer's sound
  card - not part of deck play.)
* ks_blk (MAIN, in Key Shift's area) takes that literal: the stock writer, then, when the word changed,
  KS_WORD (L2 0x11804ec0) = 'KS' << 16 | (shift & 0xff) under the same semaphore. The last word sent (VARS2 + 8) starts
  as the shift-0 word, so nothing is written before the first shift (the L2 image is the DSP's boot loader until it
  runs). Anything else in KS_WORD (the image's 0xff) means shift 0.

## Emulator test (v12)
* The emulator's DSP model can log stores per pc and 4 KB page (a store map), the MAIN host-port writes with MAIN pc / pr,
  and stores of chosen pcs into a range (with KS_WORD markers). These logs found the master tempo path above.
* To measure the pitch: run the real DSP program (no JIT module: it is compiled for the stock program), load a track,
  MASTER TEMPO on, poke the shift into VARS + 4 over gdb (0, +3, -5, +12), record the DSP's output blocks and compare each
  segment with shift 0 by its long-term log spectrum (1/96 octave): +3.00 / -5.00 / +12.00 semitones, no extra clicks
  (peak / typical sample step as at shift 0).
* Without the DSP module the emulated DSP is slower than real time (about 9 s of audio per minute): listening is for
  hardware.

## Open / for hardware
* DSP load: ks_pull costs a copy at shift 0 and about 20 interpolated frames per block with a shift (estimated 2 % of
  the DSP at 300 MHz; its code runs from DDR like the stock program's). Whether MT plus the shift stays real time on
  the 700 is the first hardware question.
* Quality: Catmull-Rom without a low-pass: shifts up fold content above 22.05 kHz / r (at +12 above 11 kHz). If audible,
  a short windowed-sinc / polyphase filter for r > 1 (L2 room for its table is the limit).

## The 8 Hot Cue Preload builds (route B: Combined dsp / dspcpu, stage 24)
* Their DSP program is port8's: the 700's own program with its slot tables enlarged to 9. It differs from stock in
  1357 bytes, none in what this stage touches: the master tempo path (0xc0008a98..0xc0009a20), the puller and
  stretcher (0xc0012d08..0xc001d400), the gap and the L2 padding are byte-identical to stock. It sits at the build's
  `dsp_base` (the image end + 512 B rounded up to 64 KB, no fixed pin; L2 header there, DDR program at +0xd770) and is
  uploaded from there; the image's end is that program (cleared after the upload), so ks_blk goes into the zero run
  after stage 1's area.
* MAIN: the deck block writer is the XDJ-1000MK2 engine's twin of the 700's (MK2 0x0931b392, copied by transplant.py
  to 0x0800cc52): same code, its one call through the literal 0x080083c8, its own lock (0x0800bf7c, the twin of
  0x08bf2a48) and semaphore (0x08bf03f4), the same OS release 0x08e04aa0. build_keyshift_dsp.py reads all of this from
  the writer's code (the 700 writer's halfwords, pool loads / bsr masked) for both targets.
* `build_keyshift_dsp.py <route B app> <out> <stage 1 syms> <route B syms>`. The DSP code, the seven sites, the master
  tempo path and the stretcher are byte-identical in full, dsp and dspcpu.
* The pitch measures the same in the emulator as on full: +3.00 and +12.00 semitones; a -5 shift read -13 against the
  start segment (three near-equal spectrum peaks at -13 / -17 / -5, a louder section), but the -5 segment equals the
  full build's -5 segment at 0.0 semitones (correlation 0.72), so -5 is right.

## Independent of MASTER TEMPO (the CDJ-3000 behaviour)
* MAIN's MASTER TEMPO reaches the DSP as deck block word 1 bit 30 (0x40000000 = on). ks_blk sends a copy of the 8
  words; with a shift and MASTER TEMPO off it sets bit 30 in the copy (the DSP runs its master tempo path; reverse,
  pause and scratch stay the stock's decisions) and KS_WORD = 'KS' << 16 | 1 << 8 | shift ("forced").
* ks_dsp.c, forced: r = 2^(n/12) x SPEED / 2^20 (SPEED at least the stock's 5242), inv = 1 / r: the stretcher runs at
  SPEED x inv = 2^(-n/12) (<= 2.0, no limit needed), the source per block stays 16 x speed (tempo = the fader), the
  pitch = speed x 2^(n/12). Not forced: as before. The state has `forced` (0x11804ef8; ST_END 0x11804efc), the magic
  0x4b530003; holds are counted only for the frames the puller takes. DSP code 2248 B (0xc005a480..0xc005ad48; the
  DSP mod's lossless hooks keep room for it up to 0xc005ad68).
* ks_blk keeps word 0 (SPEED, the tempo setting) in VARS2 + 12 (stage 1's title does not read it, see findings,
  "The title's key on PAUSE").
* Host test: forced pitch = shift x speed exactly at 0.75 / 0.92 / 1.0 / 1.06 / 1.5 for -12..+12, tempo kept, no holds;
  the forced bit with shift 0 = the stock bit for bit. In the emulator, with MASTER TEMPO off and a shift the master
  tempo path runs (puller output with KS_WORD 0x4b5301xx); forced at 1.0 equals MASTER TEMPO on (0.0 semitones).
