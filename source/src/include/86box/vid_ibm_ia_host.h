/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          IBM PS/2 Image Adapter/A: host (Micro Channel) side.
 *
 *          This part of the card has no dependency on the rest of 86Box:
 *          it holds the on-card memory, the POS registers, the I/O
 *          register block and the 4 KB memory window. vid_ibm_ia.c
 *          connects it to the bus.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#ifndef VIDEO_IBM_IA_HOST_H
#define VIDEO_IBM_IA_HOST_H

#include <stdint.h>
#include <86box/vid_ibm_dcp.h>

#define IA_POS_ID_BASE 0x8df0 /* ADF */
#define IA_POS_ID_DRAM 0x8df4 /* CARD: 1 MB VRAM + 1 MB work DRAM */

#define IA_CODE_SIZE   (512u << 10) /* U26-U29, instruction RAM */
#define IA_LOCAL_SIZE  (8u << 20)   /* 23-bit local address space */
#define IA_BANK_SIZE   (1u << 20)
#define IA_WINDOW_SIZE 0x1000u
#define IA_ROM_SIZE    0x4000u /* U44: four banks of 4 KB */
#define IA_IO_SIZE     0x80u

/* I/O registers, as offsets from the base selected in POS register 3. All
   are accessed as words. "Name" is ours unless a source is given. */
enum {
    IA_REG_MODE       = 0x00, /* bit 1 selects instruction RAM in the window */
    IA_REG_WINDOW0    = 0x02, /* first and last 4 KB of the window in the PC's */
    IA_REG_WINDOW1    = 0x04, /* memory, as address >> 12 */
    IA_REG_PAGE       = 0x06, /* 4 KB page seen through the (first part of the) window */
    IA_REG_STATUS     = 0x08, /* interrupt status, write 1 to clear */
    IA_REG_ENABLE     = 0x0a, /* interrupt enable */
    IA_REG_CONTROL    = 0x0c, /* processor control */
    IA_REG_PC_HIGH    = 0x0e, /* the processor's program address in bytes: bits 16-19 */
    IA_REG_PC         = 0x10, /* and bits 0-15 */
    IA_REG_RESET      = 0x1e, /* bit 0 holds the processor and display in reset */
    IA_REG_SPD_DATA   = 0x20, /* the registers of the SPD chip */
    IA_REG_SPD_INDEX  = 0x22,
    IA_REG_MEMORY_BUS = 0x24, /* DRV: 82h; its purpose is not known */
    IA_REG_MEMORY     = 0x26, /* bit 1 switches card memory on; DRV writes 3 */
    IA_REG_INDEX      = 0x28, /* the registers of the DS chip; reads its status */
    IA_REG_DATA       = 0x2a
};

/* Window mode. CARD: all but bit 1, which is from DRV. */
#define IA_MODE_LOCAL      0x0001 /* card memory */
#define IA_MODE_CODE       0x0002 /* instruction RAM */
#define IA_MODE_REVERSE4   0x0004 /* exchange the pixels in a byte, 4 bits each */
#define IA_MODE_REVERSE2   0x0008 /* reverse the pixels in a byte, 2 bits each */
#define IA_MODE_SWAP       0x0010 /* exchange the halfwords of a longword */
#define IA_MODE_HALFWORDS  0x0020 /* 16-bit values read the same on both sides */
#define IA_MODE_BANK_SHIFT 7      /* the bank of the ROM, where no memory shows */
#define IA_MODE_NO_ROM     0x0040 /* the ROM's upper banks do not show */
#define IA_STATUS_DCP      0x0001 /* request from the display processor */
#define IA_STATUS_DIVIDE   0x0004 /* CARD: the processor stopped after dividing by 0 */
#define IA_STATUS_READ     0x0008 /* CARD: a register from 20h up was read while it ran */
#define IA_CONTROL_ATTN    0x0002 /* attention to the display processor */
#define IA_CONTROL_HALT    0x0004
#define IA_CONTROL_RUN     0x0008 /* reads back 1 while the processor runs */

/* Local I/O locations of the display chips, as the processor sees them. DS
   makes the timing, SPD turns pixels into colors; both have an index register
   and a data register. The names DS and SPD are IBM's (DCP). */
#define IA_IO_WATCH_FIRST   0x05 /* PC addresses to watch, bit 31 is set */
#define IA_IO_WATCH_LAST    0x06
#define IA_IO_WATCH         0x07 /* 2: watch I/O ports; other values are not known */
#define IA_IO_SPD_DATA      0x10
#define IA_IO_SPD_INDEX     0x11 /* reads the monitor ID */
#define IA_IO_DS_INDEX      0x14 /* reads the display status */
#define IA_IO_DS_DATA       0x15
#define IA_DS_STATUS_HSYNC  0x0800
#define IA_DS_STATUS_VSYNC  0x1000
#define IA_DS_STATUS_BLANK  0x2000 /* vertical blanking */
#define IA_DS_STATUS_FIELD  0x8000 /* changes with every frame, or field if interlaced */
#define IA_DS_STATUS_HBLANK 0x4000

#define IA_DS_INDEX_STEP    0x10

/* DS registers. 20h and up are free for software. */
#define IA_DS_ALL_COLUMNS     0 /* pixels of a line including blanking, less one */
#define IA_DS_WIDTH           2 /* last pixel shown */
#define IA_DS_HSYNC           1 /* last pixel before the sync pulse */
#define IA_DS_HSYNC_END       3 /* low 8 bits: last pixel of the sync pulse */
#define IA_DS_ALL_LINES       4 /* lines including blanking, less one */
#define IA_DS_VSYNC           5 /* last line before the sync pulse */
#define IA_DS_HEIGHT          6 /* last line shown, of one field if interlaced */
#define IA_DS_VSYNC_END       7 /* low 5 bits: last line of the sync pulse */
#define IA_DS_START_HIGH      8 /* byte address of the picture */
#define IA_DS_START_LOW       9
#define IA_DS_PITCH           10 /* pixels from one line to the next, less one */
#define IA_DS_MODE            13
#define IA_DS_CONTROL         15
#define IA_DS_MODE_DOUBLED    0x0008 /* every line is shown twice */
#define IA_DS_MODE_INTERLACED 0x0010
#define IA_DS_CONTROL_OWN     0x3000 /* none: the VGA picture is passed through. DRV: 1000h for 640x480, 2000h for the other modes */
/* CARD: what the processor sees of the VGA's signals */
#define IA_DS_CONTROL_INVERT  0x0010 /* blanking reads 1 while blanked */
#define IA_DS_CONTROL_VSYNC   0x0020 /* vertical sync reads 0 during the pulse */
#define IA_DS_CONTROL_BLANK   0x0040 /* 0: blanking always reads 0 */
#define IA_DS_CONTROL_PICTURE 0x0080 /* 0: blanking always reads 1 */

/* SPD registers. */
#define IA_SPD_PALETTE_INDEX 0
#define IA_SPD_PALETTE_DATA  1 /* red, green and blue in turn */
#define IA_SPD_MASK1         2 /* 1 bits blank out bits of a pixel */
#define IA_SPD_MASK2         3
#define IA_SPD_FORMAT        4 /* bits 0-1: log2 of the bits per pixel */
#define IA_SPD_CHECKSUM      5 /* of the displayed picture, for tests */
#define IA_SPD_MONITOR       6 /* compares the signals to the monitor */
#define IA_SPD_CLOCK         7 /* pixel clock */

#define IA_PIXEL_RUN         512 /* CARD: the copy buffer holds 64 bytes */

/* The picture of the system board VGA as the card receives it: 8-bit color
   numbers, including the border. */
typedef struct ia_vga_t {
    int width;     /* pixels of a line, with border; 0 if there is no picture */
    int lines;     /* with border */
    int all_lines; /* with vertical blanking */
    int vsync_low; /* vertical sync is low during the pulse */
} ia_vga_t;

typedef struct ia_host_t {
    uint8_t  rom[IA_ROM_SIZE]; /* U44 */
    uint8_t *code;             /* IA_CODE_SIZE bytes */
    uint8_t *local;            /* IA_LOCAL_SIZE bytes, indexed by local address */

    uint8_t  pos[8];
    uint16_t regs[IA_IO_SIZE / 2];
    uint16_t pos_id;
    uint8_t  local_banks; /* bit n: 1 MB bank n of local memory is fitted */
    uint8_t  monitor_id;  /* the four ID pins of the display connector */
    uint8_t  running;     /* the display processor is out of reset */
    int      ahead;       /* cycles it has run more than it was asked to */
    uint32_t slice_start; /* the processor's clock at frame_pos */

    dcp_t    dcp;
    uint32_t dcp_io[DCP_IO_SIZE]; /* pixel, CRT controller and SPD registers */
    uint32_t run_first;           /* where in pixel_run the fetched pixels start */
    uint8_t  local_last[2];       /* the last halfword that crossed the data lines */
    uint8_t  code_last[2];        /* the same of the instruction RAM */
    uint8_t  memory_on;           /* card memory answers */
    uint8_t  drawing_hung;        /* a drawing command that never ends was given */
    uint8_t *pair_byte;           /* the last 1-bit pixel's byte, during a command */
    uint8_t  pair_old;            /* and what was in it before the command */
    uint32_t run_size;            /* size of the copy buffer in pixels */
    uint32_t drawing_done;        /* dcp.clock when the drawing unit is free again */

    /* VGA pass-through; see ia_host_capture_line(). Times are in processor
       cycles since the start of a VGA frame. */
    ia_vga_t vga;
    uint32_t vga_pos;
    uint32_t vga_cycles;     /* dcp.clock that vga_pos belongs to */
    uint32_t capture_wanted; /* pixels to copy, 0 if none are */
    int      capture_line;
    uint32_t capture_end;             /* cycles until the line has been copied */
    uint32_t capture_start;           /* dcp.clock when copying was asked for */
    uint32_t pixel_run[IA_PIXEL_RUN]; /* pixels fetched by command 7D for 79 */
    uint8_t  monitor_mono;            /* black-and-white: only green is connected */
    uint32_t frame_count;             /* frames since the machine started */
    uint16_t ds_reg[256];             /* DS chip registers, indexed through 14/15 */
    uint8_t  ds_index;                /* set by the processor */
    uint8_t  ds_host_index;           /* set by the PC */
    uint8_t  spd[256];                /* SPD registers, indexed through 11/10 */
    uint8_t  palette[768];            /* red, green, blue */
    uint8_t  palette_index;
    uint8_t  palette_parts[3]; /* red, green and blue on their way in */
    uint8_t  spd_part;         /* which of the three is next */
    uint32_t checksum;
    uint32_t frame_cycles; /* length of a frame */
    uint32_t frame_active; /* and of its part before vertical blanking */
    uint32_t frame_pos;    /* cycles into the current frame */

    /* Access to PC memory as bus master. The address is 24 bits. */
    uint8_t (*mca_read)(void *priv, uint32_t addr);
    void (*mca_write)(void *priv, uint32_t addr, uint8_t val);
    void *mca_priv;

    /* The VGA picture. vga_mode fills in its size; vga_line one line of it. */
    void (*vga_mode)(void *priv, ia_vga_t *vga);
    void (*vga_line)(void *priv, int line, uint8_t *pixels, int width);
} ia_host_t;

/* Returns 0 if the memory could not be allocated. */
extern int  ia_host_init(ia_host_t *ia, uint8_t local_banks);
extern void ia_host_close(ia_host_t *ia);
extern void ia_host_reset(ia_host_t *ia);

/* POS registers, by their port numbers 100h to 107h. */
extern uint8_t ia_host_pos_read(const ia_host_t *ia, uint16_t port);
extern void    ia_host_pos_write(ia_host_t *ia, uint16_t port, uint8_t val);

/* What the POS registers currently select. */
extern int      ia_host_enabled(const ia_host_t *ia);
extern uint16_t ia_host_io_base(const ia_host_t *ia);
extern uint32_t ia_host_window_base(const ia_host_t *ia);
extern uint32_t ia_host_window_size(const ia_host_t *ia);

/* The card's own registers, IA_REG_*. */
extern uint16_t ia_host_io_read(ia_host_t *ia, uint16_t offset);
extern void     ia_host_io_write(ia_host_t *ia, uint16_t offset, uint16_t val);

/* The PC has written to an I/O port of another card. */
extern void ia_host_watch(ia_host_t *ia, uint16_t port);

/* The window; offset is 0 to FFFh, or 1FFFh if it is 8 KB. Which part of card memory it shows is
   set by IA_REG_MODE and IA_REG_PAGE. */
extern int     ia_host_window_is_rom(const ia_host_t *ia);
extern uint8_t ia_host_window_read(ia_host_t *ia, uint32_t offset);
extern uint8_t ia_host_window_readb(ia_host_t *ia, uint32_t offset);
extern void    ia_host_window_write(ia_host_t *ia, uint32_t offset, uint8_t val);
/* POS[1] x00001xx in the ADF: neither ROM nor window. */
extern int ia_host_rom_disabled(const ia_host_t *ia);
/* Picture size; returns 0 while the card shows no picture of its own. */
extern int  ia_host_display(const ia_host_t *ia, int *width, int *height);
extern void ia_host_display_line(const ia_host_t *ia, int y, uint32_t *line, int width);
extern void ia_host_window_writew(ia_host_t *ia, uint32_t offset, uint16_t val);

/* Run the display processor for about count cycles. */
extern void ia_host_run(ia_host_t *ia, int count);

/* Command 77h: copy the next line of the VGA picture to card memory. */
extern void ia_host_capture_line(ia_host_t *ia, uint32_t pixels);

/* Set interrupt status bits, and whether an enabled one is set. */
extern uint8_t *ia_host_local(ia_host_t *ia, uint32_t addr);
extern void     ia_host_raise(ia_host_t *ia, uint16_t bits);
extern int      ia_host_irq(const ia_host_t *ia);

#endif /*VIDEO_IBM_IA_HOST_H*/
