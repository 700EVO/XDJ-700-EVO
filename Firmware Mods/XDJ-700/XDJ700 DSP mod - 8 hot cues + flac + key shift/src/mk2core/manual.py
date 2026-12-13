"""manual.py: hand-checked transplant decisions (each with the reason / evidence).  TODO marks a stand-in that keeps the
build running and still needs the real counterpart."""

# MK2 function -> (700 function or a stub name, reason).  Stubs (transplant.py):
#   'stub_fail'  returns -1          'stub_ret0'  returns 0          'stub_nop'  returns
#   'single'     the MK2 function is copied whole (transplant.SINGLE), its far literal pool rebuilt next to it
import fw as _fw
FLAC = 'FLAC/ALAC helper, not copied (the 700 DSP has no FLAC / ALAC decoder; FLAC is decoded on the main CPU, src/cpudec)'
FLAC_STUBS = {e: ('stub_fail', FLAC) for e in (0x0938de84, 0x0938dff6, 0x0938e0f0, 0x0938e144, 0x0938e23c, 0x0938e27c,
                                                0x0938e310, 0x095a52cc)}
# With MK2CORE_FLAC=1 (the 8 Hot Cue Preload + FLAC variant only) the helpers and what they need are copied
# (fw.FLAC_COPY); the copied MK2 allocator's sbrk is transplant.py's flac_sbrk on the MP4 area's OS pool block
FLAC_SBRK = {0x094b13c6: ('flac_sbrk', 'MK2 sbrk (heap 0x0d5f4cf0.. in MK2 RAM): the heap part of the MP4 area\'s OS pool '
                                       'block (transplant.py FLAC_HEAP)')}
UNREACHED = 'called only by a copied neighbour the FLAC entries never reach (it shares a span for a literal pool)'
FLAC_SBRK.update({e: ('stub_fail', UNREACHED) for e in (0x0938d7c0, 0x0943735e, 0x094373b4, 0x09439f6e, 0x0943a094,
                                                        0x0943a0ae, 0x0943a3fc, 0x0943a57c)})
MANUAL_EXT = {
    **(FLAC_SBRK if _fw.FLAC else FLAC_STUBS),
    0x09441e28: (0x08cf7a1a, 'player model name by deck+4 type: same function (MK2 knows 10 types by a table, 700 8 by '
                             'compares)'),
    # MK2 0x09443eee writes r4 to [0x0c7a30fc] + 0x1840 = 0x0c7a493c, the list
    # position: the twin of the 700's FUN_08cf98e8 ([0x0a8bcdfc] + 0x1818 = 0x0a8be614), the same 6 instructions. Its one
    # copied caller (the load handler, 0x0934494a, right after its ctx+0x428 store) is the twin of the 700's 0x08c189e8
    # (after its ctx+0x394 store). Not a stub: CONTINUE auto-advance needs the position set at the same point as the 700
    # does (the status publish FUN_08cf9e88 writes the same value a little later).
    0x09443eee: (0x08cf98e8, 'list position setter (0x0c7a493c = 0x0a8be614): same code, the 700 load handler calls it '
                             'at the same point (0x08c189e8)'),
    # MK2 0x09443f06 writes r4 (the list's track count) to [0x0c7a30fc] + 0x185c:
    # the twin of the 700's FUN_08cf9900 ([0x0a8bcdfc] + 0x1834 = 0x0a8be630), same 6 instructions, the 0x28 shift of the
    # position setter above. Its copied callers (the load handler 0x093449a0 / 0x093449f0, after the ctx+0x470 store) are
    # the twins of the 700's 0x08c18a0e / 0x08c18a68 (after its ctx+0x3c8 store).
    0x09443f06: (0x08cf9900, 'list track count setter (0x0c7a4958 = 0x0a8be630): same code, the 700 load handler calls it '
                             'at the same point (0x08c18a0e / 0x08c18a68)'),
    0x094466d8: ('single', 'pure ms -> min/sec/frame split; no 700 twin, copied whole'),
    0x0944675e: ('stub_nop', 'only the DbComm task (MK2-only) calls it'),
    0x09498ea6: (0x08d4d174, 'tail call to 0x0948757a = 700 0x08d3ba02 (same position in the twin deck callers '
                             '0x0948f9f8 / 0x08d41db8)'),
    0x09498ef8: (0x08d4d23e, 'two outputs from the per-track cue range block (MK2 0x0d5adf60 stride 0x6c +0x54/+0x58, '
                             '700 0x0b6c3d58 stride 0x2c +0x14/+0x18)'),
    0x0949940a: ('stub_ret0', 'TODO MK2-only deck glue reading MK2 DJcont records (700 inlines it in 0x08c0818e); 0 = '
                              'the check passes'),
    0x094997c4: (0x08d4d760, 'same role (call position in 0x09332b70 / 0x08c0818e), shape 0.72'),
    0x094e5d92: (0x08d8bd9e, 'sends message 0x220c, identical code'),
    0x094e6140: (0x08d8c130, 'sends message 0x2211, identical code'),
}

D9 = -0x1eeaa60     # MK2 deck hot cue state 0x0d5ae910.. -> 700 0x0b6c3eb0.. (one shift, checked in 0x09332b70 /
                    # 0x08c0818e pools: 0x914->eb4, 0x918->eb8, 0x934->ed4, 0x938->ed8, 0x964->f04)
# MK2 RAM -> (700 RAM, reason)
MANUAL_GLOB = {
    0x0c7a30fc: (0x0a8bcdfc, 'deck / link context (10 position votes)'),
    # The deck's own list record {flag, position}, {flag, count}, ... (6 x 8 bytes), not 0x0a8be3a0 (the 'any flag set'
    # scan alone gives that one: it reads every record on both machines and so cannot tell them apart).  The
    # MK2 deck writer 0x094f4976..0x094f49a8 calls 0x09443eee and writes [0x0c7a46ec] = {1, pos},
    # +8 = {1, count}; the 700's 0x08d97200..0x08d97230 calls 0x08cf98e8 and writes 0x0a8be3a0 + 0x60 = {1, pos}, +0x68 =
    # {1, count} after clearing every flag of 0x0a8be3a0..+0x88. The load handlers agree: MK2 0x0934454a reads +0/+4 ->
    # ctx+0x78 where the 700's 0x08c186b0 reads 0x0a8be3a0 + 0x60/+0x64 -> ctx+0x78, MK2 +0/+4 -> ctx+0x428 + setter
    # (0x09344928) = 700 +0x60/+0x64 -> ctx+0x394 + setter (0x08c18968), +8/+12 -> ctx+0x470 = +0x68/+0x6c -> ctx+0x3c8.
    # Without this the handler takes record 0 (the deck clears its flags at a load): position / count stale, CONTINUE asks
    # for the wrong next track or stops. The 24-byte player slots before it: MK2 9 at 0x0c7a4614 (PRIVATE_EXTRA), the
    # 700 4 at 0x0a8be3a0 (its handler loop 0x08c1887a, 4 x 24); the scan's slot walk -> the 700's (transplant LIST_SCAN).
    0x0c7a46ec: (0x0a8be400, 'the deck\'s own list record (pos / count): MK2 deck writer 0x094f4976 = 700 0x08d97200 '
                             '(0x0a8be3a0 + 0x60), handler reads 0x0934454a / 0x09344928 = 0x08c186b0 / 0x08c18968'),
    0x0d1fa804: (0x0b3104d4, 'same call sequence in 0x0930fe08 / 0x08be9054 (0x947eb50 = 0x8d336e0 on it, then cleared)'),
    0x0d3d67a4: (0x0b4ec474, 'beat grid structure: the deck init 0x0947f660 = 0x08d341f0 inits 0x0d3d67a4 / 0x0d204e68 = '
                             '0x0b4ec474 / 0x0b31ab38 with 0x09480d94 = 0x08d35924'),
    0x0d5ae914: (0x0d5ae914 + D9, 'deck hot cue state, one shift'),
    0x0d5ae918: (0x0d5ae918 + D9, 'deck hot cue state, one shift'),
    0x0d5ae934: (0x0d5ae934 + D9, 'deck hot cue state, one shift'),
    0x0d5ae960: (0x0d5ae960 + D9, 'deck hot cue state, one shift'),
    0x0fffffff: (0x0fffffff, 'a constant (mask)'),
    # The list context the MidManager state-2 case (MK2 0x093321f4, the next track of
    # the list) writes: the 700 twin case 0x08c078c0 writes 0x0a8be60c.. (verify_transplant: the same writes on the
    # interpreter); the deck reads the position at phase 10. One shift 0x1ee6328, as 0x0c7a4978 -> 0x0a8be650 (votes).
    0x0c7a4934: (0x0a8be60c, 'list context key (= the 700 case 0x08c07902): one shift 0x1ee6328, as 0x0c7a4978 -> '
                             '0x0a8be650'),
    0x0c7a493c: (0x0a8be614, 'list context position (= the 700 case 0x08c078fe; deck FUN_08cf98f4 reads it at phase 10)'),
    # The TxDsp servicer's active memory loop request: MK2 0x0da643a4 = an 8-byte pair the load handler writes next to
    # the request (MK2 0x094d8884 after its 100-byte entry copy, the 700's 0x08d8dc90 at 0x08d8e368 after its 0x38-byte
    # one; the same values on both for the same loop), then the state word 0x0da643ac, then the entry 0x0da643b0.  The
    # servicer's pool has one more function word than the 700 twin's (0x09313448), so the position vote gives the state
    # word's address; the twin's pool 0x08bec098.. reads bcbc, fn, bcc0, bcb4, fn.  With the state word the servicer
    # sent the DSP a wrong pair and the active loop never engaged.
    0x0da643a4: (0x0ba2bcb4, 'active loop request pair: the 700 servicer twin\'s pool word 0x08bec0a4 (one shift '
                             '0x20386f0, as 0x0da643ac / 0x0da643b0 -> 0x0ba2bcbc / 0x0ba2bcc0)'),
}

# statics of the copied audio-library code, used by nothing else the 700 keeps: the copied code gets its own zeroed copy
# (MK2 RAM snapshot at the DJcont init: all zero).  [lo, hi) in MK2 RAM; the new RAM block holds them after the
# DJcont's own .bss.
PRIVATE_GLOB = [(0x0c36ac00, 0x0c36c000), (0x0c3db600, 0x0c3e3a00)]
# more MK2 RAM the copied code gets a private zeroed copy of
PRIVATE_EXTRA = [
    (0x0c7a4614, 0x0c7a46ec),            # the MK2's 9 player slots (24 bytes, 3 x {flag, value}) before 0x0c7a46ec,
                                         # read by the load handler 0x093441d8 (its slot loop + the slot words); the
                                         # 700 has 4 at 0x0a8be3a0 (not mapped: slots 4..8 would land on the deck record
                                         # and beyond). With MK2CORE_SLOT9 this copy is the live
                                         # 9-slot renew table T9 (the copied walk, the handler and LEAD2 read it; the
                                         # writers fill it through slot9.py's staging copy); MK2CORE_SLOT9=0: the 'any
                                         # flag' scan 0x09312f76 reads the 700's 4 (transplant LIST_SCAN)
    (0x0c7a4934, 0x0c7a4940),            # unused (remapped by MANUAL_GLOB 0x0c7a4934 / 0x0c7a493c, tested
                                         # first by mapping.py); kept so the RAM layout stays (grid cache, p8, own8, CO)
    (0x0d5ae824, 0x0d5ae828),            # the deck's hot cue notification bytes (byte A / B, outside the shifted
                                         # block): unused with MK2CORE_SLOT9 (the two writers' pools go
                                         # to the deck's own 0x0b6c3d48 / 49, transplant.py A3_WORDS); kept so the RAM
                                         # layout stays
    (0x0b22689c, 0x0b2268a0),            # only unreachable (FLAC) code uses it
    (0x0d866ba2, 0x0d866ba4),            # only unreachable code uses it
]


# MK2CORE_FLAC=1: the MK2 media module's statics (its ring buffer state, the default
# object it compares pointers with; the 700 has no such module) and the statics of an unreached neighbour (0x0942a146).
# transplant.py puts them at the END of the RAM block (after ptn5), so no RAM symbol of the other builds moves.
PRIVATE_FLAC = [(0x0d739030, 0x0d739060), (0x0ed962c0, 0x0ed96300), (0x0cfcb8f0, 0x0cfcbd40)] if _fw.FLAC else []


def PRIVATE_GLOB_RANGES_LOOKUP():
    class _R:
        def __contains__(self, a):
            return any(lo <= a < hi for lo, hi in PRIVATE_GLOB + PRIVATE_EXTRA + PRIVATE_FLAC)
    return _R()
