"""XDJ-700 v1.15: FINE TEMPO - the pitch fader in 0.01 % steps while BPM WITH TWO DECIMALS is ON, the exact stock steps
while it is OFF (Tweaks stage 17 / Combined stage 15j).

Built on the output of the earlier stages (chainable; it only rewrites stock code and one stock table in place).

How the stock fader reaches the tempo
-------------------------------------
* The panel M16C sends the fader as two 16-bit words in every report (bytes 4..5 = the slider, 6..7 = its centre
  reference): a 10-bit A/D value summed over 16 samples and shifted left by 2, so 0..0xFFC0 in steps of 4, one A/D step
  = 64 counts. The panel is not changed by this stage (the update stays main-only).
* FUN_08d49e68 (called from FUN_08d4bdb2 with the two words, on every pass of that loop) keeps a 96 / 48 hysteresis on
  both words (a new report moves the tracked value only when it is >= 0x60 away, then to 0x30 short of it), then
  converts (TBL[r] * |d| in a 32-bit mul.l, the unsigned divide FUN_08e1c09c, `neg` on the p <= c side, mov.w):
      p > c:   q =  trunc(TBL[r] * (p - c) / (0xFCFF - c))
      p <= c:  q = -trunc(TBL[r] * (c - p) / (c - 0x0300))
  r = TEMPO RANGE (word 0x0b6c4014: 0 = +-6 %, 1 = +-10 %, 2 = +-16 %, 3 = WIDE), TBL = the longs at 0x080b7d50
  {300, 200, 320, 200}; q -> halfword 0x0b6c4090 (read by nothing else). FADER_TEMPO (halfword 0x0b6c4088, signed,
  0.01 %) = q * {2, 5, 5, 50}[r] (16-bit: shll / shll2 + add / muls.w), clamped to +-LIM[r] (the halfwords at
  0x080b7d60 {600, 1000, 1600, 10000}), 0 while TEMPO RESET is on; the speed word 0x0b6c408c = FUN_08d37032(tempo).
  So the tempo moves in 0.02 / 0.05 / 0.05 / 0.5 % steps (Pioneer's published resolution), coarser than the A/D delivers
  (about 0.012 / 0.02 / 0.032 / 0.2 % per A/D step around the centre).
* The conversion exists twice: the fresh-report path (0x08d49f56..0x08d4a0c6, after the hysteresis moved a word) and the
  recompute path (0x08d4a2f8..0x08d4a4e0: no fresh report, or the fader moved less than the hysteresis, or a range
  change). The recompute path therefore runs on every pass while the fader stands still, from the tracked words.
  Both compute a coarse copy at 0x0b6c4092 (+-(200 * d / span) * 50, 0.5 % steps, for the takeover arrows) from the
  literal 200 and `mov #50,r1`, not from TBL.

What this patch does
--------------------
* TBL = LIM: {600, 1000, 1600, 10000}, so q_fine = trunc(LIM[r] * |d| / span) is the fine tempo in 0.01 %;
* the two range-dispatch blocks after the conversion (fresh 0x08d4a03a..0x08d4a089, recompute 0x08d4a3e6..0x08d4a433;
  stock: FADER_TEMPO = q * {2, 5, 5, 50}[r]) are rewritten in place, each into one block for every range:
      range unsigned > 3:  straight to the clamp, FADER_TEMPO not written (as stock);
      bit 0 of the byte at VAR_BP (BPM WITH TWO DECIMALS: 0 OFF / 1 ON) picks the mode:
      OFF  FADER_TEMPO = q_fine - sign(q_fine) * (|q_fine| mod MUL[r])     (= the stock value, see below)
      ON   FADER_TEMPO = 0 if |q_fine| < MUL[r] (the stock 0.00 band), q_fine otherwise
  MUL = {2, 5, 5, 50}: a .byte table in the block (read by mova), the VAR_BP address the long after it; then the stock
  clamp to +-LIM[r], the TEMPO RESET and the speed word, as before. |q| mod MUL is a restoring division: the divisor
  MUL << 16 halved 17 times, subtracted while it fits (exact for every |q| <= 32768 < MUL << 17).
* OFF = stock, exactly. TBL = LIM / MUL exactly (300 = 600 / 2, 200 = 1000 / 5, 320 = 1600 / 5, 200 = 10000 / 50), so
  with T = trunc(LIM * X / span) (X = |d|, the same 32-bit product and unsigned divide as stock):
      trunc(T / MUL) = trunc(LIM * X / (MUL * span)) = trunc(TBL * X / span) = stock's |q|
  (nested floor division of non-negative integers), and OFF writes sign * MUL * trunc(T / MUL) = stock's q * MUL. The
  16-bit stores agree while T <= 32767 (32768 on the negative side): then stock's |q| * MUL <= T fits as well. That
  holds for every fader word whenever the centre reference word is 0x0452..0xFBAD (and below 0x0300 / above 0xFCFF,
  where one of the two divides gives 0 and the other stays far below 32767); only a centre reference within
  0x0301..0x0451 or 0xFBAE..0xFCFE (1.2 to 1.7 % from either end of the A/D scale - the panel reads the fader's centre,
  about 0x8000) could make the two differ, where the tempo value itself reaches the 16-bit limit (at the window edges
  only on WIDE, where stock's value still fits; deeper inside stock's own value wraps too). verify_tempo proves the domain over every centre word, the block over every q, and runs
  OFF against the input (stock) handler on the interpreter.
* ON = the 0.00 band: stock's tempo is 0 exactly when trunc(TBL * |d| / span) == 0, i.e. LIM * |d| < MUL * span, i.e.
  trunc(LIM * |d| / span) < MUL: the band test is stock's zero region, position for position, and the centre detent
  reads 0.00 wherever stock reads 0.00 (the hysteresis leaves the tracked word 48 counts short of the fader, far inside
  the band: |d| < span / TBL, about 100 to 160 counts). Leaving the band, the first value is the fine value at that
  position: at least the stock first step (+-MUL: 0.02 / 0.05 / 0.05 / 0.5 %) and less than two. It is exactly +-MUL
  only within the first fine step past the edge; a slow move steps the tracked word by 48 counts, so it typically shows
  0.02 / 0.05-0.06 / 0.07 / 0.6 %. Then every A/D step moves the tempo by about 0.012 / 0.02 / 0.032 / 0.2 %. Everywhere
  |FADER_TEMPO_on| - |FADER_TEMPO_off| is in 0 .. MUL - 1.
* A switch with the fader standing still: the recompute path runs on every pass of FUN_08d4bdb2, so the next pass
  writes the tempo of the new mode (and the speed word); nothing waits for a fader movement.
* Each block keeps its range register (fresh r2 from @r12 as stock, recompute r14) for the clamp and uses only r0, r1,
  r4..r7 and T, which the clamp rewrites before it reads them (r4: `exts.w r5,r4` before the speed call); MACL and MACH
  are not touched (T is dead at the clamp: its `shll r2` / `shll r14` sets T before anything reads it). The branches into the blocks are the stock ones to
  their first instruction only. The coarse copy 0x0b6c4092 (`mov #50,r1` before the block), the clamp, the TEMPO RESET,
  the speed word and every reader stay as they are; LIM * d < 2^31 for every 16-bit d (the stock unsigned divide).
* VAR_BP: `--bp <syms>` (the BPM WITH TWO DECIMALS stage's syms, key bp.VAR_BP: Tweaks stage 16, built before this
  one) puts its address into both blocks. Without it (Combined: the BPM stage bp19 comes after this stage) both words
  hold a placeholder, the address of the block's own MUL[1] byte (5: bit 0 set, so the fine steps always), and the syms
  give the two words (BP_POOL) for the later stage: build_bpm2.py --tempo writes bp.VAR_BP into them.
* TW_TEMPO_FINE=0 writes nothing (the output = the input: the stock 0.02 / 0.05 / 0.05 / 0.5 % steps in both modes).

usage: build_tempo.py <in app (previous stage)> <out app> [--bp <syms with bp.VAR_BP>]
"""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sh4asm import Asm

B = 0x08000000
FN, FN_END = 0x08d49e68, 0x08d4a6d2                   # the fader handler (its body; pools inside)
TBL = 0x080b7d50                                      # 4 longs: the steps per half travel
LIM = 0x080b7d60                                      # 4 halfwords: the clamp (also read at 0x08d42e78: kept)
TBL_STOCK = (300, 200, 320, 200)
LIM_STOCK = (600, 1000, 1600, 10000)
MUL_STOCK = (2, 5, 5, 50)
TBL_POOL = (0x08d4a18c, 0x08d4a4a4)                   # the two pool words that point at TBL (P2 0xa80b7d50)
LIM_POOL = (0x08d4a1a8, 0x08d4a4bc, 0x08d42e78)
NOP = 0x0009
Q_POOL = (0x08d4a198, 0x08d4a4b0)                     # &q (0x0b6c4090) of the fresh / recompute copy
FT_POOL = (0x08d4a1a4, 0x08d4a4b8)                    # &FADER_TEMPO (0x0b6c4088)

# the two rewritten blocks: (first, clamp = the block's end and its stock merge, range register, &q pool, &FT pool, name)
ZB = [(0x08d4a03a, 0x08d4a08a, 'r2', Q_POOL[0], FT_POOL[0], 'fresh'),
      (0x08d4a3e6, 0x08d4a434, 'r14', Q_POOL[1], FT_POOL[1], 'recompute')]


def block_src(rr):
    """the block's code (labels CLAMP / PQ / PFT / TAB from the caller); TAB = MUL bytes, TAB + 4 = &VAR_BP"""
    head = '    mov.l @r12,r2\n' if rr == 'r2' else ''   # (fresh: the range word, as stock; recompute: r14 holds it)
    return head + f"""
    mov #3,r1
    cmp/hi r1,{rr}            ; range > 3 (unsigned): FADER_TEMPO not written, as stock
    bt CLAMP
    mov.l PQ,r5
    mov.l PFT,r1
    mov.w @r5,r6              ; q_fine (s16, sign-extended)
    mova TAB,r0
    mov.b @(r0,{rr}),r4       ; MUL[r]: 2 / 5 / 5 / 50 (positive bytes)
    mov r6,r7
    cmp/pz r7
    bt L_abs
    neg r7,r7                 ; r7 = |q|
L_abs:
    mov.l @(4,r0),r5          ; &VAR_BP (BPM WITH TWO DECIMALS: 0 OFF / 1 ON)
    mov.b @r5,r5
    shlr r5                   ; T = bit 0
    bt L_on
    mov r4,r5                 ; OFF: r7 = |q| mod MUL (restoring division, divisor MUL << 16 .. MUL)
    shll16 r5
L_div:
    cmp/hs r5,r7
    bf L_nx
    sub r5,r7
L_nx:
    shlr r5
    cmp/hs r4,r5
    bt L_div
    cmp/pz r6
    bt L_pos
    neg r7,r7
L_pos:
    bra L_st
    sub r7,r6                 ; (delay slot) q - sign(q) * (|q| mod MUL): the stock value
L_on:
    cmp/ge r4,r7              ; ON: |q| >= MUL: outside the band
    bt L_st
    mov #0,r6                 ; inside: 0.00 (stock's zero region)
L_st:
    bra CLAMP
    mov.w r6,@r1              ; (delay slot) FADER_TEMPO
CODE_END:
"""


def toggle_block(lo, clamp, rr, pq, pft, var):
    """the block lo..clamp; var = the VAR_BP address, or None (the placeholder TAB + 1); returns (bytes, syms)"""
    code = block_src(rr)
    a0 = Asm(lo, {'CLAMP': clamp, 'PQ': pq, 'PFT': pft, 'TAB': (clamp - 8) & ~3})
    a0.src(code)
    n_code = len(a0.assemble())
    tab = (lo + n_code + 3) & ~3                      # the data: the first 4-aligned word after the code
    pre, post = (tab - lo - n_code) // 2, (clamp - tab - 8) // 2
    assert post >= 0, f'block {lo:#x}: {n_code} code bytes + 8 data bytes do not fit before the clamp {clamp:#x}'
    word = var if var is not None else tab + 1        # placeholder: the MUL[1] byte (5, bit 0 set: the fine steps)
    a = Asm(lo, {'CLAMP': clamp, 'PQ': pq, 'PFT': pft})
    a.src(code + '    nop\n' * pre + 'TAB:\n    .byte ' + ', '.join(map(str, MUL_STOCK)) + '\nBPW:\n    .long '
          + f'{word:#x}\n' + '    nop\n' * post)
    out = a.assemble()
    assert len(out) == clamp - lo and a.labels['TAB'] == tab and tab % 4 == 0 and a.labels['BPW'] == tab + 4, \
        'toggle block layout'
    assert a.labels['CODE_END'] == lo + n_code
    return out, {'lo': lo, 'clamp': clamp, 'tab': tab, 'bp_pool': tab + 4, 'bp_word': word,
                 'pad': [[lo + n_code, tab], [tab + 8, clamp]], 'range_reg': rr,
                 'listing': [[pc, d.hex(), line] for pc, d, line in a.listing]}


# the stock range dispatch blocks around the sites (whole, so a moved or re-hooked handler is refused)
BLOCKS = {
    0x08d4a03a: [0x62c2, 0x2228, 0x8908, 0x6023, 0x8801, 0x890b, 0x8802, 0x8911, 0x8803, 0x8917, 0xa01c, 0x0009,
                 0xd551, 0xd153, 0x6651, 0x4600, 0xa016, 0x2161,
                 0xd14e, 0x6611, 0xd150, 0x6463, 0x4408, 0x346c, 0xa00e, 0x2141,
                 0xdd4a, 0xd14c, 0x66d1, 0x6e63, 0x4e08, 0x3e6c, 0xa006, 0x21e1,
                 0xd546, 0xd748, 0x6b51, 0x21bf, 0x0c1a, 0x27c1,
                 0xd747, 0x4200, 0xd145, 0x6023, 0x067d, 0x6511, 0x3567],
    0x08d4a3e6: [0x2ee8, 0x8908, 0x60e3, 0x8801, 0x890b, 0x8802, 0x8911, 0x8803, 0x8917, 0xa01c, 0x0009,
                 0xd52c, 0xd12e, 0x6651, 0x4600, 0xa016, 0x2161,
                 0xd529, 0xd12b, 0x6651, 0x6263, 0x4208, 0x326c, 0xa00e, 0x2121,
                 0xd525, 0xd127, 0x6651, 0x6263, 0x4208, 0x326c, 0xa006, 0x2121,
                 0xd521, 0xd423, 0x6651, 0x216f, 0x071a, 0x2471,
                 0xdb21, 0x4e00, 0xd11f, 0x60e3, 0x06bd, 0x6511, 0x3567],
    # the coarse copy's `mov #50,r1` (kept: range 3's stock multiply read it) and the TBL loads of both copies
    0x08d49faa: [0xe132, 0x026a, 0x210f],
    0x08d4a020: [0xe132, 0x210f],
    0x08d4a360: [0xe132, 0x066a, 0x210f],
    0x08d4a3ca: [0xe132, 0x056a, 0x210f],
    0x08d49f88: [0x052e],                             # mov.l @(r0,r2),r5   (TBL[r], fresh, p <= c)
    0x08d4a002: [0x01ee],                             # mov.l @(r0,r14),r1  (TBL[r], fresh, p > c)
    0x08d4a33a: [0x0d2e],                             # mov.l @(r0,r2),r13  (TBL[r], recompute, p <= c)
    0x08d4a3ac: [0x0d2e],                             # mov.l @(r0,r2),r13  (TBL[r], recompute, p > c)
}
WORDS = {0x08d4a198: 0x0b6c4090, 0x08d4a4b0: 0x0b6c4090, 0x08d4a1a4: 0x0b6c4088, 0x08d4a4b8: 0x0b6c4088,
         0x08d4a19c: 0x0b6c4092, 0x08d4a4a8: 0x0b6c4092, 0x08d4a188: 0x0b6c4014, 0x08d4a4a0: 0x0b6c4014,
         0x08d4a190: 0x08e1c09c, 0x08d4a4ac: 0x08e1c09c, 0x08d4a1b0: 0x08d37032, 0x08d4a6dc: 0x08d37032,
         0x08d4a1ac: 0x0b6c4300, 0x08d4a6d8: 0x0b6c4300}


def main():
    args = sys.argv[1:]
    bp_syms = None
    if '--bp' in args:
        k = args.index('--bp')
        bp_syms = args[k + 1]
        del args[k:k + 2]
    assert len(args) == 2, __doc__
    src = open(args[0], 'rb').read()
    img = bytearray(src)
    fine = os.environ.get('TW_TEMPO_FINE', '1')
    assert fine in ('0', '1'), 'TW_TEMPO_FINE must be 0 or 1'
    var = None
    if bp_syms:
        var = json.load(open(bp_syms))['bp']['VAR_BP']
        assert isinstance(var, int) and 0x08000000 < var < 0x0c000000 and var % 4 == 0, f'bp.VAR_BP {var!r}'
    u16 = lambda a: struct.unpack_from('<H', img, a - B)[0]
    u32 = lambda a: struct.unpack_from('<I', img, a - B)[0]
    # the stock handler and its tables, exactly (a stage before this one that touched them is refused)
    assert struct.unpack_from('<4I', img, TBL - B) == TBL_STOCK, 'TBL 0x080b7d50 is not the stock {300, 200, 320, 200}'
    assert struct.unpack_from('<4h', img, LIM - B) == LIM_STOCK, 'LIM 0x080b7d60 is not the stock {600, 1000, 1600, 10000}'
    for a in TBL_POOL:
        assert u32(a) == 0xa0000000 | TBL, f'TBL pool word {a:#x}'
    for a in LIM_POOL:
        assert u32(a) == 0xa0000000 | LIM, f'LIM pool word {a:#x}'
    for a, v in WORDS.items():
        assert u32(a) == v, f'handler pool word {a:#x} != {v:#x}'
    for a, ws in BLOCKS.items():
        assert [u16(a + 2 * i) for i in range(len(ws))] == ws, f'stock code block {a:#x} changed'
    assert struct.unpack_from('<6H', img, FN - B) == (0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6, 0x4f22, 0x4f12), 'FUN_08d49e68 prologue'
    # nothing else in the image points at TBL (it is the handler's alone)
    refs = [B + o for o in range(0, len(img) - 3, 4)
            if struct.unpack_from('<I', img, o)[0] & 0x1fffffff in range(TBL, TBL + 16)]
    assert sorted(refs) == sorted(TBL_POOL), f'TBL referenced elsewhere: {[hex(x) for x in refs]}'
    edits, zsy = [], {}
    if fine == '1':
        struct.pack_into('<4I', img, TBL - B, *LIM_STOCK)
        for lo, clamp, rr, pq, pft, name in ZB:
            code, zs = toggle_block(lo, clamp, rr, pq, pft, var)
            # the placeholder / VAR_BP word must differ from the stock code in all 4 bytes (a later writer of it
            # then changes only bytes this stage owns)
            assert all(code[zs['bp_pool'] - lo + i] != src[zs['bp_pool'] - B + i] for i in range(4)) or var is not None
            for i in range(0, len(code), 2):
                a = lo + i
                edits.append([a, u16(a), struct.unpack_from('<H', code, i)[0], f'{name} toggle block'])
            img[lo - B:clamp - B] = code
            zsy[name] = zs
    open(args[1], 'wb').write(img)
    print(f"fine tempo: {'on' if fine == '1' else 'OFF (TW_TEMPO_FINE=0: output = input)'}; TBL {TBL:#x} "
          f"{TBL_STOCK} -> {LIM_STOCK if fine == '1' else TBL_STOCK}, {len(edits)} halfwords in FUN_08d49e68 (both range "
          f"blocks: VAR_BP bit 0 = 1 the 0.00 band then 0.01 % steps, 0 the stock steps; VAR_BP "
          f"{'%#x' % var if var is not None else 'placeholder (a later stage fills it; fine steps until then)'})")
    print("sha256", hashlib.sha256(img).hexdigest())
    json.dump({'FINE': int(fine), 'TBL': TBL, 'LIM': LIM, 'TBL_OLD': list(TBL_STOCK), 'TBL_NEW': list(LIM_STOCK),
               'LIM_VALUES': list(LIM_STOCK), 'MUL_OLD': list(MUL_STOCK), 'FN': FN, 'FN_END': FN_END,
               'EDITS': edits, 'BLOCKS': zsy, 'MUL': list(MUL_STOCK), 'Q_POOL': list(Q_POOL), 'FT_POOL': list(FT_POOL),
               'VAR_BP': var, 'BP_POOL': [zsy[n]['bp_pool'] for n in ('fresh', 'recompute')] if zsy else [],
               'BP_PLACEHOLDER': [zsy[n]['tab'] + 1 for n in ('fresh', 'recompute')] if zsy else [],
               'FADER_TEMPO': 0x0b6c4088, 'Q': 0x0b6c4090, 'COARSE': 0x0b6c4092, 'SPEED': 0x0b6c408c,
               'RANGE': 0x0b6c4014, 'TEMPO_RESET': 0x0b6c4300},
              open(args[1] + '.syms.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
