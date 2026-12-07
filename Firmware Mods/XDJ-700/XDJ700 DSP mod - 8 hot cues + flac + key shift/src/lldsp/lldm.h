/* lldm.h - shared by the lossless module (module.c, DSP SDRAM 0xc1f40000) and its hooks in the 700 DSP program
 * (hooks.c, the 0xff gap after Key Shift's code, 0xc005ad68..0xc005f000).  See README.md.
 * The module's interface: FLAC + ALAC, with the backspin-dj decoder behind it (the magic / API number is checked by
 * the hooks, so a module of another API is never entered). */
#ifndef LLDM_H
#define LLDM_H
#include <stdint.h>

#define LLDM_BASE    0xc1f40000u         /* module load address: top 768 KB of the 700's 32 MB DSP SDRAM (census: unused) */
#define LLDM_LIMIT   0xc2000000u
#define LLDM_MAGIC   0x314d4c4cu         /* "LLM1" */
#define LLDM_API     3u

/* the 700 engine (port8 program) */
#define DSP_B14      0x11806900u         /* data page */
#define B14V(o)      (*(volatile int32_t *)(DSP_B14 + (o)))
#define B14_IN_START 692                 /* file position of the current input chunk */
#define B14_IN_OFF   700                 /* bytes of it already consumed (after the leading-zero skip) */
#define B14_IN_LEFT  708                 /* bytes of it not yet consumed */
#define B14_SKIPFR   716                 /* decoded blocks to drop after a start (AAC priming; FLAC / ALAC: none) */
#define B14_ENDED    728                 /* no further chunk for this stream */
#define B14_AAC      900                 /* AAC decoder handle (the module's while a FLAC / ALAC stream plays) */
#define LLDM_MP3_HANDLE 0x11806c78u      /* B14 + 888 */
#define REQ          ((volatile uint32_t *)0x11838100u)   /* SH4 request block (MK2 shared +0xab0, route B +0x560) */
#define REQ_TYPE     0                   /* word: 2 PCM, 3 MP3, 4 AAC, 5 FLAC, 6 ALAC */
#define SEEK_HDR     ((volatile int32_t *)0x1182e920u)    /* input header copy; seek lookup result at +16..+24 */
#define STREAM_RATE  (*(volatile int32_t *)(0x1182dde8u + 92))   /* rate code (44, 48, ...) */

#define LLDM_TAIL    16u                 /* readable bytes the decoders keep after their FIFO's end */

/* diagnostics (read from a DSP memory dump: the header's `stats` word) */
struct lldm_stats {
    uint32_t frames, bad_frames, busy_mp3, planes_saved, sdram_in, stack_peak, max_cycles, last_cycles;
    uint32_t opens, feeds, decodes, lookups, flac_err, alac_err, resyncs, spare;
};

typedef struct {
    uint32_t magic, size, crc, api;     /* crc: CRC-32 (zlib) of the image bytes [16, size) */
    uint32_t bss_start, bss_end;
    int  (*init)(void);                 /* clears .bss, creates the decoders: 0 ok */
    int  (*note_request)(void);         /* a FLAC (5) or ALAC (6) request is in REQ: take its parameters before the 700's
                                           parser reads it (an ALAC request is rewritten into the AAC words it reads).
                                           0 = the module takes the stream, else the request stays as it is */
    void *(*open)(void);
    void (*close)(void *h);
    int  (*info)(void *h, int mode, int32_t *info);
    int  (*feed)(void *h, const uint8_t *p, int n);
    int  (*decode)(void *h, float **out);
    volatile int32_t *(*lookup)(int arg);
    int  (*is_handle)(void *h);
    struct lldm_stats *stats;
} lldm_header;

#endif
