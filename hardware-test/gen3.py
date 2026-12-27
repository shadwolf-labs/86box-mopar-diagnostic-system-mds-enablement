#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest3.asm, and IATEST3.json describing the results.

usage: gen3.py IMGAIDOS.SYS
Test 2 showed that a program starts at address 0 only after the full reset
IBM's driver does before loading, and that the run bit must stay set when
attention is raised.  Here every program gets that reset, and is loaded after
it.  Part 1 checks this and ends the run if the card does not answer.  Part 2
is IBM's own drawing, 3 the pixel hardware, 4-5 single instructions, 6 puts
the normal picture back."""
import json, struct, sys
sys.path[:0] = ['/home/claude/ia/hw3', '/home/claude/ia/hw', '/home/claude/ia/re', '/home/claude/work']
import gen, part4
from gen import P, CODE, LOCAL, Asm, program
import load
C1, D1 = load.C1, load.D1
DATA1 = 0x7d8000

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

def reload(s): s.b += b'\x13'
def prog(s, code): assert len(code) < 0x1000 and not len(code) & 1; s.pending = P('<BBHHH', 18, CODE, 0, 0, len(code))+code

def reset(s, name):
    """The proven sequence, with a short wait for the processor to halt."""
    s.out(0x0c, 0x0c); s.waitctl(name+'.stop', 1); s.out(0x28, 0x26); s.inp(name+'.ds26', 0x2a)
    s.out(0x1e, 1); s.delay(0); s.out(0x1e, 0); s.out(0x1a, 0); s.out(0x0a, 0xffc0); s.out(0x24, 0x82); s.out(0x26, 3)
def run(s, name, t=3):
    """gen's test cases write their program, then data, then call this.  The
    reset goes in front of all of it, as nothing is known to survive one."""
    data = s.b[s.mark:]; del s.b[s.mark:]
    s.b += s.pending; s.pending = b''
    reset(s, name); reload(s); s.b += data; s.out(8, 0x3f); s.out(0x0c, 8); s.wait(name+'.run', t); s.b += b'\x14'
gen.run = run
_write = Script.write
def write(s, m, a, d):
    if m == CODE and a == 0 and s.programs: prog(s, d)
    else: _write(s, m, a, d)
Script.write = write; Script.programs = False; Script.pending = b''; Script.mark = 0
_dump = Script.dump
def dump(s, *a, **k): _dump(s, *a, **k); s.mark = len(s.b)
Script.dump = dump

def part_start():
    s = Script(); s.text('Part 1: starting the processor\r\n')
    small = program(lambda a: a.movi(1, 0x12345678).st(1, gen.OUT))
    def case(name, before, after):
        s.out(0x0c, 0x0c); s.waitctl(name+'.halt', 18)
        before(); s.fill(LOCAL, gen.OUT, 0x10, 0xee); after(); go(s, name); s.dump(name+'.out', LOCAL, gen.OUT, 0x10)
    load, none = (lambda: _write(s, CODE, 0, small)), lambda: None
    def pulse(): s.out(0x1e, 1); s.delay(0); s.out(0x1e, 0)
    case('normal', lambda: registers(s, 'normal'), load)
    s.gate(1)
    case('again', none, none)                                    # neither reset nor loaded
    case('late', load, lambda: registers(s, 'late'))             # reset after loading
    case('pulse', pulse, load)                                   # only register 1E
    case('nopulse', lambda: [s.out(r, v) for r, v in ((0x1a, 0), (0x0a, 0xffc0), (0x24, 0x82), (0x26, 3))], load)
    def warm(): s.out(0x28, 0x26); s.out(0x2a, 0xcc)             # what IBM's driver does when it restarts its program
    case('warm', load, warm)
    case('warmagain', none, warm)
    case('normal2', lambda: registers(s, 'normal2'), load)
    # attention: the handler counts, records the flags and answers
    a = Asm()(0xa270, 0, 0x40, 0xa270, 0, 0x80)(*[0xe7ff]*26)
    a.movi(5, 0)(0x3860, 0x0150)(0x3460, 0x0160)(0x3460, 0x0100).out(0xc, 0)(0xe7ff, 0xc7fe, 0xe7ff)
    a(*[0xe7ff]*(0x40-len(a.w))).inp(4, 0).st(4, gen.OUT+4)(0x3860, 0x0150)(0x0015).st(5, gen.OUT).inp(4, 0).st(4, gen.OUT+8).out(0xc, 0)(0xa275, 0xe7ff)
    registers(s, 'attn'); s.fill(LOCAL, gen.OUT, 0x10, 0xee); _write(s, CODE, 0, a.bytes()); go(s, 'attn')
    for n, v in enumerate((0xa, 0xa, 2, 8, 0xa)):
        s.out(0x0c, v); s.wait('attn.%d.wait' % n, 9); s.inp('attn.%d.control' % n, 0xc); s.out(8, 1); s.dump('attn.%d.out' % n, LOCAL, gen.OUT, 0x10)
    return s

def part_ibm(path):
    s = Script()
    # give the program its ROM bytes just before its first start, like the driver
    real, state = s.out, [0]
    def out(r, v):
        if r == 0xc and v == 8 and not state[0]: state[0] = 1; s.romid('ibm.romid')
        real(r, v)
    s.out = out; part4.add(s, path, rom=open('/home/claude/ia/hw2/real/rom.bin','rb').read(), limit=36); s.out = real
    return s

def part_restore():
    """Leave IBM's program running: when idle it shows the VGA picture."""
    s = Script(); ibm(s, 'restore'); go(s, 'restore', 54); s.dump('restore.vars', LOCAL, DATA1, 0x60); return s

def split_cpu():
    """gen.part2 in two halves, so each result file stays small."""
    parts = []
    for half in (0, 1):
        s = Script(); s.programs = True; keep = gen.cpu_case
        def case(s_, name, *a, **k):
            h = name.split('.')[1]
            if (int(h[:2], 16) >= 0x40 if h[:2] not in ('bf', 'a0', 'ca') else False) == (half == 0): keep(s_, name, *a, **k)
        gen.cpu_case = case; gen.part2(s); gen.cpu_case = keep; parts.append(s)
    return parts

if __name__ == '__main__':
    pix = Script(); pix.programs = True; gen.part3(pix)
    parts = [part_start(), part_ibm(sys.argv[1]), pix]+split_cpu()+[part_restore()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST3.json', 'w'))
