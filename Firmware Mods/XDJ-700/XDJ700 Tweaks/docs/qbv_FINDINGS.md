# QUANTIZE BEAT VALUE on the XDJ-700 v1.15 (stage 3, `src/build_qbv.py`)

Reverse-engineering notes behind the stage.

## The MK2 option

* Variable `0x0c7a48c8`: 0 = 1 Beat, 1 = 1/2, 2 = 1/4, 3 = 1/8 (setter `FUN_0943e684`, getter `FUN_0943e698`).
* UTILITY row "QUANTIZE BEAT VALUE" (label UTF-16 at `0x080f6da0`), 3rd row under LOAD LOCK; its value table (RAM `0x13bc9130`)
  lists `1/8 Beat`, `1/4 Beat`, `1/2 Beat`, `1 Beat`; the row getter `FUN_09551502` returns 3 - variable.
* Flash settings record: the MK2 packer `FUN_094b842e` writes `(var & 7) << 3` into byte 5 (the word at settings `+0x80`); the
  700 packer `FUN_08d69b92` is the same function without that line (and without byte 5 bits 6..7 and byte 6 bit 7), so those
  bits are never written by stock 700 firmware and a stock record reads 0 = 1 Beat.
* `FUN_09479a8a` turns the variable into the subdivision 1 / 2 / 4 / 8. The command builder (`FUN_09479ab0` and the code at
  `0x09479e00`) stores it in command `+0x60` only while QUANTIZE is on (and sets bit 1 of the command word `+0x44` at the same time - the loop builder ORs it in at `0x09479e18..22`; it is not `+0x40` bit 1),
  `+0x62` = subdivision or 1. The MidManager sees them at ctx `+0x84` / `+0x86` (command buffer at ctx `+0x24`).
* MYSETTING.DAT data byte 16 = quantize beat value (rekordbox's layout: 0x80 1 Beat .. 0x83 1/8).

## The info bar

* The bottom info bar is its own screen, `*(0x0e73561c)`; panel descriptor `0x08e38780` (node table `0x08e384ec`, 109 nodes,
  u16 depth table).
* Stock 700 nodes: 36 = image 744 ("QUANTIZE", 64 px, at (408, 21)); group 42 = images 751..755 (red: QUANTIZE, QUANTIZE : 1,
  : 1/2, : 1/4, : 1/8, 88 px, all at (408, 21)); group 48 = images 746..750 (the same, dim). The art is identical to the MK2's
  1243..1247 / 1237..1241 (96 px, text columns 1..84 in both).
* `FUN_08db8864` (called every GUI frame from `FUN_08dbced6` through pool word `0x08dbd0f0`) shows, by the GUI state
  `0x0c0e6b5c` (`0x0c0e6b3c + 0x20`): 1 = group 42 (QUANTIZE on), 2 = group 48 (QUANTIZE on, no beat grid), else neither;
  node 36 always hidden. Stock never changes the groups' child index (0 = plain "QUANTIZE"), so the 700 has always shown the
  88-px "QUANTIZE" of group 42 - the value art was there but unused.
* Node 35 = the 700's "A.CUE" box (images 370 / 371, 48 px at (353, 21)), shown by the same function while `0x0c0e6b3c` is
  1 or 2 (auto cue on). That is why the 700 places QUANTIZE at 408. The MK2's QUANTIZE node (`0x095c1560`) is at (352, 10) in
  its panel, right after REMAIN; its A.CUE / A.HOTCUE boxes are at (193, 21) / (193, 46), beside TRACK, where the 700 has its
  TIME / A.CUE touch key.
* Node objects (`GetNode` `FUN_08db57b4(screen, index)`): 0x50 bytes, `+4` kind byte (0x0a image, 0x0b group), `+8` parent,
  `+0xc` visible, `+0x18` x / y and `+0x1c` x2 / y2 (u16, relative to the panel), `+0x34` image. Vtable (images `0x080b6554`):
  `+0x14` SetVisible `FUN_08d21514`, `+0x2c` SetPosition `FUN_08d215a0(node, abs x, abs y)`, `+0x0c` SetRect; every setter
  sets `+0x58 = 1` in the first ancestor of kind 0x14 (the redraw flag).
* Stage 3 (code in the appended region `0x091be000..0x091bf000` on the Tweaks chain, value word QV `0x091be000`): `qb_info` replaces the pool word; after the stock function it calls SetGroupIndex(screen, 42, 1 + v) and
  (screen, 48, 1 + v), then moves the ten value images to x 352 (text at 353..436, measured equal to the MK2's) while node 35 is
  hidden, or back to the stock 408 while it is shown - writing the box and the redraw flag only when the x changes.

## The engine (MidManager, ctx `0x09d24340`)

The MK2 uses the subdivision in these MidManager handlers (700 twins found by order and size in the same dispatcher pools):

| MK2 | 700 | what (700 trace) | the MK2 change | stage 3 |
| --- | --- | --- | --- | --- |
| `FUN_0933543e` | `FUN_08c0aaa4` | quantized hot cue (cmd 5 / 6 with flag `+0x64` bit 1) | mode 2: next / previous sub-beat | 2 sites |
| `FUN_09338b44` | `FUN_08c0d920` | loop handler (cmd 2: beat loop 1/2X, 2X, exit) | mode 2: next sub-beat | 1 site |
| `FUN_093345e0` | `FUN_08c09c78` | beat loop (cmd 9, e.g. with SLIP) | the quantized target: next sub-beat | 1 site |
| `FUN_0933a748` | `FUN_08c0ee50` | REV (cmd 1, `0x180`) | both targets, direction from r9 | 2 sites |
| `FUN_0933720a` | `FUN_08c0c746` | cmd 2 / 5 / 6 / 7 variant | new quantize block (the MK2 twin is 0x760 bytes longer) | not ported |
| `FUN_0933a254` | `FUN_08c0ea58` | (not reached in the traces) | new quantize block | not ported |
| `FUN_09345374` / `FUN_0934789a` | `FUN_08c19378` / `FUN_08c1b894` | beat-scheduled starts (second dispatcher, `0x08c0484c`) | sub-beat + "too close: the next one" | not ported |
| `FUN_0933635c` | `FUN_08c0b9ee` | reads `+0x84` / `+0x86` only, no helper | - | - |

* The MK2 helpers (args r4 = previous beat ms, r5 = next beat, r6 = position, r7 = subdivision, two out pointers on the stack):
  `FUN_0934b2d0` next sub-beat: sub < 2 or pos > next -> next; p = max(pos, prev); step = (next - prev) / sub (double);
  k = (int)((p - prev) / step) + 1; k < sub -> prev + (int)(k * step), else next. `FUN_0934b42a` previous sub-beat:
  sub < 2 or pos < prev -> prev; p = min(pos, next); j = (int)((p - prev) / step); j != 0 -> prev + (int)(j * step), else prev.
  With sub = 2 / 4 / 8 the doubles are exact, so `qb_conv` does it in integers: the k-th sub-beat is prev + (k * L >> log2 sub).
* "Mode" in the hot cue / loop code: after a quantized press the 700 either jumps at once aligned to the previous beat (mode 1:
  pressed within 1/32 beat after a beat) or waits for the next beat (mode 2). The MK2 changes only the mode-2 target.
* All the 700 sites hand the chosen beat time to `FUN_08c1f6c2(ms, &hi, &lo)` (ms -> sample position; clobbers r1..r7, keeps
  r0, mach, macl) through their own pool words:

| pool word | loaded at | call returns to | frame (caller r15 +): prev / next / pos / mode | direction |
| --- | --- | --- | --- | --- |
| `0x08c0b0f8` | `0x08c0b014`, `0x08c0b042` | `0x08c0b022`, `0x08c0b05a` | 0x18 / 0x2c / 0x7c / 0xb8 (= 2) | next, previous |
| `0x08c0e61c` | `0x08c0e474` (mode 1), `0x08c0e492` | `0x08c0e4a0` (mode 2 only) | 0x30 / 0x44 / 0xc0 | next |
| `0x08c0a16c` | `0x08c09fae` | `0x08c09fbc` | 0x18 / 0x2c / 0x60 | next |
| `0x08c0f01c` | `0x08c0ef06` | `0x08c0ef1c` | 0x14 (ctx+0x378) / 0x18 (ctx+0x368) / ctx+0x334 | r9 ? next : previous |
| `0x08c0f318` | `0x08c0f066` | `0x08c0f078` | as above | as above |

  The frame slots were read off the disassembly (e.g. the hot cue: `@(r15+0xa4) = pos - prev` from `@(r15+0x7c)` and
  `@(r15+0x18)`; the loop handler: `pos = @(r15+0xc0); sub r4,r5; cmp/hi r6,r5` decides mode 1 / 2 exactly like the MK2's
  `0x093396ac`) and checked by tracing two hot cue presses (the stage 3 target equals the MK2 rule).
* QUANTIZE gate: command flag ctx `+0x64` bit 1 (on the 700 a loop command has it 3 with QUANTIZE on, 0 with it off; the MK2 builder
  sets this bit together with the subdivision). `qb_conv` uses the sub-beat only with that bit set, the value != 1 Beat, a known
  return address, mode 2 where the site has a mode, and next > prev; anything else goes to the stock convert untouched.

## Storage

* Settings record byte 5 bits 3..4 (bit 5 is stage 16's BPM WITH TWO DECIMALS): packer hook `qb_pack` writes them into
  the current record buffer (`0x0b707dd0 + index * 40`, index `0x0e7341ec`; clear mask `0xe7`) and continues into the
  previous hook (stage 2's); the reader `qb_unpack` sets the value at boot (`and #3`; r5 = 0: 1 Beat). After picking 1/4 both buffers read byte 5 = 0x14.
* MYSETTING.DAT: the builder `FUN_08d994a8` writes body `+0x18..+0x1f` = 0 (`0x08d99530..`) and the stick / LINK appliers
  (`FUN_08d995b6`, `FUN_08da4de0`) never read `+0x18`. `qb_save_tail` (the literal of the stage 2 tail patch at `0x08d995ac`)
  writes `+0x18 = 0x80 | v` and jumps on to stage 2's tail; `qb_load` / `qb_link` wrap the stage 2 wrappers and apply 0x80..0x83
  after a successful stock apply (the packer then runs once, in the stock caller). SAVE writes 0x82 for 1/4 under a valid CRC.

## The hot cue fields and DUPLICATION

One field table, `src/mysettings_fields.py`: data byte d sits at MYSETTING body `+8+d` and DUPLICATION packet `+0x2c+d`; the
byte is `0x80 | code`. This stage's `MF_tab` carries d = 16 QUANTIZE BEAT VALUE (word QV), 17 HOT CUE AUTO LOAD (stage 1's
AUTOLD, code = 2 - AUTOLD: the MK2 / rekordbox order is 0 OFF / 1 ON / 2 rekordbox SETTING, stage 1's 0 rekordbox / 1 ON /
2 OFF) and 18 HOT CUE COLOR (stage 1's ST). `mf_put` (SAVE tail, DUPLICATION) and `mf_get` (LOAD, LINK) walk it.

* MK2 (app at 0x08000000): builder `+0x18 = FUN_0943e698()|0x80` (0x094f66c0), `+0x19 = FUN_0943e6f6()|0x80` (0x094f66ca),
  `+0x1a = [0x0c7a4850+0x80]|0x80` (0x094f66d6); DUPLICATION receiver FUN_095040b8 applies `+0x18` via the QV setter
  FUN_0943e684 (> 3 -> 0), `+0x19` via FUN_0943e6e6 (> 2 -> 2) and stores `+0x1a & 0x7f` (0x0950444c..0x09504494), each only
  with bit 7; it also applies `+0x25` (phase meter, 0x095045ba). Its sender writes `+0x3c / +0x3d / +0x3e` (0x09503f0e /
  0x09503f1e / 0x09503f2e) and `+0x49 = 0` (0x09503fe0). The 700 ignores an unknown code instead of clamping (old files have 0).
* 700 sender FUN_08da4aae (log 'デュプリケーション情報送信(DUPLICATION) →UDP', literal 0x08da4dd4): builds the 76-byte
  type-0x34 packet at 0x0ba33cc4 (r12) field by field, stores 0 at `+0x3c..+0x43` (0x08da4c60..0x08da4c80) and `+0x49..+0x4b`
  (0x08da4d1a..0x08da4d24), then `mov.l 0x08da4dd0,r5` (0x08da4d12, the pool word's only load) / `jsr @r5` (0x08da4d26) with
  `mov r14,r4` in the delay slot - the unlock FUN_08cfc186 (`tst r4,r4; bf rts; jmp 0x08dff264`) of the lock FUN_08cfc160
  taken at 0x08da4bb6 - and then copies the packet to its stack (memcpy 0x08e1d2e0, 76 bytes) and sends it (0x08dfbd1c).
  `qb_dup` sits on that pool word: the three bytes, then the unlock with r4..r7 and pr as the sender left them.
* The stock callers pack after the apply, so the wrappers do not pack themselves:
  `0x08d97fe4: mov.l 0x08d981e0 (FUN_08d995b6),r3; jsr @r3; ... tst r0,r0; bf/s 0x08d98006` -> `0x08d98006: mov.l
  0x08d981e4 (FUN_08d69b92),r10; jsr @r10`; `0x08d983be ... bf/s 0x08d98434` -> `0x08d98434: mov.l 0x08d986b0
  (FUN_08d69b92),r12; jsr @r12`; DUPLICATION / LINK receive `0x08d9e2a2: mov.l 0x08d9e3d4 (FUN_08da4de0),r3; jsr @r3; ...
  cmp/eq #1,r0; bt/s 0x08d9e2b6` -> `0x08d9e2b6: mov.l 0x08d9e3d8 (FUN_08d69b92),r5; jsr @r5`. FUN_08d69b92's entry is the
  hooked chain head, so that one pack carries every field. `verify_dup.py` runs these three callers on the finished app.
