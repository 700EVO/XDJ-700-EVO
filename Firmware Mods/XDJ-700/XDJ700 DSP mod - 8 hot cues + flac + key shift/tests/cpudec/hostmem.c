/* hostmem.c - malloc / calloc / realloc / free for the host test (macOS) with a byte budget, so that vfile.c's and
 * libFLAC's allocations can be made to fail as the 700's arena does when it is full (test_vfile --cases).  Linked into
 * the test binary, these definitions take the calls of the test's own objects (vfile.o, libFLAC); libc's internal
 * calls stay with the system allocator.  hm_limit 0 = no budget; hm_used = the bytes the test's objects hold. */
#include <stddef.h>
#include <string.h>
#include <malloc/malloc.h>

size_t hm_used, hm_limit;

void *malloc(size_t n)
{
    void *p;
    if (hm_limit && hm_used + n > hm_limit)
        return 0;
    p = malloc_zone_malloc(malloc_default_zone(), n ? n : 1);
    if (p)
        hm_used += malloc_size(p);
    return p;
}

void free(void *p)
{
    if (!p)
        return;
    hm_used -= malloc_size(p);
    malloc_zone_free(malloc_default_zone(), p);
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
    size_t old;
    void *q;
    if (!p)
        return malloc(n);
    if (!n) {
        free(p);
        return 0;
    }
    old = malloc_size(p);
    if (hm_limit && n > old && hm_used - old + n > hm_limit)
        return 0;
    q = malloc_zone_realloc(malloc_default_zone(), p, n);
    if (q)
        hm_used = hm_used - old + malloc_size(q);
    return q;
}
