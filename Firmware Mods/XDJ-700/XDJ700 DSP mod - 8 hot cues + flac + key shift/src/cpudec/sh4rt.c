/* sh4rt.c - the libgcc functions with a normal calling convention the decoder needs (sh4rt.S has the special ones) */
#include <stdint.h>

int __clzsi2(uint32_t x)
{
    int n = 0;
    if (!x)
        return 32;
    if (!(x >> 16)) { n += 16; x <<= 16; }
    if (!(x >> 24)) { n += 8; x <<= 8; }
    if (!(x >> 28)) { n += 4; x <<= 4; }
    if (!(x >> 30)) { n += 2; x <<= 2; }
    if (!(x >> 31)) n += 1;
    return n;
}

int __clzdi2(uint64_t x)
{
    uint32_t hi = (uint32_t)(x >> 32);
    return hi ? __clzsi2(hi) : 32 + __clzsi2((uint32_t)x);
}

uint64_t __udivdi3(uint64_t n, uint64_t d)
{
    uint64_t q = 0;
    int s;
    if (!d || d > n)
        return 0;
    if (!(n >> 32))
        return (uint32_t)n / (uint32_t)d;
    s = __clzdi2(d) - __clzdi2(n);
    d <<= s;
    for (; s >= 0; s--) {
        q <<= 1;
        if (n >= d) {
            n -= d;
            q |= 1;
        }
        d >>= 1;
    }
    return q;
}
