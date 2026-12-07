# 24-bit PCM as 16 bit, and FLAC / ALAC decoded on the main CPU (route B)

Modes of one stage (`build_cpudec.py`), always the last step of a route B build (make.sh stage 23):
* **PCM only** (every route B build; 7 KB): 24-bit WAV / AIFF files reach the engine as 16 bit. Route B's DSP stops on
  24-bit PCM chunks (below); nothing else is touched. A FLAC file is refused (`nodec`).
* **PCM only + pass** (`CPUDEC_PASS_FLAC=1`, make.sh flac): the same, but a FLAC file reaches the engine raw: the
  engine's own FLAC code (the MK2's) parses it and the 700's DSP decodes it (src/lldsp).
* **Lossless** (`CPUDEC_LOSSLESS=1`; make.sh does not set it): the same as PCM only plus FLAC, decoded on the SH-4.
  ALAC is not decoded (it did not play on the player): the load message and the stream-open switch leave ALAC (type 6)
  alone, so the engine refuses it with E-8305 as every build without ALAC does. The ALAC code in vfile.c is kept behind
  `CD_ALAC`, which no build defines, and Apple's decoder is not compiled; the ALAC notes below describe that unused
  code. Lossless route B refuses an ALAC .m4a at the open (`alac`, below) unless the deck is loading an ALAC track (then
  it passes and the parse still gives E-8305): an ALAC NEXT list track is no neighbour instead of a failed load.
  The DSP program is route B's, unchanged.

## Why the lossless mode decodes on the SH-4
A decoder module that keeps its code, stack and buffers in the DSP's external SDRAM does not decode in real time on a
real 700. The 700's DSP program never makes that SDRAM cacheable (no MAR / L2CFG / L1DCFG write; only L1PCFG), so every
access goes to the 16-bit SDRAM uncached. The main CPU has caches and plenty of headroom, and DeckVolve's FLAC mod
showed SH-4 decoding on a real 700. (src/lldsp avoids the SDRAM problem by decoding in L2; the SH-4 decoder costs
display frame rate, which is why make.sh flac uses the DSP.)

## How
The engine is told the track is an AIFF and reads a virtual one:
* **Load message** (`sh4glue.c c_msgcp`, on the deck poster's memcpy word `0x08d2ecc8` after the transplant's
  `msg_copy`): a load (cmd 2) with file type `+0x3c` 5 (FLAC) gets type 12 (AIFF). (`+0x4c` is the track's list position
  = the TRACK number, not a codec word: it is never touched. Writing a codec number there shows TRACK 03 on FLAC tracks
  and on any AIFF at list position 6.) An ALAC file (type 6) is left to the engine (E-8305).
* **Stream-open switch** (`0x0801dcf8`, 11 WAV / 12 AIFF / 1 MP3 / 2-4 MP4 / 5 FLAC / 6 ALAC on a request record the
  deck fills, not the message): a 10-byte head at `0x0801dd02` -> `entry.S e_type`, which turns 5 and 6 into 12.
* The load message and stream-open switch hooks are lossless only; the PCM-only mode leaves both as they are (a 24-bit
  WAV / AIFF already loads as a WAV / AIFF).
* **vfs** (`sh4glue.c`, `entry.S`): the engine's 29 literal words for fopen / fclose / fread / fseek / ftell / feof /
  filelen (`build_cpudec.py VFS_WORDS`) -> `e_*`. Each open is probed (length, 12 bytes, back to 0): a 24-bit WAV /
  AIFF -> a virtual 16-bit one; lossless only: "fLaC" -> a virtual AIFF, a noted ALAC file id -> the same for its ALAC
  track; anything else passes straight through. The calls carry the
  file's reference record as their last argument (the vfs reads it); the decoder's own reads pass the record of the
  call it is answering.
* **The virtual file** (`vfile.c`): a 54-byte AIFF header (FORM / COMM / SSND), then 16-bit big-endian samples (a WAV
  source: a 44-byte RIFF / fmt / data header and little-endian samples). 24-bit sources are delivered as 16 bit
  (rounded, triangular dither from a hash of the sample's place, so a re-read gives the same bytes): route B stops on
  24-bit PCM (below). FLAC / ALAC: 44.1 / 48 kHz, mono / stereo; other rates are refused (the engine then reports an
  error, as for any unplayable file).
  * 24-bit PCM: a WAV (format 1, or WAVE_FORMAT_EXTENSIBLE with the PCM subformat; 3-byte samples) or an AIFF / AIFC
    'NONE' / 'twos' / 'in24' (big-endian) / 'sowt' (little-endian), mono / stereo, 44.1 / 48 kHz (what route B's own
    parsers take, the AIFC compressions other than NONE included, so they play as
    on stock; macOS afconvert itself writes 24-bit AIFC as 'in24'); an AIF source becomes a plain AIFF (COMM 18); the
    chunks are walked for fmt / data or COMM / SSND. Blocks of 4096 frames are read and converted, two kept. Anything else (16 bit, 17..23 bit, float,
    other codecs) passes through, or is refused when the engine would stream it raw at 24 bit (Refusals).
  * FLAC: libFLAC 1.4.3 (`../flacdsp/libFLAC`, integer only). Sequential reads decode on. Seeks use a frame index
    learned while decoding (fixed block size: the end of each frame = the start of the next, from libFLAC's decode
    position); a frame before a known one is found by searching back for its header (CRC-8, frame number) and
    confirmed by decoding it (it must end where the known frame starts); otherwise libFLAC's own seek. Two decoded
    blocks are kept.
  * ALAC: Apple's decoder (`../flacdsp/alac`). The MP4 sample tables (stsz / stco or co64 / stsc / stts) give every
    packet's offset and size; a packet = a block, so any position is one read. The length: iTunes' gapless tag
    (`iTunSMPB`), else `mdhd`, else the packets (the last packet's padding is not part of the track).
* **Memory and stacks**: one block of an OS fixed-size memory pool (acre_mpf / tget_mpf) at the first open: seven 16 KB
  stacks (one per slot, VF_SLOTS 6, one for opens; `run_on` switches with a TAS.B lock, the caller's stack if taken) + an
  arena: 1 MB lossless (a FLAC slot ~150 KB, an ALAC slot ~155 KB; the engine holds at most 5 handles at once: 3 fill-walk
  locals + 2 per-ctx caches, see Refusals), 384 KB PCM only
  (a 24-bit stereo slot ~56 KB).
* **Code**: 7 KB (PCM only) / 61.6 KB (lossless) after the route B image (the image's end rounded up to 4 KB) or, with `CPUDEC_INSIDE=1` (make.sh), inside the dead DSP program area, built with sh-elf-gcc 14 `-m4-nofpu -mrenesas
  -mdiv=call-div1` (no FPU / FPSCR instruction: checked on the compiler's assembly); the toolchain has no libgcc, so
  `sh4rt.S` / `sh4rt.c` supply `__udivsi3`, `__movmem_i4_*` (GCC's special-function contracts) and `__udivdi3` /
  `__clz*`. `entry.S` keeps MACH / MACL across every call from the 700's code.

## Refusals
The forward walk (the DbComm task pre-decoding the next list track, MK2 FUN_0932599a) opens more files than a
load. A file this stage should make virtual must never reach the engine raw: with no free slot, no memory or
no OS pool a 24-bit WAV / AIFF would pass as 24 bit (port8 PCM16_END problem) and a FLAC as "fLaC" bytes labelled AIFF
(unplayable: the walk would skip to pos+2). So `vf_open_ex` gives a verdict and `c_fopen` acts on it:

| verdict | when | c_fopen |
| --- | --- | --- |
| VF_OK | a slot opened: a 24-bit WAV / AIFF (route B), a playable FLAC (lossless) | the handle, virtual |
| VF_PASS | not ours: 16-bit PCM, MP3 / MP4 (AAC; a broken MP4), no fmt / COMM (also one cut off by the end of the file), under 42 bytes; what route B's own parsers reject (below), which the engine then reports unplayable as the MK2 does; a FLAC the 700 cannot play (rate, depth, channels, block size, broken metadata, no first frame like STREAMINFO: the engine's AIFF parser rejects its "fLaC" bytes) | the handle, raw |
| VF_REFUSE | ours but no free slot (`slot_full`), no memory or no OS pool (`nomem`; a FLAC also needs libFLAC's output buffers: its first frame is decoded at the open), a vfs read / seek error (`io_err`: also a short 12-byte magic read, route B only), a 24-bit file the engine's parser would accept and stream raw that this does not convert (`wide`: block align != ch * 3, channels 0 or (AIF) beyond its 3-bit field, no / empty samples, a chunk cut off by the end of the file before them), a FLAC in a PCM-only build (`nodec`), route B: an ALAC .m4a (`alac`, below) | the real file closed again (`V_FCLOSE(f, ref)`), errno -5, returns 0 |

**ALAC .m4a (route B lossless only, `mp4_alac`):** a file with "ftyp" at 4 whose moov > trak > mdia > minf >
stbl > stsd entry is 'alac' is refused (`alac`), unless the deck's last load message (c_msgcp, cmd 2) was an ALAC track
(`vf_alac_load`: its opens pass, counted `alac_load`, and the parse refuses it with E-8305 - with the refusal
alone a direct ALAC load shows E-8302 3620); AAC ('mp4a'), a broken MP4 and anything unreadable pass, at 0.
PCM-only builds (no load-message hook, MK2CORE_FWDWALK forced 0) pass every .m4a.
Why: the fill walk pre-opens the NEXT list track whenever the play (or a hot cue preloaded near the end) reaches the
last second; an ALAC neighbour opened fine, its parse failed (MP4 path "[ERR]ALAC:maxFrameByte", -2 -> -21) and the
engine reported "DJcont ErrEnd E8305" for the deck, so the track being LOADED failed (a hot cue in the last second of a track whose next list row is an ALAC file; the stock
700 fails the same way, the stock MK2 plays ALAC). A refused open alone still fails the load (E-8302 3620: the walk marks the stream); `transplant.py` MK2CORE_NBNONE
turns that branch into the walk's no-next-track path (docs/ROUTE_B.md).

What route B's parsers reject (rb 0x08041a48.. WAV, 0x08042684.. AIF; the MK2's, strings "[ERR]WAV:..." / "[ERR]AIF:..."
at 0x08054b14..): WAV format other than 1 (so WAVE_FORMAT_EXTENSIBLE raw too - converted here when it is 24-bit PCM
that fits), more than 2 channels, a rate other than 44100 / 48000, bits other than 16 / 24; AIF bits other than 16 /
24, more than 2 channels (a 3-bit field), the same rates, a COMM size other than 18 in an AIFF form / not over 18 in an
AIFC, an AIFC compression other than NONE / twos / in24 / sowt (sowt = little-endian; a 24-bit one of the four is
converted, the sample size taken from COMM as the engine does - CoreAudio instead reads any 'sowt' as 16 bit, so the
host test hands afconvert an 'in24' copy as its reference). So 17..23-bit, 32-bit, float,
6-channel and 96 kHz files pass and are unplayable as on the MK2.

* Without a free slot or memory the file is classified in a stack-local scratch `vf` (never handed out; a .bss one would
  grow the code image). Without the OS pool `vf_classify` runs on the caller's stack.
* The engine's answer to a 0 from fopen: the open wrapper rb 0x0801b3b2 (MK2 0x09329af2, the only fopen site) sets
  its error flag; in the fill walk forward ctx+0x34 = -0x12 (end of stream), backward ctx+0x30 = -0x12; FUN_0932bfcc
  only logs (and FUN_0932ba70 stores an error code at ctx+0x3a). A refused neighbour = no neighbour: the play stops at
  the track end as on the last list row, never pos+2 (close, not exact: no neighbour leaves +0x34 = 1).
* A refusal at LOAD time takes the same E_IO path (FUN_0932ba70); what the deck then shows is unverified. It is not
  rare for every class: a `wide` file (above) and a FLAC in a PCM-only build are refused at every load; slots,
  memory and I/O errors only when they run out / fail.
* Stale slot: if the vfs hands out a handle value that still has a slot (closed without our fclose), `c_fopen` drops
  that slot first (`cd_stat[4]`), so the new file is never read through the old virtual file.
* The bound: one fopen site, reached from the fwd-cache open (ctx+0x798), the bwd-cache open (ctx+0x79c) and the walk
  directly; walk and fill job run in one DbComm task, so opens are serialized. Holders: 3 FUN_0932599a locals + 2
  per-ctx caches = **at most 5 handles at once** for the deck (the walk closes the current fwd handle before its pos+1
  GETTRACK). VF_SLOTS 6 = 5 + 1 spare; each extra slot would cost another 16 KB stack from the pool.
* Arena (lossless 1 MB): a FLAC slot ~49 KB for the decoder + ~66 KB for libFLAC's output buffers, both at the open
  (the first frame is decoded there, so an open without that memory is refused instead of failing the
  engine's first read) + its index (~16 KB for 6 min, up to 64 KB) + the backward window, now STREAMINFO's max frame
  + 64 (VF_WIN_MAX 64 KB only when the stream does not say). 5 typical
  FLAC slots fit; 5 worst-case ones (~1.2 MB) do not - an open that finds no memory is then refused (not passed raw);
  a later read that finds none (a larger block in a variable-block-size stream) fails (errno -5); without memory for
  the backward window the frame search falls back to libFLAC's seek. 24-bit
  PCM: 5 x 56 KB = 280 KB of the 384 KB PCM-only arena (all of it at the open).
* Counters (`vf_st`, syms 'vf_st' + 4 * i): failed +40, slot_full +44, nomem +48, io_err +52, wide +56, nodec +68 (a
  refusal counts `failed` and `refused` once and one reason), inuse +60, inuse_peak +64 (slots open now / most at
  once). `cd_stat`:
  [0] pool failures, [1] stack collisions, [2] relabelled loads, [3] probes, [4] stale slots dropped, [5] opens failed.
  In a walk: failed 0, inuse_peak <= 5, arena_peak < 0x100000.

## Cost on the SH-4 (instructions, the SH-4 code on the Tweaks interpreter, `verify_cpudec.py` rig)
| source | per stereo frame | per second at 48 kHz |
| --- | --- | --- |
| FLAC 16 bit | ~310 | ~15 M |
| FLAC 24 bit (to 16) | ~400 | ~19 M |
| ALAC 16 bit | ~830 | ~40 M |
| ALAC 24 bit (to 16) | ~1020 | ~49 M |
Reverse play: FLAC ~1 extra read and decode per frame stepped back; ALAC one read per packet. A folder track without
rekordbox analysis is read whole by the engine for its overview waveform: that decodes the whole file once (a burst of
CPU at load).

## Verification
* `tests/cpudec/run_host_test.sh [<files>]`: first `test_vfile --cases` (lossless) and `test_vfile_pcm --cases --pcm`
  (vfile.c without CD_LOSSLESS): the open verdicts on files it builds in memory (WAV / AIF the engine rejects pass,
  24-bit ones it would stream raw refused, cut-off chunks, read errors in the magic / chunk walk / FLAC metadata /
  first frame, a FLAC memory sweep through `hostmem.c`'s malloc budget, no memory for 24-bit PCM, PCM only: FLAC
  refused; 24-bit AIFF / AIFC NONE / twos / in24 / sowt converted, whole files against their source bytes); then,
  for the files given, vfile.c on the host against libFLAC (FLAC) and macOS afconvert (ALAC, 24-bit WAV / AIF; a
  24-bit AIFC 'sowt' through an 'in24' copy):
  header, sequential reads in odd pieces, 2000 random reads, reverse play (warm and cold), the engine's probe pattern;
  16 / 24 bit, 44.1 / 48 kHz, mono, cover art, 1152-sample blocks; a 96 kHz FLAC and an AAC .m4a refused. All equal.
* `verify_cpudec.py` (in make.sh, mode from the .syms.json): only the expected words differ (PCM only: the vfs words,
  nothing else); the appended code is a fresh build of the sources; on the SH-4 interpreter whole 24-bit WAV / AIFF
  files this script writes (stereo / mono, 44.1 / 48 kHz, WAVE_FORMAT_EXTENSIBLE, AIFC 'NONE' / 'twos' / 'in24' /
  'sowt', odd chunks before the
  samples; 16-bit WAV / AIFF pass through) and, lossless, e_type, c_msgcp and whole FLAC files (16 / 24 bit, mono, 1152
  blocks): bytes, end of file, errno -14, random reads; given as arguments, real files against the host decoder.
  PCM only: a FLAC is refused (nodec).
  Refusals (MultiRig, a handle per open, a failing fread): slots full / arena full / no OS pool -> fopen 0, errno -5,
  the real file closed; 16-bit / MP3 pass; slots and memory reused; stale handle dropped; the parser-mirroring PCM
  verdicts (pass / wide); read errors (io_err); the backward window = max frame + 64; lossless: a sweep of
  the arena's free space - every FLAC open is refused (nomem) or its first read works.

## Route B stops on 24-bit PCM (delivered as 16 bit)
A real 24-bit AIFF (Apple's) gives E-8302 (000B) on route B and the deck loads nothing afterwards; the stock 700 plays
it. Cause: a 24-bit chunk (14112 / 15360 B) fills the DSP's whole input
buffer 1 (0x118381e0..0x1183bde0), where port8's tables would sit. They are placed above the largest 16-bit chunk
(`port8.PCM16_END` 0x1183a9e0) and this stage turns 24-bit WAV / AIFF into 16 bit (docs/ROUTE_B.md "24-bit WAV / AIFF").
AAC: the files used here give E-8304 on stock, route B and this build alike.
