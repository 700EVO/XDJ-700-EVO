"""Stage 6: colour waveforms over Pro DJ Link / rekordbox link.

Over LINK the 700 fetches only MONO waveforms from the source player's dbserver, so
the colour renderers find no colour tags and fall back to blue.  This stage adds the
COLOUR fetch, the way the XDJ-1000MK2 does it with its native tag-fetch routine
(FUN_0929626c; Ruby calls the same routine with PWV7/2EX for 3-band): one dbserver
request 0x2c04 (tag, ext) per tag, answered with 0x4f02 = the ANLZ tag.  For a USB track
the 700 asks its own dbserver the same way, so one fetch serves LINK and own-USB tracks.

LINK_SEPMSG=1 (default, see linklayout.py and the block "the colour as the XDJ-1000MK2 fetches it" below): the tags come
in separate waveform-task messages, as on the MK2: the detail colour (PWV5, or PWV7 for a 3Band source) in the waveform
task's own 0x433 message before the stock blue detail, the overview colour (PWV4, + PWV6 for a 3Band source) inside the
deck's 0x4b3 blue-preview request.  A WAVEFORM COLOR change on the loaded track asks again (the watcher wf_body).  The
cue request 0x3ff and the 0x2b04 wrapper are stock.

LINK_SEPMSG=0 (the one-list layout): the entry of the 700's 0x2b04 request wrapper is hooked instead (FUN_08b75a30;
r4=ctx, r5=rekordbox id, r6/r7 kept for the caller).  It runs exactly once per track load -- for a LINK track and for
a USB track -- and also when a track is loaded again: the 700 keeps a per-track cache of the mono waveform and then skips
dbcl_GetParWaveData (0x2904) entirely, so a hook there would miss every reload and leave the previous track's tags in
MYLIST.  0x2b04 comes before 0x2904 on a first load, so the colour tags are also there sooner.  Before the stock 0x2b04
request runs the cave:
  * clears MYLIST, so no colour mode ever sees the previous track's tags, and writes the track key it
    fetches for into MYOWNER (+0 the rekordbox id r5, +4 key word 0 = the caller's sp+0, see the hook): the renderers
    read MYLIST only for the request with that key (build_rgb.py findtag), so a load whose fetch never ran (the wrapper
    skipped by FUN_08b79aec) cannot lend it the previous load's tags -- not even the same id from another source;
    then bumps MYGEN (a renderer that settled on its fallback while MYLIST was another track's looks again: pending)
  * fetches PWV5 (RGB detail) + PWV4 (RGB overview), ext EXT -> RGBBUF, then PWV7
    (3-band detail) + PWV6 (3-band overview), ext 2EX -> BUF2EX -- on every load,
    whatever the colour mode, so changing WAVEFORM COLOR (also possible without a
    stick, see build_toggle.py) takes effect at once on the loaded track.  Each tag on
    its own (a failed PWV5 does not skip the rest), each checked with the XDJ-1000MK2's own tag checks;
    only a failed F_ALLOC / F_SEND (the link, not the tag) ends the fetch.
  * the stock wrapper's own bail checks (no context, ctx+8, id 0, no output pointer, no
    connection, link not ready) publish an all-zero MYLIST (not count 0 for
    good, which would leave a LINK overview black until the next load)
  * publishes MYLIST = {4, PWV7, PWV6, PWV5, PWV4} (an entry stays zero when its tag
    did not come back: the renderers then settle on their fallback instead of
    waiting), the same format as the stock ctx+0x13b8 list, and bumps MYGEN.
The renderer that draws a request may decide before the tags for that track are here
(a cached reload makes its request visible at once): every decision that found no
colour remembers MYGEN and is taken again once MYGEN has moved on (build_rgb.py,
build_overview.py); the tags themselves are matched to the track by MYOWNER (not by their entry count).
The cave never reads the colour byte (the renderers do).
This stage is the only one that fills MYLIST (the .2EX self-loader of build_2ex.py is dead
code); every renderer (RGB and 3-band, detail, PERFORM and overview) finds
its tags through findtag (build_rgb.py), which looks in MYLIST first (the 3-band ones too).

Request mechanics, from the disassembly of dbcl_GetParWaveData (0x08b775f4..0x08b776b6):
  ready  F_READY(conn)                           -> nonzero if the link is up
  alloc  obj = F_ALLOC(0x48)                     (F_WAIT frees obj)
  build  F_BUILD(ctx, obj, 0x2c04, menu=1, [sp]=0)  (return value unused: the stock
         code saves obj in that jsr's delay slot)
  args   obj+0x18 = id, obj+0x1c = tag, obj+0x20 = ext  (serializer emits 4 args)
  send   F_SEND(conn, obj)                        -> 0 on ok
  wait   F_WAIT(obj, 0x4f02, &scratch, &len, [sp]=&buf)  buf is a heap block -> FREE
FPSCR (PR/SZ) is cleared before every call, as the firmware does around each jsr.
F_WAIT's two outputs are told apart at run time (the buffer is the one that is a RAM
address) and the tag is found in the reply by its fourcc + a small big-endian header
length, then byte-copied (it is not 4-byte aligned in the reply).
The other output -- the reply's byte length (F_WAIT writes msg+0x1c
through r7's pointer and the buffer msg+0x20 through the stack one; the NXS2's PWV7 reply:
length 0x2ba5a = a 4-byte prefix + the tag) -- is kept and bounds the whole parse: the scan
looks only at offsets whose 12-byte tag head {fourcc, header length, tag length} lies inside
the length (and below 256), the copy is min(tag length, cap), and a reply under 12 bytes, a
head past the length, a reply that does not hold the whole tag (length - offset < tag length)
or a tag shorter than its own 12-byte head is a failed fetch (its MYLIST entry stays zero).
Once there is a reply it is freed on every exit, as the MK2 does.  Ruby's MK2 3-band cave
(0x0811a1f8..0x0811a34c) likewise drops a reply whose
length word in front of the tag is under 24 or under the tag length, and frees it on every
exit.  A truncated tag is not published in part: the RGB overview takes only a whole PWV4 (it
would stay black, retrying every frame) and o3 reads the PWV6 header without a size check.

LINK TRACK SETTINGS (same cave, behind the fetch; see the block above the second a.src): the XDJ-1000MK2's
per-source DEVSETTING sync (trampoline at 0x08da1ce0) and a load latch (trampoline at 0x08d8ed4a, the waveform task's
load path right after its descriptor check): a track
loaded over LINK is drawn with its SOURCE media's WAVEFORM COLOR (TRKCOLP -> TRKCOL) and PLAYHEAD POSITION (TRKPHO),
an own track with this player's own values.  Writes <out app>.syms.json (TRK block, hooks, labels).
Test: verify_linkset.py.

LINK_ANLZFIX=1 (default, LINK_SEPMSG=1 builds): the stock dbserver's ANLZ tag cache answers a
0x2c04 .2EX request (PWV6 / PWV7) empty after any EXT / DAT load of the same track (the own-USB 3Band overview after PWV7;
LINK clients of this player alike) and leaks the tag buffers its copy back drops: ac_hit / ac_merge in the far page,
behind two pool words of FUN_08d02738 (the ANLZ cache block above `syms`).  Test: verify_anlzfix.py (verify_link.py runs it).

usage: build_link.py <in app (after stage 5)> <out app>
  env LINK_ANLZFIX=0     leave the stock dbserver's ANLZ tag cache as it is
  env XDJ_LINK_FORCE4=1  force the colour byte to 3Band (test shim)
  env XDJ_LINK_LABELS=1  print the cave labels (for emulator probes)
"""
import sys, struct, hashlib, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm
import linklayout as LL
SEPMSG = LL.sepmsg()      # LINK_SEPMSG: see the LINK_SEPMSG block below and linklayout.py

B = 0x08000000
img = bytearray(open(sys.argv[1], 'rb').read())
def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]

# the 0x2b04 request wrapper's entry: the 6 pushes (r9..r14) we displace for the trampoline
HOOK, RESUME = 0x08b75a30, 0x08b75a3c
PROLOGUE = [(0x08b75a30, 0x2f96), (0x08b75a32, 0x2fa6), (0x08b75a34, 0x2fb6),
            (0x08b75a36, 0x2fc6), (0x08b75a38, 0x2fd6), (0x08b75a3a, 0x2fe6)]
assert u16(RESUME) == 0x4f22, "0x2b04 wrapper changed (sts.l pr,@-r15 expected after the pushes)"
CAVE = 0x080fe200       # free flash (0x080fe200..0x080fff00 is 0xff after stage 5)
CAVE_END = CAVE + 0x700 # the LINK stage's reserve: the Combined build's Beat Jump arrows (stage 3c) sit from 0x080fe900

# firmware fetch primitives, read from dbcl_GetParWaveData's literal pool
F_READY = u32(0x08b77828)
F_ALLOC = u32(0x08b77830)
F_BUILD = u32(0x08b77834)
F_SEND  = u32(0x08b77838)
F_WAIT  = u32(0x08b7783c)
# the hooked wrapper drives the same connection with the same primitives (its own literal pool)
assert (u32(0x08b75bf4), u32(0x08b75bfc), u32(0x08b75c00), u32(0x08b75c04)) == (F_READY, F_ALLOC, F_BUILD, F_SEND)
F_FREE  = 0x08c54d72    # heap free thunk (-> 0x08c52942); the stock caller frees F_WAIT's buffer with it
assert u32(0x08c54d84) == 0x08c52942 and u16(0x08c54d72) == 0xd204, "free thunk changed"
FINDTAG = int(os.environ.get('RGB_BAND3', '0x080f8000'), 0) + 0x1f00   # build_rgb.py's shared lookup must be present
                        # (the RGB renderers reach MYLIST through it; RGB_BAND3 moves it, see build_rgb.py)
assert u16(FINDTAG) == 0xe2ff, "findtag missing: build stages 1-5 with the current sources"

COLB    = 0x0a8be93a    # device waveform-colour byte (3 = RGB, 4 = 3Band)
MYLIST  = 0x094ff000    # {count, 4 x 16-byte entries {fileoff, tag, size, ptr}} (stock ctx+0x13b8 format)
MYGEN   = MYLIST + 0x44 # bumped on every publish; the renderers retake a colourless decision when it moves
MYOWNER = MYLIST + 0x48 # the track key MYLIST is (being) fetched for: +0 the rekordbox id, +4 key word 0
                        # (build_rgb.py findtag reads MYLIST only for the request with that key; MYLIST+0x4c is free RAM:
                        # build_2ex.py's dead page starts at +0x100)
BUF2EX  = 0x095a0000    # 3-band tags (PWV7 + PWV6 of one track at a time, 0x60000), at the
                        # top of RAM below BSS, behind the PWV7 copy (BUF7 0x09540000 + the LINK cap 0x5c000 <= 0x0959c000) and clear
                        # of the RGB PWV5 copy's room (a PWV5 over ~18 min would overwrite the tags there)
RGBBUF  = 0x09200000    # RGB tags (unused RAM between the image end 0x091bd788 and the overview scratch 0x09400000)
RGBBUF  = int(os.environ.get('RGB_RGBBUF', hex(RGBBUF)), 0)   # RGB_RGBBUF: above a longer image (the combined build)
assert RGBBUF >= 0x08000000 + len(img), "RGBBUF overlaps the image"
SCR     = 0x094fe000    # cave locals (offsets below)
SCR2    = 0x094fe040    # saved r8..r13
RAMLO   = 0x08000000    # a buffer pointer is >= this; a length is far below it
LE = lambda s: struct.unpack('<I', s.encode())[0]
PWV7, PWV6, PWV5, PWV4 = LE('PWV7'), LE('PWV6'), LE('PWV5'), LE('PWV4')
EXT2, EXT = 0x00584532, 0x00545845   # "2EX" / "EXT" as numbers (serialized big-endian: 00 58 45 32 / 00 54 58 45)
# jobs: {tag, ext, cap, MYLIST entry address, entry bytes}; caps keep each pair inside its buffer; the entry bytes are what
# the renderers read (checked on the fetched tag's head with the MK2's tag checks, see fetchtag)
JOBS = dict(J7=(PWV7, EXT2, 0x5c000, MYLIST + 4, 3), J6=(PWV6, EXT2, 0x4000, MYLIST + 20, 3),
            J5=(PWV5, EXT, 0xbc000, MYLIST + 36, 2), J4=(PWV4, EXT, 0x4000, MYLIST + 52, 6))
assert RGBBUF + 0xbc000 + 0x4000 <= 0x09400000 and BUF2EX + 0x5c000 + 0x4000 <= 0x09600000   # (BSS)
# (LINK_C1; linklayout.py) the LINK_SEPMSG=1 tag slots: with LINK_C1 the
# 3Band detail tag PWV7 shares the PWV5 slot RGBBUF (cap 0xbc000, 28.5 min) and the PWV7 slot BUF2EX..0x095fc000 goes to
# build_rgb.py's private PWV7 copy (ROOM7); PWV6 stays at 0x095fc000.  LINK_C1=0 / LINK_SEPMSG=0: the slots above (JOBS).
C1 = LL.c1()
LAY = LL.layout(C1, SEPMSG, RGBBUF)
assert BUF2EX == LL.BUF2EX and LAY[PWV6] == (BUF2EX + 0x5c000, 0x4000) and LAY[PWV5] == (RGBBUF, 0xbc000)
assert C1 or LAY[PWV7] == (BUF2EX, 0x5c000)
assert not (LAY[PWV7][0] == RGBBUF and not SEPMSG), "PWV7 in the PWV5 slot needs LINK_SEPMSG=1 (one detail tag per D claim)"
# the renderer's private PWV7 copy (build_rgb.py's band7_refresh descriptor {CC7, 'PWV7', BUF7, ROOM7, 3} in this input):
# it must end below the PWV7 slot (LINK_C1=0) / the PWV6 slot (LINK_C1), and hold every PWV7 this stage fetches -- s04
# and s09 built with different LINK_C1 fail here (a room over the PWV7 slot, or one under its cap)
_d7, _pat = [], struct.pack('<II', 0x080fff60, PWV7)
_i = img.find(_pat)
while _i >= 0:
    if _i % 4 == 0 and struct.unpack_from('<I', img, _i + 16)[0] == 3:
        _d7.append(_i)
    _i = img.find(_pat, _i + 1)
assert len(_d7) == 1, f"build_rgb.py's PWV7 refresh descriptor: {len(_d7)} found"
BUF7, ROOM7 = struct.unpack_from('<II', img, _d7[0] + 8)
assert BUF7 + ROOM7 <= LAY['ROOM7_TOP'] and ROOM7 >= LAY[PWV7][1], \
    f"s04's PWV7 room {BUF7:#x}+{ROOM7:#x} vs this LINK layout (LINK_C1={int(C1)}): top {LAY['ROOM7_TOP']:#x}, cap {LAY[PWV7][1]:#x}"

# SCR: +0 out(len) +4 out(buf) +8..+0x13 F_WAIT scratch +0x14 r6 +0x18 r7 +0x1c fetchtag pr
#      +0x20 ctx +0x24 id +0x28 pr +0x2c conn +0x30 obj +0x34 the job's entry bytes +0x38 link-failure flag +0x3c fpscr
#      (mov.l @(disp,Rn) reaches 60)
for a, v in PROLOGUE:
    assert u16(a) == v, f"prologue changed at {a:#x}: {u16(a):#x} != {v:#x}"
# The hook reads the caller's track key from the caller's stack (MYOWNER+4).  The wrapper's one
# caller FUN_08b79aec builds the key at its sp+0 (FUN_08cfb35a(sp, msg+36): bytes {player, slot, type, 0}) and sp+4
# (FUN_08cfb37a(sp, msg+40): the rekordbox id), then calls the wrapper with r5 = @(4,sp), r6 = sp+8 -- no push between
KEYCALL = [(0x08b79b06, 0x64f3), (0x08b79b16, 0x470b), (0x08b79b20, 0x64f3), (0x08b79b24, 0x470b),
           (0x08b79b6e, 0xd737), (0x08b79b70, 0x66f3), (0x08b79b72, 0x55f1), (0x08b79b74, 0x7608), (0x08b79b76, 0x470b),
           (0x08b79b78, 0x64b3)]
for a, v in KEYCALL:
    assert u16(a) == v, f"0x2b04 caller changed at {a:#x}: {u16(a):#x} != {v:#x} (the hook reads its key from the stack)"
assert (u32(0x08b79c1c), u32(0x08b79c24), u32(0x08b79c4c)) == (0x08cfb35a, 0x08cfb37a, HOOK), "0x2b04 caller's literals changed"
_pat, _lits, _i = struct.pack('<I', HOOK), [], img.find(struct.pack('<I', HOOK))
while _i >= 0:
    if _i % 4 == 0:                 # (a mov.l @(disp,PC) literal is 4-aligned)
        _lits.append(B + _i)
    _i = img.find(_pat, _i + 1)
assert _lits == [0x08b79c4c], f"the 0x2b04 wrapper has another caller (literals {[hex(x) for x in _lits]})"
assert set(img[CAVE - B:CAVE_END - B]) == {0xff}, "cave area not free"

def fpx(t, m, lab):
    """fpfix with its mask word at the label lab (the far cave keeps a pool per section)"""
    return fpfix(t, m).replace('L_fmask', lab)


def fpfix(t, m):
    """clear FPSCR.PR/SZ (t, m = two scratch registers), as the firmware does before each call"""
    return f"    sts fpscr,{t}\n    mov.l L_fmask,{m}\n    and {m},{t}\n    lds {t},fpscr\n"

# ================================================================================================================ LINK_C2
# LINK_C2 = "C2-lite" (linklayout.py): c2_init, the patch table, the tag guard; LINK_C2_READOUT (TEST builds
# only): rd_alloc / rd_ver, the pool readout in UTILITY > VERSION No.
C2 = LL.c2()
READOUT = LL.readout()
TG_PATH1 = '71de047471d90b4e422d03647f90fe016a0754e000e5422169d1d2661927160f0b496a4754e0'   # stock 0x08d0320c..0x08d03232
TG_EXIT_SHA = '1c391dff07b02a870bca0d5b45d503f1a63c1f76bd37c7ad778520c8ba2a4f9d'          # stock 0x08d03384..0x08d033c8
RD_UTIL_POOL, RD_GETVER = 0x08dd1a84, 0x08ddf518     # FUN_08dd18e0's version getter pool word (Tweaks build_version.py)


def c2_src():
    """the far page's C2-lite code (after build_link.py resolved C2_ADDR)"""
    tab = []
    for name, kind, v2 in LL.C2_PATCH:
        a = C2_ADDR.get(name)
        lab = {'P_buf5': 'P_buf5', 'P_buf7': 'P_buf7', 'J5_cap': 'J5+8', 'J7_cap': 'J7+8', 'O_buf4': 'O_buf4',
               'O_buf6': 'O_buf6'}.get(name)
        v1 = {'P_buf5': RGBBUF, 'P_buf7': LAY[PWV7][0], 'J5_cap': LL.CAP5, 'J7_cap': LAY[PWV7][1], 'O_buf4': LAY[PWV4][0],
              'O_buf6': LAY[PWV6][0]}.get(name)
        if a is not None:
            v1 = u32(a)
            lab = f"{a:#x}"
        assert lab is not None and v1 is not None, name
        tab.append(f"    .long {lab}, {v1:#x}, {(v2 if v2 is not None else v1):#x}, {LL.C2_KIND[kind]}   ; {name}")
    n = len(tab)
    rd_low = """    mov.l Z_pool,r2
    mov.l @(0x10,r2),r0
    mov.l r0,@(8,r8)           ; (readout) the low-water mark starts at what is free now
""" if READOUT else ""
    src = f"""
; ---- c2_init (pool word 0x08cb8970 = the stock edb pool creation 0x08c5298a; the boot init sequence calls it once at
; 0x08cb87d6 and ignores its result): the creation, then -- all-or-nothing -- the C2 block and the patch words.
; Any failure leaves every patch word as built (C1) and says why in C2_STATE.  r0 = the creation's result, unchanged.
c2_init:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l Z_state,r8
    mov.l Z_c1,r0
    mov.l r0,@r8               ; C1, reason 0: not finished
    mov #0,r0
    mov.l r0,@(4,r8)
    mov.l r0,@(8,r8)
    mov.l r0,@(12,r8)
    mov.l Z_create,r0
    jsr @r0                    ; the stock creation (no arguments)
    nop
    mov r0,r11
    tst r0,r0
    bf/s z_c1
    mov #1,r1                  ; 1: the creation failed
    mov.l Z_pool,r2
    mov.l @(0x18,r2),r0
    mov.l Z_init,r3
    cmp/eq r3,r0
    bf/s z_c1
    mov #2,r1                  ; 2: no 'INIT'
    mov.l Z_tab,r9             ; every patch word must hold its C1 value: else nothing at all is written
    mov #{n},r10
z_ver:
    mov.l @r9,r2
    mov.l @r2,r3
    mov.l @(4,r9),r0
    cmp/eq r0,r3
    bf/s z_c1
    mov #3,r1                  ; 3: a patch word is not the image's
    dt r10
    bf/s z_ver
    add #16,r9
""" + fpx("r2", "r3", "Z_fmask") + f"""    mov.l Z_pool,r2
    mov.l @({LL.EDB_SEM:#x},r2),r10    ; the pool's semaphore: the kernel is not running yet (boot init sequence), and a
    mov #0,r0                  ; semaphore wait there stops the boot -> 0 across the call (one context at boot: no lock)
    mov.l r0,@({LL.EDB_SEM:#x},r2)
    mov.l Z_size,r4
    mov.l Z_alloc,r0
    jsr @r0                    ; edbmalloc(C2_BLOCK): the fresh pool's first allocation
    nop
    mov.l Z_pool,r2
    mov.l r10,@({LL.EDB_SEM:#x},r2)    ; the semaphore back
    mov r0,r9
    tst r0,r0
    bt/s z_c1
    mov #4,r1                  ; 4: no block
    mov #3,r1
    tst r1,r0
    bt z_wr
""" + fpx("r2", "r3", "Z_fmask") + f"""    mov.l Z_pool,r2
    mov #0,r0
    mov.l r0,@({LL.EDB_SEM:#x},r2)     ; (as above: no semaphore wait at boot)
    mov.l Z_free,r0
    jsr @r0                    ; (never: the pool's blocks are 4-aligned) an unaligned block goes back
    mov r9,r4
    mov.l Z_pool,r2
    mov.l r10,@({LL.EDB_SEM:#x},r2)
    bra z_c1
    mov #5,r1                  ; 5: an unaligned block
z_wr:
    mov.l Z_tab,r10
    mov #{n},r4
z_w1:
    mov.l @(12,r10),r0         ; kind: 0 verified only, 1 the value, 2 block + offset
    tst r0,r0
    bt z_w2
    mov.l @(8,r10),r2
    cmp/eq #2,r0
    bf z_w3
    add r9,r2
z_w3:
    mov.l @r10,r3
    mov.l r2,@r3
z_w2:
    dt r4
    bf/s z_w1
    add #16,r10
    mov.l r9,@(4,r8)           ; the block
    mov.l Z_c2,r0
    bra z_out
    mov.l r0,@r8               ; C2: written last
z_c1:
    mov.l Z_c1,r0
    or r1,r0
    mov.l r0,@r8
z_out:
""" + rd_low + f"""    mov r11,r0
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop

; ---- tg_guard (pool word 0x08d033d8 = memset 0x08e1d954 of the stock dbserver tag read FUN_08d02e18): its first tag copy
; (0x08d0320c: edbmalloc(size + 4), no NULL check, memset at 0x08d0322c, return 0x08d03230) with a NULL destination
; returns into the function's own error exit 0x08d0337e (r12 = -1: outputs zeroed, nothing to free, no tag) instead of
; writing from address 0; every other call is the stock memset (the checked realloc path 0x08d03278 never passes NULL)
tg_guard:
    tst r4,r4
    bf tg_set
    sts pr,r0
    mov.l G_pr1,r1
    cmp/eq r1,r0
    bf tg_set
    mov.l Z_state,r1
    mov.l @(12,r1),r0
    add #1,r0
    mov.l r0,@(12,r1)          ; C2_STATE + 0xc: the guard's hits
    mov.l G_err,r0
    lds r0,pr
    rts
    nop
tg_set:
    mov.l G_memset,r0
    jmp @r0
    nop
    .align 4
Z_fmask:
    .long 0xffe7ffff
Z_state:
    .long {LL.C2_STATE:#x}
Z_c1:
    .long {LL.C1_REASON:#x}
Z_c2:
    .long {LL.C2_OK:#x}
Z_create:
    .long {LL.EDB_CREATE:#x}
Z_pool:
    .long {LL.EDB_POOL:#x}
Z_init:
    .long {LL.INIT_WORD:#x}
Z_size:
    .long {LL.C2_BLOCK:#x}
Z_alloc:
    .long {LL.EDB_MALLOC:#x}
Z_free:
    .long {LL.EDB_FREE_THUNK:#x}
Z_tab:
    .long Z_tab0
G_pr1:
    .long {LL.TG_PR1:#x}
G_err:
    .long {LL.TG_ERR:#x}
G_memset:
    .long {LL.TG_MEMSET:#x}
    .long 0x42543243            ; 'C2TB': the patch table {{address, C1 value, C2 value / block offset, kind}} (linklayout.c2_table)
    .long {n}
Z_tab0:
""" + "\n".join(tab) + """
    .long 0x45543243            ; 'C2TE'
"""
    if READOUT:
        src += f"""
; ---- (LINK_C2_READOUT, TEST builds only) rd_alloc: edbmalloc's MM_alloc pool word 0x08c52ab8 -> MM_alloc, then the low-
; water mark (C2_STATE + 8) = min(itself, the pool's free bytes); r0 = MM_alloc's result
rd_alloc:
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l V_mm,r0
    jsr @r0
    nop
    mov.l @r15+,r4
    mov.l @(0x10,r4),r1
    mov.l V_state,r2
    mov.l @(8,r2),r3
    cmp/hs r3,r1
    bt rd_a1
    mov.l r1,@(8,r2)
rd_a1:
    lds.l @r15+,pr
    rts
    nop

; ---- rd_ver (FUN_08dd18e0's version getter pool word 0x08dd1a84): "C2 <free>/<low-water>/<largest free block>" in units
; of 100 KiB ("E<reason> ..." when c2_init fell back to C1) in C2_STATE + 0x10; r0 = the text (the row prints "Ver %s").  The free list
; walk is read only, bounded (4096 nodes) and stops at any node outside the pool or unaligned.
rd_ver:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l V_state,r8
    mov r8,r5
    add #16,r5
    mov.l @r8,r0
    mov.l V_c2,r1
    cmp/eq r1,r0
    bf v_c1
    mov #0x43,r1               ; 'C2' = the C2 layout is live
    mov.b r1,@r5
    mov #0x32,r0
    bra v_f
    mov.b r0,@(1,r5)
v_c1:
    mov #0x45,r1               ; 'E<reason>' = c2_init fell back to C1 (reason 1..5 as C2_STATE)
    mov.b r1,@r5
    and #15,r0
    add #0x30,r0
    mov.b r0,@(1,r5)
v_f:
    add #2,r5
    mov.l V_pool,r9
    mov #0x20,r1               ; ' ' + the free bytes / 100 KiB
    bsr v_num
    mov.l @(0x10,r9),r4
    mov #0x2f,r1               ; '/' + the low-water mark / 100 KiB
    bsr v_num
    mov.l @(8,r8),r4
    mov.l @r9,r6               ; the free list: {{next, size}} from pool+8, the end sentinel size 0
    mov.l @(4,r9),r7
    mov.l @(8,r9),r2
    mov #0,r4
    mov.l V_lim,r10
v_w:
    cmp/hs r6,r2
    bf v_wend
    cmp/hs r7,r2
    bt v_wend
    mov r2,r0
    tst #3,r0
    bf v_wend
    mov.l @(4,r2),r1
    tst r1,r1
    bt v_wend
    cmp/hs r1,r4
    bt v_wn
    mov r1,r4
v_wn:
    mov.l @r2,r2
    dt r10
    bf v_w
v_wend:
    mov #0x2f,r1               ; '/' + the largest free block / 100 KiB
    bsr v_num
    nop
    mov #0,r1
    mov.b r1,@r5
    mov r8,r0
    add #16,r0
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
; v_num(r1 = the separator, r4 = bytes, r5 = the cursor): the separator, then 3 decimal digits of (r4 >> 10) / 100 (= units
; of 100 KiB, 0.1 MB: the UTILITY value cell shows 18 characters, "Ver C2 115/089/111" fits); uses r0..r3
v_num:
    mov.b r1,@r5
    add #1,r5
    shlr8 r4
    shlr2 r4
    mova V_p10,r0
    mov r0,r3
    mov #3,r2
v_d1:
    mov.l @r3+,r1
    mov #0x30,r0
v_d2:
    cmp/hs r1,r4
    bf v_d3
    sub r1,r4
    bra v_d2
    add #1,r0
v_d3:
    mov.b r0,@r5
    dt r2
    bf/s v_d1
    add #1,r5
    rts
    nop
    .align 4
V_p10:
    .long 10000, 1000, 100
V_state:
    .long {LL.C2_STATE:#x}
V_c2:
    .long {LL.C2_OK:#x}
V_pool:
    .long {LL.EDB_POOL:#x}
V_mm:
    .long {LL.EDB_MM_ALLOC:#x}
V_lim:
    .long 4096
"""
    return src


# ================================================================================================================ ANLZ tag cache fix
# LINK_ANLZFIX (environment, default 1; only in a LINK_SEPMSG=1 build, whose far page carries the code): the stock dbserver's
# ANLZ tag cache ("DB/cache/cue", the server of every 0x2c04 tag request, for our own deck and for LINK clients alike).
# The defect: FUN_08d02738 (the 0x2c04 tag getter) asks the cached
# entry E (FUN_08d043b0's lookup result) whether the extension is loaded -- FUN_08d0555a(E, ext) -- but reads the tag from
# the ONE working copy W = cache + 0x478 (FUN_08d02e18).  Every load (FUN_08d08e04) resets W and loads only the asked
# extension, and the copy back FUN_08d048de(W, E) -> FUN_08d04928(E, W) rewrites E's DAT / EXT regions from W and E's
# extension slot i only when W's slot i is named.  So E keeps ".2EX loaded" while W has no .2EX slot: the 3-band tags
# PWV6 / PWV7 come back empty (0x4f02 status 0, our fetchtag's fret0) after any EXT / DAT load of the same track (own USB
# 3Band overview after PWV7; a stock XDJ-1000MK2 server has the identical function FUN_0944d11c).  And the copy back drops
# E's DAT / EXT tag pointers without freeing them when W lacks them (an edbmalloc pool leak, ~150 KB per 3 reloads).
# The fix, two pool words of FUN_08d02738 (no stock code byte changes):
#   ac_hit   (pool 0x08d02a3c, stock FUN_08d0555a; users 0x08d0284a / 0x08d028aa, r14 = the cache at both): r = the stock
#            check of E; when r == 1 and W does not hold the extension (FUN_08d0555a(W, ext) != 1), the stock E -> W refresh
#            FUN_08d04928(W, E) (the one FUN_08d043b0 runs on a track switch); returns r.  W then holds what the getter reads.
#   ac_merge (pool 0x08d02a44, stock FUN_08d048de; users 0x08d02894 = FUN_08d02738's copy back after a hit-path load, and
#            0x08d029fc = FUN_08d02924's miss branch, E == 0 there): for E != 0 with W's id = E's id, first copy into W what
#            E holds loaded (state 1) and W does not: the DAT region (W+0x210, 0xba0 B), the EXT region (W+0xdb0, 0x394 B),
#            and every named E slot i (0x1144 + i * 0x2a8, state +0x6c == 1) whose name W has in no slot, into W's slot i
#            when that is unnamed (the SAME index: the copy back pairs slot i with slot i, so another index would leave two
#            E slots with one buffer = a double free at the eviction FUN_08d04e18); then the stock FUN_08d048de(W, E).  The
#            copy back then rewrites E with its own pointers: nothing dropped, nothing reloaded.
# No allocation, no free, aligned word / halfword accesses only (the LINK-serving-hang rule), stock memcpy 0x08e1d2e0.
ANLZFIX = os.environ.get('LINK_ANLZFIX', '1')
assert ANLZFIX in ('0', '1'), "LINK_ANLZFIX must be 0 or 1"
ANLZFIX = ANLZFIX == '1' and SEPMSG      # (the code lives in the LINK_SEPMSG=1 far page)
AC_HIT_POOL, AC_MERGE_POOL = 0x08d02a3c, 0x08d02a44
AC_CHECK, AC_BACK, AC_COPY, AC_MEMCPY = 0x08d0555a, 0x08d048de, 0x08d04928, 0x08e1d2e0
AC_MAGIC = 0xbfa14c7e                    # *cache (FUN_08d02738 checks it at entry, 0x08d02788)
AC_W = 0x478                             # W = cache + 0x478 (0x08d02892..0x08d028a0: mov #4,r13; shll8 r13; add #120,r13)
AC_STOCK_SHA = {(0x08d02738, 0x08d02a54): '802bf0c5492c4157ae144b1e2c6932297f5a41b9050a12f9730d755a6c26a2a9',
                (0x08d043b0, 0x08d04630): '14f784807f5bf805d363a0ab3c28210d3ff53d15734de619c41b0864e837c836',
                (0x08d048de, 0x08d048fa): 'b544ad5fa7fa90139e4a2f2b6fb5b3fa217b06af6ee4ba832cce6a6b0cc001b5',
                (0x08d04928, 0x08d04c94): '3404d03aed68763020096e3388d9929733d270664e036b9c0ddc99d7f305ccaa',
                (0x08d0555a, 0x08d05678): '4d9f19b89c355f87720c8983be1f80e609043ca3d8d7564c33cfa3939642ae78'}


def _lit_users(pool, lo=0x08d00000, hi=0x08e00000):
    """every mov.l @(disp,PC) in lo..hi whose literal is the pool word"""
    out = []
    for pc in range(lo, hi, 2):
        w = u16(pc)
        if w >> 12 == 0xd and (((pc + 4) & ~3) + (w & 0xff) * 4) == pool:
            out.append(pc)
    return out


def anlz_asserts():
    """the stock facts ac_hit / ac_merge rely on"""
    for (lo, hi), h in AC_STOCK_SHA.items():
        assert hashlib.sha256(bytes(img[lo - B:hi - B])).hexdigest() == h, \
            f"ANLZ cache code {lo:#x}..{hi:#x} is not the stock 700's (another stage changed it?)"
    # (sha'd above; spelled out for the reader) the pool words, their users, the call sites' registers
    assert u32(AC_HIT_POOL) == AC_CHECK and u32(AC_MERGE_POOL) == AC_BACK and u32(0x08d02a48) == 0x08d02e18
    assert _lit_users(AC_HIT_POOL) == [0x08d0284a, 0x08d028aa], "FUN_08d0555a pool word 0x08d02a3c: users"
    assert _lit_users(AC_MERGE_POOL) == [0x08d02894, 0x08d029fc], "FUN_08d048de pool word 0x08d02a44: users"
    assert [u16(0x08d02754), u16(0x08d027fc), u16(0x08d0284c), u16(0x08d0284e)] == [0x6e43, 0x6403, 0x410b, 0x55f1], \
        "0x08d0284a: jsr @r1 (r4 = E from the lookup, r5 = @(4,r15) the extension), r14 = r4 (the cache) since 0x08d02754"
    assert [u16(0x08d028ac + 2 * i) for i in range(5)] == [0x54f7, 0x55f1, 0xd95d, 0x470b, 0x1f9a], \
        "0x08d028aa: r4 = @(28,r15) E, r5 = @(4,r15), jsr @r7"
    assert [u16(0x08d02892 + 2 * i) for i in range(8)] == [0xed04, 0xd16b, 0x4d18, 0x64e3, 0x7d78, 0x55f7, 0x410b, 0x34dc], \
        "0x08d02894: FUN_08d048de(r4 = r14 + 0x478 = W, r5 = @(28,r15) = E)"
    assert [u16(0x08d029fa + 2 * i) for i in range(8)] == [0xe104, 0xd611, 0x4118, 0x64e3, 0x7178, 0x55f7, 0x341c, 0x460b], \
        "0x08d029fc (FUN_08d02924's miss branch): FUN_08d048de(W, @(28,r15) = the lookup's 0)"
    # every halfword of FUN_08d02738 with r14 in its Rn field after `mov r4,r14`: the one cmp/eq (r14 is never written)
    r14 = [(pc, u16(pc)) for pc in range(0x08d02756, 0x08d02912, 2) if (u16(pc) >> 8) & 0xf == 14 and u16(pc) >> 12 not in (0xa, 0xb)]
    assert r14 == [(0x08d027a8, 0x3e10)], f"FUN_08d02738 writes r14 ({[(hex(a_), hex(v)) for a_, v in r14]})"
    # the layout the merge copies (FUN_08d04928 / FUN_08d0555a / FUN_08d0510e)
    assert u32(0x08d04c90) == AC_MEMCPY and u32(0x08d04c88) == 0x08e1d954 and u32(0x08d05364) == 0x08e1d954
    assert [u16(AC_MEMCPY + 2 * i) for i in range(4)] == [0xe218, 0x3622, 0x8f10, 0x6743], "memcpy 0x08e1d2e0 (r4 dst, r5 src, r6 n)"
    assert [u16(0x08d0558c + 2 * i) for i in range(5)] == [0xe002, 0x4018, 0x7070, 0xa03b, 0x0cae], "DAT state at +0x270"
    assert [u16(0x08d055a8 + 2 * i) for i in range(5)] == [0xe00e, 0x4018, 0x7010, 0xa02d, 0x0cae], "EXT state at +0xe10"
    assert [u16(0x08d055b2 + 2 * i) for i in range(6)] == [0xe211, 0x61a3, 0x4218, 0xee03, 0x7244, 0xed00] and \
        [u16(0x08d055d8 + 2 * i) for i in range(4)] == [0xe203, 0x4218, 0x72a8, 0x8ff0] and \
        [u16(0x08d055ec + 2 * i) for i in range(8)] == [0xe512, 0x31dd, 0x4718, 0x060a, 0x77a8, 0x4518, 0x75b0, 0x464c], \
        "3 extension slots at +0x1144, stride 0x2a8, state at +0x1144 + 0x6c (0x11b0 + i * 0x2a8)"
    assert [u16(0x08d04b16 + 2 * i) for i in range(9)] == [0xeb0e, 0x68f2, 0x4b18, 0xda5a, 0x7bb0, 0xe604, 0x38bc, 0xe500,
                                                          0x4618] and u16(0x08d04b2c) == 0x7694, \
        "FUN_08d04928's EXT region: memset(+0xdb0, 0, 0x394)"
    assert [u16(0x08d04958 + 2 * i) for i in range(5)] == [0xe702, 0xe60c, 0x4718, 0xe500, 0x7710] and \
        u16(0x08d04972) == 0x76a0, "FUN_08d04928's DAT region: memset(+0x210, 0, 0xba0)"


def anlz_src():
    anlz_asserts()
    fp = fpx("r1", "r2", "P_acfmask")
    return f"""
; ==== ac_hit: the stock dbserver tag getter FUN_08d02738's extension check (pool word 0x08d02a3c).
; r4 = E (the cached entry), r5 = the extension (UTF-16), r14 = the cache (FUN_08d02738's, at both call sites).
; r = FUN_08d0555a(E, ext); r == 1 and FUN_08d0555a(W, ext) != 1 -> FUN_08d04928(W, E) (E -> W); returns r.
ac_hit:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov r4,r8
    mov r5,r9
""" + fp + f"""    mov.l P_acchk,r0
    jsr @r0
    nop
    mov r0,r10
    cmp/eq #1,r0
    bf ah_out
    mov.l @r14,r1
    mov.l P_acmagic,r2
    cmp/eq r2,r1
    bf ah_out                  ; (r14 not a cache: the stock result alone)
    mov.w P_acw,r4
    add r14,r4
    mov r9,r5
""" + fp + f"""    mov.l P_acchk,r0
    jsr @r0
    nop
    cmp/eq #1,r0
    bt ah_out                  ; W holds it already
    mov.w P_acw,r4
    add r14,r4
    mov r8,r5
""" + fp + f"""    mov.l P_accopy,r0
    jsr @r0                    ; FUN_08d04928(W, E)
    nop
ah_out:
    mov r10,r0
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop

; ==== ac_merge: the copy back FUN_08d048de(r4 = W, r5 = E) (pool word 0x08d02a44), W completed from E first.
ac_merge:
    tst r5,r5
    bt am_stock                ; E == 0 (FUN_08d02924's miss branch)
    mov.l @r4,r0
    mov.l @r5,r1
    cmp/eq r0,r1
    bf am_stock                ; another track: the stock copy back does nothing either
    mov.l @(4,r4),r0
    mov.l @(4,r5),r1
    cmp/eq r0,r1
    bf am_stock
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov r4,r8                  ; W
    mov r5,r9                  ; E
    mov #1,r13
    mov.w P_acdst,r0           ; DAT: E loaded, W not -> W+0x210 <- E+0x210 (0xba0)
    mov.l @(r0,r9),r1
    cmp/eq r13,r1
    bf am_ext
    mov.l @(r0,r8),r1
    cmp/eq r13,r1
    bt am_ext
    mov.w P_acdat,r0
    mov r8,r4
    add r0,r4
    mov r9,r5
    add r0,r5
    mov.w P_acdlen,r6
""" + fp + f"""    mov.l P_acmemcpy,r0
    jsr @r0
    nop
am_ext:
    mov.w P_acest,r0           ; EXT: W+0xdb0 <- E+0xdb0 (0x394)
    mov.l @(r0,r9),r1
    cmp/eq r13,r1
    bf am_slots
    mov.l @(r0,r8),r1
    cmp/eq r13,r1
    bt am_slots
    mov.w P_acext,r0
    mov r8,r4
    add r0,r4
    mov r9,r5
    add r0,r5
    mov.w P_acelen,r6
""" + fp + f"""    mov.l P_acmemcpy,r0
    jsr @r0
    nop
am_slots:
    mov.w P_acslot,r10
    mov #3,r11
am_sl:
    mov r9,r4
    add r10,r4                 ; E slot i
    mov r8,r5
    add r10,r5                 ; W slot i
    mov.w @r4,r1
    tst r1,r1
    bt am_next                 ; E slot i unnamed
    mov #0x6c,r0
    mov.l @(r0,r4),r1
    cmp/eq r13,r1
    bf am_next                 ; not loaded in E
    mov.w @r5,r1
    tst r1,r1
    bf am_next                 ; W slot i named (W's own extension, or this one)
    mov.w P_acslot,r6
    add r8,r6                  ; W slot j = 0
    mov #3,r7
am_nj:
    mov r4,r1
    mov r6,r2
    mov #5,r3
am_ch:
    mov.w @r1+,r0
    mov.w @r2+,r12
    cmp/eq r0,r12
    bf am_jn                   ; another name
    tst r0,r0
    bt am_next                 ; the same name (to its NUL): W has this extension
    dt r3
    bf am_ch
    bra am_next                ; 5 equal characters: the same name
    nop
am_jn:
    mov.w P_acstride,r0
    add r0,r6
    dt r7
    bf am_nj
    mov r4,r0                  ; memcpy(W slot i, E slot i, 0x2a8)
    mov r5,r4
    mov r0,r5
    mov.w P_acstride,r6
""" + fp + f"""    mov.l P_acmemcpy,r0
    jsr @r0
    nop
am_next:
    mov.w P_acstride,r0
    add r0,r10
    dt r11
    bf am_sl
    mov r8,r4
    mov r9,r5
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
am_stock:
""" + fp + f"""    mov.l P_acback,r0
    jmp @r0                    ; the stock FUN_08d048de(W, E), PR = the caller's
    nop

    .align 2
P_acw:
    .word {AC_W:#x}
P_acdst:
    .word 0x270
P_acdat:
    .word 0x210
P_acdlen:
    .word 0xba0
P_acest:
    .word 0xe10
P_acext:
    .word 0xdb0
P_acelen:
    .word 0x394
P_acslot:
    .word 0x1144
P_acstride:
    .word 0x2a8
    .align 4
P_acfmask:
    .long 0xffe7ffff
P_acchk:
    .long {AC_CHECK:#x}
P_accopy:
    .long {AC_COPY:#x}
P_acback:
    .long {AC_BACK:#x}
P_acmemcpy:
    .long {AC_MEMCPY:#x}
P_acmagic:
    .long {AC_MAGIC:#x}
"""


syms = dict(RESUME=RESUME, COLB=COLB, MYLIST=MYLIST, MYOWNER=MYOWNER, BUF2EX=BUF2EX, RGBBUF=RGBBUF, SCR=SCR, SCR2=SCR2,
            RAMLO=RAMLO, F_READY=F_READY, F_ALLOC=F_ALLOC, F_BUILD=F_BUILD, F_SEND=F_SEND, F_WAIT=F_WAIT,
            F_FREE=F_FREE)
for k, (tag, ext, cap, ent, eb) in JOBS.items():
    syms.update({f"{k}_TAG": tag, f"{k}_EXT": ext, f"{k}_CAP": cap, f"{k}_ENT": ent, f"{k}_EB": eb})
a = Asm(CAVE, symbols=syms)
FORCE4 = "    mov.l L_colb,r1\n    mov #4,r2\n    mov.b r2,@r1\n" if os.environ.get("XDJ_LINK_FORCE4") else ""
assert not (SEPMSG and FORCE4), "XDJ_LINK_FORCE4 is a LINK_SEPMSG=0 test shim"
OLD_SRC = ("""
hk:
    mov.l L_scr,r0
    mov.l r4,@(0x20,r0)
    mov.l r5,@(0x24,r0)
    mov.l r6,@(0x14,r0)
    mov.l r7,@(0x18,r0)
    sts pr,r1
    mov.l r1,@(0x28,r0)
    sts fpscr,r1
    mov.l r1,@(0x3c,r0)
    mov.l L_scr2,r0
    mov.l r8,@r0
    mov.l r9,@(4,r0)
    mov.l r10,@(8,r0)
    mov.l r11,@(12,r0)
    mov.l r12,@(16,r0)
    mov.l r13,@(20,r0)
    ; MYLIST: count 0 and all four entries zero (a new track never sees the previous one's tags), then its owner = this
    ; load's track key: the renderers read MYLIST only for the request with that key (findtag), and count 0
    ; with this key = this track's fetch is running (pending) until the publish below, which every path reaches
    mov.l L_mylist,r1
    mov #0,r0
    mov #17,r2
clr:
    mov.l r0,@r1
    dt r2
    bf/s clr
    add #4,r1
    ; the key: the rekordbox id (r5) and key word 0 {source player, slot, track type, 0} (ids are
    ; per-database numbers, an id alone matches another source's track).  The wrapper's one caller FUN_08b79aec (jsr at
    ; 0x08b79b76) builds the key at its sp+0 / sp+4 (FUN_08cfb35a(msg+36) / FUN_08cfb37a(msg+40)) and passes word 1 as r5,
    ; sp+8 as r6; the trampoline pushes nothing, so here @r15 = word 0 and @(4,r15) = word 1.  Word 0 is taken only when
    ; word 1 is r5; otherwise 0xffffffff, which no request key has (byte 3 is always 0): MYLIST then reads as another
    ; track's -- the fallbacks, never another track's tags
    mov.l @(4,r15),r2
    mov #-1,r3
    cmp/eq r5,r2
    bf hk_k
    mov.l @r15,r3
hk_k:
    mov.l L_owner,r1
    mov.l r3,@(4,r1)         ; key word 0 first: a reader that sees the new id sees its source word too
    mov.l r5,@r1             ; the rekordbox id
    ; MYGEN: a fetch starts.  A renderer that settled on its fallback while MYLIST was another
    ; track's (a cached reload's request can be on screen before this cave runs) looks again now: pending (the MK2's
    ; blank) instead of the stock blue until this track's publish
    mov.l L_mylist,r1
    add #0x44,r1
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1
    mov.l L_scr,r1
    mov #0,r0
    mov.l r0,@(0x38,r1)      ; the link-failure flag: fetchtag sets it when F_ALLOC or F_SEND fails
""" + FORCE4 + """go:
    ; the stock wrapper's own bail checks, in its order (0x08b75a44..0x08b75a6e): ctx, ctx+8 (the track type), the id,
    ; the caller's output pointer, conn = *ctx, then F_READY.  A bail publishes MYLIST (all entries zero, so
    ; every view settles on its fallback) instead of leaving count 0 for good (a LINK overview black until the next load)
    mov.l L_scr,r0
    mov.l @(0x20,r0),r2      ; ctx
    tst r2,r2
    bf c1
    bra pub
    nop
c1:
    mov.l @(8,r2),r3         ; ctx+8
    tst r3,r3
    bf c1b
    bra pub
    nop
c1b:
    mov.l @(0x24,r0),r3      ; rekordbox id
    tst r3,r3
    bf c1c
    bra pub
    nop
c1c:
    mov.l @(0x14,r0),r3      ; the caller's output pointer (r6)
    tst r3,r3
    bf c1d
    bra pub
    nop
c1d:
    mov.l @r2,r3             ; conn = *ctx
    tst r3,r3
    bf c2
    bra pub
    nop
c2:
    mov.l r3,@(0x2c,r0)
""" + fpfix("r1", "r2") + """    mov.l L_ready,r1
    jsr @r1
    mov r3,r4
    tst r0,r0
    bf c3
    bra pub
    nop
c3:
    ; RGB: PWV5 -> RGBBUF, PWV4 right behind it; 3-band: PWV7 -> BUF2EX, PWV6 right behind it.  Every tag on
    ; its own -- a failed PWV5 does not skip the rest (the MK2 asks for PWV4 for its overview whatever came of PWV5, the
    ; CDJ-3000 asks for each view's tag on its own, and 3-band never depended on RGB): each view settles on its own data
    ; A failed F_ALLOC / F_SEND is the link, not the tag: the rest is not asked (one leaked request
    ; object at most per load, as the stock wrapper; a source that answers -- even "not found" -- is asked for every tag)
    mov.l L_j5,r4
    mov.l L_rgbbuf,r5
    bsr fetchtag
    nop
    mov.l L_scr,r2
    mov.l @(0x38,r2),r2
    tst r2,r2
    bf pub
    add #3,r0
    mov #-4,r1
    and r1,r0
    mov.l L_rgbbuf,r5
    add r0,r5
    mov.l L_j4,r4
    bsr fetchtag
    nop
    mov.l L_scr,r2
    mov.l @(0x38,r2),r2
    tst r2,r2
    bf pub
    ; 3-band: PWV7 -> BUF2EX, PWV6 right behind it
    mov.l L_j7,r4
    mov.l L_buf2ex,r5
    bsr fetchtag
    nop
    mov.l L_scr,r2
    mov.l @(0x38,r2),r2
    tst r2,r2
    bf pub
    add #3,r0
    mov #-4,r1
    and r1,r0
    mov.l L_buf2ex,r5
    add r0,r5
    mov.l L_j6,r4
    bsr fetchtag
    nop
pub:
    ; publish: the entries were filled in by fetchtag; the count makes them visible, MYGEN tells the renderers
    mov.l L_mylist,r1
    mov #4,r0
    mov.l r0,@r1
    add #0x44,r1             ; MYGEN (mov.l displacements stop at 60)
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1
done:
    mov.l L_scr2,r0
    mov.l @r0,r8
    mov.l @(4,r0),r9
    mov.l @(8,r0),r10
    mov.l @(12,r0),r11
    mov.l @(16,r0),r12
    mov.l @(20,r0),r13
    mov.l L_scr,r0
    mov.l @(0x3c,r0),r1
    lds r1,fpscr
    mov.l @(0x20,r0),r4
    mov.l @(0x24,r0),r5
    mov.l @(0x14,r0),r6
    mov.l @(0x18,r0),r7
    mov.l @(0x28,r0),r1
    lds r1,pr
    ; the displaced prologue: push r9..r14
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l L_back,r0
    jmp @r0
    nop

; fetchtag(r4 = job {tag, ext, cap, MYLIST entry}, r5 = dst) -> r0 = tag bytes copied (0 = failed)
; requests tag/ext with 0x2c04, waits for 0x4f02, copies the ANLZ tag to dst, fills the MYLIST entry
; {0, tag, size, dst}, frees the reply.  r8 = tag, r9 = dst, r10 = cap / result, r11 = reply buffer,
; r12 = ext, after the wait the reply length, r13 = MYLIST entry (all callee-saved across the firmware calls).
; Nothing past the reply length is read; a failed fetch leaves the entry zero.
fetchtag:
    mov.l @r4,r8
    mov.l @(4,r4),r12
    mov.l @(8,r4),r10
    mov.l @(12,r4),r13
    mov r5,r9
    mov.l @(16,r4),r0        ; the job's entry bytes (the MK2 checks below)
    mov.l L_scr,r1
    mov.l r0,@(0x34,r1)
    sts pr,r0
    mov.l r0,@(0x1c,r1)
""" + fpfix("r2", "r3") + """    mov.l L_alloc,r1
    jsr @r1
    mov #0x48,r4
    tst r0,r0
    bf fa
    bra flink
    nop
fa:
    mov.l L_scr,r1
    mov.l r0,@(0x30,r1)      ; obj
    ; F_BUILD(ctx, obj, 0x2c04, 1, [sp]=0)
""" + fpfix("r3", "r2") + """    mov.l @(0x20,r1),r4
    mov r0,r5
    mov #0x2c,r6
    shll8 r6
    add #4,r6
    mov #1,r7
    mov #0,r0
    mov.l r0,@-r15
    mov.l L_build,r1
    jsr @r1
    nop
    add #4,r15
    ; obj+0x18 = id, obj+0x1c = tag, obj+0x20 = ext
    mov.l L_scr,r1
    mov.l @(0x30,r1),r2
    mov.l @(0x24,r1),r0
    mov.l r0,@(0x18,r2)
    mov.l r8,@(0x1c,r2)
    mov.l r12,@(0x20,r2)
    ; F_SEND(conn, obj)
""" + fpfix("r3", "r0") + """    mov.l @(0x2c,r1),r4
    mov r2,r5
    mov.l L_send,r3
    jsr @r3
    nop
    tst r0,r0
    bt fs
    bra flink
    nop
fs:
    ; F_WAIT(obj, 0x4f02, &scratch, &out0, [sp]=&out1); outputs + scratch zeroed first
    mov.l L_scr,r1
    mov #0,r0
    mov.l r0,@r1
    mov.l r0,@(4,r1)
    mov.l r0,@(8,r1)
    mov.l r0,@(12,r1)
    mov.l r0,@(16,r1)
""" + fpfix("r3", "r2") + """    mov r1,r0
    add #4,r0
    mov.l r0,@-r15
    mov.l @(0x30,r1),r4
    mov #0x4f,r5
    shll8 r5
    add #2,r5
    mov r1,r6
    add #8,r6
    mov r1,r7
    mov.l L_wait,r3
    jsr @r3
    nop
    add #4,r15
    ; the reply buffer is whichever output is a RAM address; the other is its length, kept in r12 (the ext is
    ; not needed any more): it bounds the scan and the copy
    mov.l L_scr,r1
    mov.l @r1,r4
    mov.l @(4,r1),r5
    mov.l L_ramlo,r0
    cmp/hs r0,r5
    bt fp5
    cmp/hs r0,r4
    bt fp4
    bra fret0
    nop
fp5:
    mov r5,r11
    bra fhave
    mov r4,r12
fp4:
    mov r4,r11
    mov r5,r12
fhave:
    ; from here every exit frees the reply (ffree).  A reply under 12 bytes holds no tag head: failed fetch
    mov #12,r0
    cmp/hs r0,r12
    bt fh12
    bra ffail
    nop
fh12:
    ; find the tag: fourcc == r8 and a big-endian header length < 256, at an offset whose 12-byte head
    ; {fourcc, header length, tag length} lies inside the reply: offsets 0 .. min(len - 12, 255)
    mov r12,r7
    add #-11,r7              ; len - 11 offsets fit
    mov #1,r0
    shll8 r0                 ; search window 256 bytes
    cmp/hs r0,r7
    bf fscan
    mov r0,r7
fscan:
    mov #0,r6
fsrch:
    cmp/hs r7,r6
    bf fs1
    bra ffail
    nop
fs1:
    mov r11,r3
    add r6,r3
    mov.b @(3,r3),r0
    extu.b r0,r2
    shll8 r2
    mov.b @(2,r3),r0
    extu.b r0,r0
    or r0,r2
    shll8 r2
    mov.b @(1,r3),r0
    extu.b r0,r0
    or r0,r2
    shll8 r2
    mov.b @r3,r0
    extu.b r0,r0
    or r0,r2
    cmp/eq r8,r2
    bf fnext
    mov.b @(4,r3),r0
    tst r0,r0
    bf fnext
    mov.b @(5,r3),r0
    tst r0,r0
    bf fnext
    mov.b @(6,r3),r0
    tst r0,r0
    bt ffound
fnext:
    add #1,r6
    bra fsrch
    nop
ffound:
    ; r4 = tag length (big-endian at tag+8); the reply must hold all of it; copied: min(tag length, cap)
    mov.b @(8,r3),r0
    extu.b r0,r4
    shll8 r4
    mov.b @(9,r3),r0
    extu.b r0,r0
    or r0,r4
    shll8 r4
    mov.b @(10,r3),r0
    extu.b r0,r0
    or r0,r4
    shll8 r4
    mov.b @(11,r3),r0
    extu.b r0,r0
    or r0,r4
    mov #12,r0               ; a tag shorter than its own 12-byte head is no tag: failed fetch
    cmp/hs r0,r4
    bf ffail
    mov r12,r0
    sub r6,r0                ; len - off (>= 12: the scan bound)
    cmp/hs r4,r0             ; the reply must hold the whole tag (as Ruby's MK2 cave: prefix length >= tag length):
    bf ffail                 ; a reply shorter than its tag is a failed fetch, nothing is copied past the length
    ; the XDJ-1000MK2's own tag checks (FUN_092cbcc8 / FUN_092cbf56) on the tag's head:
    ; header length < tag length, entry count != 0, count x entry bytes <= tag length - header length; plus: the header
    ; holds the count (>= 0x14), the entry bytes (the BE u16 at +0xe, as the MK2 reads it) are the job's, the tag is under
    ; 16 MB (no overflow).  Anything else is a failed fetch: the entry stays zero, the renderers draw their fallback.
    mov.l L_lenmax,r0
    cmp/hs r0,r4
    bt ffail
    mov #20,r0
    cmp/hs r0,r4
    bf ffail                 ; the head up to the count lies in the tag (and so in the reply)
    mov.b @(7,r3),r0
    extu.b r0,r1             ; header length (its bytes 4..6 are zero: the scan)
    mov #20,r0
    cmp/hs r0,r1
    bf ffail
    cmp/hi r1,r4
    bf ffail                 ; header length < tag length
    mov.b @(14,r3),r0
    extu.b r0,r2
    shll8 r2
    mov.b @(15,r3),r0
    extu.b r0,r0
    or r0,r2                 ; entry bytes
    mov.l L_scr,r0
    mov.l @(0x34,r0),r0
    cmp/eq r0,r2
    bf ffail
    mov r3,r5
    add #16,r5
    mov.b @r5+,r0
    extu.b r0,r7
    shll8 r7
    mov.b @r5+,r0
    extu.b r0,r0
    or r0,r7
    shll8 r7
    mov.b @r5+,r0
    extu.b r0,r0
    or r0,r7
    shll8 r7
    mov.b @r5+,r0
    extu.b r0,r0
    or r0,r7                 ; entry count (BE at +0x10)
    tst r7,r7
    bt ffail
    mov r4,r5
    sub r1,r5                ; payload = tag length - header length
    cmp/hi r5,r7
    bt ffail
    mov #0,r0                ; count x entry bytes by adding (the entry bytes are the job's 2 / 3 / 6, checked above): no
    mov r2,r6                ; mul.l here -- this cave runs at a stock function's entry and the firmware keeps MACL
fmul:                        ; MACL is callee-saved; count <= payload < 16 MB, so no overflow
    add r7,r0
    dt r6
    bf fmul
    cmp/hi r5,r0
    bt ffail                 ; count x entry bytes <= payload
    cmp/hs r10,r4            ; copied: the tag, capped at the buffer's budget (= min(tag length, len - off, cap))
    bf flenok
    mov r10,r4
flenok:
    ; byte copy (the tag in the reply is not 4-byte aligned)
    mov r9,r5
    mov r3,r6
    mov #0,r7
fcpl:
    cmp/hs r4,r7
    bt fcpd
    mov.b @r6+,r0
    mov.b r0,@r5
    add #1,r5
    bra fcpl
    add #1,r7
fcpd:
    ; MYLIST entry {0, tag, size, dst}
    mov r4,r10
    mov #0,r0
    mov.l r0,@r13
    mov.l r8,@(4,r13)
    mov.l r10,@(8,r13)
    bra ffree
    mov.l r9,@(12,r13)
ffail:
    mov #0,r10
ffree:
""" + fpfix("r2", "r3") + """    mov.l L_free,r1
    jsr @r1
    mov r11,r4
fdone:
    bra fret
    mov r10,r0
flink:
    mov.l L_scr,r1
    mov #1,r0
    mov.l r0,@(0x38,r1)      ; the link failed (F_ALLOC / F_SEND): the caller asks nothing more
fret0:
    mov #0,r0
fret:
    mov.l L_scr,r1
    mov.l @(0x1c,r1),r2
    lds r2,pr
    rts
    nop
    .align 4
L_fmask:
    .long 0xffe7ffff
L_scr:
    .long SCR
L_scr2:
    .long SCR2
""" + ("L_colb:\n    .long COLB\n" if FORCE4 else "") + """L_mylist:
    .long MYLIST
L_owner:
    .long MYOWNER
L_lenmax:
    .long 0x01000000
L_buf2ex:
    .long BUF2EX
L_rgbbuf:
    .long RGBBUF
L_ramlo:
    .long RAMLO
L_j7:
    .long J7
L_j6:
    .long J6
L_j5:
    .long J5
L_j4:
    .long J4
L_ready:
    .long F_READY
L_alloc:
    .long F_ALLOC
L_build:
    .long F_BUILD
L_send:
    .long F_SEND
L_wait:
    .long F_WAIT
L_free:
    .long F_FREE
L_back:
    .long RESUME
J7:
    .long J7_TAG
    .long J7_EXT
    .long J7_CAP
    .long J7_ENT
    .long J7_EB
J6:
    .long J6_TAG
    .long J6_EXT
    .long J6_CAP
    .long J6_ENT
    .long J6_EB
J5:
    .long J5_TAG
    .long J5_EXT
    .long J5_CAP
    .long J5_ENT
    .long J5_EB
J4:
    .long J4_TAG
    .long J4_EXT
    .long J4_CAP
    .long J4_ENT
    .long J4_EB
""")
# ================================================================================================================
# LINK_SEPMSG=1: the colour as the XDJ-1000MK2 fetches it, in separate waveform-task messages.
# The MK2's waveform task FUN_094e8874 asks its one DB task FUN_0929c0f8 for the colour in messages of their own: the deck's
# blue preview 0x4b3 with its colour flag (+0x2c, `mov #1,r6` at the deck call 0x094e89b4) -> FUN_092cb89e = the blue preview
# 0x2004, then PWV4 on the same connection; at a track load (flag 0x1000), before its detail, 0x433 -> FUN_092cc320 = PWV5
# when the SOURCE media's colour is RGB (FUN_09445274(player, slot) == 3), its null reply = 'try blue' -> 0x432 (blue).
# The 700 has the same task pair (waveform task FUN_08d8dc90, DbCli + dispatcher FUN_08b90d64) without the colour: here
#   * cc_wrap (pool word 0x08d8f024 = the waveform task's FUN_08cfa48c cache check, first call 0x08d8ee82): the twin of
#     FUN_094ea98a's colour branch: wanted = the loaded track's colour (*TRKCOLP: the latch has just set it: own media
#     DEVSET_COLOR, LINK the source's), 3 / 4 -> post 0x433 {key, wanted} to DbCli and wait for its reply 0x13b8, unless
#     cancelled (FUN_08cf9d10) or held (the D group = this key in this colour, published, its main tag present: a
#     same-track reload); then the stock cache check.  The 60-minute / unknown-length / not-rekordbox exits come before it
#     (as on the MK2).  The stock blue 0x42f still follows on every uncached load (the 700's PWV3 pipeline needs it).
#   * db_pre (pool word 0x08b7ab58, the DbCli loop's dispatcher call, both sites): a 0x433 from the waveform task's reply
#     box with mode 3 / 4 -> h433 (FUN_092cc320's twin, cloned from the 700's 0x42f handler FUN_08b9da64: its connection
#     choice and release): CLAIM the D group, fetch PWV5 (RGB) or PWV7 then PWV5 (3Band: 3Band -> RGB -> blue), PUBLISH,
#     reply.  Every other message (and a 0x433 that is not ours) -> the stock dispatcher, PR untouched.
#   * ov_rel (pool word 0x08b9da44 = FUN_08b90946, the connection release, 3 users): at the deck 0x4b3's release
#     (PR 0x08b9d9f8, msg+0x2c = the deck's buffer 0x0ba29f40, not slot 1 = CD) on the same connection, FUN_092cb89e's PWV4
#     branch: CLAIM the O group, PWV4 (+ PWV6 when the source is 3Band: srccol), PUBLISH; then the stock release.
#     0x08d8f7a2 (FUN_08d8f5ee's post) pushes r13 = its destination buffer as msg+0x2c instead of 0: the MK2's colour flag
#     (the deck call passes 0x0ba29f40, the browse preview 0x0ba348ec; the stock 0x4b3 handler never reads +0x2c).
#   * the 0x2b04 wrapper is not hooked: the cue request 0x3ff is stock (the cues do not wait for colour).
#   * wf_body (this low cave; entry wf_retrig in the overview cave): the MK2's colour-change retrigger, see its comment.
# Order per load as the MK2's: overview (blue + PWV4 [+ PWV6]) -> cues 0x3ff -> 0x433 (PWV5 / PWV7) -> 0x42f -> the request.
# Tag slots fixed (linklayout.py): PWV5 RGBBUF, PWV4 RGBBUF + 0xbc000, PWV7 BUF2EX, PWV6 BUF2EX + 0x5c000.
# LINK_C1 (default): PWV7 at RGBBUF too (cap 0xbc000), PWV6 at 0x095fc000 (= BUF2EX + 0x5c000).
# Every hook is client side (DbCli task, waveform task, GUI / sync): none in the LINK server's cue cache.
# the watcher's two blocks, as strings so their order can be chosen (WF_OV_FIRST, O-F2).  Each block
# ends by falling into the next one (its "next" label: the other block's first label, or wr_out after the last).
# F1  the detail counts as DONE only while the D group is claimed for (key, colour) (its fetch running: DREQ left as it
#     is) or, published, holds its tag (PWV5, or PWV7; either, so a 3Band source's PWV5 fallback is done too) = cc_wrap's
#     held test.  (Owner + mode alone would count a fetch that came back EMPTY -- h433 publishes (key, mode) with both entries
#     zero on every failure path -- as done, and wr_dset would clear DREQ: nothing would ever ask again for that track.)
# F3' published EMPTY: one automatic retry per change event, as a bit in DREQ's word +8 (mode | SETTLED 0x100 | RETRY
#     0x200; no RAM growth).  DREQ (key, colour | SETTLED) without RETRY = this change event's request came back empty
#     (cc_wrap's F2 settle) -> once more with colour | RETRY; DREQ not this key = the load's own 0x433 came back empty ->
#     that retry at once (the load is the change event); DREQ (key, another value) = a new change event (BLUE cleared it,
#     or the other colour) -> its request.  Outstanding (not SETTLED) or the retry used -> nothing: at most one extra
#     request per change event, no loop.  wr_dset (BLUE / held) clears the word, so the next change event earns its retry.
# O-F1 the overview: a 3Band O group (key, 4) counts as done only with its PWV6 (the renderer's RGB fallback shows
#     meanwhile); without it the deck's 0x4b3 once more, OREQ value 4 (the RGB -> 3Band fire recorded value 1, so the empty
#     result of that fire earns exactly one retry; a load-time empty PWV6 too); OREQ (key, 4) then holds (no clear, bounded).
# O-F2 WF_OV_FIRST: the overview block runs first, so set_flg(1) comes before set_flg(0x1000) in a pass that fires both
#     (RGB -> 3Band): the source's dbserver then sees 2004 / PWV4 / PWV6 before PWV7, the load-time order that a source
#     without the tag-cache fix (LINK_ANLZFIX) answers in full.
WF_OV_FIRST = True
_WF_DN, _WF_ON = ('wr_out', 'wr_det') if WF_OV_FIRST else ('wr_ov', 'wr_out')
# the early exits of wf_body (no request / not the deck's track) reach wr_out through wr_x (a bt / bf spans 256 bytes),
# placed in the first block behind an unconditional branch
_WF_X = "wr_x:\n    bra wr_out\n    nop\n"
WF_DET = f"""
wr_det:
    ; ---- detail
    mov r12,r13
    add #{LL.DDEC - LL.MYLIST},r13
    mov.l @r13,r0
    cmp/eq r9,r0
    bf {_WF_DN}                ; the waveform task has not decided this track's detail colour (its load path still to come)
    mov.l @(4,r13),r0
    cmp/eq r10,r0
    bf {_WF_DN}
    add #{LL.DREQ - LL.DDEC},r13   ; r13 = DREQ
    mov r11,r0
    cmp/eq #3,r0
    bt wr_d1
    cmp/eq #4,r0
    bf wr_dset                 ; BLUE: no colour detail to fetch
wr_d1:
    mov r12,r1
    add #{LL.D_OWNER - LL.MYLIST},r1
    mov.l @r1,r0
    cmp/eq r9,r0
    bf wr_dfire
    mov.l @(4,r1),r0
    cmp/eq r10,r0
    bf wr_dfire
    mov.l @({LL.D_MODE - LL.D_OWNER},r1),r0
    cmp/eq r11,r0
    bf wr_dfire                ; the D group is this track's in another colour: ask
    ; (F1) this track in this colour: done only while claimed or holding its tag (cc_wrap's held test)
    mov.l @r12,r0              ; D_STATE
    cmp/eq #{LL.PUBLISHED},r0
    bf {_WF_DN}                ; claimed: this track's fetch is running (DREQ left as it is: the debounce holds)
    mov.l @({LL.E_PWV5 + 4 - LL.MYLIST},r12),r0
    mov.l W_pwv5,r2
    cmp/eq r2,r0
    bt wr_dset                 ; held: PWV5
    mov.l @({LL.E_PWV7 + 4 - LL.MYLIST},r12),r0
    mov.l W_pwv7,r2
    cmp/eq r2,r0
    bt wr_dset                 ; held: PWV7
    ; (F3') published EMPTY: one automatic retry per change event
    mov.l @r13,r0
    cmp/eq r9,r0
    bf wr_dre                  ; DREQ not this track: the load's own fetch came back empty -> its one retry
    mov.l @(4,r13),r0
    cmp/eq r10,r0
    bf wr_dre
    mov.l @(8,r13),r0
    extu.b r0,r1
    cmp/eq r11,r1
    bf wr_df2                  ; another value: a new change event (BLUE cleared it / the other colour) -> its request
    shlr8 r0
    and #{(LL.SETTLED | LL.RETRY) >> 8},r0
    cmp/eq #{LL.SETTLED >> 8},r0
    bf {_WF_DN}                ; outstanding (not decided yet) or the retry already used: nothing
wr_dre:
    mov #{LL.RETRY >> 8},r7
    shll8 r7
    bra wr_dpost
    or r11,r7                  ; colour | RETRY
wr_dfire:
    mov.l @r13,r0              ; once per (key, colour): DREQ already that (outstanding or settled)?
    cmp/eq r9,r0
    bf wr_df2
    mov.l @(4,r13),r0
    cmp/eq r10,r0
    bf wr_df2
    mov.l @(8,r13),r0
    extu.b r0,r0
    cmp/eq r11,r0
    bt {_WF_DN}
wr_df2:
    mov r11,r7
wr_dpost:
    mov.l W_kdet,r4
    mov #16,r5
    shll8 r5                   ; 0x1000: the waveform task's detail load request
    bsr wr_post
    mov r13,r6
    bra {_WF_DN}
    nop
{_WF_X if not WF_OV_FIRST else ''}wr_dset:
    mov.l @r13,r0              ; nothing outstanding for this track: its DREQ cleared (a later change fires again)
    cmp/eq r9,r0
    bf {_WF_DN}
    mov.l @(4,r13),r0
    cmp/eq r10,r0
    bf {_WF_DN}
    mov #0,r0
    mov.l r0,@(8,r13)
"""
WF_OV = f"""
wr_ov:
    ; ---- overview: 3Band wanted, the O group this track's and published: fetched as RGB (mode 1), or as 3Band (mode 4)
    ; without its PWV6 (O-F1) -> the deck's 4b3 again
    mov r12,r13
    add #{LL.OREQ - LL.MYLIST},r13 ; r13 = OREQ
    mov r11,r0
    cmp/eq #4,r0
    bf wr_oset
    mov r12,r1
    add #{LL.O_STATE - LL.MYLIST},r1
    mov.l @r1,r0
    tst r0,r0
    bt {_WF_ON}                ; claimed: its fetch is running (decided again once it has published)
    mov.l @({LL.O_OWNER - LL.O_STATE},r1),r0
    cmp/eq r9,r0
    bf wr_oset
    mov.l @({LL.O_OWNER + 4 - LL.O_STATE},r1),r0
    cmp/eq r10,r0
    bf wr_oset
    mov.l @({LL.O_MODE - LL.O_STATE},r1),r0
    cmp/eq #1,r0
    bt/s wr_odb                ; fetched as RGB: OREQ value 1
    mov #1,r7
    cmp/eq #4,r0
    bf wr_oset
    ; (O-F1) fetched as 3Band: done only with its PWV6
    mov.l @({LL.E_PWV6 + 4 - LL.MYLIST},r12),r0
    mov.l W_pwv6,r2
    cmp/eq r2,r0
    bt wr_oset                 ; PWV6 held: done
    mov #4,r7                  ; without PWV6: once more, OREQ value 4 (then OREQ (key, 4) holds: one retry)
wr_odb:
    mov.l @r13,r0              ; once per (key, value)
    cmp/eq r9,r0
    bf wr_of
    mov.l @(4,r13),r0
    cmp/eq r10,r0
    bf wr_of
    mov.l @(8,r13),r0
    cmp/eq r7,r0
    bt {_WF_ON}
wr_of:
    mov.l W_kov,r4
    mov #1,r5                  ; flag 1: the waveform task's overview request
    bsr wr_post
    mov r13,r6
    bra {_WF_ON}
    nop
{_WF_X if WF_OV_FIRST else ''}wr_oset:
    mov.l @r13,r0
    cmp/eq r9,r0
    bf {_WF_ON}
    mov.l @(4,r13),r0
    cmp/eq r10,r0
    bf {_WF_ON}
    mov #0,r0
    mov.l r0,@(8,r13)
"""
assert LL.SETTLED == 0x100 and LL.RETRY == 0x200
SEP_LOW_SRC = f"""
lk_hdr:
    .long {LL.LNK2:#x}
    .long srccol
    .long wf_body

; ---- wf_body: the XDJ-1000MK2's colour-change retrigger (its own pick 0x094f7a4c..0x094f7b36, its LINK sync
; 0x094ffc8c..0x094ffd2a: flag 0x1000 with the deck key).  Here the colour is fetched by separate messages (cc_wrap's 0x433
; at the 0x1000 load path, ov_rel's PWV4 / PWV6 in the deck's 0x4b3), so a change of the loaded track's colour (*TRKCOLP)
; must ask the waveform task again:
;   detail  : this track's detail colour was decided (DDEC = its key, cc_wrap), the colour is 3 / 4 and the D group is not
;             this key in this colour -> DREQ = (key, colour), MYGEN + 1, and under the stock lock FUN_08cfc160 the 0x1000
;             request's key slot 0x0ba2bc64 = the key + set_flg(0x1000), as the stock writers do (0x08d9a846..0x08d9a87a).
;             Once per (key, colour) (DREQ); nothing outstanding (held / BLUE) -> this key's DREQ cleared (fires again later)
;   overview: the colour is 3Band and the O group holds this key published as RGB (mode 1) -> OREQ = the key and the flag-1
;             request's key slot 0x0ba2bc5c = the key + set_flg(1): the deck's 0x4b3 again, with PWV6.  Once per key
;             (OREQ, cleared once 3Band is not wanted or the O group is not RGB).
; Only while the request on screen is the deck's track (WF_REQ == DECK_KEY, again inside the lock).  The MK2's flag 2 (its
; overview invalidate) is not needed: the renderers decide per frame (MYGEN).  Callers: the overview's wf_retrig entry
; (ov_wrap, every overview frame) and the sync (every pass of the periodic LINK function).  Keeps r1..r15, PR, FPSCR.
; (see WF_DET / WF_OV above) "the D group is this key in this colour" means claimed or holding its tag
; (F1), a published-empty result gets one automatic retry per change event (F3', DREQ | RETRY), a 3Band O group without
; PWV6 one retry (O-F1, OREQ value 4), and the overview block runs first (O-F2).
wf_body:
    sts.l pr,@-r15
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    sts fpscr,r0
    mov.l r0,@-r15
    mov.l W_req,r8
    mov.l @(4,r8),r9           ; r9 = the request's rekordbox id
    tst r9,r9
    bt wr_x                    ; no request
    mov.l @r8,r10              ; r10 = its key word 0
    mov.l W_deck,r1
    mov.l @(4,r1),r0
    cmp/eq r9,r0
    bf wr_x                    ; the request on screen is not the deck's track (a load in progress: the stock's)
    mov.l @r1,r0
    cmp/eq r10,r0
    bf wr_x
    mov.l W_trk,r0
    mov.l @r0,r0
    mov.b @r0,r0
    extu.b r0,r11              ; r11 = the loaded track's colour (TRKCOLP)
    mov.l W_my,r12             ; r12 = MYLIST
""" + (WF_OV + WF_DET if WF_OV_FIRST else WF_DET + WF_OV) + f"""wr_out:
    mov.l @r15+,r0
    lds r0,fpscr
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r4
    mov.l @r15+,r3
    mov.l @r15+,r2
    mov.l @r15+,r1
    lds.l @r15+,pr
    rts
    nop

; wr_post(r4 = the request's key slot, r5 = its flag, r6 = the record DREQ / OREQ, r7 = the record's word +8); r9 / r10 =
; the key.  Under the stock lock (dispatch off; the waveform task reads its key slot under the same lock): if the deck
; still holds the key, the record does not name (key, value) yet and the key slot still holds the key -> the record (a
; detail request also bumps MYGEN: a renderer settled on its fallback looks again and sees the change pending), the key
; slot, set_flg.  Uses r0..r8.
; The two in-lock re-tests: wf_body has two callers in different tasks (the sync and the
; GUI's ov_wrap) that can both pass the record test before either takes the lock -> the record is tested again here (one
; request per (key, value)); and the stock load writes the new track's key into the slot under this same lock
; (0x08d7f46a / 0x08d7f8ee from 0x0ba14a24) before DECK_KEY follows -> a slot that no longer holds this key belongs to a
; load whose request is on its way: left alone (writing the old key back would lose the new track's detail / overview).
wr_post:
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
""" + fpfix("r1", "r2") + """    mov.l W_lock,r0
    jsr @r0
    nop
    mov r0,r8                  ; the lock's state (FUN_08cfc186 re-enables only when it was 0)
    mov.l W_deck,r1
    mov.l @(4,r1),r0
    cmp/eq r9,r0
    bf wp_un
    mov.l @r1,r0
    cmp/eq r10,r0
    bf wp_un
    mov.l @(4,r15),r1          ; the record again: another caller fired this (key, value) since the test before the lock?
    mov.l @r1,r0
    cmp/eq r9,r0
    bf wp_slot
    mov.l @(4,r1),r0
    cmp/eq r10,r0
    bf wp_slot
    mov.l @(8,r1),r0
    mov #1,r2                  ; (as the test before the lock: a SETTLED record of this value counts; F3': only
    shll8 r2                   ; SETTLED is masked, so a record of value | RETRY stops a second caller's retry; an
    not r2,r2                  ; extu.b would hide RETRY)
    and r2,r0
    mov.l @r15,r2
    cmp/eq r2,r0
    bt wp_un
wp_slot:
    mov.l @(12,r15),r1         ; the key slot still holds the key (+0 key word 0, +4 the id)?
    mov.l @r1,r0
    cmp/eq r10,r0
    bf wp_un
    mov.l @(4,r1),r0
    cmp/eq r9,r0
    bf wp_un
    mov.l @(4,r15),r1          ; the record: +0 id, +4 key word 0, +8 the value
    mov.l r9,@r1
    mov.l r10,@(4,r1)
    mov.l @r15,r0
    mov.l r0,@(8,r1)
    mov.l @(8,r15),r0          ; the flag: 0x1000 (the detail) -> MYGEN + 1
    cmp/eq #1,r0
    bt wp_k
    mov.l W_my,r1
    add #""" + f"{LL.MYGEN - LL.MYLIST}" + """,r1
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1
wp_k:
    mov.l @(12,r15),r1         ; the key slot: +0 key word 0, +4 the id (as 0x08d9a85a / 0x08d9a85c write it)
    mov.l r10,@r1
    mov.l r9,@(4,r1)
""" + fpfix("r1", "r2") + """    mov.l W_flg,r4
    mov.l @r4,r4
    mov.l @(8,r15),r5
    mov.l W_set,r0
    jsr @r0
    nop
wp_un:
""" + fpfix("r1", "r2") + """    mov r8,r4
    mov.l W_unlock,r0
    jsr @r0
    nop
    add #16,r15
    lds.l @r15+,pr
    rts
    nop
    .align 4
W_fmask:
    .long 0xffe7ffff
""" + f"""W_req:
    .long {LL.WF_REQ:#x}
W_deck:
    .long {LL.DECK_KEY:#x}
W_trk:
    .long {LL.TRKCOLP:#x}
W_my:
    .long {LL.MYLIST:#x}
W_kdet:
    .long {LL.KEY_DET:#x}
W_kov:
    .long {LL.KEY_OV:#x}
W_flg:
    .long {LL.WF_FLG:#x}
W_lock:
    .long {LL.F_LOCK:#x}
W_unlock:
    .long {LL.F_UNLOCK:#x}
W_set:
    .long {LL.F_SETFLG:#x}
W_pwv5:
    .long {LL.PWV5:#x}
W_pwv7:
    .long {LL.PWV7:#x}
W_pwv6:
    .long {LL.PWV6:#x}
"""
# fpfix() writes `mov.l L_fmask,..`: the watcher has its own mask word (W_fmask)
SEP_LOW_SRC = SEP_LOW_SRC.replace('mov.l L_fmask,', 'mov.l W_fmask,')
if SEPMSG:
    # the stock facts the watcher relies on: the stock retrigger's pool (lock, key slots, set_flg, the flag word, unlock),
    # its writer's order (lock, key slot +0 / +4, set_flg, unlock), the waveform task's flag word and key slots
    assert (u32(0x08d9a9bc), u32(0x08d9a9c0), u32(0x08d9a9c4), u32(0x08d9a9c8), u32(0x08d9a9cc), u32(0x08d9a9d4)) == \
        (LL.F_LOCK, LL.KEY_OV, LL.F_SETFLG, LL.WF_FLG, LL.F_UNLOCK, LL.KEY_DET), "the stock retrigger's pool 0x08d9a9bc.."
    assert [u16(0x08d9a846 + 2 * i) for i in range(14)] == [0xd55d, 0x450b, 0x0009, 0xd25c, 0x046a, 0x61f2, 0xe502, 0x56f1,
                                                             0xd75b, 0x1f03, 0x2212, 0x1261, 0x56f2, 0x2469], \
        "the stock writer 0x08d9a846: lock, key slot +0 (word 0) / +4, set_flg"
    assert u32(0x08d8df3c) == LL.WF_FLG and u32(0x08d8df4c) == LL.KEY_OV and u32(0x08d8edf0) == LL.KEY_DET and \
        u32(0x08d8df48) == LL.F_LOCK and u32(0x08d8df50) == LL.F_UNLOCK, "the waveform task's flag word and key slots"
    assert [u16(0x08d8dd1c + 2 * i) for i in range(14)] == [0xd18a, 0x410b, 0x0009, 0x086a, 0xd789, 0xd18a, 0x6403, 0x28e9,
                                                             0x486a, 0x6572, 0x2f52, 0x5d71, 0x410b, 0x1fd1], \
        "flag 1: the key slot 0x0ba2bc5c read under the lock"
    assert [u16(LL.F_LOCK + 2 * i) for i in range(3)] == [0x4f22, 0xd16c, 0x410b] and u16(LL.F_UNLOCK) == 0x2448
FETCH_SRC = OLD_SRC[OLD_SRC.index('; fetchtag(r4 = job'):OLD_SRC.index('    .align 4\nL_fmask:')]
assert FETCH_SRC.count('fetchtag:') == 1 and FETCH_SRC.rstrip().endswith('rts\n    nop'), "fetchtag's text"
if not SEPMSG:
    a.src(OLD_SRC)
else:
    a.src(SEP_LOW_SRC)          # the low cave's header + the colour-change watcher; the fetch moved to the far cave
# ================================================================================================================
# LINK TRACK SETTINGS -- the WAVEFORM COLOR (the XDJ-1000MK2's mechanism) and the PLAYHEAD POSITION (the
# CDJ-3000's rule) of the MEDIA a track comes from.  Every player sends its media's DEVSETTING block in its CDJ status
# packet (port 50002 type 0x0a, subtype byte 0x20 >= 4; 32-byte blocks at 0xd0 (USB) / 0xf0 (SD): +0 magic 0x12345678,
# +10 WAVEFORM COLOR 1 BLUE / 3 RGB / 4 3Band, +13 WAVEFORM CURRENT POSITION 1 CENTER / 2 LEFT); rekordbox sends its block
# in the 0x47 reply.  The stock 700 already keeps them (status handler FUN_08cf6654 / 0x47 handler FUN_08cfadc2 -> player
# table PT + p * 0x11c, blocks at +0xd0 / +0xf0, magic stored in host order) but, unlike the XDJ-1000MK2, never copies them
# into its per-device table and never asks it per track.  Two hooks add exactly that:
#   * SYNC (the MK2's FUN_094faff8 0x094ff922..0x094ffd2a, ported): in the 700's periodic LINK function at its twin point
#     0x08da1ce0 (the join just before the own-number dispatch on [sp+0x118]): for players 1..4 but the own one, present
#     (FUN_08cf44ec: DEV + p * 0x3fc) with slot state 2 (FUN_08cf48a2: entry +8), slots 3 then 2, and the rekordbox players
#     0x11..0x12 / 0x29..0x2c slot 4: block bytes 8..11 -> device entry +0xa4..+0xa7 (DEV + p * 0x3fc + s * 0xa4, colour
#     +0xa6), skipping an entry whose pending-write flag (+0xa0 bit 3, FUN_08cfa7d8) is set, and a
#     region without the settings magic: byte 8 (+0xa4) is the media's key notation (the stock getter FUN_08cfa8f0, read by
#     FUN_08c4ce60 through literal 0x08c4d098, picks the other key-name table at 2) - copying it is the MK2's behaviour
#     (kept), but a non-settings 0xd0 / 0xf0 region (a CDJ-3000's second block, a zeroed one) must not flip it.  For the loaded LINK track's
#     source (TRKP, TRKS) it then sets TRKCOL / TRKPHO from that block (every pass, so a source changing its colour or
#     playhead while the 700 plays its track is followed at once; LCHG counts the MK2's "byte 9 / 10 changed" events, where
#     the MK2 posts its redraw messages -- here every renderer reads the colour per frame, so nothing else is needed).
#     Then the displaced dispatch: its target goes into PR and the cave returns there with r0 = [sp+0x118] and T as stock.
#   * LATCH (the MK2's getter call FUN_09445274(desc[0], desc[1]) at 0x094e9e72; its twin point FUN_08cfa48c(desc) at
#     0x08d8ee82 / 0x08d8eef0 is skipped by three exits of the 700's waveform task -- not a rekordbox track, total time
#     unknown (the request delayed), over 60 minutes -- so the latch sits earlier, at 0x08d8ed4a in the
#     task's 0x1000 path, right after FUN_08cfb526 accepted the descriptor sp+0 {player, slot, type, 0} (from 0x0ba2bc64):
#     own media (player 0 or this player's number) -> TRKCOLP = DEVSET_COLOR, TRKPHO = 0 (= the Tweaks byte WS): a pick
#     applies live; a LINK track -> TRKCOL = the device entry's colour byte, TRKPHO = the block's byte 13,
#     each only with the block's magic and a valid value (colour 1 / 3 / 4, playhead 1 / 2), else BLUE / CENTER (the
#     CDJ-3000's defaults; 3Band is kept, the MK2's getter clamps it to BLUE), then TRKCOLP = TRKCOL.  FUN_08cfa48c builds
#     the new waveform request (FUN_08dc7b36), so every renderer sees the new track's values from its first frame.
# Race: the sync (Tot_SentinelTASK) and the latch (Tot_CueWaveGetTASK) run at the same priority: the
# sync's source check + TRK stores and the latch's TRK writes are each one section with SR.IMASK raised (no interrupt, no
# task switch inside; bounded, no calls), the latch writes TRKP last for a LINK track and first (cleared) for an own one,
# and build_wcp.py's readers take TRKPHO only while TRKP != 0.
# A source player leaving: nothing is cleared (the MK2 keeps the loaded track's colour; the sync skips absent players).
# Deviation from the MK2 (reason: the CDJ-3000 rule, and a CDJ-3000's 0xf0 region is no settings block): the per-track
# values need the block's magic; the device-table copy itself is the MK2's (bytes 8..11 whatever they are).
# The readers: build_rgb.py (detail, and PERFORM from its source) and build_overview.py read the colour through TRKCOLP;
# the Tweaks PLAYHEAD POSITION (build_wcp.py) reads TRKPHO (0 = its own byte WS).  The pick side stays on the own values.
LS_TRKCOLP, LS_DEVSET = 0x080fc008, 0x0a8be93a           # build_rgb.py's TRK block in the detail cave's header
LS_TRKCOL, LS_TRKPHO, LS_TRKP, LS_TRKS, LS_LCHG = 0x080fc00c, 0x080fc00d, 0x080fc00e, 0x080fc00f, 0x080fc010
assert u32(LS_TRKCOLP) == LS_DEVSET, "TRKCOLP missing: build the detail stage (build_rgb.py) with the current sources"
assert img[LS_TRKCOL - B] == 1 and img[LS_TRKPHO - B:LS_LCHG + 4 - B] == bytes(7), "TRK block not in its initial state"
LS_OWNS, LS_DEV, LS_PT, LS_MAGIC = 0x0a8be54c, 0x0a8be6a8, 0x0a8d0150, 0x12345678
# the stock tables, from the stock code that uses them: present / state / pending getters, the status + 0x47 handlers
assert u32(0x08cf4514) == LS_DEV, "FUN_08cf44ec's table (present word)"
assert u32(0x08cf4a38) == LS_DEV + 8, "FUN_08cf48a2's table (slot state +8)"
assert [u16(0x08cf48a2 + 2 * i) for i in range(4)] == [0x4f12, 0xe244, 0x3426, 0x8d10], "FUN_08cf48a2 (state getter)"
assert u32(0x08cfa840) == LS_OWNS and u32(0x08cfa848) == LS_DEV + 0xa0, "FUN_08cfa7d8 (own number rule, pending flag)"
assert [u16(0x08cfa7da + 2 * i) for i in range(12)] == [0xd119, 0xe098, 0x600c, 0x001e, 0x8801, 0x8902, 0x6212, 0x2228,
                                                         0x8b02, 0xe09c, 0x600c, 0x021e], "FUN_08cfa7d8's own-number rule"
assert u32(0x08cf69a4) == LS_PT and u32(0x08cfb0a0) == LS_PT, "player table of the status / 0x47 handlers"
assert u32(0x08dfc298) == 0x08cf6654, "status packet dispatch (type 0x0a) -> FUN_08cf6654"
# SYNC hook: the join 0x08da1ce0 and the stock own-number dispatch it replaces (0x08da1ce0..0x08da1d0b)
SY_HOOK = 0x08da1ce0
SY_STOCK = [0xe046, 0x4008, 0x00fe, 0x8801, 0x8910, 0xe046, 0x4008, 0x00fe, 0x8802, 0x8921, 0xe046, 0x4008, 0x00fe,
            0x8803, 0x8931, 0xe046, 0x4008, 0x00fe, 0x8804, 0x8955, 0xa068, 0x0009]
assert [u16(SY_HOOK + 2 * i) for i in range(len(SY_STOCK))] == SY_STOCK, "periodic LINK function: own-number dispatch changed"
SY_T = (0x08da1ddc, 0x08da1d0c, 0x08da1d38, 0x08da1d62, 0x08da1db4)   # default, own number 1 .. 4
assert u16(0x08da1cd2) == 0xd237 and u32(0x08da1db0) == 0x0ba33b78, "the MK2 twin point (5-word clear) before the join"
# LATCH hook: the waveform task FUN_08d8dc90's 0x1000 path, after the descriptor check FUN_08cfb526
LT_HOOK, LT_BACK = 0x08d8ed4a, 0x08d8ed54
assert u16(0x08d8ecee) == 0xed10 and u16(0x08d8ecf0) == 0x4d18 and u16(0x08d8ecf2) == 0x36d0, "the 0x1000 message test"
assert u32(0x08d8edf0) == 0x0ba2bc64 and [u16(0x08d8ed10 + 2 * i) for i in range(10)] == \
    [0xd537, 0x6403, 0x28e9, 0x486a, 0x6252, 0x5751, 0xd535, 0x2f22, 0x450b, 0x1f71], "descriptor 0x0ba2bc64 -> sp+0 / sp+4"
assert [u16(0x08d8ed26 + 2 * i) for i in range(10)] == [0xd634, 0x64f3, 0x2ae9, 0x460b, 0x4a6a, 0x0d6a, 0x8801, 0x2de9,
                                                         0x8f08, 0x4d6a] and u32(0x08d8edf8) == 0x08cfb526, \
    "FUN_08cfb526(sp) == 1 -> exit, else bf/s 0x08d8ed4a"
assert [u16(LT_HOOK + 2 * i) for i in range(6)] == [0xdd2d, 0x4d0b, 0x0009, 0x016a, 0x8804, 0x21e9] and \
    u32(0x08d8ee00) == 0x08d9b7b0, "0x08d8ed4a: mov.l FUN_08d9b7b0,r13 / jsr / nop / sts fpscr,r1 / cmp/eq #4,r0 / and r14,r1"
assert [u16(0x08d8ed56 + 2 * i) for i in range(10)] == [0x8f08, 0x416a, 0xd82a, 0x4b0b, 0x2f86, 0x0a6a, 0x2ae9, 0x4a6a,
                                                         0xa0fd, 0x7f04], "0x08d8ed54..: T and r1 used, r0 not read"
assert u16(0x08d8ed6a) == 0x84f2, "0x08d8ed6a reloads r0 (mov.b @(2,r15),r0)"
assert u32(0x08d8f024) == 0x08cfa48c and u16(0x08d8ee84) == 0x410b and u16(0x08d8ee86) == 0x64f3 \
    and u16(0x08d8eef2) == 0x410b and u16(0x08d8eef4) == 0x64f3, "the waveform task's two calls (r4 = r15 = the descriptor)"


def _ls_scan(lo, hi, slo, shi):
    """branches (bt/bf/bra/bsr) from slo..shi and 4-aligned literals anywhere that land in lo..hi"""
    hits = []
    for pc in range(slo, shi, 2):
        w = u16(pc)
        t = None
        if (w & 0xff00) in (0x8900, 0x8b00, 0x8d00, 0x8f00):
            d = w & 0xff
            t = pc + 4 + 2 * (d - 256 if d & 0x80 else d)
        elif (w & 0xf000) in (0xa000, 0xb000):
            d = w & 0xfff
            t = pc + 4 + 2 * (d - 4096 if d & 0x800 else d)
        if t is not None and lo <= t < hi:
            hits.append(pc)
    for o in range(0, len(img) - 3, 4):
        if lo <= struct.unpack_from('<I', img, o)[0] < hi:
            hits.append(B + o)
    return hits


assert _ls_scan(SY_HOOK + 2, SY_HOOK + 2 * len(SY_STOCK), 0x08d9f000, 0x08da4000) == [], "a branch into the replaced dispatch"
assert _ls_scan(LT_HOOK + 2, LT_BACK, 0x08d8dc90, 0x08d90200) == [], "a branch into the displaced instructions at 0x08d8ed4c.."
assert _ls_scan(LT_HOOK, LT_HOOK + 2, 0x08d8dc90, 0x08d90200) == [0x08d8ed36], "0x08d8ed4a: reached only from 0x08d8ed36"
assert _ls_scan(0x08cfa48c, 0x08cfa48e, 0x08cf0000, 0x08d00000) == [0x08d8f024], \
    "FUN_08cfa48c has another caller than the waveform task's two (0x08d8ee82 / 0x08d8eef0, both behind the latch)"
syms.update(LS_TRKCOLP=LS_TRKCOLP, LS_DEVSET=LS_DEVSET, LS_OWNS=LS_OWNS, LS_DEV=LS_DEV, LS_PT=LS_PT, LS_MAGIC=LS_MAGIC,
            LS_T0=SY_T[0], LS_T1=SY_T[1], LS_T2=SY_T[2], LS_T3=SY_T[3], LS_T4=SY_T[4], LS_LEBACK=LT_BACK,
            LS_B7B0=0x08d9b7b0)
# (LINK_SEPMSG=1) the sync / latch additions; all empty for LINK_SEPMSG=0:
#  SY_WF     the sync calls the colour-change watcher once per pass (its entry wf_retrig in the overview cave, keeps
#            r1..r15): the MK2 retriggers at its sync's source-colour change (0x094ffc8c), here every pass covers that and
#            an own pick while the waveform is not on screen (the watcher fires once per change, DREQ / OREQ)
#  LE_SETTLE the latch's DISC exit (FUN_08d9b7b0 == 4: the waveform task's 0x1000 path ends at 0x08d8ed54 without reaching
#            cc_wrap): a colour-change retrigger for this descriptor is settled (DREQ | SETTLED), so findtag answers
#            absent instead of pending for good (r0, r2, r3 and every other register kept; T recomputed by the stock code)
#  SRCCOL    srccol(r4 = key bytes {player, slot, type, 0}) -> r0 = the SOURCE media's waveform colour, the latch's colour
#            rule as a pure function (own media: the own byte DEVSET_COLOR; LINK: the synced device entry's +0xa6 when it is
#            3 / 4 and the block has the settings magic, else 1 BLUE): ov_rel's overview mode in the DB task (flag 1 comes
#            before the 0x1000 latch, so TRKCOLP may still be the previous track's).  Keeps r1..r15.
SY_WF = SRCCOL = LE_SETTLE = Y_SEP = ""
if SEPMSG:
    SY_WF = """    mov.l Y_wf,r0            ; the colour-change watcher (keeps r1..r15)
    jsr @r0
    nop
"""
    LE_SETTLE = """    cmp/eq #4,r0             ; the DISC exit: settle a retrigger for this descriptor
    bf le_n
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l Y_dreq,r2          ; DREQ {id, key word 0, mode}
    mov.l @r2,r1
    mov.l @(12,r15),r3       ; the descriptor's id (the task's sp+4)
    cmp/eq r3,r1
    bf le_s0
    mov.l @(4,r2),r1
    mov.l @(8,r15),r3        ; its key word 0 (the task's sp+0)
    cmp/eq r3,r1
    bf le_s0
    mov.l @(8,r2),r1
    mov #1,r3
    shll8 r3                 ; SETTLED (0x100)
    or r3,r1
    mov.l r1,@(8,r2)
le_s0:
    mov.l @r15+,r3
    mov.l @r15+,r2
le_n:
"""
    SRCCOL = """
; srccol(r4 = key bytes {player, slot, type, 0}) -> r0 = the source media's waveform colour (see SRCCOL above).  Keeps r1..r15.
srccol:
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l r5,@-r15
    mov.b @r4,r0
    extu.b r0,r1             ; source player (0 = own media)
    mov.b @(1,r4),r0
    extu.b r0,r2             ; slot
    tst r1,r1
    bt sc_own
    mov.l Y_owns,r3          ; this player's number (FUN_08cfa7d8's rule, as lt_do)
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r3),r0
    cmp/eq #1,r0
    bt sc_alt
    mov.l @r3,r0
    tst r0,r0
    bf sc_hv
sc_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r3),r0
sc_hv:
    cmp/eq r1,r0
    bt sc_own
    mov #1,r5                ; a LINK track: BLUE unless its source says otherwise
    mov #0x44,r0
    cmp/hi r0,r1
    bt sc_put                ; no such player
    mov r2,r0
    cmp/eq #2,r0
    bt sc_s
    cmp/eq #3,r0
    bt sc_s
    cmp/eq #4,r0
    bf sc_put                ; no such slot
sc_s:
    mov r1,r3                ; the block: PT + p * 0x11c + (slot 2 ? 0xf0 : 0xd0)
    shll8 r3
    mov r1,r0
    shll2 r0
    add r0,r3
    shll r0
    add r0,r3
    shll r0
    add r0,r3
    mov.l Y_pt,r0
    add r0,r3
    mov #-48,r0
    extu.b r0,r0
    add r0,r3
    mov r2,r0
    cmp/eq #2,r0
    bf sc_d0
    add #32,r3
sc_d0:
    mov.l @r3,r0
    mov.l Y_magic,r3
    cmp/eq r3,r0
    bf sc_put                ; no settings block: BLUE
    mov r1,r3                ; the colour: the synced device entry's byte (+0xa6), as the MK2's getter FUN_09445274
    shll8 r3
    shll2 r3
    mov r1,r0
    shll2 r0
    sub r0,r3                ; p * 0x3fc
    mov r2,r0
    shll2 r0
    add r0,r3
    shll2 r0
    shll r0
    add r0,r3
    shll2 r0
    add r0,r3                ; + s * 0xa4
    mov.l Y_dev,r0
    add r0,r3
    mov #-90,r0
    extu.b r0,r0
    mov.b @(r0,r3),r0
    cmp/eq #3,r0
    bt sc_cv
    cmp/eq #4,r0
    bf sc_put
sc_cv:
    mov r0,r5
sc_put:
    mov r5,r0
    bra sc_out
    nop
sc_own:
    mov.l Y_devset,r0
    mov.b @r0,r0
    extu.b r0,r0             ; own media: the own byte, as it is (the latch's TRKCOLP -> DEVSET_COLOR)
sc_out:
    mov.l @r15+,r5
    mov.l @r15+,r3
    mov.l @r15+,r2
    mov.l @r15+,r1
    rts
    nop
"""
    Y_SEP = f"""Y_wf:
    .long {LL.WF_RETRIG:#x}
Y_dreq:
    .long {LL.DREQ:#x}
"""
a.symbols.update(syms)
a.src("""
    .align 4
; ---- SYNC: entered from the trampoline at 0x08da1ce0 (r0 free, PR dead: the paths into the join all called out before)
sy_hook:
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l r4,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    ; this player's number (FUN_08cfa7d8's rule) -> r10
    mov.l Y_owns,r1
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r1),r0
    cmp/eq #1,r0
    bt sy_alt
    mov.l @r1,r10
    tst r10,r10
    bf sy_have
sy_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r1),r10
sy_have:
    mov #1,r8                ; players 1..4 but this one: USB (3), then SD (2)
sy_pl:
    cmp/eq r10,r8
    bt sy_pn
    bsr sy_one
    mov #3,r9
    bsr sy_one
    mov #2,r9
sy_pn:
    add #1,r8
    mov #4,r0
    cmp/hi r0,r8
    bf sy_pl
    mov #0x11,r8             ; rekordbox 0x11..0x12, slot 4
sy_r1:
    bsr sy_one
    mov #4,r9
    add #1,r8
    mov #0x12,r0
    cmp/hi r0,r8
    bf sy_r1
    mov #0x29,r8             ; rekordbox 0x29..0x2c, slot 4
sy_r2:
    bsr sy_one
    mov #4,r9
    add #1,r8
    mov #0x2c,r0
    cmp/hi r0,r8
    bf sy_r2
""" + SY_WF + """    ; the displaced dispatch: [sp+0x118] (the own number) 1..4 -> its block, else the default; target -> PR
    mova Y_tab,r0
    mov r0,r1
    mov #70,r0
    shll2 r0
    add #56,r0               ; + the 14 saved registers
    mov.l @(r0,r15),r0
    mov #4,r2
    cmp/hi r2,r0
    bt sy_def
    tst r0,r0
    bt sy_def
    shll2 r0
    bra sy_go
    mov.l @(r0,r1),r1
sy_def:
    mov.l @r1,r1
sy_go:
    lds r1,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r4
    mov.l @r15+,r3
    mov.l @r15+,r2
    mov.l @r15+,r1
    mov #70,r0               ; r0 = [sp+0x118] and T exactly as the stock dispatch leaves them at its target
    shll2 r0
    mov.l @(r0,r15),r0
    cmp/eq #1,r0
    bt sy_ret
    cmp/eq #2,r0
    bt sy_ret
    cmp/eq #3,r0
    bt sy_ret
    cmp/eq #4,r0
sy_ret:
    rts
    nop

; sy_one(r8 = player, r9 = slot): the MK2's per-(player, slot) step.  Keeps r8..r10; uses r0..r7, r11, r13.
sy_one:
    mov r8,r11
    shll8 r11
    shll2 r11
    mov r8,r0
    shll2 r0
    sub r0,r11               ; p * 0x3fc
    mov.l Y_dev,r1
    add r11,r1               ; the player's device record
    mov.l @r1,r0             ; +0: present (FUN_08cf44ec)
    tst r0,r0
    bt sy_x
    mov r9,r2
    shll2 r2                 ; s * 4
    mov r2,r0
    shll2 r0
    shll r0                  ; s * 32
    add r0,r2
    shll2 r0                 ; s * 128
    add r0,r2                ; s * 0xa4
    add r1,r2                ; the slot's entry
    mov.l @(8,r2),r0         ; slot state (FUN_08cf48a2)
    cmp/eq #2,r0
    bf sy_x
    mov #-96,r0
    extu.b r0,r0
    mov.l @(r0,r2),r0        ; +0xa0 flags: bit 3 = a settings write to that media is pending (FUN_08cfa7d8)
    tst #8,r0
    bf sy_x
    mov r8,r3                ; the block: PT + p * 0x11c + (slot 2 ? 0xf0 : 0xd0), as the MK2's FUN_094fa41c
    shll8 r3
    mov r8,r0
    shll2 r0
    add r0,r3
    shll r0
    add r0,r3
    shll r0
    add r0,r3                ; p * 0x11c
    mov.l Y_pt,r0
    add r0,r3
    mov #-48,r0
    extu.b r0,r4             ; 0xd0
    mov r9,r0
    cmp/eq #2,r0
    bf sy_d0
    add #32,r4               ; 0xf0
sy_d0:
    add r4,r3                ; the block
    mov.l @r3,r0
    mov.l Y_magic,r1
    cmp/eq r1,r0
    movt r7                  ; r7 = it is a settings block (magic 0x12345678)
    mov #-92,r0
    extu.b r0,r0
    mov r2,r5
    add r0,r5                ; entry +0xa4
    mov #0,r13               ; byte 9 / 10 changed (the MK2's r11)
    tst r7,r7
    bt sy_trk                ; no settings block: the device entry is left alone.  Its byte 8 (+0xa4) is
                             ; the key notation the stock getter FUN_08cfa8f0 returns for that media: a non-settings region
                             ; (a CDJ-3000's second block, a zeroed one) must not change it; with the magic it is the MK2's copy
    mov.b @(8,r3),r0
    mov.b r0,@r5
    mov.b @(9,r3),r0
    mov r0,r4
    mov.b @(1,r5),r0
    cmp/eq r4,r0
    bt sy_b9
    mov #1,r13
    mov r4,r0
    mov.b r0,@(1,r5)
sy_b9:
    mov.b @(10,r3),r0
    mov r0,r4
    mov.b @(2,r5),r0
    cmp/eq r4,r0
    bt sy_b10
    mov #1,r13
    mov r4,r0
    mov.b r0,@(2,r5)
sy_b10:
    mov.b @(11,r3),r0
    mov.b r0,@(3,r5)
sy_trk:
    ; this source's values for a LINK track (computed before the TRK block is looked at): colour 1 / 3 / 4 with the
    ; magic, else BLUE -> r4; playhead 1 / 2 with the magic, else CENTER -> r14
    mov #1,r4
    tst r7,r7
    bt sy_cput
    mov.b @(2,r5),r0
    cmp/eq #3,r0
    bt sy_cv
    cmp/eq #4,r0
    bf sy_cput
sy_cv:
    mov r0,r4
sy_cput:
    mov #1,r14
    tst r7,r7
    bt sy_pput
    mov.b @(13,r3),r0
    cmp/eq #2,r0
    bf sy_pput
    mov #2,r14
sy_pput:
    ; (the race with the latch in the waveform task, same priority) the source check and the TRK stores
    ; as one section with SR.IMASK raised (no interrupt, so no task switch, in between; bounded, no calls), as pre8.py
    .word 0x0c02             ; stc sr,r12
    mov r12,r0
    or #0xf0,r0
    .word 0x400e             ; ldc r0,sr
    mov.l Y_trk,r6
    mov.b @(6,r6),r0
    extu.b r0,r0
    cmp/eq r8,r0             ; the loaded LINK track's source?  (TRKP 0 = own media / none: never a synced player)
    bf sy_xu
    mov.b @(7,r6),r0
    extu.b r0,r0
    cmp/eq r9,r0
    bf sy_xu
    mov r4,r0
    mov.b r0,@(4,r6)         ; TRKCOL
    mov r14,r0
    mov.b r0,@(5,r6)         ; TRKPHO
    tst r13,r13
    bt sy_xu
    mov.l @(8,r6),r0
    add #1,r0
    mov.l r0,@(8,r6)         ; LCHG: the MK2 would post its colour messages here
sy_xu:
    .word 0x4c0e             ; ldc r12,sr: SR as on entry
sy_x:
    rts
    nop

; ---- LATCH (at the waveform task's 0x1000 path 0x08d8ed4a, right
;      after FUN_08cfb526 accepted the descriptor sp+0 (copied from 0x0ba2bc64 at 0x08d8ed18): every valid load request
;      passes here, also the three exits that never reach FUN_08cfa48c (not a rekordbox track, total time unknown, over 60
;      minutes).  Idempotent.  r0 / PR dead at the hook (FUN_08cfb526's result, after calls).)
le_hook:
    mov.l r4,@-r15
    mov r15,r4
    bsr lt_do
    add #4,r4                ; the descriptor = the task's sp+0
    mov.l @r15+,r4
    mov.l Y_b7b0,r13         ; the displaced: r13 = FUN_08d9b7b0, jsr (the DISC-state check), sts fpscr,r1, cmp/eq #4,r0
    jsr @r13
    nop
""" + LE_SETTLE + """    sts fpscr,r1
    cmp/eq #4,r0
    mov.l Y_leback,r0        ; (T kept: mov.l does not touch it; r0 is dead at 0x08d8ed54)
    jmp @r0
    nop

; lt_do(r4 = descriptor {player, slot, type, 0}): keeps every register but r0
lt_do:
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov.l r3,@-r15
    mov.l r5,@-r15
    mov.l r6,@-r15
    mov.l r7,@-r15
    mov.l Y_trk,r6
    mov.b @r4,r0
    extu.b r0,r1             ; source player (0 = own media)
    mov.b @(1,r4),r0
    extu.b r0,r2             ; slot
    tst r1,r1
    bt lt_own
    mov.l Y_owns,r3
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r3),r0
    cmp/eq #1,r0
    bt lt_alt
    mov.l @r3,r0
    tst r0,r0
    bf lt_hv
lt_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r3),r0
lt_hv:
    cmp/eq r1,r0
    bt lt_own
    mov #1,r5                ; a LINK track: BLUE / CENTER unless its source says otherwise                ; BLUE
    mov #1,r7                ; CENTER
    mov #0x44,r0
    cmp/hi r0,r1
    bt lt_put                ; no such player
    mov r2,r0
    cmp/eq #2,r0
    bt lt_s
    cmp/eq #3,r0
    bt lt_s
    cmp/eq #4,r0
    bf lt_put                ; no such slot
lt_s:
    mov r1,r3                ; the block: PT + p * 0x11c + (slot 2 ? 0xf0 : 0xd0)
    shll8 r3
    mov r1,r0
    shll2 r0
    add r0,r3
    shll r0
    add r0,r3
    shll r0
    add r0,r3
    mov.l Y_pt,r0
    add r0,r3
    mov #-48,r0
    extu.b r0,r0
    add r0,r3
    mov r2,r0
    cmp/eq #2,r0
    bf lt_d0
    add #32,r3
lt_d0:
    mov.l @r3,r5
    mov.l Y_magic,r0
    cmp/eq r0,r5
    bf/s lt_put              ; no settings block (an XDJ-1000 MK1, a status subtype < 4, nothing yet): defaults
    mov #1,r5
    mov.b @(13,r3),r0        ; the playhead: block byte 13
    cmp/eq #2,r0
    bf lt_c
    mov #2,r7
lt_c:
    mov r1,r3                ; the colour: the synced device entry's byte (+0xa6), as the MK2's getter FUN_09445274
    shll8 r3
    shll2 r3
    mov r1,r0
    shll2 r0
    sub r0,r3                ; p * 0x3fc
    mov r2,r0
    shll2 r0
    add r0,r3
    shll2 r0
    shll r0
    add r0,r3
    shll2 r0
    add r0,r3                ; + s * 0xa4
    mov.l Y_dev,r0
    add r0,r3
    mov #-90,r0
    extu.b r0,r0
    mov.b @(r0,r3),r0
    cmp/eq #3,r0
    bt lt_cv
    cmp/eq #4,r0
    bf lt_put
lt_cv:
    mov r0,r5
lt_put:
    .word 0x0302             ; stc sr,r3: the TRK block written in one section with SR.IMASK raised
    mov r3,r0
    or #0xf0,r0
    .word 0x400e
    mov r5,r0
    mov.b r0,@(4,r6)         ; TRKCOL (before the pointer moves to it)
    mov r7,r0
    mov.b r0,@(5,r6)         ; TRKPHO
    mov r2,r0
    mov.b r0,@(7,r6)         ; TRKS
    mov r1,r0
    mov.b r0,@(6,r6)         ; TRKP last: the playhead readers take TRKPHO only while TRKP != 0
    mov r6,r0
    add #4,r0
    mov.l r0,@r6             ; TRKCOLP -> TRKCOL
    .word 0x430e
    bra lt_out
    nop
lt_own:
    .word 0x0302
    mov r3,r0
    or #0xf0,r0
    .word 0x400e
    mov #0,r0
    mov.b r0,@(6,r6)         ; TRKP / TRKS: none (first: from here on no reader takes TRKPHO)
    mov.b r0,@(7,r6)
    mov.l Y_devset,r0
    mov.l r0,@r6             ; TRKCOLP -> DEVSET_COLOR (live: a pick shows at once)
    mov #0,r0
    mov.b r0,@(5,r6)         ; TRKPHO 0: the own byte WS (last)
    .word 0x430e
lt_out:
    mov.l @r15+,r7
    mov.l @r15+,r6
    mov.l @r15+,r5
    mov.l @r15+,r3
    mov.l @r15+,r2
    mov.l @r15+,r1
    rts
    nop
""" + SRCCOL + """    .align 4
Y_tab:
    .long LS_T0
    .long LS_T1
    .long LS_T2
    .long LS_T3
    .long LS_T4
Y_owns:
    .long LS_OWNS
Y_dev:
    .long LS_DEV
Y_pt:
    .long LS_PT
Y_magic:
    .long LS_MAGIC
Y_trk:
    .long LS_TRKCOLP
Y_devset:
    .long LS_DEVSET
Y_b7b0:
    .long LS_B7B0
Y_leback:
    .long LS_LEBACK
""" + Y_SEP + """""")
code = a.assemble()
assert CAVE + len(code) <= CAVE_END, f"cave too big ({len(code)}): past the LINK stage's reserve {CAVE_END:#x}"
img[CAVE - B:CAVE - B + len(code)] = code

if not SEPMSG:
    # trampoline at HOOK: mov.l @(1,pc),r0 ; jmp @r0 ; nop ; nop ; .long CAVE
    struct.pack_into('<H', img, HOOK - B + 0, 0xd001)
    struct.pack_into('<H', img, HOOK - B + 2, 0x402b)
    struct.pack_into('<H', img, HOOK - B + 4, 0x0009)
    struct.pack_into('<H', img, HOOK - B + 6, 0x0009)
    struct.pack_into('<I', img, HOOK - B + 8, CAVE)
# LINK track settings: the trampoline at the sync point (12 bytes, literal at +8) and at the latch point
# 0x08d8ed4a (10 bytes: 0x08d8ed4a is 2 mod 4, so `mov.l @(1,pc),r0` finds its literal at +6); r0 is dead at both
assert SY_HOOK % 4 == 0 and LT_HOOK % 4 == 2
struct.pack_into('<4HI', img, SY_HOOK - B, 0xd001, 0x402b, 0x0009, 0x0009, a.labels['sy_hook'])
struct.pack_into('<3HI', img, LT_HOOK - B, 0xd001, 0x402b, 0x0009, a.labels['le_hook'])

SEP_SYMS = {}
if SEPMSG:
    # ============================================================================================================ LINK_SEPMSG=1
    # the far cave: db_pre, h433, ov_rel, cc_wrap and the tag fetch (fetchtag).
    # LINK_FCAVE (environment): its 4 KB page; default the page after the input image (the image grows by 4 KB, as the
    # Colored Waveforms' other far pages)
    assert a.labels['lk_hdr'] == CAVE and a.labels['wf_body'] < a.labels['sy_hook'], "low cave: header, watcher, then the sync"
    assert u32(LL.WF_RETRIG + 0x10) == LL.WF_PTR and u16(LL.WF_RETRIG) & 0xff00 == 0xd000, \
        "the overview stage's wf_retrig entry (build_overview.py, LINK_SEPMSG=1) reads the watcher from WF_PTR"
    assert struct.unpack_from('<3I', img, CAVE - B) == (LL.LNK2, a.labels['srccol'], a.labels['wf_body'])
    assert MYLIST == LL.MYLIST and MYGEN == LL.MYGEN and MYOWNER == LL.D_OWNER
    assert [JOBS[k][3] for k in ('J7', 'J6', 'J5', 'J4')] == [LL.E_PWV7, LL.E_PWV6, LL.E_PWV5, LL.E_PWV4]
    FCAVE = int(os.environ.get('LINK_FCAVE', hex((B + len(img) + 0xfff) & ~0xfff)), 0)
    FCAVE_END = FCAVE + 0x1000
    assert FCAVE % 0x1000 == 0, "LINK_FCAVE: a 4 KB page"
    if len(img) < FCAVE_END - B:
        img += b'\xff' * (FCAVE_END - B - len(img))
    assert set(img[FCAVE - B:FCAVE_END - B]) == {0xff}, "LINK_FCAVE not free"
    assert RGBBUF >= B + len(img), "RGBBUF overlaps the image (with its LINK far page)"
    # ---- the stock places the far cave hooks / calls, asserted
    DISP, DBCTX, R_ALLOC, R_INIT, R_SEND = 0x08b90d64, 0x09815c08, 0x08b7aaba, 0x08b92320, 0x08b923bc
    MBX, WBOX, POST, RCV, RELMPF = 0x09813c00, 0x0a8bcd74, 0x08d8ff54, 0x08cfbd5a, 0x08cfbeac
    KPACK, KID, CSTATE, SLOTMAP, CONN28, CONNGET, CREL = (0x08cfb35a, 0x08cfb37a, 0x08b9dc36, 0x08b9dbb0, 0x08b908a6,
                                                          0x08b90820, 0x08b90946)
    CANCEL, FA48C, DECKBUF = 0x08cf9d10, 0x08cfa48c, 0x0ba29f40
    P_DBLOOP, P_REL, P_CACHE, PUSH_SITE = 0x08b7ab58, 0x08b9da44, 0x08d8f024, 0x08d8f7a2
    PR_OV, PR_C1, PR_C2 = 0x08b9d9f8, 0x08d8ee88, 0x08d8eef6

    def lit_users(pool):
        """every mov.l @(disp,PC) in the image whose literal is the pool word"""
        out = []
        for o in range(0, len(img) - 1, 2):
            w = struct.unpack_from('<H', img, o)[0]
            if w >> 12 == 0xd and (((B + o + 4) & ~3) + (w & 0xff) * 4) == pool:
                out.append(B + o)
        return out
    # the DbCli loop: both dispatcher calls (r4 = the request, @r15) use the one pool word; it frees the request after
    assert u32(P_DBLOOP) == DISP and lit_users(P_DBLOOP) == [0x08b7aa6c, 0x08b7aaa0] and \
        [u16(0x08b7aa6c + 2 * i) for i in range(5)] == [0xd13a, 0x600c, 0x0e96, 0x410b, 0x64f2] and \
        [u16(0x08b7aaa0 + 2 * i) for i in range(3)] == [0xd12d, 0x410b, 0x64f2] and u16(0x08b7aaae) == 0x480b, \
        "the DbCli loop's dispatcher calls (0x08b7aa6c / 0x08b7aaa0 -> FUN_08b90d64, r4 = @r15)"
    # the stock dispatcher's 0x42f case: reply = FUN_08b7aaba(); FUN_08b92320(reply, msg); handler(*0x09815c08, reply, msg)
    assert (u32(0x08b91ac0), u32(0x08b91aa8), u32(0x08b91ad0), u16(0x08b918f8)) == (R_ALLOC, DBCTX, 0x08b9da64, 0xb512), \
        "the dispatcher's 0x42f case (alloc, init bsr 0x08b92320, ctx, FUN_08b9da64)"
    assert [u16(R_ALLOC + 2 * i) for i in range(4)] == [0x4f22, 0x7ffc, 0xd128, 0x65f3] and u32(0x08b7ab60) == 0x09813bf8
    assert [u16(R_INIT + 2 * i) for i in range(4)] == [0x2fc6, 0x2fd6, 0x2fe6, 0x4f22] and u16(0x08b92340) == 0xbe0c, \
        "FUN_08b92320 (reply init; +8 = FUN_08b91f5c(id): an unknown id stays itself)"
    assert [u16(R_SEND + 2 * i) for i in range(4)] == [0x2fd6, 0x2fe6, 0x4f22, 0xd638] and u16(0x08b92402) == 0x5ee5, \
        "FUN_08b923bc (reply send to msg+0x14)"
    # the 0x42f handler FUN_08b9da64, h433's model: key from msg+0x24 / +0x28, type byte 1, id != -1, ctx+0x6c34 state 0x28
    # -> FUN_08b908a6(ctx, player, slotmap) else FUN_08b90820(ctx, &key, slotmap), release FUN_08b90946
    assert (u32(0x08b9db84), u32(0x08b9db8c), u32(0x08b9db90), u32(0x08b9db94), u32(0x08b9db98), u32(0x08b9db9c),
            u32(0x08b9dba8), u32(0x08b9dbac)) == (KPACK, KID, CSTATE, SLOTMAP, CONN28, CONNGET, CREL, R_SEND), \
        "the 0x42f handler FUN_08b9da64's pool"
    assert [u16(0x08b9daac + 2 * i) for i in range(6)] == [0xe06c, 0xd538, 0x4018, 0x7034, 0x450b, 0x04be] and \
        [u16(0x08b9dada + 2 * i) for i in range(11)] == [0x60a3, 0x8828, 0x8b04, 0xd22d, 0x420b, 0x64b3, 0xa004, 0x0009,
                                                          0xd22c, 0x65f3, 0x420b], "the 0x42f handler's connection choice"
    assert [u16(0x08b9daa0 + 2 * i) for i in range(3)] == [0x84f2, 0x026a, 0x8801] and u16(0x08b9dad0) == 0x88ff
    assert [u16(KPACK + 2 * i) for i in range(2)] == [0xe2ff, 0xd67e] and [u16(KID + 2 * i) for i in range(2)] == [0x000b, 0x1451]
    # the 0x4b3 handler FUN_08b9d8de: the connection release at 0x08b9d9f2 (r4 = r13, the connection; r11 = the request;
    # the key at r15 + 0), the only user of the pool word with that return address; it never reads msg+0x2c
    assert u32(P_REL) == CREL and lit_users(P_REL) == [0x08b9d84c, 0x08b9d8b4, 0x08b9d9f2] and \
        [u16(0x08b9d9f2 + 2 * i) for i in range(3)] == [0xd514, 0x450b, 0x64d3] and PR_OV == 0x08b9d9f2 + 6, \
        "the 0x4b3 handler's connection release (pool word 0x08b9da44, jsr at 0x08b9d9f4)"
    assert [u16(0x08b9d8f2), u16(0x08b9d8f6), u16(0x08b9d8f8), u16(0x08b9d8fa), u16(0x08b9d996)] == \
        [0x6b63, 0x6a53, 0x6d43, 0x64f3, 0x6d03] and u16(0x08b9d9c8) == 0x7f0c and u16(0x08b9d938) == 0x8805 and \
        u16(0x08b9d940) == 0x8801 and u32(0x08b9da48) == CONNGET, "the 0x4b3 handler's registers (r11 msg, r13 conn, key at sp)"
    assert not [pc for pc in range(0x08b9d8de, 0x08b9da1c, 2) if u16(pc) & 0xf00f == 0x500b and (u16(pc) >> 4) & 0xf in (6, 11)], \
        "the 0x4b3 handler reads msg+0x2c (the colour flag this stage passes there)"
    # the 0x4b3 post FUN_08d8f5ee: r13 = r4 (the destination buffer) on every path to the post; its pushes
    assert u16(0x08d8f5fe) == 0x6d43 and u16(PUSH_SITE) == 0x2f76 and \
        [u16(0x08d8f790 + 2 * i) for i in range(11)] == [0xe700, 0x2f76, 0x2f76, 0x2f76, 0x2f76, 0x2f76, 0x2f76, 0x2fb6,
                                                          0x2fa6, 0x2f76, 0x2f06] and u16(0x08d8f7ba) == 0xb3cb, \
        "FUN_08d8f5ee's post: [sp] id, [sp+4] = +0x2c (mov.l r7,@-r15 at 0x08d8f7a2)"
    # every halfword with r13 in its Rn field between the entry and the post (stock snapshot): the two writes 0x08d8f626 /
    # 0x08d8f73a (mov.l @(disp,PC),r13) each lead to `bra 0x08d8f83c` (the exit) after their jsr @r13; 0x08d8f640 /
    # 0x08d8f65c are literal-pool data behind the bra at 0x08d8f62e
    _r13w = [(pc, u16(pc)) for pc in range(0x08d8f600, PUSH_SITE, 2) if (u16(pc) >> 8) & 0xf == 13 and u16(pc) >> 12 != 8]
    assert _r13w == [(0x08d8f626, 0xdd04), (0x08d8f62a, 0x4d0b), (0x08d8f640, 0xcdfc), (0x08d8f65c, 0x9d8c),
                     (0x08d8f73a, 0xdd5f), (0x08d8f73e, 0x4d0b)] and u16(0x08d8f62e) == 0xa105 and \
        u16(0x08d8f742) == 0xa07b and u16(0x08d8f630) == 0x7f04, \
        f"r13 = the destination buffer on every path to the post ({[(hex(x), hex(v)) for x, v in _r13w]})"
    # nothing outside FUN_08d8f5ee enters its body before the post: every halfword in 0x08d00000..0x08e00000 outside it that
    # decodes as a branch into it is literal-pool data (stock snapshot: string / pointer words behind a bra), no literal
    _into = [pc for pc in _ls_scan(0x08d8f600, PUSH_SITE + 2, 0x08d00000, 0x08e00000) if not 0x08d8f5ee <= pc < 0x08d8f84c]
    assert _into == [0x08d8eac0, 0x08d8f044, 0x08d8f8ec, 0x08d8fb4c, 0x08d8fb78, 0x08d90692, 0x08d9069a, 0x08d906a2,
                     0x08d906a6], f"a branch into FUN_08d8f5ee's body from outside it ({[hex(x) for x in _into]})"
    assert lit_users(0x08d8df78) == [0x08d8ddba] and u32(0x08d8df74) == DECKBUF and u16(0x08d8ddb6) == 0x64b3 and \
        u32(0x08da8538) == 0x0ba348ec and u32(0x08da853c) == 0x08d8f5ee and u16(0x08da8344) == 0x64b3, \
        "the two 0x4b3 posts: the deck's (r4 = 0x0ba29f40) and the browse preview's (r4 = 0x0ba348ec)"
    # the waveform task's two cache-check calls (PR 0x08d8ee88 / 0x08d8eef6, r4 = r15 = the descriptor) and the blue 0x42f
    assert u32(P_CACHE) == FA48C and [u16(a_) for a_ in (0x08d8ee84, 0x08d8ee86, 0x08d8eef2, 0x08d8eef4)] == \
        [0x410b, 0x64f3, 0x410b, 0x64f3] and PR_C1 == 0x08d8ee88 and PR_C2 == 0x08d8eef6 and u32(0x08d8f028) == CANCEL
    assert [u16(CANCEL + 2 * i) for i in range(5)] == [0xd605, 0xe018, 0x4018, 0x7058, 0x000b], "FUN_08cf9d10 (cancel getter)"
    # the 0x42f post FUN_08d8f84c: post(id, *MBX, *WBOX, r7 = key word 0, [sp] id, 9 zeros), rcv FUN_08cfbd5a(*WBOX, sp),
    # reply 0x13b6, release FUN_08cfbeac(@(24,reply), reply) -- cc_wrap's 0x433 the same way
    assert (u32(0x08d8fb48), u32(0x08d8f8c4), u32(0x08d8fb4c), u32(0x08d8fb68)) == (MBX, WBOX, RCV, RELMPF) and \
        u16(0x08d8f94e) == 0xb301 and u16(0x08d8f950) == 0x742f, "the 0x42f post (FUN_08d8ff54, rcv, release)"
    assert [u16(POST + 2 * i) for i in range(3)] == [0x2fa6, 0x2fb6, 0x2fc6] and u16(0x08d8ffe6) == 0x17d5 and \
        u16(0x08d8fffe) == 0x15c9 and u16(0x08d90002) == 0x171a and u16(0x08d90008) == 0x1c4b and u16(0x08d900ae) == 0xe001, \
        "FUN_08d8ff54: +0x14 = r6 (the reply box), +0x24 = r7, +0x28 = [sp], +0x2c = [sp+4]; 1 = posted"
    assert [u16(RCV + 2 * i) for i in range(3)] == [0xd23f, 0x422b, 0xe6ff] and u16(RELMPF) == 0x2448
    # a reply id 0x13b8 nobody else maps: FUN_08b91f5c(0x433) is 0x433 (no case), our reply sets 0x13b8 itself
    SEP_SRC = f"""
; ---- db_pre (pool word 0x08b7ab58): r4 = the DbCli request.  A 0x433 from the waveform task (its reply box, mode 3 / 4)
; -> reply = FUN_08b7aaba(), FUN_08b92320(reply, msg), h433(*0x09815c08, reply, msg), as the stock dispatcher's cases;
; anything else -> the stock dispatcher FUN_08b90d64 (r4, PR as the loop's).  Returns 0 (the loop ignores it).
db_pre:
    mov.l @(8,r4),r0
    mov.l P_433,r1
    cmp/eq r1,r0
    bf dp_disp
    mov.l @(44,r4),r0          ; +0x2c the colour mode
    cmp/eq #3,r0
    bt dp_g
    cmp/eq #4,r0
    bf dp_disp
dp_g:
    mov.l @(20,r4),r0          ; +0x14 the reply box
    mov.l P_wbox,r1
    mov.l @r1,r1
    cmp/eq r1,r0
    bf dp_disp
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov r4,r8
""" + fpx("r1", "r2", "D_fmask") + """    mov.l P_ralloc,r0
    jsr @r0
    nop
    tst r0,r0
    bt dp_out                  ; no reply block (the pool's wait failed): nothing to answer with
    mov r0,r9
""" + fpx("r1", "r2", "D_fmask") + """    mov r9,r4
    mov.l P_rinit,r0
    jsr @r0
    mov r8,r5
""" + fpx("r1", "r2", "D_fmask") + """    mov.l P_dbctx,r4
    mov.l @r4,r4
    mov r9,r5
    bsr h433
    mov r8,r6
dp_out:
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    mov #0,r0
dp_disp:
    mov.l P_disp,r0
    jmp @r0
    nop

""" + f"""    .align 4
D_fmask:
    .long 0xffe7ffff
P_433:
    .long 0x433
P_wbox:
    .long {WBOX:#x}
P_ralloc:
    .long {R_ALLOC:#x}
P_rinit:
    .long {R_INIT:#x}
P_dbctx:
    .long {DBCTX:#x}
P_disp:
    .long {DISP:#x}

""" + """; ---- h433(r4 = ctx, r5 = reply, r6 = request {+0x24 key word 0, +0x28 id, +0x2c mode}): the XDJ-1000MK2's FUN_092cc320
; (its 0x433 handler, PWV5 = FUN_092cbcc8), cloned from the 700's 0x42f handler FUN_08b9da64 (key, bails, connection,
; release).  CLAIM the D group (one SR.IMASK section: state 0, owner key word 0 then the id, mode, PWV7 + PWV5 entries
; zero, MYGEN + 1), fetch (mode 3: PWV5; mode 4: PWV7, PWV5 only when PWV7 failed and the link did not), PUBLISH (state 4,
; MYGEN + 1) on every path, reply {{+8 0x13b8, +0x24 / +0x28 the key, +0x2c the bits (1 PWV5, 4 PWV7, 0 none: the MK2's
; null 'try blue'), +0x30 the mode}}.
h433:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    add #-8,r15                ; the key {{word 0, id}}, as FUN_08b9da64's sp+0
    mov r4,r11
    mov r5,r13
    mov r6,r12
""" + fpx("r1", "r2", "H_fmask") + """    mov r15,r4
    mov.l @(36,r12),r5
    mov.l P_kpack,r0
    jsr @r0
    nop
""" + fpx("r1", "r2", "H_fmask") + """    mov r15,r4
    mov.l @(40,r12),r5
    mov.l P_kid,r0
    jsr @r0
    nop
    mov.l @r15,r9              ; r9 = key word 0
    mov.l @(4,r15),r10         ; r10 = the id
    mov.l @(44,r12),r8         ; r8 = the mode (3 / 4: db_pre)
    .word 0x0302               ; stc sr,r3
    mov r3,r0
    or #0xf0,r0
    .word 0x400e               ; ldc r0,sr: the claim in one section (no task switch in between)
    mov.l P_mylist,r1
    mov #0,r0
    mov.l r0,@r1               ; D_STATE 0: claimed (this key's fetch runs: findtag answers pending)
    mov.l r0,@(4,r1)           ; the PWV7 entry
    mov.l r0,@(8,r1)
    mov.l r0,@(12,r1)
    mov.l r0,@(16,r1)
    mov.l r0,@(36,r1)          ; the PWV5 entry
    mov.l r0,@(40,r1)
    mov.l r0,@(44,r1)
    mov.l r0,@(48,r1)
    mov r1,r2
    add #""" + f"{LL.D_OWNER - LL.MYLIST}" + """,r2
    mov.l r9,@(4,r2)           ; D_OWNER key word 0 first (a reader that sees the id sees its source)
    mov.l r10,@r2              ; D_OWNER the id
    mov.l r8,@(""" + f"{LL.D_MODE - LL.D_OWNER}" + """,r2)    ; D_MODE
    add #""" + f"{LL.MYGEN - LL.MYLIST}" + """,r1
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1               ; MYGEN + 1 (a fetch starts)
    .word 0x430e               ; ldc r3,sr
    mov #0,r14                 ; the reply's colour bits
    mov.b @(2,r15),r0
    cmp/eq #1,r0
    bf h_pub                   ; not a rekordbox track (FUN_08b9da64's first bail)
    mov r10,r0
    cmp/eq #-1,r0
    bt h_pub                   ; no id (its second)
""" + fpx("r1", "r2", "H_fmask") + """    mov #108,r0
    shll8 r0
    add #52,r0                 ; ctx + 0x6c34
    mov.l @(r0,r11),r4
    mov.l P_cstate,r0
    jsr @r0
    nop
    mov r0,r14                 ; (the state, for the choice below)
""" + fpx("r1", "r2", "H_fmask") + """    mov.b @(1,r15),r0
    mov r0,r4                  ; the slot byte, as FUN_08b9da64 passes it
    mov.l P_slotmap,r0
    jsr @r0
    nop
    mov r0,r6
""" + fpx("r1", "r2", "H_fmask") + """    mov r14,r0
    cmp/eq #40,r0
    bf h_c2
    mov.b @r15,r5
    extu.b r5,r5               ; FUN_08b908a6(ctx, the player, the slot)
    mov.l P_conn28,r0
    jsr @r0
    mov r11,r4
    bra h_c3
    nop
h_c2:
    mov r15,r5                 ; FUN_08b90820(ctx, &key, the slot)
    mov.l P_connget,r0
    jsr @r0
    mov r11,r4
h_c3:
    mov #0,r14
    tst r0,r0
    bt h_pub                   ; no connection: published empty (the MK2's null reply)
    mov r0,r11                 ; r11 = the connection's context from here
    bsr f_open
    nop
    bt h_rel                   ; the 0x2b04 wrapper's own bails (ctx+8, id, connection, link ready): nothing asked
    mov r8,r0
    cmp/eq #4,r0
    bt h_m4
    mov.l P_j5,r4
    mov.l P_buf5,r5
    bsr ftc
    nop                        ; no PC-relative load in a delay slot: SH-4 slot illegal instruction (EXPEVT 0x1a0)
    tst r0,r0
    bt h_rel
    bra h_rel
    mov #1,r14
h_m4:
    mov.l P_j7,r4
    mov.l P_buf7,r5
    bsr ftc
    nop                        ; no PC-relative load in a delay slot: SH-4 slot illegal instruction (EXPEVT 0x1a0)
    tst r0,r0
    bt h_fb
    bra h_rel
    mov #4,r14
h_fb:
    mov.l P_scr,r1             ; PWV7 failed: the RGB detail (3Band -> RGB -> blue), unless the link failed
    mov.l @(0x38,r1),r0
    tst r0,r0
    bf h_rel
    mov.l P_j5,r4
    mov.l P_buf5,r5
    bsr ftc
    nop                        ; no PC-relative load in a delay slot: SH-4 slot illegal instruction (EXPEVT 0x1a0)
    tst r0,r0
    bt h_rel
    mov #1,r14
h_rel:
""" + fpx("r1", "r2", "H_fmask") + """    mov r11,r4
    mov.l P_crel,r0
    jsr @r0
    nop
h_pub:
    mov.l P_mylist,r1          ; PUBLISH: the entries are in (fetchtag); state 4 makes them visible
    mov #4,r0
    mov.l r0,@r1
    add #""" + f"{LL.MYGEN - LL.MYLIST}" + """,r1
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1               ; MYGEN + 1
    mov.l P_13b8,r0
    mov.l r0,@(8,r13)          ; the reply: 0x13b8 (the MK2's)
    mov.l @(36,r12),r0
    mov.l r0,@(36,r13)
    mov.l @(40,r12),r0
    mov.l r0,@(40,r13)
    mov.l r14,@(44,r13)
    mov.l r8,@(48,r13)
""" + fpx("r1", "r2", "H_fmask") + """    mov r13,r4
    mov.l P_rsend,r0
    jsr @r0
    mov r12,r5
    add #8,r15
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    mov #0,r0

; f_open(r11 = the connection's context, r10 = the id) -> T = 1: nothing can be asked.  The stock wrapper's bail
; checks in its order (ctx+8, the id, conn = *ctx, F_READY(conn)); sets fetchtag's locals SCR +0x20 ctx, +0x24 id,
; +0x2c conn, +0x38 link failure 0.  Uses r0..r7.
f_open:
    sts.l pr,@-r15
    mov.l P_scr,r1
    mov.l r11,@(0x20,r1)
    mov.l r10,@(0x24,r1)
    mov #0,r0
    mov.l r0,@(0x38,r1)
    mov.l @(8,r11),r0
    tst r0,r0
    bt fo_no
    tst r10,r10
    bt fo_no
    mov.l @r11,r4
    tst r4,r4
    bt fo_no
    mov.l r4,@(0x2c,r1)
""" + fpx("r2", "r3", "H_fmask") + """    mov.l P_ready,r0
    jsr @r0
    nop
    lds.l @r15+,pr
    rts
    tst r0,r0                  ; not ready: T = 1
fo_no:
    lds.l @r15+,pr
    rts
    sett

; ftc(r4 = job, r5 = destination) -> r0 = fetchtag's result; keeps r8..r14 (fetchtag uses r8..r13 as its own)
ftc:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    bsr fetchtag
    nop
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop

""" + f"""    .align 4
H_fmask:
    .long 0xffe7ffff
P_13b8:
    .long 0x13b8
P_rsend:
    .long {R_SEND:#x}
P_kpack:
    .long {KPACK:#x}
P_kid:
    .long {KID:#x}
P_cstate:
    .long {CSTATE:#x}
P_slotmap:
    .long {SLOTMAP:#x}
P_conn28:
    .long {CONN28:#x}
P_connget:
    .long {CONNGET:#x}
P_crel:
    .long {CREL:#x}
P_mylist:
    .long {MYLIST:#x}
P_scr:
    .long {SCR:#x}
P_ready:
    .long {F_READY:#x}
P_j5:
    .long J5
P_j7:
    .long J7
P_buf5:
    .long {RGBBUF:#x}
P_buf7:
    .long {LAY[PWV7][0]:#x}

""" + """; ---- ov_rel (pool word 0x08b9da44 = FUN_08b90946, the connection release; r4 = the connection's context): at the deck
; 0x4b3's release (PR 0x08b9d9f8: the 0x4b3 handler FUN_08b9d8de after its blue preview 0x2004; r11 = the request with
; +0x2c = the deck's buffer 0x0ba29f40; not slot 1 = CD) the XDJ-1000MK2's FUN_092cb89e PWV4 branch on the same connection:
; CLAIM the O group (state 0, owner, O_MODE = 4 when the source media is 3Band (srccol) else 1, PWV4 + PWV6 entries zero,
; MYGEN + 1), PWV4 (+ PWV6 for mode 4, unless the link failed), PUBLISH; then (and at every other use) the stock release.
ov_rel:
    sts pr,r0
    mov.l O_pr,r1
    cmp/eq r1,r0
    bf or_tail
    mov.l @(44,r11),r0
    mov.l O_deckbuf,r1
    cmp/eq r1,r0
    bf or_tail                 ; the browse preview's 0x4b3 (or another): stock
    mov.b @(1,r15),r0
    cmp/eq #1,r0
    bt or_tail                 ; CD: no rekordbox database (the MK2 asks PWV4 only from a database)
    mov r15,r1                 ; the 0x4b3 handler's frame: its key at +0 (word 0) / +4 (the id)
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts fpscr,r0
    mov.l r0,@-r15             ; FPSCR as the stock call left it, for the stock release
    mov r1,r12
    mov r4,r11                 ; r11 = the connection's context
    mov.l @r12,r9              ; key word 0
    mov.l @(4,r12),r10         ; the id
    mov.l O_srccol,r0
    jsr @r0
    mov r12,r4                 ; the source media's colour
    mov #1,r8
    cmp/eq #4,r0
    bf or_m
    mov #4,r8                  ; 3Band source: PWV4 + PWV6
or_m:
    .word 0x0302               ; stc sr,r3
    mov r3,r0
    or #0xf0,r0
    .word 0x400e
    mov.l O_mylist,r1
    mov #0,r0
    mov.l r0,@(20,r1)          ; the PWV6 entry
    mov.l r0,@(24,r1)
    mov.l r0,@(28,r1)
    mov.l r0,@(32,r1)
    mov.l r0,@(52,r1)          ; the PWV4 entry
    mov.l r0,@(56,r1)
    mov.l r0,@(60,r1)
    mov r1,r2
    add #""" + f"{LL.E_PWV4 + 12 - LL.MYLIST}" + """,r2
    mov.l r0,@r2               ; (the PWV4 entry's last word)
    add #""" + f"{LL.O_STATE - LL.E_PWV4 - 12}" + """,r2
    mov.l r0,@r2               ; O_STATE 0: claimed
    mov.l r9,@(""" + f"{LL.O_OWNER + 4 - LL.O_STATE}" + """,r2)     ; O_OWNER key word 0 first
    mov.l r10,@(""" + f"{LL.O_OWNER - LL.O_STATE}" + """,r2)    ; then the id
    mov.l r8,@(""" + f"{LL.O_MODE - LL.O_STATE}" + """,r2)     ; O_MODE
    add #""" + f"{LL.MYGEN - LL.MYLIST}" + """,r1
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1               ; MYGEN + 1
    .word 0x430e               ; ldc r3,sr
    mov.b @(2,r12),r0
    cmp/eq #1,r0
    bf or_pub                  ; not a rekordbox track: nothing to ask
    bsr f_open
    nop
    bt or_pub
    mov.l O_j4,r4
    mov.l O_buf4,r5            ; PWV4 (asked even when the blue preview failed, as the MK2)
    bsr ftc
    nop                        ; no PC-relative load in a delay slot: SH-4 slot illegal instruction (EXPEVT 0x1a0)
    mov r8,r0
    cmp/eq #4,r0
    bf or_pub
    mov.l O_scr,r1
    mov.l @(0x38,r1),r0
    tst r0,r0
    bf or_pub                  ; the link failed
    mov.l O_j6,r4
    mov.l O_buf6,r5
    bsr ftc
    nop                        ; no PC-relative load in a delay slot: SH-4 slot illegal instruction (EXPEVT 0x1a0)
or_pub:
    mov.l O_mylist,r1
    mov r1,r2
    add #""" + f"{LL.O_STATE - LL.MYLIST}" + """,r2
    mov #4,r0
    mov.l r0,@r2               ; O_STATE 4: published
    add #""" + f"{LL.MYGEN - LL.MYLIST}" + """,r1
    mov.l @r1,r0
    add #1,r0
    mov.l r0,@r1
    mov.l @r15+,r0
    lds r0,fpscr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r4
    lds.l @r15+,pr
or_tail:
    mov.l O_rel,r0
    jmp @r0
    nop

""" + f"""    .align 4
O_pr:
    .long {PR_OV:#x}
O_deckbuf:
    .long {DECKBUF:#x}
O_srccol:
    .long {a.labels['srccol']:#x}
O_mylist:
    .long {MYLIST:#x}
O_scr:
    .long {SCR:#x}
O_j4:
    .long J4
O_j6:
    .long J6
O_buf4:
    .long {RGBBUF + LL.CAP5:#x}
O_buf6:
    .long {LAY[PWV6][0]:#x}
O_rel:
    .long {CREL:#x}

""" + """; ---- cc_wrap (pool word 0x08d8f024 = FUN_08cfa48c, the waveform task's cache check; r4 = the descriptor = its sp): at the
; first call (PR 0x08d8ee88) the twin of the XDJ-1000MK2's FUN_094ea98a colour branch, then the stock check; at the second
; (0x08d8eef6) the stock check alone.  DDEC = the key (wf_body may retrigger from now on); wanted = *TRKCOLP (the latch
; has just set it); 3 / 4, not cancelled (FUN_08cf9d10, the stock's own next check), not held (the D group = this key in
; this colour, published, its main tag present: a same-track reload) -> post 0x433 {{key, wanted}} to DbCli, wait for the
; reply, release it.  Decided without a fetch (or not posted / no reply) -> a retrigger for this key is SETTLED.
; The held test (= the MK2's colour-aware cache check FUN_094ea048) comes BEFORE the
; cancel test, as on the MK2; cancelled and not held -> no stock cache check at all (r0 = 0: the MK2 builds nothing from a
; colour cache miss; the stock check would build the request from a cached BLUE entry), cancelled and held -> the stock
; check (the MK2's colour cache hit).  Cancelled -> DREQ = (key, wanted | SETTLED).  The reply must carry id 0x13b8
; (h433's, which the MK2 checks); another id is released (the stock 0x42f's rule for a wrong id) and the decision settled
; without colour.  Deviation (reason: no clean exit on the 700): the MK2 returns 0 there and builds no detail at all; the
; 700 continues to its stock blue detail.  A wrong id only comes from the shared reply box *WBOX (the browse preview's
; FUN_08d8f5ee waits on it as well), a pre-existing stock race class.
; The stock blue 0x42f (-> 0x2904) still follows on every uncached load, also after a colour reply (the MK2 posts its blue
; 0x432 only after a null 0x433 reply): the 700's PWV3 pipeline needs it, as the code shows:
; the request the renderers draw (WF_REQ, its +0xc = the PWV3 object) is built only by
; FUN_08dc7b36 from a COMPLETE cache entry (FUN_08cfa48c: entry +0x10 == 1); on an uncached load that entry is filled
; from the 0x42f fetch (0x08d8eea2 bsr FUN_08d8f84c, then FUN_08d907e4) before the second cache check (0x08d8eef2) builds;
; every colour renderer draws column for column against that PWV3 object (build_rgb.py: count = PWV3 count +- NEAR, the
; cache key = request +8 / the PWV3 object; build_overview.py the same) and past its copied size falls back to it.  No
; 0x42f = no request = no detail at all.  Kept (the ~59 KB extra per load is the price of the 700's blue-based pipeline).
cc_wrap:
    sts pr,r0
    mov.l C_pr1,r1
    cmp/eq r1,r0
    bt cw_go
    mov.l C_fa48c,r0
    jmp @r0
    nop
cw_go:
    sts.l pr,@-r15
    mov.l r4,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    add #-4,r15                ; the reply pointer
    mov r4,r8
    mov.l @r8,r9               ; key word 0
    mov.l @(4,r8),r10          ; the id
    .word 0x0302
    mov r3,r0
    or #0xf0,r0
    .word 0x400e
    mov.l C_ddec,r1
    mov.l r9,@(4,r1)           ; DDEC: key word 0, then the id
    mov.l r10,@r1
    .word 0x430e
    mov.l C_trk,r0
    mov.l @r0,r0
    mov.b @r0,r0
    extu.b r0,r11              ; wanted
    mov r11,r0
    cmp/eq #3,r0
    bt cw_c
    cmp/eq #4,r0
    bf cw_settle               ; BLUE: no colour detail (the MK2 posts 0x432 alone)
cw_c:
    ; the XDJ-1000MK2's order: its colour-aware cache check (FUN_094ea048(desc, colour))
    ; comes first, then the cancel test (FUN_094ea050), then FUN_094ea98a (cancel again, then 0x433).  Here 'held' is that
    ; colour cache check (the D group = this key in this colour, published, its main tag), r8 = 1 when held (r8 is free
    ; from here: the descriptor is back in r4 from the stack at the tail)
    mov #0,r8
    mov.l C_my,r1              ; held?  D group: published, this key, this colour, its main tag
    mov.l @r1,r0
    tst r0,r0
    bt cw_cx
    mov r1,r2
    add #""" + f"{LL.D_OWNER - LL.MYLIST}" + """,r2
    mov.l @r2,r0
    cmp/eq r10,r0
    bf cw_cx
    mov.l @(4,r2),r0
    cmp/eq r9,r0
    bf cw_cx
    mov.l @(8,r2),r0
    cmp/eq r11,r0
    bf cw_cx
    mov r11,r0
    cmp/eq #4,r0
    bt cw_h7
    mov.l @(""" + f"{LL.E_PWV5 + 4 - LL.MYLIST}" + """,r1),r0
    mov.l C_pwv5,r2
    bra cw_h
    nop                        ; no PC-relative load in a delay slot: SH-4 slot illegal instruction (EXPEVT 0x1a0)
cw_h7:
    mov.l @(""" + f"{LL.E_PWV7 + 4 - LL.MYLIST}" + """,r1),r0
    mov.l C_pwv7,r2
cw_h:
    cmp/eq r2,r0
    movt r8                    ; held
cw_cx:
""" + fpx("r1", "r2", "C_fmask") + """    mov.l C_cancel,r0
    jsr @r0
    nop
    cmp/eq #1,r0
    bt cw_cancel               ; cancelled
    tst r8,r8
    bf cw_settle               ; held: nothing to ask
    bra cw_post
    nop
cw_cancel:
    ; cancelled (the stock's 'ejecting' flag): DREQ = (key, wanted | SETTLED), whatever it
    ; held, in one SR.IMASK section -- wf_body sees this (key, colour) as decided and fires no spare 0x1000 run, findtag
    ; sees no outstanding retrigger (also when DREQ did not name the key before)
    .word 0x0302               ; stc sr,r3
    mov r3,r0
    or #0xf0,r0
    .word 0x400e               ; ldc r0,sr
    mov.l C_dreq,r1
    mov #3,r2
    shll8 r2
    or r11,r2                  ; wanted | SETTLED (0x100) | RETRY (0x200): a cancelled decision earns no
                               ; automatic retry (else the watcher's F3' retry would meet the cancel again and again)
    mov.l r2,@(8,r1)
    mov.l r9,@(4,r1)
    mov.l r10,@r1
    .word 0x430e               ; ldc r3,sr
    tst r8,r8
    bf cw_tail                 ; held = the MK2's colour cache hit: the stock cache check (it builds from the cache; the
                               ; stock's own cancel test right after it then ends the load, as the MK2's caller does)
    ; not held = the MK2's colour cache miss: FUN_094ea98a returns 0 at its cancel test and nothing is built.  The
    ; stock cache check would build the request from a cached BLUE entry here: it is skipped, cc_wrap answers 'not cached'
    ; (r0 = 0) and the stock's cancel test right after the call (0x08d8ee90) ends the load without a request.
    add #4,r15
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r4
    lds.l @r15+,pr
    rts
    mov #0,r0
cw_post:
    mov #0,r0
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r0,@-r15
    mov.l r11,@-r15            ; [sp+4] -> +0x2c: the mode
    mov.l r10,@-r15            ; [sp]   -> +0x28: the id
""" + fpx("r1", "r2", "C_fmask") + """    mov.l C_433,r4
    mov.l C_mbx,r5
    mov.l @r5,r5
    mov.l C_wbox,r6
    mov.l @r6,r6
    mov r9,r7                  ; +0x24: key word 0
    mov.l C_post,r0
    jsr @r0
    nop
    add #40,r15
    tst r0,r0
    bt cw_settle               ; not posted: no reply to wait for
""" + fpx("r1", "r2", "C_fmask") + """    mov.l C_wbox,r4
    mov.l @r4,r4
    mov r15,r5
    mov.l C_rcv,r0
    jsr @r0
    nop
    tst r0,r0
    bf cw_settle               ; no reply
""" + fpx("r1", "r2", "C_fmask") + """    mov.l @r15,r5              ; (the reply's +0x2c bits: the tags are in MYLIST already)
    mov.l @(8,r5),r0           ; the reply's id: 0x13b8 = h433's (the MK2's FUN_094ea98a
    mov.l C_13b8,r1            ; checks it); *WBOX is shared (the browse preview's FUN_08d8f5ee waits on it too)
    cmp/eq r1,r0
    movt r8                    ; 1 = the 0x433's reply
    mov.l @(44,r5),r0          ; (F2) its bits +0x2c (1 PWV5 / 4 PWV7): 0 = nothing fetched (the MK2's null
    tst r0,r0                  ; reply, 'try blue') -> decided without colour: cw_settle, so DREQ (key, colour | SETTLED)
    bf cw_bits                 ; tells the watcher (F1 / F3') that this change event's fetch came back empty, and findtag
    mov #0,r8                  ; answers absent, not pending
cw_bits:
    mov.l @(24,r5),r4
    mov.l C_relmpf,r0
    jsr @r0                    ; released either way: the block came out of the mailbox, as the stock 0x42f releases a
    nop                        ; reply of a wrong id (0x08d8f9e0 -> 0x08d8f9f0)
    tst r8,r8
    bt cw_settle               ; another id: decided without colour (the MK2 returns 0 here, see the comment above)
    bra cw_tail
    nop
cw_settle:
    mov.l C_dreq,r1            ; DREQ of this key: SETTLED (findtag no longer answers pending for it)
    mov.l @r1,r0
    cmp/eq r10,r0
    bf cw_tail
    mov.l @(4,r1),r0
    cmp/eq r9,r0
    bf cw_tail
    mov.l @(8,r1),r0
    mov #1,r2
    shll8 r2
    or r2,r0
    mov.l r0,@(8,r1)
cw_tail:
    add #4,r15
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r4
    lds.l @r15+,pr
""" + fpx("r1", "r2", "C_fmask") + """    mov.l C_fa48c,r0
    jmp @r0                    ; the stock cache check (r4 = the descriptor, PR = 0x08d8ee88)
    nop

""" + f"""    .align 4
C_fmask:
    .long 0xffe7ffff
C_pr1:
    .long {PR_C1:#x}
C_fa48c:
    .long {FA48C:#x}
C_ddec:
    .long {LL.DDEC:#x}
C_dreq:
    .long {LL.DREQ:#x}
C_trk:
    .long {LL.TRKCOLP:#x}
C_my:
    .long {MYLIST:#x}
C_cancel:
    .long {CANCEL:#x}
C_pwv5:
    .long {LL.PWV5:#x}
C_pwv7:
    .long {LL.PWV7:#x}
C_13b8:
    .long 0x13b8
C_433:
    .long 0x433
C_mbx:
    .long {MBX:#x}
C_wbox:
    .long {WBOX:#x}
C_post:
    .long {POST:#x}
C_rcv:
    .long {RCV:#x}
C_relmpf:
    .long {RELMPF:#x}

""" + """""" + FETCH_SRC + f"""
    .align 4
L_fmask:
    .long 0xffe7ffff
L_scr:
    .long {SCR:#x}
L_lenmax:
    .long 0x01000000
L_ramlo:
    .long {RAMLO:#x}
L_alloc:
    .long {F_ALLOC:#x}
L_build:
    .long {F_BUILD:#x}
L_send:
    .long {F_SEND:#x}
L_wait:
    .long {F_WAIT:#x}
L_free:
    .long {F_FREE:#x}
J7:
    .long {LL.PWV7:#x}
    .long {EXT2:#x}
    .long {LAY[PWV7][1]:#x}
    .long {LL.E_PWV7:#x}
    .long 3
J6:
    .long {LL.PWV6:#x}
    .long {EXT2:#x}
    .long {LL.CAP6:#x}
    .long {LL.E_PWV6:#x}
    .long 3
J5:
    .long {LL.PWV5:#x}
    .long {EXT:#x}
    .long {LL.CAP5:#x}
    .long {LL.E_PWV5:#x}
    .long 2
J4:
    .long {LL.PWV4:#x}
    .long {EXT:#x}
    .long {LL.CAP4:#x}
    .long {LL.E_PWV4:#x}
    .long 6
"""
    assert (JOBS['J5'][2], JOBS['J4'][2], JOBS['J7'][2], JOBS['J6'][2]) == (LL.CAP5, LL.CAP4, LL.CAP7, LL.CAP6)
    assert (LAY[PWV5][1], LAY[PWV4][1], LAY[PWV6][1]) == (LL.CAP5, LL.CAP4, LL.CAP6)
    # ======================================================================================================== C2-lite
    # (LINK_C2, linklayout.py) c2_init on the boot pool word, the patch table, the tag guard; LINK_C2_READOUT
    # (a test build only): the pool readout in UTILITY > VERSION No.
    C2_SITES = {}
    if C2:
        LITIDX = {}
        for _o in range(0, len(img) - 1, 2):          # one pass: every mov.l @(disp,PC) literal -> its loads
            _w = img[_o] | img[_o + 1] << 8
            if _w >> 12 == 0xd:
                LITIDX.setdefault(((B + _o + 4) & ~3) + (_w & 0xff) * 4, []).append(B + _o)
        # the boot pool word: the stock pool creation, its only load 0x08cb87d2 (jsr @r2 at 0x08cb87d6, the init sequence)
        assert u32(LL.EDB_CREATE_POOL) == LL.EDB_CREATE and LITIDX.get(LL.EDB_CREATE_POOL) == [LL.EDB_CREATE_LOAD] and \
            u16(LL.EDB_CREATE_LOAD) == 0xd267 and u16(LL.EDB_CREATE_LOAD + 4) == 0x420b and \
            [a for a in range(0, len(img) - 3, 4) if struct.unpack_from('<I', img, a)[0] == LL.EDB_CREATE] == \
            [LL.EDB_CREATE_POOL - B], "the edb pool creation: one pool word 0x08cb8970, one load 0x08cb87d2 (jsr @r2)"
        assert [u16(LL.EDB_CREATE + 2 * i) for i in range(4)] == [0x2fd6, 0x2fe6, 0x4f22, 0x7ff0] and \
            u32(0x08c52ab4) == 0x0a4fbad8 and u32(0x08c52abc) == LL.EDB_POOL and u32(LL.EDB_MM_POOL) == LL.EDB_MM_ALLOC and \
            [u16(LL.EDB_MM_ALLOC + 2 * i) for i in range(6)] == [0x2fd6, 0x2fe6, 0x4f22, 0x5246, 0x6d53, 0xd687] and \
            u32(0x08ceeecc) == LL.INIT_WORD, "edbmalloc / MM_alloc (pool 0x0a4fbae4, 'INIT' at +0x18)"
        assert u32(0x08c54d84) == 0x08c52942 and u16(LL.EDB_FREE_THUNK) == 0xd204, "edbfree thunk"
        # the tag guard's site: FUN_08d02e18's memset pool word, its two loads (the unchecked first copy at 0x08d03210 ->
        # jsr @r9 at 0x08d0322c, return 0x08d03230; the checked realloc path 0x08d03278), the function's error exit
        assert u32(LL.TG_MEMSET_POOL) == LL.TG_MEMSET and tuple(LITIDX.get(LL.TG_MEMSET_POOL, [])) == LL.TG_USERS, \
            "FUN_08d02e18's memset pool word 0x08d033d8 (loads 0x08d03210, 0x08d03278)"
        assert hashlib.sha256(img[0x08d0320c - B:0x08d03232 - B]).hexdigest() == \
            hashlib.sha256(bytes.fromhex(TG_PATH1)).hexdigest() and u32(0x08d033d4) == LL.EDB_MALLOC, \
            "FUN_08d02e18's first tag copy 0x08d0320c..0x08d03232 (edbmalloc, memset without a NULL check)"
        assert [u16(LL.TG_ERR + 2 * i) for i in range(2)] == [0xa003, 0xecff] and \
            hashlib.sha256(img[0x08d03384 - B:0x08d033c8 - B]).hexdigest() == TG_EXIT_SHA, \
            "FUN_08d02e18's error exit 0x08d0337e (bra 0x08d03388; mov #-1,r12) .. rts"
        # the patch words: s04's two refresh descriptors {CC / CC7, tag, buffer, room, entry bytes}, the RGB body's and
        # band3's literal of the private copies (in the band3 page RGB_BAND3), this page's P_buf5 / P_buf7 / J5 / J7 / O_buf4 /
        # O_buf6, tagok's K_max
        def _desc(cc, t, eb):
            hits = [i for i in range(0, len(img) - 19, 4) if struct.unpack_from('<II', img, i) == (cc, t) and
                    struct.unpack_from('<I', img, i + 16)[0] == eb]
            assert len(hits) == 1, f"refresh descriptor {t:#x}: {len(hits)}"
            return B + hits[0]
        D5A, D7A = _desc(0x080fff00, LL.PWV5, 2), _desc(0x080fff60, LL.PWV7, 3)
        BUF5, ROOM5 = u32(D5A + 8), u32(D5A + 12)
        assert (B + _d7[0], BUF7, ROOM7) == (D7A, u32(D7A + 8), u32(D7A + 12))
        BAND3 = FINDTAG - 0x1f00
        def _lit(v, lo, hi):
            return [a for a in range(lo, hi, 4) if u32(a) == v and LITIDX.get(a)]
        RGB5, B37 = _lit(BUF5, BAND3, BAND3 + 0x2000), _lit(BUF7, BAND3, BAND3 + 0x2000)
        assert len(RGB5) == 1 and len(B37) == 1, f"the renderers' copy literals in the band3 page: {RGB5} {B37}"
        # every other loaded literal of a C1 address the block replaces would keep the C1 RAM in the C2 state: none
        _others = [(hex(a), hex(u32(a))) for a in LITIDX if u32(a) in (RGBBUF, BUF5, BUF7) and a not in RGB5 + B37 and
                   not FCAVE <= a < FCAVE_END]
        assert not _others, f"loaded literals of RGBBUF / BUF5 / BUF7 outside the patch table: {_others}"
        KMAX = [a for a in range(BAND3, BAND3 + 0x2000, 4) if u32(a) == 0x0ff00000 and u32(a + 4) == LL.TAG_MAX and
                u32(a + 8) == 0x01000000]
        assert len(KMAX) == 1 and LL.TAG_MAX == LL.TAG_MAX_C2, f"tagok's K_ramhi / K_max / K_lenmax: {KMAX}"
        C2_ADDR = dict(desc5_buf=D5A + 8, desc5_room=D5A + 12, desc7_buf=D7A + 8, desc7_room=D7A + 12, rgb_buf5=RGB5[0],
                       band3_buf7=B37[0], K_max=KMAX[0] + 4)
        assert ROOM5 >= LL.CAP5 and ROOM7 >= LAY[PWV7][1] and BUF5 + ROOM5 <= SCR and BUF7 + ROOM7 <= LAY['ROOM7_TOP']
        # the readout's sites (LINK_C2_READOUT): edbmalloc's MM_alloc pool word (one load), the UTILITY row's version getter
        if READOUT:
            assert LITIDX.get(LL.EDB_MM_POOL) == [LL.EDB_MM_LOAD], "edbmalloc's MM_alloc pool word: one load"
            assert u32(RD_UTIL_POOL) == RD_GETVER and LITIDX.get(RD_UTIL_POOL) == [0x08dd18ee] and \
                [u16(RD_GETVER + 2 * i) for i in range(3)] == [0xd005, 0x000b, 0x0009], \
                "UTILITY > VERSION No.: the getter pool word 0x08dd1a84 (load 0x08dd18ee) -> 0x08ddf518"
        SEP_SRC += c2_src()
    if ANLZFIX:
        SEP_SRC += anlz_src()
    af = Asm(FCAVE)
    af.src(SEP_SRC)
    fcode = af.assemble()
    assert FCAVE + len(fcode) <= FCAVE_END, f"LINK far cave too big ({len(fcode)})"
    img[FCAVE - B:FCAVE - B + len(fcode)] = fcode
    # the hooks: three pool words and one push
    struct.pack_into('<I', img, P_DBLOOP - B, af.labels['db_pre'])
    struct.pack_into('<I', img, P_REL - B, af.labels['ov_rel'])
    struct.pack_into('<I', img, P_CACHE - B, af.labels['cc_wrap'])
    struct.pack_into('<H', img, PUSH_SITE - B, 0x2fd6)          # mov.l r13,@-r15: msg+0x2c = the destination buffer
    AC_SITES = {}
    if ANLZFIX:
        # the stock dbserver's ANLZ tag path: two pool words of FUN_08d02738 (asserted in anlz_asserts())
        assert u32(AC_HIT_POOL) == AC_CHECK and u32(AC_MERGE_POOL) == AC_BACK
        struct.pack_into('<I', img, AC_HIT_POOL - B, af.labels['ac_hit'])
        struct.pack_into('<I', img, AC_MERGE_POOL - B, af.labels['ac_merge'])
        AC_SITES = {'ac_hit': AC_HIT_POOL, 'ac_merge': AC_MERGE_POOL}
    if C2:
        # the boot pool word -> c2_init; FUN_08d02e18's memset pool word -> tg_guard; (readout) edbmalloc's MM_alloc
        # pool word -> rd_alloc, the UTILITY version getter pool word -> rd_ver
        assert u32(LL.EDB_CREATE_POOL) == LL.EDB_CREATE and u32(LL.TG_MEMSET_POOL) == LL.TG_MEMSET
        struct.pack_into('<I', img, LL.EDB_CREATE_POOL - B, af.labels['c2_init'])
        struct.pack_into('<I', img, LL.TG_MEMSET_POOL - B, af.labels['tg_guard'])
        C2_SITES = {'c2_init': LL.EDB_CREATE_POOL, 'tg_guard': LL.TG_MEMSET_POOL}
        if READOUT:
            assert u32(LL.EDB_MM_POOL) == LL.EDB_MM_ALLOC and u32(RD_UTIL_POOL) == RD_GETVER
            struct.pack_into('<I', img, LL.EDB_MM_POOL - B, af.labels['rd_alloc'])
            struct.pack_into('<I', img, RD_UTIL_POOL - B, af.labels['rd_ver'])
            C2_SITES.update(rd_alloc=LL.EDB_MM_POOL, rd_ver=RD_UTIL_POOL)
        # the table as assembled: every entry's C1 value is the word at its address now (the image c2_init will see)
        _t, _at = LL.c2_table(bytes(img))
        assert _at == af.labels['Z_tab0'] and len(_t) == len(LL.C2_PATCH) and all(u32(a) == v1 for a, v1, v2, k in _t), \
            "the c2 patch table's C1 values"
        assert [k for a, v1, v2, k in _t] == [LL.C2_KIND[k] for _, k, _ in LL.C2_PATCH]
    SEP_SYMS = {'SEPMSG': 1, 'LINK_FCAVE': FCAVE, 'LINK_FCAVE_END': FCAVE_END, 'LINK_FCODE_END': FCAVE + len(fcode),
                **({'ANLZFIX': 1, 'AC_SITES': AC_SITES} if ANLZFIX else {}),
                **({'C2': 1, 'C2_SITES': C2_SITES, 'C2_BLOCK': LL.C2_BLOCK, 'C2_STATE': LL.C2_STATE,
                    'C2_STATE_END': LL.C2_STATE_END, 'C2_TABLE': af.labels['Z_tab0'], 'C2_READOUT': int(READOUT),
                    'C2_PATCH': {n: a for (n, _, _), (a, *_r) in zip(LL.C2_PATCH, LL.c2_table(bytes(img))[0])}}
                   if C2 else {}),
                'HOOK_SITES': {'db_pre': P_DBLOOP, 'ov_rel': P_REL, 'cc_wrap': P_CACHE, 'push_r13': PUSH_SITE, **AC_SITES,
                               **C2_SITES},
                'D_STATE': LL.D_STATE, 'D_OWNER': LL.D_OWNER, 'D_MODE': LL.D_MODE, 'O_STATE': LL.O_STATE,
                'O_OWNER': LL.O_OWNER, 'O_MODE': LL.O_MODE, 'DDEC': LL.DDEC, 'DREQ': LL.DREQ, 'OREQ': LL.OREQ,
                'PWV4_SLOT': LAY[PWV4][0], 'PWV6_SLOT': LAY[PWV6][0], 'WF_RETRIG': LL.WF_RETRIG,
                'flabels': {k: v for k, v in af.labels.items() if not k.startswith(('L_', 'P_', 'O_', 'C_', 'J', 'Z_', 'G_', 'V_'))}}
    print(f"T4-9b far cave {len(fcode)} bytes at {FCAVE:#x}..{FCAVE + len(fcode):#x} (db_pre {af.labels['db_pre']:#x}, "
          f"h433 {af.labels['h433']:#x}, ov_rel {af.labels['ov_rel']:#x}, cc_wrap {af.labels['cc_wrap']:#x}, fetchtag "
          f"{af.labels['fetchtag']:#x}); watcher {a.labels['wf_body']:#x}, srccol {a.labels['srccol']:#x}")
import json
json.dump({'CAVE': CAVE, 'CAVE_END': CAVE_END, 'CODE_END': CAVE + len(code), 'MYLIST': MYLIST, 'MYOWNER': MYOWNER,
           'TRKCOLP': LS_TRKCOLP, 'TRKCOL': LS_TRKCOL, 'TRKPHO': LS_TRKPHO, 'TRKP': LS_TRKP, 'TRKS': LS_TRKS,
           'LCHG': LS_LCHG, 'DEVSET_COLOR': LS_DEVSET, 'SY_HOOK': SY_HOOK, 'LT_HOOK': LT_HOOK, 'LT_BACK': LT_BACK,
           'SY_TARGETS': list(SY_T),
           # the RAM the LINK fetch uses, with its copy caps (JOBS): RGBBUF (PWV5 + PWV4),
           # BUF2EX (PWV7 + PWV6), the cave locals SCR / SCR2, the tag list MYLIST / MYGEN / MYOWNER
           'RGBBUF': RGBBUF, 'RGBBUF_CAP': 0xbc000 + 0x4000,
           # LINK_C1: no BUF2EX -- PWV7 in RGBBUF (PWV7_SLOT / PWV7_CAP), PWV6 alone at
           # PWV6_SLOT (PWV6_CAP); BUF2EX..PWV6_SLOT is build_rgb.py's PWV7 copy room (s04).  LINK_C1=0: the BUF2EX keys
           **({'C1': 1, 'PWV7_SLOT': LAY[PWV7][0], 'PWV7_CAP': LAY[PWV7][1], 'PWV6_CAP': LAY[PWV6][1]} if C1 else
              {'BUF2EX': BUF2EX, 'BUF2EX_CAP': 0x5c000 + 0x4000}),
           'SCR': SCR, 'SCR_LEN': 0x40, 'SCR2': SCR2, 'SCR2_LEN': 0x18, 'MYGEN': MYGEN,
           'MYLIST_LEN': LL.MYLIST_LEN if SEPMSG else 0x50, **SEP_SYMS,
           'labels': {k: v for k, v in a.labels.items() if not k.startswith(('L_', 'Y_', 'W_'))}},
          open(sys.argv[2] + '.syms.json', 'w'), indent=1)

open(sys.argv[2], 'wb').write(img)
print(f"link fetch + LINK track settings cave {len(code)} bytes at {CAVE:#x}..{CAVE + len(code):#x} (sync {a.labels['sy_hook']:#x}, "
      f"latch {a.labels['le_hook']:#x}); F_READY={F_READY:#x} F_ALLOC={F_ALLOC:#x} "
      f"F_BUILD={F_BUILD:#x} F_SEND={F_SEND:#x} F_WAIT={F_WAIT:#x} F_FREE={F_FREE:#x}")
if os.environ.get("XDJ_LINK_LABELS"):
    print("labels " + " ".join(f"{k}={v:#x}" for k, v in sorted(a.labels.items(), key=lambda kv: kv[1])
                               if not k.startswith("L_")))
print("sha256", hashlib.sha256(img).hexdigest())
