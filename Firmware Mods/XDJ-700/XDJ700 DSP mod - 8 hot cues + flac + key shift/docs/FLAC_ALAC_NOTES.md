# FLAC / ALAC support — notes

Findings from the 8-hot-cues / 9-slot DSP work that matter for lossless decoding.
Background: the MK2 lossless decoder is split SH4 (libFLAC 1.3.1) + DSP, so it needs a whole-engine port, not a DSP swap.
These notes are about the surrounding plumbing, not the codec itself.

## Audio file-read / delivery path (SH4 MidManager) — the same plumbing a decoder feeds
* `tsk_DJcontMidManager` task (XDJ-700 ctx 0x09d24340, size 0xa9c) owns per-slot audio delivery. Sub-tasks seen in the string
  table: `tsk_DJcontInBufMng` / `...InBufMngSub`, `sem_DJcontMidManager_discfread` (disc file read), `mpf_DJcontMidManager_sndPly`
  (send-to-play memory pool), `mtx_DJcontMidManager_TxDSP` (DSP transmit mutex). Same module names on the MK2.
* Per-slot audio buffer pool: two banks at 0x09d2c160 / 0x09d2e170 (bank stride 0x2010), sub-buffers stride 0x804, memset by
  FUN_08c036dc before first read. The record descriptor field +0x20 points at a slot's buffer (values 0x09d2c18c/990/d194 seen).
* Pre-read request type 0x12 carries the read parameters; descriptor ctx2 = *(ctx+0x20), fields +0x74 type / +0x78 slot /
  +0x98 request / +0x9c.. frames + start frame.
* Error surface: "E-8302 CANNOT PLAY TRACK(0658)" + GUI "Media or File is collapsed or unavailable" is the failure the
  file-read / InBufMng path throws when delivery breaks (observed when the array-B banks were relocated wrongly). Useful as a
  known decode/read-failure signature when bringing up a new codec.

## Decoded-audio format into the DSP
* The DSP engine (C6747 program embedded in MAIN at +0xe770 <-> DDR 0xc0000000) is the MK2 engine built with N=4 vs N=9; it takes
  2N+2 PCM streams via HPI, per-slot status blocks at shared 0x11837ba0 + idx*0x84. A lossless path must still hand the DSP PCM in
  this same stream/HPI format, so the codec runs upstream (SH4 or a decode task) and feeds the existing delivery path.

## Open questions worth answering for lossless (overlap with the 9-slot work)
* Does the file-read path care about codec at the MidManager level, or only deliver bytes? (If it only moves PCM frames, the codec
  is purely upstream and the MidManager is codec-agnostic.) Tracing discfread/InBufMng for the 9-slot work will touch this.
* Where PCM sample rate / bit depth / channel count are set per track (needed to configure a decoder's output).

## Pre-roll / beat-grid machinery
* Per-cue pre-roll ranges are built by FUN_08bf0466(ctx, _, beatgrid, cueidx, stackbuf): it reads the per-track BEAT GRID
  (pointer seen = 0x0cdc0e68, a `count @+4` then 0x10-byte beat entries at +0x14; count 0x31a = 794 beats) and writes frame
  offsets of the beats around the cue into a stack buffer, later copied into the slot record (+0x24..+0x50). Driver loop in
  FUN_08be9054, once per cue (8x).
* Per-slot runtime state is cross-linked: a slot record's +0x20 is a pointer into a SEPARATE region at ~0x09d28xxx/0x09d29xxx
  (not the 0xa9c MidManager context). A lossless path that needs to know decode/seek windows will meet this beat-grid +
  external-state structure, so map it once here.

## How the MK2 does it (route B context)
* Without MK2CORE_FLAC the transplanted MK2 engine's FLAC / ALAC SH4 helpers are stubbed and the 700 DSP has no decoder:
  the 700's FOLDER browser lists a FLAC, but loading it ends in "E-8302: CANNOT PLAY TRACK(375F)".
* The MK2 decodes on the DSP: its DSP program holds the full libFLAC 1.3.1 stream decoder (state strings, metadata, cue
  sheet messages) and the "ALAC Plugin"; the 700 DSP program has none of it. MK2 SH4 = parse / seek / feed, as for MP3.
* The programs are the same codebase: MK2 0x7a900 bytes, 700 0x5f4c0. Function-level match (entries = direct call
  targets; exact normalized bodies 218, similar 211): the MK2-only code reachable from its FLAC / ALAC glue is 282
  functions, ~32,900 instructions (block 0xc005a000..0xc0077d40 + glue 0xc0049e00..0xc004d8c0 + helpers
  0xc00534e0..0xc0058f20), with 51 external callees that have 700 twins. The MK2 also changed shared framework functions
  to reach it (e.g. MK2 c004b080 = 700 c0049c94 calls the MK2-only c0049e0c / c004a62c / c004a914 / c004b480 / c004c1e0;
  MK2 c004b9d4 = 700 c004a5a4 calls c0049f78).
* Not an option: the MK2 DSP program behind the 700's start-up code. Its buffers are laid out for 64 MB of DSP memory
  (constants up to 0xc3f00000: 0xc1000000 x74, 0xc3600000 x34, 0xc3f00000 x68); the 700 has 32 MB (its own up to
  0xc1f00000).

## The SH-4 side of FLAC (MK2CORE_FLAC=1)
* Reference: the stock XDJ-1000MK2 in the emulator plays FLAC and ALAC (the emulator always runs the real DSP program;
  the setup's "DSP module" is only a native speed-up of its hot code). FLAC request (type 5) at MK2 shared +0xab0:
  +4 bits 0x10, +8 channels 2, +0xc max block 0x1200, +0x10 rate/1000 0x30, +0x14 total samples, +0x18 data length,
  +0x1c min frame, +0x20 1, +0x24 6, +0x28 min block, +0x2c max frame; ALAC (type 6) carries the 'alac' magic cookie.
* The MK2 main CPU has NO libFLAC (the libFLAC strings / CRC tables in the MK2 MAIN app are inside its embedded DSP
  program 0x08001000..0x08088af0). Its FLAC / ALAC support: the helpers 0x0938c5a4.. plus a C++ file-info class
  (0x09473942, vtable 0x0811964c, base class 0x0811991c in the media module 0x094b974c..0x094c1730), all copied
  (fw.FLAC_COPY, 25 spans / 76 KB, closed under literal pools).
* Two 700 facts the FLAC build works around: (1) the 700's malloc has no heap (its sbrk 0x08c52672 returns 0) ->
  the MK2 allocator is copied and its sbrk is flac_sbrk on (2) a block of an OS fixed memory pool created at init
  (acre_mpf 0x08e02bc0, get_mpf 0x08e02ff8; the kernel allocates it from region 2, which has ~3.6 MB free after boot:
  free list 0x0b0e5d54). The same block holds beat-grid buffer 1 (the code area is full); rodata that does not fit
  spills, with the .data copies, into the dead 700 DJcont area after the RAM block.
* Affects every route B build: the MK2 has 256 MB of RAM and keeps .data at 0x13b96e0c..; 46 literal
  words in the copied engine point there. The emulator maps 256 MB for the 700 as well, so it works there; the real
  700's RAM ends below 0x10000000. transplant.py gives each such object an initialized copy with relocated pointers
  (class 'mdata').
* The request words the transplanted code sends are identical to the stock MK2's. The MK2's browser parses the file under
  the cursor (its FLAC file-info parse 0x0938de84), which can look like part of the load of a neighbouring ALAC file.
* The MK2 DSP program cannot run on the 700 (64 MB layout), so the DSP side is the 700's own program with a decoder module.

## The 700 DSP side (`src/lldsp/README.md`)
* A decoder module (GCC for C674x, no B14 use) at DSP SDRAM 0xc1f40000, written there by the main CPU's DSP
  uploader at state 3; 13 retargeted engine calls in the 700 DSP program put it behind the AAC decoder interface
  (type 5 -> 4). The module is checked and started at the first FLAC request.
* The 700 DSP stack is 3068 bytes (0x11804f00..0x11805afc) with live code below it; libFLAC needs ~4.8 KB. A decoder on
  that stack overflows into the code ("E-8302" / "DSP hang", "core stopped (undefined instruction) at 0x11804aa4").
  The module runs on its own 16 KB stack.
* Buffering copied from the MK2: decode when max-frame bytes are buffered (MK2 b14[1332] = the STREAMINFO max frame).
* The main CPU (MK2 code) sends streams from the first audio frame or from the block the DSP's seek lookup named, so the
  DSP sees no metadata; the module still skips metadata itself if a stream starts at "fLaC".
* 96 kHz files are refused (E-8305) like the 700's own 96 kHz files.

## ALAC on route B
* The MK2's ALAC path is its AAC path: stream command 6 (0x0932c92c) -> MP4 parser 0x09385b9c (finds 'alac') -> request
  type 6 with the 36-byte 'alac' atom at +4 -> the MP4 sample reader 0x09396000 feeds the packets. Checked on the stock
  MK2 with a stick holding ALAC files only: no lossless parse (0x0938632c / 0x0938de84 = the FLAC file-info parse,
  libFLAC init_FILE 0x094b9bea; "[ERR]FLAC:..." strings) runs at all.
* The MP4 reader's static area (0x0c36b64c; AAC 0x8008 bytes, ALAC 0x70008) must be among the copied statics (only two
  literals point at it). Without it an ALAC read of 0x6ea60 bytes goes through the dead core area into the 700's code
  (0x08c655e0 = file offset 0x69c1c of the track), the next call into it hits an illegal instruction and the 700's error
  handler resets the CPU; AAC loads write up to 27 KB over the copy of the next statics block. Found with gdb: the
  fault's saved registers (0x0b707e80..), code bytes at the fault = audio data, a fread trace (700 0x08ddfc96) with
  buffer and size; DMA writes do not trigger CPU watchpoints.
* Each ALAC packet reaches the DSP behind a 7-byte header from the reader (0x0939707c): FF F0, rate index << 4 |
  channels, 32-bit big-endian length with the header. (A DSP decoder that expects bare packets re-syncs all the time and
  finds no packet in the DSP memory dump.)
* Debug recipe: `C66X_JIT_PROFILE=<dir>` -> `ram_2.bin` (DSP SDRAM, wait until written), symbols from a module build
  with the module's ELF, struct offsets from the C6x compiler (offsetof table in a probe object).

## ALAC track length in the browser (`transplant.py` INFO_LEN_*, ALAC builds only)

* Symptom without the fix: an ALAC file of 180.48 s shows 0:45 in the browser's info panel; REMAIN (the MK2 engine's own
  parse) is right.
* Cause: the 700's own file info (FUN_08c55bf4, folder browsing) takes an MP4 track's length from its packet count:
  FUN_08c5ab5e(count, info + 0x88) counts 1024 samples a packet for MP4 (AAC). ALAC packets hold 4096 (2116 x 1024 /
  48000 = 45.1 s). The stsd handler (FUN_08b2d3de) stores codec 5 at info + 0x48 and the ALAC header's frame
  length at info + 0x4c; the length call ignores them. The stock 700 never plays ALAC, so it does not matter there.
* Fix: `alac_len` (transplant shim, MK2CORE_ALAC=1 only) in front of FUN_08c5ab5e at the MP4 branch's two calls (their
  pool words 0x08c56288 / 0x08c564f8, used by nothing else): codec 5 -> count x packet size / 1024 (64-bit product).
  verify_transplant runs it on the interpreter (codec 5 / 4 / 0, packet sizes 4096 / 4352 / 0, 1 000 000 packets);
  builds without ALAC keep the stock calls (checked).

## A decoder in the DSP's SDRAM is not real time; the SH-4 route (`src/cpudec/README.md`)
* A decoder module that runs from the DSP's SDRAM does not decode FLAC / ALAC in real time on the player.
* Cause: the 700's DSP program writes only L1PCFG (`c004f104`); no MAR, L2CFG or L1DCFG: its SDRAM is uncached, and the
  module (code at 0xc1f40000, its 16 KB stack, libFLAC's buffers) runs there. ~640 emulator cycles per stereo sample
  without memory stalls; with an uncached 16-bit SDRAM access per load / fetch, far more than the DSP has. Making it
  cacheable would mean MAR193 for a 16 MB region the 700 program shares with EDMA / HPI: coherency the emulator cannot
  check, so not done.
* The CPU route: the deck's load message and the engine's stream-open switch call the track an AIFF; the engine's vfs
  calls on it are answered by a virtual 16-bit AIFF decoded on the SH-4 (~310 / 400 instructions per frame for 16 /
  24-bit FLAC, ~830 / 1020 for ALAC).
* Engine facts used: the deck -> engine load message (cmd 2) carries the rekordbox file type at +0x3c (1 MP3, 4 AAC
  .m4a, 5 FLAC, 6 ALAC .m4a, 12 AIFF) (+0x4c is NOT a codec word, it is the track's list
  position = the TRACK number; c_msgcp never writes it); the stream-open switch
  0x0801dcf8 reads the type from a request record the deck fills ({device word 0x00020300, file id, type}); the vfs
  calls: fopen 0x08de4aa0 (ref, &{device word, file id}, 5, ...), fread 0x08ddfc96 (buf, 1, n, f, ref), fseek
  0x08de00d6 (f, off, whence, ref), ftell 0x08de0364 (f, ref), feof 0x08de0510 (f, ref), filelen 0x08de0e7a
  (f, &len, ref), fclose 0x08ddf992 (f, x); errno set 0x08c65860, get 0x08c6585a; a short read must leave errno -14.
* Route B does not play 24-bit PCM (E-8302 000B; stock does): hence 16-bit output (src/cpudec).
