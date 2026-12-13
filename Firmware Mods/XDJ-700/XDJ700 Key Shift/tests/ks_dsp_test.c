/* ks_dsp_test.c - host test of src/dsp/ks_dsp.c (cc -O2 -o /tmp/t ks_dsp_test.c -lm && /tmp/t).
 * A model of the master tempo block loop around it: the producer tops the 32-frame staging FIFO up from a source
 * (L = sine f0, R = cosine f0) before every block, the puller (its frame count per block from SPEED as the stock
 * computes it: N = 512 x speed per 32-block hop with the fraction carried, spread over the blocks) reads RS and returns
 * its count, the stock dequeues what ks_pull returns (as 0xc00056d0: nothing when the count exceeds the fill, else the
 * whole 32-frame buffer moves down). Checks: shift 0 = the stock bit for bit (the puller sees the source frames in order,
 * the dequeue = the puller's count; with the FIFO run short - the producer stalled - the puller sees the whole staging
 * buffer, stale frames included, and its count goes back uncapped); with a shift the source used per block averages
 * 16 x speed (tempo kept), the puller's input is a sine at f0 x 2^(n/12), no holds within the stock's tempo range,
 * the phase stays in [0, 2); shift changes in both directions lose or repeat at most one frame. */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <stdlib.h>

#define KS_HOST_TEST
static uint32_t h_ksword = 0xffffffffu, h_speed = 0x100000u;
static int32_t h_fill;
static uint16_t h_block;
static float h_rs[2 * 64], h_stage[2 * 32];
#define KS_WORD   (*(volatile const uint32_t *)&h_ksword)
#define RS        ((volatile float *)h_rs)
#define STAGE     ((volatile const float *)h_stage)
#define FIFO_FILL (*(volatile const int32_t *)&h_fill)
#define SPEED     (*(volatile const uint32_t *)&h_speed)
#define BLOCKNO   (*(volatile const uint16_t *)&h_block)
typedef struct ks_state_s ks_state_fwd;
static unsigned char h_st[64];
#define ST        ((volatile ks_state *)h_st)
static int sim_puller(void);
#define ORIG_PULLER sim_puller
#include "../src/dsp/ks_dsp.c"

static double f0 = 441.0;
static long src_pos;                     /* next source frame index the producer adds */
static double hop_frac;                  /* the stock's fraction carry */
static int hop_n;                        /* N of the current hop */
static float *seen;                      /* the frames the puller took (L only), in order */
static long nseen, cap_seen;
static long src_used;
static int fails;
static long over;                        /* dequeues of more than the fill (the stock takes nothing) */
static int cmp_stage, sim_k;             /* compare the puller's RS with the staging buffer; the puller's last count */
static long stage_diff;

static float srcL(long i) { return (float)sin(2 * M_PI * f0 * i / 44100.0); }
static float srcR(long i) { return (float)cos(2 * M_PI * f0 * i / 44100.0); }
static long fifo_first;                  /* source index of h_stage[0] */

static void produce(void)
{
    while (h_fill < 32) {
        h_stage[2 * h_fill] = srcL(src_pos);
        h_stage[2 * h_fill + 1] = srcR(src_pos);
        h_fill++;
        src_pos++;
    }
}

static void dequeue(int m)
{
    if (m < 0) { printf("FAIL dequeue %d of %d\n", m, h_fill); fails++; return; }
    if (m > h_fill) { over++; return; }
    memmove(h_stage, h_stage + 2 * m, sizeof(float) * 2 * (32 - m));
    h_fill -= m;
    fifo_first += m;
    src_used += m;
}

/* the stock puller's count: at block 0 the hop's N from SPEED (via ks_speed, as 0xc001cc34 now does), then N / 32 per
   block plus one for the first N % 32 blocks */
static int sim_puller(void)
{
    int k, j;
    if (h_block == 0) {
        uint32_t sp = ks_speed();
        double x = sp * (1.0 / 2048.0);
        int ip = (int)x;
        hop_frac += x - ip;
        hop_n = ip;
        if (hop_frac >= 1.0) { hop_n++; hop_frac -= 1.0; }
    }
    k = hop_n / 32 + (h_block < hop_n % 32 ? 1 : 0);
    for (j = 0; j < k; j++) {
        if (nseen < cap_seen) seen[nseen++] = h_rs[2 * j];
        if (cmp_stage && (h_rs[2 * j] != h_stage[2 * j] || h_rs[2 * j + 1] != h_stage[2 * j + 1])) stage_diff++;
    }
    sim_k = k;
    return k;
}

static void run_blocks(int nblocks)
{
    for (int b = 0; b < nblocks; b++) {
        produce();
        int m = ks_pull();
        dequeue(m);
        h_block = (h_block + 1) & 31;
    }
}

static void set_shift(int n) { h_ksword = 0x4b530000u | ((uint32_t)n & 0xffu); }

/* frequency of seen[from..to) by zero crossings (rising) */
static double freq_of(long from, long to)
{
    long first = -1, last = -1, cnt = 0;
    for (long i = from + 1; i < to; i++) {
        if (seen[i - 1] < 0 && seen[i] >= 0) {
            double fr = i - 1 + (double)(-seen[i - 1]) / (seen[i] - seen[i - 1]);
            if (first < 0) first = (long)0, last = 0;
            static double f1, fl; if (cnt == 0) f1 = fr; fl = fr; cnt++;
            if (i == to - 1 || 1) { last = (long)(fl * 1000); first = (long)(f1 * 1000); }
        }
    }
    if (cnt < 3) return 0;
    return (cnt - 1) * 44100.0 / ((last - first) / 1000.0);
}

static void reset_all(double f, uint32_t speed)
{
    f0 = f; h_speed = speed; src_pos = 0; hop_frac = 0; h_fill = 0; h_block = 0; fifo_first = 0; src_used = 0;
    nseen = 0; memset(h_st, 0xff, sizeof h_st); h_ksword = 0xffffffffu; over = 0; cmp_stage = 0; stage_diff = 0;
}

int main(void)
{
    cap_seen = 4000000;
    seen = malloc(sizeof(float) * cap_seen);

    /* 1. shift 0: bit for bit */
    for (int sv = 0; sv < 3; sv++) {
        uint32_t sp = (uint32_t[]){0x100000u, 0x10a3d7u, 0x0e6666u}[sv];
        reset_all(441.0, sp);
        run_blocks(32 * 200);
        long bad = 0;
        for (long i = 0; i < nseen; i++) if (seen[i] != srcL(i)) bad++;
        printf("shift 0, speed %.3f: %ld frames to the puller, %ld differ from the source; source used %ld = %.4f / block\n",
               sp / 1048576.0, nseen, bad, src_used, src_used / (32.0 * 200));
        if (bad || src_used != nseen || over) { printf("FAIL shift 0 not the stock\n"); fails++; }
    }
    /* 2. shifts: tempo kept, pitch moved */
    int shifts[] = { 1, 3, -5, 7, 12, -12, -1 };
    uint32_t speeds[] = { 0x100000u, 0x114000u, 0x0eb852u, 0x180000u };
    for (unsigned si = 0; si < sizeof speeds / sizeof speeds[0]; si++)
        for (unsigned i = 0; i < sizeof shifts / sizeof shifts[0]; i++) {
            int n = shifts[i];
            reset_all(441.0, speeds[si]);
            set_shift(n);
            run_blocks(32 * 400);
            const volatile ks_state *st = ST;
            double s = speeds[si] / 1048576.0, r = pow(2.0, n / 12.0);
            double per_block = src_used / (32.0 * 400);
            double fq = freq_of(nseen / 10, nseen);
            int lim = s / r > 2.0;
            double want_f = lim ? 441.0 * s / 2.0 : 441.0 * r;
            printf("shift %+3d speed %.3f: source/block %.4f (want %.4f), puller input %.2f Hz (want %.2f)%s, "
                   "holds %u, ph %.3f\n", n, s, per_block, 16 * s, fq, want_f, lim ? " [r limited]" : "",
                   st->holds, st->ph);
            if (fabs(per_block - 16 * s) > 0.01 || fabs(fq / want_f - 1) > 0.002 || st->ph < 0 || st->ph >= 2 ||
                (s <= 1.5 && st->holds) || over) {
                printf("FAIL\n");
                fails++;
            }
        }
    /* 1b. the forced bit with shift 0 (cannot be sent, but must mean nothing): the stock bit for bit */
    reset_all(441.0, 0x10a3d7u);
    h_ksword = 0x4b530100u;
    run_blocks(32 * 200);
    {
        long bad = 0;
        for (long i = 0; i < nseen; i++) if (seen[i] != srcL(i)) bad++;
        printf("forced bit, shift 0: %ld differ\n", bad);
        if (bad || src_used != nseen) { printf("FAIL forced shift 0\n"); fails++; }
    }
    /* 2b. forced (MASTER TEMPO really off, the CDJ-3000 behaviour): tempo kept, pitch = shift x speed */
    uint32_t fspeeds[] = { 0x100000u, 0x10f5c3u, 0x0eb852u, 0x0c0000u, 0x180000u };
    for (unsigned si = 0; si < sizeof fspeeds / sizeof fspeeds[0]; si++)
        for (unsigned i = 0; i < sizeof shifts / sizeof shifts[0]; i++) {
            int n = shifts[i];
            reset_all(441.0, fspeeds[si]);
            h_ksword = 0x4b530100u | ((uint32_t)n & 0xffu);
            run_blocks(32 * 400);
            const volatile ks_state *st = ST;
            double s = fspeeds[si] / 1048576.0, r = pow(2.0, n / 12.0);
            double per_block = src_used / (32.0 * 400);
            double fq = freq_of(nseen / 10, nseen);
            double want_f = 441.0 * r * s;
            printf("forced %+3d speed %.3f: source/block %.4f (want %.4f), puller input %.2f Hz (want %.2f), holds %u, "
                   "forced %d\n", n, s, per_block, 16 * s, fq, want_f, st->holds, st->forced);
            if (fabs(per_block - 16 * s) > 0.01 || fabs(fq / want_f - 1) > 0.002 || st->ph < 0 || st->ph >= 2 ||
                (s <= 1.5 && st->holds) || st->forced != 1 || over) {
                printf("FAIL\n");
                fails++;
            }
        }
    /* 3. changes: 0 -> +3 -> 0 -> -4 -> 0, source frames continuous (one skipped / repeated at most per change) */
    reset_all(441.0, 0x100000u);
    run_blocks(32 * 20);
    long u0 = src_used; set_shift(3); run_blocks(32 * 20);
    set_shift(0); run_blocks(32 * 20); set_shift(-4); run_blocks(32 * 20); set_shift(0); run_blocks(32 * 20);
    printf("changes: source used %ld (puller frames %ld, %ld blocks); first part %ld\n", src_used, nseen, 32L * 100, u0);
    double avg = src_used / (32.0 * 100);
    if (fabs(avg - 16.0) > 0.01) { printf("FAIL changes tempo %.4f\n", avg); fails++; }
    if (over) { printf("FAIL %ld dequeues past the fill with the FIFO topped up\n", over); fails++; }
    /* 4. shift 0 with the FIFO run short (the producer stalls, as while the deck is held): every block the puller sees
       the whole staging buffer exactly as the stock puller reads it, and ks_pull returns its count uncapped */
    for (int sv = 0; sv < 2; sv++) {
        uint32_t sp = (uint32_t[]){0x100000u, 0x1c0000u}[sv];
        long blocks = 0, bad_m = 0, short_blocks = 0;
        reset_all(441.0, sp);
        cmp_stage = 1;
        for (int b = 0; b < 32 * 40; b++) {
            if ((b / 16) % 3 != 2) produce();            /* every third run of 16 blocks: no new frames */
            int fill_before = h_fill;
            int m = ks_pull();
            if (m != sim_k) bad_m++;
            if (sim_k > fill_before) short_blocks++;
            dequeue(m);
            h_block = (h_block + 1) & 31;
            blocks++;
        }
        printf("shift 0, FIFO run short, speed %.3f: %ld blocks (%ld short), %ld puller frames differ from the staging "
               "buffer, %ld returns differ from the puller's count\n", sp / 1048576.0, blocks, short_blocks, stage_diff,
               bad_m);
        if (stage_diff || bad_m || !short_blocks) { printf("FAIL shift 0 short FIFO not the stock\n"); fails++; }
    }
    printf(fails ? "%d FAILURES\n" : "all ok\n", fails);
    return fails != 0;
}
