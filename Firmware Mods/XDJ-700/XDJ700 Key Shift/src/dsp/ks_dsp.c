/* ks_dsp.c - KEY SHIFT, stage 2: the pitch shift on the XDJ-700's own DSP program (stock engine, firmware 1.15).
 *
 * The master tempo path (docs/stage2_dsp.md): per 16-frame output block one of the two master tempo routines calls the
 * block puller (0xc001cbf4, from 0xc0008d64 in 0xc00088f4 and from 0xc0008728 in 0xc0008524; both calls come here) and
 * then dequeues the number of source frames the puller returns from the 32-frame staging FIFO (0xc00056d0). The puller
 * moves those frames from the staging buffer (0x1182ad70, float L/R) into the time stretcher's input ring; every 32
 * blocks (a hop of 512 output frames) it turns SPEED (b14+316, 1.0 = 2^20) into the hop's input frame count
 * N = 512 x speed and runs the stretcher.
 *
 * The key shift by r = 2^(n/12), done on the stretcher's input:
 *   - the stretcher runs at speed / r (the SPEED load in the puller, 0xc001cc34, comes to ks_speed_thunk),
 *   - its input is the source resampled by r: the puller reads RS (its two staging address constants point there),
 *     which ks_pull fills from the staging FIFO by cubic interpolation, and ks_pull returns the number of SOURCE frames
 *     used, which the stock then dequeues.
 * Source frames per block stay 16 x speed (tempo kept); the stretcher's input, and so its output, is r times higher.
 * At n = 0 RS is a plain copy of the whole staging buffer (all 32 frames, filled or not: the stock puller reads it
 * directly, past the fill too when the FIFO runs short) and the puller's own count is returned uncapped (the stock
 * dequeue takes nothing when the count exceeds the fill): the stock path bit for bit.
 *
 * The shift comes from MAIN (Key Shift's deck block hook) over the host port as KS_WORD = 'KS' << 16 | forced << 8 |
 * (n & 0xff); anything else (the 0xff fill before the first shift) means n = 0.
 * "forced" (the CDJ-3000 behaviour): MASTER TEMPO is really off and MAIN has set it on in the deck block it
 * sends (word 1 bit 30) because a shift is set, so the DSP runs its master tempo path exactly as with MASTER TEMPO on
 * (the stock still decides reverse / pause / scratch). The pitch must then follow the tempo too: the ratio becomes
 * r = 2^(n/12) x speed, the stretcher runs at speed / r = 2^(-n/12). State and RS live in the 0xff padding at the end of
 * the program's L2 code (0x11804d80..0x11804f00, below the stack's lowest end 0x11804f00); this code in the DDR program
 * gap. No B14 (small data) use, no .bss.
 */
#include <stdint.h>

#ifndef KS_HOST_TEST                                     /* (tests/ks_dsp_test.c maps these onto host memory) */
#define KS_WORD   (*(volatile const uint32_t *)0x11804ec0)
#define RS        ((volatile float *)0x11804d80)          /* RS_N frames, L R L R ... */
#define STAGE     ((volatile const float *)0x1182ad70)    /* the staging FIFO's frames */
#define FIFO_FILL (*(volatile const int32_t *)0x1182ad5c) /* frames in it */
#define SPEED     (*(volatile const uint32_t *)0x11806a3c) /* b14 + 316 */
#define BLOCKNO   (*(volatile const uint16_t *)0x11806afe) /* b14 + 510: block within the hop, 0..31 */
#endif
#define RS_N      40
#define STAGE_N   32                                     /* the staging buffer's frames (the FIFO's capacity) */
_Static_assert(STAGE_N <= RS_N, "RS holds the whole staging buffer");

#define KS_MAGIC  0x4b530003u
#define SPEED_MAX 0x200000u                                /* the stock's own clamps (2.0, 0.005) */
#define SPEED_MIN 5242u

typedef struct {
    uint32_t magic;
    int32_t mode;          /* 0: plain (stock), 1: shifted */
    float ph;              /* shifted: position of the next RS frame, in source frames from the FIFO head (1 <= ph < 2) */
    float r, inv;          /* the hop's ratio and 1 / ratio */
    int32_t n;             /* the hop's shift */
    uint32_t calls, shifted, last_k, last_m, last_fill, holds;   /* diagnostics (read from a memory dump) */
    int32_t forced;        /* the hop's "MASTER TEMPO really off" (r includes the speed) */
} ks_state;
#ifndef KS_HOST_TEST
#define ST        ((volatile ks_state *)0x11804ec8)        /* 0x11804ec8..0x11804efc */
typedef int (*puller_fn)(void);
#define ORIG_PULLER ((puller_fn)0xc001cbf4)
#endif

/* 2^(n/12) and 2^(-n/12), n = -12..12 */
static const float RATIO[25] = {
    0.5f, 0.529731547f, 0.561231024f, 0.594603558f, 0.629960525f, 0.667419927f, 0.707106781f, 0.749153538f,
    0.793700526f, 0.840896415f, 0.890898718f, 0.943874313f, 1.0f, 1.059463094f, 1.122462048f, 1.189207115f,
    1.259921050f, 1.334839854f, 1.414213562f, 1.498307077f, 1.587401052f, 1.681792831f, 1.781797436f,
    1.887748625f, 2.0f };

static int shift_now(int *forced)
{
    uint32_t w = KS_WORD;
    int n;

    *forced = 0;
    if ((w >> 16) != 0x4b53u || ((w >> 9) & 0x7fu) != 0) {
        return 0;
    }
    n = (int8_t)(w & 0xffu);
    if (n < -12 || n > 12) {
        return 0;
    }
    *forced = n ? (int)((w >> 8) & 1u) : 0;
    return n;
}

/* the new hop's ratio (block 0). MASTER TEMPO on: the shift, limited so that SPEED / r stays within the stock's 2.0.
   Forced (MASTER TEMPO off): the shift x the speed; the stretcher then runs at 2^(-n/12) <= 2.0, no limit needed */
static void latch(volatile ks_state *st)
{
    int forced, n = shift_now(&forced);
    float r = RATIO[n + 12], inv = RATIO[12 - n];

    if (forced) {
        uint32_t sp = SPEED;
        if (sp < SPEED_MIN) {
            sp = SPEED_MIN;
        }
        r *= (float)sp * (1.0f / 1048576.0f);
        inv = 1.0f / r;
    } else if (n) {
        float lim = (float)SPEED * (1.0f / (float)SPEED_MAX);
        if (r < lim) {
            r = lim;
            inv = 1.0f / lim;
        }
    }
    st->n = n;
    st->forced = forced;
    st->r = r;
    st->inv = inv;
}

static inline float cubic(float x0, float x1, float x2, float x3, float f)
{
    float c1 = 0.5f * (x2 - x0);
    float c2 = x0 - 2.5f * x1 + 2.0f * x2 - 0.5f * x3;
    float c3 = 0.5f * (x3 - x0) + 1.5f * (x1 - x2);
    return ((c3 * f + c2) * f + c1) * f + x1;
}

int ks_pull(void)
{
    volatile ks_state *st = ST;
    int fill, k, m, j;

    if (st->magic != KS_MAGIC) {
        st->magic = KS_MAGIC;
        st->mode = 0;
        st->ph = 0.0f;
        st->r = st->inv = 1.0f;
        st->n = 0;
        st->forced = 0;
        st->calls = st->shifted = st->holds = 0;
    }
    st->calls++;
    fill = FIFO_FILL;
    if (fill < 0) {
        fill = 0;
    } else if (fill > 32) {
        fill = 32;
    }
    st->last_fill = fill;
    if (BLOCKNO == 0) {
        latch(st);
    }

    if (st->n == 0) {
        /* the stock path: the whole staging buffer, as the puller would read it, and its count as it is. After a
           shifted block the FIFO head is one frame behind (kept as history): skip it */
        int skip = st->mode ? (int)st->ph : 0;
        if (skip > fill) {
            skip = fill;
        }
        for (j = 0; j + skip < STAGE_N; j++) {
            RS[2 * j] = STAGE[2 * (j + skip)];
            RS[2 * j + 1] = STAGE[2 * (j + skip) + 1];
        }
        k = ORIG_PULLER();
        m = k + skip;
        st->mode = 0;
        st->ph = 0.0f;
    } else {
        float ph, r = st->r, qe;
        int need, last = fill - 1, held = RS_N;     /* held: the first frame read past the FIFO (all later ones too) */

        if (!st->mode) {
            st->mode = 1;           /* no history frame yet: index -1 reads frame 0 */
            st->ph = 0.0f;
        }
        ph = st->ph;
        /* the puller takes about 16 x speed / r frames: compute those (and a few more) */
        need = (int)((float)SPEED * st->inv * (16.0f / 1048576.0f)) + 3;
        if (need > RS_N) {
            need = RS_N;
        }
        if (last < 0) {
            last = 0;
        }
        for (j = 0; j < need; j++) {
            float q = ph + (float)j * r, f;
            int i = (int)q, i0 = i - 1, i1 = i, i2 = i + 1, i3 = i + 2;
            f = q - (float)i;
            if (i0 < 0) {
                i0 = 0;
            }
            if (i3 > last) {
                if (held > j) {
                    held = j;
                }
                if (i0 > last) i0 = last;
                if (i1 > last) i1 = last;
                if (i2 > last) i2 = last;
                i3 = last;
            }
            RS[2 * j] = cubic(STAGE[2 * i0], STAGE[2 * i1], STAGE[2 * i2], STAGE[2 * i3], f);
            RS[2 * j + 1] = cubic(STAGE[2 * i0 + 1], STAGE[2 * i1 + 1], STAGE[2 * i2 + 1], STAGE[2 * i3 + 1], f);
        }
        k = ORIG_PULLER();
        if (k > held) {
            st->holds += k - held;  /* only the frames the puller took count (the spare ones may run past) */
        }
        qe = ph + (float)k * r;
        m = (int)qe - 1;            /* keep the frame before the next position as the history head */
        if (m < 0) {
            m = 0;
        }
        if (m > fill) {
            m = fill;
        }
        st->ph = qe - (float)m;
        st->shifted++;
    }
    st->last_k = k;
    st->last_m = m;
    return m;
}

/* the puller's SPEED load at its hop start (0xc001cc34, through ks_speed_thunk): the stretcher runs at speed / r */
uint32_t ks_speed(void)
{
    volatile ks_state *st = ST;
    uint32_t sp = SPEED;
    float v;

    if (st->magic != KS_MAGIC || st->n == 0) {
        return sp;
    }
    v = (float)sp * st->inv + 0.5f;
    if (v > (float)SPEED_MAX) {
        v = (float)SPEED_MAX;
    }
    return (uint32_t)v;
}
