# INSTANT DOUBLES (Tweaks stage 9) - findings

The XDJ-1000MK2 labels its sync button **SYNC - INST.D.**: a short touch toggles beat sync, and a touch held for one
second on a player that is not the sync master copies the master's track. This stage brings both to the XDJ-700
(v1.15). All addresses are in the 700 app (base 0x08000000) unless they are marked MK2.

## 1. What both firmwares already share

Both apps contain the whole instant-doubles path. Its log strings call it "SyncOnTrackDuplicate", for example
`ｾﾝﾁﾈ: SyncOnTrackDuplicate要求受理した` ("request accepted") at 700 0xa80d14ec / MK2 0xa80f21f4.

| Step | XDJ-700 | XDJ-1000MK2 |
|---|---|---|
| SYNC touch handler (key task) | FUN_08d531f8 | FUN_09540e52 |
| hold timer (1000 ms) | 0x0e733d94, get-ms FUN_08cfbf5c, elapsed FUN_08cfbf70 | elapsed FUN_09446942 |
| flag group of the deck task | *(0x0a8bcde0) (= 0x3f), set_flg FUN_08e009ac | *(PTR_DAT_09541110), set_flg FUN_0958951c |
| events | 0x1000 sync on, 0x4000 sync off (short touch), 0x01000000 long touch | the same |
| deck task, long-touch branch | FUN_08d9e47c at 0x08d9ea26 | FUN_094faff8 at 0x094fc1fa |
| sync state | link block 0x0a8bcdfc + 0x1504 (= 0x0a8be300), FUN_08cfa664 | 0x0c7a30fc + 0x1464, FUN_09444ef4 |
| "this deck is master" / master player | 0x0a8be304 / byte 0x0a8be308 | +0x1468 / +0x146c |
| D&D load request | FUN_08cf6150(track, 3), message 0x40d | FUN_09440564(track, 3), message 0x40f |
| D&D receiver ("MusicD&D") | FUN_08d7c8dc (0x40d branch at 0x08d7cc94) | FUN_094d3cd6 (0x40f branch at 0x094d4004) |
| deck load handler | FUN_08d31c14 (message 0x40f, mode at +0x44) | FUN_0947d222 (message 0x411) |

The long-touch branch checks the following, then logs and calls the D&D request with mode 3:
* the sync state;
* this deck is not the master;
* there is a master, it is a player (FUN_08cf95e8 < 0x11) and it is not this player;
* the master's track is a valid rekordbox track (FUN_08cf78e4 copies 8 bytes from the master's link entry,
  FUN_08cfb526 validates them, and byte 2 must be 1).

The two receivers read the mode at message +0x40 and map mode 3 to load route 1 (r10; the MK2 log calls it
`eLoadRoute`). Their "can load" checks are FUN_08d86c58 and FUN_094df5cc. Both helpers into the SYNC module are
identical (FUN_08d530d6 = FUN_0954074e).

## 2. Where the 700 differs from the MK2

1. **The touch.** The 700 handler arms the hold timer only when the sync state is not 0 (0x08d5322c `tst r0,r0` /
   `bf/s 0x08d53262`). With sync off, the touch posts 0x1000 at once and a long touch never happens. The MK2 handler
   arms the timer on every touch. Its release posts 0x1000 or 0x4000 by the same state, as the 700's does.
2. **The gate.** The deck task accepts only state 1 (`cmp/eq #1,r0` at 0x08d9ea4a). The MK2 checks 1, then 0
   (0x094fc21e / 0x094fc22e).
3. **The button art.** The MK2's SYNC part has 8 images: 1477..1480 "SYNC - INST.D." and 1481..1484 plain SYNC (on,
   on lit, off, off lit). The plain set is pixel-identical to the 700's 898..901, which are the 700's only four (layout
   table 0x08e3833c: part [6, 1, 0] + 4 entries [1, 1, 0x00160282, id, 0xffff00ff, 1]).
   * MK2 main screen FUN_09524d44 at 0x09526752: model state 0/1/2/3 shows index base+2/0/3/1.
     base = 4 (plain) when FUN_09444d92 holds (link block + 0x1664 == 4, the PC control mode), else 0.
   * The 700's FUN_08db8864 at 0x08db9e2a (part 0x13, setter FUN_08db5858, group set-index = vtable +0x38
     FUN_08d211e4, index at group +0x2c) uses the same mapping with base 0.
   * The 700 twin of FUN_09444d92 is FUN_08cfa630 (link block + 0x1674 == 4). The SYNC handler calls it first in
     both firmwares.

## 3. The MK2 traced (an XDJ-1000MK2 linked to a stock XDJ-700 master)

Instant doubles on the MK2, run against a stock XDJ-700 master with breakpoints and write watches on the MK2:

* **Hold with sync off, deck empty.** The long-touch branch runs (0x094fc208). The gate takes state 0 (its second
  check, 0x094fc22c). The D&D request goes out with mode 3, and the load handler gets **mode 1**
  (0x0947d2e4 r0 = 1; one-shot 0x0d1f7350 set at 0x0947d374).
* **Where it starts.** The master had 05:01.0 left at the hold. The copy ran from about 05:01 (04:58.1 three seconds
  later): the master's position at the request.
* **Sync.** It stays **off**: the SYNC button looks the same before and after, and the sync state word (0x0c7a4560) is
  never written.

The MK2's code shows what decides it. Its load start sets bit 30 (start where the master is) in its record 0x0d5ae7f8
+ 0x24 at 0x094860ae; the watch caught the write. Its test at 0x09485fe8 checks:
* the load-pending flag;
* the player number (0x0d5ae94c);
* that player's link-table state, **3 or 4** (table 0x0c7b6f7c, 292 bytes per player);
* FUN_09441dee() == 0;
* that the track being loaded is that player's track (FUN_09445c62).

It has **no sync condition**. Only after setting bit 30 does it read the sync state (0x094860b2). With sync off it
sets 0x0d5ae9bc = 1; the flag's whole life (all seven references to it):

| MK2 site | what | 700 twin |
|---|---|---|
| 0x09485fc8 | load start: flag = 0 | the join after the test, 0x08d3a34c |
| 0x094860c0 | bit 30 set and sync state != 1: flag = 1 | same join (r13 = bit 30) |
| 0x0948ecf2 | sync-follow function FUN_0948ec50: the flag block | FUN_08d411e4 (same code, same registers) |
| 0x09497d20 | load done (inner state 3, after the record clear FUN_094868ca): 1 -> 2 | 0x08d4c568, after FUN_08d3ac6a |
| 0x094983c2 | the same step in a function nothing calls | 0x08d4c9bc (nothing calls it either) |
| 0x09497d9e / 0x09497dee | outer deck state 0xb / 0xe (after the record clear): flag = 0 | 0x08d4bf1e / 0x08d4beea |

The flag block (0x0948ecf2..0x0948ed46): flag 1 -> the function goes on as if synced (r10 = 1). Flag 2.. -> synced and
the flag counts up per call, to at most 1000, unless A (0x0d5ae914, "this deck was not the master") is 0 or the follow
state B (0x0d5ae918) is 0, 2 or 7. When it ends with sync off, FUN_094f9f22 releases the follow (stop-follow(0)
0x09499dc4, then a tempo step). The 700 has the same function (FUN_08d411e4), the same A / B (0x0b6c3eb4 /
0x0b6c3eb8) and the same release (FUN_08d9cab6, which its own sync-off event also calls). It only lacks the flag.

Traced (write watches): B goes 0 -> 1 (forced), 3, 4, then 7 (locked, it stays 7 while SYNC is
on) shortly before the load is done; the flag then steps 1 -> 2, ends on B == 7 (2 -> 0), and the release sets B to 0.
So in practice the hidden follow lasts until the copy is phase-locked, not 1000 calls. SYNC is never lit.

## 4. The 700's version of the same test

* The 700 runs the same test at 0x08d3a1a0 (into FUN_08d3a8ac's r4, then FUN_08d2f082's second argument, then the
  engine load command's bit 30, 0x08d2efa8).
* Its master-table read has no twin pattern on the MK2. Its table is 0x0a8d01c8, 284 bytes per player, and it accepts
  state 3 only.
* Before the test it **requires the sync state to be 1**: FUN_08cfa664 at 0x08d3a1c8, `cmp/eq #1,r0` at 0x08d3a1d0,
  `bf/s` to 0x08d3a256 without bit 30.
* So a sync-off duplicate on the 700 takes mode 1 as on the MK2, but starts at the cue. With the touch and gate patches
  only, the receiver sets mode 1 (`movt r11` at 0x08d7d95c), the load handler gets 1 (0x08d31d08), and the one-shot
  0x0b310464 is set. The copy still starts near the top.
* With sync on, FUN_08d3a8ac was called from 0x08d3a35e with r4 = 1, and the copy started where the master was.
* Engine captures (mailbox 0x3a, FUN_08e0136c): load cmd 2 +0x24 = 0xc0000001 (bit 31 + bit 30) with sync on. With
  sync off it is 0x00000001, after cue commands 0x16 / 0x17.
* The MK2 builder (0x0947a010) is the same code: bit 31 from its one-shot (0x0d1f7344 + 12), bit 30 from its first
  stack argument.

## 5. What stage 9 does

* **Touch** (0x08d5322c): `tst r0,r0` becomes `clrt`, so the timer is armed on every touch, as on the MK2. With sync
  off, a short touch now turns sync on at the release rather than at the touch (MK2 behaviour). The hold branch itself
  stays stock: it posts only 0x01000000, as the MK2's does.
* **Gate** (0x08d9ea52): `bra fail; nop` becomes `tst r0,r0; bf 0x08d9ea64`. State 0 goes on like state 1, as on the
  MK2; 0x08d9ea64 is the next check's own `bra fail; nop`.
* **Position** (0x08d3a1d0): `cmp/eq #1,r0` becomes `sett`, so the same-track test runs whatever the sync state, as the
  MK2's does.
  * A sync-off duplicate now starts where the master is.
  * So does any load of the track a linked player is playing, which is the manual's first instant-doubles case (by
    the code).
* **Looping master** (0x08d3a1fa, 10 bytes, cave `id_st`): the master's player state test takes 3 (playing) or 4
  (looping), as the MK2's (0x0948601a / 0x0948601e).
* **Hidden follow**: the MK2's flag (above) as an own word IDF in the stage area, with the MK2's code at each twin:
  * load start (0x08d3a34e, 10 bytes, cave `id_ls`): IDF = 1 if bit 30 (r13) and the sync state is not 1, else 0;
    then the displaced store and call;
  * follow function (0x08d41284, 12 bytes, cave `id_fol`): the MK2's flag block word for word, then the displaced
    unlock;
  * record clear FUN_08d3ac6a (0x08d3ac6a, 10 bytes, cave `id_rec`): its body, then by return address IDF 1 -> 2
    (load done) or 0 (outer states 0xb / 0xe).
  * The duplicate request block is stock.
* **Button**: ids 898..901 go through an own entry in the image accessor chain. It returns the MK2's 1477..1480 (raw,
  72x53, 4 records + 30.5 KB) unless link block + 0x1674 == 4, in which case the stock images are used.
* **Area**: eight 4 KB pages after the input (0x091df000..0x091e7000 on the Tweaks chain), IDF at 0x091e6830, code
  408 B.

## 6. Verification

* `src/verify_instd.py`:
  * only the hook bytes and the area differ from the input; the SYNC handler's hold branch and the duplicate request
    block are stock;
  * the same-track test runs for sync states 0 / 1 / 2, goes on for master state 3 and 4 and nowhere else (0..17),
    and the stock master-number checks still refuse 0 and 0xff;
  * load start: IDF for bit 30 0 / 1 x sync state 0 / 1 / 2 x any previous value, the displaced store before the call,
    r5 = FPSCR as the stock code leaves it, r13 / pr kept;
  * the flag block against the MK2's own (0x0948ecf2..0x0948ed48 run on the MK2 image): 324 combinations of flag /
    sync / A / B give the same flag, r10 and release call; then the unlock, T = (r10 == 0), r2 = masked FPSCR;
  * the record clear: the same memory as the stock function for players 0 / 1 / 3 / 0x104, and the flag step for the
    load-done callers, the 0xb / 0xe callers and four other callers;
  * the touch branch reaches the timer arm for states 0 / 1 / 2;
  * the gate goes on for 0 / 1 and fails for 2, 3, -1, 0x100, 0x101;
  * the images match the MK2 pixel for pixel, the control mode falls through to the stock images, other ids pass on;
  * no PC-relative load sits in a delay slot.
* The sync-off copy plays on after the follow ends. (An emulated master reports its tempo fader as -100 %, the emulator
  has no tempo fader, and the sync hands that pitch to the copy; the MK2's own copy and a stock 700 switching SYNC off by
  hand stop the same way there. A real player reports its real fader pitch, so the copy keeps playing at the master's
  pitch. When a deck starts to sync, the sync code FUN_08d41106 copies the master's pitch into the deck's fader pitch
  0x0b6c3ec0; when the sync lets go the deck plays at that pitch. With a test image whose copied master pitch reads 0.00 %
  (`mov #0,r1` at 0x08d41130) the sync-off instant double runs the same steps and plays on.)
