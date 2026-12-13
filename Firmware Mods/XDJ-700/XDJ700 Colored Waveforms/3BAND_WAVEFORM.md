# 3-Band waveform — 3rd WAVEFORM COLOR option (findings)

The third WAVEFORM COLOR option "3Band" shows a low / mid / high frequency-band waveform, next to Blue and RGB. It is
stock on the CDJ-3000 and CDJ-3000X. It is also in the "Ruby Modified XDJ-1000MK2 Firmware" (third-party, see
`THIRD_PARTY/`). The XDJ-700 is SH-4, the same family as the XDJ-1000MK2, so the MK2 is the porting reference, as it was
for the RGB port. The CDJ-3000 is RK3399 / ARM Linux and not a usable binary reference.

## 1. The setting flag
rekordbox stores the waveform color in `PIONEER/DEVSETTING.DAT` on the stick. The value the firmware reads is **byte 10 of
the settings block that begins `78 56 34 12 01 00 00 00`**. That is **DEVSETTING.DAT file offset 0x72**:

| Option | byte @0x72 |
|--------|-----------|
| Blue   | 1 |
| RGB    | 3 |
| **3Band** | **4** |

How it was found: two sticks exported from rekordbox that differ only in waveform color (RGB, then 3Band) were compared
byte by byte across the four `PIONEER/*.DAT` files. Only `DEVSETTING.DAT` changed: offset 0x72 `03 -> 04` (the flag) and
0x88 / 0x89 (the block's 2-byte checksum). `MYSETTING.DAT`, `MYSETTING2.DAT` and `DJMMYSETTING.DAT` were identical.

Firmware side: the 700 ingests this byte at USB mount (message 0xb) into the per-device settings table (`FUN_08d7aca4` ->
`0x0a8be6a8 + idx*0x3fc + 0x290..0x293`; this player's slot 0 byte is `0x0a8be93a`). The renderers read that byte through
`TRKCOLP` (see `PLAN.md` section 4). 3Band is value 4.

## 2. The renderer — ported from the Ruby-modified MK2
The hard part is drawing the 3-band waveform. The reference is the Ruby-modified XDJ-1000MK2 1.45 MAIN app (same size as
the stock MK2, an in-place / cave mod). It was extracted from the UPD's MAIN section (LZSS, N=4096,
F=18, TH=2; blob = u32 LE length + stream; the MK2 app maps to 0xA8000000) and diffed against the stock MK2 app.
96981 bytes differ in 166 regions:

* NEW CAVE code + tables (stock was 0xff): **0x0811a000..0x0811e9a7** (about 10.6 KB) = the 3-band rasterizer and its
  lookup tables.
* Rasterizer HOOKS (small code patches): the detail / overview / perform rasterizers and the request / color-flag
  builder live in the 0x0949xxxx..0x0954xxxx region (e.g. 0x09490c5e, 0x094924bc, 0x094eab6a, 0x0952xxxx, 0x0953xxxx,
  0x0954xxxx). They jump into the cave and set a 3-band color flag.
* COLOUR tables (10076-byte blocks): 0x085f0f90, 0x085fc0c0, 0x085ffbd0, 0x086036e0 (and the 0x085e2350.. set).
* GUI bitmap / tile data: many 66 to 80 byte blocks at 0x08b57000..0x08b61b89 (the colored waveform pixel tiles).
* Menu string and flag: 0x080935ba ("BLUE" -> "3B.."), 0x080fa714.

The stock MK2 rasterizers are the detail `FUN_095345da`, overview `FUN_095290f2` and perform `FUN_095320d4`. The Ruby diff
shows what the 3-band branch adds to each.

The 700 port mirrors the RGB port: a cave routine selected when the mode byte is 4, reusing the 700 rasterizers (`FUN_08dc39b6`
detail, the overview hook, `FUN_08dc2754` perform). A CDJ-2000 waveform mod (SH-based too) is a secondary reference.

## Data format
rekordbox 3-band tags, version 3, **3 bytes per column = (low, mid, high) band magnitudes**:

* **PWV7** (detail / perform): header `00000003 <u32 ncols> 0096 0000` (header length 24); data = ncols x 3 bytes. Checked
  on a real tag: 229962 data bytes / 76654 columns = 3. (PWV5 / RGB is version 2, 2 bytes per column.)
* **PWV6** (overview): header `00000003 <u32 ncols>` (header length 20); data = ncols x 3 bytes. Checked: 3600 bytes / 1200
  columns = 3.

The Ruby cave validates exactly this. It checks the tag size `>= 3 * ncols` (0x0811a09a: shll + add makes 3 * count) and
reads 3 bytes per column. Each byte becomes a height through a 256-entry scale table (one per band: 0x0811a818 / 0x0811a918
/ 0x0811aa18 in the cave), written into a malloc'd `3 * ncols` work buffer. The 700 already locates these tags in the
`.EXT` list (`ctx + 0x13b8`, entries `{fileoff, tag, size, ptr}`); the 3-band tags live in the `.2EX` file and reach the 700
through the LINK stage's `0x2c04` fetch (`PLAN.md` section 6).

Cave roles, from the disassembly:

* **Region 1 (0x0811a000) is the data-prep hook.** It searches for PWV7, validates the size, maps each of the three band
  bytes per column through a 256-entry scale table (band0 0x0811a818, band1 0x0811a918, band2 0x0811aa18) into a malloc'd
  `3 * ncols` height buffer in cave state 0x0811b7f0 (+0 buffer, +4 count), and returns into stock code (about
  0x092bc01e). It is hooked on the data / request side, not on the pixel draw.
* Region 2 (0x0811b800) is a GUI screen-state helper (0e342d4x globals).
* The pixel draw with the three band colors is done by the stock MK2 detail / overview / perform rasterizers, which the
  Ruby mod patches (small code edits at 0x0952xxxx / 0x0953xxxx / 0x0954xxxx) to read the 3-band buffer and color it.

## Color model
The band colors come from an RGB565 lookup table that the Ruby mod substitutes at **0x085f0f90** (10076 bytes = 5038
u16). It is a 2D table: about 63 sections of 78 entries, separated by `f81f f81f` (magenta) markers, each section a color
gradient. The stock table there was the blue / RGB shade ramp. Ruby replaced it with 3-band colors (cyan / green / amber
families, e.g. 0x24ff, 0x2167, 0x29ea / 0x31ea). The detail and perform draw does not take its color from this table (see
"Detail / perform draw" below).

## Renderer analysis
* **The data source is the rekordbox PWV6 / PWV7 tags** (the CDJ-3000 color-waveform tags; the stock MK2 has only PWV2 to
  PWV5). The cave searches the tag list for **PWV7** (detail / perform 3-band data; tag constant at 0x0811a43c) and
  **PWV6** (overview; 0x0811d59c).
* **The cave is a 3-band branch on the existing rasterizer infrastructure.** It reuses the stock MK2 detail-rasterizer
  helpers 0x0953222c / 0x095323bc / 0x09532504 / 0x09534736 / 0x095348c0 / 0x095349f6, the waveform struct work buffer at
  `+0x113a0` (the one the RGB / detail path uses), the mode / state global 0x0e328c68 (`+0xc`), malloc 0x093829f4, free
  0x09382a9a, memcpy 0x095a6618 and memset 0x095a6c8c. Cave state is at 0x0811b7f0. Internal sub-functions are at 0x0811a808 /
  0x0811a918 / 0x0811aa18. It opens with a relocation-fixup loop (a position-independent transplant).
* The 700 equivalents: detail `FUN_08dc39b6`, overview hook `ov_wrap`, perform `FUN_08dc2754`, the `.EXT` tag list, the
  work buffer.

## Detail / perform draw — the algorithm
The Ruby mod trampolines the detail rasterizer's RGB-branch entry (0x09534726, a `jmp` to cave 0x0811a6b4). The cave
handler is simple and ports straight onto the RGB renderer's structure:

* It checks the mode `*(0x0e328c68 + 0xc)` and the 3-band buffer in cave state 0x0811b7f0 (built by the data-prep hook from
  PWV7, 3 bytes per column, scaled 0..46). If it is not ready it jumps back to stock code (RGB: 0x09534736, else 0x095349f6).
* **Per screen column**, over the zoom window, it takes the maximum of each band: r8 = max(low), r9 = max(mid),
  r10 = max(high). The envelope height is r14 = max(r8, r9, r10).
* **Per row 0..envelope**: mask = `(low > row) << 2 | (mid > row) << 1 | (high > row)`. The pixel color is
  **COLOUR8[mask]**, written top-down with the bitmap row stride (-0x3f0). Then it continues into stock code at 0x095348c0.
* **COLOUR8 @0x0811a808** (8 x RGB565, index = low<<2 | mid<<1 | high) is the CDJ-3000 scheme:

  | index | bands | RGB565 |
  |---|---|---|
  | 0 | none | 0x0000 |
  | 1 | high | 0xffff (white) |
  | 2 | mid | 0xfd20 (amber) |
  | 3 | mid + high | 0xff9a |
  | 4 | low | 0x02bc (blue) |
  | 5 | low + high | 0xd6ff |
  | 6 | low + mid | 0xb341 |
  | 7 | all | 0xf75a |

So on the 700 the detail / perform 3-band draw is the RGB renderer's per-column loop with these changes: the data is PWV7
(3 bytes per column), the three band heights come from the 256-byte scale table (`data/band_scale_256.bin`), and the
per-row color is `COLOUR8[band mask]`. The overview (PWV6) has its own Ruby handler.

## Implementation plan
The structure mirrors the RGB port. The port data is `data/band_scale_256.bin` (byte -> height 0..46, shared by all three
bands). The steps:

1. **Data fetch.** Find **PWV7** (detail + perform) and **PWV6** (overview) in the tag list. Validate `size >= 3 * ncols`.
   The data is 3 bytes per column (low, mid, high).
2. **Scale.** Each band height is `band_scale_256[band_byte]` (0..46). The 256-byte table is embedded in the cave.
3. **Color.** The detail and perform draw uses the 8-entry band-mask palette (above).
4. **Draw and hook.** A cave selected when the device byte is 4, reusing the 700 rasterizers the RGB port hooks: detail
   `FUN_08dc39b6` (palette detour, `build_rgb.py`), overview `ov_wrap` (`build_overview.py`), perform `FUN_08dc2754`
   (`build_perform.py`).
5. **Verify.** Unit-test the cave on the SH-4 interpreter against a Python 3-band model (`band3_model.py`), like
   `verify_rgb.py` and `verify_overview.py`.

## Overview: Ruby's STACKED model
A band-mask overview (`COLOUR8[(lo>r)<<2 | (mi>r)<<1 | (hi>r)]`) gives a washed-out cream body. Ruby's overview (cave
0x0811dd38, hooked at MK2 0x09529198 through the literal 0x95293f8) is STACKED: per column three cumulative heights
(a, b, c) are drawn bottom-up. `[0, a)` is blue 0x02bc (lows), `[a, b)` is amber 0xfd20 (mids), `[b, c)` is white 0xffff
(highs), black above c. This is the CDJ-3000 look.

`build_overview.py` (`o3`) does this. The build stores cumulative heights in `BTAB6`:
`a = SCALE34[lo]`, `b = min(34, a + SCALE34[mid])`, `c = min(34, b + SCALE34[hi])`. `SCALE34` is `band_scale_256 * 34 / 46`
and matches Ruby's overview lookup at 0x0811d000 (byte -> 0..40, rescaled). Detail and perform keep the band mask, which
matches Ruby's detail cave 0x0811a6b4.

## Status
* **Menu:** BROWSE > MENU > MY SETTINGS > [WAVEFORM COLOR] with MONO / RGB / 3BAND (`build_mysettings.py`, stage 7;
  MONO is the stick's value 1, rekordbox's Blue). The UTILITY menu has no WAVEFORM COLOR row in this project.
* **Setting read and write:** index 2 (3Band) maps to device byte 4. The setter writes 4 through the stock MK2-style routine
  `FUN_08cfac26`, so the stick's `DEVSETTING.DAT` holds it and imports follow it. The getter reads byte 4 as index 2
  (`verify_toggle.py`).
* **Detail and PERFORM rendering.** Device byte 4 dispatches both the detail rasterizer `FUN_08dc39b6` (`build_rgb.py`) and
  the PERFORM rasterizer `FUN_08dc2754` (`build_perform.py`) to ONE shared, config-driven cave, **`band3`** (at `RGB_BAND3`,
  stock 0x080f8000). Each screen's detour loads its config pointer into r14: detail is `{+0x113a0, 55, -0x3f0, 0x08dc3bfe,
  detail finish}`, PERFORM is `{+0x113a0, 55, -0x3f0, 0x08dc29a6, PERFORM finish}` with the default `PERFORM_ROWS=55`
  (`PERFORM_ROWS=50` gives the MK2's own `{+0xfff0, 50, ...}`). `band3` reads the track's **PWV7** (3 bytes per column) through its own request cache
  (**`band7_refresh`**, state **CC7** at 0x080fff60, copy **BUF7** at 0x09540000; shared by both screens, so one fetch serves
  both, and the RGB PWV5 / BUF5 path is untouched). It takes the per-column maximum of each band over the zoom window, scales
  with the 256-byte `SCALE` table (0..46), and paints the rows with
  **`COLOUR8[(lo>row)<<2 | (mi>row)<<1 | (hi>row)]`**, using the RGB draw's background ramp, flag rows and exit contract.
  The rows are drawn as runs (the band rows, then the fade and background runs from a 64-entry ramp table shared with
  the RGB body). A missing, bad or wrong-length PWV7, BLUE / RGB mode, or an out-of-range window start leaves to the
  screen's blue column (config `+20`, `blue_fast`). The algorithm is first checked as a Python twin (`src/band3_model.py`) against real PWV7 data, then
  the cave by `verify_band3.py <app> detail|perform`: every zoom window against the model, long tracks (more than 65535
  columns, the 32-bit big-endian count swap), the exact BUF7 copy, and the fallback paths.
* **Overview rendering.** On a 3Band device the overview rasterizer `ov_wrap` (`build_overview.py`), after its shared
  geometry checks, dispatches device byte 4 to a self-contained **`o3`** path. It reads the track's **PWV6** (3 bytes per
  column, 1200 columns, header length **0x14**, data at **+0x14**), decimates 1200 -> 600 (maximum per band), scales each
  band to the 34-row overview height with **SCALE34**, caches the 600 x 3 table in **BTAB6** (0x09521000) per request
  (state **OVC6** at 0x080fff20), and rasterizes 500 columns bottom-up (`col -> BTAB6[col + col/5]`) with the stacked bands
  above. Ruby's own PWV6 overview is not portable: it leans on MK2 globals 0x0e342d40.. and functions 0x09499224 / 0x09542a90..,
  just as the RGB overview was written by hand rather than ported verbatim. A missing or bad PWV6 (or BLUE / RGB mode) leaves
  the stock blue overview untouched and still reaches the real flush. `verify_overview_band3.py` checks five track kinds
  pixel by pixel against the model, the BTAB6 contents, the fallbacks and the request cache.

## Fallback chain and import accept
* **Color value 4 on import.** The stock DEVSETTING validator `FUN_08cfa870` clamps unknown colors to blue. The unused
  `cmp/eq #2` is repointed to `#4` (`build_toggle.py`), so a rekordbox 3Band stick imports as device byte 4. The setter
  `FUN_08cfac26` has the same clamp at its top (0x08cfac96), repointed the same way.
* **Graceful fallback 3Band -> RGB -> stock blue** for detail, overview and perform. When its PWV7 / PWV6 is missing, each
  3-band renderer routes into the existing RGB path (detail / perform `band3` -> `fs1`; overview `o3` -> `ovb4r`), which
  falls to the stock blue if PWV4 / PWV5 are missing. So a 3Band stick with no `.2EX` shows RGB, not blue.
* **Where the `.2EX` data comes from.** The 700's analysis loader is a message-based file service and does not read the
  `.2EX` file. The 3-band tags come from the LINK stage's `0x2c04` dbserver fetch (`PLAN.md` section 6), for LINK and for
  own-USB tracks.

## Fallback rules
Per view 3Band -> RGB -> blue, each view on its own data (the CDJ-3000's per-view rule; the CDJ-3000 itself skips RGB):

* detail / PERFORM: PWV7, then PWV5, then the stock blue;
* overview: PWV6 alone (any count 1..1200, CDJ-3000 padding), then PWV4 (RGB colors), then the stock mono overview.

Every tag passes the XDJ-1000MK2's own tag checks (`tagok`). MYLIST is read only for the request whose whole track key it
names (rekordbox id plus key word 0). An all-zero PWV6 is empty (CDJ-3000), so the RGB overview is used. The PWV7 count may
be the PWV3 count plus or minus 2 (`NEAR`): rekordbox writes PWV7 = PWV3 + 1 for about 1 % of tracks. Further off, the RGB
detail is used. See `PLAN.md` sections 5.2 to 5.4.

## Over LINK: an empty PWV6 / PWV7 answer is asked once more
A mid-track switch into 3BAND that came back without PWV6 (an older source's dbserver, `PLAN.md` section 6.6) would leave
the overview on its RGB fallback for good. The watcher therefore asks the deck's `0x4b3` once more for a 3Band O group
without PWV6 (O-F1) and fires the overview before the detail (O-F2: `2004`, PWV4, PWV6, then PWV7). An empty PWV7 / PWV5
detail answer gets one automatic retry (F1 / F2 / F3'). The fallback rules above are unchanged. The rules are in
`PLAN.md` section 6.5.

## The per-screen config is shared with RGB
The config `band3` takes in r14 is each screen's one config, which the RGB path uses too. There is one RGB body in the far
page at `RGB_BAND3 + 0x1800` (`build_rgb.py`). It takes the config in r11 and hands it to `band3` as r14. The config is
24 bytes: `+0` bottom-row work offset, `+4` rows, `+8` row step `-0x3f0`, `+12` EXIT, `+16` band3's RGB fallback
(`rgb_b3fb`, the body + 4), `+20` the screen's blue column. `band3` reads `+0..+16`. The detail config `d_cfg` lives in the
detail cave and the PERFORM one `p_cfg` in the PERFORM cave. The 3Band -> RGB fallback goes through `rgb_b3fb`, which reloads
r11 from `band3`'s `BL_cfgsave` and enters the RGB path (`fs1`). The RGB path's own blue fallback is config `+20`.
`verify_band3.py` checks both.

## The blue column: blue_fast
Both configs' `+20` point at **`blue_fast`** in the far page, right behind `band3`. It draws the blue column (BLUE mode
and every color fallback) exactly as the stock row loop does with s04's `GRAD14` background: bar rows `palette[shade]`,
then the flag-8 / flag-16 rows or `GRAD14[k >> 2]`, `k = rows - row`. It reads the palette color and the flag word once
per column and writes the rows through two unrolled blocks (bar and gradient), entered at the row count. The stock height
clip guarantees `h = 1..rows` before it, and the config writers assert `rows <= 55` (its block) and `<= 64` (the ramp
table). `GRAD14` is read through the detail lookup's literal `0x08dc3bec`, so the MONO stage still finds exactly two
literals of it. The stock finishes (`d_finish`, `p_finish`) stay in the caves as the reference route: `verify_blue.py`
runs `blue_fast` against them (finish + stock loop) for every height, shade and flag kind on both configs.
