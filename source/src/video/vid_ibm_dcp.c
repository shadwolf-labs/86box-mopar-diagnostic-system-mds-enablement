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
 *          - CARD: results of about 5,000 short programs run on a card in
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

/* CARD: every 131 cycles (15.6 microseconds) neither the instruction RAM nor the
   data memory can be used for 3 cycles, surely because they are refreshed then.
   49,152 measurements agree with this rhythm. Where in it a program starts is
   chance. */
#define REFRESH_PERIOD 131
#define REFRESH_CYCLES 3

/* The first cycle from this one on in which memory can be used. */
static uint32_t
after_refresh(uint32_t cycle)
{
    const uint32_t phase = cycle % REFRESH_PERIOD;

    return (phase < REFRESH_CYCLES) ? (cycle + REFRESH_CYCLES - phase) : cycle;
}

/* CARD: a store, or reading a product or quotient, costs one more cycle if a refresh
   begins in just this one. */
static void
refresh_collision(dcp_t *dcp, uint32_t cycle)
{
    if ((cycle % REFRESH_PERIOD) == 0)
        dcp->clock++;
}

/* The end of something that needs the memory in each of so many cycles. */
uint32_t
dcp_memory_done(uint32_t cycle, uint32_t count)
{
    while (count-- > 0)
        cycle = after_refresh(cycle) + 1;
    return cycle;
}

/* DCP: one cycle per instruction word. Each is fetched during the first cycle of
   the word before, or after a jump during the last cycle of the jump. So a refresh
   is hidden if the word before takes long enough.

   CARD: a load that a refresh has held up is made in the first cycle after it. If
   this word is fetched in the same cycle it has to wait; load() works out how long. */
static uint16_t
fetch(dcp_t *dcp)
{
    const uint16_t val    = dcp->bus.fetch(dcp->bus.priv, dcp->pc);
    const int      jumped = (dcp->pc != dcp->next_pc);
    const uint32_t due    = jumped ? (dcp->clock - 1) : dcp->last_word;
    uint32_t       ready  = after_refresh(due) + 1;

    if (ready == dcp->load_done) {
        if (jumped)
            ready += dcp->target_waits;
        else if (due != (ready - 1))
            ready += dcp->word_waits;
    }
    if ((int32_t) (ready - dcp->clock) > 0)
        dcp->clock = ready;
    dcp->last_word = dcp->clock;
    dcp->clock++;
    dcp->pc += 2;
    dcp->next_pc = dcp->pc;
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

    /* CARD: seen when a product is read later, see the instructions at 90h. */
    dcp->unit_lt       = dcp->lt;
    dcp->unit_overflow = 0;
}

/* Exchange, multiply and divide always leave the same conditions. */
static void
set_fixed(dcp_t *dcp)
{
    dcp->eq = dcp->gt = dcp->carry = dcp->overflow = 0;
    dcp->neg = dcp->lt = 1;
}

/* The return stack is a ring. CARD: after 200 calls the last 128 can be returned
   from, and then again the same ones. The program of IBM's later drivers needs
   this: when a command arrives it drops all the calls it is in, without returning
   from them. */
static void
push(dcp_t *dcp, uint32_t val)
{
    dcp->stack[dcp->sp] = val;
    dcp->sp             = (dcp->sp + 1) % DCP_STACK_SIZE;
}

static uint32_t
pop(dcp_t *dcp)
{
    dcp->sp = (dcp->sp + DCP_STACK_SIZE - 1) % DCP_STACK_SIZE;
    return dcp->stack[dcp->sp];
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
        case 8: /* unsigned comparison: lower. CARD: not if the result is 0 */
            return dcp->carry && !dcp->eq;
        case 9: /* higher */
            return !dcp->carry && !dcp->eq;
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

static void unit_finish(dcp_t *dcp);

/* Local I/O: a few locations belong to the processor, the rest to the card. */
static uint32_t
io_read(dcp_t *dcp, uint8_t reg)
{
    uint32_t begun;
    uint32_t val;

    switch (reg) {
        case DCP_IO_FLAGS:
            return dcp->flags;
        case DCP_IO_RH: /* CARD: waits until the result is there */
        case DCP_IO_RL:
            begun = dcp->clock - 1;
            unit_finish(dcp);
            refresh_collision(dcp, begun);
            return (reg == DCP_IO_RH) ? (uint32_t) dcp->unit.high : dcp->unit.low;
        case DCP_IO_LOOP:
            return dcp->loop;
        case DCP_IO_SCAN:
            return leading_zeros(dcp->result);
        default:
            val             = dcp->bus.io_read(dcp->bus.priv, reg);
            dcp->access_end = dcp->clock + 1; /* CARD: counts like a load, see there */
            return val;
    }
}

static void
io_write(dcp_t *dcp, uint8_t reg, uint32_t val)
{
    switch (reg) {
        case DCP_IO_FLAGS:
            dcp->flags = val & DCP_FLAGS;
            break;
        case DCP_IO_RH:
            unit_finish(dcp);
            dcp->unit.high = val;
            break;
        case DCP_IO_RL:
            unit_finish(dcp);
            dcp->unit.low = val;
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
            set_result(dcp, bit); /* CARD: the sign is that of the bit's place */
            dcp->eq = !(old & bit);
            dcp->gt = !dcp->neg && !dcp->eq;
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
    dcp->flags &= DCP_FLAGS;
    set_result(dcp, *p);
    dcp->eq = !(old & bit);
    dcp->gt = !dcp->neg && !dcp->eq;
}

/* Column 3: shifts. The carry is the last bit shifted out. Rows 0, 1 and 7 are
   plain shifts, 4 and 5 rotate. Rows 2 and 3 go on with a value of more than
   one register: they shift in what the shift before them has shifted out. */
static void
op_shift(dcp_t *dcp, int row, int r, uint32_t n)
{
    const uint32_t old    = dcp->r[r];
    const uint32_t before = dcp->shifted; /* the operand of the shift before */
    int            carry  = 0;

    dcp->shifted = old;
    if (row == 6) {
        /* CARD: changes no register. Signed comparison is worked out again
           from the sign and the overflow, which a load leaves otherwise. */
        dcp->lt = dcp->neg ^ dcp->overflow;
        dcp->gt = !dcp->lt && !dcp->eq;
        return;
    }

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
                dcp->r[r] = (old << n) | (before >> (32 - n));
                break;
            case 3:
                dcp->r[r] = (old >> n) | (before << (32 - n));
                break;
            case 4:
                dcp->r[r] = (old << n) | (old >> (32 - n));
                break;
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

    /* CARD: seen when a product is read later. No reason for this is known, but it
       agrees with all 207 series of random instructions that were run. */
    dcp->unit_lt       = (n != 0) && !dcp->neg;
    dcp->unit_overflow = 0;
}

/* THE MULTIPLY AND DIVIDE UNIT

   One unit does both, one bit per step and two steps per cycle, while the
   processor goes on with other instructions. CARD: this model was worked out from
   11,520 measurements of operations that overlap, and explains them.

   Every step shifts "high" and "low", and adds the operand d or subtracts it or
   does neither:

   - To multiply, both shift right. Unsigned, d is added if the bit of the
     multiplier that leaves "low" is 1. Signed, this is Booth's method: d is
     subtracted where a row of ones begins and added after its end.
   - To divide, both shift left. d is subtracted while the remainder is positive
     and added while it is negative. The quotient enters at the right of "low". One
     more step at the end may correct the remainder.

   An operation that is started while another is running does not get its operands
   and does not start anew. But it changes the kind of operation, and so how the
   steps that are left choose between adding and subtracting. That choice follows
   one step late. No program is known to do this on purpose. */
enum {
    UNIT_UNSIGNED = 1,
    UNIT_LONG     = 2, /* divides 64 bits by 32 */
    UNIT_MULTIPLY = 4
};

/* Whether a step subtracts. Bits 0 and 1 of "bits" are the last ones of the
   multiplier or quotient; negative is the sign of the remainder. */
static int
unit_subtracts(const dcp_unit_t *unit, int negative)
{
    const int begins = (unit->bits & 1) && !(unit->bits & 2);

    if (unit->old_kind & UNIT_MULTIPLY)
        return (unit->old_kind & UNIT_UNSIGNED) ? 0 : begins;
    if (unit->old_kind & UNIT_UNSIGNED)
        return !negative;
    return negative == (int) (unit->d >> 31);
}

static void
unit_multiply_step(dcp_unit_t *unit)
{
    const int      bit      = unit->low & 1;
    const int      before   = unit->bits & 1;
    const uint32_t high     = (uint32_t) unit->high;
    const int      negative = (unit->old_kind & UNIT_UNSIGNED) ? 0 : unit->negative;
    uint64_t       sum      = high;
    int            top;

    unit->bits     = (unit->bits << 1) | bit;
    unit->negative = high >> 31;
    if (unit->kind & UNIT_UNSIGNED) {
        if (bit)
            sum += unit_subtracts(unit, negative) ? ((uint64_t) ~unit->d + 1) : unit->d;
        top = (sum >> 32) & 1;
    } else if (bit != before) {
        sum += unit_subtracts(unit, negative) ? ((uint64_t) ~unit->d + 1) : unit->d;
        /* The sign that the sum must have; it is not taken from the sum. */
        top = (unit->d != 0) && ((int) (unit->d >> 31) != bit);
    } else
        top = high >> 31;

    unit->low  = (unit->low >> 1) | ((uint32_t) sum << 31);
    unit->high = ((uint32_t) sum >> 1) | ((uint32_t) top << 31);
}

/* The remainder has 33 bits. Signed division looks only at 32 of them. */
static int
unit_negative(const dcp_unit_t *unit, int kind)
{
    return (unit->high >> ((kind & UNIT_UNSIGNED) ? 32 : 31)) & 1;
}

static void
unit_add_or_subtract(dcp_unit_t *unit, int negative)
{
    uint64_t d = unit->d;

    if (!(unit->kind & UNIT_UNSIGNED) && (d >> 31))
        d |= 0x100000000ULL;
    if (unit_subtracts(unit, negative))
        d = 0 - d;
    unit->high = (unit->high + d) & 0x1ffffffffULL;
}

static void
unit_divide_step(dcp_unit_t *unit)
{
    /* The sign that counts is the one before the shift. */
    const int negative = unit_negative(unit, unit->old_kind);
    int       bit;

    if (unit->step != 0) {
        unit->high = ((unit->high << 1) | (unit->low >> 31)) & 0x1ffffffffULL;
        unit->low <<= 1;
    }
    unit_add_or_subtract(unit, negative);

    bit = !unit_negative(unit, unit->kind);
    if (!(unit->kind & UNIT_UNSIGNED))
        bit ^= unit->d >> 31;
    if (unit->step != 0)
        unit->low |= bit;
    unit->bits = (unit->bits << 1) | bit;
}

/* The last step of a division: the remainder gets the sign of the dividend. */
static void
unit_correct(dcp_unit_t *unit)
{
    const uint32_t size     = (unit->d >> 31) ? (0 - unit->d) : unit->d;
    const int      negative = unit_negative(unit, unit->old_kind);
    uint32_t       rest     = (uint32_t) unit->high;

    if (unit->kind & UNIT_UNSIGNED) {
        if (unit_negative(unit, unit->kind))
            unit_add_or_subtract(unit, 1);
        return;
    }
    if (unit->dividend_negative)
        rest = 0 - rest;
    if ((rest >> 31) ? ((uint32_t) (rest + size) < size) : (rest >= size))
        unit_add_or_subtract(unit, negative);
    unit->low += (unit->dividend_negative && ((uint32_t) unit->high != 0)) ^ (unit->d >> 31);
}

/* Do the steps of the cycles that have passed. The last cycle has none. */
static void
unit_run(dcp_t *dcp)
{
    dcp_unit_t *unit   = &dcp->unit;
    uint32_t    passed = dcp->clock - unit->start;

    if (passed >= unit->duration)
        passed = unit->duration - 1;
    for (const int steps = (int) (2 * passed) - unit->delay; unit->step < steps; unit->step++) {
        if (unit->multiplies)
            unit_multiply_step(unit);
        else if (unit->step < 33)
            unit_divide_step(unit);
        else
            unit_correct(unit);
        unit->old_kind = unit->kind;
    }
}

/* Reading or writing the result waits for the end, but not for the last cycle. */
static void
unit_finish(dcp_t *dcp)
{
    dcp_unit_t    *unit = &dcp->unit;
    const uint32_t last = unit->duration - 1;

    if ((unit->duration != 0) && ((dcp->clock - unit->start) < last))
        dcp->clock = unit->start + last;
    unit_run(dcp);
}

/* 21-3D: multiply and divide by a register. */
static void
op_multiply(dcp_t *dcp, int row, int r, int s)
{
    dcp_unit_t    *unit = &dcp->unit;
    const uint32_t val  = dcp->r[s];
    const uint32_t a    = dcp->r[r];
    const uint32_t left = unit->duration - (dcp->clock - unit->start);
    uint32_t       hi   = dcp->r[s & 14]; /* a 64-bit value: an even register */
    uint32_t       lo   = dcp->r[s | 1];  /* and the one after it */
    uint64_t       size;

    set_fixed(dcp);
    dcp->unit_lt = (a ^ val) >> 31;
    unit_run(dcp);
    if ((dcp->clock - unit->start) < unit->duration) {
        unit->kind = row;
        if ((left != 1) || (row & UNIT_MULTIPLY) || !(row & UNIT_LONG))
            return;
        /* CARD: in the last cycle the two halves of the dividend come one place
           late. The first is left over from the operation before. */
        lo = hi;
        hi = unit->other;
    }

    dcp->unit_overflow = 0;
    unit->other        = dcp->r[s | 1];
    unit->kind         = row;
    unit->old_kind     = row;
    unit->multiplies   = !!(row & UNIT_MULTIPLY);
    unit->start        = dcp->clock;
    unit->step         = 0;
    unit->bits         = 0;
    unit->negative     = 0;
    unit->delay        = 0;
    unit->d            = a;
    unit->high         = 0;
    unit->low          = val;
    if (row & UNIT_MULTIPLY) {
        unit->duration = 17; /* CARD, as the other two */
        return;
    }

    if (row & UNIT_LONG) {
        unit->duration = 18;
        unit->high     = hi;
        unit->low      = lo;
    } else {
        unit->duration = 19;
        unit->delay    = 2;
        hi             = (!(row & UNIT_UNSIGNED) && (val >> 31)) ? 0xffffffff : 0;
        lo             = val;
        unit->high     = hi;
    }
    unit->dividend_negative = !(row & UNIT_UNSIGNED) && (hi >> 31);
    if (unit->dividend_negative)
        unit->high |= 0x100000000ULL;

    if (a == 0) {
        /* CARD: dividing by 0 returns the dividend, the halves of a long one
           exchanged. The remainder is 0 if that is negative. */
        unit->step = 34;
        unit->low  = (row & UNIT_LONG) ? hi : val;
        unit->high = ((row & UNIT_LONG) && !unit->dividend_negative) ? lo : 0;
        dcp->bus.divided_by_zero(dcp->bus.priv);
    } else if (!(row & UNIT_UNSIGNED)) {
        /* CARD: a quotient that does not fit into 31 bits and a sign */
        size = ((uint64_t) hi << 32) | lo;
        if (unit->dividend_negative)
            size = 0 - size;
        size /= (a >> 31) ? (0 - a) : a;
        dcp->unit_overflow = size > (0x7fffffffu + (uint64_t) (unit->dividend_negative != (int) (a >> 31)));
    }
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

/* 20-3F: constant and short-count forms. */
static void
op_immediate(dcp_t *dcp, uint16_t op)
{
    const int row    = (op >> 10) & 7;
    const int column = (op >> 8) & 3;
    const int n      = (op >> 4) & 15;
    const int r      = op & 15;
    uint32_t  val;

    if (column == 1) {
        op_multiply(dcp, row, r, n);
        return;
    }
    if (column != 0) {
        op_column(dcp, column, row, r, n);
        return;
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
        case 5: /* CARD: in every row; what it is for is not known */
            dcp->r[r] = 0xffffffff;
            break;
        case 6:
            op_column(dcp, 2, row, r, fetch(dcp) >> 4);
            break;
        case 7:
            op_column(dcp, 3, row, r, fetch(dcp) >> 4);
            break;
        default: /* CARD: no effect */
            break;
    }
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
        dcp->exchanged = (r == s) ? r : -1;
    } else if ((column != 2) || (row < 5)) /* no flag operations here */
        op_column(dcp, column, row, r, val);
}

/* CARD: a store of 32 bits whose end is held up by a refresh is finished one cycle
   earlier if the next access has been waiting for it since the refresh began. */
static void
wait_for_memory(dcp_t *dcp)
{
    if (dcp->store_held && ((int32_t) (dcp->memory_done - dcp->clock) > REFRESH_CYCLES))
        dcp->memory_done--;
    dcp->store_held = 0;
    if ((int32_t) (dcp->memory_done - dcp->clock) > 0)
        dcp->clock = dcp->memory_done;
}

/* Accesses stay within one aligned longword and halfword. A longword at an
   address ending in 2 transfers only one halfword, over the lower half of the
   bus; on a load the upper half is then what the last transfer left there.
   CARD, on local memory; the program relies on the same for halfwords in PC
   memory. dcp->upper follows the upper half of the bus. */
static void
upper_loaded(dcp_t *dcp, uint32_t addr, uint32_t val, int size)
{
    if (addr & 2)
        return;
    if (size == 4)
        dcp->upper = val >> 16;
    else if (size == 2)
        dcp->upper = val;
    else if (addr & 0x80000000) /* PC memory: no second access just for this */
        dcp->upper = val * 0x101;
    else
        dcp->upper = dcp->bus.read(dcp->bus.priv, addr & ~3u, 2);
}

static void
upper_stored(dcp_t *dcp, uint32_t addr, uint32_t val, int size)
{
    if (!(addr & 2))
        dcp->upper = (size == 4) ? (val >> 16) : ((size == 2) ? (val & 0xffff) : ((val & 0xff) * 0x101));
}

static uint32_t
load(dcp_t *dcp, uint32_t addr, int size)
{
    uint32_t val;
    int      held;
    int      follows;

    wait_for_memory(dcp);
    /* CARD: 3 cycles, or 2 up to a halfword. Only the last one needs the memory. If a
       refresh holds it up the processor goes on, and the next access waits. */
    dcp->clock += (size == 4) ? 1 : 0;
    dcp->memory_done = dcp_memory_done(dcp->clock, 1);

    /* CARD: what such a load costs the instruction that is fetched in the same cycle:
       one cycle at the target of a jump if 32 bits are loaded, and one more, also
       without a jump, if the access before ended just before the refresh. */
    held    = (dcp->memory_done != (dcp->clock + 1));
    follows = held && ((dcp->access_end % REFRESH_PERIOD) == (REFRESH_PERIOD - 1))
        && ((dcp->clock - dcp->access_end) <= REFRESH_CYCLES);
    dcp->load_done    = dcp->memory_done;
    dcp->word_waits   = follows && (size == 4);
    dcp->target_waits = follows + (held && (size == 4));
    dcp->clock++;
    dcp->access_end = dcp->clock;

    if ((size == 4) && (addr & 2))
        return (dcp->upper << 16) | dcp->bus.read(dcp->bus.priv, addr & ~1u, 2);
    val = dcp->bus.read(dcp->bus.priv, addr & ~(uint32_t) (size - 1), size);
    upper_loaded(dcp, addr, val, size);
    return val;
}

static void
store(dcp_t *dcp, uint32_t addr, uint32_t val, int size)
{
    /* CARD: the processor goes on during a store, but the next access to memory
       has to wait for it. */
    wait_for_memory(dcp);
    refresh_collision(dcp, dcp->clock + 1);
    dcp->access_end  = dcp->clock + ((size == 4) ? 2 : 1);
    dcp->memory_done = dcp_memory_done(dcp->access_end, 1);
    dcp->store_held  = (size == 4) && ((dcp->access_end % REFRESH_PERIOD) == 0);
    upper_stored(dcp, addr, val, size);

    if (size == 1)
        dcp->bus.write(dcp->bus.priv, addr, val, size);
    else if ((size == 4) && (addr & 2))
        dcp->bus.write(dcp->bus.priv, addr & ~1u, val >> 16, 2);
    else
        dcp->bus.write(dcp->bus.priv, addr & ~(uint32_t) (size - 1), val, size);
}

/* 60-8F: load and store. Bit 8 is store and bits 9-10 the size, except that
   size 3 is a sign-extending load of a byte (bit 8 = 0) or halfword.

   CARD: the sign and carry of the address sum are replaced after the access. If a
   refresh begins in the cycle before the access they stay, so that the next
   conditional branch now and then goes the other way. Measured with every kind of load
   and store that adds to an address, and up to 3 instructions in between. It does not
   happen with 16-bit offsets from -3 downwards, whatever the size. */
static void
op_memory(dcp_t *dcp, uint16_t op)
{
    static const uint8_t sizes[4] = { 1, 2, 4, 1 };
    const int            form     = (op >> 8) & 7;
    const int            d        = (op >> 4) & 15;
    const int            b        = op & 15;
    /* DRV: a register stored through itself is stored as it was before the
       address was stepped; the memory test in the card's ROM relies on it. */
    const uint32_t data   = dcp->r[d];
    int            size   = sizes[form >> 1];
    uint32_t       base   = 0;
    uint32_t       offset = 0;
    uint32_t       addr;
    int            early;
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
            dcp->clock++; /* CARD */
            break;
        case 0x0f:
            base   = dcp->r[b];
            offset = sext(fetch(dcp), 16);
            addr   = base + offset;
            break;
        case 0x10:
            base = dcp->r[b];
            addr = base + fetch32(dcp);
            break;
        default: /* 11h: absolute */
            addr = fetch32(dcp);
            break;
    }

    wait_for_memory(dcp);
    early = ((op >> 11) >= 0x0f) && ((dcp->clock % REFRESH_PERIOD) == 1) && ((int32_t) offset >= -2);

    if ((form < 6) && (form & 1)) {
        store(dcp, addr, data, size);
        if (size == 1) /* CARD: the conditions follow the part that is stored */
            val = (uint32_t) (int8_t) data;
        else
            val = (size == 2) ? (uint32_t) (int16_t) data : data;
    } else {
        val = load(dcp, addr, size);
        /* CARD: one more if a refresh begins together with this instruction. */
        if (((op >> 11) == 0x0e) && (size == 4) && ((dcp->last_word % REFRESH_PERIOD) == 0))
            dcp->clock++;
        if (form >= 6)
            val = sext(val, size * 8);
        dcp->r[d] = val;
    }

    /* Zero and sign follow the data, the others the address. CARD: without an offset
       carry is set and "less" is the top bit of the address. With one, carry is the
       top bit and "less" the opposite. Both were measured below and above 2 GB. With
       the two forms that step the address, neither is set; only tried below. */
    set_result(dcp, val);
    dcp->lt = 0;
    if ((op >> 11) == 0x0c) {
        dcp->carry = 1;
        dcp->lt    = addr >> 31;
    } else if ((op >> 11) >= 0x0f) {
        dcp->carry = addr >> 31;
        dcp->lt    = !dcp->carry;
    }
    if (early) {
        dcp->carry = addr < base;
        dcp->lt    = addr >> 31;
    }
    dcp->gt = !dcp->lt;
}

/* A2, A3, AA, AB: 1010 i01c cccc 0ttt, conditional jump, call and return. */
static void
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
                dcp->clock++;
                if ((op & 15) == 5) /* return from interrupt */
                    dcp->flags |= DCP_FLAG_IE;
            }
            return;
        default: /* CARD: no effect */
            return;
    }

    if (taken) {
        if ((op & 15) != 0)
            push(dcp, dcp->pc);
        dcp->pc = target;
        dcp->clock++; /* CARD: calls and returns too, like a taken branch */
    }
}

/* One instruction whose first word has been fetched. */
static void
execute(dcp_t *dcp, uint16_t op)
{
    const int r = op & 15;
    uint32_t  q;

    switch (op >> 12) {
        case 0x0:
        case 0x1:
            /* A signed 6-bit constant; the row is in bits 10-12. */
            op_arithmetic(dcp, op >> 10, r, sext((op >> 4) & 63, 6));
            return;
        case 0x2:
        case 0x3:
            op_immediate(dcp, op);
            return;
        case 0x4:
        case 0x5:
            op_register(dcp, op);
            return;
        case 0x6:
        case 0x7:
        case 0x8:
            op_memory(dcp, op);
            return;
        case 0x9:
            if (op & 0x0800) {
                io_write(dcp, (op >> 4) & 127, dcp->r[r]);
                /* CARD: a write sets the conditions too. At the lower ports 0
                   does not count as zero; only 08h, 09h, 0Dh, 13h and 44h
                   were tried. */
                set_result(dcp, dcp->r[r]);
                if (((op >> 4) & 127) < 0x40) {
                    dcp->eq  = 0;
                    dcp->neg = 0;
                }
            } else
                dcp->r[r] = io_read(dcp, (op >> 4) & 127);
            if (!(op & 0x0800)) {
                set_result(dcp, dcp->r[r]);
                /* CARD: after a product or quotient is read, at once or later,
                   conditions 0, 5 and 6 are those of the operation: whether it
                   did not fit, and whether the signs of its operands differ
                   (also if it is unsigned), allowing for overflow as usual. A later
                   calculation or shift changes what is kept for this. */
                if (((op >> 4) & 126) == DCP_IO_RH) {
                    dcp->overflow = dcp->unit_overflow;
                    dcp->lt       = dcp->unit_lt ^ dcp->unit_overflow;
                    dcp->gt       = !dcp->lt;
                }
                dcp->clock++; /* CARD: reading takes 2 cycles, writing 1 */
            }
            return;
        case 0xa:
            if ((op & 0xf600) == 0xa200)
                op_sequencer(dcp, op);
            else if ((op & 0xf400) == 0xa400) {
                /* A6: call the address in a register. A4: jump to it; bit 9
                   makes the difference (CARD; only the later drivers use it). */
                if (condition(dcp, (op >> 4) & 31) ^ ((op >> 11) & 1)) {
                    if (op & 0x0200)
                        push(dcp, dcp->pc);
                    dcp->pc = dcp->r[r];
                    dcp->clock++;
                }
            } else {
                /* A0: loop like BF, but the next instruction is executed first
                   either way. CARD: A1, A8 and A9 do the same. */
                if (dcp->loop != 0) {
                    dcp->delay    = 2; /* this instruction and the next */
                    dcp->delay_pc = dcp->pc + (sext(op & 0xff, 8) << 1);
                }
                dcp->loop = (dcp->loop - 1) & 0xffff;
            }
            return;
        case 0xb:
            /* 1011 iccc dddddddd: loop unless a condition holds. BF, whose
               condition never does, is the ordinary loop. CARD: the counter
               stays as it is when the condition ends the loop. */
            if (condition(dcp, (op >> 8) & 7) ^ ((op >> 11) & 1))
                return;
            /* Ends when the counter was 0: n - 1 is loaded for n passes. */
            if (dcp->loop != 0) {
                dcp->pc += sext(op & 0xff, 8) << 1;
                dcp->clock++; /* DCP: a taken branch costs one more */
            }
            dcp->loop = (dcp->loop - 1) & 0xffff;
            return;
        default: /* 11ic cccc dddddddd */
            q = op & 0xff;
            q = (q == 0) ? sext(fetch(dcp), 16) : sext(q, 8);
            if (condition(dcp, (op >> 8) & 31) ^ ((op >> 13) & 1)) {
                dcp->pc += q << 1;
                dcp->clock++;
            }
            return;
    }
}

/* Whether an instruction that names register r in bits 0-3 gives it a new value. */
static int
writes_register(uint16_t op)
{
    /* For 2x0r to 2x7r (see op_immediate) the rows that do, as bits. */
    static const uint8_t rows[16] = { 0xbf, 0x1f, 0x7f, 0xbf, 0x1f, 0xff, 0x1d, 0xbf };

    const int kind = op >> 12;
    const int row  = (op >> 10) & 7;
    const int n    = (op >> 4) & 15;

    if (kind < 2)
        return row != 6; /* 6 compares */
    if ((kind >= 6) && (kind <= 8))
        return ((op >> 11) == 0x0d) || ((op >> 11) == 0x0e); /* the address is stepped */
    if (kind > 5)
        return (kind == 9) && !(op & 0x0800); /* read from local I/O */

    switch ((op >> 8) & 3) {
        case 0:
            return (kind > 3) || ((rows[n] >> row) & 1);
        case 1: /* not comparing, multiplying and dividing */
            return (kind > 3) && (row != 6);
        case 2: /* not testing a bit, and not the flags */
            return (row != 1) && (row < 5);
        default:
            return row != 6;
    }
}

/* CARD: after an exchange of a register with itself the next instruction does not find
   its value. Where it names the register in bits 4-7 it gets its own first word
   twice, where in bits 0-3, also for an address, 0. Then the value is there again. No
   program is known to do this. */
static void
execute_after_exchange(dcp_t *dcp, uint16_t op)
{
    const int      r     = dcp->exchanged;
    const uint32_t value = dcp->r[r];
    const int      kind  = op >> 12;
    const int      upper = (((op >> 4) & 15) == r) && (((kind >= 4) && (kind <= 8)) || (((kind == 2) || (kind == 3)) && (((op >> 8) & 3) == 1)));
    const int      lower = ((op & 15) == r) && (kind <= 9);

    dcp->exchanged = -1;
    if (upper)
        dcp->r[r] = ((uint32_t) op << 16) | op;
    else if (lower)
        dcp->r[r] = 0;
    execute(dcp, op);

    if ((op >> 8) == 0x58)
        return; /* another exchange writes both registers */
    if (upper && (kind >= 6) && (!(op & 0x0100) || (((op >> 8) & 7) == 7)))
        return; /* loaded */
    if ((upper || lower) && !(lower && writes_register(op)))
        dcp->r[r] = value;
}

void
dcp_reset(dcp_t *dcp)
{
    const dcp_bus_t bus = dcp->bus;

    memset(dcp, 0, sizeof(dcp_t));
    dcp->bus       = bus;
    dcp->flags     = DCP_FLAG_READY; /* CARD */
    dcp->exchanged = -1;
    set_result(dcp, 0);
}

/* Whether the host still has to acknowledge the last request (DCP_IO_HOST). */
void
dcp_host_busy(dcp_t *dcp, int busy)
{
    dcp->host_busy = busy;
    if (busy)
        dcp->flags &= ~DCP_FLAG_READY;
    else
        dcp->flags |= DCP_FLAG_READY;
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
        /* DCP: taken between instructions; the address is pushed,
           interrupts are disabled and there is one vector, at 6. CARD: each of
           the three sources has a flag that enables it, the next higher one. */
        if ((dcp->flags & DCP_FLAG_IE) && !dcp->delay && (dcp->flags & (dcp->flags >> 1) & (DCP_FLAG_READY | DCP_FLAG_WATCH | DCP_FLAG_ATTN))) {
            push(dcp, dcp->pc);
            dcp->flags &= ~DCP_FLAG_IE;
            dcp->pc = 6;
            continue;
        }

        if (dcp->exchanged >= 0)
            execute_after_exchange(dcp, fetch(dcp));
        else
            execute(dcp, fetch(dcp));
        if (dcp->delay && (--dcp->delay == 0))
            dcp->pc = dcp->delay_pc;

        /* CARD: a program that clears flag 17 itself reads it as 0 only for the
           next instructions. */
        if (dcp->flags & DCP_FLAG_READY)
            dcp->ready = 0;
        else if (!dcp->host_busy && (++dcp->ready > 2))
            dcp->flags |= DCP_FLAG_READY;
    }
    return (int) (dcp->clock - start);
}
