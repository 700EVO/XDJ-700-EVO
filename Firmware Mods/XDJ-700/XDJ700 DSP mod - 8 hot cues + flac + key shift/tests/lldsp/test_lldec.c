/* test_lldec.c - host test of src/lldsp/flacdec.c + alacdec.c + lld_core.c (the module's decoders, the backspin-dj
 * library), driven as the 700 engine's AAC wrapper drives them (DSP c004af14): ask "info" how many bytes are wanted,
 * feed up to that many in chunks of at most 8192 bytes (the SH4's input chunks), then "decode" (at most 1152 samples
 * per call), until the status says the stream ended.  Every sample is compared with the source WAV (lossless).
 *
 * usage: test_lldec flac <file.flac> <ref.wav>
 *        test_lldec frames <file.flac>      (offset, first sample, samples of each frame)
 *        test_lldec alac <stream (7-byte headers)> <atom> <ref.wav>
 * FLAC cases: the whole file from its start (metadata skipped; seek records = the file offsets of the frames), from a
 * frame in the middle (the request's STREAMINFO, as the MK2 parser starts a stream at a seek point), from inside a frame
 * (the next frame on), a damaged frame (that frame dropped, the rest bit-exact), a stream cut inside a frame (ends
 * cleanly after the last whole one), metadata larger than the FIFO.  ALAC: the whole stream, from a packet in the
 * middle, a broken header (that packet dropped by the resync), a cut stream.
 * Exit 0 = all passed. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "flacdec.h"
#include "alacdec.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("  FAIL: "); printf(__VA_ARGS__); printf("\n"); } } while (0)

static uint8_t *load(const char *p, size_t *n)
{
    FILE *f = fopen(p, "rb");
    uint8_t *d;
    if (!f) { perror(p); exit(2); }
    fseek(f, 0, SEEK_END); *n = (size_t)ftell(f); fseek(f, 0, SEEK_SET);
    d = malloc(*n + 64);
    if (fread(d, 1, *n, f) != *n) exit(2);
    fclose(f);
    return d;
}

/* the reference: a PCM WAV (16 / 24 bit) */
static int32_t *ref[2];
static size_t ref_n;
static unsigned ref_ch, ref_bits, ref_rate;
static void load_wav(const char *p)
{
    size_t n, i, c, o = 12;
    uint8_t *d = load(p, &n);
    unsigned bw;
    while (o + 8 <= n && memcmp(d + o, "data", 4)) {
        uint32_t l = d[o + 4] | d[o + 5] << 8 | d[o + 6] << 16 | (uint32_t)d[o + 7] << 24;
        if (!memcmp(d + o, "fmt ", 4)) {
            ref_ch = d[o + 10];
            ref_rate = d[o + 12] | d[o + 13] << 8 | d[o + 14] << 16;
            ref_bits = d[o + 22];
        }
        o += 8 + l;
    }
    o += 8;
    bw = ref_bits / 8;
    ref_n = (n - o) / (bw * ref_ch);
    for (c = 0; c < ref_ch; c++)
        ref[c] = malloc(sizeof(int32_t) * (ref_n + 1));
    for (i = 0; i < ref_n; i++)
        for (c = 0; c < ref_ch; c++) {
            const uint8_t *q = d + o + (i * ref_ch + c) * bw;
            int32_t v = bw == 2 ? (int16_t)(q[0] | q[1] << 8) : ((int32_t)((uint32_t)q[0] << 8 | (uint32_t)q[1] << 16 | (uint32_t)q[2] << 24) >> 8);
            ref[c][i] = v;
        }
}

/* the host's frame decode: lld_run on its own memory (planes full of garbage first) */
static void host_frame(void *u, struct lld_frame *f)
{
    static uint64_t state[16];
    static int32_t pl0[LLD_CAP], pl1[LLD_CAP];
    static uint32_t shb[LLD_CAP];
    static uint8_t in[LLD_IN_MAX + 16];
    struct lld_mem m = { state, pl0, pl1, shb };
    const uint8_t *orig = f->in;
    (void)u;
    memset(pl0, 0x5a, sizeof pl0);
    memset(pl1, 0xa5, sizeof pl1);
    if (f->in_len <= LLD_IN_MAX) {                 /* as frame.c: the input copied, 8 zero bytes after it */
        memcpy(in, f->in, f->in_len);
        memset(in + f->in_len, 0, 8);
        f->in = in;
    }
    lld_run(f, &m);
    f->in = orig;
}

static int ended;
static int input_ended(void *u) { (void)u; return ended; }

/* the engine's loop over one stream: data[0..n) fed as wanted; output appended to got[] (up to cap samples) */
static float *got[2];
static size_t got_n;
typedef struct { int (*info)(void *, int32_t *); int (*feed)(void *, const uint8_t *, uint32_t); int (*decode)(void *, float **); void *h; } dec_if;
static int run(const dec_if *x, const uint8_t *data, size_t n, unsigned seed, size_t cap)
{
    size_t pos = 0, it;
    int32_t info[16];
    static float o0[1152], o1[1152];
    float *out[2] = { o0, o1 };
    got_n = 0;
    ended = n == 0;
    for (it = 0; it < 10000000; it++) {
        x->info(x->h, info);
        if (info[4] > 0 && pos < n) {
            size_t k = (size_t)info[4];
            seed = seed * 1103515245u + 12345u;
            if (k > 8192) k = 8192;
            if (seed >> 28 == 3 && k > 100) k = 1 + (seed >> 8) % k;     /* sometimes a shorter chunk */
            if (k > n - pos) k = n - pos;
            if (x->feed(x->h, data + pos, (uint32_t)k)) return -2;
            pos += k;
            ended = pos >= n;
            continue;
        }
        x->decode(x->h, out);
        x->info(x->h, info);
        if (info[5] == 0) {
            size_t i, c;
            for (i = 0; i < (size_t)info[10] && got_n < cap; i++, got_n++)
                for (c = 0; c < (size_t)info[8]; c++)
                    got[c][got_n] = out[c][i];
        } else if (info[5] == 1)
            return 0;
        else if (info[5] == 2) {
            if (pos >= n && info[4] == 0) {         /* nothing wanted, nothing fed, no output: stuck */
                static int stuck;
                if (++stuck > 1000) return -3;
            }
        } else
            return -1;
    }
    return -4;
}

/* got[] == ref[from ..] for len samples */
static size_t cmp(size_t at, size_t from, size_t len)
{
    size_t i, c, bad = 0;
    float sc = (float)(1u << (ref_bits - 1));
    for (i = 0; i < len; i++)
        for (c = 0; c < ref_ch; c++)
            if (at + i >= got_n || from + i >= ref_n || got[c][at + i] * sc != (float)ref[c][from + i]) {
                if (!bad++)
                    printf("    first difference at out %zu / ref %zu ch %zu: %f vs %d\n", at + i, from + i, c,
                           at + i < got_n ? got[c][at + i] * sc : -1.0, from + i < ref_n ? ref[c][from + i] : 0);
            }
    return bad;
}

static int fi_info(void *h, int32_t *i) { return fld_info(h, i); }
static int fi_feed(void *h, const uint8_t *p, uint32_t n) { return fld_feed(h, p, n); }
static int fi_decode(void *h, float **o) { return fld_decode(h, o); }
static int ai_info(void *h, int32_t *i) { return ald_info(h, i); }
static int ai_feed(void *h, const uint8_t *p, uint32_t n) { return ald_feed(h, p, n); }
static int ai_decode(void *h, float **o) { return ald_decode(h, o); }

static uint32_t be(const uint8_t *p, int n) { uint32_t v = 0; while (n--) v = v << 8 | *p++; return v; }

/* ------------------------------------------------------------------ FLAC */
static size_t fr_off[1 << 16]; static uint64_t fr_smp[1 << 16]; static size_t n_fr;
static int test_flac(const char *file, const char *wav)
{
    size_t n, audio, p = 4, k, bad;
    uint8_t *d = load(file, &n), si[34];
    fld_env env = { input_ended, host_frame, 0 };
    fld *D = fld_create(&env);
    dec_if x = { fi_info, fi_feed, fi_decode, D };
    fld_params P;
    const fld_rec *r;
    load_wav(wav);
    got[0] = malloc(sizeof(float) * (ref_n + 70000)); got[1] = malloc(sizeof(float) * (ref_n + 70000));
    /* metadata, STREAMINFO */
    for (;;) {
        uint8_t h = d[p];
        uint32_t l = be(d + p + 1, 3);
        if ((h & 0x7f) == 0) memcpy(si, d + p + 4, 34);
        p += 4 + l;
        if (h & 0x80) break;
    }
    audio = p;
    /* the frames (host lld_run walk) */
    {
        struct lld_frame f;
        static float t0[LLD_CAP], t1[LLD_CAP];
        memset(&f, 0, sizeof f);
        f.codec = LLD_FLAC; f.cfg_len = 34; memcpy(f.cfg, si, 34); f.hint = LLD_CAP; f.out0 = t0; f.out1 = t1;
        for (n_fr = 0; p < n; n_fr++) {
            f.in = d + p; f.in_len = (uint32_t)(n - p < LLD_IN_MAX ? n - p : LLD_IN_MAX);
            host_frame(0, &f);
            if (f.status) break;
            fr_off[n_fr] = p; fr_smp[n_fr] = f.first;
            p += f.consumed;
        }
        fr_off[n_fr] = p; fr_smp[n_fr] = ref_n;
    }
    printf("  %s: %zu frames, %zu samples, %u ch, %u bit, %u Hz, metadata %zu bytes\n", file, n_fr, ref_n, ref_ch, ref_bits, ref_rate, audio);
    CHECK(p == n && fr_smp[n_fr - 1] < ref_n, "frame walk: ends at %zu of %zu", p, n);
    memset(&P, 0, sizeof P);
    P.bits = ref_bits; P.channels = ref_ch; P.max_block = be(si + 2, 2); P.min_block = be(si, 2);
    P.rate_k = ref_rate / 1000; P.min_frame = be(si + 4, 3); P.max_frame = be(si + 7, 3);

    /* 1. the whole file from its start */
    fld_open(D, &P, 0); fld_set_base(D, 0);
    k = run(&x, d, n, 1, ref_n + 70000);
    bad = cmp(0, 0, ref_n);
    CHECK(k == 0 && got_n == ref_n && !bad, "whole file: rc %d, %zu of %zu samples, %zu differ", (int)k, got_n, ref_n, bad);
    for (k = 0; k < 3 && n_fr > 3; k++) {          /* the seek records of the last frames: their file offsets */
        size_t j = n_fr - 1 - k;
        r = fld_find(D, fr_smp[j] + 1);
        CHECK(r && r->sample == fr_smp[j] && r->byte == fr_off[j], "seek record of frame %zu: %s %llu @%llu, want %llu @%zu", j,
              r ? "got" : "none", r ? (unsigned long long)r->sample : 0, r ? (unsigned long long)r->byte : 0, (unsigned long long)fr_smp[j], fr_off[j]);
    }
    printf("    whole file: %zu samples bit-exact, %u frames, %u retries\n", got_n, fld_get_stats(D)->frames, fld_get_stats(D)->retries);

    /* 2. from a frame in the middle (the request's STREAMINFO), base = its file offset */
    k = n_fr / 3;
    fld_open(D, &P, fr_smp[k]); fld_set_base(D, fr_off[k]);
    { int rc = run(&x, d + fr_off[k], n - fr_off[k], 7, ref_n + 70000);
      bad = cmp(0, fr_smp[k], ref_n - fr_smp[k]);
      CHECK(rc == 0 && got_n == ref_n - fr_smp[k] && !bad, "from frame %zu: rc %d, %zu samples, %zu differ", k, rc, got_n, bad); }
    r = fld_find(D, fr_smp[k + 1]);
    CHECK(r && r->byte == fr_off[k + 1], "from frame %zu: seek record byte %llu, want %zu", k, r ? (unsigned long long)r->byte : 0, fr_off[k + 1]);
    printf("    from frame %zu (sample %llu): bit-exact\n", k, (unsigned long long)fr_smp[k]);

    /* 3. from inside a frame: the next frame on */
    fld_open(D, &P, 0); fld_set_base(D, fr_off[k] + 37);
    { int rc = run(&x, d + fr_off[k] + 37, n - fr_off[k] - 37, 9, ref_n + 70000);
      bad = cmp(0, fr_smp[k + 1], ref_n - fr_smp[k + 1]);
      CHECK(rc == 0 && got_n == ref_n - fr_smp[k + 1] && !bad, "inside frame %zu: rc %d, %zu samples, %zu differ", k, rc, got_n, bad); }
    printf("    from inside frame %zu: on from frame %zu, bit-exact (%u resyncs)\n", k, k + 1, fld_get_stats(D)->resyncs);

    /* 4. a damaged frame: dropped, the rest bit-exact */
    if (n_fr >= 4) {
        uint8_t *e = malloc(n);
        size_t m = n_fr / 2, mid = (fr_off[m] + fr_off[m + 1]) / 2;
        int rc;
        memcpy(e, d, n);
        e[mid] ^= 0x5a; e[mid + 1] ^= 0xc3;
        fld_open(D, &P, 0); fld_set_base(D, 0);
        rc = run(&x, e, n, 3, ref_n + 70000);
        bad = cmp(0, 0, fr_smp[m]) + cmp(fr_smp[m], fr_smp[m + 1], ref_n - fr_smp[m + 1]);
        CHECK(rc == 0 && got_n == ref_n - (fr_smp[m + 1] - fr_smp[m]) && !bad, "damaged frame %zu: rc %d, %zu samples, %zu differ", m, rc, got_n, bad);
        printf("    damaged frame %zu: dropped, the rest bit-exact (%u errors)\n", m, fld_get_stats(D)->errors);
        free(e);
    }
    /* 5. a stream cut inside a frame: ends after the last whole one */
    {
        size_t m = n_fr / 2, cut = fr_off[m] + (fr_off[m + 1] - fr_off[m]) / 3;
        int rc;
        fld_open(D, &P, 0); fld_set_base(D, 0);
        rc = run(&x, d, cut, 5, ref_n + 70000);
        bad = cmp(0, 0, fr_smp[m]);
        CHECK(rc == 0 && got_n == fr_smp[m] && !bad, "cut in frame %zu: rc %d, %zu samples (want %llu), %zu differ", m, rc, got_n, (unsigned long long)fr_smp[m], bad);
        printf("    cut inside frame %zu: ends after frame %zu, bit-exact\n", m, m - 1);
    }
    /* 6. metadata larger than the FIFO (a 200 KB PICTURE block in front of the STREAMINFO's successor) */
    {
        size_t big = 200000, m2 = n + big + 4;
        uint8_t *e = malloc(m2);
        int rc;
        memcpy(e, d, 4 + 4 + 34);
        e[4] &= 0x7f;                                       /* STREAMINFO no longer the last block */
        e[42] = 0x86; e[43] = (uint8_t)(big >> 16); e[44] = (uint8_t)(big >> 8); e[45] = (uint8_t)big;
        memset(e + 46, 0x77, big);
        memcpy(e + 46 + big, d + audio, n - audio);
        fld_open(D, &P, 0); fld_set_base(D, 0);
        rc = run(&x, e, 46 + big + n - audio, 11, ref_n + 70000);
        bad = cmp(0, 0, ref_n);
        CHECK(rc == 0 && got_n == ref_n && !bad, "big metadata: rc %d, %zu samples, %zu differ", rc, got_n, bad);
        r = fld_find(D, fr_smp[n_fr - 1]);
        CHECK(r && r->byte == fr_off[n_fr - 1] - audio + 46 + big, "big metadata: seek record byte");
        printf("    200 KB metadata block: skipped, bit-exact\n");
        free(e);
    }
    return 0;
}

/* ------------------------------------------------------------------ ALAC */
static int test_alac(const char *stream, const char *atom, const char *wav)
{
    size_t n, an, p, k, np = 0, bad;
    uint8_t *d = load(stream, &n), *a = load(atom, &an);
    ald_env env = { input_ended, host_frame, 0 };
    ald *A = ald_create(&env);
    dec_if x = { ai_info, ai_feed, ai_decode, A };
    static size_t poff[1 << 16];
    uint32_t flen = be(a + 12, 4);
    int rc;
    load_wav(wav);
    got[0] = malloc(sizeof(float) * (ref_n + 70000)); got[1] = malloc(sizeof(float) * (ref_n + 70000));
    for (p = 0; p < n; p += be(d + p + 3, 4)) poff[np++] = p;
    poff[np] = n;
    printf("  %s: %zu packets, frame length %u, %zu samples, %u ch, %u bit\n", stream, np, flen, ref_n, ref_ch, ref_bits);
    /* 1. whole stream */
    CHECK(ald_open(A, a, (uint32_t)an, 0) == 0, "ald_open");
    rc = run(&x, d, n, 1, ref_n + 70000);
    bad = cmp(0, 0, ref_n);
    CHECK(rc == 0 && got_n == ref_n && !bad, "whole stream: rc %d, %zu of %zu, %zu differ", rc, got_n, ref_n, bad);
    printf("    whole stream: %zu samples bit-exact\n", got_n);
    /* 2. from a packet in the middle */
    k = np / 3;
    ald_open(A, a, (uint32_t)an, k * flen);
    rc = run(&x, d + poff[k], n - poff[k], 4, ref_n + 70000);
    bad = cmp(0, k * flen, ref_n - k * flen);
    CHECK(rc == 0 && got_n == ref_n - k * flen && !bad, "from packet %zu: rc %d, %zu samples, %zu differ", k, rc, got_n, bad);
    printf("    from packet %zu: bit-exact\n", k);
    /* 3. a broken header: that packet dropped by the resync */
    if (np >= 4) {
        uint8_t *e = malloc(n);
        size_t m = np / 2;
        memcpy(e, d, n);
        e[poff[m] + 1] = 0x00;
        ald_open(A, a, (uint32_t)an, 0);
        rc = run(&x, e, n, 6, ref_n + 70000);
        bad = cmp(0, 0, m * flen) + cmp(m * flen, (m + 1) * flen, ref_n - (m + 1) * flen);
        CHECK(rc == 0 && got_n == ref_n - flen && !bad, "broken header %zu: rc %d, %zu samples, %zu differ", m, rc, got_n, bad);
        printf("    broken header of packet %zu: dropped, the rest bit-exact (%u resyncs)\n", m, ald_get_stats(A)->resyncs);
        free(e);
    }
    /* 4. cut inside a packet */
    {
        size_t m = np / 2;
        ald_open(A, a, (uint32_t)an, 0);
        rc = run(&x, d, poff[m] + 20, 8, ref_n + 70000);
        bad = cmp(0, 0, m * flen);
        CHECK(rc == 0 && got_n == m * flen && !bad, "cut in packet %zu: rc %d, %zu samples, %zu differ", m, rc, got_n, bad);
        printf("    cut inside packet %zu: ends after packet %zu, bit-exact\n", m, m - 1);
    }
    /* 5. a cookie this decoder does not play (20-bit) is refused at the open */
    {
        uint8_t c2[40];
        memcpy(c2, a, an);
        c2[17] = 20;
        CHECK(ald_open(A, c2, (uint32_t)an, 0) != 0, "a 20-bit atom accepted");
    }
    return 0;
}

/* the frames of a FLAC file (offset, first sample, samples), one per line: the verifier's expectations */
static int frames(const char *file)
{
    size_t n, p = 4;
    uint8_t *d = load(file, &n), si[34];
    struct lld_frame f;
    static float t0[LLD_CAP], t1[LLD_CAP];
    for (;;) {
        uint8_t h = d[p];
        uint32_t l = be(d + p + 1, 3);
        if ((h & 0x7f) == 0) memcpy(si, d + p + 4, 34);
        p += 4 + l;
        if (h & 0x80) break;
    }
    memset(&f, 0, sizeof f);
    f.codec = LLD_FLAC; f.cfg_len = 34; memcpy(f.cfg, si, 34); f.hint = LLD_CAP; f.out0 = t0; f.out1 = t1;
    while (p < n) {
        f.in = d + p; f.in_len = (uint32_t)(n - p < LLD_IN_MAX ? n - p : LLD_IN_MAX);
        host_frame(0, &f);
        if (f.status) return 1;
        printf("%zu %llu %u\n", p, (unsigned long long)f.first, f.samples);
        p += f.consumed;
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "frames"))
        return frames(argv[2]);
    if (argc == 4 && !strcmp(argv[1], "flac"))
        test_flac(argv[2], argv[3]);
    else if (argc == 5 && !strcmp(argv[1], "alac"))
        test_alac(argv[2], argv[3], argv[4]);
    else {
        fprintf(stderr, "usage: test_lldec flac <file.flac> <ref.wav> | alac <stream> <atom> <ref.wav>\n");
        return 2;
    }
    printf("%s\n", fails ? "RESULT: FAIL" : "RESULT: OK");
    return fails ? 1 : 0;
}
