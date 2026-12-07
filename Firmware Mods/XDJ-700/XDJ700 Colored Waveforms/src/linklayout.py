"""linklayout.py: the one layout of the LINK colour tag list, shared by build_rgb.py (findtag),
build_overview.py (wf_retrig), build_link.py (the fetch) and their verifiers.

LINK_SEPMSG (environment, default 1; check_env RESEARCH): 1 = the colour tags come as the XDJ-1000MK2 fetches them, in
separate waveform-task messages: the detail's colour (PWV5, or PWV7 for a 3Band source) through its own 0x433
message before the stock blue detail 0x42f, the overview's (PWV4, + PWV6 for a 3Band source) inside the deck's 0x4b3
blue-preview request, like the MK2's FUN_092cc320 / FUN_092cb89e.  0 = the one-list layout (all four tags fetched inside
the 0x3ff cue request's 0x2b04 wrapper).

MYLIST (one 0x88-byte block in free RAM) holds two GROUPS, each with its own owner (the whole track key: rekordbox id +
key word 0 {source player, slot, track type, 0}), state and mode, filled by one message each:
  D group (detail, the 0x433 message, h433 in build_link.py): entries PWV7 (+0x04) and PWV5 (+0x24)
      D_STATE  +0x00   0 = claimed (this track's fetch running: pending), 4 = published.  It is the one-list layout's count
                       word ({count, 4 entries} with count 0 = fetching / 4 = published), so every renderer
                       test that sets MYLIST up that way still describes a D group
      D_OWNER  +0x48   +0 id, +4 key word 0 (= MYOWNER of the one-list layout)
      D_MODE   +0x50   3 (RGB: PWV5) / 4 (3Band: PWV7, PWV5 only when PWV7 failed)
  O group (overview, the deck's 0x4b3 message, ov_rel in build_link.py): entries PWV6 (+0x14) and PWV4 (+0x34)
      O_STATE  +0x54   0 = claimed, 4 = published (the same values as D_STATE)
      O_OWNER  +0x58   +0 id, +4 key word 0
      O_MODE   +0x60   1 (PWV4) / 4 (PWV4 + PWV6, a 3Band source)
  MYGEN        +0x44   bumped at every claim and every publish (the renderers retake a colourless decision when it moves)
  the colour-change retrigger (wf_retrig in build_overview.py, the MK2's 0x094f7a4c / 0x094ffc8c):
      DDEC     +0x68   the key the waveform task last decided its detail colour for (cc_wrap): +0 id, +4 word 0
      DREQ     +0x70   +0 id, +4 word 0, +8 mode: the detail retrigger fired for (key, mode 3 / 4); | SETTLED (0x100) once
                       the waveform task decided it without a fetch (held, cancelled, not a colour mode, post failed, DISC);
                       0 = none.  findtag answers "pending" for the fired mode's missing tag only while it is not settled
                       | RETRY (0x200): this change event's one automatic retry was fired (the
                       watcher, after an empty published result); a cancel writes mode | SETTLED | RETRY (no retry)
      OREQ     +0x7c   +0 id, +4 word 0, +8 1 = the overview retrigger fired for this key (debounce only);
                       4 = the retry of a 3Band O group published without PWV6 was fired
Entries: {file offset 0, tag, size, pointer}, 16 bytes each, as the stock ctx+0x13b8 list.  Fixed tag slots (no tag
moves when another is missing): PWV5 at RGBBUF, PWV4 at RGBBUF + PWV5_CAP, PWV7 at BUF2EX, PWV6 at BUF2EX + PWV7_CAP.

LINK_C1 (environment, default 1; LINK_SEPMSG=1 builds only, like LINK_ANLZFIX):
the 3Band detail tag PWV7 shares the PWV5 slot RGBBUF (cap CAP5 0xbc000 = 28.5 min of 3-band; its own slot has 0x5c000 = 13.96 min)
instead of its own slot BUF2EX 0x095a0000..0x095fc000; PWV6 stays in its slot (PWV6_SLOT 0x095fc000 = BUF2EX + 0x5c000)
and the renderer's private PWV7 copy (build_rgb.py BUF7 0x09540000) gets the freed RAM: ROOM7 = PWV6_SLOT - BUF7 =
0xbc000 (0x60000 up to BUF2EX without LINK_C1).  No new RAM.  Sharing is safe only with LINK_SEPMSG=1: the D group (h433) fetches
ONE detail tag per claim -- mode 3 PWV5, mode 4 PWV7 and PWV5 only when PWV7 failed, every fail check before the copy --
and its claim zeroes both entries first (a stale entry of the other tag over the slot's bytes also fails tagok's fourcc
check); with LINK_SEPMSG=0 every load fetches PWV5 AND PWV7 and they would overwrite each other (layout() refuses it).
LINK_C1=0: PWV7 in its own slot BUF2EX.
"""
import os, struct

MYLIST = 0x094ff000
MYLIST_LEN = 0x88
D_STATE = MYLIST + 0x00
E_PWV7, E_PWV6, E_PWV5, E_PWV4 = MYLIST + 0x04, MYLIST + 0x14, MYLIST + 0x24, MYLIST + 0x34
MYGEN = MYLIST + 0x44
D_OWNER = MYLIST + 0x48
D_MODE = MYLIST + 0x50
O_STATE = MYLIST + 0x54
O_OWNER = MYLIST + 0x58
O_MODE = MYLIST + 0x60
DDEC = MYLIST + 0x68
DREQ = MYLIST + 0x70
OREQ = MYLIST + 0x7c
SETTLED = 0x100
RETRY = 0x200                        # DREQ word +8: the change event's one automatic retry fired
PUBLISHED = 4
assert OREQ + 12 == MYLIST + MYLIST_LEN and MYLIST + MYLIST_LEN <= MYLIST + 0x100   # (build_2ex.py's dead page: +0x100)

LE = lambda s: struct.unpack('<I', s.encode())[0]
PWV7, PWV6, PWV5, PWV4 = LE('PWV7'), LE('PWV6'), LE('PWV5'), LE('PWV4')
CAP5, CAP4, CAP7, CAP6 = 0xbc000, 0x4000, 0x5c000, 0x4000   # CAP7 = the LINK_C1=0 PWV7 slot's (layout() gives the build's)
BUF2EX = 0x095a0000                  # the LINK_C1=0 PWV7 slot (+ PWV6 behind it)
PWV6_SLOT = BUF2EX + CAP7            # 0x095fc000: PWV6 in both layouts
BSS = 0x09600000
TAG_MAX = 0x00100000                 # build_rgb.py's refresh rejects a tag of this many bytes present (no tag)
                                     # (a LINK_C2 build sets 0x200000, see the LINK_C2 block at the end)
assert PWV6_SLOT + CAP6 <= BSS and max(CAP5, CAP7) < TAG_MAX

# the stock places the retrigger and the messages use (asserted by the builders)
WF_REQ = 0x0c0ce408                  # the waveform request: +0 key word 0, +4 rekordbox id
DECK_KEY = 0x0a8be60c                # the deck's track key: +0 key word 0, +4 rekordbox id
TRKCOLP = 0x080fc008                 # build_rgb.py: -> the deck track's colour byte (latch: own DEVSET_COLOR / LINK TRKCOL)
WF_FLG = 0x0a8bcdc0                  # -> the waveform task's event flag (FUN_08d8dc90 waits on it at 0x08d8dcda)
KEY_DET = 0x0ba2bc64                 # the 0x1000 (detail load) request's key (read at 0x08d8ed10)
KEY_OV = 0x0ba2bc5c                  # the flag-1 (overview) request's key (read at 0x08d8dd2e)
F_LOCK, F_UNLOCK, F_SETFLG = 0x08cfc160, 0x08cfc186, 0x08e009ac
WF_RETRIG = 0x080fdf00               # wf_retrig's fixed address (build_overview.py writes it, build_link.py calls it)
WF_RETRIG_END = 0x080fe000
LNK2 = 0x324b4e4c                    # 'LNK2': build_link.py's low cave header word in a LINK_SEPMSG=1 build
LCAVE = 0x080fe200                   # build_link.py's low cave: +0 LNK2, +4 srccol, +8 the watcher wf_body (WF_PTR)
SRCCOL_PTR, WF_PTR = LCAVE + 4, LCAVE + 8


def sepmsg():
    """the LINK_SEPMSG knob (default 1)"""
    v = os.environ.get('LINK_SEPMSG', '1')
    assert v in ('0', '1'), "LINK_SEPMSG must be 0 or 1"
    return v == '1'


def c1():
    """the LINK_C1 knob (default 1) as it applies: LINK_SEPMSG=1 builds only (LINK_SEPMSG=0 keeps the one-list layout)"""
    v = os.environ.get('LINK_C1', '1')
    assert v in ('0', '1'), "LINK_C1 must be 0 or 1"
    return v == '1' and sepmsg()


def layout(shared, sep, rgbbuf):
    """the LINK tag slots: {tag: (slot, cap)} + 'ROOM7_TOP' (the end of build_rgb.py's private PWV7 copy room) + 'C1'.
    shared = LINK_C1 (PWV7 in the PWV5 slot RGBBUF), sep = LINK_SEPMSG."""
    assert sep or not shared, "LINK_C1: PWV7 shares the PWV5 slot only with LINK_SEPMSG=1 (one detail tag per D claim)"
    if shared:
        L = {PWV5: (rgbbuf, CAP5), PWV4: (rgbbuf + CAP5, CAP4), PWV7: (rgbbuf, CAP5), PWV6: (PWV6_SLOT, CAP6)}
        top = PWV6_SLOT
    else:
        L = {PWV5: (rgbbuf, CAP5), PWV4: (rgbbuf + CAP5, CAP4), PWV7: (BUF2EX, CAP7), PWV6: (BUF2EX + CAP7, CAP6)}
        top = BUF2EX
    # PWV7 never reaches the PWV4 slot, PWV6 ends below BSS, every cap under the refresh's TAG_MAX
    assert L[PWV7][0] + L[PWV7][1] <= L[PWV4][0] or L[PWV7][0] >= L[PWV4][0] + CAP4
    assert L[PWV6][0] + CAP6 <= BSS and all(c < TAG_MAX for _, c in L.values())
    L.update(ROOM7_TOP=top, C1=bool(shared))
    return L


def image_c1(img, base=0x08000000):
    """a built LINK_SEPMSG=1 image's layout, from its fetch job for PWV7 {PWV7, '2EX', cap, E_PWV7, 3}: True = LINK_C1
    (cap CAP5), False = cap CAP7; None = no such job (no LINK stage).  Exactly one job record may exist."""
    hits = []
    for cap in (CAP5, CAP7):
        pat = struct.pack('<IIIII', PWV7, 0x00584532, cap, E_PWV7, 3)
        i = img.find(pat)
        while i >= 0:
            if i % 4 == 0:
                hits.append(cap)
            i = img.find(pat, i + 1)
    assert len(hits) <= 1, f"{len(hits)} PWV7 fetch jobs in the image"
    return None if not hits else hits[0] == CAP5


def image_sepmsg(img, base=0x08000000):
    """a built image's layout: True when build_link.py's low cave carries the LINK_SEPMSG=1 header"""
    o = 0x080fe200 - base
    return len(img) >= o + 4 and struct.unpack_from('<I', img, o)[0] == LNK2


def mirror_o_group(cpu_cls):
    """For the renderer tests written for the one-list layout (count + MYOWNER): every poke of the one-list count word / owner
    words also sets the O group (state / owner), so an old scenario 'MYLIST of track K, count C' is played as both groups
    of track K in state C -- what the player holds once the deck's 0x4b3 and 0x433 for K have both claimed (C = 0) or
    published (C = 4).  Pokes only (the interpreter's own stores are untouched)."""
    orig = cpu_cls.poke32
    if getattr(orig, '_t49b', False):
        return
    pairs = {D_STATE & 0x1fffffff: O_STATE, D_OWNER & 0x1fffffff: O_OWNER, (D_OWNER + 4) & 0x1fffffff: O_OWNER + 4}

    def poke32(self, a, v):
        orig(self, a, v)
        m = pairs.get(a & 0x1fffffff)
        if m is not None:
            orig(self, m, v)
    poke32._t49b = True
    cpu_cls.poke32 = poke32


# ==================================================================================================== LINK_C2
# LINK_C2 (environment, default 1; only with LINK_C1 = 1, i.e. LINK_SEPMSG=1 builds; check_env RESEARCH in a later
# Combined step): "C2-lite", colour detail waveforms up to the stock 60:00 stop (RGB 42.8 -> 60 min, 3Band 28.5 -> 60 min).
# ONE block of C2_BLOCK bytes from the edbmalloc pool, taken once at boot by build_link.py's c2_init (the pool word
# 0x08cb8970 of the boot init sequence: the stock pool creation 0x08c5298a, then c2_init's allocation = the first one in the
# fresh 24 MB pool, at its bottom).  c2_init then rewrites the 10 data literals the fetch and the renderers already load
# (C2_PATCH: the slot of the one detail tag per D claim, its two caps, the two private copies and their rooms, and the
# two renderer literals of the copies); the code bytes stay the C1 ones.  All-or-nothing: the pool creation failing, no
# 'INIT', ANY patch word not holding its C1 value, or no (aligned) block -> nothing is written and the player runs the
# image as built (C1, the LINK_C1 layout).  PWV4 / PWV6 stay in their fixed slots (independent of length).
# The block: S = the shared detail slot (PWV5 with cap CAP5_C2, or PWV7 with cap CAP7_C2; C1's one-tag-per-claim sharing),
# R5 = build_rgb.py's private PWV5 copy (room ROOM5_C2), R7 = its private PWV7 copy (room ROOM7_C2).
# At 60:00 (539,999 columns): PWV5 = 24 + 2 x 540,000 = 1,080,024 <= 0x108000; PWV7 = 24 + 3 x 540,000 = 1,620,024 <= 0x18c000.
# TAG_MAX (tagok's "no tag" size) is 0x200000 in a LINK_C2 build (safe in both states: every copy is bounded by the caps /
# rooms of the state the player runs in); LINK_C2=0 builds the LINK_C1 image (TAG_MAX 0x100000).
# The state word C2_STATE (MYLIST's free tail 0x094ff088..0x094ff100): +0 C2_OK, or C1_REASON | reason (0 = not finished,
# 1 = the pool creation failed, 2 = no 'INIT', 3 = a patch word is not the image's, 4 = no block, 5 = an unaligned block),
# +4 the block (0 in C1), +8 the pool's low-water mark (LINK_C2_READOUT test builds only), +0xc the tag guard's hits.
# The tag guard (LINK_C2, build_link.py tg_guard): the stock dbserver's tag read FUN_08d02e18 memsets its first tag copy
# without a NULL check (0x08d0320c..0x08d0322c: edbmalloc(size + 4) -> memset(ptr, 0, size)); on a dry pool that writes
# from address 0 (a fatal exception = a freeze).  The memset literal 0x08d033d8 (users 0x08d03210 = that path, 0x08d03278
# = the checked realloc path) -> tg_guard: a NULL destination on the unchecked path returns into the function's own error
# exit 0x08d0337e (r12 = -1: the outputs zeroed, nothing freed, the request answered without the tag -> blue).  The
# XDJ-1000MK2's twin FUN_0944d11c (0x0944dbf0..) has the same unchecked memset.
# LINK_C2_READOUT (environment, default 0; a TEST build only, never shipped): UTILITY > VERSION No. shows
# "C2- F<free KB> L<low-water KB> M<largest free block KB>" (or "C1<reason> ...") instead of the version; the low-water
# mark is sampled after every pool allocation (edbmalloc's MM_alloc pool word 0x08c52ab8).
CAP5_C2, CAP7_C2 = 0x108000, 0x18c000
SLOT_C2, ROOM5_C2, ROOM7_C2 = 0x18c000, 0x108000, 0x18c000
C2_S, C2_R5, C2_R7 = 0, SLOT_C2, SLOT_C2 + ROOM5_C2
C2_BLOCK = C2_R7 + ROOM7_C2                       # 0x420000 = 4.13 MiB (the pool's allocation header is outside)
TAG_MAX_C1, TAG_MAX_C2 = 0x00100000, 0x00200000
COLS_60 = 540000                                  # the stock 60:00 stop (0x08d8ee5e mov #60): 539,999 columns + 1
C2_STATE = MYLIST + 0x88                          # +0 state, +4 block, +8 low-water, +0xc guard hits; +0x10 readout text (32)
C2_STATE_END = C2_STATE + 0x30
C2_OK = 0x4b4f3243                                # 'C2OK'
C1_REASON = 0x31430000                            # 'C1' in the top bytes (LE "\0\0C1"), the reason in the low byte
EDB_POOL, EDB_CREATE, EDB_CREATE_POOL, EDB_CREATE_LOAD = 0x0a4fbae4, 0x08c5298a, 0x08cb8970, 0x08cb87d2
EDB_SEM = 0x20        # pool + 0x20 = the pool's semaphore id (made by the creation); MM_alloc / MM_free wait on it when it is
                      # not 0.  c2_init runs in the boot init sequence BEFORE the kernel starts: a semaphore wait there stops
                      # the boot (black screen, main's idle loop) -> c2_init holds it at 0 across its calls
EDB_MALLOC, EDB_FREE_THUNK, EDB_MM_ALLOC, EDB_MM_POOL, EDB_MM_LOAD = 0x08c5289c, 0x08c54d72, 0x08ceeca2, 0x08c52ab8, 0x08c528b6
INIT_WORD = 0x494e4954                            # 'INIT' at pool +0x18
TG_MEMSET_POOL, TG_MEMSET, TG_USERS, TG_PR1, TG_ERR = 0x08d033d8, 0x08e1d954, (0x08d03210, 0x08d03278), 0x08d03230, 0x08d0337e
assert C2_STATE_END <= MYLIST + 0x100 and C2_STATE >= MYLIST + MYLIST_LEN
assert max(CAP5_C2, CAP7_C2) <= SLOT_C2 and ROOM5_C2 >= CAP5_C2 and ROOM7_C2 >= CAP7_C2
assert max(CAP5_C2, CAP7_C2, ROOM5_C2, ROOM7_C2) < TAG_MAX_C2 and 24 + 3 * COLS_60 <= CAP7_C2 and 24 + 2 * COLS_60 <= CAP5_C2
assert C2_S + SLOT_C2 <= C2_R5 and C2_R5 + ROOM5_C2 <= C2_R7 and C2_BLOCK == 0x420000 and C2_BLOCK % 16 == 0


def c2():
    """the LINK_C2 knob (default 1) as it applies: LINK_C1 builds only (LINK_C2=1 with LINK_C1=0 is refused)"""
    v = os.environ.get('LINK_C2', '1')
    assert v in ('0', '1'), "LINK_C2 must be 0 or 1"
    if v == '1' and not c1():
        assert os.environ.get('LINK_C2') is None, "LINK_C2=1 needs LINK_C1=1 and LINK_SEPMSG=1 (C2 keeps C1's slot sharing)"
        return False                               # (the default with LINK_C1=0 / LINK_SEPMSG=0: no C2)
    return v == '1'


def readout():
    """the LINK_C2_READOUT test knob (default 0); only in a LINK_C2 build"""
    v = os.environ.get('LINK_C2_READOUT', '0')
    assert v in ('0', '1'), "LINK_C2_READOUT must be 0 or 1"
    assert v == '0' or c2(), "LINK_C2_READOUT needs LINK_C2=1"
    return v == '1'


TAG_MAX = TAG_MAX_C2 if c2() else TAG_MAX_C1


# the patch table: (name, kind, C2 value); kind 'abs' = the value, 'blk' = block + offset, 'chk' = verified only (the C1
# value is checked, never written).  build_link.py resolves each name to its address and C1 value in the image.
C2_PATCH = [('P_buf5', 'blk', C2_S), ('P_buf7', 'blk', C2_S), ('J5_cap', 'abs', CAP5_C2), ('J7_cap', 'abs', CAP7_C2),
            ('desc5_buf', 'blk', C2_R5), ('desc5_room', 'abs', ROOM5_C2), ('desc7_buf', 'blk', C2_R7),
            ('desc7_room', 'abs', ROOM7_C2), ('rgb_buf5', 'blk', C2_R5), ('band3_buf7', 'blk', C2_R7),
            ('O_buf4', 'chk', None), ('O_buf6', 'chk', None), ('K_max', 'chk', None)]
C2_KIND = {'chk': 0, 'abs': 1, 'blk': 2}
TEST_BLOCK = 0x0e100000                           # the verifiers' C2 block (--c2): clear of every RAM address they use


def c2_table(img, base=0x08000000):
    """a built image's c2_init patch table, or None: [(addr, c1 value, c2 value, kind)].  Found through its 'C2TB' marker
    word (the table follows it, then the end marker 'C2TE')"""
    o = img.find(struct.pack('<I', 0x42543243))
    while o >= 0 and o % 4:
        o = img.find(struct.pack('<I', 0x42543243), o + 1)
    if o < 0:
        return None
    n = struct.unpack_from('<I', img, o + 4)[0]
    tab = [struct.unpack_from('<4I', img, o + 8 + 16 * i) for i in range(n)]
    assert struct.unpack_from('<I', img, o + 8 + 16 * n)[0] == 0x45543243, "c2 table end marker"
    return tab, base + o + 8


def c2_state_image(img, block=0x0d000000, base=0x08000000):
    """the image as the player holds it after a successful c2_init: every 'abs' / 'blk' word of the table rewritten (a pure
    model of c2_init's writes; verify_c2init.py checks c2_init itself writes exactly this).  None for an image without C2."""
    t = c2_table(img, base)
    if t is None:
        return None
    out = bytearray(img)
    for a, v1, v2, k in t[0]:
        assert struct.unpack_from('<I', out, a - base)[0] == v1
        if k:
            struct.pack_into('<I', out, a - base, (v2 + block) & 0xffffffff if k == 2 else v2)
    return bytes(out)


def image_c2(img, base=0x08000000):
    """True when the image carries c2_init (a LINK_C2 build: its table); the image itself is in the C1 state"""
    return c2_table(img, base) is not None


def layout_c2(rgbbuf, block):
    """the C2 state's LINK tag slots (after c2_init): PWV5 / PWV7 in the block's shared slot S with the C2 caps, PWV4 / PWV6
    in their fixed slots; 'RGBBUF_C1' = the C1 slot (no LINK write in the C2 state)"""
    L = {PWV5: (block + C2_S, CAP5_C2), PWV7: (block + C2_S, CAP7_C2), PWV4: (rgbbuf + CAP5, CAP4), PWV6: (PWV6_SLOT, CAP6)}
    L.update(ROOM7_TOP=PWV6_SLOT, C1=True, C2=True, RGBBUF_C1=rgbbuf, BLOCK=block)
    return L
