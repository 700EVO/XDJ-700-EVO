/* test_vfile.c <file.flac>... : src/cpudec/vfile.c on the host with a stdio-backed vf_io.
 * Reference: the same FLAC decoded front to back with libFLAC into big-endian PCM.  Checks per file: the AIFF
 * header, a sequential read in odd-sized pieces, 2000 random reads, reverse-play chunks (0x2800 B from the end),
 * the engine's probe pattern (0x800 at 0, ftell, +0x7f0 CUR, 0x800), and that the real file is never read past
 * its end.  Prints the decoder statistics.  A refused file (rate / depth / channels the 700 does not play) is
 * reported as such and must be one of the files named after "--refuse".
 * test_vfile --cases [--pcm]: the open verdicts (see cases() below). */
#include "vfile.h"
#include "FLAC/stream_decoder.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static FILE *files[8];
static int bad_ctx;
static int h_read(void *buf, uint32_t n, int f, int ctx) {
    if (ctx != 0x1234) bad_ctx++;
    return (int)fread(buf, 1, n, files[f]);
}
static int h_seek(int f, uint32_t off, int ctx) { if (ctx != 0x1234) bad_ctx++; return fseek(files[f], off, SEEK_SET); }
static int h_len(int f, uint32_t *len, int ctx) {
    long p = ftell(files[f]); (void)ctx;
    fseek(files[f], 0, SEEK_END); *len = (uint32_t)ftell(files[f]); fseek(files[f], p, SEEK_SET); return 0;
}
static const vf_io hio = { h_read, h_seek, h_len };

/* reference decode */
static uint8_t *ref; static size_t ref_n, ref_cap; static unsigned r_bps, r_ch;
static FLAC__StreamDecoderWriteStatus r_wr(const FLAC__StreamDecoder *d, const FLAC__Frame *fr, const FLAC__int32 *const b[], void *u) {
    uint32_t i; unsigned c; (void)d; (void)u;
    r_bps = fr->header.bits_per_sample; r_ch = fr->header.channels;
    size_t need = ref_n + (size_t)fr->header.blocksize * r_ch * 2;
    if (need > ref_cap) { ref_cap = need * 2; ref = realloc(ref, ref_cap); }
    for (i = 0; i < fr->header.blocksize; i++) for (c = 0; c < r_ch; c++) {
        int32_t s = b[c][i];
        if (r_bps == 24) s = vf_to16(s, (uint32_t)fr->header.number.sample_number + i, c);
        ref[ref_n++] = (uint8_t)(s >> 8); ref[ref_n++] = (uint8_t)s;
    }
    return FLAC__STREAM_DECODER_WRITE_STATUS_CONTINUE;
}
static void r_er(const FLAC__StreamDecoder *d, FLAC__StreamDecoderErrorStatus s, void *u) { (void)d; (void)s; (void)u; }

static uint32_t rnd = 12345;
static uint32_t rn(void) { rnd = rnd * 1103515245u + 12345u; return rnd >> 8; }

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("  FAIL " __VA_ARGS__); printf("\n"); } } while (0)

static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

/* ------------------------------------------------------------------ --cases [--pcm]: vf_open_ex's verdicts
 * on files built here, read through a memory vf_io (mem_fail: the byte offset from which a read fails -
 * returns 0, as the 700's vfs does on an error).  The PCM verdicts follow route B's own WAV / AIF parsers: what they
 * reject passes (the engine reports it unplayable, as the MK2), a 24-bit file they would stream raw that vfile does not
 * convert is refused (wide); vfs read errors are refused (io_err); lossless: a FLAC open that has no memory for the first
 * frame is refused (nomem, hostmem.c's budget), never opened to fail the first read; --pcm (vfile.c without
 * CD_LOSSLESS): a FLAC is refused (nodec).  24-bit AIFC NONE / twos / in24 / sowt are converted: their
 * whole virtual file is checked against the source bytes (aif_content). */
extern size_t hm_used, hm_limit;
static uint8_t mem[1 << 20];
static uint32_t mem_len, mem_pos, mem_fail;
static int m_read(void *buf, uint32_t n, int f, int ctx) {
    (void)f; (void)ctx;
    if (mem_pos >= mem_fail || mem_pos >= mem_len) return 0;
    if (n > mem_fail - mem_pos) n = mem_fail - mem_pos;
    if (n > mem_len - mem_pos) n = mem_len - mem_pos;
    memcpy(buf, mem + mem_pos, n); mem_pos += n; return (int)n;
}
static int m_seek(int f, uint32_t off, int ctx) { (void)f; (void)ctx; if (off > mem_len) return -1; mem_pos = off; return 0; }
static int m_len(int f, uint32_t *len, int ctx) { (void)f; (void)ctx; *len = mem_len; return 0; }
static const vf_io mio = { m_read, m_seek, m_len };

static void pb16(uint8_t *p, uint32_t x) { p[0] = (uint8_t)(x >> 8); p[1] = (uint8_t)x; }
static void pb32(uint8_t *p, uint32_t x) { pb16(p, x >> 16); pb16(p + 2, x); }
static void pl16(uint8_t *p, uint32_t x) { p[0] = (uint8_t)x; p[1] = (uint8_t)(x >> 8); }
static void pl32(uint8_t *p, uint32_t x) { pl16(p, x); pl16(p + 2, x >> 16); }
static uint32_t put(const void *d, uint32_t n) { memcpy(mem + mem_len, d, n); mem_len += n; return mem_len - n; }
static uint32_t zeros(uint32_t n) { memset(mem + mem_len, 0, n); mem_len += n; return mem_len - n; }
static uint32_t pattern(uint32_t n) { uint32_t i, a = mem_len; for (i = 0; i < n; i++) mem[mem_len++] = (uint8_t)(i * 37 + 11); return a; }

/* WAV: tag (0xfffe + sub = EXTENSIBLE), data bytes (UINT32_MAX = no data chunk), extra chunk before the data */
static void mk_wav(unsigned tag, unsigned sub, unsigned ch, uint32_t rate, unsigned bits, unsigned align, uint32_t data,
                   const char *extra, uint32_t extra_len)
{
    uint8_t h[64];
    uint32_t fl = tag == 0xfffe ? 40 : 16;
    mem_len = 0; mem_fail = 0xffffffffu;
    put("RIFF\0\0\0\0WAVEfmt ", 16);
    pl32(h, fl); pl16(h + 4, tag); pl16(h + 6, ch); pl32(h + 8, rate); pl32(h + 12, rate * align); pl16(h + 16, align);
    pl16(h + 18, bits);
    if (tag == 0xfffe) { memset(h + 20, 0, 24); pl16(h + 20, 22); pl16(h + 22, bits); pl16(h + 28, sub); }
    put(h, 4 + fl);
    if (extra) { put(extra, 4); pl32(h, extra_len); put(h, 4); zeros(extra_len); }
    if (data != 0xffffffffu) { put("data", 4); pl32(h, data); put(h, 4); pattern(data); }
    pl32(mem + 4, mem_len - 8);
}

/* AIFF / AIFC: comp 0 = an AIFF (COMM 18), else an AIFC with that compression (COMM 24); comm_in_aiff: that COMM in an
 * AIFF form; aif_data: where the samples start */
static uint32_t aif_data;
static void mk_aif(const char *comp, int comm_in_aiff, unsigned ch, uint32_t rate, unsigned bits, uint32_t frames)
{
    uint8_t h[32];
    uint32_t e = 0, n = frames * ch * ((bits + 7) / 8);
    mem_len = 0; mem_fail = 0xffffffffu;
    put("FORM\0\0\0\0", 8);
    put(comp && !comm_in_aiff ? "AIFC" : "AIFF", 4);
    if (comp && !comm_in_aiff) { put("FVER", 4); pb32(h, 4); pb32(h + 4, 0xa2805140); put(h, 8); }
    while (rate >> (e + 1)) e++;
    put("COMM", 4); pb32(h, comp ? 24 : 18); put(h, 4);
    pb16(h, ch); pb32(h + 2, frames); pb16(h + 6, bits); pb16(h + 8, rate ? 16383 + e : 0); pb32(h + 10, rate << (31 - e));
    pb32(h + 14, 0);
    put(h, 18);
    if (comp) { put(comp, 4); zeros(2); }
    put("SSND", 4); pb32(h, 8 + n); put(h, 4); zeros(8); aif_data = pattern(n);
    if (n & 1) zeros(1);
    pb32(mem + 4, mem_len - 8);
}

/* a FLAC: verbatim subframes, 16 bit, 48 kHz, ch channels, `frames` blocks of 4096 */
static uint32_t bw_acc; static int bw_bits;
static void bw(uint32_t v, int n) {
    while (n--) { bw_acc = bw_acc << 1 | ((v >> n) & 1); if (++bw_bits == 8) { mem[mem_len++] = (uint8_t)bw_acc; bw_acc = 0; bw_bits = 0; } }
}
static uint8_t crc8(const uint8_t *p, uint32_t n) {
    uint8_t c = 0; int i;
    while (n--) { c ^= *p++; for (i = 0; i < 8; i++) c = (uint8_t)(c & 0x80 ? (c << 1) ^ 0x07 : c << 1); }
    return c;
}
static uint16_t crc16(const uint8_t *p, uint32_t n) {
    uint16_t c = 0; int i;
    while (n--) { c ^= (uint16_t)(*p++ << 8); for (i = 0; i < 8; i++) c = (uint16_t)(c & 0x8000 ? (c << 1) ^ 0x8005 : c << 1); }
    return c;
}
static void mk_flac(unsigned ch, uint32_t frames)
{
    uint32_t f, i, c, a;
    mem_len = 0; mem_fail = 0xffffffffu; bw_acc = 0; bw_bits = 0;
    put("fLaC\x80\0\0\x22", 8);
    bw(4096, 16); bw(4096, 16); bw(0, 24); bw(0, 24); bw(48000, 20); bw(ch - 1, 3); bw(15, 5);
    bw(0, 4); bw(frames * 4096, 32); for (i = 0; i < 4; i++) bw(0, 32);
    for (f = 0; f < frames; f++) {
        a = mem_len;
        bw(0xfff8, 16); bw(0xca, 8); bw((ch - 1) << 4 | 4 << 1, 8); bw(f, 8);
        bw(crc8(mem + a, mem_len - a), 8);
        for (c = 0; c < ch; c++) {
            bw(0x02, 8);
            for (i = 0; i < 4096; i++) bw((uint32_t)(((f * 4096 + i) * 7 + c * 13) % 997 * 61 - 30000) & 0xffff, 16);
        }
        while (bw_bits) bw(0, 1);
        bw(crc16(mem + a, mem_len - a), 16);
    }
}

static int verdict(const char *label, int want, uint32_t *ctr)
{
    vf *v = 0;
    uint32_t c0 = ctr ? *ctr : 0, fl0 = vf_st.failed;
    int r = vf_open_ex(2, 0x1234, 0, &v);
    CHECK(r == want, "%s: verdict %d, want %d", label, r, want);
    if (want == VF_REFUSE)
        CHECK(ctr && *ctr == c0 + 1 && vf_st.failed == fl0 + 1, "%s: reason / failed not counted", label);
    if (r == VF_OK) {
        uint8_t b[64];
        CHECK(vf_read(v, b, 64, 0x1234) == 64, "%s: no first read", label);
        vf_close(v);
    }
    CHECK(vf_find(2) == 0, "%s: a slot left open", label);
    return r;
}

/* a converted 24-bit AIF (mk_aif): the whole virtual file against the source bytes - a plain AIFF (COMM 18, 16 bit,
 * the frames, the rate's exponent), the samples vf_to16 of the 3-byte source samples read big-endian (AIFF, AIFC NONE /
 * twos / in24) or little-endian (le: AIFC sowt), sequential in odd pieces and 300 random reads, nothing past the end */
static void aif_content(const char *label, unsigned ch, uint32_t rate, uint32_t frames, int le)
{
    static uint8_t img[1 << 16];
    vf *v = 0;
    uint8_t want[54];
    uint32_t size = 54 + frames * ch * 2 + (frames * ch * 2 & 1), i, c, p = 0, e = 0, bad = 0;
    int r = vf_open_ex(2, 0x1234, 0, &v);
    CHECK(r == VF_OK && v, "%s: content: verdict %d", label, r);
    if (r != VF_OK || !v)
        return;
    CHECK(vf_size(v) == size && size <= sizeof img, "%s: size %u, want %u", label, vf_size(v), size);
    while (rate >> (e + 1)) e++;
    memcpy(want, "FORM", 4); pb32(want + 4, size - 8); memcpy(want + 8, "AIFFCOMM", 8); pb32(want + 16, 18);
    pb16(want + 20, ch); pb32(want + 22, frames); pb16(want + 26, 16); pb16(want + 28, 16383 + e);
    pb32(want + 30, rate << (31 - e)); pb32(want + 34, 0); memcpy(want + 38, "SSND", 4); pb32(want + 42, 8 + frames * ch * 2);
    pb32(want + 46, 0); pb32(want + 50, 0);
    while (p < size) {
        int n = vf_read(v, img + p, 1 + rn() % 3001, 0x1234);
        if (n <= 0) break;
        p += (uint32_t)n;
    }
    CHECK(p == size && vf_read(v, img, 16, 0x1234) == 0, "%s: content: read %u of %u", label, p, size);
    CHECK(!memcmp(img, want, 54), "%s: content: header", label);
    for (i = 0; i < frames; i++)
        for (c = 0; c < ch; c++) {
            const uint8_t *q = mem + aif_data + (i * ch + c) * 3;
            int32_t x = le ? (int32_t)((uint32_t)q[2] << 24 | (uint32_t)q[1] << 16 | (uint32_t)q[0] << 8) >> 8
                           : (int32_t)((uint32_t)q[0] << 24 | (uint32_t)q[1] << 16 | (uint32_t)q[2] << 8) >> 8;
            int32_t y = vf_to16(x, i, c);
            const uint8_t *o = img + 54 + (i * ch + c) * 2;
            if (o[0] != (uint8_t)(y >> 8) || o[1] != (uint8_t)y) bad++;
        }
    CHECK(!bad, "%s: content: %u samples differ", label, bad);
    for (i = 0, bad = 0; i < 300; i++) {
        uint8_t t[600];
        uint32_t q = rn() % size, n = 1 + rn() % sizeof t;
        if (n > size - q) n = size - q;
        if (vf_seek(v, (int32_t)q, 0) || vf_read(v, t, n, 0x1234) != (int)n || memcmp(t, img + q, n)) bad++;
    }
    CHECK(!bad, "%s: content: %u random reads differ", label, bad);
    vf_close(v);
    CHECK(vf_find(2) == 0, "%s: content: a slot left open", label);
}

static int cases(int pcm)
{
    static const struct { unsigned tag, sub, ch, rate, bits, align; uint32_t data; const char *extra; int want; const char *label; } W[] = {
        {1, 0, 2, 44100, 24, 6, 6000, 0, VF_OK, "24-bit WAV"},
        {0xfffe, 1, 1, 48000, 24, 3, 3000, 0, VF_OK, "24-bit EXTENSIBLE PCM"},
        {1, 0, 2, 44100, 16, 4, 4000, 0, VF_PASS, "16-bit WAV"},
        {1, 0, 1, 44100, 8, 1, 1000, 0, VF_PASS, "8-bit WAV"},
        {3, 0, 2, 44100, 32, 8, 8000, 0, VF_PASS, "float WAV"},
        {1, 0, 6, 44100, 24, 18, 18000, 0, VF_PASS, "24-bit WAV 6 channels"},
        {1, 0, 2, 44100, 32, 8, 8000, 0, VF_PASS, "32-bit integer WAV"},
        {0xfffe, 1, 2, 44100, 32, 8, 8000, 0, VF_PASS, "24-in-32 EXTENSIBLE"},
        {0xfffe, 1, 2, 44100, 24, 8, 8000, 0, VF_PASS, "24-bit EXTENSIBLE align 8"},
        {1, 0, 2, 44100, 20, 6, 6000, 0, VF_PASS, "20-bit WAV"},
        {1, 0, 2, 96000, 24, 6, 6000, 0, VF_PASS, "24-bit WAV 96 kHz"},
        {1, 0, 2, 0, 24, 6, 6000, 0, VF_PASS, "24-bit WAV rate 0"},
        {1, 0, 2, 44100, 24, 8, 8000, 0, VF_REFUSE, "24-bit WAV align 8"},
        {1, 0, 0, 44100, 24, 0, 600, 0, VF_REFUSE, "24-bit WAV 0 channels"},
        {1, 0, 2, 44100, 24, 6, 0, 0, VF_REFUSE, "24-bit WAV empty data"},
    };
    static const struct { const char *comp; int in_aiff; unsigned ch, rate, bits; uint32_t frames; int want; const char *label; } A[] = {
        {0, 0, 2, 48000, 24, 1000, VF_OK, "24-bit AIFF"},
        {"NONE", 0, 1, 44100, 24, 1000, VF_OK, "24-bit AIFC NONE"},
        {0, 0, 2, 48000, 16, 1000, VF_PASS, "16-bit AIFF"},
        {0, 0, 2, 48000, 20, 1000, VF_PASS, "20-bit AIFF"},
        {0, 0, 6, 48000, 24, 1000, VF_PASS, "24-bit AIFF 6 channels"},
        {0, 0, 2, 88200, 24, 1000, VF_PASS, "24-bit AIFF 88.2 kHz"},
        {"fl32", 0, 2, 48000, 24, 1000, VF_PASS, "24-bit AIFC fl32"},
        {"NONE", 1, 2, 48000, 24, 1000, VF_PASS, "24-bit AIFF with COMM 24"},
        {"sowt", 0, 2, 48000, 24, 1000, VF_OK, "24-bit AIFC sowt"},
        {"in24", 0, 2, 48000, 24, 1000, VF_OK, "24-bit AIFC in24"},
        {"twos", 0, 2, 48000, 24, 1000, VF_OK, "24-bit AIFC twos"},
        {"sowt", 0, 2, 44100, 16, 1000, VF_PASS, "16-bit AIFC sowt"},
        {"twos", 0, 2, 44100, 16, 1000, VF_PASS, "16-bit AIFC twos"},
        {"sowt", 0, 2, 96000, 24, 1000, VF_PASS, "24-bit AIFC sowt 96 kHz"},
        {"sowt", 0, 6, 48000, 24, 1000, VF_PASS, "24-bit AIFC sowt 6 channels"},
        {"sowt", 1, 2, 48000, 24, 1000, VF_PASS, "24-bit AIFF with a sowt COMM 24"},
        {"sowt", 0, 2, 48000, 24, 0, VF_REFUSE, "24-bit AIFC sowt 0 frames"},
        {0, 0, 2, 48000, 24, 0, VF_REFUSE, "24-bit AIFF 0 frames"},
    };
    unsigned i;
    vf_setup(&mio);
    memset(&vf_st, 0, sizeof vf_st);
    for (i = 0; i < sizeof W / sizeof *W; i++) {
        mk_wav(W[i].tag, W[i].sub, W[i].ch, W[i].rate, W[i].bits, W[i].align, W[i].data, W[i].extra, 0);
        verdict(W[i].label, W[i].want, &vf_st.wide);
    }
    for (i = 0; i < sizeof A / sizeof *A; i++) {
        mk_aif(A[i].comp, A[i].in_aiff, A[i].ch, A[i].rate, A[i].bits, A[i].frames);
        verdict(A[i].label, A[i].want, &vf_st.wide);
    }
    {                                                               /* the converted AIFs, byte for byte */
        static const struct { const char *comp; unsigned ch, rate; uint32_t frames; int le; } C[] = {
            {0, 2, 48000, 3001, 0}, {"NONE", 1, 44100, 4097, 0}, {"twos", 2, 44100, 3001, 0},
            {"in24", 1, 48000, 5003, 0}, {"sowt", 2, 48000, 3001, 1}, {"sowt", 1, 44100, 4097, 1},
        };
        for (i = 0; i < sizeof C / sizeof *C; i++) {
            char l[64];
            snprintf(l, sizeof l, "24-bit %s %s %u Hz, %u frames", C[i].comp ? "AIFC" : "AIFF", C[i].comp ? C[i].comp : "",
                     C[i].rate, C[i].frames);
            mk_aif(C[i].comp, 0, C[i].ch, C[i].rate, 24, C[i].frames);
            aif_content(l, C[i].ch, C[i].rate, C[i].frames, C[i].le);
        }
        printf("24-bit AIFF / AIFC NONE / twos / in24 / sowt: %u whole files converted as their source bytes\n",
               (unsigned)(sizeof C / sizeof *C));
    }
    mk_wav(1, 0, 2, 44100, 24, 6, 0xffffffffu, "LIST", 16);         /* no data chunk */
    verdict("24-bit WAV, no data chunk", VF_REFUSE, &vf_st.wide);
    mk_wav(1, 0, 2, 44100, 24, 6, 6000, "LIST", 5000);              /* LIST cut off by the end, before the samples */
    mem_len -= 6000 + 8 + 4000;
    verdict("24-bit WAV, cut off before the samples", VF_REFUSE, &vf_st.wide);
    mem_len = 0;                                                     /* fmt cut off: no fmt -> the engine's verdict */
    put("RIFF\x22\0\0\0WAVELIST\x08\0\0\0", 20); zeros(8); put("fmt \x10\0\0\0", 8); zeros(6);
    verdict("WAV, fmt cut off by the end of the file", VF_PASS, 0);
    mem_len = 0;
    put("FORM\0\0\0\x22" "AIFFNAME\0\0\0\x0a", 20); zeros(10); put("COMM\0\0\0\x12", 8); zeros(4);
    verdict("AIFF, COMM cut off by the end of the file", VF_PASS, 0);
    /* vfs read errors */
    mk_wav(1, 0, 2, 44100, 16, 4, 4000, 0, 0); mem_fail = 0;
    verdict("16-bit WAV, read error in the magic", VF_REFUSE, &vf_st.io_err);
    mk_wav(1, 0, 2, 44100, 24, 6, 6000, 0, 0); mem_fail = 20;
    verdict("24-bit WAV, read error in fmt", VF_REFUSE, &vf_st.io_err);
    mk_aif(0, 0, 2, 48000, 24, 1000); mem_fail = 6;
    verdict("24-bit AIFF, short magic read", VF_REFUSE, &vf_st.io_err);
    /* FLAC */
    mk_flac(2, 3);
    if (pcm) {
        verdict("FLAC (no decoder)", VF_REFUSE, &vf_st.nodec);
    } else {
        uint32_t x, refused = 0, opened = 0;
        verdict("FLAC", VF_OK, 0);
        mem_fail = 20;
        verdict("FLAC, read error in STREAMINFO", VF_REFUSE, &vf_st.io_err);
        mem_fail = 52;
        verdict("FLAC, read error in the first frame", VF_REFUSE, &vf_st.io_err);
        mem_fail = 0xffffffffu;
        for (x = 0; x < 0x40000; x += 0x2000) {                     /* the memory left for the open: 0 .. 256 KB */
            vf *v = 0;
            uint32_t nm = vf_st.nomem;
            int r;
            hm_limit = hm_used + x + 1;
            r = vf_open_ex(2, 0x1234, 0, &v);
            if (r == VF_OK) {
                uint8_t b[0x2000];
                CHECK(vf_read(v, b, sizeof b, 0x1234) == (int)sizeof b, "FLAC with %u KB: opened, first read failed", x >> 10);
                vf_close(v);
                opened++;
            } else {
                CHECK(r == VF_REFUSE && vf_st.nomem == nm + 1, "FLAC with %u KB: verdict %d without nomem", x >> 10, r);
                refused++;
            }
            hm_limit = 0;
        }
        CHECK(refused && opened, "FLAC memory sweep: refused %u opened %u", refused, opened);
        printf("FLAC with 0..%u KB for the open: %u refused (nomem), %u opened and read\n", 0x3e000 >> 10, refused, opened);
    }
    mk_wav(1, 0, 2, 44100, 24, 6, 6000, 0, 0);                      /* 24-bit PCM: no memory */
    hm_limit = hm_used + 1000;
    verdict("24-bit WAV, no memory", VF_REFUSE, &vf_st.nomem);
    hm_limit = 0;
    printf("cases (%s): %u WAV + %u AIFF verdicts, cut-off chunks, read errors, %s, no memory\n",
           pcm ? "PCM only" : "lossless", (unsigned)(sizeof W / sizeof *W), (unsigned)(sizeof A / sizeof *A),
           pcm ? "FLAC refused (nodec)" : "FLAC open / read errors / first-frame memory");
    printf("RESULT: %s (%d failures)\n", fails ? "FAIL" : "OK", fails);
    return fails != 0;
}

/* a 24-bit AIFC 'sowt': CoreAudio reads 'sowt' as 16-bit little-endian whatever COMM's sample size says,
 * the engine (route B's AIF parser) as COMM's 24 bit, little-endian - vfile converts it that way.  So afconvert gets
 * the same file as an AIFC 'in24': compression type changed, each 3-byte sample in SSND byte-swapped
 * (/tmp/cpudec_sowt.aif).  -> 1 if it wrote that copy */
static int sowt_as_in24(const char *path)
{
    FILE *f = fopen(path, "rb");
    long n, o = 12;
    uint8_t *d;
    uint32_t bits = 0, ssnd = 0, ssz = 0, i;
    int sowt = 0;
    if (!f) return 0;
    fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET);
    d = malloc((size_t)n);
    if (n < 12 || fread(d, 1, (size_t)n, f) != (size_t)n || memcmp(d, "FORM", 4) || memcmp(d + 8, "AIFC", 4)) {
        fclose(f); free(d); return 0;
    }
    fclose(f);
    while (o + 8 <= n) {
        uint32_t cl = be32(d + o + 4);
        if (!memcmp(d + o, "COMM", 4) && cl >= 22 && o + 8 + 22 <= n) {
            bits = (uint32_t)d[o + 14] << 8 | d[o + 15];
            if (!memcmp(d + o + 26, "sowt", 4)) { sowt = 1; memcpy(d + o + 26, "in24", 4); }
        }
        if (!memcmp(d + o, "SSND", 4) && o + 16 <= n) {
            ssnd = (uint32_t)o + 16 + be32(d + o + 8);
            ssz = cl - 8 - be32(d + o + 8);
        }
        o += 8 + (long)cl + (cl & 1);
    }
    if (!sowt || bits != 24 || !ssnd || ssnd + ssz > (uint32_t)n) { free(d); return 0; }
    for (i = 0; i + 3 <= ssz; i += 3) { uint8_t t = d[ssnd + i]; d[ssnd + i] = d[ssnd + i + 2]; d[ssnd + i + 2] = t; }
    f = fopen("/tmp/cpudec_sowt.aif", "wb");
    if (f) { fwrite(d, 1, (size_t)n, f); fclose(f); }
    free(d);
    return f != 0;
}

int main(int argc, char **argv)
{
    int a, refuse = 0;
    if (argc >= 2 && !strcmp(argv[1], "--cases"))
        return cases(argc >= 3 && !strcmp(argv[2], "--pcm"));
    vf_setup(&hio);
    if (argc == 4 && !strcmp(argv[1], "--dump")) {     /* --dump <file.flac> <out.aif>: the virtual file as a file */
        FILE *o = fopen(argv[3], "wb");
        uint8_t *buf = malloc(0x10000);
        int r;
        files[1] = fopen(argv[2], "rb");
        vf *v = files[1] ? vf_open(1, 0x1234, 1) : 0;
        if (!v || !o) { printf("cannot dump %s\n", argv[2]); return 1; }
        while ((r = vf_read(v, buf, 0x10000, 0x1234)) > 0) fwrite(buf, 1, (size_t)r, o);
        fclose(o);
        printf("%s: %u bytes\n", argv[3], vf_size(v));
        return 0;
    }
    for (a = 1; a < argc; a++) {
        if (!strcmp(argv[a], "--refuse")) { refuse = 1; continue; }
        const char *path = argv[a];
        FILE *fp = fopen(path, "rb");
        if (!fp) { printf("%s: cannot open\n", path); fails++; continue; }
        files[1] = fp;
        memset(&vf_st, 0, sizeof vf_st);
        vf *v = vf_open(1, 0x1234, 1);
        if (!v) {
            printf("%s: refused%s\n", path, refuse ? " (expected)" : "");
            if (!refuse) fails++;
            fclose(fp); continue;
        }
        CHECK(!refuse, "%s: taken but listed as refused", path);
        /* reference: FLAC - libFLAC front to back; .m4a (ALAC), .aif / .wav (24 bit) - macOS afconvert to a 32-bit
         * AIFF (an independent decoder / reader), its samples as vfile delivers them (16 bit as is, 24 bit through
         * vf_to16), in the virtual file's byte order (a WAV source stays a little-endian WAV) */
        ref_n = 0;
        uint8_t vh[4];
        vf_seek(v, 0, 0); vf_read(v, vh, 4, 0x1234); vf_seek(v, 0, 0);
        int wav = !memcmp(vh, "RIFF", 4);
        uint32_t hl = wav ? 44 : 54;
        if (strstr(path, ".m4a") || strstr(path, ".aif") || strstr(path, ".wav")) {
            char cmd[1024], tmpf[] = "/tmp/cpudec_ref.aif";
            const char *src_path = sowt_as_in24(path) ? "/tmp/cpudec_sowt.aif" : path;
            snprintf(cmd, sizeof cmd, "afconvert -f AIFF -d BEI32 '%s' %s", src_path, tmpf);
            if (system(cmd) != 0) { printf("%s: afconvert failed\n", path); fails++; fclose(fp); continue; }
            FILE *rf = fopen(tmpf, "rb");
            fseek(rf, 0, SEEK_END); long rl = ftell(rf); fseek(rf, 0, SEEK_SET);
            uint8_t *rb = malloc((size_t)rl); fread(rb, 1, (size_t)rl, rf); fclose(rf);
            long o = 12; uint32_t nch = 0, src = vf_src_bits(v);
            while (o + 8 <= rl) {
                uint32_t cl = be32(rb + o + 4);
                if (!memcmp(rb + o, "COMM", 4)) nch = rb[o + 8] << 8 | rb[o + 9];
                if (!memcmp(rb + o, "SSND", 4)) {
                    const uint8_t *q = rb + o + 16;
                    uint32_t nfr = (cl - 8) / (4 * nch), i, c;
                    ref_cap = (size_t)nfr * nch * 2; ref = realloc(ref, ref_cap);
                    for (i = 0; i < nfr; i++) for (c = 0; c < nch; c++, q += 4) {
                        int32_t x = (int32_t)be32(q);
                        int32_t y = src == 24 ? vf_to16(x >> 8, i, c) : x >> 16;
                        if (wav) { ref[ref_n++] = (uint8_t)y; ref[ref_n++] = (uint8_t)(y >> 8); }
                        else { ref[ref_n++] = (uint8_t)(y >> 8); ref[ref_n++] = (uint8_t)y; }
                    }
                }
                o += 8 + cl + (cl & 1);
            }
            free(rb);
        } else {
        FLAC__StreamDecoder *d = FLAC__stream_decoder_new();
        FLAC__stream_decoder_init_file(d, path, r_wr, 0, r_er, 0);
        FLAC__stream_decoder_process_until_end_of_stream(d);
        FLAC__stream_decoder_delete(d);
        }
        uint32_t size = vf_size(v);
        uint8_t *img = malloc(size), hdr[54];
        /* header */
        CHECK(vf_seek(v, 0, 0) == 0 && vf_read(v, hdr, hl, 0x1234) == (int)hl, "%s: header read", path);
        uint32_t frames, bps, ch;
        if (wav) {
            #define LE32(p) ((uint32_t)(p)[0] | (uint32_t)(p)[1] << 8 | (uint32_t)(p)[2] << 16 | (uint32_t)(p)[3] << 24)
            CHECK(!memcmp(hdr + 8, "WAVEfmt ", 8) && !memcmp(hdr + 36, "data", 4) && LE32(hdr + 16) == 16 &&
                  hdr[20] == 1 && hdr[21] == 0, "%s: WAV tags", path);
            CHECK(LE32(hdr + 4) == size - 8, "%s: RIFF size", path);
            ch = hdr[22]; bps = hdr[34]; frames = LE32(hdr + 40) / (ch * 2);
            CHECK(bps == 16 && LE32(hdr + 40) == ref_n && LE32(hdr + 28) == LE32(hdr + 24) * ch * 2, "%s: WAV fmt / data %u / %zu",
                  path, LE32(hdr + 40), ref_n);
        } else {
            CHECK(!memcmp(hdr, "FORM", 4) && !memcmp(hdr + 8, "AIFFCOMM", 8) && !memcmp(hdr + 38, "SSND", 4), "%s: tags", path);
            CHECK(be32(hdr + 4) == size - 8, "%s: FORM size", path);
            frames = be32(hdr + 22); bps = hdr[26] << 8 | hdr[27]; ch = hdr[20] << 8 | hdr[21];
            CHECK(bps == 16, "%s: AIFF depth %u", path, bps);
            CHECK(frames * ch * 2 == ref_n && be32(hdr + 42) == 8 + ref_n, "%s: lengths %u / %zu", path, frames * ch * 2, ref_n);
        }
        /* sequential, odd pieces */
        vf_seek(v, 0, 0);
        uint32_t p = 0;
        while (p < size) {
            uint32_t n = 1 + rn() % 7001;
            int r = vf_read(v, img + p, n, 0x1234);
            if (r <= 0) break;
            p += (uint32_t)r;
        }
        CHECK(p == size && vf_tell(v) == size, "%s: sequential %u of %u", path, p, size);
        CHECK(!memcmp(img + hl, ref, ref_n), "%s: sequential data differs", path);
        CHECK(!memcmp(img, hdr, hl), "%s: header differs on the second read", path);
        CHECK(vf_read(v, img, 16, 0x1234) == 0, "%s: read at the end", path);
        uint32_t seq_seeks = vf_st.seeks;
        /* random reads */
        uint8_t *tmp = malloc(0x10000);
        /* the dither: same place -> same value; the error of a 24 -> 16 sample stays within 1 LSB (+ rounding) */
        { int k, bad16 = 0;
          for (k = -8388608; k < 8388608; k += 977) {
              int32_t a1 = vf_to16(k, (uint32_t)k * 7u, 1), a2 = vf_to16(k, (uint32_t)k * 7u, 1);
              int32_t e = a1 * 256 - k;
              if (a1 != a2 || e > 512 || e < -512) bad16++;
          }
          CHECK(!bad16, "%s: vf_to16 %d samples off", path, bad16); }
        int i, bad = 0;
        for (i = 0; i < 2000; i++) {
            uint32_t q = rn() % size, n = 1 + rn() % 0x8000;
            if (q + n > size) n = size - q;
            vf_seek(v, (int32_t)q, 0);
            int r = vf_read(v, tmp, n, 0x1234);
            if (r != (int)n || memcmp(tmp, img + q, n)) bad++;
        }
        CHECK(!bad, "%s: %d of 2000 random reads differ", path, bad);
        /* reverse play: 0x2800 chunks from the end */
        uint32_t s0 = vf_st.seeks, rr0 = vf_st.real_reads, q = size, chunks = 0;
        bad = 0;
        while (q > hl) {
            uint32_t n = q - hl > 0x2800 ? 0x2800 : q - hl;
            q -= n;
            vf_seek(v, (int32_t)q, 0);
            if (vf_read(v, tmp, n, 0x1234) != (int)n || memcmp(tmp, img + q, n)) bad++;
            chunks++;
        }
        CHECK(!bad, "%s: %d reverse chunks differ", path, bad);
        uint32_t rev_seeks = vf_st.seeks - s0, rev_reads = vf_st.real_reads - rr0;
        /* cold reverse: a fresh open, a jump to 70 %, then 300 chunks backwards (the index knows only what decoding
         * from there teaches it: find_back steps from frame to frame) */
        vf_close(v);
        v = vf_open(1, 0x1234, 1);
        CHECK(v != 0, "%s: reopen", path);
        memset(&vf_st, 0, sizeof vf_st);
        q = hl + (uint32_t)((uint64_t)(size - hl) * 7 / 10) / 4 * 4;
        bad = 0; chunks = 0;
        while (q > hl && chunks < 300) {
            uint32_t n = q - hl > 0x2800 ? 0x2800 : q - hl;
            q -= n;
            vf_seek(v, (int32_t)q, 0);
            if (vf_read(v, tmp, n, 0x1234) != (int)n || memcmp(tmp, img + q, n)) bad++;
            chunks++;
        }
        CHECK(!bad, "%s: %d cold reverse chunks differ", path, bad);
        printf("  cold reverse %u chunks: libFLAC seeks %u, index jumps %u, found backwards %u, real reads %u (%u KB), "
               "frames %u\n", chunks, vf_st.seeks, vf_st.jumps, vf_st.backs, vf_st.real_reads, vf_st.real_bytes >> 10,
               vf_st.frames);
        /* the engine's probe */
        vf_seek(v, 0, 0);
        CHECK(vf_read(v, tmp, 0x800, 0x1234) == 0x800 && !memcmp(tmp, img, 0x800), "%s: probe 1", path);
        CHECK(vf_tell(v) == 0x800 && vf_seek(v, 0x7f0, 1) == 0 && vf_tell(v) == 0xff0, "%s: probe seek", path);
        CHECK(vf_read(v, tmp, 0x800, 0x1234) == 0x800 && !memcmp(tmp, img + 0xff0, 0x800), "%s: probe 2", path);
        CHECK(vf_seek(v, -1, 0) == -1 && vf_seek(v, 0, 2) == 0 && vf_tell(v) == size, "%s: seek bounds", path);
        printf("%s: %u Hz %u ch %u bit, %u frames, AIFF %u B; seq seeks %u, %u reverse chunks: %u seeks %u real reads; "
               "decoded frames %u, seek fails %u\n", path, 0, ch, bps, frames, size, seq_seeks, chunks, rev_seeks, rev_reads,
               vf_st.frames, vf_st.seek_fail);
        vf_close(v);
        CHECK(vf_find(1) == 0, "%s: slot not freed", path);
        free(img); free(tmp);
        fclose(fp);
    }
    CHECK(!bad_ctx, "the real file was read with another record (%d)", bad_ctx);
    printf("RESULT: %s (%d failures)\n", fails ? "FAIL" : "OK", fails);
    return fails != 0;
}
