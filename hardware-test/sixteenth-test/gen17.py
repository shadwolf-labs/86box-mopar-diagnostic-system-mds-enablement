#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst14.asm, and IATST14.json describing the results.

The card's processor seems to pause for 3 cycles about every 130.6. This measures it.

A probe: a multiplication, 10 instructions, then a second one of another kind. The
result tells how many cycles lay between the two, so a pause between them shows.
The probe is repeated at a fixed distance. Like a strobe light on a wheel, that shows
the rhythm if the distance is changed a cycle at a time.
 1  96 distances; three of them for longer
 2  the same with other instructions in the probe, and between probes
 3  with other display modes, and while the PC reads card memory or a register
 4  loads whose conditions are sometimes read too late, each followed by a probe
 5  puts the normal picture back
None of IBM's code is in parts 1 to 4."""
import sys, json, io, contextlib
sys.path[:0] = ['/home/claude/ia/hw17', '/home/claude/ia/hw16', '/home/claude/ia/hw14', '/home/claude/ia/hw13', '/home/claude/ia/hw12', '/home/claude/ia/hw11', '/home/claude/ia/hw10', '/home/claude/ia/hw8', '/home/claude/ia/hw5']
with contextlib.redirect_stdout(io.StringIO()): import gen16
import gen13, gen10, gen3
from gen13 import step, begin, GUARDS
from gen10 import case, program, P, LOCAL, OUT, IN, SCRATCH, NOP
del GUARDS[:]
BIG = 0x30000                                   # results of the probes
def probe(a, window=10, inside=None):
    a(0x3521)
    if inside: inside(a)
    else: a(*[NOP]*window)
    a(0x3164).inp(5, 9)(0x6d59)                 # r5 = low half, [r9]+ = r5
def strobe(pad, n, inside=None, between=None, before=None):
    def body(a):
        a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, SCRATCH).movi(7, 0x00778899).movi(9, BIG).movi(14, n-1).movi(11, 0x1234).movi(12, 0).movi(13, 1)
        a.st(11, SCRATCH).movi(0, 200).out(0xd, 0)(NOP, 0xbffe)
        if before: before(a)
        top = len(a.w)
        probe(a, inside=inside)
        if between: between(a)
        a(*[NOP]*pad)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
    code = program(body); assert len(code) < 0x1000; return code
def shot(s, nm, code, n, t=9, during=None):
    """as gen10.case, with the results at another place"""
    s.fill(LOCAL, BIG, 4*n, 0xee); s.write(gen10.CODE, 0, code)
    if during:
        data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''; gen3.reset(s, nm); gen3.reload(s); s.b += data
        s.out(8, 0x3f); s.out(0x0c, 8); during(s); s.wait(nm+'.run', t); s.b += b'\x14'
    else: gen10.gen.run(s, nm, t)
    s.dump(nm+'.out', LOCAL, BIG, 4*n); s.tick()

def part_strobe():
    s = begin('Part 1: the strobe'); s.programs = True
    for k in range(0, 96, 8):
        def f():
            for pad in range(k, k+8): shot(s, 'pad.%d' % pad, strobe(pad, 512), 512)
        step(s, 'pad.%d' % k, f)
    for pad in (0, 37, 90):
        def f(): shot(s, 'long.%d' % pad, strobe(pad, 4096), 4096, 18)
        step(s, 'long.%d' % pad, f)
    s.text('\r\n'); return s
INSIDE = {
    'load': lambda a: a(*[0x6446]*3),                         # r4 = [r6]
    'loadb': lambda a: a(*[0x6046]*4),
    'store': lambda a: a(*[0x65b6]*3),
    'store1': lambda a: a(0x65b6, *[NOP]*8),
    'load1': lambda a: a(0x64b6, *[NOP]*7),
    'branch': lambda a: a(*[0xc701, NOP]*5),
    'in': lambda a: [a.inp(11, 0x14) for _ in range(5)],
    'out': lambda a: [a.out(0x0e, 12) for _ in range(10)],
    'long': lambda a: a(*[0x3030 | 11, 1, 2]*3, NOP),
}
def part_kinds():
    s = begin('Part 2: other instructions'); s.programs = True
    for nm, ins in INSIDE.items():
        def f():
            for pad in (3, 24, 61): shot(s, 'in.%s.%d' % (nm, pad), strobe(pad, 512, inside=ins), 512)
        step(s, 'in.'+nm, f)
    between = {'load': lambda a: a(*[0x64b6]*12), 'store': lambda a: a(*[0x65b6]*12), 'branch': lambda a: a(*[0xc700, 0]*12), 'in': lambda a: [a.inp(11, 0x14) for _ in range(12)], 'mul': lambda a: a(0x3521).inp(11, 9), 'wait': lambda a: a.movi(0, 20).out(0xd, 0)(NOP, 0xbffe)}
    for nm, b in between.items():
        def f():
            for pad in (3, 24, 61): shot(s, 'bt.%s.%d' % (nm, pad), strobe(pad, 512, between=b), 512)
        step(s, 'bt.'+nm, f)
    s.text('\r\n'); return s
def part_around():
    s = begin('Part 3: display and PC'); s.programs = True
    for nm, m in gen16.MODES.items():
        if not m: continue
        def f():
            def pre(a):
                ds, c4, c7, c9, ctl = m
                for r, v in ((2, 0xff), (3, 0xff), (4, c4), (7, c7), (9, c9)): a.movi(0, r).out(0x11, 0).movi(0, v).out(0x10, 0)
                for i, v in enumerate(ds+[ctl]): a.movi(0, i).out(0x14, 0).movi(0, v).out(0x15, 0)
                a.movi(0, 60000).out(0xd, 0)(NOP, 0xbffe)
            for pad in (3, 61): shot(s, 'mode.%s.%d' % (nm, pad), strobe(pad, 512, before=pre), 512)
            gen16.normal(s)
        step(s, 'mode.'+nm, f)
    def f():
        def reads(s):
            for k in range(3): s.dump('pc.mem.%d' % k, LOCAL, 0x50000, 0x1000)
        def regs(s):
            for k in range(200): s.inp('pc.reg.%d' % k, 0x14)
        for pad in (3, 61):
            s.write(LOCAL, 0x50000, bytes(0x1000))
            shot(s, 'pc.mem.p%d' % pad, strobe(pad, 4096), 4096, 18, during=reads if pad == 3 else None)
            shot(s, 'pc.reg.p%d' % pad, strobe(pad, 4096), 4096, 18, during=regs if pad == 3 else None)
    step(s, 'pc', f)
    s.text('\r\n'); return s
def part_loads():
    s = begin('Part 4: conditions after a load'); s.programs = True
    OLD = gen16.OLD
    for nm, op, row in (('mem.10', 2, 1), ('mem.11', 5, 5), ('mem.17', 4, 3), ('mem.7', 5, 0)):
        words = OLD['ops'][nm][op][1]; data = OLD[nm][1]
        for gap in (0, 1, 2):
            def f():
                for c in (4, 5, 6):
                    for pad in (0, 7, 20):
                        n = 1024
                        def body(a):
                            a(0xc700, 0); at = len(a.w); sub = gen10.loader(a, True); a.w[at-1] = len(a.w)-at
                            a.movi(8, IN+24*row).movi(9, OUT+0x1000).movi(14, n-1).movi(12, 0).movi(13, 1); top = len(a.w)
                            # one byte: the condition; the next: whether a probe saw a pause
                            a(0xa274, (sub-len(a.w)-2) & 0xffff)(*words)(*[NOP]*gap)(0xc000 | c << 8 | 2, 0x69c9, 0xc701, 0x69d9)
                            a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, 1).movi(7, 0x00778899)(0x3521)(*[NOP]*10)(0x3164).inp(5, 9)(0x69d9 & 0xff0f | 5 << 4)
                            a(*[NOP]*pad)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
                        name = 'ld.%s.%d.%d.c%d.%d' % (nm, op, gap, c, pad)
                        s.fill(LOCAL, OUT+0x1000, 2*n, 0xee); s.write(LOCAL, IN, data); s.write(gen10.CODE, 0, program(body)); gen10.gen.run(s, name, 9); s.dump(name+'.out', LOCAL, OUT+0x1000, 2*n); s.tick()
            step(s, 'ld.%s.%d.%d' % (nm, op, gap), f)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_strobe(), part_kinds(), part_around(), part_loads()]
    last = gen10.start('Last part')
    rest = gen10.part_rest(); body = bytes(rest.b)
    last.b += P('<BHH', 39, len(GUARDS)+1, 0)+body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST14.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes')
