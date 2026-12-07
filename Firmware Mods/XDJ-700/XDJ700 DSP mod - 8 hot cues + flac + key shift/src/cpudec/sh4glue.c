/* sh4glue.c - the CPU FLAC decoder in the 700 app: the engine's vfs calls and the deck's load message.
 *
 * The transplanted MK2 engine calls seven functions of the 700's vfs (all through literal words build_cpudec.py
 * points at entry.S, which keeps MACH / MACL and calls the c_* functions here):
 *   fopen 0x08de4aa0 (ref, a, b, c, d, e)   fclose 0x08ddf992 (f, x)          fread 0x08ddfc96 (buf, size, n, f, ref)
 *   fseek 0x08de00d6 (f, off, whence, ref)   ftell  0x08de0364 (f, ref)        feof  0x08de0510 (f, ref) -> 0 / 1
 *   filelen 0x08de0e7a (f, &len, ref) -> 0
 * ref = the file's reference record (fopen's first argument; the engine passes its copy with every later call, and
 * the vfs reads it).  A short read sets errno -14 (end of file; the engine checks for it), errno 0x08c65860.
 * Every file the engine opens is probed (vf_open: its length, 4 bytes at 0, back to 0); a FLAC that the 700 can play
 * as AIFF becomes virtual (vfile.c), everything else passes straight through (ALAC .m4a included: it did not play
 * on the player).  The deck's load message is relabelled
 * AIFF for a FLAC (msg_copy wrapper), so the engine parses and streams it as one.
 * Decoding runs on a 16 KB stack per slot, opens on one more (entry.S run_on); the memory (stacks + libFLAC's arena) is one block of an
 * OS fixed-size memory pool created at the first open (acre_mpf / tget_mpf, as the transplant's MP4 area).
 */
#include <stdint.h>
#include <string.h>
#include "vfile.h"

typedef int (*f1)(int);
typedef int (*f2)(int, int);
typedef int (*f3)(int, int, int);
typedef int (*f4)(int, int, int, int);
typedef int (*f5)(int, int, int, int, int);
typedef int (*f6)(int, int, int, int, int, int);

#define V_FOPEN   ((f6)0x08de4aa0)
#define V_FCLOSE  ((f2)0x08ddf992)
#define V_FREAD   ((f5)0x08ddfc96)
#define V_FSEEK   ((f4)0x08de00d6)
#define V_FTELL   ((f2)0x08de0364)
#define V_FEOF    ((f2)0x08de0510)
#define V_FLEN    ((f3)0x08de0e7a)
#define SET_ERRNO ((f1)0x08c65860)
#define CRE_MPF   ((f2)0x08e02bc0)     /* acre_mpf(0, pk) -> id */
#define GET_MPF   ((f3)0x08e02ff8)     /* tget_mpf(id, &blk, 0) -> 0 */
#define E_EOF     (-14)
#define E_IO      (-5)

#define STACK_BYTES 0x4000u
#define STACKS      (VF_SLOTS + 1)         /* one per slot + one for opens */
#ifdef CD_LOSSLESS
#define POOL_BYTES  (STACKS * STACK_BYTES + 0x100000u)   /* + the arena: a FLAC slot ~150 KB */
#else
#define POOL_BYTES  (STACKS * STACK_BYTES + 0x60000u)    /* + the arena: a 24-bit stereo PCM slot ~56 KB */
#endif

extern int run_on(void *top, void (*fn)(void *), void *arg, volatile uint8_t *busy);   /* entry.S */
extern void arena_setup(void *base, uint32_t bytes);
extern int msg_copy(void *d, const void *s, int n);    /* the transplant's (build_cpudec.py: its address) */

/* ------------------------------------------------------------------ the real vfs for vfile.c */
static int r_read(void *buf, uint32_t n, int f, int ref) { return V_FREAD((int)buf, 1, (int)n, f, ref); }
static int r_seek(int f, uint32_t off, int ref) { return V_FSEEK(f, (int)off, 0, ref); }
static int r_len(int f, uint32_t *len, int ref) { return V_FLEN(f, (int)len, ref); }
static const vf_io io700 = { r_read, r_seek, r_len };

/* ------------------------------------------------------------------ memory */
static uint8_t *pool;
static int pool_state;                 /* 0 not tried, 1 ready, -1 failed */
static volatile uint8_t busy[STACKS];
static struct { int atr, cnt, blksz; void *mpf; } pk = { 0, 1, POOL_BYTES, 0 };
uint32_t cd_stat[6];                   /* pool failures, stack collisions, relabelled loads, probes, stale slots dropped,
                                          opens failed (VF_REFUSE: the engine gets an open error, never the raw file) */

static int ready(void)
{
    int id, blk = 0;
    if (pool_state)
        return pool_state > 0;
    pool_state = -1;
    id = CRE_MPF(0, (int)&pk);
    if (id <= 0 || GET_MPF(id, (int)&blk, 0) != 0 || !blk) {
        cd_stat[0]++;
        return 0;
    }
    pool = (uint8_t *)blk;
    arena_setup(pool + STACKS * STACK_BYTES, POOL_BYTES - STACKS * STACK_BYTES);
    vf_setup(&io700);
    pool_state = 1;
    return 1;
}

/* fn(arg) on slot i's stack; on the caller's if another task is inside that slot */
static void on_stack(int i, void (*fn)(void *), void *arg)
{
    if (!run_on(pool + (i + 1) * STACK_BYTES, fn, arg, &busy[i])) {
        cd_stat[1]++;
        fn(arg);
    }
}

typedef struct { vf *v; int f, ref, n, r; void *buf; } call;

static void do_open(void *a) { call *k = a; k->r = vf_open_ex(k->f, k->ref, k->n, &k->v); }
static void do_read(void *a) { call *k = a; k->r = vf_read(k->v, k->buf, (uint32_t)k->n, k->ref); }
static void do_close(void *a) { vf_close(((call *)a)->v); }

/* ------------------------------------------------------------------ the engine's calls (from entry.S) */
/* fopen: the real open, then the probe.  VF_REFUSE (a FLAC / 24-bit WAV / AIFF with no slot or no memory, a vfs read
 * error, a 24-bit WAV / AIFF the engine's parser would stream raw that is not converted, a FLAC in a PCM-only build):
 * the real file is closed again and the engine gets a failed open (errno E_IO), as for a file it cannot open - its own
 * error path (the fill walk: no neighbour, +0x34 / +0x30 = -0x12); such a file is never handed on raw (route B's DSP
 * stops on PCM chunks wider than 16 bit, and a FLAC is labelled AIFF or reaches the FLAC stub).  What the engine's
 * parser rejects itself is VF_PASS: it reports it unplayable, as the MK2 does. */
int c_fopen(int ref, int a, int b, int c, int d, int e)
{
    int f = V_FOPEN(ref, a, b, c, d, e);
    call k;
    vf *old;
    if (!f)
        return f;
    vf_setup(&io700);                        /* (classifying needs no memory: also without the OS pool) */
    while ((old = vf_find(f)) != 0) {        /* a slot on this handle is stale: the vfs only reuses a closed handle */
        k.v = old;
        if (pool_state > 0)
            on_stack(vf_index(old), do_close, &k);
        else
            do_close(&k);
        cd_stat[4]++;
    }
    k.f = f;
    k.ref = ref;
    k.v = 0;
    k.n = 0;                                 /* (no .m4a is opened as a virtual file) */
    k.r = VF_PASS;
    (void)a;
    cd_stat[3]++;
    if (ready())
        on_stack(VF_SLOTS, do_open, &k);     /* the probe / open has a stack of its own */
    else
        k.r = vf_classify(f, ref);           /* no OS pool: no virtual file, but nothing of ours goes on raw */
    if (k.r == VF_REFUSE) {
        cd_stat[5]++;
        V_FCLOSE(f, ref);
        SET_ERRNO(E_IO);
        return 0;
    }
    return f;
}

int c_fclose(int f, int x)
{
    vf *v = vf_find(f);
    if (v) {
        call k;
        k.v = v;
        on_stack(vf_index(v), do_close, &k);
    }
    return V_FCLOSE(f, x);
}

int c_fread(int buf, int size, int n, int f, int ref)
{
    vf *v = vf_find(f);
    call k;
    uint32_t want;
    if (!v)
        return V_FREAD(buf, size, n, f, ref);
    if (size <= 0 || n <= 0)
        return 0;
    want = (uint32_t)size * (uint32_t)n;
    k.v = v;
    k.buf = (void *)buf;
    k.n = (int)want;
    k.ref = ref;
    k.r = -1;
    on_stack(vf_index(v), do_read, &k);
    if (k.r < 0) {
        SET_ERRNO(E_IO);
        return 0;
    }
    if ((uint32_t)k.r < want)
        SET_ERRNO(E_EOF);
    return (int)((uint32_t)k.r / (uint32_t)size);
}

int c_fseek(int f, int off, int whence, int ref)
{
    vf *v = vf_find(f);
    if (!v)
        return V_FSEEK(f, off, whence, ref);
    if (vf_seek(v, off, whence) != 0) {
        SET_ERRNO(E_IO);
        return -1;
    }
    return 0;
}

int c_ftell(int f, int ref)
{
    vf *v = vf_find(f);
    return v ? (int)vf_tell(v) : V_FTELL(f, ref);
}

int c_feof(int f, int ref)
{
    vf *v = vf_find(f);
    return v ? vf_tell(v) >= vf_size(v) : V_FEOF(f, ref);
}

int c_flen(int f, int len, int ref)
{
    vf *v = vf_find(f);
    if (!v)
        return V_FLEN(f, len, ref);
    *(uint32_t *)len = vf_size(v);
    return 0;
}

/* the deck -> engine messages (0x70 B, the transplant's msg_copy translates them): a load (cmd 2) of a FLAC (file
 * type +0x3c 5) is relabelled AIFF (type 12).  ALAC (type 6) is left alone (it did not play on the
 * player): the engine refuses it (E-8305), as in every build without ALAC.
 * +0x4c is NOT a codec word: it is the track's position in the list it was loaded from (the deck's INFO+0xc; both
 * engines keep it as the TRACK number, 700 ctx+0x394 / MK2 ctx+0x428, and the MK2 core's DbComm request uses it).
 * Writing a codec number there would show a wrong TRACK number and make the core pre-analyse the wrong neighbour
 * track, so it is left as it is. */
int c_msgcp(void *d, const void *s, int n)
{
    int r = msg_copy(d, s, n);
    uint32_t *m = d;
    if (n == 0x70 && m[2] == 2 && m[15] == 5) {
        m[15] = 12;
        cd_stat[2]++;
    }
    if (n == 0x70 && m[2] == 2)              /* a load: is its track ALAC?  Then its opens pass (vfile.c
                                                mp4_alac): a direct ALAC load still ends in the parse's E-8305 */
        vf_alac_load = m[15] == 6;
    return r;
}
