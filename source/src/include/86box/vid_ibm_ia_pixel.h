/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          IBM PS/2 Image Adapter/A: pixel hardware of the display processor.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#ifndef VIDEO_IBM_IA_PIXEL_H
#define VIDEO_IBM_IA_PIXEL_H

#include <stdint.h>
#include <86box/vid_ibm_ia_host.h>

/* Local I/O locations of the pixel hardware. Names are ours. The
   destination and source maps have the same three registers each. */
enum {
    IA_PIX_FG_COLOR   = 0x40,
    IA_PIX_FG_MIX     = 0x41,
    IA_PIX_BG_COLOR   = 0x42,
    IA_PIX_BG_MIX     = 0x43,
    IA_PIX_PLANES     = 0x44, /* write mask */
    IA_PIX_COUNT      = 0x45, /* character bits to draw, less one */
    IA_PIX_PATTERN    = 0x46, /* 16 bits; 1 selects foreground */
    IA_PIX_DST        = 0x48, /* pixel address */
    IA_PIX_DST_PITCH  = 0x4a,
    IA_PIX_DST_MODE   = 0x4b,
    IA_PIX_SRC        = 0x4c,
    IA_PIX_SRC_PITCH  = 0x4e,
    IA_PIX_SRC_MODE   = 0x4f,
    IA_PIX_COMPARE    = 0x50,
    IA_PIX_COMPARE_FN = 0x51
};

/* Map mode register. */
#define IA_MODE_AXIAL     0x0001 /* step along the major axis only */
#define IA_MODE_X_MAJOR   0x0002
#define IA_MODE_Y_NEG     0x0004
#define IA_MODE_X_NEG     0x0008
#define IA_MODE_BIT4      0x0010 /* CARD: prevents drawing; purpose unknown */
#define IA_MODE_BPP_SHIFT 8      /* log2 of the bits per pixel */
#define IA_MODE_WRITE     0x0400 /* 0: move without drawing, used to clip */
#define IA_MODE_FG        0x0800 /* single pixels and lines: 0 selects background */
#define IA_MODE_LINE      0x1000 /* line steps by the processor take effect */

/* The mix that puts the source in place of the destination. */
#define IA_MIX_REPLACE 5

/* A write to local I/O location reg (60h or above). Returns the processor cycle
   from which on the drawing unit can take the next one. */
extern uint32_t ia_pixel_command(ia_host_t *ia, uint8_t reg, uint32_t val);
/* A read of local I/O location 6Ch to 6Eh. */
extern uint32_t ia_pixel_read(ia_host_t *ia, uint8_t reg);
/* One step of a line drawn by the processor's line instruction. */
extern void ia_pixel_line_step(ia_host_t *ia, int diagonal);

#endif /*VIDEO_IBM_IA_PIXEL_H*/
