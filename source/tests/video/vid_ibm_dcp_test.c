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

static int zero_divisions;

static void
t_divided_by_zero(void *priv)
{
    (void) priv;
    zero_divisions++;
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
    { "add quick -1",      { 0x03f1 },                 1, 5,          0, 4          },
    { "31 minus register", { 0x09f1 },                 1, 5,          0, 26         },
    { "move quick -1",     { 0x13f1 },                 1, 5,          0, 0xffffffff },
    { "add 32-bit",        { 0x2031, 0x7008, 0x0001 }, 3, 0,          0, 0x17008    },
    { "and 32-bit",        { 0x2041, 0xffff, 0x07ff }, 3, 0x88123456, 0, 0x00123456 },
    { "or 32-bit",         { 0x2441, 0x0000, 0x8800 }, 3, 0x00123456, 0, 0x88123456 },
    { "negate",            { 0x2021 },                 1, 5,          0, 0xfffffffb },
    { "not",               { 0x2421 },                 1, 0xffff0000, 0, 0x0000ffff },
    { "absolute",          { 0x2821 },                 1, 0xfffffffb, 0, 5          },
    { "sign extend",       { 0x3821 },                 1, 0x0000ffff, 0, 0xffffffff },
    { "set bit",           { 0x2aa1 },                 1, 0,          0, 0x400      },
    { "clear bit",         { 0x2ea1 },                 1, 0xffff,     0, 0xfbff     },
    { "shift left",        { 0x2341 },                 1, 0x0f,       0, 0xf0       },
    { "shift left long",   { 0x2071, 0x0100 },         2, 0xab,       0, 0xab0000   },
    { "shift right",       { 0x2781 },                 1, 0xab00,     0, 0xab       },
    { "add",               { 0x4121 },                 1, 5,          3, 8          },
    { "reverse subtract",  { 0x4921 },                 1, 5,          3, 0xfffffffe },
    { "move",              { 0x5121 },                 1, 5,          3, 3          },
    { "subtract",          { 0x5521 },                 1, 5,          3, 2          },
    { "exchange",          { 0x5821 },                 1, 5,          3, 3          }
};

int
main(void)
{
    dcp_t dcp;
    int   failures = 0;

    memset(&dcp, 0, sizeof(dcp));
    dcp.bus.fetch           = t_fetch;
    dcp.bus.read            = t_read;
    dcp.bus.write           = t_write;
    dcp.bus.io_read         = t_io_read;
    dcp.bus.io_write        = t_io_write;
    dcp.bus.condition       = t_condition;
    dcp.bus.divided_by_zero = t_divided_by_zero;
    dcp.bus.line_step       = t_line_step;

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

    /* Divide r2:r3 by r1, measured on a card; the last two do not fit. */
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
        code[1]  = 0x9084; /* r4 = remainder */
        code[2]  = 0x9095; /* r5 = quotient */
        dcp.r[1] = cases[i][1];
        dcp.r[2] = cases[i][2];
        dcp.r[3] = cases[i][3];
        while (dcp.pc < 6)
            (void) dcp_run(&dcp, 1);
        if ((dcp.r[5] != cases[i][4]) || (dcp.r[4] != cases[i][5])) {
            printf("divide %d: %08x rest %08x\n", i, dcp.r[5], dcp.r[4]);
            failures++;
        }
    }

    /* CARD: an operation that is started while another is running changes how the
       first goes on. r1 and r2:r3 are 12345h and 123489ABCDEFh, r4 and r6:r7 are
       07654321h and 01020304A5A5C3C3h. First and second operation, instructions
       between them, high and low half of the result. */
    for (int i = 0; i < 12; i++) {
        static const uint32_t cases[12][5] = {
            { 0x3521, 0x3564, 0,  0x00000000, 0x14b60404 }, /* of the same kind: ignored */
            { 0x3121, 0x3564, 0,  0x00000004, 0x14ace9dc },
            { 0x3521, 0x3164, 1,  0x00001230, 0x14da6ca4 },
            { 0x3521, 0x2d64, 0,  0x0000122f, 0xeb531624 },
            { 0x3521, 0x2964, 0,  0x00001233, 0xc2e5ea7c },
            { 0x3121, 0x2964, 5,  0x00001fff, 0xcbe4c404 },
            { 0x2d21, 0x2d64, 12, 0x0000147f, 0x100032b0 }, /* ignored */
            { 0x2d21, 0x3564, 0,  0x89aaaaaa, 0x1fffedcb },
            { 0x2d21, 0x3564, 11, 0x00c730aa, 0x100032ff },
            { 0x2d21, 0x3164, 0,  0x15432def, 0x10003fff },
            { 0x2121, 0x2d64, 17, 0xc78b2784, 0x8176eb80 }, /* in the last cycle */
            { 0x2d21, 0x2d64, 17, 0x05a27abe, 0x22e32d65 }  /* after the end */
        };
        int n = 0;

        dcp_reset(&dcp);
        code[n++] = cases[i][0];
        for (uint32_t k = 0; k < cases[i][2]; k++)
            code[n++] = 0xe7ff;
        code[n++] = cases[i][1];
        code[n++] = 0x9088; /* r8 = high half */
        code[n++] = 0x9099; /* r9 = low half */
        dcp.r[1]  = 0x00012345;
        dcp.r[2]  = 0x00001234;
        dcp.r[3]  = 0x89abcdef;
        dcp.r[4]  = 0x07654321;
        dcp.r[6]  = 0x01020304;
        dcp.r[7]  = 0xa5a5c3c3;
        while (dcp.pc < (uint32_t) (2 * n))
            (void) dcp_run(&dcp, 1);
        if ((dcp.r[8] != cases[i][3]) || (dcp.r[9] != cases[i][4])) {
            printf("overlap %d: %08x %08x\n", i, dcp.r[8], dcp.r[9]);
            failures++;
        }
    }

    /* CARD: no instruction can be fetched for 3 of every 131 cycles. 13100 cycles
       have room for 12800 that do nothing. */
    dcp_reset(&dcp);
    for (int i = 0; i < 64; i++)
        code[i] = 0xe7ff;
    while (dcp.pc < (2 * 12800))
        (void) dcp_run(&dcp, 1);
    if ((dcp.clock < 13097) || (dcp.clock > 13103)) {
        printf("refresh: %u cycles\n", dcp.clock);
        failures++;
    }

    /* CARD: the conditions when a quotient is read at once. r2 is 20805h, r1 and
       r3 as listed; then conditions 0, 5 and 6. */
    for (int i = 0; i < 4; i++) {
        static const uint32_t cases[4][5] = {
            { 0x0000ffff, 0x771a4c61, 1, 1, 0 },
            { 0xffff4c1f, 0x6d7c2a78, 1, 0, 1 },
            { 0x29a57c35, 0xffff1e23, 0, 0, 1 },
            { 0x80000000, 0xffff8000, 0, 1, 0 }
        };

        dcp_reset(&dcp);
        code[0]  = 0x2921;
        code[1]  = 0x9081;
        dcp.r[1] = cases[i][0];
        dcp.r[2] = 0x20805;
        dcp.r[3] = cases[i][1];
        while (dcp.pc < 4)
            (void) dcp_run(&dcp, 1);
        if (((uint32_t) dcp.overflow != cases[i][2]) || ((uint32_t) dcp.lt != cases[i][3]) || ((uint32_t) dcp.gt != cases[i][4])) {
            printf("conditions after a division %d: %d %d %d\n", i, dcp.overflow, dcp.lt, dcp.gt);
            failures++;
        }
    }

    /* CARD: 1011 iccc loops only while a condition does not hold. */
    for (int inverted = 0; inverted < 2; inverted++)
        for (int eq = 0; eq < 2; eq++) {
            const int again = (eq == inverted);

            dcp_reset(&dcp);
            dcp.loop = 3;
            dcp.eq   = eq;
            code[0]  = (inverted ? 0xb900 : 0xb100) | 0x10;
            (void) dcp_run(&dcp, 1);
            if ((dcp.pc != (again ? 0x22 : 2)) || (dcp.loop != (again ? 2 : 3))) {
                printf("conditional loop %d %d: pc %x loop %x\n", inverted, eq, dcp.pc, dcp.loop);
                failures++;
            }
        }

    /* CARD: what the instruction after "exchange r1, r1" finds in r1. */
    static const struct {
        uint16_t op;
        uint32_t r1;
        uint32_t r2;
    } exchanged[] = {
        { 0x4112, 0x00001234, 0x41124123 }, /* r2 += r1: its own word twice */
        { 0x4121, 0x00000011, 0x00000011 }, /* r1 += r2: 0 */
        { 0x5112, 0x00001234, 0x51125112 }, /* r2 = r1 */
        { 0x5812, 0x00000011, 0x58125812 }, /* exchange with r2: both */
        { 0x5800, 0x00001234, 0x00000011 }  /* not named: not changed */
    };

    for (size_t i = 0; i < sizeof(exchanged) / sizeof(exchanged[0]); i++) {
        dcp_reset(&dcp);
        code[0]  = 0x5811;
        code[1]  = exchanged[i].op;
        code[2]  = 0x5113; /* r3 = r1: one instruction later the value is there */
        dcp.r[1] = 0x1234;
        dcp.r[2] = 0x11;
        while (dcp.pc < 6)
            (void) dcp_run(&dcp, 1);
        if ((dcp.r[1] != exchanged[i].r1) || (dcp.r[2] != exchanged[i].r2) || (dcp.r[3] != exchanged[i].r1)) {
            printf("after an exchange with itself, %04x: %08x %08x %08x\n", exchanged[i].op, dcp.r[1], dcp.r[2], dcp.r[3]);
            failures++;
        }
    }

    /* CARD: a call and its return take 1 + 2 words and 1 cycle, and a cycle more
       each, as a taken branch does. */
    dcp_reset(&dcp);
    code[0]   = 0xa274; /* call the word after next */
    code[1]   = 0x0001;
    code[2]   = 0xe7ff;
    code[3]   = 0xa272; /* return */
    dcp.clock = 20;
    (void) dcp_run(&dcp, 1);
    if ((dcp.pc != 6) || (dcp.clock != 23)) {
        printf("call: pc %x clock %u\n", dcp.pc, dcp.clock);
        failures++;
    }
    (void) dcp_run(&dcp, 1);
    if ((dcp.pc != 4) || (dcp.clock != 25)) {
        printf("return: pc %x clock %u\n", dcp.pc, dcp.clock);
        failures++;
    }

    /* CARD: a load that starts one cycle after a refresh begins leaves the carry and
       sign of the address sum, and does not make the processor wait. */
    for (uint32_t begun = 20; begun < (20 + 131); begun++) {
        const int early = ((begun + 2) % 131) == 1;

        dcp_reset(&dcp);
        code[0]   = 0x7ab1; /* r11 = halfword at r1 - 2 */
        code[1]   = 0xfffe;
        dcp.r[1]  = 0x102;
        dcp.clock = begun;
        (void) dcp_run(&dcp, 1);
        if ((dcp.carry != early) || (dcp.lt == early) || (dcp.gt != early)) {
            printf("load %u cycles after a refresh: %d %d %d\n", begun % 131, dcp.carry, dcp.lt, dcp.gt);
            failures++;
        }

        dcp_reset(&dcp); /* not with offsets below -2 */
        code[1]   = 0xfffd;
        dcp.r[1]  = 0x103;
        dcp.clock = begun;
        (void) dcp_run(&dcp, 1);
        if (dcp.carry || !dcp.lt || dcp.gt) {
            printf("load at -3, %u cycles after a refresh: %d %d %d\n", begun % 131, dcp.carry, dcp.lt, dcp.gt);
            failures++;
        }
    }

    /* CARD: what a load or store costs when a refresh holds it up. Cycles are counted
       from the start of the first instruction, "before" cycles before the refresh,
       to the one after the last. All were measured. */
    static const struct {
        uint16_t    words[9];
        int         count;
        uint32_t    before;
        uint32_t    cycles;
        const char *what;
    } held[] = {
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0x64ba, 0xc701, 0xe7ff, 0xe7ff, 0xe7ff },         8, 4, 10, "load 32, jump"        },
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0x62ba, 0xc701, 0xe7ff, 0xe7ff, 0xe7ff, 0xe7ff }, 9, 4, 10, "load 16, jump"        },
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0x64ba, 0xe7ff, 0x64ba, 0xe7ff },                 7, 7, 12, "load, load"           },
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0x63ba, 0xe7ff, 0x64ba, 0xe7ff, 0xe7ff },         8, 6, 11, "store, load"          },
        { { 0xe7ff, 0x914b, 0xe7ff, 0x64ba, 0xe7ff, 0xe7ff, 0xe7ff },                 7, 4, 11, "read a port, load"    },
        { { 0xe7ff, 0xe7ff, 0x7bba, 0x0004, 0x7cba, 0x0004, 0xc701, 0xe7ff, 0xe7ff }, 9, 6, 12, "store, load, jump"    },
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0x65ba, 0xe7ff, 0x61bd, 0xe7ff, 0xe7ff, 0xe7ff }, 9, 6, 11, "store 32, store"      },
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0x65ba, 0xc701, 0xe7ff, 0x64ba, 0xe7ff },         8, 6, 12, "store 32, jump, load" },
        { { 0xe7ff, 0xe7ff, 0xe7ff, 0xe7ff, 0x74ba, 0xe7ff, 0xe7ff, 0xe7ff, 0xe7ff }, 9, 4, 12, "load, stepping down"  }
    };

    for (size_t i = 0; i < sizeof(held) / sizeof(held[0]); i++) {
        dcp_reset(&dcp);
        code[0] = 0xe7ff;
        for (int j = 0; j < held[i].count; j++)
            code[j + 1] = held[i].words[j];
        code[held[i].count + 1] = 0xe7ff;
        dcp.r[10]               = 0x20;
        dcp.r[13]               = 0x40;
        dcp.clock               = 131 - held[i].before - 1;
        while (dcp.pc < (uint32_t) (2 * held[i].count + 4))
            (void) dcp_run(&dcp, 1);
        dcp.clock -= 131 - held[i].before + 2;
        if (dcp.clock != held[i].cycles) {
            printf("%s: %u cycles instead of %u\n", held[i].what, dcp.clock, held[i].cycles);
            failures++;
        }
    }

    /* CARD: the conditions that come from the address of a load. */
    static const struct {
        uint16_t op;
        uint32_t base;
        int      carry;
        int      lt;
    } address[] = {
        { 0x64b1, 0x00000020, 1, 0 },
        { 0x64b1, 0x80000020, 1, 1 },
        { 0x7cb1, 0x00000020, 0, 1 },
        { 0x7cb1, 0x80000020, 1, 0 }
    };

    for (size_t i = 0; i < sizeof(address) / sizeof(address[0]); i++) {
        dcp_reset(&dcp);
        code[0]   = address[i].op;
        code[1]   = 4;
        dcp.r[1]  = address[i].base;
        dcp.clock = 20;
        (void) dcp_run(&dcp, 1);
        if ((dcp.carry != address[i].carry) || (dcp.lt != address[i].lt) || (dcp.gt == address[i].lt)) {
            printf("conditions of %04x at %08x: %d %d %d\n", address[i].op, address[i].base, dcp.carry, dcp.lt, dcp.gt);
            failures++;
        }
    }

    /* CARD: "less" when a product is read after something else was calculated. */
    static const struct {
        uint16_t op;
        int      lt;
    } between[] = {
        { 0xe7ff, 1 }, /* nothing: the signs of the operands differ */
        { 0x2314, 1 }, /* r4 <<= 1, positive */
        { 0x2315, 0 }, /* r5 <<= 1, negative */
        { 0x2304, 0 }  /* a shift by 0 */
    };

    for (size_t i = 0; i < sizeof(between) / sizeof(between[0]); i++) {
        dcp_reset(&dcp);
        code[0]   = 0x3521; /* r1 = -2 times r2 = 3 */
        code[1]   = between[i].op;
        code[2]   = 0x9096; /* r6 = the product */
        dcp.r[1]  = (uint32_t) -2;
        dcp.r[2]  = 3;
        dcp.r[4]  = 1;
        dcp.r[5]  = 0xc0000000;
        dcp.clock = 20;
        (void) dcp_run(&dcp, 3);
        if (dcp.lt != between[i].lt) {
            printf("a product read after %04x: %d\n", between[i].op, dcp.lt);
            failures++;
        }
    }

    /* A loop with delay as the instruction that is delayed; every opcode must
       leave the interpreter in order, whatever it does to the program. */
    for (uint32_t op = 0; op < 0x10000; op++) {
        dcp_reset(&dcp);
        dcp.loop = 5;
        for (int i = 0; i < 8; i++)
            code[i] = op;
        (void) dcp_run(&dcp, 8);
    }

    printf("%s\n", failures ? "FAIL" : "PASS");
    return failures != 0;
}
