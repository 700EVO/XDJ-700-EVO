# Route B: the MK2 engine (SH4) on the 700's own DSP program

Build: `zsh make.sh preload` (or `flac`; make.sh stages 20..24) -> `build/XDJ700M_8HOTCUE_PRELOAD_KEYSHIFT.UPD`; Combined:
variants `dsp` / `dspcpu`. Chain: hc4 input -> `src/mk2core/transplant.py` (MK2 DJcont engine, all 8 cues registered at
load) -> `src/mk2core/routeb.py` (this page) -> `src/failsafe.py` -> pack. Checks: `verify_transplant.py`,
`verify_pre8.py`, `verify_routeb.py`, `verify_failsafe.py`.

Why: the MK2 DSP program's start-up code configures the DSP's SDRAM for the MK2 board (32-bit bus, refresh 882, its
pin mux); the 700 has one 16-bit 32 MB SDRAM (ESMT M12L2561616A, IC302). Route B keeps the 700's own program and its
start-up code; `src/port8.py` only enlarges its slot tables to 9 (the MK2's block order). Never flash a build that carries
the MK2's DSP program: it bricked a real XDJ-700.

## Status
* AIFF / WAV and MP3: load, play, BPM / beat counter / MASTER; all 8 hot cues registered at load; pads A, D, E, F, G, H
  and BANK land exactly where the MK2-DSP build lands; per-slot status blocks identical to the MK2 DSP's for slots 1-8
  (positions, 150 pre-rolled frames each). Host-port traffic: route B writes exactly the same DSP words as the stock
  700 engine (AIFF); request descriptors for MP3 / AAC are field-for-field the stock engine's. PCM requests differ in
  one word (+0xc, frames to drop), which the 700 program mishandles at 44.1 kHz - see the freeze section (port8 H15).
* AAC: the requests are identical to stock (48 and 44.1 kHz); the emulator itself cannot decode AAC (the stock build
  answers E-8304 there too), so AAC playback is unverified. Every AAC load needs the MP4 reader's working area - see
  "The MP4 reader's working area".
* FLAC / ALAC: MK2-only request types (5 / 6). Without a decoder, ALAC files are refused (E-8305, at the open: see the
  last section) and FLAC files end in E-8302. The flac variant adds a decoder to the 700 DSP program (`src/lldsp`); a
  decoder on the main CPU is an option (`src/cpudec/README.md`, `CPUDEC_LOSSLESS=1`).
* Same results in the Combined `dsp` variant.

## The layout translation (`routeb.py`)
The SH4 reaches the DSP only through the host-port address register 0xb8040000, written by the MK2 HPI accessor
module (0x0931a840..0x0931e1a0, 58 small functions, each a twin of the 700's 0x08bf2bcc..0x08bf5d94) and two DMA
routines. The map (MK2 shared-block offset -> 700 / port8 address), measured from both engines' traffic:

| MK2 (`0x11837620` +) | 700 / port8 | what |
|---|---|---|
| `+0x000..+0x0fb` | same offset (`0x11837ba0` +) | header, per-frame transport, slot activate |
| `+0x110..+0x123` | -0x14 | set-cue command + 4 parameters |
| `+0x130..+0x147` | -0x20 | second channel |
| `+0x150..+0x167` | -0x28 | status words |
| `+0x168..+0xaaf` | port8's array `0x1183ad20` | 18 per-slot blocks x 0x84, bank 2 from block 9 |
| `+0xab0..+0x8993` | -0x550 (address +0x30) | tail: request descriptor, buffers, doorbell |
| `0x1183ffe4..` | same address | top words |
| `+0xfc..`, `+0x124..`, `+0x148..`, last 0x30 of the tail | a scratch area (0x1183aa00) | MK2-only words |

The scratch area (`DUMMY`, 0x70 bytes) is written by nothing but the MK2 engine's own word writes: zero in QEMU, the
DSP RAM's leftovers on the player.  `dsp_up` clears it through the host port right after
a good upload (the uploader returned 0: the DSP acknowledged its start), before the OS and any engine task run: HPIA =
address, HPID = 0 per word - the word write's register sequence without its OS semaphore (no OS yet).  `routeb.py` fills
`dsp_up`'s `L_dza` / `L_dzn`; after a failed upload (1, the failsafe's case) there is no host-port access at all
(`verify_routeb.py`).

* 56 fixed-field accessors: each DSP literal moves by the delta of the region its accesses fall in (39 literal words;
  one shared base literal keeps the header delta and its set-cue user's offset immediate moves instead, 0x114 ->
  0x100); 0x0931e17c's dormant mode word follows the 700 twin (0x11838c20).
* word read / write (0x0931a840 / 0x0931a8a4, address in r4): their 110 pool words point at `xl_rd` / `xl_wr`, which
  translate r4 (table-driven) and jump on. DMA routines 0x0934db8c / 0x0934e318 (address in r6, reached by bsr): their
  six-push prologue becomes a jump to `xl_dma1` / `xl_dma2`. The two block transfers 0x0931a906 / 0x0931a9c0 are dead.
* MK2-only descriptor words are not written (the 700 never writes them): MP3 / AAC requests +0x4 / +0x14, the
  compressed-input descriptor +0xb10.
* `verify_routeb.py`: every fixed-field accessor reads / writes the same DSP words as its 700 twin taken from the
  port8 app (the slot-block reader by the map: it numbers slots with N), the wrappers at every region boundary.

## MP3 and AAC: what was wrong (and what it was not)
A trace of the compressed-input protocol (the 700 DSP never consumed buffer slot 1, the MK2 feeder timed out and reset)
shows a symptom only. The DEC feeder tasks of both engines are twins (same slot toggle, same buffers, all helpers 1.0
twins) and the first buffer fill is byte-identical. The two real causes:
1. **port8 (DSP side)**: the enlarged slot tables must not be packed into "the unreferenced L2 gap" at 0x1182f000,
   which the MP3 decoder uses as working memory (DSP store watch on the stock program while an MP3 plays: ~500k stores/30 s
   from 0x1180484c, from 0x1182ea00 up). With the tables there the DSP never gets going; the port8 build with the 700's own
   engine hangs the same way (bisection: `tables` alone breaks it, `banks` alone does not). `port8.layout()` puts
   the tables only in memory that is free in every mode: their own old places (S8 / S9 / S3 / S1 / S4 / S5 / S2) and the
   unused shared stretch 0x1183a6a0..0x1183bde0 (S6, S10 + S11; the DSP word pair 0x1183aca8 and the status blocks stay
   clear). That stretch is the tail of input buffer 1 (below), so everything sits above 0x1183a9e0 (S10 0x1183b680,
   S11 0x1183b878, S6 0x1183b9e0, status blocks 0x1183ad20, route B's scratch area 0x1183aa00).
2. **transplant (SH4 side)**: the MK2 engine's M4A stream parser calls the MK2's MP4 box reader (0x0924a468..), which
   must not be mapped to the 700's twin (0x08b2c450). The twins differ in the info record they fill (the 700
   tests +0x5f where the MK2 tests +0x63, and the nested readers follow), so every M4A would fail before a request
   (E-8305, entries greyed). The family 0x0924a468..0x0924cda8 is copied (`fw.COPY`), its 30 calls mapped.
Emulator knobs for this kind of work: `CDJ_C6747_WATCH=lo:hi:max` (DSP stores, "DSPW"), `CDJ_FWTRACE=addr,...` (SH4 entries).

## The input end: the UI hung ~30 s before every track's end
* Without the fix, at about 30 s remaining the screen freezes and no key works any more, while audio and the engine go on
  (the context positions keep moving). Stock 700, port8 and the stock MK2 play the same file to the end. It hits where
  the input ends - the engine decodes about 30 s ahead, so the main CPU has read the whole file at about 30 s remaining.
* Cause (host-port logs of all three, PC samples over gdb): after the last chunk (doorbell 2) the MK2's feeder
  (0x0932295a) keeps re-sending its input command and reads shared +0xb14 through the word reader until its DSP sets it
  to 1; only then does it send the final command 0x03000100 (+0x1193, 1, 0x01000128 - the same one the 700's own
  feeder sends). The 700's DSP has no such word (the translation puts it at 0x11838164, which nobody writes), so the
  feeder spins forever at high priority and the UI task never runs again.
* Fix (`routeb.py` INPUT_END): `xl_rd` reads MK2 +0xb14 from the 700 DSP's own flag for it, the input state's "ended"
  word B14+728 = 0x11806bd8 (the AAC / MP3 wrapper sets it when it takes a chunk marked 2 or 3).

## Playback froze after a few hot cue jumps (port8 H15)
* Symptom without the fix (Bermuda = 44.1 kHz PCM with 8 stored cues): some seconds after the 4th-7th jump the position
  runs backwards by 10-20 s, the next jump still lands, then the position stops for good (screen and keys keep working).
  Timing-dependent.
* Not the pool size. The DSP keeps decoded audio in a pool of 6692 frames (4804 bytes each, list links at SDRAM
  0xc1f48b90, free head / tail / count at L2 0x1183b680 / 2 / 4, one 22-byte entry per stream at 0x1183b688 = S10's
  header and entries). The pool
  runs empty after every jump in the stock 700 too (the playing stream fills it, then frames are recycled), and that is
  harmless.
* Cause: the free list gets SHORTER than its count. In every frozen run the list ended while the count still said 89
  frames. A PCM request (descriptor 0x11838140: type, frames, 1, skip) can
  ask the DSP to drop its first `skip` frames: the chunk books frames - skip (b12 at 0xc0049d78, `count += b11 - b12`),
  and the frames it drops must not take a pool frame. The 700 program tests that (0xc004a058 `cmpgtu b12,a13`) only on
  its 48 kHz resampling path; at 44.1 kHz `[a0] bnop 0xc004a07c` (0xc004a020) jumps past it to the frame taker, so a
  dropped frame still takes a pool frame that the count does not book: one frame leaves the free list unaccounted per such
  chunk. After ~90 of them the list runs out early, the next chunk walks past its end (link[0xffff]), frames are linked
  into two lists at once (the backwards jump), and the stream lists break (the stop).
* Why only route B: the 700 engine always sends skip = 0. The MK2 engine sends skip = 1 for every backward (reverse
  buffer) chunk and for the first chunk of each hot cue pre-roll - the MK2's own DSP program runs the skip test on every
  PCM frame (MK2 0xc004b460). Measured (frames taken by the chunk walker vs frames booked): stock DSP + 700 engine
  91 / 711 chunks exact; port8 + MK2 engine 64 of 64 backward and 20 of 687 forward chunks one frame long; MK2 DSP +
  MK2 engine all exact.
* Fix (port8.py H15): the 44.1 kHz branch goes to the skip test 0xc004a058 instead of 0xc004a07c, as the MK2 program
  does. A no-op for the 700 engine (skip = 0). With it every chunk is exact (64 / 687) and the frame-list model replays
  785 pool operations with no mismatch.
* The 6692-frame pool with nine pre-rolled slots is therefore fine as it is: no hot cue pre-roll or reverse buffer is
  shortened.

## The MP4 reader's working area (all route B builds)
The MK2's MP4 parser (0x09395ec8) and sample reader (0x09396000) keep their sample-size / chunk tables and the file read
buffer in one static area at 0x0c36b64c: 0x8008 bytes for AAC, 0x70008 (448 KB) for ALAC. Only two literals point at it,
the rest of the code uses the pointers they store, so the transplant's private statics (`manual.PRIVATE_GLOB`, ending at
0x0c36c000) hold only its first 2.5 KB. Without more, every AAC load writes up to 27 KB over the copy of the next statics
block (MK2 0x0c3db600..); an ALAC load reads 453 KB through the rest of the dead core area into the 700's own code and the
CPU resets at the next call into it. `transplant.py` MP4_*: the area is a block of an OS fixed memory pool (the FLAC
build's pool block + 64 KB, or a pool of its own); the ALAC part is cut to 0x10008 (>= 55 KB of read buffer: the reader
re-reads from a packet that does not fit, and a 24-bit stereo ALAC packet is <= 24.6 KB). The init shim writes the block
and the sizes into the six pool words; without a block the sizes stay 0 and the MK2's own capacity check refuses .m4a
files. In builds without ALAC the ALAC size is not written: ALAC files are refused at the parse (E-8305) instead of
hanging at NOW LOADING. `verify_transplant.py` checks the words and mp4_set's table.

## Hardware: what the emulator cannot show
* The DSP start-up code and board set-up are the 700's own; port8 changes slot tables, immediates and the status-block
  place only.
* L2 placements were checked against DSP stores with MP3 and AIFF; the AAC decoder never runs in the emulator, so its L2
  use is unverified - the tables sit in places the stock program keeps for its own tables or leaves unused.
* With 9 slots the DSP pre-rolls more at load (16-bit SDRAM): timing on the real chip is unknown.
* Safety net: a DSP that does not answer the upload hands over to the emergency updater (USB recovery).

## 24-bit WAV / AIFF: E-8302 (000B) (24-bit delivered as 16 bit)
* Symptom without the fix: a 24-bit WAV / AIFF gives E-8302 (000B) on route B and the deck loads nothing afterwards; the
  stock 700 plays them.
* Cause: the SH4 writes each PCM chunk (4 CD frames) into the DSP's input buffer 1 at 0x118381e0..0x1183bde0 (buffer 2
  0x1183bea0..0x1183faa0, descriptor 0x1183bde0): 16 bit 9408 B (44.1 kHz) / 10240 B (48 kHz), 24 bit 14112 / 15360 B
  (HPI write watch). port8's S6 / S10 / S11, the status blocks and route B's scratch must not sit in the "unused" stretch
  from 0x1183a6a0: a 24-bit chunk overwrites all of them and the DSP stops. A 16-bit 48 kHz chunk (end 0x1183a9e0) also
  overwrites the first 832 bytes of anything at 0x1183a6a0 every chunk.
* No free L2 is big enough to hold everything above a 24-bit chunk (MP3 decoder memory 0x1182ea00..0x11834b0f, AAC
  0x11834c00..0x11837568). So: port8's tables and route B's words sit above the end of the largest 16-bit chunk
  (`port8.PCM16_END` = 0x1183a9e0; asserts in port8.layout() and routeb.py), and every route B build ends with
  `src/cpudec` in its PCM-only mode: a 24-bit WAV (PCM / EXTENSIBLE) or AIFF / AIFC 'NONE' is handed to the engine as
  the same container at 16 bit (rounded, deterministic triangular dither), so its chunks are 16-bit ones.
* The HPI write watch shows every data chunk ending at 0x1183a9e0 (48 kHz) / 0x1183a6a0 (44.1 kHz) and nothing else
  written in buffer 1 after the DSP program's upload. `verify_cpudec.py` checks the converted bytes on the SH-4
  interpreter. True 24-bit output would need the tables out of L2.

## Beat grids owned per DB reply

* Problem: a hot cue whose slot was registered two or more loads ago (AUTO LOAD OFF, CALL, or a carried pad) would play
  with another track's BPM, beat ticks, quantize target and loop lengths. The MK2 engine keeps each slot's analysis
  (AnaMgr pools, shallow 0x80c-byte copies) and on a switch reuses the slot's own grid - but route B's grid pointer was
  one of `grid_conv`'s two shared buffers, rebuilt by later loads. Also the reply's 700 grid (`msg+0x7c`) would never be
  freed (a leak of 0x14 + 16 x count bytes per load of a different file).
* Solution (`transplant.py`, `docs/MK2_TRANSPLANT.md` section 5): the MK2 model. `gc_own` gives every reply its own
  edbmalloc grid in the MK2 layout (registry GREG, 32 entries); the copied core's frees of a grid handle go to
  `gfree_a` (`A_free3`: a registered grid is marked released, anything else is never freed - a late second `A_free3`
  of a grid already freed cannot free it twice) and `gfree` (the two failed opens: released, or edbfree for their
  tables / previews); the sweep at the next reply frees it and its 700 grid once >= 2 `mirror_sync` passes followed,
  none is running and no context / pool / mirror / deck / waveform / `grid_conv` cache word still points into either.
  `grid_conv`'s buffers stay as the fallback (no memory, registry full). `init_shim`'s boot clear leaves BUSY alone.
* Same in the `dsp` (GRID_POOL=0) and `dspcpu` variants. `verify_transplant.py` checks it (70 checks, incl. the real
  copied AnaMgr code and preemption at every interruptible boundary of `gc_own`). What to watch in the emulator
  (addresses from the build's `.syms.json`: `greg`, labels `gc_own` / `gfree` / `gfree_a` / `go_sweep`): GREG's header
  (BUSY 0 between calls and right after boot, owned - freed bounded, grid_conv calls / full / no memory / A_free3 misses 0,
  BUSY skips not rising with every reply) and the edb heap object `0x0a4fbae4` (`+0x10` free bytes and `+0x14` live
  blocks stable, `+0x1c` rejected frees: none added by grid frees).

## Hot cue carry-over

* What (the XDJ-1000MK2's, HOT CUE AUTO LOAD off): a load keeps every pad; a pad holding the previous track's cue looks
  like an own one and its press is the plain cmd 1 into its slot - the engine plays that slot's track, the deck follows.
  Details: `docs/MK2_TRANSPLANT.md` section 7 (the last point).
* Route B side: nothing new in the engine, the DSP program or port8 - the MK2 DJcont's own switch (one cmd 1, no
  0x16 / 0x17, the position at once; INFO and the MK2 id follow within 0.11 s - the hc4 stub's latency, which sets
  how long pad presses wait after a switch). The code is in the shims (pre8 `co_*`, pe_jump's guards
  and `pj_for`, own8 `o8_keyon` / `o8_dlfill`) and in hc4 (`VAR_COHOOK` calls). `MK2CORE_CARRY=0` turns it off (the
  guards stay). FLAC (`MK2CORE_CARRYFLAC`, default 0): loading a FLAC track drops every carried pad (also the MP3 /
  AIFF / WAV ones), and a FLAC track's cues are never carried - so with FLAC in a set, carry-over only works between
  two non-FLAC loads; `MK2CORE_CARRYFLAC=1` treats FLAC like any other track. 24-bit PCM is carried (no
  type tells it from 16-bit; it uses the same cpudec file slots as FLAC).
* Guards: no press goes into a slot that is not
  registered for it - a CALL (registration through the deck's own queue) needs INFO = the model's track with no time
  limit; an own DELETE and the CALL conversion need INFO = the model's track too; no press while the deck's load
  waits for the engine (`0x0b6c4284`); the switch window opens when the carried press goes out (`o8_keyon`), so a
  cancelled or never-sent press opens none; a carried pad of the track the engine switched to is pressed at once (also
  in the load window before its cue list, and the second tap of a double tap); a load keeps a pad own only for a letter
  in the new model whose deck slot still holds that track's cue.
* Checks: `verify_carry.py` (run by `verify_pre8.py`) and `verify_padstate.py`'s hook
  cases. What to watch in the emulator: the CO block (syms `carry.co`: `+0x28` carried presses sent, `+0x2c` drops,
  `+0x30` validity drops, `+0x34` cancelled presses) and hc4's `VAR_FOREIGN` / `VAR_LOADED`.
* CUE after a switch: engine slot 0 keeps the previous track's CUE point after a switch - the stock MK2 too; CUE while
  playing then switches back as the MK2 does in PLAY MODE CONTINUE; in SINGLE it stays, as on the MK2 (own8 `o8_cue0`).

## Instant doubles

Loading the track a linked master plays (or a sync-on load of it, or holding BEAT SYNC (INST.D.)) asks the engine to
"start where the master is" (load command `+0x24` bit 30). The XDJ-1000MK2 load function `FUN_093430c0` then (a) reads
the master's beat from the PRO DJ LINK player table at `player x 292` - the 700's table has 284-byte entries (its own
twin `FUN_08c172ba`), so it reads a wrong word: the end of the track on the player, the cue in the emulator - and (b)
gives the load up quietly unless two DSP status words (700 `+0x12c` / `+0x130`, the playing stream's blocks ahead /
behind, copied into the header by the 700 DSP at every block step) are non-zero. `transplant.py` (`MK2CORE_INSTD`, on
by default): the four stride immediates `mov #73` -> `mov #71`, and the LINK branch's wait
loop offset `add #52,r6` -> `add #60,r6` at `0x0934388c`: the compiler reuses the stride register for the loop's word
offset (292 + 52 = MK2 `+0x158`), so the stride fix alone makes the loop poll `+0x150` = 700 `+0x128` (the DSP's free
block-pool count, never 0) - it never waits, and the accessor right after reads 0. With the offset fixed the loop waits
for the DSP exactly as on the MK2 and the give-up stays the MK2's. (Bypassing the give-up with a `bra` into the start
path starts the copy before anything has decoded.)
`verify_transplant` checks the offset, the give-up byte for byte, a register-reuse guard over the four stride sites and
the loop block on the interpreter; `verify_routeb` checks the polled word through `xl_rd` and the accessor against the
700 twins. The copy starts at the master's position (beat + 1 / 2); normal loads are unchanged.

**Sync phase lock after the copy.** The 700 deck runs the beat sync itself (`FUN_08d41db8`,
fed by the LINK beat packets). After a sync-on load / instant double with a phase error beyond about 10 ms its state 4
writes a phase-shift command (8) into the engine's request descriptor `*(ctx + 0x20)`, ctx from the pool word
`0x08d4250c`. Under route B that is the 700 ctx, whose `+0x20` is `mirror_sync`'s shadow descriptor (copied core ->
deck only): the command is lost, the follow state stays 6 and the phase loop never runs - the copy free-runs at the
master's tempo with its start error. `transplant.py`
(`MK2CORE_DESCFIX`, on by default): that pool word = the MK2 ctx, as the XDJ-1000MK2's twin word `0x0949017c`; 4 bytes,
no DSP change. Without it the copy drifts +27 ms/s and never locks, with it the state goes 6 -> 7 within
0.1 s and the loop locks. A residual of about +120 ms in the emulator is its route B rate deficit (decks play ~5-6 %
slow there; the stock controller's nudge settles where it equals that deficit), not a position-field meaning: GUI,
sync position and LINK beat packets agree in both engines.

**Start beat of the copy.** After the wait, the MK2 load function's sync-master loop
(`0x09343d1c..0x09343e44`) reads the master's beat N from the LINK player table (`+0xa0`, 1-based as in the status
packet), seeks to grid entry `N + 1` (`mov r10,r12; add #1,r12` at `0x09343d3e` / `0x09343d40`; the grid is 0-based,
entry k = beat k + 1) = beat N + 2 (usually a no-op: the request record's first seek `0x09343774` went there already),
keeps N in the slot `r15+0xc8` and the start wait (`0x09343f32..0x09343f88`, 2-tick sleeps, bound one beat in ms
iterations) starts the copy when the table beat is no longer N, i.e. as the master crosses beat N + 1. The stock MK2
parks there too, but its DSP does not move until the master reaches the park point (both decks' beat packets in the same
ms, 0.00 beats apart). The 700 DSP under route B plays from the park point at once: the copy runs exactly
one beat ahead (bar boxes one apart right after every instant double and sync-on LINK load of the master's track).
`MK2CORE_IDSTART` (off by default; the loop and its park target stay the MK2's) starts the wait when the table beat
is past N + 1 (the master reached the park beat N + 2): `0x09343f3a..0x09343f48` `add #-0x3c,r0 / mov.l @(r0,r15),r6 /
add #1,r6 / mov r2,r0 / cmp/eq #-1,r0 / bt start / cmp/hi r6,r2 / bt sleep10+start` (copy `0x080357fa`), and the bound
`0x09343f18` `shlr r2` -> `nop` (copy `0x080357d8`; 2 beats, the wait then lasts up to ~2 beats). The same exits as the
MK2 (no master beat at once, the 10-tick sleep, the bound, the sync master changing). Corner cases that differ: a table
beat going back during the wait (the master jumps / loops) no longer starts the copy (it waits for the park beat or the
bound); with no beat in the slot a table beat 0 waits for beat 1. 18 bytes, no DSP change. `verify_transplant` 'idstart'
checks: the copied loop = the MK2's on the interpreter (9 cases) and the copied wait against a model (12 cases; the MK2's
own wait against the MK2 model), mutants. It is off because of the hold below.

**The hold at the start (`MK2CORE_HOLDSYNC`, default 1).** The cause of the copy starting one beat ahead is not the start
wait: the copied MidManager `FUN_09332b70` asks the deck's play-status getter `0x08d4d760` (MK2 twin `0x094997c4`) right
after the engine started the copy, and that getter reads the request descriptor through the 700 ctx (`+0x20` =
`mirror_sync`'s shadow, last copied before the start). It answers 1 (parked), not 2 (playing), so the deck's sync callback
`FUN_08d42af4` (MK2 `0x09490764`: copy one beat ahead of the master -> 'wait', follow state 5 until the master reaches
the park point - the stock MK2's hold at every start) is skipped and the copy plays from the park point at once.
`MK2CORE_HOLDSYNC`: the copied pool word (MK2 `0x09332e28`) -> `sync_08d4d760` (`mirror_sync`, then the getter), so the
getter sees the engine's own state as the MK2's twin reads its live descriptor. The result: state 5 at every start,
released at the master's crossing, aligned at 120 / 145.2 BPM, SYNC off / on, the master looping 1 / 2 beats; with
`MK2CORE_IDSTART=1` on top the copy is one beat BEHIND (the hold plus the extra beat of wait). So `MK2CORE_IDSTART` is **0
by default** (the MK2's wait bytes). `verify_transplant` 'holdsync' checks (the copied word, the
template, the interpreter run against the stock MK2's `FUN_09332b70`, the mutant, and the two defaults read from
`transplant.py`).

## The renew table, the shadow fixes and the mirror_sync race guard

Three knobs in `transplant.py`, all default 1; all three 0 = the HOLDSYNC build's bytes (the s20 / s21 images identical).
The wake-up and post-API syncs (SYNCALL / SYNCPOST) are not built; only SYNCGUARD is.

**`MK2CORE_SLOT9` (`slot9.py`): the MK2's 9-slot list-renew table.** When a TAG LIST / History / playlist edit moves or
removes a track a deck or a hot cue holds, Tot_MInfoRenewTASK's five writers (`FUN_08d95110` / `95b9c` / `962a4` /
`97054` / `97370` = MK2 `FUN_094f29e8` / `32e4` / `386c` / `44a0` / `4754`) post per-slot decisions {flag, new list
position}, {flag, new count}, {flag, C} through a handshake (state 1 -> 2 -> 3 -> 4 -> 0) to the copied list-flag walk
(`FUN_09312f76`), the copied core handler (`FUN_093441d8`, which renews the slot records) and LEAD2 `0x08d4e030` (the 700's
copy of MK2 `0x0949a150`: stop the deck when the current slot's track left its list). The MK2 keeps 9 entries (slot 0 =
the track's own, 1..8 = A..H) at `0x0c7a4614`; the 700 writers fill 4 at `0x0a8be3a0`. Without it the walk reads the 700's
4 (LIST_SCAN), the handler a private 9-entry copy nothing writes (no slot record is ever renewed on route B), LEAD2
indexes the 4-slot area by the current hot cue (D..H land on the deck record and beyond).
* T9 = that private copy, `RAM(0x0c7a4614)` (`0x08c061f4` in the current layout), made live: the walk keeps the MK2's
  words (T9, `mov #5`: T2 + 9 slots + a 10th entry, a 0x18-byte zero pad after T9 that nothing lays out or points at),
  LEAD2's base pool word `0x08d4e1d8` -> T9. Table 2 (the deck record `0x0a8be400`) stays.
* the gate `FUN_08d96c44` (= MK2 `FUN_094f401e`): its switch 1..3 -> the MK2's range 1..8 (15 halfwords at `0x08d96c4c`).
* the two 'anything to renew' predicates `FUN_08d95a26` / `FUN_08d97ca0` (MK2 loops 1..8): `rn9_pa` / `rn9_p5` on their
  gate pool words, active on the slot-3 call only, OR slots 4..8 into the caller's accumulator.
* the writers' `state(3)` call -> `rn9_w1..5` -> `rn9_fill`: a staging copy T9' in RAM gets slots 0..3 from the 700's
  area (unflagged pairs {0, 0}, as the MK2's clear leaves them) and slots 4..8 by each writer's MK2 loop rule over own8's
  9-record mirror (W1 media match, W2 kinds not 5 / 0x17 / 0x28 / 0x16 / 0x32, W3 media against the carried req[3] -
  the previous loaded record's +0, the MK2's own quirk - and {1,0,1,0} on B == 0, W4 {1,0,1,0}, W5 kind 7 or hi 5 +
  the C function's {1, buf[1]}); one call-free 54-word copy publishes T' into T9 just before `state(3)`, so T9 never
  shows a partial pass. W1 / W3's media parameter is stashed at their slot-3 gate calls (`rn9_s1` / `rn9_s3`, a `jmp` to
  the callee with the writer's pr). RAM: the RN9 block, 0x128 bytes after the carry-over block (`ram_end`
  `0x08c1be10` -> `0x08c1bf38`). Registers: r8..r14, MACH, MACL, GBR, PR kept (indexes by shifts, no mul); 20 bytes of
  stack in the writer entries, 12 in the predicates.
* A3: the core's hot cue notification bytes (MK2 `0x0d5ae824` / 5, the copied writers' pool words) -> the deck's own
  `0x0b6c3d48` / `0x0b6c3d49`: the 700's consumer `FUN_08d3c198` runs again (current hot cue from the engine, the loop
  info of the slot) behind `sync_08d4b0bc` (its setter pool word `0x08d3c3a8`; it reads the o8 mirror right after the
  core wrote it, the MK2's twin `FUN_09487cd4` reads live). Known difference, not built: the MK2 consumer also runs
  `0x09482984(0)` and `0x09482bb0(0, ...)` (slot-0 state {1, 1, 0, a80f9a9c +0xc..+0x14} + the track id) on byte A; the
  700's `0x08d3781c` does its own version (tid[0], `0x08d3c590(0)` = MK2 `0x09488472(0)`), the rest is unmapped (an
  open question).
* F2': LEAD2's record getter pool word `0x08d4e1dc` -> `sync_08d2e214`: the compare reads fresh state, where the twin
  reads the live ctx.
* DSP: nothing changes (G0: the copied sender writes the type + desc +0x78..+0x8c only; slots 4..8 never reach a DSP, on
  the MK2 either). Commands 0x99 / 0x98 now carry real values for slots 0..3 (the MK2 DSP code port8 runs stores them).
* P-NEG (the current hot cue -1), settled by route (b): T9[-1] reads {0, 0} on route B (no word points there, the
  copied statics end below it) and the MK2's table[-1] (its control struct +0x10 / +0x14 = its deck context +0x1500 /
  +0x1504, stored only by its deck init, with 0) is 0, so both decide 'no flag'. Route (a) holds for every 700-side
  setter call (constants 0, extu.b, byte A - 1 behind its zero test, the current hot cue itself, own8's pad loops 1..8,
  hc4's letter + 1) but not provably for byte B (`(B & 0x7f) - 1`, B = the core's slot + 1 from its request record
  ctx+0x1f4, fed from a DSP status record): a 0x80 there would set -1 on both machines alike.
* `verify_slot9.py` (33 checks): static facts above (loader sets, r4, the CFG r8 check of the stashes, the shims'
  discipline, the publish, P-NEG, the MK2 writers' loops, A3, F2', the G0 guard, the old area) and the interpreter
  against the stock MK2: T1 gate, T2 the five writers from their entry to state(3) (300 seeded states each + crafted
  cases: T9 byte for byte the MK2 table, T2 flags / values, T9 untouched before the publish, registers), T2b rn9's rule
  engine = the stock slot blocks, T3 predicates, T4 walk (33 flags + the pad), T5 LEAD2 + F2' (stale mirror), T7 / T7c
  A3, T8 the chain.

**`MK2CORE_SHADOWFIX` (needs SLOT9): F1 / F3 / F4.** F1: the 0x40f load start `FUN_08d3a0ec` (reads ctx +0x394 / +0x3cc
/ +0x340 / +0x390 and the shadow descriptor) behind `sync_08d3a0ec` (co_ldhook's literal `L_lhfn` on carry builds, the
pool word `0x08d31e7c` otherwise). F3: ctx status set B `+0x3f0..+0x424` (12 words, `ctxmap.SETB`; the entry pointers
`+0x3f8` / `+0x3fc` through `grid_back`; 4 more `gc_refs` words) - not mirrored without it, so beat-in-bar 0 / beat index
0x1ff / LINK beat 0 while `+0x3cc` is 1 (every armed jump / seek / load). F4: the SlipBack Tr `+0x430` <- MK2 `+0x4ec`
(the renew writers' decisions). The mirror: 131 -> 144 words. `verify_transplant` 'shadowfix' checks.

**`MK2CORE_SYNCGUARD`: `mirror_sync` v3.** pr, r1..r8, MACL, MACH pushed (`grid_back`'s `dmulu.l` no longer changes the
caller's MAC); three masked sections, each with its own `stc sr,r7` (the caller's SR is never held across the word
phase): the prologue (BUSY + 1, stamp = PASS + BUSY), the whole 24-byte tail merge as one run (an interrupt wake plus a
same-byte deck write could be lost between a byte's load and its store; +0x14ec could tear), and the end (another
mirror_sync started meanwhile -> GREG +0x28 + 1 and the tail + words again, 3 passes in all; budget used up -> GREG
+0x2c + 1). Masked runs 8 / 289 / 14 instructions; stack peak 72 bytes (+32 at every caller: the stack rule below).
Interrupt levels: the kernel masks to IMASK 10 and no source is above 10, so IMASK 15 holds off the same set.
`verify_transplant` 'syncguard' checks (SR discipline, counters, no FPU, the levels; on the interpreter SR exact for
IMASK 0 / 4 / 10, registers / MAC, the races - tail lost 0, stale words 0 - and the counters 0 / 0 and 2 / 1).

**The renew task's stack.** Tot_MInfoRenewTASK has 0x400 bytes (its MK2 twin 0x800). rn9 deepens every path
below the gate / resolver / C function by 20 bytes; SYNCGUARD deepens every `mirror_sync` caller by 32. The rule:
the stock high-water + 20 + 0xe0 (the kernel's interrupt context save) <= 0x400, measured in the emulator
on a SLOT9=0 and a SLOT9=1 build (raising the stack to 0x800 would be a stock task-table change).

**`MK2CORE_LIST8` (default 1): the GUI deck-slot list 8 entries wide, the XDJ-1000MK2 way (`list8.py`).** Without it a
hot loop on D..H plays but draws no loop section on the detail / PERFORM waveform. The 700 GUI draws that section only
from its deck-slot list: the cue message handler `FUN_08dc5124` (0x08dc539c..) fills 3 entries {+4 flags, +8 in, +0xc out}
at `0x0c0cca48` from deck slots 1..3, flag 8 when the slot is a loop (`FUN_08d4d0f2`), the player state is not 6
(`FUN_08d4cf68`), the loop is active (`thunk_FUN_08d3ba02`, `0x0b6c3d4c`) and the slot is the current hot cue
(`FUN_08d4b0ca`, `0x0b6c41dc`); the frame builder `FUN_08db5e6a` copies them to `0x0ba6d0f0` and its deck-slot pass
`FUN_08db4d30` (pool word `0x08db6374`, read by the jsr at `0x08db629c` only) ORs column flag 8 over in..out (out <= the
column count `0x0ba3c050`, in < out), which `FUN_08dc39b6` / `FUN_08dc2754` paint orange. The XDJ-1000MK2 has the same
chain 8 wide: handler `FUN_09538264` (slots 1..8, list `0x0e31f4cc`, 0x80 bytes; flag 8 from the twins `FUN_09498b68` /
`FUN_09498eac` / `FUN_09496c24` / out != -1), builder `FUN_09520c72` (0x09520e34: 8 entries, the same column rule).

The 700's GUI block `0x0c0cca2c`
(0x11c B: header +0..+0xb, current-loop record `0x0c0cca38`, list `0x0c0cca48` 3 x 0x10, memory cue list `0x0c0cca78`
10 x 0x10, hot cue list `0x0c0ccb18` 3 x 0x10) and its frame copy (`0x0ba6d0dc` header, current record `0x0ba6d0e0`, list
`0x0ba6d0f0`, memory cue list `0x0ba6d120`, hot cue list `0x0ba6d1c0`, between the 101 x 16 marker list `0x0ba6ca8c` and
another structure at `0x0ba6d1f0`) have no room for 8 entries; the MK2's twins are the same structure 8 wide (GUI block
`0x0e31f4ac`, list 0x80 B; frame copy `0x0daac9b4`). Every reader / writer of `[0x0c0cca38, 0x0c0cca78)` and
`[0x0ba6d0e0, 0x0ba6d1f0)` is accounted for (whole-image word scans of the stock 700 and a dspcpu build, aligned,
unaligned and mirror aliases; Ghidra's constant-propagated xrefs; every loader of every pool word): the init
`FUN_08dc4d64` (fall-through from the clear `FUN_08dc4d4c`, called by `FUN_08dc4dda` on every message), the handler
`FUN_08dc5124`, the alternate handler `FUN_08dc57d8`, the frame builder `FUN_08db5e6a` (copies, the frame clear at
`0x08db68c8` = memset(current record, 0, 68 x 4) over current record .. hot cue list, its passes) and the deck-slot pass
`FUN_08db4d30`. So the current record + list move as one packed unit G (0x90 B, MK2 packing) and the whole frame copy
moves as F (0x160 B: current record F+0, list F+0x10, memory cue list F+0x90, hot cue list F+0x130 - the memory -> hot cue
distance stays 0xa0), both in the transplant RAM block after RN9 (dspcpu: G `0x08c1bf40`, F `0x08c1bfd0`, block end
`0x08c1c130`; the gap up to RAM_STRAY_FLOOR `0x08c1e2b6` is zero with no symbol in it). The header words stay
(`0x0c0cca2c..+0xb`; `0x0ba6d0dc`, also read by Tweaks stage 14 at `0x091e850c`); the old ranges become dead (the GUI clear
still clears its part). Changes: 19 pool words (every old value and loader set asserted), 5 immediates - handler
`0x08dc539e` mov #3,r11 -> #8 (slots 1..8 = MK2 `FUN_09538264`), init `0x08dc4d6c` mov #1,r4 -> #4 (8 entries, 2 a turn =
MK2 `0x09537ccc`), builder copy #1 `0x08db6018` #16 -> #112 and copy #2 `0x08db609e` #48 -> #32 (= the MK2's 16 + 0x80;
one 0x80 copy cannot be a `mov #imm`), frame clear `0x08db68c8` #68 -> #88 (0x160) - and the pass pool word `0x08db6374`
-> `l8_pass` (shim area, last): `FUN_08db4d30` for entries 0..2 as stock (from F+0x10), then the stock
loop-section rule for entries 3..7 with the 101-marker cap (= MK2 `FUN_09520c72` 0x09520e34's 8 entries). The handler
brings in for D..H the record / track-key compare (own8's `mra` + i x 0x68 via
`FUN_08cfb406` / `FUN_08cf9748`), the kind 0x17 case (own8's 8-slot table) and the track-length clamp of in / out; and the
entries are snapshotted by the handler (as the MK2's) instead of read live each frame. Unchanged and asserted: the GUI
clear size (71 words), `FUN_08dc57d8`'s 3-slot loop (no MK2 twin), the stock pass's bound 3 and cap, the hot cue list
pass bound and the handler's A..C hot cue walk. Not ported (no 700 twin): the MK2's REC-time OR path / flag
0x80 (`FUN_09498cec`: the 700 deck getter block `0x08d4cf68..0x08d4d174` matches the MK2's function by function except
that one; no stride-108 table in the 700; the MK2 builder never reads 0x80), the MK2's entry colour word +0 and its D..H
column marker bits (the 700's column flag word is 16 bits with no free bits; Tweaks stage 14 draws the D..H letters), its
previous-state block `0x0e31f66c`. No DSP program / start-up / EMIF / SDRAM change; no PANL. `verify_list8.py` (13 checks:
V1..V11 + V8 static; V7 = the handler loop on the interpreter, 441 states against the MK2 rule as mapped, V8 = `l8_pass`
against the stock pass's own columns, 452 states) with 25 binary / syms mutants, all caught; `verify_slot9` (RN9 end ->
G), `verify_transplant` (the list8 sites and immediates as listed hooks). `MK2CORE_LIST8=0`: no list8 changes.

## An unplayable NEXT list track fails the load (MK2CORE_NBNONE)
* Symptom without the fix: Bermuda (16-bit AIFF) with a hot cue in its last ~1.2 s, loaded from [TRACK], shows
  E-8305 UNSUPPORTED FILE FORMAT and does not load. The same stick from a playlist loads; the stock 700 fails the same
  way; the stock MK2 loads it.
* Cause: the fill job's forward walk (MK2 FUN_0932599a, GETTRACK pos + 1 at 0x09326006, MK2CORE_FWDWALK) pre-opens the
  next list track in the same stream context during the load once the preloaded region reaches the file end. If the next
  row is ALAC (Bismarck Nite), its parse fails ("[ERR]ALAC:maxFrameByte", -2 -> -21) and the stream's error becomes the
  load's ("DJcont ErrEnd E8305").
* Fix: cpudec (lossless) refuses an ALAC .m4a that is not the track being loaded at the open (`mp4_alac`,
  src/cpudec/README.md), and `transplant.py` NB_FILL turns the
  walk's failed-open branch (0x09326070) into its own no-next-track path (0x09326d5c): the end of the list, play stops at
  the track end. NB_SKIP does the same for the directional job's forward no-file skip (0x0932910a). Knob MK2CORE_NBNONE
  (default 1). With the refusal alone the load fails with E-8302 (3620), the walk's open-failure error.
* Still the MK2's (and stock 700's) way: a next track that opens but whose parse fails (a broken file, a rate the
  parsers refuse) still fails the load. A direct load of an ALAC track still shows E-8305: the refusal is skipped
  while the deck's load message names an ALAC track (cpudec `vf_alac_load`); lossless (dspcpu) builds only.
