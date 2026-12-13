/* stacked.c - PHASE METER STACKED for the XDJ-700 (Combined).
 *
 * Stacked waveforms as a 3rd option in place of the 2 phase meter types; touching the area in the main playback screen
 * changes between the phase meter types and the stacked waveform.  The reference (github.com/spotdgtl/xdj-1000mk2-plus,
 * MIT, a binary patch for the XDJ-1000MK2: no source of the view is published; only its README and screenshots were
 * used) shows, where the phase meter is, the linked deck's detail waveform at the same
 * scale as the own one, beats lined up, with its own playhead line and beat ticks.  This is a clean implementation for the
 * 700, written from those pictures and the 700's own data:
 *
 *   look      the CDJ-3000's stacked waveform: next to the
 *             1-beat arrow a panel with the other deck's player badge (the stock MASTER PLAYER n badge's box) and its
 *             "xx.x Bars" in orange, ours in blue under it (the stock countdown images and digit rule of FUN_08dc32b4,
 *             red at <= 16 beats as the stock readouts; no ms value); the lanes faded from black at both ends
 *             (CDJ-3000: a linear ramp, 36 columns; both ends in both layouts and 3 px from the arrow); the panel at
 *             the left arrow (14 px gap: the stock "Bars" <-> right arrow
 *             gap, the closest a phase meter element comes to an arrow; as far left as possible), at the right
 *             arrow with the LEFT playhead (whose column it would cover)
 *   lanes     one lane per OTHER linked player that is on the network (status table, players 1..4 except our own), in
 *             player order: 1 lane = rows 0..52, 2 lanes = 26 rows each, 3 lanes = 17 rows each (a separator row between,
 *             a small orange player badge on each); no other player: an empty lane area with "NO LINK" (our readout
 *             stays); the panel's deck = the tempo master if it is a lane, else the first lane
 *   lane      the player's PWV3 detail waveform (height = byte & 31 mirrored about the lane's centre row, whiteness =
 *             byte >> 5 -> an orange..white palette: the other deck's colour), beat ticks on the lane's top and bottom
 *             rows from its PQTZ beat grid (bar start red, other beats grey); no track / not rekordbox / not fetched
 *             yet: a dim centre line
 *   scale     what the own detail waveform shows: one column = 1 << (4 - zoom) own entries (the rasterizer's rule) =
 *             n * 20/3 ms of own track time = n * 20/3 * pitch_other / pitch_own ms of the other track (real time), so two
 *             synced decks' beats meet at the same columns
 *   playhead  the own detail's playhead column (CENTER / LEFT: Tweaks s12 WS; the wide stage's or the stock geometry),
 *             a white line over all lanes; each lane's position sits on it
 *   position  per lane, from the 700's LINK state: the status row's beat number N and play / pitch, the beat packets'
 *             beat-in-bar byte (a change = a beat packet arrived, at most one GUI frame ago), the grid's beat times:
 *             playing = extrapolated with the pitch between beats, pulled half-way to the grid at each beat packet (a
 *             jump over 150 ms snaps); paused = held, or the grid time of beat N when N says it is elsewhere
 *   data      the other deck's beat grid and detail waveform (its PQTZ and PWV3), asked from its database server over
 *             LINK with the dbserver's own beat grid (0x2204 -> 0x4602) and waveform detail (0x2904 -> 0x4a02) requests,
 *             through the 700's stock request functions (FUN_08b7612e / FUN_08b775f4, the ones its own LINK loads use;
 *             the 0x2c04 tag request serves only tags the stock ANLZ parser does not know - PWV4..PWV7 - and answered
 *             PQTZ / PWV3 empty), in the DbCli task: the GUI posts our message 0x434 (magic 'STKD') to
 *             the DbCli mailbox (one at a time); the DbCli dispatcher hook runs the fetch (the 700's own connection
 *             lookup, as the stock h433), keeps the two reply buffers (heap blocks) and publishes them; buffers a lane
 *             gives up go back to the heap in the DbCli task (with the next request)
 *   drawing   node 56 of the main panel is Beat Jump's arrows image (one 536 x 53 image, its middle transparent): the band
 *             is drawn into that image's unpack slot, columns 70..465 (screen x 168..563, between the arrows: the whole
 *             phase meter area), opaque (the panel's stock images read in place from the image directory), after the arrows' lookup has put the arrows (with their pressed state) there;
 *             SetImage on node 56 marks the panel for a redraw - only when something changed
 *   touch     a tap on the phase meter area of the main screen (x 168..563, y 111..163) steps PHASE METER TYPE 1 ->
 *             TYPE 2 -> STACKED -> TYPE 1 (Tweaks s10 pm_set: PMS + the settings record)
 */
#include "fw.h"

typedef unsigned int u32;
typedef int s32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef unsigned long long u64;
typedef u32 __attribute__((may_alias)) u32a;   /* two pixels at once (the band's clear) */
typedef unsigned long uptr;                     /* an address (32 bits on the SH-4; the host test runs it 64-bit) */

#define R8(a)  (*(volatile u8 *)(a))
#define R32(a) (*(volatile u32 *)(a))

#ifdef HOST
#include "host.h"                                       /* the unit test's stand-ins (test_stacked.c) */
#else
extern void fpfix(void);                        /* entry.S: FPSCR.PR / SZ = 0 before a firmware call */
extern void cache_wb(const void *p, u32 n);     /* entry.S: ocbp over [p, p + n), synco */
#endif

/* ------------------------------------------------------------------------------------------- arithmetic (no libgcc) */
static u32 udiv(u32 n, u32 d)
{
    u32 q = 0, r = 0;
    int i;
    if (!d)
        return 0;
    for (i = 31; i >= 0; i--) {
        r = (r << 1) | ((n >> i) & 1);
        if (r >= d) {
            r -= d;
            q |= 1u << i;
        }
    }
    return q;
}

static s32 sdiv(s32 n, s32 d)
{
    int neg = (n < 0) != (d < 0);
    u32 q = udiv(n < 0 ? (u32)-n : (u32)n, d < 0 ? (u32)-d : (u32)d);
    return neg ? -(s32)q : (s32)q;
}

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
static u32 be16(const u8 *p) { return (u32)p[0] << 8 | p[1]; }

/* ms -> PWV3 entry (150 per second): ms * 0.15, by a 32 x 32 -> 64 multiply */
static u32 ms_entry(u32 ms) { return (u32)(((u64)ms * 644245095u) >> 32); }

/* ------------------------------------------------------------------------------------------------------ the state */
struct lane {
    u32 key0, id;                   /* the track it holds / fetches (status row +0x28 / +0x2c) */
    u8 state;                       /* L_EMPTY, L_FETCH, L_READY, L_FAIL */
    u8 last_bib, playing, synced;
    const u8 *wf;  u32 wf_n;        /* PWV3 entries (inside buf_wf) */
    const u8 *grid; u32 grid_n;     /* PQTZ entries, 8 bytes each (inside buf_grid) */
    void *buf_wf, *buf_grid;        /* the reply heap blocks (freed in the DbCli task) */
    s32 b;                          /* the grid index of the last beat seen, -1 unknown */
    u32 last_N;
    u32 anchor_ms, anchor_t;        /* position = anchor_ms + (now - anchor_t) * pitch while playing */
    u32 pitch;                      /* status +0x8c, 0x100000 = x1 */
    u32 retry, tries;               /* L_FAIL: asked again from frame `retry` on (every ~3 s, at most RETRIES times) */
};
enum { L_EMPTY, L_FETCH, L_READY, L_FAIL };
#define RETRY_FRAMES 90             /* ~3 s at the GUI's 30 fps */
#define RETRIES 20

/* the one request in flight: GUI -> DbCli (msg) and back (res); busy is set by the GUI, cleared by the DbCli task last */
struct res {
    volatile u32 busy;
    u32 seq;                        /* bumped by the DbCli task with every result */
    u32 player, key0, id, status;
    const u8 *wf; u32 wf_n; const u8 *grid; u32 grid_n; void *buf_wf, *buf_grid;
};

struct st {
    struct lane lane[5];            /* by player number 1..4 */
    struct res res;
    u32 seen_seq;
    volatile u32 touch_pend;        /* taps not acted on (touch task -> GUI) */
    u32 active;                     /* STACKED was drawn last frame */
    u32 slot_p;                     /* the arrows' pressed state in the slot (0..2), 3 = unknown */
    u32 sig;                        /* the last frame's picture signature */
    u32 frames, drawn;              /* counters (diagnostics) */
    u32 t_draw_max, t_draw_sum;     /* draw time in ms (diagnostics: the frame-time measurement) */
    u32 posts, fetch_ok, fetch_fail, frees;
    u32 hidden;                     /* the stock phase meter nodes we hid (bit i = PM_NODES[i]) */
};
struct st ST;                       /* .bss: zero in the image */

/* ---------------------------------------------------------------------------------------------- firmware calls */
#ifndef HOST
static u32 now_ms(void)
{
    u32 t[2];
    fpfix();
    ((void (*)(u32 *))FW_GETTIM)(t);
    return t[1];
}
#endif

static u32 own_player(void) { return R32(FW_OWN_NUM); }
static uptr row(u32 p) { return FW_STATUS + p * FW_STATUS_SZ; }
static int present(u32 p) { return R32(FW_PRESENT + p * FW_PRESENT_SZ) != 0; }

/* a status row's cue countdown (dysentery: status +0xa4, beats to the next cue, 0x1ff = none) -> beats or -1 */
static s32 other_cd(uptr rw)
{
    u32 v = *(volatile u16 *)(rw + FW_CD_OFF);
    return v >= 0x1ff ? -1 : (s32)v;
}

/* the PHASE METER type: 0 TYPE 1, 1 TYPE 2, 2 STACKED (Tweaks s10 PMS: +0 type, +1 valid) */
static u32 pm_type(void)
{
    if (R8(FW_PMS + 1) != FW_PMS_VALID)
        return 0;
    return R8(FW_PMS) <= 2 ? R8(FW_PMS) : 0;
}

/* ------------------------------------------------------------------------------------------------ the DbCli side */
#ifndef HOST
static void fw_free(void *p)
{
    if (p) {
        fpfix();
        ((void (*)(void *))FW_F_FREE)(p);
        ST.frees++;
    }
}
#endif

/* the dbserver's replies, as the stock clients read them (beat-link's BeatGrid / WaveformDetail): a 20-byte head (the
 * server's own struct; the stock client rewrites its +16 to point at +20), then the data */
#define RHEAD 20

/* beat grid (0x2204 -> 0x4602): 16-byte little-endian beats {u16 beat in bar 1..4, u16 tempo x 100, u32 time ms, 8 more},
 * rewritten in place to PQTZ's 8-byte big-endian entries {u16 beat in bar, u16 tempo, u32 time} (what the lanes read;
 * entry i is written at 8 i, below every beat not yet read).  -> the entries + their count, or 0 (no beat, a beat in bar
 * outside 1..4, a time not after the one before) */
const u8 *grid_conv(u8 *buf, u32 len, u32 *count)
{
    u32 n, i, last = 0;
    if (!buf || len < RHEAD + 16)
        return 0;
    n = (len - RHEAD) >> 4;
    for (i = 0; i < n; i++) {
        const u8 *b = buf + RHEAD + 16 * i;
        u8 *d = buf + 8 * i;
        u32 bib = b[0] | (u32)b[1] << 8, tempo = b[2] | (u32)b[3] << 8;
        u32 ms = b[4] | (u32)b[5] << 8 | (u32)b[6] << 16 | (u32)b[7] << 24;
        if (bib < 1 || bib > 4 || (i && ms <= last))
            return 0;
        last = ms;
        d[0] = 0; d[1] = (u8)bib; d[2] = (u8)(tempo >> 8); d[3] = (u8)tempo;
        d[4] = (u8)(ms >> 24); d[5] = (u8)(ms >> 16); d[6] = (u8)(ms >> 8); d[7] = (u8)ms;
    }
    *count = n;
    return buf;
}

/* waveform detail (0x2904 -> 0x4a02): one PWV3 byte per 1/150 s after the head.  -> the entries + their count, or 0 */
const u8 *wave_body(const u8 *buf, u32 len, u32 *count)
{
    if (!buf || len <= RHEAD)
        return 0;
    *count = len - RHEAD;
    return buf + RHEAD;
}

#ifndef HOST
/* the DbCli handler of our message (entry.S st_disp: id 0x434, magic 'STKD' at +0x2c): +0x24 key word 0, +0x28 the
 * rekordbox id (0 = only free), +0x30 the player, +0x34 / +0x38 buffers to free */
void st_dbcli(u32 msg)
{
    struct res *r = &ST.res;
    u32 key[2], ctx, st, cctx, len, n, r0, player = R32(msg + 0x30), key0 = R32(msg + 0x24), id = R32(msg + 0x28);
    u8 *bw = 0, *bg = 0;
    const u8 *wf = 0, *grid = 0;
    u32 wf_n = 0, grid_n = 0, status = 1;

    fw_free((void *)R32(msg + 0x34));
    fw_free((void *)R32(msg + 0x38));
    if (!id)
        goto publish;
    ctx = R32(FW_DBCTX);
    if (!ctx)
        goto publish;
    fpfix();
    ((void (*)(u32 *, u32))FW_KPACK)(key, key0);
    fpfix();
    ((void (*)(u32 *, u32))FW_KID)(key, id);
    if (((u8 *)key)[2] != 1 || key[1] == 0xffffffffu)
        goto publish;                                   /* not a rekordbox track */
    fpfix();
    st = ((u32 (*)(u32))FW_CSTATE)(R32(ctx + 0x6c34));
    fpfix();
    n = ((u32 (*)(u32))FW_SLOTMAP)(((u8 *)key)[1]);
    fpfix();
    cctx = st == 40 ? ((u32 (*)(u32, u32, u32))FW_CONN28)(ctx, ((u8 *)key)[0], n)
                    : ((u32 (*)(u32, u32 *, u32))FW_CONNGET)(ctx, key, n);
    if (!cctx)
        goto publish;
    if (R32(cctx + 8) && R32(cctx)) {               /* (the request functions check these + the link themselves) */
        u16 h = 0;
        len = 0;
        fpfix();
        r0 = ((u32 (*)(u32, u32, u32 *, u8 **, u16 *))FW_WGRID)(cctx, id, &len, &bg, &h);
        if (r0 == 1)
            grid = grid_conv(bg, len, &grid_n);
        len = 0;
        fpfix();
        r0 = ((u32 (*)(u32, u32, u32 *, u8 **))FW_WWAVE)(cctx, id, &len, &bw);
        if (r0 == 1)
            wf = wave_body(bw, len, &wf_n);
    }
    fpfix();
    ((void (*)(u32))FW_CREL)(cctx);
    if (!grid) {
        fw_free(bg);
        bg = 0;
        grid_n = 0;
    }
    if (!wf) {
        fw_free(bw);
        bw = 0;
        wf_n = 0;
    }
    status = wf ? 0 : 2;
    if (wf) ST.fetch_ok++; else ST.fetch_fail++;
publish:
    r->player = player;
    r->key0 = key0;
    r->id = id;
    r->status = status;
    r->wf = wf; r->wf_n = wf_n; r->buf_wf = bw;
    r->grid = grid; r->grid_n = grid_n; r->buf_grid = bg;
    r->seq++;
    r->busy = 0;                                        /* last: the GUI may look now */
}

/* GUI: post our message to the DbCli mailbox -> 1 posted */
static int post(u32 player, u32 key0, u32 id, void *f1, void *f2)
{
    u32 ok;
    ST.res.busy = 1;
    fpfix();
    ok = ((u32 (*)(u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32, u32))FW_POST)(
        0x434, R32(FW_MBX), 0, key0, id, FW_MAGIC, player, (u32)f1, (u32)f2, 0, 0, 0, 0, 0);
    if (ok != 1) {
        ST.res.busy = 0;
        return 0;
    }
    ST.posts++;
    return 1;
}
#endif

/* GUI: take a published result; ask for what a lane needs (one request at a time) */
static void fetch_step(u32 own)
{
    u32 p;
    struct res *r = &ST.res;
    if (r->busy)
        return;
    if (r->seq != ST.seen_seq) {
        struct lane *L;
        ST.seen_seq = r->seq;
        if (r->player >= 1 && r->player <= 4 && r->id) {
            L = &ST.lane[r->player];
            if (L->state == L_FETCH && L->key0 == r->key0 && L->id == r->id) {
                L->wf = r->wf; L->wf_n = r->wf_n; L->buf_wf = r->buf_wf;
                L->grid = r->grid; L->grid_n = r->grid_n; L->buf_grid = r->buf_grid;
                L->state = r->status ? L_FAIL : L_READY;
                L->retry = ST.frames + RETRY_FRAMES;
                L->b = -1;
                L->synced = 0;
            } else if (r->buf_wf || r->buf_grid) {
                post(0, 0, 0, r->buf_wf, r->buf_grid);  /* nobody wants them any more: back to the heap */
                return;
            }
        }
    }
    for (p = 1; p <= 4; p++) {
        struct lane *L = &ST.lane[p];
        uptr rw = row(p);
        u32 key0 = R32(rw + 0x28), id = R32(rw + 0x2c);
        int want = p != own && present(p) && (key0 & 0xff0000) == 0x010000 && id != 0;
        if (!want) {
            if (L->state != L_EMPTY || L->buf_wf || L->buf_grid) {
                void *a = L->buf_wf, *b = L->buf_grid;
                L->state = L_EMPTY; L->key0 = L->id = 0;
                L->wf = L->grid = 0; L->wf_n = L->grid_n = 0; L->buf_wf = L->buf_grid = 0;
                if (a || b) {
                    post(0, 0, 0, a, b);
                    return;
                }
            }
            continue;
        }
        if (L->key0 == key0 && L->id == id && L->state != L_EMPTY &&
            (L->state != L_FAIL || (s32)(ST.frames - L->retry) < 0 || L->tries >= RETRIES))
            continue;
        {
            void *a = L->buf_wf, *b = L->buf_grid;
            L->tries = L->state == L_FAIL && L->key0 == key0 && L->id == id ? L->tries + 1 : 0;   /* a failed track asked again, else a fresh ask */
            L->wf = L->grid = 0; L->wf_n = L->grid_n = 0; L->buf_wf = L->buf_grid = 0;
            L->key0 = key0; L->id = id; L->state = L_FETCH;
            if (!post(p, key0, id, a, b)) {
                L->state = L_EMPTY;                     /* not posted: try again next frame (buffers kept) */
                L->buf_wf = a; L->buf_grid = b;
            }
            return;
        }
    }
}

/* ------------------------------------------------------------------------------------------------------- position */
static u32 grid_ms(const struct lane *L, u32 i) { return be32(L->grid + 8 * i + 4); }
static u32 grid_bib(const struct lane *L, u32 i) { return be16(L->grid + 8 * i); }

u32 lane_est(const struct lane *L, u32 now)
{
    u32 dt;
    if (!L->playing)
        return L->anchor_ms;
    dt = now - L->anchor_t;
    if (dt > 10000)
        dt = 10000;
    return L->anchor_ms + (u32)(((u64)dt * L->pitch) >> 20);
}

/* one frame of a lane's position: N = status beat number (1-based), bib = the beat packets' beat-in-bar byte */
void lane_track(struct lane *L, u32 now, u32 N, u32 bib, int playing, u32 pitch)
{
    u32 e;
    if (!L->grid_n) {
        L->playing = 0;
        return;
    }
    if (pitch < 0x10000 || pitch > 0x400000)
        pitch = 0x100000;
    e = lane_est(L, now);
    if (playing != L->playing) {                        /* start / stop: continue from where it is */
        L->anchor_ms = e;
        L->anchor_t = now;
        L->playing = playing;
    }
    L->pitch = pitch;
    if (!L->synced) {                                   /* first frame with a grid: beat N's time */
        if (N >= 1 && N <= L->grid_n) {
            L->anchor_ms = grid_ms(L, N - 1);
            L->b = N - 1;
        } else
            L->anchor_ms = 0;
        L->anchor_t = now;
        L->synced = 1;
        L->last_bib = bib;
        L->last_N = N;
        return;
    }
    if (bib != L->last_bib && playing) {                /* a beat packet: which beat? */
        s32 nb = -1, c;
        /* the next beat - unless the status beat number says the deck is elsewhere (a jump whose landing beat happens
         * to have the next beat's beat-in-bar) */
        if (L->b >= 0 && (u32)L->b + 1 < L->grid_n && grid_bib(L, L->b + 1) == bib &&
            (N < 1 || ((s32)N - 2 - L->b <= 2 && (s32)N - 2 - L->b >= -2)))
            nb = L->b + 1;
        else if (N >= 1) {
            static const signed char off5[5] = {0, 1, -1, 2, -2};
            int k;
            for (k = 0; k < 5 && nb < 0; k++) {
                c = (s32)N - 1 + off5[k];
                if (c >= 0 && (u32)c < L->grid_n && grid_bib(L, c) == bib)
                    nb = c;
            }
        }
        if (nb >= 0) {
            u32 t = grid_ms(L, nb);
            s32 err = (s32)(t - e);
            L->anchor_ms = (err > 150 || err < -150) ? t : (u32)((s32)e + (err >> 1));
            L->anchor_t = now;
            L->b = nb;
            e = L->anchor_ms;
        }
    }
    if (N != L->last_N && N >= 1 && N <= L->grid_n) {
        u32 t0 = grid_ms(L, N - 1), t1 = N < L->grid_n ? grid_ms(L, N) : t0 + 2000;
        u32 slack = playing ? 300 : 60;
        if (e + slack < t0 || e > t1 + slack) {          /* beat N says it is elsewhere (a jump, a search): snap */
            L->anchor_ms = t0;
            L->anchor_t = now;
            L->b = N - 1;
        }
    } else if (!playing && N >= 1 && N <= L->grid_n) {
        u32 t0 = grid_ms(L, N - 1), t1 = N < L->grid_n ? grid_ms(L, N) : t0 + 2000;
        if (e + 60 < t0 || e > t1 + 60) {
            L->anchor_ms = t0;
            L->anchor_t = now;
            L->b = N - 1;
        }
    }
    L->last_bib = bib;
    L->last_N = N;
}

/* ---------------------------------------------------------------------------------------------------- drawing */
#define BAND_X0 70                  /* slot columns of the band (screen x 168..563): between the two 1-beat arrows */
#define BAND_X1 466
#define ROWS 53
#define SLOT_W 536
#define BLACK 0x0000
#define SEP   0x2104
#define DIM   0x4208
#define WHITE 0xffff
#define RED   0xf800
#define TICK  0x8410
#define BADGE 0xfb80                /* the stock badge orange (255, 113, 0) */
#define KEY   0xf81f                /* the 700 images' transparent colour */
/* the readout panel (CDJ-3000: the other deck's badge, its "xx.x Bars" in orange, ours in blue under it): measured on
 * the stock TYPE 1 screen - "Bars" ends 14 px before the right 1-beat arrow (the closest any phase meter element comes
 * to an arrow), the readout's parts at +0 / +13 (digits) / +27 (.) / +31 (digit) / +44 (Bars, 16 rows down), the two
 * readouts 21 rows apart */
#define GAP     14                  /* panel <-> 1-beat arrow */
#define BADGE_W 18                  /* the stock MASTER PLAYER n badge's box (image cols 57..74, rows 1..18) */
#define RD_W    76                  /* one readout: digits, '.', digit, Bars (its image to +75, ink to +72) */
#define PANEL_W (BADGE_W + 5 + RD_W)
#define LANE_GAP 3                  /* panel <-> lanes (6 from the Bars ink), and 1-beat arrow <-> lanes */
#define RD_Y0   4                   /* the orange readout's top row; blue 21 rows lower (45 rows in all, centred) */
#define FADE_N  36                  /* the lanes' fade at both ends (CDJ-3000: ~52 px at its scale, linear) */
#define BARS_ONLY 10240u         /* our view's /256 ms per column from which only bars are ticked (the 700's detail draws
                                 * bar ticks only at zoom 0 / 1): between zoom 2 (6826) and zoom 1 (13653) */

static const u16 PAL[8] = {         /* PWV3 whiteness 0..7: orange (255, 113, 0) .. (255, 235, 200), the other deck's colour */
    0xfb80, 0xfc03, 0xfca7, 0xfd2a, 0xfdae, 0xfe51, 0xfed5, 0xff59};

/* the stock countdown images (FUN_08dc32b4's tables): set 0 red (<= 16 beats), 1 orange (other deck), 2 blue (own);
 * digits 0..9 at DIG + d, '-' at DIG + 10 */
static const u16 IDIG[3] = {0x31b, 0x333, 0x2f4}, IDOT[3] = {0x327, 0x33f, 0x300}, IBARS[3] = {0x326, 0x33e, 0x2ff};
#define IBADGE 0x307                /* MASTER PLAYER 1..4 = 0x307..0x30a */

/* 3 x 5 glyphs for "NO LINK" and the small lane badges' digits (bit 2 = left column) */
static const u8 FONT[][5] = {
    {7, 5, 7, 4, 4},  /* P */  {2, 6, 2, 2, 7},  /* 1 */  {6, 1, 2, 4, 7},  /* 2 */  {6, 1, 2, 1, 6},  /* 3 */
    {5, 5, 7, 1, 1},  /* 4 */  {5, 7, 7, 7, 5},  /* N */  {7, 5, 5, 5, 7},  /* O */  {4, 4, 4, 4, 7},  /* L */
    {7, 2, 2, 2, 7},  /* I */  {5, 6, 4, 6, 5},  /* K */  {0, 0, 0, 0, 0}}; /* space */

static void glyph(u16 *px, int x, int y, int g, u16 c)
{
    int r, k;
    for (r = 0; r < 5; r++)
        for (k = 0; k < 3; k++)
            if (FONT[g][r] & (4 >> k))
                px[(y + r) * SLOT_W + x + k] = c;
}

/* the fade's brightness of column i (0 = a lane's outermost column, black) in 1/256, linear to full at FADE_N */
static u32 fade_f(u32 i) { return i >= FADE_N ? 256 : udiv(i * 256, FADE_N); }

static u16 shade(u16 c, u32 f)
{
    return (u16)((((c >> 11) * f >> 8) << 11) | ((((c >> 5) & 63) * f >> 8) << 5) | ((c & 31) * f >> 8));
}

/* a lane-area line, faded by the column brightness fc (1/256 per slot column, 256 = full) */
static void hline(u16 *px, int y, int x0, int x1, u16 c, const u16 *fc)
{
    int x;
    for (x = x0; x < x1; x++)
        px[y * SLOT_W + x] = fc[x] < 256 ? shade(c, fc[x]) : c;
}

/* image id's rect (sx, sy, w, h; w = 0: all of it) at slot (x, y), its KEY pixels left out, clipped to the band */
static void blit(u16 *px, int x, int y, u32 id, int sx, int sy, int w, int h)
{
    uptr rec = FW_IMGDIR + id * 44;
    int iw = *(volatile u16 *)(rec + 4), ih = *(volatile u16 *)(rec + 6), r, c, c0, c1;
    const u16 *src = (const u16 *)(FW_IMGDIR + R32(rec + 32));    /* the image directory: constant pixels */
    if (!w) {
        w = iw;
        h = ih;
    }
    c0 = x < BAND_X0 ? BAND_X0 - x : 0;                 /* the columns inside the band and the image */
    c1 = w;
    if (x + c1 > BAND_X1)
        c1 = BAND_X1 - x;
    if (sx + c1 > iw)
        c1 = iw - sx;
    for (r = 0; r < h; r++) {
        const u16 *s;
        u16 *d;
        if (y + r < 0 || y + r >= ROWS || sy + r >= ih)
            continue;
        s = src + (sy + r) * iw + sx;
        d = px + (y + r) * SLOT_W + x;
        for (c = c0; c < c1; c++)
            if (s[c] != KEY)
                d[c] = s[c];
    }
}

/* the stock readout's digits of a countdown v in beats (-1: none): d[0] tens, d[1] units, d[2] the beat, d[3] = 1 red
 * (v <= 16, as FUN_08dc32b4 @0x08dc3598); a whole bar shows as the previous bar's beat 4 (8 beats = "01.4") */
void cd_digits(s32 v, u8 *d)
{
    u32 bars;
    if (v < 0) {
        d[0] = d[1] = d[2] = 10;
        d[3] = 0;
        return;
    }
    d[3] = v <= 16;
    if (v && !(v & 3)) {
        d[2] = 4;
        v -= 4;
    } else
        d[2] = (u8)(v & 3);
    bars = (u32)v >> 2;
    d[0] = (u8)(udiv(bars, 10) % 10);
    d[1] = (u8)(bars % 10);
}

static void readout(u16 *px, int x, int y, s32 v, int set)
{
    u8 d[4];
    cd_digits(v, d);
    if (d[3])
        set = 0;
    blit(px, x, y, IDIG[set] + d[0], 0, 0, 0, 0);
    blit(px, x + 13, y, IDIG[set] + d[1], 0, 0, 0, 0);
    blit(px, x + 27, y, IDOT[set], 0, 0, 0, 0);
    blit(px, x + 31, y, IDIG[set] + d[2], 0, 0, 0, 0);
    blit(px, x + 44, y + 16, IBARS[set], 0, 0, 0, 0);
}

/* one lane: rows y0..y1 (inclusive), columns lx0..lx1 - 1, position pos (ms), ms per column in 1/256 (mspc), playhead ph;
 * every colour shaded by its column's brightness fc (the fade: a column's few colours, not its every pixel) */
void draw_lane(u16 *px, const struct lane *L, int y0, int y1, int lx0, int lx1, u32 pos, u32 mspc, int ph, int bars,
               const u16 *fc)
{
    int h = y1 - y0 + 1, mid = y0 + (h >> 1), half = (h >> 1) - 2, x;
    u8 amp[32];                                         /* PWV3 height 0..31 -> rows above / below the centre */
    if (half < 1)
        half = 1;
    if (L->state == L_READY && L->wf_n) {
        for (x = 0; x < 32; x++)
            amp[x] = (u8)udiv((u32)x * (u32)half + 15, 31);
        for (x = lx0; x < lx1; x++) {
            s32 off = (s32)(x - ph) * (s32)mspc;      /* 1/256 ms */
            s32 t = (s32)pos + (off >> 8), t1 = (s32)pos + ((off + (s32)mspc) >> 8);
            u32 e0, e1, e, best = 0, a, y;
            u16 c;
            if (t1 < 0)
                continue;
            e0 = ms_entry(t < 0 ? 0 : (u32)t);
            e1 = ms_entry((u32)t1);
            if (e1 <= e0)
                e1 = e0 + 1;
            if (e1 > e0 + 8)
                e1 = e0 + 8;
            if (e0 >= L->wf_n)
                continue;
            if (e1 > L->wf_n)
                e1 = L->wf_n;
            for (e = e0; e < e1; e++)
                if ((L->wf[e] & 31) >= (best & 31))
                    best = L->wf[e];
            a = amp[best & 31];
            c = PAL[best >> 5 & 7];
            if (fc[x] < 256)
                c = shade(c, fc[x]);
            for (y = 0; y <= a; y++) {
                px[(mid - y) * SLOT_W + x] = c;
                px[(mid + y) * SLOT_W + x] = c;
            }
        }
        if (L->grid_n) {                                /* beat ticks: top 2 / bottom 2 rows of the lane */
            u32 lo = 0, hi = L->grid_n, i;
            s32 tl = (s32)pos + (((s32)(lx0 - ph) * (s32)mspc) >> 8);
            while (lo < hi) {                           /* first beat at or after the lane's left edge */
                u32 m = (lo + hi) >> 1;
                if ((s32)grid_ms(L, m) < tl) lo = m + 1; else hi = m;
            }
            for (i = lo; i < L->grid_n; i++) {
                s32 d = (s32)grid_ms(L, i) - (s32)pos, col;
                u16 c = grid_bib(L, i) == 1 ? RED : TICK;   /* (shaded below, by its column) */
                if (d > 0x7fffff)
                    break;
                if (c != RED && bars)                   /* our view zoomed out (zoom 0 / 1): bar ticks only, as the detail */
                    continue;
                col = ph + sdiv(d << 8, (s32)mspc);
                if (col >= lx1)
                    break;
                if (col < lx0)
                    continue;
                if (fc[col] < 256)
                    c = shade(c, fc[col]);
                px[y0 * SLOT_W + col] = c;
                px[(y0 + 1) * SLOT_W + col] = c;
                px[y1 * SLOT_W + col] = c;
                px[(y1 - 1) * SLOT_W + col] = c;
            }
        }
    } else
        hline(px, mid, lx0, lx1, DIM, fc);
}

/* the small orange player badge of a lane (2..3 lanes): 9 x 9, the digit in black */
static void lane_badge(u16 *px, int x, int y, u32 player)
{
    int r, c;
    for (r = 0; r < 9; r++)
        for (c = 0; c < 9; c++)
            px[(y + r) * SLOT_W + x + c] = BADGE;
    glyph(px, x + 3, y + 2, (int)player, BLACK);
}

/* our detail waveform's scale at zoom 0..4 (detail state +0x50; the rasterizer: one column = 1 << (4 - zoom) PWV3 entries
 * of 20/3 ms) -> ms of our track per column, in 1/256.  A lane gets this x pitch_other / pitch_own: the same real time per
 * column as our view (the reference: "Both waveforms use the same scale and follow the same zoom, so when the two tracks
 * are in time their beats line up on screen, and when they drift apart you can see it happen") */
u32 mspc_of_zoom(u32 zoom)
{
    if (zoom > 4)
        zoom = 4;
    return udiv((1u << (4 - zoom)) * 20 * 256, 3);
}

/* the band: the readout panel next to a 1-beat arrow (the left one; the right one with the LEFT playhead, whose column
 * the panel would cover), lanes of the other players (k = 0..3) faded at both ends, the playhead.  cd[0] = our
 * countdown, cd[p] player p's (beats, -1 none); orange = the readout's deck (the master if a lane, else the first lane).
 * -> the picture signature */
u32 draw_band(u16 *px, struct lane *lanes, const u32 *pos, u32 mspc_n, const u32 *ratio, int ph, u32 own,
              const s32 *cd, u32 master)
{
    static u16 fc[SLOT_W];              /* the column brightness, for the lanes' columns below */
    static int fc_lx0 = -1, fc_lx1 = -1;
    u32 p, k = 0, list[4], i, sig = 0x5354, orange = 0;
    int y, x, left = ph >= (BAND_X0 + BAND_X1) / 2 - 20;  /* CENTER: the panel at the left */
    int pnl = left ? BAND_X0 + GAP : BAND_X1 - GAP - PANEL_W;
    int lx0 = left ? pnl + PANEL_W + LANE_GAP : BAND_X0 + LANE_GAP, lx1 = left ? BAND_X1 - LANE_GAP : pnl - LANE_GAP;
    if (lx0 != fc_lx0 || lx1 != fc_lx1) {   /* the same fade at both ends of the lanes, in both layouts (per layout) */
        for (x = 0; x < SLOT_W; x++) {
            int e = x - lx0 < lx1 - 1 - x ? x - lx0 : lx1 - 1 - x;
            fc[x] = (u16)(e < 0 ? 0 : fade_f((u32)e));
        }
        fc_lx0 = lx0;
        fc_lx1 = lx1;
    }
    for (y = 0; y < ROWS; y++) {                        /* black (BAND_X0 even, rows of 4-byte multiples) */
        u32a *q = (u32a *)(px + y * SLOT_W + BAND_X0);
        for (x = 0; x < (BAND_X1 - BAND_X0) / 2; x++)
            q[x] = 0;
    }
    for (p = 1; p <= 4; p++)
        if (p != own && present(p)) {
            list[k++] = p;
            if (!orange || p == master)
                orange = p;
        }
    if (!k) {
        hline(px, ROWS >> 1, lx0, lx1, DIM, fc);
        sig = 1;
    } else {
        int h = k == 1 ? ROWS : k == 2 ? 26 : 17;
        for (i = 0; i < k; i++) {
            int y0 = (int)i * (h + 1), y1 = y0 + h - 1;
            struct lane *L = &lanes[list[i]];
            u32 mspc = (u32)(((u64)mspc_n * ratio[list[i]]) >> 16);
            if (!mspc)
                mspc = 1;
            draw_lane(px, L, y0, y1, lx0, lx1, pos[list[i]], mspc, ph, mspc_n >= BARS_ONLY, fc);
            if (i + 1 < k)
                hline(px, y1 + 1, lx0, lx1, SEP, fc);
            sig = sig * 31 + pos[list[i]] * 7 + mspc + L->state * 1013 + L->wf_n + list[i];
        }
    }
    if (!k) {
        static const u8 msg[] = {5, 6, 10, 7, 8, 5, 9};      /* NO LINK (after the fade) */
        for (i = 0; i < 7; i++)
            glyph(px, lx0 + FADE_N + 4 * (int)i, 3, msg[i], WHITE);
    }
    if (k > 1)
        for (i = 0; i < k; i++) {                       /* which lane is which player */
            int h = k == 2 ? 26 : 17, y0 = (int)i * (h + 1);
            lane_badge(px, left ? lx0 + 1 : lx1 - 10, y0 + ((h - 9) >> 1), list[i]);
        }
    /* the panel: the readout deck's badge + orange readout, ours in blue under it */
    if (orange) {
        blit(px, pnl, RD_Y0 + 1, IBADGE + orange - 1, 57, 1, BADGE_W, 18);
        readout(px, pnl + BADGE_W + 5, RD_Y0, cd[orange], 1);
    }
    readout(px, pnl + BADGE_W + 5, RD_Y0 + 21, cd[0], 2);
    for (y = 0; y < ROWS; y++)
        for (x = ph - 1; x <= ph + 1; x++)
            px[y * SLOT_W + x] = WHITE;
    return (sig * 31 + k + (u32)ph) * 131 + (u32)cd[0] * 7 + (u32)cd[orange] * 3 + orange;
}

/* ------------------------------------------------------------------------------------------------- GUI entries */
#ifndef HOST
static void set_node(u32 scr, u32 id)
{
    fpfix();
    ((void (*)(u32, u32, u32))FW_SETIMAGE)(scr, FW_NODE, id);
}

/* the stock phase meter's top nodes in the main panel (TYPE 1 / TYPE 2 rows, the MASTER PLAYER badge, the two "Bars"
 * readouts): they paint over the band when the stock refreshes them -> hidden while STACKED shows,
 * shown again when it ends (only the ones we hid; the stock's own per-frame visibility calls come before ours) */
static const u8 PM_NODES[5] = {12, 19, 26, 32, 51};

static void pm_nodes(u32 scr, int show)
{
    u32 i, obj;
    for (i = 0; i < 5; i++) {
        fpfix();
        obj = ((u32 (*)(u32, u32))FW_GETNODE)(scr, PM_NODES[i]);
        if (!obj)
            continue;
        if (!show && R32(obj + 0xc)) {
            fpfix();
            ((void (*)(u32, u32))R32(R32(obj) + 0x14))(obj, 0);
            ST.hidden |= 1u << i;
        } else if (show && (ST.hidden >> i & 1)) {
            fpfix();
            ((void (*)(u32, u32))R32(R32(obj) + 0x14))(obj, 1);
        }
    }
    if (show)
        ST.hidden = 0;
}

/* the arrows image the Beat Jump stage chose (FIRST_A + 0..7: pressed / greyed per button, its SEL word) */
static u32 arrows_sel(void)
{
    u32 v = R32(FW_SEL_A);
    return v < FW_N_A ? v : 0;
}

/* the MAIN screen refresh (entry.S st_ui: after the previous refresh, Beat Jump's ma_ui) */
void st_frame(void)
{
    u32 type, scr, p, own, now, i, sig, mspc_n, fo, zoom, ph, master = 0;
    u32 pos[5], ratio[5];
    s32 cd[5];
    ST.frames++;
    while (ST.touch_pend) {                             /* taps on the phase meter area: the next type */
        ST.touch_pend--;
        fpfix();
        ((void (*)(u32))FW_PM_SET)(pm_type() >= 2 ? 0 : pm_type() + 1);
    }
    own = own_player();
    type = pm_type();
    scr = R32(FW_MAIN_SCREEN_VAR);
    if (type != 2) {
        if (ST.active && scr) {                         /* leaving STACKED: the arrows image back as it is */
            pm_nodes(scr, 1);
            R32(FW_LAST_A) = 0xffffffffu;
            set_node(scr, FW_FIRST_A + arrows_sel());
        }
        ST.active = 0;
        if (!ST.res.busy && ST.res.seq != ST.seen_seq)
            fetch_step(own);                            /* take a result still on its way */
        return;
    }
    if (!scr)
        return;
    pm_nodes(scr, 0);
    fetch_step(own);
    now = now_ms();
    fo = R32(row(own) + 0x8c);
    if (fo < 0x10000 || fo > 0x400000)
        fo = 0x100000;
    for (p = 1; p <= 4; p++) {
        struct lane *L = &ST.lane[p];
        uptr rw = row(p);
        u32 fx = R32(rw + 0x8c);
        cd[p] = other_cd(rw);
        if (p == own || !present(p)) {
            pos[p] = 0;
            ratio[p] = 0x10000;
            continue;
        }
        if (R8(rw + 0x89) & 0x20)
            master = p;
        if (fx < 0x10000 || fx > 0x400000)
            fx = 0x100000;
        if (L->state == L_READY)
            lane_track(L, now, R32(rw + 0xa0), R8(FW_BIB + p), (R8(rw + 0x89) & 0x40) != 0, fx);
        pos[p] = lane_est(L, now);
        ratio[p] = udiv(fx << 9, fo >> 7);              /* pitch_other / pitch_own in 1/65536 (fx < 2^22) */
    }
    cd[0] = (s32)R32(FW_CDST + 0x10);                   /* our countdown: the stock blue readout's (FUN_08dc32b4) */
    if (cd[0] < -1 || cd[0] > 0x1ff)
        cd[0] = -1;
    zoom = R32(FW_DETAIL + 0x50);                       /* our detail waveform's zoom, every frame: the lanes follow it */
    mspc_n = mspc_of_zoom(zoom);
    ph = R8(FW_WS) == 2 ? FW_PH_LEFT : FW_PH_CENTER;
    p = arrows_sel();
    /* the arrows with their pressed / greyed state into the slot first (the lookup unpacks when LAST differs) */
    if (!ST.active || ST.slot_p != p)
        R32(FW_LAST_A) = 0xffffffffu;
    sig = 0;
    {
        u32 t0 = now;
        u16 *px = (u16 *)FW_SLOT_A;
        u32 changed = !ST.active || ST.slot_p != p;
        /* draw into the slot only when the picture changes (else the panel is not redrawn either) */
        sig = 0;
        for (i = 1; i <= 4; i++) {
            /* a lane's position in whole columns of its scale: a move of less than one column draws nothing new (zoomed
             * out, a column is up to 107 ms: the band is then redrawn every few frames, not every frame) */
            u32 m = (u32)(((u64)mspc_n * ratio[i]) >> 16);
            u32 pc = m ? udiv(pos[i] << 8, m) : pos[i];
            sig = sig * 131 + pc + ratio[i] + ST.lane[i].state + ST.lane[i].wf_n + (present(i) ? 7 : 0);
        }
        sig = sig * 31 + mspc_n + ph + own;
        for (i = 0; i <= 4; i++)
            sig = sig * 7 + (u32)cd[i];
        sig += master;
        if (changed || sig != ST.sig) {
            set_node(scr, FW_FIRST_A + p);              /* unpacks if needed; marks the panel for a redraw */
            draw_band(px, ST.lane, pos, mspc_n, ratio, (int)ph, own, cd, master);
            for (i = 0; i < ROWS; i++)                  /* the band's columns (the arrows' are the lookup's, pushed) */
                cache_wb(px + i * SLOT_W + BAND_X0, (BAND_X1 - BAND_X0) * 2);
            ST.drawn++;
            {
                u32 dt = now_ms() - t0;
                ST.t_draw_sum += dt;
                if (dt > ST.t_draw_max)
                    ST.t_draw_max = dt;
            }
        }
        ST.sig = sig;
    }
    ST.slot_p = p;
    ST.active = 1;
}

/* the touch chain head (entry.S st_touch): 1 = taken (the previous handlers do not see it) */
u32 st_touch_c(u32 touching, u32 x, u32 y)
{
    u32 reg = R32(FW_REGION_VAR);
    if (!touching)
        return 0;                                       /* a release: the stock resets the region */
    if (reg == FW_REG_ST)
        return 1;                                       /* held on ours */
    if (reg != 0x1e || R32(FW_MODE_VAR) != 1)
        return 0;
    if (x < FW_TX0 || x >= FW_TX1 || y < FW_TY0 || y >= FW_TY1)
        return 0;
    R32(FW_REGION_VAR) = FW_REG_ST;
    ST.touch_pend++;
    return 1;
}
#endif
