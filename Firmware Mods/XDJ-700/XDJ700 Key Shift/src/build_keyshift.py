"""build_keyshift.py <in app.bin> <out app.bin> <stock 700 app.bin> <MK2 app.bin> [<in syms.json>]

KEY SHIFT, stage 1 (GUI): a view of the PERFORM screen, built on the Combined full app after its last stage
(the Filter's TRACK FILTER screens, stage 19; its syms: the shared unpack buffer SLOT, its LAST, the screen table copy SCR).

* node 8 (PERFORM, the perform panel's own) back at the stock x (642) with our images: PERFORM in the Combined style at
  the stock width + the TRANSPORT / KEY SHIFT block under it (ks_art.py); the perform screen's PERFORM id table
  (RAM 0x0e735ff0, 4 kinds) holds our ids, rewritten by the refresh when the view changes (TRANSPORT / KEY SHIFT
  images; the KEY SHIFT ones run down to y 236 in black: they cover the right column's CUE / LOOP CALL label, arrows
  and line).
* the KEY SHIFT view (refresh wrapper, after the screen's own refresh chain): the beat loop area (container 144, its
  BEAT JUMP row inside) hidden, pad A's group (164) visible, every image of pad A (146..163) shows the key shift row
  (504 x 63: in front of the rest of the hot cue row, it hides it), node 145 the SHIFT label, MEMORY - DELETE's two
  images (244, 245) the MASTER TEMPO button; each node's own image is kept and given back in the TRANSPORT view.
  The row is drawn at run time into its buffer (ks_art.render_row is its model): the stored base, the pressed piece,
  the lit bars, the key names (MK2 system font, ink-centred) and the shift.
* the full-size detail waveform: the perform refresh's one call of the drawability check (literal 0x08dc2800) comes
  here: in the KEY SHIFT view the strip surface goes, the main screen's surface (G 0x0e736160) is made at y 64 as the
  main screen makes it at y 170, and the main screen's renderer FUN_08dc39b6 draws it; then back after the strip code
  (0x08dc26d6). The TRANSPORT view and the screen's exit remove it again.
* touches (handler chain head): the toggle flips the view (both views); in the KEY SHIFT view '-' / RESET / '+' change
  the shift (+-12), MASTER TEMPO toggles (stage 1: our own state; the engine's comes with the key handling), every
  other touch on the hidden transport controls is swallowed (REV and QUANTIZE stay stock).
* images: our ids after the Filter's (its CMAX); compressed (img_lz), unpacked into the Filter's SLOT (the shared tail,
  only used by the TRACK FILTER screens, never on screen with PERFORM; grown to our buffers when they are larger: the
  Filter's is 136 KB, ours 162 KB, SLOT_EXT in the syms): when the Filter has unpacked
  something there since (its LAST != -1) our buffers count as lost and its LAST goes back to -1."""
import sys, struct, json, hashlib, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4asm import Asm
import img_lz
import ks_art

B = 0x08000000
inp, outp, stock_path, mk2_path = sys.argv[1:5]
syms_path = sys.argv[5] if len(sys.argv) > 5 else inp + '.syms.json'
img = bytearray(open(inp, 'rb').read())
app700 = open(stock_path, 'rb').read()
mk2 = open(mk2_path, 'rb').read()
S = json.load(open(syms_path))
sym = lambda k: int(S[k], 16) if isinstance(S[k], str) else S[k]

u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]


def put16(a, v):
    struct.pack_into('<H', img, a - B, v & 0xffff)


def put32(a, v):
    struct.pack_into('<I', img, a - B, v & 0xffffffff)


DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28


def rom(a):
    assert DATA_RAM <= a < DATA_RAM + (DATA_ROM_END - DATA_ROM), hex(a)
    return a - DATA_RAM + DATA_ROM


# ---- the firmware's own (stock 1.15 addresses, checked)
GETNODE, SETIMAGE = 0x08db57b4, 0x08db580a
FPMASK = 0xffe7ffff
SCREEN_VAR = 0x0e735fbc          # the perform screen object
MODE_VAR = 0x0ba371d4            # UI mode, 7 = PERFORM
REGION_VAR = 0x0c0e75bc          # the touch region held (0x1d dead, 0x1e none)
PSTATE = 0x0b6c4264              # the player state: 0 = no track loaded (the needle countdown's / 8 hot cues' PSTATE)
TOUCH_LIT = 0x08d5278c           # the touch handler chain's head
LOOKUP_FN, LOOKUP_REENTRY, IMGDIR = 0x08b29708, 0x08b29728, 0x08100000
WAVE_LIT, WAVE_CALL, WAVE_RET = 0x08dc2800, 0x08dc258c, 0x08dc26d6
DRAWABLE, MAIN_RENDER = 0x08db3f4a, 0x08dc39b6
MAIN_SURF, STRIP_SURF = 0x0e736160, 0x0e735fb8
# the main renderer's surface as the main screen makes it: x 116 / 504 px stock, x 99 / 536 px
# after the Combined's wide detail stage (wd19: canvas row 0x430, the renderer's copy writes 536 px a row); read from the
# input (the main canvas' memset size, 143 rows)
WF_X, WF_W = {143 * 0x3f0: (116, 504), 143 * 0x430: (99, 536)}[u32(0x08dc3b4c)]
# the clear rect's {width, height} word L_whsize is written with + / * (WF_W + 143 * 65536 = 0x008f0218 for 536 x 143):
# an '|' / '<<' form is refused by sh4asm unless parenthesised
SURF_CREATE, SURF_ACC, SURF_COL, SURF_RECT, SURF_DESTROY = 0x08c2d510, 0x08c2acc0, 0x08c2ad4e, 0x08c2d31a, 0x08db5e40
MEMSET = 0x08e1d954
N8TAB = 0x0e735ff0               # the perform screen's PERFORM ids {lit, lit + pressed, normal, pressed}
PERF_EXIT = 0x08dc2740
PERF_DESC = 0x08e3b4dc
MT_FLAG = 0x0b6c4308             # the MASTER TEMPO SETTING, a byte: 1 on / 0 off, toggled by the key (FUN_08d32762) and
                                 # read by the deck state machine FUN_08d36260. NOT 0x0b6c3c14: that
                                 # word is the engine's "master tempo engaged" state, which FUN_08d36260 clears in the deck
                                 # states 2..10 (pause, cue, ..) and sets only with the setting on and a tempo offset, so a
                                 # stop would look like a switch and reset the shift (the emulator's deck keeps the
                                 # word at 1 while paused, the player's does not)
TEMPO_SET = 0x0b6c2c58           # the deck's TEMPO SETTING, a signed halfword in 0.01 % (-1000 = -10.00 %), turned into
                                 # the speed by FUN_08d36260 (2^20 x (1 + t / 10000)). NOT the title's source: stage 2's
                                 # SPEED (word 0 of the deck blocks) is no source either, because the
                                 # XDJ-1000MK2 engine (8 Hot Cue Preload builds) sends 1.0 there in its block cases 5 / 6
                                 # (MK2 0x093166f2.., whatever the tempo) and the deck's speed word 0x0b6c2c50 is the
                                 # effective speed (1.0 / 0 in some states) - both reach the player paused, not the emulator.
                                 # The tempo setting carries the JOG'S PITCH BEND, and the key must follow the pitch fader
                                 # only. The two stock writers (0x08d44912.., 0x08d46208..) store JOG_FLAG ? FADER_BENT : FADER_TEMPO, and
                                 # the jog counter's delta handler FUN_08d44ff4 sets JOG_FLAG while the jog turns, the tempo
                                 # task FUN_08d45700 then makes FADER_BENT = FADER_TEMPO +- the bend (0x08d45c66..)
FADER_TEMPO = 0x0b6c4088         # the PITCH FADER'S TEMPO as applied, a signed halfword in 0.01 % (the title's source):
                                 # the fader handler FUN_08d49e68 writes it from the fader (TEMPO RANGE scaled
                                 # and clamped, 0 with 0x0b6c4300 set; 0x08d4a4b8 / 0x08d4a1a4), the stock's own getter
                                 # FUN_08d4d3cc returns it; no jog bend in it. TEMPO_SET = it whenever the jog is still, so
                                 # nothing else changes: the key keeps following the fader while playing, paused or cued
                                 # and the DSP side (stage 2) is untouched
JOG_FLAG, FADER_BENT = 0x0b6c4023, 0x0b6c4044   # the jog bending (byte), the fader + the jog's bend (halfword)
MT_RAW, MT_BIT = 0x55, 0x04      # its raw key bit (gdb, the physical key held: report 0x15 bit 0x10 -> buffer +0x55 bit 4)
RAWKEYS = 0x0b6c7a28             # the raw key buffer
# the physical MASTER TEMPO key: a short press toggles at its release, a long press opens the KEY
# SHIFT view without toggling; a toggle = the raw bit pulsed. The pulses are timed in MILLISECONDS on the stock's own
# clock (counting mapper calls would give 30 ms at the emulator's ~265 calls a second but 80 ms at 100 a second):
# P_TICK = FUN_08cfbf5c, the low word of uITRON get_tim
# (FUN_08e03318: the system time in ms, the two words 0x0b0e5d0c + 0x0b0e60a8 added with the CPU locked), the clock the
# stock panel task times its own key hold with in this same function (0x08d50a72: t0 = P_TICK(), then
# FUN_08cfbf70(t0, 3000) = (P_TICK() - t0, unsigned) >= 3000) and the stock SYNC touch handler FUN_08d531f8 its 1 s
# hold (t armed at 0x08d53262, FUN_08cfbf70(t, 1000) at 0x08d53304; the MK2 twin FUN_09540e52 the same: a tap acts at
# its release, the long press at 1000 ms). One P_TICK per mapper call; FUN_08cfbf70's test inline on it (wraps at 2^32
# ms as the stock). [The long press is counted in calls, see below.] A pulse sets its bit
# from its first call on until a call at least PULSE_MS after the first that is also at least its PULSE_CALLS-th (2:
# a stalled panel task still shows the bit on two reports - which PULSE_MS alone already gives, a pulse's first call
# being 0 ms after its start: the calls floor only adds something from 3 on).
# The LONG press is counted in panel-task calls, exactly as the stock touch keys' long press (SHORTCUT on the REKORDBOX tile,
# FILTER's "- EDIT", BACK): the stock key state machine FUN_08db1f82 counts one tick per call of the key scan
# FUN_08d537f6, which the panel task (0x08d50868) calls once per iteration right after the key mapper we wrap (the
# mapper once per iteration in either branch, 0x08d5089c / 0x08d508ce; only FUN_08cf350c() == 3 skips the key scan),
# and moves a held key to stage 2 (its long press) when ticks > the stage threshold table's word 1 (ROM 0x080d460c:
# 0, 166, 333): at the 167th call.  So LONG_N = that word + 1, read from the input; W3_HOLD (1 = the press's first
# call) is the same tick count.  Same calls, same moment, whatever the panel rate.  The pulses are in ms on P_TICK.
P_TICK = 0x08cfbf5c
TOUCH_STAGES = 0x080d460c                      # the stock key state machine's stage thresholds (ROM data)
PULSE_MS = int(os.environ.get('KS_MT_PULSE_MS', '40'), 0)
PULSE_CALLS = int(os.environ.get('KS_MT_PULSE_CALLS', '2'), 0)
assert 1 <= PULSE_MS <= 127 and 2 <= PULSE_CALLS <= 127, (PULSE_MS, PULSE_CALLS)
# the stock mapper's early-out: FUN_08d51a56 asks FUN_08b2abd2 for the word 0x0e709f30 and,
# when it is 1, returns at once (0x08d51a76 cmp/eq #1, 0x08d51a7e bra 0x08d526f2): no memset, no mapping, the raw
# buffer keeps the call before's bytes, ours included. Only the debug console's virtual key command FUN_08b2abd8 sets
# it (1 while its key is down; 0x08b2b30a clears it). ks_mapper then reads no physical key that call (HOLD / T0 kept):
# the MASTER TEMPO bit there is its own pulse of the call before (read back as a press it would be re-pulsed for as
# long as the word stayed 1: a toggle per pulse) or the console's own key (left to the stock, as without us).
DBGKEY = 0x0e709f30
# PERFORM is opened by pressing its own (touch) key for the stock: raw key buffer +0x66 bit 0x08 (seen with a touch
# held on the button; mirror +0x9a as MASTER TEMPO's +0x89), so the stock keeps the screen it came from for the return
PF_RAW, PF_BIT = 0x66, 0x08
MAPPER, MAPPER_LIT = 0x08d51a56, 0x08d50ad0   # the panel report -> raw key buffer mapper (after the touch handler: a
                                              # physical key's byte written there wins over a touch handler's bit)
MAIN_MODE = 1
LOAD_HOOK, LOAD_KIND_AT = 0x08b84dee, 0x38c   # the browse task's load handler FUN_08b84880, hooked by the Filter (its
                                              # `mov.l @(4,pc),r0; jmp @r0; nop; .long fl_load`); kind @(0x38c, r15),
                                              # 0x11 = a load (every load this deck starts, any source)
TITLE_COPY, TITLE_LIT, TITLE_CALL = 0x08db45fc, 0x08db6048, 0x08db5e92   # the UI's copy of the title model, each frame
DISP = 0x0ba39ab4                # its table: 2 lines x 8 entries x 0x220 B {.., +0x28 length, +0x2a UTF-16 text}
TITLE_TXT = DISP + 0x2a          # the main screen: line 0 entry 0 = the title, line 1 entry 0 = the key
KEY_LEN, KEY_TXT = DISP + 0x110c + 0x28, DISP + 0x110c + 0x2a
# the key's colour (the key is greyed, like menu bar titles in the background, when it is not
# perfectly on key): every entry's word +0x10 is its COLOUR INDEX. The title bar's text setter FUN_08db7c4a (node,
# index, line, entry, alt) reads it (mov.l @(16,r6),r5 at 0x08db7c98) and stores the colour table 0x0e734870's entry
# {normal, alt}[index] (index >= 12: none) into the text node's +0x28 before SetText / SetVisible (both mark the layer
# for a redraw, every call); the main screen's refresh FUN_08dc4830 calls it every refresh through FUN_08dc1426 for the
# title (line 0) and the key (line 1, entry 0, alt 0). The stock greys the title the same way: with another screen on top
# (header byte 0x0ba39a60 bit 3, set by the model writer FUN_08db15e0) FUN_08db7c4a takes index 1 for line 0 (mov #1,r5
# at 0x08db7cb2) = 0xff808080, the grey the MK2 font stage's tinted rows 13..20 draw on the coloured bars (its key line
# is hidden then). Index 1 into the key's word after the copy (the copy rewrites the whole model every frame: struct
# copy 0x226c B 0x0ba34f2c -> 0x0ba39a60 at 0x08db4628) greys the key with exactly that colour; on key the word is left
# as the stock wrote it. (The entry's +0x16 halfword is the icon word's upper half, not the colour.)
KEY_COL, GREY_IX = DISP + 0x110c + 0x10, 1
COLTAB = 0x0e734870              # the title colour table, 12 x {normal, alt} ARGB (RAM copy of ROM data)
# the shift amount behind the key while KEY SHIFT's shift is not 0 ("(+ #)" or "(- #)", no space inside the
# brackets): ONE place for the format, printf style on the signed shift (-12..+12);
# hidden at 0. The text node is one colour: grey with the key when off key, white with it on key.
TITLE_SHIFT_FMT = ' (%+d)'       # -> "Dbm (-12)", "12A (+12)", "Am (+2)"
# its room (measured on the MK2 title: the key icon at x 642..659, the key text's pen at x 670 - ink 671
# for "Dbm" as on the MK2 -, the title bar's yellow up to x 781): the build adds the
# MK2 system font's advance widths (the title is drawn in it, stage 15) and asserts the widest key + shift text ends
# with KEY_ROOM px to spare
KEY_PEN_X, BAR_X1, KEY_ROOM = 670, 781, 2

assert u32(WAVE_LIT) == DRAWABLE and u16(WAVE_CALL) == 0xd49c and u16(WAVE_CALL + 2) == 0x440b, "the waveform check call"
loads = [p for p in range(WAVE_LIT - 1024, WAVE_LIT, 2)
         if u16(p) >> 12 == 0xd and (p & ~3) + 4 + (u16(p) & 0xff) * 4 == WAVE_LIT]
assert loads == [WAVE_CALL], [hex(p) for p in loads]
assert img[0x08dc2580 - B:0x08dc2598 - B].hex() == '9ed6606008c801899fa00900' + '9cd40b4409006a050820b925', \
    "the perform refresh's waveform test"
assert u16(WAVE_RET) == 0xde52, "the code after the strip"
for a, v in ((0x08dc26ca, 0xdd54), (0x08dc26cc, 0x4d0b)):
    assert u16(a) == v
assert [u16(LOOKUP_FN + 2 * i) for i in range(4)] == [0xd001, 0x402b, 0x0009, 0x0009], "image lookup head ('raw')"
# the stock touch keys' long-press stage (see TOUCH_STAGES above): FUN_08db1f82 steps a held key to stage 2 when its
# ticks pass word 1 of the threshold table (cmp/hs at 0x08db1fca, the table's literal at 0x08db2150 = its ROM address
# 0xa80d460c), and its one caller is the panel task's key scan FUN_08d537f6 (literal 0x08d53a9c), called through
# 0x08d50b10 (the mov.l at 0x08d509c2, right after the mapper's iteration)
assert [u32(TOUCH_STAGES + 4 * i) for i in range(3)] == [0, 166, 333] and u32(0x08db2150) == 0xa80d460c and \
    u16(0x08db1fca) == 0x3242 and u32(0x08d53a9c) == 0x08db1f82 and u32(0x08d50b10) == 0x08d537f6 and \
    u16(0x08d509c2) == 0xd353, "the stock key state machine's long-press stage moved"
LONG_N = u32(TOUCH_STAGES + 4) + 1             # 167: the long press on the 167th held call, as the touch keys
assert u32(MAPPER_LIT) == MAPPER and [p for p in range(MAPPER_LIT - 1024, MAPPER_LIT, 2) if u16(p) >> 12 == 0xd and
        (p & ~3) + 4 + (u16(p) & 0xff) * 4 == MAPPER_LIT] == [0x08d5089c, 0x08d508ce], "the key mapper's two calls"
assert [u16(P_TICK + 2 * i) for i in range(10)] == [0x4f22, 0x7ff8, 0xd25f, 0x420b, 0x64f3, 0x50f1, 0x7f08, 0x4f26,
        0x000b, 0x0009] and u32(0x08cfc0e0) == 0x08e03318, "P_TICK: get_tim's low word (ms)"
assert u32(0x08d50b34) == P_TICK and u32(0x08d50b38) == 0x08cfbf70 and u16(0x08d50a72) == 0xdc30 and \
    u16(0x08d50a8a) == 0xd62b, "the panel task's own key hold: P_TICK, then FUN_08cfbf70(t0, 3000)"
assert [u16(0x08b2abd2 + 2 * i) for i in range(3)] == [0xd60f, 0x000b, 0x6062] and u32(0x08b2ac10) == DBGKEY and \
    u32(0x08d51ae0) == 0x08b2abd2 and u16(0x08d51a6c) == 0xd11c and u16(0x08d51a76) == 0x8801 and \
    u16(0x08d51a7a) == 0x8f02 and u16(0x08d51a7e) == 0xa638, "the mapper's early-out: *0x0e709f30 == 1 -> 0x08d526f2"
assert [u16(LOAD_HOOK + 2 * i) for i in range(3)] == [0xd001, 0x402b, 0x0009], "the load handler's hook (the Filter's)"
LOAD_PREV = u32(LOAD_HOOK + 6)
assert LOAD_PREV == S.get('fl_load', LOAD_PREV) or True
assert u32(TITLE_LIT) == TITLE_COPY and u16(TITLE_CALL) >> 8 == 0xd3 and u16(TITLE_CALL + 2) == 0x430b, "the title copy call"
assert [p for p in range(TITLE_LIT - 1024, TITLE_LIT, 2) if u16(p) >> 12 == 0xd and
        (p & ~3) + 4 + (u16(p) & 0xff) * 4 == TITLE_LIT] == [TITLE_CALL], "the title copy: one call"
# the key's colour index (see KEY_COL): the setter reads the entry's +0x10, forces 1 for the greyed title, its table;
# the key line drawn through it with entry 0; the whole model copied every frame
assert u32(0x08db7cf0) == DISP and u16(0x08db7c98) == 0x5564 and u16(0x08db7ca4) == 0xe40c and \
    u16(0x08db7ca6) == 0x3543 and u16(0x08db7cb2) == 0xe500 | GREY_IX and u32(0x08db7cf8) == COLTAB, \
    "the title text setter FUN_08db7c4a: colour index at entry +0x10 (< 12), 1 for the greyed title, table 0x0e734870"
assert [u32(rom(COLTAB) + 8 * i) for i in (0, GREY_IX)] == [0xffffffff, 0xff808080], "the colour table: white, grey"
assert u32(0x08dc1524) == 0x08db7c4a and u16(0x08dc1488) == 0xe700 and u32(0x08dc4d18) == 0x08dc1426 and \
    u16(0x08dc4b54) == 0xe501 and u16(0x08dc4b58) == 0xe703, "the main refresh: the key line (1) through the setter, entry 0"
assert u32(0x08db4690) == DISP - 0x54 and u32(0x08db4694) == 0x0ba34f2c and u16(0x08db462a) == 0xe022 and \
    u16(0x08db4632) == 0x706c and u32(0x08db468c) == 0x08e1c2a8, "the title copy: the whole model (0x226c B) every frame"
# the title's speed (see FADER_TEMPO): both stock writers of the tempo setting take FADER_BENT while JOG_FLAG, else
# FADER_TEMPO; the bend is made from FADER_TEMPO; the fader handler and the stock's getter use FADER_TEMPO
assert [u32(0x08d44b10 + 4 * i) for i in range(4)] == [JOG_FLAG, FADER_BENT, FADER_TEMPO, TEMPO_SET] and \
    [u32(a) for a in (0x08d46288, 0x08d4626c, 0x08d462f8, 0x08d462fc)] == [JOG_FLAG, FADER_BENT, FADER_TEMPO, TEMPO_SET] \
    and [u16(0x08d44912 + 2 * i) for i in range(10)] == [0xd67f, 0x6260, 0x2228, 0x8902, 0xd67e, 0xa002, 0x6261,
                                                         0xd67d, 0x6261, 0xd47d], \
    "the tempo setting's writers: JOG_FLAG ? FADER_BENT : FADER_TEMPO"
assert [u32(a) for a in (0x08d45dcc, 0x08d45dd4, 0x08d45e00, 0x08d45084, 0x08d4a4b8, 0x08d4d4c4)] == \
    [JOG_FLAG, FADER_TEMPO, FADER_BENT, JOG_FLAG, FADER_TEMPO, FADER_TEMPO] and \
    [u16(0x08d4d3cc + 2 * i) for i in range(3)] == [0xd23d, 0x000b, 0x6021], \
    "the jog bend (FADER_BENT from FADER_TEMPO), the jog's flag, the fader handler, the getter FUN_08d4d3cc"
LK_PREV = u32(LOOKUP_FN + 8)
TOUCH_PREV = u32(TOUCH_LIT)
SCR = sym('SCR')
assert u32(SCR) == 0 and u32(SCR + 4) == 0x13f and u32(SCR + 12) == PERF_EXIT, "the perform screen's table entry"
REFRESH_PREV = u32(SCR + 8)
FL_SLOT, FL_SLOT_SZ, FL_LAST, KS0 = sym('SLOT'), sym('SLOT_SZ'), sym('LAST'), sym('CMAX')
assert LK_PREV == sym('fs_lookup') and TOUCH_PREV == sym('fs_touch'), "the Filter's stage is the last one"
assert [u32(rom(N8TAB) + 4 * i) for i in range(4)] == [0x370, 0x371, 0x372, 0x373], "PERFORM's ids"
n = [p for p in range(0x08dc1000, 0x08dc4000, 4) if u32(p) == N8TAB]
assert len(n) == 1, "the PERFORM id table: one literal (the perform refresh)"

# the perform panel's nodes (ROM copies of the records)
PTAB, PN = rom(u32(PERF_DESC + 0x38)), u32(PERF_DESC + 0x3c)
assert PN == 253
NREC = lambda i: rom(u32(PTAB + 4 * i))
NID = lambda i: u32(NREC(i) + 12)
# node 8: the Filter's default layout keeps PERFORM stock (x 638 in the panel); FILTER_PERFORM=narrow moves
# it to 663 (its narrowed art): ours at the stock x either way, its PERFORM art as the top bar's
assert img[NREC(8) - B] == 1 and u16(NREC(8) + 8) in (638, 663) and NID(8) == 0x370, "node 8: PERFORM"
PERFORM_STOCK = u16(NREC(8) + 8) == 638
assert img[NREC(144) - B] == 5 and img[NREC(216) - B] == 5 and img[NREC(164) - B] == 6 and img[NREC(246) - B] == 6
assert [u16(NREC(i) + 8) for i in range(146, 164)] == [112] * 18 and u16(NREC(145) + 8) == 14
# QUANTIZE (239..242) and MEMORY - DELETE (244, 245; our MASTER TEMPO) where the input has them: the 8 hot cues stage
# moves them down to y 237 (the pads' visible top), without it (no8hc) they are at the stock y 232
Q_X, Q_Y = u16(NREC(239) + 8) + 4, u16(NREC(239) + 10) + 4
MT_X, MT_Y = u16(NREC(244) + 8) + 4, u16(NREC(244) + 10) + 4
assert Q_X == 642 and MT_X == 715 and Q_Y == MT_Y and Q_Y in (232, 237), (Q_X, Q_Y, MT_X, MT_Y)
assert (u16(NREC(245) + 8), u16(NREC(245) + 10)) == (MT_X - 4, MT_Y - 4)
ks_art.N8_HK = Q_Y - 10             # node 8's KEY SHIFT image ends right above QUANTIZE (it is drawn in front of it)

# ---- the art
art = ks_art.Art(app700, mk2)
perf = art.perform(PERFORM_STOCK)                   # PERFORM kinds 0..3 (144 x 55)
toggles = [art.toggle_block(v) for v in (0, 1)]     # 3 black rows + the toggle (144 x 47), TRANSPORT / KEY SHIFT selected
tail = ks_art.Pic(ks_art.N8_W, ks_art.N8_HK - ks_art.N8_HT)   # the KEY SHIFT image's black rest
lbl = art.label()
mts = art.mt()
base = art.row_base()
pieces = [art.row_piece('minus', True), art.row_piece('reset', True), art.row_piece('plus', True)]
assert all(p.w % 8 == 0 for p in perf + toggles + [tail, lbl] + mts) and ks_art.ROW_W % 8 == 0, "8-px multiples"

# ids: KS0 + 0..3 node 8 TRANSPORT kinds, 4..7 KEY SHIFT kinds, 8 SHIFT label, 9..12 MT {off, off+p, on, on+p},
# 13 / 14 the row (one buffer, two ids: a new id when it was drawn again)
ID_N8T, ID_N8K, ID_LBL, ID_MT, ID_ROW = 0, 4, 8, 9, 13
NIDS = 15
KSEND = KS0 + NIDS

# ---- the buffers in the Filter's SLOT
def a32(x):
    return (x + 31) & ~31


BUF8 = FL_SLOT
BUFL = a32(BUF8 + ks_art.N8_W * ks_art.N8_HK * 2)
BUFM = a32(BUFL + ks_art.LBL_W * ks_art.LBL_H * 2)
ROWBUF = a32(BUFM + ks_art.MT_W * ks_art.MT_H * 2)
TMPBUF = a32(ROWBUF + ks_art.ROW_W * ks_art.ROW_H * 2)
BUFEND = a32(TMPBUF + ks_art.WB * ks_art.ROW_H * 2)
assert FL_SLOT % 32 == 0
# the Filter's SLOT is sized by its largest image only (136 KB, its frames are strips):
# when our buffers are larger, the SLOT is the input's zero tail and it grows to them here (the shared buffer is then
# max(the Filter's largest image, ours); the extension is zeros, our AREA follows it)
SLOT_EXT = 0
if BUFEND > FL_SLOT + FL_SLOT_SZ:
    assert FL_SLOT + FL_SLOT_SZ == B + len(img) and not any(img[FL_SLOT - B:]), \
        "the Filter's SLOT must be the input's zero tail to grow it"
    SLOT_EXT = BUFEND - (B + len(img))
    img += bytes(SLOT_EXT)
assert BUFEND <= B + len(img), f"buffers {BUFEND - FL_SLOT} B past the image end"

# ---- our area, after the image
AREA = (len(img) + B + 15) & ~15
img += bytes(AREA - B - len(img))


def alloc(n, align=4):
    global img
    img += bytes(-len(img) % align)
    a = B + len(img)
    img += bytes(n)
    return a


def put_bytes(a, b):
    img[a - B:a - B + len(b)] = b


V_VIEW, V_SHIFT, V_PRESSED, V_OWNER, V_ROWID, V_ROWSIG, V_INKS, V_TOT = range(0, 32, 4)
V_LAST8, V_LASTL, V_LASTM, V_VIS144, V_KEY, V_MT, V_VAPPLIED, V_SURF = range(32, 64, 4)
VARS = alloc(64)
VARS2 = alloc(16)                   # {MASTER TEMPO pressed (its on-screen button), the title signature; stage 2's last
                                    #  KS word, stage 2's SPEED (word 0 of the deck block: the tempo, 1.0 = 2^20)}
W_MTINJ, W_TSIG = 0, 4
VARS3 = alloc(40)                   # the physical MASTER TEMPO key: {mapper calls (all; for a reporter), calls held,
                                    # long fired, open pending, its pulse's call number (0 = none), PERFORM's, P_TICK at
                                    # the press, its pulse's start, PERFORM's (each start 12 after its call number),
                                    # calls held when the last long press fired (= LONG_N; reporter)}
W3_CNT, W3_HOLD, W3_LONG, W3_OPEN, W3_PULSE, W3_PPULSE, W3_T0, W3_PT0, W3_PPT0, W3_LCALLS = range(0, 40, 4)
assert W3_PT0 - W3_PULSE == W3_PPT0 - W3_PPULSE == 12, "mp_step: a pulse's start 12 after its call number"
# (V_KEY starts at 0 = no key: the title hook's ks_parse sets it)
for off, v in ((V_ROWSIG, -1), (V_LAST8, -1), (V_LASTL, -1), (V_LASTM, -1), (V_KEY, 0)):
    put32(VARS + off, v)

# the image directory records of our ids
EXTDIR = alloc(44 * NIDS)
SIZES = [(ks_art.N8_W, ks_art.N8_HT)] * 4 + [(ks_art.N8_W, ks_art.N8_HK)] * 4 + [(lbl.w, lbl.h)] + [(p.w, p.h) for p in mts] + [(ks_art.ROW_W, ks_art.ROW_H)] * 2
BUFS = [BUF8] * 8 + [BUFL] + [BUFM] * 4 + [ROWBUF] * 2
LASTS = [VARS + V_LAST8] * 8 + [VARS + V_LASTL] + [VARS + V_LASTM] * 4 + [0, 0]
for i, ((w, h), buf) in enumerate(zip(SIZES, BUFS)):
    r = EXTDIR + 44 * i
    put16(r + 4, w); put16(r + 6, h)
    img[r + 24 - B] = 2
    put32(r + 28, 44 * i)
    put32(r + 32, buf - IMGDIR)

# compressed streams
STREAMS = {}


def stream(name, pic):
    px = pic.r565()
    s = img_lz.encode(px)
    assert img_lz.decode(s, len(px)) == px
    a = alloc(len(s), 4)
    put_bytes(a, s)
    STREAMS[name] = (a, len(s), len(px) * 2)
    return a


# node 8's images decode from 2 or 3 streams one after the other: PERFORM (the lit kinds: PERFORM mode shows no
# other; the unlit ids take them too), the toggle block, the KEY SHIFT image's black rest
s_perf = [stream(f'perform_{k}', perf[k]) for k in (0, 1)]
s_tog = [stream(f'toggle_{v}', toggles[v]) for v in (0, 1)]
s_tail = stream('tail', tail)


def desc(*ss):
    a = alloc(4 + 4 * len(ss))
    struct.pack_into(f'<{1 + len(ss)}I', img, a - B, len(ss), *ss)
    return a


st = [desc(s_perf[k & 1], s_tog[0]) for k in range(4)] + [desc(s_perf[k & 1], s_tog[1], s_tail) for k in range(4)] + \
     [desc(stream('label', lbl))] + [desc(stream(f'mt_{i}', p)) for i, p in enumerate(mts)] + [0, 0]
ROW_N = stream('row', base)
PIECES = [stream(f'piece_{k}', p) for k, p in zip(('minus', 'reset', 'plus'), pieces)]
UTAB = alloc(12 * NIDS)
for i in range(NIDS):
    struct.pack_into('<3I', img, UTAB + 12 * i - B, st[i], BUFS[i], LASTS[i])

# the overrides of the KEY SHIFT view: (node, kind 0 label / 1 row / 2 MASTER TEMPO), each node's own image kept
OVR = [(145, 0)] + [(i, 1) for i in range(146, 164)] + [(244, 2), (245, 2)]
OVRTAB = alloc(4 * len(OVR))
SAVE = alloc(4 * len(OVR))
for k, (node, kind) in enumerate(OVR):
    struct.pack_into('<HH', img, OVRTAB + 4 * k - B, node, kind)
    put32(SAVE + 4 * k, NID(node))

# the MK2 system font: the glyphs the row draws (records {w, ix0, ix1, iy0, iy1, bytes per row, data offset})
G = art.g
GIDX = alloc(128, 4)
put_bytes(GIDX, b'\xff' * 128)
GREC = alloc(8 * len(ks_art.CHARS), 4)
gdata = bytearray()
for k, c in enumerate(ks_art.CHARS):
    w, ix0, ix1, iy0, iy1, rows = G[c]
    bpr = (w + 3) // 4
    img[GIDX + ord(c) - B] = k
    struct.pack_into('<6BH', img, GREC + 8 * k - B, w, ix0, ix1, iy0, iy1, bpr, len(gdata))
    for r in rows:
        for j in range(bpr):
            b = 0
            for q in range(4):
                x = 4 * j + q
                b |= (r[x] if x < w else 0) << (6 - 2 * q)
            gdata.append(b)
GDATA = alloc(len(gdata), 4)
put_bytes(GDATA, bytes(gdata))
# key names: 4 tables of 12 (classic major / minor, Camelot major / minor), 6 bytes each; shift texts -12..+12, 4 bytes
NAMES = alloc(48 * 6, 4)
for fmt in (0, 1):
    for minor in (0, 1):
        for note in range(12):
            s = ks_art.key_name(note, minor, fmt).encode()
            assert len(s) <= 5 and all(chr(c) in ks_art.CHARS for c in s)
            put_bytes(NAMES + 6 * (fmt * 24 + minor * 12 + note), s)
SHTXT = alloc(25 * 4, 4)
for n_ in range(-12, 13):
    s = ks_art.shift_text(n_).encode()
    assert len(s) <= 3
    put_bytes(SHTXT + 4 * (n_ + 12), s)
BOXES = alloc(4 * 8, 4)
# the pitch fader's semitones (MASTER TEMPO off: the key follows the tempo, CDJ-3000 rule): for k = FAD_LO.. FAD_LO +
# FAD_N - 1 {lower boundary 2^((k - 1/2) / 12), the semitone 2^(k / 12), the on-key window} x 2^20 (SPEED's scale).
# The window: the key counts as hit (white; off it greyed) while the fader is within ONKEY_PCT % of the semitone's
# speed (KS_ONKEY_PCT; default 0.5 % = about 9 cents; the CDJ-3000's whole-cent rounding, half a cent, is too narrow)
FAD_LO, FAD_N = -24, 37
ONKEY_PCT = float(os.environ.get('KS_ONKEY_PCT', '0.5'))
assert 0 < ONKEY_PCT < 2.9, ONKEY_PCT          # (below half a semitone, 2.93 %)
FADTAB = alloc(12 * FAD_N, 4)
for i_ in range(FAD_N):
    k_ = FAD_LO + i_
    semi_ = round(2 ** 20 * 2 ** (k_ / 12))
    struct.pack_into('<3I', img, FADTAB + 12 * i_ - B, round(2 ** 20 * 2 ** ((k_ - 0.5) / 12)), semi_,
                     int(semi_ * ONKEY_PCT / 100))
# (no mark in front of the key: off key = the key greyed, KEY_COL; the key at the stock's x)
# the shift amount texts behind the key, TITLE_SHIFT_FMT for -12..+12, 8 B each, "" at 0
SHTTL = alloc(25 * 8, 4)
TITLE_SHIFTS = {n_: (TITLE_SHIFT_FMT % n_ if n_ else '') for n_ in range(-12, 13)}
for n_, s in TITLE_SHIFTS.items():
    assert len(s) <= 7 and all(0x20 <= ord(ch) < 0x7f for ch in s), (n_, s)
    put_bytes(SHTTL + 8 * (n_ + 12), s.encode())
# the room: every key name (both notations) with every shift text, in the MK2 system font's advance widths
_f = ks_art.MK2Font(mk2)


def title_ink_x1(s):
    """the last inked column of s drawn from KEY_PEN_X: the MK2 font's own glyphs (ASCII '-' its hyphen, not the row's
    '+' bar), the pen advancing by each glyph's width (the T5-11 capture: "Dbm" inked 689..731 from pen 688)"""
    x = KEY_PEN_X
    for k_, ch in enumerate(s):
        w_, off_ = struct.unpack_from('<II', _f.tab, 8 * ord(ch))
        assert w_ > 0, f"no MK2 glyph for {ch!r}"
        if k_ == len(s) - 1:
            ink = [x_ for x_ in range(w_) if any(_f.f0[off_ + 7 * y + x_ // 4] >> (6 - 2 * (x_ % 4)) & 3 for y in range(28))]
            return x + max(ink)
        x += w_


TITLE_WIDEST = max(((title_ink_x1(ks_art.key_name(n_, mi, fm) + s), ks_art.key_name(n_, mi, fm) + s)
                    for fm in (0, 1) for mi in (0, 1) for n_ in range(12) for s in TITLE_SHIFTS.values()))
assert TITLE_WIDEST[0] <= BAR_X1 - KEY_ROOM, f"the widest title key {TITLE_WIDEST[1]!r} ends at x {TITLE_WIDEST[0]}"
for k, box in enumerate((ks_art.BOX_LO, ks_art.BOX_CUR, ks_art.BOX_HI, ks_art.BOX_SH)):
    struct.pack_into('<4H', img, BOXES + 8 * k - B, *box)
PALS = alloc(24, 4)                 # {ink r, g, b, a1, a2, a3}: white text, black text (ks_art.blend565)
struct.pack_into('<12H', img, PALS - B, *ks_art.PAL_WHITE, *ks_art.PAL_BLACK)
PIECE_X = [ks_art.XL, ks_art.XR, ks_art.XP]
PIECE_W = [p.w for p in pieces]
PTAB_A = alloc(4 * 6, 4)            # {stream, x, w} x 3
for k in range(3):
    struct.pack_into('<IHH', img, PTAB_A + 8 * k - B, PIECES[k], PIECE_X[k], PIECE_W[k])
BARLIT = ks_art.pack(ks_art.BARLIT)
ROW_W, ROW_H = ks_art.ROW_W, ks_art.ROW_H
XR, XP = ks_art.XR, ks_art.XP
LBX0, RBX0, BARY = ks_art.LBX0, ks_art.RBX0, ks_art.BARY
BAR_P, BAR_W, BAR_H = ks_art.BAR_P, ks_art.BAR_W, ks_art.BAR_H

CODE = alloc(0, 4)

FP = "    sts     fpscr,r3\n    mov.l   L_fpmask,r2\n    and     r2,r3\n    lds     r3,fpscr\n"
FP14 = "    sts     fpscr,r3\n    and     r14,r3\n    lds     r3,fpscr\n"
src_asm = f"""
; ======== the image lookup: our ids (KS0 .. KSEND - 1) here, every other id to the previous lookup (the Filter's)
ks_lookup:                      ; from the lookup head ('raw': macl not pushed), r4 = id
    mov.w   L_ks0,r2
    cmp/ge  r2,r4
    bf      lk_prev
    mov.w   L_ksend,r3
    cmp/ge  r3,r4
    bt      lk_prev
    sts.l   macl,@-r15
    sts.l   pr,@-r15
    sub     r2,r4               ; r4 = our index
    bsr     ks_inval
    nop
    mov     r4,r0
    mov     #12,r1
    mul.l   r1,r0
    sts     macl,r0
    mov.l   L_utab,r1
    add     r0,r1               ; {{stream (0: drawn at run time), buffer, its last id}}
    mov.l   @r1,r3              ; (its streams)
    tst     r3,r3
    bt      lk_have
    mov.l   @(8,r1),r6
    mov.l   @r6,r0
    cmp/eq  r4,r0
    bt      lk_have
    mov.l   r4,@r6
    mov.l   @(4,r1),r5
    bsr     ks_unpack
    nop
lk_have:
    lds.l   @r15+,pr
    mov     #44,r3
    mul.l   r4,r3
    sts     macl,r6
    mov.l   L_extdir,r1
    add     r1,r6
    mov     #24,r0
    mov.l   L_imgbase,r5
    mov.l   L_reentry,r1
    jmp     @r1
    nop
lk_prev:
    mov.l   L_lkprev,r0
    jmp     @r0
    nop

; ======== the shared buffer: the Filter unpacked into it since (its LAST set): ours are lost, its LAST back to -1
ks_inval:                       ; r0, r1 used
    mov.l   L_fllast,r1
    mov.l   @r1,r0
    cmp/eq  #-1,r0
    bt      iv_ret
    mov     #-1,r0
    mov.l   r0,@r1
    mov.l   L_vars,r1
    mov.l   r0,@({V_LAST8},r1)
    mov.l   r0,@({V_LASTL},r1)
    mov.l   r0,@({V_LASTM},r1)
    mov.l   r0,@({V_ROWSIG},r1)
iv_ret:
    rts
    nop

; ======== img_lz: r3 = stream, r5 = destination -> r5 = its end (r0, r2, r3, r6, r7 used; r1, r4 kept); ks_unpack:
; r3 = {{n, stream x n}} decoded one after the other, then written back to RAM (copy-back cache; the 2D engine DMA)
ks_lz:
    mov.w   L_k7fff,r7
up_tag:
    mov.w   @r3+,r0
    cmp/pz  r0
    bf      up_match
    tst     r0,r0
    bt      up_done
up_lit:
    mov.w   @r3+,r2
    dt      r0
    mov.w   r2,@r5
    bf/s    up_lit
    add     #2,r5
    bra     up_tag
    nop
up_match:
    and     r7,r0
    mov.w   @r3+,r2
    extu.w  r2,r2
    add     r2,r2
    mov     r5,r6
    sub     r2,r6
up_copy:
    mov.w   @r6+,r2
    dt      r0
    mov.w   r2,@r5
    bf/s    up_copy
    add     #2,r5
    bra     up_tag
    nop
up_done:
    rts
    nop
ks_unpack:
    mov.l   r5,@-r15
    sts.l   pr,@-r15
    mov.l   @r3+,r1
up_next:
    mov.l   r3,@-r15
    bsr     ks_lz
    mov.l   @r3,r3
    mov.l   @r15+,r3
    dt      r1
    bf/s    up_next
    add     #4,r3
    lds.l   @r15+,pr
    mov.l   @r15+,r6
ks_wb:                          ; write back r6 .. r5
    mov     #-32,r0
    and     r0,r6
wb_line:
    .word   0x06a3              ; ocbp @r6
    add     #32,r6
    cmp/hs  r5,r6
    bf      wb_line
    .word   0x00ab              ; synco
    rts
    nop

; ======== the screen's refresh (its table entry): the previous refresh chain, then the view
ks_refresh:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_refprev,r1
    jsr     @r1
    nop
    mov.l   L_fpmask,r14
""" + FP14 + f"""    mov.l   L_screen,r1
    mov.l   @r1,r8
    tst     r8,r8
    bt      rf_ret
    mov.l   L_vars,r9
    bsr     ks_inval
    nop
    mov.l   @({V_VIEW},r9),r0   ; PERFORM's ids by the view
    mov.l   @({V_VAPPLIED},r9),r1
    cmp/eq  r0,r1
    bt      rf_viewok
    mov.l   r0,@({V_VAPPLIED},r9)
    shll2   r0
    mov.w   L_ks0,r1
    add     r0,r1
    mov.l   L_n8tab,r2
    mov.l   r1,@r2
    add     #1,r1
    mov.l   r1,@(4,r2)
    add     #1,r1
    mov.l   r1,@(8,r2)
    add     #1,r1
    mov.l   r1,@(12,r2)
rf_viewok:
    mov.l   @({V_VIEW},r9),r0
    tst     r0,r0
    bt      rf_transport
    mov.w   L_n144,r5           ; the beat loop area away (its visibility kept for the way back)
    bsr     ks_getnode
    mov     r8,r4
    tst     r0,r0
    bt      rf_s1
    mov.l   @(12,r0),r1
    tst     r1,r1
    bt      rf_s1
    mov     #1,r1
    mov.l   r1,@({V_VIS144},r9)
    mov     r0,r4
    bsr     ks_setvis
    mov     #0,r5
rf_s1:
    mov.w   L_n164,r5           ; pad A's group shown (the BEAT JUMP mode hides it)
    bsr     ks_getnode
    mov     r8,r4
    tst     r0,r0
    bt      rf_s2
    mov.l   @(12,r0),r1
    tst     r1,r1
    bf      rf_s2
    mov     r0,r4
    bsr     ks_setvis
    mov     #1,r5
rf_s2:
    bsr     ks_row
    nop
    bsr     ks_override
    nop
    mov     #1,r0
    bra     rf_ret
    mov.l   r0,@({V_INKS},r9)
rf_transport:
    mov.l   @({V_INKS},r9),r0
    tst     r0,r0
    bt      rf_ret
    bsr     ks_restore
    nop
    mov.l   @({V_VIS144},r9),r0
    tst     r0,r0
    bt      rf_t1
    mov.w   L_n144,r5
    bsr     ks_getnode
    mov     r8,r4
    tst     r0,r0
    bt      rf_t1
    mov     r0,r4
    bsr     ks_setvis
    mov     #1,r5
rf_t1:
    mov     #0,r0
    mov.l   r0,@({V_VIS144},r9)
    mov.l   r0,@({V_INKS},r9)
rf_ret:
""" + FP14 + """    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8

; ======== the GUI calls (r14 = the FPSCR mask): node = GETNODE(r4 screen, r5 index); SetVisible(r4 node, r5);
; SetImage(r4 screen, r5 index, r6 id)
ks_getnode:
    sts.l   pr,@-r15
""" + FP14 + """    mov.l   L_getnode,r1
    jsr     @r1
    nop
""" + FP14 + """    lds.l   @r15+,pr
    rts
    nop
ks_setvis:
    sts.l   pr,@-r15
    mov.l   @r4,r1
    mov.l   @(0x14,r1),r1
""" + FP14 + """    jsr     @r1
    nop
""" + FP14 + """    lds.l   @r15+,pr
    rts
    nop
ks_setimage:
    sts.l   pr,@-r15
""" + FP14 + """    mov.l   L_setimage,r1
    jsr     @r1
    nop
""" + FP14 + f"""    lds.l   @r15+,pr
    rts
    nop

; ======== the overrides: each node's own image kept in SAVE (when it is not ours), ours set (r8 screen, r9 vars)
ks_override:
    sts.l   pr,@-r15
    mov.w   L_ks0,r10
    mov     r10,r11
    add     #{ID_LBL},r11       ; r11 = label
    mov.l   @({V_ROWID},r9),r12
    add     r10,r12
    add     #{ID_ROW},r12       ; r12 = the row
    mov.l   @({V_MT},r9),r13
    add     r13,r13
    mov.l   @({V_PRESSED},r9),r0
    cmp/eq  #4,r0
    movt    r0
    add     r0,r13
    add     r10,r13
    add     #{ID_MT},r13        ; r13 = MASTER TEMPO
    mov     #0,r10              ; entry
ov_loop:
    mov     r10,r0
    shll2   r0
    mov.l   L_ovrtab,r1
    add     r0,r1
    mov.w   @r1+,r5             ; node
    mov.w   @r1,r0              ; kind
    mov     r12,r6
    cmp/eq  #1,r0
    bt      ov_want
    mov     r11,r6
    tst     r0,r0
    bt      ov_want
    mov     r13,r6
ov_want:
    mov.l   r6,@-r15
    mov.l   r5,@-r15
    bsr     ks_getnode
    mov     r8,r4
    mov.l   @r15+,r5
    mov.l   @r15+,r6
    tst     r0,r0
    bt      ov_next
    mov     r0,r1
    mov     #0x44,r0
    mov.l   @(r0,r1),r2         ; its image now
    cmp/eq  r6,r2
    bt      ov_next
    mov.w   L_ks0,r3
    cmp/ge  r3,r2
    bf      ov_save
    mov.w   L_ksend,r3
    cmp/ge  r3,r2
    bf      ov_set
ov_save:
    mov     r10,r0
    shll2   r0
    mov.l   L_save,r1
    mov.l   r2,@(r0,r1)
ov_set:
    bsr     ks_setimage
    mov     r8,r4
ov_next:
    add     #1,r10
    mov     r10,r0
    cmp/eq  #{len(OVR)},r0
    bf      ov_loop
    lds.l   @r15+,pr
    rts
    nop

ks_restore:                     ; the nodes showing ours get their own images back
    sts.l   pr,@-r15
    mov     #0,r10
rs_loop:
    mov     r10,r0
    shll2   r0
    mov.l   L_ovrtab,r1
    add     r0,r1
    mov.w   @r1,r5
    mov.l   r5,@-r15
    bsr     ks_getnode
    mov     r8,r4
    mov.l   @r15+,r5
    tst     r0,r0
    bt      rs_next
    mov     r0,r1
    mov     #0x44,r0
    mov.l   @(r0,r1),r2
    mov.w   L_ks0,r3
    cmp/ge  r3,r2
    bf      rs_next
    mov.w   L_ksend,r3
    cmp/ge  r3,r2
    bt      rs_next
    mov     r10,r0
    shll2   r0
    mov.l   L_save,r1
    mov.l   @(r0,r1),r6
    bsr     ks_setimage
    mov     r8,r4
rs_next:
    add     #1,r10
    mov     r10,r0
    cmp/eq  #{len(OVR)},r0
    bf      rs_loop
    lds.l   @r15+,pr
    rts
    nop

; ======== the row: drawn again when its state changed (signature: shift, pressed, key), then a new id
ks_row:
    sts.l   pr,@-r15
    mov.l   @({V_SHIFT},r9),r0
    extu.b  r0,r10
    mov.l   @({V_PRESSED},r9),r0
    shll8   r0
    or      r0,r10
    mov.l   @({V_KEY},r9),r0
    shll16  r0
    or      r0,r10
    mov.l   @({V_TOT},r9),r0
    shll16  r0
    shll8   r0
    or      r0,r10              ; r10 = signature (shift, pressed, key, the resulting key's offset)
    mov.l   @({V_ROWSIG},r9),r0
    cmp/eq  r10,r0
    bt      rw_ret
    mov.l   r10,@({V_ROWSIG},r9)
    mov.l   L_rown,r3           ; the base
    mov.l   L_rowbuf,r5
    bsr     ks_lz
    nop
    mov.l   @({V_PRESSED},r9),r0    ; the pressed piece (1 '-', 2 RESET, 3 '+')
    add     #-1,r0
    mov     #3,r1
    cmp/hs  r1,r0
    bt      rw_bars
    shll2   r0
    add     r0,r0
    mov.l   L_ptab,r1
    add     r0,r1
    mov.l   r1,@-r15
    mov.l   @r1,r3
    mov.l   L_tmpbuf,r5
    bsr     ks_lz
    nop
    mov.l   @r15+,r1
    mov.w   @(4,r1),r0          ; x
    extu.w  r0,r2
    mov.w   @(6,r1),r0          ; w
    extu.w  r0,r11
    mov.l   L_rowbuf,r6
    add     r2,r6
    add     r2,r6               ; destination
    mov.l   L_tmpbuf,r5
    mov     #{ROW_H},r12
rw_prow:
    mov     r11,r1
    mov     r6,r2
rw_ppx:
    mov.w   @r5+,r0
    dt      r1
    mov.w   r0,@r2
    bf/s    rw_ppx
    add     #2,r2
    mov.w   L_stride,r0
    dt      r12
    bf/s    rw_prow
    add     r0,r6
rw_bars:
    mov.l   @({V_SHIFT},r9),r11     ; the lit bars: |shift| of them, from the RESET block outwards
    cmp/pz  r11
    bt      rw_right
    neg     r11,r11
    mov.w   L_lbx11,r12         ; the left bars: x = LBX0 + (11 - i) * BAR_P
    mov     #-{BAR_P},r13
    bra     rw_bloop
    nop
rw_right:
    mov.w   L_rbx0,r12
    mov     #{BAR_P},r13
rw_bloop:
    tst     r11,r11
    bt      rw_text
    mov.w   L_bary,r0           ; ROWBUF + (BARY * ROW_W + x) * 2
    add     r12,r0
    add     r0,r0
    mov.l   L_rowbuf,r6
    add     r0,r6
    mov.w   L_barlit,r0
    mov     #{BAR_H},r1
    mov.w   L_stride,r7
rw_brow:
    mov.w   r0,@r6
    mov.w   r0,@(2,r6)
    mov.w   r0,@(4,r6)
    mov.w   r0,@(6,r6)
    dt      r1
    bf/s    rw_brow
    add     r7,r6
    add     r13,r12
    bra     rw_bloop
    add     #-1,r11
rw_text:
    mov.l   @({V_KEY},r9),r0
    tst     #0x80,r0
    bt      rw_shift
    mov     r0,r1               ; note + the total (the shift, + the fader with MASTER TEMPO off), mod 12
    and     #15,r0
    mov.l   @({V_TOT},r9),r2
    exts.b  r2,r2
    add     r2,r0
    add     #48,r0
    mov     #12,r2
rw_mod:
    cmp/hs  r2,r0
    bf/s    rw_modok
    nop
    bra     rw_mod
    sub     r2,r0
rw_modok:
    mov     r0,r11              ; r11 = the shifted note
    mov     r1,r0               ; table: fmt * 24 + minor * 12
    shlr2   r0
    shlr2   r0
    and     #3,r0               ; bit 0 minor, bit 1 Camelot
    mov     r0,r12
    and     #1,r0
    mov     #12,r2
    mulu.w  r2,r0
    sts     macl,r13
    mov     r12,r0
    and     #2,r0
    mulu.w  r2,r0
    sts     macl,r0
    add     r0,r13              ; r13 = table base (in names): minor * 12 + Camelot * 24
    mov     r11,r0              ; one down
    add     #11,r0
    bsr     ks_name
    mov     #0,r6
    mov     r11,r0              ; the key
    bsr     ks_name
    mov     #8,r6
    mov     r11,r0              ; one up
    add     #1,r0
    bsr     ks_name
    mov     #16,r6
rw_shift:
    mov.l   @({V_SHIFT},r9),r0
    add     #12,r0
    shll2   r0
    mov.l   L_shtxt,r4
    add     r0,r4
    mov.l   L_boxes,r5
    add     #24,r5
    mov.l   L_pals,r6
    bsr     ks_text
    add     #12,r6
    mov.l   L_rowbuf,r6
    mov.l   L_rowend,r5
    bsr     ks_wb
    nop
    mov.l   @({V_ROWID},r9),r0
    xor     #1,r0
    mov.l   r0,@({V_ROWID},r9)
rw_ret:
    lds.l   @r15+,pr
    rts
    nop
ks_name:                        ; r0 = note (0..23: mod 12), r13 = table base, r6 = box offset: the name drawn
    mov     #12,r2
    cmp/hs  r2,r0
    bf      nm_ok
    sub     r2,r0
nm_ok:
    add     r13,r0
    mov     r0,r4
    shll2   r4
    add     r0,r4
    add     r0,r4               ; * 6
    mov.l   L_names,r0
    add     r0,r4
    mov.l   L_boxes,r5
    add     r6,r5
    mov.l   L_pals,r6
    bra     ks_text
    nop

; ======== text in the MK2 system font into the row: r4 = string, r5 = box {{x0, y0, x1, y1}} (exclusive ends),
; r6 = {{ink r, g, b, a1, a2, a3}}: each level blended with the pixel under it (ks_art.blend565); ink-centred as
; ks_art.text_origin
ks_text:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r11,@-r15
    mov.l   r12,@-r15
    mov.l   r13,@-r15
    mov.l   r14,@-r15
    mov     r4,r8
    mov     r5,r9
    mov     r6,r10
    mov     #0,r11              ; advance
    mov     #-1,r12             ; ink x0 (none yet)
    mov     #0,r13              ; ink x1
    mov     #99,r14             ; ink y0
    mov     #-1,r7              ; ink y1
    mov     r8,r1
t1_loop:
    mov.b   @r1+,r0
    extu.b  r0,r0
    tst     r0,r0
    bt      t1_end
    mov.l   L_gidx,r2
    mov.b   @(r0,r2),r0
    extu.b  r0,r0
    cmp/eq  #-1,r0
    bt      t1_loop
    mov.w   L_hff,r3
    cmp/eq  r3,r0
    bt      t1_loop
    shll2   r0
    add     r0,r0
    mov.l   L_grec,r2
    add     r0,r2
    cmp/pz  r12
    bt      t1_has
    mov.b   @(1,r2),r0
    extu.b  r0,r12
    add     r11,r12
t1_has:
    mov.b   @(2,r2),r0
    extu.b  r0,r0
    add     r11,r0
    mov     r0,r13
    mov.b   @(3,r2),r0
    extu.b  r0,r0
    cmp/gt  r0,r14
    bf      t1_y1
    mov     r0,r14
t1_y1:
    mov.b   @(4,r2),r0
    extu.b  r0,r0
    cmp/gt  r7,r0
    bf      t1_adv
    mov     r0,r7
t1_adv:
    mov.b   @r2,r0
    extu.b  r0,r0
    bra     t1_loop
    add     r0,r11
t1_end:
    cmp/pz  r12
    bt      t1_some
    bra     tx_ret
    nop
t1_some:
    mov.w   @r9,r1              ; ox = (x0 + x1 - ix1 + ix0) >> 1 - ix0
    mov.w   @(4,r9),r0
    add     r0,r1
    sub     r13,r1
    add     r12,r1
    shar    r1
    sub     r12,r1
    mov.w   @(2,r9),r0          ; oy = (y0 + y1 - iy1 + iy0) >> 1 - iy0
    mov     r0,r2
    mov.w   @(6,r9),r0
    add     r0,r2
    sub     r7,r2
    add     r14,r2
    shar    r2
    sub     r14,r2
    mov     r1,r11              ; pen x
    mov     r2,r12              ; oy
    mov     r8,r13
t2_loop:
    mov.b   @r13+,r0
    extu.b  r0,r0
    tst     r0,r0
    bt      tx_ret
    mov.l   L_gidx,r2
    mov.b   @(r0,r2),r0
    extu.b  r0,r0
    mov.w   L_hff,r3
    cmp/eq  r3,r0
    bt      t2_loop
    shll2   r0
    add     r0,r0
    mov.l   L_grec,r2
    add     r0,r2               ; r2 = the glyph
    mov.b   @(3,r2),r0
    extu.b  r0,r3               ; y
t2_row:
    mov.w   @(6,r2),r0          ; its row: GDATA + offset + y * bytes per row
    extu.w  r0,r4
    mov.b   @(5,r2),r0
    extu.b  r0,r5
    mulu.w  r3,r5
    sts     macl,r0
    add     r0,r4
    mov.l   L_gdata,r0
    add     r0,r4
    mov     r12,r0              ; ROWBUF + ((oy + y) * ROW_W + pen) * 2
    add     r3,r0
    mov.w   L_roww,r5
    mul.l   r5,r0
    sts     macl,r0
    add     r11,r0
    add     r0,r0
    mov.l   L_rowbuf,r6
    add     r0,r6
    mov.b   @r2,r0
    extu.b  r0,r5               ; pixels left in the row
t2_byte:
    mov.b   @r4+,r1
    extu.b  r1,r1
    mov     #4,r7
t2_px:
    mov     r1,r0
    shlr2   r0
    shlr2   r0
    shlr2   r0
    and     #3,r0
    tst     r0,r0
    bt      t2_skip
    sts.l   pr,@-r15
    bsr     ks_blend
    nop
    lds.l   @r15+,pr
t2_skip:
    add     #2,r6
    shll2   r1
    dt      r5
    bt      t2_rowdone
    dt      r7
    bf      t2_px
    bra     t2_byte
    nop
t2_rowdone:
    add     #1,r3
    mov.b   @(4,r2),r0
    extu.b  r0,r0
    cmp/gt  r0,r3
    bf      t2_row
    mov.b   @r2,r0
    extu.b  r0,r0
    bra     t2_loop
    add     r0,r11
tx_ret:
    mov.l   @r15+,r14
    mov.l   @r15+,r13
    mov.l   @r15+,r12
    mov.l   @r15+,r11
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8
ks_blend:                       ; r0 = level 1..3, r6 = the pixel, r10 = the table; r8, r9, r14 used (pass 2 of
    mov.l   r1,@-r15            ; ks_text has no use for them), r1, r2 kept
    mov.l   r2,@-r15
    add     r0,r0
    add     #4,r0
    mov.w   @(r0,r10),r0
    extu.w  r0,r14              ; a / 256
    mov.w   @r6,r0
    extu.w  r0,r8
    mov     #-8,r2
    mov     r8,r0               ; blue
    and     #31,r0
    mov     r0,r1
    mov.w   @(4,r10),r0
    sub     r1,r0
    muls.w  r14,r0
    sts     macl,r0
    shad    r2,r0
    add     r1,r0
    mov     r0,r9
    mov     r8,r0               ; green
    shlr2   r0
    shlr2   r0
    shlr    r0
    and     #63,r0
    mov     r0,r1
    mov.w   @(2,r10),r0
    sub     r1,r0
    muls.w  r14,r0
    sts     macl,r0
    shad    r2,r0
    add     r1,r0
    shll2   r0
    shll2   r0
    shll    r0
    or      r0,r9
    mov     r8,r0               ; red
    shlr8   r0
    shlr2   r0
    shlr    r0
    mov     r0,r1
    mov.w   @r10,r0
    sub     r1,r0
    muls.w  r14,r0
    sts     macl,r0
    shad    r2,r0
    add     r1,r0
    shll8   r0
    shll2   r0
    shll    r0
    or      r0,r9
    mov.w   r9,@r6
    mov.l   @r15+,r2
    rts
    mov.l   @r15+,r1

; ======== the title bar: the UI's copy of the title model (FUN_08db45fc, each frame) comes here first. Every frame (also
; in PERFORM, for the KEY SHIFT row): MASTER TEMPO's state (V_MT) and the resulting key's offset V_TOT = the shift + (with
; MASTER TEMPO off) the pitch fader's nearest semitone, with its direction byte (-1 flat, 0 on key, 1 sharp: within the
; on-key window or not); MASTER TEMPO switched (either way) resets the shift. On the main screen: the track's key
; read from the key line (classic or Camelot), a new title or key = a new track (shift 0), and the nearest resulting key
; written into the key line at the stock's place (the key icon kept), KEY SHIFT's shift behind it while not 0 (SHTTL,
; TITLE_SHIFT_FMT: "Bm (+2)"), and off key (the fader between two keys) the key line's colour index set to the stock's
; grey (KEY_COL = GREY_IX, as the stock greys the title under another screen)
ks_title:
    sts.l   pr,@-r15
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   L_titlecopy,r1
    jsr     @r1
    nop
    mov.l   r0,@-r15            ; (its result: copied)
    mov.l   L_vars,r9
    mov.l   L_mtflag,r1
    mov.b   @r1,r0              ; the setting byte (not the engine's "engaged" word: that drops on a stop)
    extu.b  r0,r0
    tst     r0,r0
    movt    r2
    mov     #1,r0
    xor     r2,r0               ; r0 = MASTER TEMPO on
    mov.l   @({V_MT},r9),r1
    mov.l   r0,@({V_MT},r9)
    cmp/eq  r0,r1
    bt      tt_mtsame
    mov     #0,r1               ; switched, either way: the shift reset
    mov.l   r1,@({V_SHIFT},r9)
tt_mtsame:
    bsr     ks_fader
    nop
    mov.l   @({V_SHIFT},r9),r2
    add     r2,r0               ; the total
    extu.b  r0,r0
    extu.b  r1,r1
    shll8   r1
    or      r1,r0
    mov.l   r0,@({V_TOT},r9)    ; total | direction << 8
    mov.l   @r15,r0
    tst     r0,r0
    bt      tt_ret
    mov.l   L_mode,r1
    mov.l   @r1,r0
    cmp/eq  #{MAIN_MODE},r0
    bf      tt_ret
    mov.l   L_titletxt,r4       ; (a frame without a title: in between, nothing taken from it)
    mov.w   @r4,r0
    tst     r0,r0
    bt      tt_ret
    mov.l   L_titletxt,r4       ; the title's and the key's signature: changed = a new track
    bsr     ks_hash
    nop
    mov     r0,r8
    mov.l   L_keytxt,r4
    bsr     ks_hash
    nop
    shll2   r0
    add     r0,r8
    mov.l   L_vars2,r1
    mov.l   @({W_TSIG},r1),r0
    cmp/eq  r8,r0
    bt      tt_same
    mov.l   r8,@({W_TSIG},r1)
    mov     #0,r0
    mov.l   r0,@({V_SHIFT},r9)
    bsr     ks_fader            ; the total again, without the old shift
    nop
    extu.b  r0,r0
    extu.b  r1,r1
    shll8   r1
    or      r1,r0
    mov.l   r0,@({V_TOT},r9)
tt_same:
    mov.l   L_keytxt,r4
    bsr     ks_parse
    nop
    mov.l   r0,@({V_KEY},r9)
    tst     r0,r0
    bt      tt_ret
    mov     r0,r8               ; r8 = the key
    mov.l   @({V_TOT},r9),r10   ; r10 = total | direction << 8
    mov     r8,r0               ; the resulting key's name: names + fmt * 24 + minor * 12 + (note + total) mod 12
    and     #15,r0
    mov     r10,r2
    exts.b  r2,r2
    add     r2,r0
    add     #48,r0
    mov     #12,r3
tt_mod:
    cmp/hs  r3,r0
    bf      tt_modok
    bra     tt_mod
    sub     r3,r0
tt_modok:
    mov     r0,r2
    mov     r8,r0
    tst     #0x10,r0
    bt      tt_maj
    add     #12,r2
tt_maj:
    tst     #0x20,r0
    bt      tt_cl
    add     #24,r2
tt_cl:
    mov     r2,r8               ; * 6
    shll2   r8
    add     r2,r8
    add     r2,r8
    mov.l   L_names,r0
    add     r0,r8               ; r8 = the name
    mov.l   L_keytxt,r5
    mov     #0,r6
    bsr     ks_put              ; the resulting key at the stock's place
    mov     r8,r4
    mov.l   @({V_SHIFT},r9),r0  ; behind it KEY SHIFT's shift (not the fader's semitones): SHTTL + 8 (shift + 12), "" at 0
    add     #12,r0
    mov     #24,r1
    cmp/hi  r1,r0               ; (outside -12..+12: none)
    bt      tt_nosh
    shll2   r0
    shll    r0
    mov.l   L_shttl,r4
    bsr     ks_put
    add     r0,r4
tt_nosh:
    mov     #0,r0
    mov.w   r0,@r5
    mov.l   L_keylen,r1
    mov.w   r6,@r1
    mov     r10,r0              ; off key (direction byte != 0): the key line's colour index = the stock's grey; on key
    shlr8   r0                  ; the copy's own index stays
    tst     r0,r0
    bt      tt_ret
    mov     #{GREY_IX},r0
    mov.l   L_keycol,r1
    mov.l   r0,@r1
tt_ret:
    mov.l   @r15+,r0
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    lds.l   @r15+,pr
    rts
    nop
ks_fader:                       ; r9 = vars -> r0 = the pitch fader's nearest semitone (0 with MASTER TEMPO on or at
                                ; -100 %), r1 = -1 flat, 0 on key (within ONKEY_PCT % of its speed), 1 sharp
    mov.l   @({V_MT},r9),r0
    tst     r0,r0
    bf      fd_zero
    mov.l   L_tempo,r2
    mov.w   @r2,r2              ; the pitch fader's tempo (0.01 %, signed; also while paused): no jog bend
    mov.w   L_m100pc,r3
    cmp/gt  r3,r2
    bf      fd_zero             ; -100 % (WIDE): no speed, no key
    mov.l   L_q20k,r3           ; t x 2^20 / 10000 = t x 53687 >> 9 (|t| <= 10000: fits in 32 bits; within 3 / 2^20)
    sts.l   macl,@-r15
    mul.l   r3,r2
    sts     macl,r2
    lds.l   @r15+,macl
    mov     #-9,r3
    shad    r3,r2
    mov.l   L_q20one,r3
    add     r3,r2               ; the speed, 1.0 = 2^20 (FADTAB's scale)
    mov.l   L_fadtab,r3
    mov     #{FAD_LO},r0
    mov     #{FAD_N - 1},r4
fd_loop:
    mov.l   @(12,r3),r5         ; the next semitone's lower boundary
    cmp/hs  r5,r2
    bf      fd_found
    add     #12,r3
    dt      r4
    bf/s    fd_loop
    add     #1,r0
fd_found:
    mov.l   @(4,r3),r5          ; the semitone's exact speed
    mov.l   @(8,r3),r6          ; the on-key window (ONKEY_PCT % of it)
    sub     r5,r2               ; the deviation
    cmp/gt  r6,r2
    bt      fd_sharp
    neg     r6,r6
    cmp/ge  r6,r2
    bt      fd_on
    rts
    mov     #-1,r1
fd_sharp:
    rts
    mov     #1,r1
fd_on:
    rts
    mov     #0,r1
fd_zero:
    mov     #0,r0
    rts
    mov     #0,r1
ks_put:                         ; ASCII r4 -> UTF-16 at r5 (advanced), r6 counts
    mov.b   @r4+,r0
    extu.b  r0,r0
    tst     r0,r0
    bt      pt_ret
    mov.w   r0,@r5
    add     #2,r5
    bra     ks_put
    add     #1,r6
pt_ret:
    rts
    nop
ks_hash:                        ; r4 = UTF-16 text -> r0 = h * 31 + c over it (64 characters at most)
    mov     #0,r0
    mov     #64,r2
hs_loop:
    mov.w   @r4+,r1
    extu.w  r1,r1
    tst     r1,r1
    bt      hs_ret
    mov     r0,r3
    shll2   r3
    shll2   r3
    shll    r3
    sub     r0,r3
    add     r1,r3
    dt      r2
    bf/s    hs_loop
    mov     r3,r0
hs_ret:
    rts
    nop
ks_parse:                       ; r4 = the key text (UTF-16) -> r0 = 0x80 | Camelot << 5 | minor << 4 | note, 0: none
    mov.w   @r4,r0
    extu.w  r0,r1
    mov     r1,r0
    add     #-48,r0
    mov     #10,r2
    cmp/hs  r2,r0
    bt      kp_letter
    mov     r0,r3               ; Camelot: 1..12 then A (minor) / B (major)
    mov.w   @(2,r4),r0
    extu.w  r0,r1
    mov     r1,r0
    add     #-48,r0
    cmp/hs  r2,r0
    bt      kp_c1
    mov     r3,r5
    shll2   r5
    add     r3,r5
    add     r5,r5
    add     r0,r5
    mov     r5,r3
    mov.w   @(4,r4),r0
    extu.w  r0,r1
kp_c1:
    mov     r3,r0
    add     #-1,r0
    mov     #12,r2
    cmp/hs  r2,r0
    bt      kp_none
    mov     r0,r5               ; 7 (n - 1) + 8 (A: 1A = Abm) / + 11 (B: 1B = B)
    shll2   r5
    add     r5,r5
    sub     r0,r5
    mov     r1,r0
    cmp/eq  #65,r0
    bt      kp_ca
    cmp/eq  #66,r0
    bf      kp_none
    add     #11,r5
    mov     #-96,r6             ; 0xa0: Camelot, major
    bra     kp_mod
    extu.b  r6,r6
kp_ca:
    add     #8,r5
    mov     #-80,r6             ; 0xb0: Camelot, minor
    extu.b  r6,r6
kp_mod:
    mov     #12,r2
km_loop:
    cmp/hs  r2,r5
    bf      km_ok
    bra     km_loop
    sub     r2,r5
km_ok:
    mov     r6,r0
    rts
    or      r5,r0
kp_letter:                      ; classic: A..G, then # / b, then m
    mov     r1,r0
    add     #-65,r0
    mov     #7,r2
    cmp/hs  r2,r0
    bt      kp_none
    mov     r0,r3
    mova    kp_base,r0
    add     r3,r0
    mov.b   @r0,r3              ; the note
    mov.w   @(2,r4),r0
    extu.w  r0,r1
    mov     #4,r5
    mov     r1,r0
    cmp/eq  #35,r0              ; '#'
    bf      kp_nosharp
    bra     kp_m
    add     #1,r3
kp_nosharp:
    cmp/eq  #98,r0              ; 'b'
    bt      kp_flat
    mov.w   L_flat,r2           ; U+266D
    cmp/eq  r2,r0
    bf      kp_nat
kp_flat:
    bra     kp_m
    add     #11,r3
kp_nat:
    mov     #2,r5
kp_m:
    mov     r4,r0
    add     r5,r0
    mov.w   @r0,r0
    extu.w  r0,r0
    mov     #-128,r6            ; 0x80 (classic) | minor << 4
    extu.b  r6,r6
    cmp/eq  #109,r0             ; 'm'
    bf      kp_cmod
    add     #16,r6
kp_cmod:
    mov     r3,r5
    bra     kp_mod
    nop
kp_none:
    rts
    mov     #0,r0
    .align 4
kp_base:
    .byte 9, 11, 0, 2, 4, 5, 7, 0

; ======== a track load (the browse task's load handler, kind 0x11): the shift back to 0 (it resets on every
; load; a reload of the same track too), then on to the previous hook (the Filter's) as it was entered
ks_load:
    mov.w   L_kindat,r0
    mov.l   @(r0,r15),r0
    cmp/eq  #17,r0
    bf      ld_go
    mov.l   r1,@-r15
    mov.l   L_vars,r1
    mov     #0,r0
    mov.l   r0,@({V_SHIFT},r1)
    mov.l   @r15+,r1
ld_go:
    mov.l   L_ldprev,r0
    jmp     @r0
    nop

; ======== the key mapper (panel report -> raw key buffer), then MASTER TEMPO's raw key bit is ours (the stock toggles on
; its rising edge). The PHYSICAL key never reaches the stock directly: a short press pulses the bit
; at its RELEASE, a long press (held LONG_N calls) opens the KEY SHIFT view (view 1, and PERFORM's own key pulsed when not
; in PERFORM: the stock opens it and keeps the screen it came from) and does not toggle. While a touch holds our
; on-screen MASTER TEMPO button (PRESSED 4 / W_MTINJ) the bit is held, as before. The long press on the LONG_N-th held
; call (the stock touch keys' long-press stage, the same panel-task ticks), each pulse PULSE_MS on P_TICK
; (one call per mapper call, r8 = now) and at least PULSE_CALLS calls (mp_step). A call where the stock mapper took
; its early-out (DBGKEY == 1: the debug console's virtual key) reads no physical key: the buffer still holds the call
; before's bits, ours too, so a pulse's own bit is not read back as a press (pulses / views go on, their bits stay).
ks_mapper:
    mov.l   r8,@-r15
    sts.l   pr,@-r15
    mov.l   L_mapper,r1
    jsr     @r1
    nop
""" + FP + f"""    mov.l   L_ptick,r1          ; now (ms), as the stock panel task reads its own key hold
    jsr     @r1
    nop
    mov     r0,r8               ; r8 = now
    mov.l   L_vars3,r5
    mov.l   @({W3_CNT},r5),r1
    add     #1,r1
    mov.l   r1,@({W3_CNT},r5)
    mov.l   L_dbgkey,r1         ; the stock mapper took its early-out (the debug console's virtual key down): the
    mov.l   @r1,r0              ; buffer is the call before's, ours included -> no physical key read (HOLD / T0 kept)
    cmp/eq  #1,r0
    bt      mp_open
    mov.l   L_mtraw,r1
    mov.b   @r1,r2
    mov     #{MT_BIT},r3
    mov     r2,r0
    and     r3,r0               ; r0 = the physical key held (its bit)
    xor     r0,r2
    mov.b   r2,@r1              ; (cleared: the stock does not see it)
    tst     r0,r0
    bt      mp_up
    mov.l   @({W3_HOLD},r5),r0  ; held: counted, the press time taken on its first call
    tst     r0,r0
    bf      mp_held
    mov.l   r8,@({W3_T0},r5)
mp_held:
    add     #1,r0
    mov.l   r0,@({W3_HOLD},r5)
    mov.l   @({W3_LONG},r5),r0
    tst     r0,r0
    bf      mp_open             ; (fired once per press)
    mov.l   @({W3_HOLD},r5),r0  ; held LONG_N calls (HOLD, 1 = the first): the stock touch keys' long press (MENU ->
    mov.l   L_longn,r1          ; UTILITY: stage 2 of FUN_08db1f82, its 167th tick)
    cmp/hs  r1,r0
    bf      mp_open
    mov.l   @({W3_HOLD},r5),r0  ; long: the KEY SHIFT view, no toggle at the release; the calls it took kept
    mov.l   r0,@({W3_LCALLS},r5)
    mov     #1,r0
    mov.l   r0,@({W3_LONG},r5)
    bra     mp_open
    mov.l   r0,@({W3_OPEN},r5)
mp_up:
    mov.l   @({W3_HOLD},r5),r0
    tst     r0,r0
    bt      mp_open
    mov     #0,r0               ; released
    mov.l   r0,@({W3_HOLD},r5)
    mov.l   @({W3_LONG},r5),r1
    mov.l   r0,@({W3_LONG},r5)
    tst     r1,r1
    bf      mp_open
    mov     #1,r0               ; a short press: the key pulsed from now
    mov.l   r0,@({W3_PULSE},r5)
    mov.l   r8,@({W3_PT0},r5)
mp_open:
    mov.l   @({W3_OPEN},r5),r0  ; the KEY SHIFT view pending: view 1, and PERFORM's key when not in PERFORM
    tst     r0,r0
    bt      mp_inj
    mov     #0,r0
    mov.l   r0,@({W3_OPEN},r5)
    mov.l   L_vars,r1
    mov     #1,r0
    mov.l   r0,@({V_VIEW},r1)
    mov.l   L_mode,r1
    mov.l   @r1,r0
    cmp/eq  #7,r0
    bt      mp_inj
    mov     #1,r0
    mov.l   r0,@({W3_PPULSE},r5)
    mov.l   r8,@({W3_PPT0},r5)
mp_inj:
    mov     r5,r4               ; PERFORM's key pulsed
    bsr     mp_step
    add     #{W3_PPULSE},r4
    tst     r0,r0
    bt      mp_mt
    mov.l   L_pfraw,r1
    mov.b   @r1,r2
    mov     #{PF_BIT},r3
    or      r3,r2
    mov.b   r2,@r1
mp_mt:
    mov     r5,r4               ; MASTER TEMPO's bit: a pulse, or our on-screen button held (or W_MTINJ)
    bsr     mp_step
    add     #{W3_PULSE},r4
    tst     r0,r0
    bf      mp_key
    mov.l   L_vars,r1
    mov.l   @({V_OWNER},r1),r2
    mov.l   @({V_PRESSED},r1),r3
    mov.l   L_vars2,r1
    mov.l   @({W_MTINJ},r1),r1
    mov     r2,r0
    cmp/eq  #1,r0
    bf      mp_ret
    mov     r3,r0
    cmp/eq  #4,r0
    bt      mp_key
    tst     r1,r1
    bt      mp_ret
mp_key:
    mov.l   L_mtraw,r1
    mov.b   @r1,r2
    mov     #{MT_BIT},r3
    or      r3,r2
    mov.b   r2,@r1
mp_ret:
    lds.l   @r15+,pr
    rts
    mov.l   @r15+,r8

; one call of a pulse: r4 = its call number (0 = none; its start 12 after it), r8 = now -> r0 = 1 when its bit is set
; on this call (the number counted on, or 0 after its last call: PULSE_CALLS calls or more and PULSE_MS or more since
; the first), else 0; r1..r3 used, r5 / r8 kept
mp_step:
    mov.l   @r4,r0
    tst     r0,r0
    bt      ms_ret
    mov     r0,r1
    add     #1,r0               ; the next call's number
    mov.l   @(12,r4),r2
    mov     r8,r3
    sub     r2,r3               ; ms since the pulse's first call
    mov     #{PULSE_MS},r2
    cmp/hs  r2,r3
    bf      ms_set
    mov     #{PULSE_CALLS},r2
    cmp/hs  r2,r1
    bf      ms_set
    mov     #0,r0               ; this was its last call
ms_set:
    mov.l   r0,@r4
    mov     #1,r0
ms_ret:
    rts
    nop

; ======== the touch handler (panel task; chain head): r4 = touching, r5 = x, r6 = y, r7 = raw key buffer. A touch
; that starts on one of ours is ours to its release (the stock region held dead), all others go on.
ks_touch:
    mov.l   L_mode,r0
    mov.l   @r0,r0
    cmp/eq  #7,r0
    bf      tc_out
    mov.l   L_vars,r1
    tst     r4,r4
    bt      tc_rel
    mov.l   @({V_OWNER},r1),r0
    cmp/eq  #1,r0
    bt      tc_dead
    cmp/eq  #2,r0
    bt      tc_prev
    sts.l   pr,@-r15
    bsr     ks_hit
    nop
    lds.l   @r15+,pr
    mov.l   L_vars,r1
    tst     r0,r0
    bf      tc_mine
    mov     #2,r0
    bra     tc_prev
    mov.l   r0,@({V_OWNER},r1)
tc_mine:
    mov     r0,r2
    mov     #1,r0
    mov.l   r0,@({V_OWNER},r1)
    mov     r2,r0
    cmp/eq  #6,r0
    bt      tc_dead
    mov.l   r0,@({V_PRESSED},r1)
    cmp/eq  #5,r0
    bf      tc_n5
    mov.l   @({V_VIEW},r1),r0   ; the toggle
    xor     #1,r0
    bra     tc_dead
    mov.l   r0,@({V_VIEW},r1)
tc_n5:
    mov.l   L_pstate,r2         ; no track loaded: '-' / RESET / '+' show their pressed look only,
    mov.l   @r2,r2              ; the shift (and its blue bars) stays as it is
    tst     r2,r2
    bt      tc_dead
    cmp/eq  #1,r0
    bf      tc_n1
    mov.l   @({V_SHIFT},r1),r0  ; '-'
    cmp/eq  #-12,r0
    bt      tc_dead
    add     #-1,r0
    bra     tc_dead
    mov.l   r0,@({V_SHIFT},r1)
tc_n1:
    cmp/eq  #3,r0
    bf      tc_n3
    mov.l   @({V_SHIFT},r1),r0  ; '+'
    cmp/eq  #12,r0
    bt      tc_dead
    add     #1,r0
    bra     tc_dead
    mov.l   r0,@({V_SHIFT},r1)
tc_n3:
    cmp/eq  #2,r0
    bf      tc_dead             ; (4: MASTER TEMPO, its key below)
    mov     #0,r0               ; RESET
    bra     tc_dead
    mov.l   r0,@({V_SHIFT},r1)
tc_dead:                        ; (MASTER TEMPO's key for a touch on its button: ks_mapper)
    mov.l   L_region,r1
    mov     #0x1d,r0
    rts
    mov.l   r0,@r1
tc_out:
    mov.l   L_vars,r1
tc_rel:
    mov     #0,r0
    mov.l   r0,@({V_OWNER},r1)
    mov.l   r0,@({V_PRESSED},r1)
    mov.l   L_vars2,r2
    mov.l   r0,@({W_MTINJ},r2)
tc_prev:
    mov.l   L_touchprev,r1
    jmp     @r1
    nop

; r5 = x, r6 = y, r1 = vars -> r0: 0 not ours, 1 '-', 2 RESET, 3 '+', 4 MASTER TEMPO, 5 the toggle, 6 dead
ks_hit:
    mov.w   L_x642,r2
    mov     r5,r0
    sub     r2,r0
    mov.w   L_w140,r2
    cmp/hs  r2,r0
    bt      h1
    mov     r6,r0
    add     #-68,r0
    mov     #44,r2
    cmp/hs  r2,r0
    bt      h1
    rts
    mov     #5,r0
h1:
    mov.l   @({V_VIEW},r1),r0
    tst     r0,r0
    bt      h_none
    mov.w   L_y232,r2
    mov     r6,r3
    sub     r2,r3
    mov     #63,r2
    cmp/hs  r2,r3
    bt      h2
    mov     r5,r0
    add     #-116,r0
    mov     #{ks_art.WB},r2
    cmp/hs  r2,r0
    bt      h1a
    rts
    mov     #1,r0
h1a:
    mov.w   L_x313,r2
    mov     r5,r0
    sub     r2,r0
    mov     #{ks_art.WR},r2
    cmp/hs  r2,r0
    bt      h1b
    rts
    mov     #2,r0
h1b:
    mov.w   L_x508,r2
    mov     r5,r0
    sub     r2,r0
    mov     #{ks_art.WB},r2
    cmp/hs  r2,r0
    bt      h2
    rts
    mov     #3,r0
h2:
    mov.w   L_x715,r2
    mov     r5,r0
    sub     r2,r0
    mov     #67,r2
    cmp/hs  r2,r0
    bt      h3
    mov.w   L_ymt,r2
    mov     r6,r0
    sub     r2,r0
    mov     #53,r2
    cmp/hs  r2,r0
    bt      h3
    rts
    mov     #4,r0
h3:
    mov     r6,r0               ; dead: y 68..299, x 14..785, except REV and QUANTIZE
    add     #-68,r0
    mov.w   L_y232,r2
    cmp/hs  r2,r0
    bt      h_none
    mov     r5,r0
    add     #-14,r0
    mov.w   L_w772,r2
    cmp/hs  r2,r0
    bt      h_none
    mov     r5,r0
    add     #-18,r0
    mov     #68,r2
    cmp/hs  r2,r0
    bt      h4
    mov     r6,r0
    add     #-78,r0
    mov     #53,r2
    cmp/hs  r2,r0
    bf      h_none
h4:
    mov.w   L_x642,r2
    mov     r5,r0
    sub     r2,r0
    mov     #67,r2
    cmp/hs  r2,r0
    bt      h_dead
    mov.w   L_yq,r2
    mov     r6,r0
    sub     r2,r0
    mov     #53,r2
    cmp/hs  r2,r0
    bf      h_none
h_dead:
    rts
    mov     #6,r0
h_none:
    rts
    mov     #0,r0

; ======== the full-size waveform: in place of the drawability check of the perform refresh (its one call)
ks_wavecheck:
    mov.l   L_mode,r0
    mov.l   @r0,r0
    cmp/eq  #7,r0
    bf      wc_stock
    mov.l   L_vars,r1
    mov.l   @({V_VIEW},r1),r0
    tst     r0,r0
    bf      wc_ks
    mov.l   @({V_SURF},r1),r0   ; TRANSPORT: our surface away
    tst     r0,r0
    bt      wc_stock
    mov     #0,r0
    sts.l   pr,@-r15
    mov     r1,r4
    add     #{V_SURF},r4
""" + FP + """    mov.l   L_destroy,r1
    jsr     @r1
    nop
""" + FP + """    lds.l   @r15+,pr
wc_stock:
    mov.l   L_drawable,r1
    jmp     @r1
    nop
wc_ks:
    mov.l   r8,@-r15
    mov.l   r9,@-r15
    mov.l   r10,@-r15
    mov.l   r14,@-r15
    sts.l   pr,@-r15
    mov.l   L_fpmask,r14
    mov.l   L_vars,r9
""" + FP14 + """    mov.l   L_drawable,r1
    jsr     @r1
    nop
""" + FP14 + f"""    tst     r0,r0
    bt      wc_draw
    mov.l   r0,@-r15            ; not drawable (a message on the screen): ours away, then the stock path
    mov     r9,r4
    add     #{V_SURF},r4
    sts     fpscr,r3
    and     r14,r3
    lds     r3,fpscr
    mov.l   L_destroy,r1
    jsr     @r1
    nop
    sts     fpscr,r3
    and     r14,r3
    lds     r3,fpscr
    mov.l   @r15+,r0
    mov     #0,r1
    lds.l   @r15+,pr
    mov.l   @r15+,r14
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    rts
    mov.l   @r15+,r8
wc_draw:
    mov.l   L_stripsurf,r4      ; the strip away
    mov.l   @r4,r0
    tst     r0,r0
    bt      wc_nostrip
""" + FP14 + """    mov.l   L_destroy,r1
    jsr     @r1
    nop
""" + FP14 + f"""wc_nostrip:
    mov     r9,r10              ; our own handle (the main screen's G 0x0e736160 holds it only while its renderer
    add     #{V_SURF},r10       ; draws: whatever clears G between frames leaves ours alone)
    mov.l   @r10,r0
    tst     r0,r0
    bf      wc_render
wc_create:                      ; as the main screen makes its own, at y 64 (the TRANSPORT strip's top: same tick rows;
                                ; the main renderer FUN_08dc39b6 draws into it)
    add     #-64,r15
    mov     r15,r4
    mov     #0,r5
    mov     #52,r6
""" + FP14 + f"""    mov.l   L_memset,r1
    jsr     @r1
    nop
""" + FP14 + f"""    mov     #{WF_X},r0
    mov.l   r0,@(28,r15)
    mov     #64,r0
    mov.l   r0,@(32,r15)
    mov.w   L_wfw,r0
    mov.w   r0,@(8,r15)
    mov     #-113,r0            ; 143
    extu.b  r0,r0
    mov.w   r0,@(10,r15)
    mov     #9,r0
    mov.l   r0,@(12,r15)
    mov     #0,r0
    mov.l   r0,@(16,r15)
    mov     #59,r0              ; the strip's layer (the main screen's 58 is refused here)
    mov.l   r0,@(20,r15)
    mov     r10,r4
    mov     r15,r5
""" + FP14 + """    mov.l   L_create,r1
    jsr     @r1
    nop
""" + FP14 + f"""    add     #64,r15
    tst     r0,r0
    bt      wc_made
    mov     #0,r1
    bra     wc_done
    mov.l   r1,@r10
wc_made:
    mov.l   @r10,r4
    tst     r4,r4
    bt      wc_done
    mov     #1,r0
    mov     #1,r5
    mov     #8,r6
""" + FP14 + """    mov.l   L_acc,r1
    jsr     @r1
    nop
    mov.l   @r10,r4
    mov     #1,r5
    mov     #1,r6
""" + FP14 + """    mov.l   L_acc,r1
    jsr     @r1
    nop
    mov.l   L_colour,r6
    mov.l   r6,@-r15
    mov.l   @r10,r4
    mov     #2,r5
""" + FP14 + """    mov.l   L_col,r1
    jsr     @r1
    nop
    add     #4,r15
    mov.l   L_colour,r6
    mov.l   r6,@-r15
    mov.l   @r10,r4
    mov     #1,r5
""" + FP14 + """    mov.l   L_col,r1
    jsr     @r1
    nop
    add     #4,r15
    add     #-12,r15
    mov     #0,r0
    mov.l   r0,@r15
    mov.l   r0,@(4,r15)
    mov.l   L_whsize,r0
    mov.l   r0,@(8,r15)
    mov.l   @r10,r4
""" + FP14 + """    mov.l   L_rect,r1
    jsr     @r1
    nop
    add     #12,r15
wc_render:
    mov.l   @r10,r0
    tst     r0,r0
    bt      wc_done
    mov.l   L_mainsurf,r8
    mov.l   @r8,r1
    mov.l   r1,@-r15
    mov.l   r0,@r8
    sts     fpscr,r3
    and     r14,r3
    lds     r3,fpscr
    mov.l   L_render,r1
    jsr     @r1
    nop
    mov.l   @r15+,r1
    mov.l   r1,@r8
wc_done:
""" + FP14 + """    lds.l   @r15+,pr            ; (dropped: back after the strip code)
    mov.l   @r15+,r14
    mov.l   @r15+,r10
    mov.l   @r15+,r9
    mov.l   @r15+,r8
    mov.l   L_waveret,r1
    lds     r1,pr
    rts
    nop

; ======== the screen's exit: our surface away, then the stock exit (the strip)
ks_exit:
    sts.l   pr,@-r15
    mov.l   L_vars,r1
    mov.l   @(V_SURF,r1),r0     ; (a symbol: this part is no f-string; sh4asm refuses braces)
    tst     r0,r0
    bt      ex_prev
    mov     #0,r0
    mov     r1,r4
    add     #V_SURF,r4
""" + FP + """    mov.l   L_destroy,r1
    jsr     @r1
    nop
""" + FP + """ex_prev:
    lds.l   @r15+,pr
    mov.l   L_exitprev,r1
    jmp     @r1
    nop
"""

POOL = {
    'L_ks0': ('word', 'KS0'), 'L_ksend': ('word', 'KSEND'), 'L_utab': ('long', 'UTAB'),
    'L_extdir': ('long', 'EXTDIR'), 'L_imgbase': ('long', 'IMGDIR'), 'L_reentry': ('long', 'LOOKUP_REENTRY'),
    'L_lkprev': ('long', 'LK_PREV'), 'L_fllast': ('long', 'FL_LAST'), 'L_vars': ('long', 'VARS'),
    'L_k7fff': ('word', '0x7fff'), 'L_refprev': ('long', 'REFRESH_PREV'), 'L_fpmask': ('long', 'FPMASK'),
    'L_screen': ('long', 'SCREEN_VAR'), 'L_n8tab': ('long', 'N8TAB'), 'L_n144': ('word', '144'),
    'L_n164': ('word', '164'), 'L_getnode': ('long', 'GETNODE'), 'L_setimage': ('long', 'SETIMAGE'),
    'L_ovrtab': ('long', 'OVRTAB'), 'L_save': ('long', 'SAVE'), 'L_rown': ('long', 'ROW_N'),
    'L_rowbuf': ('long', 'ROWBUF'), 'L_tmpbuf': ('long', 'TMPBUF'), 'L_ptab': ('long', 'PTAB_A'),
    'L_stride': ('word', 'ROW_W * 2'), 'L_lbx11': ('word', 'LBX0 + 11 * BAR_P'), 'L_rbx0': ('word', 'RBX0'),
    'L_bary': ('word', 'BARY * ROW_W'), 'L_barlit': ('word', 'BARLIT'), 'L_shtxt': ('long', 'SHTXT'),
    'L_boxes': ('long', 'BOXES'), 'L_pals': ('long', 'PALS'), 'L_rowend': ('long', 'ROWBUF + ROW_W * ROW_H * 2'),
    'L_names': ('long', 'NAMES'), 'L_gidx': ('long', 'GIDX'), 'L_grec': ('long', 'GREC'), 'L_gdata': ('long', 'GDATA'),
    'L_hff': ('word', '0xff'), 'L_roww': ('word', 'ROW_W'), 'L_mode': ('long', 'MODE_VAR'),
    'L_region': ('long', 'REGION_VAR'), 'L_pstate': ('long', 'PSTATE'), 'L_touchprev': ('long', 'TOUCH_PREV'), 'L_x642': ('word', '642'),
    'L_w140': ('word', '140'), 'L_y232': ('word', '232'), 'L_x313': ('word', '116 + XR'), 'L_x508': ('word', '116 + XP'),
    'L_x715': ('word', '715'), 'L_ymt': ('word', 'MT_Y'), 'L_yq': ('word', 'Q_Y'), 'L_w772': ('word', '772'), 'L_mainsurf': ('long', 'MAIN_SURF'),
    'L_destroy': ('long', 'SURF_DESTROY'), 'L_drawable': ('long', 'DRAWABLE'), 'L_stripsurf': ('long', 'STRIP_SURF'),
    'L_memset': ('long', 'MEMSET'), 'L_create': ('long', 'SURF_CREATE'), 'L_acc': ('long', 'SURF_ACC'),
    'L_colour': ('long', '0xffff00ff'), 'L_col': ('long', 'SURF_COL'), 'L_whsize': ('long', 'WF_W + 143 * 65536'), 'L_wfw': ('word', 'WF_W'),
    'L_rect': ('long', 'SURF_RECT'), 'L_render': ('long', 'MAIN_RENDER'), 'L_waveret': ('long', 'WAVE_RET'),
    'L_exitprev': ('long', 'PERF_EXIT'), 'L_vars2': ('long', 'VARS2'), 'L_titlecopy': ('long', 'TITLE_COPY'),
    'L_mtflag': ('long', 'MT_FLAG'), 'L_titletxt': ('long', 'TITLE_TXT'), 'L_keytxt': ('long', 'KEY_TXT'),
    'L_keylen': ('long', 'KEY_LEN'), 'L_flat': ('word', '0x266d'), 'L_mapper': ('long', 'MAPPER'),
    'L_mtraw': ('long', 'RAWKEYS + MT_RAW'), 'L_vars3': ('long', 'VARS3'), 'L_longn': ('long', 'LONG_N'), 'L_ptick': ('long', 'P_TICK'),
    'L_dbgkey': ('long', 'DBGKEY'),
    'L_tempo': ('long', 'FADER_TEMPO'), 'L_q20k': ('long', '53687'), 'L_q20one': ('long', '0x100000'),
    'L_m100pc': ('word', '0xd8f0'),
    'L_pfraw': ('long', 'RAWKEYS + PF_RAW'), 'L_fadtab': ('long', 'FADTAB'), 'L_shttl': ('long', 'SHTTL'),
    'L_keycol': ('long', 'KEY_COL'), 'L_kindat': ('word', 'LOAD_KIND_AT'), 'L_ldprev': ('long', 'LOAD_PREV'),
}


def pooled(text, k):
    """a section with its own literal pool after it: every L_name becomes L_name_k"""
    used = sorted(set(re.findall(r'\bL_\w+\b', text)))
    text = re.sub(r'\b(L_\w+)\b', lambda m: m.group(1) + '_' + k, text)
    out = text + '    .align 4\n'
    out += ''.join(f'{n}_{k}:\n    .long {POOL[n][1]}\n' for n in used if POOL[n][0] == 'long')
    out += ''.join(f'{n}_{k}:\n    .word {POOL[n][1]}\n' for n in used if POOL[n][0] == 'word')
    return out + '    .align 4\n'


secs = re.split(r'(?m)^(?=; ======== )', src_asm)
src_asm = ''.join(pooled(t, str(i)) for i, t in enumerate(secs) if t.strip())
SYMS = {k: v for k, v in globals().items() if re.fullmatch(r'[A-Z][A-Z0-9_]+', k) and isinstance(v, int)}
asm = Asm(CODE, SYMS)
asm.symbols.update({k.lower(): v for k, v in list(asm.symbols.items())})
asm.src(src_asm)
code = asm.assemble()
L = asm.labels
img += code
END = B + len(img)
LIMIT = int(os.environ.get('KS_LIMIT', '0x092f4000'), 16)       # the flac variant's decoder must still fit below the
assert END <= LIMIT, f"Key Shift ends at {END:#x}, above {LIMIT:#x}"   # LINK buffer (0x09300000) after us

# ---- the patches
put32(SCR + 8, L['ks_refresh'])
put32(SCR + 12, L['ks_exit'])
put32(TOUCH_LIT, L['ks_touch'])
put32(LOOKUP_FN + 8, L['ks_lookup'])
put32(WAVE_LIT, L['ks_wavecheck'])
put32(TITLE_LIT, L['ks_title'])
put32(MAPPER_LIT, L['ks_mapper'])
put32(LOAD_HOOK + 6, L['ks_load'])
put16(NREC(8) + 8, 638)                            # PERFORM at the stock x in the perform panel (screen 642)
put32(NREC(8) + 12, KS0 + ID_N8T)
for i in range(4):
    put32(rom(N8TAB) + 4 * i, KS0 + ID_N8T + i)

open(outp, 'wb').write(img)
HOOKS = [(SCR + 8, REFRESH_PREV, 'ks_refresh'), (SCR + 12, PERF_EXIT, 'ks_exit'), (TOUCH_LIT, TOUCH_PREV, 'ks_touch'),
         (LOOKUP_FN + 8, LK_PREV, 'ks_lookup'), (WAVE_LIT, DRAWABLE, 'ks_wavecheck'), (TITLE_LIT, TITLE_COPY, 'ks_title'),
         (MAPPER_LIT, MAPPER, 'ks_mapper'), (LOAD_HOOK + 6, LOAD_PREV, 'ks_load')]
PATCHES = [(NREC(8) + 8, 2), (NREC(8) + 12, 4), (rom(N8TAB), 16)]
syms = dict(AREA=AREA, END=END, VARS=VARS, VARS2=VARS2, HOOKS=[[a, p, n] for a, p, n in HOOKS], PATCHES=PATCHES,
            Q_Y=Q_Y, MT_Y=MT_Y, PERFORM_STOCK=PERFORM_STOCK, FPMASK=FPMASK, MODE_VAR=MODE_VAR, MT_FLAG=MT_FLAG,
            TEMPO_SET=TEMPO_SET, FADER_TEMPO=FADER_TEMPO, JOG_FLAG=JOG_FLAG, FADER_BENT=FADER_BENT, KEY_COL=KEY_COL,
            GREY_IX=GREY_IX, COLTAB=COLTAB, SHTTL=SHTTL, TITLE_SHIFT_FMT=TITLE_SHIFT_FMT, KEY_PEN_X=KEY_PEN_X,
            BAR_X1=BAR_X1, TITLE_WIDEST=list(TITLE_WIDEST),
            RAWKEYS=RAWKEYS, TITLE_TXT=TITLE_TXT, KEY_TXT=KEY_TXT, KEY_LEN=KEY_LEN, LOAD_KIND_AT=LOAD_KIND_AT,
            W=dict(MTINJ=W_MTINJ, TSIG=W_TSIG), VARS3=VARS3,
            W3=dict(CNT=W3_CNT, HOLD=W3_HOLD, LONG=W3_LONG, OPEN=W3_OPEN, PULSE=W3_PULSE, PPULSE=W3_PPULSE, T0=W3_T0,
                    PT0=W3_PT0, PPT0=W3_PPT0, LCALLS=W3_LCALLS),
            P_TICK=P_TICK, LONG_N=LONG_N, TOUCH_STAGES=TOUCH_STAGES, PULSE_MS=PULSE_MS, PULSE_CALLS=PULSE_CALLS, DBGKEY=DBGKEY, PF_RAW=PF_RAW, PF_BIT=PF_BIT, FIELDS=dict(TOT=V_TOT, VIS144=V_VIS144, VAPPLIED=V_VAPPLIED,
            SURF=V_SURF, LAST8=V_LAST8), V=dict(VIEW=V_VIEW, SHIFT=V_SHIFT, PRESSED=V_PRESSED, OWNER=V_OWNER,
            ROWID=V_ROWID, ROWSIG=V_ROWSIG, INKS=V_INKS, TOT=V_TOT, KEY=V_KEY, MT=V_MT), KS0=KS0, KSEND=KSEND,
            EXTDIR=EXTDIR, UTAB=UTAB, OVRTAB=OVRTAB, SAVE=SAVE, BUF8=BUF8, BUFL=BUFL, BUFM=BUFM, ROWBUF=ROWBUF,
            TMPBUF=TMPBUF, BUFEND=BUFEND, SLOT_EXT=SLOT_EXT, FL_SLOT=FL_SLOT, FL_SLOT_SZ=FL_SLOT_SZ, GIDX=GIDX, GREC=GREC, GDATA=GDATA, NAMES=NAMES, SHTXT=SHTXT, BOXES=BOXES, FADTAB=FADTAB, FAD_LO=FAD_LO, FAD_N=FAD_N, ONKEY_PCT=ONKEY_PCT,
            PALS=PALS, ROW_N=ROW_N, PIECES=PIECES, CODE=CODE, REFRESH_PREV=REFRESH_PREV, TOUCH_PREV=TOUCH_PREV,
            LK_PREV=LK_PREV, img_end=END, lookup_chained='raw',
            streams={k: [a, n_, r] for k, (a, n_, r) in STREAMS.items()},
            **{k: v for k, v in L.items() if not k.startswith('L_')})
json.dump(syms, open(outp + '.syms.json', 'w'), indent=0)
lz = sum(n_ for _, n_, _ in STREAMS.values())
raw = sum(r for _, _, r in STREAMS.values())
print(f"key shift: ids {KS0:#x}..{KSEND - 1:#x}, images {raw} B as {lz} B, buffers {BUFEND - FL_SLOT} B "
      f"from the Filter's SLOT ({FL_SLOT_SZ} B there + {SLOT_EXT} B zero extension after it), code {len(code)} B at {CODE:#x}, end {END:#x} (+{END - AREA} B)")
print(f"title: the widest key + shift {TITLE_WIDEST[1]!r} inked to x {TITLE_WIDEST[0]} (the bar to {BAR_X1})")
print("sha256", hashlib.sha256(img).hexdigest())
