/* frame.c - one lld_run (lld_core.c) on the 700's DSP in design B, the placement that decodes
 * FLAC16 stereo at 382 cycles per sample at 389.5 MHz, bit-exact:
 *   L2 0x1182ea00..0x11835e00  the frame's input, copied from the module's FIFO in SDRAM (a larger input is decoded
 *                              where it is, from SDRAM)
 *   L2 0x11835e00..0x11836800  the library's constants (linked there, module.ld; their load image is in the module)
 *   L2 0x11836800..0x11836a00  parsed config + frame info
 *   L2 0x11836a00..0x11837560  the private stack (fm_on_stack)
 *   shared RAM 0x80002000 / +LLD_CAP*4  the two sample planes
 *   SDRAM (.bss)               the ALAC 24-bit shift buffer, the save areas
 * The L2 is the 700's MP3 / AAC work area (census: written once per boot at the first MP3 / AAC open, read by every
 * later decode): every byte a frame uses there is saved to SDRAM first and restored before lld_frame returns, so the
 * 700's decoders find it unchanged.  The planes' shared RAM is zero at rest (census: only memset by the 700): checked
 * per frame - zero -> zeroed again after, else saved and restored (counted).  Nothing stays changed between frames.
 * The engine calls the decoder from its main loop (the AAC wrapper c004af14), never during a frame. */
#include "lld.h"
#include "lldm.h"
#include <stddef.h>

#define FIFO      0x1182ea00u
#define FIFO_END  0x11835e00u
#define LCONST    0x11835e00u          /* = module.ld's .lconst address */
#define STATE     0x11836800u
#define STK_LO    0x11836a00u
#define STK_TOP   0x11837560u
#define SAVE_HI   0x11837568u
#define PL0       0x80002000u
#define PL1       (PL0 + LLD_CAP * 4u)
#define FILL      0x57ac57acu

_Static_assert(PL1 + LLD_CAP * 4u <= 0x8000c000u, "planes inside the census's free shared RAM");
_Static_assert((SAVE_HI - LCONST) % 8u == 0 && (FIFO_END - FIFO) % 8u == 0, "64-bit copies");

extern int fm_on_stack(int (*fn)(int, int, int), int a, int b, int c, void *top);
extern char __lconst_load[], __lconst_start[], __lconst_end[];

static uint64_t save_fifo[(FIFO_END - FIFO) / 8u];
static uint64_t save_top[(SAVE_HI - LCONST) / 8u];
static uint32_t save_pl[2u * LLD_CAP];
static uint32_t shb[LLD_CAP];
struct lldm_stats lld_stats;

static inline uint32_t tscl(void) { uint32_t v; __asm__ volatile("mvc .s2 TSCL,%0" : "=b"(v)); return v; }

static void cpy64(void *d, const void *s, uint32_t n)
{
    uint64_t *a = d;
    const uint64_t *b = s;
    for (n >>= 3; n; n--)
        *a++ = *b++;
}

static void cpy32(volatile uint32_t *d, const volatile uint32_t *s, uint32_t words)
{
    while (words--)
        *d++ = *s++;
}

static int run(int f, int m, int c)
{
    (void)c;
    lld_run((struct lld_frame *)f, (const struct lld_mem *)m);
    return 0;
}

static uint32_t stack_used(void)
{
    const uint32_t *p = (const uint32_t *)STK_LO;
    while (p < (const uint32_t *)STK_TOP && *p == FILL)
        p++;
    return (uint32_t)(STK_TOP - (uint32_t)p);
}

void lld_frame(struct lld_frame *f)
{
    const uint8_t *in = f->in;
    uint32_t off = (uint32_t)in & 3u, h = f->hint <= LLD_CAP ? f->hint : LLD_CAP, nz = 0, i, used, t0, dt;
    uint32_t n8 = (off + f->in_len + 8u + 7u) & ~7u;
    int l2in = f->in_len <= LLD_IN_MAX && n8 <= FIFO_END - FIFO;
    volatile uint32_t *p0 = (volatile uint32_t *)PL0, *p1 = (volatile uint32_t *)PL1;
    struct lld_mem m;

    t0 = tscl();
    /* 1. save what is borrowed */
    if (l2in)
        cpy64(save_fifo, (const void *)FIFO, n8);
    cpy64(save_top, (const void *)LCONST, SAVE_HI - LCONST);
    if (*(volatile uint32_t *)LLDM_MP3_HANDLE)
        lld_stats.busy_mp3++;
    for (i = 0; i < h && !nz; i++)
        nz = p0[i] | p1[i];
    if (nz) {
        cpy32(save_pl, p0, h);
        cpy32(save_pl + LLD_CAP, p1, h);
        lld_stats.planes_saved++;
    }
    /* 2. constants, input, stack */
    cpy64(__lconst_start, __lconst_load, (uint32_t)(__lconst_end - __lconst_start + 7) & ~7u);
    if (l2in) {
        cpy32((volatile uint32_t *)FIFO, (const volatile uint32_t *)(in - off), (off + f->in_len + 3u) >> 2);
        for (i = off + f->in_len; i < n8; i++)
            ((volatile uint8_t *)FIFO)[i] = 0;
        f->in = (const uint8_t *)FIFO + off;
    } else
        lld_stats.sdram_in++;             /* (the FIFO keeps LLDM_TAIL readable bytes after its end) */
    for (i = STK_LO; i < STK_TOP; i += 4u)
        *(volatile uint32_t *)i = FILL;
    m.state = (void *)STATE;
    m.pl0 = (int32_t *)PL0;
    m.pl1 = (int32_t *)PL1;
    m.shb = shb;
    /* 3. decode + convert on the private stack */
    fm_on_stack(run, (int)f, (int)&m, 0, (void *)STK_TOP);
    f->in = in;
    used = stack_used();
    if (used > lld_stats.stack_peak)
        lld_stats.stack_peak = used;
    /* 4. restore */
    if (nz) {
        cpy32(p0, save_pl, h);
        cpy32(p1, save_pl + LLD_CAP, h);
    } else
        for (i = 0; i < h; i++)
            p0[i] = p1[i] = 0;
    cpy64((void *)LCONST, save_top, SAVE_HI - LCONST);
    if (l2in)
        cpy64((void *)FIFO, save_fifo, n8);
    dt = tscl() - t0;
    lld_stats.frames++;
    if (f->status)
        lld_stats.bad_frames++;
    if (dt > lld_stats.max_cycles)
        lld_stats.max_cycles = dt;
    lld_stats.last_cycles = dt;
}
