/* flacdec.c - see flacdec.h.  The backspin-dj frame decoder (lld.h) behind the 700 engine's AAC decoder contract.
 *
 * Input: the engine feeds what "info" asks for; the main CPU (the XDJ-1000MK2's FLAC parser) sends exactly the byte
 * range a stream needs - from the file start, or from a frame (a seek point) - and a pre-read ends where it ends,
 * often inside a frame.  As on the MK2 (its DSP decodes once it holds the stream's maximum frame size), a decode is
 * attempted once the bytes after the last complete frame reach `need` (STREAMINFO's max frame size, FLD_NEED_DEFAULT
 * when unknown) or the input has ended; the frame decoder needs a whole frame in one piece, and gets it then.
 * Metadata: a stream from the file start begins with "fLaC" and the metadata blocks; they never enter the FIFO (cover
 * art can be far larger than it) - the skipper keeps the STREAMINFO body and drops the rest as it arrives.  A stream
 * that starts at a frame gets its STREAMINFO from the request (as the MK2's DSP, which has it from the SH4's request).
 * A frame that does not decode (damage, a stream that starts inside a frame): the frame decoder names the next frame
 * header candidate and the FIFO moves on to it.  A cut-off last frame (the input has ended) ends the stream.
 * Positions: fifo[0] is audio byte `pos0` of the stream (bytes after the metadata); the file position of audio byte x
 * is base + meta + x (base: the engine's position of the first byte fed, meta: the metadata bytes skipped).
 */
#include "flacdec.h"
#include "lldstr.h"

#define FLD_STEP   4096u               /* more bytes wanted after a frame ran past the input */
#define FLD_MARGIN 256u                /* first try: need + this (a frame of exactly the max frame size, its footer) */
#define FLD_TRIES  8u                  /* frames tried (incl. damaged ones) per decode call */

enum { MS_OFF, MS_HDR, MS_SI, MS_SKIP };

struct fld {
    fld_env env;
    fld_params p;
    struct lld_frame fr;               /* cfg = the STREAMINFO body (34 bytes) */
    uint32_t rd, wr;                   /* FIFO [rd, wr): rd = after the last complete frame */
    uint64_t pos0;
    uint32_t need, thresh;
    int first_feed;
    int ms;                            /* metadata skipper state */
    uint32_t ms_left, ms_last, ms_hn, si_got;
    uint8_t ms_h[4];
    uint64_t base, meta;
    uint64_t next_sample;
    uint32_t pend_n, pend_off, pend_ch;
    int32_t status, last_ch, last_n;
    fld_rec ring[FLD_RING];
    uint32_t ring_i, ring_n;
    fld_stats st;
    float pend[2][FLD_MAX_BLOCK];
    uint8_t fifo[FLD_FIFO_BYTES + 16u];
};

static struct fld fld_one;              /* (one decoder: static, ~170 KB) */

uint32_t fld_rate_hz(uint32_t k)
{
    switch (k) {
    case 8: return 8000; case 11: return 11025; case 12: return 12000; case 16: return 16000; case 22: return 22050;
    case 24: return 24000; case 32: return 32000; case 44: return 44100; case 48: return 48000; case 88: return 88200;
    case 96: return 96000; case 176: return 176400; case 192: return 192000;
    default: return 0;
    }
}

fld *fld_create(const fld_env *env)
{
    fld *d = &fld_one;
    memset(d, 0, sizeof(*d));
    d->env = *env;
    d->status = 2;
    d->last_ch = 2;
    return d;
}

static uint32_t be24(const uint8_t *p) { return (uint32_t)p[0] << 16 | (uint32_t)p[1] << 8 | p[2]; }

/* bytes wanted before a decode: the STREAMINFO's max frame size */
static void set_need(fld *d)
{
    uint32_t mf = be24(d->fr.cfg + 7);
    d->need = (mf >= 16u && mf <= FLD_FIFO_BYTES / 2u) ? mf : FLD_NEED_DEFAULT;
    d->thresh = d->need;
}

/* a STREAMINFO body from the request, for a stream that starts at a frame */
static void synth_si(fld *d)
{
    const fld_params *p = &d->p;
    uint8_t *o = d->fr.cfg;
    uint32_t rate = fld_rate_hz(p->rate_k), minb = p->min_block, maxb = p->max_block, ch = p->channels ? p->channels : 1;
    uint32_t bits = p->bits ? p->bits : 16;
    if (minb < 16u || minb > maxb)
        minb = maxb;
    memset(o, 0, 34);
    o[0] = (uint8_t)(minb >> 8); o[1] = (uint8_t)minb;
    o[2] = (uint8_t)(maxb >> 8); o[3] = (uint8_t)maxb;
    o[4] = (uint8_t)(p->min_frame >> 16); o[5] = (uint8_t)(p->min_frame >> 8); o[6] = (uint8_t)p->min_frame;
    o[7] = (uint8_t)(p->max_frame >> 16); o[8] = (uint8_t)(p->max_frame >> 8); o[9] = (uint8_t)p->max_frame;
    /* sample rate (20) | channels-1 (3) | bits-1 (5) | total samples (36): unknown | MD5 unset */
    o[10] = (uint8_t)(rate >> 12);
    o[11] = (uint8_t)(rate >> 4);
    o[12] = (uint8_t)(((rate & 15u) << 4) | (((ch - 1u) & 7u) << 1) | (((bits - 1u) >> 4) & 1u));
    o[13] = (uint8_t)(((bits - 1u) & 15u) << 4);
    d->st.synth_si++;
}

int fld_open(fld *d, const fld_params *p, uint64_t start_sample)
{
    d->p = *p;
    d->rd = d->wr = 0;
    d->pos0 = 0;
    d->first_feed = 1;
    d->ms = MS_OFF;
    d->si_got = 0;
    d->base = d->meta = 0;
    d->next_sample = start_sample;
    d->pend_n = d->pend_off = 0;
    d->status = 2;
    d->last_n = 0;
    d->last_ch = (p->channels == 1) ? 1 : 2;
    d->fr.codec = LLD_FLAC;
    d->fr.cfg_len = 34;
    synth_si(d);                       /* (replaced by the file's own when the stream starts at "fLaC") */
    d->st.synth_si--;
    d->fr.hint = (p->max_block >= 16u && p->max_block <= FLD_MAX_BLOCK) ? p->max_block : FLD_MAX_BLOCK;
    set_need(d);
    /* (the decode history is kept: the MK2 clears it only when it creates the decoder) */
    return 0;
}

void fld_set_base(fld *d, uint64_t byte_pos)
{
    d->base = byte_pos;
}

static int fifo_put(fld *d, const uint8_t *p, uint32_t n)
{
    if (d->wr + n > FLD_FIFO_BYTES && d->rd) {        /* drop what has been decoded */
        memmove(d->fifo, d->fifo + d->rd, d->wr - d->rd);
        d->wr -= d->rd;
        d->pos0 += d->rd;
        d->rd = 0;
    }
    if (d->wr + n > FLD_FIFO_BYTES)
        return -1;
    memcpy(d->fifo + d->wr, p, n);
    d->wr += n;
    return 0;
}

/* the file's metadata, as it arrives (after "fLaC"): the STREAMINFO body is kept, every block is dropped.
 * Returns the bytes used (all of them, or up to the end of the metadata). */
static uint32_t meta_skip(fld *d, const uint8_t *p, uint32_t n)
{
    uint32_t used = 0, k;
    while (used < n && d->ms != MS_OFF) {
        if (d->ms == MS_HDR) {
            d->ms_h[d->ms_hn++] = p[used++];
            if (d->ms_hn < 4)
                continue;
            d->ms_hn = 0;
            d->ms_last = d->ms_h[0] & 0x80u;
            d->ms_left = be24(d->ms_h + 1);
            d->ms = ((d->ms_h[0] & 0x7fu) == 0 && d->ms_left == 34u && !d->si_got) ? MS_SI : MS_SKIP;
        } else {
            k = n - used < d->ms_left ? n - used : d->ms_left;
            if (d->ms == MS_SI)
                memcpy(d->fr.cfg + (34u - d->ms_left), p + used, k);
            used += k;
            d->ms_left -= k;
        }
        if ((d->ms == MS_SI || d->ms == MS_SKIP) && d->ms_left == 0) {
            if (d->ms == MS_SI) {
                d->si_got = 1;
                set_need(d);
                {
                    uint32_t maxb = (uint32_t)d->fr.cfg[2] << 8 | d->fr.cfg[3];
                    d->fr.hint = (maxb >= 16u && maxb <= FLD_MAX_BLOCK) ? maxb : FLD_MAX_BLOCK;
                }
            }
            d->ms = d->ms_last ? MS_OFF : MS_HDR;
        }
    }
    d->meta += used;
    return used;
}

int fld_feed(fld *d, const uint8_t *p, uint32_t n)
{
    if (d->first_feed && n) {
        d->first_feed = 0;
        if (n >= 4 && memcmp(p, "fLaC", 4) == 0) {   /* the stream starts at the file start */
            d->ms = MS_HDR;
            d->ms_hn = 0;
            d->meta = 4;
            p += 4;
            n -= 4;
        } else
            d->st.synth_si++;
    }
    if (d->ms != MS_OFF) {
        uint32_t u = meta_skip(d, p, n);
        p += u;
        n -= u;
    }
    d->st.fed += n;
    return n ? fifo_put(d, p, n) : 0;
}

int fld_info(fld *d, int32_t *info)
{
    uint32_t wanted = 0;
    /* (after the end of the input nothing more can come: want none, so that the engine calls decode and gets the end -
       a 48 kHz stream's resampler needs that end to finish its last unit) */
    if (d->pend_off >= d->pend_n && !d->env.input_ended(d->env.user)) {
        uint32_t have = d->wr - d->rd;
        if (d->ms != MS_OFF)
            wanted = FLD_STEP;                         /* the metadata: as much as it takes */
        else if (have < d->thresh) {
            uint32_t room = FLD_FIFO_BYTES - have;
            wanted = d->thresh - have;
            if (wanted > room)
                wanted = room;
        }
    }
    info[4] = (int32_t)wanted;
    info[5] = d->status;
    info[8] = d->last_ch;
    info[10] = d->last_n;
    return 0;
}

static void record(fld *d, uint64_t first, uint64_t byte, uint32_t n)
{
    fld_rec *r = &d->ring[d->ring_i];
    r->sample = first;
    r->byte = byte;
    r->count = n;
    d->ring_i = (d->ring_i + 1) % FLD_RING;
    if (d->ring_n < FLD_RING)
        d->ring_n++;
}

static void frame(fld *d, uint32_t len)
{
    d->fr.in = d->fifo + d->rd;
    d->fr.in_len = len;
    d->fr.out0 = d->pend[0];
    d->fr.out1 = d->pend[1];
    d->env.frame(d->env.user, &d->fr);
}

static int wait_or_end(fld *d, int end)
{
    if (end)
        d->rd = d->wr;
    d->status = end ? 1 : 2;
    d->last_n = 0;
    return 0;
}

int fld_decode(fld *d, float **out)
{
    uint32_t n, k;
    if (d->pend_off >= d->pend_n) {
        d->pend_n = d->pend_off = 0;
        for (k = 0; k < FLD_TRIES && !d->pend_n; k++) {
            int ended = d->env.input_ended(d->env.user);
            uint32_t have = d->wr - d->rd, len, lim;
            if (d->ms != MS_OFF || have == 0 || (have < d->thresh && !ended))
                return wait_or_end(d, ended);
            lim = d->si_got || d->p.max_frame ? d->need + FLD_MARGIN : FLD_NEED_DEFAULT;
            len = have < lim ? have : lim;
            frame(d, len);
            if (d->fr.status == 1u && len < have && len < LLD_IN_MAX) {   /* a frame longer than announced */
                d->st.retries++;
                len = have < LLD_IN_MAX ? have : LLD_IN_MAX;
                frame(d, len);
            }
            if (d->fr.status == 0) {
                record(d, d->fr.first, d->base + d->meta + d->pos0 + d->rd, d->fr.samples);
                d->rd += d->fr.consumed;
                d->next_sample = d->fr.first + d->fr.samples;
                d->pend_n = d->fr.samples;
                d->pend_ch = d->fr.channels & 0xffu;
                d->thresh = d->need;
                d->st.frames++;
                break;
            }
            if (d->fr.status == LLD_E_CFG || d->fr.status == LLD_E_LEN || d->fr.status == LLD_E_CODEC) {
                d->status = 3;                         /* (a STREAMINFO the decoder refuses: nothing will play) */
                d->last_n = 0;
                return -1;
            }
            if (d->fr.status == 1u && len < LLD_IN_MAX) {
                if (ended)                             /* a cut-off last frame: the end */
                    return wait_or_end(d, 1);
                d->thresh = have + FLD_STEP;           /* wait for the rest of the frame */
                return wait_or_end(d, 0);
            }
            d->st.errors++;                            /* not a frame at rd: on to the next header candidate */
            d->st.resyncs++;
            d->rd += d->fr.resync < have ? d->fr.resync : have;
            d->thresh = d->need;
        }
        if (!d->pend_n) {
            d->status = 2;
            d->last_n = 0;
            return 0;
        }
    }
    n = d->pend_n - d->pend_off;
    if (n > FLD_MAX_OUT)
        n = FLD_MAX_OUT;
    memcpy(out[0], d->pend[0] + d->pend_off, n * sizeof(float));
    if (d->pend_ch == 2)
        memcpy(out[1], d->pend[1] + d->pend_off, n * sizeof(float));
    d->pend_off += n;
    d->last_n = (int32_t)n;
    d->last_ch = (int32_t)d->pend_ch;
    d->status = 0;
    d->st.outs++;
    return (int)n;
}

const fld_rec *fld_find(const fld *d, uint64_t sample)
{
    uint32_t i;
    for (i = 1; i <= d->ring_n; i++) {                 /* the newest first (a record of an older stream may overlap) */
        const fld_rec *r = &d->ring[(d->ring_i + FLD_RING - i) % FLD_RING];
        if (r->sample <= sample && sample < r->sample + r->count)
            return r;
    }
    return 0;
}

const fld_stats *fld_get_stats(const fld *d)
{
    return &d->st;
}
