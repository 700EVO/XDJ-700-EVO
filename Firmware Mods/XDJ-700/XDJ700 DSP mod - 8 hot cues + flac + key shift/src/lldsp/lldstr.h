/* lldstr.h - memcpy & co.: the host's <string.h>, on the bare DSP (-ffreestanding, no C library) libc.c's */
#ifndef LLDSTR_H
#define LLDSTR_H
#if __STDC_HOSTED__
#include <string.h>
#else
#include <stddef.h>
void *memcpy(void *d, const void *s, size_t n);
void *memmove(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
int memcmp(const void *a, const void *b, size_t n);
#endif
#endif
