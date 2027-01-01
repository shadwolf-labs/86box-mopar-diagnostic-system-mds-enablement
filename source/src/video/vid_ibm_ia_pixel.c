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
 *          See vid_ibm_ia.c for an overview. The processor does not write
 *          pixels one by one. It sets up registers (IA_PIX_* in the header)
 *          and then writes to a command location; the hardware draws and
 *          moves its pointers along:
 *
 *          - the DESTINATION pointer says where the next pixel goes and the
 *            SOURCE pointer where copied pixels come from. Both count
 *            pixels, not bytes, so their meaning depends on the pixel size;
 *          - each has a PITCH (pixels per line) and a MODE (pixel size,
 *            direction, whether to write at all);
 *          - each pixel is drawn in the FOREGROUND or BACKGROUND color, as a
 *            pattern or a character shape selects, and combined with what is
 *            already there by a MIX function (replace, exclusive or, ...).
 *
 *          Example: a filled rectangle is, for every line, "set the
 *          destination pointer; write width - 1 to command 75h". A copy is
 *          command 7Dh (fetch a run of pixels) and then 79h (draw them).
 *          ia_pixel_command() lists all commands.
 *
 *          Sources:
 *          - CARD: about 700 drawings made on a card, December 2026, some by
 *            IBM's card program and the rest by test programs. All commands,
 *            mixes, compare functions and pixel sizes were covered.
 *          - DRV: the way IBM's card program uses the registers.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stddef.h>
#include <stdint.h>
#include <86box/vid_ibm_ia_host.h>
#include <86box/vid_ibm_ia_pixel.h>

#define PIXELS_LOG2(mode) (((mode) >> IA_MODE_BPP_SHIFT) & 3)

/* Locate a pixel: its byte, and the position of its lowest bit. CARD: the
   leftmost pixel of a byte is in the high bits. */
static uint8_t *
locate(ia_host_t *ia, uint32_t pixel, uint32_t mode, int *bpp, int *pos)
{
    const int shift = 3 - PIXELS_LOG2(mode);

    *bpp = 8 >> shift;
    *pos = 8 - *bpp - (int) ((pixel & ((1u << shift) - 1)) * *bpp);
    return ia_host_local(ia, (pixel >> shift) ^ 1);
}

/* The pixel under the source pointer. */
static uint32_t
get_source(ia_host_t *ia)
{
    int            bpp;
    int            pos;
    const uint8_t *p = locate(ia, ia->dcp_io[IA_PIX_SRC], ia->dcp_io[IA_PIX_SRC_MODE], &bpp, &pos);

    return (p == NULL) ? 0 : ((*p >> pos) & ((1u << bpp) - 1));
}

/* Mixes 0-15 are the 16 logic functions. Bit 0 of the number is the result
   where source and destination are both 1, bit 1 where only the destination
   is, bit 2 where only the source is, bit 3 where neither is. So 3 keeps the
   destination, 5 replaces it and 6 is exclusive or. */
static uint32_t
mix_logic(uint32_t function, uint32_t s, uint32_t d)
{
    uint32_t val = 0;

    if (function & 1)
        val |= s & d;
    if (function & 2)
        val |= ~s & d;
    if (function & 4)
        val |= s & ~d;
    if (function & 8)
        val |= ~s & ~d;
    return val;
}

/* Mixes 16-31 calculate with the pixel values. max is the largest value of a
   pixel (255 at 8 bits), and planes the bits of the pixel that may change;
   the other bits of s and d are 0. CARD: all of them. */
static uint32_t
mix_arithmetic(uint32_t function, uint32_t s, uint32_t d, uint32_t max, uint32_t planes)
{
    /* A carry passes through bits that are masked off. */
    const int carry = ((s | (~planes & max)) + d) > max;

    switch (function) {
        case 16:
            return (s < d) ? s : d;
        case 17:
            return s - d;
        case 18:
            return d - s;
        case 19:
            return s + d;
        case 20:
            return (s > d) ? s : d;
        case 21: /* halved with its sign */
            return (uint32_t) (((int32_t) s - (int32_t) d) >> 1);
        case 22:
            return (uint32_t) (((int32_t) d - (int32_t) s) >> 1);
        case 23:
        case 31:
            return (s + d) >> 1;
        case 24: /* only whether the sum is too large */
            return carry ? max : 0;
        case 25: /* 25-27: like 17-19, but stop at the smallest or largest value */
            return (s > d) ? (s - d) : 0;
        case 26:
            return (d > s) ? (d - s) : 0;
        case 27:
            return carry ? max : (s + d);
        case 29:
            return (s > d) ? ((s - d) >> 1) : 0;
        case 30:
            return (d > s) ? ((d - s) >> 1) : 0;
        default: /* 28 */
            return 0;
    }
}

/* The same at 1 bit per pixel. s and d are whole bytes of 8 pixels.

   CARD: the card has no arithmetic for single bits. It takes the pixels in the
   low half of the byte as one number of 4 bits, the two above them as one of 2
   bits, and only the two at the top by themselves, where a sum is one too high.
   The functions that halve move each number, and the top two pixels together,
   down by one bit. This gives all 22,528 pixels of 44 random pictures. */
static uint32_t
mix_arithmetic_1bit(uint32_t function, uint32_t s, uint32_t d)
{
    const int sum = (function & 3) == 3;
    uint32_t  low;
    uint32_t  middle;
    uint32_t  high = (s ^ d) >> 6;

    switch (function) {
        case 16: /* nothing is compared or limited */
        case 20:
            return s;
        case 24:
        case 27:
            return 0xff;
        case 28:
            return 0;
        default:
            break;
    }

    if (sum) {
        low    = s + d;
        middle = (s >> 4) + (d >> 4);
        high ^= 3;
    } else if (function & 1) {
        low    = s - d;
        middle = (s >> 4) - (d >> 4);
    } else {
        low    = d - s;
        middle = (d >> 4) - (s >> 4);
    }
    low &= 0x0f;
    middle &= 0x03;
    if ((function & 7) >= 5) {
        low >>= 1;
        middle >>= 1;
        high = (high >> 1) | (sum ? 2 : 0);
    }
    return low | (middle << 4) | (high << 6);
}

/* Color compare: a pixel is only drawn if what is there now compares in the
   selected way with the compare register. CARD: all eight functions. */
static int
compare_allows(uint32_t function, uint32_t d, uint32_t value)
{
    switch (function & 7) {
        case 0:
            return 1;
        case 1:
            return 0;
        case 2:
            return d < value;
        case 3:
            return d >= value;
        case 4:
            return d == value;
        case 5:
            return d != value;
        case 6:
            return d > value;
        default:
            return d <= value;
    }
}

/* Combine one pixel with the destination and store it. Nothing here moves the
   pointers. The color is given as a whole byte of pixels, from which the one
   at the destination's position is taken; so is the plane mask.

   CARD: at 1 bit per pixel the card compares pairs of pixels as if they were one
   of 2 bits, and calculates with whole bytes; then it stores only the bit of the
   pixel. The other pixels count as they were before the command, also if they
   have just been drawn: ia->pair_old holds the byte that the last pixel was in. */
static void
put_pixel(ia_host_t *ia, uint32_t color, uint32_t function)
{
    int      bpp;
    int      pos;
    int      old;
    uint32_t written;
    uint8_t *p;
    uint32_t max;
    uint32_t planes;
    uint32_t s;
    uint32_t d;
    uint32_t val;

    /* CARD: bit 4 also prevents drawing. Its purpose is not known. */
    if ((ia->dcp_io[IA_PIX_DST_MODE] & (IA_MODE_WRITE | IA_MODE_BIT4)) != IA_MODE_WRITE)
        return;

    p = locate(ia, ia->dcp_io[IA_PIX_DST], ia->dcp_io[IA_PIX_DST_MODE], &bpp, &pos);
    if (p == NULL)
        return;

    old     = *p;
    written = (1u << bpp) - 1; /* the bits to store */
    if (bpp == 1) {
        if (p == ia->pair_byte)
            old = ia->pair_old;
        ia->pair_byte = p;
        ia->pair_old  = (uint8_t) old;
        written <<= pos & 1;
        pos &= ~1;
        bpp = 2;
    }

    max    = (1u << bpp) - 1;
    planes = (ia->dcp_io[IA_PIX_PLANES] >> pos) & max;
    s      = (color >> pos) & planes;
    d      = (old >> pos) & planes;
    if (!compare_allows(ia->dcp_io[IA_PIX_COMPARE_FN], d, (ia->dcp_io[IA_PIX_COMPARE] >> pos) & planes))
        return;

    function &= 31;
    if (function < 16)
        val = mix_logic(function, s, d);
    else if (written == max)
        val = mix_arithmetic(function, s, d, max, planes);
    else {
        planes = ia->dcp_io[IA_PIX_PLANES] & 0xff;
        val    = mix_arithmetic_1bit(function, color & planes, old & planes) >> pos;
        planes >>= pos;
    }
    planes &= written;
    *p = (*p & ~(planes << pos)) | ((val & planes) << pos);
}

/* Draw in the foreground or background color. */
static void
draw(ia_host_t *ia, int foreground)
{
    if (foreground)
        put_pixel(ia, ia->dcp_io[IA_PIX_FG_COLOR], ia->dcp_io[IA_PIX_FG_MIX]);
    else
        put_pixel(ia, ia->dcp_io[IA_PIX_BG_COLOR], ia->dcp_io[IA_PIX_BG_MIX]);
}

/* A byte in which every pixel has the value data. */
static uint32_t
repeat(uint32_t data, int bpp)
{
    data &= (1u << bpp) - 1;
    for (int width = bpp; width < 8; width *= 2)
        data |= data << width;
    return data;
}

/* The byte of pixels for one of a run, whose value is data. At 1 bit per pixel
   its neighbors in the byte count too (see put_pixel). They are the pixels
   before and after it in the run: bit i of near is the pixel i - 8 further. */
static uint32_t
repeat_run(const ia_host_t *ia, uint32_t data, uint32_t near)
{
    const uint32_t mode   = ia->dcp_io[IA_PIX_DST_MODE];
    const int      column = ia->dcp_io[IA_PIX_DST] & 7;
    uint32_t       byte   = 0;

    if (PIXELS_LOG2(mode) != 0)
        return repeat(data, 1 << PIXELS_LOG2(mode));
    if ((mode & (IA_MODE_AXIAL | IA_MODE_X_MAJOR)) != (IA_MODE_AXIAL | IA_MODE_X_MAJOR))
        return repeat(data, 1); /* not a horizontal run */
    for (int i = 0; i < 8; i++) {
        const int further = (mode & IA_MODE_X_NEG) ? (column - i) : (i - column);

        byte |= ((near >> (8 + further)) & 1) << (7 - i);
    }
    return byte;
}

/* Draw a given byte of pixels; the mode register still selects the mix. */
static void
draw_data(ia_host_t *ia, uint32_t color)
{
    const int foreground = !!(ia->dcp_io[IA_PIX_DST_MODE] & IA_MODE_FG);

    put_pixel(ia, color, ia->dcp_io[foreground ? IA_PIX_FG_MIX : IA_PIX_BG_MIX]);
}

/* For single pixels and lines the mode register makes the choice. */
static void
draw_selected(ia_host_t *ia)
{
    draw(ia, !!(ia->dcp_io[IA_PIX_DST_MODE] & IA_MODE_FG));
}

/* Move the destination (IA_PIX_DST) or source (IA_PIX_SRC) one pixel. */
static void
step(ia_host_t *ia, int map, uint32_t mode)
{
    const uint32_t pitch = ia->dcp_io[map + (IA_PIX_DST_PITCH - IA_PIX_DST)];
    const uint32_t dx    = (mode & IA_MODE_X_NEG) ? (uint32_t) -1 : 1;
    const uint32_t dy    = (mode & IA_MODE_Y_NEG) ? (0 - pitch) : pitch;

    if (!(mode & IA_MODE_AXIAL) || (mode & IA_MODE_X_MAJOR))
        ia->dcp_io[map] += dx;
    if (!(mode & IA_MODE_AXIAL) || !(mode & IA_MODE_X_MAJOR))
        ia->dcp_io[map] += dy;
}

/* Move after a command for a single pixel. Its low three bits say how: 0 stays,
   1 and 6 move as the mode register says, all others diagonally. Software
   uses 0 to 2 only. CARD. */
static void
step_after(ia_host_t *ia, int map, uint8_t reg)
{
    const uint32_t mode = ia->dcp_io[map + (IA_PIX_DST_MODE - IA_PIX_DST)];

    switch (reg & 7) {
        case 0:
            break;
        case 1:
        case 6:
            step(ia, map, mode);
            break;
        default:
            step(ia, map, mode & ~IA_MODE_AXIAL);
            break;
    }
}

/* One step of a sloping line. The processor keeps the error term of the usual
   line algorithm and says whether this step is straight or diagonal. */
void
ia_pixel_line_step(ia_host_t *ia, int diagonal)
{
    if (!(ia->dcp_io[IA_PIX_DST_MODE] & IA_MODE_LINE))
        return;
    ia->pair_byte = NULL;
    draw_selected(ia);
    step(ia, IA_PIX_DST, (ia->dcp_io[IA_PIX_DST_MODE] & ~IA_MODE_AXIAL) | (diagonal ? 0 : IA_MODE_AXIAL));
}

/* Draw count pixels in the colors that the pattern register selects: 16 bits,
   high bit first, repeated. CARD: the register turns around while it is used, so
   that the next command goes on with the bit after the last one. At 1 bit per
   pixel the bit is itself the pixel. Neither color nor the foreground mix has
   any effect then. */
static void
draw_pattern(ia_host_t *ia, uint32_t count)
{
    const uint32_t mode    = ia->dcp_io[IA_PIX_DST_MODE];
    uint32_t       pattern = ia->dcp_io[IA_PIX_PATTERN] & 0xffff;

    for (uint32_t i = 0; i < count; i++) {
        const uint32_t bit = pattern >> 15;

        if (PIXELS_LOG2(mode) == 0) {
            uint32_t near = 0;

            for (int k = 0; k < 16; k++)
                near |= ((pattern >> ((7 - k) & 15)) & 1) << k;
            put_pixel(ia, repeat_run(ia, bit, near), ia->dcp_io[IA_PIX_BG_MIX]);
        } else
            draw(ia, bit);
        pattern = ((pattern << 1) | bit) & 0xffff;
        step(ia, IA_PIX_DST, mode);
    }
    ia->dcp_io[IA_PIX_PATTERN] = pattern;
}

/* Copies go through a buffer of 64 bytes. Fetching fills it with whole
   halfwords, starting over when it is full, so a fetch that is too long
   replaces its own beginning. CARD. */
static void
fetch_run(ia_host_t *ia, uint32_t count)
{
    const uint32_t mode     = ia->dcp_io[IA_PIX_SRC_MODE];
    const uint32_t halfword = 16u >> PIXELS_LOG2(mode); /* in pixels */
    const uint32_t offset   = ia->dcp_io[IA_PIX_SRC] & (halfword - 1);
    uint32_t       end      = 0;
    uint32_t       total;

    ia->run_size  = 32 * halfword;
    ia->run_first = (mode & IA_MODE_X_NEG) ? (halfword - 1 - offset) : offset;
    total         = ((ia->run_first + count + halfword - 1) & ~(halfword - 1)) - ia->run_first;

    for (uint32_t i = 0; i < total; i++) {
        ia->pixel_run[(ia->run_first + i) & (ia->run_size - 1)] = get_source(ia);
        step(ia, IA_PIX_SRC, mode);
        if (i == (count - 1))
            end = ia->dcp_io[IA_PIX_SRC];
    }
    /* The pointer only moves over the pixels that were asked for. */
    ia->dcp_io[IA_PIX_SRC] = end;
}

/* When the drawing unit has finished a command that takes so many cycles, if the
   memory is not used in the first ones. */
static uint32_t
finished(const ia_host_t *ia, uint32_t cycles, uint32_t first)
{
    if (cycles <= first)
        return ia->dcp.clock + cycles;
    return dcp_memory_done(ia->dcp.clock + first, cycles - first);
}

/* When the drawing unit has drawn count pixels. It moves 32 bits of pixels per
   cycle, and a command takes 3 more. If the old pixels are needed, because a pixel
   covers only a part of its byte, or for a mix or a compare, it has to read them
   first. CARD: 99 timed programs, most of them drawing runs of 1 to 256 pixels,
   take as long as on the card, within 1%, nearly all within 0.2%. */
static uint32_t
drawing_finished(const ia_host_t *ia, uint32_t count)
{
    const uint32_t bits   = count << PIXELS_LOG2(ia->dcp_io[IA_PIX_DST_MODE]);
    const uint32_t words  = ((bits / 8) + 1) / 4;
    uint32_t       cycles = ((bits < 8) ? 5 : 3) + words;

    if ((ia->dcp_io[IA_PIX_FG_MIX] != IA_MIX_REPLACE) || (ia->dcp_io[IA_PIX_COMPARE_FN] != 0))
        cycles = 5 + (words ? ((words * 5 - 1) / 2) : 0);
    return finished(ia, cycles, 4);
}

/* A write to local I/O location reg, 60h or above. Returns the cycle from which on
   the drawing unit is free again. */
uint32_t
ia_pixel_command(ia_host_t *ia, uint8_t reg, uint32_t val)
{
    const uint32_t dst_mode = ia->dcp_io[IA_PIX_DST_MODE];
    uint32_t       count    = 1;

    ia->pair_byte = NULL;
    switch (reg) {
        case 0x60: /* one pixel */
        case 0x61:
        case 0x62:
        case 0x63: /* 63-67 are not used by software */
        case 0x64:
        case 0x65:
        case 0x66:
        case 0x67:
            draw_selected(ia);
            step_after(ia, IA_PIX_DST, reg);
            break;
        case 0x68: /* one pixel whose value is written */
        case 0x69:
        case 0x6a:
        case 0x6b: /* not used by software */
            draw_data(ia, repeat(val, 1 << PIXELS_LOG2(dst_mode)));
            ia->dcp_io[IA_PIX_PATTERN] = val; /* CARD */
            step_after(ia, IA_PIX_DST, reg);
            break;
        case 0x74: /* expand up to 16 bits of a character, high bit first.
                      CARD: they replace the pattern, and the counter goes down
                      by one for each */
            count                      = (ia->dcp_io[IA_PIX_COUNT] < 16) ? (ia->dcp_io[IA_PIX_COUNT] + 1) : 16;
            ia->dcp_io[IA_PIX_PATTERN] = val;
            draw_pattern(ia, count);
            ia->dcp_io[IA_PIX_COUNT] -= (count > ia->dcp_io[IA_PIX_COUNT]) ? ia->dcp_io[IA_PIX_COUNT] : count;
            break;
        case 0x75: /* val + 1 pixels through the pattern */
            count = (val & 0xffff) + 1;
            draw_pattern(ia, count);
            ia->dcp_io[IA_PIX_COUNT] = 0;
            break;
        case 0x76: /* A short sloping line whose steps are known beforehand. The
                      counter holds the number of pixels less one, and each bit
                      of val, high bit first, the step after a pixel: 0 is
                      diagonal, 1 straight. CARD for the diagonal steps; DRV
                      for the straight ones, from the table the program uses */
            count = 0;
            for (;;) {
                draw_selected(ia);
                step_after(ia, IA_PIX_DST, ((val >> (15 - (count & 15))) & 1) ? 1 : 2);
                count++;
                if (ia->dcp_io[IA_PIX_COUNT] == 0)
                    break;
                ia->dcp_io[IA_PIX_COUNT]--;
            }
            break;
        case 0x77: /* copy part of a line of the VGA picture */
            ia_host_capture_line(ia, val + 1);
            break;
        case 0x78: /* step in the direction given */
            step(ia, IA_PIX_DST, val);
            break;
        case 0x79: /* draw the val + 1 pixels fetched by 7D */
            count = (val & 0xffff) + 1;
            for (uint32_t i = 0; i < count; i++) {
                const uint32_t at   = ia->run_first + i;
                const uint32_t mask = ia->run_size - 1;
                uint32_t       near = 0;
                uint32_t       data;

                for (uint32_t k = 0; k < 16; k++)
                    near |= (uint32_t) (ia->pixel_run[(at + k - 8) & mask] & 1) << k;
                data = repeat_run(ia, ia->pixel_run[at & mask], near);

                /* CARD: 1-bit pixels become all ones, whatever they were, if
                   they are copied to larger ones. */
                if ((PIXELS_LOG2(ia->dcp_io[IA_PIX_SRC_MODE]) == 0) && (PIXELS_LOG2(dst_mode) != 0))
                    data = 0xff;
                draw_data(ia, data);
                step(ia, IA_PIX_DST, dst_mode);
            }
            ia->dcp_io[IA_PIX_COUNT] = 0; /* CARD */
            break;
        case 0x7c: /* step the source in the direction given */
            step(ia, IA_PIX_SRC, val);
            break;
        case 0x7d: /* fetch val + 1 source pixels */
            count = (val & 0xffff) + 1;
            fetch_run(ia, count);
            return finished(ia, 4 + ((((count << PIXELS_LOG2(ia->dcp_io[IA_PIX_SRC_MODE])) / 8) + 1) / 4), 5); /* CARD */
        default:                                                                                               /* CARD: 70-73, 7A, 7B, 7E and 7F make the processor hang until
                                                                                                                  the PC resets it; no software is known to use them */
            ia->drawing_hung  = 1;
            ia->local_last[0] = 0; /* CARD: what the PC reads after the reset */
            ia->local_last[1] = 0;
            break;
    }
    return drawing_finished(ia, count);
}

/* 6C-6E: read one source pixel, then move. */
uint32_t
ia_pixel_read(ia_host_t *ia, uint8_t reg)
{
    const uint32_t val = get_source(ia);

    ia->dcp.clock += 2; /* CARD: 5 cycles in all */
    step_after(ia, IA_PIX_SRC, reg & 3);
    return val;
}
