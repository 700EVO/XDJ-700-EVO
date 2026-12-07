/* alacdec.h - ALAC (Apple Lossless) for the XDJ-700 DSP engine, behind the engine's AAC decoder interface (the same
 * contract as flacdec.h; the decoder is the backspin-dj packet decoder, lld.h).
 *
 * The main CPU (the XDJ-1000MK2's engine) parses the .m4a and sends the 'alac' atom in its request and then the audio
 * packets as one byte stream, each behind a 7-byte header its MP4 sample reader writes (MK2 0x0939707c, the ADTS-like
 * sibling of its AAC header): FF F0, sample-rate index << 4 | channels, the length incl. the header (32-bit big
 * endian).  A packet is decoded once all of it is buffered.
 * Portable: no XDJ address in here (module.c supplies the engine state and the frame decode).
 */
#ifndef ALACDEC_H
#define ALACDEC_H
#include <stdint.h>
#include "lld.h"

#define ALD_MAX_OUT     1152u           /* samples per channel per decode call (engine buffer: 588 + 2048) */
#define ALD_MAX_FRAME   LLD_CAP         /* samples per packet accepted (iTunes / afconvert: 4096) */
#define ALD_MAX_PACKET  (40u * 1024u)   /* largest packet accepted (24-bit stereo, uncompressed: ~24.6 KB) */
#define ALD_FIFO_BYTES  (96u * 1024u)   /* compressed input FIFO */
#define ALD_RING        10u
#define ALD_COOKIE_MAX  40u             /* the 'alac' atom: 36..40 bytes (lossless_alac_parse_atom) */
#define ALD_HDR         7u              /* the main CPU's header in front of each packet */

typedef struct {
    int (*input_ended)(void *user);
    void (*frame)(void *user, struct lld_frame *f);
    void *user;
} ald_env;

typedef struct { uint64_t sample; uint64_t byte; uint32_t count; } ald_rec;
typedef struct ald ald;

/* the stream format, from the 'alac' atom (ald_parse_cookie: as the decoder will take it, 16 / 24 bit, 1..2 channels) */
typedef struct { uint32_t frame_length, bit_depth, channels, max_frame_bytes, sample_rate; } ald_format;
int ald_parse_cookie(const uint8_t *cookie, uint32_t len, ald_format *f);   /* 0 ok, -1 not one this decoder plays */

ald *ald_create(const ald_env *env);
int ald_open(ald *d, const uint8_t *cookie, uint32_t cookie_len, uint64_t start_sample);
int ald_info(ald *d, int32_t *info);
int ald_feed(ald *d, const uint8_t *p, uint32_t n);
int ald_decode(ald *d, float **out);
void ald_set_base(ald *d, uint64_t byte_pos);
const ald_rec *ald_find(const ald *d, uint64_t sample);
uint32_t ald_rate_hz(const ald *d);

typedef struct { uint32_t packets, errors, resyncs, outs, fed; } ald_stats;
const ald_stats *ald_get_stats(const ald *d);
#endif
