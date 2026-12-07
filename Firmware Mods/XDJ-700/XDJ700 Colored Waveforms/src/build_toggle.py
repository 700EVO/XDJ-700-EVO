"""The WAVEFORM COLOR value routines (getter / setter) and the two 3Band clamp fixes.

Stage 2 of the project: input is the output of build_rgb.py.  The menu that uses them is MY SETTINGS (build_mysettings.py,
stage 7): BROWSE > MENU > MY SETTINGS > [WAVEFORM COLOR] > BLUE / RGB / 3Band, like the XDJ-1000MK2.  The value is the
one the MK2 uses: byte 10 of the device-settings block, 1 = BLUE, 3 = RGB, 4 = 3Band.
(This stage adds no UTILITY row; the UTILITY menu is stock.)

SAME LOGIC AS THE MK2's SHORTCUT PAGE (see SHORTCUT_PAGE_MK2.md).  A tap on BLUE / RGB there runs the handlers
FUN_0951ef92 / FUN_0951f0a8: device-ready check FUN_0944533c(player, slot) == 1, then FUN_094454f8(player, slot, 1|3),
nothing else.  FUN_094454f8 stores the value in byte 10 of the live per-player block (local memory), flags the device
entry, and posts event 0x1000 to the settings task, which applies the block to the per-device table (what the renderers
read) and writes DEVSETTING.DAT to the stick.  The 700 contains the identical routines, unused: FUN_08cfaa94 (= ready
check) and FUN_08cfac26 (= setter).  The setter below does exactly that sequence:
    player = this player's number (computed like the stock routines do), slot = 3 (USB), value = 1 / 3 / 4
    if FUN_08cfaa94(player, 3) == 1:  FUN_08cfac26(player, 3, value)
    else:                             DEVSET_COLOR = value
With a stick it writes NOTHING itself: not the table byte, not the block, not the file.  Consequences:
  * the value lives in the stock per-device byte DEVSET_COLOR, which the three renderers and the getter read.  The stock
    mount code imports DEVSETTING.DAT into that same byte (and the live block) the moment a stick is mounted, so the
    menu and the waveforms follow the import with no extra code, and the file on the stick holds what was chosen;
  * no USB stick (ready check fails) = the value goes straight into DEVSET_COLOR, so the colour can be chosen for tracks
    loaded over LINK (MY SETTINGS is reachable while browsing LINK).  Nothing is written to a file; it holds until a
    stick is mounted and its DEVSETTING.DAT is imported over it (or the power is cut).
After the stock call the setter sleeps (stock dly_tsk, 2 ticks at a time, at most 25 times) until the table byte equals
the value, so the waveforms already show the new colour when the menu closes -- it only watches, and gives up silently.
Returns r0 = 1 when the stock routine took the value (it goes to the stick), 0 otherwise (no stick / refused).

NO PLAYER COPY (PLAYER_COPY = False).  The player keeps no colour of its own: every boot starts BLUE (wc_unpack) and a
stick's DEVSETTING.DAT decides at mount (the stock path) - as the MK2, which has no player copy.  The setter still calls the
flash settings-record packer (REC_PACK, through wc_pack), which keeps record byte 5 whole.  The hooks chain like the Tweaks
stages (wc_pack / wc_unpack in front of whatever already hooked the record, or the stock entry on a stock app).  Why no
copy: the stock settings task repacks the record every 313 loop passes and at LINK join / leave, so a copy would follow the
stick's colour with a lag instead of the last pick.  The optional copy would sit in byte 5 bits 6..7, not in byte 6: the
stock packer body (0x08d69ee6..0x08d69efc, after the hooks) writes byte 6 bits 1..3 = the player number
(XDJ700 Combined/docs/SETTINGS_RECORD.md).

  wc_get()      -> 0 BLUE / 1 RGB / 2 3Band   (from DEVSET_COLOR)     at AREA (0x080fc300)
  wc_set(index) -> r0 = 1 saved to the stick, 0 not; then runs the record packer (no colour kept)   right behind it
  wc_pack / wc_unpack  flash record byte 5 kept whole (bit 6 = Tweaks PHASE METER STACKED, bit 7 = Tweaks GATE CUE) / BLUE at boot, chained
                       (0x080fc3bc / 0x080fc404 on the standalone build)

usage: build_toggle.py <in app (build_rgb output)> <out app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
# the byte the three waveform renderers read: the stock per-device settings byte 10 of this player
# (build_rgb.py DEVSET_COLOR), and the stock routine that changes it the way the MK2 does
DEVSET_COLOR = 0x0a8be93a
STOCK_SETTER = 0x08cfac26                      # FUN_08cfac26(player, slot, value) == MK2 FUN_094454f8
USB_SLOT = 3
READY_CHECK = 0x08cfaa94                       # FUN_08cfaa94(player, slot) -> 1 if the device is ready (== MK2 FUN_0944533c)
PLAYER_TABLE = 0x0a8be54c                      # table the stock routines read the own player number from (+0x98 / +0x0 / +0x9c)
DLY_TSK = 0x08e0335c                           # stock dly_tsk(ticks): put the calling task to sleep
WAIT_TICKS, WAIT_LOOPS = 2, 25
LIVE_BLOCK_B10 = 0x0a8d022a                    # byte 10 of this player's live USB settings block (what FUN_08cfac26 writes)

# flash settings record (same chain as the Tweaks stages; see XDJ700 Tweaks/src/build_hotcue.py).  The record keeps no
# colour (PLAYER_COPY below is off): boot = BLUE.  The optional player copy keeps the colour in
# byte 5 bits 6..7 (0 BLUE / 1 RGB / 2 3Band; not byte 6 bits 3..4: the stock packer body rewrites byte 6 bits
# 1..3 with the player number).  The stock packer / unpacker and the other hooks never touch byte 5 bits 6..7.  A stick's DEVSETTING.DAT imports byte 10 over DEVSET_COLOR at mount (the stock
# path), so a stick overrides a flash copy -- as the MK2 / CDJ-3000 follow the stick.
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a

AREA = 0x080fc300                              # free 0xFF padding behind the build_rgb cave (which ends below 0x080fc300)
AREA_END = 0x080fd000                          # build_overview.py's cave follows at 0x080fd002 (the free check covers the
                                               # bytes written, not the whole area - the Beat Jump arrows stage uses the 0xff run after our code)
CODE_MAX = 0x400

src = open(sys.argv[1], 'rb').read()
img = bytearray(src)


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]


# (the free check is at the write below, on the bytes the code takes)
# the stock routine we call: prologue (push r11..r14, pr, macl), and the literals it dereferences
assert [u16(STOCK_SETTER + 2 * i) for i in range(6)] == [0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x4f12], "FUN_08cfac26 moved"
assert u32(0x08cfae74) == 0x0a8d022a and u32(0x08cfae84) == 0x0ba34c7c and u32(0x08cfae88) == 0x0a8bcde8
assert u32(0x08cfac78) == PLAYER_TABLE and u32(0x08cfac7c) == 0x0a8be6b0           # the tables FUN_08cfaa94 / FUN_08cfac26 read
assert [u16(READY_CHECK + 2 * i) for i in range(5)] == [0x4f12, 0xd678, 0xe098, 0x600c, 0x006e], "FUN_08cfaa94 moved"
assert [u16(DLY_TSK + 2 * i) for i in range(4)] == [0x2fe6, 0x4f22, 0x7ff8, 0xd21a], "dly_tsk moved"


def hw(a, n): return [u16(a + 2 * i) for i in range(n)]


ENTRY_PATCH = (0xd001, 0x402b, 0x0009)
PACK_HOOKED = hw(REC_PACK, 3) == list(ENTRY_PATCH)
UNPACK_HOOKED = hw(REC_UNPACK, 3) == list(ENTRY_PATCH)
if not PACK_HOOKED:
    assert hw(REC_PACK, 5) == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6], "packer prologue"
if not UNPACK_HOOKED:
    assert hw(REC_UNPACK, 6) == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43], "unpacker prologue"
pack_next = hex(u32(REC_PACK + 6)) if PACK_HOOKED else 'wc_pack_replay'
unpack_next = hex(u32(REC_UNPACK + 8)) if UNPACK_HOOKED else 'wc_unpack_replay'

# ---------------------------------------------------------------- the record hooks: player copy or fixed default
# The player keeps NO colour of its own.  wc_unpack sets BLUE at every boot whatever the record holds, wc_pack keeps
# byte 5 whole; a stick's DEVSETTING.DAT byte 10 still imports over DEVSET_COLOR at mount
# (the stock path) - the MK2's behaviour (it has no player copy).  Why: the stock settings task repacks the record every
# 313 loop passes and at LINK join / leave, so a copy would follow the STICK's colour with a lag instead of the last pick.
# PLAYER_COPY = True would keep the colour in the record instead.  Both
# variants have the same size (nop padding behind the jmp), so no later address moves (asserted below).
PLAYER_COPY = False
# byte 5 bit 6 is Tweaks s10's PHASE METER STACKED: the player copy (which writes the
# colour into bits 6..7) and STACKED cannot both be built.  byte 5 bit 7 is the Tweaks GATE CUE
# stage's (s15i): wc_pack keeps the whole byte (`and #0xff`, same size); PLAYER_COPY = True is refused below
assert not PLAYER_COPY, "PLAYER_COPY: byte 5 bits 6..7 are PHASE METER STACKED (T6-12) and GATE CUE (T6-13) now"
_WC_PACK_COPY = """wc_pack:                       ; FUN_08d69b92 entry: byte 5 bits 6..7 of the CURRENT record buffer = colour code
    mov.l WP_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                    ; index * 40
    mov.l WP_buf,r1
    add r1,r2
    mov.b @(5,r2),r0
    and #0x3f,r0               ; clear bits 6..7, keep the rest (stock bits 0..2, the QUANTIZE BEAT VALUE bits 3..5)
    mov r0,r3
    mov.l WP_tab,r1
    mov.b @r1,r0               ; DEVSET_COLOR: 1 BLUE / 3 RGB / 4 3Band
    extu.b r0,r0
    cmp/eq #4,r0
    bt wkp_3b
    cmp/eq #3,r0
    bf wkp_put                 ; BLUE / unknown -> code 0
    bra wkp_enc
    mov #0x40,r0               ; RGB -> code 1 << 6
wkp_3b:
    mov #-128,r0               ; 3Band -> code 2 << 6 (0x80; mov.b below stores only the low byte)
wkp_enc:
    or r0,r3                   ; (constants, not shifts: the hook must not outgrow its old size - Beat Jump stage 3c's
                               ;  code follows it in the Combined build)
wkp_put:
    mov r3,r0
    mov.b r0,@(5,r2)
    mov.l WP_next,r0
    jmp @r0
    nop
"""
_WC_UNPACK_COPY = """wc_unpack:                     ; boot: r4 = record bytes, r5 = flag (0 = no record) -> DEVSET_COLOR
    mov #1,r3                  ; default BLUE
    tst r5,r5
    bt wku_set
    mov.b @(5,r4),r0
    shlr2 r0
    shlr2 r0
    shlr2 r0                   ; >> 6
    and #3,r0                  ; bits 6..7 -> code 0..3
    tst r0,r0
    bt wku_set                 ; 0 -> BLUE
    cmp/eq #1,r0
    bf wku_c2
    bra wku_set
    mov #3,r3                  ; RGB
wku_c2:
    cmp/eq #2,r0
    bf wku_set                 ; 3 (unused) -> BLUE
    mov #4,r3                  ; 3Band
wku_set:
    mov.l WU_tab,r1
    mov r3,r0
    mov.b r0,@r1
    mov.l WU_next,r0
    jmp @r0
    nop
"""
_WC_PACK_DEFAULT = """wc_pack:                       ; FUN_08d69b92 entry: byte 5 of the CURRENT record buffer KEPT (no player copy)
    mov.l WP_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2                    ; index * 40
    mov.l WP_buf,r1
    add r1,r2
    mov.b @(5,r2),r0
    and #0xff,r0               ; keep every bit (stock bits 0..2, the QUANTIZE BEAT VALUE bits 3..5,
                               ; bit 6 = Tweaks s10's PHASE METER STACKED, bit 7 = the
                               ; Tweaks GATE CUE stage s15i's, packed in front of this hook)
    mov.b r0,@(5,r2)
    mov.l WP_next,r0
    jmp @r0
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
"""
_WC_UNPACK_DEFAULT = """wc_unpack:                     ; boot: DEVSET_COLOR = BLUE (1) whatever the record holds (no player copy)
    mov.l WU_tab,r1
    mov #1,r0
    mov.b r0,@r1
    mov.l WU_next,r0
    jmp @r0
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
"""
WC_PACK_SRC = _WC_PACK_COPY if PLAYER_COPY else _WC_PACK_DEFAULT
WC_UNPACK_SRC = _WC_UNPACK_COPY if PLAYER_COPY else _WC_UNPACK_DEFAULT

# ---------------------------------------------------------------- getter / setter
asm = f"""
wc_get:
    mov.l L_tab,r1
    mov.b @r1,r0               ; device byte: 1=BLUE, 3=RGB, 4=3Band
    cmp/eq #4,r0
    bt wc_g2                   ; 4 -> index 2 (3Band)
    cmp/eq #3,r0
    movt r0                    ; 3 -> index 1 (RGB), else 0 (BLUE)
    rts
    nop
wc_g2:
    rts
    mov #2,r0
wc_set:
    sts.l pr,@-r15
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov r4,r0
    mov #2,r1
    cmp/eq r1,r0               ; menu index 2 -> value 4 (3Band)
    bt wc_s3b
    cmp/eq #1,r0
    movt r0
    shll r0
    add #1,r0                  ; index 0 -> 1 (BLUE), 1 -> 3 (RGB)
    bra wc_sv
    mov r0,r8
wc_s3b:
    mov #4,r8
wc_sv:
    mov.l L_ptab,r1            ; this player's number, exactly as FUN_08cfaa94 / FUN_08cfac26 derive it
    mov #-104,r0
    extu.b r0,r0
    mov.l @(r0,r1),r0
    cmp/eq #1,r0
    bt wc_alt
    mov.l @r1,r9
    tst r9,r9
    bf wc_have
wc_alt:
    mov #-100,r0
    extu.b r0,r0
    mov.l @(r0,r1),r9
wc_have:
    mov r9,r4                  ; the MK2 handler's check: is the USB device ready?
    mov.l L_ready,r1
    jsr @r1
    mov #{USB_SLOT},r5
    cmp/eq #1,r0
    bf wc_nostick
    mov r9,r4                  ; the MK2 call: setter(player, slot, value)
    mov #{USB_SLOT},r5
    mov r8,r6
    mov.l L_stock,r1
    jsr @r1
    nop
    mov.l L_blk,r1             ; accepted (the live block now holds the value)?  then let the settings task apply it
    mov.b @r1,r0
    cmp/eq r8,r0
    bf wc_rej
    mov #{WAIT_LOOPS},r9
wc_wait:
    mov.l L_tab,r1
    mov.b @r1,r0
    cmp/eq r8,r0
    bt wc_done
    mov.l L_dly,r1
    jsr @r1
    mov #{WAIT_TICKS},r4
    dt r9
    bf wc_wait
    bra wc_done
    nop
wc_nostick:
    mov.l L_tab,r1             ; no stick to store it on: set this player's colour byte directly (the renderers and
    mov.b r8,@r1               ; the getter read it); a stick mounted later imports its own DEVSETTING.DAT over it
wc_rej:
    bra wc_out
    mov #0,r0                  ; r0 = 0: nothing went to the stick (no stick, or the stock routine refused it)
wc_done:
    mov #1,r0                  ; r0 = 1: the stock routine took it (the settings task writes DEVSETTING.DAT)
wc_out:
    mov.l r0,@-r15             ; persist the active colour to the player's flash record on every path: the packer reads
    mov.l L_pack,r1            ; DEVSET_COLOR, compares with the stored record and writes the sector only when it changed
    jsr @r1
    nop
    mov.l @r15+,r0
    mov.l @r15+,r9
    mov.l @r15+,r8
    lds.l @r15+,pr
    rts
    nop
.align 4
L_tab:
    .long {DEVSET_COLOR:#x}
L_stock:
    .long {STOCK_SETTER:#x}
L_blk:
    .long {LIVE_BLOCK_B10:#x}
L_ptab:
    .long {PLAYER_TABLE:#x}
L_ready:
    .long {READY_CHECK:#x}
L_dly:
    .long {DLY_TSK:#x}
L_pack:
    .long {REC_PACK:#x}

; ---------------------------------------------------------------- flash settings record (chained like the Tweaks stages)
{WC_PACK_SRC}wc_pack_replay:                ; (stock app: we are the first hook) the displaced pushes, then the stock packer body
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l r13,@-r15
    mov.l r14,@-r15
    mov.l WP_cont,r0
    jmp @r0
    nop
{WC_UNPACK_SRC}wc_unpack_replay:              ; (stock app) push r13, r14, pr; tst r5,r5; bt/s skip; mov r4,r13
    mov.l r13,@-r15
    mov.l r14,@-r15
    sts.l pr,@-r15
    tst r5,r5
    bt/s wku_skip
    mov r4,r13
    mov.l WU_cont,r0
    jmp @r0
    nop
wku_skip:
    mov.l WU_skip,r0
    jmp @r0
    nop
.align 4
WP_idx:
    .long {REC_IDX:#x}
WP_buf:
    .long {REC_BUF:#x}
WP_tab:
    .long {DEVSET_COLOR:#x}
WP_next:
    .long {pack_next}
WP_cont:
    .long {REC_PACK_CONT:#x}
WU_tab:
    .long {DEVSET_COLOR:#x}
WU_next:
    .long {unpack_next}
WU_cont:
    .long {REC_UNPACK_CONT:#x}
WU_skip:
    .long {REC_UNPACK_SKIP:#x}
"""
a = Asm(AREA); a.src(asm); code = a.assemble()
assert len(code) <= CODE_MAX
assert AREA + len(code) <= AREA_END, f"toggle code {len(code):#x} B"
assert set(img[AREA - B:AREA - B + len(code)]) == {0xff}, "cave area not free"
img[AREA - B:AREA - B + len(code)] = code
WC_GET, WC_SET = a.labels['wc_get'], a.labels['wc_set']
assert (a.labels['wc_pack_replay'] - a.labels['wc_pack'], a.labels['wc_unpack_replay'] - a.labels['wc_unpack']) == (56, 46), \
    "record hooks changed size (both PLAYER_COPY variants must stay 56 / 46 bytes)"
assert WC_GET == AREA
# install the record hooks: chain in front of whatever is there (combined build), or patch the stock entry (standalone)
Lb = a.labels
if PACK_HOOKED:
    struct.pack_into('<I', img, REC_PACK + 6 - B, Lb['wc_pack'])
else:
    img[REC_PACK - B:REC_PACK - B + 10] = struct.pack('<HHH', *ENTRY_PATCH) + struct.pack('<I', Lb['wc_pack'])
if UNPACK_HOOKED:
    struct.pack_into('<I', img, REC_UNPACK + 8 - B, Lb['wc_unpack'])
else:
    img[REC_UNPACK - B:REC_UNPACK - B + 12] = struct.pack('<HHHH', *ENTRY_PATCH, 0x0009) + struct.pack('<I', Lb['wc_unpack'])

# ---- accept the 3Band colour value (4) through the stock DEVSETTING import validator.
# The stock settings-block validator FUN_08cfa870 accepts only {1,2,3} for the waveform-colour byte (byte 10 of the
# live block 0x0ba153a4) and clamps anything else to 1 (blue) -- so a rekordbox stick with WAVEFORM COLOR = 3Band
# (DEVSETTING.DAT byte 0x72 = 4) would be imported as BLUE and the renderers would never see mode 4.  Value 2 is unused for the
# waveform colour (only 1 = blue, 3 = RGB are stock), so repoint that check to 4: the validator then accepts {1,4,3}.
# With this patch a 3Band stick imports as device byte 0x0a8be93a = 4.
WC_VALIDATE = 0x08cfa8c8                                                     # the byte-10 'cmp/eq #2,r0' in FUN_08cfa870
assert u16(WC_VALIDATE) == 0x8802, hex(u16(WC_VALIDATE))                     # cmp/eq #2,r0
struct.pack_into('<H', img, WC_VALIDATE - B, 0x8804)                         # -> cmp/eq #4,r0

# ---- the WAVEFORM-COLOUR SETTER FUN_08cfac26 has its OWN value clamp (accepts {1,2,3}, else ->1) at its top
# (0x08cfac96 'cmp/eq #2,r0'); the fix above only covers the import/apply validator FUN_08cfa870.  Without this,
# selecting 3Band (value 4) in a menu would be clamped to 1 (BLUE) -- 3Band could only be set via a
# rekordbox-exported DEVSETTING.  Value 2 is unused for the waveform colour, so accept 4 instead.
WC_SETTER_CLAMP = 0x08cfac96
assert u16(WC_SETTER_CLAMP) == 0x8802, hex(u16(WC_SETTER_CLAMP))             # cmp/eq #2,r0 in FUN_08cfac26
struct.pack_into('<H', img, WC_SETTER_CLAMP - B, 0x8804)                     # -> cmp/eq #4,r0  (3Band settable)

open(sys.argv[2], 'wb').write(img)
json.dump({'wc_get': WC_GET, 'wc_set': WC_SET, 'wc_pack': Lb['wc_pack'], 'wc_unpack': Lb['wc_unpack'], 'player_copy': PLAYER_COPY,
           'chain': {'pack': int(pack_next, 16) if PACK_HOOKED else Lb['wc_pack_replay'],
                     'unpack': int(unpack_next, 16) if UNPACK_HOOKED else Lb['wc_unpack_replay']}},
          open(sys.argv[2] + '.syms.json', 'w'))
print(f"colour value routines: get {WC_GET:#x}, set {WC_SET:#x}, code to {AREA + len(code):#x}; 3Band clamps patched; "
      f"record hooks wc_pack {Lb['wc_pack']:#x}, wc_unpack {Lb['wc_unpack']:#x}")
print("sha256", hashlib.sha256(img).hexdigest())
