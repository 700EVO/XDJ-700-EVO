/* lld_core.c - one frame / packet: the library's decode, the resync search after a FLAC frame that does not decode, the
 * planes as float PCM.  See lld.h.  Built into the DSP module (frame.c runs it on its private stack inside the borrow
 * window) and on the host (tests).  No globals, no library calls but the decoder's. */
#include "lld.h"
#include "lossless_flac.h"
#include "lossless_alac.h"

struct lld_state {
    union { struct lossless_flac_stream_info fi; struct lossless_alac_config ac; } c;
    union { struct lossless_flac_frame_info ff; struct lossless_alac_packet_info ap; struct lossless_flac_frame_header fh; } o;
};
_Static_assert(sizeof(struct lld_state) <= 128, "state slot");

static void to_float(const int32_t *s, float *o, uint32_t n, float sc)
{
    uint32_t i;
    for (i = 0; i < n; i++)
        o[i] = (float)s[i] * sc;
}

void lld_run(struct lld_frame *f, const struct lld_mem *m)
{
    struct lld_state *s = (struct lld_state *)m->state;
    uint32_t st, ch = 0, bits = 0;
    f->samples = 0;
    f->consumed = 0;
    f->channels = 0;
    f->resync = 1;
    f->first = 0;
    if (f->in_len == 0 || f->in_len > LLD_IN_MAX || f->hint == 0 || f->hint > LLD_CAP) {
        f->status = LLD_E_LEN;
        return;
    }
    if (f->codec == LLD_FLAC) {
        if (f->cfg_len != 34u || lossless_flac_parse_stream_info(f->cfg, 34u, &s->c.fi) != 0) {
            f->status = LLD_E_CFG;
            return;
        }
        st = lossless_flac_decode_frame(&s->c.fi, f->in, f->in_len, m->pl0, s->c.fi.channels == 2u ? m->pl1 : 0,
                                        f->hint, &s->o.ff);
        if (st == 0) {
            f->samples = s->o.ff.block_size;
            f->consumed = s->o.ff.bytes_consumed;
            f->first = s->o.ff.starting_sample;
            ch = s->o.ff.channels;
            bits = s->o.ff.bits_per_sample;
        } else if (st != 1u) {
            /* not a frame here (lost sync, CRC, damage): the next header candidate after offset 0 */
            uint32_t off = 0;
            if (f->in_len > 1u && lossless_flac_find_next_header(&s->c.fi, f->in, f->in_len, 1u, f->in_len, 0u,
                                                                 ~(uint64_t)0, LOSSLESS_FLAC_ANY_BLOCKING_STRATEGY, &off,
                                                                 &s->o.fh) == 0 && off >= 1u)
                f->resync = off;
            else
                f->resync = f->in_len > 17u ? f->in_len - 16u : 1u;
        }
    } else if (f->codec == LLD_ALAC) {
        if (f->cfg_len < 36u || f->cfg_len > 40u || lossless_alac_parse_atom(f->cfg, f->cfg_len, &s->c.ac) != 0 ||
            s->c.ac.frame_length > f->hint) {
            f->status = LLD_E_CFG;
            return;
        }
        st = lossless_alac_decode_packet(&s->c.ac, f->in, f->in_len, m->pl0, s->c.ac.channels == 2u ? m->pl1 : 0,
                                         s->c.ac.bit_depth == 24u ? m->shb : 0, f->hint, &s->o.ap);
        if (st == 0) {
            f->samples = s->o.ap.samples;
            f->consumed = s->o.ap.bytes_consumed;
            ch = s->o.ap.channels;
            bits = s->o.ap.bit_depth;
        }
    } else {
        f->status = LLD_E_CODEC;
        return;
    }
    if (st == 0 && (f->samples > f->hint || (ch != 1u && ch != 2u) || bits < 4u || bits > 24u)) {
        f->samples = 0;
        st = LLD_E_SHAPE;
    }
    f->status = st;
    if (st != 0) {
        f->samples = 0;
        return;
    }
    f->channels = bits << 8 | ch;
    {
        float sc = 1.0f / (float)(1u << (bits - 1u));
        to_float(m->pl0, f->out0, f->samples, sc);
        if (ch == 2u)
            to_float(m->pl1, f->out1, f->samples, sc);
    }
}
