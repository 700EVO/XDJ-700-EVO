"""XDJ-700 v1.15: INSTANT DOUBLES (Tweaks stage 9) - the XDJ-1000MK2's instant doubles and its SYNC "- INST.D." button.

Built on the output of the earlier stages (chainable); see ../docs/instd_FINDINGS.md.

What the MK2 does (its code)
----------------------------
* Holding [BEAT SYNC (INST.D.)] for 1 s on a player that is not the sync master loads the master's track over LINK and
  starts it at the master's position, in sync ("SyncOnTrackDuplicate", its log strings). The SYNC handler posts flag
  event 0x01000000 for the long touch (MK2 FUN_09540e52, 700 twin FUN_08d531f8: the same events); the deck task
  (MK2 FUN_094faff8 at 0x094fc1fa, 700 FUN_08d9e47c at 0x08d9ea26) checks: the sync state (MK2 FUN_09444ef4, 700
  FUN_08cfa664: base 0x0a8bcdfc + 0x1504) is 1 OR 0, this deck is not the master, there is a master and it is a player,
  its track is a rekordbox track -> the D&D load request FUN_09440564 / FUN_08cf6150(track, 3) (message 0x40f / 0x40d).
* The 700 has all of it, but only while sync is already on, in two places:
  - its SYNC handler arms the 1 s timer on the touch only when the sync state is not 0 (0x08d5322c `tst r0,r0` /
    `bf/s arm`); with sync off the touch itself posts 0x1000 (sync on) and a long touch never happens. The MK2's
    handler arms the timer on every touch; its release posts 0x1000 / 0x4000 by the same state, as the 700's does.
  - the deck task's gate accepts only state 1 (`cmp/eq #1,r0` at 0x08d9ea4a); the MK2 checks 1, then 0 (0x094fc21e /
    0x094fc22e).
* The MK2 does NOT turn sync on for the long touch: its handler posts only 0x01000000, the deck task's branch sends
  the D&D request with no sync store, and its sync-on code (state = 1, popup 0x37) is reached only by events
  0x1000 / 0x2000 (`tst #0x3000` at 0x094fc04a, as the 700's 0x08d9e860) and a 3 s key hold (FUN_0949d41e = 700
  FUN_08d52dde). The D&D receivers (MK2 FUN_094d3cd6 / 700 FUN_08d7c8dc) and load handlers match.
* The start at the master's position:
  the engine load command (cmd 2, 0x08d2efa8 / MK2 0x0947a010) carries bit 31 (load mode 1, set by both firmwares for
  the duplicate) and bit 30 (start where the master is). Bit 30 comes from the load start's "same track as player n,
  and player n playing" test: 700 at 0x08d3a1a0 (into FUN_08d3a8ac's r4), MK2 at 0x09485fe8 (into its record
  0x0d5ae7f8 + 0x24, read at 0x0948678a). The 700's test first requires the sync state to be 1 (FUN_08cfa664 at
  0x08d3a1c8, `cmp/eq #1` at 0x08d3a1d0) and so starts a sync-off duplicate at the cue; the MK2's has no such
  condition (it also takes player state 4 besides 3) and starts it where the master is, SYNC staying off.
* The hidden follow (MK2 flag 0x0d5ae9bc, a word): the load start clears it (0x09485fc8) and sets it to 1 when bit 30
  is set while the sync state is not 1 (0x094860c0). Its sync-follow function (FUN_0948ec50, 700 twin FUN_08d411e4:
  the same code, the same registers) then counts the deck as synced while the flag is set: 1 = until the load is done,
  then (2 from the load-done step 0x09497d20, after FUN_094868ca, the record clear) one more per call up to 1000,
  ending early when this deck was the master (0x0d5ae914 == 0, 700 0x0b6c3eb4) or the follow state (0x0d5ae918, 700
  0x0b6c3eb8) is 0, 2 or 7; when it ends with sync off it releases the follow (FUN_094f9f22, 700 twin FUN_08d9cab6:
  stop-follow(0), then its tempo step). Outer deck states 0xb / 0xe clear the flag (0x09497d9e, 0x09497dee). SYNC
  stays off throughout. A second load-done step (0x094983c2) sits in a function nothing calls (700 twin 0x08d4c9bc).
* The SYNC button: the MK2's part has 8 images, 1477..1480 with "- INST.D." and 1481..1484 plain (= the 700's 898..901,
  pixel for pixel). Its main screen (FUN_09524d44 at 0x09526752) shows model state 0 / 1 / 2 / 3 as index base + 2 / 0 /
  3 / 1, base = 4 (plain) when FUN_09444d92 (700 twin FUN_08cfa630: base + 0x1674 == 4, the PC control mode), else 0.
  The 700 (FUN_08db8864 at 0x08db9e2a, part 0x13) uses the same mapping with base 0 on its 4 images 898..901.

How it is done here
-------------------
* Position: the 700's sync condition before the same-track test (0x08d3a1d0 `cmp/eq #1,r0`) becomes `sett`, as the
  MK2's test has none: a sync-off duplicate starts where the master is, and so does any load of the track a linked
  player is playing (the MK2 manual's first instant-doubles case). The master's player state test (0x08d3a1fa, `== 3`)
  also takes 4, looping, as the MK2's (0x0948601a / 0x0948601e).
* Hidden follow, the MK2's code on the 700's twins, with its own flag word (IDF) in this stage's area:
  - load start (0x08d3a34e, the join after the test, r13 = bit 30): IDF = 1 if bit 30 and the sync state is not 1,
    else 0 (the MK2's clear before the test and set after it); then the displaced store and call;
  - the follow function (0x08d41284, before its unlock): the MK2's flag block, word for word (r10 = the sync state it
    goes on with, r12 = not master, r14 = the FPSCR mask, as in the MK2's), then the displaced unlock call;
  - the steps by caller of the record clear FUN_08d3ac6a (= MK2 FUN_094868ca; the hook runs its body, then looks at
    pr): after the load-done call (0x08d4c568, and the uncalled twin at 0x08d4c9d4) IDF 1 -> 2; after the outer state
    0xb / 0xe calls (0x08d4bf1e, 0x08d4beea) IDF = 0; any other caller, nothing.
* Touch: the `tst r0,r0` of the SYNC handler's touch branch (0x08d5322c) becomes `clrt`: the timer is armed on every
  touch, as the MK2's (the state getter is still called; the release path is unchanged). Sync off + a short touch: sync
  turns on at the release instead of the touch, as on the MK2.
* Gate: the fall-through after the 700's `cmp/eq #1` (0x08d9ea52: `bra fail; nop`) becomes `tst r0,r0; bf fail2`
  (fail2 = the next check's own `bra fail; nop` at 0x08d9ea64): state 1 and state 0 go on, anything else fails, as the
  MK2. Four bytes; r0 and FPSCR are as the stock code leaves them there.
* Button: image ids 898..901 go through an own entry in the accessor chain (in front of the previous owner): while
  base + 0x1674 != 4 it returns the MK2's images 1477..1480 (copied here, raw), else the stock plain images. The 700's
  4-image part and state mapping stay as they are; the result is the MK2's 8-image choice.

usage: build_instd.py <in app (previous stage)> <out app> <XDJ-1000MK2 app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000

# ------------------------------------------------------------------------------------------------ stock addresses (700)
PRESS = 0x08d5322c                                      # FUN_08d531f8, touch edge: tst r0,r0 (sync state) / bf/s arm-timer
PRESS_STOCK = [0xd57b, 0x450b, 0x0009, 0x066a, 0x2008, 0xd177, 0x2619, 0x8f16, 0x466a]   # 0x08d53224..
ARM = 0x08d53262                                        # r0 = get-ms (FUN_08cfbf5c); 0x0e733d94 = r0; return
SYNC_FN, CTL_FN_LIT, STATE_FN_LIT2, GETMS_LIT, TIMER_LIT = 0x08d531f8, 0x08d53408, 0x08d53414, 0x08d53428, 0x08d5341c
GROUP_LIT, SETFLG_LIT, GROUP_PTR, SET_FLG = 0x08d53418, 0x08d53420, 0x0a8bcde0, 0x08e009ac   # the deck task's flag group
POS = 0x08d3a1d0                                        # load start: `cmp/eq #1,r0` on the sync state before the same-track test
POS_STOCK = [0xd450, 0x440b, 0x0009, 0x056a, 0x8801, 0x25e9, 0x8f3f, 0x456a]   # 0x08d3a1c8.. (bf/s 0x08d3a256)
POS_LIT, POS_SKIP = 0x08d3a30c, 0x08d3a256              # its getter literal (FUN_08cfa664), the no-bit-30 path
ST, ST_BACK = 0x08d3a1fa, 0x08d3a204                    # load start: the master's player state `== 3` (MK2: 3 or 4)
ST_STOCK = [0x002e, 0x8803, 0x8b2a, 0x66f3, 0x2f66]     # mov.l @(r0,r2),r0 / cmp/eq #3,r0 / bf POS_SKIP / mov r15,r6 / push r6
LS, LS_BACK = 0x08d3a34e, 0x08d3a358                    # load start: the join after the same-track test (r13 = bit 30)
LS_STOCK = [0x0d29, 0xd690, 0xe200, 0x2620, 0xd28f, 0xe102, 0xd48f, 0x440b, 0x2212, 0x056a, 0x64d3]   # 0x08d3a344..
LS_264, LS_FN = 0x0b6c4264, 0x08d4b2aa                  # the displaced store ([0x0b6c4264] = 2) and call (no arguments)
FOL, FOL_BACK = 0x08d41284, 0x08d41290                  # FUN_08d411e4 (MK2 FUN_0948ec50): its unlock call, the flag block's place
FOL_STOCK = [0xd50f, 0x450b, 0x0009, 0x026a, 0x2aa8, 0x22e9, 0x8f1e, 0x426a]   # unlock / sts / tst r10 / and / bf/s / lds
UNLOCK = 0x08dff264                                     # MK2 0x09587dd4
FOL_A, FOL_B = 0x0b6c3eb4, 0x0b6c3eb8                   # "not master" last time, the follow state (MK2 0x0d5ae914 / 0x0d5ae918)
REL = 0x08d9cab6                                        # MK2 FUN_094f9f22: stop-follow(0) + tempo step
STOPF = 0x08d4dd2e                                      # stop-follow (MK2 0x09499dc4)
REC, REC_TAB = 0x08d3ac6a, 0x0b6c3cb8                   # FUN_08d3ac6a (MK2 FUN_094868ca): clear player n's 24-byte record
REC_STOCK = [0x644c, 0xd176, 0xe500, 0x6243, 0x4200, 0x324c, 0x4208, 0x4200, 0x321c, 0x2252, 0x1251, 0x1252, 0x1253,
             0x1254, 0x000b, 0x1255]
REC_STEP = [0x08d4c56c, 0x08d4c9d8]                     # return addresses: load done (MK2 0x09497d20; 0x094983c2's twin)
REC_CLEAR = [0x08d4bf22, 0x08d4beee]                    # outer deck state 0xb / 0xe (MK2 0x09497d9e / 0x09497dee)
GATE = 0x08d9ea52                                       # FUN_08d9e47c: fall-through after `cmp/eq #1,r0` (sync state)
GATE_HEAD = [0x4e0b, 0x4c6a, 0x016a, 0x8801, 0x21d9, 0x8d02, 0x416a, 0xa0ad, 0x0009]   # 0x08d9ea44..0x08d9ea54
FAIL2 = 0x08d9ea64                                      # the next check's `bra 0x08d9ebb0; nop`
FAIL = 0x08d9ebb0                                       # "SyncOnTrackDuplicate ... ignored (master invalid)" log
LONG_TEST = 0x08d9ea26                                  # mov #1,r12 / shll8 / shll16 / tst r12,r14: event 0x01000000
STATE_FN, STATE_LIT = 0x08cfa664, 0x08d9eb88            # sync state getter (MK2 FUN_09444ef4) and its literal
LOAD_FN, LOAD_LIT = 0x08cf6150, 0x08d9eba4              # D&D load request (MK2 FUN_09440564), called with mode 3
LOG_ACCEPT, LOG_ACCEPT_LIT = 0xa80d14ec, 0x08d9eb84     # "SyncOnTrackDuplicate request accepted"
CTL_FN = 0x08cfa630                                     # base + 0x1674 == 4 (MK2 FUN_09444d92: plain SYNC)
BASE = 0x0a8bcdfc                                       # the link state block (FUN_08cfa630's literal at 0x08cfa824)
CTL = BASE + 0x1674
ACC, ACC_LIT = 0x08b29708, 0x08b29710                   # image accessor; stage 1's head: mov.l @(1,pc),r0 / jmp @r0 / nop / nop
ACC_HEAD = [0xd001, 0x402b, 0x0009, 0x0009]
SYNC_ID0 = 898                                          # the 700's SYNC images 898..901 (on, on lit, off, off lit)
DIRBASE = 0x08100000
SYNC_PART = 0x08e3833c                                  # main screen layout: part [6, 1, 0] + its 4 image entries

# ------------------------------------------------------------------------------------------------ the look (MK2)
MK2_DIR = 0x08120000
MK2_INSTD = [1477, 1478, 1479, 1480]                    # SYNC - INST.D. (on, on lit, off, off lit)
MK2_PLAIN = [1481, 1482, 1483, 1484]                    # SYNC (= the 700's 898..901)

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)
mk2 = open(sys.argv[3], 'rb').read()
AREA = (B + len(img) + 0xfff) & ~0xfff                  # the first free 4 KB page after the input image, eight pages
AREA_END = AREA + 0x8000
if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def hw(a, n): return [u16(a + 2 * i) for i in range(n)]
def mk2u16(a): return struct.unpack_from('<H', mk2, a - B)[0]
def mk2u32(a): return struct.unpack_from('<I', mk2, a - B)[0]


def mk2_image(mid):
    r = MK2_DIR + mid * 44
    w, h, off = mk2u16(r + 4), mk2u16(r + 6), mk2u32(r + 32)
    assert mk2[r + 24 - B] == 2 and mk2[r + 25 - B] == 0, f"MK2 image {mid} format"
    return w, h, mk2[MK2_DIR + off - B:MK2_DIR + off + w * h * 2 - B], bytes(mk2[r - B:r + 44 - B])


def img700(i):
    r = DIRBASE + i * 44
    w, h, off = u16(r + 4), u16(r + 6), u32(r + 32)
    return w, h, bytes(img[DIRBASE + off - B:DIRBASE + off + w * h * 2 - B])


assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 9 area not free"
# stock code we rely on
assert hw(PRESS - 8, 9) == PRESS_STOCK and PRESS - 8 + 14 + 4 + 2 * 0x16 == ARM, "SYNC handler touch branch"
assert hw(ARM, 7) == [0xd271, 0x420b, 0x0009, 0xd76c, 0x4f26, 0x000b, 0x2702], "SYNC handler: arm the hold timer"
assert u32(CTL_FN_LIT) == CTL_FN and u32(STATE_FN_LIT2) == STATE_FN and u32(GETMS_LIT) == 0x08cfbf5c and \
    u32(TIMER_LIT) == 0x0e733d94, "SYNC handler literals (control mode, sync state, get-ms, hold timer)"
assert u32(GROUP_LIT) == GROUP_PTR and u32(SETFLG_LIT) == SET_FLG, "SYNC handler: flag group pointer and set_flg"
assert hw(POS - 8, 8) == POS_STOCK and u32(POS_LIT) == STATE_FN and POS - 8 + 12 + 4 + 2 * 0x3f == POS_SKIP, \
    "load start: the sync condition of the same-track test"
assert hw(ST, 5) == ST_STOCK and ST % 4 == 2 and ST + 4 + 4 + 2 * 0x2a == POS_SKIP and u32(0x08d3a318) == 0x0a8d01c8, \
    "load start: the master's player state test"
assert hw(LS - 10, 11) == LS_STOCK and LS % 4 == 2 and u32(0x08d3a58c) == LS_264 and u32(0x08d3a590) == LS_FN and \
    u32(0x08d3a588) == 0x0b6c4280, "load start: bit 30 path (movt r13) and the join after it"
assert hw(LS_FN, 4) == [0xd610, 0xe200, 0x000b, 0x2622], "FUN_08d4b2aa: [0x0b6c4310] = 0, no arguments"
assert hw(0x08d3a1b4, 2) == [0x8d04, 0xed00], "load start: r13 = 0 before the test"
assert hw(FOL, 8) == FOL_STOCK and FOL % 4 == 0 and u32(0x08d412c4) == UNLOCK, "follow function: its unlock call"
assert hw(0x08d411f8, 4) == [0xd12c, 0xde2d, 0xda2d, 0xdb2e] and u32(0x08d412ac) == 0x08dff1d0 and \
    u32(0x08d412b0) == 0xffe7ffff and u32(0x08d412b4) == STATE_FN, "follow function: lock, r14 = mask, r10 = getter"
assert hw(0x08d41210, 1) == [0x6a03] and hw(0x08d4122a, 5) == [0x0029, 0xca01, 0x2008, 0x8d26, 0x6c03], \
    "follow function: r10 = the sync state, r12 = not master"
assert u32(0x08d41514) == FOL_A and u32(0x08d412c8) == FOL_B == u32(0x08d41508) and u32(0x08d412cc) == STOPF, \
    "follow function: A / B / stop-follow"
assert hw(REL, 6) == [0x2fe6, 0x4f22, 0x7ff0, 0xd148, 0xde3d, 0x410b] and u32(0x08d9cbe0) == STOPF, \
    "FUN_08d9cab6: stop-follow(0) first (MK2 FUN_094f9f22)"
assert hw(REC, 16) == REC_STOCK and REC % 4 == 2 and u32(0x08d3ae48) == REC_TAB, "FUN_08d3ac6a, the record clear"
for r in REC_STEP + REC_CLEAR:
    w = hw(r - 4, 2)
    n = (w[0] >> 8) & 15
    assert w[0] & 0xf0ff == 0x400b and w[1] == 0x6403, f"{r:#x}: after jsr / mov r0,r4"
    assert any(u16(p) >> 12 == 0xd and (u16(p) >> 8) & 15 == n and u32((p & ~3) + 4 + (u16(p) & 0xff) * 4) == REC
               for p in range(r - 16, r - 4, 2)), f"{r:#x}: a call of FUN_08d3ac6a"
assert hw(GATE - 14, 9) == GATE_HEAD, "sync state gate (FUN_08d9e47c 0x08d9ea44..)"
assert hw(FAIL2, 2) == [0xa000 | ((FAIL - FAIL2 - 4) // 2), 0x0009], "the next check's bra fail / nop"
assert hw(LONG_TEST, 4) == [0xec01, 0x4c18, 0x4c28, 0x2ec8], "long touch event test (0x01000000)"
assert u32(STATE_LIT) == STATE_FN and u32(LOAD_LIT) == LOAD_FN and u32(LOG_ACCEPT_LIT) == LOG_ACCEPT
assert img[LOG_ACCEPT - 0xa0000000 - B:LOG_ACCEPT - 0xa0000000 - B + 26].endswith(b'SyncOnTrackDuplicate'), "log string"
assert hw(STATE_FN, 6) == [0xd66f, 0xe015, 0x4018, 0x7004, 0x000b, 0x006e], "FUN_08cfa664: base + 0x1504"
assert hw(CTL_FN, 8) == [0xd67c, 0xe016, 0x4018, 0x7074, 0x006e, 0x8804, 0x000b, 0x0029], "FUN_08cfa630: base + 0x1674 == 4"
assert u32(0x08cfa824) == BASE, "link state block (both getters' literal)"
assert hw(ACC, 4) == ACC_HEAD, "image accessor head (stage 1)"
ACC_PREV = u32(ACC_LIT)
# the SYNC part: 4 image entries [1, 1, pos, id, key, 1] after its [6, 1, 0]
assert struct.unpack_from('<3I', img, SYNC_PART - B) == (6, 1, 0), "SYNC part header"
for k in range(4):
    e = struct.unpack_from('<6I', img, SYNC_PART + 12 + 24 * k - B)
    assert e == (1, 1, 0x00160282, SYNC_ID0 + k, 0xffff00ff, 1), f"SYNC part entry {k}: {e}"
assert struct.unpack_from('<3I', img, SYNC_PART + 12 + 96 - B)[0] == 6, "4 entries in the SYNC part"
# the MK2's plain SYNC images are the 700's, and its INST.D. images have the same size
for k in range(4):
    w, h, px, _ = mk2_image(MK2_PLAIN[k])
    assert img700(SYNC_ID0 + k) == (w, h, px), f"700 image {SYNC_ID0 + k} != MK2 {MK2_PLAIN[k]}"
    wi, hi_, _, _ = mk2_image(MK2_INSTD[k])
    assert (wi, hi_) == (w, h) == (72, 53), f"MK2 image {MK2_INSTD[k]} size"

# ------------------------------------------------------------------------------------------------ data
cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


RECS, PIX = alloc(4 * 44), []
for k, mid in enumerate(MK2_INSTD):
    w, h, px, mrec = mk2_image(mid)
    pix = alloc(w * h * 2, 32)
    put_bytes(pix, px)
    rec = bytearray(mrec)
    rec[3] = 2                                          # what the accessor fills in: format, pixels, pitch, no alpha
    struct.pack_into('<I', rec, 0xc, pix)
    struct.pack_into('<H', rec, 0x10, w * 2)
    struct.pack_into('<I', rec, 0x14, 0)
    struct.pack_into('<I', rec, 0x20, pix - DIRBASE)
    put_bytes(RECS + 44 * k, bytes(rec))
    PIX.append(pix)
IDF = alloc(4)                                          # the hidden-follow flag (MK2 0x0d5ae9bc): 0 off, 1 loading, 2.. counting
put32(IDF, 0)
code_addr = alloc(0, 4)

sym = dict(RECS=RECS, CTL=CTL, ACC_PREV=ACC_PREV, SYNC_ID0=SYNC_ID0, STATE_FN=STATE_FN, IDF=IDF, POS_SKIP=POS_SKIP,
           ST_BACK=ST_BACK, LS_BACK=LS_BACK, LS_264=LS_264, LS_FN=LS_FN, FOL_BACK=FOL_BACK, UNLOCK=UNLOCK, FOL_A=FOL_A,
           FOL_B=FOL_B, REL=REL, REC_TAB=REC_TAB, STEP0=REC_STEP[0], STEP1=REC_STEP[1], CLR0=REC_CLEAR[0],
           CLR1=REC_CLEAR[1])
asm = f"""
; ================================================================ SYNC images 898..901 -> the MK2's "SYNC - INST.D."
; entered from the accessor head (mov.l @(1,pc),r0 / jmp @r0) with r4 = id, pr = the caller. Ours: r0 = the record (filled
; in as the accessor would); r1 / r2 scratch (r2 restored), macl kept. The MK2 shows its plain SYNC images (= the 700's)
; while FUN_09444d92 (700 FUN_08cfa630: link block + 0x1674 == 4) holds; else the INST.D. ones. Other ids: on to the
; previous owner (r0 = its address, as the head leaves it).
id_acc:
    mov.l r2,@-r15
    mov.w I_id0,r1
    mov r4,r0
    sub r1,r0
    mov #4,r1
    cmp/hs r1,r0
    bt ia_prev
    mov.l I_ctl,r1
    mov.l @r1,r1
    mov #4,r2
    cmp/eq r2,r1
    bt ia_prev                  ; PC control mode: the plain SYNC (the stock images)
    mov r0,r1                   ; index * 44 = index * 4 + index * 8 + index * 32
    shll2 r0
    shll2 r1
    shll r1
    add r1,r0
    shll2 r1
    add r1,r0
    mov.l I_recs,r1
    add r1,r0
    rts
    mov.l @r15+,r2
ia_prev:
    mov.l @r15+,r2
    mov.l I_prev,r0
    jmp @r0
    nop
I_id0:
    .word {SYNC_ID0}
.align 4
I_ctl:
    .long {CTL:#x}
I_recs:
    .long {RECS:#x}
I_prev:
    .long {ACC_PREV:#x}

; ================================================================ load start: the master's player state (0x08d3a1fa)
; r0 = its offset in the player table at r2 (the displaced load). 3 (playing) or 4 (looping) go on to the same-track
; test, as the MK2's 0x0948601a / 0x0948601e; anything else to the no-bit-30 path. r1 is free (0x08d3a204 sets it).
id_st:
    mov.l @(r0,r2),r0
    cmp/eq #3,r0
    bt st_ok
    cmp/eq #4,r0
    bt st_ok
    mov.l S_skip,r1
    jmp @r1
    nop
st_ok:
    mov r15,r6                  ; the displaced instructions (0x08d3a200, 0x08d3a202)
    mov.l r6,@-r15
    mov.l S_back,r1
    jmp @r1
    nop
.align 4
S_skip:
    .long {POS_SKIP:#x}
S_back:
    .long {ST_BACK:#x}

; ================================================================ load start: the hidden-follow flag (0x08d3a34e)
; every load comes here after the same-track test; r13 = its result (bit 30, 0 / 1), r14 = the FPSCR mask, r0..r7
; free (the displaced call clobbers them). MK2 0x09485fc8 / 0x094860c0: IDF = 0, and 1 when bit 30 is set while the
; sync state is not 1. Then the displaced [0x0b6c4264] = 2 / FUN_08d4b2aa, r5 = FPSCR as 0x08d3a356 leaves it.
id_ls:
    mov.l L_idf,r1
    mov #0,r2
    mov r13,r0
    cmp/eq #1,r0
    bf ls_put
    mov.l L_state,r4
    jsr @r4                     ; FUN_08cfa664: the sync state
    nop
    sts fpscr,r5
    and r14,r5
    lds r5,fpscr
    mov.l L_idf,r1
    mov #0,r2
    cmp/eq #1,r0
    bt ls_put
    mov #1,r2
ls_put:
    mov.l r2,@r1
    mov.l L_264,r2
    mov #2,r1
    mov.l L_fn,r4
    jsr @r4
    mov.l r1,@r2
    sts fpscr,r5
    mov.l L_back,r1
    jmp @r1
    nop
.align 4
L_idf:
    .long {IDF:#x}
L_state:
    .long {STATE_FN:#x}
L_264:
    .long {LS_264:#x}
L_fn:
    .long {LS_FN:#x}
L_back:
    .long {LS_BACK:#x}

; ================================================================ follow function: the MK2's flag block (0x08d41284)
; FUN_08d411e4 = MK2 FUN_0948ec50, the same registers: r10 = the sync state it goes on with, r12 = not master (unused
; here), r14 = the FPSCR mask; r0..r7 free (the unlock call follows). MK2 0x0948ecf2..0x0948ed46: flag 1 -> synced;
; 2.. -> synced and one more, up to 1000, unless A (this deck was the master) or B (the follow state) is 0, 2 or 7;
; when it ends with sync off, the release (FUN_08d9cab6). Then the displaced unlock / sts / tst r10 / and, back to
; 0x08d41290 (bf/s on T, lds r2,fpscr).
id_fol:
    mov.l F_idf,r4
    mov.l @r4,r6
    tst r6,r6
    bt fol_done
    mov r6,r0
    cmp/eq #1,r0
    bf fol_cnt
    bra fol_done
    mov #1,r10
fol_cnt:
    mov.l F_a,r5
    mov.l @r5,r2
    tst r2,r2
    bt fol_zero
    mov.l F_b,r1
    mov.l @r1,r0
    tst r0,r0
    bt fol_zero
    cmp/eq #2,r0
    bt fol_zero
    cmp/eq #7,r0
    bt fol_zero
    mov #4,r2
    add #1,r6
    shll8 r2
    mov #1,r10
    add #-24,r2                 ; 1000
    cmp/gt r2,r6
    bt/s fol_zero
    mov.l r6,@r4
    bra fol_done
    nop
fol_zero:
    mov #0,r2
    mov.l r2,@r4
    tst r10,r10
    bf fol_done
    mov.l F_rel,r6
    jsr @r6                     ; FUN_08d9cab6 (MK2 FUN_094f9f22)
    nop
    sts fpscr,r7
    and r14,r7
    lds r7,fpscr
fol_done:
    mov.l F_unl,r5
    jsr @r5
    nop
    sts fpscr,r2
    tst r10,r10
    and r14,r2
    mov.l F_back,r1
    jmp @r1
    nop
.align 4
F_idf:
    .long {IDF:#x}
F_a:
    .long {FOL_A:#x}
F_b:
    .long {FOL_B:#x}
F_rel:
    .long {REL:#x}
F_unl:
    .long {UNLOCK:#x}
F_back:
    .long {FOL_BACK:#x}

; ================================================================ FUN_08d3ac6a: clear player r4's record, then the flag step
; the stock body, then by the caller (pr); r1, r2, r4, r5 and T clobbered as the stock body does (no caller reads them
; after the call), r0 kept: after the load-done call IDF 1 -> 2 (MK2 0x09497d20), after the outer state 0xb / 0xe calls IDF = 0 (MK2
; 0x09497d9e / 0x09497dee).
id_rec:
    extu.b r4,r4
    mov.l R_tab,r1
    mov #0,r5
    mov r4,r2
    shll r2
    add r4,r2
    shll2 r2
    shll r2
    add r1,r2
    mov.l r5,@r2
    mov.l r5,@(4,r2)
    mov.l r5,@(8,r2)
    mov.l r5,@(12,r2)
    mov.l r5,@(16,r2)
    mov.l r5,@(20,r2)
    sts pr,r4
    mov.l R_idf,r1
    mov.l R_s0,r2
    cmp/eq r2,r4
    bt rec_step
    mov.l R_s1,r2
    cmp/eq r2,r4
    bt rec_step
    mov.l R_c0,r2
    cmp/eq r2,r4
    bt rec_clr
    mov.l R_c1,r2
    cmp/eq r2,r4
    bt rec_clr
    rts
    nop
rec_step:
    mov.l @r1,r2
    mov #1,r4
    cmp/eq r4,r2
    bf rec_ret
    mov #2,r2
    rts
    mov.l r2,@r1
rec_clr:
    rts
    mov.l r5,@r1                ; r5 = 0
rec_ret:
    rts
    nop
.align 4
R_tab:
    .long {REC_TAB:#x}
R_idf:
    .long {IDF:#x}
R_s0:
    .long {REC_STEP[0]:#x}
R_s1:
    .long {REC_STEP[1]:#x}
R_c0:
    .long {REC_CLEAR[0]:#x}
R_c1:
    .long {REC_CLEAR[1]:#x}
"""

a = Asm(code_addr, sym)
a.src(asm)
code = a.assemble()
# no PC-relative load / mova / branch in a delay slot: the SH-4A raises a slot illegal instruction exception (0x1a0)
_DELAYED = lambda w: (w & 0xf000) in (0xa000, 0xb000) or (w & 0xff00) in (0x8d00, 0x8f00) or w == 0x000b or \
    (w & 0xf0ff) in (0x402b, 0x400b, 0x0023, 0x0003)
_PCREL = lambda w: (w & 0xf000) in (0x9000, 0xd000) or (w & 0xff00) == 0xc700 or _DELAYED(w) or (w & 0xff00) in (0x8900, 0x8b00)
_ins = [(pc, int.from_bytes(d, 'little')) for pc, d, line in a.listing if len(d) == 2 and not line.startswith('.')]
for (p0, w0), (p1, w1) in zip(_ins, _ins[1:]):
    assert not (_DELAYED(w0) and p1 == p0 + 2 and _PCREL(w1)), f"illegal delay slot at {p1:#x} ({w1:04x} after {w0:04x})"
assert code_addr + len(code) <= AREA_END, f"code too large ({len(code)})"
put_bytes(code_addr, code)
L = a.labels

# ------------------------------------------------------------------------------------------------ hooks
put16(PRESS, 0x0008)                                    # clrt: always on to the hold timer (MK2 FUN_09540e52)
put16(POS, 0x0018)                                      # sett: the same-track test runs whatever the sync state (MK2)
HEAD2 = lambda t: struct.pack('<HHH', 0xd101, 0x412b, 0x0009) + struct.pack('<I', t)   # at 2 mod 4: mov.l @(1,pc),r1 / jmp @r1 / nop
put_bytes(ST, HEAD2(L['id_st']))
put_bytes(LS, HEAD2(L['id_ls']))
put_bytes(REC, HEAD2(L['id_rec']))
put_bytes(FOL, struct.pack('<HHHH', 0xd101, 0x412b, 0x0009, 0x0009) + struct.pack('<I', L['id_fol']))   # at 0 mod 4
# the gate: `bra fail; nop` -> `tst r0,r0; bf fail2` (state 0 falls through to the next check, as state 1 does)
GATE_NEW = [0x2008, 0x8b00 | ((FAIL2 - GATE - 2 - 4) // 2)]
assert GATE + 2 + 4 + 2 * (GATE_NEW[1] & 0xff) == FAIL2
put16(GATE, GATE_NEW[0])
put16(GATE + 2, GATE_NEW[1])
put32(ACC_LIT, L['id_acc'])

open(sys.argv[2], 'wb').write(img)
syms = dict(labels=L, AREA=AREA, AREA_END=AREA_END, RECS=RECS, PIX=PIX, CTL=CTL, ACC_PREV=ACC_PREV, SYNC_ID0=SYNC_ID0,
            MK2_INSTD=MK2_INSTD, MK2_PLAIN=MK2_PLAIN, code=[code_addr, code_addr + len(code)], IDF=IDF,
            hooks=dict(press=PRESS, pos=POS, gate=GATE, gate_new=GATE_NEW, acc=ACC_LIT, st=ST, ls=LS, fol=FOL, rec=REC))
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=1)
print(f"instant doubles: touch {PRESS:#x}, gate {GATE:#x}, position {POS:#x}, state {ST:#x}, follow flag {IDF:#x} "
      f"(load {LS:#x}, follow {FOL:#x}, steps {REC:#x}), code {code_addr:#x}..{code_addr + len(code):#x} ({len(code)} B), area "
      f"{AREA:#x}..{AREA_END:#x}, SYNC ids {SYNC_ID0}..{SYNC_ID0 + 3} -> MK2 {MK2_INSTD[0]}..{MK2_INSTD[-1]}, "
      f"accessor in front of {ACC_PREV:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
