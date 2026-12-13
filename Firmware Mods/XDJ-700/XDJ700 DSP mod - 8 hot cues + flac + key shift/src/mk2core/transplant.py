"""transplant.py <in app> <out app>: the XDJ-1000MK2's DJcont module (MidManager, InBufMng/Sub, InBufFile, TxDsp
PCM/DEC, DspIsr, DbComm; built for 9 cue slots) with the audio-library code only it relies on, and the MK2's C6747 DSP
program, put into the XDJ-700 app in place of the 700's own (4-slot) DJcont.  See docs/MK2_TRANSPLANT.md.

The MK2 code is copied span by span (relative branches and literal pools stay valid; each span moves by a multiple of
16), every 32-bit literal it reads is relocated (inventory.py classes, mapping.py / manual.py targets), its OS tables and
strings come along, its static RAM moves to a new block (zeroed at init), and the 700 is rewired:
  boot     the two DJcont init calls -> an init shim (clears the new RAM) -> the MK2 inits
  API      every literal word in the 700 that points at a 700 DJcont entry point -> a shim that replaces the 700
           context pointer (0x09d24340) in r4..r7 with the MK2 one and jumps to the MK2 counterpart
  DSP      the uploader's blob pointers and sizes -> the MK2 DSP program (appended)
Layout: compact (code in the 700's dead DSP program area, RAM in its dead DJcont core area, the DSP program after the
input image).  Env: MK2CORE_HC4_SYMS (the 8 hot cue stage's symbols, default <input>.syms.json), MK2CORE_QV (the
QUANTIZE BEAT VALUE word), MK2CORE_GRID_POOL=1 (beat-grid buffer 1 in the MP4 area's OS pool block, leaving the dead
DSP program area after the code free for a later stage: src/cpudec, CPUDEC_INSIDE=1), MK2CORE_DSP (hex: where the DSP
program goes, default the first 64 KB boundary after the input's end; route B puts the port8 program there too),
MK2CORE_INSTD=0 (instant double: the MK2's stock code), MK2CORE_FWDWALK=0 (GETTRACK by position fully stubbed;
default 1: the list walk live), MK2CORE_BACKWALK=0 (with FWDWALK=1: the backward (pos-1) callers on a
'no track' stub, only the forward half live; default 1: both directions live, as the stock 700), MK2CORE_DESCFIX=0
(the deck's sync phase-shift context word stays the 700 ctx; default 1: the MK2 ctx, see DESC_POOL), MK2CORE_IDSTART=1
(the LINK start waits until the master reaches the park beat, see IDSTART; default 0: the MK2's wait, start at the
master's next beat; the deck's hold places the copy), MK2CORE_HOLDSYNC=0
(the copied MidManager's call of the deck's play-status getter 0x08d4d760 without mirror_sync; default 1:
through a sync shim, so the deck's sync callback holds the copy at the start like the MK2, see HOLDSYNC_FN),
MK2CORE_SLOT9 / MK2CORE_SHADOWFIX / MK2CORE_SYNCGUARD (default 1 each, all 0 = the HOLDSYNC
build: the MK2's 9-slot renew table + A3 + F2' (slot9.py), the 0x40f load start / status set B / +0x430 mirror fixes,
mirror_sync v3; see SLOT9_ENV), MK2CORE_LIST8 (default 1: the 700's GUI deck-slot list 8 entries
wide like the XDJ-1000MK2's, list8.py; 0 = the stock 3-entry list).
Writes
<out>.syms.json (MK2 -> new addresses, shims) and a report."""
import json, os, sys, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B, PROJ, COPY, BSS, phys, DEAD_RUNS, DEAD_LITS, DEAD_EXT, DEAD_PINS, uncond_delayed, PNDR, PTN5_POOLS
from fw import FLAC as FLACV, FLAC_COPY
from fw import dead_refs, fall_ins
import inventory, mapping, manual, reach, ctxmap, pre8, own8, slot9, list8
from sh4asm import Asm

OLD_CTX, OLD_CTX_SIZE = 0x09d24340, 0xa9c          # the 700 DJcont context (the deck reads it)
MK2_CTX = 0x0b5df450                              # the MK2 DJcont context
MK2_INIT, MK2_INIT2 = 0x0934bf5c, 0x0934c44e
OLD_INIT, OLD_INIT2 = 0x08c1fddc, 0x08c20276
# DSP program blobs: the uploader's literal pool (700) and the size functions' literals
UPL_POOL = {0x08c378f8: 0xa8001000, 0x08c37904: 0xa8001010, 0x08c3790c: 0xa800e760, 0x08c37918: 0xa800e770}
SIZE_LITS = {0x08d78ac4: 0xd750, 0x08d78ac8: 0x5f4c0}
MK2_DSP = (0x08001000, 0x08088af0)                # L2 header + L2 blob (0xd1d0) + DDR header + DDR blob (0x7a900)
MK2_DSP_DDR_HDR = 0x0800e1e0
MK2_DSP_SIZES = (0xd1d0, 0x7a900)
DSP700 = (0x08001000, 0x0806dc30)                 # the 700's own: L2 header + blob (0xd750) + DDR header + blob (0x5f4c0)
DSP_VER_LIT = 0x08c37604                          # pool word of the DSP version getter 0x08c373ae (L2 header +2)
UPLOADER, UPLOAD_CALL_LIT = 0x08c3777c, 0x080009f0   # the DSP uploader; the startup's (only) pool word for it
# MK2 functions copied whole with their literal pool rebuilt next to them (their pool lies far after the code)
SINGLE = {0x094466d8: 0x5e}
# 700 deck functions called by the copied MK2 code that read the old context directly (docs/SH4_MIDMANAGER.md): the
# core's status publish 0x08cf9e88 (ctx +0x38c..+0x3c8, the grid +0x3a8 -> deck context +0x1854 -> the waveform's
# beat ticks, request block 0x0c0ce408 +0x14)
SYNC_BEFORE = {0x08cf9e88}
# + the deck's play-status getter 0x08d4d760 (MK2 twin
# 0x094997c4), called by the copied MidManager FUN_09332b70 (pool word MK2 0x09332e28) right after the engine has started
# the copy of an instant double / sync-on LINK load (LINK start 0x09343fa0 -> FUN_0933720a / FUN_09338b44 / FUN_0933aba8).
# The getter reads the request descriptor through the 700 ctx: pool word 0x08d4d950 = 0x09d24360 (ctx + 0x20, a literal
# with no context-base load) -> +4 (the engine's play state, 2 = playing), +0xc4 -> +0x104 (analysis /
# grid), ctx +0x2e4 / +0x2e8.  Under route B ctx + 0x20 is mirror_sync's shadow, last copied before the start, so without
# the shim it still reads the parked state at this call: the getter returns 1 (not 2), FUN_09332b70 skips the deck's sync callback
# FUN_08d42af4 (its MK2 twin 0x09490764 asks the DJcont sync API 0x093185b6: copy one beat ahead of the master -> 'wait',
# follow state 5, rate 0 until the master reaches the park point - the stock MK2's hold at every start) and 2 ms later the
# deck's own state-4 branch (API 0x0931803a with r4 = 0) sets state 6: the copy plays from the park point at once, one
# beat ahead.  With the sync shim the state is 5 at every start and is released at the master's crossing (with
# MK2CORE_IDSTART=1 on top the copy starts one beat behind - so IDSTART is off by default).  With mirror_sync first the
# getter sees the engine's own state, as the MK2's twin reads its live descriptor (0x0b5df470 = MK2 ctx + 0x20).  No DSP,
# RAM or layout change (one more 24-byte shim).  MK2CORE_HOLDSYNC=0: the call goes straight to 0x08d4d760.
HOLDSYNC_ENV = os.environ.get('MK2CORE_HOLDSYNC', '1')
assert HOLDSYNC_ENV in ('0', '1'), 'MK2CORE_HOLDSYNC: 0 or 1'
HOLDSYNC_ON = HOLDSYNC_ENV == '1'
HOLDSYNC_FN, HOLDSYNC_MK2, HOLDSYNC_WORD = 0x08d4d760, 0x094997c4, 0x09332e28   # getter, its MK2 twin, the copied pool word
if HOLDSYNC_ON:
    SYNC_BEFORE.add(HOLDSYNC_FN)
# Three knobs, default 1; all three 0 = the HOLDSYNC build's bytes.
# MK2CORE_SLOT9 (slot9.py): the MK2's 9-slot list-renew table T9 = RAM(0x0c7a4614) live (the copied walk with the MK2's
#   count, LEAD2's base, the five renew writers filling slots 4..8 the MK2's way through a staging copy, the gate 1..8,
#   the two predicates over 1..8), A3 (the core's hot cue notification bytes -> the deck's own 0x0b6c3d48 / 49, so the
#   700's consumer FUN_08d3c198 runs, behind sync_08d4b0bc) and F2' (LEAD2's live-ctx compare behind sync_08d2e214).
#   0 = the 4-slot table (the walk 2 x 48, LEAD2 indexing 0x0a8be3a0 by the current hot cue: D..H
#   landed on the deck record and beyond), the handler's private 9-slot copy never written, the notification bytes private.
# MK2CORE_SHADOWFIX (needs SLOT9): F1 = the 0x40f load start FUN_08d3a0ec behind sync_08d3a0ec (co_ldhook's literal on
#   carry builds, the pool word otherwise); F3 = ctx status set B (+0x3f0..+0x424, ctxmap.SETB, the two entry pointers
#   through grid_back, 4 GREF words); F4 = the SlipBack Tr +0x430 <- MK2 +0x4ec (ctxmap.CTX430).  The mirror: 131 -> 144
#   words.  SHADOWFIX without SLOT9 would let F4 bring the 4-slot LEAD2 index to life (the deck record for D..H).
# MK2CORE_SYNCGUARD: mirror_sync v3 - the 24-byte tail merge masked as one run (an interrupt wake + same-byte write could
#   be lost, +0x14ec torn), a redo (up to 3 passes in all) when another mirror_sync started meanwhile (stamp = PASS +
#   BUSY), MACH / MACL kept (grid_back's dmulu.l), every masked section with its own `stc sr` (the caller's SR is never
#   held across the word phase), GREG +0x28 = redo passes, +0x2c = budget exhausted (diagnostics; the header's 2 spares).
SLOT9_ENV = os.environ.get('MK2CORE_SLOT9', '1')
assert SLOT9_ENV in ('0', '1'), 'MK2CORE_SLOT9: 0 or 1'
SLOT9_ON = SLOT9_ENV == '1'
SHADOWFIX_ENV = os.environ.get('MK2CORE_SHADOWFIX', '1')
assert SHADOWFIX_ENV in ('0', '1'), 'MK2CORE_SHADOWFIX: 0 or 1'
SHADOWFIX_ON = SHADOWFIX_ENV == '1'
assert not (SHADOWFIX_ON and not SLOT9_ON), \
    'MK2CORE_SHADOWFIX=1 needs MK2CORE_SLOT9=1 (F4 would make the 4-slot LEAD2 index reach table 2)'
SYNCGUARD_ENV = os.environ.get('MK2CORE_SYNCGUARD', '1')
assert SYNCGUARD_ENV in ('0', '1'), 'MK2CORE_SYNCGUARD: 0 or 1'
SYNCGUARD_ON = SYNCGUARD_ENV == '1'
# MK2CORE_LIST8 (list8.py, default 1): the GUI deck-slot list 8 entries (the MK2's handler /
# init / builder)
LIST8_ON = list8.LIST8
GREG_REDO, GREG_EXH = 0x28, 0x2c                  # (SYNCGUARD) the GREG header's two spare words: diagnostic counters
SG_PASSES = 3                                     # (SYNCGUARD) mirror_sync passes at most (the first + 2 redos)
# F1: the 0x40f handler's load start (pre8 co_ldhook's literal on carry builds, the pool word LD40F_LIT otherwise)
LDSYNC_FN, LDSYNC_POOL = pre8.F_LOAD40F, pre8.LD40F_LIT
SYNC_HOOKS = {LDSYNC_FN} if SHADOWFIX_ON else set()   # sync shims called from 700 words, not from copied code
# A3: the copied core's two pool words of the hot cue notification bytes (MK2 0x0d5ae824 / 5 -> the deck's own)
A3_WORDS = dict(zip(slot9.A3_WORDS_MK2, zip(slot9.A3_MK2, slot9.A3_BYTES)))
ACK_FN = 0x09332a7c                               # MK2 MidManager -> deck reply ("ack") of a processed command
ACK_RESUME = 0x09332a88                           # after its 5 pushes and the pc-relative literal load at +0xa
ACK_LIT = 0x09332b60                              # that literal (the pool-get function)
# the 700 deck's poster 0x08d2eaba, re-done without its deck-state side effects
DECK_G = 0x0b6c5318                               # +0 = the deck's mailbox id (sender), +0x10 = its message pool
GET_MPF, SND_MBX, SET_FLG, MEMCPY = 0x08e02ff8, 0x08e0136c, 0x08e009ac, 0x08e1d2e0
CRE_MPF = 0x08e02bc0                               # cre_mpf / acre_mpf (id 0): the kernel allocates the area
# The MP4 (.m4a: AAC / ALAC) sample reader's working area.  The MK2's MP4 parser (0x09385b9c -> 0x09395ec8) and
# reader (0x09396000) keep their sample-size / chunk tables and the read buffer in one static area from 0x0c36b64c:
# AAC uses 0x8008 bytes of it, ALAC 0x70008 (448 KB; the reader reads up to the rest of it at once).  Only these two
# literals point there, the rest of the copied code reaches it through the pointers they store, so the area is not
# in the private statics (manual.PRIVATE_GLOB ends at 0x0c36c000): every AAC load would write up to 27 KB over the copy of
# the next statics block and an ALAC load would run past the dead core area into the 700's own code (reset).
# So it gets its own block of an OS fixed memory pool (the init shim) with the ALAC area
# cut to MP4_ALAC (an ALAC packet is <= 4096 x 2 x 3 + 8 bytes; the reader re-reads at a packet that does not fit);
# the init shim writes the block and the two sizes into the six pool words.  Until it has (no pool block), the sizes
# are 0: the MK2's own check then refuses the file (the parser's capacity test fails) and nothing is written.
# The ALAC size word stays 0 (no ALAC decoder on the 700: an ALAC file is refused at the parse, E-8305, instead of a
# request type 6 nothing answers); MP4_ALAC still sizes the pool block (MP4_BLK).
MP4_LIT_BASE = (0x09395ff4, 0x09396238)            # 0x0c36b64c, in 0x09395ec8 / 0x09396000
MP4_LIT_AAC = (0x09395ff8, 0x0939623c)             # 0x8008: the AAC area
MP4_LIT_ALAC = (0x09395ffc, 0x09396240)            # 0x70008: the ALAC area
MP4_BASE, MP4_AAC, MP4_ALAC_MK2 = 0x0c36b64c, 0x8008, 0x70008
MP4_ALAC = 0x10008                                 # the ALAC area here: tables <= 0x23fc, so >= 55 KB of read buffer
MP4_BLK = (max(MP4_AAC, MP4_ALAC) + 15) & ~15
GRIDP = os.environ.get('MK2CORE_GRID_POOL') == '1'   # grid buffer 1 in the MP4 pool block (see the docstring)
# MK2CORE_FLAC=1 (fw.FLAC_COPY, the 8 Hot Cue Preload + FLAC variant only, make.sh flac): the copied MK2
# allocator needs a heap (the 700's malloc has none).  It is the tail of the MP4 area's OS pool block: block = the MP4
# area (MP4_BLK) + grid buffer 1 (MK2CORE_GRID_POOL, required) + FLAC_HEAP = 0x70010 bytes (448 KB:
# FLAC_POOL 0x60000 + MP4_BLK).  The init shim stores the heap's break and end in two RAM words at the END
# of the RAM block (fl_w); flac_sbrk (manual.FLAC_SBRK, the MK2's sbrk 0x094b13c6) moves the break.  No block: both 0,
# flac_sbrk fails (-1), the FLAC parser reports an error, .m4a sizes stay 0.  MK2CORE_ALAC=1 (needs MK2CORE_FLAC=1): the
# ALAC size word = MP4_ALAC (an ALAC file goes to the DSP as request type 6) and alac_len (below).
# (MK2CORE_FLAC) rodata objects of the FLAC code whose end the generic rule (the next referenced address, at most 8 KB)
# puts far past the object: the third FLAC file-info vtable 0x08119ba4 (the base class's derived twin; 58 entries of
# {0, 0, method}, 0x2b8 bytes, then 0xffffffff words), copied for 8 KB otherwise.  {start: length}
ROD_FLAC_LEN = {0x08119ba4: 0x2b8}
FLAC_HEAP = 0x60000 - 0x14030                      # FLAC_POOL (0x60000) minus grid buffer 1 (0x14030): 0x4bfd0
ALACV = os.environ.get('MK2CORE_ALAC') == '1'
assert not ALACV or FLACV, 'MK2CORE_ALAC=1 needs MK2CORE_FLAC=1'
assert not FLACV or GRIDP, 'MK2CORE_FLAC=1 needs MK2CORE_GRID_POOL=1 (the code area has no room for grid buffer 1)'
# ALAC builds: the 700's own file info (FUN_08c55bf4, used for folder browsing) takes an MP4 track's length as its
# packet count through FUN_08c5ab5e, which counts 1024 samples a packet (AAC) for MP4.  The stsd handler (FUN_08b2d3de)
# stores the codec (info +0x48: 4 AAC, 5 ALAC) and the packet size (+0x4c: 0x400, or the ALAC header's frame length,
# 4096) in the same info block, so an ALAC file would be listed at a quarter of its length (0:45 for 3:00).
# alac_len, put in front of FUN_08c5ab5e at the MP4 branch's two calls (their pool words, used by nothing else), scales
# the count by packet size / 1024 for codec 5.
INFO_LEN_FN, INFO_LEN_LITS, INFO_LEN_USERS = 0x08c5ab5e, (0x08c56288, 0x08c564f8), (0x08c56246, 0x08c5628c)
INFO_CODEC, INFO_FRAMES, INFO_LEN_BLK = 0x48, 0x4c, 0x88    # r5 at the calls = info + 0x88
# The PRO DJ LINK player table (without the stride fix, loading the track a linked master plays jumps to the track
# END). The MK2 load function FUN_093430c0 starts an instant double ("start where the master is", load command bit 30)
# at the master's beat + 1 / + 2 of the copy's own beat grid: it reads the master's beat from its player table 0x0c7b6f7c
# (+0x28: 0x0c7b6fa4; -0x78 + 0xa0: 0x0c7b6f04) as base + player x 292 (`mov #73,rN; shll2 rN; mul.l`). The two globals
# map (position votes) onto the 700's same table 0x0a8d01c8 at the same offsets, but the 700's entries are 284 bytes:
# its own twin FUN_08c172ba is the same code with `mov #71` at the four matching sites (0x08c17954 / 0x08c17a78 /
# 0x08c17d2c / 0x08c17f72). With 292 the MK2 code read 8 bytes x player past the master's beat word: on the player a
# large value (a beat past the grid's end = the end), in an emulator -1 (no master beat = the cue). These four sites
# get the 700's stride; nothing else in the engine indexes that table (checked: no other `mov #73` + shll2 + mul.l).
LINK_STRIDE = (0x09343744, 0x0934387e, 0x09343ce2, 0x09343f06)
LINK_IMM_MK2, LINK_IMM_700 = 73, 71                # x 4 = 292 / 284 bytes a player
# The second half. At 0x0934387e the compiler reuses the
# stride register: `mov #73,r6; shll2 r6; mul.l r1,r6` and then `add #52,r6` (0x0934388c) = 292 + 52 = 0x158, the word
# offset of the LINK branch's wait loop (word read at 0x093438a8: MK2 +0x158, the DSP's "blocks behind" of the playing
# stream; 700 +0x130 through the map, the word the 700 twin's loop 0x08c17a9a polls). With the stride alone (#71) the
# loop polled 284 + 52 = MK2 +0x150 = 700 +0x128, the DSP's free block-pool count (never 0): it ran once without
# waiting, the accessor FUN_0931b870 right after (0x093439be: +0x154 + +0x158) still read 0 and the load gave up
# quietly. So LINK_OFFS: `add #52,r6` -> `add #60,r6` (71 x 4 + 60 = 73 x 4 + 52 = 0x158), the loop waits for the DSP
# exactly as on the MK2 (0 = keep polling; mailbox abort only) and the give-up at 0x093439e0 stays the MK2's.  The other
# three stride sites redefine their register before any other use (verify_transplant's reuse guard).  No bypass of the
# give-up at 0x093439e0 is needed: route B's DSP fills both words - header copy 0x11804d00 every block step, sum 40
# at the accessor with the offset fixed (a branch past the give-up, `mov #3,r0; shll8 r0` -> `bra 0x09343ab0; nop`,
# would start the copy before the DSP had decoded anything).
LINK_OFFS, LINK_OFFS_OLD, LINK_OFFS_NEW = 0x0934388c, 0x7634, 0x763c          # add #52,r6 -> add #60,r6
# the MK2 pattern the patch relies on: (address, halfword)
LINK_OFFS_PAT = ((0x0934387e, 0xe600 | LINK_IMM_MK2), (0x09343886, 0x4608), (0x09343888, 0x0617), (LINK_OFFS, LINK_OFFS_OLD))
LINK_OFFS_WORD = 0x158                             # MK2 +0x158 (700 +0x130 through routeb's map)
assert LINK_IMM_MK2 * 4 + (LINK_OFFS_OLD & 0xff) == LINK_IMM_700 * 4 + (LINK_OFFS_NEW & 0xff) == LINK_OFFS_WORD
assert LINK_OFFS_OLD & 0xff00 == LINK_OFFS_NEW & 0xff00 == 0x7600   # add #imm,r6 both
assert LINK_OFFS_PAT[0][0] in LINK_STRIDE
# the quiet give-up after the accessor (0x093439be): `mov #3,r0; shll8 r0` - the MK2's own, left as it is (verify_transplant
# checks it byte for byte)
INSTD_GIVEUP, INSTD_GIVEUP_MK2 = 0x093439e0, (0xe003, 0x4018)
# The LINK start of an instant double / a sync-on
# load of the master's track.  After the wait above, the sync-master loop 0x09343d1c..0x09343e44 of FUN_093430c0 reads
# the master's beat N from the LINK player table (+0xa0, 1-based as in the status packet), takes `mov r10,r12; add #1,r12`
# (0x09343d3e / 0x09343d40) as the grid index (0-based: entry k = beat k + 1; the converted grid is the 700's entry for
# entry), seeks there (entry 20 x r12 + 0x1c -> FUN_0934c57e -> ms x 3 / 20 -> FUN_09332db8, the last entry when r12 >=
# the count; usually a no-op: the request record's first seek 0x09343774 went to the same beat), stores N in the slot
# r15+0xc8 and waits (0x09343f32..0x09343f88, 2-tick sleeps, bound = one beat in ms iterations) until the table beat is
# no longer N, then starts (0x09343fa0).  So the copy parks on beat N + 2 and the start command comes as the master
# crosses beat N + 1.  The stock MK2 parks there too but its own DSP does not move until the master reaches the park
# point; the 700 DSP under route B
# plays from the park point at once, so the copy runs exactly one beat ahead (bar boxes one apart).
# A first fix (`add #1` -> `add #0,r12`) is not taken: it aligns when the seek ends
# before the master's next beat, but is one beat BEHIND when the master crosses that beat during the seek (the loop then
# reads N + 1 and the seek's forward-after-backward guard answers 'done' without moving).
# Fix (the MK2's net result, race free): the loop and its target stay the MK2's; the start wait starts when the table
# beat is past N + 1 (= the master has reached the park beat N + 2): 0x09343f3a..0x09343f48
#   mov r2,r0 / cmp/eq #-1,r0 / bt 0x09343fa0 / mov #-0x38,r0 / extu.b r0,r0 / mov.l @(r0,r15),r6 / cmp/eq r2,r6 / bf 0x09343f8c
# ->add #-0x3c,r0 (0x104 -> 0xc8) / mov.l @(r0,r15),r6 / add #1,r6 / mov r2,r0 / cmp/eq #-1,r0 / bt 0x09343fa0 /
#   cmp/hi r6,r2 / bt 0x09343f8c
# and the wait bound 0x09343f18 `shlr r2` -> nop (2 beats in ms iterations: the wait lasts up to ~2 beats).  Same
# exits as the MK2: no master beat (-1) at once, the 10-tick sleep then the start, the bound, the sync master changing.
# Differences, both corner cases: a table beat that goes BACK (the master jumps / loops during the wait) no longer starts
# the copy (the MK2 starts at any change) - it waits for the park beat or the bound; with no beat in the slot (-1) a table
# beat 0 waits for beat 1 (the MK2 starts).  No DSP, RAM or layout change.  MK2CORE_IDSTART=0: the MK2's wait and bound.
# DEFAULT 0: the cause of the start ahead is the stale getter, HOLDSYNC_FN above: with it the deck's sync callback holds
# the copy like the stock MK2, and this patch would add a second beat of wait: one beat behind.  The knob is kept for
# research.
IDSTART = 0x09343f3a                                                            # the start wait's compare
IDSTART_OLD = (0x6023, 0x88ff, 0x892f, 0xe0c8, 0x600c, 0x06fe, 0x3620, 0x8b20)
IDSTART_NEW = (0x70c4, 0x06fe, 0x7601, 0x6023, 0x88ff, 0x892c, 0x3266, 0x8920)
IDSTART_BOUND, IDSTART_BOUND_OLD, IDSTART_BOUND_NEW = 0x09343f18, 0x4201, 0x0009  # shlr r2 -> nop
# the MK2 pattern the patch relies on: the loop's mov r10,r12 / add #1,r12 and the slot store (unchanged), the bound
# store, the table pointer load (r0 = 0x104), the timeout count, the 10-tick sleep path and the start
IDSTART_PAT = ((0x09343d3e, 0x6ca3), (0x09343d40, 0x7c01), (0x09343e54, 0x0fa6), (0x09343f1e, 0x2422),
               (0x09343f32, 0xe041), (0x09343f34, 0x4008), (0x09343f36, 0x01fe), (0x09343f38, 0x6212),
               (0x09343f4a, 0xe0f8), (0x09343f4c, 0x7d01), (0x09343f8c, 0xd56b), (0x09343f8e, 0x450b),
               (0x09343f90, 0xe40a), (0x09343f96, 0xa003), (0x09343fa0, 0xe003))
assert len(IDSTART_OLD) == len(IDSTART_NEW) == 8
IDSTART_ENV = os.environ.get('MK2CORE_IDSTART', '0')   # default 0: the MK2's wait (HOLDSYNC holds the copy)
assert IDSTART_ENV in ('0', '1'), 'MK2CORE_IDSTART: 0 or 1'
IDSTART_ON = IDSTART_ENV == '1'
# The deck's sync phase shift.  The 700 deck runs the beat sync itself (FUN_08d41db8, fed by the beat packets via
# 0x0b6c3f10); after a sync-on load / instant double its state-4 branch 0x08d42376..0x08d423c4 loads the DJcont context
# from the pool word DESC_POOL, takes the request descriptor *(ctx + 0x20) (`mov.l @(32,r7),r5` at 0x08d4237c) and
# writes the phase-shift command into it: +0x44 the direction, +0x48 / +0x4c through the helper 0x08c1f6c2 (-> MK2
# 0x0934b77e), +0x40 = 8 last.  On the stock 700 and on the MK2 that is the engine's live descriptor: the engine runs
# command 8 and its callback 0x08d42d32 sets the follow state 7 (phase loop on).  Under route B the 700 ctx +0x20 is
# mirror_sync's 700-layout shadow (SHADOW_CTX2, copied core -> deck only): the command would be overwritten at the next
# sync and lost, the follow state would stay 6 and the phase loop would never run (the copy drifts, never locks).  So
# the pool word = the MK2 ctx, as on the XDJ-1000MK2, whose twin pool word MK2_DESC_POOL (users 0x0948ffae r6 /
# 0x0948ffde r7 / 0x094900a8 r4, the same code) holds its own context.  The other two users pass it to the API shims of
# 0x08bf0906 (r6) and 0x08bf1146 (r4), which replace the 700 ctx by the MK2 one anyway (compare-and-replace: the MK2 ctx
# passes through, mirror_sync still runs first).  The descriptor's +0x00..+0x87 are the same layout in both
# (mirror_sync's md_cp), so +0x40..+0x4c need no translation.  No DSP, RAM or layout change.  MK2CORE_DESCFIX=0: the
# word stays the 700 ctx (research only).
DESC_POOL, MK2_DESC_POOL = 0x08d4250c, 0x0949017c
DESC_USERS = {0x08d42346: 6, 0x08d42376: 7, 0x08d42440: 4}      # every pc-relative load of DESC_POOL -> its register
MK2_DESC_USERS = {0x0948ffae: 6, 0x0948ffde: 7, 0x094900a8: 4}  # the MK2 twin's
DESC_LOAD = (0x08d4237c, 0x5578)                                # mov.l @(32,r7),r5: the descriptor
DESC_CALLS = {0x08d42346: (0x08d42508, 0x08bf0906), 0x08d42440: (0x08d42538, 0x08bf1146)}   # user: (jsr pool word, API)
DESC_HELPER = (0x08d42524, 0x08c1f6c2)                          # the helper's pool word (an API shim too) and its API
DESCFIX_ENV = os.environ.get('MK2CORE_DESCFIX', '1')
assert DESCFIX_ENV in ('0', '1'), 'MK2CORE_DESCFIX: 0 or 1'
DESCFIX_ON = DESCFIX_ENV == '1'
# An unplayable NEXT list track = no next track.  The forward walk of the fill job FUN_0932599a (GETTRACK pos + 1 at
# 0x09326006, MK2CORE_FWDWALK) pre-opens the next list track in the SAME stream context as the track being played /
# loaded (the buffer runs on across the file end).  With a hot cue preloaded in a track's last second it does so during
# the LOAD.  If that open fails (route B's cpudec refuses an ALAC .m4a, src/cpudec mp4_alac; also a FLAC in a PCM-only
# build, a 24-bit file with no slot) the MK2's branch at 0x09326070 marks the stream (+0x34 = -0x12, an error code at
# +0x3a) and the load fails (E-8302 3620; the stock 700 does the same, the MK2 plays ALAC).  NB_FILL: that branch -> the
# walk's own no-next-track path 0x09326d5c (+0x34 = 1 or the pending +0x9c, FUN_0932ab60, the same join 0x09326d7c), i.e.
# the end of the list: the play stops at the track end.  NB_SKIP: the same for the directional job FUN_09328680's
# forward no-file skip (its own track -0x16, GETTRACK pos + 1 at 0x0932909a, open failed: bra 0x093296b4 -> its
# no-track path 0x09329752).  Both targets use only the walk's context register, the FPSCR mask register and the same
# stack frame.  The job's own track (a direct load) keeps its error.  MK2CORE_NBNONE=0: the MK2's branches (research).
NB_FILL = (0x09326070, 0x6583, 0x09326d5c)          # (branch site, the MK2's halfword there, the no-next-track path)
NB_SKIP = (0x0932910a, 0xa2d3, 0x09329752)
NB_FIRST = 0xe09c                                   # both targets start mov #-100,r0 (+0x9c)
NBNONE_ENV = os.environ.get('MK2CORE_NBNONE', '1')
assert NBNONE_ENV in ('0', '1'), 'MK2CORE_NBNONE: 0 or 1'
NBNONE_ON = NBNONE_ENV == '1'


# Deck / link context fields the copied code reaches as base + offset.  The context's base literal (MK2 0x0c7a30fc ->
# the 700's 0x0a8bcdfc, manual.MANUAL_GLOB) is relocated, an offset built in r0 (`mov #h,r0 ; shll8 r0 ; add #l,r0`)
# is not, and from ~0x1400 on the two layouts differ.  deckoffs.py finds every such site (verify_transplant's census:
# four with the context's base and an offset >= 0x1400, all here); each one's 700 twin is the same instruction
# sequence with the 700's offset, so only the `add #l,r0` immediate changes:
#   0x093131d6  the core tick's event 3 (the DB confirmed a GRID edit): reads the confirmed grid offset, MK2 +0x162c =
#               700 +0x1640 (twin FUN_08bebbe6 0x08bebe46).  With the MK2 offset it read 700 +0x162c (0) and every
#               GRID edit snapped back to 0 at the DB's confirmation, and the save then wrote 0.
#   0x09343194  the load function FUN_093430c0 clears the deck's grid word, MK2 +0x187c = 700 +0x1854 (twin 0x08c1738a;
#   0x0933c054  the same in its sibling FUN_0933bf46, twin 0x08c104bc); the MK2 offset wrote 0 into the object
#               after the context (0x0a8be660 + 0x18).  The literal 0x0c7a4978 (+0x187c) already maps to 0x0a8be650.
#   0x0931276e  the core tick reads a halfword set by the deck's setter MK2 0x0943deec (writes 0x0c7a45b4 = +0x14b8) =
#               700 0x08cf3cd0 (byte for byte the same, writes 0x0a8be340 = +0x1544): 700 +0x1544 (twin 0x08beb3fa).
#               The copied core calls the 700 setter (mapped), so with the MK2 offset it read a field nobody writes.
# {site: (MK2 halfword, 700 halfword, MK2 pattern ((address, halfword), ...), MK2 base literal pool word,
#         700 twin site, 700 twin base literal pool word, 700 twin pattern)}
DECK_FIX = {
    0x093131d6: (0x702c, 0x7040, ((0x093131c8, 0xd895), (0x093131cc, 0xe016), (0x093131d2, 0x4018), (0x093131de, 0x018d)),
                 0x09313420, 0x08bebe46, 0x08bec07c,
                 ((0x08bebe38, 0xd690), (0x08bebe3c, 0xe016), (0x08bebe42, 0x4018), (0x08bebe4e, 0x076d))),
    0x09343194: (0x707c, 0x7054, ((0x0934318c, 0xd249), (0x09343190, 0xe018), (0x09343192, 0x4018), (0x09343198, 0x02c6)),
                 0x093432b4, 0x08c1738a, 0x08c174b4,
                 ((0x08c17382, 0xd24c), (0x08c17386, 0xe018), (0x08c17388, 0x4018), (0x08c1738e, 0x02c6))),
    0x0933c054: (0x707c, 0x7054, ((0x0933c02c, 0xd142), (0x0933c050, 0xe018), (0x0933c052, 0x4018), (0x0933c058, 0x0156)),
                 0x0933c138, 0x08c104bc, 0x08c10544,
                 ((0x08c104a2, 0xd128), (0x08c104b8, 0xe018), (0x08c104ba, 0x4018), (0x08c104c2, 0x0156))),
    0x0931276e: (0x70b8, 0x7044, ((0x09312766, 0xd246), (0x09312768, 0xe015), (0x0931276a, 0x4018), (0x0931276c, 0xe7ff),
                                  (0x09312770, 0x062d)),
                 0x09312880, 0x08beb3fa, 0x08beb53c,
                 ((0x08beb3f2, 0xd252), (0x08beb3f4, 0xe015), (0x08beb3f6, 0x4018), (0x08beb3f8, 0xe6ff), (0x08beb3fc, 0x022d))),
}
DECK_MK2, DECK_700 = 0x0c7a30fc, 0x0a8bcdfc
# the +0x14b8 / +0x1544 setter twins (above): MK2 / 700 entry, the pool word of the field's address, its value
DECK_SETTER = ((0x0943deec, 0x0943e148, 0x0c7a45b4), (0x08cf3cd0, 0x08cf3dc0, 0x0a8be340))
DECK_SETTER_LEN = 0x34                             # the setter's code (both: rts + slot at +0x30)
# The converted grid's offset (FUN_0932af52 0x0932b06e..0x0932b070: analysis +0x110 = grid +0x14 as `extu.w`): the
# GRID offset is a signed 16-bit ms value (the .DAT's PQTZ header), so -100 read as 65436 until the next core tick
# recomputed it.  exts.w (the stock 700 copies the DB record's signed word, FUN_08c009f0).
GRID_REC_OFF, GRID_HDR_OFF = 0x88, 0x14             # the 700 DB record's GRID offset word, the MK2 grid header's halfword
GRID_SIGN = (0x0932b070, 0x690d, 0x690f, (0x0932b06e, 0x859a))   # extu.w r0,r9 -> exts.w r0,r9 (after mov.w @(20,r9),r0)


def bra16(site, target):
    """SH-4 bra site -> target (12-bit displacement in halfwords from site + 4)"""
    d = (target - (site + 4)) // 2
    assert (target - site) % 2 == 0 and -0x800 <= d < 0x800, 'bra %#x -> %#x out of range' % (site, target)
    return 0xa000 | (d & 0xfff)
# GETTRACK by list position, MK2 FUN_0932b76a: the DbComm's 6 callers (the previous / next list track walk that the MK2
# runs at every load to pre-open the previous track for its backward buffer fill across a track start,
# resolve-id-by-position, the unplayable-track (-0x16) neighbour skip).  Its request 0x3fe is the MK2's GETTRACK; on the
# 700 DB server 0x3fe is the CD "first song" request (FUN_08b8593c), which always answers id -1 on a player without a
# disc, after a DbCli round trip with no real timeout and with two early returns (-0x18 / -16) that leave the caller's
# id slot stale.  GT_STUB (MK2CORE_FWDWALK=0; as the shim label gt_none for the backward callers with BACKWALK=0)
# writes exactly that answer (param_4 = bytes 00 01 02 00, param_4 + 4 = -1), returns 0 (no caller uses r0), no
# request: the MK2's own "no neighbour" path (LAB_09328538, as for the first track of a list).  By default the real
# body runs for both walks (MK2CORE_FWDWALK / MK2CORE_BACKWALK below), with the request number translated to the 700's
# 0x3fc.
GT_STUB = 0x0932b76a
GT_OLD = (0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x7ffc, 0xd12b, 0x6c73)
GT_NEW = (0xe102, 0x4118, 0x7101, 0x4118,   # mov #2,r1; shll8 r1; add #1,r1; shll8 r1 -> 0x00020100
          0x2712, 0xe1ff, 0x1711,           # mov.l r1,@r7; mov #-1,r1; mov.l r1,@(4,r7)
          0x000b, 0xe000)                   # rts; mov #0,r0
# CONTINUE auto-advance: the MidManager state-2 case (MK2 0x093321f4) asks for the list's next track with
# FUN_0932ad0c; the MK2's GETTRACK is 0x3fe, the 700 server's is 0x3fc (its 0x3fe = CD 'first song', id -1).  The rest
# of the 0x70-byte message = the stock 700 builder 0x08c0082c (verify_transplant, interpreter).  With GT_STUB the case,
# pool 0x093323b8, is the builder's only live caller; with MK2CORE_FWDWALK GETTRACK's own bsr is live too, the same
# request.  The engine's own auto-advance flow stays the MK2's; only the request number (here) and the list context it
# writes (manual.py MANUAL_GLOB 0x0c7a4934 / 0x0c7a493c) are translated to the 700's.
GT_REQ, GT_REQ_OLD, GT_REQ_NEW = 0x0932ad9c, 0x71fe, 0x71fc      # add #-2,r1 -> add #-4,r1 (msg+8 = 0x400-4)
AA_BUILDER, AA_CALLERS, AA_GT_BSR = 0x0932ad0c, (0x093323b8,), 0x0932b7ae   # the case's literal; the bsr = GETTRACK's own
# MK2CORE_FWDWALK=1 (default): GETTRACK by position keeps the MK2's body (request 0x3fc through the builder above; on
# the interpreter = the stock 700 twin 0x08c011be).  The DSP reports a forward end (status &2: CONTINUE + MEMORY's
# advance, SINGLE's stop) only when the frame after the track's last one carries another file serial = the next list
# track pre-decoded by this walk.  CONTINUE with AUTO CUE off / at a dB level then plays seamlessly into it, as on the
# stock 700.
# Its six callers, by the pool word of their `mov.l @(d,pc),r3 ; jsr @r3` (each word read by that one load only):
GT_CALLERS = {0x09325b6e: 0x09325c00,   # fill job FUN_0932599a, start: id of the job's own position +0xcc (+0xd4 == -1)
              0x09326006: 0x093261ec,   # fill job: forward walk, position + 1 (the next list track)
              0x093276f6: 0x093278f8,   # fill job: backward walk, position - 1
              0x09328852: 0x09328a4c,   # directional job FUN_09328680, start: the same resolve
              0x09328b46: 0x09328cb4,   # directional job, its track has no file (-0x16), backward: position - 1
              0x0932909a: 0x09329300}   # directional job, no file, forward: position + 1
# MK2CORE_BACKWALK=1 (default): the two backward (pos-1) callers stay on the real GETTRACK too, as on the MK2 and the
# stock 700 (all 6 of its twin 0x08c011be's callers live): when the backward fill reaches the current file's start (reply
# 1 -> job +0x98) at list position >= 2 (both callers test it first: position 0 / 1 = no track, no request), the
# previous list track is asked for (0x3fc, position - 1), opened and its tail pre-decoded behind it under serial - 1
# (1 wraps to 0xff, the stock's own FUN_08bfbafa code); the DSP then reports the reverse start (status &4: SINGLE's state
# 3 stop at 0:00) and in CONTINUE reverse plays on into the previous track (as on the stock 700, also with AUTO CUE
# MEMORY, whose advance via ctx+0x14f7 needs the forward direction), the engine switching to its record by the serial as
# for a forward crossing.  MK2CORE_BACKWALK=0: the backward callers on the 'no track' answer (GT_NEW as the shim label
# gt_none).  MK2CORE_FWDWALK=0: GT_NEW over the function itself, every caller inert (MK2CORE_BACKWALK has nothing left to
# enable and may not be set to 1 with it).  The Combined make.sh turns both off for the dsp variant (no CPU FLAC decoder:
# a FLAC neighbour would reach the port8 DSP raw as the MK2-only request type 5).
GT_BACK = (0x093276f6, 0x09328b46)
FWD_ENV = os.environ.get('MK2CORE_FWDWALK', '1')
assert FWD_ENV in ('0', '1'), 'MK2CORE_FWDWALK: 0 or 1'
FWD_ON = FWD_ENV == '1'
BACK_ENV = os.environ.get('MK2CORE_BACKWALK', '1' if FWD_ON else '0')
assert BACK_ENV in ('0', '1'), 'MK2CORE_BACKWALK: 0 or 1'
assert FWD_ON or BACK_ENV == '0', 'MK2CORE_BACKWALK=1 needs MK2CORE_FWDWALK=1 (FWDWALK=0 stubs GETTRACK itself)'
BACK_ON = BACK_ENV == '1'
GT_INERT = () if BACK_ON or not FWD_ON else GT_BACK     # the callers repointed to gt_none (none: no gt_none in the image)
# The 'any list flag set' scan in MK2 0x09312f76 (= the 700's 0x08bebbe6,
# 0x08bebcc2..0x08bebd2c): the deck's own record (manual.py MANUAL_GLOB 0x0c7a46ec -> 0x0a8be400) and then 5 x 48 bytes
# of player slots from 0x0c7a4614 (the MK2's 9 x 24 + the deck record's first 24 again). The 700 walks 2 x 48 from
# 0x0a8be3a0 (its 4 slots) after record 0. Here: the walk's pool word -> 0x0a8be3a0 and its count mov #5,r4 -> mov #2,r4,
# so the scan ORs exactly the 700's flags (records 0..2, verify_transplant on the interpreter) instead of the deck record
# + the private zeroed slots (+ 24 bytes past them). The load handler's own slot reads stay on the private copy.
LIST_SCAN_POOL, LIST_SCAN_CNT, LIST_SCAN_OLD, LIST_SCAN_NEW = 0x09313114, 0x09313088, 0xe405, 0xe402
LIST_SLOTS_MK2, LIST_SLOTS_700 = 0x0c7a4614, 0x0a8be3a0
# MK2CORE_INSTD=0 keeps both halves stock (the stride and the wait loop's offset; the engine then starts an instant double
# wrong: the end on the player).  The knob covers LINK_STRIDE + LINK_OFFS; there is no give-up bypass.
INSTD_ON = os.environ.get('MK2CORE_INSTD', '1') == '1'
# hot cue carry-over (the XDJ-1000MK2's, HOT CUE AUTO LOAD off: the pads keep their cues at a load, a
# press of one holding another track's cue switches the engine to it; pre8.py carry_routines).  MK2CORE_CARRY=0: the
# pads empty at every load (the load / switch guards stay).  It is also off on an input whose 8 hot cues stage still
# draws its own overview markers (ov_markers reads COLTAB, where the carried pads' colours would go: the DSP mod's own
# route B UPD; the Combined build's markers stage switches it off).  Combined builds stage 2 with HC4_OVERVIEW=0, so
# there is no ov_markers at all: its syms say HC4_OVERVIEW 0 and carry-over stays on; a missing key without
# HC4_OVERVIEW 0 stops the build instead of guessing.
# MK2CORE_CARRYFLAC=1: FLAC tracks' cues are carried too (default 0: dropped at the load - cpudec's file slots).
CARRY_ENV = os.environ.get('MK2CORE_CARRY', '1')
CARRYFLAC_ENV = os.environ.get('MK2CORE_CARRYFLAC', '0')
assert CARRY_ENV in ('0', '1') and CARRYFLAC_ENV in ('0', '1'), 'MK2CORE_CARRY / MK2CORE_CARRYFLAC: 0 or 1'
# the shim / stub area (pre8, own8, msg_copy, the API shims ...): 0x4000 holds own8's 8 keys and the P8 processor /
# record task routines
SHIM_SIZE = 0x4000
LINK_STRIDE_ON = INSTD_ON
# Owned beat grids (the slot analysis lifetime fix; docs/MK2_TRANSPLANT.md section 5).  On the
# MK2 every GETFILEATTRIBUTE reply brings its own heap grid: the analysis entry owns it (flag -2 at analysis +0x100) and
# the MK2 DJcont's reference count by scan, A_free3 (MK2 0x0932cb2c), frees it through edbfree once no entry of the
# AnaMgr's three pools holds it any more.  Here gc_own (hooked in place of grid_conv) gives every reply its own edbmalloc
# block in the MK2 layout, registered with the 700 grid it came from (GREG); the copied core's frees of that handle go
# to gfree instead of edbfree, which only marks it RELEASED; the sweep (start of gc_own) frees the block and the 700 grid
# (msg+0x7c, which nothing owned or freed before: a leak per reply) once >= 2 mirror_sync passes followed the release,
# no mirror_sync is running and no copy of either pointer is left in GREF.  grid_conv's two buffers stay as the fallback
# (no memory, registry full, a grid it would refuse).
# A_free3's grid word -> gfree_a, which never passes a pointer the registry does not hold on to edbfree; init_shim's
# boot clear leaves BUSY alone; grid_conv's two cache keys are reference words; the header holds the A_free3 miss /
# BUSY skip counters.
GREG_N, GREG_ESZ, GREG_HDR = 32, 0x20, 0x30       # registry entries, entry size, header (BUSY, PASS, statistics)
GS_FREE, GS_CLAIMED, GS_LIVE, GS_RELEASED, GS_FREEING = 0, 1, 2, 3, 4
EDBFREE_MK2, EDBFREE_700 = 0x09382a9a, 0x08c52942  # the MK2's edbfree and the 700 function the transplant maps it to
EDBMALLOC_LIT, EDBMALLOC_700 = 0x0932b3fc, 0x08c5289c   # FUN_0932af52's edbmalloc pool word (the 0x388 preview)
# the copied core's edbfree pool words that can receive a converted grid handle (MK2 addresses; the copies are found
# through the span map): A_free3's grid handle (+0x124 = analysis +0x108) and the two failed-open paths of
# FUN_09329eb0 / FUN_0932a1ac (each frees the entry's table, grid and preview through one pool word: gfree passes
# whatever is not a registered grid on to edbfree).  DB_anal_rx's own frees of the reply's 700 grid (count 0,
# misaligned) and A_free3's table / preview handles stay edbfree.
# A_free3's word (GFREE_A3, the first) gets gfree_a instead: a registered conv -> RELEASED as in
# gfree, anything else -> nothing freed (counted).  With flag -2 only DB_anal_rx's gridfix result reaches that word -
# a registered conv or grid_conv's static buffers (edbfree rejects those anyway) - so a miss can only be a conv the
# sweep already freed or is freeing (a late second A_free3 of it, e.g. an A8_clr / A9_clr / drain preempted between
# clearing the field and its A_free3): passing that on would free the block twice (or the block the heap reused it
# for).  The failed-open words keep gfree: they also free the entry's table / preview, and the grid they free was
# registered by the same open (LIVE, never swept).
GFREE_LITS = (0x0932d040, 0x0932a1fc, 0x0932a4d4)
GFREE_A3 = GFREE_LITS[0]
# where a converted grid (or a pointer into it) or its 700 grid can still be held: the sweep frees neither while one of
# these words points into either block.  MK2 context +0x440 (the grid), +0x3e8 / +0x3ec (beat entry pointers); the
# AnaMgr pools (MK2 init FUN_0934bf5c: pool 7 = the 5-entry ring, pool 8 = 10 slot entries, pool 9 = 9 bank-B copies,
# 0x80c-byte entries, the grid handle at +0x124 - all entries, live or not); the 700 context +0x3a8 / +0x35c / +0x360
# (mirror_sync's grid_back copies); the shadow analysis +0x104; the deck word the core's status publish copies 700
# +0x3a8 to (0x08cf9e88: 0x0a8be614 + 0x3c = deck context 0x0a8bcdfc + 0x1854); the waveform request's grid
# (0x0c0ce408 + 0x14, the Colored Waveforms project's WF_REQ); grid_conv's two cache keys
# (its cache +0 / +0x10: the 700 grid of the fallback buffer, grid_back's way back): only the same 700 grid handed out
# twice (owned once, converted by grid_conv once - not seen from the 700 DB) could put an owned 700 grid there.
GREF_MK2CTX = (0x440, 0x3e8, 0x3ec)
GREF_POOLS = ((0x0b5e4f3c, 5), (0x0b5e7778, 10), (0x0b5ec7f0, 9))
ANA_ESZ, ANA_GRID = 0x80c, 0x124
GREF_OLDCTX = (0x3a8, 0x35c, 0x360)
GREF_DECK, GREF_WF = 0x0a8be650, 0x0c0ce408 + 0x14
# 12 stray aligned words of the app point into 0x08c1e2b6..0x08c211b2 of the dead core area, one of them the live 700
# ISR thunk word 0x08d2e164 = 0x08c1f528: no new RAM at or above this
RAM_STRAY_FLOOR = 0x08c1e2b6
# IRQ0 is the DSP's HINT pin (level low).  The stock IRQ set-up 0x08d2e0dc (from the system init 0x08cb872e) unmasks IRQ0 and registers
# the ISR descriptor 0x080b74dc {.., int 0x30, routine 0x08d2e13e}; that thunk is `mov.l @(0x08d2e164),r2 ; jmp @r2 ; nop`
# and its pool word holds the 700 DspIsr 0x08c1f528, inside the core zeroed below; the copied MK2 MidManager unmasks IRQ0
# again (0x0801fdce..0x0801fe08).  The DSP raises HINT only to post a host message (its post routine 0xc003ac58; the loop
# wrap's code 5 at 0xc0036e4c is the first one after boot), so without an acknowledge the first wrap would jump into
# zeros (fatal exception, EXPEVT 0x180 at SPC 0x08c1f528).  QEMU never delivers IRQ0 from HINT, so it does not show
# there.  hint_ack does the hardware half of both stock DspIsrs (700 0x08c1f528, MK2 0x0934b5ec): HPIC |= 4 (HINT, write
# 1 to clear; the same 32-bit read-modify-write), then reads HPIC back so the write is done before the kernel's rte.  It
# never touches HPIA / HPID (a task may be between its address and data accesses).  The message stays unread in the
# mailbox 0x1183ffe8: the DSP parks every later one (0x1182dee0..) and does not raise HINT again, until the copied 7612
# recovery (below) empties the mailbox: the DSP then posts its pending message again and raises HINT, which hint_ack
# clears.  QEMU stays in the parked state (the next DSPINT kick's HPIC |= 2 clears HINT there).
HINT_THUNK, HINT_LIT, HINT_ISR_700, HINT_DESC, HPIC = 0x08d2e13e, 0x08d2e164, 0x08c1f528, 0x080b74dc, 0xb8000000
HINT_THUNK_OPS = (0xd209, 0x422b, 0x0009)          # mov.l @(0x08d2e164),r2 ; jmp @r2 ; nop
# DSP messages are consumed late: the copied
# InBufMng "7612 recovery" (MK2 0x09327274.., copy 0x08018b34..0x08018b6a) wakes the copied tsk_DJcontDspIsr (MK2
# 0x0931e042) when, in the PCM idle loop, the DSP status word differs from InBuf+0x3c for 2 polls (up to 100 ms each) and
# the mailbox 0x1183ffe8 is not empty: DSP messages are handled late, possibly with a stale code / arg (the DSP keeps one
# pending), and codes 3 / default (no status guard) in practice never.  On hardware hint_ack re-arms HINT, so after the
# recovery empties the mailbox the DSP posts its pending message again - a state QEMU (HINT never delivered to IRQ0)
# never reaches.  Both stock firmwares wake the task at once from their DspIsr (MK2 0x0934b5ec, 700 0x08c1f528).
# MK2CORE_HINTISR (RESEARCH knob, Combined src/check_env.py): 'ack' (default) = hint_ack, the shipped bytes; 'mk2' = the
# IRQ0 pool word -> the copied MK2 DspIsr C(0x0934b5ec) (HPIC |= 4, then a tail-jump to the 700's iwup_tsk 0x08dffecc
# with r4 = the copied task-id word), the XDJ-1000MK2's immediate DSP-message path; hint_ack stays assembled (no shim
# label moves) and is then referenced by nothing.  The MK2 DSP-event handlers then run at once on every DSP message
# (codes 1 / 2 / 5 behind the InBuf+0x3c status guard, codes 3 / default unguarded); not proven safe, so research only.
HINTISR_ENV = os.environ.get('MK2CORE_HINTISR', 'ack')
assert HINTISR_ENV in ('ack', 'mk2'), 'MK2CORE_HINTISR: ack or mk2'
HINTISR_MK2 = HINTISR_ENV == 'mk2'
MK2_DSPISR, MK2_DSPISR_N = 0x0934b5ec, 10           # the MK2 DspIsr: 10 halfwords, then its pool (+0x20 task id, +0x24)
MK2_DSPISR_OPS = (0xe1b8, 0xd507, 0x4118, 0xd207, 0x4128, 0x6012, 0xcb04, 0x2102, 0x422b, 0x6452)
MK2_ISR_TID, ISR_IWUP_700 = 0x0b5e4a94, 0x08dffecc  # its task-id word (MK2 RAM); the 700's iwup_tsk (stock DspIsr's pool)
MK2_TID_INIT = (0x0934c232, 0x0934c310, 0x0934c362)  # the MK2 init's r14 load, its literal (= MK2_ISR_TID), the id store


# The QUANTIZE BEAT VALUE stage (s11, Tweaks build_qbv.py) hooks the 700
# DJcont core's 5 quantize sites (SITES, inside the core zeroed above) into its converter qb_conv; route B replaces that
# core (the MK2 engine takes the divisor from mc_div / L_qv = QV), so on dsp* SITE_TAB, qb_conv and its pool (C_qv / C_ctx
# / C_pos / C_sites / C_convert = the old core's 0x08c1f6c2) can never run: zero-filled here, after asserting the input
# bytes (the 'full' build keeps s11 as it is).  Kept: QV 0x091e4000 and LABEL / VALS / NODE_LIST (..0x091e408c), qb_info
# 0x091e4200.. (the MY SETTINGS rows / packer / LINK, live), and the api_08c1f6c2 shim (live through FUN_08d41db8's
# DESC_HELPER).  Filled before the API rewire, so C_convert is no API word.
QBV_QV = 0x091e4000                               # stage 11's QV (MK2CORE_QV): the page the ranges below sit in
QBV_DEAD = (0x091e408c, 0x091e4200, 'd8158ebe1e05121b')   # SITE_TAB .. C_convert (+ 4), SHA-256[:16] of the input bytes
QBV_SCAN = [(0x091e3000, 0x091e6000)]            # (fw.dead_refs: the code within 4 KB of it)
QBV_SITES = (0x08c0b0f8, 0x08c0e61c, 0x08c0a16c, 0x08c0f01c, 0x08c0f318)   # s11's 5 old-core hook words (zeroed core)
# what lies before SITE_TAB (fw.fall_ins): QBV's own data from the page start (LABEL /
# VALS / NODE_LIST, pinned byte for byte by verify_transplant's QBV check), no code to run off; no reviewed data words
QBV_ENTRY = [(0x091e408c, QBV_QV, 'data')]
QBV_SCAN_DATA = {}


# SR access the assembler has no mnemonic for (the interpreter runs both): stc sr,Rn / ldc Rm,sr
def STC_SR(n):
    return '.word %#06x' % (0x0002 | n << 8)


def LDC_SR(m):
    return '.word %#06x' % (0x400e | m << 8)


def u32(b, a, base):
    return struct.unpack_from('<I', b, a - base)[0]


def p32(b, a, base, v):
    struct.pack_into('<I', b, a - base, v & 0xffffffff)


def keep_mirror(orig, new):
    return (orig & 0xe0000000) | new if orig >= 0x80000000 else new


def main():
    src, dst = sys.argv[1], sys.argv[2]
    out = bytearray(open(src, 'rb').read())
    # chained on the 8-hot-cues app (hc4): its symbols say where its cue model and its LRU press routine are
    hc4 = None
    hs = {}
    hsyms = os.environ.get('MK2CORE_HC4_SYMS') or src + '.syms.json'   # Combined: the 8 hot cue stage's own symbols
    if os.path.exists(hsyms):
        hs = json.load(open(hsyms))
        if 'eng_jump' in hs:
            # the carry-over words (VAR_COHOOK, VAR_FOREIGN, VAR_MODELKEY): an older 8 hot cues build
            # lacks them - its stub never writes the model's key, which pe_jump's load guard needs
            assert 'VAR_COHOOK' in hs and 'VAR_MODELKEY' in hs, ('the 8 hot cues stage predates the carry-over words '
                                                                 '(VAR_COHOOK / VAR_MODELKEY): rebuild it first')
            hc4 = {'mask': hs['VAR_MASK'], 'mstab': hs['MSTAB'], 'eng_jump': hs['eng_jump'],
                   'reclet': hs['VAR_RECLET'], 'lru_victim': hs['lru_victim'],
                   'loopmask': hs['VAR_LOOPMASK'], 'linkext': hs['LINKEXT'],
                   'eng_hook': hs.get('eng_hook'), 'reg_ack_wrapper': hs.get('reg_ack_wrapper'),
                   # carry-over: pre8 co_* / pe_jump, own8 o8_keyon
                   'cohook': hs['VAR_COHOOK'], 'foreign': hs['VAR_FOREIGN'], 'modelkey': hs['VAR_MODELKEY'],
                   'loaded': hs['VAR_LOADED'], 'callmode': hs['VAR_CALLMODE'], 'delmode': hs['VAR_DELMODE'],
                   'rebuilt': hs['VAR_REBUILT'], 'extra': hs['VAR_EXTRA'], 'recpend': hs['VAR_RECPEND'],
                   # pre8 pj_call: no CALL while a carried pad's press waits in press_pump
                   'presspend': hs['VAR_PRESSPEND'],
                   'blink': hs['VAR_BLINK'], 'ccache': hs.get('COLOR_CACHE', 0), 'ov_markers': hs.get('ov_markers'), 'ov_on': hs.get('HC4_OVERVIEW', 1)}
    PRE8 = hc4 is not None
    # every hot cue its own deck slot (own8.py, the MK2's deck) whenever chained on hc4
    OWN8 = PRE8
    assert not SLOT9_ON or OWN8, 'MK2CORE_SLOT9 needs own8 (mra 9 records, 9-slot deck tables)'
    assert not LIST8_ON or OWN8, 'MK2CORE_LIST8 needs own8 (mra 9 records, the 8-slot kind table, the 8-slot getters)'
    # QUANTIZE BEAT VALUE (Tweaks stage, chained): its word v (0 = 1 beat .. 3 = 1/8, the MK2's encoding) -> the MK2's
    # beat divisor 1 << v in +0x62 / +0x60 (MK2 0x09479a8a); without it the divisor is 1 (the 700's only value)
    QV = int(os.environ.get('MK2CORE_QV', '0'), 16) or None
    # the gated hot cues: MK2CORE_BJR_SYMS = the Beat Jump stage 3b's symbols (the Combined
    # build); built with BJR_GATE=1 they carry the GATE words -> own8's gate (o8_garm / o8_gstep / g_playA / B)
    gate = None
    bjr = os.environ.get('MK2CORE_BJR_SYMS')
    if bjr:
        _bjr = json.load(open(bjr))
        if _bjr.get('GATE'):
            gate = {k: _bjr[k] for k in ('VAR_GATE', 'GATE_ENG', 'G_STATE', 'G_SLOT')}
    assert gate is None or OWN8, 'the gated hot cues need own8 (its key step)'
    stock7 = FW('700')
    f7 = stock7
    fm = FW('mk2')
    report = []
    R = lambda *a: report.append(' '.join(str(x) for x in a))

    tr, words = inventory.build(fm)
    emap, how, gmap, ghow = mapping.build(f7, fm, words)
    # 700 deck callbacks the MK2 core calls that read the old context: the mirror must be fresh first (sync_XXXX)
    for e, t in list(emap.items()):
        if t in SYNC_BEFORE:
            emap[e] = 'sync_%08x' % t
    assert not any(t == LDSYNC_FN for t in emap.values()), 'F1: a copied word targets FUN_08d3a0ec (sync it there)'
    opn = [hex(e) for e, v in emap.items() if v is None] + [hex(g) for g, v in gmap.items() if v is None]
    assert not opn, 'open mappings: %s' % opn

    # ------------------------------------------------------------------ layout
    # compact: the copied code, the shims and the rodata go into the 700's own DSP program area, the RAM block
    # into the 700's own DJcont core area (both dead once rewired, verify_transplant.py; zeroed first) and the second
    # beat-grid buffer after the rodata; only the MK2 DSP program goes after the input image.  The startup code reads
    # it once (uploader 0x08c3777c, called only from 0x08000804) before anything else runs, so RAM that other stages use
    # above the image after boot may overlap it (MK2CORE_DSP: its address).  Nothing else goes after the input image (RAM
    # there would overlap BUF2EX, the LINK buffer and MYLIST in Combined).  'layout' stays in the symbols: failsafe.py and
    # cpudec read it.
    end = B + len(out)
    lo7, hi7 = f7.core
    LAYOUT = 'compact'
    GRID_MAX = 4096
    GRID_SZ = 0x1c + GRID_MAX * 20 + 16
    assert GRID_SZ % 4 == 0                        # grid_conv clears the buffer word by word up to GRID_SZ
    for lo, hi in ((lo7, hi7), DSP700):
        out[lo - B:hi - B] = bytes(hi - lo)
    R('zeroed the dead 700 DJcont core %#x-%#x and the 700 DSP program %#x-%#x' % ((lo7, hi7) + DSP700))
    # QBV's dead converter (see QBV_DEAD)
    qbv_dead = []
    if QV:
        import hashlib
        qlo, qhi, qh = QBV_DEAD
        assert QV == QBV_QV, 'T5-16: MK2CORE_QV %#x is not the reviewed QBV page %#x: review QBV_DEAD' % (QV, QBV_QV)
        got = hashlib.sha256(bytes(out[qlo - B:qhi - B])).hexdigest()[:16]
        assert got == qh, 'T5-16: QBV bytes %#x..%#x changed (sha %s, reviewed %s): review QBV_DEAD' % (qlo, qhi, got, qh)
        assert not any(u32(out, a, B) for a in QBV_SITES), 'T5-16: a QBV site word in the old core is not zero'
        out[qlo - B:qhi - B] = bytes(qhi - qlo)
        qbv_dead = [(qlo, qhi)]
        R('T5-16: QBV\'s dead converter (SITE_TAB, qb_conv, C_qv .. C_convert) %#x..%#x zero-filled (%d B; its 5 hook words in '
          'the old core zeroed with it); QV %#x, VALS / NODE_LIST and qb_info.. kept' % (qlo, qhi, qhi - qlo, QV))
    code_base, code_end = DSP700
    ram_base, ram_end = (lo7 + 15) & ~15, hi7

    spans = {}
    cur = code_base
    for lo, hi in COPY:
        nlo = ((cur + 15) & ~15) + (lo & 15)
        spans[(lo, hi)] = nlo
        cur = nlo + (hi - lo)
    def C(a):
        for (lo, hi), nlo in spans.items():
            if lo <= a < hi:
                return nlo + (a - lo)
        return None
    # single functions with rebuilt pools
    singles = {}
    for e, n in SINGLE.items():
        cur = (cur + 3) & ~3
        singles[e] = cur
        cur += n + 2 + 4 * 8           # code (+ alignment) + up to 8 pool words
    # shims / stubs area
    cur = (cur + 15) & ~15
    shim_base = cur
    cur += SHIM_SIZE
    # rodata
    rod_base = (cur + 15) & ~15

    # ------------------------------------------------------------------ rodata objects
    allrefs = set()
    for e in fm.fn:
        for pc, pa, sz, v in fm.fn[e]['l']:
            if sz == 4 and fm.in_image(phys(v)):
                allrefs.add(phys(v))
    allrefs = sorted(allrefs)
    import bisect
    def objend(a, cap=0x2000):
        i = bisect.bisect_right(allrefs, a)
        n = allrefs[i] if i < len(allrefs) else a + cap
        return min(n, a + cap)
    # MK2 initialized data (.data, inventory class 'mdata'): each object the copied code uses (it reaches up to the next
    # address any MK2 code refers to, at most 0x400) gets an initialized copy after the rodata; the rodata its initial
    # pointers lead to is copied too
    mlo, mhi, mrom = fm.data
    mrefs = sorted({phys(v) for e in fm.fn for pc, pa, sz, v in fm.fn[e]['l'] if sz == 4 and mlo <= phys(v) < mhi})
    def mobjend(a, cap=0x400):
        i = bisect.bisect_right(mrefs, a)
        n = mrefs[i] if i < len(mrefs) else a + cap
        return min(n, a + cap, mhi)
    mblocks = []
    for a in sorted({w['a'] for w in words if w['cls'] == 'mdata'}):
        if mblocks and a < mblocks[-1][1]:
            continue
        mblocks.append([a, mobjend(a)])
    mptr_ro = set()
    for lo, hi in mblocks:
        for a in range((lo + 3) & ~3, hi - 3, 4):
            c, aa = inventory.classify(fm, fm.data_init(a))
            if c == 'rodata':
                mptr_ro.add(aa)
    want = sorted({w['a'] for w in words if w['cls'] == 'rodata'} | mptr_ro)
    blocks = [(0x080966e0, 0x08097500)]          # the DJcont strings and OS object tables (one block)
    for a in want:
        if any(lo <= a < hi for lo, hi in blocks):
            continue
        blocks.append((a, a + ROD_FLAC_LEN[a] if FLACV and a in ROD_FLAC_LEN else objend(a)))
    # merge overlapping / touching
    blocks.sort()
    mb = []
    for lo, hi in blocks:
        if mb and lo <= mb[-1][1]:
            mb[-1][1] = max(mb[-1][1], hi)
        else:
            mb.append([lo, hi])
    rod = {}
    def place_rod(at, blocks):
        for lo, hi in blocks:
            nlo = ((at + 15) & ~15) + (lo & 15)
            rod[(lo, hi)] = nlo
            at = nlo + (hi - lo)
        return at
    cur = place_rod(rod_base, mb)
    def RO(a):
        for (lo, hi), nlo in rod.items():
            if lo <= a < hi:
                return nlo + (a - lo)
        return None
    md = {}
    def place_md(at):
        for lo, hi in mblocks:
            nlo = ((at + 15) & ~15) + (lo & 15)
            md[(lo, hi)] = nlo
            at = nlo + (hi - lo)
        return at
    cur = place_md(cur)
    def MD(a):
        for (lo, hi), nlo in md.items():
            if lo <= a < hi:
                return nlo + (a - lo)
        return None
    if GRIDP:
        # MK2CORE_GRID_POOL: beat-grid buffer 1 in the MP4 area's pool block (init shim: block + MP4_BLK)
        grid_buf1 = 'pool'
        assert cur <= code_end, 'code area overflows: %#x > %#x' % (cur, code_end)
        code_used = cur
    else:
        grid_buf1 = (cur + 15) & ~15
        assert grid_buf1 + GRID_SZ <= code_end, 'code area overflows: %#x > %#x' % (grid_buf1 + GRID_SZ, code_end)
        code_used = grid_buf1 + GRID_SZ
    # (route B, routeb.py, puts the port8 DSP program at this same dsp_base)
    dsp_base = int(os.environ.get('MK2CORE_DSP', '0'), 16) or ((end + 0xffff) & ~0xffff)
    assert dsp_base >= end, 'DSP program %#x inside the input image (ends %#x)' % (dsp_base, end)
    cur = dsp_base + (MK2_DSP[1] - MK2_DSP[0])
    new_end = (cur + 15) & ~15

    # ------------------------------------------------------------------ RAM
    ram = []                                       # (mk2 lo, mk2 hi, new lo)
    rc = ram_base
    for lo, hi in [BSS['mk2']] + [(lo, hi) for lo, hi in manual.PRIVATE_GLOB] + list(manual.PRIVATE_EXTRA):
        rc = (rc + 15) & ~15
        ram.append((lo, hi, rc + (lo & 15)))
        rc += (hi - lo) + 16
    # beat grid conversion (700 16-byte entries -> MK2 20-byte entries): two buffers + a 36-byte cache
    rc = (rc + 15) & ~15
    grid_cache = rc; rc += 48
    tail_shadow = rc; rc += 32                     # the last synced context tail (ctxmap.TAIL)
    grid_buf = [rc, grid_buf1]
    rc = rc + GRID_SZ
    # MK2CORE_GRID_POOL: the word the init shim sets to grid buffer 1 (in the MP4 area's pool block; 16 bytes)
    gpool_w = (rc + 15) & ~15
    if GRIDP:
        rc = gpool_w + 16
    # 8-cue preload state (PRE8, pre8.py)
    p8 = (rc + 15) & ~15
    if PRE8:
        rc = p8 + pre8.SIZE
    ram8 = None
    if OWN8:
        ram8, rc = own8.layout(rc)
    # the MP4 area's pool block address
    mp4_w = (rc + 15) & ~15
    rc = mp4_w + 16
    # the owned-grid registry (GREG_*): header {BUSY, PASS, owned, freed, grid_conv calls, releases, full, no memory,
    # A_free3 misses, BUSY skips, 2 spare}, then GREG_N entries {conv, cend, g700, ent700, m, gsz, state, stamp}; inside
    # the block init_shim clears at boot (all but BUSY: zero in the image, see init_shim)
    greg = (rc + 15) & ~15
    rc = greg + GREG_HDR + GREG_N * GREG_ESZ
    # the hot cue carry-over state (pre8.CO_*): after the registry, inside the block init_shim clears at boot
    co = None
    if PRE8:
        co = (rc + 15) & ~15
        rc = co + pre8.CO_SIZE
    # MK2CORE_SLOT9: the RN9 block (slot9.py: vars, the work area, the staging copy T9'): the
    # last entry before ram_used_end, so no RAM symbol before it moves; inside the block init_shim clears at boot
    rn9 = None
    if SLOT9_ON:
        rn9, rc = slot9.layout(rc)
    # MK2CORE_LIST8: G (the GUI current-loop record + the 8-entry list) and F (the packed frame
    # copy): after RN9, so no RAM symbol before them moves; inside the block init_shim clears at boot (the init rewrites
    # G before every fill, the builder F before every pass)
    l8 = None
    if LIST8_ON:
        l8, rc = list8.layout(rc)
    # PTN5: the byte the servicer's PNDR bit-5 read-modify-writes use instead of the port
    # (fw.PTN5_POOLS): the last entry, so no RAM symbol before it moves; its value is never acted on
    ptn5 = (rc + 15) & ~15
    rc = ptn5 + 16
    # (MK2CORE_FLAC=1 only) after ptn5, so no RAM symbol of any build moves: the FLAC code's private statics
    # (manual.PRIVATE_FLAC, zeroed by the init clear like the others), then fl_w = {heap break, heap end} (init shim)
    fl_w = None
    if FLACV:
        for lo, hi in manual.PRIVATE_FLAC:
            rc = (rc + 15) & ~15
            ram.append((lo, hi, rc + (lo & 15)))
            rc += (hi - lo) + 16
        fl_w = (rc + 15) & ~15
        rc = fl_w + 16
    ram_used_end = rc
    assert ram_used_end <= ram_end, 'RAM block overflows: %#x > %#x' % (ram_used_end, ram_end)
    assert ram_used_end <= RAM_STRAY_FLOOR, 'RAM block reaches the stray-pointer zone %#x: %#x' % (RAM_STRAY_FLOOR,
                                                                                             ram_used_end)
    flac_tail = None                               # (kept in the symbols; the FLAC build has no rodata tail)
    def RAM(a):
        for lo, hi, nlo in ram:
            if lo <= a < hi:
                return nlo + (a - lo)
        return None

    # grow the image
    if len(out) < new_end - B:
        out += bytes(new_end - B - len(out))

    # ------------------------------------------------------------------ copy code
    for (lo, hi), nlo in spans.items():
        out[nlo - B:nlo - B + (hi - lo)] = fm.d[lo - B:hi - B]
    # pools must stay inside their span, branches too
    def span_of(a):
        for lo, hi in COPY:
            if lo <= a < hi:
                return (lo, hi)
        return None
    bad = []
    for pa, pcs in tr.pool32.items():
        for pc in pcs:
            if span_of(pa) != span_of(pc):
                bad.append(('pool', hex(pc), hex(pa)))
    for pc, kind, t in tr.branches + [(pc, k, t) for pc, k, t in tr.calls if k == 'bsr']:
        if kind in ('jmp',):
            continue
        if span_of(t) != span_of(pc):
            bad.append((kind, hex(pc), hex(t)))
    assert not bad, 'cross-span references: %s' % bad[:20]

    # ------------------------------------------------------------------ stubs, singles, shims (assembled later)
    stubs = {}

    # ------------------------------------------------------------------ relocate the copied literals
    reloc = collections.Counter()
    unresolved = []
    stub_names = set()
    def target(cls, a, v):
        if cls == 'code':
            return keep_mirror(v, C(a))
        if cls == 'rodata':
            n = RO(a)
            assert n is not None, 'rodata %#x not copied' % a
            return keep_mirror(v, n)
        if cls == 'bss':
            return keep_mirror(v, RAM(a))
        if cls == 'mdata':
            n = MD(a)
            assert n is not None, '.data %#x not copied' % a
            return keep_mirror(v, n)
        if cls == 'ext':
            if a in SINGLE:
                return keep_mirror(v, singles[a])
            t = emap[a]
            if isinstance(t, str):
                stub_names.add(t)
                return ('stub', t)
            return keep_mirror(v, t)
        if cls == 'glob':
            t = gmap[a]
            if t == 'private':
                n = RAM(a)
                assert n is not None, 'private static %#x has no RAM' % a
                return keep_mirror(v, n)
            if isinstance(t, str):
                stub_names.add(t)
                return ('stub', t)
            return keep_mirror(v, t)
        return v
    pending = []                                  # (new pool address, stub name)
    for w in words:
        t = target(w['cls'], w['a'], w['v'])
        np = C(w['pool'])
        if isinstance(t, tuple):
            pending.append((np, t[1]))
        else:
            p32(out, np, B, t)
        reloc[w['cls']] += 1
    R('literal words relocated:', dict(reloc))

    # Keep pin PTN5 at the stock 700 level: the six COPY words holding PNDR point at
    # the private byte ptn5.  Checked: they are every COPY word with that address (any mirror), each still the MK2 word,
    # their readers are exactly fw.PTN5_POOLS, and each reader is a byte read-modify-write of bit 5 through its register.
    pn = sorted(a for lo, hi in COPY for a in range((lo + 3) & ~3, hi - 3, 4) if phys(fm.u32(a)) == phys(PNDR))
    assert pn == sorted(PTN5_POOLS), 'PTN5: COPY words holding PNDR %s' % [hex(a) for a in pn]
    rdr = {}
    for lo, hi in COPY:
        for pc in range(lo, hi, 2):
            op = fm.u16(pc)
            if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 in PTN5_POOLS:
                rdr.setdefault((pc & ~3) + 4 + (op & 0xff) * 4, []).append(pc)
    assert {k: tuple(v) for k, v in rdr.items()} == PTN5_POOLS, 'PTN5: readers %s' % rdr
    for pa, rds in PTN5_POOLS.items():
        assert fm.u32(pa) == PNDR and u32(out, C(pa), B) == PNDR, 'PTN5: %#x is not the MK2 PNDR word' % pa
        for r in rds:
            n = (fm.u16(r) >> 8) & 15
            seq = [fm.u16(r + 2 * i) for i in range(1, 12)]
            i = seq.index(0x6000 | n << 4) if (0x6000 | n << 4) in seq else -1          # mov.b @Rn,r0
            j = next((k for k in range(i + 1, len(seq)) if seq[k] in (0xc9df, 0xcb20)), -1) if i >= 0 else -1
            k = (seq.index(0x2000 | n << 8, j + 1) if (0x2000 | n << 8) in seq[j + 1:] else -1) if j >= 0 else -1
            assert i >= 0 and j > i and k > j, 'PTN5: reader %#x is no byte RMW of bit 5 through r%d' % (r, n)
        p32(out, C(pa), B, ptn5)
    R('PTN5: %d PNDR words (%d readers) -> private byte %#x' % (len(PTN5_POOLS), sum(map(len, PTN5_POOLS.values())), ptn5))

    # the MK2 code the stock MK2 never runs (fw.DEAD_RUNS) stays the MK2's bytes; its literal words
    # that no traced code reads (fw.DEAD_LITS) get the relocation the traced words with the same MK2 value got above, so no
    # MK2 address is left in them (otherwise 21 mov.l sites would go through raw MK2 code addresses, the LINK RGB buffer /
    # RAM on the 700, plus C's MK2 .bss word and F's MK2 memcpy).  Here at s20, before any later hook: the runs are
    # untraced and still MK2 byte for byte, each after an unconditional delayed branch.  The relocated values themselves
    # are checked where a mistake could show: verify_transplant (this stage's output) and reloc_scan.mk2_residue (the
    # final app).
    # 31 runs / 56 literals.  A literal with no traced twin gets a deterministic, checked value:
    # ext -> fw.DEAD_EXT (the mapping.Matcher exact twin), bss -> RAM(), mdata -> MD() of an already copied object.  The 3
    # with no 700 equivalent stay the MK2's (fw.DEAD_PINS); the build stops if one of them ever becomes relocatable.
    tbl = set()
    for ta, ts in tr.tables.values():
        tbl.update(range(ta, ta + 2 * len(ts)))
    traced = tr.code | set(tr.pool32) | {p + 2 for p in tr.pool32} | set(tr.pool16) | \
        set(tr.mova.values()) | tbl
    dead_rd = {}
    for dlo, dhi, gd, nm in DEAD_RUNS:
        n0 = C(dlo)
        assert n0 is not None and C(dhi - 2) == n0 + (dhi - 2 - dlo) and C(gd) == n0 - (dlo - gd), \
            'T5-1 run %s %#x..%#x (guard %#x) not in one span' % (nm, dlo, dhi, gd)
        assert not set(range(dlo, dhi, 2)) & traced, 'T5-1 run %s %#x..%#x holds traced bytes' % (nm, dlo, dhi)
        assert bytes(out[n0 - B:n0 - B + (dhi - dlo)]) == fm.d[dlo - B:dhi - B], 'T5-1 run %s changed before s20 hooks' % nm
        assert uncond_delayed(fm.u16(gd)), 'T5-1 run %s: guard %#x is %04x, no rts / bra' % (nm, gd, fm.u16(gd))
        assert not set(range(gd + 4, dlo, 2)) & tr.code, 'T5-1 run %s: traced code between guard and run' % nm
        for dpc in range(dlo, dhi, 2):
            dop = fm.u16(dpc)
            if dop >> 12 == 0xd:
                dead_rd.setdefault((dpc & ~3) + 4 + (dop & 0xff) * 4, []).append(dpc)
    dead_lit = {}
    xm = mapping.Matcher(f7, fm)                 # the exact-twin table DEAD_EXT is checked against
    for dpa in DEAD_LITS:
        assert dpa not in tr.pool32 and dpa in dead_rd, 'T5-1 literal %#x: a traced reader, or no dead reader' % dpa
        dv = fm.u32(dpa)
        dcls, da = inventory.classify(fm, dv)
        assert dcls in ('code', 'bss', 'ext', 'rodata', 'glob', 'mdata'), 'T5-1 literal %#x: class %s' % (dpa, dcls)
        assert u32(out, C(dpa), B) == dv, 'T5-1 literal %#x: not the MK2 word before relocation' % dpa
        twin = {u32(out, C(w['pool']), B) for w in words if w['v'] == dv}
        if dcls == 'ext' and not twin:
            assert da in DEAD_EXT and da not in emap and xm.twin.get(da) == DEAD_EXT[da], 'T5-1b ext %#x' % da
            dt = keep_mirror(dv, DEAD_EXT[da])
        else:
            dt = target(dcls, da, dv)            # RAM() / MD() / RO() / gmap / C() / emap
            assert not isinstance(dt, tuple) and dt is not None, 'T5-1 literal %#x: %s %s' % (dpa, dcls, dt)
            assert not twin or twin == {dt}, 'T5-1 literal %#x -> %#x, traced words hold %s' % (dpa, dt, twin)
            assert twin or dcls in ('bss', 'mdata'), 'T5-1 literal %#x: no traced twin for class %s' % (dpa, dcls)
        # MK2CORE_FLAC: the FLAC code calls some DEAD_EXT functions too (libm log()): then the traced words
        # carry the mapping, and it must be the reviewed exact twin
        assert da not in DEAD_EXT or dcls == 'ext' and (not twin or FLACV and twin == {keep_mirror(dv, DEAD_EXT[da])}), \
            'T5-1b DEAD_EXT %#x has a traced twin %s' % (da, twin)
        p32(out, C(dpa), B, dt)
        dead_lit['%#x' % dpa] = C(dpa)
    assert set(DEAD_EXT) == {inventory.classify(fm, fm.u32(p))[1] for p in DEAD_LITS
                             if inventory.classify(fm, fm.u32(p))[1] in DEAD_EXT}, 'T5-1b: a DEAD_EXT entry unused'
    # the pins: unchanged MK2 words, read by dead runs only, and still with no 700 equivalent
    dead_pins = {}
    for pa, pv in DEAD_PINS.items():
        assert pa not in tr.pool32 and pa in dead_rd and pa not in DEAD_LITS, 'T5-1b pin %#x: a traced reader' % pa
        assert fm.u32(pa) == pv == u32(out, C(pa), B), 'T5-1b pin %#x: not the MK2 word %#x' % (pa, pv)
        pc_, pa_ = inventory.classify(fm, pv)
        if pc_ == 'ext':
            assert pa_ not in emap and pa_ not in DEAD_EXT and xm.twin.get(pa_) is None, \
                'T5-1b pin %#x -> %#x is relocatable now: move it to DEAD_LITS' % (pa, pa_)
        elif pc_ == 'mdata':
            assert MD(pa_) is None, 'T5-1b pin %#x -> %#x is relocatable now (MD): move it to DEAD_LITS' % (pa, pa_)
        else:
            raise AssertionError('T5-1b pin %#x: class %s has no unrelocatable rule' % (pa, pc_))
        dead_pins['%#x' % pa] = C(pa)
    R('T5-1: %d dead MK2 runs (%d B, MK2 byte for byte) kept; %d dead-only literals relocated, %d pinned (%s)' % (
        len(DEAD_RUNS), sum(h - l for l, h, _, _ in DEAD_RUNS), len(dead_lit), len(dead_pins),
        ', '.join('%s->%#x' % (k, u32(out, n, B)) for k, n in dead_lit.items())))

    # the LINK player table's stride: the MK2's 292 bytes a player -> the 700's 284 at the load function's four sites
    for a in (LINK_STRIDE if LINK_STRIDE_ON else ()):
        na = C(a)
        assert na is not None, 'LINK stride site %#x not copied' % a
        op = struct.unpack_from('<H', out, na - B)[0]
        assert op & 0xf0ff == 0xe000 | LINK_IMM_MK2, 'LINK stride site %#x: %#06x is not mov #%d,Rn' % (a, op, LINK_IMM_MK2)
        struct.pack_into('<H', out, na - B, (op & 0xff00) | LINK_IMM_700)
    if LINK_STRIDE_ON:                            # the wait loop's offset that shares the stride register
        na = C(LINK_OFFS)
        assert na is not None and C(LINK_OFFS_PAT[0][0]) == na - (LINK_OFFS - LINK_OFFS_PAT[0][0]) and \
            C(0x093438aa) == na + (0x093438aa - LINK_OFFS), 'LINK_OFFS: the site 0x0934387e..0x093438aa not in one span'
        for a, h in LINK_OFFS_PAT:
            assert fm.u16(a) == h, 'LINK_OFFS: MK2 %#x is %#06x, not %#06x' % (a, fm.u16(a), h)
        op = struct.unpack_from('<H', out, na - B)[0]
        assert op == LINK_OFFS_OLD, 'LINK_OFFS copy %#x: %#06x' % (na, op)
        struct.pack_into('<H', out, na - B, LINK_OFFS_NEW)
    ng = C(INSTD_GIVEUP)
    assert ng is not None and struct.unpack_from('<HH', out, ng - B) == INSTD_GIVEUP_MK2 == (fm.u16(INSTD_GIVEUP),
        fm.u16(INSTD_GIVEUP + 2)), 'the give-up at %#x is not the MK2\'s' % INSTD_GIVEUP
    R('instant double (load bit 30): LINK player table stride 292 -> 284 at %s, the LINK wait loop\'s offset add #52 -> '
      'add #60 at %#x (polls MK2 +%#x); the DSP-ready give-up %#x the MK2\'s'
      % (' '.join('%#x' % C(a) for a in LINK_STRIDE), C(LINK_OFFS), LINK_OFFS_WORD, ng) if INSTD_ON
      else 'instant double: MK2 stock (MK2CORE_INSTD=0)')
    # the LINK start: wait until the master reaches the park beat (IDSTART)
    ni = C(IDSTART)
    assert ni is not None and C(IDSTART_BOUND) == ni + (IDSTART_BOUND - IDSTART) and \
        all(C(a) == ni + (a - IDSTART) for a, _ in IDSTART_PAT), 'IDSTART: the site 0x09343d3e..0x09343fa0 not in one span'
    for a, h in IDSTART_PAT + tuple((IDSTART + 2 * i, h) for i, h in enumerate(IDSTART_OLD)) + \
            ((IDSTART_BOUND, IDSTART_BOUND_OLD),):
        assert fm.u16(a) == h, 'IDSTART: MK2 %#x is %#06x, not %#06x' % (a, fm.u16(a), h)
        assert struct.unpack_from('<H', out, C(a) - B)[0] == h, 'IDSTART copy %#x: %#06x' % (C(a), h)
    if IDSTART_ON:
        for i, h in enumerate(IDSTART_NEW):
            struct.pack_into('<H', out, ni + 2 * i - B, h)
        struct.pack_into('<H', out, C(IDSTART_BOUND) - B, IDSTART_BOUND_NEW)
    R('LINK start (instant double / sync-on load of the master\'s track): the start wait at %#x (copy %#x) %s' % (
        IDSTART, ni, 'starts when the master reaches the park beat (table beat > slot + 1), bound 2 beats at copy %#x '
        '(T4-10c)' % C(IDSTART_BOUND) if IDSTART_ON
        else 'the MK2\'s (MK2CORE_IDSTART=0: start at the master\'s next beat from the park point; the deck\'s sync hold '
        'places the copy - MK2CORE_HOLDSYNC %s)' % ('on' if HOLDSYNC_ON else 'OFF: the copy one beat ahead under route B')))

    # the deck / link context offsets >= 0x1400 (DECK_FIX): MK2 pattern + base literal, the 700 twin's pattern + base
    # literal and its offset, the copy unchanged so far and its base literal relocated to the 700 context; then the
    # add immediate.  (verify_transplant's census proves no other site of this kind is left.)
    imm8 = lambda op: (op & 0xff) - 0x100 if op & 0x80 else op & 0xff
    for site, (old, new, pat, lit, t_site, t_lit, t_pat) in sorted(DECK_FIX.items()):
        ns = C(site)
        assert ns is not None and all(C(a) == ns + (a - site) for a, _ in pat), 'DECK_FIX %#x: not in one span' % site
        for a, h in pat + ((site, old),):
            assert fm.u16(a) == h, 'DECK_FIX %#x: MK2 %#x is %#06x, not %#06x' % (site, a, fm.u16(a), h)
            assert struct.unpack_from('<H', out, C(a) - B)[0] == h, 'DECK_FIX %#x: copy %#x changed' % (site, C(a))
        for a, h in t_pat + ((t_site, new),):
            assert f7.u16(a) == h, 'DECK_FIX %#x: 700 twin %#x is %#06x, not %#06x' % (site, a, f7.u16(a), h)
        ld, t_ld = pat[0][0], t_pat[0][0]
        assert (ld & ~3) + 4 + 4 * (fm.u16(ld) & 0xff) == lit and fm.u32(lit) == DECK_MK2 and \
            (t_ld & ~3) + 4 + 4 * (f7.u16(t_ld) & 0xff) == t_lit and f7.u32(t_lit) == DECK_700, \
            'DECK_FIX %#x: the base literals' % site
        assert u32(out, C(lit), B) == DECK_700, 'DECK_FIX %#x: the copy\'s base literal %#x is %#x' % (
            site, C(lit), u32(out, C(lit), B))
        hi8 = next(h & 0xff for a, h in pat if h >> 8 == 0xe0)          # mov #h,r0 (then shll8 r0)
        assert old >> 8 == new >> 8 == 0x70 and (hi8 << 8) + imm8(old) >= 0x1400 and old != new, \
            'DECK_FIX %#x: not add #imm,r0 at an offset >= 0x1400' % site
        struct.pack_into('<H', out, ns - B, new)
    st_m, st_7 = DECK_SETTER
    assert all(fm.u16(st_m[0] + i) == f7.u16(st_7[0] + i) for i in range(0, DECK_SETTER_LEN, 2)
               if not (fm.u16(st_m[0] + i) >> 12 == 0xd)), 'DECK_FIX: the +0x14b8 / +0x1544 setters differ'
    assert fm.u32(st_m[1]) == st_m[2] == DECK_MK2 + 0x14b8 and f7.u32(st_7[1]) == st_7[2] == DECK_700 + 0x1544 and \
        emap.get(st_m[0]) == st_7[0], 'DECK_FIX: the +0x14b8 setter twin / mapping'
    R('deck / link context offsets (the MK2 layout differs from 0x1400 on): %s' % ', '.join(
        '%#x (copy %#x) %04x -> %04x (700 twin %#x)' % (s, C(s), o, n, t) for s, (o, n, p, l, t, tl, tp) in
        sorted(DECK_FIX.items())))
    # the converted grid's offset read as a signed halfword
    gs, gs_old, gs_new, gs_pat = GRID_SIGN
    ng = C(gs)
    assert ng is not None and C(gs_pat[0]) == ng + (gs_pat[0] - gs) and fm.u16(gs_pat[0]) == gs_pat[1] and \
        fm.u16(gs) == gs_old and struct.unpack_from('<HH', out, C(gs_pat[0]) - B) == (gs_pat[1], gs_old), \
        'GRID_SIGN %#x: MK2 / copy changed' % gs
    struct.pack_into('<H', out, ng - B, gs_new)
    R('beat grid offset: FUN_0932af52 %#x (copy %#x) extu.w -> exts.w (a negative GRID offset stays negative)' % (gs, ng))

    na = C(GT_STUB)
    assert na is not None and C(GT_STUB + 0x10) == na + 0x10, 'GT_STUB not in one span'
    assert tuple(fm.u16(GT_STUB + 2 * i) for i in range(9)) == GT_OLD, 'GT_STUB: MK2 image changed'
    assert struct.unpack_from('<9H', out, na - B) == GT_OLD, 'GT_STUB: copy changed'
    for pc, pw in GT_CALLERS.items():
        op = fm.u16(pc)
        assert op >> 8 == 0xd3 and (pc & ~3) + 4 + (op & 0xff) * 4 == pw and fm.u16(pc + 2) == 0x430b, 'GT caller %#x' % pc
        assert fm.u32(pw) == GT_STUB and tr.pool32.get(pw) == [pc] and u32(out, C(pw), B) == na, 'GT pool word %#x' % pw
    assert set(GT_BACK) < set(GT_CALLERS)
    assert sorted(a for (lo, hi), nlo in spans.items() for a in range(nlo, nlo + (hi - lo) - 3, 4)
                  if u32(out, a, B) == na) == sorted(C(pw) for pw in GT_CALLERS.values()), 'GETTRACK: a caller not in GT_CALLERS'
    if FWD_ON:
        R('GETTRACK by position %#x (copy %#x): the MK2 body (MK2CORE_FWDWALK=1, audit T3-17): forward walk %#x, forward '
          'skip %#x, resolve %#x / %#x live (request 0x3fc); backward %s %s' % (
              GT_STUB, na, C(0x09326006), C(0x0932909a), C(0x09325b6e), C(0x09328852),
              ' '.join('%#x' % C(p) for p in GT_BACK),
              'live too (MK2CORE_BACKWALK=1: position - 1, as the stock 700)' if BACK_ON else '-> gt_none (below)'))
    else:
        struct.pack_into('<9H', out, na - B, *GT_NEW)
        R('GETTRACK by position %#x (copy %#x): stub, id -1 without a DB request (walk / resolve / skip inert, audit '
          'T3-17; MK2CORE_FWDWALK=0)' % (GT_STUB, na))
    nq = C(GT_REQ)
    assert nq is not None and fm.u16(GT_REQ) == GT_REQ_OLD and struct.unpack_from('<H', out, nq - B)[0] == GT_REQ_OLD
    # every live GETTRACK caller sends 0x3fc: the case and (MK2CORE_FWDWALK) the forward / resolve callers, with
    # MK2CORE_BACKWALK the backward ones too (else their pool words go to gt_none - written and asserted after the shims
    # are assembled); MK2CORE_FWDWALK=0: the full stub here, the case alone
    assert FWD_ON or struct.unpack_from('<9H', out, na - B) == GT_NEW, 'GT_REQ needs GT_STUB (or MK2CORE_FWDWALK)'
    struct.pack_into('<H', out, nq - B, GT_REQ_NEW)
    R('GETTRACK request %#x (copy %#x): 0x3fe -> 0x3fc (the 700 DB server numbering; CONTINUE auto-advance)' % (GT_REQ, nq))
    nsp, nsc = C(LIST_SCAN_POOL), C(LIST_SCAN_CNT)
    assert fm.u32(LIST_SCAN_POOL) == LIST_SLOTS_MK2 and fm.u16(LIST_SCAN_CNT) == LIST_SCAN_OLD
    assert manual.MANUAL_GLOB[0x0c7a46ec][0] == LIST_SLOTS_700 + 0x60, 'LIST_SCAN: the deck record is not 0x0a8be400'
    assert u32(out, nsp, B) == RAM(LIST_SLOTS_MK2) and struct.unpack_from('<H', out, nsc - B)[0] == LIST_SCAN_OLD
    t9 = RAM(LIST_SLOTS_MK2)
    if not SLOT9_ON:
        p32(out, nsp, B, LIST_SLOTS_700)
        struct.pack_into('<H', out, nsc - B, LIST_SCAN_NEW)
        R('list flag scan %#x: slot walk pool %#x -> %#x, count %#x -> 2 x 48 (= the 700\'s 0x08bebcfc)' % (
            0x09312f76, nsp, LIST_SLOTS_700, nsc))
    else:
        # LIST_SCAN not applied: the walk keeps the MK2's T9 (= the default relocation) and
        # `mov #5,r4` (T2 + 9 slots + a 10th entry: the zero pad after T9, the MK2's T2.0 again); T9 = the private copy
        # the handler reads, live now (slot9.py)
        assert t9 % 4 == 0 and manual.PRIVATE_EXTRA[0] == (LIST_SLOTS_MK2, LIST_SLOTS_MK2 + slot9.T9_SIZE)
        pad = (t9 + slot9.T9_SIZE, t9 + slot9.T9_SIZE + slot9.PAD_SIZE)
        assert not any(nlo < pad[1] and pad[0] < nlo + (hi - lo) for lo, hi, nlo in ram), 'T9 pad: a RAM entry there'
        R('list flag scan %#x: the MK2\'s - walk pool %#x = T9 %#x, count %#x mov #5 (T2 + 9 slots + the zero pad '
          '%#x..%#x); LIST_SCAN off (MK2CORE_SLOT9)' % (0x09312f76, nsp, t9, nsc, pad[0], pad[1]))
    # A3 (MK2CORE_SLOT9): the copied core's hot cue notification bytes: MK2 0x0d5ae824 (byte A, the
    # current hot cue + 1) / 0x0d5ae825 (byte B, slot + 1, bit 7 the loop words) -> the deck's own 0x0b6c3d48 / 49, so
    # the 700 consumer FUN_08d3c198 (deck loop) runs again (manual.PRIVATE_EXTRA keeps the private bytes: no layout move)
    a3 = {}
    for mw, (mg, dg) in sorted(A3_WORDS.items()):
        nw = C(mw)
        assert fm.u32(mw) == mg and nw is not None and u32(out, nw, B) == RAM(mg), 'A3 word %#x' % mw
        if SLOT9_ON:
            p32(out, nw, B, dg)
        a3['%#x' % nw] = [RAM(mg), u32(out, nw, B)]
    if SLOT9_ON:
        R('A3: copied words %s -> the deck\'s 0x0b6c3d48 / 0x0b6c3d49 (the 700 consumer FUN_08d3c198 runs)' % (
            ' '.join(sorted(a3))))

    # singles: copy code, rebuild the pool after it
    for e, n in SINGLE.items():
        a = singles[e]
        code = bytearray(fm.d[e - B:e - B + n])
        pool_at = (a + n + 3) & ~3
        lits = []
        for i in range(0, n, 2):
            op = struct.unpack_from('<H', code, i)[0]
            if op >> 12 == 0xd:
                pa = ((e + i) & ~3) + 4 + (op & 0xff) * 4
                v = fm.u32(pa)
                c, aa = inventory.classify(fm, v)
                assert c == 'const', 'single %#x literal %#x is %s' % (e, v, c)
                if v not in lits:
                    lits.append(v)
                k = lits.index(v)
                npa = pool_at + 4 * k
                disp = (npa - (((a + i) & ~3) + 4)) // 4
                assert 0 <= disp < 256
                struct.pack_into('<H', code, i, (op & 0xff00) | disp)
            else:
                assert op >> 12 not in (0x9, 0xa, 0xb) and op >> 8 != 0xc7, 'single %#x: unsupported pc-relative op' % e
        out[a - B:a - B + n] = code
        for k, v in enumerate(lits):
            p32(out, pool_at + 4 * k, B, v)

    # ------------------------------------------------------------------ rodata copy + its pointers
    rro = collections.Counter()
    for (lo, hi), nlo in rod.items():
        out[nlo - B:nlo - B + (hi - lo)] = fm.d[lo - B:hi - B]
    for (lo, hi), nlo in md.items():
        out[nlo - B:nlo - B + (hi - lo)] = fm.d[lo - mlo + mrom - B:hi - mlo + mrom - B]
    def reloc_word(where, new_at, v):
        c, aa = inventory.classify(fm, v)
        if c in ('code', 'rodata', 'bss', 'ext', 'mdata'):
            if c == 'code' and C(aa) is None or c == 'rodata' and RO(aa) is None or c == 'mdata' and MD(aa) is None:
                R(where, 'word left as is (target not copied):', hex(new_at), hex(v))
                return
            if c == 'ext' and (aa not in emap or not isinstance(emap[aa], int)):
                R(where, 'word left as is (function not mapped):', hex(new_at), hex(v))
                return
            t = target(c, aa, v)
            if isinstance(t, tuple):
                pending.append((new_at, t[1]))
            else:
                p32(out, new_at, B, t)
            rro[where + ' ' + c] += 1
            R(where, 'pointer', hex(new_at), hex(v), c, '->', hex(t) if isinstance(t, int) else t)
    for (lo, hi), nlo in rod.items():
        for a in range((lo + 3) & ~3, hi - 3, 4):
            reloc_word('rodata', nlo + (a - lo), fm.u32(a))
    for (lo, hi), nlo in md.items():
        for a in range((lo + 3) & ~3, hi - 3, 4):
            reloc_word('.data', nlo + (a - lo), fm.data_init(a))
    R('.data objects copied: %d, %d bytes' % (len(md), sum(hi - lo for lo, hi in md)))
    R('rodata / .data pointers relocated:', dict(rro))

    # ------------------------------------------------------------------ API redirection + shims
    api, inb = reach.api_pairs(f7, fm)
    new_ctx = RAM(MK2_CTX)
    asm = Asm(shim_base)
    src_lines = []
    # stubs
    src_lines += ['stub_fail:', 'rts', 'mov #-1,r0', 'stub_nop:', 'rts', 'nop', 'stub_ret0:', 'rts', 'mov #0,r0', '.align 4']
    # the same template for SYNC_HOOKS, called from a 700 word (no copied word remapped)
    for t in sorted(SYNC_BEFORE | SYNC_HOOKS):
        src_lines += ['sync_%08x:' % t, 'sts.l pr,@-r15', 'mov.l L_sb1_%08x,r0' % t, 'jsr @r0', 'nop',
                      'lds.l @r15+,pr', 'mov.l L_sb2_%08x,r0' % t, 'jmp @r0', 'nop', '.align 4',
                      'L_sb1_%08x: .long mirror_sync' % t, 'L_sb2_%08x: .long %#x' % (t, t)]
    # init shim: clear the new RAM block, the MK2 init, then a first mirror of the context (OS object ids)
    # the clear spares the owned-grid registry's BUSY word (GREG +0, zero in the image): a mirror_sync
    # that ran across this clear would otherwise leave BUSY at 0xffffffff and the sweep would never free again
    src_lines += ['init_shim:', 'sts.l pr,@-r15', 'mov.l L_ram0,r1', 'mov.l L_ram1,r2', 'mov.l L_rbusy,r3', 'mov #0,r0',
                  'init_clr:', 'cmp/eq r3,r1', 'bt init_sk', 'mov.l r0,@r1', 'init_sk:', 'add #4,r1', 'cmp/hs r2,r1',
                  'bf init_clr']
    # one block of a new OS fixed memory pool (acre_mpf 0x08e02bc0 with no area: the kernel takes it from its free
    # memory; get_mpf 0x08e02ff8, polling) for the MP4 area (+ grid buffer 1 with MK2CORE_GRID_POOL).  Without it the
    # MP4 sizes stay 0 (.m4a files are refused) and the grid uses buffer 0 alone.  Keeps r4..r7.
    src_lines += ['mov.l r4,@-r15', 'mov.l r5,@-r15', 'mov.l r6,@-r15', 'mov.l r7,@-r15',
                  'sts fpscr,r0', 'mov.l L_mpfpm,r1', 'and r1,r0', 'lds r0,fpscr',
                  'mov #0,r4', 'mov.l L_mppk,r5', 'mov.l L_mpcre,r0', 'jsr @r0', 'nop',
                  'cmp/pl r0', 'bf mp_none',
                  'mov r0,r4', 'mov.l L_mpw,r5', 'mov #0,r6', 'mov.l L_mpget,r0', 'jsr @r0', 'nop',
                  'tst r0,r0', 'bf mp_none',
                  'mov.l L_mpw,r1', 'mov.l @r1,r2'] + (
                 ['mov.l L_mpgo,r0', 'add r2,r0', 'mov.l L_mpgw,r3', 'mov.l r0,@r3'] if GRIDP else []) + (
                 # MK2CORE_FLAC: heap = block + MP4_BLK + grid .. + FLAC_HEAP -> fl_w {break, end}
                 ['mov.l L_flho,r0', 'add r2,r0', 'mov.l L_flw,r3', 'mov.l r0,@r3', 'mov.l L_flhs,r1', 'add r1,r0',
                  'mov.l r0,@(4,r3)'] if FLACV else []) + [
                  'bsr mp4_set', 'nop',
                  'mp_none:', 'mov.l @r15+,r7', 'mov.l @r15+,r6', 'mov.l @r15+,r5', 'mov.l @r15+,r4']
    src_lines += ['mov.l L_init,r0', 'jsr @r0', 'nop', 'mov.l L_sync0,r0', 'jsr @r0', 'nop',
                  'lds.l @r15+,pr', 'rts', 'nop', '.align 4',
                  'L_ram0: .long %#x' % ram_base, 'L_ram1: .long %#x' % ram_used_end, 'L_rbusy: .long %#x' % greg,
                  'L_init: .long %#x' % C(MK2_INIT), 'L_sync0: .long mirror_sync']
    # mp4_set: r2 = the MP4 area's pool block -> cleared, then the reader's six pool words: its base and the AAC /
    # ALAC sizes (ALAC 0: refused; stores through the cached alias, as the code's own data accesses).  Uses r0..r3.
    src_lines += ['.align 4', 'mp4_set:', 'mov r2,r1', 'mov.l L_mpsz,r3', 'add r2,r3', 'mov #0,r0',
                  'mz_l:', 'mov.l r0,@r1', 'add #4,r1', 'cmp/hs r3,r1', 'bf mz_l',
                  'mov.l L_mb0,r1', 'mov.l r2,@r1', 'mov.l L_mb1,r1', 'mov.l r2,@r1',
                  'mov.l L_mav,r3', 'mov.l L_ma0,r1', 'mov.l r3,@r1', 'mov.l L_ma1,r1', 'mov.l r3,@r1',
                  'mov.l L_mlv,r3', 'mov.l L_ml0,r1', 'mov.l r3,@r1', 'mov.l L_ml1,r1', 'rts', 'mov.l r3,@r1',
                  '.align 4', 'L_mpsz: .long %#x' % MP4_BLK,
                  'L_mb0: .long %#x' % C(MP4_LIT_BASE[0]), 'L_mb1: .long %#x' % C(MP4_LIT_BASE[1]),
                  'L_mav: .long %#x' % MP4_AAC, 'L_ma0: .long %#x' % C(MP4_LIT_AAC[0]),
                  'L_ma1: .long %#x' % C(MP4_LIT_AAC[1]), 'L_mlv: .long %#x' % (MP4_ALAC if ALACV else 0),
                  'L_ml0: .long %#x' % C(MP4_LIT_ALAC[0]), 'L_ml1: .long %#x' % C(MP4_LIT_ALAC[1])]
    src_lines += ['L_mpfpm: .long 0xffe7ffff', 'L_mppk: .long mp_pk', 'L_mpcre: .long %#x' % CRE_MPF,
                  'L_mpget: .long %#x' % GET_MPF, 'L_mpw: .long %#x' % mp4_w,
                  'mp_pk: .long 0', '.long 1', '.long %#x' % (MP4_BLK + (((GRID_SZ + 15) & ~15) if GRIDP else 0) +
                                                              (FLAC_HEAP if FLACV else 0)),
                  '.long 0']
    if GRIDP:                                      # grid buffer 1 = the block + MP4_BLK, its address in gpool_w's word
        src_lines += ['L_mpgo: .long %#x' % MP4_BLK, 'L_mpgw: .long %#x' % gpool_w]
    if FLACV:
        # flac_sbrk(r4 = increment) -> r0 = the old break, or -1 (no heap / full): the copied MK2 allocator's sbrk
        # (manual.FLAC_SBRK, MK2 0x094b13c6) on the heap part of the pool block
        src_lines += ['L_flho: .long %#x' % (MP4_BLK + ((GRID_SZ + 15) & ~15)), 'L_flhs: .long %#x' % FLAC_HEAP,
                      'L_flw: .long %#x' % fl_w,
                      'flac_sbrk:', 'mov.l L_flw2,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bt fs_fail', 'mov r0,r2',
                      'add r4,r2', 'mov.l @(4,r1),r3', 'cmp/hi r3,r2', 'bt fs_fail', 'rts', 'mov.l r2,@r1',
                      'fs_fail:', 'rts', 'mov #-1,r0', '.align 4', 'L_flw2: .long %#x' % fl_w]
    if ALACV:
        # alac_len: r4 = packet count, r5 = info + 0x88 -> FUN_08c5ab5e with the count in 1024-sample units (codec 5:
        # count x packet size / 1024, 64-bit product); other codecs, or no packet size: unchanged.  Uses r0, r1,
        # mach / macl (free at the call); r5..r7 kept.
        src_lines += ['.align 4', 'alac_len:', 'mov r5,r1', 'add #-128,r1', 'add #%d,r1' % (128 - INFO_LEN_BLK),
                      'mov #%d,r0' % INFO_CODEC,
                      'mov.l @(r0,r1),r0', 'cmp/eq #5,r0', 'bf al_go', 'mov #%d,r0' % INFO_FRAMES,
                      'mov.l @(r0,r1),r0', 'tst r0,r0', 'bt al_go', 'dmulu.l r0,r4', 'sts macl,r4', 'sts mach,r0',
                      'shlr8 r4', 'shlr2 r4', 'shll16 r0', 'shll2 r0', 'shll2 r0', 'shll2 r0', 'or r0,r4',
                      'al_go:', 'mov.l L_alfn,r0', 'jmp @r0', 'nop', '.align 4', 'L_alfn: .long %#x' % INFO_LEN_FN]
    # mirror_sync: the 700 context as a mirror of the MK2 one (ctxmap.py): the shared tail merged both ways first,
    # then core -> deck.  Keeps r1..r8.
    # (grid_conv is gc_own's fallback - no memory, registry full, a grid gc_own does not own; gc_own fills the same
    # layout into a block of its own)
    # grid_conv: r4 = the 700 deck's beat grid (header 0x14 B, 16-byte entries {beat|tempo, ms, -1, -1}) -> r0 = the
    # same grid in the MK2 layout (header 0x1c B: +0x10 = 0x00010000 and +0x14 = 0 as in the MK2's own, +0x18 =
    # entries; 20-byte entries, the fifth word = the MK2's sub-millisecond part (us), 0 here: the 700 grid has whole ms).
    # Two buffers, cached by (grid, count, first time ^ last time).  Keeps r1..r14.
    # (1) without the MK2CORE_GRID_POOL block (the boot-time pool allocation failed) only slot 0 /
    # buffer 0 is used (slot 1 sharing buffer 0 while slot 0 still claims it would let a cache hit on slot 0 or
    # grid_back hand back another track's grid); (2) the buffer after the last entry is cleared to its end (GRID_SZ),
    # so what follows the grid is zero on the player too (the pool block is not cleared there: mp4_set clears only the MP4
    # part; QEMU's RAM starts zeroed) and not the previous, longer grid's entries; (3) the slot a hit returns is
    # the most recently used one: the next build goes to the other slot (two-entry LRU; the plain toggle could overwrite
    # the grid just handed out, e.g. A, B, A (hit), C); (4) the key holds the last beat's time too (first ^ last): an
    # edited grid with the same address, count and first beat is converted anew.  What the MK2 code reads from the
    # converted grid (FUN_0932af52: +4, +0xc, +0x14, entry 0, entry count-1) is unchanged.
    src_lines += ['.align 4', 'grid_conv:', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l r3,@-r15', 'mov.l r5,@-r15',
                  'mov.l r6,@-r15', 'mov.l r7,@-r15', 'mov r4,r0', 'tst r4,r4', 'bt gc_out',
                  'mov.l @(4,r4),r2', 'tst r2,r2', 'bt gc_out', 'mov.l @(16,r4),r3', 'mov.l @(4,r3),r5',
                  'mov r2,r6', 'add #-1,r6', 'shll2 r6', 'shll2 r6', 'add r3,r6', 'mov.l @(4,r6),r6', 'xor r6,r5',
                  'mov.l L_gcache,r1',
                  'mov.l @r1,r6', 'cmp/eq r6,r4', 'bf gc_s1', 'mov.l @(4,r1),r6', 'cmp/eq r6,r2', 'bf gc_s1',
                  'mov.l @(8,r1),r6', 'cmp/eq r6,r5', 'bf gc_s1', 'mov #1,r6', 'mov.l r6,@(32,r1)', 'bra gc_out',
                  'mov.l @(12,r1),r0',
                  'gc_s1:', 'mov.l @(16,r1),r6', 'cmp/eq r6,r4', 'bf gc_build', 'mov.l @(20,r1),r6', 'cmp/eq r6,r2',
                  'bf gc_build', 'mov.l @(24,r1),r6', 'cmp/eq r6,r5', 'bf gc_build', 'mov #0,r6',
                  'mov.l r6,@(32,r1)', 'bra gc_out', 'mov.l @(28,r1),r0',
                  'gc_build:'] + (
                  ['mov.l L_gbuf1,r7', 'mov.l @r7,r7', 'tst r7,r7', 'bt gc_k0n'] if grid_buf[1] == 'pool' else []) + [
                  'mov.l @(32,r1),r0', 'tst r0,r0', 'bt gc_k0',
                  # slot 1
                  'mov #0,r0', 'mov.l r0,@(32,r1)', 'add #16,r1'] + (
                  [] if grid_buf[1] == 'pool' else ['mov.l L_gbuf1,r7']) + ['bra gc_fill', 'nop',
                  'gc_k0:', 'mov #1,r0', 'mov.l r0,@(32,r1)',
                  'gc_k0n:', 'mov.l L_gbuf0,r7',
                  # r1 = cache slot, r7 = dst, r2 = count, r3 = src entries, r4 = src grid, r5 = key
                  'gc_fill:', 'mov.l r4,@r1', 'mov.l r2,@(4,r1)', 'mov.l r5,@(8,r1)', 'mov.l r7,@(12,r1)',
                  'mov.l L_gmax,r0', 'cmp/hi r0,r2', 'bf gc_n', 'mov r0,r2',
                  'gc_n:', 'mov.l L_g14,r0', 'mov.l r0,@r7', 'mov.l r2,@(4,r7)', 'mov r2,r0', 'shll2 r0',
                  'add r2,r0', 'shll2 r0', 'mov.l r0,@(8,r7)', 'mov.l @(12,r4),r0', 'mov.l r0,@(12,r7)',
                  'mov.l L_g10,r0', 'mov.l r0,@(16,r7)', 'mov #0,r0', 'mov.l r0,@(20,r7)', 'mov r7,r6',
                  'add #28,r6',
                  'mov.l r6,@(24,r7)',
                  'gc_loop:', 'mov.l @r3+,r0', 'mov.l r0,@r6', 'add #4,r6', 'mov.l @r3+,r0', 'mov.l r0,@r6',
                  'add #4,r6', 'mov.l @r3+,r0', 'mov.l r0,@r6', 'add #4,r6', 'mov.l @r3+,r0', 'mov.l r0,@r6',
                  'add #4,r6', 'mov #0,r0', 'mov.l r0,@r6', 'add #4,r6', 'dt r2', 'bf gc_loop',
                  # (r2 = 0 here) the rest of the buffer, up to GRID_SZ
                  'mov.l L_gsz,r0', 'add r7,r0',
                  'gc_z:', 'cmp/hs r0,r6', 'bt gc_zd', 'mov.l r2,@r6', 'bra gc_z', 'add #4,r6',
                  'gc_zd:', 'mov r7,r0',
                  'gc_out:', 'mov.l @r15+,r7', 'mov.l @r15+,r6', 'mov.l @r15+,r5', 'mov.l @r15+,r3',
                  'mov.l @r15+,r2', 'rts', 'mov.l @r15+,r1', '.align 4',
                  'L_gcache: .long %#x' % grid_cache, 'L_gbuf0: .long %#x' % grid_buf[0],
                  'L_gbuf1: .long %#x' % (gpool_w if grid_buf[1] == 'pool' else grid_buf[1]),
                  'L_gmax: .long %d' % GRID_MAX, 'L_g14: .long 0x00140000',
                  'L_g10: .long 0x00010000', 'L_gsz: .long %#x' % GRID_SZ]
    # msg_copy: the 700 deck's poster (0x08d2eaba) copies each 0x70-byte command into the DJcont mailbox block with
    # memcpy; this copy translates it to the MK2 form on the way (docs/MK2_TRANSPLANT.md "messages"):
    #   0x16 / 0x17 set cue: +0x2c bit 31 set = the 700's (half-frames at +0x28, samples in +0x2c bits 16..30) ->
    #   the MK2's (milliseconds at +0x28, +0x2c = 0x80000000 | low half); samples 0xffff = no point -> +0x28 = -1
    p8_copy_part = own8.msg_lines(ram8) + pre8.msg_part() if PRE8 else []
    src_lines += ['.align 4', 'msg_copy:', 'sts.l pr,@-r15', 'mov.l r4,@-r15', 'mov.l L_mcpy,r0', 'jsr @r0', 'nop',
                  'mov.l @r15+,r4', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l r3,@-r15',
                  'mov.l @(8,r4),r0', 'cmp/eq #22,r0', 'bt mc_cue', 'cmp/eq #23,r0', 'bt mc_cue', 'bra mc_p8', 'nop',
                  'mc_cue:', 'mov.l @(44,r4),r1', 'cmp/pz r1', 'bt mc_p8',
                  'mov r1,r2', 'shlr16 r2', 'mov.l L_ffff,r3', 'cmp/eq r3,r2', 'bf mc_conv',
                  'mov #-1,r0', 'mov.l r0,@(40,r4)', 'bra mc_flag', 'nop',
                  'mc_conv:', 'mov.l L_7fff,r3', 'and r3,r2',              # r2 = samples
                  'mov.l @(40,r4),r0', 'mov.l L_294,r3', 'mul.l r3,r0', 'sts macl,r0', 'add r2,r0',   # x
                  'mov r0,r2', 'shll2 r0', 'add r2,r0', 'shll r0', 'mov.l L_220,r3', 'add r3,r0',     # y = 10x + 220
                  'mov.l L_m441,r3', 'dmulu.l r0,r3', 'sts mach,r0', 'shlr2 r0', 'shlr2 r0',          # y / 441
                  'mov.l r0,@(40,r4)',
                  'mc_flag:', 'mov.l L_lo16,r3', 'and r3,r1', 'mov.l L_b31,r3', 'or r3,r1', 'mov.l r1,@(44,r4)',
                  'mc_p8:'] + (p8_copy_part if PRE8 else []) + [
                  # QUANTIZE: the 700's builders of cmd 1, 3, 5, 7, 0x12, 0x13, 0x14 (all eleven that ask the
                  # quantize getter 0x08cf4340, + the loop / sub 2 builders through FUN_08d2ea1c) flag it in +0x40 bit 0
                  # (QUANTIZE on) / bit 1 (this action quantized); their MK2 twins put the quantize beat divisor in the
                  # halfwords +0x62 / +0x60 instead (MK2 0x09479a8a: 1 / 2 / 4 / 8 beats for the beat value) and leave
                  # those bits clear (bit 2 means the same on both).
                  # (every builder pair is run against its MK2 twin on the interpreter, verify_pre8 'MK2 twin'):
                  # +0x62 = the divisor only with bit 0 (QUANTIZE on: the MK2 helper
                  # FUN_09479ab0 / the twins' own getter call), +0x60 with bit 1 - also with QUANTIZE off (the loop
                  # builder FUN_08d2ed9e sets bit 1 from its r6 as the MK2's FUN_09479dc8 sets +0x60 from it, so +0x62
                  # is not sent then); cmd 7 subcommand 1 = PLAY (700 FUN_08d378d6, from the PLAY key handler
                  # FUN_08d43c42 among others; MK2 FUN_0947aa1a with r6 = 0, from FUN_09483328(0)) has +0x62 = 1, not the
                  # divisor (subcommand 2: MK2 FUN_09483374 -> FUN_09482a8e(1), which passes the 1 on as r6)
                  'mc_out:', 'mov.l @(8,r4),r0', 'cmp/eq #1,r0', 'bt mc_c1', 'cmp/eq #24,r0', 'bt mc_c24',
                  'cmp/eq #3,r0', 'bt mc_q',
                  'cmp/eq #5,r0', 'bt mc_q', 'cmp/eq #7,r0', 'bt mc_q', 'cmp/eq #18,r0', 'bt mc_q',
                  'cmp/eq #19,r0', 'bt mc_q', 'cmp/eq #20,r0', 'bf mc_qx',
                  'bra mc_q', 'nop',
                  # cmd 1 +0x2c bits 8..11.  The 700's FUN_08d2ea5c ORs a field into them in
                  # all five cmd 1 builders: state 0x0b6c4264 == 6 -> 0xf, else current hot cue 0..3 -> current + 1,
                  # anything else -> 1.  The MK2 deck has the field only in sub 1 (FUN_0947b004) and sub 9
                  # (FUN_0947adf8), as (state == 6 ? 0xf : current + 1) for every current (D..H: 5..9); its press,
                  # loop and sub 2 builders (FUN_0947aec2, FUN_09479bac, FUN_09479c30) send none.  The engine reads it
                  # (+0x2c bit 0 set) at 0x0933149a / 0x093318f8 / 0x0933a776; no 700 deck code reads its mirror
                  # (context +0xa8d), and the deck's reply handler FUN_08d2fdd4 reads a cmd 1 reply's echoed +0x2c only
                  # as != 0 and its low byte (verify_pre8).  So: subcommand 1 / 9 (after the own8 rule above) -> the MK2
                  # field from the current hot cue (0xf kept), any other -> none.
                  # Only where the rest of +0x2c is what those builders send with the
                  # field - subcommand 1 / 9: exactly 1 (FUN_08d2fc68 / FUN_08d2fab0 add it only when their argument
                  # is 1, as the MK2's twins do); any other: 1 / 3 / 5 (press FUN_08d2fb6c / sub 2 FUN_08d2ec00 / loop
                  # FUN_08d2eb70) - so a caller's own high bits (none today) go out as the MK2 sends them.
                  'mc_c1:', 'mov.l @(44,r4),r1', 'mov #15,r2', 'shll8 r2', 'mov r1,r0', 'and r2,r0', 'tst r0,r0',
                  'bt mc_q', 'mov r0,r3', 'not r2,r0', 'and r0,r1',                          # r3 field, r1 rest
                  'mov.l @(36,r4),r0', 'cmp/eq #1,r0', 'bt mc_c1f', 'cmp/eq #9,r0', 'bt mc_c1f',
                  'mov r1,r0', 'cmp/eq #1,r0', 'bt mc_c1s', 'cmp/eq #3,r0', 'bt mc_c1s', 'cmp/eq #5,r0', 'bt mc_c1s',
                  'bra mc_q', 'nop',
                  'mc_c1f:', 'mov r1,r0', 'cmp/eq #1,r0', 'bf mc_q', 'cmp/eq r2,r3', 'bt mc_c1k',
                  'mov.l L_kcur,r3', 'mov.l @r3,r3', 'add #1,r3', 'shll8 r3', 'and r2,r3',
                  'mc_c1k:', 'or r3,r1',
                  'mc_c1s:', 'mov.l r1,@(44,r4)',
                  'mc_q:',
                  'mov #64,r0', 'mov.l @(r0,r4),r1', 'mov r1,r0', 'and #3,r0', 'tst r0,r0', 'bt mc_qx',
                  'mov r0,r3', 'mov #-4,r0', 'and r0,r1', 'mov #64,r0', 'mov.l r1,@(r0,r4)',    # bits 0..1 cleared
                  'bsr mc_div', 'nop',                                                       # r2 = divisor
                  'mov r3,r0', 'tst #1,r0', 'bt mc_q60', 'mov r2,r1',
                  'mov.l @(8,r4),r0', 'cmp/eq #7,r0', 'bf mc_q62', 'mov.l @(36,r4),r0', 'cmp/eq #1,r0',
                  'bf mc_q62', 'mov #1,r1',
                  'mc_q62:', 'mov r4,r0', 'add #98,r0', 'mov.w r1,@r0',                      # +0x62
                  'mc_q60:', 'mov r3,r0', 'tst #2,r0', 'bt mc_qx',
                  'mov r4,r0', 'add #96,r0', 'mov.w r2,@r0',                                 # +0x60
                  'mc_qx:',
                  'mov.l @r15+,r3', 'mov.l @r15+,r2', 'mov.l @r15+,r1', 'lds.l @r15+,pr', 'rts', 'nop',
                  # cmd 24 = BEAT JUMP / LOOP MOVE.  The 700's only builder FUN_08d2fd2c is
                  # called by the beat jump function FUN_08d42f80 (the BEAT JUMP pads, page 2, the 1-beat arrows: type
                  # 0 = jump, 1 / 3 = move the beat / hot loop, 4 / 5 in the 0x0b6c3e7c mode, 6 = the follow-up while
                  # 0x0b6c3eb0 == 2) and by FUN_08d4358a (type 6), its 2nd stack argument = 'quantized' (QUANTIZE on,
                  # deck state 0x0b6c4264 3 / 4 / 8, 0x0b6c4282 clear - the MK2's FUN_09490be8 computes the same), and
                  # puts that argument in +0x34; its
                  # MK2 twin FUN_0947b0da puts the divisor in +0x60 instead when it is set (FUN_09479a8a, no QUANTIZE
                  # check) and leaves +0x34 clear.  The MK2 engine reads +0x60 (!= 0 -> the grid-aligned branch):
                  # types 0..5 FUN_09345374, 6 / 7 FUN_0934789a (dispatch 0x0932f48c); the 700's +0x34 means nothing to
                  # it, so without the +0x60 divisor a beat jump / loop move would not be quantized (the stock MK2 and
                  # the stock-engine variants do).  The engine reply does not echo +0x34.
                  'mc_c24:', 'mov.l @(52,r4),r0', 'tst r0,r0', 'bt mc_qx', 'mov #0,r0', 'mov.l r0,@(52,r4)',
                  'bsr mc_div', 'nop', 'mov r4,r0', 'add #96,r0', 'bra mc_qx', 'mov.w r2,@r0',
                  # mc_div: r2 = the quantize beat divisor (1 << the QUANTIZE BEAT VALUE; 1 without MK2CORE_QV); r0 used
                  'mc_div:'] + ([
                  'mov.l L_qv,r2', 'mov.l @r2,r0', 'and #3,r0', 'mov #1,r2', 'tst r0,r0', 'bt mc_qd',
                  'mc_ql:', 'shll r2', 'dt r0', 'bf mc_ql', 'mc_qd:'] if QV else ['mov #1,r2']) + [
                  'rts', 'nop',
                  '.align 4', 'L_mcpy: .long 0x08e1d2e0', 'L_ffff: .long 0xffff', 'L_7fff: .long 0x7fff',
                  'L_294: .long 294', 'L_220: .long 220', 'L_m441: .long 0x0949b92e', 'L_lo16: .long 0xffff',
                  'L_b31: .long 0x80000000', 'L_kcur: .long %#x' % own8.KCURHC] + (
                  ['L_qv: .long %#x' % QV] if QV else []) + (
                  # (L_p8ld: no reader any more; kept so the shim bytes stay the same)
                  ['L_p8ld: .long 0x02000000', 'L_p8v: .long %#x' % p8] if PRE8 else [])
    carry = carryflac = False
    if PRE8:
        # carry-over: off on request, or while the 8 hot cues stage's own overview markers run (they read COLTAB; the
        # Combined build's markers stage turns ov_markers into rts / nop; Combined's stage 2 has
        # no overview layer at all: HC4_OVERVIEW 0, no ov_markers). The syms must agree, never a silent default.
        assert hc4['ov_on'] in (0, 1) and (hc4['ov_markers'] is not None) == (hc4['ov_on'] == 1), \
            'hc4 syms: HC4_OVERVIEW vs ov_markers'
        ovm_on = hc4['ov_markers'] is not None and u32(out, hc4['ov_markers'], B) & 0xffff != 0x000b
        carry = CARRY_ENV == '1' and not ovm_on
        carryflac = carry and CARRYFLAC_ENV == '1'
        # no poster / pool / mailbox arguments: pre8 posts no command of its own
        src_lines += pre8.routines(p8, C(ACK_LIT), C(ACK_RESUME), hc4, ram8, co, carry, carryflac,
                                   ld_fn=('sync_%08x' % LDSYNC_FN) if SHADOWFIX_ON else None)
    if OWN8:
        src_lines += own8.routines(ram8, hs, p8 if PRE8 else None, co, gate)
    # the startup's one DSP upload, then the program area is cleared (uncached alias): the RAM that stages above the
    # image use after boot starts zeroed, as without this stage.  Keeps the uploader's result in r0.
    # then, only after a good upload (r0 = 0: the DSP acknowledged its start), L_dzn words of
    # DSP memory from L_dza are cleared through the host port - HPIA 0xb8040000 = the address, HPID 0xb80c0000 = 0, the
    # register sequence of the word write 0x0931a8a4 (xl_wr's target) without its OS semaphore (no OS yet; the uploader
    # drives the same two registers here).  routeb.py fills both words with route B's DUMMY (the MK2-only shared words,
    # which nothing else initialises: zero in QEMU, leftovers in the player's DSP RAM); 0 words here = nothing.  Uses
    # r0..r3 only (r4..r7 as the uploader left them).
    dsp_end4 = (dsp_base + (MK2_DSP[1] - MK2_DSP[0]) + 3) & ~3
    src_lines += ['.align 4', 'dsp_up:', 'sts.l pr,@-r15', 'mov.l L_dup,r0', 'jsr @r0', 'nop',
                  'mov.l r0,@-r15', 'mov.l L_dlo,r1', 'mov.l L_dhi,r2', 'mov #0,r3',
                  'du_l:', 'mov.l r3,@r1', 'add #4,r1', 'cmp/hs r2,r1', 'bf du_l',
                  'mov.l @r15,r0', 'tst r0,r0', 'bf du_x', 'mov.l L_dzn,r2', 'tst r2,r2', 'bt du_x', 'mov.l L_dza,r1',
                  'du_z:', 'mov.l L_hpia,r0', 'mov.l r1,@r0', 'mov.l L_hpid,r0', 'mov.l r3,@r0', 'dt r2', 'bf/s du_z',
                  'add #4,r1',
                  'du_x:', 'mov.l @r15+,r0', 'lds.l @r15+,pr', 'rts', 'nop', '.align 4',
                  'L_dup: .long %#x' % UPLOADER, 'L_dlo: .long %#x' % (0xa0000000 | dsp_base),
                  'L_dhi: .long %#x' % (0xa0000000 | dsp_end4), 'L_dzn: .long 0', 'L_dza: .long 0',
                  'L_hpia: .long 0xb8040000', 'L_hpid: .long 0xb80c0000']
    to_deck, to_core = ctxmap.pairs(shadowfix=SHADOWFIX_ON)
    SHADOW_CTX2, SHADOW_ANAL = 0x09d28b04, 0x09d29164      # where the 700 kept them (old RAM, unused)
    t7, tm, tn = ctxmap.TAIL
    # GREG +0 BUSY counts the mirror_syncs in progress (the sweep frees nothing while one runs:
    # it may hold an old grid pointer in a register), +4 PASS the finished ones (a released grid waits >= 2); both
    # read-modify-writes with interrupts masked (SR.IMASK = 15, then the caller's SR back)
    # MK2CORE_SYNCGUARD: mirror_sync v3: pr, r1..r8, MACL, MACH pushed (grid_back's dmulu.l); three masked
    # sections, each taking its own `stc sr,r7` right before masking and restoring that r7 (nothing in a section writes
    # r7; the word phase between them may): the prologue (BUSY + 1, the stamp = PASS + BUSY = mirror_syncs started so
    # far), ms_top's whole 24-byte tail merge (one run: an interrupt wake can no longer split a byte's load / compare /
    # stores), and the end (the stamp moved = another mirror_sync started meanwhile: GREG +0x28 + 1 and once more from
    # ms_top while passes are left, 3 in all; budget used up: GREG +0x2c + 1; then BUSY - 1, PASS + 1).  The word phase
    # (ms_d1 .. ms_nb, own8's o8_mirror) is the same text.  MK2CORE_SYNCGUARD=0: the unguarded text below.
    if SYNCGUARD_ON:
        ms_head = ['.align 4', 'mirror_sync:', 'sts.l pr,@-r15', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l r3,@-r15',
                   'mov.l r8,@-r15', 'mov.l r4,@-r15', 'mov.l r5,@-r15', 'mov.l r6,@-r15', 'mov.l r7,@-r15',
                   'sts.l macl,@-r15', 'sts.l mach,@-r15',
                   STC_SR(7), 'mov r7,r0', 'or #240,r0', LDC_SR(0),
                   'mov.l L_msreg,r1', 'mov.l @r1,r0', 'add #1,r0', 'mov.l r0,@r1', 'mov.l @(4,r1),r0', 'mov.l @r1,r2',
                   'add r2,r0', LDC_SR(7),
                   'mov.l r0,@-r15', 'mov #%d,r0' % SG_PASSES, 'mov.l r0,@-r15',      # [sp+4] the stamp, [sp] passes left
                   'ms_top:', 'mov.l L_tail7,r1', 'mov.l L_tailm,r2', 'mov.l L_tails,r3', 'mov #%d,r8' % tn,
                   STC_SR(7), 'mov r7,r0', 'or #240,r0', LDC_SR(0)]
        ms_after_tail = [LDC_SR(7)]
        ms_end = [STC_SR(7), 'mov r7,r0', 'or #240,r0', LDC_SR(0),
                  'mov.l L_msreg,r1', 'mov.l @(4,r1),r0', 'mov.l @r1,r2', 'add r2,r0',
                  'mov.l @(4,r15),r2', 'cmp/eq r0,r2', 'bt ms_fin',
                  'mov.l @r15,r2', 'dt r2', 'bt ms_exh',
                  'mov.l r2,@r15', 'mov.l r0,@(4,r15)',
                  'mov.l @(%d,r1),r0' % GREG_REDO, 'add #1,r0', 'mov.l r0,@(%d,r1)' % GREG_REDO,
                  LDC_SR(7), 'bra ms_top', 'nop',
                  'ms_exh:', 'mov.l @(%d,r1),r0' % GREG_EXH, 'add #1,r0', 'mov.l r0,@(%d,r1)' % GREG_EXH,
                  'ms_fin:', 'mov.l @r1,r0', 'add #-1,r0', 'mov.l r0,@r1',
                  'mov.l @(4,r1),r0', 'add #1,r0', 'mov.l r0,@(4,r1)', LDC_SR(7), 'add #8,r15',
                  'lds.l @r15+,mach', 'lds.l @r15+,macl',
                  'mov.l @r15+,r7', 'mov.l @r15+,r6', 'mov.l @r15+,r5', 'mov.l @r15+,r4',
                  'mov.l @r15+,r8', 'mov.l @r15+,r3', 'mov.l @r15+,r2', 'mov.l @r15+,r1', 'lds.l @r15+,pr', 'rts',
                  'nop']
    else:
        ms_head = ['.align 4', 'mirror_sync:', 'sts.l pr,@-r15', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l r3,@-r15',
                   'mov.l r8,@-r15', 'mov.l r4,@-r15', 'mov.l r5,@-r15', 'mov.l r6,@-r15',
                   STC_SR(8), 'mov r8,r0', 'or #240,r0', LDC_SR(0),
                   'mov.l L_msreg,r1', 'mov.l @r1,r0', 'add #1,r0', 'mov.l r0,@r1', LDC_SR(8),
                   # the tail, both ways: per byte, the side that differs from the last synced value wins
                   'mov.l L_tail7,r1', 'mov.l L_tailm,r2', 'mov.l L_tails,r3', 'mov #%d,r8' % tn]
        ms_after_tail = ['mov.l @r15+,r6', 'mov.l @r15+,r5', 'mov.l @r15+,r4']
        ms_end = [STC_SR(8), 'mov r8,r0', 'or #240,r0', LDC_SR(0),
                  'mov.l L_msreg,r1', 'mov.l @r1,r0', 'add #-1,r0', 'mov.l r0,@r1',
                  'mov.l @(4,r1),r0', 'add #1,r0', 'mov.l r0,@(4,r1)', LDC_SR(8),
                  'mov.l @r15+,r8', 'mov.l @r15+,r3', 'mov.l @r15+,r2', 'mov.l @r15+,r1', 'lds.l @r15+,pr', 'rts',
                  'nop']
    # MK2CORE_SHADOWFIX: set B's two entry pointers through grid_back (ctxmap.SETB_GRID), as
    # +0x3e8 -> +0x35c / +0x3ec -> +0x360 (r2 = MK2 ctx, r3 = 700 ctx; grid_back keeps r1..r14)
    ms_setb = []
    ms_setb_k = []
    if SHADOWFIX_ON:
        for m_, o_ in ctxmap.SETB_GRID:
            ms_setb += ['mov.w L_x%x,r0' % m_, 'mov.l @(r0,r2),r0', 'bsr grid_back', 'nop', 'mov r0,r8',
                        'mov.w L_x%x,r0' % o_, 'mov.l r8,@(r0,r3)']
            ms_setb_k += ['L_x%x: .word %#x' % (m_, m_), 'L_x%x: .word %#x' % (o_, o_)]
    src_lines += ms_head + [
                  'mt_l:', 'mov.b @r1,r4', 'mov.b @r2,r5', 'mov.b @r3,r6', 'cmp/eq r6,r4', 'bt mt_d0',
                  'mov.b r4,@r2', 'bra mt_n', 'mov.b r4,@r3',
                  'mt_d0:', 'cmp/eq r6,r5', 'bt mt_n', 'mov.b r5,@r1', 'mov.b r5,@r3',
                  'mt_n:', 'add #1,r1', 'add #1,r2', 'add #1,r3', 'dt r8', 'bf mt_l'] + ms_after_tail + [
                  'ms_d1:', 'mov.l L_tdeck,r1', 'mov.l L_nctx,r2', 'mov.l L_octx,r3',
                  'ms_l2:', 'mov.w @r1+,r0', 'cmp/pz r0', 'bf ms_d2', 'mov.l @(r0,r2),r8', 'mov.w @r1+,r0', 'bra ms_l2',
                  'mov.l r8,@(r0,r3)',
                  # r2 = MK2 ctx, r3 = 700 ctx: the grid words, translated back to the 700 deck's grid
                  'ms_d2:', 'mov.w L_x440,r0', 'mov.l @(r0,r2),r0', 'bsr grid_back', 'nop', 'mov r0,r8',
                  'mov.w L_x3a8,r0', 'mov.l r8,@(r0,r3)',
                  'mov.w L_x3e8,r0', 'mov.l @(r0,r2),r0', 'bsr grid_back', 'nop', 'mov r0,r8',
                  'mov.w L_x35c,r0', 'mov.l r8,@(r0,r3)',
                  'mov.w L_x3ec,r0', 'mov.l @(r0,r2),r0', 'bsr grid_back', 'nop', 'mov r0,r8',
                  'mov.w L_x360,r0', 'mov.l r8,@(r0,r3)'] + ms_setb + [
                  # +0x20: the 700-layout shadow descriptor; its +0xc4 and +0xf0 (stock: the same block) -> the
                  # shadow analysis block (or 0), whose +0x104 = the 700 grid (the deck tests these for 0; the
                  # waveform's beat ticks need both, 0x08d4d890 / 0x08d411e4)
                  'mov.l L_sctx2,r0', 'mov.l r0,@(32,r3)', 'mov #0,r8', 'mov.l @(32,r2),r1', 'tst r1,r1', 'bt ms_na',
                  # the descriptor (beat state +0xf4..+0x100 etc.): 700 +0x00..+0x87 = MK2 alike, +0x88..+0x17f = MK2
                  # +0x9c.. (the MK2 inserts 5 words at +0x88); its analysis-block pointers (+0xc0/+0xc4/+0xec/+0xf0)
                  # are left to ms_na (the shadow's own)
                  'mov.l r2,@-r15', 'mov.l r3,@-r15', 'mov.l r1,@-r15', 'mov.l L_sctx2,r8',
                  'mov #34,r3', 'bsr md_cp', 'nop', 'add #20,r1', 'mov #14,r3', 'bsr md_cp', 'nop',
                  'add #8,r1', 'add #8,r8', 'mov #9,r3', 'bsr md_cp', 'nop',
                  'add #8,r1', 'add #8,r8', 'mov #35,r3', 'bsr md_cp', 'nop',
                  'mov.l @r15+,r1', 'mov.l @r15+,r3', 'mov.l @r15+,r2', 'mov #0,r8',
                  'mov.w L_xd8,r0', 'mov.l @(r0,r1),r1', 'tst r1,r1', 'bt ms_na',
                  # the analysis block itself (BPM, beat state, grid; the waveform's beat ticks read it): 700
                  # +0x00..+0xfb = MK2 alike, the MK2 inserts one word at +0xfc (700 +0xfc.. = MK2 +0x100..)
                  'mov.l r2,@-r15', 'mov.l r3,@-r15', 'mov.l r1,@-r15', 'mov.l L_sanal,r8', 'mov #63,r3',
                  'ma_c1:', 'mov.l @r1+,r2', 'mov.l r2,@r8', 'add #4,r8', 'dt r3', 'bf ma_c1',
                  'add #4,r1', 'mov #9,r3',
                  'ma_c2:', 'mov.l @r1+,r2', 'mov.l r2,@r8', 'add #4,r8', 'dt r3', 'bf ma_c2',
                  'mov.l @r15+,r1', 'mov.l @r15+,r3', 'mov.l @r15+,r2',
                  'mov.w L_x108,r0', 'mov.l @(r0,r1),r0', 'bsr grid_back', 'nop', 'mov r0,r1', 'mov.l L_sanal,r8',
                  'mov.w L_x104,r0', 'mov.l r1,@(r0,r8)',
                  'ms_na:', 'mov.l L_sctx2,r1', 'mov.w L_xc4,r0', 'mov.l r8,@(r0,r1)', 'mov.w L_xf0,r0',
                  'mov.l r8,@(r0,r1)', 'tst r8,r8', 'bt ms_nb', 'add #-28,r8',                  # analysis - 0x1c
                  'ms_nb:', 'mov.w L_xc0,r0', 'mov.l r8,@(r0,r1)', 'mov.w L_xec,r0', 'mov.l r8,@(r0,r1)'] + \
                 (own8.mirror_lines() if OWN8 else []) + ms_end + [
                  'md_cp:', 'mov.l @r1+,r2', 'mov.l r2,@r8', 'add #4,r8', 'dt r3', 'bf md_cp', 'rts', 'nop',
                  '.align 2',
                  'L_x440: .word 0x440', 'L_x3a8: .word 0x3a8', 'L_x3e8: .word 0x3e8', 'L_x35c: .word 0x35c',
                  'L_x3ec: .word 0x3ec', 'L_x360: .word 0x360', 'L_xd8: .word 0xd8', 'L_x108: .word 0x108',
                  'L_x104: .word 0x104', 'L_xc4: .word 0xc4', 'L_xf0: .word 0xf0', 'L_xc0: .word 0xc0',
                  'L_xec: .word 0xec'] + ms_setb_k + ['.align 4',
                  'L_tail7: .long %#x' % (OLD_CTX + t7), 'L_tailm: .long %#x' % (RAM(MK2_CTX) + tm),
                  'L_tails: .long %#x' % tail_shadow, 'L_tdeck: .long ms_tdeck',
                  'L_octx: .long %#x' % OLD_CTX, 'L_nctx: .long %#x' % RAM(MK2_CTX),
                  'L_sctx2: .long %#x' % SHADOW_CTX2, 'L_sanal: .long %#x' % SHADOW_ANAL,
                  'L_msreg: .long %#x' % greg] + [
                  'ms_tdeck:'] + \
                 ['.word %#x,%#x' % (m, o) for m, o in to_deck] + ['.word 0xffff']
    # grid_back: r0 = a pointer into a converted (MK2-layout) grid -> the same place in the 700 grid it came from
    # (the header, or an entry: index = offset / 20 via 0xcccccccd; a pointer inside an entry -> that entry's start; the
    # end, entry `count`, -> the 700 grid's end: an MK2-layout pointer never reaches the
    # 700 deck); anything else unchanged.  Keeps r1..r14.
    # First the registry: a pointer into a registered converted grid (LIVE or RELEASED; conv
    # 0 = none) -> the same place in its 700 grid by the same rules (the header -> the 700 grid, entry k <= m -> the 700
    # entry k, inside the header / past the end entry unchanged); then grid_conv's cache (the fallback buffers).  0 -> 0.
    # No interrupt mask: only mirror_sync calls it, and the sweep frees nothing while a mirror_sync runs (BUSY).
    src_lines += ['.align 4', 'grid_back:', 'mov.l r1,@-r15', 'mov.l r2,@-r15', 'mov.l r3,@-r15', 'mov.l r4,@-r15',
                  'mov.l r5,@-r15', 'tst r0,r0', 'bt gb_out', 'mov.l L_gbreg,r1', 'mov #%d,r5' % GREG_N,
                  'gr_l:', 'mov.l @r1,r2', 'tst r2,r2', 'bt gr_n', 'mov r0,r4', 'sub r2,r4', 'mov.l @(4,r1),r3',
                  'cmp/hi r3,r4', 'bf gr_hit',
                  'gr_n:', 'dt r5', 'bf/s gr_l', 'add #%d,r1' % GREG_ESZ,
                  'mov.l L_gcache2,r1', 'mov #2,r5',
                  'gb_loop:', 'mov.l @(12,r1),r2', 'tst r2,r2', 'bt gb_next', 'cmp/eq r2,r0', 'bf gb_ent',
                  'bra gb_out', 'mov.l @r1,r0',
                  'gb_ent:', 'add #28,r2', 'cmp/hs r2,r0', 'bf gb_next', 'mov r0,r4', 'sub r2,r4',
                  'mov.l @(4,r1),r3', 'mov.l L_gmax2,r2', 'cmp/hi r2,r3', 'bf gb_n', 'mov r2,r3',
                  'gb_n:', 'mov r3,r2', 'shll2 r2', 'add r3,r2', 'shll2 r2', 'cmp/hi r2,r4', 'bt gb_next',
                  'mov.l L_g5,r2', 'dmulu.l r4,r2', 'sts mach,r4', 'shlr2 r4', 'shlr2 r4', 'shll2 r4', 'shll2 r4',
                  'mov.l @r1,r2', 'mov.l @(16,r2),r2', 'add r2,r4', 'bra gb_out', 'mov r4,r0',
                  'gb_next:', 'dt r5', 'bf/s gb_loop', 'add #16,r1',
                  'bra gb_out', 'nop',
                  # r1 = the registry entry, r4 = the offset into its converted grid (<= cend)
                  'gr_hit:', 'tst r4,r4', 'bt gr_hdr', 'mov #28,r2', 'cmp/hs r2,r4', 'bf gb_out', 'sub r2,r4',
                  'mov.l L_g5,r2', 'dmulu.l r4,r2', 'sts mach,r4', 'shlr2 r4', 'shlr2 r4', 'shll2 r4', 'shll2 r4',
                  'mov.l @(12,r1),r2', 'add r2,r4', 'bra gb_out', 'mov r4,r0',
                  'gr_hdr:', 'mov.l @(8,r1),r0',
                  'gb_out:', 'mov.l @r15+,r5', 'mov.l @r15+,r4', 'mov.l @r15+,r3', 'mov.l @r15+,r2', 'rts',
                  'mov.l @r15+,r1', '.align 4',
                  'L_gcache2: .long %#x' % grid_cache, 'L_gmax2: .long %d' % GRID_MAX, 'L_g5: .long 0xcccccccd',
                  'L_gbreg: .long %#x' % (greg + GREG_HDR)]
    # gc_own (owned grids; the gridfix stub calls it in place of grid_conv): r4 = the reply's 700 grid
    # (msg+0x7c) -> r0 = its converted grid, an edbmalloc block of its own: 0x1c header + (m + 1) x 20 bytes, m =
    # min(count, GRID_MAX), filled as grid_conv fills its buffers plus one zero entry after the last (the end entry).
    # The sweep runs first.  grid_conv's validation (no grid, count 0: the input back), a count over 0xffffff, entries
    # not right after the header, a full registry, no memory or a misaligned block -> grid_conv itself (its buffers,
    # the 700 grid not owned: as before).  The registry entry is claimed with interrupts masked, filled, and its conv
    # word written last (published).  Keeps r1..r14.
    # MK2CORE_SHADOWFIX adds set B's entry pointers on both sides (MK2 +0x4ac / +0x4b0, 700 +0x3f8 /
    # +0x3fc), as set A's: without them a freed MK2-layout pointer could reach the 700 deck through grid_back
    gref_mk2 = GREF_MK2CTX + (tuple(m_ for m_, o_ in ctxmap.SETB_GRID) if SHADOWFIX_ON else ())
    gref_old = GREF_OLDCTX + (tuple(o_ for m_, o_ in ctxmap.SETB_GRID) if SHADOWFIX_ON else ())
    gref = [RAM(MK2_CTX) + o for o in gref_mk2]
    for base, cnt in GREF_POOLS:
        assert RAM(base) is not None and RAM(base + cnt * ANA_ESZ - 1) == RAM(base) + cnt * ANA_ESZ - 1
        gref += [RAM(base) + i * ANA_ESZ + ANA_GRID for i in range(cnt)]
    gref += [OLD_CTX + o for o in gref_old] + [SHADOW_ANAL + 0x104, GREF_DECK, GREF_WF]
    gref += [grid_cache, grid_cache + 16]             # grid_conv's cache keys (slot 0 / slot 1: the 700 grid)
    gent = greg + GREG_HDR
    fpm = lambda lit: ['sts fpscr,r1', 'mov.l %s,r2' % lit, 'and r2,r1', 'lds r1,fpscr']   # after a C call (the compiler's)
    src_lines += ['.align 4', 'gc_own:', 'sts.l pr,@-r15'] + ['mov.l r%d,@-r15' % r for r in (1, 2, 3, 5, 6, 7, 8, 9, 10,
                                                                                           11, 12)] + [
                  'mov r4,r8', 'bsr go_sweep', 'nop',
                  'tst r8,r8', 'bt go_fb0', 'mov.l @(4,r8),r9', 'tst r9,r9', 'bt go_fb0',
                  'mov.l L_go_nmax,r0', 'cmp/hi r0,r9', 'bt go_fb0',
                  'mov.l @(16,r8),r0', 'mov r8,r1', 'add #20,r1', 'cmp/eq r1,r0', 'bt go_v',
                  'go_fb0:', 'bra go_fb', 'nop',
                  'go_v:', 'mov r9,r10', 'mov.l L_go_gmax,r0', 'cmp/hi r0,r10', 'bf go_m', 'mov r0,r10',
                  'go_m:', 'mov.l L_go_ent,r11', 'mov #%d,r1' % GREG_N,
                  STC_SR(3), 'mov r3,r0', 'or #240,r0', LDC_SR(0),
                  'go_find:', 'mov.l @(24,r11),r0', 'tst r0,r0', 'bt go_got', 'dt r1', 'bf/s go_find',
                  'add #%d,r11' % GREG_ESZ,
                  LDC_SR(3), 'mov.l L_go_hdr,r1', 'mov.l @(24,r1),r0', 'add #1,r0', 'mov.l r0,@(24,r1)',
                  'bra go_fb', 'nop',
                  'go_got:', 'mov #%d,r0' % GS_CLAIMED, 'mov.l r0,@(24,r11)', LDC_SR(3),
                  'mov r10,r4', 'add #1,r4', 'mov r4,r0', 'shll2 r0', 'add r0,r4', 'shll2 r4', 'add #28,r4',
                  'mov.l L_go_malloc,r0', 'jsr @r0', 'nop', 'mov r0,r12'] + fpm('L_go_fpm') + [
                  'tst r12,r12', 'bt go_nomem', 'mov r12,r0', 'tst #3,r0', 'bt go_fill',
                  'mov r12,r4', 'mov.l L_go_free,r0', 'jsr @r0', 'nop'] + fpm('L_go_fpm') + [
                  'go_nomem:', 'mov #%d,r0' % GS_FREE, 'mov.l r0,@(24,r11)',
                  'mov.l L_go_hdr,r1', 'mov.l @(28,r1),r0', 'add #1,r0', 'mov.l r0,@(28,r1)', 'bra go_fb', 'nop',
                  # header {0x00140000, m, 20m, flag, 0x00010000, 0, entries} (grid_conv's); r7 = 20m
                  'go_fill:', 'mov.l L_go_g14,r0', 'mov.l r0,@r12', 'mov.l r10,@(4,r12)', 'mov r10,r0', 'shll2 r0',
                  'add r10,r0', 'shll2 r0', 'mov.l r0,@(8,r12)', 'mov r0,r7', 'mov.l @(12,r8),r0', 'mov.l r0,@(12,r12)',
                  'mov.l L_go_g10,r0', 'mov.l r0,@(16,r12)', 'mov #0,r0', 'mov.l r0,@(20,r12)', 'mov r12,r6',
                  'add #28,r6', 'mov.l r6,@(24,r12)',
                  # m entries {beat | tempo << 16, ms, -1, -1} + 0 (the us word), then the zero end entry (r2 = 0)
                  'mov.l @(16,r8),r3', 'mov r10,r2',
                  'go_loop:', 'mov.l @r3+,r0', 'mov.l r0,@r6', 'add #4,r6', 'mov.l @r3+,r0', 'mov.l r0,@r6',
                  'add #4,r6', 'mov.l @r3+,r0', 'mov.l r0,@r6', 'add #4,r6', 'mov.l @r3+,r0', 'mov.l r0,@r6',
                  'add #4,r6', 'mov #0,r0', 'mov.l r0,@r6', 'add #4,r6', 'dt r2', 'bf go_loop',
                  'mov.l r2,@r6', 'mov.l r2,@(4,r6)', 'mov.l r2,@(8,r6)', 'mov.l r2,@(12,r6)', 'mov.l r2,@(16,r6)',
                  # the registry entry {conv, cend, g700, ent700, m, gsz, state, stamp}: conv last
                  'mov r7,r0', 'add #28,r0', 'mov.l r0,@(4,r11)', 'mov.l r8,@(8,r11)', 'mov.l @(16,r8),r0',
                  'mov.l r0,@(12,r11)', 'mov.l r10,@(16,r11)', 'mov r9,r0', 'shll2 r0', 'shll2 r0', 'add #21,r0',
                  'mov.l r0,@(20,r11)', 'mov #0,r0', 'mov.l r0,@(28,r11)', 'mov #%d,r0' % GS_LIVE,
                  'mov.l r0,@(24,r11)', 'mov.l r12,@r11',
                  'mov.l L_go_hdr,r1', 'mov.l @(8,r1),r0', 'add #1,r0', 'mov.l r0,@(8,r1)', 'bra go_out', 'mov r12,r0',
                  'go_fb:', 'mov.l L_go_hdr,r1', 'mov.l @(16,r1),r0', 'add #1,r0', 'mov.l r0,@(16,r1)',
                  'mov r8,r4', 'mov.l L_go_conv,r0', 'jsr @r0', 'nop',
                  'go_out:', 'mov r8,r4'] + ['mov.l @r15+,r%d' % r for r in (12, 11, 10, 9, 8, 7, 6, 5, 3, 2, 1)] + [
                  'lds.l @r15+,pr', 'rts', 'nop', '.align 4',
                  'L_go_nmax: .long 0x00ffffff', 'L_go_gmax: .long %d' % GRID_MAX, 'L_go_ent: .long %#x' % gent,
                  'L_go_hdr: .long %#x' % greg, 'L_go_malloc: .long %#x' % EDBMALLOC_700,
                  'L_go_free: .long %#x' % EDBFREE_700, 'L_go_fpm: .long 0xffe7ffff', 'L_go_g14: .long 0x00140000',
                  'L_go_g10: .long 0x00010000', 'L_go_conv: .long grid_conv']
    # gc_off (the gridfix stub calls it): gc_own, then the track's GRID offset into the converted grid.  A GRID edit is
    # one signed 16-bit offset in ms (the .DAT's PQTZ header); the 700 DB record carries it at +0x88 (the stock 700's
    # FUN_08c009f0 copies it to analysis +0x10c), the MK2 code takes it from its grid header +0x14 (FUN_0932af52:
    # analysis +0x110), which grid_conv / gc_own write 0 - so a saved edit was ignored at every load, and the next save
    # wrote 0 over it.  The record's low half -> conv +0x14 whenever a converted grid came back (r0 != the 700 grid in r4:
    # not grid_conv's refusal of no grid / count 0): owned grid, buffer and cache hit alike.  r14 = the record (the
    # hook's register), r5 is free (the stub's `mov r0,r5` sets it next), r0 = the converted grid on return, T is dead at
    # the hook site; nothing else changes.
    src_lines += ['.align 4', 'gc_off:', 'sts.l pr,@-r15', 'mov.l L_gf_own,r0', 'jsr @r0', 'nop',
                  'cmp/eq r0,r4', 'bt gf_x', 'mov r0,r5', 'mov.w L_gf_off,r0', 'mov.l @(r0,r14),r0',
                  'mov.w r0,@(%d,r5)' % GRID_HDR_OFF, 'mov r5,r0',
                  'gf_x:', 'lds.l @r15+,pr', 'rts', 'nop', 'L_gf_off: .word %#x' % GRID_REC_OFF, '.align 4',
                  'L_gf_own: .long gc_own']
    # go_sweep (from gc_own, the task of the file opens): every RELEASED entry whose grid is no longer held is freed:
    # with interrupts masked it checks the entry is still RELEASED, no mirror_sync is running (BUSY 0), >= 2 have
    # finished since the release (PASS - stamp), and no word of the gc_refs table points into the converted grid or the
    # 700 grid (their ranges include the end pointers); then it unpublishes the entry (FREEING, conv 0) and unmasks;
    # then edbfree(conv), edbfree(the 700 grid - unless another registered entry has the same one) with interrupts as
    # they were, the entry cleared, FREE last.  A check stopped by BUSY is counted (header +0x24: a BUSY that never
    # returns to 0 shows as this count rising with every reply while nothing is freed).  Clobbers r0..r7.
    src_lines += ['.align 4', 'go_sweep:', 'sts.l pr,@-r15'] + ['mov.l r%d,@-r15' % r for r in (8, 9, 10, 11, 12)] + [
                  'mov.l L_sw_ent,r8', 'mov #%d,r9' % GREG_N,
                  'sw_l:', 'mov.l @(24,r8),r0', 'cmp/eq #%d,r0' % GS_RELEASED, 'bf sw_n',
                  STC_SR(10), 'mov r10,r0', 'or #240,r0', LDC_SR(0),
                  'mov.l @(24,r8),r0', 'cmp/eq #%d,r0' % GS_RELEASED, 'bf sw_um',
                  'mov.l L_sw_hdr,r1', 'mov.l @r1,r0', 'tst r0,r0', 'bf sw_bz',
                  'mov.l @(4,r1),r0', 'mov.l @(28,r8),r2', 'sub r2,r0', 'mov #2,r2', 'cmp/hs r2,r0', 'bf sw_um',
                  'mov.l @r8,r2', 'mov.l @(4,r8),r3', 'add #20,r3', 'mov.l @(8,r8),r4', 'mov.l @(20,r8),r5',
                  'mov.l L_sw_tab,r6',
                  'sw_r:', 'mov.l @r6+,r7', 'tst r7,r7', 'bt sw_go', 'mov.l @r7,r7', 'mov r7,r0', 'sub r2,r0',
                  'cmp/hs r3,r0', 'bf sw_um', 'mov r7,r0', 'sub r4,r0', 'cmp/hs r5,r0', 'bt sw_r', 'bra sw_um', 'nop',
                  'sw_go:', 'mov #%d,r0' % GS_FREEING, 'mov.l r0,@(24,r8)', 'mov #0,r0', 'mov.l r0,@r8', LDC_SR(10),
                  # the 700 grid shared with another registered entry (the same reply grid twice)? then it stays
                  # (r11 = 0): the last entry holding it frees it
                  'mov r4,r11', 'mov.l L_sw_ent,r1', 'mov #%d,r12' % GREG_N,
                  'sw_s:', 'cmp/eq r1,r8', 'bt sw_sn', 'mov.l @(24,r1),r0', 'tst r0,r0', 'bt sw_sn', 'mov.l @(8,r1),r0',
                  'cmp/eq r4,r0', 'bf sw_sn', 'mov #0,r11',
                  'sw_sn:', 'dt r12', 'bf/s sw_s', 'add #%d,r1' % GREG_ESZ,
                  'mov r2,r4', 'mov.l L_sw_free,r0', 'jsr @r0', 'nop'] + fpm('L_sw_fpm') + [
                  'tst r11,r11', 'bt sw_ng',
                  'mov r11,r4', 'mov.l L_sw_free,r0', 'jsr @r0', 'nop'] + fpm('L_sw_fpm') + [
                  'sw_ng:', 'mov #0,r0'] + ['mov.l r0,@(%d,r8)' % o for o in (4, 8, 12, 16, 20, 28, 24)] + [
                  'mov.l L_sw_hdr,r1', 'mov.l @(12,r1),r0', 'add #1,r0', 'mov.l r0,@(12,r1)', 'bra sw_n', 'nop',
                  'sw_bz:', 'mov.l @(36,r1),r0', 'add #1,r0', 'mov.l r0,@(36,r1)',     # (r1 = the header, masked)
                  'sw_um:', LDC_SR(10),
                  'sw_n:', 'dt r9', 'bf/s sw_l', 'add #%d,r8' % GREG_ESZ] + [
                  'mov.l @r15+,r%d' % r for r in (12, 11, 10, 9, 8)] + ['lds.l @r15+,pr', 'rts', 'nop', '.align 4',
                  'L_sw_ent: .long %#x' % gent, 'L_sw_hdr: .long %#x' % greg, 'L_sw_tab: .long gc_refs',
                  'L_sw_free: .long %#x' % EDBFREE_700, 'L_sw_fpm: .long 0xffe7ffff',
                  'gc_refs:'] + ['.long %#x' % a for a in gref] + ['.long 0']
    # gfree (owned grids): the copied core's edbfree at GFREE_LITS.  r4 = a registered converted grid ->
    # RELEASED, stamp = PASS (with interrupts masked; again: the stamp refreshed), nothing freed (the sweep does it);
    # anything else (0, the fallback buffers, tables, previews) -> edbfree.  A C function: uses r0..r3 only.
    src_lines += ['.align 4', 'gfree:', 'tst r4,r4', 'bt gf_ed', 'mov.l L_gf_ent,r1', 'mov #%d,r2' % GREG_N,
                  STC_SR(3), 'mov r3,r0', 'or #240,r0', LDC_SR(0),
                  'gf_l:', 'mov.l @r1,r0', 'cmp/eq r4,r0', 'bt gf_hit', 'dt r2', 'bf/s gf_l', 'add #%d,r1' % GREG_ESZ,
                  LDC_SR(3),
                  'gf_ed:', 'mov.l L_gf_ed,r0', 'jmp @r0', 'nop',
                  'gf_hit:', 'mov #%d,r0' % GS_RELEASED, 'mov.l r0,@(24,r1)', 'mov.l L_gf_hdr,r2', 'mov.l @(4,r2),r0',
                  'mov.l r0,@(28,r1)', 'mov.l @(20,r2),r0', 'add #1,r0', 'mov.l r0,@(20,r2)', LDC_SR(3), 'rts', 'nop',
                  '.align 4', 'L_gf_ent: .long %#x' % gent, 'L_gf_hdr: .long %#x' % greg,
                  'L_gf_ed: .long %#x' % EDBFREE_700]
    # gfree_a: A_free3's grid word (GFREE_A3).  A registered conv -> gfree's hit path
    # (RELEASED, stamp = PASS); anything else -> nothing freed, counted at header +0x20 (0 is not counted): with flag -2
    # that word only ever gets a registered conv, a grid_conv buffer (static: edbfree rejects it, and logs) or a conv
    # the sweep already freed / is freeing (a second A_free3 of the same grid) - which edbfree must never see again.
    # A C function: uses r0..r3 only.
    src_lines += ['.align 4', 'gfree_a:', 'tst r4,r4', 'bt gfa_rt', 'mov.l L_gfa_ent,r1', 'mov #%d,r2' % GREG_N,
                  STC_SR(3), 'mov r3,r0', 'or #240,r0', LDC_SR(0),
                  'gfa_l:', 'mov.l @r1,r0', 'cmp/eq r4,r0', 'bt gf_hit', 'dt r2', 'bf/s gfa_l', 'add #%d,r1' % GREG_ESZ,
                  'mov.l L_gfa_hdr,r2', 'mov.l @(32,r2),r0', 'add #1,r0', 'mov.l r0,@(32,r2)', LDC_SR(3),
                  'gfa_rt:', 'rts', 'nop', '.align 4', 'L_gfa_ent: .long %#x' % gent, 'L_gfa_hdr: .long %#x' % greg]
    R('mirror: %d words core -> deck, the %d-byte tail merged both ways' % (len(to_deck), tn))
    shims = {}
    for t7, m in sorted(api.items()):
        if t7 in (OLD_INIT, OLD_INIT2):
            continue
        name = 'api_%08x' % t7
        shims[t7] = name
        src_lines += ['.align 4', name + ':', 'sts.l pr,@-r15', 'mov.l L_sy_%s,r0' % name, 'jsr @r0', 'nop',
                      'lds.l @r15+,pr', 'mov.l L_old_%s,r0' % name]
        for r in (4, 5, 6, 7):
            src_lines += ['cmp/eq r0,r%d' % r, 'bf %s_n%d' % (name, r), 'mov.l L_new_%s,r%d' % (name, r),
                          '%s_n%d:' % (name, r)]
        src_lines += ['mov.l L_to_%s,r0' % name, 'jmp @r0', 'nop', '.align 4',
                      'L_old_%s: .long %#x' % (name, OLD_CTX), 'L_new_%s: .long %#x' % (name, new_ctx),
                      'L_to_%s: .long %#x' % (name, C(m)), 'L_sy_%s: .long mirror_sync' % name]
    # the 'no track' answer for GETTRACK's backward callers (GT_NEW: bytes 00 01 02 00 and
    # id -1 into param_4, r0 0, no request); last, so no other shim label moves; only with MK2CORE_BACKWALK=0 (the
    # default leaves those callers on the real GETTRACK and the image has no gt_none)
    if GT_INERT:
        src_lines += ['.align 4', 'gt_none:'] + ['.word %#06x' % h for h in GT_NEW]
    # the IRQ0 (DSP HINT) routine; last, so no other shim label moves.  A C routine called by the
    # kernel's interrupt stub (r4 = exinf 0): r0 / r1 only
    src_lines += ['.align 4', 'hint_ack:', 'mov.l L_hintpic,r1', 'mov.l @r1,r0', 'or #4,r0', 'mov.l r0,@r1', 'rts',
                  'mov.l @r1,r0', '.align 4', 'L_hintpic: .long %#x' % HPIC]
    # MK2CORE_SLOT9: rn9_w1..5 / rn9_fill / the predicates / the stashes / sync_08d2e214 /
    # sync_08d4b0bc (slot9.py); after hint_ack, so no earlier shim label moves for them
    if SLOT9_ON:
        src_lines += slot9.routines(rn9, t9, ram8['mra'])
    # MK2CORE_LIST8: l8_pass (list8.py), last of all, so no other shim label moves
    if OWN8 and LIST8_ON:
        src_lines += list8.routines(l8)
    for l in src_lines:
        if l.endswith(':') or ': ' not in l:
            asm.src(l)
        else:
            lab, rest = l.split(': ', 1)
            asm.src(lab + ':')
            asm.src(rest)
    code = asm.assemble()
    assert len(code) <= SHIM_SIZE, 'shim area too small (%#x > %#x)' % (len(code), SHIM_SIZE)
    out[shim_base - B:shim_base - B + len(code)] = code
    L = asm.labels
    for np, name in pending:
        p32(out, np, B, L[name])
    # IRQ0 = the DSP's HINT: the stock thunk's pool word -> hint_ack (the 700 DspIsr is zeroed)
    assert struct.unpack_from('<4I', out, HINT_DESC - B)[2:] == (0x30, HINT_THUNK), 'IRQ0 ISR descriptor changed'
    assert struct.unpack_from('<3H', out, HINT_THUNK - B) == HINT_THUNK_OPS, 'IRQ0 thunk changed'
    assert (HINT_THUNK & ~3) + 4 + 4 * (HINT_THUNK_OPS[0] & 0xff) == HINT_LIT
    assert u32(out, HINT_LIT, B) == HINT_ISR_700 and lo7 <= HINT_ISR_700 < hi7 and \
        not any(out[HINT_ISR_700 - B:HINT_ISR_700 - B + 0x18]), 'IRQ0 pool word: not the zeroed 700 DspIsr'
    assert L['hint_ack'] % 4 == 0 and struct.unpack_from('<6H', out, L['hint_ack'] - B)[1:] == (
        0x6012, 0xcb04, 0x2102, 0x000b, 0x6012)
    # MK2CORE_HINTISR=mk2: the copied MK2 DspIsr instead (see HINTISR_ENV)
    hint_isr = C(MK2_DSPISR)
    if HINTISR_MK2:
        tid = RAM(MK2_ISR_TID)
        assert hint_isr is not None and hint_isr % 4 == MK2_DSPISR % 4 == 0, 'MK2 DspIsr %#x not copied 4-aligned' % MK2_DSPISR
        assert tuple(fm.u16(MK2_DSPISR + 2 * i) for i in range(MK2_DSPISR_N)) == MK2_DSPISR_OPS and \
            struct.unpack_from('<%dH' % MK2_DSPISR_N, out, hint_isr - B) == MK2_DSPISR_OPS, 'copied DspIsr != the MK2\'s'
        assert fm.u32(MK2_DSPISR + 0x20) == MK2_ISR_TID and tid is not None and u32(out, hint_isr + 0x20, B) == tid, \
            'copied DspIsr pool +0x20: not the relocated task-id word %s' % (tid and hex(tid))
        assert u32(out, hint_isr + 0x24, B) == ISR_IWUP_700 == f7.u32(HINT_ISR_700 + 0x2c), \
            'copied DspIsr pool +0x24: not the stock 700 DspIsr\'s iwup_tsk literal'
        # the task the ISR wakes: the copied init's `mov.l r0,@r14` (the acre_tsk result) with r14 from MK2_TID_INIT[1]
        ld, lit, st = MK2_TID_INIT
        assert fm.u16(ld) == 0xde00 | ((lit - ((ld & ~3) + 4)) // 4) and fm.u32(lit) == MK2_ISR_TID and \
            fm.u16(st) == 0x2e02 and u32(out, C(lit), B) == tid and \
            struct.unpack_from('<H', out, C(ld) - B)[0] == fm.u16(ld) and \
            struct.unpack_from('<H', out, C(st) - B)[0] == 0x2e02, 'the copied init\'s task-id store changed'
        p32(out, HINT_LIT, B, hint_isr)
        refs = [B + 4 * i for i, (w_,) in enumerate(struct.iter_unpack('<I', out[:len(out) & ~3]))
                if w_ < 0xc0000000 and phys(w_) in (hint_isr, L['hint_ack'])]
        assert refs == [HINT_LIT], 'copied DspIsr / hint_ack referrers: %s' % [hex(x) for x in refs]
        R('TR-25 (MK2CORE_HINTISR=mk2): IRQ0 (DSP HINT) thunk %#x pool word %#x: %#x -> the copied MK2 DspIsr %#x (HPIC |= 4, '
          'iwup_tsk %#x on the task id at %#x = tsk_DJcontDspIsr); hint_ack %#x assembled, unreferenced' % (
              HINT_THUNK, HINT_LIT, HINT_ISR_700, hint_isr, ISR_IWUP_700, tid, L['hint_ack']))
    else:
        p32(out, HINT_LIT, B, L['hint_ack'])
        R('T4-0: IRQ0 (DSP HINT) thunk %#x pool word %#x: %#x -> hint_ack %#x (HPIC |= 4 + read back only; the 700 DspIsr '
          'was zeroed with the core)' % (HINT_THUNK, HINT_LIT, HINT_ISR_700, L['hint_ack']))
    if GT_INERT:
        assert struct.unpack_from('<9H', out, L['gt_none'] - B) == GT_NEW
        for pc in GT_INERT:
            pw = C(GT_CALLERS[pc])
            assert u32(out, pw, B) == C(GT_STUB)
            p32(out, pw, B, L['gt_none'])
        assert struct.unpack_from('<9H', out, C(GT_STUB) - B) == GT_OLD
        R('GETTRACK backward callers %s: pool words %s -> gt_none %#x (MK2CORE_BACKWALK=0: reverse play stops at 0:00)'
          % (' '.join('%#x' % C(p) for p in GT_INERT), ' '.join('%#x' % C(GT_CALLERS[p]) for p in GT_INERT), L['gt_none']))
    elif FWD_ON:
        assert 'gt_none' not in L and all(u32(out, C(GT_CALLERS[pc]), B) == C(GT_STUB) for pc in GT_BACK)
        assert struct.unpack_from('<9H', out, C(GT_STUB) - B) == GT_OLD
        R('GETTRACK backward callers %s (pool words %s): on GETTRACK %#x (MK2CORE_BACKWALK=1, T3-17 backward half: the '
          'previous list track pre-decoded behind a track start, reverse crossing / &4 as the stock 700)' % (
              ' '.join('%#x' % C(p) for p in GT_BACK), ' '.join('%#x' % C(GT_CALLERS[p]) for p in GT_BACK), C(GT_STUB)))

    # the beat grid the MK2 DJcont takes from the DB record (record+0x7c) -> grid_conv: 0x0932b054 `mov #124,r0 ;
    # mov.l @(r0,r14),r5` becomes `bsr gridfix ; nop`, gridfix sits in the dead (unreferenced) MK2 function 0x0932af08
    GF_AT, GF_STUB = 0x0932b054, 0x0932af08
    assert fm.u16(GF_AT) == 0xe07c and fm.u16(GF_AT + 2) == 0x05ee, 'gridfix site changed'
    # the dead MK2 function runs up to the next entry 0x0932af52 (not only the stub's 0x30 bytes)
    assert all(a not in tr.code for a in range(GF_STUB, GF_STUB + 0x4a, 2)), 'gridfix stub area is live code'
    assert GF_STUB + 0x4a in tr.code and GF_STUB + 0x4a in fm.fn, 'gridfix: 0x0932af52 is no longer the next entry'
    ga = Asm(C(GF_STUB))
    # -> gc_off: gc_own (the owned grid per reply; grid_conv is its fallback) + the record's GRID offset
    for l in ['sts.l pr,@-r15', 'mov #124,r0', 'mov.l @(r0,r14),r4', 'mov.l L_gc,r0', 'jsr @r0', 'nop', 'mov r0,r5',
              'lds.l @r15+,pr', 'rts', 'nop', '.align 4', 'L_gc:', '.long %#x' % L['gc_off']]:
        ga.src(l)
    gcode = ga.assemble()
    assert len(gcode) <= 0x30
    out[C(GF_STUB) - B:C(GF_STUB) - B + len(gcode)] = gcode
    # the MK2 function's tail after the stub (0x0932af20..0x0932af52) can never run its own logic
    # (its entry is the stub now; entered, it would pop a frame it never pushed): zeros, so a stray entry is a clean
    # illegal-instruction exception, and its only literal 0x0932b14c (MK2 0x0958bca0, read by 0x0932af36 only) zero too
    assert len(gcode) == 0x18, 'gridfix stub is %d bytes, the tail zeroing assumes 24' % len(gcode)
    out[C(GF_STUB) + len(gcode) - B:C(GF_STUB) + 0x4a - B] = bytes(0x4a - len(gcode))
    GF_LIT = 0x0932b14c
    gf_rd = [pc for pc in range((GF_LIT - 1024 - 4) & ~1, GF_LIT, 2)
             if fm.u16(pc) >> 12 == 0xd and (pc & ~3) + 4 + (fm.u16(pc) & 0xff) * 4 == GF_LIT]
    assert GF_LIT not in tr.pool32 and fm.u32(GF_LIT) == 0x0958bca0 and gf_rd == [0x0932af36], \
        'gridfix tail literal %#x: readers %s' % (GF_LIT, [hex(x) for x in gf_rd])
    assert u32(out, C(GF_LIT), B) == 0x0958bca0, 'gridfix tail literal changed before s20'
    p32(out, C(GF_LIT), B, 0)
    d = (C(GF_STUB) - (C(GF_AT) + 4)) // 2
    assert -2048 <= d < 2048
    struct.pack_into('<HH', out, C(GF_AT) - B, 0xb000 | (d & 0xfff), 0x0009)
    R('beat grid conversion hooked at %#x (stub %#x -> gc_off %#x -> gc_own %#x, the record\'s GRID offset +%#x -> '
      'grid +%#x; MK2 tail %#x..%#x + literal %#x zero), fallback buffers %#x / %s' % (
          C(GF_AT), C(GF_STUB), L['gc_off'], L['gc_own'], GRID_REC_OFF, GRID_HDR_OFF, C(GF_STUB) + len(gcode),
          C(GF_STUB) + 0x4a, C(GF_LIT),
                            grid_buf[0], grid_buf[1] if grid_buf[1] == 'pool' else hex(grid_buf[1])))
    # the copied core's frees of a grid handle -> gfree (GFREE_LITS, found by their MK2 addresses); the edbfree and
    # edbmalloc gc_own / the sweep / gfree call are the ones the transplant maps the MK2's to
    assert emap.get(EDBFREE_MK2) == EDBFREE_700, 'edbfree mapping: %s' % emap.get(EDBFREE_MK2)
    assert emap.get(fm.u32(EDBMALLOC_LIT)) == EDBMALLOC_700 and u32(out, C(EDBMALLOC_LIT), B) == EDBMALLOC_700, \
        'edbmalloc mapping'
    assert {base for base, cnt in GREF_POOLS} <= {v for pc, pa, sz, v in fm.fn[MK2_INIT]['l']}, 'AnaMgr pool bases'
    assert GREF_POOLS[-1][0] + GREF_POOLS[-1][1] * ANA_ESZ == BSS['mk2'][1], 'AnaMgr pools: not up to the .bss end'
    assert f7.u32(0x08cfa03c) == GREF_DECK - 0x3c and f7.u16(0x08cf9efa) == 0x06ee and f7.u16(0x08cf9efc) == 0x176f, \
        'status publish: 700 +0x3a8 -> 0x0a8be614 + 0x3c'
    # (A_free3's word -> gfree_a, the failed-open words -> gfree)
    gfree_at, gfree_a_at = [], None
    for a in GFREE_LITS:
        na = C(a)
        assert fm.u32(a) == EDBFREE_MK2 and na is not None and u32(out, na, B) == EDBFREE_700, 'gfree site %#x' % a
        p32(out, na, B, L['gfree_a'] if a == GFREE_A3 else L['gfree'])
        gfree_at.append(na)
        if a == GFREE_A3:
            gfree_a_at = na
    R('owned grids: registry %#x (%d x %#x + %#x header), gc_own %#x, sweep %#x (%d reference words), gfree_a %#x at '
      '%#x, gfree %#x at %s' % (greg, GREG_N, GREG_ESZ, GREG_HDR, L['gc_own'], L['go_sweep'], len(gref), L['gfree_a'],
                                gfree_a_at, L['gfree'], ' '.join('%#x' % a for a in gfree_at if a != gfree_a_at)))

    if PRE8:
        # the reply routine's entry (also reached by bsr) -> ack_wrap: `mov.l @(+8),r0 ; jmp @r0 ; nop ; nop ; .long`
        assert [fm.u16(ACK_FN + i) for i in range(0, 12, 2)] == [0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x7ff8, 0xd136]
        assert fm.u32(ACK_LIT) == 0x0958bb68 and C(ACK_FN) % 4 == 0
        struct.pack_into('<HHHHI', out, C(ACK_FN) - B, 0xd001, 0x402b, 0x0009, 0x0009, L['ack_wrap'])
        R('PRE8: reply routine %#x hooked -> ack_wrap %#x, state at %#x' % (C(ACK_FN), L['ack_wrap'], p8))
        # the carry-over hook: hc4's VAR_COHOOK (0 in its image) -> co_hook; its guards run with carry
        # off too (co_touch / co_win / pe_jump)
        assert u32(out, hc4['cohook'], B) == 0 and u32(out, hc4['foreign'], B) == 0, 'VAR_COHOOK / VAR_FOREIGN not 0'
        p32(out, hc4['cohook'], B, L['co_hook'])
        R('carry-over: VAR_COHOOK %#x -> co_hook %#x, state %#x..%#x, carry %s%s' % (
            hc4['cohook'], L['co_hook'], co, co + pre8.CO_SIZE,
            'on' if carry else ('off (MK2CORE_CARRY=0)' if CARRY_ENV != '1' else 'off (the 8 hot cues overview markers run)'),
            ', FLAC tracks too' if carryflac else (', not for FLAC tracks' if carry else '')))
    if hc4:
        # hc4's eng_jump (3-slot LRU, registers on a miss) -> pe_jump: `mov.l @(+n),r0 ; jmp @r0 ; nop ; .long`
        ej = hc4['eng_jump']
        assert u32(out, ej, B) == 0x2f962f86, 'eng_jump entry changed'   # mov.l r8,@-r15 ; mov.l r9,@-r15
        lit = (ej + 6 + 3) & ~3
        disp = (lit - ((ej & ~3) + 4)) // 4
        struct.pack_into('<HHH', out, ej - B, 0xd000 | disp, 0x402b, 0x0009)
        p32(out, lit, B, L['pe_jump'])
        R('hc4: eng_jump %#x -> pe_jump %#x (cue model %#x / %#x)' % (ej, L['pe_jump'], hc4['mask'], hc4['mstab']))
        # hc4's lru_victim: under P8 rec_cue records straight into the letter's slot and never calls it; it is
        # zero-filled with hc4's other dead stock-DSP paths (own8.retire_hc4, below)
        lv = hc4['lru_victim']
        assert u32(out, lv, B) & 0xffffff00 == 0x6212d100, 'lru_victim entry changed'   # mov.l lv_slotuse,r1 ; mov.l @r1,r2
        # hc4's eng_hook on the deck's command poster keeps 0x16 / 0x17
        # templates for eng_jump's register-on-miss (replaced by pe_jump above) and reg_ack_wrapper on the press state
        # machine's three reply literals acts only on registrations eng_jump made (VAR_MYREG): on route B both are dead,
        # yet eng_hook would run for every deck command. Their stock bytes go back (asserted against the stock 700 app).
        if hc4.get('eng_hook') and hc4.get('reg_ack_wrapper'):
            f7 = FW('700')
            POSTER = 0x08d2eaba
            got = [struct.unpack_from('<H', out, POSTER - B + 2 * i)[0] for i in range(3)]
            assert got == [0xd001, 0x402b, 0x0009] and u32(out, POSTER + 6, B) == hc4['eng_hook'], 'poster entry: not eng_hook'
            out[POSTER - B:POSTER - B + 10] = f7.d[POSTER - B:POSTER - B + 10]
            assert [f7.u16(POSTER + 2 * i) for i in range(5)] == [0x2fd6, 0x2fe6, 0x4f22, 0x7ffc, 0xd17d]
            for a in (0x08d302c4, 0x08d307f0, 0x08d309c8):
                assert u32(out, a, B) == hc4['reg_ack_wrapper'] and f7.u32(a) == 0x08d30ec6, 'press literal %#x' % a
                p32(out, a, B, 0x08d30ec6)
            R('hc4: eng_hook off the poster %#x and reg_ack_wrapper off the press literals (stock bytes back)' % POSTER)
    # hc4's dead stock-DSP paths: 8 VAR_P8 / SLOT* gates folded (own8.HC4_FOLDS), the dead ranges zero-filled (own8.py
    # HC4_DEAD), before own8.apply, which skips them in its literal scan (ej_decklist and rec_pump's rp_padst are not
    # relocated)
    hc4_dead = own8.retire_hc4(out, B, hs, R) if OWN8 else []
    own8_info = None
    if OWN8:
        # every hot cue its own deck slot: the deck's per-slot tables -> 9 slots, its loops / checks -> slots 1..8, the
        # key step -> 8 keys, the cue list of E..H, REC into the letter's slot, the MK2 jump subcommands, the deck
        # processor / record task for hot 4..8 (own8.py)
        changed8, reloc8 = own8.apply(out, B, open(src, 'rb').read(), ram8, L, hs, [(lo7, hi7), DSP700] + hc4_dead, R,
                                      gate)
        own8_info = {'ram': ram8, 'changed': changed8, 'reloc': sorted(reloc8), 'gate': gate}
    # MK2CORE_SHADOWFIX: builds without co_ldhook (carry off): the 0x40f handler's pool word ->
    # sync_08d3a0ec (carry builds: co_ldhook's literal L_lhfn, pre8.routines above)
    ldsync = None
    if SHADOWFIX_ON:
        if 'co_ldhook' in L:
            ldsync = {'pool': LDSYNC_POOL, 'pool_value': u32(out, LDSYNC_POOL, B), 'via': 'co_ldhook'}
        else:
            assert u32(out, LDSYNC_POOL, B) == LDSYNC_FN, 'F1: pool %#x changed' % LDSYNC_POOL
            p32(out, LDSYNC_POOL, B, L['sync_%08x' % LDSYNC_FN])
            ldsync = {'pool': LDSYNC_POOL, 'pool_value': u32(out, LDSYNC_POOL, B), 'via': 'pool'}
        R('F1 (T4-10e): the 0x40f load start %#x behind sync_08d3a0ec %#x (%s)' % (
            LDSYNC_FN, L['sync_%08x' % LDSYNC_FN], ldsync['via']))
    # MK2CORE_SLOT9: the renew writers / predicates / stashes / LEAD2 / F2' / A3 sync / the gate
    slot9_sites = slot9_sync = None
    if SLOT9_ON:
        slot9_sites, slot9_sync = slot9.apply(out, B, L, R, t9)
    # MK2CORE_LIST8: the GUI deck-slot list 8 entries: 19 pool words, 5 immediates, the pass
    list8_info = None
    if LIST8_ON:
        list8_info = list8.apply(out, B, L, R, l8, ram8)
    # the MP4 area (MP4_LIT_*): the base word keeps its relocation (into the statics copy), the sizes are 0 until the
    # init shim's mp4_set has the pool block
    for a in MP4_LIT_BASE:
        assert fm.u32(a) == MP4_BASE and u32(out, C(a), B) == RAM(MP4_BASE), 'MP4 base word %#x changed' % a
    for lits, v in ((MP4_LIT_AAC, MP4_AAC), (MP4_LIT_ALAC, MP4_ALAC_MK2)):
        for a in lits:
            assert fm.u32(a) == v and u32(out, C(a), B) == v, 'MP4 size word %#x changed' % a
            p32(out, C(a), B, 0)
    alac_len_info = None                           # (MK2CORE_ALAC=1 only: the file info's MP4 length hook)
    if ALACV:
        # the 700 file info's MP4 length -> alac_len (INFO_LEN_*): its two pool words, after checking the code around
        # them is the stock one (the stsd handler's codec 5 / packet-size stores, the calls, the info block in r5)
        lo7c, hi7c = f7.core
        assert not any(lo7c <= a < hi7c for a in INFO_LEN_LITS + INFO_LEN_USERS), 'file-info code in the dead core'
        for lit, user in zip(INFO_LEN_LITS, INFO_LEN_USERS):
            w = struct.unpack_from('<H', out, user - B)[0]
            assert u32(out, lit, B) == INFO_LEN_FN and w >> 12 == 0xd and (user & ~3) + 4 + (w & 0xff) * 4 == lit, \
                'file-info length call %#x / pool word %#x changed' % (user, lit)
            assert struct.unpack_from('<H', out, user + 2 - B)[0] == 0x430b, 'jsr @r3 after %#x' % user
            users = [a for a in range(lit - 1024, lit, 2) if struct.unpack_from('<H', out, a - B)[0] >> 12 == 0xd and
                     (a & ~3) + 4 + (struct.unpack_from('<H', out, a - B)[0] & 0xff) * 4 == lit]
            assert users == [user], 'pool word %#x has other users %s' % (lit, users)
        assert [struct.unpack_from('<H', out, a - B)[0] for a in (0x08c56208, 0x08c5621c, 0x08c5622a, 0x08c5622e,
                                                                   0x08c56234)] == [0xea88, 0x6aac, 0x65c3, 0x35ac,
                                                                                    0x8d2a], 'file-info r5 set-up'
        assert [struct.unpack_from('<H', out, a - B)[0] for a in (0x08b2d5f0, 0x08b2d5f6, 0x08b2d5fc, 0x08b2d618,
                                                                   0x08b2d61c)] == [0xe048, 0xe105, 0x0416, 0xe04c,
                                                                                    0x05d6], 'stsd handler changed'
        for lit in INFO_LEN_LITS:
            p32(out, lit, B, L['alac_len'])
        alac_len_info = {'fn': INFO_LEN_FN, 'lits': list(INFO_LEN_LITS), 'users': list(INFO_LEN_USERS),
                         'wrapper': L['alac_len']}
        R('ALAC: the 700 file info\'s MP4 length calls %s -> alac_len %#x (codec 5: count x packet size / 1024)'
          % (' '.join('%#x' % a for a in INFO_LEN_USERS), L['alac_len']))
    mp4_info = {'base': [C(a) for a in MP4_LIT_BASE], 'aac': [C(a) for a in MP4_LIT_AAC],
                'alac': [C(a) for a in MP4_LIT_ALAC], 'aac_size': MP4_AAC, 'alac_size': MP4_ALAC if ALACV else 0,
                'blk': MP4_BLK, 'set': L['mp4_set'], 'pool': mp4_w}
    R('MP4 area: %#x bytes of an OS pool block (%s), set by mp4_set %#x into the words %s; AAC %#x, ALAC %s (MK2 %#x)'
      % (MP4_BLK, 'own pool, address at %#x' % mp4_w,
         L['mp4_set'], ' '.join('%#x' % C(a) for a in MP4_LIT_BASE + MP4_LIT_AAC + MP4_LIT_ALAC), MP4_AAC,
         '%#x' % MP4_ALAC if ALACV else '0 (no ALAC decoder: refused)', MP4_ALAC_MK2))
    flac_info = None
    if FLACV:
        flac_info = {'copy': [[lo, hi] for lo, hi in FLAC_COPY], 'heap_words': fl_w, 'heap_off': MP4_BLK +
                     ((GRID_SZ + 15) & ~15), 'heap_size': FLAC_HEAP, 'sbrk': L['flac_sbrk'],
                     'block': MP4_BLK + ((GRID_SZ + 15) & ~15) + FLAC_HEAP,
                     'private': [[lo, hi, RAM(lo)] for lo, hi in manual.PRIVATE_FLAC], 'alac': ALACV}
        R('FLAC (MK2CORE_FLAC): %d spans copied, the OS pool block %#x B (MP4 %#x + grid 1 %#x + heap %#x), heap words '
          '%#x, flac_sbrk %#x, %d private statics at the RAM end' % (len(FLAC_COPY), flac_info['block'], MP4_BLK,
                                                                     (GRID_SZ + 15) & ~15, FLAC_HEAP, fl_w,
                                                                     L['flac_sbrk'], len(manual.PRIVATE_FLAC)))

    # the deck's command poster copies each command with memcpy (pool word 0x08d2ecc8, read only by 0x08d2eaba)
    assert u32(out, 0x08d2ecc8, B) == 0x08e1d2e0
    p32(out, 0x08d2ecc8, B, L['msg_copy'])

    # the 700 vfs layer asks whether the calling task is a DJcont task (0x08de5fca: ids at 0x09d2825c (+0, +8) and
    # 0x09d289f0); the MK2 twin 0x0956fcae reads 0x0b5e3fd0 / 0x0b5e4780 the same way
    xref = {'ctx': [], 'api': {}, 'api_words': [], 'init': {}, 'init_words': []}   # (exported below)
    for a, old, new in ((0x08de6068, 0x09d2825c, 0x0b5e3fd0), (0x08de606c, 0x09d289f0, 0x0b5e4780)):
        assert u32(out, a, B) == old
        p32(out, a, B, RAM(new))
        xref['ctx'].append([a, old, new])

    # every literal word in the 700 image that points at an API entry -> its shim (skip the old core: dead)
    patched = collections.Counter()
    img_end = B + len(open(src, 'rb').read())
    for a in range(B, img_end - 3, 4):
        if lo7 <= a < hi7:
            continue
        v = u32(out, a, B)
        p = phys(v)
        if p in shims and v in (p, p | 0x80000000, p | 0xa0000000):
            p32(out, a, B, keep_mirror(v, L[shims[p]]))
            patched[p] += 1
            xref['api_words'].append(a)
    xref['api'] = {'%#x' % p: L[shims[p]] for p in shims}
    missing = [hex(t) for t in shims if not patched[t]]
    R('API literal words redirected:', sum(patched.values()), 'entries without a literal user:', missing)
    # bsr into an API entry from outside the old core would bypass the shim
    for e in f7.fn:
        if lo7 <= e < hi7:
            continue
        for c in f7.fn[e]['c']:
            if c in shims and c not in [phys(v) for pc, pa, sz, v in f7.fn[e]['l']]:
                R('WARNING: %#x calls API %#x without a literal (bsr?)' % (e, c))

    # FUN_08ddf382 = the per-packet callback of the 700's USB Audio Class
    # streaming OUT pipe 1 (the 700 as a computer's sound card): the stub 0x08ddf0a2, which FUN_08ddefc8 puts in the BRDY
    # table 0x096041e0 when the host selects a non-zero alternate setting, reaches it by `bra`.  Its five pool words call
    # the 700 HPI accessors 0x08bf5c32.. inside the zeroed old core (DEAD_STOCK lists them as OPEN): without the
    # redirect the first audio packet would jump into zeros / our RAM block.  The MK2 twin 0x09563eac calls the MK2 accessors 0x0931e0a0..
    # directly: (n, value) only, no context argument, so no api_ shim (no mirror_sync per packet in the interrupt either).
    # Their copies are route B fixed-field accessors (routeb.py translates their literals to the 700 twins' 0x11837bc0..).
    # The 700's busy-flag log branch (0x08be0a28, live stock code) stays; the DSP sees the same mailbox writes.
    # {pool word: (stock 700 accessor, the MK2 twin)}: flag read, +0x2c, +4, +8, flag = 1
    DF_WORDS = {0x08ddf464: (0x08bf5c5a, 0x0931e0c8), 0x08ddf470: (0x08bf5d1c, 0x0931e140),
                0x08ddf474: (0x08bf5ccc, 0x0931e0f0), 0x08ddf478: (0x08bf5cf4, 0x0931e118),
                0x08ddf47c: (0x08bf5c32, 0x0931e0a0)}
    xref['df'] = {}
    for a, (t7, m) in sorted(DF_WORDS.items()):
        cm = C(m)
        assert f7.u32(a) == t7 and u32(out, a, B) == t7, 'USB pipe-1 callback pool word %#x changed' % a
        assert lo7 <= t7 < hi7 and not any(out[t7 - B:t7 - B + 0x28]), 'stock accessor %#x not in the zeroed core' % t7
        assert cm is not None and cm % 2 == 0, 'MK2 accessor %#x not copied' % m
        for i in range(20):                     # 0x28 bytes, rts + delay slot last: opcode for opcode the 700 twin's
            h7, hm, hc = f7.u16(t7 + 2 * i), fm.u16(m + 2 * i), struct.unpack_from('<H', out, cm + 2 * i - B)[0]
            assert hc == hm, 'copy of the MK2 accessor %#x changed at +%#x' % (m, 2 * i)
            if h7 >> 12 == 0xd:                 # mov.l @(disp,pc),Rn: same register, the same shared-block offset
                assert hm >> 8 == h7 >> 8, 'accessor %#x / %#x: literal load into another register' % (t7, m)
                l7 = f7.u32((t7 + 2 * i & ~3) + 4 + (h7 & 0xff) * 4)
                lm = fm.u32((m + 2 * i & ~3) + 4 + (hm & 0xff) * 4)
                assert l7 - 0x11837ba0 == lm - 0x11837620 < 0xfc, 'accessor %#x / %#x: DSP word %#x / %#x' % (t7, m, l7, lm)
            else:
                assert h7 == hm, 'accessor %#x / %#x differ at +%#x: %04x / %04x' % (t7, m, 2 * i, h7, hm)
        assert f7.u16(t7 + 0x24) == fm.u16(m + 0x24) == 0x000b, 'accessor %#x / %#x: no rts at +0x24' % (t7, m)
        p32(out, a, B, cm)
        xref['df']['%#x' % a] = cm
    R('OPEN-USB: FUN_08ddf382 (USB audio pipe-1 callback) pool words %s -> the copied MK2 accessors %s (MK2 0x09563eac\'s '
      'calls; the 700 twins %s were in the zeroed core)' % (
          ' '.join('%#x' % a for a in sorted(DF_WORDS)), ' '.join('%#x' % C(DF_WORDS[a][1]) for a in sorted(DF_WORDS)),
          ' '.join('%#x' % DF_WORDS[a][0] for a in sorted(DF_WORDS))))

    # the deck's sync phase shift: DESC_POOL -> the MK2 ctx (see DESC_POOL above)
    assert f7.u32(DESC_POOL) == OLD_CTX and fm.u32(MK2_DESC_POOL) == MK2_CTX, 'DESC_POOL / its MK2 twin changed'
    for img_, pool_, want_ in ((out, DESC_POOL, DESC_USERS), (fm.d, MK2_DESC_POOL, MK2_DESC_USERS)):
        got_ = {}
        for pc in range(pool_ - 4 - 255 * 4 & ~1, pool_, 2):     # (mov.l @(disp,pc): disp 0..255, forward only)
            op = struct.unpack_from('<H', img_, pc - B)[0]
            if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 == pool_:
                got_[pc] = (op >> 8) & 15
        assert got_ == want_, 'DESC_POOL users %#x: %s' % (pool_, {hex(k): v for k, v in got_.items()})
    assert struct.unpack_from('<H', out, DESC_LOAD[0] - B)[0] == DESC_LOAD[1] == fm.u16(0x0948ffe4), 'descriptor load'
    for pc, (lit, t7) in list(DESC_CALLS.items()) + [(None, DESC_HELPER)]:
        assert f7.u32(lit) == t7 and t7 in shims and u32(out, lit, B) == L[shims[t7]], 'DESC_POOL call %#x' % lit
    assert u32(out, DESC_POOL, B) == OLD_CTX, 'DESC_POOL changed before T4-10b'
    if DESCFIX_ON:
        p32(out, DESC_POOL, B, new_ctx)
        xref['ctx'].append([DESC_POOL, OLD_CTX, MK2_CTX])
    R('deck sync phase shift (T4-10b): FUN_08d41db8\'s context pool word %#x (users %s) %s' % (
        DESC_POOL, ' '.join('%#x r%d' % kv for kv in sorted(DESC_USERS.items())),
        '-> the MK2 ctx %#x (the descriptor its state 4 writes command 8 into = the engine\'s, as the MK2\'s %#x)' % (
            new_ctx, MK2_DESC_POOL) if DESCFIX_ON else 'kept the 700 ctx (MK2CORE_DESCFIX=0: the command goes to the shadow)'))

    # NB_FILL / NB_SKIP: a next list track that fails to open = no next track
    nb_done = []
    for site, old, tgt in (NB_FILL, NB_SKIP):
        cs_, ct_ = C(site), C(tgt)
        assert cs_ is not None and ct_ is not None and ct_ - cs_ == tgt - site, 'NB %#x: not in one span' % site
        assert fm.u16(site) == old and struct.unpack_from('<H', out, cs_ - B)[0] == old, 'NB %#x: MK2 / copy changed' % site
        assert fm.u16(tgt) == NB_FIRST and struct.unpack_from('<H', out, ct_ - B)[0] == NB_FIRST, 'NB target %#x' % tgt
        if NBNONE_ON and FWD_ON:
            struct.pack_into('<H', out, cs_ - B, bra16(cs_, ct_))
            nb_done.append([cs_, old, bra16(cs_, ct_), ct_])
    R('next list track that fails to open (E-8305 / E-8302 on a playable track, 2026-11-28): %s' % (
        'fill walk %#x and no-file skip %#x -> their no-next-track paths %#x / %#x (MK2CORE_NBNONE=1)' % (
            C(NB_FILL[0]), C(NB_SKIP[0]), C(NB_FILL[2]), C(NB_SKIP[2])) if nb_done
        else 'the MK2\'s error branches (MK2CORE_NBNONE=0 or MK2CORE_FWDWALK=0)'))

    # boot: the two init calls
    n_init = 0
    for a in range(B, img_end - 3, 4):
        if lo7 <= a < hi7:
            continue
        v = u32(out, a, B)
        if phys(v) == OLD_INIT and v in (OLD_INIT, OLD_INIT | 0x80000000, OLD_INIT | 0xa0000000):
            p32(out, a, B, keep_mirror(v, L['init_shim'])); n_init += 1; xref['init_words'].append(a)
        elif phys(v) == OLD_INIT2 and v in (OLD_INIT2, OLD_INIT2 | 0x80000000, OLD_INIT2 | 0xa0000000):
            p32(out, a, B, keep_mirror(v, C(MK2_INIT2))); n_init += 1; xref['init_words'].append(a)
    assert n_init == 2, 'init call literals found: %d' % n_init
    xref['init'] = {'%#x' % OLD_INIT: L['init_shim'], '%#x' % OLD_INIT2: C(MK2_INIT2)}

    # ------------------------------------------------------------------ DSP program
    out[dsp_base - B:dsp_base - B + (MK2_DSP[1] - MK2_DSP[0])] = fm.d[MK2_DSP[0] - B:MK2_DSP[1] - B]
    D = lambda a: dsp_base + (a - MK2_DSP[0])
    newp = {0x08c378f8: D(0x08001000), 0x08c37904: D(0x08001010), 0x08c3790c: D(MK2_DSP_DDR_HDR),
            0x08c37918: D(MK2_DSP_DDR_HDR + 0x10)}
    for a, old in UPL_POOL.items():
        assert u32(out, a, B) == old, 'uploader pool %#x is %#x' % (a, u32(out, a, B))
        p32(out, a, B, 0xa0000000 | newp[a])
    for (a, old), new in zip(SIZE_LITS.items(), MK2_DSP_SIZES):
        assert u32(out, a, B) == old
        p32(out, a, B, new)
    assert u32(out, UPLOAD_CALL_LIT, B) == UPLOADER
    p32(out, UPLOAD_CALL_LIT, B, L['dsp_up'])
    R('DSP program %#x..%#x: uploaded once by the startup (literal %#x -> dsp_up), then cleared' % (
        dsp_base, dsp_base + (MK2_DSP[1] - MK2_DSP[0]), UPLOAD_CALL_LIT))
    # the DSP version getter 0x08c373ae reads the L2 header's +2: the running program's (the MK2's)
    assert u32(out, DSP_VER_LIT, B) == 0xa8001000
    p32(out, DSP_VER_LIT, B, 0xa0000000 | D(0x08001000))


    # the whole-image facts the designs require (every 4-aligned word of the output)
    words_ = struct.unpack_from('<%dI' % (len(out) // 4), out, 0)
    def holders(lo_, hi_):
        return [B + 4 * i for i, v in enumerate(words_) if lo_ <= phys(v) < hi_]
    a3lo = RAM(slot9.A3_MK2[0])
    if SLOT9_ON:
        pad = (t9 + slot9.T9_SIZE, t9 + slot9.T9_SIZE + slot9.PAD_SIZE)
        assert not holders(*pad), 'T9 pad: a word points into %#x..%#x: %s' % (pad + (holders(*pad),))
        assert not holders(t9 - 0x18, t9), 'T9[-1] (P-NEG b): a word points into %#x..%#x' % (t9 - 0x18, t9)
        assert not holders(a3lo, a3lo + 4), 'A3: a word still points at the private bytes: %s' % holders(a3lo, a3lo + 4)
        for pool, (fn, sh, what) in slot9_sync.items():
            assert [B + 4 * i for i, v in enumerate(words_) if v == sh] == [pool], '%s: words = the shim' % what
            assert not any(u32(out, nlo + i, B) == fn for (lo, hi), nlo in spans.items()
                           for i in range(0, hi - lo - 3, 4) if (nlo + i) % 4 == 0), '%s: a copied word holds %#x' % (what, fn)
    if SHADOWFIX_ON:
        # FUN_08d3a0ec: only the shim's own literal; the shim: only co_ldhook's literal (carry) or the pool word
        refs_ = [B + 4 * i for i, v in enumerate(words_) if v == LDSYNC_FN]
        assert refs_ == [L['L_sb2_%08x' % LDSYNC_FN]], 'F1: FUN_08d3a0ec referenced by %s' % [hex(x) for x in refs_]
        refs_ = [B + 4 * i for i, v in enumerate(words_) if v == L['sync_%08x' % LDSYNC_FN]]
        assert refs_ == ([L['L_lhfn']] if 'co_ldhook' in L else [LDSYNC_POOL]), 'F1: sync_08d3a0ec users %s' % refs_
    # nothing in the output points into a range zero-filled above (hc4's dead stock-DSP paths,
    # QBV's dead converter): no aligned word, no pc-relative load / mova, no bra / bsr / bt / bf
    # (every halfword of the scan is decoded except the reviewed data words; fw.fall_ins: before each range
    # start only an unconditional branch + delay slot, then pool words, or another fill / QBV's pinned data)
    dscan = (own8.HC4_SCAN if hc4_dead else []) + (QBV_SCAN if qbv_dead else [])
    ddata = {a: v for a, (lb_, v) in own8.HC4_SCAN_DATA.items()} if hc4_dead else {}
    ddata.update(QBV_SCAN_DATA if qbv_dead else {})
    dref = dead_refs(out, hc4_dead + qbv_dead, dscan, data=ddata)
    assert not dref, 'T5-16: references into the zero-filled ranges: %s' % dref[:6]
    dent = (own8.HC4_ENTRY if hc4_dead else []) + (QBV_ENTRY if qbv_dead else [])
    fall = fall_ins(out, hc4_dead + qbv_dead, dent, dscan, data=ddata)
    assert not fall, 'T5-16: code may run into the zero-filled ranges: %s' % fall[:6]
    if hc4_dead or qbv_dead:
        R('T5-16: no word / pc-relative load / branch points into the %d zero-filled ranges, none can be run into' % len(
            hc4_dead + qbv_dead))
    # MK2CORE_FLAC: the FLAC spans' untraced code with stale MK2 literals (fw.FLAC_ZERO): zero-filled in the
    # copy, after every hook.  Each range: inside one FLAC span, no traced byte and no byte of the 8 from a traced mova
    # target, still the MK2's bytes, no traced branch / call / mova / literal / table into it; then fw.flac_zero_check on
    # the output (words: not the input's, the MK2 original's or the staged DSP program's; halfwords: the traced code)
    if FLACV:
        from fw import FLAC_ZERO, flac_zero_check
        prot = traced | {t_ + i for t_ in tr.mova.values() for i in range(0, 8, 2)}
        tjump = {t_ for pc_, k_, t_ in tr.branches} | {t_ for pc_, k_, t_ in tr.calls if t_} | \
            {x for pc_, (ma_, ts_) in tr.tables.items() for x in ts_}
        litv = {phys(fm.u32(p_)) for p_ in tr.pool32}
        for zlo, zhi, zst, zk in FLAC_ZERO:
            assert any(lo <= zlo and zhi <= hi for lo, hi in FLAC_COPY), 'FLAC_ZERO %#x..%#x not in one FLAC span' % (zlo, zhi)
            assert not set(range(zlo, zhi, 2)) & prot, 'FLAC_ZERO %#x..%#x holds traced / mova-constant bytes' % (zlo, zhi)
            assert not any(zlo <= x < zhi for x in tjump | set(tr.mova.values()) | litv), \
                'FLAC_ZERO %#x..%#x: a traced reference into it' % (zlo, zhi)
            n0 = C(zlo)
            assert C(zhi - 2) == n0 + (zhi - 2 - zlo) and bytes(out[n0 - B:n0 - B + (zhi - zlo)]) == fm.d[zlo - B:zhi - B], \
                'FLAC_ZERO %#x..%#x: not the MK2 bytes in one piece before the fill' % (zlo, zhi)
            out[n0 - B:n0 - B + (zhi - zlo)] = bytes(zhi - zlo)
        src_img = open(src, 'rb').read()
        rev = {}
        for (lo_, hi_), n_ in spans.items():
            rev[n_] = (lo_, hi_)
        _sp = sorted((n_, n_ + (hi_ - lo_), lo_) for (lo_, hi_), n_ in spans.items())

        def _inh(a_, v_):
            if a_ - B + 4 <= len(src_img) and struct.unpack_from('<I', src_img, a_ - B)[0] == v_:
                return True
            if dsp_base <= a_ < dsp_end4:            # the C6x program staged for the start-up upload: DSP words
                return True
            for n_, e_, lo_ in _sp:
                if n_ <= a_ < e_ and a_ + 4 <= e_:
                    return fm.u32(lo_ + (a_ - n_)) == v_
            return False
        # (the shims are this stage's assembly: their branches land on their own labels, their literals are words this
        # build wrote - rule 2 - so only the traced MK2 code's copies are decoded)
        code_hw = {C(x) for x in tr.code if C(x) is not None}
        fz_dead, fz_bad = flac_zero_check(out, C, _inh, code_hw, tr.code, tjump)
        assert not fz_bad, 'FLAC_ZERO: %s' % fz_bad[:6]
        flac_info['zero'] = [list(r) for r in fz_dead]
        R('FLAC: %d ranges of untraced FLAC-span code (%d B, 79 stale MK2 literals) zero-filled; nothing points, runs or '
          'jumps into them' % (len(fz_dead), sum(h - l for l, h in fz_dead)))
    open(dst, 'wb').write(out)
    syms = {'code_base': code_base, 'shim_base': shim_base, 'rod_base': rod_base, 'dsp_base': dsp_base,
            'end': new_end, 'ram': ram, 'ram_end': ram_used_end, 'new_ctx': new_ctx, 'ptn5': ptn5,
            'spans': {'%#x-%#x' % k: v for k, v in spans.items()}, 'labels': L,
            'p8': p8 if PRE8 else None, 'hc4': hc4, 'test8': False, 'tail_shadow': tail_shadow, 'own8': own8_info,
            'carry': {'co': co, 'size': pre8.CO_SIZE, 'on': carry, 'flac': carryflac} if PRE8 else None,
            'hc4_syms': os.path.abspath(hsyms) if PRE8 else None,   # (verify_pre8 -> verify_carry: the stage's labels)
            'ack_resume': C(ACK_RESUME), 'deck_g': DECK_G, 'layout': LAYOUT, 'grid_buf': grid_buf,
            'code_end': code_end, 'code_used': code_used, 'flac_tail': flac_tail, 'ram_base': ram_base,
            'grid_pool': {'word': gpool_w, 'off': MP4_BLK} if GRIDP else None,
            'grid_cache': grid_cache, 'grid_sz': GRID_SZ, 'grid_max': GRID_MAX,
            'greg': {'hdr': greg, 'ent': greg + GREG_HDR, 'n': GREG_N, 'esz': GREG_ESZ, 'refs': gref,
                     'gfree_at': gfree_at, 'gfree_a_at': gfree_a_at, 'shim_used': len(code)},
            'ram_end_cap': ram_end, 'qv': QV, 'mp4': mp4_info, 'alac_len': alac_len_info, **({'flac': flac_info} if FLACV else {}),
            'instd': {'on': INSTD_ON, 'stride': [C(a) for a in LINK_STRIDE], 'offs': C(LINK_OFFS),
                      'giveup': C(INSTD_GIVEUP)},
            # the LINK start's wait (this run's knob, the copy's sites and halfwords)
            'idstart': {'on': IDSTART_ON, 'site': C(IDSTART),
                        'ops': list(struct.unpack_from('<8H', out, C(IDSTART) - B)),
                        'bound': C(IDSTART_BOUND), 'bound_op': struct.unpack_from('<H', out, C(IDSTART_BOUND) - B)[0]},
            # the deck sync phase shift's context pool word (this run's knob and value; no MK2
            # image address here: Combined's ram_map.py reads every syms number in the RAM window as a RAM symbol)
            'holdsync': {'on': HOLDSYNC_ON, 'word': C(HOLDSYNC_WORD), 'value': u32(out, C(HOLDSYNC_WORD), B)},
            # the three knobs of this run and what each wrote (verify_slot9 / verify_transplant)
            'slot9': {'on': SLOT9_ON, 't9': t9, 'pad': [t9 + slot9.T9_SIZE, t9 + slot9.T9_SIZE + slot9.PAD_SIZE],
                      'rn9': rn9, 'sites': {'%#x' % a: v for a, v in (slot9_sites or {}).items()},
                      'sync': {'%#x' % a: v for a, v in (slot9_sync or {}).items()},
                      'gate': [slot9.GATE_AT, list(slot9.GATE_OLD), list(slot9.GATE_NEW)],
                      'walk': {'pool': nsp, 'count': nsc, 'pool_value': u32(out, nsp, B),
                               'count_op': struct.unpack_from('<H', out, nsc - B)[0]},
                      'a3': a3, 'list_scan': 'mk2' if SLOT9_ON else '700'},
            # the GUI deck-slot list (verify_list8 / verify_transplant / verify_slot9)
            'list8': {'on': LIST8_ON, 'G': l8 and l8['G'], 'F': l8 and l8['F'], 'g_size': list8.G_SIZE,
                      'f_size': list8.F_SIZE, 'l8_pass': L.get('l8_pass'),
                      'sites': {'%#x' % a: v for a, v in ((list8_info or {}).get('sites') or {}).items()},
                      'imm': {'%#x' % a: v for a, v in ((list8_info or {}).get('imm') or {}).items()}},
            'shadowfix': {'on': SHADOWFIX_ON,
                          'pairs_added': [[m_, o_] for o_, m_ in sorted(list(ctxmap.SETB.items()) + list(ctxmap.CTX430.items()))]
                          if SHADOWFIX_ON else [],
                          'grid': [list(x) for x in ctxmap.SETB_GRID] if SHADOWFIX_ON else [],
                          'gref_added': ([RAM(MK2_CTX) + m_ for m_, o_ in ctxmap.SETB_GRID] +
                                         [OLD_CTX + o_ for m_, o_ in ctxmap.SETB_GRID]) if SHADOWFIX_ON else [],
                          'ldsync': ldsync, 'mirror_words': len(to_deck)},
            'syncguard': {'on': SYNCGUARD_ON, 'passes': SG_PASSES, 'stamp': 'PASS+BUSY' if SYNCGUARD_ON else None,
                          'redo': greg + GREG_REDO, 'exhausted': greg + GREG_EXH},
            'descfix': {'on': DESCFIX_ON, 'pool': DESC_POOL, 'value': u32(out, DESC_POOL, B),
                        'users': {'%#x' % k: v for k, v in DESC_USERS.items()}},
            'nbnone': {'on': NBNONE_ON and FWD_ON, 'sites': ['%#x' % C(NB_FILL[0]), '%#x' % C(NB_SKIP[0])],
                       'patched': [['%#x' % w for w in p] for p in nb_done]},
            'gettrack': {'fwd': FWD_ON, 'backwalk': BACK_ON, 'fn': C(GT_STUB), 'none': L.get('gt_none'),
                         'inert': ['%#x' % p for p in GT_INERT],
                         'callers': {'%#x' % p: C(p) for p in GT_CALLERS}, 'back': ['%#x' % p for p in GT_BACK]},
            'fn': {hex(e): C(e) for e in fm.fn if C(e)},
            # the rewired stock words per class, for Combined's check_owners.py:
            # the API map (700 entry -> shim) + the words it rewrote, the init map + words, the old-context RAM words
            # (address, 700 value, the MK2 twin RAM address)
            'xref': xref,
            # the dead MK2 runs' dead-only literal words: MK2 pool address (hex string: ram_map reads
            # every syms number in the RAM window as a RAM symbol, F's MK2 addresses lie there) -> its copy address
            'dead_lits': dead_lit,
            # the pinned dead-only words (MK2 pool address -> copy address) and the MK2 .data
            # objects' copies [MK2 lo, MK2 hi, copy] (hex strings, for reloc_scan's MD() rule; ram_map walks ints only)
            'dead_pins': dead_pins,
            'md': [['%#x' % lo, '%#x' % hi, '%#x' % n] for (lo, hi), n in md.items()],
            # the IRQ0 (DSP HINT) routine and the stock word that now points at it
            # plus 'mode' (MK2CORE_HINTISR), 'isr' (the copied MK2 DspIsr), 'target' (the
            # pool word's value), 'unreferenced' (hint_ack with mode mk2: assembled, nothing points at it)
            'hint': {'thunk': HINT_THUNK, 'lit': HINT_LIT, 'old': HINT_ISR_700, 'ack': L['hint_ack'], 'desc': HINT_DESC,
                     'hpic': HPIC, 'mode': HINTISR_ENV, 'isr': hint_isr, 'target': u32(out, HINT_LIT, B),
                     'unreferenced': [L['hint_ack']] if HINTISR_MK2 else []},
            # the zero-filled dead ranges of stage 2 (hc4) and stage 11 (QBV), and the folded
            # VAR_P8 gates [site, bytes] (verify_own8 / verify_transplant / Combined owners.py)
            'retired': {'hc4': [list(r) for r in hc4_dead], 's11': [list(r) for r in qbv_dead],
                        'folds': [[site, 2 * len(new)] for site, old, new, w in own8.HC4_FOLDS] if hc4_dead else []}}
    json.dump(syms, open(dst + '.syms.json', 'w'), indent=0)
    open(dst + '.report.txt', 'w').write('\n'.join(report) + '\n')
    print('%s: code %#x..%#x, shims %#x, rodata %#x, DSP %#x, end %#x; RAM %#x..%#x, grid %#x / %s; MK2 ctx at %#x%s' % (
        LAYOUT, code_base, shim_base, shim_base, rod_base, dsp_base, new_end, ram_base, ram_used_end, grid_buf[0],
        grid_buf[1] if grid_buf[1] == 'pool' else hex(grid_buf[1]), new_ctx, ''))


if __name__ == '__main__':
    main()
