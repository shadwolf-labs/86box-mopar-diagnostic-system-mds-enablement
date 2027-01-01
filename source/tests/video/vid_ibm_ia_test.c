/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          Tests for the IBM PS/2 Image Adapter/A without its processor. The
 *          expected values marked CARD were read from a real card, those
 *          marked ROM are the ones its self-test compares with.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <86box/vid_ibm_ia_host.h>
#include <86box/vid_ibm_ia_pixel.h>

static int failures = 0;

#define CHECK(cond)                                                   \
    do {                                                              \
        if (!(cond)) {                                                \
            printf("%s:%d: failed: %s\n", __FILE__, __LINE__, #cond); \
            failures++;                                               \
        }                                                             \
    } while (0)

static void
test_pos(ia_host_t *ia)
{
    CHECK(ia_host_pos_read(ia, 0x100) == 0xf0);
    CHECK(ia_host_pos_read(ia, 0x101) == 0x8d);
    ia_host_pos_write(ia, 0x100, 0x55); /* the ID is read-only */
    CHECK(ia_host_pos_read(ia, 0x100) == 0xf0);

    CHECK(!ia_host_enabled(ia));
    ia_host_pos_write(ia, 0x102, 0x1d);
    CHECK(ia_host_enabled(ia));

    ia_host_pos_write(ia, 0x103, 0x00);
    CHECK(ia_host_io_base(ia) == 0x1d00);
    CHECK(ia_host_window_base(ia) == 0xc1000);
    ia_host_pos_write(ia, 0x103, 0x7b); /* 4D00h, segment DE00h */
    CHECK(ia_host_io_base(ia) == 0x4d00);
    CHECK(ia_host_window_base(ia) == 0xdf000);
}

static void
test_window(ia_host_t *ia)
{
    ia_host_io_write(ia, IA_REG_WINDOW0, 0xdf); /* the upper half */
    ia_host_io_write(ia, IA_REG_WINDOW1, 0xdf);
    ia_host_io_write(ia, IA_REG_PAGE, 2);
    ia_host_io_write(ia, IA_REG_MODE, 0x63);
    ia_host_window_writew(ia, 0x1010, 0x12a5);
    CHECK(ia->code[0x2010] == 0xa5);
    CHECK(ia->code[0x2011] == 0x12);
    ia_host_window_write(ia, 0x1013, 0x77); /* fills the whole word */
    CHECK(ia->code[0x2012] == 0x77);
    CHECK(ia->code[0x2013] == 0x77);
    ia_host_io_write(ia, IA_REG_MODE, 0x43); /* the bytes of a word exchanged */
    ia_host_window_writew(ia, 0x1014, 0x12a5);
    CHECK(ia->code[0x2014] == 0x12);
    CHECK(ia->code[0x2015] == 0xa5);
    CHECK(ia->local[0x2010] == 0x00);

    ia_host_io_write(ia, IA_REG_MODE, 0x61);
    CHECK(ia_host_window_read(ia, 0x1010) == 0x00);
    ia_host_window_write(ia, 0x1010, 0x5a);
    CHECK(ia->local[0x2010] == 0x5a);

    ia_host_io_write(ia, IA_REG_PAGE, 0x100); /* bank 1 is not fitted */
    ia_host_window_write(ia, 0x1000, 0x12);
    CHECK(ia_host_window_read(ia, 0x1000) == ia->local_last[0]);
}

static void
test_registers(ia_host_t *ia)
{
    ia_host_raise(ia, IA_STATUS_DCP);
    CHECK(ia_host_io_read(ia, IA_REG_STATUS) & IA_STATUS_DCP);
    CHECK(!ia_host_irq(ia));
    ia_host_io_write(ia, IA_REG_ENABLE, IA_STATUS_DCP);
    CHECK(ia_host_irq(ia));
    ia_host_io_write(ia, IA_REG_STATUS, IA_STATUS_DCP);
    CHECK(!ia_host_irq(ia));

    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_RUN);
    CHECK(ia->running);
    CHECK(ia_host_io_read(ia, IA_REG_CONTROL) == IA_CONTROL_RUN);
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_RUN | IA_CONTROL_ATTN);
    CHECK(ia->running);
    CHECK(ia->dcp.flags & DCP_FLAG_ATTN);
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_HALT | IA_CONTROL_RUN);
    CHECK(!ia->running);
    CHECK(ia_host_io_read(ia, IA_REG_CONTROL) == 0);

    /* Halting keeps the program counter; the reset register clears it. */
    ia->dcp.pc = 0x100;
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_RUN);
    CHECK(ia->dcp.pc == 0x100);
    ia_host_io_write(ia, IA_REG_RESET, 1);
    CHECK(ia->dcp.pc == 0);

    /* Every offset is safe, including out-of-range ones. */
    for (uint32_t i = 0; i < 0x10000; i += 2) {
        ia_host_io_write(ia, i, 0xffff);
        (void) ia_host_io_read(ia, i);
    }
    ia_host_window_write(ia, 0xffffffff, 0xff);
    (void) ia_host_window_read(ia, 0xffffffff);
}

/* The ROM: its first bank is below the window, the mode register picks others. */
static void
test_rom(ia_host_t *ia)
{
    for (uint32_t i = 0; i < IA_ROM_SIZE; i++)
        ia->rom[i] = i / IA_WINDOW_SIZE;
    CHECK(ia_host_window_read(ia, 0x0123) == 0);
    for (int bank = 0; bank < 4; bank++) {
        ia_host_io_write(ia, IA_REG_MODE, bank << IA_MODE_BANK_SHIFT);
        CHECK(ia_host_window_read(ia, 0x1123) == ((bank + 1) & 3));
    }
    ia_host_io_write(ia, IA_REG_MODE, 0x40);
    CHECK(ia_host_window_read(ia, 0x1123) == 0xff);
}

/* The window covers the PC's 4 KB pages from one register up to the other. */
static void
test_wide_window(ia_host_t *ia)
{
    ia_host_pos_write(ia, 0x103, 0x58); /* D6000h */
    ia_host_io_write(ia, IA_REG_WINDOW0, 0xd7);
    ia_host_io_write(ia, IA_REG_WINDOW1, 0xd7);
    CHECK(ia_host_window_base(ia) == 0xd7000);
    CHECK(ia_host_window_size(ia) == 0x1000);
    ia_host_io_write(ia, IA_REG_WINDOW0, 0xd6);
    CHECK(ia_host_window_base(ia) == 0xd6000);
    CHECK(ia_host_window_size(ia) == 0x2000);

    /* the page register belongs to the first page that is covered */
    ia_host_io_write(ia, IA_REG_MODE, 0x61);
    ia_host_io_write(ia, IA_REG_PAGE, 0x20);
    ia_host_window_writew(ia, 0x0010, 0x1234);
    ia_host_window_writew(ia, 0x1010, 0x5678);
    ia_host_io_write(ia, IA_REG_WINDOW0, 0xd7);
    CHECK(ia_host_window_read(ia, 0x1010) == 0x34);
    ia_host_io_write(ia, IA_REG_PAGE, 0x21);
    CHECK(ia_host_window_read(ia, 0x1010) == 0x78);
}

/* An access to a watched port sets flag 19. The PC sees bit 2 only while flag
   17 is set as well and the bit is enabled. */
static void
test_watch(ia_host_t *ia)
{
    ia->running = 1;
    ia_host_io_write(ia, IA_REG_STATUS, 0xffff);
    ia_host_io_write(ia, IA_REG_ENABLE, 0);
    ia->dcp.flags                 = 0;
    ia->dcp_io[IA_IO_WATCH]       = 0;
    ia->dcp_io[IA_IO_WATCH_FIRST] = 0x800003c8;
    ia->dcp_io[IA_IO_WATCH_LAST]  = 0x800003c9;
    ia_host_watch(ia, 0x3c9);
    CHECK(ia->dcp.flags == 0); /* not switched on */
    ia->dcp_io[IA_IO_WATCH] = 2;
    ia_host_watch(ia, 0x3c7);
    CHECK(ia->dcp.flags == 0);
    ia_host_watch(ia, 0x3c9);
    CHECK(ia->dcp.flags == DCP_FLAG_WATCH);
    ia->dcp.flags |= DCP_FLAG_READY;
    CHECK(ia_host_io_read(ia, IA_REG_STATUS) == 0);
    ia_host_io_write(ia, IA_REG_ENABLE, 0xffff);
    CHECK((ia_host_io_read(ia, IA_REG_STATUS) == 0) && !ia_host_irq(ia)); /* the PC hears nothing of it */
    ia_host_io_write(ia, IA_REG_ENABLE, 0);
    ia->dcp.flags           = 0;
    ia->dcp_io[IA_IO_WATCH] = 0;
    ia->running             = 0;
}

/* A division by 0 stops the processor and interrupts the PC, if it wants that. */
static void
test_divide(ia_host_t *ia)
{
    static const uint16_t code[] = { 0x2521, 0x0013, 0xc7ff, 0xe7ff }; /* r2 / r1, r3 += 1, stay */

    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_HALT);
    for (int enabled = 0; enabled < 2; enabled++) {
        ia_host_io_write(ia, IA_REG_RESET, 1);
        for (int i = 0; i < 4; i++) {
            ia->code[i * 2]     = code[i] & 0xff;
            ia->code[i * 2 + 1] = code[i] >> 8;
        }
        ia->dcp.r[1] = 0;
        ia->dcp.r[2] = 7;
        ia->dcp.r[3] = 0;
        ia_host_io_write(ia, IA_REG_ENABLE, enabled ? IA_STATUS_DIVIDE : 0);
        ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_RUN);
        ia_host_run(ia, 200);
        CHECK(ia->dcp.r[3] == (uint32_t) !enabled);
        CHECK(ia_host_io_read(ia, IA_REG_STATUS) == IA_STATUS_DIVIDE);
        CHECK(ia_host_irq(ia) == enabled);
    }
    /* CARD: the run bit reads 0. If the status bit is still set, the processor
       only gets two instructions further. */
    CHECK(ia_host_io_read(ia, IA_REG_CONTROL) == 0);
    ia->dcp.pc   = 0;
    ia->dcp.r[1] = 1;
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_RUN);
    CHECK((ia->dcp.r[3] == 1) && (ia->dcp.pc == 4));
    CHECK(ia_host_io_read(ia, IA_REG_CONTROL) == 0);
    ia->dcp.pc   = 2;
    ia->dcp.r[3] = 0;

    ia_host_io_write(ia, IA_REG_STATUS, IA_STATUS_DIVIDE);
    CHECK(!ia_host_irq(ia));
    ia_host_run(ia, 200);
    CHECK(ia->dcp.r[3] == 0); /* it still waits */
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_RUN);
    ia_host_run(ia, 200);
    CHECK(ia->dcp.r[3] == 1);
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_HALT);
    ia_host_io_write(ia, IA_REG_ENABLE, 0);
    ia_host_io_write(ia, IA_REG_MEMORY, 3);
}

/* CARD: the program address can be read and set, and only bit 1 of the memory
   register switches the card memory on. */
static void
test_address(ia_host_t *ia)
{
    ia->running = 0;
    ia_host_io_write(ia, IA_REG_PC, 0x1234);
    ia_host_io_write(ia, IA_REG_PC_HIGH, 0x5678);
    CHECK((ia_host_io_read(ia, IA_REG_PC_HIGH) == 8) && (ia_host_io_read(ia, IA_REG_PC) == 0x1234));
    ia_host_io_write(ia, IA_REG_PC_HIGH, 0);
    ia_host_io_write(ia, IA_REG_PC, 0);
    CHECK((ia_host_io_read(ia, IA_REG_PC_HIGH) == 0) && (ia_host_io_read(ia, IA_REG_PC) == 0));

    /* CARD: reading a register from 20h up sets a status bit, but only while the
       processor runs. */
    ia_host_io_write(ia, IA_REG_STATUS, 0xffff);
    ia_host_io_read(ia, 0x20);
    CHECK(ia_host_io_read(ia, IA_REG_STATUS) == 0);
    ia->running = 1;
    ia_host_io_read(ia, 0x1e);
    CHECK(ia_host_io_read(ia, IA_REG_STATUS) == 0);
    ia_host_io_read(ia, 0x20);
    CHECK(ia_host_io_read(ia, IA_REG_STATUS) == IA_STATUS_READ);
    ia->running = 0;
    ia_host_io_write(ia, IA_REG_STATUS, 0xffff);

    ia_host_io_write(ia, IA_REG_MEMORY, 0xfffd);
    CHECK(ia_host_local(ia, 0) == NULL);
    ia_host_io_write(ia, IA_REG_MEMORY, 2);
    CHECK(ia_host_local(ia, 0) != NULL);
    ia_host_io_write(ia, IA_REG_MEMORY, 3);
}

/* CARD: calculations with 1-bit pixels, as the real card made them. */
static void
test_1bit(ia_host_t *ia)
{
    static const struct {
        uint8_t mix;
        uint8_t src[4];
        uint8_t dst[4];
        uint8_t result[4];
    } cases[] = {
        // clang-format off
        { 17, { 0x84, 0x94, 0x5f, 0x76 }, { 0xfe, 0xe3, 0x81, 0x51 }, { 0x56, 0x71, 0xde, 0x25 } },
        { 18, { 0x56, 0xf3, 0x63, 0xfc }, { 0x2b, 0x5a, 0xf8, 0xef }, { 0x55, 0xa7, 0x95, 0x33 } },
        { 19, { 0xff, 0x66, 0xa0, 0x85 }, { 0x1a, 0xee, 0xf8, 0x8b }, { 0x09, 0x44, 0x98, 0xc0 } },
        { 21, { 0x60, 0x04, 0x4e, 0xd8 }, { 0xb6, 0x83, 0xa6, 0x85 }, { 0x55, 0x40, 0x54, 0x01 } },
        { 22, { 0x56, 0xd0, 0x2e, 0x38 }, { 0xfd, 0x6f, 0xc0, 0x1b }, { 0x53, 0x47, 0x51, 0x11 } },
        { 23, { 0x6f, 0xe7, 0xa7, 0x66 }, { 0xf3, 0x69, 0x36, 0x52 }, { 0x81, 0x80, 0x86, 0xd4 } },
        { 25, { 0x7b, 0xc8, 0x54, 0xa3 }, { 0x6f, 0x69, 0xac, 0x8b }, { 0x1c, 0xaf, 0xf8, 0x28 } },
        { 26, { 0xae, 0x7d, 0x13, 0xb0 }, { 0xb3, 0x08, 0xa5, 0xe0 }, { 0x15, 0x5b, 0x92, 0x70 } },
        { 29, { 0xe5, 0x6e, 0xed, 0xd4 }, { 0x88, 0x56, 0x75, 0xd8 }, { 0x16, 0x04, 0x54, 0x06 } },
        { 30, { 0xfb, 0x73, 0x9f, 0x1e }, { 0xa5, 0x84, 0xb0, 0xd8 }, { 0x15, 0x40, 0x10, 0x45 } },
        { 31, { 0x10, 0xd1, 0x9e, 0x8f }, { 0xc4, 0x99, 0x7f, 0xa5 }, { 0x82, 0xd5, 0x86, 0xd2 } },
        // clang-format on
    };

    ia->dcp_io[IA_PIX_SRC_MODE]   = 0xc03;
    ia->dcp_io[IA_PIX_DST_MODE]   = 0xc03;
    ia->dcp_io[IA_PIX_PLANES]     = 0xffffffff;
    ia->dcp_io[IA_PIX_COMPARE_FN] = 0;
    for (unsigned i = 0; i < (sizeof(cases) / sizeof(cases[0])); i++) {
        memcpy(&ia->local[0x100], cases[i].src, 4);
        memcpy(&ia->local[0x200], cases[i].dst, 4);
        ia->dcp_io[IA_PIX_FG_MIX] = cases[i].mix;
        ia->dcp_io[IA_PIX_BG_MIX] = cases[i].mix;
        ia->dcp_io[IA_PIX_SRC]    = 0x100 * 8;
        ia->dcp_io[IA_PIX_DST]    = 0x200 * 8;
        ia_pixel_command(ia, 0x7d, 31);
        ia_pixel_command(ia, 0x79, 31);
        CHECK(memcmp(&ia->local[0x200], cases[i].result, 4) == 0);
    }
}

/* The display registers, reached from the PC side. */
static void
ds(ia_host_t *ia, uint8_t index, uint16_t val)
{
    ia_host_io_write(ia, IA_REG_INDEX, index);
    ia_host_io_write(ia, IA_REG_DATA, val);
}

static void
spd(ia_host_t *ia, uint8_t index, uint8_t val)
{
    ia_host_io_write(ia, IA_REG_SPD_INDEX, index);
    ia_host_io_write(ia, IA_REG_SPD_DATA, val);
}

static void
test_index_step(ia_host_t *ia)
{
    /* bit 4 of the index makes it move on */
    ia_host_io_write(ia, IA_REG_INDEX, 0x30);
    ia_host_io_write(ia, IA_REG_DATA, 0x1111);
    ia_host_io_write(ia, IA_REG_DATA, 0x2222);
    ia_host_io_write(ia, IA_REG_INDEX, 0x21);
    CHECK(ia_host_io_read(ia, IA_REG_DATA) == 0x2222);
    CHECK(ia_host_io_read(ia, IA_REG_DATA) == 0x2222);
}

static void
set_640x480(ia_host_t *ia)
{
    static const uint16_t mode[14] = { 0x31f, 0x297, 0x28f, 0x8f7, 0x20c, 0x1f1, 0x1ef, 0x813, 0, 0, 0x28f, 0x70cb, 0xee3, 7 };

    for (int i = 0; i < 14; i++)
        ds(ia, i, mode[i]);
    spd(ia, IA_SPD_MASK1, 0);
    spd(ia, IA_SPD_MASK2, 0);
    spd(ia, IA_SPD_FORMAT, 0x27);
    spd(ia, IA_SPD_CLOCK, 0x47);
}

/* Checksum of one frame, taken from one vertical blanking to the next. */
static uint32_t
checksum(ia_host_t *ia)
{
    while (ia->frame_pos >= ia->frame_active)
        ia_host_run(ia, 64);
    while (ia->frame_pos < ia->frame_active)
        ia_host_run(ia, 64);
    spd(ia, IA_SPD_CHECKSUM, 1);
    while (ia->frame_pos >= ia->frame_active)
        ia_host_run(ia, 64);
    while (ia->frame_pos < ia->frame_active)
        ia_host_run(ia, 64);
    spd(ia, IA_SPD_CHECKSUM, 0);
    return ia->checksum;
}

static uint8_t
fold(uint32_t sum)
{
    return (sum >> 16) ^ (sum >> 8) ^ sum;
}

static void
test_display(ia_host_t *ia)
{
    set_640x480(ia);
    /* CARD: 11.665 ms */
    CHECK((ia->frame_cycles > 97600) && (ia->frame_cycles < 97800));

    /* CARD: a black picture, and a palette of a single color */
    memset(ia->local, 0, IA_BANK_SIZE);
    for (int i = 0; i < 256 * 3; i++)
        ia->palette[i] = i / 3;
    CHECK(checksum(ia) == 0x465507);
    for (int i = 0; i < 256 * 3; i++)
        ia->palette[i] = 1 << (i % 3);
    CHECK(checksum(ia) == 0x2e9854);

    /* ROM: the palette its memory test loads, with the first color black, and
       pictures that count up, count down, and are black */
    for (int i = 0; i < 256 * 3; i++)
        ia->palette[i] = (i < 3) ? 0 : (i - 2);
    for (uint32_t i = 0; i < IA_BANK_SIZE; i++)
        ia->local[i ^ 1] = i;
    CHECK(fold(checksum(ia)) == 0x6a);
    for (uint32_t i = 0; i < IA_BANK_SIZE; i++)
        ia->local[i ^ 1] = ~i;
    CHECK(fold(checksum(ia)) == 0xfa);
    memset(ia->local, 0, IA_BANK_SIZE);
    CHECK(fold(checksum(ia)) == 0x14);

    /* A color is stored once it is complete. */
    spd(ia, IA_SPD_PALETTE_INDEX, 9);
    memset(&ia->palette[27], 0x77, 3);
    spd(ia, IA_SPD_PALETTE_DATA, 1);
    spd(ia, IA_SPD_PALETTE_DATA, 2);
    CHECK(ia->palette[27] == 0x77);
    spd(ia, IA_SPD_PALETTE_DATA, 3);
    CHECK((ia->palette[27] == 1) && (ia->palette[28] == 2) && (ia->palette[29] == 3));
}

/* Draw one pixel of 8 bits over the value d and return the result. */
static uint8_t
draw_over(ia_host_t *ia, uint8_t d, uint8_t s, int function)
{
    ia->local[1]                = d; /* pixel 0; the bytes of a halfword are exchanged */
    ia->dcp_io[IA_PIX_DST]      = 0;
    ia->dcp_io[IA_PIX_DST_MODE] = 0xf03;
    ia->dcp_io[IA_PIX_FG_COLOR] = s;
    ia->dcp_io[IA_PIX_FG_MIX]   = function;
    ia_pixel_command(ia, 0x60, 0);
    return ia->local[1];
}

static void
test_drawing(ia_host_t *ia)
{
    /* CARD: mixes 16-31 of a source 5Ah with 40h and with C4h */
    static const uint8_t mixed[16][2] = {
        { 0x40, 0x5a },
        { 0x1a, 0x96 },
        { 0xe6, 0x6a },
        { 0x9a, 0x1e },
        { 0x5a, 0xc4 },
        { 0x0d, 0xcb },
        { 0xf3, 0x35 },
        { 0x4d, 0x8f },
        { 0x00, 0xff },
        { 0x1a, 0x00 },
        { 0x00, 0x6a },
        { 0x9a, 0xff },
        { 0x00, 0x00 },
        { 0x0d, 0x00 },
        { 0x00, 0x35 },
        { 0x4d, 0x8f }
    };
    /* CARD: which of 3Fh, 40h and 41h compare functions 0-7 let change at 40h */
    static const uint8_t compared[8] = { 7, 0, 1, 6, 2, 5, 4, 3 };

    ia->dcp_io[IA_PIX_PLANES]     = 0xff;
    ia->dcp_io[IA_PIX_DST_PITCH]  = 64;
    ia->dcp_io[IA_PIX_COMPARE_FN] = 0;
    for (int i = 0; i < 16; i++) {
        CHECK(draw_over(ia, 0x40, 0x5a, 16 + i) == mixed[i][0]);
        CHECK(draw_over(ia, 0xc4, 0x5a, 16 + i) == mixed[i][1]);
    }
    CHECK(draw_over(ia, 0x40, 0x5a, 6) == 0x1a);

    ia->dcp_io[IA_PIX_COMPARE] = 0x40;
    for (int i = 0; i < 8; i++) {
        ia->dcp_io[IA_PIX_COMPARE_FN] = i;
        for (int j = 0; j < 3; j++)
            CHECK((draw_over(ia, 0x3f + j, 0x99, 5) == 0x99) == ((compared[i] >> j) & 1));
    }
    ia->dcp_io[IA_PIX_COMPARE_FN] = 0;

    /* CARD: the pattern is the low 16 bits, high bit first */
    ia->dcp_io[IA_PIX_DST]      = 0;
    ia->dcp_io[IA_PIX_FG_MIX]   = 5;
    ia->dcp_io[IA_PIX_BG_MIX]   = 5;
    ia->dcp_io[IA_PIX_FG_COLOR] = 1;
    ia->dcp_io[IA_PIX_BG_COLOR] = 0;
    ia->dcp_io[IA_PIX_PATTERN]  = 0xffff8001;
    ia_pixel_command(ia, 0x75, 16);
    CHECK((ia->local[0 ^ 1] == 1) && (ia->local[1 ^ 1] == 0) && (ia->local[15 ^ 1] == 1) && (ia->local[16 ^ 1] == 1));
    CHECK(ia->dcp_io[IA_PIX_DST] == 17);
    CHECK(ia->dcp_io[IA_PIX_PATTERN] == 0x0003); /* it has gone round by one */
    ia_pixel_command(ia, 0x69, 0x8000);          /* writes the pattern as well */
    ia->dcp_io[IA_PIX_COUNT] = 9;
    ia_pixel_command(ia, 0x74, 0x0040); /* ten bits of a character */
    CHECK((ia->local[27 ^ 1] == 1) && (ia->dcp_io[IA_PIX_PATTERN] == 1) && (ia->dcp_io[IA_PIX_COUNT] == 0));

    /* CARD: 1-bit pixels are compared in pairs. These drawings are four of
       those made on the card: byte before, compare byte, and byte after 0 was
       drawn wherever the pair is less. */
    for (int i = 0; i < 4; i++) {
        static const uint8_t pairs[4][3] = {
            { 0x9a, 0xfc, 0x02 },
            { 0x9d, 0xfc, 0x0d },
            { 0xa3, 0xfc, 0x03 },
            { 0x94, 0xfc, 0x00 }
        };

        ia->local[0x2000 ^ 1]         = pairs[i][0];
        ia->dcp_io[IA_PIX_DST]        = 0x2000 * 8;
        ia->dcp_io[IA_PIX_DST_MODE]   = 0xc03;
        ia->dcp_io[IA_PIX_PATTERN]    = 0;
        ia->dcp_io[IA_PIX_COMPARE]    = pairs[i][1];
        ia->dcp_io[IA_PIX_COMPARE_FN] = 2;
        ia_pixel_command(ia, 0x75, 7);
        CHECK(ia->local[0x2000 ^ 1] == pairs[i][2]);
    }
    ia->dcp_io[IA_PIX_COMPARE_FN] = 0;
    ia->dcp_io[IA_PIX_DST_MODE]   = 0xf03;

    /* CARD: this command never ends */
    ia_pixel_command(ia, 0x7b, 0);
    ia->dcp.bus.io_read(ia, IA_PIX_DST); /* the processor stops when it wants something more */
    CHECK(ia->dcp.stop == DCP_STOP_DRAWING);
    ia_host_io_write(ia, IA_REG_CONTROL, IA_CONTROL_HALT | IA_CONTROL_RUN);
    CHECK(ia_host_io_read(ia, IA_REG_CONTROL) == (IA_CONTROL_HALT | IA_CONTROL_RUN));
    ia_host_io_write(ia, IA_REG_RESET, 1);
    CHECK(ia->dcp.stop == DCP_RUNNING);
    CHECK(ia_host_io_read(ia, IA_REG_CONTROL) == 0);
    ia_host_io_write(ia, IA_REG_MEMORY, 3);

    /* CARD: a run longer than the buffer of 64 bytes replaces its beginning */
    for (int i = 0; i < 256; i++)
        ia->local[i ^ 1] = i;
    ia->dcp_io[IA_PIX_SRC]       = 0;
    ia->dcp_io[IA_PIX_SRC_MODE]  = 0xf03;
    ia->dcp_io[IA_PIX_SRC_PITCH] = 64;
    ia->dcp_io[IA_PIX_DST]       = 0x1000;
    ia_pixel_command(ia, 0x7d, 64);
    ia_pixel_command(ia, 0x79, 64);
    CHECK((ia->local[0x1000 ^ 1] == 64) && (ia->local[0x1001 ^ 1] == 65) && (ia->local[0x1002 ^ 1] == 2));
    CHECK(ia->dcp_io[IA_PIX_SRC] == 65);
}

int
main(void)
{
    ia_host_t ia;

    if (!ia_host_init(&ia, 0x01))
        return 1;
    ia_host_io_write(&ia, IA_REG_MEMORY, 3);
    ia_pixel_command(&ia, 0x79, 0xffff); /* safe before anything was fetched */
    test_pos(&ia);
    test_window(&ia);
    test_registers(&ia);
    test_rom(&ia);
    test_wide_window(&ia);
    test_watch(&ia);
    test_divide(&ia);
    test_address(&ia);
    test_1bit(&ia);
    test_index_step(&ia);
    test_display(&ia);
    test_drawing(&ia);
    ia_host_reset(&ia);
    CHECK(!ia_host_enabled(&ia));
    ia_host_close(&ia);

    printf("%s\n", failures ? "FAIL" : "PASS");
    return failures != 0;
}
