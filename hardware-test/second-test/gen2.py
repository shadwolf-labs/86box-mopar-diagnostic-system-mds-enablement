#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest2.asm, and IATEST2.json describing the results.

usage: gen2.py IMGAIDOS.SYS
Part 1 copies the ROM and the program it left on the card.  Part 2 finds out
how to start the processor and ends the run if nothing works.  Parts 3-7 only
run after that: IBM's own drawing, pixel hardware, single instructions, and
putting the normal picture back."""
import json, struct, sys
sys.path[:0] = ['/home/claude/ia/hw', '/home/claude/ia/re', '/home/claude/work']
import gen, part4
from gen import P, CODE, LOCAL, Asm, program
import load
C1, D1 = load.C1, load.D1
DATA1 = 0x7d8000

gen.run.__defaults__ = (3,)     # the small programs need microseconds; wait 3 ticks at most

class Script(gen.Script):
    def write(s, m, a, d):
        assert not (a | len(d)) & 1 or m == LOCAL
        if (a | len(d)) & 1: s.bwrite(m, a, d)
        else: gen.Script.write(s, m, a, d)
    def bwrite(s, m, a, d):
        o = 0
        for x, k in s._pieces(a, len(d)): s.b += P('<BBHHH', 14, m, x >> 12, x & 0xfff, k)+d[o:o+k]; o += k
    def bdump(s, name, m, a, n): gen.Script.dump(s, name, m, a, n, 15)
    def romid(s, name): s.b += P('<BH', 16, DATA1 >> 12); s.got(name, 6)
    def gate(s, n): s.b += bytes([17, n])
    def save(s, k):
        b = s.b+b'\0'; b += bytes(-(len(b)+2) % 16)
        t = sum(struct.unpack('<%dH' % (len(b)//2), b)); b += P('<H', -t & 0xffff)
        assert len(b) % 16 == 0 and sum(struct.unpack('<%dH' % (len(b)//2), b)) & 0xffff == 0
        open('PART%d.DAT' % k, 'wb').write(b); print('part %d: script %6d, results %6d' % (k, len(b), s.n+17)); return s.res

def registers(s, name, reset=True):
    """What IBM's driver does before loading, in the same order."""
    s.out(0x0c, 0x0c); s.waitctl(name+'.stop')
    if not reset: return
    s.out(0x28, 0x26); s.inp(name+'.ds26', 0x2a)
    s.out(0x1e, 1); s.delay(1); s.out(0x1e, 0); s.out(0x1a, 0); s.out(0x0a, 0xffc0); s.out(0x24, 0x82); s.out(0x26, 3)
def go(s, name, t=18):
    s.out(8, 0x3f); s.out(0x0c, 8); s.wait(name+'.answer', t); s.inp(name+'.status', 8); s.inp(name+'.control', 0xc); s.out(8, 1)
def ibm(s, name, reset=True):
    registers(s, name, reset); s.write(CODE, 0, C1); s.write(LOCAL, DATA1, D1)
    s.romid(name+'.romid'); s.write(LOCAL, DATA1+0xc, P('<H', 0x2000))

def part_rom():
    s = Script(); s.text('Part 1: ROM\r\n')
    for r in (0, 2, 4, 6, 8, 0xa, 0xc): s.inp('reg%02x' % r, r)
    for pg in range(8): s.dump('rom.p%d' % pg, 0, pg << 12, 0x1000, 7)
    s.dump('romcheck', 0x61, 0, 0x100, 7)
    s.out(0x0c, 0x0c); s.waitctl('stop'); s.dump('oldcode', CODE, 0, 0x6000); s.dump('olddata', LOCAL, 0, 0x100)
    return s

def part_start():
    s = Script(); s.text('Part 2: starting the processor\r\n')
    pat = bytes(range(0x11, 0x31))
    registers(s, 'probe'); s.fill(CODE, 0x70000, 0x40, 0); s.fill(CODE, 0x71000, 0x40, 0)
    s.bwrite(CODE, 0x70000, pat); s.write(CODE, 0x71000, pat)
    for w, a in (('bytes', 0x70000), ('words', 0x71000)): s.dump('probe.%s.readw' % w, CODE, a, 32); s.bdump('probe.%s.readb' % w, CODE, a, 32)
    ibm(s, 'ibm'); s.dump('ibm.loaded', CODE, 0, 0x100); s.dump('ibm.loaded_end', CODE, len(C1)-0x40, 0x40)
    go(s, 'ibm', 54); s.dump('ibm.data', LOCAL, DATA1, 0x60); s.dump('ibm.vars', LOCAL, DATA1+0xa00, 0x200); s.dump('ibm.box', LOCAL, DATA1+0x17000, 0x20)
    small = program(lambda a: a.movi(1, 0x12345678).st(1, gen.OUT))
    tiny = Asm()(0xa270, 0, 0xc, 0xa270, 0, 0xc, 0x98c0, 0xc7fe, 0xe7ff, 0xe7ff).bytes()
    for name, code, how, reset in (('small', small, s.write, True), ('noreset', small, s.write, False), ('tiny', tiny, s.write, True), ('bytes', small, s.bwrite, True)):
        registers(s, name, reset); s.fill(CODE, 0, 0x10000, 0); s.fill(LOCAL, gen.OUT, 0x10, 0xee); how(CODE, 0, code)
        s.dump(name+'.code', CODE, 0, len(code)); go(s, name); s.dump(name+'.out', LOCAL, gen.OUT, 0x10)
    s.gate(5)
    return s

def part_ibm(path):
    s = Script()
    # give the program its ROM bytes just before its first start, like the driver
    real, state = s.out, [0]
    def out(r, v):
        if r == 0xc and v == 8 and not state[0]: state[0] = 1; s.romid('ibm.romid')
        real(r, v)
    s.out = out; part4.add(s, path); s.out = real
    return s

def part_restore():
    """Leave IBM's program running: when idle it shows the VGA picture."""
    s = Script(); ibm(s, 'restore'); go(s, 'restore', 54); s.dump('restore.vars', LOCAL, DATA1, 0x60); return s

def split_cpu():
    """gen.part2 in two halves, so each result file stays small."""
    parts = []
    for half in (0, 1):
        s = Script(); registers(s, 'init'); keep = gen.cpu_case
        def case(s_, name, *a, **k):
            h = name.split('.')[1]
            if (int(h[:2], 16) >= 0x40 if h[:2] not in ('bf', 'a0', 'ca') else False) == (half == 0): keep(s_, name, *a, **k)
        gen.cpu_case = case; gen.part2(s); gen.cpu_case = keep; parts.append(s)
    return parts

if __name__ == '__main__':
    pix = Script(); registers(pix, 'init'); gen.part3(pix)
    parts = [part_rom(), part_start(), part_ibm(sys.argv[1]), pix]+split_cpu()+[part_restore()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST2.json', 'w'))
