/* libc.c - the few C library functions the FLAC module needs on the bare DSP.  libFLAC's file API (init_file /
 * init_FILE) is never used; its stdio references resolve to failing stubs. */
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>
#include "shim/stdio.h"
#include "shim/sys/stat.h"

void *memcpy(void *d, const void *s, size_t n)
{
    unsigned char *o = d;
    const unsigned char *i = s;
    if ((((uintptr_t)o | (uintptr_t)i) & 3) == 0) {
        uint32_t *ow = (uint32_t *)o;
        const uint32_t *iw = (const uint32_t *)i;
        while (n >= 4) {
            *ow++ = *iw++;
            n -= 4;
        }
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
    while (n && ((uintptr_t)o & 3)) {
        *o++ = (unsigned char)c;
        n--;
    }
    if (n >= 4) {
        uint32_t w = (unsigned char)c * 0x01010101u, *ow = (uint32_t *)o;
        while (n >= 4) {
            *ow++ = w;
            n -= 4;
        }
        o = (unsigned char *)ow;
    }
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

size_t strlen(const char *s)
{
    const char *p = s;
    while (*p)
        p++;
    return (size_t)(p - s);
}

int strcmp(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return (unsigned char)*a - (unsigned char)*b;
}

int abs(int x)
{
    return x < 0 ? -x : x;
}

void abort(void)
{
    for (;;)
        ;
}

int errno;
static int dummy_stdin;
FILE *stdin = (FILE *)&dummy_stdin, *stdout, *stderr;  /* libFLAC's reset compares its (null) file with stdin */
FILE *fopen(const char *a, const char *b) { (void)a; (void)b; return 0; }
int fclose(FILE *f) { (void)f; return -1; }
size_t fread(void *p, size_t a, size_t b, FILE *f) { (void)p; (void)a; (void)b; (void)f; return 0; }
size_t fwrite(const void *p, size_t a, size_t b, FILE *f) { (void)p; (void)a; (void)b; (void)f; return 0; }
int fseek(FILE *f, long o, int w) { (void)f; (void)o; (void)w; return -1; }
int fseeko(FILE *f, long o, int w) { (void)f; (void)o; (void)w; return -1; }
long ftell(FILE *f) { (void)f; return -1; }
long ftello(FILE *f) { (void)f; return -1; }
int feof(FILE *f) { (void)f; return 1; }
int ferror(FILE *f) { (void)f; return 1; }
void clearerr(FILE *f) { (void)f; }
int fileno(FILE *f) { (void)f; return -1; }
int fprintf(FILE *f, const char *s, ...) { (void)f; (void)s; return 0; }
int snprintf(char *b, size_t n, const char *s, ...) { (void)s; if (n) b[0] = 0; return 0; }
int vsnprintf(char *b, size_t n, const char *s, va_list a) { (void)s; (void)a; if (n) b[0] = 0; return 0; }
int stat(const char *p, struct stat *s) { (void)p; (void)s; return -1; }
int fstat(int f, struct stat *s) { (void)f; (void)s; return -1; }
int chmod(const char *p, unsigned m) { (void)p; (void)m; return -1; }
int unlink(const char *p) { (void)p; return -1; }
