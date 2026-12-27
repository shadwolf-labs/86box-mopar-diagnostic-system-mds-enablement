#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest5.asm, and IATEST5.json describing the results.

usage: gen5.py IMGAIDOS.SYS
Part 1 reads all banks of the ROM: bits 7 and up of the window mode register
select the bank, as the ROM's own checksum test shows.  Part 2 covers what the
ROM's self-test relies on and is not yet known: the palette chip's checksum of
the displayed picture, and how long frames last.  Part 3 leaves IBM's program
running, so that the normal picture comes back."""
import json, random, struct, sys
sys.path[:0] = ['/home/claude/ia/hw4', '/home/claude/ia/hw3', '/home/claude/ia/hw', '/home/claude/ia/re', '/home/claude/work']
import gen, gen3, gen4, load
from gen import P, LOCAL, OUT, Asm, program
from gen3 import Script, registers, ibm, go
D1 = load.D1; W = struct.unpack('<%dH' % (len(D1)//2), D1)

def bank(s, name, mode, n=0): s.b += P('<BHB', 25, mode, n); s.got(name, 4096); s.got(name+'.good', 1)
def signature(s, name, start=0): s.b += P('<BH', 26, start); s.got(name, 4)
def frames(s, name): s.b += bytes([27]); s.got(name, 2)
def spd(s, r, v): s.out(0x22, r); s.out(0x20, v)

def part_rom():
    s = Script(); s.text('Part 1: ROM\r\n')
    # the first lines of the ROM's own set-up, then every bank
    for r, v in ((0x22, 0), (0x20, 0), (0x0e, 0), (0x10, 0), (0x12, 0), (0x0a, 0), (6, 0)): s.out(r, v)
    for k in (0, 1, 2, 3, 4, 5, 6, 7): bank(s, 'bank%d' % k, k << 7, k)
    for k in (1, 2): bank(s, 'again%d' % k, k << 7)
    for m in (0x200, 0x400, 0x800, 0x1000, 0x2000, 0x4000, 0x8000): bank(s, 'mode%04x' % m, m)
    s.out(0, 0); s.dump('lower', 0, 0, 0x1000, 7)
    return s

ROMMODE = [0x31f, 0x297, 0x28f, 0x8f7, 0x20c, 0x1f1, 0x1ef, 0x813, 0, 0, 0x28f, 0x70cb, 0xee3, 7, 0]
def display(s, ds, c4, c7, c9):
    s.out(0x28, 0x0d); s.out(0x2a, 0)
    for r, v in ((0, 0), (2, 0xff), (3, 0xff), (4, c4), (5, 0), (6, 0), (7, c7), (9, c9)): spd(s, r, v)
    s.out(0x28, 0x10)
    for v in ds: s.out(0x2a, v)
def palette(s, f):
    spd(s, 0, 0); s.out(0x22, 1)
    for i in range(256):
        for v in f(i): s.out(0x20, v)

def part_display():
    s = Script(); s.text('Part 2: display. The screen shows patterns.\r\n')
    registers(s, 'display'); s.out(0x26, 3); s.out(0x24, 0x82)
    display(s, ROMMODE, 0x27, 0x47, 0); palette(s, lambda i: (i, i, i))
    w, h = 656, 496; N = w*h
    for a in range(0, 0x60000, 0x1000): s.fill(0x41, a, 0x1000, 0)
    frames(s, 'frames.rom')
    signature(s, 'zero'); signature(s, 'zero2')
    def px(name, *p):
        """one or more pixels (position, value) on a black picture"""
        for a, v in p: s.write(0x41, a & ~1, bytes([0, v] if a & 1 else [v, 0]))
        signature(s, name)
        for a, v in p: s.write(0x41, a & ~1, b'\0\0')
    for b in range(8): px('last.%02x' % (1 << b), (N-1, 1 << b))
    for d in (2, 3, 4, 5, 6, 7, 8, 9, 16, 17): px('back%d' % d, (N-d, 1))
    for k in (1, 2, 3, 10): px('line%d' % k, (N-1-k*w, 1))
    px('first', (0, 1)); px('second', (1, 1)); px('two', (N-1, 1), (N-2, 1)); px('ff', (N-1, 0xff))
    px('beyond', (N, 0xff)); px('beyond2', (N+1, 0xff))
    rnd = random.Random(5); block = bytes(rnd.randrange(256) for _ in range(4096))
    s.write(0x41, 0x28000, block); signature(s, 'random'); s.fill(0x41, 0x28000, 0x1000, 0)
    signature(s, 'zero3')
    for v in (0x55, 1):
        for a in range(0, 0x60000, 0x1000): s.fill(0x41, a, 0x1000, v)
        signature(s, 'fill%02x' % v)
    # does what is outside the picture count?  A black picture that is not black
    for a in range(0, 0x60000, 0x1000): s.fill(0x41, a, 0x1000, 0)
    palette(s, lambda i: (1, 2, 4)); signature(s, 'gray')
    palette(s, lambda i: (i, i ^ 0x55, 255-i)); signature(s, 'mixed'); s.write(0x41, 0x28000, block); signature(s, 'mixedrandom')
    for r in (5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15):
        s.out(0x22, r); s.inp('spd%x' % r, 0x20)
    # one bit per pixel, as the scanned documents use
    palette(s, lambda i: (255*(i & 1),)*3)
    # how long frames last, for every kind of picture IBM's program shows here
    known = json.load(open('/home/claude/ia/hw4/display.json'))
    for name, l in (('1024x768', known[0]), ('1600x1200', known[1])):
        for r, v in l: s.out({0x14: 0x28, 0x15: 0x2a, 0x11: 0x22, 0x10: 0x20}[r], v)
        frames(s, 'frames.'+name); frames(s, 'frames.again.'+name); signature(s, 'sig.'+name)
    # the tables for showing a VGA picture: registers for 328 to 738 pixels
    b = 0x7dc96c-0x7d8000
    for k in (0, 1, 4, 5, 7):
        o = b+0x44*k; hi = lambda a: struct.unpack_from('<H', D1, a)[0]; long = lambda a: hi(a) << 16 | hi(a+2)
        t = long(long(o+4+7*4)-0x7d8000)-0x7d8000; v = [hi(t+2*i) for i in range(18)]
        display(s, v[3:17], v[0], v[1], v[2]); s.out(0x28, 0x0f); s.out(0x2a, v[17] | 0xc0)
        frames(s, 'frames.vga%dx%d' % (hi(o), hi(o+2)))
    s.text('\r\n'); return s

def part_rest():
    s = Script(); s.programs = True
    # 64-bit signed divisions whose quotient does not fit
    rnd = random.Random(7); M = 0xffffffff
    V = [(7, 7, 0, 0), (7, 8, 0, 0), (7, 4, 0, 0), (7, 3, 0, 0), (7, 14, 0, 0), (7, 28, 0, 0), (1, 1, 0, 0), (1, 2, 0, 0), (1, 4, 0, 0), (1, 0x40000000, 0, 0), (3, 2, 0, 0), (3, 1, 0, 0x80000000), (3, 1, 0, 0x7fffffff),
         (M, 1, 0, 0), (M-6, 7, 0, 0), (7, M-7, 0, 0), (0x40000000, 0x20000000, 0, 0), (0x40000000, 0x1fffffff, 0, M), (0x7fffffff, 0x40000000, 0, 0), (0x80000000, 0x40000000, 0, 0), (0x80000000, 0x3fffffff, 0, M)]
    while len(V) < 60: V.append((rnd.getrandbits(rnd.choice((4, 16, 31, 32))), rnd.getrandbits(32), 0, rnd.getrandbits(32)))
    for part in range(0, len(V), 12):
        def body(a):
            a.movi(8, OUT)
            for x, y, rh, rl in V[part:part+12]:
                a.movi(3, rl).out(9, 3)(0xe7ff, 0xe7ff).movi(1, x).movi(2, y)(0x2921)(*[0xe7ff]*20).inp(3, 8).inp(4, 9)(0x6d38, 0x6d48)
        s.fill(LOCAL, OUT, 96, 0xee); s.write(gen.CODE, 0, program(body)); gen.run(s, 'div.%d' % part, 9); s.dump('div.%d.out' % part, LOCAL, OUT, 96)
    # copying 1-bit pixels to 8-bit pixels: which colors and mixes count
    V1 = gen.VRAM; A = [(0x4f, 0xc03), (0x4c, V1+128 << 3), (0x40, 0x11111111), (0x42, 0x22222222)]
    gen4.pattern(s, lambda y, x: (x*3+y*37) & 255)
    for name, extra in (('plain', []), ('nofg', [(0x4b, 0x703)]), ('bgmix', [(0x4b, 0x703), (0x43, 6)]), ('fgmix', [(0x41, 6)]), ('pattern', [(0x46, 0x0f0f0f0f)]), ('data', [(0x69, 1), (0x69, 0)])):
        gen4.draw(s, 'expand.'+name, A+extra+[(0x7d, 31), (0x79, 31)])
    s.programs = False
    gen4.video(s, 3); ibm(s, 'restore'); go(s, 'restore', 54); s.text('\r\nNormal picture is back.\r\n'); return s

if __name__ == '__main__':
    parts = [part_rom(), part_display(), part_rest()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST5.json', 'w'))
