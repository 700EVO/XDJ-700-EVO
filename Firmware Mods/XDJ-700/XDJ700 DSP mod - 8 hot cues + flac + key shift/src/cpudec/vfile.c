/* vfile.c - see vfile.h.
 *
 * Layout of the virtual file: [0, hl) the header (AIFF 54 bytes, or WAV 44 for a WAV source), [hl, hl + total * bpf)
 * the samples (16 bit, channels interleaved; big-endian in an AIFF, little-endian in a WAV), then one pad byte when
 * that length is odd.  A read maps its position to a sample frame and copies from one of the last two blocks.
 * Three kinds of source:
 *   PCM24  a 24-bit WAV / AIFF: 4096-frame blocks read and reduced to 16 bit (route B's DSP stops on 24-bit PCM: its
 *          9-slot tables sit where 24-bit chunks reach, port8.py PCM16_END) - in every build;
 *   FLAC, ALAC (CD_LOSSLESS builds only, below).
 * FLAC: a sample outside the decoded blocks is reached, cheapest first, by
 *   1. decoding on (it lies at most VF_AHEAD blocks after the last one);
 *   2. the frame index: for a fixed block size, the byte offset of every frame decoded so far (every stride-th frame
 *      for long files), learned in the write callback (libFLAC's decode position = the end of the frame = the start of
 *      the next); a jump there costs one read and one frame;
 *   3. backwards from a known frame (at most VF_AHEAD frames above): the frame before it starts within the stream's
 *      maximum frame size; that window is
 *      searched for a frame header with the wanted number and a good CRC-8, and each candidate is confirmed by
 *      decoding it (it must end where the known frame starts) - so reverse play steps back frame by frame cheaply;
 *   4. libFLAC's seek (seek table, then bisection on the real file).
 */
#include "vfile.h"
#include <string.h>
#include <stdlib.h>
#ifdef CD_LOSSLESS
#include "FLAC/stream_decoder.h"
#endif
#ifdef CD_ALAC                         /* ALAC: not built (it did not play on the player) */
#include "alac_decoder.h"
#include "ALACBitUtilities.h"
#endif

#define VF_AHEAD 8u                    /* decode on instead of jumping when the target is this many blocks ahead */
#define VF_IDX_MAX 16384u              /* index entries per file; longer files keep every 2nd, 4th ... frame */
#define VF_WIN_MAX 65536u              /* the backward search window when STREAMINFO has no maximum frame size */
#define VF_PCM_BLK 4096u               /* PCM24: frames per block */
enum { VK_FLAC, VK_ALAC, VK_PCM24 };

typedef struct { uint8_t *p; uint32_t start, len; } vblk;

struct vf {
    int f, ctx;                        /* the real file (0 = slot free); the record for the call in progress */
    uint32_t pos, size, data;          /* virtual position / size; data bytes (total * bpf) */
    uint32_t rpos, rlen;               /* the real file: where libFLAC's next read starts, its length */
    uint32_t total, rate, minbs, maxbs, maxfr;
    unsigned ch, bps, bpf;             /* bps: the source's; the output is always 16 bit, bpf = ch * 2 */
    int kind, le;                      /* VK_*; the output is a little-endian WAV (else a big-endian AIFF) */
    uint32_t hl;                       /* header length (54 AIFF, 44 WAV) */
    uint8_t hdr[VF_HDR];
    uint32_t src_off;                  /* PCM24: the samples' offset in the real file; src_be: AIFF / AIFC NONE /
                                          twos / in24 (big-endian), else WAV / AIFC sowt (little-endian) */
    int src_be;
    vblk b[2];                         /* the last two blocks (16-bit PCM in the output's byte order); b[cur] newer */
    int cur;
    uint32_t next;                     /* the sample the decoder delivers next (UINT32_MAX = unknown) */
    uint32_t fbs, stride, nidx;        /* fixed block size (0: variable, no index); index entry j = frame j * stride */
    uint32_t *idx;                     /* 1 + byte offset, 0 = unknown */
    uint8_t *win;                      /* the backward search window (allocated on first use) */
    uint32_t winsz;
    int si, bad;                       /* STREAMINFO seen; a frame unlike it */
    uint32_t *poff, *psz, npkt, flen;  /* ALAC packets: file offset, size; frame length (samples per packet) */
    uint8_t *pbuf;                     /* ALAC: a packet + 64 zero bytes (the decoder reads ahead); PCM24: a raw block */
    uint8_t *obuf;                     /* ALAC: the decoder's output (interleaved, the track's bit depth) */
#ifdef CD_LOSSLESS
    FLAC__StreamDecoder *dec;
#endif
#ifdef CD_ALAC
    alac_decoder ad;
#endif
};

static vf slots[VF_SLOTS];
static const vf_io *io;
vf_stats vf_st;
int vf_alac_load;                      /* the deck's last load message was an ALAC track (sh4glue c_msgcp) */

void vf_setup(const vf_io *p) { io = p; }

vf *vf_find(int f)
{
    int i;
    if (!f)
        return 0;
    for (i = 0; i < VF_SLOTS; i++)
        if (slots[i].f == f)
            return &slots[i];
    return 0;
}

int vf_index(const vf *v) { return (int)(v - slots); }
unsigned vf_src_bits(const vf *v) { return v->bps; }
uint32_t vf_tell(const vf *v) { return v->pos; }
uint32_t vf_size(const vf *v) { return v->size; }

#ifdef CD_LOSSLESS
/* ------------------------------------------------------------------ libFLAC callbacks (the real file) */
static FLAC__StreamDecoderReadStatus rd_cb(const FLAC__StreamDecoder *d, FLAC__byte buf[], size_t *n, void *u)
{
    vf *v = u;
    int r;
    (void)d;
    if (v->rpos >= v->rlen) {
        *n = 0;
        return FLAC__STREAM_DECODER_READ_STATUS_END_OF_STREAM;
    }
    if (*n > v->rlen - v->rpos)
        *n = v->rlen - v->rpos;
    r = io->read(buf, (uint32_t)*n, v->f, v->ctx);
    vf_st.real_reads++;
    if (r <= 0) {                       /* (rpos < rlen: nothing read is the vfs failing - the 700's fread returns 0 and
                                           sets errno -12, 0x08ddfd1c - never the end of the file) */
        *n = 0;
        return FLAC__STREAM_DECODER_READ_STATUS_ABORT;
    }
    vf_st.real_bytes += (uint32_t)r;
    v->rpos += (uint32_t)r;
    *n = (size_t)r;
    return FLAC__STREAM_DECODER_READ_STATUS_CONTINUE;
}

static FLAC__StreamDecoderSeekStatus sk_cb(const FLAC__StreamDecoder *d, FLAC__uint64 off, void *u)
{
    vf *v = u;
    (void)d;
    if (off > v->rlen || io->seek(v->f, (uint32_t)off, v->ctx) != 0)
        return FLAC__STREAM_DECODER_SEEK_STATUS_ERROR;
    v->rpos = (uint32_t)off;
    return FLAC__STREAM_DECODER_SEEK_STATUS_OK;
}

static FLAC__StreamDecoderTellStatus tl_cb(const FLAC__StreamDecoder *d, FLAC__uint64 *off, void *u)
{
    (void)d;
    *off = ((vf *)u)->rpos;
    return FLAC__STREAM_DECODER_TELL_STATUS_OK;
}

static FLAC__StreamDecoderLengthStatus ln_cb(const FLAC__StreamDecoder *d, FLAC__uint64 *len, void *u)
{
    (void)d;
    *len = ((vf *)u)->rlen;
    return FLAC__STREAM_DECODER_LENGTH_STATUS_OK;
}

static FLAC__bool eof_cb(const FLAC__StreamDecoder *d, void *u)
{
    vf *v = u;
    (void)d;
    return v->rpos >= v->rlen;
}

/* the index entry for the frame starting at sample s, or 0 */
static uint32_t *idx_at(vf *v, uint32_t s)
{
    uint32_t k;
    if (!v->idx || s % v->fbs)
        return 0;
    k = s / v->fbs;
    if (k % v->stride)
        return 0;
    k /= v->stride;
    return k < v->nidx ? &v->idx[k] : 0;
}

static FLAC__StreamDecoderWriteStatus wr_cb(const FLAC__StreamDecoder *d, const FLAC__Frame *fr,
                                            const FLAC__int32 *const buf[], void *u)
{
    vf *v = u;
    uint32_t n = fr->header.blocksize, i, *e;
    unsigned c, ch = v->ch;
    vblk *b = &v->b[v->cur ^ 1];
    uint8_t *o = b->p;
    FLAC__uint64 end;
    if (fr->header.channels != ch || fr->header.bits_per_sample != v->bps || n > v->maxbs) {
        v->bad++;                       /* a frame unlike STREAMINFO: not ours to play */
        return FLAC__STREAM_DECODER_WRITE_STATUS_ABORT;
    }
    b->start = (uint32_t)fr->header.number.sample_number;
    if (v->bps == 16) {
        for (i = 0; i < n; i++)
            for (c = 0; c < ch; c++) {
                FLAC__int32 s = buf[c][i];
                *o++ = (uint8_t)(s >> 8);
                *o++ = (uint8_t)s;
            }
    } else {
        for (i = 0; i < n; i++)
            for (c = 0; c < ch; c++) {
                FLAC__int32 s = vf_to16(buf[c][i], b->start + i, c);
                *o++ = (uint8_t)(s >> 8);
                *o++ = (uint8_t)s;
            }
    }
    b->len = n;
    v->cur ^= 1;
    v->next = b->start + n;
    /* the next frame starts where this one ends */
    if ((e = idx_at(v, v->next)) != 0 && FLAC__stream_decoder_get_decode_position(d, &end) && end <= v->rlen)
        *e = (uint32_t)end + 1;
    vf_st.frames++;
    return FLAC__STREAM_DECODER_WRITE_STATUS_CONTINUE;
}

static void md_cb(const FLAC__StreamDecoder *d, const FLAC__StreamMetadata *m, void *u)
{
    vf *v = u;
    (void)d;
    if (m->type != FLAC__METADATA_TYPE_STREAMINFO)
        return;
    v->rate = m->data.stream_info.sample_rate;
    v->ch = m->data.stream_info.channels;
    v->bps = m->data.stream_info.bits_per_sample;
    v->minbs = m->data.stream_info.min_blocksize;
    v->maxbs = m->data.stream_info.max_blocksize;
    v->maxfr = m->data.stream_info.max_framesize;
    v->total = m->data.stream_info.total_samples > 0xffffffffu ? 0 : (uint32_t)m->data.stream_info.total_samples;
    v->si = 1;
}

static void er_cb(const FLAC__StreamDecoder *d, FLAC__StreamDecoderErrorStatus s, void *u)
{
    (void)d; (void)s; (void)u;
}

#endif

/* 24 -> 16 bit: rounded, TPDF dither of +-1 LSB (16-bit) from a hash of the sample's place (frame, channel) */
int32_t vf_to16(int32_t s24, uint32_t frame, unsigned ch)
{
    uint32_t x = frame * 0x9e3779b1u + ch * 0x85ebca77u;
    int32_t d;
    x ^= x >> 15;
    x *= 0x2c1b3c6du;
    x ^= x >> 12;
    d = (int32_t)(x & 0xff) - (int32_t)((x >> 8) & 0xff);       /* triangular, -255..255 (1/256 LSB) */
    s24 = (s24 + d + 128) >> 8;
    return s24 > 32767 ? 32767 : s24 < -32768 ? -32768 : s24;
}

/* ------------------------------------------------------------------ the AIFF header */
static void be16(uint8_t *p, uint32_t x) { p[0] = (uint8_t)(x >> 8); p[1] = (uint8_t)x; }
static void be32(uint8_t *p, uint32_t x) { be16(p, x >> 16); be16(p + 2, x); }
static void le16(uint8_t *p, uint32_t x) { p[0] = (uint8_t)x; p[1] = (uint8_t)(x >> 8); }
static void le32(uint8_t *p, uint32_t x) { le16(p, x); le16(p + 2, x >> 16); }
static uint32_t rbe32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
static uint32_t rle32(const uint8_t *p) { return (uint32_t)p[3] << 24 | (uint32_t)p[2] << 16 | (uint32_t)p[1] << 8 | p[0]; }
static uint32_t rle16(const uint8_t *p) { return (uint32_t)p[1] << 8 | p[0]; }

static void make_header(vf *v)
{
    uint8_t *h = v->hdr;
    uint32_t e = 0, r = v->rate;
    if (v->le) {                        /* WAV: RIFF / fmt (PCM, 16 bit) / data */
        memcpy(h, "RIFF", 4);
        le32(h + 4, v->size - 8);
        memcpy(h + 8, "WAVEfmt ", 8);
        le32(h + 16, 16);
        le16(h + 20, 1);
        le16(h + 22, v->ch);
        le32(h + 24, v->rate);
        le32(h + 28, v->rate * v->bpf);
        le16(h + 32, v->bpf);
        le16(h + 34, 16);
        memcpy(h + 36, "data", 4);
        le32(h + 40, v->data);
        return;
    }
    while (r >> (e + 1))
        e++;                            /* 80-bit extended: 2^e <= rate < 2^(e+1) */
    memcpy(h, "FORM", 4);
    be32(h + 4, v->size - 8);
    memcpy(h + 8, "AIFFCOMM", 8);
    be32(h + 16, 18);
    be16(h + 20, v->ch);
    be32(h + 22, v->total);
    be16(h + 26, 16);
    be16(h + 28, 16383 + e);
    be32(h + 30, v->rate << (31 - e));
    be32(h + 34, 0);
    memcpy(h + 38, "SSND", 4);
    be32(h + 42, 8 + v->data);
    be32(h + 46, 0);
    be32(h + 50, 0);
}

static int rd_at(vf *v, uint32_t off, void *buf, uint32_t n)
{
    if (off > v->rlen || n > v->rlen - off || io->seek(v->f, off, v->ctx) != 0)
        return 0;
    vf_st.real_reads++;
    vf_st.real_bytes += n;
    return io->read(buf, n, v->f, v->ctx) == (int)n;
}

#if defined(CD_ALAC) || defined(CD_LOSSLESS)
/* the box `type` in [a, b) -> its payload [*pa, *pb); 1 = found */
static int box(vf *v, uint32_t a, uint32_t b, const char *type, uint32_t *pa, uint32_t *pb)
{
    uint8_t h[16];
    while (a + 8 <= b) {
        uint32_t size, hl = 8;
        if (!rd_at(v, a, h, 8))
            return 0;
        size = rbe32(h);
        if (size == 1) {                        /* a 64-bit size: only for boxes under 4 GB */
            if (!rd_at(v, a + 8, h + 8, 8) || rbe32(h + 8))
                return 0;
            size = rbe32(h + 12);
            hl = 16;
        } else if (size == 0)
            size = b - a;
        if (size < hl || size > b - a)
            return 0;
        if (!memcmp(h + 4, type, 4)) {
            *pa = a + hl;
            *pb = a + size;
            return 1;
        }
        a += size;
    }
    return 0;
}
#endif

#if defined(CD_LOSSLESS) && !defined(CD_ALAC)
/* 1 = an MP4 (.m4a) with an ALAC audio track (stsd entry 'alac'), which no route B build plays.  Opened as
 * the NEXT list track (the fill walk pre-opens it when the play, or a hot cue near the end, reaches the last second),
 * its parse failed (-2 -> -21) and the engine reported E-8305 for the deck: the track being loaded did not load at all
 * (stock 700 the same; the MK2 plays ALAC).  Refused at the open instead, the walk takes it as no neighbour (the play
 * stops at the track end, as on the last list row).  AAC (mp4a) and anything unreadable pass. */
static int mp4_alac(vf *v)
{
    uint32_t ma, mb, ta, tb, a, b, la, lb, sa, sb, pa, pb, t;
    uint8_t e[16];
    if (!box(v, 0, v->rlen, "moov", &ma, &mb))
        return 0;
    for (t = ma; box(v, t, mb, "trak", &ta, &tb); t = tb)
        if (box(v, ta, tb, "mdia", &a, &b) && box(v, a, b, "minf", &la, &lb) && box(v, la, lb, "stbl", &sa, &sb) &&
            box(v, sa, sb, "stsd", &pa, &pb) && pb - pa >= 16 && rd_at(v, pa, e, 16) && !memcmp(e + 12, "alac", 4))
            return 1;
    return 0;
}
#endif

/* ------------------------------------------------------------------ open / close */
static void release(vf *v)
{
#ifdef CD_LOSSLESS
    if (v->dec)
        FLAC__stream_decoder_delete(v->dec);
#endif
#ifdef CD_ALAC
    if (v->kind == VK_ALAC && v->obuf)
        alac_decoder_free(&v->ad);
#endif
    free(v->poff);
    free(v->psz);
    free(v->pbuf);
    free(v->obuf);
    free(v->b[0].p);
    free(v->b[1].p);
    free(v->idx);
    free(v->win);
    memset(v, 0, sizeof *v);
}

static void count_inuse(void)
{
    uint32_t i, n = 0;
    for (i = 0; i < VF_SLOTS; i++)
        n += slots[i].size != 0;           /* (size: set once the slot is open) */
    vf_st.inuse = n;
    if (n > vf_st.inuse_peak)
        vf_st.inuse_peak = n;
}

#ifdef CD_ALAC
static vf *alac_open(vf *v);
#endif
static int pcm_open(vf *v, const uint8_t *m, int probe);

/* VF_REFUSE, counted */
static int refuse(void)
{
    vf_st.refused++;
    vf_st.failed++;
    return VF_REFUSE;
}

/* the open: a free slot, else (or with probe set) the scratch slot, which only classifies: what would have been
 * opened virtually (a FLAC in a lossless build, a 24-bit WAV / AIFF) is VF_REFUSE there */
static int open_ex(int f, int ctx, int mp4, vf **out, int probe)
{
    vf *v = 0, scratch;                 /* scratch: the probe when no slot is free (or no memory); never handed out */
    uint8_t m[12];
#ifdef CD_LOSSLESS
    FLAC__uint64 first;
    int st;
#endif
    int i, r, full = !probe;            /* (probe set by the caller: no OS pool, no memory) */
    *out = 0;
    if (!f)
        return VF_PASS;
    for (i = 0; i < VF_SLOTS && !probe; i++)
        if (!slots[i].f) {
            v = &slots[i];
            full = 0;
            break;
        }
    if (!v) {
        v = &scratch;
        probe = 1;
    }
    memset(v, 0, sizeof *v);
    v->f = f;
    v->ctx = ctx;
    if (io->length(f, &v->rlen, ctx) != 0 || v->rlen < 42 || io->seek(f, 0, ctx) != 0)
        goto pass;                      /* (too short to be ours; or the vfs fails it: the engine sees the same) */
    r = io->read(m, 12, f, ctx);
    if (r != 12) {                      /* (rlen >= 42: a short read is the vfs failing; route B: the engine's one fopen
                                           site reads audio) */
        vf_st.io_err++;
        release(v);
        return refuse();
    }
    if (r != 12 || memcmp(m, "fLaC", 4) != 0) {
        io->seek(f, 0, ctx);
        if ((!memcmp(m, "RIFF", 4) && !memcmp(m + 8, "WAVE", 4)) ||
            (!memcmp(m, "FORM", 4) && (!memcmp(m + 8, "AIFF", 4) || !memcmp(m + 8, "AIFC", 4)))) {
            r = pcm_open(v, m, probe ? 1 + full : 0);
            if (r == VF_OK) {
                *out = v;
                count_inuse();
            }
            return r;
        }
#if defined(CD_LOSSLESS) && !defined(CD_ALAC)
        if (!memcmp(m + 4, "ftyp", 4)) {   /* an ALAC .m4a: refused, see mp4_alac */
            if (mp4_alac(v)) {
                if (!vf_alac_load) {        /* (the deck's track is no ALAC: this is the next list track) */
                    vf_st.alac++;
                    release(v);
                    return refuse();
                }
                vf_st.alac_load++;          /* the track being loaded: its parse refuses it (E-8305) */
            }
            io->seek(f, 0, ctx);            /* (handed on at 0) */
        }
#endif
#ifdef CD_ALAC
        if (mp4 && !probe) {
            *out = alac_open(v);
            return *out ? VF_OK : VF_PASS;
        }
#endif
        (void)mp4;
        goto pass;
    }
#if !defined(CD_LOSSLESS) && defined(CD_PASS_FLAC)
    /* (CPUDEC_PASS_FLAC: the 8 Hot Cue Preload + FLAC variant) the engine's own FLAC code (the XDJ-1000MK2's,
     * transplant MK2CORE_FLAC=1) parses it and the 700's DSP decodes it (src/lldsp): handed on raw, at 0, like an MP3 */
    io->seek(f, 0, ctx);
    goto pass;
#elif !defined(CD_LOSSLESS)
    vf_st.nodec++;                      /* a FLAC without the decoder: never handed on as raw "fLaC" bytes (a type-5 track
                                           would reach the engine's FLAC stub, E-8302; a refused open is "no neighbour") */
    release(v);
    return refuse();
#else
    if (probe) {                        /* a FLAC with no slot / no memory: never handed on as the "AIFF" it is labelled */
        if (full)
            vf_st.slot_full++;
        else
            vf_st.nomem++;
        release(v);
        return refuse();
    }
    vf_st.opens++;
    if (io->seek(f, 0, ctx) != 0)
        goto io_error;
    v->next = 0xffffffffu;
    v->dec = FLAC__stream_decoder_new();
    if (!v->dec)
        goto no_memory;
    FLAC__stream_decoder_set_md5_checking(v->dec, false);
    st = FLAC__stream_decoder_init_stream(v->dec, rd_cb, sk_cb, tl_cb, ln_cb, eof_cb, wr_cb, md_cb, er_cb, v);
    if (st == FLAC__STREAM_DECODER_INIT_STATUS_MEMORY_ALLOCATION_ERROR)
        goto no_memory;
    if (st != FLAC__STREAM_DECODER_INIT_STATUS_OK)
        goto unplayable;
    if (!FLAC__stream_decoder_process_until_end_of_metadata(v->dec) || !v->si) {
        st = FLAC__stream_decoder_get_state(v->dec);
        if (st == FLAC__STREAM_DECODER_MEMORY_ALLOCATION_ERROR)
            goto no_memory;
        if (st == FLAC__STREAM_DECODER_ABORTED)
            goto io_error;              /* (rd_cb: the vfs read failed) */
        goto unplayable;
    }
    /* what the 700 plays as AIFF: 44.1 / 48 kHz, mono / stereo, 16 / 24 bit, a known length */
    if ((v->rate != 44100 && v->rate != 48000) || v->ch < 1 || v->ch > 2 || (v->bps != 16 && v->bps != 24) ||
        !v->total || v->maxbs < 16 || v->maxbs > VF_MAX_BLOCK)
        goto unplayable;
    v->bpf = v->ch * 2;
    if (v->total > (0xf0000000u - VF_HDR) / v->bpf)
        goto unplayable;
    v->b[0].p = malloc(v->maxbs * v->bpf);
    v->b[1].p = malloc(v->maxbs * v->bpf);
    if (!v->b[0].p || !v->b[1].p)
        goto no_memory;
    v->next = 0;                        /* the metadata is through: the first frame comes next */
    if (v->minbs == v->maxbs && FLAC__stream_decoder_get_decode_position(v->dec, &first) && first < v->rlen) {
        uint32_t frames = v->total / v->maxbs + 1;
        v->fbs = v->maxbs;
        v->stride = 1;
        while (frames / v->stride + 1 > VF_IDX_MAX)
            v->stride <<= 1;
        v->nidx = frames / v->stride + 1;
        v->idx = calloc(v->nidx, sizeof *v->idx);
        if (v->idx)
            v->idx[0] = (uint32_t)first + 1;
    }
    /* the first frame now: libFLAC allocates its output buffers there (allocate_output_, ~66 KB for stereo 4096-sample
     * blocks) - an open without the memory for them is refused here instead of failing the engine's first read; the
     * block stays decoded for that read.  (A larger block later in a variable-block-size stream may still need more.) */
    if (!FLAC__stream_decoder_process_single(v->dec) || !v->b[v->cur].len) {
        st = FLAC__stream_decoder_get_state(v->dec);
        if (st == FLAC__STREAM_DECODER_MEMORY_ALLOCATION_ERROR)
            goto no_memory;
        if (st == FLAC__STREAM_DECODER_ABORTED && !v->bad)
            goto io_error;              /* (rd_cb: the vfs read failed; v->bad: wr_cb, a frame unlike STREAMINFO) */
        goto unplayable;                /* no frame, or one unlike STREAMINFO */
    }
    v->kind = VK_FLAC;
    v->hl = VF_HDR;
    v->data = v->total * v->bpf;
    v->size = VF_HDR + v->data + (v->data & 1);
    make_header(v);
    *out = v;
    count_inuse();
    return VF_OK;
unplayable:                             /* a FLAC the 700 cannot play (rate, depth, channels, block size, broken metadata,
                                           no first frame like STREAMINFO):
                                           handed on - its "fLaC" bytes, labelled AIFF, are refused by the
                                           engine's AIFF parser like any unplayable file */
    vf_st.refused++;
    io->seek(f, 0, ctx);
    release(v);
    return VF_PASS;
no_memory:
    vf_st.nomem++;
    release(v);
    return refuse();
io_error:
    vf_st.io_err++;
    release(v);
    return refuse();
#endif
pass:
    release(v);
    return VF_PASS;
}

int vf_open_ex(int f, int ctx, int mp4, vf **out) { return open_ex(f, ctx, mp4, out, 0); }

int vf_classify(int f, int ctx)
{
    vf *v;
    return open_ex(f, ctx, 0, &v, 1);
}

vf *vf_open(int f, int ctx, int mp4)
{
    vf *v;
    return open_ex(f, ctx, mp4, &v, 0) == VF_OK ? v : 0;
}

void vf_close(vf *v)
{
    release(v);
    count_inuse();
}

/* ------------------------------------------------------------------ reading */
static vblk *has(vf *v, uint32_t s)
{
    int i;
    for (i = 0; i < 2; i++) {
        vblk *b = &v->b[v->cur ^ i];
        if (b->len && s >= b->start && s - b->start < b->len)
            return b;
    }
    return 0;
}

#ifdef CD_LOSSLESS
/* decode on until a block holds s (at most `max` frames) */
static int decode_on(vf *v, uint32_t s, uint32_t max)
{
    FLAC__StreamDecoderState st;
    while (max--) {
        if (!FLAC__stream_decoder_process_single(v->dec) || v->bad)
            return 0;
        if (has(v, s))
            return 1;
        st = FLAC__stream_decoder_get_state(v->dec);
        if (st == FLAC__STREAM_DECODER_END_OF_STREAM || st == FLAC__STREAM_DECODER_ABORTED)
            return 0;
    }
    return 0;
}

/* the decoder to byte `off` of the real file, where the frame starting at sample s0 begins */
static int jump(vf *v, uint32_t s0, uint32_t off)
{
    FLAC__stream_decoder_flush(v->dec);
    v->bad = 0;
    v->next = 0xffffffffu;
    if (io->seek(v->f, off, v->ctx) != 0)
        return 0;
    v->rpos = off;
    v->next = s0;
    return 1;
}

/* the CRC-8 of a frame header (polynomial 0x07) */
static uint8_t crc8(const uint8_t *p, uint32_t n)
{
    uint8_t c = 0;
    unsigned i;
    while (n--) {
        c ^= *p++;
        for (i = 0; i < 8; i++)
            c = (uint8_t)(c & 0x80 ? (c << 1) ^ 0x07 : c << 1);
    }
    return c;
}

/* the frame number in a fixed-block-size frame header at p (n bytes there), or -1 */
static int32_t hdr_frame(const uint8_t *p, uint32_t n)
{
    uint32_t i, num, x, extra;
    unsigned bs, sr;
    if (n < 6 || p[0] != 0xff || p[1] != 0xf8)
        return -1;
    bs = p[2] >> 4;
    sr = p[2] & 15;
    if (!bs || sr == 15 || (p[3] >> 4) > 10 || ((p[3] >> 1) & 7) == 3 || ((p[3] >> 1) & 7) == 7 || (p[3] & 1))
        return -1;
    x = p[4];
    if (!(x & 0x80)) { num = x; extra = 0; }
    else if ((x & 0xe0) == 0xc0) { num = x & 0x1f; extra = 1; }
    else if ((x & 0xf0) == 0xe0) { num = x & 0x0f; extra = 2; }
    else if ((x & 0xf8) == 0xf0) { num = x & 0x07; extra = 3; }
    else if ((x & 0xfc) == 0xf8) { num = x & 0x03; extra = 4; }
    else if ((x & 0xfe) == 0xfc) { num = x & 0x01; extra = 5; }
    else return -1;
    for (i = 5; extra; extra--, i++) {
        if (i >= n || (p[i] & 0xc0) != 0x80)
            return -1;
        num = (num << 6) | (p[i] & 0x3f);
    }
    i += bs == 6 ? 1 : bs == 7 ? 2 : 0;
    i += sr == 12 ? 1 : (sr == 13 || sr == 14) ? 2 : 0;
    if (i >= n || crc8(p, i) != p[i])
        return -1;
    return (int32_t)(num & 0x7fffffff);
}

/* frame k's offset from frame k + 1's (index stride 1): search the window before it, newest candidate first, each
 * confirmed by decoding (frame k, ending at frame k + 1's start) -> the index entry is set; 1 = found */
static int find_back(vf *v, uint32_t k)
{
    uint32_t o = v->idx[k + 1] - 1, w = v->maxfr ? v->maxfr + 64 : VF_WIN_MAX, lo, i;
    if (w > VF_WIN_MAX)
        w = VF_WIN_MAX;
    lo = o > w ? o - w : 0;
    if (lo < v->idx[0] - 1)
        lo = v->idx[0] - 1;
    if (o <= lo)
        return 0;
    if (!v->win) {                      /* (w is the same for every call on this file: the stream's max frame + 64) */
        v->win = malloc(w);
        if (!v->win)
            return 0;
        v->winsz = w;
    }
    if (o - lo > v->winsz)
        return 0;
    if (io->seek(v->f, lo, v->ctx) != 0 || io->read(v->win, o - lo, v->f, v->ctx) != (int)(o - lo))
        return 0;
    vf_st.real_reads++;
    vf_st.real_bytes += o - lo;
    v->rpos = o;                        /* where the real file is now (libFLAC is flushed before its next read) */
    for (i = o - lo; i-- > 0;) {
        FLAC__uint64 end;
        if (hdr_frame(v->win + i, o - lo - i) != (int32_t)k)
            continue;
        if (!jump(v, k * v->fbs, lo + i))
            return 0;
        v->idx[k] = lo + i + 1;
        if (decode_on(v, k * v->fbs, 1) && v->b[v->cur].start == k * v->fbs &&
            FLAC__stream_decoder_get_decode_position(v->dec, &end) && end == o) {
            vf_st.backs++;
            return 1;
        }
        v->idx[k] = 0;                  /* not a frame start after all */
    }
    return 0;
}

/* make a decoded block hold sample frame s */
static int fill(vf *v, uint32_t s)
{
    FLAC__StreamDecoderState st;
    if (v->next != 0xffffffffu && s >= v->next && s - v->next < VF_AHEAD * v->maxbs) {
        if (decode_on(v, s, VF_AHEAD + 1))
            return 1;
    }
    if (v->idx) {                       /* the frame index */
        uint32_t k = s / v->fbs, j = k / v->stride, m;
        if (v->stride == 1 && !v->idx[j]) {            /* back, frame by frame, from the nearest known one above */
            for (m = j + 1; m < v->nidx && m <= j + VF_AHEAD && !v->idx[m]; m++)
                ;
            if (m < v->nidx && m <= j + VF_AHEAD)
                while (m-- > j && find_back(v, m))
                    ;
        }
        if (v->idx[j]) {
            if (has(v, s))
                return 1;               /* find_back decoded it */
            vf_st.jumps++;
            if (jump(v, j * v->stride * v->fbs, v->idx[j] - 1) && decode_on(v, s, v->stride + 1))
                return 1;
        }
    }
    vf_st.seeks++;                      /* libFLAC's seek */
    v->bad = 0;
    v->next = 0xffffffffu;
    st = FLAC__stream_decoder_get_state(v->dec);
    if (st == FLAC__STREAM_DECODER_SEEK_ERROR || st == FLAC__STREAM_DECODER_ABORTED)
        FLAC__stream_decoder_flush(v->dec);
    if (!FLAC__stream_decoder_seek_absolute(v->dec, s)) {
        FLAC__stream_decoder_flush(v->dec);          /* SEEK_ERROR: flush, then once more */
        if (!FLAC__stream_decoder_seek_absolute(v->dec, s)) {
            FLAC__stream_decoder_flush(v->dec);
            vf_st.seek_fail++;
            v->next = 0xffffffffu;
            return 0;
        }
    }
    return has(v, s) != 0;
}

#ifdef CD_ALAC
/* ------------------------------------------------------------------ ALAC (not built: CD_ALAC is never defined)
 * An .m4a whose (first) audio track is ALAC: the packet table from the MP4 sample tables (stsz sizes, stco / co64 chunk
 * offsets, stsc samples per chunk, stts durations: every packet frame-length samples, the last one shorter), the
 * decoder from the 'alac' atom of the sample entry.  A packet is one block; reaching any sample = reading its packet. */

/* a whole box payload into a new buffer */
static uint8_t *grab(vf *v, uint32_t a, uint32_t b, uint32_t min)
{
    uint8_t *p;
    if (b - a < min || b - a > 0x100000u || !(p = malloc(b - a)))
        return 0;
    if (rd_at(v, a, p, b - a))
        return p;
    free(p);
    return 0;
}

/* the 'alac' atom of the first ALAC audio track -> cookie (36 B), that track's stbl and its mdhd duration in samples
 * (0 when its timescale is not the sample rate); 1 = an ALAC track */
static int find_alac(vf *v, uint8_t *cookie, uint32_t *sa, uint32_t *sb, uint32_t *dur)
{
    uint32_t ma, mb, ta, tb, a, b, la, lb, pa, pb, t;
    uint8_t e[96];
    if (!box(v, 0, v->rlen, "moov", &ma, &mb))
        return 0;
    for (t = ma; box(v, t, mb, "trak", &ta, &tb); t = tb) {
        if (!box(v, ta, tb, "mdia", &a, &b) || !box(v, a, b, "minf", &la, &lb) || !box(v, la, lb, "stbl", sa, sb) ||
            !box(v, *sa, *sb, "stsd", &pa, &pb) || pb - pa < 8 + 36 + 36 || !rd_at(v, pa, e, pb - pa < 96 ? pb - pa : 96))
            continue;
        /* stsd: version / flags, entry count, then the entry: size, 'alac', the sound sample entry (28 B), its atoms */
        if (memcmp(e + 12, "alac", 4) || rbe32(e + 8) < 36 + 36)
            continue;
        if (memcmp(e + 8 + 36 + 4, "alac", 4) || rbe32(e + 8 + 36) != 36)
            continue;
        memcpy(cookie, e + 8 + 36, 36);
        *dur = 0;
        if (box(v, a, b, "mdhd", &pa, &pb) && pb - pa >= 32 && rd_at(v, pa, e, 32)) {
            uint32_t ts = e[0] ? rbe32(e + 20) : rbe32(e + 12), d = e[0] ? rbe32(e + 28) : rbe32(e + 16);
            if (e[0] && rbe32(e + 24))
                d = 0;                          /* a 64-bit duration over 32 bits: not used */
            if (ts == rbe32(cookie + 32))
                *dur = d;
        }
        return 1;
    }
    return 0;
}

/* iTunes' gapless tag (moov/udta/meta/ilst, a '----' item named iTunSMPB: " 00000000 <priming> <padding> <samples>"
 * in hex) -> the valid sample count when there is no priming, else 0 */
static uint32_t smpb(vf *v)
{
    uint32_t ma, mb, ua, ub, ea, eb, la, lb, a, ia, ib, k, f[4];
    uint8_t t[200];
    char *p;
    if (!box(v, 0, v->rlen, "moov", &ma, &mb) || !box(v, ma, mb, "udta", &ua, &ub) ||
        !box(v, ua, ub, "meta", &ea, &eb) || !box(v, ea + 4, eb, "ilst", &la, &lb))
        return 0;
    for (a = la; box(v, a, lb, "----", &ia, &ib); a = ib) {
        uint32_t n = ib - ia < sizeof t - 1 ? ib - ia : sizeof t - 1;
        if (!rd_at(v, ia, t, n))
            return 0;
        t[n] = 0;
        for (k = 0; k + 8 <= n && memcmp(t + k, "iTunSMPB", 8); k++)
            ;
        if (k + 8 > n)
            continue;
        for (p = (char *)t + k + 8; p < (char *)t + n && *p != ' '; p++)
            ;                                   /* to the text after the data box's header */
        for (k = 0; k < 4 && p < (char *)t + n; k++) {
            uint64_t x = 0;
            while (p < (char *)t + n && *p == ' ')
                p++;
            while (p < (char *)t + n && ((*p >= '0' && *p <= '9') || (*p >= 'A' && *p <= 'F') || (*p >= 'a' && *p <= 'f'))) {
                x = x << 4 | (uint32_t)(*p <= '9' ? *p - '0' : (*p | 0x20) - 'a' + 10);
                p++;
            }
            f[k] = x > 0xffffffffu ? 0 : (uint32_t)x;
        }
        return k == 4 && f[1] == 0 ? f[3] : 0;
    }
    return 0;
}

static int alac_fill(vf *v, uint32_t s)
{
    uint32_t k = s / v->flen, n, ns = 0, i, c, nch = v->ch;
    vblk *b = &v->b[v->cur ^ 1];
    uint8_t *o = b->p;
    const uint8_t *q = v->obuf;
    BitBuffer bb;
    int ok;
    if (k >= v->npkt)
        return 0;
    n = v->psz[k];
    ok = rd_at(v, v->poff[k], v->pbuf, n);
    if (ok) {
        memset(v->pbuf + n, 0, 64);
        BitBufferInit(&bb, v->pbuf, n);
        ok = alac_decode(&v->ad, &bb, v->obuf, v->flen, nch, &ns) == 0 && v->ad.mSawEnd &&
             v->ad.mChannelsDecoded == nch && ns <= v->flen;
    }
    b->start = k * v->flen;
    if (!ok) {                                  /* a damaged packet plays as silence (the timing stays) */
        vf_st.seek_fail++;
        ns = v->flen;
        memset(v->obuf, 0, v->flen * nch * 4);
    }
    if (ns > v->total - b->start)
        ns = v->total - b->start;
    if (v->bps == 16) {                         /* little-endian int16 */
        for (i = 0; i < ns * nch; i++, q += 2) {
            *o++ = q[1];
            *o++ = q[0];
        }
    } else {                                    /* 24 bit: 3 bytes little endian */
        for (i = 0; i < ns; i++)
            for (c = 0; c < nch; c++, q += 3) {
                int32_t x = (int32_t)((uint32_t)q[0] << 8 | (uint32_t)q[1] << 16 | (uint32_t)q[2] << 24) >> 8;
                x = vf_to16(x, b->start + i, c);
                *o++ = (uint8_t)(x >> 8);
                *o++ = (uint8_t)x;
            }
    }
    b->len = ns;
    v->cur ^= 1;
    vf_st.frames++;
    return ns != 0;
}

/* v: a slot with f, ctx, rlen set; the file is an MP4 -> the slot as an ALAC track, or released (0) */
static vf *alac_open(vf *v)
{
    uint8_t cookie[36], *sz = 0, *co = 0, *sc = 0, *ts = 0;
    uint32_t sa, sb, a, b, nsz, nco, nsc, nts, i, k, chunk, run, per, fixed, wide, total = 0, dur;
    if (!find_alac(v, cookie, &sa, &sb, &dur))
        goto not_alac;
    vf_st.opens++;
    /* ALACSpecificConfig after the atom's 12-byte header: frame length, compatible version, bit depth, pb, mb, kb,
     * channels, max run, max frame bytes, average bit rate, sample rate */
    v->flen = rbe32(cookie + 12);
    v->bps = cookie[17];
    v->ch = cookie[21];
    v->rate = rbe32(cookie + 32);
    if (cookie[16] != 0 || (v->rate != 44100 && v->rate != 48000) || v->ch < 1 || v->ch > 2 ||
        (v->bps != 16 && v->bps != 24) || v->flen < 16 || v->flen > VF_MAX_BLOCK)
        goto refuse;
    if (!box(v, sa, sb, "stsz", &a, &b) || !(sz = grab(v, a, b, 12)))
        goto refuse;
    fixed = rbe32(sz + 4);
    nsz = rbe32(sz + 8);
    if (!nsz || nsz > VF_IDX_MAX * 4 || (!fixed && b - a < 12 + 4 * nsz))
        goto refuse;
    wide = box(v, sa, sb, "co64", &a, &b);
    if (!wide && !box(v, sa, sb, "stco", &a, &b))
        goto refuse;
    if (!(co = grab(v, a, b, 8)) || (nco = rbe32(co + 4)) == 0 || b - a < 8 + nco * (wide ? 8 : 4))
        goto refuse;
    if (!box(v, sa, sb, "stsc", &a, &b) || !(sc = grab(v, a, b, 8)) || (nsc = rbe32(sc + 4)) == 0 ||
        b - a < 8 + 12 * nsc)
        goto refuse;
    if (!box(v, sa, sb, "stts", &a, &b) || !(ts = grab(v, a, b, 8)) || (nts = rbe32(ts + 4)) == 0 ||
        b - a < 8 + 8 * nts)
        goto refuse;
    for (i = 0; i < nts; i++) {                 /* every packet frame-length samples, the last one may be shorter */
        uint32_t cnt = rbe32(ts + 8 + 8 * i), d = rbe32(ts + 12 + 8 * i);
        if (d != v->flen && !(i == nts - 1 && cnt == 1 && d < v->flen))
            goto refuse;
        total += cnt * d;
    }
    if (dur && dur < total)                     /* the last packet's padding is not part of the track (mdhd, */
        total = dur;
    dur = smpb(v);                              /* or iTunes' gapless tag) */
    v->total = dur && dur < total ? dur : total;
    v->npkt = nsz;
    v->poff = malloc(4 * nsz);
    v->psz = malloc(4 * nsz);
    if (!v->poff || !v->psz)
        goto refuse;
    /* packet offsets: chunk by chunk (stsc runs: first chunk, packets per chunk) */
    for (i = 0, k = 0, run = 0; k < nsz; i++) {
        uint32_t off;
        if (i >= nco)
            goto refuse;
        chunk = i + 1;
        while (run + 1 < nsc && rbe32(sc + 8 + 12 * (run + 1)) <= chunk)
            run++;
        per = rbe32(sc + 12 + 12 * run);
        if (wide) {
            if (rbe32(co + 8 + 8 * i))
                goto refuse;
            off = rbe32(co + 12 + 8 * i);
        } else
            off = rbe32(co + 8 + 4 * i);
        for (; per && k < nsz; per--, k++) {
            uint32_t n = fixed ? fixed : rbe32(sz + 12 + 4 * k);
            if (!n || n > 0x40000u || off > v->rlen || n > v->rlen - off)
                goto refuse;
            v->poff[k] = off;
            v->psz[k] = n;
            off += n;
        }
    }
    free(sz); free(co); free(sc); free(ts);
    sz = co = sc = ts = 0;
    for (i = 0, b = 0; i < v->npkt; i++)
        if (v->psz[i] > b)
            b = v->psz[i];
    if (v->total > (0xf0000000u - VF_HDR) / (v->ch * 2) || v->total > v->npkt * v->flen)
        goto refuse;
    v->kind = VK_ALAC;
    if (alac_decoder_init(&v->ad, cookie, 36) != 0)
        goto refuse;
    v->bpf = v->ch * 2;
    v->maxbs = v->flen;
    v->pbuf = malloc(b + 64);
    v->obuf = malloc(v->flen * v->ch * 4);
    v->b[0].p = malloc(v->flen * v->bpf);
    v->b[1].p = malloc(v->flen * v->bpf);
    if (!v->pbuf || !v->obuf || !v->b[0].p || !v->b[1].p)
        goto refuse;
    v->hl = VF_HDR;
    v->data = v->total * v->bpf;
    v->size = VF_HDR + v->data + (v->data & 1);
    make_header(v);
    return v;
refuse:
    vf_st.refused++;
not_alac:
    free(sz); free(co); free(sc); free(ts);
    io->seek(v->f, 0, v->ctx);
    release(v);
    return 0;
}
#endif /* CD_ALAC */

#endif

/* ------------------------------------------------------------------ PCM24
 * A 24-bit WAV (format 1, or WAVE_FORMAT_EXTENSIBLE with the PCM subformat; 3-byte samples) or AIFF / AIFC 'NONE' /
 * 'twos' / 'in24' (big-endian) / 'sowt' (little-endian; all four the engine takes, as on stock), mono /
 * stereo, 44.1 / 48 kHz: the samples' offset and count from its chunks; the virtual file is the same container at 16
 * bit (a plain AIFF, COMM 18, for every AIF source; left-justified 24-bit samples in both formats).  The verdict
 * follows route B's own parsers (the MK2's;
 * WAV rb 0x08041a48.., AIF rb 0x08042684..):
 *   VF_PASS   what they reject - WAV: format other than 1 (EXTENSIBLE included, unless converted), more than 2
 *             channels, a rate other than 44.1 / 48 kHz, bits other than 16 / 24; AIF: bits other than 16 / 24, more
 *             than 2 channels (their 3-bit field), the rate, COMM size other than 18 in an AIFF / not over 18 in an
 *             AIFC, an AIFC compression other than NONE / twos / in24 / sowt - so the engine reports them unplayable as
 *             the MK2 does (17..23-bit samples too: not converted); and every 16-bit file; no fmt / COMM;
 *   VF_REFUSE a 24-bit file they accept and would stream raw that this does not convert (wide: block align != ch * 3,
 *             channels not 1..2, no / empty samples - e.g. a chunk cut off by the end of the file before them):
 *             route B's DSP stops on PCM chunks wider than 16 bit (port8.py PCM16_END); a vfs
 *             read / seek error in the chunk walk (io_err); with probe set (1 no memory, 2 no free slot) every file it
 *             would convert. */
static int pcm_open(vf *v, const uint8_t *m, int probe)
{
    uint8_t h[40];
    uint32_t off = 12, len = 0, frames = 0xffffffffu, sz, n, bits = 0, ch = 0, rate = 0, ok = 0, align = 0, tag = 0;
    uint32_t comp = 0, csz = 0;
    int wav = m[0] == 'R', aifc = m[11] == 'C';
    while (off + 8 <= v->rlen) {
        if (!rd_at(v, off, h, 8))
            goto io_error;                      /* (inside the file: the vfs failed) */
        sz = wav ? rle32(h + 4) : rbe32(h + 4);
        if (wav && !memcmp(h, "fmt ", 4)) {
            n = sz < 40 ? sz : 40;
            if (n < 16 || n > v->rlen - off - 8)
                break;                          /* (too short, or cut off by the end of the file: no fmt) */
            if (!rd_at(v, off + 8, h, n))
                goto io_error;
            tag = rle16(h);
            ch = rle16(h + 2);
            rate = rle32(h + 4);
            align = rle16(h + 12);
            bits = rle16(h + 14);
            if (tag == 0xfffe && n >= 26 && rle16(h + 24) == 1)
                tag = 0x10001;                  /* EXTENSIBLE PCM: converted like format 1; raw, the engine rejects it */
            ok |= 1;
        } else if (wav && !memcmp(h, "data", 4)) {
            v->src_off = off + 8;
            len = sz;
            ok |= 2;
        } else if (!wav && !memcmp(h, "COMM", 4)) {
            n = sz > 18 ? 22 : 18;              /* (the engine reads the compression type of an AIFC at +18) */
            if (sz < 18 || n > v->rlen - off - 8)
                break;
            if (!rd_at(v, off + 8, h, n))
                goto io_error;
            csz = sz;
            ch = (uint32_t)h[0] << 8 | h[1];
            frames = rbe32(h + 2);
            bits = (uint32_t)h[6] << 8 | h[7];
            align = ch * ((bits + 7) / 8);
            {                                   /* 80-bit extended sample rate: exponent, 64-bit mantissa */
                uint32_t e = ((uint32_t)h[8] << 8 | h[9]) & 0x7fff;
                rate = e >= 16383 && e <= 16383 + 31 ? rbe32(h + 10) >> (31 - (e - 16383)) : 0;
            }
            if (n == 22)
                comp = rbe32(h + 18);
            ok |= 1;
        } else if (!wav && !memcmp(h, "SSND", 4)) {
            if (sz < 8 || 8 > v->rlen - off - 8)
                break;                          /* (no samples) */
            if (!rd_at(v, off + 8, h, 8))
                goto io_error;
            v->src_off = off + 16 + rbe32(h);
            len = sz - 8 - rbe32(h) < sz ? sz - 8 - rbe32(h) : 0;
            ok |= 2;
        }
        if (ok == 3)
            break;
        if (sz > v->rlen - off - 8)
            break;                              /* (cut off by the end of the file) */
        off += 8 + sz + (sz & 1);
    }
    if (!(ok & 1) || bits != 24 || (rate != 44100 && rate != 48000))
        goto pass;                              /* 8 / 16 / 17..23 / 32 bit, float, the rate, no fmt / COMM */
    if (wav ? (tag != 1 && tag != 0x10001) || ch > 2
            : (ch & 7) > 2 || (aifc ? csz <= 18 || (comp != 0x4e4f4e45 && comp != 0x74776f73 && comp != 0x696e3234 &&
                                                    comp != 0x736f7774) : csz != 18))
        goto pass;                              /* (the engine rejects it: format, channels, COMM size, compression
                                                   other than NONE / twos / in24 / sowt) */
    if (ok != 3 || ch < 1 || ch > 2 || align != ch * 3 || v->src_off >= v->rlen)
        goto wide;                              /* (the engine takes it raw: 24-bit chunks) */
    if (probe) {
        if (probe == 2)
            vf_st.slot_full++;
        else
            vf_st.nomem++;
        goto fail;
    }
    if (!len || len > v->rlen - v->src_off)
        len = v->rlen - v->src_off;             /* (a header that says 0 or more than the file holds) */
    v->total = len / (ch * 3);
    if (v->total > frames)
        v->total = frames;
    if (!v->total || v->total > (0xf0000000u - VF_HDR) / (ch * 2))
        goto wide;
    vf_st.opens++;
    v->ch = ch;
    v->rate = rate;
    v->bps = 24;
    v->bpf = ch * 2;
    v->src_be = !wav && comp != 0x736f7774;   /* (an AIFC 'sowt': little-endian samples; NONE / twos / in24 and an
                                                   AIFF (comp 0): big-endian) */
    v->le = wav;
    v->hl = wav ? 44 : VF_HDR;
    v->maxbs = VF_PCM_BLK;
    v->pbuf = malloc(VF_PCM_BLK * ch * 3);
    v->b[0].p = malloc(VF_PCM_BLK * v->bpf);
    v->b[1].p = malloc(VF_PCM_BLK * v->bpf);
    if (!v->pbuf || !v->b[0].p || !v->b[1].p) {
        vf_st.nomem++;
        goto fail;
    }
    v->kind = VK_PCM24;
    v->data = v->total * v->bpf;
    v->size = v->hl + v->data + (v->data & 1);
    make_header(v);
    return VF_OK;
io_error:
    vf_st.io_err++;
    goto fail;
wide:
    if (tag == 0x10001)
        goto pass;                              /* (EXTENSIBLE: the engine rejects it raw) */
    vf_st.wide++;
fail:
    release(v);
    return refuse();
pass:
    io->seek(v->f, 0, v->ctx);
    release(v);
    return VF_PASS;
}

static int pcm_fill(vf *v, uint32_t s)
{
    uint32_t start = s / VF_PCM_BLK * VF_PCM_BLK, n, i, c, nch = v->ch;
    vblk *b = &v->b[v->cur ^ 1];
    uint8_t *o = b->p;
    const uint8_t *q = v->pbuf;
    if (start >= v->total)
        return 0;
    n = v->total - start < VF_PCM_BLK ? v->total - start : VF_PCM_BLK;
    if (!rd_at(v, v->src_off + start * nch * 3, v->pbuf, n * nch * 3))
        return 0;
    for (i = 0; i < n; i++)
        for (c = 0; c < nch; c++, q += 3) {
            int32_t x = v->src_be ? (int32_t)((uint32_t)q[0] << 24 | (uint32_t)q[1] << 16 | (uint32_t)q[2] << 8) >> 8
                                  : (int32_t)((uint32_t)q[2] << 24 | (uint32_t)q[1] << 16 | (uint32_t)q[0] << 8) >> 8;
            x = vf_to16(x, start + i, c);
            if (v->le) {
                *o++ = (uint8_t)x;
                *o++ = (uint8_t)(x >> 8);
            } else {
                *o++ = (uint8_t)(x >> 8);
                *o++ = (uint8_t)x;
            }
        }
    b->start = start;
    b->len = n;
    v->cur ^= 1;
    vf_st.frames++;
    return 1;
}

int vf_read(vf *v, void *buf, uint32_t n, int ctx)
{
    uint8_t *o = buf;
    uint32_t got = 0;
    v->ctx = ctx;
    vf_st.reads++;
    while (n) {
        uint32_t p = v->pos, c;
        if (p >= v->size)
            break;
        if (p < v->hl) {
            c = v->hl - p;
            if (c > n)
                c = n;
            memcpy(o, v->hdr + p, c);
        } else if (p - v->hl >= v->data) {         /* the pad byte */
            c = v->size - p;
            if (c > n)
                c = n;
            memset(o, 0, c);
        } else {
            uint32_t off = p - v->hl, s = off / v->bpf, at;
            vblk *b = has(v, s);
            if (!b) {
                int ok =
                         v->kind == VK_PCM24 ? pcm_fill(v, s) :
#if defined(CD_ALAC)
                         v->kind == VK_ALAC ? alac_fill(v, s) : fill(v, s);
#elif defined(CD_LOSSLESS)
                         fill(v, s);
#else
                         0;
#endif
                if (!ok || !(b = has(v, s)))
                    return got ? (int)got : -1;
            }
            at = (s - b->start) * v->bpf + (off - s * v->bpf);
            c = b->len * v->bpf - at;
            if (c > n)
                c = n;
            memcpy(o, b->p + at, c);
        }
        o += c;
        n -= c;
        got += c;
        v->pos += c;
    }
    return (int)got;
}

int vf_seek(vf *v, int32_t off, int whence)
{
    int64_t p = whence == 0 ? 0 : whence == 1 ? (int64_t)v->pos : (int64_t)v->size;
    p += off;
    if (p < 0 || p > 0xffffffffLL)
        return -1;
    v->pos = (uint32_t)p;
    return 0;
}
