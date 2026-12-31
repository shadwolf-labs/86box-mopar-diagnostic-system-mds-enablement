#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst11.asm, and IATST11.json describing the results.

What is still unknown after the test of 29 December:
 1  measurements that are known to be safe
 2  the unexplained calculations, one instruction at a time
 3  pictures: the checksum of many colors
 4  the PC's registers that no software uses
 5  the processor's ports that were not written yet; one of the first froze the PC
 6  puts the normal picture back
Every step has a number.  If one freezes the PC, the next start goes on after it.
None of IBM's code is in parts 1 to 5."""
import json, random, sys, os, io, contextlib
sys.path[:0] = ['/home/claude/ia/hw13', '/home/claude/ia/hw12', '/home/claude/ia/hw11', '/home/claude/ia/hw10', '/home/claude/ia/hw8']
import gen10, gen12, gen3, gen, gen8, gen5
from gen10 import start, NOP, M, OUT, IN, LOCAL, CODE, Asm, P, SCRATCH, program, case, VRAM
from gen12 import loop, watch, trace, masks, ports, PALETTE, sweep
GUARDS = []
def step(s, name, fn):
    """one numbered step"""
    n = len(GUARDS)+1
    keep, res, cnt = s.b, s.res, s.n
    s.b = type(keep)(); s.res = []; s.pending = b''; s.mark = 0
    fn(); body = bytes(s.b); mine = s.res
    s.b = keep; s.b += P('<BHH', 39, n, len(body))+body; s.res = res; s.mark = len(s.b)
    GUARDS.append((name, mine))
def port(s, name, op, p, v=0):
    s.b += P('<BBHH', 40, op, p, v)
    if op & 1: s.got(name, 2)
def dac(s, name, r, w, n): s.b += P('<BHHH', 41, r, w, n); s.got(name, n)
def begin(text): s = start(text); s.programs = False; masks(s, 1); s.mark = len(s.b); return s
def pulse(s): s.out(0x1e, 1); s.delay(0); s.out(0x1e, 0)

def part_safe():
    s = begin('Part 1: measurements')
    def f():
        for r, w in ((0, 0xffff), (0, 0), (5, 0xffff), (5, 0), (0, 5), (5, 5), (255, 0)): dac(s, 'dac.%x.%x' % (r, w), r, w, 48)
        dac(s, 'dac.all', 0, 0, 768)
    step(s, 'dac', f)
    def f():
        for p in range(0, 0x80): port(s, 'gpib.in%02x' % p, 1, 0x0e00+p) if p >= 0x20 and p & 0x20 else None
        for p in (0x30, 0x32, 0x34): port(s, 'gpib.inw%02x' % p, 3, 0x0e00+p)
    step(s, 'gpib.read', f)
    for p in (0x30, 0x32, 0x34):
        def f():
            for v in (0, 0xff, 0x55, 0x80, 1):
                port(s, '', 0, 0x0e00+p, v)
                for q in (0x30, 0x32, 0x34): port(s, 'gpib.w%02x.%02x.r%02x' % (p, v, q), 1, 0x0e00+q)
        step(s, 'gpib.write%02x' % p, f)
    # what switches card memory on after a reset
    data = bytes(range(0x31, 0x41))
    for r, vals in ((0x26, (0, 1, 2, 4, 5, 6, 7, 8, 0x10, 0x80, 0x100, 3)), (0x24, (0, 2, 0x80, 0x83, 0x86, 0x8a, 0x92, 0xa2, 0xc2, 0xffff, 0x82))):
        def f():
            s.out(0x0c, 0x0c); s.waitctl('mem%02x.halt' % r)
            for v in vals:
                pulse(s); s.out(0x24, 0x82); s.out(0x26, 3); s.write(LOCAL, 0x60000, data); s.write(LOCAL, 0x60010, bytes(16)); pulse(s)
                if r == 0x26: s.out(0x24, 0x82)
                else: s.out(0x24, v)
                s.out(0x26, v if r == 0x26 else 3)
                n = 'mem%02x.%x' % (r, v); s.dump(n+'.r', LOCAL, 0x60000, 16); s.write(LOCAL, 0x60010, data); s.dump(n+'.w', LOCAL, 0x60010, 16)
                s.out(0x24, 0x82); s.out(0x26, 3); s.dump(n+'.after', LOCAL, 0x60000, 32)
        step(s, 'mem%02x' % r, f)
    # division: what stops the processor, and what lets it go on
    s.programs = True
    Z = {'zero': (0, 7, 7), 'zero0': (0, 0, 0), 'fits': (3, 0, 100), 'toolarge': (1, 5, 5), 'most': (0xffffffff, 0x80000000, 0)}
    for h in (0x21, 0x25, 0x29, 0x2d):
        for n, (d, hi, lo) in Z.items():
            for en in (4, 0) if n.startswith('zero') else (4,):
                def f():
                    code = loop(lambda a: a.movi(1, d).movi(2, hi).movi(3, lo)(h << 8 | 0x21).inp(4, 8).st(4, OUT+4).inp(4, 9).st(4, OUT+8))
                    s.fill(LOCAL, OUT, 16, 0); s.write(CODE, 0, code); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
                    nm = 'div%02x.%s.%d' % (h, n, en)
                    gen3.reset(s, nm); gen3.reload(s); s.b += data
                    s.out(0x0a, 0); s.out(8, 0xffff); s.out(0x0a, en); s.out(0x0c, 8)
                    def look(k): s.inp(nm+'.%s.08' % k, 8); s.inp(nm+'.%s.0c' % k, 0x0c); s.inp(nm+'.%s.10' % k, 0x10); watch(s, nm+'.%s.watch' % k, 1); s.dump(nm+'.%s.out' % k, LOCAL, OUT, 16)
                    look('run'); s.out(8, 4); look('ack'); s.out(0x0c, 8); look('go'); s.out(0x0c, 8); look('go2'); s.out(8, 4); s.out(0x0c, 8); look('both')
                    s.out(0x0a, 0); look('en0'); s.out(0x0c, 8); look('en0go'); s.out(0x0c, 0x0c); s.waitctl(nm+'.end', 1); s.out(8, 0xffff)
                step(s, 'div%02x.%s.%d' % (h, n, en), f)
    # the signals 10 to 15 with each bit of the display control register
    def sampler(a):
        a.movi(8, OUT).movi(3, 0)
        for c in range(10, 16):
            a.movi(3, 0).movi(0, 3999).out(0x0d, 0)
            a(0xe000 | c << 8 | 1)(0x0013)(0xbffd)              # if condition c: r3 += 1
            a(0x6d38)
    for base in (0xc0, 0x20c0):
        for b in [None]+list(range(16)):
            v = base ^ (0 if b is None else 1 << b)
            def f(): case(s, 'cond.%x' % v, program(lambda a: (a.movi(0, 0xf).out(0x14, 0).movi(0, v).out(0x15, 0), sampler(a))), b'', 24, 3)
            step(s, 'cond.%x' % v, f)
    # 1-bit pixels with the mixes whose rule is not known, on random pictures
    R = random.Random(13)
    for m in (17, 18, 19, 21, 22, 23, 25, 26, 29, 30, 31):
        for k in range(4):
            src, dst = (bytes(R.randrange(256) for _ in range(64)) for _ in range(2)); V = VRAM << 3
            def f():
                nm = 'bit.%d.%d' % (m, k)
                sets = {0x4b: 0xc03, 0x4f: 0xc03, 0x4a: 512, 0x4e: 512, 0x41: m, 0x43: m, 0x44: M, 0x45: 0, 0x51: 0, 0x48: V+512*4, 0x4c: V+512*8, 0x46: 0, 0x40: 0, 0x42: 0}
                def body(a):
                    for r, v in sets.items(): a.movi(0, v).out(r, 0)
                    a.movi(0, 511)(NOP, NOP).out(0x7d, 0).out(0x79, 0).inp(0, 0x48).st(0, OUT)
                s.write(CODE, 0, program(body)); s.write(LOCAL, VRAM+64*4, dst); s.write(LOCAL, VRAM+64*8, src); gen.run(s, nm); s.dump(nm+'.dst', LOCAL, VRAM+64*4, 64)
            step(s, 'bit.%d.%d' % (m, k), f)
    s.text('\r\n'); return s

def part_single():
    s = begin('Part 2: one instruction at a time'); s.programs = True
    g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(open('/home/claude/ia/hw10/seq.py').read(), g)
    LOG = g['LOG']
    for k, j in ((21, 1), (39, 1), (47, 1), (52, 3), (66, 3)):
        vals, ops = LOG[k*4+j]
        for part in range(0, len(ops), 10):
            def f():
                for n in range(part+1, min(part+11, len(ops)+1)):
                    def body(a):
                        for q in range(0, 0x40, 4): a.movi(0, 0x01234567*(q+1) & M).st(0, SCRATCH+q)
                        for r, v in vals.items(): a.movi(r, v)
                        a.movi(6, SCRATCH).movi(7, SCRATCH+0x20).movi(0, 0).out(8, 0).out(9, 0)
                        for w in ops[:n]: a(*w)
                        a(NOP, NOP, NOP)
                        for i, r in enumerate(list(vals)+[6, 7]): a.st(r, OUT+4*i)
                        a.inp(0, 8).st(0, OUT+36).inp(0, 9).st(0, OUT+40)
                        for q in range(0, 0x40, 4): a.ld(0, SCRATCH+q).st(0, OUT+48+q)
                    case(s, 'one.%d.%d.%d' % (k, j, n), program(body), b'', 112, 2)
            step(s, 'one.%d.%d.%d' % (k, j, part), f)
    s.text('\r\n'); return s

def part_pictures():
    s = begin('Part 3: pictures. The screen shows patterns.')
    W = 656; H = 496; pages = (W*H+4095)//4096
    R = random.Random(4)
    many = [tuple(R.randrange(256) for _ in range(3)) for _ in range(256)]
    PAL = {'gray': lambda i: (i, i, i), 'red': lambda i: (i, 0, 0), 'green': lambda i: (0, i, 0), 'blue': lambda i: (0, 0, i), 'many': lambda i: many[i], 'two': lambda i: (255, 255, 255) if i & 1 else (0, 0, 0), 'inv': lambda i: (255-i,)*3}
    def setup(pal):
        gen3.registers(s, 'display'); s.out(0x26, 3); s.out(0x24, 0x82)
        gen5.display(s, gen5.ROMMODE, 0x27, 0x47, 0); gen5.palette(s, PAL[pal]); gen5.spd(s, 2, 0); gen5.spd(s, 3, 0)
    def fill(v):
        for p in range(pages+2): s.fill(0x41, p << 12, 0x1000, v)
    row = bytes(R.randrange(256) for _ in range(W)); block = bytes(R.randrange(256) for _ in range(4096))
    for pal in PAL:
        def f():
            setup(pal); fill(0); gen8.signature(s, 'pic.%s.zero' % pal)
            for n in (2, 4, 16, 64, 256, 656): s.write(0x41, 495*W, row[:n]+bytes(W-n)); gen8.signature(s, 'pic.%s.left%d' % (pal, n)); s.write(0x41, 495*W, bytes(W-n)+row[:n]); gen8.signature(s, 'pic.%s.right%d' % (pal, n))
            s.write(0x41, 495*W, bytes(W)); s.write(0x41, 0x28000, block); gen8.signature(s, 'pic.%s.block' % pal)
            for p in range(pages+2): s.write(0x41, p << 12, block[:0x400]) if p % 8 == 0 else None
            gen8.signature(s, 'pic.%s.blocks' % pal); gen8.signature(s, 'pic.%s.blocks2' % pal)
        step(s, 'pic.%s' % pal, f)
    def f():
        setup('gray')
        for v in (1, 0x55, 0xaa, 0x33, 0x0f, 0xf0, 0xff): fill(v); gen8.signature(s, 'pic.full.%02x' % v)
    step(s, 'pic.full', f)
    # which control bits put the card's own picture on the screen: the checksum tells
    def f():
        setup('gray'); fill(0x55)
        for v in (0x28c0, 0x20c0, 0x18c0, 0x10c0, 0x08c0, 0x00c0, 0x1800, 0x1000, 0x2000, 0x3000, 0x0000): s.out(0x28, 0x0f); s.out(0x2a, v); gen8.signature(s, 'own.%x' % v)
        s.out(0x28, 0x0f); s.out(0x2a, 0x28c0)
    step(s, 'own', f)
    s.text('\r\n'); return s

def part_host():
    """registers of the PC side: write one, look at everything"""
    s = begin('Part 4: registers of the PC'); s.programs = True
    count = loop(lambda a: a.inp(4, 0).st(4, OUT+4).inp(4, 0x0a).st(4, OUT+8).inp(4, 0x0b).st(4, OUT+12), 0)
    def run(nm, todo):
        s.fill(LOCAL, OUT, 16, 0); s.write(CODE, 0, count); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
        gen3.reset(s, nm); gen3.reload(s); s.b += data; s.out(0x0a, 0); s.out(8, 0xffff); s.out(0x0a, 7); s.out(0x0c, 8); s.delay(1)
        def look(k):
            for r in list(range(0, 0x20, 2))+[0x24, 0x26, 0x28, 0x2c, 0x2e]+list(range(0x30, 0x80, 2)): s.inp('%s.%s.%02x' % (nm, k, r), r)
            s.dump('%s.%s.out' % (nm, k), LOCAL, OUT, 16)
        look('start'); todo(look); s.out(0x0a, 0); s.out(0x0c, 0x0c); s.waitctl(nm+'.end', 1); s.out(8, 0xffff)
    step(s, 'host.none', lambda: run('host.none', lambda look: None))
    for b in range(16):
        def todo(look): s.out(0x0e, 1 << b); look('set'); s.out(0x0e, 0); look('clear')
        step(s, 'host.0e.%d' % b, lambda: run('host.0e.%d' % b, todo))
    def todo(look):
        for v in (1, 2, 4, 8, 0x0f, 0xf0, 0x1234): s.out(0x10, v); look('a%x' % v); s.out(0x12, v); look('b%x' % v)
        s.out(0x10, 0); s.out(0x12, 0); look('zero')
    step(s, 'host.addr', lambda: run('host.addr', todo))
    for r in [0x14, 0x16, 0x18, 0x1a, 0x1c, 0x2c, 0x2e]+list(range(0x30, 0x80, 2)):
        def todo(look):
            for v in (0x5555, 0xaaaa, 0): s.out(r, v); look('%x' % v)
        step(s, 'host.%02x' % r, lambda: run('host.%02x' % r, todo))
    s.text('\r\n'); return s

def part_ports():
    s = begin('Part 5: ports of the processor'); s.programs = True
    step(s, 'in6f', lambda: sweep(s, 'in6f.0', loop(lambda a: a.inp(4, 0x6f), 0)))
    known = (0, 5, 6, 7, 0x0c, 0x0d, 0x10, 0x11, 0x14, 0x15)
    first = [r for r in range(0x40, 0x60)]+[r for r in range(0x0a, 0x20) if r not in known]+[8, 9, 0x20]+list(range(0x21, 0x40))
    for r in first+[1, 2, 3, 4]:
        def f():
            for v in (0, 1, 4, 0x80000000, 0x00040000, 0x55555555, M):
                def body(a): a.movi(4, v).out(r, 4).inp(4, r).st(4, OUT+4)
                nm = 'out%02x.%x' % (r, v); sweep(s, nm, loop(body)); s.dump(nm+'.back', LOCAL, OUT+4, 4)
        step(s, 'out%02x' % r, f)
    def f():
        for v in (1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x10000, 0x40000, 0x80000000): sweep(s, 'out0c.%x' % v, loop(lambda a: a.movi(4, v).out(0x0c, 4)))
    step(s, 'out0c', f)
    for v in range(8):
        # does the watch also see card memory, or the PC's?
        def f():
            sweep(s, 'watch7.%x' % v, loop(lambda a: a.movi(4, v).out(7, 4).inp(4, 0).st(4, OUT+4)))
            for nm, lo in (('local', OUT), ('vga', 0x800003c8), ('mem', 0x800a0000)):
                def body(a): a.st(9, OUT+0x40).inp(4, 0).st(4, OUT+4)
                def setup(a): a.movi(5, lo).out(5, 5).movi(5, lo+0xff).out(6, 5).movi(5, v).out(7, 5)
                n2 = 'watch.%s.%x' % (nm, v); sweep(s, n2, loop(body, 0, setup=setup)); s.dump(n2+'.flags', LOCAL, OUT+4, 4)
        step(s, 'watch7.%x' % v, f)
    def f():
        for b in range(23, 32): sweep(s, 'flags.%d' % b, loop(lambda a: a.movi(4, 0x80000 | 1 << b).out(0, 4)))
    step(s, 'flags', f)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_safe(), part_single(), part_pictures(), part_host(), part_ports()]
    last = gen10.start('Last part'); s = last
    rest = gen10.part_rest(); body = bytes(rest.b)
    n = len(GUARDS)+1; last.b += P('<BHH', 39, n, 0)
    last.b += body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST11.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes')
