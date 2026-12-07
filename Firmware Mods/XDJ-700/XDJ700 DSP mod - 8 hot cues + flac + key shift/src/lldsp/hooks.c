/* hooks.c - FLAC / ALAC entry points inside the 700 DSP program (the 0xff gap after Key Shift's code, uploaded with it).
 *
 * The engine handles a FLAC / ALAC stream exactly like an AAC stream (the MK2's engine treats types 4, 5 and 6 alike
 * except for the decoder itself, the codec open/close and the seek lookup).  build_lldsp.py retargets 13 existing calls
 * of the engine to these functions; each one checks whether the module is involved and otherwise calls the original:
 *   request receive  c004a5a4 -> c00484d0   raw type 5 / 6 -> 4 (and the flag), parameters to the module
 *   codec select     c004b404 -> c004ae60 (AAC open), c0031ff0 (AAC delete)
 *   AAC wrapper      c004af14 -> c0032060 (info), c0031fa8 (feed), c0032004 (decode)
 *   seek lookup      c0049c94, c0048c10 -> c003c8e0
 * The module is checked (magic, API, size, CRC-32) and started at the first FLAC / ALAC request, not at the DSP
 * start-up: until such a track loads, the DSP runs exactly the route B program (every hook calls the original).
 * Without a valid module every hook behaves like the original call and a type 5 / 6 request stays as it is (rejected
 * by the 700).
 */
#include "lldm.h"

int orig_recv(int, int, int, int);
int orig_aac_open(int, int, int, int);
void orig_aac_delete(void *);
int orig_aac_info(void *, int, void *);
int orig_aac_feed(void *, const void *, int);
int orig_aac_decode(void *, void *);
void *orig_lookup(int, int, int, int);

#define M ((const lldm_header *)LLDM_BASE)
#define MODULE_TYPE(t) ((t) == 5 || (t) == 6)

static int fl_ok, fl_flag;
uint32_t hk_calls[8];                  /* diagnostics: calls per hook (read from a memory dump) */
uint32_t hk_state;                     /* 0 not yet, 1 checking, 2 module ok, 3 started; 0x8000000x failure (final) */

/* CRC-32 (zlib), four bits per step */
static uint32_t crc32(const volatile uint8_t *p, uint32_t n)
{
    static const uint32_t t[16] = {
        0x00000000u, 0x1db71064u, 0x3b6e20c8u, 0x26d930acu, 0x76dc4190u, 0x6b6b51f4u, 0x4db26158u, 0x5005713cu,
        0xedb88320u, 0xf00f9344u, 0xd6d6a3e8u, 0xcb61b38cu, 0x9b64c2b0u, 0x86d3d2d4u, 0xa00ae278u, 0xbdbdf21cu };
    uint32_t c = 0xffffffffu;
    while (n--) {
        c ^= *p++;
        c = (c >> 4) ^ t[c & 15];
        c = (c >> 4) ^ t[c & 15];
    }
    return ~c;
}

static void check_module(void)
{
    const volatile lldm_header *h = (const volatile lldm_header *)LLDM_BASE;
    hk_state = 1;
    if (h->magic != LLDM_MAGIC || h->api != LLDM_API) { hk_state = 0x80000001u; return; }
    if (h->size < sizeof(lldm_header) || h->size > LLDM_LIMIT - LLDM_BASE || (h->size & 31u) ||
        h->bss_start < LLDM_BASE + h->size || h->bss_end > LLDM_LIMIT || h->bss_end < h->bss_start) {
        hk_state = 0x80000002u;
        return;
    }
    if (crc32((const volatile uint8_t *)LLDM_BASE + 16, h->size - 16) != h->crc) { hk_state = 0x80000003u; return; }
    hk_state = 2;
    if (M->init() != 0) { hk_state = 0x80000004u; return; }
    hk_state = 3;
    fl_ok = 1;
}

int hk_recv(int a4, int b4, int a6, int b6)
{
    uint32_t t = REQ[REQ_TYPE];
    hk_calls[0]++;
    if (MODULE_TYPE(t) && hk_state == 0)
        check_module();                     /* the first FLAC / ALAC request: check and start the module (once) */
    if (MODULE_TYPE(t) && fl_ok && M->note_request() == 0) {
        REQ[REQ_TYPE] = 4;
        fl_flag = 1;
    } else if (t >= 2 && t <= 4)
        fl_flag = 0;
    return orig_recv(a4, b4, a6, b6);
}

int hk_aac_open(int a4, int b4, int a6, int b6)
{
    void *h = (void *)B14V(B14_AAC);
    hk_calls[1]++;
    if (fl_ok && fl_flag) {
        if (h && !M->is_handle(h))
            orig_aac_delete(h);                /* a real AAC decoder from the previous track */
        h = M->open();
        B14V(B14_AAC) = (int32_t)h;
        B14V(B14_SKIPFR) = 0;                  /* FLAC / ALAC have no priming blocks to drop */
        return 1;
    }
    if (fl_ok && h && M->is_handle(h)) {
        M->close(h);
        B14V(B14_AAC) = 0;
    }
    return orig_aac_open(a4, b4, a6, b6);
}

void hk_aac_delete(void *h)
{
    hk_calls[2]++;
    if (fl_ok && M->is_handle(h)) {
        M->close(h);
        return;
    }
    orig_aac_delete(h);
}

int hk_aac_info(void *h, int mode, void *info)
{
    hk_calls[3]++;
    if (fl_ok && M->is_handle(h))
        return M->info(h, mode, info);
    return orig_aac_info(h, mode, info);
}

int hk_aac_feed(void *h, const void *p, int n)
{
    hk_calls[4]++;
    if (fl_ok && M->is_handle(h))
        return M->feed(h, p, n);
    return orig_aac_feed(h, p, n);
}

int hk_aac_decode(void *h, void *out)
{
    hk_calls[5]++;
    if (fl_ok && M->is_handle(h))
        return M->decode(h, out);
    return orig_aac_decode(h, out);
}

void *hk_lookup(int a4, int b4, int a6, int b6)
{
    hk_calls[6]++;
    if (fl_ok && fl_flag)
        return (void *)M->lookup(a4);
    return orig_lookup(a4, b4, a6, b6);
}
