# The XDJ-700's flash settings record (8 bytes + name): who owns which bit

The test for this map is `src/check_settings.py`, which runs on the final image. Keep the
two in step: a stage that adds, moves or drops a field changes the table below **and** the `Owner` list in
`check_settings.py` (`build_owners`, or `STOCK_FIELDS` for stock fields).

Addresses below are those of the full Combined build (`build/stages/*.syms.json` has the current ones). The dspcpu ("8 Hot
Cue Preload + FLAC") final uses the same stages, so it has the same addresses.

## 1. What the record is

| | |
|---|---|
| packer | `FUN_08d69b92` (REC_PACK). It takes no arguments and reads the stock settings words at `SET = 0x0a8be548` plus `FUN_08cf9548()` (= `SET + 0xa0`). |
| unpacker | `0x08d6a230` (REC_UNPACK). `r4` = record, `r5` = flag. |
| RAM buffers | `REC_BUF = 0x0b707dd0`: two 40-byte buffers (8 settings bytes + the 32-byte HISTORY name). The current one is `REC_BUF + *REC_IDX * 40`, with `REC_IDX = 0x0e7341ec`. |
| a pack | Writes the fields into the CURRENT buffer and flips REC_IDX. It compares buffer 0 with buffer 1 (36 bytes, then the name, 32 bytes). Only when they differ does it hand the 4 halfwords to `FUN_08c5de4a` (the settings task, which appends to the flash sector through `FUN_08c5bff4`) and the name to `FUN_08c5df52`. |
| boot loader (settings task) | **`FUN_08c5be40`**, called from the settings task init `FUN_08c5b874` (0x08c5b882) before the boot record load below, loads the last record of the flash sector 0x7F0000 (8 KB) into the task's shadow `0x0a4fd0f4` (+4..+16). It checks the sector's last 4 bytes = "FBOK" (`FUN_08c5b970`, 0x0807e0f8; else the sector is re-formatted), scans backward for the last halfword that is not 0xFFFF (= bytes 6..7 of the last record), and then tests **record byte 6**: **bit 0 = 1 -> `FUN_08c5bdcc`: the sector is erased and the ROM default record written and loaded - every setting, stock and mod, is reset**; **v = bits 4..6 = 0 -> bytes 4..5 replaced by the ROM default 0x0495, v = 1 -> v = 2 and byte 2 bit 1 set, the record rewritten (format migration)**; v >= 2 -> kept as it is. So a record must have byte 6 bit 0 = 0 and bits 4..6 in 2..7 (the ROM default has 0x22: v = 2). `check_settings.py` [8] runs this loader. |
| boot | `FUN_08d69ab0` (called from `0x08cf34f2`) reads the shadow (`FUN_08c5de08`) into the current buffer and calls the unpacker with **r5 = 1**. It then copies buffer 0 to buffer 1 (36 bytes), so after boot the two buffers are equal. |
| other unpacks | `FUN_08d6a02a` (re-read, r5 = 1; no direct caller found). `FUN_08d6a128` is the **settings reset**: it re-formats the sector through `FUN_08c5d3d6` / `FUN_08c5d43c`, re-reads the ROM default record and re-derives bytes 0..3 from `SET+0`, then unpacks with **r5 = 0**. r5 = 0 means "skip field +0x00" to the stock reader, and "this is a reset: take your default" to every mod hook. |
| ROM default record | `0x0807e0ac` (4 halfwords stored as words): `0179 403f 0495 0022`, i.e. bytes `79 01 3f 40 95 04 22 00`, name "HISTORY". |
| stock packer callers | the settings task every 313 passes (`0x08c5f0d2`), LINK-up (`0x08d7bc74`), member removal (`0x08d7c6ea`), MY SETTINGS LOAD (`0x08d98006`, `0x08d98434`), the DUPLICATION receive (`0x08d9e2b6`), the UTILITY menu once a row's commit returns 1 (`0x08dd296e`, so the Tweaks UTILITY rows too), and `0x08d9a102`, `0x08d9e426`. Several mod setters call REC_PACK themselves: wc_set, wp_set, the MY SETTINGS sub-lists, the Shortcut tiles and the BEAT JUMP page button (pm_frombody / qb_frombody do not: their stock callers pack once). |

The packer is **not** a writer of whole bytes. It ANDs and ORs its fields into the buffer, so a bit nobody writes keeps
whatever the buffer held. That is why each hook can own a few bits. It is also why a bit can be clobbered: **the stock
body runs after every hook** (the hooks sit at the entry), so on a bit the stock body also writes, the stock value wins.

## 2. Bit map

Encoding notes: `v` is the owner's state value. ROM default = the value in the ROM default record. "free" bits are
written by nobody, so they keep the buffer's old content.

| byte | bits | owner | state | record encoding | ROM default |
|---|---|---|---|---|---|
| 0 | 0 | stock | `SET+0x48` | v & 1 | 1 |
| 0 | 1..3 | stock | `SET+0x18` | v (0..7); v = 8 is stored as 4 here **plus** byte 5 bit 2 | 8 |
| 0 | 4 | stock | `SET+0x10` | v & 1 | 1 |
| 0 | 5..7 | stock | `SET+0x0c` | v & 7 | 3 |
| 1 | 0..1 | stock | `SET+0x08` | v & 3 | 1 |
| 1 | 2..4 | stock | `SET+0x04` (most likely PLAYER No., 0 = AUTO; see `SET+0xa0`) | v & 7 | 0 |
| 1 | 5..7 | stock | `SET+0x00` (not applied by the reader when r5 = 0) | v & 7 | 0 |
| 2 | 0 | stock | `SET+0x74` | v & 1 | 1 |
| 2 | 1 | stock | `SET+0x70` | v & 1 | 1 |
| 2 | 2 | stock | `SET+0x5c` | v & 1 | 1 |
| 2 | 3 | stock | `SET+0x14` | v & 1 | 1 |
| 2 | 4 | stock | `SET+0x58` | v & 1 | 1 |
| 2 + 3 | halfword bits 5..9 (byte 2 bits 5..7, byte 3 bits 0..1) | stock | `SET+0x44` | v & 31 | 1 |
| 3 | 2..5 | stock | `SET+0x40` | (v - 1) & 15 (v = 1..16) | 1 |
| 3 | 6 | stock | `SET+0x50` | v & 1 | 1 |
| 3 | 7 | stock | `SET+0x4c` | v & 1 | 0 |
| 4 | 0..1 | stock | `SET+0x6c` | v & 3 | 1 |
| 4 | 2 | stock | `SET+0x68` | v & 1 | 1 |
| 4 | 3..5 | stock | `SET+0x64` | v & 7 | 2 |
| 4 | 6..7 | stock | `SET+0x60` | v & 3 | 2 |
| 5 | 0 | stock | `SET+0x78` | v & 1 | 0 |
| 5 | 1 | stock | `SET+0x7c` | v & 1 | 0 |
| 5 | 2 | stock | `SET+0x18` == 8 | 1 if v == 8 | 1 |
| 5 | **3..4** | **s11 Tweaks QUANTIZE BEAT VALUE** (`build_qbv.py` qb_pack / qb_unpack; clear mask 0xe7) | word `QV` 0x091e4000 (0..3) | v & 3 | 0 |
| 5 | **5** | **bp19 Tweaks BPM WITH TWO DECIMALS** (`build_bpm2.py` bp_pack / bp_unpack, the head of the record chain; set by a tap on the info bar's BPM box) | word `VAR_BP` (bp19's syms `bp.VAR_BP`, 0 OFF / 1 ON; also read by s15j FINE TEMPO: ON = the fine tempo steps, OFF = the stock steps) | v << 5 (the packer takes bit 0); old flash and the ROM default (byte 5 = 0x04) read 0 = OFF (the stock bottom half) | 0 |
| 5 | **6** | **s10 Tweaks PHASE METER TYPE: STACKED** (`build_phasemeter.py` pm_pack / pm_unpack, see byte 7 bit 2); wc_pack leaves the bit alone | `PMS` +0 = 2 | 1 = STACKED (only when +1 is valid; pm_pack clears it otherwise). Read only with byte 7 bit 2 = 0 (TYPE 2 wins) | 0 |
| 5 | **7** | **s15i Tweaks GATE CUE** (`build_gate.py` gt_pack / gt_unpack, behind bp19's bp_pack / bp_unpack; the UTILITY row GATE CUE = the PERFORM GATE button of Beat Jump s03b). WAVEFORM COLOR owns no record bit (section 8: no player copy; s05 `build_toggle.py` wc_pack's keep mask is 0xff, and PLAYER_COPY = True is refused by build_toggle.py) | word `VAR_GATE` (s03b's, 0 OFF / 1 ON) | v << 7; old flash and the ROM default (byte 5 = 0x04) read 0 = OFF | 0 |
| 6 | **0** | **stock boot loader's erase flag** (`FUN_08c5be40`: 1 = erase the sector + the ROM default record, section 1); written **0** by s15h's mn_pack (MONO owns it, always 0) | - | **always 0** | 0 |
| 6 | 1..3 | stock | `SET+0xa0` = the player number in use (getter `FUN_08cf9548`, setter `FUN_08cf953c`; the LINK-up code `0x08d7bc40` sets it, and `FUN_08cfaa94` / `FUN_08cfac26` / wc_set read it as the player number when `SET+0x9c` == 1 or `SET+0x04` == 0) | v & 7 | 1 |
| 6 | **4..6** | **s15h Tweaks MONO WAVEFORM COLOR** (`build_mono.py` mn_pack / mn_unpack), together with byte 7 bit 3. **Also the stock boot loader's format version v**: 0 / 1 = migrate (bytes 4..5 rewritten), >= 2 = kept (section 1) | byte `MC` (code K: 1 PINK, 2 RED, 3 ORANGE, 4 YELLOW, 5 GREEN, 6 AQUA, 7 BLUE (DEFAULT), 8 PURPLE, 9 USB BACKGROUND, 10 and 11 assigned in `build_mono.py`; the UTILITY row index + 1) | v = bits 4..6, e = byte 7 bit 3: BLUE (DEFAULT) 2 / 0, PINK 4 / 0, USB BACKGROUND 5 / 0, ORANGE 6 / 0, RED 7 / 0, YELLOW 2 / 1, GREEN 3 / 1, AQUA 4 / 1, PURPLE 5 / 1, codes 10 and 11: 6 / 1 and 7 / 1 (T6-17). **v is always 2..7.** **The field is full**: (3, 0) = 0x32 is the only (v, e) with v >= 2 left, and it is **reserved** (a stale bit 4 left by earlier builds) - it must keep reading BLUE (DEFAULT). BLUE (DEFAULT) is also read for the ROM default 0x22, a reset (r5 = 0) and v 0..1 (never reach the hook: the loader migrates them to 2). The packer takes K & 15 (an invalid K packs as BLUE (DEFAULT) = v 2, e 0). Section 9 | v 2 (0x20 of 0x22): BLUE (DEFAULT) |
| 6 | **7** | **s01 Tweaks HOT CUE COLOR** (`build_hotcue.py` w_pack / w_unpack) | word `ST` 0x080f6000 (0 OFF / 1 ON) | v << 7 (the MK2's place) | 0 |
| 7 | **0..1** | **s01 Tweaks HOT CUE AUTO LOAD** (w_pack / w_unpack) | word `AUTOLD` 0x080f6030 (0 rekordbox / 1 ON / 2 OFF) | v; 3 reads as 0 | 0 |
| 7 | **2** | **s10 Tweaks PHASE METER TYPE** (`build_phasemeter.py` pm_pack / pm_unpack) | `PMS` 0x0952b000: +0 type, +1 = 0xa5 valid | 1 = TYPE 2 (only when +1 is valid). The reader also sets +1 = 0xa5 and clears +4 / +5. The third value STACKED = byte 5 bit 6 with this bit 0: the stock 700 reads a STACKED record as TYPE 1. MYSETTING.DAT body +0x25 = 0x82 for STACKED (0x80 / 0x81 for the other two) | 0 |
| 7 | **3** | **s15h Tweaks MONO WAVEFORM COLOR**'s 4th bit e (see byte 6 bits 4..6). s12 Tweaks PLAYHEAD POSITION (`build_wcp.py`) has no player copy (section 8): wp_pack leaves the record alone (3 nops) and wp_unpack sets CENTER. PLAYER_COPY = True (a player copy of the playhead, research only) cannot be built with MONO: `build_mono.py` refuses it, `check_settings.py` [3] / [8] fail | byte `MC` (e) | e: 1 for YELLOW / GREEN / AQUA / PURPLE / codes 10 and 11, else 0 | 0 |
| 7 | **4..6** | **s13 Tweaks VINYL BRAKE LENGTH** (`build_brake.py` bk_pack / bk_unpack) | word `BV` 0x091e6000, plus the brake constant K written to the literal 0x08d3714c | code: 0 = 1x (K 6,000,000 = stock), 1 = 2x, 2 = 4x, 3 = 8x, 4 = 15x, 5 = 0.5x, 6 = 25x, 7 = 50x | 0 |
| 7 | **7** | **s03b Beat Jump BEAT JUMP page** (`build_range.py` rg_pack / rg_unpack) | word `VAR_RANGE` 0x091da000 (0 page 1 / 1 page 2) | v << 7 | 0 |
| 8..39 | | stock | the HISTORY name at `SET+0x1c` (0x0a8be564) | copied by byte pairs up to the first 0, at most 32 bytes | "HISTORY" |

**Free bits: none.** Byte 6 bit 0 and bits 4..6 are not free: the settings task's **boot loader** `FUN_08c5be40`
(section 1) tests them before any unpacker runs - bit 0 = 1 erases the sector and loads the ROM default record, bits 4..6
< 2 migrate the record (section 9). MONO WAVEFORM COLOR therefore keeps bit 0 = 0 and bits 4..6 = 2..7 and takes byte 7
bit 3 as its 4th bit. A new player-flash field has no bit left (byte 5 bit 5 is BPM WITH TWO DECIMALS, bits 6 and 7 are
PHASE METER STACKED and GATE CUE),
and **any field must keep the loader's rule** (`check_settings.py` [8] runs the real loader on every packed record).

## 3. The hook chains (full build)

Each mod stage put its hook in front of the previous head by rewriting the literal at `REC_PACK + 6` /
`REC_UNPACK + 8`. The first stage (stage 1) patched the entry itself and replays the displaced stock prologue.

```
(bp19's bp_pack / bp_unpack sit in front of s15i's gt_pack / gt_unpack, which sit in front of s15h's mn_pack / mn_unpack;
 their addresses are in build/stages/bp19_bpm2.bin.syms.json (bp.labels), s15i_gate.bin.syms.json and
 s15h_mono.bin.syms.json labels. bp_pack writes byte 5 bit 5, gt_pack byte 5 bit 7, mn_pack byte 6 bits 0 / 4..6 and
 byte 7 bit 3; wp_pack writes nothing)
pack   REC_PACK 0x08d69b92 -> [bp_pack (bp19)] -> [gt_pack (s15i)] -> [mn_pack (s15h)] -> bk_pack 0x091e6100 (s13) -> wp_pack 0x091e50e4 (s12) -> qb_pack 0x091e42ec (s11)
       -> pm_pack 0x080f9a00 (s10) -> wc_pack 0x080fc3bc (s05) -> rg_pack 0x091da004 (s03b) -> w_pack 0x080f8fe0 (s01:
       pushes r10..r14 = the displaced prologue) -> stock body 0x08d69b9c
unpack REC_UNPACK 0x08d6a230 -> [bp_unpack] -> [gt_unpack] -> [mn_unpack (s15h)] -> bk_unpack 0x091e613c -> wp_unpack 0x091e5122 -> qb_unpack 0x091e4328 -> pm_unpack 0x080f9a44
       -> wc_unpack 0x080fc404 -> rg_unpack 0x091da04a -> w_unpack 0x080f9034 (pushes r13, r14, pr; tst r5; mov r4,r13)
       -> stock body 0x08d6a23c (r5 != 0) / 0x08d6a24a (r5 == 0)
```

Rules every hook follows today, and a new one must follow too (`check_settings.py` [4] and [6] test them):

* **pack hook:** compute the CURRENT buffer (`REC_BUF + *REC_IDX * 40`), clear its own bits, OR in its own encoding,
  then `jmp` to the previous head. Use r0..r3 only (r8..r14 must reach the stock body as the caller left them). Never
  write a bit another owner has, and in particular never a bit the stock body writes: the stock body runs last.
* **unpack hook:** read only from `r4`. Write only its own state. Keep r4 / r5 / r8..r14 / pr (bk_unpack saves pr, r4
  and r5 around its bsr). With **r5 = 0** (the settings reset) take the default, which must equal what the ROM default
  record decodes to. Stage 1 is the exception: it decodes the record whatever r5 says, as the stock reader does with
  every field but +0x00. That is harmless, because the reset hands it the ROM default record.
* the state's power-on value in the image is the same default (the boot unpack overwrites it anyway).
* a new hook is written into the stage symbols (`labels.<x>_pack`, `chain.pack` = the head it continues at), and an
  `Owner` is added to `check_settings.py`.

## 4. Byte 6 bits 1..3 are the stock player number: the waveform color is not stored there

The stock packer body writes byte 6 bits 1..3 at `0x08d69ee6..0x08d69efc`:
`and #241` / `or (FUN_08cf9548() & 7) << 1`, with the store in the delay slot of the memset jsr. The reader takes the
same bits at `0x08d6a33e` and passes them to `FUN_08cf953c`. A mod field in those bits has two owners, and because the
stock body runs after every hook the player number wins. A waveform color code in bits 3..4 lost bit 3 that way:

| color set | player 1..3 (`SET+0xa0` bit 2 = 0) | player 4 |
|---|---|---|
| BLUE | BLUE | **RGB** |
| RGB | **BLUE** | RGB |
| 3Band | 3Band | **code 3, read back as BLUE** |

The stock side is never harmed: its bits are written last, and the reader gives the stock field back exactly. The
damage would be limited to the player's own flash copy of the color, which is only used at power-up **without** a stick (a
mounted stick imports DEVSETTING.DAT byte 10 over it).

If a build keeps a player copy of the color (`PLAYER_COPY = True` in `build_toggle.py`, research only; Combined refuses
it, section 8), the code lives in **byte 5 bits 6..7**: `wc_pack` does `mov.b @(5,r2),r0` / `and #0x3f` / code << 6 /
`mov.b r0,@(5,r2)`, `wc_unpack` does `mov.b @(5,r4),r0` and `>> 6`, then `& 3`. These bits are 0 in the ROM default
record (= BLUE), no stock code reads or writes them, and on the MK2 they hold AUTO LOAD, which does not matter because
the record is private to the player. `verify_toggle.py` checks the record byte and mask, `verify_hotcue.py` runs with
`TW_B5_EXTMASK=0xc0`, and `check_settings.py` declares WAVEFORM COLOR's mask `{5: 0xc0}`, encoder `code << 6`, decoder
`(r[5] >> 6) & 3` for that build.

`check_settings.py --known <defect>` accepts a listed known defect (XFAIL); none is listed.

## 5. The MK2's record (for comparison)

MK2 packer `FUN_094b842e` (0x094b8770..0x094b87d0):
* byte 5 bits 3..5 = QUANTIZE BEAT VALUE (`and #199`), the same place as on the 700;
* byte 5 bits 6..7 = HOT CUE AUTO LOAD (settings +0x84);
* byte 6 bit 7 = HOT CUE COLOR (+0x88), the same place as on the 700;
* byte 6 bits 1..3 = `FUN_09443bdc() & 7`, the counterpart of the 700's `SET+0xa0`.

The MK2 keeps PHASE METER out of the record, in the settings task's flag word (`FUN_09390e42` case 6: bit 7 of
0x0c36af84).

The 700 build differs on purpose: AUTO LOAD sits in byte 7 bits 0..1, with 0 = rekordbox so that a stock record reads the
MK2 default, and PHASE METER in byte 7 bit 2. Neither matters, because the record never leaves the player. The color's
place when a player copy is kept, byte 5 bits 6..7 (section 4), is the MK2's AUTO LOAD place, which is equally harmless.

## 6. Smaller notes

* `w_pack` ORs `AUTOLD` into byte 7 without masking. Every writer must keep it at 0..2 (the UTILITY row, the Shortcut
  tile, w_unpack and the MY SETTINGS LOAD / DUPLICATION receive apply, stage 11 mf_get, which takes only the codes
  0x80..0x82 do), or the extra bits land on PHASE METER / MONO.
* `qb_pack` stores `QV & 3` in bits 3..4 (clear mask 0xe7); bit 5 is bp19's.
* Going back to an app without bp19 (BPM WITH TWO DECIMALS): its QUANTIZE BEAT VALUE reader takes bits 3..5, so a
  record stored with BPM WITH TWO DECIMALS ON reads 4..7, which that reader maps to 1 Beat; its packer then clears
  bit 5. Both settings are lost once (QUANTIZE BEAT VALUE back to 1 Beat, the BPM bit gone), nothing else.
* An invalid `PMS` (+1 != 0xa5) packs as TYPE 1.
* `pm_frombody` / `qb_frombody` do not run the packer: their stock callers (0x08d98006 / 0x08d98434 / 0x08d9e2b6) pack
  right after, so only the caller packs, once per LOAD / receive (verify_dup runs the three callers).

## 7. The check

`src/check_settings.py <final app> [<stages dir or syms files>] [--stock <stock app>] [--seeds N] [--mutations]
[--known <defect>] [--no-loader]`. Its docstring lists the 8 sections. It takes about 4.5 s with 300 seeds, plus
about 25 s for section 8 (about 250 interpreted runs of the stock loader). `--mutations` adds
about 14 s: copies of the final, each with one hook's mask shifted by a bit (and MONO encodings the loader wipes or
migrates, an ENC entry with bit 0, one with v = 1, the old wp_pack clear, a rotated decode table), and every copy must
fail a check the unmutated image passes. The test of [8] runs the earlier MONO encoding: with the stock loader
section 8 fails, without it section 8 passes.

Who packs the record:
* every setting's pick (UTILITY, MY SETTINGS, the Shortcut tiles; the Shortcut Screen's WAVEFORM COLOR tiles go through
  wc_set, so every color pick packs the record);
* after a stick mounts, a stock pack stores the stick's imported color (caller not traced), so a flash copy would follow
  the last mounted stick;
* the settings flash task every 313 passes of its loop (0x08c5f0bc, counter 0x0a4fd29c): every 5.0 s in the emulator
  (pr 0x08c5f0da), no flash write while the record is unchanged - so a stale flash copy is repaired within seconds.

## 8. No player copy of WAVEFORM COLOR / PLAYHEAD POSITION

The player keeps neither value of its own. Every boot starts **BLUE + CENTER**; a mounted stick's DEVSETTING.DAT (byte 10
color, byte 13 playhead) still sets both at mount, and a pick still writes them to the stick - the MK2's behaviour (it
has no player copy; the stock MK2 decides blue / RGB). Reason: a player copy is repacked by the stock settings task every
313 loop passes (5 s in the emulator, section 7) and at LINK join / leave, so it would follow the last mounted stick with
a lag instead of the last pick on the player.

* `build_toggle.py` / `build_wcp.py`: `PLAYER_COPY = False`. wc_pack leaves byte 5 alone (bits 6 / 7 are PHASE METER
  STACKED's and GATE CUE's); wc_unpack / wp_unpack set BLUE (1) / CENTER (1) whatever the record holds (r5 = 0
  too). wp_pack leaves the record alone (its `mov.b @(7,r2),r0` / `and #0xf7,r0` / `mov.b r0,@(7,r2)` are 3 nops, same
  size): byte 7 bit 3 is MONO WAVEFORM COLOR's 4th bit. `PLAYER_COPY = True` in build_wcp.py makes build_mono.py stop
  with an error (check_settings [3] / [8] fail too).
* Same hook sizes (nop padding behind the jmp; asserted in both scripts), so no later address in the chain moves.
* The setters (wc_set, wp_set, the Shortcut tiles through wc_set) still run the packer.
* Checks: `check_settings.py` reads `player_copy` from the s05 / s12 symbols - a fixed owner's encoding is 0, flipping
  its state moves no bit, the round trip gives its default; mutations: wc_pack keep mask 0xff -> 0x7f / 0xbf (a clear of
  GATE CUE's / STACKED's bit), wc_unpack BLUE -> RGB, wp_unpack CENTER -> LEFT, and the old wp_pack clear put back. `verify_toggle.py` / `verify_wcp.py` follow the switch (verify_wcp expects the byte
  untouched); `verify_hotcue.py` compares byte 7 bit 3 as MONO's.

## 9. The stock boot loader's rule for byte 6 (why MONO is encoded as it is)

The stock loader `FUN_08c5be40` (section 1) erases the sector and loads the ROM default record when byte 6 bit 0 is set,
and migrates the record (bytes 4..5 rewritten, byte 2 bit 1 set) when bits 4..6 are 0 or 1. Every setting, stock and mod,
is lost on a wipe. What a field must know:

* MONO WAVEFORM COLOR stores its code with v = bits 4..6 always 2..7, bit 0 always 0, and byte 7 bit 3 as the 4th bit
  (table in section 2). BLUE (DEFAULT), PINK, ORANGE and USB BACKGROUND keep the plain byte 6 values (e = 0).
  T6-17 (codes 10 (6, 1) and 11 (7, 1), assigned in build_mono.py): both patterns were run through the real stock loader on the stock app and on
  the 1.0.2 app (byte 6 x byte 7 grid: 512 wipe / 128 migrate / 384 kept, 0 mismatches against the rule; byte 7 plays
  no part in the loader's decision): kept, no erase / rewrite, shadow = record. 1.0.2 boots both as BLUE (DEFAULT), so a
  downgrade is harmless. After T6-17 the MONO field has no free pattern: a further value needs another record bit, and
  the record has none.
* Pitfall: an encoding that sets bit 0 or leaves v < 2 for some color wipes (RED, YELLOW, AQUA, PURPLE with the
  encoding x = K XOR 7 in bits 0 / 4 / 5 / 6) or migrates (GREEN) the record at the next boot - the player then loses MONO,
  brake length, HOT CUE COLOR, AUTO LOAD, PHASE METER, QUANTIZE BEAT VALUE, the BEAT JUMP page and the stock fields of
  bytes 0..5. The emulator hides it (it re-formats the sector at every boot), and a pack -> unpack test never runs the
  loader. `check_settings.py` [8] therefore runs the real stock loader on every packed record (MONO 1..11 x brake 0..7 x
  HOT CUE COLOR, random states, the records of [5]) and the loader on all 256 byte-6 values (wipe 128 / migrate 32 /
  kept 96).
* Residual (stock, not addressed): a power cut between the 4 halfword programs of a record leaves a torn last slot; the
  backward scan then reads a misaligned halfword as bytes 6..7 and may wipe.
