#ifndef XDJ_SHIM_UTIME_H
#define XDJ_SHIM_UTIME_H
struct utimbuf { long actime, modtime; };
int utime(const char *, const struct utimbuf *);
#endif
