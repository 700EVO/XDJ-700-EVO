"""fw.py: the two MAIN apps (XDJ-700 v1.15, XDJ-1000MK2) and their Ghidra call graphs (tools/cg, dumped with
tools/cg/CallGraph.java: per function entry, body min/max, size, callees, literal words read by its instructions as
[pc, pool address, size, value]).  Shared by the MK2 DJcont transplant tools."""
import gzip, json, os, struct, bisect, collections

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.normpath(os.path.join(HERE, '..', '..'))
ROOT = os.path.normpath(os.path.join(PROJ, '..', '..', '..'))
APP = {'700': os.path.join(ROOT, 'firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin'),
       'mk2': os.path.join(ROOT, 'firmware/extracted/XDJ1KMK2_fw_extracted/MAIN_app_0xA8000000.bin')}
B = 0x08000000

# the DJcont module on both (first function .. the next module's first function)
CORE = {'700': (0x08be8d6c, 0x08c2125c), 'mk2': (0x0930f744, 0x0934e5b4)}
# what the transplant copies from the MK2: the DJcont module and the audio-library code only it relies on: the file
# format parsers with their tag / artwork readers (0x0938504c.., used by the MK2 DJcont with its own structures) and the
# file-decoder layer (0x09393394..).  FLAC / ALAC helpers (0x0938c858.., 0x0938db8c..) are left out: the 700's DSP has no
# decoder for them, their callers get a failing stub (manual.FLAC_STUBS: E-8302 on load; the 8 Hot Cue Preload + FLAC
# build decodes FLAC on the main CPU instead, src/cpudec).  Each span ends at the next function's entry (the last literal
# pool comes along).
# (FLAC_COPY below adds the FLAC / ALAC spans when MK2CORE_FLAC=1)
COPY = [(0x0930f744, 0x0934e5b4),
        (0x0938504c, 0x0938c5a4),           # parsers, tag / artwork readers (+ the small helpers between them)
        (0x09393394, 0x09398358),           # the file-decoder layer
        (0x0924a468, 0x0924cda8)]           # the MP4 box reader family: its info record is laid out
                                            # differently from the 700's twin (0x08b2c450: +0x5f vs +0x63 ...), so
                                            # mapping it to the 700's would make every M4A fail (E-8305), so it is copied
# (spans closed under literal pools and relative branches: transplant.py asserts it)
# MK2CORE_FLAC=1 (make.sh flac, the 8 Hot Cue Preload + FLAC variant only): the MK2's FLAC / ALAC
# code on the SH4 (it parses the stream info, opens / seeks the stream and feeds the DSP the compressed bytes; request
# types 5 / 6), as on the XDJ-1000MK2, for the 700 DSP's lossless module (src/lldsp: the backspin-dj decoder).
# The spans are the closure of the 8 entries
# manual.FLAC_STUBS stubs otherwise (direct calls, function pointers, the vtables of the FLAC file-info class 0x0811964c
# and its base 0x0811991c): 149 functions + 47 small virtual methods, ~74 KB, incl. the MK2 media module's buffer code
# (0x094b974c..0x094c1730), the MP4 'alac' readers and the MK2 allocator (malloc + _sbrk_r 0x095a64cc, free 0x095a5fd8,
# calloc, new, delete: the 700's malloc has no heap; its sbrk = manual.FLAC_SBRK = transplant.py's flac_sbrk on the MP4
# area's OS pool block).  C library functions with an exact 700 twin are mapped, not copied.  Without the knob nothing
# here is used: the preload / Combined builds do not change (make.sh checks).
FLAC_COPY = [(0x0924cda8, 0x0924e3dc), (0x09256bc0, 0x09256d38), (0x0938c5a4, 0x0938d7c0), (0x0938db8c, 0x0938e5a4),
             (0x09392772, 0x09392ad2), (0x093932dc, 0x09393394), (0x09427b32, 0x0942a304), (0x0942da84, 0x0942fa44),
             (0x09430040, 0x094303f8), (0x09435d56, 0x09436730), (0x0943aab8, 0x0943b33a), (0x094738f4, 0x09474304),
             (0x094b974c, 0x094c1730), (0x095a4ec4, 0x095a4f84), (0x095a5158, 0x095a5178), (0x095a52cc, 0x095a53b4),
             (0x095a5908, 0x095a5998), (0x095a5ae4, 0x095a5b4c), (0x095a5d58, 0x095a5d6c), (0x095a5fd8, 0x095a6060),
             (0x095a64cc, 0x095a65ec), (0x095a6970, 0x095a6c8c), (0x095a6cec, 0x095a6d70), (0x095a6f10, 0x095a7048),
             (0x095b954c, 0x095b9550)]
# literal words of the FLAC code that look like MK2 image addresses but are numbers: the MD5 round constants T[7] =
# 0xa8304613 and T[12] = 0x895cd7be of FLAC__MD5Transform (FUN_0942da84; the other 62 classify as const already).  The
# Relocated as rodata pointers they would copy two 8 KB 'objects' and give wrong MD5 sums.  inventory.build
# classes them const (kept as they are), by pool address: {pool: value}.
FLAC_CONSTS = {0x0942de58: 0xa8304613, 0x0942de6c: 0x895cd7be}
# words outside the copied code that inventory.trace's 'code pointer anywhere in the image' scan would take as entries
# but that are instructions, {address: value}.  0x09567578 (mov.b r3,@-r0 ; bt) reads as 0x89313420, a word inside
# the literal pool 0x09313408..0x09313453 of FUN_09312f76.  As an entry the pool decoded as code, its halfword
# 0x09313434 (da30) as mov.l @(0xc0,pc),r10, and the live instruction pair at 0x093134f8 (6ba2 0d86) became a 'glob'
# literal: relocated, it was 0x08c06342 in the copy, an illegal instruction where the servicer sends an active memory
# loop to the DSP (every track with one crashed at load).  inventory.build refuses any relocated literal read only
# from inside other literal words.
NOT_PTRS = {0x09567578: 0x89313420}
FLAC = os.environ.get('MK2CORE_FLAC') == '1'
if FLAC:
    COPY = COPY + FLAC_COPY
# (MK2CORE_FLAC) FLAC_COPY copies whole spans, so it also carries MK2 code
# that the stock MK2's decoder path never runs (libFLAC's encoder-side helpers, the FILE* API, unused metadata calls):
# untraced by inventory.trace and holding 79 `mov.l` sites whose literals keep MK2 addresses (reloc_scan check 6).  Those
# bytes are zero-filled in the copy, each range = an untraced run of a FLAC span with a stale
# site, minus every traced byte and the 8 bytes from each traced mova target (double constants read with fmov @r0+).
# (lo, hi, start, kind) for fw.fall_ins: 'term' start = the unconditional delayed branch before the range, the gap pool /
# pad only; 'fill' start = the previous range's end, the gap traced pool words; 'data' start = the last traced
# unconditional delayed branch before it (rts / bra / jmp + a slot that is no transfer, checked), the gap = MK2 bytes kept
# (untraced code or mova constants, the identity check pins them).  No traced branch / mova / literal / table points into
# any range (transplant asserts it at s20; verify_transplant and reloc_scan check the images with fw.dead_refs).
FLAC_ZERO = ((0x09256caa, 0x09256d30, 0x09256ca6, 'term'),   #  134 B,  3 stale mov.l
             (0x0938c8ea, 0x0938c92e, 0x0938c8e6, 'term'),   #   68 B,  2
             (0x0938c950, 0x0938c960, 0x0938c94c, 'term'),   #   16 B,  1
             (0x0938ca50, 0x0938ca90, 0x0938ca4c, 'term'),   #   64 B,  2
             (0x0938dd16, 0x0938dd5c, 0x0938dd12, 'term'),   #   70 B,  8
             (0x0938e390, 0x0938e452, 0x0938e372, 'data'),   #  194 B,  3
             (0x09429f0c, 0x0942a046, 0x09429da2, 'data'),   #  314 B,  1 (after the double at 0x09429f04)
             (0x09435df4, 0x09435f40, 0x09435df0, 'term'),   #  332 B,  3
             (0x09435f50, 0x0943610e, 0x09435df0, 'data'),   #  446 B,  7
             (0x094364da, 0x09436560, 0x094364d6, 'term'),   #  134 B,  2
             (0x0943ac4a, 0x0943ad78, 0x0943ac46, 'term'),   #  302 B,  3
             (0x0943ad80, 0x0943b33a, 0x0943ad78, 'fill'),   # 1466 B,  6
             (0x094b97f2, 0x094b980a, 0x094b97ee, 'term'),   #   24 B,  1
             (0x094b9866, 0x094b9892, 0x094b9862, 'term'),   #   44 B,  1
             (0x094ba548, 0x094ba680, 0x094ba520, 'term'),   #  312 B, 12
             (0x094bac68, 0x094bac7a, 0x094bac64, 'term'),   #   18 B,  1
             (0x094c0b04, 0x094c1496, 0x094c0aaa, 'data'))   # 2450 B, 23
# MK2 code inside COPY that the stock MK2 itself never runs: no Ghidra function or xref, no aligned
# image word (P0 / P1 / P2), branch, mova or switch table into it, untraced by inventory.trace, each after an rts / bra +
# slot.  Copied byte for byte like the rest of COPY (it is the MK2's
# code; cutting it is impossible for 6 of 7 runs: live code and its pool sit on both sides).  Entries (lo, hi, guard, name):
# guard = the unconditional delayed branch (rts / bra) whose slot ends the code before the run, traced or the run before
# it (E tail, B01b, B06, B11b, B13, B16b..B16g); between guard + 4 and lo only pool / pad halfwords lie (E tail: pad, the dead-only
# word 0x0934b170 (a DEAD_LITS word) and E head's live-shared pool 0x0934b174..0x0934b193).  Checked at
# build time by transplant.py, verify_transplant.py and reloc_scan.mk2_residue (on the final app).
# B01a..B16g: 24 more runs (16 blocks), found by enumerating every untraced copied mov.l whose word still held its MK2
# address; each proven dead in the stock MK2 and unreached on the 700.  31 runs, 8392 B.
# The proof's limit: "no referrer" covers words, mova and pc-relative branches; a pointer computed as base + offset (a
# mov.w offset table, add #imm) is not ruled out (inventory.trace leaves 34 jmp @Rn unresolved in COPY).
DEAD_RUNS = ((0x09320114, 0x093201ea, 0x09320110, 'A'),        # InBufMngSub: 2 out-of-line DSP-status waits (inlined live)
             (0x09324f78, 0x09324f8a, 0x09324f74, 'B'),        # MidManager: unused abort callback (700 twin 0x08bfb036,
                                                               #   dead in the stock 700 too)
             (0x09324ffc, 0x0932504e, 0x09324ff8, 'C'),        # MidManager: a DSP buffer-level predicate
             (0x09332986, 0x093329c8, 0x09332982, 'D'),        # DSP doorbell 0x11838110 wait (700 twin 0x08c07fbe, dead too)
             (0x0934b134, 0x0934b16e, 0x0934b130, 'E head'),   # beat-grid snap "nearest beat" FUN_0934b134, first part
             (0x0934b194, 0x0934b27a, 0x0934b16a, 'E tail'),   # E head's rest (entered from E head's bf/s 0x0934b166 and
                                                               #   its bra 0x0934b16a -> 0x0934b1dc, across the pool) up
                                                               #   to its rts 0x0934b1e6, then a second function
                                                               #   0x0934b1ea..0x0934b27a ("nearest bar start"); guard =
                                                               #   E head's bra; 700 twins 0x08c1f37c / 0x08c1f424 dead too
             (0x093865ae, 0x09386742, 0x093865aa, 'F'),        # FLAC parser unit: two read_at helpers
             # further runs
             (0x0924cc64, 0x0924ccac, 0x0924cc5e, 'B01a'),     # libFLAC safe_malloc_mul_2op_ (encoder helper)
             (0x0924ccb8, 0x0924cda0, 0x0924cca8, 'B01b'),     # FLAC__bitmath_silog2 / _wide; guard = B01a's rts
             (0x09317b10, 0x09317ba6, 0x09317b0c, 'B02'),      # out-of-line beat packet send (700 twin 0x08bf03d0 dead)
             (0x09317f94, 0x09318004, 0x09317f90, 'B03'),      # beat packet header + send (700 twin 0x08bf083a dead)
             (0x0931e4dc, 0x0931e57e, 0x0931e4d8, 'B04'),      # InBufMngSub handshake; guard = bra of the dly_tsk loop
             (0x0931f066, 0x0931f0ae, 0x0931f062, 'B05'),      # level -> delay table (inlined in FUN_0931f110)
             (0x0931f0c8, 0x0931f110, 0x0931f0aa, 'B06'),      # same, copy 2; guard = B05's rts
             (0x093228ae, 0x09322958, 0x093228aa, 'B07'),      # InBufFile request / ack (700 twin 0x08bfa410 dead)
             (0x0932b914, 0x0932b946, 0x0932b910, 'B09'),      # DbComm request wrapper (700 twin 0x08c01368)
             (0x0932d100, 0x0932d170, 0x0932d0fc, 'B10'),      # InBufMng lookup by track key
             (0x0932d27c, 0x0932d4a4, 0x0932d262, 'B11a'),     # InBufMng lookups 1..4
             (0x0932d4b0, 0x0932d560, 0x0932d4a0, 'B11b'),     # lookup 5; guard = lookup 4's rts
             (0x0932e050, 0x0932e07a, 0x0932e042, 'B12'),      # dly_tsk thunk + 6000000 / x
             (0x0934ae10, 0x0934aeee, 0x0934ae0c, 'B13a'),     # MidManager setter (+0xe74) + sibling; no literal fix
             (0x0934aef4, 0x0934af6c, 0x0934aeea, 'B13'),      # MidManager stride-0x50 setter; guard = B13a's rts
             (0x0934be2e, 0x0934bf28, 0x0934be2a, 'B14'),      # DJcont debug-trace ring (700 twin 0x08c1fcae dead)
             (0x0934d742, 0x0934d7bc, 0x0934d73e, 'B15'),      # TxDspDEC oserr handler; guard = bra of FUN_0934d6c8's loop
             (0x0938b314, 0x0938b7ee, 0x0938b300, 'B16a'),     # libFLAC fixed.c ENCODER (best predictor ...), split at
             (0x0938b808, 0x0938baac, 0x0938b7ea, 'B16b'),     #   its own pool islands (each after an unconditional bra)
             (0x0938baae, 0x0938bb1a, 0x0938baa8, 'B16c'),
             (0x0938bb28, 0x0938bde0, 0x0938bb16, 'B16d'),     #   (0x0938bb28..2f = the ln2 double, mova data)
             (0x0938bdec, 0x0938c11e, 0x0938bddc, 'B16e'),
             (0x0938c140, 0x0938c40c, 0x0938c11a, 'B16f'),
             (0x0938c42c, 0x0938c5a4, 0x0938c408, 'B16g'))     #   ends at the end of COPY span 2
# their literal words that no traced code reads (each read by a dead run only): transplant.py gives them the relocation
# the traced words with the same MK2 value get, so no MK2 address is left in them.  (0x093250b8 = 0x11837620, C's DSP base,
# is not one: class dsp, translated at run time by route B's xl_rd as the live raw words are.)
# the value is the traced twin's when one exists; else DEAD_EXT (ext), RAM() (bss) or MD() (mdata) - transplant.py.
DEAD_LITS = (0x09320208, 0x093250a4, 0x093250bc, 0x093250c0, 0x09332b50, 0x0934b43c, 0x0934b440, 0x0934b450,
             0x0938675c, 0x09386760, 0x09386764, 0x09386768, 0x0938676c,
             # 43 more, read by the runs B01a..B16g only
             0x0924ccac, 0x0924ccb4,
             0x09317bcc, 0x09317bd0, 0x09317bd4, 0x09317bd8, 0x09317be0, 0x09317be4,
             0x09318144, 0x09318148, 0x09318150, 0x09318154, 0x0931815c,
             0x0931e680, 0x0931f0c4, 0x0931f2d4, 0x09322ac4, 0x0932bb14, 0x0932d274,
             0x0932d4a4, 0x0932d4ac, 0x0932d758, 0x0932e2b8, 0x0932e2bc, 0x0934b170,
             0x0934bf40, 0x0934bf44, 0x0934bf48, 0x0934bf50, 0x0934bf54, 0x0934bf58, 0x0934d970,
             0x0938b7fc, 0x0938bb24, 0x0938bde0, 0x0938bde8, 0x0938c120, 0x0938c124, 0x0938c128, 0x0938c134,
             0x0938c418, 0x0938c424, 0x0938c428)
# MK2 ext functions only dead runs call (no traced word holds them): the stock-700 twin (mapping.Matcher exact twin,
# bodies equal but for displacements)
DEAD_EXT = {0x095a64cc: 0x08e1d1b4,     # malloc (B01a)
            0x095a61de: 0x08e1d0ae,     # libm log() (B16)
            0x095a51c8: 0x08e1c56c,     # SHC 64-bit compare (B16; +0x18 like the traced 0x095a51b0 -> 0x08e1c554)
            0x095a5200: 0x08e1c584}     # SHC 64-bit compare (B16)
# (MK2CORE_FLAC) the FLAC code copies the MK2 allocator (FLAC_COPY span 0x095a64cc..): malloc is then copied
# code, and B01a's malloc literal gets what its traced twins get - the copy (the traced twin first)
if FLAC:
    DEAD_EXT = {k: v for k, v in DEAD_EXT.items() if not any(lo <= k < hi for lo, hi in FLAC_COPY)}
# dead-run literals with NO 700 equivalent, kept at the MK2 value (exact; read only by the named run).  The build asserts
# they are unchanged, read by dead runs only and still unrelocatable; if one becomes relocatable it moves to DEAD_LITS.
# Wrong on the 700 by construction (B01b would jsr into the PWV7 copy buffer; B14 would touch area 4): dead code only.
DEAD_PINS = {0x0924cda0: 0x095a5190,    # B01b: SHC signed 64-bit a<b; the 700 has only unsigned / reversed variants
             0x0934bf38: 0x13ba00f4,    # B14: wp32 .data word, not in a copied MD object (MK2 FUN_092a0d00 splits it)
             0x0934bf3c: 0x13ba00f8}    # B14: wp16, same
# PTN5: the MK2 TxDsp servicer FUN_09312f76 (live on route B) and its helpers drive SH7724
# port N data register PNDR bit 5 (pin PTN5): HIGH while audio moves, LOW ~20 passes after it stops.  The stock 700 sets
# PTN5 as an output LOW in its bootloader (PNCR 0x9400) and never moves it; the 700 board net is unknown (the MAIN
# schematic is in RRV4638, not here).  These are every MK2 COPY word holding PNDR, each with every mov.l that reads it
# (all byte read-modify-writes: mov.b @Rn,r0; and #223 / or #32; mov.b r0,@Rn).  transplant points the six words at a
# private RAM byte (syms 'ptn5'), so the MK2 logic runs unchanged and the pin keeps the stock 700 level.
PNDR = 0xa4050138
PTN5_POOLS = {0x09314960: (0x093147b0,),
              0x09315e28: (0x09315d2c,),
              0x093160a0: (0x09315ff6,),
              0x0931633c: (0x093161b8, 0x09316208),
              0x09316afc: (0x0931687a, 0x09316994, 0x093169c0, 0x09316a0e, 0x09316a4a, 0x09316a9e, 0x09316ad4),
              0x09316c80: (0x09316b1c, 0x09316b52)}


def uncond_delayed(op):
    """rts / rte / bra / jmp @Rn / braf Rn: an unconditional delayed branch (no fall-through past its slot)"""
    return op in (0x000b, 0x002b) or op >> 12 == 0xa or op & 0xf0ff in (0x402b, 0x0023)
# its static RAM (.bss): the 700's ends where the djdb module's starts, the MK2's likewise
BSS = {'700': (0x09d22148, 0x09d30180), 'mk2': (0x0b5dd410, 0x0b5f105c)}
# initialized data (.data): RAM [lo, hi) and the image copy the startup (0x08000800) copies it from.  The MK2 has 256 MB of
# RAM and keeps .data at 0x13b96e0c..; the 700's RAM ends below 0x10000000 (an emulator that maps 256 MB for both hides
# MK2 .data addresses left in copied code, the player faults on them) - the transplant gives every .data object the
# copied code uses its own initialized copy (inventory class 'mdata').
DATA = {'700': (0x0e709f28, 0x0e74f054, 0x08e36fcc), 'mk2': (0x13b96e0c, 0x13be53d4, 0x095c0c84)}


def phys(v):
    """P1/P2 mirrors -> the 0x0xxxxxxx address"""
    return v & 0x1fffffff if v >= 0x80000000 else v


def lit_value(d, pa, sz):
    """a literal pool word of the stock app d as the call graph records it: size 4 = u32 LE, size 2 = u16 LE (zero-extended)"""
    o = (pa & 0x1fffffff) - B
    return struct.unpack_from('<I' if sz == 4 else '<H', d, o)[0]


class FW:
    def __init__(self, tag, data=None):
        self.tag = tag
        self.d = data if data is not None else open(APP[tag], 'rb').read()
        self.fn = {}
        # the static call-graph recipe (tools/cg/make_recipe.py from the Ghidra dump): the literal
        # values are not in it, they come from the extracted stock app (not `data`, which may be a modified copy)
        stock = self.d if data is None else open(APP[tag], 'rb').read()
        with gzip.open(os.path.join(PROJ, 'tools', 'cg', f'cg{tag}.recipe.gz'), 'rt') as f:
            for line in f:
                r = json.loads(line)
                r['l'] = [[pc, pa, sz, lit_value(stock, pa, sz)] for pc, pa, sz in r['l']]
                self.fn[r['e']] = r
        self.entries = sorted(self.fn)
        self._callers = None
        self.core = CORE[tag]
        self.bss = BSS[tag]
        self.data = DATA[tag]

    def data_init(self, a):
        """the initial (image) word of the .data RAM address a"""
        lo, hi, rom = self.data
        assert lo <= a < hi
        return self.u32(a - lo + rom)

    def u32(self, a):
        return struct.unpack_from('<I', self.d, a - B)[0]

    def u16(self, a):
        return struct.unpack_from('<H', self.d, a - B)[0]

    def in_image(self, a):
        return B <= a < B + len(self.d)

    def owner(self, a):
        i = bisect.bisect_right(self.entries, a) - 1
        if i >= 0 and self.fn[self.entries[i]]['lo'] <= a <= self.fn[self.entries[i]]['hi']:
            return self.entries[i]
        return None

    def callees(self, e):
        out = set(self.fn[e]['c'])
        for pc, pa, sz, v in self.fn[e]['l']:
            if phys(v) in self.fn and sz == 4:
                out.add(phys(v))
        return out

    @property
    def callers(self):
        if self._callers is None:
            c = collections.defaultdict(set)
            for e in self.fn:
                for t in self.callees(e):
                    c[t].add(e)
            self._callers = c
        return self._callers

    def core_fns(self):
        lo, hi = self.core
        return sorted(e for e in self.fn if lo <= e < hi)

    def string(self, a, n=64):
        a = phys(a)
        if not self.in_image(a):
            return None
        s = self.d[a - B:a - B + n].split(b'\0')[0]
        if len(s) >= 3 and all(32 <= c < 127 or c in (9, 10, 13) for c in s):
            return s.decode('latin1')
        return None


def _hw_target(a, op):
    """the halfword op at a as a pc-relative reference: (target, kind) or (None, None)"""
    if op >> 12 == 0xd or op >> 8 == 0xc7:
        return (a & ~3) + 4 + (op & 0xff) * 4, 'pc-relative load / mova'
    if op >> 12 == 0x9:
        return a + 4 + (op & 0xff) * 2, 'pc-relative mov.w'
    if op >> 12 in (0xa, 0xb):
        d = op & 0xfff
        return a + 4 + 2 * (d - 0x1000 if d & 0x800 else d), 'bra / bsr'
    if op >> 8 in (0x89, 0x8b, 0x8d, 0x8f):
        d = op & 0xff
        return a + 4 + 2 * (d - 0x100 if d & 0x80 else d), 'bt / bf'
    return None, None


def _data_ok(img, data, base, out):
    """the reviewed data words `data` {addr: value}: the halfwords to leave undecoded; a word that no longer holds its
    reviewed value is reported (and decoded like any other halfword)"""
    skip = set()
    for a, v in sorted((data or {}).items()):
        got = struct.unpack_from('<I', img, a - base)[0]
        if got == v:
            skip.update((a, a + 2))
        else:
            out.append('reviewed data word %#x = %#x (want %#x)' % (a, got, v))
    return skip


def flac_zero_check(img, to_copy, inherited, code_hw, tr_code, tr_jumps, base=B):
    """(MK2CORE_FLAC) the proofs for FLAC_ZERO in image img, with the trace instead of
    decoding every halfword: the FLAC spans mix code and data, and their dead parts are not decoded on purpose.
    to_copy: MK2 address -> copy address.  inherited(addr, value): the aligned word is not this build's (it equals the
    image before the FLAC zero layout existed, or the MK2 original at that copy position) - it cannot point into a range
    but by coincidence.  code_hw: the copy addresses of every halfword that may run (the traced MK2 code's copies and
    this build's own code), decoded.  tr_code: the traced MK2 code addresses; tr_jumps: the traced branch / call / table
    targets (MK2 addresses).  -> (dead copy ranges, problems):
      1. each range all zero;
      2. no aligned word of img that is not inherited points into a range (P0 / P1 / P2);
      3. no halfword of code_hw is a pc-relative load / mova / mov.w / bra / bsr / bt / bf into a range;
      4. before each range: 'term' / 'data' start = an unconditional delayed branch whose slot is no transfer (copy and
         MK2), 'fill' start = the previous range's end; no traced code from after the slot ('fill': start) up to the
         range, and no traced branch / call / table target in that gap (nothing runs or jumps into the bytes before it)."""
    u16 = lambda a: img[a - base] | img[a - base + 1] << 8
    dead, bad, prev = [], [], None
    for lo, hi, st, kind in FLAC_ZERO:
        n0 = to_copy(lo)
        dead.append((n0, n0 + (hi - lo)))
        if n0 is None or any(img[n0 - base:n0 - base + (hi - lo)]):
            bad.append('1. %#x (copy %s): not zero' % (lo, n0 and hex(n0)))
        if kind == 'fill':
            if st != prev:
                bad.append('4. %#x: fill start %#x is not the previous range end' % (lo, st))
            g0 = st
        else:
            s0 = to_copy(st)
            if not uncond_delayed(u16(s0)) or _transfer(u16(s0 + 2)):
                bad.append('4. %#x: guard %#x is %04x %04x' % (lo, st, u16(s0), u16(s0 + 2)))
            g0 = st + 4
        if any(g0 <= x < lo for x in tr_code) or any(g0 <= x < hi for x in tr_jumps):
            bad.append('4. %#x: traced code or a traced jump target in %#x..%#x' % (lo, g0, hi))
        prev = hi
    inside = lambda a: any(l <= a < h for l, h in dead)
    n = len(img) & ~3
    for i, (v,) in enumerate(struct.iter_unpack('<I', img[:n])):
        a = base + 4 * i
        if v < 0xc0000000 and inside(phys(v)) and not inside(a) and not inherited(a, v):
            bad.append('2. word %#x = %#x' % (a, v))
    for a in sorted(set(code_hw)):
        if inside(a):
            bad.append('3. code halfword %#x inside a range' % a)
            continue
        t, kind = _hw_target(a, u16(a))
        if t is not None and inside(t):
            bad.append('3. %s %#x (%04x) -> %#x' % (kind, a, u16(a), t))
    return dead, bad


def dead_refs(img, dead, scan, base=B, data=None):
    """every reference INTO the zero-filled ranges `dead` [(lo, hi), ...] of the app image
    img from outside them, as strings: (1) any 4-aligned word of the whole image whose value (P0 / P1 / P2) lies in one;
    (2) EVERY halfword in the ranges `scan` [(lo, hi), ...] (the code around them: a pc-relative reader lies <= 1 KB
    before its pool, a bra / bsr <= 4 KB away) decoded as an instruction: a mov.l / mov.w @(disp,pc) or mova whose pool /
    target lies in one, a bra / bsr / bt / bf / bt/s / bf/s that lands in one.  Nothing is guessed to be data (a
    'pool word' heuristic would also skip live instructions whose address a data halfword decoded to): the only
    halfwords left undecoded are those of `data` {addr: value}, the reviewed pool words whose halfwords decode as a
    reference into a range, and only while each still holds its reviewed value.  Empty = a stray entry into a filled
    range can only come through a computed pointer (none in the reviewed code) or by running off the code before it
    (fall_ins)."""
    inside = lambda a: any(lo <= a < hi for lo, hi in dead)
    out = []
    n = len(img) & ~3
    for i, (v,) in enumerate(struct.iter_unpack('<I', img[:n])):
        if v < 0xc0000000 and inside(phys(v)) and not inside(base + 4 * i):
            out.append('word %#x = %#x' % (base + 4 * i, v))
    skip = _data_ok(img, data, base, out)
    for lo, hi in scan:
        for a in range(max(base, lo) & ~1, min(base + len(img) - 1, hi), 2):
            if inside(a) or a in skip:
                continue
            op = img[a - base] | img[a - base + 1] << 8
            t, kind = _hw_target(a, op)
            if t is not None and inside(t):
                out.append('%s %#x (%04x) -> %#x' % (kind, a, op, t))
    return out


def _transfer(op):
    """any control transfer (an instruction that may not sit in a delay slot): bra / bsr / bt / bf (/s), jmp / jsr,
    braf / bsrf, rts / rte"""
    return (op >> 12 in (0xa, 0xb) or op >> 8 in (0x89, 0x8b, 0x8d, 0x8f) or op & 0xf0ff in (0x402b, 0x400b, 0x0023, 0x0003)
            or op in (0x000b, 0x002b))


def fall_ins(img, dead, entries, scan, base=B, data=None):
    """nothing runs off kept code into a zero-filled range.  entries [(lo, start,
    kind), ...], one per range start lo, say what lies before it:
      'term'  start = an unconditional delayed branch (rts / rte / bra / jmp / braf) whose delay slot start+2 is no
              control transfer; the gap start+4 .. lo is data,
      'fill'  start = the end of another range of `dead` (zeros: an illegal instruction before anything falls on); the gap
              start .. lo is data,
      'data'  start = a data block the caller pins byte for byte; the gap start .. lo is it.
    'data' in a 'term' / 'fill' gap: each halfword is a nop, the one alignment halfword right after a delay slot, or part
    of a pool word: a 4-aligned word some mov.l @(disp,pc) of `scan` (outside the gaps, the ranges and the reviewed `data`
    words) reads, or a halfword some mov.w @(disp,pc) reads.  And: no bra / bsr / bt / bf of `scan` lands in a gap (a jump
    into the data before a range would run on into it), no aligned word of the image points into a 'term' / 'fill' gap.
    Returns the problems as strings (empty = none).  (A mov.l of `scan` is any halfword that decodes as one, data
    included: the pool test is an over-approximation; the branch before the gap and 'no branch into it' are exact.)"""
    inside = lambda a: any(lo <= a < hi for lo, hi in dead)
    u16 = lambda a: img[a - base] | img[a - base + 1] << 8
    out = []
    gaps = []
    for lo, start, kind in entries:
        if not any(l == lo for l, h in dead):
            out.append('%#x: no range starts there' % lo)
            continue
        if kind == 'term':
            op, slot = u16(start), u16(start + 2)
            if not uncond_delayed(op) or _transfer(slot) or not start + 4 <= lo:
                out.append('%#x: %#x is %04x %04x, not an unconditional branch + delay slot' % (lo, start, op, slot))
            gaps.append((start + 4, lo, kind, lo))
        elif kind == 'fill':
            if not any(h == start for l, h in dead) or not start <= lo:
                out.append('%#x: %#x is no range end' % (lo, start))
            gaps.append((start, lo, kind, lo))
        elif kind == 'data':
            gaps.append((start, lo, kind, lo))
        else:
            out.append('%#x: kind %r' % (lo, kind))
    ingap = lambda a: any(g0 <= a < g1 for g0, g1, k, l in gaps)
    skip = _data_ok(img, data, base, out)
    wpool, hpool, br = set(), set(), []
    for lo, hi in scan:
        for a in range(max(base, lo) & ~1, min(base + len(img) - 1, hi), 2):
            if inside(a) or ingap(a) or a in skip:
                continue
            op = u16(a)
            t, kind = _hw_target(a, op)
            if t is None:
                continue
            if op >> 12 == 0xd:
                wpool.add(t)
            elif op >> 12 == 0x9:
                hpool.add(t)
            elif kind in ('bra / bsr', 'bt / bf') and ingap(t):
                br.append('%s %#x (%04x) -> %#x' % (kind, a, op, t))
    for g0, g1, kind, lo in gaps:
        if kind == 'data':
            continue
        for a in range(g0, g1, 2):
            if not (u16(a) == 0x0009 or (kind == 'term' and a == g0 and a % 4 == 2) or (a & ~3) in wpool or a in hpool):
                out.append('%#x: %#x (%04x) before it is no pool word / nop / pad' % (lo, a, u16(a)))
    out += ['%s into the data before a range' % x for x in br]
    inpool = lambda a: any(g0 <= a < g1 for g0, g1, k, l in gaps if k != 'data')   # a 'data' block has data pointers
    n = len(img) & ~3
    for i, (v,) in enumerate(struct.iter_unpack('<I', img[:n])):
        if v < 0xc0000000 and inpool(phys(v)) and not ingap(base + 4 * i):
            out.append('word %#x = %#x into the pool words before a range' % (base + 4 * i, v))
    return out
