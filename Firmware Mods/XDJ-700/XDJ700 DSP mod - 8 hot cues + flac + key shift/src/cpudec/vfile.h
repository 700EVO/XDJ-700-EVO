/* vfile.h - a FLAC file, or an ALAC track in an .m4a, seen as a 16-bit big-endian AIFF, decoded on the main CPU while
 * it is read; a 24-bit WAV / AIFF seen as the same container at 16 bit (built without CD_LOSSLESS: only that).
 *
 * The engine (the MK2 DJcont core on the 700, route B) reads its files through the 700's vfs.  For a FLAC load the
 * deck's load message is relabelled AIFF (sh4glue.c) and the engine's vfs calls on that file are answered from here:
 * a 54-byte AIFF header (FORM / COMM / SSND) followed by the decoded samples, any position, any length.  24-bit FLAC
 * is delivered as 16 bit (vf_to16: rounded, with triangular dither that depends only on the sample's position, so a
 * re-read gives the same bytes): the route B engine stops on 24-bit PCM (docs/CPU_FLAC.md).  libFLAC
 * (1.4.3, integer-only) reads the real file through the same vfs (vf_io).  Portable: host-tested with a mock vf_io
 * (tests/cpudec/test_vfile.c).
 */
#ifndef VFILE_H
#define VFILE_H
#include <stdint.h>

/* the real file layer; ctx = the file reference record the engine passed with the call being answered */
typedef struct vf_io {
    int (*read)(void *buf, uint32_t n, int f, int ctx);      /* -> bytes read, < 0 = error */
    int (*seek)(int f, uint32_t off, int ctx);                /* SEEK_SET -> 0 = done */
    int (*length)(int f, uint32_t *len, int ctx);             /* -> 0 = done */
} vf_io;

#define VF_SLOTS 6                     /* virtual files open at once: the route B engine holds at most 5 handles
                                          (3 fill-walk locals + 2 per-ctx caches) + 1 spare */
#define VF_HDR 54u                     /* FORM 12 + COMM 26 + SSND 16 */
#define VF_MAX_BLOCK 16384u            /* longer STREAMINFO blocks are refused */

typedef struct vf vf;
void vf_setup(const vf_io *io);
vf *vf_find(int f);                    /* the slot of a real file, or 0 */
vf *vf_open(int f, int ctx, int mp4);  /* f = an open real file: a slot if it is a FLAC (or, mp4 set, an ALAC .m4a)
                                          the 700 can play, else 0 (the file unchanged, at 0) */
/* vf_open with its verdict: VF_PASS (not ours, or one the engine's own parser rejects: hand the file on unchanged, at
 * 0), VF_OK (*out = the slot), VF_REFUSE (ours, but no slot / no memory / an I/O error; a 24-bit PCM file the engine
 * would accept and stream raw that is not converted; a FLAC in a build without its decoder: the caller must fail the
 * open - such a file never reaches the engine raw: route B's DSP stops on PCM chunks wider than 16 bit) */
#define VF_PASS   0
#define VF_OK     1
#define VF_REFUSE 2
int vf_open_ex(int f, int ctx, int mp4, vf **out);
int vf_classify(int f, int ctx);       /* the verdict without a slot or memory (VF_PASS / VF_REFUSE): no OS pool */
int vf_read(vf *v, void *buf, uint32_t n, int ctx);   /* -> bytes, short only at the end (< 0: decode failed) */
int vf_seek(vf *v, int32_t off, int whence);          /* 0 SET, 1 CUR, 2 END -> 0, or -1 (before the start) */
uint32_t vf_tell(const vf *v);
uint32_t vf_size(const vf *v);
void vf_close(vf *v);
int vf_index(const vf *v);
unsigned vf_src_bits(const vf *v);     /* the source's bit depth (16 / 24) */
int32_t vf_to16(int32_t s24, uint32_t frame, unsigned ch);   /* a 24-bit sample as 16 bit */

/* diagnostics */
typedef struct vf_stats {
    uint32_t opens, refused, frames, seeks, seek_fail, reads, real_reads, real_bytes;
    uint32_t jumps, backs;             /* index jumps; frames found backwards (seeks: libFLAC's) */
    uint32_t failed, slot_full, nomem, io_err, wide;   /* VF_REFUSE verdicts; why (a file may count twice) */
    uint32_t inuse, inuse_peak;        /* slots open now / the most at once */
    uint32_t nodec;                    /* VF_REFUSE: a FLAC in a build without CD_LOSSLESS */
    uint32_t alac;                     /* VF_REFUSE: an ALAC .m4a that is not the track being loaded (route B lossless) */
    uint32_t alac_load;                /* an ALAC .m4a passed: the deck is loading an ALAC track (its parse refuses it) */
} vf_stats;
extern vf_stats vf_st;
extern int vf_alac_load;               /* set by the load message: an ALAC track is being loaded */
#endif
