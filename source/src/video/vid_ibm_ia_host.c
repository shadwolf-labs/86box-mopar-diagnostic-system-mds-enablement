/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          IBM PS/2 Image Adapter/A: memory, registers and display.
 *
 *          See vid_ibm_ia.c for an overview. This file is everything on the
 *          card except the processor and the drawing hardware, seen from
 *          both sides:
 *
 *          - functions named ia_dcp_* are called by the processor
 *            (vid_ibm_dcp.c): fetching its program, reading and writing
 *            memory, and its local I/O locations;
 *          - functions named ia_host_* are called from the PC side
 *            (vid_ibm_ia.c): POS registers, I/O registers, the memory
 *            window, running time, and the finished picture.
 *
 *          The card has two memories. Instruction RAM (512 KB) holds the
 *          program. Local memory (8 MB of address space, 2 MB fitted) holds
 *          the picture and the program's data. The PC loads both through the
 *          same 4 KB window; a mode register says which one it shows.
 *
 *          Sources, cited below by the short name:
 *          - ADF: IBM adapter description file @8DF0.ADF;
 *          - DCP: A. Gay, "A VLSI display controller and processor",
 *            COMPEURO 89 proceedings;
 *          - DRV: behaviour required by IBM's DOS driver IMGAIDOS.SYS,
 *            AI version 1.03. Offsets are into its load image.
 *
 *          - CARD: measured on a 1 MB VRAM + 1 MB DRAM card in a PS/2 Model
 *            80, December 2026.
 *
 *          No register description of this card is known to be available,
 *          so anything that rests on DRV alone is an observation of what
 *          the driver relies on, not a specification.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <86box/vid_ibm_ia_host.h>
#include <86box/vid_ibm_ia_pixel.h>

/* The next word of the program. */
static uint16_t
ia_dcp_fetch(void *priv, uint32_t addr)
{
    const ia_host_t *ia = (ia_host_t *) priv;

    addr &= IA_CODE_SIZE - 2;
    return ia->code[addr] | (ia->code[addr + 1] << 8);
}

/* One byte as the processor sees it. The processor is big-endian and the
   host little-endian; local memory is wired so that 16-bit values agree,
   which exchanges the bytes of each halfword.

   In the Micro Channel space bits 27-29 of the address select the format
   (DCP: "controlled by high-order bits of the AP address"). The program
   uses 88000000h for bytes and A8000000h for halfwords. Others are not
   known. */
static uint32_t
ia_swizzle(uint32_t addr)
{
    if (!(addr & 0x80000000) || (addr & 0x20000000))
        return addr ^ 1;
    return addr;
}

/* The byte of card memory at an address, or NULL if nothing answers there: in a
   missing bank, and everywhere before the PC has switched the memory on. CARD:
   a reset through IA_REG_RESET switches it off, and writing IA_REG_MEMORY with
   bit 1 set on again; the contents stay. */
uint8_t *
ia_host_local(ia_host_t *ia, uint32_t addr)
{
    addr &= IA_LOCAL_SIZE - 1;
    if (!ia->memory_on || !(ia->local_banks & (1 << (addr / IA_BANK_SIZE))))
        return NULL;
    return &ia->local[addr];
}

/* Data memory. Bit 31 of the address selects the PC's memory. CARD: where no card
   memory answers, the processor and the PC read what crossed its 16 data lines
   last, for either of them. */
static uint32_t
ia_dcp_read(void *priv, uint32_t addr, int size)
{
    ia_host_t *ia  = (ia_host_t *) priv;
    uint32_t   val = 0;

    for (int i = 0; i < size; i++) {
        const uint32_t a = ia_swizzle(addr + i);
        uint8_t        b = 0xff;

        if (a & 0x80000000) {
            if (ia->mca_read != NULL)
                b = ia->mca_read(ia->mca_priv, a & 0xffffff);
        } else {
            const uint8_t *p = ia_host_local(ia, a);

            b = (p != NULL) ? *p : ia->local_last[a & 1];
        }
        val = (val << 8) | b;
    }
    if (!(addr & 0x80000000)) {
        ia->local_last[0] = val;
        ia->local_last[1] = (size == 1) ? val : (val >> 8);
    }
    return val;
}

static void
ia_dcp_write(void *priv, uint32_t addr, uint32_t val, int size)
{
    ia_host_t *ia = (ia_host_t *) priv;

    if (ia->drawing_hung && !(addr & 0x80000000)) /* CARD: nothing arrives any more */
        return;
    for (int i = 0; i < size; i++) {
        const uint32_t a = ia_swizzle(addr + i);
        const uint8_t  b = val >> (8 * (size - 1 - i));

        if (a & 0x80000000) {
            if (ia->mca_write != NULL)
                ia->mca_write(ia->mca_priv, a & 0xffffff, b);
        } else {
            uint8_t *p = ia_host_local(ia, a);

            if (p != NULL)
                *p = b;
        }
    }
    if (!(addr & 0x80000000)) {
        ia->local_last[0] = val;
        ia->local_last[1] = (size == 1) ? val : (val >> 8);
    }
}

/* Monitor ID pins 0-2 are bits 5-7 and pin 3 is bit 4. */
static uint8_t
monitor_pins(const ia_host_t *ia)
{
    return ((ia->monitor_id & 7) << 5) | ((ia->monitor_id & 8) << 1);
}

/* The register of the DS chip that an index selects. If bit 4 of the index is
   set, the index moves on with every access. The processor and the PC each have
   an index of their own. CARD, and the card's ROM and program rely on it. */
static uint16_t *
ds_register(ia_host_t *ia, uint8_t *index)
{
    uint16_t *reg = &ia->ds_reg[*index & ~IA_DS_INDEX_STEP];

    if (*index & IA_DS_INDEX_STEP)
        *index = IA_DS_INDEX_STEP | ((*index + 1) & 0x0f) | (*index & 0xe0);
    return reg;
}

/* The number of the color at pixel x of line y of the card's own picture.
   CARD: with SPD 2 or 3 all ones the picture is black. A 1 in SPD 2 is taken to
   mask a bit. Of SPD 3 only bits 0-3 count, and all four of them are enough for
   a black picture; what each does is not known. Software leaves both at 0. */
static uint8_t
picture_pixel(const ia_host_t *ia, int x, int y)
{
    const int      log2  = ia->spd[IA_SPD_FORMAT] & 3;
    const int      shift = 3 - log2;
    const int      bpp   = 1 << log2;
    const uint32_t start = ((uint32_t) ia->ds_reg[IA_DS_START_HIGH] << 16) | ia->ds_reg[IA_DS_START_LOW];
    const uint32_t pitch = ((ia->ds_reg[IA_DS_PITCH] | 1) & 0x7ff) + 1; /* CARD: bit 0 is always 1 */
    const uint32_t pixel = y * pitch + x;
    const uint8_t  byte  = ia->local[((start + (pixel >> shift)) ^ 1) & (IA_BANK_SIZE - 1)];
    const int      pos   = 8 - bpp - (int) ((pixel & ((1u << shift) - 1)) * bpp);

    if ((ia->spd[IA_SPD_MASK2] & 0x0f) == 0x0f)
        return 0;
    return (byte >> pos) & ((1 << bpp) - 1) & ~ia->spd[IA_SPD_MASK1];
}

/* Length of a displayed frame (of a field, if interlaced) and of the part of
   it before vertical blanking, in processor cycles. SPD 7 sets the pixel clock:
   bits 0-5 plus 65 are megahertz, and bits 6-7 divide them by 4 or 2 or not at
   all. CARD: this gives the measured frame rate of eight modes to 0.1%. */
static void
update_frame_length(ia_host_t *ia)
{
    const uint32_t columns = (ia->ds_reg[IA_DS_ALL_COLUMNS] & 0xfff) + 1;
    const uint32_t lines   = (ia->ds_reg[IA_DS_ALL_LINES] & 0xfff) + 1;
    const uint32_t shown   = (ia->ds_reg[IA_DS_HEIGHT] & 0xfff) + 1;
    const uint8_t  clock   = ia->spd[IA_SPD_CLOCK];
    const double   mhz     = ((clock & 0x3f) + 65.0) / ((clock < 0x40) ? 4 : ((clock < 0x80) ? 2 : 1));

    /* Anything plausible until a mode has been set. */
    ia->frame_cycles = 138889;
    ia->frame_active = 131945;
    if ((columns < 256) || (lines < 128) || (shown >= lines))
        return;
    ia->frame_cycles = (uint32_t) ((columns * lines) / mhz * 8.375);
    ia->frame_active = (uint32_t) ((uint64_t) ia->frame_cycles * shown / lines);
}

/* The palette chip can calculate a checksum over the colors it displays, which
   the self-test in the card's ROM compares with known values. It is a 24-bit
   shift register with the feedback of the polynomial x^24 + x^7 + x^2 + x + 1;
   red, green and blue of every pixel are added into its upper, middle and
   lower byte. It starts with all ones. CARD: found by comparing all
   polynomials with checksums read from a card. The six values in the ROM
   agree as well.

   CARD: 205 of 210 later checksums agree too, among them all of pictures in 256
   random colors. The other 5 are bad readings: the same picture gave the emulated
   value when it was read again. Only the self-test uses the checksum, and it passes. */
static void
add_frame_to_checksum(ia_host_t *ia)
{
    const int width  = (ia->ds_reg[IA_DS_WIDTH] & 0x7ff) + 1;
    const int height = (ia->ds_reg[IA_DS_HEIGHT] & 0x7ff) + 1;

    for (int y = 0; y < height; y++) {
        for (int x = 0; x < width; x++) {
            const uint8_t *rgb = &ia->palette[picture_pixel(ia, x, y) * 3];

            ia->checksum <<= 1;
            if (ia->checksum & 0x1000000)
                ia->checksum ^= 0x1000087;
            ia->checksum ^= (rgb[0] << 16) | (rgb[1] << 8) | rgb[2];
        }
    }
}

/* The palette chip (SPD). Like the DS chip it can be reached from both sides.
   Register 0 sets the palette index; 1 takes red, green and blue in turn.

   One counter of three says whether red, green or blue is next. CARD: every
   access to any of the registers moves it on, and only register 0 resets it.
   A color is stored when its blue has been written. */
static void
spd_write(ia_host_t *ia, uint8_t index, uint8_t val)
{
    const uint8_t part = ia->spd_part;

    index &= 0x0f;
    ia->spd_part = (part + 1) % 3;
    switch (index) {
        case IA_SPD_PALETTE_INDEX:
            ia->palette_index = val;
            ia->spd_part      = 0;
            break;
        case IA_SPD_PALETTE_DATA:
            ia->palette_parts[part] = val;
            if (part == 2)
                memcpy(&ia->palette[ia->palette_index++ * 3], ia->palette_parts, 3);
            break;
        case IA_SPD_CHECKSUM:
            /* Bit 0 starts it. It stops, and can be read, after a 0. */
            if ((val & 1) && !(ia->spd[index] & 1))
                ia->checksum = 0xffffff;
            break;
        default:
            break;
    }
    ia->spd[index] = val;
    if (index == IA_SPD_CLOCK)
        update_frame_length(ia);
}

static uint8_t
spd_read(ia_host_t *ia, uint8_t index)
{
    const uint8_t  part = ia->spd_part;
    const uint8_t *rgb;
    uint8_t        val;
    uint32_t       line;

    index &= 0x0f;
    ia->spd_part = (part + 1) % 3;
    switch (index) {
        case IA_SPD_PALETTE_DATA:
            val = ia->palette[ia->palette_index * 3 + part];
            if (part == 2)
                ia->palette_index++;
            return val;
        case IA_SPD_CHECKSUM:
            return ia->checksum >> (16 - 8 * part);
        case IA_SPD_MONITOR:
            /* Compares the signals to the monitor. CARD: these rules give what
               was read for 27 colors. The ROM tests eight of them. */
            if (ia->frame_pos >= ia->frame_active)
                return 0x30;
            line = (uint32_t) ((uint64_t) ia->frame_pos * ((ia->ds_reg[IA_DS_HEIGHT] & 0x7ff) + 1) / ia->frame_active);
            rgb  = &ia->palette[picture_pixel(ia, 0, line) * 3];
            val  = 0;
            if ((rgb[0] >= rgb[2]) && (rgb[0] > 0))
                val |= 0x04;
            if (rgb[1] > (2 * rgb[2]))
                val |= 0x08;
            if ((rgb[0] <= rgb[2]) && (rgb[0] < 0xff))
                val |= 0x10;
            if ((rgb[1] <= rgb[2]) && (rgb[1] < 0xff))
                val |= 0x20;
            return val;
        default:
            return ia->spd[index];
    }
}

/* DS chip status. The low bits are the index, bits 11 to 15 say where the
   picture has got to.

   CARD: 11 horizontal sync, 12 vertical sync, 13 vertical blanking, 14
   horizontal blanking, for as long and as often as DS registers 0 to 7 say.
   A sync pulse ends where the low bits of the position are equal to those of
   register 3 or 7. Bit 15 changes at the end of each vertical blanking, in
   every mode; if interlaced, it says which field is shown.

   Not emulated: bit 9, which was set around the end of every other line at 1024
   pixels and now and then in other modes, and what all of them do before a mode
   has been set. */
static int
in_sync(uint32_t pos, uint32_t start, uint32_t end, uint32_t mask)
{
    const uint32_t length = (end - start) & mask;

    return (pos > start) && ((pos - start) <= length);
}

static uint16_t
ds_status(const ia_host_t *ia, uint8_t index)
{
    const uint32_t columns = (ia->ds_reg[IA_DS_ALL_COLUMNS] & 0xfff) + 1;
    const uint32_t lines   = (ia->ds_reg[IA_DS_ALL_LINES] & 0xfff) + 1;
    const uint32_t pos     = ia->frame_pos + (ia->running ? (ia->dcp.clock - ia->slice_start) : 0);
    const uint64_t pixels  = (uint64_t) (pos % ia->frame_cycles) * columns * lines / ia->frame_cycles;
    const uint32_t column  = (uint32_t) (pixels % columns);
    const uint32_t line    = (uint32_t) (pixels / columns);
    uint16_t       val     = index & 0x3f;

    /* CARD: after a reset, until a mode is set, no signal shows here. */
    if (ia->ds_reg[IA_DS_ALL_LINES] == 0)
        return val;
    if ((ia->frame_count + (pos >= ia->frame_cycles)) & 1)
        val |= IA_DS_STATUS_FIELD;
    if ((pos % ia->frame_cycles) >= ia->frame_active)
        val |= IA_DS_STATUS_BLANK;
    if (column > (ia->ds_reg[IA_DS_WIDTH] & 0xfff))
        val |= IA_DS_STATUS_HBLANK;
    if (in_sync(column, ia->ds_reg[IA_DS_HSYNC] & 0xfff, ia->ds_reg[IA_DS_HSYNC_END], 0xff))
        val |= IA_DS_STATUS_HSYNC;
    if (in_sync(line, ia->ds_reg[IA_DS_VSYNC] & 0xfff, ia->ds_reg[IA_DS_VSYNC_END], 0x1f))
        val |= IA_DS_STATUS_VSYNC;
    return val;
}

static uint16_t
ds_read(ia_host_t *ia, uint8_t *index)
{
    const uint8_t reg = *index & 0x0f;
    const int     odd = (*index < 0x20) && ((reg <= IA_DS_HSYNC_END) || (reg == IA_DS_PITCH));

    /* CARD: bit 0 of these registers always reads as 1. */
    return *ds_register(ia, index) | odd;
}

static void
ds_write(ia_host_t *ia, uint8_t *index, uint16_t val)
{
    *ds_register(ia, index) = val;
    update_frame_length(ia);
}

/* VGA pass-through.

   The auxiliary video connector gives the card the output of the system board
   VGA: 8-bit color numbers, blanking and vertical sync. Until an application
   opens the adapter, the card program copies that picture to card memory line
   by line, sixty or seventy times a second, and displays it from there. It
   recognizes the VGA mode by counting pixels and lines. CARD: seen in use, and
   the copied picture was read back in three modes.

   Command 77h waits for the next line, copies it and counts register 45h down
   by one for each pixel. */

#define VGA_LINE_CYCLES 266 /* 31.78 us, in every VGA mode */
#define VGA_BLANK       49  /* 5.9 us, CARD */
#define VGA_SYNC_AFTER  5   /* lines from the end of the picture to sync */

static uint32_t
vga_now(ia_host_t *ia)
{
    const uint32_t frame = ia->vga.all_lines * VGA_LINE_CYCLES; /* never 0 here */

    ia->vga_pos += ia->dcp.clock - ia->vga_cycles;
    ia->vga_cycles = ia->dcp.clock;
    if (ia->vga_pos >= frame) {
        ia->vga_pos %= frame;
        if (ia->vga_mode != NULL)
            ia->vga_mode(ia->mca_priv, &ia->vga);
    }
    return ia->vga_pos;
}

/* Finish a copy whose time has come, or, if the program waits for it, at once. */
static void
vga_finish_capture(ia_host_t *ia, int wait)
{
    uint8_t  pixels[2048];
    uint32_t width = ia->vga.width;

    if (ia->capture_wanted == 0)
        return;
    if ((ia->dcp.clock - ia->capture_start) < ia->capture_end) {
        if (!wait)
            return;
        ia->dcp.clock = ia->capture_start + ia->capture_end;
    }

    if (width > ia->capture_wanted)
        width = ia->capture_wanted;
    if (width > sizeof(pixels))
        width = sizeof(pixels);
    ia->capture_wanted = 0;
    if ((ia->vga_line == NULL) || (width == 0))
        return;

    ia->vga_line(ia->mca_priv, ia->capture_line, pixels, width);
    for (uint32_t i = 0; i < width; i++) {
        uint8_t *p = ia_host_local(ia, (ia->dcp_io[IA_PIX_DST] + i) ^ 1);

        if (p != NULL)
            *p = pixels[i];
    }
    ia->dcp_io[IA_PIX_DST] += width;
    ia->dcp_io[IA_PIX_COUNT] -= width;
}

void
ia_host_capture_line(ia_host_t *ia, uint32_t pixels)
{
    const uint32_t now  = vga_now(ia);
    int            line = now / VGA_LINE_CYCLES;
    uint32_t       wait;

    ia->dcp_io[IA_PIX_COUNT] = pixels - 1;
    if (ia->vga.width == 0)
        return;

    /* Each line begins with its blanking, so one that has not come to its
       pixels is still copied. */
    if ((now % VGA_LINE_CYCLES) >= VGA_BLANK)
        line++;
    if (line >= ia->vga.lines) {
        wait = (ia->vga.all_lines + 1) * VGA_LINE_CYCLES - now;
        line = 0;
    } else
        wait = (line + 1) * VGA_LINE_CYCLES - now;

    ia->capture_wanted = pixels;
    ia->capture_line   = line;
    ia->capture_start  = ia->dcp.clock;
    ia->capture_end    = wait;
}

/* CARD: the drawing unit works by itself. The processor goes on with its
   program and only has to wait if it wants something of the unit, from 40h up,
   before that has finished. */
static void
wait_for_drawing(ia_host_t *ia)
{
    if (ia->drawing_hung) /* see ia_pixel_command() */
        ia->dcp.stop = DCP_STOP_DRAWING;
    if ((int32_t) (ia->drawing_done - ia->dcp.clock) > 0)
        ia->dcp.clock = ia->drawing_done;
}

/* What a location without a function reads back. CARD: most hold 16 bits, some
   fewer, and those that only control drawing cannot be read. */
static uint32_t
ia_dcp_io_held(const ia_host_t *ia, uint8_t reg)
{
    const uint32_t val = ia->dcp_io[reg];

    switch (reg) {
        case 0x02:
        case 0x03:
        case 0x04:
            return 0;
        case 0x0a:
            return 0x1e;
        case 0x0b:
            return val & 0x1fbf;
        case 0x0e:
            return val & 0x7f;
        case 0x45:
            return val & 0x7fff;
        case 0x46:
            return val & 0xffff;
        default:
            if ((reg >= 0x12) && (reg < 0x40))
                return val & 0xffff;
            return ((reg >= 0x40) && (reg < 0x60)) ? 0 : val;
    }
}

/* Local I/O. */
static uint32_t
ia_dcp_io_read(void *priv, uint8_t reg)
{
    ia_host_t *ia = (ia_host_t *) priv;

    if ((reg >= 0x40) && (reg < 0x50))
        vga_finish_capture(ia, 1);
    if (reg >= 0x40)
        wait_for_drawing(ia);

    switch (reg) {
        case IA_IO_SPD_INDEX:
            return monitor_pins(ia);
        case IA_IO_SPD_DATA:
            return spd_read(ia, ia->dcp_io[IA_IO_SPD_INDEX] & 0xff);
        case IA_IO_DS_DATA:
            ia->dcp.clock++;
            return ds_read(ia, &ia->ds_index);
        case IA_IO_DS_INDEX:
            ia->dcp.clock++; /* CARD: one cycle more than others */
            return ds_status(ia, ia->ds_index);
        case IA_PIX_DST: /* CARD: 48-4B read the destination pointer, 4C-4F the source */
        case 0x49:
        case 0x4a:
        case 0x4b:
            return ia->dcp_io[IA_PIX_DST] & 0x07ffffff; /* a pixel address */
        case IA_PIX_SRC:
        case 0x4d:
        case 0x4e:
        case 0x4f:
            return ia->dcp_io[IA_PIX_SRC] & 0x07ffffff;
        case 0x6c: /* reading these also moves the source pointer */
        case 0x6d:
        case 0x6e:
            return ia_pixel_read(ia, reg);
        default:
            return ia_dcp_io_held(ia, reg);
    }
}

/* Some locations only hold a value; writing to others does something: 60h and
   up are commands of the drawing hardware, and 0Ch interrupts the PC. */
static void
ia_dcp_io_write(void *priv, uint8_t reg, uint32_t val)
{
    ia_host_t *ia = (ia_host_t *) priv;

    if (reg >= 0x40) {
        vga_finish_capture(ia, 1);
        wait_for_drawing(ia);
    }

    ia->dcp_io[reg] = val;
    if (reg == IA_IO_DS_INDEX)
        ia->ds_index = val & 0xff;
    else if (reg == IA_IO_DS_DATA)
        ds_write(ia, &ia->ds_index, val);
    else if (reg == IA_IO_SPD_DATA)
        spd_write(ia, ia->dcp_io[IA_IO_SPD_INDEX] & 0xff, val);
    if (reg == DCP_IO_HOST) {
        ia_host_raise(ia, IA_STATUS_DCP);
        dcp_host_busy(&ia->dcp, 1);
    } else if (reg >= 0x60)
        ia->drawing_done = ia_pixel_command(ia, reg, val);
}

/* External branch conditions. 10 stays true until the PC has taken the last
   interrupt (DRV: the ROM's test programs wait for that). CARD: 13 and 15 are
   the blanking and vertical sync of the VGA, 15 with the polarity of its mode; four bits of a register of the DS
   chip change how they read. 11 was always true and 14 false. 12 kept one value
   for a whole test, true in two and false in two; no software is known to use it.

   There is none for the palette of the VGA, which is followed in another way;
   see ia_host_watch(). */
static int
ia_dcp_condition(void *priv, int cond)
{
    ia_host_t *ia = (ia_host_t *) priv;
    uint32_t   now;
    int        line;
    int        active;

    switch (cond) {
        case 10:
            return ia->regs[IA_REG_STATUS / 2] & IA_STATUS_DCP;
        case 11:
        case 12:
            return 1;
        case 13:
            if (!(ia->ds_reg[IA_DS_CONTROL] & IA_DS_CONTROL_PICTURE))
                return 1;
            if (!(ia->ds_reg[IA_DS_CONTROL] & IA_DS_CONTROL_BLANK) || (ia->vga.width == 0))
                return 0;
            now    = vga_now(ia);
            active = ((int) (now / VGA_LINE_CYCLES) < ia->vga.lines) && ((now % VGA_LINE_CYCLES) >= VGA_BLANK);
            /* DRV: the program sets this bit before it looks for blanking. */
            return (ia->ds_reg[IA_DS_CONTROL] & IA_DS_CONTROL_INVERT) ? !active : active;
        case 15:
            line   = vga_now(ia) / VGA_LINE_CYCLES - ia->vga.lines;
            active = (ia->vga.width != 0) && (line >= VGA_SYNC_AFTER) && (line < (VGA_SYNC_AFTER + 2));
            if (ia->vga.vsync_low)
                active = !active;
            return (ia->ds_reg[IA_DS_CONTROL] & IA_DS_CONTROL_VSYNC) ? !active : active;
        default:
            return 0;
    }
}

static void
ia_dcp_line_step(void *priv, int diagonal)
{
    ia_pixel_line_step((ia_host_t *) priv, diagonal);
}

/* CARD: a division by 0 sets bit 2 of the status register. If the PC has enabled
   that bit it also stops the processor and interrupts the PC; otherwise the
   program just goes on. DRV: the PC clears the bit and writes the run bit again to let
   the processor continue.

   The program of IBM's later drivers does this on purpose. The ordinary
   interrupt means that a command is finished, so this is how it asks the PC for
   something in between: it leaves the number of its request at 70001Ch and
   divides by 0. Request 1 is for the colors of the VGA palette. */
static void
ia_dcp_divided_by_zero(void *priv)
{
    ia_host_t *ia = (ia_host_t *) priv;

    ia_host_raise(ia, IA_STATUS_DIVIDE);
    if (!(ia->regs[IA_REG_ENABLE / 2] & IA_STATUS_DIVIDE))
        return;
    ia->dcp.stop = DCP_STOP_DIVIDE;
    ia->running  = 0; /* CARD: the run bit reads 0 */
}

int
ia_host_init(ia_host_t *ia, uint8_t local_banks)
{
    memset(ia, 0, sizeof(ia_host_t));
    ia->code        = calloc(1, IA_CODE_SIZE);
    ia->local       = calloc(1, IA_LOCAL_SIZE);
    ia->local_banks = local_banks;
    ia->run_size    = IA_PIXEL_RUN;
    ia->pos_id      = (local_banks & 0x80) ? IA_POS_ID_DRAM : IA_POS_ID_BASE;
    if ((ia->code == NULL) || (ia->local == NULL)) {
        ia_host_close(ia);
        return 0;
    }
    ia->dcp.bus.fetch           = ia_dcp_fetch;
    ia->dcp.bus.read            = ia_dcp_read;
    ia->dcp.bus.write           = ia_dcp_write;
    ia->dcp.bus.io_read         = ia_dcp_io_read;
    ia->dcp.bus.io_write        = ia_dcp_io_write;
    ia->dcp.bus.condition       = ia_dcp_condition;
    ia->dcp.bus.line_step       = ia_dcp_line_step;
    ia->dcp.bus.divided_by_zero = ia_dcp_divided_by_zero;
    ia->dcp.bus.priv            = ia;
    ia_host_reset(ia);
    return 1;
}

void
ia_host_close(ia_host_t *ia)
{
    free(ia->code);
    free(ia->local);
    ia->code  = NULL;
    ia->local = NULL;
}

/* Channel reset. Memory contents are left alone. */
void
ia_host_reset(ia_host_t *ia)
{
    memset(ia->pos, 0, sizeof(ia->pos));
    memset(ia->regs, 0, sizeof(ia->regs));
    ia->running        = 0;
    ia->frame_pos      = 0;
    ia->capture_wanted = 0;
    ia->vga_cycles     = 0;
    ia->drawing_done   = 0;
    ia->drawing_hung   = 0;
    ia->memory_on      = 0;
    ia->run_first      = 0;
    ia->run_size       = IA_PIXEL_RUN;
    dcp_reset(&ia->dcp);
    update_frame_length(ia);
}

uint8_t
ia_host_pos_read(const ia_host_t *ia, uint16_t port)
{
    switch (port & 7) {
        case 0:
            return ia->pos_id & 0xff;
        case 1:
            return ia->pos_id >> 8;
        default:
            return ia->pos[port & 7];
    }
}

void
ia_host_pos_write(ia_host_t *ia, uint16_t port, uint8_t val)
{
    if ((port & 7) >= 2)
        ia->pos[port & 7] = val;
}

/* ADF: POS[0] (port 102h) bit 0 is the card enable. */
int
ia_host_enabled(const ia_host_t *ia)
{
    return ia->pos[2] & 0x01;
}

/* ADF: POS[1] (port 103h) bits 0-1 select 1D00, 2D00, 3D00 or 4D00. */
uint16_t
ia_host_io_base(const ia_host_t *ia)
{
    return 0x0d00 + (((ia->pos[3] & 0x03) + 1) << 12);
}

/* ADF: POS[1] bits 3-6 select an 8 KB block at C0000h + n * 2000h. */
static uint32_t
ia_window_block(const ia_host_t *ia)
{
    return 0xc0000 + ((uint32_t) ((ia->pos[3] >> 3) & 0x0f) << 13);
}

/* Whether the window covers a half of the block, 0 or 1. CARD: it covers the
   4 KB pages of the PC from the first register up to and including the second.
   Elsewhere the lower half shows the BIOS ROM. DRV: older software only uses
   the upper half (2F19h-2F2Ah), drivers from version 2.10 on the whole block. */
static int
ia_window_covers(const ia_host_t *ia, int half)
{
    const uint32_t page = (ia_window_block(ia) / IA_WINDOW_SIZE) + half;

    return (page >= ia->regs[IA_REG_WINDOW0 / 2]) && (page <= ia->regs[IA_REG_WINDOW1 / 2]);
}

/* The part of the block that is not always ROM. */
uint32_t
ia_host_window_base(const ia_host_t *ia)
{
    return ia_window_block(ia) + (ia_window_covers(ia, 0) ? 0 : IA_WINDOW_SIZE);
}

uint32_t
ia_host_window_size(const ia_host_t *ia)
{
    return ia_window_covers(ia, 0) ? (IA_WINDOW_SIZE * 2) : IA_WINDOW_SIZE;
}

void
ia_host_raise(ia_host_t *ia, uint16_t bits)
{
    ia->regs[IA_REG_STATUS / 2] |= bits;
}

int
ia_host_irq(const ia_host_t *ia)
{
    return !!(ia->regs[IA_REG_STATUS / 2] & ia->regs[IA_REG_ENABLE / 2]);
}

/* The card follows what the PC writes to the palette of the system board VGA.

   The program stores the first and last port to watch, 3C8h and 3C9h, in
   registers 05h and 06h and 2 in 07h. CARD: an access to one of them sets flag
   19 of the processor, which can interrupt it. Nothing else happens: the flag
   stays until the program clears it, and the PC only hears of it from the
   program. The flag stays clear while registers 05h to 07h are empty. */
void
ia_host_watch(ia_host_t *ia, uint16_t port)
{
    if (!ia->running || (ia->dcp_io[IA_IO_WATCH] != 2))
        return;
    if ((port < (ia->dcp_io[IA_IO_WATCH_FIRST] & 0xffff)) || (port > (ia->dcp_io[IA_IO_WATCH_LAST] & 0xffff)))
        return;
    ia->dcp.flags |= DCP_FLAG_WATCH;
}

/* Let the display go on. */
static void
ia_advance_frame(ia_host_t *ia, uint32_t cycles)
{
    const int was_active = ia->frame_pos < ia->frame_active;

    ia->frame_pos += cycles;
    if (was_active && (ia->frame_pos >= ia->frame_active) && (ia->spd[IA_SPD_CHECKSUM] & 1))
        add_frame_to_checksum(ia);
    if (ia->frame_pos >= ia->frame_cycles) {
        ia->frame_pos = 0;
        ia->frame_count++;
        if ((ia->vga.width == 0) && (ia->vga_mode != NULL))
            ia->vga_mode(ia->mca_priv, &ia->vga);
    }
}

/* The display goes on while the processor is halted. */
void
ia_host_run(ia_host_t *ia, int count)
{
    /* The last instruction usually goes past the end: that counts next time. */
    count -= ia->ahead;
    ia->slice_start = ia->dcp.clock;
    while (count > 0) {
        const int slice = (count > 64) ? 64 : count;
        const int ran   = ia->running ? dcp_run(&ia->dcp, slice) : 0;
        const int done  = (ran > 0) ? ran : slice;

        count -= done;
        ia_advance_frame(ia, done);
        ia->slice_start = ia->dcp.clock;
        if (ran <= 0) /* time passes for the VGA all the same */
            ia->vga_cycles -= done;
        vga_finish_capture(ia, 0);
    }
    ia->ahead = -count;
}

uint16_t
ia_host_io_read(ia_host_t *ia, uint16_t offset)
{
    offset &= IA_IO_SIZE - 2;

    /* CARD: reading any register from 20h up while the processor runs sets a
       status bit. What it is for is not known. */
    if (ia->running && (offset >= 0x20))
        ia_host_raise(ia, IA_STATUS_READ);

    switch (offset) {
        case IA_REG_CONTROL:
            /* CARD: 8 while the processor runs, 0 once it has halted. If a
               drawing command hangs it never does. */
            if (ia->drawing_hung)
                return ia->regs[offset / 2];
            return ia->running ? IA_CONTROL_RUN : 0;
        case IA_REG_PC_HIGH:
            return (ia->dcp.pc >> 16) & 0x0f;
        case IA_REG_PC: /* CARD: follows the running program. If a division has
                           stopped it, two more words have been fetched */
            return (ia->dcp.pc + ((ia->dcp.stop == DCP_STOP_DIVIDE) ? 4 : 0)) & 0xffff;
        case IA_REG_DATA:
            return ds_read(ia, &ia->ds_host_index);
        case IA_REG_INDEX:
            return ds_status(ia, ia->ds_host_index);
        case IA_REG_SPD_INDEX:
            return monitor_pins(ia);
        case IA_REG_SPD_DATA:
            return spd_read(ia, ia->regs[IA_REG_SPD_INDEX / 2] & 0xff);
        default: /* CARD: the others from 24h up cannot be read back */
            return (offset < IA_REG_MEMORY_BUS) ? ia->regs[offset / 2] : 0;
    }
}

void
ia_host_io_write(ia_host_t *ia, uint16_t offset, uint16_t val)
{
    offset &= IA_IO_SIZE - 2;

    switch (offset) {
        case IA_REG_STATUS:
            /* DCP: only the host can clear the processor's interrupt. DRV
               clears it by writing 1 (0533h, 2E43h). */
            ia->regs[offset / 2] &= ~val;
            if (val & IA_STATUS_DCP)
                dcp_host_busy(&ia->dcp, 0);
            return;
        case IA_REG_RESET:
            /* CARD: a program loaded over a halted one starts at address 0
               only after this bit has been set and cleared. */
            if (val & 1) {
                ia->running        = 0;
                ia->memory_on      = 0;
                ia->capture_wanted = 0;
                ia->vga_cycles     = 0;
                ia->drawing_done   = 0;
                ia->drawing_hung   = 0;
                dcp_reset(&ia->dcp);
                memset(ia->ds_reg, 0, sizeof(ia->ds_reg));
                ia->ds_host_index           = 0;
                ia->ds_reg[IA_DS_CONTROL]   = 0x00c0; /* CARD */
                ia->regs[IA_REG_STATUS / 2] = 0;      /* an inference: the later drivers rely on it */
            }
            break;
        case IA_REG_CONTROL:
            /* The run bit is a level: DRV (0549h) reads the register, adds
               ATTN and writes it back, and CARD stops answering if the run
               bit is missing. Running again resumes, it does not reset. */
            ia->running = (val & (IA_CONTROL_RUN | IA_CONTROL_HALT)) == IA_CONTROL_RUN;
            if (ia->running && (ia->dcp.stop == DCP_STOP_DIVIDE)) {
                ia->dcp.stop = DCP_RUNNING;
                /* CARD: if the PC has not cleared the status bit first, it stops
                   again after two instructions. */
                if (ia->regs[IA_REG_STATUS / 2] & ia->regs[IA_REG_ENABLE / 2] & IA_STATUS_DIVIDE) {
                    dcp_run(&ia->dcp, 1);
                    dcp_run(&ia->dcp, 1);
                    ia->dcp.stop = DCP_STOP_DIVIDE;
                    ia->running  = 0;
                }
            }
            if (val & IA_CONTROL_ATTN)
                dcp_attention(&ia->dcp);
            break;
        case IA_REG_MEMORY_BUS: /* CARD: it crosses the data lines of the memory */
            ia->local_last[0] = val & 0xff;
            ia->local_last[1] = val >> 8;
            break;
        case IA_REG_MEMORY:
            ia->local_last[0] = val & 0xff;
            ia->local_last[1] = val >> 8;
            ia->memory_on     = !!(val & 2); /* CARD: no other bit does it */
            break;
        case IA_REG_PC_HIGH:
        case IA_REG_PC: /* CARD: while the processor runs, the 16 bits written go
                           to both parts; otherwise to the one addressed */
            if (ia->running || (offset == IA_REG_PC_HIGH))
                ia->dcp.pc = (ia->dcp.pc & 0xffff) | ((uint32_t) (val & 0x0f) << 16);
            if (ia->running || (offset == IA_REG_PC))
                ia->dcp.pc = (ia->dcp.pc & 0xf0000) | (val & 0xfffe);
            break;
        case IA_REG_DATA:
            ds_write(ia, &ia->ds_host_index, val);
            return;
        case IA_REG_INDEX:
            ia->ds_host_index = val & 0xff;
            break;
        case IA_REG_SPD_DATA:
            spd_write(ia, ia->regs[IA_REG_SPD_INDEX / 2] & 0xff, val & 0xff);
            break;
        default:
            break;
    }
    ia->regs[offset / 2] = val;
}

/* The byte the window points at. Where nothing is fitted, that is what crossed the
   data lines of that memory last. DCP: the instruction store can be mapped into
   the window to load microcode. */
static uint8_t *
ia_window_ptr(ia_host_t *ia, uint32_t offset)
{
    /* The page register belongs to the first 4 KB that the window covers. */
    uint32_t addr = ((uint32_t) ia->regs[IA_REG_PAGE / 2] * IA_WINDOW_SIZE) + (offset & (ia_host_window_size(ia) - 1));
    uint8_t *p;

    /* DRV: 61h is written before 16-bit values, which then read the same on
       both sides, and 41h before picture and font bytes, which then keep
       their order in the processor's view. It is the same for instruction RAM:
       the older drivers write their program with 63h, the later ones (version
       2.10) with 03h and the bytes of each word exchanged. */
    if (!(ia->regs[IA_REG_MODE / 2] & IA_MODE_HALFWORDS))
        addr ^= 1;
    if (ia->regs[IA_REG_MODE / 2] & IA_MODE_SWAP)
        addr ^= 2;

    /* CARD: bit 7 of the page selects a second half of the instruction RAM, which
       is not fitted. The bits above it do not matter. */
    if (ia->regs[IA_REG_MODE / 2] & IA_MODE_CODE)
        return (addr & IA_CODE_SIZE) ? &ia->code_last[addr & 1] : &ia->code[addr & (IA_CODE_SIZE - 1)];

    p = ia_host_local(ia, addr);
    return (p != NULL) ? p : &ia->local_last[addr & 1];
}

/* Note a byte that crosses the data lines between the window and a memory. */
static void
ia_window_crossed(ia_host_t *ia, uint32_t offset, uint8_t val)
{
    const uint16_t mode = ia->regs[IA_REG_MODE / 2];
    const int      odd  = (offset ^ !(mode & IA_MODE_HALFWORDS)) & 1;

    if (mode & IA_MODE_CODE)
        ia->code_last[odd] = val;
    else
        ia->local_last[odd] = val;
}

/* Without a memory selected the window shows one of the upper three banks of
   the ROM. The first is always there below the window. */
int
ia_host_window_is_rom(const ia_host_t *ia)
{
    return !(ia->regs[IA_REG_MODE / 2] & (IA_MODE_LOCAL | IA_MODE_CODE | IA_MODE_NO_ROM));
}

/* For the PC, whose own pixels start in the low bits, the pixels of a byte can
   be put in the opposite order. CARD: both bits together reverse single bits. */
static uint8_t
ia_window_reorder(const ia_host_t *ia, uint8_t val)
{
    const uint16_t mode = ia->regs[IA_REG_MODE / 2];

    if (mode & (IA_MODE_REVERSE4 | IA_MODE_REVERSE2))
        val = (val << 4) | (val >> 4);
    if (mode & IA_MODE_REVERSE2)
        val = ((val & 0x33) << 2) | ((val >> 2) & 0x33);
    if ((mode & IA_MODE_REVERSE4) && (mode & IA_MODE_REVERSE2))
        val = ((val & 0x55) << 1) | ((val >> 1) & 0x55);
    return val;
}

/* CARD: the modes without a memory leave the ROM visible in the whole block. */
static int
ia_window_shows_memory(const ia_host_t *ia, uint32_t offset)
{
    return (ia->regs[IA_REG_MODE / 2] & (IA_MODE_LOCAL | IA_MODE_CODE)) && ia_window_covers(ia, !!(offset & IA_WINDOW_SIZE));
}

/* One byte of a 16-bit access. */
uint8_t
ia_host_window_read(ia_host_t *ia, uint32_t offset)
{
    const uint8_t *p;

    if (!ia_window_shows_memory(ia, offset)) {
        const uint16_t mode = ia->regs[IA_REG_MODE / 2];
        uint32_t       bank = 0; /* the lower half shows the first bank */

        if (offset & IA_WINDOW_SIZE) {
            if (mode & IA_MODE_NO_ROM)
                return 0xff;
            /* CARD: the value after the last bank shows the first one again. */
            bank = ((mode >> IA_MODE_BANK_SHIFT) + 1) & 3;
        }
        return ia->rom[(bank * IA_WINDOW_SIZE) + (offset & (IA_WINDOW_SIZE - 1))];
    }

    p = ia_window_ptr(ia, offset);
    ia_window_crossed(ia, offset, *p);
    return ia_window_reorder(ia, *p);
}

/* CARD: a single byte of instruction RAM is found where it is with mode bit 5,
   whether that is set or not. */
uint8_t
ia_host_window_readb(ia_host_t *ia, uint32_t offset)
{
    const uint16_t mode = ia->regs[IA_REG_MODE / 2];

    if ((mode & IA_MODE_CODE) && !(mode & IA_MODE_HALFWORDS) && ia_window_shows_memory(ia, offset))
        offset ^= 1;
    return ia_host_window_read(ia, offset);
}

/* CARD: a single byte written to instruction RAM lands in both halves of the
   16-bit word. Local memory has byte enables. */
void
ia_host_window_write(ia_host_t *ia, uint32_t offset, uint8_t val)
{
    uint8_t *p;

    if (ia->regs[IA_REG_MODE / 2] & IA_MODE_CODE) {
        ia_host_window_writew(ia, offset & ~1u, val | (val << 8));
        return;
    }
    if (!ia_window_shows_memory(ia, offset))
        return;
    val = ia_window_reorder(ia, val);
    p   = ia_window_ptr(ia, offset);
    *p  = val;
    ia_window_crossed(ia, offset, val);
}

void
ia_host_window_writew(ia_host_t *ia, uint32_t offset, uint16_t val)
{
    if (!(ia->regs[IA_REG_MODE / 2] & IA_MODE_CODE)) {
        ia_host_window_write(ia, offset, val & 0xff);
        ia_host_window_write(ia, offset + 1, val >> 8);
        return;
    }
    if (!ia_window_shows_memory(ia, offset))
        return;
    for (int i = 0; i < 2; i++) {
        const uint8_t b = ia_window_reorder(ia, (val >> (8 * i)) & 0xff);

        *ia_window_ptr(ia, offset + i) = b;
        ia_window_crossed(ia, offset + i, b);
    }
}

int
ia_host_rom_disabled(const ia_host_t *ia)
{
    return (ia->pos[3] & 0x7c) == 0x04;
}

/* Pictures of a VGA mode with 320 or 360 pixels are shown on the monitor as wide
   as the others, by a slower pixel clock. Here each pixel is drawn twice. */
static int
ia_pixels_doubled(const ia_host_t *ia)
{
    return (ia->ds_reg[IA_DS_WIDTH] & 0x7ff) < 400;
}

/* From the mode table in the card program and the values MDS runs with:
   DS 2 and 6      last pixel and last line shown
   DS 8 and 9      byte address of the picture, high and low half
   DS 10           pixels from one line to the next, less one
   DS 13           bit 4 is set in the interlaced modes, where DS 6 counts
                   the lines of one field; bit 3 in modes whose lines are
                   shown twice, where DS 6 counts them twice
   DS 15           bit 13 is set in all modes of the card and clear while the
                   VGA picture is passed through (an inference)
   SPD 4           bits 0-1 are log2 of the bits per pixel */
int
ia_host_display(const ia_host_t *ia, int *width, int *height)
{
    const int on = !!(ia->ds_reg[IA_DS_CONTROL] & IA_DS_CONTROL_OWN);

    *width  = on ? ((ia->ds_reg[IA_DS_WIDTH] & 0x7ff) + 1) : 640;
    *height = on ? ((ia->ds_reg[IA_DS_HEIGHT] & 0x7ff) + 1) : 480;
    if (on && (ia->ds_reg[IA_DS_MODE] & IA_DS_MODE_INTERLACED))
        *height *= 2; /* both fields */
    if (on && ia_pixels_doubled(ia))
        *width *= 2;
    if (on && (ia->ds_reg[IA_DS_MODE] & IA_DS_MODE_DOUBLED))
        *height = (*height + 1) / 2;
    return on;
}

/* Convert line y of the picture to 86Box's 32-bit colors. */
void
ia_host_display_line(const ia_host_t *ia, int y, uint32_t *line, int width)
{
    const int doubled = ia_pixels_doubled(ia);

    for (int x = 0; x < width; x++) {
        const uint8_t *rgb = &ia->palette[picture_pixel(ia, doubled ? (x / 2) : x, y) * 3];

        /* A black-and-white monitor is driven by the green signal. */
        line[x] = ia->monitor_mono ? (rgb[1] * 0x010101) : ((rgb[0] << 16) | (rgb[1] << 8) | rgb[2]);
    }
}
