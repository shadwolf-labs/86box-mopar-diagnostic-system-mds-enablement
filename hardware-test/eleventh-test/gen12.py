#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst10.asm, and IATST10.json describing the results.

 1  with IBM's DOS driver loaded: what the PC sees when the driver's program
    wants the PC's attention because the palette of the VGA has changed
 2  reading and writing each of the processor's local I/O locations
 3  every kind of instruction
 4  what the driver's program was seen to do from outside, step by step
 5  the branch conditions 8 to 15 after calculations, the ring of return
    addresses, jumps to a register
 6  puts the normal picture back
Parts 2 to 4 only look for whatever sets bit 2 of the PC's status register or
asks for an interrupt.  No part contains any of IBM's code."""
import json, sys
sys.path[:0] = ['/home/claude/ia/hw12', '/home/claude/ia/hw11', '/home/claude/ia/hw10']
import gen10, gen3, gen
from gen10 import start, NOP, M, OUT, IN, LOCAL, CODE, Asm, P, reset, SCRATCH, case, program, L
SET, CLR = 0x3460, 0x3860

def masks(s, v): s.b += bytes([36, v])
def watch(s, name, t=1): s.b += bytes([37, t]); s.got(name, 10)
def trace(s, name, n=60, t=9): s.b += bytes([38, n, t]); s.got(name, 10*n)
def ports(s, *acc): s.b += bytes([29, len(acc)])+bytes(x for port, v in acc for x in (0, port & 255, v))
PALETTE = ((0x3c8, 7), (0x3c9, 42), (0x3c9, 42), (0x3c9, 42))

def part_driver():
    s = start('Part 1: with the driver of the card'); s.programs = False
    # first with the driver answering by itself
    # (its ISR relies on the window registers, so they are put back at once)
    for k in range(3):
        ports(s, *PALETTE); s.delay(6); s.dump('live%d' % k, LOCAL, 0x700010, 0x20)
        for r, v in ((2, 0xd6), (4, 0xd7), (0, 0x31), (6, 0x700)): s.out(r, v)
        s.inp('live%d.st' % k, 8); s.delay(3)
    masks(s, 1)
    for r in range(0, 0x2a, 2): s.inp('reg%02x' % r, r)
    MB = 0x700000
    def look(k): s.dump('box.'+k, LOCAL, MB+0x10, 0x20)
    def step(k, *what, n=60, t=9):
        for w in what: w()
        trace(s, 'trace.'+k, n, t); s.inp('st.'+k, 8); s.inp('en.'+k, 0x0a); look(k); s.text('.'); gen10.save(s)
    pal = lambda: ports(s, *PALETTE)
    out = lambda r, v: lambda: s.out(r, v)
    answer = lambda: s.write(LOCAL, MB+0x1c, bytes(4))
    step('idle', t=18)
    step('palette', pal, n=100, t=18)
    step('ack4', out(8, 4)); step('en0', out(0x0a, 0)); step('en0.ack4', out(8, 4)); step('en4', out(0x0a, 4)); step('en1', out(0x0a, 1)); step('en2', out(0x0a, 2)); step('en4b', out(0x0a, 4))
    step('answer', answer, out(8, 4), t=18)
    step('palette2', pal, n=100, t=18); step('answer2', answer, out(8, 4), t=18)
    step('halt.palette', pal, out(0x0c, 0x0c)); step('halt.ack', out(8, 4)); step('go', out(0x0c, 8), t=18)
    step('answer3', answer, out(8, 4), t=18)
    step('en0.palette', out(0x0a, 0), pal, t=18); step('en4c', out(0x0a, 4)); step('answer4', answer, out(8, 4))
    s.text('\r\n'); return s

def loop(body, flags=0x80000, first=0x800003c9, setup=None):
    """watch on 3C9h, flags as given, then the body over and over; r9 counts"""
    a = Asm()(0xa270, 0, 0x40, 0xa275)(*[NOP]*28)
    a(CLR, 0x0100, NOP).movi(0, 0).out(0x44, 0).movi(0, gen.VRAM).out(0x48, 0).out(0x4c, 0).movi(0, 0xf).out(0x14, 0).movi(0, 0xc0).out(0x15, 0)
    a.movi(5, first).out(5, 5).movi(5, 0x800003c9).out(6, 5).movi(5, 2).out(7, 5)
    if setup: setup(a)
    a.movi(9, 0).movi(3, flags).out(0, 3)
    top = len(a.w)
    body(a)
    a(0x0019).st(9, OUT)
    a.w += [0xc700, (top-len(a.w)-2) & 0xffff]
    return a.bytes()

def sweep(s, name, code, t=1, en=4, extra=()):
    assert len(code) < 0x1000, (name, len(code))
    s.fill(LOCAL, OUT, 4, 0); s.write(CODE, 0, code); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
    reset(s, name); gen3.reload(s); s.b += data
    s.out(0x0a, 0); s.out(8, 0xffff); s.out(0x0a, en); s.out(0x0c, 8)
    watch(s, name+'.watch', t); s.dump(name+'.loops', LOCAL, OUT, 4)
    s.out(0x0a, 0); s.out(0x0c, 0x0c); s.waitctl(name+'.end', 1); s.out(8, 0xffff); s.mark = len(s.b); s.tick()

def part_ports():
    s = start('Part 2: ports of the processor'); masks(s, 1); s.mark = len(s.b)
    sweep(s, 'none', loop(lambda a: a(NOP)))
    for f in (0x80000, 0):
        for r in list(range(0x60))+list(range(0x64, 0x70)): sweep(s, 'in%02x.%x' % (r, f), loop(lambda a: a.inp(4, r), f))
    keep = (0, 5, 6, 7, 0x0c, 0x0d, 0x10, 0x11, 0x14, 0x15)
    for r in range(0x60):
        if r in keep: continue
        def body(a):
            for v in (0, 1, 4, 0x80000000, 0x00040000): a.movi(4, v).out(r, 4)
        sweep(s, 'out%02x' % r, loop(body))
    for v in (1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x10000, 0x40000, 0x80000000):
        sweep(s, 'out0c.%x' % v, loop(lambda a: a.movi(4, v).out(0x0c, 4)))
    for v in range(8): sweep(s, 'watch7.%x' % v, loop(lambda a: a.movi(4, v).out(7, 4)))
    for b in range(23, 32): sweep(s, 'flags.%d' % b, loop(lambda a: a.movi(4, 0x80000 | 1 << b).out(0, 4)))
    s.text('\r\n'); return s

def part_words():
    s = start('Part 3: instructions'); masks(s, 1); s.mark = len(s.b)
    def regs(a): a.movi(1, 0x12345678).movi(2, 3).movi(6, SCRATCH)
    def words(name, l, **k):
        def body(a):
            for w in l: a(*w)
        sweep(s, name, loop(body, setup=regs), **k)
    e7 = [[0xe700 | d] for d in range(1, 256)]
    words('e7', e7); words('e7far', [[0xe700, 5], [0xe700, 0x1234]])
    for n in range(16): words('seq.%x' % n, [[h | n, 0, 0] if n in (0, 1) else [h | n, 0] if n == 4 else [h | n] for h in (0xaa70,)]) if n not in (2, 5) else None
    words('regnever', [[0xac7c], [0xae7c], [0xac70], [0xae70]])
    words('bnever', [[0xb700 | d] for d in (0, 1, 2, 0x55, 0xff)])
    for n in (5, 8, 9, 10, 11, 12, 13, 14, 15): words('imm%x' % n, [[h << 8 | n << 4 | 4] for h in range(0x20, 0x40, 4)])
    for h in range(0x40, 0x60): words('reg%02x' % h, [[h << 8 | 0x24], [h << 8 | 0x14]])
    for h in range(0x21, 0x40): words('imm.%02x' % h, [[h << 8 | n << 4 | 4] for n in range(16)]) if h & 3 else None
    for h in range(0, 0x20): words('q%02x' % h, [[h << 8 | n << 4 | 4] for n in range(16)])
    for h in range(0x60, 0x78): words('mem%02x' % h, [[0x3036, SCRATCH & 0xffff, SCRATCH >> 16], [h << 8 | 0x46]])
    for h in range(0x78, 0x80): words('mem%02x' % h, [[h << 8 | 0x46, 4]])
    for h in range(0x80, 0x88): words('mem%02x' % h, [[h << 8 | 0x46, 4, 0]])
    for h in range(0x88, 0x90): words('mem%02x' % h, [[h << 8 | 0x40 | b, SCRATCH & 0xffff, SCRATCH >> 16] for b in range(16)])
    for n in range(23): words('bit%d' % n, [[0x3060, n << 4], [NOP], [0x3060, n << 4]]) if n not in (16, 17, 18, 20, 21, 22) else None
    s.text('\r\n'); return s

def part_steps():
    """What the driver's program was seen to do: leave a word at 700024h, a 1 at
    70001Ch, read port 48h, and then only read 70001Ch again and again."""
    s = start('Part 4: step by step'); masks(s, 1); s.mark = len(s.b)
    B = 0x700000
    def spin(a, n):
        a.movi(7, n)
        a(0x8c40, 0x1c, 0x70)                       # ld r4, 70001C
        a(0x1017, 0xffff) if 0 else a(0x03f7)       # r7 -= 1
        a.w += [0xe100, (-6) & 0xffff]
    def steps(a, sig=1, one=1, read=1, wait=1):
        if sig: a.movi(4, 0xd11234c).st(4, B+0x24)
        if one: a.movi(4, 1).st(4, B+0x1c)
        if read: a.inp(4, 0x48)
        if wait: spin(a, 3000)
        if one: a.movi(4, 0).st(4, B+0x1c)
    combos = {'all': {}, 'nosig': dict(sig=0), 'noone': dict(one=0), 'noread': dict(read=0), 'nowait': dict(wait=0)}
    def msg(a): a.movi(4, 0).out(0x0c, 4)
    def capture(a): a.movi(4, 0xf03).out(0x4b, 4)
    for f in (0x80000, 0xa0000, 0):
        for n, k in combos.items(): sweep(s, 'steps.%s.%x' % (n, f), loop(lambda a: steps(a, **k), f), 2)
    for en in (1, 2, 3, 5, 6, 7, 0xfffc): sweep(s, 'steps.en%x' % en, loop(steps), 2, en)
    sweep(s, 'steps.message', loop(steps, setup=msg), 3); sweep(s, 'steps.mode', loop(steps, setup=capture), 3)
    sweep(s, 'steps.both', loop(steps, setup=lambda a: (msg(a), capture(a))), 3)
    # the PC's registers as the driver sets them
    for n, l in {'pc7e': [(0x7e, 0)], 'pc0e': [(0x0e, 0), (0x10, 0), (0x12, 0), (0x18, 0), (0x1a, 0)], 'pcall': [(0x7e, 0), (0x0e, 0), (0x10, 0), (0x12, 0), (0x18, 0), (0x1a, 0), (0x00, 0x31)]}.items():
        for r, v in l: s.out(r, v)
        s.mark = len(s.b); sweep(s, 'steps.'+n, loop(steps), 3)
    # changes of the flags by the program while the palette is written
    for f in (0, 0x80000):
        code = loop(lambda a: a.inp(4, 0).st(4, OUT+4), f)
        s.write(CODE, 0, code); s.out(0x0a, 0); s.out(8, 0xffff); s.out(0x0a, 4); s.out(8, 0x3f); s.out(0x0c, 8); ports(s, *PALETTE); trace(s, 'pal.%x' % f, 20, 3); s.out(0x0c, 0x0c); s.waitctl('pal.%x.end' % f, 1); s.mark = len(s.b); s.tick()
    s.text('\r\n'); return s

PAIRS = [(0, 0), (1, 2), (5, 3), (3, 5), (0xfffffffb, 3), (5, 0xfffffffd), (0xfffffffb, 0xfffffffd), (0x7fffffff, 1), (0x80000000, 1), (0x80000000, 0xffffffff), (1, 0x80000000), (0xffffffff, 1), (0xfa410, 0x998), (0x998, 0xfa410)]
def part_conditions():
    s = start('Part 5: conditions and calls')
    ops = {'cmp': 0x5912, 'sub': 0x4d12, 'mov': 0x5112, 'add': 0x4912, 'or': 0x4412, 'cmpi': 0x1431, 'bit': 0x5a12}
    ops = {('op%02x' % h): h << 8 | 0x21 for h in (0x40, 0x41, 0x44, 0x45, 0x48, 0x49, 0x4c, 0x4d, 0x51, 0x55, 0x59, 0x5d, 0x42, 0x46, 0x4a, 0x43, 0x47)}
    ops.update({'q%02x' % h: h << 8 | 0x31 for h in (0x00, 0x04, 0x08, 0x0c, 0x10, 0x14)})
    ops.update({'load': None})
    for n, w in ops.items():
        def body(a):
            a.movi(12, 0).movi(13, 1); at = OUT
            for x, y in PAIRS:
                for c in range(16):
                    a.movi(1, x).movi(2, y)
                    if w is None: a.st(1, SCRATCH).ld(1, SCRATCH)
                    else: a(w)
                    a(0xc000 | c << 8 | 4).stb(12, at)(0xc703).stb(13, at); at += 1
        # the program is long: in two halves
        for half in (0, 1):
            P2 = PAIRS[half*7:half*7+7]
            def part(a):
                a.movi(12, 0).movi(13, 1)
                k = 0
                a.movi(8, OUT)
                for x, y in P2:
                    for c in range(8, 16):
                        a.movi(1, x).movi(2, y)
                        if w is None: a.st(1, SCRATCH).ld(1, SCRATCH)
                        else: a(w)
                        a(0xc000 | c << 8 | 2, 0x69c8, 0xc701, 0x69d8)
            case(s, 'cond.%s.%d' % (n, half), program(part), b'', 56, 2)
    # n calls, one inside the other, then m returns. Each return shows which call
    # it belongs to
    def ring(n, m):
        def body(a):
            a.movi(3, 0).movi(7, m).movi(8, OUT)
            a(0xc700, 0); first = len(a.w)
            target = len(a.w)
            a(0x6d48)(0x0013)(0x5937)(0xc100, 0); leave = len(a.w)   # st r4,[r8+]; r3 += 1; r3 = r7?
            a(0xa272)
            a.w[first-1] = len(a.w)-first
            for k in range(n): a(0xa274, 5).movi(4, k)(0xc700, 0); a.w[-1] = (target-len(a.w)) & 0xffff
            a.movi(4, 0xffff)(0xc700, 0); a.w[-1] = (target-len(a.w)) & 0xffff
            a.w[leave-1] = len(a.w)-leave
        return program(body)
    for n, m in ((100, 101), (128, 129), (130, 141), (200, 141)): case(s, 'ring.%d' % n, ring(n, m), b'', 4*m, 2)
    # does a jump to a register leave a return address?
    for h, n in ((0xa47c, 'a4'), (0xa67c, 'a6')):
        def body(a):
            a.movi(3, 0)
            a(0xa274, 2); a(0xc700, 0); done = len(a.w)       # an outer call, returns here
            sub = len(a.w)
            a.movi(12, 2*(len(a.w)+3+1+4))(h)(0x0043)(0xa272)(NOP)(NOP)
            a(0x0013)(0xa272)                                 # target: r3 += 1 and return
            a.w[done-1] = len(a.w)-done
            a.st(3, OUT)
        case(s, 'link.'+n, program(body), b'', 16, 2)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_driver(), part_ports(), part_words(), part_steps(), part_conditions(), gen10.part_rest()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATST10.json', 'w'))
    import os; print([os.path.getsize('PART%d.DAT' % k) for k in range(1, 7)])
