# XDJ700 Filter: the XDJ-1000MK2's TRACK FILTER on the XDJ-700 v1.15

The mod ports the MK2's TRACK FILTER to the 700:

| On the MK2 | On the 700 (this project) |
| --- | --- |
| Short press of the TRACK FILTER / -EDIT key: filter on / off in a track list ([TRACK], a playlist, an album's tracks, ...) on the browse screen. Elsewhere it does nothing. | **Tap the FILTER key** (new, in the top bar after MENU): the same. |
| Long press of that key ("-EDIT"): the TRACK FILTER edit screen. | **Long press the FILTER key.** |
| The list header shows a funnel and the track count. | The same funnel and count ("[   n]", "[>999]" from 1000 tracks). |
| No sign that the key lights. | The FILTER key lights **green** only while the filtered track list is on the browse screen (the funnel's own condition). `FILTER_KEY_LIT=never` builds it without any green. |

The project stands on its own: it builds on the stock app and needs no other project. In the Combined build it can go
after any stage. Reverse-engineering facts, addresses and the MK2 behaviour it copies are in `docs/findings.md`.

## How to use it

1. **Tap FILTER** in a track list on the browse screen. The list is filtered at once (funnel, count, green key). Tap
   again: off.
   * It works in every list the MK2 filters: [TRACK], a playlist, an album's / a key's / a BPM's tracks, HISTORY, a
     list reached from the search results. It does nothing in the root menu, artists, albums, a playlist folder, the
     search results, FOLDER and MATCHING, nor on the playback screen, in TAG LIST or INFO.
   * In another source's list (LINK while USB is filtered) a tap filters that list and, once that player accepted, turns
     the first one off. The 700 keeps one filter record; the MK2 can keep both on.
   * The filter ends when you leave the list: BACK, the search (BROWSE held), this source's own button again, a jump
     from the track INFO (genre, BPM, ...). It stays on through the TRACK FILTER screen, loading a track, the
     playback screen, BROWSE, TAG LIST, and LINK and back.
2. **Hold FILTER**: the TRACK FILTER screen, as the MK2's.
   * **BPM KEY page:** tick BPM / KEY / RATING / COLOR and tap a value. BPM or ±% opens the numeric keypad (BPM 40..500,
     taken as typed, the 4th digit replaces the last, backspace; ±% 0..6; CLOSE). KEY opens the key strip (24 keys,
     MINOR / MAJOR, CLOSE). Tap or drag along the stars (left of the first star: none). Tap colours: each is on or
     off, several at once. While a BPM or ±% keypad is open the rotary also turns that value; this is an addition, the
     stock NXS2 and MK2 do not do it. Otherwise the rotary and its push do nothing here.
   * **MASTER PLAYER** (tap: on / off, lit orange): BPM and KEY take the master deck's BPM (with its pitch, as a whole
     BPM) and its track's key when it is turned on, when the screen opens and when the filter is turned on.
   * **-RESET** (held): every condition off, the values back to 130 ±6 %, key C, no stars, no colour.
   * **MY TAG page:** the stick's My Tag columns as tabs (the open column's tab toggles its tick, another tab opens that
     column; its tags count only when ticked) and the open column's tags (tap: on / off; the rotary scrolls past 6).
     **CRITERIA AND / OR** sets how the open column's tags combine. **(i)** lists every column's tags in grey and the
     ones that are on in a ticked column in white. **-RESET** (held) there: every column off (AND), every tag off.
     Tags show only for tracks tagged in rekordbox.
   * Every tile acts at the touch-down and is never drawn pressed (as on the NXS2 and MK2). The shown page's own tab
     and -RESET show pressed while held.
   * Changes go to the player's database server at once. While the filter is on, the count follows.
3. **BACK** (from any of its pages) returns to where you were. The conditions stay in the server (USB only), so the
   next tap filters the same way.

## Files

| File | What |
| --- | --- |
| `src/build_filter.py` | Stage A, the core: the FILTER key, the filter on / off in the server, the list redraw, the header funnel and count, loading from a filtered list, the filter's server record, the INFO-jump and play-track hooks. |
| `src/nav_art.py` | The top bar's art (BROWSE / TAG LIST / INFO / MENU narrowed to 118, FILTER 64 with the group's rounded end, PERFORM stock). A shim of `../lib/xdjtools`. |
| `src/build_screen.py` | Stage B, the TRACK FILTER screens: BPM KEY page (UI mode 11, display mode 25), MY TAG page (UI mode 12, display mode 26), its info view (UI mode 13, display mode 27), the MK2's panels and images, touch, the key strip and keypad, MASTER PLAYER, the conditions to and from the server. |
| `src/verify_tap.py` | The FILTER key's logic on the SH-4 interpreter: the lists it filters, on / off, the key following the server. |
| `src/verify_info.py` | The info view, MY TAG reads and the rotary on the interpreter. |
| `src/verify_touch.py` | The touch model, key strip, keypad, reachable button states and the info area under the strip. |
| `src/verify_strips.py` | The MY TAG page's and info view's frames cut into strips: panels against the MK2's, node indices, pixels, the lookup, the GUI loader's objects, a render against the whole frames. |
| `src/sh4asm.py`, `src/sh4emu.py`, `src/img_lz.py`, `src/verify_upd.py`, `tools/pack_upd.py` | Shims of the one shared copy in `../lib/xdjtools` (same command line). A tool change goes there. |
| `docs/findings.md` | The MK2's key and screens, the 700's server, the request sequences, the screens on the 700, MASTER PLAYER, MY TAG, the key per action, the touch model and the rotary. |

## Build

    ./make.sh

Inputs, under the repository root: `firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin` (the stock app),
`firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin` (the MK2 app) and `firmware/XDJ700.UPD` (the
original UPD).

`make.sh` runs these steps:

1. `build_filter.py` (stage A) writes `build/stages/a_core.bin` and its symbols (`a_core.bin.syms.json`).
2. `build_screen.py` (stage B) writes `build/filter.bin` and `filter.bin.syms.json`.
3. `pack_upd.py` packs `build/XDJ700M.UPD` (main app only, no panel section), and `verify_upd.py` checks it.
4. `verify_tap`, `verify_info`, `verify_touch` and `verify_strips` run on the result.

Build knobs (environment):

* `FILTER_PERFORM`: `stock` (default) keeps PERFORM completely original and shrinks only BROWSE / TAG LIST / INFO /
  MENU to 118 px each. `narrow` narrows PERFORM to 115 px with an indicator strip and makes the other four 126 px.
* `FILTER_KEY_LIT`: `list` (default, green while the funnel shows) or `never`.
* `FILTER_RAM_END`: the end of the area the appended data must stay below (default 0x09400000; the Combined build
  passes 0x09300000).
* `FILTER_TEST=1`: also builds `build/test/filter_testopen.bin` (stage B with `FILTER_TEST_OPEN=1`: writing 1 to
  VARS+8 over gdb opens the screen at the UI task's next message).

## Where things are

* **Stage A** hooks the browse task's message switch (`FUN_08b90d64`) for request kind 0x71c, the list screen's enter
  function (header funnel and count), the UI task's INFO jump and UPDATE_PLAY_TRACK cases, the load handler
  (`fl_load` at 0x08b84dee) and the "is a track list" test (`fu_tlist`). The FILTER key is key slot 3, the DISC key the
  700 lacks (raw key +0x67 bit 4). `ft_where` is the MK2's rule for which lists filter, and `ft_src` compares the
  filter's recorded server (source, conn, slot) with the list shown. Variables are in the `VARS` block.
* **Stage B** adds the MK2's BPM KEY, MY TAG and info panels to the 700's screen stack, with images in the extended image
  lookup (compressed, one shared 136 KB unpack buffer; the two big frames are cut into strips under `SPLIT_MAX`
  0x28000, `docs/findings.md` section 23). `KV` holds the touch / keypad state, `TVARS` the touch tile state, `MT` the
  MY TAG working copy (0x380 bytes) and `MTV` its shown copy. The code area is `AREA_END` = `AREA` + 0xb000.
* **Server requests:** 0x3007 (filter on / off), 0x3107 (read the conditions), 0x3207 (a condition), 0x3307 (a column's
  tick or criteria), 0x3407 (a tag). The 700's database engine already answers all of them.
* **KEY numbers** follow the firmware's own key table (24 names at RAM 0x0e7100e0); `build_screen.py` asserts the order
  at build time.

## What is not done

* One check needs a real rekordbox stick: KEY = Am should return the tracks rekordbox lists as Am / 8A. That the server
  compares exactly this id is inferred, not traced.
* A few MK2 details are not ported or not traced: the per-source filter records (the MK2 can keep two servers on), the
  MK2's media gate for rekordbox, the key notation byte for KEY names 1A..12B. They are listed in `docs/findings.md`
  section 20.
