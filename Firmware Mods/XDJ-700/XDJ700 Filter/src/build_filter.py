"""XDJ-700 v1.15 TRACK FILTER, stage A (the core): the XDJ-1000MK2's TRACK FILTER on / off in a track list.

On the MK2 a short press of TRACK FILTER in a track list ([TRACK], a playlist's, an album's, ... tracks) turns the
filter on (with the conditions its database server keeps), the list is requested again and redrawn in place, the
header shows a funnel and the track count ("[   9]"); leaving the list turns the filter off again (docs/findings.md
sections 6, 8, 13 and 20). Here:

* **A FILTER key in the top bar**, right after MENU, as the MK2's TRACK FILTER key: a tap = that short press, on the
  browse screen only (UI mode 2, as the MK2's: elsewhere a short press does nothing), a long press ("- EDIT") = the
  TRACK FILTER screen (stage B puts its fs_open in EDITVEC). The key lights up green only while the funnel shows: the
  filter on in the track list the browse screen shows (FILTER_KEY_LIT=never: no green at all, the list header's funnel
  alone shows the filter). As the MK2: a tap turns the filter on only while browse is in a track list the MK2 filters
  (`ft_where`, its FUN_09519f54: list kind 4 at any depth, not under FOLDER / 0x98 / MATCHING, not the search
  results, not the DISC source 3 as the MK2's FUN_0929d476: unused here, the 700's DISC key is FILTER; rekordbox is
  source 4 and still filterable); anywhere else it does nothing and the key stays dark. A tap in the filtered list
  turns it off. The filter's server is recorded with it
  (V_SRC + the source block's conn / slot, `ft_src`: the MK2 keys its on-flag per server, so another LINK player's list
  is not the filtered one); a tap in another server's list turns that one on and, once it accepted, the previous one off
  (`fs_prevoff`, through its source's block while that still names it - across sources; another LINK player's server in
  the LINK source is no longer reachable there and stays as it is; the MK2 can keep both on, ours has one record). It is
  key slot 3, the DISC key the 700 does not have (raw key +0x67 bit 4): its stock handler goes,
  a touch on the key sets that bit (`ft_touch`, in front of the touch handler), and the key table's own stages give the
  tap and the long press. Art (`nav_art.py`): BROWSE, TAG LIST, INFO, MENU 134 -> 118, FILTER 64 (the group's rounded
  right end), PERFORM stock (FILTER_PERFORM=narrow: 126 each, PERFORM 115 with its indicator strip), their
  nodes moved, the stock touch regions 0..3 narrowed; the images go
  through the image lookup, each button's into its own buffer, MENU's together with FILTER's (the nav panel gets no
  node: that would move its global index), in the key's state.
* **The database side** runs in the browse task, which makes every database call: a hook on the entry of its message
  switch (FUN_08b90d64) handles our request kind 0x71c (the MK2's; the 700's switch does not know it):
  - sub 1 (+0x72 = on): request 0x3007 (SetFilterOnOff, built as the 700's own simple requests are, e.g. 0x2804 in
    FUN_08b77428), then the list again (FUN_08b95256(ctx, 0, 1, source), the twin of the MK2's FUN_092c1556; it
    returns the new count), and the selected track kept in view (FUN_08b763e2 = dbcl_GetOffsetCID, request 0x3100,
    with the MK2's window arithmetic of FUN_0929d476);
  - a list command that leaves the list while the filter is on in the source browse shows (browse command 0x709 / 1
    with command 2 BACK, 13 the search: GO_SEARCH_CATEGORY, BROWSE held, or 1 with that same source again: its root):
    0x3007(0) first, as the MK2 sends it on the way out. The 700's server filters every list its builders make while
    it is on (the [PLAYLIST] root comes back empty and a search finds nothing; the MK2's search is unfiltered),
    so this is not optional. Another source (1 with another +0x76, e.g. LINK) keeps it on, as the MK2: back on USB
    its list is still filtered (the key dark meanwhile, `fr_reply`);
  - sub 2 (the INFO jump, `fu_info`): 0x3007(0) without a list request.
* **The UI task's INFO jump and UPDATE_PLAY_TRACK** (FUN_08dcd52c cases 0x1005 / 0x1006, through their literals): as the
  MK2's, the filter goes off before an INFO jump (UI mode 4 / 5, answer 2: `fu_info`) and command 9 (the cursor to the
  playing track by its whole-list place) is skipped while the list shown is the filtered one (`fu_play`).
* **An empty filtered list** keeps the track list's layout: the UI's "the browse list is a track
  list" test FUN_08db10a2 (row 0 a track kind: false for every empty list, so the stock 700 draws the category
  layout's white preview panel) answers yes too while the filtered list shows (`fu_tlist`, 7 of its 8 literals), as the
  MK2's list-kind flag (FUN_09519936) does at the same call sites (docs/findings.md section 22).
* **The redraw**: after posting the request the key handler posts browse command 3 (enter) with +0x76 = 0, +0x78 = 1
  — the MK2's command 0x11, which the 700 lacks; its enter handler has the same +0x76 = 0 path (FUN_08b926ce) — with
  the UI's own bookkeeping (as its enter poster FUN_08db0128 does), so the list redraws in place.
* **The header**: the list screen's enter function (screen 2 of the screen table, display task, every apply) is
  wrapped: while the filter is on in the list the header's right text node (2, right-aligned; the MK2 writes the count
  there too) shows the MK2's "[%4d]" ("[>999]" from 1000) and the header bar (node 67, one of 28 colour variants) is drawn with the MK2's funnel
  (image 0xbe, 24x24 at 547,3 as the MK2's own funnel node): the image lookup hands out a copy of the bar with the
  funnel in it (one buffer, written back to RAM for the 2D engine) while the funnel shows. No GUI node is added, so no
  global object index moves.

Chaining: works on the stock app or after other stages (the key-table init literal, the screen table the manager
init literal points at, the image lookup head, the touch handler literal are taken as found). The original firmware and other projects' outputs
are never modified.

usage: build_filter.py <in app> <out app> <XDJ-1000MK2 app>     (writes <out app>.syms.json)
"""
import sys, struct, json, hashlib, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4asm import Asm
import img_lz
import nav_art

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
D = DATA_RAM - DATA_ROM
RGB_RAM = 0x09400000                            # Colored Waveforms' scratch RAM: appended data must end below it

src = open(sys.argv[1], 'rb').read()
mk2 = open(sys.argv[3], 'rb').read()
img = bytearray(src)
AREA = (B + len(img) + 0xfff) & ~0xfff
AREA_END = AREA + 0x3000
img += b'\xff' * (AREA_END - B - len(img))


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put16(a, v): struct.pack_into('<H', img, a - B, v & 0xffff)
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def m16(a): return struct.unpack_from('<H', mk2, a - B)[0]
def m32(a): return struct.unpack_from('<I', mk2, a - B)[0]
def rom(a): return a - D if DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM) else a


cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur; cur += n
    assert cur <= AREA_END, hex(cur)
    return a


# ---- the browse task: its message switch, the browse context, the database primitives
SWITCH, SW_RESUME = 0x08b90d64, 0x08b90d70
assert [u16(SWITCH + 2 * i) for i in range(6)] == [0x2f96, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x9391], \
    "the browse task's switch FUN_08b90d64 changed (or is hooked already)"
assert struct.unpack_from('<h', img, 0x08b90e94 - B)[0] == -0x88   # the displaced `mov.w` (frame size)
CTXP = 0x09815c08                               # *CTXP = the browse context the switch hands its handlers
assert u32(0x08b91028) == CTXP
C_SRC, C_ABORT, C_BLOCKS, C_DEPTH, C_KIND = 4, 0xc, 0x6970, 0x6998, 0x6a1e
C_STATE, ST_SRC, ST_DEPTH = 0x10c78, 0x1920, 0x218   # per-depth list state {count, top, cursor, id, ...}
KIND_TRACK = 4                                  # a track list (ctx+0x6a1e, any depth: [TRACK] at 2, a playlist's /
                                                # an album's tracks at 4, ...; other lists 0x63, the root 0xfffe)
# the root menu's entered category: the depth-1 list state's selected item type (0x81 ARTIST, 0x83 TRACK, 0x84
# PLAYLIST, 0x90 FOLDER, 0x91 SEARCH, 0x95 HISTORY, 0xaa MATCHING: the database's menu ids). The MK2 (FUN_09519f54)
# filters no list under FOLDER 0x90, 0x98 or MATCHING 0xaa, nor without a category (its 0: a stick without a library)
ST_TYPE, ROOT_NOFILTER = 0x10, (0x90, 0x98, 0xaa)
C_ROOTCAT = C_STATE + ST_DEPTH + ST_TYPE
# the request primitives, from the literal pool of the 0x2804 request FUN_08b77428
F_READY, F_ALLOC, F_MEMSET, F_BUILD, F_SEND, F_WAITDW = (u32(a) for a in (0x08b775b8, 0x08b775c0, 0x08b775c4,
                                                                          0x08b775c8, 0x08b775cc, 0x08b775d0))
assert (F_READY, F_ALLOC, F_MEMSET, F_BUILD, F_SEND, F_WAITDW) == (0x08b72312, 0x08c5289c, 0x08e1d954, 0x08b725f4,
                                                                    0x08b72528, 0x08b72edc)
RELIST = 0x08b95256                             # FUN_08b95256(ctx, a, b, source): the current list requested again
assert img[RELIST - B:RELIST - B + 12].hex() == 'e62f224f5361436e762f69e2'
OFFCID = 0x08b763e2                             # dbcl_GetOffsetCID(block, menu, id, a, [sp] b): request 0x3100
assert u32(0x08b764e4) == 0xa8075990 and u16(OFFCID) == 0x2f86 or True
assert struct.unpack_from('<I', img, 0x08b764e4 - B)[0] & 0x1fffffff == 0x08075990
# the load handler FUN_08b84880 (a track loaded from a list): its item request takes the row index, which the server
# reads against the whole list; the MK2 (FUN_092a9cf0) maps the selected track to its offset there while the filter is
# on. Hooked at 0x08b84dee (between its kind 0x33 check and its kind 0x11 check, where the MK2 does it): `mov #4,r0;
# shll8 r0; add #-116,r0; mov.l @(r0,r15),r0; cmp/eq #17,r0; bt 0x08b84e1e` then `movt r11`. Its frame: ctx +0x378,
# count +0x384 (the list request's), kind +0x38c, block +0x394, the load context +0x398 (= ctx + 0x6c30: [0] the
# index, [8] the depth, +0x130 + depth * 0x218 each depth's {count, top, row, id}), the item index +8
LOAD_HOOK, LOAD_K11 = 0x08b84dee, 0x08b84e1e
LF_CTX, LF_COUNT, LF_KIND, LF_BLOCK, LF_LOAD, LF_REC = 0x378, 0x384, 0x38c, 0x394, 0x398, 0x130
assert img[LOAD_HOOK - B:LOAD_HOOK - B + 14].hex() == '04e01840' + '8c70fe00' + '11881189' + '290b', \
    "the load handler's kind 0x11 check (changed, or hooked already)"
assert u16(LOAD_K11) == 0xee00 and u16(0x08b84dda) == 0x7094 and u16(0x08b84ddc) == 0x0afe, "the load handler"
assert [u16(0x08b84896 + 2 * i) for i in (0, 2, 4)] == [0xe103, 0x4118, 0x7178] and u16(0x08b848bc) == 0x2142 and \
    u16(0x08b848d4) == 0x11e8 and u16(0x08b848ae) == 0x1f52, "the load handler's frame"
# ---- the UI task: mode, posting, the 0x709 command poster with its bookkeeping (FUN_08db0128's sequence)
UISTATE = 0x0ba371d4                            # the UI mode (getmode FUN_08db0df4 reads it)
assert u32(0x08db0ffc) == UISTATE
UICTX = 0x0c0e7554
POST709, PEND, SEQF, XF = 0x08db083c, 0x08dac480, 0x08db0dfa, 0x08daceb0
assert (u32(0x08db02c0), u32(0x08db02c8), u32(0x08dceb5c), u32(0x08dceb68)) == (SEQF, PEND, XF, 0x08db0128)
# our request poster copies the 0x71a poster FUN_08db06b0 (message pool, header fields, the browse mailbox)
P_POOL, P_GET, P_SENDER, P_TASKID, P_REPLY, P_TICK, P_SEND, P_MBOX = (
    u32(0x08db07f4), u32(0x08db07f8), u32(0x08db0800), u32(0x08db0804), u32(0x08db0838), u32(0x08db080c),
    u32(0x08db0818), u32(0x08db0814))
assert (P_POOL, P_GET, P_SENDER, P_TASKID, P_REPLY, P_TICK, P_SEND, P_MBOX) == (
    0x0ba371a0, 0x08e02ff8, 0xa80d43bc, 0x08cfbebc, 0xa8bcd70, 0x08cfbf5c, 0x08cfbd54, 0xa8bcd98)
KIND = 0x71c
# the UI task's dispatcher (FUN_08dcd180) hands every reply of the browse task (sender *0x09813c04) to FUN_08dce9dc(UI
# ctx, reply) through the literal 0x08dcd3d0 (`mov.l @(lit),r3; jsr @r3; mov r12,r4`): wrapped (`fr_reply`)
REPLY_LIT, REPLY_CALL = 0x08dcd3d0, 0x08dcd1e2
REPLY_PREV = u32(REPLY_LIT)
# the UI task's message handler FUN_08dcd52c: case 0x1005 INFO_JUMP calls the enter poster FUN_08db0128(ctx, r5, r6 = the
# answer of FUN_08daceb0) through the literal 0x08dceb68 (its only load: 0x08dce8ac), case 0x1006 UPDATE_PLAY_TRACK (UI
# mode 2 / 3) calls FUN_08db048a(ctx) (browse command 9) through 0x08dce858 (its only load: 0x08dce76e). The MK2's
# twins (its case 0x1005 at 0x0954c526..c542, 0x1006 at 0x0954c3bc..c3d0) turn the filter off before the jump and skip
# command 9 while the list on screen is filtered: wrapped (fu_info, fu_play)
INFO_LIT, PLAY_LIT = 0x08dceb68, 0x08dce858
assert u16(0x08dce8ac) == 0xd200 | ((INFO_LIT - ((0x08dce8ac + 4) & ~3)) // 4) and \
    u16(0x08dce76e) == 0xde00 | ((PLAY_LIT - ((0x08dce76e + 4) & ~3)) // 4), "the INFO jump / play-track literal loads"
assert u16(0x08dce8b0) == 0x66e3 and u16(0x08dce88e) == 0x8801 and u16(0x08dce890) == 0x6e03 and \
    u32(0x08dceb5c) == 0x08daceb0, "case 0x1005: r6 = r14 = FUN_08daceb0's answer"
INFO_PREV, PLAY_PREV = u32(INFO_LIT), u32(PLAY_LIT)
assert INFO_PREV == 0x08db0128 or INFO_PREV >= 0x09000000, f"INFO jump literal: {INFO_PREV:#x}"
assert PLAY_PREV == 0x08db048a or PLAY_PREV >= 0x09000000, f"play-track literal: {PLAY_PREV:#x}"
assert [u16(REPLY_CALL + 2 * i) for i in range(3)] == [0xd300 | ((REPLY_LIT - ((REPLY_CALL + 4) & ~3)) // 4), 0x430b,
                                                        0x64c3], "the dispatcher's call of the browse-reply handler"
assert REPLY_PREV == 0x08dce9dc or REPLY_PREV >= 0x09000000, f"browse-reply handler literal: {REPLY_PREV:#x}"
# "The browse list is a track list" (the empty filtered list's white panel). The UI task's browse
# code asks FUN_08db10a2(record) = row 0 of a UI list record is a track kind (record 0x0ba3730c + r4 * 0x110c, rows at
# +0x220, row flags +0xc bit 0x10: FUN_08dad1c8 sets it for kinds 4 / 0x5a..0x5d / 0xc / 0x2f / 0x60 / 0x31 / 0x61 and
# clears the rows after the reply's last one) to choose the track list's layout (rows full width, the info panel only
# on a dwell) over the category layout with its preview panel; an empty list has no row 0, so every empty list gets the
# panel. The MK2 asks its list's own flag instead at the same call sites (FUN_09519936 = record byte 0 bit 0, set by its
# reply handler FUN_0954cab0 from the reply's flag 8, which its list drawer FUN_092c071c sets when ctx+0x6cfe == 4, the
# list kind, row count or not): its empty filtered [TRACK] list keeps the track layout, its empty LINK / search lists
# (kind not 4) get the panel as the 700's. Ours (`fu_tlist`, through 7 of the predicate's 8 literals) answers 1 as well
# for record 0 while the filtered list shows (UI mode 2, V_ON, `ft_where`, `ft_src`) - only that case changes. Not the
# eighth: BROWSE_CMD_TRACK_INFO (FUN_08dab7dc, literal 0x08dab9e4: UI mode 0xb, the track info of the cursor row)
# keeps the stock answer, an empty list has no track to show (docs/findings.md section 22)
TL_STOCK = 0x08db10a2
assert img[TL_STOCK - B:TL_STOCK - B + 28].hex() == '124f11e28cd518420c7247021a066c355c8410c8290001ca0b00164f', \
    "FUN_08db10a2 (row 0 a track kind)"
assert u32(0x08db12d8) == 0x0ba3730c + 0x220, "its rows: the UI list records' row 0"
TL_LITS = {0x08dacd04: (0x08dacc1a,), 0x08dacf44: (0x08dacd22,), 0x08dad194: (0x08dacf78, 0x08dad06a, 0x08dad128),
           0x08dad778: (0x08dad6a2,), 0x08dad9e8: (0x08dad84e, 0x08dad9a8), 0x08dae92c: (0x08dae7f0,),
           0x08db1d8c: (0x08db1c0c,)}
TL_INFO_LIT = 0x08dab9e4                        # (BROWSE_CMD_TRACK_INFO's: left as it is)
TL_PREV = u32(min(TL_LITS))
for lit_, loads_ in TL_LITS.items():
    assert u32(lit_) == TL_PREV, f"track-list predicate literal {lit_:#x}"
    for ld in loads_:
        assert u16(ld) >> 12 == 0xd and ((ld & ~3) + 4 + (u16(ld) & 0xff) * 4) == lit_, f"its load {ld:#x}"
assert TL_PREV == TL_STOCK or TL_PREV >= 0x09000000, f"track-list predicate literal: {TL_PREV:#x}"
assert u32(TL_INFO_LIT) == TL_STOCK
# ---- keys: the key table (12 x {pressed, ticks, stage, handler}), its init through one literal (which earlier stages
# may have taken). The FILTER key is slot 3, the DISC key (raw key buffer +0x67 bit 4: FUN_08d537f6), which the 700
# has no key and no touch region for; its stock handler (FUN_08db2362) goes.
KEY_TABLE, KEY_INIT_LIT, SLOT_DISC, RAW_DISC, BIT_DISC = 0x0ba39730, 0x08daaac4, 3, 0x67, 0x10
assert u32(0x08db211c) == KEY_TABLE and u32(0x08db212c) == 0x08db2362, "key slot 3 = DISC"
# the panel task's touch handler (FUN_08dd0128 or an earlier stage's wrapper) through one literal; its region variable
TOUCH_LIT, REGION_VAR = 0x08d5278c, 0x0c0e75bc
TOUCH_PREV = u32(TOUCH_LIT)
assert u32(0x08dd0350) == REGION_VAR, "the touch handler's region variable"
KEY_PREV = u32(KEY_INIT_LIT)
assert KEY_PREV == 0x08db1f40 or KEY_PREV >= 0x09000000, f"key-table init literal: {KEY_PREV:#x}"
# ---- the display: the screen table the manager init points at; screen 2 = the browse list (panel gi 0x1db)
MGR_INIT_SCREENS = 0x08dd2dc0
SCREENS = rom(u32(MGR_INIT_SCREENS))
scr2 = SCREENS + 16 * 2
assert struct.unpack_from('<2I', img, scr2 - B) == (2, 0x1db), "screen 2 = the list panel"
ENTER2_PREV = u32(scr2 + 8)
assert ENTER2_PREV == 0x08dc105c or ENTER2_PREV >= 0x09000000, f"screen 2 enter: {ENTER2_PREV:#x}"
LIST_GI, N_COUNT, N_BAR = 0x1db, 2, 67           # the list panel; its header's right text node; the header bar
# node 2's text object (class 9) holds a pointer to its string, and the 700 binds it to this slot of the display task's
# copy of the display state (0x0ba39a60, copied from the UI task's every cycle by FUN_08db45fc): the object's +0x34 =
# 0x0ba3abea. The slot is empty in every browse list.
DS_COPY, DS_N2_OFF = 0x0ba39a60, 0x118a
DS_N2 = DS_COPY + DS_N2_OFF
GETNODE, SETTEXT = 0x08db57b4, 0x08db58aa
assert img[SETTEXT - B:SETTEXT - B + 12].hex() == 'd62fe62f224f6826636d028f', "SetText FUN_08db58aa"
LANGSET, LANG2FONT, FONTSEL = 0x0c0e6af4, 0x08db728e, 0x08db7366
assert (u32(0x08db38fc), u32(0x08db3904), u32(0x08db3910)) == (LANGSET, LANG2FONT, FONTSEL)
# the list panel's header nodes (700 root record 5): node 2 text (right-aligned), node 67 = the 688x27 bar
LIST_DESC = rom(u32(rom(u32(rom(u32(0x08dfcaf8)) + 4 * 5)) + 16))
ln = [rom(u32(rom(u32(LIST_DESC + 0x38)) + 4 * j)) for j in (N_COUNT, N_BAR)]
# the Tweaks font stage's OPTION B (every browse / list / menu bar 30 rows, grown upward to y 73)
# moves the list panel (root record 5) 3 rows up and every node of it but the bar and its icon 3 rows down in the data
# ROM (their screen places unchanged): OPTB, read from the record. Node 2 then has y 5 / y2 29 (screen 78..102 as stock).
LIST_REC = 0x08e7a96c
assert u32(LIST_REC) == 0x0d and struct.unpack_from('<hh', img, LIST_REC + 8 - B) in ((98, 76), (98, 73)), "list panel record 5"
OPTB = struct.unpack_from('<h', img, LIST_REC + 10 - B)[0] == 73
N2_DY = 3 if OPTB else 0
N2_XS_700, N2_XS_MK2 = (422, 2 + N2_DY, 672, 26 + N2_DY), (415, 2 + N2_DY, 665, 26 + N2_DY)
assert u32(ln[0]) == 0 and struct.unpack_from('<4H', img, ln[0] + 8 - B) in (N2_XS_700, N2_XS_MK2), "list header text node 2"
# Node 2 takes the MK2's x: every count drawn in it (the filter's "[%4d]", the search results' count)
# would end 7 px right of the MK2's - the 700's box is {x 422, x2 672}, the MK2's list panel node 2 (its node table
# 0x095c3b1c + 8 -> RAM 0x13b99c48 = ROM 0x095c3ac0) {x 415, x2 665}, both 250 wide and right-aligned, both panels at
# screen x 98. Its x and x2 take the MK2's; y and h stay the 700's (its 27-row bar). The node table is the record's only
# reference (one pointer, data ROM 0x08e392dc; the data ROM is copied to RAM at boot). The funnel (FX, in the bar image)
# keeps its place, so the funnel-to-count gap becomes the MK2's too.
N2_MK2, N2_MK2_TAB = 0x095c3ac0, 0x095c3b1c
assert m32(N2_MK2_TAB + 8) == N2_MK2 + 0xa5d6188 and m32(N2_MK2) == 0 and \
    struct.unpack_from('<4H', mk2, N2_MK2 + 8 - B) == (415, 2, 665, 29), "the MK2's list header text node 2"
put16(ln[0] + 8, N2_XS_MK2[0])
put16(ln[0] + 12, N2_XS_MK2[2])
assert struct.unpack_from('<4H', img, ln[0] + 8 - B) == N2_XS_MK2
# (OPTION B: this node keeps its data ROM y 0 in the panel moved to y 73, so it sits at screen y 73; the font stage serves
# its ids as 688 x 30 images; the funnel bar below follows it)
assert u32(ln[1]) == 1 and struct.unpack_from('<HHI', img, ln[1] + 8 - B) == (0, 0, 0x3eb), "list header bar node 67"
# ---- images: the bars (0x328..0x331, 0x3e1..0x3f2, all 688x27), the lookup head, the MK2's funnel
IMGDIR_700, N_IMG_700, DIRBASE_VAR = 0x08100000, 1019, 0x0e709f28
LOOKUP_FN, LOOKUP_REENTRY = 0x08b29708, 0x08b29728
LOOKUP_STOCK = '124f11444a8b04e21842fb7223344589'
BARS = [(0x328, 0x331), (0x3e1, 0x3f2)]
BW, BH = 688, 27
for lo, hi in BARS:
    for i in range(lo, hi + 1):
        r = IMGDIR_700 + 44 * i
        assert (u16(r + 4), u16(r + 6), img[r + 24 - B]) == (BW, BH, 2), f"bar image {i:#x}"
# FY: bar row 1. The Combined font stage (Tweaks stage 7) draws the bar's MK2-font text and
# moves its icons 2 px up; the funnel follows, so it keeps the MK2's 2 rows above the count's capitals (MK2: funnel 72, caps 74)
IMGDIR_MK2, FUNNEL_ID, FX, FY, FS = 0x08120000, 0xbe, 547, 1, 24
# OPTION B (the Tweaks font stage's build_font.py BAR30_*): when the input has the list panel
# moved to y 73 (OPTB above; its header bar node 67 at screen 73), the font stage serves the bar ids as 688 x 30 (rows 0, 1, 2, 2, 2, 2, 3..26) and the
# funnel bar has to be that too: OB_ROWS, the funnel at the MK2's bar + 3 (FY 3: screen y 76; MK2 bar 69, funnel 72, the
# count's caps 74 / ours 78), in a slot the font stage reserves for it at the end of the stock main bars' pixel memory
# (0x329..0x331: free since its main title bar names its own ids in column 2 of the bar-image table; the 27-row slot this
# stage appends would need 4 KB more, past the Combined build's Key Shift limit). The appended slot stays (unused) so the
# image and every later stage's place do not move.
OB_ROWS = [0, 1, 2, 2, 2, 2] + list(range(3, 27))
BH_OUT = 30 if OPTB else BH
if OPTB:
    FY = 3
    MB_TAB = 0x08e61e04                         # the bar-image table (data ROM; RAM 0x0e734d60): column 2 = the main bar
    assert all(not 0x329 <= u16(MB_TAB + 12 * k + 4) <= 0x331 for k in range(10)), \
        "option B input without the font stage's main title bar ids in column 2: 0x329..0x331's pixels are not free"
    SET1_LO = IMGDIR_700 + u32(IMGDIR_700 + 44 * 0x329 + 32)
    SET1_HI = IMGDIR_700 + u32(IMGDIR_700 + 44 * 0x331 + 32) + BW * BH * 2
    assert all(IMGDIR_700 + u32(IMGDIR_700 + 44 * i + 32) == SET1_LO + (i - 0x329) * BW * BH * 2 for i in range(0x329, 0x332))
    OB_SLOT = (SET1_HI - BW * 30 * 2) & ~31     # = build_font.py's FILTER_RESERVE
    assert SET1_LO <= OB_SLOT and OB_SLOT + BW * 30 * 2 <= SET1_HI
# the bar's copy into the funnel slot (r3 = the source bar's pixels, r5 = the slot): stock 27 rows in one run; option B the
# 30 rows OB_ROWS: source rows 0..2, row 2 three times more, rows 3..26
if OPTB:
    assert OB_ROWS == [0, 1, 2] + [2] * 3 + list(range(3, 27))
    FI_COPY = '''    mov.w   L_w3rows,r6         ; source rows 0..2
fi_copy:
    mov.l   @r3+,r0
    dt      r6
    mov.l   r0,@r5
    bf/s    fi_copy
    add     #4,r5
    mov     #3,r7               ; row 2 three times more (r3 = row 3 now)
fi_rep:
    mov.w   L_brow,r1
    mov     r3,r2
    sub     r1,r2
    mov.w   L_w1row,r6
fi_rep1:
    mov.l   @r2+,r0
    dt      r6
    mov.l   r0,@r5
    bf/s    fi_rep1
    add     #4,r5
    dt      r7
    bf      fi_rep
    mov.w   L_w24rows,r6        ; source rows 3..26
fi_copy2:
    mov.l   @r3+,r0
    dt      r6
    mov.l   r0,@r5
    bf/s    fi_copy2
    add     #4,r5
'''
else:
    FI_COPY = '''    mov.w   L_bwords,r6         ; 688 * 27 / 2 words
fi_copy:
    mov.l   @r3+,r0
    dt      r6
    mov.l   r0,@r5
    bf/s    fi_copy
    add     #4,r5
'''
mr = IMGDIR_MK2 + 44 * FUNNEL_ID
assert (m16(mr + 4), m16(mr + 6), mk2[mr + 24 - B]) == (FS, FS, 2), "MK2 funnel image 0xbe"
funnel = struct.unpack_from(f'<{FS * FS}H', mk2, IMGDIR_MK2 + m32(mr + 32) - B)
KEY = 0xf81f
FPIX = [(y, x, p) for y in range(FS) for x in range(FS) if (p := funnel[y * FS + x]) != KEY]
assert 100 < len(FPIX) < FS * FS, "funnel: transparent key"

# ---- our variables (zeroed; LASTF = -1)
VARS = alloc(0x68)
put_bytes(VARS, bytes(0x68))
V_ON, V_SRC, V_COUNT, V_GEN, V_SHOWN, V_SHOWN_N, V_FUNNEL, V_LASTF, V_FIRED, V_TAGPREV, V_EMPTY, V_N2VIS = \
    0x00, 0x04, 0x08, 0x0c, 0x10, 0x14, 0x18, 0x1c, 0x20, 0x24, 0x28, 0x2c
V_A0, V_A1, V_A2, V_A3 = 0x30, 0x34, 0x38, 0x3c  # fs_req's arguments (mov.l @(disp,Rn) reaches 60)
V_TXT = 0x40                                    # the count text (UTF-16, "[%4d]" / "[>999]" + 0: 7 of its 10)
# V_ON / V_SRC = the server's filter (on in a track list only) and its source; V_ARM = the key's state: on with V_ON
# while browse shows V_SRC (lit at a tap at once, the server's answer follows). V_CONN / V_SLOT: the server it is on in,
# as the MK2 keys its on-flag (FUN_0929c380: conn + slot * 0x17c - 0xd8): the source's
# block {conn, slot, type, ..} (the 700's request builder FUN_08b725f4 puts block[1] / [2] into the DMST word) - so
# another LINK player's list in the same source is not the filtered one. V_SLOT, V_ARM and V_CONN lie beyond
# @(disp,Rn)'s reach (60): read as @(r0,Rn)
V_SLOT, V_ARM, V_CONN = 0x54, 0x60, 0x64
put32(VARS + V_LASTF, 0xffffffff)
put32(VARS + V_N2VIS, 0xffffffff)                # node 2's own visibility: not read yet
FUNNEL_TAB = alloc(4 * len(FPIX))               # {u16 offset in the bar (pixels), u16 pixel} per funnel pixel
put_bytes(FUNNEL_TAB, b''.join(struct.pack('<HH', (FY + y) * BW + FX + x, p) for y, x, p in FPIX))
assert all((FY + y) * BW + FX + x < BW * BH_OUT for y, x, p in FPIX) and FY + FS <= BH_OUT
FREC = alloc(44)                                # the bar-with-funnel's directory record (a bar's, pixels -> FSLOT)
put_bytes(FREC, img[IMGDIR_700 + 44 * 0x3eb - B:IMGDIR_700 + 44 * 0x3eb + 44 - B])
put16(FREC + 6, BH_OUT)                         # (option B: 30 rows)

# ---- the top bar with the FILTER key (nav_art.py), from the input's own images (checked stock)
NAV0, NAV_N, NAV_X = 0x364, 20, 0x36c           # the top bar's images 0x364..0x377; MENU's are 0x36c..0x36f
NAV_SRC = list(range(NAV0, NAV0 + NAV_N)) + [0x120, 0x121]
h = hashlib.sha256()
for i in NAV_SRC:
    r = IMGDIR_700 + 44 * i
    w_, h_ = u16(r + 4), u16(r + 6)
    h.update(img[r - B:r - B + 44]); h.update(img[IMGDIR_700 + u32(r + 32) - B:][:w_ * h_ * 2])
assert h.hexdigest()[:16] == '75fed40afe0f97ac', "the top bar's / QUANTIZE's images are not the stock ones"
# The layout (the default): PERFORM keeps its stock width and maximize / minimize icon, and only BROWSE / TAG LIST /
# INFO / MENU shrink: PERFORM's stock
# images, node and touch region untouched; BROWSE .. MENU + FILTER in the stock group's span 98..633 (the stock 8-px gap
# before PERFORM kept): 118 each (134 - 16: a 4-column multiple, the pattern stays seamless; 122 would not fit) + FILTER
# 64, FILTER with the group's rounded right end. FILTER_PERFORM=narrow: PERFORM narrowed to
# 115 with its indicator strip, FILTER square
PERFORM_STOCK = os.environ.get('FILTER_PERFORM', 'stock') != 'narrow'
# FILTER_KEY_LIT: 'list' (default) = the key green only while the funnel shows (the filter on in the
# track list on the browse screen); 'never' = no green art at all (the funnel alone shows the filter)
KEY_LIT = os.environ.get('FILTER_KEY_LIT', 'list')
assert KEY_LIT in ('list', 'never'), KEY_LIT
NW = 118 if PERFORM_STOCK else 126
NAV_W = {'BROWSE': NW, 'INFO': NW, 'MENU': NW, 'TAG LIST': NW, 'PERFORM': 140 if PERFORM_STOCK else 115}
FKEY_W = 64
nav, _ = nav_art.compose(bytes(img), NAV_W, 0, FKEY_W, perform_stock=PERFORM_STOCK, key_lit=KEY_LIT != 'never')
# layout (screen x of each button's art; the panels sit at 4,4): BROWSE 98, TAG LIST 224, INFO 350, MENU 476,
# FILTER 602, PERFORM 667 (FILTER's inner right edge, a black column, PERFORM's border: the 2 black columns between
# the other buttons); images 8-px wide multiples, the art at their right (PERFORM: at their left)
NAV_LAYOUT = {'BROWSE': (98, 126), 'TAG LIST': (224, 126), 'INFO': (350, 126), 'MENU': (476, 126 + FKEY_W),
              'PERFORM': (667, 115)}
if PERFORM_STOCK:       # BROWSE 98, TAG LIST 216, INFO 334, MENU 452, FILTER 570..633, PERFORM 642 (stock)
    NAV_LAYOUT = {'BROWSE': (98, NW), 'TAG LIST': (98 + NW, NW), 'INFO': (98 + 2 * NW, NW),
                  'MENU': (98 + 3 * NW, NW + FKEY_W), 'PERFORM': (642, 140)}
NAV_PAD_RIGHT = {'PERFORM'}
STOCK_X = {'PERFORM': (0x372, 638), 'BROWSE': (0x366, 94), 'TAG LIST': (0x376, 228), 'INFO': (0x36a, 362),
           'MENU': (0x36e, 496)}
FKEY_X, FKEY_Y, FKEY_H = 602, 10, 55            # the FILTER key on screen
if PERFORM_STOCK:
    FKEY_X = NAV_LAYOUT['MENU'][0] + NW
    assert FKEY_X + FKEY_W == 634 and NAV_LAYOUT['PERFORM'] == (642, 140)    # the stock group's end, the stock gap
else:
    assert NAV_LAYOUT['MENU'][0] + 126 == FKEY_X and FKEY_X + FKEY_W + 1 == NAV_LAYOUT['PERFORM'][0] and \
        sum(NAV_LAYOUT['PERFORM']) == 782
SLOTS = ['BROWSE', 'INFO', 'MENU', 'PERFORM', 'TAG LIST']
nav_imgs, NAVMAP, NAVSLOT = [], [0] * NAV_N, []
for name, base in nav_art.BUTTONS.items():
    for kind in range(4):
        NAVMAP[base + kind - NAV0] = len(nav_imgs)
        for k in (range(4) if name == 'MENU' else [None]):
            W_, px_ = nav[(name, kind, k)] if name == 'MENU' else nav[(name, kind)]
            assert W_ == (NAV_LAYOUT[name][1] + 7) & ~7 and len(px_) == W_ * 55
            nav_imgs.append((W_, px_, base + kind))
            NAVSLOT.append(SLOTS.index(name))
NAVDIR = alloc(44 * len(nav_imgs))              # their directory records: the stock record, width and pixels ours
NAVCTAB = alloc(4 * len(nav_imgs))
NAVMAP_A = alloc(NAV_N, 1)
put_bytes(NAVMAP_A, bytes(NAVMAP))
NAVSLOT_A = alloc(len(nav_imgs), 1)
put_bytes(NAVSLOT_A, bytes(NAVSLOT))
NAVADDR = alloc(4 * len(SLOTS))                 # each button's buffer
# the second variable block: [FILTER key touch owner, EDITVEC (the TRACK FILTER screen's opener, stage B), the DISC
# key's stock handler, the last image unpacked per buffer x 5]
VARS2 = alloc(0x20)
N_FOWN, N_EDITVEC, N_DISCPREV, N_LAST = 0x00, 0x04, 0x08, 0x0c
put_bytes(VARS2, bytes(N_LAST) + b'\xff' * 4 * len(SLOTS))
for k, (W_, px_, sid) in enumerate(nav_imgs):
    r = NAVDIR + 44 * k
    put_bytes(r, img[IMGDIR_700 + 44 * sid - B:IMGDIR_700 + 44 * sid + 44 - B])
    put16(r + 4, W_)

FP = "    sts fpscr,r1\n    mov.l L_fmask,r2\n    and r2,r1\n    lds r1,fpscr\n"
FP_R5 = "    sts fpscr,r2\n    mov.l L_fmask,r3\n    and r3,r2\n    lds r2,fpscr\n"   # (r1 holds a method)

# ---- the image lookup head, as found (as the Shortcut Screen project's build_shortcut.py takes it): stock
# (`sts.l macl,@-r15; ...`: patched to `sts.l macl; mov.l @(+8),r1; jmp @r1`), an earlier stage's head of that form
# ('macl': entered with macl pushed), or the Tweaks project's `mov.l @(+8),r0; jmp @r0` ('raw': macl not pushed).
# Chained, we go in front of the literal at LOOKUP_FN+8 and hand every other id on in the state we got it.
if img[LOOKUP_FN - B:LOOKUP_FN - B + 16].hex() == LOOKUP_STOCK:
    CHAINED = False
elif u16(LOOKUP_FN) == 0x4f12 and u16(LOOKUP_FN + 2) == 0xd101 and u16(LOOKUP_FN + 4) == 0x412b:
    CHAINED = 'macl'
else:
    assert [u16(LOOKUP_FN + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009], \
        "image lookup: neither stock nor an earlier stage's `mov.l @(+8),r1 / r0; jmp` head"
    CHAINED = 'raw'
LK_PREV = u32(LOOKUP_FN + 8) if CHAINED else 0
FI_MACL = "    sts.l   macl,@-r15          ; (what the stock head does: the stock code we re-enter pops it)\n" \
    if CHAINED == 'raw' else ""
if CHAINED == 'raw':
    FI_PREV = """    mov.l   L_lkprev,r0         ; the previous hook, entered as its head enters it (r0 = its address)
    jmp     @r0
    nop
"""
elif CHAINED:
    FI_PREV = """    mov.l   L_lkprev,r1         ; an earlier stage's lookup, same state as on entry
    jmp     @r1
    nop
"""
else:
    FI_PREV = """    cmp/pz  r4                  ; the stock lookup: ids 0..1018 from the stock directory
    bf      fi_fail
    mov.w   L_n700,r2
    cmp/ge  r2,r4
    bt      fi_fail
    mov.l   L_dirvar,r2
    mov.l   @r2,r1
    mov     #44,r3
    mul.l   r4,r3
    sts     macl,r6
    add     r1,r6
    mov     #24,r0
    mov.l   L_imgbase,r5
    mov.l   L_reentry,r1
    jmp     @r1
    nop
fi_fail:
    mov     #0,r0
    rts
    lds.l   @r15+,macl
"""
for lo, hi in BARS:                             # the copy reads words
    for i in range(lo, hi + 1):
        assert (IMGDIR_700 + u32(IMGDIR_700 + 44 * i + 32)) % 4 == 0, f"bar {i:#x} pixels not word aligned"

# ---- the code
CODE = alloc(0xd00)
src_asm = """
; ======== browse task: entry of the message switch FUN_08b90d64 (r4 = the message)
fb_hook:
    mov.l   r4,@-r15
    sts.l   pr,@-r15
    mov.l   @(8,r4),r0          ; kind
    mov.w   L_k71c,r1
    cmp/eq  r1,r0
    bt      fb_ours
    mov.w   L_k709,r1
    cmp/eq  r1,r0
    bf      fb_stock
    mov.l   L_vars,r1           ; a list command while the filter is on, in the source browse shows
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fb_stock
    mov     r4,r1
    add     #0x70,r1
    mov.w   @r1,r0
    cmp/eq  #1,r0
    bf      fb_stock
    bsr     ft_src
    nop
    tst     r0,r0
    bt      fb_stock            ; (browse in another source: its commands leave ours alone)
    mov     r4,r1
    add     #0x70,r1
    mov.w   @(2,r1),r0          ; command: 2 BACK, 13 the search, 1 this source again (its root) -> it leaves the list:
    cmp/eq  #2,r0               ; the server's filter off first
    bt      fb_off
    cmp/eq  #13,r0
    bt      fb_off
    cmp/eq  #1,r0
    bf      fb_stock
    mov.w   @(6,r1),r0          ; (+0x76 the source: another one keeps ours on, as the MK2's: back here, still filtered)
    mov.l   L_vars,r2
    mov.l   @(V_SRC,r2),r2
    cmp/eq  r2,r0
    bf      fb_stock
fb_off:
    mov     #0,r4
    bsr     fs_onoff
    mov     #0,r5               ; (no list request: the command makes its own)
    bra     fb_stock
    nop
fb_ours:
    mov     r4,r1
    add     #0x70,r1
    mov.w   @r1,r0              ; sub
    cmp/eq  #2,r0
    bt      fb_info
    cmp/eq  #1,r0
    bf      fb_stock
    mov.w   @(2,r1),r0          ; on / off
    mov     r0,r4
    bsr     fs_onoff
    mov     #1,r5               ; the list again, the selection kept
    bra     fb_stock
    nop
fb_info:                        ; sub 2 (fu_info, the INFO jump): off, no list request (the jump makes its own), while
    mov.l   L_vars,r1           ; the filter is on and browse still shows its server
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fb_stock
    bsr     ft_src
    nop
    tst     r0,r0
    bt      fb_stock
    bra     fb_off
    nop
fb_stock:
    lds.l   @r15+,pr
    mov.l   @r15+,r4
    mov.l   r9,@-r15            ; the displaced entry: push r9, r12, r13, r14, pr; r3 = the frame size (its mov.w)
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_m88,r3
    mov.l   L_swback,r0
    jmp     @r0
    nop

; ======== the load handler FUN_08b84880, before its item request (entered by a jump at 0x08b84dee; r15 = its frame):
; the filter on in this source -> the item is the selected track's offset in the whole list (GetOffsetCID(block, 3,
; the list state's id, 0, 0)), which the load context takes too (index, the depth's {count, top, row, id}): the MK2's
; FUN_092a9cf0 does it (the server's item request is unfiltered; the row index is the filtered list's)
fl_load:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    sts.l   pr,@-r15
    mov     r15,r13
    add     #28,r13             ; r13 = the handler's frame
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fl_rest
    mov.w   L_kfctx,r0
    mov.l   @(r0,r13),r12       ; ctx
    mov.l   @(V_SRC,r1),r2
    mov.l   @(C_SRC,r12),r9     ; source
    cmp/eq  r2,r9
    bf      fl_rest
    mov.w   L_kfblock,r0
    mov.l   @(r0,r13),r8        ; block
    tst     r8,r8
    bt      fl_rest
    mov     #V_CONN,r0          ; its server the filter's (conn, slot: another LINK player's list is not filtered)
    mov.l   @(r0,r1),r2
    mov.l   @r8,r0
    cmp/eq  r2,r0
    bf      fl_rest
    mov     #V_SLOT,r0
    mov.l   @(r0,r1),r2
    mov.l   @(4,r8),r0
    cmp/eq  r2,r0
    bf      fl_rest
    mov     r9,r0               ; st = ctx + 0x10c78 + source * 0x1920 + depth * 0x218
    shll2   r0
    mov.l   L_kdepth,r1
    add     r12,r1
    mov.l   @(r0,r1),r10
    mov.l   L_kstsrc,r1
    mul.l   r9,r1
    sts     macl,r2
    mov.l   L_kstdep,r1
    mul.l   r10,r1
    sts     macl,r1
    add     r1,r2
    mov.l   L_kstate,r1
    add     r1,r2
    add     r12,r2
    mov     r2,r11              ; r11 = the list state
""" + FP + """    mov     #0,r0
    mov.l   r0,@-r15
    mov     r8,r4
    mov     #3,r5
    mov.l   @(12,r11),r6
    mov     #0,r7
    mov.l   L_offcid,r1
    jsr     @r1
    nop
    add     #4,r15
    cmp/pz  r0
    bf      fl_rest
    mov.l   r0,@(8,r13)         ; the item request's index
    mov     r0,r9
    mov.w   L_kfload,r0
    mov.l   @(r0,r13),r10       ; the load context: [0] the index, [8] the depth, +0x130 + depth * 0x218 the depth's
    mov.l   r9,@r10             ; {count, top, row, id}
    mov.l   @(32,r10),r0
    mov.l   L_kstdep,r1
    mul.l   r0,r1
    sts     macl,r1
    mov.w   L_kfrec,r0
    add     r0,r1
    add     r10,r1
    mov.w   L_kfcount,r0
    mov.l   @(r0,r13),r0
    mov.l   r0,@r1
    mov.l   @(12,r11),r0
    mov.l   r0,@(12,r1)
    mov.l   @(8,r1),r0
    sub     r0,r9
    mov.l   r9,@(4,r1)
fl_rest:
    lds.l   @r15+,pr
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    mov.w   L_kfkind,r0         ; the displaced: kind 0x11 -> its own request, else on with r11 = 0 (its movt)
    mov.l   @(r0,r15),r0
    cmp/eq  #17,r0
    bt      fl_k11
    mov     #0,r11
    mov.l   L_ldnext,r0
    jmp     @r0
    nop
fl_k11:
    mov.l   L_ldk11,r0
    jmp     @r0
    nop

; ======== (pool)
; fs_onoff(r4 = on, r5 = reload): 0x3007(on) to the current source's server; then (r5) the list again, the selected
; track kept in view (the MK2's FUN_0929d476). Turning on only in a track list the MK2 filters (ft_where). Browse
; task only. r8 on, r9 reload, r10 block, r11 conn, r12 depth, r13 source, r14 ctx
fs_onoff:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov     r4,r8
    mov     r5,r9
    mov.l   L_ctxp,r1
    mov.l   @r1,r14
    tst     r14,r14
    bt      fs_out1
    mov.l   @(C_SRC,r14),r13
    mov     r13,r0
    shll2   r0
    mov.l   L_kblocks,r1
    add     r14,r1
    mov.l   @(r0,r1),r10        ; block = *(ctx + 0x6970 + source * 4)
    tst     r10,r10
    bt      fs_out1
    mov.l   @r10,r11            ; conn
    tst     r11,r11
    bt      fs_out1
    mov.l   L_kdepth,r1
    add     r14,r1
    mov.l   @(r0,r1),r12        ; depth = *(ctx + 0x6998 + source * 4)
    tst     r8,r8
    bt      fs_ready
    bsr     ft_where
    nop
    cmp/pl  r0
    bt      fs_on
fs_out1:
    bra     fs_ret
    nop
fs_on:
fs_ready:
""" + FP + """    mov.l   L_ready,r1
    jsr     @r1
    mov     r11,r4
    tst     r0,r0
    bt      fs_ret
    mov.l   L_vars,r1
    mov.l   r8,@(V_A0,r1)       ; request 0x3007 (on)
    mov     #0,r0
    mov.l   r0,@(V_A1,r1)
    mov.l   r0,@(V_A2,r1)
    mov.l   r0,@(V_A3,r1)
    mov     #0x30,r4
    shll8   r4
    bsr     fs_req
    add     #7,r4
    tst     r0,r0
    mov.l   L_vars,r1
    bt      fs_done
    mov.l   @(V_ON,r1),r0       ; refused: the key shows the server's state
    mov     r0,r2
    mov     #V_ARM,r0
    bra     fs_ret
    mov.l   r2,@(r0,r1)
fs_done:
    tst     r8,r8               ; on accepted: the server on until now (another one) off, only now (a refusing / not
    bt      fs_rec              ; ready new server must not leave the old one off with the record still naming it
    bsr     fs_prevoff          ; on)
    nop
    mov.l   L_vars,r1
fs_rec:
    mov     #V_ARM,r0           ; the key follows (on; off, as on the way out of the list)
    mov.l   r8,@(r0,r1)
    mov.l   r8,@(V_ON,r1)
    mov.l   r13,@(V_SRC,r1)
    mov     #V_CONN,r0          ; and its server: the block's conn and slot
    mov.l   r11,@(r0,r1)
    mov.l   @(4,r10),r2
    mov     #V_SLOT,r0
    mov.l   r2,@(r0,r1)
    mov.l   @(V_GEN,r1),r0
    add     #1,r0
    mov.l   r0,@(V_GEN,r1)
    tst     r9,r9
    bt      fs_ret
    ; the list again: FUN_08b95256(ctx, 0, 1, source) -> count
""" + FP + """    mov     r14,r4
    mov     #0,r5
    mov     #1,r6
    mov     r13,r7
    mov.l   L_relist,r1
    jsr     @r1
    nop
    mov     r0,r9               ; count
    mov.b   @(C_ABORT,r14),r0
    tst     r0,r0
    bf      fs_ret
    ; st = ctx + 0x10c78 + source * 0x1920 + depth * 0x218
    mov.l   L_kstsrc,r1
    mul.l   r13,r1
    sts     macl,r2
    mov.l   L_kstdep,r1
    mul.l   r12,r1
    sts     macl,r1
    add     r1,r2
    mov.l   L_kstate,r1
    add     r1,r2
    add     r14,r2
    mov     r2,r12              ; r12 = the list state from here on
    cmp/pz  r9
    bt      fs_count
    mov     #0,r0
    bra     fs_clear
    mov.l   r0,@r12
fs_count:
    mov.l   r9,@r12
    mov.l   L_vars,r1
    mov.l   r9,@(V_COUNT,r1)
    ; its new row: GetOffsetCID(block, 1, id, 0, [sp] 1)
""" + FP + """    mov     #1,r0
    mov.l   r0,@-r15
    mov     r10,r4
    mov     #1,r5
    mov.l   @(12,r12),r6
    mov     #0,r7
    mov.l   L_offcid,r1
    jsr     @r1
    nop
    add     #4,r15
    mov     r0,r6               ; idx
    mov.b   @(C_ABORT,r14),r0
    tst     r0,r0
    bf      fs_ret
    ; the window: the 700's UI keeps its cursor row (the browse task follows the row it sends), so the selected track
    ; goes under that row: top = idx - row, within 0 .. count - 7 (the MK2 moves the cursor instead, which the 700's
    ; UI would not follow)
    cmp/pz  r6
    bt      fs_win
    mov     #0,r6               ; not found: from the top
fs_win:
    mov.l   @(8,r12),r5         ; the cursor row
    sub     r5,r6
    mov     r9,r2
    add     #-7,r2              ; the last top
    cmp/pz  r2
    bt      fs_win1
    mov     #0,r2
fs_win1:
    cmp/gt  r2,r6
    bf      fs_win2
    mov     r2,r6
fs_win2:
    cmp/pz  r6
    bt      fs_win3
    mov     #0,r6
fs_win3:
    bra     fs_ret
    mov.l   r6,@(4,r12)
fs_clear:
    mov     #0,r0
    mov.l   r0,@(4,r12)
    mov.l   r0,@(8,r12)
    mov.l   r0,@(12,r12)
    mov.w   r0,@(16,r12)
fs_ret:
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== (pool)
; fs_prevoff (fs_onoff, after the new server accepted "on", before the record moves; r14 ctx, r8..r14 kept):
; the filter on in another server until now (another source, or another LINK player's in this one: ft_src 0, the record
; still the old one) -> that server off, 0x3007(0) through its source's block
; while that block still names it (conn and slot; else it is not reachable from here and stays as it is). The MK2 keeps an
; on-flag per server (FUN_0929c380), so two can be on there; ours has one record, and a server left on without it would
; go on filtering unseen (no funnel, no off on the way out: the [PLAYLIST] root comes back empty)
fs_prevoff:
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fpo_ret
    sts.l   pr,@-r15
    bsr     ft_src
    nop
    lds.l   @r15+,pr
    tst     r0,r0
    bf      fpo_ret             ; (this server: on again, as before)
    mov.l   L_vars,r1
    mov.l   @(V_SRC,r1),r0      ; its source's block: *(ctx + 0x6970 + V_SRC * 4)
    shll2   r0
    mov.l   L_kblocks,r2
    add     r14,r2
    mov.l   @(r0,r2),r2
    tst     r2,r2
    bt      fpo_ret
    mov     #V_CONN,r0
    mov.l   @(r0,r1),r3
    mov.l   @r2,r0
    cmp/eq  r3,r0
    bf      fpo_ret
    mov     #V_SLOT,r0
    mov.l   @(r0,r1),r3
    mov.l   @(4,r2),r0
    cmp/eq  r3,r0
    bf      fpo_ret
    mov.l   r10,@-r15           ; 0x3007(0) to it (fs_req takes block r10, conn r11)
    mov.l   r11,@-r15
    sts.l   pr,@-r15
    mov     r2,r10
    mov.l   @r2,r11
""" + FP + """    mov.l   L_ready,r1
    jsr     @r1
    mov     r11,r4
    tst     r0,r0
    bt      fpo_pop
    mov.l   L_vars,r1
    mov     #0,r0
    mov.l   r0,@(V_A0,r1)
    mov.l   r0,@(V_A1,r1)
    mov.l   r0,@(V_A2,r1)
    mov.l   r0,@(V_A3,r1)
    mov     #0x30,r4
    shll8   r4
    bsr     fs_req
    add     #7,r4
fpo_pop:                        ; (answered or not: the new server takes the record, fs_done)
    lds.l   @r15+,pr
    mov.l   @r15+,r11
    rts
    mov.l   @r15+,r10
fpo_ret:
    rts
    nop

; ======== (pool)
; fs_req(r4 = type) -> r0 = 0 when the server answered without error; its 4 arguments from VARS+V_A0..V_A3 (obj+0x18
; .. +0x24); block r10, conn r11
fs_req:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r13,@-r15
    sts.l   pr,@-r15
    add     #-4,r15             ; @r15 = err
    mov     r4,r8
""" + FP + """    mov.l   L_alloc,r1
    jsr     @r1
    mov     #72,r4
    mov     r0,r13
    tst     r0,r0
    bt      fq_fail
""" + FP + """    mov     r13,r4
    mov     #0,r5
    mov     #72,r6
    mov.l   L_memset,r1
    jsr     @r1
    nop
""" + FP + """    mov     #0,r0
    mov.l   r0,@-r15
    mov     r10,r4
    mov     r13,r5
    mov     r8,r6
    mov     #1,r7
    mov.l   L_build,r1
    jsr     @r1
    nop
    add     #4,r15
    mov.l   L_vars,r1
    mov.l   @(V_A0,r1),r0
    mov.l   r0,@(0x18,r13)
    mov.l   @(V_A1,r1),r0
    mov.l   r0,@(0x1c,r13)
    mov.l   @(V_A2,r1),r0
    mov.l   r0,@(0x20,r13)
    mov.l   @(V_A3,r1),r0
    mov.l   r0,@(0x24,r13)
""" + FP + """    mov     r11,r4
    mov     r13,r5
    mov.l   L_send,r1
    jsr     @r1
    nop
    tst     r0,r0
    bf      fq_fail
    mov     #-1,r0
    mov.l   r0,@r15
""" + FP + """    mov     r13,r4
    mov     #0x40,r5
    shll8   r5
    mov     r15,r6
    mov.l   L_waitdw,r1
    jsr     @r1
    nop
    cmp/pz  r0
    bf      fq_fail
    mov.l   @r15,r0             ; err: 0 = answered
    bra     fq_ret
    nop
fq_fail:
    mov     #-1,r0
fq_ret:
    add     #4,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r13
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== UI task: the key table
fk_keyinit:                     ; the UI task's key-table init (stock, or an earlier stage's), then slot 3 -> fk_filter
    sts.l   pr,@-r15
    mov.l   L_keyprev,r1
    jsr     @r1
    nop
    mov.l   L_discslot,r1
    mov.l   @r1,r0
    mov.l   L_fkfilter,r3
    cmp/eq  r3,r0
    bt      fki_done
    mov.l   L_vars2,r2
    mov.l   r0,@(N_DISCPREV,r2)
    mov.l   r3,@r1
fki_done:
    lds.l   @r15+,pr
    rts
    nop

; ======== (pool)
; the FILTER key, r4 = its entry {pressed, ticks, stage, handler}: the long-press stage opens the TRACK FILTER screen
; (EDITVEC, once per press), the release of a press that did not: on / off (fk_long). A new press (its first tick)
; clears a "fired" whose release never came (key handlers clear every key's stage, FUN_08db2096: then no release)
fk_filter:
    mov.l   L_vars,r1
    mov.l   @r4,r0
    cmp/eq  #1,r0
    bf      fk_release
    mov.l   @(4,r4),r0
    cmp/eq  #1,r0
    bf      fk_held
    mov     #0,r0
    mov.l   r0,@(V_FIRED,r1)
fk_held:
    mov.l   @(8,r4),r0          ; held: the long-press stage reached?
    mov     #2,r2
    cmp/ge  r2,r0
    bf      fk_ret0
    mov.l   @(V_FIRED,r1),r0    ; once per press
    tst     r0,r0
    bf      fk_ret0
    mov     #1,r0
    mov.l   r0,@(V_FIRED,r1)
    mov.l   L_vars2,r1          ; the TRACK FILTER screen (stage B's fs_open; without stage B: nothing)
    mov.l   @(N_EDITVEC,r1),r1
    tst     r1,r1
    bt      fk_ret0
    jmp     @r1
    nop
fk_release:
    mov     #0,r2               ; the release: its stage cleared
    mov.l   r2,@(8,r4)
    mov.l   @(V_FIRED,r1),r0
    tst     r0,r0
    bt      fk_long             ; a tap: on / off
    rts
    mov.l   r2,@(V_FIRED,r1)    ; (a long press: done)
fk_ret0:
    rts
    mov     #0,r0

; ======== (pool)
; a tap = the MK2's short press, with the MK2's gates:
; only while the browse list is on screen (UI mode
; 2: the MK2's FUN_0951cd8a reaches its toggle FUN_095108ec only in browse state 2, its case 0x101b returns unless
; FUN_0951959e() == 2; on the playback screen, in TAG LIST, INFO, ... a short press does nothing)
; and only in a track list the MK2 filters (ft_where,
; its FUN_09519f54). There: the list shown is the filtered one (ft_src: the filter's server) -> off; else -> on (the
; MK2's FUN_095180e4(ui, the list on screen not filtered); fs_onoff turns a filter left on in another server off once
; the new one accepted),
; the key lit at once (the server's answer follows); anywhere else nothing, the key stays as it is
fk_long:
    mov.l   r8,@-r15
    sts.l   pr,@-r15
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #2,r0
    bf      fl_done
    bsr     ft_where
    nop
    cmp/pl  r0
    bf      fl_done
    mov     #1,r8
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fl_post
    bsr     ft_src              ; on: this list the filtered one -> off
    nop
    tst     r0,r0
    bt      fl_post
    mov     #0,r8
fl_post:
    mov.l   L_vars,r1
    mov     #V_ARM,r0
    mov.l   r8,@(r0,r1)
    bsr     fk_apply
    mov     r8,r4
fl_done:
    lds.l   @r15+,pr
    mov.l   @r15+,r8
    rts
    mov     #0,r0

; ft_where() -> r0 = 1 while the browse context (its current source) shows a track list the MK2 filters (its
; FUN_09519f54): list kind 4 at any depth ([TRACK], a playlist's, an album's, a key's ... tracks, also one reached from
; the search results) under a category of the root menu (the item entered there: 0x80..0xff) other than FOLDER 0x90,
; 0x98 and MATCHING 0xaa; else 0 (no browse context, the media / root menu, a list of artists, albums, playlists, the
; search results (kind 0x63), anything under those categories or below a root without a library category; source 3,
; the DISC source: the MK2's relist FUN_0929d476 needs source != 3 = its DISC (FUN_095175ec device 1 -> 3; the 700's
; FUN_08daff02 the same, its DISC key is our FILTER key, so never browsed here: formal only; rekordbox = source 4 on
; both). r0..r3
ft_where:
    mov.l   L_ctxp,r1
    mov.l   @r1,r2
    tst     r2,r2
    bt      ftw_0
    mov.l   @(C_SRC,r2),r0
    cmp/eq  #3,r0
    bt      ftw_0
    mov     r0,r3               ; depth = *(ctx + 0x6998 + source * 4)
    shll2   r3
    mov.l   L_kdepth,r1
    add     r2,r1
    add     r1,r3
    mov.l   @r3,r3
    mov.l   L_kstsrc,r1         ; the category: ctx + 0x10c78 + source * 0x1920 + 0x218 (depth 1) + 0x10
    mul.l   r0,r1
    sts     macl,r1
    add     r2,r1
    mov.l   L_krootcat,r0
    add     r0,r1
    mov     #2,r0
    cmp/ge  r0,r3
    bf      ftw_0               ; the media, the root menu (its record's type: the item under the cursor)
    mov.w   @r1,r0
    extu.w  r0,r0
    mov     r0,r1
    shlr8   r1
    tst     r1,r1
    bf      ftw_0               ; not a menu id
    tst     #0x80,r0
    bt      ftw_0               ; (a folder or a file: no library category)
    exts.b  r0,r0               ; (0x80..0xff as the signed byte cmp/eq compares with)
    cmp/eq  #R_FOLDER-256,r0
    bt      ftw_0
    cmp/eq  #R_98-256,r0
    bt      ftw_0
    cmp/eq  #R_MATCHING-256,r0
    bt      ftw_0
    mov.l   L_kkind,r0
    mov.w   @(r0,r2),r0
    cmp/eq  #KIND_TRACK,r0
    bf      ftw_0
    rts
    mov     #1,r0
ftw_0:
    rts
    mov     #0,r0

; ft_src() -> r0 = 1 while the browse context shows the server the filter is on in: its source (V_SRC) and that
; source's block naming the same server (V_CONN / V_SLOT: LINK browses each player's media through one source), else 0.
; r0..r3
ft_src:
    mov.l   L_ctxp,r1
    mov.l   @r1,r2
    tst     r2,r2
    bt      fts_no
    mov.l   L_vars,r1
    mov.l   @(C_SRC,r2),r0
    mov.l   @(V_SRC,r1),r3
    cmp/eq  r3,r0
    bf      fts_no
    shll2   r0                  ; its block: *(ctx + 0x6970 + source * 4) = {conn, slot, ..}
    mov.l   L_kblocks,r3
    add     r3,r2
    mov.l   @(r0,r2),r2
    tst     r2,r2
    bt      fts_no
    mov     #V_CONN,r0
    mov.l   @(r0,r1),r3
    mov.l   @r2,r0
    cmp/eq  r3,r0
    bf      fts_no
    mov     #V_SLOT,r0
    mov.l   @(r0,r1),r3
    mov.l   @(4,r2),r0
    cmp/eq  r3,r0
    rts
    movt    r0
fts_no:
    rts
    mov     #0,r0

; fk_apply(r4 = state): our request to the browse task (sub 1: 0x3007, the list again); then, while the list shows,
; the list redrawn (browse command 3, +0x76 = 0). (The browse task requests the list again either way: browse shows it
; as it is now when it comes back.)
fk_apply:
    mov.l   r8,@-r15
    sts.l   pr,@-r15
    mov     r4,r8
    mov     #1,r4
    bsr     fp_post
    mov     r8,r5
    tst     r0,r0
    bf      fa_done
    mov.l   L_uistate,r1        ; the list on screen?
    mov.l   @r1,r0
    cmp/eq  #2,r0
    bf      fa_done
    ; the redraw: as FUN_08db0128 (enter) with +0x76 = 0, +0x78 = 1, and its bookkeeping
""" + FP + """    mov.l   L_xf,r1
    jsr     @r1
    nop
    mov     r0,r8               ; (FUN_08dcd52c's case 0x1005 hands this to the bookkeeping)
    mov     #0,r1
    mov.l   r1,@-r15
    mov.l   r1,@-r15
    mov     #1,r1
    mov.l   r1,@-r15
""" + FP + """    mov.l   L_uictx,r4
    mov     #3,r5
    mov     #8,r6
    mov     #0,r7
    mov.l   L_post709,r1
    jsr     @r1
    nop
    add     #12,r15
    tst     r0,r0
    bf      fa_seq
""" + FP + """    mov.l   L_seqf,r1
    jsr     @r1
    nop
    mov     r0,r6
""" + FP + """    mov.l   L_uictx,r4
    mov     #3,r5
    mov     r8,r7
    mov.l   L_pend,r1
    jsr     @r1
    nop
fa_seq:
    mov.l   L_uictx,r1
    mov.l   @(16,r1),r0
    add     #1,r0
    mov.l   r0,@(16,r1)
fa_done:
    lds.l   @r15+,pr
    rts
    mov.l   @r15+,r8

; ======== (pool)
; UI task: the browse task's replies (FUN_08dce9dc(r4 = UI ctx, r5 = the reply), through the dispatcher's literal).
; After it, while the filter is on: the key lit while browse shows its source, dark in another one (LINK: the MK2's
; filter stays on in the USB server meanwhile, its list filtered again on the way back)
fr_reply:
    mov.l   r8,@-r15
    sts.l   pr,@-r15
    mov.l   L_replyprev,r1
    jsr     @r1
    nop
    mov     r0,r8               ; its result, handed back
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fr_ret
    bsr     ft_src
    nop
    mov     r0,r2
    mov.l   L_vars,r1
    mov     #V_ARM,r0
    mov.l   r2,@(r0,r1)
fr_ret:
    mov     r8,r0
    lds.l   @r15+,pr
    rts
    mov.l   @r15+,r8

; ======== (pool)
; UI task, INFO_JUMP (FUN_08dcd52c case 0x1005 -> FUN_08db0128(r4 ctx, r5, r6 = FUN_08daceb0's answer) through its
; literal): as the MK2's case 0x1005 (0x0954c526..c542): in UI mode 4 / 5 with the answer 2, while the filter is on in
; the server browse shows, the filter off first - its FUN_095180e4(ui, 0): our sub 2, off without a list request (the
; jump makes its own). Our request goes ahead of the jump's enter in the browse task's mailbox. Then the jump, as before
fu_info:
    mov.l   r4,@-r15
    mov.l   r5,@-r15
    mov.l   r6,@-r15
    sts.l   pr,@-r15
    mov     r6,r0
    cmp/eq  #2,r0
    bf      fui_go
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #4,r0
    bt      fui_mode
    cmp/eq  #5,r0
    bf      fui_go
fui_mode:
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fui_go
    bsr     ft_src
    nop
    tst     r0,r0
    bt      fui_go
    mov     #2,r4
    bsr     fp_post
    mov     #0,r5
fui_go:
    lds.l   @r15+,pr
    mov.l   @r15+,r6
    mov.l   @r15+,r5
    mov.l   @r15+,r4
    mov.l   L_infoprev,r1
    jmp     @r1
    nop

; UI task, UPDATE_PLAY_TRACK (case 0x1006, UI mode 2 / 3 -> FUN_08db048a(r4 ctx) = browse command 9 through its literal):
; as the MK2's case 0x1006 (0x0954c3bc..c3d0) not while the list on screen is a filtered one (the playing track's place
; is its whole list's): the filter on in the server browse shows, in a track list it filters -> nothing (0, as the
; MK2 leaves its result); else on as before
fu_play:
    mov.l   r4,@-r15
    sts.l   pr,@-r15
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fup_go
    bsr     ft_where
    nop
    cmp/pl  r0
    bf      fup_go
    bsr     ft_src
    nop
    tst     r0,r0
    bt      fup_go
    lds.l   @r15+,pr
    mov.l   @r15+,r4
    rts
    mov     #0,r0
fup_go:
    lds.l   @r15+,pr
    mov.l   @r15+,r4
    mov.l   L_playprev,r1
    jmp     @r1
    nop

; ======== (pool)
; UI task, "the browse list is a track list" (FUN_08db10a2(r4 = UI list record): row 0 a track kind, through 7 of its 8
; literals): its answer, and 1 too for the browse list's record 0 while the filtered list shows (UI
; mode 2, the filter on, `ft_where`, `ft_src`), as the MK2's list flag (FUN_09519936) answers for its empty filtered
; [TRACK]: the track list's layout, no preview panel over an empty result. Anything else: the stock answer (an empty
; LINK / search / unfiltered list keeps its panel). MACL kept (the stock predicate keeps it; ft_where multiplies)
fu_tlist:
    sts.l   macl,@-r15
    sts.l   pr,@-r15
    mov.l   r4,@-r15
    mov.l   L_tlprev,r1
    jsr     @r1
    nop
    mov.l   @r15+,r4
    tst     r0,r0
    bf      ftl_ret             ; row 0 a track: the stock answer
    tst     r4,r4
    bf      ftl_ret             ; (r0 = 0) another record (1: the preview panel's list)
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #2,r0
    bf      ftl_no
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      ftl_ret
    bsr     ft_where
    nop
    cmp/pl  r0
    bf      ftl_no
    bsr     ft_src              ; r0 = 1 in the filter's server, else 0
    nop
    bra     ftl_ret
    nop
ftl_no:
    mov     #0,r0
ftl_ret:
    lds.l   @r15+,pr
    rts
    lds.l   @r15+,macl

; ======== (pool)
; fp_post(r4 = sub, r5 = argument) -> r0 = 0 when sent: our request kind to the browse task, built as the 0x71a
; poster FUN_08db06b0 builds its message
fp_post:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    add     #-4,r15
    mov     r4,r8
    mov     r5,r9
    mov.l   L_ppool,r10
    mov     #0,r0
    mov.l   r0,@r15
""" + FP + """    mov.l   @r10,r4
    mov     r15,r5
    mov     #39,r6
    shll8   r6
    add     #16,r6              ; 10000 ticks
    mov.l   L_pget,r1
    jsr     @r1
    nop
    tst     r0,r0
    bt      fpp_got
""" + FP + """    mov.l   @r10,r4
    mov     r15,r5
    mov     #-1,r6
    mov.l   L_pget,r1
    jsr     @r1
    nop
fpp_got:
    mov.l   @r15,r14
    tst     r14,r14
    bt      fpp_fail
""" + FP + """    mov     r14,r4
    mov     #0,r5
    mov     #8,r6
    shll8   r6
    add     #0x70,r6            ; 0x870
    mov.l   L_memset,r1
    jsr     @r1
    nop
    mov.l   L_psender,r1
    mov.l   @r1,r0
    mov.l   r0,@(4,r14)
    mov.w   L_k71c,r0
    mov.l   r0,@(8,r14)
""" + FP + """    mov.l   L_ptaskid,r1
    jsr     @r1
    nop
    mov.l   r0,@(16,r14)
    mov.l   L_preply,r1
    mov.l   @r1,r0
    mov.l   r0,@(20,r14)
    mov.l   @r10,r0
    mov.l   r0,@(24,r14)
    mov     #8,r0
    mov.l   r0,@(28,r14)
    mov     #120,r0
    mov.l   r0,@(32,r14)
""" + FP + """    mov.l   L_ptick,r1
    jsr     @r1
    nop
    mov     r14,r1
    add     #0x6c,r1
    mov.l   r0,@r1
    add     #4,r1
    mov     r8,r0
    mov.w   r0,@r1              ; +0x70 sub
    mov     r9,r0
    mov.w   r0,@(2,r1)          ; +0x72 argument
""" + FP + """    mov.l   L_pmbox,r1
    mov.l   @r1,r4
    mov     r14,r5
    mov.l   L_psend,r1
    jsr     @r1
    nop
    bra     fpp_ret
    nop
fpp_fail:
    mov     #-1,r0
fpp_ret:
    add     #4,r15
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== display task: screen 2 (the browse list)'s enter function, then the header
fd_enter2:
    sts.l   pr,@-r15
    mov.l   L_enter2prev,r1
    jsr     @r1
    nop
    bsr     fd_header
    nop
    lds.l   @r15+,pr
    rts
    nop

; ======== (pool)
; the header: "[%3d]" in node 2 and the funnel on the bar while the filter is on in the track list shown (only on a
; change)
fd_header:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov     #0,r8               ; r8 = want, r9 = the count
    mov     #0,r9
    mov.l   L_uistate,r1
    mov.l   @r1,r0
    cmp/eq  #2,r0
    bf      fh_have
    mov.l   L_vars,r1
    mov.l   @(V_ON,r1),r0
    tst     r0,r0
    bt      fh_have
    bsr     ft_where
    nop
    cmp/pl  r0
    bf      fh_have
    bsr     ft_src              ; (its server: another LINK player's list is not the filtered one)
    nop
    tst     r0,r0
    bt      fh_have
    mov.l   L_vars,r1
    mov.l   @(V_SRC,r1),r2
    mov.l   L_ctxp,r1
    mov.l   @r1,r14
    mov.l   @(C_SRC,r14),r0
    cmp/eq  r2,r0
    bf      fh_have
    shll2   r0                  ; the list state's count: ctx + 0x10c78 + source * 0x1920 + depth * 0x218
    mov.l   L_kdepth,r1
    add     r14,r1
    mov.l   @(r0,r1),r0
    mov.l   L_kstdep,r1
    mul.l   r0,r1
    sts     macl,r1
    mov.l   L_kstsrc,r0
    mul.l   r2,r0
    sts     macl,r0
    add     r0,r1
    mov.l   L_kstate,r0
    add     r0,r1
    add     r14,r1
    mov.l   @r1,r9
    mov     #1,r8
fh_have:
    mov.l   L_vars,r14
    tst     r8,r8
    bt      fh_cmp
    ; shown: the count string goes into node 2's text, which is bound to a slot of the display state (DS_N2), and
    ; that state is copied anew from the UI task's every cycle: so the slot is written every cycle, after the copy
    mov.l   @(V_SHOWN,r14),r0
    tst     r0,r0
    bt      fh_fmt
    mov.l   @(V_SHOWN_N,r14),r0
    cmp/eq  r9,r0
    bt      fh_copy
fh_fmt:                         ; the MK2's "[%4d]", "[>999]" from 1000 up (its list header FUN_092c64fc at 0x092c6272,
    mov     r14,r2              ; its TRACK FILTER header FUN_09516388 at 0x095163ec; strings 0x08094078 / 0x08094080)
    add     #V_TXT,r2           ; the text is built at V_TXT
    mov     #0x5b,r0            ; [
    mov.w   r0,@r2
    add     #2,r2
    mov     r9,r4
    cmp/pz  r4
    bt      fh_pos
    mov     #0,r4
fh_pos:
    mov.w   L_k1000,r5
    cmp/ge  r5,r4
    bf      fh_n4
    mov     #0x3e,r0            ; >999
    mov.w   r0,@r2
    mov     #0x39,r0
    mov.w   r0,@(2,r2)
    mov.w   r0,@(4,r2)
    mov.w   r0,@(6,r2)
    bra     fh_close
    add     #8,r2
fh_n4:
    bsr     fh_digit
    mov     #0,r7               ; r7 = a digit written already
    mov     #100,r5
    bsr     fh_digit
    nop
    mov     #10,r5
    bsr     fh_digit
    nop
    mov     #1,r7
    mov     #1,r5
    bsr     fh_digit
    nop
fh_close:
    mov     #0x5d,r0            ; ]
    mov.w   r0,@r2
    mov     #0,r0
    mov.w   r0,@(2,r2)
fh_copy:
    mov     r14,r1
    add     #V_TXT,r1
    mov.l   L_dsn2,r2
    mov     #8,r3
fh_cp:
    mov.w   @r1+,r0
    dt      r3
    mov.w   r0,@r2
    bf/s    fh_cp
    add     #2,r2
fh_cmp:
    mov.l   @(V_SHOWN,r14),r0
    cmp/eq  r8,r0
    bf      fh_change
    tst     r8,r8
    bt      fh_out
    mov.l   @(V_SHOWN_N,r14),r0
    cmp/eq  r9,r0
    bf      fh_change
fh_out:
    bra     fh_ret
    nop
fh_change:
    mov.l   r8,@(V_SHOWN,r14)
    mov.l   r9,@(V_SHOWN_N,r14)
    mov.l   r8,@(V_FUNNEL,r14)
    tst     r8,r8
    bf      fh_redraw
    mov     #0,r0               ; hidden: the slot empty again (as the next copy leaves it)
    mov.l   L_dsn2,r1
    mov.w   r0,@r1
fh_redraw:
""" + FP + """    mov     #0,r4               ; the list panel
    mov.w   L_listgi,r5
    mov.l   L_getnode,r1
    jsr     @r1
    nop
    tst     r0,r0
    bt      fh_ret
""" + FP + """    mov     r0,r4               ; its header bar: SetVisible(1) flags the screen stack, so the header is drawn again
    mov     #N_BAR,r5
    mov.l   L_getnode,r1
    jsr     @r1
    nop
    tst     r0,r0
    bt      fh_ret
    mov     r0,r4
    mov.l   @r0,r1
    mov.l   @(0x14,r1),r1
""" + FP_R5 + """    jsr     @r1
    mov     #1,r5
fh_ret:
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== (pool)
; fh_digit: r4 = the rest, r5 = the place value, r7 = a digit written already (then zeros print): writes a digit or a
; space (a leading zero of the 4-wide field) at r2
fh_digit:
    mov     #0x30,r0
fd_sub:
    cmp/hs  r5,r4
    bf      fd_out
    sub     r5,r4
    bra     fd_sub
    add     #1,r0
fd_out:
    cmp/eq  #0x30,r0
    bf      fd_put
    tst     r7,r7
    bf      fd_put
    mov     #0x20,r0
    mov.w   r0,@r2
    rts
    add     #2,r2
fd_put:
    mov     #1,r7
    mov.w   r0,@r2
    rts
    add     #2,r2

; ======== panel task: the touch handler (r4 touching, r5 x, r6 y, r7 the raw key buffer): a touch that starts on the
; FILTER key is the key's: its raw bit (the DISC key's) while the finger is on the key, the stock region held dead.
; Not in the mods' own UI modes (10 / 11: their panels cover the bar, their touch handlers own it); else as before.
ft_touch:                       ; (entered by a jump: pr is the caller's, kept for the handler after us)
    sts.l   pr,@-r15
    mov.l   L_vars2,r1
    tst     r4,r4
    bt      ft_up
    mov.l   @(N_FOWN,r1),r0
    tst     r0,r0
    bf      ft_own
    mov.l   L_uistate,r2
    mov.l   @r2,r0
    mov     #10,r2
    cmp/hs  r2,r0
    bt      ft_prev
    mov.l   L_region,r2         ; a new touch only (no stock region taken yet)
    mov.l   @r2,r0
    cmp/eq  #0x1e,r0
    bf      ft_prev
    bsr     ft_in
    nop
    bf      ft_prev
    mov     #1,r0
    mov.l   r0,@(N_FOWN,r1)
ft_own:
    mov.l   L_region,r2
    mov     #0x1d,r0
    mov.l   r0,@r2
    bsr     ft_in
    nop
    bf      ft_prev
    mov     #RAW_DISC,r0
    mov.b   @(r0,r7),r2
    mov     #BIT_DISC,r3
    or      r3,r2
    bra     ft_prev
    mov.b   r2,@(r0,r7)
ft_up:
    mov     #0,r0
    mov.l   r0,@(N_FOWN,r1)
ft_prev:
    lds.l   @r15+,pr
    mov.l   L_touchprev,r1
    jmp     @r1
    nop
ft_in:                          ; T = (r5, r6) on the FILTER key
    mov.w   L_fkx,r0
    mov     r5,r2
    sub     r0,r2
    mov     #FKEY_W,r3
    cmp/hs  r3,r2
    bt      ft_no
    mov     #FKEY_Y,r0
    mov     r6,r2
    sub     r0,r2
    mov     #FKEY_H,r3
    cmp/hs  r3,r2
    bt      ft_no
    rts
    sett
ft_no:
    rts
    clrt

; ======== the image lookup: the top bar (ours, in its buttons' buffers); a header bar while the funnel shows -> FSLOT
; (the bar + the funnel)
fi_lookup:                      ; entered from the lookup head: r4 = image id (macl pushed, unless chained 'raw')
    mov.w   L_nav0,r2
    mov     r4,r0
    sub     r2,r0
    mov     #NAV_N,r3
    cmp/hs  r3,r0
    bt      fi_bars
    bra     fn_nav
    nop
fi_bars:
    mov.l   L_vars,r1
    mov.l   @(V_FUNNEL,r1),r0
    tst     r0,r0
    bt      fi_prev
    mov.l   L_uistate,r2        ; only on the browse screen: the playback screen's title bar is the same image (and
    mov.l   @r2,r0              ; the list screen, which clears V_FUNNEL, is not running there)
    cmp/eq  #2,r0
    bf      fi_prev
    mov.w   L_bar0lo,r2
    cmp/ge  r2,r4
    bf      fi_prev
    mov.w   L_bar0hi,r2
    cmp/gt  r2,r4
    bf      fi_ours
    mov.w   L_bar1lo,r2
    cmp/ge  r2,r4
    bf      fi_prev
    mov.w   L_bar1hi,r2
    cmp/gt  r2,r4
    bt      fi_prev
fi_ours:
""" + FI_MACL + """    mov.l   @(V_LASTF,r1),r0
    cmp/eq  r4,r0
    bt      fi_have
    mov     #-1,r0              ; FSLOT is no bar while it is written
    mov.l   r0,@(V_LASTF,r1)
    mov     #44,r3              ; the bar's pixels: dir base + its record's +32
    mul.l   r4,r3
    sts     macl,r3
    mov.l   L_dirvar,r2
    mov.l   @r2,r2
    add     r2,r3
    mov.l   @(32,r3),r3
    mov.l   L_imgbase,r2
    add     r2,r3               ; r3 = source
    mov.l   L_fslot,r5          ; r5 = destination
""" + FI_COPY + """    mov.l   L_ftab,r3           ; the funnel's pixels on it
    mov.w   L_fnum,r6
    mov.l   L_fslot,r5
fi_fun:
    mov.w   @r3+,r0
    extu.w  r0,r0
    add     r0,r0
    mov.w   @r3+,r2
    dt      r6
    bf/s    fi_fun
    mov.w   r2,@(r0,r5)
    mov.l   L_fslot,r6          ; the 2D engine reads it from RAM, the operand cache is copy-back: write it back
    mov.l   L_fslotend,r5
fi_wb:
    .word   0x06a3              ; ocbp @r6
    add     #32,r6
    cmp/hs  r5,r6
    bf      fi_wb
    .word   0x00ab              ; synco
    mov.l   L_vars,r1
    mov.l   r4,@(V_LASTF,r1)
fi_have:
    mov.l   L_frec,r6
    mov     #24,r0
    mov.l   L_imgbase,r5
    mov.l   L_reentry,r1
    jmp     @r1
    nop
fi_prev:
""" + FI_PREV + """
fn_nav:                         ; r0 = id - 0x364: our image (MENU's: + the FILTER key's state), unpacked into its
""" + FI_MACL + """    mov.l   L_navmap,r3         ; button's buffer unless already there
    mov.b   @(r0,r3),r1
    extu.b  r1,r1               ; r1 = the image (MENU: the first of its 4)
    add     #-8,r0              ; MENU (0x36c..0x36f)?
    mov     #4,r3
    cmp/hs  r3,r0
    bt      fn_img
    mov.l   L_vars,r2           ; + the key's state: 0 on, 1 on + pressed, 2 off, 3 off + pressed. On = the funnel
    mov.l   @(V_FUNNEL,r2),r0   ; shows: the filter on in the track list the browse screen shows (V_FUNNEL, not V_ARM:
    tst     r0,r0               ; V_ARM is on on the playback screen and in TAG LIST too)
    bt      fn_off
    mov.l   L_uistate,r2
    mov.l   @r2,r0
    cmp/eq  #2,r0
    bt      fn_on
fn_off:
    add     #2,r1
fn_on:
    mov.l   L_fkpressed,r2
    mov.l   @r2,r0
    tst     r0,r0
    bt      fn_img
    add     #1,r1
fn_img:
    mov.l   L_navslot,r3
    mov     r1,r0
    mov.b   @(r0,r3),r7
    extu.b  r7,r7
    shll2   r7                  ; r7 = 4 x its buffer
    mov.l   L_navlast,r3
    add     r7,r3               ; r3 = &LAST[buffer]
    mov.l   @r3,r0
    cmp/eq  r1,r0
    bt      fn_have
    mov     #-1,r0
    mov.l   r0,@r3
    mov.l   r3,@-r15
    mov.l   L_navaddr,r2
    mov     r7,r0
    mov.l   @(r0,r2),r5         ; r5 = the buffer
    mov.l   r5,@-r15
    mov.l   L_navctab,r2
    mov     r1,r0
    shll2   r0
    mov.l   @(r0,r2),r3         ; r3 = its compressed pixels (img_lz)
    mov.w   L_k7fff,r7
fn_tag:
    mov.w   @r3+,r0
    cmp/pz  r0
    bf      fn_match
    tst     r0,r0
    bt      fn_done
fn_lit:
    mov.w   @r3+,r2
    dt      r0
    mov.w   r2,@r5
    bf/s    fn_lit
    add     #2,r5
    bra     fn_tag
    nop
fn_match:
    and     r7,r0
    mov.w   @r3+,r2
    extu.w  r2,r2
    add     r2,r2
    mov     r5,r6
    sub     r2,r6
fn_copy:
    mov.w   @r6+,r2
    dt      r0
    mov.w   r2,@r5
    bf/s    fn_copy
    add     #2,r5
    bra     fn_tag
    nop
fn_done:
    mov.l   @r15+,r6            ; the 2D engine reads it from RAM, the operand cache is copy-back: write it back
fn_wb:
    .word   0x06a3              ; ocbp @r6
    add     #32,r6
    cmp/hs  r5,r6
    bf      fn_wb
    .word   0x00ab              ; synco
    mov.l   @r15+,r3
    mov.l   r1,@r3
fn_have:
    mov     #44,r3
    mul.l   r1,r3
    sts     macl,r6
    mov.l   L_navdir,r2
    add     r2,r6
    mov     #24,r0
    mov.l   L_imgbase,r5
    mov.l   L_reentry,r1
    jmp     @r1
    nop
"""
POOL = {
    'L_fmask': ('long', '0xffe7ffff'),
    'L_vars': ('long', 'VARS'),
    'L_ctxp': ('long', 'CTXP'),
    'L_kblocks': ('long', 'C_BLOCKS'),
    'L_kdepth': ('long', 'C_DEPTH'),
    'L_kkind': ('long', 'C_KIND'),
    'L_kstate': ('long', 'C_STATE'),
    'L_kstsrc': ('long', 'ST_SRC'),
    'L_kstdep': ('long', 'ST_DEPTH'),
    'L_krootcat': ('long', 'C_ROOTCAT'),
    'L_m88': ('long', '0xffffff78'),
    'L_swback': ('long', 'SW_RESUME'),
    'L_ready': ('long', 'F_READY'),
    'L_alloc': ('long', 'F_ALLOC'),
    'L_memset': ('long', 'F_MEMSET'),
    'L_build': ('long', 'F_BUILD'),
    'L_send': ('long', 'F_SEND'),
    'L_waitdw': ('long', 'F_WAITDW'),
    'L_relist': ('long', 'RELIST'),
    'L_offcid': ('long', 'OFFCID'),
    'L_keyprev': ('long', 'KEY_PREV'),
    'L_discslot': ('long', 'KEY_TABLE + 16 * SLOT_DISC + 12'),
    'L_fkfilter': ('long', 'fk_filter'),
    'L_fkpressed': ('long', 'KEY_TABLE + 16 * SLOT_DISC'),
    'L_vars2': ('long', 'VARS2'),
    'L_region': ('long', 'REGION_VAR'),
    'L_touchprev': ('long', 'TOUCH_PREV'),
    'L_navmap': ('long', 'NAVMAP_A'),
    'L_navslot': ('long', 'NAVSLOT_A'),
    'L_navlast': ('long', 'VARS2 + N_LAST'),
    'L_navaddr': ('long', 'NAVADDR'),
    'L_navctab': ('long', 'NAVCTAB'),
    'L_navdir': ('long', 'NAVDIR'),
    'L_uistate': ('long', 'UISTATE'),
    'L_uictx': ('long', 'UICTX'),
    'L_post709': ('long', 'POST709'),
    'L_pend': ('long', 'PEND'),
    'L_seqf': ('long', 'SEQF'),
    'L_xf': ('long', 'XF'),
    'L_ppool': ('long', 'P_POOL'),
    'L_pget': ('long', 'P_GET'),
    'L_psender': ('long', 'P_SENDER'),
    'L_ptaskid': ('long', 'P_TASKID'),
    'L_preply': ('long', 'P_REPLY'),
    'L_ptick': ('long', 'P_TICK'),
    'L_psend': ('long', 'P_SEND'),
    'L_pmbox': ('long', 'P_MBOX'),
    'L_enter2prev': ('long', 'ENTER2_PREV'),
    'L_langset': ('long', 'LANGSET'),
    'L_lang2font': ('long', 'LANG2FONT'),
    'L_fontsel': ('long', 'FONTSEL'),
    'L_getnode': ('long', 'GETNODE'),
    'L_settext': ('long', 'SETTEXT'),
    'L_dsn2': ('long', 'DS_N2'),
    'L_dirvar': ('long', 'DIRBASE_VAR'),
    'L_imgbase': ('long', 'IMGDIR_700'),
    'L_fslot': ('long', 'FSLOT'),
    'L_fslotend': ('long', 'FSLOT + FSLOT_SZ'),
    'L_ftab': ('long', 'FUNNEL_TAB'),
    'L_frec': ('long', 'FREC'),
    'L_reentry': ('long', 'LOOKUP_REENTRY'),
    'L_lkprev': ('long', 'LK_PREV'),
    'L_replyprev': ('long', 'REPLY_PREV'),
    'L_infoprev': ('long', 'INFO_PREV'), 'L_playprev': ('long', 'PLAY_PREV'), 'L_tlprev': ('long', 'TL_PREV'),
    'L_k71c': ('word', 'KIND'),
    'L_k709': ('word', '0x709'),
    'L_k1000': ('word', '1000'),
    'L_listgi': ('word', 'LIST_GI'),
    'L_bar0lo': ('word', 'BAR0LO'),
    'L_bar0hi': ('word', 'BAR0HI'),
    'L_bar1lo': ('word', 'BAR1LO'),
    'L_bar1hi': ('word', 'BAR1HI'),
    'L_bwords': ('word', 'BWORDS'),
    'L_w3rows': ('word', str(BW * 3 // 2)), 'L_w1row': ('word', str(BW // 2)), 'L_brow': ('word', str(BW * 2)),
    'L_w24rows': ('word', str(BW * 24 // 2)),     # (option B's copy: 3 rows, 1 row, a row's bytes, 24 rows)
    'L_fnum': ('word', 'FNUM'),
    'L_n700': ('word', 'N_IMG_700'),
    'L_nav0': ('word', 'NAV0'),
    'L_fkx': ('word', 'FKEY_X'),
    'L_k7fff': ('word', '0x7fff'),
    'L_ldnext': ('long', 'LOAD_HOOK + 14'), 'L_ldk11': ('long', 'LOAD_K11'),
    'L_kfctx': ('word', 'LF_CTX'), 'L_kfblock': ('word', 'LF_BLOCK'), 'L_kfkind': ('word', 'LF_KIND'),
    'L_kfcount': ('word', 'LF_COUNT'), 'L_kfload': ('word', 'LF_LOAD'), 'L_kfrec': ('word', 'LF_REC'),
}


def pooled(text, k):
    """a section with its own literal pool: every L_name becomes L_name_k, the pool follows the section"""
    used = sorted(set(re.findall(r'\bL_\w+\b', text)))
    text = re.sub(r'\b(L_\w+)\b', lambda m: m.group(1) + '_' + k, text)
    longs = [n for n in used if POOL[n][0] == 'long']
    words = [n for n in used if POOL[n][0] == 'word']
    out = text + '    .align 4\n'
    out += ''.join(f'{n}_{k}:\n    .long {POOL[n][1]}\n' for n in longs)
    out += ''.join(f'{n}_{k}:\n    .word {POOL[n][1]}\n' for n in words)
    return out + '    .align 4\n'


secs = re.split(r'(?m)^(?=; ======== )', src_asm)
src_asm = ''.join(pooled(t, str(i)) for i, t in enumerate(secs) if t.strip())
FSLOT_SZ = BW * BH_OUT * 2                      # (option B: 30 rows)
FSLOT_APP_SZ = BW * BH * 2                      # the appended slot (27 rows; unused with option B, kept: the layout)
assert FSLOT_SZ % 32 == 0 and FSLOT_APP_SZ % 32 == 0
asm = Asm(CODE, dict(
    V_ON=V_ON, V_SRC=V_SRC, V_COUNT=V_COUNT, V_GEN=V_GEN, V_SHOWN=V_SHOWN, V_SHOWN_N=V_SHOWN_N, V_FUNNEL=V_FUNNEL,
    V_ARM=V_ARM, REPLY_PREV=REPLY_PREV, V_LASTF=V_LASTF, V_FIRED=V_FIRED, V_EMPTY=V_EMPTY, V_TXT=V_TXT, VARS=VARS, CTXP=CTXP,
    VARS2=VARS2, N_FOWN=N_FOWN, N_EDITVEC=N_EDITVEC, N_DISCPREV=N_DISCPREV, N_LAST=N_LAST, SLOT_DISC=SLOT_DISC,
    RAW_DISC=RAW_DISC, BIT_DISC=BIT_DISC, REGION_VAR=REGION_VAR, TOUCH_PREV=TOUCH_PREV, NAVMAP_A=NAVMAP_A,
    NAVSLOT_A=NAVSLOT_A, NAVADDR=NAVADDR, NAVCTAB=NAVCTAB, NAVDIR=NAVDIR, NAV0=NAV0, NAV_N=NAV_N, FKEY_X=FKEY_X,
    FKEY_Y=FKEY_Y, FKEY_W=FKEY_W, FKEY_H=FKEY_H,
    V_A0=V_A0, V_A1=V_A1, V_A2=V_A2, V_A3=V_A3, V_N2VIS=V_N2VIS, V_CONN=V_CONN, V_SLOT=V_SLOT,
    INFO_PREV=INFO_PREV, PLAY_PREV=PLAY_PREV, TL_PREV=TL_PREV,
    LOAD_HOOK=LOAD_HOOK, LOAD_K11=LOAD_K11, LF_CTX=LF_CTX, LF_COUNT=LF_COUNT, LF_KIND=LF_KIND, LF_BLOCK=LF_BLOCK,
    LF_LOAD=LF_LOAD, LF_REC=LF_REC,
    C_SRC=C_SRC, C_ABORT=C_ABORT, C_BLOCKS=C_BLOCKS, C_DEPTH=C_DEPTH, C_KIND=C_KIND, C_STATE=C_STATE, ST_SRC=ST_SRC,
    ST_DEPTH=ST_DEPTH, KIND_TRACK=KIND_TRACK, C_ROOTCAT=C_ROOTCAT, R_FOLDER=ROOT_NOFILTER[0],
    R_98=ROOT_NOFILTER[1], R_MATCHING=ROOT_NOFILTER[2], SW_RESUME=SW_RESUME, F_READY=F_READY, F_ALLOC=F_ALLOC,
    F_MEMSET=F_MEMSET, F_BUILD=F_BUILD, F_SEND=F_SEND, F_WAITDW=F_WAITDW, RELIST=RELIST, OFFCID=OFFCID,
    KEY_PREV=KEY_PREV, KEY_TABLE=KEY_TABLE, UISTATE=UISTATE, UICTX=UICTX, POST709=POST709,
    PEND=PEND, SEQF=SEQF, XF=XF, P_POOL=P_POOL, P_GET=P_GET, P_SENDER=P_SENDER, P_TASKID=P_TASKID,
    P_REPLY=P_REPLY, P_TICK=P_TICK, P_SEND=P_SEND, P_MBOX=P_MBOX, ENTER2_PREV=ENTER2_PREV, LANGSET=LANGSET,
    LANG2FONT=LANG2FONT, FONTSEL=FONTSEL, GETNODE=GETNODE, SETTEXT=SETTEXT, DIRBASE_VAR=DIRBASE_VAR,
    IMGDIR_700=IMGDIR_700, FSLOT=0, FSLOT_SZ=FSLOT_SZ, FUNNEL_TAB=FUNNEL_TAB, FREC=FREC,
    LOOKUP_REENTRY=LOOKUP_REENTRY, LK_PREV=LK_PREV, KIND=KIND, LIST_GI=LIST_GI, N_COUNT=N_COUNT, N_BAR=N_BAR,
    BAR0LO=BARS[0][0], BAR0HI=BARS[0][1], BAR1LO=BARS[1][0], BAR1HI=BARS[1][1], BWORDS=FSLOT_SZ // 4,
    FNUM=len(FPIX), N_IMG_700=N_IMG_700, DS_N2=DS_N2))
# FSLOT goes after the area (appended, 32-byte aligned, zero): its address only enters as a literal
img += b'\0' * (-len(img) % 32)
FSLOT_APP = B + len(img)
img += bytes(FSLOT_APP_SZ)
FSLOT = OB_SLOT if OPTB else FSLOT_APP           # option B: the font stage's reserve (the stock main bars' pixels)
asm.symbols['FSLOT'] = FSLOT
put32(FREC + 32, FSLOT - IMGDIR_700)            # relative to the stock directory base (the lookup adds it)
# the top bar's images: compressed (img_lz), each button's buffer (32-byte aligned: written back by cache lines)
streams = [img_lz.encode(px_) for _, px_, _ in nav_imgs]
assert all(img_lz.decode(st, len(px_)) == px_ for st, (_, px_, _) in zip(streams, nav_imgs))
placed = {}                                     # identical streams are stored once (the table points at the same one)
for k, st in enumerate(streams):
    if st not in placed:
        img += b'\0' * (-len(img) % 4)
        placed[st] = B + len(img)
        img += st
    put32(NAVCTAB + 4 * k, placed[st])
NAV_LZ = sum(len(st) for st in placed)
for j, name in enumerate(SLOTS):
    img += b'\0' * (-len(img) % 32)
    size = max(W_ * 55 * 2 for (W_, _, _), sl in zip(nav_imgs, NAVSLOT) if sl == j)
    put32(NAVADDR + 4 * j, B + len(img))
    for k, sl in enumerate(NAVSLOT):
        if sl == j:
            put32(NAVDIR + 44 * k + 32, B + len(img) - IMGDIR_700)
    img += bytes((size + 31) & ~31)
asm.symbols.update({k.lower(): v for k, v in list(asm.symbols.items())})   # (@(disp,Rn) operands are lower-cased)
asm.src(src_asm)
code = asm.assemble()
assert len(code) <= 0xd00, len(code)
put_bytes(CODE, code)
L = asm.labels
assert B + len(img) <= RGB_RAM, f"appended data ends at {B + len(img):#x}, inside the RGB scratch RAM"

# ---- the patches
# the top bar: the nav panel's button nodes (and the perform panel's own PERFORM node) to the new layout (their records
# are in the data section's ROM copy), the stock touch regions 0..4 (BROWSE .. PERFORM) to the new art
ROOT_TBL, NREC = rom(u32(0x08dfcaf8)), u16(0x08dfc94e) & 0xff     # (the record count: `mov #n,r0`)
assert u16(0x08dfc94e) >> 8 == 0xe0
moved = {}
for k in range(NREC):
    rec = u32(ROOT_TBL + 4 * k)
    if u32(rom(rec)) != 0x0d:
        continue
    desc = rom(u32(rom(rec) + 16))
    ntab, nn = rom(u32(desc + 0x38)), u32(desc + 0x3c)
    for j in range(nn):
        nd = rom(u32(ntab + 4 * j))
        if u32(nd) != 1:
            continue
        x_, iid = u16(nd + 8), u32(nd + 12)
        for name, (sid, sx) in STOCK_X.items():
            if x_ == sx and (iid == sid or (name == 'PERFORM' and iid == 0x370)):
                ax, aw = NAV_LAYOUT[name]
                put16(nd + 8, ax - 4 - (0 if name in NAV_PAD_RIGHT else ((aw + 7) & ~7) - aw))
                moved.setdefault(name, []).append(hex(nd))
assert sorted(moved) == sorted(STOCK_X) and len(moved['PERFORM']) == 2 and \
    all(len(v) == 1 for n_, v in moved.items() if n_ != 'PERFORM'), f"the top bar's nodes: {moved}"
REGIONS = 0x080d5d38                            # {x, y, w, h, handler} x 0x1d: 0..4 = BROWSE, TAG LIST, INFO, MENU, PERFORM
for k, (name, sx) in enumerate((('BROWSE', 98), ('TAG LIST', 232), ('INFO', 366), ('MENU', 500), ('PERFORM', 642))):
    r = REGIONS + 20 * k
    assert struct.unpack_from('<4I', img, r - B) == (sx, 10, 134, 55), f"touch region {k}"
    if PERFORM_STOCK and name == 'PERFORM':
        continue                                # (its stock region)
    put32(r, NAV_LAYOUT[name][0])
    put32(r + 8, NW if name == 'MENU' else NAV_LAYOUT[name][1])
put32(TOUCH_LIT, L['ft_touch'])
# the browse task's switch: mov.l @(+8),r0; jmp @r0; nop; nop; .long fb_hook (its 6 entry instructions displaced)
struct.pack_into('<HHHHI', img, SWITCH - B, 0xd001, 0x402b, 0x0009, 0x0009, L['fb_hook'])
# the load handler: mov.l @(+4),r0; jmp @r0; nop; .long fl_load (over its kind 0x11 check, which fl_load redoes)
assert LOAD_HOOK % 4 == 2
struct.pack_into('<HHHI', img, LOAD_HOOK - B, 0xd001, 0x402b, 0x0009, L['fl_load'])
put32(KEY_INIT_LIT, L['fk_keyinit'])
put32(REPLY_LIT, L['fr_reply'])
put32(INFO_LIT, L['fu_info'])
put32(PLAY_LIT, L['fu_play'])
for lit_ in TL_LITS:
    put32(lit_, L['fu_tlist'])
put32(scr2 + 8, L['fd_enter2'])
if not CHAINED:
    put_bytes(LOOKUP_FN + 2, bytes.fromhex('01d12b410900'))   # mov.l @(+8),r1; jmp @r1; nop
put32(LOOKUP_FN + 8, L['fi_lookup'])

open(sys.argv[2], 'wb').write(img)
syms = dict(AREA=AREA, AREA_END=AREA_END, cur=cur, VARS=VARS, CODE=CODE, FSLOT=FSLOT, FSLOT_SZ=FSLOT_SZ, FREC=FREC,
            OPTB=OPTB, FY=FY, BH_OUT=BH_OUT, OB_ROWS=OB_ROWS if OPTB else list(range(BH)), FSLOT_APP=FSLOT_APP,
            FSLOT_APP_SZ=FSLOT_APP_SZ,
            FUNNEL_TAB=FUNNEL_TAB, FNUM=len(FPIX), KIND=KIND, KEY_PREV=KEY_PREV, ENTER2_PREV=ENTER2_PREV,
            SCREENS=SCREENS, LK_PREV=LK_PREV, lookup_chained=CHAINED, img_end=B + len(img),
            VARS2=VARS2, EDITVEC=VARS2 + N_EDITVEC, N=dict(FOWN=N_FOWN, EDITVEC=N_EDITVEC, DISCPREV=N_DISCPREV, LAST=N_LAST),
            NAVDIR=NAVDIR, NAVCTAB=NAVCTAB, NAVADDR=NAVADDR, NAV_IMAGES=len(nav_imgs), NAV_LZ=NAV_LZ, TOUCH_PREV=TOUCH_PREV,
            NAV_LAYOUT=NAV_LAYOUT, FKEY=[FKEY_X, FKEY_Y, FKEY_W, FKEY_H],
            N2_REC=ln[0], N2_XS=list(N2_XS_MK2), FX=FX,
            REPLY_PREV=REPLY_PREV, INFO_PREV=INFO_PREV, PLAY_PREV=PLAY_PREV,
            TL_PREV=TL_PREV, TL_LITS=sorted(TL_LITS), TL_INFO_LIT=TL_INFO_LIT,
            V=dict(ON=V_ON, ARM=V_ARM, SRC=V_SRC, COUNT=V_COUNT, GEN=V_GEN, SHOWN=V_SHOWN, SHOWN_N=V_SHOWN_N, FUNNEL=V_FUNNEL,
                   LASTF=V_LASTF, FIRED=V_FIRED, EMPTY=V_EMPTY, TXT=V_TXT, N2VIS=V_N2VIS,
                   A0=V_A0, A1=V_A1, A2=V_A2, A3=V_A3, CONN=V_CONN, SLOT=V_SLOT),
            **{k: v for k, v in L.items() if not k.startswith('L_')})
json.dump(syms, open(sys.argv[2] + '.syms.json', 'w'), indent=0)
print(f"filter core: browse hook {L['fb_hook']:#x}, FILTER key {L['fk_filter']:#x} (touch {L['ft_touch']:#x}, "
      f"browse replies {L['fr_reply']:#x}, "
      f"{len(nav_imgs)} top bar images, {NAV_LZ} B), header {L['fd_header']:#x}, "
      f"lookup {L['fi_lookup']:#x} ({CHAINED or 'stock'}); code {len(code)} B at {CODE:#x}, funnel bar {FSLOT:#x}"
      f"{' (option B: 688 x 30, the font stage reserve)' if OPTB else ''}; "
      f"image end {B + len(img):#x}")
print("sha256", hashlib.sha256(img).hexdigest())
