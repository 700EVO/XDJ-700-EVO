"""XDJ-700 v1.15: GATE CUE - gated hot cues and gated hot loops.

Gated hot cues as on the CDJ-3000X.  CDJ-3000X manual p.92 / p.109: Gate Cue applies to hot cues AND loops (a held loop
pad = loop playback), UTILITY / SHORTCUT setting, factory Off.

Tweaks stage 15 (standalone make.sh, after stage 14) and Combined stage s15i (after s15h MONO, before s16).

What it does
------------
* With GATE CUE on and the deck paused, holding a hot cue pad plays from its cue; releasing it stops and returns to the
  cue (the stock CUE release's back-cue: FUN_08d37894 + the cmd 3 builder FUN_08d2f500 with the gate's slot).  A loop
  pad held from pause plays its loop; its release stops at the loop's start, the loop kept.  PLAY while holding keeps
  playing (latch).  A deck already playing keeps the normal hot cue.  Off = stock.
* UTILITY row "GATE CUE" (OFF / ON) directly under QUANTIZE BEAT VALUE (Combined: above MONO WAVEFORM COLOR, which s15h
  put there), a clone of SLIP FLASHING's record: display gt_get, commit gt_set (the stock commit then packs the flash
  record), grey gt_grey (greyed while no gate engine is installed: GATE_ENG 0).
* Remembered: flash settings record byte 5 bit 7 (gt_pack / gt_unpack at the head of the record chain; no record / the
  ROM default / every older record -> OFF).  The Colored Waveforms wc_pack keeps that bit.
* PLAY latch: the four PLAY handler pool words (every PLAY handler a deck state that counts as playing reaches: state
  3 / 5 -> FUN_08d4af30's 0x08d4b05c / 0x08d4b060, state 4 (a loop) -> 0x08d4af24, state 8 -> 0x08d4aefc) -> g_playA..D:
  in a session (G_STATE 1 / 2) PLAY down -> G_STATE 3 (latched) and the call swallowed; 3 and PLAY down -> swallowed;
  3 and PLAY up -> 0, then the stock handler; 0 -> the stock handler, registers untouched.
* The engine, --engine stock (the standalone Tweaks build: the stock deck's three hot cues A..C):
    g_kstep on the key step's two pool words (0x08d4aee8, shared by the deck state dispatchers, and 0x08d4b07c in
      FUN_08d4af30; both FUN_08d44186): first the gate step gk_step, which may end the step (r0 = 1), else the stock key
      step.  gk_step: no session -> on; 3 (latched) -> on, 0 once PLAY is up; no track / a load -> 0; 1 and playing -> 2;
      2 and not playing (CUE, the end, a stop) -> 0; while a session runs and no hot cue key (A / B / C: key copy
      0x0b6c40b8 +0x22 bits 6 / 7, +0x23 bit 0) is held: the engine free (0x0b310424 != 0xff) -> the back-cue to G_SLOT,
      0, the step ends (so the stock release FUN_08d39696 does not run); busy -> the step ends, the next one retries.
    g_press on the key step's two press pool words (0x08d4436c: A / B, 0x08d443ec: C; FUN_08d391e6, r4 = slot 1..3):
      in a session a cue / loop pad's press moves G_SLOT to it, any other pad's ends the session; idle: GATE on, a track
      (state not 0 / 11), not playing (state 3 / 4 / 8 with the pause byte 0x0b6c4282 clear = playing), the pad a cue or
      a loop cue (pad state 0x0b6c3c64[s] 1 / 2), its cue of this track (FUN_08d37952(s) == 0), no CUE lock
      (FUN_08d4b0d0() == 0) -> G_STATE 1, G_SLOT s; then the stock press, r4 = s.
    GATE_ENG = 1 in the image (the row is live).  The rules are own8's o8_garm / o8_gstep (route B), on the stock tables.
  --engine none (Combined): no key-step / press hook.  The full variant's 8 hot cues stage presses a pad as a one-frame
    key tap (hc4 press_pump: the stock key step never sees a pad held), so a stock gate could not tell a hold from a
    tap there: GATE_ENG stays 0 (row greyed, the Beat Jump stage 3b's GATE button hidden).  On route B (dsp / dspcpu)
    the DSP mod's own8 is the engine for all 8 pads (o8_garm / o8_gstep in its key step o8_kstep, which replaces
    FUN_08d44186 - so no stock key-step wrapper may sit in front of it: none is installed here) and writes GATE_ENG = 1.
* The four words VAR_GATE (0 OFF / 1 ON), GATE_ENG, G_STATE (0 none, 1 held from pause, 2 playing, 3 latched by PLAY)
  and G_SLOT: --bjr <Beat Jump stage 3b syms> (Combined, BJR_GATE=1: the GATE button's own words, which own8 reads too),
  else 16 B of this stage's page.

* The GATE button: --stock <stock app> --mk2 <MK2 app> (the standalone Tweaks
  build; refused together with --bjr: in the Combined build the Beat Jump stage 3b draws it, BJR_GATE=1, so the button
  exists ONCE). The same place, art and behaviour as 3b's: PERFORM, panel (14, 201) = screen x 18..85, y 205..230 (the
  spot above the HOT CUE row's label, free on the stock screen), 72 x 26 in the HOT CUE / BEAT JUMP toggle's look,
  dark = OFF, the whole body lit = ON (Beat Jump src/range_art.gate_button on build_mod.compose_toggle's BEAT JUMP
  toggle; those two modules are imported from the Beat Jump project's src, read only - nothing of it has to be built).
  Drawn by the beat loop row's two label nodes 141 / 142 ("BEAT LOOP ---" / "BEAT JUMP ---"): 4 images (label + GATE
  off / on per node; ids GZ_ID0..+3) unpacked by gz_acc (in front of the image accessor chain, ACC_LIT) into a slot in
  this stage's area; gz_ui (in front of the PERFORM refresh in the screen table the manager reads) gives each node its
  label + GATE off / on while GATE_ENG != 0, the stock label else; gz_touch (the PERFORM touch chain head) takes a
  touch in the button (region GZ_REG, held = swallowed), toggles VAR_GATE and packs the flash settings record (gt_pack
  is its chain head: byte 5 bit 7, the UTILITY row reads the same word); GATE_ENG 0 -> no button, the touch passes.

No stock code byte changes; only pool words / the record chain words / the UTILITY literals and this stage's page (with
the button: the accessor literal, the touch literal and the PERFORM refresh word too).

usage: build_gate.py <in app> <out app> [--bjr <s03b syms>] [--engine stock|none] [--stock <stock app> --mk2 <MK2 app>]
"""
import sys, os, struct, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
# ------------------------------------------------------------------------------------------------ the settings record
REC_PACK, REC_UNPACK = 0x08d69b92, 0x08d6a230
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
ENTRY_PATCH = (0xd001, 0x402b, 0x0009)
GATE_BIT = (5, 0x80)
# ------------------------------------------------------------------------------------------------ the UTILITY list
LIT_BASE = [0x08dd23f4, 0x08dd272c, 0x08dd2a58, 0x08dd2aec]
LIT_CNT = [0x08dd23f0, 0x08dd2758, 0x08dd2a54, 0x08dd2ae8]
RECSZ = 0x34
DISP_SRC, DISP_LEN = 0x08dd0ee4, 0xb0
COMMIT_SRC, COMMIT_LEN = 0x08dd1bf4, 0x28
OLD_GETTER, OLD_SETTER = 0x08cf43f8, 0x08cf43ec
LABEL_SLIP = 0xa80d48d2
ABOVE, GATE_TEXT = "QUANTIZE BEAT VALUE", "GATE CUE"
# ------------------------------------------------------------------------------------------------ the deck
PLAY_POOLS = [(0x08d4b05c, 0x08d47b4c, 'g_playA', [0x08d4af66]), (0x08d4b060, 0x08d47db0, 'g_playB', [0x08d4af7c]),
              (0x08d4af24, 0x08d48458, 'g_playC', [0x08d4ae5a]), (0x08d4aefc, 0x08d486d6, 'g_playD', [0x08d4ad7c])]
F_KSTEP, F_PRESS = 0x08d44186, 0x08d391e6
KSTEP_POOLS = [(0x08d4aee8, [0x08d4ad26, 0x08d4ad86, 0x08d4adfc, 0x08d4ae6e]), (0x08d4b07c, [0x08d4aff8])]
PRESS_POOLS = [(0x08d4436c, [0x08d4424a, 0x08d442f8]), (0x08d443ec, [0x08d443b8])]
KCUR = 0x0b6c40b8                                   # the deck's key copy (A 0x22 bit 6, B 0x22 bit 7, C 0x23 bit 0, PLAY 0x23 bit 2)
PAD = 0x0b6c3c64                                    # the pad state per slot (1 a cue, 2 a loop cue: FUN_08d3858c's test)
PSTATE, GPAUSE, GBUSY = 0x0b6c4264, 0x0b6c4282, 0x0b310424
GLOOPF, G4D0, G270, G283, DFLAG = 0x0b6c41e0, 0x0b3104d0, 0x0b6c4270, 0x0b6c4283, 0x0b6c4274
F_BACKSTOP, F_CMD3, F_OTHERTRK, F_CUELOCK = 0x08d37894, 0x08d2f500, 0x08d37952, 0x08d4b0d0
FPM = 0xffe7ffff                                    # the deck's FPSCR mask after calls

argv = sys.argv[1:]
opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
pos = [a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or not argv[i - 1].startswith('--'))]
INP, OUTP = pos[:2]
ENGINE = opt('--engine', 'stock')
assert ENGINE in ('stock', 'none'), ENGINE
BJR = json.load(open(opt('--bjr'))) if opt('--bjr') else None
assert BJR is None or BJR.get('GATE') == 1, 'the --bjr syms are not of a BJR_GATE=1 stage 3b'
BUTTON = bool(opt('--stock') or opt('--mk2'))
assert not (BUTTON and BJR), 'the GATE button is the Beat Jump stage 3b\'s when --bjr is given (drawn once): no --stock / --mk2'
assert not BUTTON or (opt('--stock') and opt('--mk2') and ENGINE == 'stock'), '--stock and --mk2 together, engine stock'

src = open(INP, 'rb').read()
img = bytearray(src)
AREA = (B + len(img) + 0xfff) & ~0xfff
AREA_END = AREA + (0x8000 if BUTTON else 0x1000)        # (button: trimmed to the pages used at the end)
img += b'\xff' * (AREA_END - B - len(img))
assert set(img[AREA - B:AREA_END - B]) == {0xff}


def u8(a): return img[a - B]
def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def utf16z(s): return s.encode('utf-16le') + b'\0\0'


def ustr(a):
    a &= 0x1fffffff
    s = ''
    while u16(a):
        s += chr(u16(a)); a += 2
    return s


def pc_loads(pool, back=4096):
    return sorted(a for a in range(pool - back, pool, 2)
                  if (u16(a) & 0xf000) == 0xd000 and ((a + 4) & ~3) + (u16(a) & 0xff) * 4 == pool)


cur = AREA


def alloc(n, align=4):
    global cur
    a = (cur + align - 1) & ~(align - 1)
    assert a + n <= AREA_END, 'the stage page is full'
    img[a - B:a + n - B] = bytes(n)
    cur = a + n
    return a


# ------------------------------------------------------------------------------------------------ the inputs, asserted
for pool, stock, lab, users in PLAY_POOLS:
    assert u32(pool) == stock and pc_loads(pool) == users, f"PLAY pool word {pool:#x} = {u32(pool):#x} (another stage hooks it?)"
if ENGINE == 'stock':
    for pool, users in KSTEP_POOLS:
        assert u32(pool) == F_KSTEP and pc_loads(pool) == users, f"key step pool word {pool:#x} = {u32(pool):#x}"
    for pool, users in PRESS_POOLS:
        assert u32(pool) == F_PRESS and pc_loads(pool) == users, f"press pool word {pool:#x} = {u32(pool):#x}"
    assert [u16(F_KSTEP + 2 * i) for i in range(5)] == [0x2fd6, 0x2fe6, 0x4f22, 0xd672, 0x6062], \
        'FUN_08d44186 is not the stock key step (own8 replaced it? then --engine none)'
assert [u16(REC_PACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH) and \
    [u16(REC_UNPACK + 2 * i) for i in range(3)] == list(ENTRY_PATCH) and u16(REC_UNPACK + 6) == 0x0009, \
    'the settings record packer / reader are not hooked (stage 1 runs first)'
pack_next, unpack_next = u32(REC_PACK + 6), u32(REC_UNPACK + 8)
assert len({u32(a) for a in LIT_BASE}) == 1 and len({u32(a) for a in LIT_CNT}) == 1, 'UTILITY literals disagree'
CUR_ARR, CUR_N = u32(LIT_BASE[0]), u32(u32(LIT_CNT[0]))
assert B <= CUR_ARR < B + len(src) and 16 <= CUR_N <= 40

# ------------------------------------------------------------------------------------------------ the words
if BJR:
    VAR_GATE, GATE_ENG, G_STATE, G_SLOT = (BJR[k] for k in ('VAR_GATE', 'GATE_ENG', 'G_STATE', 'G_SLOT'))
    assert [u32(a) for a in (VAR_GATE, GATE_ENG, G_STATE, G_SLOT)] == [0, 0, 0, 0], 'stage 3b\'s gate words not as built'
    OWN_WORDS = False
else:
    VAR_GATE, GATE_ENG, G_STATE, G_SLOT = (alloc(4) for _ in range(4))
    OWN_WORDS = True
if ENGINE == 'stock':
    put32(GATE_ENG, 1)                                  # the stock A..C engine is installed: the row is live

FP = """    sts fpscr,r1
    mov.l L_fpm,r2
    and r2,r1
    lds r1,fpscr
"""
asm = f"""
; ------------------------------------------------------------------ the UTILITY row
gt_get:                             ; the row index = VAR_GATE (0 OFF / 1 ON)
    mov.l L_gate,r1
    mov.l @r1,r0
    rts
    and #1,r0
gt_set:                             ; row index r4 -> VAR_GATE (the stock commit then packs the record: gt_pack)
    mov #1,r0
    and r4,r0
    mov.l L_gate,r1
    rts
    mov.l r0,@r1
gt_grey:                            ; the row's +0x2c: 1 = greyed while no gate engine is installed (GATE_ENG 0)
    mov.l L_geng,r1
    mov.l @r1,r0
    tst r0,r0
    rts
    movt r0
; ------------------------------------------------------------------ the settings record: byte 5 bit 7 (r0..r3 only)
gt_pack:                            ; packer entry: byte 5 bit 7 of the CURRENT record = VAR_GATE
    mov.l L_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                         ; r2 = index * 40
    mov.l L_buf,r1
    add r1,r2                       ; r2 -> record buffer
    mov.l L_gate,r1
    mov.l @r1,r3
    mov #1,r0
    and r0,r3
    shll2 r3
    shll2 r3
    shll2 r3
    shll r3                         ; r3 = (VAR_GATE & 1) << 7
    mov.b @(5,r2),r0
    and #127,r0                     ; clear bit 7, keep 0..6 (stock, QUANTIZE BEAT VALUE, PHASE METER STACKED)
    or r3,r0
    mov.b r0,@(5,r2)
    mov.l L_pnext,r0
    jmp @r0
    nop
gt_unpack:                          ; reader: record bytes r4, flag r5 (0 = no record) -> VAR_GATE = byte 5 bit 7
    mov #0,r3
    tst r5,r5
    bt gt_put
    mov.b @(5,r4),r0
    extu.b r0,r0
    shlr2 r0
    shlr2 r0
    shlr2 r0
    shlr r0
    and #1,r0
    mov r0,r3
gt_put:
    mov.l L_gate,r1
    mov.l r3,@r1
    mov.l L_unext,r0
    jmp @r0
    nop
; ------------------------------------------------------------------ the PLAY handlers' wrappers (r4..r7 / pr kept)
g_playA:
    mov.l L_gpA,r1
    bra g_play
    nop
g_playB:
    mov.l L_gpB,r1
    bra g_play
    nop
g_playC:
    mov.l L_gpC,r1
    bra g_play
    nop
g_playD:
    mov.l L_gpD,r1
g_play:
    mov.l L_gst,r2
    mov.l @r2,r0
    tst r0,r0
    bt gq_go
    mov.l L_kcur,r3                 ; PLAY down in a session (1 / 2) or latched (3) -> 3, the call swallowed
    mov #0x23,r0
    mov.b @(r0,r3),r0
    tst #4,r0
    bf gq_hold
    mov.l @r2,r0                    ; PLAY up: latched -> 0, then the stock handler
    cmp/eq #3,r0
    bf gq_go
    mov #0,r0
    bra gq_go
    mov.l r0,@r2
gq_hold:
    mov #3,r0
    mov.l r0,@r2
    rts
    mov #1,r0
gq_go:
    jmp @r1
    nop
.align 4
L_gpA:
    .long {PLAY_POOLS[0][1]:#x}
L_gpB:
    .long {PLAY_POOLS[1][1]:#x}
L_gpC:
    .long {PLAY_POOLS[2][1]:#x}
L_gpD:
    .long {PLAY_POOLS[3][1]:#x}
L_gst:
    .long {G_STATE:#x}
L_kcur:
    .long {KCUR:#x}
L_gate:
    .long {VAR_GATE:#x}
L_geng:
    .long {GATE_ENG:#x}
L_idx:
    .long {REC_IDX:#x}
L_buf:
    .long {REC_BUF:#x}
L_pnext:
    .long {pack_next:#x}
L_unext:
    .long {unpack_next:#x}
"""
if ENGINE == 'stock':
    asm += f"""
; ------------------------------------------------------------------ the stock A..C engine
g_kstep:                            ; the key step's pool words: the gate step first, then (r0 = 0) the stock key step
    sts.l pr,@-r15
    bsr gk_step
    nop
    lds.l @r15+,pr
    tst r0,r0
    bf gk_end
    mov.l K_kstep,r1
    jmp @r1
    nop
gk_end:
    rts
    nop
gk_step:                            ; -> r0 = 1: the step ends here (r0..r7 clobbered)
    mov.l K_gst,r1
    mov.l @r1,r3
    tst r3,r3
    bt gs_no
    mov r3,r0
    cmp/eq #3,r0
    bf gs_s
    mov.l K_kcur,r2                 ; 3 = latched by PLAY: the normal key step; 0 once PLAY is up
    mov #0x23,r0
    mov.b @(r0,r2),r0
    tst #4,r0
    bf gs_no
    bra gs_end
    nop
gs_s:
    mov.l K_ps,r2
    mov.l @r2,r0
    tst r0,r0
    bt gs_end                       ; no track
    cmp/eq #11,r0
    bt gs_end                       ; a load
    mov #0,r2
    cmp/eq #3,r0
    bt gs_p
    cmp/eq #4,r0
    bt gs_p
    cmp/eq #8,r0
    bf gs_q
gs_p:
    mov.l K_pz,r4
    mov.b @r4,r0
    tst r0,r0
    movt r2                         ; r2 = playing
gs_q:
    mov r3,r0
    cmp/eq #1,r0
    bf gs_2
    tst r2,r2
    bt gs_k
    mov #2,r0
    bra gs_k
    mov.l r0,@r1
gs_2:
    tst r2,r2
    bt gs_end                       ; 2 and stopped (CUE, the end): over, the stock rules
gs_k:
    mov.l K_kcur,r2                 ; a hot cue key A / B / C still held: the stock step
    mov #0x22,r0
    mov.b @(r0,r2),r0
    tst #192,r0
    bf gs_no
    mov #0x23,r0
    mov.b @(r0,r2),r0
    tst #1,r0
    bf gs_no
    mov.l K_busy,r2
    mov.b @r2,r0
    cmp/eq #-1,r0
    bt gs_yes                       ; the engine busy: the next step tries again
    sts.l pr,@-r15
    mov.l K_lf,r2                   ; the stock CUE release's back-cue
    mov.l @r2,r0
    cmp/eq #1,r0
    bf gs_s1
    mov.l K_4d0,r2
    mov.l @r2,r0
    mov.l K_270,r2
    mov.l r0,@r2
gs_s1:
    mov.l K_283,r2
    mov #0,r0
    mov.b r0,@r2
{FP.replace('L_fpm', 'K_fpm')}    mov.l K_stop,r1
    jsr @r1
    nop
{FP.replace('L_fpm', 'K_fpm')}    mov.l K_gslot,r1
    mov.l @r1,r4
    mov #1,r5
    mov.l K_dfl,r1
    mov.l @r1,r6
    mov.l K_cmd3,r1
    jsr @r1
    nop
{FP.replace('L_fpm', 'K_fpm')}    mov.l K_gst,r1
    mov #0,r0
    mov.l r0,@r1
    lds.l @r15+,pr
gs_yes:
    rts
    mov #1,r0
gs_end:
    mov #0,r0
    mov.l r0,@r1
gs_no:
    rts
    mov #0,r0
.align 4
K_kstep:
    .long {F_KSTEP:#x}
K_gst:
    .long {G_STATE:#x}
K_kcur:
    .long {KCUR:#x}
K_ps:
    .long {PSTATE:#x}
K_pz:
    .long {GPAUSE:#x}
K_busy:
    .long {GBUSY:#x}
K_lf:
    .long {GLOOPF:#x}
K_4d0:
    .long {G4D0:#x}
K_270:
    .long {G270:#x}
K_283:
    .long {G283:#x}
K_stop:
    .long {F_BACKSTOP:#x}
K_gslot:
    .long {G_SLOT:#x}
K_dfl:
    .long {DFLAG:#x}
K_cmd3:
    .long {F_CMD3:#x}
K_fpm:
    .long {FPM:#x}

g_press:                            ; the press pool words (r4 = slot 1..3; pr = the key step's caller)
    mov.l P_gst,r1
    mov.l @r1,r0
    tst r0,r0
    bt gp_idle
    mov r4,r0                       ; in a session: a cue / loop pad moves the return point, another pad ends it
    shll2 r0
    mov.l P_pad,r2
    mov.l @(r0,r2),r0
    add #-1,r0
    mov #1,r2
    cmp/hi r2,r0
    bt gp_endses
    mov.l P_gslot,r2
    bra gp_go
    mov.l r4,@r2
gp_endses:
    mov #0,r0
    bra gp_go
    mov.l r0,@r1
gp_idle:
    mov.l P_gate,r1
    mov.l @r1,r0
    tst #1,r0
    bt gp_go                        ; GATE off
    mov.l P_ps,r1
    mov.l @r1,r0
    tst r0,r0
    bt gp_go
    cmp/eq #11,r0
    bt gp_go
    cmp/eq #3,r0
    bt gp_pl
    cmp/eq #4,r0
    bt gp_pl
    cmp/eq #8,r0
    bf gp_np
gp_pl:
    mov.l P_pz,r1
    mov.b @r1,r0
    tst r0,r0
    bt gp_go                        ; playing: the normal hot cue
gp_np:
    mov r4,r0
    shll2 r0
    mov.l P_pad,r2
    mov.l @(r0,r2),r0
    add #-1,r0
    mov #1,r2
    cmp/hi r2,r0
    bt gp_go                        ; pad state 1 (cue) / 2 (loop cue) only
    sts.l pr,@-r15
    mov.l r4,@-r15
{FP.replace('L_fpm', 'P_fpm')}    mov.l P_othr,r1
    jsr @r1                         ; FUN_08d37952(s): 0 = the cue is this track's
    nop
{FP.replace('L_fpm', 'P_fpm')}    tst r0,r0
    bf gp_pop
    mov.l P_lock,r1
    jsr @r1                         ; FUN_08d4b0d0(): 0 = no CUE lock
    nop
{FP.replace('L_fpm', 'P_fpm')}    tst r0,r0
    bf gp_pop
    mov.l @r15,r4
    mov.l P_gslot,r1
    mov.l r4,@r1
    mov.l P_gst,r1
    mov #1,r0
    mov.l r0,@r1
gp_pop:
    mov.l @r15+,r4
    lds.l @r15+,pr
gp_go:
    mov.l P_press,r1
    jmp @r1
    nop
.align 4
P_gst:
    .long {G_STATE:#x}
P_pad:
    .long {PAD:#x}
P_gslot:
    .long {G_SLOT:#x}
P_gate:
    .long {VAR_GATE:#x}
P_ps:
    .long {PSTATE:#x}
P_pz:
    .long {GPAUSE:#x}
P_othr:
    .long {F_OTHERTRK:#x}
P_lock:
    .long {F_CUELOCK:#x}
P_press:
    .long {F_PRESS:#x}
P_fpm:
    .long {FPM:#x}
"""
CODE_MAX = 0x500
code_addr = alloc(CODE_MAX, 4)
a = Asm(code_addr)
a.src(asm)
code = a.assemble()
assert len(code) <= CODE_MAX, hex(len(code))
put_bytes(code_addr, code)
L = a.labels
# each PLAY wrapper's literal within 0x60 B of the wrapper (DSP mod verify_own8 finds them there)
assert all(L[lab] <= L['L_gp' + lab[-1]] < L[lab] + 0x60 for _, _, lab, _ in PLAY_POOLS)


# ------------------------------------------------------------------------------------------------ the UTILITY row
def clone(start, length, repl):
    """a copy of a stock routine with its own literal pool (old literal value -> new), as build_brake.py / build_mono.py"""
    body = bytearray(img[start - B:start - B + length])
    pool = {}
    dst = alloc(length + 4 * 16)
    patches = []
    for off in range(0, length, 2):
        w = struct.unpack_from('<H', body, off)[0]
        if (w & 0xf000) == 0xd000:
            tgt = ((start + off) & ~3) + 4 + (w & 0xff) * 4
            assert tgt >= start + length, 'literal inside the function body'
            val = repl.get(u32(tgt), u32(tgt))
            pool.setdefault(val, None)
            patches.append((off, w, val))
        assert (w & 0xf000) != 0x9000 and (w >> 8) != 0xc7, f'unsupported pc-relative op at {start + off:#x}'
    pool_base = (dst + length + 3) & ~3
    order = list(pool)
    for i, v in enumerate(order):
        pool[v] = pool_base + 4 * i
    for off, w, val in patches:
        pc = dst + off
        d = (pool[val] - ((pc & ~3) + 4)) // 4
        assert 0 <= d < 256 and (pool[val] - ((pc & ~3) + 4)) % 4 == 0
        struct.pack_into('<H', body, off, (w & 0xff00) | d)
    put_bytes(dst, bytes(body))
    for v, pa in pool.items():
        put32(pa, v)
    assert pool_base + 4 * len(order) <= dst + length + 4 * 16
    return dst


GLABEL = alloc(len(utf16z(GATE_TEXT)), 2)
put_bytes(GLABEL, utf16z(GATE_TEXT))
DISP = clone(DISP_SRC, DISP_LEN, {OLD_GETTER: L['gt_get']})
COMMIT = clone(COMMIT_SRC, COMMIT_LEN, {OLD_SETTER: L['gt_set']})
old = [bytes(img[CUR_ARR - B + i * RECSZ:CUR_ARR - B + (i + 1) * RECSZ]) for i in range(CUR_N)]
labs_old = [ustr(struct.unpack_from('<I', r, 0)[0]) for r in old]
assert labs_old.count(ABOVE) == 1 and GATE_TEXT not in labs_old, labs_old
labels = [struct.unpack_from('<I', r, 0)[0] for r in old]
assert labels.count(LABEL_SLIP) == 1
GATE_AT = labs_old.index(ABOVE) + 1                 # directly under QUANTIZE BEAT VALUE
g = bytearray(old[labels.index(LABEL_SLIP)])        # SLIP FLASHING's record: its OFF / ON values (+4 / +8) kept
assert struct.unpack_from('<I', g, 8)[0] == 2, "SLIP FLASHING's value list: OFF / ON (2 values)"
struct.pack_into('<I', g, 0x00, 0xa0000000 | GLABEL & 0x1fffffff)
struct.pack_into('<I', g, 0x1c, DISP)
struct.pack_into('<I', g, 0x28, COMMIT)
struct.pack_into('<I', g, 0x2c, L['gt_grey'])
recs = old[:GATE_AT] + [bytes(g)] + old[GATE_AT:]
ARR = alloc(len(recs) * RECSZ)
put_bytes(ARR, b''.join(recs))
CNT = alloc(4)
put32(CNT, len(recs))
for a_ in LIT_BASE:
    put32(a_, ARR)
for a_ in LIT_CNT:
    put32(a_, CNT)

# ------------------------------------------------------------------------------------------------ hooks
put32(REC_PACK + 6, L['gt_pack'])
put32(REC_UNPACK + 8, L['gt_unpack'])
HOOKS = [[REC_PACK + 6, pack_next, 'gt_pack'], [REC_UNPACK + 8, unpack_next, 'gt_unpack']]
for pool, stock, lab, users in PLAY_POOLS:
    put32(pool, L[lab]); HOOKS.append([pool, stock, lab])
if ENGINE == 'stock':
    for pool, users in KSTEP_POOLS:
        put32(pool, L['g_kstep']); HOOKS.append([pool, F_KSTEP, 'g_kstep'])
    for pool, users in PRESS_POOLS:
        put32(pool, L['g_press']); HOOKS.append([pool, F_PRESS, 'g_press'])

# ------------------------------------------------------------------------------------------------ the GATE button
# (standalone only, --stock / --mk2; in the Combined build the Beat Jump stage 3b draws it: see the docstring)
BTN = {}
if BUTTON:
    BJ_SRC = os.path.join(HERE, '..', '..', 'XDJ700 Beat Jump', 'src')
    sys.path.append(BJ_SRC)                             # read only: its art + node helpers (nothing of it is built)
    import build_mod as bm
    import range_art
    from xdjtools import img_lz
    _stock, _mk2 = open(opt('--stock'), 'rb').read(), open(opt('--mk2'), 'rb').read()
    ACC, ACC_LIT = 0x08b29708, 0x08b29710               # the image accessor; stage 1's head: mov.l @(1,pc),r0 / jmp @r0 / nop / nop
    assert [u16(ACC + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009], 'the accessor head (stage 1 runs first)'
    ACC_PREV = u32(ACC_LIT)
    TOUCH_PREV = u32(bm.TOUCH_LIT)
    UI_SLOT = bm.perform_refresh_slot(img)
    UI_PREV = u32(UI_SLOT)
    # the Beat Jump stage 3b's button is not here (it would hook these three too): the standalone chain has them stock
    assert TOUCH_PREV == bm.TOUCH_FN and UI_PREV == bm.REFRESH_FN, \
        f'the PERFORM touch {TOUCH_PREV:#x} / refresh {UI_PREV:#x} are hooked already (a Beat Jump stage? then --bjr)'
    PAGE_NODES, LABEL_IMGS = [141, 142], [0x16e, 0x16d]  # = Beat Jump build_range.py's (the beat loop row's label nodes)
    PAGE_X, PAGE_Y, ORG = 14, 201, (4, 4)               # = build_range.py's PAGE_X / PAGE_Y / PERF_ORIGIN
    PB_W, PB_H, PB_BODY = range_art.PB_W, range_art.PB_H, range_art.PB_BODY
    GZ_ID0, GZ_REG = 0x990, 0x29                        # ids 0x990..0x993 (free: font 0x980..0x989, needle 0x900..);
                                                        # region = 3b's (no Beat Jump region in the standalone chain)
    nodes = bm.perform_nodes(img)
    tw, th, tpx = bm.compose_toggle(_mk2, _stock, bm.TOGGLE_ART[2], round_from=bm.TOGGLE_ART[0])
    TOG = (tw, th, list(struct.unpack(f'<{tw * th}H', tpx)))
    gimgs, streams_b, base_of, label_pos = [], [], [], []
    for k, (n, iid) in enumerate(zip(PAGE_NODES, LABEL_IMGS)):
        r_, t_ = nodes[n]
        lx, ly, cur_img = struct.unpack_from('<hhH', img, r_ - B + 8)
        assert t_ == 1 and cur_img == iid and (lx, ly) in ((14, 150), (13, 145)), f"node {n}: {(t_, lx, ly, cur_img)}"
        label_pos.append((lx, ly))
        lw, lh, lpx = bm.image(_stock, bm.IMGDIR_700, iid)
        lpx = list(struct.unpack(f'<{lw * lh}H', lpx))
        ox, oy = PAGE_X - lx, PAGE_Y - ly
        assert lw == 104 and lw % 8 == 0 and 0 <= ox and ox + PB_W <= lw and 0 < oy < lh
        assert all(lpx[y * lw + x] == range_art.KEY for y in range(oy, lh) for x in range(ox, ox + PB_W)), \
            f"label {iid:#x} has pixels where the button goes"
        for on in (0, 1):
            w, h, bpx = range_art.gate_button(_stock, TOG, on)
            assert (w, h) == (PB_W, PB_H)
            H = oy + h
            pix = lpx + [range_art.KEY] * (lw * (H - lh))
            for yy in range(h):
                for xx in range(w):
                    if bpx[yy * w + xx] != range_art.KEY:
                        pix[(oy + yy) * lw + ox + xx] = bpx[yy * w + xx]
            gimgs.append((lw, H, pix))
            base_of.append(len(gimgs) - 2 if on else None)  # ON = a delta on the same node's OFF (only the button differs)
    streams_b = [img_lz.encode(p, gimgs[b][2] if b is not None else None) for (w, h, p), b in zip(gimgs, base_of)]
    slists = img_lz.chains(streams_b, base_of)
    for i, (w, h, p) in enumerate(gimgs):
        assert img_lz.decode_chain(streams_b, slists[i], w * h) == p
    saddr = []
    for s_ in streams_b:
        a_ = alloc(len(s_), 4); put_bytes(a_, s_); saddr.append(a_)
    lists = []
    for c_ in slists:
        l_ = alloc(4 * (len(c_) + 1)); put_bytes(l_, b''.join(struct.pack('<I', saddr[k]) for k in c_) + bytes(4)); lists.append(l_)
    GZ_CTAB = alloc(4 * len(lists)); put_bytes(GZ_CTAB, b''.join(struct.pack('<I', l_) for l_ in lists))
    GZ_LAST = alloc(4); put32(GZ_LAST, 0xffffffff)      # the tag of the image the slot holds (-1 none)
    GZ_SLOT_SZ = (max(w * h * 2 for w, h, _ in gimgs) + 31) & ~31
    GZ_SLOT = alloc(GZ_SLOT_SZ, 32)                     # zero-filled RAM in this stage's area (as build_mod's standalone slot)
    GZ_RECS = alloc(44 * len(gimgs))                    # the records as the accessor leaves them (fmt 2, pixels, pitch)
    for i, (w, h, p) in enumerate(gimgs):
        rec = bytearray(44)
        rec[3] = 2
        struct.pack_into('<HH', rec, 4, w, h)
        struct.pack_into('<I', rec, 0x0c, GZ_SLOT)
        struct.pack_into('<I', rec, 0x10, w * 2)
        rec[24] = 2
        struct.pack_into('<I', rec, 0x1c, (GZ_ID0 + i) * 44)
        struct.pack_into('<I', rec, 0x20, GZ_SLOT - bm.IMGDIR_700)
        put_bytes(GZ_RECS + 44 * i, bytes(rec))
    GZ_TAB = alloc(8 * len(PAGE_NODES))                 # per node {node, stock label, GATE off image, GATE on image}
    put_bytes(GZ_TAB, b''.join(struct.pack('<HHHH', n, iid, GZ_ID0 + 2 * k, GZ_ID0 + 2 * k + 1)
                               for k, (n, iid) in enumerate(zip(PAGE_NODES, LABEL_IMGS))))
    PSX, PSY = PAGE_X + ORG[0], PAGE_Y + ORG[1]         # the touch rectangle on screen: x 18..85, y 205..230
    ASM2 = f"""
; ------------------------------------------------------------------ the image accessor chain: ids GZ_ID0..+3
; entered from the accessor head (mov.l @(1,pc),r0 / jmp @r0) with r4 = id, pr = the caller; ours: r0 = the record (the
; image unpacked into the slot), r4 / macl kept; else on to the previous entry (r0 = its address, as the head leaves it)
gz_acc:
    mov.w Z_id0,r1
    mov r4,r0
    sub r1,r0
    mov #{len(gimgs)},r1
    cmp/hs r1,r0
    bt gz_prev
    mov.l r4,@-r15
    mov r0,r4
{img_lz.unpack_body('gz')}    mov r4,r0
    mov r0,r1
    shll2 r0
    shll2 r1
    shll r1
    add r1,r0
    shll2 r1
    add r1,r0                       ; index * 44
    mov.l Z_recs,r1
    add r1,r0
    rts
    mov.l @r15+,r4
gz_prev:
    mov.l Z_prev,r0
    jmp @r0
    nop
.align 4
Z_recs:
    .long {GZ_RECS:#x}
Z_prev:
    .long {ACC_PREV:#x}
Z_id0:
    .word {GZ_ID0:#x}
.align 4
{img_lz.unpack_sub('gz')}
; ------------------------------------------------------------------ the PERFORM touch chain head (r4 touching, r5 x, r6 y, r7 raw)
gz_touch:
    tst r4,r4
    bt zt_prev                      ; a release: the stock resets the region
    mov.l T_region,r1
    mov.l @r1,r0
    cmp/eq #{GZ_REG},r0
    bt zt_held                      ; still held on the button
    cmp/eq #0x1e,r0
    bf zt_prev                      ; held on another region
    mov.l T_mode,r1
    mov.l @r1,r0
    cmp/eq #7,r0
    bf zt_prev                      ; not the PERFORM screen
    mov.l T_geng,r1
    mov.l @r1,r0
    tst r0,r0
    bt zt_prev                      ; no gate engine: no button
    mov.w T_py,r1
    mov r6,r2
    sub r1,r2
    mov #{PB_H},r1
    cmp/hs r1,r2
    bt zt_prev                      ; y outside
    mov r5,r2
    add #-{PSX},r2
    mov #{PB_BODY},r1
    cmp/hs r1,r2
    bt zt_prev                      ; x outside
    mov.l T_region,r1
    mov #{GZ_REG},r0
    mov.l r0,@r1                    ; ours
    mov.l T_gate,r1
    mov.l @r1,r0
    and #1,r0
    xor #1,r0
    mov.l r0,@r1                    ; GATE on / off
    sts.l pr,@-r15
    mov.l r14,@-r15
    mov.l T_fpm,r14
    mov.l T_recpack,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1                         ; the flash settings record (gt_pack heads its chain: byte 5 bit 7)
    nop
    mov.l @r15+,r14
    lds.l @r15+,pr
zt_held:
    rts
    nop
zt_prev:
    mov.l T_prev,r1
    jmp @r1
    nop
.align 4
T_region:
    .long {bm.REGION_VAR:#x}
T_mode:
    .long {bm.MODE_VAR:#x}
T_geng:
    .long {GATE_ENG:#x}
T_gate:
    .long {VAR_GATE:#x}
T_recpack:
    .long {REC_PACK:#x}
T_fpm:
    .long {FPM:#x}
T_prev:
    .long {TOUCH_PREV:#x}
T_py:
    .word {PSY}
.align 4
; ------------------------------------------------------------------ the PERFORM refresh wrapper: the previous refresh, then
; the two label nodes: label + GATE off / on while GATE_ENG != 0, the stock label else (SetImage only on a change)
gz_ui:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    mov.l U_prev,r0
    jsr @r0
    nop
    mov.l U_fpm,r14
    mov.l U_screen,r0
    mov.l @r0,r8
    tst r8,r8
    bt gu_ret
    mov #0,r13
gu_loop:
    mov r13,r0
    shll2 r0
    shll r0
    mov.l U_tab,r1
    add r0,r1                       ; r1 -> {{node, stock label, GATE off, GATE on}}
    mov.w @(2,r1),r0
    mov r0,r9                       ; the stock label
    mov.l U_geng,r2
    mov.l @r2,r2
    tst r2,r2
    bt gu_have                      ; no gate engine
    mov.l U_gate,r2
    mov.l @r2,r0
    tst #1,r0
    mov.w @(4,r1),r0                ; GATE off
    bt gu_off
    mov.w @(6,r1),r0                ; GATE on
gu_off:
    mov r0,r9
gu_have:
    mov.w @r1,r5
    extu.w r5,r5
    mov r8,r4
    mov.l U_getnode,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1
    nop
    tst r0,r0
    bt gu_next
    mov r0,r2
    mov #0x44,r0
    mov.l @(r0,r2),r1
    cmp/eq r9,r1
    bt gu_next                      ; already the image wanted
    mov r13,r0
    shll2 r0
    shll r0
    mov.l U_tab,r1
    add r0,r1
    mov.w @r1,r5
    extu.w r5,r5
    mov r8,r4
    mov r9,r6
    mov.l U_setimage,r1
    sts fpscr,r0
    and r14,r0
    lds r0,fpscr
    jsr @r1
    nop
gu_next:
    add #1,r13
    mov r13,r0
    cmp/eq #{len(PAGE_NODES)},r0
    bf gu_loop
gu_ret:
    lds.l @r15+,pr
    mov.l @r15+,r14
    mov.l @r15+,r13
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
.align 4
U_prev:
    .long {UI_PREV:#x}
U_fpm:
    .long {FPM:#x}
U_screen:
    .long {bm.SCREEN_VAR:#x}
U_tab:
    .long {GZ_TAB:#x}
U_geng:
    .long {GATE_ENG:#x}
U_gate:
    .long {VAR_GATE:#x}
U_getnode:
    .long {bm.GETNODE:#x}
U_setimage:
    .long {bm.SETIMAGE:#x}
"""
    CODE2_MAX = 0x400
    code2 = alloc(CODE2_MAX, 4)
    a2 = Asm(code2, {'GZ_LAST': GZ_LAST, 'GZ_CTAB': GZ_CTAB, 'GZ_SLOT': GZ_SLOT, 'GZ_TAG0': 0})
    a2.src(ASM2)
    c2 = a2.assemble()
    assert len(c2) <= CODE2_MAX, hex(len(c2))
    put_bytes(code2, c2)
    L2 = a2.labels
    put32(ACC_LIT, L2['gz_acc']); HOOKS.append([ACC_LIT, ACC_PREV, 'gz_acc'])
    put32(bm.TOUCH_LIT, L2['gz_touch']); HOOKS.append([bm.TOUCH_LIT, TOUCH_PREV, 'gz_touch'])
    put32(UI_SLOT, L2['gz_ui']); HOOKS.append([UI_SLOT, UI_PREV, 'gz_ui'])
    L.update(L2)
    END = (cur + 0xfff) & ~0xfff
    assert set(img[END - B:AREA_END - B]) <= {0xff}
    img = img[:END - B]
    AREA_END = END
    BTN = {'BUTTON': 1, 'code2': code2, 'code2_end': code2 + len(c2), 'GZ_ID0': GZ_ID0, 'GZ_REG': GZ_REG,
           'GZ_RECS': GZ_RECS, 'GZ_TAB': GZ_TAB, 'GZ_SLOT': GZ_SLOT, 'GZ_SLOT_SZ': GZ_SLOT_SZ, 'GZ_LAST': GZ_LAST,
           'GZ_CTAB': GZ_CTAB, 'GZ_STREAMS': saddr, 'PAGE_NODES': PAGE_NODES, 'LABEL_IMGS': LABEL_IMGS,
           'LABEL_POS': label_pos, 'PAGE_XY': [PAGE_X, PAGE_Y], 'RECT': [PSX, PSY, PB_BODY, PB_H],
           'ACC_LIT': ACC_LIT, 'ACC_PREV': ACC_PREV, 'TOUCH_LIT': bm.TOUCH_LIT, 'TOUCH_PREV': TOUCH_PREV,
           'UI_SLOT': UI_SLOT, 'UI_PREV': UI_PREV, 'LZ': sum(len(x) for x in streams_b)}

open(OUTP, 'wb').write(img)
labs = [ustr(struct.unpack_from('<I', r, 0)[0]) for r in recs]
print(f"gate: engine {ENGINE}, code {code_addr:#x}..{code_addr + len(code):#x}, area to {cur:#x}, words "
      f"{'own' if OWN_WORDS else 's03b'} VAR_GATE {VAR_GATE:#x} GATE_ENG {GATE_ENG:#x} ({u32(GATE_ENG)}), Utility row "
      f"{GATE_AT} of {len(recs)} (under {labs[GATE_AT - 1]}, above {labs[GATE_AT + 1]}), {len(HOOKS)} hook words"
      + (f"; GATE button: ids {BTN['GZ_ID0']:#x}..{BTN['GZ_ID0'] + 3:#x} ({BTN['LZ']} B streams, slot {BTN['GZ_SLOT']:#x} "
         f"{BTN['GZ_SLOT_SZ']} B), code {BTN['code2']:#x}..{BTN['code2_end']:#x}, area to {AREA_END:#x}" if BTN else
         "; no GATE button (3b's)" if BJR else "; no GATE button"))
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'stage': 'build_gate.py', 'ENGINE': ENGINE, 'AREA': AREA, 'AREA_END': AREA_END, 'AREA_USED': cur,
           'code': code_addr, 'code_end': code_addr + len(code), 'labels': L,
           'VAR_GATE': VAR_GATE, 'GATE_ENG': GATE_ENG, 'G_STATE': G_STATE, 'G_SLOT': G_SLOT, 'OWN_WORDS': OWN_WORDS,
           'GATE_BIT': list(GATE_BIT), 'chain': {'pack': pack_next, 'unpack': unpack_next},
           'ARR': ARR, 'CNT': CNT, 'NREC': len(recs), 'GATE_AT': GATE_AT, 'LABEL': GLABEL, 'TEXT': GATE_TEXT,
           'DISP': DISP, 'COMMIT': COMMIT, 'PLAY_POOLS': [[p, s, l] for p, s, l, u in PLAY_POOLS],
           'KSTEP_POOLS': [p for p, u in KSTEP_POOLS] if ENGINE == 'stock' else [],
           'PRESS_POOLS': [p for p, u in PRESS_POOLS] if ENGINE == 'stock' else [], 'HOOKS': HOOKS, **BTN},
          open(OUTP + '.syms.json', 'w'), indent=1)
