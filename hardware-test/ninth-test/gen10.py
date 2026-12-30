#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest8.asm, and IATEST8.json describing the results.

Everything about the Image Adapter/A that the emulation still infers or has
never compared with a real card:
 1  the memory window at 8 KB, byte order of instruction RAM, which PC register
    shows what the processor sends, and the watch on ports of the PC
 2  the display status register over whole pictures
 3  every known instruction with a constant or two registers, on random values
 4  loads and stores of every form, at every alignment; jumps and calls
 5  long random sequences of instructions, to find what single ones do not show
 6  instruction words of which nothing is known, one at a time
 7  random drawing commands
 8  checksums of simple pictures
 9  puts the normal picture back
All programs are generated here; none of IBM's code is in parts 1 to 8."""
import json, random, struct, sys
sys.path[:0] = ['/home/claude/ia/hw10', '/home/claude/ia/hw8', '/home/claude/ia/hw5', '/home/claude/ia/hw4', '/home/claude/ia/hw3', '/home/claude/ia/hw', '/home/claude/ia/re', '/home/claude/work']
import gen, gen3, gen4, gen5, gen8
from gen import P, LOCAL, CODE, IN, OUT, VRAM, Asm, program
from gen3 import Script, registers, ibm, go, reset
from gen5 import ROMMODE, display, palette, spd
from gen8 import signature, save, bios, noise
STATES = [[]]+json.load(open('/home/claude/ia/hw4/display.json'))
M = 0xffffffff
NOP = 0xe7ff

class S(Script):
    count = 0
    def tick(s):
        s.count += 1
        if s.count % 8 == 0: s.text('.'); save(s); s.mark = len(s.b)
    def raw(s, name, mode, first, last, page, off, n):
        s.b += P('<BBBBHHH', 33, mode, first, last, page, off, n); s.got(name, n)
    def rawput(s, mode, first, last, page, off, d): s.b += P('<BBBBHHH', 34, mode, first, last, page, off, len(d))+d
    def mem(s, name, op, seg, off, v=0):
        s.b += P('<BBHHB', 35, op, seg, off, v)
        if op: s.got(name, 1)

def start(text):
    s = S(); s.text(text+'\r\n'); s.programs = True; return s

def case(s, name, code, data, size, t=3, fill=0xee):
    """load data and program, run, collect size bytes"""
    s.fill(LOCAL, OUT, size, fill)
    if data: s.write(LOCAL, IN, data)
    s.write(CODE, 0, code); gen.run(s, name, t); s.dump(name+'.out', LOCAL, OUT, size); s.tick()
def L(v): return P('<HH', v >> 16 & 0xffff, v & 0xffff)      # a longword as the processor sees it, written with mode 61h

# ---------------------------------------------------------------- part 1
def part_window():
    s = S(); s.text('Part 1: memory window and watch\r\n')
    small = program(lambda a: a.movi(1, 0x12345678).st(1, OUT))
    registers(s, 'start'); gen3._write(s, CODE, 0, small); s.fill(LOCAL, OUT, 0x10, 0xee); go(s, 'start'); s.dump('start.out', LOCAL, OUT, 0x10)
    s.b += bytes([17, 1])                                     # nothing else if the card does not answer
    s.out(0x0c, 0x0c); s.waitctl('halt')
    for p in range(0x20, 0x26): s.write(LOCAL, p << 12, bytes([p, 0x11, p, 0x22, p, 0x33, p, 0x44])); s.write(LOCAL, (p << 12)+0xff8, bytes([p, 0x55, p, 0x66, p, 0x77, p, 0x88]))
    for p in range(0x70, 0x76): s.write(CODE, p << 12, bytes([p, 0x91, p, 0x92, p, 0x93, p, 0x94]))
    half = {0: 'l', 1: 'u', 0xff: '0'}
    # never first = 0: the window might then cover the PC's own memory
    for first in (0, 1):
        for last in (0, 1, 0xff):
            w = half[first]+half[last]
            for m in (0x61, 0x21, 0x63, 0x00, 0x40):
                for pg in ((0x20, 0x21) if not m & 2 else (0x70, 0x71)):
                    for off in (0, 0x1000): s.raw('win.%s.%02x.%x.%x' % (w, m, pg, off), m, first, last, pg, off, 8)
            s.fill(LOCAL, 0x22000, 0x2000, 0)
            for off in (0x100, 0x1100): s.rawput(0x61, first, last, 0x22, off, bytes([0xa1, off >> 12, 0xb2, 0xc3]))
            for a in (0x22100, 0x23100): s.dump('put.%s.%x' % (w, a), LOCAL, a, 8)
    s.raw('win.end', 0x61, 0, 1, 0x20, 0xff8, 16)
    # byte order in instruction RAM
    data = bytes((0x1b*k+0x25) & 255 for k in range(16))
    for m in range(0x03, 0x80, 4):
        s.write(CODE, 0x70000, data); s.dump('code.r%02x' % m, m, 0x70000, 16); s.bdump('code.b%02x' % m, m, 0x70000, 16)
        s.fill(CODE, 0x70000, 16, 0); s.write(m, 0x70000, data); s.dump('code.w%02x' % m, CODE, 0x70000, 16)
        s.fill(CODE, 0x70000, 16, 0); s.bwrite(m, 0x70001, data[:3]); s.dump('code.v%02x' % m, CODE, 0x70000, 16)
    s.programs = True; s.mark = len(s.b)
    # what the PC sees of values the processor sends, and the other way round
    def regs(name): 
        for r in range(0, 0x30, 2):
            if r not in (0x20, 0x2a): s.inp('%s.%02x' % (name, r), r)
    for io in (None, 0x0c, 0x0e):
        def body(a):
            a.movi(1, 0x9abcdef1)
            if io: a.out(io, 1)
            a.movi(1, 0x55aa1234).st(1, OUT)(NOP, 0xc7fe, NOP)
        s.fill(LOCAL, OUT, 16, 0xee); s.write(CODE, 0, program(body)); gen.run(s, 'send%s' % io, 1); regs('send%s' % io); s.dump('send%s.out' % io, LOCAL, OUT, 16); s.tick()
    def body(a): a.movi(8, OUT); [a.inp(0, r)(0x6d08) for r in (1, 2, 3, 4, 5, 6, 7, 0xa, 0xb, 0xe, 0x12, 0x13)]
    data = b''; s.fill(LOCAL, OUT, 48, 0xee); s.write(CODE, 0, program(body)); s.out(0x0e, 0x1234); s.out(0x10, 0x5678); gen.run(s, 'receive', 2); s.dump('receive.out', LOCAL, OUT, 48)
    s.out(0x0e, 0); s.out(0x10, 0); s.mark = len(s.b)
    # does the card's reset clear requests to the PC?
    s.out(8, 0xffff); s.write(CODE, 0, program(lambda a: a)); gen.run(s, 'request', 2); s.inp('request.before', 8)
    s.out(0x0c, 0x0c); s.inp('request.halted', 8); s.out(0x1e, 1); s.inp('request.during', 8); s.out(0x1e, 0); s.inp('request.after', 8); s.out(8, 0xffff); s.mark = len(s.b)
    # the watch
    def watch(name, flags, mode, events, first=0x800003c8, last=0x800003c9, irq=0):
        v = [0xa270, 0, 0x40, 0xa270, 0, 0x100]+[NOP]*26
        a = Asm()(*v)(0x3860, 0x0100, NOP).movi(0, 0xf).out(0x14, 0).movi(0, 0xc0).out(0x15, 0)
        a.movi(9, 0).st(9, OUT+0x10).st(9, OUT+0x14).movi(5, first).out(5, 5).movi(5, last).out(6, 5).movi(5, mode).out(7, 5)
        a.movi(6, M).movi(7, 0).movi(3, flags).out(0, 3)
        top = len(a.w)
        a.inp(0, 0).st(0, OUT)(0x4006)(0x4407)                # flags now, always, ever
        a.st(6, OUT+4).st(7, OUT+8)(0x0019).st(9, OUT+0xc)
        a.w += [0xc700, (top-len(a.w)-2) & 0xffff]
        while len(a.w) < 0x80: a.w.append(NOP)
        # an interrupt leaves its mark and stays here with interrupts off
        a(0x3860, 0x0100).inp(0, 0).st(0, OUT+0x10).movi(1, 0x1234abcd).st(1, OUT+0x14)(NOP, 0xc7fe, NOP)
        s.fill(LOCAL, OUT, 0x20, 0xee); s.write(CODE, 0, a.bytes()); data = s.b[s.mark:]; del s.b[s.mark:]; s.b += s.pending; s.pending = b''; reset(s, name); gen3.reload(s); s.b += data
        s.out(0x0a, 0); s.out(8, 0xffff); s.out(0x0c, 8); s.delay(0)
        def look(k): s.inp('%s.%s.status' % (name, k), 8); s.inp('%s.%s.0e' % (name, k), 0x0e); s.inp('%s.%s.10' % (name, k), 0x10); s.dump('%s.%s' % (name, k), LOCAL, OUT, 0x18)
        look('armed')
        for k, (en, ev) in enumerate(events):
            if ev[0] == 'port': s.b += bytes([29, 1, ev[1], ev[2] & 255, ev[3]]); ev[1] and s.got('%s.%d.in' % (name, k), 1)
            elif ev[0] == 'mem': s.mem('%s.%d.in' % (name, k), ev[1], ev[2], ev[3], ev[4])
            elif ev[0] == 'ack': s.out(8, ev[1])
            look('%d.%s' % (k, en))
        s.out(0x0c, 0x0c); s.waitctl(name+'.end', 1); s.mark = len(s.b); s.tick()
    idx, dat, rd = ('port', 0, 0x3c8, 5), ('port', 0, 0x3c9, 21), ('port', 1, 0x3c9, 0)
    full = [('index', idx), ('data', dat), ('ack4', ('ack', 4)), ('data2', dat), ('data3', dat), ('ackall', ('ack', 0xffff)), ('read', rd), ('mask', ('port', 0, 0x3c6, 0xff)), ('seq', ('port', 0, 0x3c4, 1))]
    for f in (0, 0x80000, 0x20000, 0xa0000): watch('watch.f%x' % f, f, 2, full)
    short = [('index', idx), ('ack4', ('ack', 4)), ('data', dat)]
    for b in (18, 20, 23, 24): watch('watch.b%d' % b, 1 << b, 2, short)
    for f in (0x10000, 0x30000, 0x90000, 0xb0000, 0x50000, 0x110000): watch('watch.i%x' % f, f, 2, short)
    mix = [('index', idx), ('read', rd), ('memw', ('mem', 0, 0xb800, 0x3f00, 7)), ('memr', ('mem', 1, 0xb800, 0x3f00, 0))]
    for m in range(8): watch('watch.m%d' % m, 0x80000, m, mix)
    for m in range(8): watch('watch.v%d' % m, 0x80000, m, mix, 0x800bbf00, 0x800bbf03)
    watch('watch.data', 0x80000, 2, [('index', idx), ('data', dat)], 0x800003c9, 0x800003c9)
    watch('watch.nohigh', 0x80000, 2, [('index', idx), ('data', dat)], 0x3c8, 0x3c9)
    bios(s, 3); s.text('\r\n'); return s

# ---------------------------------------------------------------- part 2
def part_status():
    s = start('Part 2: display status. The monitor may click.')
    rom = [(0x14, 0x10)]+[(0x15, v) for v in ROMMODE[:14]]
    lists = {'none': [], 'vga': [], 'xga': STATES[1], 'high': STATES[2], 'rom': [(0x14, 0x0d), (0x15, 0)]+[x for r, v in ((4, 0x27), (7, 0x47)) for x in ((0x11, r), (0x10, v))]+rom+[(0x14, 15), (0x15, 0x28c0)]}
    del lists['vga']
    for n, l in lists.items():
        for mask, tag in ((0x3000, 'v'), (0x1000, 'vs'), (0x8000, 'x'), (0x0400, 'y'), (0x0200, 'z'), (0x4800, 'h')):
            def body(a):
                for r, v in l: a.movi(0, v).out(r, 0)
                # changes only: r3 counts passes since the start
                a.movi(8, OUT).movi(3, 0).movi(4, M).movi(6, 120).movi(7, 60000 if tag in ('v', 'vs', 'x', 'y') else 3000)
                top = len(a.w)
                a(0x0013).inp(0, 0x14)(0x2040, mask, 0)(0x5904, 0xc100 | 5, 0x5104)(0x6d38)(0x6d08)(0x1416, 0xc100 | 3)(0x5973, 0xe100, 0)
                a.w[-1] = (top-len(a.w)) & 0xffff
            case(s, 'status.%s.%s' % (n, tag), program(body), b'', 960, 36, 0)
    s.out(0x0c, 0x0c); s.waitctl('stop')
    for k in (0, 0xf, 0x26, 0x40, 0x80, 0xff):
        s.out(0x28, k)
        for j in range(6): s.inp('host28.%02x.%d' % (k, j), 0x28)
    bios(s, 3); s.text('\r\n'); return s

# ---------------------------------------------------------------- parts 3 and 4
R = random.Random(1994)
def value():
    k = R.randrange(8)
    if k == 0: return R.choice((0, 1, 2, M, 0x80000000, 0x7fffffff, 0x8000, 0x7fff, 0xffff, 0x10000, 0xffff8000, 0x8d80))
    if k <= 2: return R.getrandbits(R.choice((4, 8, 15, 16, 17, 31)))
    if k == 3: return -R.getrandbits(R.choice((4, 8, 15, 16))) & M
    return R.getrandbits(32)
SCRATCH = IN+0x800
ITEMS, REC = 10, 48
def data_table(shift=0, count=0):
    """r1, r2, r3, r4 and two values whose comparison sets the conditions before"""
    b = b''
    for k in range(ITEMS):
        x, y, z, w = (value() for _ in range(4))
        b += b''.join(L(v) for v in (x, y, z, w))+L(value())+L(value())
    return b
def loader(a, base):
    """subroutine: registers, memory and conditions before each run"""
    at = len(a.w)
    a.movi(6, 0x00010203).st(6, SCRATCH).movi(6, 0x84f58687).st(6, SCRATCH+4).movi(6, 0x88898a8b).st(6, SCRATCH+8)
    a.movi(3, 0).out(8, 3).movi(3, 0x1234567).out(9, 3)
    for r in range(1, 5): a(0x7c08 | r << 4, 4*(r-1))
    if base: a(0x2042, 7, 0).movi(6, SCRATCH)(0x4162)          # r2 = SCRATCH + 0..7
    a(0x7c08 | 5 << 4, 16)(0x7c08 | 7 << 4, 20)(0x5975)        # cmp r5,r7
    a(0xa272, NOP); return at
def block(a, words, sub):
    """run the instruction on ITEMS rows of the table; per row 8 bytes, whether
    each condition held, then r1-r3, r5, r6, RH, RL and 12 bytes of memory"""
    a.movi(8, IN).movi(9, OUT_AT[0]).movi(14, ITEMS-1)
    top = len(a.w)
    def load(): a(0xa274, (sub-len(a.w)-2) & 0xffff)
    for c in range(8):
        load(); a(*words)
        a(0xc000 | c << 8 | 2, 0x69c9, 0xc701, 0x69d9)
    load(); a(*words)(*[NOP]*20)
    for r in (1, 2, 3, 5, 6): a(0x6d09 | r << 4)
    a.inp(7, 8)(0x6d79).inp(7, 9)(0x6d79)
    for q in (0, 4, 8): a.ld(7, SCRATCH+q)(0x6d79)
    a(0x2008, 24)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
OUT_AT = [OUT]
def programs(s, prefix, ops, per, base=False):
    for k in range(0, len(ops), per):
        chunk = ops[k:k+per]
        def body(a):
            a.movi(12, 0).movi(13, 1)
            a(0xc700, 0); at = len(a.w); sub = loader(a, base); a.w[at-1] = len(a.w)-at
            for j, (_, w) in enumerate(chunk): OUT_AT[0] = OUT+j*ITEMS*REC; block(a, w, sub)
        code = program(body); assert len(code) < 0x1000, len(code)
        case(s, '%s.%d' % (prefix, k//per), code, data_table(), len(chunk)*ITEMS*REC, 6)
        s.ops.append(('%s.%d' % (prefix, k//per), [(n, list(w)) for n, w in chunk]))
def imm(n):
    v = value(); return [v & 0xffff] if n in (0, 1) else [] if n == 2 else [v & 0xffff, v >> 16] if n in (3, 4) else [R.choice((0, 1, 7, 8, 15, 16, 24, 31, R.randrange(32))) << 4]
def part_registers():
    s = start('Part 3: calculations'); s.ops = []; ops = []
    for h in range(0, 0x20, 4):
        for q in (0x08, 0x37): ops.append(('%02x.%02x' % (h, q), [(h << 8)+(q << 4) | 1]))
    for h in range(0x20, 0x40, 4):
        for n in (0, 1, 2, 3, 4, 6, 7):
            if n == 1 and h >= 0x34 or n == 4 and h >= 0x34 or n == 2 and h == 0x3c: continue
            if n == 6 and h in (0x34, 0x38, 0x3c): continue   # flags
            ops.append(('%02x.%x' % (h, n), [h << 8 | n << 4 | 1]+imm(n)))
    for h in range(0x21, 0x40, 4): ops += [('%02x.21' % h, [h << 8 | 0x21]), ('%02x.12' % h, [h << 8 | 0x12]), ('%02x.11' % h, [h << 8 | 0x11])]
    for h in range(0x22, 0x34, 4): ops.append(('%02x.b' % h, [h << 8 | R.randrange(16) << 4 | 1]))
    for h in range(0x23, 0x40, 4): ops.append(('%02x.s' % h, [h << 8 | R.randrange(1, 16) << 4 | 1]))
    for h in range(0x40, 0x60):
        if h in (0x54, 0x56, 0x5a, 0x5e): continue
        ops += [('%02x.21' % h, [h << 8 | 0x21]), ('%02x.11' % h, [h << 8 | 0x11])]
    R.shuffle(ops); programs(s, 'reg', ops, 6); s.text('\r\n'); return s
def part_memory():
    s = start('Part 4: memory, jumps and calls'); s.ops = []; ops = []
    # r2 is SCRATCH + 0..7 here; r1 is loaded or stored
    for h in range(0x60, 0x78): ops.append(('%02x' % h, [h << 8 | 0x12])); ops.append(('%02x.same' % h, [h << 8 | 0x22]))
    for h in range(0x78, 0x80): ops += [('%02x' % h, [h << 8 | 0x12, 3]), ('%02x.neg' % h, [h << 8 | 0x12, 0xfffe]), ('%02x.same' % h, [h << 8 | 0x22, 2])]
    for h in range(0x80, 0x88): ops += [('%02x' % h, [h << 8 | 0x12, 1, 0]), ('%02x.same' % h, [h << 8 | 0x22, 0xffff, 0xffff])]
    for h in range(0x88, 0x90): ops += [('%02x' % h, [h << 8 | 0x10, SCRATCH+k & 0xffff, SCRATCH >> 16]) for k in (1, 2)]
    # what follows a load or store at once
    for a, b in ((0x6412, 0x4113), (0x6512, 0x6432), (0x6512, 0x6512), (0x6412, 0x6412), (0x6c12, 0x6d12), (0x6112, 0x6032), (0x3521, 0x9091), (0x2521, 0x9091), (0x2921, 0x9081)): ops.append(('pair%04x.%04x' % (a, b), [a, b]))
    R.shuffle(ops); programs(s, 'mem', ops, 6, True)
    # jumps: every form, taken and not. r3 collects which instructions ran
    A = [0x0013, 0x0023, 0x0043, 0x0083, 0x0103]              # add 1, 2, 4, 8, 16 to r3
    def jump(name, make):
        def body(a):
            a.movi(3, 0).movi(5, 5).movi(6, 7).movi(12, 0)
            make(a)
            a.st(3, OUT).st(5, OUT+4).inp(7, 0xd).st(7, OUT+8).st(12, OUT+12)
        case(s, 'jump.'+name, program(body), b'', 16, 3)
    base = lambda a: len(a.w)
    for t in (0, 1):
        for inv in (0, 1):
            c = (1 << 4) | inv << 11                           # condition 1, equal
            cmp = 0x5955 if t else 0x5965
            for h, nm in ((0xa400, 'a4'), (0xa600, 'a6')):
                def mk(a):
                    a.movi(12, 2*(len(a.w)+3+3)); a(cmp, h | c | 12, A[0], A[1], A[2], A[3])
                jump('%s.%d%d' % (nm, t, inv), mk)
            for tt, nm in ((0, 'jmp'), (1, 'call')):
                def mk(a):
                    b = len(a.w); a(cmp, 0xa200 | c | tt, 0, 2*(b+7), A[0], A[1], A[2], A[3], A[4])
                jump('%s.%d%d' % (nm, t, inv), mk)
            jump('callr.%d%d' % (t, inv), lambda a: a(cmp, 0xa204 | c, 2, *A))
            for hi, nm in ((0xc1, 'b'), (0xe1, 'nb')):
                if not inv: jump('%s.%d' % (nm, t), lambda a: a(cmp, hi << 8 | 2, *A)); jump('%sl.%d' % (nm, t), lambda a: a(cmp, hi << 8, 2, *A))
            # a subroutine that returns conditionally
            jump('ret.%d%d' % (t, inv), lambda a: a(cmp, 0xa274, 2, A[4], 0xc704, A[0], 0xa202 | c, A[1], 0xa272, NOP))
    for k in (0, 1, 5):
        jump('bf.%d' % k, lambda a: a.movi(0, k).out(0xd, 0)(A[0], 0xbffe, A[4]))
        jump('a0.%d' % k, lambda a: a.movi(0, k).out(0xd, 0)(A[0], 0xa0fe, A[1], A[4]))
    for n in (0, 3, 15):                                       # conditions 16-31 are flags 0-15
        for v in (0, 1): jump('flag%d.%d' % (n, v), lambda a: a.movi(0, v << n).out(0, 0)(0xd000 | n << 8 | 2, *A))
    # which address bits above the 8 MB of the card matter (reads only)
    for k in range(23, 31):
        def far(a):
            a.movi(1, 0x5a5a0000 | k).st(1, SCRATCH).ld(3, SCRATCH | 1 << k).ld(5, SCRATCH | 1 << k ^ 0x100000).ld(12, 0x7f0000 | 1 << k)
        jump('far%d' % k, far)
    jump('deep', lambda a: [a(0xa274, 1, 0xc702, A[0], 0xa272) for _ in range(1)])
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 5
def part_sequences():
    s = start('Part 5: long calculations'); s.ops = []
    def stream(a, n, at):
        regs = [1, 2, 3, 4, 5, 10, 11]; words = []
        for r in regs: a.movi(r, value())
        a.movi(6, SCRATCH).movi(7, SCRATCH+0x20).movi(0, 0).out(8, 0).out(9, 0)
        for _ in range(n):
            k = R.randrange(20); d, e = R.choice(regs), R.choice(regs)
            if k < 3: w = [R.randrange(0, 8) << 10 | R.randrange(64) << 4 | d]
            elif k < 6:
                h, m = R.randrange(0x20, 0x34, 4), R.choice((0, 1, 2, 3, 4, 6, 7)); w = [h << 8 | m << 4 | d]+imm(m)
            elif k < 8: w = [R.randrange(0x23, 0x40, 4) << 8 | R.randrange(16) << 4 | d]
            elif k < 12: w = [R.choice([h for h in range(0x40, 0x60) if h not in (0x54, 0x56, 0x5a, 0x5e)]) << 8 | e << 4 | d]
            elif k < 13: w = [R.choice((0x35, 0x31, 0x21, 0x25)) << 8 | e << 4 | d]
            elif k < 14: w = [0x9080 | R.randrange(2) << 4 | d]
            elif k < 17: w = [R.randrange(0x78, 0x80) << 8 | d << 4 | R.choice((6, 7)), R.randrange(0, 0x18)]
            elif k < 18: w = [0x3034 & 0xfff0 | R.choice((6, 7)), (SCRATCH+R.randrange(0, 0x20)) & 0xffff, SCRATCH >> 16]
            elif k < 19: w = [R.randrange(0x60, 0x70) << 8 | d << 4 | R.choice((6, 7))]
            else: w = [0xc001 | R.randrange(8) << 8 | R.randrange(2) << 13, R.randrange(0, 8) << 10 | R.randrange(64) << 4 | d]
            a(*w)
        for j, r in enumerate(regs+[6, 7]): a.st(r, at+4*j)
        a.inp(0, 8).st(0, at+36).inp(0, 9).st(0, at+40)
    for k in range(70):
        def body(a):
            for j in range(4):
                for q in range(0, 0x40, 4): a.movi(0, 0x01234567*(q+1) & M).st(0, SCRATCH+q)
                stream(a, 40, OUT+j*0x70)
                for q in range(0, 0x40, 4): a.ld(0, SCRATCH+q).st(0, OUT+j*0x70+48+q)
        code = program(body); assert len(code) < 0x1000, len(code)
        case(s, 'seq.%d' % k, code, b'', 4*0x70, 3)
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 6
def part_unknown():
    s = start('Part 6: unknown instructions'); words = []
    for h in range(0x20, 0x40, 4):
        words += [h << 8 | n << 4 | 1 for n in (5, 8, 9, 10, 11, 12, 13, 14, 15)]
        if h >= 0x34: words += [h << 8 | 0x11, h << 8 | 0x41]
    words += [0x3c21, 0x5621, 0x5a21, 0x5e21, 0x3621, 0x3a21, 0x3e21]
    words += [0xa270 | t for t in (3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)]
    words += [0xa102, 0xa802, 0xa902, 0xaa72, 0xa382, 0xa372]
    words += [h << 8 | 2 for h in range(0xb0, 0xbf)]+[0xb021, 0xb121, 0xb421, 0xb821, 0xbc21, 0xbe21]
    for w in words:
        def body(a):
            a.movi(10, SCRATCH).movi(1, 0x12345678).movi(2, 0x9abcdef0).movi(5, 0x1111).movi(6, SCRATCH).movi(7, 0x777)
            for q in range(0, 0x10, 4): a.movi(0, 0x01234567*(q+1) & M).st(0, SCRATCH+q)
            a.movi(0, 3).out(0xd, 0).movi(3, 0x3333).movi(4, 0)(0x5955, w, 0x0014, 0x0024, 0x0044, 0x0084, 0x0104)
            for r in range(1, 16): a.st(r, OUT+4*r)
            a.st(0, OUT)
            for j, io in enumerate((0, 8, 9, 0xd)): a.inp(0, io).st(0, OUT+0x40+4*j)
            for q in range(0, 0x10, 4): a.ld(0, SCRATCH+q).st(0, OUT+0x50+q)
        case(s, 'unk.%04x' % w, program(body), b'', 0x60, 2)
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 7
def part_drawing():
    s = start('Part 7: drawing'); s.b += b'\x0c'+bytes((x*3+y*37) & 255 for y in range(12) for x in range(64)); s.mark = len(s.b)
    s.pics = []
    for k in range(130):
        f = R.randrange(4); per = 3-f; b = 0x800 | 0x400 | f << 8 | 3
        m1 = b ^ (R.choice((0, 0, 0, 0x800, 0x1000, 8, 4, 2, 1)) if R.random() < .5 else 0); m2 = b ^ (R.choice((0, 0, 0x800, 0x1000)) if R.random() < .4 else 0)
        px = 64 << per
        sets = {0x4b: m1, 0x4f: m2, 0x4a: px, 0x4e: px, 0x48: (VRAM+64*4 << per)+R.randrange(64 << per >> 1), 0x4c: (VRAM+64*7 << per)+R.randrange(64 << per >> 1),
                0x40: R.getrandbits(32), 0x42: R.getrandbits(32), 0x41: R.choice((5, 5, 5, R.randrange(32))), 0x43: R.choice((5, 5, R.randrange(32))), 0x51: R.choice((0, 0, 0, R.randrange(8))),
                0x50: R.getrandbits(32), 0x44: R.choice((M, M, M, R.getrandbits(32))), 0x46: R.choice((0, M, R.getrandbits(32), 0xf0f0f0f0)), 0x45: R.randrange(32)}
        ops = []
        for _ in range(R.randrange(1, 4)):
            c = R.choice((0x60, 0x61, 0x62, 0x74, 0x75, 0x75, 0x78, 0x7c, 0x7d, 0x79, 0x69, 0x6a))
            if c in (0x79, 0x7d): n = R.randrange(40); ops += [(0x7d, n), (0x79, n)]
            elif c == 0x74: ops.append((c, R.getrandbits(32)))
            elif c == 0x78: ops.append((c, R.randrange(16)))
            else: ops.append((c, R.randrange(40)))
            if R.random() < .3: ops.append((0x45, R.randrange(32)))
        gen.pix_case(s, 'draw.%d' % k, sets, ops); s.tick()
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 8
def part_checksum():
    s = S(); s.text('Part 8: pictures. The screen is dark or shows patterns.\r\n')
    registers(s, 'display'); s.out(0x26, 3); s.out(0x24, 0x82)
    display(s, ROMMODE, 0x27, 0x47, 0); palette(s, lambda i: (i, i, i)); spd(s, 2, 0); spd(s, 3, 0)
    pages = (656*496+4095)//4096
    for p in range(pages+2): s.fill(0x41, p << 12, 0x1000, 0)
    def sig(name): signature(s, 'sum.'+name); s.tick()
    sig('zero')
    for p in list(range(0, pages, 6))+[pages-1]: s.fill(0x41, p << 12, 0x1000, 0xff); sig('page%d' % p); s.fill(0x41, p << 12, 0x1000, 0)
    def rows(name, y, d): s.write(0x41, y*656, d); sig(name); s.write(0x41, y*656, bytes(len(d)))
    for y in (0, 1, 2, 100, 494, 495): rows('row%d' % y, y, b'\xff'*656)
    for k in range(8): rows('bit%d' % k, 495, bytes([1 << k])*656)
    for n in (2, 4, 8, 16, 32, 64, 128): rows('left%d' % n, 495, b'\xff'*n+bytes(656-n)); rows('right%d' % n, 495, bytes(656-n)+b'\xff'*n)
    for k in range(8): rows('every%d' % k, 495, bytes(255 if x % 8 == k else 0 for x in range(656)))
    for x in range(0, 656, 41): rows('one%d' % x, 495, bytes(255 if q == x else 0 for q in range(656)))
    for q in range(3):
        palette(s, lambda i: tuple(i if c == q else 0 for c in range(3)))
        rows('color%d' % q, 495, b'\xff'*656); rows('colorleft%d' % q, 495, b'\xff'*328+bytes(328)); sig('color%d.zero' % q)
    palette(s, lambda i: (i, i, i))
    for v in (1, 0x80, 0xfe): 
        for p in range(pages+2): s.fill(0x41, p << 12, 0x1000, v)
        sig('full%02x' % v)
    s.text('\r\n'); return s

def part_rest():
    s = Script(); bios(s, 3); ibm(s, 'restore'); go(s, 'restore', 54); s.text('\r\nNormal picture is back.\r\n'); return s

if __name__ == '__main__':
    parts = [part_window(), part_status(), part_registers(), part_memory(), part_sequences(), part_unknown(), part_drawing(), part_checksum(), part_rest()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST8.json', 'w'))
    json.dump([getattr(p, 'ops', None) for p in parts], open('ops.json', 'w'))
