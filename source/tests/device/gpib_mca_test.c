/* National Instruments MC-GPIB with nothing connected. The values the registers
   are compared with were read from a real card. The Micro Channel, I/O, DMA,
   timer and interrupts of the PC are replaced here.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include "../../src/device/gpib_mca.c"

#include <stdio.h>

#define CHECK(expr)                                                    \
    do {                                                               \
        if (!(expr)) {                                                 \
            fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #expr); \
            exit(1);                                                   \
        }                                                              \
    } while (0)

static uint16_t mapped;
static int      selected; /* card selected feedback */
static int      line;     /* interrupt lines that are active, one bit each */

uint8_t
mca_add(UNUSED(uint8_t (*read)(uint16_t port, void *priv)), UNUSED(void (*write)(uint16_t port, uint8_t val, void *priv)),
        UNUSED(uint8_t (*feedb)(void *priv)), UNUSED(void (*reset)(void *priv)), UNUSED(void *priv))
{
    return 0;
}

void
mca_feedback_set(void)
{
    selected = 1;
}

void
io_sethandler(uint16_t base, uint16_t size, UNUSED(uint8_t (*inb)(uint16_t addr, void *priv)),
              UNUSED(uint16_t (*inw)(uint16_t addr, void *priv)), UNUSED(uint32_t (*inl)(uint16_t addr, void *priv)),
              UNUSED(void (*outb)(uint16_t addr, uint8_t val, void *priv)),
              UNUSED(void (*outw)(uint16_t addr, uint16_t val, void *priv)),
              UNUSED(void (*outl)(uint16_t addr, uint32_t val, void *priv)), UNUSED(void *priv))
{
    CHECK((mapped == 0) && (size == 0x200));
    mapped = base;
}

void
io_removehandler(uint16_t base, UNUSED(uint16_t size), UNUSED(uint8_t (*inb)(uint16_t addr, void *priv)),
                 UNUSED(uint16_t (*inw)(uint16_t addr, void *priv)), UNUSED(uint32_t (*inl)(uint16_t addr, void *priv)),
                 UNUSED(void (*outb)(uint16_t addr, uint8_t val, void *priv)),
                 UNUSED(void (*outw)(uint16_t addr, uint16_t val, void *priv)),
                 UNUSED(void (*outl)(uint16_t addr, uint32_t val, void *priv)), UNUSED(void *priv))
{
    CHECK(mapped == base);
    mapped = 0;
}

void
picint_common(uint16_t num, int level, int set, UNUSED(uint8_t *irq_state))
{
    CHECK(level);
    line = set ? (line | num) : (line & ~num);
}

/* The time only passes in run(). */
uint64_t   tsc;
uint64_t   TIMER_USEC = 1;
static int due;

void
timer_add(UNUSED(pc_timer_t *timer), UNUSED(void (*callback)(void *priv)), UNUSED(void *priv), UNUSED(int start))
{
}

void
timer_enable(UNUSED(pc_timer_t *timer))
{
    due = 1;
}

void
timer_disable(UNUSED(pc_timer_t *timer))
{
    due = 0;
}

/* The PC's memory and DMA channel 0. */
static uint8_t memory[64];
static int     dma_pos;
static int     dma_left; /* words */

int
dma_channel_read(int channel)
{
    CHECK(channel == 0);
    if (dma_left == 0)
        return DMA_NODATA;
    dma_left--;
    dma_pos += 2;
    return memory[dma_pos - 2] | (memory[dma_pos - 1] << 8) | (dma_left ? 0 : DMA_OVER);
}

int
dma_channel_write(int channel, uint16_t val)
{
    CHECK(channel == 0);
    if (dma_left == 0)
        return DMA_NODATA;
    dma_left--;
    memory[dma_pos++] = val & 0xff;
    memory[dma_pos++] = val >> 8;
    return dma_left ? 0 : DMA_OVER;
}

#define BASE 0x0e00

static gpib_mca_t *dev;

static void
run(void)
{
    for (int i = 0; (i < 100) && (due || timer_is_enabled(&dev->timer)); i++) {
        due              = 0;
        dev->timer.flags = 0;
        gpib_mca_poll(dev);
    }
}

static void
out(int reg, uint8_t val)
{
    gpib_mca_write(BASE + reg, val, dev);
}

static uint8_t
in(int reg)
{
    return gpib_mca_read(BASE + reg, dev);
}

/* The state after each step, as read from the real card: ADSR, ISR1, ISR2,
   SPSR, CPTR, STS1, ISR3, STS2. */
static void
state(int line_no, const uint8_t want[8])
{
    static const uint8_t regs[8] = { REG_ADSR, REG_ISR1, REG_ISR2, REG_SPSR, REG_CPTR, REG_STS1, REG_ISR3, REG_CMDR };

    run();
    for (int i = 0; i < 8; i++) {
        const uint8_t got = in(regs[i]);

        if (got != want[i]) {
            fprintf(stderr, "line %d: register %02Xh is %02Xh, on the card %02Xh\n", line_no, regs[i], got, want[i]);
            exit(1);
        }
    }
}
#define STATE(...) state(__LINE__, (const uint8_t[8]) { __VA_ARGS__ })

static void
start(void)
{
    out(REG_CMDR, CMD_SOFT_RESET);
    out(REG_CPTR, AUX_CR);
    out(REG_ADSR, 0x31);
    out(REG_ADR0, 0x00);
    out(REG_ADR0, 0xe0);
}

static void
start_controller(void)
{
    start();
    out(REG_CMDR, CMD_SETSC);
    out(REG_CPTR, AUX_PON);
    out(REG_CPTR, AUX_SIFC);
    out(REG_CPTR, AUX_CIFC);
}

/* The two buffers and the status bits of both widths. */
static void
test_buffers(void)
{
    start();
    out(REG_STS1, 0x00);
    CHECK((in(REG_STS1) == 0x8b) && (in(REG_ISR3) == 0x19) && (in(REG_CMDR) == 0x9a));
    for (int i = 0; i < 20; i++)
        out(REG_FIFOB, 0x40 + i);
    CHECK((in(REG_STS1) == 0x8b) && (in(REG_ISR3) == 0x15) && (in(REG_CMDR) == 0x99));
    for (int i = 0; i < 16; i++)
        CHECK(in(REG_FIFOB) == (0x40 + i));
    CHECK((in(REG_FIFOB) == 0x40) && (in(REG_ISR3) == 0x19));

    out(REG_STS1, 0x21);
    out(REG_FIFOA, 0x55);
    CHECK((in(REG_STS1) == 0x3b) && (in(REG_ISR3) == 0x1c) && (in(REG_CMDR) == 0xde));
    CHECK(in(REG_FIFOA) == 0x55);
    CHECK((in(REG_STS1) == 0xab) && (in(REG_ISR3) == 0x19) && (in(REG_CMDR) == 0xda));
}

/* The bus with only this card on it. */
static void
test_bus(void)
{
    start_controller();
    STATE(0x80, 0x00, 0x09, 0x00, 0x00, 0xcb, 0x59, 0x9a);
    CHECK(in(REG_LINES) == 0xa0);
    out(REG_DIR, 0x3f);
    STATE(0x80, 0x00, 0x08, 0x00, 0x3f, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x40); /* its own talk address */
    STATE(0x8a, 0x00, 0x09, 0x00, 0x40, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x20); /* its own listen address */
    STATE(0x94, 0x00, 0x09, 0x00, 0x20, 0xcb, 0x59, 0x9a);
    out(REG_CPTR, AUX_GTS);
    STATE(0xd4, 0x00, 0x00, 0x00, 0x20, 0xcb, 0x19, 0x9a);
    out(REG_CPTR, AUX_TCA);
    STATE(0x94, 0x00, 0x08, 0x00, 0x00, 0xcb, 0x59, 0x9a);

    /* a talker without a listener */
    start();
    out(REG_ADSR, 0xb0);
    out(REG_CPTR, AUX_PON);
    CHECK(in(REG_ISR1) == ISR1_DO);
    out(REG_DIR, 0x41);
    CHECK(in(REG_ISR1) == ISR1_ERR);
    STATE(0x42, 0x02, 0x00, 0x00, 0x41, 0x8b, 0x19, 0x9a);

    /* and with itself as the listener */
    start();
    out(REG_ADSR, 0xf0);
    out(REG_CPTR, AUX_PON);
    out(REG_DIR, 0x42);
    STATE(0x46, 0x03, 0x00, 0x00, 0x42, 0x8b, 0x19, 0x9a);
    out(REG_CPTR, AUX_PAGEIN);
    CHECK(in(REG_SASR & ~PAGE) == 0x20);
    CHECK(in(REG_LINES) == 0x30);
    CHECK(in(REG_DIR) == 0x42);
}

/* Eight bytes to itself through the buffers, read one by one. */
static void
test_transfer(void)
{
    start();
    out(REG_ADSR, 0xf0);
    out(REG_CPTR, AUX_PON);
    out(REG_ISR2, IMR2_DMAO);
    out(REG_STS1, 0x01);
    out(REG_CNT0, 0xf8);
    out(REG_CNT1, 0xff);
    for (int i = 0; i < 8; i++)
        out(REG_FIFOB + (i & 1), 'A' + i);
    (void) in(REG_ISR1);
    out(REG_CMDR, CMD_GO);
    /* one byte is received, the next waits, six are left */
    STATE(0x46, 0x01, 0x00, 0x00, 0x42, 0x10, 0x0c, 0xdf);
    CHECK((in(REG_CNT0) == 0xfa) && (in(REG_SASR) == 0xa3) && (in(REG_ISR0) == 0x81));
    CHECK(in(REG_DIR) == 'A');
    STATE(0x46, 0x01, 0x00, 0x00, 0x43, 0x10, 0x0c, 0xdf);
    CHECK(in(REG_DIR) == 'B');
    run();
    out(REG_CMDR, CMD_STOP);
    CHECK((in(REG_STS1) == 0x1a) && (in(REG_ISR3) == 0x1c));
}

/* The end of a message, and holding off the next byte. */
static void
test_end(void)
{
    start();
    out(REG_ADSR, 0xf0);
    out(REG_CPTR, AUX_PON);
    out(REG_ADR1, '\n');
    out(REG_CPTR, AUXRA | AUXRA_REOS);
    out(REG_DIR, '\n');
    STATE(0x46, 0x13, 0x00, 0x00, 0x0a, 0x8b, 0x19, 0x9a);
    CHECK((in(REG_SASR) == 0x60) && (in(REG_ISR0) == 0x31) && (in(REG_LINES) == 0x30));
    (void) in(REG_DIR);

    out(REG_CPTR, AUXRA | 3); /* do not keep bytes, stop after the last one */
    out(REG_DIR, 'A');
    STATE(0x46, 0x02, 0x00, 0x00, 0x41, 0x8b, 0x19, 0x9a);
    out(REG_CPTR, AUX_SEOI);
    out(REG_DIR, 'C');
    STATE(0x46, 0x12, 0x00, 0x00, 0x43, 0x8b, 0x19, 0x9a);
    out(REG_DIR, 'D');
    run();
    CHECK((in(REG_SASR) == 0xe3) && (in(REG_ISR0) == 0x81));
    out(REG_CPTR, AUX_FH);
    STATE(0x46, 0x02, 0x00, 0x00, 0x44, 0x8b, 0x19, 0x9a);
}

/* Remote control, and handing the bus to another controller. */
static void
test_control(void)
{
    start_controller();
    out(REG_CPTR, AUX_SREN);
    STATE(0x80, 0x00, 0x09, 0x00, 0x00, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x20);
    STATE(0x94, 0x00, 0x1b, 0x00, 0x20, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x11);
    STATE(0x84, 0x00, 0x3c, 0x00, 0x11, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x01);
    STATE(0x84, 0x00, 0x2a, 0x00, 0x01, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x3f);
    run();
    (void) in(REG_ISR2);
    out(REG_DIR, 0x09);
    STATE(0x40, 0x00, 0x21, 0x00, 0x00, 0xcb, 0x19, 0x9a); /* still locked */
    out(REG_DIR, 0x0a);
    STATE(0x40, 0x04, 0x20, 0x00, 0x00, 0xcb, 0x19, 0x9a);
}

/* Commands the way GPIBCOMM.EXE sends them: the count, then the bytes. */
static void
test_commands(void)
{
    start_controller();
    out(REG_STS1, CFG_CMD | CFG_16BIT);
    out(REG_CNT0, 0xfd);
    out(REG_CNT1, 0xff);
    out(REG_CMDR, CMD_GO);
    out(REG_ISR2, ISR2_CO);
    out(REG_FIFOB, 0x3f);
    out(REG_FIFOA, 0x5f);
    out(REG_FIFOB, 0x40);
    run();
    CHECK((in(REG_ISR3) & (ISR3_STOP | ISR3_DONE)) == (ISR3_STOP | ISR3_DONE));
    CHECK((in(REG_ADSR) == 0x8a) && (in(REG_CPTR) == 0x40));
}

/* DMA in both directions, to the buffers only. */
/* The card polls itself: it answers with its serial poll mode register, and its
   request for service ends. */
static void
test_serial_poll(void)
{
    start_controller();
    STATE(0x80, 0x00, 0x09, 0x00, 0x00, 0xcb, 0x59, 0x9a);
    out(REG_SPSR, 0x45);
    STATE(0x80, 0x00, 0x40, 0x45, 0x00, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x18);
    STATE(0xa0, 0x00, 0x08, 0x45, 0x18, 0xcb, 0x59, 0x9a);
    out(REG_DIR, 0x40);
    STATE(0xaa, 0x00, 0x09, 0x45, 0x40, 0xcb, 0x59, 0x9a);
    out(REG_CPTR, AUX_LTN);
    out(REG_CPTR, AUX_GTS);
    STATE(0xee, 0x01, 0x01, 0x45, 0x40, 0xcb, 0x19, 0x9a);
    CHECK(in(REG_DIR) == 0x45);
    STATE(0xee, 0x00, 0x00, 0x45, 0x40, 0xcb, 0x19, 0x9a);
    out(REG_CPTR, AUX_TCA);
    STATE(0xae, 0x00, 0x08, 0x05, 0x40, 0xcb, 0x59, 0x9a);

    /* "Take control" while it is the talker itself changes nothing. */
    out(REG_DIR, 0x19);
    run();
    out(REG_DIR, 0x09);
    run();
    CHECK(in(REG_ADSR) &ADSR_CIC);
}

static void
test_dma(void)
{
    for (int i = 0; i < 8; i++)
        memory[i] = 0x30 + i;
    start();
    out(REG_ADSR, 0xf0);
    out(REG_CPTR, AUX_PON);
    out(REG_ISR2, IMR2_DMAO);
    out(REG_STS1, 0x01);
    out(REG_CNT0, 0xf8);
    out(REG_CNT1, 0xff);
    out(REG_CMDR, CMD_GO);
    run();
    CHECK(in(REG_CMDR) == 0xda); /* the PC has not enabled the channel */
    dma_pos  = 0;
    dma_left = 4;
    due      = 1;
    run();
    for (int i = 0; i < 8; i++) {
        CHECK(in(REG_DIR) == (0x30 + i));
        run();
    }
    CHECK((dma_left == 0) && (in(REG_ISR3) &ISR3_DONE));

    out(REG_CMDR, CMD_RESET_FIFO);
    out(REG_STS1, CFG_IN | CFG_16BIT);
    dma_pos  = 16;
    dma_left = 2;
    for (int i = 0; i < 4; i++)
        out(REG_FIFOB + (i & 1), 0x70 + i);
    run();
    CHECK((dma_left == 0) && (memory[16] == 0x70) && (memory[19] == 0x73));
    CHECK(in(REG_STS1) == 0xab);
}

int
main(void)
{
    dev = gpib_mca_init(&gpib_mca_device);

    /* Off the bus until it is set up; the ID is always there. */
    CHECK((mapped == 0) && !gpib_mca_feedback(dev));
    CHECK((gpib_mca_pos_read(0x100, dev) == 0x33) && (gpib_mca_pos_read(0x101, dev) == 0x53));

    /* As in the Mopar Diagnostic System: 0E00h, interrupt 3, level 0. */
    gpib_mca_pos_write(0x102, 0x0f, dev);
    gpib_mca_pos_write(0x103, 0x50, dev);
    CHECK((mapped == BASE) && gpib_mca_feedback(dev) && !selected);
    CHECK((gpib_mca_pos_read(0x102, dev) == 0x0f) && (gpib_mca_pos_read(0x103, dev) == 0x50));
    CHECK((in(REG_CSR) == 0x2c) && selected);

    test_buffers();
    test_bus();
    test_transfer();
    test_end();
    test_control();
    test_commands();
    test_serial_poll();
    test_dma();

    /* An enabled status bit interrupts, on the chosen line. */
    start();
    CHECK(line == 0);
    out(REG_IMR3, ISR3_STOP);
    CHECK((line == (1 << 3)) && (in(REG_ISR3) &ISR3_INTR));
    gpib_mca_pos_write(0x103, 0xb0, dev);
    CHECK(line == (1 << 11));

    /* Channel reset, with an interrupt active. */
    gpib_mca_reset(dev);
    CHECK((mapped == 0) && (line == 0) && !gpib_mca_feedback(dev));

    gpib_mca_close(dev);
    printf("PASS\n");
    return 0;
}
