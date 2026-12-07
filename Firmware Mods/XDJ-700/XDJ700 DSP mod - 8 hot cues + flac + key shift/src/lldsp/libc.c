/* libc.c - the C library functions the module uses (flacdec.c / alacdec.c, and GCC's struct copies), bare DSP */
#include <stddef.h>
#include <stdint.h>

void *memcpy(void *d, const void *s, size_t n)
{
    unsigned char *o = d;
    const unsigned char *i = s;
    if ((((uintptr_t)o | (uintptr_t)i) & 3) == 0) {
        uint32_t *ow = (uint32_t *)o;
        const uint32_t *iw = (const uint32_t *)i;
        for (; n >= 4; n -= 4)
            *ow++ = *iw++;
        o = (unsigned char *)ow;
        i = (const unsigned char *)iw;
    }
    while (n--)
        *o++ = *i++;
    return d;
}

void *memmove(void *d, const void *s, size_t n)
{
    unsigned char *o = d;
    const unsigned char *i = s;
    if (o <= i || o >= i + n)
        return memcpy(d, s, n);
    while (n--)
        o[n] = i[n];
    return d;
}

void *memset(void *d, int c, size_t n)
{
    unsigned char *o = d;
    while (n--)
        *o++ = (unsigned char)c;
    return d;
}

int memcmp(const void *a, const void *b, size_t n)
{
    const unsigned char *x = a, *y = b;
    for (; n; n--, x++, y++)
        if (*x != *y)
            return *x - *y;
    return 0;
}
