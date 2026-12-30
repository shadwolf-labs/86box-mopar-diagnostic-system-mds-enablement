#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest9.asm, and IATEST9.json describing the results.

What the test before this one left open:
 1  what the PC sees while the palette interrupt is switched on
 2  what the processor sees of the PC's registers and acknowledgements
 3  how the page register selects instruction RAM and card memory
 4  multiplications and divisions read before they are finished, or started
    while another one is running
 5  1-bit pixels with every calculating mix
 6  card memory after a drawing command that never ends
 7  puts the normal picture back (the only part that contains IBM's program)"""
import json, sys
sys.path[:0] = ['/home/claude/ia/hw10']
import gen10, gen3, gen
from gen10 import start, S, NOP, M, OUT, LOCAL, CODE, Asm, P, reset, bios, part_rest
SET, CLR = 0x3460, 0x3860

def program(pre, regs=()):
    """interrupt vector, watch on 3C8h-3C9h, pre, then a loop that records flags
    (now, always, ever) and what the listed registers read"""
    a = Asm()(0xa270, 0, 0x40, 0xa270, 0, 0x140)(*[NOP]*26)
    a(CLR, 0x0100, NOP).movi(0, 0xf).out(0x14, 0).movi(0, 0xc0).out(0x15, 0)
    a.movi(9, 0).st(9, OUT+0x10).st(9, OUT+0x14).movi(5, 0x800003c8).out(5, 5).movi(5, 0x800003c9).out(6, 5).movi(5, 2).out(7, 5)
    a.movi(6, M).movi(7, 0).movi(0, 0)
    pre(a)
    top = len(a.w)
    a.inp(0, 0).st(0, OUT)(0x4006)(0x4407).st(6, OUT+4).st(7, OUT+8)(0x0019).st(9, OUT+0xc)
    for k, r in enumerate(regs): a.inp(0, r).st(0, OUT+0x20+4*k)
    a.w += [0xc700, (top-len(a.w)-2) & 0xffff]
    assert len(a.w) <= 0xa0, len(a.w)
    while len(a.w) < 0xa0: a.w.append(NOP)
    a(CLR, 0x0100).inp(0, 0).st(0, OUT+0x10).movi(1, 0x1234abcd).st(1, OUT+0x14)(NOP, 0xc7fe, NOP)
    return a.bytes()

def case(s, name, pre, en, events, regs=()):
    n = 0x20+4*len(regs)
    s.fill(LOCAL, OUT, n, 0xee); s.write(CODE, 0, program(pre, regs)); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
    reset(s, name); gen3.reload(s); s.b += data
    s.out(0x0a, 0); s.out(8, 0xffff); s.b += b'\x24\x01'; s.out(0x0a, en); s.out(0x0c, 8); s.delay(0)
    def look(k):
        for r in (8, 0x0e, 0x10): s.inp('%s.%s.%02x' % (name, k, r), r)
        s.dump('%s.%s' % (name, k), LOCAL, OUT, n)
    look('start')
    for k, e in enumerate(events):
        if e == 'index': s.b += bytes([29, 1, 0, 0xc8, 5])
        elif e == 'data': s.b += bytes([29, 1, 0, 0xc9, 21])
        elif e[0] == 'out': s.out(e[1], e[2])
        look('%d.%s' % (k, e if isinstance(e, str) else '%x=%x' % e[1:]))
    s.out(0x0a, 0); s.out(0x0c, 0x0c); s.waitctl(name+'.end', 1); s.out(8, 0xffff); s.b += b'\x24\x00'; s.mark = len(s.b); s.tick()

ack = lambda v: ('out', 8, v)
def flags(v): return lambda a: a.movi(3, v).out(0, 3)
def bits(*ops):
    def pre(a):
        for o, n in ops: a(o, n << 4)
    return pre

def part_status():
    s = start('Part 1: palette interrupt')
    full = ['index', ack(4), 'data', 'data', ack(4), ack(0xffff), ('out', 0x0a, 0), ('out', 0x0a, 4), 'data', ('out', 0x0a, 7)]
    for f in (0, 0x80000, 0x100000, 0x180000, 0xa0000, 0x40000):
        for en in (4, 0) if f in (0, 0x80000) else (4,): case(s, 'out%x.en%d' % (f, en), flags(f), en, full)
    short = ['index', ack(4), 'data', ack(0xffff)]
    for n, ops in {'s19': [(SET, 19)], 'c20s19': [(CLR, 20), (SET, 19)], 's19c16': [(SET, 19), (CLR, 16)], 's19c17': [(SET, 19), (CLR, 17)], 's17': [(SET, 17)],
                   's18': [(SET, 18)], 's20c20': [(SET, 20), (CLR, 20)], 's19c19': [(SET, 19), (CLR, 19)], 's19c19s19': [(SET, 19), (CLR, 19), (SET, 19)], 's23': [(SET, 23)], 's24': [(SET, 24)]}.items():
        case(s, 'bit.'+n, bits(*ops), 4, short)
    # a message to the PC at the same time
    def message(f, first):
        def pre(a):
            if first: a.out(0x0c, 0)
            a.movi(3, f).out(0, 3)
            if not first: a.out(0x0c, 0)
        return pre
    for f in (0, 0x80000):
        for first in (0, 1): case(s, 'msg%x.%d' % (f, first), message(f, first), 4, [ack(4), ack(1), 'index', ack(5), 'data'])
    bios(s, 3); s.text('\r\n'); return s

def part_registers():
    s = start('Part 2: registers between the two')
    regs = (0x0a, 0x0b, 0x0c, 0x0e, 0x12, 0x13)
    ev = [('out', 0x0e, 0x1234), ('out', 0x10, 0x5678), ('out', 0x12, 0x9abc), ('out', 0x0e, 0), ack(1), ack(0xffff)]
    case(s, 'read', lambda a: a, 0, ev, regs)
    case(s, 'read.msg', lambda a: a.out(0x0c, 0), 0, ev, regs)
    case(s, 'attn', lambda a: a, 0, [('out', 0x0c, 0x0a), ('out', 0x0c, 8), ack(1)], regs)
    for r in (0x0e, 0x0a, 0x0b, 0x12, 0x13):
        for v in (0, 0x9abcdef1):
            for en in (0, 4) if r == 0x0e else (4,):
                case(s, 'wr%02x.%x.en%d' % (r, v, en), lambda a: a.movi(3, v).out(r, 3), en, [ack(4), ack(1), ack(0xffff)], regs)
    bios(s, 3); s.text('\r\n'); return s

def part_pages():
    s = start('Part 3: memory pages'); s.out(0x0c, 0x0c); s.waitctl('halt')
    bit = [0]+[1 << k for k in range(16)]
    for mode, base in ((0x63, 0), (0x61, 0x700)):
        t = 'code' if mode & 2 else 'local'
        pages = sorted({base ^ b for b in bit} | {base | p for p in (0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x78, 0x7f)} | {0x8000 | base | p for p in (1, 0x10, 0x40, 0x7f)}, reverse=True)
        mark = lambda p: P('<HH', p, p ^ 0xa55a)
        for p in pages: s.rawput(mode, 1, 1, p, 0x1ff0, mark(p))
        for p in pages: s.raw('%s.all.%04x' % (t, p), mode, 1, 1, p, 0x1ff0, 4)
        s.mark = len(s.b); s.tick()
        # one page at a time: who else sees it?
        for p in (base, base | 0x8000, base ^ 0x80, base ^ 0x800):
            for q in pages: s.rawput(mode, 1, 1, q, 0x1ff0, bytes(4))
            s.rawput(mode, 1, 1, p, 0x1ff0, b'\x11\x22\x33\x44')
            for q in pages: s.raw('%s.one%04x.%04x' % (t, p, q), mode, 1, 1, q, 0x1ff0, 4)
            s.mark = len(s.b); s.tick()
    s.text('\r\n'); return s

def part_overlap():
    s = start('Part 4: multiply and divide'); cases = []
    # d, hi, lo for the first; d, hi, lo for the second
    A, B = (0x00012345, 0x00001234, 0x89abcdef), (0x07654321, 0x01020304, 0xa5a5c3c3)
    for h in (0x2d, 0x29, 0x25, 0x21, 0x35, 0x31):
        for first in (8, 9):
            for n in range(41): cases.append(('one%02x.%d.%d' % (h, first, n), A, B, h, n, None, first))
    for h, g in ((0x35, 0x2d), (0x2d, 0x2d), (0x2d, 0x35), (0x35, 0x35), (0x29, 0x29), (0x25, 0x25), (0x2d, 0x29)):
        for n in range(41): cases.append(('two%02x%02x.%d' % (h, g, n), A, B, h, n, g, 8))
    for h in (0x29, 0x2d, 0x21, 0x25):
        for hi in (0xbb2d420f, 0x80000000, 0xffffffff, 0x12345678):
            for lo in (0xb394fb36, 1, 0): cases.append(('zero%02x.%x.%x' % (h, hi, lo), (0, hi, lo), B, h, 60, None, 8))
    for k in range(0, len(cases), 36):
        def body(a):
            a.movi(8, OUT)
            for name, p, q, h, n, g, first in cases[k:k+36]:
                a.movi(1, p[0]).movi(2, p[1]).movi(3, p[2]).movi(4, q[0]).movi(6, q[1]).movi(7, q[2])(h << 8 | 0x21)(*[NOP]*n)
                if g: a(g << 8 | 0x64).movi(0, 50).out(0xd, 0)(NOP, 0xbffe)
                a.inp(5, first).inp(9, 17-first)(0x6d58, 0x6d98).movi(0, 50).out(0xd, 0)(NOP, 0xbffe)
        code = gen.program(body); assert len(code) < 0x3000, len(code)
        # the short loader only takes 4 KB
        gen10.case(s, 'time.%d' % (k//36), code, b'', 36*8, 6) if len(code) < 0x1000 else long_case(s, 'time.%d' % (k//36), code, 36*8)
    s.text('\r\n'); return s, [c[0] for c in cases]

def long_case(s, name, code, size):
    s.programs = False; gen10.case(s, name, code, b'', size, 6); s.programs = True

def part_onebit():
    s = start('Part 5: 1-bit pixels'); s.b += b'\x0c'+bytes((x*3+y*37) & 255 for y in range(12) for x in range(64)); s.mark = len(s.b)
    V = gen.VRAM << 3; R = gen10.random.Random(5)
    for m in range(16, 32):
        base = {0x4b: 0xc03, 0x4f: 0xc03, 0x4a: 512, 0x4e: 512, 0x41: m, 0x43: m, 0x44: M, 0x45: 0, 0x51: 0, 0x46: 0xa3c5, 0x40: 0x9c3a5f61, 0x42: 0x36c5a09e}
        for name, d, src, ops in (('copy', 0, 0, [(0x7d, 255), (0x79, 255)]), ('shift', 5, 2, [(0x7d, 200), (0x79, 200)]), ('pattern', 3, 0, [(0x75, 200)]), ('one', 40, 0, [(0x60, 0), (0x61, 0), (0x61, 0), (0x62, 0), (0x61, 0)])):
            sets = dict(base); sets[0x48] = V+512*4+d; sets[0x4c] = V+512*8+src
            gen.pix_case(s, 'bit.%d.%s' % (m, name), sets, ops); s.tick()
    s.text('\r\n'); return s

def part_stuck():
    s = start('Part 6: memory after a stopped drawing'); s.programs = False
    X, Y = 0x40000, 0x51000
    for c in (0x7b, 0x70):
        t = 'stuck%02x' % c
        code = gen.program(lambda a: a.movi(0, 3).out(c, 0).movi(0, 0x55aa).st(0, OUT))
        registers = gen3.registers; registers(s, t); s.write(CODE, 0, code); s.write(LOCAL, X, bytes(range(1, 17))); s.write(LOCAL, Y, bytes(range(33, 49)))
        s.out(8, 0x3f); s.out(0x0c, 8); s.wait(t+'.run', 3)
        s.out(0x0c, 0x0c); s.inp(t+'.halted', 0x0c); gen10.save(s)
        def look(k):
            s.dump('%s.%s.x' % (t, k), LOCAL, X, 16); s.dump('%s.%s.y' % (t, k), LOCAL, Y, 16)
        def pulse(): s.out(0x1e, 1); s.delay(0); s.out(0x1e, 0)
        pulse(); look('reset'); s.delay(2); look('later')
        s.write(LOCAL, Y, bytes(range(65, 81))); look('write')
        for r, v in ((0x1a, 0), (0x0a, 0xffc0), (0x24, 0x82), (0x26, 3)): s.out(r, v); look('set%02x' % r)
        pulse(); look('reset2'); s.write(LOCAL, Y, bytes(range(97, 113))); look('write2')
        s.text('.'); gen10.save(s)
    s.text('\r\n'); return s

if __name__ == '__main__':
    overlap, names = part_overlap()
    parts = [part_status(), part_registers(), part_pages(), overlap, part_onebit(), part_stuck(), part_rest()]
    json.dump(names, open('overlap.json', 'w'))
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST9.json', 'w'))
