"""ctxmap.py: the 700 DJcont context (0x09d24340, 0xa9c bytes) as a mirror of the MK2 one, word by word.
The 700 deck reads the context directly (the status block 0x2bc..0x3ec, the OS object ids
at 0x0..0x1c, the slot records and array B) and writes the per-deck flags in the tail (0xa84..0xa9b), so:
  core -> deck   head 0x00..0x3c (same layout), the status block 0x100..0x44b (fieldmap_votes.json: the offsets the
                 paired 700 / MK2 functions use at the same places, >= 2 votes, >= 60 %), the slot records (700:
                 2 banks x 4 x 0x68 at +0x44c; MK2: 2 x 9 x 0x80 at +0x508, +0x00..+0x57 alike, REC_SHIFT) and array B
                 (700: 2 x 4 x 0x44 at +0x7b4; MK2: 2 x 9 x 0x50 at +0xe58; +0x00..0x33 alike, the MK2 inserts 12
                 bytes before the rest)
  both ways      the tail 0xa84..0xa9b (MK2 +0x14e8.., one shift, TAIL): written by the deck AND by the engine
                 (loop / beat bytes +0xa8d, +0xa90, +0xa92, +0xa95, +0xa96, +0xa84 ...), so transplant.py merges it
                 byte by byte against a shadow of the last synced bytes (the side that changed wins)
pairs() returns the core -> deck word pairs (MK2 offset, 700 offset), both 4-aligned, and [] (the tail is TAIL).
With own8 (every build chained on the 8 hot cues stage) every reader of the 4-slot slot records
and array B reads own8's 9-slot copies instead (all 93 stock code literals into them moved; o8_mirror fills the copies
on every mirror_sync), so the bank words (OLD4: 2 x 4 x 26 record + 2 x 4 x 17 array B = 344 of 475 words) are no
longer copied: own8.layout() clears OLD4 before transplant.py asks for the pairs.  The head and the status block stay.
The 4-slot area (OLD4_SPAN) then keeps whatever it held; MK2CORE_MIRROR_FILL=1 (own8.py, debug) fills it with 0xA5."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
SPECIAL = (0x20, 0x35c, 0x360, 0x3a8)
# slot records: +0x00..+0x57 alike; the MK2 inserts 6 words at +0x58 (+0x58 = the cue in ms), so the 700's +0x58..+0x67
# (0x2ee0, the cue position as a double, 0x7460) are the MK2's +0x70..+0x7f
REC_SHIFT = 0x18
# the 4-slot records (+0x44c, 2 x 4 x 0x68) and array B (+0x7b4, 2 x 4 x 0x44): mirrored only
# while OLD4 is set (no own8); OLD4_SPAN = the 700 context offsets they cover (with the a8 bank A words +0x78c..+0x7b3
# between them, which were never mirrored)
OLD4 = True
OLD4_RECS = (0x44c, 2 * 4 * 0x68)
OLD4_ARRB = (0x7b4, 2 * 4 * 0x44)
OLD4_SPAN = (0x44c, 0x9d4)


# status set B, ctx +0x3f0..+0x424 (mirrored only with MK2CORE_SHADOWFIX): the stock 700 writer FUN_08be9054
# (0x08beae82..0x08beaf18: +0x3f0 index, +0x3f4 the
# previous one, +0x3f8 / +0x3fc entry pointers, +0x400..+0x40c a 4-word grid entry copy, +0x410..+0x41c another, +0x420,
# +0x424; null branch -1, -1, 0, 0) against its MK2 twin FUN_0930fe08 (0x093121a8..0x09312254: +0x4a4, +0x4a8, +0x4ac /
# +0x4b0, 5-word entry copies +0x4b4.. and +0x4c8.. (the 5th word = the MK2 grid entry's microsecond word, dropped as in
# set A), +0x4dc, +0x4e0).  The twin readers agree (700 FUN_08cf99a4 / MK2 FUN_09443fdc: +0x3f8 / +0x4ac, +0x410.w /
# +0x4c8.w, +0x404 / +0x4b8).  No 700 code writes +0x3c8..+0x428, so a one-way mirror loses nothing.  Without the
# mirror the set stays unwritten: beat-in-bar 0 / beat index 0x1ff / LINK beat 0 while +0x3cc == 1 (every armed jump /
# seek / load).
SETB = {0x3f0: 0x4a4, 0x3f4: 0x4a8, 0x400: 0x4b4, 0x404: 0x4b8, 0x408: 0x4bc, 0x40c: 0x4c0,
        0x410: 0x4c8, 0x414: 0x4cc, 0x418: 0x4d0, 0x41c: 0x4d4, 0x420: 0x4dc, 0x424: 0x4e0}
# the two entry pointers: through grid_back (as 0x3e8 -> 0x35c / 0x3ec -> 0x360), in mirror_sync's ms_d2 (transplant.py)
SETB_GRID = ((0x4ac, 0x3f8), (0x4b0, 0x3fc))
# CTX430: the SlipBack track number Tr (stock 0x08bea366 +0x430 = +0x394 / MK2 0x09311182 +0x4ec = +0x428; stock
# 0x08bea4e0 / MK2 decompile line 833), read by the renew writers (0x08d9544a / 0x08d95e12 / 0x08d96594 / 0x08d97706
# `@(4,r4)`, r4 = 0x09d2476c) against their MK2 twins' live +0x4ec; the neighbours 0x428 / 0x42c / 0x434.. already go at
# the same +0xbc shift.  Without it Tr is always 0 (the list renew decides on Tr 0).
CTX430 = {0x430: 0x4ec}


def pairs(old4=None, shadowfix=False):
    """old4: mirror the 4-slot records / array B (default: OLD4); shadowfix: + SETB and CTX430 (MK2CORE_SHADOWFIX,
    transplant.py passes it explicitly; the default keeps the table without them)"""
    if old4 is None:
        old4 = OLD4
    votes = {int(k): v for k, v in json.load(open(os.path.join(HERE, 'fieldmap_votes.json'))).items()}
    to_deck = {}                       # old word offset -> mk2 word offset
    for o in range(0, 0x40, 4):
        to_deck[o] = o
    for o, (m, n, tot) in sorted(votes.items()):
        if 0x100 <= o < 0x44c and n >= 2 and n / tot >= 0.6 and (o & 3) == (m & 3):
            w = o & ~3
            if w in to_deck and to_deck[w] != (m & ~3):
                continue                # two fields in one word disagree: leave the word out
            to_deck[w] = m & ~3
    # status words the votes leave open, settled from the deck getters (0x08d2e1b4 / 0x09478d50: 0x38c..0x394 ->
    # 0x420..0x428, 0x3b8.. -> 0x460..) and the neighbours' shift (0x08cf99a4 / 0x09443fdc: 0x384 -> 0x418)
    to_deck.update({0x384: 0x418, 0x388: 0x41c, 0x38c: 0x420, 0x398: 0x42c, 0x3a4: 0x438, 0x3b0: 0x448})
    if shadowfix:
        for o, m in list(SETB.items()) + list(CTX430.items()):
            assert to_deck.get(o, m) == m, 'ctxmap: %#x already mapped to %#x' % (o, to_deck[o])
            to_deck[o] = m
    for bank in range(2 if old4 else 0):          # (none with own8, see OLD4)
        for s in range(4):
            o0 = 0x44c + (bank * 4 + s) * 0x68
            m0 = 0x508 + (bank * 9 + s) * 0x80
            for f in range(0, 0x68, 4):
                to_deck[o0 + f] = m0 + (f if f < 0x58 else f + REC_SHIFT)
            o0 = 0x7b4 + (bank * 4 + s) * 0x44
            m0 = 0xe58 + (bank * 9 + s) * 0x50
            for f in range(0, 0x44, 4):
                to_deck[o0 + f] = m0 + (f if f < 0x34 else f + 0xc)
    # words mirror_sync handles itself: +0x20 (a 700-layout shadow of the request descriptor), +0x35c / +0x360 (beat
    # entry pointers) and +0x3a8 (the beat grid) translated back from the MK2-layout grid copy (transplant.py)
    for o in SPECIAL:
        to_deck.pop(o, None)
    return sorted((m, o) for o, m in to_deck.items()), []


TAIL = (0xa84, 0x14e8, 24)                  # 700 offset, MK2 offset, bytes


if __name__ == '__main__':
    d, c = pairs()
    print(len(d), 'words core -> deck,', len(c), 'words deck -> core')
    hdr = [(m, o) for m, o in d if 0x100 <= o < 0x44c]
    print('status block words:', len(hdr))
    have = {o for m, o in d}
    for o in (0x2bc, 0x300, 0x304, 0x328, 0x32c, 0x330, 0x334, 0x340, 0x350, 0x358, 0x35c, 0x368, 0x374, 0x384,
              0x38c, 0x390, 0x394, 0x398, 0x3a0, 0x3a4, 0x3a8, 0x3ac, 0x3b0, 0x3b4, 0x3b8, 0x3bc, 0x3c0, 0x3c4,
              0x3c8, 0x3cc, 0x3e0, 0x3ec, 0x2e4):
        if (o & ~3) not in have:
            print('  deck-read word %#x NOT mirrored' % o)
    # with MK2CORE_SHADOWFIX: set B and +0x430 too (+0x3f8 / +0x3fc go through grid_back: SETB_GRID)
    d2, c2 = pairs(shadowfix=True)
    have2 = {o for m, o in d2} | {o for m, o in SETB_GRID}
    print(len(d2), 'words core -> deck with shadowfix')
    for o in (0x3f4, 0x3f8, 0x404, 0x410, 0x420, 0x430):
        if (o & ~3) not in have2:
            print('  deck-read word %#x NOT mirrored (shadowfix)' % o)
