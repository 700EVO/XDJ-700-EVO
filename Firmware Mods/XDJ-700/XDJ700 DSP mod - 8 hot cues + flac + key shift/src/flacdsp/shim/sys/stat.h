#ifndef XDJ_SHIM_SYS_STAT_H
#define XDJ_SHIM_SYS_STAT_H
#include <sys/types.h>
struct stat { unsigned st_mode; off_t st_size; time_t st_mtime; time_t st_atime; };
#define S_ISREG(m) (((m) & 0170000) == 0100000)
int stat(const char *, struct stat *);
int fstat(int, struct stat *);
int chmod(const char *, unsigned);
#endif
