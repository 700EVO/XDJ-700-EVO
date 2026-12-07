/* test_stacked.c - host unit tests of stacked.c (PHASE METER STACKED), run by test_stacked.py with the
 * host fw.h it writes (FW_* variables inside h_mem) and -DHOST (host.h: post() records).  The SH-4 build has no other
 * difference: the firmware calls (DbCli side, now_ms, SetImage) are left out here.
 * Exit 0 = all pass; each failure prints one line. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "stacked.c"

unsigned char h_mem[0x40000];
struct h_post h_posts[64];
int h_nposts, h_post_ok = 1;
static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d ", __func__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void w32(uptr a, u32 v) { memcpy((void *)a, &v, 4); }
static void pbe32(u8 *p, u32 v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static void pbe16(u8 *p, u32 v) { p[0] = v >> 8; p[1] = v; }

/* ---- arithmetic */
static void t_arith(void)
{
    u32 i, s = 12345;
    for (i = 0; i < 20000; i++) {
        u32 n, d;
        s = s * 1103515245u + 12345u; n = s;
        s = s * 1103515245u + 12345u; d = (s >> (s & 31)) | 1;
        CHECK(udiv(n, d) == n / d, "udiv %u / %u", n, d);
        CHECK(sdiv((s32)n, (s32)d) == (s32)n / (s32)d || (s32)d == -1, "sdiv %d / %d", (s32)n, (s32)d);
    }
    CHECK(udiv(5, 0) == 0, "udiv by 0");
    for (i = 0; i < 4000000; i += 7)
        CHECK(ms_entry(i) == (u32)((unsigned long long)i * 3 / 20), "ms_entry(%u) = %u", i, ms_entry(i));
    for (i = 0; i < 4000000; i += 20)
        CHECK(ms_entry(i) == i / 20 * 3, "ms_entry(%u) exact", i);
}

/* ---- the dbserver replies: beat grid (20-byte head, 16-byte LE beats) -> PQTZ entries in place; waveform detail body */
static u8 buf[0x3000];
static u32 mk_rgrid(u32 n, u32 t0)
{
    u32 i;
    memset(buf, 0x55, sizeof buf);
    for (i = 0; i < n; i++) {
        u8 *b = buf + 20 + 16 * i;
        u32 ms = t0 + 500 * i;
        b[0] = (u8)(i % 4 + 1); b[1] = 0; b[2] = 12000 & 0xff; b[3] = 12000 >> 8;
        b[4] = (u8)ms; b[5] = (u8)(ms >> 8); b[6] = (u8)(ms >> 16); b[7] = (u8)(ms >> 24);
    }
    return 20 + 16 * n;
}

static void t_conv(void)
{
    u32 n = 0, len, i, ok;
    const u8 *p;
    len = mk_rgrid(300, 0x01020304u);
    p = grid_conv(buf, len, &n);
    CHECK(p == buf && n == 300, "grid: 300 beats (%u)", n);
    for (i = 0, ok = 1; i < 300; i++)
        ok &= be16(buf + 8 * i) == i % 4 + 1 && be16(buf + 8 * i + 2) == 12000 && be32(buf + 8 * i + 4) == 0x01020304u + 500 * i;
    CHECK(ok, "grid: PQTZ entries (beat in bar, tempo, time big-endian)");
    len = mk_rgrid(300, 100);
    n = 7;
    CHECK(grid_conv(buf, len + 15, &n) == buf && n == 300, "grid: a partial beat at the end ignored (%u)", n);
    len = mk_rgrid(1, 100);
    CHECK(grid_conv(buf, len, &n) == buf && n == 1, "grid: one beat");
    CHECK(grid_conv(buf, len - 1, &n) == 0 && grid_conv(buf, 20, &n) == 0 && grid_conv(0, 100, &n) == 0, "grid: short / null");
    len = mk_rgrid(10, 100);
    buf[20 + 16 * 5] = 5;
    CHECK(grid_conv(buf, len, &n) == 0, "grid: beat in bar 5 refused");
    len = mk_rgrid(10, 100);
    buf[20 + 16 * 5] = 0;
    CHECK(grid_conv(buf, len, &n) == 0, "grid: beat in bar 0 refused");
    len = mk_rgrid(10, 100);
    buf[20 + 16 * 5 + 1] = 1;
    CHECK(grid_conv(buf, len, &n) == 0, "grid: beat in bar 0x101 refused");
    len = mk_rgrid(10, 100);
    memcpy(buf + 20 + 16 * 6 + 4, buf + 20 + 16 * 5 + 4, 4);
    CHECK(grid_conv(buf, len, &n) == 0, "grid: a time not after the one before refused");
    len = mk_rgrid(10, 100);
    buf[20 + 16 * 6 + 7] = 0;
    buf[20 + 16 * 6 + 6] = 0;
    buf[20 + 16 * 6 + 5] = 0;
    buf[20 + 16 * 6 + 4] = 1;
    CHECK(grid_conv(buf, len, &n) == 0, "grid: a time going back refused");
    n = 0;
    p = wave_body(buf, 20 + 1500, &n);
    CHECK(p == buf + 20 && n == 1500, "wave: body after the 20-byte head (%u)", n);
    CHECK(wave_body(buf, 20, &n) == 0 && wave_body(0, 100, &n) == 0, "wave: empty / null");
    CHECK(wave_body(buf, 21, &n) == buf + 20 && n == 1, "wave: one entry");
}

/* ---- lane tracking: a deck playing a 120 BPM grid (first beat at 100 ms), the GUI polling every 33 ms */
static u8 grid[400 * 8];
static u8 wf[150 * 210];
static void mk_grid(struct lane *L)
{
    u32 i;
    for (i = 0; i < 400; i++) {
        pbe16(grid + 8 * i, i % 4 + 1);
        pbe16(grid + 8 * i + 2, 12000);
        pbe32(grid + 8 * i + 4, 100 + 500 * i);
    }
    memset(L, 0, sizeof *L);
    L->grid = grid; L->grid_n = 400; L->b = -1; L->state = L_READY;
    for (i = 0; i < sizeof wf; i++)
        wf[i] = (u8)((i % 31) | ((i / 150 % 8) << 5));
    L->wf = wf; L->wf_n = sizeof wf;
}

static u32 beat_of(double pos)             /* status beat number: 1-based, the last beat at or before pos */
{
    if (pos < 100) return 1;
    return (u32)((pos - 100) / 500) + 1;
}

static double sim(struct lane *L, double *pos, u32 *now, double pitch, int playing, int frames, double *maxerr, int settle)
{
    int f;
    double e = 0;
    *maxerr = 0;
    for (f = 0; f < frames; f++) {
        u32 N = beat_of(*pos), bib = (N - 1) % 4 + 1;
        lane_track(L, *now, N, bib, playing, (u32)(pitch * 0x100000));
        e = (double)lane_est(L, *now) - *pos;
        if (f >= settle && (e > *maxerr || -e > *maxerr))
            *maxerr = e < 0 ? -e : e;
        *now += 33;
        if (playing)
            *pos += 33 * pitch;
    }
    return e;
}

static void t_track(void)
{
    struct lane L;
    double pos = 20000.0 + 137, err;
    u32 now = 5000;
    mk_grid(&L);
    sim(&L, &pos, &now, 1.0, 1, 300, &err, 60);           /* 10 s at x1, judged after 2 s */
    CHECK(err <= 45, "x1: max error %.1f ms", err);
    sim(&L, &pos, &now, 1.08, 1, 300, &err, 60);          /* +8 % */
    CHECK(err <= 45, "x1.08: max error %.1f ms", err);
    sim(&L, &pos, &now, 0.92, 1, 300, &err, 60);
    CHECK(err <= 45, "x0.92: max error %.1f ms", err);
    pos += 30000;                                         /* a jump forward 30 s */
    sim(&L, &pos, &now, 1.0, 1, 120, &err, 40);
    CHECK(err <= 45, "after a jump: max error %.1f ms", err);
    pos -= 61234;                                         /* a jump back */
    sim(&L, &pos, &now, 1.0, 1, 120, &err, 40);
    CHECK(err <= 45, "after a jump back: max error %.1f ms", err);
    {                                                     /* pause: the estimate stops within the beat */
        u32 e0;
        sim(&L, &pos, &now, 1.0, 0, 5, &err, 0);
        e0 = lane_est(&L, now);
        sim(&L, &pos, &now, 1.0, 0, 60, &err, 0);
        CHECK(lane_est(&L, now) == e0, "paused: the estimate moves %u -> %u", e0, lane_est(&L, now));
        CHECK(err <= 600, "paused: error %.1f ms", err);
        pos += 5000;                                       /* searched while paused (N moves): snaps */
        sim(&L, &pos, &now, 1.0, 0, 3, &err, 1);
        CHECK(err <= 520, "paused search: error %.1f ms", err);
    }
    {                                                     /* direct cases of each branch */
        struct lane D;
        u32 t9 = 100 + 500 * 9;
        mk_grid(&D);
        lane_track(&D, 1000, 10, 2, 1, 0x100000);         /* first sync: beat 10's time */
        CHECK(D.synced && lane_est(&D, 1000) == t9 && D.b == 9, "first sync -> %u", lane_est(&D, 1000));
        lane_track(&D, 1033, 10, 2, 1, 0x100000);
        /* the status beat number jumps 40 beats, the beat-in-bar byte unchanged (same phase): snap to beat 50 */
        lane_track(&D, 1066, 50, 2, 1, 0x100000);
        CHECK(lane_est(&D, 1066) == 100 + 500 * 49, "jump by the beat number alone -> %u", lane_est(&D, 1066));
        /* stopped with the estimate past the beat (no new beat number): back into beat 50's window */
        D.anchor_ms = 100 + 500 * 52; D.anchor_t = 1100;
        lane_track(&D, 1100, 50, 2, 0, 0x100000);
        lane_track(&D, 1133, 50, 2, 0, 0x100000);
        CHECK(lane_est(&D, 1133) == 100 + 500 * 49, "paused overshoot -> %u", lane_est(&D, 1133));
    }
    {                                                     /* no grid: not playing, position 0 */
        struct lane Z;
        memset(&Z, 0, sizeof Z);
        lane_track(&Z, 100, 5, 1, 1, 0x100000);
        CHECK(!Z.playing && lane_est(&Z, 1000) == 0, "no grid");
    }
    {                                                     /* lane_est caps dt at 10 s */
        struct lane Q;
        memset(&Q, 0, sizeof Q);
        Q.playing = 1; Q.pitch = 0x100000; Q.anchor_ms = 1000; Q.anchor_t = 0;
        CHECK(lane_est(&Q, 60000) == 11000, "dt cap %u", lane_est(&Q, 60000));
    }
}

/* ---- drawing */
static u16 px[53 * 536];
static void present_set(u32 p, int on) { w32(FW_PRESENT + p * FW_PRESENT_SZ, on ? 0x0a00a8c0 + p : 0); }

/* a host image directory at FW_IMGDIR: every image used, filled with IV(id), its column 0 the transparent KEY */
#define IV(id) ((u16)(0x0800 | ((id) & 0x3ff)))
static void mk_images(void)
{
    static const u16 dims[][4] = {{0x31b, 11, 16, 20}, {0x333, 11, 16, 20}, {0x2f4, 11, 16, 20}, {0x327, 1, 8, 20},
                                  {0x33f, 1, 8, 20}, {0x300, 1, 8, 20}, {0x326, 1, 32, 10}, {0x33e, 1, 32, 10},
                                  {0x2ff, 1, 32, 10}, {0x307, 4, 80, 20}};
    u32 data = 0x340 * 44, k, i, n;
    for (k = 0; k < sizeof dims / sizeof dims[0]; k++)
        for (i = dims[k][0]; i < (u32)dims[k][0] + dims[k][1]; i++) {
            uptr rec = FW_IMGDIR + i * 44;
            u16 w = dims[k][2], h = dims[k][3];
            memcpy((void *)(rec + 4), &w, 2);
            memcpy((void *)(rec + 6), &h, 2);
            w32(rec + 32, data);
            for (n = 0; n < (u32)w * h; n++) {
                u16 v = n % w == 0 ? KEY : IV(i);
                memcpy((void *)(FW_IMGDIR + data + 2 * n), &v, 2);
            }
            data += 2u * w * h;
        }
}

static int count_rows(u32 col, u16 c)
{
    int y, n = 0;
    for (y = 0; y < 53; y++)
        n += px[y * 536 + col] == c;
    return n;
}

#define P(x, y) px[(y) * 536 + (x)]
/* CENTER: the panel at 84 (14 after the left arrow's last column 69), readouts at 107, lanes 186..462 (3 before the
 * right arrow at 466); LEFT: the panel at 353 (ends 14 before the right arrow), readouts at 376, lanes 73..349 */
enum { C_PNL = 84, C_RD = 107, C_LX0 = 186, C_LX1 = 463, L_PNL = 353, L_RD = 376, L_LX0 = 73, L_LX1 = 350 };

static void t_digits(void)
{
    static const s32 v[] = {-1, 0, 1, 3, 4, 5, 8, 16, 17, 41, 64, 255, 400};
    static const u8 want[][4] = {{10, 10, 10, 0}, {0, 0, 0, 1}, {0, 0, 1, 1}, {0, 0, 3, 1}, {0, 0, 4, 1}, {0, 1, 1, 1},
                                 {0, 1, 4, 1}, {0, 3, 4, 1}, {0, 4, 1, 0}, {1, 0, 1, 0}, {1, 5, 4, 0}, {6, 3, 3, 0},
                                 {9, 9, 4, 0}};
    u32 i;
    for (i = 0; i < sizeof v / sizeof v[0]; i++) {
        u8 d[4];
        cd_digits(v[i], d);
        CHECK(!memcmp(d, want[i], 4), "cd_digits(%d) = %u%u.%u red %u", v[i], d[0], d[1], d[2], d[3]);
    }
    CHECK(fade_f(0) == 0 && fade_f(1) > 0 && fade_f(FADE_N - 1) > 240 && fade_f(FADE_N) == 256 && fade_f(FADE_N / 2) > 120 &&
          fade_f(FADE_N / 2) < 136, "fade ramp %u %u %u", fade_f(0), fade_f(FADE_N / 2), fade_f(FADE_N - 1));
    CHECK(shade(0xffff, 256) == 0xffff && shade(0xffff, 128) == ((15 << 11) | (31 << 5) | 15) && shade(0xfb80, 0) == 0,
          "shade");
}

/* the readout at (x, y): digits a b . c in image set base / dot / bars */
static int readout_is(int x, int y, u32 base, u32 dot, u32 bars, int a, int b, int c)
{
    return P(x + 5, y + 5) == IV(base + a) && P(x + 13 + 5, y + 5) == IV(base + b) && P(x + 27 + 3, y + 5) == IV(dot) &&
           P(x + 31 + 5, y + 5) == IV(base + c) && P(x + 44 + 5, y + 16 + 3) == IV(bars) && P(x, y + 5) == BLACK &&
           P(x + 27, y + 5) == IV(base + b) && P(x + 28, y + 5) == IV(dot) &&            /* the '.' at +27 (its col 0 KEY) */
           P(x + 49, y + 15) == BLACK && P(x + 49, y + 16) == IV(bars) && P(x + 49, y + 26) == BLACK;   /* Bars rows */
}

static void t_draw(void)
{
    struct lane lanes[5];
    u32 pos[5] = {0, 0, 30000, 30000, 30000}, ratio[5] = {0x10000, 0x10000, 0x10000, 0x10000, 0x10000}, p, x;
    s32 cd[5] = {12, -1, 41, 400, 17};
    int k, y, outside = 0;
    mk_images();
    for (p = 0; p < 5; p++)
        mk_grid(&lanes[p]);
    for (k = 0; k <= 3; k++) {
        int gap = 0;
        for (p = 1; p <= 4; p++)
            present_set(p, p >= 2 && p < 2 + (u32)k);
        for (x = 0; x < 53 * 536; x++)
            px[x] = 0x1234;                               /* the arrows' pixels */
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        /* the arrows (columns 0..69 and 466..535) untouched; the 14 columns after the left arrow black */
        for (y = 0; y < 53; y++)
            for (x = 0; x < 536; x++) {
                if ((x < 70 || x >= 466) && P(x, y) != 0x1234)
                    outside++;
                if (x >= 70 && x < C_PNL && P(x, y) != BLACK)
                    gap++;
            }
        CHECK(!outside, "k=%d: %d pixels written outside the band", k, outside);
        CHECK(!gap, "k=%d: %d pixels in the gap next to the left arrow", k, gap);
        CHECK(count_rows(267, WHITE) == 53 && count_rows(268, WHITE) == 53 && count_rows(269, WHITE) == 53 &&
              count_rows(266, WHITE) < 53 && count_rows(270, WHITE) < 53, "k=%d: the 3-px playhead", k);
        /* ours in blue (12 beats = 02.4: red), 21 rows under the orange one */
        CHECK(readout_is(C_RD, RD_Y0 + 21, 0x31b, 0x327, 0x326, 0, 2, 4), "k=%d: our readout 02.4 in red", k);
        if (!k) {
            CHECK(P(300, 26) == DIM, "NO LINK: the centre line");
            CHECK(P(C_LX0 + FADE_N, 3) == WHITE, "NO LINK: the N (after the fade)");
            CHECK(P(C_PNL + 5, RD_Y0 + 5) == BLACK && P(C_RD + 5, RD_Y0 + 5) == BLACK, "NO LINK: no badge, no orange readout");
        } else {
            int h = k == 1 ? 53 : k == 2 ? 26 : 17, i;
            /* the first lane's deck (2): its badge, its readout 41 beats = 10.1 in orange */
            CHECK(P(C_PNL + 1, RD_Y0 + 2) == IV(0x308) && P(C_PNL + BADGE_W - 1, RD_Y0 + 18) == IV(0x308) &&
                  P(C_PNL + BADGE_W, RD_Y0 + 5) == BLACK, "k=%d: the badge of player 2 (18 x 18)", k);
            CHECK(readout_is(C_RD, RD_Y0, 0x333, 0x33f, 0x33e, 1, 0, 1), "k=%d: player 2's readout 10.1 orange", k);
            for (i = 0; i < k; i++) {
                int y0 = i * (h + 1), y1 = y0 + h - 1, mid = y0 + h / 2, any = 0;
                for (x = C_LX0; x < 466; x++)
                    any += P(x, mid) != BLACK && x != 267 && x != 268 && x != 269;
                CHECK(any >= C_LX1 - C_LX0 - 2 - 3 - (k > 1 ? 9 : 0), "k=%d lane %d: waveform across the lanes (%d columns)", k, i, any);
                for (x = C_LX1; x < 466; x++)
                    CHECK(P(x, mid) == BLACK, "k=%d lane %d: the gap to the right arrow (col %u)", k, i, x);
                for (x = C_PNL + PANEL_W; x < C_LX0; x++)
                    CHECK(P(x, mid) == BLACK, "k=%d lane %d: lanes start at %d (col %u)", k, i, C_LX0, x);
                /* the fade: orange red channel ~0 next to the panel, full past FADE_N */
                CHECK(P(C_LX0, mid) == BLACK && (k > 1 || (P(C_LX0 + 1, mid) >> 11) <= 1) && (P(C_LX0 + FADE_N, mid) >> 11) == 31 &&
                      (P(C_LX0 + FADE_N / 2, mid) >> 11) >= 13 && (P(C_LX0 + FADE_N / 2, mid) >> 11) <= 18,
                      "k=%d lane %d: the fade %04x %04x %04x", k, i, P(C_LX0, mid), P(C_LX0 + FADE_N / 2, mid), P(C_LX0 + FADE_N, mid));
                CHECK(P(C_LX1 - 1, mid) == BLACK && (P(C_LX1 - 2, mid) >> 11) <= 1 && (P(C_LX1 - 1 - FADE_N, mid) >> 11) == 31 &&
                      (P(C_LX1 - 1 - FADE_N / 2, mid) >> 11) >= 13 && (P(C_LX1 - 1 - FADE_N / 2, mid) >> 11) <= 18,
                      "k=%d lane %d: the same fade at the right end %04x %04x %04x", k, i, P(C_LX1 - 1, mid),
                      P(C_LX1 - 1 - FADE_N / 2, mid), P(C_LX1 - 1 - FADE_N, mid));
                if (k == 1)
                    CHECK(P(C_LX0 + 1, 4) != BADGE && P(C_LX0 + 1, 22) != BADGE, "k=1: no small badge");
                if (k > 1)
                    CHECK(P(C_LX0 + 1, y0 + ((h - 9) >> 1)) == BADGE && P(C_LX0 + 9, y0 + ((h - 9) >> 1)) == BADGE &&
                          P(C_LX0 + 10, y0 + ((h - 9) >> 1)) != BADGE, "k=%d lane %d: the small badge", k, i);
                if (i + 1 < k)
                    CHECK(P(300, y1 + 1) == SEP, "k=%d: the separator under lane %d", k, i);
                {   /* beat ticks: 120 BPM, n = 0x1aab / 256 = 26.7 ms per column -> a tick every ~18.75 columns */
                    int ticks = 0, red = 0;
                    for (x = C_LX0 + FADE_N; x < C_LX1 - FADE_N; x++) {
                        if (x >= 266 && x <= 270) continue;
                        ticks += P(x, y0) == TICK || P(x, y0) == RED;
                        red += P(x, y0) == RED;
                        if (P(x, y0) == RED || P(x, y0) == TICK)
                            CHECK(P(x, y1) == P(x, y0), "k=%d lane %d: tick top / bottom differ", k, i);
                    }
                    CHECK(ticks >= 11 && ticks <= 14 && red >= 2 && red <= 4, "k=%d lane %d: %d ticks, %d bar starts", k, i, ticks, red);
                }
            }
        }
    }
    {   /* the master's readout when it is a lane: players 2, 3, 4 linked, 3 master (400 beats = 99.4) */
        for (p = 1; p <= 4; p++) present_set(p, p >= 2);
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 3);
        CHECK(P(C_PNL + 1, RD_Y0 + 2) == IV(0x309) && readout_is(C_RD, RD_Y0, 0x333, 0x33f, 0x33e, 9, 9, 4),
              "the master (3) in the panel");
        cd[3] = -1;
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 3);
        CHECK(readout_is(C_RD, RD_Y0, 0x333, 0x33f, 0x33e, 10, 10, 10), "no cue: - - . - in orange");
        cd[0] = 17;
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 3);
        CHECK(readout_is(C_RD, RD_Y0 + 21, 0x2f4, 0x300, 0x2ff, 0, 4, 1), "ours 17 beats = 04.1 blue");
        cd[0] = 12; cd[3] = 400;
    }
    {   /* LEFT playhead: the panel next to the right arrow, the lanes from the left arrow, faded at their right end */
        int outside2 = 0, gap = 0;
        for (p = 1; p <= 4; p++) present_set(p, p == 2);
        pos[2] = 100 + 500 * 60;                         /* a beat exactly at the playhead */
        for (x = 0; x < 53 * 536; x++)
            px[x] = 0x1234;
        draw_band(px, lanes, pos, 0x1aab, ratio, 134, 1, cd, 0);
        for (y = 0; y < 53; y++)
            for (x = 0; x < 536; x++) {
                if ((x < 70 || x >= 466) && P(x, y) != 0x1234)
                    outside2++;
                if (x >= 466 - GAP && x < 466 && P(x, y) != BLACK)
                    gap++;
            }
        CHECK(!outside2 && !gap, "LEFT: outside %d, gap %d", outside2, gap);
        CHECK(P(134, 0) == WHITE && P(133, 0) == WHITE, "LEFT playhead at 134");
        CHECK(P(134 + 75, 0) == RED || P(134 + 75, 0) == TICK || P(134 + 74, 0) == TICK || P(134 + 74, 0) == RED,
              "the 4th beat after the playhead ~75 columns right");
        CHECK(P(L_PNL + 1, RD_Y0 + 2) == IV(0x308) && readout_is(L_RD, RD_Y0, 0x333, 0x33f, 0x33e, 1, 0, 1) &&
              readout_is(L_RD, RD_Y0 + 21, 0x31b, 0x327, 0x326, 0, 2, 4), "LEFT: the panel at %d", L_PNL);
        CHECK(P(70, 26) == BLACK && P(72, 26) == BLACK && P(L_LX0, 26) == BLACK && (P(L_LX0 + 1, 26) >> 11) <= 1 &&
              (P(L_LX0 + FADE_N / 2, 26) >> 11) >= 13 && (P(L_LX0 + FADE_N / 2, 26) >> 11) <= 18 &&
              (P(L_LX0 + FADE_N, 26) >> 11) == 31, "LEFT: lanes from %d, faded at the arrow end too", L_LX0);
        CHECK(P(L_LX1 - 1, 26) == BLACK && (P(L_LX1 - 2, 26) >> 11) <= 1 && (P(L_LX1 - 1 - FADE_N / 2, 26) >> 11) >= 13 &&
              (P(L_LX1 - 1 - FADE_N / 2, 26) >> 11) <= 18 && (P(L_LX1 - 1 - FADE_N, 26) >> 11) == 31 && P(L_LX1, 26) == BLACK,
              "LEFT: lanes to %d, the same fade at the panel end", L_LX1 - 1);
    }
    {   /* ratio 2 (the other deck twice as fast): beats twice as dense */
        int t1 = 0, t2 = 0;
        pos[2] = 30000;
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        for (x = 70; x < 466; x++) t1 += px[x] == TICK || px[x] == RED;
        ratio[2] = 0x20000;
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        for (x = 70; x < 466; x++) t2 += px[x] == TICK || px[x] == RED;
        CHECK(t2 >= 2 * t1 - 2 && t2 <= 2 * t1 + 2, "ratio x2: %d ticks vs %d", t2, t1);
        ratio[2] = 0x10000;
    }
    {   /* the own deck is never a lane (present like the others) */
        for (p = 1; p <= 4; p++) present_set(p, p <= 2);
        memset(px, 0, sizeof px);
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 1);
        CHECK(P(C_PNL + 1, RD_Y0 + 2) == IV(0x308) && P(300, 26) != SEP && P(C_LX0 + 1, 22) != BADGE,
              "own deck: one full lane (player 2), even as the master");
        present_set(1, 0);
    }
    {   /* a lane without its data: the dim line, no waveform */
        lanes[2].state = L_FETCH;
        memset(px, 0, sizeof px);
        draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        CHECK(P(300, 26) == DIM && P(300, 20) == BLACK, "fetching: the dim line only");
        lanes[2].state = L_READY;
    }
    {   /* the signature changes with the position and the readouts */
        u32 s1, s2, s3;
        s1 = draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        pos[2] += 7;
        s2 = draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        cd[2]--;
        s3 = draw_band(px, lanes, pos, 0x1aab, ratio, 268, 1, cd, 0);
        CHECK(s1 != s2 && s2 != s3, "signature");
    }
}

/* the zoom: our detail's scale at zoom 0..4; beat ticks at the beat spacing of our view, a beat on the playhead */
static void t_zoom(void)
{
    struct lane lanes[5];
    u32 pos[5] = {0}, ratio[5] = {0x10000, 0x10000, 0x10000, 0x10000, 0x10000}, p, z;
    s32 cd[5] = {-1, -1, -1, -1, -1};
    for (p = 0; p < 5; p++)
        mk_grid(&lanes[p]);
    for (p = 1; p <= 4; p++) present_set(p, p == 2);
    for (z = 0; z <= 5; z++) {
        u32 m = mspc_of_zoom(z), zz = z > 4 ? 4 : z, k, hit = 0, tried = 0;
        double cpb;
        CHECK(m == (16u >> zz) * 20 * 256 / 3, "zoom %u: %u /256 ms per column", z, m);
        cpb = 500.0 * 256 / m;                           /* 120 BPM: columns per beat in our view */
        pos[2] = 100 + 500 * 200;                        /* beat 200 exactly at the playhead */
        memset(px, 0, sizeof px);
        draw_band(px, lanes, pos, m, ratio, 268, 1, cd, 0);
        for (k = 1; k < 60; k++) {                       /* beats right of the playhead, past the fade */
            int c = 268 + (int)(k * cpb + 0.5), d, f = 0;
            if (c >= C_LX1 - FADE_N - 1)
                break;
            tried++;
            for (d = -1; d <= 1; d++)
                f |= P(c + d, 0) == TICK || P(c + d, 0) == RED;
            hit += zz >= 2 || k % 4 == 0 ? f : !f;       /* zoom 0 / 1: bars only (the 700's detail draws bar ticks only) */
        }
        CHECK(tried >= 2 && hit == tried, "zoom %u: %u / %u beats at their columns (%.2f per beat)", z, hit, tried, cpb);
        CHECK(P(268 - (int)(cpb * 4 + 0.5), 0) == RED || P(268 - (int)(cpb * 4 + 0.5) - 1, 0) == RED ||
              P(268 - (int)(cpb * 4 + 0.5) + 1, 0) == RED || 268 - cpb * 4 < C_LX0 + FADE_N, "zoom %u: the bar start 4 beats back", z);
    }
}

/* the status row's countdown: u16 at +0xa4, 0x1ff and above = none */
static void t_cd(void)
{
    uptr rw = row(2);
    u32 v;
    for (v = 0; v < 0x10000; v += 7) {
        u16 h = (u16)v;
        memcpy((void *)(rw + 0xa4), &h, 2);
        memset((void *)(rw + 0xa6), 0x5a, 2);
        CHECK(other_cd(rw) == (v >= 0x1ff ? -1 : (s32)v), "other_cd %#x -> %d", v, other_cd(rw));
    }
}

/* ---- the fetch scheduler: one request at a time, own deck / absent / non-rekordbox decks skipped, buffers freed */
static void t_fetch(void)
{
    u32 p;
    static u8 a1[8], a2[8];
    memset(&ST, 0, sizeof ST);
    h_nposts = 0;
    for (p = 1; p <= 4; p++) {
        present_set(p, 1);
        w32(row(p) + 0x28, (0x01u << 16) | (3u << 8) | p);    /* type 1 (rekordbox), slot 3, source p */
        w32(row(p) + 0x2c, 100 + p);
    }
    w32(row(3) + 0x28, (0x02u << 16) | (3u << 8) | 3);        /* player 3: not a rekordbox track */
    fetch_step(1);
    CHECK(h_nposts == 1 && h_posts[0].player == 2 && h_posts[0].id == 102 && ST.lane[2].state == L_FETCH,
          "first request: player 2 (%d posts, player %u)", h_nposts, h_posts[0].player);
    ST.res.busy = 1;
    fetch_step(1);
    CHECK(h_nposts == 1, "busy: no second request");
    /* the DbCli task's result */
    ST.res.player = 2; ST.res.key0 = R32(row(2) + 0x28); ST.res.id = 102; ST.res.status = 0;
    ST.res.wf = wf; ST.res.wf_n = 100; ST.res.buf_wf = a1; ST.res.grid = grid; ST.res.grid_n = 400; ST.res.buf_grid = a2;
    ST.res.seq++; ST.res.busy = 0;
    fetch_step(1);
    CHECK(ST.lane[2].state == L_READY && ST.lane[2].buf_wf == a1 && ST.lane[2].wf_n == 100, "player 2 ready");
    CHECK(h_nposts == 2 && h_posts[1].player == 4 && h_posts[1].id == 104, "then player 4 (player 3 skipped)");
    ST.res.busy = 0;
    fetch_step(1);
    CHECK(h_nposts == 2 && ST.lane[3].state == L_EMPTY, "player 3 never fetched, nothing more to ask");
    /* player 2 loads another track: its old buffers go with the new request */
    w32(row(2) + 0x2c, 202);
    fetch_step(1);
    CHECK(h_nposts == 3 && h_posts[2].id == 202 && h_posts[2].f1 == a1 && h_posts[2].f2 == a2 && !ST.lane[2].buf_wf,
          "a new track: the old buffers freed with the request");
    ST.res.busy = 0;
    /* a result nobody asked for (an old request's): freed, not installed */
    ST.res.player = 2; ST.res.id = 999; ST.res.buf_wf = a1; ST.res.buf_grid = 0; ST.res.seq++;
    fetch_step(1);
    CHECK(h_nposts == 4 && h_posts[3].id == 0 && h_posts[3].f1 == a1, "stale result freed (%d)", h_nposts);
    ST.res.busy = 0;
    w32(row(2) + 0x2c, 303);
    fetch_step(1);
    CHECK(h_nposts == 5 && h_posts[4].id == 303, "then the new track asked");
    ST.res.busy = 0;
    /* player 4 leaves the link: its buffers freed */
    ST.lane[4].state = L_READY; ST.lane[4].buf_wf = a2;
    present_set(4, 0);
    fetch_step(1);
    CHECK(h_nposts == 6 && h_posts[5].id == 0 && h_posts[5].f1 == a2 && ST.lane[4].state == L_EMPTY, "absent: freed");
    ST.res.busy = 0;
    /* the mailbox refuses: tried again later, buffers kept */
    h_post_ok = 0;
    w32(row(2) + 0x2c, 404);
    ST.lane[2].buf_wf = a1;
    fetch_step(1);
    CHECK(ST.lane[2].state == L_EMPTY && ST.lane[2].buf_wf == a1, "not posted: buffers kept, retried later");
    h_post_ok = 1;
    /* a failed fetch: asked again after RETRY_FRAMES frames, at most RETRIES times; a new track resets the count */
    {
        int n0, i;
        h_post_ok = 1;
        ST.res.busy = 0;
        fetch_step(1);                                    /* player 2's 404 posted */
        ST.res.player = 2; ST.res.key0 = R32(row(2) + 0x28); ST.res.id = 404; ST.res.status = 2;
        ST.res.wf = 0; ST.res.buf_wf = 0; ST.res.grid = 0; ST.res.buf_grid = 0; ST.res.seq++; ST.res.busy = 0;
        fetch_step(1);
        CHECK(ST.lane[2].state == L_FAIL, "fetch failed: L_FAIL");
        n0 = h_nposts;
        ST.frames += RETRY_FRAMES - 1;
        fetch_step(1);
        CHECK(h_nposts == n0, "not asked again before RETRY_FRAMES");
        ST.frames += 1;
        fetch_step(1);
        CHECK(h_nposts == n0 + 1 && h_posts[n0].id == 404 && ST.lane[2].tries == 1, "asked again after RETRY_FRAMES");
        for (i = 0; i < RETRIES + 5; i++) {
            ST.res.busy = 0; ST.res.seq++;
            fetch_step(1);
            ST.frames += RETRY_FRAMES;
            fetch_step(1);
        }
        CHECK(ST.lane[2].tries == RETRIES && ST.lane[2].state == L_FAIL, "at most RETRIES (%u)", ST.lane[2].tries);
        n0 = h_nposts;
        ST.res.busy = 0;
        w32(row(2) + 0x2c, 505);
        fetch_step(1);
        CHECK(h_nposts == n0 + 1 && ST.lane[2].tries == 0, "a new track: asked, count reset");
    }
}

static void t_pm(void)
{
    u32 v;
    for (v = 0; v < 256; v++) {
        *(u8 *)FW_PMS = (u8)v;
        *(u8 *)(FW_PMS + 1) = 0xa5;
        CHECK(pm_type() == (v <= 2 ? v : 0), "pm_type %u -> %u", v, pm_type());
    }
    *(u8 *)(FW_PMS + 1) = 0;
    *(u8 *)FW_PMS = 2;
    CHECK(pm_type() == 0, "not valid: TYPE 1");
}

int main(void)
{
    t_arith();
    t_conv();
    t_track();
    t_digits();
    t_draw();
    t_cd();
    t_zoom();
    t_fetch();
    t_pm();
    printf("%s: %d checks, %d failed\n", fails ? "FAIL" : "ok", checks, fails);
    return fails != 0;
}
