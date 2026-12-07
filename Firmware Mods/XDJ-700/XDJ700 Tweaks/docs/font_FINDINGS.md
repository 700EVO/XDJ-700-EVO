# MK2 system font on the XDJ-700 — findings (stage 7)

The XDJ-1000MK2's system-wide font is heavier and condensed; the 700's is thinner and wider. Stage 7 (`src/build_font.py`)
ports the MK2's font for the Latin / Cyrillic languages.

## How text is drawn (700 and MK2 alike)

1. **Text object.** `FUN_08d26864` (MK2 `FUN_09470220`) draws a text object. It is **identical code in both apps**; only
   its literal pool differs. It hands the string to the engine's draw call `FUN_08c2d19c` (MK2 `FUN_0935ab04`, same code).
2. **Language set.** The UI language picks a language set 0..17: LANG2FONT `FUN_08db728e`, then FONTSEL `FUN_08db7366`,
   which calls `FUN_08d28460`. It stores the set in `0x0e733848`, and `FUN_08d28488` reads it. English is set 0.
3. **Descriptor.** `FUN_08d207b4(font, set)` returns a 16-byte descriptor from `0x0e73366c`, initialised from ROM
   `0x08e60710` (MK2 `0x095f0a88`). There is one font style, so it holds 18 descriptors:
   - **+0/+1:** cell size: 700 0x18, MK2 0x1b;
   - **+5:** charset;
   - **+6:** anti-alias flag: 700 0, MK2 1;
   - **+0xc:** font handle.

   | sets | charset | 700 handle | MK2 handle |
   |---|---|---|---|
   | 0, 2..5, 7, 8, 12..17 | 4 (Latin) | 0 | 0 |
   | 6 (Russian) | 6 (Cyrillic) | 2 | 0 |
   | 1 (Japanese) | 2 (SJIS) | 0 | 1 |
   | 9 (Korean) | 0xf | 0 | 3 |
   | 10, 11 (Chinese) | 0xe | 8 | 4 |
4. **Fonts.** At boot `FUN_08d207f8` (MK2 `FUN_0946a0fc`) opens 10 fonts on the 700 and 6 on the MK2. Their font data table is
   at `0x0e7335f4`, ROM `0x08e60698` (MK2 ROM `0x095f0a40`). Its entries are {data, size, format 3}.
5. **Format 3.** It is the only registered format, in both apps. Its registration record in ROM is at 0x0807b444:
   `{3, open, close, info, metrics, glyph, close2}`. The 700's handlers:

   | handler | 700 | MK2 |
   |---|---|---|
   | open | 0x08c281e6 | 0x09355aee |
   | metrics | 0x08c28296 | 0x09355b9e |
   | glyph | 0x08c2841c | 0x09355d4a |

   Font *i* takes format-3 slot *i*: `0x09d301f4`, 0xc per slot, with the open flag at +2 and the data at +8.
6. **The glyph handler** is called as (r4 slot, r5 –, r6 glyph object, r7 metrics out, @0 code, @4 charset byte).
   - Glyph object: +0 buffer (a static 0x5100-byte area), +0x10 width, +0x14 height, +0x18 row bytes, +0x1c anti-alias request.
   - It copies the glyph into the buffer and fills in the metrics.
   - It does **not** use the slot to find the data. The **charset** picks a fixed slot's data:
     - 700: charsets 4..8 → fonts 0..4, 0xc/2 → font 5, 0xd/2 → 6, 0xf → 7, 1/0xe → 8, which runs on into font 9 by address;
     - MK2: charsets 4..8 → font 0 through five 8-byte {width, offset} tables, 0xc → font 1, 2/0xd → 2, 0xf → 3,
       1/0xe → 5 (GB symbol index < 0x40e) or 4.
   - Layouts: the 700 uses 24-px cells, 1 bit per pixel, 3 bytes per row. The MK2 uses 27-px cells, 2 bits per pixel,
     7 bytes per row, 0xc4 bytes copied; its CJK glyphs are 22 × 23, 6 bytes per row, 0x8a bytes.
   - The 700's handler **refuses** (returns 1) while the anti-alias request (+0x1c) is set. The MK2's never checks it.
7. **Pixels.** The render routine (700 `FUN_08c31b1c`, MK2 `FUN_0935f364`) asks an **app-supplied getter** for a pixel writer
   once per string:
   - the getter is `cfg+0x20`, installed from the literal at 0x08c2f92c: 700 `FUN_08c2f68c`, MK2 `FUN_0935cec6`;
   - it is called with r5 = log2 of the glyph bit depth (1 for anti-aliased text) and r6 = the surface format (the GUI uses 9);
   - the writer is then called per glyph pixel: (r4 level, r5 destination RGB565, @0 colour).
   - **The difference:**
     - 700 `FUN_08c2f5c2`: the colour is ARGB {R, G, B, A}. Any non-zero level writes or alpha-blends the full colour, so the
       grey levels are lost.
     - MK2 `FUN_0935ce66`: the colour is {fg index, bg row}. Level 1..3 picks a pre-blended RGB from a gradient table. The MK2's
       engine is a newer version of the same library: its render routine also passes the bit depth on a second getter call.

## Why swapping the data was not enough

**Dropping in the font data alone.** If the MK2's font 0 is used as the 700's font 0, with set 0's descriptor made the MK2's,
every text draws **blank**. The descriptor's anti-alias flag reaches the glyph object, and the 700's handler refuses
anti-aliased requests (step 6).

**A provider without a writer.** The MK2 shapes then draw, but with no grey levels: bold and jagged. This is the 700's
pixel writer: the MK2 shows its greys.

## What stage 7 does

1. **Font 9 → the MK2's font 0.** Font 9 is never named by a descriptor; its data is only reached as the run-on of font 8.
   Its data-table entry points at the MK2's font 0, appended with the MK2's five glyph tables. Font 8's run-on still reads
   the old font 9 data, which stays where it is.
2. **Glyph and metrics handlers in front of the 700's** (the record words 0x0807b454 / 0x0807b458). Slot 9 is served the MK2's
   way:
   - **charsets 4..8** come from their tables. ASCII always comes from the English table, because the MK2's tables 5..8 leave
     ASCII blank (offset 0).
   - **The brackets 【 】** of the browse labels. The labels are marked U+FFFA / U+FFFB: rekordbox writes them so in its
     database ("\ufffaARTIST\ufffb"), and the 700 has its own set for other media (0x08e3c5ca..: 【ALL】 【FOLDER】 【ALBUM】
     【ARTIST】 【GENRE】 【TRACK】 【SEARCH】 and the iPod-style 【Albums】 ... 【Playlists】). The engine hands them to the font
     as **KS X 1001 a1bc / a1bd (charset 0xf)**, even in English (its literal pairs 0xfffa / 0xfffb at 0x08c25d64 /
     0x08c26fd0); the MK2's provider also knows them as the specials **0xfffa / 0xfffb** of the other charsets. Both are
     served from the MK2's Korean font 3 glyphs 27 / 28 (its handler FUN_09355d4a case 0xf: index row * 94 + col - 0x3bbf,
     0x8a bytes, 22 x 23 px, 6 bytes per row), stored with a blank top row (24 rows, 288 bytes for both): width 22, height
     24. So the browse labels look like the MK2's. A 【 】 inside a track title gets the same glyphs: the 700 turns U+FFFA /
     U+FFFB into U+3010 / U+3011 before its Unicode → KS X 1001 table (ROM 0x08e6ee7c.. for U+3000.., the U+3010 entry at
     0x08e6ee9c, RAM copy 0x0e741df8), so the font cannot tell a label's bracket from a title's. (Setting that table's
     U+3010 / U+3011 entries to the unused codes a2e8 / a2e9 moves the browse labels' brackets as well.)
   - **The TRACK FILTER's rating stars:** the Filter project's BPM KEY page draws ☆ / ★ as text (U+2606 / U+2605). In the
     English UI the 700 hands them to the font as **JIS X 0208 2179 / 217a with charset 0xd** (seen with a breakpoint on
     `fg_lookup`: r4 the code, r5 the charset; not as KS codes). Its own JIS glyphs are 1-bit, so the stars would have no
     grey edges, while the MK2's (its JIS font 2, glyphs 88 / 89, 2-bit, byte for byte its Korean font 3's a1d9 / a1da) have.
     They are served like the brackets: four glyphs in the appended set (576 bytes), `STAR_KS` / `STAR_JIS` (charsets 2 /
     0xd and 0xf).
   - **charsets 1 / 0xe:** ASCII from the English table (0xbd bytes copied, as the MK2).
   - **other charsets:** the blanks 0x152 / 0x153, as on the MK2.

   **Every other two-byte code** (GB 1 / 0xe, KS X 1001 0xf, the SJIS / JIS charsets 2 / 0xc / 0xd: hanzi, Hangul, kana,
   kanji, Greek, symbols, full-width punctuation) goes to the 700's handler with slot 0: anti-alias request cleared for the
   call, then restored. The 1-bit glyph it returns is widened to 2 bits (level 3) in place, because a string is drawn at
   one bit depth. Other slots go to the 700's handlers unchanged.

   The MK2's symbol glyphs are not appended (its GB symbol font 5: GB codes with an MK2 symbol index < 0x40e, 143 KB, and its
   Korean font 3 rows a1..ac: 1128 glyphs, 155 KB; the MK2's engine draws such 23-row CJK glyphs one row lower, so they
   would be stored with a blank top row). They would cost RAM and change nothing visible: with four track titles in
   Chinese, Japanese, Korean and symbols, and with the UI language set to 한국어 / 中文(简体) / 中文(繁體) / 日本語, the pixels
   are the same with and without them (apart from the brackets), because those titles' symbols already come from the 700's
   glyphs. Those languages never use this stage's provider; the 700 keeps its UTILITY labels in English in them, as stock
   (the language mostly picks the font set for titles, as on the NXS2). Where a language's font lacks a character (Hangul or
   å under Chinese) it shows "~", as stock.
3. **Descriptors.** The 14 sets with charset 4 or 6 get cell 0x1b, +6 = 1 and handle 9. Sets 1, 9, 10 and 11 are unchanged.
4. **Pixel writer.** The getter literal points at a wrapper. For r5 = 1 on format 9 it returns an anti-aliasing writer;
   everything else goes to the stock getter.
   - Level 3 is the stock write.
   - **Levels 1 and 2 the MK2's way.** The MK2's writer `FUN_0935ce66` takes the colour as {start index, row} and writes
     `table[row * 8 + start + level]`, a fixed RGB, never a blend. The table (MK2 RAM 0x13ba3094, its literal 0x0935cf98)
     has 24 rows of 8 (rows 0..11 per text colour, 12..23 see the halo rows below): per text colour a gradient for a dark
     background (steps 0..3) and one for a light background (4..7), e.g. row 0: 000000 848684 c6c7c6 ffffff | 000000 b5b6bd
     5a595a 000000 (white on dark, black on light), row 5 red: 521818 941010 ff0000 | f7babd ff595a ff0000. It is copied into
     the stage. The 700's engine passes an ARGB colour instead, so the writer takes the row whose full colour (step 3 / 7) is
     the text colour, and the half by the background under the pixel (8 x luma 16 R5 + 20 G6 + 8 B5 < 1024: dark),
     trying the other half when that one lacks the colour (white is only in a dark half, black only in a light half).
     It writes that step's colour. In the browse list this gives the MK2's colours exactly: white text on the dark rows
     (255,255,255) / (197,198,197) / (131,133,131) and black text on the light panel (0,0,0) / (90,89,90) / (180,182,189).
     (A blend would give (139,141,139), (123,129,123), (189,194,189), (180,178,180), ...)
   - **Grey text on a light row** (played / disabled titles on the white cursor row). The 700 passes its grey as opaque
     808080, which the table has only in row 1's DARK half (808080 / 606060 / 404040). On a light background the writer
     would take that half (the background's half lacks the colour), so the edges would run towards black: a dark rim around
     a lighter core. The MK2 picks the half by the background for the same colour index: on a light row its disabled PLAY
     MODE text is row 1's LIGHT half, core 9c9a9c with edges c6c7ce / adaeb5. So a row whose two halves are near-identical
     (max channel difference <= 0x30: only row 1) found in the other half is drawn with the background's half, at all three
     levels (level 3 too, so the core is the MK2's 9c9a9c). Every other colour keeps the rule above (white on light still
     uses row 0's dark half; level 3 the stock write, except black, see the halo rows). The grey title on the light row is
     (156,153,156) / (172,174,180) / (197,198,205), the MK2's colours.
   - **Halo rows** (the MY SETTINGS title). The 700 draws the title on its mid-grey bar (148,145,148) in plain black, so the
     writer takes row 0's light half, made for white rows: its faint edge b5b6bd is LIGHTER than the bar, a light halo round
     every letter. The MK2 (same bar colour) draws its title with row 12's light half: core 080c08, edges 7b868c / 52595a;
     its UTILITY value cell (148,161,172) uses the same row for black. Its disabled PLAY MODE on a dark row (49,48,49) still
     uses row 1's dark half (404040 / 606060), not the tinted rows 13..21 (whose faint steps are closer to that
     background), so the MK2 does not pick rows by distance: its text object names them. The rule here: when the found
     half's faint step (level 1) is not between the text and the background in luma, a half of rows 12..23 with the same
     full colour (within 0x10 a channel), neutral greys and not empty, whose faint step is, is used for all three levels.
     From the MK2 table that gives exactly one case (asserted by the build): black, row 0 light -> row 12 light, used when
     the background's 8 x luma is below b5b6bd's (1461) and at least 7b868c's (1056). Black's level 3 goes through the
     table for this (the core becomes 080c08 there, 000000 elsewhere). The MY SETTINGS title is then pixel for pixel the
     MK2's (080c08 648 px, 7b868c 319, 52595a 202), the UTILITY value cell too; white and light-grey rows, dark rows and
     grey text are unchanged.

     The UTILITY cursor on PLAY MODE with a track loaded, "CONTINUE" greyed: the grey 808080 on the blue-grey value cell
     (148,161,172) would take row 1's light half (edges c6c7ce / adaeb5, lighter than the cell); the MK2 draws it with
     row 23 (core 7b797b, edges 8c969c / 7b827b). The candidate rows are matched by the 700's text colour (808080 ~
     7b797b, not by the found half's full colour 9c9a9c) and each half's faint step is judged against its own full colour;
     the build asserts two cases: black row 0 light -> row 12, grey row 1 light (after the grey swap) -> row 23. The label
     on the light cursor row keeps row 1's light half, as the MK2's (identical colours). The writer and its literals sit
     behind the shared literal pool (code size).

     **Grey on the coloured header bars.** The 700 greys the title (808080) on the yellow bar when the MENU list opens over
     the playback screen (the MK2 keeps it white); row 1's dark half would give it black rims (404040 / 606060). The MK2's
     rows 13..20 are its grey on its eight coloured header bars (step 1 = the bar and the grey half and half: 874790 pink,
     784145 red, 7d5627 orange, 7d772c yellow, 397445 green, 396f7d cyan, 2d437e blue, 622c83 purple; row 21, 383b3d, grey
     on near-black, the MK2 does not use on its dark rows). The writer picks them by the background: each row owns a box of
     colours +-0x30 a channel round the bar colour its step 1 predicts (2 x step 1 - grey), neighbouring boxes split
     halfway on the channel that tells them apart (`TINT`, 8 bytes a row, -1 at the end); only for grey on a dark
     background (the light ones stay the halo rows'). The build asserts the MK2's nine bars (images 0x62d..0x635) land on
     their rows (the grey bar on none) and that black, the list rows, white and the title / value cells land on none. The
     check sits behind the blend code (the short branches round the writer reach their targets). The greyed title's edges
     are 7d772c / 737650 on the yellow bar.
   - A colour the table does not have, or a translucent one, still blends as below.
   - The blend: levels 1 and 2 call the stock writer with the colour's alpha scaled, so the pixel blends into the actual
     background. The coverage is fitted to the MK2's tones over its list backgrounds: dark text 66 / 161, light text 117 / 191 (/256),
     picked by luma. Black text on (246,242,246) / (238,234,238) gives MK2 (180,182,189) / (90,89,90); white text on the
     dark rows gives MK2 (131,133,131) / (197,198,197).
   - (The MK2's fixed colours give its white text on the blue bars grey fringes; with the table that is so here too.)
5. **Clip.** The engine clips each string to its text box: the rectangle in the draw call's 5th stack argument,
   {x, y, w.w, h.w}, for example {110, 78, 518, 24}. The 700's boxes are 24 px, made for its 24-px glyphs, and the MK2's
   descenders (glyph rows 24..26) were cut. **Pixel diff against the MK2:** the text sits in the same place, but its ink
   ended 3 rows early.
   - All 11 references to the draw entry `FUN_08c2d19c` point at a wrapper. For strings in the MK2 font (font object +0x20
     = slot 9, +0x24 = format 3) it passes a copy of the rectangle, 2 px taller at the top (for accents in centred text) and
     3 px at the bottom.
   - Other strings, and the caller's own rectangle, are unchanged.
   - Text placement is not affected: the drawer aligns to an anchor point, and the rectangle only clips.
   - Scrolling the artist list to its end and redrawing gives a pixel-identical screen, so no stale descender pixels are
     left behind.

## Fixes from the visual comparison with the stock MK2

Comparing the stage against a stock XDJ-1000MK2 and a stock 700, side by side, found these differences. Each fix is
checked in `src/verify_font.py`.

- **Scrolling text (marquee).** A scrolling title is drawn into an off-screen buffer filled with the colour key F81F,
  then laid over the screen with the key transparent. The writer would read the key as the background. Its luma (744)
  picks the dark half, so:
  - the green playing title (009500, not a table colour) blends into magenta: rims bd24bd / 5a5d5a;
  - a greyed title gets row 1's dark rims 404040 / 606060 on the white cursor row.

  Only the browse cursor row scrolls, and its colour is the 700's (238,234,238) = ef5d. The writer (`aw_some`) therefore
  replaces a key pixel under the glyph with ef5d before anything else. The half choice, the halo test, the tints and the
  blend all see the cursor row, and the pixel is written in any case. On the key and on ef5d the writer gives the same
  result for black, white, both greys, the green, other and translucent colours, at levels 1..3. Grey gives c6c7ce /
  adaeb5 / 9c9a9c and black gives b5b6bd / 5a595a / 000000, as on the MK2.
- **The playing green.** The 700 keeps its skin's playing green 009500, which is not a table colour. Blended, its edges
  are 52b252 / acd2ac with core 009500. The MK2 draws its playing title with row 2's light half: core 008200, edges
  adcbad / 429e42 (captured as 008100 / 419d41 / accaac, the same in RGB565). On a light background the writer takes
  009500 as that row at all three levels (`ALIAS`; level 3 goes through the table, like the grey's). On a dark background
  it is drawn as before (blend, stock core), because no MK2 capture shows its playing green on a dark row.
  - Level 3 of an aliased colour on a dark background reaches `aw_nofound`. `aw_key` therefore keeps the caller's level
    word on the stack and gives it back for the stock write.
  - The GUI passes the playing green on the cursor row (title marquee and artist column alike) as {00, 94, 00, ff} =
    0xff009400: opaque, so `aw_opaque`; levels 1 / 2 go `aw_key` -> not found -> `aw_blend`, level 3 `aw_full`. 009500 is
    only how the RGB565 pixel 04a0 reads back. Off the cursor row the word is 0xff00ff00 (a table colour); black
    0xff000000 and white 0xffffffff take the table; no translucent word was seen for list text.
  - So the alias matches by RGB565 value: `aw_opaque` masks the colour with `ALIAS_MASK` = f8fcf8 (the R5 G6 B5 bits the
    16-bit surface keeps) and, when it equals the alias word 009400, uses 009400 as the key. Every opaque word that draws
    as pixel 04a0 (R 00..07, G 94..97, B 00..07) takes the same path: levels 1 / 2 through `aw_key` (light background:
    row 2's light half), level 3 through the table key 009400 (`L3_KEYS`). On a dark background nothing changes: the
    blend and the stock write still get the caller's word (r2), not the canonical one. A translucent word (A < ff) still
    blends / goes to the stock write.
  - Build asserts: the alias word is its own class's base, 009500 is in its class, no gradient-table colour (any step) is
    in the class, the alias is no halo / grey key, row 2 light = 008200 with edges adcbad / 429e42. Code 0x5c8 of 0x600.
  - Expected on screen, playing track on the browse cursor row: core 008100, edges 419d41 / accaac (captures read RGB565
    as floor(v x 255 / max)), the same in the title marquee and the artist column. Off the cursor row: core 00ff00, edges
    08ba08 / 104810.
- **Greyed text on the default navy title bar.** The 700's default bar (image 0x328, and the title strip of the list
  backgrounds 0x34f..0x357) is a navy gradient, (8,28,56)..(24,56,104). Its lower half falls into the boxes of the blue
  row 19 and the aqua row 18, so greyed text would get tinted rims (29407b / 52617b on top, 396d7b / 5a717b below). The
  MK2 names its tinted rows by the chosen bar and uses row 21 on its default bar (383b3d / 4f575c / 808080: rims 393839 /
  4a555a in RGB565; counted in MK2 captures with the title box at y 66..99: LINK INFO 393839 x 364 / 4a555a x 182,
  "Not Loaded." 210 / 228, BACKGROUND COLOR 102 / 81, core 838183).
  - Every box that one of the default bar's colours falls in is narrowed, on as few channels as possible, to the range of
    its own bars' colours (the 700's coloured bars 0x329..0x331 / 0x3e1..0x3f2 and the MK2's 0x62d..0x635): blue row 19
    to G 16..32, aqua row 18 to R 0..8.
  - A ninth table entry, last (the writer reads the table first match first), sends the hull of the bar's 20 navy colours,
    R 8..24 / G 28..56 / B 56..104, to row 21. (Without it the navy bar has no row, i.e. row 1's dark half with rims
    424142 / 636163, not the MK2's.) The strip's 13 neutral greys (the list backgrounds' dark edges, (24,28,24)..(48,48,48))
    keep no row (row 1, as the MK2's dark list rows).
  - The build asserts: no navy colour falls in a bar row 13..20; every navy colour and the MK2's default 103062 resolve
    to row 21; the neutral greys to none; every colour of the 27 coloured 700 bars and the MK2's 8 keeps its row. Grey on
    (16,44,80), (24,56,104), (16,52,96), (8,28,56), (16,48,96) gives 393839 / 4a555a; on (24,28,32), (40,44,48), (48,48,48)
    row 1.
  - Left as it is: the two darkest edge colours of the 700's magenta bars, (104,24,104) / (104,28,104), lie in the purple
    row's box.
- **MK2-sized boxes.** The clip wrapper makes every MK2-font box 2 px taller at the top and 3 px at the bottom. That is
  needed for the 700's 24 / 26 px boxes. The Shortcut Screen's jump captions (MK2 text nodes 0x51 / 0x57 / 0x5d / 0x63,
  27 px boxes) would show the overshoot row of C / G / S that the MK2 clips. A box 27 px or taller (`MK2_CELL`) goes to the
  drawer unchanged, so the MK2's own clip applies there, and on the Filter / MY TAG panels too.

## Title and header bars of 30 rows

The MK2's title and header bars are 30 rows high. The 700's are 27 rows (688 x 27 images, dithered vertical gradient with
darker corner pixels in rows 0 and 26). The stage makes every 700 title / header bar 30 rows at **y 73..102**: the bars grow
3 rows UP and nothing below y 102 moves. Code: `build_font.py` (`BAR30_*`, `LIST_*`, `PANEL_*`, the `mb_lookup` composer,
the wrapper's `BAR_*`), the Filter's funnel bar (`XDJ700 Filter/src/build_filter.py`, `OPTB`).

The MK2's bars (main bars 0x52c default, 0x52d..0x535 for the colours, 688 x 30) are one flat colour each, so there is no
profile to copy. Each 700 bar keeps its own look: rows 0, 1, 2, 2, 2, 2, 3..26 of the stock bar (the grey header's rounded
corner stays on top, row 2 fills the three added rows, rows 3.. sit at their stock screen y).

### Which bars

From the panel / node tables and the bar-image table (RAM 0x0e734d60, data ROM 0x08e61e04, 10 rows x 6 halfword ids; the row
is MY SETTINGS > BACKGROUND COLOR, `display state copy (0x0ba39a60) + 8` modulo 10: DEFAULT COLOR (navy 0x328, also with no
track loaded), PINK, RED, ORANGE, YELLOW, GREEN, AQUA, BLUE, PURPLE, and the dark grey bar (row 9)):
- **Main title bar**, main panel (root record 4) node 5: its image is column 2 of the table (0x329..0x331), set by the main
  refresh (0x08dc4adc: `SetImage(main panel, node 5, id)`, the only SetImage on node 5; the literal 0x08dc4d10 is that
  column's only reference). The static node data names 0x3eb before the first refresh.
- **List header bar**, list panel (root record 5) node 67: columns 0 and 1 (0x328, 0x3e1..0x3f2; read only by the list
  refresh 0x08dc04ac through the literals 0x08dc070c / 10). It is the bar of every browse list, the search results, TAG LIST
  (dark grey row 9), INFO's left half and UTILITY.
- **Right-hand panel's grey header** (root record 2) node 31, its background 0x3c2 (360 x 243: the grey header in rows
  0..26 with the rounded corner in rows 0 / 1, the body below). MENU (MY SETTINGS, LIST MENU, LOAD PREVIOUS TRACK), INFO's
  track info and LINK INFO show their headers in it, also on the main screen.
- The list backgrounds 0x34f..0x357 (node 68, 688 x 243, a 27-row strip on top) stay as they are: node 67 covers the strip.
  Columns 3..5 of the table (literals 0x08dbf86c / 74 / 78) are scroll-bar pieces, not bars.

The three column sets differ only in rows 25 / 26: column 0 darkens x 400..683, column 1 darkens x 10..295. So the main bar
equals column 0 left of x 400 and column 1 from x 400 on (the build checks this for all 10 rows). Under the main bar,
y 103..105 is black; the next main-panel image starts at y 111 (the 1-beat arrows).

### A node above its panel's top is not drawn

Giving a bar node a negative data ROM y does not clip it: the node (and for the right-hand panel the whole background) is
not drawn at all. So the **panels** move up: root records 4 / 5 / 2 y0 76 -> 73 (x0, x1, y1 kept), their descriptors' height
(+0x1e) +3 (main 244 -> 247, list and right-hand 243 -> 246), and every node of theirs 3 rows DOWN in the data ROM (type 0
text and type 3 rect: y0 / y1; type 1 image: y; type 5 is a container of the node at its +8; type 6 nodes, the 12-byte
switch groups {6, 1, 0 / 1} that the main panel has 11 of, have no place of their own, so they are not moved - reading +20 /
+22 as theirs would move the NEXT node twice). Kept at their stock data ROM y, so 3 rows up on the screen: the bar nodes (67,
31 and the main bar node 5), the list's category icon node 4 (2 -> screen 75) and the main title's two icons 0x4c / 0x36
(0x08e3bbac / 0x08e3bbc4: screen 75, icon ink bar + 4 as the MK2's). In the Combined chain, node 56 of the main panel is Beat
Jump's arrows image (y 35 -> 38, screen y 111 kept).

Static positions are panel-relative, run-time positions are screen coordinates (FUN_08dc1426 sets x0 = 98 + x; FUN_08d2384a
moves a node by a delta), the touch table is absolute. Every other node therefore keeps its screen place. The two cursor y
tables are panel-relative and get +3: the list cursor (FUN_08dc11bc, node 0x41, data ROM 0x08e629b8 = RAM 0x0e735914: 30, 60
.. 210; literal 0x08dc1518) and the right-hand cursor 0x3c1 (FUN_08dc1570, node 0x1e, data ROM 0x08e6303e = RAM 0x0e735f9a: 31,
61 .. 211; literal 0x08dc17d4). No other run-time y writer exists for these panels: the list panel object 0x0e7357b8's 15
literals and the dialog panel object 0x0e735f6c's 3 lead to these tables and to image / visibility / x setters only (the
main refresh sets the title / key boxes' x only: FUN_08dc1426 -> FUN_08db5b10 / 5b34 write +24 / +28), and the list's scroll
knob is its own layer at absolute (102, 109). The main screen object 0x0e73614c has 5 literal pools, all in the main refresh
code (SetImage / visibility / x).

The right-hand panel also shows on the main screen (MENU: LOAD PREVIOUS TRACK). It stays at y 73 there too, so its header
(73..102) lines up with the main title bar's rows and the panel's rows keep matching the absolute touch zones. (The panel
node is heap memory; its only static pointer is 0x0e735f6c. FUN_08d22b0e, the type-0x17 panel node's draw, reads the node's
+24 / +26 at every draw through the origin getter FUN_08d28020, literal 0x08d22d58, which has 6 users, all stock.)

### The images

`mb_lookup` is a table-driven composer, chained in front of stage 1's accessor head (`ACC_LIT`), with three kinds. Each has a
descriptor {last id, record, slot, slot end, segments, words left / right} and its own slot in the stock main bars' pixel
memory 0x329..0x331 (0x084b7870..0x08509290, 334 KB, read by nothing once column 2 names our ids):
- MAIN: the ids 0x980..0x989 that column 2 of the table names (free in every build: 8 hot cues / Beat Jump up to 0x499,
  Shortcut 0x800.., needle 0x900..0x90c, Filter screens 0xa00.., Key Shift after the Filter). Per BACKGROUND COLOR row the
  list bar left of x 400 and the info bar right of it. Slot 0x084b7880 (41,280 B);
- LIST: the list bar's own ids 0x328, 0x3e1..0x3f2 -> 688 x 30, slot 0x084c19c0 (41,280 B);
- PANEL: 0x3c2 -> 360 x 246, rows 0, 1, 2, 2, 2, 2, 3..242, slot 0x084cbb00 (177,120 B; composed once);
- the block's last 41,280 B (0x084ff140, `FILTER_RESERVE`) are the Filter's funnel bar's.

The source rows run as segments {row offset, rows, step 0 / stride}, so a kind costs 8 B per run. Every other id goes on
untouched (r0 = the previous hook, r4 and macl kept). A slot is written once per id, back by cache lines (ocbp, synco: the 2D
engine reads by DMA from copy-back cache), and keyed by its id: a repeated lookup writes nothing. The lookup returns a ready
record (+0xc slot, +0x10 pitch 1376 (360 x 2 = 720 for the panel), no alpha), as the needle stage does. The image does not
grow and the Combined layout does not move: the font area keeps its 0x17000 B (the bars' block is 0x450 B inside it,
asserted). In the image the slots stay the stock bars, so image-identity checks still see them stock; no source lies in a
slot (asserted).

### The text

The wrapper's bar rule: a box with y 78 and h 24 (the 700's title / header bar boxes: main nodes 1 / 2, list 2 / 3, dialog 0 are
the only text nodes at that y, checked in the stock node tables) gets the clip y 73, h 30 (`BAR_CLIP_DY` -5, `BAR_GROW` 6) and the
string 3 px up (`BAR_DY` -3, anchor 75). The rule applies on every screen, including the main screen's title, key and
"Not Loaded." boxes (the main refresh sets those boxes at run time: title (140, 488) or (110, 518), key (669, -146); the
rule keys on y 78 / h 24, not on the box's x). Result, relative to the bar (the MK2's bar is at y 69): bracket / icon ink bar
+ 4, capitals bar + 5, the count bar + 3, the FILTER funnel bar + 7, the MK2 cell 75..101 with the MK2's one clear row below.
Descenders (the 'y' of "Lonely") stay inside the bar.

Why a 3 px shift and a clip to the bar: MK2 glyph rows 25 / 26 carry real ink (row 25 the bowl of g, the hooks of j / y / ý /
ÿ, the stems of p / q / µ / þ / ¡, the cedillas; row 26 the bottom of g / p / q / µ / þ / ¡), so the clip must keep the full
27-row cell. Accented capitals have ink from glyph row 0.

Every other box keeps the +2 / +3 clip extension, so the list rows (pixel-identical to the MK2) are unchanged.

### Scrolling text layer

The list's scrolling text is drawn twice into an off-screen layer (surface 256 x 30, format 9, filled with the key colour F81F)
by `FUN_08dc0118` (pr 0x08dc02b2 / 0x08dc02e8) at layer y 0, flags 0x11, with no clip rectangle (the wrapper passes such a
call straight through). The layer is created once per marquee by `FUN_08dbfd24` (`FUN_08c2d510`, 0x08dbfeea) at SCREEN
(node x0 + 98, node y0 + 76): the list panel's stock origin as two immediates, `add #98,r0` at 0x08dbfec8 and `add #76,r0`
at 0x08dbfed6 (the node is the marquee table entry's +0x14, 0x0e735c30 + 0x74 x n, taken by `FUN_08dbe51a` from the list
panel object *0x0e7357b8 only). With the list panel at y 73 and its nodes 3 rows down in the data ROM, the y immediate must
be the panel's y0: `build_font.py` (`MQL_*`) changes it to `add #73,r0` (0x704c -> 0x7049). Then the scrolling text sits on
the static rows in every list that scrolls (browse / playlist / search / TAG LIST / INFO list / UTILITY; the right-hand
panel and the main panel have no marquee). The build asserts the stock code around it (mov.w @(26,r10) / add / mov r0,r6; the x
pair; the create call), the node source literal 0x08dbec94 = 0x0e7357b8, the marquee table's 7 literals, that this is the
image's only `add #98` / `add #76` pair, and that record 5 is at (98, 73).

### The FILTER funnel

The Filter's lookup is in front of the font stage's in the Combined chain and builds its own bar with the funnel while the
filtered list shows. When its input has the list panel at y 73 (`OPTB`), it builds the same 688 x 30 rows and puts the MK2's
funnel at row 3 (screen 76 = bar + 3, the MK2's; funnel ink 80, the MK2's 76 on its bar at 69), in the font stage's reserve
(its own appended 27-row slot stays, unused, so no later stage moves: a 30-row appended slot would put Key Shift 1.1 KB past
its 0x092f4000 limit). Without the font stage (the Filter project's own build) nothing changes.

### Checks

- `verify_font.py`: the bar rule over the box set (10 display modes x 20 boxes x 13 (y, h) variants: every y 78 / h 24 box ->
  73 / 30 / string 75, y 81 / 76 / 75 / 73 plain); the stock main refresh sets x only (including the x setters' stores); the
  three panels' records / descriptors / every node against the stock tables (the 11 switch groups have no place; distinct
  words are counted) and the two cursor tables against the stock + 3 (computed independently); the icons at 75; the table's
  column 2 = our ids, the other columns and the refresh code stock; the 28 bar records and the pixel memory unchanged in the
  image, the four slots in order inside the block, clear of every source; every id through `mb_lookup` (image, record,
  write-back, cache, the other slots untouched, interleaved with a main bar, a repeated id writing nothing, 15 other ids
  passed on); each composed image = stock rows 0, 1, 2, 2, 2, 2, 3..; the marquee immediate 76 -> 73 and the rest of
  FUN_08dbfd24 stock, every list text node's layer y = its static screen y.
- `verify_static.py`: the three records' y0, the descriptors' heights, the node y words, the two cursor tables, the table's 10
  column-2 words, the marquee immediate.
- Mutation checks: each of a series of byte mutations (the clip y / h / string offset, the icons, bar nodes, records, descriptors, a
  shifted node, the rect node, both cursor tables, the segments, the source table, the id ranges, the records, the panel
  source, a block pixel, the marquee layer y / x / source literal, a switch group's bytes, the table's column 2 or column 0,
  the accessor literal unchained, the display-mode / record fields of the wrapper) fails verify_font; the control passes.
- Filter `verify_tap.py`: the funnel bar in both modes (27 rows / 30 rows, the slot, the rows, the funnel table against the
  MK2's funnel image 0xbe at (FX, FY)).
- Combined `check_combined.py`: the ids through the whole chain, the panels and nodes in the final app, the funnel bar through
  the whole chain with the funnel on / off / another screen, the text rule through the real draw chain.
- On screen, against the stock MK2 (bar-relative rows, pixel for pixel): the bar 73..102 (MK2 69..98); [TRACK]: bracket /
  capitals ink bar + 4..24, the count bar + 3..25, the funnel bar + 7..23; INFO: the USB icon from bar + 9, "USB@PLAYER1" /
  "TRACK 002/024" bar + 5..23; UTILITY bar + 5..23; TAG LIST "1" icon bar + 5..21, "Total Track 0" bar + 4..23; search magnifier
  bar + 4..23; the grey header (MY SETTINGS, LINK INFO): grey 73..102, corner pixels as the MK2's, text ink bar + 5..23; the main
  screen: "Not Loaded." ink bar + 5..23, a long title bar + 4..27, the note icon bar + 4..23, the key bar + 5..23. The scrolling
  title's ink matches the same title drawn static in its row (dy 0), and a loaded track on the cursor row has title ink row
  + 4..29, artist + 5..24 like the MK2.

## Title-bar symbols

Every symbol in a 700 title / header bar is a 24 x 24 image node: the list panel's category icon (node 4, data ROM
0x08e39234, `{1, 0, x, y 2, id}`: source / TAG LIST / SEARCH / folder / playlist / USB icons, set at run time from the item
type) and the main title's note 0x4c and key 0x36. The FILTER funnel is the Filter project's (already the MK2's).

Bar-relative ink rows (the image nodes sit at bar + 2 on both models):

| symbol | screen | node / image (700 = MK2) | rows | x (screen ink column) |
|---|---|---|---|---|
| USB | USB root, USB source, INFO | list node 4 / 0x90 = 0x136 | 9..19 | 115 |
| USB (grey) | LINK INFO, MY SETTINGS | list node 4 / 0x92 = 0x138 | 9..19 | 115 |
| rekordbox logo | rekordbox source | list node 4 / 0x79 = 0x11f | 4..23 | 117 |
| TAG LIST "1" | TAG LIST | list node 4 / 0x60 = 0xfe | 5..21 | 116 |
| magnifier | SEARCH keyboard / results | list node 4 / 0x86 = 0x12c | 4..23 | 115 |
| playlist | 2025_4; LIST MENU (grey) | list node 4 / 0x6c = 0x10a; grey 0x6e = 0x10c | 4..23 | 117 |
| folder | PLAYLIST > Per Maand | list node 4 / 700 0x2d (closed, = MK2 0xc1), MK2 0xc4 (open, = 700 0x30) | 5..22 | 116 |
| note | main title | main 0x08e3bbac / 0x4c = 0xea | 4..23 | 116 |
| key | main title | main 0x08e3bbc4 / 0x36 = 0xca | 5..22 | 642 |
| FILTER funnel | [TRACK] filtered | Filter project | 7..23 | 647 |

* **Images**: the 700's item-type icon table (data ROM 0x08e616b4, 3 ids per item type, types clamped to 100; the category
  icons 0x08e61888 are its entries 78..) and the MK2's (0x095f2614, clamp 112) are entry for entry pixel-identical (225
  pairs), with one renumbering: the 700's type 61 (pencil 0x96..0x98) = the MK2's type 59 (0x13c..0x13e; the MK2's 59..63 = the
  pencil + its TAG LISTs 1..4, MK2-only types 59, 60, 62, 63, 98 = the FILTER funnel, 101). The search magnifier 0x86 = 0x12c, the
  node's static 0x2 = 0x93, the main key 0x36 = 0xca. The MK2 has no newer drawing of any bar symbol: nothing is copied.
* **X**: the list panel's category icon node is at x 12 in the 700 (screen 110) and at x 15 in the MK2 (0x095c3a7c, screen
  113); the bar text starts at 141 on both. build_font writes x 15 (`BAR_ICON_X`; its y and id stay stock). Every list / browse /
  INFO / MENU header symbol then lands on the MK2's pixels.
* **Not the same as the MK2**: the main title's key TEXT starts at x 689 vs the MK2's 671 (the stock 700 670): Key Shift's
  three-space prefix keeps the key in place for "> Am" / "< Am". The key symbol itself is at the MK2's place.
* Checks: the node x = the MK2 node's with the rest stock; the item-type icon table entry for entry = the MK2's and stock
  (228 pairs); mutation checks on the node x / y / id, the main icons' x / y, one pixel of 0x4c / 0x60 / 0x30 / 0x6c / 0x90 /
  0x86 / 0x79 / 0x36, the folder type's entry, a category entry; verify_static allows and requires the node's x halfword.

## The opened folder's header icon

Inside an opened folder (PLAYLIST > "Per Maand"; any list opened from a folder row) the header shows the OPEN folder
(0x30 = the MK2's 0xc4), like the MK2, where the stock 700 shows the closed one (0x2d).

How the list header icon is chosen (700; the MK2 is the same code at the addresses in brackets):

* The browse list word `0x0ba15598` (MK2 `0x0da45840`) is written by the list request handler FUN_08d8a1c8 (MK2
  FUN_094e417c) as `(FUN_08d89ebc(cat, sub) << 8) | cat_word`. FUN_08d89ebc reads column 1 of the category table
  `0x080cc4d4` (20-byte rows; 67 / 68 rows, identical apart from the MK2's extra category 37): 0, 84 / 85 (USB / SD media
  icons, for column value 1 with sub 3 / 2; the MK2 also 79 = rekordbox for sub 4). It can never produce 1, 8, 37, 53 ...:
  those come from the HIGH BYTE OF THE REQUEST'S CATEGORY WORD itself, i.e. the item type of the row that was opened
  (FUN_08d8af44 compares the whole word, so such a request finds no table row and adds 0).
* FUN_08db3fa0 (MK2 FUN_0952009e, identical) copies byte 1 of that word to `0x0ba39a3c + 28` (MK2 `0x0da77d6c + 28`).
* The header drawer FUN_08db7f7e (MK2 FUN_095243c4, identical logic) copies `+28 & 0xff` into its own word
  `0x0e734e14` (MK2 `0x13bc90a4`) at 0x08db8090; at 0x08db841e it reads column 0 of the RAM icon table `0x0e734610` (MK2
  `0x13bc879c`) at that type for the icon-present flag, calls FUN_08db4eb8(0x0c093c70, flag) through the pool word
  `0x08db84d8`, reads the type again, clamps it to 100 (MK2 112) and takes column 0 as the image id. Type 1 = 0x2d
  (closed folder, MK2 0xc1), type 53 = 0x30 (open folder, MK2 0xc4), the same table index in both.
* The rows: both firmwares turn a folder row's type 1 into 53 when the cursor lands on it and back when it leaves
  (cursor routine FUN_08daf62c / MK2 FUN_09515ba8; the row builder FUN_08dad1c8 / MK2 FUN_09512e5c for rows built with
  the cursor flag 8; FUN_08daf62c also at 0x08daf6b8). That is why the cursor's folder row shows the open folder on both.
  The conversion comes AFTER the cursor callback (FUN_08db148e, which stores the cursor index), and the right-hand
  preview list of the folder is requested with the row's type at that moment (1). The MK2's FUN_09515ba8 has an extra
  block after the conversion (`if FUN_09519862() == 1 || FUN_0951959e() == 6`: panel 1 flag 0x20, its old / new rows
  flag 4) that re-flags the preview panel; the 700's FUN_08daf62c ends after the conversion. Opening the folder promotes
  the preview list, so the 700's header keeps type 1 and the MK2's has 53. (The end-to-end path from that re-flag to the
  MK2's request is not traced; the conclusion rests on the two routines' difference and the identical drawer / model code.)

The header type must not be changed in the browse model: it is read for behaviour in many places (FUN_08db1392: 1 or 0x35
the same; the folder open logic; FUN_08dbb382 places the header text 30 px left when the type has an icon, which both 1 and 53
have), so the rows and the model are left alone. Only the icon pick of the header changes.

**Where the hook sits.** The list header is line 0 of the TITLE model (display copy `0x0ba39a60`, copied each frame from
`0x0ba34f2c`): its text "Per Maand" at `0x0ba39adc` (+0x7c, UTF-16 with a length word), its icon word at `0x0ba39ac8` = 1
(lines 0x110c apart; on the main screen the same line holds type 4 = the note 0x4c, line 1 the key type 15 = 0x36). The title
line drawer FUN_08dc1426 (called by the main / browse refresh FUN_08dc4830 through its data word 0x08dc4d18, and by a bsr at
0x08dc05d0) picks the icon at 0x08dc1494..0x08dc14b2: `mov.w @(r0,r5),r4` with r5 = 0x0ba39ac8 (pool 0x08dc1528), r0 = line x
0x110c, then FUN_08db7ec4(type, 0, line) through the pool word **0x08dc152c** (one reader, 0x08dc14a4); the getter returns
column 0 of the RAM icon table (grey / line 1 variants as stock). (The header drawer FUN_08db7f7e exits early here: its type
words `0x0ba39a3c + 28` and `0x0e734e14` stay 0 while the header is up, so a hook at its pool word 0x08db84d8 is never
reached.)

The stage points the pool word 0x08dc152c at `fh_ttl` (20 bytes in the stage's area, after the bars' block: 0x091fee54 on
the Combined chain, 0x091d9e54 on the Tweaks chain; the area stays 0x17000):

```
fh_ttl: mov r4,r0
        cmp/eq #1,r0
        bf fh_go
        mov #53,r4             ; column 0 of 53 = 0x30 (the MK2's 0xc4)
fh_go:  mov.l FH_fn,r1         ; 0x08db7ec4
        jmp @r1                ; r5..r7 as the drawer set them
        nop
```

bytes `4360 0188 008b 35e4 01d1 2b41 0900 0900 c47edb08`. Every title line whose icon type is 1 shows the open folder (playlist
folders, FOLDER-mode directories, the same over LINK); other types are unchanged. The list rows call the getter through their
own pool words (0x08dbdd00, 0x08dbdfb8, 0x08dbe584, 0x08dbe7f0, 0x08dbe958, 0x08dc17e0, 0x08dc18a8, 0x08dc1a6c): unchanged, a
folder row keeps the closed folder (the cursor row's 53 = open, as on the MK2).

Checks: the pool word = fh_ttl (stock FUN_08db7ec4, one reader 0x08dc14a4), FUN_08dc1426 0x08dc1426..0x08dc1540 and the getter
0x08db7ec4..0x08db7f70 otherwise stock, the entry-base pool word 0x08dc1528 stock, FUN_08db7f7e's pool word stock; the stock
icon pick 0x08dc1494..0x08dc14b2 run with the real getter on the interpreter for icon words 0..255 and -1, lines 0 and 1,
title greyed (0x0ba39a60 bit 3) or not: type 1 -> the result of type 53, every other type the stock result; fh_ttl alone: r4
53 only for 1 (not 0x101 / 0x35 / -1 / 0x10001), r5..r14 kept, no write, stack balanced. Mutation checks: the unhooked
bytes, the word -> fh_ttl + 2, cmp #2, mov #52, every type mapped, r5 clobbered, jump + 2, the getter changed, the entry-base
word changed. verify_static allows and requires the pool word.

## Not ported / limits

- **Japanese, Chinese, Korean UI:** the 700's fonts. The MK2's CJK fonts are 5.4 MB raw (3.5 MB compressed): there is no room
  in the 8 MB flash (the Combined FLAC build's app compresses to 7.46 MB) or in RAM (about 37 KB free below the LINK buffer).
- **Removing the 700's fonts to free space: not worth it, and not safe.** Compressed flash saved: Latin fonts 0..4 7 KB,
  half-width 1 KB, SJIS 274 KB, KSC 30 KB, GB 8+9 1323 KB. Who uses them:
  - the Latin ones: the Chinese / Korean UI (ASCII) and `FUN_08dc6046`;
  - the CJK ones: the Japanese / Chinese / Korean UI, and kana / kanji / Hangul / hanzi in track titles in every language.
  - Even all of them together (1.6 MB) would not make room for the MK2's CJK fonts.

  The brackets do not depend on them: they come from the MK2's Korean font 3 glyphs. Every other CJK character and symbol in
  a Latin-language string comes from the 700's CJK fonts.
- **`FUN_08dc6046`** is the firmware-update progress screen ("MAIN", "PANEL", "VerX.XX -> VerX.XX", percentages). It fetches
  font handle 0 directly (`mov #0,r4` at 0x08dc62ae and 0x08dc6952) and sets its own anti-alias byte (+0x5a) to 0, so it
  keeps the 700's font. It is left untouched on purpose.
- **Flash and RAM:** the stage adds 94 KB of RAM; with it and the Shortcut Screen, the Combined variants fit below Colored
  Waveforms' RGB buffer (`../../XDJ700 Shortcut Screen + Matching/docs/findings.md` section 10).

## Verification

- **`src/verify_font.py`** on the SH-4 interpreter: every patched word; the glyph and metrics handlers for each charset; the
  brackets (KS a1bc / a1bd and 0xfffa / 0xfffb) and stars; the hand-off of every other GB / KS code to the 700's handlers and
  the widening to 2 bits; the getter; the writer per level (the MK2 table's colour for white, black, red and green text on dark
  and light backgrounds, the blend for other colours); the clip wrapper; and the bar, panel, marquee and icon checks above.
- **Beside a stock MK2, on the browse list:**
  - every text pixel in the same place;
  - the MK2's exact colours (white text on the dark rows (255,255,255) / (197,198,197) / (131,133,131), black text on the
    light panel (0,0,0) / (90,89,90) / (180,182,189)); the rest are the 700's own row graphics;
  - "Not Loaded." has the same anti-aliased pixel set as the MK2's.
- **Other screens:** the artist list scrolled to its end (no stale descender pixels); UTILITY; font sets 0 / 6 / 1 forced at
  runtime, with English and Russian in the MK2 face and Japanese in the 700's.

## Debugging recipe

QEMU `-gdb tcp::PORT` with a small RSP client (hardware breakpoints `Z1`), plus a panel key press to make the GUI redraw.
Breaking on the glyph dispatcher (700 0x08c28e24, MK2 0x09356788) gave the render routine. Breaking on the getter (700
0x08c2f68c, MK2 0x0935cec6) gave its arguments.
