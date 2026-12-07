"""The MY SETTINGS data bytes the Tweaks stages carry for the player - one table.

Read by the stage builders and their verifiers:
  build_qbv.py        assembles its MF_tab from QBV_FIELDS: the MYSETTING.DAT SAVE tail, the LOAD / LINK appliers and the
                      DUPLICATION sender wrapper all walk that one table (mf_put / mf_get)
  build_phasemeter.py takes the PHASE METER offset from FIELD['PHASE METER'] (its own ms_save_tail / pm_frombody)
  verify_qbv.py, verify_phasemeter.py   the encode / decode model

A field is rekordbox's MY SETTINGS data byte `data`. It sits at
  MYSETTING body + MYSET0 + data   the 700's builder FUN_08d994a8 (SAVE, and the type-0x37 reply), its appliers
                                   FUN_08d995b6 (LOAD from the stick) and FUN_08da4de0 (DUPLICATION / rekordbox over LINK,
                                   body 0x0ba339ec); QUANTIZE BEAT VALUE = body + 0x18
  packet + DUP0 + data             the DUPLICATION packet the player sends (FUN_08da4aae, 76 bytes at 0x0ba33cc4);
                                   QUANTIZE BEAT VALUE = packet + 0x3c (the receiver's body = packet + 0x24)
The byte is 0x80 | code, code = codes[state] (bit 7: "this byte carries a value" - a stock 700 writes 0 there, an old
MYSETTING.DAT has 0 there). A state outside 0 .. len(codes) - 1 is written as state 0.
A byte is applied only when bit 7 is set and its code is in `codes` (state = the code's index); anything else leaves the
state as it is (`unknown` None). The MK2 clamps instead (its QV setter FUN_0943e684: > 3 -> 1 Beat, its AUTO LOAD setter
FUN_0943e6e6: > 2 -> rekordbox SETTING, HOT CUE COLOR stored as it comes); rekordbox, the NXS2 and the MK2 never write
other codes, so this only matters for a damaged file. PHASE METER keeps the phase meter stage's older rule (`unknown` 0:
any other code with bit 7 = TYPE 1).

MK2 references (XDJ-1000MK2 app, settings base 0x0c7a4850): builder 0x094f6630..0x094f6766, stick applier 0x094f6800..,
DUPLICATION sender 0x09503e66..0x09503fe8, its receiver FUN_095040b8 (0x0950444c..0x09504494, +0x25 at 0x095045ba).
"""
import os
from collections import namedtuple

MYSET0 = 8                       # MYSETTING body offset of data byte 0
DUP0 = 0x2c                      # DUPLICATION packet offset of data byte 0
DUP_PKT, DUP_LEN = 0x0ba33cc4, 76

_F = namedtuple('Field', 'name data state owner size codes dup unknown mk2')


class Field(_F):
    @property
    def myset(self):
        """the byte's offset in the MYSETTING body"""
        return MYSET0 + self.data

    @property
    def dupoff(self):
        """the byte's offset in the DUPLICATION packet"""
        return DUP0 + self.data

    def enc(self, v):
        """state -> the byte written"""
        return 0x80 | self.codes[v if 0 <= v < len(self.codes) else 0]

    def dec(self, b):
        """byte read -> the new state, or None (the state is left as it is)"""
        if not b & 0x80:
            return None
        c = b & 0x7f
        if c in self.codes:
            return self.codes.index(c)
        return self.unknown


# PHASE METER's third value STACKED is a build knob: TW_PM_STACKED (default 1 = STACKED built;
# 0 = TYPE 1 / TYPE 2 only). make.sh sets it (check_env MANAGED); the stage builders and verifiers read it from here
PM_STACKED = os.environ.get('TW_PM_STACKED', '1') != '0'
assert os.environ.get('TW_PM_STACKED', '1') in ('0', '1'), 'TW_PM_STACKED must be 0 or 1'
PM_CODES = (0, 1, 2) if PM_STACKED else (0, 1)

FIELDS = [
    # QV word: 0 = 1 Beat, 1 = 1/2, 2 = 1/4, 3 = 1/8 (the MK2's 0x0c7a48c8; rekordbox 0x80 = 1 Beat .. 0x83 = 1/8)
    Field('QUANTIZE BEAT VALUE', 16, 'QV', 'Tweaks build_qbv.py word QV', 4, (0, 1, 2, 3), True, None,
          'builder +0x18 0x094f66c0, applier 0x094f693e (FUN_0943e684), sender +0x3c 0x09503f0e, receiver 0x0950444c'),
    # AUTOLD word: 0 rekordbox SETTING / 1 ON / 2 OFF (stage 1's order: a stock record reads 0); the MK2 / rekordbox code
    # is 0 OFF / 1 ON / 2 rekordbox SETTING, i.e. code = 2 - state both ways (NXS2 capture: +0x3d = 0x82)
    Field('HOT CUE AUTO LOAD', 17, 'AUTOLD', 'Tweaks build_hotcue.py word AUTOLD (= ST + 0x30)', 4, (2, 1, 0), True, None,
          'builder +0x19 0x094f66ca, applier 0x094f695e (FUN_0943e6e6), sender +0x3d 0x09503f1e, receiver 0x09504466'),
    # ST word (+0): 0 OFF / 1 ON (the MK2's settings +0x80 = 0x0c7a48d0)
    Field('HOT CUE COLOR', 18, 'ST', 'Tweaks build_hotcue.py word ST', 4, (0, 1), True, None,
          'builder +0x1a 0x094f66d6, applier 0x094f698a, sender +0x3e 0x09503f2e, receiver 0x09504480'),
    # PMS byte (+0): 0 TYPE 1 / 1 TYPE 2, PMS + 1 = 0xa5 (valid). Not sent: the MK2's sender writes +0x49 = 0
    # + 2 STACKED (code 0x82; the MK2 reads it as its type var 2, flag bit 0 -> TYPE 1)
    # build knob TW_PM_STACKED=0 (Combined dspcpuflac, set by make.sh): no STACKED - codes (0, 1), a 0x82
    # byte reads TYPE 1 (`unknown` 0)
    Field('PHASE METER', 29, 'PMS', 'Tweaks build_phasemeter.py byte PMS (+1 = 0xa5 valid)', 1, PM_CODES, False, 0,
          'builder +0x25 0x094f6760, applier 0x094f6abc (FUN_09444d70), sender +0x49 = 0 0x09503fe0, receiver 0x095045ba'),
]
FIELD = {f.name: f for f in FIELDS}

# the fields build_qbv.py's MF_tab carries (MYSETTING SAVE / LOAD / LINK and the DUPLICATION packet); PHASE METER stays
# in the phase meter stage (its own MYSETTING hooks, chained behind build_qbv's)
QBV_FIELDS = ('QUANTIZE BEAT VALUE', 'HOT CUE AUTO LOAD', 'HOT CUE COLOR')
MF_ENT = 12                      # MF_tab entry: u32 state word; u8 data, u8 n codes, 0, 0; u8 codes[4]


def mf_tab_src(names, addr):
    """the assembler source of MF_tab for the fields `names`, state words from addr[f.state] (word states only)"""
    out = []
    for n in names:
        f = FIELD[n]
        assert f.size == 4 and len(f.codes) <= 4 and f.unknown is None and 0 <= f.data < 0x40, f
        cs = list(f.codes) + [0] * (4 - len(f.codes))
        out.append(f"    .long {addr[f.state]:#x}\n    .byte {f.data}, {len(f.codes)}, 0, 0\n"
                   f"    .byte {', '.join(str(c) for c in cs)}\n")
    return ''.join(out)


def mf_tab_bytes(names, addr):
    """the bytes mf_tab_src assembles to (for the verifiers)"""
    import struct
    out = b''
    for n in names:
        f = FIELD[n]
        cs = list(f.codes) + [0] * (4 - len(f.codes))
        out += struct.pack('<IBBBB4B', addr[f.state], f.data, len(f.codes), 0, 0, *cs)
    return out
