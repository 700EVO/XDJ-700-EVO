"""slot9.py: the XDJ-1000MK2's 9-slot list-renew table on route B (MK2CORE_SLOT9).  See docs/ROUTE_B.md "the renew
table".

The MK2 keeps its list-renew decisions (Tot_MInfoRenewTASK: a TAG LIST / History / playlist edit moved or removed a
track that a deck or a hot cue holds) in a 9-entry table 0x0c7a4614 (entry 0 = the track's own slot, 1..8 = hot cues
A..H; 3 pairs {flag, value}: A = new list position -> record +0x14, B = new count -> +0x10, C -> +0x04) after its renew
control struct, then the deck's own record (table 2, MK2 0x0c7a46ec = 700 0x0a8be400).  Its three readers are all on
route B already as code: the copied list-flag walk (FUN_09312f76), the copied core handler (FUN_093441d8, slots 0..8)
and the deck's LEAD2 0x08d4e030 (the 700's copy of the twin 0x0949a150).  The handler reads a private, correctly sized
9-entry copy (T9 = RAM(0x0c7a4614), 0x08c061f4) that nothing wrote; the 700's renew writers fill only its own 4 slots
(0x0a8be3a0, base shared with table 2 at +0x60).  Here:
  T9      the private copy becomes the live table: the walk's pool word -> T9 with the MK2's count `mov #5` (LIST_SCAN not
          applied: transplant.py), LEAD2's base word -> T9 (LEAD_POOL); a 0x18-byte zero pad after it (the walk reads a
          10th entry, the MK2's T2.0: transplant asserts nothing is laid out or points there)
  gate    FUN_08d96c44 (= MK2 FUN_094f401e) accepts slots 1..8 (GATE, 15 halfwords; the MK2's 8-way switch)
  pred    the two 'anything to renew' predicates FUN_08d95a26 / FUN_08d97ca0 (MK2 FUN_094f3194 / 0x094f4df0, loops 1..8)
          test slots 4..8 too: rn9_pa / rn9_p5 on their gate pool words, active on the slot-3 call only
  writers the five writers' state(3) call (WRITERS) goes through rn9_w1..5: rn9_fill builds the new 9-entry table in a RAM
          staging copy (slots 0..3 from the 700's area, unflagged pairs {0, 0} as the MK2's clear leaves them; slots 4..8
          by the MK2 loop rule = the 700's own unrolled slot body, own8's 9-record mirror mra) and copies it into T9 in
          one call-free loop just before state(3): T9 never shows a partial pass
  media   W1 / W3 keep their media parameter in r8, which their slot-3 block reuses: rn9_s1 / rn9_s3 stash it at their
          slot-3 gate calls (STASH: `jmp` to the callee with the writer's pr - a stash has no frame)
  A3      the core's hot cue notification bytes (MK2 0x0d5ae824 / 5, the copied writers' pool words) go to the deck's
          own 0x0b6c3d48 / 49 again (transplant.py A3), so the 700's consumer FUN_08d3c198 runs; its setter pool word
          (A3_POOL) -> sync_08d4b0bc: the consumer reads the o8 mirror right after the core wrote it, the MK2's twin
          reads live
  F2'     LEAD2's record getter pool word (LEAD_SYNC_POOL) -> sync_08d2e214 (mirror_sync, then the getter), the point
          where the twin reads the live ctx
Nothing of the DSP changes (G0: slot9/g0, the copied sender writes 7 words, desc +0x90.. is read by nothing).
MK2CORE_SLOT9=0 (transplant.py): none of this, byte for byte."""
import struct

# ------------------------------------------------------------------ addresses (e3e50775 = 58b03a39 values asserted)
T9_MK2 = 0x0c7a4614                     # the MK2 table (RAM() of it = T9)
T9_SIZE, PAD_SIZE = 9 * 0x18, 0x18
OLD_AREA = 0x0a8be3a0                   # the 700 writers' 4 slots (+0..+0x5f) and table 2 (+0x60..+0x8f)
TABLE2 = 0x0a8be400
STATE_SET = 0x08cfa17e                  # the renew state setter (MK2 0x09444876)
GATE = 0x08d96c44                       # FUN_08d96c44 = MK2 FUN_094f401e
RESOLVER = 0x08d9589c                   # FUN_08d9589c = MK2 FUN_094f300c (req, &A, &B, buf16)
CFUN = 0x08cfb460                       # = MK2 0x09445d44 (W5: &req[3], buf)
CUE0 = 0x08d37952                       # W3's slot-3 gate part (own8's o8_cue0 behind it)
MRA_STOCK = 0x08c1ab30                  # own8's 'mra' (asserted against the own8 layout)
LEAD_FN = 0x08d4e030                    # LEAD2 (MK2 twin 0x0949a150)
LEAD_POOL, LEAD_POOL_OLD, LEAD_READER = 0x08d4e1d8, 0x0a8be3a0, 0x08d4e046
LEAD_SYNC_POOL, LEAD_SYNC_FN, LEAD_SYNC_READER = 0x08d4e1dc, 0x08d2e214, 0x08d4e062
A3_POOL, A3_FN, A3_READERS = 0x08d3c3a8, 0x08d4b0bc, (0x08d3c1ae, 0x08d3c1fa, 0x08d3c232)
A3_BYTES = (0x0b6c3d48, 0x0b6c3d49)     # the deck's own notification bytes (MK2 0x0d5ae824 / 0x0d5ae825)
A3_MK2 = (0x0d5ae824, 0x0d5ae825)
A3_WORDS_MK2 = (0x0932f43c, 0x09349604)  # the copied core's pool words for them (writers)
A3_CONSUMER, A3_DEAD = 0x08d3c198, 0x08d3c1ec   # the 700 consumer (deck loop pool 0x08d4be98); FUN_08d3c1ec: no caller
# W: (name, pool of the state(3) call, its loader, the pool's other loaders (r4), stock function)
WRITERS = [(1, 0x08d95884, 0x08d957ea, {0x08d95842: 0}, 0x08d95110),
           (2, 0x08d963b4, 0x08d96222, {0x08d96278: 0, 0x08d96328: 0, 0x08d9633e: 1, 0x08d9639c: 0}, 0x08d95b9c),
           (3, 0x08d96bec, 0x08d96a24, {0x08d96a7c: 0}, 0x08d962a4),
           (4, 0x08d9745c, 0x08d972fc, {0x08d97350: 0, 0x08d973fe: 0, 0x08d97414: 1}, 0x08d97054),
           (5, 0x08d97c88, 0x08d97bf2, {0x08d97c48: 0}, 0x08d97370)]
MK2_WRITERS = {1: 0x094f29e8, 2: 0x094f32e4, 3: 0x094f386c, 4: 0x094f44a0, 5: 0x094f4754}
# predicates: (label, pool, loaders -> r4)
PREDS = [('rn9_pa', 0x08d95b90, {0x08d95a94: 1, 0x08d95ab2: 2, 0x08d95ad2: 3}, 0x08d95a26),
         ('rn9_p5', 0x08d97e60, {0x08d97d70: 1, 0x08d97dac: 2, 0x08d97dea: 3}, 0x08d97ca0)]
# media stashes: (label, pool, stock value, loaders -> r4, the writer's `mov r4,r8`)
STASH = [('rn9_s1', 0x08d95874, GATE, {0x08d9567a: 2, 0x08d9572e: 3}, 0x08d95122, 1),
         ('rn9_s3', 0x08d96bd8, CUE0, {0x08d9693a: 3}, 0x08d962b8, 3)]
# W3's state(3) call: r15 = its frame base there (the slot-3 debug call's 5 pushes popped by `add #20` at 0x08d969e4)
W3_REQ3 = 12                            # @(12,r15) = the carried req[3] (700 0x08d96778 / MK2 uStack_44)
# the gate: FUN_08d96c44's switch 1..3 -> the MK2's range 1..8
GATE_AT = 0x08d96c4c
GATE_OLD = (0x6043, 0x8801, 0x8d06, 0xee01, 0x8802, 0x8905, 0x8803, 0x8905, 0xa020, 0x0009, 0xa003, 0xe201, 0xa001,
            0xe202, 0xe203)
GATE_NEW = (0x6043,                     # mov r4,r0
            0xee01,                     # mov #1,r14 (stock: the delay slot of 0x08d96c50, always executed)
            0x70ff,                     # add #-1,r0
            0xe108,                     # mov #8,r1
            0x3012,                     # cmp/hs r1,r0: k-1 >= 8 unsigned = k not in 1..8
            0x8923,                     # bt 0x08d96ca0 (the stock reject: r0 = 0)
            0xa007,                     # bra 0x08d96c6a (the stock continue)
            0x6243,                     # mov r4,r2 (delay slot: r2 = k, as each stock case does)
            0x0009, 0x0009, 0x0009, 0x0009, 0x0009, 0x0009, 0x0009)
assert len(GATE_OLD) == len(GATE_NEW) == 15
# the RN9 RAM block (single task: Tot_MInfoRenewTASK; not reentrant): vars, the work area, the staging copy T9'
V_MEDIA, V_MOK, V_ERR, V_RUNS = 0x00, 0x04, 0x08, 0x0c
W_REQ, W_A, W_B, W_OLDB, W_BUF = 0x10, 0x2c, 0x30, 0x34, 0x38      # req 7 words, A, B, oldB, buf 16 bytes
STG = 0x50                                                          # staging T9' (0xd8)
RN9_SIZE = 0x128
assert W_BUF + 0x10 <= STG and STG + T9_SIZE <= RN9_SIZE and W_BUF + 4 <= 60   # mov.l @(disp,Rn): disp <= 60
FPM = 0xffe7ffff                        # FPSCR PR / SZ cleared after a C call (the compiler's own sequence)
W2_SKIP = (5, 0x17, 0x28, 0x16, 0x32)   # W2: kinds that are not renewed (the MK2's cmp/eq #5 / #23 / #40 / #22 / #50)
NSTACK_RN9, NSTACK_PRED = 20, 12        # bytes the writer / predicate shims push (verify_slot9 recomputes them)
# the old area words rn9_fill reads (its only reader besides the stock writers and the boot clear FUN_08cf321c)


def layout(rc):
    """the RN9 block at rc (16-aligned) -> (addresses, the next free RAM)"""
    base = (rc + 15) & ~15
    return {'base': base, 'media': base + V_MEDIA, 'mok': base + V_MOK, 'err': base + V_ERR, 'runs': base + V_RUNS,
            'req': base + W_REQ, 'a': base + W_A, 'b': base + W_B, 'oldb': base + W_OLDB, 'buf': base + W_BUF,
            'staging': base + STG, 'size': RN9_SIZE}, base + RN9_SIZE


def _fpm(lit):
    return ['sts fpscr,r1', 'mov.l %s,r2' % lit, 'and r2,r1', 'lds r1,fpscr']


def sync_lines(t):
    """the SYNC_BEFORE template (transplant.py): mirror_sync, then a tail jump to t with the caller's pr"""
    return ['.align 4', 'sync_%08x:' % t, 'sts.l pr,@-r15', 'mov.l L_sb1_%08x,r0' % t, 'jsr @r0', 'nop',
            'lds.l @r15+,pr', 'mov.l L_sb2_%08x,r0' % t, 'jmp @r0', 'nop', '.align 4',
            'L_sb1_%08x: .long mirror_sync' % t, 'L_sb2_%08x: .long %#x' % (t, t)]


def routines(rn9, t9, mra):
    """the shim-area lines: rn9_w1..5 + rn9_fill (with the publish loop), rn9_pa / rn9_p5, rn9_s1 / rn9_s3 and the two
    sync shims.  r8..r14, MACH, MACL, GBR and PR are kept for the callers (no mul / mac: indexes by shifts); the
    predicate shims extend the caller's r14 accumulator (its documented OR)."""
    L = ['.align 4']
    # ---- the five writer entries: r4 != 3 -> the setter as before; r4 == 3 -> rn9_fill(N), then the setter (r4 = 3)
    for n in range(1, 6):
        L += ['rn9_w%d:' % n, 'mov r4,r0', 'cmp/eq #3,r0', 'bf rn9_pass']
        if n == 3:
            # the carried req[3] of W3's frame, read before anything is pushed (r15 = W3's frame base here)
            L += ['mov.l @(%d,r15),r0' % W3_REQ3, 'mov.l L_s9v_w3,r1', 'mov.l r0,@(%d,r1)' % (W_REQ + 12)]
        L += ['sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov.l r9,@-r15', 'mov.l r10,@-r15', 'mov.l r11,@-r15',
              'bra rn9_fill', 'mov #%d,r8' % n]
    L += ['rn9_pass:', 'mov.l L_s9set0,r0', 'jmp @r0', 'nop', '.align 4', 'L_s9set0: .long %#x' % STATE_SET,
          'L_s9v_w3: .long %#x' % rn9['base']]
    # ---- rn9_fill: r8 = N; r9 = k, r10 = rec (mra + k x 0x68), r11 = the staging entry (T9' + k x 0x18)
    # 1. slots 0..3 from the 700 writer's area: {flag, value} when the flag is set, else {0, 0}
    L += ['.align 4', 'rn9_fill:', 'mov.l L_s9old,r1', 'mov.l L_s9v,r2', 'add #%d,r2' % STG, 'mov #12,r3',
          's9_c0:', 'mov.l @r1+,r0', 'tst r0,r0', 'bt s9_c0z', 'mov.l @r1+,r4', 'mov.l r0,@r2', 'bra s9_c0n',
          'mov.l r4,@(4,r2)',
          's9_c0z:', 'add #4,r1', 'mov.l r0,@r2', 'mov.l r0,@(4,r2)',
          's9_c0n:', 'dt r3', 'bf/s s9_c0', 'add #8,r2']
    # 2. entries 4..8 zero (30 words; r2 = T9' + 0x60)
    L += ['mov #30,r3', 'mov #0,r0', 's9_z:', 'mov.l r0,@r2', 'dt r3', 'bf/s s9_z', 'add #4,r2']
    # 3. the media of W1 / W3 (stashed at their slot-3 gate calls); none stashed -> counted, no slot 4..8 flagged
    L += ['mov.l L_s9v,r1', 'mov r8,r0', 'cmp/eq #1,r0', 'bt s9_m', 'cmp/eq #3,r0', 'bf s9_k4',
          's9_m:', 'mov.l @(%d,r1),r0' % V_MOK, 'tst r0,r0', 'bf s9_mok',
          'mov.l @(%d,r1),r0' % V_ERR, 'add #1,r0', 'mov.l r0,@(%d,r1)' % V_ERR, 'bra s9_pub', 'nop',
          's9_mok:', 'mov #0,r0', 'mov.l r0,@(%d,r1)' % V_MOK,
          's9_k4:', 'mov #4,r9',
          's9_loop:', 'mov r9,r0', 'shll2 r0', 'shll r0',                       # r0 = k x 8
          'mov r0,r10', 'mov r0,r1', 'shll2 r1', 'add r1,r10', 'shll r1', 'add r1,r10',   # k x 0x68
          'mov.l L_s9mra,r1', 'add r1,r10',
          'mov r0,r11', 'shll r0', 'add r0,r11',                                  # k x 0x18
          'mov.l L_s9v,r1', 'add #%d,r1' % STG, 'add r1,r11',
          'mov.l L_s9gate,r0', 'jsr @r0', 'mov r9,r4'] + _fpm('L_s9fpm') + ['cmp/eq #1,r0', 'bf s9_next']
    L += ['mov r8,r0', 'cmp/eq #4,r0', 'bt s9_w4', 'cmp/eq #1,r0', 'bt s9_med', 'cmp/eq #3,r0', 'bt s9_med3',
          'cmp/eq #2,r0', 'bt s9_kind2',
          # W5: (u16)rec[0] == 7 || (s16)(rec[0] >> 16) == 5
          'mov.l @r10,r1', 'extu.w r1,r0', 'cmp/eq #7,r0', 'bt s9_ld', 'shlr16 r1', 'exts.w r1,r0', 'cmp/eq #5,r0',
          'bt s9_ld', 'bra s9_next', 'nop',
          's9_kind2:', 'mov.l @r10,r0', 'extu.w r0,r0'] + sum([['cmp/eq #%d,r0' % k, 'bt s9_next'] for k in W2_SKIP], []) + [
          'bra s9_ld', 'nop',
          's9_med:', 'mov.l @r10,r1', 'bra s9_mcmp', 'extu.w r1,r1',
          # W3: the carried req[3] (the previous loaded slot's record +0, the 700's and the MK2's own quirk)
          's9_med3:', 'mov.l L_s9v,r1', 'mov.l @(%d,r1),r1' % (W_REQ + 12), 'extu.w r1,r1']
    L += ['s9_mcmp:', 'mov.l L_s9v,r2', 'mov.l @(%d,r2),r2' % V_MEDIA, 'cmp/eq r1,r2', 'bf s9_next',
          # req = {rec+0x18, rec+0x1c, rec+0x14, rec+0, rec+4, rec+8, rec+0xc}, oldB = rec+0x10
          's9_ld:', 'mov.l L_s9v,r1']
    for i, off in enumerate((0x18, 0x1c, 0x14, 0x0, 0x4, 0x8, 0xc)):
        L += ['mov.l @(%d,r10),r0' % off, 'mov.l r0,@(%d,r1)' % (W_REQ + 4 * i)]
    L += ['mov.l @(16,r10),r0', 'mov.l r0,@(%d,r1)' % W_OLDB,
          'mov r1,r4', 'add #%d,r4' % W_REQ, 'mov r1,r5', 'add #%d,r5' % W_A, 'mov r1,r6', 'add #%d,r6' % W_B,
          'mov r1,r7', 'add #%d,r7' % W_BUF, 'mov.l L_s9res,r0', 'jsr @r0', 'nop'] + _fpm('L_s9fpm') + [
          'cmp/eq #1,r0', 'bf s9_next', 'mov.l L_s9v,r1',
          # W3: B == 0 -> {1, 0, 1, 0}
          'mov r8,r0', 'cmp/eq #3,r0', 'bf s9_ab', 'mov.l @(%d,r1),r0' % W_B, 'tst r0,r0', 'bf s9_ab',
          'mov #1,r0', 'mov.l r0,@r11', 'mov.l r0,@(8,r11)', 'mov #0,r0', 'mov.l r0,@(4,r11)', 'bra s9_next',
          'mov.l r0,@(12,r11)',
          # A != req[2] -> {1, A}; B != oldB -> {1, B} (both read after the call, as the stock code does)
          's9_ab:', 'mov.l @(%d,r1),r2' % W_A, 'mov.l @(%d,r1),r3' % (W_REQ + 8), 'cmp/eq r2,r3', 'bt s9_b',
          'mov #1,r0', 'mov.l r0,@r11', 'mov.l r2,@(4,r11)',
          's9_b:', 'mov.l @(%d,r1),r2' % W_B, 'mov.l @(%d,r1),r3' % W_OLDB, 'cmp/eq r2,r3', 'bt s9_c',
          'mov #1,r0', 'mov.l r0,@(8,r11)', 'mov.l r2,@(12,r11)',
          's9_c:', 'mov r8,r0', 'cmp/eq #5,r0', 'bf s9_next',
          # W5: C(&req[3], buf) == 1 -> {1, buf[1]}
          'mov r1,r4', 'add #%d,r4' % (W_REQ + 12), 'mov r1,r5', 'add #%d,r5' % W_BUF, 'mov.l L_s9cf,r0', 'jsr @r0',
          'nop'] + _fpm('L_s9fpm') + [
          'cmp/eq #1,r0', 'bf s9_next', 'mov.l L_s9v,r1', 'mov.l @(%d,r1),r2' % (W_BUF + 4), 'mov #1,r0',
          'mov.l r0,@(16,r11)', 'bra s9_next', 'mov.l r2,@(20,r11)',
          's9_w4:', 'mov #1,r0', 'mov.l r0,@r11', 'mov.l r0,@(8,r11)', 'mov #0,r0', 'mov.l r0,@(4,r11)',
          'mov.l r0,@(12,r11)',
          's9_next:', 'add #1,r9', 'mov r9,r0', 'cmp/eq #9,r0', 'bf s9_loop']
    # 4. publish: T9' -> T9, 54 words, no call; then the run count
    L += ['s9_pub:', 'mov.l L_s9v,r1', 'add #%d,r1' % STG, 'mov.l L_s9t9,r2', 'mov #54,r3',
          's9_p:', 'mov.l @r1+,r0', 'mov.l r0,@r2', 'dt r3', 'bf/s s9_p', 'add #4,r2',
          'mov.l L_s9v,r1', 'mov.l @(%d,r1),r0' % V_RUNS, 'add #1,r0', 'mov.l r0,@(%d,r1)' % V_RUNS,
          'mov.l @r15+,r11', 'mov.l @r15+,r10', 'mov.l @r15+,r9', 'mov.l @r15+,r8', 'lds.l @r15+,pr',
          'mov #3,r4', 'mov.l L_s9set,r0', 'jmp @r0', 'nop', '.align 4',
          'L_s9old: .long %#x' % OLD_AREA, 'L_s9v: .long %#x' % rn9['base'], 'L_s9mra: .long %#x' % mra,
          'L_s9gate: .long %#x' % GATE, 'L_s9fpm: .long %#x' % FPM, 'L_s9res: .long %#x' % RESOLVER,
          'L_s9cf: .long %#x' % CFUN, 'L_s9t9: .long %#x' % t9, 'L_s9set: .long %#x' % STATE_SET]
    # (bt / bf reach 256 bytes: a conditional branch to a far label becomes the inverted branch over a bra)
    FAR = ('s9_next', 's9_w4', 's9_ld', 's9_loop', 's9_kind2', 's9_med', 's9_med3', 's9_pub')
    out, n = [], 0
    for l in L:
        if l.split(' ')[0] in ('bt', 'bf') and l.split(' ')[1] in FAR:
            out += ['%s s9_x%d' % ('bf' if l.startswith('bt') else 'bt', n), 'bra %s' % l.split(' ')[1], 'nop',
                    's9_x%d:' % n]
            n += 1
        else:
            out.append(l)
    L = out
    # ---- the predicates: r4 != 3 -> the gate as before; r4 == 3 -> r0' = gate(3), then slots 4..8 OR'd into the
    # caller's r14 (FUN_08d95a26: (u16)rec == its media r13; FUN_08d97ca0: (u16)rec == 7 || (s16)(rec >> 16) == 5)
    for lab, kind in (('rn9_pa', 'media'), ('rn9_p5', 'kind')):
        p = lab[4:]
        L += ['.align 4', '%s:' % lab, 'mov r4,r0', 'cmp/eq #3,r0', 'bt %s_go' % p, 'mov.l L_%sg,r0' % p, 'jmp @r0', 'nop',
              '%s_go:' % p, 'sts.l pr,@-r15', 'mov.l r8,@-r15', 'mov.l r9,@-r15',
              'mov.l L_%sg,r0' % p, 'jsr @r0', 'nop'] + _fpm('L_%sfp' % p) + ['mov r0,r9', 'mov #4,r8']
        L += ['%s_l:' % p, 'mov.l L_%sg,r0' % p, 'jsr @r0', 'mov r8,r4'] + _fpm('L_%sfp' % p) + [
                  'cmp/eq #1,r0', 'bf %s_n' % p,
                  'mov r8,r0', 'shll2 r0', 'shll r0', 'mov r0,r1', 'shll2 r0', 'add r0,r1', 'shll r0', 'add r0,r1',
                  'mov.l L_%smra,r0' % p, 'add r0,r1', 'mov.l @r1,r1']
        if kind == 'media':
            L += ['extu.w r1,r0', 'cmp/eq r0,r13', 'bf %s_n' % p, 'mov #1,r14']
        else:
            L += ['extu.w r1,r0', 'cmp/eq #7,r0', 'bt %s_y' % p, 'shlr16 r1', 'exts.w r1,r0', 'cmp/eq #5,r0',
                  'bf %s_n' % p, '%s_y:' % p, 'mov #1,r14']
        L += ['%s_n:' % p, 'add #1,r8', 'mov r8,r0', 'cmp/eq #9,r0', 'bf %s_l' % p]
        L += ['mov r9,r0', 'mov.l @r15+,r9', 'mov.l @r15+,r8', 'lds.l @r15+,pr', 'rts', 'nop', '.align 4',
              'L_%sg: .long %#x' % (p, GATE), 'L_%sfp: .long %#x' % (p, FPM), 'L_%smra: .long %#x' % (p, mra)]
    # ---- the media stashes: RN9_MEDIA = r8 (the writer's parameter), RN9_MOK = 1, then the callee with the writer's pr
    for lab, pool, tgt, ld, mv, w in STASH:
        p = lab[4:]
        L += ['.align 4', '%s:' % lab, 'mov.l L_%sv,r1' % p, 'mov.l r8,@(%d,r1)' % V_MEDIA, 'mov #1,r0',
              'mov.l r0,@(%d,r1)' % V_MOK, 'mov.l L_%st,r0' % p]
        L += ['jmp @r0', 'nop']
        L += ['.align 4', 'L_%sv: .long %#x' % (p, rn9['base']), 'L_%st: .long %#x' % (p, tgt)]
    # ---- F2' and the A3 sync: the SYNC_BEFORE template, installed on their own pool words only (apply)
    L += sync_lines(LEAD_SYNC_FN) + sync_lines(A3_FN)
    return L


def pc_loaders(img, base, pool):
    """every `mov.l @(disp,pc),Rn` in the image that loads the word at `pool` -> {pc: n}"""
    out = {}
    lo = max(base, (pool - 4 - 255 * 4) & ~1)
    for pc in range(lo, pool, 2):
        op = struct.unpack_from('<H', img, pc - base)[0]
        if op >> 12 == 0xd and (pc & ~3) + 4 + (op & 0xff) * 4 == pool:
            out[pc] = (op >> 8) & 15
    return out


def r4_at(img, base, loader, n, span=48):
    """the jsr @Rn that follows `loader` and the r4 immediate set before it (or in its delay slot): (jsr pc, imm|None)"""
    jsr, imm = None, None
    for b in range(loader + 2, loader + span, 2):
        x = struct.unpack_from('<H', img, b - base)[0]
        if x >> 8 == 0xe4:
            imm = x & 0xff
        if x == (0x400b | n << 8):
            jsr = b
            d = struct.unpack_from('<H', img, b + 2 - base)[0]
            if d >> 8 == 0xe4:
                imm = d & 0xff
            break
    return jsr, imm


def apply(out, B, L, R, t9):
    """the stock words: the five writer pools, the two predicate pools, the two stash pools, LEAD2's base, F2' and the
    A3 sync pool; the gate's 15 halfwords.  Asserts every old value and every pool's loader set first.  -> sites"""
    u32 = lambda a: struct.unpack_from('<I', out, a - B)[0]
    def put(a, old, new, what):
        assert u32(a) == old, 'slot9: %#x is %#x, not %#x (%s)' % (a, u32(a), old, what)
        struct.pack_into('<I', out, a - B, new)
        sites[a] = [old, new, what]
    sites = {}
    sync = {}
    for n, pool, ld3, others, fn in WRITERS:
        lds = pc_loaders(out, B, pool)
        assert set(lds) == {ld3} | set(others), 'slot9 W%d pool %#x loaders %s' % (n, pool, sorted(map(hex, lds)))
        for ld, r in lds.items():
            j, imm = r4_at(out, B, ld, r)
            assert j is not None and imm == (3 if ld == ld3 else others[ld]), 'slot9 W%d loader %#x r4 %s' % (n, ld, imm)
        put(pool, STATE_SET, L['rn9_w%d' % n], 'W%d state(3) -> rn9_w%d' % (n, n))
    for lab, pool, lds_want, fn in PREDS:
        lds = pc_loaders(out, B, pool)
        assert set(lds) == set(lds_want), 'slot9 %s pool %#x loaders %s' % (lab, pool, sorted(map(hex, lds)))
        for ld, r in lds.items():
            j, imm = r4_at(out, B, ld, r)
            assert j is not None and imm == lds_want[ld], 'slot9 %s loader %#x r4 %s' % (lab, ld, imm)
        put(pool, GATE, L[lab], '%s: the predicate FUN_%08x slots 4..8' % (lab, fn))
    for lab, pool, tgt, lds_want, mv, w in STASH:
        lds = pc_loaders(out, B, pool)
        assert set(lds) == set(lds_want), 'slot9 %s pool %#x loaders %s' % (lab, pool, sorted(map(hex, lds)))
        for ld, r in lds.items():
            j, imm = r4_at(out, B, ld, r)
            assert j is not None and imm == lds_want[ld], 'slot9 %s loader %#x r4 %s' % (lab, ld, imm)
        assert struct.unpack_from('<H', out, mv - B)[0] == 0x6843, 'slot9 %s: %#x not mov r4,r8' % (lab, mv)
        put(pool, tgt, L[lab], '%s: W%d media stash, then %#x' % (lab, w, tgt))
    assert set(pc_loaders(out, B, LEAD_POOL)) == {LEAD_READER}, 'slot9: LEAD2 base pool readers'
    put(LEAD_POOL, LEAD_POOL_OLD, t9, 'LEAD2 0x08d4e030 table base -> T9')
    assert set(pc_loaders(out, B, LEAD_SYNC_POOL)) == {LEAD_SYNC_READER}, 'slot9: LEAD2 getter pool readers'
    assert set(pc_loaders(out, B, A3_POOL)) == set(A3_READERS), 'slot9: A3 setter pool readers'
    for pool, fn in ((LEAD_SYNC_POOL, LEAD_SYNC_FN), (A3_POOL, A3_FN)):
        assert u32(pool) == fn
        struct.pack_into('<I', out, pool - B, L['sync_%08x' % fn])
        sync[pool] = [fn, L['sync_%08x' % fn], 'F2\'' if pool == LEAD_SYNC_POOL else 'A3 sync']
    got = struct.unpack_from('<15H', out, GATE_AT - B)
    assert got == GATE_OLD, 'slot9: gate bytes %s' % [hex(h) for h in got]
    struct.pack_into('<15H', out, GATE_AT - B, *GATE_NEW)
    R('slot9 (T4-10e v2): T9 %#x; writers %s; predicates %s; stashes %s; LEAD2 base %#x -> T9; F2\' %#x -> %#x; A3 sync '
      '%#x -> %#x; gate %#x..%#x 1..3 -> 1..8' % (
          t9, ' '.join('%#x' % w[1] for w in WRITERS), ' '.join('%#x' % p[1] for p in PREDS),
          ' '.join('%#x' % s[1] for s in STASH), LEAD_POOL, LEAD_SYNC_POOL, L['sync_%08x' % LEAD_SYNC_FN], A3_POOL,
          L['sync_%08x' % A3_FN], GATE_AT, GATE_AT + 30))
    return sites, sync
