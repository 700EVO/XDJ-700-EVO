# Hot cue colour - XDJ-700 v1.15

Scope:
1. Hot cue colours from rekordbox (PCP2) on pads / overview / detail waveform.
2. The MK2 behaviour "newly created hot cues get a colour when HOT CUE COLOR is ON".
3. The HOT CUE COLOR on/off option is saved, on the 700 the same way as on the MK2.
4. Everything is implemented on the MK2's 8 hot cue model (A..H, 8-colour palette) although the stock 700 GUI has only A, B, C.

## MK2 facts established so far
* New hot cue colours: when a hot cue is created on the player, FUN_09485260(pad n) runs (caller FUN_0949233e / FUN_094923da / FUN_094925ec).
  It calls the option getter FUN_0943e716; ON -> colour = FUN_0953d582(n) (palette entry n = 1..8), OFF -> default green FUN_0953d686.
  The RGB is sent to the cue (and the panel). The pad colour on screen is the cue's stored colour. Seen in the emulator with the option switched on via the
  Utility menu BEFORE creating the cues: A red, B cyan, C lime, D violet (OFF: all green).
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
  NOR flash settings sector (MK2 sector 0xf20000 in the emulator flash image, 700 0x7f0000). Toggling HOT CUE COLOR ON changes
  halfword 3 from 0x0022 to 0x00a2, i.e. bit 7 (0x80) of the 4th halfword = HOT CUE COLOR. Not written to the USB stick.
* 700: the same record format. Stock record after a SLIP FLASHING change: 0x0179 0x403b 0x0495 0x0022. The record writer is
  FUN_08c5bff4(hw0,hw1,hw2,hw3) (appends only if different from the last record, cached at 0x0a4fd0f4+0x24..), called from pr=0x08c5ef68
  (pack function in 0x08c5ee02..; to be analysed); flash primitives FUN_08c5bd2c (halfword write), FUN_08c5d9ba (program), FUN_08c5dab0 (AMD command).
  Emulator flash: attach `-drive if=pflash,format=raw,file=<16 MiB 0xFF file>,snapshot=off`.

## Results
* 700 cue list: a hot cue created on the player appears in the track's cue list (ctx+0x1368 block) with tail size 0 / pointer 0; a rekordbox cue
  has the PCP2 colour block. A hot cue present only in the DAT (PCP2 tag unknown/renamed) has no list entry at all. All three mean "no stored colour".
* Packer FUN_08d69b92: builds the 8-byte settings record in RAM (REC_BUF 0x0b707dd0 + idx*40, idx = word 0x0e7341ec, double buffered), keeps byte 6 bit 7,
  compares with the previous buffer and sends the record to the settings task (message type 2), which calls FUN_08c5bff4 (flash append). Stock Utility
  commit calls it when the row's commit function returns 1 (0x08dd2974). Unpack at boot: 0x08d6a230 (called from 0x08d69b0e).
* Flash settings sector (700): sector 127 = 0x7f0000 (8 KB), magic "FBOK" in the last 4 bytes, records of 8 bytes from offset 8; default record in ROM
  0x0807e0ac = 0x0179 0x403f 0x0495 0x0022. The emulator's init always reformats it (so no cross-boot restore test is possible there).
* MK2 default OFF; palette, record bit and unpack code: see above. In the MK2 emulator the option has to be switched on through the Utility menu BEFORE creating
  cues (a poke at boot is overwritten by the boot code).
