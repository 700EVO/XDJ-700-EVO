#!/usr/bin/env python3
"""verify_slot9.py <transplant output.bin>: independent checks of slot9.py / MK2CORE_SLOT9.
The stock XDJ-1000MK2 is the authority.
Static: the knob = the image; T9 = RAM(0x0c7a4614) and its zero pad; the copied walk (MK2 words), the handler's words;
LEAD2's base; the gate's 15 halfwords and the MK2's 8-way switch; every patched pool word (value, loader set, r4); the
media stashes (r8 = the writer's parameter on every CFG path to the stash call); the shims' callee-saved discipline,
their pushes (the stack rule's F_rn9 / F_pred), the publish loop; the predicates' r13 / r14 facts; W3's frame at its
state(3) call; P-NEG (the current hot cue -1: the setter's call sites and route (b)'s no-store facts on both images);
the MK2 writers' loop facts; A3; F2'; the G0 guard (the SH-4 half); the old 4-slot area's users.
Interpreter (the built image and the stock MK2 app; the same stub functions on both sides):
  T1 the gate against MK2 FUN_094f401e (k = -2..10) and against its own stock bytes (k = 1..3)
  T2 each writer W1..W5 from its entry to its state(3) call against the MK2 twin: T9 (+ T2) byte for byte, T9 untouched
     before the publish (every stub entry), the callee-saved registers at the setter; crafted cases
  T2b rn9's rule engine for k = 1..3 = the stock writer's own slot blocks (5 writers, the old area)
  T3 the predicates against MK2 FUN_094f3194 / 0x094f4df0
  T4 the copied walk against the MK2's 0x0931304e on the same T2 + T9 (each of the 33 flags alone, none, the pad)
  T5 LEAD2 + F2' against MK2 0x0949a150 (cur -1..8 x flag x A x id equal / not, a stale mirror)
  T7 A3: the 700 consumer FUN_08d3c198 through the copied words (every byte A / B); T7c the same with a stale mirror
  T8 the chain W4 -> walk -> LEAD2
Prints PASS / FAIL per check and 'RESULT: n/n'."""
import json, os, random, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fw import FW, B, phys
from sh4emu import CPU, EmuError
import slot9 as S9

src = sys.argv[1]
img = open(src, 'rb').read()
S = json.load(open(src + '.syms.json'))
L = S['labels']
s9 = S.get('slot9') or {}
spans = {tuple(int(x, 16) for x in k.split('-')): v for k, v in S['spans'].items()}
f7, fm = FW('700'), FW('mk2')
res = []


def check(name, ok, info=''):
    res.append(bool(ok))
    print(('PASS  ' if ok else 'FAIL  ') + name + ('' if ok else '  (%s)' % str(info)[:400]))


def C(a):
    for (lo, hi), nlo in spans.items():
        if lo <= a < hi:
            return nlo + (a - lo)
    return None


def RAM(a):
    for lo, hi, nlo in S['ram']:
        if lo <= a < hi:
            return nlo + (a - lo)
    return None


u32 = lambda b, a: struct.unpack_from('<I', b, a - B)[0]
u16 = lambda b, a: struct.unpack_from('<H', b, a - B)[0]
WORDS = struct.unpack_from('<%dI' % (len(img) // 4), img, 0)
def holders(v):
    return [B + 4 * i for i, w in enumerate(WORDS) if w == v]
def in_copy(a):
    return any(nlo <= a < nlo + (hi - lo) for (lo, hi), nlo in spans.items())


ON = bool(s9.get('on'))
T9 = RAM(S9.T9_MK2)
print('MK2CORE_SLOT9 %s, T9 %#x' % (ON, T9))
# ================================================================== static: the knob
walk_pool, walk_cnt = C(0x09313114), C(0x09313088)
if not ON:
    check('knob off: the walk = LIST_SCAN (0x0a8be3a0, mov #2), LEAD2 base 0x0a8be3a0, the writer / predicate / stash '
          'pools stock, the gate bytes stock, no rn9 label, the A3 words private',
          u32(img, walk_pool) == 0x0a8be3a0 and u16(img, walk_cnt) == 0xe402 and u32(img, S9.LEAD_POOL) == 0x0a8be3a0 and
          all(u32(img, w[1]) == S9.STATE_SET for w in S9.WRITERS) and all(u32(img, p[1]) == S9.GATE for p in S9.PREDS) and
          struct.unpack_from('<15H', img, S9.GATE_AT - B) == S9.GATE_OLD and not any(k.startswith('rn9_') for k in L) and
          all(u32(img, C(w)) == RAM(g) for w, g in zip(S9.A3_WORDS_MK2, S9.A3_MK2)), '')
    print('RESULT: %d/%d' % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
rn9 = s9['rn9']
# the 16-byte PTN5 byte slot follows the last block (list8 F, else RN9) and ends it
_p5 = S.get('ptn5')
# MK2CORE_FLAC: the flac variant's tail follows PTN5 (transplant.py's rule): each MK2 FLAC static range at
# the next 16-aligned address + its MK2 low nibble, a 16-byte gap after it, then the heap words {break, end} (16-aligned),
# which end the block; the other variants end with PTN5.  -> the address the PTN5 slot must end at (None: a tail that is
# not laid out by that rule)
def _blk_end(S):
    fl = S.get('flac')
    if not fl:
        return S['ram_end']
    at = S['ptn5'] + 16
    for lo, hi, n in fl['private']:
        at = (at + 15) & ~15
        if n != at + (lo & 15):
            return None
        at += (hi - lo) + 16
    at = (at + 15) & ~15
    return S['ptn5'] + 16 if fl['heap_words'] == at and at + 16 == S['ram_end'] else None
_ends = lambda e: e == S['ram_end'] if _p5 is None else (e + 15) & ~15 == _p5 and _p5 + 16 == _blk_end(S)
check('the symbol file = the image: T9, the RN9 block, the sites (old -> new), the gate, the walk words',
      s9['t9'] == T9 and all(u32(img, int(a, 16)) == v[1] for a, v in s9['sites'].items()) and
      all(u32(img, int(a, 16)) == v[1] for a, v in s9['sync'].items()) and
      list(struct.unpack_from('<15H', img, S9.GATE_AT - B)) == s9['gate'][2] and s9['gate'][2] == list(S9.GATE_NEW) and
      s9['walk']['pool_value'] == u32(img, walk_pool) and
      # MK2CORE_LIST8: list8's G / F follow RN9 (16-aligned), and end the block (verify_list8 V3)
      ((rn9['base'] + S9.RN9_SIZE + 15) & ~15 == S['list8']['G'] and
       _ends(S['list8']['F'] + S['list8']['f_size']) if (S.get('list8') or {}).get('on') else
       _ends(rn9['base'] + S9.RN9_SIZE)), s9.get('walk'))
# ================================================================== static: T9 and its pad
pad = (T9 + S9.T9_SIZE, T9 + S9.T9_SIZE + S9.PAD_SIZE)
check('T9 = RAM(0x0c7a4614) = %#x (word aligned, the private copy the handler reads); the pad %#x..%#x lies in no RAM entry '
      'and no word of the image points into it or into T9[-1] (%#x..%#x)' % (T9, pad[0], pad[1], T9 - 0x18, T9),
      T9 % 4 == 0 and s9['pad'] == list(pad) and
      not any(nlo < pad[1] and pad[0] < nlo + (hi - lo) for lo, hi, nlo in S['ram']) and
      not [i for i, w in enumerate(WORDS) if pad[0] <= phys(w) < pad[1] or T9 - 0x18 <= phys(w) < T9])
# ================================================================== static: the walk and the handler (MK2 words)
dr = [a for a in range(B, B + len(img) - 3, 4) if in_copy(a) and u32(img, a) == S9.TABLE2]
check('the copied walk: pool %#x = T9, count %#x = e405 (the MK2\'s mov #5,r4), its T2 word = 0x0a8be400; the copied '
      'words pointing at 0x0a8be400 are exactly C(0x09313110 / 0x09344704 / 0x093449dc); no copied word at 0x0a8be3a0'
      % (walk_pool, walk_cnt),
      u32(img, walk_pool) == T9 and u16(img, walk_cnt) == 0xe405 == fm.u16(0x09313088) and
      u32(img, C(0x09313110)) == S9.TABLE2 and sorted(dr) == sorted(C(a) for a in (0x09313110, 0x09344704, 0x093449dc))
      and not [a for a in range(B, B + len(img) - 3, 4) if in_copy(a) and u32(img, a) == S9.OLD_AREA], [hex(a) for a in dr])
t9w = sorted(a for a in holders(T9) if in_copy(a))
check('the handler\'s 9-slot words (= T9, live now): the copied words holding T9 are exactly the walk\'s and the '
      'handler\'s two (MK2 0x0934470c / 0x093449c8 = 0x0c7a4614)', t9w == sorted([walk_pool, C(0x0934470c), C(0x093449c8)])
      and fm.u32(0x0934470c) == fm.u32(0x093449c8) == S9.T9_MK2, [hex(a) for a in t9w])
# ================================================================== static: LEAD2
check('LEAD2 0x08d4e030 (twin 0x0949a150): base pool %#x = T9, its single reader %#x; the MK2 twin indexes 0x18 x idx '
      'into its pool 0x0949a208 = 0x0c7a4614; the 700 code 0x08d4e030..0x08d4e1d8 = stock' % (S9.LEAD_POOL, S9.LEAD_READER),
      u32(img, S9.LEAD_POOL) == T9 and set(S9.pc_loaders(img, B, S9.LEAD_POOL)) == {S9.LEAD_READER} and
      fm.u32(0x0949a208) == S9.T9_MK2 and img[0x08d4e030 - B:0x08d4e1d8 - B] == f7.d[0x08d4e030 - B:0x08d4e1d8 - B] and
      u32(img, C(0x09313408)) == S9.LEAD_FN)
# ================================================================== static: the gate
mk2_cases = [(fm.u16(0x094f4028 + 4 * (k - 1) if k > 1 else 0x094f4028)) for k in range(1, 9)]
mk2_sw = all(fm.u16(a) == 0x8800 | k for a, k in ((0x094f4028, 1), (0x094f4030, 2), (0x094f4034, 3), (0x094f4038, 4),
                                                   (0x094f403c, 5), (0x094f4040, 6), (0x094f4044, 7), (0x094f4048, 8)))
mk2_r2 = [fm.u16(0x094f4052 + 4 * i) for i in range(7)] + [fm.u16(0x094f406c)]
check('gate FUN_08d96c44: the 15 new halfwords at %#x (k-1 >= 8 unsigned -> the stock reject 0x08d96ca0, else r2 = k '
      '-> 0x08d96c6a); the MK2 FUN_094f401e switch: cmp/eq #1..#8, mov #k,r2 for k = 1..8' % S9.GATE_AT,
      struct.unpack_from('<15H', img, S9.GATE_AT - B) == S9.GATE_NEW and mk2_sw and
      mk2_r2 == [0xe200 | k for k in range(1, 9)] and f7.d[S9.GATE_AT - B:S9.GATE_AT + 30 - B] ==
      struct.pack('<15H', *S9.GATE_OLD) and img[S9.GATE_AT + 30 - B:0x08d96cac - B] == f7.d[S9.GATE_AT + 30 - B:0x08d96cac - B],
      [hex(h) for h in mk2_r2])
# ================================================================== static: the pool words
okp, badp = True, []
for n, pool, ld3, others, fn in S9.WRITERS:
    lds = S9.pc_loaders(img, B, pool)
    r4s = {ld: S9.r4_at(img, B, ld, r)[1] for ld, r in lds.items()}
    if u32(img, pool) != L['rn9_w%d' % n] or set(lds) != {ld3} | set(others) or r4s != {ld3: 3, **others} or \
            f7.u32(pool) != S9.STATE_SET:
        badp.append(('W%d' % n, hex(pool), {hex(k): v for k, v in r4s.items()}))
for lab, pool, want, fn in S9.PREDS:
    lds = S9.pc_loaders(img, B, pool)
    r4s = {ld: S9.r4_at(img, B, ld, r)[1] for ld, r in lds.items()}
    if u32(img, pool) != L[lab] or r4s != want or f7.u32(pool) != S9.GATE:
        badp.append((lab, hex(pool), {hex(k): v for k, v in r4s.items()}))
for lab, pool, tgt, want, mv, w in S9.STASH:
    lds = S9.pc_loaders(img, B, pool)
    r4s = {ld: S9.r4_at(img, B, ld, r)[1] for ld, r in lds.items()}
    if u32(img, pool) != L[lab] or r4s != want or f7.u32(pool) != tgt:
        badp.append((lab, hex(pool), {hex(k): v for k, v in r4s.items()}))
check('the writer pools (state(3) -> rn9_w1..5, the other readers 0 / 1), the predicate pools (-> rn9_pa / rn9_p5, readers '
      'r4 = 1 / 2 / 3), the stash pools (-> rn9_s1 / rn9_s3): values, the exact loader sets and their r4 (stock values '
      'in the stock 700 app)', not badp, badp)


# ================================================================== static: the media stashes, path-based r8 check
def decode_cfg(fn_lo, fn_hi, start):
    """the instructions reachable from start inside [fn_lo, fn_hi): {pc: successors}; calls fall through"""
    succ, todo = {}, [start]
    while todo:
        pc = todo.pop()
        if pc in succ or not (fn_lo <= pc < fn_hi):
            continue
        op = u16(img, pc)
        nx = []
        if op == 0x000b or (op & 0xf0ff) == 0x402b:               # rts / jmp: the delay slot, then out
            nx = [('ds', pc + 2)]
        elif op >> 12 == 0xa:                                       # bra
            d = op & 0xfff
            nx = [('ds', pc + 2), pc + 4 + 2 * (d - 0x1000 if d & 0x800 else d)]
        elif op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):                   # bt / bf / bt/s / bf/s
            d = op & 0xff
            t = pc + 4 + 2 * (d - 0x100 if d & 0x80 else d)
            nx = ([('ds', pc + 2)] if op >> 8 in (0x8d, 0x8f) else []) + [t, pc + 4 if op >> 8 in (0x8d, 0x8f) else pc + 2]
        elif (op & 0xf0ff) == 0x400b or op >> 12 == 0xb:            # jsr / bsr: delay slot, then the next
            nx = [('ds', pc + 2), pc + 4]
        else:
            nx = [pc + 2]
        succ[pc] = nx
        for x in nx:
            if isinstance(x, tuple):          # a delay slot: executed on the way, no flow of its own
                succ.setdefault(x[1], [])
            else:
                todo.append(x)
    return succ


def writes_r8(pc):
    op = u16(img, pc)
    n = (op >> 8) & 15
    if n != 8:
        return False
    h = op >> 12
    if h in (0x5, 0x6, 0x7, 0x9, 0xd, 0xe):                         # mov.l @(d,Rm) / 6xxx / add #imm / mov.w/l pc / mov #imm
        return True
    if h == 0x3 and (op & 0xf) not in (0x0, 0x2, 0x3, 0x6, 0x7):     # 3nm? arithmetic into Rn (not the compares)
        return True
    if h == 0x2 and (op & 0xf) in (0x9, 0xa, 0xb, 0xe, 0xf):         # and / xor / or / mulu.w..(no: those write MACL)
        return (op & 0xf) in (0x9, 0xa, 0xb)
    if h == 0x4 and (op & 0xff) in (0x00, 0x01, 0x04, 0x05, 0x08, 0x09, 0x10, 0x18, 0x19, 0x20, 0x21, 0x24, 0x25, 0x28,
                                    0x29, 0x0c, 0x0d):
        return True
    if h == 0x0 and (op & 0xff) in (0x29, 0x0a, 0x1a, 0x2a, 0x6a, 0x0c, 0x0d, 0x0e, 0x02, 0x12, 0x22, 0x32, 0x42):
        return True
    return False


stash_bad = []
for lab, pool, tgt, want, mv, w in S9.STASH:
    fn = f7.owner(mv)
    succ = decode_cfg(fn, f7.fn[fn]['hi'] + 1, mv + 2)
    nodes = {pc for pc in succ} | {x[1] for v in succ.values() for x in v if isinstance(x, tuple)}
    W8 = sorted(pc for pc in nodes if writes_r8(pc))
    # everything reachable after an r8 write
    after = set()
    # a write in a delay slot acts on the branch's successors: its owner's successors count
    ds_owner = {x[1]: pc for pc, v in succ.items() for x in v if isinstance(x, tuple)}
    todo = []
    for pc in W8:
        src_ = ds_owner.get(pc, pc)
        todo += [x for x in succ.get(src_, []) if not isinstance(x, tuple)]
    while todo:
        p = todo.pop()
        if p in after:
            continue
        after.add(p)
        todo += [x for x in succ.get(p, []) if not isinstance(x, tuple)]
    for ld in want:
        if ld not in nodes or ld in after:
            stash_bad.append((lab, hex(ld), 'reached' if ld in nodes else 'unreachable', [hex(x) for x in W8]))
check('media stashes: on every control-flow path from the writer\'s mov r4,r8 (0x08d95122 / 0x08d962b8) to each stash '
      'call (0x08d9567a, 0x08d9572e / 0x08d9693a) no instruction writes r8 (CFG walk of the stock function, no site '
      'excluded); both stashes `jmp` to their callee with the writer\'s pr', not stash_bad and
      all(u16(img, L[lab] + o) == 0x402b for lab, o in (('rn9_s1', 10), ('rn9_s3', 10))), stash_bad)
# ================================================================== static: the shims' discipline
import capstone
_md = capstone.Cs(capstone.CS_ARCH_SH, capstone.CS_MODE_SH4)
lab_sorted = sorted((v, k) for k, v in L.items())
def routine_range(name):
    a = L[name]
    nxt = min(v for v, k in lab_sorted if v > a and not k.startswith(('s9_', 'pa_', 'p5_', 'rn9_pass', 'rn9_fill', 'L_')) or
              v > a + 0x600)
    return a, nxt
rn9_lo = min(L[k] for k in L if k.startswith('rn9_'))
rn9_hi = L['sync_%08x' % S9.LEAD_SYNC_FN]
code = img[rn9_lo - B:rn9_hi - B]
ops = struct.unpack_from('<%dH' % (len(code) // 2), code, 0)
pool_lits = set()
for i, op in enumerate(ops):
    if op >> 12 == 0xd:
        pa = ((rn9_lo + 2 * i) & ~3) + 4 + (op & 0xff) * 4
        pool_lits |= {pa, pa + 2}
insn = [(rn9_lo + 2 * i, op) for i, op in enumerate(ops) if rn9_lo + 2 * i not in pool_lits]
bad_ops = [hex(pc) for pc, op in insn if (op & 0xf00f) == 0x0007 or (op & 0xf00f) in (0x0007, 0x300d, 0x3005, 0x000f, 0x400f)
           or (op & 0xf0ff) in (0x400a, 0x401a, 0x401e, 0x4006, 0x4016, 0x4017)]
ds_bad = []
for i, (pc, op) in enumerate(insn):
    if op >> 12 in (0xa, 0xb) or op >> 8 in (0x8d, 0x8f) or (op & 0xf0ff) in (0x400b, 0x402b, 0x0023, 0x0003) or op == 0x000b:
        d = u16(img, pc + 2)
        if d >> 12 in (0x9, 0xd, 0xa, 0xb) or d >> 8 in (0xc7, 0x89, 0x8b, 0x8d, 0x8f) or d == 0x000b or \
                (d & 0xf0ff) in (0x400b, 0x402b, 0x0023, 0x0003):
            ds_bad.append(hex(pc))
check('the slot9 shims (%#x..%#x): no mul.l / mac / dmul*, no lds / ldc to MACH / MACL / GBR; no branch, PC-relative load '
      'or mova in any delay slot (SH-4 slot illegal instruction)' % (rn9_lo, rn9_hi), not bad_ops and not ds_bad,
      (bad_ops, ds_bad))
# pushes: rn9_wN 20 bytes (pr + r8..r11), the predicates 12 (pr + r8 + r9); no add #-n,r15 anywhere in the shims
pushes = {}
for name, start in [('rn9_w%d' % n, 'rn9_w%d' % n) for n in range(1, 6)] + [('rn9_pa', 'pa_go'), ('rn9_p5', 'p5_go')]:
    a, n_ = L[start], 0
    for pc in range(a, a + 40, 2):                # the entry's own pushes: up to its bra into rn9_fill / its first call
        op = u16(img, pc)
        if (op & 0xff0f) == 0x2f06 or op == 0x4f22:
            n_ += 4
        if op >> 12 == 0xa or (op & 0xf0ff) == 0x400b:
            break
    pushes[name] = n_
check('stack: F_rn9 = %d B (pr + r8..r11 in each rn9_wN) <= 24, F_pred = %d B <= 16; no add #-n,r15 in the shims' % (
      pushes['rn9_w1'], pushes['rn9_pa']),
      all(pushes['rn9_w%d' % n] == S9.NSTACK_RN9 <= 24 for n in range(1, 6)) and
      pushes['rn9_pa'] == pushes['rn9_p5'] == S9.NSTACK_PRED <= 16 and
      not [pc for pc, op in insn if (op & 0xff00) == 0x7f00 and op & 0x80], pushes)
# the publish: the only literal = T9 in the shims is L_s9t9; its loader is in s9_pub; the copy loop has no call
t9lits = [a for a in holders(T9) if rn9_lo <= a < rn9_hi]
pub = L['s9_pub']
pub_ops = [u16(img, pc) for pc in range(pub, L['s9_p'] + 10, 2)]
check('publish: the one T9 literal of the shims (L_s9t9 %#x) is loaded only in s9_pub; s9_p (the 54-word copy) makes no '
      'call; the staging copy is the only other destination (the shims hold no other literal into T9..T9+0xd8)' %
      L['L_s9t9'], t9lits == [L['L_s9t9']] and
      [pc for pc, op in insn if op >> 12 == 0xd and ((pc & ~3) + 4 + (op & 0xff) * 4) == L['L_s9t9']] ==
      [pc for pc in range(pub, pub + 8, 2) if u16(img, pc) >> 12 == 0xd and ((pc & ~3) + 4 + (u16(img, pc) & 0xff) * 4) ==
       L['L_s9t9']] and not any((op & 0xf0ff) in (0x400b, 0x402b) or op >> 12 == 0xb for op in pub_ops[4:]) and
      not [a for a in range(rn9_lo, rn9_hi, 4) if T9 < u32(img, a) < T9 + S9.T9_SIZE])
# ================================================================== static: the predicates' r13 / r14, W3's frame
def r_writes(lo, hi, r):
    return [pc for pc in range(lo, hi, 2) if (u16(img, pc) >> 8) & 15 == r and u16(img, pc) >> 12 in (0x6, 0xe, 0x7, 0x5, 0xd, 0x9)]
pa_r14 = r_writes(0x08d95a26, 0x08d95afa, 14)
pa_r13 = r_writes(0x08d95a26, 0x08d95afa, 13)
p5_r14 = r_writes(0x08d97ca0, 0x08d97e2c, 14)
check('the predicates: r14 only mov #0 (0x08d95a3a / 0x08d97cb0), mov #1 (the matches) and the epilogue pop, returned by '
      'mov r14,r0 (0x08d95aec / 0x08d97e20); r13 of FUN_08d95a26 written only at 0x08d95a32 (mov r4,r13) and its pop',
      all(u16(img, pc) in (0xee00, 0xee01, 0x6ef6) for pc in pa_r14 + p5_r14) and
      [pc for pc in pa_r14 if u16(img, pc) == 0xee00] == [0x08d95a3a] and
      [pc for pc in p5_r14 if u16(img, pc) == 0xee00] == [0x08d97cb0] and
      u16(img, 0x08d95aec) == 0x60e3 and u16(img, 0x08d97e20) == 0x60e3 and
      [pc for pc in pa_r13 if u16(img, pc) != 0x6df6] == [0x08d95a32] and u16(img, 0x08d95a32) == 0x6d43,
      ([hex(x) for x in pa_r14], [hex(x) for x in pa_r13], [hex(x) for x in p5_r14]))
w3 = [u16(img, a) for a in range(0x08d969be, 0x08d969e6, 2)]
pushes_w3 = sum(1 for h in w3 if h == 0x7ffc or (h & 0xff0f) == 0x2f06)
check('W3: the slot-3 debug call 0x08d969dc pushes 5 words (4 x add #-4 + mov.l rX,@-r15) and add #20 at 0x08d969e4 pops '
      'them; no other push / pop between 0x08d9693a and the state(3) call 0x08d96a24 (r15 = the frame base there, '
      '@(12,r15) = the carried req[3])', pushes_w3 == 5 and u16(img, 0x08d969e4) == 0x7f14 and
      not [a for a in range(0x08d9693a, 0x08d96a24, 2) if not 0x08d969be <= a < 0x08d969e6 and
           ((u16(img, a) & 0xff0f) in (0x2f06, 0x6f06) or (u16(img, a) & 0xff00) == 0x7f00 or (u16(img, a) & 0xf0ff) == 0x60f6)
           and u16(img, a) != 0x7f14], pushes_w3)
# ================================================================== static: P-NEG
CUR_HC = 0x0b6c41dc
# (a) the setter's call sites (FUN_08d4b0bc, 14 calls in 11 pools): every argument >= 0 - constants, extu.b, A - 1 behind
# tst / bt, the current hot cue itself, pad loops 1..8, hc4's letter + 1; FUN_08d3c1ec (A - 1 without a zero test) dead.
# (b) T9[-1] (route B T9 - 0x18: the last word of the private statics copy of MK2 0x0c3e39fc + the RAM-loop slack) and
# the MK2's table[-1] (0x0c7a45fc / 0x0c7a4600 = its renew control struct +0x10 / +0x14) are never stored non-zero.
setter_sites = {}
for pool in holders(S9.A3_FN):
    for ld, r in S9.pc_loaders(img, B, pool).items():
        setter_sites[ld] = S9.r4_at(img, B, ld, r)
dead_ok = not holders(S9.A3_DEAD) and not [pc for pc in range(0x08d30000, 0x08da0000, 2) if u16(img, pc) >> 12 == 0xb and
                                           pc + 4 + 2 * ((u16(img, pc) & 0xfff) - (0x1000 if u16(img, pc) & 0x800 else 0)) == S9.A3_DEAD]
mk2_lits = [a for a in range(B, B + len(fm.d) - 3, 4) if 0x0c7a45fc <= phys(fm.u32(a)) < 0x0c7a4604]
ctl = [a for a in range(B, B + len(fm.d) - 3, 4) if phys(fm.u32(a)) == 0x0c7a45ec]
ctl_ok = sorted(ctl) == [0x094d4c64, 0x094d53a8, 0x094d6ae0, 0x094d6d7c]
# the five loads of 0x0c7a45ec: their base register stores only at +0 (0x094d49e8 r4 -> @r1, 0x094d6932 r12 -> @r5)
ctl_st = []
for a in (0x094d49dc, 0x094d4bb6, 0x094d5110, 0x094d691e, 0x094d6cac):
    rn = (fm.u16(a) >> 8) & 15
    for b in range(a + 2, a + 0x40, 2):
        op = fm.u16(b)
        if op >> 12 == 0x1 and (op >> 8) & 15 == rn:
            ctl_st.append((hex(b), (op & 0xf) * 4))
        if op >> 12 == 0x2 and (op >> 8) & 15 == rn and op & 0xf in (0, 1, 2):
            ctl_st.append((hex(b), 0))
        if ((op >> 8) & 15 == rn and op >> 12 in (0x6, 0xd, 0xe, 0x5)) or (op & 0xf0ff) in (0x400b, 0x402b) or op == 0x000b:
            if not (op >> 12 == 0x2):
                break
# the MK2 deck context init FUN_0943d594 (r9 = 0x0c7a30fc, the base of [0x0c7a30fc] + 0x1500 = 0x0c7a45fc): memset of the
# whole block, then r7 = 0 (0x0943d62a) stored at +0x1500 / +0x1504 (0x0943d6b8 / 0x0943d6c4)
init_ok = fm.u32(0x0943d8c4) == 0x0c7a30fc and fm.u16(0x0943d62a) == 0xe700 and fm.u16(0x0943d6b8) == 0x0976 and \
    fm.u16(0x0943d6c4) == 0x0976 and fm.u32(0x0943d8c8) == 0x18d10 and \
    not [b for b in range(0x0943d62c, 0x0943d6c8, 2) if (fm.u16(b) >> 8) & 15 == 7 and fm.u16(b) >> 12 in (0x6, 0xe, 0xd, 0x5, 0x7)]
# route B: the statics copy's last objects (MK2 0x0c3e3984 0x50 B memset / 0x28 B copy at +0x28, 0x0c3e39d4 16 B memset /
# 8 B copy, 0x0c3e39dc 8 B copy, the read window [-7, -1]) end below 0x0c3e39fc; no copied literal above 0x0c3e39dc
from fw import COPY
tail_lits = sorted({phys(v) for e in fm.fn if any(lo <= e < hi for lo, hi in COPY)
                    for pc, pa, sz, v in fm.fn[e]['l'] if sz == 4 and 0x0c3e3900 <= phys(v) < 0x0c3e3a00})
tail_ok = tail_lits == [0x0c3e3984, 0x0c3e39d4, 0x0c3e39dc] and fm.u16(0x093974e0) == 0xe650 and \
    fm.u16(0x09397770) == 0xe628 and fm.u16(0x09397778) == 0x7428 and fm.u16(0x09393914) == 0xe610 and \
    fm.u16(0x09393c7c) == 0xe608 and fm.u16(0x09393930) == 0xe608 and fm.u16(0x09393b10) == 0xe2f9 and \
    0x0c3e3984 + 0x50 <= 0x0c3e39d4 and 0x0c3e39d4 + 0x10 <= 0x0c3e39fc and 0x0c3e39dc + 8 <= 0x0c3e39fc
want_sites = {0x08d2f7e4: 0, 0x08d3835e: 0, 0x08d3972e: 0, 0x08d39aa4: 0, 0x08d3a95c: 0, 0x08d3c468: 0, 0x08d3ca30: 0}
const_ok = all(setter_sites.get(ld) is not None for ld in []) and \
    all(any(j == pc and imm == 0 for j, imm in setter_sites.values()) for pc in want_sites)
check('P-NEG (a): the setter FUN_08d4b0bc\'s constant call sites pass 0 (7 sites); FUN_08d3c1ec (A - 1 without a zero test) '
      'has no reference (dead); (b) the MK2: no literal into 0x0c7a45fc..0x0c7a4603, its four 0x0c7a45ec pool words\' five '
      'loads store only at +0, its deck context init stores 0 at [0x0c7a30fc] + 0x1500 / + 0x1504; route B: no word '
      'into T9[-1], the copied statics\' last objects end below 0x0c3e39fc',
      const_ok and dead_ok and not mk2_lits and ctl_ok and all(o == 0 for b, o in ctl_st) and init_ok and tail_ok,
      (const_ok, dead_ok, [hex(x) for x in mk2_lits], ctl_ok, ctl_st, init_ok, [hex(x) for x in tail_lits]))
# P-NEG (a), the computed arguments: every call of the setter's callers that pass a slot (the press builder FUN_08d2fb6c
# (-> o8_sub), the cmd 3 builder FUN_08d2f500, the press FUN_08d391e6, REC FUN_08d39940) passes a constant 0..127, the
# current hot cue itself (a load through a literal 0x0b6c41dc), or comes from the known sources: own8's key step loops
# (r8 = 1..8), hc4's VAR_RECPEND (letter + 1, read only when non-zero), the press / REC functions' own slot parameter
def _wr(o, r):
    """does the instruction o write Rr"""
    if (o >> 8) & 15 != r:
        return False
    h, x = o >> 12, o & 15
    return h in (0x5, 0x6, 0x7, 0x9, 0xd, 0xe) or (h == 0x3 and x in (0x4, 0x8, 0xa, 0xb, 0xc, 0xe, 0xf)) or \
        (h == 0x2 and x in (0x9, 0xa, 0xb)) or (h == 0x4 and (o & 0xff) in (0x00, 0x01, 0x04, 0x05, 0x08, 0x09, 0x10, 0x18,
                                                                             0x19, 0x20, 0x21, 0x24, 0x25, 0x28, 0x29)) or \
        (h == 0x0 and (o & 0xff) in (0x29, 0x0a, 0x1a, 0x2a, 0x6a, 0x5a, 0x02, 0x12, 0x22, 0x32, 0x42))


def _r4src(pc_call):
    d = u16(img, pc_call + 2)
    reg_, start = (None, pc_call)
    if d >> 12 == 0x6 and (d >> 8) & 15 == 4 and d & 15 == 3:          # mov rM,r4 in the delay slot
        reg_ = (d >> 4) & 15
    elif d >> 12 == 0x6 and (d >> 8) & 15 == 4 and d & 15 == 2:          # mov.l @rM,r4 in the delay slot
        reg_ = ('@', (d >> 4) & 15)
    elif d >> 8 == 0xe4:
        return ('imm', d & 0xff)
    else:
        reg_ = 4
    for q in range(start - 2, start - 160, -2):
        o = u16(img, q)
        if o == 0x000b or (o & 0xf0ff) == 0x402b or o >> 12 == 0xa:
            return ('cf', q)
        tgt = reg_[1] if isinstance(reg_, tuple) else reg_
        if _wr(o, tgt):
            if o >> 12 == 0xe:
                return ('imm', o & 0xff) if not isinstance(reg_, tuple) else ('cf', q)
            if o >> 12 == 0xd:
                v = u32(img, (q & ~3) + 4 + 4 * (o & 0xff))
                return ('lit@' if isinstance(reg_, tuple) else 'lit', v)
            if o >> 12 == 0x6 and o & 15 == 2 and not isinstance(reg_, tuple):
                reg_ = ('@', (o >> 4) & 15)
                continue
            if o >> 12 == 0x6 and o & 15 == 3:
                reg_ = ('@', (o >> 4) & 15) if isinstance(reg_, tuple) else (o >> 4) & 15
                continue
            return ('other', q)
        if (o & 0xf0ff) == 0x400b and not isinstance(reg_, tuple) and tgt < 8:
            return ('call', q)
    return ('far', None)
KNOWN_SRC = {0x08d3964c: 'press: its slot parameter (callers: own8 kstep r8 1..8, constants 2 / 3)',
             0x08d39a72: 'REC: its slot parameter',
             0x080fa6ca: 'hc4: VAR_RECPEND = letter + 1 (read when non-zero)',
             0x08d3fe00: 'FUN_08d3fcec: r14 = &0x0b6c41dc from 0x08d3fd06 (callee-saved, not rewritten before)',
             0x08d3fe20: 'FUN_08d3fcec: the same r14'}
# own8's key step (o8_kstep..kx_out): REC / press with r8, a loop from 1 that exits at cmp/eq #9
KSTEP = (L['o8_kstep'], L['kx_out'])
kstep_ok = all(u16(img, a) != 0 for a in KSTEP) and \
    sum(1 for a in range(KSTEP[0], KSTEP[1], 2) if u16(img, a) == 0x8809) >= 2 and \
    all(any(u16(img, a) == 0xe801 for a in range(KSTEP[0], KSTEP[1], 2)) for _ in (0,)) and \
    u16(img, 0x08d3fd06) == 0xde82 and u32(img, (0x08d3fd06 & ~3) + 4 + 4 * 0x82) == 0x0b6c41dc and \
    not [q for q in range(0x08d3fd08, 0x08d3fe22, 2) if _wr(u16(img, q), 14)]
# own8's gated hot cues: o8_gstep's back-cue passes G_SLOT (cmd 3 builder), a word written only
# by o8_garm, with r8 = the key step's slot 1..8 (o8_garm is bsr'd only from o8_kstep's press, kx_held); 0 as built and
# read only while a gate session runs (G_STATE != 0, which o8_garm sets together with G_SLOT)
GATE9 = (S.get('own8') or {}).get('gate')
gslot_ok = False
if GATE9:
    _gs = GATE9['G_SLOT']
    _glo, _ghi = L['o8_garm'], L['o8_gstep']
    _ld = [pc for pc in range(L['o8_garm'], L['L_gst'], 2) if u16(img, pc) >> 12 == 0xd and
           u32(img, (pc & ~3) + 4 + 4 * (u16(img, pc) & 0xff)) == _gs]
    _st_ok = True
    for pc in _ld:
        rn = (u16(img, pc) >> 8) & 15
        nxt = [u16(img, q) for q in range(pc + 2, pc + 8, 2)]
        st = [o for o in nxt if o >> 12 == 0x2 and (o >> 8) & 15 == rn and o & 15 == 2]
        if _glo <= pc < _ghi:
            _st_ok &= len(st) == 1 and (st[0] >> 4) & 15 == 8          # o8_garm: mov.l r8,@rn
        else:
            _st_ok &= not st                                          # o8_gstep: a load only
    _bsr = [pc for pc in range(0x08000000, 0x08000000 + len(img) - 1, 2) if u16(img, pc) >> 12 == 0xb and
            pc + 4 + 2 * ((u16(img, pc) & 0xfff) - (0x1000 if u16(img, pc) & 0x800 else 0)) == _glo]
    gslot_ok = holders(_gs) == [L['L_gslot']] and _st_ok and len(_ld) == 3 and \
        len(_bsr) == 1 and L['o8_kstep'] <= _bsr[0] < L['kx_out'] and not holders(_glo) and \
        u32(img, _gs) == 0
pneg_bad, pneg_n = [], 0
for fn_ in (0x08d2fb6c, 0x08d2f500, 0x08d391e6, 0x08d39940):
    for pool in holders(fn_):
        for ld, r in S9.pc_loaders(img, B, pool).items():
            j, imm = S9.r4_at(img, B, ld, r)
            if j is None:
                continue
            pneg_n += 1
            src_ = _r4src(j)
            ok_ = (src_[0] == 'imm' and src_[1] < 0x80) or (src_[0] == 'lit@' and src_[1] == CUR_HC) or j in KNOWN_SRC or \
                (KSTEP[0] <= j < KSTEP[1] and kstep_ok) or \
                (GATE9 and L['o8_gstep'] <= j < L['L_gst'] and src_[0] == 'lit@' and src_[1] == GATE9['G_SLOT'] and gslot_ok)
            if not ok_:
                pneg_bad.append((hex(fn_), hex(j), src_[0], hex(src_[1]) if isinstance(src_[1], int) else src_[1]))
check('P-NEG (a): the %d calls of the slot-passing callers (press builder, cmd 3 builder, press, REC) pass a constant, the '
      'current hot cue (0x0b6c41dc) or a known non-negative source (own8\'s key step 1..8, hc4\'s letter + 1, the '
      'press / REC slot parameter); setter sites 0x08d37c96 extu.b, 0x08d3c1ba A - 1 behind `tst; bt`' % pneg_n,
      not pneg_bad and pneg_n >= 20 and u16(img, 0x08d3c1b4) == 0x646c and u16(img, 0x08d3c1b6) == 0x74ff and
      u16(img, 0x08d3c1a0) == 0x2228 and u16(img, 0x08d3c1a2) >> 8 == 0x89, pneg_bad)
# ================================================================== static: the MK2 writers (the authority)
mk2w = []
for n, e in S9.MK2_WRITERS.items():
    hi = fm.fn[e]['hi']
    hs = [fm.u16(a) for a in range(e, hi, 2)]
    lits = {phys(v) for pc, pa, sz, v in fm.fn[e]['l']}
    ok = 0xe609 in hs or 0xe109 in hs or 0xe209 in hs or 0xe709 in hs or 0xe509 in hs or 0xe309 in hs or 0xe409 in hs \
        or any(h & 0xf0ff == 0xe009 for h in hs)
    ok = ok and S9.GATE and 0x094f401e in lits | set(fm.fn[e]['c']) and 0x09444876 in lits
    if n == 2:
        ok = ok and all(0x8800 | k in hs for k in (5, 23, 40, 22, 50))
    if n == 5:
        ok = ok and 0x8807 in hs and 0x8805 in hs and 0x09445d44 in lits
    if n in (1, 2, 3, 5):
        ok = ok and 0x094f300c in lits | set(fm.fn[e]['c'])
    mk2w.append((n, hex(e), ok))
check('the MK2 writers FUN_094f29e8 / 094f32e4 / 094f386c / 094f44a0 / 094f4754: a 9 loop bound, the gate FUN_094f401e and '
      'the setter 0x09444876; W2\'s cmp/eq #5 / #23 / #40 / #22 / #50; W5\'s #7 / #5 and the C function 0x09445d44; the '
      'resolver FUN_094f300c (W1 / W2 / W3 / W5); the tables pool 0x094f2fe8 / 0x094f4dd0 = 0x0c7a462c',
      all(x[2] for x in mk2w) and fm.u32(0x094f2fe8) == fm.u32(0x094f4dd0) == 0x0c7a462c, mk2w)
# ================================================================== static: A3, F2', the G0 guard, the old area
a3w = [C(w) for w in S9.A3_WORDS_MK2]
priv = RAM(S9.A3_MK2[0])
check('A3: the copied words %s = 0x0b6c3d48 / 0x0b6c3d49 (MK2 0x0932f43c / 0x09349604 = 0x0d5ae824 / 5); no word points '
      'into the private bytes %#x..%#x; the setter pool %#x = sync_08d4b0bc, its readers exactly %s' % (
          ' '.join(hex(a) for a in a3w), priv, priv + 4, S9.A3_POOL, ' '.join(hex(a) for a in S9.A3_READERS)),
      [u32(img, a) for a in a3w] == list(S9.A3_BYTES) and [fm.u32(w) for w in S9.A3_WORDS_MK2] == list(S9.A3_MK2) and
      not [i for i, w in enumerate(WORDS) if priv <= phys(w) < priv + 4] and
      u32(img, S9.A3_POOL) == L['sync_%08x' % S9.A3_FN] and set(S9.pc_loaders(img, B, S9.A3_POOL)) == set(S9.A3_READERS))
def tpl_ok(t):
    a = L['sync_%08x' % t]
    h = struct.unpack_from('<8H', img, a - B)
    lit = lambda i: ((a + 2 * i) & ~3) + 4 + (h[i] & 0xff) * 4
    return (h[0], h[1] & 0xff00, h[2], h[3], h[4], h[5] & 0xff00, h[6], h[7]) == \
        (0x4f22, 0xd000, 0x400b, 0x0009, 0x4f26, 0xd000, 0x402b, 0x0009) and \
        lit(1) == L['L_sb1_%08x' % t] and lit(5) == L['L_sb2_%08x' % t] and \
        u32(img, L['L_sb1_%08x' % t]) == L['mirror_sync'] and u32(img, L['L_sb2_%08x' % t]) == t
check('F2\' / the A3 sync: sync_08d2e214 / sync_08d4b0bc have the SYNC_BEFORE template bytes and literals (mirror_sync, the '
      'target); the image words holding them are exactly {0x08d4e1dc} / {0x08d3c3a8}; no copied word holds 0x08d2e214 / '
      '0x08d4b0bc', all(tpl_ok(t) for t in (S9.LEAD_SYNC_FN, S9.A3_FN)) and
      holders(L['sync_%08x' % S9.LEAD_SYNC_FN]) == [S9.LEAD_SYNC_POOL] and holders(L['sync_%08x' % S9.A3_FN]) == [S9.A3_POOL]
      and not [a for a in holders(S9.LEAD_SYNC_FN) + holders(S9.A3_FN) if in_copy(a)])
snd = C(0x0931b138)
check('G0 guard (SH-4 half): the copied sender (MK2 0x0931b138 = %#x) still writes the type + desc +0x78..+0x8c (7 words: '
      'the MK2\'s bytes) to the DSP base literal 0x11837ba0 (route B; MK2 0x11837620); desc +0x90.. is read by nothing' % snd,
      snd is not None and u32(img, C(0x0931b284)) in (0x11837ba0, 0x11837620) and
      img[snd - B:snd - B + 0x100] == fm.d[0x0931b138 - B:0x0931b138 - B + 0x100] or
      sum(1 for i in range(0, 0x100, 2) if img[snd - B + i:snd - B + i + 2] != fm.d[0x0931b138 - B + i:0x0931b138 - B + i + 2]) <= 0,
      hex(snd or 0))
old_users = sorted(holders(S9.OLD_AREA))
check('the old 4-slot area 0x0a8be3a0: the image words holding it are the five writers\' clears / bases, the boot clear '
      'FUN_08cf321c\'s and rn9_fill\'s L_s9old only (the walk and LEAD2 read T9)',
      L['L_s9old'] in old_users and all(f7.u32(a) == S9.OLD_AREA for a in old_users if a != L['L_s9old']) and
      not [a for a in old_users if a != L['L_s9old'] and not (0x08cf0000 <= a < 0x08da0000)] and
      S9.LEAD_POOL not in old_users and walk_pool not in old_users, [hex(a) for a in old_users])

# ================================================================== interpreter
MRA = S['own8']['ram']['mra']
MK2CTX, MK2CTX_RB = 0x0b5df450, S['new_ctx']
MT9, MT2 = S9.T9_MK2, 0x0c7a46ec
SENT = 0x0ffffff0
SP = 0x0c7e0000


class Stop(Exception):
    pass


class Cpu(CPU):
    def __init__(self, image):
        super().__init__(bytearray(image))
        self.hooks = {}
        self.sr = 0x40000000

    def step(self):
        h = self.hooks.get(self.pc)
        if h:
            h(self)
        super().step()


SIDE = {'rb': dict(img=img, set=0x08cfa17e, get=0x08cfa18a, gate=S9.GATE, d1=0x08d37952, d2=0x08d4d0c8, res=S9.RESOLVER,
                   cf=S9.CFUN, rec=lambda k: MRA + k * 0x68, t9=T9, t2=S9.TABLE2,
                   w={w[0]: w[4] for w in S9.WRITERS},
                   pred={'pa': 0x08d95a26, 'p5': 0x08d97ca0}, dbg=0x08d860bc),
        'mk2': dict(img=fm.d, set=0x09444876, get=0x09444882, gate=0x094f401e, d1=0x09482c8a, d2=0x09498d2c,
                    res=0x094f300c, cf=0x09445d44, rec=lambda k: MK2CTX + 0x508 + k * 0x80, t9=MT9, t2=MT2,
                    w=S9.MK2_WRITERS, pred={'pa': 0x094f3194, 'p5': 0x094f4df0}, dbg=0x094dea00)}
SIDE['rb']['w'] = {w[0]: w[4] for w in S9.WRITERS}
FWS = {'rb': f7, 'mk2': fm}


def callees(side, fns):
    fw = FWS[side]
    out = set()
    for e in fns:
        if e in fw.fn:
            out |= fw.callees(e)
    return out


def rig(side, real, plan):
    """a CPU for one side: every callee of the functions in `real` stubbed (r0 = 0) unless real; the gate, the
    resolver and the C function by the plan (the same functions of k on both sides); the setter / getter handshake"""
    d = SIDE[side]
    c = Cpu(d['img'])
    c.ev = []
    for t in callees(side, real) - set(real):
        c.stubs[t] = (lambda t_: lambda cc: (cc.ev.append(('call', t_)), cc.r.__setitem__(0, 0)))(t)
    st = [0]
    G = plan['G']
    def gate(cc):
        k = cc.r[4] & 0xffffffff
        k = k - (1 << 32) if k & 0x80000000 else k
        cc.ev.append(('gate', k))
        plan.get('on_stub', lambda cc: None)(cc)
        cc.r[0] = G.get(k, 0)
    # the gate's two other conditions on route B, for the writers' inline copies of it (W2 / W3 slot 3): 0x08d37952 =
    # 'another track' (1 rejects; the MK2's twin 0x09482c8a answers the inverse, 0 rejects), 0x08d4d0c8 (1 = keep)
    def d1(cc):
        cc.r[0] = 0
    def d2(cc):
        cc.r[0] = 1
    def res(cc):
        a = cc.r[4]
        k = cc.peek32(a) & 0xff                                    # req[0] = rec+0x18 encodes k
        cc.ev.append(('res', k, tuple(cc.peek32(a + 4 * i) for i in range(7))))
        plan.get('on_stub', lambda cc: None)(cc)
        p = plan['R'][k]
        cc.poke32(cc.r[5], p['A'](cc.peek32(a + 8)))
        cc.poke32(cc.r[6], p['B'])
        for i in range(4):
            cc.poke32(cc.r[7] + 4 * i, p['buf'][i])
        cc.last_k = k
        cc.r[0] = p['ret']
    def cf(cc):
        k = getattr(cc, 'last_k', 0)
        cc.ev.append(('cf', k, cc.peek32(cc.r[4])))
        plan.get('on_stub', lambda cc: None)(cc)
        p = plan['R'][k]
        cc.poke32(cc.r[5] + 4, p['cfbuf'])
        cc.r[0] = p['cf']
    def fset(cc):
        x = cc.r[4] & 0xffffffff
        cc.ev.append(('set', x))
        if x == 3:
            raise Stop()
        st[0] = 2 if x == 1 else x
    def fget(cc):
        cc.r[0] = st[0]
    c.stubs[d['gate']] = gate
    c.stubs[d['res']] = res
    c.stubs[d['cf']] = cf
    c.stubs[d['set']] = fset
    c.stubs[d['get']] = fget
    if side == 'rb':
        c.stubs[d['d1']] = d1
        c.stubs[d['d2']] = d2
    return c


def plant_recs(c, side, plan):
    for k in range(9):
        r = SIDE[side]['rec'](k)
        for o, v in plan['rec'][k].items():
            c.poke32(r + o, v)


def mk_plan(seed, media=0x0001b, crafted=None):
    rnd = random.Random(seed)
    G = {k: rnd.choice((0, 1, 1)) for k in range(1, 9)}
    rec, R = {}, {}
    for k in range(9):
        lo = rnd.choice((media & 0xffff, media & 0xffff, 7, 5, 0x17, 0x28, 0x16, 0x32, rnd.getrandbits(16)))
        hi = rnd.choice((5, 5, rnd.getrandbits(16)))
        old_b = rnd.getrandbits(32)
        rec[k] = {0x0: (hi << 16) | lo, 0x4: rnd.getrandbits(32), 0x8: rnd.getrandbits(32), 0xc: rnd.getrandbits(32),
                  0x10: old_b, 0x14: rnd.getrandbits(32), 0x18: 0x5a000000 | (seed & 0xffff) << 8 | k,
                  0x1c: (rnd.getrandbits(31) | 1) if G.get(k, 0) else 0}
        aeq = rnd.random() < 0.3
        R[k] = {'ret': rnd.choice((1, 1, 1, 0, 2)),
                'A': (lambda v: v) if aeq else (lambda x, v=rnd.getrandbits(32): v),
                'B': rnd.choice((old_b, 0, rnd.getrandbits(32), rnd.getrandbits(32))),
                'buf': [rnd.getrandbits(32) for i in range(4)], 'cf': rnd.choice((1, 1, 0, 3)),
                'cfbuf': rnd.getrandbits(32)}
    p = {'G': G, 'rec': rec, 'R': R, 'media': media, 'tables': [rnd.getrandbits(32) for i in range(0x40)]}
    if crafted:
        crafted(p, rnd)
    return p


def run_writer(side, n, plan, regs=False, mirror=False):
    d = SIDE[side]
    e = d['w'][n]
    real = {e, d['pred']['pa'], d['pred']['p5']} | ({0x094f4f38} if side == 'mk2' else set())
    c = rig(side, real, plan)
    if side == 'rb' and mirror:
        # T2m: the records planted MK2-shaped in route B's MK2 ctx (RAM(0x0b5df450) + 0x508 + k x 0x80), then the image's
        # own mirror_sync builds own8's mra from them (o8_mirror) - a wrong conversion of records 4..8 shows here
        for k in range(9):
            for o, v in plan['rec'][k].items():
                c.poke32(MK2CTX_RB + 0x508 + k * 0x80 + o, v)
        c.r[15] = SP
        c.call(L['mirror_sync'], max_steps=200000)
    else:
        plant_recs(c, side, plan)
    tv = plan['tables']
    for i in range(0x36):                                        # T9 (0xd8) random before the pass
        c.poke32(d['t9'] + 4 * i, tv[i % len(tv)] ^ 0x11111111 * (i & 7))
    for i in range(12):
        c.poke32(d['t2'] + 4 * i, tv[(i + 7) % len(tv)])
    if side == 'rb':
        for i in range(0x18):                                    # the old 4-slot area (stale values: flags-only clear)
            c.poke32(S9.OLD_AREA + 4 * i, tv[(i + 3) % len(tv)] | 0x100)
    t9_0 = bytes(c.rb(d['t9'] + i) for i in range(S9.T9_SIZE))
    viol = []
    if side == 'rb':
        def on_stub(cc):
            if bytes(cc.rb(T9 + i) for i in range(S9.T9_SIZE)) != t9_0:
                viol.append(cc.pc)
        plan['on_stub'] = on_stub
        entry_regs = {}
        def at_entry(cc):
            entry_regs['r'] = (list(cc.r[8:16]), cc.pr, getattr(cc, 'mach', None), cc.macl, getattr(cc, 'gbr', None))
        c.hooks[L['rn9_w%d' % n]] = at_entry
        set_regs = {}
        old_set = c.stubs[d['set']]
        def fset2(cc):
            if cc.r[4] & 0xffffffff == 3:
                set_regs['r'] = (list(cc.r[8:16]), cc.pr, getattr(cc, 'mach', None), cc.macl, getattr(cc, 'gbr', None))
            old_set(cc)
        c.stubs[d['set']] = fset2
    else:
        plan['on_stub'] = lambda cc: None
    c.r[15] = SP
    for i in range(8, 15):
        c.r[i] = 0x5e000000 + i
    c.mach, c.macl = 0x0a0a0a0a, 0x0b0b0b0b
    try:
        c.call(e, (plan['media'],), max_steps=300000)
        out = None
    except Stop:
        out = (bytes(c.rb(d['t9'] + i) for i in range(S9.T9_SIZE)), [c.peek32(d['t2'] + 4 * i) for i in range(12)])
    ev = [x for x in c.ev if x[0] in ('gate', 'res', 'cf', 'set')]
    if side == 'rb':
        return out, ev, viol, (entry_regs.get('r'), set_regs.get('r')), c
    return out, ev, [], None, c


def t2_compare(n, plan, mirror=False):
    a = run_writer('rb', n, plan, mirror=mirror)
    b = run_writer('mk2', n, plan)
    why = []
    if (a[0] is None) != (b[0] is None):
        why.append('state(3): rb %s mk2 %s' % (a[0] is not None, b[0] is not None))
    elif a[0] is not None:
        if a[0][0] != b[0][0]:
            diff = [i // 0x18 for i in range(S9.T9_SIZE) if a[0][0][i] != b[0][0][i]]
            why.append('T9 entries differ %s' % sorted(set(diff)))
        f = lambda t: [(t[i], t[i + 1] if t[i] else None) for i in range(0, 12, 2)]
        if f(a[0][1]) != f(b[0][1]):
            why.append('T2 %s / %s' % (f(a[0][1]), f(b[0][1])))
        if a[2]:
            why.append('T9 changed before the publish (stub at %s)' % [hex(x) for x in a[2][:3]])
        er, sr_ = a[3]
        if er is None or sr_ is None or er != sr_:
            why.append('registers at the setter %s != at rn9_w%d %s' % (sr_, n, er))
    return why, a, b


_t2 = {}
for n in range(1, 6):
    bad, reached, cov = [], 0, [0, 0, 0]
    for seed in range(int(os.environ.get('SLOT9_SEEDS', '300'))):
        # (W3: its slot compare reads the carried req[3], 0 in the frame on both machines before the first load - media 0
        # and mostly kind-0 records in half the states, so the chain runs into slots 4..8)
        plan = mk_plan(seed * 7 + n, media=0 if n == 3 and seed % 2 else 0x1b)
        if n == 3 and seed % 2:
            for k in range(9):
                if (seed + k) % 4:
                    plan['rec'][k][0] &= 0xffff0000
        why, a, b = t2_compare(n, plan)
        reached += a[0] is not None
        if a[0] is not None:
            for k in range(4, 9):
                for j in range(3):
                    cov[j] += a[0][0][k * 0x18 + 8 * j] != 0
        if why:
            bad.append((seed, why))
    _t2[n] = (bad, reached)
    check('T2 W%d (FUN_%08x) vs MK2 FUN_%08x from the entry to state(3), %d seeded states (%d reached state 3; slots 4..8 '
          'flagged A / B / C: %d / %d / %d): T9 = the MK2 table byte for byte, T2 flags / flagged values equal, T9 '
          'untouched before the publish, r8..r15 / pr / MAC at the setter = at rn9_w%d' % (
              n, SIDE['rb']['w'][n], S9.MK2_WRITERS[n], int(os.environ.get('SLOT9_SEEDS', '300')), reached, cov[0], cov[1],
              cov[2], n), not bad and reached > 0 and cov[0] and cov[1] and (cov[2] or n != 5), bad[:3])


t2m = []
for n in range(1, 6):
    for seed in range(50):
        plan = mk_plan(7000 + seed * 5 + n, media=0 if n == 3 and seed % 2 else 0x1b)
        why, a, b = t2_compare(n, plan, mirror=True)
        if why:
            t2m.append((n, seed, why))
check('T2m: the same with the records planted MK2-shaped in route B\'s MK2 context and own8\'s mra built from them by the '
      'image\'s mirror_sync (o8_mirror): T9 = the MK2 table, 5 writers x 50 states', not t2m, t2m[:3])


# crafted T2 cases
def cr_w3_stale(p, rnd):
    # slot 3 loads with kind != media, slot 4's own kind == media: the carried req[3] (slot 3's) decides - no flag
    m = p['media'] & 0xffff
    p['G'].update({k: 1 for k in range(1, 9)})
    for k in range(9):
        p['rec'][k][0x1c] = 1
        p['R'][k]['ret'] = 1
    p['rec'][1][0] = m; p['rec'][2][0] = m; p['rec'][3][0] = 0x0007_0099 if m != 0x99 else 0x00070098
    p['rec'][4][0] = m; p['rec'][5][0] = 0x1234; p['rec'][6][0] = m


def cr_w3_rev(p, rnd):
    cr_w3_stale(p, rnd)
    p['rec'][3][0] = p['media'] & 0xffff
    p['rec'][4][0] = 0x0055_0042


def cr_fail(i):
    def f(p, rnd):
        p['G'].update({k: 1 for k in range(1, 9)})
        for k in range(9):
            p['rec'][k][0x1c] = 1
            p['rec'][k][0] = (5 << 16) | 7 if k % 2 else p['media'] & 0xffff
        p['G'][i] = 0
        p['rec'][i][0x1c] = 0
        p['R'][i]['ret'] = 1
    return f


def cr_vals(p, rnd):
    p['G'].update({k: 1 for k in range(1, 9)})
    for k in range(9):
        p['rec'][k][0x1c] = 1
        p['rec'][k][0] = p['media'] & 0xffff
        p['R'][k]['ret'] = 1
    p['R'][4]['A'] = lambda v: v                     # A == old
    p['R'][5]['B'] = p['rec'][5][0x10]               # B == old
    p['R'][6]['B'] = 0                               # W3: B == 0
    p['R'][7]['ret'] = 0                             # resolver fails
    p['R'][8]['cf'] = 0; p['R'][4]['cf'] = 1         # W5: C function 0 / 1


crafted = [('W3 stale chain (slot 3 kind != media, slot 4 own kind == media)', 3, cr_w3_stale),
           ('W3 the reverse (slot 3 media, slot 4 own kind != media)', 3, cr_w3_rev),
           ('A == old / B == old / B == 0 / resolver 0 / C function 0 and 1', None, cr_vals)] + \
          [('gate fails for slot %d alone' % i, None, cr_fail(i)) for i in range(4, 9)]
cbad = []
for name, wn, fn_ in crafted:
    for n in ([wn] if wn else range(1, 6)):
        for seed in range(3):
            why, a, b = t2_compare(n, mk_plan(1000 + seed, crafted=fn_))
            if why:
                cbad.append((name, n, seed, why))
check('T2 crafted cases (W3 stale chain and its reverse, A == old, B == old, W3 B == 0, the resolver failing, W5\'s C '
      'function 0 / 1, each slot 4..8\'s gate failing in turn): route B = MK2 for every writer', not cbad, cbad[:3])


# ------------------------------------------------------------------ T2b: rn9's rule engine for k = 1..3 = the stock blocks
def cr_mirror(p, rnd):
    """slots 4..6 = slots 1..3 (records, gates, resolver answers; the resolver key k + 3 -> the plan of k)"""
    m = p['media'] & 0xffff
    for k in (1, 2, 3):
        p['G'][k + 3] = p['G'][k]
        rk = dict(p['rec'][k])
        rk[0x18] = (rk[0x18] & ~0xff) | (k + 3)
        p['rec'][k + 3] = rk
        p['R'][k + 3] = p['R'][k]
    for k in range(9):                               # W3: every record's kind = media, so the carried chain = own kind
        if p.get('w3'):
            p['rec'][k][0] = (p['rec'][k][0] & 0xffff0000) | m
    p['G'][7] = p['G'][8] = 0
t2b = []
for n in range(1, 6):
    for seed in range(40):
        plan = mk_plan(5000 + seed * 5 + n)
        plan['w3'] = n == 3
        cr_mirror(plan, None)
        out = run_writer('rb', n, plan)[0]
        if out is None:
            continue
        if out[0][0x18:0x60] != out[0][0x60:0xa8]:
            t2b.append((n, seed))
check('T2b: rn9_fill\'s rule engine = the stock 700 writer\'s own slot blocks: with slots 4..6 planted as slots 1..3 '
      '(records, gates, resolver answers), T9 entries 4..6 = entries 1..3 (the stock blocks\' result) for W1..W5, 40 '
      'states each', not t2b, t2b[:5])


# ------------------------------------------------------------------ T1: the gate
def gate_run(side, image, k, rec1c, d1v, d2v):
    d = SIDE[side]
    c = Cpu(image)
    for kk in range(-2, 11):
        if 0 <= kk <= 9:
            c.poke32(d['rec'](kk) + 0x1c, rec1c.get(kk, 0))
    c.stubs[d['d1']] = lambda cc: cc.r.__setitem__(0, d1v(cc.r[4]))
    c.stubs[d['d2']] = lambda cc: cc.r.__setitem__(0, d2v(cc.r[4]))
    c.r[15] = SP
    for i in range(8, 15):
        c.r[i] = 0x7e000000 + i
    c.macl = 0x12345678
    c.writes = []
    r = c.call(d['gate'], (k & 0xffffffff,), max_steps=400)
    kept = all(c.r[i] == 0x7e000000 + i for i in range(8, 15)) and c.macl == 0x12345678
    stray = [a for a, n_, v in c.writes if not (SP - 0x40 <= a < SP)]
    return r, kept, stray
t1bad = []
stock_img = bytearray(img)
struct.pack_into('<15H', stock_img, S9.GATE_AT - B, *S9.GATE_OLD)
rnd = random.Random(77)
for trial in range(60):
    rec1c = {kk: rnd.choice((0, rnd.getrandbits(32) | 1)) for kk in range(10)}
    other = {kk: rnd.choice((0, 1)) for kk in range(-2, 11)}       # 700 0x08d37952: 1 = another track (MK2 0x09482c8a: 0)
    keep2 = {kk: rnd.choice((0, 1, 1)) for kk in range(-2, 11)}
    for k in range(-2, 11):
        a = gate_run('rb', img, k, rec1c, lambda x: other.get(x - (1 << 32) if x & 0x80000000 else x, 0),
                     lambda x: keep2.get(x - (1 << 32) if x & 0x80000000 else x, 0))
        b = gate_run('mk2', fm.d, k, rec1c, lambda x: 1 - other.get(x - (1 << 32) if x & 0x80000000 else x, 0),
                     lambda x: keep2.get(x - (1 << 32) if x & 0x80000000 else x, 0))
        if a[0] != b[0] or not a[1] or a[2]:
            t1bad.append((trial, k, a, b[0]))
        if 1 <= k <= 3:
            s0 = gate_run('rb', bytes(stock_img), k, rec1c, lambda x: other.get(x, 0), lambda x: keep2.get(x, 0))
            if s0[0] != a[0]:
                t1bad.append(('stock', trial, k, s0[0], a[0]))
check('T1 gate: route B FUN_08d96c44(k) = MK2 FUN_094f401e(k) for k = -2..10 on 60 mapped states (record +0x1c, the '
      '\'another track\' / \'same track\' answers, 0x08d4d0c8 / 0x09498d2c); r8..r14 and MACL kept, no write outside its '
      'frame; k = 1..3 = the stock bytes\' answer', not t1bad, t1bad[:4])


# ------------------------------------------------------------------ T3: the predicates
t3bad, t3pos = [], 0
for which in ('pa', 'p5'):
    for seed in range(300):
        plan = mk_plan(9000 + seed)
        if seed % 50 == 0:                           # only slot 6 / only slot 8 matches
            only = 6 if seed % 100 == 0 else 8
            for k in range(1, 9):
                plan['G'][k] = 1 if k == only else 0
                plan['rec'][k][0x1c] = 1 if k == only else 0
                plan['rec'][k][0] = (5 << 16) | 7 if which == 'p5' else plan['media'] & 0xffff
        outs = []
        for side in ('rb', 'mk2'):
            d = SIDE[side]
            c = rig(side, {d['pred'][which]}, plan)
            plan['on_stub'] = lambda cc: None
            plant_recs(c, side, plan)
            c.r[15] = SP
            for i in range(8, 15):
                c.r[i] = 0x6e000000 + i
            r = c.call(d['pred'][which], (plan['media'],), max_steps=20000)
            outs.append((r, all(c.r[i] == 0x6e000000 + i for i in range(8, 15))))
        t3pos += outs[0][0] == 1
        if outs[0] != outs[1] or not outs[0][1]:
            t3bad.append((which, seed, outs))
check('T3 predicates: FUN_08d95a26(media) / FUN_08d97ca0 (route B, rn9_pa / rn9_p5 on the slot-3 call) = MK2 FUN_094f3194 / '
      '0x094f4df0 on 300 mapped states each (%d true; incl. only slot 6 / only slot 8 matching); r8..r14 kept for their '
      'callers' % t3pos, not t3bad and t3pos > 0, t3bad[:4])


# ------------------------------------------------------------------ T4: the copied walk against the MK2's
def walk_run(side, t2, t9, pad=None):
    c = Cpu(img if side == 'rb' else fm.d)
    t2a, t9a = (S9.TABLE2, T9) if side == 'rb' else (MT2, MT9)
    for i, v in enumerate(t2):
        c.poke32(t2a + 4 * i, v)
    for i, v in enumerate(t9):
        c.poke32(t9a + 4 * i, v)
    if side == 'rb' and pad:
        for i, v in enumerate(pad):
            c.poke32(T9 + S9.T9_SIZE + 4 * i, v)
    start = C(0x0931304e) if side == 'rb' else 0x0931304e
    stops = {C(0x09313118): 1, C(0x093130ba): 0} if side == 'rb' else {0x09313118: 1, 0x093130ba: 0}
    c.pc, c.r[15] = start, SP
    c.r[14] = 0xffe7ffff
    c.writes = []
    n_ = 0
    while c.pc not in stops and n_ < 2000:
        c.step(); n_ += 1
    return stops.get(c.pc), [w for w in c.writes]
t4bad = []
rnd = random.Random(4)
vals = lambda n_: [rnd.getrandbits(32) | 1 for i in range(n_)]
cases = [('no flag', [0] * 12, [0] * 54)]
for j in range(6):
    t2 = [0] * 12; t2[2 * j] = 1; cases.append(('T2 flag %d' % j, t2, [0] * 54))
for j in range(27):
    t9v = [0] * 54; t9v[2 * j] = 1; cases.append(('T9 flag %d' % j, [0] * 12, t9v))
for nm, t2, t9v in cases:
    t2 = [v if i % 2 == 0 else rnd.getrandbits(32) for i, v in enumerate(t2)]   # values non-zero everywhere
    t9v = [v if i % 2 == 0 else rnd.getrandbits(32) for i, v in enumerate(t9v)]
    a, b = walk_run('rb', t2, t9v), walk_run('mk2', t2, t9v)
    want = 1 if any(t2[0::2]) or any(t9v[0::2]) else 0
    if a[0] != b[0] or a[0] != want or a[1] or b[1]:
        t4bad.append((nm, a[0], b[0]))
check('T4 the copied list-flag walk (route B %#x..) = MK2 0x0931304e on the same T2 + T9 (no flag, each of the 6 T2 and '
      '27 T9 flags alone, the values non-zero): the same branch (C(0x09313118) / C(0x093130ba)), no write' % C(0x0931304e),
      not t4bad, t4bad[:4])
# MS9 on the interpreter: a non-zero word in the pad turns a no-flag walk into the else branch (the MK2 reads its T2.0)
a = walk_run('rb', [0] * 12, [0] * 54, pad=[1, 0, 0, 0, 0, 0])
check('T4 pad: a non-zero pad word (MS9) makes the route B walk take the else branch where the MK2 (its T2.0 = 0) does not',
      a[0] == 1 and walk_run('mk2', [0] * 12, [0] * 54)[0] == 0)


# ------------------------------------------------------------------ T5: LEAD2 + F2'
def lead_run(side, cur, flag, A, ids_equal, stale=True):
    c = Cpu(img if side == 'rb' else fm.d)
    stop = []
    LIVE, REC = 0x1111, 0x1111 if ids_equal else 0x2222
    if side == 'rb':
        c.stubs[0x08d3c4f2] = lambda cc: stop.append(cc.r[4])
        c.poke32(0x0b6c3d4c, 1)
        c.poke32(0x0b6c41dc, cur & 0xffffffff)
        if 0 <= cur <= 8:
            c.poke32(T9 + 0x18 * cur, flag); c.poke32(T9 + 0x18 * cur + 4, A)
        c.poke32(MK2CTX_RB + 0x428, LIVE)
        if 0 <= cur <= 8:
            c.poke32(MK2CTX_RB + 0x508 + cur * 0x80 + 0x14, REC)
        if stale:                                        # a stale mirror: the other answer
            c.poke32(0x09d24340 + 0x394, 0x3333)
            if 0 <= cur <= 8:
                c.poke32(MRA + cur * 0x68 + 0x14, 0x4444 if ids_equal else 0x3333)
        c.r[15] = SP
        c.call(S9.LEAD_FN, max_steps=60000)
    else:
        c.stubs[0x09488388] = lambda cc: stop.append(cc.r[4])
        c.stubs[0x0948757a] = lambda cc: cc.r.__setitem__(0, 1)
        c.stubs[0x09478df6] = lambda cc: cc.r.__setitem__(0, REC)
        c.poke32(0x0d5b0e2c, cur & 0xffffffff)
        if 0 <= cur <= 8:
            c.poke32(MT9 + 0x18 * cur, flag); c.poke32(MT9 + 0x18 * cur + 4, A)
        c.poke32(MK2CTX + 0x428, LIVE)
        c.r[15] = SP
        c.call(0x0949a150, max_steps=60000)
    return bool(stop)
t5bad = []
for cur in range(-1, 9):
    for flag in (0, 1):
        for A in (0, 5):
            for eq in (True, False):
                a, b = lead_run('rb', cur, flag, A, eq), lead_run('mk2', cur, flag, A, eq)
                if a != b:
                    t5bad.append((cur, flag, A, eq, a, b))
check('T5 LEAD2 0x08d4e030 (+ F2\' sync_08d2e214 -> mirror_sync -> the record getter) = MK2 0x0949a150: the stop / no stop '
      'decision for cur -1..8 x flag 0 / 1 x A 0 / non-0 x record id = / != the live ctx id, with a stale mirror planted '
      '(700 +0x394 and the o8 record copy the other answer); cur -1 reads T9[-1] = {0, 0} on route B and the MK2\'s control '
      'struct +0x10 / +0x14 = 0 (P-NEG (b)): no stop on both', not t5bad, t5bad[:6])


# ------------------------------------------------------------------ T7 / T7c: A3 (the 700 consumer through the copied words)
class WCpu(Cpu):
    def write(self, a, n, v):
        self.wpc = getattr(self, 'wpc', [])
        self.wpc.append((self.pc, self.phys(a), n, v))
        super().write(a, n, v)
NA, NB = S9.A3_BYTES
CUR, PST, LOOPF = 0x0b6c41dc, 0x0b6c4264, 0x0b6c3d4c
LI, LIN, TID, MRB = S['own8']['ram']['li'], 0x2c, S['own8']['ram']['tid'], S['own8']['ram']['mrb']
SHIM = (S['shim_base'], S['shim_base'] + 0x4000)
def a3_rig(stale):
    c = WCpu(img)
    calls = []
    c.stubs[0x08d9bdd4] = lambda cc: (calls.append('gui'), cc.r.__setitem__(0, 0))
    c.stubs[0x08e03318] = lambda cc: (calls.append('timer'), cc.r.__setitem__(0, 0))
    for s_ in range(9):
        for off in (0x38, 0x3c, 0x40, 0x44):
            c.poke32(MK2CTX_RB + 0x508 + s_ * 0x80 + off, 0x100 * s_ + off)              # live (the engine's records)
            c.poke32(MK2CTX_RB + 0x508 + (9 + s_) * 0x80 + off, 0x100 * s_ + off + 7)
            if stale:
                c.poke32(MRA + s_ * 0x68 + off, 0xdead0000 | s_ << 8 | off)               # the o8 mirror, stale
                c.poke32(MRB + s_ * 0x68 + off, 0xbeef0000 | s_ << 8 | off)
    c.poke32(0x0b6c41e4, 0x00030201); c.poke32(0x0b6c41e8, 0x12345678)
    for s_ in range(9):
        for o in range(0, LIN, 4):
            c.poke32(LI + s_ * LIN + o, 0xeeee0000 | (s_ << 8) | o)
    c.poke32(CUR, 0x77); c.poke32(PST, 0x33)
    c.r[15] = SP
    return c, calls
t7bad, t7n = [], 0
for stale in (False, True):
    for n_ in range(1, 10):
        c, calls = a3_rig(stale)
        c.wb(NA, n_); c.wb(NB, 0)
        c.call(S9.A3_CONSUMER, (), max_steps=60000)
        t7n += 1
        own = [(hex(pc), hex(a)) for pc, a, sz, v in c.wpc if not (SHIM[0] <= pc < SHIM[1]) and not (SP - 0x200 <= a < SP)]
        okw = all(int(a, 16) in (NA, CUR, 0x0b6c3c5c, 0x0b6c42f3, 0x0b6c3ca4, 0x0b310478, 0x0b310488, LOOPF, LOOPF + 8,
                                 0x0b6c4046) or TID <= int(a, 16) < TID + 8 or LI <= int(a, 16) < LI + 4 for pc, a in own)
        if not (c.peek32(CUR) == n_ - 1 and c.rb(NA) == 0 and 'gui' in calls and okw):
            t7bad.append(('A', stale, n_, hex(c.peek32(CUR)), own[:6]))
    for s_ in range(9):
        for bit in (0, 0x80):
            c, calls = a3_rig(stale)
            c.wb(NA, 0); c.wb(NB, (s_ + 1) | bit)
            c.call(S9.A3_CONSUMER, (), max_steps=60000)
            t7n += 1
            e = LI + s_ * LIN
            own = [(pc, a) for pc, a, sz, v in c.wpc if not (SHIM[0] <= pc < SHIM[1]) and not (SP - 0x200 <= a < SP)]
            okw = all(a in (NB, CUR, LOOPF, LOOPF + 4, PST, 0x0b310488) or e <= a < e + LIN or
                      (bit and a in (0x0b6c3e84, 0x0b6c3e88)) for pc, a in own)
            live = 0x100 * s_ + 0x38                       # what FUN_08d2e634(slot) returns from a fresh mirror
            ok = (c.peek32(CUR) == s_ and c.rb(NB) == 0 and c.peek32(e) == 1 and c.peek32(LOOPF) == 1 and
                  c.peek32(LOOPF + 4) == 1 and c.peek32(PST) == 4 and okw and
                  (c.peek32(0x0b6c3e84) == 3 and c.rb(0x0b6c3e88) == 1) == bool(bit) and
                  (c.peek32(e + 0xc) & 0xffff0000) not in (0xdead0000, 0xbeef0000))
            if not ok:
                t7bad.append(('B', stale, s_, bit, hex(c.peek32(CUR)), hex(c.peek32(e + 0xc)), [(hex(p), hex(a)) for p, a in own[:5]]))
    c, calls = a3_rig(stale)
    c.wb(NA, 6); c.wb(NB, 3)
    c.call(S9.A3_CONSUMER, (), max_steps=80000)
    t7n += 1
    if not (c.peek32(CUR) == 2 and c.rb(NA) == 0 and c.rb(NB) == 0):
        t7bad.append(('AB', stale))
check('T7 / T7c A3: the 700 consumer FUN_08d3c198 (through sync_08d4b0bc) for byte A = 1..9 (current = A - 1, byte '
      'cleared, the GUI refresh, its own writes only tid[0] / li[0] / the cue words) and byte B = slot + 1 (| 0x80) for '
      'slots 0..8 (li[slot] filled, the loop flags, state 4, the slip words with bit 7), both bytes in one pass; with a '
      'stale o8 mirror planted (T7c) li[slot] +0xc comes from the engine\'s live record: %d cases' % t7n, not t7bad,
      t7bad[:3])


# ------------------------------------------------------------------ T8: the chain W4 -> walk -> LEAD2
def cr_t8(p, rnd):
    p['G'] = {k: 1 if k == 6 else 0 for k in range(1, 9)}
    for k in range(9):
        p['rec'][k][0x1c] = 1 if k == 6 else 0
pl = mk_plan(4242, crafted=cr_t8)
out = run_writer('rb', 4, pl)[0]
t9_after = [int.from_bytes(out[0][i:i + 4], 'little') for i in range(0, S9.T9_SIZE, 4)] if out else None
w_else = walk_run('rb', [0] * 12, t9_after)[0] if t9_after else None
def lead_with(cur, t9v):
    c = Cpu(img)
    stop = []
    c.stubs[0x08d3c4f2] = lambda cc: stop.append(1)
    c.poke32(0x0b6c3d4c, 1); c.poke32(CUR, cur)
    for i, v in enumerate(t9v):
        c.poke32(T9 + 4 * i, v)
    c.poke32(MK2CTX_RB + 0x428, 0x1111)
    c.poke32(MK2CTX_RB + 0x508 + cur * 0x80 + 0x14, 0x2222)
    c.r[15] = SP
    c.call(S9.LEAD_FN, max_steps=60000)
    return bool(stop)
check('T8 chain: W4 with only hot cue F (slot 6) gated -> T9[6] = {1,0,1,0}, nothing else flagged; the walk on it takes the '
      'else branch; LEAD2 with cur = 6 (record id != the live id) enters the stop path, with cur = 4 (gate failed) it does '
      'not (the old 4-slot index read the deck record\'s {1,0} there)',
      t9_after is not None and t9_after[36:40] == [1, 0, 1, 0] and
      not [v for i, v in enumerate(t9_after) if v and not 36 <= i < 40] and w_else == 1 and
      lead_with(6, t9_after) and not lead_with(4, t9_after), t9_after)
print('RESULT: %d/%d' % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
