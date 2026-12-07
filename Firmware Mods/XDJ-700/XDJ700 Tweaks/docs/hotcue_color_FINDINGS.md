# HOT CUE COLOR - XDJ-700 v1.15 (stage 1, `src/build_hotcue.py`)

Scope of the stage:
1. Hot cue colours from rekordbox (PCP2) on pads / overview / detail waveform.
2. Copy the MK2 behaviour "newly created hot cues get a colour when HOT CUE COLOR is ON".
3. Persist the HOT CUE COLOR on/off option the way the MK2 does.
4. Implement everything on the MK2's 8 hot cue model (A..H, 8-colour palette) although the stock 700 GUI has only A, B, C
   (the 8 hot cues stage adds the other pads).

## MK2 facts
* New hot cue colours: when a hot cue is created on the player, FUN_09485260(pad n) runs (caller FUN_0949233e / FUN_094923da / FUN_094925ec).
  It calls the option getter FUN_0943e716; ON -> colour = FUN_0953d582(n) (palette entry n = 1..8), OFF -> default green FUN_0953d686.
  The RGB is sent to the cue (and the panel). The pad colour on screen is the cue's stored colour. With the option switched on in the
  Utility menu BEFORE creating the cues: A red, B cyan, C lime, D violet (OFF: all green). (The boot code overwrites the
  option variable, so it cannot be preset by poking RAM.)
* Palette = table of 12-byte entries {0, rekordbox colour index, 0x00BBGGRR}, ROM 0x080f9ae4 + 12*(n-1):
  | n | idx  | RGB          |
  |---|------|--------------|
  | 1 | 0x2b | 255,0,23     |
  | 2 | 0x08 | 0,196,255    |
  | 3 | 0x17 | 51,255,0     |
  | 4 | 0x3c | 77,0,255     |
  | 5 | 0x13 | 0,255,48     |
  | 6 | 0x26 | 255,94,0     |
  | 7 | 0x01 | 0,0,255      |
  | 8 | 0x20 | 255,232,0    |
  default (OFF / no colour) idx 0x15, 0,255,0 (green).
* Persistence: the MK2 DOES save the option. Both firmwares keep their Utility settings as an 8-byte record (4 halfwords) appended to a
  NOR flash settings sector (MK2 sector 0xf20000 in its flash image, 700 0x7f0000). Toggling HOT CUE COLOR ON changes
  halfword 3 from 0x0022 to 0x00a2, i.e. bit 7 (0x80) of the 4th halfword = HOT CUE COLOR. Not written to the USB stick.
* 700: the same record format. Stock record after a SLIP FLASHING change: 0x0179 0x403b 0x0495 0x0022. The record writer is
  FUN_08c5bff4(hw0,hw1,hw2,hw3) (appends only if different from the last record, cached at 0x0a4fd0f4+0x24..), called from pr=0x08c5ef68
  (pack function in 0x08c5ee02..; to be analysed); flash primitives FUN_08c5bd2c (halfword write), FUN_08c5d9ba (program), FUN_08c5dab0 (AMD command).

## Results
* 700 cue list: a hot cue created on the player appears in the track's cue list (ctx+0x1368 block) with tail size 0 / pointer 0; a rekordbox cue
  has the PCP2 colour block. A hot cue present only in the DAT (PCP2 tag unknown/renamed) has no list entry at all. All three mean "no stored colour".
* Packer FUN_08d69b92: builds the 8-byte settings record in RAM (REC_BUF 0x0b707dd0 + idx*40, idx = word 0x0e7341ec, double buffered), keeps byte 6 bit 7,
  compares with the previous buffer and sends the record to the settings task (message type 2), which calls FUN_08c5bff4 (flash append). Stock Utility
  commit calls it when the row's commit function returns 1 (0x08dd2974). Unpack at boot: 0x08d6a230 (called from 0x08d69b0e).
* Flash settings sector (700): sector 127 = 0x7f0000 (8 KB), magic "FBOK" in the last 4 bytes, records of 8 bytes from offset 8; default record in ROM
  0x0807e0ac = 0x0179 0x403f 0x0495 0x0022.
* MK2 default OFF; palette, record bit and unpack code: see above.

## The colour of a hot LOOP recorded on the player
On the stock MK2 a loop recorded with REC while a loop plays is ORANGE on its pad under HOT CUE COLOR OFF *and* ON; a plain
cue is green (OFF) / its palette colour (ON). What the MK2 does (disassembly of its app):
* REC FUN_09485260: if a loop is active (0x0948757a() != 0) the colour is the loop default, getter 0x0953d698 = entry 4
  of the 12-byte colour table 0x080f9a9c: {0, code 0x24, R 255, G 140, B 0}; else ON (0x0943e716() == 1) -> palette
  FUN_0953d582(pad) only when 0x094975fc() == 0 (u16 0x0d5b0e7c != 23) and 0x094f8b42() != 4 (0x09485326..0x09485376),
  otherwise, and with OFF, the getter 0x0953d686 = entry 3 {0, 0x15, 0, 255, 0} (green). (Those two extra green conditions
  concern plain cues; rc_hook does not model them - not traced what they stand for.) Then FUN_0948385e(pad, loop, colour):
  slot record 0x0d5adf60 + pad * 108: +4 = 3, +52 = the loop flag, +56..+67 = the 12-byte colour.
* Record builder FUN_0929af92 (DB side, entry = message + 0x70, colour bytes at entry +0x61..+0x63): "has a colour" is
  false for hot 0, RGB 0,0,0, a plain cue (entry +0 bit 0 clear) with 0,255,0 and a LOOP (bit 0 set) with 255,140,0. So
  a recorded loop's colour is never written: the stick gets no colour (RGB 0 in the 0x2c extension when the message's
  uninitialised words make it write one, none otherwise) - the same as a cue recorded with OFF. Type byte +6 = 2 for a
  loop (entry +0 bit 0), 1 otherwise; byte 0x1d = 3 for both.
* A colourless loop is drawn with the MK2's loop default: pads (255,140,0) (FUN_09482fae: stored RGB 0 -> getter
  0x0953d698; static), markers 0xfb80. The overview's top row, drawn from the stick's cue list, already shows the
  recorded loop as 0xfb80 in the session, so "no colour" is the whole story on the stick. (In the session the MK2's lower
  rows show the record's (255,141,0).)

The 700: the hot-cue record task copies the deck slot's 0x38-byte record (0x0ba2c0b8 + slot * 0x40, FUN_08d90b6c) to
message + 0x70 and sends cmd 0x404 (0x405 when +0 bit 3, a memory cue) through the send literal 0x08d90ef0; the DB
task's builder FUN_08b79c5c (entry pointer = message + 0x70 at 0x08b79d04) writes PCP2 type 2 when entry +0 bit 0 is
set (0x08b79d86..0x08b79d94: `tst #1` / 1 / 2) - the MK2 builder's own test. That bit is what `rc_hook` now tests:
a loop gets no colour extension and COLPEND[slot] = 0, so get_colours / COLTAB give 0 and the pads (hc4) and markers
(stage 6) draw their colourless-loop orange. Not the deck's loop-active word 0x0b6c3d4c or cmd 0x13 (= REC while
playing): those are live state, read when the record task's message is sent, not what was recorded. The same bit in
every route: stock-DSP Combined builds (hc4 `rec_send` rewrites only the hot number, the low half stays), the 8 Hot Cue
Preload builds (P8 `rec_send` takes hot and loop bit from the record and copies D..H to LINKEXT), Tweaks alone (rc_hook
straight on the literal). Room: the reader form's 0x800-byte block was full; the +0x24 store became `mov #0x24,r0 /
mov #3,r1 / mov.b r1,@(r0,r3)` and two `extu.w` before tests that cannot change with it went (rc_hook's hot number,
wr_hook's comment length), so the block, EXT_tab, COLCACHE and COLPEND keep their addresses (wr_hook moves by 2).

Checked on the interpreter: verify_hotcue (new loop / plain / COLPEND / sign-bit cases, and the record send chain as built
when the 8 hot cues stage sits in front), the full Tweaks chain + verify_static, and the Combined images (rec_send ->
rc_hook: hot loops none, plain cues the palette colour with ON; hc4's VAR_LOOPMASK and COLTAB agree). Known limit: a hot
loop recorded on D..H in the stock-DSP Combined builds is written to the stick as a loop without a colour, but those builds
play and draw D..H as plain cues, so its pad shows the plain default (green) there, not orange.
