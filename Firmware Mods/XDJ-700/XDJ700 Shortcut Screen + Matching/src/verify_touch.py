#!/usr/bin/env python3
"""Verify stage 4's touch handling in the SH-4 emulator (the build's own code, the firmware calls stubbed):
* sc_touch (on the touch handler's literal): outside UI mode 10 every call goes to the previous handler unchanged; in
  UI mode 10 a touch that starts above the info bar is ours (the stock region held dead) and its tile is the pending
  action at once, as on the MK2 (a tile is a key press there; its handlers act on the press: settings, MY SETTINGS LOAD
  and TRACK all act at touch-down); a launcher stays pressed while the finger is on it, a setting never
  looks pressed; the release does nothing more; a touch that starts on the info bar goes to the previous handler;
* the refresh (sc_enter): the pending action first, then each tile's button group = selected (WAVEFORM COLOR: the
  option a tap asked for until the device byte has it, else the byte) + pressed (launchers), set through
  SETGROUP(panel, group node, state) only when it changes, so a tap is drawn in one step; WAVEFORM COLOR BLUE / RGB /
  3BAND calls the stock setter FUN_08cfac26(player, USB, 1 | 3 | 4) when the stick is ready, else sets the device byte;
  with the Colored Waveforms stage in the image (syms WC_SET) through its wc_set, which then waits (task
  delay, 2 ms, at most 25 times) until the settings task has applied the value and packs the settings record (the
  colour's flash copy): the pack sees the new colour; never applied: 25 delays, then the pack (what the byte says);
  without the stage: no pack;
* the quick settings (PHASE METER TYPE 1 / 2, HOT CUE AUTO LOAD ON / SETTINGS / OFF, QUANTIZE BEAT VALUE 1/8 .. 1): the
  selected tile follows the Tweaks stage's variable (PHASE METER: only with its valid byte), a tap writes the tile's value
  (+ the valid byte) and runs the settings record packer FUN_08d69b92; without the stages (stock app) a word of its own;
* the launchers: idle while they can't act (no stick; LOAD: MY SETTINGS not loadable), LOAD / SAVE shown disabled (state
  2) then, the browse jumps not (their disabled art is not stored); taps: MY SETTINGS
  LOAD / SAVE posters (this player, USB), SEARCH = SETMODE(2) + GO_SEARCH_CATEGORY, TRACK / PLAYLIST / MATCHING the
  same with the category 4 / 5 / 26 in JKIND (which jreq takes; put back to 18 after 300 ms if it doesn't), nothing on
  a disabled one; the media name "USB" / "Not Loaded." (as the MK2) when the stick comes or
  goes, and line 2 (node 0x34) the stick's name from the media table getter FUN_08cf490a(0, USB)
  + 0 ("" without a stick), set only when it differs, at most NAME_MAX characters;
* the category jump: jreq = FUN_08db0784 with the category from JKIND (one shot), kconv / lbuild = the database task's
  type-13 handler accepting TRACK / PLAYLIST / MATCHING and building their list (the literals redirected);
* the media badge: node 0x35 shows this player's number as on the MK2, through SETIMAGE
  (FUN_08db7b58, the MK2's FUN_09523e26) with the MK2 badge of player 1..4, only when the number changes; the number
  as the stock getter FUN_08cf9520 derives it (SET+0x9c on the LINK -> SET+0xa0, else UTILITY PLAYER No. SET+0x04, AUTO
  -> SET+0xa0); any other number "1"; player 1 never calls it (the record's own "1"); every combination of the three
  words against that model; an opening keeps it (the node keeps its image);
* opening the screen (sc_open) resets the touch state and makes the next refresh set every tile.
* (syms GREY = GREY_MK2=1) the XDJ-1000MK2's page context and enable rules: the context =
  CTXV +2 / +3 (player, slot; picked at the entry by ctx_pick - verify_ctx.py - by
  the MK2's exact rule, not from record 0: sc_open writes no CTXV byte and the browse rule reads
  the engine only, checked here once, opened from BROWSE), p0 (own number -> 0), the media record (p0, slot) +0x7e
  flag (none for p0 >= 0x45 / slot >= 6), valid = player, slot and flag; bits: WAVEFORM COLOR / PLAYHEAD = valid, flag
  1, p0 0 (own media) and FUN_08cfaa94(player, slot) == 1; LOAD = valid, not FUN_08cfa630, FUN_08cf4e7e(p0, slot);
  SAVE = valid, not FUN_08cfa630, slot >= 2, FUN_08cf8e60(p0), not FUN_08cf51b0(p0, slot); TRACK / PLAYLIST /
  SEARCH / MATCHING = flag 1 (+ the record's +0x78 / +0x80 > 0 for TRACK / PLAYLIST); disabled WAVEFORM COLOR /
  PLAYHEAD tiles in state 4 and their taps ignored, every launcher shown disabled (state 2) and idle; LOAD / SAVE post
  (p0, slot); the media name by the context ("USB" / "SD" / "Not Loaded."), line 2 = FUN_08cf490a(p0, slot), the
  badge = the context's player. In the shared flow below "stick ready" = the own USB browsed (REC0 = this player, USB,
  flag 1, counts > 0), "no stick" = no source (REC0 0).
* (syms CATS = GREY_MK2_CATS) the browse jumps by the XDJ-1000MK2's category mask too
  (MASKTAB[p0][slot], cm_bits = its FUN_0951a034): SEARCH m & 0x4000, MATCHING m & 1, TRACK m & 0x40000 and +0x78 > 0,
  PLAYLIST m & 0x10000 and +0x80 > 0, all four only with flag 1: the whole truth table (flag 0 / 1 / 2 x the 16 mask
  combinations x the counts 0 / 1 x p0 0 / 2 / 0x44 x slot 2 / 3, every other table entry and record filled with the
  opposite); the shared flow's stick = the test stick's mask 0x001FE901 (every category; the CATS=own variant: a LINK
  source has every category); the stubs and the LINK walk: verify_catmask.py.
* (syms PH_SIDE = SC_PH_PLACE=media) PLAYHEAD side by side: the tile (476,137)..(595,190) split at x
  536 (PH_MID): a tap on the right segment selects LEFT, on the left one CENTER, at any y; a tap on the segment shown
  does nothing (no wp_set / ds_write); the GREY taps (disabled, LINK peer, the PEER rule's no-ops) on a named segment.
  SC_PH_PLACE=phase (research): the stacked button, any tap toggles.
usage: verify_touch.py <patched app>     (reads <patched app>.syms.json)"""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
UISTATE, REGION = 0x0ba371d4, 0x0c0e75bc
GETNODE, SETGROUP, SETMODE = 0x08db57b4, 0x08db5858, 0x08dab058
DEVSET_COLOR, WF_SETTER, WF_READY = 0x0a8be93a, 0x08cfac26, 0x08cfaa94
LIVE_B10, WC_WAIT_LOOPS = 0x0a8d022a, 25          # wc_set's accepted test (the live USB block's byte 10) and its loops
FAKE = 0x0c900000
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


syms = json.load(open(sys.argv[1] + '.syms.json'))
img = bytearray(open(sys.argv[1], 'rb').read())
c = CPU(img)
c.ram.update({DATA_RAM + i: v for i, v in enumerate(img[DATA_ROM - B:DATA_ROM_END - B])})
log = []
TV = syms['TVARS']
tiles = syms['tiles']
G = {t[4]: i for i, t in enumerate(tiles)}       # group node -> tile index
OPT = {t[6]: i for i, t in enumerate(tiles) if t[6]}
BLUE, RGB, BAND3, PH = OPT[1], OPT[2], OPT[3], OPT[4]
TRACK = G[[tuple(s) for s in syms['node_src']].index(('mk2', 85))]
g_of = lambda i: tiles[i][4]                     # tile -> its group node
PH_WS, PH_SET = syms['PH_WS'], syms['PH_SET']
SETS, QUICK, Q0 = syms['SETTINGS'], syms['QUICK'], syms['OPT_Q0']
QT = [OPT[Q0 + k] for k in range(len(QUICK))]    # quick tile k -> tile index


def cur(name):                                   # a quick setting's value, as the refresh reads it
    var, size, flags = SETS[name]
    if size == 4:
        return c.peek32(var)
    if flags & 1 and c.rb(var + 1) != syms['PM_VALID']:
        return 0
    return c.rb(var)


L0, LAUNCH, LMASKS, LSHOW = syms['OPT_L0'], syms['LAUNCH'], syms['L_MASK'], syms['L_SHOW']
LT = {n: OPT[L0 + k] for k, n in enumerate(LAUNCH)}  # launcher name -> tile index
loadable = [0]
GREY = syms.get('GREY', False)
PTAB = 0x0a8be54c                                 # the own player number's words (q_player / FUN_08cf9520)


def own_no():
    t0, link, num = c.peek32(PTAB), c.peek32(PTAB + 0x98), c.peek32(PTAB + 0x9c)
    return num if link == 1 or t0 == 0 else t0


def avail():
    if GREY:                                     # the shared flow: "stick ready" = the own USB browsed
        v = ready[0] == 1 and own_no() != 0
        return (125 | (2 if loadable[0] == 1 else 0)) if v else 0
    return (1 if ready[0] == 1 else 0) | (2 if loadable[0] == 1 else 0)


def state(i):                                    # tile i's group state when not pressed (the model)
    o = tiles[i][6]
    if o >= L0:
        m = LMASKS[LAUNCH[o - L0]]
        return 0 if avail() & m == m or not LSHOW[LAUNCH[o - L0]] else 2
    if GREY and 1 <= o <= 4 and not avail() & 1:  # WAVEFORM COLOR / PLAYHEAD disabled
        return 4
    return int(selected(i))


def selected(i):                                 # tile i selected (the model)
    o = tiles[i][6]
    if o >= L0:
        return False
    if o >= Q0:
        n, v = QUICK[o - Q0]
        return cur(n) == v
    return {1: 1, 2: 3, 3: 4}.get(o) == c.rb(DEVSET_COLOR) or (o == 4 and c.rb(PH_WS) == 2)
ready = [0]


manual = [False]                                 # the GREY tests set REC0 / the media record themselves
REC0, MTAB = syms.get('REC0', 0), syms.get('MEDIA_TAB', 0)
CATS, MASKTAB = syms.get('CATS', '0'), syms.get('MASKTAB', 0)   # the category mask table
STICK_MASK = 0x001FE901                           # (the test stick's mask: every category of its export.pdb)


def mput(p0, slot, v):                           # MASKTAB[p0][slot]
    if MASKTAB and p0 < 0x45 and slot < 6:
        c.poke32(MASKTAB + p0 * 24 + slot * 4, v)


def mrec_at(p0, slot):
    return MTAB + p0 * 0x3fc + slot * 0xa4


def sync():                                      # the shared flow's stick <-> the MK2 context
    if not GREY or manual[0]:
        return
    on = ready[0] == 1
    c.wb(REC0 + 4, own_no() if on else 0); c.wb(REC0 + 5, 3 if on else 0)
    c.wb(syms['CTXV'] + 2, own_no() if on else 0); c.wb(syms['CTXV'] + 3, 3 if on else 0)   # (as sc_open takes it)
    m = mrec_at(0, 3)
    c.wb(m + 0x7e, 1 if on else 0); c.poke32(m + 0x78, 24 if on else 0); c.poke32(m + 0x80, 3 if on else 0)
    mput(0, 3, STICK_MASK if on else 0)          # (the mount stores it, the unmount clears it)


def run(fn, args=()):
    if fn == syms['sc_enter']:
        sync()
    c.steps = 0
    c.r[15] = 0x0fff0000
    return c.call(fn, list(args), max_steps=100_000)


def prev(cc):
    log.append(('prev', cc.r[4], cc.r[5], cc.r[6], cc.r[7])); cc.r[0] = 0


def setgroup(cc):
    log.append(('group', cc.r[4], cc.r[5] & 0xffff, cc.r[6])); cc.r[0] = 0


LABELS = {n: k for k, (n, _) in enumerate(syms['text_nodes'])}     # the browse labels' node objects
LABELOBJ = FAKE + 0x3000


def getnode(cc):
    if cc.r[4] == PANEL and (cc.r[5] & 0xffff) in LABELS:
        cc.r[0] = LABELOBJ + 0x40 * LABELS[cc.r[5] & 0xffff]
        return
    cc.r[0] = {syms['PANEL_GI']: PANEL, 0x041: DIALOG}.get(cc.r[5] & 0xffff, 0)


def wfready(cc):
    log.append(('ready', cc.r[5])); cc.r[0] = ready[0]


accept = [False]                                 # the stock setter accepted the value (it writes the live block byte)
wf_apply = [None, 0]                             # [value, task delays to go]: the settings task applies the value to the
pack_col = []                                    # device byte after that many delays (None: never); the byte per pack


setter_p = []                                    # the setter's player argument per call


def wfset(cc):
    log.append(('setter', cc.r[5], cc.r[6])); setter_p.append(cc.r[4])
    if accept[0]:
        c.write(LIVE_B10, 1, cc.r[6] & 0xff)
    cc.r[0] = 1


def setmode(cc):
    log.append(('setmode', cc.r[4])); cc.r[0] = 1


def wpset(cc):                                   # the Tweaks stage's wp_set(value): stores the option byte (and more)
    log.append(('wp_set', cc.r[4])); c.write(PH_WS, 1, cc.r[4] & 0xff); cc.r[0] = 0


def settext(cc):                                 # SetText(panel, node, UTF-16 string)
    s, a = '', cc.r[6]
    while c.read(a, 2):
        s += chr(c.read(a, 2)); a += 2
    node = cc.r[5] & 0xffff
    log.append(('text', cc.r[4], node - 0x10000 if node & 0x8000 else node, s)); cc.r[0] = 1


MREC = FAKE + 0x2000                             # the media table record of this player's USB (its name at +0)
mrec = [MREC]                                    # what FUN_08cf490a returns (0: no record)


def put_name(name):                              # the record's name field (0x40 bytes) as the media table holds it
    for k in range(0x40 // 2):
        c.write(MREC + 2 * k, 2, ord(name[k]) if k < len(name) else 0)


def mediarec(cc):                                # FUN_08cf490a(device, slot)
    log.append(('mediarec', cc.r[4], cc.r[5])); cc.r[0] = mrec[0]


def setimage(cc):                                # SETIMAGE(panel, node, image)
    node = cc.r[5] & 0xffff
    log.append(('image', cc.r[4], node - 0x10000 if node & 0x8000 else node, cc.r[6] & 0xffff)); cc.r[0] = 1


def lang2font(cc):                               # the language -> font id map (English 1 -> 0xff)
    log.append(('lang', cc.r[4])); cc.r[0] = 0xff if cc.r[4] == 1 else 0x105


def fontsel(cc):
    log.append(('font', cc.r[4])); cc.r[0] = 1


def recpack(cc):                                 # the settings record packer (writes the flash record)
    log.append(('pack',)); pack_col.append(c.rb(DEVSET_COLOR)); cc.r[0] = 0


def msloadable(cc):                              # FUN_08cf4e7e(player, slot): MY SETTINGS can be loaded
    log.append(('loadable', cc.r[4], cc.r[5])); cc.r[0] = loadable[0]


def msload(cc):
    log.append(('msload', cc.r[4], cc.r[5])); cc.r[0] = 0


def mssave(cc):
    log.append(('mssave', cc.r[4], cc.r[5])); cc.r[0] = 0


kinds, jreq_takes = [], [False]


def gosearch(cc):                                # (and the category it will carry)
    log.append(('gosearch',)); kinds.append(c.peek32(syms['JKIND'])); cc.r[0] = 1


def setmode2(cc):                                # SETMODE posts browse command 1 (MODE_CHANGE) into the one slot
    log.append(('setmode', cc.r[4])); c.poke32(syms['BCMD'], 1); cc.r[0] = 1


wake_takes = [False]


def wake(cc):                                    # set_flg(UI flag, bits): the UI task wakes (and takes the command)
    log.append(('wake', cc.r[4], cc.r[5]))
    if wake_takes[0]:
        c.poke32(syms['BCMD'], 0)
    if jreq_takes[0] and log[-2:-1] == [('gosearch',)]:
        c.poke32(syms['JKIND'], 18)              # (the receiver's jreq took the category)
    cc.r[0] = 0


def dly(cc):                                     # the task delay: meanwhile the browse task takes the command (and
    log.append(('dly', cc.r[4])); c.poke32(syms['BCMD'], 0); cc.r[0] = 0     # the settings task may apply the colour)
    if wf_apply[0] is not None:
        wf_apply[1] -= 1
        if wf_apply[1] <= 0:
            c.write(DEVSET_COLOR, 1, wf_apply[0]); wf_apply[0] = None


c.stubs.update({syms['TOUCH_PREV']: prev, SETGROUP: setgroup, GETNODE: getnode, WF_READY: wfready,
                WF_SETTER: wfset, SETMODE: setmode, syms['SETTEXT']: settext, syms['LANG2FONT']: lang2font,
                syms['FONTSEL']: fontsel, syms['REC_PACK']: recpack, syms['MS_LOADABLE']: msloadable,
                syms['MS_LOAD']: msload, syms['MS_SAVE']: mssave, syms['GO_SEARCH']: gosearch,
                syms['DLY_TSK']: dly, syms['SET_FLG']: wake, syms['SETIMAGE']: setimage,
                syms['MEDIA_REC']: mediarec})
put_name('Emulator USB')
c.poke32(syms['UI_FLAG'], 0x2a)                  # (the UI task's flag id)
busy4, savedev, prot = [0], [1], [0]             # FUN_08cfa630 / FUN_08cf8e60 / FUN_08cf51b0
if GREY:
    c.stubs.update({syms['BUSY4']: lambda cc: (log.append(('busy4',)), cc.r.__setitem__(0, busy4[0])),
                    syms['SAVE_DEV']: lambda cc: (log.append(('savedev', cc.r[4])), cc.r.__setitem__(0, savedev[0])),
                    syms['SAVE_PROT']: lambda cc: (log.append(('prot', cc.r[4], cc.r[5])), cc.r.__setitem__(0, prot[0]))})
    c.poke32(PTAB + 0x9c, 1)                     # (a player number: the context's player is this player's)
for n, (var, size, flags) in SETS.items():       # the settings as a stock record leaves them: TYPE 1 (not valid),
    c.poke32(var, 0) if size == 4 else (c.write(var, 1, 1), c.write(var + 1, 1, 0))   # rekordbox SETTING, 1 Beat
c.poke32(syms['LANGSET'] + 0x1c, 1)              # UI language: English
if PH_SET:
    c.stubs[PH_SET] = wpset
    c.write(PH_WS, 1, 1)                         # (the Tweaks stage's WS starts at CENTER)
# a fake screen stack with the panel (for the z-order step of the refresh)
PANEL, DIALOG, STACK, KIDS = FAKE, FAKE + 0x100, FAKE + 0x1000, FAKE + 0x1100
for k, o in enumerate((FAKE + 0x200, PANEL, DIALOG)):
    c.poke32(o + 8, STACK); c.poke32(KIDS + 4 * k, o)
c.poke32(STACK + 0x24, KIDS); c.write(STACK + 0x2a, 2, 3)


def tv():
    return struct.unpack('<iiii', bytes(c.rb(TV + i) for i in range(16)))


def touch(t, x, y):
    del log[:]
    c.poke32(REGION, 0x1e)
    run(syms['sc_touch'], [t, x, y, 0x0c800000])
    return list(log)


def centre(i):
    x0, y0, x1, y1 = tiles[i][:4]
    return (x0 + x1) // 2, (y0 + y1) // 2


# ---------------------------------------------------------------- routing
c.poke32(UISTATE, 1)
ev = touch(1, *centre(RGB))
check(ev == [('prev', 1, *centre(RGB), 0x0c800000)] and tv()[0] == 0, "UI mode 1: a touch goes to the previous handler unchanged")
check(touch(0, 0, 0) == [('prev', 0, 0, 0, 0x0c800000)], "UI mode 1: the release too")
c.poke32(UISTATE, 10)
ev = touch(1, *centre(RGB))
check(ev == [] and c.peek32(REGION) == 0x1d and tv()[0] == 1 and tv()[1] == -1 and tv()[3] == RGB,
      f"UI mode 10, touch on RGB (a setting): ours, region dead, RGB pending at once, nothing pressed {tv()}")
ev = touch(1, 700, 300)
check(ev == [] and c.peek32(REGION) == 0x1d and tv()[0] == 1 and tv()[3] == RGB, f"moved off it: still ours, RGB still pending {tv()}")
ev = touch(1, 700, 400)
check(ev == [] and tv()[0] == 1, "moved onto the info bar: still ours (the touch started on the panel)")
ev = touch(0, 0, 0)
check(ev == [('prev', 0, 0, 0, 0x0c800000)] and tv() == (0, -1, 0, RGB),
      f"release: the stock handler gets it, RGB still pending (for the refresh), nothing else {tv()}")
c.poke32(TV + 12, 0xffffffff)
ev = touch(1, *centre(TRACK))
check(ev == [] and tv() == (1, TRACK, 1, TRACK), f"touch on TRACK (a launcher): pending at once, pressed while held {tv()}")
touch(1, 600, 300)
check(tv()[:3] == (1, TRACK, 0), f"moved off it: not over it (its pressed look goes) {tv()}")
touch(0, 0, 0)
check(tv() == (0, -1, 0, TRACK), f"its release: nothing more (TRACK pending since the touch) {tv()}")
c.poke32(TV + 12, 0xffffffff)
touch(1, 560, 30); touch(0, 0, 0)
check(tv() == (0, -1, 0, -1), "a touch on an empty spot of the panel: nothing pending")
ev = touch(1, 675, 367)
check(ev == [('prev', 1, 675, 367, 0x0c800000)] and tv()[0] == 2, "UI mode 10, press on the info bar (SYNC): stock")
ev = touch(1, *centre(RGB))
check(ev == [('prev', 1, *centre(RGB), 0x0c800000)], "... moving onto the panel: still stock (it started on the info bar)")
ev = touch(0, 0, 0)
check(ev == [('prev', 0, 0, 0, 0x0c800000)] and tv() == (0, -1, 0, -1), "... its release: stock, nothing pending")
check(all(touch(1, *centre(i)) == [] and tv()[3] == i and tv()[1] == (i if i in LT.values() else -1) and touch(0, 0, 0)
          and tv()[3] == i for i in range(len(tiles))),
      f"every one of the {len(tiles)} tiles is hit at its centre (pending at its touch; pressed: the launchers only)")
c.poke32(TV + 12, 0xffffffff)

# ---------------------------------------------------------------- refresh
def refresh():
    del log[:]
    run(syms['sc_enter'], [5])
    return [e for e in log if e[0] == 'group']


c.write(DEVSET_COLOR, 1, 3)                      # RGB in use
ev = refresh()
texts = [e for e in log if e[0] in ('text', 'lang', 'font')]
want = [('group', PANEL, t[4], state(i)) for i, t in enumerate(tiles)]
# TW_PM_STACKED=0 (s17 syms "PM_STACKED": 0): PHASE METER TYPE 1 / TYPE 2 only, the quick tiles without it
PM_ST = syms.get('PM_STACKED', 1) != 0
_O = 1 if PM_ST else 0                           # the quick tiles after PHASE METER move by the STACKED tile
check(ev == want and [i for i in range(len(tiles)) if selected(i)] == sorted([RGB, QT[0], QT[3 + _O], QT[8 + _O]]),
      f"first refresh: every tile set; RGB, TYPE 1 (TYPE 2 stored but not valid), SETTINGS, 1 selected; PLAYHEAD CENTER "
      f"({len(ev)} groups)")
check(texts == [('lang', 1), ('font', 0xff)] + [('text', PANEL, n, s) for n, s in syms['text_nodes']] +
      [('text', PANEL, syms['MEDIA_NODE'], 'Not Loaded.'), ('text', PANEL, syms['MEDIA2_NODE'], '')] and
      [s for _, s in syms['text_nodes']] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'],
      f"first refresh: the UI language's font, SetText(panel, node, label) for the 4 browse buttons, the media name "
      f"'Not Loaded.' and an empty line 2 (no stick, as the MK2) "
      f"{[e[1:] if e[0] != 'text' else (e[2], e[3]) for e in texts]}")
if GREY:                                         # the launchers' states changed: their labels again (colour)
    check(refresh() == [] and [e[3] for e in log if e[0] == 'text'] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'],
          "(T5-2) the refresh after the launchers' states changed: the 4 browse labels set again (their colour), nothing else")
check(refresh() == [] and not [e for e in log if e[0] == 'text'], "nothing changed: no SETGROUP, no SetText")
check(not [e for e in log if e[0] == 'image'] and c.rb(syms['VARS'] + 0x18) == 0,
      "player number 0 (no number yet): the badge stays the record's \"1\", no SETIMAGE")
ready[0] = 0
touch(1, *centre(TRACK))
del log[:]
ev = refresh()
if GREY:                                         # the MK2 greys it without a context: disabled, never pressed
    check([e for e in log if e[0] in ('setter', 'msload', 'mssave', 'gosearch', 'setmode')] == [] and ev == [],
          f"TRACK touched without a source: no action, stays disabled (state 2, not pressed: the MK2's) {ev}")
    touch(0, 0, 0)
    check(refresh() == [], "... released: nothing changes")
else:
    check([e for e in log if e[0] in ('setter', 'msload', 'mssave', 'gosearch', 'setmode')] == [] and
          ev == [('group', PANEL, g_of(TRACK), 1)], f"TRACK touched without a stick: no action, pressed while held {ev}")
    touch(0, 0, 0)
    check(refresh() == [('group', PANEL, g_of(TRACK), 0)], "... released: back to normal, nothing else")
touch(1, *centre(BAND3))
del log[:]
ev = refresh()
acts = [e for e in log if e[0] in ('ready', 'setter')]
WC_SET = syms.get('WC_SET', 0)
packs = [e for e in log if e[0] in ('pack', 'dly')]
if GREY:                                         # disabled without a context (the MK2's): the tap does nothing
    check(acts == [] and packs == [] and c.rb(DEVSET_COLOR) == 3 and ev == [] and
          all(c.rb(TV + 16 + i) == 4 for i in (BLUE, RGB, BAND3, PH)),
          f"3BAND touched without a source: ignored (byte 3 kept, no setter / pack), WAVEFORM COLOR + PLAYHEAD in state 4 "
          f"{acts} {packs} {ev}")
    c.write(DEVSET_COLOR, 1, 4)                  # (the shared flow below continues from 3BAND)
    check(refresh() == [], "... the byte changed elsewhere while disabled: nothing redrawn (state 4 shows no selection)")
elif WC_SET:
    check(('ready', 3) in acts and ('setter', 3, 4) not in acts and c.rb(DEVSET_COLOR) == 4 and
          sorted(ev) == sorted([('group', PANEL, g_of(RGB), 0), ('group', PANEL, g_of(BAND3), 1)]),
          f"3BAND touched, no stick: the device byte = 4 and 3BAND selected in that same refresh, never pressed {acts} {ev}")
    check(packs == [('pack',)] and pack_col[-1:] == [4],
          f"... through the Colored Waveforms wc_set {WC_SET:#x}: no wait, the settings record packed with 3BAND (the "
          f"colour's flash copy) {packs} {pack_col}")
if not GREY and not WC_SET:
    check(('ready', 3) in acts and ('setter', 3, 4) not in acts and c.rb(DEVSET_COLOR) == 4 and
          sorted(ev) == sorted([('group', PANEL, g_of(RGB), 0), ('group', PANEL, g_of(BAND3), 1)]),
          f"3BAND touched, no stick: the device byte = 4 and 3BAND selected in that same refresh, never pressed {acts} {ev}")
    check(packs == [], f"... (no Colored Waveforms stage: no flash copy, no pack) {packs}")
touch(0, 0, 0)
check(refresh() == [], "... released: nothing changes")
ready[0] = 1
refresh()                                        # (the stick ready: SAVE etc. enabled first)
touch(1, *centre(BLUE))
del log[:]
ev = refresh()
acts = [e for e in log if e[0] in ('ready', 'setter')]
check(('setter', 3, 1) in acts and c.rb(DEVSET_COLOR) == 4 and
      sorted(ev) == sorted([('group', PANEL, g_of(BLUE), 1), ('group', PANEL, g_of(BAND3), 0)]),
      f"BLUE touched, stick ready: the stock setter (USB, 1), BLUE selected at once although the byte still says 3BAND {acts} {ev}")
if WC_SET:
    packs = [e for e in log if e[0] in ('pack', 'dly')]
    check(packs == [('pack',)], f"... the setter left the live block alone (refused): wc_set packs at once, no wait {packs}")
touch(0, 0, 0)
check(refresh() == [], "... the next refresh, byte still 3BAND: BLUE stays (the request is shown)")
c.write(DEVSET_COLOR, 1, 1)                      # (the settings task applies it)
check(refresh() == [] and c.rb(syms['WFREQ'] + 1) == 0, "the settings task applied it: nothing to redraw, the request done")
check(all(refresh() == [] for _ in range(syms['WF_HOLD'] + 2)), "... and it stays BLUE")
ready[0] = 1
touch(1, *centre(RGB)); touch(0, 0, 0)
ev = refresh()
acts = [e for e in log if e[0] == 'setter']
check(sorted(ev) == sorted([('group', PANEL, g_of(BLUE), 0), ('group', PANEL, g_of(RGB), 1)]) and acts == [('setter', 3, 3)],
      f"RGB touched: the stock setter (USB, 3), selected at once {acts} {ev}")
evs = [refresh() for _ in range(syms['WF_HOLD'] + 1)]
flat = [e for ev in evs for e in ev]
check(sorted(flat) == sorted([('group', PANEL, g_of(BLUE), 1), ('group', PANEL, g_of(RGB), 0)]),
      f"... a setter that never applies it: after WF_HOLD refreshes the tiles show the byte (BLUE) again {flat}")

# ---------------------------------------------------------------- WAVEFORM COLOR's flash copy (wc_set)
if WC_SET:
    for _ in range(syms['WF_HOLD'] + 2):
        refresh()                                # (settled: the byte's colour shown)
    old = c.rb(DEVSET_COLOR)
    accept[0], ready[0] = True, 1
    tile, val = (BAND3, 4) if old != 4 else (RGB, 3)
    wf_apply[:] = [val, 2]                       # the settings task applies it during the second task delay
    del pack_col[:]
    touch(1, *centre(tile)); touch(0, 0, 0)
    ev = refresh()
    seq = [e for e in log if e[0] in ('ready', 'setter', 'dly', 'pack')]
    seq = seq[:seq.index(('pack',)) + 1] if ('pack',) in seq else seq     # (the launchers' ready checks follow)
    check(seq == [('ready', 3)] * (2 if GREY else 1) + [('setter', 3, val), ('dly', 2), ('dly', 2), ('pack',)] and
          pack_col == [val] and   # ( GREY: q_avail's own ready check first, at the tap)
          c.rb(DEVSET_COLOR) == val and ('group', PANEL, g_of(tile), 1) in ev,
          f"stick ready, accepted, applied by the settings task after 2 task delays: wc_set waits for it, then the record "
          f"is packed with the NEW colour {val} {seq} {pack_col}")
    check(refresh() == [] and c.rb(syms['WFREQ'] + 1) == 0, "... next refresh: nothing to redraw, the request done")
    old = c.rb(DEVSET_COLOR)
    tile2, val2 = (BLUE, 1) if old != 1 else (RGB, 3)
    wf_apply[:] = [None, 0]                      # a settings task that never applies it
    del pack_col[:]
    touch(1, *centre(tile2)); touch(0, 0, 0)
    refresh()
    seq = [e for e in log if e[0] in ('setter', 'dly', 'pack')]
    check(seq == [('setter', 3, val2)] + [('dly', 2)] * WC_WAIT_LOOPS + [('pack',)] and pack_col == [old],
          f"... never applied: wc_set gives up after {WC_WAIT_LOOPS} task delays of 2 ms, then packs what the byte says "
          f"({old}) {seq[:2]}..{seq[-2:]} ({len(seq)} calls) {pack_col}")
    for _ in range(syms['WF_HOLD'] + 2):
        refresh()
    accept[0] = False; c.write(LIVE_B10, 1, 0)
    check(refresh() == [], "... after WF_HOLD refreshes the tiles show the byte again, then nothing changes")
    # a settings task that applies it only AFTER wc_set's 25 delays: the pack has the old colour and nothing packs again
    # when the byte arrives - the flash copy stays old until the next pack (accepted: the stock settings task applies the
    # block before its stick write, so only its scheduling falls in the 50 ms window; see the Shortcut findings)
    old = c.rb(DEVSET_COLOR)
    tile3, val3 = (RGB, 3) if old != 3 else (BLUE, 1)
    accept[0] = True; wf_apply[:] = [None, 0]
    del pack_col[:]
    touch(1, *centre(tile3)); touch(0, 0, 0)
    refresh()
    c.write(DEVSET_COLOR, 1, val3)               # (the settings task applies it now, late)
    ev = refresh()
    check(pack_col == [old] and ev == [] and c.rb(syms['WFREQ'] + 1) == 0 and
          not [e for e in log if e[0] == 'pack'],
          f"... applied late (after the 25 delays): the request clears without a revert, no second pack - the flash copy "
          f"keeps {old} until the next pack {pack_col} {ev}")
    for _ in range(syms['WF_HOLD'] + 2):
        refresh()
    accept[0] = False; c.write(LIVE_B10, 1, 0)
# no stick, RGB (index 1 through wc_set): the byte, then (with wc_set) the record packed with RGB
for _ in range(syms['WF_HOLD'] + 2):
    refresh()
if c.rb(DEVSET_COLOR) == 3:
    c.write(DEVSET_COLOR, 1, 1)
    for _ in range(2):
        refresh()
ready[0] = 0
del pack_col[:]
touch(1, *centre(RGB)); touch(0, 0, 0)
ev = refresh()
packs = [e for e in log if e[0] in ('setter', 'dly', 'pack')]
if GREY:                                         # no source: disabled, ignored
    check(c.rb(DEVSET_COLOR) != 3 and packs == [] and pack_col == [] and
          all(e[3] == 4 for e in ev if e[2] in (g_of(BLUE), g_of(RGB), g_of(BAND3))),
          f"RGB touched without a source: ignored (no setter, no pack, the byte kept), state 4 {packs} {ev}")
else:
    check(c.rb(DEVSET_COLOR) == 3 and ('group', PANEL, g_of(RGB), 1) in ev and
          (packs == [('pack',)] and pack_col == [3] if WC_SET else packs == []),
          f"RGB touched, no stick: the device byte = 3, RGB selected" + (", the record packed with RGB" if WC_SET else
          ", no pack (no Colored Waveforms stage)") + f" {packs} {pack_col}")
ready[0] = 1
for _ in range(syms['WF_HOLD'] + 2):
    refresh()

# ---------------------------------------------------------------- PLAYHEAD
how = f"the Tweaks stage's wp_set {PH_SET:#x}" if PH_SET else "its own byte"
PH_SIDE = syms.get('PH_SIDE', False)


def ph_xy(seg, y=None):                          # the middle of the left (CENTER) / right (LEFT) segment
    x0, y0, x1, y1 = tiles[PH][:4]
    m = syms['PH_MID'] if PH_SIDE else (x0 + x1 + 1) // 2
    return ((x0 + m - 1) // 2 if seg == 'CENTER' else (m + x1 - 1) // 2), ((y0 + y1) // 2 if y is None else y)


def ph_other():                                  # the segment not shown now (from the tile's last state: 1 = LEFT)
    return 'CENTER' if c.rb(TV + 16 + PH) == 1 else 'LEFT'


def ph_tap(xy):                                  # (the WS byte, the wp_set calls, the SETGROUPs) of one tap's refresh
    touch(1, *xy)
    del log[:]
    ev = refresh()
    sets = [e for e in log if e[0] == 'wp_set']
    touch(0, 0, 0)
    return c.rb(PH_WS), sets, ev


if PH_SIDE:
    # side by side: the right segment selects LEFT, the left one CENTER, each at once (state 1 / 0,
    # never pressed); a tap on the segment already shown does nothing (no wp_set, no SETGROUP)
    res = [ph_tap(ph_xy(sg)) for sg in ('LEFT', 'LEFT', 'CENTER', 'CENTER')]
    one = lambda v: [('wp_set', v)] if PH_SET else []
    check(res == [(2, one(2), [('group', PANEL, g_of(PH), 1)]), (2, [], []), (1, one(1), [('group', PANEL, g_of(PH), 0)]),
                  (1, [], [])] and refresh() == [],
          f"PH-B PLAYHEAD (CENTER) tapped on its right segment: LEFT through {how}, shown at once (state 1, never pressed); "
          f"again: nothing; its left segment: CENTER (state 0); again: nothing {res}")
else:
    touch(1, *centre(PH))
    del log[:]
    ev = refresh()
    sets = [e for e in log if e[0] == 'wp_set']
    check(c.rb(PH_WS) == 2 and sets == ([('wp_set', 2)] if PH_SET else []) and ev == [('group', PANEL, g_of(PH), 1)],
          f"PLAYHEAD touched (CENTER): LEFT through {how}, shown at once (state 1, never pressed) {sets} {ev}")
    touch(0, 0, 0)
    check(refresh() == [], "... released: nothing changes")
    touch(1, *centre(PH))
    del log[:]
    ev = refresh()
    sets = [e for e in log if e[0] == 'wp_set']
    check(c.rb(PH_WS) == 1 and sets == ([('wp_set', 1)] if PH_SET else []) and ev == [('group', PANEL, g_of(PH), 0)],
          f"touched again: back to CENTER (state 0) at once {sets} {ev}")
    touch(0, 0, 0)
    check(refresh() == [], "... released: nothing changes")
# the tile's place, from the image's own TILES record (not the syms): SC_PH_PLACE=media in the
# media panel right of SAVE, the place right of PHASE METER (271,63 / 271,89) is empty and a tap there does
# nothing (phase, research: the other way round, its two stacked halves (271,63 / 271,89) toggle).
# media: the tile (476,137)..(595,190) (art x 476..594), split at x 536 (PH_MID; x 476..535 = CENTER's
# columns with the separator, 536..594 = LEFT's): the taps on the edges and the split's two columns select their
# segment, at any y (the stacked halves' y split 150 / 176 means nothing here: both rows of a segment select it);
# x 595 (past the art) and the PHASE METER place do nothing
PH_PLACE = syms.get('PH_PLACE', 'phase')
check(PH_PLACE == os.environ.get('SC_PH_PLACE', 'media'), f"(2026-12-04, PH-B) the build's PLAYHEAD place {PH_PLACE} = SC_PH_PLACE's ({os.environ.get('SC_PH_PLACE', 'media')}; default media: the side-by-side button)")
ph_rec = [struct.unpack_from('<5HBB', img, syms['TILES'] + 12 * i - B) for i in range(len(tiles))]
ph_rec = [r for r in ph_rec if r[6] == 4]
want_rect = (476, 137, 595, 190) if PH_PLACE == 'media' else (238, 50, 306, 103)
check(len(ph_rec) == 1 and ph_rec[0][:4] == want_rect and list(want_rect) == list(tiles[PH][:4]) and
      (syms.get('PH_MID') == 536 if PH_PLACE == 'media' else not syms.get('PH_MID')),
      f"T5-3 / PH-B the PLAYHEAD tile (option 4) in the image's TILES: {ph_rec} (want {want_rect}, SC_PH_PLACE={PH_PLACE}), "
      f"split x {syms.get('PH_MID')}")
if PH_PLACE == 'media':
    c.write(PH_WS, 1, 1); refresh()
    seq = [((594, 189), 2, 1), ((536, 137), 2, 0), ((535, 189), 1, 1), ((476, 137), 1, 0),      # edges and the split
           ((505, 150), 1, 0), ((505, 176), 1, 0), ((565, 150), 2, 1), ((565, 176), 2, 0),      # the old y split
           ((535, 150), 1, 1), ((536, 176), 2, 1),
           ((595, 163), 2, 0), ((271, 63), 2, 0), ((271, 89), 2, 0)]                             # past the art, the old place
    res = [(xy,) + ph_tap(xy)[:2] for xy, _, _ in seq]
    ok = [r[1] for r in res] == [w for _, w, _ in seq] and \
        [len(r[2]) for r in res] == ([n for _, _, n in seq] if PH_SET else [0] * len(seq))
    check(ok, f"PH-B taps: x 536..594 LEFT, x 476..535 CENTER at any y (150 / 176 alike), the shown segment nothing, "
              f"x 595 and the old place (271,63 / 271,89) nothing{'' if ok else ' ' + str(res)}")
else:
    here, gone = ((271, 63), (271, 89)), ((510, 150), (510, 176))
    res = []
    for xy, want_ws in ((here[0], 2), (here[1], 1), (gone[0], 1), (gone[1], 1)):
        touch(1, *xy)
        del log[:]
        ev = refresh()
        res.append((xy, c.rb(PH_WS), [e for e in log if e[0] == 'wp_set'], ev))
        touch(0, 0, 0); refresh()
    ok = [r[1] for r in res] == [2, 1, 1, 1] and [len(r[2]) for r in res] == ([1, 1, 0, 0] if PH_SET else [0] * 4) and \
        res[0][3] == [('group', PANEL, g_of(PH), 1)] and res[1][3] == [('group', PANEL, g_of(PH), 0)] and res[2][3] == res[3][3] == []
    check(ok, f"T5-3 taps {here[0]} / {here[1]}: LEFT / CENTER; {gone[0]} / {gone[1]} (the media place): nothing "
              f"{'' if ok else res}")
c.write(PH_WS, 1, 1); refresh()
c.write(PH_WS, 1, 2)                             # set elsewhere (MY SETTINGS, a stick mounted): the tile follows
check(refresh() == [('group', PANEL, g_of(PH), 1)], "the option set elsewhere to LEFT: the tile follows")
c.write(PH_WS, 1, 1)
refresh()
kids = [c.peek32(KIDS + 4 * k) for k in range(3)]
check(kids == [FAKE + 0x200, PANEL, DIALOG], "the refresh keeps the panel right below the dialog panel")

# ---------------------------------------------------------------- quick settings
# PHASE METER's third tile STACKED (value 2) after TYPE 2
names = ['TYPE 1', 'TYPE 2'] + (['WAVEFORM'] if PM_ST else []) + ['ON', 'SETTINGS', 'OFF', '1/8', '1/4', '1/2', '1']
tw = [k for k, v in syms['TW'].items() if v]
print(f"  (quick settings: {'the Tweaks stages ' + ', '.join(tw) if tw else 'own words, no Tweaks stages'})")
if PM_ST:
    check(len(QT) == 10 and [tiles[i][1] for i in QT] == [50] * 3 + [137] * 3 + [228] * 4 and
          [tuple(QUICK[tiles[i][6] - Q0]) for i in QT[:3]] == [('PMS', 0), ('PMS', 1), ('PMS', 2)],
          "10 quick tiles in 3 rows (PHASE METER TYPE 1 / TYPE 2 / STACKED)")
else:
    check(len(QT) == 9 and [tiles[i][1] for i in QT] == [50] * 2 + [137] * 3 + [228] * 4 and
          [tuple(QUICK[tiles[i][6] - Q0]) for i in QT[:2]] == [('PMS', 0), ('PMS', 1)] and
          [tuple(q) for q in QUICK if q[0] == 'PMS'] == [('PMS', 0), ('PMS', 1)],
          "(TW_PM_STACKED=0) 9 quick tiles in 3 rows, PHASE METER TYPE 1 / TYPE 2 only (no ('PMS', 2) option)")
for k in ((1, 2, 0, 5, 3, 4, 6, 7, 8, 9, 6) if PM_ST else (1, 0, 4, 2, 3, 5, 6, 7, 8, 5)):
    n, v = QUICK[k]
    var, size, flags = SETS[n]
    i = QT[k]
    touch(1, *centre(i))
    del log[:]
    st = refresh()
    packs = [e for e in log if e[0] == 'pack']
    valid = c.rb(var + 1) == syms['PM_VALID'] if flags & 1 else True
    check(cur(n) == v and valid and packs == ([('pack',)] if flags & 2 else []),
          f"{names[k]} touched: {n} = {v}{' (+ valid byte)' if flags & 1 else ''}"
          f"{', the record packed' if flags & 2 else ', own word'} {packs}")
    sib = [j for j in QT if QUICK[tiles[j][6] - Q0][0] == n]
    check(all(c.rb(TV + 16 + j) == (1 if j == i else 0) for j in sib) and [j for j in sib if selected(j)] == [i] and
          all(e[3] in (0, 1) for e in st), f"... the same refresh: {names[k]} selected, its row's others not, nothing pressed {st}")
    touch(0, 0, 0)
    check(refresh() == [], f"... released: nothing changes")
var = SETS['QV'][0]
c.poke32(var, 2)                                 # set elsewhere (UTILITY, MY SETTINGS LOAD): the tiles follow
st = refresh()
check(st == [('group', PANEL, g_of(QT[5 + _O]), 0), ('group', PANEL, g_of(QT[6 + _O]), 1)], f"QUANTIZE set elsewhere to 1/4: follows {st}")
if SETS['PMS'][2] & 1:
    c.write(SETS['PMS'][0], 1, 1)                # TYPE 2 stored and valid ...
    refresh()
    c.write(SETS['PMS'][0] + 1, 1, 0)            # ... then the valid byte gone: TYPE 1
    st = refresh()
    check(st == [('group', PANEL, g_of(QT[0]), 1), ('group', PANEL, g_of(QT[1]), 0)], f"PHASE METER not valid: TYPE 1 {st}")
    if PM_ST:
        c.write(SETS['PMS'][0], 1, 2)            # STACKED stored and valid: the third tile
        c.write(SETS['PMS'][0] + 1, 1, syms['PM_VALID'])
        st = refresh()
        check(st == [('group', PANEL, g_of(QT[0]), 0), ('group', PANEL, g_of(QT[2]), 1)], f"PHASE METER STACKED set elsewhere: follows {st}")
        c.write(SETS['PMS'][0] + 1, 1, 0)        # ... not valid: TYPE 1
        st = refresh()
        check(st == [('group', PANEL, g_of(QT[0]), 1), ('group', PANEL, g_of(QT[2]), 0)], f"STACKED not valid: TYPE 1 {st}")

# ---------------------------------------------------------------- launchers + media name
def lstates():
    return {n: c.rb(TV + 16 + i) for n, i in LT.items()}


def launch(name):
    touch(1, *centre(LT[name])); touch(0, 0, 0)
    del log[:]
    refresh()
    return [e for e in log if e[0] in ('msload', 'mssave', 'gosearch', 'setmode')]


check(len(LT) == 6 and [list(tiles[LT[n]][:2]) for n in ('LOAD', 'SAVE')] == [[328, 137], [402, 137]] and
      [tiles[LT[n]][1] for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')] == [32, 96, 160, 224], "the 6 launcher tiles")
ready[0], loadable[0] = 1, 0
refresh()
check(lstates() == dict(LOAD=2, SAVE=0, TRACK=0, PLAYLIST=0, SEARCH=0, MATCHING=0),
      f"stick ready, MY SETTINGS not loadable: all but LOAD enabled {lstates()}")
ready[0] = 0
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
check(names == [('text', PANEL, syms['MEDIA_NODE'], 'Not Loaded.'), ('text', PANEL, syms['MEDIA2_NODE'], '')] and
      [lstates()[n] for n in ('SAVE', 'TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')] == ([2] * 5 if GREY else [2, 0, 0, 0, 0]) and
      not [e for e in log if e[0] == 'mediarec'],
      f"stick gone: the media name 'Not Loaded.' (T3vis #13), line 2 '' (T3vis #11), SAVE disabled, the browse jumps "
      f"{'disabled too (T5-2, the MK2)' if GREY else 'not shown so'} {names} {lstates()}")
for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'):
    check(launch(n) == [] and c.peek32(syms['JKIND']) == 18, f"{n} tapped without a stick: nothing")
ready[0] = 1
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
check(names == [('text', PANEL, syms['MEDIA_NODE'], 'USB'), ('text', PANEL, syms['MEDIA2_NODE'], 'Emulator USB')] and
      ('mediarec', 0, syms['USB_SLOT']) in log,
      f"stick back: the media name 'USB', line 2 the stick's name from FUN_08cf490a(0, USB) (T3vis #11) {names}")
del log[:]
refresh()
if GREY:                                         # the labels after the launchers came back
    check([e[3] for e in log if e[0] == 'text'] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'], "(T5-2) the next refresh: the 4 browse labels again (colour)")
    del log[:]
    refresh()
check(not [e for e in log if e[0] == 'text'] and ('mediarec', 0, syms['USB_SLOT']) in log,
      "no change: no SetText (the name compared each refresh)")
# line 2 follows the media table's name
put_name('Other Stick')
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
check(names == [('text', PANEL, syms['MEDIA2_NODE'], 'Other Stick')], f"the name changes while ready: line 2 only {names}")
put_name('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')    # (a full field, no end in it: the copy ends after NAME_MAX)
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
check(syms['NAME_MAX'] == 32 and names == [('text', PANEL, syms['MEDIA2_NODE'], 'ABCDEFGHIJKLMNOPQRSTUVWXYZ012345')],
      f"a name filling the field: its first NAME_MAX characters {names}")
del log[:]
refresh()
check(not [e for e in log if e[0] == 'text'], "... and then no change: no SetText")
mrec[0] = 0
put_name('Emulator USB')
del log[:]
refresh()
check(not [e for e in log if e[0] == 'text'], "no media record (getter 0): nothing set")
mrec[0] = MREC
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
check(names == [('text', PANEL, syms['MEDIA2_NODE'], 'Emulator USB')], f"record back: line 2 set again {names}")
put_name('')
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
check(names == [('text', PANEL, syms['MEDIA2_NODE'], '')], f"an empty name (record cleared): line 2 empty {names}")
put_name('Emulator USB')
refresh()
ready[0] = 0
refresh()
ready[0] = 1
del log[:]
refresh()
names = [e for e in log if e[0] == 'text']
if GREY:                                         # the 4 labels first (the launchers' states changed one refresh ago)
    check([e[3] for e in names[:4]] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'], f"(T5-2) out and back in: the 4 labels set again first {names[:4]}")
    names = names[4:]
check(names == [('text', PANEL, syms['MEDIA_NODE'], 'USB'), ('text', PANEL, syms['MEDIA2_NODE'], 'Emulator USB')],
      f"out and back in with the same stick: its name set again {names}")
del log[:]
refresh()
saved_stubs = dict(c.stubs)
del c.stubs[syms['MEDIA_REC']]                   # the stock getter itself: this player's USB record
r0 = run(syms['MEDIA_REC'], [0, syms['USB_SLOT']])
c.stubs.update(saved_stubs)
check(r0 == 0x0a8be6b4 + syms['USB_SLOT'] * 0xa4, f"FUN_08cf490a(0, USB) = 0x0a8be6b4 + 3 * 0xa4 {r0:#x}")
check(launch('LOAD') == [] and lstates()['LOAD'] == 2, "LOAD tapped while disabled: nothing")
check(launch('SAVE') == [('mssave', 0, 3)], "SAVE: the MY SETTINGS SAVE poster (this player, USB)")
loadable[0] = 1
refresh()
check(lstates()['LOAD'] == 0, "MY SETTINGS loadable: LOAD enabled")
touch(1, *centre(LT['LOAD']))
del log[:]
ev = refresh()
check([e for e in log if e[0] in ('msload', 'mssave', 'gosearch', 'setmode')] == [('msload', 0, 3)] and
      ev == [('group', PANEL, g_of(LT['LOAD']), 1)],
      f"LOAD touched: the MY SETTINGS LOAD poster (this player, USB) at once, LOAD pressed while held (the MK2's) {ev}")
touch(0, 0, 0)
del log[:]
ev = refresh()
check([e for e in log if e[0] in ('msload', 'mssave', 'gosearch', 'setmode')] == [] and
      ev == [('group', PANEL, g_of(LT['LOAD']), 0)], f"LOAD released: no second load, back to normal {ev}")
c.stubs[SETMODE] = setmode2
touch(1, *centre(LT['SEARCH'])); touch(0, 0, 0)
del log[:]
refresh()
ev = [e for e in log if e[0] in ('setmode', 'dly', 'gosearch', 'wake')]
W = ('wake', 0x2a, syms['UI_WAKE'])
check(ev == [('setmode', 2), W, ('dly', 10), ('gosearch',), W],
      f"SEARCH: browse (SETMODE 2) + wake the UI task, wait until it took it, GO_SEARCH_CATEGORY + wake {ev}")
c.poke32(syms['BCMD'], 0); c.stubs[SETMODE] = lambda cc: (log.append(('setmode', cc.r[4])), setattr(cc, 'r', cc.r))
touch(1, *centre(LT['SEARCH'])); touch(0, 0, 0)
del log[:]
refresh()
ev = [e for e in log if e[0] in ('setmode', 'dly', 'gosearch', 'wake')]
check(ev == [('setmode', 2), W, ('gosearch',), W], f"... the slot already empty: no wait {ev}")
c.stubs[SETMODE] = setmode2; wake_takes[0] = True
touch(1, *centre(LT['SEARCH'])); touch(0, 0, 0)
del log[:]
refresh()
ev = [e for e in log if e[0] in ('setmode', 'dly', 'gosearch', 'wake')]
check(ev == [('setmode', 2), W, ('gosearch',), W], f"... the UI task takes it at once: no wait {ev}")
wake_takes[0] = False
c.stubs[SETMODE] = setmode
check(kinds == [18, 18, 18] and c.peek32(syms['JKIND']) == 18, f"SEARCH carries the category SEARCH (18) {kinds}")
c.poke32(syms['BCMD'], 0); jreq_takes[0] = True
for n, k in (('TRACK', 4), ('PLAYLIST', 5), ('MATCHING', 26)):
    del kinds[:]
    touch(1, *centre(LT[n])); touch(0, 0, 0)
    del log[:]
    refresh()
    ev = [e for e in log if e[0] in ('setmode', 'dly', 'gosearch', 'wake')]
    check(ev == [('setmode', 2), W, ('gosearch',), W] and kinds == [k] and c.peek32(syms['JKIND']) == 18,
          f"{n}: as SEARCH with the category {k}, which jreq takes {ev} {kinds}")
jreq_takes[0] = False
del kinds[:]
touch(1, *centre(LT['TRACK'])); touch(0, 0, 0)
del log[:]
refresh()
ev = [e for e in log if e[0] in ('setmode', 'dly', 'gosearch', 'wake')]
check(ev == [('setmode', 2), W, ('gosearch',), W] + [('dly', 10)] * 30 and kinds == [4] and
      c.peek32(syms['JKIND']) == 18, f"TRACK, GO_SEARCH_CATEGORY not taken: SEARCH back after 300 ms {len(ev)}")
loadable[0] = 0

# ---------------------------------------------------------------- the media badge
PTAB, VB = 0x0a8be54c, syms['VARS'] + 0x18     # SET+0x04 (PLAYER No.), +0x98 = SET+0x9c (on the LINK), +0x9c = SET+0xa0
BADGES, BNODE = syms['BADGES'], syms['BADGE_NODE']
check(len(BADGES) == 4 and syms['BADGE_SRC'] == [0xfe, 0x101, 0x104, 0x107] and syms['SETIMAGE'] == 0x08db7b58 and
      BNODE == [tuple(s_) for s_ in syms['node_src']].index(('mk2', 0x35)) and len(set(BADGES)) == 4 and
      BADGES[1:] == list(range(syms['CMAX'] - 3, syms['CMAX'])) and
      [r[2] for r in syms['remap'] if (r[0], r[1]) == ('mk2', 0xfe)] == [BADGES[0]],
      f"the badges: the MK2's 0xfe (node 0x35's own) / 0x101 / 0x104 / 0x107 as ids {[hex(b) for b in BADGES]} (the last "
      f"three ids), node {BNODE}, SETIMAGE {syms['SETIMAGE']:#x}")


def ptab(no, link, num):
    c.poke32(PTAB, no); c.poke32(PTAB + 0x98, link); c.poke32(PTAB + 0x9c, num)


def player(no, link, num):                       # the stock getter FUN_08cf9520
    return num if link == 1 else (no if no else num)


def badge_refresh():
    del log[:]
    refresh()
    return [e for e in log if e[0] == 'image']


for name, t, n in (("AUTO, not on the LINK, number 1", (0, 0, 1), 1),
                   ("PLAYER No. 2", (2, 0, 1), 2), ("PLAYER No. 2 again", (2, 0, 1), 2),
                   ("on the LINK as player 3 (PLAYER No. 2)", (2, 1, 3), 3),
                   ("on the LINK as player 4", (0, 1, 4), 4),
                   ("AUTO, off the LINK, last number 2", (0, 0, 2), 2),
                   ("PLAYER No. 1", (1, 0, 2), 1),
                   ("PLAYER No. 3", (3, 0, 0), 3),
                   ("number 5 (no badge for it)", (5, 0, 0), 5),
                   ("number 0 (none)", (0, 0, 0), 0)):
    ptab(*t)
    prev_b = c.rb(VB)
    ev = badge_refresh()
    k = n - 1 if 1 <= n <= 4 else 0
    want = [] if k == prev_b else [('image', PANEL, BNODE, BADGES[k])]
    check(player(*t) == n and ev == want and c.rb(VB) == k,
          f"{name}: player {n} -> badge {'1234'[k]} ({'SETIMAGE ' + hex(BADGES[k]) if want else 'unchanged, no call'}) {ev}")
bad, prev_b, calls = [], c.rb(VB), 0
for no in range(6):
    for link in range(3):
        for num in range(8):
            ptab(no, link, num)
            ev = badge_refresh()
            n = player(no, link, num)
            k = n - 1 if 1 <= n <= 4 else 0
            if ev != ([] if k == prev_b else [('image', PANEL, BNODE, BADGES[k])]) or c.rb(VB) != k:
                bad.append((no, link, num, ev))
            calls += len(ev)
            prev_b = k
check(not bad and calls > 20, f"PLAYER No. 0..5 x LINK 0..2 x number 0..7 (144 refreshes): the badge of the stock getter's "
                              f"number, one SETIMAGE per change ({calls}){'' if not bad else ' bad ' + str(bad[:3])}")
ptab(0, 1, 2)
check(badge_refresh() == ([] if prev_b == 1 else [('image', PANEL, BNODE, BADGES[1])]) and badge_refresh() == [],
      "player 2 on the LINK: its badge once, then no call")

# ---------------------------------------------------------------- opening resets
c.poke32(UISTATE, 1)
touch(1, 100, 100)                               # (mode 1: not ours)
c.poke32(TV, 1); c.poke32(TV + 4, 3); c.poke32(TV + 8, 1); c.poke32(TV + 12, 5)
c.r[15] = 0x0fff0000
del log[:]
run(syms['sc_open'])
check(('setmode', 10) in log and tv() == (0, -1, 0, -1) and all(c.rb(TV + 16 + i) == 0xff for i in range(len(tiles))),
      "opening: setmode(10), the touch state reset, every tile to be set again")
c.poke32(UISTATE, 10)
del log[:]
run(syms['sc_enter'], [5])
check([e[3] for e in log if e[0] == 'text'] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING', 'USB', 'Emulator USB'],
      "the first refresh after opening sets the 4 texts, the media name and line 2 again (same stick: NAMEBUF emptied "
      "by the opening, so line 2 is redrawn under the font just selected, 2026-11-14 T3vis #11 review)")
del log[:]
run(syms['sc_enter'], [5])
if GREY:                                         # every tile set again after the opening: the labels once more
    check([e[3] for e in log if e[0] == 'text'] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'], "(T5-2) ... the next refresh: the 4 labels (colour) only")
    del log[:]
    run(syms['sc_enter'], [5])
check(not [e for e in log if e[0] == 'text'], "... and the next refresh sets no text (nothing changed)")
check(not [e for e in log if e[0] == 'image'] and c.rb(VB) == 1,
      "... but not the badge (player 2 still: the node kept its image, 2026-11-10 T2-5)")

# ---------------------------------------------------------------- the MK2's page context and enable rules
if GREY:
    manual[0] = True
    VA = syms['VARS']
    own = own_no()

    def ctx(player, slot, flag=1, tracks=24, lists=3):
        c.wb(syms['CTXV'] + 2, player); c.wb(syms['CTXV'] + 3, slot)         # (the context ctx_pick picked)
        c.wb(REC0 + 4, 0x77); c.wb(REC0 + 5, 0x77)                          # (record 0 itself: not read any more)
        pz = 0 if player == own else player
        if pz < 0x45 and slot < 6:
            m = mrec_at(pz, slot)
            c.wb(m + 0x7e, flag); c.poke32(m + 0x78, tracks); c.poke32(m + 0x80, lists)
            mput(pz, slot, STICK_MASK)           # (every category, the test stick's)

    def gref():
        del log[:]
        refresh()
        return list(log)

    def cv():                                    # CTXV {valid, player, slot, flag, p0}
        return tuple(c.rb(syms['CTXV'] + k) for k in range(1, 6))
    ready[0], loadable[0], busy4[0], savedev[0], prot[0] = 1, 1, 0, 1, 0
    ALL = 1 | 2 | 4 | 8 | 16 | 32 | 64
    for what, setup, want, wcv in (
            ('own USB', lambda: ctx(own, 3), ALL, (1, own, 3, 1, 0)),
            ('flag 2 (MK2 emulator: WAVEFORM COLOR + browse jumps grey, LOAD / SAVE not)', lambda: ctx(own, 3, flag=2),
             2 | 4, (1, own, 3, 2, 0)),
            ('no tracks', lambda: ctx(own, 3, tracks=0), ALL & ~8, None),
            ('no playlists', lambda: ctx(own, 3, lists=0), ALL & ~16, None),
            ('negative counts', lambda: ctx(own, 3, tracks=-1, lists=-5), ALL & ~24, None),
            ('FUN_08cfa630 (state 4)', lambda: (ctx(own, 3), busy4.__setitem__(0, 1)), ALL & ~6, None),
            ('FUN_08cf8e60 0', lambda: (busy4.__setitem__(0, 0), savedev.__setitem__(0, 0)), ALL & ~4, None),
            ('FUN_08cf51b0 1 (protected)', lambda: (savedev.__setitem__(0, 1), prot.__setitem__(0, 1)), ALL & ~4, None),
            ('not loadable', lambda: (prot.__setitem__(0, 0), loadable.__setitem__(0, 0)), ALL & ~2, None),
            ('not ready (FUN_08cfaa94 0)', lambda: (loadable.__setitem__(0, 1), ready.__setitem__(0, 0)), ALL & ~1, None),
            ('ready 2', lambda: ready.__setitem__(0, 2), ALL & ~1, None),
            ('a LINK player 3 USB: everything (the MK2: WAVEFORM COLOR / PLAYHEAD write its stick)',
             lambda: (ready.__setitem__(0, 1), ctx(3, 3)), ALL, (1, 3, 3, 1, 3)),
            ('player 0x45: no media record (a flag 1 planted where it would be)',
             lambda: (ctx(0x45, 3), c.wb(mrec_at(0x45, 3) + 0x7e, 1)), 0, (0, 0x45, 3, 0, 0x45)),
            ('slot 6: no media record (a flag 1 planted where it would be)',
             lambda: (ctx(3, 6), c.wb(mrec_at(3, 6) + 0x7e, 1)), 0, (0, 3, 6, 0, 3)),
            ('no player, own slot record flag 1: browse jumps only (FUN_0951a034 reads the flag alone)',
             lambda: (ctx(0, 3), c.wb(mrec_at(0, 3) + 0x7e, 1)), 8 | 16 | 32 | 64, (0, 0, 3, 1, 0)),
            ('no source at all', lambda: (ctx(0, 0), c.wb(mrec_at(0, 0) + 0x7e, 0)), 0, (0, 0, 0, 0, 0)),
            ('slot 1 (a CD) with flag 1: no SAVE (slot < 2)', lambda: ctx(own, 1), ALL & ~4, (1, own, 1, 1, 0))):
        setup()
        ev = gref()
        b = c.rb(VA + 0x16)
        okc = wcv is None or cv() == wcv
        sts = {i: c.rb(TV + 16 + i) for i in range(len(tiles))}
        wf_ok = all(sts[i] == (4 if not b & 1 else sts[i]) for i in (BLUE, RGB, BAND3, PH)) and \
            all((sts[i] == 4) == (not b & 1) for i in (BLUE, RGB, BAND3, PH))
        l_ok = all(sts[LT[n]] == (0 if b & LMASKS[n] else 2) for n in LAUNCH)
        check(b == want and okc and wf_ok and l_ok,
              f"context {what}: bits {b:#x} (want {want:#x}), CTXV {cv()}, tiles WF/PH {[sts[i] for i in (BLUE, RGB, BAND3, PH)]}"
              f" launchers {[sts[LT[n]] for n in LAUNCH]}")
    if CATS != '0':                              # the browse jumps' whole truth table
        ready[0], loadable[0], busy4[0], savedev[0], prot[0] = 1, 1, 0, 1, 0
        bad = []
        n = 0
        peer = next(v for v in (2, 3, 4) if v != own)   # (a LINK player: not this player's number)
        for p0 in (0, peer, 0x44):
            for slot in (2, 3):
                for flag in (0, 1, 2):
                    for bits in range(16):
                        m = (0x4000 if bits & 1 else 0) | (1 if bits & 2 else 0) | (0x40000 if bits & 4 else 0) | \
                            (0x10000 if bits & 8 else 0) | (0x001BA900 & ~0x54001)   # (+ other categories' bits)
                        for tr in (0, 1):
                            for pl in (0, 1):
                                for pp in (0, peer, 0x44):          # every other entry / record: the opposite
                                    for ss in range(6):
                                        if (pp, ss) != (p0, slot):
                                            mput(pp, ss, ~m & 0xffffffff)
                                            r = mrec_at(pp, ss)
                                            c.poke32(r + 0x78, 1 - tr); c.poke32(r + 0x80, 1 - pl)
                                for pp, ss in ((0, slot), (p0, 3 if slot == 2 else 2)):
                                    if (pp, ss) != (p0, slot):
                                        c.wb(mrec_at(pp, ss) + 0x7e, 1)
                                ctx(own if p0 == 0 else p0, slot, flag=flag, tracks=tr, lists=pl)
                                mput(p0, slot, m)
                                gref()
                                got = c.rb(VA + 0x16) & 0x78
                                mm = 0xffffffff if CATS == 'own' and p0 else m
                                want = 0 if flag != 1 else ((32 if mm & 0x4000 else 0) | (64 if mm & 1 else 0) |
                                                            (8 if mm & 0x40000 and tr > 0 else 0) |
                                                            (16 if mm & 0x10000 and pl > 0 else 0))
                                ls = {nm: c.rb(TV + 16 + LT[nm]) for nm in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')}
                                lok = all(ls[nm] == (0 if got & LMASKS[nm] else 2) for nm in ls)
                                n += 1
                                if got != want or not lok:
                                    bad.append((p0, slot, flag, hex(m), tr, pl, hex(got), hex(want), ls))
        check(not bad and n == 1152,
              f"(gap A) the browse jumps' truth table: {n} contexts (p0 0 / {peer} / 0x44, slot 2 / 3, flag 0 / 1 / 2, the 16 "
              f"mask combinations, TRACK / PLAYLIST counts 0 / 1; every other entry and record the opposite) = the MK2's "
              f"FUN_0951a034{' (own: a LINK source every category)' if CATS == 'own' else ''}, the launchers' states "
              f"with them {bad[:3]}")
        for pp in (0, peer, 0x44):                  # (back to the test stick everywhere)
            for ss in range(6):
                mput(pp, ss, STICK_MASK)
    # the calls: LOAD / SAVE / ready with the context's (p0 / player, slot)
    ctx(3, 3); ready[0] = 1
    ev = gref()
    check(('loadable', 3, 3) in ev and ('savedev', 3) in ev and ('prot', 3, 3) in ev and ('ready', 3) in ev,
          f"LINK player 3: FUN_08cf4e7e(3, 3), FUN_08cf8e60(3), FUN_08cf51b0(3, 3), FUN_08cfaa94(3, USB) "
          f"{[e for e in ev if e[0] in ('loadable', 'savedev', 'prot', 'ready', 'busy4')]}")
    ctx(own, 3)
    ev = gref()
    check(('loadable', 0, 3) in ev and ('savedev', 0) in ev and ('prot', 0, 3) in ev and ('ready', 3) in ev and
          [e for e in log if e[0] == 'ready'] == [('ready', 3)],
          f"own USB (player = this player's number {own}): p0 0 for FUN_08cf4e7e / FUN_08cf8e60 / FUN_08cf51b0, "
          f"FUN_08cfaa94(player, USB) {[e for e in ev if e[0] in ('loadable', 'savedev', 'prot', 'ready')]}")
    # the media name and badge follow the context
    ctx(0, 0); gref()
    ctx(3, 2)
    ev = gref()
    names = [e for e in ev if e[0] == 'text']
    check(names[:1] == [('text', PANEL, syms['MEDIA_NODE'], 'SD')] and ('mediarec', 3, 2) in ev and
          [e for e in ev if e[0] == 'image'] == [('image', PANEL, syms['BADGE_NODE'], syms['BADGES'][2])],
          f"a LINK player 3's SD: 'SD', line 2 FUN_08cf490a(3, 2), the badge of player 3 {names} "
          f"{[e for e in ev if e[0] in ('image', 'mediarec')]}")
    ctx(0, 0)
    ev = gref()
    check([e for e in ev if e[0] == 'text'] == [('text', PANEL, syms['MEDIA_NODE'], 'Not Loaded.'),
                                               ('text', PANEL, syms['MEDIA2_NODE'], '')] and
          [e for e in ev if e[0] == 'image'] == [('image', PANEL, syms['BADGE_NODE'], syms['BADGES'][own - 1])],
          f"no source: 'Not Loaded.', line 2 '', this player's badge again {[e for e in ev if e[0] in ('text', 'image')]}")
    ctx(3, 4)
    ev = gref()
    check([e for e in ev if e[0] == 'text'][:1] == [('text', PANEL, syms['MEDIA_NODE'], '')],
          "slot 4 (no USB / SD name): an empty slot name")
    # taps: disabled tiles do nothing; the launchers post with the context
    ctx(own, 3, flag=2); gref()
    ws0, b0 = c.rb(PH_WS), c.rb(DEVSET_COLOR)
    for i, nm in ((PH, 'PLAYHEAD'), (PH, 'PLAYHEAD (its other segment, PH-B)'), (BLUE, 'MONO'), (RGB, 'RGB'),
                  (BAND3, '3BAND')):             # (MONO: the BLUE tile)
        touch(1, *(ph_xy(('CENTER', 'LEFT')['other' in nm]) if i == PH else centre(i))); touch(0, 0, 0)
        ev = gref()
        check(not [e for e in ev if e[0] in ('wp_set', 'setter', 'pack', 'dly')] and c.rb(PH_WS) == ws0 and
              c.rb(DEVSET_COLOR) == b0 and c.rb(TV + 16 + i) == 4,
              f"flag 2: {nm} tapped while disabled: nothing (no setter / wp_set / pack), state 4 kept")
    for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'):
        check(launch(n) == [] and c.peek32(syms['JKIND']) == 18 and c.rb(TV + 16 + LT[n]) == 2,
              f"flag 2: {n} tapped while disabled: nothing, state 2")
    check(launch('LOAD') == [('msload', 0, 3)] and launch('SAVE') == [('mssave', 0, 3)],
          "flag 2: LOAD / SAVE still act (the MK2's), this player's USB")
    ctx(3, 3); gref()
    check(launch('LOAD') == [('msload', 3, 3)] and launch('SAVE') == [('mssave', 3, 3)],
          "a LINK player 3's USB: LOAD / SAVE post (3, USB), as the MK2's tiles and the 700's MENU popup")
    # A LINK player's media, as on the MK2: the tiles show its
    # block's bytes 10 / 13 and write its stick through the MY SETTINGS engine's PEER path, when it is usable
    PR, MG, TB, RQ, DSW = (syms[k] for k in ('PEER_ROWS', 'PEER_MAGIC', 'PEER_TABLE', 'PEER_REQ', 'DS_WRITE'))
    blk = lambda p, sl: PR + p * 0x11c + (0xf0 if sl == 2 else 0xd0)
    dsw_log = []
    if DSW:
        c.stubs[DSW] = lambda cc: (dsw_log.append((cc.r[4], cc.r[5], cc.r[6], cc.r[7])), log.append(('dsw',)),
                                   cc.r.__setitem__(0, 0))

    def peer_ok(p=3, sl=3, magic=True, addr=0x0a000003, idle=True, b10=3, b13=2):
        ctx(p, sl)
        c.poke32(blk(p, sl), MG if magic else 0); c.wb(blk(p, sl) + 10, b10); c.wb(blk(p, sl) + 13, b13)
        c.poke32(TB + p * 0x3fc, addr)
        c.poke32(RQ + 0x3c, 0xff if idle else 2); c.poke32(RQ, 0)
        ready[0] = 1
    peer_ok()
    gref(); gref()
    check(c.rb(TV + 16 + RGB) == 1 and c.rb(TV + 16 + BLUE) == 0 and c.rb(TV + 16 + PH) == 1,
          "a LINK player 3's USB: its block's byte 10 (3 = RGB) and byte 13 (2 = LEFT) shown")
    peer_ok(magic=False); gref(); gref()
    check(c.rb(TV + 16 + BLUE) == 1 and c.rb(TV + 16 + PH) == 0, "... no block (magic): BLUE / CENTER, the rows' defaults")
    peer_ok(sl=2, b10=4, b13=1); gref(); gref()
    check(c.rb(TV + 16 + BAND3) == 1 and c.rb(TV + 16 + PH) == 0, "... its SD: the block at +0xf0 (3BAND, CENTER)")
    peer_ok()
    gref()
    b0 = c.rb(DEVSET_COLOR)
    for i, code in ((BLUE, 1), (BAND3, 4)):
        del setter_p[:]
        touch(1, *centre(i)); touch(0, 0, 0)
        ev = gref()
        st = [e for e in ev if e[0] == 'setter']
        check(st == [('setter', 3, code)] and setter_p == [3] and c.rb(DEVSET_COLOR) == b0 and
              not [e for e in ev if e[0] in ('pack', 'dly', 'message')],
              f"LINK player 3's USB, {('MONO', '3BAND')[i == BAND3]} tapped: FUN_08cfac26(3, USB, {code}) (its stick), this "
              f"player's colour untouched, no pack / wait {st} {setter_p}")
    if PH_SIDE:                                  # its shown segment (LEFT): nothing
        touch(1, *ph_xy('LEFT')); touch(0, 0, 0)
        ev = gref()
        check(dsw_log == [] and not [e for e in ev if e[0] in ('wp_set', 'dsw')],
              f"PH-B LINK player 3's USB (LEFT), PLAYHEAD's LEFT segment tapped: nothing (no ds_write) {dsw_log}")
    touch(1, *ph_xy('CENTER')); touch(0, 0, 0)
    ev = gref()
    check(dsw_log == ([(3, 3, 13, 1)] if DSW else []) and not [e for e in ev if e[0] == 'wp_set'],
          f"LINK player 3's USB (LEFT), PLAYHEAD{' (its CENTER segment)' if PH_SIDE else ''} tapped: ds_write(3, USB, 13, 1 "
          f"CENTER) {'' if DSW else '(no ds_write: nothing)'} {dsw_log}")
    for what, kw in (('no block (magic)', dict(magic=False)), ('no address', dict(addr=0)),
                     ('settings request busy', dict(idle=False)), ('a CD slot (1)', dict(sl=1))):
        peer_ok(**kw); gref()
        del dsw_log[:]; del setter_p[:]
        for i in (RGB, PH):                      # (PLAYHEAD's segment not shown, so the tap does try a write)
            touch(1, *(ph_xy(ph_other()) if i == PH else centre(i))); touch(0, 0, 0)
            ev = gref()
            check(not [e for e in ev if e[0] in ('setter', 'dsw', 'wp_set', 'pack')] and not dsw_log,
                  f"LINK player 3, {what}: {('RGB', 'PLAYHEAD')[i == PH]} tapped: a silent no-op (the rows' PEER rule)")
    peer_ok(); gref()
    c.poke32(RQ + 0x3c, 0xff)
    busy4[0] = 1; gref()
    check(launch('LOAD') == [] and launch('SAVE') == [], "FUN_08cfa630: LOAD / SAVE tapped: nothing")
    busy4[0] = 0
    ctx(own, 3); gref()
    touch(1, *ph_xy('LEFT' if ws0 == 1 else 'CENTER')); touch(0, 0, 0)
    ev = gref()
    check([e for e in ev if e[0] == 'wp_set'] == ([('wp_set', 2 if ws0 == 1 else 1)] if PH_SET else []) and
          c.rb(TV + 16 + PH) in (0, 1), f"own USB again: PLAYHEAD acts {[e for e in ev if e[0] == 'wp_set']}")
    touch(1, *ph_xy('CENTER' if ws0 == 1 else 'LEFT')); touch(0, 0, 0); gref()
    # a tap whose refresh finds the context gone (the MK2's handlers re-check): nothing
    touch(1, *centre(RGB)); touch(0, 0, 0)
    ctx(0, 0)
    ev = gref()
    check(not [e for e in ev if e[0] in ('setter', 'pack', 'dly')] and c.rb(DEVSET_COLOR) == b0,
          "RGB tapped, the source gone before the refresh: the tap re-checks, nothing")
    # sc_open does not read record 0 nor set the context (record 0 is 0 from the main screen); the context is picked at
    # the MODE_CHANGE (sc_norm's first check, return 0x08dcd75e, UISTATE still the mode left: ctx_mode -> ctx_pick) by the
    # MK2's exact rule, the browse source = the engine only (every origin / descriptor / engine case:
    # verify_ctx.py). Here: opened from BROWSE (mode 2), record 0 naming another medium than the engine's
    ctx(own, 3)                                  # (the own USB's media record, flag 1; CTXV +2 / +3 set again below)
    c.wb(REC0 + 4, 3); c.wb(REC0 + 5, 2)         # record 0: the LINK player 3's SD
    c.wb(syms['CTXV'] + 2, 0x55); c.wb(syms['CTXV'] + 3, 0x66)
    cv0 = [c.rb(syms['CTXV'] + k) for k in range(8)]
    c.poke32(UISTATE, 2); c.r[15] = 0x0fff0000
    del log[:]
    c.writes = []
    run(syms['sc_open'])
    check(('setmode', 10) in log and [c.rb(syms['CTXV'] + k) for k in range(8)] == cv0 and
          not [x for x in c.writes if syms['CTXV'] <= x[0] < syms['CTXV'] + 8],
          f"sc_open: no CTXV byte written, the context untouched (2026-12-04, audit T5-2hw) "
          f"{[c.rb(syms['CTXV'] + k) for k in range(8)]}")
    c.poke32(0x09815c08, 0x0c400000); c.poke32(0x0c400004, 1)   # the DB server's context: side 1, the own USB
    c.wb(REC0 + 4, 0); c.wb(REC0 + 5, 0)         # (the MODE_CHANGE clears record 0 before its mode check)
    c.steps = 0; c.r[15] = 0x0fff0000
    r0 = c.call(syms['sc_norm'], [10], max_steps=100_000, pr=syms['NORM1_RET'])
    check(r0 == 10 and (c.rb(syms['CTXV'] + 2), c.rb(syms['CTXV'] + 3)) == (own, 3) and c.rb(syms['CTXV']) == 2,
          f"... the MODE_CHANGE to 10 from BROWSE (sc_norm's first check): the context = the engine's source "
          f"({own}, 3) (not record 0's (3, 2)), BASE 2, mode 10 kept (2026-12-04, audit T5-2hw) "
          f"{[c.rb(syms['CTXV'] + k) for k in range(8)]}")
    c.poke32(UISTATE, 10)
    gref()
    check(cv()[:3] == (1, own, 3), f"... the refreshes keep the entry's context {cv()}")
    c.poke32(0x09815c08, 0)
    # the browse labels' colour word (+0x28): 0x1600 while the button shows disabled, 0 enabled; set again (with the
    # texts) on the refresh after a change
    lab = lambda n: c.peek32(LABELOBJ + 0x40 * LABELS[[nd for nd, t in syms['text_nodes'] if t == n][0]] + 0x28)
    ctx(own, 3, tracks=0)
    gref(); ev = gref()
    GR, WH = syms['LABEL_GREY'], syms['LABEL_WHITE']
    check((GR, WH) == (0xff414039, 0xffffffff) and [lab(n) for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')] == [GR, WH, WH, WH] and
          [e[3] for e in ev if e[0] == 'text'][:4] == ['TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING'],
          f"no tracks: TRACK's label the MK2's grey (0xff414039: R in the low byte), the others white; the 4 labels set again "
          f"{[hex(lab(n)) for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')]}")
    ev = gref()
    check(not [e for e in ev if e[0] == 'text'], "... no change: no SetText")
    ctx(own, 3, flag=2)
    gref(); gref()
    check([lab(n) for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')] == [GR] * 4, "flag 2: all 4 labels grey")
    ctx(own, 3)
    gref(); gref()
    check([lab(n) for n in ('TRACK', 'PLAYLIST', 'SEARCH', 'MATCHING')] == [WH] * 4, "enabled again: all 4 labels white")
    manual[0] = False
    ready[0], loadable[0] = 1, 0
    refresh(); refresh()

# ---------------------------------------------------------------- the category jump
u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
check((u32(syms['JREQ_LIT']), u32(syms['DB_CONV_LIT']), u32(syms['DB_BUILD_LIT'])) ==
      (syms['jreq'], syms['kconv'], syms['lbuild']), "the literals: receiver -> jreq, type-13 handler -> kconv / lbuild")
CTX = 0x0c0e7554
for kind, res in ((18, 0), (4, 0), (5, 1)):
    c.poke32(syms['JKIND'], kind); c.poke32(CTX + 16, 7)
    calls = []
    c.stubs[syms['JREQ_DB']] = lambda cc: (calls.append(('req', cc.r[4], cc.r[5], cc.r[6], cc.r[7],
                                                         *(cc.peek32(cc.r[15] + 4 * i) for i in range(3)))),
                                           cc.r.__setitem__(0, res))
    c.stubs[syms['JREQ_F1']] = lambda cc: (calls.append(('f1',)), cc.r.__setitem__(0, 0x11))
    c.stubs[syms['JREQ_F2']] = lambda cc: (calls.append(('f2',)), cc.r.__setitem__(0, 7))
    c.stubs[syms['JREQ_SHOW']] = lambda cc: (calls.append(('show', cc.r[4], cc.r[5], cc.r[6], cc.r[7])),
                                             cc.r.__setitem__(0, 0))
    r0 = run(syms['jreq'], [CTX])
    want = [('req', CTX, 13, 8, kind, 0, 0, 0)] + ([('f1',), ('f2',), ('show', CTX, 13, 0x11, 7)] if res == 0 else [])
    check(calls == want and r0 == res and c.peek32(CTX + 16) == 8 and c.peek32(syms['JKIND']) == 18,
          f"jreq, JKIND {kind}, request {'ok' if res == 0 else 'refused'}: FUN_08db083c(ctx, 13, 8, {kind}, 0, 0, 0)"
          f"{', the list shown' if res == 0 else ''}, ctx+16 counted, SEARCH back {calls}")
for conv, out in ((18, 18), (4, 18), (5, 18), (0x1a, 18), (0x19, 0x19), (2, 2)):
    c.stubs[syms['DB_CONV']] = lambda cc: cc.r.__setitem__(0, conv)
    r0 = run(syms['kconv'], [0x12])
    check(r0 == out and c.peek32(syms['KVAR']) == conv, f"kconv: category {conv:#x} -> {out:#x} (KVAR {conv:#x})")
built = []
c.stubs[syms['DB_BUILD']] = lambda cc: (built.append((cc.r[4], cc.r[5], cc.r[6], cc.r[7], cc.peek32(cc.r[15]))),
                                        cc.r.__setitem__(0, 0x55))
DBCTX = 0x0c200000                                  # (the database task's context; word 0 its list state)
for kvar, st0, st1 in ((5, 1, 2), (4, 0, 2), (26, 1, 2), (18, 1, 1), (18, 0, 0)):
    del built[:]
    c.poke32(syms['KVAR'], kvar); c.poke32(DBCTX, st0)
    c.r[15] = 0x0fff0000 - 4; c.poke32(c.r[15], 18)    # (the handler's stacked 18)
    c.steps = 0
    r0 = c.call(syms['lbuild'], [DBCTX, 0x102, 0x103, 0x104])
    check(built == [(DBCTX, 0x102, 0x103, 0x104, kvar)] and r0 == 0x55 and c.peek32(DBCTX) == st1,
          f"lbuild: FUN_08b7c628 with the 5th argument KVAR {kvar}; list state {st0} -> {c.peek32(DBCTX)} "
          f"({'2 before the build, as the MK2 (2026-11-14 T3vis #3)' if kvar != 18 else 'SEARCH: untouched'}) {built}")
print("RESULT:", "TOUCH OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
