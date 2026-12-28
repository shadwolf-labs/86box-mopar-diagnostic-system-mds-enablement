#!/usr/bin/env python3
"""Write CART1.DAT ... for carttest.asm: what the earlier tests left open on the
GPIB card and the serial card, and what the cart consists of.  Uses the names
and commands of gen6.py."""
import json, struct, sys
sys.path.insert(0, '/home/claude/ia/hw6')
import gen6
from gen6 import *
AUXRB = 0xa0
class Script(gen6.Script):
    def base(s, p): s.b += P('<BH', 19, p)
    def poke(s, d): assert len(d) == 16; s.b += bytes([20])+d
    def slots(s, name): s.b += bytes([21]); s.got(name, 64)
    def speed(s, name, n): s.b += bytes([22, n]); s.got(name, 2)

def inventory():
    s = Script('Part 1: the cart'); s.slots('slots')
    for p in (0x61, 0x91, 0x92, 0x94, 0x96, 0x20, 0x21, 0xa0, 0xa1): s.pin('port%02x' % p, p)
    s.peek('biosdata', 0x40, 0, 0xf0); s.peek('model', 0xf000, 0xfff0, 16)
    for k in range(3):
        for i, n in enumerate('none loop add mul div read write rom vread vwrite in61 in3da shift jump'.split()): s.speed('speed.%s.%d' % (n, k), i)
    return s

PLANAR, FIRST, SECOND, MODEM = 0x2f8, 0x3220, 0x3228, 0x3f8
RBR = THR = DLL = 0; IER = DLM = 1; IIR = FCR = 2; LCR = 3; MCR = 4; LSR = 5; MSR = 6; SCR = 7
def uart(s, n, b, full=True):
    """What is it, and how does it behave with itself?  In loopback nothing
    leaves the port, so whatever is connected notices only that DTR and RTS go."""
    s.base(b); g = lambda k, r: s.inp('%s.%s' % (n, k), r)
    for r in range(8): g('found%d' % r, r)
    s.out(IER, 0); s.out(MCR, 0x10)
    for v in (0x55, 0xaa): s.out(SCR, v); g('scr%02x' % v, SCR)
    for v in (1, 7, 0xc1, 0x81, 0x41, 0): s.out(FCR, v); g('iir.fcr%02x' % v, IIR)
    for r, k in ((IER, 'ier'), (LCR, 'lcr'), (MCR, 'mcr')):
        for v in (0xff, 0x55, 0xaa) if r != IER else (0xff, 0):
            if r == LCR: v &= 0x7f                             # not the divisor
            if r == MCR: v |= 0x10                             # stay in loopback
            s.out(r, v); g('%s%02x' % (k, v), r)
    s.out(IER, 0); s.out(MCR, 0x10); s.out(LCR, 0x83)
    for v in (0x55, 0xaa): s.out(DLL, v); s.out(DLM, v ^ 0xff); g('dll%02x' % v, DLL); g('dlm%02x' % v, DLM)
    def speed(d, lcr=3): s.out(LCR, 0x80 | lcr); s.out(DLL, d & 255); s.out(DLM, d >> 8); s.out(LCR, lcr); s.us(2000); s.b += bytes([3, LSR, 3, RBR, 3, LSR]); s.d.append(('drop', 3))
    speed(12)
    for v in range(16): s.out(MCR, 0x10 | v); g('msr%x.a' % v, MSR); g('msr%x.b' % v, MSR)
    s.out(MCR, 0x10); g('msr.end', MSR)
    # one byte, and how the status changes, at several speeds and lengths
    for d, lcr in ((12, 3), (12, 0), (12, 7), (12, 0x1b), (12, 4), (3, 3), (1, 3), (96, 3)):
        speed(d, lcr); m = 'one%d.%02x' % (d, lcr); s.outwatch(n+'.'+m, THR, 0xa7, LSR, 12 if d < 50 else 24); g(m+'.data', RBR); g(m+'.lsr', LSR)
    speed(12)
    s.out(THR, 0x31); s.out(THR, 0x32); g('two.lsr', LSR); s.us(1300); g('two.lsr2', LSR); s.us(1300); g('two.lsr3', LSR); g('two.lsr4', LSR); g('two.data', RBR); g('two.lsr5', LSR)
    if not full: s.out(MCR, 0); s.base(0); return
    s.out(LCR, 0x43); s.us(2500); g('break.lsr', LSR); g('break.data', RBR); g('break.lsr2', LSR); s.out(LCR, 3); s.us(2500); g('break.after', LSR); g('break.data2', RBR)
    # is there a FIFO behind it?
    speed(3); s.out(FCR, 7); s.out(FCR, 1); g('fifo.iir', IIR)
    for i in range(18): s.out(THR, 0x40+i); s.us(330)
    g('fifo.lsr', LSR); g('fifo.iir2', IIR)
    for i in range(18): g('fifo.data%d' % i, RBR); g('fifo.lsr%d' % i, LSR)
    s.out(FCR, 0); speed(12)
    # which interrupts it would ask for, and what ends each
    for e in (1, 2, 4, 8, 15):
        s.out(IER, 0); s.b += bytes([3, LSR, 3, RBR, 3, MSR]); s.d.append(('drop', 3)); s.out(IER, e); g('int%x.a' % e, IIR); g('int%x.b' % e, IIR)
        s.out(THR, 0x33); g('int%x.sent' % e, IIR); s.us(1500); g('int%x.done' % e, IIR); g('int%x.done2' % e, IIR)
        s.out(THR, 0x34); s.us(1500); g('int%x.over' % e, IIR); g('int%x.lsr' % e, LSR); g('int%x.over2' % e, IIR); g('int%x.data' % e, RBR); g('int%x.over3' % e, IIR)
        s.out(MCR, 0x13); g('int%x.modem' % e, IIR); g('int%x.msr' % e, MSR); g('int%x.modem2' % e, IIR); s.out(MCR, 0x10); g('int%x.msr2' % e, MSR); g('int%x.end' % e, IIR)
    s.out(IER, 0); s.out(MCR, 0); s.base(0)

def serial():
    s = Script('Part 2: serial card'); s.find('card', 0xeeff)
    uart(s, 'one', FIRST); uart(s, 'two', SECOND); return s

ADDRESS = (0x3f8, 0x2f8, 0x3220, 0x3228, 0x4220, 0x4228, 0x5220, 0x5228)
def addresses():
    """Moves the two ports of the card through SERIAL 3 to 8 and sees where they
    answer.  SERIAL 1 and 2 belong to the modem and the built-in port."""
    s = Script('Part 3: addresses and interrupts'); s.find('card', 0xeeff); k = [0]
    def where(n):
        for i, a in enumerate(ADDRESS[2:]): s.pout(a+SCR, 0x30+i)
        for a in ADDRESS[2:]: s.pin('%s.%x' % (n, a), a+SCR)
        for a in ADDRESS[2:]:
            s.pin('%s.%x.fb' % (n, a), 0x91); s.pin('%s.%x.again' % (n, a), a+LSR); s.pin('%s.%x.fb2' % (n, a), 0x91)
    for c in range(2, 8): s.setpos('first%d' % c, 2, 1 | c << 1); where('first%d' % c)
    for c in range(3, 8): s.setpos('second%d' % c, 2, 0x81 | 2 << 1 | c << 4); where('second%d' % c)
    s.setpos('off', 2, 0xb4); where('off'); s.setpos('offall', 2, 0); where('offall')
    for r in (3, 4): s.setpos('pos%d.00' % r, r, 0); s.setpos('pos%d.ff' % r, r, 0xff)
    s.setpos('back', 2, 0xb5); s.find('card2', 0xeeff)
    # which interrupt a port uses: the controller shows a request it does not pass on
    s.pin('mask', 0x21); s.pout(0x21, 0xbc | 0x18); s.pout(0x20, 0x0a); s.pin('irr.0', 0x20)
    def irq(n, a):
        s.pout(a+LCR, 3); s.pin(n+'.off', 0x20); s.pout(a+IER, 2); s.us(30); s.pin(n+'.noout2', 0x20); s.pout(a+MCR, 8); s.us(30); s.pin(n+'.on', 0x20); s.pin(n+'.iir', a+IIR); s.us(30); s.pin(n+'.read', 0x20)
        s.pout(a+IER, 0); s.pout(a+IER, 2); s.us(30); s.pin(n+'.again', 0x20); s.pout(a+IER, 0); s.pout(a+MCR, 0); s.us(30); s.pin(n+'.end', 0x20)
    irq('irq3220', FIRST); irq('irq3228', SECOND)
    for c in (4, 5, 6, 7): s.setpos('irq%d' % c, 2, 1 | c << 1); irq('irq%x' % ADDRESS[c], ADDRESS[c])
    s.setpos('back2', 2, 0xb5); s.pin('irr.end', 0x20); s.pout(0x21, 0xa8)
    return s

def planar():
    s = Script('Part 4: built-in port and modem'); uart(s, 'planar', PLANAR); uart(s, 'modem', MODEM, False); return s

def gpib():
    s = Script('Part 5: GPIB commands to itself'); s.card()
    def begin(b=0): s.reset(); s.aux(AUXRB | b); s.controller(); s.state('begin+%d' % len(s.d))
    def cmd(n, v): s.out(CDOR, v); s.us(60); s.state(n)
    for role, setup in (('listener', (0x3f, 0x20)), ('talker', (0x5f, 0x40)), ('none', (0x3f, 0x5f))):
        for v in (0x01, 0x04, 0x05, 0x08, 0x14, 0x15, 0x18, 0x19):
            n = '%s.%02x' % (role, v); begin()
            for x in setup: cmd('%s.set%02x' % (n, x), x)
            cmd(n, v); s.paged(n+'.paged'); s.aux(0x0f); s.us(30); s.state(n+'.val'); s.state(n+'.val2')
            if v in (0x05, 0x18): cmd(n+'.next', 0x61); cmd(n+'.off', 0x19)
    begin(); s.out(IMR1, 0x28); s.out(IMR2, 0); cmd('imr.mla', 0x20)                             # their interrupts
    for v in (0x08, 0x04, 0x14):
        s.out(CDOR, v); s.us(60); s.inp('imr.%02x.isr3' % v, ISR3); s.inp('imr.%02x.isr2' % v, ISR2); s.inp('imr.%02x.isr1' % v, ISR1); s.inp('imr.%02x.after' % v, ISR1)
    # a serial poll of itself: what it says about its own state
    for v in (0x00, 0x05, 0x45, 0x40, 0x4f, 0x8f):
        n = 'poll%02x' % v; begin(); s.out(SPMR, v); s.us(30); s.state(n+'.asked'); cmd(n+'.unl', 0x3f); cmd(n+'.spe', 0x18); cmd(n+'.mta', 0x40)
        s.aux(LTN); s.us(30); s.state(n+'.ltn'); s.aux(GTS); s.us(60); s.state(n+'.gts'); s.paged(n+'.paged'); s.inp(n+'.dir', DIR); s.us(60); s.state(n+'.read'); s.inp(n+'.dir2', DIR)
        s.aux(TCA); s.us(60); s.state(n+'.tca'); cmd(n+'.spd', 0x19); cmd(n+'.unt', 0x5f); s.out(SPMR, 0); s.state(n+'.end')
    # giving the control away, last, as nobody can take it
    for role, setup in (('none', ()), ('talker', (0x40,)), ('listener', (0x20,))):
        begin()
        for x in setup: cmd('tct.%s.set' % role, x)
        cmd('tct.'+role, 0x09); s.aux(0x0f); s.us(60); s.state('tct.%s.val' % role); s.paged('tct.%s.paged' % role); s.aux(SIFC); s.us(300); s.aux(CIFC); s.state('tct.%s.ifc' % role)
    s.reset(); return s

def dma():
    """DMA from and to normal memory, in bytes and in words."""
    s = Script('Part 6: GPIB and DMA'); s.card(); s.find('gpib', 0x5333)
    def own(): s.reset(); s.out(ADMR, 0xf0); s.aux(PON); s.inp('own+%d' % len(s.d), ISR1)
    def chan(addr, n, mode):
        s.pout(0x18, 0x90); s.pout(0x18, 0x20)
        for i in range(3): s.pout(0x1a, addr >> 8*i & 0xff)
        s.pout(0x18, 0x40)
        for i in range(2): s.pout(0x1a, n-1 >> 8*i & 0xff)
        s.pout(0x18, 0x70); s.pout(0x1a, mode); s.pout(0x18, 0x00); s.pout(0x1a, 0x28); s.pout(0x1a, 0x00); s.pout(0x18, 0xa0)
    def counts(n): s.b += bytes([3, CNT0, 3, CNT1]); s.got(n, 2)
    def chancount(n): s.pout(0x18, 0x50); s.b += P('<BH', 12, 0x1a)*2; s.got(n, 2); s.pout(0x18, 0xd0); s.pin(n+'.status', 0x1a)
    text = b'Mopar 1234567890'
    for n, cfg, units, mode, count in (('words', 0x01, 4, 0x45, 8), ('odd', 0x01, 4, 0x45, 7), ('bytes', 0x00, 8, 0x05, 8), ('swapped', 0x11, 4, 0x45, 8), ('short', 0x01, 2, 0x45, 8)):
        n = 'out.'+n; s.poke(text); own(); s.out(IMR2, 0x20); s.out(CFG, cfg); s.out(CMDR, RESET_FIFO); s.out(CNT0, -count & 255); s.out(CNT1, 0xff); s.state(n+'.ready')
        chan(0x4f0, units, mode); s.setpos(n+'.level', 3, 0x10); s.out(0x30, 1); s.out(CMDR, GO); s.us(300)
        for i in range(9): s.state('%s.%d' % (n, i)); counts('%s.%d.count' % (n, i)); s.inp('%s.%d.dir' % (n, i), DIR); s.us(60)
        chancount(n+'.channel'); s.setpos(n+'.off', 3, 0x1f); s.pout(0x18, 0x90); s.state(n+'.end')
    for n, cfg, units, mode, count in (('words', 0x21, 4, 0x4d, 8), ('odd', 0x21, 4, 0x4d, 7), ('bytes', 0x20, 8, 0x0d, 8)):
        n = 'in.'+n; s.poke(bytes(16)); own(); s.out(IMR2, 0x10); s.out(CFG, cfg); s.out(CMDR, RESET_FIFO); s.out(CNT0, -count & 255); s.out(CNT1, 0xff)
        chan(0x4f0, units, mode); s.setpos(n+'.level', 3, 0x10); s.out(0x30, 1); s.out(CMDR, GO); s.us(60)
        for i in range(9): s.out(CDOR, 0x61+i); s.us(60); s.state('%s.%d' % (n, i)); counts('%s.%d.count' % (n, i))
        s.peek(n+'.memory', 0x40, 0xf0, 16); s.out(CMDR, STOP); s.us(60); s.peek(n+'.memory2', 0x40, 0xf0, 16)
        chancount(n+'.channel'); s.setpos(n+'.off', 3, 0x1f); s.pout(0x18, 0x90); s.state(n+'.end')
    s.poke(bytes(16)); s.reset(); return s

if __name__ == '__main__':
    d = [f().finish('/home/claude/ia/hw9/out/CART%d.DAT' % (i+1)) for i, f in enumerate((inventory, serial, addresses, planar, gpib, dma))]
    json.dump(d, open('/home/claude/ia/hw9/CARTTEST.json', 'w'))
    for i, x in enumerate(d): print(i+1, len(x), 'results')
