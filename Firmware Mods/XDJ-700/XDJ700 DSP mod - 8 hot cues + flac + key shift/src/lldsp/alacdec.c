/* alacdec.c - see alacdec.h.  The backspin-dj packet decoder (lld.h) behind the 700 engine's AAC decoder contract.
 *
 * Input: the engine feeds what "info" asks for: the main CPU's packets, each behind its 7-byte header.  A packet is
 * decoded once header and packet are in the FIFO.  One that does not decode plays as one packet of silence (the stream
 * keeps its timing; ALAC has no checksum: damage that still parses plays as it decodes, as on the MK2).  Where no valid
 * header is, the stream re-synchronises on the next one that the header after it confirms (not expected - the main
 * CPU sends from a packet start - but survivable).
 * Positions: `pos0 + rd` = bytes of the stream taken since the open; `base` = the engine's position of the first.
 */
#include "alacdec.h"
#include "lldstr.h"

#define ALD_TRIES  8u                  /* packets (incl. empty / damaged ones) per decode call */

struct ald {
    ald_env env;
    ald_format f;
    struct lld_frame fr;               /* cfg = the 'alac' atom */
    int ok;
    int synced;
    uint32_t rd, wr;
    uint64_t pos0;
    uint32_t need, thresh;
    uint64_t base, next_sample;
    uint32_t pend_n, pend_off, pend_ch;
    int32_t status, last_ch, last_n;
    ald_rec ring[ALD_RING];
    uint32_t ring_i, ring_n;
    ald_stats st;
    float pend[2][ALD_MAX_FRAME];
    uint8_t fifo[ALD_FIFO_BYTES + 16u];
};

static struct ald ald_one;

static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }

int ald_parse_cookie(const uint8_t *c, uint32_t len, ald_format *f)
{
    /* the 'alac' atom as the MP4 sample entry holds it: size, 'alac', version + flags 0, ALACSpecificConfig (24 B) */
    if (len < 36u || len > ALD_COOKIE_MAX || be32(c) != len || memcmp(c + 4, "alac", 4) != 0 || be32(c + 8) != 0)
        return -1;
    c += 12;
    f->frame_length = be32(c);
    f->bit_depth = c[5];
    f->channels = c[9];
    f->max_frame_bytes = be32(c + 12);
    f->sample_rate = be32(c + 20);
    if (c[4] != 0 || f->frame_length == 0 || f->frame_length > ALD_MAX_FRAME || f->channels < 1 || f->channels > 2 ||
        !(f->bit_depth == 16 || f->bit_depth == 24) || f->sample_rate < 8000u || f->sample_rate > 384000u ||
        f->max_frame_bytes > ALD_MAX_PACKET)
        return -1;
    return 0;
}

ald *ald_create(const ald_env *env)
{
    ald *d = &ald_one;
    memset(d, 0, sizeof(*d));
    d->env = *env;
    d->status = 2;
    d->last_ch = 2;
    return d;
}

int ald_open(ald *d, const uint8_t *cookie, uint32_t cookie_len, uint64_t start_sample)
{
    uint32_t worst;
    d->ok = 0;
    d->rd = d->wr = 0;
    d->pos0 = 0;
    d->base = 0;
    d->next_sample = start_sample;
    d->pend_n = d->pend_off = 0;
    d->status = 3;
    d->last_n = 0;
    /* (the decode history is kept, as for FLAC: a seek lookup may come right after the open) */
    if (ald_parse_cookie(cookie, cookie_len, &d->f))
        return -1;
    memset(d->fr.cfg, 0, sizeof(d->fr.cfg));
    memcpy(d->fr.cfg, cookie, cookie_len);
    d->fr.cfg_len = cookie_len;
    d->fr.codec = LLD_ALAC;
    d->fr.hint = d->f.frame_length;
    worst = d->f.frame_length * d->f.channels * (d->f.bit_depth / 8u + 1u) + 64u;
    d->need = ALD_HDR + (d->f.max_frame_bytes ? d->f.max_frame_bytes : (worst < ALD_MAX_PACKET ? worst : ALD_MAX_PACKET));
    d->last_ch = (int32_t)d->f.channels;
    d->status = 2;
    d->synced = 1;                     /* the main CPU starts every stream at a packet (its header) */
    d->thresh = ALD_HDR;
    d->ok = 1;
    return 0;
}

void ald_set_base(ald *d, uint64_t byte_pos)
{
    d->base = byte_pos;
}

int ald_feed(ald *d, const uint8_t *p, uint32_t n)
{
    if (d->wr + n > ALD_FIFO_BYTES && d->rd) {   /* drop what has been decoded */
        memmove(d->fifo, d->fifo + d->rd, d->wr - d->rd);
        d->wr -= d->rd;
        d->pos0 += d->rd;
        d->rd = 0;
    }
    if (d->wr + n > ALD_FIFO_BYTES)
        return -1;
    memcpy(d->fifo + d->wr, p, n);
    d->wr += n;
    d->st.fed += n;
    return 0;
}

int ald_info(ald *d, int32_t *info)
{
    uint32_t wanted = 0;
    if (d->ok && d->pend_off >= d->pend_n && !d->env.input_ended(d->env.user)) {   /* (after the input's end: none) */
        uint32_t have = d->wr - d->rd;
        if (have < d->thresh) {
            uint32_t room = ALD_FIFO_BYTES - have;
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

static void record(ald *d, uint64_t byte, uint32_t n)
{
    ald_rec *r = &d->ring[d->ring_i];
    r->sample = d->next_sample;
    r->byte = byte;
    r->count = n;
    d->ring_i = (d->ring_i + 1) % ALD_RING;
    if (d->ring_n < ALD_RING)
        d->ring_n++;
}

/* the header at fifo[pos] (ALD_HDR bytes there): the packet's length with the header, or 0 = not a header */
static uint32_t hdr_len(const ald *d, uint32_t pos)
{
    const uint8_t *h = d->fifo + pos;
    uint32_t len;
    if (h[0] != 0xffu || h[1] != 0xf0u || (h[2] & 0x0fu) != d->f.channels)
        return 0;
    len = be32(h + 3);
    return len > ALD_HDR && len <= ALD_HDR + ALD_MAX_PACKET ? len : 0;
}

/* decode the packet of `len` bytes (header included) at fifo[pos] into pend: 1 = done (*ns samples), 0 = damaged */
static int try_packet(ald *d, uint32_t pos, uint32_t len, uint32_t *ns)
{
    d->fr.in = d->fifo + pos + ALD_HDR;
    d->fr.in_len = len - ALD_HDR;
    d->fr.out0 = d->pend[0];
    d->fr.out1 = d->pend[1];
    d->env.frame(d->env.user, &d->fr);
    *ns = d->fr.samples;
    return d->fr.status == 0 && d->fr.consumed <= len - ALD_HDR && *ns <= d->f.frame_length &&
           (d->fr.channels & 0xffu) == d->f.channels;
}

/* rd is not at a header: on to the next one whose packet the following header confirms (or that ends the input);
 * 1 = found (rd there), 0 = more input needed first */
static int resync(ald *d, int ended)
{
    uint32_t p, len;
    for (p = d->rd; p + ALD_HDR <= d->wr; p++) {
        if (!(len = hdr_len(d, p)))
            continue;
        if (p + len + ALD_HDR <= d->wr ? hdr_len(d, p + len) != 0 : ended && p + len == d->wr) {
            d->rd = p;
            return 1;
        }
        if (!ended && p + len + ALD_HDR > d->wr) {      /* the confirming header is not in yet: wait at p */
            d->rd = p;
            d->thresh = len + ALD_HDR;
            return 0;
        }
    }
    if (d->wr - d->rd > ALD_HDR - 1u)
        d->rd = d->wr - (ALD_HDR - 1u);
    d->thresh = d->need + ALD_HDR;
    return 0;
}

int ald_decode(ald *d, float **out)
{
    uint32_t n, k;
    if (!d->ok) {
        d->status = 3;
        d->last_n = 0;
        return -1;
    }
    if (d->pend_off >= d->pend_n) {
        d->pend_n = d->pend_off = 0;
        for (k = 0; k < ALD_TRIES; k++) {
            uint32_t have, len, ns;
            int ended = d->env.input_ended(d->env.user);
            if (!d->synced) {
                if (!resync(d, ended)) {
                    if (ended)
                        d->rd = d->wr;
                    d->status = ended ? 1 : 2;
                    d->last_n = 0;
                    return 0;
                }
                d->synced = 1;
            }
            have = d->wr - d->rd;
            if (have < ALD_HDR) {
                if (ended)
                    d->rd = d->wr;
                d->thresh = d->need;
                d->status = ended ? 1 : 2;
                d->last_n = 0;
                return 0;
            }
            len = hdr_len(d, d->rd);
            if (!len) {                     /* not at a header */
                d->st.resyncs++;
                d->synced = 0;
                d->rd++;
                continue;
            }
            if (have < len) {
                if (ended)                  /* a cut-off last packet: the end */
                    d->rd = d->wr;
                d->thresh = len;
                d->status = ended ? 1 : 2;
                d->last_n = 0;
                return 0;
            }
            if (!try_packet(d, d->rd, len, &ns)) {
                uint32_t c;
                d->st.errors++;             /* plays as one packet of silence */
                ns = d->f.frame_length;
                for (c = 0; c < d->f.channels; c++)
                    memset(d->pend[c], 0, ns * sizeof(float));
            }
            d->thresh = d->need;
            if (ns == 0) {                  /* a packet without samples (Apple's encoders end a stream with one) */
                d->rd += len;
                d->st.packets++;
                continue;
            }
            record(d, d->base + d->pos0 + d->rd, ns);
            d->rd += len;
            d->next_sample += ns;
            d->pend_n = ns;
            d->pend_ch = d->f.channels;
            d->st.packets++;
            break;
        }
        if (!d->pend_n) {
            d->status = 2;
            d->last_n = 0;
            return 0;
        }
    }
    n = d->pend_n - d->pend_off;
    if (n > ALD_MAX_OUT)
        n = ALD_MAX_OUT;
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

const ald_rec *ald_find(const ald *d, uint64_t sample)
{
    uint32_t i;
    for (i = 1; i <= d->ring_n; i++) {                 /* the newest first (a record of an older stream may overlap) */
        const ald_rec *r = &d->ring[(d->ring_i + ALD_RING - i) % ALD_RING];
        if (r->sample <= sample && sample < r->sample + r->count)
            return r;
    }
    return 0;
}

uint32_t ald_rate_hz(const ald *d)
{
    return d->f.sample_rate;
}

const ald_stats *ald_get_stats(const ald *d)
{
    return &d->st;
}
