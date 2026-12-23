/* Minimal OS/2 Dos*-layer compatibility shim, written for building
 * inf2html.c with plain MinGW gcc on Windows (no real OS/2 present).
 * Covers only the handful of Dos* calls and base types inf2html.c
 * actually uses -- not a general os2.h replacement.
 */
#ifndef _OS2_COMPAT_H
#define _OS2_COMPAT_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <direct.h>
#include <io.h>
#include <fcntl.h>
#include <sys/stat.h>

typedef unsigned long  ULONG, *PULONG;
typedef long            LONG, *PLONG;
typedef unsigned short USHORT, *PUSHORT;
typedef short           SHORT;
typedef unsigned char   BYTE, *PBYTE;
typedef unsigned char   UCHAR;
typedef char            CHAR, *PCHAR;
typedef char           *PSZ;

#define CCHMAXPATH 260

#ifndef min
#define min(a,b) (((a) < (b)) ? (a) : (b))
#endif
typedef int             BOOL;
typedef void             VOID, *PVOID;
typedef ULONG           APIRET;
typedef int             HFILE, *PHFILE;

#ifndef TRUE
#define TRUE  1
#define FALSE 0
#endif

#define NO_ERROR 0

#define EXIT_PROCESS 1

#define FIL_STANDARD 1

#define OPEN_ACTION_FAIL_IF_NEW      0x0000
#define OPEN_ACTION_OPEN_IF_EXISTS   0x0001
#define OPEN_FLAGS_NOINHERIT         0x0000
#define OPEN_SHARE_DENYWRITE         0x0000
#define OPEN_ACCESS_READONLY         0x0000

typedef struct _FILESTATUS3 {
    /* Only cbFile is actually read by inf2html.c; the rest are
     * placeholders to keep sizeof() reasonable. */
    unsigned long fdateCreation;
    unsigned long fdateLastAccess;
    unsigned long fdateLastWrite;
    ULONG         cbFile;
    ULONG         cbFileAlloc;
    ULONG         attrFile;
} FILESTATUS3, *PFILESTATUS3;

/* ---- Dos* shims, mapped onto plain C runtime calls ---- */

static APIRET DosOpen(PSZ pszFile, PHFILE phf, PULONG pulAction,
                       ULONG cbFile, ULONG ulAttribute,
                       ULONG fsOpenFlags, ULONG fsOpenMode, PVOID peaop2)
{
    int fd = _open(pszFile, _O_RDONLY | _O_BINARY);
    (void)cbFile; (void)ulAttribute; (void)fsOpenFlags; (void)fsOpenMode; (void)peaop2;
    if (fd < 0) return 1; /* any non-zero = error, matching NO_ERROR==0 checks */
    *phf = fd;
    if (pulAction) *pulAction = 1;
    return NO_ERROR;
}

static APIRET DosQueryFileInfo(HFILE hf, ULONG ulClass, PVOID pInfo, ULONG cbInfo)
{
    struct _stat st;
    (void)ulClass; (void)cbInfo;
    if (_fstat(hf, &st) != 0) return 1;
    ((PFILESTATUS3)pInfo)->cbFile = (ULONG)st.st_size;
    return NO_ERROR;
}

static APIRET DosRead(HFILE hf, PVOID pBuf, ULONG cbRead, PULONG pcbActual)
{
    int n = _read(hf, pBuf, (unsigned int)cbRead);
    if (n < 0) return 1;
    if (pcbActual) *pcbActual = (ULONG)n;
    return NO_ERROR;
}

static APIRET DosClose(HFILE hf)
{
    _close(hf);
    return NO_ERROR;
}

static APIRET DosCreateDir(PSZ pszDir, PVOID peaop2)
{
    (void)peaop2;
    _mkdir(pszDir); /* ignore "already exists" like OS/2's caller does */
    return NO_ERROR;
}

static APIRET DosQueryCurrentDir(ULONG ulDisk, PBYTE pBuf, PULONG pcbBuf)
{
    (void)ulDisk;
    if (_getcwd((char *)pBuf, (int)(pcbBuf ? *pcbBuf : 260)) == NULL) return 1;
    return NO_ERROR;
}

static APIRET DosSetCurrentDir(PSZ pszDir)
{
    if (_chdir(pszDir) != 0) return 1;
    return NO_ERROR;
}

static APIRET DosExit(ULONG action, ULONG result)
{
    (void)action;
    exit((int)result);
    return NO_ERROR; /* unreachable */
}

#endif /* _OS2_COMPAT_H */
