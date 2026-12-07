# XDJ-1000MK2 (1.45) SHORTCUT page — where it lives in the firmware (reference for the XDJ-700 port)

Everything marked **[traced]** was observed by tracing the function entries while the stock MK2 firmware ran (writable
stick, real panel key and touch taps); **[static]** = read from the decompile only.
Addresses are MK2 app addresses (image base 0x08000000). The XDJ-700 SHORTCUT screen itself is in the project
`XDJ700 Shortcut Screen + Matching`; this document only records what the MK2 does.

## What the page is
Page id **10** of the touch UI. It replaces the browse area; layout (800x480): PHASE METER (TYPE 1/2), HOT CUE AUTO LOAD
(ON / rekordbox SETTINGS / OFF), QUANTIZE BEAT VALUE (1/8 1/4 1/2 1), centre column "<n> USB" with MY SETTINGS LOAD/SAVE and
WAVEFORM COLOR (BLUE / RGB), right column TRACK / PLAYLIST / SEARCH / MATCHING.
USB-related controls are greyed out while no stick is mounted (see "Enable / grey-out").

## How it is opened  [traced]
* Hardware SHORTCUT key = panel report byte **0x13, bit 0x10**.
* The key event reaches button-table entry **0x2f0** -> `FUN_0951e51c`: if the current page is 10 it goes back to the previous
  page, else it switches to page 10 (pressing the key again closes the page).

## Button table (the central structure)  [traced + static]
* RAM descriptor table `0x0da77708` (`PTR_DAT_0951ba90`), **65 entries x 0x10 bytes**; entry +8 = enabled flag, entry +0xc = handler.
  Filled at start-up by `FUN_0951b4fc` from the ROM pointer table `0x0951b77c..0x0951b87f` (65 words, entry k = ID k*0x10;
  the ID is also what the handler receives in r0).
* Dispatcher `FUN_0951b8ec(event)` (called from the event router `FUN_0954dc30`): walks all 65 entries and calls the handler of every
  entry whose +8 flag is non-zero  =>  **a button is "greyed out/disabled" simply by clearing its +8 flag**.

| control | ID | handler | what it does |
|---|---|---|---|
| SHORTCUT key (open/close page) | 0x2f0 | FUN_0951e51c | toggles page 10 |
| TRACK / PLAYLIST / SEARCH / MATCHING | 0x300 0x310 0x320 0x330 | FUN_0951e588 / e6ec / e660 / e778 (order not tapped) | browse-category jump (FUN_0951a034, FUN_0950fa8e) [static: identical callee sets] |
| PHASE METER TYPE 1 | 0x340 | FUN_0951e804 | [traced] |
| PHASE METER TYPE 2 | 0x350 | FUN_0951e88e | [traced] |
| HOT CUE AUTO LOAD ON | 0x360 | FUN_0951ebcc | [traced] |
| HOT CUE AUTO LOAD OFF | 0x370 | FUN_0951ec62 | [traced] |
| HOT CUE AUTO LOAD rekordbox SETTINGS | 0x380 | FUN_0951ecf8 | [traced] |
| QUANTIZE 1/8, 1/4, 1/2, 1 | 0x390 0x3a0 0x3b0 0x3c0 | FUN_0951e958 / e9ee / ea84 / eb1a | [traced] |
| MY SETTINGS LOAD | 0x3d0 | FUN_0951ed8e | -> `FUN_094f9e3a(player, slot, 0)` (events 2 then 1 to the settings task) [traced] |
| MY SETTINGS SAVE | 0x3e0 | FUN_0951eea0 | -> `FUN_094f9eae(player, slot, 0)` (events 0x20 then 0x10) [traced; a tap right after SAVE was ignored, possibly by a confirm overlay (not checked)] |
| WAVEFORM COLOR BLUE | 0x3f0 | FUN_0951ef92 | -> `FUN_094454f8(player, slot, 1, 0)` [traced] |
| WAVEFORM COLOR RGB | 0x400 | FUN_0951f0a8 | -> `FUN_094454f8(player, slot, 3, 0)` [traced] |

## WAVEFORM COLOR: what a tap does  [traced + static]
Handler (BLUE and RGB are twins, only the value differs): not-busy check -> `current page == 10` -> page context {valid, player, slot}
-> device-ready check `FUN_0944533c(player, slot)` == 1 -> **`FUN_094454f8(player, slot, 1|3)` at once** (no confirm dialog, no
"save on exit") -> clears the touch-feedback slots. `FUN_094454f8` writes byte 10 of the live per-player block, sets the device flag,
posts event 0x1000 to the settings task, which applies the value and **writes DEVSETTING.DAT to the stick** (`FUN_0956f782`).
Each tap calls the setter and then the writer within the same second; the stick gets a new DEVSETTING.DAT every time
(BLUE -> data byte 10 = 01, CRC 0xd016; RGB -> 03, CRC 0x0ba6); the overview changes colour immediately. The UI passes the real player
number (r4 = 1); the 700 routine maps "own player" to 0 internally, so passing 0 is equivalent.
The MK2's writer produces the same file layout as the 700's (0x8c bytes; header strings "PIONEER DJ / XDJ-1000MK2 / 1.45", space padded).

## Enable / grey-out  [traced + static]
* Dispatcher skips entries with +8 == 0. A per-frame updater around `0x0954ebf0..0x0954ecf8` (inside the event router area) calls
  `FUN_0944533c` (device ready, returns 1 with a stick) and then `FUN_0951a034` four times (enable flags of the right-hand
  TRACK/PLAYLIST/SEARCH/MATCHING buttons).
* The settings handlers re-check `FUN_0944533c(player, slot)` themselves, so a tap without a stick does nothing.
* 700 equivalent of the check: `FUN_08cfaa94` (called by `FUN_08cfac26`): table state word == 2 (device mounted) and block valid flag.

## Strings / data  [static]
* `0x080933a4` MY SETTINGS, `0x080933be` LOAD, `0x080933cc` SAVE; `0x0809357a`/`0x0809359a` WAVEFORM COLOR, `0x080935ba` BLUE, `0x080935c4` RGB
  — this text table belongs to the MENU *popup* family (also LIST MENU, SORT, GRID ADJUST, BACKGROUND COLOR, MIDI CONTROL...). The code that
  loads these labels (`FUN_092b3de8` at 0x092b4478, `FUN_092b59f8` at 0x092b5ad4) does not run while page 10 is shown, so the page-10 draw code
  is somewhere else (not located).
* `0x080f6da0` QUANTIZE BEAT VALUE, `0x080f6dc8` HOT CUE AUTO LOAD are the Utility-menu labels (data refs 0x095f5634 / 0x095f5670).
* The Utility menu of the MK2 has no WAVEFORM COLOR row.

## Still to find for a port
1. The page-10 draw code (labels, grey look, phase-meter icons, the rekordbox cube icon, BLUE/RGB swatch bitmaps) and the page switch
   function behind FUN_0951e51c (page ids, the previous-page variable).
2. What the PHASE METER / HOT CUE AUTO LOAD / QUANTIZE handlers store (they are not DEVSETTING byte 10; MYSETTING.DAT / player state).
3. The 700 twins of `FUN_094f9e3a` / `FUN_094f9eae` (MY SETTINGS LOAD/SAVE posters): none found in the 700 image; the 700 settings
   task does have LINK-request paths (events 0x100/0x4/0x200/0x40, `FUN_08cf8924` etc.).
4. The 700 side already has: `FUN_08cfac26` (waveform-colour setter, verified end to end), `FUN_08cfaa94` (validity), the settings task and the
   unmodified DEVSETTING reader/writer (`FUN_08de585e` / `FUN_08de5a4e`).
