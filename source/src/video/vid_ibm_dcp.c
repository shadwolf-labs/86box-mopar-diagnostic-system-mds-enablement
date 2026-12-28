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
 *          See vid_ibm_ia.c for an overview. This is an ordinary interpreter:
 *          dcp_run() fetches one instruction after another and execute()
 *          sorts them by their upper bits into the op_* functions below.
 *
 *          The processor has 16 registers of 32 bits, a set of condition bits
 *          left by the last operation, a hardware stack that holds only
 *          return addresses, one loop counter, and 128 local I/O locations
 *          through which it reaches the rest of the card. Instructions are one
 *          to three 16-bit words.
 *
 *          Sources:
 *          - DCP: A. Gay, "A VLSI display controller and processor",
 *            COMPEURO 89: registers, addressing modes, instruction lengths,
 *            branch forms, return stack, address spaces.
 *          - The opcode numbers come from analysis of the card program that
 *            IBM's driver IMGAIDOS.SYS loads, and were then measured.
 *          - CARD: results of 1,952 single-instruction runs on a card in
 *            December 2026. Everything below follows them unless marked
 *            "unconfirmed".
 *
 *          The opcode map is a grid. Bits 10-12 pick a row and bits 8-9 a
 *          column:
 *
 *          row   0 logical  1 arithmetic            2 one bit  3 shift
 *           0    and        add                     store      left
 *           1    or         add with carry          test       right
 *           2    xor        reverse subtract        set        rotate left
 *           3    maximum    the same with borrow    clear      rotate right
 *           4    minimum    move                    toggle     rotate left
 *           5    -          subtract                set flag   rotate right
 *           6    -          compare                 clear flag -
 *           7    and not    subtract with borrow    tog. flag  right, signed
 *
 *          The same operation appears with a register operand (40-5F), with
 *          a short count (22-3F, columns 2 and 3), with a constant in
 *          following words (20-3C, where bits 4-7 give the column and the
 *          length), and for arithmetic with a 6-bit constant (00-1F). Shift
 *          left, row 0 column 3, is therefore 43sr, 23nr and 207r.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stdint.h>
#include <string.h>
#include <86box/vid_ibm_dcp.h>

#define FLAG_BIT(n) (1u << (n))

static uint32_t
sext(uint32_t val, int bits)
{
    const uint32_t sign = 1u << (bits - 1);

    return (val ^ sign) - sign;
}

static uint16_t
fetch(dcp_t *dcp)
{
    const uint16_t val = dcp->bus.fetch(dcp->bus.priv, dcp->pc);

    dcp->pc += 2;
    dcp->clock++; /* DCP: one cycle per instruction word */
    return val;
}

/* 32-bit constants in instructions hold the low word first. */
static uint32_t
fetch32(dcp_t *dcp)
{
    const uint32_t lo = fetch(dcp);

    return lo | ((uint32_t) fetch(dcp) << 16);
}

/* Conditions after an operation without carry or overflow. */
static void
set_result(dcp_t *dcp, uint32_t val)
{
    dcp->eq       = (val == 0);
    dcp->neg      = val >> 31;
    dcp->lt       = dcp->neg;
    dcp->gt       = !dcp->neg && !dcp->eq;
    dcp->carry    = 0;
    dcp->overflow = 0;
    dcp->result   = val;
}

/* Conditions after arithmetic; val is the 32-bit result. */
static void
set_arithmetic(dcp_t *dcp, uint32_t val, int carry, int overflow)
{
    set_result(dcp, val);
    dcp->carry    = carry;
    dcp->overflow = overflow;
    dcp->lt       = dcp->neg ^ overflow;
    dcp->gt       = !dcp->lt && !dcp->eq;
}

/* Exchange, multiply and divide always leave the same conditions. */
static void
set_fixed(dcp_t *dcp)
{
    dcp->eq = dcp->gt = dcp->carry = dcp->overflow = 0;
    dcp->neg = dcp->lt = 1;
}

static void
push(dcp_t *dcp, uint32_t val)
{
    if (dcp->sp >= DCP_STACK_SIZE) {
        dcp->stop = DCP_STOP_STACK;
        return;
    }
    dcp->stack[dcp->sp++] = val;
}

static uint32_t
pop(dcp_t *dcp)
{
    if (dcp->sp == 0) {
        dcp->stop = DCP_STOP_STACK;
        return dcp->pc;
    }
    return dcp->stack[--dcp->sp];
}

/* Whether condition cond holds. Bit numbers are those in branch instructions. */
static int
condition(dcp_t *dcp, int cond)
{
    if (cond >= 16) /* DCP: the 16 user flags */
        return !!(dcp->flags & FLAG_BIT(cond - 16));

    switch (cond) {
        case 0:
            return dcp->overflow;
        case 1:
            return dcp->eq;
        case 2: /* the sign of the result */
            return dcp->neg;
        case 3:
            return !dcp->neg && !dcp->eq;
        case 4: /* carry, borrow, or the last bit shifted out */
            return dcp->carry;
        case 5: /* signed comparison, allowing for overflow */
            return dcp->lt;
        case 6:
            return dcp->gt;
        case 7:
            return 1;
        default:
            return dcp->bus.condition(dcp->bus.priv, cond);
    }
}

/* Add and subtract; the 33rd bit of the result is the carry or borrow. */
static uint32_t
add(dcp_t *dcp, uint32_t a, uint32_t b, int carry)
{
    const uint64_t wide = (uint64_t) a + b + carry;
    const uint32_t val  = (uint32_t) wide;

    set_arithmetic(dcp, val, (int) (wide >> 32), (~(a ^ b) & (a ^ val)) >> 31);
    return val;
}

static uint32_t
sub(dcp_t *dcp, uint32_t a, uint32_t b, int borrow)
{
    const uint64_t wide = (uint64_t) a - b - borrow;
    const uint32_t val  = (uint32_t) wide;

    set_arithmetic(dcp, val, (wide >> 32) & 1, ((a ^ b) & (a ^ val)) >> 31);
    return val;
}

static int
leading_zeros(uint32_t val)
{
    int n = 0;

    while ((n < 32) && !(val & 0x80000000)) {
        val <<= 1;
        n++;
    }
    return n;
}

/* Local I/O: a few locations belong to the processor, the rest to the card. */
static uint32_t
io_read(dcp_t *dcp, uint8_t reg)
{
    switch (reg) {
        case DCP_IO_FLAGS:
            return dcp->flags;
        case DCP_IO_RH:
            return dcp->rh;
        case DCP_IO_RL:
            return dcp->rl;
        case DCP_IO_LOOP:
            return dcp->loop;
        case DCP_IO_SCAN:
            return leading_zeros(dcp->result);
        default:
            return dcp->bus.io_read(dcp->bus.priv, reg);
    }
}

static void
io_write(dcp_t *dcp, uint8_t reg, uint32_t val)
{
    switch (reg) {
        case DCP_IO_FLAGS:
            dcp->flags = val;
            break;
        case DCP_IO_RH:
            dcp->rh = val;
            break;
        case DCP_IO_RL:
            dcp->rl = val;
            break;
        case DCP_IO_LOOP: /* 16 bits: the program reads back FFFFh for -1 */
            dcp->loop = val & 0xffff;
            break;
        default:
            dcp->bus.io_write(dcp->bus.priv, reg, val);
            break;
    }
}

/* After the three operations with carry or borrow "zero" also needs the zero
   condition from before, so that it holds for a whole multiword value. */
static uint32_t
chain(dcp_t *dcp, int eq, uint32_t val)
{
    dcp->eq = dcp->eq && eq;
    dcp->gt = !dcp->lt && !dcp->eq;
    return val;
}

/* Column 0: logical operations. */
static void
op_logical(dcp_t *dcp, int row, int r, uint32_t val)
{
    const uint32_t old = dcp->r[r];

    switch (row) {
        case 0:
            dcp->r[r] = old & val;
            break;
        case 1:
            dcp->r[r] = old | val;
            break;
        case 2:
            dcp->r[r] = old ^ val;
            break;
        case 3: /* signed maximum and minimum: carry and overflow come from */
        case 4: /* the comparison, the other conditions from the result */
            (void) sub(dcp, old, val, 0);
            if (((int32_t) val > (int32_t) old) == (row == 3))
                dcp->r[r] = val;
            set_arithmetic(dcp, dcp->r[r], dcp->carry, dcp->overflow);
            return;
        case 7:
            dcp->r[r] = old & ~val;
            break;
        default: /* no effect */
            return;
    }
    set_result(dcp, dcp->r[r]);
}

/* Column 1: arithmetic. */
static void
op_arithmetic(dcp_t *dcp, int row, int r, uint32_t val)
{
    const uint32_t old = dcp->r[r];
    const int      eq  = dcp->eq;

    switch (row) {
        case 0:
            dcp->r[r] = add(dcp, old, val, 0);
            break;
        case 1:
            dcp->r[r] = chain(dcp, eq, add(dcp, old, val, dcp->carry));
            break;
        case 2:
            dcp->r[r] = sub(dcp, val, old, 0);
            break;
        case 3:
            dcp->r[r] = chain(dcp, eq, sub(dcp, val, old, dcp->carry));
            break;
        case 4:
            dcp->r[r] = val;
            set_result(dcp, val);
            break;
        case 5:
            dcp->r[r] = sub(dcp, old, val, 0);
            break;
        case 6:
            (void) sub(dcp, old, val, 0);
            break;
        default:
            dcp->r[r] = chain(dcp, eq, sub(dcp, old, val, dcp->carry));
            break;
    }
}

/* Column 2: operations on one bit of a register, or of the flags in rows 5-7.
   "Zero" then means that the bit was 0 before. */
static void
op_bit(dcp_t *dcp, int row, int r, uint32_t n)
{
    const uint32_t bit = FLAG_BIT(n & 31);
    uint32_t      *p   = (row >= 5) ? &dcp->flags : &dcp->r[r];
    const uint32_t old = *p;

    switch (row) {
        case 0:
            /* Sets the bit if the last result was negative and leaves it alone
               otherwise. CARD: the sign counts, not condition 5. */
            if (dcp->neg)
                *p |= bit;
            break;
        case 1:
            set_result(dcp, old & bit);
            return;
        case 2:
        case 5:
            *p |= bit;
            break;
        case 3:
        case 6:
            *p &= ~bit;
            break;
        default:
            *p ^= bit;
            break;
    }
    set_result(dcp, *p);
    dcp->eq = !(old & bit);
    dcp->gt = !dcp->neg && !dcp->eq;
}

/* Column 3: shifts. The carry is the last bit shifted out. */
static void
op_shift(dcp_t *dcp, int row, int r, uint32_t n)
{
    const uint32_t old   = dcp->r[r];
    int            carry = 0;

    if (row == 6)
        return; /* no effect */

    n &= 31;
    if (n != 0) {
        const int left = (row == 0) || (row == 2) || (row == 4);

        carry = (old >> (left ? (32 - n) : (n - 1))) & 1;
        switch (row) {
            case 0:
                dcp->r[r] = old << n;
                break;
            case 1:
                dcp->r[r] = old >> n;
                break;
            case 2:
            case 4:
                dcp->r[r] = (old << n) | (old >> (32 - n));
                break;
            case 3:
            case 5:
                dcp->r[r] = (old >> n) | (old << (32 - n));
                break;
            default:
                dcp->r[r] = sext(old >> n, 32 - n);
                break;
        }
    }
    set_result(dcp, dcp->r[r]);
    dcp->carry = carry;
}

/* The divider: hi and lo are the 64-bit dividend, d the divisor; the quotient
   goes to RL and the remainder to RH. It works bit by bit without restoring,
   on 33 bits. That only shows if the quotient does not fit into 32 bits;
   what is left then matches CARD for all values tried. */
static void
divide(dcp_t *dcp, uint32_t hi, uint32_t lo, uint32_t d)
{
    const uint64_t mask = 0x1ffffffffULL;
    const uint64_t sign = 0x100000000ULL;
    uint64_t       rem  = ((uint64_t) hi - d) & mask;

    for (int i = 0; i < 32; i++) {
        const int negative = !!(rem & sign);

        rem = ((rem << 1) | (lo >> 31)) & mask;
        rem = (negative ? (rem + d) : (rem - d)) & mask;
        lo  = (lo << 1) | !(rem & sign);
    }
    if (rem & sign)
        rem += d;
    dcp->rl = lo;
    dcp->rh = (uint32_t) rem;
}

/* The same with signs. The quotient is rounded towards 0 and the remainder has
   the sign of the dividend. */
static void
divide_signed(dcp_t *dcp, uint32_t hi, uint32_t lo, uint32_t d)
{
    const int negative = hi >> 31;
    const int unequal  = negative ^ (d >> 31);
    uint64_t  dividend = ((uint64_t) hi << 32) | lo;

    if (negative)
        dividend = 0 - dividend;
    divide(dcp, (uint32_t) (dividend >> 32), (uint32_t) dividend, (d >> 31) ? (0 - d) : d);
    if (unequal)
        dcp->rl = 0 - dcp->rl;
    if (negative)
        dcp->rh = 0 - dcp->rh;
}

/* 21-3D: multiply and divide by a register. */
static void
op_multiply(dcp_t *dcp, int row, int r, uint32_t val)
{
    const uint32_t a = dcp->r[r];
    uint64_t       p;

    switch (row) {
        case 0:           /* 32 by 32 bits, signed */
        case 1:           /* the same, unsigned */
            if (a == 0) { /* CARD: dividing by 0 returns the dividend */
                dcp->rl = val;
                dcp->rh = 0;
            } else if (row == 0)
                divide_signed(dcp, (uint32_t) ((int32_t) val >> 31), val, a);
            else
                divide(dcp, 0, val, a);
            break;
        case 2: /* 64 by 32 bits, signed: the lower half of the dividend is what */
        case 3: /* RL held before. The same, unsigned. IBM's program uses neither.
                   CARD, except signed if the quotient does not fit: then the
                   card leaves other values than these */
            if (a == 0) {
                dcp->rh = dcp->rl;
                dcp->rl = val;
            } else if (row == 2)
                divide_signed(dcp, val, dcp->rl, a);
            else
                divide(dcp, val, dcp->rl, a);
            break;
        case 4: /* signed */
        case 6:
            p       = (uint64_t) ((int64_t) (int32_t) a * (int32_t) val);
            dcp->rl = (uint32_t) p;
            dcp->rh = (uint32_t) (p >> 32);
            break;
        default: /* 5, 7: unsigned */
            p       = (uint64_t) a * val;
            dcp->rl = (uint32_t) p;
            dcp->rh = (uint32_t) (p >> 32);
            break;
    }
    set_fixed(dcp);
}

static void
op_column(dcp_t *dcp, int column, int row, int r, uint32_t val)
{
    switch (column) {
        case 0:
            op_logical(dcp, row, r, val);
            break;
        case 1:
            op_arithmetic(dcp, row, r, val);
            break;
        case 2:
            op_bit(dcp, row, r, val);
            break;
        default:
            op_shift(dcp, row, r, val);
            break;
    }
}

/* 2n2r, 3n2r: one operand, no constant. */
static void
op_unary(dcp_t *dcp, int row, int r)
{
    const uint32_t val = dcp->r[r];

    switch (row) {
        case 0: /* negate, as "not, then add 1" */
            dcp->r[r] = add(dcp, ~val, 0, 1);
            break;
        case 1:
            dcp->r[r] = ~val;
            set_result(dcp, dcp->r[r]);
            break;
        case 2: /* absolute value; the conditions keep the original sign */
            set_arithmetic(dcp, val, 0, val == 0x80000000);
            if (val >> 31)
                dcp->r[r] = 0 - val;
            break;
        case 3:
            dcp->r[r] = val & 0xff;
            set_result(dcp, dcp->r[r]);
            break;
        case 4:
            dcp->r[r] = sext(val & 0xff, 8);
            set_result(dcp, dcp->r[r]);
            break;
        case 5:
            dcp->r[r] = val & 0xffff;
            set_result(dcp, dcp->r[r]);
            break;
        case 6:
            dcp->r[r] = sext(val & 0xffff, 16);
            set_result(dcp, dcp->r[r]);
            break;
        default: /* no effect */
            break;
    }
}

/* 20-3F: constant and short-count forms. Returns 0 if not known. */
static int
op_immediate(dcp_t *dcp, uint16_t op)
{
    const int row    = (op >> 10) & 7;
    const int column = (op >> 8) & 3;
    const int n      = (op >> 4) & 15;
    const int r      = op & 15;
    uint32_t  val;

    if (column == 1) {
        op_multiply(dcp, row, r, dcp->r[n]);
        return 1;
    }
    if (column != 0) {
        op_column(dcp, column, row, r, n);
        return 1;
    }

    switch (n) {
        case 0: /* 16-bit constants are signed, except for and, or, xor */
            op_column(dcp, 1, row, r, sext(fetch(dcp), 16));
            break;
        case 1:
            val = fetch(dcp);
            if (row >= 3)
                val = sext(val, 16);
            if (row < 5)
                op_column(dcp, 0, row, r, val);
            break;
        case 2:
            op_unary(dcp, row, r);
            break;
        case 3:
            op_column(dcp, 1, row, r, fetch32(dcp));
            break;
        case 4:
            val = fetch32(dcp);
            if (row < 5)
                op_column(dcp, 0, row, r, val);
            break;
        case 6:
            op_column(dcp, 2, row, r, fetch(dcp) >> 4);
            break;
        case 7:
            op_column(dcp, 3, row, r, fetch(dcp) >> 4);
            break;
        default:
            return 0;
    }
    return 1;
}

/* 40-5F: register-register. */
static void
op_register(dcp_t *dcp, uint16_t op)
{
    const int      row    = (op >> 10) & 7;
    const int      column = (op >> 8) & 3;
    const int      s      = (op >> 4) & 15;
    const int      r      = op & 15;
    const uint32_t val    = dcp->r[s];

    if ((op >> 8) == 0x54) {
        /* Line step: r holds the error term, s and the register after it the
           two increments. The sign of the last result picks one. */
        const int diagonal = !dcp->neg;

        dcp->r[r] = add(dcp, dcp->r[r], dcp->r[diagonal ? s : (s ^ 1)], 0);
        dcp->bus.line_step(dcp->bus.priv, diagonal);
    } else if ((op >> 8) == 0x58) { /* exchange */
        dcp->r[s] = dcp->r[r];
        dcp->r[r] = val;
        set_fixed(dcp);
    } else if ((column != 2) || (row < 5)) /* no flag operations here */
        op_column(dcp, column, row, r, val);
}

static void
wait_for_store(dcp_t *dcp)
{
    if ((int32_t) (dcp->store_done - dcp->clock) > 0)
        dcp->clock = dcp->store_done;
}

/* Accesses stay within one aligned longword and halfword. A longword at an
   address ending in 2 transfers only one halfword; on a load the other half
   reads as the upper half of the address. Measured on local memory; the
   program relies on the same for halfwords in PC memory. */
static uint32_t
load(dcp_t *dcp, uint32_t addr, int size)
{
    wait_for_store(dcp);
    dcp->clock += (size == 4) ? 2 : 1; /* CARD: 3 cycles, or 2 up to a halfword */

    if (size == 1)
        return dcp->bus.read(dcp->bus.priv, addr, size);
    if ((size == 4) && (addr & 2))
        return (addr & 0xffff0000) | dcp->bus.read(dcp->bus.priv, addr & ~1u, 2);
    return dcp->bus.read(dcp->bus.priv, addr & ~(uint32_t) (size - 1), size);
}

static void
store(dcp_t *dcp, uint32_t addr, uint32_t val, int size)
{
    /* CARD: the processor goes on during a store, but the next access to memory
       has to wait for it. */
    wait_for_store(dcp);
    dcp->store_done = dcp->clock + ((size == 4) ? 3 : 2);

    if (size == 1)
        dcp->bus.write(dcp->bus.priv, addr, val, size);
    else if ((size == 4) && (addr & 2))
        dcp->bus.write(dcp->bus.priv, addr & ~1u, val >> 16, 2);
    else
        dcp->bus.write(dcp->bus.priv, addr & ~(uint32_t) (size - 1), val, size);
}

/* 60-8F: load and store. Bit 8 is store and bits 9-10 the size, except that
   size 3 is a sign-extending load of a byte (bit 8 = 0) or halfword. */
static void
op_memory(dcp_t *dcp, uint16_t op)
{
    static const uint8_t sizes[4] = { 1, 2, 4, 1 };
    const int            form     = (op >> 8) & 7;
    const int            d        = (op >> 4) & 15;
    const int            b        = op & 15;
    /* DRV: a register stored through itself is stored as it was before the
       address was stepped; the memory test in the card's ROM relies on it. */
    const uint32_t data = dcp->r[d];
    int            size = sizes[form >> 1];
    uint32_t       addr;
    uint32_t       val;

    if (form == 7)
        size = 2;

    switch (op >> 11) {
        case 0x0c:
            addr = dcp->r[b];
            break;
        case 0x0d:
            addr = dcp->r[b];
            dcp->r[b] += size;
            break;
        case 0x0e:
            dcp->r[b] -= size;
            addr = dcp->r[b];
            break;
        case 0x0f:
            addr = dcp->r[b] + sext(fetch(dcp), 16);
            break;
        case 0x10:
            addr = dcp->r[b] + fetch32(dcp);
            break;
        default: /* 11h: absolute */
            addr = fetch32(dcp);
            break;
    }

    if ((form < 6) && (form & 1)) {
        val = data;
        store(dcp, addr, val, size);
    } else {
        val = load(dcp, addr, size);
        if (form >= 6)
            val = sext(val, size * 8);
        dcp->r[d] = val;
    }

    /* Zero and sign follow the data. The others come from the address
       calculation and are the same for all addresses tried. */
    set_result(dcp, val);
    dcp->carry = (op >> 11) == 0x0c;
    dcp->lt    = (op >> 11) >= 0x0f;
    dcp->gt    = !dcp->lt;
}

/* A0-AB: 1010 i01c cccc 0ttt, conditional jump, call and return. */
static int
op_sequencer(dcp_t *dcp, uint16_t op)
{
    const int cond  = ((op >> 4) & 15) | ((op >> 4) & 16);
    const int taken = condition(dcp, cond) ^ ((op >> 11) & 1);
    uint32_t  target;

    switch (op & 15) {
        case 0: /* absolute; these constants hold the high word first */
        case 1:
            target = (uint32_t) fetch(dcp) << 16;
            target |= fetch(dcp);
            break;
        case 4:
            target = sext(fetch(dcp), 16) << 1;
            target += dcp->pc;
            break;
        case 2:
        case 5:
            if (taken) {
                dcp->pc = pop(dcp);
                if ((op & 15) == 5) /* return from interrupt */
                    dcp->flags |= DCP_FLAG_IE;
            }
            return 1;
        default:
            return 0;
    }

    if (taken) {
        if ((op & 15) != 0)
            push(dcp, dcp->pc);
        dcp->pc = target;
    }
    return 1;
}

/* One instruction whose first word has been fetched. Returns 0 if the opcode
   is not known. */
static int
execute(dcp_t *dcp, uint16_t op)
{
    const int r = op & 15;
    uint32_t  q;

    switch (op >> 12) {
        case 0x0:
        case 0x1:
            /* A signed 6-bit constant; the row is in bits 10-12. */
            op_arithmetic(dcp, op >> 10, r, sext((op >> 4) & 63, 6));
            return 1;
        case 0x2:
        case 0x3:
            return op_immediate(dcp, op);
        case 0x4:
        case 0x5:
            op_register(dcp, op);
            return 1;
        case 0x6:
        case 0x7:
        case 0x8:
            op_memory(dcp, op);
            return 1;
        case 0x9:
            if (op & 0x0800)
                io_write(dcp, (op >> 4) & 127, dcp->r[r]);
            else
                dcp->r[r] = io_read(dcp, (op >> 4) & 127);
            if (!(op & 0x0800)) {
                set_result(dcp, dcp->r[r]);
                dcp->clock++; /* CARD: reading takes 2 cycles, writing 1 */
            }
            return 1;
        case 0xa:
            if ((op & 0xf600) == 0xa200)
                return op_sequencer(dcp, op);
            if ((op & 0xf400) == 0xa400) {
                /* A6: call the address in a register. A4: jump to it, as bit 9
                   is what makes the difference (an inference, not measured; only
                   the later drivers use it). */
                if (condition(dcp, (op >> 4) & 31) ^ ((op >> 11) & 1)) {
                    if (op & 0x0200)
                        push(dcp, dcp->pc);
                    dcp->pc = dcp->r[r];
                }
                return 1;
            }
            if ((op >> 8) == 0xa0) {
                /* Loop like BF, but the next instruction is executed first
                   either way. */
                const uint32_t target = dcp->pc + (sext(op & 0xff, 8) << 1);
                const int      again  = (dcp->loop != 0);

                dcp->loop = (dcp->loop - 1) & 0xffff;
                if (!execute(dcp, fetch(dcp)))
                    return 0;
                if (again)
                    dcp->pc = target;
                return 1;
            }
            return 0;
        case 0xb:
            if ((op >> 8) != 0xbf)
                return 0;
            /* Ends when the counter was 0: n - 1 is loaded for n passes. */
            if (dcp->loop != 0) {
                dcp->pc += sext(op & 0xff, 8) << 1;
                dcp->clock++; /* DCP: a taken branch costs one more */
            }
            dcp->loop = (dcp->loop - 1) & 0xffff;
            return 1;
        default: /* 11ic cccc dddddddd */
            q = op & 0xff;
            q = (q == 0) ? sext(fetch(dcp), 16) : sext(q, 8);
            if (condition(dcp, (op >> 8) & 31) ^ ((op >> 13) & 1)) {
                dcp->pc += q << 1;
                dcp->clock++;
            }
            return 1;
    }
}

void
dcp_reset(dcp_t *dcp)
{
    const dcp_bus_t bus = dcp->bus;

    memset(dcp, 0, sizeof(dcp_t));
    dcp->bus   = bus;
    dcp->flags = DCP_FLAG_WATCH_OWN; /* CARD */
    set_result(dcp, 0);
}

void
dcp_attention(dcp_t *dcp)
{
    dcp->flags |= DCP_FLAG_ATTN;
}

int
dcp_run(dcp_t *dcp, int count)
{
    const uint32_t start = dcp->clock;

    while (((int) (dcp->clock - start) < count) && (dcp->stop == DCP_RUNNING)) {
        const uint32_t pc     = dcp->pc;
        const uint32_t wanted = DCP_FLAG_IE | DCP_FLAG_ATTN | DCP_FLAG_ATTN_MASK;

        /* DCP: taken between instructions; the address is pushed,
           interrupts are disabled and there is one vector, at 6. */
        if ((dcp->flags & wanted) == wanted) {
            push(dcp, dcp->pc);
            dcp->flags &= ~DCP_FLAG_IE;
            dcp->pc = 6;
            continue;
        }

        if (!execute(dcp, fetch(dcp))) {
            dcp->pc   = pc;
            dcp->stop = DCP_STOP_UNKNOWN;
            break;
        }
    }
    return (int) (dcp->clock - start);
}
