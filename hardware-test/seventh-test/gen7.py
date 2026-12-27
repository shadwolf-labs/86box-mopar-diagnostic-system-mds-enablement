#!/usr/bin/env python3
"""Write PART1.DAT ... for gpibtst2.asm: what the first GPIB test did not reach.
Uses the names and commands of gen6.py."""
import json, sys
sys.path.insert(0, '/home/claude/ia/hw6')
from gen6 import *
AUXRA, AUXRB = 0x80, 0xa0
def own(s):   # talker and listener at once
    s.reset(); s.out(ADMR, 0xf0); s.aux(PON); s.inp('own+%d' % len(s.d), ISR1)
def send(s, n, v, reads=2):
    s.out(CDOR, v); s.us(60); s.state(n); s.paged(n + '.paged')
    for i in range(reads): s.inp('%s.dir%d' % (n, i), DIR); s.us(60); s.state('%s.after%d' % (n, i))

def message():
    s = Script('Part 1: end of message, holding off'); s.card()
    for a in (0x00, 0x04, 0x08, 0x0c, 0x14, 0x1c):          # end-of-string byte: receive, send, 8 bits
        own(s); s.out(EOSR, 0x0a); s.aux(AUXRA | a)
        for v in (0x41, 0x0a, 0x8a): send(s, 'eos%02x.%02x' % (a, v), v, 1)
    own(s); send(s, 'seoi.no', 0x41, 1); s.aux(SEOI); send(s, 'seoi', 0x42, 1); send(s, 'seoi.next', 0x43, 1)
    own(s); s.out(CDOR, 0x41); s.us(60); s.aux(SEOI); s.out(CDOR, 0x42); s.us(60); s.state('late'); s.paged('late.paged')
    for i in range(3): s.inp('late.dir%d' % i, DIR); s.us(60); s.state('late.after%d' % i)
    for a in (1, 2, 3):                                     # hold off: every byte, at the end, continuous
        own(s); s.aux(AUXRA | a)
        send(s, 'hold%d.a' % a, 0x41, 1); s.paged('hold%d.a.held' % a); send(s, 'hold%d.b' % a, 0x42, 1)
        s.aux(FH); s.us(60); s.state('hold%d.fh' % a); s.paged('hold%d.fh.paged' % a); s.inp('hold%d.fh.dir' % a, DIR); s.us(60); s.state('hold%d.fh.after' % a)
        s.aux(FH); s.us(60); s.aux(SEOI); send(s, 'hold%d.end' % a, 0x43, 1); s.paged('hold%d.end.held' % a); send(s, 'hold%d.next' % a, 0x44, 1); s.aux(FH); s.us(60); s.state('hold%d.last' % a)
    own(s); s.aux(0x51); s.us(60); s.paged('hldi'); send(s, 'hldi.a', 0x41, 1); s.aux(FH); s.us(60); s.state('hldi.fh')
    own(s); s.out(CDOR, 0x41); s.us(60); s.inp('dirfirst', DIR); s.state('dirfirst.state')     # does DIR clear DI?
    own(s); s.out(IMR1, 0x13); s.aux(SEOI); s.out(CDOR, 0x41); s.us(60)                         # interrupt bits
    for i in range(3): s.inp('int.isr3.%d' % i, ISR3)
    s.state('int.a'); s.inp('int.dir', DIR); s.state('int.b')
    return s

def commands():
    s = Script('Part 2: commands to itself'); s.card()
    def begin(b=0):
        s.reset(); s.aux(AUXRB | b); s.controller(); s.state('begin+%d' % len(s.d))
    def cmd(n, v): s.out(CDOR, v); s.us(60); s.state(n)
    for b in (0, 1):
        begin(b)
        for v in list(range(0, 0x20)):
            cmd('b%d.%02x' % (b, v), v); s.aux(0x0f); s.us(30); s.state('b%d.%02x.val' % (b, v))
        cmd('b%d.mla' % b, 0x20)
        for v in list(range(0, 0x20)):
            cmd('b%d.l%02x' % (b, v), v); s.aux(0x0f); s.us(30); s.state('b%d.l%02x.val' % (b, v))
        cmd('b%d.unl' % b, 0x3f)
    begin(1); s.out(CDOR, 0x03); s.us(60); s.state('hold.03'); s.paged('hold.03.paged'); s.out(CDOR, 0x41); s.us(60); s.state('hold.next'); s.aux(7); s.us(30); s.state('hold.nval')
    begin(); s.aux(SREN); s.us(30); s.state('ren')                                              # remote and local
    for n, v in (('mla', 0x20), ('llo', 0x11), ('gtl', 0x01), ('mla2', 0x20), ('mta', 0x40), ('ota', 0x45), ('unt', 0x5f), ('unl', 0x3f)): cmd('ren.' + n, v)
    s.aux(5); s.state('rtl'); s.aux(CREN); s.us(30); s.state('cren')
    for m in (1, 2, 3):                                                                         # two addresses, second address
        begin(); s.out(ADMR, 0x30 | m); s.out(ADR, 0x02, 0x92)
        for i, v in enumerate((0x22, 0x72, 0x3f, 0x32, 0x3f, 0x42, 0x72, 0x43, 0x42, 0x6d, 0x5f, 0x52, 0x5f, 0x22, 0x62)):
            cmd('mode%d.%d.%02x' % (m, i, v), v)
            if m == 3 and v >= 0x60: s.aux(0x0f if i != 6 else 7); s.us(30); s.state('mode%d.%d.val' % (m, i))
    begin(); s.aux(EPP); s.us(60); s.state('epp'); s.paged('epp.paged')                         # parallel poll, own answer
    s.aux(0x68, 0x09, EPP); s.us(60); s.state('epp.own'); s.aux(1, EPP); s.us(60); s.state('epp.clear')
    begin(); s.aux(LTN, GTS); s.us(30); s.state('tcs.0'); s.aux(TCS); s.us(60); s.state('tcs.1'); s.paged('tcs.paged')
    begin(); s.aux(LTN); s.out(ADMR, 0xb0); s.aux(GTS); s.us(30); s.out(CDOR, 0x41); s.us(60); s.aux(TCS); s.us(60); s.state('tcs.held'); s.inp('tcs.dir', DIR); s.us(60); s.state('tcs.after')
    begin(); s.out(SPMR, 0x40); s.us(30); s.state('rsv'); s.paged('rsv.paged'); s.out(SPMR, 0)
    return s

def turbo():
    s = Script('Part 3: transfers to itself, commands'); s.card()
    def count(n): n &= 0xffff; s.out(CNT0, n & 0xff); s.out(CNT1, n >> 8)
    def counts(n): s.b += bytes([3, CNT0, 3, CNT1]); s.got(n, 2)
    for cfg, ccr in ((0x01, None), (0x11, None), (0x09, SEOI), (0x00, None), (0x08, SEOI)):
        n = 'out%02x' % cfg; own(s); s.out(IMR2, 0x20); s.out(CFG, cfg); s.out(CMDR, RESET_FIFO); count(-5)
        if ccr is not None: s.out(CCR, ccr)
        for i in range(0, 8, 2):
            if cfg & 1: s.outw(FIFOB, 0x4241 + 0x0202*(i//2))
            else: s.out(FIFOB, 0x41+i, 0x42+i)
        s.out(CMDR, GO); s.us(60)
        for i in range(7): s.state('%s.%d' % (n, i)); counts('%s.%d.count' % (n, i)); s.inp('%s.%d.dir' % (n, i), DIR); s.us(60)
        s.state(n + '.end')
    for cfg, ccr in ((0x21, None), (0x31, None), (0x20, None), (0x29, 0x81), (0x61, None)):     # receive its own bytes
        n = 'in%02x' % cfg; own(s); s.out(IMR2, 0x10); s.out(CFG, cfg); s.out(CMDR, RESET_FIFO); count(-5)
        if ccr is not None: s.out(CCR, ccr)
        s.out(CMDR, GO); s.us(30)
        for i in range(7): s.out(CDOR, 0x61+i); s.us(60); s.state('%s.%d' % (n, i)); counts('%s.%d.count' % (n, i))
        s.paged(n + '.paged'); s.out(CMDR, STOP); s.us(30); s.state(n + '.stop')
        for i in range(3): s.inw('%s.data%d' % (n, i), FIFOB); s.state('%s.data%d.state' % (n, i))
        s.inp(n + '.dir', DIR)
    for imr2 in (0x08, 0x28, 0x00, 0x20):                                                       # commands as GPIBCOMM sends them
        n = 'cmd%02x' % imr2; s.reset(); s.controller(); s.out(CMDR, RESET_FIFO); s.out(CFG, 0x81); count(-6); s.out(CMDR, GO); s.out(IMR1, 0); s.out(IMR2, imr2)
        s.outw(FIFOB, 0x5f3f); s.outw(FIFOB, 0x2040); s.outw(FIFOB, 0x3f5f); s.us(300)
        for i in range(3): s.inp('%s.isr3.%d' % (n, i), ISR3)
        counts(n + '.count'); s.state(n); s.us(100); s.state(n + '.later'); counts(n + '.count2'); s.out(CMDR, STOP); s.out(IMR2, 0)
    for g in (0, 1):                                                                            # 30h, and an empty transfer
        s.reset(); s.out(0x30, g); s.inp('30h.%d' % g, 0x30); s.out(0x32, g); s.inp('32h.%d' % g, 0x32); s.out(0x34, g); s.inp('34h.%d' % g, 0x34)
    s.reset(); s.out(CMDR, CLRSC)
    return s

def interrupts():
    """The interrupt controller shows a request that it does not pass on, as the
    line is masked there."""
    s = Script('Part 4: interrupt'); s.card(); s.find('gpib', 0x5333); s.reset()
    s.pin('mask', 0x21); s.pout(0x21, 0xbc | 0x08)                # timer, keyboard and diskette stay on
    s.pout(0x20, 0x0a); s.pin('irr.0', 0x20)
    s.setpos('pos3.int3', 3, 0x5f)
    for g in (0, 1, 0):
        k = len(s.d); s.out(0x30, g)
        s.pin('irr.%d.off' % k, 0x20); s.out(IMR3, 0x10); s.us(30); s.pin('irr.%d.on' % k, 0x20); s.inp('irr.%d.isr3' % k, ISR3)
        s.out(IMR3, 0); s.us(30); s.pin('irr.%d.off2' % k, 0x20)
    s.setpos('pos3.none', 3, 0x1f); s.pin('irr.end', 0x20); s.pout(0x21, 0xa8)
    return s

def keyboard():
    s = Script('Part 5: keyboard')
    for i, m in enumerate((0, 5, 7, 1, 3, 5, 7)): s.kbd('kbd%d.%d' % (i, m), m)
    return s

def dma():
    """DMA channel 0, from the BIOS ROM to the card, and from the card to the 16
    bytes at 0040:00F0 that IBM reserved for programs to use freely."""
    s = Script('Part 6: DMA'); s.card(); s.find('gpib', 0x5333); s.peek('rom', 0xf000, 0xe008, 16)
    def chan(n, addr, words, mode):
        s.pout(0x18, 0x90)
        s.pout(0x18, 0x20)
        for i in range(3): s.pout(0x1a, addr >> 8*i & 0xff)
        s.pout(0x18, 0x40)
        for i in range(2): s.pout(0x1a, words-1 >> 8*i & 0xff)
        s.pout(0x18, 0x70); s.pout(0x1a, mode)
        s.pout(0x18, 0x00); s.pout(0x1a, 0x28); s.pout(0x1a, 0x00); s.pout(0x18, 0xa0)
    own(s); s.out(IMR2, 0x20); s.out(CFG, 0x01); s.out(CMDR, RESET_FIFO); s.out(CNT0, 0xf8); s.out(CNT1, 0xff); s.state('out.ready')
    chan('out', 0xfe008, 4, 0x45); s.setpos('level0', 3, 0x10); s.out(0x30, 1); s.out(CMDR, GO); s.us(300)
    for i in range(8): s.state('out.%d' % i); s.inp('out.%d.dir' % i, DIR); s.us(60)
    s.state('out.end'); s.setpos('level.off', 3, 0x1f); s.pout(0x18, 0x90)
    s.peek('before', 0x40, 0xf0, 16)
    own(s); s.out(IMR2, 0x10); s.out(CFG, 0x21); s.out(CMDR, RESET_FIFO); s.out(CNT0, 0xf8); s.out(CNT1, 0xff)
    chan('in', 0x4f0, 4, 0x4d); s.setpos('level0b', 3, 0x10); s.out(0x30, 1); s.out(CMDR, GO); s.us(60)
    for i in range(8): s.out(CDOR, 0x61+i); s.us(60); s.state('in.%d' % i)
    s.setpos('level.off2', 3, 0x1f); s.pout(0x18, 0x90); s.state('in.end'); s.peek('after', 0x40, 0xf0, 16)
    s.reset()
    return s

if __name__ == '__main__':
    d = [f().finish('/home/claude/ia/hw7/out/PART%d.DAT' % (i+1)) for i, f in enumerate((message, commands, turbo, interrupts, keyboard, dma))]
    json.dump(d, open('/home/claude/ia/hw7/GPIBTST2.json', 'w'))
    for i, x in enumerate(d): print(i+1, len(x), 'results')
