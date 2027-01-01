#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst13.asm, and IATST13.json describing the results.

 1  how much memory the PC has
 2  a multiplication or division that starts while another is running
 3  the cases of earlier tests that disagreed, many times over: chance or rule?
 4  an instruction after one that exchanges a register with itself
 5  the processor's signal 12; the watch on the PC's memory
 6  puts the normal picture back
None of IBM's code is in parts 1 to 5."""
import sys, json, io, contextlib
sys.path[:0] = ['/home/claude/ia/hw16', '/home/claude/ia/hw14', '/home/claude/ia/hw13', '/home/claude/ia/hw12', '/home/claude/ia/hw11', '/home/claude/ia/hw10', '/home/claude/ia/hw8', '/home/claude/ia/hw5']
import gen13, gen10, gen12, gen3, gen5, gen
from gen13 import step, begin, GUARDS, sweep, loop
from gen10 import case, program, P, LOCAL, CODE, OUT, IN, SCRATCH, M, NOP, L
from gen5 import spd

# ---------------------------------------------------------------- the old cases
def old_cases():
    """run the generators of earlier tests once more, to take single cases from them"""
    got = {}; keep_case, keep_pix = gen10.case, gen.pix_case
    def rec(s, name, code, data, size, t=3, fill=0xee): got[name] = (code, data, size, t, fill); return keep_case(s, name, code, data, size, t, fill)
    def pix(s, name, *a, **k): got[name] = (a, k); return keep_pix(s, name, *a, **k)
    gen10.case, gen.pix_case, gen12.case = rec, pix, rec
    with contextlib.redirect_stdout(io.StringIO()):
        for f in (gen10.part_window, gen10.part_status, gen10.part_registers): f()
        mem = gen10.part_memory(); gen10.part_sequences(); gen10.part_unknown(); gen10.part_drawing()
        got['ops'] = dict(mem.ops); gen12.part_conditions()
    gen10.case, gen.pix_case, gen12.case = keep_case, keep_pix, keep_case
    return got
OLD = old_cases()

# ---------------------------------------------------------------- part 1
def seen(l):
    """a list of the processor's writes to the display chips -> registers"""
    ds, sp, i, j = [0]*16, [0]*16, 0, 0
    for r, v in l:
        if r == 0x14: i = v
        elif r == 0x15: ds[i] = v
        elif r == 0x11: j = v
        elif r == 0x10: sp[j] = v
    return ds, sp[4], sp[7], sp[9]
TEXT210 = [0x3cf, 0x31f, 0x2df, 0x9bf, 0x35b, 0x33b, 0x33b, 3, 0, 0, 0x2df, 0xb0d3, 5, 0xf, 0]
# The modes that IBM's programs set, seen from outside
MODES = {
    'vga': None,
    'rom': (gen5.ROMMODE[:15], 0x27, 0x47, 0, 0x28c0),
    'ai103.a': (*(lambda d: (d[0][:15], d[1], d[2], d[3]))(seen(gen10.STATES[1])), 0x28c0),
    'ai103.b': (*(lambda d: (d[0][:15], d[1], d[2], d[3]))(seen(gen10.STATES[2])), 0x28c0),
    'text210': (TEXT210, 0x2b, 0x84, 0, 0x28d0),
    'text210.c0': (TEXT210, 0x2b, 0x84, 0, 0x28c0),
    'text210.vga': ([0x3cf, 0x31f, 0x2df, 0x9bf, 0x35b, 0x33b, 0x33b, 3, 2, 0x8000, 0x2df, 0xb0d3, 5, 0xf, 0], 0x2b, 0x84, 0, 0x20d0),
    'windows': ([0x387, 0x2a7, 0x27f, 0x927, 0x41f, 0x3df, 0x3bf, 0x807, 0, 0, 0x27f, 0x90d3, 0xdd3, 0xf, 0], 0x2b, 0x7f, 0, 0x1800),
    'os2': ([0x7ff, 0x66f, 0x63f, 0x16f, 0x273, 0x257, 0x257, 0x1f, 0, 0, 0x63f, 0x90da, 0xdd3, 0x17, 0], 0x2e, 0xbe, 0x10, 0x1800),
}
def control(s, v): s.out(0x28, 0x0f); s.out(0x2a, v)
def normal(s): gen5.display(s, [0]*15, 0x2f, 0x47, 0); control(s, 0xc0)
def set_mode(s, m):
    ds, c4, c7, c9, ctl = m
    gen5.display(s, ds, c4, c7, c9); gen5.palette(s, lambda i: (255,)*3 if i else (0,)*3); spd(s, 2, 0); spd(s, 3, 0); control(s, ctl)
def part_size():
    s = begin('Part 1: memory')
    def f(): s.b += bytes([44]); s.got('size', 4)
    step(s, 'size', f)
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 2
OPS2 = (0x21, 0x25, 0x29, 0x2d, 0x31, 0x35)
# d, hi, lo of the first; d, hi, lo of the second
A = (0x00012345, 0x00001234, 0x89abcdef); B = (0x07654321, 0x01020304, 0xa5a5c3c3)
ROWS = [A+B, A+(0x00000003, 0x00000001, 0x00000005), B+A, (1, 1, 1)+(0x10000, 0x10000, 0x10000), (0x10000, 0x10, 0x3039)+(3, 2, 9),
        (0xfffffff9, 0x5, 0x12345678)+(0xffff1235, 0xffffffff, 0x80000001), (0x5a5a1234, 0x3333cccc, 0x0f0f5555)+(0x12121212, 0x00778899, 0x1), (0x7fffffff, 0x3fffffff, 0xffffffff)+(0x55555555, 0x2aaaaaaa, 0xaaaaaaaa)]
def rows_data(rows): return b''.join(L(v) for r in rows for v in r)
def looped(rows, inner):
    """once for every row: "inner" gets the assembler and a function that loads the registers"""
    def body(a):
        a(0xc700, 0); at = len(a.w); sub = len(a.w)
        for k, r in enumerate((1, 2, 3, 4, 6, 7)): a(0x7c08 | r << 4, 4*k)
        a(0xa272, NOP); a.w[at-1] = len(a.w)-at
        a.movi(8, IN).movi(9, OUT).movi(14, len(rows)-1)
        top = len(a.w)
        inner(a, lambda: a(0xa274, (sub-len(a.w)-2) & 0xffff))
        a(0x2008, 24)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
    code = program(body); assert len(code) < 0x1000, len(code); return code
def finish(a): a.movi(0, 50).out(0xd, 0)(NOP, 0xbffe)
def results(a):
    a.inp(5, 8).inp(10, 9)(0x6d59, 0x6da9)
def part_overlap():
    s = begin('Part 2: overlapping calculations'); s.programs = True
    first = lambda h: h << 8 | 0x21; second = lambda h: h << 8 | 0x64
    for h in OPS2:
        for g in OPS2:
            def f():
                ns = range(20)
                def inner(a, load):
                    for n in ns: load(); a(first(h))(*[NOP]*n)(second(g)); finish(a); results(a)
                for again in range(2): case(s, 'two.%02x.%02x.%d' % (h, g, again), looped(ROWS, inner), rows_data(ROWS), len(ROWS)*len(ns)*8, 3)
                s.inp('two.%02x.%02x.status' % (h, g), 8)
            step(s, 'two.%02x.%02x' % (h, g), f)
    some = ((0x35, 0x35), (0x2d, 0x2d), (0x2d, 0x35), (0x35, 0x2d))
    for h, g in some:
        def f():
            # read at once, n steps after the second one: does reading wait long enough?
            for gap in (0, 3, 7, 11, 14):
                ns = range(0, 24, 2)
                def inner(a, load):
                    for n in ns: load(); a(first(h))(*[NOP]*gap)(second(g))(*[NOP]*n); results(a); finish(a); results(a)
                case(s, 'early.%02x.%02x.%d' % (h, g, gap), looped(ROWS[:4], inner), rows_data(ROWS[:4]), 4*len(ns)*16, 3)
            # three of them
            for gap in (0, 5, 10, 14):
                ns = range(0, 20)
                def inner(a, load):
                    for n in ns: load(); a(first(h))(*[NOP]*gap)(second(g))(*[NOP]*n)(first(h)+0x0040-0x0020 if 0 else second(h)); finish(a); results(a)
                case(s, 'three.%02x.%02x.%d' % (h, g, gap), looped(ROWS[:4], inner), rows_data(ROWS[:4]), 4*len(ns)*8, 3)
        step(s, 'early.%02x.%02x' % (h, g), f)
    def f():
        # the registers change while it runs: are they read only once?
        for h in OPS2:
            def inner(a, load):
                for n in range(6):
                    for r in (1, 2, 3): load(); a(first(h))(*[NOP]*n).movi(r, 0x01010101); finish(a); results(a)
            case(s, 'latch.%02x' % h, looped(ROWS[:4], inner), rows_data(ROWS[:4]), 4*18*8, 3)
        # the second one divides by zero
        Z = [r[:3]+(0,)+r[4:] for r in ROWS[:4]]
        for h, g in ((0x35, 0x2d), (0x2d, 0x2d), (0x2d, 0x25), (0x35, 0x21)):
            def inner(a, load):
                for n in range(20): load(); a(first(h))(*[NOP]*n)(second(g)); finish(a); results(a)
            case(s, 'zero.%02x.%02x' % (h, g), looped(Z, inner), rows_data(Z), 4*20*8, 3); s.inp('zero.%02x.%02x.status' % (h, g), 8)
        # which conditions a pair of them leaves
        for h, g in some:
            def inner(a, load):
                for n in (0, 4, 8, 12, 15, 18):
                    load(); a(first(h))(*[NOP]*n)(second(g)); finish(a); a.inp(5, 8).movi(10, 0)
                    for c in range(1, 8): a(0xe000 | c << 8 | 2, 0x2042 & 0xfff0 | 10, 1 << c)
                    a(0x6da9)
            case(s, 'cond.%02x.%02x' % (h, g), looped(ROWS[:4], inner), rows_data(ROWS[:4]), 4*6*4, 3)
    step(s, 'latch', f)
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 3
def part_repeats():
    s = begin('Part 3: the same thing many times'); s.programs = True
    N = 8000
    for nm, op, row in (('mem.7', 5, 0), ('mem.10', 0, 9), ('mem.10', 2, 1), ('mem.11', 5, 5), ('mem.12', 2, 3), ('mem.17', 4, 3)):
        words = OLD['ops'][nm][op][1]; data = OLD[nm][1]
        for gap in (0, 1, 2):
            def f():
                # how often each condition holds in N tries, and in how many tries exactly one of 5 and 6
                def body(a):
                    a(0xc700, 0); at = len(a.w); sub = gen10.loader(a, True); a.w[at-1] = len(a.w)-at
                    a.movi(8, IN+24*row).movi(9, OUT)
                    for c in range(1, 8):
                        a.movi(10, 0).movi(14, N-1); top = len(a.w)
                        a(0xa274, (sub-len(a.w)-2) & 0xffff)(*words)(*[NOP]*gap)(0xe000 | c << 8 | 1, 0x001a)
                        a(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
                        a(0x6da9)
                for k in range(3): case(s, 'load.%s.%d.%d.%d' % (nm, op, gap, k), program(body), data, 28, 90)
            step(s, 'load.%s.%d.%d' % (nm, op, gap), f)
    for k, n in ((26, 20), (47, 20), (66, 20)):
        code, data, size, t, fill = OLD['seq.%d' % k]
        for part in range(0, n, 10):
            def f():
                for j in range(part, part+10): case(s, 'seq.%d.%d' % (k, j), code, data, size, t, fill)
            step(s, 'seq.%d.%d' % (k, part), f)
    s.b += b'\x0c'+bytes((x*3+y*37) & 255 for y in range(12) for x in range(64)); s.mark = len(s.b)
    a, kw = OLD['draw.34']
    def f():
        for j in range(20): gen.pix_case(s, 'draw.34.%d' % j, *a, **kw); s.tick()
    step(s, 'draw.34', f)
    s.programs = False
    def f():
        gen3.registers(s, 'sum'); s.out(0x26, 3); s.out(0x24, 0x82)
        gen5.display(s, gen5.ROMMODE, 0x27, 0x47, 0); gen5.palette(s, lambda i: (i, i, i)); spd(s, 2, 0); spd(s, 3, 0)
        for p in range(0x55): s.fill(0x41, p << 12, 0x1000, 0)
        for j in range(8):
            for b in (6, 7): s.write(0x41, 495*656, bytes([1 << b])*656); gen13.gen8.signature(s, 'sum.%d.%d' % (b, j))
        normal(s); gen10.bios(s, 3)
    step(s, 'sum', f)
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 4
def part_exchange():
    s = begin('Part 4: exchanges'); s.programs = True
    first = {'none': (NOP,), 'x11': (0x5811,), 'x11x11': (0x5811, 0x5811), 'x22': (0x5822,), 'x12': (0x5812,), 'x11n': (0x5811, NOP)}
    # what comes next. r1 = an address, r2 = a number, r8 = where to store
    then = {'add21': (0x4912,), 'add12': (0x4921,), 'and21': (0x4012,), 'or21': (0x4412,), 'sub21': (0x4d12,), 'mov21': (0x5112,), 'mov21b': (0x5112, 0x5114), 'cmp': (0x5912,), 'inc': (0x0011,), 'imm': (0x2041, 0x1111), 'immh': (0x2071, 0), 'st': (0x6d18,),
            'ld': (0x6441,), 'ldo': (0x7c41, 4), 'sta': (0x6521,), 'x12': (0x5812,), 'mul': (0x3521,), 'mul2': (0x3512,), 'movi': (0x3031, 0x5678, 0x1234), 'nop.add': (NOP, 0x4912), 'two': (0x4912, 0x4914), 'shl': (0x4315,), 'jump': (0xc701, 0x4914, 0x4912)}
    for a1, w1 in first.items():
        def f():
            for t1, w2 in then.items():
                def body(a):
                    a.movi(0, 0x00a00123).st(0, SCRATCH).movi(0, 0x00b0cafe).st(0, SCRATCH+4).movi(0, 0).out(8, 0).out(9, 0)
                    a.movi(1, SCRATCH).movi(2, 0x00d00789).movi(4, 0x01020304).movi(5, 3).movi(8, OUT+0x40).movi(12, 0)(NOP, NOP)
                    a(*w1)(*w2)(NOP, NOP, NOP)
                    for c in range(1, 8): a(0xe000 | c << 8 | 2, 0x2042 & 0xfff0 | 12, 1 << c)
                    a(*[NOP]*30)
                    for i, r in enumerate((1, 2, 4, 5, 8, 12)): a.st(r, OUT+4*i)
                    a.inp(0, 8).st(0, OUT+24).inp(0, 9).st(0, OUT+28).ld(0, SCRATCH).st(0, OUT+32).ld(0, SCRATCH+4).st(0, OUT+36)
                case(s, 'ex.%s.%s' % (a1, t1), program(body), b'', 0x44, 2)
        step(s, 'ex.'+a1, f)
    s.text('\r\n'); return s

# ---------------------------------------------------------------- part 5
def sampler(a):
    """how often each of the signals 10 to 15 is seen in 4000 looks"""
    a.movi(8, OUT)
    for c in range(10, 16):
        a.movi(3, 0).movi(0, 3999).out(0x0d, 0)(0xe000 | c << 8 | 1)(0x0013)(0xbffd)(0x6d38)
def part_signals():
    s = begin('Part 5: signal 12 and the watch'); s.programs = True
    def look(nm, pre=lambda a: None): case(s, 'sig.'+nm, program(lambda a: (pre(a), sampler(a))), b'', 24, 4)
    code, data, size, t, fill = OLD['cond.op40.0']
    def f():
        look('start')
        for k in range(3): case(s, 'sig.old.%d' % k, code, data, size, t, fill)
    step(s, 'sig.old', f)
    for m in (0, 1, 2, 3, 4, 6, 7, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13):
        def f(): gen10.bios(s, m); s.delay(3); look('bios%02x' % m); case(s, 'sig.bios%02x.old' % m, code, data, size, t, fill); gen10.bios(s, 3)
        step(s, 'sig.bios%02x' % m, f)
    for nm, m in MODES.items():
        if not m: continue
        def f():
            def pre(a):
                ds, c4, c7, c9, ctl = m
                for r, v in ((2, 0xff), (3, 0xff), (4, c4), (7, c7), (9, c9)): a.movi(0, r).out(0x11, 0).movi(0, v).out(0x10, 0)
                for i, v in enumerate(ds+[ctl]): a.movi(0, i).out(0x14, 0).movi(0, v).out(0x15, 0)
                a.movi(0, 60000).out(0xd, 0)(NOP, 0xbffe)
            look('mode.'+nm, pre); normal(s)
        step(s, 'sig.mode.'+nm, f)
    for r in [5, 6, 7]+[r for r in range(0x40, 0x60) if r != 0x44]:
        def f():
            for v in (M, 1, 0): look('port%02x.%x' % (r, v & 15), lambda a: a.movi(0, v).out(r, 0)(NOP, NOP))
        step(s, 'sig.port%02x' % r, f)
    def f():
        for b in range(16, 23): look('flag%d' % b, lambda a: a.movi(0, 1 << b).out(0, 0)(NOP, NOP))
    step(s, 'sig.flags', f)
    # the watch: which parts of the PC's memory does it see used while nobody uses them?
    def watched(nm, lo, hi, v):
        def body(a): a.st(9, OUT+0x40).inp(4, 0).st(4, OUT+4)
        def setup(a): a.movi(5, lo).out(5, 5).movi(5, hi).out(6, 5).movi(5, v).out(7, 5)
        sweep(s, nm, loop(body, 0, setup=setup)); s.dump(nm+'.flags', LOCAL, OUT+4, 4)
    for v in (1, 2, 4):
        def f():
            for b in range(32): watched('see.%d.%02x' % (v, b), 0x80000000 | b << 16, 0x80000000 | b << 16 | 0xffff, v)
        step(s, 'see.%d' % v, f)
    def f():
        for b in range(16):
            for v in (1, 2): watched('fine.%d.%x' % (v, b), 0x800a0000 | b << 12, 0x800a0000 | b << 12 | 0xfff, v)
        for b in range(8): watched('tiny.%d' % b, 0x800a0000+(1 << b)-1, 0x800a0000+(2 << b)-2, 3)
        watched('none', 0x7f0000, 0x7f00ff, 3); watched('back', 0x800a00ff, 0x800a0000, 3)
    step(s, 'fine', f)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_size(), part_overlap(), part_repeats(), part_exchange(), part_signals()]
    last = gen10.start('Last part')
    rest = gen10.part_rest(); body = bytes(rest.b)
    last.b += P('<BHH', 39, len(GUARDS)+1, 0)+body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST13.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes')
