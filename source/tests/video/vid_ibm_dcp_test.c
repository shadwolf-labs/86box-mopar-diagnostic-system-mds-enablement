/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          Known-answer tests for the Image Adapter/A display processor.
 *          Each row runs one instruction on r1 (and r2) and checks r1.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <86box/vid_ibm_dcp.h>

static uint16_t code[64];
static uint8_t  ram[256];

static uint16_t
t_fetch(void *priv, uint32_t addr)
{
    (void) priv;
    return code[(addr >> 1) & 63];
}

static uint32_t
t_read(void *priv, uint32_t addr, int size)
{
    uint32_t val = 0;

    (void) priv;
    while (size-- > 0)
        val = (val << 8) | ram[addr++ & 255];
    return val;
}

static void
t_write(void *priv, uint32_t addr, uint32_t val, int size)
{
    (void) priv;
    while (size-- > 0)
        ram[addr++ & 255] = val >> (8 * size);
}

static uint32_t
t_io_read(void *priv, uint8_t reg)
{
    (void) priv;
    (void) reg;
    return 0;
}

static void
t_io_write(void *priv, uint8_t reg, uint32_t val)
{
    (void) priv;
    (void) reg;
    (void) val;
}

static int
t_condition(void *priv, int cond)
{
    (void) priv;
    (void) cond;
    return 0;
}

static void
t_line_step(void *priv, int diagonal)
{
    (void) priv;
    (void) diagonal;
}

static const struct {
    const char *name;
    uint16_t    op[3];
    int         words;
    uint32_t    r1;
    uint32_t    r2;
    uint32_t    want;
} rows[] = {
    { "add quick -1",     { 0x03f1 },                 1, 5,          0, 4          },
    { "31 minus register", { 0x09f1 },                 1, 5,          0, 26         },
    { "move quick -1",    { 0x13f1 },                 1, 5,          0, 0xffffffff },
    { "add 32-bit",       { 0x2031, 0x7008, 0x0001 }, 3, 0,          0, 0x17008    },
    { "and 32-bit",       { 0x2041, 0xffff, 0x07ff }, 3, 0x88123456, 0, 0x00123456 },
    { "or 32-bit",        { 0x2441, 0x0000, 0x8800 }, 3, 0x00123456, 0, 0x88123456 },
    { "negate",           { 0x2021 },                 1, 5,          0, 0xfffffffb },
    { "not",              { 0x2421 },                 1, 0xffff0000, 0, 0x0000ffff },
    { "absolute",         { 0x2821 },                 1, 0xfffffffb, 0, 5          },
    { "sign extend",      { 0x3821 },                 1, 0x0000ffff, 0, 0xffffffff },
    { "set bit",          { 0x2aa1 },                 1, 0,          0, 0x400      },
    { "clear bit",        { 0x2ea1 },                 1, 0xffff,     0, 0xfbff     },
    { "shift left",       { 0x2341 },                 1, 0x0f,       0, 0xf0       },
    { "shift left long",  { 0x2071, 0x0100 },         2, 0xab,       0, 0xab0000   },
    { "shift right",      { 0x2781 },                 1, 0xab00,     0, 0xab       },
    { "add",              { 0x4121 },                 1, 5,          3, 8          },
    { "reverse subtract", { 0x4921 },                 1, 5,          3, 0xfffffffe },
    { "move",             { 0x5121 },                 1, 5,          3, 3          },
    { "subtract",         { 0x5521 },                 1, 5,          3, 2          },
    { "exchange",         { 0x5821 },                 1, 5,          3, 3          }
};

int
main(void)
{
    dcp_t dcp;
    int   failures = 0;

    memset(&dcp, 0, sizeof(dcp));
    dcp.bus.fetch     = t_fetch;
    dcp.bus.read      = t_read;
    dcp.bus.write     = t_write;
    dcp.bus.io_read   = t_io_read;
    dcp.bus.io_write  = t_io_write;
    dcp.bus.condition = t_condition;
    dcp.bus.line_step = t_line_step;

    for (size_t i = 0; i < sizeof(rows) / sizeof(rows[0]); i++) {
        dcp_reset(&dcp);
        memcpy(code, rows[i].op, sizeof(rows[i].op));
        dcp.r[1] = rows[i].r1;
        dcp.r[2] = rows[i].r2;
        (void) dcp_run(&dcp, 1);
        if ((dcp.r[1] != rows[i].want) || (dcp.pc != (uint32_t) rows[i].words * 2) || dcp.stop) {
            printf("%s: got %08x, want %08x (pc %x)\n", rows[i].name, dcp.r[1], rows[i].want, dcp.pc);
            failures++;
        }
    }

    /* Loop with execute: the following instruction runs count + 1 times. */
    dcp_reset(&dcp);
    code[0]  = 0xa0ff;
    code[1]  = 0x0011;
    code[2]  = 0xc7ff;
    dcp.loop = 3;
    (void) dcp_run(&dcp, 40);
    if (dcp.r[1] != 4) {
        printf("loop with execute: %u passes\n", dcp.r[1]);
        failures++;
    }

    /* A register stored through itself: the value before the step. The memory
       test in the card's ROM relies on it. */
    dcp_reset(&dcp);
    code[0]  = 0x6d11;
    dcp.r[1] = 0x40;
    (void) dcp_run(&dcp, 1);
    if ((t_read(NULL, 0x40, 4) != 0x40) || (dcp.r[1] != 0x44)) {
        printf("store through itself: %08x\n", t_read(NULL, 0x40, 4));
        failures++;
    }

    /* Divide r2:RL by r1, measured on a card; the last two do not fit. */
    for (int i = 0; i < 5; i++) {
        static const uint32_t cases[5][6] = {
            { 0x2921, 0xffffffff, 0xffffffff, 1, 0xffffffff, 0          },
            { 0x2d21, 0xffffffff, 0xffffffff, 1, 0,          1          },
            { 0x2d21, 100,        7,          2, 0x11eb851e, 0x4a       },
            { 0x2d21, 7,          100,        0, 0xffffffa9, 0x261      },
            { 0x2d21, 1,          0x80000000, 0, 0x80000001, 0x7fffffff }
        };

        dcp_reset(&dcp);
        code[0]  = cases[i][0];
        dcp.r[1] = cases[i][1];
        dcp.r[2] = cases[i][2];
        dcp.rl   = cases[i][3];
        (void) dcp_run(&dcp, 1);
        if ((dcp.rl != cases[i][4]) || (dcp.rh != cases[i][5])) {
            printf("divide %d: %08x rest %08x\n", i, dcp.rl, dcp.rh);
            failures++;
        }
    }

    /* An unknown instruction must stop with pc unchanged. */
    dcp_reset(&dcp);
    code[0] = 0xb000;
    (void) dcp_run(&dcp, 4);
    if ((dcp.stop != DCP_STOP_UNKNOWN) || (dcp.pc != 0)) {
        printf("unknown instruction did not stop\n");
        failures++;
    }

    printf("%s\n", failures ? "FAIL" : "PASS");
    return failures != 0;
}
