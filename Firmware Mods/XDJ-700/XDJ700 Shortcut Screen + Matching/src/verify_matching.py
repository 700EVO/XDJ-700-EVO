#!/usr/bin/env python3
"""Verify MATCHING (src/matching.py) in the SH-4 emulator: the patched app's own code, the firmware calls stubbed.
* the patches: the root menu masks 0x04ffffff / 0x04fdffff, the two category switches' out-of-range branches to their
  category 24 case blocks (whose function pointers are kw / kc), the converter's and the renderer's entries, the load
  handler's and the preview's literals, the private request builder (a copy with its type test and bsr redirected);
* mconv: 26 -> 26, the rest as the stock converter (run through its own code);
* kw / m_fetch (the preview fetch, FUN_092ca09c): depth 1 the players in state 1; depth 2 the 0x1017 request for the
  PLAYER row's player's loaded track (record player 0 = this player), nothing if its media is not the one browsed;
  depth 3 the track's metadata; categories 24 / others through to their own function / -1;
* mrend / m_rows (the renderer, FUN_092c2498): any list but MATCHING's PLAYER list (column 0xaa, depth 2) goes on to
  the stock renderer with its pushes; the PLAYER list: one row per player in state 1 (badge, "PLAYER n", its track)
  and the cursor row in depth 2's state, as the renderer's tail;
* kc / m_lcount (the entered list's count, FUN_092c5b18): the PLAYER list's title and count; PLAYER n entered: its
  track's title (or "Not Loaded."), the header badge, the 0x1017 count; 24 / 12 to category 24's function;
* mload (the load handler): the MATCHING list's cursor row loaded as category 0x1a; every other call through;
* pgl / pgn / pfin (the preview): category 26 at depth 1 reads the PLAYER rows (an edbmalloc'd "PLAYER n" each),
  nothing else is touched;
* pv_empty: the UI task's EMPTY test (FUN_08dacd9a, its only literal 0x08dcf408) answers 0 while
  the browse context's ctx+0x6a22 == 4 (m_fetch's depth 2: cursor on PLAYER n, the MK2's flag-8 case), else the stock
  answer; the fetch's reset of that word (99) is checked in the stock code.
usage: verify_matching.py <patched app> <stock app>     (reads <patched app>.syms.json)"""
import os, sys, json, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4emu import CPU
import matching as M

B = 0x08000000
fails = 0


def check(c, m):
    global fails
    print(('  ok   ' if c else '  FAIL ') + m); fails += 0 if c else 1


syms = json.load(open(sys.argv[1] + '.syms.json'))
img = bytearray(open(sys.argv[1], 'rb').read())
stock = open(sys.argv[2], 'rb').read()
u16 = lambda d, a: struct.unpack_from('<H', d, a - B)[0]
u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]
L = syms

# ---------------------------------------------------------------- the patches
check(all((u32(img, a), u32(img, b)) == (0x04ffffff, 0x04fdffff) for a, b in M.MASK_PAIRS),
      "the root menu asks for MATCHING (bit 26) in all four masks")
bra_to = lambda at: at + 4 + (((u16(img, at) & 0xfff) ^ 0x800) - 0x800) * 2
check(bra_to(M.SW_OUT) == M.SW_K24 and u32(img, M.SW_K24_LIT) == L['kw'], "the fetch switch: past 24 -> kw")
check(bra_to(M.CSW_OUT) == M.CSW_K24 and u32(img, M.CSW_K24_LIT) == L['kc'], "the count switch: past 24 -> kc")
check(img[M.CONV - B:M.CONV - B + 6] == bytes.fromhex('01d02b400900') and u32(img, M.CONV + 6) == L['mconv'],
      "the converter's entry -> mconv")
check(img[M.RENDER - B:M.RENDER - B + 8] == bytes.fromhex('01d02b4009000900') and u32(img, M.RENDER + 8) == L['mrend'],
      "the renderer's entry -> mrend")
check(u32(img, M.LOAD_LIT) == L['mload'] and (u32(img, M.PV_GLB_LIT), u32(img, M.PV_GNR_LIT), u32(img, M.PV_FIN_LIT)) ==
      (L['pgl'], L['pgn'], L['pfin']), "the load handler's and the preview's literals -> mload / pgl / pgn / pfin")
R = L['M_REQ1017']
n = M.REQ_HI - M.REQ
diff = [a for a in range(0, n, 2) if img[R - B + a:R - B + a + 2] != stock[M.REQ - B + a:M.REQ - B + a + 2]]
check(diff == [M.REQ_CHAIN - M.REQ, M.REQ_CHAIN - M.REQ + 2, M.REQ_BSR - M.REQ] and
      bra_to(R + M.REQ_CHAIN - M.REQ) == R + n and u16(img, R + M.REQ_CHAIN - M.REQ + 2) == 0x0009,
      f"the request builder's copy: as the stock one but its type test (-> q_chain) and its bsr {[hex(d) for d in diff]}")
q_tramp = R + M.REQ_BSR - M.REQ + 4 + (((u16(img, R + M.REQ_BSR - M.REQ) & 0xfff) ^ 0x800) - 0x800) * 2
qc = [u16(img, R + n + 2 * i) for i in range(12)]
lit = lambda at: u32(img, (at & ~3) + 4 + (u16(img, at) & 0xff) * 4)
check(qc[:3] == [0x51f1, 0xe000, 0x1106] and qc[3] == 0x006a and lit(R + n + 8) == 0xffe7ffff and qc[5:7] == [0x2019, 0x406a]
      and bra_to(R + n + 14) == R + M.REQ_ARG3 - M.REQ and q_tramp == R + n + 18 and u16(img, q_tramp + 2) == 0x402b and
      lit(q_tramp) == M.REQ_BSR_T,
      f"q_chain: arg 2 = 0, fpscr masked, -> the third-argument store; the bsr -> q_tramp -> FUN_08b72edc {[hex(x) for x in qc]}")

# ---------------------------------------------------------------- the emulator
c = CPU(img)
calls = []
CTX = 0x0c100000
STATE = lambda src, d: CTX + M.CTX_STATE + src * 0x1920 + d * 0x218


def run(fn, args=(), sp=0x0fff0000):
    c.steps = 0
    c.r[15] = sp
    return c.call(fn, list(args), max_steps=200_000)


def run_to(fn, ret, sp):
    """run fn as if called from ret (pr = ret) until it returns there"""
    c.steps = 0
    c.r[15] = sp
    c.pr, c.pc = ret, fn
    while c.pc != ret:
        c.step()
        assert c.steps < 200_000
    return c.r[0]


def stub(name, a, ret=0, log=True, fn=None):
    def h(cc):
        if log:
            calls.append((name, cc.r[4], cc.r[5], cc.r[6], cc.r[7]))
        if fn:
            fn(cc)
        else:
            cc.r[0] = ret & 0xffffffff
    c.stubs[a] = h


def wstr(a, s):
    for i, ch in enumerate(s + '\0'):
        c.write(a + 2 * i, 2, ord(ch))


def rstr(a, n=64):
    s = ''
    for i in range(n):
        v = c.read(a + 2 * i, 2)
        if not v:
            break
        s += chr(v)
    return s


def blocks(states):                              # the 4 player blocks: state, player number
    for p, st in enumerate(states):
        c.poke32(CTX + 0xc4 + p * 0x914, st)
        c.poke32(CTX + 0xc4 + p * 0x914 + 8, p + 1)


DEVRECS = {}


def devrec(cc):                                  # FUN_08cf78e4(player, record)
    calls.append(('devrec', cc.r[4]))
    pl, slot, typ, tid = DEVRECS.get(cc.r[4], (0, 0, 0, 0))
    c.poke32(cc.r[5], pl | slot << 8 | typ << 16)
    c.poke32(cc.r[5] + 4, tid)
    cc.r[0] = 0


c.stubs[M.DEVREC] = devrec
c.poke32(M.PLAYER_TABLE, 2)                      # this player: 2
c.poke32(M.PLAYER_TABLE + 0x98, 0)

# mconv
for v, want in ((26, 26), (1, 1), (4, 4), (18, 18), (24, 24), (0x19, 0), (0x1f, 0x1f), (0x33, 0x33), (0, 0), (60, 0)):
    check(run(L['mconv'], [v]) == want, f"mconv({v:#x}) -> {want:#x}")

# m_count
blocks([1, 0, 1, 2])
check(run(L['m_count'], [CTX]) == 2, "m_count: the player blocks in state 1 (1 and 3 of 1, 0, 1, 2)")

# kw / m_fetch
SRC, LIST, MEDIA = 1, 0x0c200000, 0x0c210000
c.poke32(CTX + 4, SRC)
c.poke32(CTX + M.CTX_LIST + 4 * SRC, LIST)
c.poke32(LIST, MEDIA); c.poke32(MEDIA + 8, 2); c.poke32(LIST + 4, 3)        # browsing player 2's USB (slot 3)
stub('k24', M.K24_FN, 77)
stub('ck24', M.CK24_FN, 78)
stub('req', R, 5)
stub('meta', M.META, 6)


def fetch(depth, r10):
    c.poke32(CTX + M.CTX_DEPTH + 4 * SRC, depth)
    del calls[:]
    c.r[10] = r10
    return run(L['kw'], [CTX])


check(fetch(1, 23) == 77 and calls[0][:2] == ('k24', CTX), "kw: category 24 -> its function")
check(fetch(1, 0xffffffff) == 0xffffffff, "kw: category 0 -> -1 (the default)")
check(fetch(1, 26) == 0xffffffff, "kw: category 27 -> -1")
check(fetch(1, 25) == 2 and not [x for x in calls if x[0] in ('req', 'meta')], "depth 1: the PLAYER rows' count, no request")
c.poke32(STATE(SRC, 2) + 0x14, 3)                # PLAYER 3's row
DEVRECS[3] = (2, 3, 1, 9)                        # its track: player 2's USB, rekordbox track 9
r = fetch(2, 25)
check(r == 5 and ('devrec', 3) in calls and ('req', LIST, 0x1017, 2, 9) in calls and
      c.read(CTX + M.CTX_U16, 2) == 4, f"depth 2: 0x1017 for PLAYER 3's track 9 {calls}")
DEVRECS[3] = (0, 3, 1, 9)                        # (player 0: this player, 2)
check(fetch(2, 25) == 5 and ('req', LIST, 0x1017, 2, 9) in calls, "depth 2: a record of player 0 is this player's")
DEVRECS[3] = (1, 3, 1, 9)
check(fetch(2, 25) == 0 and not [x for x in calls if x[0] == 'req'], "depth 2: another player's media -> 0, no request")
DEVRECS[3] = (2, 2, 1, 9)
check(fetch(2, 25) == 0 and not [x for x in calls if x[0] == 'req'], "depth 2: another slot -> 0, no request")
c.poke32(STATE(SRC, 3) + 0xc, 0x44)
check(fetch(3, 25) == 6 and ('meta', LIST, 2, 0x44, calls[-1][4]) == calls[-1] and
      c.read(CTX + M.CTX_U16, 2) == 0xffff, "depth 3: the cursor track's metadata (0x2002)")
c.wb(CTX + 0xc, 1)
check(fetch(3, 25) == 0, "a request cut short -> 0")
c.wb(CTX + 0xc, 0)

# mrend / m_rows
pushed = []


def stock_render(cc):
    pushed.append([cc.peek32(cc.r[15] + 4 * i) for i in range(6)])
    cc.r[0] = 0x123


c.stubs[M.RENDER + 12] = stock_render
for i, r_ in enumerate(range(9, 15)):
    c.r[r_] = 0x900 + i
c.poke32(CTX + M.CTX_HDR + SRC * 0x1920 + 0x10, 0x81)
c.poke32(CTX + M.CTX_DEPTH + 4 * SRC, 2)
del pushed[:]
c.r[15] = 0x0fff0000
c.steps = 0
c.pr, c.pc = 0x0ffffff0, L['mrend']
c.r[4] = CTX
while c.pc != 0x0ffffff0 and not pushed:
    c.step()
check(pushed == [[0x905, 0x904, 0x903, 0x902, 0x901, 0x900]] and c.r[15] == 0x0fff0000 - 24,
      "mrend: another list -> the stock renderer, r9..r14 pushed as its entry does")
COPIED = []


def copy16(cc):
    COPIED.append((cc.r[4], cc.r[5], cc.r[6]))
    wstr(cc.r[4], rstr(cc.r[5]))
    cc.r[0] = 0


c.stubs[M.COPY16] = copy16
c.poke32(CTX + M.CTX_HDR + SRC * 0x1920 + 0x10, 0xaa)
blocks([1, 1, 0, 1])
DEVRECS.update({1: (1, 3, 1, 11), 2: (2, 3, 1, 12), 4: (0, 0, 0, 0)})
rows = CTX + M.CTX_ROWS + SRC * 0x9b8
c.poke32(rows + 4 + 5 * 0x114, 0x77)             # (a stale row: cleared)
c.poke32(CTX + M.CTX_COL2, 3)
r = run(L['mrend'], [CTX, 0, 0, 1])
got = [(c.peek32(rows + 4 + i * 0x114), c.read(rows + 8 + i * 0x114, 2), c.read(rows + 16 + i * 0x114, 2),
        rstr(rows + 24 + i * 0x114)) for i in range(4)]
check(r == 3 and c.peek32(rows) == 3 and got[:3] == [(11, 0x50, 1, 'PLAYER 1'), (12, 0x51, 2, 'PLAYER 2'),
      (0, 0x53, 4, 'PLAYER 4')] and got[3][:2] == (0, 99) and c.peek32(rows + 4 + 5 * 0x114) == 0 and
      c.peek32(CTX + M.CTX_COL2) == 0, f"m_rows: PLAYER 1 / 2 / 4 (state 1), badge 0x4f + n, their tracks {got}")
st2 = STATE(SRC, 2)
check((c.peek32(st2 + 0xc), c.read(st2 + 0x10, 2), c.peek32(st2 + 0x14), rstr(st2 + 0x118)) == (12, 0x51, 2, 'PLAYER 2'),
      "m_rows: the cursor row (1) into depth 2's state, as the renderer's tail")

# kc / m_lcount
TITLE = 0x0c300000
c.poke32(CTX + M.CTX_KIND + SRC * 0x1920, 26)


def lcount(depth, flag=2, kind=26):
    c.poke32(CTX + M.CTX_KIND + SRC * 0x1920, kind)
    c.poke32(CTX + M.CTX_DEPTH + 4 * SRC, depth)
    c.write(TITLE, 2, 0x58)
    del calls[:]
    c.r[15] = 0x0fff0000 - 4
    c.poke32(c.r[15], SRC)                       # (the source on the stack, as the case block)
    c.steps = 0
    return c.call(L['kc'], [CTX, LIST, TITLE, flag], max_steps=200_000)


check(lcount(2, kind=24) == 78 and calls[0][:4] == ('ck24', CTX, LIST, TITLE), "kc: category 24 -> its function")
check(lcount(2, kind=12) == 78 and calls[0][0] == 'ck24', "kc: category 12 (shown as 24) -> category 24's function")
check(lcount(2, kind=0x1f) == 0xffffffff and not calls, "kc: another category past 24 -> -1")
wstr(STATE(SRC, 1) + 0x118, '￺MATCHING￻')
c.poke32(STATE(SRC, 1) + 0xc, 26); c.write(STATE(SRC, 1) + 0x10, 2, 0xaa)
check(lcount(2) == 3 and rstr(TITLE) == '￺MATCHING￻' and c.read(CTX + 0x6a1c, 2) == 0xaa,
      "the MATCHING list: the title of the row entered, the PLAYER rows' count")
c.poke32(STATE(SRC, 2) + 0x14, 2); c.write(STATE(SRC, 2) + 0x10, 2, 0x51); c.poke32(STATE(SRC, 2) + 0xc, 12)
INFO_TXT = 0x0c310000
wstr(INFO_TXT, 'Return 2 Acid')
stub('open', M.OPEN_H, 0x0c320000)
stub('memset', M.MEMSET, 0, False, lambda cc: [c.wb(cc.r[4] + i, cc.r[5]) for i in range(cc.r[6])])
stub('songinfo', M.SONGINFO, 0, True, lambda cc: (calls.append(('si-args', cc.peek32(cc.r[15]), cc.peek32(cc.r[15] + 4))),
                                                  c.poke32(cc.r[7] + 4, INFO_TXT), setattr(cc, 'r', cc.r),
                                                  cc.r.__setitem__(0, 0)))
stub('free', M.FREE_REC)
stub('close', M.CLOSE_H)
r = lcount(3)
check(r == 5 and rstr(TITLE) == 'Return 2 Acid' and c.read(CTX + 0x6a1c, 2) == 0x51 and
      [x[0] for x in calls if x[0] in ('open', 'songinfo', 'free', 'close', 'req')] ==
      ['open', 'songinfo', 'free', 'close', 'req'] and ('open', CTX, 2, 3, calls[1][4]) in calls and
      ('si-args', 2 | 3 << 8 | 1 << 16, 12) in calls and ('req', LIST, 0x1017, 2, 12) in calls,
      f"PLAYER 2 entered: its track's title, the badge 0x51, the 0x1017 count {calls}")
check(c.peek32(STATE(SRC, 2) + 0xc) == 12 and c.read(CTX + 0x6a1e, 2) == 4, "... its track kept in depth 2's state")
c.poke32(LIST + 16, 1)
r = lcount(3, flag=1)
check(r == 5 and c.read(CTX + 0x6a20, 2) == 1 and ('req', LIST, 0x1017, 1, 12) in calls and c.peek32(CTX + 0x6a10) == c.peek32(LIST + 16) and
      c.peek32(CTX + 0x869c) == 1, "... flag 1 passed on, the MK2's flag-1 marks")
DEVRECS[2] = (2, 3, 1, 0)
r = lcount(3)
check(r == 5 and rstr(TITLE) == 'Not Loaded.' and not [x for x in calls if x[0] in ('open', 'songinfo')] and
      ('req', LIST, 0x1017, 2, 0) in calls, f"PLAYER 2 with nothing loaded: 'Not Loaded.' (the MK2 asks for track 0) {calls}")
DEVRECS[2] = (1, 3, 1, 12)
r = lcount(3)
check(r == 0xffffffff and not [x for x in calls if x[0] == 'req'], "PLAYER 2's track from another media: no request")
DEVRECS[2] = (2, 3, 1, 12)

# mload
SP = 0x0fff8000
F = SP + 0x378
INFO = 0x0c330000
STP = 0x0c340000
c.poke32(F, CTX); c.poke32(F + 0x14, 26); c.poke32(F + 0x18, SRC); c.poke32(F + 0x1c, LIST); c.poke32(F + 0x20, INFO)
c.poke32(F + 0x28, STP); c.poke32(STP + 4, 3)    # first visible row 3
c.poke32(SP + 8, 5)                               # cursor 5 -> row 2
c.poke32(rows + 4 + 2 * 0x114, 0x2a)
stub('prep', M.LOAD_PREP, 0x99)
stub('generic', 0x08b95256, 0x55)
c.r[8] = F
del calls[:]
r = run_to(L['mload'], M.LOAD_RET, SP)
check(r == 0x99 and calls == [('prep', LIST, 3, 0x2a, calls[0][4])] and c.peek32(INFO + 4) == 26 and
      c.peek32(SP + 8) == 0, f"mload: the cursor row's track (0x2a) prepared as category 0x1a {calls}")
c.poke32(F + 0x14, 4)
del calls[:]
check(run_to(L['mload'], M.LOAD_RET, SP) == 0x55 and calls[0][0] == 'generic', "mload: another category -> through")
c.poke32(F + 0x14, 26)
del calls[:]
check(run_to(L['mload'], 0x08b84c30, SP) == 0x55 and calls[0][0] == 'generic', "mload: another caller -> through")

# pgl / pgn / pfin
c.poke32(M.CTXP, CTX)
c.poke32(CTX + M.CTX_DEPTH + 4 * SRC, 1)
stub('getleft', M.GETLEFT, 0x31)
stub('getnext', M.GETNEXT, 0x32)
stub('finish', M.FINISH, 0x33)
HEAP = [0x0c400000]


def malloc(cc):
    calls.append(('malloc', cc.r[4]))
    cc.r[0] = HEAP[0]; HEAP[0] += 0x40


c.stubs[M.EDBMALLOC] = malloc
SPV = 0x0fff4000
REC = 0x0c350000


def preview(kind, depth):
    c.poke32(CTX + M.CTX_DEPTH + 4 * SRC, depth)
    c.poke32(SPV + 0x3f4, kind)
    del calls[:]
    r = run(L['pgl'], [LIST, 2, 0, 3], SPV)
    recs = []
    for _ in range(6):
        for i in range(10):
            c.poke32(REC + 4 * i, 0)
        v = run(L['pgn'], [LIST, REC, 0], SPV)
        if v != 1:
            recs.append(v)
            break
        recs.append((rstr(c.peek32(REC + 4)), c.peek32(REC + 8), c.peek32(REC)))
    fin = run(L['pfin'], [LIST], SPV)
    return r, recs, fin


blocks([1, 0, 1, 1])
r, recs, fin = preview(26, 1)
check(r == 1 and recs == [('PLAYER 1', 0x50, 0), ('PLAYER 3', 0x52, 0), ('PLAYER 4', 0x53, 0), 0] and fin == 0 and
      not [x for x in calls if x[0] in ('getleft', 'getnext', 'finish')] and
      [x for x in calls if x[0] == 'malloc'] == [('malloc', 18, 0, 0, 0)][:0] + [('malloc', 18)] * 3,
      f"[MATCHING] in the root: the preview's PLAYER rows (edbmalloc'd text, badge), the mailbox untouched {recs}")
r, recs, fin = preview(26, 2)
check(r == 0x31 and recs == [0x32] and fin == 0x33, "the MATCHING list (depth 2): the preview's stock reads")
r, recs, fin = preview(4, 1)
check(r == 0x31 and recs == [0x32] and fin == 0x33, "another category: the preview's stock reads")

# pv_empty: no "EMPTY" in [MATCHING] > PLAYER n's preview, as the MK2
check(u32(stock, L['M_PV_EMPTY_LIT']) == L['M_PV_EMPTY_FN'] and u32(img, L['M_PV_EMPTY_LIT']) == L['M_PV_EMPTY'] and
      [a for a in range(B, B + len(img) - 3, 4) if u32(img, a) == L['M_PV_EMPTY_FN']] ==
      [a for a in range(L['M_PV_EMPTY'], L['M_PV_EMPTY'] + 0x30, 4) if u32(img, a) == L['M_PV_EMPTY_FN']] != [],
      "the preview reply's EMPTY test (literal 0x08dcf408) -> pv_empty, FUN_08dacd9a left only in pv_empty's own pool")
check([u16(img, 0x08b9ba8e)] == [0xe563] and u16(img, 0x08b9baa2) == 0x0455,
      "every fetch first sets ctx+0x6a22 = 99 (FUN_08b9ba74), so only m_fetch's depth 2 leaves 4")
stock_empty = [1]
stub('empty', L['M_PV_EMPTY_FN'], fn=lambda cc: cc.r.__setitem__(0, stock_empty[0]))
c.poke32(M.CTXP, CTX)
for word, st, want in ((4, 1, 0), (99, 1, 1), (0xffff, 1, 1), (3, 1, 1), (5, 1, 1), (4, 0, 0), (99, 0, 0)):
    c.write(CTX + M.CTX_U16, 2, word)
    stock_empty[0] = st
    del calls[:]
    r = run(L['M_PV_EMPTY'])
    check(r == want and [x[0] for x in calls] == ['empty'],
          f"pv_empty: ctx+0x6a22 {word:#x}, stock EMPTY {st} -> {want} {'(MATCHING PLAYER n: blank, as the MK2)' if word == 4 and st else ''}")
c.poke32(M.CTXP, 0)
stock_empty[0] = 1
check(run(L['M_PV_EMPTY']) == 1, "pv_empty: no browse context yet -> the stock answer")
c.poke32(M.CTXP, CTX)
r = fetch(2, 25)
check(c.read(CTX + M.CTX_U16, 2) == 4 and run(L['M_PV_EMPTY']) == 0,
      "after the depth-2 MATCHING fetch (cursor on PLAYER n) EMPTY is not shown")
r = fetch(3, 25)
check(run(L['M_PV_EMPTY']) == 1, "after the depth-3 fetch (a matched track) the stock answer again")
print("RESULT:", "MATCHING OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
