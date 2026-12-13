# XDJ-700 Key Shift: findings and status

## Status

Stage 1 (the GUI) and stage 2 (the pitch shift on the 700's own DSP program, `docs/stage2_dsp.md`) are built and in
the Combined build as stages 19b / 19c (full, no8hc) and 19b / 24 (the 8 Hot Cue Preload builds dsp / dspcpu). Key
Shift behaves as on the CDJ-3000: it is independent of MASTER TEMPO (below).

### The title key greyed off key, the shift amount behind it, the key from the pitch fader only

Design: the title's key is greyed (like the menu bar titles in the background) when it is not perfectly on key, instead
of an arrow mark; the key sits back at its original x position; the amount of semitones shifted is shown behind it
("(+2)", "(-3)", no space inside the brackets). The key follows the pitch fader only, not a jog bend.

**How the stock greys the title** (RE, stock 1.15, unchanged in s19 and dspcpu): every title model entry has a **color
index at +0x10** (word). The title bar's text setter **FUN_08db7c4a** (node, index, line, entry, alt) reads it (`mov.l
@(16,r6),r5` at 0x08db7c98; >= 12 = none), looks it up in the color table **0x0e734870** (12 x {normal, alt} ARGB:
0 white 0xffffffff, **1 grey 0xff808080**, 2 green, ...) and stores the color into the text node's +0x28, then sets the
text (vtable +0x48 / +0x3c: FUN_08d2354a / FUN_08d234fe) and SetVisible(1) (FUN_08d21514) - each marks the node's
kind-0x14 ancestor for a redraw (+0x58 = 1), on every call. When another screen is on top (MENU ...), the model header
byte 0x0ba39a60 has bit 3 set (FUN_08db15e0: context +0x10 != 0) and FUN_08db7c4a takes **index 1 for line 0** (`mov
#1,r5` at 0x08db7cb2): the greyed title. The main screen's refresh FUN_08dc4830 calls it every refresh through
FUN_08dc1426 for the title (line 0, node 2, x 42) and the key (line 1, node 1, entry 0, alt 0, x 0x23b; with bit 3 set
the key line is hidden instead). The UI copies the whole model every frame (FUN_08db45fc: a 0x226c B struct copy
0x0ba34f2c -> 0x0ba39a60 at 0x08db4628, so header + both lines). The entry's +0x16 halfword is the icon word's upper
half, not the color.

**Mechanism used:** ks_title, after the copy, on the main screen with a key read, writes index **1** into the key
entry's color word **0x0ba3abd0** (DISP + 0x110c + 0x10, `KEY_COL`, `GREY_IX`) when the key is off key (MASTER TEMPO
off and the fader outside the on-key window, KS_ONKEY_PCT); on key the word stays as the copy wrote it (white). So the
key is drawn in exactly the stock's greyed-title color 0xff808080, through the same setter, and the MK2 font stage
(Combined 15) draws that grey on the colored bar with the MK2's tinted rows 13..20, as it draws the greyed title. The
shift amount is in the same text node: one color, grey with the key off key, white on key (the stock has one color
per text node).

**The text:** no mark in front of the key; the key is at the stock's place (pen x 670, ink 671 for "Dbm" - the MK2's
671). Behind it, while KEY SHIFT's shift is not 0, the shift amount in **`TITLE_SHIFT_FMT = ' (%+d)'`**
(build_keyshift.py, the one place; table SHTTL, 25 x 8 B, "" at 0): "Bm (+2)", "Dbm (-12)", "12A (+12)"; ASCII '-' is
the MK2 font's hyphen (8 px, the '+' 12 px). Layout (MK2 system font advance widths, the title's font since stage 15):
key icon 642..659, key from 670, the widest "Dbm (+12)" inked to **x 775** (Camelot "12A (+12)" 772, "Dbm (-12)"
771); the title bar's yellow ends at 781, nothing else on that line. The build adds the widths for every key name x
every shift text and asserts the widest ends at 779 or before (KEY_PEN_X, BAR_X1, KEY_ROOM). The text node is not
clipped there, so a wider text would draw past the bar (spaced forms drew to x 790).

**The key's speed** (the jog): the TEMPO SETTING halfword 0x0b6c2c58 carries the jog's pitch bend. Its two stock
writers (0x08d44912.., 0x08d46208..) store **JOG_FLAG 0x0b6c4023 ? FADER_BENT 0x0b6c4044 : FADER_TEMPO 0x0b6c4088**; the
jog counter's delta handler FUN_08d44ff4 sets JOG_FLAG while the jog turns and the tempo task FUN_08d45700 makes
FADER_BENT = FADER_TEMPO +- the jog's bend ((v - 50) x 8 in 0.01 %, clamped to the fader +- 42 % and +- 100 %;
0x08d45c66..). **ks_fader reads FADER_TEMPO 0x0b6c4088**: the pitch fader's tempo as applied (the fader handler
FUN_08d49e68: TEMPO RANGE scaled and clamped, 0 with 0x0b6c4300 set; written at 0x08d4a4b8 / 0x08d4a1a4; the stock's
getter FUN_08d4d3cc returns it). Without the jog the tempo setting equals it. FADER_TEMPO does not depend on the deck
state, so the title key keeps following the fader while paused (see "The title's key on PAUSE"). The KEY SHIFT row follows the same
total; stage 2 (DSP) is not affected. The MK2 has no key shift; the CDJ-3000 notes say only "greyed iff the cents
deviation != 0", not whether a jog bend counts.

**Open (pre-existing):** with SYNC on, the deck's tempo comes from the sync engine (0x0b6c3ed0, which the stock's own
BPM helper FUN_08d36f60 takes when 0x0b6c4010 == 1) while FADER_TEMPO / the tempo setting keep the fader: the title
follows the fader there.

* Build asserts (input app): the setter's color field / forced index / table pointer, the table's white and grey, the
  main refresh's key-line call with entry 0, the whole-model copy, both tempo-setting writers and the bend / jog flag /
  fader-handler / getter pool words.
* verify_keyshift.py covers: no mark, every shift -12..+12 x 4 keys (both notations) in the format, KEY_LEN, the color
  word (grey off key, the copy's index kept on key - a stub copy writes one each frame, untouched on other screens /
  frames without a title), jog bends of -8 / -0.6 / +0.6 / +8 / +42 % on 13 fader cases changing neither text, color
  nor the total, the same amount on the fader doing so, and ks_fader over 3199 fader settings with the tempo setting
  holding bends.

### The SHIFT label in the row labels' face

The KEY SHIFT view's "SHIFT" row label is drawn in the stock row labels' own face (HOT CUE, BEAT LOOP), not the top
bar's 9-row secondary font (1 px stems, mostly (98, 117, 139), 1 px taller than the 8-row labels).
`ks_art.label()` draws it with `row_label_glyphs` / `row_label_word`: 8 rows on HOT CUE's text rows (27..34 of 0x170 =
screen y 259..266), ending at HOT CUE's right edge (column 57), one empty column between the letters, every pixel one
of HOT CUE's 14 text colors (the label color (106, 133, 156) with its darker edge steps); the connector line (0x170
columns 64..95) unchanged.
The face exists only in four stock images: 0x170 HOT CUE, 0x16d BEAT JUMP, 0x16e BEAT LOOP, 0x16f CUE/LOOP CALL
(found by searching every image with 20+ pixels of 0x6c33, and every image with an 8-row ink band). So:
* H and T: HOT CUE's own pixels (columns 14..19 and 28..34);
* F: HOT CUE's E (columns 52..57) without its bottom bar (rows 6..7 = the stem, as row 5);
* I: H's left stem (2 px: the label color + the face's edge step);
* S: no row label has one - built from HOT CUE's C (columns 37..43): its rows 0..2 for the upper bowl, the same C turned
  half round for rows 5..7, and the middle stroke (rows 3..4) of the S of "SINGLE" (0x281, the same 8-row size and 2-px
  stems, white) mapped to the nearest label colors.
`verify_keyshift.py` section 9 checks all of this against the input app's own 0x170.

### The CDJ-3000 behaviour

Key Shift does not depend on MASTER TEMPO:
* With MASTER TEMPO off the shift still applies: tempo = the fader, pitch = the fader x 2^(n/12); the key shown follows
  the fader too. With MASTER TEMPO on: the original key + the shift. '+' / '-' do not switch MASTER TEMPO on;
  switching it off keeps the shift (the on-screen MASTER TEMPO button still toggles it).
* The title shows the resulting key (the nearest key). With MASTER TEMPO off and the fader between two keys the key is
  greyed (the CDJ-3000 greys it too). On key = the fader within the on-key window (see "The on-key window").
* The KEY SHIFT row: its key names from the same total (the middle = the title's key), the shift box shows the shift.

How:
* MAIN sends MASTER TEMPO to the DSP as **deck block word 1 (0x11837bc4) bit 30** (0x40000000 = on), both engines
  (700 block 0x0b6c515c, 8 Hot Cue Preload 0x0b6c519c; seen with breakpoints on the writers 0x08bf3720 / 0x0800cc52).
  Word 0 (SPEED) is the tempo setting, also while paused. (b14+364 is NOT the master tempo flag.)
* ks_blk (stage 2) copies the 8 words, keeps SPEED in VARS2 + 12, and, with a shift and MASTER TEMPO off, sets bit 30
  in the copy and KS_WORD bit 8 ("forced"); the stock writer gets the copy. The DSP then runs exactly as with MASTER
  TEMPO on (the stock keeps deciding reverse / pause / scratch), and ks_pull, forced, resamples by 2^(n/12) x speed
  (the stretcher at 2^(-n/12), always <= 2.0). Holds are counted only for frames the puller takes.
* Stage 1: ks_title computes every frame (also in PERFORM) V_TOT = total | direction << 8 (VARS + 28) with ks_fader
  (FADTAB: for k = -24..12 the lower boundary 2^((k - 1/2) / 12), the semitone, the on-key window, x 2^20); the touch
  handler does not inject MASTER TEMPO for '+' / '-'.

### The title format

* MASTER TEMPO switched either way (key or on-screen button, any view) resets the shift (ks_title: the V_MT edge).
* The title: the key icon kept; the key text at the stock's place, with no mark in front of it. A mark and spaces in
  front of the key would push the bracketed shift amount behind it past the bar (to x 790). Removing the key icon
  (title entry +0x14 low halfword 0x000f -> 0) moves the text left into its place.

### The on-key window

* The title's plain key (no grey) covers a fader within **0.5 % of the key's speed** (about 9 cents either way;
  `KS_ONKEY_PCT` on the build sets another percentage). The CDJ-3000's half a cent is too narrow to show "perfect
  pitch" in practice. FADTAB's third word is that window (semitone speed x 0.5 %).
* verify_keyshift.py models the window from the build's ONKEY_PCT (1.06 is 0.05 % off the +1 semitone, so it reads the
  plain key).
* **The word 0x0b6c3c14 is not the MASTER TEMPO switch**, although it reads 1 in a RAM diff with the switch on. It is
  the engine's **"master tempo engaged"** state: FUN_08d36260 clears it in the deck states 2..10 (pause, cue, ..) and
  sets it only with the setting on and a tempo offset. On the player a stop clears it, so a reader that takes it for
  the switch sees a switch and resets the shift; the emulator's deck keeps the word at 1 while paused, which hides
  this. **ks_title reads the MASTER TEMPO setting byte
  0x0b6c4308** (1 on / 0 off; the key handler FUN_08d32762 toggles it, FUN_08d36260 reads it as `== 1`). The DSP side
  (stage 2) decides from the deck block's bit 30, which is the engine's engaged bit, so with a shift it forces the
  master tempo path whenever the engine would not run it - also while paused, which is harmless.

### The title's key on PAUSE

The title must keep the shifted key through PAUSE (Fm at -10 % with MASTER TEMPO off reads a grey Ebm, playing or
paused).
So it does not take its speed from the deck blocks:
* Stage 2's SPEED, word 0 of the deck blocks the writer sends (ks_blk, VARS2 + 12), is not usable. On the
  8 Hot Cue Preload builds the XDJ-1000MK2 engine builds those blocks (MK2 `FUN_09312f76`, its writer call at 0x093168b8)
  and switches on an engine state: case 3 = word 0 from the context tempo (+0x14ec), **cases 5 / 6 = word 0 and word 6 =
  0x00100000 (1.0) whatever the tempo**. ks_fader would see 1.0 = no shift. The emulator's engine never takes cases 5 / 6
  on a pause; the player's does (a player-only state, like the "MT engaged" word in "The on-key window").
* The deck's speed word 0x0b6c2c50 is no better: the tempo handler FUN_08d36260 writes 1.0 / 0 / the tempo per deck
  state. The **TEMPO SETTING is the halfword 0x0b6c2c58** (signed, 0.01 %: -1000 = -10.00 %), copied from 0x0b6c4044 /
  0x0b6c4088 at 0x08d4491a; FUN_08d36260 turns it into the speed as 2^20 x (1 + t / 10000) (pool doubles 10000.0 and
  1048576.0 at 0x08d36728 / 0x08d36730; an extra x8 branch when the deck context's word +0x30 == 3, 0 in normal use and
  across TEMPO RANGE changes, not followed). It is what the TEMPO display shows, in every range.
* **ks_fader** computes the speed = 2^20 + (t x 53687 >> 9) (within 3 / 2^20 of the deck's for t = -100 .. +100 %, MACL
  saved around the mul.l), t <= -100.00 % = no key; SPEED / VARS2 + 12 is not read by the title (stage 2 still writes
  it). t is FADER_TEMPO (see the first section), so the title follows the fader while playing, paused or cued.
* Emulator: its fader does not move (panel report 0x04 has no effect); the deck takes a tempo poked into
  0x0b6c4088 (TEMPO -10.00 %, BPM 108.0). Cases 5 / 6 can be simulated by turning ks_blk's store of word 0 into a nop and
  pinning VARS2 + 12 at 1.0.
* verify_keyshift.py checks ks_fader against the float model over 3199 tempo settings (MT off / on), the integer speed
  over all t, and the Fm at -10.00 % case (= "Ebm" with the block at 0.90, 1.0 and 0; back to 0 % = "Fm").

### The MASTER TEMPO long press = the stock touch keys' long press (MENU -> UTILITY)
* The stock long presses on the touch keys (MENU -> UTILITY, and our SHORTCUT on the REKORDBOX key and FILTER's
  "- EDIT", which hook the same table) are not timed in ms: the key state machine `FUN_08db1f82(slot, pressed)` counts
  one tick per call and moves a held key to stage 2 when its ticks pass word 1 of the threshold table (ROM 0x080d460c =
  0, 166, 333; cmp/hs at 0x08db1fca), i.e. on the 167th tick; the MENU handler `FUN_08db28fc` calls setmode(6) =
  UTILITY when the stage is >= 2 (0x08db2968 cmp/ge, 0x08db2994), sc_key and fk_held do the same. Its one caller, the
  key scan `FUN_08d537f6` (literal 0x08d53a9c), runs once per panel-task iteration (0x08d509c2, via 0x08d50b10) right
  after the key mapper we wrap (0x08d5089c / 0x08d508ce, one of them per iteration; only FUN_08cf350c() == 3 skips the
  scan).
* So ks_mapper's long press is counted in mapper calls: it fires on the LONG_N-th held call, LONG_N = the ROM word
  + 1 = 167, read and asserted at build time - the same tick as MENU -> UTILITY whatever the panel rate. The pulses are
  in ms (next section). Calls of the mapper's early-out are not counted (the key scan does not see a key then either).
  The knob KS_MT_LONG_MS does not exist (check_env refuses it).

### The MASTER TEMPO key's pulses timed in milliseconds
* ks_mapper times its pulses in ms on the stock's own clock **P_TICK = FUN_08cfbf5c** (the low word of uITRON get_tim
  FUN_08e03318: the system time in ms, 0x0b0e5d0c + 0x0b0e60a8 added with the CPU locked), not in panel reports (whose
  rate on the real panel varies: counting 8 reports measured 80 / 30 / 8 ms at 100 / 265 / 1000 reports a second). The
  stock panel task times its own key hold with it in the same function (0x08d50a72: t0 = P_TICK();
  FUN_08cfbf70(t0, 3000) = (P_TICK() - t0, unsigned) >= 3000), and the stock SYNC touch handler FUN_08d531f8 its 1 s
  hold too (its time in 0x0e733d94, armed at 0x08d53262, FUN_08cfbf70(t, 1000) at 0x08d53304; the MK2 twin
  FUN_09540e52 the same: a tap acts at its release, the long press at 1000 ms on the ms clock). One P_TICK per mapper
  call (after the stock mapper, FPSCR masked before the call as the stock does), r8 = now; FUN_08cfbf70's test inline.
  * Each pulse (MASTER TEMPO's bit at a short press's release, PERFORM's key after a long press outside PERFORM):
    mp_step - the bit set from its first call until a call that is at least its **PULSE_CALLS = 2**nd and **PULSE_MS
    = 40** or more after its first (the first call is always 0 ms, so every pulse shows on two reports even when the
    panel task stalls). It stays in the raw buffer >= 41 ms, so a reader every 33 ms (30 fps) or faster always sees it:
    PERFORM's reader FUN_08dcf984 reads the live raw buffer (+0x66 / +0x67, no latch) from the UI loop 0x08dcf500 (via
    FUN_08dc7f30). At the default 2 the calls floor adds nothing to PULSE_MS (the first call is at 0 ms, below any
    PULSE_MS >= 1); it matters from 3 on. If a tap is ever missed on the player: KS_MT_PULSE_MS=80.
  * VARS3 40 B: {CNT (every mapper call - read it over 10 s on the player to get the real rate), HOLD, LONG, OPEN,
    PULSE, PPULSE (call numbers, 0 = none), T0, PT0, PPT0 (each start 12 after its call number), LCALLS}.
  * Knobs KS_MT_PULSE_MS / KS_MT_PULSE_CALLS (1..127 / 2..127, asserted).
* **The stock mapper's early-out:** FUN_08d51a56 asks FUN_08b2abd2 for the word **DBGKEY = 0x0e709f30** and, when it is
  1, returns at once (0x08d51a76 / 0x08d51a7e -> 0x08d526f2): no memset, no mapping, so the raw buffer keeps the call
  before's bytes, ours included. Only the debug console's "Key Touch & Release" command FUN_08b2abd8 sets it (1 while
  its key is down; 0x08b2b30a clears it at the release). ks_mapper reads the word after P_TICK and, when it is 1, skips
  the physical key (HOLD / T0 kept, no long press inside it) and goes on with the views and pulses (their bits stay in
  the buffer until the stock mapper clears it again); the console's own MASTER TEMPO key goes to the stock as it is.
  Without this guard ks_mapper read its own pulse back as a press and pulsed again for as long as the word stayed 1.
  The check is 4 instructions + the literal, asserted against the stock bytes. Normal use never sets the word.
* verify_keyshift.py [7]: P_TICK stubbed by a scripted clock (one reading per call, r1..r7 clobbered), every call
  against a Python model at 100, 265 and 1000 calls a second, with jitter, across the 2^32 ms wrap, a stalled panel task
  (500 ms between calls) and 10 000 calls a second; the early-out cases (DBGKEY poked, the buffer left alone).
* Known: with the physical MASTER TEMPO bit hidden from the stock, the stock's 10 s MASTER TEMPO + key hold (FUN_08d52c16,
  the factory-mode word 0x0a8bcdfc+0x30) cannot be entered with the key.

### The physical MASTER TEMPO key
* The physical key never reaches the stock directly: ks_mapper clears its raw bit (buffer +0x55 bit 0x04) after the
  stock mapper and drives it itself. A SHORT press pulses the bit at its RELEASE (the stock toggles on the rising
  edge). A LONG press (LONG_N held calls, see "The MASTER TEMPO long press") sets the KEY SHIFT view (V_VIEW 1) and, when not in PERFORM,
  pulses PERFORM's own key - raw buffer **+0x66 bit 0x08** (found by diffing the raw buffer with a touch held on the
  button; mirror +0x9a, like MASTER TEMPO's +0x55 / +0x89) - so the stock opens PERFORM and keeps the screen it came
  from; the release of a long press does not toggle. Our on-screen MASTER TEMPO button holds the bit while touched.
  State in VARS3 (mapper calls, calls held, long, open, the two pulse counters).
* Pitfall: opening PERFORM with setmode(7) + the UI wake (the Shortcut Screen's way) opens PERFORM, but leaving it with
  the PERFORM button lands on UI mode 0 - an empty title bar - because the stock's PERFORM toggle restores the mode it
  saved when IT opened PERFORM. Pressing its key instead keeps that memory.

Build (from this folder):

```sh
K="<repo>/Firmware Mods/XDJ-700"
python3 -I src/build_keyshift.py "$K/XDJ700 Combined/build/xdj700_app_combined.bin" build/ks_stage1.bin \
  "<repo>/firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin" \
  "<repo>/firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin"
```

`src/ks_art.py` loads the Filter project's `src/nav_art.py` (a shim of lib/xdjtools). Key Shift's code area must end
below KS_LIMIT 0x092f4000, so the FLAC variant's decoder still fits below 0x09300000.

### GUI behaviour

* PERFORM at the stock width (642..781) in PERFORM mode, Combined style kept (lit bar, no minimize icon).
* TRANSPORT / KEY SHIFT toggle under PERFORM, built from the MK2's own toggle art (610 / 613), 140 x 44, rounded
  corners, the selected half's fill to the edge, 1 px bottom edge, captions in the top bar's secondary font.
* View switching both ways; TRANSPORT restores every stock node (pads, beat loop row, CUE/LOOP CALL, MEMORY - DELETE).
* KEY SHIFT view: the main screen's full-size detail waveform at y 64 (own 2D surface), the key shift row in the hot
  cue row, the SHIFT label, QUANTIZE kept, MASTER TEMPO button at MEMORY - DELETE's place.
* '-' / '+' / RESET change the shift (+-12), pressed looks, lit bars, key names; the deck's row buffer equals the
  Python model `ks_art.render_row565` pixel for pixel.
* Touches on hidden transport controls are swallowed; REV and QUANTIZE stay stock.
* The main screen after PERFORM keeps its own waveform at y 170.
* The on-screen MASTER TEMPO button toggles the real MASTER TEMPO and shows its state; the physical key switching it
  clears the shift.
* Title bar: the track's key parsed ("Am"), the shifted key shown, back to the original key at shift 0.

The MASTER TEMPO key is raw key buffer **+0x55 bit 0x04** and the setting is the byte 0x0b6c4308 (see "The on-key window"). The
bit is set after the key mapper FUN_08d51a56 returns (literal 0x08d50ad0; the touch handler is called inside the
mapper); empty title frames (screen changes) are ignored for the new-track test.

### The PERFORM look on the Combined base

The Filter's default top bar keeps PERFORM stock, so node 8 stays at the stock x and the Key Shift PERFORM image uses
the stock PERFORM art (its collapse icon in PERFORM mode) with the toggle under it (`ks_art.Art.perform(stock)`; the
Filter's narrowed style only for a Combined built with FILTER_PERFORM=narrow).

### Stage 1 in the Combined build (stage 19b)

* **Reset on load**: a load through the browse task's load handler (the Filter's hook at 0x08b84dee, kind @(0x38c, r15)
  == 0x11; every load this deck starts, from any source) resets the shift, also a reload of the same track; a new title
  or key (the title model) resets it as well. There is no deck load counter to read: 0x0b6c5440 / 0x0c0e7564 count key
  and touch events, and the track record 0x0ba14a24 stays the same on a reload.
* **no8hc**: QUANTIZE / MEMORY - DELETE sit at the stock y 232 there (the 8 hot cues stage moves them to 237): the
  MASTER TEMPO touch area and the end of node 8's KEY SHIFT image follow the node records.
* **verify_keyshift.py** (the Filter project's interpreter): the diff against the Filter-final app (only the declared
  hooks, node 8's record, the PERFORM id table, the appended area), the chain continuations, the row renderer = the
  Python model for every shift / pressed button / notation, the key parser (48 names + other spellings), the touch hit
  test over the whole screen in both views, the title hook (key, shift text, MASTER TEMPO off, new title, empty frame,
  other screen), the load hook, the key mapper wrapper.
* **Combined**: `make.sh` stage 19b after the Filter's stage 19 (full and no8hc; dsp / dspcpu start from full).
  check_combined.py checks the stage 19 app (its chain heads are the Filter's), verify_keyshift.py the final one.
* RAM: the flac variant's decoder has to end below 0x09300000; any growth of Key Shift (or an earlier stage) has to
  keep that in mind (KS_LIMIT 0x092f4000).

### Stage 2, the pitch shift (details in docs/stage2_dsp.md)

* `src/build_keyshift_dsp.py <stage 1 app> <out> [syms]`: DSP code (src/dsp/ks_dsp.c, ks_thunk.S) in the DSP program's
  gap 0xc005a480, seven DSP sites, MAIN ks_blk on the deck block writer's literal 0x08bef2a4.
* `src/verify_keyshift_dsp.py <stage 1 app> <stage 2 app>`: the diff, the sites re-decoded, no B14, L2 data in the
  padding, ks_blk on the interpreter, `tests/ks_dsp_test.c` on the host (shift 0 = stock bit for bit, tempo kept, pitch
  exact for -12..+12 at 0.92 / 1.0 / 1.08 / 1.5 x speed).
* Combined: stage 19b writes stages/ks19b_keyshift.bin (outside check_combined's stage names), 19c the final app; dsp /
  dspcpu copy it (their DSP program is the route B one: no host-port write into it).

### Both master tempo routines go through ks_pull

* The DSP has two master tempo routines with the same block puller call: 0xc00088f4 (call 0xc0008d64) and 0xc0008524
  (call 0xc0008728). The staging address constants inside the puller point to RS for both, so a call that bypasses
  ks_pull makes the stretcher read 16 stale RS frames every block: a 2.76 kHz tone while paused in CDJ mode with
  MASTER TEMPO on or a shift set (a shift forces the master tempo path on, MASTER TEMPO off included). Stock: a short
  clean cue-search loop. Both calls are hooked (`PULL_CALLS` in build_keyshift_dsp.py); verify_keyshift_dsp.py decodes
  the whole DDR program and fails on any direct puller call left.
* Shift 0 copies the whole 32-frame staging buffer into RS and returns the puller's count uncapped, as the stock puller
  reads the buffer and the stock dequeue handles a count above the fill (it takes nothing). The host test runs shift 0
  with the producer stalled (the FIFO short) and compares every puller frame with the staging buffer.

## Design decisions on top of the README

* The physical MASTER TEMPO key: a long press opens the KEY SHIFT view, a short press toggles at its release (the
  section above); the TRANSPORT / KEY SHIFT toggle in PERFORM opens it too.
* Row text (key names, shift, +/-) is blended with the pixels under it (the MK2's fixed edge colors look rough on the
  light field). The tabs of '-' / '+' reach the border rows and have anti-aliased points.
* '-' and '+' buttons: 4 round corners. RESET: 4 sharp corners, 105 px wide; its grey RESET strip touches the border,
  the light shift field touches the top and right border and runs down to the strip (no dark row between them).
* All four spaces beside the level bars are 4 px (row: '-' 0..108, bars 113..193, RESET 198..302, bars 307..387,
  '+' 392..500; row-local x, the row's node at screen x 116, y 232).
* Images are compressed as in the earlier mods (img_lz), streams shared where possible.

## The firmware facts used (stock 1.15 addresses unless noted)

### GUI node objects (live, gdb)

* Node object: +0x00 vtable (image 0x080b6554, group 0x080b66a4, container 0x080b6520, fill 0x080b6b60), +0x04 byte
  type, +0x06 global index, +0x08 parent, **+0x0c visible**, +0x18..+0x1e rect {x0, y0, x1, y1} (panel coords),
  **+0x44 image id**. The rect follows the image's size (SetImage).
* SetVisible = vtable +0x14 (node, vis). SetImage 0x08db580a (screen, index, id) calls the lookup then 0x08d20b60.
* The PERFORM panel's node list is POST-ORDER (children before their container):
  0-5 REV -> 6 group; 7 PLAYER; 8 PERFORM; 9-53 phase meter -> 54; 55-96 beat loop pads -> 97; 98-139 BEAT JUMP
  pads -> 140; 141-142 label -> 143; **144 = the beat loop area** (97, 140, 143); 145 toggle/label; 146-163 pad A ->
  164 group; ... **216 = the hot cue row**; 217-246 right column (QUANTIZE 239-242 -> 243, MEMORY 244-245 -> 246) ->
  247; 248-251 frame; 252 fill.
* Node 8's image ids come from the RAM table 0x0e735ff0 {lit, lit + pressed, normal, pressed} (ROM copy patched;
  rewritten at run time per view).

### Waveform surfaces

* Main screen: surface handle G 0x0e736160, rect (116, 170, 504, 143), layer 0x3a, renderer FUN_08dc39b6.
  PERFORM strip: G 0x0e735fb8, rect (116, 64, 504, 72), layer 0x3b, renderer FUN_08dc2754.
* Creation sequence (as the main refresh): params memset 52; +8 w, +10 h, +12 = 9, +16 = 0, +20 layer, +28 x,
  +32 y; FUN_08c2d510(&handle, params) -> 0 ok; FUN_08c2acc0(h, 1, 8); FUN_08c2acc0(h, 1, 1);
  FUN_08c2ad4e(h, 2 / 1, stack color 0xffff00ff); FUN_08c2d31a(h, stack {0, 0, w | h << 16}).
  Destroy: FUN_08db5e40(&handle) (destroys and zeroes).
* In PERFORM, layer 0x3a (58) is refused: use 0x3b. G 0x0e736160 gets cleared between frames during PERFORM, so the
  big surface has its OWN handle (our VARS) and G holds it only while FUN_08dc39b6 draws.
* Hook: the perform refresh's one call of the drawability check FUN_08db3f4a (literal 0x08dc2800, load at
  0x08dc258c); in the KEY SHIFT view we return to 0x08dc26d6 (after the strip code) by rewriting PR.

### Title bar

* The UI copies the title model each frame: FUN_08db45fc (one call, literal 0x08db6048 at 0x08db5e92), from
  0x0ba34f80 into the table **0x0ba39ab4**: 2 lines x 8 entries x 0x220 B, **+0x10 color index** (0 white, 1 the
  greyed title's 0xff808080: table 0x0e734870, setter FUN_08db7c4a), +0x14 icon type, +0x28 length,
  +0x2a UTF-16 text. On the main screen (UI mode 1) line 0 entry 0 = title, line 1 entry 0 (0x0ba3abea) = key text.
  In PERFORM the table is empty. Writing the text by hand is undone the next frame: patch it right after the copy.
* Key names spelled as the MK2's list (Filter project): minors Cm Dbm Dm Ebm Em Fm F#m Gm Abm Am Bbm Bm, majors
  C Db D Eb E F F# G Ab A Bb B; Camelot n A / n B (1A = Abm, 1B = B, +7 semitones per step).

### MASTER TEMPO

* The SETTING: the byte **0x0b6c4308** (1 on, 0 off; the key toggles it) - what ks_title reads. The word 0x0b6c3c14
  (and its copies 0x0c0e6b34, 0x0c0e6cd0) is the engine's "engaged" state: setting on AND a tempo offset AND a running
  deck state (cleared in the deck states 2..10 by FUN_08d36260); it is not the switch.
* Its key: raw key buffer 0x0b6c7a28 **+0x55 bit 0x04** (report array 0x0b6c7a30 +0x15 bit 0x10; also +0x89 bit 4).
  Set after the mapper FUN_08d51a56 returns (literal 0x08d50ad0, 2 calls): the stock toggles on its rising edge.
* The panel task's ms clock: P_TICK FUN_08cfbf5c = get_tim's low word (ms); FUN_08cfbf70(t0, ms) = 1 when
  t0 == -1 or (P_TICK() - t0, unsigned) >= ms. The panel task's own hold at 0x08d50a60..0x08d50aaa (raw +0x67 bit 0x40,
  t0 in 0x0e733d8c, 3000 ms) uses both; ks_mapper reads P_TICK once per call.

### Touch, lookup, screen table (Combined)

* Touch chain head literal 0x08d5278c (the Filter's fs_touch before us). Ownership as the Filter does it: our own owner
  flag, the stock region held dead (0x1d), the release passed on.
* Image lookup head literal 0x08b29710 ('raw'); our ids start at the Filter's CMAX (0xacf), 15 ids.
* Our buffers live in the Filter's SLOT (only the TRACK FILTER screens use it). When the Filter's LAST (0x0926f624) is
  not -1, ours count as lost and its LAST goes back to -1. The Filter's SLOT is 136 KB (its MY TAG frames are strips)
  at the image's tail (0x092989c0 in Combined); when our 162,400 B of buffers are larger, build_keyshift.py asserts the
  SLOT is the input's zero tail and grows it to BUFEND (SLOT_EXT 0x6640, zeros), our AREA right after it. Our VARS
  follow the buffers directly: verify_keyshift [2] / [10] check that no write lands on the word at BUFEND (the row
  renderer and every unpack through the lookup head) and that each unpack writes only its own buffer; [10] also checks
  BUF8 = the Filter's SLOT, BUFEND <= AREA, the tail and the extension zero.
* Stage 24 (dsp / dspcpu): its MAIN code goes into the zero run below the DSP program. The DSP program is not pinned: it
  follows the image to the input's end rounded up to 64 KB, so the zero run lies between Key Shift's area and that
  address, and stage 24's limit is min(KS_LIMIT, dsp_base). Its "no word points into the run" scan reaches RUN_TOP
  0x09300000 (the LINK RGB buffer): the run and the program's staging below it. It skips the DSP program's own C6x
  bytes and words equal to the stock app's at the same address (`--stock`, Combined passes APP700; e.g. 0x092cfad8 six
  times from 0x08d6adec), and allows only the upload chain's words that point there, by address and value (the
  uploader's 4 blob pointers + the version literal, dsp_up's L_dlo), plus the mod bytes named in RUN_NOISE by address +
  value (code whose apparent `mov.l @(disp,PC)` is a pool word, e.g. 0x080143c8 = 0x892d2228 in stage 20 code). P1
  0x8... words count only where an SH mov.l @(disp,PC) loads them (bt / bf pairs 0x89xx89xx are everywhere in code).
  Any other word fails the build.
* Screen table in use = the Filter's copy at 0x0927050c: perform entry {0, 0x13f, refresh, exit 0x08dc2740}; we take
  refresh (+8) and exit (+12).

## Next steps

1. Test of Combined full on the player: MASTER TEMPO with a shift stays real time, the sound of the shift (the
   interpolation has no low-pass for shifts up), the GUI on the real touch screen.
2. If needed: a better resampler for shifts up (windowed sinc), the DSP load measured on the player.

## No track loaded - the shift buttons do not change the shift
ks_touch: with the player state 0x0b6c4264 == 0 the '-' / RESET / '+' touch is still ours (pressed look, region dead)
but the shift stays, so the level bars do not fill. verify_keyshift [8].
