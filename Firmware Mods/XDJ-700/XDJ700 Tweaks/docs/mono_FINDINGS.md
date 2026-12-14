# MONO WAVEFORM COLOR

Combined stage **s15h** (`src/build_mono.py`, tests `src/verify_mono.py`, color sets `src/mono_colours.py`). Not part of
the Tweaks make.sh chain: it recolors the Colored Waveforms' blue look (s04 / s06 / s07), which the Tweaks chain does not
have.

## What the user sees

* **UTILITY > MONO WAVEFORM COLOR**, directly under QUANTIZE BEAT VALUE. The order is VINYL BRAKE LENGTH, PLAY MODE, LOAD
  LOCK, QUANTIZE BEAT VALUE, MONO WAVEFORM COLOR, HOT CUE AUTO LOAD, ... (21 rows).
* Values, all caps: **PINK, RED, ORANGE, YELLOW, GREEN, AQUA, BLUE (DEFAULT), PURPLE, USB BACKGROUND**. Codes 10 and 11 are assigned in `build_mono.py` (T6-17). The default is BLUE (DEFAULT): the blue look of the builds before, byte for byte.
* PINK .. AQUA and PURPLE are the stock BACKGROUND COLOR strings (pointer table data ROM `0x08e3c24c`, entries 1..8, read
  and asserted at build time: entry 0 must be DEFAULT COLOR, entry 7 BLUE). "BLUE (DEFAULT)" and "USB BACKGROUND" are
  the stage's own UTF-16 strings.
* Widths in the stage-15 MK2 font (charset 0's advances from s15 TABS, calibrated on CONTINUE = 112 advance = 106 px ink):
  BLUE (DEFAULT) 163 px, USB BACKGROUND 193 px of the ~247 px value column (x 534 .. ~781); the label 277 px of ~357.
  `verify_mono` checks this on every build.
* **USB BACKGROUND** = the BACKGROUND COLOR of the loaded track's source medium (rekordbox's per-stick color, what the
  stock title bar shows): PINK .. PURPLE as that color, BLUE / not set / anything else = BLUE (DEFAULT).
* MY SETTINGS > WAVEFORM COLOR shows **MONO / RGB / 3BAND** (lib/xdjtools/ms_engine.py `WC_OPTS`). Only the text: the stick
  code of MONO stays 1 (BLUE), so every other player reads BLUE and draws its own blue.
* SHORTCUT: the WAVEFORM COLOR tile's caption is **MONO** in the MK2 caption font (M / O from the MK2's MEMORY image 0x4e4,
  N from BANK); the blue swatch bar above it stays.
* Not changed: loop / region rows (stock orange 0xb300 / grey 0x3186), hot cue colors and markers, RGB and 3Band
  themselves. **RGB / 3BAND tracks without color data fall back to the MONO color** (the fallback is the blue look's
  tables), where the MK2 / CDJ-3000 fall back to blue.
* Local only: the value lives in the player's flash settings record (no stick, no MY SETTINGS SAVE / LOAD, no
  DUPLICATION, nothing on the wire).
* MY SETTINGS on a PEER's stick (a stick another player uses) also shows MONO for code 1 here, while that peer draws its
  own BLUE (only the text is ours; the code on the stick stays 1).
* Two fixed colors of the stock overview stay in every MONO color, both only on the stock no-PWV4 overview (tracks
  without PWV4, or a frame before ov_wrap repaints): index 12 of the no-PWV4 palette (teal 0x01e6, a stock variable) and
  the **placeholder bars**: FUN_08dbc230's first loop draws the 100 entries at
  0x0ba3bfec as dashed bars (4 of every 5 columns) in a fixed light blue r11 = 0x477f (RGB 66,239,255: `mov #71,r11`
  0x08dbc29c, `shll8 r11` in the memset jsr's delay slot 0x08dbc2a8, `add #127,r11` 0x08dbc2ac); the second loop draws the
  400 entries at 0x0ba3bccc over them and skips height-0 columns (0x08dbc49c `bt 0x08dbc580`), so where a column has no
  height the light-blue bar shows.  Not recolored (same class as index 12): mw_overview is reached only from 0x08dbc28a, so a later change could load r11 = C - 127 after its bsr
  mono_sync (set 0: 0x4700, the stock value).

## Storage: settings record byte 6 bits 4..6 + byte 7 bit 3

The stock settings task's boot loader `FUN_08c5be40` (flash 0x7F0000 -> its shadow 0x0a4fd0f4, before the boot unpack
`FUN_08d69ab0`) tests record byte 6 itself: **bit 0 = 1 -> the sector is erased and the ROM default record loaded (every
setting reset, stock and mod)**; **bits 4..6 = v = 0 / 1 -> format migration** (bytes 4..5 = 95 04, v = 2, record
rewritten); v >= 2 is kept. No stock packer or unpacker touches these bits, but a code that sets byte 6 bit 0 or makes v 0
or 1 loses every setting at the next boot. So byte 6 bit 0 is always 0 and v = bits 4..6 is always 2..7 (6 values). The
4th bit e is **byte 7 bit 3**, the PLAYHEAD player copy's bit (build_wcp.py `PLAYER_COPY = False`; its wp_pack does not
clear the bit - 3 nops; `build_mono.py` refuses to build when PLAYER_COPY is not False):

| K | color | v | e | byte 6 & 0x71 | byte 7 & 0x08 | note |
|---|---|---|---|---|---|---|
| 7 | BLUE (DEFAULT) | 2 | 0 | 0x20 | 0 | = the ROM default 0x22 |
| 1 | PINK | 4 | 0 | 0x40 | 0 | |
| 9 | USB BACKGROUND | 5 | 0 | 0x50 | 0 | |
| 3 | ORANGE | 6 | 0 | 0x60 | 0 | |
| 2 | RED | 7 | 0 | 0x70 | 0 | |
| 4 | YELLOW | 2 | 1 | 0x20 | 0x08 | |
| 5 | GREEN | 3 | 1 | 0x30 | 0x08 | |
| 6 | AQUA | 4 | 1 | 0x40 | 0x08 | |
| 8 | PURPLE | 5 | 1 | 0x50 | 0x08 | |
| 10 | (assigned, `build_mono.py`) | 6 | 1 | 0x60 | 0x08 | T6-17 |
| 11 | (assigned, `build_mono.py`) | 7 | 1 | 0x70 | 0x08 | T6-17 |
| - | (v 3, e 0) = 0x32 (**reserved**); v 0..1 | | | | | BLUE (DEFAULT); v 0..1 never reach the hook (the loader migrates them to 2) |
| (r5 = 0) | | | | | | BLUE (DEFAULT): the settings reset |

Code: `ENC` (16 bytes, K & 15 -> v << 4 | e << 3; an invalid K = BLUE (DEFAULT)), `DEC` (16 bytes, index v | (byte 7 &
8)); mn_pack: byte 6 = (old & 0x8e) | (t & 0x71), byte 7 = (old & 0xf7) | (t & 0x08); mn_unpack: K = DEC[((b6 >> 4) & 7)
| (b7 & 8)]. Build asserts: every ENC byte has bit 0 = 0 and v >= 2, 11 distinct (v, e), 0x22 / 0x32 -> BLUE (DEFAULT), (3, 0) the
only unassigned (v, e) with v >= 2 (**the field is full**: a further value needs another record bit).

Checks: `verify_mono.py` (ENC / DEC / VE = the model, the loader rule on every ENC byte, pack writes bytes 6 + 7 only,
unpack over 256 byte-6 values x byte 7 bit 3 x r5, and the stock loader FUN_08c5be40 on each code's record: kept, no erase
/ program, decode = the code); Combined `check_settings.py` section 8 (the real loader on every packed record, power
cycles MONO x brake x HOT CUE COLOR + random, the 256-value rule).

The record has **no free bit left**. Hooks: mn_pack / mn_unpack in front of stage 13's
(REC_PACK + 6 / REC_UNPACK + 8), r0..r3 only; mn_unpack writes the one byte MC and nothing else (it runs in the boot record
load FUN_08d69ab0, called from 0x08cf34f2). Combined docs/SETTINGS_RECORD.md has the bit map, check_settings.py the owner.

## Where a medium's BACKGROUND COLOR lives

stDevProperty.ColorID = byte **+0x7c** of the media record `FUN_08cf490a(p, s)` = `0x0a8be6b4 + p * 0x3fc + s * 0xa4`
(p <= 0x44, s < 6; asserted from the getter's code). This player's USB stick is (0, 3): **0x0a8be91c**. Writers: the MY
SETTINGS BACKGROUND COLOR pick (0x08b8d032, before the stick write; restored on failure), the LINK media response
(packet byte 0xa8 -> 0x08cf827c), a record copy (0x08cf6a72) and a record clear (0x08d9bc6a, to be confirmed as the
eject / detach path). Not in MYSETTING / DEVSETTING: SAVE / LOAD neither carry nor change it.

The rule (D5): TRKP / TRKS = Colored Waveforms' load latch (build_link.py lt_do; block 0x080fc008 +6 / +7), read with
**one** `mov.w @(6,r1)` (the latch writes both inside an IMASK section; two byte loads could pair an old player with a new
slot for a frame). TRKP 0 (own media, or no track) -> 0x0a8be91c; TRKP 1..0x44 with TRKS < 6 -> the source's record +0x7c;
anything else -> 0. ColorID 1..8 -> that color's set, 0 / 7 / 9 / > 9 -> BLUE (DEFAULT).

Behaviour notes:
* **No track loaded**: TRKP is 0 (boot, or the latch after an unload), so USB BACKGROUND preloads the own stick's color
  (0x0a8be91c; no stick or a cleared record = 0 -> BLUE (DEFAULT)).  Nothing is drawn without a track, so nothing of it
  shows; the first load re-resolves.
* **A LINK source that leaves**: if the stock member removal clears the source player's media record, a LINK track's
  ColorID reads 0 and its waveform drops to BLUE (DEFAULT) mid-play, while the stock title bar keeps its stale color. (Not confirmed.)

## Rendering (approach C: copy on change, in the GUI task)

The blue look reads five tables; each has exactly one reader (checked at build time: one literal word each):

| table | where | entries | reader |
|---|---|---|---|
| detail palette | data RAM 0x0e736150 | 8 | s04's D_pal literal 0x080fc048 |
| PERFORM palette | data RAM 0x0e735fa8 | 8 | s07's P_pal literal 0x080fe04c |
| no-PWV4 overview palette | data RAM 0x0e7355e0 | 12 (index 12 is a stock variable: left alone, teal 0x01e6 in every color) | stock literal 0x08dbc5c0 |
| MK2 overview ramps BLUE1 / BLUE2 | s06 cave (literals 0x080fdafc / 0x080fdb00) | 8 + 8 | s06 |
| background gradient GRAD14 | s04 area, right behind its cave code | 14 | s04 / s07 lookups (below) |

**GRAD14** (Colored Waveforms build_rgb.py / build_perform.py): the blue loops colored the rows above the
bar with `pack(0, k, 2k)` through the integer-only packer FUN_08db6cd4 (k = rows - row). That value depends on k >> 2 only,
so the 9-halfword call became `mov rK,r0 / shlr2 / add r0,r0 / mov.l @(1,pc),r1 / mov.w @(r0,r1),r0 / bra <the same
flag-16 FPSCR tail> / nop / .long GRAD14`. verify_blue runs the new loops side by side with an old twin (the packer-call
words put back): rows, FPSCR and every live register equal at the loop exit, T too, for 16 heights x 3 shades x 4 flags
x 4 FPSCR entry values, both screens; and every k 1..55 against the real packer.  **T is dead at the join**: right behind a background row the old path left the packer's T (bit 1 of k, its `shar`) and the
lookup leaves the flag test's T (1); the join the FPSCR tail branches to (0x08dc3bf0 / 0x08dc2998) is `dt r13` / `dt r11`,
which rewrites T.  verify_blue pins the tail's bra and the `dt` (a change of the join must be re-proved).

**mono_sync** (r0..r3 and T only; no MACL / MACH - the renderers keep MACL across calls -, no FPU, no call) resolves the
set and, only if it is not APPLIED, copies it (the copy path saves r4..r7): 58 halfwords to the 6 places, then APPLIED.
APPLIED starts at 0 with the stock tables in place, so **BLUE (DEFAULT) never writes a byte**. It runs from three
wrappers on the stock memset pool words of the three renderers - `sts.l pr / bsr mono_sync / lds.l pr / jmp the word's old
value (memset 0x08e1d954)`:

| pool word | loaded at | renderer |
|---|---|---|
| 0x08dc3b44 | 0x08dc39ca | detail FUN_08dc39b6 |
| 0x08dc2808 | 0x08dc2768, 0x08dc277a, 0x08dc25ae | PERFORM FUN_08dc2754 and its caller FUN_08dc217e (idempotent) |
| 0x08dbc3fc | 0x08dbc28a | overview FUN_08dbc230 |

The memset call comes before each renderer reads its tables. A UTILITY pick, a load, a mount / eject or a peer's media
response all take effect at the next renderer frame. A change while a frame is half drawn can mix old and new for one frame.

## The color sets (`mono_colours.py`)

Generated at build time from the input's own tables and the stock BACKGROUND COLOR bar pictures (column 2 of the bar
table 0x08e61e04, ids 0x32e..; their most frequent pixel, pinned): OKLCh, each shade keeps its L, C and hue offset from
the reference blue 0x037f, the hue rotated onto the bar's (GREEN's offset halved); the dark shades of pal / fb / r1 / r2
lifted towards the hue's cusp lightness by a per-color lift (the largest of 0.5 .. 0 that keeps >= 75 % of every table's
stock OKLab-L range), GRAD14 rotated only; then nudged in RGB565 so that every table keeps the
stock table's distinct-value count and OKLab-L order, black stays black. Result (asserted, bytes pinned in SETS_SHA
ae6f8893..):

| color | lift | L range kept (pal / fb / r1 / r2 / g14) | nudged entries |
|---|---|---|---|
| PINK | 0.50 | 88 / 87 / 84 / 88 / 97 % | 1 |
| RED | 0.50 | 93 / 96 / 94 / 96 / 100 % | 2 |
| ORANGE | 0.50 | 80 / 82 / 79 / 80 / 97 % | 1 |
| YELLOW | 0.30 | 78 / 78 / 79 / 81 / 100 % | 2 |
| GREEN | 0.35 | 78 / 79 / 77 / 77 / 99 % | 0 |
| AQUA | 0.50 | 78 / 78 / 78 / 77 / 100 % | 1 |
| PURPLE | 0.50 | 99 / 97 / 99 / 98 / 99 % | 0 |

BLUE (DEFAULT) and ColorID 7 (BLUE) both use set 0 = the stock tables.

## Checks

* `verify_mono.py` (make.sh: on s15h and on the full / dspcpu final): see its docstring.
* Colored Waveforms `verify_blue.py` (now also in Combined make.sh with `--mono`): the lookup = the packer path, each set.
* `check_combined.py` [6b] (MONO / RGB / 3BAND), [7] (the row order, 21 rows, the value list), [10] (pool words, lookups,
  tables = set 0, SETS_SHA, the T6-17 state's power-on values and table, chain head).
* `check_settings.py`: the MONO owner (byte 6 mask 0x71 + byte 7 mask 0x08, byte 6 bit 0 owned-always-0), its
  mutations, and section 8: the stock boot loader on every packed record.
* `verify_hotcue.py` drives MC from the record (TW_MC) like the other Tweaks states (bytes 6 and 7).
* owners.py: s15h in the record and UTILITY CHAIN lists; owners_sites.json: s15h's three pool words, the wider s04 / s07
  gradient sites, the hook census rows.
