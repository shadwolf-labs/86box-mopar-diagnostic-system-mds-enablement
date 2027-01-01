/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          IBM PS/2 Image Adapter/A: connection to 86Box. START HERE.
 *
 *          WHAT THE CARD IS
 *
 *          A Micro Channel display card of 1990 for document imaging: up to
 *          1600x1200 on a large monochrome monitor. It is a small computer
 *          of its own. A 32-bit "display controller and processor" (DCP)
 *          runs a program that the PC loads into the card, and that program
 *          does all the drawing. The PC never draws on it directly.
 *
 *          The card does not replace the PC's own VGA, it sits beside it. The
 *          PC has one monitor, which is connected to this card. The VGA has
 *          none: its picture goes to the card, through the auxiliary video
 *          connector (ibm_ia_attach_vga). The PS/55 Display Adapter in 86Box
 *          (vid_ps55da2.c) is wired the same way.
 *
 *          HOW THE PC USES IT
 *
 *            1. IBM's driver IMGAIDOS.SYS stops the processor, copies its
 *               program into the card through a 4 KB memory window, and
 *               starts it.
 *            2. To draw, the driver writes a request into card memory and
 *               raises "attention", which interrupts the processor.
 *            3. The program carries the request out. It may fetch pictures
 *               and fonts from the PC's memory by itself (bus mastering).
 *            4. It then interrupts the PC (IRQ 9) to say it is finished.
 *
 *          After a reset the card passes the VGA picture through unchanged.
 *          Once started, its program shows the VGA picture by copying it into
 *          card memory, until an application asks for a mode of the card.
 *
 *          HOW THE EMULATION IS DIVIDED
 *
 *            PC side                                       card side
 *            vid_ibm_ia.c  -->  vid_ibm_ia_host.c  -->  vid_ibm_dcp.c
 *            (this file)        memory, registers,      the processor
 *                               display                      |
 *                                     ^                      v
 *                                     +---------  vid_ibm_ia_pixel.c
 *                                                 the drawing hardware
 *
 *          Only this file uses the rest of 86Box. The other three are plain C
 *          that can be tested alone; tests/video/vid_ibm_ia_test.c and
 *          vid_ibm_dcp_test.c do that. This file maps the card into the
 *          machine's address spaces, gives the processor its running time,
 *          passes the interrupt on and copies the finished picture to the
 *          screen.
 *
 *          WHERE THE KNOWLEDGE COMES FROM
 *
 *          IBM published two Technical References for this card (S15F-2162
 *          and S71G-3708), but no copy of either was found. What is here was
 *          worked out from what IBM's driver and card program do, and then
 *          measured on a real card. Comments name the source:
 *
 *            ADF   IBM's adapter description files @8DF0.ADF and @8DF4.ADF
 *            DCP   A. Gay, "A VLSI display controller and processor",
 *                  COMPEURO 89: the design of the processor
 *            DRV   what IBM's driver or card program relies on
 *            CARD  measured on a card in a PS/2 Model 80, December 2026
 *
 *          "Unconfirmed" marks what is still an assumption.
 *
 *          SOFTWARE KNOWN TO USE IT
 *
 *          The Mopar Diagnostic System (MDS), Chrysler's dealer diagnostic
 *          computer, a PS/2 Model 80 in a cart. It needs this card in slot 6,
 *          monitor ID 7, two SCSI CD-ROM drives, and the serial cards in
 *          serial_board_mca.c.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "cpu.h"
#include <86box/86box.h>
#include <86box/device.h>
#include <86box/io.h>
#include <86box/machine.h>
#include <86box/mca.h>
#include <86box/mem.h>
#include <86box/pic.h>
#include <86box/plat_unused.h>
#include <86box/rom.h>
#include <86box/timer.h>
#include <86box/video.h>
#include <86box/vid_svga.h>
#include <86box/vid_ibm_ia.h>
#include <86box/vid_ibm_ia_host.h>

/* The contents of U44, 16 KB, "Version 3.00 Date 14-06-90". */
#define IA_ROM_PATH "roms/video/ibm_ia/ibm_ia.bin"

/* CARD: how much longer the PC takes to read a byte of the ROM (a single 8-bit
   chip) and a register than 86Box allows by itself, in ns. The first matters: the
   self-test at power-on runs directly from the ROM, and its waiting loops only
   allow the memory test enough time if they are as slow as on the real card. */
#define IA_ROM_WAIT_NS 800
#define IA_IO_WAIT_NS  540
#define IA_WAIT(ns)    ((int) ((ns) * (cpu_s->rspeed / 1e9)))

/* The processor runs in slices of this length. */
#define IA_SLICE_US     50
#define IA_SLICE_CYCLES 419 /* CARD: at 8.375 MHz; DCP says 120 ns each */

/* DRV programs IRQ 2, which a PS/2 receives as IRQ 9. */
#define IA_IRQ (1 << 9)

typedef struct ibm_ia_t {
    ia_host_t     host;      /* the card itself */
    mem_mapping_t window;    /* 4 KB of card memory in the PC's address space */
    mem_mapping_t rom;       /* the BIOS ROM, just below the window */
    pc_timer_t    timer;     /* gives the processor its running time */
    monitor_t    *monitor;   /* the PC's monitor, connected to this card */
    svga_t       *vga;       /* the PC's VGA, and what it draws on instead: */
    monitor_t     vga_input; /* the auxiliary video connector */
    uint8_t       irq_state; /* for the interrupt functions of 86Box */
    uint32_t      frame;     /* the last frame drawn */
    uint32_t      color;     /* the last VGA color looked up, and its number */
    uint8_t       number;
    uint16_t      io_base; /* 0 while the I/O handlers are not installed */
} ibm_ia_t;

/* Bus mastering: the card reads and writes the PC's memory by itself. */
static uint8_t
ibm_ia_bus_read(void *priv, uint32_t addr)
{
    (void) priv;

    return mem_readb_phys(addr);
}

static void
ibm_ia_bus_write(void *priv, uint32_t addr, uint8_t val)
{
    (void) priv;

    mem_writeb_phys(addr, val);
}

/* The interrupt line stays active until the driver clears the card's status
   register, as Micro Channel interrupts do. */
static void
ibm_ia_update_irq(ibm_ia_t *dev)
{
    if (ia_host_irq(&dev->host))
        picintlevel(IA_IRQ, &dev->irq_state);
    else
        picintclevel(IA_IRQ, &dev->irq_state);
}

/* Called by the VGA at every new line. Just before the vertical retrace its
   picture is complete. The VGA would now send it to the monitor, which
   "override" prevents: that is how 86Box tells a VGA that another card drives
   the monitor. On the next line the VGA may draw again. */
static void
ibm_ia_vga_new_line(svga_t *svga)
{
    const int doubled = svga->vertical_linedbl ? 1 : 0;

    svga->override = (svga->vc == svga->vsyncstart);
    if (svga->override && (svga->lastline > svga->firstline)) {
        svga->monitor->mon_xsize = svga->hdisp;
        svga->monitor->mon_ysize = ((svga->lastline - svga->firstline) << doubled) + 1 + doubled;
    }
}

/* Connect the VGA to the card instead of the monitor. It gets a copy of the
   monitor's description with a picture buffer of its own. */
static int
ibm_ia_attach_vga(ibm_ia_t *dev)
{
    svga_t *svga = svga_get_pri();

    dev->vga_input               = *svga->monitor;
    dev->vga_input.target_buffer = create_bitmap(2048, 2048);
    if (dev->vga_input.target_buffer == NULL)
        return 0;

    dev->vga            = svga;
    svga->monitor       = &dev->vga_input;
    svga->line_callback = ibm_ia_vga_new_line;
    /* The VGA's own connector has no cable, so 3C2h reports no monitor there. */
    svga->cable_connected = 0;
    return 1;
}

/* Undo it, unless the VGA has already been closed. */
static void
ibm_ia_detach_vga(ibm_ia_t *dev)
{
    if ((dev->vga != NULL) && (svga_get_pri() == dev->vga)) {
        dev->vga->monitor         = dev->monitor;
        dev->vga->line_callback   = NULL;
        dev->vga->cable_connected = 1;
        dev->vga->override        = 0;
    }
    destroy_bitmap(dev->vga_input.target_buffer);
}

/* The VGA whose picture the card receives, or NULL while it shows nothing. */
static const svga_t *
ibm_ia_vga(const ibm_ia_t *dev)
{
    const svga_t *svga = dev->vga;

    if ((svga->dispend < 200) || (svga->hdisp < 320) || (svga->monitor->mon_xsize < 320))
        return NULL;
    return svga;
}

/* The size of the VGA picture with the border that the VGA adds. The card
   program recognizes a mode by exactly these numbers (DRV: its table). */
static void
ibm_ia_vga_mode(void *priv, ia_vga_t *mode)
{
    const svga_t *svga = ibm_ia_vga((ibm_ia_t *) priv);

    mode->width = 0;
    if (svga == NULL)
        return;

    mode->width = svga->hdisp;
    if (svga->attrregs[0x10] & 0x40) /* 256 colors: one pixel every two clocks */
        mode->width = 328;
    else if (svga->seqregs[1] & 0x08) /* half the pixel clock */
        mode->width = (svga->hdisp >= 720) ? 378 : 336;
    else
        mode->width += (svga->hdisp >= 720) ? 18 : 16;

    mode->lines     = svga->dispend + ((svga->dispend <= 350) ? 12 : ((svga->dispend <= 400) ? 14 : 16));
    mode->all_lines = (mode->lines > 449) ? 525 : 449;
    if (mode->all_lines <= (mode->lines + 8))
        mode->all_lines = mode->lines + 45;
    mode->vsync_low = !!(svga->miscout & 0x80);
}

/* One line of it, as color numbers. 86Box has already turned these into
   colors, so they are looked up in the palette again. */
static void
ibm_ia_vga_line(void *priv, int line, uint8_t *pixels, int width)
{
    ibm_ia_t       *dev  = (ibm_ia_t *) priv;
    const svga_t   *svga = ibm_ia_vga(dev);
    ia_vga_t        mode;
    const uint32_t *row;
    int             columns;
    int             border;

    memset(pixels, 0, width);
    ibm_ia_vga_mode(dev, &mode);
    if (mode.width == 0)
        return;

    line -= (mode.lines - svga->dispend) / 2;
    if ((line < 0) || (line >= svga->dispend))
        return;
    /* The buffer may hold fewer lines or more columns than the VGA sends. */
    line    = svga->y_add + (line * svga->monitor->mon_ysize) / svga->dispend;
    row     = svga->monitor->target_buffer->line[line & 0x7ff];
    columns = (mode.width < 400) ? ((mode.width == 378) ? 360 : 320) : svga->hdisp;
    border  = (mode.width - columns) / 2;

    for (int x = 0; (x < columns) && ((x + border) < width); x++) {
        const uint32_t color = row[(svga->left_overscan + (x * svga->monitor->mon_xsize) / columns) & 0x7ff] & 0xffffff;

        if (color != dev->color) {
            int n = 0;

            while ((n < 255) && ((svga->pallook[n] & 0xffffff) != color))
                n++;
            dev->color  = color;
            dev->number = n;
        }
        pixels[x + border] = dev->number;
    }
}

/* After a reset the card passes the VGA picture straight through. */
static void
ibm_ia_copy_vga(const svga_t *svga, int y, uint32_t *line, int width)
{
    if (svga == NULL)
        memset(line, 0, width * sizeof(uint32_t));
    else
        memcpy(line, &svga->monitor->target_buffer->line[(svga->y_add + y) & 0x7ff][svga->left_overscan], width * sizeof(uint32_t));
}

/* Draw the whole picture once per frame. */
static void
ibm_ia_draw(ibm_ia_t *dev)
{
    monitor_t    *monitor = dev->monitor;
    const svga_t *svga    = ibm_ia_vga(dev);
    int           width;
    int           height;
    const int     on = ia_host_display(&dev->host, &width, &height);

    if (!on && (svga != NULL)) {
        width  = svga->monitor->mon_xsize;
        height = svga->monitor->mon_ysize;
    }

    if ((width != monitor->mon_xsize) || (height != monitor->mon_ysize) || video_force_resize_get_monitor(monitor)) {
        monitor->mon_xsize = width;
        monitor->mon_ysize = height;
        set_screen_size_monitor(width, height, monitor);
        if (video_force_resize_get_monitor(monitor))
            video_force_resize_set_monitor(0, monitor);
    }

    video_wait_for_buffer_monitor(monitor);
    for (int y = 0; y < height; y++) {
        uint32_t *line = (uint32_t *) monitor->target_buffer->line[y];

        if (on)
            ia_host_display_line(&dev->host, y, line, width);
        else
            ibm_ia_copy_vga(svga, y, line, width);
    }
    video_blit_memtoscreen_monitor(0, 0, width, height, monitor);
    monitor->mon_res_x = width;
    monitor->mon_res_y = height;
    monitor->mon_bpp   = 8;
    frames++;
}

/* Called every IA_SLICE_US microseconds of emulated time. */
static void
ibm_ia_poll(void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    timer_advance_u64(&dev->timer, IA_SLICE_US * TIMER_USEC);
    ia_host_run(&dev->host, IA_SLICE_CYCLES);
    ibm_ia_update_irq(dev);
    if (dev->frame != dev->host.frame_count) {
        dev->frame = dev->host.frame_count;
        ibm_ia_draw(dev);
    }
}

/* The ROM is below the window, or hidden by it. */
static void
ibm_ia_map_memory(ibm_ia_t *dev)
{
    const uint32_t base = ia_host_window_base(&dev->host);
    const uint32_t size = ia_host_window_size(&dev->host);

    if (size == IA_WINDOW_SIZE)
        mem_mapping_set_addr(&dev->rom, base - IA_WINDOW_SIZE, IA_WINDOW_SIZE);
    else
        mem_mapping_disable(&dev->rom);
    mem_mapping_set_addr(&dev->window, base, size);
}

/* The card's registers are 16 bits wide. The ROM also accesses the lower halves
   of some as bytes; what the upper halves would do then is not known. */
static uint16_t
ibm_ia_inw(uint16_t port, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    mca_feedback_set(); /* "card selected feedback" */
    cycles -= IA_WAIT(IA_IO_WAIT_NS);
    return ia_host_io_read(&dev->host, port - dev->io_base);
}

static void
ibm_ia_outw(uint16_t port, uint16_t val, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    mca_feedback_set(); /* "card selected feedback" */
    ia_host_io_write(&dev->host, port - dev->io_base, val);
    if ((ia_host_window_size(&dev->host) != dev->window.size) && !ia_host_rom_disabled(&dev->host))
        ibm_ia_map_memory(dev);
    ibm_ia_update_irq(dev);
}

/* The PC writes to the palette of the VGA. The VGA itself has its own handler. */
static void
ibm_ia_vga_palette_outb(uint16_t port, UNUSED(uint8_t val), void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    ia_host_watch(&dev->host, port);
    ibm_ia_update_irq(dev);
}

static uint8_t
ibm_ia_inb(uint16_t port, void *priv)
{
    const uint16_t val = ibm_ia_inw(port & ~1, priv);

    return (port & 1) ? (val >> 8) : (val & 0xff);
}

static void
ibm_ia_outb(uint16_t port, uint8_t val, void *priv)
{
    if (!(port & 1))
        ibm_ia_outw(port, val, priv);
}

/* Memory: the ROM, and the window into card memory. */
static uint8_t
ibm_ia_rom_readb(uint32_t addr, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    mca_feedback_set();
    cycles -= IA_WAIT(IA_ROM_WAIT_NS);
    return dev->host.rom[addr & (IA_WINDOW_SIZE - 1)];
}

static uint8_t
ibm_ia_window_readb(uint32_t addr, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    mca_feedback_set();
    if (ia_host_window_is_rom(&dev->host))
        cycles -= IA_WAIT(IA_ROM_WAIT_NS);
    return ia_host_window_readb(&dev->host, addr & ((IA_WINDOW_SIZE * 2) - 1));
}

static uint16_t
ibm_ia_window_readw(uint32_t addr, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    mca_feedback_set();
    if (ia_host_window_is_rom(&dev->host))
        cycles -= IA_WAIT(IA_ROM_WAIT_NS);
    addr &= (IA_WINDOW_SIZE * 2) - 1;
    return ia_host_window_read(&dev->host, addr) | (ia_host_window_read(&dev->host, addr + 1) << 8);
}

static void
ibm_ia_window_writeb(uint32_t addr, uint8_t val, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    mca_feedback_set();
    ia_host_window_write(&dev->host, addr & ((IA_WINDOW_SIZE * 2) - 1), val);
}

static void
ibm_ia_window_writew(uint32_t addr, uint16_t val, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    ia_host_window_writew(&dev->host, addr & ((IA_WINDOW_SIZE * 2) - 1), val);
}

/* The PC's setup program stores the card's settings in the POS (Programmable
   Option Select) registers. Move everything to where they now say. */
static void
ibm_ia_remap(ibm_ia_t *dev)
{
    if (dev->io_base != 0)
        io_removehandler(dev->io_base, IA_IO_SIZE, ibm_ia_inb, ibm_ia_inw, NULL, ibm_ia_outb, ibm_ia_outw, NULL, dev);
    dev->io_base = 0;
    mem_mapping_disable(&dev->window);
    mem_mapping_disable(&dev->rom);

    if (!ia_host_enabled(&dev->host))
        return;

    dev->io_base = ia_host_io_base(&dev->host);
    io_sethandler(dev->io_base, IA_IO_SIZE, ibm_ia_inb, ibm_ia_inw, NULL, ibm_ia_outb, ibm_ia_outw, NULL, dev);
    if (ia_host_rom_disabled(&dev->host))
        return;
    ibm_ia_map_memory(dev);
}

/* The POS registers themselves. Ports 100h and 101h are the card's ID. */
static uint8_t
ibm_ia_mca_read(const uint16_t port, void *priv)
{
    const ibm_ia_t *dev = (ibm_ia_t *) priv;

    return ia_host_pos_read(&dev->host, port);
}

static void
ibm_ia_mca_write(const uint16_t port, uint8_t val, void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    if (port < 0x102)
        return;

    ia_host_pos_write(&dev->host, port, val);
    ibm_ia_remap(dev);
}

/* "Card selected feedback": whether the card answers at all. */
static uint8_t
ibm_ia_mca_feedb(void *priv)
{
    const ibm_ia_t *dev = (ibm_ia_t *) priv;

    return ia_host_enabled(&dev->host);
}

/* A reset of the channel switches the card off until the BIOS sets it up. */
static void
ibm_ia_mca_reset(void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    ia_host_reset(&dev->host);
    ibm_ia_remap(dev);
}

static void *
ibm_ia_init(const device_t *info)
{
    ibm_ia_t *dev = (ibm_ia_t *) calloc(1, sizeof(ibm_ia_t));
    FILE     *fp;
    int       slot;

    if (dev == NULL)
        return NULL;
    if (svga_get_pri() == NULL) { /* nothing to connect to */
        free(dev);
        return NULL;
    }

    /* As measured: 1 MB of VRAM (bank 0) and 1 MB of work DRAM (bank 7). */
    fp = rom_fopen(IA_ROM_PATH, "rb");
    if ((fp == NULL) || !ia_host_init(&dev->host, 0x81) || (fread(dev->host.rom, 1, IA_ROM_SIZE, fp) != IA_ROM_SIZE) || !ibm_ia_attach_vga(dev)) {
        if (fp != NULL)
            fclose(fp);
        ia_host_close(&dev->host);
        free(dev);
        return NULL;
    }
    fclose(fp);

    dev->monitor = video_monitor_pending;
    video_monitor_set_name(dev->monitor, info->name);
    dev->host.mca_read   = ibm_ia_bus_read;
    dev->host.mca_write  = ibm_ia_bus_write;
    dev->host.monitor_id = device_get_config_int("monitor");
    dev->host.vga_mode   = ibm_ia_vga_mode;
    dev->host.vga_line   = ibm_ia_vga_line;
    dev->host.mca_priv   = dev;
    /* The card program loads only the green palette for these. */
    dev->host.monitor_mono = (dev->host.monitor_id == 5) || (dev->host.monitor_id == 7);

    mem_mapping_add(&dev->window, 0, 0, ibm_ia_window_readb, ibm_ia_window_readw, NULL,
                    ibm_ia_window_writeb, ibm_ia_window_writew, NULL, NULL, MEM_MAPPING_EXTERNAL, dev);
    mem_mapping_disable(&dev->window);
    mem_mapping_add(&dev->rom, 0, 0, ibm_ia_rom_readb, NULL, NULL,
                    NULL, NULL, NULL, NULL, MEM_MAPPING_EXTERNAL | MEM_MAPPING_ROM, dev);
    mem_mapping_disable(&dev->rom);
    slot = device_get_config_int("slot");
    if (slot == 0)
        mca_add(ibm_ia_mca_read, ibm_ia_mca_write, ibm_ia_mca_feedb, ibm_ia_mca_reset, dev);
    else
        mca_add_to_slot(ibm_ia_mca_read, ibm_ia_mca_write, ibm_ia_mca_feedb, ibm_ia_mca_reset, dev, slot - 1);

    io_sethandler(0x03c8, 2, NULL, NULL, NULL, ibm_ia_vga_palette_outb, NULL, NULL, dev);

    timer_add(&dev->timer, ibm_ia_poll, dev, 0);
    timer_set_delay_u64(&dev->timer, IA_SLICE_US * TIMER_USEC);

    return dev;
}

static int
ibm_ia_available(void)
{
    return rom_present(IA_ROM_PATH);
}

static void
ibm_ia_close(void *priv)
{
    ibm_ia_t *dev = (ibm_ia_t *) priv;

    ibm_ia_detach_vga(dev);
    ia_host_close(&dev->host);
    free(dev);
}

/* Software can depend on the slot: IBM's driver takes its options per slot.
   The Mopar Diagnostic System expects the card in slot 6. */
// clang-format off
static const device_config_t ibm_ia_config[] = {
    {
        .name           = "slot",
        .description    = "Slot",
        .type           = CONFIG_SELECTION,
        .default_string = NULL,
        .default_int    = 0,
        .file_filter    = NULL,
        .spinner        = { 0 },
        .selection      = {
            { .description = "First free", .value = 0 },
            { .description = "1",          .value = 1 },
            { .description = "2",          .value = 2 },
            { .description = "3",          .value = 3 },
            { .description = "4",          .value = 4 },
            { .description = "5",          .value = 5 },
            { .description = "6",          .value = 6 },
            { .description = "7",          .value = 7 },
            { .description = "8",          .value = 8 },
            { .description = ""                       }
        },
        .bios           = { { 0 } }
    },
    /* The sizes are those the card program offers for each ID. CARD: the
       monitor of the Mopar Diagnostic System reports 7. */
    {
        .name           = "monitor",
        .description    = "Monitor",
        .type           = CONFIG_SELECTION,
        .default_string = NULL,
        .default_int    = 7,
        .file_filter    = NULL,
        .spinner        = { 0 },
        .selection      = {
            { .description = "1600x1200 and 1024x768 (ID 7)", .value = 7  },
            { .description = "1120x1200 (ID 5)",              .value = 5  },
            { .description = "1024x768 (ID 4)",               .value = 4  },
            { .description = "640x480 (ID 14)",               .value = 14 },
            { .description = ""                                           }
        },
        .bios           = { { 0 } }
    },
    { .name = "", .description = "", .type = CONFIG_END }
};
// clang-format on

const device_t ibm_ia_device = {
    .name          = "IBM PS/2 Image Adapter/A",
    .internal_name = "ibm_ia",
    .flags         = DEVICE_MCA,
    .local         = 0,
    .init          = ibm_ia_init,
    .close         = ibm_ia_close,
    .reset         = NULL,
    .available     = ibm_ia_available,
    .speed_changed = NULL,
    .force_redraw  = NULL,
    .config        = ibm_ia_config
};

/* The card is an addition to the PC's VGA, and is added after it. */
void
ibm_ia_device_add(void)
{
    if (machine_has_bus(machine, MACHINE_BUS_MCA))
        device_add(&ibm_ia_device);
}
