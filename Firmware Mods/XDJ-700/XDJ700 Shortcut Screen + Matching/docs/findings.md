# XDJ-700 Shortcut Screen — findings

Goal: bring the XDJ-1000MK2's SHORTCUT screen to the XDJ-700 v1.15. The MK2 opens it with a dedicated switch, which the
700 does not have. On the 700 a **long press of the REKORDBOX source button** opens it, and **BACK** returns to the
screen it was opened from.

## 1. The MK2 shortcut screen (captured live in the MK2 emulator)

Trigger: MK2 panel key **0x13:0x10** (short press). (0x14:0x04 is MASTER TEMPO, not the shortcut key.) The MK2's
SHORTCUT handler is `FUN_0951e51c` (key index 47). The screen occupies the upper area. The info bar (TRACK / REMAIN /
TEMPO) stays visible below it.

| Left (quick settings) | Middle | Right (browse jumps) |
|---|---|---|
| PHASE METER: TYPE 1 / TYPE 2 | `[1] USB` (current media) | TRACK |
| HOT CUE AUTO LOAD: ON / SETTINGS (rekordbox) / OFF | MY SETTINGS: LOAD / SAVE | PLAYLIST |
| QUANTIZE BEAT VALUE: 1/8 / 1/4 / 1/2 / 1 | WAVEFORM COLOR: BLUE / RGB | SEARCH |
| | | MATCHING |

The right-hand buttons jump into the Browse screen in that category. TRACK opens the 【TRACK】 list of the USB stick.
The MK2 strings are at 0x95f4e0e..0x95f4e66 (TRACK/PLAYLIST/SEARCH/MATCHING)
and in the UTILITY cluster 0x80f6d48.. (PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE). They are not referenced
by plain pointers.

## 2. What each tile maps to on the 700

| Tile | Owner on the 700 |
|---|---|
| PHASE METER | Tweaks stage 2 (`build_phasemeter.py`) |
| HOT CUE AUTO LOAD | Tweaks stage 1 (`build_hotcue.py`) |
| QUANTIZE BEAT VALUE | Tweaks stage 3 (`build_qbv.py`) |
| MY SETTINGS LOAD / SAVE | stock (the MY SETTINGS DATA load/save) |
| WAVEFORM COLOR | stock BLUE + RGB from the Colored Waveforms project |
| TRACK / PLAYLIST / SEARCH | stock Browse; TRACK / PLAYLIST through the category request this project adds (section 6) |
| MATCHING | this project (section 11): the 700 keeps its database side (the server's 0x1017, the client's request), the browse side is ported from the MK2 |

So the screen is only complete in the Combined build, where this project goes last.

## 3. The 700 GUI tree

Root window: ctor `FUN_08dfc96c`, re-init `FUN_08dfc944`.

| Field | Contents | How it is set |
|---|---|---|
| +0x38 | record table, 12 pointers | literal 0x08dfcaf8 (RAM 0x0e74d97c = ROM 0x08e7aa20) |
| +0x40 | u16 depth table | literal 0x08dfcafc (RAM 0x0e74d960 = ROM 0x08e7aa04) |
| +0x3c | record count, 12 | `mov #12,Rn` in both functions |
| +0x34 | total object count, 0x259 = 601 | (`mov #2` << 8) + `add #89`: r5 at 0x08dfc946/50/54, r6 at 0x08dfc97e/84/86 |
| +0x28 / +0x2e | the root's child list / count (3) | set by the loader |

Records are in **post-order** with depths `[1,3,3,3,3,3,3,3,3,2,1,1]`:

| Record | Kind | Global index |
|---|---|---|
| [0] | layer (type-4 record, 8 bytes; object type 0x11) | 0x000 |
| [1..7] | the 7 panels (type 0x0d, 20 bytes: flag, box, descriptor) | keyboard 0x01f, dialog 0x041, perform 0x13f, main 0x194, list 0x1db, info bar 0x249, nav 0x254 |
| [8] | background (type 3) | 0x255 |
| [9] | the **screen stack** (record 0x11; object type 0x14), parent of [1..8] | 0x256 |
| [10] | layer, parent of the screen stack | 0x257 |
| [11] | layer | 0x258 |

The loader `FUN_08d29634` fills the flat object array from the last slot backwards while walking the records from the
end, so the global index is the post-order record index. Each object keeps it at +6. `GETNODE(NULL, gi)` (0x08db57b4,
through the root's vtable +0x40) looks objects up by it.

What the shortcut work established about this tree:

- **The root takes exactly 3 children (the layers 0..2).** The loader keeps them in a 3-slot array,
  `local_38[2 - n]` with a u16 n counting down from 3, and gives each object its layer id (+0x10, with the screen-stack
  index << 8). A 4th root child wraps n to 0xffff and is written about 256 KB below that array, which corrupts memory.
  **So appending a root record (a "dummy panel") is not safe.** It boots and looks like stock, but it drops layer 0
  from the root and writes out of bounds.
- **Only what is inside a screen stack is drawn.** SetVisible (base objects: vtable +0x14 = 0x08d237c2; panels:
  vtable +0x60 = 0x08d1eb70, same logic) sets +0xc and flags the nearest type-0x14 ancestor for redraw (+0x58). A
  panel in its own (4th) layer, or in the empty top layer 0x258, is never drawn. A panel's vtable +0x14 is something
  else (a child-list helper).
- A screen stack draws its children in list order (child list +0x24, append cursor +0x28, count +0x2a). The loader
  builds the list in reverse record order: background, nav, info, list, main, perform, dialog, keyboard.
- Every panel ends in a panel-sized type-3 fill, colour 0xff000000. It draws opaque: 0x00ff0000 and 0xffff0000 both
  give solid blue, so the alpha byte is ignored. But the fill is not repainted under an image's rectangle, so a
  transparent pixel (0xf81f) of an image shows whatever was in the frame buffer before.
- **Images inside a panel clip what is behind them** (seen in the emulator). An earlier node is in front (BLUE before
  RGB before 3BAND), and an image hides everything behind its whole rectangle, transparent pixels included: nothing
  behind is drawn there, so its transparent pixels show the screen before (the main screen's rekordbox logo, or
  black). This holds on the first draw and on every state change. The MK2's own screen shows the next segment through
  the same columns. The image records carry no transparency flag (MK2 and 700 records differ only in their
  offsets), and every one of the 700's 1019 images is format 2 with a width that is a multiple of 8.

## 4. The port: the MK2 shortcut panel in the 700 screen stack

`src/build_shortcut.py`:

- **Host.** The panel record is inserted before the background record [8] at depth 3, a child of the screen stack.
  Every object up to the last panel (0x000..0x254) keeps its global index. Only the background, the screen stack and
  the two layers move up by 129, the panel's object count (0x255..0x258 → 0x2d6..0x2d9). The layers stay the last two
  objects. No code loads 0x255..0x258 as a constant: a `mov.w` scan finds only data bytes and two stack-frame sizes.
  The total goes 0x259 → 0x2da (re-encoded `mov #hi` / `add #lo`), and the count 12 → 13.
- **Panel.** The MK2's root record [9], descriptor 0x095c9960, has 108 nodes: types 0 text (44 B), 1 image (24 B),
  3 fill (32 B), 5 container (8 B) and 6 selector group (12 B). They are copied byte for byte; there are no pointers in
  them. Only the image ids change, plus the 3BAND button, the PLAYHEAD option, the moved segment buttons and the frame
  strips below. 128 nodes in all.
- **3BAND button.** The "Ruby" MK2 app differs from the stock MK2 in exactly 6 images: the six states
  0x585..0x58a of BLUE (group 72) show 3BAND. A copy of the BLUE group (images 66..71 + group 72) with Ruby's images
  goes right after the RGB group (79), in the same container, at x 463: RGB's 69 art columns after RGB, as RGB
  (x 394) follows BLUE's 70.
- **PLAYHEAD option**: a label "PLAYHEAD" and a 4-state button. In the media place (`SC_PH_PLACE=media`, the default)
  they sit in the media panel right of MY SETTINGS SAVE (label node (472,114), button (472,133), records before the
  MY SETTINGS container 64), the button as CENTER | LEFT side by side in the WAVEFORM COLOR style (art x 476..594,
  section 15). With `SC_PH_PLACE=phase` (research only) they sit right of PHASE METER, both at x 234 (the left
  section's 4th column, QUANTIZE's "1"), label y 27 / button y 46 as PHASE METER's, and the button is the stacked
  toggle art below. 6 records (label, 4 images, group: copies of the PHASE METER label's, a TYPE 1 image's and TYPE 1's
  group records) go right before the section's container record 11. Every group index the code uses is looked up by its
  source node, not a constant.
  Art (`src/ph_art.py`):
  - the label is set from the MK2's own section-label glyphs: P, A, E of PHASE METER, H, L, D of HOT CUE AUTO LOAD,
    Y of MY SETTINGS;
  - the button copies the MK2's perform-screen pad-mode toggle HOT CUE / BEAT JUMP (0x262..0x267): two
    halves, the selected one filled. CENTER is on top and LEFT below, in the MK2's caption font (below), C one column
    further from E (its open terminals reach its last column);
  - the BEAT-JUMP-selected art has square corners, so it gets the HOT-CUE-selected art's 3-px corners (as the Beat
    Jump project does);
  - one plain row of each half is dropped, so the button is 53 rows like TYPE 1 / TYPE 2.
- **The MK2's caption font** (`src/mk2_font.py`). No TrueType / PFR / BDF font is embedded in either app (the GUI
  library has font calls, but every button caption is a pre-rendered image), so the captions the screen adds are set
  from glyphs cut out of the MK2's own 11-px captions, each taken as coverage against its image's background and text
  colour:
  - C, E, T from the HOT CUE / BEAT JUMP toggle's HOT CUE;
  - N, A from BANK (0x22b); R from RGB; L, B from BLUE; D from DELETE (0x25f); M, O from MEMORY (0x4e4, MONO's
    caption); S from SETTINGS (0x560); K from BANK (0x22b); V from the stock 700's VINYL (0x388), W built from two
    narrowed Vs (the PHASE METER STACKED tile's caption WAVEFORM, set condensed);
  - F = E without its bottom arm: there is no F in this font anywhere;
  - 3 is built from this font's own strokes, as there is no 11-px 3 in either firmware (the 700's and MK2's 1/3, 3/4
    are 14..17 px): TYPE 2's 2 gives the round top and the left terminal, BLUE's B the junction and the wider lower
    bowl (without its stem), and the 2's top arc, mirrored and one column wider, the bottom. Ruby's own 3 is a
    lighter, rounder font, so it is not used.
  Ruby's own 3BAND caption is in that other, wider and rounder font.
- **WAVEFORM COLOR art** (`src/wf_art.py`), all 72x53, six states each:
  - MONO = the MK2's BLUE frame and blue swatch bar (left button: rounded left corners, a straight 1-px right border
    at x69) with its caption erased and "MONO" set in the MK2's caption font (cap top row 31, centred on column 34);
  - RGB = the MK2's RGB, now the middle button, with BLUE's straight border: its rounded right corners (x67/x68 at rows
    0, 1, 51, 52) become the interior (x63, the same 4-px texture phase) and BLUE's x69 column. Its caption is the
    MK2's own;
  - 3BAND = the MK2's RGB frame (right button: rounded right corners) with Ruby's 3BAND bar (x 10..58, rows 13..21:
    the only pixels above the caption where Ruby's 3BAND and RGB differ). Its caption, "3BAND", is in the MK2's
    caption font: RGB's caption is erased with the row's own texture (every interior row repeats every 4 px), and the
    word is blended in RGB's text colour of that state, cap top on row 31 and centred on column 34, as BLUE's and
    RGB's.
- **Images.** 78 images (the MK2's 59: 0x553..0x590 but WAVEFORM COLOR's 4 disabled states, plus the 24x24 badge 0xfe;
  8 strips of its frame 0x552; Ruby's 4; PLAYHEAD's 5), 538 KB raw, are appended after the image, compressed (below).
  The MK2's badges of players 2..4 (0x101 / 0x104 / 0x107) are the last three ids, their transparent digits filled as
  0xfe's (section 6, "The media badge"). The PHASE METER STACKED tile (`TW_PM_STACKED=1`) adds 4 more images.
  They get ids 0x800.. behind an extended image lookup:
  - in the stock case the lookup head is patched (`mov.l @(+8),r1; jmp`);
  - in a chained case we go in front of the literal at LOOKUP_FN+8. That is either an earlier stage's head of that same
    form, entered with `macl` pushed, or the Tweaks project's `mov.l @(+8),r0; jmp @r0`, entered as the lookup itself.
    In the Tweaks case our ids push `macl` themselves, and every other id goes on to Tweaks' hook with r0 = its
    address, as its head leaves it.
- **Segment buttons.** Every panel image is transparent only in whole columns on its right: 2..7, the art's width
  rounded up to 8 px. The badge is the exception, with transparent pixels elsewhere too. In the segment rows (PHASE
  METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE, WAVEFORM COLOR) those columns lie over the next segment's first
  ones, which is behind. On the 700 that gave a 2–3 px gap showing the screen before (section 3). So:
  - a button whose transparent columns lie over a button behind it gets them on its left instead, and moves left by as
    many columns. That is 8 buttons, 36 images, 2–3 px. There they lie behind the segment in front, or over the
    panel's frame image;
  - every transparent pixel left becomes what the MK2 shows through it: the static art behind it, which is black in
    every case here.

  Each visible pixel is then painted by exactly one image, whatever state each button is in. The build asserts that no
  button behind shows through anywhere. The tiles follow each button's art.
- **The frame as strips** (for RAM). The MK2's frame image 0x552 (node 106: 768 x 288 at 14, 8, right in
  front of the panel's black fill) is black except its 1-px grey lines (0x5acb: the outline with anti-aliased corners,
  the dividers at x 299 and 587). As one image it is 442 KB, which pushed the chain with Colored Waveforms past that
  project's RGB buffer. The build keeps only its non-black pixels: per 8-px column block, each run of rows with any
  non-black pixel, neighbouring blocks with the same run joined. That gives 8 disjoint strips, 21 KB: three full-height
  8-px columns (left edge, x 299, right edge), the x 587 divider (rows 20..266), and the top and bottom rows on either
  side of x 299. They take the frame's place in the node list (behind every button, in front of the fill), so the fill
  gives the frame's black and the strips its lines. They are cut after the transparent-pixel pass, which reads the
  whole frame.
  - `verify_panel` checks that the strips are disjoint, whole 8-px blocks and hold every non-black frame pixel. Its
    offline render draws the MK2's whole frame image on the reference side, so the strips are compared with the
    original.
- **WAVEFORM COLOR's disabled states.** States 4 / 5 of
  the three WAVEFORM COLOR groups are the MK2's greyed buttons (it disables them without a stick; images +2 / +5 of each
  set, e.g. 0x587 / 0x58a). With `GREY_MK2=1` (the default, section 14) state 4 is the greyed look of a tile whose
  context has no usable media and is kept; state 5 is never shown, so its 3 images are not stored (nodes show state 0's
  image). With `GREY_MK2=0` nothing sets them (a tap works without a stick, section 6) and all 6 images are dropped.
  LOAD / SAVE keep their disabled state (no stick; LOAD also while a track plays), and so do TRACK / PLAYLIST / SEARCH /
  MATCHING with `GREY_MK2=1`, which share their 3 images; with `GREY_MK2=0` their disabled art is not stored.
- **Compressed images, one buffer** (for RAM). Raw, the images took 584 KB, 488 KB of it the 64 segment
  states of 72 x 53. Now:
  - each image is an LZ77 stream on 16-bit pixels (`src/img_lz.py`: literal runs, and matches of n pixels from d back,
    which may overlap; d = 4 copies the buttons' 4-px texture, d = the width the row above). 538 KB → 76.6 KB;
  - the lookup unpacks an id of ours into **one** shared buffer, `SLOT` (17.6 KB, the largest image: 160 x 55), unless
    the buffer holds it already (`LAST`, −1 while unpacking). Every record of ours points at `SLOT`. The unpacker is about
    40 instructions in the lookup itself;
  - this is safe because the 700 reads an image's pixels only right after looking it up, in the same call. The image
    object's draw `FUN_08d255d2` looks up its id (object +0x44), takes the record's pixel pointer (+0xc) and blits it
    before it returns (`FUN_08c2d3b4` → `FUN_08c36326` → `FUN_08c36304` → `FUN_08c30fb8` → `FUN_08c2ee6c`). The loader
    `FUN_08d22082` and SetImage `FUN_08d20b60` only read the size. The draw helper `0x08d20d60` follows the same
    lookup-then-blit pattern;
  - **the blit is the SH7724 2D engine, not CPU loops.** `FUN_08c2ee6c` draws only 8-bit palette
    images with the CPU. An RGB565 image goes to the engine: `FUN_08c938b0` builds its command list (source 0x4c, source
    pitch 0x58 in 8-pixel steps, colour key 0x80), `FUN_08c92d46` starts it, and `FUN_08c9408e` waits for its end
    (infinite timeout) before the draw returns. So the read still happens inside the call, but by DMA, from RAM. The
    emulator runs the same command lists (`gfx2d_blit`; `CDJ_2DG_LOG=1` logs every blit): opening the screen logs
    3,899 blits with the source at SLOT;
  - **cache rule:**
    - the app runs with a copy-back operand cache: CCR = 0x105, written at 0x08000886, so WT = 0 for P0;
    - the unpacker writes SLOT through its cached address, so the engine could read stale lines (part of the
      previous image). The emulator has no cache model and cannot show it;
    - the unpacker therefore writes every line it wrote back to RAM (`ocbp` per 32 bytes, as the stock DMA flush
      `0x08b3bdb0` does), then `synco`, before `LAST` names the image. `verify_panel` checks the order;
    - the other CPU-made images of these mods obey the rule: the hot cue colour clones and phase meter canvases
      are written through the uncached P2 mirror + `ocbi`; the Beat Jump / 8 hot cues images are compressed the
      same way, with the same write-back;
  - **cost:** each draw of another image unpacks it again (an open draws about 40). The unpacker takes about 5 instructions
    per pixel, about 0.2 M pixels for a full redraw;
  - `verify_panel`: every stream decodes to its image (Python), every record points at the buffer, and the lookup
    unpacks in the SH-4 emulator. The checks then run on what the lookup unpacked: the per-image art and the offline
    render against the MK2. It also checks that the unpacker writes only the buffer and `LAST`, and only for another
    image;
- **Class.** The MK2 shortcut class is the 700 panel-class template (same code, same message ids
  0x1000b/8/9/a/15). The panel gets a private copy of the 700 nav class (code block 0x84 bytes + its 36-word vtable).
- **Header.** The MK2's header, with our class, node table and depth table. Record: box 4,4,800,319, flag 0 (hidden).

## 5. The shortcut screen as a screen mode (as on the MK2)

### How the GUI picks what is on screen (700 and MK2 alike)

1. **UI mode.** The UI task keeps the mode in MODE_VAR 0x0ba371d4. `getmode` is `FUN_08db0df4`. `setmode` is
   `FUN_08dab058`, which queues `BROWSE_CMD MODE_CHANGE`.
2. **Applying a mode change.** The UI task's message handler `FUN_08dcd52c`, case 0x1002, stores the mode after
   passing it through `FUN_08db85d8`. That check keeps 1..7 and turns anything else into 0.
3. **Display mode.** The UI task writes its display state into the shared buffer 0x0ba34f2c. The display mode at +4
   comes from `FUN_08db1ba0(UI mode)`; an unknown UI mode gives 2. The display task copies the whole 0x226c-byte
   struct into 0x0ba39a60 (`FUN_08db45fc`).
4. **Screen manager.** The manager at 0x0e7369e8 applies the display state in `FUN_08dd2c0e(_, 0)`. The selector is r5.
   - A record table (+0x14, 0x18 bytes per display mode) gives the screen for each display mode.
   - For each entry of the screen table (+0x10, `{id, panel gi, enter, exit}`), the screen's panel is shown and its
     enter function called if it is that screen. Otherwise the panel is hidden and its exit function called.
   - **Only the active screen refreshes.** This is what stops the browse list's scrollbar and the perform waveform from
     drawing through.

UI modes, display modes and screens on the 700:

| UI mode | Screen | Display mode | Screen id |
|---|---|---|---|
| 1 | main | 2 | 1 |
| 2 | browse | 0..12 | 2 (list) |
| 3 | TAG LIST | 1, 3, 4, 7 | 2 |
| 6 | UTILITY | 9, 10, 23 | 2 |
| 7 | perform | 0x15 | 0 |

The 700 has 5 screens and 24 display modes. The MK2 has 9 screens (6 = the shortcut panel, gi 0x438, enter
`0x09537c0e`, which fills it) and 31 display modes. MK2 display mode 30 is `{6, -1, -1, 2, -1, -1}`. The MK2's
SHURTCUT key (`FUN_0951e51c`, log "@Ui_BrowseKey> KEYCMD SHURTCUT") toggles between UI mode 10 and the previous mode.

### The port

All the following are done in `build_shortcut.py`.

- **Screen 5 = the shortcut panel.**
  - The screen table is copied, plus `{5, panel gi, sc_enter, –}`.
  - The manager init's literal 0x08dd2dc0 is repointed.
  - The apply loop's `mov #5,r14` at 0x08dd2c7c becomes `#6`.
- **Display mode 24 = the MK2's record 30**, with screen 5. The record table is copied plus that record, and the
  literal 0x08dd2db8 is repointed.
- **UI mode 10.**
  - `FUN_08db1ba0`'s entry jumps to `sc_dmode`, which returns 24 in UI mode 10; otherwise the 6 overwritten
    instructions run and the stock function continues.
  - The MODE_CHANGE handler's literal 0x08dcd978 for `FUN_08db85d8` goes to `sc_norm`, which also keeps 10.
- **Keys.**
  - The key table is 0x0BA39730: 12 × {pressed, ticks, stage, handler}, filled by `FUN_08db1f40` through the one
    literal 0x08daaac4. Slot 0 is REKORDBOX (panel report bit 0x13:0x01), slot 10 BACK.
  - `sc_keyinit` puts `sc_key` in slot 0 and `sc_back` in slot 10, and keeps their stock handlers. The other 10 keys
    are stock.
  - The stock REKORDBOX handler `FUN_08db2266` runs once, at the press: pre-step `FUN_08db4342`, source select
    `FUN_08dab0d8(4)`, then `FUN_08db2096`, which clears the stage of all 12 keys, so its release never reaches it
    (every stock key handler clears the stages; so does the UI event GO_TOP_DIRECTORY 0x20, always, and GO_PLAYMODE
    0x10 when the UI mode is not 1 already: in mode 1 it skips both its `setmode(1)` and the clear, 0x08dcf81e; the
    key-table init `FUN_08db1f40` only stores the 12 handlers, it clears nothing). The state machine `FUN_08db1f82`
    reports a release only while the key still has a stage.
  - The button's look is the display task's nav-button builder `FUN_08dcf984` (its one literal 0x08dc8d88, called from
    `FUN_08dc7f30`): the rekordbox word (+8, 0x0c0e6d80) = lit (its source selected, `*(0x0c0ccb84)`) + 2 × pressed
    (the raw key bit +0x66 & 0x10, live). On hardware the key is touch region 5 (18,76 68x81, handler 0x08dd075c), which
    sets that bit while the finger is on it.
  - **`sc_key`** decides a press by its stage:
    - short (released at stage 1, up to 166 ticks): the stock handler once, at the RELEASE; the pressed look comes
      with it (`rb_state`, below);
    - long (stage 2 at tick 167): it saves the mode and calls `setmode(10)` once; nothing of the key's own (no stock
      handler, no pressed look, no source change) at any later release, also not after BACK;
    - first seen at its release with stage 2+ (the UI task late): it opens then;
    - `fired` (VARS+0) = this press opened the screen. Stage 1 held is always a new press and clears it, and `rb_state`
      clears it once the key is up with no stage left, so a release that never came (another key or a UI event
      cleared the stages while the key was held after the opening) does not swallow the next press. Only both
      the UI and the display task stalled for the 0.5 s of the next press's threshold would still lose that press.
  - **`rb_state`** wraps the builder (literal 0x08dc8d88): the rekordbox word keeps lit and shows "pressed" only for 3
    display cycles from a short press's release (the pulse byte VARS+0x19, set by `sc_key`). The held key never looks
    pressed. The builder runs on every call of `FUN_08dc7f30` (no path of it returns without the call: static CFG),
    which the display loop at 0x08dcf528 calls every cycle, so the pulse counts down in every display
    mode. How long a display cycle is depends on the screen refresh rate: the pulse is 3 cycles, about 100 ms (30 fps) to
    300 ms (10 per second).
  - **The finger that long-pressed the button** is ours on no tile until it lifts (`sc_touch`, below). Without this
    the screen would take it as a new touch and the tile under it would act at once (x ≥ 29: PHASE METER TYPE 1 at
    y 76..103, HOT CUE AUTO LOAD ON at y 137..157). `sc_touch` holds any finger that is already down when the screen
    takes the touch, also one that slid off the button after the threshold with the UI task late.
  - Accepted differences from "stock at the release": another key pressed during a short hold takes the press
    (REKORDBOX then does nothing; each stock handler's stage clear decides it); sliding off the button before the
    threshold counts as its release; a short press of the panel key in UI mode 10 (emulator only: the touch button is
    under the screen) selects the source and so leaves the screen.
  - **`sc_back`**: in UI mode 10, BACK calls `setmode(saved mode)` and swallows the press up to its release (its
    'held' flag VARS+0x10). In any other mode BACK is stock. The flag has the same lost-release twin as `fired`
    (another key's stage clear while BACK is held, e.g. a REKORDBOX tap's release): its own rule clears it at a new
    press's first tick, and `rb_state` also clears it once BACK is up with no stage left, so a
    UI task that first sees the next BACK press after its first tick does not swallow it.
  - Races accepted: a new press that starts within the few microseconds in which the
    UI task handles the previous release (inside the stock handler's stage clear) is lost for its whole hold, and a
    double tap whose second press starts before the UI task has seen the first release gives one source select. Both
    need a new press microseconds after a release: impossible on the touch button (the stock touch parser holds a lift
    for 12 reports and settles a touch-down for 3, 0x08d52428 / 0x08d523a6), only the emulator's panel key can. A
    second short press whose release lands inside `rb_state`'s 3-instruction read-modify-write of the pulse can lose
    its pressed look (cosmetic).
  - Every other key works as in stock. BROWSE, TAG LIST, MENU, PERFORM and the rest switch the mode away from 10, which
    closes the shortcut screen by itself.
- **`sc_enter`** is the screen's enter function, run in the display task on every apply. It moves the panel up the
  screen stack's child list to just below the dialog panel. A stack draws its children in list order, so the panel
  covers the nav / top bar as on the MK2, while dialogs and the keyboard still come on top.
- **The rekordbox source button says "- SHORTCUT".** The 700 and MK2 mark a long-press action with a
  smaller secondary label starting with "-": BROWSE "- SEARCH", MENU "- UTILITY", INFO "- LINK INFO", MEMORY
  "- DELETE", the MK2's SYNC "- INST.D.".
  - The button is 4 stock images: 0x35c / 0x35d with the lit source bar, 0x35e / 0x35f without, each normal /
    pressed. They are 72x81 with 68 art columns: the logo at rows 19..49, the wordmark at rows 58..66, the source bar
    at columns 4..8.
  - `src/rb_art.py` redraws them in place (same size, same records; the build checks that the input still has the
    stock pixels):
    - the logo and the wordmark move up 6 rows. Every interior row is one 4-px pattern of a dithered gradient, so each
      pixel moves as its difference from its row's background; the white art and its faint dark shadow move together;
    - "- SHORTCUT" uses the glyphs of the 700's own 9-px secondary labels (from its top bar's "- SEARCH",
      "- UTILITY" and "- LINK INFO"). At that size the word is 72 px, wider than the 57 px between the source bar and
      the border, so it is scaled to 52x9 (about 7-px capitals), set 2 px lower;
    - its colour is "- SEARCH"'s, normal / pressed.
  - `verify_panel` checks that all 1019 stock images are unchanged but these 4, and in those only the interior right
    of the bar.

### Verification

- **`src/verify_mode.py`** drives the firmware's own code against stock:
  - the key-table init, key state machine and dispatcher, the stage clear and the real stock REKORDBOX handler;
    every path of the REKORDBOX / -SHORTCUT key with its look: short press (3 / 166 ticks) and long press
    (167 / 400 / 700 ticks) in UI modes 1, 2, 6, 7, 11, BACK after the opening and while still held, another key
    during the hold before and after the opening, UI mode 10, a lost release followed by a short and a
    long press (also first seen at stage 2), the UI task late, the display task (`rb_state`) run between any two
    instructions of the key handling, and the long-pressing finger on the touch path. It also covers: any finger
    already down when the screen takes the touch (slid off the button, also with the screen opened late at the
    release; PERFORM's tap that sets mode 10 back), a lift outside mode 10, BACK held 400 ticks, BACK's lost release
    with the next BACK first seen after its first tick, and the display task between any two instructions of a BACK
    press in mode 10;
  - the mode check and the display-mode function;
  - the screen manager's apply, with display modes 24 and 2.
- **Behaviour.**
  - Open from main, browse or perform, then BACK: the UI mode / display mode pairs are 1/2 → 10/24 → back to 1/2,
    2/0 or 7/21.
  - The four open views are pixel-identical, whatever was below. Nothing draws through any more.
  - BACK restores main and perform pixel-identically, and browse apart from stock's one-time "MY SETTINGS DATA was
    found" popup.


## 6. Touch and the tiles (stage 4)

### How the 700 handles a touch

- The panel task's touch handler is `FUN_08dd0128(touching, x, y, raw key buffer)`, reached through one literal at
  0x08d5278c. The Beat Jump mod chains its perform wrapper on the same literal.
- It maps the touch to a region of the region table 0x080d5d38 (`{x, y, w, h, handler}` × 0x1d) for the current UI
  mode. The current region is in 0x0c0e75bc (0x1e = none, 0x1d = dead).
- A region's handler only sets a bit in the raw key buffer (BROWSE = +0x67 bit 3, ...): a touch is a key press. It does
  not go through the object tree.
- In UI mode 10 the "other modes" path would still hit the top bar, the source buttons and the main screen's buttons
  under the panel.

### The port

- **`sc_touch`** sits on that literal; outside UI mode 10 it is the previous handler. A lift there also ends a touch
  of ours: the screen left with a finger down kept the owner flag until the first report
  without a touch back in UI mode 10 (a return without `sc_open`: PERFORM restores the mode it saved, 0x08db25c6; in
  mode 10 Key Shift's MASTER TEMPO long press pulses PERFORM). With the stock parser that report always comes before
  a new touch (its 3-report settle), so no tap is lost on the hardware path; the state is
  now clean at once.
  - In UI mode 10 it owns every touch that starts above the info bar (y < 319). The stock region is held dead, the tile
    under the finger is recorded, and "over it" is tracked while the finger moves.
  - A finger that is already down when the screen takes the touch is ours on no tile until it lifts:
    the stock handler stores REGION_VAR 0x0c0e75bc = 0x1e at every report without a touch (0x08dd0184) and keeps a
    region while a touch lasts, so a new touch of ours that finds anything but 0x1e there started before the screen:
    the button that was long-pressed (region 5), a slide off it (0x1d), the PERFORM tap that set mode 10 back (region
    4, over TRACK, which would jump at once). The stock touch parser calls the chain on every report (0x08d52644), so a
    stale value is replaced at the first report without a touch.
  - A release over that same tile leaves it as the pending action.
  - A touch that starts on the info bar (TIME, VINYL BRAKE, SLIP, SYNC, MASTER, the needle strip) is stock, from press
    to release.
- **Tiles:** 19 button groups (20 with the PHASE METER STACKED tile), each tile the button's art in screen coordinates (`TILES`, 12 bytes each, with its
  option: 1..3 WAVEFORM COLOR, 4 PLAYHEAD).
- **The refresh** (`sc_enter`, in the display task) sets each tile's group: selected (from its
  setting) + pressed (finger on it), through `SETGROUP` 0x08db5858, only when it changes. Then it runs the pending
  action. Group states:
  - 4- and 6-state tiles: 0 normal, 1 selected, 2 pressed, 3 selected + pressed (4/5 disabled, unused);
  - 3-state tiles (LOAD / SAVE, TRACK / PLAYLIST / SEARCH / MATCHING): 0 normal, 1 pressed (2 disabled).
- **WAVEFORM COLOR BLUE / RGB / 3BAND** uses the stock routines the MK2's tap uses:
  - the device-ready check `FUN_08cfaa94(player, USB)`, then `FUN_08cfac26(player, USB, 1 | 3 | 4)`; the settings task
    applies it and writes DEVSETTING.DAT;
  - with no stick, the device byte 0x0a8be93a is set directly;
  - the selected tile follows that byte.
  - **Flash copy.** The tile runs the settings record packer, so the player's own copy of the setting follows at
    once. When the input has the Colored Waveforms setter `wc_set` (found by its head and pool; Combined passes
    stage 5's address as `SC_CW_WC_SET` and the build fails on a mismatch), `sc_wfset` tail-calls `wc_set(value >> 1)`.
    It does the same ready check / stock setter / byte, then waits with the task delay (2 ms, at most 25 times, in this
    display task like the SEARCH tile's wait) until the settings task has applied the value, and packs the record. The
    settings task applies the block to the device table before it writes DEVSETTING.DAT, so the wait does not include
    the stick write. The packer keeps no colour in the flash record (record byte 5 bits 6..7 are cleared, boot =
    BLUE), so the tile and MY SETTINGS stay the same path. Without `wc_set` (the stock or Tweaks app) the tile keeps
    its own code and there is no flash copy.
    verify_touch: the pack sees the new colour after 2 simulated delays, gives up after 25 (packs what the byte says),
    packs at once without a stick or when the setter refuses; check_combined [8] checks the literal.
- **PLAYHEAD** (selected = LEFT) toggles CENTER / LEFT. It is the Tweaks project's WAVEFORM CURRENT POSITION (its
  `build_wcp.py`):
  - its option byte `WS` (1 CENTER / 2 LEFT), which both detail rasterizers read;
  - its pick `wp_set(r4 = value)`: the byte, the flash settings record and the stick's DEVSETTING.DAT byte 13.

  The build finds `wp_set` in its input by its head (`sts.l pr; mov.l r8; mov.l r9; mov r4,r8; mov.l WS,r1; mov
  r8,r0; mov.b r0,@r1; mov.l <record packer 0x08d69b92>,r1`). The tile reads `WS` and calls `wp_set`. Without the
  Tweaks stage (the stock app) the tile keeps a byte of its own: it shows and toggles, nothing else reads it. The
  shortcut build runs on the Tweaks app as well (the image lookup chained in front of Tweaks' hook, see section 4).
  With the Tweaks app and this stage:
  - taps toggle `WS` 1 → 2 → 1 → 2, and the "last stick value" byte follows (the stick's block is written);
  - with a track loaded the main screen's playhead line sits at x 240..242 with LEFT and 365..367 with CENTER.
- **Quick settings: PHASE METER TYPE 1 / 2, HOT CUE AUTO LOAD ON / SETTINGS / OFF, QUANTIZE BEAT VALUE
  1/8 / 1/4 / 1/2 / 1** drive the Tweaks stages' own settings. The build finds each in its input by code:

  | setting | Tweaks stage | variable | values | found by |
  |---|---|---|---|---|
  | PHASE METER | 2 | `PMS` (0x0952b000): +0 type, +1 0xa5 = valid | TYPE 1 0, TYPE 2 1 | its MY SETTINGS pick: `mov.l PMS,r1; mov r3,r0; mov.b r0,@r1; mov #0xa5,r0; mov.b r0,@(1,r1)` |
  | HOT CUE AUTO LOAD | 1 | `AUTOLD` word (0x080f6030) | SETTINGS (rekordbox) 0, ON 1, OFF 2 | its Utility setter `al_set` |
  | QUANTIZE BEAT VALUE | 3 | `QV` word (0x091be000 on the Tweaks chain, 0x092ae000 in Combined) | 1 0, 1/2 1, 1/4 2, 1/8 3 | its Utility setter `qb_set` |

  - The Combined build also passes the addresses from the Tweaks stages' symbols,
    `SC_TW_PMS` (stage 10 `PMS`), `SC_TW_AUTOLD` (stage 1 `AUTOLD`), `SC_TW_QV` (stage 11 `QV`), `SC_TW_WS` and
    `SC_TW_WP_SET` (stage 12 `WS`, `labels.wp_set`): all five or none. Given, the code search must find exactly these,
    or the build stops (a setter whose first instructions changed would leave its tile on a private word, OWNSET /
    VARS + 0x14, with every verifier passing: verify_touch takes the addresses from this stage's own symbols). Without
    them (standalone builds) the search alone decides, and a tile left on its own word is noted on stderr.
    The bytes built are the same either way (Combined stage 17 byte-identical).
  - Tile options 5..13 index a table `OPTS` {variable, value, size, flags}.
  - **Refresh:** a tile is selected while its variable holds its value. PHASE METER only counts with its valid byte; without
    it, TYPE 1, as the stage itself reads it.
  - **Tap:** writes the value (PHASE METER: and the valid byte), then runs the settings record packer `FUN_08d69b92` (no
    arguments; every Tweaks stage's pack hook is chained on its entry). That is exactly what the stages' own picks do, so
    the flash record follows. Its renderers, the info bar and the engine read the variables directly.
  - **Without the stages** (the stock app) each setting is a word of the screen's own: it shows and switches, and nothing
    else reads it.
  - **`verify_touch`:** every tile's tap, its value, the valid byte, the pack call, the next refresh's states, a value set
    elsewhere, and the invalid PHASE METER byte.
  - **With the Tweaks app and this stage:**
    - the screen opens on the stock defaults (TYPE 1, SETTINGS, 1);
    - TYPE 2 / OFF / 1/4 taps set PMS = 01 a5, AUTOLD = 2, QV = 2. The newest flash record then reads byte 5 = 0x14
      (QV 2 in bits 3..5) and byte 7 = 0x06 (OFF in bits 0..1, TYPE 2 in bit 2);
    - the info bar says "QUANTIZE : 1/4" right away, and UTILITY shows 1/4 Beat and OFF;
    - the main screen draws the TYPE 2 meter;
    - TYPE 1 / ON / 1 taps set them back
- **The launchers: MY SETTINGS LOAD / SAVE and TRACK / PLAYLIST / SEARCH / MATCHING**, as on the MK2
  (`FUN_0951ed8e`, `FUN_0951eea0`, `FUN_0951e588..e778`). Tile options 14..19, with a table `LMASK` of what each needs:
  bit 0 the stick ready, bit 1 MY SETTINGS loadable (its second half, `L_SHOW`: whether the tile greys). A tile that
  cannot act does nothing when tapped; LOAD / SAVE then show their 3-state group's state 2 (greyed, as the MK2 greys
  them), the browse jumps stay as they are (below). The refresh works out both bits first (`q_avail`).

  | tile | action | enabled while |
  |---|---|---|
  | LOAD | `FUN_08d9c9ce(0 = this player, USB)`, the MY SETTINGS load poster: the MK2's `FUN_094f9e3a` byte for byte, and what the 700's MENU popup calls for its LOAD row (literal 0x08b8d080) | `FUN_08cf4e7e(0, USB)` (the MK2's `FUN_0943f0a4`): the stick's MY SETTINGS found, and the deck not busy (`FUN_08d86b24`) |
  | SAVE | `FUN_08d9ca42(0, USB)` (`FUN_094f9eae`; popup literal 0x08b8d07c) | the stick ready (`FUN_08cfaa94`, as WAVEFORM COLOR) |
  | SEARCH | SETMODE 2 (the BROWSE key's own mode setter), then `FUN_08dab1dc` GO_SEARCH_CATEGORY, what holding BROWSE does | the stick ready |
  | TRACK / PLAYLIST / MATCHING | the SEARCH sequence with the category TRACK 4 / PLAYLIST 5 / MATCHING 26 in `JKIND` (below) | the stick ready |

  With `GREY_MK2=0` the four browse jumps are never shown greyed: their 3-state groups' state 2 shows state 0's image,
  whose art (one 160 x 55 set the four share) is not stored (`BR_DROP`; the table above's "enabled while" still holds
  for the action: a tap without a stick does nothing). With `GREY_MK2=1` (the default, section 14) they grey as the MK2
  greys them and keep that art. LOAD / SAVE keep their disabled art (`L_SHOW`).

  - **SEARCH needs two things the key handlers get for free.**
    - SETMODE and GO_SEARCH_CATEGORY are both browse commands in **one** slot: `BCMD` 0x0ba371a8 (+4 its argument),
      1 = MODE_CHANGE, 3 = GO_SEARCH_CATEGORY. The browse side clears it when it takes the command. Posted back to
      back, the mode change is lost, so the tile waits for the slot to empty between the two: task delay
      `FUN_08e0335c`, 10 ms steps, at most 200 ms.
    - The slot is taken by `FUN_08daaa98`, which only the UI task `FUN_08dcf5c0` runs, after each event it wakes for:
      `wai_flg(*0x0a8bcdf8, 0xffffffff, OR + clear)`. The key handlers set that flag, but the display task, where the
      refresh runs, does not. Without a wake, MODE_CHANGE sits in the slot for seconds. So each command is
      followed by `set_flg(*0x0a8bcdf8, 0x80)` (`FUN_08e009ac`). The UI task has no handler for bit 0x80 (it tests 1,
      2, 4, 8, 0x10, 0x20, 0x100, 0x200, 0x400 and 0x10000+), so the bit only wakes it.
  - **TRACK / PLAYLIST / MATCHING: the category jump.** The MK2's tiles (`FUN_0951e588` TRACK, `FUN_0951e660`
    PLAYLIST, `FUN_0951e6ec` SEARCH, `FUN_0951e778` MATCHING) all do the same: a busy check, UI mode 10, the category's
    availability (`FUN_0951a034`: a rekordbox database, per-category flags), then `FUN_0950fa8e(category)`: browse
    command 3 with the category in the slot's +4. Its receiver turns that into a database request "jump to category"
    (message 0x709, type 13, +0x76 the category). The 700 has the same path for SEARCH only, with the category fixed
    at both ends:
    - UI side: the receiver's GO_SEARCH_CATEGORY (message 0x100a, `FUN_08dcd52c`) calls `FUN_08db0784` through the
      literal 0x08dce2ac. It requests `FUN_08db083c(ctx, 13, 8, 18, 0, 0, 0)` and shows the list. **`jreq`** is that
      function with the category taken from `JKIND` (18 = SEARCH unless a tile set it; one shot, `jreq` puts 18
      back, and the tile puts it back itself after 300 ms if the request never came);
    - database side: the type-13 handler `FUN_08b9427e` converts the category (`FUN_08b9dc36`, literal 0x08b943a4),
      refuses anything but 18, and builds the list with 18 as its 5th argument (`FUN_08b7c628`, literal 0x08b94648).
      **`kconv`** keeps the converted category in `KVAR` and answers 18 for 4 / 5 / 26 too; **`lbuild`** puts `KVAR`
      in the 5th argument, as the MK2's `FUN_092bb018` passes its category.

    Zero media context (as SEARCH) is enough: TRACK opens 【TRACK】 (every track), PLAYLIST the playlist
    tree, MATCHING 【MATCHING】 (with `src/matching.py`), and BACK lands on the root with the cursor on that row.
  - **The media name** (the MK2's `0x0952ab88(panel, 0x33, name)`): node 0x33 (ours `MEDIA_NODE`) gets "USB" through
    SetText while the stick is ready, and "Not Loaded." otherwise (as the MK2's media-info name without media, stock MK2
    no-media shot), only when that changes (`VARS+0x17`: 0 not yet, 1 none,
    2 USB; `sc_open` clears it). The badge, node 0x35: see "The media badge" below.
  - **Line 2 of the media area.** The MK2's refresh also sets node 0x34 to the media's name:
    `0x0952ab88(panel, 0x34, 0x0da7802e, 1)` (its media-info struct 0x0da77de4 + 0x24a; 0x0952ab88 = colour from its
    table, the UI font, SetText `0x0952ae80`, show). The 700 keeps the same name in its media table, the one its own
    USB device panel lists first ("Emulator USB", `media__usb_device_info`): `FUN_08cf490a(device, slot)` =
    0x0a8be6b4 + device * 0x3fc + slot * 0xa4, +0 the name (UTF-16, at most 0x40 bytes; +0x40 the date, +0x78 songs,
    +0x80 playlists). The device preview `FUN_08b99b50` gets it through the same getter (literal 0x08b99ea8) and hands
    +0 to its item writer `FUN_08b91dbe`, which copies UTF-16 (`wcsnlen` x 2). Device 0 = this player's own media:
    `WF_READY` (`FUN_08cfaa94`) maps this player's number to 0 and reads its state word 4 bytes before the record
    (0x0a8be6b0 + ...); the unmount (`FUN_08cf4938`) clears the record. The port (`q_avail` / `q_name`): no stick ->
    SetText(node 0x34, "") once (and NAMEBUF emptied, so the next stick's name is set anew); stick ready -> every
    refresh compares `FUN_08cf490a(0, USB)` + 0 with NAMEBUF and only when it differs copies it (at most 32 chars, so a
    full field still ends) and SetTexts node 0x34. Node 0x34's MK2 record equals 0x33's but its box (x 0x144..0x25a,
    y 0x36..0x51; shown, the same colour), so plain SetText draws it as "USB" is drawn. `verify_touch`: "Not Loaded." +
    "" without a stick, the name with it (getter called with (0, 3)), no call when unchanged, a changed name, a 36-char
    name cut to 32, no record, an emptied record, the same stick out and back in, and the stock getter itself
    (0x0a8be6b4 + 3 * 0xa4); `verify_panel`: node 0x34 = the MK2's, its box, shown as 0x33. `sc_open` also empties
    NAMEBUF, so every opening sets line 2 again with node 0x33 and the 4 labels, under the
    font just selected for the UI language (a language change while the screen was closed); `verify_touch` checks the
    reopen sets 'Emulator USB' again and the next refresh sets nothing.
    **Its x:** the MK2's refresh moves node 0x33 to x 0x162 once its badge is set (`FUN_09537790`: r12 = (1 << 8) + 98,
    0x144 if `0x09523e26` fails, then `0x0952221a(panel, 51, r12)`, which writes the object's box x0 +0x18). The record
    says 0x15b, which would put "USB" 7 px left of the MK2's. The badge always shows here, so the record gets 0x162: "USB"
    then covers columns 359..396 as on the MK2, the same ink pixel for pixel;
    with Tweaks stage 7 (the MK2 font) the anti-aliasing greys are the MK2's too.
    `verify_panel` checks every text node's box against its MK2 record, the media name's x0 against 0x162.
  - **The media badge.** The MK2's refresh (`FUN_09537790`, 0x09537b8c..0x09537bf6) sets node
    0x35 to `FUN_09524318(*(short *)(0x0da77de4 + 0x14), 0, 0)` through `FUN_09523e26(panel, 0x35, image)`.
    `FUN_09524318` maps an icon index (< 0x71) through three halfword tables, one per state (RAM 0x13bc879c / 879e /
    87a0, 6 bytes per icon; ROM copy 0x095f2614). Icons 0x50..0x53 give 0xfe / 0x101 / 0x104 / 0x107 in state 0 (each
    with 2 more states after it). The 700's browse list uses the same icon numbers for its player badges (MATCHING's
    "PLAYER n" rows: icon 0x4f + n, section 11). That the MK2's media word holds the player number is read off this
    table, not traced to its writer.
    The 700 side is traced. `FUN_08cf9520` is the stock "this player's number" getter: 76 callers, among them the
    LINK packet builder (0x08de6172 stores it at +0x24). With `SET = 0x0a8be548` (the settings words of
    `docs/SETTINGS_RECORD.md` in the Combined project):
    - `SET+0x04` is UTILITY **PLAYER No.**: 0 AUTO, 1..4. Its UTILITY row (record 0x08e63620, 5 options "AUTO" "1"
      .. "4") reads it through `FUN_08cf3f66` (at 0x08dd12dc) and its commit 0x08dd1d0e writes it through
      `FUN_08cf3f5a`;
    - `SET+0x9c` is set while the player is on the LINK: `FUN_08cf94b4(v)` stores v (and v == 1 at 0x0a8be59c), called
      by the LINK-up code (0x08d7bd56);
    - `SET+0xa0` is the number the LINK-up code assigns (0x08d7bc40: `FUN_08cf953c(n)`). That code also copies n into
      `SET+0x04` when PLAYER No. is not AUTO. Record default 1;
    - the number is `SET+0xa0` on the LINK, otherwise `SET+0x04`, and with AUTO `SET+0xa0`. That is the stock getter
      `FUN_08cf9520`, and also what `FUN_08cfaa94` / `FUN_08cfac26`, Colored Waveforms' `wc_set` and our `q_player` read.

    The port: `q_badge` (refresh, after `q_avail`) takes `q_player`'s number n and calls **SETIMAGE**
    `FUN_08db7b58(panel, 0x35, badge n)`, only when the badge changes. VARS+0x18 holds the badge shown (0..3); it starts
    at 0, the record's "1", and an opening does not reset it, because the node keeps its image. So player 1 never makes
    the call. n outside 1..4 shows "1". `FUN_08db7b58` is the 700's twin of the MK2's `FUN_09523e26`: the same code,
    only its literal pool laid out differently (GETNODE, the image lookup, `FUN_08d23c16`, `FUN_08d1e556`, SetImage
    `FUN_08d20b60`). The 700's own panels call it 18 times. It shows the node, sets its image (+0x44) and flags the
    screen stack for a redraw. The MK2's badges 0x101 / 0x104 / 0x107 are the last three image ids. Each has its own
    transparent digit, filled with what the MK2 shows through it at node 0x35 (the black fill), as 0xfe is. The MK2
    takes the media's player; here the tiles act on this player's own USB only, so that is this player's number. The
    media name stays at x 0x162, since a badge always shows.
    - `verify_touch`: SETIMAGE once per change, for players 1..4 (PLAYER No. fixed, on the LINK, AUTO), "1" for 0 / 5
      / 7, no call for player 1 from boot, none after an opening. Also a grid of PLAYER No. 0..5 x LINK 0..2 x number
      0..7 against the stock getter's model. Six binary mutants each fail it: no cache test, no cache store, the
      badge table swapped, range 5, no call, a wrong LINK test in `q_player`;
    - `verify_panel`: the firmware's own `FUN_08db7b58` on the loaded panel (SH-4 emulator) sets node 0x35 to each
      badge, with the same box, shown, and the screen stack flagged. The offline render then equals the MK2 panel with
      badge 2 / 3 / 4 / 1. Two builder mutants fail it: badges 2..4 left transparent, and the pressed-state art;
  - **`verify_touch`:** each launcher's availability (the stubs `WF_READY`, `MS_LOADABLE`), the poster calls with
    (0, USB), no call when disabled, the SEARCH sequence (SETMODE 2 + wake, the wait loop on `BCMD`, GO_SEARCH + wake),
    and the media name's SetText calls.
  - **Behaviour:**
    - LOAD gives "Your settings were loaded to PLAYER." and the stick's settings show (SINGLE, A.CUE, ±6);
    - SAVE gives "Your settings have been saved to USB/SD.";
    - SEARCH opens the search keyboard, and BACK returns to the browse list;
    - "1 USB" shows as on the MK2;
    - with a track playing LOAD is greyed, and once paused it is back. That is `FUN_08cf4e7e`'s busy check.
- **Standalone 3BAND:** on the stock app the setting comes back as 1 (BLUE) after a 3BAND tap, so 3BAND shows BLUE
  selected. The stock 700 has no 3Band waveform. Colored Waveforms brings it (its `wc_set`): in the chain
  test (section 9) a 3BAND tap gives the 3-band waveform.
- **`sc_open`** resets the touch state and makes the next refresh set every tile.
- **`src/verify_touch.py`** covers routing, release semantics, the info bar, every tile's centre, the refresh's
  SETGROUP calls, the WAVEFORM COLOR action with and without a stick, and PLAYHEAD (own byte, or `wp_set` stubbed when
  the build found the Tweaks stage).
- **Behaviour:**
  - taps on RGB / MONO / 3BAND set the colour 3 / 1 / (1), with the pressed and selected states shown;
  - the tap stays in UI mode 10;
  - BACK returns, and the screen reopens with the right state;
  - the segment buttons meet with no gap in every state, as on the MK2.

### Touch-down, as the MK2

Captured in the MK2 emulator at 40 ms per frame (taps held 0.2 s and 0.6 s; the stock MK2 with its stick mounted):

| tap | stock MK2 |
|---|---|
| PHASE METER TYPE 2, QUANTIZE 1/4, WAVEFORM COLOR BLUE / RGB | switches at touch-down in one step; never looks pressed |
| MY SETTINGS LOAD | loads at touch-down ("Your settings were loaded to PLAYER." and the tiles show the loaded values while the finger is still down); pressed look while held |
| TRACK | pressed look about 250 ms after the touch, then 【TRACK】 while still held (0.76 s into a 2.5 s hold) |

The stock MK2 burst of a TRACK hold (85 frames at ~44 ms): touch-down at ~0.3 s, frames 12-17 (0.51-0.72 s) the pressed
TRACK tile, from frame 18 (0.76 s) 【TRACK】, ~2 s before the release. So the MK2 jumps while held, after ~250 ms of
pressed look. That gap is the time its jump takes, not a delay of its own: its tile posts browse command 3 at the press
(`FUN_0951e588` -> `FUN_0950fa8e`), its UI mode stays SHORTCUT, and the screen changes when the database's list arrives
(its case 0x100a sets no browse mode). The port differs there: `la_search` posts SETMODE 2 first (the browse screen
comes at once), then GO_SEARCH_CATEGORY, and it runs in the refresh before the tiles are set (`en_texted` ->
`rf_action`), so most likely no frame shows the pressed TRACK tile at all. No delay is added (it would be invented
timing, and the MK2's look comes from staying on SHORTCUT until the list is there, which belongs to the jump
sequence of section 13).

The MK2 mechanism (Ghidra): a tile is a key press. Its handlers are KEYCMD handlers (`FUN_0951e588` logs
"KEYCMD_SHURTCUT_T…", `FUN_0951e51c` SHORTCUT, `FUN_0951ef92` WAVEFORM COLOR) that act on the press; the refresh
`FUN_09537790` keeps one record per button group {node, state, …, dirty} and sets a group's nodes only while its dirty
flag is set, then clears it. The order matters: if `sc_enter` set the tiles from the old value
first and ran the pending action after them (the action being set only at the release), a tap would redraw a few
times: the pressed look, the old selection again, then the new one.

The port follows the MK2:
- `sc_touch`: a touch on a tile with an action makes it the pending action at once (all tiles). A setting (WAVEFORM
  COLOR, PLAYHEAD, the quick settings) never looks pressed; a launcher (LOAD / SAVE, TRACK / PLAYLIST / SEARCH / MATCHING)
  looks pressed while the finger is on it. The release does nothing more (`tc_release`).
- `sc_enter`: the pending action first, then the tiles (`en_top` after the action), so the change is drawn in one step;
  SETGROUP only for a group whose state changed (the MK2's dirty flag).
- WAVEFORM COLOR with a stick goes through the settings task (`FUN_08cfac26`), which changes the device byte a refresh or
  two later; the MK2's tile switches at once, so `wf_current` shows the option a tap asked for (`WFREQ`) until the byte
  has it, for at most `WF_HOLD` (8) refreshes.
- Build: the key-table init and the routines up to `sc_norm` have local literal pools (the shared pool is out of reach);
  `sh4asm.py` names the source line of an out-of-range literal or branch.
- `verify_touch.py`: the touch semantics (pending at the touch, pressed only for launchers, nothing at the release, every
  tile at its centre), each setting drawn in the refresh after its touch with nothing pressed, 3BAND without a stick, BLUE
  with a stick before and after the settings task applies it, a setter that never applies (back to the byte after
  WF_HOLD refreshes), PLAYHEAD both ways, LOAD loading at the touch with its pressed look, no second load at the release.

## 7. Emulator recipe (MK2 and 700)

The default `./start.sh` single-window boot has **no monitor**, so it cannot be screendumped. Boot QEMU directly instead.
`-M xdj700 -kernel <app>` or `-M xdj1000mk2 -kernel extract/xdj1000mk2/main_unpacked.bin`, plus:

    -drive if=none,id=usbstk,file=extract/usbmedia3.img,format=raw,snapshot=on -device usb-storage,drive=usbstk,port=1
    -display none -monitor unix:/tmp/<tag>-mon.sock,server,nowait -audio none

with the environment variable `CDJ_PANEL_KEYSOCK=/tmp/<tag>-keys`. The log then prints `live keys on ... (udp PORT)`.

- **Panel keys:** `scripts/run/panel_key.py` with the same `CDJ_PANEL_KEYSOCK`; from Python,
  `panel_key.send(0x13, 0x01, 3000)` holds REKORDBOX for 3 s (a long press is more than ~2 s). BACK = 0x14:0x10.
- **Debugger:** add `-gdb tcp::PORT`. QEMU stops the VM when a debugger attaches; reply to `?`, then
  `Z2,<addr>,4` (write watchpoint) and `c`. The VM holds at the hit, and `info registers` on the monitor shows where.
  That is how the display-state copy (`FUN_08db45fc`) and the mode setter (`FUN_08db1462`, called from case 0x1002)
  were found.
- **Touch:** a UDP datagram `<x>:<y>:1:touch`, then `<x>:<y>:0:touch`, to 127.0.0.1:PORT. UTILITY is a long press
  at 567,37; PERFORM is a tap at 712,37. A touch hold on the rekordbox tab (52,100) did not reach key slot 0 in the
  emulator; the panel key does.
- **Screendump:** `python3 scripts/run/cdj_monsock.py cmd /tmp/<tag>-mon.sock "screendump /tmp/x.ppm"` (800x480).
- **Memory:** `pmemsave <addr> <size> "<file>"` (the file name in quotes).

## 8. Texts (stage 4)

- **The browse labels** TRACK / PLAYLIST / SEARCH / MATCHING: `sc_enter` sets them on its first refresh after each
  opening. It selects the UI language's font (FONTSEL(LANG2FONT(language)), as the MK2 and the 700's display task do),
  then calls SetText 0x08db58aa(panel, node, UTF-16 label) for our nodes 94 / 100 / 106 / 112 (the MK2's 81 / 87 / 93 /
  99). `verify_touch` checks the calls.
- **Font.** On the stock app they render in the 700's own system font, thinner and wider than on the MK2. The MK2 uses a
  different, heavier condensed font system-wide (its browse list too), and the
  700's browse list uses exactly this face. With Tweaks stage 7 the 700's system
  font is the MK2's. The font select changes nothing for English, but keeps other languages right.
- **The media name** "USB" (section 6) goes into node 0x33 the same way.
- **How the MK2 does it.** Its enter function 0x09537c0e = `FUN_09537606` (snapshots of the settings) + `FUN_09537790`
  (the refresh). Per button, `FUN_09537538(node, string, n, disabled)` does the following:
  - GETNODE (0x09521eaa) and sets the colour at +0x28;
  - selects the UI language's font: `0x09523506` maps language → font id, `0x095235e0` selects it;
  - copies the string into a 0x28-byte buffer;
  - calls SetText `0x09521fa0(panel, node, buffer)`, which runs the node's vt+0x48(0xffff) then vt+0x3c(text);
  - shows the node.

  The labels are constant UTF-16 strings in its data, in text nodes 0x51 / 0x57 / 0x5d / 0x63 (groups 0x55 / 0x5b /
  0x61 / 0x67). The media name goes into nodes 0x33 / 0x34 through `0x0952ab88(panel, node, string, 1)`, from its
  media-info struct 0x0da77de4 (+0x14 the badge's number, +0x2a the slot name for node 0x33, +0x24a the media's name
  for node 0x34). The badge, node 0x35, is set through `0x09523e26`, and the name's x through `0x0952221a` (0x162, or
  0x144 without a badge). The 700 port does not read a media-info struct for node 0x33: the tiles only act on USB, so it
  is "USB" while the stick is ready and "Not Loaded." otherwise; node 0x34 gets the stick's name from the 700's media
  table (section 6).
- **The 700's twins.** SetText 0x08db58aa is byte-identical (GETNODE 0x08db57b4 and SETGROUP 0x08db5858 sit at the same
  0x76c6f6 offset). The language → font pair: LANG2FONT `FUN_08db728e` (English 1 → 0xff) and FONTSEL `FUN_08db7366`.
  These are the MK2's with ids 9 lower; it calls `FUN_08d28460`, byte-identical to the MK2's `FUN_09471e1c`. The
  display task `FUN_08db36d4` runs them each cycle on *(0x0c0e6af4 + 0x1c).

## 9. Chain test with Tweaks + Colored Waveforms

`tools/chain_test.sh` builds this stage on the Combined build's own stage 16 (`../XDJ700 Combined/build/stages/s16_mysettings.bin`,
or `CHAIN_STAGES`) with the Tweaks addresses from those stages' symbols (`SC_TW_*`), runs this project's verifiers on it as
the Combined `make.sh` does, and compares the result with the Combined build's stage 17. The output is
`build/chain/s17_shortcut.bin` (or `CHAIN_OUT`). Build the Combined (full) first.

- **Chaining.** Nothing in this stage needs a change for the chain:
  - the image lookup goes in front of Tweaks' head (`raw`);
  - the quick settings find PMS, AUTOLD and QV in the input;
  - PLAYHEAD finds `wp_set` (and WS);
  - WAVEFORM COLOR's stock routine is the one Colored Waveforms hooks (3BAND = 4).
- **Behaviour in the chain.** With a track loaded in RGB, 3BAND / RGB / BLUE taps on the shortcut screen switch the
  detail and overview waveforms (colour byte 3 → 4 → 3 → 1). TYPE 2, 1/2 and PLAYHEAD LEFT taps set PMS 01 a5, QV 1 and
  WS 2: the main screen then shows the TYPE 2 meter, "QUANTIZE : 1/2" and the playhead at the left. SEARCH opens the
  search keyboard, and LOAD greys while the track plays (section 6).
- **RAM.** The image must end by 0x09300000 (section 10).

## 10. RAM and the Combined build

1. **RAM in the Combined build.** BSS starts at 0x09600000, and the RAM above the image is taken: the RGB buffer
   0x09300000..0x093c0000, the hot cue clones ..0x09400000, Colored Waveforms' scratch 0x09400000.. (BUF2EX 0x09470000,
   MYLIST 0x094ff000, MY SETTINGS state 0x094ff800), the phase meter 0x09522000..0x0952c000, the 8 hot cue context
   0x09530000..0x09540000, the PWV7 copy 0x09560000..0x09600000. So the image must end by 0x09300000. This stage's
   images are compressed (section 4), and Tweaks stage 7 does not append the MK2's GB / Korean symbol fonts (its
   brackets are the Latin font's [ ], every other CJK character the 700's own glyph; Tweaks `docs/font_FINDINGS.md`).
2. **TRACK / PLAYLIST / MATCHING** work (sections 6 and 11).
3. **Combined build.** Tweaks stage 7 is its stage 15, this stage its stage 17 (last). `check_combined.py` follows the
   image lookup through this stage (its ids, and the rekordbox button's 4 relabelled images) and the touch chain (this
   stage -> Beat Jump -> 8 hot cues).
4. **MATCHING with linked players** works (section 11).
5. **TRACK FILTER** (the MK2 / NXS2 browse filter) is its own project, `XDJ700 Filter`.

## 11. MATCHING

**What it is on the MK2:** [MATCHING] in the Browse root (the
stick's root menu item: kind 26, column 0xaa, order 9, after [SEARCH]) and the shortcut tile open 【MATCHING】, one row
"[n] PLAYER n" per player (the player badge, icon 0x4f + n). Entering PLAYER n lists the tracks matched in rekordbox to
n's loaded track, titled "[n] <that track>", both ways round (if track A names B in the table, A lists B and B lists A). Entering a
track loads it.

**The data:** exportExt.pdb table 0, `djdbexRecommendLike` (rows of two track ids). Both apps
carry the same database engine for it: the server's request 0x1017 (`FUN_08bc77fa` case 0x17 → `FUN_08c4c074`, the MK2's
`FUN_09379ef8`, identical) reads the rows and lists the other id of every row that names the track. The 700 answers it
for linked players; it only never asks itself. The client libraries (`dbcl_*`) are the same too, except the MK2's
TRACK FILTER calls.

**What the 700 leaves out: the browse task's side.** `src/matching.py` puts it back, with the MK2's functions as the
reference. The 700's browse context is the MK2's with its fields 0x2e0 lower from 0x6c50 on (depth[src] 0x6998, list
0x6970, the per-depth states 0x10c78 + src * 0x1920 + depth * 0x218; MK2 0x6c78 / 0x6c50 / 0x1a828), its player state
blocks 0x914 apart (MK2 0x938).

| # | the 700 | the MK2 | the fix |
|---|---|---|---|
| 1 | the root menu request asks for the categories in a mask 0x00ffffff / 0x00fdffff (4 functions, literal pairs) | `FUN_092c35cc`: 0x04ffffff / 0x04fdffff | the masks |
| 2 | the per-category fetch (`FUN_08b9ba74`: what the cursor row opens, for the preview and the next list) has cases 1..24 | 26 cases; 26 = `FUN_092ca09c` | its out-of-range branch → category 24's case block, whose function becomes `kw`: 24 → its own, 26 → `m_fetch`, else -1 |
| 3 | the renderer (`FUN_08b95f80`) reads every list's rows from the server | `FUN_092c2498` builds the PLAYER rows itself (header column 0xaa, depth 2) | its entry → `mrend`: the PLAYER list → `m_rows`, else the stock code |
| 4 | the column → category converter (`FUN_08b9dc36`) answers 0 for 26 | `FUN_092cc4be` passes 0x19 / 0x1a | its entry → `mconv`: 26 → 26 |
| 5 | the entered list's count (`FUN_08b9528a`) has a second switch, 1..24 | 26 = `FUN_092c5b18` (title + count) | as 2.: → `kc` → `m_lcount` |
| 6 | the request builder (`FUN_08b737c0`) puts the id in the 2nd argument for 0x1017 | `FUN_092913a4` lists 0x1015 / 0x1017 for the 3rd | a copy of it (`REQ1017`) that always takes the 3rd |
| 7 | the load handler (`FUN_08b84880`) resolves an unknown category through the hierarchy: it loaded the reference track | `FUN_092a9cf0` case 0x1a: the cursor row's id | `mload` on its `FUN_08b95256` literal, from the generic branch with category 26 |
| 8 | the preview (`FUN_08b99b50`) reads the server's rows | `FUN_092c64fc` builds the PLAYER rows (`FUN_092c32b2`) | `pgl` / `pgn` / `pfin` on its GetLeftBuf / GetNextRecord / FUN_08b74652 literals: our own read for 26 at depth 1 |

- **The depths.** The root list is depth 1; the fetch at depth d gets what the cursor row opens. MATCHING:
  - depth 1 (cursor on [MATCHING]): the player blocks in state 1 (`m_count`, `FUN_092c3284`);
  - depth 2 (cursor on PLAYER n; the row's +0xc = n, copied to depth 2's state +0x14): n's record
    (`FUN_08cf78e4(n)`, the 700's per-device loaded-track records at 0x0a8d0178, 0x11c apart: `{player, slot, type,
    0, id}`; the MK2 keeps the same 8 bytes in its own table, `FUN_09443858`). If its player (0 = this one) and slot
    are the browsed media's: request 0x1017(2, id);
  - depth 3 (cursor on a matched track): its metadata (0x2002, `FUN_08b74d80`).
- **The entered list** (`m_lcount`): the row entered is depth − 1's state (`FUN_08b924c4(depth - 1)`; the MK2 passes
  depth − 1 too). The header icon is its +0x10 & 0xff (`ctx+0x6a1c`): the badge for PLAYER n.
  - depth 2: the title is its text, the count the players;
  - depth 3: n's record. The title is GetOneData_SongInfo (`FUN_08b7f298`, the MK2's `FUN_092a3e16`) through a
    temporary handle on its media (`FUN_08b908a6`, closed by `FUN_08b90946`), or "Not Loaded.". The id goes to depth
    2's +0xc, and the count is request 0x1017(flag, id).
- **The request.** With the 700's own builder, the server got track 0 in the third argument and the id as the flag,
  and its response cache (`FUN_08ce3eac`, the MK2's `FUN_0941de18`, identical) kept the empty answer. `REQ1017` is a
  copy of the builder (code and literal pools, 0x08b737c0..0x08b73b6c, position independent but for one `bsr`,
  which goes through a trampoline) whose type test jumps to the third-argument store and clears the second. So a
  linked MK2 / NXS2 serving the stick reads the request right too.
- **The load.** `mload` reads the load handler's frame (r8 = r15 + 0x378: +0 ctx, +0x14 category, +0x18 source,
  +0x1c list, +0x20 the load info, +0x28 the list state; the cursor at r15 + 8). It takes the cursor row's id from the
  visible rows (+0x88f4), marks the load as category 0x1a and calls `FUN_08b74c48(list, 3, id)`, the 700 twin of the
  MK2's `FUN_09292964`, which its SEARCH case calls too.
- **The preview** of [MATCHING]: the builder's frame holds the category at r15 + 0x3f4 when it calls GetLeftBuf.
  `pgl` starts our read (the first player block, 4 to go), `pgn` hands out one record per player in state 1 (an
  edbmalloc'd "PLAYER n" in the text field, as the server's records carry theirs: the builder copies and frees it;
  the badge as the type), and `pfin` ends it without touching the dbcl mailbox (the stock drain would wait for a
  response that never comes).
- **Pitfalls** (checked by `verify_matching`):
  - `pgl` must keep its own registers apart from the depth table: writing its read state there blanks the browse list;
  - `mov.w` sign-extends: a flag-1 mark written through a `mov.w` of 0x869c lands 31 KB in front of the context. The
    build asserts that every 16-bit constant in `matching.py` stays below 0x8000.
- **Result.** [MATCHING] in the root previews "[1] PLAYER 1". 【MATCHING】 lists "[1] PLAYER 1" and previews the matched
  track. PLAYER 1 lists "[1] <the loaded track>" → its matched track, as the MK2 does; entering the matched track loads
  it, and back in Browse the list reads "[1] <the matched track>" → the first track. The shortcut tile opens 【MATCHING】
  the same way.
- **Two linked players.** Rig: two 700s with this stage on one LINK segment; they come up as PLAYER 1 and PLAYER 2.
  Deck 1 plays a track from its stick.
  - Deck 2 on deck 1's USB (LINK): [MATCHING] previews "[1] PLAYER 1" / "[2] PLAYER 2". PLAYER 1 previews the matched
    track (deck 1's server answers deck 2's 0x1017 over the link). PLAYER 2 (nothing loaded) previews nothing, as the
    stock MK2 (section 12). Entering PLAYER 1 gives "[1] <deck 1's track>" (its title through the temporary handle on
    deck 1's media) → the matched track, which loads on deck 2 over LINK.
  - Deck 1 on its own USB: PLAYER 1 → the matched track, PLAYER 2 (deck 2's track, from deck 1's stick) → deck 1's
    track, shown in the 700's loaded-here green; entered: "[2] <deck 2's track>".
  - Deck 2 on its own stick: both rows preview nothing, because both tracks come from deck 1's stick (player / slot
    differ), as the MK2.

  So the player blocks (state 1 for every player on the link) and the per-device records (`FUN_08cf78e4(n)`, filled
  from the link status for remote players) serve MATCHING without anything new.

### 12. No "EMPTY" in [MATCHING] > PLAYER n

**MK2** (a loaded track with no Recommend Like row): the preview of
"[1] PLAYER 1" stays blank (only the divider lines). Its preview builder `FUN_092c64fc` tests ctx+0x6d02 == 4
(0x092c757a; set only by the MATCHING fetch at depth 2, the cursor on PLAYER n) and ORs 8 into the message's flags
(0x092c7586 -> `FUN_092bd936`, message +0x82); its GUI then draws no EMPTY. The 700's preview message
(`FUN_08b91d7e`: header 0x12, +0x72.. the counts, +0x7e flags, +0x80 the items) has no such bit.

**The 700's EMPTY** is the browse list panel's (root record 5, 70 nodes) node 1: image 916 (0x394, 80 x 18, "EMPTY") at
509,126 (screen 607..686 x 202..219), hidden in its record. `FUN_08dbdb30` (the list panel's update) shows it
(0x08dbe29c..0x08dbe2b8: GETNODE(panel, 1) -> vt+0x14(1)) while the display byte 0x0ba39a60 bit 1 is set. That bit is
UI state +0x14 (0x0ba371e8; `FUN_08db15e0` 0x08db1704 copies it into the display state 0x0ba34f2c, which the display
task copies to 0x0ba39a60). Its writer (`FUN_08db1474`) is called with 0 on a cursor change (0x08dce1c0) and, in the UI
task's preview-reply handler (`FUN_08dce9dc` case 0x1b / 0x1c, 0x08dcf316), with `FUN_08dacd9a()`: browse mode 2, list
0 with rows (`FUN_08db0e86(0)`), the preview list 1 empty, the cursor row's type not 0x91. Its only reference is the
literal 0x08dcf408.

**The port (`src/matching.py` part 9):** `pv_empty` on that literal calls the stock `FUN_08dacd9a` and answers 0 when it
said 1 while the browse context's ctx+0x6a22 == 4 (`*0x09815c08`; the MK2's twin word): every fetch (`FUN_08b9ba74`)
first sets it to 99 (0x08b9ba8e / 0x08b9baa2) and only `m_fetch`'s depth 2 (`mf_d2`) sets 4, depth 3 -1. So exactly the
MK2's case is blank; every other EMPTY (any other empty preview) is unchanged. The word is read in the UI task when the
reply of that fetch arrives; a newer fetch would bring its own reply, which decides again.
`verify_matching`: the literal, the stock reset, the wrapper for word 4 / 99 / -1 / 3 / 5 x stock 0 / 1, no context yet,
and after a real depth-2 / depth-3 `m_fetch`.

### 13. The TRACK tile's list layout

**The problem.** The TRACK tile, as the first browse action after boot, can open 【TRACK】 in the INFO layout (display
mode 6): rows without the artwork column and the white preview panel on the right, showing the cursor track's artist /
time / BPM / key / rating / genre / comment, with only BROWSE lit. The MK2 and the stock 700 root show the two-column
list with artwork (display mode 4). The same boot shows the two-column list when 【TRACK】 is reached by the USB key or
BACK from the FILTER edit screen, and the TRACK tile after the root has been opened gives it too. `lbuild` (below) fixes
the first case.

**What decides the layout** (static, the stock 700 app): the display mode `FUN_08db1ba0` (our `sc_dmode` hooks only its
UI mode 10). In browse (UI mode 2): `FUN_08cf37ee()` (SET 0x0a8bcdfc + 0x152c, TRACK INFO on: the INFO key in a list,
case 0x1007) -> 6 / 7 (the INFO view: INFO lit too); else list 0's header item (`FUN_08db0f32(0)`, 0x0ba37320) == 0x25
(SEARCH) -> 6; else list 1's header (`FUN_08db0f32(1)`, 0x0ba3842c) 0x83 or 0xa2 -> 3; anything else -> 4. The stock
two-column list with artwork is mode 4. The list panel's update `FUN_08dbdb30` picks the layout from the display mode's
screen-config entry (0x0e7369e8, indexed by the display byte 0x0ba39a64).

**State words at each step** (clean boot, TRACK INFO never touched). Steps: R0 boot, R1 SHORTCUT open, A TRACK tile, B USB
key (root), C root -> 【TRACK】:

| word | R0 | R1 | A tile | B root | C root 【TRACK】 |
|---|---|---|---|---|---|
| display mode 0x0ba34f30 (= byte 0x0ba39a64) | 2 | 0x18 | **6** | 0 | **4** |
| TRACK INFO 0x0a8be328 (SET+0x152c) | 0 | 0 | **1** | 0 | **0** |
| list 1 header 0x0ba3842c | 0 | 0 | **0x63** | 0 | **0** |
| list 0 header 0x0ba37320 | 'Not Loaded.' | 0 | 0x83 【TRACK】 | 0x54 USB | = A |
| search state 0x0ba39524, UI mode 0x0ba371d4, sub-view 0x0ba371d8 | 0, 1, 2 | 0, 0xa, 2 | 2, 2, 2 | 2, 2, 2 | 2, 2, 2 |

So A is mode 6, the INFO view, because TRACK INFO is on (it goes 0 -> 1 across the tile itself). List 1 = 0x63 is the INFO
view's track info, a consequence. A second TRACK tile after the root has been opened leaves TRACK INFO 0 (two-column).

**Who writes TRACK INFO** (the stock 700 app, all callers of the setter `FUN_08cf37e2`, literals 0x08daccf0 /
0x08dad1b8 / 0x08dce820):
- the INFO key (receiver case 0x1007, 0x08dce632..0x08dce65a): toggles the per-mode preference UI+0x24 (0x0ba371f8,
  `FUN_08db14ec(2, v)`, its only writer) and sets TRACK INFO to it;
- `FUN_08dacb56`: no caller (no literal, no bsr);
- **`FUN_08dad01e`**, run after every list reply (`FUN_08dce9dc`, the rows filled by `FUN_08dad1c8`, then
  0x08dcef02) and every cursor move inside the page (case 0x1009): in browse (UI mode 2), when row 1 or the cursor row
  is a track row (row flag 0x10), TRACK INFO = the preference UI+0x24 **if `FUN_08dacd18()` says the list qualifies,
  else 1**. Elsewhere 0.

`FUN_08dacd18` = list 0's row 1 is a track row, list 0's header is not SEARCH (0x25) / 0x2b, and the **title row's
artwork id** (row slot 0 of the artwork table 0x0ba3726c, 8 x 0x14: +0 state, +4 the 8-byte id from the reply) has kind
byte (+6) 1 / 3 / 4, or media byte (+4) 0x11 / 0x12 / 0x29..0x2c (LINK). In other words: a track list whose title
carries an artwork id of a database kind shows the two-column list with artwork (or INFO if the INFO key set it);
anything else is forced into the INFO view. (The table holds the visible rows' artwork requests: `FUN_08dae6de` picks
state 2 entries for loading, `FUN_08dae996` stores the loaded artwork; it is filled from the reply items' id words,
copied by `FUN_08cfb3b4`: media, slot, kind, 0.)

**The database side of the title id.** `FUN_08b944d6` (the reply) asks `FUN_08b96c74(ctx, &id)` for the title's id: media
type, list slot, and the kind byte (the media record's database kind +4, 1 if +0x90 is set, 2 for header 0x90) - but
**only when the context's list state `*ctx` is 2** (`mov.l @r7,r0; cmp/eq #2,r0` at 0x08b96cb8); in any other state
the kind byte stays 0 (template 0xa80774c0: zeros). The 700's type-13 handler `FUN_08b9427e` sets `*ctx = 2` only
**after** the reply (0x08b944a6 / 0x08b944b0, `mov.l r2,@r14`). A browse jump as the first database action after boot
(state not yet 2: nothing browsed) therefore answers a title id without the kind byte, `FUN_08dacd18` fails, and
`FUN_08dad01e` turns TRACK INFO on: display mode 6. After the USB key / any root list the state is 2 and the same jump
gives the two-column list; the root entry (`FUN_08b93862`) comes after the root list, so in state 2 too. **The MK2's
handler `FUN_092bb018` sets `*param_1 = 2` before it builds the reply** (after its list build `FUN_092bb4d0`, before
`FUN_092bb4e0` / `FUN_092bb4e8`, the 700's `FUN_08b95174` / `FUN_08b944d6`; it also initialises state 0 itself).

**Other differences between the MK2's and the 700's jump** (not the cause; the 700 keeps its own):
- the MK2's type-13 handler sets the list block's +8 to 1 before it builds; the 700's leaves the value `FUN_08b9528a`
  writes (the media's +4 or 1);
- the 700's receiver case 0x100a sets search state 0x0ba39524 = 2 unconditionally (`FUN_08db1536(2)`); the MK2's case
  0x100a (`FUN_0954a584`) only turns 1 into 2 (as the 700's MODE_CHANGE does), skips the jump when the list already is
  that category (`FUN_09516146`: header 0x83 / 0x84 / 0x25 / 0xaa), switches the filter off (0x71c / 0) and records its
  own sub-view (`FUN_09518198(ctx, 13, 2..5, 2)`) where the 700's `jreq` keeps `*(0x0ba371d8)` and the mode. The search
  state is not an input of `FUN_08db1ba0`, so it does not pick layout 4.

**The fix (`src/build_shortcut.py` `lbuild`).** `lbuild` (on the handler's literal 0x08b94648, called with r4 = the
handler's ctx, `mov r14,r4` at 0x08b94428, right before `FUN_08b95174` and the reply) writes `*ctx = 2` when the category
is not SEARCH (KVAR 4 / 5 / 26), as the MK2's order has it. `FUN_08b7c628` itself does not read `*ctx`, and the handler
writes 2 anyway after the reply on this path, so the only change is what the reply builder sees: the title id gets its
kind byte. SEARCH (18) is untouched (stock; its header 0x25 forces the INFO view either way). Nothing in the tile code
(`la_*`) changes: the jump ends as the root entry does because the database answers the same title id (the jump never
touches SET+0x152c; the UI recomputes it from the reply). The touch-down timing is unchanged (`la_search` posts at
touch-down). Stock bytes asserted by the build: the handler's late `*ctx = 2` pair, the r4 = ctx move, `FUN_08b96c74`'s
state test. `JCODE` is 0xd0 bytes. `verify_touch` checks lbuild for KVAR 5 / 4 / 26 (state 1 / 0 -> 2) and 18 (state 1 / 0
kept), the 5th argument KVAR each time.

**Result.** With the TRACK tile as the first browse action after boot: display mode 0x0ba34f30 = 4, TRACK INFO
0x0a8be328 = 0, list 1 header 0x0ba3842c = 0, the title's artwork id word 0x0ba37270 = 0x00KKSSMM with KK (the kind)
1 / 3 / 4 (0 without the fix), and the screen is the stock root 【TRACK】: two columns with artwork, only BROWSE lit, no
white info panel. SEARCH still opens the search list (header 0x25, display 6).

### 14. Greying as the XDJ-1000MK2 / CDJ-3000

The tiles grey out as the MK2 / CDJ-3000 do for the equivalent function. Knob `GREY_MK2` (default 1; 0 selects simpler
rules: LOAD / SAVE grey with the stick state only, the browse jumps never; a research value that Combined
`src/check_env.py` refuses).

**What the MK2 does** (static + its emulator):
- its page context (`FUN_09515fc8`, at page entry; page 10 = 0x0da74ca0 {valid, player, slot, flag}) comes from record 0
  of the UI source records (`FUN_0951954e(0)` = 0x0da74cb0: +4 player, +5 slot), flag = its media record
  (`FUN_0943ebdc(p0, slot)`, own number -> 0) +0x7e, valid = player, slot and flag non-zero. Record 0 is not "the
  browsed source": on page 10 it holds the first row of the MK2 browse engine's reply to its *shortcut-target request*
  (0x709 cmd 0xe, `FUN_092ba8c4`, reply list type 0x1f, written by `FUN_0954cab0` case 0x1f), which the UI task sends at
  every entry with the page it leaves (`FUN_0954a55c` case 0x1002 -> `FUN_09517e80`: page 1 / 4 / 5 / 7 -> MODE 0 = the
  medium of the track loaded on this deck, "Not Loaded." without one; 3 -> MODE 1, any other -> MODE 2 = the engine's
  current source) and again on UPDATE_LIST (0x1008) with its base page. So SHORTCUT opened from the main screen with
  nothing loaded gives "Not Loaded." (MODE 0's no-track answer), and with a stick browsed the answer is {1, 1, 3, 1}
  (MODE 2). The 700 port is in the last subsection of this section;
- per frame (`FUN_0954e394`, 0x0954eb98..0x0954ed16; `FUN_0954edb2` = enabled ? normal / selected : 2): LOAD = valid,
  not `FUN_09444d92` (state 4) and `FUN_0943f0a4(p, s)`; SAVE = valid, not state 4, `FUN_094432a8(p, s)`; WAVEFORM COLOR
  = valid, flag 1, `FUN_0944533c(p, s)`; TRACK / PLAYLIST / SEARCH / MATCHING = `FUN_0951a034(4 / 5 / 0x12 / 0x1a)`: flag 1,
  the media's category mask bit (MK2-only record +0x9c) and for TRACK / PLAYLIST the record's +0x78 / +0x80 count > 0;
- look: WAVEFORM COLOR disabled = group state 4 for both buttons (no selection shown); launchers state 2;
- taps on a disabled tile: nothing (the dispatcher skips an entry whose +8 flag is clear; the handlers re-check). With
  the media flag +0x7e at 2 (not rekordbox), WAVEFORM COLOR and the browse jumps grey while LOAD / SAVE stay enabled.

**CDJ-3000** (firmware 3.22): its SHORTCUT screen greys WAVEFORM COLOR (BLUE / RGB / 3BAND), WAVEFORM CURRENT POSITION
(LEFT / CENTER, no selection shown) and MY SETTINGS LOAD / SAVE with no media and with a stick mounted but not browsed
("Not Loaded."); all enabled once the USB is browsed. The PHASE METER / HOT CUE AUTO LOAD / QUANTIZE / BEAT JUMP tiles
never grey (as the MK2's).

**On the 700:**
- `sc_open` does not read a context. `ctx_pick` sets `CTXV` +2 / +3 (player, slot) at every entry (last subsection).
  Record 0 (`0x0ba3726c`, `FUN_08db0dbe(0)`, the MK2's FUN_0951954e twin) is not used: on the 700 it is only the title
  row of the browse list on screen and every MODE_CHANGE clears it, so from the main screen it is 0.
  `q_ctx` (each refresh) derives `CTXV` {+1 valid, +4 flag, +5 p0} with the media record `0x0a8be6b4 + p0 * 0x3fc +
  slot * 0xa4` (FUN_08cf490a's table: +0x78 = 24, +0x7c..+0x7f = 04 00 01 01, +0x80 = 3 on a rekordbox stick, the MK2's
  values at the same offsets) +0x7e. The flag is read live, the MK2 keeps its entry value: the same while the media
  does not change with the screen open;
- `q_avail` bits (VARS+0x16): 0 WAVEFORM COLOR / PLAYHEAD = valid, flag 1, p0 0 and `FUN_08cfaa94(player, slot)` == 1;
  1 LOAD = valid, not `FUN_08cfa630` (+0x1674 == 4) and `FUN_08cf4e7e(p0, slot)` == 1; 2 SAVE = valid, not
  `FUN_08cfa630`, slot >= 2, `FUN_08cf8e60(p0)` and not `FUN_08cf51b0(p0, slot)` (the 700 MY SETTINGS popup's own SAVE
  rule, its FUN_094432a8 equivalent); 3..6 TRACK / PLAYLIST / SEARCH / MATCHING = flag 1 and `cm_bits`: the MK2's
  FUN_0951a034 on the context's category mask (SEARCH 0x4000, MATCHING 1, TRACK 0x40000 and +0x78 > 0, PLAYLIST 0x10000
  and +0x80 > 0);
- WAVEFORM COLOR / PLAYHEAD disabled = group state 4 (WAVEFORM COLOR: the MK2's state-4 art; 3BAND's from Ruby's state-4
  frame as its other states; PLAYHEAD: a 5th image, `ph_art.disabled`: the MK2 toggle's own disabled halves, 0x267 above
  row 28 and 0x264 from it, neither selected), never pressed; their taps are ignored. Every launcher greys (state 2; the
  browse jumps keep the MK2's state-2 art, `BR_DROP` off); the browse labels (text nodes) grey with their buttons, as the
  MK2's `FUN_09537538` does (it writes its text node's +0x28 from 0x13bcaeec {0x1600 disabled, 0 enabled} - values of
  its own text class). On the 700 the text node's +0x28 is the ARGB8888 colour itself (its writer 0x08dc0aec takes
  `FUN_08db7f3a`'s table 0x0e734870: 0xffffffff white, 0xff808080 grey, ...), and 0 / 0x1600 draw the labels invisible.
  So disabled = 0xff414039 (the colour word's low byte is red on the screen) = the solid pixels (57, 64, 65) of the
  MK2's disabled labels, enabled = 0xffffffff (white). The colour is set with the texts again on the refresh after a
  browse jump's state changed (`rf_label` clears VARS+0x15, `et_colour` in the text loop);
- a tap re-reads the availability first (`rf_action` calls `q_avail`): the MK2's handlers re-check the device at the tap;
- LOAD / SAVE post `(p0, slot)` (a LINK player's USB: its number, as the 700's MENU popup does);
- the media line follows the context: "USB" (slot 3) / "SD" (2) / "" + `FUN_08cf490a(p0, slot)`'s name, or "Not Loaded."
  and an empty line 2; the badge = the context's player (else this player's).
- **A LINK player's media.** WAVEFORM COLOR / PLAYHEAD are enabled by the MK2's rule for it too and write that player's
  stick as the MK2's FUN_094454f8(player, slot, v) does, through the MY SETTINGS engine's PEER path: `g_wfpeer`
  (sc_wfset's entry) = the stock setter FUN_08cfac26(p, slot, 1 / 3 / 4), `g_phpeer` (ph_toggle's entry) =
  ds_write(p, slot, 13, 2 / 1) (Tweaks s12; Combined passes it as `SC_DS_WRITE`; standalone builds without it do nothing
  there), each only when `g_usable`: a USB / SD slot, FUN_08cfaa94 == 1, the block's magic, the address word, the
  settings request idle (else a silent no-op, as the rows); no message (the MK2's tile shows none). The tiles show that
  player's block bytes 10 / 13 (`g_wfbyte`, `g_phbyte`; no block: BLUE / CENTER, the rows' defaults).
- **The browse category mask** (knob `GREY_MK2_CATS`, default 1; `own` = own USB only, a LINK source keeps every
  category; 0 = no category mask. `own` / 0 are research values that Combined make.sh refuses (check_env)). The MK2's
  FUN_0951a034 reads FUN_0943fa68(p0, slot) = its media record +0x9c, a mask of the medium's rekordbox browse categories
  (bit 0x40000 TRACK, 0x10000 PLAYLIST, 0x4000 SEARCH, 1 MATCHING, 0x2000 FOLDER, ...), written by FUN_0943fa3c at its
  mount messages. Its two producers:
  - own media: the DB server's export.pdb djdbCategory scan (MK2 FUN_09366d5c = 700 FUN_08c3956c, the same code and jump
    table) into the mount reply 0x138a +0x2c; the 700 computes it too and drops it (its UI handler never stores it);
  - a LINK player's media: the 0x138c reply's producer FUN_092a75a6 (700 twin FUN_08b824e0, DB_Client task): 0x2000 for
    players 1..4, else 0; for a successful reply of a rekordbox medium (+0x7e 1) of players 1..4 / 0x11..0x12 / 0x29..0x2c
    (not 0x21) a connect poll (dbcl_Connect up to 51 times, the task delay(100) between) and, once connected, the
    root-menu walk FUN_092a7344: GetRootMenuItems(rmif, 7, sort), GetLeftBuf(rmif, 7, &0, n, 0, n, 0), each
    GetNextRecord(rmif, buf, -1): mask |= the bit of the item's kind (buf+8, 0x80..0xaa: a 21-entry switch, e.g. 0x83
    TRACK, 0x84 PLAYLIST, 0x91 SEARCH, 0xaa MATCHING, 0x90 FOLDER); a failed walk 0, never connected the default.

  On the 700 (build_shortcut.py, block `CAT` after this stage's image: code, `KIND_BIT[0x80..0xaa]` decoded from the MK2
  image at build time, `MASKTAB[0x45][6]` u32 zero at boot; the 700 media record is not touched - its +0x9c..+0xa3 is
  not shown to be free): five pool-slot redirects, each the original call first:

  | slot | message / caller | stub | MK2 |
  |---|---|---|---|
  | 0x08d7b5f4 (FUN_08cf4876) | 0x138a own mount, FUN_08d7aca4: (0, 3, 2), (own#, 3, 2) when LINK is on | `cm_own`: mask = message +0x2c (r14) | 0x094d25de / 0x094d261a |
  | 0x08d7baf8 (FUN_08cf4938) | 0x1390 own unmount, (0, 3) / (own#, 3) | `cm_clr`: 0 | 0x094d2adc / 0x094d2b10 |
  | 0x08d7aa1c (FUN_08cf4938) | 0x1392 peer unmount, FUN_08d799fa (p, s) (its slot 4 / +0x30 1 skip bypasses it, as the MK2's) | `cm_clr` | 0x094d1ac4 |
  | 0x08d7a24c (FUN_08cf4876) | FUN_08d799fa: the 0x138c call (returns to 0x08d7a174) / the 0x3f2 call (0x08d7a0ee: passes) | `cm_peer`: mask = message +0x30 (frame @(44,r15)) | 0x094d1302 |
  | 0x08b8294c (FUN_08b923bc) | FUN_08b824e0's reply send (DB_Client) | `cm_link`: reply +0x30 = the MK2's mask, then on to the send | FUN_092a75a6 + FUN_092a7344 |

  `cm_link` uses the 700's own twins: media record FUN_08cf490a, rmif FUN_08b9078c(ctx, p, s, 1) (its init makes no
  dbcl request), dbcl_Connect FUN_08b72312 (the only reference to "dbcl_Connect(): PlayerInfo=NULL"; info +0x8e0 =
  connected: poll only when not), the task delay FUN_08e0335c(100), the MK2's sort word (FUN_092c35cc: 0x04ffffff, or
  0x04fdffff via FUN_08cf5578 / FUN_08cf54fc on the 700's rule, FUN_08b7c628's; decoded from the MK2 at build time and
  asserted equal to this build's own root-menu pairs, which matching.py sets to the same words - bit 26 = the MATCHING
  category; the stock words 0x00ffffff / 0x00fdffff would never return the kind 0xaa row, and the MATCHING tile would
  grey for every LINK source), FUN_08b7494c / FUN_08b742b4 / FUN_08b74474 (arg 3 non-zero: the names stay the record's,
  the same branch on both players), free FUN_08b90946. The reader `cm_bits` = FUN_0951a034's rule on MASKTAB[p0][slot];
  the tap re-check and the grey labels follow from the bits. The build checks every slot value, every PC-relative load
  of the five slots (the 1 KB before each: exactly the listed ones; the mov.w decoding onto 0x08d7aa1c from 0x08d7a850
  is the literal 0x08cf9de4 that 0x08d7a6fe reads), the bytes of the sites, their context (0x08d7acba `mov r5,r14`,
  0x08d79a10 `mov.l r5,@(44,r15)`, 0x08b824fc `mov.l r4,@r15`, the delay slot 0x08b82912 `+0x2c`) and the callees' heads
  (one pinned hash), and the MK2's kind switch bytes.

  This is MK2-exact on the tiles. Internal differences (none visible):
  1. the MK2's FUN_0929c318 = dbcl_SetFilterOnOff(0) (request 0x3007, +0x914 and the player word's +0x410 bit 0, read by
     the TRACK FILTER requests) after every successful mount poll is not ported (the Filter project);
  2. an rmif create failure gives 0 even when the MK2 would have kept 0x2000 after a failed poll (the create fails only
     without memory; the MK2 polls before it creates).

  **The connect wait is MK2-exact.** The MK2's FUN_092a75a6 CLEARS +0x900 (FUN_092bba88 at 0x092a764e / 0x092a7800 /
  0x092a78ea) at every 0x3f3 before its gate 0x092a7aa4..0x092a7ab4 tests it, and a poll needs record +0x7e == 1, so it
  polls on every mount of a peer that is not the connected remote, and never walks a non-rekordbox medium. An unreachable
  peer costs 51 connects with a delay of 100 ms after each (the MK2's loop 0x092a7aba..0x092a7aea), every time (each
  connect's own failure time comes on top; section 15). The only state across mounts is the connection (MK2 +0x8f8 =
  700 +0x8e0, one current remote, dropped by peer leave or by connecting to another player). `cm_link` does the same; a
  "once" flag would make the 700 differ.
- **'V' / 'W' in the MY SETTINGS WAVEFORM COLOR rule (no code change needed):** the MK2's 0x304 rule's LINK-side check
  rejects the cursor item kinds 'V' (0x56, a DJ-software CONTROL MODE row: 700 store 0x08b80d34 when ctx+0x64a0 != 0) and
  'W' (0x57, the DJM row, device 0x21: 700 store 0x08b80d7c), both from the LINK-root builders (MK2 FUN_092a5716 / 700
  FUN_08b80b08). The shipped ms_devok reads exactly the MK2's item (ctx + 0x64ca + (ctx[0x10c7c] + ctx[0x10c80]) * 0x14,
  the stride of the 700's own 'W' handler FUN_08b92cd0), and no other V / W reader exists on either player (a whole-image
  scan for the 86 / 87 pair). The MK2's BACKGROUND COLOR (0x303) V / W half cannot occur on the 700: the MK2 tests it on
  side 0 only and the 700 builds that row on sides 1 / 2 only. Kind 'Q' (0x51) is a per-player table entry (a LINK
  player), not "a USB entry".
- **Verifiers:** `verify_touch` (the shared flow with "stick ready" = the own USB browsed, plus 43 context checks: every
  rule, the calls' arguments, names, badge, disabled taps, a tap after the source went; the browse jumps' truth table,
  1152 contexts through q_avail); `verify_catmask.py` (cm_bits against the MK2's own FUN_0951a034 run from the MK2 image,
  the record stubs, cm_link against a scripted DB-client model, KIND_BIT against the MK2's own FUN_092a7344 for every
  kind, the output's hooks, the root-menu sort words read from the MK2's FUN_092c35cc against the 700's own root-menu
  pairs and cm_link's literal pool); `verify_panel` (the PLAYHEAD state 4 art, the kept art).

#### The page context picked as the MK2 picks it

The page context is picked at every entry as the MK2 picks it (the engine's source, section 14 above), not copied from
record 0: the 700 clears record 0 at every mode change and refills it only while a list shows, so a copy gave "Not
Loaded." and grey media tiles from the main / PERFORM / UTILITY / Filter screens (it worked from BROWSE). Code:
`build_shortcut.py` CTX_PICK, on with GREY_MK2.

- **When.** At every entry to UI mode 10, in the UI task, as the MK2's case 0x1002: `sc_norm` (the MODE_CHANGE check on
  0x08dcd978, already ours) calls `ctx_mode` on the FIRST of the handler's two checks (its return address 0x08dcd75e;
  UISTATE still holds the mode being left; the second check, 0x08dcd778, and any other caller only check). This covers
  sc_open's setmode(10) and every re-entry without sc_open (PERFORM's / UTILITY's return through 0x0ba397f4). And on
  UPDATE_LIST in mode 10 (the MK2's case 0x1008 page 10 = `FUN_09517e80(ctx, FUN_0951b960())`): the literal 0x08dce5bc
  (case 0x1008's FUN_08daec64(getmode())) -> `sc_upd`, which re-picks with BASE and goes on to FUN_08daec64. UPDATE_LIST
  is browse command 4 on the 700 / 5 on the MK2, posted by the twin UI event code (700 0x08dcf8f2 / 0x08dcf910, MK2
  0x0954e332 / 0x0954e350) on bit 16 of the event word, plus three MK2-only posters (0x0954e050 when its base page is
  1..5, 0x0954e15e, 0x0954e1c4); it reaches page 10 on both players.
- **Which page -> which rule** (`FUN_09517e80`, run from the MK2 image by verify_ctx C1): the mode left 1 (main) / 4 / 5
  (the INFO key's modes: the 700's INFO key handler sets 4 / 1 / 5 / 4 / 4 in the same order as the MK2's) / 7 (PERFORM)
  -> MODE 0; any other (2 BROWSE, 3 TAG LIST, 6 UTILITY, 11..13 the Filter screens) -> MODE 1 / 2 (the same engine path).
- **MODE 0** (`FUN_092ba8c4`): the 700's `FUN_08cf9660` (the twin of the MK2's FUN_09443d56: the same dispatch lock and
  state tests; DECK_KEY 0x0a8be60c for a loaded track, the request 0x0ba14a24 with its id word zeroed while a load runs -
  "Not Loaded." as the MK2 -, 0x0ba15474 when 0x0ba15464 is 1); track id 0 -> none; `FUN_08cf9d58(0)` == 1 (the MK2's
  FUN_09444414, "NO DEVICE": the own block's word +0x108) -> none; else player = byte 0 (0 -> this player's number),
  slot = byte 1 kept for 1..5 only (FUN_092cc438). The MK2's INFO-player branch (FUN_09441c52, engine word [0x198d] set
  by 0x709 cmd 0xf) has no 700 counterpart (no cmd 0xf, no INFO_PLAYER_CHANGE command): never taken.
- **MODE 1 / 2**: the engine only, exactly as the MK2 (record 0 is never read for the context, `CTXV` +6 / +7 are
  unused): the DB server's context `*0x09815c08` (the ctx every 0x709 command gets) read as FUN_092ba8c4 reads the MK2's:
  side ctx+4 = 1 / 2 / 3 -> this player's slot 3 / 2 / 1; 0 (LINK) / 4 (rekordbox) -> the root rows ctx+0x64c4 /
  ctx+0x674c (count, then 0x14-byte rows {+0 player u16, +2 kind, +4 slot}; MK2 0x6654 / 0x69bc, 0x18 apart) at top +
  cursor of the side's depth-0 list block ctx+0x10c78 + side x 0x1920 (+4 top, +8 cursor, +0x10 kind; MK2 0x1a828), or
  this player / slot 4 when that list's kind is 'V' (CONTROL MODE). The reply's rule on both: player 0x21 (the DJM) or
  slot 0 -> no descriptor. Not ported: the MK2's MIDI CONTROL case (no such mode on the 700) and its media-present byte
  for sides 1..3 - an absent medium has media record +0x7e 0 here, so q_ctx finds no context either; only the MK2's "NO
  USB" text differs (ours says "Not Loaded."). Safety beyond the MK2: no / misaligned context, more than 32 rows, an
  index past the rows -> none.
- **BASE** (`CTXV` +0, the MK2's 0x0da77b1c as page 10 sees it, for the UPDATE_LIST re-pick): the mode left, but from
  UTILITY (MK2 page 6, which its setmode never makes the base) the mode UTILITY returns to (0x0ba397f4, the 700's MENU
  key stores it).
- **The store**: (player, slot) as one halfword (`CTXV` +2); q_ctx only reads it (a re-pick in the UI task could
  otherwise be overwritten by a display-task refresh).
- **M2 (decoded, not ported)**: FUN_09515fc8 reads record[cursor + 1] instead of record 0 when the UI sub-view (UI +4,
  0x0da74be8; the 700's 0x0ba371d8: the browse source class FUN_08dacdf0 computes - 2 own USB, 3 a LINK player, 4
  rekordbox) is 4 / 5 and the halfword UI +0x44 is 0. On page 10 records 0 and 1 hold the same descriptor (the reply's two
  rows, slot label and media name, both carry it), so with the list cursor 0 the result is the same; the 700 has no reply
  rows to read (ctx_pick computes the descriptor itself), so nothing to port. A difference could only show with a
  rekordbox-class source and a non-zero list cursor at the entry (the MK2 would then read a cleared row: no context).
- **Placement**: the 16 KB stage area has no room (84 bytes left), so ctx_mode / sc_upd / ctx_pick live in their own
  block appended after the image (`CTXBLK`, 0x180 bytes), assembled in two passes (KCODE needs ctx_mode, the block
  q_player).
- **Verifiers:** `verify_ctx.py` (C1..C7: the page map and MODE 0 / MODE 1 / 2 against the MK2's own FUN_09517e80 /
  FUN_092ba8c4 run from its image on the inputs the 700's own getters produce, 2184 MODE 0 and 30 MODE 1 / 2 cases; C4:
  a non-zero record 0 (and `CTXV` +6 / +7) with the engine elsewhere gives the engine's answer, no fallback without an
  engine context, record 0 and +6 / +7 never read or written; the PR gate, BASE, the re-entries, UPDATE_LIST, the
  stores); `verify_touch` (opened from BROWSE with record 0 naming another medium: sc_open writes no `CTXV` byte, the
  MODE_CHANGE picks the engine's source).

### 15. PLAYHEAD into the media panel; the connect wait

**Layout (knob `SC_PH_PLACE`, default `media`; `phase` keeps the stacked button on the PHASE METER side, a research
value that Combined `src/check_env.py` refuses).** The CDJ-3000 has the equivalent WAVEFORM CURRENT POSITION in its
right-hand media group directly under WAVEFORM COLOR (skin16 `5.7_shortCut_190807.csv`); the 700 / MK2 media panel has
only 17 px under WAVEFORM COLOR, so PLAYHEAD goes into the MY SETTINGS row, right of SAVE:
- label node (472,114) = image box (476,118)..(548,131), on the MY SETTINGS label's line (same ink rows);
- the button is the side-by-side CENTER | LEFT pair described under "PLAYHEAD side by side, CENTER | LEFT" below, on
  LOAD / SAVE's row;
- x 472 = SAVE's 398 + the MK2's own LOAD -> SAVE pitch 74 (gap 9 px as LOAD -> SAVE); the divider is at x 605;
- the 6 / 7 records go right before the MY SETTINGS container 64 (depths 2 / 3, as in the PHASE METER section); SAVE's
  image ends at x 474 < 476, so no button moves (the transparent-column rule leaves SAVE alone); the left column is
  the stock MK2's, pixel for pixel (verify_panel);
- tile order: TYPE 1, TYPE 2, 3 x HOT CUE AUTO LOAD, 4 x QUANTIZE, LOAD, SAVE, PLAYHEAD, 3 x WAVEFORM COLOR, 4
  launchers; every code path finds tiles by option, and the build asserts the state order. Behaviour as in section 14
  (greying / state 4 art, peer write, taps ignored when grey, label art).
- Other places that were weighed and not used: the CDJ-3000 order (WAVEFORM COLOR up, PLAYHEAD under BLUE, MY SETTINGS
  bottom right: moves two MK2 groups); right of 3BAND (crosses the divider); exactly over 3BAND (x 467: SAVE would move
  7 px); under WAVEFORM COLOR / between the name and MY SETTINGS (17 / 31 px for 53 needed).
- Checks: build_shortcut.py asserts the MY SETTINGS records (55 / 56 / 60), the position, the divider, the tile order
  and the PLAYHEAD tile; verify_panel the section, the position from the MK2's own records, the left column = the stock
  MK2 panel in 12 state combinations, PLAYHEAD's images inside the media panel over no other image; verify_touch the
  image's TILES record and taps at the new place.

**Connect wait: MK2-exact** (section 14, "The connect wait is MK2-exact"). The MK2 has no "poll once": its +0x900 lives
from the reset at the top of one 0x3f3 to that call's walk gate. `verify_catmask` holds the tests W0..W6:
- W0: the MK2's reset (its code bytes at the three call sites and the gate, FUN_092bba88 run);
- W1 / W1b / W2 / W6 run the MK2's OWN FUN_092a75a6 from the MK2 image (sh4emu; its 18 callees stubbed - the stub
  dbcl_Connect true at once while +0x8f8 == 1, as the real one - FUN_092bba88 real; the scan of its bsr / jsr literals
  must give exactly that set), mount after mount on ONE memory, and compare each mount's mask / 100 ms delays / walk with
  cm_link on the same sequence:
  - W1: unreachable twice (51 / 51 both, 0x2000);
  - W1b: +0x900 left at 1 from an earlier success, peer not connected: the reset clears it, the gate reads 0, full poll;
  - W2: connected at mount 1 (walk) -> mount 2 while still the current remote (walk, no delay) -> mount 3 after the
    connection dropped with NO leave / rejoin between (+0x900 was 1): the full poll again;
  - W6: player 0x21 / record +0x7e 2 / 0: no connect;
- W3: an unreachable peer mounted twice on one memory: the full 51 / 51 poll both times; W4: connected by the first
  mount: the second walks with no connect; W4b: the connection dropped in between: the next mount polls again;
- W5: cm_link stores nothing outside its stack frame but the reply's +0x30 (10 cases).

A peer leave also clears +0x900 (the MK2's leave handler FUN_092bba26), so a "once per join" MK2 would look the same
after a leave + rejoin; the W2 sequence without a rejoin settles it. The MK2 sends SetFilterOnOff(0) after each
successful poll (not ported, Filter project). Also not ported: the poll before the rmif create (the MK2's order; matters
only when memory runs out).

With a blocked peer (a host relay answering every TCP SYN between two decks with an RST), every blocked mount - first
mount, blocked rejoin, blocked rejoin after a successful connection - on the stock MK2 and on the 700, in both
directions, makes 51 connect attempts 0.113 s apart, 57.39..57.48 s in all. Each attempt takes about 1.0 s in the
emulator (the guest TCP stack resends the refused SYN 91..95 times), so the cost of an unreachable peer is 51 x (one
failed connect + 100 ms), not 51 x 100 ms (5.1 s); on hardware it depends on how fast a refused or unanswered connect
fails (not measured).

**The label colour.** `LABEL_GREY` is 0xff414039: the greyed TRACK / PLAYLIST / SEARCH / MATCHING labels have the
MK2's solid pixels (57, 64, 65). The anti-aliased edge pixels differ by up to 33/255 (the 700's text blend, not the
colour word; cosmetic). A stick set to 3Band shows 3BAND on the 700; the MK2 clamps to BLUE.

#### PLAYHEAD side by side, CENTER | LEFT

The two PLAYHEAD segments sit side by side, like the PHASE METER / WAVEFORM COLOR groups, in the same place right of MY
SETTINGS SAVE.
- **Geometry** (`SC_PH_PLACE=media`, the default): label (node (472,114), image (476,118)..(548,131)); button node
  (472,133), a 120 x 53 image (476,137)..(596,190), its art x 476..594 (119 columns: left border, CENTER's 58, the
  separator at x 535, LEFT's 58, right border; column 595 transparent, filled black), y 137..189 (LOAD / SAVE's 53
  rows). Left end: the 9-px gap after SAVE's art (467..475, as LOAD -> SAVE). Right end: the media panel's own inner
  margin, 11 px before the divider at x 605 (594 = 605 - 11), the same as divider 317 -> LOAD 328 and every other panel
  edge of the MK2 frame (18 -> 29, 306 -> 317, 605 -> 616, 770 -> 781). The WAVEFORM COLOR group's right end (535) would
  leave 59 px for two segments; 122 px (to 597) would end 8 px before the divider.
- **Touch**: tile (476,137,595,190); split x 536 (`PH_MID`): x 476..535 (CENTER's columns with the separator, as a
  segment owns its right border, as BLUE / MONO does) selects CENTER, x 536..594 LEFT, at any y. `sc_touch` keeps the
  half in VARS+0x1a (`PH_HALF`, set by `ph_half` from the tile's own record: 2x >= x0 + x1) before the tile is pending;
  the refresh's `rf_ph` asks `ph_gate` (the code shown: WS, or with GREY `g_phbyte` = a LINK player's byte 13) and runs
  `ph_toggle` (the same byte, the same wp_set / ds_write) only when the half tapped is not the option shown. A tap on
  the selected segment does nothing (no write). Never shown pressed (a setting).
- **Art** (`ph_art.py compose(side=True)`): made of the MK2's WAVEFORM COLOR images themselves (wf_art BLUE 0x585.. /
  RGB 0x58b..): BLUE's left edge (columns 0..3, rounded corners) + each row's own 4-px texture (columns 4..7) + BLUE's
  right border x69 as the separator | RGB's texture (in RGB column x - 50's phase) + RGB's columns 65..68 (right
  border, rounded corners). Selected = state k 3 (the light fill, dark text), unselected = k 0 (the dark fill, grey
  text), disabled (GREY, no media) = k 2 (the WAVEFORM COLOR tiles' own greyed look, neither selected). Captions CENTER
  / LEFT in the MK2 caption font (mk2_font.py), each in its segment state's own caption colour, centred in the half,
  cap top row 21 = LOAD / SAVE's caption rows. Images: label + state 0 (CENTER) + 1 (LEFT) + 4 (disabled); the group
  keeps its 5 kids, states 2 / 3 (pressed, never shown for a setting) show 0 / 1's images (`PH_DROP`): 81 images; the
  stacked button's 4 + disabled are not built for media.
- **SC_PH_PLACE=phase** (research): the stacked 72 x 53 button (tile (238,50,306,103)) and the toggle on any tap.
- **Checks:** build_shortcut.py asserts the art x 476..594 (the divider - 11, 9 px after SAVE), the tile
  (476,137,595,190) and PH_MID = its midpoint 536; verify_panel: the art recomputed from the MK2's images (every frame
  pixel; captions on the cap rows, centred, as wide as their word, dark on the selected segment; the selected segment
  light; disabled both dark and alike), the place against the panel's own art (the frame's two lines 317 / 605, LOAD's
  start 328, SAVE's art end 466), the divider and x 595..799 = the stock MK2 panel in 12 state combinations,
  `--render-ph DIR` (USB + CENTER, USB + LEFT, no media); verify_touch: the TILES record and split, taps on both
  segments (selected one: nothing), the edges and the split's two columns, the old stacked y split (150 / 176 alike), x
  595 and the old place (nothing), the GREY taps on named segments (disabled: both; LINK peer: the shown segment
  nothing, CENTER -> ds_write(3, USB, 13, 1); the PEER rule's no-ops on the segment not shown).

## The WAVEFORM COLOR tile's caption MONO

The left WAVEFORM COLOR tile (the MK2's BLUE button, images 0x585..0x58a) reads **MONO**: `wf_art.compose` erases the
caption box (9, 29)..(62, 44) with each row's texture, as for 3BAND, and draws MONO in the MK2 caption font (`mk2_font.py`:
M and O from the MK2's MEMORY button 0x4e4, columns 9..17 / 36..43 at cap top 21; N from BANK), cap top row 31, centred on
column 34, in the colour of BLUE's own caption per state. The frame and the blue swatch bar stay. The taps are
unchanged (sc_wfset -> wc_set index 0 = the stick's BLUE). `verify_panel.py`: MONO = BLUE outside the caption box,
>= 100 inked caption pixels (about 260 measured), not BLUE itself. The base colour is the Combined UTILITY row MONO
WAVEFORM COLOR (Tweaks build_mono.py).
