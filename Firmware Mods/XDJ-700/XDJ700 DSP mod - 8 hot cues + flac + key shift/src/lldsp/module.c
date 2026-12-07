/* module.c - the lossless module for the 700 DSP: linked at LLDM_BASE, written into DSP SDRAM by the main CPU's DSP
 * uploader (before the DSP program starts; lld_sh4 in build_lldsp.py), entered only through the header table by
 * hooks.c.  FLAC + ALAC, with the
 * backspin-dj decoder behind flacdec.c / alacdec.c (each frame through frame.c's borrow window).
 * Its entries run on the module's own stack in SDRAM (stack.S; the 700 program's stack is 3 KB with live code below
 * it), a frame on the private L2 stack inside that (frame.c).
 */
#include <stddef.h>
#include "lldstr.h"
#include "lldm.h"
#include "flacdec.h"
#include "alacdec.h"

extern char __bss_start[], __bss_end[], __image_end[];
extern uint32_t __stack_lo[], __stack_hi[];
extern struct lldm_stats lld_stats;
void lld_frame(struct lld_frame *f);

static int e_init(void);
static int e_note_request(void);
static void *e_open(void);
static void e_close(void *h);
static int e_info(void *h, int mode, int32_t *info);
static int e_feed(void *h, const uint8_t *p, int n);
static int e_decode(void *h, float **out);
static volatile int32_t *e_lookup(int arg);
static int m_is_handle(void *h);

__attribute__((section(".header"), used))
const lldm_header lldm_hdr = {
    LLDM_MAGIC, 0, 0, LLDM_API, (uint32_t)__bss_start, (uint32_t)__bss_end,
    e_init, e_note_request, e_open, e_close, e_info, e_feed, e_decode, e_lookup, m_is_handle, &lld_stats,
};

/* ------------------------------------------------------------------ the 700 engine state */
static fld *D;
static ald *A;
static fld_params P;
static int alac_stream;                 /* the last request was ALAC: open / lookup go to A */
static int base_pending;
static uint8_t cookie[ALD_COOKIE_MAX];
static uint32_t cookie_len;

static int input_ended(void *u)
{
    (void)u;
    return B14V(B14_ENDED) != 0 && B14V(B14_IN_LEFT) == 0;
}

static void frame_cb(void *u, struct lld_frame *f)
{
    (void)u;
    lld_frame(f);
}

static int m_init(void)
{
    static const fld_env env = { input_ended, frame_cb, 0 };
    static const ald_env aenv = { input_ended, frame_cb, 0 };
    D = fld_create(&env);
    A = ald_create(&aenv);
    return D && A ? 0 : -1;
}

/* the ALAC request (MK2 type 6): +4.. the 'alac' atom (36 bytes: size, 'alac', 0, ALACSpecificConfig big endian),
 * then the words FLAC / AAC carry at +0x18..+0x24 (data length, ..) at +0x2c..+0x38.  The 700's parser reads the AAC
 * words (c00484d0: +8 channels, +0xc block size, +0x10 rate/1000, +0x18, +0x1c, +0x20, +0x24): written from the atom
 * and the tail, as the MK2's engine sends them for FLAC and AAC. */
static int m_note_alac(void)
{
    const volatile uint8_t *c = (const volatile uint8_t *)&REQ[1];
    uint32_t n = (uint32_t)c[0] << 24 | (uint32_t)c[1] << 16 | (uint32_t)c[2] << 8 | c[3], i;
    uint32_t tail[4];
    ald_format f;
    if (n < 36u || n > ALD_COOKIE_MAX)
        return -1;
    for (i = 0; i < n; i++)
        cookie[i] = c[i];
    cookie_len = n;
    if (ald_parse_cookie(cookie, cookie_len, &f))
        return -1;
    for (i = 0; i < 4; i++)
        tail[i] = REQ[11 + i];
    REQ[1] = f.bit_depth;
    REQ[2] = f.channels;
    REQ[3] = f.frame_length;
    REQ[4] = f.sample_rate / 1000u;                     /* 44100 -> 44, 48000 -> 48 (the 700's rate codes) */
    for (i = 0; i < 4; i++)
        REQ[6 + i] = tail[i];
    return 0;
}

/* the FLAC request (MK2 layout; the 700's own parser reads it as AAC: +8 channels, +0xc block size, +0x10 rate/1000,
 * +0x18 data length, +0x1c, +0x20, +0x24 as for AAC) */
static int m_note_request(void)
{
    alac_stream = REQ[REQ_TYPE] == 6;
    if (alac_stream)
        return m_note_alac();
    P.bits = REQ[1];
    P.channels = REQ[2];
    P.max_block = REQ[3];
    P.rate_k = REQ[4];
    P.total_lo = REQ[5];
    P.data_len = REQ[6];
    P.min_frame = REQ[7];
    P.min_block = REQ[10];
    P.max_frame = REQ[11];
    if (P.channels < 1 || P.channels > 2 || P.bits < 4 || P.bits > 24 || P.max_block > FLD_MAX_BLOCK || !fld_rate_hz(P.rate_k))
        return -1;                                      /* not one the decoder plays: the request stays type 5 */
    return 0;
}

static void *m_open(void)
{
    lld_stats.opens++;
    if (alac_stream) {
        /* (an ALAC request has no start sample at +0x60: the decoder counts from 0 and the seek lookup answers "not
           in the history", m_lookup) */
        if (!A || ald_open(A, cookie, cookie_len, 0))
            return 0;
        base_pending = 1;
        return A;
    }
    if (!D)
        return 0;
    /* start sample of this stream: request word +0x60 (MK2 c004990c -> its stream field +168) */
    if (fld_open(D, &P, REQ[0x60 / 4]))
        return 0;
    base_pending = 1;
    return D;
}

static void m_close(void *h)
{
    (void)h;                                            /* one decoder of each kind per DSP, reused by the next open */
}

static int m_info(void *h, int mode, int32_t *info)
{
    (void)mode;
    if (h == (void *)A)
        return ald_info(A, info);
    return fld_info(h, info);
}

static int m_feed(void *h, const uint8_t *p, int n)
{
    lld_stats.feeds++;
    if (base_pending) {                                 /* MK2: position = chunk start + offset at the first feed */
        uint64_t b = (uint32_t)B14V(B14_IN_START) + (uint32_t)B14V(B14_IN_OFF);
        base_pending = 0;
        if (h == (void *)A)
            ald_set_base(A, b);
        else
            fld_set_base(h, b);
    }
    if (n <= 0)
        return 0;
    return h == (void *)A ? ald_feed(A, p, (uint32_t)n) : fld_feed(h, p, (uint32_t)n);
}

static int m_decode(void *h, float **out)
{
    lld_stats.decodes++;
    if (h == (void *)A)
        ald_decode(A, out);
    else
        fld_decode(h, out);
    return 0;                                           /* (the AAC wrapper ignores it and reads the info status) */
}

/* MK2 c003d494: the block holding the stream's start position (SEEK_HDR[0], in 1/75 s) from the decode history */
static volatile int32_t *m_lookup(int arg)
{
    volatile int32_t *h = SEEK_HDR;
    uint32_t rate = fld_rate_hz((uint32_t)STREAM_RATE);
    const fld_rec *r = 0;
    (void)arg;
    lld_stats.lookups++;
    if (!alac_stream && D && rate && h[0] >= 0)
        r = fld_find(D, (uint64_t)(uint32_t)h[0] * rate / 75u);
    /* ALAC: the main CPU starts its streams from the file's sample table (at a packet), it needs no position from
       here: "not in the history" */
    if (r) {
        h[4] = (int32_t)r->sample;
        h[5] = (int32_t)r->byte;
        h[6] = (int32_t)r->count;
    } else {
        h[4] = -1;
        h[5] = -1;
        h[6] = -1;
    }
    return h;
}

static int m_is_handle(void *h)
{
    return h && (h == (void *)D || h == (void *)A);
}

/* ------------------------------------------------------------------ the entries: on the module's own stack (stack.S) */
int fm_on_stack(int (*fn)(int, int, int), int a, int b, int c, void *top);
static volatile int on_stack;

static int call(int (*fn)(int, int, int), int a, int b, int c)
{
    int r;
    if (on_stack)                                       /* (an interrupt-level call during an entry: stay on it) */
        return fn(a, b, c);
    on_stack = 1;
    r = fm_on_stack(fn, a, b, c, __stack_hi);
    on_stack = 0;
    return r;
}

static int x_init(int a, int b, int c) { (void)a; (void)b; (void)c; return m_init(); }
static int x_note(int a, int b, int c) { (void)a; (void)b; (void)c; return m_note_request(); }
static int x_open(int a, int b, int c) { (void)a; (void)b; (void)c; return (int)m_open(); }
static int x_close(int h, int b, int c) { (void)b; (void)c; m_close((void *)h); return 0; }
static int x_info(int h, int mode, int info) { return m_info((void *)h, mode, (int32_t *)info); }
static int x_feed(int h, int p, int n) { return m_feed((void *)h, (const uint8_t *)p, n); }
static int x_decode(int h, int out, int c) { (void)c; return m_decode((void *)h, (float **)out); }
static int x_lookup(int arg, int b, int c) { (void)b; (void)c; return (int)m_lookup(arg); }

static int e_init(void)
{
    char *b;
    uint32_t *s;
    for (b = __bss_start; b < __bss_end; b++)           /* the uploader writes the image only */
        *b = 0;
    for (s = __stack_lo; s < __stack_hi; s++)           /* (stack high-water mark: diagnostics) */
        *s = 0xdeadbeefu;
    return call(x_init, 0, 0, 0);
}
static int e_note_request(void) { return call(x_note, 0, 0, 0); }
static void *e_open(void) { return (void *)call(x_open, 0, 0, 0); }
static void e_close(void *h) { call(x_close, (int)h, 0, 0); }
static int e_info(void *h, int mode, int32_t *info) { return call(x_info, (int)h, mode, (int)info); }
static int e_feed(void *h, const uint8_t *p, int n) { return call(x_feed, (int)h, (int)p, n); }
static int e_decode(void *h, float **out) { return call(x_decode, (int)h, (int)out, 0); }
static volatile int32_t *e_lookup(int arg) { return (volatile int32_t *)call(x_lookup, arg, 0, 0); }
