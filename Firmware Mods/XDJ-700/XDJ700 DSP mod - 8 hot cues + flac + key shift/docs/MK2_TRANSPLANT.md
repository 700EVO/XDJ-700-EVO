# The XDJ-1000MK2 audio engine in the XDJ-700 (the "mk2core" route)

Goal: all eight hot cues pre-rolled in the engine at track load, so every pad press is instant - the way the XDJ-1000MK2
does it. The 700's engine (the DJcont SH4 module + its C6747 DSP program) is built for 4 cue slots; the MK2's is built
for 9. The SH4 part of the 700's engine cannot be enlarged by binary patching (see `SH4_MIDMANAGER.md` /
`NINE_SLOT_RECOMPILE_SPEC.md`), so this route **moves the MK2's whole DJcont module into the 700 app** and rewires the
700 deck to it. The DSP side is the 700's own program enlarged to 9 slots (port8, `ROUTE_B.md`). Never run the MK2's
own DSP program on a 700: it bricked a real player.

Build: `make.sh` runs the generator `src/mk2core/transplant.py` (+ `pre8.py`, `own8.py`) as stage 20 and route B
(`routeb.py`, `ROUTE_B.md`) as stage 21, on top of the 8-pad UI ("hc4"); the Combined project runs the same stages for
its variants `dsp` / `dspcpu`. The generator's `ROUTE=mk2core` mode (the MK2's own DSP program) is refused by make.sh;
`src/brick_guard.py` checks every final app. Verifiers: `src/mk2core/verify_transplant.py`, `verify_pre8.py`,
`verify_own8.py`, `verify_routeb.py`, `src/verify_upd.py`.

## 1. What is copied
`fw.py` COPY = three MK2 spans, copied byte for byte (relative branches and literal pools stay valid; each span moves
by a multiple of 16):
* `0x0930f744-0x0934e5b4` DJcont core: MidManager, InBufMng / InBufMngSub, InBufFile, TxDsp PCM / DEC, DspIsr, DbComm
* `0x0938504c-0x0938c5a4` the stream parsers it needs, `0x09393394-0x09398358` the decoder layer
* `0x0924a468-0x0924cda8` the MP4 box reader family (copied, not mapped to the
  700's twin 0x08b2c450: that twin's info record differs (+0x5f vs +0x63 ...), which would make every M4A fail with E-8305)
* one function copied whole with its far pool rebuilt (`SINGLE`), the DJcont strings / OS object tables (rodata
  `0x080966e0..0x08097500` + referenced objects), and, in the generator's `mk2core` mode only (make.sh refuses it), the MK2 DSP program (L2 + DDR blobs,
  `0x08001000..0x08088af0`).

Layout (compact): the 700's own DSP program area `0x08001000..0x0806dc30` and its own
DJcont core `0x08be8d6c..0x08c2125c` are dead once rewired (section 3) and zeroed; the copied code (`0x08001000..`),
the shims, the rodata and the second beat-grid buffer go into the first, the RAM block (MK2 .bss
`0x0b5dd410-0x0b5f105c` -> MK2 context `0x08beadb0`, the private statics of the copied library code, grid cache and
first grid buffer, mirror shadow, PRE8 state) into the second. Only the DSP program goes after the input
image (`MK2CORE_DSP`, default the next 64 KB boundary; make.sh pins it at 0x09300000, a value from the caller's shell is
refused there): the startup code (`0x08000804`) is the only caller of the DSP
uploader `0x08c3777c`; its literal `0x080009f0` -> `dsp_up`, which uploads and then clears the program area through
the uncached alias, so RAM that other mods use above the image after boot (Combined: the Filter's, the LINK buffer)
starts zeroed as without this stage. The image grows by the DSP program only (the app flash ceiling is `0x7E0000`).
The RAM block does not go after the image: in Combined that RAM would overlap BUF2EX, the LINK buffer and MYLIST.
Route B puts the port8 DSP program at the same `MK2CORE_DSP` address. `MK2CORE_GRID_POOL=1` (Combined `dspcpu`): beat-grid
buffer 1 goes into the MP4 area's OS pool block, leaving the rest of the dead DSP area for src/cpudec (stage 23).

Options for chaining (Combined stage 20): `MK2CORE_HC4_SYMS` = the 8 hot cue stage's symbols (otherwise
`<input>.syms.json`), `MK2CORE_QV` = the Tweaks QUANTIZE BEAT VALUE word: v (0 = 1 beat .. 3 = 1/8, the MK2's encoding)
-> divisor 1 << v in `+0x62` / `+0x60` (section 6); that stage's own hooks are in the 700 engine, which goes.
With `MK2CORE_QV` set, transplant also requires it to be `0x091e4000` (`QBV_QV`) and the stage-11 bytes
`0x091e408c..0x091e4200` to match the pinned SHA-256, then zero-fills them (SITE_TAB, qb_conv, C_qv .. C_convert:
QBV's dead converter). QV, LABEL / VALS / NODE_LIST and qb_info.. stay. A moved or changed stage 11 page stops the
build.

## 2. Relocation (`inventory.py`, `mapping.py`, `manual.py`)
`sh4trace.py` (own recursive-descent tracer; Ghidra misses far-jump targets and task bodies) finds every 32-bit literal
the copied code reads; `inventory.py` classes each (code / rodata / bss / ext / glob / dsp / const) and
`transplant.py` rewrites it: code / rodata -> the new copy, bss -> the RAM block, **ext** (MK2 functions outside the
copy) -> the 700 function that does the same (`mapping.py`: twin functions, call-alignment votes, literal votes, anchor
windows; `manual.py` for the hand decisions, each with its evidence), **glob** (MK2 RAM outside the copy) -> the 700's
counterpart or a private zeroed copy. Stubs for the parts the 700 lacks (FLAC / ALAC helpers -> fail, DbComm-only
setters -> nop).

A private static reached only through pointers is invisible to this: the MP4 reader's working area (MK2 `0x0c36b64c`,
AAC 0x8008 bytes, ALAC 0x70008; two literals, the rest via stored pointers) is not covered by it, so it lives in an OS
pool block set up by the init shim (`transplant.py` MP4_*, `ROUTE_B.md`); without it AAC / ALAC loads write past the
area. In the preload build the ALAC size word stays 0 (no ALAC decoder), so the MK2's own check refuses ALAC files
(E-8305); the flac build sets `MK2CORE_ALAC=1` and the decoder is on the DSP (`src/lldsp`). cpudec refuses an ALAC .m4a at
the open already, and `MK2CORE_NBNONE` makes a next list track that fails to open = no next track (`ROUTE_B.md`).

## 3. Rewiring the 700
* **API**: the 700 deck calls 50 DJcont entry points with its own context pointer `0x09d24340`. Every literal word
  pointing at one of them -> a shim that refreshes the mirror (below), swaps the old context pointer for the MK2 one in
  r4..r7 and jumps to the MK2 counterpart (signatures match). `reach.py` lists the pairs; only two MK2 entry points
  are never reached from the 700 (a routing flag and a grid lookup).
* **Boot**: the two DJcont init literals -> `init_shim` (clears the RAM block, MK2 init, first mirror) and the MK2's
  second init. The 700's own DJcont tasks are never created.
* **DSP**: the uploader's blob pointers and size literals -> the MK2 program; the DSP version getter -> the MK2 header.
* **vfs**: the "is the caller a DJcont task" check reads the MK2 task ids.
* **Dead code**: the 700's DJcont core `0x08be8d6c..0x08c2125c` and its DSP program `0x08001000..0x0806dc30` are no
  longer referenced by 700 code (verifier; in Combined no other stage's code calls into them either: QUANTIZE BEAT
  VALUE's site table only holds old-core return addresses, its convert call is an API entry and is redirected); they
  are zeroed, then reused (Layout).

## 4. The mirror (`ctxmap.py`, `mirror_sync`)
The 700 deck also reads the old context directly (census `sh4_midmgr_census.txt`). `mirror_sync` keeps it a 700-layout
mirror of the MK2 context and runs before every API call, before every engine reply reaches the deck (`ack_wrap`) and
before the one 700 deck callback the MK2 core calls that reads it (`SYNC_BEFORE`: the status publish `0x08cf9e88`).
* head `0x00..0x3c` same layout; status block `0x100..0x44b`: per-word map from decompile alignment
  (`fieldmap_votes.json`, >= 2 votes / >= 60 %) + overrides; the beat-grid words `+0x3a8`, `+0x35c`, `+0x360` are
  translated back from the MK2-layout grid copy (`grid_back`).
* slot records: 700 2 banks x 4 x 0x68 at `+0x44c`, MK2 2 x 9 x 0x80 at `+0x508`; index = slot (0 = memory cue);
  `+0x00..+0x57` alike, the MK2 inserts 6 words at `+0x58` (`+0x58` = the cue in ms), so 700 `+0x58..+0x67` = MK2
  `+0x70..+0x7f`. Array B: 700 `+0x7b4` / 0x44, MK2 `+0xe58` / 0x50, `+0xc` inserted after `+0x30`.
  The own8 build does **not** copy these 4-slot arrays (`ctxmap.OLD4`, cleared by `own8.layout()`): every reader reads
  own8's 9-slot copies (section 7), so `mirror_sync` copies 131 words core -> deck (2 x 4 x 26 record + 2 x 4 x 17
  array B words are not copied; the head, the status block, `+0x20` and the grid words are) and the 4-slot area
  `+0x44c..+0x9d3` is never written. The MK2 deck reads its engine's 9-slot records directly, with no mirror at all.
  Interpreter: 5528 instructions per `mirror_sync` (`verify_own8`). Debug: `MK2CORE_MIRROR_FILL=1` (make.sh refuses it)
  builds a `mirror_sync` that ends with `o8_fill`, 0xA5A5A5A5 over those 344 words, so a reader that was missed sees
  poison.
* **the tail** `0xa84..0xa9b` (MK2 `+0x14e8`) is written by the deck AND by the engine (loop / beat bytes `+0xa8d`,
  `+0xa90`, `+0xa92`, `+0xa95`, `+0xa96`): merged byte by byte against a shadow of the last synced bytes (the side
  that changed wins). One-way word copies break beat loops (they never wrap).
* `+0x20` -> a 700-layout shadow of the request descriptor (`0x09d28b04`): 700 `+0x00..+0x87` = MK2 alike,
  `+0x88..+0x17f` = MK2 `+0x9c..`; its analysis-block pointers (`+0xc0/+0xc4/+0xec/+0xf0`) -> a shadow analysis block
  (`0x09d29164`; 700 `+0xfc..` = MK2 `+0x100..`, grid `+0x104` = MK2 `+0x108` translated back).
  The shadow is copied core -> deck only, so a deck WRITE into it is lost at the next sync. The one deck writer is the
  beat-sync state 4 of `FUN_08d41db8` (`0x08d42376..0x08d423c4`: phase-shift command `+0x40` = 8, direction `+0x44`,
  `+0x48` / `+0x4c` through the helper `0x08c1f6c2`). It takes its context from the pool word `0x08d4250c`, which holds
  the MK2 ctx (`MK2CORE_DESCFIX`, default 1), so the command reaches the engine's live descriptor, as on the
  XDJ-1000MK2 (its twin pool word `0x0949017c` = its own ctx). With the 700's ctx the follow state stays 6 after a
  sync-on load / instant double with an initial phase error beyond ~10 ms and the phase loop never runs (the copy
  drifts). The word's two other users pass it to the API shims (compare-and-replace: the MK2 ctx passes through).
  `verify_transplant` 'descfix' checks.
* **The LINK start's wait** (`MK2CORE_IDSTART`, default 0 = the MK2's bytes): the load function's sync-master loop
  parks the copy on grid entry `master beat N + 1` (= beat N + 2) and the start wait starts it when the table beat
  leaves N (the master's next beat). Route B's DSP plays from the park point at once (the MK2's waits for the master),
  so the copy would start one beat ahead. With `IDSTART=1` the loop stays the MK2's; the wait `0x09343f3a..0x09343f48`
  (copy `0x080357fa`) starts when the table beat is past N + 1 (the master at the park beat) and its bound
  `0x09343f18` doubles (`shlr r2` -> `nop`). An `add #0,r12` in the loop instead is
  one beat behind when the master crosses its next beat during the seek. `verify_transplant` 'idstart' checks; details in `ROUTE_B.md`.
* **HOLDSYNC** (`MK2CORE_HOLDSYNC`, default 1), the real cause of a start ahead: the copied MidManager `FUN_09332b70`
  asks the deck's play-status getter `0x08d4d760` (reads the descriptor through the 700 ctx = the shadow) right after
  the engine started the copy. A stale shadow says 'parked', so the deck's sync callback (the MK2's hold: follow state
  5 until the master reaches the park point) never runs. HOLDSYNC points that copied pool word at `sync_08d4d760`
  (`SYNC_BEFORE`: mirror_sync, then the getter). With it the IDSTART wait would add a second beat, so `MK2CORE_IDSTART`
  stays 0 (the MK2's bytes).
* **More syncs of the same template**: `sync_08d3a0ec` (the 0x40f load start, through co_ldhook's literal;
  `MK2CORE_SHADOWFIX`), `sync_08d2e214` (LEAD2's live-ctx compare) and `sync_08d4b0bc` (the A3 consumer's setter; both
  `MK2CORE_SLOT9`), each installed on its own word only (no copied word remapped). `MK2CORE_SHADOWFIX` adds status
  set B (`+0x3f0..+0x424`, `ctxmap.SETB`, the two entry pointers through `grid_back`) and the SlipBack Tr `+0x430`
  (<- MK2 `+0x4ec`): **144 words** core -> deck. `MK2CORE_SYNCGUARD`: mirror_sync v3 (the whole tail merge masked as
  one run, a redo of up to 3 passes when another mirror_sync started meanwhile - stamp = PASS + BUSY -, MACH / MACL
  kept, every masked section with its own `stc sr`; GREG +0x28 / +0x2c = redo passes / budget exhausted). Section 11.

## 5. Beat grid
700 grid: header 0x14 (`+0` 0x00080000, `+4` count, `+8` size, `+0xc` flag, `+0x10` entries) + 16-byte entries
`{beat | tempo << 16, ms, -1, -1}`. MK2: header 0x1c (`+0x10` = 0x00010000, `+0x14` 0, `+0x18` entries) + 20-byte
entries (fifth word = sub-ms in us). `grid_conv` (hooked where the MK2 core takes the grid from the DB record,
`0x0932b054`) converts into one of two cached buffers; `grid_back` maps pointers into them back. Beat ticks: the core's
status publish (`0x08cf9e88`) copies the grid pointer to the deck context `0x0a8bcdfc+0x1854`, from where the waveform
request `0x0c0ce408+0x14` and the per-column beat array are built.
Without the `MK2CORE_GRID_POOL` block (its boot-time allocation failed) only slot 0 / buffer 0 is used (a slot 1 that
took buffer 0 while slot 0 still claimed it could bring back another track's grid); after the last entry the buffer is
cleared to `GRID_SZ` (the pool block's grid part is never cleared at boot, and a shorter grid would leave the previous
one's entries behind); a hit makes its slot the most recently used (two-entry LRU: the grid just handed out is never
the one rebuilt); the key is (grid, count, first ms ^ last ms); `grid_back` maps the end pointer (entry `count`) to the
700 grid's end. `verify_transplant.py` runs both on the interpreter (counts 0 / 1 / 4096 / 4097, three grids
alternating, pool word 0, `grid_back` inside / outside) and runs the MK2 code of FUN_0932af52 (0x0932b01e..0x0932b18a) on
the converted grid and, on the stock MK2 app, on the MK2's own layout of the same grid: the context words it fills
agree. Counts above 4096 (~23.5 min at 174 BPM) are cut to 4096.

**One owned grid per DB reply** (the slot analysis lifetime).
* Why. The MK2 DJcont keeps an analysis cache (AnaMgr, MK2 `0x0b5e4a6c`): pool 7 = a 5-entry ring of opened files,
  pool 8 = 10 slot entries, pool 9 = 9 bank-B copies, 0x80c-byte entries copied shallowly between pools. Each analysis
  owns its grid (`+0x108`, flag -2 at `+0x100`), table (`+0x148`) and preview (`+0x154`); `A_free3` (MK2 `0x0932cb2c`)
  frees a handle through edbfree only once no ring / pool 8 / pool 9 entry holds it (a reference count by scan). A hot
  cue switch (`FUN_0934201c`) copies the slot's entry into the ring and goes on with the same blocks. If every
  `+0x108` pointed at one of two shared buffers that later loads rebuild (`grid_conv`), a pad whose slot was registered
  two or more loads ago would install another track's grid: wrong BPM, beat ticks, quantize target and loop lengths
  (and no base for the carry-over port). And the reply's 700 grid (`msg+0x7c`) has no owner: it would leak once per
  new-file reply (0x14 + 16 x count bytes).
* How (`transplant.py` GREG_* / GFREE_LITS / GREF_*): the gridfix stub calls **`gc_own`** instead of `grid_conv`. It runs
  the sweep (below), validates the 700 grid as `grid_conv` does (plus: entries right after the header, count <=
  0xffffff), edbmallocs (`0x08c5289c`, the 700 function the core's own edbmalloc maps to) `0x1c + 20 x (m + 1)` bytes,
  m = min(count, 4096), fills `grid_conv`'s layout plus one zero end entry and registers `{conv, cend, g700, ent700, m,
  gsz, state, stamp}` in a 32-entry registry (GREG, transplant RAM after the MP4 word: header `+0` BUSY, `+4` PASS,
  `+8` owned, `+0xc` freed, `+0x10` grid_conv calls, `+0x14` releases, `+0x18` registry full, `+0x1c` no memory,
  `+0x20` A_free3 misses, `+0x24` BUSY skips, `+0x28` / `+0x2c` spare; entries from `+0x30`; below the stray-pointer
  zone 0x08c1e2b6; `init_shim` clears all of it but BUSY, see below). The entry is claimed with interrupts masked and
  its conv word written last. Fallback (no memory, a misaligned block, registry full, a grid it does not own):
  `grid_conv` exactly as before (buffers 0 / 1, the 700 grid not freed).
* **`gfree_a` / `gfree`** replace edbfree in the three pool words that can free a grid handle, found by their MK2
  addresses. `A_free3`'s grid handle (`0x0932d040`) -> `gfree_a`: a registered conv -> RELEASED with stamp = PASS
  (again: the stamp refreshed); anything else -> nothing freed, counted at `+0x20` (0 is not counted). With flag -2
  that word only ever gets DB_anal_rx's gridfix result: a registered conv, a `grid_conv` buffer (static; the real
  edbfree rejects it and logs) or a conv the sweep already freed / is freeing - a second, late `A_free3` of the same
  grid (an `A8_clr` / `A9_clr` / drain preempted between clearing its field and its `A_free3`; on the MK2 the same race
  would free twice). Passing that on would free the block twice, or free whatever the heap handed the address to next
  (the 700 heap free, `0x08ceeb88`, checks only the size word and the `HEAP` trailer, which survive a free). The two
  failed-open words (`0x0932a1fc`, `0x0932a4d4`; they free table, grid and preview through one word) -> `gfree`:
  the same hit path, anything else -> edbfree (the grid they free was registered by the same open: LIVE, never
  swept). DB_anal_rx's own frees of the reply grid (count 0, misaligned) and A_free3's table / preview words stay
  edbfree. So the MK2's own reference count decides when a grid dies, exactly as on the MK2.
* **The sweep** (start of `gc_own`, the file-open task) frees a RELEASED entry - edbfree(conv), then edbfree(the 700
  grid), the entry cleared, FREE last - only when, checked with interrupts masked: still RELEASED, no `mirror_sync` in
  progress (BUSY 0; a check stopped by BUSY is counted at `+0x24`), >= 2 `mirror_sync` passes since the release
  (PASS - stamp), and none of 35 words points into either block (both ranges include the end pointer): MK2 ctx
  `+0x440 / +0x3e8 / +0x3ec`, the grid handle (`+0x124`) of all 24 AnaMgr pool entries (live or not), 700 ctx
  `+0x3a8 / +0x35c / +0x360`, the shadow analysis `+0x104`, the deck word `0x0a8be650` (the status publish copies 700
  `+0x3a8` there), the waveform request `0x0c0ce41c` and `grid_conv`'s two cache keys (its cache `+0` / `+0x10`: only
  the same 700 grid handed out twice - owned once, converted by `grid_conv` once - could put an owned 700 grid there,
  and `grid_back` would then map the fallback buffer to it). It unpublishes the entry (FREEING, conv 0) before
  unmasking; edbfree runs with interrupts as they were. A 700 grid that another registered entry also holds (the DB
  never hands one out twice; a guard) is left to the last of them. The quarantine is needed: `FUN_0934201c` drains the
  ring (A_free3) before the MidManager installs the new analysis, so for a moment ctx `+0x440` and the 700 mirror
  still hold the released grid.
* `mirror_sync` counts BUSY up at its start and down (+ PASS up) at its end, both with interrupts masked (`grid_back`
  is called only from it, so the sweep never frees a grid a running `mirror_sync` may hold in a register).
  `grid_back` looks in the registry first (LIVE and RELEASED; header -> the 700 grid, entry k <= m -> 700 entry k,
  inside the header / past the end entry unchanged), then `grid_conv`'s cache. What makes a free safe is BUSY + the
  reference scan; the 2-pass rule is extra margin (several tasks run `mirror_sync`, and an API shim's caller goes on
  in MK2 code after its `mirror_sync` returns - the same exposure as the MK2's immediate free).
* `init_shim`'s boot clear of the RAM block skips the BUSY word (zero in the image; the verifier checks it): a
  `mirror_sync` running across the clear would otherwise end at BUSY 0xffffffff and the sweep would never free again
  (after 32 releases every reply would take the shared buffers: the old bug). The boot list calls `init_shim`
  (`0x08cb8772`) where the stock 700 inits its own DJcont, so no task should reach the engine's API before it: a
  guard, not a seen case.
* Masked sections use SR.IMASK 15 (`or #0xf0`), as the stock app's own lock helper does when task code calls it
  (`0x08dfd1ac`: `stc sr,r0 ; ldc 0x500010f0,sr`); the kernel's level is 10 (`0x080b3030` = SR 0x400000a0), so 10
  would also stop a dispatch, but 15 needs no assumption about the level 11..15 handlers. The statistic counters
  `+8`, `+0xc`, `+0x10`, `+0x18`, `+0x1c` are written with interrupts on (two tasks in `gc_own` at once can lose an
  update): read "owned - freed" as roughly bounded, not exact. Releases, A_free3 misses, BUSY skips, BUSY and PASS are
  written masked.
* Cost (interpreter): `gc_own` 13 k instructions for 750 beats, 70 k for 4096; `mirror_sync` 5513 (no
  grid), 6143 (3 grid words, none registered: full scans), 6570 (31 entries, the grid in the last); longest masked
  stretch 447 instructions (the sweep's reference check of one entry, 35 words), 161 in `gfree`, 165 in `gfree_a`, 8
  in `mirror_sync`; `init_shim`'s clear 313 k instructions once at boot. RAM
  +0x430 bytes (`0x08c1b8e0..0x08c1bd10`), shims 0x24d4 of 0x4000. Heap: two blocks (conv + its 700 grid) per reply
  still held (ring + slots + up to 2 passes; the same file opened twice = two pairs).
* `verify_transplant.py`: the hooks, the gfree_a / gfree sites, the registry place, the reference
  table, init_shim's clear; on the interpreter with a fake edb heap (records every alloc / free, poisons freed blocks;
  optionally hands freed blocks out again): fill = `grid_conv`'s for 1 / 2 / 750 / 4096 / 4097 beats + the end entry,
  FUN_0932af52's copied code on an owned grid = the stock MK2, the sweep with each of the 35 words holding either block
  (70 cases) / LIVE / < 2 passes / BUSY (counted), the free order and interrupt masks, gfree pass-through, gfree_a
  (hit; a miss never reaches edbfree), a late `A_free3` of a grid the sweep is freeing at every interruptible boundary
  of `gc_own` (freed once; through `gfree` the same frees twice), init_shim (BUSY kept; a `mirror_sync` preempted by
  it ends at BUSY 0), a `grid_conv` cache key holding an owned 700 grid, registry full / no memory / misaligned /
  refused grids, `grid_back` for owned, released, fallback and freed grids, the same 700 grid in two replies,
  `mirror_sync`'s BUSY / PASS, a 200-reply soak (no leak, no double free, never full); and the real copied AnaMgr code
  (A7_next / A7_push / A7_drain / A7_retireC / A8_copy / A8_clr / A9_copy / A9_clr / A_free3) with DB_anal_rx's
  fragment: AUTO LOAD ON (12 loads), carried pads D..H + the switch, the switch window, a 260-step random soak (no
  freed block held anywhere, no leak). 23 deliberate code mutations each fail at least one check.
* Still 4096 beats at most per converted grid (lifting it needs every MK2 grid reader shown bounded by the grid's own
  count).

### 5b. The GRID offset (a GRID edit) and the deck context's offsets

* A GRID edit is one signed 16-bit offset in ms, stored in the track's `.DAT` (PQTZ header `+0x12`); the beat entries
  never change. The 700 DB record carries it at `msg+0x88` (the stock 700 copies it to its analysis `+0x10c`), the MK2
  code takes it from its grid header `+0x14` (`FUN_0932af52`: analysis `+0x110`, then the core tick keeps ctx `+0x3b4`
  and the deck's waveform / needle / phase meter use it). `grid_conv` / `gc_own` write that halfword 0, so a saved edit
  was ignored at every load and the next save wrote 0 over it. **`gc_off`** (the gridfix stub's callee) runs `gc_own`
  and then copies the record's `+0x88` low half into the converted grid `+0x14` whenever a converted grid came back
  (owned, buffer or cache hit; not when `grid_conv` refused the grid). `0x0932b070` reads it `exts.w` (the MK2's
  `extu.w` made -100 read as 65436 until the next tick).
* While editing, the DB confirms the sent offset into deck `+0x1640` and the core's event 3 re-applies it. The copied
  core read the MK2's `+0x162c` (the base literal is relocated, an offset built in `r0` is not): 0, so every edit
  snapped back at the confirmation. `DECK_FIX` puts the 700 twin's offset into the `add #imm,r0` at that site and at
  the three other sites of the same kind: the load functions' clear of the deck grid word (MK2 `+0x187c` = 700
  `+0x1854`; the MK2 offset wrote 0 into the object after the context) and the core tick's halfword read MK2 `+0x14b8`
  = 700 `+0x1544` (written by the byte-identical setters MK2 `0x0943deec` / 700 `0x08cf3cd0`, the 700 one mapped).
* `deckoffs.py` (verify_transplant's census) finds every "context base + fixed offset" access in the copied module and
  compares MK2, the copy and the 700 twin (pairing.py): the four `DECK_FIX` sites are the only base-literal ones with an
  offset >= 0x1400; field-literal sites (a literal pointing into the context, relocated by the literal map) use only
  reviewed literals. The scan follows constants per register along the code, so it can miss an access it cannot
  follow, never invent one.

## 6. Messages (`msg_copy`, on the deck poster's memcpy literal `0x08d2ecc8`)
The 0x70-byte deck -> engine commands match the MK2's except:
* **set cue 0x16 / 0x17**: 700 `+0x28` half-frames + `+0x2c` bit 31 | samples << 16; MK2 `+0x28` ms, `+0x2c` =
  0x80000000 -> ms = ((hf * 294 + samples) * 10 + 220) / 441; samples 0xffff = no point -> -1.
* **QUANTIZE**: the 700 builders of cmd 1, 3, 5, 7, 0x12, 0x13, 0x14 (all eleven that ask `0x08cf4340`, plus the loop /
  sub 2 builders through `FUN_08d2ea1c`) flag it in `+0x40` bit 0 (QUANTIZE on) / bit 1 (this action quantized); the
  MK2 twins put the beat divisor (`FUN_09479a8a`: 1 / 2 / 4 / 8 for the QUANTIZE BEAT VALUE) in the halfwords `+0x62` /
  `+0x60` and leave the bits clear. `+0x62` only with
  bit 0 (the MK2 writes it only with QUANTIZE on), `+0x60` with bit 1 also with QUANTIZE off (the loop builder
  `FUN_08d2ed9e` sets bit 1 from its r6 = 1 regardless of QUANTIZE, as `FUN_09479dc8` sets `+0x60`), and cmd 7 subcommand 1 = PLAY (700 `FUN_08d378d6`, called by the PLAY key
  handler `FUN_08d43c42` and two more) `+0x62` = 1, not the divisor (`FUN_0947aa1a`'s r6 is 0 from its only caller
  chain `FUN_09491ab4` -> `FUN_09483328(0)` -> `FUN_09482a24`; for subcommand 2 `FUN_09483374` calls
  `FUN_09482a8e(1)`, which passes the 1 on as r6) - it differs only with QUANTIZE on and a beat value other than 1.
* **cmd 24 = BEAT JUMP / LOOP MOVE**: the 700's only builder `FUN_08d2fd2c` (`+0x24` beats, `+0x28` direction, `+0x2c`
  type, `+0x30` current hot cue, `+0x38` / `+0x34` its first / second stack argument) is called by the beat jump
  function `FUN_08d42f80` - the BEAT JUMP pads (page 1 and page 2), the 1-beat arrows: type 0 = jump, 1 / 3 = move the
  beat loop / the hot loop (loop on `0x0b6c3d4c`; `FUN_08d3ba0e` of the current hot cue), 4 / 5 in the `0x0b6c3e7c`
  mode, 6 = the follow-up while `0x0b6c3eb0` == 2 - and by `FUN_08d4358a` (type 6). Its second stack argument,
  'quantized' (QUANTIZE on, deck state `0x0b6c4264` 3 / 4 / 8, `0x0b6c4282` clear; the MK2's beat jump `FUN_09490be8`
  computes the same), goes into `+0x34`; the twin `FUN_0947b0da` writes `+0x60` = the divisor instead when it is set
  (no QUANTIZE check) and never `+0x34`. The MK2 engine (dispatch `0x0932f48c`) hands types 0..5 to `FUN_09345374` and 6
  / 7 to `FUN_0934789a`; both read `+0x60` (!= 0 -> the grid-aligned branch), neither reads `+0x34`, and the engine
  reply does not echo `+0x34`. So `msg_copy` sets `+0x60` = the divisor from `+0x34` != 0 and `+0x34` = 0: with
  QUANTIZE ON while the deck plays, every beat jump / loop move waits for and lands on the beat grid like the stock MK2
  (without it the jump is at once, exactly N beats). Holding it back (`+0x60` = 0) would not be the MK2's behaviour.
  This quantized engine path is the MK2's own code and was never run by the 700's engine: the quantized hot cue press
  `FUN_0933543e`'s target helpers `FUN_09345374` calls only `0x0934c5f4` directly (`0x0934c6b0` four calls deep), and
  both call the grid helpers `0x0934b2d0` / `0x0934b42a` / `0x0934b77e`.
  Static check: no CPU-exception site; a jump more than 1/32 beat (pool 187500/BPM100 at RB `0x080375a4` / `0x08037854`
  / `0x08039510`) before its quantize point becomes a DSP-timed deferred request 0x10 (`+0x30` bit 0, ctx `+0x330` 1 ->
  2 -> 3, DSP status bit 0x800 at RB `0x11837bfc`): the 700's own engine sends the same request (`FUN_08c19378` /
  `FUN_08c1b894`), the DSP side is the 700's stock code (arm DSP `0xc005a128..`, trigger test `0xc0058000` = position
  >= / <= trigger, so a late trigger fires one ~6.7 ms frame later and is never lost; port8 changes none of it). The
  back window is 25..29 s of track time (ctx `+0x384` 1891..2157 frames x 13.3 ms). Known corner (the same check is in
  the 700's own engine and the MK2): the backward window is checked at request time with a 30 ms margin, so a
  quantized -32 on a ~66..78 BPM track can be armed with a target that leaves the reverse buffer before its beat; the
  DSP's handling of that is not known (not a CPU exception).
* **cmd 3 subcommand**: 8..12 -> 10..14 (own8 `msg_lines`; section 7).
* **cmd 1 `+0x2c` bits 8..11**: the 700's `FUN_08d2ea5c` ORs a field into them in all five cmd 1 builders (`0x08d2eb70`
  loop, `0x08d2ec00` sub 2, `0x08d2fab0` sub 9 and `0x08d2fb6c` press / `0x08d2fc68` sub 1 when their r5 / r4 = 1):
  deck state `0x0b6c4264` == 6 -> 0xf, current hot cue 0..3 -> current + 1, anything else -> 1. The MK2 deck has it
  only in sub 1 (`FUN_0947b004`) and sub 9 (`FUN_0947adf8`), as state == 6 ? 0xf : current + 1 for every current
  (D..H: 5..9); its loop, sub 2 and press builders send none (captures: MK2 0x005 where the 700 sent 0x105). The engine
  reads the byte (when `+0x2c` bit 0 is set) only in its flag-0 cmd 1 path (sub 1 / 3 / 4 / 8 / 15+): `0x0933149a`
  (state `+0x294` == 6: stored at context `+0x14f1`, passed to `FUN_09332b70`), `0x093318f8`, and the REV handler
  `FUN_0933a748` (`0x0933a776`, reached from `0x093318e0`).
  `msg_copy` (after the own8 subcommand rules): subcommand 1 / 9 -> (current + 1) << 8 from `0x0b6c41dc` (0xf kept), any
  other subcommand -> the field dropped, but only where the rest of `+0x2c` is what the field's builders send with it
  (subcommand 1 / 9: exactly 1, as `FUN_08d2fc68` / `FUN_08d2fab0` add it only when their argument is 1, like the MK2's
  twins; any other: 1 / 3 / 5 = press / sub 2 / loop), so a caller's own high bits go out as the MK2 sends them. The
  sub 9 field reaches no engine reader (sub 9 = flag 2; its handler `FUN_093345e0` reads no high byte), so the field
  changes engine behaviour only for subcommand 1 with `+0x2c` bit 0 while D..H is current (0x501..0x901 where the 700's
  value is 0x101). The 700 side needs nothing of it: no deck code reads or writes the mirrored context byte `+0xa8d`
  (only `FUN_08d36a82`'s byte writes to `+0xa8c` / `+0xa8e` / `+0xa8f`), and the deck's reply handler `FUN_08d2fdd4`
  reads the echoed `+0x2c` of a cmd 1 reply (the engine's reply copies the command's `+0x2c`) only as != 0 and its low
  byte (17 loads; those that pass it on whole sit in the cmd 0 / 2, 4, 14 / 0x17 blocks).
* **MK2 twin parity** (`verify_pre8`): the 15 deck builders of the commands `msg_copy` translates (cmd 1 `ec00` /
  `ed9e` / `ecfc` / `fab0` / `fb6c` / `fc68`, cmd 3 `f500` / `f5aa` / `f638`, 0x12 `f402`, 0x14 `f6ae`, 7 `f7c0`, 5
  `f866`, 0x13 `f9de`, 24 `fd2c`) run through the poster and `msg_copy` give the whole 0x70-byte command of their stock
  MK2 twins (`09479c30` / `9dc8` / `9cc2` / `adf8` / `aec2` / `b004`, `a766` / `a80a` / `a892`, `a634`, `a950`, `aa1a`,
  `aaec`, `ad70`, `b0da`) run on the MK2 app, word for word, for QUANTIZE off / on, beat values 0..3, the current hot
  cue, the deck state and their arguments (cmd 24: every type 0..7, beats, direction); the getters both call are
  stubbed alike. The fields that need `msg_copy`: `+0x2c` (all cmd 1), `+0x62` (loop, QUANTIZE off), cmd 7 `+0x62`, cmd
  3 `+0x24` (D..H), cmd 24 `+0x34` / `+0x60`.
  Not covered by the twins: the edge "current hot cue -1" (`FUN_08d3c218`: `(0x0b6c3d49 & 0x7f) - 1`): the 700's loop
  cmd 1 and cmd 3 `FUN_08d2f500` send slot + 4 = 3 where the MK2's mapper `FUN_09479a16` gives 1. This is left as it
  is: the core's cmd 1 / cmd 3 handlers see the subcommand only through its map `FUN_0932e39a`, which gives both slot 0
  / flag 0 (the raw `cmp/eq #1` on it sit only in the cmd 7 handler, `0x093302a8` / `0x093307ea`); `verify_pre8` runs
  that map in the image (1 == 3, D..H 10..14 -> slots 4..8, all of 0..15 as on the stock MK2).
* Checked equal by live captures (700 transplant vs stock MK2): load sequence, beat loop on / off (cmd 0x14 / cmd 1
  subcmd 2), REC.

## 7. All eight cues (`pre8.py`, `own8.py`)
* **Load**: the deck registers its cues one at a time (0x16 + 0x17, then waits for the engine's 0x17 reply) and after
  the last one sends cmd 2 + cmd 1; a registration still running then is aborted (the MK2 reader returns 2 on cmd 2 / 4
  / 8). With own8 the deck's own load check queues all 8 cues and registers them itself, so pre8 posts nothing: no code
  of ours posts an engine command (`verify_transplant`). `ack_wrap` (entry hook of the MK2 reply routine `0x09332a7c`,
  also reached by bsr: its 12-byte prologue displaced) brings the mirror up to date, notes the engine's phase-10 report
  (`CO_AAK`, the load latch) and calls the real routine, always.
* The deck's 0x16 / 0x17 (builder `0x08d2f142`) take their format words from the deck's track descriptor `0x0b6c41e4`
  (`[1]->+0x30, [0]->+0x38, [2]->+0x3c, [7]->+0x48, [3]->+0x4c, [4]->+0x50, [12..14]->+0x54..`; with the flag
  `0x0b6c41e0` clear the cue's ms goes into `+0x30` / `+0x4c`).
* **Every hot cue its own deck slot** (`own8.py`). The 700 deck's play control (`0x08d2e000..0x08d4f000`: press state machine `0x08d391e6`, REC
  `0x08d39940`, the load check, the registration queue) keeps its hot cue state in tables indexed by the slot number
  (0 = the CUE point, 1..3 = A..C): pad state `0x0b6c3c64[4]` (1 cue, 2 loop cue, 5 / 6 being registered), loop state
  `0x0b6c3c74[4]`, link-track state `0x0b6c3c84[4]`, the registration queue `0x0b6c3c94[3]`, cue / loop info
  `0x0b6c3d58[4] x 0x2c`, track id `0x0b6c42cc[4] x 8`, timers `0x0b310490[4]`, `0x0ba14ae8[3] x 0x10`, its cue list
  `0x0b6c4118[3] x 0x40`, and it reads the engine's slot records / array B through the mirror. The MK2's deck has the
  same state for 9 slots (one 0x6c record per slot at `0x0d5adf68`, a 9-entry queue at `0x0d5ae338`). So:
  * the tables move to 9-entry copies in the RAM block (the queue and the cue list to 8: hot cues only), every code
    literal pointing into them is moved (200 words, `verify_own8.py`); the mirror's slot records and array B get a
    9-slot copy too, both banks, filled from the MK2 context by `o8_mirror` on every `mirror_sync` (bank B goes to
    `mrb` / array B bank B to `mbb`: `layout()` aligns every range to 16 bytes, so they do not directly follow bank A; a
    deck read of bank B at the wrong offset would give a garbage loop end, e.g. 0x05ce13bd, on the stick too); there is
    no 4-slot mirror (no literal / aligned word in the image points into it, no context-base load is followed by its
    offsets - `verify_own8`; section 4);
  * 36 single-instruction patches take loop bounds / range checks from slots 1..3 to 1..8 (press gate `0x08d38f8e`, queue add, the load check
    `0x08d38e80`, the current hot cue setter `0x08d4b0bc`, the clear loops ...), 3 small blocks are rewritten in place
    (the cue list slot map in `0x08d38bec`, the REC-mode loop check `0x08d38bae`, the slot map `0x08d37930`), 2
    unrolled 1..3 scans call `o8_any8` / `o8_anypend8`, 3 unrolled functions are replaced (`o8_qrem` queue remove,
    `o8_r837a` track check 0..8, `o8_r8536` clear 1..8);
  * **load**: hc4's cue-source hook resumes through `o8_dlfill`, which writes the deck's cue list entries for E..H
    from the 8-cue model in the builder's own form; the deck's load check then queues all 8 and registers them one by
    one itself (0x7da -> the deck processor -> 0x4b4 with the cue entry -> `0x08d37c3a` -> 0x16 / 0x17), as the MK2's
    deck does - pre8 posts nothing (REG is still tracked: `pe_fchk` reads it). The deck
    processor's 0x7da handler (`0x08d92d04`) marks its track record only for hot 1..3 and calls the CmnErr handler for
    any other hot, which never returns (the processor task would stop, the load never finish): for hot 4..8 the mark
    stays unset and it goes on (2 branches);
  * **press, 8 keys** : the deck's hot cue key step `FUN_08d44186` (it edge-detects keys A / B / C in its key copy `0x0b6c40b8`,
    previous frame `0x0b6c40e4`: +0x22 bits 0x40 / 0x80, +0x23 bit 1) is replaced at its entry by `o8_kstep`, the same
    rules over keys 1..8: REC mode (`0x0b6c42ec` == 1) records the first newly pressed key; else, on a change, for
    s = 1..8 a released key that is the current hot cue (`0x0b6c41dc`) releases (`FUN_08d39696(current)`) unless a
    lower-priority key held now or before is a cue (`FUN_08d3858c`), and a held key with no higher-priority key held
    presses (`FUN_08d391e6(s)`) when a key up to s changed; the first action ends the step. Its keys = the touch key
    + the stock A / B / C bits (MIDI). hc4's `press_pump` asserts its pad through `tw_keybit`, which now jumps to
    `o8_keyon` (r1 stub: r0 is the argument): the pad's slot is held from then on while the touch stays on the pad's
    region (0x30 + cue & 3), for at least one step (a tap that ended while the engine was busy). `pe_jump` returns the
    cue itself (there is no KSLOT, no key-C routine and no patch inside the old step).
    The XDJ-1000MK2's own key layer (`FUN_09492692`, `FUN_094923da`, `FUN_0949233e`, ...) reads a generic multi-source
    input state (0x2cc bytes per source) and calls MK2 deck helpers with no close 700 twins, so it was not copied;
    hold / tap behaviour measured identical on a stock MK2 and the stock 700 (a press jumps and plays, also when paused;
    the release changes nothing visible). The transplant's shim area is 0x3000 (`SHIM_SIZE`).
    `verify_own8` covers 1500 random key states against a model of the stock rules, the stock A / B / C cases, key-on,
    hold and tap.
  * **loop commands while D..H is the current hot cue** (`o8_sub2`). The deck's second cmd 1 builder
    `FUN_08d2eb70` - behind the BEAT LOOP pads, LOOP 1/2X / 2X and the loop-out command (callers `FUN_08d2ed9e`:
    `FUN_08d3ce00`, `FUN_08d3cc72`, `FUN_08d3d2c6`; `FUN_08d2ecfc`: `FUN_08d3d360`, `FUN_08d3d5ac`) - takes its
    subcommand from the CURRENT hot cue (`*0x0b6c41dc` via `FUN_08d4b0ca`): 2 for none, else current + 4. `o8_sub`
    only covers the press builder `0x08d2fb6c`, so with D..H current the core would get 8..12 instead of the MK2's 10..14
    (the MK2 deck's mapper `FUN_09479a16`; the core's subcommand -> slot map `FUN_0932e39a`): D = sub 8, no slot
    (flag-0 path); E = sub 9, the decks' own position command (`FUN_093345e0`; from the code, not run: with a loop
    active it clears the loop state, then takes a position path keyed by `+0x28`); F..H = sub 10..12, the loops of
    D..F (the subcommands through the copied map: 8 -> no slot, 9 -> flag 2, 10..12 -> slots 4..6). `o8_sub2` is a
    prologue hook on `0x08d2eb70` (the
    same six pushes as `0x08d2fb6c`, resumed at `0x08d2eb7c`, r0 / r1 only), notes VAR_SUB = current + 6 when the
    current hot cue is 4..8, and `msg_copy`'s existing rule (`+0x24` + 2 == VAR_SUB -> `+0x24` = VAR_SUB) puts it in.
    The deck's own view is unchanged (its 700-form command and its last-subcommand byte `0x0b310434`, read only as
    1 / 2). VAR_SUB never reaches another command: the builder's only two callers (bsr `0x08d2ed34` / `0x08d2edce`)
    post that cmd 1 through the poster right after (`0x08d2ed80` / `0x08d2ee2e`; between them only the leaf getter
    `FUN_08d2e386`, every branch inside), the poster always reaches `msg_copy` (else its fatal loop), and `msg_copy`
    clears VAR_SUB on every cmd 1 - so the deck's own sub 9 (`FUN_08d2fab0`: beat jump, SLIP return) is never
    rewritten. (The 700's own field in `+0x2c` bits 8..11 is dropped by `msg_copy`, section 6 - the
    MK2's loop builder sends a plain 5.) `verify_own8`:
    the prologue for current 0..9, the two callers' spans, end to end (both callers, 5 modes, current 0..8 through
    the hooked builder, the poster and `msg_copy` against `FUN_09479a16` run on the MK2 app and the copied
    `FUN_0932e39a`; the 700-form command = the input app's), QUANTIZE on, a sequence with presses and sub 9.
    **Rule (VAR_SUB, `o8_sub` and `o8_sub2`)**: VAR_SUB is ONE global word, so every cmd 1 must come from the deck
    command task (`FUN_08d4bbd4`), where each builder's command is posted before any other cmd 1 can be. A cmd 1
    posted from another task (a GUI-task beat jump, say) inside a builder's window - the builder calls
    `FUN_08dff2f8(*0x09d24340, 4)`, a possible task switch, and the poster's buffer wait has no time-out - would take
    the loop command's subcommand (sub 9 -> 11 with E current, the loop command going out as 9). No such poster exists: the caller walk of the six cmd 1 producers ends in that task or in its deck-module
    helpers, and the only code outside the stock 700 that refers to them or to the poster is `o8_kstep` (the stock key
    step's own calls), hc4's REC (0x12 / 0x13) and `ej_post` (0x16 / 0x17, never reached on route B) and the needle
    stage's `nc_tick`. `verify_own8` keeps that as a tripwire (the cmd 1 producers = the stock poster users storing
    cmd 1; any new reference into their callers' closure fails until its task is checked and it is listed) and checks
    that nothing branches, bsrf / braf-jumps or points into the middle of an own8 stub. Note: subcommands
    10..14 appear only while a D..H hot LOOP is the active loop - a BEAT LOOP touch with a plain D..H hot cue current
    starts a beat loop through cmd 0x14, whose path resets the current hot cue to 0 (setter(0) at `0x08d3ca30`; the
    MK2's `FUN_09488b4e` does the same at `0x09488d88`), so a following loop command carries 2 (slot 0) on route B
    and on the MK2 alike.
  * **cmd 3 while D..H is the current hot cue** The
    deck's cmd 3 builder `FUN_08d2f500(slot, r5, r6)` sends `+0x24` = slot ? slot + 4 : 2 (after the current hot cue
    setter with the same slot); its MK2 twin `FUN_0947a766` maps the slot through `FUN_09479a16` (the third and last
    user of that mapper, with the press and the loop builder). Its callers pass the current hot cue (the reply handler
    `FUN_08d2fdd4` at `0x08d2fe7e` - a 0x12 / 7 reply in state 5 - and `0x08d2fee8`, `FUN_08d3fcec`) or 0
    (`FUN_08d37fd4`, `FUN_08d38022`, `FUN_08d3809a`, `FUN_08d38152`, `0x08d2fe94` / `0x08d2fece`), so with D..H
    current the core would get 8..12 for the MK2's 10..14 (8 = no slot, 9 = the flag-2 position path, 10..12 = slots 4..6:
    the cue of D..F instead of F..H; the core keeps the subcommand, context `+0x48`, and maps it to the slot it calls /
    stands by later - inferred, `0x093308e0..0x09330912`). The other two cmd 3 builders (`FUN_08d2f5aa`,
    `FUN_08d2f638`) send 1, as their twins, so 8..12 in a cmd 3 can only be D..H: own8's `msg_lines` puts + 2 on it,
    stateless (no VAR_SUB; the deck keeps its 700-form command and its last-subcommand byte `0x0b310434`, read only as
    1 / 2). `verify_pre8`: subcommands 0..15, a set VAR_SUB left alone, and the builder for slots 0..8 x QUANTIZE x
    beat value against `FUN_0947a766` (MK2 twin).
  * **the deck processor and the record task for 8 hot cues** (P8). The processor (`FUN_08d80a6c`), its track record
    cache and the hot cue record task (`FUN_08d90978` / `FUN_08d90b6c`) are written for 3 hot cues (the XDJ-1000MK2's
    are the same code written out for 8: its processor `FUN_094d8884` is 3928 instructions, the 700's 1739; its record
    task has event bits 0x01..0x80 -> `FUN_094ed1ba(0..7)`; records 0xacc with a separate 8 x 100-byte hot cue table -
    not portable). Without changes a recorded D..H would go to the processor as "hot 3" (hc4 would write the letter
    into the 0x404 / 0x407 just before the file layer) and deletes of D..H would pass a forced "the deck holds it"
    check. So they are expanded in place:
    - **the track record cache** (20 records x 0x6c0 at 0x0ba201b0, the first member of a 0xbf00 struct whose other
      members stay): moved to `0x09530000` (free RAM between the phase meter and the PWV7 copy), 20 x **0x7d8**: cue
      entries 0..18 contiguous at +0x3a8 (memory 0..10, hot 1..8 = 11..18), the two words after the table (+0x6b8 a
      buffer pointer, +0x6bc) moved to +0x7d0 / +0x7d4. Patched: the record size (`mov #7 / shll8 / add #-64` ->
      `mov #8 / add #-40`) in reset / alloc / find / get / `FUN_08d907e4` / `FUN_08d9074a` (no stock caller), the two
      moved words (record init `FUN_08d90144`, `FUN_08d907e4`, and the GUI's lookup `FUN_08dc7c1a` via `FUN_08d9050e`,
      which hands the buffer word / size to the waveform display; `FUN_08d907e4`'s CmnErr code derived from the offset
      becomes 0x84c instead of 0x734 in its stale-pointer report), the init's 14 -> 19 entries, the delete check `FUN_08d93fc6`'s bound (10 + hot < 14 ->
      < 19), the two cache base pool words; the cache init's per-record call -> `o8_recinit` (the base word is shared).
      The stock code still copies 14 entries (load: the deck's 14-entry table; after each write: the file layer's
      reply, `FUN_08d905ae`): its copy -> `o8_tblcopy` fills entries 14..18 from the 8-cue model for the track dl_fill
      built (`p8key`), and dl_fill refreshes that track's record (`o8_recsync`).
      Each cue entry's +0x30 / +0x34 is the cue's comment (length, UTF-16 buffer, freed by the record init and by
      `FUN_08d905ae` for its 14 entries): only the file layer's reply fills it (A..C); entries 14..18 never hold
      one (no leak when `o8_recfill` rewrites them). The stick keeps every comment (the file layer edits the
      file): after DELETE + REC of E and C, A, B, D, F, G, H keep theirs.
    - **the record path** (USB variant of the 0x7d6 branch): the cue table write's 1 / 2 / 3 chain -> `hx_cue` (hot 3..8
      -> entry 10 + hot); the staging dispatch -> `hx_stage` (hot 4..8: key + entry into our own staging slot hot - 4,
      5 x 0x40 in the own8 tables, event 0x100 << (hot - 4)). The stock staging stays in place: it is a 0x108-byte block
      at 0x0ba2c0b0 (3 slots + the task's busy words at +0xc0 / +0xc8 / +0xd0, cleared together) and three stock
      functions read the busy word as base + 0xc0 (`0x08d528b2`, `0x08d7e1d4`, `0x08d7e6aa`).
    - **the record task**: its event wait -> `o8_twait` (bits 0x100..0x1000 -> `FUN_08d90b6c(3..7)`); the per-slot
      function's else (error 0x80c) -> `o8_tslot` (slots 3..7 build the 0x404 like slots 0..2, from our staging slot - 3).
    - **the bridge off**: no "hot 3" clamp on the deck -> processor poster (`o8_post` not installed), hc4 `VAR_P8` = 1
      (REC straight into slot letter + 1 without the 3-slot rotation, no letter rewrite in `rec_send`, deletes post
      hot letter + 1), the delete check / send literals back to the stock `FUN_08d93fc6` / thunk, hc4's REC literal stays
      `FUN_08d39940` (`o8_hrec` unused). The 0x7da registration marks for hot 4..8 stay unset (two screen functions read
      only 11..13). The CD-type processor variant (track key byte 1 == 1, absent on a 700) is unchanged.
    Pitfalls: (1) the GUI lookup `FUN_08dc7c1a` reads the buffer word at +0x6b8, which is hot D's entry in the new
    layout, unless it is moved: NO WAVEFORM at all (detail + overview, every color mode: the stock request has no
    buffer, so 3Band / RGB / blue all fall through); a scan of every `mov #7 / shll8 / add #-72 / -68 / -64` in the stock
    image finds the users of the record size. (2) The staging base moves only together with the three busy checks
    reading base + 0xc0 (otherwise our hot-4 slot is read instead of the busy word). `verify_own8` covers every piece
    statically and on the interpreter (incl. the stock staging literals unchanged, the GUI offsets and `FUN_08d9074a`).
    The record path writes the stick correctly: after the load the processor's record holds A..H; DELETE E, record E,
    DELETE H, DELETE C, record C leave exactly that on the stick (.DAT PCOB A..C, .EXT PCOB D..G, PCO2 A..G); a reload
    shows it; memory cues and pad jumps are unchanged.
  * **press**: the deck's own press state machine (loop exit, quantize, play state, slip ...) handles every letter; the
    key layer is `o8_kstep` (above). A pad whose deck slot does not hold this track's cue is a CALL (below: the
    deck registers it through its own queue); while the deck is still registering this track's cues itself
    (`o8_anypend8`) the press is dropped (-1), not interleaved. The deck's cmd 1 builder `0x08d2fb6c` sends subcommand slot + 4, so for slots 4..8 `o8_sub` notes
    slot + 6 and `msg_copy` puts it in (the MK2's 10..14; 9 is the 700's own subcommand of another command).
  * **REC**: hc4 records straight into slot letter + 1 and the processor takes hot 4..8 itself (P8 above).
* **REC**: cmd 0x12 (REC of a cue, `FUN_08d2f402`) with the slot at `+0x34`, or cmd 0x13 (REC while a loop plays,
  `FUN_08d2f9de`, as the MK2's `FUN_0947ad70`) with the loop's source at `+0x24`, the slot at `+0x28` and the deck flag
  `0x0b6c4274` at `+0x34` (`msg_part` takes the slot from `+0x34` for cmd 0x12 and from `+0x28` for cmd 0x13); the
  engine registers it itself (no 0x16 follows); the deck then builds the cue entry (0x7d6) from its own REC slot's
  records. With `own8` the deck's REC slot is the letter's own.
* **REG on a new load** (HOT CUE AUTO LOAD OFF): REG is pre8's record of the slots the engine holds: every 0x16 marks
  its slot, a REC marks its slot (0x12 at `+0x34`, 0x13 at `+0x28`). A new load (the deck's new-load bit, `+0x24` bit
  31, on the first 0x16 / cmd 2 / cmd 4) starts it afresh; with no cue registered at the load the bit rides on a cmd 2
  / 4, so those reset it too (otherwise a pad could play the previous track's cue). Only `pe_fchk` reads REG (a carried
  pad's validity); an own press does not. The stock XDJ-1000MK2 (AUTO LOAD OFF) registers a pad when it gets a new cue
  - its first CALL, or the same letter on another track, or the first track's cue again after that - and a pad that
  holds the cue it is pressed for only jumps. Here that rule is the deck slot's: pad state 1 / 2 and the slot's track
  id (own8's `tid` record: INFO +0 bytes 0..2 and +4, stamped by `FUN_08d37984` at the deck's registration reply and
  at its record request `FUN_08d39940`) = INFO, the deck's own compare `0x08cfb37e`; otherwise the press is a CALL
  (below), or is dropped while the deck still registers this track. Same identity rule as the deck and the MK2: two
  sticks in the same slot with the same rekordbox track ID look alike.
* **Hot cue carry-over** (`pre8.py` `carry_routines`, pe_jump's guards and `pj_for`, own8 `o8_keyon` / `o8_dlfill`, hc4.s's
  `VAR_COHOOK` calls). The XDJ-1000MK2 with HOT CUE AUTO LOAD off keeps every pad at a load: a pad whose cue belongs to
  the previous track looks like an own cue (its color, its loop arrow; never a marker on the new track's waveform) and
  its press is the plain deck press (cmd 1 into the slot, which still holds that track's cue and pre-rolled audio). The
  DJcont then plays the slot's track, publishes its identity, and the deck follows (TRACK, BPM, waveform, its cue
  list). No load request, no 0x16 / 0x17. Route B does exactly this without any carry-over code: one cmd 1, the
  position at once, INFO and the MK2 id following within 0.11 s (the hc4 stub's latency is not timed); the beat grid of
  such a slot is the owned grid (section 5), MK2-faithful (the MK2 reinstalls the slot snapshot too). The port:
  * **State.** hc4's `VAR_FOREIGN` (the pads holding another track's cue; disjoint from `VAR_LOADED`, which keeps its
    meaning: a cue of the model's track), `VAR_MODELKEY` (the key the model was built for: the stub writes the deck-list
    builder's own key, before `VAR_REBUILT`) and `VAR_COHOOK` (= `co_hook`, written by transplant.py) live in
    hc4's zeroed template block (`0x080fbf2c..`); the rest in the CO block after the owned-grid registry (`pre8.CO_*`,
    0xe0 bytes, cleared by `init_shim`: nothing survives a power cycle, as on the MK2): per pad its cue's track key (2
    words), color, file type and loop bit; the switch window (pending, the carried pad's track, its start on hc4's
    panel frame counter); INFO's last key and when it changed; INFO's key at the last press let through and whether
    that press is a carried pad's (`CO_PKF`); counters.
  * **hc4's calls** (`r4` = the op, `r8..r14` kept; with the hook 0 every path is the stock one):
    `CO_LOAD` (ui_have, the load refresh): every pad holding a cue keeps it - its key = the model's, its letter in the
    new model (`VAR_MASK`) and its deck slot still holding that track's cue (track id = its key) -> own (`VAR_LOADED`,
    which so stays inside `VAR_MASK`: a LOADED pad registers as a CALL from MSTAB), else carried (`VAR_FOREIGN`: a pad
    of the same track the model lacks is pressed while its slot holds it, one whose slot the deck cleared - eject, the
    0x58 path - empties in the same refresh, as on the MK2); the MK2's 0x411 flags 0 / 0 / 0 with AUTO LOAD off. `CO_AUTO` (ui_dec): a load only for the
    latched load's own cue list (the load latch `CO_LDK`, see "The load latch" below), never for an engine switch (INFO's
    key != desc2 `0x0b6c4224`'s); with auto-load the carried pads go and every
    stored cue takes its pad (key, loop bit, color 0, type), the MK2's 0x411 `+0x54`. `CO_GUI` (every
    refresh): a carried pad is lit outside CALL mode with its own loop bit; in CALL mode it is off (a stored cue of the
    loaded track on that letter shows instead - hc4's "stored & not loaded" = callable, as the MK2's type 2); the
    validity follower drops a carried pad once its deck slot lost the cue (`pe_fchk`: REG bit, no pair pending, deck pad
    state 1 / 2, the slot's track id = the pad's key) - so the deck's own clears decide (`o8_r837a`, `o8_r8536`, the
    0x4b4 AUTO LOAD ON batch, `FUN_08d2fdd4`'s error clear, the REC / loop-press link clear), as the MK2's
    `FUN_09483ecc` / `FUN_09484034`; kept while a switch is pending. `CO_COL` (paint_bars): a pad holding a cue shows
    that cue's color (the MK2 slot record's own, `FUN_09482e22`): the loaded track's word while that is its track and
    COLCACHE is that track's (kept as its color), else the color it had; `get_colours`' words are never written (the
    markers stage reads them). `CO_TOUCH` (tw_hit): the MK2's pad dispatch by type - a carried pad is pressed (normal
    mode, the REC case of an empty pad included: MK2 records only on type 0), deleted (DELETE mode: the pad empties and
    its deck slot record is cleared - pad state 0, track id 0, what `FUN_08d384fc` clears; not `FUN_08d379ac`, whose
    `FUN_08d3c590` also resets the deck's loop state; no 0x7d7: the MK2 sends one with the original identity but its stick
    keeps the cue, measured), or in CALL mode off unless the loaded track has a stored cue there, which takes the pad
    (the pad changes owner, then its CALL registers it for this track); REC / DELETE / CALL wait while the
    track is not settled (`co_win`: a switch pending, a cue list the GUI has not taken, the load window);
    an own pad's DELETE and the CALL conversion also need INFO = the model's track whatever the time (del_cue builds
    its 0x7d7 from INFO and MSTAB), a REC and a carried pad's DELETE only the window.
    `CO_REC` (rec_send, record task): the record's pad track = its deck slot's id (stamped by `FUN_08d39940` at the REC
    request); the model's track -> the model is booked as before, another track's (an engine switch landed between the
    REC and its record) -> a carried pad, the model untouched. `tw_dcrel`: a carried pad counts for DELETE mode.
  * **pe_jump** (every press): dropped (-1) while the deck's load check is requested (`0x0b6c42c8`), the deck's load
    waits for the engine (`0x0b6c4284`, set at the 0x40f, cleared at the engine's load reply / 0x410 / 0x411; the deck's
    follow `FUN_08d36a82` waits meanwhile), a cue list waits for the GUI (`VAR_REBUILT` / `VAR_EXTRA`), a REC is queued,
    or INFO is not the model's track for up to 720 panel frames (~3 s at the ~240 Hz of 8cue_FINDINGS; 12 s if the
    panel ran at 60 Hz) after INFO's key changed (a load in progress, or a switch whose cue list is not in yet). In that load window a carried pad of the track the engine switched to (its key = INFO, and no load of INFO's
    track latched - `CO_LDK`) is still pressed (a plain jump on the playing track; the MK2 jumps at once). Past the 720 frames an own
    pad that is held for INFO (REG + its track id) is pressed again, but a registration still needs INFO = the model's
    track (below). While a switch is pending only the same track's carried pads (a plain re-press, MK2-legal), never a
    third track. A carried pad (`pj_for`): refused (-1, the pad stays) while
    a CALL of ours is in flight, the deck registers, REC mode, the slot's loop state is 3 / 4 (`FUN_08d3974a` would register it again for INFO), the
    engine slot is invalid (`+0x14` -1) or holds another cue (MK2 `FUN_0949233e`: no press, the pad stays); dropped (the
    pad empties) when the deck slot lost it; else the deck slot gets exactly the pad's state (1 / 2: the deck's press
    sends the loop flag from it), the pad's track is noted (`CO_SWK`, `CO_PKF` 1), and the cue goes to `o8_keyon` like
    an own press - never a registration, never a track id stamp. A CALL (`pj_call`) needs INFO = the model's
    track and no cue list waiting, whatever the time; no press reaches a slot that is not registered for it. `o8_keyon` (press_pump, when the engine is free) cancels a press
    whose INFO key changed since pe_jump let it through (a load / switch first), except a carried pad's when INFO is now
    that pad's track (the engine switched to it meanwhile: the second tap of a double tap plays, as on the MK2); a
    carried pad's press that goes out opens the switch window then (until INFO holds its track or 720 frames), so a
    press cancelled there or never sent (press_pump's 180-frame give-up) opens none.
  * **The FLAC guard** (`MK2CORE_CARRYFLAC`, default 0): loading a FLAC track (desc2 `+8` == 5, desc2 = the model's
    track) drops every carried pad, also the MP3 / AIFF / WAV ones, and a FLAC track's cue (the pad's type 5) is never
    carried - so in a set with FLAC tracks carry-over works only between two non-FLAC loads - for cpudec's 6 file slots
    and its raw pass-through when they run out (`MK2CORE_CARRYFLAC=1` treats FLAC like any other track). 24-bit PCM
    is carried (desc2 `+8` is 0xc for 16 and 24 bit alike) though it uses the same cpudec slots.
    `MK2CORE_CARRY=0`: the pads empty at every load (the guards stay). Carry-over is also off on an input whose
    hc4 overview markers run (`ov_markers` reads COLTAB, where the carried colors go: the DSP mod's own route B UPD;
    the Combined markers stage turns them off). Combined's stage 2 has no
    overview layer at all (`HC4_OVERVIEW=0`, no `ov_markers` key): the gate reads `HC4_OVERVIEW` and `ov_markers` from
    the hc4 syms and asserts they agree (a missing key is never read as 'off'), and Combined make.sh stops after stage
    20 when the syms' `carry.on` differs from `MK2CORE_CARRY` ('carry-over silently off').
  * **The list context in the identity** (`MK2CORE_LISTCTX`, default 1): the XDJ-1000MK2's
    slot identity is the deck's whole 7-word track descriptor (key, id, list position, list category, the list's parent
    ids), not the 2-word key: its GUI slot list / lower marker rows (`FUN_09538264`) take engine slot s only when the
    engine record (0x0b5df958 + s*0x80: `+0x18` key, `+0x1c` id, `+0x14` position, `+0x00` category, `+0x04` / `+0x08`
    / `+0x0c` list ids) equals the current descriptor by `FUN_09445cea` (word 0 bytes 0..2, words 1..6); the deck's
    `FUN_094845f8` / `FUN_09482d00` use the same compare. The engine's own track compare (`0x09445c62`, the DJcont core)
    is the key only. The 700 keeps the same descriptor at INFO+0x20 (0x0b6c4204; the stock load `FUN_08d3a0ec` compares
    it with desc2+0x20, the deck follow `FUN_08d36a82` writes it from the engine status), and route B's engine records
    (own8 `mra`) carry the descriptor of the load each cue was registered or recorded under (Bermuda from [TRACK]:
    (3, 2, 4, 0, 0, 0), [ARTIST]: (3, 1, 2, 5, 3, 0), 2025_4: (3, 1, 5, 3, 0, 0); the same on the stock MK2, `0x0d5b0e70`).
    So `co_load` / `co_peek` take a held pad of INFO's track as own only when `co_ectx` finds its engine record's
    descriptor = INFO+0x20's (a pad of another key: the 2-word rule, load windows unchanged): the same track
    loaded through another list leaves the carried pads another load's cues (MK2: no lower boxes; the same
    list again: all). And `pe_jump` presses an own pad only when, besides its deck slot holding the cue
    (pad state 1 / 2, track id = INFO), `co_ectx` holds: an own pad whose engine record is another list's (CALL mode
    took a carried pad's letter, `co_fill`) registers again through the deck's queue (a CALL request) - the MK2's CALL
    rewrites the engine record with the current descriptor, so a later load through that list finds it
    own and through the old list not. The switch window, colors, REC and DELETE stay key-based (as the MK2
    engine's `0x09445c62`). `MK2CORE_LISTCTX=0` keeps the key-only rule.
  * **CALL registers through the deck's own queue (the XDJ-1000MK2's way).** The MK2's
    CALL (key handler `FUN_094923da`, CALL mode: a slot of type 2 -> `FUN_09485138`) only adds the slot to its deck's
    queue (`FUN_094835a8`, 0x0d5ae338) and starts the head when the add left it there (`FUN_09483c5c` ->
    `FUN_094839ee`: slot type 3 = registering, current hot cue = the slot, player state 3 / 4, the 0x16 / 0x17 pair);
    nothing outside its deck posts 0x16 / 0x17; a press or DELETE of a registering slot does nothing. Here: `pe_jump`
    presses an own pad only when its deck slot holds this track's cue (pad state 1 / 2 and track id = INFO - REG no
    longer decides an own press); a pad the deck is registering (5 / 6) or whose CALL is in flight waits (-1); any other
    own pad is a CALL: its request (p8 `CREQ` bit, `CKEY` = INFO, `CRT` = BLINK; interrupts masked) for the deck task,
    -1 now. `own8.o8_callstep` (the deck task, first thing in the key step `o8_kstep`) starts it the MK2 way with the
    700's twins: pad = loop state 5 (a cue) / 6 (a loop: cue list `+8` bit 0, `FUN_08d38bec`'s rule), `FUN_08d3880a`
    (queue add), `FUN_08d38696` only when the add returned 0 -> 0x7da -> the processor's 0x4b4 -> `FUN_08d37c3a` (the
    700's line-for-line twin of `FUN_094839ee`) -> 0x16 / 0x17 -> the reply's `FUN_08d388aa` / `FUN_08d385b4` (pad 1 / 2,
    the track id stamped, the next queue entry started). It waits while the deck's load check / load / auto-advance
    chain / REC mode run or the queue is full, drops a request whose track (CKEY) or cue list entry is not INFO's, or
    whose slot is queued / registering, or older than 720 frames. `CPEND` (the last started slot) marks the CALL in
    flight until its registration ends (pad 1 / 2 with INFO's track id: CPEND = 0, counted in CNPRESS = registrations
    completed); it is dropped when INFO changed (a load or switch) or after 720 frames, and an orphaned pad 5 / 6 (in no
    queue entry: the deck cleared its queue at a load) is emptied, the MK2's error path. No press follows the
    registration: the engine jumps on the 0x16 / 0x17 pair alone (as on the MK2: a single 0x21 jump op), so a deferred
    press (`FUN_08d391e6`) would be a second jump op (mode 2 + the cue position, ~0.1-0.25 s lost after every CALL) and
    could overwrite a user's key pending in the k8 words (press_pump's o8_keyon between the reply and the next key
    step: the CALL'd cue would play instead of the pad pressed last). The deck's own 0x17-reply cmd 1 for a loop while
    playing (`0x08d3065e..0x08d3069c`, the MK2's `FUN_0947aec2`) stays, as on the MK2. DELETE of an own pad whose CALL
    is in flight does nothing (`co_touch`, `co_callfl`). `ack_wrap` = mirror_sync + the phase-10 capture / load latch +
    the real routine, always.
  * **Not like the MK2 / open**: the stick removed or a LINK source gone (the MK2 keeps the pads and greys them, a
    press then reaches a file that is gone - the stock deck's clears may or may not fire); 24-bit PCM tracks are carried
    (no type tells them apart); a carried press with QUANTIZE on (identical command, the cross-track case is not
    measured); CUE / SLIP / an active beat loop / reverse at a switch; REC or own DELETE right after a switch (the
    processor's record cache for the switched track); Key Shift keeps its shift over a switch (`ks_load` sees no load).
    **CUE after a switch = the MK2:** engine slot 0 keeps the previous track's CUE point after a switch on route B and
    on the stock MK2; neither clears or re-registers slot 0 at a switch. CUE while playing then switches back to the
    previous track, paused at its CUE point - the MK2 in PLAY MODE CONTINUE (the default) does the same. In PLAY MODE
    SINGLE the MK2's gate `FUN_0948291c` also compares the full track id and sends nothing; the stock 700 deck compares
    only player + media slot (`FUN_08d37952`). own8 `o8_cue0` replaces `FUN_08d37952`: the stock answer, and for slot 0
    asked by the four CUE gates (bsr return `0x08d377e2` `FUN_08d377d4` = the MK2's `FUN_0948291c`, `0x08d38030`
    `FUN_08d38022`, `0x08d380a8` `FUN_08d3809a`, `0x08d3818c` `FUN_08d38152`) with INFO byte 1 != 1 and PLAY MODE
    (`[0x0a8be5c4]`, getter `FUN_08cf4488` = MK2 `FUN_0943e678`) = SINGLE also "no CUE point" when slot 0 holds another
    track (byte 2 or the id word differ; the MK2's `FUN_09445cea` compares its 28-byte id). `verify_own8`: a 1620-case
    truth table, = the stock leaf where the rule does not apply, `FUN_08d377d4` = the MK2's `FUN_0948291c` on the MK2 app
    in 60 states. CUE while paused = the MK2 (cmd 7 sets a new cue point). Existing hc4 gaps the carried pads make
    visible, not changed: DELETE mode does not end when the last cue goes, and does not record on an empty pad (MK2
    `FUN_09484062` / `d11c`, static only).
* **Checked against the stock MK2** (gdb tracer on the OS mailbox send, both machines, same folder track and steps:
  REC A / B / E / H, jumps, DELETE, BANK, press while paused, hold, reload, then E / H / C / D / G after the reload):
  the engine commands are identical (MK2 mailbox 0x3e = 700 0x3a), and so are the stick writes (DB task 0x7d6 / 0x7d7,
  0x404 / 0x407 = MK2 0x406 / 0x409). One difference left: on DELETE the MK2 also tells task 0x28 (0x3ad), the 700
  sends 0x3ac to the DB task instead (hc4's delete path) - harmless in the emulator, the stick is right.

## 8. Verification
* `verify_transplant.py`: copied code identical except literal words and hook sites (LINK stride, instant double);
  every relocated literal lands where its class says; no 700 literal left on an API entry or in the dead regions; boot /
  poster / vfs / DSP rewiring; the MP4 area words; hooks (ack_wrap, pe_jump, the stock poster entry and press literals
  back); input changed only at the listed sites; compact layout and RAM bounds (a symbol file of any other layout
  fails). The list walks are checked as described at the end of this section.
* **Dead side paths of the 8 hot cue stage are retired in stage 20** (the stage's own sources, hc4.s / stage 11 and the
  'full' build, stay unchanged): `own8.retire_hc4` folds hc4's `rec_cue` / `del_cue` VAR_P8 gates into their P8 branch
  and zero-fills 11 ranges, 770 B (`own8.HC4_DEAD`: tw_keybit's old body, lru_victim / lru_assign, the gates' LRU
  branches, dc_slots .. dc_post, del_send / del_chk, eng_hook, eng_jump's body + ej_ident, reg_ack_wrapper, the ej_* /
  lv_* / dc_* pools, ej_post); transplant zero-fills QBV's dead converter `0x091e408c..0x091e4200` (SITE_TAB, qb_conv,
  C_convert: the API words 86 -> 85). Each range only after asserting its stage labels and a SHA-256 of the input
  bytes; `fw.dead_refs` (at build time and in verify_own8 / verify_transplant) finds no word / pc-relative load / mova /
  branch into them. It decodes every halfword of the scan except the 6 reviewed data words of `own8.HC4_SCAN_DATA`,
  each only while it holds its reviewed value. `fw.fall_ins` (`own8.HC4_ENTRY`, `transplant.QBV_ENTRY`) checks that no
  code can run off into a fill: before each range start there is an unconditional branch + delay slot, then only pool
  words / nop / pad, or another fill, or QBV's pinned data, and no branch lands in between. verify_transplant takes its
  allowed hooks from these constants and pins the syms `retired` to them exactly. make.sh runs both functions again on
  the final app (stages 21..24). own8's RAM word `kslot` is `rsvd0` (a spare word, nothing refers to it).
  The remaining tails are retired the same way: rec_pump's / rec_send's / rs_gate's / the stub's VAR_P8 gates and
  ui_wrapper's two SLOT* branches are folded (8 folds in `own8.HC4_FOLDS`, each to the label in `HC4_FOLD_TO`; the P8
  path's r0 / T kept where the target reads them: rec_pump / the stub `clrt`, rec_send / rs_gate `mov #1,r0`), and 12
  more ranges are filled (23 in all, 930 B): rec_pump's refused tail + rp_p8 / rp_padst, rec_send's gate rest + rs_stock
  + rs_p8, rs_gate's &7, the stub's &7 + L_p8, ui_wrapper's LRU seed, ui_notauto's SLOTCUE stores, ui_slotcue /
  ui_slotuse / ui_slotctr and the unread pool word ui_blink (so `fw.fall_ins` can prove the pool block). VAR_P8 (still
  1: the 8 hot cues stage's tests read it) and SLOT* have no referrer left; verify_own8 checks both and pins each fold's
  output halfwords. The 8 hot cues stage's verify_delete / verify_padstate skip the cases that ran this code (VAR_P8
  poked 0; the slot-cache seed) only when the app's own syms `retired` list the fold and a zero range over that code
  (its `hc4_retired.py`), and print the skipped count; on the 'full' build they run in full. Still kept: rec_cue's
  VAR_RECLET store and VAR_HAVEEXT's 0-branches.
* **USB audio OUT callback** (`FUN_08ddf382`, the per-packet callback of the 700's USB Audio Class streaming OUT pipe 1 -
  the 700 as a computer's sound card; stub `0x08ddf0a2`, installed in the BRDY table `0x096041e0` by `FUN_08ddefc8` when
  the host picks an alternate setting). Its five pool words `0x08ddf464` / 470 / 474 / 478 / 47c (flag read, +0x2c, +4,
  +8, flag = 1) would call the 700 accessors in the zeroed core: a fatal exception at the first audio packet. Stage 20
  (transplant `DF_WORDS`) points them at the copied MK2 accessors `0x0931e0c8` / e140 / e0f0 / e118 / e0a0 (copies
  `0x0800f988` / fa00 / f9b0 / f9d8 / f960), the MK2 twin `0x09563eac`'s direct calls (no api_ shim, no mirror_sync per
  packet); opcode for opcode the 700 twins (asserted). The BRDY path's buffer helper (`FUN_08ddf360` -> `api_08bf5d44`
  -> MK2 `0x0931e168`) returns the MK2 layout's `0x11837670 + n * 0x830`: an address-only helper (no HPIA write), so
  `routeb.accessors()` skips it; stage 21 (routeb `ADDR_FNS`) translates its literal (copy `0x0800faa4`) to the 700
  twin's `0x11837bf0` (xmap, asserted). Without that each packet (most likely its DTLN bytes, at most the endpoint's
  200 / 300 - not checked; 0x800 is the buffer size) would be written 0x580 bytes low (n = 0 below the shared block, n
  = 1 inside it at P7_BASE + 0x300..). `verify_routeb` runs `FUN_08ddf360` and the stub on the interpreter against the
  stock 700 app (n 0 / 1, busy flag 0 / 1: the same results and host-port word sequence); reloc_scan's DEAD_STOCK OPEN
  list has no `_DF` entries (an exact check of the words). Whether PC audio is heard (the copied MK2 core putting the
  700 DSP into its USB-input mode) needs the player: the emulator models no USB1 function controller. MK2-exact on the
  DSP side (the host-port word sequence); two 700 details are kept: the callback's busy-flag diagnostic log call
  `0x08be0a28` (the MK2 twin only tests the flag; live stock code the stock 700 runs from this context too), and
  `FUN_08ddf360`'s pool word `0x08ddf460` stays on the `api_08bf5d44` shim (a mirror_sync per BRDY packet that the MK2's
  direct call does not have; same returned address). For strict MK2-exactness point `0x08ddf460` straight at the helper
  copy `0x0800fa28`.
* `VAR_HAVEEXT` = 1 in the image from boot (8 hot cues `build_hc4.py`, one byte at `0x080fbf20`): the model owns the
  pads during the first load after boot too (a held A-C would show no pressed highlight there). Its 0-branches are
  unreachable but kept (retiring them moves hc4 cave code, so own8's HC4_DEAD labels / SHAs would need regenerating).
  verify_padstate's first-load cases hold every pad A..H (both banks, pad D / H by its image), verify_markers checks the
  overview and the repaint frames with the image's value.
* Limitation: `retire_hc4`'s label / SHA-256 asserts need hc4 built the way make.sh stage 2 builds it
  (`HC4_OVERVIEW=0`); with the stage's own overview layer hc4's labels sit elsewhere (ui_seed `0x080facca` there,
  `0x080fa996` without it) and the asserts stop the build.
* Research knob `MK2CORE_HINTISR` (default 'ack'; make.sh's environment check refuses a changed value): 'mk2' points the
  IRQ0 pool word `0x08d2e164` at the copied MK2 DspIsr C(`0x0934b5ec`) = `0x0803ceac` (the MK2's immediate DSP-message
  path: HPIC |= 4, iwup_tsk(tsk_DJcontDspIsr)); hint_ack then stays assembled, unreferenced (syms hint
  'unreferenced'). Route B does not consume DSP messages through it: the copied 7612 recovery wakes the task late (on
  hardware hint_ack re-arms HINT).
* `verify_own8.py`: every code literal into a stock per-slot table moved to its 9-slot copy, every patch site (stock ->
  new), and on the SH-4 interpreter the patched deck functions (press gate 1..8, queue add / remove with 8 entries, slot
  map, current hot cue, REC-mode check), the 8-key routines (`o8_keyon`, `o8_kstep` against a model of the stock rules:
  1500 random states, the stock A / B / C cases, hold, tap), the subcommand, the loop builder `o8_sub2`, the stub-entry
  and cmd 1 producer checks, the scans, the 0..8 track check, the 1..8 clear, `o8_dlfill`, `o8_mirror`, the missing
  4-slot mirror (the `mirror_sync` table = `ctxmap.pairs()` without the banks; no aligned word in the image into
  `+0x44c..+0x9d3`; no old-context base load followed by such an offset; `mirror_sync` itself on the interpreter - table
  words, `+0x20` / grid words, 9-slot copies, nothing written into the 4-slot area, or all 0xA5 in a
  `MK2CORE_MIRROR_FILL` build, r1..r14 kept), CALL (`o8_callstep`: no press after a registration, a pending user key
  kept and pressed, CPEND kept by a key-step press / REC / o8_sub; the k8 key words written only by o8_keyon /
  o8_kstep; the static check that no engine command of ours exists), the retirement folds' halfwords, and P8 (the
  record cache sites / pool words / stubs, find / get / reset / init / delete check over the new records,
  `o8_recfill` / `o8_tblcopy` / `o8_recinit`, `hx_cue` / `hx_stage`, `o8_twait`, `o8_tslot`).
* `verify_carry.py`: the hook wiring, `co_load` / `co_gui` / `co_col` against a Python model of the MK2 rules (random
  states), `co_auto`, the `co_touch` matrix (mode x pad x a settled track or not), `co_rec`, pe_jump's guards /
  carried presses / refusals / the switch and load windows, the pe_jump fuzz / `co_auto` / `pe_fchk` models on CREQ /
  CPEND, the CALL request and DELETE-in-flight cases, `o8_keyon`'s cancel / double tap / switch window at the send, the
  load latch and `co_aakend`, the forward crossing, a 1200-state press fuzz (every press into a slot registered for
  it), and the hc4 stage's own code with the real hook (a same-track reload with a cleared slot; an own DELETE past the
  window). Deliberate mutations of the code are each caught. `verify_pre8.py` runs it through transplant.py's
  `hc4_syms`, so make.sh's `verify_pre8` call covers it.
* `verify_pre8.py` (SH-4 interpreter on the built image, OS calls stubbed; own8 builds only): msg_copy translations,
  REG, the D..H jump subcommands, REC, pe_jump (field by field, the slot's track id), ack_wrap, dsp_up (upload, result
  kept, area cleared), the QUANTIZE BEAT VALUE divisors; the MK2 parity rules (QUANTIZE off + bit 1, cmd 7 subcommand 1,
  cmd 24, cmd 3 D..H, cmd 1 `+0x2c` and its guard), the 15 builder pairs against their MK2 twins word for word (section
  6; 20,960 commands: beat values 0..3, cmd 24 types 0..7), the core's subcommand map, the reply handler fuzz and the
  `+0xa8d` reader scan (the run takes about 25 s); 16 single-instruction mutations of the new code (and of the two
  stock tripwires) are each caught. Its test track table (`BERMUDA`) lives there.
* `verify_routeb.py`: route B's DSP program and shared-memory translation (`ROUTE_B.md`).
* The list walks: `verify_transplant.py` with `MK2CORE_FWDWALK=1` (the default) checks GETTRACK's real MK2 body, the 4
  forward / resolve callers on it and (with `MK2CORE_BACKWALK=0`) the 2 backward ones on `gt_none`, `gt_none` on the
  interpreter, the route B GETTRACK = the stock 700 twin `0x08c011be` in 5 cases, and the 6 call sites run on the
  interpreter (section 10b). With `MK2CORE_BACKWALK=1` (the default) all 6 callers are on the real GETTRACK and there is
  no `gt_none` in the image; the symbol file's `gettrack` `fwd` / `backwalk` must equal the verify run's knobs (a
  mismatch fails); the two backward call sites send one `0x3fc` request for position - 1 at list positions 5 and 2;
  their guards from the list position load (position 0 / 1 -> no request, the id slot -1 at the 'no neighbour' join; 2
  / 5 -> the call); the serial / position / key copy after a hit = the stock 700's own fragments (serial 1 -> 0xff, 2
  -> 1, 0x80 -> 0x7f, 0xff -> 0xfe). Mutations that are caught: the fill walk guard's `cmp/hi` -> `cmp/hs` (position 1
  would call), the wrap's `mov #-1,r2` -> `mov #0,r2`, a `BACKWALK=0` image verified as `=1` and the reverse,
  `FWDWALK=0` against a walk image. Putting a backward caller back on GETTRACK fails 3 checks (in a `BACKWALK=0` run).

## 9. Known limits / open
* Reverse play / jog back past 0:00 crosses into the previous list track with `MK2CORE_BACKWALK=1` (section 10c); with
  `MK2CORE_BACKWALK=0`, and always in the preload variant (make.sh builds it with both list walks off), it stops at
  0:00.
* Registering a cue while playing (CALL, HOT CUE AUTO LOAD off) goes through the deck's own queue. A load landing inside
  a registration's processor leg (0x7da out, its 0x4b4 not back) is the stock deck's own race (as for its mid-play
  `FUN_08d3974a`): ours drops the press and empties an orphaned pad.
* Unverified: `+0x60` of loop records (MK2 1 = sub-ms grid, ours 0 since the 700 grid has whole ms); MK2 DbComm / FLAC
  parts stubbed; the 700 status words without a mapping (`+0x2c4`, `+0x310` ...).
* Mods that patch the 700's own DJcont core do not apply to this engine; QUANTIZE BEAT VALUE is carried over through
  `MK2CORE_QV` (the divisor), the others in Combined do not touch the engine.
* The cmd 3 builder `FUN_08d2f500`'s D..H subcommands (8..12 for the MK2's 10..14) and the QUANTIZE translation with
  QUANTIZE OFF are translated by `msg_copy` together with cmd 7 / cmd 24 and the `+0x2c` field (sections 6 and 7); the
  per-builder parity pass is `verify_pre8`'s 'MK2 twin'. (The MK2 helper `FUN_09479ab0`'s `+0x62` = 1 when its r6 != 1
  never happens: its three callers `FUN_09479bac` / `FUN_09479c30` / `FUN_0947a634` pass r6 = 1; the real 1 is cmd 7
  subcommand 1, `FUN_0947aa1a` with r6 = 0.)
* **Quantized BEAT JUMP / LOOP MOVE on route B** (section 6, cmd 24): MK2-faithful, but a quantized engine path
  (`FUN_09345374`) that the 700's engine never runs; the static check in section 6 found no CPU-exception site.

## 10a. Recorded hot loops on route B
* **The recorded loop end**: the REC entry carries the loop end (98340 for the 96338..98340 loop) because `o8_mirror`
  writes bank B to its own destination (section 7); the deck's cue list and the stick get it, and after loading another
  track and the track again the recorded loop loops.
* **A recorded hot loop plays as a plain cue in the same load session** (the cause is on the DSP side, not the engine).
  Both engines send the same DSP commands: at load `0x21/0x31/0x41..` (bank 1, op 1) and `0x32` / `0x62` (op 2 = the loop
  side of B / E, at the loop end 0xabf / 0x399f); on REC the same copy command `+0xe0 = 0x33, +0xe4 = 2, +0xe8 = 3`.
  The DSP copy handler (`0xc0034f40`) copies S6[src] -> S6[dst] (bank 1) and, for 0x33, the loop side (stream src+10,
  stock src+5: S6, the S5 link, the decode entry) ONLY IF the source loop side has decoded frames (gate `0xc0038df0` =
  decode entry +0xa != 0). Otherwise dst gets no loop side and plays as a plain cue. Whether a loop side has decoded
  frames is decided when it is registered (`0xc00324c0`): decode now (`0xc003259c`, S8 state 2) when the stream the
  decoder is working on is near the loop end, else defer (`0xc0032514`, S8 state 1, S5 link to the slot's bank-1
  stream at +0x12e frames; it still loops). The 700's own engine decodes B's loop side at load, route B defers it (and
  E's): timing-dependent (route B registers 9 slots, other spacing), not a port8 constant. So REC while a HOT loop
  plays copies nothing for the loop side. REC while a BEAT LOOP plays works (the live loop's side is decoded).
* **The MK2's way** (port8 hard sites H16 + H17 + one OVERRIDES entry in `src/port8.py`; DSP only, the SH-4 side is
  unchanged). The stock XDJ-1000MK2 (checked on its own emulator with a loop stick clone: host-port log + DSP store
  maps + L2 dumps): a hot loop recorded with REC while a rekordbox hot loop plays loops at once, every time (B -> C and
  the far case E -> G). Its DSP decodes every hot-loop loop side when the load registers it (S8 state 2 at MK2
  `0xc0032d60`, never the defer path `0xc0032cd4`; decode entry back 150 / forward 1 frame), REC sends only the 0x33
  copy (no re-registration, no request 0x12), and the unchanged copy gate passes. The MK2 ENGINE has no other
  mechanism: its 0x13 bank-B branch needs array B (a LOOP IN/OUT live loop), never set by a hot loop press; the
  4-slot load clears are stock MK2 code too.
  - The MK2 DSP differs from the 700 program (= port8) in exactly two places for loop sides (streams N+2..2N = 11..18):
    (1) set-cue decision: where the 700 defers, the MK2 still decodes a loop side at once when |b15(8)| < 1200 and
    b15(12) >= 80 and b15(16) > 0 (the 700 needs b15(16) >= 300); (2) per-stream walk: loop sides get a 1-frame forward
    window (b12 = 1) instead of 150.
  - H16: `0xc0032510` (first instruction of set-cue's defer path) -> `callp` to a cave = rule (1) (MK2
    `0xc0032c78..0xc0032ccc`): decode-now -> stock path `0xc0032568`, else the original `mvk .L2 1,b5` -> `0xc0032514`.
    H17: `0xc0034c08` -> `callp` to a cave = rule (2) (MK2 `0xc00354f0..0xc003550c`) -> `0xc0034c14`. Both caves: 32-bit,
    one instruction per packet, every word decode-checked by port8; only 42 DSP words change.
  - OVERRIDES[0x1182db07] = ('S2', -1): the per-stream walk's S2 base (see "Found on the way" (1) below), relevant
    because loop sides are in service at load (a re-registration of a busy stream is cleared through S2 on the MK2 and
    the stock 700).
  - Behaviour: same-session REC C while B loops -> C loops; REC G while E loops -> loops; REC D from a BEAT LOOP ->
    loops; rekordbox loops B / E loop; loop EXIT runs on past the loop end (no stall); with all 8 hot cues as loops 16
    streams are decoded at load, none deferred. Each hot loop reserves 151 frames of the decode pool (frames are 1/150
    s; pool 6692 vs the MK2's 8500), taken from the reverse buffer first; a far needle jump with 8 hot loops plays
    smoothly (the playing stream keeps 1284 frames behind / 1866 ahead).
* **Found on the way**: (1) the MK2-relative rule would relocate 0x1182db07 = S2 - 1 (base of the pre-increment byte
  walk at `0xc0034b08`, the per-stream S2 "re-registered" flags) to 0x1182e093 (S1's last byte, MK2 S1 ends at S2)
  instead of 0x1182e47f: on route B that walk would read 0x1182e094.. (12 free bytes, then the busy 0x1182e0a0..) and
  never clear an S2 flag; the OVERRIDES entry above gives the right base. (2) At a track load the engine clears DSP
  slots 0..3 only (`0x14..0x44`, `0x15..0x45`): D..H keep the previous track's registrations and decode buffers until the
  new track sets them. This is stock MK2 engine code (MK2 load function FUN_093430c0 unrolls 4 + 4 clears; the stock MK2
  sends the same eight), left as the MK2 does it. The 4 + 4 clears run only for a load with the engine's new-load bit
  (+0x24 bit 31: the first load after boot, when nothing is registered); later loads send no clears at all, a track
  without hot cues sends no slot command at all - on route B, on the 700's own engine and on the stock MK2 alike. A
  new registration invalidates a slot's stale loop side itself (set-cue op 1: S6[slot+N+1].f16 = -1, S5[slot] = 0; the
  same code in both DSP programs), and the DSP's op 4/5 releases only deferred streams, so extra clears would not free
  decoded buffers anyway. Cost: the previous track's slots keep their decode-pool frames until reused.
* **More port8 fixes** (all DSP side):
  - 0x1182dec4 (stock S8 - 36, the base of the S8 walks in the position-match function `0xc00360e4` and the slot
    command op-6 loop `0xc004778c`) is also a real scalar at 7 other sites, so no table rule catches it. Per site
    (port8.py SITE_OVERRIDES) 0x1182dabc = S8' - 36, as the MK2 (0x1182d07c, delta -0xe48); otherwise those walks read
    0x1182dee8 + 36k (S9, S3, S1, the busy block with the EDMA audio buffers) instead of S8.
  - The reset `0xc0032d74` (DSP command 3, init) clears S1 / S2 for all 20 streams, as the MK2 (stock count: 10): H14's
    routine also clears S1[10..19] and S2[10..19] (the H16 / H17 caves sit behind it).
  - S1 sits at 0x1182e044 (4 mod 8, like stock 0x1182dadc and MK2 0x1182c95c): the reset clears S1 with `stdw
    *+b8(0..32)` from S1+4. STDW / LDDW ignore address bits 2..0 on the C674x, so on the player an S1 at 0 mod 8 would
    hit S1's base word..S1[8] and never S1[9]; the emulator stores at the exact address and cannot show it. `layout()`
    asserts that every table keeps its stock address mod 8.
  - H19: the cue-point stream setup `0xc00326f0` (streams N = 9 and 2N+1 = 19, run after the cue-point reset when the
    transport word `0x11837ba4` is 98) uses the MK2's addresses (S1 +36 / +76, S9 72 / +76 and 152 / +156, S1[N] /
    S1[2N+1], S8[19]+4 = `0x1182dd90`; two values through callp caves). With the 4-slot immediates it would test / set
    S1[4], the S9[4] flag and S8[14] (state 2) - hot cue D's streams. The path is dormant on route B (the SH-4 only ever
    writes 1 to that word); it is fixed so that it cannot touch hot cue D if a command does reach it.
  - H18, the MK2 DSP's start wait: the stock MK2 DSP holds a pending start until no stream is decoding (MK2 `0xc0003aa0`
    -> scan `0xc0037fe0`); on the MK2 a PLAY pressed right after a load starts the new track ~2 s after the last slot
    registration. H18 re-points the start branch `0xc0003938` (displacement only) to a cave that scans S8[0..19] for
    state 2: none -> start (`b 0xc0007704`, counter = 0); some -> skip this output block (`b 0xc0003994` = MK2
    `0xc0003b2c`) and count; after H18_LIMIT = 2756 skipped blocks (~1 s at 44.1 kHz; the same at every sample rate, 48
    kHz is resampled to 44.1 kHz output) it starts anyway, because a stream can stay in state 2 for good in both
    programs (an orphaned decode, or a window retry while nothing plays) and the MK2's unbounded wait would block PLAY.
    Counter word H18_CNT `0x1182ddd8` (free L2 after S8[20]). The starts H18 holds are mainly the engine's load-time
    slot activations (+0xe0 0x21 per slot, sent ~10 ms after that slot's loop-side op 2), not PLAY / pad presses while
    playing (those never reach `0xc0003938`). Without H18 a loop side can be demoted by the activation's channel switch
    (REC from that hot loop = a plain cue for the session); there is no crash / hang / out-of-bounds path either way.
    ORPHANS are ignored: a stream in state 2 whose S1 service word (`0x1182e048 + 4s`) is 0 - the decode walk's prepare
    failure leaves exactly that and nothing services it again - so a stuck stream cannot cost ~1 s per slot activation at
    every load. A live decode always has S1 = 1 before S8 = 2 (set-cue `0xc0032594` / `0xc003259c`). The MK2's unbounded
    wait and a 'sticky' expired counter were both rejected (the first can block the engine's command task after its ~2 s
    activation wait, `FUN_093327b6`; the second drops the protection after one slow decode).

## 10b. CONTINUE: the forward list walk
* **Finding.** The DSP reports a forward track end (status `&2`, which CONTINUE + AUTO CUE MEMORY's advance and PLAY
  MODE SINGLE's state 4 wait for) only when the frame after the current track's last frame carries a DIFFERENT chunk
  tag word 1 = file serial, i.e. the next list track already pre-decoded by the DbComm's forward list walk (MK2
  `FUN_0932599a`, pos + 1 at `0x09326006`; the 700's twin `FUN_08bfbafa`). At the end of the LAST list track the stock
  700 shows a pad frame one past EOF, flags `0x01000100`, no end bit, the position freezes. With GETTRACK by position
  (MK2 `FUN_0932b76a`) stubbed to "no track" (`FWDWALK=0`; the unstubbed MK2 body would send the MK2's `0x3fe` = the 700
  server's CD "first song", id -1) no neighbour is ever pre-decoded and CONTINUE never advances at a track's end. The
  stock 700: CONTINUE + AUTO CUE MEMORY loads the next track and pauses at its auto cue; AUTO CUE off plays seamlessly
  into it.
* **The six callers** (rb = MK2 - 0x130e740; every one a `mov.l @(d,pc),r3 ; jsr @r3` whose pool word only that load
  reads; no `bsr` / `bra` reaches the function):

  | MK2 call | rb call | pool word (rb) | what | now |
  |---|---|---|---|---|
  | `0x09325b6e` | `0x0801742e` | `0x080174c0` | fill job `FUN_0932599a` start: id of the job's own position `+0xcc` (only when `+0xd4 == -1`) | GETTRACK |
  | `0x09326006` | `0x080178c6` | `0x08017aac` | fill job, forward walk: position + 1 (the next list track) | GETTRACK |
  | `0x093276f6` | `0x08018fb6` | `0x080191b8` | fill job, backward walk: position - 1 | GETTRACK (`gt_none` with `MK2CORE_BACKWALK=0`) |
  | `0x09328852` | `0x0801a112` | `0x0801a30c` | directional job `FUN_09328680` start: the same resolve | GETTRACK |
  | `0x09328b46` | `0x0801a406` | `0x0801a574` | directional job, track without a file (-0x16), backward: position - 1 | GETTRACK (`gt_none` with `MK2CORE_BACKWALK=0`) |
  | `0x0932909a` | `0x0801a95a` | `0x0801abc0` | directional job, track without a file, forward: position + 1 (stock skip) | GETTRACK |

  The two resolve callers ask for the job's own position, never a neighbour; loads and hot cue jumps worked while they
  answered "no track", so neither path takes them (no new DB round trip in the jump window). The
  stock 700 has all six live (its GETTRACK `0x08c011be`, six pool words).
* **Patch (`transplant.py`, `MK2CORE_FWDWALK=1`, the default).** GETTRACK keeps the MK2 body (its request goes through
  the builder `FUN_0932ad0c` whose `0x3fe` is already translated to `0x3fc`, `GT_REQ`; GETTRACK's own `bsr` to it at MK2
  `0x0932b7ae` is live); with `MK2CORE_BACKWALK=0` the two backward pool words point at `gt_none`, the same
  9-instruction "no track" answer (`param_4` = bytes 00 01 02 00, `param_4 + 4` = -1, r0 0, no request), appended last
  to the shim area (no other shim label moves); the default (`MK2CORE_BACKWALK=1`, section 10c) leaves them on GETTRACK
  and has no `gt_none`. The patch changes the 18 bytes at rb `0x0801d02a` (plus, with `BACKWALK=0`, the pool words
  `0x080191b8` / `0x0801a574` and `gt_none`). `MK2CORE_FWDWALK=0` keeps GT_STUB over the function, every caller inert
  (`MK2CORE_BACKWALK=1` is refused with it). make.sh sets both knobs to 0 for the preload variant (a FLAC neighbour
  would reach the DSP raw) and leaves them on for the flac variant.
* **Interpreter (`verify_transplant.py`).** The route B GETTRACK = the stock 700 twin `0x08c011be` (the same OS / deck
  mappings: reply wait `0x08e0148c`, release `0x08e03130`, CD-source test `0x08cf9d10`) in five cases: reply id 1234;
  id -1; position past the list's count (id dropped to -1); CD source (r0 -0x18, no request); reply timeout + caller
  abort. Compared: the 0x70-byte request (msg+8 = `0x3fc`, `+0x24` key type, `+0x2c` position, `+0x30..+0x3c` list
  context), `param_4`, r0, the sequence / pending words (`+0x790` / `+0x794` vs the stock's `+0x78c` / `+0x790`),
  ctx+0xa4 and the release. The six call sites, each run from its `mov r0,r6` to after its `add #20,r15`: forward /
  resolve send one `0x3fc` request with position + 1 / the position and the job's list context and take the reply's
  key / id; backward: with `MK2CORE_BACKWALK=0` they reach `gt_none`, no request, id -1 (with the default, position - 1:
  section 10c).
* **Stock latent path, kept.** On a reply timeout followed by the caller's abort callback, `param_4` is left stale, the
  pending word stays 1 and ctx+0xa4 stays 13 - in the stock 700 twin exactly as in route B. Not hardened (a wrapper that
  pre-writes id -1 would no longer match stock).
* **A crossing is not a load** (`verify_carry.py` 'crossing' / 'aakend'). A seamless crossing switches the engine's track
  without a 0x16 / 0x17 load pair, and that is the MK2's and the stock 700's own behaviour: neither loads hot cues at a
  crossing (MK2 `0x0949845c`, stock `FUN_08d36a82`), so the old track's pads stay and become carried pads (a press =
  the plain jump back into the old track), REG / track ids / deck slots untouched, nothing posted; INFO and the model
  follow, desc2 / CO_AAK do not. No deck re-key is needed. The same holds for reverse crossings and for the forward
  no-file skip `0x0932909a` (stock behaviour: a track without a file is skipped to the next one). A FLAC / 24-bit
  neighbour needs cpudec's VF slot / arena refusal guard (24-bit PCM must never reach port8 raw; `vf_st` counts the
  refusals); INPUT_END's `xl_rd` special case (MK2 `+0xb14` -> `0x11806bd8`) is built for one file per stream (MP3 /
  AAC). FWTRACE points (rb): GETTRACK `0x0801d02a`, forward fill jsr `0x080178c8`, forward skip jsr `0x0801a95c`,
  resolve jsr `0x08017430` / `0x0801a114`, backward jsr `0x08018fb8` / `0x0801a408` (`0x0801d02a` by default, `gt_none`
  with `MK2CORE_BACKWALK=0`), builder `0x0801c5cc`.
* **The load latch** (`pre8.py` co_ldhook / ack_wrap / co_auto, `own8.py` o8_dlfill + apply; `verify_carry.py`
  'latch'). hc4's `ui_have` - the
  only caller of `CO_LOAD` / `CO_AUTO` (and `co_aakend`) - runs on PERFORM refreshes only, and `VAR_REBUILT` is one
  flag: every cue list built while PERFORM is closed collapses into one decision at the next PERFORM refresh. A
  decision "INFO's key = co_d2's" (desc2, or CO_AAK) would be a state, not an event: (a) a browse load made with PERFORM
  closed and a seamless crossing next was never decided as a load (INFO != desc2 at the refresh), so the pads showed the
  pre-load track's carried pads instead of the loaded track's cues; (b) with HOT CUE AUTO LOAD on, a crossing (either
  way) or a carried switch back INTO the browse-loaded track, or any rebuild of its cue list, refilled the pads and
  dropped pads recorded on other tracks (the MK2 keeps them carried); (c) a stale CO_AAK made a crossing into that
  track a load. As on the MK2 (`0x0949845c`) and the stock 700 deck (`FUN_08d36a82`), only a real load loads hot cues:
  * **Set where a load happens, whatever the screen.** `co_ldhook`: the deck's 0x40f handler `FUN_08d31c14` starts every
    browse / LINK load (and instant doubles: the D&D request ends in the same 0x40f) with `FUN_08d3a0ec` through the pool
    word `0x08d31e7c` (its only reader `0x08d31dc6`, `FUN_08d3a0ec`'s only caller; `own8.apply` points it at co_ldhook in
    carry builds; 0x410 / 0x411 only clear desc2): after the handler wrote INFO (+0x3c = the auto-load flag) and before
    the engine load or the cue list - latch = INFO's key, `CO_LDS` 0, `CO_NLD`++, and CO_AAK ends (a browse load is not
    the engine's own load; this fixes (c) whatever the screen), interrupts masked, then the tail jump with the caller's
    pr / r4..r7. `ack_wrap`: the phase-10 report (the CONTINUE + MEMORY auto-advance, before the deck's AALOAD chain
    flips INFO) latches the reported key with CO_AAK, masked (r7 saved). A seamless crossing or a carried switch passes
    neither.
  * **Marked built:** `o8_dlfill` (the cue-list task, every cue list, after the stub built the model) sets `CO_LDS` = 1
    when the list's key (builder frame) is the latched track (keq), masked.
  * **Consumed by `co_auto`** (masked): no latch -> 0 (a crossing / switch / rebuild never loads; co_load keeps the pads:
    own again or carried); latch = VAR_MODELKEY (the load's own cue list) -> consumed, a load (flag set: the fill, else
    nothing); latch = INFO but not the model (a previous track's list landing during the load) or `CO_LDS` 0 (the
    auto-advance's report came, INFO not following yet; also a cue list of the old track inside the AALOAD chain) -> 0,
    kept; else collapsed (the load's list was built, another came before the GUI decided) -> consumed, `CO_NLC`++, and
    with the flag the pads become exactly the deck slots that still hold that track's cue (`pe_fchk` with key = it: REG,
    no pair pending, pad state 1 / 2, track id) - carried, color 0 (never shown: paint_bars / co_col run on PERFORM
    only, so a pad loaded and crossed while PERFORM was closed shows no color until the deck plays its track again),
    type desc2 +8 when desc2 is it, loop bit = pad state 2, LOADED 0, the FLAC guards as co_load's; flag clear: co_load's
    result stands (that load loaded nothing). With PERFORM open all along the result is the same (verify_carry compares
    both).
  * **pe_jump's load window** waits for a carried pad of INFO's track only while a load of INFO's track is latched, so a crossing back into the browse-loaded track presses at once (the MK2 jumps). co_d2 / CO_AAK /
    co_aakend stay for the file type and FLAC guard only.
  * **Races.** The writers (deck task: co_ldhook; MidManager: ack_wrap) and the reader / marker (GUI: co_auto; cue-list
    task: o8_dlfill) all mask interrupts around the words. The latch is written at the report, before the deck's AALOAD
    chain (`FUN_08d2fdd4` 428c = 1, `FUN_08d4bdb2` INFO, 2, 3, 0), and a decision on any other track's cue list keeps it
    until its own list (`CO_LDS` 0). The latest
    load wins: a browse load / instant double landing on a reported-but-not-decided auto-advance takes the latch (a
    simultaneous manual load and engine auto-advance is undefined on the stock deck too). Left: a latched load whose cue
    list never comes stays latched until the next load (`CO_NLD` / `CO_NLC` count loads and collapsed decisions).
  * Carry-off builds (`MK2CORE_CARRY=0`): no co_ldhook (the pool word stays stock), ack_wrap writes CO_AAK only, co_auto
    is the plain flag; o8_dlfill's mark is inert (nothing latches).
  * Debug words: CO block `+0xe8` latch (8 bytes), `+0xf0` CO_LDS, `+0xf4` CO_NLD, `+0xf8` CO_NLC (CO from the syms).
    Expected: a browse load with PERFORM closed (AUTO LOAD on) that crosses, then PERFORM opened: the loaded track's cues
    are carried (CO_NLC 1); the same with AUTO LOAD off: the earlier pads are carried. AUTO LOAD on, browse A, cross into
    B, record on B, REVERSE back into A: A's pads own, B's pad carried (no refill). MEMORY auto-advance with PERFORM open
    and closed: the next track's cues load (CO_NLD +1 per advance).

## 10c. REVERSE: the backward list walk
The stock 700 (hardware): reverse at 0:00 plays on into the previous list track from its end, also with AUTO CUE MEMORY.
* **Patch (`transplant.py`, `MK2CORE_BACKWALK=1`, the default with `MK2CORE_FWDWALK=1`).** The two backward pool words
  (rb `0x080191b8`, caller MK2 `0x093276f6`; rb `0x0801a574`, caller `0x09328b46`) stay on GETTRACK `0x0801d02a`, as all
  six callers of the stock twin `0x08c011be`; no `gt_none` is assembled. Against `BACKWALK=0` the only bytes that change
  are those two pool words and the 0x14 bytes of `gt_none` at the shim tail (zero here). `MK2CORE_FWDWALK=0` refuses
  `MK2CORE_BACKWALK=1`.
* **When it fires.** The fill job's backward branch (MK2 `FUN_0932599a` from `LAB_09327424`, the directional job's
  `FUN_09328680` likewise for a track without a file) runs when the backward fill of the current file is answered 1 =
  the file's start reached (job `+0x98`), the AnaMgr ring has a free entry (`FUN_0932d59c`: capacity 5 - count) and the
  walk record's list position is >= 2 (positions are 1-based; `0` / `1` take the 'no neighbour' join `LAB_09328538` /
  `LAB_09328fb6`: id -1, job `+0x30` = 1, no request). `FUN_0932504e` picks the backward mode from the DSP buffer levels
  only (no PLAY MODE test); its thresholds (0x51 / 0x87 / 0x97 frames to start a backward refill, 0x752 as the cap; from
  the decompile, 13.33 ms frames: about 1-2 s, up to about 25 s) set how far behind the play point the fill reaches.
  So the walk fires right after every load whose start point lies within that window of 0:00 - in practice every load
  at an AUTO CUE point near the start, at list position >= 2 - and again after every reader restart (hot cue jump, CUE,
  needle search) that lands in the window. This is the stock 700's own behaviour (the same code and request).
* **DB traffic per trigger.** `FUN_0932b34c` first drains a reply still pending from an aborted request (no request of
  its own); then one GETTRACK `0x3fc` request (position - 1, the job's list context; the 700 DB server task, or for a
  LINK-loaded track the server's handler that asks the peer) and its reply, polled in 100 ms steps against the job's
  abort callback `LAB_09324f74` (a new command aborts the wait: the stock stale-slot path above); on a hit the
  previous track's file is opened (`FUN_09329dee` -> `FUN_09329af2` -> MK2 `FUN_0956e6e4`, the 700's open by key / id;
  through cpudec's `c_fopen` / a VF slot for FLAC / 24-bit in the flac variant) and, when the ring's back record is not
  already that track (`FUN_0932a1ac`: back record `+0x18` != position - 1), one GETFILEATTRIBUTE round trip
  (`FUN_0932b614`) plus the analysis / grid registration of a new ring record. So: the first trigger after a load = 2
  DB round trips + 1 file open + the previous track's tail decode (0x96 frames a request, 0x4c for PCM); each later
  trigger in the same load (a jump back near 0:00) = 1 round trip + 1 open (the record is reused); list position 1 =
  none.
* **Serial.** After a hit the walk record takes serial - 1, wrapping 1 -> 0xff (`cmp/hi` against 1, else `mov #-1,r2 ;
  extu.b r2,r2`), its position - 1 and the reply's key / id - MK2 `0x09327712..` and `0x09328b62..` are instruction for
  instruction the stock 700's `FUN_08bfbafa` `0x08bfd906..` / `FUN_08bfe8d2` `0x08bfed82..` (only the stack offset of
  an unrelated local differs), and the forward walk's + 1 wraps 0xff -> 1 the same way: serials 1..255 form one ring, so
  the DSP's chunk tag word 1 (file serial) differs between the previous track's tail and the current track's head.
* **The reverse crossing path (static).** The previous track's record is pushed at the ring's back (`FUN_0932a1ac` ->
  `FUN_0932d982`: record `+0` serial, `+4..+0x14` the job's list context, `+0x18` position - 1, `+0x1c` / `+0x20` key /
  id), registered for the DSP (`FUN_0932a880`) and made the fill track (`FUN_0932a572`); its tail is decoded behind the
  current file's start. Then, by the same rule as the forward end (the frame after the boundary carries another
  serial), the DSP reports the reverse start (status `&4`, the DSP's single boundary routine `0xc0045900` sets 2 forward
  / 4 reverse):
  * SINGLE (ctx `+0x14f6` = 1, the play command carries `0x2000000` = stop at the file boundary): `FUN_0930fe08` sets
    ctx `+0x3c0` = 3 for reverse + `&4` (MK2 `LAB_09310776`) and keeps the transport from playing on (`bVar26` false at
    `LAB_09312c94`; from the decompile): reverse stops at 0:00 as on the stock 700. Without the backward walk there is
    no `&4` at all (the same as the stock 700 on list row 1).
  * CONTINUE (dB level / AUTO CUE off, and MEMORY too: ctx `+0x14f7` needs the forward direction, so the MEMORY load
    never triggers in reverse): the DSP plays on into the previous track's tail. The SH-4 notices the transport
    header's serial differs from the current record's (`LAB_09310d96`, serial register `0x1183777c` = its cached copy),
    looks the record up by serial (`FUN_0932d170`), and reloads ctx `+0x420` / `+0x424` (key), `+0x428` (list position,
    = position - 1), `+0x470` from it; `FUN_0944457e` -> the 700's `FUN_08cf9e88` (a `SYNC_BEFORE` call: `mirror_sync`
    copies ctx `+0x428` to the 700 context `+0x394` first) publishes `0x0a8be614` (position) / `0x0a8be60c` (key). The
    deck follows from there as for a forward crossing (`FUN_08d36a82`: INFO / DESC2 when LDBUSY `0x0b6c4284` == 0; GUI
    99). Hot cues: a crossing is not a load (section 10b; verify_carry's REVERSE crossing cases).
  Direction-independent code: the crossing detection, record lookup and publish are the forward path's; only the walk
  and the DSP's `&4` are new.
* **The preload variant** has no CPU lossless in the stream-open head (no FLAC relabel, `e_type`), so a walked FLAC
  neighbour would reach the port8 DSP raw as the MK2-only request type 5. make.sh therefore builds it with
  `MK2CORE_FWDWALK=0 MK2CORE_BACKWALK=0` (the GETTRACK stub): no seamless crossing, no SINGLE `&2` / `&4` and no
  CONTINUE + MEMORY advance. The flac variant takes the knobs as set (default both on).
* **Expected behaviour** (walk on). CONTINUE + AUTO CUE off: REV from a track at list row >= 2 at 0:00 crosses into the
  previous track's end (position jumps to the previous track's length, TRACK number - 1, REV kept); the same with AUTO
  CUE MEMORY (still plays through); SINGLE: REV stops at 0:00; list row 1: stops at 0:00 (no request: FWTRACE
  `0x08018fb8` / `0x0801a408` never reach GETTRACK); hot cue jumps near 0:00 on row >= 2 cause the per-trigger traffic
  above (no "1minOver", no slow blink); a FLAC / 24-bit previous track (vf_st refused == 0); a LINK-loaded track (the
  `0x3fc` goes to the peer). FWTRACE: backward jsr `0x08018fb8` / `0x0801a408` -> `0x0801d02a`, back push `0x0801ba6c`,
  back-fill send `0x08019870`, retire `0x0801f0ee` / `0x0801f024`.

## 11. The 9-slot renew table, the shadow fixes, the mirror_sync race guard
Summary and evidence in `ROUTE_B.md` ("The renew table ...").
* `slot9.py` (`MK2CORE_SLOT9`): T9 = `RAM(0x0c7a4614)`, the handler's private 9-slot copy, live; the copied walk keeps the
  MK2's words (transplant's LIST_SCAN not applied), LEAD2's base -> T9; the gate `FUN_08d96c44` 1..8; the predicates
  `rn9_pa` / `rn9_p5`; the writers' state(3) -> `rn9_w1..5` / `rn9_fill` (staging copy, one publish loop); the media
  stashes `rn9_s1` / `rn9_s3`; A3 (the notification bytes -> `0x0b6c3d48` / 49, `sync_08d4b0bc`); F2' (`sync_08d2e214`).
  Symbols `slot9` {t9, pad, rn9, sites, sync, gate, walk, a3}. RAM: the RN9 block after the carry-over block.
* `transplant.py`: the three knobs, `SYNC_HOOKS` (F1), the mirror_sync v3 lines, the set B `ms_d2` lines and `gc_refs`
  words, the whole-image asserts (nothing points into the T9 pad or T9[-1], nothing at the private A3 bytes, the sync
  shims' words are exactly their pool words, FUN_08d3a0ec referenced only by its shim). `pre8.routines(ld_fn=)`:
  co_ldhook's `L_lhfn`. `ctxmap.pairs(shadowfix=)`.
* Verification: `verify_slot9.py` (33 checks incl. the five writers against the stock MK2's on the interpreter),
  `verify_transplant.py` (the list checks knob-aware; 'shadowfix' and 'syncguard' sections), `verify_own8.py` (the mirror
  table per the knob; the F1 shim's literal as a known deck-task reference), `verify_carry.py` (the 0x40f hook through
  the F1 shim: mirror_sync stubbed and counted, so the rig keeps its planted mirrors).
* Not built: the MK2 consumer's extra slot-0 calls on byte A (`0x09482984(0)`, `0x09482bb0(0, ...)`), and the SYNCALL /
  SYNCPOST parts of the cadence design.

## 12. The 8-entry GUI deck-slot list
Summary and evidence in `ROUTE_B.md` ("`MK2CORE_LIST8`").
* `list8.py` (`MK2CORE_LIST8`, default 1, needs own8): `layout()` G (0x90) + F (0x160) after RN9; `routines()` `l8_pass`
  (emitted last); `apply()` the 19 pool words (POOLS), the 5 immediates (IMMS), the pass pool word, asserting UNCHANGED16
  and the handler's own8 inputs (mra, the kind table, the slot id). Symbols `list8` {on, G, F, g_size, f_size, l8_pass,
  sites, imm}. `transplant.py`: `LIST8_ON`, the layout / routines / apply calls.
* Verification: `verify_list8.py`; `verify_own8.py` (LIST8 note + pool word check), `verify_slot9.py` (the RN9 end is
  G's start when LIST8), `verify_transplant.py` (the list8 sites / immediates as hooks).
* Not ported: the MK2's REC-time entry (flag 0x80, `FUN_09498cec`), its entry color word and D..H column marker bits, its
  previous-state block; the 700's alternate handler `FUN_08dc57d8` keeps 3 slots (no MK2 twin).

## 13. The relocation residue: the dead MK2 runs in COPY
COPY takes whole address ranges, so it also takes 1072 bytes of MK2 code that the stock MK2 itself never runs. The tracer
never reaches them, so their `mov.l` literals would stay raw MK2 addresses (21 call sites in the stage 20 output, 19 in
the final app; block C's are removed by routeb's xl_rd rewrite of the raw word `0x093250bc`). `reloc_scan.UNRELOC_MK2`
pins them as "found <= declared".
* `fw.DEAD_RUNS` (7 runs, (lo, hi, guard, name)): A `0x09320114..0x093201ea` (InBufMngSub, two out-of-line DSP-status
  waits, inlined in the live handlers), B `0x09324f78..0x09324f8a` (MidManager, an unused abort callback; the stock 700's
  twin `0x08bfb036` is dead too), C `0x09324ffc..0x0932504e` (MidManager, a DSP buffer-level predicate), D
  `0x09332986..0x093329c8` (the DSP doorbell `0x11838110` wait; stock-700 twin `0x08c07fbe`), E head
  `0x0934b134..0x0934b16e` and E tail `0x0934b194..0x0934b27a` (the beat-grid snap helpers "nearest beat" / "nearest bar
  start"; E tail is entered from E head's `bf/s 0x0934b166` and its `bra 0x0934b16a` (-> `0x0934b1dc`) across a pool
  shared with live code, and holds a second function `0x0934b1ea..0x0934b27a` after E head's `rts 0x0934b1e6`; stock-700
  twins `0x08c1f37c` / `0x08c1f424` dead too), F `0x093865ae..0x09386742` (two read_at helpers in the FLAC parser's
  unit). Dead in the MK2: no Ghidra function or xref, no aligned image word (P0 / P1 / P2), branch, mova or switch
  table into them, untraced by `inventory.trace`, each after an rts / bra + slot. The stock-700 D twin `0x08c07fbe` has
  3 aligned resource-data words pointing into it (`0x08fe74e0` = `0x88c07fc0`, `0x090921e0` / `0x09092b28` =
  `0x08c07ffc`) that no code reads.
* Decision: the runs stay the MK2's bytes in place (zeroing = 1072 bytes off the MK2; excluding them from COPY is
  impossible for 6 of 7 runs - live code and its pool sit on both sides - and E tail alone would move every later copy
  address by 208 B). `transplant.py` relocates their 13 dead-only literal words `fw.DEAD_LITS` (no traced reader, each
  read by a run) the way the traced literals with the same MK2 value are relocated: `0x09320208` -> `0x0800f7f4`,
  `0x093250a4` -> `0x0801b350`, `0x093250bc` -> `0x0800c100` (route B's xl_rd `0x0806c000` after stage 21, caught as
  C(g)), `0x093250c0` (MK2 .bss) -> `0x08beb118`, `0x09332b50` -> `0x0800ece4`, `0x0934b43c` / `440` / `450` ->
  `0x0803de4c` / `0x0803de3e` / `0x0803e7d2`, `0x0938675c..0x09386768` -> `0x08045c8e` / `0x08045d16` / `0x08045bd8` /
  `0x08045c1a`, `0x0938676c` (MK2 memcpy, ext) -> `0x08e1d2e0`. C's DSP base `0x093250b8` = `0x11837620` stays (class dsp,
  translated by xl_rd at run time like the live raw words). Symbols: `dead_lits` (MK2 pool address as a hex string ->
  copy address). Entered by mistake, the runs run the MK2 logic on the copied callees the live code uses, not RGB data.
  No player-visible change (the runs stay unreached).
* Checks: `transplant.py` asserts at stage 20 (runs untraced, one span with the guard, MK2 bytes, guard rts / bra, no
  traced code between guard and run; each DEAD_LITS word untraced, read by a run, class code / bss / ext with a target
  and a traced twin). `verify_transplant.py`: the runs untraced and hook-free (their bytes stay under the code-identity
  check; only the 13 words join its literal exceptions), the 13 words = the relocation of the traced words with the
  same MK2 value in the stage 20 output, computed from the output. `routeb.py`: the GEN rewrite matches `C(g)` only (a
  lost DEAD_LITS word changes its count and stops the build). `reloc_scan.mk2_residue` (on the FINAL app): the residue
  must be EMPTY; per run: untraced, bytes = MK2, the guard halfword and its slot = the MK2's and an unconditional
  delayed branch, no traced code between guard + 4 and lo and the untraced halfwords there = MK2 (traced pool words
  there - E tail's 6 relocated live words - are not compared), no traced branch / table, literal or data word into it,
  no pc-relative branch from an INSTRUCTION into its copy (inside the spans: traced MK2 code, or a halfword a later
  stage changed that is not a pool word; halves of traced pool32 / pool16 / DEAD_LITS words and untraced MK2 bytes are
  data - relocated pool words `0x08012480` 'bb00', `0x0803db26` / `0x0804255a` / `0x0804255e` 'a805' decode as
  branches; outside the spans every halfword counts); the 13 words = the single value the traced twins hold in the
  final app (closes the ext / bss blind spot: F's memcpy and C's .bss word are never seen otherwise); coverage (every
  mov.l in a run reads a DEAD_LITS word, a traced pool word or a dsp / const value: 23 + 20 reads, the only other
  `0x093250b8`).
* The proof's limit: "no referrer" covers words, mova and pc-relative branches; a pointer computed as base + offset (a
  mov.w offset table, add #imm) is not ruled out (`inventory.trace` leaves 34 `jmp @Rn` unresolved in COPY).
* `0x0958becc` (called "lock helper" in older notes) is dly_tsk, `0x09587d40` / `0x09587dd4` are loc_cpu / unl_cpu: all
  three are relocated.

### 13b. The same class outside the section 13 runs
An enumeration of every untraced copied `mov.l` whose literal still held its MK2 address found 47 wrong words in 16
more blocks (B01..B16), all dead in the stock MK2 and unreached on the 700 (each proved, then attacked by a refuter).
No live bug: the one live piece is B08's head, our gridfix stub. Same rule as section 13: the MK2 bytes stay, the
dead-only literals get the live relocation.
* `fw.DEAD_RUNS` +24 runs (31 runs, 8392 B): B01a/b libFLAC safe_malloc_mul_2op_ / FLAC__bitmath_silog2(_wide), B02 /
  B03 the out-of-line Pro DJ Link beat packet sends (700 twins 0x08bf03d0 / 0x08bf083a dead), B04 an InBufMngSub
  handshake, B05 / B06 the level -> delay table (inlined in FUN_0931f110), B07 InBufFile request / ack (700 twin
  0x08bfa410), B09 a DbComm request wrapper, B10 / B11a / B11b InBufMng lookups, B12 a dly_tsk thunk, B13a / B13
  MidManager setters, B14 the DJcont debug-trace ring (700 twin 0x08c1fcae), B15 the TxDspDEC oserr handler, B16a..g the
  libFLAC fixed.c encoder split at its own pool islands (B16g ends at the end of COPY span 2). Guard = the unconditional
  delayed branch ending the code before the run, traced or the run before it (E tail, B01b, B06, B11b, B13, B16b..B16g).
* `fw.DEAD_LITS` +43 (56). A literal with a traced twin gets its value (43 of 56); without one (13): `fw.DEAD_EXT` for
  ext (4 MK2 -> 700 functions: malloc 0x095a64cc -> 0x08e1d1b4, log() 0x095a61de -> 0x08e1d0ae, the SHC 64-bit compares
  0x095a51c8 -> 0x08e1c56c / 0x095a5200 -> 0x08e1c584; each the exact `mapping.Matcher` twin, asserted at stage 20; 8
  words), `RAM()` for bss (3), `MD()` of the already copied .data object 0x13ba00e8..0x13ba00f4 for mdata (2).
* `fw.DEAD_PINS` (3 words with no 700 equivalent, kept at the MK2 value): 0x0924cda0 = 0x095a5190 (B01b's SHC signed
  64-bit a<b: the 700 has only unsigned / reversed variants), 0x0934bf38 / 0x0934bf3c = 0x13ba00f4 / 0x13ba00f8 (B14's
  wp32 / wp16, not in a copied MD object). transplant asserts each unchanged, read by dead runs only, and still
  unrelocatable (ext: not in emap / DEAD_EXT, no Matcher twin; mdata: MD() None); one that becomes relocatable stops the
  build. Wrong on the 700 by construction, dead code only.
* Gridfix (B08): the MK2 function under the stub can never run its own logic; its tail 0x0932af20..0x0932af52 (copy
  0x0801c7e0..0x0801c812, up to the live entry 0x0932af52) and its only literal 0x0932b14c (copy 0x0801ca0c, MK2
  0x0958bca0, read by 0x0932af36 only) are zero (a stray entry = a clean illegal-instruction exception, not a pop of a
  frame never pushed).
* Symbols: `dead_lits` (56), `dead_pins` (MK2 pool address -> copy) and `md` ([MK2 lo, MK2 hi, copy] as hex strings).
* Checks: `verify_transplant.py`: the hooks cover 0x0932af08..+0x4a and 0x0932b14c; the run pin is 31 runs / 8392 B;
  the DEAD_LITS rule = the twin / DEAD_EXT / RAM / MD rule from the output and `S['ram']` / `S['md']`; the 3 pins are
  unchanged MK2 words read by dead runs only; the gridfix tail + literal are zero. `reloc_scan.mk2_residue`: the section
  13 checks for all runs, the pins, the general check and the gridfix tail. Data words count only even values (instruction
  pairs of ours hit B16b / B16c as odd words); every even word `phys()` folds counts; the pc-relative scan decodes bra /
  bsr / bt / bf(/s) and mova (`c7xx`; the one c7xx into a run on the final app, `0x0804669e` in B16b -> B16d, is
  untraced MK2 bytes, dead to dead, exempt; none into the gridfix tail); it exempts the halves of a word a `mov.l`
  instruction reads (inside the spans a traced one, outside any: the shim pool word `0x0804fb6c` 'a830') and pool halves
  even where inventory marks them code (B07: `0x08013e28` 'b1e4'); check 3 the new value rule; 3b the pins; coverage
  includes the pins (162 reads); check 6 (general): no untraced copied `mov.l` whose halfword is still the MK2's (294
  sites) reads a word still holding its MK2 address-class value (code / ext / bss / glob / mdata / rodata), in a run or
  not, pins excepted; check 7 the gridfix tail.
* Still not covered: 39 untraced blocks outside DEAD_RUNS (1758 halfwords) are not proven dead; their literals are all
  right today and check 6 pins them. The 34 unresolved `jmp @Rn` and base + offset pointers stay the proof's limit.

### 13c. PTN5: the copied servicer no longer drives a 700 port pin
The copied MK2 TxDsp servicer `FUN_09312f76` and its helpers do byte read-modify-writes of SH7724 PNDR `0xa4050138`
bit 5 (pin PTN5). The bit goes HIGH while audio moves and LOW about 20 passes after it stops; on the MK2 it looks like a
mute-release or "audio active" line (inferred, there is no MK2 schematic here). The stock 700 bootloader sets PTN5 as
an output driven LOW (PNCR 0x9400, the MK2's value too) and the stock app never moves it. The 700 net is unknown: the
MAIN schematic is in RRV4638, not here. It is not the audio mute, the DSP reset or the PHY reset (inferred from
working audio and LINK), so most likely the pin is unconnected; a hard tie would make HIGH an output contention.
* Fix: `fw.PTN5_POOLS` lists every COPY word holding PNDR (6, any mirror) with every mov.l that reads it (15: 13
  traced, plus the dead U01/U02 helpers). `transplant.py` points the six words at a private 16-byte slot `ptn5` at the
  RAM block's end, after list8 F, inside the boot clear; syms key `ptn5`. The MK2 flag and counter logic (+0x15c /
  +0x160) runs unchanged: no code branches on the byte. The pin keeps the stock 700 level, and the unlocked stock
  bit-6 pulse `FUN_08de5d2e` can no longer race a bit-5 write. Not the DSP program, start-up or EMIF.
* Build guards (transplant): the six are the only COPY words with PNDR, they are still the MK2 word, their readers are
  exactly the listed 15, and each reader is `mov.b @Rn,r0; and #223 / or #32; mov.b r0,@Rn`.
* Checks: verify_transplant: no word of the stage 20 output holds PNDR in any mirror; the six point at `ptn5`; nothing
  else points there. verify_slot9 / verify_list8: the block ends with that slot right after the last block (list8 F,
  else RN9). The make.sh final-app check: no PNDR word in the final app, the six still point at `ptn5`.

### 13d. Dead side paths retired
No path on route B duplicates a command or job of the copied MK2 engine. What is dead is hc4's stock-engine registration /
LRU / delete-bridge code and QBV's converter, and the research-knob off-branches. The dead code is retired in stage 20
as described in section 8.
* Open (decided by their reports): `msg_part` REG tracking, the MK2 pre-start step `FUN_0948ce86` in o8_callstep, the
  cache finder `FUN_08d8c1f2` stamping deck slots 0..3 only (MK2 9), `VAR_HAVEEXT=0` fallback, `FUN_08dc57d8`'s alternate
  mode, hint_ack vs the OS wake (`MK2CORE_HINTISR`, section 8), the brake ramp on route B.
