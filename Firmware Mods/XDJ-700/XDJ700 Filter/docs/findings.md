# XDJ700 Filter — findings

Addresses: XDJ-700 v1.15 and XDJ-1000MK2 app images at 0x08000000 (`firmware/extracted/*/MAIN_app_0xA8000000.bin`).
MK2 data: ROM 0x095c0c84..0x0960f24c → RAM 0x13b96e0c. 700 data: ROM 0x08e36fcc..0x08e7c0f8 → RAM 0x0e709f28.

## 1. The MK2's button and keys

* **Panel bit.** TRACK FILTER is panel message byte 0x13 bit 0x20, next to the source buttons (rekordbox 0x01, LINK 0x02,
  USB 0x04, SD 0x08, DISC 0x10). The emulator drives it with `panel_key.send(0x13, 0x20, ms)`.
  * The decoder `0x0949ccd6` tests byte 19 bit 0x20 and stores it through the setter `0x095423f6` into the key-state
    struct 0x0e325068 (+0x38, per player stride 0x2cc).
  * The translator `0x0949d528` hands each getter's value to the key state machine `FUN_0951b6f0(slot, pressed)`
    (65 slots, 16 bytes each at 0x0da77708; the 700 has 12 at 0x0ba39730). FILTER = slot 14, getter `0x09542d26`.
* **Key handlers** (the table filled by `FUN_0951b4fc`, log tags `@Ui_BrowseKey> KEYCMD ...`):

  | Slot | Handler | Tag |
  | --- | --- | --- |
  | 14 | `FUN_0951cd8a` | KEYCMD FILTER |
  | 15 | `FUN_0951cf3a` | KEYCMD FILTER BPM KEY |
  | 16 | `FUN_0951cfb6` | KEYCMD FILTER MY TAG |
  | 17 | `FUN_0951d05c` | KEYCMD FILTER MY TAG INFO |
  | 18 | `FUN_0951d118` | KEYCMD FILTER RESET |

  (handler slot = its offset in the table: `+0x0c + 16 * slot`.)
* **`FUN_0951cd8a` (FILTER).**
  * In UI state 8 or 9 (the TRACK FILTER screen's two pages) any press closes the screen (`FUN_0951ce90`).
  * In a browse list (state 2), a short press toggles the filter (`FUN_0951cea0`) when the list allows it, else a
    message (`FUN_0951ce98(0xa0, 5000)`: "TRACK FILTER is unavailable ...").
  * A long press (key stage > 1) opens the screen: `FUN_0951d0e4(8)` (state 8, the BPM KEY page).
  * The other handlers switch the pages (8 ↔ 9 via `FUN_0951d0e4`), show the My Tag info, and reset (long press).

## 2. The MK2's layers (log tags)

* **Browse task** (`@Ui_Browse> BROWSE_CMD ...`): FILTER_CHANGE_APPLY, FILTER_CATEGORY_STATE_CHANGE, FILTER_PARAM_EDIT_START,
  FILTER_INPUT_CHAR_ENTER / _CHANGE, FILTER_RATING_VALUE_CHANGE / _ENTER, FILTER_COLOR_SETTING_CHANGE,
  FILTER_MASTER_FOLLOW_CHANGE, FILTER_MYTAG_TAB_SWITCH / _TAB_STATE_CHANGE / _CRITERIA_CHANGE / _INFO_SHOW / _ITEM_ONOFF,
  UI_BROWSE_FILTER_SETTING_RESET, SCROLL_FILTER.
* **Display** (`@Ui_Browse> DISPCMD FILTER ...`): the same set as display commands.
* **Database client** (strings at 0x08092090..0x08092c74): `dbcl_SetFilterOnOff` (`FUN_09296696`: request **0x3007**,
  +0x18 = on), `dbcl_AddFilterMyTagItem`, `SendListNumFilterApplyResult`, `SendFilterSettingData_Property`,
  `SendFilterSettingData_MyTag`. The MK2's client builds 0x3207 / 0x3307 / 0x3407 at 0x09296804 / 0x092968f2 /
  0x092969dc.

## 2b. The command path (MK2)

* **Short press.** `FUN_0951cd8a` → `FUN_095108ec`: it writes display command **0x20** (FILTER_CHANGE_APPLY) into the
  command slot 0x0da74218 and signals the UI task (`FUN_09539494(10, log)`). The 700 has the same mechanism: its
  slot is read by `FUN_08daaa98`, which turns each display command into a browse-task message 0x10xx (1 MODE_CHANGE →
  0x1002, 3 JUMP_SEARCH → 0x100a, 0x14 RATING_EDIT → 0x1011, …; send function `*(0x08daae5c)`).
* **The MK2's display commands** (their posters write the slot; found by decompiling all 67 loads of 0x0da74218):

  | Command | Name | Command | Name |
  | --- | --- | --- | --- |
  | 0x20 | FILTER_CHANGE_APPLY | 0x28 | FILTER_MASTER_FOLLOW_CHANGE |
  | 0x21 | FILTER_CATEGORY_STATE_CHANGE (poster sets it computed) | 0x29, 0x2a | FILTER_MYTAG_TAB_SWITCH / TAB_STATE |
  | 0x22 | FILTER_PARAM_EDIT_START | 0x2b, 0x2c | FILTER_MYTAG_CRITERIA / INFO_SHOW |
  | 0x23, 0x24 | FILTER_INPUT_CHAR_CHANGE / _ENTER | 0x2d | FILTER_MYTAG_ITEM_ONOFF (computed) |
  | 0x25, 0x26 | FILTER_RATING_VALUE_CHANGE / _ENTER | 0x2e | SCROLL_FILTER |
  | 0x27 | FILTER_COLOR_SETTING_CHANGE (computed) | 0x2f | UI_BROWSE_FILTER_SETTING_RESET |

  Commands 1..0x1f are the ones the 700 has too (1 MODE_CHANGE, 2 DEVICE_CHANGE, 3 GO_SEARCH, 0x16..0x19 rating, …);
  0x30..0x33 are others.
* **UI states.** `FUN_0951959e` returns the browse UI state, `FUN_0950f8b4(state)` sets it (poster of command 1,
  MODE_CHANGE). 2 = a browse list, **8 / 9 = the TRACK FILTER pages** (BPM KEY / MY TAG), 10 = the shortcut screen.
* **The MK2's display-command dispatcher** is `FUN_0950ee76` (the 700's `FUN_08daaa98`). Its filter cases post
  browse-task messages through `FUN_09511a38` (700: `FUN_08dac19c`; a 0x70-byte block, kind 0x32c9 at +8, id at +0x24,
  arguments at +0x28.., to the mailbox in 0x0a8bcdb8 on the 700):

  | Command | Message | Arguments |
  | --- | --- | --- |
  | 0x20 FILTER_CHANGE_APPLY | 0x101b | – |
  | 0x21 CATEGORY_STATE_CHANGE | 0x101c | category, on / off |
  | 0x22 PARAM_EDIT_START | 0x101d | type |
  | 0x23 / 0x24 INPUT_CHAR_CHANGE / ENTER | 0x101e / 0x101f | cursor / – |
  | 0x25 / 0x26 RATING_CHANGE / ENTER | 0x1020 / 0x1021 | value / – |
  | 0x27 COLOR_CHANGE | 0x1022 | colour, on / off |
  | 0x28 MASTER_FOLLOW_CHANGE | 0x1023 | on / off |
  | 0x29 / 0x2a MYTAG_TAB_SWITCH / STATE | 0x1024 / 0x1025 | kind / on / off |
  | 0x2b / 0x2c MYTAG_CRITERIA / SHOW_INFO | 0x1026 / 0x1027 | criteria / on / off |
  | 0x2d MYTAG_ITEM_ON | 0x1028 | position, on / off |
  | 0x2e MYTAG_ITEM_SCROLL | 0x1029 | initial |
  | 0x2f RESET_FILTER | 0x102a | – |

  The shared commands are renumbered between the players (the 700's messages run 0x1001..0x1015, the MK2's up to
  0x102b), so the port adds its own message ids on the 700.
* The receiver of these messages is the UI task loop (700 `FUN_08dcf5c0`); the MK2's handlers for 0x101b..0x102a do the
  filter state and the `dbcl_*` calls, the count reply and the list header.

## 3. The 700 already has the server side

* The server's group dispatcher (700 `FUN_08bc2624`, MK2 `FUN_092f0f44`) and its 0x1xxx handler (700 `FUN_08bc77fa`,
  MK2 `FUN_092f612e`) decompile to the same code. Requests go by `type >> 12`.
* The 0x3xxx handler (700 `FUN_08bc9f76`, MK2 `FUN_092f88b6`) has the same cases 0..8. Case 7 on the 700 is
  `FUN_08bcb42c`, which answers **0x3007** (filter on / off), **0x3107**, **0x3207**, **0x3307** and **0x3407**.
  So the 700's database engine supports the filter. Only the client side (database calls, browse task, screens, key)
  is missing in the stock app.
* The 700 has none of the MK2's filter strings (UTF-16 "TRACK FILTER", the messages, the log tags) except the generic
  `FilterFileWrite_TASK`, which both have.

## 4. MK2 behaviour (seen in its emulator)

* Track list → short press (funnel + "[ 15]" in the header) → long press (the TRACK FILTER screen) → short press (back
  to the list).
* BPM KEY page, MY TAG page (Genre / Components / Situation / Untitled Column, CRITERIA AND / OR), BPM ticked → [ 9],
  + KEY → [ 1], MASTER PLAYER, the list with 1 track.

## 5. The 700's own server filters (emulator probe)

An experimental probe build hooked the browse task's message switch `FUN_08b90d64` and,
on a trigger word written over gdb, sends the MK2's requests through the 700's own database client, built exactly like
the 700's simple requests (`FUN_08b77428`, request 0x2804):

```
F_READY(conn)                                   0x08b72312
obj = alloc(72); memset(obj, 0, 72)             0x08c5289c, 0x08e1d954
F_BUILD(block, obj, type, 1, [sp] = 0)          0x08b725f4   (block = *(ctx + 0x6970 + *(ctx+4)*4), conn = *block)
obj+0x18.. = args
F_SEND(conn, obj)                               0x08b72528   (0 = queued)
WaitDWORD(obj, 0x4000, &err)                    0x08b72edc   (= the MK2's FUN_09290928, same code)
```

* **The 700's request packer already knows every filter request** (`FUN_08ba3cb4` sets the argument types by request
  type): 0x3007 = 2 numbers, 0x3107 = 1, **0x3207 = 4 numbers + a blob** (6,6,6,6,3), 0x3307 / 0x3407 = 5 numbers. So
  nothing in the client's lower layers needs changing.
* Result, on a USB stick with [TRACK] = 15 tracks:
  * 0x3207 (prop 6 = BPM, 0, len 12, blob `01 06 0200 bc2f0000 d4350000` = on, BPM, 2 values, 122.20 .. 137.80) and
    0x3007 (on): both answered 0x4000, no error;
  * re-opening [TRACK] gives **9 tracks** (Club Lonely … Return 2 Acid), the MK2's count for BPM 130 ±6 %;
  * 0x3007 (off) and re-opening: the 15 again.
* The blob is the MK2's `FUN_0929ded8` byte for byte: flags (1 = on, 2 = master player), property, u16 value count,
  then little-endian u32 values (BPM × 100). The other conditions (MK2):

  | Condition | Sender | Property | Blob after flags/property/count |
  | --- | --- | --- | --- |
  | BPM | `FUN_0929ded8` | 6, count 2 | low, high = BPM × (100 ∓ %) / 100 (BPM × 100) |
  | KEY | `FUN_0929dff4` | 0xc (type 0x11), count 4 | key, and its 3 related keys (1..24 numbering) |
  | RATING | `FUN_0929e198` | 7 (type 0), count 2 | rating, 0 |
  | COLOR | `FUN_0929e27a` | 0xf (type 0x11), count 1 | colour |

* Server side (`FUN_08bcb42c` and below): the filter is kept for **slot 3 (USB) only** (`FUN_08b34cc0` / `FUN_08b34d5a`
  return −1 for any other slot), as one condition set (BPM +8, KEY +0x24, RATING +0x40, COLOR +0x5c of the state block)
  with five per-requester copies (0xe4 bytes each, player 0..4). 0x3107 (`FUN_08b3538e`) returns the stored conditions,
  so the client can read them back (the MK2 does: `FUN_0929d836` parses them into its 10-word settings struct).
* A list the server has already built is not rebuilt: scrolling after 0x3007 still shows the old rows. The list has to be
  requested again.

## 6. Turning the filter on in a list: the MK2's sequence and its 700 twins

MK2, short press of TRACK FILTER in a list:

1. UI: message 0x101b (FILTER_CHANGE_APPLY) → `FUN_095180e4` posts browse request **0x71c / 1** (on / off) through the
   generic poster `FUN_09518fc8(ui, kind, player, sub, args…)`.
2. Browse task: `FUN_0929c380` — when turning on it reads the conditions (0x3107) and, with MASTER PLAYER, re-sends BPM /
   KEY from the master; then `dbcl_SetFilterOnOff`; replies to the UI (kind 0x13c0, +0x78 = 0).
3. UI (`FUN_0954cab0`): in a list it posts **0x71b / 0x40** → browse task `FUN_0929d476`: requests the current list again
   (`FUN_092c1556(ctx, 0, 1, source)`, which returns the new count), keeps the selected track in view
   (`dbcl_GetOffsetCID`, request 0x3100), and replies with the count (+0x78 = 3).
4. UI: stores the count for the header ("[ 9]", +0x79c of its browse struct), then posts browse command **0x709 / 0x11**
   (`FUN_095181b0`: +0x72 = 0x11, +0x74 = 8, +0x76 = 0, +0x78 = 1) → the browse task's enter handler with +0x76 = 0 draws
   the current level again (`FUN_092c00d8`).

The 700 has all the pieces but the request kinds:

| MK2 | 700 |
| --- | --- |
| list request again `FUN_092c1556(ctx, a, b, source)` | **`FUN_08b95256`** (same code; → `FUN_08b9528a`, the list request) |
| enter handler, +0x76 = 0 path `FUN_092c00d8` | `FUN_08b93862` → `FUN_08b926ce` (same path) |
| browse command 0x11 (refresh) | none; command 3 (enter) with +0x76 = 0 reaches the same path |
| 0x709 poster `FUN_09518fc8` / enter poster | `FUN_08db083c(ui, cmd, +0x74, +0x76, [sp] +0x78, +0x7a, +0x7c)`; enter = `FUN_08db0128(ui, cursor, x)`, which also records the pending request (`FUN_08dac480(ui, 3, FUN_08db0dfa(), x)`) and bumps ui+0x10 |
| UI context | 0x0c0e7554 (the UI task's struct; the browse context is *(0x09815c08)) |
| browse request kinds 0x71b / 0x71c | not handled (the 700's switch handles 0x709..0x70d, 0x71a, …): free for the port |

The 700's UI sends its list commands as kind 0x709, +0x70 = 1, +0x72 = command: 1 = open a source, 2 = BACK, 3 = enter
(cursor at +0x78, +0x76 = 1), 0x0b = draw the list window at a cursor (+0x76 = 2). Replies come back to the UI task, which
matches them against its pending request.

**Seen in the emulator** (probe, in [TRACK] with the cursor on row 4): conditions + 0x3007 on, then `FUN_08b95256` in the
browse task (returned **9**), then the next UI command turned into command 3 with +0x76 = 0, +0x78 = 1: the list redraws
in place with the 9 tracks (no detour through the parent list), the cursor index kept.

## 7. The MK2's TRACK FILTER screens (GUI tree)

The MK2's root has three panels for it (rendered offline from the app image), all at 4,4 800x319 like the
SHORTCUT panel:

| Root record | Descriptor | Nodes | Page |
| --- | --- | --- | --- |
| 6 | 0x095c2b74 (class 0x09267158) | 145 | BPM KEY: BPM (value, ≦ ±%), KEY (RELATED KEY), RATING (stars), COLOR (8), MASTER PLAYER |
| 7 | 0x095c50b0 (class 0x0926748c) | 135 | MY TAG: 4 column tabs, 6 tag buttons, CRITERIA AND / OR |
| 8 | 0x095c5c0c (class 0x09267510) | 80 | MY TAG info: the 4 columns as lists |

The tabs BPM KEY / MY TAG, the info (i) and −RESET are on every page. Values (BPM, %, key name, stars, the header
"TRACK FILTER  USB@PLAYER1", funnel, "[ 9]") are text nodes filled at run time.

The browse list panel (700 root record 5, MK2 record 6 of that table) differs by **one node**: the MK2 adds a funnel
image (24x24, image 0xbe, at 547,3 in the header). The right-aligned header text node (2) is the 700's too; the MK2 writes
the count "[ 15]" into it while the filter is on.

## 8. What the MK2 sends, and when (request log)

A request-log build logged every database request of a stock MK2 (hook on its send `FUN_0928ff40`); the 700 probe
logs the 700's the same way (its send `FUN_08b72528`). MK2, USB stick, from the root (DMST 0x0001/0x0002 0301 = menu 1
main list / 2 preview, slot 3, track type 1):

| Step | Requests |
| --- | --- |
| cursor onto [TRACK] / enter it | 0x1004 (menu 2, the preview), 0x1004 (menu 1) |
| TRACK FILTER short press (on) | **0x3107** (read the conditions), **0x3007(1)**, 0x1004 (the list again), **0x3100**(selected id, 0, 1) (its new row), 0x1004 |
| long press (the edit screen) | 0x3107, 0x1004, 0x3100 |
| tick BPM | **0x3207**(6, 0, 12, blob), 0x3107, 0x1004, 0x3100 (the count "[ 9]" is that list's) |
| short press (back to the list) | 0x1004 |
| BACK to the root | **0x3007(0)**, 0x1004 (menu 2) |
| [PLAYLIST], [ARTIST], an artist | unfiltered, no funnel |
| [TRACK] again | 0x1004 — unfiltered, no funnel: the filter is off again |

So on the MK2 the filter lives in the list it was turned on in: a press there turns it on (with the conditions the
server keeps), leaving the list turns it off in the server too. The conditions stay in the server (0x3107 reads them
back), so the next press filters the same way. The funnel and the count show only then. (A press works in every track list, not only [TRACK]: section 13. This log
only shows the lists after leaving [TRACK], unpressed.)

The 700's server filters every list its builders make while the filter is on (the record matcher `FUN_08b357cc` is called
by `FUN_08c4061e`, `FUN_08c45f4e`, `FUN_08c4a0ec`, `FUN_08c4eff8`, `FUN_08ce2208`): with BPM on, request 0x1014 (the
[PLAYLIST] root) returned 0 rows. That is why the MK2 client switches it off on the way out — the port has to as well.

The 700 enters a list from its preview without a new request (0x1004 menu 2 only); the browse context marks [TRACK] with
list kind 4 (ctx+0x6a1e, the MK2's 0x6cfe), depth 2. Kind 4 is every track list (a playlist's, an album's tracks: depth
4); 0x63 the other lists (ARTIST, an artist's albums, PLAYLIST and its folders, the search list), 0xfffe the root menu.

## 9. The screen on the 700 (stage B)

* **The rotary in a new UI mode.** The rotary is not a UI message: the panel task sets the UI task's CURSOR_UPDATE
  event (flag bit 2) and the turns since then in **0x0ba397f0** (signed; clockwise = +, the emulator's `sendkey down`).
  The UI task loop `FUN_08dcf5c0` calls **`FUN_08db20da`** (literal 0x08dcf78c), which hands them to the browse UI's
  handler for its sub-mode 0..9 (`FUN_08db11da`) and clears them; any other mode drops them. Browse turns the cursor
  into DISPCMD_CURSOR_CHANGE → message 0x1009 to `FUN_08dcd52c` — which is why 0x1009 showed up in the UI-message log,
  and why hooking `FUN_08dcd52c` sees nothing in mode 11. The push is key slot 9 (KEYCMD_EncoderPush, `FUN_08db2a62`).
  Key table (12 × 16 B at 0x0ba39730): 0 REKORDBOX, 1 LINK, 2 USB, 3 DISC, 4 BROWSE, 5 TAG LIST, 6 INFO, 7 (TAG LIST
  log string, `FUN_08db259e`), 8 MENU, 9 the rotary's push, 10 BACK, 11 ADD TAG.
* **Key state machine** (`FUN_08db1f82(slot, pressed)`): a handler runs at a new press (stage 1, ticks 1), at each
  stage step (ticks past a threshold) and at the release (when the stage is not 0); ticks reset at the release. A key
  can lose its release: every stock key handler clears the stage of all 12 keys (`FUN_08db2096`), so do the UI
  events GO_TOP_DIRECTORY (always) and GO_PLAYMODE (when the UI mode is not 1 already), and a key with no stage gets
  no release: a "swallow until release" flag then stays set — cleared by the next press's first tick (ticks == 1).
  The key-table init `FUN_08db1f40` only stores the 12 handlers and clears no stage.
* **Text nodes keep the pointer** (SetText `FUN_08db58aa`): one shared number buffer showed the last number in every
  field. One buffer per node.
* **SetImage** is `FUN_08db580a(panel, node, id)` (as the Beat Jump project uses it; `FUN_08db5880` calls a node's
  vt+0x48, which SetText calls with 0xffff); it loads the image and calls `FUN_08d20b60(node, id)`, which keeps the id
  at **node+0x44** and flags the screen stack for a redraw. The browse list header's bar (list panel 0x1db, node 67)
  shows its colour that way: 0x3e1.. / 0x3ea.. / 0x329.. + colour 0..8.
* **0x3107 on the 700** answers 0x4004 as **(0, size in bytes, blob)** through `FUN_08b72b94` (outputs 1 = size,
  2 = the blob, ours to free with `FUN_08c54d72`) — not the MK2's (size, blob, count): with four conditions, 0x94 =
  0x24 + 0x2c + 0x24 + 0x20. Entries as in section 5 (LE size, BE fields); the parse walks the bytes.
* **The count** follows a 0x3207 only when the list is requested again (stage A's reload, `FUN_08b95256`).
* An empty filtered [TRACK] list shows the 700's empty preview panel (white, right half) and "[  0]".

## 10. The top bar and its FILTER key

* **The top bar** is the nav panel (root record 7, gi 0x254; panel at 4,4): image nodes 4 BROWSE (x 94), 5 TAG LIST
  (228), 6 INFO (362), 7 MENU (496), 3 PERFORM (638), 8 the PLAYER box, 0..2 the source buttons, 9 a fill; the node
  records are in the data section (0x08e37a6c.. for MENU's id field). The perform panel (root record 3) has its own
  PERFORM node at the same x (image 0x370) over it in perform mode.
* **States**: `FUN_08db86a8` (called by the screen manager's apply, every display cycle) sets the 8 buttons' images by
  their state words (0 normal, 1 lit, 2 pressed, 3 lit + pressed) from the table 0x08e6209c (in RAM 0x0e734ff8..):
  {lit, lit + pressed, normal, pressed} per button: MENU 0x36c.., INFO 0x368.., TAG LIST 0x374.., BROWSE 0x364..,
  PERFORM 0x370.. (0x370 / 0x371 = active, purple). SetImage = `FUN_08db580a`: the lookup, then the node's id at
  +0x44 and the screen stack flagged for a redraw — every cycle, so an image the lookup serves by state follows at once.
* **The art**: 55 rows; each row one 4-column dither pattern from column 1 (the indicator slot, rows 3..9, included);
  the group's outer edges (BROWSE left, MENU right: a light border, rounded corners) vs inner ones (a black column and a
  light border column); art 134 wide (PERFORM 140) in 136 / 144-wide images (their transparent right columns over the
  next button: a node earlier in the list is drawn in front).
* **Touch**: the stock regions 0..4 of the region table 0x080d5d38 ({x, y, w, h, handler}, 20 bytes) are the top bar
  (98 / 232 / 366 / 500 / 642, y 10, 134 × 55). They are tested first in every UI mode (`FUN_08dd03e8`). A region's
  handler sets its raw key bit while the touch is in it (BROWSE +0x67 bit 3, TAG LIST bit 2, INFO bit 1, MENU bit 0,
  PERFORM +0x66 bit 3) else holds the region dead (0x1d). The touch handler is reached through a jump: a hook in front
  must keep `pr` (a `bsr` in it without saving `pr` makes the stock handler return into the hook: the panel task loops
  and every touch dies).
* **Keys**: `FUN_08d537f6` maps the raw bits to the 12 key slots (slot 3 = DISC, +0x67 bit 4: no key and no region on
  the 700, so the FILTER key uses it; slot 7 = PERFORM, +0x66 bit 3).
* **The list header bar's images are the playback screen's title bar's too** (0x3e1.. / 0x3ea.. / 0x329..): anything
  drawn into them by image id shows there as well, so the funnel is gated on UI mode 2.
* **The info bar buttons' caption font** (QUANTIZE, MEMORY / - DELETE, TIME / - A.CUE, MASTER, SLIP, VINYL BRAKE): 11
  caption rows, 72 × 53 buttons whose rows repeat a 4-column pattern (columns 60..63 clear of every caption); it has
  no F. QUANTIZE lit = 0x120 / 0x121 (red, rounded both sides, its own red bar rows 3..8).

## 11. MASTER PLAYER, and loading from a filtered list

**What the MK2 does** (static, its browse task):

* `FUN_0929dc0c(ctx)` takes the master player's values: the master player (`FUN_09444edc`: link state 0x0c7a30fc +
  0x146c, 1..4, else nothing), its track (this player's own, `FUN_09443d56`, when `FUN_09444ee8` says it is the
  master; else the player's record `FUN_09441c52`), a rekordbox track (type 1), a handle on its media's server
  (`FUN_092bbef8`; none: nothing at all). BPM = the status table's (0x0c7b6f04 + p × 0x124) BPM × 100 at +0x90 (bit 31
  masked) × its pitch at +0x8c / 2^20, + 0.01, rounded to 0.1 and then to a whole BPM, kept when 40.00..500.00; key =
  `dbcl_GetNewKeyID` (request 0x3d03, the track id) 1..24.
* Three callers: **the MASTER toggle** `FUN_0929c6fe` (on: BPM centre and key = the master's, then BPM and KEY sent with
  the master flag either way, their ticks kept); **opening the screen** `FUN_0929d068` (the conditions read; master on:
  BPM / key the master's, each changed one sent); **the filter on** `FUN_0929c380` (the same, before 0x3007).
* No master (nothing loaded): MASTER PLAYER only lights; the values stay.

**The 700 has every piece** (its own related-key code `FUN_08b9bd22` calls the same ones): the master player
`FUN_08cfa64c` (0x0a8bcdfc + 0x150c), "this player is the master" `FUN_08cfa658` (+0x1508), this player's track
`FUN_08cf9748` (a 28-byte record), a player's track `FUN_08cf78e4` (the status table's +0x28), the media handle
`FUN_08b90820(ctx, record)` / its free `FUN_08b90946`, `dbcl_GetNewKeyID` `FUN_08b7736c` (0x3d03, answered by the 700's
server). The status table is 0x0a8d0150 + p × 0x11c, the status packet's layout (the received packets are copied in
by `FUN_08cf6654`): +0x8c pitch (0x100000 = ×1), +0x90 BPM × 100, +0x98 the second pitch.

* **In the emulator this player's own entry has +0x8c = 0** (playing or not; +0x98 = 0x100000): stage B takes +0x98
  then, else ×1 (on a link, or on the MK2, +0x8c is the pitch).
* Stage B does the three callers' work in the browse task: the MASTER tile sets sub 3's mask 0x13 (BPM, KEY, the
  master's values first); sub 8 (opening) and stage A's sub 1 with "on" read the conditions, then the master's values.
* Pitfall: `fr_read` keeps r8 / r9 / r13 / r14: the code after it needs the sub (r8) and the context (a parse pointer taken
  as the browse context makes the key lookup fail silently while BPM still follows).

**Loading from a filtered list.** Without the fix below the wrong track loads. The 700's load handler `FUN_08b84880` asks the server for the item at the cursor's
row index (`FUN_08b742b4(block, 3, &index, 1)`), and the server reads it against the whole list. The MK2's
`FUN_092a9cf0` has one more block there: while the source's filter is on, the index = `GetOffsetCID(block, 3, the
list state's id, 0, 0)` (the selected track's offset in the whole list), and the load context takes it: [0] the index,
the depth's record (+0x134 + depth × 0x218 on the MK2, **+0x130** on the 700: its context is 4 bytes shorter from
+0x2c) {count, top = offset − row, row, id}. Stage A does the same (`fl_load`, hooked over the 700's kind-0x11 check at
0x08b84dee, which it redoes). Then the deck shows the track's number in the whole list (TRACK 05), as the MK2 would.

## 12. MY TAG

**The MK2's browse task** (requests 0x71b / 0x71c, `FUN_092bc418`): 0x71b / 0x20 `FUN_0929d188` reads the page (tab
0..3, or 4 = the info page: all four columns), 0x30 `FUN_0929d380` scrolls; 0x71c / 4 `FUN_0929ca48` a column's state,
5 `FUN_0929cbb0` a tag on / off, 6 `FUN_0929cdba` the BPM KEY reset (BPM 130 ±6, key 16, rating, colour, all off), 7
`FUN_0929cebe` the MY TAG reset. Its per-source settings (`FUN_0929d794`, 0x90c bytes): the BPM KEY words, the tab
(+0x28), four column records of 0x238 (ticked, criteria, the tags' count, the scroll offset, the id, the name; six tags
of 0x50 from +0x58: id, on, name).

* **The columns**: `FUN_0929e33c` = request **0x1015** through `dbcl_GetULong2` (menu 7, column 0) → their count, then
  the rows (GetLeftBuf 0x3000 / GetNextRecord): +0 id, +4 name (UTF-16, heap), +8 0x4b = ticked (0x4a not), +0x10 the
  column's place 0..3, +0x14 its criteria.
* **A column's tags**: `FUN_0929e47a` = 0x1015 (menu 5, the column's id, a flag) → their count, rows from the scroll
  offset, 6 at most: id, name, 0x4b = on.
* **`dbcl_SetCondition_MyTag`** `FUN_0929688e` = **0x3307**(0, column, on, criteria: 0x10 AND, 0x11 OR);
  **`dbcl_AddFilterMyTagItem`** `FUN_0929697c` = **0x3407**(0, column, tag (−1 = all), on). The MY TAG reset sends
  both for each column (off, AND; all tags off).

**The 700's server answers all of it** (the same code as the MK2's): 0x1015 = `FUN_08bc8980` → the columns
`FUN_08c4c410` (rows `djdbexMyTag` with is-category 1; their tick and criteria from the filter state, `FUN_08b3551c`)
or a column's tags `FUN_08c4c5f6`. **A tag is listed only when at least one track carries it** (it walks
`djdbexSongMyTag` by `idxExtSongMyTagMyTagID`), and **the flag 1 lists only the tags that are on** (the MK2's info
page lists every tag, so it does not use the flag, section 14). A stick with the default columns and tags but no tagged
track leaves the tag buttons empty, on the MK2 too.

* **The 700's `dbcl_GetULong2`** (`FUN_08b73b6c`) puts its two arguments at +0x1c / +0x20 only for the types it lists,
  0x1015 not among them (the MK2's lists it): our requests are built directly (`mt_req`: `F_BUILD(block, obj, type,
  menu)`, the four arguments at +0x18.., `F_SEND`, WaitDWORD) — menus 7 / 5 as the MK2's, so the [TRACK] list's menu
  1 is left alone.
* **GetLeftBuf** `FUN_08b742b4(block, menu, &offset, n, 0, total, 0)`, **GetNextRecord** `FUN_08b74474(block, row,
  0)` (0 at the end), the row's strings freed by `FUN_08b74634`; `FUN_08b74652` drains the rows to their end mark —
  only when every row asked for was read (else it waits for a message that never comes).

**exportExt.pdb's tag-track rows** (table 4): 16 bytes {0, track id, tag id, 3}; a table's first page is an index page
(flags 0x64) naming its first data page at +0x2c (no index entries needed: tables 0 and 7 have none); a data page:
+0x18 rows | rows << 13 (24 bits), +0x1b 0x24, +0x1c free, +0x1e used, +0x20 rows, the row index at the page's end
(per 16 rows: offsets, then the present bits twice). 33 such rows were written into a copy of the
stick image — the server listed and filtered them as expected (Deep House → its 3 tracks; + Vocal (AND) →
2; Synth AND Vocal → 0, OR → 6).

**On the 700** (stage B): the MY TAG page is the MK2's root record 7 as UI mode 12 / display mode 26, the info view
record 8 as 13 / 27 (each the next screen; the screen manager's apply loop walks our table, no fixed limit). The tabs
switch the pages (a setmode from the refresh, as the Shortcut Screen's tiles). The page's requests go to the browse
task as our subs 9 (read), 10 (0x3307), 11 (0x3407), 12 (the info read: flag 0, section 14), 13 (the MY TAG reset); after a
change the list again while the filter is on (the count). Pitfalls: record 8's
text nodes have colour 0 (the MK2 colours them at run time): set white; node 131 (a bar, the tags' scroll bar) shown
only with more than 6 tags; an `i * 0x50` computed as 81 · i in two places made the tags' "on" read the wrong record.

## 13. Playlists and other track lists; MY TAG / (i) on a stick without tags (emulator, stock MK2 and the 700)

The filter has to work in a specific playlist, not only in the full track list (the stock MK2 does), and the filter
screen's MY TAG / (i) buttons have to work.

**The MK2 filters every track list.** Short press of TRACK FILTER on the stock MK2: in an
album's tracks under ARTIST "[ 1]"; in the playlist 2026_06 "[ 2]", with KEY C (related) "[ 1]" (Disco 2000); in a list
of albums (GENRE > Dance > [ALL]) nothing. BACK out of the list: the funnel goes (filter off). A search (BROWSE held)
opened from a filtered playlist lists unfiltered ("[ 31]").

The MK2's FILTER key handler `FUN_0951cd8a`, browse state 2: `FUN_09519ef6` (the source has a rekordbox library, else
the "unavailable" message), then the short press only when **`FUN_09519f54`** returns 1:
* 1 at once when the filter is on already (`*(u16 *)0x0da75e70 == 98`: the press turns it off);
* else 0 unless: UI mode `*0x0da74be4 == 2`, `+4 != 1`; the list a track list (`*(u8 *)0x0da74d50` bit 0); the root
  menu's category `*(u16 *)(0x0da74be4 + 72)` not 0, FOLDER 0x90, 0x98, MATCHING 0xaa (dumped: 0x84 PLAYLIST,
  0x91 SEARCH, 0xaa MATCHING, 0x90 FOLDER); the list's entered item type `*(u16 *)(0x0da74d50 + 20)` not 86 or 37
  (0x25 = the search list).

**The 700's twins** (dumps of the UI state and the browse context in each list):

| List | ctx kind +0x6a1e | depth | ctx +0x6a1c (entered item) | root category (depth-1 state +0x10) |
| --- | --- | --- | --- | --- |
| root menu | 0xfffe | 1 | 0x54 | the item under the cursor |
| ARTIST / an artist's albums | 0x63 | 2 / 3 | 0x81 / 0x07 | 0x81 |
| an album's tracks | **4** | 4 | 0x02 | 0x81 |
| [TRACK] | **4** | 2 | 0x83 | 0x83 |
| PLAYLIST / Per Maand | 0x63 | 2 / 3 | 0x84 / 0x01 | 0x84 |
| 2026_06's tracks | **4** | 4 | 0x08 | 0x84 |
| the search list | 0x63 | 2 | 0x91 | 0x91 |

The root category is the list state of depth 1 (`ctx + 0x10c78 + source * 0x1920 + 0x218`) at +0x10, the item that
was entered from the root (the database's menu ids: 0x81 ARTIST, 0x83 TRACK, 0x84 PLAYLIST, 0x91 SEARCH, 0x95 HISTORY).
The 700's UI state 0x0ba371d4 / list state 0x0ba3730c are the MK2's 0x0da74be4 / 0x0da74d50 (the 700's ADD TAG check
`FUN_08db1392` indexes the list state as the MK2's `FUN_09519fd8` does), but laid out differently (0x0ba3730c + 0x14 =
the entered item type, 0x25 in the search; its byte 0 is not a track-list flag): the browse context is used instead.

So `ft_where` (stage A, section 15) tests: kind 4 at any depth, root category 0x80..0xff and not 0x90 / 0x98 / 0xaa. The
MK2's 86 / 37 rule is covered by the kind (the search list is 0x63). There is no `depth == 2` test: the header's count
is the current depth's list state, and `GetOffsetCID` / the relist / the load mapping are not [TRACK]-specific (menu 1 =
the list shown). In the emulator: playlist "[ 2]" → KEY C "[ 1]", loading it loads Disco 2000 (TRACK 02, its place in
the whole playlist), BACK off, an album's tracks "[ 0]", [TRACK] as before.

**The search**: BROWSE held sends browse command 0x709 / 1 command **13** (GO_SEARCH_CATEGORY, +0x76 0x12), then 11 (the
cursor, +0x78 0xffff). With the filter on, the server filters the search too ("D" finds nothing, "[ 0]", stock "[ 30]")
and the key stays green. So command 13 leaves the list as BACK does (0x3007(0) first). Commands seen inside a list (traced on the switch): 11 the cursor (+0x76 the mode), 0 a mode change
(TAG LIST 1, browse 2, 0), 3 enter; 0x70b / 3 with INFO and BROWSE.

**MY TAG and (i)**: on a stick with the default columns and no track tagged, the stock MK2 shows the MY TAG page with
its four column tabs over six empty buttons, (i) four empty columns, (i) again back to MY TAG; the 700 the same. With
tags the (i) page differs: section 14.

## 14. The MY TAG info view (i), as the MK2's

On a stick with My Tags (Genre: Acid House, Deep House, Nu Disco, Bass Music, Garage, Disco; Components: Vocal, Beat, Sub
Bass, Percussion, Piano, Dark; Situation: Main Floor, Lounge, Build up, Peak Time; Untitled Column empty) the stock MK2's
(i) lists **every tag of every column, grey**; a tag that is on **in a ticked column** is white (Genre ticked + Acid House
on: Acid House white, the other five grey; unticked: all grey, the one that is on too). Turning a tag on does not tick
its column, on both. The 700 does the same: a request for the tags that are on only (the flag 1 request, section 12)
would give four empty columns with nothing on, so the info read asks for every tag.

* **The colour** is the text node's +0x28 (the MK2's `FUN_09537538` sets it right before SetText, which runs the
  node's vt+0x48(0xffff) and vt+0x3c(text) and leaves it), a {R, G, B, A} word (the font writer's colour). The MK2's
  grey is 0x808080: its gradient table's row 1 (steps 404040 / 606060 / 808080), and its screen shows exactly those
  (131,129,131 core, 98,97,98 and 65,64,65 edges after RGB565). White 0xffffffff, as the records' texts are set.
* **On the 700**: `mt_info` asks for every tag (0x1015 menu 5, the flag 0, as the MY TAG page) and keeps a colour per
  row (`INF_COL`: white when the row's +8 is 0x4b and the column's R_ON is set, else 0xff808080); `en_itext` sets each
  row node's +0x28 (GETNODE) before its SetText. The 700's text draw takes it (core 131,129,131 in the emulator, as the
  MK2's). Without the MK2 font (stand-alone build) the 700's writer draws no grey edges; with Tweaks stage 7 (Combined)
  the gradient table has the row, so the edges are the MK2's.
* **The view's tick boxes do nothing on the MK2** (a tap on Genre's box, its name, Components' box, a row: no change).
  On the 700 they are shown only: their tiles have empty rectangles (no touch finds them), `en_groups` still shows the
  ticks.
* Six rows per column (the panel's 24 text nodes); a column with more tags shows its first six (not compared with the
  MK2: no such column on the test stick).
* The same steps on both players give the same screens: nothing on; Acid House on with Genre unticked; Genre ticked;
  + Vocal on with Components unticked; Components ticked; a tap on Genre's box in the view. `src/verify_info.py`: the
  requests' flag, names and colours for eight states (incl. a column of 8), the colour set before each SetText, the
  ticks out of reach of touch.

## 15. A tap in the search results

**The stock MK2**: TRACK FILTER pressed in the search results changes nothing ("[ 45]", no funnel; `FUN_09519f54`: the
search list is no track list and its entered type 0x25 is excluded). BACK, then [TRACK]: unfiltered (the MK2 has no
armed state). From the results into an artist, an album, its tracks: the press filters ("[ 0]"; the category SEARCH 0x91
is not excluded). FOLDER is empty on the test stick (on the 700 too), MATCHING needs a loaded track: both are checked
only on the interpreter.

**The 700** (`ft_where`; r0 = 1 / 0 / -1):
* 1, a track list the MK2 filters (as section 13): a tap turns the filter on;
* −1, a list the MK2 never filters: the search results (category 0x91 at depth 2, the list itself), anything under
  FOLDER 0x90 / 0x98 / MATCHING 0xaa, anything below a root without a library category (< 0x80 or > 0xff, a stick's
  folders; the MK2 says "unavailable" there);
* 0, elsewhere (no browse context, the media or root menu at depth < 2, artists, albums, playlist folders, a deeper
  list under SEARCH).

A tap does nothing for 0 and −1 (section 16): the key stays dark; a tap while the filter is on in the list still turns
it off. The depth matters: at depth 1 the root record's type is the item under the cursor (0x91 on SEARCH), not a
category entered. `fs_onoff` and the header take only 1. `verify_tap.py` checks taps in each kind of list, on the
browse and the playback screen. A track list reached from the results filters, as on the MK2.

## 16. The key as the MK2's, per action

The button follows the MK2 exactly: if no playlist / browse window is shown where filtering works, it does not
activate (turn green). Browsing to other playlists or folders resets the filter state as on the MK2.

**The stock MK2** (a stick with My Tags; the filter's sign is the header's funnel and count):

| Action | MK2 |
| --- | --- |
| press after boot (playback screen), on the root menu, in [PLAYLIST], in the folder Per Maand | nothing |
| press in "Flac / Alac Test", then BACK to Per Maand, then 2026_06 | "[ 1]"; the folder list and 2026_06 unfiltered (off) |
| the TRACK FILTER screen, in and out | still filtered |
| load a track from the filtered list, BROWSE back | still filtered |
| BROWSE in browse (the playback screen), BROWSE again | still filtered |
| TAG LIST, TAG LIST again (the playback screen), BROWSE | still filtered |
| the USB button while on USB | its root; 2026_06 entered again: unfiltered (off) |
| LINK, then USB | straight back to 2026_06, **still filtered** |
| BROWSE held (the search) | results unfiltered; BACK goes to the root (off) |

So the MK2 has no armed state: a press outside a filterable track list does nothing; the filter ends when the list is
left (BACK, the search, the source's own root) and stays through everything else, LINK and back included (each
source's server keeps its own filter; the MK2 shows the USB list as it left it).

**The 700** (stage A): `fk_long`: off → on only when `ft_where` is 1 (the MK2's filterable track list), else nothing; on
→ off in its own source (`ft_src`: the browse context's source == V_SRC), nothing in another (a press in a LINK list
does not touch the USB filter). `fr_reply` turns nothing on; while on it keeps the key lit only in the filter's source
(dark while LINK shows, lit again on USB). `fb_hook`: only in the filter's source; 2 BACK, 13 the search, 1 to this same
source → 0x3007(0) first; 1 to another source (LINK: browse command 0x709 / 1 command 1, +0x76 = 0) keeps it, so back on
USB the list is restored filtered. The USB button while on USB is the same command with +0x76 = 1 (the source; the
browse context's source index: LINK 0, USB 1). `verify_tap.py` checks taps in 15 kinds of list on both screens, the
filterable ones, off, LINK, replies, the commands per source. In the emulator every row of the table behaves alike on
the 700 (the key: dark at every tap outside a track list, green in the filtered playlist, on the playback screen and in
TAG LIST, dark on LINK, green again back on USB).

## Combined build

Stages A and B go after the others (`FILTER_RAM_END` 0x09300000 there). Stage B's unpack buffer is 136 KB because the
frames are strips (section 23).

## Layout option: PERFORM completely stock

Build option `FILTER_PERFORM` (stage A, `build_filter.py`): `stock` (the default) keeps PERFORM completely original
(stock width, stock maximize / minimize icon; `nav_art.compose(..., perform_stock=True)` hands PERFORM's stock images
through unchanged) and only shrinks BROWSE / TAG LIST / INFO / MENU; `narrow` narrows PERFORM to 115 with its indicator
strip and makes every other button 126 wide.

* PERFORM: its stock images (incl. the expand / collapse icon), node x and touch region (642, 134 wide), in both the
  nav panel and the perform panel.
* BROWSE / TAG LIST / INFO / MENU: 118 each (134 - 16, a 4-column multiple: the dither pattern stays seamless; 122
  would not fit), at 98 / 216 / 334 / 452; FILTER 64 at 570..633 = the end of the stock group's span, so the stock
  8-px gap before PERFORM stays. FILTER carries the group's rounded right end.
* On the main screen, in a track list with FILTER on (green), in PERFORM (stock purple PERFORM with its collapse icon,
  pressed), the TAG LIST / INFO / MENU / BROWSE taps all open and light.
* The Key Shift stage expects the stock PERFORM art in its PERFORM images.

## 17. Every pixel against the MK2

Both players driven through the same taps (BPM KEY, MY TAG with nothing on, Acid House on, Genre ticked, Deep House on,
the info view, MY TAG again) draw the same screens, pixel for pixel above the deck panel, with these points:

* **A tag that is on:** the MK2 draws its name dark (080c08 core, 52595a / 7b858b edges = its gradient row 12's light
  half) on the lit button. `en_mtext` sets the name node's colour (+0x28) black when the tag's record says on, white
  otherwise (the column names too), before its SetText, as `en_itext` does in the info view; with the font stage's
  writer black on that grey takes the MK2's row 12 (its halo rule), so the pixels are the MK2's. The colour follows the
  page's data (the browse task's read after a tap), the button's art at once.
* **The info view** must show no 3 px light-grey line (8c8a94) left of the frame, x 92..94, the frame's full height:
  the record's node 77 is a bar (the columns' scroll bar); the MK2 shows none with 6 tags or fewer a column, which is
  all the view lists. It is hidden at every refresh (`I_SCROLL`, SetVisible 0, after the header bar).
* **The rating stars** on the BPM KEY page: the 700's own glyphs are 1-bit (it hands ☆ / ★ to the font as JIS X 0208
  2179 / 217a, charset 0xd); the MK2's are its JIS font 2's 2-bit glyphs, with grey edges. The Tweaks font stage serves
  them (like the brackets), so the Combined build has them; this project's stand-alone build draws the 700's.

The title bar "TRACK FILTER USB@PLAYER1" (white and black on the yellow bar), the tabs, the tag buttons, CRITERIA, the
left column and the BPM KEY page's values are the MK2's pixel for pixel. The greyed track title under the MENU list (the
playback screen) has black rims: that is the Tweaks font stage's business (its findings).

## 18. MY TAG: the lit tags must not flash dark on a toggle

Checking or unchecking a tag must not make the other lit tags flash dark and back (their black names, section 17, on
the dark tile for a moment). A tag tap posts 0x3407 and the page is read again (`mt_read` → `mr_items`), which clears
MT_N first and refills the six records one by one. If `en_groups` asked each tile's state (`eg_base` → `gb_p2b`) from
those live records every frame, every tag would read "off" between the clear and the refill, while the names (set only
when MT_GEN changes, at the end of a read) do not move: black text on a dark tile.

The MK2 (`FUN_0929cbb0`, KEYCMD tag on / off): when the new state differs it sends 0x3407, re-reads the column's tags into
its per-source settings record in place (`FUN_0929e47a`, the scroll offset kept) and only then notifies its page, which
redraws once from the record - nothing on screen changes until the read is done. On the stock MK2 the other lit tag's
fill never leaves (156,...), seen with screendumps every 50 ms.

The 700 does the same: `en_mtext` (the names, at MT_GEN) also copies the six tags' on-states into SHADOW, and the
tiles' states come from that snapshot, never from the live records; a read in progress changes nothing on the screen,
the page changes once, when the read is done (names and tiles in the same frame). The emulator answers within a frame,
even with a throttled stick, so the flash does not show there; the check is on the interpreter: `verify_info.py` [tiles]
- with the live records cleared or all on, `eg_base(30..35)` answers the snapshot.

## 19. The KEY numbering is the firmware's own

The KEY numbering (not Camelot by assumption) is the 700's own DB server key-name parser's. The live one is
the UTF-16 `FUN_08c4d42a` (called through the literals at 0x08b99b48 / 0x08b9ba50 / 0x08b9c028 and by `bsr` from
0x08c4d402 / 0x08c4da02 / 0x08c4dbde; its 8-bit twin `FUN_08c4d7ba` has no caller):

* "nA" / "nB" -> 2n − 1 / 2n (0x08c4d792: `cmp/eq #'A',r0; movt r6; shll r2; sub r6,r2`);
* a classic name -> its index + 1 in the table of 24 {name, synonym} pairs at RAM 0x0e7100e0 (the literal at 0x08c4d760;
  ROM copy 0x08e3d184; ASCII names through P2 pointers), compared on 4 characters (0x08c4d6fa..0x08c4d72c).

The table's 24 names are KEY_NAMES exactly, in the same order (Abm, B, Ebm, F#, ... Dbm, E; synonyms G#m, D#m, Gb, A#m,
C#, G#, D#, A#, Gbm, C#m). The XDJ-1000MK2's table (0x095cd46c) is identical, and its related-keys rule `FUN_0929dff4`
(k ± 1, k ± 2) assumes the same numbering. `build_screen.py` asserts the table walk, the numbering code and the 24
names against its input at build time, so KEY_NAMES cannot drift from the ids the server knows. Not traced: that the
server's filter compares the condition's id with this canonical id (and not, say, a PDB key-table row id). A key check
on a stick (KEY = Am returns the tracks rekordbox lists as Am / 8A) confirms it end to end.

## 20. Against the stock MK2, static

A static comparison of both firmwares found these differences. The code follows the MK2 in each of them, with interpreter
cases (`verify_tap.py`, `verify_info.py`).

**Stage A (`build_filter.py`):**

* **The tap acts only on the browse screen.** The MK2's `FUN_0951cd8a` reaches its toggle `FUN_095108ec` only in
  browse state 2 and its case 0x101b returns unless `FUN_0951959e()` == 2; there it needs a filterable list
  (`FUN_09519f54`) and toggles by "the list on screen is filtered". `fk_long` does the same: UI mode 2, then
  `ft_where`, then off when the list shown is the filtered one, else on. On the playback screen, in TAG LIST, INFO,
  PERFORM a tap does nothing, and a tap in a non-filterable list while on does nothing either. There is no build
  switch for this.
* **The filter's server.** The MK2 keeps its on-flag per server: `FUN_0929c380` writes it at conn + slot × 0x17c −
  0xd8 for the source's block {conn, slot}. Ours records V_SRC plus that block's conn and slot (V_CONN 0x64, V_SLOT
  0x54 of stage A's VARS; the 700's request builder `FUN_08b725f4` puts block[1] / block[2] into the DMST word, so
  block = {conn, slot, type}). `ft_src` compares all three: a second LINK player's list in the LINK source is not
  taken for the filtered one (no funnel / count over it, no 0x3007(0) to the wrong server from a tap or BACK, no
  offset mapping in its load). A tap in another server's filterable list turns that one on; once it accepted,
  `fs_prevoff` sends 0x3007(0) to the previous server through its source's block while that block still names it (the
  MK2 would keep both on; one record here, and a server left on unseen filters every list it builds, so the
  [PLAYLIST] root would come back empty). Across sources the old server is always reached; within LINK (another player
  in the same source) its block names the new player, so the old player's server stays filtering untracked until it is
  browsed and left.
* **The INFO jump turns the filter off:** the MK2's case 0x1005 (0x0954c526..c542) calls `FUN_095180e4(ui, 0)`
  before the jump when the UI state is 4 or 5 and `FUN_095129b8` answered 2. The 700's case 0x1005 calls
  `FUN_08db0128(ctx, r5, r6 = FUN_08daceb0's answer)` (the same function as the MK2's `FUN_095129b8`, compared) through
  the literal 0x08dceb68, loaded only at 0x08dce8ac and patched by no other stage: `fu_info` posts our sub 2
  (0x3007(0), no list request: the jump makes its own; `fb_hook` checks V_ON and `ft_src` again) and then jumps on.
* **UPDATE_PLAY_TRACK is skipped while filtered:** the MK2's case 0x1006 posts browse command 9 in state 2 / 3 only
  when `FUN_09519fc8()` != 1 (0x0954c3bc..c3d0); the 700's posts it always (`FUN_08db048a`, literal 0x08dce858, loaded
  only at 0x08dce76e). `fu_play` returns 0 without the post while the list shown is the filtered one (V_ON, `ft_where`,
  `ft_src`).
* **The DISC source:** the MK2's relist `FUN_0929d476` needs browse source != 3, and source 3 is the DISC source on
  both: the MK2's `FUN_095175ec` maps the UI device 1 (DISC, 0x0951bdc6) to 3, 3 (SD) to 2, 2 (USB) to 1, 4 (LINK) to 0,
  5 (rekordbox, 0x0951bc1a) to 4; the 700's `FUN_08daff02` 1 (DISC, 0x08db237c, log "KEYCMD DISC") to 3, 2 (USB) to 1,
  3 (LINK) to 0, 4 (rekordbox, 0x08db2280) to 4. `ft_where` answers 0 for source 3, formally: the 700's DISC key is our
  FILTER key, so source 3 is never browsed. Rekordbox (source 4) is filterable as any track list; the MK2 refuses it
  only through its key's media gate `FUN_09519ef6` (not ported, below). The MK2's `FUN_09519f54` `+4 != 1`
  (section 13) is the same DISC device (UISTATE+4 = the UI device, written by the 700's `FUN_08db1468` / the MK2's
  `FUN_0951a18a`), not a TAG LIST sub-mode.
* **The count** "[%4d]", "[>999]" from 1000 (the MK2's list header `FUN_092c64fc` at 0x092c6272 and its TRACK FILTER
  header `FUN_09516388`, strings 0x08094078 / 0x08094080 and 0x080f5e30 / 38): "[  24]" where the 700's own width would
  give "[ 24]", "[>999]" where it would give "[1000]".
* **`fs_prevoff` runs after the new server's "on".** `fs_done` calls it only when the on was answered (r8 = 1), the
  record still the old server's. A LINK player that refuses 0x3007(1) or is not ready then leaves the old server
  filtered and tracked (else the record would name USB as on over an unfiltered list: funnel and count over it, the
  next tap "off"). `verify_tap` checks the order (on, then off) and the two failure cases.
* **`fs_div` overflow guard.** Its doubling loop must end once r5 << n passes bit 31 (dividends >= 2^31: a corrupt
  RBFLTR.DAT BPM pair through `fr_bpm`, or a BPM value that large in `en_values`); otherwise the browse / UI task
  hangs. One `bt dv_loop` after the shift; `verify_info` divides at 2^31 and above and reads corrupt pairs back.

**Stage B (`build_screen.py`):**

* **COLOR is a bit mask.** The MK2 keeps a byte 0x0da76f86 (`FUN_0951a75c` or.b / and.b 1 << c; its tiles
  `FUN_0951d5c0`.. post FILTER_COLOR_SETTING_CHANGE(c, !bit c), its case 0x1022 sets the bit only - COLOR's own tick,
  bit 1 of the flags byte 0x0da76f78 = 0x0da76f68 + 0x10 (`FUN_095164bc`: 0x10 BPM, 8 KEY, 4 RATING, 2 COLOR, 1
  MASTER), is not touched) and sends it as the COLOR value (`FUN_0951848c` +0x1e → msg +0x84 → `FUN_0929e27a(on,
  mask)`). The server's matcher (`FUN_08b357cc`, type 0x11 comparator 0x08b361f8) takes a track when mask & 1 <<
  (colour − 1), or when the mask is 0. So F_COLOR is the mask (sending the colour's index would match only pink and
  red right: 3 = pink + red, 8 = green, ...): a tile toggles its bit and leaves COLOR's tick alone, each tile lit
  while its bit is set (each tile is its own toggle), the read-back keeps the byte.
* **The ranges:** the MK2's keypad (case 0x101f, 0x0954aeb0..) takes BPM 40..500 and ±% 0..6 (chars 1..7 →
  (c − 1) % 10). The rotary steps BPM 40..500 and ±% 0..6 (±0 % = exactly that BPM).
* **RESET:** the MK2's `FUN_0929cdba` (0x0929ce46..ce8e) sends RATING(off, 0) and COLOR(off, 0).
* **The read-back** (the MK2's `FUN_0929d836`, 0x0929db1a..db66): ±% = (max(low, high) − centre) × 100 / centre
  truncated (0x0929db44..db54: a reversed pair gives a %), a 0 % is taken (it does not keep the previous %), MASTER =
  BPM's flag or KEY's (cleared per read).
* **A condition change re-requests the list only in the filter's server:** `f2_on` / `fm_after` call stage A's
  `fs_onoff(1, 1)` only while `ft_src`, because `fs_onoff` acts on the source browse shows - an edit while browsing LINK
  would move the filter there and leave the USB server filtering untracked. The MK2's `FUN_0929c868` sends the
  conditions only. The header's funnel and count follow `ft_src` too (all three pages).

**Already the MK2's:** the BPM / KEY / RATING blobs, the AND of the conditions and the MY TAG columns, which lists
filter, leaving the list (BACK, the search, the source's root), loading from a filtered list, MASTER PLAYER's
arithmetic, persistence (the conditions per stick in the server's RBFLTR.DAT, the on-state per requester, nothing in MY
SETTINGS on either).

**Not ported, with the reason:**

* A USB remount / LINK reconnect keeps V_ON: the MK2 sends SetFilterOnOff(0) at each new connection (`FUN_092a75a6` →
  `FUN_0929c318`, first time per conn, conn+0x900); the 700's twin of that path is not traced. If the conn object is
  reused across a remount, the stale "on" stays until the next tap / BACK.
* The cursor after "on": the MK2 moves its cursor (row = idx, or to the top when the track dropped out); the 700's UI
  keeps its own row, so ours moves the window. Whether the redraw re-derives the list state's id from the row (else a
  load without turning the rotary loads the track that dropped out) needs a trace.
* KEY names 1A..12B when the media's key notation byte is 2 (the MK2's `FUN_094451ac` + `FUN_092cc5c0`): the 700's
  per-media notation byte was not found.
* The header text "USB@PLAYERn" while editing a LINK player's server; the MK2 opens the edit screen only with a
  rekordbox library medium, else its 5 s message 0xa0 "TRACK FILTER is unavailable." (the 700 has no such strings);
  MASTER PLAYER's pitch fallback (an emulator workaround); the MK2 key's light: unverifiable statically.
* Two servers on at once (the MK2 can; ours turns the previous one off): back on USB after filtering a LINK list, the
  MK2's USB list is still filtered, ours is not. Per-source records would match it.
* Rekordbox (source 4): the MK2's key handler refuses it through `FUN_09519ef6` (the browse record 0x0da74c90: +0xc
  must be 1, then `FUN_0943eb74(player, slot)` == 2 and `FUN_0943f600(player)` == 1, else message 0xa0); the writer of
  +0xc was not found (no direct store after `FUN_09519584(2)`), so which value a rekordbox browse puts there is open.
  Ours filters rekordbox as any track list (a refusing server leaves the key dark and nothing changed).
* The MK2's entered-type 0x56 exclusion (`FUN_09519f54`: `*(u16 *)(0x0da74d50 + 20)` != 86; 37 = the search list is
  covered by kind 0x63): the 700's twin is 0x0ba3730c + 0x14 (0x25 in the search, section 13), but which list is 0x56
  is unknown; and the `FUN_09444ea0()` == 0 gate on the MK2's key handler and tiles.
* The read-back's remaining nits against `FUN_0929d836`: the MK2 zeroes all ten fields first (memset 0x28), so an entry
  missing from the reply reads 0 (ours keeps the old value, F_MASTER excepted), and it checks each entry's value type
  (+0x19: BPM 6, KEY 0x11, RATING 0, COLOR 0x11). Which entries the 700's server returns for a fresh stick is open.
* A colour tap while a value is edited: the MK2's case 0x1022 first calls `FUN_09516dd4` when `FUN_0951a398()` == 1
  (likely "end editing", inferred); ours keeps editing.

## 21. The visual comparison against the stock MK2

The Combined build compared with the stock MK2 and the stock 700 (static + interpreter) gives these points:

* **-RESET's hold time.** The MK2's RESET tile is key slot 18 (`FUN_0951d118`, KEYCMD FILTER RESET: acts at stage >= 2,
  0x0951d152..d158), fed once per panel-task iteration by the translator `FUN_0949d528` (its getter `FUN_09542e28`) into
  the key state machine `FUN_0951b6f0`: the first pressed call is tick 1 / stage 1, stage 2 comes when the ticks pass
  word 1 of its threshold table (0x0951b884 -> 0x080f64b4 = {0, 110, 333}; cmp/hs at 0x0951b74c) - the 111th pressed
  call. (The 700's own table, 0x080d460c = {0, 166, 333}, is longer: its MENU -> UTILITY on the 167th.) The 700's touch
  handler runs once per key-mapper call (`FUN_08d51a56` calls it through 0x08d5278c at 0x08d52644 on every path but the
  DBGKEY early-out; the stock key scan follows the mapper in the same panel-task iteration), so `fs_touch` counts the
  MK2's ticks: F_HOLD = 1 at the touch-down on RESET, + 1 per call held on it, 0 when the finger leaves it or lifts (the
  MK2's key goes up: a new press), F_RESET (FC + 0x3c) set on the HOLD_N-th = 111th (read from the MK2 binary and
  asserted at build time); en_action takes F_RESET (the reset itself; the MY TAG pages' reset too). Same tick count as
  the MK2, so the same time at the same panel rate (~0.42 s at about 265 reports a second; the real rate is not
  measured). `fs_open` clears a left-over F_RESET (the screen can close in the refresh in which RESET's 111th tick
  arrives). `verify_info`: 110 ticks nothing, the 111th resets, held on no second reset, released at 110 nothing, slid
  off and back = a new count, the MY TAG page's RESET.
* **MASTER PLAYER ends a value edit.** The MK2's case 0x1023 (FILTER_MASTER_FOLLOW_CHANGE, 0x0954ac6e..ac8e) calls
  `FUN_09516dd4` when BPM is edited and then `FUN_09516b54` (its input cleared): its keypad closes, the KEY frame turns
  orange. `ea_master` clears F_EDIT (on and off), so the rotary edits nothing until a value is tapped again. A value
  tapped while MASTER PLAYER is on stays editable, as the MK2's keypad opens then too (its edit start, case 0x101d,
  has no master test); entering a BPM (40..500) or a key there turns MASTER PLAYER off (case 0x101f:
  `FUN_0951a816(0)`, 0x0954af6c / 0x0954b0f0; not for ±%), so `fu_ours`' BPM and KEY steps clear F_MASTER and send
  BPM and KEY (dirty 3) without the master flag; ±% leaves it on. `verify_info`: MASTER touched while editing KEY /
  BPM / nothing ends the edit and a turn then changes nothing; MASTER off ends it too; the three rotary cases.
* **FILTER long press from an unfiltered filterable list turns the filter on.** The MK2's key handler only opens its
  screen (`FUN_0951cd8a` -> `FUN_0950f8b4(8)`); the relist that follows, `FUN_0929d476` (0x0929d552..d580), sends
  SetFilterOnOff(1) while its server's flag is not 1. Ours does the same in the browse task: sub 8 (the conditions read
  when the BPM KEY page opens) with the screen opened from the browse list (V_PREVMODE 2) and the list there not the
  filtered one (V_ON off, or on in another server: `ft_src` 0) calls stage A's `fs_onoff(1, 1)` after the read (and
  after MASTER PLAYER's values): 0x3007(1) only in a list the MK2 filters (`ft_where`), the list again and its count;
  the title shows the funnel and the count, BACK lands in the filtered list. Opened from elsewhere, or already filtered:
  nothing more. Request order as the MK2's log: 0x3107, 0x3007(1), the list, 0x3100. `verify_info` has the seven cases.
* **MASTER PLAYER and MY TAG's (i) act at the touch-down.** The MK2's key handlers act at the press (never drawn
  pressed, still so after the release). `fs_touch` makes those two tiles (options 3 and 23) pending at once, with
  nothing pressed (TVARS +4 = -1, +8 = 0), and a release adds nothing (`tc_release` copies only a pressed tile). A
  finger that slides onto no tile and lifts before the refresh must not clear the pending tile: `tc_hit`'s -1 equals
  "nothing pressed", so `tc_release`'s pressed-tile test guards it (`verify_info` covers it). The info view's own (i)
  (option 43) and the tabs are not checked against the MK2; the touch classes are in section 24.
* **The browse header's count is at the MK2's x.** The list panel's right-aligned text node 2 (700 root record 5, data
  ROM 0x08e39278, referenced only by the panel's node table at 0x08e392dc) is {x 422, y 2, x2 672, h 26} on the 700;
  the MK2's (its node table 0x095c3b1c + 8 -> RAM 0x13b99c48 = ROM 0x095c3ac0) is {x 415, y 2, x2 665, h 29}. Stage A
  writes the MK2's x / x2 (y and h stay the 700's, its 27-row bar): every count in that node - the filter's "[%4d]" and
  the stock search results' count - ends where the MK2's does (x 760 on screen instead of 767), and with the funnel
  unchanged (FX 547 in the bar, screen x 647 as the MK2's) the funnel-to-count gap is the MK2's. `verify_tap`: the
  record's bytes, its single reference, FX.

**An empty filtered list's white preview panel:** with the filter on and 0 results the 700 would draw its empty preview
panel (white, right half); the MK2 keeps its track rows full width with no panel. Both stock players draw that panel
for an empty LINK list, so the layout of an empty list is the stock browse code's choice. The cause and the fix are in
section 22 (the layout choice is the UI task's, not the browse task's).

## 22. An empty filtered list's preview panel

With the filter on and "[   0]", the 700 draws a blank white panel on the right half; the MK2 draws full-width empty
rows. Both stock players draw that panel for the empty LINK root and the empty search list; an empty TAG LIST has none
on either.

**The decision is the UI task's, not the browse task's layout store.** The browse task's `FUN_08b99b50` store at
0x08b9aa08 (ctx + 0x869c, through `FUN_08dcb85c` to 0x0c0e6f80) is the same on both players (layout = ctx + 0x6a1e == 4,
the MK2's + 0x6cfe; in the search mode 0x12 the cursor item's kind, the MK2 with 8 more kinds) and is read only by
`FUN_08da2d80` (a redraw-on-change test in UI mode 3). What chooses the track list's layout (rows full width, the info panel only on a
dwell) over the category layout with its preview panel is the UI task's "the browse list is a track list" test, asked at
11 call sites through 8 literals (`FUN_08dacc04`, `FUN_08dacd18`, `FUN_08dacefa`, `FUN_08dad01e`, `FUN_08dad0e0`, the row
unpackers `FUN_08dad1c8` / `FUN_08dad77c`, `FUN_08dae6de` (artwork), `FUN_08db1ba0` (the guide), `FUN_08dab7dc`
(BROWSE_CMD_TRACK_INFO)):

* **700**: `FUN_08db10a2(record)` = byte 0x0ba3730c + 0x220 + record × 0x110c + 0xc & 0x10, the row-0 flag the reply
  handler's row unpacker `FUN_08dad1c8` sets for a track kind (4, 0x5a..0x5d, 0xc, 0x2f, 0x60, 0x31, 0x61) and clears
  for every row after the reply's last (the memset loop at its end). An empty list has no row 0: every empty list on the
  stock 700 gets the panel, an empty playlist too (inferred, not captured).
* **MK2**: the same 11+ call sites (`FUN_095126a0` = the 700's `FUN_08dacc04`, `FUN_095102a0` = `FUN_08dab7dc`, ...;
  15 calls) ask `FUN_09519936(record)` = byte 0x0da74d50 + record × 0x110c bit 0 instead, the list's own flag: its
  browse-reply handler `FUN_0954cab0` sets it from the reply's flag word bit 8 (reply +0x82; the 700's reply has no such
  bit, its +0x7e carries only 0x80 and "any of 0x7f"), which its list drawer `FUN_092c071c` (the 700's `FUN_08b944d6`)
  sets at depth > 1 when ctx + 0x6cfe == 4 - the list kind, with or without rows (bit 4 there = the filter on, the conn
  + slot × 0x17c − 0xd8 flag; not used for the layout). The MK2's row-0 test (`FUN_09519916`, the cursor row's flag 0x10)
  is kept as the fallback, as the 700's `FUN_08db106e`. So: the empty filtered [TRACK] (kind 4) keeps the track layout;
  the empty LINK root (depth 0) and the search list (kind not 4) get the panel - on both. Nothing in the
  MK2's decision is filter-specific; the filter is just the common way to reach an empty track list.

**The port (stage A, `fu_tlist`)**: 7 of the 8 literals (0x08dacd04, 0x08dacf44, 0x08dad194 (3 loads), 0x08dad778,
0x08dad9e8 (2), 0x08dae92c, 0x08db1d8c; each one's loads asserted) go to a wrapper that calls the stock test and answers
1 as well for record 0 while the filtered list shows: UI mode 2, V_ON, `ft_where` (a track list the MK2 filters: ctx +
0x6a1e == 4 among others) and `ft_src` (the filter's server) - the conditions of the header's funnel. Everything else
keeps the stock answer: an empty unfiltered list, the empty LINK root (also with the filter on in USB), another LINK
player's list, the search results, TAG LIST, record 1 (the preview panel's own list). MACL is kept (the stock test
saves it; `ft_where` multiplies). The eighth literal, 0x08dab9e4 (`FUN_08dab7dc`, BROWSE_CMD_TRACK_INFO: UI mode 0xb, the
track info of the cursor row; what triggers it is not traced), stays stock: the MK2 answers yes there too, but an info
request for row 0 of an empty list on the 700's browse task is not traced. `verify_tap`: the 7 literals and the eighth,
13 cases (the filtered [TRACK] / a playlist's tracks empty -> 1; the filter off empty -> 0; row 0 a track -> 1; the LINK
root with the filter on in USB, another LINK player's list, the search results, under FOLDER, TAG LIST, the playback
screen, record 1 -> the stock answer), MACL kept.

## 23. The MY TAG frames as strips: the shared unpack buffer is 136 KB, not 330 KB

Stage B unpacks every image into one buffer (SLOT, the image's tail), sized by the largest image. Two images set it:
the MY TAG page's frame (MK2 image 0x0, 688 x 198, 272,448 B, P2 node 133 of 135, at (96, 98)) and the info view's
(MK2 image 0x1, 688 x 240, 330,240 B, P3 node 78 of 80, at (96, 56)): dark 0x0020 fills with 1-px grey lines and the
6-px transparent right column (`port_panel` makes it 0). The next largest Filter image is 51 KB. Key Shift (Combined
stage 19b) puts its buffers into the same SLOT, which needs the room.

* **The split** (`build_screen.py`, after all three pages are ported, before P2 / P3 are placed): every type-1 node of P2
  / P3 whose image is over SPLIT_MAX = 0x28000 B becomes n = ceil(bytes / SPLIT_MAX) full-width strips of equal height
  (+-1 row): the same depth and record bytes but y and the image id, in the node's place. The first strip keeps the
  frame's id, the others get ids after every other image (P2 0xab6 + 0xacf, 99 + 99 rows; P3 0xace + 0xad0 + 0xad1,
  80 + 80 + 80 rows; every other id keeps its number, CMAX 0xacf -> 0xad2). The 700 draws earlier nodes in front, each
  image clipped to its rectangle; the strips are opaque, disjoint and cover the frame's rectangle, so they draw what
  the frame drew. Only the type-3 fills after the frames move up (P2 134 -> 135, P3 79 -> 81); no code names them.
  `place_panel(P2)` sits next to `place_panel(P3)` (no alloc between).
* **Build asserts**: a split node may not be a button group's image; the split set must be exactly {(P2, MK2 0x0), (P3,
  MK2 0x1)}; the **budget lock**: no Filter image (any page, the bars, the funnels) over SPLIT_MAX after the split; the
  **census**: every P2 / P3 node the code names (header nodes, M_SCROLL 131, I_SCROLL 77, the tab / tag / tick / row
  lists, every tile group and its images, the text table's nodes) below its page's split. Syms: SPLITS, SPLIT_MAX,
  DESC2 / DESC3, NNODE2 / 3, CENSUS2 / 3, REMAP2 / 3, MT_NODES, KEY_COLS.
* **Sizes**: SLOT_SZ 136,224 B (0x21420); objects 0x448 in Combined. Key Shift grows the shared tail to its own 162,400 B
  (its SLOT_EXT 0x6640) and ends at 0x092c9498, 174,952 B below KS_LIMIT 0x092f4000.
* **`src/verify_strips.py`** (run by the Filter make.sh, by the Combined make.sh on its stage 19 and, `--quick`, on the
  final images): [nodes] the built panels against the MK2 records (only the port's id / group state / x / P3 text colour
  changes; the strips consecutive, depth 1, the MK2 record but y / id, disjoint, covering the MK2 node's rectangle; the
  fill right after; no named node, tile table, MT_NODES or INF_NODES entry at or above a split); [census] fs_enter2 /
  fs_enter3 on the interpreter (first opening, refreshes, a finger on each tile, each tile's action, RESET held; 56 runs,
  every call out of stage B's area stubbed; it passes only when every run completes): every index passed with a page's
  panel to GETNODE / SETTEXT / SETIMAGE / SETGROUP is below the split (P2 32 indices, max 131; P3 42, max 77); [pixels]
  the strips stacked = the MK2 image from its own directory (1188 / 1440 transparent pixels = 6 x h at x 682..687, as
  0); [lookup] all 210 ids through the lookup head (record, size, pixels, pointer = SLOT, a guard word after SLOT +
  SLOT_SZ intact, SLOT_SZ = the largest image, CMAX not ours); [loader] the firmware's GUI loader FUN_08d29634 (0x448
  objects, the strips image objects at (96,98,784,197) + (96,197,784,296) and (96,56,784,136/216/296) with the strip
  ids, children of their panel, GUI pool 0x165f8 of 1 MB); [render] both pages composed from the loader's objects and
  the lookup's pixels, groups in state 0 and 3 random state sets, = the same with the strips replaced by the whole MK2
  frame (0 px); `--mask` writes the screen pixels where a frame strip is frontmost (P2 71,503 px incl. the seam row y
  201; P3 52,089 incl. y 140 / 220).

## 24. The touch model, key strip and keypad as the CDJ-2000NXS2's

The screen's buttons behave as on the stock CDJ-2000NXS2 and the stock XDJ-1000MK2 (the two behave the same; only the
art colour differs), drawn in the MK2's blue.

**Why tiles act at the touch-down.** If every tile acted at the release (pending tile, `en_action`) while the refresh drew
the button states (`en_groups`) first, a colour tile would flash dark -> light-blue -> dark -> light on a tap (release
frame = the pressed image of the old state, next frame the new state). So `en_action` runs first in all three page
refreshes (`fs_enter`, `fs_enter2`, `fs_enter3`) and the tiles act at the touch-down.

**Touch classes** (`fs_touch`, panel task; the KV block is the only state it shares with the display task):
* P (press): check boxes, colours, MASTER PLAYER, the other page's tab, values, MY TAG's tags / AND / OR / (i) /
  column tabs: pending at the touch-down, never a pressed look.
* H: -RESET: pressed while held, its long press as in section 21 (111 panel ticks).
* N: the shown page's own tab (option 0 on BPM KEY, 21 on MY TAG): pressed (state 3) while held, no action.
* S: the stars: the rating under x from the touch-down (0 left of star 1 = x < 317, else (x - 317) / 66 + 1, at most
  5; y ignored once the touch began on the bar), shown live (`K_STARV`), sent once at the release when it differs from
  the touch-down's (`K_SR0`) - the MK2's RATING CHANGE while dragging, ENTER at the end.
* K: the key strip / keypad buttons (owner 3: every touch at y >= 317 while a value is open on the BPM KEY page): the
  button's pressed image while the finger stays on it, its action at the release on it (`K_PEND` -> `ea_key`).

MY TAG's column tabs take the whole tab: the open one toggles its tick, another opens (its tick as it is).

**The key strip / keypad.** The MK2 shows its strip panel (root record 1, descriptor 0x095c2f94, class 0x092671dc, 33
nodes, (0, 317)-(800, 480)) with the panel's vt+0x60 and flips its two pages with nodes 13 (keypad) / 31 (key) vt+0x14;
FUN_0952b818 hides it. It is ported as the Filter screen's 4th panel P4 (after P3, flat: no shift, its own transparent
pixels black), placed below the dialog layer; `en_strip` (end of `fs_enter`) shows / hides it by vt+0x60, picks the page
and sets each button's image (normal / pressed, the MK2's tables 0x0952ba5c / 0x0952ba6c read from the firmware: STK_KP
/ STK_KEY touch rectangles, SIMG_1..4 images); `fs_exit` (the screen's exit entry) hides it when the screen goes. MK2
semantics (case 0x101f, FUN_09516c06):
* BPM: digits c 1..10 = 0..9; the first digit after the open starts a new number; with three digits shown the 4th
  replaces the last; backspace (c 28) /10 and continues the number; a number 40..500 is taken at once (MASTER PLAYER
  off, sent); 0 shows empty; CLOSE (c 29) drops a number not taken.
* ±%: 0..6 taken (sent when it differs; MASTER PLAYER as it is); 7 8 9 grey and the backspace hidden: nothing.
* KEY: c 1..12 the key (F_KEY = 2c major / 2c - 1 minor, the firmware's own numbering), MASTER PLAYER off, sent; the
  strip stays open; c 0 MINOR / MAJOR flips the page (MINOR shown when F_KEY is odd at the open).
* Touching the open value again: it stays; another value: switched; any other tile, BACK, a tab, RESET, MASTER, the
  stars: closed (and the tile acts). Rotary turn and push on the BPM KEY page: nothing on the MK2 (section 25 adds the
  rotary on the open keypads); MY TAG keeps the rotary for scrolling its tags.

**Images.** States never shown alias a kept state's image (6-state tabs {2:0, 4:0, 5:1}, MASTER {2:0, 3:1, 4:0, 5:1},
4-state {2:0, 3:1}, 5-state {1:0, 4:3}, 8-state column tabs {4:0, 5:1, 6:2, 7:3}, the stars' pressed bar {1:0}): 79 page
image entries (63 distinct MK2 ids, build-asserted = ALIAS_EXPECT) are not imported; the strip adds 83 (keys, MINOR /
MAJOR names, keypad digits, grey 7 8 9, CLOSE, backspace, the panel art). The dropped images were mostly ids shared
between the pages, stored once, so the saving is small. The code area (`AREA_END`) is 0xb000 bytes.

**Checks.** `src/verify_touch.py` (in the Filter make.sh and the Combined make.sh after verify_info): [press] / [nav] /
[stars] / [coltab] / [strip] / [keypad] / [states] + [alias] / [panel] / [info] on the standalone build and on the
Combined chain. `verify_strips` [nodes] accepts exactly the aliased nodes (syms ALIAS).

**The push must clear its key stage.** `fs_push` clears its key-table entry's stage (`@(8, entry)`; the stock handlers
do, FUN_08db20aa): the dispatcher FUN_08db2046 calls a key's handler on every UI pass while its stage is not 0 and the
state machine FUN_08db1f82 never clears it at the release. Without the clear, as soon as BACK left the screen the
handler would run in browse mode and chain to the stock push: the browse list's cursor track would load. `fp2_ret`
clears the stage; verify_touch checks it in UI modes 11 / 12 / 13.

**The info area under the strip / keypad.** The 700 draws the player-info area's overview waveform with its cue markers
and position (track loaded) and its red message ("Not Loaded.", E-8305 ..., no track / load error) as display-plane
objects in front of the GUI tree, so they would show through the strip / keypad. The NXS2's mechanism hides them:
* All three players keep the info area in plane objects built by the per-frame info refresh (700 FUN_08dbced6(0x249),
  MK2 FUN_09529ba6(0x497), NXS2 FUN_1c00849e(0x331)) and have one destroy-all (700 FUN_08dbd928, MK2 FUN_0952a778,
  NXS2 FUN_1c008e30) that their screen manager calls in display mode 23. The MK2 (FUN_0952a9ea, 0x0952aa0c /
  0x0952aab6) and the NXS2 (FUN_0e51d2aa, 0x0e51d2c8 / 0x0e51d33c) call their destroy-all first in every strip-show
  apply. The NXS2 also gates its screen manager on the strip type (state+0x26bc = 0x0e5ba95c): the info panel is not
  shown again (0x0e524998) and the info refresh not run (0x0e524a92) while the strip is open; the MK2's screen manager
  (= the 700's shape, 0x09553b72 / 0x09553c0e) has no such test, so its refresh may rebuild the objects on its next
  pass.
* On the 700: `en_strip` calls FUN_08dbd928 first on every apply while P4 is open; the screen manager's refresh-phase
  pool word 0x08dd2e6c (stock FUN_08dbced6, loaded only at 0x08dd2e20) points at `ia_ref`, which returns without the
  refresh while K_VIS is set AND the UI mode is 11 (the BPM KEY page), else jumps to FUN_08dbced6. The UI-mode test
  makes it impossible to stay suppressed off the page. The NXS2's apply gate (its info panel not shown again) is not
  needed: nothing hides 0x249 on the 700, P4 covers it in the GUI tree. Closing (every path clears K_VIS) lets the
  next refresh rebuild every object (the destroy-all reset their cache keys).
* The pool word 0x08dd2e6c is a stock site this stage patches (listed in the Combined build's site census).
* `verify_touch` [info]: the stock refresh phase FUN_08dd2c0e(_, 1) run through the real pool word: no info refresh
  with the strip or either keypad open, the destroy-all at the show and at every apply while open, never while closed;
  the refresh back after CLOSE, a tile, MASTER, the MY TAG tab, BACK (at once: the UI-mode test, before fs_exit), RESET,
  fs_exit; K_VIS forced 1 in ten other UI modes: the refresh runs.

## 25. The rotary on the BPM / ±% keypads; the info view and the MY TAG page drawn once per read

**The rotary: an addition to the stock behaviour.** Neither stock player turns a value on its BPM KEY page; both keep the
numeric keypad (MK2 keypad record 1 via FUN_0952a9ea, types 1 / 2):
* the rotary dispatcher (MK2 FUN_0951ba48, NXS2 FUN_084d23e0) calls the mode function (MK2 FUN_09519bbc, NXS2
  FUN_084d03e0; MK2 browse state word 0x0da74be4, jump tables MK2 0x09519c2c / NXS2 0x084d0450);
* state 8 (the BPM KEY page) returns r14 = 0 (MK2 0x09519d2e, NXS2 0x084d0552) -> case 0 = the browse cursor
  (MK2 FUN_09510528): nothing visible on the page;
* state 9 (MY TAG) -> mode 10 SCROLL_FILTER (MK2 FUN_09510b44, NXS2 FUN_084c7124): the tags scroll (ours: `fu_scroll`);
* mode 9 FILTER INPUT CHAR CHANGE (MK2 FUN_09510cec, NXS2 FUN_084c71cc, 14 positions) is not reachable from these
  states; the push (MK2 FUN_0951c4b0) does nothing in states 8 / 9.

So the keypad stays (as stock) and the rotary works on top of it, only while a keypad is open:
* UI task: `fs_rot` (the CURSOR_UPDATE wrapper on FUN_08db20da, literal 0x08dcf78c) in UI mode 11 takes the turn
  delta word 0x0ba397f0 (cleared) and adds it to K_ROTN (KV+0x34, single writer); mode 13 (info view) swallows it;
  mode 12 (MY TAG) scrolls as before. The push stays the stock "nothing" (`fs_push`).
* display task: `en_action` first takes K_ROTN - K_ROTSEEN (KV+0x38, its own) as one step count per refresh:
  BPM keypad open (F_EDIT 1): BPM = the value taken (F_BPM / 100) + steps, clamped 40..500 (the keypad's range), shown
  and taken at once (K_SHOWN, K_FRESH = 1: the next digit starts a new number), MASTER PLAYER off (sent with the BPM)
  as a typed BPM; ±% keypad (F_EDIT 2): ±% + steps clamped 0..6, sent only when it changed; closed / the key strip /
  the info view: dropped (turns made while closed are never applied later).
* One rotary report moves the BPM by the 700's own delta scaling of 0x0ba397f0 (3 clicks = +15 BPM, 1 click = 1 BPM).
  A '1' typed then one click gives 145 (the next digit starts a new number). ±% steps by 1 and clamps at 0 and 6. The
  push and a closed keypad do nothing.

**The MK2 draws the info view and the MY TAG page once per read.** Its browse task reads the whole page into a
settings record and hands it over in one message: FUN_0929d188 (tab 4) memsets the record, FUN_0929e33c reads the
columns, FUN_0929e47a (x4) each column's tags, FUN_0929e71a sends it (SendFilterSettingData_MyTag, a 0x8e4-byte copy);
its display task never sees a read in progress. If our text nodes pointed straight at the buffers the browse task
fills (INF / INF_COL, MT_COLS / MT_ITEMS), every frame during a read would show whatever was half-written: the 700's
text nodes keep a string pointer and the screen manager redraws the panel every frame (FUN_08dd2c0e phase 0 -> panel
vt+0x60 0x08d1eb70 sets root +0x58 = 1). So the 700 does it the MK2's way:
* info view: `mt_info` (browse task, sub 12) writes staging buffers INF_STG / INF_COLSTG (INF_COL = INF + 0x600 likewise);
  `en_itext` copies them (408 words: names + colours) and the 4 column names (INF_CN) in one pass when MT_IGEN changed,
  and only when no request is in flight (F_BUSY 0: reopening the view during its read would otherwise take the staging
  that `mt_info` had just cleared); the nodes point at INF / INF_CN only.
* MY TAG page: MT (the browse task's working copy, 0x380 B) has a display-owned shown copy MTV; `mv_take` (display
  task, called first by `en_mtext` and `en_itext`) copies the whole block in one pass when MT_GEN or MT_IGEN differ from
  the copy's and F_BUSY is 0 (only the display task posts the page's requests, so no read can start during the copy).
  Everything shown or acted on reads MTV: `en_mtext` (names, on colours, the SHADOW snapshot, NCOL / N / TOTAL and the
  scroll bar), `gb_col` / `gb_c1` / `gb_and` / `gb_or` / `gb_page3` (tile states), `ea_tick` / `ea_crit`; a tag tap
  takes its id and its column from MTV (`mr_items` records the column it read, MT_RTAB 0x360; MT_R_ITEM carries the
  tag's id, `fm11` sends it as is), so a tap during a read toggles the tag that is shown; `fu_scroll` (UI task) clamps
  to MTV's TOTAL (a read in flight clears MT_TOTAL first: a turn then would be dropped). MT_TAB stays MT's (the display
  task's own; the tab is lit at the touch-down, the new column's tags follow when its read is done, about one frame).

**Checks.** `verify_info`: [once] for the info view (the shown buffers sampled at every server call of `mt_info`,
unchanged; then one pass; node pointers on INF_CN / INF only; the view reopened during its read: nothing taken), the
rotary cases, and [mytag]: `mt_read` with a display refresh (`en_mtext`, nested) between every two of its server calls,
F_BUSY set as `en_post` sets it - open, a finished read waiting + a read in flight, column switch (incl. a column without
tags), 8 tags top / scrolled to 6, a tag turned on: copy, snapshot and text nodes untouched during the read, the whole
block taken in one refresh, 10 names set once and none at the next, every node pointer in MTV never MT, MT_RTAB / N /
SHADOW, the scroll bar; `fu_scroll` with MT_TOTAL 0. `verify_touch`: tag taps / column ticks / state sweep on MTV, the
tag's id and column from the shown copy while MT is cleared.

**What the screen shows.** The info view's first visit shows the headers with empty rows, then all rows in one step; a
second visit shows no intermediate frame. MY TAG: a scroll turns the old list into the new list in one step. A column
switch lights the tab at the touch and shows the new tags one frame later, never mixed. The first open after boot is an
empty page, then the full page (nothing read yet).
