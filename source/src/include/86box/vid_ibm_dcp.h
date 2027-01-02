/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          IBM PS/2 Image Adapter/A: display processor (DCP).
 *
 *          A 32-bit processor with 16-bit instruction words, described in
 *          A. Gay, "A VLSI display controller and processor", COMPEURO 89
 *          (cited as DCP). It does not give the opcode numbers; see
 *          vid_ibm_dcp.c.
 *
 *          The core knows nothing about 86Box or the rest of the card. It
 *          reaches the outside through the callbacks in dcp_bus_t.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#ifndef VIDEO_IBM_DCP_H
#define VIDEO_IBM_DCP_H

#include <stdint.h>

#define DCP_STACK_SIZE 128 /* DCP: hardware return stack */
#define DCP_IO_SIZE    128 /* DCP: local I/O locations */

/* Local I/O locations handled by the core itself. */
enum {
    DCP_IO_FLAGS = 0x00, /* user flags 0-15, control bits 16-31 */
    DCP_IO_RH    = 0x08, /* high product or remainder */
    DCP_IO_RL    = 0x09, /* low product or quotient */
    DCP_IO_HOST  = 0x0c, /* any write interrupts the host */
    DCP_IO_LOOP  = 0x0d, /* loop counter */
    DCP_IO_SCAN  = 0x0f  /* leading zeros of the last result */
};

#define DCP_FLAG_IE         (1u << 16) /* interrupts enabled */
#define DCP_FLAG_READY      (1u << 17) /* the host has acknowledged the last request */
#define DCP_FLAG_READY_MASK (1u << 18) /* flag 17 interrupts */
#define DCP_FLAG_WATCH      (1u << 19) /* a watched port was used; see ia_host_watch() */
#define DCP_FLAG_WATCH_MASK (1u << 20) /* flag 19 interrupts */
#define DCP_FLAG_ATTN       (1u << 21) /* attention from the host */
#define DCP_FLAG_ATTN_MASK  (1u << 22) /* attention interrupts */
#define DCP_FLAGS           0x007fffff /* CARD: 23 and 24 stay 0; 25-31 are taken to do the same */

typedef enum dcp_stop_t {
    DCP_RUNNING = 0,
    DCP_STOP_DIVIDE, /* divided by 0; waits for the host */
    DCP_STOP_DRAWING /* waits for the drawing unit, which does not answer */
} dcp_stop_t;

typedef struct dcp_bus_t {
    /* Byte address in instruction RAM; words are as the host wrote them. */
    uint16_t (*fetch)(void *priv, uint32_t addr);
    /* Data memory. size is 1, 2 or 4; bit 31 of addr selects the Micro
       Channel (DCP). Values are in the processor's big-endian view. */
    uint32_t (*read)(void *priv, uint32_t addr, int size);
    void (*write)(void *priv, uint32_t addr, uint32_t val, int size);
    /* Local I/O other than the locations the core owns. */
    uint32_t (*io_read)(void *priv, uint8_t reg);
    void (*io_write)(void *priv, uint8_t reg, uint32_t val);
    /* External branch conditions 10-15. */
    int (*condition)(void *priv, int cond);
    /* One step of a line; diagonal is the outcome of the error test. */
    void (*line_step)(void *priv, int diagonal);
    /* A division by 0 was begun. The card may stop the processor. */
    void (*divided_by_zero)(void *priv);
    void *priv;
} dcp_bus_t;

/* The unit that multiplies and divides; see vid_ibm_dcp.c. */
typedef struct dcp_unit_t {
    uint64_t high;              /* RH; while dividing 33 bits */
    uint32_t low;               /* RL */
    uint32_t d;                 /* the divisor, or the factor that is added */
    uint32_t other;             /* the second half of the last dividend */
    uint32_t start;             /* when the operation began */
    uint32_t duration;          /* in cycles */
    int      delay;             /* steps lost at the start */
    int      step;              /* steps done */
    int      multiplies;        /* shifts right; set by the operation that began */
    int      kind;              /* row of the opcode, of the one started last */
    int      old_kind;          /* the same, one step late */
    int      dividend_negative; /* and signed */
    int      negative;          /* sign of "high", one step late */
    uint32_t bits;              /* the last bits of the multiplier or quotient */
} dcp_unit_t;

typedef struct dcp_t {
    uint32_t   r[16];
    uint32_t   flags;
    dcp_unit_t unit; /* multiplies and divides; its result is RH and RL */
    uint32_t   loop;
    int        unit_lt;       /* the signs of its operands differ, or see the source */
    int        unit_overflow; /* the quotient does not fit */
    uint32_t   delay_pc;      /* where a loop with delay (A0) goes on */
    int        delay;         /* after so many instructions */
    uint32_t   pc;            /* byte address */
    uint32_t   stack[DCP_STACK_SIZE];
    uint32_t   sp;
    uint8_t    eq; /* condition state */
    uint8_t    neg;
    uint8_t    lt;
    uint8_t    gt;
    uint8_t    carry;
    uint8_t    overflow;
    uint32_t   result;       /* last result, for DCP_IO_SCAN */
    int        host_busy;    /* see dcp_host_busy() */
    int        ready;        /* instructions since flag 17 was cleared */
    uint32_t   upper;        /* upper half of the last longword loaded */
    uint32_t   shifted;      /* the operand of the last shift */
    int        exchanged;    /* register just exchanged with itself, or -1 */
    uint32_t   clock;        /* cycles executed, free-running */
    uint32_t   last_word;    /* when the last instruction word was begun */
    uint32_t   next_pc;      /* and the address after it */
    uint32_t   memory_done;  /* when the last load or store is finished */
    uint32_t   load_done;    /* the same for the last load */
    uint32_t   access_end;   /* and the last cycle of an access without a refresh */
    int        store_held;   /* a refresh begins where the last store should end */
    int        word_waits;   /* cycles lost if the next word is fetched during a load */
    int        target_waits; /* that a refresh has held up, and after a jump */
    dcp_stop_t stop;
    dcp_bus_t  bus;
} dcp_t;

extern void dcp_reset(dcp_t *dcp);
/* Latch an attention from the host. */
extern void dcp_attention(dcp_t *dcp);
extern void dcp_host_busy(dcp_t *dcp, int busy);
/* Execute for about count cycles and return the number used. */
extern int dcp_run(dcp_t *dcp, int count);
/* When something ends that begins at cycle and needs the memory count times. */
extern uint32_t dcp_memory_done(uint32_t cycle, uint32_t count);

#endif /*VIDEO_IBM_DCP_H*/
