#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest4.asm, and IATEST4.json describing the results.

usage: gen4.py IMGAIDOS.SYS
Part 1 reads the ROM, in particular the half that earlier tests missed.
Part 2 repeats the pixel tests of test 3, this time at 8 bits per pixel.
Part 3 covers arithmetic mixes, color compare and other pixel sizes.
Part 4 covers the two unknown instructions, sync signals, speeds and the memory window.
Part 5 runs IBM's program, which copies the normal VGA picture into card memory, and
leaves it running so that the normal picture comes back."""
import json, struct, sys
sys.path[:0] = ['/home/claude/ia/hw3', '/home/claude/ia/hw', '/home/claude/ia/re', '/home/claude/work']
import gen, gen3
from gen import P, CODE, LOCAL, IN, OUT, VRAM, Asm, program
from gen3 import Script, registers, go, ibm, reset, C1, D1, DATA1

def romcheck(s, name): s.b += bytes([21]); s.got(name, 1)
def rle(s, name, m, page, pages, runs): s.b += P('<BBHHH', 22, m, page, pages, runs); s.res.append((name, 'rle'))
def video(s, m): s.b += bytes([23, m])
def timed(s, name): s.b += bytes([24]); s.got(name, 2)

def part_rom():
    s = Script(); s.text('Part 1: ROM\r\n')
    for r in range(0, 0x80, 2): s.inp('found.%02x' % r, r)         # the registers as DOS left them
    def upper(name, pages=(0, 1), bytewise=False):
        for p in pages:
            s.out(6, p); romcheck(s, '%s.p%d.check' % (name, p)); s.dump('%s.p%d' % (name, p), 0, p << 12, 0x1000)
            if bytewise: s.bdump('%s.p%d.bytes' % (name, p), 0, p << 12, 0x1000)
    s.out(0, 0); upper('asfound')
    def like_rom():                                                # what the ROM itself writes just before it calls its other half
        s.out(0x22, 8); s.out(0x20, 0x82); s.out(0, 0)
    like_rom(); upper('like', (0, 1, 2, 3, 7), True)
    registers(s, 'after'); like_rom(); upper('reset')
    s.out(6, 0); s.dump('lower', 0, 0, 0x1000, 7)
    for m in (0x01, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80): s.out(0, m); s.out(6, 0); romcheck(s, 'mode%02x.check' % m); s.dump('mode%02x' % m, m, 0, 0x40)
    s.out(0, 0)
    # the extended window, if any, and what every register reads after a reset
    for r in range(0, 0x80, 2): s.inp('reset.%02x' % r, r)
    for k in range(0x40): s.out(0x28, k); s.inp('index.%02x' % k, 0x2a)
    small = program(lambda a: a.movi(1, 0x12345678).st(1, gen.OUT))
    registers(s, 'start'); gen3._write(s, CODE, 0, small); s.fill(LOCAL, OUT, 0x10, 0xee); go(s, 'start'); s.dump('start.out', LOCAL, OUT, 0x10)
    s.gate(1)
    return s

def part_pixels():
    s = Script(); s.programs = True
    base, case = dict(gen.BASE), gen.pix_case
    for r in (0x4b, 0x4f): gen.BASE[r] |= 0x300                 # bits 8-9 = 3: 8 bits per pixel
    def pix(s_, name, sets={}, ops=(), **k):
        if name.startswith('pix.bpp'): return                      # part 3 does these
        one_bit = name.startswith(('pix.mode', 'pix.smode'))       # these change single bits, also bits 8 and 9
        sets = {r: v if r not in (0x4b, 0x4f) else v ^ 0x300 if one_bit else v | 0x300 for r, v in sets.items()}
        case(s_, name, sets, ops, **k)
    gen.pix_case = pix; gen.part3(s); gen.pix_case = case; gen.BASE.clear(); gen.BASE.update(base)
    return s

def ramp(y, x): return (x*4+(y & 3)) & 255                         # rows of four hold every value once
def swap(d): return bytes(d[i ^ 1] for i in range(len(d)))
def pattern(s, f): s.b += b'\x0c'+swap(bytes(f(y, x) for y in range(12) for x in range(64)))
def draw(s, name, writes):
    """Registers and commands in the order given, on the current pattern."""
    def body(a):
        for r, v in {0x44: 0xffffffff, 0x46: 0xffffffff, 0x41: 5, 0x43: 5, 0x40: 0, 0x42: 0, 0x51: 0, 0x50: 0, 0x45: 0, 0x4a: 64, 0x4e: 64, 0x4b: 0xf03, 0x4f: 0xf03, 0x48: VRAM, 0x4c: VRAM}.items(): a.movi(0, v).out(r, 0)
        k = 0
        for w in writes:
            if w[0] == 'r': a.inp(0, w[1]).st(0, OUT+4*k); k += 1
            else: a.movi(0, w[1]).out(w[0], 0)
        a.movi(0, 3000).out(0xd, 0)(0xe7ff, 0xbffe)
        for n, r in enumerate((0x45, 0x48, 0x4c)): a.inp(0, r).st(0, OUT+0x20+4*n)
    s.b += P('<BBHHH', 13, LOCAL, VRAM >> 12, VRAM & 0xfff, 768); s.fill(LOCAL, OUT, 0x30, 0xee)
    s.write(CODE, 0, program(body)); gen.run(s, name, 6); s.dump(name+'.regs', LOCAL, OUT, 0x30); s.dump(name+'.vram', LOCAL, VRAM, 768)

def part_mixes():
    s = Script(); s.programs = True; s.text('Mixes and color compare'); n = [0]
    def case(name, w):
        draw(s, name, w); n[0] += 1
        if n[0] % 8 == 0: s.text('.')
    pattern(s, ramp)
    def rows(colors): return [x for k, c in enumerate(colors) for x in ((0x48, VRAM+k*256), (0x40, c*0x01010101), (0x75, 255))]
    A, B = (0x5a, 0xc3, 0x10), (0xf0, 0x01, 0x80)
    for m in range(32):
        case('mix%d.a' % m, [(0x41, m)]+rows(A))
        if m >= 16: case('mix%d.b' % m, [(0x41, m)]+rows(B))
    for m in (0x20, 0x25, 0x35, 0x45, 0x85, 0x105): case('mixhi%x' % m, [(0x41, m)]+rows(A))
    for m in (16, 17, 18, 20, 24, 28): case('mixmask%d' % m, [(0x41, m), (0x44, 0x3c3c3c3c)]+rows(A))
    for f in range(16):
        case('cmp%d' % f, [(0x51, f), (0x50, 0x40404040)]+rows(A))
    for f in range(8):
        case('cmpneg%d' % f, [(0x51, f), (0x50, 0xc0c0c0c0)]+rows(A))
        case('cmpmask%d' % f, [(0x51, f), (0x50, 0x40404040), (0x44, 0x0f0f0f0f)]+rows(A))
        case('cmpbg%d' % f, [(0x51, f), (0x50, 0x40404040), (0x46, 0x0f0f0f0f), (0x42, 0xa5a5a5a5), (0x43, 5)]+rows(A))
        case('cmpcopy%d' % f, [(0x51, f), (0x50, 0x40404040), (0x4c, VRAM+7), (0x48, VRAM+256), (0x7d, 61), (0x79, 61)])
    # smaller pixels.  The pattern is a different byte everywhere, so positions show
    pattern(s, lambda y, x: (x*3+y*37) & 255)
    for l in (0, 1, 2):
        mode, per = 0xc03 | l << 8, 3-l; b = VRAM+128 << per; c = 0x1b1b1b1b if l == 1 else 0x12345678
        S = [(0x4b, mode), (0x4f, mode), (0x4a, 64 << per), (0x4e, 64 << per), (0x40, c), (0x42, ~c & 0xffffffff)]
        for k in (0, 1, 3): case('bpp%d.run%d' % (l, k), S+[(0x48, b+k), (0x75, 4)])
        case('bpp%d.one' % l, S+[(0x48, b+1), (0x4b, mode | 0x800), (0x60, 0)]); case('bpp%d.onebg' % l, S+[(0x48, b+1), (0x4b, mode & ~0x800), (0x60, 0)])
        case('bpp%d.pat' % l, S+[(0x46, 0xf0f01234), (0x48, b+2), (0x75, 39)]); case('bpp%d.txt' % l, S+[(0x45, 15), (0x48, b+2), (0x74, 0xa53c96f1)])
        case('bpp%d.data' % l, S+[(0x48, b+2), (0x69, 0x87654321), (0x69, 0xffffffff), (0x69, 1)])
        case('bpp%d.read' % l, S+[(0x4c, b+1)]+[('r', 0x6d)]*6)
        for n1 in (9, 31, 61, 255, 495, 511, 512, 700): case('bpp%d.copy%d' % (l, n1), S+[(0x4c, b+3), (0x48, (VRAM+384 << per)+1), (0x7d, n1), (0x79, n1)])
        case('bpp%d.xor' % l, S+[(0x41, 6), (0x48, b), (0x75, 63)])
        for m in range(16, 32): case('bpp%d.mix%d' % (l, m), S+[(0x41, m), (0x48, b), (0x75, 127)])
        case('bpp%d.mask' % l, S+[(0x44, 0x5), (0x48, b), (0x75, 63)])
    # copies between sizes, overlapping and backwards; long runs at 8 bits; the pattern through 7D/79
    case('mixed.1to8', [(0x4f, 0xc03), (0x4c, VRAM+128 << 3), (0x7d, 31), (0x79, 31)]); case('mixed.8to1', [(0x4b, 0xc03), (0x48, VRAM << 3), (0x4c, VRAM+128), (0x7d, 31), (0x79, 31)])
    for n1 in (62, 63, 64, 127, 128, 255): case('copy8.%d' % n1, [(0x4c, VRAM+256), (0x7d, n1), (0x79, n1)])
    case('copy8.back', [(0x4b, 0xf0b), (0x4f, 0xf0b), (0x48, VRAM+60), (0x4c, VRAM+300), (0x7d, 40), (0x79, 40)])
    case('copy8.pat', [(0x46, 0xf0f01234), (0x42, 0x77777777), (0x43, 6), (0x4c, VRAM+256), (0x7d, 40), (0x79, 40)])
    case('copy8.bgmix', [(0x4b, 0x703), (0x43, 6), (0x4c, VRAM+256), (0x7d, 40), (0x79, 40)])
    case('data.high', [(0x68, 0x11223344), (0x69, 0x11223344), (0x6a, 0x55667788)]); case('reg47', [(0x47, 0xffffffff), (0x75, 9)])
    # 45 as IBM's program reads it after drawing; 76, which it writes in one place
    for c in (0x60, 0x75, 0x74, 0x76, 0x7b, 0x7e, 0x7f, 0x63, 0x64, 0x65, 0x66, 0x67, 0x6b, 0x70, 0x71, 0x72, 0x73, 0x7a):
        case('any%02x' % c, [(0x45, 9), (0x40, 0x5a5a5a5a), (0x42, 0xc3c3c3c3), (0x46, 0xf0f01234), (0x48, VRAM+70), (0x4c, VRAM+300), (c, 0xa53c0005), ('r', 0x45), ('r', 0x48), ('r', 0x4c)])
    s.text('\r\n'); return s

def part_cpu():
    s = Script(); s.programs = True; s.text('Processor, sync signals and speed'); n = [0]
    def one(name, body, size, t=9, clear=True):
        s.fill(LOCAL, OUT, size, 0xee); s.write(CODE, 0, program(body)); gen.run(s, name, t); s.dump(name+'.out', LOCAL, OUT, size); n[0] += 1
        if n[0] % 8 == 0: s.text('.')
    # values: r1, r2, then RH and RL, both written directly and as left by a multiplication
    M = 0xffffffff
    V = [(7, 100, 0, 0), (7, 100, 0, 5), (7, 100, 5, 0), (7, 100, 1, 2), (100, 7, 1, 2), (1, 0, 1, 0), (1, 0, 0, 9), (1, 1, 1, 1), (2, 0, 1, 0), (3, 0, 1, 0), (3, 1, 1, 0), (3, 0, 0, 1),
         (0x10000, 0, 1, 0), (0x10000, 5, 1, 0x20000), (0x12345678, 0x9abcdef0, 0x1111, 0x2222), (0x12345678, 0x9abcdef0, 0x2222, 0x1111), (0x80000000, 0, 1, 0), (0x80000001, 3, 1, 7), (M, M, 0, 1), (M, M, 1, 0),
         (M, 1, M, M), (5, M, M, M-4), (M-4, 17, 0, 100), (5, M-16, M, M-99), (M-4, M-16, 3, 4), (0, 5, 1, 2), (0, 0, 0, 0), (10, 0, 9, 0), (10, 0, 10, 0), (10, 0, 11, 0), (1000, 123456, 999, 0), (1000, 123456, 0, 999), (0x7fffffff, 0x7fffffff, 0x3fffffff, 1), (1, 0x80000000, 0, 0), (2, 0x80000000, 1, 0x80000000), (17, 1 << 20, 3, 1 << 30)]
    for h in (0x29, 0x2d, 0x21, 0x25, 0x31, 0x35):
        for way in (0, 1):
            if way and h not in (0x29, 0x2d): continue
            for part in range(0, len(V), 12):
                def body(a):
                    a.movi(8, OUT)
                    for x, y, rh, rl in V[part:part+12]:
                        if way: a.movi(1, rh | 1).movi(2, rl)(0x3521)      # mulu leaves its product in RH and RL
                        else: a.movi(3, rh).out(8, 3).movi(3, rl).out(9, 3)
                        a.inp(5, 8).inp(6, 9).movi(1, x).movi(2, y)(h << 8 | 0x21).inp(3, 8).inp(4, 9)
                        for r in (5, 6, 1, 2, 3, 4): a(0x6d00 | r << 4 | 8)
                one('op%02x.%d.%d' % (h, way, part), body, 12*24)
        def flags(a):
            a.movi(12, 0).movi(13, 1); at = OUT
            for x, y, rh, rl in (V[0], V[13], V[23], V[25]):
                for c in range(8):
                    a.movi(3, rh).out(8, 3).movi(3, rl).out(9, 3).movi(1, x).movi(2, y)(h << 8 | 0x21)(0xc000 | c << 8 | 4).stb(12, at)(0xc703).stb(13, at); at += 1
        one('op%02x.flags' % h, flags, 32)
    # division by zero, "store if negative" after an overflow, and conditions after loads with 32-bit addresses
    def conds(name, setups):
        def body(a):
            a.movi(12, 0).movi(13, 1).movi(8, IN); at = OUT
            for st in setups:
                for c in range(8): a(*st)(0xc000 | c << 8 | 4).stb(12, at)(0xc703).stb(13, at); at += 1
        s.write(LOCAL, IN, bytes([1, 2, 0xf3, 0x84, 0, 0, 0, 0])); one(name, body, (len(setups)*8+15) & ~15)
    mv = lambda r, v: [0x3030 | r, v & 0xffff, v >> 16]
    conds('mem32', [[0x8010 | 8, 0, 0], [0x8410 | 8, 0, 0], [0x8810, IN & 0xffff, IN >> 16], [0x8c10, IN & 0xffff, IN >> 16], [0x8c10, IN+4 & 0xffff, IN >> 16]])
    def storebit(a):
        k = 0
        for x, y in ((0x7fffffff, 0xffffffff), (0x80000000, 1), (5, 3), (3, 5)):
            for op in (0x2241, 0x4231): a.movi(1, 0).movi(3, 4).movi(5, x).movi(6, y)(0x5965)(op).st(1, OUT+4*k); k += 1
    one('storebit', storebit, 32)
    # external conditions, sampled quickly and then over about half a second.  In
    # states 1 and 2 the display registers hold what IBM's program loads for this monitor:
    # state 1 is 1024x768 and state 2 is 1600x1200 interlaced.
    setups = [[]]+json.load(open('display.json'))
    def sample(c, show, slow):
        def body(a):
            for r, v in setups[show]: a.movi(0, v).out(r, 0)
            a.movi(8, OUT)
            if not slow: a.movi(0, 2047).out(0xd, 0)(0x1000)(0xe000 | c << 8 | 1)(0x1010)(0x6900 | 8)(0xbffb)
            else:
                # r3 counts passes, r4 is the last state, 200 changes at most
                a.movi(3, 0).movi(4, 0).movi(6, 200).movi(7, 0x40000)
                top = len(a.w)
                a(0x0013, 0x1000, 0xe000 | c << 8 | 1, 0x1010, 0x5904, 0xc100 | 4, 0x5104, 0x6d38, 0x1416, 0xc100 | 3, 0x5973, 0xe100 | 0, 0)
                a.w[-1] = (top-len(a.w)) & 0xffff
        one('sync%d.%d.%s' % (c, show, 'slow' if slow else 'fast'), body, 800 if slow else 2048, 36)
    for show in range(3):
        for c in range(8, 16): sample(c, show, 0); sample(c, show, 1)
        def status(a):
            for r, v in setups[show]: a.movi(0, v).out(r, 0)
            a.movi(8, OUT).movi(0, 0x3ff).out(0xd, 0)(0x9140)(0x6b00 | 8)(0xbffd)
        one('status%d' % show, status, 2048)
        def rdregs(a):
            for r, v in setups[show]: a.movi(0, v).out(r, 0)
            a.movi(8, OUT).movi(9, 0)
            for k in range(32): a.movi(9, k).out(0x14, 9).inp(0, 0x15)(0x6d08)
            for k in range(16): a.movi(9, k).out(0x11, 9).inp(0, 0x10)(0x6d08)
        one('dsregs%d' % show, rdregs, 192)
    def ioread(a):
        a.movi(8, OUT)
        for k in range(0x60): a(0x9000 | k << 4)(0x6d08)
    one('ioregs', ioread, 384)
    # speeds: 4000 passes of each
    unroll = 8
    T = {'empty': [], 'nop': [0xe7ff]*unroll, 'add': [0x4121]*unroll, 'movi': mv(1, 5)*unroll, 'mulu': [0x3521]*unroll, 'divu': [0x2521]*unroll, 'shift': [0x2351]*unroll,
         'branch': [0xc701, 0xe7ff]*unroll, 'nottaken': [0xc701 | 0x2000]*unroll, 'ld.dram': [0x6419]*unroll, 'st.dram': [0x6519]*unroll, 'ldb.dram': [0x6019]*unroll, 'ld.vram': [0x641a]*unroll, 'st.vram': [0x651a]*unroll,
         'ld.pair': [0x6419, 0xe7ff, 0xe7ff, 0xe7ff]*unroll, 'st.pair': [0x651a, 0xe7ff, 0xe7ff, 0xe7ff, 0xe7ff, 0xe7ff]*unroll, 'inp': [0x9480]*unroll, 'out': [0x9c00 | 0]*unroll,
         'pix60': [0x9e00]*unroll, 'pix61': [0x9e10]*unroll, 'run0': [0x9f50]*unroll, 'run63': [0x9f50 | 3]*unroll, 'run255': [0x9f50 | 4]*unroll, 'run63xor': [0x9f50 | 3]*unroll, 'run63.1bpp': [0x9f50 | 3]*unroll, 'run255.1bpp': [0x9f50 | 4]*unroll,
         'copy61': [0x9fd0 | 5, 0x9f90 | 5]*unroll, 'copy7': [0x9fd0 | 6, 0x9f90 | 6]*unroll, 'txt16': [0x9450 | 0x800 | 7, 0x9f40]*unroll, 'read6d': [0x96d0]*unroll}
    for name, w in T.items():
        drawing = any(k in name for k in ('pix', 'run', 'copy', 'txt', 'read'))
        passes = 500 if drawing else 8000
        def body(a):
            for r, v in {0x44: M, 0x46: M, 0x41: 6 if 'xor' in name else 5, 0x43: 5, 0x40: 0, 0x42: 0, 0x51: 0, 0x45: 0, 0x4a: 1024, 0x4e: 1024, 0x4b: 0xc03 if '1bpp' in name else 0xf03, 0x4f: 0xf03, 0x48: VRAM, 0x4c: VRAM}.items(): a.movi(0, v).out(r, 0)
            for r, v in ((0, 0), (1, 3), (2, 100), (3, 63), (4, 255), (5, 61), (6, 7), (7, 15), (8, passes-1), (9, 0x700000), (10, VRAM+0x8000)): a.movi(r, v)
            a.out(0xd, 8); top = len(a.w)
            if drawing: a.movi(11, VRAM).out(0x48, 11).out(0x4c, 11)
            a(*w); a(0xbf00 | (top-len(a.w)-1) & 0xff)
            a.inp(0, 0x48)                                          # waits for the pixel hardware
        s.write(CODE, 0, program(body)); data = s.b[s.mark:]; del s.b[s.mark:]
        s.b += s.pending; s.pending = b''; reset(s, 'time.'+name); gen3.reload(s); s.b += data; s.out(8, 0x3f); timed(s, 'time.'+name); s.wait('time.%s.run' % name, 36); s.b += b'\x14'; s.mark = len(s.b)
    # what each bit of the window mode register does
    s.write(LOCAL, IN, bytes(range(0x40)))
    for m in (0x01, 0x21, 0x41, 0x61, 0x81, 0x11, 0x09, 0x05, 0x60, 0x40, 0x20): s.dump('win%02x.w' % m, m, IN, 16); s.bdump('win%02x.b' % m, m, IN, 16)
    for m in (0x41, 0x61, 0x01, 0x21): s.fill(LOCAL, IN, 16, 0); s.bwrite(m, IN+1, b'\x11\x22\x33'); s.dump('winw%02x' % m, LOCAL, IN, 16)
    s.text('\r\n'); return s

def part_vga():
    """IBM's program, idle, shows the VGA picture by copying it to card memory."""
    s = Script(); s.text('Test pictures: colored bars, characters, bars\r\n')
    video(s, 0x13); ibm(s, 'vga'); go(s, 'vga', 54)
    for name, m in (('13', None), ('12', 0x12), ('03', 0x03)):
        if m is not None: video(s, m)
        s.delay(72)
        rle(s, 'vga%s.card' % name, LOCAL, 0, 256, 24000); s.dump('vga%s.vars' % name, LOCAL, DATA1, len(D1)+16 & ~15)
        s.delay(18)
    s.text('Normal picture is back.\r\n'); return s

if __name__ == '__main__':
    parts = [part_rom(), part_pixels(), part_mixes(), part_cpu(), part_vga()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST4.json', 'w'))
