#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst11.asm, and IATST11.json describing the results.

The last test, made after the results of 30 December 2026:
 1  which registers of the PC set bit 3 of the status register; what the
    processor's signal 12 follows; bit 7 of three registers of the GPIB card
 2  what an instruction leaves behind for the next one
 3  setting the program address with 0Eh, 10h and 12h
 4  the steps that the test of 30 December did not reach. Three of them may freeze
    the PC; they come last
 5  puts the normal picture back
None of IBM's code is in parts 1 to 4."""
import sys, json
sys.path[:0] = ['/home/claude/ia/hw14', '/home/claude/ia/hw13', '/home/claude/ia/hw12', '/home/claude/ia/hw11', '/home/claude/ia/hw10', '/home/claude/ia/hw8']
import gen13, gen10, gen12, gen3
from gen13 import step, port, begin, GUARDS, sweep, loop, watch
from gen10 import case, program, P, LOCAL, CODE, OUT, SCRATCH, M, NOP

def sampler(a):
    """how often each of the signals 10 to 15 is seen in 4000 looks"""
    a.movi(8, OUT)
    for c in range(10, 16):
        a.movi(3, 0).movi(0, 3999).out(0x0d, 0)
        a(0xe000 | c << 8 | 1)(0x0013)(0xbffd)
        a(0x6d38)

def part_signals():
    s = begin('Part 1: registers and signals')
    def fresh(nm): gen3.reset(s, nm); s.out(0x0a, 0); s.out(8, 0xffff)
    regs = [0x02, 0x04, 0x06, 0x0a, 0x0c, 0x0e, 0x10, 0x12, 0x14, 0x16, 0x18, 0x1a, 0x1c, 0x1e, 0x20, 0x22, 0x24, 0x26, 0x28, 0x2a, 0x2c, 0x2e]+list(range(0x30, 0x80, 2))
    for k in range(0, len(regs), 12):
        def f():
            fresh('st.%d' % k); s.inp('st.%d.before' % k, 8)
            for r in regs[k:k+12]:
                s.inp('st.r%02x.val' % r, r); s.inp('st.r%02x.a' % r, 8); s.out(8, 0xffff); s.inp('st.r%02x.b' % r, 8)
        step(s, 'st.read%d' % k, f)
    for r in (0x12, 0x14, 0x16, 0x18, 0x1c, 0x2c, 0x2e, 0x30, 0x40, 0x7e):
        def f(): fresh('st.w%02x' % r); s.out(r, 0); s.inp('st.w%02x.a' % r, 8); s.out(8, 0xffff); s.inp('st.w%02x.b' % r, 8)
        step(s, 'st.write%02x' % r, f)
    def f(): gen3.reset(s, 'st.keep'); s.out(0x0a, 0); s.inp('st.keep.0', 8); s.inp('st.keep.r', 0x14); s.inp('st.keep.1', 8); gen3.reset(s, 'st.keep2'); s.inp('st.keep.2', 8)
    step(s, 'st.keep', f)
    # the VGA's palette: which color comes first when both address ports are set?
    # First every color that could be it gets a value of its own
    def acc(name, *what):
        """accesses in a row: (port, value) writes, (port,) reads"""
        s.b += bytes([29, len(what)])+bytes(x for w in what for x in ((0, w[0] & 255, w[1]) if len(w) > 1 else (1, w[0] & 255, 0)))
        n = sum(len(w) == 1 for w in what)
        if n: s.got(name, n)
    def colors():
        for first in (0, 248):
            acc('', (0x3c8, first), *[(0x3c9, v) for i in range(first, first+8) for v in (i & 63, (i >> 2)+1 & 63, 63-(i & 63))])
    R9 = (0x3c9,); R8 = (0x3c8,); R7 = (0x3c7,)
    def f():
        for r, w in ((0, None), (None, 0), (0, 0), (255, 0), (5, 0), (0, 5), (5, 5), (3, 2), (2, 3), (255, 255)):
            nm = 'pal.%s.%s' % (r, w); colors()
            sets = ([(0x3c7, r)] if r is not None else [])+([(0x3c8, w)] if w is not None else [])
            acc(nm, *sets, R7, R8, *[R9]*12, R7, R8)
        colors(); acc('pal.rev', (0x3c8, 0), (0x3c7, 0), R7, R8, *[R9]*12, R8)
        # part of a color, then the other kind of access, as AIX does it
        colors(); acc('pal.aix', (0x3c8, 0), R7, R8, R8, R9, (0x3c9, 2), R8, R9, (0x3c9, 1), R8, R9, (0x3c7, 255), (0x3c8, 0), R9, R9, R9, (0x3c7, 0), (0x3c8, 0), *[R9]*12)
        colors(); acc('pal.part', (0x3c8, 1), (0x3c9, 9), R8, R9, R8, R9, R8, R9, R8, R9, R8)
        colors(); acc('pal.write', (0x3c7, 2), R9, (0x3c9, 10), (0x3c9, 11), R8, (0x3c9, 12), R8, (0x3c7, 0), *[R9]*15)
        gen10.bios(s, 3)
    step(s, 'pal', f)
    s.programs = True
    # signal 12: the plain state, then after every port that keeps a value
    step(s, 'sig.first', lambda: case(s, 'sig.first', program(sampler), b'', 24, 3))
    for r in [0x0a, 0x0b, 0x0e, 0x0f, 0x12, 0x13]+list(range(0x16, 0x40))+[0x45, 0x46, 0x47]:
        def f():
            for v in (M, 0):
                case(s, 'sig.p%02x.%x' % (r, v & 1), program(lambda a: (a.movi(0, v).out(r, 0), sampler(a))), b'', 24, 3)
        step(s, 'sig.p%02x' % r, f)
    for r, vals in ((0x0a, (0, 1, 2, 4, 8, 0xffc0)), (0x24, (0, 0xffff)), (0x26, (2, 7, 0xffff)), (0x28, (0x0f,))):
        def f():
            for v in vals:
                # after the usual reset, which "case" does, the register is written while the program runs
                s.fill(LOCAL, OUT, 24, 0xee); s.write(CODE, 0, program(lambda a: (a.movi(0, 0xffff).out(0x0d, 0), a(0xbfff), sampler(a))))
                data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
                nm = 'sig.r%02x.%x' % (r, v); gen3.reset(s, nm); gen3.reload(s); s.b += data
                s.out(8, 0x3f); s.out(r, v); s.out(0x0c, 8); s.wait(nm+'.run', 3); s.b += b'\x14'
                s.out(0x24, 0x82); s.out(0x26, 3); s.dump(nm+'.out', LOCAL, OUT, 24); s.tick()
        step(s, 'sig.r%02x' % r, f)
    # the GPIB card: a long look at a bit that changes by itself
    def f():
        for r in (0x30, 0x32, 0x34):
            for d in (0, 1, 1, 9):
                if d: s.delay(d)
                f.n += 1
                for k in range(16): port(s, 'gpib.%02x.%d.%d' % (r, f.n, k), 1, 0x0e00+r)
    f.n = 0
    step(s, 'gpib', f)
    s.text('\r\n'); return s

def part_pairs():
    s = begin('Part 2: pairs of instructions'); s.programs = True
    # an exchange, or reading a product, and then the same register at once
    first = {'none': (), 'x11': (0x5811,), 'x12': (0x5812,), 'x21': (0x5821,), 'rh': (0x9081,), 'rh11': (0x908b, 0x5811), 'ld11': (0x6416, 0x5811), 'rhx11': (0x6416, 0x908b, 0x5811), 'ldrh': (0x6416, 0x908b), 'mv11': (0x5111,)}
    then = {'shr': (0x4741,), 'shl': (0x4341,), 'sar': (0x5f41,), 'shr1': (0x2711,), 'add': (0x4931,), 'mov': (0x5112, 0x5121), 'not': (0x2421,)}
    def f(names):
        def g():
            for a1 in names:
                for t1, w in then.items():
                    for c4 in (0, 0x60, 3):
                        for gap in (0, 1) if t1 == 'shr' else (0,):
                            def body(a):
                                a.movi(6, SCRATCH).movi(0, 0x00a00123).st(0, SCRATCH)
                                a.movi(1, 0x00c00456).movi(2, 0x00d00789).movi(3, 0x00100000).movi(4, c4).movi(11, 0x77).movi(0, 0x00e0abcd).out(8, 0).out(9, 0)
                                a(*first[a1])
                                if gap: a(NOP)
                                a(*w)(NOP, NOP, NOP)
                                for i, r in enumerate((1, 2, 4, 11)): a.st(r, OUT+4*i)
                            case(s, 'pair.%s.%s.%x.%d' % (a1, t1, c4, gap), program(body), b'', 16, 2)
        return g
    ks = list(first)
    for i in range(0, len(ks), 2): step(s, 'pair.%d' % i, f(ks[i:i+2]))
    # which conditions a write to a port leaves. The value before gives them a start
    for p in (0x08, 0x09, 0x13, 0x44, 0x0d):
        def f():
            for v in (0, 1, M):
                for w in (0, 5, 0x80000000):
                    def body(a):
                        a.movi(12, 0).movi(13, 1).movi(8, OUT)
                        for c in range(10):
                            a.movi(0, v).movi(5, 0).movi(5, w).out(p, 0)
                            a(0xc000 | c << 8 | 2, 0x69c8, 0xc701, 0x69d8)
                    case(s, 'cc.%02x.%x.%x' % (p, v & 15, w >> 4 or w), program(body), b'', 12, 2)
        step(s, 'cc.%02x' % p, f)
    s.text('\r\n'); return s

def part_address():
    s = begin('Part 3: the program address'); s.programs = True
    # programs of one instruction and a store at several places: which one runs?
    places = (0x100, 0x200, 0x1000, 0x2000, 0x10100, 0x20000, 0x20100)
    def f():
        nm = 'adr'
        main = loop(lambda a: a(NOP), 0)
        def marker(k):
            a = gen10.Asm(); a.movi(4, k+1).st(4, OUT+0x20)
            a.w += [0xc7ff]           # stay here
            return a.bytes()
        for r in (0x0e, 0x10, 0x12):
            for v in (0x100, 0x200, 0x1000, 0x2000, 1, 2, 0x101, 0x102):
                for halt in (0, 1):
                    n2 = 'adr.%02x.%x.%d' % (r, v, halt)
                    s.fill(LOCAL, OUT, 0x30, 0); s.write(CODE, 0, main); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
                    gen3.reset(s, n2); gen3.reload(s); s.b += data
                    s.programs = False
                    for k, at in enumerate(places): s.write(CODE, at, marker(k))
                    s.programs = True
                    s.out(0x0a, 0); s.out(8, 0xffff); s.out(0x0c, 8); s.delay(1)
                    if halt: s.out(0x0c, 0x0c); s.waitctl(n2+'.halt', 1)
                    s.out(r, v)
                    if halt: s.inp(n2+'.h0e', 0x0e); s.inp(n2+'.h10', 0x10); s.out(0x0c, 8)
                    s.delay(1); s.inp(n2+'.08', 8); s.inp(n2+'.0c', 0x0c); s.inp(n2+'.0e', 0x0e); s.inp(n2+'.10', 0x10); s.dump(n2+'.out', LOCAL, OUT+0x20, 4)
                    s.out(0x0c, 0x0c); s.waitctl(n2+'.end', 1); s.out(8, 0xffff); s.mark = len(s.b); s.tick()
    step(s, 'adr', f)
    s.text('\r\n'); return s

def part_left():
    """the steps after 291 of the test before, unchanged but in another order"""
    s = begin('Part 4: the rest of the last test'); s.programs = True
    def f():
        for v in (1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x10000, 0x40000, 0x80000000): sweep(s, 'out0c.%x' % v, loop(lambda a: a.movi(4, v).out(0x0c, 4)))
    step(s, 'out0c', f)
    for v in range(8):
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
    for r in (2, 3, 4):
        def f():
            for v in (0, 1, 4, 0x80000000, 0x00040000, 0x55555555, M):
                def body(a): a.movi(4, v).out(r, 4).inp(4, r).st(4, OUT+4)
                nm = 'out%02x.%x' % (r, v); sweep(s, nm, loop(body)); s.dump(nm+'.back', LOCAL, OUT+4, 4)
        step(s, 'out%02x' % r, f)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_signals(), part_pairs(), part_address(), part_left()]
    last = gen10.start('Last part'); s = last
    rest = gen10.part_rest(); body = bytes(rest.b)
    n = len(GUARDS)+1; last.b += P('<BHH', 39, n, 0)
    last.b += body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST11.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes')
