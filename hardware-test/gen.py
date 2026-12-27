#!/usr/bin/env python3
"""Write IATEST.DAT, the test script for iatest.asm, and a description of the
results it produces (IATEST.json) for compare.py.

Part 1 records the state of the card and its ROM.  Part 2 runs single
processor instructions.  Part 3 runs single operations of the pixel hardware.
Part 4 (only with a copy of IBM's IMGAIDOS.SYS) runs IBM's card program and
records what it draws.

Test programs never touch PC memory: every address they use is on the card."""
import json, struct, sys
P = struct.pack
CODE, LOCAL = 0x63, 0x61
IN, OUT, VRAM = 0x20000, 0x21000, 0x30000   # local addresses used by tests

class Script:
    def __init__(s): s.b, s.res, s.n = bytearray(), [], 0
    def got(s, name, n): s.res.append((name, n)); s.n += n
    def text(s, t): s.b += bytes([1, len(t)])+t.encode('ascii')
    def out(s, r, v): s.b += P('<BBH', 2, r, v)
    def wait(s, name, t=18): s.b += bytes([3, t]); s.got(name, 1)
    def waitctl(s, name, t=18): s.b += bytes([4, t]); s.got(name, 1)
    def _pieces(s, a, n):
        while n:
            k = min(n, 0x1000-(a & 0xfff)); yield a, k; a += k; n -= k
    def write(s, m, a, d):
        o = 0
        for a, k in s._pieces(a, len(d)): s.b += P('<BBHHH', 5, m, a >> 12, a & 0xfff, k)+d[o:o+k]; o += k
    def dump(s, name, m, a, n, op=6):
        for x, k in s._pieces(a, n): s.b += P('<BBHHH', op, m, x >> 12, x & 0xfff, k)
        s.got(name, n)
    def fill(s, m, a, n, v):
        for a, k in s._pieces(a, n): s.b += P('<BBHHHB', 9, m, a >> 12, a & 0xfff, k, v)
    def inp(s, name, r): s.b += bytes([8, r]); s.got(name, 2)
    def delay(s, t): s.b += bytes([10, t])

class Asm:
    """Assembler for the instructions the tests rely on."""
    def __init__(s): s.w = []
    def __call__(s, *w): s.w += w; return s
    def ld(s, r, a): return s(0x8c00 | r << 4, a & 0xffff, a >> 16)
    def st(s, r, a): return s(0x8d00 | r << 4, a & 0xffff, a >> 16)
    def stb(s, r, a): return s(0x8900 | r << 4, a & 0xffff, a >> 16)
    def movi(s, r, v): return s(0x3030 | r, v & 0xffff, v >> 16 & 0xffff)
    def out(s, io, r): return s(0x9800 | io << 4 | r)
    def inp(s, r, io): return s(0x9000 | io << 4 | r)
    def end(s): return s(0x98c0, 0xe7ff, 0xc7fe, 0xe7ff)   # tell the PC, then stay here
    def bytes(s): return P('<%dH' % len(s.w), *s.w)

def program(body):
    """Reset vector, a return at the interrupt vector, then the body at 40h."""
    v = [0xa270, 0, 0x40, 0xa275]+[0xe7ff]*28
    a = Asm()(*v)(0x3860, 0x0100, 0xe7ff)                  # interrupts off
    a.movi(0, 0).out(0x44, 0).movi(0, VRAM).out(0x48, 0).out(0x4c, 0)   # no pixel writes unless a test asks
    a.movi(0, 0xf).out(0x14, 0).movi(0, 0xc0).out(0x15, 0) # as IBM's program does
    body(a); return a.end().bytes()

def run(s, name, t=18):
    s.out(0x0c, 0x0c); s.waitctl(name+'.stop'); s.out(8, 0x3f); s.out(0x0c, 8); s.wait(name+'.run', t)

def part1(s):
    s.text('Card state and ROM\r\n')
    for r in (0, 6, 8, 0xa, 0xc): s.inp('reg%02x' % r, r)
    for m in (0x00,):
        for pg in range(8): s.dump('rom.m%02x.p%d' % (m, pg), m, pg << 12, 0x1000, 7)
    s.out(0x0c, 0x0c); s.waitctl('stop')
    s.dump('rom_code', CODE, 0, 0x10000); s.dump('rom_data', LOCAL, 0, 0x8000)
    # which 1 MB banks of card memory exist, and whether any repeat
    for b in range(8): s.write(LOCAL, b << 20 | 0xffff0, bytes([0xb0 | b, 0x5a, ~b & 255, 0xa5]))
    for b in range(8): s.dump('bank%d' % b, LOCAL, b << 20 | 0xffff0, 4)
    # the same steps, in the same order, as IBM's driver
    s.out(0x28, 0x26); s.inp('ds26', 0x2a); s.out(0x1e, 1); s.delay(1); s.out(0x1e, 0); s.out(0x1a, 0); s.out(0xa, 0xffc0); s.out(0x24, 0x82); s.out(0x26, 3)

PAIRS = [(0, 0), (1, 2), (5, 3), (3, 5), (0xfffffffb, 3), (5, 0xfffffffd), (0xfffffffb, 0xfffffffd), (0x7fffffff, 1), (0x80000000, 1),
         (0x80000000, 0xffffffff), (1, 0x80000000), (0x12345678, 19), (0xffffffff, 1), (100000, 70000), (0x8001, 0x10), (0xf0f0a5a5, 0x24)]

def cpu_case(s, name, op, pairs, mem=False):
    """op: instruction words working on r1 (destination) and r2 (source)."""
    def body(a):
        a.movi(12, 0).movi(13, 1).movi(3, 0x01234567)
        for preset in range(2):
            for c in range(8):
                if mem: a.movi(6, 0x00010203).st(6, IN+0x100).movi(6, 0xf4f58687).st(6, IN+0x104).movi(6, 0x88898a8b).st(6, IN+0x108)
                a.ld(1, IN).ld(2, IN+4)
                a(0x59cc if preset else 0x59dc)              # cmp: equal / less
                a(*op)
                at = OUT+0x40+preset*8+c
                a(0xc000 | c << 8 | 4)                       # if condition c, skip 4 words
                a.stb(12, at)(0xc703).stb(13, at)
        a.st(1, OUT).st(2, OUT+4).st(3, OUT+8)
        for k, io in enumerate((0, 8, 9, 0xd, 0xf)): a.inp(4, io).st(4, OUT+0x10+4*k)
        a.ld(4, IN+0x100).st(4, OUT+0x30).ld(4, IN+0x104).st(4, OUT+0x34).ld(4, IN+0x108).st(4, OUT+0x38)
    s.write(CODE, 0, program(body))
    for i, (x, y) in enumerate(pairs):
        s.write(LOCAL, IN, P('>II', x, y) if 0 else P('<HHHH', x >> 16, x & 0xffff, y >> 16, y & 0xffff))
        s.fill(LOCAL, OUT, 0x50, 0xee)
        run(s, '%s.%d' % (name, i)); s.dump('%s.%d.out' % (name, i), LOCAL, OUT, 0x50)

def part2(s):
    s.text('Processor')
    n = 0
    def case(name, op, pairs=PAIRS, mem=False):
        nonlocal n
        cpu_case(s, 'cpu.'+name, op, pairs, mem); n += 1
        if n % 8 == 0: s.text('.')
    for h in range(0x40, 0x60): case('%02x' % h, [h << 8 | 0x21])
    for h in (0x21, 0x25, 0x29, 0x2d, 0x31, 0x35, 0x39, 0x3d): case('%02x' % h, [h << 8 | 0x21])
    few = [PAIRS[i] for i in (0, 1, 4, 7, 8, 11, 12, 15)]
    for h in range(0x00, 0x20, 4):
        for q in (0, 1, 5, 0x1f, 0x20, 0x3f): case('%02x.q%02x' % (h, q), [h << 8 | q << 4 | 1], few)
    for h in range(0x20, 0x40, 4):
        for m, ext in ((0, [0x8001]), (1, [0x8001]), (2, []), (3, [0x4321, 0x8765]), (4, [0x4321, 0x8765])): case('%02x.%x' % (h, m), [h << 8 | m << 4 | 1]+ext, few)
    for h in (0x22, 0x26, 0x2a, 0x2e, 0x32): 
        for b in (0, 7, 15): case('%02x.b%d' % (h, b), [h << 8 | b << 4 | 1], few)
    for h in (0x20, 0x24, 0x28, 0x2c, 0x30): case('%02x.6' % h, [h << 8 | 0x61, 0x0140], few)
    for h in (0x36, 0x3a, 0x3e): case('%02x.f' % h, [h << 8 | 0x30], few[:2])
    for h in (0x23, 0x27, 0x2b, 0x2f, 0x33, 0x37, 0x3b, 0x3f):
        for b in (0, 1, 8, 15): case('%02x.s%d' % (h, b), [h << 8 | b << 4 | 1], few)
        case('%02x.7' % (h-3), [(h-3) << 8 | 0x71, 0x0140], few)
    ptr = [(0xaabbccdd, IN+0x100), (0xaabbccdd, IN+0x104), (0xaabbccdd, IN+0x105), (0xaabbccdd, IN+0x106)]
    for h in list(range(0x60, 0x78)): case('%02x' % h, [h << 8 | 0x12], ptr, True)
    for h in range(0x78, 0x80): case('%02x' % h, [h << 8 | 0x12, 2], ptr[:2], True)
    # loops: BF, A0 and conditional calls, with the loop register
    for name, k in (('l0', 0), ('l1', 1), ('l3', 3)):
        L = [0x3030 | 5, k, 0, 0x98d5]
        case('bf.'+name, L+[0x0011, 0xbffe], few[:1]); case('a0.'+name, L+[0x0011, 0xa0fe, 0x0022], few[:1]); case('a0s.'+name, L+[0xa0ff, 0x0011], few[:1])
    case('call', [0xa274, 3, 0x0021, 0xc704, 0xe7ff, 0x0011, 0xa272, 0xe7ff], few[:1])
    s.text('\r\n')

BASE = {0x44: 0xffffffff, 0x46: 0xffffffff, 0x40: 0x5a5a5a5a, 0x42: 0xc3c3c3c3, 0x41: 5, 0x43: 5, 0x51: 0, 0x50: 0, 0x45: 0,
        0x4a: 64, 0x4b: 0xc03, 0x48: VRAM+64*4+8, 0x4e: 64, 0x4f: 0xc03, 0x4c: VRAM+64*9+8}
CAP = (0x45, 0x48, 0x4a, 0x4b, 0x4c, 0x4e, 0x4f)

def pix_case(s, name, sets={}, ops=(), shift=0, image=True):
    """ops: list of (register, value) writes, or ('w', words) for instructions."""
    def body(a):
        regs = dict(BASE); regs.update(sets)
        for r, v in regs.items(): a.movi(0, v).out(r, 0)
        a(0xe7ff, 0xe7ff)
        for k, o in enumerate(ops):
            if o[0] == 'w': a(*o[1])
            elif o[0] == 'r': a.inp(0, o[1]).st(0, OUT+0x20+4*k)
            else: a.movi(0, o[1]).out(o[0], 0)
        a.movi(0, 2000).out(0xd, 0)(0xe7ff, 0xbffe)           # let it finish
        for k, r in enumerate(CAP): a.inp(0, r).st(0, OUT+4*k)
    s.b += P('<BBHHH', 13, LOCAL, VRAM >> 12, VRAM & 0xfff, 768)
    s.fill(LOCAL, OUT, 0x60, 0xee)
    s.write(CODE, 0, program(body)); run(s, name)
    s.dump(name+'.regs', LOCAL, OUT, 0x60)
    if image: s.dump(name+'.vram', LOCAL, VRAM, 64*12)

def part3(s):
    s.text('Pixel hardware'); s.b += b'\x0c'+bytes((x*3+y*37) & 255 for y in range(12) for x in range(64))
    n = 0
    def case(name, *a, **k):
        nonlocal n
        pix_case(s, 'pix.'+name, *a, **k); n += 1
        if n % 8 == 0: s.text('.')
    case('idle')
    for c in (0x60, 0x61, 0x62, 0x69, 0x6a, 0x74, 0x75, 0x78, 0x79, 0x7c, 0x7d):
        for v in (0, 1, 3, 9): case('%02x.v%d' % (c, v), {}, [(c, v)])
    for d in range(16): case('75.dir%x' % d, {0x4b: 0xc00 | d}, [(0x75, 3)]); case('78.dir%x' % d, {}, [(0x78, d)])
    for b in range(4, 14): 
        for c, v in ((0x75, 3), (0x78, 1), (0x60, 0), (0x7c, 3)): case('mode%d.%02x' % (b, c), {0x4b: 0xc03 ^ 1 << b}, [(c, v)])
        case('smode%d' % b, {0x4f: 0xc03 ^ 1 << b}, [(0x7c, 3)])
    for m in range(32): case('mix%d' % m, {0x41: m}, [(0x75, 23)])
    for m in range(8):
        case('cmp%d' % m, {0x51: m, 0x50: 0xb5b5b5b5}, [(0x75, 40)]); case('cmpv%d' % m, {0x51: m, 0x50: 0x33}, [(0x75, 40)])
    for v in (0x80000000, 0x00000001, 0xf0f01234): case('pat%x' % v, {0x46: v}, [(0x75, 39)])
    for v in (0x0f0f0f0f, 0x01, 0x80000000): case('mask%x' % v, {0x44: v}, [(0x75, 9)])
    for l in (0, 7, 15, 31):
        for c in (0x74, 0x75): case('txt%d.%02x' % (l, c), {0x45: l, 0x46: 0}, [(c, 0xa53c96f1)] if c == 0x74 else [(c, l)])
    for f in (1, 2, 3):
        for k in (0, 1, 3): case('bpp%d.%d' % (f, k), {0x4b: 0xc03 | f << 8, 0x48: (VRAM+64*4 << f)+k, 0x40: 0x12345678}, [(0x75, 4)])
    for c in (0x75, 0x7c, 0x7d, 0x79, 0x69, 0x6a):
        for m in (0xc03, 0x403, 0x803, 0x3, 0x1c03, 0x2c03): case('blt%02x.%x' % (c, m), {0x4b: m, 0x4f: m, 0x46: 0}, [(c, 6)])
    for r in (0x6c, 0x6d, 0x6e): case('rd%02x' % r, {}, [('r', r), ('r', r), ('r', r)]); case('rdn%02x' % r, {0x4b: 3, 0x4f: 3}, [('r', r), ('r', r)])
    # Bresenham steps: error in r0, increments in r6 and r7
    for d in (0, 2, 4, 8, 0xe):
        for m in (0xc00, 0x1c00):
            L = [0x3030, 0xfffd, 0xffff, 0x3036, 0xfffa, 0xffff, 0x3037, 4, 0, 0x3035, 5, 0, 0x98d5, 0xe7ff, 0xe7ff, 0xa0ff, 0x5460]
            case('line%x.%x' % (d, m), {0x4b: m | d}, [('w', L), ('w', [0x8d00, (OUT+0x40) & 0xffff, OUT >> 16])])
    s.text('\r\n')

if __name__ == '__main__':
    s = Script()
    part1(s); part2(s); part3(s)
    if len(sys.argv) > 1:
        import part4; part4.add(s, sys.argv[1])
    s.out(0x0c, 0x0c); s.waitctl('final'); s.b.append(0)
    open('IATEST.DAT', 'wb').write(s.b); json.dump(s.res, open('IATEST.json', 'w'))
    print('script %d bytes, results %d bytes, %d items' % (len(s.b), s.n+16, len(s.res)))
