"""XDJ-700 v1.15: the XDJ-1000MK2's system font for the Latin / Cyrillic languages (Tweaks stage 7).

Built on the output of the earlier stages (chainable); see ../docs/font_FINDINGS.md.

What this patch does
--------------------
* The 700 and the MK2 draw text with the same font engine and the same text drawer. The 700's system font is a 1-bit 24 px
  face; the MK2's is a 2-bit (anti-aliased) 27 px face, heavier and condensed. The engine only knows "format 3" fonts,
  whose provider (glyph + metrics handlers) hard-codes each firmware's own glyph layout, so the MK2 data cannot simply be
  dropped in (every text would draw blank).
* The 700 opens 10 fonts at boot, font i in format-3 slot i. Font 9 is never named by a language set (its data is only
  reached as the continuation of font 8's Chinese glyphs, by address). This stage points font 9 at the MK2's Latin font
  (its font 0, appended here with its glyph tables), and puts a small provider in front of the 700's format-3 glyph and
  metrics handlers: slot 9 is served the MK2's way (the MK2's FUN_09355d4a / FUN_09355b9e, Latin part), every other slot
  goes to the 700's handlers unchanged.
* The language sets with a Latin or Cyrillic character set (charset 4 or 6: English, the European languages, Russian) get
  the MK2's descriptor values: 27 px cell, anti-aliased (+6 = 1), font 9. Japanese, Chinese and Korean keep the 700's own
  fonts (the MK2's CJK fonts do not fit).
* The browse labels' brackets: rekordbox's and the 700's own menu labels are marked U+FFFA / U+FFFB ("\ufffaARTIST\ufffb"),
  and the engine hands those to the font as KS X 1001 codes a1bc / a1bd (charset 0xf) or as 0xfffa / 0xfffb. The MK2
  draws them as 【 】, served from its Korean font 3 (KS X 1001 a1bc / a1bd); so do these. The rating stars ☆ ★ of the
  TRACK FILTER screen come from the same font.
* Every other two-byte code (symbols, hanzi, Hangul, kana and kanji: the GB, KS X 1001 and Japanese charsets) is drawn
  with the 700's own glyph, widened from 1 to 2 bits per pixel, since one string is drawn at one bit depth. (The MK2's GB
  symbol font 5 and its Korean symbol rows are not appended: they would take 311 KB of RAM.)
* Clip: the engine clips each string to its text box. The 700's boxes are made for 24 px glyphs, the MK2's for 27 px, so
  descenders (p, y, g) would be cut off. The 11 references to the draw-string entry FUN_08c2d19c point at a wrapper that,
  for strings in the MK2 font only, passes a copy of the clip rectangle 2 px taller at the top and 3 px at the bottom.
  A box 27 px or taller (MK2-sized) passes unchanged; the 700's title / header bar box (y 78, 24 px) gets the 30-row bar
  itself as clip and the string 3 px higher (see the bars below).
* TITLE / HEADER BARS 30 rows, as the MK2's: every title / header bar is 30 rows at y 73..102, grown UPWARD, nothing
  below y 102 moves: the main screen's title bar (main panel node 5, its image set per BACKGROUND COLOR from column 2 of
  the bar-image table 0x0e734d60), the list panel's header bar (node 67: browse lists, search, TAG LIST, INFO, UTILITY)
  and the right-hand panel's background 0x3c2 (node 31: MENU / MY SETTINGS / LIST MENU / INFO / LINK INFO headers).
  The bar-image table's column 2 names our ids MB_ID0.., which the image lookup (chained in front of stage 1's accessor
  head) composes into one slot: the 700's own bar rows 0, 1, 2, 2, 2, 2, 3..26. The slot lies in the pixel memory of the
  main bar's own stock images 0x329..0x331, which nothing reads any more; the pixels come from the list / info bars of
  the same colour (their rows equal the main bar's left / right of x 400, checked at build time) or the default 0x328.
  A node above its panel's top is not drawn, so the three panels (main, list, right-hand) move 3 rows up (root records
  y0 73, descriptors 247 / 246 / 246 rows) and every node of theirs 3 rows down in the data ROM except the bar node and
  the list's category icon / the main title's two icons (0x4c, 0x36: screen y 75); the two run-time cursor y tables get
  + 3 too. The bar text gets the 30-row clip and its string 3 px up (the MK2's place relative to the bar: icon ink bar
  + 4, capitals bar + 5): the main title / key / "Not Loaded." boxes (y 78, h 24) follow the same rule as every other bar
  box (clip y 73 h 30, anchor bar + 2, caps bar + 5), so the wrapper does not look at the screen. The right-hand panel
  sits at y 73 on every screen (its header = the bar's rows).
* The list's scrolling (marquee) text is drawn into its own off-screen layer, placed ONCE at creation (FUN_08dbfd24,
  0x08dbfed6) at screen (node x0 + 98, node y0 + 76): the list panel's STOCK origin as immediates. The panel is at y 73
  and its nodes 3 rows down in the data ROM, so the layer's y immediate is 73 (the panel's origin) and the scrolling
  text lands on the static text's rows (string at layer y 0, no clip rectangle, 256 x 30 layer; only the list panel
  object's nodes scroll).
* Anti-aliasing: the 700's font engine is an older version than the MK2's. Its 16-bit pixel writer (FUN_08c2f5c2) only
  checks that a glyph pixel is non-zero, so 2-bit glyphs come out without their grey levels (every partial pixel full
  ink). The MK2's writer looks the level up in a pre-blended gradient table. The engine asks an app-supplied getter
  (0x08c2f68c, installed from the literal at 0x08c2f92c) for the writer once per string, with the glyphs' log2 bit
  depth; a wrapper returns an anti-aliasing writer for 2-bit strings on 16-bit surfaces: level 3 is the stock write;
  levels 1 and 2 write the MK2's own fixed colour from its gradient table (copied from the MK2 app: 24 rows, a half for
  dark and one for light backgrounds), picked by the text colour (rows 0..11) and the background under the pixel, as the
  MK2's text object names them (rendered as the MK2 does); rows 12..23 where the base row would leave a
  halo (black on the mid-grey title bars -> row 12, the MK2's menu-title row; grey on the UTILITY value cell
  -> row 23). A text colour the table lacks, or a
  translucent one, blends into the real background with coverage fitted to the MK2's list tones (dark text 66 / 161,
  light text 117 / 191, /256). 1-bit strings keep the stock writer.
* Differences from the MK2's provider: ASCII always comes from the English table (the MK2's tables for charsets 5..8
  leave ASCII blank), codes above 0xff in a table charset draw '~' (the MK2 would read past the table), the brackets
  above, and the 700's glyphs for every two-byte code.
* Code + data: one area appended after the input image (0x091c3000.. on the Tweaks chain).

usage: build_font.py <in app (previous stage)> <out app> <MK2 app>
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

class _Pin:
    """an expected stock byte sequence kept as length + SHA-256 only (no firmware bytes in the
    source): compares equal to exactly those bytes, len() is their length"""
    def __init__(self, n, h): self.n, self.h = n, h
    def __len__(self): return self.n
    def __eq__(self, o):
        import hashlib as _h
        return isinstance(o, (bytes, bytearray, memoryview)) and len(o) == self.n and _h.sha256(bytes(o)).hexdigest() == self.h
    __hash__ = None


B = 0x08000000
IMG_END = 0x091bd788
D7 = 0x0e7335f4 - 0x08e60698                     # 700 .data: RAM - ROM initialiser

# ------------------------------------------------------------------------------------------------ 700 addresses
FMT3_REC = 0x0807b444                            # format-3 registration record: {3, open, close, info, metrics, glyph, close2}
FMT3_METRICS, FMT3_GLYPH = 0x08c28296, 0x08c2841c
SLOTS = 0x09d301f4                               # format-3 slot table, 0xc per slot: +2 open flag, +8 font data
FONT_TAB, NFONTS = 0x08e60698, 10                # font data table (ROM initialiser of 0x0e7335f4): {data, size, format}
DESC, NSETS = 0x08e60710, 18                     # descriptors of font 0 (ROM initialiser of 0x0e73366c), 16 bytes per set
MEMCPY = 0x08e1d2e0
MEMCPY_LIT = 0x08c28a54                          # the 700 glyph handler's memcpy literal
SLOT = 9
FONT9_STOCK = (0x08f81988, 0x1e4110, 3)
DRAW = 0x08c2d19c                                # the engine's draw-string entry; its clip rectangle is the text box
DRAW_LITS = [0x08d272c8, 0x08d2762c, 0x08db3f10, 0x08db5780, 0x08dbb8bc, 0x08dc00ac, 0x08dc03e0, 0x08dc668c, 0x08dc6a3c,
             0x08dc6cf8, 0x08dccee8]             # every reference to it
CLIP_UP, CLIP_DOWN = 2, 3                        # the MK2 glyphs are 27 px where the 700's boxes fit its 24 px glyphs
# a box at least as tall as the MK2's cell is an MK2-sized box (the Shortcut Screen's / Filter's MK2
# text node records): passed through as it is, so the MK2's own clip stays (the +3 would let C / G / S's overshoot row through).
MK2_CELL = 27
# The 700's title / header bars (the main screen's title, the list panel's source / UTILITY title, the right-hand panel's
# grey headers: image nodes 0x3eb / 0x351.. / 0x3c2, 27 rows at y 76 in the stock app) hold their text in a 24 px box at
# y 78 (text nodes main 1 / 2, list 2 / 3, dialog 0: y 78..102, the only ones there). Here those bars are 30 rows, grown
# UPWARD: y 73..102 (everything below y 102 untouched); see BAR30_* below. The text box (y 78, h 24) gets the 30-row bar
# as clip (y 73: BAR_CLIP_DY, h 30: BAR_GROW) and the string 3 px up (BAR_DY, anchor 75). The MK2's bar sits at 69 in its
# screen, ours is 4 rows below it, so the anchor goes 1 row up from the MK2's to keep the MK2's relation of every bar
# element (bracket / icon ink, capitals, the count, the right-hand header text, the FILTER funnel) to the bar: bracket /
# icon ink bar + 4 (77), capitals bar + 5 (78), the cell 75..101 (the MK2's one clear row below). The clip keeps the cell's
# last rows 25 / 26 (MK2 glyph rows with g's bowl, the y / j hooks, p / q stems).
BAR_Y, BAR_H, BAR_DY = 78, 24, -3
BAR_CLIP_DY, BAR_GROW = -5, 6                    # clip y 73, h 30 (the 30-row bar)
# The bars' icons move up with the text (screen y 78 -> 75), so icon and text keep the MK2's relation (MK2 browse: icon
# ink 73 = bar + 4, caps 74; ours 77 / 78 at the bar 73). List panel (record 5): the category icon 0x2. Its node keeps its
# stock data ROM y 2: the panel's origin moves 3 rows up (below). The main panel's two title icons (0x4c at x 110 and 0x36
# at x 639) keep their stock y too, see MAIN_* below.
BAR_ICONS = [0x08e39234]                         # data ROM initialiser of the type-1 image node ({.., x, y, id})
# Every symbol in a title / header bar is a 24 x 24 image node - the list panel's category icon (this node; its image set at
# run time: the source / TAG LIST / SEARCH / playlist ... icons of the category icon table 0x08e61888 and the search
# magnifier 0x86) and the main title's note 0x4c / key 0x36 (MAIN_ICONS) - and every one of those images is
# pixel-identical to its MK2 counterpart (the MK2's icon table 0x095f27e8 entry for entry, verify_font): nothing is copied.
# Their Y is the MK2's already (image top bar + 2, ink rows bar + 4 / 5 .. 21 / 23 in the MK2's 30-row bar at 69). The one
# difference is X: the MK2's category icon node (0x095c3a7c: {1, 0, x 15, y 2, 0x93}) sits at x 15 in its list panel
# (screen 113, ink 116), the 700's at 12 (ink 113); the bar text starts at x 141 on both -> x 12 -> 15, the MK2's place.
BAR_ICON_X, BAR_ICON_X_STOCK = 15, 12
# OPTION B: the 30-row bars' image nodes are drawn 3 rows higher (screen y 73) and their images come back 3 rows taller from
# the image lookup (mb_lookup, the kinds LIST and PANEL below): list panel (record 5) node 67, the header bar (ids from the
# bar-image table's columns 0 / 1: 0x328, 0x3e1..0x3f2, all 688 x 27, read only by the list refresh 0x08dc04ac for that
# node; static 0x3eb), and the right-hand panel (record 2 at 429,76) node 31, its background 0x3c2 (360 x 243: the grey
# header in rows 0..26, the body below; its only user). The list background node 68 (0x34f..0x357, 688 x 243, a navy /
# dark-grey strip in its rows 0..26) stays where it is: node 67 covers its strip.
# A node above its panel's top is not drawn at all (a node at data ROM y -3 would not be drawn: the list bar would stay the
# background's 27-row strip and the whole right-hand panel would vanish), so the PANELS move instead: their root records' y0 76 -> 73 and their descriptors' height 243 -> 246 (the panel keeps
# its bottom, y 319), and every other node of theirs 3 rows down in the data ROM (static positions are panel-relative,
# so they keep their screen place; run-time positions are screen coordinates, e.g. FUN_08dc1426's 98 + x, untouched).
# Kept at their stock data ROM y (so 3 rows up on the screen): the two bar nodes (0) and the category icon (2).
# + the main panel (root record 4, 84 nodes): its bar node 5 (0x3eb in the data ROM; the main refresh sets
# its image from column 2 of the bar-image table: our MB ids) and its two title icons stay at their stock data ROM y.
BAR30_NODES = {0x08e38bd4: (0x3eb, 688, 27), 0x08e394e4: (0x3c2, 360, 243),
               0x08e3bb94: (0x3eb, 688, 27)}     # node initialiser -> stock (id, w, h)
BAR30_DY = -3
# panel -> (root record, descriptor, stock (x0, y0, x1, y1), stock (w, h), node count)
BAR30_PANELS = {5: (0x08e7a96c, 0x08e39480, (98, 76, 782, 319), (684, 243), 70),
                2: (0x08e7a930, 0x08e398d0, (429, 76, 782, 319), (353, 243), 33),
                4: (0x08e7a958, 0x08e3be4c, (98, 76, 782, 320), (684, 244), 84)}
BAR30_PANEL_NODES = {5: 0x08e38bd4, 2: 0x08e394e4, 4: 0x08e3bb94}   # each panel's bar node
# Run-time positions inside those panels are panel-relative too: the two cursor rows are placed from y tables (without
# the change both cursors would sit 3 rows high). They get + 3 as the static nodes:
# the list cursor (FUN_08dc11bc, node 0x41: y = table[row], + 1 for node 0x1e; literal 0x08dc1518) and the right-hand
# panel's cursor (FUN_08dc1570, node 0x1e = 0x3c1: y = table[row]; literal 0x08dc17d4). Each table is read through that
# one literal only (asserted). No other run-time y writer for either panel: the list panel object's 15 literals and the
# dialog panel object's 3 lead to these two (and to image / visibility / x setters); the list's scroll knob is its own layer.
BAR30_TABLES = {0x08e629b8: (0x08dc1518, [30, 60, 90, 120, 150, 180, 210]),
                0x08e6303e: (0x08dc17d4, [31, 61, 91, 121, 151, 181, 211])}   # data ROM -> (its literal, stock y)
BAR30_ROWS = [0, 1, 2, 2, 2, 2]                  # the first 6 output rows (source rows), then source rows 3.. in order: the
                                                 # top edge row(s) kept, the body near the top repeated (0x3c2's rounded
                                                 # corner lives in rows 0 / 1)
LIST_IDS = [0x328] + list(range(0x3e1, 0x3f3))   # the list header bar's ids (columns 0 / 1 of the bar-image table)
PANEL_ID = 0x3c2
# The right-hand panel (record 2) stays at y 73 on every screen, like every other bar: no hook sits behind the panel draws'
# origin getter literal 0x08d22d58 (the literal is stock, asserted below).
PD_LIT, PD_FN = 0x08d22d58, 0x08d28020           # the panel draws' origin getter literal (stock: FUN_08d28020)
MAIN_ICONS = [0x08e3bbc4, 0x08e3bbac]            # the main panel's two (0x36, 0x4c): stock y 2 in the panel, kept (screen 75)
BAR30_KEEP = set(BAR30_NODES) | set(BAR_ICONS) | set(MAIN_ICONS)
# MAIN TITLE BAR 30 rows, as the MK2's, at y 73..102 like the option B bars: the main
# panel (root record 4) is the third BAR30 panel above (record y0 73, every node but node 5 and the two icons 3 rows down in
# the data ROM). Its title in two text boxes at y 78, 24 px: node 2 (the title) and node 1 (the key); the main refresh sets
# their x at run time (0x08dc4b0c: FUN_08dc1426, x0 = 98 + x, 30 less with the icon off), never their y, so the boxes stay
# y 78 / h 24 and take the option B bar rule (clip y 73 h 30, the string 3 px up: anchor bar + 2, the 'd' ascender and the
# note icon's ink bar + 4, capitals bar + 5, the cell's last row bar + 28, one clear row - the MK2's place in its 30-row
# bar). The wrapper does not look at the screen.
MAIN_NODES = {2: 0x08e3bbdc, 1: 0x08e3bc08}      # node -> data ROM initialiser (static box at y 78, 24 px)
DATA_RAM = 0x0e709f28 - 0x08e36fcc               # .data: RAM address - data ROM initialiser
MAIN_SET = 0x08dc4b0c                            # the main refresh's two title-box calls (stock code, asserted: x only)
MAIN_SET_CODE = _Pin(86, '52ca5b8e1e15ceb6e635f3c8f17adb996d06f6a8a7073ecb503653dc12263976')   # .. 0x08dc4b62: mov #42 / #4 / #2 / #0, jsr; the x1 call; #0x23b / #3 / #1 / #1, jsr
# THE MARQUEE LAYER. A
# list text too long for its box (the cursor row's title / artist) scrolls: FUN_08dbe51a takes the node from the list panel
# object (*0x0e7357b8, literal 0x08dbec94) into the marquee table (0x0e735c30, 0x74 per entry, +0x14 the node), and
# FUN_08dbfd24 creates the entry's off-screen layer ONCE (FUN_08c2d510, 9 = RGB565, w x 30) at SCREEN (node x0 + 98,
# node y0 + 76): the list panel's stock origin as two immediates (0x08dbfec8 add #98,r0 / 0x08dbfed6 add #76,r0); FUN_08dc0118
# then draws the string into it at layer y 0 with no clip rectangle (pr 0x08dc02b2 / 0x08dc02e8, r6 0x11, surface
# 256 x 30, the static rows' boxes y 109.. / anchor = box y). The list panel is at y 73 and its nodes 3 rows down in the data
# ROM, so the layer's y immediate becomes 76 + BAR30_DY = 73: otherwise the layer would sit 3 rows below the static text of the
# same row (cursor row 226..255: static anchor 229, the layer at 232).
MQL_INSN, MQL_STOCK = 0x08dbfed6, 0x704c         # add #76,r0 (the layer's y = node y0 + 76)
MQL_X_INSN, MQL_X = 0x08dbfec8, 0x7062           # add #98,r0 (its x = node x0 + 98: the panel's x, unchanged)
MQL_NEW = 0x7000 | (76 + BAR30_DY) & 0xff        # add #73,r0
MQL_LIST_OBJ, MQL_OBJ_LIT, MQL_TAB, MQL_TAB_LITS = 0x0e7357b8, 0x08dbec94, 0x0e735c30, \
    [0x08dbec88, 0x08dbeee4, 0x08dc0064, 0x08dc03b4, 0x08dc06d8, 0x08dc0f18, 0x08dc1240]
# The bar itself: main panel node 5 (an image node, 688 x 27 at the panel's 0,0) gets its image from the main refresh
# (0x08dc4adc: SetImage(main panel, 5, table[colour % 10][2]) through the literal 0x08dc4d10 = 0x0e734d64), the bar-image
# table at 0x0e734d60 (data ROM 0x08e61e04): 10 rows (MY SETTINGS > BACKGROUND COLOR: DEFAULT,
# pink, red, orange, yellow, green, aqua, blue, purple, dark grey)
# x {list header bar, info header bar, main title bar, 3 others}, 12 bytes per row. Column 2 (0x328, 0x329..0x331) is read
# by that refresh only (the table's only literals: 0x0e734d60 / 62 at 0x08dc070c / 10, 0x0e734d66 / 68 / 6a at
# 0x08dbf86c / 74 / 78). It names our ids MB_ID0 + row; the lookup builds the 30-row bar of that row in MB_SLOT.
MB_TAB, MB_COL, MB_NROW, MB_LIT, MB_LOAD = 0x08e61e04, 2, 10, 0x08dc4d10, 0x08dc4adc
MB_TAB_RAM = 0x0e734d60
MB_ID0 = 0x980                                   # ids 0x980..0x989 (free: 8 hot cues / Beat Jump 1019..0x499, Shortcut
                                                 # 0x800.., needle 0x900..0x90c, Filter screens 0xa00.., Key Shift after it)
MB_W, MB_H, MB_H0 = 688, 30, 27
MB_ROWS = BAR30_ROWS + list(range(3, 27))       # the option B rows: 0, 1, 2, 2, 2, 2, 3..26 (grown upward)
MB_SPLIT = 400                                   # the list bar (column 0) = the main bar left of x 400, the info bar (column
                                                 # 1) right of it (they darken rows 25 / 26 at x 400..683 / 10..295 only)
ACC, ACC_LIT = 0x08b29708, 0x08b29710            # image accessor; stage 1's head: mov.l @(1,pc),r0 / jmp @r0 / nop / nop
ACC_HEAD = [0xd001, 0x402b, 0x0009, 0x0009]
IMGDIR = 0x08100000
GETTER, GETTER_LIT = 0x08c2f68c, 0x08c2f92c      # pixel-writer getter (r5 log2 bits, r6 surface format); its install literal
WRITER16, WRITER16_LIT = 0x08c2f5c2, 0x08c2f8fc  # the getter's 16-bit writer (formats 3 / 9): level r4, dst r5, colour @r15
SURF16 = 9                                       # the GUI's surfaces
# Anti-aliased edges (levels 1 / 2) the MK2's way (its writer FUN_0935ce66): fixed colours from its gradient table, 24 rows
# x {on a dark background: steps 0..3, on a light one: 4..7}; rows 0..11 = the 12 text colours, 12..23 = rows for other
# backgrounds (see the halo rows below) (MK2 RAM 0x13ba3094, its writer's literal 0x0935cf98;
# e.g. white on dark 848684 / c6c7c6 / ffffff, black on light b5b6bd / 5a595a / 000000). The MK2 text object names the
# row and the half; here the row is the one whose full colour (step 3 / 7) is the text colour, the half the one of the
# background under the pixel (tried first, then the other). A colour the table lacks, or a translucent one, blends with
# the coverage fitted to the MK2's list tones (x/256): black text on (246,242,246) / (238,234,238) -> MK2
# (180,182,189) / (90,89,90); white text on the dark rows -> MK2 (131,133,131) / (197,198,197).
MK2_GRAD, MK2_GRAD_LIT, GRAD_ROWS, BASE_ROWS = 0x13ba3094, 0x0935cf98, 24, 12
COVER_DARK, COVER_LIGHT = (66, 161), (117, 191)

# ------------------------------------------------------------------------------------------------ MK2 addresses
DM = 0x13bc6bc8 - 0x095f0a40                     # MK2 .data: RAM - ROM initialiser
MK2_GLYPH, MK2_METRICS = 0x09355d4a, 0x09355b9e
MK2_FONT_TAB = 0x095f0a40
MK2_FONT0 = (0x0961232c, 0x1378e, 3)
# The browse labels' brackets: rekordbox and the 700's own menu labels mark them U+FFFA / U+FFFB ("\ufffaARTIST\ufffb"),
# and the engine hands them to the font as KS X 1001 codes a1bc / a1bd (charset 0xf), or as 0xfffa / 0xfffb. The MK2
# draws 【 】 from its Korean font 3 (KS X 1001 a1bc / a1bd: index row * 94 + col - 0x3bbf = 27 / 28, 0x8a bytes each,
# 22 x 23 px, 6 bytes per row; its handler FUN_09355d4a case 0xf), stored
# with a blank top row as the MK2's engine draws its 23-row CJK glyphs one row lower.
BRK_KS = 0xa1bc
# The rating stars of the TRACK FILTER screen (the Filter project's BPM KEY page draws them as the text ☆ / ★, which the 700
# hands to the font as KS X 1001 a1d9 / a1da): the MK2 draws them from the same font 3, anti-aliased; the
# 700's own KS glyphs are 1-bit.  Served like the brackets: glyphs 2 / 3 of the appended set.
STAR_KS = 0xa1d9
# In the English UI the 700 hands them to the font as JIS X 0208 2179 / 217a (☆ / ★, charset 0xd), which the MK2 serves from its JIS font 2 (glyphs 88 / 89: byte for byte its Korean font 3's stars, so the
# one copy serves both).
STAR_JIS = 0x2179
MK2_FONT3_ENTRY = MK2_FONT_TAB + 12 * 3                      # {data, size, format} of the MK2's font 3 (Korean)
BRK_W, BRK_H, BRK_ROW = 22, 24, 6                            # served: width, height (blank top row + 23), row bytes
MK2_TABPTR = 0x13ba2f60                          # 5 pointers: the {width, offset} tables of charsets 4..8
MK2_TABS = 0x13ba0560                            # the 5 tables, 0x800 bytes each (256 x {width, offset})
MK2_GLYPH_LITS = {0x0935608c: 0x13ba2f60, 0x09356088: 0x13ba2f64, 0x09356084: 0x13ba2f68, 0x09356080: 0x13ba2f6c,
                  0x0935607c: 0x13ba2f70, 0x09355db0: 0x0b5f10d0}
MK2_DESC = 0x095f0a88
CELL, AA = 0x1b, 1                               # the MK2's descriptor values for its Latin sets

src = open(sys.argv[1], 'rb').read()
mk2 = open(sys.argv[3], 'rb').read()
img = bytearray(src)
assert len(img) >= IMG_END - B


def u16(a): return struct.unpack_from('<H', img, a - B)[0]
def u32(a): return struct.unpack_from('<I', img, a - B)[0]
def put32(a, v): struct.pack_into('<I', img, a - B, v & 0xffffffff)
def put_bytes(a, b): img[a - B:a - B + len(b)] = b
def m32(a): return struct.unpack_from('<I', mk2, a - B)[0]
def mbytes(a, n): return mk2[a - B:a - B + n]


# ------------------------------------------------------------------------------------------------ checks (700)
rec = [u32(FMT3_REC + 4 * i) for i in range(7)]
assert rec == [3, 0x08c281e6, 0x08c28268, 0x08c28286, FMT3_METRICS, FMT3_GLYPH, 0x08c287dc], "format-3 record " + str([hex(x) for x in rec])
for lit in (0x08c282ec, 0x08c2848c, 0x08c28784):
    assert u32(lit) == SLOTS, "slot table literal"
assert u32(MEMCPY_LIT) == MEMCPY
fonts = [struct.unpack_from('<III', img, FONT_TAB - B + 12 * i) for i in range(NFONTS)]
assert all(f[2] == 3 for f in fonts) and fonts[SLOT] == FONT9_STOCK, "font data table"
assert fonts[8][0] + fonts[8][1] == FONT9_STOCK[0], "font 9 continues font 8 (its data stays where it is)"
desc = [bytes(img[DESC - B + 16 * s:DESC - B + 16 * s + 16]) for s in range(NSETS)]
handles = {struct.unpack_from('<I', d, 12)[0] for d in desc}
assert SLOT not in handles, "a language set already uses font 9"
LATIN = [s for s, d in enumerate(desc) if d[5] in (4, 6)]
assert all(desc[s][:2] == b'\x18\x18' and desc[s][6] == 0 for s in LATIN), "stock Latin descriptors"
assert LATIN == [0, 2, 3, 4, 5, 6, 7, 8, 12, 13, 14, 15, 16, 17], LATIN
assert u32(GETTER_LIT) == GETTER and u32(WRITER16_LIT) == WRITER16, "pixel-writer getter"
assert [a for a in range(B, B + len(img) - 3, 4) if u32(a) == DRAW] == DRAW_LITS, "draw-string references"
assert img[GETTER - B:GETTER - B + 24] == _Pin(24, '8bed97c6f751e45c4e76aacb236f4a81f918b3ad1cba1fa422b5f4c4360232a2'), "getter code"
assert img[WRITER16 - B:WRITER16 - B + 16] == _Pin(16, '37f277450c9d8c762a9b3e7cd9058a3405b75ab664443f2ddef64016a882f4ca'), "16-bit writer code"

# ------------------------------------------------------------------------------------------------ checks (MK2)
assert struct.unpack_from('<III', mk2, MK2_FONT_TAB - B) == MK2_FONT0, "MK2 font 0"
for lit, v in MK2_GLYPH_LITS.items():
    assert m32(lit) == v, f"MK2 glyph handler literal {lit:#x}"
for k in range(5):
    assert m32(MK2_TABPTR - DM + 4 * k) == MK2_TABS + 0x800 * k, "MK2 table pointer"
for s in (0, 2, 6, 12):
    md = mbytes(MK2_DESC + 16 * s, 16)
    assert md[:2] == bytes([CELL, CELL]) and md[6] == AA and md[5] == desc[s][5], f"MK2 descriptor of set {s}"
tabs = mbytes(MK2_TABS - DM, 0x2800)
font = mbytes(MK2_FONT0[0], MK2_FONT0[1])
ents = [struct.unpack_from('<II', tabs, 8 * i) for i in range(5 * 256)]
assert all(o + 0xc4 <= len(font) + 0x60 for _, o in ents) and all(4 <= w <= 28 for w, _ in ents), "MK2 tables"
f3 = struct.unpack_from('<III', mk2, MK2_FONT3_ENTRY - B)
assert f3[2] == 3 and f3[1] >= 58 * 0x8a, "MK2 font 3 entry"
BRK_IDX = [(c >> 8) * 94 + (c & 0xff) - 0x3bbf for c in (BRK_KS, BRK_KS + 1, STAR_KS, STAR_KS + 1)]
assert BRK_IDX == [27, 28, 56, 57], BRK_IDX
BRK = b''.join(bytes(BRK_ROW) + mbytes(f3[0] + k * 0x8a, 0x8a) for k in BRK_IDX)   # 【 】 ☆ ★ (KS)
f2 = struct.unpack_from('<III', mk2, MK2_FONT_TAB + 12 * 2 - B)                 # the MK2's JIS font 2
JIS_IDX = [((c >> 8) - 0x21) * 94 + (c & 0xff) - 0x21 for c in (STAR_JIS, STAR_JIS + 1)]
assert f2[2] == 3 and JIS_IDX == [88, 89] and f2[1] >= 90 * 0x8a, "MK2 font 2 entry"
assert all(mbytes(f2[0] + j * 0x8a, 0x8a) == mbytes(f3[0] + k * 0x8a, 0x8a) for j, k in zip(JIS_IDX, BRK_IDX[2:])), \
    "the MK2's JIS font 2 stars = its Korean font 3 stars (served from the one copy)"
assert len(BRK) == 4 * BRK_ROW * BRK_H and all(BRK[k * 0x90:k * 0x90 + 6] == bytes(6) for k in range(4))
assert all(any(BRK[k * 0x90 + 6:(k + 1) * 0x90]) for k in range(4)), "four glyphs present"
assert any(BRK[6:0x90]) and any(BRK[0x96:]), "MK2 【 】 glyphs present"
# 1-bit -> 2-bit nibble expansion (bit abcd -> aabbccdd, leftmost pixel in the top bits)
EXP = bytes(sum(3 << (2 * (3 - k)) for k in range(4) if n >> (3 - k) & 1) for n in range(16))
COVER = bytes((0,) + COVER_DARK + (255,) + (0,) + COVER_LIGHT + (255,))
assert m32(MK2_GRAD_LIT) == MK2_GRAD, "MK2 gradient table literal"
grad = mbytes(MK2_GRAD - DM, GRAD_ROWS * 32)
GRAD = [struct.unpack_from('<8I', grad, 32 * r) for r in range(GRAD_ROWS)]
assert GRAD[0] == (0, 0x848684, 0xc6c7c6, 0xffffff, 0, 0xb5b6bd, 0x5a595a, 0) and all(g[0] == g[4] == 0 for g in GRAD), \
    "MK2 gradient table rows"
assert GRAD[12] == (0, 0x848684, 0xc6c7c6, 0xffffff, 0, 0x7b868c, 0x52595a, 0x080c08), "MK2 gradient row 12 (title bars)"

# ------------------------------------------------------------------------------------------------ area
AREA = (B + len(img) + 0xfff) & ~0xfff
SIZE = (0x600 + len(tabs) + len(font) + 0x60 + 0x20 + GRAD_ROWS * 32 + len(BRK) + 0x60 + 0x450 + 0xfff) & ~0xfff   # (+ TINT, + the bars' block 0x450)
AREA_END = AREA + SIZE
# (OPTION B) the bars' block (0x450) fits inside the same pages: the area (and with it the image and
# every later stage's place, e.g. the Combined build's Key Shift limit) must not grow
assert SIZE == 0x17000, f"font area {SIZE:#x}: grew (was 0x17000)"

if len(img) < AREA_END - B:
    img += b'\xff' * (AREA_END - B - len(img))
assert set(img[AREA - B:AREA_END - B]) == {0xff}, "stage 7 area not free"
cur = AREA


def alloc(n, align=4):
    global cur
    cur = (cur + align - 1) & ~(align - 1)
    a = cur
    cur += n
    assert cur <= AREA_END, hex(cur)
    return a


CODE = alloc(0x600)
TABS = alloc(len(tabs)); put_bytes(TABS, tabs)
EXPT = alloc(16); put_bytes(EXPT, EXP)
COVT = alloc(8); put_bytes(COVT, COVER)
GRADT = alloc(len(grad)); put_bytes(GRADT, grad)
BRKT = alloc(len(BRK)); put_bytes(BRKT, BRK)
FONT = alloc(len(font) + 0x60); put_bytes(FONT, font + b'\0' * 0x60)    # tail pad: the last glyphs are copied 0xc4 bytes long

# grey rows: the two halves' full colours differ but are near-identical (the MK2 picks the half by the background)
REMAP = []
for g_ in GRAD[:BASE_ROWS]:
    if g_[3] != g_[7] and max(abs((g_[3] >> sh & 255) - (g_[7] >> sh & 255)) for sh in (0, 8, 16)) <= 0x30:
        REMAP += [g_[3], g_[7]]
assert REMAP == [0x808080, 0x9c9a9c], [hex(x) for x in REMAP]
REMAP_SW = ''.join(f"    mov.l AW_rm{i},r1\n    cmp/eq r1,r6\n    bt aw_swap\n" for i in range(len(REMAP)))
REMAP_LITS = ''.join(f"AW_rm{i}:\n    .long {c:#x}\n" for i, c in enumerate(REMAP))
# Halo rows. The MK2's text object names its row; its menu title bars (MY SETTINGS, mid grey (148,145,148)) use row 12's
# light half (edges 7b868c / 52595a, core 080c08), where the 700 draws plain black: row 0's light half, made for white rows,
# whose faint edge b5b6bd is LIGHTER than the bar -> a light halo round the title. Likewise a disabled
# value on the UTILITY cursor row's blue-grey cell (148,161,172) (PLAY MODE "CONTINUE" with a track loaded): the 700's grey
# 808080 took row 1's light half (9c9a9c, edges c6c7ce / adaeb5, lighter than the cell); the MK2 draws it with row 23
# (core 7b797b, edges 8c969c / 7b827b). Rows 12..23 (the MK2's own rows for such backgrounds) are offered where the half
# found (after the grey swap) has its faint step (level 1) on the wrong side of the background (not between it and the
# half's full colour) and an extended half (full colour within 0x10 of the 700's text colour, neutral greys, steps not
# all zero) has it on the right side; then all three levels come from it. Luma here = 2R + 5G + B (8 x luma), as the
# background's.
lum = lambda c: 2 * (c >> 16 & 255) + 5 * (c >> 8 & 255) + (c & 255)
chans = lambda c: [c >> s_ & 255 for s_ in (16, 8, 0)]
FALLBACK = []   # (text key, base half's full-colour entry, its faint luma, ext entry, its faint luma, base dark, ext dark)
BASES = [(g_[h], k, h) for k, g_ in enumerate(GRAD[:BASE_ROWS]) for h in (3, 7)]
BASES += [(g_[h ^ 4], k, h) for k, g_ in enumerate(GRAD[:BASE_ROWS]) for h in (3, 7) if g_[h ^ 4] in REMAP]   # the grey swap
for key, k, h in BASES:
    g_ = GRAD[k]
    lt, lf = lum(g_[h]), lum(g_[h - 2])
    for k2 in range(BASE_ROWS, GRAD_ROWS):
        e = GRAD[k2]
        for h2 in (3, 7):
            if not any(e[j] for j in range(h2 - 2, h2 + 1)) or max(abs(a_ - b_) for a_, b_ in zip(chans(e[h2]), chans(key))) > 0x10 \
                    or any(max(chans(e[j])) - min(chans(e[j])) > 0x18 for j in range(h2 - 2, h2 + 1)):
                continue
            ltc, lc = lum(e[h2]), lum(e[h2 - 2])
            # same direction (edges lighter / darker than the text) and ok where the base half halos
            if (lf >= lt) == (lc >= ltc) and ((lf >= lt and lc < lf) or (lf < lt and lc > lf)):
                cand = (key, GRADT + 32 * k + 4 * h, lf, GRADT + 32 * k2 + 4 * h2, lc, lf >= lt, lc >= ltc)
                if not any(f[:2] == cand[:2] and GRAD[(f[3] - GRADT) // 32][(f[3] - GRADT) % 32 // 4 - 2:(f[3] - GRADT) % 32 // 4 + 1]
                           == e[h2 - 2:h2 + 1] for f in FALLBACK):
                    FALLBACK.append(cand)
assert [(f[0], (f[1] - GRADT) // 32, (f[1] - GRADT) % 32 // 4, (f[3] - GRADT) // 32) for f in FALLBACK] == \
    [(0, 0, 7, 12), (0x808080, 1, 7, 23)], [(hex(f[0]), (f[1] - GRADT) // 32, (f[3] - GRADT) // 32) for f in FALLBACK]
# The 700's playing green (009500 on screen, kept from its skin) is not a table colour, so its edges
# would be blends (52b252 / acd2ac on the cursor row, 009500 core). The MK2 draws its playing green with row 2's light half there:
# core 008200, edges adcbad / 429e42 (MK2 capture: 008100 / 419d41 / accaac on its cursor row). On a light background the
# writer takes the green as row 2's light full colour, all three levels (level 3 through the table too, as the grey's); on a
# dark one it stays the blend with the stock core: no MK2 capture shows its playing green on a dark row.
# The GUI passes the green as {00, 94, 00, ff} (= 0xff009400, opaque, so aw_opaque; 009500 is only how the RGB565 pixel
# 04a0 reads back), so the match is by the colour's RGB565 value (ALIAS_MASK: the bits the 16-bit surface keeps): aw_opaque turns any
# opaque colour of that pixel value (R 00..07, G 94..97, B 00..07: all draw as 04a0) into the alias's own
# word before the level split, so levels 1 / 2 (aw_key) and level 3 (the table, L3_KEYS) see one word. A translucent word
# (A < ff) never reaches it (blend / stock; none is seen for list text).
ALIAS_MASK = 0xf8fcf8                            # R5 G6 B5 of an R << 16 | G << 8 | B colour
ALIAS = [(0x009400, 2, 7)]                       # (the 700's colour as the GUI passes it, the MK2's row, its half: 7 = light)
assert all(c_ & ALIAS_MASK == c_ for c_, k, h in ALIAS), "alias words are their own RGB565 class's base"
assert all(0x009500 & ALIAS_MASK == c_ for c_, k, h in ALIAS[:1]), "the green the captures read back is in the class"
assert all(GRAD[k][h] == 0x008200 and GRAD[k][h - 2:h] == (0xadcbad, 0x429e42) for c_, k, h in ALIAS), "MK2 row 2 light"
assert all(c_ != g_[h_] & ALIAS_MASK for c_, k, h in ALIAS for g_ in GRAD for h_ in range(8)), \
    "no table colour is in an aliased colour's RGB565 class (the table search never finds the alias's own word)"
L3_KEYS = REMAP + [f[0] for f in FALLBACK if f[0] not in REMAP] + [c_ for c_, k, h in ALIAS]
assert all(c_ not in [f[0] for f in FALLBACK] + REMAP + [0x808080] for c_, k, h in ALIAS), "aliases are no halo / grey keys"
ALIAS_CANON = ''.join(f"    mov.l AW_am,r1              ; an opaque colour of an aliased colour's RGB565 value:\n"
                      f"    and r6,r1                   ; the alias's own word (one word for the table and level 3)\n"
                      f"    mov.l AW_al{i},r3\n    cmp/eq r3,r1\n    bf aw_nc{i}\n    mov r3,r6\naw_nc{i}:\n"
                      for i, (c_, k, h) in enumerate(ALIAS))
ALIAS_ASM = ''.join(f"    mov #{h},r1\n    cmp/eq r1,r7\n    bf aw_na{i}\n    mov.l AW_al{i},r1\n    cmp/eq r1,r6\n"
                    f"    bf aw_na{i}\n    mov.l AW_at{i},r6\naw_na{i}:\n" for i, (c_, k, h) in enumerate(ALIAS))
ALIAS_LITS = ''.join(f"AW_al{i}:\n    .long {c_:#x}\nAW_at{i}:\n    .long {GRAD[k][h]:#x}\n" for i, (c_, k, h) in enumerate(ALIAS))
ALIAS_LITS += f"AW_am:\n    .long {ALIAS_MASK:#x}\n" if ALIAS else ''
# A scrolling (marquee) string is drawn into an off-screen buffer filled with the colour key
# F81F, then laid over the screen with the key transparent. Taking the key as the background would be wrong: its luma (744)
# picks the DARK half, so grey on the white cursor row would get row 1's dark rims (404040 / 606060), and an untabled colour
# (the green 009500) would blend into magenta (bd24bd / 5a5d5a), both kept by the transparent blit. Only the browse cursor
# row scrolls (the 700's (238,234,238), ef5d), so a key destination counts as that row: the half, the halo test and the blend use it,
# and the result equals the same text standing still on the cursor row.
MQ_KEY, MQ_ROW = 0xf81f, 0xef5d
REMAP_L3 = ''.join(f"    mov.l AW_l3{i},r1\n    cmp/eq r1,r6\n    bt aw_key\n" for i in range(len(L3_KEYS)))
REMAP_LITS += ''.join(f"AW_l3{i}:\n    .long {c:#x}\n" for i, c in enumerate(L3_KEYS))
HALO = ''
for i, (key, base, lf, ext, lc, dark, cdark) in enumerate(FALLBACK):
    nx = 'aw_lvl' if i == len(FALLBACK) - 1 else f'aw_hn{i + 1}'
    ok = lambda d: 'cmp/hs r1,r9' if d else 'cmp/hs r9,r1'   # T: the faint step lies between the text and the background
    HALO += (f"aw_hn{i}:\n    mov.l AW_hk{i},r1\n    cmp/eq r1,r6\n    bf {nx}\n    mov.l AW_hb{i},r1\n    cmp/eq r1,r3\n"
             f"    bf {nx}\n    mov.w AW_hf{i},r1\n    {ok(dark)}\n    bt {nx}\n    mov.w AW_hc{i},r1\n    {ok(cdark)}\n    bf {nx}\n"
             f"    mov.l AW_he{i},r3\n    bra {nx}\n    nop\n")
    REMAP_LITS += f"AW_hk{i}:\n    .long {key:#x}\nAW_hb{i}:\n    .long {base:#x}\nAW_he{i}:\n    .long {ext:#x}\n"
HALO_W = ''.join(f"AW_hf{i}:\n    .word {f[2]}\nAW_hc{i}:\n    .word {f[4]}\n" for i, f in enumerate(FALLBACK))
# Tinted rows: the MK2's rows 13..20 are its grey (808080) on its eight coloured header bars (step 1 = the bar
# and the grey half and half; row 21 is grey on its DEFAULT navy bar (the 700's default bar too, below); its
# dark list rows take row 1). The
# 700 greys the track title on the yellow bar when the MENU list opens over the playback screen (the MK2 keeps it white);
# with row 1's dark half it would have black rims. Picked by the background: each row owns a box of colours round the bar
# colour its step 1 predicts (2 x step 1 - grey, +-0x30 a channel, neighbouring boxes split halfway on the channel that
# tells them apart); the table holds R lo, R hi, G lo, G hi, B lo, B hi, row, 0 per row and ends with 8 x -1.
TINT_ROWS = list(range(13, 21))


def tint_boxes(GRAD):
    ref = {k: tuple(min(255, max(0, 2 * c_ - 0x80)) for c_ in chans(GRAD[k][1])) for k in TINT_ROWS}
    box = {k: [[max(0, v - 0x30), min(255, v + 0x30)] for v in ref[k]] for k in TINT_ROWS}
    meet = lambda a_, b_: all(box[a_][c_][0] <= box[b_][c_][1] and box[b_][c_][0] <= box[a_][c_][1] for c_ in range(3))
    for a_ in TINT_ROWS:
        for b_ in TINT_ROWS:
            if a_ < b_ and meet(a_, b_):
                c_ = max(range(3), key=lambda i_: abs(ref[a_][i_] - ref[b_][i_]))
                lo, hi = sorted((a_, b_), key=lambda k: ref[k][c_])
                mid = (ref[lo][c_] + ref[hi][c_]) // 2
                box[lo][c_][1] = min(box[lo][c_][1], mid)
                box[hi][c_][0] = max(box[hi][c_][0], mid + 1)
    assert not any(a_ < b_ and meet(a_, b_) for a_ in TINT_ROWS for b_ in TINT_ROWS), "tinted rows' boxes apart"
    return [(k, box[k]) for k in TINT_ROWS]


TINT_BOX = tint_boxes(GRAD)


def bar_colours(app, d, iid, rows=None):
    """an RGB565 image's colours as the writer reads them (R5 << 3, G6 << 2, B5 << 3), the key left out; rows: only those"""
    r_ = d + iid * 44
    w_, h_ = struct.unpack_from('<HH', app, r_ + 4 - B)
    assert app[r_ + 24 - B] == 2, f"image {iid:#x} not RGB565"
    off = d + struct.unpack_from('<I', app, r_ + 32 - B)[0] - B
    px = struct.unpack_from(f'<{w_ * h_}H', app, off)
    return {((v >> 11) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for y in (rows if rows is not None else range(h_))
            for v in px[y * w_:(y + 1) * w_]} - {(248, 0, 248)}


# The 700's DEFAULT title bar is a navy gradient (image 0x328, 688 x 27, and the same strip at the top
# of its list backgrounds 0x34f..0x357): (8,28,56)..(24,56,104). Its lower half falls in the blue row 19's box and the aqua
# row 18's (both reach down to B 74 / 76, R up to 34 / 48), so a greyed title there would get tinted rims (29407b / 52617b
# on top, 396d7b / 5a717b below); the MK2 names the tinted rows by the bar the user chose and uses row 21 (grey on its default
# navy, 383b3d / 4f575c / 808080: rims 393839 / 4a555a in RGB565) on its DEFAULT bar. Every box one of those colours falls in is narrowed, on the fewest channels (R, G,
# B in that order), to the hull of that row's own bars (the 700's coloured bars 0x329..0x331 / 0x3e1..0x3f2 and the MK2's
# 0x62d..0x635): blue row 19 on G (16..32), aqua row 18 on R (R <= 8); then a ninth entry, LAST in
# the table, sends the hull of the default bar's navy colours to row 21 (the table is read first match first, so the
# eight bar rows keep every colour they had). The strip's neutral greys (the list backgrounds' dark edges, (24,28,24) ..
# (48,48,48)) stay without a row (row 1, as the MK2's dark list rows). Every colour of the 700's and the MK2's coloured
# bars keeps its row (asserted below), so the nine BACKGROUND COLOR bars draw as the MK2's.
IMGDIR_700, IMGDIR_MK2 = 0x08100000, 0x08120000
BAR700_ROW = {0: 18, 1: 19, 2: None, 3: 17, 4: 15, 5: 13, 6: 20, 7: 14, 8: 16}   # aqua, blue, grey, green, orange, magenta,
BAR700_SETS = (0x329, 0x3e1, 0x3ea)                                                 # purple, red, yellow (3 sets of 9)
DEFAULT_BAR = bar_colours(img, IMGDIR_700, 0x328)
for iid in range(0x34f, 0x358):
    DEFAULT_BAR |= bar_colours(img, IMGDIR_700, iid, range(27))      # the list backgrounds' title strip (rows 0..26)
assert len(DEFAULT_BAR) >= 17 and (16, 44, 80) in DEFAULT_BAR and (24, 56, 104) in DEFAULT_BAR, "the 700's default bar"
BARS700 = {k: set().union(*(bar_colours(img, IMGDIR_700, s0 + j) for s0 in BAR700_SETS)) for j, k in BAR700_ROW.items() if k}


def tint_row_in(boxes, rgb):
    hits = [k for k, bx in boxes if all(bx[c_][0] <= rgb[c_] <= bx[c_][1] for c_ in range(3))]
    assert len(hits) <= 1, (rgb, hits)
    return hits[0] if hits else None


BAR_COLOURS = {c_ for v in BARS700.values() for c_ in v}
BAR_COLOURS |= {c_ for iid in range(0x62d, 0x636) for c_ in bar_colours(mk2, IMGDIR_MK2, iid)}
ROW_BEFORE = {c_: tint_row_in(TINT_BOX, c_) for c_ in BAR_COLOURS}
NARROWED = {}
for k, bx in TINT_BOX:
    hit = [c_ for c_ in DEFAULT_BAR if all(bx[i_][0] <= c_[i_] <= bx[i_][1] for i_ in range(3))]
    if not hit:
        continue
    own = BARS700.get(k, set()) | {c_ for iid, k2 in ((0x62d, 18), (0x62e, 19), (0x630, 17), (0x631, 15), (0x632, 13),
                                                      (0x633, 20), (0x634, 14), (0x635, 16)) if k2 == k
                                    for c_ in bar_colours(mk2, IMGDIR_MK2, iid)}
    hull = [(min(c_[i_] for c_ in own), max(c_[i_] for c_ in own)) for i_ in range(3)]
    for chs in ((0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)):
        nb = [[max(bx[i_][0], hull[i_][0]), min(bx[i_][1], hull[i_][1])] if i_ in chs else list(bx[i_]) for i_ in range(3)]
        if not any(all(nb[i_][0] <= c_[i_] <= nb[i_][1] for i_ in range(3)) for c_ in DEFAULT_BAR):
            break
    else:
        raise AssertionError(f"tinted row {k}: the default bar cannot be kept out")
    bx[:] = nb
    NARROWED[k] = chs
assert NARROWED == {18: (0,), 19: (1,)}, NARROWED
assert all(tint_row_in(TINT_BOX, c_) is None for c_ in DEFAULT_BAR), "the 700's default (navy) bar: none of the bar rows"
assert all(tint_row_in(TINT_BOX, c_) == ROW_BEFORE[c_] for c_ in BAR_COLOURS), "the coloured bars keep their rows"
MISS = sorted((k, c_, ROW_BEFORE[c_]) for k, v in BARS700.items() for c_ in v if ROW_BEFORE[c_] != k)
assert MISS == [(13, (104, 24, 104), 20), (13, (104, 28, 104), 20)], MISS   # (the magenta bars' two
# darkest edge colours sit in the purple row's box; every other colour of the 700's nine coloured bars lands on its own row)
# the default bar -> row 21: its navy colours (a channel spread over 0x18; the rest are the strip's neutral greys)
DEF_ROW = 21
NAVY = {c_ for c_ in DEFAULT_BAR if max(c_) - min(c_) > 0x18}
NEUTRAL_STRIP = DEFAULT_BAR - NAVY
assert len(NAVY) == 20 and len(NEUTRAL_STRIP) == 13 and all(max(c_) - min(c_) <= 0x10 for c_ in NEUTRAL_STRIP), (len(NAVY), sorted(NEUTRAL_STRIP))
DEF_BOX = [[min(c_[i_] for c_ in NAVY), max(c_[i_] for c_ in NAVY)] for i_ in range(3)]
assert DEF_BOX == [[8, 24], [28, 56], [56, 104]], DEF_BOX
assert GRAD[DEF_ROW][1:4] == (0x383b3d, 0x4f575c, 0x808080) and GRAD[DEF_ROW][4:] == (0, 0, 0, 0), "MK2 row 21: grey on navy"
TINT_ALL = TINT_BOX + [(DEF_ROW, DEF_BOX)]                           # first match first: row 21 last


def tint_first(boxes, rgb):
    return next((k for k, bx in boxes if all(bx[c_][0] <= rgb[c_] <= bx[c_][1] for c_ in range(3))), None)


assert all(tint_first(TINT_ALL, c_) == DEF_ROW for c_ in NAVY), "the 700's default navy bar -> row 21 (the MK2's)"
assert all(tint_first(TINT_ALL, c_) is None for c_ in NEUTRAL_STRIP), "the strip's neutral greys: no row (row 1)"
assert all(tint_first(TINT_ALL, c_) == ROW_BEFORE[c_] for c_ in BAR_COLOURS), "the coloured bars keep their rows (first match)"
TINT = b''.join(bytes([bx[0][0], bx[0][1], bx[1][0], bx[1][1], bx[2][0], bx[2][1], k, 0]) for k, bx in TINT_ALL) + b'\xff' * 8
assert len(TINT) == 80 and all(bx[0][0] < 128 for k, bx in TINT_ALL), "R lo below 128: the -1 end is told by its sign"
assert len(TINT_ROWS) == 8 and all(GRAD[k][3] == 0x808080 and GRAD[k][7] == 0 for k in TINT_ROWS + [DEF_ROW]), \
    "MK2 rows 13..21: grey, dark half only"


def tint_row(rgb):
    return tint_first(TINT_ALL, rgb)


def mk2_bar_colours(iid):
    """the MK2's header bars (images 0x62d..0x635, 768 x 30): their colours, as RGB565 shows them"""
    r_ = 0x08120000 + iid * 44
    w_, h_ = struct.unpack_from('<HH', mk2, r_ + 4 - B)
    off = 0x08120000 + struct.unpack_from('<I', mk2, r_ + 32 - B)[0] - B
    return {((v >> 11) << 3, (v >> 5 & 63) << 2, (v & 31) << 3) for v in struct.unpack_from(f'<{w_ * h_}H', mk2, off)}


BAR_ROW = {0x62d: 18, 0x62e: 19, 0x62f: None, 0x630: 17, 0x631: 15, 0x632: 13, 0x633: 20, 0x634: 14, 0x635: 16}
assert {iid: {tint_row(c_) for c_ in mk2_bar_colours(iid)} - {None} for iid in BAR_ROW} == \
    {iid: ({k} if k else set()) for iid, k in BAR_ROW.items()}, "the MK2's bars -> their tinted rows (the grey bar: none)"
assert all(tint_row(c_) is None for c_ in ((0, 0, 0), (48, 48, 48), (24, 28, 24), (248, 252, 248), (148, 145, 148), (148, 161, 172))), \
    "neutral backgrounds: no tinted row"
assert tint_row((148, 128, 16)) == 16 and tint_row((123, 112, 8)) == 16, "the 700's yellow bar -> row 16"
assert tint_row((16, 48, 96)) == DEF_ROW, "the MK2's default bar (0x52c, 103062): row 21"
TINTT = alloc(len(TINT)); put_bytes(TINTT, TINT)
TINT_ASM = "aw_tint:                        ; (the check itself sits behind the blend: the short branches round here)\n    bra aw_tintf\n    nop\n"
TINT_FAR = """aw_tintf:                       ; grey (808080) on a dark background: on one of the MK2's coloured header bars (TINT:
    mov.l AW_grey,r1            ; a box of colours R lo, R hi, G lo, G hi, B lo, B hi, then the row, a bar; -1 at the end)
    cmp/eq r1,r6                ; its own row 13..20 for that bar = the MK2's tinted edges (row 21 = the default navy bar)
    bf aw_hn0
    mov.w AW_mid,r1             ; (a light background: the halo rows' business, r9 = its luma)
    cmp/hs r1,r9
    bt aw_hn0
    mov.l r3,@-r15              ; (the base row's entry, back when no bar matches)
    mov.w @r5,r1                ; the background's R, G, B (8 bits each) from RGB565
    extu.w r1,r1
    mov r1,r2
    shlr8 r2
    shlr2 r2
    shlr r2
    shll2 r2
    shll r2
    mov r1,r4
    shlr2 r4
    shlr2 r4
    shlr r4
    mov #63,r7
    and r7,r4
    shll2 r4
    mov #31,r7
    and r7,r1
    shll2 r1
    shll r1
    mov.l AW_tint,r3
aw_tn:
    mov r3,r7
    mov.b @r7+,r8
    extu.b r8,r8
    cmp/hs r8,r2                ; R lo <= R
    bf aw_tnext
    mov.b @r7+,r8
    extu.b r8,r8
    cmp/hs r2,r8                ; R <= R hi
    bf aw_tnext
    mov.b @r7+,r8
    extu.b r8,r8
    cmp/hs r8,r4                ; G
    bf aw_tnext
    mov.b @r7+,r8
    extu.b r8,r8
    cmp/hs r4,r8
    bf aw_tnext
    mov.b @r7+,r8
    extu.b r8,r8
    cmp/hs r8,r1                ; B
    bf aw_tnext
    mov.b @r7+,r8
    extu.b r8,r8
    cmp/hs r1,r8
    bf aw_tnext
    mov.b @r7,r8                ; its row: the dark half's full colour entry (+12), as aw_lvl wants it
    shll2 r8
    shll2 r8
    shll r8
    add #12,r8
    mov.l AW_grad,r3
    add r8,r3
    bra aw_lvl
    add #4,r15
aw_tnext:
    mov.b @r3,r8                ; the end (-1)?
    cmp/pz r8
    bt/s aw_tn
    add #8,r3
    bra aw_hn0
    mov.l @r15+,r3
"""
asm = f"""
; ------------------------------------------------------------------ format-3 glyph handler, slot {SLOT} = the MK2's Latin font
; r4 slot, r5 (unused), r6 glyph object (+0 buffer, +0x10 width, +0x14 height, +0x18 row bytes, +0x1c anti-alias),
; r7 metrics out (8 words), @(0,r15) code, @(4,r15) charset (byte)
fg_glyph:
    mov #{SLOT},r0
    cmp/eq r0,r4
    bf fg_to_glyph
    mov.l FG_flag,r1
    mov.w @r1,r0
    tst r0,r0
    bt fg_fail
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    sts.l pr,@-r15              ; code @(24,r15), charset @(28,r15)
    mov r6,r8
    mov r7,r9
    mov.l @(24,r15),r4
    mov #28,r0
    mov.b @(r0,r15),r5
    bsr fg_lookup
    extu.b r5,r5
    cmp/eq #-1,r0
    bt fg_g_700
    mov r1,r10                  ; width
    mov r0,r11                  ; row bytes
    mov r5,r12                  ; height
    mov.l @r8,r4
    mov r2,r5
    mov.l FG_memcpy,r0
    jsr @r0
    mov r3,r6
    mov #0,r0
    mov.l r10,@r9
    mov.l r12,@(4,r9)
    mov.l r10,@(8,r9)
    mov.l r12,@(12,r9)
    mov.l r0,@(16,r9)
    mov.l r0,@(20,r9)
    mov.l r0,@(24,r9)
    mov.l r0,@(28,r9)
    mov.l r0,@(8,r8)
    mov.l r0,@(12,r8)
    mov.l r10,@(16,r8)
    mov.l r12,@(20,r8)
    mov.l r11,@(24,r8)
fg_g_ret:
    lds.l @r15+,pr
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    rts
    mov.l @r15+,r8
fg_g_700:                       ; not in the MK2 fonts: the 700's glyph (slot 0 serves every charset), widened to 2 bits
    mov.l @(28,r8),r10          ; the anti-alias flag: the 700 handler refuses while it is set
    mov #0,r0
    mov.l r0,@(28,r8)
    mov #28,r0
    mov.b @(r0,r15),r1
    extu.b r1,r1
    mov.l @(24,r15),r2
    mov.l r1,@-r15
    mov.l r2,@-r15
    mov #0,r4
    mov r8,r6
    mov r9,r7
    mov.l FG_glyph,r0
    jsr @r0
    nop
    add #8,r15
    mov.l r10,@(28,r8)
    tst r0,r0
    bf fg_g_ret
    mov.l @(24,r8),r1           ; row bytes
    mov.l @(20,r8),r3           ; height
    mul.l r1,r3
    sts macl,r3                 ; glyph bytes
    shll r1
    mov.l r1,@(24,r8)
    mov.l @r8,r4
    mov.l FG_exp,r5
    tst r3,r3
    bt fg_x_done
fg_x_loop:                      ; backwards, in place: byte i -> bytes 2i, 2i + 1
    add #-1,r3
    mov r3,r0
    mov.b @(r0,r4),r1
    extu.b r1,r1
    mov r1,r0
    shlr2 r0
    shlr2 r0
    mov.b @(r0,r5),r2
    mov r1,r0
    and #15,r0
    mov.b @(r0,r5),r1
    mov r3,r0
    shll r0
    mov.b r2,@(r0,r4)
    add #1,r0
    mov.b r1,@(r0,r4)
    tst r3,r3
    bf fg_x_loop
fg_x_done:
    bra fg_g_ret
    mov #0,r0
fg_fail:
    rts
    mov #1,r0
fg_to_glyph:
    mov.l FG_glyph,r0
    jmp @r0
    nop

; ------------------------------------------------------------------ format-3 metrics handler
; r4 slot, r6 out (8 words), @(0,r15) code, @(4,r15) charset (byte)
fg_metrics:
    mov #{SLOT},r0
    cmp/eq r0,r4
    bf fg_to_metrics
    mov.l FG_flag,r1
    mov.w @r1,r0
    tst r0,r0
    bt fg_fail
    mov #4,r0
    mov.b @(r0,r15),r5
    extu.b r5,r5
    mov #16,r0
    cmp/hi r0,r5
    bt fg_fail
    sts.l pr,@-r15
    bsr fg_lookup
    mov.l @(4,r15),r4
    lds.l @r15+,pr
    cmp/eq #-1,r0
    bt fg_m_700
    mov #0,r0
    mov.l r1,@r6
    mov.l r5,@(4,r6)
    mov.l r1,@(8,r6)
    mov.l r5,@(12,r6)
    mov.l r0,@(16,r6)
    mov.l r0,@(20,r6)
    mov.l r0,@(24,r6)
    rts
    mov.l r0,@(28,r6)
fg_m_700:
    mov #0,r4
fg_to_metrics:
    mov.l FG_metrics,r0
    jmp @r0
    nop

; ------------------------------------------------------------------ the MK2's glyph lookup
; r4 code, r5 charset -> r0 row bytes (-1: not in the MK2 fonts), r1 width, r2 glyph data (0: none), r3 bytes to copy,
; r5 height; only r0..r5 change
fg_lookup:
    mov r5,r0
    mov #{CELL},r5
    mov #-60,r3
    extu.b r3,r3                ; 0xc4 bytes, as the MK2 copies
    add #-4,r0
    mov #4,r1
    cmp/hi r1,r0
    bf fl_table                 ; charsets 4..8: their own table
    add #4,r0
    cmp/eq #1,r0
    bt fl_uni
    cmp/eq #14,r0
    bt fl_uni
    cmp/eq #2,r0
    bt fl_jis
    cmp/eq #12,r0
    bt fl_700
    cmp/eq #13,r0
    bt fl_jis
    cmp/eq #15,r0
    bf fl_other
    mov.w FL_brk,r1             ; charset 0xf (KS X 1001): a1bc / a1bd (【 】) and a1d9 / a1da (☆ ★) -> the MK2's, every other code the 700's
    extu.w r1,r1
    mov r4,r2
    sub r1,r2
    mov #1,r1
    cmp/hi r1,r2
    bf fl_spec                  ; 0 / 1: the brackets
    add #{BRK_KS - STAR_KS},r2 ; the stars: a1d9 / a1da -> 2 / 3
    cmp/hi r1,r2
    bt fl_nobrk
    bra fl_spec
    add #2,r2
fl_other:
    mov.l FL_fffa,r1            ; the other charsets: 0xfffa / 0xfffb -> 【 】, blanks 0x152 / 0x153, else the English table
    mov r4,r2
    sub r1,r2
    mov #1,r1
    cmp/hi r1,r2
    bt fl_nobrk
fl_spec:
    mov r2,r0                   ; 0 【, 1 】, 2 ☆, 3 ★: the MK2's Korean font 3 glyphs (= its JIS font 2's stars), blank top row + 23 rows, 6 bytes per row
    mov.w FL_brksz,r3           ; bytes per glyph = bytes to copy
    mul.l r3,r0
    sts macl,r0
    mov.l FL_brkt,r2
    add r0,r2
    mov #{BRK_W},r1
    mov #{BRK_H},r5
    rts
    mov #{BRK_ROW},r0
fl_jis:                         ; charsets 2 / 0xd (JIS X 0208): 2179 / 217a (☆ ★, the TRACK FILTER's rating stars) -> the MK2's
    mov.w FL_jstar,r1           ; stars (2 / 3 of the set: its font 2's are its font 3's), every other code the 700's
    extu.w r1,r1
    mov r4,r2
    sub r1,r2
    mov #1,r1
    cmp/hi r1,r2
    bt fl_700
    bra fl_spec
    add #2,r2
fl_nobrk:                       ; (r0 = the charset still)
    cmp/eq #15,r0
    bt fl_700
fl_nospec:
    mov.w FL_152,r1
    cmp/eq r1,r4
    bf fl_n153
    bra fl_blank
    mov #17,r1
fl_n153:
    add #1,r1
    cmp/eq r1,r4
    bf fl_t0
    mov #14,r1
fl_blank:
    mov #0,r2
    mov #0,r3
    rts
    mov #0,r0
fl_uni:                         ; charsets 1 / 0xe: ASCII (0xbd bytes, as the MK2); GB codes: the 700's
    mov #127,r1
    cmp/hi r1,r4
    bt fl_700
    mov #-67,r3
    bra fl_t0
    extu.b r3,r3
fl_700:
    rts
    mov #-1,r0
fl_t0:
    mov #0,r0
fl_table:                       ; r0 = table (charset - 4), r4 = code
    mov #127,r1
    cmp/hi r1,r4
    bt fl_high
    mov #0,r0                   ; ASCII: the English table (the MK2's other tables leave it blank)
fl_high:
    mov #-1,r1
    extu.b r1,r1
    cmp/hi r1,r4
    bf fl_entry
    mov #126,r4                 ; beyond the table: '~'
    mov #0,r0
fl_entry:
    shll8 r0
    shll2 r0
    shll r0
    mov.l FL_tabs,r1
    add r1,r0
    shll2 r4
    shll r4
    add r4,r0
    mov.l @(4,r0),r2
    mov.l @r0,r1
    mov.l FL_font,r0
    add r0,r2
    rts
    mov #7,r0


FL_152:
    .word 0x152
FL_brk:
    .word {BRK_KS:#x}
FL_brksz:
    .word {BRK_ROW * BRK_H}
FL_jstar:
    .word {STAR_JIS:#x}
.align 4
FL_brkt:
    .long {BRKT:#x}
.align 2
; ------------------------------------------------------------------ pixel-writer getter (the engine asks once per string)
; r5 = log2 of the glyph bits, r6 = surface format: 2-bit glyphs on the GUI's 16-bit surfaces get the anti-aliasing writer
fg_getter:
    mov r5,r0
    cmp/eq #1,r0
    bf fgt_stock
    mov r6,r0
    cmp/eq #{SURF16},r0
    bf fgt_stock
    mov.l FGT_aa,r0
    rts
    nop
fgt_stock:
    mov.l FGT_getter,r0
    jmp @r0
    nop

; ------------------------------------------------------------------ draw-string wrapper (the 11 references to FUN_08c2d19c)
; r4 surface, r5 font object (+0x20 format-3 slot, +0x24 format), r6 flags, r7, @(0..24,r15): string, count, -, -, clip
; rectangle {{x, y, w.w, h.w}}, x, y. Strings in the MK2 font get a copy of the rectangle {CLIP_UP} px taller at the top and
; {CLIP_DOWN} px at the bottom (the MK2's text boxes fit its 27 px glyphs; the 700's fit 24 px); the rest goes straight through.
; A box {MK2_CELL} px or taller (an MK2-sized one) goes straight through too; the title / header bars' box
; (y {BAR_Y}, h {BAR_H}) gets its 30-row bar (OPTION B: y {BAR_Y + BAR_CLIP_DY}, h {BAR_H + BAR_GROW}) and the string {-BAR_DY} px higher, on
; every screen (the main title bar is at y 73 too).
fg_draw:
    tst r5,r5
    bt fd_stock
    mov.l @(32,r5),r0
    cmp/eq #{SLOT},r0
    bf fd_stock
    mov.l @(36,r5),r0
    cmp/eq #3,r0
    bf fd_stock
    mov.l @(16,r15),r0
    tst r0,r0
    bt fd_stock
    mov.w @(10,r0),r0           ; the box's h
    mov #{MK2_CELL},r1
    cmp/ge r1,r0
    bt fd_stock                 ; an MK2-sized box: the MK2's clip
    mov.l r8,@-r15
    sts.l pr,@-r15
    add #-40,r15                ; outgoing arguments @(0..24), rectangle copy @(28..39)
    mov r15,r8
    add #48,r8                  ; the caller's arguments
    mov.l @r8,r0
    mov.l r0,@r15
    mov.l @(4,r8),r0
    mov.l r0,@(4,r15)
    mov.l @(8,r8),r0
    mov.l r0,@(8,r15)
    mov.l @(12,r8),r0
    mov.l r0,@(12,r15)
    mov.l @(20,r8),r0
    mov.l r0,@(20,r15)
    mov.l @(24,r8),r0
    mov.l r0,@(24,r15)
    mov.l @(16,r8),r1           ; the caller's rectangle
    mov.l @r1,r0
    mov.l r0,@(28,r15)
    mov.l @(4,r1),r3            ; y
    mov.l @(8,r1),r0            ; w | h << 16
    mov #{BAR_Y},r1
    cmp/eq r1,r3
    bf fd_ext
    mov r0,r1
    shlr16 r1
    mov #{BAR_H},r2
    cmp/eq r2,r1
    bf fd_ext
fd_bar:
    add #{BAR_CLIP_DY},r3             ; a title / header bar's box: its 30-row bar (option B), the string {-BAR_DY} px up
    mov #{BAR_GROW},r2
    mov.l @(24,r15),r1
    add #{BAR_DY},r1
    bra fd_top
    mov.l r1,@(24,r15)
fd_ext:
    mov #{CLIP_DOWN},r2
    mov #{CLIP_UP},r1
    cmp/ge r1,r3
    bf fd_top
    sub r1,r3
    add r1,r2
fd_top:
    mov.l r3,@(32,r15)
    shll16 r2
    add r2,r0                   ; h (upper half) += the extension
    mov.l r0,@(36,r15)
    mov r15,r0
    add #28,r0
    mov.l r0,@(16,r15)
    mov.l FD_draw,r0
    jsr @r0
    nop
    add #40,r15
    lds.l @r15+,pr
    rts
    mov.l @r15+,r8
fd_stock:
    mov.l FD_draw,r0
    jmp @r0
    nop
.align 4
FG_flag:
    .long {SLOTS + SLOT * 0xc + 2:#x}
FG_memcpy:
    .long {MEMCPY:#x}
FG_glyph:
    .long {FMT3_GLYPH:#x}
FG_metrics:
    .long {FMT3_METRICS:#x}
FG_exp:
    .long {EXPT:#x}
FL_fffa:
    .long 0xfffa
FL_tabs:
    .long {TABS:#x}
FL_font:
    .long {FONT:#x}
FGT_aa:
    .long fg_aa
FGT_getter:
    .long {GETTER:#x}
FD_draw:
    .long {DRAW:#x}

; ------------------------------------------------------------------ anti-aliasing 16-bit writer
; (the writer sits last, with its own literals: the shared pool above stays in reach of the glyph handler's mov.l)
; r4 level 0..3, r5 dst (RGB565), @(0,r15) colour {{R, G, B, A}}: levels 1 / 2 write the MK2's fixed colour from its gradient
; table (an opaque text colour it has); otherwise they call the stock write with the colour's alpha scaled to the MK2's
; coverage (dark or light text), so it blends into the real background. Level 3 is the stock write, except for a colour of a
; table row whose two halves are near-identical (the MK2's grey row 1: 808080 on dark, 9c9a9c on light): the MK2 picks the
; half by the background, so a grey the 700 passes as 808080 is drawn with row 1's light half on a light background (9c9a9c,
; edges c6c7ce / adaeb5), as the MK2 draws its disabled / played text there; the dark half's edges (404040 / 606060,
; towards black) would give the text dark rims. Halo rows: where the found half's faint step is not
; between the text and the background (black on the MY SETTINGS title bar: b5b6bd on (148,145,148); grey on the UTILITY
; cursor row's value cell: c6c7ce on (148,161,172)), the MK2's row for that background is used for all three levels (row 12:
; 7b868c / 52595a / 080c08, its menu titles; row 23: 8c969c / 7b827b / 7b797b, its disabled values on that cell).
fg_aa:
    extu.b r4,r0
    tst r0,r0
    bf aw_some
aw_none:
    rts
    mov #0,r0
aw_some:
    mov.w @r5,r1                ; the marquee buffer's key under the pixel: the cursor row the string lands on, for every
    mov.w AW_mqkey,r3           ; path below (half, halo, blend); the pixel is written in any case
    cmp/eq r3,r1
    bf aw_bg
    mov.w AW_mqrow,r1
    mov.w r1,@r5
aw_bg:
    mov.l @r15,r2
    mov r2,r1
    shlr16 r1
    shlr8 r1                    ; A
    mov #-1,r3
    extu.b r3,r3
    cmp/eq r3,r1
    bt aw_opaque
    mov #3,r1
    cmp/hs r1,r0
    bt aw_full
    bra aw_blend                ; translucent edge: blend
    nop
aw_full:
    mov.l AW_stock,r1
    jmp @r1
    nop
aw_opaque:
    extu.b r2,r6                ; the key, as the table holds colours: R << 16 | G << 8 | B
    shll16 r6
    mov r2,r1
    shlr8 r1
    extu.b r1,r1
    shll8 r1
    or r1,r6
    mov r2,r1
    shlr16 r1
    extu.b r1,r1
    or r1,r6
{ALIAS_CANON}    mov #3,r1
    cmp/hs r1,r0
    bf aw_key                   ; levels 1 / 2: the table
{REMAP_L3}    bra aw_full                 ; level 3 of any other colour: the stock write
    nop
aw_key:
    mov.l r4,@-r15              ; (the caller's level word: back for the stock write when nothing is found)
    mov.w @r5,r1                ; the background under the pixel: 8 x luma ~ 16 R5 + 20 G6 + 8 B5
    extu.w r1,r1
    mov r1,r3
    shlr8 r3
    shlr2 r3
    shlr r3
    shll2 r3
    shll2 r3
    mov r1,r4
    shlr2 r4
    shlr2 r4
    shlr r4
    mov #63,r7
    and r7,r4
    mov r4,r7
    shll2 r4
    shll2 r4
    shll2 r7
    add r7,r4
    add r4,r3
    mov #31,r7
    and r7,r1
    shll2 r1
    shll r1
    add r1,r3
    mov.w AW_mid,r1
    mov #3,r7                   ; dark background: the half ending at step 3
    cmp/hs r1,r3
    bf aw_tab
    mov #7,r7                   ; light background: the half ending at step 7
aw_tab:
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov r3,r9                   ; keep the background's luma for the halo check
{ALIAS_ASM}    mov #2,r8                   ; the background's half, then the other
aw_half:
    mov.l AW_grad,r3
    mov r7,r1
    shll2 r1
    add r1,r3
    mov #{BASE_ROWS},r4
aw_row:
    mov.l @r3,r1
    cmp/eq r6,r1
    bt aw_found
    dt r4
    bf/s aw_row
    add #32,r3
    dt r8
    bt aw_nofound
    mov #4,r1
    bra aw_half
    xor r1,r7                   ; 3 <-> 7
aw_found:                       ; r3 = the row's full colour: the level's is (3 - level) steps before it
    mov #1,r1
    cmp/eq r1,r8
    bf aw_tint                  ; found in the background's half
{REMAP_SW}    bra aw_tint
    nop
aw_swap:                        ; a grey row found in the other half: the MK2 uses the background's half (r7 = the other)
    mov r7,r4
    add #-3,r4
    tst r4,r4
    bt aw_plus
    bra aw_tint
    add #-16,r3
aw_plus:
    add #16,r3
{TINT_ASM}{HALO}aw_lvl:
    mov r0,r1
    add #-3,r1
    shll2 r1
    add r1,r3
    mov.l @r3,r1                ; R << 16 | G << 8 | B -> RGB565
    mov r1,r4
    shlr16 r4
    shlr2 r4
    shlr r4
    shll8 r4
    shll2 r4
    shll r4
    mov r1,r7
    shlr8 r7
    extu.b r7,r7
    shlr2 r7
    shll2 r7
    shll2 r7
    shll r7
    or r7,r4
    extu.b r1,r7
    shlr2 r7
    shlr r7
    or r7,r4
    mov.w r4,@r5
    mov.l @r15+,r9
    mov.l @r15+,r8
    add #4,r15
    rts
    mov #1,r0
AW_mqkey:                       ; (in reach of aw_some; the halo rows' words in reach of theirs)
    .word {MQ_KEY:#x}
AW_mqrow:
    .word {MQ_ROW:#x}
{HALO_W}aw_nofound:
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l @r15+,r4
    mov #3,r1
    cmp/hs r1,r0
    bf aw_blend
    bra aw_full                 ; (level 3: an aliased colour on a dark background: the stock write)
    nop
aw_blend:
    extu.b r2,r1                ; R
    shll r1
    mov r2,r3
    shlr8 r3
    extu.b r3,r3                ; G
    add r3,r1
    shll2 r3
    add r3,r1
    mov r2,r3
    shlr16 r3
    extu.b r3,r3                ; B
    add r3,r1                   ; 2R + 5G + B = 8 x luma
    mov.w AW_mid,r3
    cmp/hs r3,r1
    bf aw_dark
    add #4,r0                   ; light text
aw_dark:
    mov.l AW_cover,r1
    mov.b @(r0,r1),r1
    extu.b r1,r1
    mov r2,r3
    shlr16 r3
    shlr8 r3                    ; A
    mul.l r1,r3
    sts macl,r3
    shlr8 r3
    shll16 r3
    shll8 r3
    mov.l AW_rgb,r1
    and r1,r2
    or r3,r2
    sts.l pr,@-r15
    mov.l r2,@-r15
    mov.l AW_stock,r1
    jsr @r1
    mov #1,r4
    add #4,r15
    lds.l @r15+,pr
    rts
    nop
{TINT_FAR}AW_mid:
    .word 1024
.align 4
AW_cover:
    .long {COVT:#x}
AW_grey:
    .long 0x808080
AW_tint:
    .long {TINTT:#x}
AW_grad:
    .long {GRADT:#x}
AW_rgb:
    .long 0x00ffffff
AW_stock:
    .long {WRITER16:#x}
{REMAP_LITS}{ALIAS_LITS}

"""
a = Asm(CODE)
a.src(asm)
code = a.assemble()
assert len(code) <= 0x600, hex(len(code))
put_bytes(CODE, code)
L = a.labels

# ------------------------------------------------------------------------------------------------ MAIN TITLE BAR 30 rows
# (see MB_* above) the bar-image table, the refresh that reads its column 2, the accessor head
def u16i(a_): return struct.unpack_from('<H', img, a_ - B)[0]
def pix_of(iid): return IMGDIR + u32(IMGDIR + 44 * iid + 32)
assert u32(MB_LIT) == MB_TAB_RAM + 2 * MB_COL, "main refresh literal: column 2 of the bar-image table"
assert MB_TAB + D7 == MB_TAB_RAM, "the bar-image table's data ROM initialiser"
assert u16(MB_LOAD) >> 12 == 0xd and (MB_LOAD & ~3) + 4 + (u16(MB_LOAD) & 0xff) * 4 == MB_LIT and \
    u16(MB_LOAD + 2) == 0xe505, "0x08dc4adc: mov.l (column 2), mov #5,r5 (main panel node 5)"
_lits = []
for _v in (MB_TAB_RAM + 2 * MB_COL, MB_TAB + 2 * MB_COL):
    _o = img.find(struct.pack('<I', _v))
    while _o >= 0:
        _lits.append(B + _o)
        _o = img.find(struct.pack('<I', _v), _o + 1)
assert _lits == [MB_LIT], f"column 2 of the bar-image table: one literal only ({[hex(x_) for x_ in _lits]})"
MB_STOCK = [0x328, 0x32e, 0x330, 0x32d, 0x331, 0x32c, 0x329, 0x32a, 0x32f, 0x32b]
MB_TABROWS = [[u16i(MB_TAB + 12 * k + 2 * j) for j in range(6)] for k in range(MB_NROW)]
assert [r_[MB_COL] for r_ in MB_TABROWS] == MB_STOCK, "the bar-image table's column 2: the stock main title bars"
assert [u16(ACC + 2 * i) for i in range(4)] == ACC_HEAD, "image accessor head (stage 1)"
MB_ACC_PREV = u32(ACC_LIT)
for iid in set(sum(([r_[0], r_[1], r_[2]] for r_ in MB_TABROWS), [])):
    assert (u16(IMGDIR + 44 * iid + 4), u16(IMGDIR + 44 * iid + 6), img[IMGDIR + 44 * iid + 24 - B],
            img[IMGDIR + 44 * iid + 25 - B]) == (MB_W, MB_H0, 2, 0) and pix_of(iid) % 4 == 0, f"bar image {iid:#x}"
MB_STRIDE = MB_W * 2


def bar_rows(iid):
    a_ = pix_of(iid)
    return [bytes(img[a_ - B + r_ * MB_STRIDE:a_ - B + (r_ + 1) * MB_STRIDE]) for r_ in range(MB_H0)]


# each row's main bar = its list bar left of MB_SPLIT + its info bar from MB_SPLIT on (row 0: 0x328 three times)
MB_SRC_IDS = [(r_[0], r_[1]) for r_ in MB_TABROWS]
for k, (c0, c1) in enumerate(MB_SRC_IDS):
    A_, B_ = bar_rows(c0), bar_rows(c1)
    assert [A_[r_][:2 * MB_SPLIT] + B_[r_][2 * MB_SPLIT:] for r_ in range(MB_H0)] == bar_rows(MB_STOCK[k]), \
        f"row {k}: the list / info bars {c0:#x} / {c1:#x} give the main bar {MB_STOCK[k]:#x}"
MB_EXPECT = []                                   # the 30-row bars (for the verifier, and the syms)
for k in range(MB_NROW):
    rows_ = bar_rows(MB_STOCK[k])
    MB_EXPECT.append(hashlib.sha256(b''.join(rows_[s_] for s_ in MB_ROWS)).hexdigest())
# the slot: the pixel memory of the stock main bars 0x329..0x331 (one block, 9 x 37,152 B; read by nothing once column 2
# names our ids), 32-byte aligned (written back by cache lines)
SET1 = sorted(MB_STOCK[1:])
assert SET1 == list(range(0x329, 0x332)) and all(pix_of(i) == pix_of(0x329) + (i - 0x329) * MB_STRIDE * MB_H0 for i in SET1)
SET1_LO, SET1_HI = pix_of(0x329), pix_of(0x331) + MB_STRIDE * MB_H0
MB_SZ = MB_STRIDE * MB_H
MB_SLOT = (SET1_LO + 31) & ~31
assert MB_SZ % 32 == 0 and SET1_LO <= MB_SLOT and MB_SLOT + MB_SZ <= SET1_HI, "the main bar slot inside 0x329..0x331's pixels"
for c0, c1 in MB_SRC_IDS:                        # no source inside the slot
    for iid in (c0, c1):
        assert pix_of(iid) + MB_STRIDE * MB_H0 <= MB_SLOT or MB_SLOT + MB_SZ <= pix_of(iid), f"source {iid:#x} in the slot"
# ---- (OPTION B) one composer for every 30-row bar: kind MAIN (ids MB_ID0.., the main title bar),
# LIST (the list header bar's own stock ids, node 67) and PANEL (0x3c2, the right-hand panel's background, node 31). Each
# kind has a descriptor {last id, record, slot, slot end, segments, n segments, words left, words right} and its own slot in
# the stock main bars' pixel memory (SET1_LO..SET1_HI), the Filter's funnel bar reserved at the block's end.
def segments(rows):                              # the source rows as runs {first row, count, step 1 (in order) / 0 (repeat)}
    out = []
    for r_ in rows:
        if out and out[-1][2] in (None, 1) and r_ == out[-1][0] + out[-1][1]:
            out[-1][1] += 1; out[-1][2] = 1
        elif out and out[-1][2] in (None, 0) and r_ == out[-1][0]:
            out[-1][1] += 1; out[-1][2] = 0
        else:
            out.append([r_, 1, None])
    return [(f, n, 1 if s is None else s) for f, n, s in out]


def expand(segs):
    return [f + (k if s else 0) for f, n, s in segs for k in range(n)]


LIST_ROWS = BAR30_ROWS + list(range(3, 27))
PANEL_ROWS = BAR30_ROWS + list(range(3, 243))
assert len(LIST_ROWS) == 30 and len(PANEL_ROWS) == 246 and expand(segments(MB_ROWS)) == MB_ROWS and \
    expand(segments(LIST_ROWS)) == LIST_ROWS and expand(segments(PANEL_ROWS)) == PANEL_ROWS
for nd_, (iid_, w_, h_) in BAR30_NODES.items():  # the two image nodes as stock: {1, .., x 0, y 0, id} in their panels at y 76
    assert u32(nd_) == 1 and struct.unpack_from('<hhH', img, nd_ + 8 - B) == (0, 0, iid_), f"bar node {nd_:#x}"
    assert (u16(IMGDIR + 44 * iid_ + 4), u16(IMGDIR + 44 * iid_ + 6), img[IMGDIR + 44 * iid_ + 24 - B],
            img[IMGDIR + 44 * iid_ + 25 - B]) == (w_, h_, 2, 0) and pix_of(iid_) % 4 == 0, f"bar image {iid_:#x}"
assert u32(0x08e7a96c) == 0x0d and struct.unpack_from('<hh', img, 0x08e7a96c + 8 - B) == (98, 76), "list panel record 5"
assert u32(0x08e38bd4 - 0) == 1 and u32(u32(0x08e39480 + 0x38) - DATA_RAM + 4 * 67) == 0x08e38bd4 + DATA_RAM, "list node 67"
assert u32(u32(0x08e398d0 + 0x38) - DATA_RAM + 4 * 31) == 0x08e394e4 + DATA_RAM, "right-hand panel node 31"
for iid_ in LIST_IDS:
    assert (u16(IMGDIR + 44 * iid_ + 4), u16(IMGDIR + 44 * iid_ + 6), img[IMGDIR + 44 * iid_ + 24 - B],
            img[IMGDIR + 44 * iid_ + 25 - B]) == (MB_W, MB_H0, 2, 0) and pix_of(iid_) % 4 == 0, f"list bar {iid_:#x}"
assert sorted({r_[0] for r_ in MB_TABROWS} | {r_[1] for r_ in MB_TABROWS}) == LIST_IDS, "columns 0 / 1 = the list bar ids"
P_W, P_H = 360, 246
P_STRIDE = 2 * P_W
LB_SZ, PB_SZ = MB_SZ, P_STRIDE * P_H
LB_SLOT = MB_SLOT + MB_SZ
PB_SLOT = LB_SLOT + LB_SZ
FILTER_RESERVE = (SET1_HI - MB_SZ) & ~31         # the Filter's funnel bar (688 x 30) when it sees option B (build_filter.py)
assert LB_SLOT % 32 == 0 and PB_SLOT % 32 == 0 and PB_SZ % 32 == 0 and PB_SLOT + PB_SZ <= FILTER_RESERVE and \
    FILTER_RESERVE + MB_SZ <= SET1_HI, "the slots + the Filter's reserve inside 0x329..0x331's pixels"
for iid_ in LIST_IDS + [PANEL_ID]:               # no source inside the block
    h_ = u16(IMGDIR + 44 * iid_ + 6)
    assert pix_of(iid_) + 2 * u16(IMGDIR + 44 * iid_ + 4) * h_ <= SET1_LO or SET1_HI <= pix_of(iid_), f"source {iid_:#x}"


def mk_rec(base_id, h_, slot_):                  # what the stock accessor fills in: format, pixels, pitch, no alpha
    r_ = bytearray(img[IMGDIR + 44 * base_id - B:IMGDIR + 44 * base_id + 44 - B])
    r_[3] = 2
    struct.pack_into('<H', r_, 6, h_)
    struct.pack_into('<I', r_, 0xc, slot_)
    struct.pack_into('<H', r_, 0x10, 2 * struct.unpack_from('<H', r_, 4)[0])
    struct.pack_into('<I', r_, 0x14, 0)
    struct.pack_into('<I', r_, 0x20, slot_ - IMGDIR)
    a_ = alloc(44)
    put_bytes(a_, bytes(r_))
    return a_


def mk_segs(rows, stride):
    sg = segments(rows)
    a_ = alloc(8 * len(sg))
    put_bytes(a_, b''.join(struct.pack('<IHH', f * stride, n, stride if s else 0) for f, n, s in sg))
    return a_, len(sg)


MB_REC, LB_REC, PB_REC = mk_rec(0x328, MB_H, MB_SLOT), mk_rec(0x328, MB_H, LB_SLOT), mk_rec(PANEL_ID, P_H, PB_SLOT)
MB_SEGS, LB_SEGS, PB_SEGS = mk_segs(MB_ROWS, MB_STRIDE), mk_segs(LIST_ROWS, MB_STRIDE), mk_segs(PANEL_ROWS, P_STRIDE)
NL_M, NR_M = MB_SPLIT // 2, (MB_W - MB_SPLIT) // 2   # words left / right of the split (list / panel: one source, any split)
NL_P, NR_P = P_W // 4, P_W // 4
assert NR_M > 0 and NR_P > 0 and 2 * (NL_P + NR_P) == P_W


def mk_desc(rec_, slot_, sz_, segs_, nl_, nr_):  # {last, rec, slot, slot end, segs, n segs.w, nl.w, nr.w, pad}
    a_ = alloc(28)
    put_bytes(a_, struct.pack('<IIIIIHHHH', 0xffffffff, rec_, slot_, slot_ + sz_, segs_[0], segs_[1], nl_, nr_, 0))
    return a_


MB_DESC = mk_desc(MB_REC, MB_SLOT, MB_SZ, MB_SEGS, NL_M, NR_M)
LB_DESC = mk_desc(LB_REC, LB_SLOT, LB_SZ, LB_SEGS, NL_M, NR_M)
PB_DESC = mk_desc(PB_REC, PB_SLOT, PB_SZ, PB_SEGS, NL_P, NR_P)
MB_LAST, LB_LAST, PB_LAST = MB_DESC, LB_DESC, PB_DESC   # (the descriptors' first word: the id the slot holds, -1 none)
MB_SRC = alloc(8 * MB_NROW)                      # per table row: the list bar's pixels, the info bar's pixels
put_bytes(MB_SRC, b''.join(struct.pack('<II', pix_of(c0), pix_of(c1)) for c0, c1 in MB_SRC_IDS))
LB_SRC = alloc(4 * len(LIST_IDS))                # the list bars' pixels: 0x328, 0x3e1..0x3f2
put_bytes(LB_SRC, b''.join(struct.pack('<I', pix_of(i_)) for i_ in LIST_IDS))
assert LIST_IDS[1:] == list(range(0x3e1, 0x3e1 + 18))
LB_EXPECT = {i_: hashlib.sha256(b''.join(bar_rows(i_)[s_] for s_ in LIST_ROWS)).hexdigest() for i_ in LIST_IDS}
_pa = pix_of(PANEL_ID)
PB_EXPECT = hashlib.sha256(b''.join(bytes(img[_pa - B + s_ * P_STRIDE:_pa - B + (s_ + 1) * P_STRIDE]) for s_ in PANEL_ROWS)).hexdigest()
MB_CODE = alloc(0x100)
mb_asm = f"""
; ---- the 30-row bars, composed at run time into slots in the stock main bars' pixel memory (nothing reads it
; once column 2 of the bar-image table names our ids). Entered from stage 1's accessor head (macl not pushed), r4 = id;
; every other id goes on to the previous accessor (r0 = its address, r4 as it came).
;   MAIN  ids {MB_ID0:#x}..{MB_ID0 + MB_NROW - 1:#x} (column 2): the 700's main bar of that colour, 688 x 30 (rows
;         0, 1, 2, 2, 2, 2, 3..26: node 5 at y 73): the list bar left of x {MB_SPLIT}, the info bar from x {MB_SPLIT} on
;   LIST  (OPTION B) the list header bar's own ids 0x328 / 0x3e1..0x3f2: 688 x 30, rows 0, 1, 2, 2, 2, 2, 3..26 (node 67 at y 73)
;   PANEL (OPTION B) 0x3c2, the right-hand panel: 360 x 246, rows 0, 1, 2, 2, 2, 2, 3..242 (node 31 at y 73)
mb_lookup:
    mov.w BL_main0,r1
    mov r4,r0
    sub r1,r0
    mov #{MB_NROW},r1
    cmp/hs r1,r0
    bt bl_nmain
    shll2 r0
    shll r0
    mov.l BL_msrc,r1
    add r0,r1
    mov.l @r1+,r6               ; the list bar's pixels (x < {MB_SPLIT})
    mov.l @r1,r7                ; the info bar's pixels (x >= {MB_SPLIT})
    mov.l BL_dmain,r5
    bra bl_go
    nop
bl_nmain:
    mov.w BL_list0,r1
    mov r4,r0
    sub r1,r0
    mov #18,r1
    cmp/hs r1,r0
    bf/s bl_list                ; 0x3e1..0x3f2: index 1..18
    add #1,r0
    mov.w BL_navy,r1
    cmp/eq r1,r4
    bt/s bl_list                ; 0x328: index 0
    mov #0,r0
    mov.w BL_panel,r1
    cmp/eq r1,r4
    bf bl_prev
    mov.l BL_psrc,r6
    mov r6,r7
    mov.l BL_dpanel,r5
    bra bl_go
    nop
bl_list:
    shll2 r0
    mov.l BL_lsrc,r1
    mov.l @(r0,r1),r6
    mov r6,r7
    mov.l BL_dlist,r5
; r5 = the kind's descriptor, r6 / r7 = the left / right source's pixels
bl_go:
    mov.l @r5,r0
    cmp/eq r4,r0
    bt bl_have                  ; the slot holds this image already
    mov #-1,r0
    mov.l r0,@r5                ; the slot is no image while it is written
    mov.l r8,@-r15
    mov.l r9,@-r15
    mov.l r10,@-r15
    mov.l r11,@-r15
    mov.l r12,@-r15
    mov.l @(8,r5),r3            ; the destination
    mov.l @(16,r5),r8           ; the segments: {{source row offset.l, rows.w, step.w}}
    mov.w @(20,r5),r0
    extu.w r0,r9
bl_seg:
    mov.l @r8+,r10
    mov.w @r8+,r0
    extu.w r0,r11
    mov.w @r8+,r0
    extu.w r0,r12
bl_row:
    mov r6,r1
    add r10,r1
    mov.w @(22,r5),r0
    extu.w r0,r2
bl_l:
    mov.l @r1+,r0
    dt r2
    mov.l r0,@r3
    bf/s bl_l
    add #4,r3
    sub r6,r1
    add r7,r1                   ; the same row of the right source, past the left part
    mov.w @(24,r5),r0
    extu.w r0,r2
bl_r:
    mov.l @r1+,r0
    dt r2
    mov.l r0,@r3
    bf/s bl_r
    add #4,r3
    dt r11
    bf/s bl_row
    add r12,r10                 ; the next source row (step 0: the same row again)
    dt r9
    bf bl_seg
    mov.l @(8,r5),r1            ; the 2D engine reads it from RAM, the operand cache is copy-back: write it back
    mov.l @(12,r5),r2
bl_wb:
    .word 0x01a3                ; ocbp @r1
    add #32,r1
    cmp/hs r2,r1
    bf bl_wb
    .word 0x00ab                ; synco
    mov.l @r15+,r12
    mov.l @r15+,r11
    mov.l @r15+,r10
    mov.l @r15+,r9
    mov.l @r15+,r8
    mov.l r4,@r5                ; the slot holds this image
bl_have:
    rts
    mov.l @(4,r5),r0
bl_prev:
    mov.l MB_prev,r0
    jmp @r0
    nop
BL_main0:
    .word {MB_ID0:#x}
BL_list0:
    .word 0x3e1
BL_navy:
    .word 0x328
BL_panel:
    .word {PANEL_ID:#x}
.align 4
BL_msrc:
    .long {MB_SRC:#x}
BL_lsrc:
    .long {LB_SRC:#x}
BL_psrc:
    .long {pix_of(PANEL_ID):#x}
BL_dmain:
    .long {MB_DESC:#x}
BL_dlist:
    .long {LB_DESC:#x}
BL_dpanel:
    .long {PB_DESC:#x}
MB_prev:
    .long {MB_ACC_PREV:#x}
"""
a2 = Asm(MB_CODE)
a2.src(mb_asm)
mb_code = a2.assemble()
assert len(mb_code) <= 0x100, hex(len(mb_code))
put_bytes(MB_CODE, mb_code)
L.update(a2.labels)
# ------------------------------------------------------------------------------------------------ open folder in the header
# Open folder icon, like the MK2: inside an opened folder (PLAYLIST >
# "Per Maand", a FOLDER-mode directory) the list header's icon is the CLOSED folder on the 700 (item type 1 -> image 0x2d),
# the OPEN one on the MK2 (type 53 -> 0xc4 = the 700's 0x30, the same table index, pixel-identical). Both firmwares turn the
# cursor row's type 1 into 53 (FUN_08daf62c / MK2 FUN_09515ba8) AFTER the cursor callback, so the preview list of a folder
# is requested with type 1; the MK2's twin then re-flags the preview panel (its extra block), the 700's does not, and the
# opened folder keeps the preview's type 1 (docs/font_FINDINGS.md "The opened folder's header icon").
# WHERE the header icon is picked (not in FUN_08db7f7e: that drawer exits early on every frame in the Combined dspcpu build,
# its +28 / 0x0e734e14 words stay 0): the list header is line 0 of the TITLE model
# (display copy 0x0ba39a60; the header text "Per Maand" at +0x7e, the line's icon word at 0x0ba39ac8 = 1; lines 0x110c
# apart), drawn by the title line drawer FUN_08dc1426 (main screen: the note, type 4; line 1 = the key, type 15): at
# 0x08dc1494.. it reads the line's icon word (mov.w @(r0,r5) with r5 = 0x0ba39ac8, r0 = line x 0x110c) into r4 and calls the
# icon getter FUN_08db7ec4(type, 0, line) through its pool word TTL_LIT 0x08dc152c (one reader, 0x08dc14a4); the getter's
# result is the image id (column 0 of the RAM icon table 0x0e734610; FUN_08db7b58 sets it, FUN_08db5b10 moves the text 30 px
# when there is one).
# Fix: TTL_LIT -> fh_ttl: r4 == 1 -> 53, then on to FUN_08db7ec4 (r5..r7 untouched). Only the title lines' pick: the list
# rows (FUN_08dbdc.. / 08dbe.. / 08dc17.. / 08dc18.. / 08dc19.. call the getter through their own pool words) keep type 1 ->
# the closed folder, as on the MK2; the title model and the browse model are not changed.
TTL_FN, TTL_LIT, TTL_ENTRY, HDR_TAB = 0x08db7ec4, 0x08dc152c, 0x0ba39ac8, 0x0e734610
FOLDER_T, OPEN_T = 1, 53
TTL_SEQ = 0x08dc1494                             # the stock pick: entry address, mov.w the icon word, the getter call (.. 0x08dc14b2)
TTL_SEQ_CODE = _Pin(30, '70fe31ac799bf38aeb284e797417c9ab8b6fbe72110a37694d4c75df100c54f1')
TTL_FN_CODE = _Pin(118, 'df87b86c88533bd0a224da571f4cd4202a619eab67742ba629561263b681ae77')
assert u32(TTL_LIT) == TTL_FN and u32(0x08dc1528) == TTL_ENTRY, "the title line drawer's pool (getter, icon word base)"
assert img[TTL_SEQ - B:TTL_SEQ - B + len(TTL_SEQ_CODE)] == TTL_SEQ_CODE, "the title line drawer's icon pick (0x08dc1494)"
assert img[TTL_FN - B:TTL_FN - B + len(TTL_FN_CODE)] == TTL_FN_CODE, "the icon getter FUN_08db7ec4 stock"
assert [a_ for a_ in range(TTL_LIT - 1020, TTL_LIT, 2) if u16(a_) >> 12 == 0xd and (a_ & ~3) + 4 + (u16(a_) & 0xff) * 4 == TTL_LIT] == \
    [0x08dc14a4], "TTL_LIT: one reader (0x08dc14a4)"
_ti = lambda k_: struct.unpack_from('<3H', img, 0x08e616b4 + 6 * k_ - B)     # the RAM icon table's data ROM initialiser
assert _ti(FOLDER_T) == (0x2d, 0x2e, 0x2f) and _ti(OPEN_T) == (0x30, 0x31, 0x32), "closed / open folder entries"
FH_CODE = alloc(0x20)
fh_asm = f"""
; ---- the title line drawer's icon getter call (r4 the line's icon type, r5 0, r6 the line): the open folder for type 1
fh_ttl:
    mov r4,r0
    cmp/eq #{FOLDER_T},r0
    bf fh_go
    mov #{OPEN_T},r4            ; column 0 of type 53 = 0x30, the MK2's 0xc4
fh_go:
    mov.l FH_fn,r1
    jmp @r1
    nop
.align 4
FH_fn:
    .long {TTL_FN:#x}
"""
a3 = Asm(FH_CODE)
a3.src(fh_asm)
fh_code = a3.assemble()
assert len(fh_code) <= 0x20, hex(len(fh_code))
put_bytes(FH_CODE, fh_code)
L.update(a3.labels)
# ------------------------------------------------------------------------------------------------ patches
put32(FMT3_REC + 16, L['fg_metrics'])
put32(FMT3_REC + 20, L['fg_glyph'])
put32(GETTER_LIT, L['fg_getter'])
for a_ in DRAW_LITS:
    put32(a_, L['fg_draw'])
struct.pack_into('<III', img, FONT_TAB - B + 12 * SLOT, FONT, len(font), 3)
for s in LATIN:
    o = DESC - B + 16 * s
    img[o] = img[o + 1] = CELL
    img[o + 6] = AA
    struct.pack_into('<I', img, o + 12, SLOT)

for a_ in BAR_ICONS:                             # the bar icons up with the text (stock y 2 in the panel; option B:
    assert u32(a_) == 1 and struct.unpack_from('<hh', img, a_ + 8 - B) == (BAR_ICON_X_STOCK, 2) and u16(a_ + 12) == 0x2, hex(a_)   # kept)
    struct.pack_into('<h', img, a_ + 8 - B, BAR_ICON_X)   # x 12 -> 15: the MK2's node x (screen 113); its y stays stock
for a_ in MAIN_ICONS:                            # the main title's icons: at their stock data ROM y (screen 75 in the moved panel)
    assert u32(a_) == 1 and struct.unpack_from('<hh', img, a_ + 8 - B)[1] == 2 and u16(a_ + 12) in (0x36, 0x4c), hex(a_)
# the main title's text boxes (main panel = root record 4 at 98,76): {0, .., x0, y0, x1, y1} panel-relative; shifted with the
# panel's other nodes below (screen y 78 kept: the bar rule's box)
MAIN_REC = 0x08e7a958
assert u32(MAIN_REC) == 0x0d and struct.unpack_from('<hh', img, MAIN_REC + 8 - B) == (98, 76), "main panel record 4"
for n_, a_ in MAIN_NODES.items():
    x0_, y0_, x1_, y1_ = struct.unpack_from('<4h', img, a_ + 8 - B)
    assert u32(a_) == 0 and (y0_ + 76, y1_ - y0_) == (BAR_Y, BAR_H), f"main text node {n_}"
    assert u32(u32(0x08e3be4c + 0x38) - DATA_RAM + 4 * n_) == a_ + DATA_RAM, f"main panel node {n_} = {a_:#x}"
# the run-time boxes: the main refresh's two FUN_08dc1426 calls set x only (stock code), so the boxes keep the data ROM y
assert img[MAIN_SET - B:MAIN_SET - B + len(MAIN_SET_CODE)] == MAIN_SET_CODE and u32(0x08dc4d18) == 0x08dc1426 and \
    u32(0x08dc4d04) == 0x0e73614c and u16(0x08dc14cc) == 0x7ae2, "the main refresh's title boxes"
assert u32(0x08e7a930) == 0x0d and struct.unpack_from('<hh', img, 0x08e7a930 + 8 - B) == (429, 76), "right-hand panel record 2"
assert struct.unpack_from('<4h', img, 0x08e397d8 + 8 - B) == (451 - 429, 2, 760 - 429, 26) and u32(0x08e397d8) == 0, "its node 0"
# OPTION B: the list panel (record 5), the right-hand panel (record 2) and the main panel (record 4) 3 rows up, every
# node but the kept ones 3 rows down (type 6, a switch group: 12 bytes, no place of its own)
def srom_(x): return x - DATA_RAM if 0x0e709f28 <= x < 0x0e709f28 + (0x08e7c0f8 - 0x08e36fcc) else x
BAR30_SHIFTED = []                               # (node, type, its y words) for the verifier / syms
for pn_, (rr_, dsc_, xy_, wh_, n_) in BAR30_PANELS.items():
    assert u32(rr_) == 0x0d and struct.unpack_from('<4h', img, rr_ + 8 - B) == xy_ and srom_(u32(rr_ + 16)) == dsc_, f"record {pn_}"
    assert struct.unpack_from('<hh', img, dsc_ + 28 - B) == wh_ and struct.unpack_from('<h', img, dsc_ + 0x3c - B)[0] == n_, \
        f"panel {pn_} descriptor"
    struct.pack_into('<h', img, rr_ + 10 - B, xy_[1] + BAR30_DY)           # origin (and clip) 3 rows up
    struct.pack_into('<h', img, dsc_ + 30 - B, wh_[1] - BAR30_DY)          # 3 rows taller: the bottom stays
    nodes_ = [srom_(u32(srom_(u32(dsc_ + 0x38)) + 4 * j)) for j in range(n_)]
    assert len(set(nodes_)) == n_
    for nd_ in nodes_:
        t_ = u32(nd_)
        if t_ == 5:                              # a container: its child is the node embedded at +8 (also in the list)
            assert nd_ + 8 in nodes_, hex(nd_)
            continue
        if t_ == 6:                              # a switch group (the main panel's only): {6, 1, 0 / 1}, 12 bytes, no
            assert pn_ == 4 and u32(nd_ + 4) == 1 and nd_ + 12 in nodes_, hex(nd_)   # place of its own (its next node at +12)
            continue
        assert t_ in (0, 1, 3), (hex(nd_), t_)
        ys_ = [nd_ + 10] if t_ == 1 else [nd_ + 10, nd_ + 14]   # image {x, y, id}; text / rect {x0, y0, x1, y1}
        if nd_ in BAR30_KEEP:
            assert t_ == 1
            continue
        for a_ in ys_:
            struct.pack_into('<h', img, a_ - B, struct.unpack_from('<h', img, a_ - B)[0] - BAR30_DY)
        BAR30_SHIFTED.append((nd_, t_, ys_))
    assert BAR30_PANEL_NODES[pn_] in nodes_ and all(k_ in nodes_ for k_ in {5: BAR_ICONS, 2: [], 4: MAIN_ICONS}[pn_]), pn_
assert sorted(nd_ for nd_, t_, ys_ in BAR30_SHIFTED if t_ == 0 and nd_ in MAIN_NODES.values()) == sorted(MAIN_NODES.values())
for t_, (lit_, ys_) in BAR30_TABLES.items():     # the cursor tables: + 3 (the panels' new origin)
    assert [struct.unpack_from('<h', img, t_ + 2 * k - B)[0] for k in range(7)] == ys_, hex(t_)
    assert [a_ for a_ in range(B, B + len(img) - 3, 4) if u32(a_) in (t_ + DATA_RAM, t_)] == [lit_], f"table {t_:#x}: one literal"
    for k in range(7):
        struct.pack_into('<h', img, t_ + 2 * k - B, ys_[k] - BAR30_DY)
# the panel draws' origin getter literal stays stock
assert u32(PD_LIT) == PD_FN, "the panel draws' origin getter literal: stock FUN_08d28020"
# the marquee layer at the list panel's origin (MQL_* above): the stock code it is placed by, the list panel's
# record (moved above), the node source (the list panel object) and the marquee table's literals
assert (u16(MQL_INSN), u16(MQL_X_INSN), u16(MQL_INSN - 2), u16(MQL_X_INSN - 4), u16(MQL_INSN + 2)) == \
    (MQL_STOCK, MQL_X, 0x85ad, 0x85ac, 0x6603), "FUN_08dbfd24: mov.w @(24,r10),r0 / add #98,r0 .. mov.w @(26,r10),r0 / add #76,r0 / mov r0,r6"
assert u32(0x08dbfeea) >> 16 == 0x0f56 and u16(0x08dbfeea) >> 8 == 0xd1 and u32((0x08dbfeea & ~3) + 4 + 4 * (u16(0x08dbfeea) & 0xff)) == 0x08c2d510, \
    "the layer create call FUN_08c2d510"
assert struct.unpack_from('<hh', img, BAR30_PANELS[5][0] + 8 - B) == (98, 76 + BAR30_DY) and MQL_NEW == 0x7049, "the list panel at (98, 73)"
assert u32(MQL_OBJ_LIT) == MQL_LIST_OBJ and [a_ for a_ in range(B, B + len(img) - 3, 4) if u32(a_) == MQL_TAB] == MQL_TAB_LITS, \
    "the marquee nodes: the list panel object's; the marquee table's 7 literals"
assert [a_ for a_ in range(0x08b00000, 0x08e1f000, 2) if u16(a_) & 0xf0ff == 0x704c and
        any(u16(b_) & 0xf0ff == 0x7062 for b_ in range(a_ - 40, a_ + 40, 2))] == [MQL_INSN], "the only add #98 / add #76 pair"
struct.pack_into('<H', img, MQL_INSN - B, MQL_NEW)
# the main title bar: column 2 of the bar-image table -> our ids; our accessor in front of the previous one
for k in range(MB_NROW):
    struct.pack_into('<H', img, MB_TAB + 12 * k + 2 * MB_COL - B, MB_ID0 + k)
put32(ACC_LIT, L['mb_lookup'])
put32(TTL_LIT, L['fh_ttl'])                     # the title line drawer's icon getter call -> fh_ttl (open folder for type 1)
open(sys.argv[2], 'wb').write(img)
print(f"font: code {CODE:#x}..{CODE + len(code):#x}, MK2 font 0 {FONT:#x}, area to {AREA_END:#x}; {len(LATIN)} language "
      f"sets on the MK2 font; 【 】 the MK2's, other CJK codes the 700's glyphs; main title bar 30 rows (ids {MB_ID0:#x}.., "
      f"slot {MB_SLOT:#x}, lookup {L['mb_lookup']:#x} in front of {MB_ACC_PREV:#x}); option B: list / browse / menu bars 30 rows "
      f"at y 73 (list slot {LB_SLOT:#x}, panel slot {PB_SLOT:#x}, Filter reserve {FILTER_RESERVE:#x}); main bar at y 73 too (T5-9); "
      f"marquee layer y node + {76 + BAR30_DY} (T5-10)")
print("sha256", hashlib.sha256(img).hexdigest())
json.dump({'labels': L, 'CODE': CODE, 'TABS': TABS, 'EXPT': EXPT, 'COVT': COVT, 'FONT': FONT,
           'FONT_SIZE': len(font), 'BRK_KS': BRK_KS, 'STAR_KS': STAR_KS, 'STAR_JIS': STAR_JIS, 'AREA': AREA, 'AREA_END': AREA_END, 'SLOT': SLOT, 'LATIN': LATIN,
           'SLOTS': SLOTS, 'MEMCPY': MEMCPY, 'FMT3_GLYPH': FMT3_GLYPH, 'FMT3_METRICS': FMT3_METRICS, 'GETTER': GETTER,
           'WRITER16': WRITER16, 'COVER_DARK': COVER_DARK, 'COVER_LIGHT': COVER_LIGHT, 'GRAD': GRADT, 'GRAD_ROWS': GRAD_ROWS, 'DRAW': DRAW, 'DRAW_LITS': DRAW_LITS, 'CLIP_UP': CLIP_UP, 'CLIP_DOWN': CLIP_DOWN,
           'MK2_CELL': MK2_CELL, 'BAR': [BAR_Y, BAR_H, BAR_DY, BAR_GROW], 'BAR_CLIP_DY': BAR_CLIP_DY, 'BAR_ICONS': BAR_ICONS, 'BAR_ICON_X': [BAR_ICON_X_STOCK, BAR_ICON_X], 'MAIN_ICONS': MAIN_ICONS,
           'MAIN_NODES': list(MAIN_NODES.values()), 'MB_ID0': MB_ID0, 'MB_NROW': MB_NROW, 'MB_TAB': MB_TAB,
           'MB_COL': MB_COL, 'MB_ROWS': MB_ROWS, 'MB_SPLIT': MB_SPLIT, 'MB_WH': [MB_W, MB_H], 'MB_SLOT': MB_SLOT, 'MB_SZ': MB_SZ,
           'MB_SET1': [SET1_LO, SET1_HI], 'MB_STOCK': MB_STOCK, 'MB_SRC_IDS': MB_SRC_IDS, 'MB_SRC': MB_SRC, 'MB_SEGS': list(MB_SEGS),
           'MB_REC': MB_REC, 'MB_LAST': MB_LAST, 'MB_CODE': MB_CODE, 'MB_ACC_PREV': MB_ACC_PREV, 'MB_EXPECT': MB_EXPECT,
           'ACC_LIT': ACC_LIT, 'MB_DESC': MB_DESC,
           'BAR30_NODES': {hex(k_): list(v_) for k_, v_ in BAR30_NODES.items()}, 'BAR30_DY': BAR30_DY, 'BAR30_ROWS': BAR30_ROWS,
           'BAR30_PANELS': {str(k_): [v_[0], v_[1], list(v_[2]), list(v_[3]), v_[4]] for k_, v_ in BAR30_PANELS.items()},
           'BAR30_KEEP': sorted(BAR30_KEEP), 'BAR30_SHIFTED': BAR30_SHIFTED,
           'BAR30_TABLES': {hex(k_): [v_[0], v_[1]] for k_, v_ in BAR30_TABLES.items()},
           'LIST_IDS': LIST_IDS, 'LIST_ROWS': LIST_ROWS, 'LB_SLOT': LB_SLOT, 'LB_SZ': LB_SZ, 'LB_REC': LB_REC, 'LB_DESC': LB_DESC,
           'LB_LAST': LB_LAST, 'LB_SRC': LB_SRC, 'LB_SEGS': list(LB_SEGS), 'LB_EXPECT': LB_EXPECT,
           'PANEL_ID': PANEL_ID, 'PANEL_ROWS': PANEL_ROWS, 'PB_WH': [P_W, P_H], 'PB_SLOT': PB_SLOT, 'PB_SZ': PB_SZ,
           'PB_REC': PB_REC, 'PB_DESC': PB_DESC, 'PB_LAST': PB_LAST, 'PB_SEGS': list(PB_SEGS), 'PB_EXPECT': PB_EXPECT,
           'FILTER_RESERVE': [FILTER_RESERVE, MB_SZ],
           'PD': [PD_LIT, PD_FN], 'BAR30_PANEL_NODES': {str(k_): v_ for k_, v_ in BAR30_PANEL_NODES.items()},
           'MQL': {'INSN': MQL_INSN, 'STOCK': MQL_STOCK, 'NEW': MQL_NEW, 'X_INSN': MQL_X_INSN, 'X': MQL_X, 'LIST_OBJ': MQL_LIST_OBJ,
                   'OBJ_LIT': MQL_OBJ_LIT, 'TAB': MQL_TAB, 'TAB_LITS': MQL_TAB_LITS},
           'BRKT': BRKT, 'TINT': TINTT, 'TINT_ROWS': TINT_ROWS, 'TINT_DEF': [DEF_ROW, DEF_BOX], 'BRK_W': BRK_W, 'BRK_H': BRK_H, 'BRK_ROW': BRK_ROW, 'REMAP': REMAP,
           'BASE_ROWS': BASE_ROWS, 'HALO': [[f[0], f[1], f[3]] for f in FALLBACK], 'ALIAS': ALIAS, 'ALIAS_MASK': ALIAS_MASK, 'MQ_KEY': MQ_KEY,
           'MQ_ROW': MQ_ROW,
           'FH': {'CODE': FH_CODE, 'LIT': TTL_LIT, 'FN': TTL_FN, 'ENTRY': TTL_ENTRY, 'TAB': HDR_TAB, 'SEQ': TTL_SEQ,
                  'SEQ_END': TTL_SEQ + len(TTL_SEQ_CODE), 'FN_END': TTL_FN + len(TTL_FN_CODE), 'FOLDER': FOLDER_T, 'OPEN': OPEN_T}},
          open(sys.argv[2] + '.syms.json', 'w'))
