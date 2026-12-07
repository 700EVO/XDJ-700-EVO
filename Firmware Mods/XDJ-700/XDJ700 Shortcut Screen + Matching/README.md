# XDJ700 Shortcut Screen + Matching

The XDJ-1000MK2's SHORTCUT screen on the XDJ-700 v1.15, as its own screen mode, the way the MK2 does it. The 700 lacks
the MK2's dedicated switch, so:

- a **long press of the REKORDBOX source button** opens it; the button says so with a "- SHORTCUT" secondary label, the
  way BROWSE says "- SEARCH";
- **BACK** returns to the screen it was opened from: main, browse, perform, UTILITY, ...;
- any other screen key (BROWSE, TAG LIST, MENU, PERFORM, ...) switches to that screen as usual.

A short REKORDBOX press still selects the source; it takes effect on release, and the button shows its pressed look
then, not while held. A long press only opens the screen: the button never looks pressed, its source does not change,
and nothing happens at its release or after BACK. Build label: `-shortcut`.

The project also adds the MK2's **MATCHING** browse category to the 700 (`src/matching.py`).

## The screen

Three columns, as on the MK2:

- **Left:** quick settings: PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE (the stock MK2's column).
- **Middle (media panel):** the media name, MY SETTINGS LOAD / SAVE, PLAYHEAD and WAVEFORM COLOR.
  - PLAYHEAD (CENTER | LEFT, styled as the MK2's HOT CUE / BEAT JUMP toggle, in the MK2's caption font) sits right of
    MY SETTINGS SAVE, where the CDJ-3000 keeps its WAVEFORM CURRENT POSITION (`docs/findings.md` section 15).
  - WAVEFORM COLOR is MONO | RGB | 3BAND. MONO is the MK2's BLUE button with the caption MONO. The 3BAND button and its
    bar come from the "Ruby" MK2 firmware; its caption is set in the MK2's caption font.
- **Right:** four buttons, TRACK / PLAYLIST / SEARCH / MATCHING, that jump into Browse, as on the MK2.

The tiles drive settings owned by the Tweaks, Colored Waveforms and Beat Jump projects. The screen is only complete in
the Combined build, where this project is the last stage (stage 17, after Tweaks stage 15).

## What each tile does

- **PHASE METER, HOT CUE AUTO LOAD, QUANTIZE BEAT VALUE, PLAYHEAD:** switch the Tweaks stages' own settings, flash
  record included. On the stock app, without Tweaks, each keeps a word of its own: it shows and switches, but nothing
  reads it. The build finds the Tweaks variables and setters by their code. The Combined build also passes their
  addresses from the Tweaks stages' symbols (`SC_TW_PMS`, `SC_TW_AUTOLD`, `SC_TW_QV`, `SC_TW_WS`, `SC_TW_WP_SET`), and the
  build fails when its own search finds anything else or nothing.
- **WAVEFORM COLOR:** BLUE / RGB through the stock setting. 3BAND needs Colored Waveforms: on the stock app a 3BAND tap
  comes back as BLUE. The Combined build passes Colored Waveforms' `wc_set` as `SC_CW_WC_SET`, and the build fails when its
  own search disagrees. A LINK player's media is written through the MY SETTINGS engine's peer path (`SC_DS_WRITE`).
- **MY SETTINGS LOAD / SAVE:** the stock MENU popup's own load / save of the USB stick's MY SETTINGS, with its
  messages ("Your settings were loaded to PLAYER.", "Your settings have been saved to USB/SD."). LOAD is greyed out
  while the firmware refuses it: no MY SETTINGS on the stick, or a track playing. SAVE is greyed out without a stick.
- **SEARCH:** opens Browse in its search screen, as holding BROWSE does.
- **TRACK / PLAYLIST / MATCHING:** open Browse in that category, as the MK2's tiles do: 【TRACK】 (every track),
  【PLAYLIST】 (the playlist tree), 【MATCHING】 (the players). Without a stick a tap does nothing.
- **Greying** follows the MK2 / CDJ-3000 rules for the media panel and the browse jumps (knobs `GREY_MK2`,
  default 1, and `GREY_MK2_CATS`, default 1; `docs/findings.md` section 14). The page context (which player and slot the
  tiles act on) is picked at every entry as the MK2 picks it. The browse category mask of the media (what the stick or
  a LINK player offers) is the MK2's, so a medium without PLAYLIST greys that tile.
- **The media name:** "USB" while the stick is ready, "Not Loaded." otherwise, as the MK2. Line 2 (node 0x34) is the
  stick's name, from the 700's own media table; empty without a stick.
- **The media badge:** this player's own number, 1..4, as on the MK2: the LINK number while linked, otherwise
  UTILITY PLAYER No., and with AUTO the last LINK number. It is set only when the number changes.
- **The texts** are in the 700's own system font. With Tweaks stage 7 that is the MK2's font, with its edge greys.

## MATCHING

- The root row [MATCHING] (after [SEARCH], where the MK2 has it) previews the players.
- 【MATCHING】 lists "PLAYER n" (the player badge) for each player on the link, this one included, previewing the tracks
  matched to its loaded track.
- Entering PLAYER n gives those tracks, titled "[n] <its track>" (or "Not Loaded."). Entering a track loads it. The
  list follows the deck: with the matched track loaded, it offers the first one back.
- A player's track only counts when it comes from the media being browsed, as on the MK2. The data is the stick's
  rekordbox "Recommend Like" table (`exportExt.pdb`), which the 700's own database server already answers (request
  0x1017).
- With linked decks each deck lists every player. A deck browsing another deck's USB over LINK gets that deck's matches
  from its server and loads them over LINK.
- PLAYER n without matches (nothing loaded, another media's track, or no Recommend Like row): the preview stays blank,
  as on the stock MK2; the 700's "EMPTY" is not drawn there (every other EMPTY stays).

## Known differences from the MK2

- **TRACK tile pressed look:** the stock MK2 shows the pressed TRACK tile for about 250 ms (its jump latency) before the
  list appears, while the finger is still down. The port most likely never shows it, because `la_search` posts SETMODE 2
  before the tiles are drawn (`docs/findings.md` section 6).
- **A first browse jump after boot** (TRACK tile as the first browse action) opens the stock two-column list: `lbuild`
  sets the database list state before the reply, as the MK2's handler does (`docs/findings.md` section 13).

## Layout

- `src/build_shortcut.py`: the panel, the image lookup, the open / close code, touch and the tiles, the page context
  and greying code, the browse jumps' category request (TRACK / PLAYLIST / MATCHING).
- `src/matching.py`: MATCHING in the 700's browse task: the root list's category mask, the category's fetch, count,
  rows, preview and load, the 0x1017 request (called by `build_shortcut.py`).
- `src/img_lz.py`: the image compression (LZ77 on 16-bit pixels) the lookup unpacks. Shim of `../lib/xdjtools`.
- `src/wf_art.py`: the WAVEFORM COLOR buttons MONO | RGB | 3BAND, composed from the MK2's and the Ruby MK2's art.
- `src/ph_art.py`: the PLAYHEAD label and button, composed from the MK2's label glyphs and its WAVEFORM COLOR buttons.
- `src/st_art.py`: the third PHASE METER tile (STACKED / WAVEFORM), composed from the MK2's PHASE METER art.
- `src/mk2_font.py`: the MK2's 11-px caption font, cut from its button images: the captions the screen adds (3BAND,
  MONO, CENTER, LEFT, WAVEFORM).
- `src/rb_art.py`: the rekordbox source button's 4 images with a "- SHORTCUT" secondary label, in the 700's own
  secondary-label glyphs.
- `src/sh4asm.py`, `src/sh4emu.py`, `src/verify_upd.py`, `tools/pack_upd.py`: shims that run the one shared copy in
  `../lib/xdjtools` (same command line). A tool change goes into `lib/xdjtools`.
- `data/ruby_3band.bin`: the Ruby MK2's 3BAND button art.
- `docs/findings.md`: the MK2 screen, the tile owners, the GUI tree and its limits, the screen modes and the screen
  manager, the emulator recipe, MATCHING, greying, PLAYHEAD.

Verifiers (all run by `make.sh`, on the SH-4 emulator or against the MK2 image):

- `src/verify_panel.py`: runs the firmware's GUI loader: stock objects, the panel, its nodes, the art, the lookup, and
  an offline render, drawn the 700's way, against the MK2 panel.
- `src/verify_mode.py`: the firmware's own key handling, mode check, display-mode mapping and screen manager against
  the shortcut screen mode, compared with stock: every path of the REKORDBOX / -SHORTCUT key with the button's look
  (short / long press, the threshold, BACK, other keys, other screen modes, a lost release, the long-pressing finger and
  any other finger already down when the screen takes the touch).
- `src/verify_touch.py`: the touch hook and the screen's refresh (tile states; the WAVEFORM COLOR, PLAYHEAD, quick
  settings and launcher actions; the media name); the category request (`jreq`, `kconv` / `lbuild`).
- `src/verify_ctx.py`: the page context picked as the MK2 does (the rule by the mode left, the loaded track / the browse
  source against the MK2's own `FUN_092ba8c4`, the entry / re-entry / UPDATE_LIST picks).
- `src/verify_catmask.py`: the browse category mask: the reader against the MK2's own `FUN_0951a034`, the record-call
  stubs, the LINK root-menu walk against a DB-client model and the MK2's own `FUN_092a7344`.
- `src/verify_matching.py`: MATCHING's code against stubbed firmware calls (every hook, the PLAYER rows, the count and
  title, the load, the preview), and the patches against the stock app.

## Build

    ./make.sh

Inputs, under the repository root: `firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin` (the stock app),
`firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin` (the MK2 app), `firmware/extracted/ruby_3band_app.bin`
(the Ruby MK2 app, for the 3BAND art) and `firmware/XDJ700.UPD` (the original UPD). The script builds `build/shortcut.bin`,
runs the six verifiers, packs `build/XDJ700M.UPD` (main app only, no panel section) and verifies it.

When the Tweaks project's `build/xdj700_app_tweaks.bin` exists (run the Tweaks `make.sh` first), it builds and verifies
the same stage on that app too, into `build/tweaks/`: the quick settings and PLAYHEAD then drive the Tweaks settings, and
the texts use the MK2 font (Tweaks stage 7).

`tools/chain_test.sh` runs after the Combined build (full variant): it builds this stage on the Combined build's own
stage 16 (`../XDJ700 Combined/build/stages/s16_mysettings.bin`, or `CHAIN_STAGES`) with the Tweaks addresses from those
stages' symbols, runs the verifiers on it, and compares the result with the Combined build's stage 17. Output:
`build/chain/s17_shortcut.bin` (or `CHAIN_OUT`).

Build knobs (environment): `GREY_MK2`, `GREY_MK2_CATS`, `SC_PH_PLACE` (default `media`), `TW_PM_STACKED` (default 1;
0 leaves out the third PHASE METER tile), and the addresses the Combined build passes (`SC_TW_*`, `SC_CW_WC_SET`,
`SC_DS_WRITE`). Standalone builds use the defaults.

## RAM and the Combined build

The stage image ends below the RGB buffer (0x09300000 in the Combined build); the images are stored compressed and
unpacked on demand into one shared buffer. The 2D engine reads that buffer by DMA, so the unpacker writes it back from
the copy-back cache (`ocbp` + `synco`) (`docs/findings.md` sections 4 and 10). The page context and greying code sits in
its own blocks after the image (`CTXBLK`, `CAT`).
