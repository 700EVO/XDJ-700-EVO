/* lld.h - one FLAC frame / ALAC packet through the backspin-dj lossless decoder (lib/), the core both the DSP module
 * (frame.c borrows the memory around it) and the host tests run.  The MK2-style pipeline (README.md).
 *
 * The 700 engine plays FLAC / ALAC the way the XDJ-1000MK2's does: the main CPU parses the file and feeds the compressed
 * stream into the DSP's input buffers, the DSP decodes inside its own stream pipeline (behind the engine's AAC decoder
 * interface: hooks.c, module.c).  flacdec.c / alacdec.c frame the stream; each frame / packet is decoded here, in one
 * call: the library's decode into two int32 planes, then the planes as float PCM (the engine's format) into the
 * caller's buffers.  A FLAC frame that does not decode is searched past here too (the next frame header), so every
 * library call runs inside frame.c's borrow window (the library's constants live in L2 only then).
 * No globals, no library calls but the decoder's. */
#ifndef LLD_H
#define LLD_H
#include <stdint.h>

#define LLD_CAP      4608u              /* samples per channel per frame (the library's MAX_BLOCK / ALAC frame cap) */
#define LLD_IN_MAX   0x10000u           /* input bytes per call (= LOSSLESS_*_MAX_FRAME/PACKET_BYTES, build_lldsp.py) */

#define LLD_FLAC     1u
#define LLD_ALAC     2u

/* status: the library's (FLAC: OK 0, NEED_DATA 1, INVALID_SYNC 2, CRC8 3, CRC16 4, UNSUPPORTED 5, CORRUPT 6,
 * BUDGET 7, BUFFER_TOO_SMALL 8; ALAC: OK 0, NEED_DATA 1, INVALID_HEADER 2, UNSUPPORTED 3, CORRUPT 4) or: */
#define LLD_E_CODEC  0x101u             /* codec not LLD_FLAC / LLD_ALAC */
#define LLD_E_LEN    0x102u             /* in_len 0 or > LLD_IN_MAX, or the hint 0 / > LLD_CAP */
#define LLD_E_CFG    0x103u             /* STREAMINFO / alac atom refused by the library */
#define LLD_E_SHAPE  0x104u             /* more samples than the hint, or channels / bits outside 1..2 / 4..24 */

struct lld_frame {
    /* in */
    uint32_t codec;         /* LLD_FLAC / LLD_ALAC */
    uint32_t in_len;        /* input bytes at `in` (8 more bytes after them must be readable) */
    uint32_t hint;          /* the planes' capacity: FLAC STREAMINFO max block size, ALAC frame length (<= LLD_CAP) */
    uint32_t cfg_len;       /* 34 (STREAMINFO body) / 36..40 (the 'alac' atom) */
    uint8_t cfg[40];
    const uint8_t *in;
    float *out0, *out1;     /* LLD_CAP floats each (out1 unused for mono) */
    /* out */
    uint32_t status;
    uint32_t consumed;      /* input bytes the frame took */
    uint32_t samples;       /* samples per channel written to out0 / out1 */
    uint32_t channels;      /* bits << 8 | channels of the decoded frame */
    uint32_t resync;        /* FLAC, a frame that did not decode: the offset (>= 1) of the next frame header candidate
                               in the input, or in_len - 16 (>= 1) when there is none (a header may start in the tail) */
    uint32_t pad;
    uint64_t first;         /* FLAC: the frame's first sample (its header); ALAC: 0 */
};

/* the memory a call borrows (frame.c: L2 / shared RAM; the host: its own) */
struct lld_mem {
    void *state;            /* >= 128 B, 8-aligned: the parsed config + frame info */
    int32_t *pl0, *pl1;     /* `hint` samples each */
    uint32_t *shb;          /* ALAC 24-bit shift buffer, LLD_CAP words */
};

void lld_run(struct lld_frame *f, const struct lld_mem *m);
#endif
