/* flacdec.h - FLAC for the XDJ-700 DSP engine, behind the engine's AAC decoder interface (the decoder is the
 * backspin-dj frame decoder, lld.h).
 *
 * The engine decodes compressed streams through its AAC decoder's interface: "info" reports how many input bytes the
 * decoder still wants and the result of the last decode, "feed" hands it input bytes, "decode" produces one block of
 * float PCM into the engine's two channel buffers:
 *   info[4]  (+16) bytes wanted before the next decode can run (0 = decode now)
 *   info[5]  (+20) status of the last decode: 0 ok, 1 end of stream, 2 nothing yet (call again), else error
 *   info[8]  (+32) channels of the last decode
 *   info[10] (+40) samples per channel of the last decode
 * The engine's output buffer holds 588 + 2048 samples per channel: a decoded block (up to 4608 samples) is handed out
 * in pieces of at most FLD_MAX_OUT samples.
 *
 * Portable: no XDJ address in here.  The engine state and the frame decode come through fld_env (module.c on the DSP:
 * frame.c's borrow window; the host tests: lld_run on their own memory).
 */
#ifndef FLACDEC_H
#define FLACDEC_H
#include <stdint.h>
#include "lld.h"

#define FLD_MAX_OUT     1152u           /* samples per channel per decode call (engine buffer: 588 + 2048) */
#define FLD_MAX_BLOCK   LLD_CAP         /* largest FLAC block accepted (streamable subset: 4608) */
#define FLD_FIFO_BYTES  (96u * 1024u)   /* compressed input FIFO */
#define FLD_NEED_DEFAULT (24u * 1024u)  /* bytes wanted before a decode when the max frame size is unknown */
#define FLD_RING        10u             /* decode history (MK2: 10 records, used to answer seek lookups) */

/* request parameters (the SH4's FLAC request: MK2 layout, module.c) */
typedef struct {
    uint32_t bits, channels, max_block, rate_k, total_lo, data_len, min_frame, min_block, max_frame;
} fld_params;

typedef struct {
    int (*input_ended)(void *user);    /* the engine has no more input for this stream (its "ended" flag) */
    void (*frame)(void *user, struct lld_frame *f);   /* lld_run with the memory it needs */
    void *user;
} fld_env;

typedef struct { uint64_t sample; uint64_t byte; uint32_t count; } fld_rec;
typedef struct fld fld;

fld *fld_create(const fld_env *env);    /* the decoder object (one per DSP; reused across streams) */
/* a new stream starts (the engine's decoder "open" at every input reset): flush everything, take the parameters */
int fld_open(fld *d, const fld_params *p, uint64_t start_sample);
int fld_info(fld *d, int32_t *info);
int fld_feed(fld *d, const uint8_t *p, uint32_t n);
int fld_decode(fld *d, float **out);
void fld_set_base(fld *d, uint64_t byte_pos);   /* file position of the first byte fed after the open */
const fld_rec *fld_find(const fld *d, uint64_t sample);   /* seek lookup (MK2 c003d494): the block holding `sample` */
uint32_t fld_rate_hz(uint32_t rate_k);

typedef struct { uint32_t frames, errors, resyncs, outs, fed, synth_si, retries; } fld_stats;
const fld_stats *fld_get_stats(const fld *d);
#endif
