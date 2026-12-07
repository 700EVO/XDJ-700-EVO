"""The colour byte the renderer verifiers drive (LINK track settings).

Every colour renderer reads the deck track's colour through TRKCOLP (build_rgb.py: a pointer in the detail cave's header,
initialised to this player's own byte DEVSET_COLOR; build_link.py's load latch points it at TRKCOL for a track loaded
over LINK).  By default the verifiers write DEVSET_COLOR (own media: the pointer as built).  With RGB_VERIFY_TRK=1 (set
by make.sh for a second run) they point TRKCOLP at TRKCOL in their copy of the image first and write TRKCOL instead
(a LINK track), so the same scenarios prove the renderers follow the deck track's value, not the own byte.

mode_byte(img) -> the address to write the mode to (img: the verifier's bytearray of the app, patched in place)."""
import os, struct

B = 0x08000000
DEVSET_COLOR = 0x0a8be93a
TRKCOLP, TRKCOL = 0x080fc008, 0x080fc00c


def mode_byte(img):
    assert struct.unpack_from('<I', img, TRKCOLP - B)[0] == DEVSET_COLOR, "TRKCOLP not in the app (build_rgb.py older than 2026-11-13?)"
    if os.environ.get('RGB_VERIFY_TRK') == '1':
        struct.pack_into('<I', img, TRKCOLP - B, TRKCOL)
        print("  (RGB_VERIFY_TRK=1: TRKCOLP -> TRKCOL, the LINK track's colour, drives every scenario; DEVSET_COLOR stays 0)")
        return TRKCOL
    return DEVSET_COLOR
