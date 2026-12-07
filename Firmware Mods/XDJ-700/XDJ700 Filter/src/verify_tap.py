#!/usr/bin/env python3
"""Interpreter check of stage A's FILTER key logic (as the MK2: a tap only where the MK2's press filters, no armed /
waiting key).

usage: verify_tap.py <app.bin> <stage A syms.json>

Runs stage A's own code (sh4emu) with the stock routines it calls stubbed:
* the tap (`fk_long`): only on the browse screen (UI mode 2, the MK2's FUN_0951cd8a / case 0x101b: the playback
  screen, TAG LIST, INFO do nothing) and only in a track list the MK2 filters (`ft_where`, its
  FUN_09519f54: [TRACK], a playlist's, an album's, a key's tracks, one reached from search results; not under FOLDER /
  0x98 / MATCHING, not in the DISC source 3; rekordbox = source 4 is filtered as any track list): the filtered one (its
  server: `ft_src`) off, another on (the key lit);
  anywhere else (boot, the root menu, artists, a playlist folder, the search results, no library category) nothing;
* the server identity: the filter's source AND that source's block naming the same server (conn, slot) - another
  LINK player's list is not the filtered one (header, tap, load, list commands, replies); turning on while on in another
  server sends 0x3007(0) to that one (`fs_prevoff`) once the new one accepted, while its source's block still names it;
  a refusing / not ready new server leaves the old one on and the record as it was;
* the browse-reply wrapper (`fr_reply`): the stock handler always called with the same arguments and its result handed
  back; nothing is ever turned on there; while on, the key lit in the filter's source, dark in another (LINK);
* `fs_onoff`: the key's state follows the server's answer (on / off accepted, refused, server not ready);
* the header (`fd_header`): funnel and "[ n]" with the count of the list shown (its depth's list state);
* the browse task's list commands (`fb_hook`): BACK, the search, this source again (its root) turn the server's filter
  off first; another source (LINK), the cursor, a mode change, enter do not; nothing in another source;
* the literal patch, and the key's image (MENU + FILTER, image 0x36c) lit only while the funnel shows on the browse screen;
* the count "[%4d]" / "[>999]" (the MK2's); the load from a filtered list (`fl_load`) only in the filter's server; the
  INFO jump (`fu_info`): UI mode 4 / 5 with the answer 2 -> our sub 2 first (off, no list request, `fb_hook`), then the
  jump with its arguments; UPDATE_PLAY_TRACK (`fu_play`): nothing while the list shown is the filtered one;
* "the browse list is a track list" (`fu_tlist`): the stock FUN_08db10a2 run as it is, yes too for
  record 0 while the filtered list shows (an empty result keeps the track layout, no preview panel, as the MK2's);
  every other case the stock answer; BROWSE_CMD_TRACK_INFO's literal left stock."""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sh4emu import CPU

B = 0x08000000
DATA_ROM, DATA_ROM_END, DATA_RAM = 0x08e36fcc, 0x08e7c0f8, 0x0e709f28
CTXP, UISTATE, UICTX = 0x09815c08, 0x0ba371d4, 0x0c0e7554
XF, POST709, SEQF, PEND = 0x08daceb0, 0x08db083c, 0x08db0dfa, 0x08dac480
F_READY, RELIST, OFFCID = 0x08b72312, 0x08b95256, 0x08b763e2
REPLY_LIT, REPLY_STOCK = 0x08dcd3d0, 0x08dce9dc
C_SRC, C_ABORT, C_BLOCKS, C_DEPTH, C_KIND = 4, 0xc, 0x6970, 0x6998, 0x6a1e
C_STATE, ST_SRC, ST_DEPTH, ST_TYPE = 0x10c78, 0x1920, 0x218, 0x10     # list states; the root menu's entered item
TRACK, ARTIST, PLAYLIST, FOLDER, SEARCH, MATCHING = 0x83, 0x81, 0x84, 0x90, 0x91, 0xaa
GETNODE, DS_N2, SW_RESUME = 0x08db57b4, 0x0ba39a60 + 0x118a, 0x08b90d70
CTX = 0x0a000000                                # a browse context for the tests (sparse RAM)
BLOCK, CONN = 0x0a100000, 0x0a100100           # source 1 (USB)'s block {conn, slot}
BLOCK0, CONN0, CONN2 = 0x0a110000, 0x0a110100, 0x0a110200   # source 0 (LINK)'s block; another LINK player's conn
SLOT = 3
INFO_LIT, PLAY_LIT, INFO_STOCK, PLAY_STOCK = 0x08dceb68, 0x08dce858, 0x08db0128, 0x08db048a
LOAD_NEXT, LOAD_K11 = 0x08b84dee + 14, 0x08b84e1e

app = open(sys.argv[1], 'rb').read()
S = json.load(open(sys.argv[2]))
V, VARS = S['V'], S['VARS']
ok = True


def chk(c, m):
    global ok
    print(('  ok   ' if c else '  FAIL ') + m)
    ok &= bool(c)


def state(depth):                               # source 1's list state at a depth
    return CTX + C_STATE + ST_SRC + depth * ST_DEPTH


class Rig:
    def __init__(s, ctx=None, kind=0, depth=0, cat=TRACK, ui=2, arm=0, on=0, ready=1, req=0, src=1, vsrc=1,
                 vconn=None, vslot=SLOT, link_conn=CONN0):
        s.c = CPU(bytearray(app))
        s.c.r[15] = 0x0fff0000
        s.posts, s.redraw, s.prev, s.reqs = [], 0, [], []
        c = s.c
        c.poke32(CTXP, CTX if ctx else 0)
        if ctx:
            c.poke32(CTX + C_SRC, src)
            c.poke32(CTX + C_BLOCKS + 4, BLOCK)            # USB
            c.poke32(BLOCK, CONN)
            c.poke32(BLOCK + 4, SLOT)
            c.poke32(CTX + C_BLOCKS, BLOCK0)               # LINK: the player browsed there (link_conn)
            c.poke32(BLOCK0, link_conn)
            c.poke32(BLOCK0 + 4, SLOT)
            c.poke32(CTX + C_DEPTH + 4 * src, depth)
            c.write(CTX + C_KIND, 2, kind)
            c.write(CTX + C_STATE + ST_SRC * src + ST_DEPTH + ST_TYPE, 2, cat)
        c.poke32(UISTATE, ui)
        c.poke32(UICTX + 16, 7)
        if vconn is None:                                   # the filter's server: its source's (as fs_onoff records it)
            vconn = CONN if vsrc == 1 else CONN0
        for k, v in (('ARM', arm), ('ON', on), ('SRC', vsrc), ('CONN', vconn), ('SLOT', vslot)):
            c.poke32(VARS + V[k], v)

        def ret(v):
            def f(cpu): cpu.r[0] = v & 0xffffffff
            return f

        def fp_post(cpu):
            s.posts.append((cpu.r[4], cpu.r[5])); cpu.r[0] = 0

        def post709(cpu):
            s.redraw += 1; cpu.r[0] = 0

        def prev(cpu):
            s.prev.append((cpu.r[4], cpu.r[5])); cpu.r[0] = 0x1234

        def fs_req(cpu):
            s.reqs.append(cpu.r[4]); s.reqx = getattr(s, 'reqx', []) + [(cpu.r[4], cpu.peek32(VARS + V['A0']), cpu.r[10],
                                                                          cpu.r[11])]
            cpu.r[0] = req

        c.stubs.update({S['fp_post'] & 0x1fffffff: fp_post, POST709: post709, XF: ret(0), SEQF: ret(0), PEND: ret(0),
                        REPLY_STOCK: prev, F_READY: ret(ready), S['fs_req'] & 0x1fffffff: fs_req, RELIST: ret(5),
                        OFFCID: ret(0), GETNODE: ret(0)})

    def v(s, k): return s.c.peek32(VARS + V[k])


chk(struct.unpack_from('<I', app, REPLY_LIT - B)[0] == S['fr_reply'], "the browse-reply literal -> fr_reply")
chk(S['REPLY_PREV'] == REPLY_STOCK, "fr_reply calls the stock handler FUN_08dce9dc")

# ---- the tap: on only in a track list the MK2 filters, nothing anywhere else
for name, kw in (('at boot (no browse context yet)', dict()), ('on the root menu', dict(ctx=1, kind=0xfffe, depth=1)),
                 ('on the root menu, the cursor on [TRACK]', dict(ctx=1, kind=4, depth=1, cat=TRACK)),
                 ('in [ARTIST] (kind 0x63, depth 2)', dict(ctx=1, kind=0x63, depth=2, cat=ARTIST)),
                 ("in an artist's albums", dict(ctx=1, kind=0x63, depth=3, cat=ARTIST)),
                 ('in [PLAYLIST] (its folders)', dict(ctx=1, kind=0x63, depth=2, cat=PLAYLIST)),
                 ('in a playlist folder (kind 0x63, depth 3)', dict(ctx=1, kind=0x63, depth=3, cat=PLAYLIST)),
                 ('in the search results (SEARCH, depth 2, kind 0x63)', dict(ctx=1, kind=0x63, depth=2, cat=SEARCH)),
                 ("in an artist's albums reached from search results", dict(ctx=1, kind=0x63, depth=3, cat=SEARCH)),
                 ('in a folder list under FOLDER', dict(ctx=1, kind=0x63, depth=2, cat=FOLDER)),
                 ('in a track list under FOLDER', dict(ctx=1, kind=4, depth=3, cat=FOLDER)),
                 ('in a track list under 0x98', dict(ctx=1, kind=4, depth=3, cat=0x98)),
                 ('in a track list under MATCHING', dict(ctx=1, kind=4, depth=3, cat=MATCHING)),
                 ('in a track list without a library category (0x01)', dict(ctx=1, kind=4, depth=2, cat=0x01)),
                 ('in a track list, category not a menu id (0x183)', dict(ctx=1, kind=4, depth=2, cat=0x183))):
    for ui in (2, 1):
        r = Rig(ui=ui, **kw)
        r.c.call(S['fk_long'])
        r.c.call(S['fk_long'])
        chk(r.v('ARM') == 0 and r.v('ON') == 0 and not r.posts and not r.redraw,
            f"tap (twice) {name}{' (playback screen)' if ui == 1 else ''}: nothing, the key stays dark")
r = Rig(ctx=1, kind=4, depth=2, cat=TRACK, src=3, ui=2)
r.c.call(S['fk_long'])
chk(not r.posts and r.v('ARM') == 0, "tap in a track list of source 3 (the DISC source, MK2 FUN_095175ec / 700 FUN_08daff02 "
    "device 1 -> 3; the MK2's FUN_0929d476 needs source != 3): nothing")
r = Rig(ctx=1, kind=4, depth=2, cat=TRACK, src=4, ui=2)
r.c.call(S['fk_long'])
chk(r.v('ARM') == 1 and r.posts == [(1, 1)], "tap in a track list of source 4 (rekordbox, device 4 -> 4; the MK2's 5 -> 4): "
    "on, as any track list (the MK2's media gate FUN_09519ef6 is not ported: left)")
for name, kw in (('[TRACK]', dict(depth=2, cat=TRACK)), ("a playlist's tracks", dict(depth=4, cat=PLAYLIST)),
                 ("an album's tracks (ARTIST)", dict(depth=4, cat=ARTIST)), ("a key's tracks", dict(depth=3, cat=0x8b)),
                 ('a track list reached from search results', dict(depth=4, cat=SEARCH)),
                 ('a HISTORY list', dict(depth=3, cat=0x95))):
    r = Rig(ctx=1, kind=4, ui=2, **kw)
    r.c.call(S['fk_long'])
    chk(r.v('ARM') == 1 and r.posts == [(1, 1)] and r.redraw == 1 and r.c.peek32(UICTX + 16) == 8,
        f"tap in {name}, the list shown: on now (sub 1, on), the key lit, the list redrawn")
for ui, nm in ((1, 'the playback screen'), (3, 'TAG LIST'), (4, 'INFO'), (7, 'PERFORM'), (10, 'SHORTCUT')):
    for on in (0, 1):
        r = Rig(ctx=1, kind=4, depth=4, cat=PLAYLIST, ui=ui, arm=on, on=on)
        r.c.call(S['fk_long'])
        chk(r.v('ARM') == on and r.v('ON') == on and not r.posts and not r.redraw,
            f"tap in a playlist's tracks{' filtered' if on else ''}, {nm} on screen (UI mode {ui}): nothing (the MK2's "
            f"short press acts in browse state 2 only)")
r = Rig(ctx=1, kind=4, depth=4, cat=PLAYLIST, ui=2, arm=1, on=1)
r.c.call(S['fk_long'])
chk(r.v('ARM') == 0 and r.posts == [(1, 0)] and r.redraw == 1, "tap while on: off (sub 1, off), the list redrawn")
r = Rig(ctx=1, kind=0x63, depth=2, cat=PLAYLIST, ui=2, arm=1, on=1)
r.c.call(S['fk_long'])
chk(r.v('ON') == 1 and not r.posts, "tap while on, the browse list a playlist folder (not filterable): nothing (MK2: FUN_09519f54 first)")
r = Rig(ctx=1, kind=0xfffe, depth=1, src=0, vsrc=1, ui=2, on=1)
r.c.call(S['fk_long'])
chk(r.v('ON') == 1 and not r.posts, "tap while on in USB, browse on the LINK root: nothing (the USB filter kept)")
r = Rig(ctx=1, kind=4, depth=3, cat=PLAYLIST, src=0, vsrc=1, ui=2, on=1, arm=0)
r.c.call(S['fk_long'])
chk(r.posts == [(1, 1)] and r.v('ARM') == 1, "tap while on in USB, in a LINK track list: on there (sub 1, on; fs_onoff turns USB's off once LINK accepted)")
r = Rig(ctx=1, kind=4, depth=3, cat=PLAYLIST, src=0, vsrc=0, vconn=CONN2, ui=2, on=1, arm=0)
r.c.call(S['fk_long'])
chk(r.posts == [(1, 1)], "tap while on in LINK player 2's list, in player 3's list (same source, another conn): on there, not off")
r = Rig(ctx=1, kind=4, depth=3, cat=PLAYLIST, src=1, vsrc=1, vslot=2, ui=2, on=1, arm=0)
r.c.call(S['fk_long'])
chk(r.posts == [(1, 1)], "  the same conn, another slot: not the filtered one either (on there)")

# ---- the browse replies: nothing turned on; the key lit while on in the source browse shows
r = Rig(ctx=1, kind=4, depth=2, ui=2)
x = r.c.call(S['fr_reply'], (0x0c0e7000, 0x0b123450))
chk(r.prev == [(0x0c0e7000, 0x0b123450)] and x == 0x1234, "fr_reply: the stock handler with the same arguments, its result")
chk(not r.posts and r.v('ARM') == 0, "fr_reply in [TRACK], the filter off: nothing turned on (no armed key)")
for name, kw, want in (('on, browse in its source', dict(on=1, arm=0, src=1, vsrc=1), 1),
                       ('on, browse on LINK', dict(on=1, arm=1, src=0, vsrc=1), 0),
                       ('off (a tap waiting for the answer)', dict(on=0, arm=1, src=1, vsrc=1), 1),
                       ('no browse context, on', dict(on=1, arm=1, ctx=0), 0),
                       ("on in LINK player 2's, browse in player 3's (same source)", dict(on=1, arm=1, src=0, vsrc=0,
                                                                                    vconn=CONN2), 0)):
    a = dict(ctx=1, kind=4, depth=4, cat=PLAYLIST, ui=2); a.update(kw)
    r = Rig(**a)
    r.c.call(S['fr_reply'], (3, 4))
    chk(r.v('ARM') == want and not r.posts, f"fr_reply, {name}: the key {'lit' if want else 'dark'}, nothing sent")
# the playlist round trip (MK2: LINK and back keeps the USB list filtered)
r = Rig(ctx=1, kind=4, depth=4, cat=PLAYLIST, ui=2, on=1, arm=1)
r.c.poke32(CTX + C_SRC, 0)
r.c.call(S['fr_reply'], (3, 4))
a1 = r.v('ARM')
r.c.poke32(CTX + C_SRC, 1)
r.c.call(S['fr_reply'], (3, 4))
chk((a1, r.v('ARM'), r.v('ON')) == (0, 1, 1) and not r.posts, "USB filtered -> LINK (dark) -> USB: lit again, still on")

# ---- fs_onoff: the key follows the server
for name, kw, args, want in (
        ('on accepted', dict(arm=1), (1, 0), dict(ON=1, ARM=1)),
        ('off accepted (as on the way out of [TRACK])', dict(arm=1, on=1), (0, 0), dict(ON=0, ARM=0)),
        ('on refused', dict(arm=1, req=1), (1, 0), dict(ON=0, ARM=0)),
        ('off refused', dict(arm=0, on=1, req=1), (0, 0), dict(ON=1, ARM=1)),
        ('server not ready (the request dropped)', dict(arm=1, ready=0), (1, 0), dict(ON=0, ARM=1)),
        ('on, browse left the list meanwhile (not sent)', dict(arm=1, kind=0x63), (1, 0), dict(ON=0, ARM=1)),
        ("on in a playlist's tracks", dict(arm=1, depth=4, cat=PLAYLIST), (1, 0), dict(ON=1, ARM=1)),
        ('on in a track list under FOLDER (not sent)', dict(arm=1, depth=3, cat=FOLDER), (1, 0), dict(ON=0, ARM=1)),
        ('off under FOLDER (off is always sent)', dict(arm=1, on=1, depth=3, cat=FOLDER), (0, 0), dict(ON=0, ARM=0))):
    a = dict(ctx=1, kind=4, depth=2); a.update(kw)
    r = Rig(**a)
    r.c.call(S['fs_onoff'], args, max_steps=200000)
    chk(all(r.v(k) == v for k, v in want.items()), f"fs_onoff {name}: " + ', '.join(f"V_{k} {r.v(k)}" for k in want))

# ---- the header: funnel + the MK2's "[%4d]" / "[>999]" (FUN_092c64fc / FUN_09516388) with the count of the list shown
# (its depth's list state)
def mk2_count(n):
    return '[>999]' if n >= 1000 else f"[{n:4d}]"


for name, kw, want in (("a playlist's tracks (depth 4)", dict(depth=4, cat=PLAYLIST), (1, 2)),
                       ('[TRACK] (depth 2)', dict(depth=2, cat=TRACK), (1, 15)),
                       ('the list under MATCHING', dict(depth=4, cat=MATCHING), (0, 0)),
                       ('the filter off', dict(depth=4, cat=PLAYLIST, on=0), (0, 0)),
                       ('another source', dict(depth=4, cat=PLAYLIST, vsrc=2), (0, 0)),
                       ("LINK player 3's list, the filter on in player 2's", dict(depth=4, cat=PLAYLIST, src=0, vsrc=0,
                                                                                 vconn=CONN2), (0, 0)),
                       ("the filter on in LINK player 2's, its list", dict(depth=4, cat=PLAYLIST, src=0, vsrc=0), (1, 2)),
                       ('the playback screen', dict(depth=4, cat=PLAYLIST, ui=1), (0, 0))):
    a = dict(ctx=1, kind=4, ui=2, on=1); a.update(kw)
    r = Rig(**a)
    r.c.poke32(VARS + V['SHOWN'], 0xffffffff)
    for sr in (0, 1):
        r.c.poke32(CTX + C_STATE + ST_SRC * sr + 2 * ST_DEPTH, 15)
        r.c.poke32(CTX + C_STATE + ST_SRC * sr + 4 * ST_DEPTH, 2)
    r.c.call(S['fd_header'], max_steps=200000)
    txt = bytes(r.c.rb(DS_N2 + i) for i in range(12)).decode('utf-16-le')
    shown = (r.v('SHOWN'), r.v('SHOWN_N'))
    chk(shown == want and (txt == mk2_count(want[1]) if want[0] else True),
        f"header, {name}: shown {shown[0]}, count {shown[1]}" + (f", '{txt}'" if want[0] else ''))
for n in (0, 7, 24, 999, 1000, 1234, 9999, 12345):
    r = Rig(ctx=1, kind=4, ui=2, on=1, depth=2, cat=TRACK)
    r.c.poke32(VARS + V['SHOWN'], 0)                   # (hidden before: the text is made anew)
    r.c.poke32(state(2), n)
    r.c.call(S['fd_header'], max_steps=200000)
    txt = bytes(r.c.rb(DS_N2 + i) for i in range(14)).decode('utf-16-le').split('\0')[0]
    chk(txt == mk2_count(n), f"header count {n}: '{txt}' (the MK2's '{mk2_count(n)}')")

# ---- the browse task's list commands (0x709 / 1, +0x72; +0x76 a source) while the filter is on: those that leave the
# list send 0x3007(0) first (2 BACK, 13 the search, 1 this source again: its root), the others not (1 another source:
# LINK, as the MK2 keeps it; 11 the cursor, 0 a mode change, 3 enter); browse in another source: nothing
MSG = 0x0a200000
for cmd, arg, src, leaves, name in ((2, 0, 1, 1, 'BACK'), (13, 0x12, 1, 1, 'the search'), (1, 1, 1, 1, 'USB again'),
                                    (1, 0, 1, 0, 'LINK'), (11, 2, 1, 0, 'the cursor'), (0, 1, 1, 0, 'TAG LIST'),
                                    (3, 8, 1, 0, 'enter'), (2, 0, 0, 0, 'BACK on LINK'), (1, 1, 0, 0, 'USB from LINK')):
    r = Rig(ctx=1, kind=4, depth=4, cat=PLAYLIST, arm=1, on=1, src=src, vsrc=1)
    r.c.poke32(MSG + 8, 0x709)
    r.c.write(MSG + 0x70, 2, 1)
    r.c.write(MSG + 0x72, 2, cmd)
    r.c.write(MSG + 0x76, 2, arg)
    r.c.stubs[SW_RESUME] = lambda cpu: cpu.r.__setitem__(15, cpu.r[15] + 20)   # the switch's 5 displaced pushes
    r.c.call(S['fb_hook'], (MSG,), max_steps=200000)
    sent = r.reqs == [0x3007] and r.c.peek32(VARS + V['A0']) == 0
    chk(sent == bool(leaves) and r.v('ON') == 1 - leaves and (leaves or not r.reqs),
        f"list command {cmd} ({name}) with the filter on: " + ('0x3007(0) first, off' if leaves else 'nothing sent, stays on'))
for name, kw, leaves in (("BACK in LINK player 2's filtered list", dict(src=0, vsrc=0), 1),
                         ("BACK in LINK player 3's list, the filter on in player 2's", dict(src=0, vsrc=0, vconn=CONN2), 0)):
    r = Rig(ctx=1, kind=4, depth=4, cat=PLAYLIST, arm=1, on=1, **kw)
    r.c.poke32(MSG + 8, 0x709)
    r.c.write(MSG + 0x70, 2, 1)
    r.c.write(MSG + 0x72, 2, 2)
    r.c.stubs[SW_RESUME] = lambda cpu: cpu.r.__setitem__(15, cpu.r[15] + 20)
    r.c.call(S['fb_hook'], (MSG,), max_steps=200000)
    chk((r.reqs == [0x3007]) == bool(leaves) and r.v('ON') == 1 - leaves,
        f"{name}: " + ('0x3007(0) first, off' if leaves else 'nothing sent (another server), stays on'))

# ---- our request kind 0x71c to the browse task: sub 1 (on / off, the list again), sub 2 (the INFO jump: off, no list
# request, only while browse shows the filter's server)
def req71c(sub, arg, **kw):
    a = dict(ctx=1, kind=4, depth=4, cat=PLAYLIST, arm=1, on=1); a.update(kw)
    r = Rig(**a)
    relists = []
    r.c.stubs[RELIST] = lambda cpu: (relists.append(cpu.r[7]), cpu.r.__setitem__(0, 5))
    r.c.poke32(MSG + 8, 0x71c)
    r.c.write(MSG + 0x70, 2, sub)
    r.c.write(MSG + 0x72, 2, arg)
    r.c.stubs[SW_RESUME] = lambda cpu: cpu.r.__setitem__(15, cpu.r[15] + 20)
    r.c.call(S['fb_hook'], (MSG,), max_steps=300000)
    return r, relists


r, rl = req71c(2, 0)
chk(r.reqs == [0x3007] and r.c.peek32(VARS + V['A0']) == 0 and r.v('ON') == 0 and not rl,
    "sub 2 (INFO jump) with the filter on in the server browse shows: 0x3007(0), off, no list request")
r, rl = req71c(2, 0, src=0, vsrc=1)
chk(not r.reqs and r.v('ON') == 1, "sub 2 with browse in another source: nothing")
r, rl = req71c(2, 0, on=0)
chk(not r.reqs and r.v('ON') == 0, "sub 2 with the filter off: nothing")
r, rl = req71c(1, 0)
chk(r.reqs == [0x3007] and r.v('ON') == 0 and rl == [1], "sub 1 off: 0x3007(0), off, the list again (as before)")
r, rl = req71c(1, 1, on=0, arm=0)
chk(r.reqs == [0x3007] and r.v('ON') == 1 and rl == [1] and (r.v('CONN'), r.v('SLOT')) == (CONN, SLOT),
    "sub 1 on: 0x3007(1), on, the list again, its server recorded (conn, slot)")

# ---- fs_prevoff: on while on in another server -> that server off once the new one accepted, through its source's
# block while it names it
for name, kw, want in (
        ("USB on, on in a LINK list (the new server first, then the old one off)", dict(src=0, vsrc=1),
         [(0x3007, 1, BLOCK0), (0x3007, 0, BLOCK)]),
        ("LINK player 2 on, on in player 3's (its block names player 3 now: not reachable)",
         dict(src=0, vsrc=0, vconn=CONN2), [(0x3007, 1, BLOCK0)]),
        ("USB on, its block now another conn (remounted), on in LINK", dict(src=0, vsrc=1, vconn=0x0a1f0000),
         [(0x3007, 1, BLOCK0)]),
        ("on again in the filter's own server", dict(src=1, vsrc=1), [(0x3007, 1, BLOCK)])):
    a = dict(ctx=1, kind=4, depth=3, cat=PLAYLIST, on=1, arm=1); a.update(kw)
    r = Rig(**a)
    r.c.call(S['fs_onoff'], (1, 0), max_steps=300000)
    got = [(t, a0, blk) for t, a0, blk, _ in getattr(r, 'reqx', [])]
    nsrc = a['src']
    chk(got == want and r.v('ON') == 1 and r.v('SRC') == nsrc and r.v('CONN') == (CONN if nsrc == 1 else CONN0),
        f"fs_onoff on, {name}: requests {[(hex(t), a0) for t, a0, _ in got]}, the record -> source {r.v('SRC')}")

# the new server refuses / is not ready: the old one stays on and keeps the record (it must not be turned off first
# with the record still naming it on: funnel and count over an unfiltered list)
for name, req_seq, ready in (('refuses', [1], {}), ('not ready', [], {CONN0: 0})):
    r = Rig(ctx=1, kind=4, depth=3, cat=PLAYLIST, src=0, vsrc=1, on=1, arm=1)
    seq = list(req_seq); log = []
    r.c.stubs[S['fs_req'] & 0x1fffffff] = lambda cpu: (log.append((cpu.r[4], cpu.peek32(VARS + V['A0']), cpu.r[10])),
                                                         cpu.r.__setitem__(0, seq.pop(0) if seq else 0))
    r.c.stubs[F_READY] = lambda cpu: cpu.r.__setitem__(0, ready.get(cpu.r[4], 1))
    r.c.call(S['fs_onoff'], (1, 1), max_steps=300000)
    chk((0x3007, 0, BLOCK) not in log and (r.v('ON'), r.v('SRC'), r.v('CONN'), r.v('SLOT')) == (1, 1, CONN, SLOT),
        f"fs_onoff on in LINK while on in USB, LINK {name}: USB not turned off, the record still USB's "
        f"({[(hex(t), a0) for t, a0, _ in log]})")

# ---- the load from a filtered list (fl_load, entered by the load handler's jump; r15 = its frame): the item index is
# the selected track's offset in the whole list only in the filter's server
FRAME = 0x0a300000
for name, kw, mapped in (("the filter's server", dict(), 1), ("another LINK player's list", dict(src=0, vsrc=0, vconn=CONN2), 0),
                         ("the filter off", dict(on=0), 0), ("another source", dict(src=0, vsrc=1), 0)):
    a = dict(ctx=1, kind=4, depth=2, cat=TRACK, on=1); a.update(kw)
    r = Rig(**a)
    srcn = a.get('src', 1)
    blk = BLOCK if srcn == 1 else BLOCK0
    jumps = []
    r.c.stubs[OFFCID] = lambda cpu: cpu.r.__setitem__(0, 41)
    r.c.stubs[LOAD_NEXT] = lambda cpu: jumps.append('next')
    r.c.stubs[LOAD_K11] = lambda cpu: jumps.append('k11')
    LOADCTX = 0x0a320000
    for off, val in ((0x378, CTX), (0x384, 9), (0x38c, 4), (0x394, blk), (0x398, LOADCTX), (8, 3)):
        r.c.poke32(FRAME + off, val)
    r.c.poke32(LOADCTX + 32, 2)
    r.c.r[15] = FRAME
    r.c.call(S['fl_load'], max_steps=300000)
    item = r.c.peek32(FRAME + 8)
    chk(jumps == ['next'] and (item == 41) == bool(mapped) and (mapped or item == 3),
        f"load in {name}: the item {item} ({'the whole-list offset' if mapped else 'the row, as stock'})")

# ---- the INFO jump (fu_info, the literal 0x08dceb68) and UPDATE_PLAY_TRACK (fu_play, 0x08dce858)
chk(struct.unpack_from('<I', app, INFO_LIT - B)[0] == S['fu_info'] and S['INFO_PREV'] == INFO_STOCK,
    "the INFO jump literal -> fu_info, continuing at FUN_08db0128")
chk(struct.unpack_from('<I', app, PLAY_LIT - B)[0] == S['fu_play'] and S['PLAY_PREV'] == PLAY_STOCK,
    "the play-track literal -> fu_play, continuing at FUN_08db048a")
for name, kw, r6, post in (('INFO (UI 4), answer 2, filtered', dict(ui=4), 2, 1), ('UI 5, answer 2', dict(ui=5), 2, 1),
                           ('UI 4, answer 1', dict(ui=4), 1, 0), ('UI 2, answer 2', dict(ui=2), 2, 0),
                           ('UI 4, answer 2, the filter off', dict(ui=4, on=0), 2, 0),
                           ("UI 4, answer 2, on in another LINK player's", dict(ui=4, src=0, vsrc=0, vconn=CONN2), 2, 0)):
    a = dict(ctx=1, kind=4, depth=4, cat=PLAYLIST, on=1, arm=1); a.update(kw)
    r = Rig(**a)
    calls = []
    r.c.stubs[INFO_STOCK] = lambda cpu: (calls.append((cpu.r[4], cpu.r[5], cpu.r[6], list(r.posts))),
                                         cpu.r.__setitem__(0, 0x55))
    x = r.c.call(S['fu_info'], (0x0c0e7554, 0x1234, r6), max_steps=200000)
    chk(calls == [(0x0c0e7554, 0x1234, r6, [(2, 0)] if post else [])] and x == 0x55,
        f"INFO jump, {name}: " + ('sub 2 (off) posted first, ' if post else 'nothing posted, ') + "then the jump, same arguments")
for name, kw, skip in (('the filtered list', dict(), 1), ('the filter off', dict(on=0), 0),
                       ("another LINK player's list", dict(src=0, vsrc=0, vconn=CONN2), 0),
                       ('a playlist folder (on)', dict(kind=0x63), 0)):
    a = dict(ctx=1, kind=4, depth=4, cat=PLAYLIST, on=1, arm=1, ui=2); a.update(kw)
    r = Rig(**a)
    calls = []
    r.c.stubs[PLAY_STOCK] = lambda cpu: (calls.append(cpu.r[4]), cpu.r.__setitem__(0, 0x77))
    x = r.c.call(S['fu_play'], (0x0c0e7554,), max_steps=200000)
    chk((calls == [] and x == 0) if skip else (calls == [0x0c0e7554] and x == 0x77),
        f"UPDATE_PLAY_TRACK, {name}: " + ('skipped (0), as the MK2' if skip else 'command 9 as before'))

# ---- "the browse list is a track list" (fu_tlist): the stock FUN_08db10a2 (row 0 of a UI list
# record a track kind) run as it is, and 1 too for record 0 while the filtered list shows - the MK2's list flag
# (FUN_09519936) for its empty filtered [TRACK]: no preview panel over an empty result; every other case the stock answer
TL_STOCK, TL_INFO_LIT, ROW0 = 0x08db10a2, 0x08dab9e4, 0x0ba3730c + 0x220 + 0xc
TL_LITS = (0x08dacd04, 0x08dacf44, 0x08dad194, 0x08dad778, 0x08dad9e8, 0x08dae92c, 0x08db1d8c)
chk(all(struct.unpack_from('<I', app, a - B)[0] == S['fu_tlist'] for a in TL_LITS) and S['TL_PREV'] == TL_STOCK and
    sorted(S['TL_LITS']) == sorted(TL_LITS), "the track-list predicate's 7 literals -> fu_tlist, continuing at FUN_08db10a2")
chk(struct.unpack_from('<I', app, TL_INFO_LIT - B)[0] == TL_STOCK,
    "BROWSE_CMD_TRACK_INFO's literal (FUN_08dab7dc) left stock")
for name, kw, rec, row0, want in (
        ('the filtered [TRACK], empty', dict(), 0, 0, 1),
        ('the filtered [TRACK], a track in row 0', dict(), 0, 0x10, 1),
        ("the filtered playlist's tracks, empty", dict(depth=4, cat=PLAYLIST), 0, 0, 1),
        ('[TRACK] empty, the filter off (stock: the panel)', dict(on=0), 0, 0, 0),
        ('[TRACK], the filter off, a track in row 0', dict(on=0), 0, 0x10, 1),
        ('the empty LINK root, the filter on in USB (stock: the panel)', dict(src=0, kind=0xfffe, depth=0), 0, 0, 0),
        ("another LINK player's track list, empty", dict(src=0, vsrc=0, vconn=CONN2), 0, 0, 0),
        ('the empty search results, on', dict(kind=0x63, cat=SEARCH), 0, 0, 0),
        ('a list under FOLDER, on', dict(cat=FOLDER), 0, 0, 0),
        ('TAG LIST (UI mode 3), on', dict(ui=3), 0, 0, 0),
        ('the playback screen (UI mode 1), on', dict(ui=1), 0, 0, 0),
        ("record 1 (the preview panel's list), on", dict(), 1, 0, 0),
        ("record 1, a track in its row 0", dict(), 1, 0x10, 1)):
    a = dict(ctx=1, kind=4, depth=2, cat=TRACK, on=1, ui=2); a.update(kw)
    r = Rig(**a)
    r.c.write(ROW0 + rec * 0x110c, 1, row0)
    r.c.macl = 0x13572468
    x = r.c.call(S['fu_tlist'], (rec,), max_steps=200000)
    chk(x == want and r.c.macl == 0x13572468, f"track list?, {name}: {x} (want {want}), MACL kept")

# ---- the key's image (MENU + FILTER, image 0x36c, through the image lookup): lit while the funnel shows
def key_image(funnel, ui, arm=1, on=1):
    c = CPU(bytearray(app)); c.r[15] = 0x0fff0000
    c.ram.update({DATA_RAM + k: v for k, v in enumerate(app[DATA_ROM - B:DATA_ROM_END - B])})
    c.poke32(VARS + V['ARM'], arm); c.poke32(VARS + V['ON'], on); c.poke32(VARS + V['FUNNEL'], funnel); c.poke32(UISTATE, ui)
    rec = c.call(0x08b29708, [0x36c], max_steps=5_000_000)
    w, h, pix = c.read(rec + 4, 2), c.read(rec + 6, 2), c.peek32(rec + 12)
    return bytes(c.rb(pix + i) for i in range(2 * w * h))


# (not lit with V_ARM, which is on on the playback screen and in TAG LIST too: green only while the filtered track
#  list is on the browse screen = while the funnel shows; FILTER_KEY_LIT=never: no green at all)
lit, lit_arm0, playback, off = key_image(1, 2), key_image(1, 2, arm=0, on=0), key_image(1, 1), key_image(0, 2)
if os.environ.get('FILTER_KEY_LIT', 'list') == 'never':
    chk(lit == playback == off and len(lit) == 2 * 184 * 55, "the key's image: the same on and off (FILTER_KEY_LIT=never)")
else:
    chk(lit == lit_arm0 and playback == off and lit != off and len(lit) == 2 * 184 * 55,
        "the key's image: lit only while the funnel shows on the browse screen (dark on the playback screen and off; V_ARM does not decide it)")

# ---- the list header's text node 2 at the MK2's x: {x 415, y 2, x2 665, h 26} in the data ROM
# (the 700's is 422..672: every count in it would end 7 px right of the MK2's), the node table its only reference; the
# funnel keeps the MK2's place (FX 547 in the bar = screen x 647, as the MK2's ink)
n2 = S['N2_REC']
rec = (struct.unpack_from('<I', app, n2 - B)[0],) + struct.unpack_from('<4H', app, n2 + 8 - B)


def find_all(v):
    pat, out, i = struct.pack('<I', v), [], app.find(struct.pack('<I', v))
    while i >= 0:
        out.append(i); i = app.find(pat, i + 1)
    return out


refs = find_all(n2) + find_all(n2 - DATA_ROM + DATA_RAM)
n2dy = 3 if S.get('OPTB') else 0                # (option B: the list panel 3 rows up, its nodes 3 rows down in the data ROM)
chk(rec == (0, 415, 2 + n2dy, 665, 26 + n2dy) and DATA_ROM <= n2 < DATA_ROM_END,
    f"list header node 2 {rec[1:]} (x, y, x2, h): the MK2's x 415 / x2 665, the 700's y / h")
chk(len(refs) == 1, f"node 2's record referenced once (the list panel's node table: {[hex(B + i) for i in refs]})")
chk(S['FX'] == 547, "the funnel at the MK2's x (547 in the bar)")
# ---- the header bar with the funnel (fi_lookup; OPTION B): while the funnel shows on the browse screen a list
# bar id (0x328, 0x3e1..0x3f2) comes back as the bar + the MK2's funnel in the funnel slot; stock input: 688 x 27 (the
# funnel at bar row FY 1), the Tweaks font stage's option B under it (list node 67 at y -3): 688 x 30, the bar's rows 0, 1,
# 2, 2, 2, 2, 3..26 (= the font stage's own 30-row list bar) and the funnel at row 3 (screen y 76 = the MK2's bar + 3), in
# the slot the font stage reserves at the end of the stock main bars' pixels
DIRB = 0x08100000
pixof = lambda i: DIRB + struct.unpack_from('<I', app, DIRB + 44 * i + 32 - B)[0]
OPTB = S.get('OPTB', False)
LREC = 0x08e7a96c                               # the list panel's root record: y 73 with option B (y 76 stock)
n67y = struct.unpack_from('<h', app, LREC + 10 - B)[0]
ftab = [struct.unpack_from('<HH', app, S['FUNNEL_TAB'] + 4 * k - B) for k in range(S['FNUM'])]
frows = sorted({o // 688 for o, _ in ftab})
fxs = sorted({o % 688 for o, _ in ftab})
s1lo, s1hi = pixof(0x329), pixof(0x331) + 688 * 27 * 2
chk(OPTB == (n67y == 73) and n67y in (73, 76) and S['BH_OUT'] == (30 if OPTB else 27) and S['FY'] == (3 if OPTB else 1) and
    frows[0] >= S['FY'] and frows[-1] < S['FY'] + 24 and frows[-1] < S['BH_OUT'] and S['FX'] <= fxs[0] and fxs[-1] < S['FX'] + 24 and
    S['FSLOT_SZ'] == 688 * S['BH_OUT'] * 2 and S['FSLOT'] % 32 == 0 and
    (S['FSLOT'] == (s1hi - 688 * 30 * 2) & ~31 and s1lo <= S['FSLOT'] if OPTB else S['FSLOT'] == S['FSLOT_APP']),
    f"funnel bar: option B {OPTB} (list panel y {n67y}), {688} x {S['BH_OUT']}, funnel rows {frows[0]}..{frows[-1]} x {fxs[0]}..{fxs[-1]}, "
    f"slot {S['FSLOT']:#x}" + (" (the font stage's reserve in 0x329..0x331's pixels)" if OPTB else " (appended)"))
# the funnel table against the MK2's own funnel image (0xbe, 24 x 24, key f81f) at (FX, FY): an independent reference (the
# MK2 app at its place in the repository; the check is skipped, and says so, without it)
MK2P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', 'firmware/extracted',
                    'XDJ1KMK2_fw_extracted', 'MAIN_app_0xA8000000.bin')
if os.path.exists(MK2P):
    mk2 = open(MK2P, 'rb').read()
    mr = 0x08120000 + 44 * 0xbe
    fpx = struct.unpack_from('<576H', mk2, 0x08120000 + struct.unpack_from('<I', mk2, mr + 32 - B)[0] - B)
    want_t = [((S['FY'] + y) * 688 + S['FX'] + x, fpx[y * 24 + x]) for y in range(24) for x in range(24) if fpx[y * 24 + x] != 0xf81f]
    chk(struct.unpack_from('<HH', mk2, mr + 4 - B) == (24, 24) and ftab == want_t,
        f"the funnel table = the MK2's funnel 0xbe ({len(want_t)} pixels) at bar x {S['FX']}, row {S['FY']}")
else:
    print('  (skipped: the funnel table against the MK2 app, not found at', MK2P, ')')
OBR = S['OB_ROWS']
chk(OBR == ([0, 1, 2, 2, 2, 2] + list(range(3, 27)) if OPTB else list(range(27))), f"the funnel bar's source rows {OBR}")


def bar_image(iid, funnel, ui):
    c = CPU(bytearray(app)); c.r[15] = 0x0fff0000
    c.ram.update({DATA_RAM + k: v for k, v in enumerate(app[DATA_ROM - B:DATA_ROM_END - B])})
    c.poke32(VARS + V['ARM'], 1); c.poke32(VARS + V['ON'], 1); c.poke32(VARS + V['FUNNEL'], funnel); c.poke32(UISTATE, ui)
    rec = c.call(0x08b29708, [iid], max_steps=5_000_000)
    w, h, pix = c.read(rec + 4, 2), c.read(rec + 6, 2), c.peek32(rec + 12)
    return rec, w, h, pix, bytes(c.rb(pix + i) for i in range(2 * w * h))


bad = []
for iid in (0x328, 0x3e1, 0x3eb, 0x3ec, 0x3f2):
    a_ = pixof(iid)
    rows = [app[a_ - B + r * 1376:a_ - B + (r + 1) * 1376] for r in range(27)]
    plain = b''.join(rows[r] for r in OBR)
    want = bytearray(plain)
    for o, p in ftab:
        struct.pack_into('<H', want, 2 * o, p)
    on, off, other = bar_image(iid, 1, 2), bar_image(iid, 0, 2), bar_image(iid, 1, 1)
    if not (on[0] == S['FREC'] and on[1:4] == (688, S['BH_OUT'], S['FSLOT']) and on[4] == bytes(want) and
            off[0] != S['FREC'] and off[1:3] == (688, S['BH_OUT']) and off[4] == plain and
            other[0] != S['FREC'] and other[4] == plain and want != plain):
        bad.append(hex(iid))
chk(not bad, f"the list bars with the funnel shown (browse screen): the bar's rows + the funnel in the funnel slot; "
    f"not shown / another screen: the plain bar ({S['BH_OUT']} rows) from the rest of the chain {bad}")

print('RESULT:', 'OK' if ok else 'FAILED')
sys.exit(0 if ok else 1)
