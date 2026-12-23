/* Minimal pmbitmap.h compatibility shim for inf2html.c -- just the
 * OS/2 .BMP bitmap-file-header layout and BFT_* constants it reads/
 * writes; no real Presentation Manager bitmap rendering involved.
 */
#ifndef _PMBITMAP_COMPAT_H
#define _PMBITMAP_COMPAT_H

#include "os2.h"

#define BFT_BMAP  0x4d42  /* 'BM' */
#define BFT_bMAP  0x4d62  /* 'Mb' (byte-swapped, as inf2html.c checks for) */

#define LOBYTE(w) ((BYTE)((w) & 0xff))
#define HIBYTE(w) ((BYTE)(((w) >> 8) & 0xff))

typedef struct _RGB {
    BYTE bBlue;
    BYTE bGreen;
    BYTE bRed;
} RGB, *PRGB;

#pragma pack(push, 1)
typedef struct _BITMAPINFOHEADER2_MIN {
    ULONG  cbFix;
    ULONG  cx;
    ULONG  cy;
    USHORT cPlanes;
    USHORT cBitCount;
} BITMAPINFOHEADER_MIN;

typedef struct _BITMAPFILEHEADER {
    USHORT usType;
    ULONG  cbSize;
    SHORT  xHotspot;
    SHORT  yHotspot;
    ULONG  offBits;
    BITMAPINFOHEADER_MIN bmp;
} BITMAPFILEHEADER, *PBITMAPFILEHEADER;
#pragma pack(pop)

#endif /* _PMBITMAP_COMPAT_H */
