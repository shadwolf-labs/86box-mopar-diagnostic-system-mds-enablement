#!/usr/bin/env python3
"""Write PART1.DAT ... for gpibtest.asm, and GPIBTEST.json that names the results.

Register names are those of the Linux driver (nec7210_registers.h and
tnt4882_registers.h)."""
import json, struct
P = struct.pack
# GPIB interface: read / write
DIR=CDOR=0x00; ISR1=IMR1=0x02; ISR2=IMR2=0x04; SPSR=SPMR=0x06; ADSR=ADMR=0x08; CPTR=AUXMR=0x0a; ADR0=ADR=0x0c; ADR1=EOSR=0x0e
# transfer chip: read / write
STS1=CFG=0x10; IMR3=0x12; CNT0=0x14; CNT1=0x16; CNT2=0x09; CNT3=0x0b; FIFOB=0x18; FIFOA=0x19; ISR3=CCR=0x1a; STS2=CMDR=0x1c; TIMER=0x1e
CR, PON, FH, SEOI, GTS, TCA, TCS, LTN, CIFC, CREN, EPP, SIFC, SREN, PAGEIN = 2, 0, 3, 6, 0x10, 0x11, 0x12, 0x13, 0x16, 0x17, 0x1d, 0x1e, 0x1f, 0x50
CLRSC, SETSC, GO, STOP, RESET_FIFO, SOFT_RESET = 2, 3, 4, 8, 0x10, 0x22
STATE = (ADSR, ISR1, ISR2, SPSR, CPTR, STS1, ISR3, STS2)
PAGED = (('CSR', 0x06), ('SASR', 0x0a), ('ISR0', 0x0c), ('LINES', 0x0e))   # after PAGEIN

class Script:
    def __init__(s, title): s.b = b''; s.d = []; s.text(title + '\r\n')
    def text(s, t): s.b += bytes([1, len(t)]) + t.encode()
    def got(s, name, n):
        assert name not in [x for x, _ in s.d], name
        s.d.append((name, n))
    def out(s, r, *v):
        for x in v: s.b += bytes([2, r, x])
    def inp(s, name, r): s.b += bytes([3, r]); s.got(name, 1)
    def outw(s, r, v): s.b += P('<BBH', 4, r, v)
    def inw(s, name, r): s.b += bytes([5, r]); s.got(name, 2)
    def dump(s, name, r, n): s.b += P('<BHH', 6, r, n); s.got(name, n)
    def ticks(s, n): s.b += bytes([7, n])
    def us(s, n): s.b += P('<BH', 8, max(2, n//15 + 2))
    def watch(s, name, r, ms, most=30): s.b += P('<BBHB', 9, r, ms*66, most); s.got(name, 'watch')
    def outwatch(s, name, r, v, w, ms, most=30): s.b += P('<BBBBHB', 10, r, v, w, ms*66, most); s.got(name, 'watch')
    def peek(s, name, seg, off, n): s.b += P('<BHHH', 11, seg, off, n); s.got(name, n)
    def pin(s, name, p): s.b += P('<BH', 12, p); s.got(name, 1)
    def pout(s, p, v): s.b += P('<BHB', 13, p, v)
    def kbd(s, name, mode): s.b += bytes([14, mode]); s.got(name, 24)
    def find(s, name, i): s.b += P('<BH', 15, i); s.got(name, 9)
    def setpos(s, name, r, v): s.b += bytes([16, r, v]); s.got(name, 1)
    def sense(s, name): s.b += bytes([17]); s.got(name, 128)
    def card(s): s.b += bytes([18]); s.got('card', 9)
    # groups
    def aux(s, *v):
        for x in v: s.out(AUXMR, x); s.us(15)
    def state(s, name):
        """status registers, in the order STATE; ISR1 and ISR2 clear themselves"""
        for r in STATE: s.b += bytes([3, r])
        s.got(name, len(STATE))
    def paged(s, name):
        for _, r in PAGED: s.out(AUXMR, PAGEIN); s.b += bytes([3, r])
        s.got(name, len(PAGED))
    def reset(s):
        """as the Linux driver starts the two chips"""
        s.out(CMDR, SOFT_RESET); s.us(1000); s.out(IMR3, 0); s.out(CMDR, STOP, RESET_FIFO)
        s.aux(CR); s.out(IMR1, 0); s.out(IMR2, 0); s.out(SPMR, 0)
        for r in (CPTR, ISR1, ISR2): s.b += bytes([3, r])
        s.d.append(('reset', 3))
        s.aux(0x70); s.out(ADMR, 0x31); s.aux(0x80, 0xa0, 0xc0, 0x25)   # clock 5 MHz: only sets delays
        s.out(ADR, 0x00, 0xe0); s.out(EOSR, 0)
    def controller(s, name=None):
        s.out(CMDR, SETSC); s.aux(PON); s.aux(SIFC); s.us(300); s.aux(CIFC)
        if name: s.state(name)
    def finish(s, path):
        b = s.b + b'\0'; b += bytes(-(len(b)+2) % 16)
        sm = sum(struct.unpack('<%dH' % (len(b)//2), b)) & 0xffff
        open(path, 'wb').write(b + P('<H', -sm & 0xffff)); return s.d

def identity():
    s = Script('Part 1: what the card is'); s.card()
    s.dump('first', 0, 0x20); s.dump('second', 0, 0x20); s.dump('rest', 0x20, 0x1e0)
    s.out(CMDR, SOFT_RESET); s.us(1000); s.dump('soft', 0, 0x20)
    s.aux(CR); s.dump('cr', 0, 0x20)
    for i in range(3): s.paged('paged%d' % i)
    s.reset(); s.dump('driver', 0, 0x20); s.paged('driver.paged')
    for r in range(0, 0x20, 2): s.inw('word%02x' % r, r)
    return s

def registers():
    s = Script('Part 2: registers'); s.card(); s.reset()
    for v in (0, 0x55, 0xaa, 0x1f, 0x20, 0x40, 0x60, 0x7f, 0x80, 0xb5, 0xe0, 0xff):
        s.out(ADR, v); s.inp('adr0.%02x' % v, ADR0); s.inp('adr1.%02x' % v, ADR1)
    s.out(ADR, 0, 0xe0)
    for v in (0x55, 0xaa, 0xbf):
        s.out(SPMR, v); s.inp('spmr.%02x' % v, SPSR)
        s.out(EOSR, v); s.inp('eosr.%02x' % v, ADR1)
    s.out(SPMR, 0); s.out(EOSR, 0)
    for r, n in ((CNT0, 'cnt0'), (CNT1, 'cnt1'), (CNT2, 'cnt2'), (CNT3, 'cnt3'), (IMR3, 'imr3'), (CCR, 'ccr'), (TIMER, 'timer')):
        for v in (0, 0x55, 0xaa, 0xff):
            s.out(r, v); s.inp('%s.%02x' % (n, v), r); s.inp('%s.%02x.isr3' % (n, v), ISR3)
        s.out(r, 0)
    for b in range(256): s.out(CFG, b); s.b += bytes([3, STS1])
    s.got('cfg', 256); s.out(CFG, 0)
    for b in range(256): s.out(IMR3, b); s.b += bytes([3, ISR3])
    s.got('imr3', 256); s.out(IMR3, 0)
    for v in (GO, STOP, GO, STOP, RESET_FIFO, 0, 1, SETSC, CLRSC, SETSC, SOFT_RESET):
        s.out(CMDR, v); s.us(30); s.state('cmdr%d.%02x' % (len(s.d), v))
    s.out(CMDR, CLRSC)
    return s

def fifo():
    s = Script('Part 3: buffer'); s.card(); s.reset()
    def st(n): s.b += bytes([3, STS1, 3, ISR3, 3, STS2]); s.got(n, 3)
    for c in (0x00, 0x01, 0x10, 0x11, 0x20, 0x21, 0x30, 0x31):
        for how in ('b', 'a', 'w'):
            n = 'cfg%02x.%s' % (c, how)
            s.out(CMDR, STOP, RESET_FIFO); s.us(15); s.out(CFG, c); st(n + '.empty')
            for i in range(20 if how == 'w' else 36):
                if how == 'w': s.outw(FIFOB, 0x8040 + 0x0101*i)
                else: s.out(FIFOB if how == 'b' else FIFOA, 0x40 + i)
                st('%s.w%d' % (n, i))
            for i in range(19):
                if how == 'w': s.inw('%s.d%d' % (n, i), FIFOB)
                else: s.inp('%s.d%d' % (n, i), FIFOB if how == 'b' else FIFOA)
                st('%s.r%d' % (n, i))
    s.out(CMDR, STOP, RESET_FIFO); s.out(CFG, 0)
    return s

def bus():
    s = Script('Part 4: GPIB, nothing connected'); s.card(); s.reset(); s.state('start')
    for m in (0x00, 0x01, 0x02, 0x03, 0x30, 0x31, 0x40, 0x70, 0x71, 0x80, 0xb0, 0xb1, 0xc0, 0xf0):
        s.reset(); s.out(ADMR, m); s.aux(PON); s.us(60); s.state('admr%02x' % m); s.paged('admr%02x.paged' % m); s.state('admr%02x.again' % m)
    # become controller step by step
    for sc in (CLRSC, SETSC):
        n = 'sc%d.' % (sc & 1); s.reset(); s.out(CMDR, sc); s.aux(PON); s.state(n + 'on'); s.paged(n + 'on.paged')
        s.outwatch(n + 'sifc.adsr', AUXMR, SIFC, ADSR, 2); s.state(n + 'sifc'); s.paged(n + 'sifc.paged')
        s.outwatch(n + 'cifc.isr2', AUXMR, CIFC, ISR2, 2); s.state(n + 'cifc'); s.paged(n + 'cifc.paged')
        for a, v in (('sren', SREN), ('gts', GTS), ('tca', TCA), ('gts2', GTS), ('tcs', TCS), ('epp', EPP), ('tca2', TCA), ('cren', CREN)):
            s.aux(v); s.us(60); s.state(n + a); s.paged(n + a + '.paged')
    # commands and data without anybody to take them
    for r, n in ((ISR1, 'isr1'), (ISR2, 'isr2'), (ADSR, 'adsr')):
        s.reset(); s.controller('cmd.' + n + '.start')
        s.outwatch('cmd.' + n, CDOR, 0x3f, r, 20); s.state('cmd.' + n + '.end'); s.paged('cmd.' + n + '.lines')
        s.outwatch('cmd2.' + n, CDOR, 0x5f, r, 20); s.state('cmd2.' + n + '.end')
        s.reset(); s.out(ADMR, 0xb0); s.aux(PON); s.state('talk.' + n + '.start')
        s.outwatch('talk.' + n, CDOR, 0x41, r, 20); s.state('talk.' + n + '.end'); s.paged('talk.' + n + '.lines')
    # the card as its own listener: every combination that could work
    def own(n):
        for i, v in enumerate((0x41, 0x42, 0x00, 0xff, 0x0a)):
            s.state('%s.%d.before' % (n, i)); s.outwatch('%s.%d' % (n, i), CDOR, v, ISR1, 3)
            s.paged('%s.%d.lines' % (n, i)); s.inp('%s.%d.dir' % (n, i), DIR); s.us(60); s.state('%s.%d.after' % (n, i))
            s.aux(FH)
    s.reset(); s.out(ADMR, 0xf0); s.aux(PON); own('tonlon')
    s.reset(); s.controller(); s.aux(LTN); own('cic.ltn')                     # commands, listening
    s.reset(); s.controller(); s.aux(LTN); s.out(ADMR, 0xb0); s.aux(GTS); s.us(60); own('cic.ton')
    s.reset(); s.controller(); s.out(ADMR, 0xf0); s.aux(GTS); s.us(60); own('cic.tonlon')
    s.reset(); s.controller(); s.out(CDOR, 0x40); s.us(60); s.state('mta'); s.out(CDOR, 0x20); s.us(60); s.state('mla'); s.aux(GTS); s.us(60); own('cic.addressed')
    # interrupt enables: which events reach the transfer chip (TLCI)
    s.reset(); s.controller(); s.out(IMR3, 2); s.out(IMR2, 0x08); s.us(60); s.inp('tlci.co', ISR3); s.state('tlci.co.state')
    s.out(IMR1, 0x04); s.out(CDOR, 0x3f); s.us(1000); s.inp('tlci.err', ISR3); s.state('tlci.err.state')
    s.reset(); s.aux(CREN, CIFC); s.out(CMDR, CLRSC)
    return s

def transfers():
    s = Script('Part 5: transfers'); s.card()
    def count(n):
        n &= 0xffffffff
        for r in (CNT0, CNT1, CNT2, CNT3): s.out(r, n & 0xff); n >>= 8
    def counts(name):
        for r in (CNT0, CNT1, CNT2, CNT3): s.b += bytes([3, r])
        s.got(name, 4)
    def run(n, cfg, imr2, cnt, data, setup, ccr=None):
        s.reset(); setup(); s.out(IMR2, imr2); s.out(CFG, cfg); s.out(CMDR, RESET_FIFO); s.us(15); count(-cnt)
        if ccr is not None: s.out(CCR, ccr)
        s.state(n + '.ready')
        for i in range(0, len(data), 2):
            if cfg & 1: s.outw(FIFOB, data[i] | data[i+1] << 8)
            else: s.out(FIFOB, data[i], data[i+1])
        s.state(n + '.filled'); s.outwatch(n + '.go', CMDR, GO, ISR3, 5); s.state(n + '.going'); s.paged(n + '.lines'); counts(n + '.count')
        s.us(2000); s.state(n + '.later')
        for i in range(4): s.inp('%s.dir%d' % (n, i), DIR); s.aux(FH); s.us(30); s.state('%s.dir%d.state' % (n, i))
        s.out(CMDR, STOP); s.us(30); s.state(n + '.stopped'); counts(n + '.count2')
        for i in range(4): s.inw('%s.left%d' % (n, i), FIFOB)
        s.out(IMR2, 0); s.out(CMDR, RESET_FIFO)
    ton = lambda: (s.out(ADMR, 0xb0), s.aux(PON)); lon = lambda: (s.out(ADMR, 0x70), s.aux(PON)); both = lambda: (s.out(ADMR, 0xf0), s.aux(PON))
    cic = lambda: s.controller(); cicown = lambda: (s.controller(), s.aux(LTN))
    text = b'ABCDEFGH'
    run('talk8', 0x00, 0x20, 8, text, ton); run('talk16', 0x01, 0x20, 8, text, ton); run('talk16.cc', 0x09, 0x20, 8, text, ton, SEOI)
    run('listen8', 0x20, 0x10, 8, b'', lon); run('listen16', 0x21, 0x10, 8, b'', lon); run('listen16.cc', 0x29, 0x10, 8, b'', lon, 0x81)
    run('own16', 0x01, 0x20, 8, text, both); run('own8', 0x00, 0x20, 8, text, both)
    run('cmd', 0x81, 0x20, 4, b'\x3f\x5f\x40\x20', cic); run('cmd.own', 0x81, 0x20, 4, b'\x3f\x5f\x40\x20', cicown); run('cmd.data', 0x01, 0x20, 4, b'\x3f\x5f\x40\x20', cicown)
    run('short', 0x01, 0x20, 2, text, both); run('halt', 0x41, 0x20, 8, text, both)
    s.reset(); s.out(CMDR, CLRSC); s.state('end')
    return s

def computer():
    s = Script('Part 6: serial card, VGA, keyboard'); s.peek('bda', 0x40, 0, 0x100)
    for p in (0x61, 0x91, 0x92, 0x94): s.pin('port%02x' % p, p)
    s.pin('3c2', 0x3c2); s.pin('3cc', 0x3cc); s.sense('sense')
    # connector 2 of the Dual Async Adapter/A: does bit 7 of POS register 2 switch it on?
    s.find('serial', 0xeeff); 
    def ports(n):
        for a, p in (('s3', 0x3220), ('s4', 0x3228)):
            for v in (0x55, 0xaa): s.pout(p+7, v); s.pin('%s.%s.%02x' % (n, a, v), p+7)
            for r in (2, 3, 4, 5, 6): s.pin('%s.%s.r%d' % (n, a, r), p+r)
    ports('as set')
    for v in (0xb5, 0x35, 0x34, 0xb4, 0xb5): s.setpos('pos2.%02x.%d' % (v, len(s.d)), 2, v); ports('%02x.%d' % (v, len(s.d)))
    for a, p in (('s3', 0x3220), ('s4', 0x3228)):
        s.pout(p+2, 1); s.pin('fifo.' + a, p+2); s.pout(p+2, 0)
    # keyboard: 0 = plain reset, 1 = switched off while it tests itself, 3 = and
    # the controller tests itself meanwhile
    for i, m in enumerate((0, 1, 3, 0, 1, 3)): s.kbd('kbd%d.%d' % (i, m), m)
    return s

if __name__ == '__main__':
    d = [f().finish('out/PART%d.DAT' % (i+1)) for i, f in enumerate((identity, registers, fifo, bus, transfers, computer))]
    json.dump(d, open('GPIBTEST.json', 'w'))
    for i, x in enumerate(d): print(i+1, len(x), 'results', sum(n for _, n in x if n != 'watch'), 'bytes')
