/* arena.c - malloc / free / calloc / realloc for libFLAC on the main CPU: the DSP module's allocator
 * (src/flacdsp/arena.c: first fit on an address-ordered free list with coalescing) over an arena handed in at run time
 * (arena_setup: a block of an OS memory pool, sh4glue.c) instead of a static array.  Until then every malloc fails.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define HDR 8u                                  /* block header: size (header included, multiple of 8) + next */

typedef struct blk { uint32_t size; struct blk *next; } blk;

static unsigned char *arena;
static uint32_t arena_bytes;
static blk *free_list;                          /* free blocks in address order */
uint32_t arena_used, arena_peak;

void arena_setup(void *base, uint32_t bytes)
{
    arena = (unsigned char *)(((uintptr_t)base + 7u) & ~(uintptr_t)7u);
    arena_bytes = (bytes - (uint32_t)(arena - (unsigned char *)base)) & ~7u;
    free_list = (blk *)arena;
    free_list->size = arena_bytes;
    free_list->next = 0;
    arena_used = arena_peak = 0;
}

void *malloc(size_t n)
{
    uint32_t need;
    blk **pp, *b;
    if (!arena || n == 0 || n > arena_bytes - HDR)
        return 0;
    need = ((uint32_t)n + HDR + 7u) & ~7u;
    for (pp = &free_list; (b = *pp) != 0; pp = &b->next) {
        if (b->size < need)
            continue;
        if (b->size - need >= 2 * HDR) {        /* split: the tail stays free */
            blk *r = (blk *)((unsigned char *)b + need);
            r->size = b->size - need;
            r->next = b->next;
            *pp = r;
            b->size = need;
        } else
            *pp = b->next;
        arena_used += b->size;
        if (arena_used > arena_peak)
            arena_peak = arena_used;
        return (unsigned char *)b + HDR;
    }
    return 0;
}

void free(void *p)
{
    blk *b, **pp, *n, *prev = 0;
    if (!p)
        return;
    b = (blk *)((unsigned char *)p - HDR);
    arena_used -= b->size;
    for (pp = &free_list; (n = *pp) != 0 && n < b; pp = &n->next)
        prev = n;
    b->next = n;
    *pp = b;
    if (n && (unsigned char *)b + b->size == (unsigned char *)n) {      /* merge with the next free block */
        b->size += n->size;
        b->next = n->next;
    }
    if (prev && (unsigned char *)prev + prev->size == (unsigned char *)b) {   /* and with the previous one */
        prev->size += b->size;
        prev->next = b->next;
    }
}

void *calloc(size_t a, size_t b)
{
    size_t n = a * b;
    void *p;
    if (b && n / b != a)
        return 0;
    p = malloc(n);
    if (p)
        memset(p, 0, n);
    return p;
}

void *realloc(void *p, size_t n)
{
    void *q;
    uint32_t old;
    if (!p)
        return malloc(n);
    if (n == 0) {
        free(p);
        return 0;
    }
    old = ((blk *)((unsigned char *)p - HDR))->size - HDR;
    if (n <= old)
        return p;
    q = malloc(n);
    if (q) {
        memcpy(q, p, old);
        free(p);
    }
    return q;
}
