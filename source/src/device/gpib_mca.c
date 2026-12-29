/*
 * 86Box    A hypervisor and IBM PC system emulator that specializes in
 *          running old operating systems and software designed for IBM
 *          PC systems and compatibles from 1981 through fairly recent
 *          system designs based on the PCI bus.
 *
 *          This file is part of the 86Box distribution.
 *
 *          National Instruments MC-GPIB, a Micro Channel card for the GPIB
 *          (IEEE 488) instrument bus. POS ID 5333h.
 *
 *          Why this exists: the Mopar Diagnostic System, a PS/2 Model 80
 *          with an IBM Image Adapter/A (see vid_ibm_ia.c), has this card for
 *          its vehicle tester DRB III, and its software relies on it even
 *          when no tester is connected. Its driver GPIBCOMM.EXE does not
 *          load without the card, and the menus then react late.
 *
 *          WHAT THE CARD IS
 *
 *          Two chips share 32 I/O addresses:
 *
 *          - 00h-0Fh, even addresses: a NAT4882, which does everything on
 *            the bus. It has the registers of the NEC uPD7210 and a few more,
 *            which one access can reach after the command "page in", or at
 *            any time 40h higher.
 *          - 10h-1Fh: the "Turbo488", which moves data between the NAT4882
 *            and two buffers of 16 bytes, A and B, and counts the bytes. The
 *            PC fills and empties the buffers itself or by DMA.
 *
 *          THE BUS IN SHORT
 *
 *          One device at a time is the controller. While it holds the line
 *          ATN, the bytes on the bus are commands, which choose one talker and
 *          any number of listeners. After that, ATN off, the talker sends
 *          data. A byte is only sent when all listeners are ready for it, and
 *          counts as sent when they have all taken it.
 *
 *          86Box has no other GPIB devices, so nothing is connected. The card
 *          can still be the controller, and it can listen to itself, which is
 *          how its transfers can be used and tested without a second device.
 *
 *          WHERE THE BEHAVIOR COMES FROM
 *
 *          CARD  measured in December 2026 on the card of a Mopar Diagnostic
 *                System (POS 0F 50: I/O 0E00h, interrupt 3, arbitration level
 *                0, fairness on) with nothing connected. This is the source of
 *                everything that is not marked otherwise.
 *          ADF   National Instruments' adapter description file @5333.ADF.
 *          LINUX the Linux drivers for these chips (drivers/gpib), for names.
 *
 * Authors: shadwolf-labs, written with Claude (Anthropic).
 *
 *          Copyright 2026 shadwolf-labs.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <86box/86box.h>
#include <86box/device.h>
#include <86box/dma.h>
#include <86box/io.h>
#include <86box/mca.h>
#include <86box/pic.h>
#include <86box/plat_unused.h>
#include <86box/timer.h>
#include <86box/gpib_mca.h>

#define POS_ID 0x5333

/* POS register 2: bits 1-7 are bits 9-15 of the I/O address. */
#define POS2_ENABLE 0x01

/* POS register 3: bits 5-7 choose the interrupt, bit 4 fairness and bits 0-3
   the arbitration level (Fh: no DMA). */
#define POS3_IRQ_SHIFT 5
#define POS3_ARB_MASK  0x0f

#define IO_SIZE        0x200

/* The time for one byte on the bus. The card needs less than 15 us for a byte
   to itself and about 3 us for one that nobody takes. */
#define BYTE_TIME_US 3
/* How often to ask again for DMA that the PC has not enabled yet. */
#define DMA_RETRY_US 10

/* NAT4882: where a register has two names, the first is for reading and the
   second for writing. */
#define REG_DIR  0x00 /* data in / command or data out */
#define REG_ISR1 0x02 /* interrupt status 1 / interrupt enable 1 */
#define REG_ISR2 0x04 /* interrupt status 2 / interrupt enable 2 */
#define REG_SPSR 0x06 /* serial poll status / serial poll mode */
#define REG_ADSR 0x08 /* address status / address mode */
#define REG_CPTR 0x0a /* command pass-through / auxiliary mode */
#define REG_ADR0 0x0c /* address 0 / address 0 and 1 */
#define REG_ADR1 0x0e /* address 1 / end-of-string byte */
/* its paged registers */
#define REG_CSR   0x46 /* chip version */
#define REG_SASR  0x4a /* state of the listener's side of the handshake */
#define REG_ISR0  0x4c /* interrupt status 0 */
#define REG_LINES 0x4e /* the bus lines */
#define PAGE      0x40

/* Turbo488 */
#define REG_STS1        0x10 /* status 1 / configuration */
#define REG_IMR3        0x12 /* interrupt enable, bits as in ISR3 */
#define REG_CNT0        0x14 /* byte count, counting up to 0: low byte */
#define REG_CNT1        0x16 /* high byte */
#define REG_FIFOB       0x18
#define REG_FIFOA       0x19
#define REG_ISR3        0x1a /* interrupt status 3 / carry cycle */
#define REG_CMDR        0x1c /* status 2 / command */
#define REG_TIMER       0x1e

#define ISR1_APT        0x40 /* a secondary address for software to check */
#define ISR1_DET        0x20 /* "trigger" received */
#define ISR1_END        0x10 /* the byte received is the last of a message */
#define ISR1_DEC        0x08 /* "device clear" received */
#define ISR1_ERR        0x04 /* a byte was sent and there is no listener */
#define ISR1_DO         0x02 /* the next data byte can be written */
#define ISR1_DI         0x01 /* a data byte was received */

#define ISR2_INT        0x80 /* an enabled bit of ISR1 or ISR2 is set */
#define ISR2_SRQI       0x40 /* a device, here this one, asks for service */
#define ISR2_LOK        0x20 /* locked in the remote state */
#define ISR2_REM        0x10 /* remote state */
#define ISR2_CO         0x08 /* the next command byte can be written */
#define ISR2_LOKC       0x04 /* the lock changed */
#define ISR2_REMC       0x02 /* the remote state changed */
#define ISR2_ADSC       0x01 /* the address status changed */
#define IMR2_DMAO       0x20 /* the Turbo488 supplies the data bytes */
#define IMR2_DMAI       0x10 /* the Turbo488 takes the data bytes */
#define IMR2_IRQS       0x4f /* the others enable interrupts */

#define ADSR_CIC        0x80 /* controller in charge */
#define ADSR_NATN       0x40 /* the line ATN is not active */
#define ADSR_SPMS       0x20 /* serial poll mode */
#define ADSR_LPAS       0x10 /* addressed to listen, waiting for the second address */
#define ADSR_TPAS       0x08 /* the same to talk */
#define ADSR_LA         0x04 /* listener */
#define ADSR_TA         0x02 /* talker */
#define ADSR_MJMN       0x01 /* addressed by address 1 */

#define ADMR_TON        0x80 /* talk without being addressed */
#define ADMR_LON        0x40 /* the same for listening */
#define ADMR_MODE       0x03

#define ADR_SELECT_1    0x80 /* the value written to ADR0 is for address 1 */
#define ADR_NO_TALKER   0x40
#define ADR_NO_LISTENER 0x20

/* Auxiliary mode register, values below 20h: commands */
#define AUX_PON    0x00 /* leave the reset state */
#define AUX_CPPF   0x01 /* answer 0 to a parallel poll */
#define AUX_CR     0x02 /* reset */
#define AUX_FH     0x03 /* finish the handshake of a byte held off */
#define AUX_SEOI   0x06 /* the next data byte is the last of a message */
#define AUX_NVAL   0x07 /* command or address not accepted */
#define AUX_SPPF   0x09 /* answer 1 to a parallel poll */
#define AUX_VAL    0x0f /* command or address accepted */
#define AUX_GTS    0x10 /* controller: ATN off */
#define AUX_TCA    0x11 /* controller: ATN on at once */
#define AUX_TCS    0x12 /* controller: ATN on after the current byte */
#define AUX_LTN    0x13 /* listen */
#define AUX_CIFC   0x16 /* IFC off */
#define AUX_CREN   0x17 /* REN off */
#define AUX_LUN    0x1c /* do not listen */
#define AUX_EPP    0x1d /* parallel poll */
#define AUX_SIFC   0x1e /* IFC on, and become the controller */
#define AUX_SREN   0x1f /* REN on */
#define AUX_PAGEIN 0x50 /* the next access is to the paged registers */
#define AUX_HLDI   0x51 /* hold off the next byte */
#define AUX_CLREND 0x55 /* forget that a message ended (LINUX) */
/* and above: other registers, chosen by the upper three bits */
#define AUXRA   0x80
#define PPR     0x60
#define AUX_REG 0xe0

/* hold off: 0 nothing, 1 every byte, 2 after END, 3 after END and do not keep
   the bytes */
#define AUXRA_HOLD     0x03
#define AUXRA_REOS     0x04 /* a received end-of-string byte sets END */
#define AUXRA_XEOS     0x08 /* one sent is sent as the last of a message */
#define AUXRA_BIN      0x10 /* it has 8 bits, not 7 */
#define PPR_OFF        0x10 /* no answer to a parallel poll */
#define PPR_SENSE      0x08 /* which state is the answer "yes" */
#define SPMR_RSV       0x40 /* ask the controller for service */

#define SASR_END       0x40 /* a message has ended */
#define SASR_HELD      0x20 /* a byte has been taken and not been read yet */
#define SASR_HLDI      0x10 /* held off by AUX_HLDI */
#define SASR_READY     0x04 /* ready for a byte */
#define SASR_NEXT      0x83 /* the next one is waiting */

#define ISR0_NEXT      0x80 /* a byte is waiting to be taken */
#define ISR0_NL        0x20 /* the byte received is a line feed (7 bits) */
#define ISR0_EOS       0x10 /* it is the end-of-string byte */
#define ISR0_ATN       0x04 /* the line ATN became active */
#define ISR0_SYNC      0x01

#define LINE_ATN       0x80
#define LINE_NDAC      0x20
#define LINE_NRFD      0x10
#define LINE_EOI       0x08
#define LINE_SRQ       0x04
#define LINE_IFC       0x02
#define LINE_REN       0x01

#define STS1_DONE      0x80 /* halted, all bytes delivered */
#define STS1_SC        0x40 /* system controller */
#define STS1_IN        0x20 /* the transfer is from the GPIB to memory */
#define STS1_DRQ       0x10 /* DMA request */
#define STS1_STOP      0x08
#define STS1_DAV       0x04 /* a byte is on the bus and not taken yet */
#define STS1_HALT      0x02
#define STS1_SYNC      0x01 /* the last byte has been taken */

#define CFG_CMD        0x80 /* the bytes are commands */
#define CFG_TLCHE      0x40 /* halt when the NAT4882 interrupts */
#define CFG_IN         0x20
#define CFG_A_B        0x10 /* 16 bits: buffer A first */
#define CFG_CCEN       0x08 /* "carry cycle": see turbo_count */
#define CFG_16BIT      0x01

#define ISR3_INTR      0x80 /* an enabled bit is set: interrupt */
#define ISR3_ATN       0x40
#define ISR3_STOP      0x10 /* halted */
#define ISR3_NFF       0x08 /* buffer not full */
#define ISR3_NEF       0x04 /* buffer not empty */
#define ISR3_TLCI      0x02 /* interrupt from the NAT4882 */
#define ISR3_DONE      0x01

#define CMD_CLRSC      0x02
#define CMD_SETSC      0x03
#define CMD_GO         0x04
#define CMD_STOP       0x08
#define CMD_RESET_FIFO 0x10
#define CMD_SOFT_RESET 0x22

#define FIFO_SIZE      16

typedef struct gpib_fifo_t {
    uint8_t data[FIFO_SIZE];
    uint8_t read; /* the next byte to read */
    uint8_t used;
} gpib_fifo_t;

typedef struct gpib_mca_t {
    uint8_t    pos[8];  /* what was written; 0 and 1 are not used */
    uint16_t   io_base; /* 0: not on the bus */
    int        irq;     /* interrupt line that is active, or -1 */
    uint8_t    irq_state;
    pc_timer_t timer;

    /* NAT4882 */
    uint8_t reset; /* after AUX_CR, until AUX_PON */
    uint8_t isr1;  /* events; reading clears them */
    uint8_t isr2;
    uint8_t imr1;
    uint8_t imr2;
    uint8_t spmr;
    uint8_t polled; /* its status byte is being read by a serial poll */
    uint8_t admr;
    uint8_t adsr;   /* only LPAS, TPAS, LA, TA, SPMS and MJMN */
    uint8_t adr[2]; /* own GPIB addresses */
    uint8_t eosr;
    uint8_t auxra;
    uint8_t ppr;
    uint8_t poll;  /* answer to a parallel poll */
    uint8_t paged; /* the next access is to the paged registers */

    uint8_t cic; /* controller in charge */
    uint8_t atn; /* and holds the line ATN */
    uint8_t ifc;
    uint8_t ren;
    uint8_t remote;
    uint8_t locked;
    uint8_t tcs;       /* take control after the next byte */
    uint8_t atn_event; /* for ISR0 */

    uint8_t out; /* the byte being sent */
    uint8_t out_full;
    uint8_t out_end;  /* it is the last of a message */
    uint8_t send_end; /* the next one will be */
    uint8_t in;       /* the byte received */
    uint8_t in_full;
    uint8_t held;         /* no more bytes until AUX_FH */
    uint8_t held_at_once; /* the same, by AUX_HLDI */
    uint8_t ended;        /* a message has ended */
    uint8_t wait;         /* a command waits for AUX_VAL or AUX_NVAL */
    uint8_t cptr;         /* what was on the data lines */

    /* Turbo488 */
    uint8_t     system; /* system controller: may drive IFC and REN */
    uint8_t     cfg;
    uint8_t     imr3;
    uint8_t     ccr;
    uint16_t    count;
    uint8_t     running;
    uint8_t     first;    /* no command byte moved since "go" */
    uint8_t     unsynced; /* the last byte moved has not been taken */
    uint8_t     second;   /* 16 bits: the next byte is the second of a word */
    gpib_fifo_t a;
    gpib_fifo_t b;
} gpib_mca_t;

static void gpib_aux(gpib_mca_t *dev, uint8_t val);

/* The two buffers. Reading an empty one gives the byte that would come next,
   which is an old one; writing a full one has no effect. */
static void
fifo_push(gpib_fifo_t *fifo, uint8_t val)
{
    if (fifo->used < FIFO_SIZE)
        fifo->data[(fifo->read + fifo->used++) % FIFO_SIZE] = val;
}

static uint8_t
fifo_pop(gpib_fifo_t *fifo)
{
    const uint8_t ret = fifo->data[fifo->read];

    if (fifo->used > 0) {
        fifo->read = (fifo->read + 1) % FIFO_SIZE;
        fifo->used--;
    }
    return ret;
}

static void
fifo_reset(gpib_mca_t *dev)
{
    dev->a.read = dev->a.used = 0;
    dev->b.read = dev->b.used = 0;
    dev->second               = 0;
}

/* The buffer for the next byte of a transfer: B, or both in turn. */
static gpib_fifo_t *
fifo_next(gpib_mca_t *dev)
{
    if (!(dev->cfg & CFG_16BIT))
        return &dev->b;
    return ((dev->cfg & CFG_A_B) ? !dev->second : dev->second) ? &dev->a : &dev->b;
}

/* ---- Status registers ---- */

/* The interrupt of the NAT4882, which goes to the Turbo488. */
static int
gpib_chip_irq(const gpib_mca_t *dev)
{
    return (dev->isr1 & dev->imr1) || (dev->isr2 & dev->imr2 & IMR2_IRQS);
}

static uint8_t
gpib_sts1(const gpib_mca_t *dev)
{
    const int in   = dev->cfg & CFG_IN;
    const int wide = dev->cfg & CFG_16BIT;
    const int any  = (dev->a.used > 0) || (dev->b.used > 0);
    uint8_t   ret  = dev->system ? STS1_SC : 0;
    int       request;

    if (in)
        ret |= STS1_IN;
    if (dev->wait)
        ret |= STS1_DAV;
    if (!dev->running) {
        ret |= STS1_STOP | STS1_HALT;
        if (!dev->unsynced)
            ret |= STS1_SYNC | ((in && any) ? 0 : STS1_DONE);
    }

    if (in) {
        request = dev->b.used > 0;
        /* A running transfer has to wait for the second byte of a word. */
        if (wide)
            request = dev->running ? ((dev->a.used > 0) && (dev->b.used > 0)) : any;
    } else
        request = !(ret & STS1_DONE) && (dev->b.used < FIFO_SIZE) && (!wide || (dev->a.used < FIFO_SIZE));
    if (request)
        ret |= STS1_DRQ;

    return ret;
}

static uint8_t
gpib_sts2(const gpib_mca_t *dev)
{
    return 0x90 | ((dev->cfg & CFG_16BIT) ? 0x40 : 0) | ((dev->a.used < FIFO_SIZE) ? 0x08 : 0) | ((dev->a.used > 0) ? 0x04 : 0) | ((dev->b.used < FIFO_SIZE) ? 0x02 : 0) | ((dev->b.used > 0) ? 0x01 : 0);
}

static uint8_t
gpib_isr3(const gpib_mca_t *dev)
{
    const int wide   = dev->cfg & CFG_16BIT;
    const int in     = dev->cfg & CFG_IN;
    const int full_a = dev->a.used == FIFO_SIZE;
    const int full_b = dev->b.used == FIFO_SIZE;
    int       full   = full_b;
    int       any    = dev->b.used > 0;
    uint8_t   ret    = 0;

    if (wide) {
        full = in ? (full_a && full_b) : (full_a || full_b);
        /* A running transfer to memory counts whole words. */
        any = (in && dev->running) ? (any && (dev->a.used > 0)) : (any || (dev->a.used > 0));
    }

    if (gpib_sts1(dev) & STS1_DONE)
        ret |= ISR3_DONE;
    if (gpib_chip_irq(dev))
        ret |= ISR3_TLCI;
    if (any)
        ret |= ISR3_NEF;
    if (!full)
        ret |= ISR3_NFF;
    if (!dev->running)
        ret |= ISR3_STOP;
    if (dev->atn)
        ret |= ISR3_ATN;
    if (ret & dev->imr3)
        ret |= ISR3_INTR;

    return ret;
}

static uint8_t
gpib_adsr(const gpib_mca_t *dev)
{
    return dev->adsr | (dev->cic ? ADSR_CIC : 0) | (dev->atn ? 0 : ADSR_NATN);
}

/* Whether the listener's side keeps the talker waiting. */
static int
gpib_holds(const gpib_mca_t *dev)
{
    return dev->in_full || dev->held || dev->held_at_once;
}

static uint8_t
gpib_sasr(const gpib_mca_t *dev)
{
    if (gpib_holds(dev))
        return (dev->held_at_once ? SASR_HLDI : SASR_HELD) | (dev->ended ? SASR_END : 0) | (dev->out_full ? SASR_NEXT : 0);

    return ((dev->adsr & ADSR_LA) || dev->atn) ? SASR_READY : 0;
}

static uint8_t
gpib_isr0(const gpib_mca_t *dev)
{
    const uint8_t mask = (dev->auxra & AUXRA_BIN) ? 0xff : 0x7f;
    uint8_t       ret  = ISR0_SYNC;

    if (dev->atn_event)
        ret |= ISR0_ATN;
    if (dev->out_full && !dev->atn)
        ret |= ISR0_NEXT;
    if (dev->in_full && ((dev->in & 0x7f) == '\n'))
        ret |= ISR0_NL;
    if (dev->in_full && (dev->auxra & AUXRA_REOS) && !((dev->in ^ dev->eosr) & mask))
        ret |= ISR0_EOS;

    return ret;
}

/* The bus lines. All of them are driven by this card. A device that listens,
   and every device while ATN is active, holds NDAC until it takes a byte. */
static uint8_t
gpib_lines(const gpib_mca_t *dev)
{
    uint8_t ret = 0;

    if (dev->atn)
        ret |= LINE_ATN | LINE_NDAC;
    if (dev->adsr & ADSR_LA)
        ret |= LINE_NDAC | (gpib_holds(dev) ? LINE_NRFD : 0);
    if (dev->out_full && dev->out_end && !dev->atn)
        ret |= LINE_EOI;
    if ((dev->spmr & SPMR_RSV) && !dev->polled)
        ret |= LINE_SRQ;
    if (dev->system)
        ret |= (dev->ifc ? LINE_IFC : 0) | (dev->ren ? LINE_REN : 0);

    return ret;
}

/* Make the interrupt line follow the interrupt status. */
static void
gpib_mca_update_irq(gpib_mca_t *dev)
{
    static const int8_t irqs[8] = { -1, -1, 3, 5, 10, 11, 15, -1 }; /* ADF */
    int                 irq     = -1;

    if (dev->io_base && (gpib_isr3(dev) & ISR3_INTR))
        irq = irqs[dev->pos[3] >> POS3_IRQ_SHIFT];
    if (irq == dev->irq)
        return;

    if (dev->irq != -1)
        picintclevel(1 << dev->irq, &dev->irq_state);
    dev->irq = irq;
    if (irq != -1)
        picintlevel(1 << irq, &dev->irq_state);
}

/* ---- NAT4882 ---- */

/* Change the address status. Software is told, but not about changes that it
   made itself with "ton" and "lon". */
static void
gpib_set_adsr(gpib_mca_t *dev, uint8_t adsr)
{
    if ((dev->adsr ^ adsr) & (ADSR_LA | ADSR_TA | ADSR_MJMN))
        dev->isr2 |= ISR2_ADSC;
    if (!dev->atn && !dev->out_full && (adsr & ~dev->adsr & ADSR_TA))
        dev->isr1 |= ISR1_DO;
    dev->adsr = adsr;
}

/* CARD: in a serial poll the talker sends its status, the serial poll mode
   register, instead of data, once. Software has nothing to write for that. */
static void
gpib_send_status(gpib_mca_t *dev)
{
    if (!(dev->adsr & ADSR_LA) || gpib_holds(dev))
        return;
    dev->in      = dev->spmr;
    dev->in_full = 1;
    dev->polled  = 1;
    dev->isr1 |= ISR1_DI;
}

static void
gpib_set_atn(gpib_mca_t *dev, int on)
{
    if (dev->atn == on)
        return;

    dev->atn = on;
    if (on) {
        dev->atn_event = 1;
        dev->tcs       = 0;
        dev->isr1 &= ~ISR1_DO;
        if (dev->polled) /* the request for service has been answered */
            dev->spmr &= ~SPMR_RSV;
        else
            dev->cptr = 0; /* the lines are driven, with nothing on them yet */
        dev->polled = 0;
        dev->isr2 |= ISR2_CO;
    } else {
        dev->isr2 &= ~ISR2_CO;
        if ((dev->adsr & ADSR_TA) && (dev->adsr & ADSR_SPMS))
            gpib_send_status(dev);
        else if ((dev->adsr & ADSR_TA) && !dev->out_full)
            dev->isr1 |= ISR1_DO;
    }
}

static void
gpib_set_remote(gpib_mca_t *dev, int on)
{
    if (dev->remote != on)
        dev->isr2 |= ISR2_REMC;
    dev->remote = on;
}

static void
gpib_set_locked(gpib_mca_t *dev, int on)
{
    if (dev->locked != on)
        dev->isr2 |= ISR2_LOKC;
    dev->locked = on;
}

/* A command from the controller, which here is this card itself: it obeys its
   own commands like any other device. Commands that the chip does not know have
   no effect; it does not pass its own ones to software. */
static void
gpib_command(gpib_mca_t *dev, uint8_t cmd)
{
    const int mode      = dev->admr & ADMR_MODE;
    const int address   = cmd & 0x1f;
    const int addresses = (mode == 2) ? 1 : 2; /* mode 2: the other one is a second address */
    uint8_t   adsr      = dev->adsr;

    cmd &= 0x7f;
    if ((cmd & 0x60) != 0x60) /* no second address follows */
        adsr &= ~(ADSR_LPAS | ADSR_TPAS);

    switch (cmd & 0x60) {
        case 0x00:
            switch (cmd) {
                case 0x01: /* go to local */
                    if (adsr & ADSR_LA)
                        gpib_set_remote(dev, 0);
                    break;
                case 0x04: /* selected device clear */
                    if (adsr & ADSR_LA)
                        dev->isr1 |= ISR1_DEC;
                    break;
                case 0x08: /* trigger */
                    if (adsr & ADSR_LA)
                        dev->isr1 |= ISR1_DET;
                    break;
                case 0x09:              /* take control: the talker becomes the controller */
                    if (adsr & ADSR_TA) /* CARD: which it already is */
                        break;
                    dev->cic = dev->atn = 0;
                    dev->isr2 |= ISR2_ADSC;
                    break;
                case 0x11: /* local lockout */
                    if (dev->system && dev->ren)
                        gpib_set_locked(dev, 1);
                    break;
                case 0x14: /* device clear */
                    dev->isr1 |= ISR1_DEC;
                    break;
                case 0x18: /* serial poll enable */
                    adsr |= ADSR_SPMS;
                    break;
                case 0x19: /* serial poll disable */
                    adsr &= ~ADSR_SPMS;
                    break;
                default:
                    break;
            }
            break;

        case 0x20: /* listen */
            if (address == 0x1f) {
                adsr &= ~ADSR_LA;
                break;
            }
            for (int i = 0; (mode != 0) && (i < addresses); i++) {
                if ((dev->adr[i] & ADR_NO_LISTENER) || ((dev->adr[i] & 0x1f) != address))
                    continue;
                adsr &= ~(ADSR_TA | ADSR_MJMN);
                adsr |= ADSR_LPAS | (i ? ADSR_MJMN : 0) | ((mode == 1) ? ADSR_LA : 0);
                if (dev->system && dev->ren)
                    gpib_set_remote(dev, 1);
            }
            break;

        case 0x40: /* talk; another address ends this device's turn */
            adsr &= ~ADSR_TA;
            for (int i = 0; (mode != 0) && (address != 0x1f) && (i < addresses); i++) {
                if ((dev->adr[i] & ADR_NO_TALKER) || ((dev->adr[i] & 0x1f) != address))
                    continue;
                adsr &= ~(ADSR_LA | ADSR_MJMN);
                adsr |= ADSR_TPAS | (i ? ADSR_MJMN : 0) | ((mode == 1) ? ADSR_TA : 0);
            }
            break;

        default: /* second address */
            if (!(adsr & (ADSR_LPAS | ADSR_TPAS)))
                break;
            if (mode == 3) { /* software decides */
                dev->isr1 |= ISR1_APT;
                dev->wait = 1;
            } else if ((mode == 2) && (address == (dev->adr[1] & 0x1f)))
                adsr |= (adsr & ADSR_LPAS) ? ADSR_LA : ADSR_TA;
            break;
    }
    gpib_set_adsr(dev, adsr);
}

/* A data byte that this card sends to itself. */
static void
gpib_receive(gpib_mca_t *dev)
{
    const uint8_t mask = (dev->auxra & AUXRA_BIN) ? 0xff : 0x7f;
    const int     end  = dev->out_end || ((dev->auxra & AUXRA_REOS) && !((dev->out ^ dev->eosr) & mask));
    const int     hold = dev->auxra & AUXRA_HOLD;

    dev->in = dev->out;
    if (hold != 3) {
        dev->in_full = 1;
        dev->isr1 |= ISR1_DI;
    }
    if (end) {
        dev->isr1 |= ISR1_END;
        dev->ended = 1;
    }
    if ((hold == 1) || (hold && end))
        dev->held = 1;
    if (dev->tcs)
        gpib_set_atn(dev, 1);
}

/* Writing a byte to send. Without a listener, or when it is not this card's
   turn to talk, the card reports an error at once. */
static void
gpib_write_out(gpib_mca_t *dev, uint8_t val)
{
    const uint8_t mask = (dev->auxra & AUXRA_BIN) ? 0xff : 0x7f;

    dev->isr1 &= ~ISR1_DO;
    dev->isr2 &= ~ISR2_CO;
    dev->out = val;

    if (dev->atn) {
        dev->cptr     = val;
        dev->out_full = 1;
        return;
    }

    dev->out_end  = dev->send_end || ((dev->auxra & AUXRA_XEOS) && !((val ^ dev->eosr) & mask));
    dev->send_end = 0;
    if (dev->adsr & ADSR_TA)
        dev->out_full = 1;
    if (!(dev->adsr & ADSR_TA) || !(dev->adsr & ADSR_LA))
        dev->isr1 |= ISR1_ERR;
}

/* The byte on the bus: is it taken now? */
static void
gpib_handshake(gpib_mca_t *dev)
{
    if (!dev->out_full || dev->wait)
        return;

    if (dev->atn) {
        dev->out_full = 0;
        dev->unsynced = 0;
        gpib_command(dev, dev->out);
        if (dev->atn && !dev->wait)
            dev->isr2 |= ISR2_CO;
    } else if (!(dev->adsr & ADSR_LA)) { /* nobody: it is lost */
        dev->out_full = 0;
        dev->isr1 |= ISR1_DO;
    } else if (!gpib_holds(dev)) {
        dev->out_full = 0;
        dev->unsynced = 0;
        dev->isr1 |= ISR1_DO;
        gpib_receive(dev);
    }
}

static void
gpib_chip_reset(gpib_mca_t *dev)
{
    dev->reset = 1;
    dev->isr1 = dev->isr2 = 0;
    dev->imr1 = dev->imr2 = 0;
    dev->admr = dev->adsr = 0;
    dev->auxra            = 0;
    dev->ppr              = PPR_OFF;
    dev->cic = dev->atn = dev->ifc = dev->ren = 0;
    dev->remote = dev->locked = dev->tcs = 0;
    dev->atn_event = dev->out_full = dev->send_end = 0;
    dev->in_full = dev->held = dev->held_at_once = dev->ended = dev->wait = 0;
    dev->polled                                                           = 0;
}

/* "ton" and "lon" work as soon as the chip is out of the reset state. */
static void
gpib_update_mode(gpib_mca_t *dev)
{
    const uint8_t isr2 = dev->isr2 & ~ISR2_ADSC;

    if (dev->reset || !(dev->admr & (ADMR_TON | ADMR_LON)))
        return;
    gpib_set_adsr(dev, dev->adsr | ((dev->admr & ADMR_TON) ? ADSR_TA : 0) | ((dev->admr & ADMR_LON) ? ADSR_LA : 0));
    dev->isr2 = isr2;
}

/* The auxiliary mode register. */
static void
gpib_aux(gpib_mca_t *dev, uint8_t val)
{
    switch (val) {
        case AUX_PON:
            dev->reset = 0;
            gpib_update_mode(dev);
            break;
        case AUX_CR:
            gpib_chip_reset(dev);
            break;
        case AUX_FH:
            dev->held = dev->held_at_once = 0;
            break;
        case AUX_CPPF:
        case AUX_SPPF:
            dev->poll = (val == AUX_SPPF);
            break;
        case AUX_SEOI:
            dev->send_end = 1;
            break;
        case AUX_VAL:
        case AUX_NVAL:
            if (!dev->wait)
                break;
            dev->wait = 0;
            if (val == AUX_VAL)
                gpib_set_adsr(dev, dev->adsr | ((dev->adsr & ADSR_LPAS) ? ADSR_LA : ADSR_TA));
            dev->isr2 |= ISR2_CO;
            break;
        case AUX_GTS:
            dev->tcs = 0;
            gpib_set_atn(dev, 0);
            break;
        case AUX_TCA:
            if (dev->cic)
                gpib_set_atn(dev, 1);
            break;
        case AUX_TCS:
            /* Between two bytes: when the listener's side holds off the next
               one, or else when it has taken one. It has to listen for that. */
            if (!dev->cic || dev->atn || !(dev->adsr & ADSR_LA))
                break;
            if (gpib_holds(dev))
                gpib_set_atn(dev, 1);
            else
                dev->tcs = 1;
            break;
        case AUX_LTN:
            gpib_set_adsr(dev, dev->adsr | ADSR_LA);
            break;
        case AUX_LUN:
            gpib_set_adsr(dev, dev->adsr & ~(ADSR_LA | ADSR_LPAS));
            break;
        case AUX_SIFC:
            dev->ifc = 1;
            gpib_set_adsr(dev, dev->adsr & ~(ADSR_LPAS | ADSR_TPAS | ADSR_SPMS | ADSR_LA | ADSR_TA));
            if (!dev->cic)
                dev->isr2 |= ISR2_ADSC;
            dev->cic = 1;
            gpib_set_atn(dev, 1);
            break;
        case AUX_CIFC:
            dev->ifc = 0;
            break;
        case AUX_SREN:
            dev->ren = 1;
            break;
        case AUX_CREN:
            dev->ren = 0;
            gpib_set_remote(dev, 0);
            gpib_set_locked(dev, 0);
            break;
        case AUX_EPP: /* only this card can answer; only while ATN is active */
            if (dev->atn) {
                dev->cptr = 0;
                if (!(dev->ppr & PPR_OFF) && (dev->poll == !!(dev->ppr & PPR_SENSE)))
                    dev->cptr = 1 << (dev->ppr & 7);
                dev->isr2 |= ISR2_CO;
            }
            break;
        case AUX_PAGEIN:
            dev->paged = 1;
            break;
        case AUX_HLDI:
            dev->held_at_once = 1;
            break;
        case AUX_CLREND:
            dev->ended = 0;
            break;

        default:
            if ((val & AUX_REG) == AUXRA)
                dev->auxra = val & 0x1f;
            else if ((val & AUX_REG) == PPR)
                dev->ppr = val & 0x1f;
            /* The others set delays and how other devices' commands are handled. */
            break;
    }
}

/* ---- Turbo488 ---- */

/* With the "carry cycle", the Turbo488 writes a value to the auxiliary mode
   register when one byte is left: "send END with it" or "hold off after it". */
static void
turbo_carry(gpib_mca_t *dev)
{
    if ((dev->cfg & CFG_CCEN) && (dev->count == 0xffff))
        gpib_aux(dev, dev->ccr);
}

static void
turbo_count(gpib_mca_t *dev)
{
    dev->count++;
    dev->second ^= 1;
    if (dev->count == 0)
        dev->running = 0;
}

/* Move a byte between the buffers and the NAT4882, if both are ready.
   Returns whether one was moved. */
static int
turbo_move(gpib_mca_t *dev)
{
    gpib_fifo_t *fifo = fifo_next(dev);
    int          ready;

    if (!dev->running)
        return 0;
    if ((dev->cfg & CFG_TLCHE) && gpib_chip_irq(dev)) {
        dev->running = 0;
        return 0;
    }

    if (dev->cfg & CFG_IN) {
        if (!(dev->imr2 & IMR2_DMAI) || !dev->in_full || (fifo->used == FIFO_SIZE))
            return 0;
        turbo_count(dev);
        fifo_push(fifo, dev->in);
        dev->in_full = 0;
        dev->isr1 &= ~ISR1_DI;
        turbo_carry(dev);
        return 1;
    }

    if ((fifo->used == 0) || dev->out_full || dev->wait)
        return 0;
    if (dev->cfg & CFG_CMD) {
        /* The first command byte goes out at once. After that the interrupt
           "CO" of the NAT4882 asks for the next one. The driver of the Mopar
           Diagnostic System enables it; with it disabled the card stops after
           the first byte. */
        ready = dev->atn && (dev->first || (dev->isr2 & dev->imr2 & ISR2_CO));
    } else
        ready = !dev->atn && (dev->adsr & ADSR_TA) && (dev->imr2 & IMR2_DMAO);
    if (!ready)
        return 0;

    dev->first    = 0;
    dev->unsynced = 1;
    turbo_count(dev);
    gpib_write_out(dev, fifo_pop(fifo));
    turbo_carry(dev);
    return 1;
}

/* DMA between the buffers and the PC's memory. Returns whether the card is
   waiting for the PC to enable the channel. An arbitration level from 0 to 7 is
   the number of the DMA channel; no channel has a higher one. */
static int
turbo_dma(gpib_mca_t *dev)
{
    const int channel = dev->pos[3] & POS3_ARB_MASK;
    const int wide    = dev->cfg & CFG_16BIT;
    int       val;

    if (channel > 7)
        return 0;

    while (gpib_sts1(dev) & STS1_DRQ) {
        if (dev->cfg & CFG_IN) {
            /* Look at the bytes first: they stay if there is no DMA. */
            val = dev->b.data[dev->b.read] | (wide ? (dev->a.data[dev->a.read] << 8) : 0);
            if (dma_channel_write(channel, val) == DMA_NODATA)
                return 1;
            fifo_pop(&dev->b);
            if (wide)
                fifo_pop(&dev->a);
        } else {
            val = dma_channel_read(channel);
            if (val == DMA_NODATA)
                return 1;
            fifo_push(&dev->b, val & 0xff);
            if (wide)
                fifo_push(&dev->a, (val >> 8) & 0xff);
        }
    }

    return 0;
}

/* ---- Connection to the PC ---- */

/* Start the timer if there is something to do. Called after every access. */
static void
gpib_mca_kick(gpib_mca_t *dev)
{
    gpib_mca_update_irq(dev);
    if ((dev->out_full || dev->running || (gpib_sts1(dev) & STS1_DRQ)) && !timer_is_enabled(&dev->timer))
        timer_set_delay_u64(&dev->timer, BYTE_TIME_US * TIMER_USEC);
}

static void
gpib_mca_poll(void *priv)
{
    gpib_mca_t *dev = (gpib_mca_t *) priv;
    int         waiting;

    if (!dev->io_base)
        return;

    waiting = turbo_dma(dev);
    gpib_handshake(dev);
    (void) turbo_move(dev);
    gpib_mca_update_irq(dev);

    if ((dev->out_full && !gpib_holds(dev) && !dev->wait) || (dev->running && dev->in_full && (dev->cfg & CFG_IN)))
        timer_set_delay_u64(&dev->timer, BYTE_TIME_US * TIMER_USEC);
    else if (waiting && dev->running)
        timer_set_delay_u64(&dev->timer, DMA_RETRY_US * TIMER_USEC);
}

/* The chips do not use every address, and answer again 80h higher. */
static uint8_t
gpib_mca_read(uint16_t port, void *priv)
{
    gpib_mca_t *dev = (gpib_mca_t *) priv;
    int         reg = (port - dev->io_base) & 0x7f;
    uint8_t     ret = 0xff;

    mca_feedback_set(); /* "card selected feedback" */

    if (reg & 0x20) { /* 30h-34h: not known what this is */
        reg = port - dev->io_base;
        return ((reg == 0x30) || (reg == 0x32) || (reg == 0x34)) ? 0x7f : 0xff;
    }
    if (reg & 0x10)
        reg &= 0x1f;
    else if (!(reg & 1)) {
        reg |= dev->paged ? PAGE : 0;
        dev->paged = 0;
    }

    switch (reg) {
        case REG_DIR:
        case REG_DIR | PAGE:
            ret          = dev->in;
            dev->in_full = 0;
            dev->isr1 &= ~ISR1_DI;
            break;
        case REG_ISR1:
        case REG_ISR1 | PAGE:
            ret       = dev->isr1;
            dev->isr1 = 0;
            break;
        case REG_ISR2:
        case REG_ISR2 | PAGE:
            ret       = dev->isr2 | (gpib_chip_irq(dev) ? ISR2_INT : 0) | (dev->remote ? ISR2_REM : 0) | (dev->locked ? ISR2_LOK : 0);
            dev->isr2 = 0;
            break;
        case REG_SPSR:
            ret = dev->spmr;
            break;
        case REG_ADSR:
        case REG_ADSR | PAGE:
            ret = gpib_adsr(dev);
            break;
        case REG_CPTR:
            /* The data lines, which only this card drives, when it talks. A
               controller keeps the last command here. */
            if (!dev->cic)
                dev->cptr = (dev->adsr & ADSR_TA) ? dev->out : 0;
            ret = dev->cptr;
            break;
        case REG_ADR0:
            ret = dev->adr[0];
            break;
        case REG_ADR1:
            ret = dev->adr[1];
            break;

        case REG_CSR:
            ret = 0x2c;
            break;
        case REG_SASR:
            ret = gpib_sasr(dev);
            break;
        case REG_ISR0:
            ret            = gpib_isr0(dev);
            dev->atn_event = 0;
            break;
        case REG_LINES:
            ret = gpib_lines(dev);
            break;

        case REG_STS1:
            ret = gpib_sts1(dev);
            break;
        case REG_IMR3:
            ret = dev->imr3;
            break;
        case REG_CNT0:
            ret = dev->count & 0xff;
            break;
        case REG_CNT1:
            ret = dev->count >> 8;
            break;
        case REG_FIFOB:
            ret = fifo_pop(&dev->b);
            break;
        case REG_FIFOA:
            ret = fifo_pop(&dev->a);
            break;
        case REG_ISR3:
            ret = gpib_isr3(dev);
            break;
        case REG_CMDR:
            ret = gpib_sts2(dev);
            break;
        case REG_TIMER:
            ret = 0x01;
            break;
        default:
            break;
    }

    gpib_mca_kick(dev);
    return ret;
}

static void
gpib_mca_write(uint16_t port, uint8_t val, void *priv)
{
    gpib_mca_t *dev = (gpib_mca_t *) priv;
    int         reg = (port - dev->io_base) & 0x7f;

    mca_feedback_set();

    if (reg & 0x20) /* GPIBCOMM writes 1 to 30h before each DMA transfer */
        return;
    if (reg & 0x10)
        reg &= 0x1f;
    else if (!(reg & 1)) {
        /* The paged registers set delays and interrupts that need another
           device on the bus. */
        const int paged = dev->paged || (reg & PAGE);

        dev->paged = 0;
        if (paged && (reg & ~PAGE) >= REG_SPSR && ((reg & ~PAGE) != REG_ADSR) && ((reg & ~PAGE) != REG_CPTR))
            return;
        reg &= ~PAGE;
    }

    switch (reg) {
        case REG_DIR:
            gpib_write_out(dev, val);
            break;
        case REG_ISR1:
            dev->imr1 = val;
            break;
        case REG_ISR2:
            dev->imr2 = val;
            break;
        case REG_SPSR:
            if (dev->cic && (val & ~dev->spmr & SPMR_RSV))
                dev->isr2 |= ISR2_SRQI;
            dev->spmr = val;
            break;
        case REG_ADSR:
            dev->admr = val;
            gpib_update_mode(dev);
            break;
        case REG_CPTR:
            gpib_aux(dev, val);
            break;
        case REG_ADR0:
            dev->adr[(val & ADR_SELECT_1) ? 1 : 0] = val & 0x7f;
            break;
        case REG_ADR1:
            dev->eosr = val;
            break;

        case REG_STS1:
            dev->cfg = val;
            break;
        case REG_IMR3:
            dev->imr3 = val & 0x7f;
            break;
        case REG_CNT0:
            dev->count = (dev->count & 0xff00) | val;
            break;
        case REG_CNT1:
            dev->count = (dev->count & 0x00ff) | (val << 8);
            break;
        case REG_FIFOB:
            fifo_push(&dev->b, val);
            break;
        case REG_FIFOA:
            fifo_push(&dev->a, val);
            break;
        case REG_ISR3:
            dev->ccr = val;
            break;
        case REG_CMDR:
            if (val == CMD_GO) {
                dev->running = 1;
                dev->first   = 1;
                turbo_carry(dev);
            } else if (val == CMD_STOP)
                dev->running = 0;
            else if (val == CMD_RESET_FIFO)
                fifo_reset(dev);
            else if (val == CMD_SETSC)
                dev->system = 1;
            else if (val == CMD_CLRSC)
                dev->system = 0;
            else if (val == CMD_SOFT_RESET) {
                dev->running = dev->unsynced = dev->system = 0;
                dev->cfg = dev->imr3 = dev->ccr = 0;
                fifo_reset(dev);
            }
            break;
        default:
            break;
    }

    gpib_mca_kick(dev);
}

/* Put the card at the address in POS register 2, or take it off the bus. */
static void
gpib_mca_update(gpib_mca_t *dev)
{
    if (dev->io_base)
        io_removehandler(dev->io_base, IO_SIZE, gpib_mca_read, NULL, NULL, gpib_mca_write, NULL, NULL, dev);

    dev->io_base = 0;
    if (dev->pos[2] & POS2_ENABLE)
        dev->io_base = (dev->pos[2] & ~POS2_ENABLE) << 8;

    if (dev->io_base)
        io_sethandler(dev->io_base, IO_SIZE, gpib_mca_read, NULL, NULL, gpib_mca_write, NULL, NULL, dev);

    gpib_mca_update_irq(dev);
}

/* The PC reads the card's ID at ports 100h and 101h and its settings above. */
static uint8_t
gpib_mca_pos_read(uint16_t port, void *priv)
{
    const gpib_mca_t *dev = (gpib_mca_t *) priv;

    switch (port & 7) {
        case 0:
            return POS_ID & 0xff;
        case 1:
            return POS_ID >> 8;
        case 2:
        case 3:
            return dev->pos[port & 7];
        default: /* not used */
            return 0xff;
    }
}

static void
gpib_mca_pos_write(uint16_t port, uint8_t val, void *priv)
{
    gpib_mca_t *dev = (gpib_mca_t *) priv;

    if ((port & 7) < 2) /* the ID cannot be written */
        return;

    dev->pos[port & 7] = val;
    gpib_mca_update(dev);
}

/* "Card selected feedback": whether the card answers at all. */
static uint8_t
gpib_mca_feedback(void *priv)
{
    const gpib_mca_t *dev = (gpib_mca_t *) priv;

    return dev->pos[2] & POS2_ENABLE;
}

/* A reset of the channel switches the card off until the BIOS sets it up. */
static void
gpib_mca_reset(void *priv)
{
    gpib_mca_t *dev = (gpib_mca_t *) priv;

    timer_disable(&dev->timer);
    gpib_chip_reset(dev);
    dev->reset   = 0;
    dev->paged   = 0;
    dev->running = dev->unsynced = dev->system = 0;
    dev->cfg = dev->imr3 = dev->ccr = 0;
    dev->count                      = 0;
    fifo_reset(dev);
    dev->pos[2] = 0;
    gpib_mca_update(dev);
}

static void *
gpib_mca_init(UNUSED(const device_t *info))
{
    gpib_mca_t *dev = (gpib_mca_t *) calloc(1, sizeof(gpib_mca_t));

    if (dev == NULL)
        return NULL;

    dev->irq = -1;
    timer_add(&dev->timer, gpib_mca_poll, dev, 0);
    mca_add(gpib_mca_pos_read, gpib_mca_pos_write, gpib_mca_feedback, gpib_mca_reset, dev);

    return dev;
}

static void
gpib_mca_close(void *priv)
{
    gpib_mca_t *dev = (gpib_mca_t *) priv;

    timer_disable(&dev->timer);
    free(dev);
}

const device_t gpib_mca_device = {
    .name          = "National Instruments MC-GPIB",
    .internal_name = "ni_mcgpib",
    .flags         = DEVICE_MCA,
    .local         = 0,
    .init          = gpib_mca_init,
    .close         = gpib_mca_close,
    .reset         = NULL,
    .available     = NULL,
    .speed_changed = NULL,
    .force_redraw  = NULL,
    .config        = NULL
};
