#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst12.asm, and IATST12.json describing the results.

 1  how fast the PC reads the card and runs code from its ROM, and how fast the
    card's processor reads and writes its memory. The self-test at power-on is a
    race between the two.
 2  the conversation about colors that AIX has with the VGA, access by access, as
    it was seen from outside in the emulator (aixcolors.json)
 3  bit 3 of the status register while the processor runs; bit 7 of the GPIB card
 4  puts the normal picture back
None of IBM's code is in parts 1 to 3."""
import sys, json
sys.path[:0] = ['/home/claude/ia/hw15', '/home/claude/ia/hw14', '/home/claude/ia/hw13', '/home/claude/ia/hw12', '/home/claude/ia/hw11', '/home/claude/ia/hw10', '/home/claude/ia/hw8']
import gen13, gen10, gen12, gen3
from gen13 import step, port, begin, GUARDS, loop
from gen10 import case, program, P, LOCAL, CODE, OUT, SCRATCH, M, NOP

def load(s, nm, code):
    s.fill(LOCAL, OUT, 64, 0); s.write(CODE, 0, code); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''
    gen3.reset(s, nm); gen3.reload(s); s.b += data; s.out(0x0a, 0); s.out(8, 0xffff)
def stop(s, nm): s.out(0x0c, 0x0c); s.waitctl(nm+'.end', 1); s.out(8, 0xffff)

def part_speed():
    s = begin('Part 1: speed')
    def f():
        gen3.reset(s, 'pc')
        for n in range(3):
            for k in range(6): s.b += bytes([42, k]); s.got('pc.%d.%d' % (k, n), 6)
    step(s, 'pc', f)
    s.programs = True
    area = 0x780000
    loops = {
        'nop': lambda a: a(*[NOP]*8),
        'load': lambda a: [a.ld(4, area+4*i) for i in range(4)],
        'store': lambda a: [a.st(4, area+4*i) for i in range(4)],
        'both': lambda a: [(a.ld(4, area+4*i), a.st(4, area+64+4*i)) for i in range(4)],
        'loadinc': lambda a: a(*[0x6416]*4),       # r1 = [r6]+
        'pairs': lambda a: a(*[0x6416, 0x6d18]*4), # r1 = [r6]+, [r8]+ = r1
        'compare': lambda a: a(*[0x6416, 0x5121, 0xe001, NOP]*2),
    }
    for nm, body in loops.items():
        def f():
            def setup(a): a.movi(8, area+0x8000).movi(6, area)
            def around(a): a.movi(6, area).movi(8, area+0x8000); body(a)
            load(s, 'card.'+nm, loop(around, 0, setup=setup)); s.out(0x0c, 8); s.delay(90)
            stop(s, 'card.'+nm); s.dump('card.%s.n' % nm, LOCAL, OUT, 4); s.mark = len(s.b); s.tick()
        step(s, 'card.'+nm, f)
    s.text('\r\n'); return s

def part_colors():
    s = begin('Part 2: colors as AIX does them')
    log = json.load(open('/home/claude/ia/hw15/aixcolors.json'))
    def f():
        gen10.bios(s, 3)
        for k in range(0, len(log), 200):
            c = log[k:k+200]; s.b += bytes([29, len(c)])+bytes(x for r, p, v in c for x in (int(r), p & 255, 0 if r else v))
            n = sum(r for r, _, _ in c)
            if n: s.got('aix.%d' % k, n)
        gen10.bios(s, 3)
    for k in range(2):
        def g():
            before = s.got; s.got = lambda n, c: before('run%d.%s' % (k, n), c)
            f(); s.got = before
        step(s, 'aix%d' % k, g)
    s.text('\r\n'); return s

def part_status():
    s = begin('Part 3: status bit 3'); s.programs = True
    regs = list(range(0, 0x80, 2))
    for k in range(0, 64, 16):
        def f():
            load(s, 'run.%d' % k, loop(lambda a: a(NOP), 0)); s.out(0x0c, 8); s.delay(1); s.inp('run.%d.0' % k, 8)
            for r in regs[k:k+16]:
                if r == 0x1a: continue
                s.out(8, 0xffff); s.inp('run.r%02x.0' % r, 8); s.inp('run.r%02x.v' % r, r); s.inp('run.r%02x.1' % r, 8)
            stop(s, 'run.%d' % k); s.mark = len(s.b); s.tick()
        step(s, 'run.%d' % k, f)
    # the same without looking: does it come by itself, with time or with the program?
    for nm, body in (('nop', lambda a: a(NOP)), ('store', lambda a: a.st(9, OUT+8)), ('in', lambda a: a.inp(4, 0x14)), ('call', lambda a: a(0xa600 | 7 << 4 | 5) if 0 else a(NOP, NOP)), ('div', lambda a: a.movi(4, 7).movi(5, 3)(0x2545, NOP, NOP))):
        def f():
            load(s, 'self.'+nm, loop(body, 0)); s.out(0x0c, 8); s.inp('self.%s.0' % nm, 8)
            for t in (0, 1, 4, 18): s.delay(t); s.inp('self.%s.t%d' % (nm, t), 8)
            s.out(8, 0xffff); s.inp('self.%s.c' % nm, 8); s.delay(1); s.inp('self.%s.d' % nm, 8); stop(s, 'self.'+nm); s.mark = len(s.b); s.tick()
        step(s, 'self.'+nm, f)
    def f():
        for n, d in enumerate((0, 18, 1)):
            if d: s.delay(d)
            for k in range(12): port(s, 'gpib.%d.%d' % (n, k), 1, 0x0e30)
            for k in range(12): port(s, 'gpib.o%d.%d' % (n, k), 1, 0x0e33 if 0 else 0x0e2e)
            for k in range(12): port(s, 'gpib.p%d.%d' % (n, k), 1, 0x0e30)
    step(s, 'gpib', f)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_speed(), part_colors(), part_status()]
    last = gen10.start('Last part')
    rest = gen10.part_rest(); body = bytes(rest.b)
    last.b += P('<BHH', 39, len(GUARDS)+1, 0)+body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST12.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes')
