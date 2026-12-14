"""The player's 8-byte flash settings record on a FINAL app: one ownership table for every bit, every chained pack /
unpack hook, and a random round trip through the whole chain on the SH-4 interpreter (the map is written down in docs/SETTINGS_RECORD.md - keep the two in step).

usage: check_settings.py <final app> [<syms.json> | <stages dir> ...] [--stock <stock app>] [--seeds N] [--mutations]
                         [--known <defect>] [--no-loader]
  syms     the stage symbol files that name the hooks and their states (s01, s03b, s05, s10, s11, s12, s13, s15h); a directory
           stands for its *.syms.json. Default: the stages/ folder next to the app, else ../stages (build/dspcpu).
  --stock  the stock app (default: firmware/extracted/XDJ700_fw_extracted/MAIN_app_0xA8000000.bin under the repo root):
           the stock packer / unpacker run on it with the same inputs give the reference for every bit no hook owns.
  --seeds  random round trips (default 300).
  --mutations  self-test: copies of the final with one hook's mask shifted by a bit (and MONO encodings the
           stock boot loader wipes / migrates); every copy must fail the checks. Then the test of section 8: run without
           the stock loader, section 8 must let the earlier MONO encoding pass (it does depend on the loader).
  --no-loader  (research only) section 8 skips the stock loader (the record goes straight into the shadow).
  --known <defect>  accept a listed known defect (XFAIL), and only it; once it is gone (XPASS) the check fails until the
           switch is removed. None is listed. (The stock packer body rewrites byte 6 bits 1..3 = the player number AFTER
           the hooks, so the waveform colour lives in byte 5 bits 6..7 - docs/SETTINGS_RECORD.md section 4.)

checks
  1  static: the stock packer / unpacker bodies and their helpers are stock, the entry patches jump into the chains,
     the ROM default record is stock
  2  chain order: the hooks the interpreter walks through (pack and unpack) = the order the stage symbols give, each
     owner once, nothing unknown in between, ending at the stock body
  3  declared ownership table: no record bit has two owners (stock fields included); free bits listed
  4  measured ownership: each pack hook run ALONE (its continuation stubbed) writes exactly its owners' bits (from
     all-0 and all-1 old buffers); each unpack hook alone writes only its owners' states; in the whole packer (hooks +
     stock body) flipping one owner's state moves exactly that owner's declared bits
  5  random round trip: random states and random old buffers -> the whole pack chain -> the record (each owner's bits =
     its encoding, every bit no hook owns = what the stock app's packer makes of the same input, the flash write gets
     the buffer's halfwords) -> the whole unpack chain on a fresh copy -> the same states (incl. DEVSET_COLOR, the brake
     constant K at 0x08d3714c, the stock settings, the HISTORY name), the stock settings = the stock app's unpacker's;
     a second and third pack with the same states send nothing; r8..r14, pr and the stack kept; no write outside the
     record buffers / REC_IDX (pack) or the owners' states (unpack)
  6  exits (hooks alone, the stock body stubbed): registers and the displaced pushes at REC_PACK_CONT,
     REC_UNPACK_CONT and REC_UNPACK_SKIP; an invalid PMS packs as TYPE 1
  7  r5 = 0 (only the settings reset FUN_08d6a128 passes it, after re-reading the ROM default record): every hook takes
     its default, stage 1 decodes the record as the stock reader does, stock field +0x00 kept; the defaults = what the
     ROM default record decodes to = the power-on values in the image
  8  boot loader: a power cycle through the STOCK settings task. The packed record goes into a
     fake 8 KB settings sector (flash 0x7F0000: the ROM default record, then the record, the "FBOK" signature) and the
     stock loader FUN_08c5be40 runs on it (flash erase / program / the lock stubbed), then the boot record load
     FUN_08d69ab0 (shadow -> REC_BUF -> the whole unpack chain, r5 = 1) on scrambled states. For MONO 1..11 x VINYL
     BRAKE LENGTH 0..7 x HOT CUE COLOR 0 / 1 (176 cycles, the other states random) plus random states: no erase, no program, the
     shadow = the record, every state back (the brake's K too), the stock settings = the stock app's unpacker's. Also:
     the loader code / sector tables / signature / FUN_08d69ab0 are stock; every packed record of [5] / [8] has byte 6
     bit 0 = 0 and bits 4..6 >= 2 (the loader's rule: bit 0 = 1 -> erase + the ROM default record, every setting lost;
     bits 4..6 = 0 / 1 -> format migration, bytes 4..5 rewritten); and the loader on all 256 byte-6 values classifies
     as that rule says (wipe 128 / migrate 32 / kept 96), so a wrong model of the loader shows.
     [5] alone goes pack -> unpack and never runs the loader (the emulator re-formats the sector at every boot, so it
     would not show a wiped record either).
"""
import sys, os, json, glob, random, struct, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
TW_EMU = os.path.join(HERE, '..', '..', 'XDJ700 Tweaks', 'src', 'sh4emu.py')   # the Tweaks interpreter (has call(pr=))
_spec = importlib.util.spec_from_file_location('tw_sh4emu', TW_EMU)
_emu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_emu)
CPU, EmuError = _emu.CPU, _emu.EmuError
TW_ASM = os.path.join(HERE, '..', '..', 'XDJ700 Tweaks', 'src', 'sh4asm.py')   # (the earlier-encoding mutant)

B = 0x08000000
# ---------------------------------------------------------------------------------------------- stock addresses
REC_PACK, REC_PACK_CONT = 0x08d69b92, 0x08d69b9c                      # FUN_08d69b92 (5 pushes displaced, literal +6)
REC_UNPACK, REC_UNPACK_CONT, REC_UNPACK_SKIP = 0x08d6a230, 0x08d6a23c, 0x08d6a24a   # 6 instructions displaced, literal +8
REC_BUF, REC_IDX = 0x0b707dd0, 0x0e7341ec        # two 40-byte buffers (8 settings bytes + 32-byte name), index word
SET = 0x0a8be548                                 # the stock settings words the packer reads (r4 in FUN_08d69b92)
NAME = 0x0a8be564                                # SET + 0x1c: the HISTORY name, record +8..+39 (unpack clears 34 bytes)
GET_A0, SET_A0 = 0x08cf9548, 0x08cf953c          # getter / setter of SET + 0xa0 (byte 6 bits 1..3): the player number
                                                 # in use - the LINK-up code 0x08d7bc40 sets it from the link message,
                                                 # FUN_08cfaa94 / FUN_08cfac26 (and wc_set) read it as the player number
                                                 # when SET+0x9c == 1 or SET+0x04 (byte 1 bits 2..4) == 0
MEMSET, MEMCMP = 0x08e1d954, 0x08e1d2b4
WRITE_REC, SEND_NAME = 0x08c5de4a, 0x08c5df52    # record halfwords -> settings task (flash append); name -> task
ROM_DEFAULT = 0x0807e0ac                         # default record, 4 halfwords as words (+0x10: "HISTORY")
DEVSET_COLOR = 0x0a8be93a                        # Colored Waveforms: the stock per-device colour byte 1 / 3 / 4
SP0 = 0x0fff0000
SENT = _emu.RET_SENTINEL
MARK = [0x5a5a0000 | (i << 8) | i for i in range(16)]                   # register markers r0..r15

# stock code the record goes through (all must be byte-identical to the stock app; the entries are the hooks)
STOCK_RANGES = [(REC_PACK_CONT, 0x08d6a128, 'packer body FUN_08d69b92 + its pools (to FUN_08d6a128)'),
                (REC_UNPACK_CONT, 0x08d6a3cc, 'unpacker body + pool'),
                (GET_A0 - 12, GET_A0 + 12, 'FUN_08cf953c / FUN_08cf9548 (SET+0xa0 setter / getter)'),
                (0x08cf979c, 0x08cf97a0, 'their pool word'),
                (MEMCMP, MEMCMP + 0x2c, 'memcmp FUN_08e1d2b4'), (MEMSET, MEMSET + 0x80, 'memset FUN_08e1d954'),
                (ROM_DEFAULT - 4, ROM_DEFAULT + 0x18, 'ROM default record')]
ENTRY = (0xd001, 0x402b, 0x0009)                 # mov.l @(1,pc),r0 / jmp @r0 / nop
# the settings task's flash side: the boot loader and what it calls (section 8)
LOADER, BOOT = 0x08c5be40, 0x08d69ab0            # FUN_08c5be40 (settings task init 0x08c5b882), FUN_08d69ab0 (0x08cf34f2)
F_ERASE, F_PROG = 0x08c5bcdc, 0x08c5bd2c         # sector erase; program one halfword (r4 = offset, r5 = value)
F_LOCK, F_UNLOCK, F_REC2 = 0x08dfd1ac, 0x08dfd1b8, 0x08c5e42c
SECT, SECT_LEN = 0x007f0000, 0x2000              # the record sector (P2 0xa07f0000; table 0x0807dc70[0x1fc])
SHADOW = 0x0a4fd0f4                              # the task's copy: +4..+16 = the 4 record halfwords (as words)
SIG_AT = 0x0807e0f8                              # "FBOK", the sector's last 4 bytes (FUN_08c5b970)
LOADER_RANGES = [(0x08c5b800, 0x08c5f200, 'settings task: FUN_08c5b874 init, FUN_08c5b970 signature, FUN_08c5bcdc / '
                  'FUN_08c5bd2c / FUN_08c5bdcc (erase, program, re-format), FUN_08c5be40 loader, FUN_08c5bff4 write, the loop'),
                 (0x0807dc70, 0x0807e100, 'the sector tables 0x0807dc70 / 0x0807de8c + the "FBOK" signature'),
                 (BOOT, REC_PACK, 'the boot record load FUN_08d69ab0')]

# ---------------------------------------------------------------------------------------------- the stock fields
# (settings offset, {record byte: mask}, values, encoder).  Read off the stock packer 0x08d69b9c..0x08d69f9c and the
# unpacker 0x08d6a23c..0x08d6a38c (docs/SETTINGS_RECORD.md has the table).  +0x00 is applied only when r5 != 0.
def _f(off, masks, values, enc, note=''):
    return dict(off=off, masks=masks, values=list(values), enc=enc, note=note)


STOCK_FIELDS = [
    _f(0x00, {1: 0xe0}, range(8), lambda v: {1: v << 5}, 'not applied when r5 = 0'),
    _f(0x04, {1: 0x1c}, range(8), lambda v: {1: v << 2}),
    _f(0x08, {1: 0x03}, range(4), lambda v: {1: v}),
    _f(0x0c, {0: 0xe0}, range(8), lambda v: {0: v << 5}),
    _f(0x10, {0: 0x10}, range(2), lambda v: {0: v << 4}),
    _f(0x14, {2: 0x08}, range(2), lambda v: {2: v << 3}),
    _f(0x18, {0: 0x0e, 5: 0x04}, range(9), lambda v: {0: (4 if v == 8 else v) << 1, 5: (v == 8) << 2}, '8 = byte 5 bit 2'),
    _f(0x40, {3: 0x3c}, range(1, 17), lambda v: {3: ((v - 1) & 15) << 2}, 'stored minus 1'),
    _f(0x44, {2: 0xe0, 3: 0x03}, range(32), lambda v: {2: (v & 7) << 5, 3: v >> 3}),
    _f(0x48, {0: 0x01}, range(2), lambda v: {0: v}),
    _f(0x4c, {3: 0x80}, range(2), lambda v: {3: v << 7}),
    _f(0x50, {3: 0x40}, range(2), lambda v: {3: v << 6}),
    _f(0x58, {2: 0x10}, range(2), lambda v: {2: v << 4}),
    _f(0x5c, {2: 0x04}, range(2), lambda v: {2: v << 2}),
    _f(0x60, {4: 0xc0}, range(4), lambda v: {4: v << 6}),
    _f(0x64, {4: 0x38}, range(8), lambda v: {4: v << 3}),
    _f(0x68, {4: 0x04}, range(2), lambda v: {4: v << 2}),
    _f(0x6c, {4: 0x03}, range(4), lambda v: {4: v}),
    _f(0x70, {2: 0x02}, range(2), lambda v: {2: v << 1}),
    _f(0x74, {2: 0x01}, range(2), lambda v: {2: v}),
    _f(0x78, {5: 0x01}, range(2), lambda v: {5: v}),
    _f(0x7c, {5: 0x02}, range(2), lambda v: {5: v << 1}),
    _f(0xa0, {6: 0x0e}, range(8), lambda v: {6: v << 1}, 'FUN_08cf9548() & 7, back via FUN_08cf953c'),
]
NAME_LEN = 32


# ---------------------------------------------------------------------------------------------- arguments
def parse_args(argv):
    opts = dict(app=None, syms=[], stock=None, seeds=300, mutations=False, known=set(), loader=True)
    it = iter(argv)
    for a in it:
        if a == '--stock': opts['stock'] = next(it)
        elif a == '--seeds': opts['seeds'] = int(next(it))
        elif a == '--mutations': opts['mutations'] = True
        elif a == '--no-loader': opts['loader'] = False
        elif a == '--known':
            k = next(it)
            if k not in KNOWN:
                sys.exit(f"check_settings: unknown --known {k} (known: {', '.join(KNOWN)})")
            opts['known'].add(k)
        elif opts['app'] is None: opts['app'] = a
        else: opts['syms'].append(a)
    if opts['app'] is None:
        sys.exit(__doc__)
    return opts


# known defects --known accepts (name: one line). None.
KNOWN = {}


def load_syms(app, paths):
    if not paths:
        d = os.path.dirname(os.path.abspath(app))
        for c in (os.path.join(d, 'stages'), os.path.join(d, '..', 'stages')):
            if os.path.isdir(c):
                paths = [c]
                break
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, '*.syms.json'))) if os.path.isdir(p) else [p]
    sy = {}
    for f in files:
        sy[os.path.basename(f).split('_')[0]] = json.load(open(f))
    need = ['s01', 's03b', 's05', 's10', 's11', 's12', 's13', 's15h']     # (s15h = MONO)
    miss = [k for k in need if k not in sy]
    if miss:
        sys.exit(f"check_settings: stage symbols missing: {miss} (looked in {paths})")
    return sy


def default_stock():
    root = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..'))
    return os.path.join(root, 'firmware/extracted', 'XDJ700_fw_extracted', 'MAIN_app_0xA8000000.bin')


# ---------------------------------------------------------------------------------------------- the owners
class Owner:
    """One owner of record bits: a hook's state (or a stock settings field)."""

    def __init__(self, name, where, masks, values, put, get, enc, default=None, pack_sym=None, unpack_sym=None,
                 decode=None, stock_off=None, mvalues=None, addrs=(), fixed=False, zero=None):
        self.name, self.where, self.masks, self.values = name, where, masks, list(values)
        self.put, self.get, self.enc = put, get, enc
        self.default = default            # state after an r5 = 0 unpack (None: decodes the record anyway)
        self.decode = decode              # record bytes -> the state the unpack hook makes of them (any bits)
        self.pack_sym, self.unpack_sym, self.stock_off = pack_sym, unpack_sym, stock_off
        self.mvalues = list(mvalues) if mvalues is not None else self.values   # values the packer takes (measuring)
        self.addrs = addrs                # (address, size) the unpack hook may write
        self.fixed = fixed                # no player copy: the pack hook keeps its bits 0, the
                                          # unpack hook sets the default whatever the record holds
        # bits the owner writes and always keeps 0 (MONO's byte 6 bit 0, the stock boot loader's erase flag); a
        # fixed owner's are all its bits
        self.zero = dict(masks) if fixed else dict(zero or {})

    def live(self):
        """the bits a change of this owner's state can move: its declared bits but the always-0 ones"""
        return {b: m & ~self.zero.get(b, 0) for b, m in self.masks.items() if m & ~self.zero.get(b, 0)}

    @property
    def hook(self):
        return self.stock_off is None


# MONO code K -> (v, e): v = record byte 6 bits 4..6 (2..7 only: the stock boot loader
# FUN_08c5be40 migrates v 0 / 1), e = byte 7 bit 3 (the PLAYHEAD player copy's bit); byte 6 bit 0 always 0 (the loader's
# erase flag).  An independent copy of build_mono.py's VE.
MONO_VE = {7: (2, 0), 1: (4, 0), 9: (5, 0), 3: (6, 0), 2: (7, 0), 4: (2, 1), 5: (3, 1), 6: (4, 1), 8: (5, 1),
           10: (6, 1), 11: (7, 1)}       # DISCO, VERIDIS QUO (T6-17); (3, 0) = 0x32 stays unassigned (-> 7)
MONO_MAX = 11


def _mono_enc(k):
    v, e = MONO_VE.get(k if 1 <= k <= MONO_MAX else 7, MONO_VE[7])
    return {6: v << 4, 7: e << 3}


def _mono_dec(r):
    ve = ((r[6] >> 4) & 7, (r[7] >> 3) & 1)
    return next((k for k, x in MONO_VE.items() if x == ve), 7)


# an earlier MONO encoding (x = K ^ 7 in byte 6 bits 0 / 4 / 5 / 6): only for the mutant that shows section 8 catches it.
# Its 4 bits hold every code of today's range 1..MONO_MAX (it shipped with 1..9): the test of [8] needs it to round-trip
# all of them without the loader (T6-17 added codes 10 / 11)
def _old_mono_enc6(k):
    x = (k if 1 <= k <= MONO_MAX else 7) ^ 7
    return (x & 1) | ((((x >> 1) & 1) ^ 1) << 5) | (((x >> 2) & 1) << 6) | (((x >> 3) & 1) << 4)


def _old_mono_dec6(b6):
    k = ((b6 & 1) | ((((b6 >> 5) & 1) ^ 1) << 1) | (((b6 >> 6) & 1) << 2) | (((b6 >> 4) & 1) << 3)) ^ 7
    return k if 1 <= k <= MONO_MAX else 7


def build_owners(sy):
    s01, s03b, s05, s10, s11, s12, s13, s15h = (sy[k] for k in ('s01', 's03b', 's05', 's10', 's11', 's12', 's13', 's15h'))
    MC = s15h['MC']                                  # MONO WAVEFORM COLOR: the code K byte
    ST, AUTOLD = s01['ST'], s01['AUTOLD']
    # build_toggle.py / build_wcp.py PLAYER_COPY (colour / playhead kept in the player's own record, or fixed defaults),
    # written into their symbol files; absent = the copy
    WC_COPY, WP_COPY = s05.get('player_copy', True), s12.get('player_copy', True)
    VAR_RANGE = s03b['VAR_RANGE']
    # GATE CUE: the Tweaks stage s15i (build_gate.py; the button = Beat Jump s03b's, the engine =
    # own8 on route B), when built
    s15i = sy.get('s15i')
    GATE = s15i is not None
    VAR_GATE = s15i['VAR_GATE'] if GATE else None
    # BPM WITH TWO DECIMALS: the Tweaks stage bp19 (build_bpm2.py), when built; its packer heads the chain (in front of
    # GATE CUE's)
    bp19 = sy['bp19']['bp'] if 'bp19' in sy else None
    BPM2 = bp19 is not None
    VAR_BP = bp19['VAR_BP'] if BPM2 else None
    PMS, VALID = s10['PMS'], s10['VALID']
    # TW_PM_STACKED=0 (s10 syms "PM_STACKED": 0, Combined dspcpuflac): TYPE 1 / TYPE 2 only - byte 5 bit 6
    # stays s10's (pm_pack clears it on every pack: an old STACKED record self-heals), always 0, ignored by the reader
    PM_ST = s10.get('PM_STACKED', 1) != 0
    QV, WS, BV, K_LIT = s11['QV'], s12['WS'], s13['BV'], s13['K_LIT']
    KOF = {code: s13['KS'][i] for i, (_, _, code) in enumerate(s13['VALUES'])}
    assert sorted(KOF) == list(range(8)), "brake: 8 codes"
    W = lambda a: (lambda c, v: c.poke32(a, v))
    R = lambda a: (lambda c: c.peek32(a))

    def pm_put(c, v):
        c.wb(PMS, v); c.wb(PMS + 1, VALID)
        c.wb(PMS + 4, 0x33); c.wb(PMS + 5, 0x44)          # the renderer's flags: unpack must clear them

    def bk_get(c):
        return (c.peek32(BV), c.peek32(K_LIT))

    owners = [
        Owner('HOT CUE COLOR', 's01 Tweaks build_hotcue.py w_pack / w_unpack (word ST)', {6: 0x80}, range(2),
              W(ST), R(ST), lambda v: {6: v << 7}, None, 'w_pack', 'w_unpack', decode=lambda r: r[6] >> 7,
              addrs=((ST, 4),)),
        Owner('HOT CUE AUTO LOAD', 's01 Tweaks build_hotcue.py w_pack / w_unpack (word AUTOLD)', {7: 0x03}, range(3),
              W(AUTOLD), R(AUTOLD), lambda v: {7: v}, None, 'w_pack', 'w_unpack',
              decode=lambda r: 0 if r[7] & 3 == 3 else r[7] & 3, addrs=((AUTOLD, 4),)),
        Owner('BEAT JUMP page', 's03b Beat Jump build_range.py rg_pack / rg_unpack (word VAR_RANGE)', {7: 0x80},
              range(2), W(VAR_RANGE), R(VAR_RANGE), lambda v: {7: v << 7}, 0, 'rg_pack', 'rg_unpack',
              decode=lambda r: r[7] >> 7, addrs=((VAR_RANGE, 4),)),
    ] + ([
        # BPM WITH TWO DECIMALS (the tap on the info bar's BPM box): byte 5 bit 5, 0 = OFF (the stock bottom half); the
        # packer takes bit 0 of the word
        Owner('BPM TWO DECIMALS', 'bp19 Tweaks build_bpm2.py bp_pack / bp_unpack (word VAR_BP)', {5: 0x20},
              range(2), W(VAR_BP), R(VAR_BP), lambda v: {5: (v & 1) << 5}, 0, 'bp_pack', 'bp_unpack',
              decode=lambda r: (r[5] >> 5) & 1, mvalues=range(4), addrs=((VAR_BP, 4),)),
    ] if BPM2 else []) + ([
        # GATE CUE (the UTILITY row = the PERFORM GATE button): byte 5 bit 7, WAVEFORM COLOR's
        # last spare bit (wc_pack keeps the whole byte); old flash / the ROM default 0x04 -> 0 = OFF
        Owner('GATE CUE', 's15i Tweaks build_gate.py gt_pack / gt_unpack (word VAR_GATE)', {5: 0x80},
              range(2), W(VAR_GATE), R(VAR_GATE), lambda v: {5: v << 7}, 0, 'gt_pack', 'gt_unpack',
              decode=lambda r: r[5] >> 7, addrs=((VAR_GATE, 4),)),
    ] if GATE else []) + [
        Owner('WAVEFORM COLOR', 's05 Colored Waveforms build_toggle.py wc_pack / wc_unpack (byte DEVSET_COLOR)',
              # without the player copy WAVEFORM COLOR keeps only bit 7 (always 0): bit 6 is
              # PHASE METER STACKED's (wc_pack's clear mask 0x7f).  none: bit 7 is GATE CUE's
              # (wc_pack keeps the whole byte, `and #0xff`)
              {5: 0xc0} if WC_COPY else {}, (1, 3, 4), lambda c, v: c.wb(DEVSET_COLOR, v), lambda c: c.rb(DEVSET_COLOR),
              (lambda v: {5: {1: 0, 3: 1, 4: 2}[v] << 6}) if WC_COPY else (lambda v: {}), 1, 'wc_pack', 'wc_unpack',
              decode=(lambda r: {0: 1, 1: 3, 2: 4, 3: 1}[(r[5] >> 6) & 3]) if WC_COPY else (lambda r: 1),
              addrs=((DEVSET_COLOR, 1),), fixed=not WC_COPY),
        # TYPE 1 / TYPE 2 / STACKED: TYPE 2 = byte 7 bit 2, STACKED = byte 5 bit 6
        # (WAVEFORM COLOR's spare bit) with bit 2 clear - the stock 700 reads a STACKED record as TYPE 1
        Owner('PHASE METER TYPE', 's10 Tweaks build_phasemeter.py pm_pack / pm_unpack (PMS +0, valid +1)', {7: 0x04, 5: 0x40},
              range(3), pm_put, lambda c: c.rb(PMS), lambda v: {7: int(v == 1) << 2, 5: int(v == 2) << 6}, 0, 'pm_pack',
              'pm_unpack', decode=lambda r: 1 if r[7] & 4 else (2 if r[5] & 0x40 else 0), addrs=((PMS, 2), (PMS + 4, 2)))
        if PM_ST else
        # (TW_PM_STACKED=0) TYPE 1 / TYPE 2: byte 7 bit 2; byte 5 bit 6 declared (always written 0), never read
        Owner('PHASE METER TYPE', 's10 Tweaks build_phasemeter.py pm_pack / pm_unpack (PMS +0, valid +1; TW_PM_STACKED=0)',
              {7: 0x04, 5: 0x40}, range(2), pm_put, lambda c: c.rb(PMS), lambda v: {7: v << 2, 5: 0}, 0, 'pm_pack',
              'pm_unpack', decode=lambda r: 1 if r[7] & 4 else 0, addrs=((PMS, 2), (PMS + 4, 2)), zero={5: 0x40}),
        # QV: bits 3..4, the packer takes the low 2 bits of the word (codes 0..3; bit 5 is BPM WITH TWO DECIMALS')
        Owner('QUANTIZE BEAT VALUE', 's11 Tweaks build_qbv.py qb_pack / qb_unpack (word QV)', {5: 0x18}, range(4),
              W(QV), R(QV), lambda v: {5: (v & 3) << 3}, 0, 'qb_pack', 'qb_unpack',
              decode=lambda r: (r[5] >> 3) & 3, mvalues=range(8), addrs=((QV, 4),)),
        # no player copy: no record bit (byte 7 bit 3 is MONO's; wp_pack leaves it alone);
        # PLAYER_COPY = True: byte 7 bit 3 - and with MONO the two owners clash ([3], and [8] says why)
        Owner('PLAYHEAD POSITION', 's12 Tweaks build_wcp.py wp_pack / wp_unpack (byte WS: 1 CENTER / 2 LEFT)',
              {7: 0x08} if WP_COPY else {}, (1, 2), lambda c, v: c.wb(WS, v), lambda c: c.rb(WS),
              (lambda v: {7: (v == 2) << 3}) if WP_COPY else (lambda v: {7: 0}), 1, 'wp_pack', 'wp_unpack',
              decode=(lambda r: 2 if r[7] & 8 else 1) if WP_COPY else (lambda r: 1), addrs=((WS, 1),), fixed=not WP_COPY),
        Owner('VINYL BRAKE LENGTH', 's13 Tweaks build_brake.py bk_pack / bk_unpack (word BV + constant K)',
              {7: 0x70}, range(8), W(BV), bk_get, lambda v: {7: v << 4}, 0, 'bk_pack', 'bk_unpack',
              decode=lambda r: (r[7] >> 4) & 7, addrs=((BV, 4), (K_LIT, 4))),
        # MONO WAVEFORM COLOR: code K 1..11 (1 PINK .. 6 AQUA, 7 BLUE (DEFAULT), 8 PURPLE, 9 USB
        # BACKGROUND, 10 DISCO, 11 VERIDIS QUO); byte 6 bits 4..6 = v (2..7), bit 0 = 0, byte 7 bit 3 = e (MONO_VE); the
        # ROM default 0x22, the stale 0x32 and every unused (v, e) -> 7; the packer takes K & 15 (an invalid K packs as 7).
        # Byte 6 bit 0 is declared (always written 0), so the encoder covers it as "owned, value 0" ([3]: the declared bits
        # are checked by the measured ones, [4] / [5] / [8])
        Owner('MONO WAVEFORM COLOR', 's15h Tweaks build_mono.py mn_pack / mn_unpack (byte MC)', {6: 0x71, 7: 0x08},
              range(1, MONO_MAX + 1), lambda c, v: c.wb(MC, v), lambda c: c.rb(MC), _mono_enc, 7, 'mn_pack', 'mn_unpack',
              decode=_mono_dec, mvalues=range(16), addrs=((MC, 1),), zero={6: 0x01}),
    ]
    by = {o.name: o for o in owners}
    by['VINYL BRAKE LENGTH'].kof = KOF
    for f in STOCK_FIELDS:
        a = SET + f['off']
        owners.append(Owner(f"stock +{f['off']:#04x}", 'stock packer / unpacker' + (' - ' + f['note'] if f['note'] else ''),
                            f['masks'], f['values'], W(a), R(a), f['enc'], stock_off=f['off']))
    # hook entry addresses from the stage symbols; the expected chain links (hook -> the hook it continues at)
    pk = {'mn_pack': s15h['labels']['mn_pack'],
          'bk_pack': s13['labels']['bk_pack'], 'wp_pack': s12['labels']['wp_pack'], 'qb_pack': s11['labels']['qb_pack'],
          'pm_pack': s10['pm_pack'], 'wc_pack': s05['wc_pack'], 'rg_pack': s03b['labels']['rg_pack'],
          'w_pack': s03b['pack_next']}
    up = {'mn_unpack': s15h['labels']['mn_unpack'],
          'bk_unpack': s13['labels']['bk_unpack'], 'wp_unpack': s12['labels']['wp_unpack'],
          'qb_unpack': s11['labels']['qb_unpack'], 'pm_unpack': s10['pm_unpack'], 'wc_unpack': s05['wc_unpack'],
          'rg_unpack': s03b['labels']['rg_unpack'], 'w_unpack': s03b['unpack_next']}
    nxt_p = {pk['mn_pack']: s15h['chain']['pack'],
             pk['bk_pack']: s13['chain']['pack'], pk['wp_pack']: s12['chain']['pack'], pk['qb_pack']: s11['chain']['pack'],
             pk['pm_pack']: s10['chain']['pack'], pk['wc_pack']: s05['chain']['pack'], pk['rg_pack']: s03b['pack_next'],
             pk['w_pack']: REC_PACK_CONT}
    nxt_u = {up['mn_unpack']: s15h['chain']['unpack'],
             up['bk_unpack']: s13['chain']['unpack'], up['wp_unpack']: s12['chain']['unpack'],
             up['qb_unpack']: s11['chain']['unpack'], up['pm_unpack']: s10['chain']['unpack'],
             up['wc_unpack']: s05['chain']['unpack'], up['rg_unpack']: s03b['unpack_next'], up['w_unpack']: None}
    if GATE:                                        # gt_* at the head, then s15h's mn_*
        pk['gt_pack'], up['gt_unpack'] = s15i['labels']['gt_pack'], s15i['labels']['gt_unpack']
        nxt_p[pk['gt_pack']], nxt_u[up['gt_unpack']] = s15i['chain']['pack'], s15i['chain']['unpack']
    if BPM2:                                        # bp_* in front of gt_*
        pk['bp_pack'], up['bp_unpack'] = bp19['labels']['bp_pack'], bp19['labels']['bp_unpack']
        nxt_p[pk['bp_pack']], nxt_u[up['bp_unpack']] = bp19['chain']['pack'], bp19['chain']['unpack']
    env = dict(PM_ST=PM_ST, S10=s10, MC=MC, MONO=s15h, VAR_GATE=VAR_GATE, GATE=GATE, VAR_BP=VAR_BP, BPM2=BPM2, WC_COPY=WC_COPY, WP_COPY=WP_COPY, ST=ST, AUTOLD=AUTOLD, VAR_RANGE=VAR_RANGE, PMS=PMS, VALID=VALID, QV=QV, WS=WS, BV=BV, K_LIT=K_LIT, KOF=KOF,
               pk=pk, up=up, nxt_p=nxt_p, nxt_u=nxt_u, K_STOCK=s13['K_STOCK'])
    return owners, env


# ---------------------------------------------------------------------------------------------- interpreter
class TCPU(CPU):
    """The Tweaks interpreter, logging every jmp target (the chain links)."""
    jlog = None

    def exec(self, op, pc, in_delay=False):
        nxt, d = CPU.exec(self, op, pc, in_delay)
        if d is not None and d[1] == 'jmp' and self.jlog is not None:
            self.jlog.append(d[0])
        return nxt, d


def u16(img, a): return struct.unpack_from('<H', img, a - B)[0]
def u32(img, a): return struct.unpack_from('<I', img, a - B)[0]


class Rig:
    """One interpreter per image; every run sets all the state it depends on."""

    def __init__(self, img, owners, env):
        self.cpu = TCPU(bytearray(img))
        self.owners, self.env = owners, env
        self.sent = []
        c = self.cpu
        c.stubs[WRITE_REC] = lambda c: self.sent.append(('rec', tuple(c.r[i] & 0xffff for i in (4, 5, 6, 7))))
        c.stubs[SEND_NAME] = lambda c: self.sent.append(('name', c.r[4]))
        self.exits = []

    # ---- state
    def put_states(self, st):
        for o in self.owners:
            o.put(self.cpu, st[o.name])

    def get_states(self):
        return {o.name: o.get(self.cpu) for o in self.owners}

    def put_name(self, s):
        for i in range(36):
            self.cpu.wb(NAME + i, s[i] if i < len(s) else 0)

    def get_name(self):
        return bytes(self.cpu.rb(NAME + i) for i in range(NAME_LEN))

    def put_bufs(self, idx, b0, b1):
        self.cpu.poke32(REC_IDX, idx)
        for i in range(40):
            self.cpu.wb(REC_BUF + i, b0[i]); self.cpu.wb(REC_BUF + 40 + i, b1[i])

    def buf(self, k):
        return bytes(self.cpu.rb(REC_BUF + 40 * k + i) for i in range(40))

    # ---- runs
    def _regs(self):
        c = self.cpu
        c.r = list(MARK)
        c.r[15] = SP0
        c.writes.clear()
        self.sent.clear()
        c.jlog = []

    def pack(self, hooks_only=False):
        """Run FUN_08d69b92 from its entry. Returns (writes, jlog)."""
        c = self.cpu
        self._regs()
        if hooks_only:
            c.stubs[REC_PACK_CONT] = self._pack_exit
        try:
            c.call(REC_PACK, (), max_steps=200000)
        finally:
            c.stubs.pop(REC_PACK_CONT, None)
        regs_ok = all(c.r[i] == MARK[i] for i in range(8, 15)) and c.r[15] == SP0
        return list(c.writes), list(c.jlog), regs_ok

    def unpack(self, rec_addr, r5, hooks_only=False):
        c = self.cpu
        self._regs()
        c.r[4], c.r[5] = rec_addr, r5
        self.exp_r13 = rec_addr
        if hooks_only:
            c.stubs[REC_UNPACK_CONT] = lambda c: self._unpack_exit('cont')
            c.stubs[REC_UNPACK_SKIP] = lambda c: self._unpack_exit('skip')
        try:
            c.call(REC_UNPACK, (rec_addr, r5), max_steps=200000)
        finally:
            c.stubs.pop(REC_UNPACK_CONT, None); c.stubs.pop(REC_UNPACK_SKIP, None)
        regs_ok = all(c.r[i] == MARK[i] for i in range(8, 15)) and c.r[15] == SP0
        return list(c.writes), list(c.jlog), regs_ok

    def alone(self, entry, conts, r4=0, r5=0):
        """Run ONE hook: its continuations stubbed (conts: address -> bytes the displaced prologue pushed there)."""
        c = self.cpu
        self._regs()
        c.r[4], c.r[5] = r4, r5

        def mk(n):
            def f(c):
                if n == 12:
                    c.pr = c.peek32(c.r[15])
                c.r[15] += n
            return f
        for a, n in conts.items():
            c.stubs[a] = mk(n)
        try:
            c.call(entry, (r4, r5), max_steps=20000)
        finally:
            for a in conts:
                c.stubs.pop(a, None)
        return list(c.writes)

    # the stock body stubbed: check what the hooks hand over, then do what its epilogue would
    def _pack_exit(self, c):
        sp = c.r[15]
        pushed = [c.peek32(SP0 - 4 * (i + 1)) for i in range(5)]           # r10, r11, r12, r13, r14
        ok = (sp == SP0 - 20 and pushed == MARK[10:15] and c.r[8] == MARK[8] and c.r[9] == MARK[9])
        self.exits.append(('pack', ok, sp, pushed, c.r[8], c.r[9]))
        c.r[14], c.r[13], c.r[12], c.r[11], c.r[10] = (c.peek32(sp + 4 * i) for i in range(5))
        c.r[15] = sp + 20

    def _unpack_exit(self, kind):
        c = self.cpu
        sp = c.r[15]
        pushed = [c.peek32(SP0 - 4 * (i + 1)) for i in range(3)]           # r13, r14, pr
        ok = (sp == SP0 - 12 and pushed == [MARK[13], MARK[14], SENT] and c.r[13] == self.exp_r13
              and all(c.r[i] == MARK[i] for i in range(8, 13)))
        self.exits.append((kind, ok, sp, pushed, c.r[13]))
        c.pr = c.peek32(sp); c.r[14] = c.peek32(sp + 4); c.r[13] = c.peek32(sp + 8)
        c.r[15] = sp + 12


# ---------------------------------------------------------------------------------------------- helpers
def masks_union(owners, hooks=None):
    m = [0] * 8
    for o in owners:
        if hooks is None or o.hook == hooks:
            for b, v in o.masks.items():
                m[b] |= v
    return m


def enc_record(owners, st, old):
    """Expected record bytes 0..7: each owner's encoding, free bits from the old buffer.  The stock fields go first and
    the hooks last, so a hook bit the stock body rewrites shows up as a difference (not hidden by the order)."""
    r = list(old[:8])
    for o in sorted(owners, key=lambda x: x.hook):
        e = o.enc(st[o.name])
        for b, mk in o.masks.items():
            r[b] = (r[b] & ~mk & 0xff) | (e.get(b, 0) & mk)
    return r


def rand_state(rng, owners):
    return {o.name: rng.choice(o.values) for o in owners}


def rand_name(rng):
    n = rng.randrange(0, NAME_LEN)
    return bytes(rng.randrange(0x20, 0x7f) for _ in range(n))


def fmt_masks(m):
    return ' '.join(f"b{b}:{v:#04x}" for b, v in sorted(m.items()) if v)


def write_ranges(writes):
    return [(a, a + n) for a, n, _ in writes]


def inside_any(rngs, allow):
    return all(any(lo <= a and e <= hi for lo, hi in allow) for a, e in rngs)


# ---------------------------------------------------------------------------------------------- the checks
class Report:
    def __init__(self, quiet=False):
        self.quiet, self.fails, self.total, self.xfails, self.xpass, self.failed = quiet, 0, 0, 0, [], []
        self.recs = []                    # every record section 5 packed (section 8's loader rule)
        self.sec, self.failed8 = 0, set()     # the section running; the failed checks of section 8

    def check(self, cond, msg):
        self.total += 1
        if not cond:
            self.fails += 1
            self.failed.append(msg)
            if self.sec == 8:
                self.failed8.add(msg)
        if not self.quiet:
            print(('  ok   ' if cond else '  FAIL ') + msg)
        return cond

    def xfail(self, msg):
        self.total += 1
        self.xfails += 1
        if not self.quiet:
            print('  XFAIL ' + msg)

    def say(self, msg):
        if not self.quiet:
            print(msg)


def run_checks(img, stock, owners, env, seeds, known, quiet=False, loader=True, only8=False):
    rep = Report(quiet)
    chk, say = rep.check, rep.say
    by = {o.name: o for o in owners}
    hooks = [o for o in owners if o.hook]
    KOF, K_LIT = env['KOF'], env['K_LIT']
    if only8:                             # (the test of section 8: --mutations)
        section8(rep, img, stock, owners, env, seeds, loader)
        return rep

    # ---------------------------------------------------------------- 1 static
    say("[1] static: stock bodies, entry patches, ROM default record")
    for s, e, what in STOCK_RANGES:
        chk(img[s - B:e - B] == stock[s - B:e - B], f"{what} {s:#x}..{e:#x} = stock")
    chk(tuple(u16(img, REC_PACK + 2 * i) for i in range(3)) == ENTRY, "packer entry -> mov.l / jmp (literal at +6)")
    chk(tuple(u16(img, REC_UNPACK + 2 * i) for i in range(3)) == ENTRY and u16(img, REC_UNPACK + 6) == 0x0009,
        "unpacker entry -> mov.l / jmp (literal at +8)")
    chk([u16(stock, REC_PACK + 2 * i) for i in range(5)] == [0x2fa6, 0x2fb6, 0x2fc6, 0x2fd6, 0x2fe6]
        and [u16(stock, REC_UNPACK + 2 * i) for i in range(6)] == [0x2fd6, 0x2fe6, 0x4f22, 0x2558, 0x8d07, 0x6d43],
        "the stock app's prologues (what the last hook replays)")
    chk(u32(img, 0x08d69dd0) == REC_IDX and u32(img, 0x08d69dd4) == REC_BUF and u32(img, 0x08d69df8) == SET
        and u32(img, 0x08d6a0e4) == GET_A0 and u32(img, 0x08d6a3c0) == SET_A0 and u32(img, 0x08cf979c) + 0x17ec == SET + 0xa0,
        "packer / unpacker literals: REC_IDX, REC_BUF, SET, the SET+0xa0 getter / setter")
    rom = [u32(img, ROM_DEFAULT + 4 * i) for i in range(4)]
    chk(rom == [0x0179, 0x403f, 0x0495, 0x0022], f"ROM default record {' '.join('%04x' % h for h in rom)}")
    rom_rec = b''.join(struct.pack('<H', h) for h in rom)
    wc = env['pk']['wc_pack']
    chk(DEVSET_COLOR in [u32(img, a) for a in range(wc & ~3, (wc & ~3) + 0x100, 4)],
        f"wc_pack's pool holds DEVSET_COLOR {DEVSET_COLOR:#x}")

    # ---------------------------------------------------------------- 2 chain order
    say("[2] chain order (interpreter walk = stage symbols)")
    rg = Rig(img, owners, env)
    rg.put_states({o.name: o.values[0] for o in owners}); rg.put_name(b'X'); rg.put_bufs(0, bytes(40), bytes(40))
    def walk(head, links, end):
        """the chain the stage symbols give: head, then each hook's recorded continuation, up to the stock body"""
        out, h = [], head
        while h in links and len(out) < 20:
            out.append(h); h = links[h]
        return out + [end if h is None else h]

    for kind, entry, lit, links, syms, end in (
            ('pack', REC_PACK, REC_PACK + 6, env['nxt_p'], env['pk'], REC_PACK_CONT),
            ('unpack', REC_UNPACK, REC_UNPACK + 8, env['nxt_u'], env['up'], REC_UNPACK_CONT)):
        rg.put_bufs(0, bytes(40), bytes(40))
        _, jl, _ = rg.pack(hooks_only=True) if kind == 'pack' else rg.unpack(REC_BUF, 1, hooks_only=True)
        want = walk(u32(img, lit), links, end)
        names = {v: k for k, v in syms.items()}
        show = lambda seq: " -> ".join(names.get(a, f"?{a:#x}") for a in seq[:-1]) + f" -> stock body {seq[-1]:#x}"
        chk(jl == want and len(want) == len(syms) + 1 and len(set(want)) == len(want),
            f"{kind}: {show(jl)}" + ("" if jl == want else f"  (the stage symbols say: {show(want)})"))
    rg.exits.clear()
    if rep.fails:
        chk(False, "the stage symbols do not describe this image (stale stages / another build?): stopping here")
        return rep

    # ---------------------------------------------------------------- 3 declared table
    say("[3] declared ownership table: one owner per bit")
    bits = {}
    for o in owners:
        for b, mk in o.masks.items():
            for k in range(8):
                if mk >> k & 1:
                    bits.setdefault((b, k), []).append(o.name)
    clash = {bk: ns for bk, ns in bits.items() if len(ns) > 1}
    chk(not clash, "no bit has two owners" + ("" if not clash else ": " + "; ".join(
        f"byte {b} bit {k}: {', '.join(ns)}" for (b, k), ns in sorted(clash.items()))))
    for b in range(8):
        say(f"       byte {b}: " + ", ".join(f"{mk:#04x} {o.name}" for o in sorted(owners, key=lambda x: -x.masks.get(b, 0))
                                          for mk in [o.masks.get(b, 0)] if mk))
    free = [(b, 0xff & ~sum(1 << k for k in range(8) if (b, k) in bits)) for b in range(8)]
    say("       free bits (kept from the old buffer): " + (', '.join(f"byte {b} {m:#04x}" for b, m in free if m) or 'none'))
    bad = []
    for o in owners:
        allv = {}
        for v in o.mvalues:
            for b, x in o.enc(v).items():
                allv[b] = allv.get(b, 0) | x
        if {b: x for b, x in allv.items() if x} != o.live():
            bad.append(f"{o.name}: encoder bits {fmt_masks(allv)} != declared {'none (fixed)' if o.fixed else fmt_masks(o.live())}"
                       + (f" (+ always 0: {fmt_masks(o.zero)})" if o.zero and not o.fixed else ""))
    chk(not bad, "every owner's encoding covers exactly its declared bits (a fixed owner's: none, its bits stay 0; "
        "MONO's byte 6 bit 0: owned, always 0)" + ("" if not bad else ": " + "; ".join(bad)))

    # ---------------------------------------------------------------- 4 measured ownership
    say("[4] measured ownership")
    rng = random.Random(0x5e77)
    # 4a: each pack hook ALONE (its continuation stubbed): the record bits it writes, from all-0 and all-1 old buffers
    hook_syms = sorted({o.pack_sym for o in hooks}, key=lambda s: env['pk'][s])
    bad = []
    for sym in hook_syms:
        mine = [o for o in hooks if o.pack_sym == sym]
        nxt = env['nxt_p'][env['pk'][sym]]
        conts = {nxt: 20 if nxt == REC_PACK_CONT else 0}
        w = [0] * 8
        for k in range(24):
            st = rand_state(rng, owners)
            for o in mine:
                st[o.name] = rng.choice(o.mvalues)
            for fill in (0x00, 0xff):
                rg.put_states(st); rg.put_bufs(k & 1, bytes([fill] * 40), bytes([fill] * 40))
                wr = rg.alone(env['pk'][sym], conts)
                r = rg.buf(k & 1)
                for b in range(8):
                    w[b] |= r[b] ^ fill
                if r[8:] != bytes([fill] * 32) or not inside_any(write_ranges(wr), [(REC_BUF, REC_BUF + 80),
                                                                                   (SP0 - 0x400, SP0)]):
                    bad.append(f"{sym}: writes outside its record bits")
        want = masks_union(mine)
        if w != want:
            bad.append(f"{sym}: writes {fmt_masks(dict(enumerate(w)))}, its owners declare {fmt_masks(dict(enumerate(want)))}")
    chk(not bad, f"each pack hook alone writes exactly its owners' bits ({', '.join(hook_syms)})"
        + ("" if not bad else ": " + "; ".join(sorted(set(bad))[:4])))
    # 4b: each unpack hook ALONE: it writes only its owners' states (and its own stack)
    bad = []
    for sym in sorted({o.unpack_sym for o in hooks}, key=lambda s: env['up'][s]):
        mine = [o for o in hooks if o.unpack_sym == sym]
        nxt = env['nxt_u'][env['up'][sym]]
        conts = {REC_UNPACK_CONT: 12, REC_UNPACK_SKIP: 12} if nxt is None else {nxt: 0}
        allow = [(SP0 - 0x400, SP0)] + [(a, a + n) for o in mine for a, n in o.addrs]
        for k in range(8):
            rg.put_bufs(0, bytes(rng.randrange(256) for _ in range(40)), bytes(40))
            for r5 in (1, 0):
                wr = rg.alone(env['up'][sym], conts, REC_BUF, r5)
                if not inside_any(write_ranges(wr), allow):
                    bad.append(f"{sym} (r5 = {r5}) writes {[hex(a) for a, e in write_ranges(wr) if not inside_any([(a, e)], allow)][:3]}")
    chk(not bad, "each unpack hook alone writes only its owners' states" + ("" if not bad else ": " + "; ".join(sorted(set(bad))[:4])))
    # 4c: the whole packer (hooks + stock body): flip one owner's state, the record bits that move = its declared bits
    meas = {}
    for o in owners:
        m = [0] * 8
        for base in range(6):
            st = rand_state(rng, owners)
            old = bytes(rng.randrange(256) for _ in range(40))
            ref = None
            vals = o.mvalues if len(o.mvalues) <= 9 else rng.sample(o.mvalues, 9)
            for v in vals:
                st[o.name] = v
                rg.put_states(st); rg.put_name(b'NAME'); rg.put_bufs(base & 1, old, old)
                rg.pack()
                r = rg.buf(base & 1)[:8]
                if ref is None:
                    ref = r
                for b in range(8):
                    m[b] |= r[b] ^ ref[b]
        meas[o.name] = {b: v for b, v in enumerate(m) if v}
    bad = []
    for name, mm in meas.items():
        o = by[name]
        if mm != o.live():
            bad.append(f"{name}: moves {fmt_masks(mm) or 'nothing'}, declared {'nothing (fixed)' if o.fixed else fmt_masks(o.live())}")
    chk(not bad, f"whole packer: flipping one owner moves exactly its declared bits, a fixed owner's none ({len(meas)} owners)"
        + ("" if not bad else ": " + "; ".join(bad)))

    # ---------------------------------------------------------------- 5 random round trip
    say(f"[5] random round trip, {seeds} seeds: states -> pack chain -> record -> unpack chain -> states")
    srg = Rig(stock, [o for o in owners if not o.hook], env)
    hook_mask = masks_union(owners, hooks=True)
    fails = {k: [] for k in ('rec', 'stockbits', 'flash', 'again', 'states', 'K', 'stockset', 'name', 'regs', 'wr_pack',
                             'wr_unpack', 'pms', 'decode')}
    allow_pack = [(REC_BUF, REC_BUF + 80), (REC_IDX, REC_IDX + 4), (SP0 - 0x400, SP0)]
    allow_unp = [(SP0 - 0x400, SP0), (NAME, NAME + 34), (SET, SET + 0x80), (SET + 0xa0, SET + 0xa4)] + \
                [(a, a + n) for o in hooks for a, n in o.addrs]
    inside = inside_any

    for seed in range(seeds):
        r = random.Random(seed)
        st = rand_state(r, owners)
        name = rand_name(r)
        idx = r.randrange(2)
        old = bytes(r.randrange(256) for _ in range(40))
        other = bytes(r.randrange(256) for _ in range(40))
        b0, b1 = (old, other) if idx == 0 else (other, old)
        # final: pack
        rg.put_states(st); rg.put_name(name); rg.put_bufs(idx, b0, b1)
        wr, _, regs_p = rg.pack()
        rec = rg.buf(idx)
        rep.recs.append(bytes(rec[:8]))
        sent = list(rg.sent)
        # the stock app, same input
        srg.put_states(st); srg.put_name(name); srg.put_bufs(idx, b0, b1)
        srg.pack()
        srec = srg.buf(idx)
        want = enc_record(owners, st, old)
        if list(rec[:8]) != want:
            fails['rec'].append(f"seed {seed}: record {rec[:8].hex()} want {bytes(want).hex()}")
        if any((rec[b] ^ srec[b]) & ~hook_mask[b] & 0xff for b in range(8)) or rec[8:40] != srec[8:40]:
            fails['stockbits'].append(f"seed {seed}: final {rec[:8].hex()} stock app {srec[:8].hex()} "
                                      f"(not hook bits {bytes(0xff & ~m for m in hook_mask).hex()})")
        hw = tuple(struct.unpack('<4H', rec[:8]))
        prev = b1 if idx == 0 else b0                   # the other buffer: what the packer compares with
        want_sent = ([('rec', hw)] if rec[:36] != prev[:36] else []) + \
                    ([('name', REC_BUF + 40 * idx + 8)] if rec[8:40] != prev[8:40] else [])
        if sent != want_sent:
            fails['flash'].append(f"seed {seed}: sent {sent} want {want_sent}")
        if rg.cpu.peek32(REC_IDX) != 1 - idx:
            fails['flash'].append(f"seed {seed}: REC_IDX not flipped")
        if not regs_p:
            fails['regs'].append(f"seed {seed}: pack r8..r15 {[hex(x) for x in rg.cpu.r[8:]]}")
        if not inside(write_ranges(wr), allow_pack):
            fails['wr_pack'].append(f"seed {seed}: pack writes {[hex(a) for a, e in write_ranges(wr) if not inside([(a, e)], allow_pack)][:4]}")
        # unchanged states: the boot loader FUN_08d69ab0 leaves both buffers equal (memcpy 36 bytes), so from equal
        # buffers the first pack may send, the second and third (one into each buffer) must not
        same = bytes(r.randrange(256) for _ in range(40))
        rg.put_states(st); rg.put_name(name); rg.put_bufs(r.randrange(2), same, same)
        rg.pack()
        for again in range(2):
            rg.pack()
            if rg.sent:
                fails['again'].append(f"seed {seed}: pack #{again + 2} sent {rg.sent}")
        # unpack a fresh copy (as the boot path FUN_08d69ab0 loads it) into scrambled states
        junk = rand_state(r, owners)
        rg.put_states(junk); rg.put_name(bytes(r.randrange(1, 256) for _ in range(34)))
        rg.put_bufs(r.randrange(2), rec, bytes(40))
        wr, _, regs_u = rg.unpack(REC_BUF, 1)
        got = rg.get_states()
        if not regs_u:
            fails['regs'].append(f"seed {seed}: unpack r8..r15 {[hex(x) for x in rg.cpu.r[8:]]}")
        if not inside(write_ranges(wr), allow_unp):
            fails['wr_unpack'].append(f"seed {seed}: unpack writes {[hex(a) for a, e in write_ranges(wr) if not inside([(a, e)], allow_unp)][:4]}")
        pms = env['PMS']
        if (rg.cpu.rb(pms + 1), rg.cpu.rb(pms + 4), rg.cpu.rb(pms + 5)) != (env['VALID'], 0, 0):
            fails['pms'].append(f"seed {seed}: PMS +1/+4/+5 not (valid, 0, 0)")
        for o in owners:
            g = got[o.name]
            exp = o.default if o.fixed else st[o.name]
            if o.name == 'VINYL BRAKE LENGTH':
                if g != (exp, KOF[exp]):
                    fails['K'].append(f"seed {seed}: brake code {exp}: got (code, K) {g} want {(exp, KOF[exp])}")
                continue
            if g != exp:
                fails['states'].append(f"seed {seed}: {o.name} {exp} -> {g}")
        if rg.get_name() != name + bytes(NAME_LEN - len(name)):
            fails['name'].append(f"seed {seed}: name {rg.get_name()!r} want {name!r}")
        # the stock app's unpacker on the same record: same stock settings
        srg.put_states(junk); srg.put_name(bytes(34)); rg_set = {o.name: got[o.name] for o in owners if not o.hook}
        srg.put_bufs(0, rec, bytes(40))
        srg.unpack(REC_BUF, 1)
        sg = srg.get_states()
        if sg != rg_set or srg.get_name() != rg.get_name():
            fails['stockset'].append(f"seed {seed}: stock app's unpack differs: "
                                     + ", ".join(f"{k} {sg[k]} vs {rg_set[k]}" for k in sg if sg[k] != rg_set[k])[:200])
        # any record (random bytes, as a corrupt or foreign record would be): each hook reads it as documented
        rr = bytes(r.randrange(256) for _ in range(8))
        rg.put_states(junk); rg.put_bufs(0, rr + bytes(32), bytes(40))
        rg.unpack(REC_BUF, 1)
        got = rg.get_states()
        for o in hooks:
            d = o.decode(rr)
            exp = (d, KOF[d]) if o.name == 'VINYL BRAKE LENGTH' else d
            if got[o.name] != exp:
                fails['decode'].append(f"seed {seed}: record {rr.hex()}: {o.name} {got[o.name]} want {exp}")
    labels = {'rec': "record bytes 0..7 = every owner's encoding, free bits = the old buffer's",
              'stockbits': "every bit no hook owns (and the name) = the stock app's packer on the same input",
              'flash': "the flash write gets the record's 4 halfwords; REC_IDX flips",
              'again': "a second and third pack with unchanged states send nothing",
              'regs': "r8..r14, pr and the stack kept (pack and unpack)",
              'wr_pack': "the pack writes only the record buffers, REC_IDX and its stack",
              'wr_unpack': "the unpack writes only the owners' states, the stock settings, the name and its stack",
              'pms': "unpack: PMS +1 = valid, +4 / +5 cleared",
              'states': "every hook state comes back (DEVSET_COLOR incl.; a fixed owner: its default)",
              'K': "VINYL BRAKE LENGTH: the code and the brake constant K at 0x08d3714c come back",
              'stockset': "the stock settings, +0xa0 and the name come back = the stock app's unpacker",
              'name': "the HISTORY name comes back",
              'decode': "random record bytes decode as documented (AUTO LOAD 3, colour code 3, MONO unused -> defaults)"}
    for k, lab in labels.items():
        chk(not fails[k], lab + ("" if not fails[k] else f": {len(fails[k])} seeds, e.g. " + "; ".join(fails[k][:2])))

    # ---------------------------------------------------------------- 6 exits
    say("[6] exits (hooks alone, stock body stubbed)")
    rg.exits.clear()
    for seed in range(20):
        r = random.Random(1000 + seed)
        rg.put_states(rand_state(r, owners)); rg.put_bufs(r.randrange(2), bytes(40), bytes(40))
        rg.pack(hooks_only=True)
        rg.put_bufs(0, bytes(r.randrange(256) for _ in range(40)), bytes(40))
        rg.unpack(REC_BUF, 1, hooks_only=True)
        rg.unpack(REC_BUF, 0, hooks_only=True)
    ex = {k: [e for e in rg.exits if e[0] == k] for k in ('pack', 'cont', 'skip')}
    chk(len(ex['pack']) == 20 and all(e[1] for e in ex['pack']),
        "REC_PACK_CONT: sp = entry - 20, the pushes = caller's r10..r14, r8 / r9 kept")
    chk(len(ex['cont']) == 20 and all(e[1] for e in ex['cont']),
        "REC_UNPACK_CONT (r5 = 1): sp = entry - 12, pushes = r13, r14, pr, r13 = the record, r8..r12 kept")
    chk(len(ex['skip']) == 20 and all(e[1] for e in ex['skip']),
        "REC_UNPACK_SKIP (r5 = 0): the same")
    PM = by['PHASE METER TYPE']
    rg.put_states({o.name: o.values[-1] for o in owners}); rg.cpu.wb(env['PMS'] + 1, 0x00)
    rg.put_bufs(0, bytes([0xff] * 40), bytes(40)); rg.pack(hooks_only=True)
    chk(rg.buf(0)[7] & 0x04 == 0 and rg.buf(0)[5] & 0x40 == 0, "an invalid PMS (+1 != valid) packs as TYPE 1 (T6-12: "
        "byte 7 bit 2 and byte 5 bit 6 clear)")
    if not env['PM_ST']:
        pm_no_stacked(rg, env, chk, say)

    # ---------------------------------------------------------------- 7 r5 = 0 and the defaults
    say("[7] r5 = 0 (settings reset FUN_08d6a128 re-reads the ROM default record): defaults")
    probs = []
    for seed in range(20):
        r = random.Random(2000 + seed)
        junk = rand_state(r, owners)
        rec = rom_rec if seed == 0 else bytes(r.randrange(256) for _ in range(8))
        rg.put_states(junk); rg.put_bufs(0, rec + bytes(32), bytes(40))
        rg.unpack(REC_BUF, 0)
        got = rg.get_states()
        for o in owners:
            g = got[o.name]
            if o.name == 'VINYL BRAKE LENGTH':
                g = g[0] if g[1] == KOF[g[0]] else ('K', g)
            if o.stock_off == 0:
                exp = junk[o.name]                                  # stock field +0x00: not applied
            elif o.default is None:
                exp = o.decode(rec) if o.hook else None             # stage 1: decodes the record (as the stock reader)
            else:
                exp = o.default
            if exp is not None and g != exp:
                probs.append(f"rec {rec.hex()}: {o.name} {g} want {exp}")
    chk(not probs, "every hook's default (stage 1 decodes the record like the stock reader), stock +0x00 kept"
        + ("" if not probs else ": " + "; ".join(probs[:3])))
    rg.put_states({o.name: o.values[-1] for o in owners}); rg.put_bufs(0, rom_rec + bytes(32), bytes(40))
    rg.unpack(REC_BUF, 1)
    got = rg.get_states()
    dflt = {o.name: (o.default if o.default is not None else o.decode(rom_rec)) for o in hooks}
    dflt['VINYL BRAKE LENGTH'] = (0, KOF[0])
    chk(all(got[n] == v for n, v in dflt.items()) and KOF[0] == env['K_STOCK'],
        "the ROM default record decodes to the same defaults (brake 1x = the stock K) "
        + ", ".join(f"{n.split()[0].lower()} {got[n]}" for n in dflt))
    init = {'HOT CUE COLOR': u32(img, env['ST']), 'HOT CUE AUTO LOAD': u32(img, env['AUTOLD']),
            'BEAT JUMP page': u32(img, env['VAR_RANGE']), 'QUANTIZE BEAT VALUE': u32(img, env['QV']),
            'PLAYHEAD POSITION': img[env['WS'] - B], 'VINYL BRAKE LENGTH': (u32(img, env['BV']), u32(img, K_LIT)),
            'MONO WAVEFORM COLOR': img[env['MC'] - B]}
    if env['GATE']:
        init['GATE CUE'] = u32(img, env['VAR_GATE'])
    if env['BPM2']:
        init['BPM TWO DECIMALS'] = u32(img, env['VAR_BP'])
    dflt2 = dict(dflt); dflt2['VINYL BRAKE LENGTH'] = (0, env['K_STOCK'])
    bad = {n: v for n, v in init.items() if v != dflt2[n]}
    chk(not bad, "power-on values in the image = the defaults" + ("" if not bad else f": {bad}"))
    section8(rep, img, stock, owners, env, seeds, loader)
    for x in rep.xpass:
        chk(False, f"XPASS ({x}): a --known defect is gone - drop its --known switch")
    return rep


# ---------------------------------------------------------------------------------------------- 8 the stock boot loader
def loader_rule(b6):
    """what the stock loader FUN_08c5be40 does with a record by its byte 6"""
    return 'wipe' if b6 & 1 else ('migrate' if (b6 >> 4) & 7 < 2 else 'kept')


def flash_boot(img, rec, prev=None, loader=True, before=None):
    """One power-on: a fake settings sector holding the ROM default record (an older write) and then rec, its signature
    at the end; the stock loader FUN_08c5be40 (loader=False: the record copied into the shadow as an accepting loader
    would); then, if before is given (a callable that puts the pre-boot states), the boot record load FUN_08d69ab0.
    Returns (cpu, shadow bytes, flash log)."""
    c = TCPU(bytearray(img))
    sig = img[SIG_AT - B:SIG_AT + 4 - B]
    for i in range(SECT_LEN):
        c.wb(SECT + i, 0xff)
    for i, b in enumerate((prev if prev is not None else b'') + rec):
        c.wb(SECT + i, b)
    for i, b in enumerate(sig):
        c.wb(SECT + SECT_LEN - 4 + i, b)
    log = []

    def erase(c):
        log.append('erase')
        for i in range(SECT_LEN):
            c.wb(SECT + i, 0xff)
        for i, b in enumerate(sig):
            c.wb(SECT + SECT_LEN - 4 + i, b)
        c.r[0] = 0

    def prog(c):
        off, v = c.r[4], c.r[5] & 0xffff
        log.append(f'prog +{off:#x} = {v:#06x}')
        c.wb(SECT + off, v & 0xff); c.wb(SECT + off + 1, v >> 8)
        c.r[0] = 1
    c.stubs.update({F_ERASE: erase, F_PROG: prog, F_LOCK: lambda c: None, F_UNLOCK: lambda c: None, F_REC2: lambda c: None})
    c.r[15] = SP0
    if loader:
        c.call(LOADER, (), max_steps=400000)
    else:
        for i in range(4):
            c.poke32(SHADOW + 4 + 4 * i, struct.unpack_from('<H', rec, 2 * i)[0])
    sh = struct.pack('<4H', *(c.peek32(SHADOW + 4 + 4 * i) & 0xffff for i in range(4)))
    if before is not None:
        before(c)
        c.r[15] = SP0
        c.call(BOOT, (), max_steps=400000)
    return c, sh, log


def section8(rep, img, stock, owners, env, seeds, loader=True):
    chk, say = rep.check, rep.say
    rep.sec = 8
    by = {o.name: o for o in owners}
    KOF = env['KOF']
    say("[8] boot loader (T6-0B): pack -> flash sector -> the STOCK settings-task loader FUN_08c5be40 -> FUN_08d69ab0 "
        "-> states" + ("" if loader else "  ** WITHOUT the loader (--no-loader / the test of the test) **"))
    for lo, hi, what in LOADER_RANGES:
        chk(img[lo - B:hi - B] == stock[lo - B:hi - B], f"{what} {lo:#x}..{hi:#x} = stock")
    chk(img[SIG_AT - B:SIG_AT + 4 - B] == b'FBOK', "the sector signature at 0x0807e0f8 = 'FBOK'")
    chk(not (env['WP_COPY'] and 'MONO WAVEFORM COLOR' in by),
        "PLAYHEAD PLAYER_COPY is off (byte 7 bit 3 is MONO WAVEFORM COLOR's 4th bit; build_mono.py refuses PLAYER_COPY = "
        "True)")
    rom_rec = b''.join(struct.pack('<H', u32(img, 0x0807e0ac + 4 * i) & 0xffff) for i in range(4))
    # the loader's rule, measured: all 256 byte-6 values on the ROM default record (not in the quiet mutation runs: the
    # loader code is stock, checked above, and the mutants change hooks / tables only)
    if loader and not rep.quiet:
        cls, bad = {'wipe': 0, 'migrate': 0, 'kept': 0}, []
        for b6 in range(256):
            rec = rom_rec[:6] + bytes([b6, 0x00])
            _, sh, log = flash_boot(img, rec, rom_rec)
            kind = 'wipe' if 'erase' in log else ('migrate' if log else 'kept')
            cls[kind] += 1
            if kind != loader_rule(b6) or (kind == 'kept' and sh != rec):
                bad.append(f"{b6:#04x}: {kind}, rule {loader_rule(b6)}")
        chk(not bad and cls == {'wipe': 128, 'migrate': 32, 'kept': 96},
            f"the loader on all 256 byte-6 values = the rule (bit 0 -> wipe, bits 4..6 in 0..1 -> migrate, else kept): "
            f"{cls}" + ("" if not bad else f" {bad[:3]}"))
    # the power cycles
    srg = Rig(stock, [o for o in owners if not o.hook], env)
    grid = []
    mono, brake, hc = (by.get(n) for n in ('MONO WAVEFORM COLOR', 'VINYL BRAKE LENGTH', 'HOT CUE COLOR'))
    for k in (mono.values if mono else [None]):
        for bk in brake.values:
            for h in hc.values:
                grid.append({n: v for n, v in (('MONO WAVEFORM COLOR', k), ('VINYL BRAKE LENGTH', bk), ('HOT CUE COLOR', h))
                             if v is not None})
    if env.get('BPM2'):                                   # BPM WITH TWO DECIMALS off and on across the grid
        for i, g in enumerate(grid):
            g['BPM TWO DECIMALS'] = (i >> 1) & 1
    grid += [{} for _ in range(max(20, seeds // 10))]     # (+ random states: 30 at the default 300 seeds; ~50 ms a cycle)
    fails = {k: [] for k in ('flash', 'shadow', 'states', 'stockset', 'rule')}
    lost = {}
    rg = Rig(img, owners, env)
    for i, force in enumerate(grid):
        r = random.Random(0x8b00 + i)
        st = rand_state(r, owners)
        st.update(force)
        name = rand_name(r)
        rg.put_states(st); rg.put_name(name); rg.put_bufs(0, rom_rec + bytes(32), rom_rec + bytes(32))
        rg.pack()
        rec = rg.buf(0)[:8]
        if rg.sent and rg.sent[0] != ('rec', tuple(struct.unpack('<4H', rec))):
            fails['flash'].append(f"#{i}: sent {rg.sent[0]} vs buffer {rec.hex()}")
        junk = rand_state(r, owners)
        c, sh, log = flash_boot(img, rec, rom_rec, loader,
                                before=lambda c: [o.put(c, junk[o.name]) for o in owners])
        got = {o.name: o.get(c) for o in owners}
        if log:
            fails['flash'].append(f"#{i} record {rec.hex()}: the loader {'ERASED the sector (ROM default record)' if 'erase' in log else 'rewrote it'} {log[:2]}")
        if sh != rec:
            fails['shadow'].append(f"#{i}: record {rec.hex()} -> shadow {sh.hex()}")
        bad = []
        for o in owners:
            exp = o.default if o.fixed else st[o.name]
            if o.name == 'VINYL BRAKE LENGTH':
                exp = (exp, KOF[exp])
            if got[o.name] != exp:
                bad.append(f"{o.name} {exp} -> {got[o.name]}")
                lost[o.name] = lost.get(o.name, 0) + 1
        if bad:
            fails['states'].append(f"#{i} record {rec.hex()}: " + ", ".join(bad[:4]))
        srg.put_states(junk); srg.put_name(bytes(34)); srg.put_bufs(0, sh + bytes(32), bytes(40))
        srg.unpack(REC_BUF, 1)
        sg = srg.get_states()
        if any(sg[o.name] != got[o.name] for o in owners if not o.hook):
            fails['stockset'].append(f"#{i}: " + ", ".join(f"{o.name} {sg[o.name]} vs {got[o.name]}" for o in owners
                                                         if not o.hook and sg[o.name] != got[o.name])[:160])
        if loader and loader_rule(rec[6]) != 'kept':
            fails['rule'].append(f"#{i}: record {rec.hex()} ({loader_rule(rec[6])})")
    for j, rec in enumerate(rep.recs if loader else []):     # (the loader's rule: not without the loader)
        if loader_rule(rec[6]) != 'kept':
            fails['rule'].append(f"[5] seed {j}: record {rec.hex()} ({loader_rule(rec[6])})")
    n = len(grid)
    nm = len(mono.values) if mono else 0
    labels = {'flash': f"{n} power cycles ({nm} MONO x {len(brake.values)} brake x {len(hc.values)} HOT CUE COLOR, the rest "
                       "random; + random states): the stock loader neither erases nor rewrites the sector",
              'shadow': "the loader's shadow = the packed record",
              'states': "every state comes back after the boot (MONO, VINYL BRAKE LENGTH + K, HOT CUE COLOR, QUANTIZE BEAT "
                        "VALUE, ... the stock settings; a fixed owner: its default)",
              'stockset': "the stock settings after the boot = the stock app's unpacker on the shadow",
              'rule': f"every packed record ([5]: {len(rep.recs)}, [8]: {n}) has byte 6 bit 0 = 0 and bits 4..6 >= 2 (the "
                      "loader keeps it)"}
    if not loader:
        del labels['rule']
    for k, lab in labels.items():
        chk(not fails[k], lab + ("" if not fails[k] else f": {len(fails[k])} cases, e.g. " + "; ".join(fails[k][:2])
                                  + (f"; lost: {lost}" if k == 'states' else "")))


# ---------------------------------------------------------------------------------------------- mutations
def find_hw(img, start, length, pattern):
    """Addresses of a halfword pattern (list) inside [start, start + length)."""
    out = []
    for a in range(start, start + length - 2 * len(pattern) + 2, 2):
        if [u16(img, a + 2 * i) for i in range(len(pattern))] == pattern:
            out.append(a)
    return out


def pm_no_stacked(rg, env, chk, say):
    """ TW_PM_STACKED=0: a STACKED record / MYSETTING of a STACKED build reads TYPE 1 here, the packer clears
    the STACKED bit, pm_get / pm_set never hold 2 (the whole chains: every hook of the record runs)"""
    say("[6b] TW_PM_STACKED=0: no STACKED (a STACKED build's record / MYSETTING.DAT reads TYPE 1)")
    c, s10, PMS, VALID = rg.cpu, env['S10'], env['PMS'], env['VALID']
    for b5, b7, want in ((0x40, 0x00, 0), (0x47, 0x30, 0), (0xff, 0xfb, 0), (0x40, 0x04, 1), (0x00, 0x04, 1), (0xbf, 0x00, 0)):
        rec = bytes([0x79, 0x01, 0x3f, 0x40, 0x95, b5, 0x22, b7]) + bytes(32)
        rg.put_bufs(0, rec, bytes(40)); c.wb(PMS, 0x77); c.wb(PMS + 1, 0)
        rg.unpack(REC_BUF, 1)
        chk((c.rb(PMS), c.rb(PMS + 1)) == (want, VALID),
            f"record byte 5 {b5:#04x} byte 7 {b7:#04x} -> PHASE METER {c.rb(PMS)} (valid {c.rb(PMS + 1):#x}), want "
            f"{'TYPE 2' if want else 'TYPE 1'} (byte 5 bit 6 = a STACKED build's: ignored)")
    for pms, old5, want7, what in ((0, 0x40, 0, 'TYPE 1'), (1, 0x40, 4, 'TYPE 2'), (2, 0xff, 0, 'a stray 2 = TYPE 1')):
        rg.put_states({o.name: o.values[0] for o in rg.owners}); c.wb(PMS, pms); c.wb(PMS + 1, VALID)
        old = bytearray(40); old[5] = old5
        rg.put_bufs(0, bytes(old), bytes(old)); rg.pack()
        nb = rg.buf(0)                         # (the pack writes the current buffer, REC_IDX = 0)
        chk(nb[5] & 0x40 == 0 and nb[7] & 4 == want7,
            f"pack PMS {pms} over an old byte 5 {old5:#04x}: byte 5 {nb[5]:#04x} byte 7 {nb[7]:#04x} - {what}, the STACKED bit "
            "cleared (an old STACKED record self-heals)")
    body = 0x0c600000
    for b25, want in ((0x82, 0), (0x81, 1), (0x80, 0), (0x83, 0), (0xff, 0), (0x00, None)):
        c.wb(body + 0x25, b25); c.wb(PMS, 0x55); c.wb(PMS + 1, 0)
        c.call(s10['pm_frombody'], (body,), max_steps=2000)
        got = (c.rb(PMS), c.rb(PMS + 1))
        chk(got == ((0x55, 0) if want is None else (want, VALID)),
            f"MYSETTING.DAT +0x25 {b25:#04x} (LOAD / LINK) -> PMS {got}, want "
            f"{'unchanged' if want is None else ('TYPE 2' if want else 'TYPE 1')}")
    for pms, valid, want in ((2, VALID, 0), (1, VALID, 1), (3, VALID, 0), (0xff, VALID, 0), (1, 0, 0)):
        c.wb(PMS, pms); c.wb(PMS + 1, valid)
        rv = c.call(s10['pm_get'], (), max_steps=1000)
        chk(rv == want, f"pm_get PMS {pms} valid {valid:#x}: {rv}, want {want} (never 2)")
    for r4, want in ((2, 0), (3, 0), (0xffffffff, 0), (1, 1), (0, 0)):
        rg.put_bufs(0, bytes(40), bytes(40)); c.wb(PMS, 0x55); c.wb(PMS + 1, 0)
        c.call(s10['pm_set'], (r4,), max_steps=200000)
        chk((c.rb(PMS), c.rb(PMS + 1)) == (want, VALID) and rg.buf(0)[5] & 0x40 == 0 and rg.buf(0)[7] & 4 == want << 2,
            f"pm_set r4 {r4:#x}: PMS {c.rb(PMS)}, record byte 5 {rg.buf(0)[5]:#04x} byte 7 {rg.buf(0)[7]:#04x} - want "
            f"{'TYPE 2' if want else 'TYPE 1'} (never 2)")


def mutations(img, env):
    """(name, patched copy): one hook's mask shifted by one bit each."""
    pk, up = env['pk'], env['up']
    specs = [
        ('pm_pack: clear mask 0xfb -> 0xfd (PHASE METER clears bit 1 = AUTO LOAD)', pk['pm_pack'], [[0xc9fb]], [[0xc9fd]]),
        ('wp_pack: bit 3 -> bit 4 (PLAYHEAD onto the brake bits)', pk['wp_pack'], [[0xc9f7], [0xe008]], [[0xc9ef], [0xe010]])
        if env['WP_COPY'] else
        # the old wp_pack (mov.b @(7,r2),r0 / and #0xf7,r0 / mov.b r0,@(7,r2))
        # back in place of the three nops - it clears MONO's e bit after mn_pack wrote it
        ('wp_pack: the old byte 7 bit 3 clear back (T6-0B: MONO\'s e lost - YELLOW / GREEN / AQUA / PURPLE come back as '
         'other colours)', pk['wp_pack'], [[0x321c, 0x0009, 0x0009, 0x0009]], [[0x321c, 0x8427, 0xc9f7, 0x8027]]),
        ('qb_unpack: >> 3 -> >> 2 (QV read one bit low)', up['qb_unpack'], [[0x4009, 0x4001]], [[0x4009, 0x0009]]),
        ('rg_pack: bit 7 -> bit 6 (BEAT JUMP page onto the brake bits)', pk['rg_pack'], [[0x4300, 0x4300, 0x4300, 0x4300, 0x4300, 0x4300, 0x4300], [0xc97f]],
         [[0x4300, 0x4300, 0x4300, 0x4300, 0x4300, 0x4300, 0x0009], [0xc9bf]]),
        ('wc_unpack: >> 6 -> >> 4 (colour read two bits low, onto QUANTIZE BEAT VALUE)', up['wc_unpack'],
         [[0x4009, 0x4009, 0x4009]], [[0x4009, 0x4009, 0x0009]]) if env['WC_COPY'] else
        ('wc_unpack: boot colour BLUE (1) -> RGB (3)', up['wc_unpack'], [[0xe001]], [[0xe003]]),
        # wc_pack clears no bit it does not own (bit 7 = GATE CUE's, bit 6 = PHASE METER STACKED, pm_pack's): the mutants
        # put each clear back
        ('wc_pack: keep mask 0xff -> 0x7f (the old clear back: it clears the GATE CUE bit 7)', pk['wc_pack'], [[0xc9ff]], [[0xc97f]])
        if env['GATE'] else
        ('wc_pack: keep mask 0xff -> 0xbf (it clears the PHASE METER STACKED bit 6)', pk['wc_pack'], [[0xc9ff]], [[0xc9bf]]),
    ] + ([
        ('pm_pack: STACKED bit 6 -> bit 7 (onto WAVEFORM COLOR\'s bit)', pk['pm_pack'], [[0xcb40]], [[0xcb80]]),
    ] if env['PM_ST'] else []) + [
        ('pm_pack: byte 5 clear mask 0xbf -> 0xff (a STACKED bit kept from the old buffer)', pk['pm_pack'], [[0xc9bf]], [[0xc9ff]]),
    ] + ([
        ('pm_unpack: STACKED read from bit 7', up['pm_unpack'], [[0xc840]], [[0xc880]]),
    ] if env['PM_ST'] else [
        # (TW_PM_STACKED=0) the reader's TYPE 2 test widened onto byte 7 bit 6 (a brake bit), and the packer
        # setting TYPE 2 for any valid type (a stray 2 -> TYPE 2)
        ('pm_unpack: tst #4 -> tst #0x44 (TYPE 2 read from a brake bit too)', up['pm_unpack'], [[0xc804]], [[0xc844]]),
        ('pm_pack: TYPE 2 test cmp/eq #1 -> bra (every valid type packs as TYPE 2)', pk['pm_pack'], [[0x8801, 0x8b01]],
         [[0x8801, 0x0009]]),
    ]) + [
        ('bk_pack: << 4 -> << 3 (brake onto the PLAYHEAD bit)', pk['bk_pack'], [[0x4308, 0x4308]], [[0x4308, 0x4300]]),
        ('w_pack: AUTO LOAD clear mask 0xfc -> 0xf9 (one bit up)', pk['w_pack'], [[0xc9fc]], [[0xc9f9]]),
        # MONO: its clear mask leaking into bit 7; its decode one bit off
        ('mn_pack: clear mask 0x8e -> 0x0e (MONO clears bit 7 = HOT CUE COLOR)', pk['mn_pack'], [[0xc98e]], [[0xc90e]]),
        ('mn_unpack: and #8 -> and #0 (byte 7 bit 3 dropped: YELLOW / GREEN / AQUA / PURPLE decode as e = 0)',
         up['mn_unpack'], [[0xc908]], [[0xc900]]),
    ] + ([] if env['WP_COPY'] else [('wp_unpack: boot playhead CENTER (1) -> LEFT (2)', up['wp_unpack'], [[0xe001]], [[0xe002]])])
    if env['BPM2']:                                     # BPM WITH TWO DECIMALS (bp19) and its neighbour QBV's old mask
        specs += [('bp_pack: clear mask 0xdf -> 0xff (an OFF never clears the stored ON)', pk['bp_pack'], [[0xc9df]], [[0xc9ff]]),
                  ('bp_pack: << 5 -> << 4 (the BPM bit onto QUANTIZE BEAT VALUE)', pk['bp_pack'],
                   [[0x4308, 0x4308, 0x4300]], [[0x4308, 0x4308, 0x0009]]),
                  ('bp_unpack: >> 5 -> >> 6 (BPM read from the WAVEFORM COLOR bit 6)', up['bp_unpack'],
                   [[0x4009, 0x4009, 0x4001]], [[0x4009, 0x4009, 0x4009]]),
                  ('qb_pack: the old clear mask 0xc7 back (QUANTIZE BEAT VALUE clears the BPM bit 5)', pk['qb_pack'],
                   [[0xc9e7]], [[0xc9c7]])]
    if env['GATE']:                                     # the GATE CUE hooks (s15i)
        specs += [('gt_pack: clear mask 0x7f -> 0xff (an OFF never clears the stored ON)', pk['gt_pack'], [[0xc97f]], [[0xc9ff]]),
                  ('gt_unpack: >> 7 -> >> 6 (GATE read from the STACKED bit 6)', up['gt_unpack'],
                   [[0x4009, 0x4001]], [[0x4009, 0x0009]])]
    out = []
    for name, at, pats, reps in specs:
        m = bytearray(img)
        for p, rpl in zip(pats, reps):
            hits = find_hw(img, at, 0x50, p)
            assert len(hits) == 1, f"mutation '{name}': pattern {[hex(x) for x in p]} found {len(hits)}x after {at:#x}"
            for i, w in enumerate(rpl):
                struct.pack_into('<H', m, hits[0] + 2 * i - B, w)
        out.append((name, bytes(m)))
    return out + mono_mutations(img, env)


def mono_mutations(img, env):
    """ MONO encodings the stock boot loader wipes / migrates, and table faults. The first one is
    an earlier MONO encoding the loader wipes / migrates - the test of section 8 runs it without the loader."""
    my = env['MONO']
    ENC, DEC, L = my['ENC'], my['DEC'], my['labels']
    enc = list(img[ENC - B:ENC + 16 - B])
    dec = list(img[DEC - B:DEC + 16 - B])
    assert enc == [(v << 4) | (e << 3) for v, e in (MONO_VE.get(k if 1 <= k <= MONO_MAX else 7) for k in range(16))], \
        "mono_mutations: the image's ENC table is not the MONO_VE model (run the checks first)"
    out = [('T6-0B back: the shipped 2026-11-30 encoding (x = K ^ 7 in byte 6 bits 0 / 4 / 5 / 6; old mn_pack / mn_unpack '
            'assembled in place, old tables)', shipped_mono(img, env))]

    def tab(at, vals):
        m = bytearray(img)
        m[at - B:at + 16 - B] = bytes(vals)
        return bytes(m)
    e2 = list(enc); e2[8] |= 0x01
    out.append(('ENC: PURPLE with byte 6 bit 0 set (0x58 -> 0x59: the loader wipes the record)', tab(ENC, e2)))
    e3 = list(enc); e3[5] = (1 << 4) | (enc[5] & 0x08)
    out.append(('ENC: GREEN with v = 1 (0x38 -> 0x18: the loader migrates the record, bytes 4..5 rewritten)', tab(ENC, e3)))
    out.append(('DEC: the decode table rotated by one', tab(DEC, dec[1:] + dec[:1])))
    # T6-17: DISCO (6, 1) = DEC index 6 | 8 = 14, VERIDIS QUO (7, 1) = 15
    assert dec[14] == 10 and dec[15] == 11 and enc[10] == 0x68 and enc[11] == 0x78, "mono_mutations: DISCO / VERIDIS QUO"
    d4 = list(dec); d4[14] = 7
    out.append(('DEC: entry 14 -> 7 (DISCO lost at boot: back as BLUE (DEFAULT))', tab(DEC, d4)))
    e4 = list(enc); e4[11] = 0x30
    out.append(('ENC: VERIDIS QUO packed as the reserved (3, 0) = 0x30 (back as BLUE (DEFAULT))', tab(ENC, e4)))
    return out


def shipped_mono(img, env):
    """The final with s15h's mn_pack / mn_unpack and ENC / DEC of the earlier encoding (assembled at the same entries,
    its own literal pools; the chain words unchanged)."""
    spec = importlib.util.spec_from_file_location('tw_sh4asm', TW_ASM)
    asm_m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(asm_m)
    my = env['MONO']
    L, ch = my['labels'], my['chain']
    pk_at, up_at, end = L['mn_pack'], L['mn_unpack'], my['code_end']
    pack_code = """mn_pack:
    mov.l S_idx,r1
    mov.l @r1,r1
    mov r1,r2
    shll2 r2
    add r1,r2
    shll2 r2
    shll r2
    mov.l S_buf,r1
    add r1,r2
    mov.l S_mc,r1
    mov.b @r1,r0
    and #15,r0
    mov.l S_enc,r1
    mov.b @(r0,r1),r3
    mov.b @(6,r2),r0
    and #142,r0
    or r3,r0
    mov.b r0,@(6,r2)
    mov.l S_pack_next,r0
    jmp @r0
    nop
"""
    n_pack = sum(1 for ln in pack_code.splitlines() if ln.startswith('    '))
    pad = (up_at - pk_at) // 2 - n_pack           # nops up to the (new) mn_unpack entry: both entries stay where they are
    assert pad >= 0, f"shipped_mono: the old mn_pack does not fit before mn_unpack ({pad})"
    src = pack_code + "    nop\n" * pad + f"""mn_unpack:
    mov #7,r3
    tst r5,r5
    bt mu_put
    mov.b @(6,r4),r0
    mov r0,r3
    shlr2 r0
    shlr r0
    and #14,r0
    mov r0,r2
    mov r3,r0
    and #1,r0
    or r2,r0
    mov.l S_dec,r1
    mov.b @(r0,r1),r3
mu_put:
    mov.l S_mc,r1
    mov.b r3,@r1
    mov.l S_unpack_next,r0
    jmp @r0
    nop
.align 4
S_idx:
    .long {REC_IDX:#x}
S_buf:
    .long {REC_BUF:#x}
S_mc:
    .long {my['MC']:#x}
S_enc:
    .long {my['ENC']:#x}
S_dec:
    .long {my['DEC']:#x}
S_pack_next:
    .long {ch['pack']:#x}
S_unpack_next:
    .long {ch['unpack']:#x}
"""
    m = bytearray(img)
    a = asm_m.Asm(pk_at)
    a.src(src)
    code = a.assemble()
    assert a.labels['mn_unpack'] == up_at and pk_at + len(code) <= end, \
        f"shipped_mono: mn_unpack at {a.labels['mn_unpack']:#x} (want {up_at:#x}), end {pk_at + len(code):#x} (limit {end:#x})"
    m[pk_at - B:pk_at + len(code) - B] = code
    m[my['ENC'] - B:my['ENC'] + 16 - B] = bytes(_old_mono_enc6(k) for k in range(16))
    m[my['DEC'] - B:my['DEC'] + 16 - B] = bytes(
        _old_mono_dec6((i & 1) | ((i >> 1) & 1) << 4 | ((i >> 2) & 1) << 5 | ((i >> 3) & 1) << 6) for i in range(16))
    return bytes(m)


# ---------------------------------------------------------------------------------------------- main
def main():
    o = parse_args(sys.argv[1:])
    img = open(o['app'], 'rb').read()
    sp = o['stock'] or default_stock()
    if not os.path.exists(sp):
        sys.exit(f"check_settings: stock app not found: {sp} (pass --stock)")
    stock = open(sp, 'rb').read()
    sy = load_syms(o['app'], o['syms'])
    owners, env = build_owners(sy)
    print(f"check_settings: {os.path.basename(o['app'])}, colour / playhead player copy "
          f"{'on' if env['WC_COPY'] else 'off'} / {'on' if env['WP_COPY'] else 'off'}, {len(owners)} owners "
          f"({sum(1 for x in owners if x.hook)} hook states + {sum(1 for x in owners if not x.hook)} stock fields)"
          + (f", --known {', '.join(sorted(o['known']))}" if o['known'] else ""))
    try:
        rep = run_checks(img, stock, owners, env, o['seeds'], o['known'], loader=o['loader'])
    except (EmuError, AssertionError, KeyError) as e:
        print(f"  FAIL interpreter / symbols: {type(e).__name__}: {e}")
        print("check_settings: FAILED")
        sys.exit(1)
    fails = rep.fails
    if o['mutations']:
        # a mutant counts as caught only by a check the unmutated image passes (same seeds): a failure the unmutated
        # image already has never counts
        ms = max(40, o['seeds'] // 5)
        print(f"[M] mutations: one hook's mask shifted by a bit, on copies ({ms} seeds) - each must fail a check the "
              "unmutated image passes")
        base = set(run_checks(img, stock, owners, env, ms, o['known'], quiet=True).failed)
        for name, m in mutations(img, env):
            try:
                mr = run_checks(m, stock, owners, env, ms, o['known'], quiet=True)
                new = [x for x in mr.failed if x not in base]
                in8 = [x for x in new if x in mr.failed8]
            except (EmuError, AssertionError) as e:
                new, in8 = [f"interpreter: {e}"], []
            fails += not new
            print(('  ok   ' if new else '  FAIL ') + f"{name}: "
                  + (f"{len(new)} checks fail ({len(in8)} in [8]), e.g. {(in8 or new)[-1].split(': ', 1)[-1][:120]}" if new
                     else "NOT caught"))
        # the test of section 8: on the earlier MONO encoding, section 8 must fail WITH the
        # stock loader and pass WITHOUT it - the loader is what the check depends on, not the encoding model
        _tb = [(n_, m_) for n_, m_ in mutations(img, env) if n_.startswith('T6-0B back')]   # (by name: T6-17 added
        assert len(_tb) == 1, [n_ for n_, m_ in _tb]                                        # mutants after it)
        name, m = _tb[0]
        with8 = run_checks(m, stock, owners, env, ms, o['known'], quiet=True, only8=True)
        no8 = run_checks(m, stock, owners, env, ms, o['known'], quiet=True, loader=False, only8=True)
        ok = with8.fails > 0 and no8.fails == 0
        fails += not ok
        print(('  ok   ' if ok else '  FAIL ') + "test of [8]: the shipped T6-0B encoding - with the stock loader "
              f"{with8.fails} of {with8.total} section-8 checks fail, without it {no8.fails} of {no8.total} (must be 0)"
              + ("" if not with8.failed else f"; e.g. {with8.failed[0][:150]}"))
    x = f", {rep.xfails} XFAIL (--known {', '.join(sorted(o['known']))})" if rep.xfails else ""
    n = rep.total - rep.xfails
    print(f"check_settings: {n - rep.fails}/{n} checks passed{x}" + ("" if not fails else f", {fails} FAILED"))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
