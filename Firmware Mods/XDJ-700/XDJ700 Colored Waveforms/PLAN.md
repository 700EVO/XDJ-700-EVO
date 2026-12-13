# XDJ-700 color waveforms: reverse-engineering reference

This file collects the facts about the stock XDJ-700 v1.15 firmware, the XDJ-1000MK2 1.45 and the CDJ-3000 that the code
in `src/` relies on. The code and its comments hold the per-stage details. This file holds the background: what the
stock firmware does, why each hook sits where it does, and which values were measured.

Conventions:

* Addresses are from the decompressed stock XDJ-700 v1.15 app (base `0x08000000`, SH-4) unless they are marked MK2
  (XDJ-1000MK2 1.45).
* `FUN_xxxxxxxx` names are decompiler names of the stock functions.
* "Stock" means unpatched firmware.

## 1. What the mod does

The 700 shows blue waveforms. The mod adds the MK2's color waveforms and the CDJ-3000's 3-band waveform.

| WAVEFORM COLOR | Byte 10 of the settings block | Detail / PERFORM data | Overview data |
|---|---|---|---|
| BLUE | 1 | stock mono data, drawn with the MK2's blue look | PWV4, drawn in MK2 blue |
| RGB | 3 | PWV5 | PWV4 |
| 3Band | 4 | PWV7 | PWV6 |

Three views are patched: the main detail waveform (also the KEY SHIFT view), the PERFORM waveform and the overview.
Each view falls back on its own: 3Band, then RGB, then the stock blue (section 5.4).

The mod is built from the stock app in seven stages (`make.sh`):

1. `build_rgb.py`: detail RGB cave, 3-band far page, shared RGB body, tag checks.
2. `build_toggle.py`: WAVEFORM COLOR getter and setter, 3Band clamp fixes, settings-record hooks.
3. `build_overview.py`: overview (RGB, BLUE, 3Band).
4. `build_perform.py`: PERFORM waveform entry, config and finish.
5. `build_2ex.py`: dead page reservation (section 6.8).
6. `build_link.py`: color over LINK, LINK track settings, ANLZ tag cache fix.
7. `build_mysettings.py`: BROWSE > MENU > MY SETTINGS > [WAVEFORM COLOR].

## 2. Analysis tags

rekordbox writes the waveform data into the analysis files next to each track.

| Tag | File | Content | Header | Entry |
|---|---|---|---|---|
| `PWV2` / `PWAV` | `.DAT` | mono overview | | |
| `PWV3` | `.DAT` | mono detail: height + 3-bit brightness | | 1 byte |
| `PWV4` | `.EXT` | RGB overview, 1200 columns | `0x18` (tag size `0x1c38`) | 6 bytes |
| `PWV5` | `.EXT` | RGB detail, about 150 columns per second | `0x18`, big-endian | 2 bytes |
| `PWV6` | `.2EX` | 3-band overview, 1200 columns | `0x14` | 3 bytes (low, mid, high) |
| `PWV7` | `.2EX` | 3-band detail | `0x18` (`00000003, ncols, 0096 0000`) | 3 bytes (low, mid, high) |

PWV5 entry, as a big-endian 16-bit word `v` (the MK2 keeps it byte-swapped in RAM):

```
red   = (v >> 13) & 7      green = (v >> 10) & 7      blue = (v >> 7) & 7      height = (v >> 2) & 31
RGB565 = (v & 0xe000) | ((v >> 2) & 0x0700) | ((v >> 5) & 0x1c)
```

The column count in each header is a big-endian 32-bit value. Tracks longer than 7.3 minutes have more than 65535
columns, so the swap must handle all four bytes.

The stock mono flow has a different shape: the detail data is 200 columns of `[height, shade]` (height 5 bits, shade
3 bits, shade = brightness) plus 50 two-byte overview entries.

Real data (3027 analysis sets, a test stick and a 3000-track rekordbox export):

* PWV5 = PWV3 + 1 columns in 31 sets. PWV7 = PWV3 + 1 in 37 sets and PWV3 + 75 in one set.
* PWV4 and PWV6 always have 1200 columns. Headers are always 24 and 20 bytes. No tag was all zero or truncated.
* So the detail refresh accepts a column count within `NEAR = 2` of the PWV3 count. The MK2 draws PWV5 with no count
  cross-check.

## 3. The stock firmware: what already exists

### 3.1 The 700 already holds the color tags

* The 700 has no code that names `PWV5`, `PWV4`, `PWV6` or `PWV7`, and no MK2-style `dbcl_GetSpecifiedAtomInfo`
  (MK2 `FUN_0929626c`).
* The stock `.EXT` loader (`FUN_08d10dc8`) still mallocs a copy of every tag it does not understand and lists it in the
  USB analysis context. `ctx = *(0x09826be4)`. The list is at `ctx + 0x13b8`: `u32 count` (at most 32), then 16-byte
  entries `{fileoff, tag, size, ptr}`. `ptr` is the raw tag: fourcc, big-endian header length, data at `+0x18`.
* Index `i` of the PWV5 data lines up 1:1 with index `i` of the 700's own detail buffer.
* Path and reader: `FUN_08d08e04(..., fileType)` builds `PIONEER/USBANLZ/.../ANLZ%04X.<ext>`; the tag reader is
  `FUN_08d02e18(file, extStr, ...)`. The extension strings `DAT` and `EXT` are UTF-16 at `0x080b49c0` and `0x080b49c8`.
* The list is not stable during a load: the stock code clears it (`FUN_08d0510e`, a memset) at load start while the old
  waveform request is still the current one, rebuilds it, clears it again and copies it back with `FUN_08d04928`
  (count 4, 0, 4). Only then is the new request installed. A renderer that reads the list on every frame sees an empty
  list in these windows. This is why the renderers cache the data per request (section 5.1).
* The stock 700 never asks a LINK source for color data (section 6.1).

### 3.2 The waveform request

`WF_REQ = 0x0c0ce408` is the waveform request that the renderers draw.

| Offset | Content |
|---|---|
| `+0` | key word 0 (see the deck key below) |
| `+4` | rekordbox id |
| `+8` | a recycled slot (part of the cache key) |
| `+0xc` | the per-track PWV3 object (its `+0` is the column count) |
| `+0x10` | its column count |

* The builder is `FUN_08dc7c1a`. It reads the deck's track key at `0x0a8be60c` and is the only writer of `WF_REQ+0/+4`.
  `FUN_08dc7c7c` installs the request.
* The deck key is `{word 0, id}`. Word 0 is `0x000103pp`, where `pp` is the source player: `0x00010300` own media,
  `0x00010301` player 1 over LINK.
* The deck key changes when a track is loaded (about 0.56 s after the push, before the title). The request follows
  1 to 5 s later. A reload of the same track changes neither.
* The MK2 builds its request (`FUN_09543a1a`) from the deck's current track and reports it only when that track's data
  is in. The 700's `FUN_08dc7c1a` is the same routine. So `reqstale` ("`WF_REQ+0/+4` differs from the deck key") is the
  MK2's rule: the overview is black until the request is the deck's track.
* TRACK SEARCH (the previous / next buttons) is the hard case. The deck key moves first, then the stock mono buffer
  (`MONO_BUF`, part of the overview's cache key) switches, and the request last. The stale test must therefore run
  once, before the mode dispatch (`ovb4`), so nothing is built or painted from the previous request.

### 3.3 The three rasterizers

The pixels are written by plain CPU code into work bitmaps. A 2D engine and DMA then composite them onto the screen.
Watching the destination only ever shows the DMA copy. Watching a pixel of the source bitmap leads to the rasterizer.

| | XDJ-700 v1.15 | XDJ-1000MK2 1.45 |
|---|---|---|
| detail rasterizer | `FUN_08dc39b6` | `FUN_095345da` |
| waveform struct | `0x0ba3c050` | `0x0da7b920` |
| count / flags ptr / `[height, shade]` ptr / work buffer | `+0` / `+0x2ee10` / `+0x2ee18` / `+0x113a0` | identical offsets |
| buffer filler (PWV3 to `[height, shade]`) | `FUN_08db4b5e` | first half of `FUN_0952257a` |
| RGB branch | none | taken when `*(0x0e328c68 + 0xc) == 1`; PWV5 from `*(0x0e328c68 + 0x1c)` |
| PERFORM rasterizer | `FUN_08dc2754` (called from `FUN_08dc217e`) | `FUN_095320d4` |
| overview rasterizer | `FUN_08dbc230` | `FUN_095290f2` |

So the MK2's detail renderer is the 700's renderer plus one branch. The two builds have different code layouts. Compare
them by structure, not by address.

**MK2 RGB branch, per screen column.** The window is the entries `[s, s + n)` with `n = 1 << (4 - zoom)`.

1. Pick the entry with the largest PWV5 height `h5` (the first one wins).
2. `height = max(1, h5 * 3 >> 1)`, so 0 to 46 rows of 55.
3. The color is the RGB565 value from section 2.
4. Rows above the bar get the grey ramp `rgb(k, k, k)` with `k = 55 - row`. Rows flagged 8 and 16 keep the stock orange
   `0xb300` and grey `0x3186`.

The mirror copy, beat grid, needle and cue markers are drawn afterwards by shared code.

**Detail hook (stage 1).** The literal `0x08dc3d94` (detail palette pointer `0x0e736150`, loaded only at `0x08dc3b7e`)
points at the cave. `0x08dc3b80` becomes `jmp @r4` with the displaced `shll r8` in the delay slot. The stock 55-row loop
head is `0x08dc3b9a`; its exit is `0x08dc3bfe`. Fallbacks go to the config's blue column `blue_fast` (far page), which
draws the stock loop's rows and leaves to the exit. The finish that re-executes the displaced instructions and jumps back
to the loop head stays in the cave as the reference route (`verify_blue.py`).

**PERFORM (stage 4).** The stock bitmap is 504 x 72 at (116, 64), 50 rows, bottom aligned, no mirroring. The hook is the
literal `0x08dc2a18` (palette `0x0e735fa8`, loaded at `0x08dc2922`) plus `0x08dc2924` (`shll r7` becomes `jmp @r6`). The
loop head is `0x08dc2942` and the exit is `0x08dc29a6`. `PERFORM_ROWS=55` (default) draws the upper half of the detail
waveform into the same bitmap (55 rows from row 70, work offset `0x113a0`, height clip 55 at `0x08dc2902` / `0x08dc290e`,
grid-mode beat lines 71 rows at `0x08dc2b0c` / `0x08dc2b36`, playhead rows 0 to 70 in the line loop `0x08dc2d6e`).
`PERFORM_ROWS=50` keeps the MK2's own 50-row layout.

**Overview (stage 3).**

* The 700 overview draws 500 columns of `[height, shade]` with the palette in RAM at `0x0e7355e0`. It ends with
  `FUN_08c2c984(handle)`, the bitmap flush. The address of that call is the literal `0x08dbc5c8` (loaded only there).
  The hook points that literal at `ov_wrap`. `ov_wrap` repaints the bitmap (base and width come from the caller's frame,
  because the stock code holds the bitmap locked) and tail-calls the real flush.
* The MK2 pipeline: raw PWV4 (1200 x 6 bytes) to `FUN_094ec12c` (9-byte normalised entries), then `FUN_094ebc4a`
  (decimate 1200 to 600 by picking the larger height, pack `[u16 outer color][u16 inner color][u16 heights]`, normalise
  quiet tracks), then `FUN_095290f2` (500 columns, column `c` uses entry `floor(6c / 5)`, bottom aligned; rows below the
  inner height get the inner color, rows below the outer height the outer color).
* The conversion block `0x094ebc4a..0x094ec3f0` (`0x7a6` bytes) only calls compiler-runtime helpers that are
  byte-identical in the 700 (memset `0x08e1d954`, memcpy `0x08e1d2e0`, divide `0x08e1c094`) plus malloc / free. It is
  transplanted unchanged to `0x080fd002`. malloc and free are bump-allocator shims over the unused RAM at `0x09400000`.
  This gives MK2-identical colors.
* The stock 700 overview colors are the table at `0x08e62684` (`42d3 42d3 42d3 42d3`, then `6d1e 6d1e`: body and peak).
  It is a data-ROM copy referenced by RAM address.

### 3.4 3-band (CDJ-3000 scheme, Ruby MK2)

The 3-band look comes from the CDJ-3000 and the Ruby-modified XDJ-1000MK2 firmware. Details are in `3BAND_WAVEFORM.md`.

* Detail and PERFORM: per screen column take the largest scaled height of each band over the zoom window. The envelope
  is the largest of the three. Row `r` gets `COLOUR8[(low > r) << 2 | (mid > r) << 1 | (high > r)]`.
* `COLOUR8` (RGB565, index = low << 2 | mid << 1 | high): `0x0000`, `0xffff` (high), `0xfd20` (mid), `0xff9a`,
  `0x02bc` (low), `0xd6ff`, `0xb341`, `0xf75a`.
* The scale table `data/band_scale_256.bin` maps a band byte to a height 0 to 46 (the same for all bands).
* Overview: stacked, not masked. Per column three cumulative heights are drawn bottom-up: low in `0x02bc`, mid in `0xfd20`,
  high in `0xffff`, black above. The overview heights are `SCALE34 = scale * 34 / 46`.

### 3.5 The MK2's blue look

The stock 700 draws the area above the bar black. The MK2 draws a blue gradient. The stage 1, 3 and 4 patches copy it.

* Detail: the palettes are equal (`0x0e736150` is the MK2's `0x13bcad7c`). Rows above the bar get the color of the RGB
  packer `FUN_08db6cd4` called with `(0, 55 - row, 110 - 2 * row)`. The 700 calls it with `(0, 0, 0)`. The patch site is
  `0x08dc3bde`.
* PERFORM: `(0, 50 - row, 100 - 2 * row)`, MK2 `FUN_095320d4` at `0x0953270c`. The patch site is `0x08dc2986`.
* The packer is integer-only and depends on `k >> 2` only. So both screens look the color up in the 14-entry table
  `GRAD14` (`GRAD14[k >> 2] = pack(0, k, 2k)`) instead of calling it. `blue_fast` (both screens' blue column) reads the
  same table through the detail site's literal. The Tweaks stage MONO rewrites that table (and
  `BLUE1`, `BLUE2`, three palettes) at run time for another base color.
* Overview: the MK2 draws BLUE from the same converted PWV4 table as RGB. It takes the colors from two 8-entry blue
  ramps (MK2 literals `0x09529404` outer, `0x09529408` inner), indexed by `(entry byte 4 >> 1) & 7`. `ov_wrap` paints
  those ramps, read from the MK2 app.

## 4. The WAVEFORM COLOR setting

### 4.1 The value

The value is byte 10 of the 32-byte settings block in `PIONEER/DEVSETTING.DAT`:

```
78 56 34 12 | 01 00 00 00 | 01 01 03 01 | 01 01 00 00 ...        defaults, same on the 700 and the MK2
                            [8][9][10][11]
```

* `[9]` is the overview type. `[10]` is the color: 1 BLUE, 3 RGB, 4 3Band. `[13]` is the CDJ-3000's WAVEFORM CURRENT
  POSITION (1 CENTER, 2 LEFT).
* File layout: `0x8c` bytes, a `0x60` header with three 32-byte strings, a length word, the 32 data bytes, then a
  CRC-16/XMODEM over the data. Byte 10 is at file offset `0x72`. The readers check only the length fields and the CRC.
  The header strings are ignored.

### 4.2 How the MK2 and the stock 700 handle it

MK2 chain: the USB mount message `0xb` runs `FUN_094d1e28`, which stores the block per device with `FUN_094fa206(0, 3, buf)`
(`0x0c7b6f04 + idx * 0x124 + 0xd0`) and copies bytes 8 to 11 into the table at `0x0c7a49d4 + idx * 0x414 + 0x29c`.
`FUN_09445274(player, slot)` returns that table byte. `FUN_09543a1a` stores `(byte == 3)` in `0x0da64354`, the gate that
makes the detail loader take the color data. The overview gets it through `FUN_0954756a` (flags at `0x0e341450`).

MK2 setter `FUN_094454f8(player, slot, value)`:

1. Write the value into byte 10 of the live per-player block (`0x0c7b6f04 + player * 0x124 + 0xd0 + 10`).
2. Set `flag |= 8` in the device table entry.
3. If the request struct is idle (`+0x3c == 0xff` and `+0 == 0`), put player and slot into it and post event `0x1000` to
   the settings task. The task applies the block to the per-device table (what the renderers read) and writes
   `DEVSETTING.DAT` with `FUN_0956f782`. Mount reads it back with `FUN_0956f536`.

The MK2's SHORTCUT page BLUE / RGB buttons run `FUN_094454f8` at once, with no confirmation (see `SHORTCUT_PAGE_MK2.md`).

The stock 700 has the identical routines, but nothing calls them:

* The mount handler is `FUN_08d7aca4` (message `0xb`). It keeps bytes 8 to 11 at `0x0a8be6a8 + idx * 0x3fc + 0x290`. This
  player's byte 10 is `DEVSET_COLOR = 0x0a8be93a`. The live USB block byte 10 is `0x0a8d022a` (SD: `0x0a8d024a`).
* Setter: `FUN_08cfac26(player, slot, value)` (twin of `FUN_094454f8`). It checks validity with `FUN_08cfaa94`, clamps the
  value, sets `flag |= 8` at `0x0a8be6a8 + player * 0x3fc + slot * 0xa4 + 0xa0`, and posts `0x1000` through the request at
  `0x0ba34c7c` (`+0x3c` / `+0x40`) and `0x08e009ac(*0x0a8bcde8, 0x1000)`.
* Settings task side (`FUN_08d97fb4`): get block (`FUN_08d9cde0`), apply `FUN_08d9a74c` (compares the block with the
  stored block, copies bytes 8 to 11 into the table, slot 3 goes to `0x0a8be93a`), write `FUN_08de5a4e` (the `0x8c`-byte
  file). The reader is `FUN_08de585e`.
* The stock firmware never writes `DEVSETTING.DAT` on a menu change by itself.
* Two stock clamps refuse 3Band. The import validator `FUN_08cfa870` accepts only {1, 2, 3} for byte 10 and turns
  anything else into 1. The setter has the same check at `0x08cfac96`. Stage 2 changes the unused `cmp/eq #2` to `#4` at
  `0x08cfa8c8` (validator) and `0x08cfac96` (setter), so 4 is accepted. Value 2 is unused.

### 4.3 The 700's getter and setter (stage 2)

* `wc_get` (`0x080fc300`) returns 0 BLUE, 1 RGB, 2 3Band from `DEVSET_COLOR`.
* `wc_set` (`0x080fc314`) runs the MK2 sequence: own player number (the stock routines' expression, table `0x0a8be54c`:
  `+0x98 == 1` or `+0 == 0` gives `+0x9c`, else `+0`), then `FUN_08cfaa94(player, 3) == 1`, then
  `FUN_08cfac26(player, 3, 1|3|4)`. With a stick it writes nothing itself. The stock task writes the file.
* Without a stick (the ready check fails) the value goes straight into `DEVSET_COLOR`. It lives in RAM until a stick is
  mounted and its `DEVSETTING.DAT` is imported over it. This lets the color be chosen for LINK tracks.
* After the stock call the setter sleeps (`dly_tsk` at `0x08e0335c`, 2 ticks, at most 25 times) until the table byte
  equals the value. The screen redraws only once after the commit, so the waveforms show the new color when the menu
  closes. It gives up silently. It returns 1 when the stock routine took the value, 0 otherwise.
* The import (`FUN_08d7aca4` to `FUN_08de585e`) writes the stick's `DEVSETTING` into the live block (`0x0a8d0220+`) and
  the per-device table (`0x0a8be938+`) within the same second. The menu and the renderers follow every import without
  extra code.
* Only the USB slot (3) is saved. A player with no stick reads BLUE (table byte 0).
* No player copy: the player keeps no color of its own. Every boot starts BLUE and the stick decides at mount, as on the
  MK2. The flash settings record is hooked (`wc_pack`, `wc_unpack`) only to keep byte 5 whole (bit 6 is PHASE METER
  STACKED, bit 7 is GATE CUE). The stock packer rewrites byte 6 bits 1 to 3 with the player number, and the stock
  settings task repacks the record every 313 loop passes and at LINK join and leave. A color copy would therefore
  follow the stick with a lag instead of the last pick.

### 4.4 MY SETTINGS (stage 7)

The stock popup (BROWSE > MENU > MY SETTINGS):

* The row list `L` is at `ctx + 0x1a980`. Row slots are at `+0x118 + k * 0x10c`: `{style, attr, 0, UTF-16 text}`. Attr
  `0x63` is an action, `0x463` greyed, `1` a sub-list, `100` an option, `0x5e` the current option.
* Sub-list state: `ctx + 0x69fc`, `ctx + 0x6a04`, `ctx + 0x6a00`.
* BACKGROUND COLOR flow: push on its row sets `0x69fc = 1` and re-renders (`FUN_08b93862` runs the builder
  synchronously: title plus the color names, current one ticked), then `0x6a04 = 2` and `0x6a00 = row`. The rotary only
  moves the widget. Pushing an option applies it, shows message `0x7b` ("Your settings have been saved to USB/SD",
  `FUN_08cfc2a2(0x7b, 5000)`), sets the state to 0 and re-renders, which closes the popup. BACK closes it too.
* There are three hook points. Each is the only load site of its pool word: `0x08b8afe8` (main list shown), `0x08b91828`
  (popup push `FUN_08b8ca40`, sub-event 10 of `FUN_08b90d64` only), `0x08b998d0` (builder `FUN_08b8a9f0`).
* The stock select handler `FUN_08b8cc3a` must never see a push on our row. If it does, the commit glitches.

The engine in `lib/xdjtools/ms_engine.py` hooks one level higher than the select handler, so pushes on its rows never
reach `FUN_08b8cc3a`:

* `ms_show` (pool word `0x08b8afe8`) appends our rows behind the stock rows, with attr 1 and BACKGROUND COLOR's style.
* `ms_push` (`0x08b91828`) takes a push on one of our rows (row index and label text both checked) into the stock
  BACKGROUND COLOR entry sequence with our flag. A push on one of our options calls the row's setter, or the stock
  settings routine for the browsed device. Every other push goes to `FUN_08b8ca40` untouched.
* `ms_build` (`0x08b998d0`) builds the option list while our sub-list is open (title `WAVEFORM COLOR`, options MONO / RGB
  / 3BAND, current one ticked) with the stock list builders. Otherwise it calls the stock builder.

The rows follow the browsed device: browsing a LINK player's stick reads and writes that stick's `DEVSETTING`. The files
`MYSETTING.DAT` and `DEVSETTING.DAT` use CRC-16/XMODEM over magic to end minus 2. The engine's behaviour in full is in the
docstring of `ms_engine.py` and in `XDJ700 Tweaks/docs/MYSETTINGS_ENGINE.md`.

### 4.5 The color of the track on the deck

The renderers do not read `DEVSET_COLOR` directly. They read through the pointer `TRKCOLP` (`0x080fc008`):

* For own media `TRKCOLP` points at `DEVSET_COLOR`. A MY SETTINGS pick applies live.
* For a track loaded over LINK it points at `TRKCOL` (`0x080fc00c`), the color the source's media sends (section 6.7).

The TRK block sits in the detail cave header, so it starts initialised: `TRKCOLP` `+8` (u32), `TRKCOL` `+0xc`, `TRKPHO`
`+0xd` (0 = own media, 1 CENTER, 2 LEFT), `TRKP` `+0xe` (source player), `TRKS` `+0xf` (source slot: 2 SD, 3 USB, 4
rekordbox), `LCHG` `+0x10`. The Tweaks PLAYHEAD POSITION code reads `TRKPHO` while `TRKP` is non-zero, else its own byte.

## 5. How a renderer decides what to draw

### 5.1 Request-owned color data

The MK2 builds each waveform request with a private copy of the color data and a color flag. The renderers only read
the flag. There is no timer.

The mod does the same:

* The stock tag list is read once per new request. The cache key is `(WF_REQ + 8, PWV3 object, its column count)`.
* On a new key the refresh routine finds the tag, checks it (section 5.3) and copies it into a private buffer (`BUF5`
  for PWV5, `BUF7` for PWV7, `OTAB` / `BTAB6` for the converted overviews). Later calls with the same request draw from
  the copy and never look at the list again. This survives the stock clear-and-rebuild of the list.
* A new request without usable data is blue at once and stays so for that request. The only exception is a LINK
  decision taken without color data: it remembers `MYGEN` and is taken again when `MYGEN` moves (section 6.4).
* One refresh body serves PWV5 and PWV7. It takes a descriptor `{state block, tag, buffer, room}` (`cc_refresh` and
  `band7_refresh` are its two entries). The copy is clamped to the room, and the cached size is what was copied. The draws
  stop there and the stock blue follows.
* The mode byte is read on every call, so a toggle applies at once and the cache stays valid across toggles.
* The state blocks are `CC` (`0x080fff00`, PWV5), `CC7` (`0x080fff60`, PWV7), `OVC` (`0x080fff40`, RGB overview) and
  `OVC6` (`0x080fff20`, 3-band overview). Each holds the key, a state (1 = cached) and the cached tag size.
* The overview additionally keeps a tri-state per request: 0 pending (black), 1 color (repaint from the table), 2 blue
  (no usable PWV4, settled).

### 5.2 `findtag`: which tags belong to the request

`findtag` (far page `+0x1f00`, body in the helper block) returns an entry, 0 (absent: settled) or -1 (pending). It looks
in two places:

* **MYLIST** (the list the LINK stage fills, section 6.4) only for the request whose whole track key it names. Another
  key or an unset owner means absent. This key and count 0 mean pending (the fetch is running). Published means this
  track's entries. MYLIST is not count-checked. Its key is its identity.
* **The stock list** (`ctx + 0x13b8`) only for an own-media request (`WF_REQ+0` byte 0 is 0) whose column count its PWV5
  has, give or take `NEAR`. The stock list names no track. It is the last own-media `.EXT` parse, and a cached own-USB reload
  A, B, A would otherwise show B's data for A's request.

A LINK track's tags come from MYLIST alone. The stock list still holds the last USB track's tags while a LINK track is
on the deck. Taking them left the overview black for good, or drew the previous track's colors and cached them.

### 5.3 Tag checks (`tagok`)

One check is shared by the detail refresh, the PERFORM refresh, the RGB / BLUE overview and the 3-band overview. It is the
MK2's own (`FUN_092cbcc8` for PWV5, `FUN_092cbf56` for PWV4):

* the fourcc matches, the header length is less than the tag length, the count is not 0,
* `count * entry bytes <= tag length - header length`,
* plus what the renderers read: entry bytes 2 (PWV5), 6 (PWV4), 3 (PWV7, PWV6), a header of at least `0x14` inside the
  bytes present, the pointer inside RAM, less than 1 MB present (`TAG_MAX`, 2 MB in a LINK_C2 build), tag length under 16 MB.
* A tag that is not 4-byte aligned is refused (its head is read in words, so an odd pointer would raise an address error).

The checks run on the tag's own header. A capped LINK copy of a long track still passes, and the draws stop at the bytes
present (per column: 3-band, then RGB, then blue).

### 5.4 The fallback chain

Each view falls back on its own data.

| View | Chain |
|---|---|
| detail, PERFORM, KEY SHIFT view | PWV7 (3Band), then PWV5 (RGB), then the stock blue. An unusable tag gives the stock blue once for that request (the MK2's "no real data, so try the blue detail"). |
| overview, RGB and BLUE | PWV4 alone decides, as on the MK2. No usable PWV4 means the stock mono overview, settled. The MK2 converter takes PWV4 as `FUN_092cbf56` hands it (`{count, count x 6, 6, entries}`): 1 to 1200 entries, and more than 1200 are resampled with the nearest-index rule `i = (n * i + 600) / 1200`. |
| overview, 3Band | PWV6 alone decides, as on the CDJ-3000. Any count 1 to 1200 (a short one is zero-padded, entries past 1200 are dropped). All entries zero means empty. Unusable means the RGB path, then the stock blue. |

The CDJ-3000 itself goes 3Band to blue and never uses RGB. The RGB step is kept on purpose.

Black is shown only while the deck holds another track than the request (`reqstale`) and while this track's LINK fetch
runs.

`MYGEN` is read before the lookup, so a publish between the lookup and the settle retakes the decision.

## 6. Color over LINK (stage 6)

### 6.1 Why LINK is blue, and how the MK2 asks

For a LINK track the stock 700 asks the source's dbserver only for mono data (preview `0x2004`, detail `0x2904`). The MK2
asks for color with one request per analysis tag: `0x2c04 (tag, ext)`, answered with `0x4f02` = the tag itself (MK2
`FUN_0929626c`; Ruby's firmware calls the same routine with PWV7 / 2EX). The 700 has the serializer and decoder for
`0x2c04` but no caller. The request does not depend on the player's identity, so a source answers the 700 as soon as it
asks. For an own-USB track the 700 asks its own dbserver the same way, so one fetch serves LINK and USB.

The MK2's per-load message flow (modelled in `link_flow_model.py`), for a source media set to color `c`:

* flag 1, message `0x4b3` (the deck's blue preview with its color flag): `2004` blue preview, then PWV4
  (`FUN_092cb89e`).
* flag `0x10`, message `0x3ff` (cues): `2b04`.
* flag `0x1000` (detail): length unknown means later; 60 minutes or more means no detail; already cached in this color
  means nothing; RGB asks `0x433` for PWV5 (`FUN_092cc320`), and a null answer means "try blue", `0x432`, `2904`.
* A color change of the loaded track: the MK2 sets flag 2 plus `0x1000` for the deck key. The detail is asked again when
  its cache lacks that color.
* The MK2 waveform task is `FUN_094e8874`, its DB task `FUN_0929c0f8`.

### 6.2 Request mechanics

The requests are built exactly as the stock `dbcl_GetParWaveData` (`0x08b775f4..0x08b776b6`) builds its own:

* `F_READY(conn)` returns non-zero when the link is up. `obj = F_ALLOC(0x48)`.
* `F_BUILD(ctx, obj, 0x2c04, 1, [sp] = 0)`. It has a fifth stack argument. Its return value is not the object (the stock
  code saves the object in that `jsr`'s delay slot). `obj + 0x18` = id, `+0x1c` = tag, `+0x20` = ext.
* `F_SEND(conn, obj)` returns 0 when sent.
* `F_WAIT(obj, 0x4f02, &scratch, r7 = &len, [sp] = &buf)`. `F_WAIT` frees `obj`. The reply buffer is a heap block that
  the caller must free with `FUN_08c54d72`.
* The five `F_*` addresses are the pool words `0x08b77828..0x08b7783c`.
* FPSCR PR and SZ are cleared before every call (the stock `sts / lds fpscr` and `and 0xffe7ffff` pattern).
* The reply holds the tag behind a wrapper. The scan looks only at offsets whose 12-byte head `{fourcc, header length, tag
  length}` lies inside the reported length (and below 256). The tag is not 4-byte aligned in the reply, so it is
  byte-copied. A short reply, a head past the length, a reply that does not hold the whole tag, or a tag shorter than its
  own head is a failed fetch (the entry stays zero). Nothing is published in part. A reply is freed on every exit.
* This firmware keeps `MACL` callee-saved, and the caves run at a stock function's entry, so they never use `mul.l`.

The tag slots (`RGBBUF` etc.), the caps and the layouts LINK_C1 and LINK_C2 are in `linklayout.py`. The caps in minutes:
LINK_C1 PWV5 42:46 and PWV7 28:31, LINK_C1=0 PWV7 13:57. LINK_C2 reaches the stock 60:00 stop (`0x08d8ee5e`, `mov #60`) for
RGB and 3Band.

### 6.3 Where the hooks sit

**LINK_SEPMSG=1 (default).** The color comes in separate waveform-task messages, as on the MK2. The detail color (PWV5,
or PWV7 for a 3Band source) arrives in its own `0x433` message before the stock blue detail. The overview color (PWV4,
plus PWV6 for a 3Band source) arrives inside the deck's `0x4b3` blue-preview request. The deck call passes `0x0ba29f40`
and the browse preview passes `0x0ba348ec`; the stock `0x4b3` handler never reads the color flag at `+0x2c`. The MK2
sets it with `mov #1,r6` at the deck call `0x094e89b4`. The cue request `0x3ff` stays stock.

**LINK_SEPMSG=0 (one-list layout).** The entry of the `0x2b04` request wrapper (`FUN_08b75a30`; `r4 = ctx`, `r5` = rekordbox
id) is hooked. It runs exactly once per load, for LINK and USB tracks, including reloads, and before `0x2904`. A hook on
`dbcl_GetParWaveData` would miss every reload: the 700 keeps a per-track cache of the mono waveform and then skips
`0x2904`. The wrapper's one caller is `FUN_08b79aec`. It builds the track key at `sp+0` (`FUN_08cfb35a(msg+36)`) and `sp+4`
(`FUN_08cfb37a(msg+40)`) and calls with `r5 = @(4, sp)`, `r6 = sp+8`. The trampoline pushes nothing, so at the cave
`@r15` is key word 0 and `@(4, r15)` is the id. Word 0 is taken only when `@(4, r15) == r5`, else `0xffffffff`. The
wrapper is skipped for some loads (slot 5, no record, a source that answered `0x2b04` as unsupported).

### 6.4 MYLIST, ownership and generation

`MYLIST` (`0x094ff000`, `0x88` bytes) is the stock list format plus owners. Its exact layout is in `linklayout.py`. In
short:

* The D group (detail) and the O group (overview) each have a state (0 claimed, 4 published), an owner (the whole track key:
  rekordbox id plus key word 0) and a mode.
* Entries are `{fileoff 0, tag, size, pointer}`, 16 bytes each. Tag slots are fixed, so no tag moves when another is
  missing.
* `MYGEN` is bumped at every claim and every publish. A renderer that settled on a fallback without color data
  remembers the `MYGEN` it decided under and decides again when it moves.
* The key is the whole `{id, word 0}`, not the id alone. Ids are per-database numbers. Own USB #7 followed by a LINK #7
  whose fetch was skipped must not show the USB track's colors.
* Every bail of the stock wrapper (no context, `ctx+8`, id 0, no output pointer, no connection, link not ready)
  publishes an all-zero list, so a LINK overview never stays black until the next load.
* Each tag is fetched on its own. A failed PWV5 does not skip PWV4, PWV7 or PWV6. Only a failed alloc or send (the link,
  not the tag) ends the fetch.
* `MYGEN` is also bumped at the fetch start, so a cached LINK reload C, P, C shows black (the MK2's pending blank) and
  then color.

### 6.5 A color change on the loaded track

The watcher (`wf_body`, called from `wf_retrig`) fires a new request when WAVEFORM COLOR changes. The rules:

* **F1.** The detail is done only while the D group is claimed for (key, color) or, published, holds PWV5 or PWV7. A
  published group with empty entries counts as not done.
* **F2.** A `0x433` reply with its bits at `+0x2c` equal to 0 (nothing fetched) is settled, so `findtag` answers absent,
  not pending.
* **F3'.** One automatic retry per change event: `DREQ` word `+8` is mode `| SETTLED (0x100) | RETRY (0x200)`. A cancelled
  decision earns no retry (otherwise the retry would meet the cancel at every pass).
* **O-F1.** A 3Band O group is done only with its PWV6. Without it the deck's `0x4b3` is sent once more with `OREQ` value 4.
* **O-F2.** The overview block runs before the detail block, so a pass that fires both sets flag 1 before `0x1000`. The
  source's dbserver then sees `2004`, PWV4, PWV6 before PWV7, the load-time order.

### 6.6 The stock dbserver ANLZ tag cache defect (`LINK_ANLZFIX`)

* `FUN_08d02738` is the `0x2c04` tag getter. It asks the cached entry `E` (the lookup result of `FUN_08d043b0`) whether the
  extension is loaded, with `FUN_08d0555a(E, ext)`. It reads the tag from the one working copy `W = cache + 0x478`
  (`FUN_08d02e18`).
* Every load (`FUN_08d08e04`) resets `W` and loads only the asked extension. The copy back (`FUN_08d048de(W, E)`, which
  calls `FUN_08d04928(E, W)`) rewrites `E`'s DAT / EXT regions from `W`, and `E`'s extension slot `i` only when `W`'s slot
  `i` is named.
* So `E` keeps ".2EX loaded" while `W` has no `.2EX` slot. PWV6 and PWV7 come back empty (status 0) after any EXT or DAT
  load of the same track. The MK2 has the identical function (`FUN_0944d11c`).
* The copy back also drops `E`'s tag pointers without freeing them: an edbmalloc pool leak of about 150 KB per 3 reloads.
* The fix replaces two pool words of `FUN_08d02738` (`0x08d02a3c` for `FUN_08d0555a`, `0x08d02a44` for `FUN_08d048de`).
  No stock code byte changes.
* A source without the fix answers a mid-track PWV6 request empty after PWV7, `2004` and PWV4. Only the source's own
  update cures a second switch on the same track against such a source.

### 6.7 LINK track settings

A track loaded over LINK is drawn with its source media's WAVEFORM COLOR and PLAYHEAD POSITION, as the MK2 and the
CDJ-3000 do.

**Where the values come from.** Every player sends its media's `DEVSETTING` block in its CDJ status packet (port 50002,
type `0x0a`): 32 bytes at `0xd0` (USB) and `0xf0` (SD) when the subtype byte at `0x20` is at least 4. The block holds the
magic `12 34 56 78` at `+0`, the color at `+10` and the playhead position at `+13`. rekordbox sends it in its `0x47`
reply.

* The XDJ-1000MK2 sends `0x124`-byte packets, subtype 5, with both blocks.
* An XDJ-1000 (MK1, `0x11b` bytes) sends no block. Its tracks stay BLUE / CENTER, which is right for a BLUE-only player.
* A CDJ-3000 packet is `0x200` bytes. The stock 700 takes it whole, with no length check. Its blocks are valid only when
  the subtype byte is at least 4. Otherwise they are zeroed, and the CDJ-3000's tracks show BLUE / CENTER.
* The stock 700 stores the blocks already: status handler `FUN_08cf6654` and `0x47` handler `FUN_08cfadc2` write the
  player table `0x0a8d0150 + p * 0x11c`, blocks at `+0xd0` and `+0xf0`.

**SYNC** (the MK2's `FUN_094faff8`, `0x094ff922..0x094ffd2a`). The trampoline is at `0x08da1ce0` in the 700's periodic LINK
function: the join right after the MK2-twin 5-word clear at `0x08da1cd2`, before the own-number dispatch on `[sp+0x118]`.

* It visits players 1 to 4 except this one that are present (device record `+0`), have slot state 2 (`+8`) and no pending
  write (`+0xa0` bit 3), slots 3 then 2, plus the rekordbox players `0x11..0x12` and `0x29..0x2c` slot 4.
* It copies block bytes 8 to 11 into the device entry `+0xa4..+0xa7` (`0x0a8be6a8 + p * 0x3fc + s * 0xa4`; color at
  `+0xa6`). The MK2's copy is unconditional. Here it needs the block magic: a CDJ-3000's second block or a zeroed region
  leaves the device entry alone.
* Device entry `+0xa4` (block byte 8) is the media's key notation (stock getter `FUN_08cfa8f0`; 2 selects the other
  key-name table). Copying it is the MK2's behaviour and is kept.
* For the loaded LINK track's source it sets `TRKCOL` and `TRKPHO` on every pass. `LCHG` counts the MK2's "byte 9 / 10
  changed" events. The MK2 posts redraw messages there. Here every renderer reads the color per frame, and the fetch
  brings all four tags on every load, so a source that switches RGB to 3Band mid-track shows 3Band at once.
* It then does the displaced dispatch: target into PR, `r0`, `T` and `r1..r15` as the stock dispatch leaves them.

**LATCH** (the MK2's getter call at `0x094e9e72`). It decides per track which values the renderers use.

* The 700's twin point is `FUN_08cfa48c(desc)`, called at `0x08d8ee82` and `0x08d8eef0`. Three exits of the waveform task's
  `0x1000` path skip it: not a rekordbox track, total time unknown (the request is delayed), over 60 minutes. So the latch
  sits earlier, at `0x08d8ed4a`, right after `FUN_08cfb526` accepted the descriptor `sp+0 = {player, slot, type, 0}` (copied
  from `0x0ba2bc64` at `0x08d8ed18`). The trampoline is 10 bytes, because `0x08d8ed4a` is 2 mod 4.
* Own media (player 0 or this player's number by `FUN_08cfa7d8`'s rule): `TRKCOLP = DEVSET_COLOR`, `TRKPHO = 0`.
* A LINK track: `TRKCOL` is the device entry's color and `TRKPHO` the block's byte 13, each only with the block magic and
  a valid value (color 1, 3 or 4; position 1 or 2). Otherwise BLUE and CENTER (the CDJ-3000's defaults; 3Band is kept
  although the MK2's getter clamps it to BLUE). Then `TRKCOLP = TRKCOL`.
* The latch is idempotent, so a delayed request latches again. A source player that leaves clears nothing: the loaded
  track keeps its color and playhead.

**Race.** The sync (task `Tot_SentinelTASK`) and the latch (`Tot_CueWaveGetTASK`) run at the same priority 6 and can
interleave. The source check and the `TRKPHO` store must not be separated. So:

* The sync's source check plus its TRK stores, and every latch write, run as one section with `SR.IMASK` raised
  (`stc sr`, `or #0xf0`, `ldc`, restored).
* The latch writes `TRKCOL`, `TRKPHO`, `TRKS`, `TRKP` (last) and `TRKCOLP` for a LINK track, and `TRKP`, `TRKS` (first),
  `TRKCOLP`, `TRKPHO` (last) for an own one. Readers of `TRKPHO` check `TRKP` first.

### 6.8 The dead `.2EX` self-loader

An earlier stage hooked the stock fopen helper `FUN_08c544a4` to read the `.2EX` file. It must stay unhooked.

* The helper is also used by the DB server's cue cache (`FUN_08d01524`, source path `DB/cache/cue`, reached from the cue
  request handler `FUN_08bacb38`). A client's cue request that misses the cache opens the track's `.EXT`. In 3BAND the
  loader then read the `.2EX` and walked its sections with 32-bit loads at each section start.
* Most `.2EX` files have sections at odd offsets (any PPTH or PWV7 length that is not a multiple of 4; 21 of the 24 files
  on the test stick). The SH-4 raised an address error (EXPEVT `0xe0`), and the stock fatal handler stopped the GUI while the
  DSP kept playing.
* The deck's own loads never came through this hook. Their 3-band tags come from the `0x2c04` fetch, which byte-copies each
  tag into an aligned buffer. The RGB path never had the bug: USB RGB tags are the stock parser's own aligned copies.
* `build_2ex.py` still assembles the dead cave into its 4 KB page so no later address moves. `verify_link.py` checks that
  the fopen helper `0x08c544a4..0x08c544b2` is stock.

### 6.9 LINK_C1 and LINK_C2

* LINK_C1 (default, with LINK_SEPMSG=1): PWV7 shares the PWV5 slot `RGBBUF`. This is safe because the D group fetches one
  detail tag per claim and its claim zeroes both entries first (a stale entry of the other tag also fails the fourcc check).
* LINK_C2 (default with LINK_C1): the detail waveforms reach the stock 60:00 stop. `c2_init` takes one `0x420000` block from
  the edbmalloc pool at boot (through the boot pool word `0x08cb8970`) and rewrites the data literals the fetch and the
  renderers already load. All-or-nothing: on any doubt the player runs the C1 image as built. `c2_init` runs before the
  kernel starts, so it must not wait on a semaphore (it holds the pool semaphore at 0 across its calls).
* The tag guard (LINK_C2): the stock tag read `FUN_08d02e18` memsets its first tag copy without a NULL check
  (`0x08d0320c..0x08d0322c`). On a dry pool that writes from address 0, a fatal exception. The memset literal `0x08d033d8`
  points at `tg_guard`, which returns into the function's own error exit `0x08d0337e` instead. The MK2's twin
  `FUN_0944d11c` has the same unchecked memset.

Full detail: the `LINK_C2` block at the end of `linklayout.py` and the module docstring of `build_link.py`.

## 7. Memory map

Flash caves (padding in the stock image; the Combined build moves some of them through the `RGB_*` environment variables):

| Range | Content |
|---|---|
| `RGB_BAND3` (stock `0x080f8000`, 8 KB) | `band3` 3-band cave at `+0` (its 64-entry ramp table, shared with the RGB body), `blue_fast` right behind it; the shared RGB body at `+0x1800` (`rgb_b3fb` at `+4`); the helper block with `tagok` at `+0x1c00`; the `findtag` stub at `+0x1f00` (marker `0xe2ff`); `reqstale` at `+0x1f80` |
| `RGB_FCAVE` (stock `0x080fa000`, 4 KB) | the dead `.2EX` page (stage 5) |
| `RGB_MSCAVE` (stock `0x080fb000`, 4 KB) | the MY SETTINGS engine |
| `0x080fc000..0x080fc300` | detail cave: header (TRK block, `REFRESH_PTR` at `+0x1c`), entry, finish, config, refresh routines, `GRAD14` |
| `0x080fc300..0x080fd000` | WAVEFORM COLOR getter / setter, `wc_pack`, `wc_unpack` |
| `0x080fd002..0x080fe000` | overview wrapper (`ov_wrap`, `o3`, the transplanted MK2 converter); `wf_retrig` at `0x080fdf00` |
| `0x080fe020..0x080fe200` | PERFORM cave |
| `0x080fe200..0x080fe900` | LINK low cave (header, watcher, sync, latch) |
| `0x080fff00..0x080fff80` | state blocks `CC`, `OVC6`, `OVC`, `CC7` |
| LINK far cave (`LINK_FCAVE`) | `db_pre`, `h433`, `ov_rel`, `cc_wrap`, the tag fetch, `c2_init`, `tg_guard`, `ac_hit`, `ac_merge` |

Free RAM (between the stock image end `0x091bd788` and BSS `0x09600000`; other mods use the neighbouring ranges):

| Address | Content |
|---|---|
| `RGBBUF` `0x09200000` (`RGB_RGBBUF`) | LINK tags PWV5 / PWV7, then PWV4 (above the longer Combined image: move it with `RGB_RGBBUF`) |
| `0x09400000` | overview scratch: bump allocator for the converter, `STAGE` at `+0x10000` |
| `BUF5` `0x09420000` | private PWV5 copy (room up to `0x094fe000`) |
| `SCR` `0x094fe000` | LINK cave locals |
| `MYLIST` `0x094ff000` | the LINK tag list (`0x88` bytes), then the LINK_C2 state to `0x094ff100` |
| `0x094ff800` | MY SETTINGS state |
| `0x09500000`, `0x09510000` | Beat Jump slots |
| `OTAB` `0x09520000`, `BTAB6` `0x09521000` | converted overview tables |
| `0x09530000` | the 8 hot cue code's record cache |
| `BUF7` `0x09540000` | private PWV7 copy |
| `BUF2EX` `0x095a0000` | LINK_C1=0 PWV7 slot |
| `PWV6_SLOT` `0x095fc000` | LINK PWV6 slot |

## 8. Pitfalls

* SH-4 raises an address error on unaligned 16 / 32-bit loads. Tags in a dbserver reply and `.2EX` sections are not
  aligned. Copy by bytes and refuse unaligned tags.
* Cave code runs at the entry of stock functions: keep `MACL`, clear FPSCR PR / SZ before each call, restore the registers
  the stock function expects, and replay the displaced instructions exactly.
* Delay slots: a `jmp` / `bra` slot can neither hold a PC-relative load nor a branch. A trampoline on an address that is
  2 mod 4 needs a layout that finds its literal (the latch trampoline is 10 bytes).
* A hook must be the only load site of its pool word. Check every user of the literal before repointing it.
* Writes to the settings files must stay with the stock task. The setter never writes the table byte, the block or the file
  when a stick is mounted.
* The stock GUI task and the settings task run at the same priority. Shared state that two tasks update needs an
  `SR.IMASK` section, not a convention.
* Boot-time code (`c2_init`) runs before the kernel. A semaphore wait there stops the boot with a black screen.
* The settings record byte 5 holds bits other mods own. Never write it whole.

## 9. Known limits

* `reqstale` paints black while the stock never builds the deck track's request (its not-ready path `0x08dc7c86` /
  `0x08dc7c8e` to `0x08dc7d22`, key 0/0), in every mode including BLUE. A request without a PWV3 object (`+0xc` outside
  RAM) is black too.
* `F_WAIT` has no request timeout (stock-class behaviour). A source that answers EXT but stays silent on 2EX can stall the
  fetch.
* The fetch caps (section 6.2) turn 3Band into RGB, and RGB into blue, past the capped length in a build without LINK_C2.
* The own color needs a mounted USB stick to be saved. Without one the pick lives in RAM only.
