#!/usr/bin/env python3
"""brick_guard.py [--in-place] <final app.bin> <stock XDJ-700 app.bin> <XDJ-1000MK2 app.bin> <port8 app.bin | -> <stock XDJ700.UPD>

the never-brick rule, checked by the build instead of kept by convention.  It runs on the FINAL
app of every 8 Hot Cue Preload build right before it is packed - Combined build_dsp (variants dsp / dspcpu) and this
project's make.sh (route B, CPUFLAC=1) - and exit 1 stops that build.
--in-place: the builds that keep the 700's DSP program at its stock place, uploaded by the stock
start-up with NO safety net - Combined full / no8hc / flac (Key Shift stage 19c changes the program's DDR part) and this
project's ROUTE=port8: [start] then covers the whole 0x08000000..0x08001000 (the upload literal too), [chain] wants the
stock start-up -> uploader call, the uploader module / size getters / blob pointers all stock (the program at
0x08001000), and [dsp-l2] the L2 part stock or stock except exactly the declared port8 words; the port8 app argument is
'-' (no port8 / failsafe checks).  [emif] / [mk2] / [mk2-dsp] as below.  Why: the XDJ-1000MK2's DSP program sets the
DSP's SDRAM up for the MK2 board (EMIFB SDCR 0x00808621 = 32-bit bus; the 700 has one 16-bit SDRAM, IC302, and needs
0x0080C621).  A real XDJ-700 that was given the MK2's DSP program never started: its start-up loops before the screen,
the panel and the update mode exist.  Route B keeps the 700's own DSP program (port8: its slot tables enlarged) and start-up; this
guard makes sure the image that is packed really does.

FAILS unless (every check is printed; RESULT n/m last):
  [refs]    each reference file exists and is the right one (sha256 pinned below; the port8 app is a build product and
            is checked against the declared words instead).  A missing or different reference is a FAIL, never a pass.
  [start]   the image head and SH-4 start-up 0x08000000..0x08001000 are stock except the upload literal 0x080009f0.
  [chain]   0x080009f0 -> the failsafe (failsafe.py, re-assembled here byte for byte with its unpacker copy = flash
            0x900..0xc40 of the stock UPD; the FAILSAFE_TEST variant is a FAIL) -> the routine it calls -> Pioneer's
            uploader 0x08c3777c, which no other literal word in the image points at; the uploader module
            0x08c373ae..0x08c37928 and the size getters 0x08d78ab8..0x08d78acc are stock except the four blob pointers
            and the version literal, and those name one program at one base (uncached alias, stock sizes), inside the image.
            (this project's flac variant only, declared by its symbols 'lldsp') also the state-3 literal
            0x08c37910 (the DDR size getter 0x08d78abe) -> ll_up: re-assembled here byte for byte (build_lldsp.up_source:
            the uploader's own block writer 0x08c3741a(the module, DSP SDRAM 0xc1f40000, its length), then the getter),
            after the uploaded program; the module it sends has the 'LLM1' header, its size and its CRC-32, and fits
            below 0xc2000000.  Without those symbols a changed literal is a FAIL.
  [dsp-l2]  the program's L2 part (header + the L2-resident segment, uploaded first: it holds the DSP start-up) is the
            port8 build's, and the stock 700's except the 18 declared words (L2_DECLARED: 9 mvk/mvkh table-address
            pairs in the run-time helpers, port8's S10 / S11 relocation - only their 16-bit constant fields differ).
  [emif]    the start-up code L2 0x11801da0..0x11803140 (stack, cache / FPU set-up, KICK + PINMUX, PSC, PLL, the
            EMIFB SDRAM routine, the 32 MB memory test, the calls into the DDR program) and the SDRAM routine
            0x118029e0..0x11802a34 are stock; its three SDCR writes are the 700's 0x0080C621 / 0x00814621 / 0x00014621
            (bit 14 NM = 16-bit bus) and its refresh 1014; every peripheral-register constant (mvk/mvkh pair) of the
            whole program, L2 and DDR, is the stock one at its stock site; the DDR header is stock.
  [mk2]     no MK2 board constant (SDCR 0x00808621 / 0x00810621 / 0x00010621, PINMUX 0x00022022 - read from the MK2
            reference's own start-up, so the reference is proven to hold them) anywhere in the program, as a constant
            pair or as a word at any byte offset, nor as an aligned word anywhere in the image.
  [mk2-dsp] no 64-byte block of the MK2's DSP program (MK2 app 0x08001000..0x08088af0, L2 start-up + DDR program) that
            the stock 700's program lacks ("MK2-only", >4 distinct byte values) anywhere in the image at any byte
            offset, except the 7 known harmless ones (MK2_KNOWN), each only where it is declared.
Not here: the flash ceiling 0x7E0000 and main-only (no PANL) are properties of the packed file - Tweaks
src/verify_upd.py checks both right after every pack (and stops the build), Combined src/check_upds.py again on every
UPD in the mod build trees.  The failsafe's handoff on the interpreter: verify_failsafe.py."""
import hashlib, json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'mk2core'))
sys.path.insert(0, HERE)

B = 0x08000000
assert sys.byteorder == 'little'
# ---------------------------------------------------------------- references (sha256 of the whole file)
STOCK_APP_SHA = '1875381b56d065a2b0a97a63b64ead5ce71397c521b7a62713c5bb4a0e055939'    # XDJ-700 v1.15 MAIN app
MK2_APP_SHA = '46aaaed98179157c523cd2797ecd3223862387a8baec21c9d4dffba87a1237df'      # XDJ-1000MK2 MAIN app
STOCK_UPD_SHA = '73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c'    # Pioneer's XDJ700.UPD v1.15
# ---------------------------------------------------------------- the 700's DSP program and its upload (stock)
DSP700 = (0x08001000, 0x0806dc30)          # L2 header + L2 blob 0xd750 + DDR header + DDR blob 0x5f4c0
L2_LEN, DDR_HDR = 0xd760, 0xd760           # L2 part = header + blob; the DDR header follows it
PROG_LEN = DSP700[1] - DSP700[0]
UPLOAD_LIT, UPLOADER = 0x080009f0, 0x08c3777c
UPL_POOL = {0x08c378f8: 0x0, 0x08c37904: 0x10, 0x08c3790c: 0xd760, 0x08c37918: 0xd770}   # pool word -> program offset
DSP_VER_LIT = 0x08c37604                   # the DSP version getter's pointer to the L2 header
UPL_MODULE = (0x08c373ae, 0x08c37928)      # the version getter, the HPI helpers and the uploader with its pools
SIZE_GETTERS = (0x08d78ab8, 0x08d78acc)    # the two size getters with the size literals 0xd750 / 0x5f4c0
# (this project's flac variant: src/lldsp) the state-3 literal of the uploader (the DDR size getter, called
# through it with jsr @r5) -> ll_up, which writes the lossless module to DSP SDRAM with the uploader's block writer first
LL_LIT, LL_LIT_VAL, LL_HPIW, LL_BASE = 0x08c37910, 0x08d78abe, 0x08c3741a, 0xc1f40000
L2_BASE = 0x11801da0                       # L2 address of program offset 0x10 (the L2 header's load address)
START_UP = (0x11801da0, 0x11803140)        # the start-up code (0xff fill follows it)
EMIF_RTN = (0x118029e0, 0x11802a34)        # the EMIFB SDRAM set-up routine (to its return)
SDCR_ADDR = 0xb0000008
SDCR_700 = {0x118029ec: 0x0080c621, 0x11802a18: 0x00814621, 0x11802a28: 0x00014621}   # mvkh pc -> value written
SDRCR_MVK = (0x11802a0c, 1014)             # mvk .S2 1014,b4 -> SDRCR (refresh; the MK2's is 882)
# The 18 words port8 changes in the L2 part: 9 mvk/mvkh pairs in the
# run-time helpers (stream-table updates) re-pointed from the stock tables to port8's relocated ones - S11's decode
# table +336 (port8 OVERRIDES) and S10 +8 / +10 (docs/dsp_port8_sites, port8.layout()).  (mvk pc, mvkh pc, register,
# stock value, port8 value).  A port8 change that touches the L2 part must be declared here.
L2_DECLARED = [
    (0x1180494c, 0x11804954, 'b5', 0x1182e500, 0x1183b9c8),
    (0x11804968, 0x11804970, 'a3', 0x1182e500, 0x1183b9c8),
    (0x118049e4, 0x118049e8, 'b4', 0x1182e340, 0x1183b688),
    (0x11804a44, 0x11804a48, 'b4', 0x1182e340, 0x1183b688),
    (0x11804aa8, 0x11804ab0, 'b4', 0x1182e342, 0x1183b68a),
    (0x11804acc, 0x11804ad0, 'b5', 0x1182e342, 0x1183b68a),
    (0x11804b08, 0x11804b14, 'b4', 0x1182e340, 0x1183b688),
    (0x11804b8c, 0x11804b98, 'b4', 0x1182e340, 0x1183b688),
    (0x11804c48, 0x11804c4c, 'a3', 0x1182e340, 0x1183b688),
]
# ---------------------------------------------------------------- the MK2's
MK2_DSP = (0x08001000, 0x08088af0)         # transplant.py MK2_DSP: L2 header + L2 blob 0xd1d0 + DDR header + DDR blob
MK2_L2_LEN = 0x4010
MK2_BOARD = {0x00808621: 'SDCR (32-bit bus)', 0x00810621: 'SDCR', 0x00010621: 'SDCR', 0x00022022: 'PINMUX'}
MK2_BOARD_AT = {0x1180302c: 0x00808621, 0x11803058: 0x00810621, 0x11803068: 0x00010621, 0x11801e88: 0x00022022}
# MK2-only 64-byte blocks of the MK2's DSP program that are allowed in the image (found in every dspcpu build):
#   MK2 offset -> ('dsp', program offset): inside the uploaded program, only there - port8's 9-slot code equals the
#                 MK2's in these packets (DDR 0xc0037c10, 0xc0038310, 0xc0045a70, 0xc0045ab0)
#              -> ('sh4', None): outside the uploaded program only - a CRC-8 table (polynomial 0x07) that the MK2 also
#                 keeps as SH-4 data (MK2 0x0808a8c4); the transplant copies it with the engine's rodata
MK2_KNOWN = {0x45780: ('dsp', 0x45380), 0x45e80: ('dsp', 0x45a80), 0x54e40: ('dsp', 0x531e0), 0x54e80: ('dsp', 0x53220),
             0x87100: ('sh4', None), 0x87140: ('sh4', None), 0x87180: ('sh4', None)}
PERIPH = ((0x01800000, 0x02000000), (0x68000000, 0x68008000), (0xb0000000, 0xb0008000))   # megamodule / SoC, EMIFA, EMIFB
# (this project's flac variant only, declared by its symbols 'flac': MK2CORE_FLAC=1) the MK2's FLAC SH-4 code
# brings its rodata tables, which the MK2's DSP program also holds: the CRC-16 table (MK2 SH-4 0x0808a9c4, right after the
# CRC-8 one above; 512 B = 8 blocks + its tail) and two byte tables at 0x080e69b7 / 0x080e6c4d (found there at those byte
# offsets).  {block offset: the MK2 SH-4 address that holds the same 64 bytes}: allowed only outside the uploaded program,
# and only while the MK2 SH-4 bytes there are that block (checked).
MK2_KNOWN_FLAC = {0x86580: 0x080e69b7, 0x86800: 0x080e6c4d,
                  **{0x86d00 + 0x40 * i: 0x0808a9c4 + 0x40 * i for i in range(15)}}
FLAC_SH4 = False                               # set by main from the final app's symbols


# ---------------------------------------------------------------- C6x helpers
def words32(seg, base):
    """(address, word) of every 32-bit instruction slot of a C64x+ segment (the halves of compact words skipped)"""
    for fp in range(0, len(seg) // 32 * 32, 32):
        h = struct.unpack_from('<I', seg, fp + 28)[0]
        comp = (h >> 28) == 0xe
        for i in range(8):
            if comp and (i == 7 or (h >> (21 + i)) & 1):
                continue
            yield base + fp + 4 * i, struct.unpack_from('<I', seg, fp + 4 * i)[0]


def const_pairs(seg, base):
    """[(mvkh pc, 'a3', value)]: each S-unit mvkh with the mvk to the same register up to 16 slots / 64 bytes before it"""
    ws = list(words32(seg, base))
    out = []
    for j, (a, w) in enumerate(ws):
        if (w >> 2) & 0x1f != 0x1a:
            continue
        dst, side = (w >> 23) & 0x1f, (w >> 1) & 1
        for k in range(j - 1, max(-1, j - 17), -1):
            a2, w2 = ws[k]
            if a - a2 > 64:
                break
            if (w2 >> 2) & 0x1f == 0x0a and (w2 >> 23) & 0x1f == dst and (w2 >> 1) & 1 == side:
                out.append((a, '%s%d' % ('ab'[side], dst), (((w >> 7) & 0xffff) << 16) | ((w2 >> 7) & 0xffff)))
                break
    return out


def periph(v):
    return any(lo <= v < hi for lo, hi in PERIPH)


# ---------------------------------------------------------------- 64-byte block search (also used by verify_routeb.py)
def blocks_of(prog, size=64):
    """[(offset, block)] of the non-trivial (more than 4 distinct byte values) size-aligned blocks of prog"""
    return [(i, prog[i:i + size]) for i in range(0, len(prog) - size + 1, size) if len(set(prog[i:i + size])) > 4]


def find_blocks(hay, blocks):
    """{block offset: [byte offsets in hay]} for every block found in hay at ANY byte offset.  Each block is keyed by its
    8-byte sub-window with the most distinct bytes; hay is read as 64-bit words at all 8 byte phases."""
    keys = {}
    for off, b in blocks:
        k = max(range(0, len(b) - 7, 8), key=lambda s: (len(set(b[s:s + 8])), -s))
        keys.setdefault(int.from_bytes(b[k:k + 8], 'little'), []).append((off, b, k))
    want, found = set(keys), {}
    mv = memoryview(hay)
    for ph in range(8):
        n = (len(hay) - ph) // 8
        if n <= 0:
            continue
        words = mv[ph:ph + 8 * n].cast('Q')
        hit = want.intersection(words)
        if not hit:
            continue
        for i, v in enumerate(words):
            if v in hit:
                q = ph + 8 * i
                for off, b, k in keys[v]:
                    p = q - k
                    if p >= 0 and hay[p:p + len(b)] == b:
                        found.setdefault(off, []).append(p)
    return {o: sorted(set(ps)) for o, ps in found.items()}


def mk2_only(mk2_prog, stock_prog):
    """the MK2 program's non-trivial 64-byte blocks that occur nowhere in the stock 700 program"""
    bl = blocks_of(mk2_prog)
    inst = find_blocks(stock_prog, bl)
    return [(o, b) for o, b in bl if o not in inst]


# ---------------------------------------------------------------- the guard
def main():
    args = sys.argv[1:]
    inplace = args[:1] == ['--in-place']          # the docstring
    if inplace:
        args = args[1:]
    if len(args) != 5 or (inplace and args[3] != '-') or (not inplace and args[3] == '-'):
        sys.exit(__doc__.split('\n\n')[0] + '\n(--in-place takes - for the port8 app; without it the port8 app is required)')
    final_p, stock_p, mk2_p, p8_p, upd_p = args
    res = []

    def check(tag, name, ok, info=''):
        res.append(bool(ok))
        print(('  ok   ' if ok else '  FAIL ') + '[%s] %s' % (tag, name) + (('  (' + info + ')') if info and not ok else ''))
        return bool(ok)

    def stop():
        print('RESULT: %d/%d  BRICK GUARD FAILED - do not pack' % (sum(res), len(res)))
        sys.exit(1)

    # [refs] ---------------------------------------------------------------------------------------------------------
    data = {}
    inputs = [('final', final_p, None, 'final app'), ('stock', stock_p, STOCK_APP_SHA, 'stock XDJ-700 app'),
              ('mk2', mk2_p, MK2_APP_SHA, 'XDJ-1000MK2 app (MK2 DSP reference)'),
              ('p8', p8_p, None, 'port8 app'), ('upd', upd_p, STOCK_UPD_SHA, 'stock XDJ700.UPD')]
    if inplace:
        inputs = [i for i in inputs if i[0] != 'p8']
    for key, p, sha, what in inputs:
        if not os.path.isfile(p):
            check('refs', '%s present: %s' % (what, p), False, 'missing')
            continue
        d = open(p, 'rb').read()
        if sha and hashlib.sha256(d).hexdigest() != sha:
            check('refs', '%s is the expected file (sha256 %s..)' % (what, sha[:12]), False, os.path.basename(p))
            continue
        data[key] = d
    if not check('refs', 'all %d inputs present, the three references the pinned ones%s' % (len(inputs), ' (in place: no port8 app)' if inplace else ''),
                 len(data) == len(inputs)):
        stop()
    app, st, mk, p8 = data['final'], data['stock'], data['mk2'], data.get('p8')
    end = B + len(app)
    u32 = lambda d, a: struct.unpack_from('<I', d, a - B)[0]

    # [start] --------------------------------------------------------------------------------------------------------
    lit = UPLOAD_LIT - B
    diff = [B + i for i in range(0x1000) if app[i] != st[i] and (inplace or not lit <= i < lit + 4)]
    check('start', 'image head + SH-4 start-up 0x08000000..0x08001000 stock%s' % (' (the upload literal too: in place)' if inplace else
          ' except the upload literal %#x' % UPLOAD_LIT), not diff, 'differs at %s' % [hex(a) for a in diff[:8]])

    # [chain] --------------------------------------------------------------------------------------------------------
    if inplace:
        # the stock start-up calls Pioneer's uploader directly (no safety net in these builds), the uploader and its pools
        # stock: the program it sends is the one at the 700's own place, 0x08001000
        refs = [B + 4 * i for i, v in enumerate(memoryview(app)[:len(app) & ~3].cast('I')) if v & 0x1fffffff == UPLOADER]
        check('chain', 'in place: the start-up literal %#x calls Pioneer\'s uploader %#x directly, no other literal word points at it'
              % (UPLOAD_LIT, UPLOADER), u32(app, UPLOAD_LIT) == u32(st, UPLOAD_LIT) and u32(st, UPLOAD_LIT) & 0x1fffffff == UPLOADER
              and refs == [UPLOAD_LIT], str([hex(a) for a in refs[:6]]))
        diff = [B + i for lo, hi in (UPL_MODULE, SIZE_GETTERS) for i in range(lo - B, hi - B) if app[i] != st[i]]
        check('chain', 'uploader module %#x..%#x and size getters stock, blob pointers + version literal included' % UPL_MODULE,
              not diff, str([hex(a) for a in diff[:8]]))
        base = DSP700[0]
        if not check('chain', 'the stock DSP program place %#x..%#x inside the image' % DSP700, DSP700[1] <= end):
            stop()
    else:
        base = chain_failsafe(app, st, final_p, upd_p, end, u32, check, stop)
    dsp_checks(app, st, mk, p8, base, inplace, check)

    print('RESULT: %d/%d%s' % (sum(res), len(res), '' if all(res) else '  BRICK GUARD FAILED - do not pack'))
    sys.exit(0 if all(res) else 1)


def chain_failsafe(app, st, final_p, upd_p, end, u32, check, stop):
    """[chain] of the safety-net builds (route B, Combined dsp / dspcpu): the program base the pointers name"""
    import failsafe as F
    from sh4asm import Asm
    fs = u32(app, UPLOAD_LIT) & 0x1fffffff
    if not check('chain', 'upload literal -> a failsafe wrapper in the image (%#x), not the uploader itself' % fs,
                 B + 0x1000 <= fs < end and fs != UPLOADER):
        stop()
    a0 = Asm(fs); a0.src(F.source(0, False)); a0.assemble()
    orig = u32(app, a0.labels['L_orig'])
    asm = Asm(fs); asm.src(F.source(orig, False)); code = asm.assemble()
    tst = Asm(fs); tst.src(F.source(orig, True)); tcode = tst.assemble()
    got = app[fs - B:fs - B + len(code)]
    check('chain', 'failsafe %#x..%#x = failsafe.py byte for byte, the player build (not the emulator test build)' % (fs, fs + len(code)),
          got == code, 'TEST MODE (the wrapper ignores the upload result)' if got == tcode else 'differs')
    unp = F.upd_low(upd_p)[F.UNP_SRC:F.UNP_SRC + F.UNP_LEN]
    check('chain', 'failsafe\'s unpacker copy = the stock UPD\'s flash %#x..%#x' % (F.UNP_SRC, F.UNP_SRC + F.UNP_LEN),
          app[fs - B + len(code):fs - B + len(code) + F.UNP_LEN] == unp and asm.labels['fs_unp'] == fs + len(code))
    # the routine the failsafe calls must call the uploader (mov.l @(disp,pc),Rn ... jsr @Rn), or be it
    up_lit = None
    if (orig & 0x1fffffff) == UPLOADER:
        up_lit = a0.labels['L_orig']
    elif B + 0x1000 <= (orig & 0x1fffffff) < end:
        regs, pc = {}, orig & 0x1fffffff
        for _ in range(32):
            h = struct.unpack_from('<H', app, pc - B)[0]
            if h >> 12 == 0xd:
                la = (pc & ~3) + 4 + (h & 0xff) * 4
                regs[(h >> 8) & 15] = (la, u32(app, la))
            elif h & 0xf0ff == 0x400b and (regs.get((h >> 8) & 15, (0, 0))[1] & 0x1fffffff) == UPLOADER:
                up_lit = regs[(h >> 8) & 15][0]
                break
            elif h == 0x000b:
                break
            pc += 2
    check('chain', 'the failsafe\'s target %#x calls Pioneer\'s uploader %#x' % (orig, UPLOADER), up_lit is not None)
    refs = [B + 4 * i for i, v in enumerate(memoryview(app)[:len(app) & ~3].cast('I')) if v & 0x1fffffff == UPLOADER]
    check('chain', 'no other literal word points at the uploader (only %s)' % (hex(up_lit) if up_lit else '-'),
          refs == [up_lit], str([hex(a) for a in refs[:6]]))
    skip = set()
    for a in list(UPL_POOL) + [DSP_VER_LIT]:
        skip.update(range(a - B, a - B + 4))
    sy = final_p + '.syms.json'
    LD = json.load(open(sy)).get('lldsp') if os.path.exists(sy) else None
    global FLAC_SH4                                # [mk2-dsp]: the FLAC rodata tables (MK2_KNOWN_FLAC)
    FLAC_SH4 = bool(json.load(open(sy)).get('flac')) if os.path.exists(sy) else False
    if LD:                                         # the flac variant: the module upload literal, checked below
        skip.update(range(LL_LIT - B, LL_LIT - B + 4))
    diff = [B + i for lo, hi in (UPL_MODULE, SIZE_GETTERS) for i in range(lo - B, hi - B) if app[i] != st[i] and i not in skip]
    check('chain', 'uploader module %#x..%#x and size getters stock except the 4 blob pointers + the version literal%s'
          % (UPL_MODULE + (' + the module upload literal %#x (flac variant)' % LL_LIT if LD else '',)), not diff,
          str([hex(a) for a in diff[:8]]))
    base = u32(app, min(UPL_POOL)) & 0x1fffffff
    if LD:
        ll_upload(app, st, LD, base, end, u32, check)
    ptr_ok = all(u32(app, a) == 0xa0000000 | (base + o) for a, o in UPL_POOL.items()) and \
        u32(app, DSP_VER_LIT) == 0xa0000000 | base
    sizes = (u32(app, 0x08d78ac4), u32(app, 0x08d78ac8))
    if not check('chain', 'one DSP program at %#x (uncached pointers + version literal agree), sizes %#x / %#x = stock, '
                 'inside the image' % ((base,) + sizes),
                 ptr_ok and sizes == (0xd750, 0x5f4c0) and base % 16 == 0 and B + 0x1000 <= base and base + PROG_LEN <= end):
        stop()
    sy = final_p + '.syms.json'
    if os.path.exists(sy):
        S = json.load(open(sy))
        check('chain', 'symbols agree: failsafe_test false, dsp_base %#x' % base,
              not S.get('failsafe_test') and S.get('dsp_base', base) == base and S.get('failsafe', fs) == fs)
    return base


def ll_upload(app, st, LD, base, end, u32, check):
    """(the flac variant) [chain]: the uploader's state-3 literal -> ll_up, the module it sends"""
    import zlib
    sys.path.insert(0, os.path.join(HERE, 'lldsp'))
    import build_lldsp as bl
    up, mod_at, mod_len = LD['ll_up'], LD['module_at'], LD['module_len']
    code, labels = bl.assemble_up(up, mod_at, mod_len)
    ok_lit = (LL_LIT, LL_LIT_VAL, LL_HPIW, LL_BASE) == (bl.LIT, bl.LIT_VAL, bl.HPI_WRITE, bl.LLDM_BASE) and \
        u32(st, LL_LIT) == LL_LIT_VAL and u32(app, LL_LIT) == up and labels['ll_up'] == up
    check('chain', 'flac: the state-3 literal %#x (stock %#x, the DDR size getter) -> ll_up %#x only' % (LL_LIT, LL_LIT_VAL, up),
          ok_lit, '%#x' % u32(app, LL_LIT))
    check('chain', 'flac: ll_up %#x..%#x = build_lldsp.up_source byte for byte (block writer %#x, module %#x -> DSP %#x, %d B, '
          'then the getter)' % (up, up + len(code), LL_HPIW, mod_at, LL_BASE, mod_len),
          app[up - B:up - B + len(code)] == code and up + len(code) <= end)
    hdr = struct.unpack_from('<4I', app, mod_at - B)
    crc = zlib.crc32(app[mod_at - B + 16:mod_at - B + mod_len]) & 0xffffffff
    check('chain', 'flac: the module at %#x after the uploaded program (ends %#x), header LLM1 / size / CRC-32, below '
          '0xc2000000 in the DSP' % (mod_at, base + PROG_LEN),
          base + PROG_LEN <= mod_at and mod_at + mod_len <= up and mod_at % 32 == 0 and hdr[0] == 0x314d4c4c and
          hdr[1] == mod_len and hdr[2] == crc == LD['module_crc'] and LL_BASE + mod_len <= 0xc2000000,
          'hdr %s crc %#x' % ([hex(x) for x in hdr], crc))


def dsp_checks(app, st, mk, p8, base, inplace, check):
    """[dsp-l2] [emif] [mk2] [mk2-dsp] on the program at base (p8: the port8 app, None in place)"""
    # [dsp-l2] -------------------------------------------------------------------------------------------------------
    prog = app[base - B:base - B + PROG_LEN]
    sprog = st[DSP700[0] - B:DSP700[1] - B]
    if not inplace:
        p8prog = p8[DSP700[0] - B:DSP700[1] - B]
        check('dsp-l2', 'L2 part (%#x bytes) = the port8 build\'s' % L2_LEN, prog[:L2_LEN] == p8prog[:L2_LEN])
    o2a = lambda o: L2_BASE + o - 0x10          # program offset <-> L2 address (L2 part)
    a2o = lambda a: a - L2_BASE + 0x10
    want = {}
    for mvk_pc, mvkh_pc, reg, old, new in L2_DECLARED:
        for pc, sv, nv in ((mvk_pc, old & 0xffff, new & 0xffff), (mvkh_pc, old >> 16, new >> 16)):
            want[a2o(pc)] = (sv, nv)
    wdiff = sorted({o & ~3 for o in range(L2_LEN) if prog[o] != sprog[o]})
    stock_l2 = inplace and not wdiff            # in place: the stock L2 part (Combined full / no8hc / flac) is fine too
    ok_set = wdiff == sorted(want) or stock_l2
    ok_val = True
    for o, (sv, nv) in want.items():
        ws, wf = struct.unpack_from('<I', sprog, o)[0], struct.unpack_from('<I', prog, o)[0]
        ok_val &= (ws >> 2) & 0xf == 0xa and (ws >> 7) & 0xffff == sv and ((wf >> 7) & 0xffff == nv or stock_l2) and \
            (ws & ~(0xffff << 7)) == (wf & ~(0xffff << 7))
    ok_l2 = all(0x11800000 <= v < 0x11840000 for d in L2_DECLARED for v in d[3:5]) and \
        all(not START_UP[0] <= d[i] < START_UP[1] for d in L2_DECLARED for i in (0, 1))
    check('dsp-l2', 'L2 part = the stock 700\'s %sexcept the %d declared words (%d mvk/mvkh table pairs)%s'
          % ('(in place: unchanged, or the stock) ' if inplace else '', len(want), len(L2_DECLARED),
             (' - here: unchanged' if stock_l2 else ' - here: the declared words' if ok_set else '') if inplace else ''),
          ok_set, 'differing words at %s' % [hex(o2a(o)) for o in wdiff if o not in want][:8] +
          ', declared but stock: %s' % [hex(o2a(o)) for o in want if o not in wdiff][:8])
    check('dsp-l2', 'declared words: only their constant fields, stock -> port8 values, L2 table addresses outside the start-up',
          ok_val and ok_l2)
    if not inplace:
        sp_p8 = sorted({o & ~3 for o in range(L2_LEN) if p8prog[o] != sprog[o]})
        check('dsp-l2', 'the port8 build itself changes exactly the declared L2 words', sp_p8 == sorted(want),
              str([hex(o2a(o)) for o in sp_p8 if o not in want][:8]))

    # [emif] ---------------------------------------------------------------------------------------------------------
    for (lo, hi), name in ((START_UP, 'start-up code'), (EMIF_RTN, 'EMIFB SDRAM set-up routine')):
        check('emif', '%s L2 %#x..%#x stock' % (name, lo, hi), prog[a2o(lo):a2o(hi)] == sprog[a2o(lo):a2o(hi)])
    l2pairs = const_pairs(prog[0x10:L2_LEN], L2_BASE)
    pv = {pc: v for pc, r, v in l2pairs}
    sdcr_at = [pc for pc, r, v in l2pairs if v == SDCR_ADDR]
    check('emif', 'SDCR writes (%#x): %s at %s (bit 14 NM, 16-bit bus)' % (SDCR_ADDR, ' / '.join('%#010x' % v for v in SDCR_700.values()),
          ' '.join('%#x' % a for a in SDCR_700)),
          sdcr_at == [0x118029e8] and all(pv.get(pc) == v for pc, v in SDCR_700.items()) and all(v & 0x4000 for v in list(SDCR_700.values())[:2]),
          str({hex(pc): hex(pv.get(pc, 0)) for pc in SDCR_700}))
    w = struct.unpack_from('<I', prog, a2o(SDRCR_MVK[0]))[0]
    check('emif', 'SDRCR refresh = %d (mvk at %#x)' % (SDRCR_MVK[1], SDRCR_MVK[0]),
          (w >> 2) & 0x1f == 0x0a and (w >> 7) & 0xffff == SDRCR_MVK[1])
    ddr = prog[DDR_HDR + 0x10:]
    sddr = sprog[DDR_HDR + 0x10:]
    allp = l2pairs + const_pairs(ddr, 0xc0000000)
    sallp = const_pairs(sprog[0x10:L2_LEN], L2_BASE) + const_pairs(sddr, 0xc0000000)
    hw, shw = [p for p in allp if periph(p[2])], [p for p in sallp if periph(p[2])]
    check('emif', 'peripheral-register constants of the whole program: the stock %d, at their stock sites' % len(shw),
          hw == shw, 'added %s removed %s' % ([(hex(a), r, hex(v)) for a, r, v in hw if (a, r, v) not in shw][:4],
                                               [(hex(a), r, hex(v)) for a, r, v in shw if (a, r, v) not in hw][:4]))
    check('emif', 'DDR header stock', prog[DDR_HDR:DDR_HDR + 0x10] == sprog[DDR_HDR:DDR_HDR + 0x10])

    # [mk2] ----------------------------------------------------------------------------------------------------------
    mprog = mk[MK2_DSP[0] - B:MK2_DSP[1] - B]
    mpv = {pc: v for pc, r, v in const_pairs(mprog[0x10:0x10 + MK2_L2_LEN], L2_BASE)}
    check('mk2', 'reference: the MK2 start-up sets its board up with them (%s)' % ', '.join('%#010x' % v for v in MK2_BOARD),
          all(mpv.get(pc) == v for pc, v in MK2_BOARD_AT.items()) and mpv.get(0x11803028) == SDCR_ADDR)
    bad = [(hex(a), r, hex(v)) for a, r, v in allp if v in MK2_BOARD]
    check('mk2', 'no MK2 board constant loaded anywhere in the DSP program (L2 + DDR)', not bad, str(bad[:4]))
    raw = [hex(base + i) for i in range(len(prog) - 3) if struct.unpack_from('<I', prog, i)[0] in MK2_BOARD]
    check('mk2', 'no MK2 board constant as a word at any byte offset of the program', not raw, str(raw[:4]))
    img = [hex(B + 4 * i) for i, v in enumerate(memoryview(app)[:len(app) & ~3].cast('I')) if v in MK2_BOARD]
    check('mk2', 'no MK2 board constant as an aligned word anywhere in the image', not img, str(img[:4]))

    # [mk2-dsp] ------------------------------------------------------------------------------------------------------
    only = mk2_only(mprog, sprog)
    hits = find_blocks(app, only)
    unknown, misplaced = [], []
    for o, ps in sorted(hits.items()):
        for p in ps:
            a = B + p
            k = MK2_KNOWN.get(o)
            inside = base <= a < base + PROG_LEN
            if k is None and FLAC_SH4 and o in MK2_KNOWN_FLAC:
                m = MK2_KNOWN_FLAC[o]
                ob = dict(only)[o]
                if inside or mk[m - B:m - B + len(ob)] != ob or MK2_DSP[0] <= m < MK2_DSP[1]:
                    misplaced.append('flac MK2 +%#x at %#x (MK2 SH-4 %#x)' % (o, a, m))
                continue
            if k is None:
                unknown.append('MK2 +%#x at %#x' % (o, a))
            elif (k[0] == 'dsp' and a != base + k[1]) or (k[0] == 'sh4' and inside):
                misplaced.append('MK2 +%#x at %#x' % (o, a))
    check('mk2-dsp', 'no MK2-only DSP block in the image but the %d known ones%s (%d MK2-only blocks of %#x bytes searched at every '
          'byte offset; %d occurrences)' % (len(MK2_KNOWN), ' + the %d FLAC rodata ones' % len(MK2_KNOWN_FLAC) if FLAC_SH4 else '',
                                            len(only), len(mprog), sum(len(v) for v in hits.values())),
          not unknown, '; '.join(unknown[:6]) + (' ... %d' % len(unknown) if len(unknown) > 6 else ''))
    check('mk2-dsp', 'the known ones only where declared (port8 packets in the program, the CRC-8 table%s outside it)' % (
          ' and the FLAC rodata tables (= the MK2 SH-4 bytes)' if FLAC_SH4 else ''),
          not misplaced, '; '.join(misplaced[:6]))


if __name__ == '__main__':
    main()
