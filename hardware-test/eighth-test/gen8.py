#!/usr/bin/env python3
"""Write PART1.DAT ... for iatest6.asm, and IATEST6.json describing the results.

usage: gen8.py
Part 1 shows that the card works and tries every setting of the memory window.
Part 2 finds out when the card notices that the PC has changed the colors of
the normal VGA: a program on the card counts flag 19, which IBM's program tests
for that, while the PC makes one kind of access after another.
Part 3 takes the palette chip's checksum of many different pictures, which
shows how memory, masks, pixel sizes and palette become colors.
Part 4 repeats the instructions 29xx and 2Dxx, which an early test did not
record completely, and times short drawing commands.
Part 5 leaves IBM's program running, so that the normal picture comes back."""
import json, random, struct, sys
sys.path[:0] = ['/home/claude/ia/hw5', '/home/claude/ia/hw4', '/home/claude/ia/hw3', '/home/claude/ia/hw', '/home/claude/ia/re', '/home/claude/work']
import gen, gen3, gen4, gen5
from gen import P, LOCAL, CODE, IN, OUT, VRAM, Asm, program
from gen3 import Script, registers, ibm, go, reset
from gen5 import ROMMODE, display, palette, spd
STATES = [[]]+json.load(open('/home/claude/ia/hw4/display.json'))   # 1: 1024x768, 2: 1600x1200
M = 0xffffffff

def noise(s, first, count, seed): s.b += P('<BBHHH', 28, LOCAL, first, count, seed)
def signature(s, name, high=0, low=0): spd(s, 0, 0); s.b += P('<BHH', 26, high, low); s.got(name, 4)
def ports(s, name, *acc):
    s.b += bytes([29, len(acc)])+bytes(x for op, port, v in acc for x in (op, port & 255, v)); s.got(name, sum(op for op, _, _ in acc))
def bios(s, ax, bx=0, cx=0, dx=0): s.b += P('<BHHHH', 30, ax, bx, cx, dx)
def line(s, name, r): s.b += bytes([31, r]); s.got(name, 17)
def show(s, l):
    for r, v in l: s.out({0x14: 0x28, 0x15: 0x2a, 0x11: 0x22, 0x10: 0x20}[r], v)

def part_window():
    s = Script(); s.text('Part 1: card and memory window\r\n')
    small = program(lambda a: a.movi(1, 0x12345678).st(1, OUT))
    registers(s, 'start'); gen3._write(s, CODE, 0, small); s.fill(LOCAL, OUT, 0x10, 0xee); go(s, 'start'); s.dump('start.out', LOCAL, OUT, 0x10)
    s.gate(1)
    s.out(0x0c, 0x0c); s.waitctl('halt')
    data = bytes((0x1b*k+0x25) & 255 for k in range(16))
    for hi in (0, 0x40):
        for x in range(16):
            m = 1 | hi | x << 2
            s.write(LOCAL, IN, data)
            s.dump('read%02x.w' % m, m, IN, 16); s.bdump('read%02x.b' % m, m, IN, 16)
            s.fill(LOCAL, IN, 16, 0); s.write(m, IN, data); s.dump('write%02x.w' % m, LOCAL, IN, 16)
            s.fill(LOCAL, IN, 16, 0); s.bwrite(m, IN+1, data[:5]); s.dump('write%02x.b' % m, LOCAL, IN, 16)
    s.write(LOCAL, IN, data)
    return s

def watcher():
    """Counts flag 19 in r1 and clears it each time; r3 and r4 collect which of
    the conditions 8-15 were seen true and false, r5 what the flags were.
    A new number at IN starts all of them again."""
    a = Asm()
    a(*[0xa270, 0, 0x40, 0xa275]+[0xe7ff]*28)(0x3860, 0x0100, 0xe7ff)
    a.movi(8, OUT).movi(6, 0).movi(1, 0).movi(3, 0).movi(4, 0).movi(5, 0).movi(2, 0)
    top = len(a.w)
    a.ld(7, IN)(0x5976)                                     # cmp r6,r7
    at = len(a.w); a(0xc100)                                # beq same
    a(0x5176).movi(1, 0).movi(3, 0).movi(4, 0).movi(5, 0).movi(2, 0)(0x3860, 0x0130)
    a.w[at] |= len(a.w)-at-1
    a(0x9000)(0x4405)                                       # in r0,io00; or r5,r0
    a(0x2460, 0x0130)                                       # btst r0,19
    at = len(a.w); a(0xc100)
    a(0x0011)(0x3860, 0x0130)                               # count it, clear it
    a.w[at] |= len(a.w)-at-1
    for c in range(8, 16):
        a(0xc000 | c << 8 | 2)(0x2a00 | c << 4 | 4)(0xc701)(0x2a00 | c << 4 | 3)
    a(0x0012)                                               # passes
    for k, r in enumerate((6, 1, 3, 4, 5, 2)): a.st(r, OUT+4*k)
    a.w += [0xc700, (top-len(a.w)-2) & 0xffff]
    return a.bytes()

def part_palette():
    s = Script(); s.text('Part 2: colors of the normal VGA\r\n'); n = [0]
    W3 = lambda *v: tuple((0, 0x3c9, x) for x in v)
    def step(state, name, acc=(), call=None, mode=None):
        """one kind of access, with nothing else for a while before and after"""
        name = 'pal%d.%s' % (state, name); n[0] += 1
        s.write(LOCAL, IN, P('<HH', 0, n[0])); s.delay(1); s.dump(name+'.before', LOCAL, OUT, 24)
        if acc: ports(s, name+'.in', *acc)
        if call: bios(s, *call)
        if mode: gen4.video(s, mode)
        s.delay(1); s.dump(name, LOCAL, OUT, 24)
        if state == 1: s.inp(name+'.status', 0x28)
    for state in (0, 1):
        # state 0: the VGA picture goes through the card.  1: the card shows its own
        name = 'watch%d' % state
        registers(s, name); gen3._write(s, CODE, 0, watcher()); s.fill(LOCAL, OUT, 0x20, 0xee); s.write(LOCAL, IN, bytes(4))
        if state: show(s, STATES[1]); palette(s, lambda i: (i, i, i))
        else: s.out(0x28, 0x0f); s.out(0x2a, 0xc0); s.inp(name+'.ds15', 0x2a)
        s.out(8, 0x3f); s.out(0x0c, 8); s.delay(3)
        for mode in ((3, 0x13) if state == 0 else (3,)):
            m = '%02x.' % mode
            def t(nm, *a, **k): step(state, m+nm, *a, **k)
            t('mode', mode=mode); t('nothing')
            t('index', [(0, 0x3c8, 5)]); t('data1', W3(1)); t('data2', W3(2)); t('data3', W3(3)); t('three', W3(1, 2, 3)); t('six', W3(*range(6)))
            t('same', [(0, 0x3c8, 5)]+list(W3(1, 2, 3))); t('same2', [(0, 0x3c8, 5)]+list(W3(1, 2, 3)))
            t('many', [(0, 0x3c8, 0x40)]+list(W3(*range(60))))
            t('readindex', [(0, 0x3c7, 5)]); t('read', [(1, 0x3c9, 0)]*3); t('readregs', [(1, 0x3c7, 0), (1, 0x3c8, 0)])
            t('readmask', [(1, 0x3c6, 0)]); t('mask', [(0, 0x3c6, 0xff)]); t('mask0f', [(0, 0x3c6, 0x0f)]); t('maskback', [(0, 0x3c6, 0xff)])
            # the 16-color palette, the border and the "color select" of the attribute controller
            t('attr', [(1, 0x3da, 0), (0, 0x3c0, 5), (0, 0x3c0, 5), (0, 0x3c0, 0x20)]); t('attr11', [(1, 0x3da, 0), (0, 0x3c0, 0x31), (0, 0x3c0, 0)])
            t('attr14', [(1, 0x3da, 0), (0, 0x3c0, 0x34), (0, 0x3c0, 0)]); t('misc', [(1, 0x3cc, 0)]); t('crtc', [(0, 0x3d4, 0x0e), (1, 0x3d5, 0)])
            t('blank', [(0, 0x3c4, 1), (1, 0x3c5, 0)])
            t('bios1', call=(0x1010, 7, 0x2a2a, 0x2a00)); t('bios2', call=(0x1010, 7, 0x2a2a, 0x2a00)); t('gray', call=(0x101b, 0, 16)); t('mode2', mode=mode); t('nothing2')
        s.out(0x0c, 0x0c); s.waitctl(name+'.stop')
    return s

def part_pictures():
    s = Script(); s.text('Part 3: pictures. The screen shows noise.\r\n')
    registers(s, 'display'); s.out(0x26, 3); s.out(0x24, 0x82); n = [0]
    R = random.Random(8); colors = [tuple(R.randrange(256) for _ in range(3)) for _ in range(256)]; other = [tuple(R.randrange(256) for _ in range(3)) for _ in range(256)]
    def base(c4=0x27, ds=ROMMODE, c7=0x47, c9=0): display(s, ds, c4, c7, c9); palette(s, lambda i: colors[i])
    def sig(name, times=1):
        for k in range(times): signature(s, 'sig.%s.%d' % (name, k)); s.inp('ds15.%s.%d' % (name, k), 0x2a)
        n[0] += 1
        if n[0] % 8 == 0: s.text('.')
    # only what does not touch the signals the monitor locks on to
    def ds(**k):
        l = list(ROMMODE)
        for r, v in k.items(): l[int(r[1:])] = v
        return l
    def spds(name, l, times=1):
        """palette chip registers, set before and put back after"""
        for r, v, _ in l: spd(s, r, v)
        sig(name, times)
        for r, _, v in l: spd(s, r, v)
    noise(s, 0, 256, 0x1234); base(); spd(s, 2, 0); spd(s, 3, 0)
    sig('noise', 3)
    noise(s, 0, 256, 0x4321); sig('noise2'); noise(s, 0, 256, 0x1234); sig('noise3')
    palette(s, lambda i: other[i]); sig('other'); palette(s, lambda i: colors[i])
    for v in (1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x0f, 0xf0, 0xff):
        spds('mask2.%02x' % v, [(2, v, 0)]); spds('mask3.%02x' % v, [(3, v, 0)])
    spds('mask23', [(2, 0x0f, 0), (3, 0x3c, 0)]); spds('mask23b', [(2, 0xff, 0), (3, 0x55, 0)])
    for v in (0x24, 0x25, 0x26, 0x27, 0x2b): spds('format%02x' % v, [(4, v, 0x27)])
    for v in (0x24, 0x25, 0x26):
        spds('format%02x.mask2' % v, [(4, v, 0x27), (2, 5, 0)]); spds('format%02x.mask3' % v, [(4, v, 0x27), (3, 5, 0)])
    for k, l in (('pitch3ff', ds(r10=0x3ff)), ('pitch7ff', ds(r10=0x7ff)), ('pitch290', ds(r10=0x290)), ('pitch28f+1', ds(r10=0x28e)),
                 ('pitchfff', ds(r10=0xfff)), ('mode0f', ds(r13=0x0f)), ('width27f', ds(r2=0x27f)), ('height1df', ds(r6=0x1df))):
        base(ds=l); spd(s, 2, 0); spd(s, 3, 0); sig(k)
    base(); spd(s, 2, 0); spd(s, 3, 0)
    for a in (1, 2, 3, 4, 8, 0x100, 0x101, 0x8000, 0xfffe, 0x10000, 0x12340, 0xf0000, 0x100000, 0x800000): signature(s, 'sig.start.%x' % a, a >> 16, a & 0xffff)
    # the modes IBM's program uses, with other pixel sizes
    for state, sizes in ((1, (0x2b, 0x2a, 0x29, 0x28)), (2, (0x2e, 0x2d, 0x2c, 0x2f))):
        show(s, STATES[state]); palette(s, lambda i: colors[i])
        for c4 in sizes: spd(s, 4, c4); spd(s, 2, 0); spd(s, 3, 0); sig('mode%d.%02x' % (state, c4), 6 if state == 2 else 2)
    # the monitor comparison: one color at a time on the whole picture
    base(); spd(s, 2, 0); spd(s, 3, 0)
    for c in ((0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255), (255, 255, 255), (128, 0, 0), (0, 128, 0), (0, 0, 128), (128, 128, 128), (64, 0, 0), (0, 64, 0), (0, 0, 64),
              (100, 90, 95), (90, 100, 95), (255, 128, 0), (128, 255, 0), (0, 128, 255), (32, 0, 0), (0, 32, 0), (16, 0, 0), (0, 16, 0), (255, 255, 254), (255, 255, 224), (255, 255, 192)):
        palette(s, lambda i: c); s.out(0x22, 6); line(s, 'color.%02x%02x%02x' % c, 0x20)
    s.text('\r\n'); return s

def part_program():
    s = Script(); s.programs = True; s.text('Part 4: instructions and speed'); n = [0]
    def one(name, body, size, t=9):
        s.fill(LOCAL, OUT, size, 0xee); s.write(CODE, 0, program(body)); gen.run(s, name, t); s.dump(name+'.out', LOCAL, OUT, size); n[0] += 1
        if n[0] % 8 == 0: s.text('.')
    rnd = random.Random(29)
    wide = [(x, y, rh, rl) for x, y in gen.PAIRS for rh, rl in ((0, 0), (rnd.getrandbits(8), rnd.getrandbits(32)))]
    # and divisions that do fit, made from a quotient and a remainder
    while len(wide) < 80:
        x = rnd.getrandbits(rnd.choice((8, 16, 24, 31))) | 1; q = rnd.getrandbits(31); p = q*x+rnd.randrange(x)
        if rnd.random() < .5: x = -x
        if rnd.random() < .5: p = -p
        wide.append((x & M, p & M, 0, p >> 32 & M))
    for h in (0x29, 0x2d):
        for part in range(0, len(wide), 10):
            def body(a):
                a.movi(8, OUT)
                for x, y, rh, rl in wide[part:part+10]:
                    a.movi(3, rh).out(8, 3).movi(3, rl).out(9, 3)(0xe7ff, 0xe7ff).movi(1, x).movi(2, y)(h << 8 | 0x21)(*[0xe7ff]*24).inp(3, 8).inp(4, 9)
                    for r in (1, 2, 3, 4): a(0x6d00 | r << 4 | 8)
            one('op%02x.%d' % (h, part), body, 160)
            for half in (0, 5):
                def flags(a):
                    a.movi(12, 0).movi(13, 1).movi(8, OUT)
                    for x, y, rh, rl in wide[part+half:part+half+5]:
                        for c in range(8):
                            a.movi(3, rh).out(8, 3).movi(3, rl).out(9, 3)(0xe7ff, 0xe7ff).movi(1, x).movi(2, y)(h << 8 | 0x21)(0xc000 | c << 8 | 2)(0x6900 | 12 << 4 | 8)(0xc701)(0x6900 | 13 << 4 | 8)
                one('op%02x.%d.flags' % (h, part+half), flags, 40)
    # the speed of short drawing commands, 8 of each in a pass
    def speed(name, mode, words, regs={}, first=0, passes=4000):
        per = 3-(mode >> 8 & 3)
        def body(a):
            for r, v in {**{0x44: M, 0x46: M, 0x41: 5, 0x43: 5, 0x40: 0, 0x42: 0, 0x51: 0, 0x45: 0, 0x4a: 1024, 0x4e: 1024, 0x4b: mode, 0x4f: mode}, **regs}.items(): a.movi(0, v).out(r, 0)
            a.movi(8, passes-1).movi(11, (VRAM << per)+first).movi(12, (VRAM+0x4000 << per)+first).movi(0, 0).movi(7, 15)
            a.out(0xd, 8); top = len(a.w)
            a.out(0x48, 11).out(0x4c, 12)(*words)(0xbf00 | 0); a.w[-1] |= (top-len(a.w)) & 0xff; a.inp(0, 0x48)
        s.write(CODE, 0, program(body)); data = s.b[s.mark:]; del s.b[s.mark:]
        s.b += s.pending; s.pending = b''; reset(s, 'time.'+name); gen3.reload(s); s.b += data; s.out(8, 0x3f); gen4.timed(s, 'time.'+name); s.wait('time.%s.run' % name, 36); s.b += b'\x14'; s.mark = len(s.b); n[0] += 1
        if n[0] % 8 == 0: s.text('.')
    # commands take their value from r1 or r2, loaded before
    def with_len(name, mode, ops, count, **k):
        w = []
        for _ in range(4): w += [0x3000 | 1, count & 0xffff]+[0x9800 | c << 4 | 1 for c in ops]
        speed(name, mode, w, **k)
    speed('empty', 0xf03, [])
    speed('loads', 0xf03, [0x3001, 5]*4)
    for l in (0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 15, 23, 31, 63): with_len('run8.%d' % l, 0xf03, (0x75,), l)
    for f in (1, 2, 3): with_len('run8.7.at%d' % f, 0xf03, (0x75,), 7, first=f)
    for l in (0, 1, 3, 7, 15, 31, 63): with_len('run1.%d' % l, 0xc03, (0x75,), l)
    for l in (0, 1, 3, 7, 15, 31): with_len('run4.%d' % l, 0xe03, (0x75,), l)
    for l in (0, 3, 7, 31): with_len('xor8.%d' % l, 0xf03, (0x75,), l, regs={0x41: 6})
    for l in (0, 1, 2, 3, 4, 7, 8, 15, 16, 31, 61): with_len('copy8.%d' % l, 0xf03, (0x7d, 0x79), l)
    for l in (0, 1, 7, 15, 31, 63): with_len('copy1.%d' % l, 0xc03, (0x7d, 0x79), l)
    for l in (0, 1, 3, 7, 15): 
        w = [0x3001, l, 0x9800 | 0x45 << 4 | 1, 0x3002, 0xa53c, 0x9800 | 0x74 << 4 | 2]*3; speed('text8.%d' % l, 0xf03, w); speed('text1.%d' % l, 0xc03, w)
    for c in (0x60, 0x61, 0x62, 0x69, 0x78, 0x7c): with_len('one%02x' % c, 0xf03, (c,), 1)
    s.text('\r\n'); return s

def part_rest():
    s = Script(); bios(s, 3); ibm(s, 'restore'); go(s, 'restore', 54); s.text('\r\nNormal picture is back.\r\n'); return s

if __name__ == '__main__':
    parts = [part_window(), part_palette(), part_pictures(), part_program(), part_rest()]
    json.dump([p.save(k+1) for k, p in enumerate(parts)], open('IATEST6.json', 'w'))
