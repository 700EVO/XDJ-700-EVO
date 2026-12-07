/* hooktest.c - the lossless pipeline (hooks in the 700 DSP program + the module) on the cdj-v12 C66x core (libc66x).
 * verify_lldsp.py builds and runs this.  The final app's DDR program is loaded at 0xc0000000 and the
 * module image at 0xc1f40000 (its .bss and stack full of garbage); the original engine routines the hooks call
 * (0xc00484d0 request receive, the AAC open / delete / info / feed / decode, the seek lookup) are native stubs that
 * count the call and return.  Each case drives the hooks the way the engine does: the request (hk_recv), the codec
 * select (hk_aac_open), then the AAC wrapper's loop - info, feed (input chunks of at most 8192 bytes in L2, the B14
 * input words set as the engine keeps them), decode (out pointers to two L2 buffers) - until the status says the end,
 * then a seek lookup.  Checked:
 *   - the output = the expected samples (the source WAV) bit-exact (float * 2^(bits-1));
 *   - the request rewritten as the engine's parser needs it (type 4; ALAC: the AAC words from the atom), B14+900 the
 *     module's handle, +716 zero; the stubs called exactly as expected (orig receive once, never the AAC routines);
 *   - around every hook call: L2 byte for byte as before except the request (receive), the two B14 words (open),
 *     the info / out buffers, the seek result words (lookup) and the 700 stack window below B15; shared RAM as before;
 *     SDRAM writes only inside the module's .bss / stack and the hooks' data;
 *   - B15 back on return; the hook returns to its caller;
 *   - inert cases: a broken module (CRC), another request type, a request the module refuses, a foreign handle -> the
 *     originals are called, nothing of the module's runs, the request stays as it was.
 * usage: hooktest <ddr.bin> <module.bin> <cases.bin> <hk_recv> <hk_aac_open> <hk_aac_delete> <hk_aac_info>
 *                 <hk_aac_feed> <hk_aac_decode> <hk_lookup> <hooks data lo> <hooks data hi> <module stack hi>
 * prints one line per case, "RESULT: OK" / "RESULT: FAIL n" */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "c66x.h"

#define L2B 0x11800000u
#define L2S 0x40000u
#define SHB 0x80000000u
#define SHS 0x20000u
#define SDB 0xc0000000u
#define SDS 0x2000000u
#define MODB 0xc1f40000u
#define RET 0xc0000000u                 /* the hook's return address (a stop hook) */
#define B15 0x11820000u
#define STKWIN 0x1000u
#define IN_STK(a) ((uint32_t)(a) - (B15 - STKWIN) < STKWIN + 8u)
#define REQ 0x11838100u
#define B14 0x11806900u
#define MP3H 0x11806c78u
#define SEEK 0x1182e920u
#define RATE (0x1182dde8u + 92u)
#define CHUNK 0x11808000u               /* the engine's input chunk (<= 8192 bytes) */
#define INFO 0x1180a000u
#define OUTP 0x1180a100u
#define OUT0 0x1180b000u
#define OUT1 (OUT0 + 1152u * 4u)

enum { F_PLANES = 1, F_MP3 = 2, F_KEEP = 4, F_BADCRC = 8, F_PASS = 16, F_REJECT = 32 };
enum { O_RECV, O_OPEN, O_DEL, O_INFO, O_FEED, O_DEC, O_LOOK, O_N };
static const uint32_t orig_at[O_N] = { 0xc00484d0u, 0xc004ae60u, 0xc0031ff0u, 0xc0032060u, 0xc0031fa8u, 0xc0032004u, 0xc003c8e0u };
static uint32_t n_orig[O_N];

static uint8_t l2[L2S], sh[SHS], *sd, l2pre[L2S], shpre[SHS];
static uint32_t al_lo[4], al_hi[4], nal, bad_sd, bad_sd_addr;
static int fails;

static uint8_t *host(uint32_t a)
{
    if (a - L2B < L2S) return l2 + (a - L2B);
    if (a - SHB < SHS) return sh + (a - SHB);
    if (a - SDB < SDS) return sd + (a - SDB);
    return NULL;
}
static uint32_t rd32(uint32_t a) { uint32_t v; memcpy(&v, host(a), 4); return v; }
static void wr32(uint32_t a, uint32_t v) { memcpy(host(a), &v, 4); }
static uint32_t bus_read(void *o, uint32_t a, unsigned s) { (void)o; fprintf(stderr, "bus read %08x/%u\n", a, s); fails++; return 0; }
static void bus_write(void *o, uint32_t a, uint32_t v, unsigned s) { (void)o; (void)v; fprintf(stderr, "bus write %08x/%u\n", a, s); fails++; }

static void watch(c66x_core *c, void *o, uint32_t a, uint32_t v, unsigned s)
{
    uint32_t i;
    int ok = 0;
    (void)c; (void)o; (void)v;
    if (a - SDB >= SDS) return;
    for (i = 0; i < nal; i++)
        if (a >= al_lo[i] && a + s <= al_hi[i]) ok = 1;
    if (!ok && !bad_sd++) bad_sd_addr = a;
}
static int hook_orig(c66x_core *c, void *o)
{
    n_orig[(uintptr_t)o]++;
    c66x_set_reg(c, 4, 0);                                 /* A4 = 0 */
    c66x_set_pc(c, c66x_get_reg(c, 32 + 3));
    return 0;
}
static int hook_ret(c66x_core *c, void *o) { (void)c; (void)o; return 1; }

static uint32_t rng = 1;
static uint32_t rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }
static uint8_t *readf(const char *p, long *n)
{
    FILE *f = fopen(p, "rb");
    uint8_t *d;
    if (!f) { perror(p); exit(2); }
    fseek(f, 0, SEEK_END); *n = ftell(f); fseek(f, 0, SEEK_SET);
    d = malloc(*n + 16);
    if (fread(d, 1, *n, f) != (size_t)*n) exit(2);
    fclose(f);
    return d;
}

static c66x_core *C;
static uint64_t cycles_total;
static uint32_t ck;                                       /* the case number (messages) */
#define CHECK(c, ...) do { if (!(c)) { fails++; nfail++; printf("  FAIL case %u: ", ck); printf(__VA_ARGS__); printf("\n"); } } while (0)
static int nfail;

/* L2 ranges a hook call may change (besides the stack window) */
static uint32_t ok_lo[8], ok_hi[8], nok;
static void allow_l2(uint32_t lo, uint32_t hi) { ok_lo[nok] = lo; ok_hi[nok++] = hi; }

/* one hook call: fn(a4, b4, a6, b6) -> A4 */
static uint32_t call(uint32_t fn, uint32_t a4, uint32_t b4, uint32_t a6, uint32_t b6, const char *what)
{
    uint32_t i, d = 0, first = 0;
    c66x_stats s0, s1;
    uint64_t ran;
    c66x_stop st;
    memcpy(l2pre, l2, L2S);
    memcpy(shpre, sh, SHS);
    bad_sd = 0;
    for (i = 0; i < 64; i++) c66x_set_reg(C, i, 0x5eed0000u + i);
    c66x_set_reg(C, 4, a4); c66x_set_reg(C, 32 + 4, b4); c66x_set_reg(C, 6, a6); c66x_set_reg(C, 32 + 6, b6);
    c66x_set_reg(C, 32 + 15, B15);
    c66x_set_reg(C, 32 + 3, RET);
    c66x_set_pc(C, fn);
    c66x_get_stats(C, &s0);
    do st = c66x_step(C, 4000000000ull, &ran); while (st == C66X_STOP_BUDGET);
    c66x_get_stats(C, &s1);
    cycles_total += s1.cycles - s0.cycles;
    CHECK(st == C66X_STOP_HOOK && c66x_get_pc(C) == RET, "%s: stop %d pc %08x trap %08x", what, st, c66x_get_pc(C), c66x_trap_pc(C));
    CHECK(c66x_get_reg(C, 32 + 15) == B15, "%s: B15 %08x on return", what, c66x_get_reg(C, 32 + 15));
    CHECK(!bad_sd, "%s: %u SDRAM writes outside the module's own / the hooks' data, first at %08x", what, bad_sd, bad_sd_addr);
    for (i = 0; i < L2S; i++)
        if (l2[i] != l2pre[i] && !IN_STK(L2B + i)) {
            uint32_t a = L2B + i, k, ok = 0;
            for (k = 0; k < nok; k++)
                if (a >= ok_lo[k] && a < ok_hi[k]) ok = 1;
            if (!ok && !d++) first = a;
        }
    CHECK(!d, "%s: %u L2 bytes changed, first at %08x", what, d, first);
    d = 0;
    for (i = 0; i < SHS; i++)
        if (sh[i] != shpre[i] && !d++) first = SHB + i;
    CHECK(!d, "%s: %u shared RAM bytes changed, first at %08x", what, d, first);
    nok = 0;
    return c66x_get_reg(C, 4);
}

int main(int argc, char **argv)
{
    long dn, mn, cn;
    uint8_t *ddr, *mod, *cases, *p;
    uint32_t ncase, i, hk[7], hd_lo, hd_hi, stk_hi, bss, gap_lo = 0xc005ad68u, gap_hi = 0xc005f000u;
    if (argc != 14) { fprintf(stderr, "usage: see the source\n"); return 2; }
    sd = calloc(1, SDS);
    ddr = readf(argv[1], &dn);
    mod = readf(argv[2], &mn);
    cases = readf(argv[3], &cn);
    for (i = 0; i < 7; i++) hk[i] = (uint32_t)strtoul(argv[4 + i], 0, 0);
    hd_lo = (uint32_t)strtoul(argv[11], 0, 0); hd_hi = (uint32_t)strtoul(argv[12], 0, 0); stk_hi = (uint32_t)strtoul(argv[13], 0, 0);
    memcpy(&bss, mod + 0x10, 4);
    c66x_bus bus = { NULL, bus_read, bus_write };
    C = c66x_new(&bus);
    c66x_map_ram(C, L2B, L2S, l2);
    c66x_map_ram(C, SHB, SHS, sh);
    c66x_map_ram(C, SDB, SDS, sd);
    c66x_watch_writes(C, L2B, SDB + SDS - 1, watch, NULL);
    for (i = 0; i < O_N; i++) c66x_hook_pc(C, orig_at[i], hook_orig, (void *)(uintptr_t)i);
    c66x_hook_pc(C, RET, hook_ret, NULL);
    c66x_reset(C, RET);
    for (i = 0; i < L2S; i += 4) { uint32_t v = rnd(); memcpy(l2 + i, &v, 4); }
    if (memcmp(cases, "LLDH", 4)) { fprintf(stderr, "cases file\n"); return 2; }
    memcpy(&ncase, cases + 4, 4);
    p = cases + 8;
    for (ck = 0; ck < ncase; ck++) {
        uint32_t h[64], kind, flags, req[48], dlen, ch, bits, expn, seek75, sk_smp, sk_byte, sk_cnt, rate, base;
        const uint8_t *data;
        const int32_t *expect;
        uint32_t handle, r, pos = 0, got = 0, it, bad = 0, stat = 0, rq0;
        uint32_t want[O_N];
        uint64_t cyc0 = cycles_total;
        nfail = 0;
        memcpy(h, p, 16 * 4);
        kind = h[0]; flags = h[1]; dlen = h[2]; ch = h[3]; bits = h[4]; expn = h[5]; seek75 = h[6]; sk_smp = h[7];
        sk_byte = h[8]; sk_cnt = h[9]; rate = h[10]; base = h[11];
        memcpy(req, p + 64, sizeof req);
        data = p + 64 + sizeof req;
        expect = (const int32_t *)(data + ((dlen + 3) & ~3u));
        p = (uint8_t *)(expect + (size_t)expn * ch);
        /* memory before the case */
        if (!(flags & F_KEEP)) {
            memcpy(sd, ddr, dn);                           /* (the hooks' data as uploaded) */
            memcpy(host(MODB), mod, mn);
            for (i = bss; i < stk_hi; i += 4) wr32(i, 0xa5a5a5a5u);
            if (flags & F_BADCRC) sd[MODB - SDB + 0x400] ^= 0x10;
            c66x_invalidate(C, SDB, SDS);
        }
        al_lo[0] = bss; al_hi[0] = stk_hi; al_lo[1] = hd_lo; al_hi[1] = hd_hi; nal = 2;
        memset(sh, 0, SHS);
        if (flags & F_PLANES)
            for (i = 0x2000; i < 0xc000; i += 4) wr32(SHB + i, rnd());
        wr32(MP3H, flags & F_MP3 ? 0x11810000u : 0);
        wr32(B14 + 900, 0);
        for (i = 0; i < 48; i++) wr32(REQ + 4 * i, req[i]);
        wr32(RATE, rate);
        memset(n_orig, 0, sizeof n_orig);
        memset(want, 0, sizeof want);
        /* the request */
        allow_l2(REQ, REQ + 0x40);
        call(hk[0], 0, 0, 0, 0, "hk_recv");
        want[O_RECV] = 1;
        rq0 = rd32(REQ);
        if (flags & (F_BADCRC | F_PASS | F_REJECT)) {
            CHECK(rq0 == req[0], "inert: request type %u (was %u)", rq0, req[0]);
            for (i = 1; i < 16; i++)
                CHECK(rd32(REQ + 4 * i) == req[i], "inert: request word %u changed", i);
            /* the codec select: the original AAC open; a foreign handle's routines: the originals */
            call(hk[1], 1, 2, 3, 4, "hk_aac_open"); want[O_OPEN]++;
            CHECK(rd32(B14 + 900) == 0, "inert: B14+900 %08x", rd32(B14 + 900));
            allow_l2(INFO, INFO + 64);
            call(hk[3], 0x11810000u, 0, INFO, 0, "hk_aac_info (foreign)"); want[O_INFO]++;
            call(hk[4], 0x11810000u, CHUNK, 16, 0, "hk_aac_feed (foreign)"); want[O_FEED]++;
            call(hk[5], 0x11810000u, OUTP, 0, 0, "hk_aac_decode (foreign)"); want[O_DEC]++;
            call(hk[2], 0x11810000u, 0, 0, 0, "hk_aac_delete (foreign)"); want[O_DEL]++;
            call(hk[6], 0, 0, 0, 0, "hk_lookup"); want[O_LOOK]++;
            for (i = 0; i < O_N; i++)
                CHECK(n_orig[i] == want[i], "inert: original %u called %u times, want %u", i, n_orig[i], want[i]);
            printf("case %u inert (%s): %s\n", ck, flags & F_BADCRC ? "module CRC broken" : flags & F_PASS ? "another request type" : "refused request",
                   nfail ? "FAIL" : "ok");
            continue;
        }
        CHECK(rq0 == 4, "request type %u after hk_recv, want 4", rq0);
        if (kind == 2) {
            const uint8_t *a = (const uint8_t *)&req[1];
            uint32_t fl = (uint32_t)a[12] << 24 | a[13] << 16 | a[14] << 8 | a[15], sr = (uint32_t)a[32] << 24 | a[33] << 16 | a[34] << 8 | a[35];
            CHECK(rd32(REQ + 4) == a[17] && rd32(REQ + 8) == a[21] && rd32(REQ + 12) == fl && rd32(REQ + 16) == sr / 1000,
                  "ALAC request words %u %u %u %u", rd32(REQ + 4), rd32(REQ + 8), rd32(REQ + 12), rd32(REQ + 16));
            for (i = 0; i < 4; i++)
                CHECK(rd32(REQ + 24 + 4 * i) == req[11 + i], "ALAC request tail word %u", i);
        } else
            for (i = 0; i < 16; i++)
                CHECK(rd32(REQ + 4 * i) == (i ? req[i] : 4u), "FLAC request word %u changed", i);
        /* the codec select */
        wr32(B14 + 716, 7);
        allow_l2(B14 + 716, B14 + 720); allow_l2(B14 + 900, B14 + 904);
        r = call(hk[1], 1, 2, 3, 4, "hk_aac_open");
        handle = rd32(B14 + 900);
        CHECK(r == 1 && handle >= MODB && handle < stk_hi && rd32(B14 + 716) == 0, "open: returned %u, handle %08x, B14+716 %u", r, handle, rd32(B14 + 716));
        /* the engine's loop */
        wr32(OUTP, OUT0); wr32(OUTP + 4, OUT1);
        wr32(B14 + 692, base); wr32(B14 + 700, 0); wr32(B14 + 708, dlen); wr32(B14 + 728, 0);
        for (it = 0; it < 200000; it++) {
            uint32_t info4, info5, n, c;
            allow_l2(INFO, INFO + 64);
            call(hk[3], handle, 0, INFO, 0, "hk_aac_info");
            info4 = rd32(INFO + 16); info5 = rd32(INFO + 20);
            if (info4 > 0 && pos < dlen) {
                uint32_t k = info4 > 8192 ? 8192 : info4;
                if (k > dlen - pos) k = dlen - pos;
                memcpy(host(CHUNK), data + pos, k);
                wr32(B14 + 692, base + pos); wr32(B14 + 700, 0);
                wr32(B14 + 708, dlen - pos - k);                  /* (what is left of the stream after this feed) */
                wr32(B14 + 728, pos + k >= dlen);
                call(hk[4], handle, CHUNK, k, 0, "hk_aac_feed");
                pos += k;
                continue;
            }
            allow_l2(OUT0, OUT1 + 1152u * 4u);
            call(hk[5], handle, OUTP, 0, 0, "hk_aac_decode");
            allow_l2(INFO, INFO + 64);
            call(hk[3], handle, 0, INFO, 0, "hk_aac_info");
            info5 = rd32(INFO + 20);
            n = rd32(INFO + 40);
            stat = info5;
            if (info5 == 0) {
                float sc = (float)(1u << (bits - 1));
                CHECK(rd32(INFO + 32) == ch && n <= 1152, "decode: %u channels, %u samples", rd32(INFO + 32), n);
                for (i = 0; i < n; i++, got++)
                    for (c = 0; c < ch; c++) {
                        float f;
                        memcpy(&f, host((c ? OUT1 : OUT0) + 4 * i), 4);
                        if (got >= expn || f * sc != (float)expect[(size_t)got * ch + c])
                            if (!bad++)
                                printf("    first difference at sample %u ch %u: %f vs %d\n", got, c, f * sc, got < expn ? expect[(size_t)got * ch + c] : 0);
                    }
            } else if (info5 == 1)
                break;
            else if (info5 != 2)
                break;
            if (nfail > 20) break;
        }
        CHECK(stat == 1 && got == expn && !bad, "stream: status %u, %u of %u samples, %u differ", stat, got, expn, bad);
        /* after the input's end the decoder wants no more input: the engine then calls decode and gets the
           end (a 48 kHz stream's resampler needs it to finish its last unit; a stream whose last frame is shorter
           than the engine's unit would hang the backward fill) */
        CHECK(stat != 1 || rd32(INFO + 16) == 0, "end: the decoder still wants %u bytes after the input's end", rd32(INFO + 16));
        /* the seek lookup */
        if (seek75 != 0xffffffffu) {
            wr32(SEEK, seek75);
            allow_l2(SEEK + 16, SEEK + 28);
            r = call(hk[6], 0, 0, 0, 0, "hk_lookup");
            CHECK(r == SEEK && rd32(SEEK + 16) == sk_smp && rd32(SEEK + 20) == sk_byte && rd32(SEEK + 24) == sk_cnt,
                  "lookup: %08x -> %d %d %d, want %d %d %d", r, (int)rd32(SEEK + 16), (int)rd32(SEEK + 20), (int)rd32(SEEK + 24),
                  (int)sk_smp, (int)sk_byte, (int)sk_cnt);
        }
        for (i = 0; i < O_N; i++)
            CHECK(n_orig[i] == want[i], "original %u called %u times, want %u", i, n_orig[i], want[i]);
        printf("case %u %s %u ch %u bit%s%s%s: %u samples, %.1f cycles per sample%s\n", ck, kind == 2 ? "ALAC" : "FLAC", ch, bits,
               flags & F_PLANES ? " planes" : "", flags & F_MP3 ? " mp3" : "", flags & F_KEEP ? " keep" : "", got,
               got ? (double)(cycles_total - cyc0) / got : 0.0, nfail ? " FAIL" : "");
    }
    (void)gap_lo; (void)gap_hi;
    if (fails) printf("RESULT: FAIL %d\n", fails); else printf("RESULT: OK\n");
    return fails ? 1 : 0;
}
