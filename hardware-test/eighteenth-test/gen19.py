#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst16.asm, and IATST16.json describing the results.

What the ninth card test left open.

 1  how long an access to memory followed by a jump takes, at every place of the refresh
    rhythm: 11 kinds of access, jumps that are taken or not, different instructions
    before, and at the place jumped to. Each is put between two multiplications, whose
    result tells the number of cycles between them
 2  the same with two accesses in a row
 3  conditions after a load of 32 bits from a little before the register: the ninth test
    found none of the odd answers there. Other distances, sizes, and addresses
 4  stepped addresses, addresses above 2 GB, and how long other jumps take
 5  a series of instructions whose result is not explained, with one left out at a time
 6  puts the normal picture back
None of IBM's code is in parts 1 to 5."""
import sys, json, io, contextlib, random
sys.path[:0] = ['/home/claude/ia/hw19', '/home/claude/ia/hw18']
with contextlib.redirect_stdout(io.StringIO()): import gen18
import gen17, gen16, gen13, gen10, gen3
from gen17 import strobe, shot, BIG
from gen18 import late, WAITS
from gen13 import step, begin, GUARDS
from gen10 import program, P, LOCAL, OUT, IN, SCRATCH, NOP
del GUARDS[:]
N = 512
def group(s, tag, L, size, per=12, data=None):
    for k in range(0, len(L), per):
        def f():
            s.write(LOCAL, IN, data or WAITS)
            for nm, c in L[k:k+per]: shot(s, tag+nm, c, size)
        step(s, '%s%d' % (tag, k), f)

# ------------------------------------------------------------------ part 1 and 2
A = lambda o: [(SCRATCH+o) & 0xffff, (SCRATCH+o) >> 16]
ACC = {'none': [], 'ld': [0x64ba], 'ldo': [0x7cba, 4], 'lda': [0x8cb0]+A(4), 'ldh': [0x62ba], 'ldho': [0x7aba, 4], 'ldb': [0x60ba], 'ldbo': [0x78ba, 4],
       'st': [0x65ba], 'sto': [0x7dba, 4], 'sth': [0x63ba], 'stho': [0x7bba, 4], 'stb': [0x61ba], 'stbo': [0x79ba, 4]}
JMP = {'taken': [0xc701, NOP], 'not': [0xe701], 'line': [NOP]}
TGT = {'nop': [NOP]*2, 'movi': [0x303b, 1, 2], 'stb': [0x61bd, NOP], 'ld': [0x64ba, NOP]}
PRE = {'nops': [NOP]*2, 'movi': [0x3037, 5, 6], 'taken': [0xc701, NOP], 'not': [NOP, 0xe701], 'slow': [0x9140+11, NOP]}   # slow: a port is read
def timed(words, pad=0, n=N):
    """per pass the upper half of the second product, which tells the cycles between"""
    def body(a):
        a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, SCRATCH).movi(7, 0x00778899).movi(9, BIG).movi(14, n-1).movi(11, 0x1234).movi(12, 0).movi(13, SCRATCH+0x40).movi(8, IN)
        for o in range(-8, 12, 4): a.st(11, SCRATCH+o)
        top = len(a.w)
        a(0x6808, 0x2040, 127, 0).out(0xd, 0)(NOP, 0xbffe)(0x6808, 0x2040, 7, 0).out(0xd, 0)(0xbfff)
        a.movi(10, SCRATCH).movi(6, SCRATCH)(0x3521)(*words)(0x3164).inp(5, 9)(0x27f5, 0x2715, 0x6b59)
        a(*[NOP]*pad)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
    return program(body)
try: PAD = json.load(open('/home/claude/ia/hw19/pad.json'))       # instructions at the end, so that the whole takes about 9 cycles
except OSError: PAD = {}
def jump_words():
    for x, w in ACC.items():
        for j, jw in JMP.items():
            for p, pw in PRE.items():
                for t, tw in TGT.items():
                    if t != 'nop' and p not in ('nops', 'taken'): continue
                    if x == 'none' and (p != 'nops'): continue
                    yield '%s.%s.%s.%s' % (p, x, j, t), pw+w+jw+tw
def jumps():
    for nm, w in jump_words(): yield nm, timed(w+[NOP]*PAD.get(nm, 0))
def pair_words():
    for x in ('ldo', 'ldho', 'ldbo', 'sto', 'stho', 'stbo'):
        for y in ('ldo', 'ldbo', 'sto', 'stho', 'stbo'):
            for gap in (0, 1): yield '%s.%s.%d' % (x, y, gap), [NOP]+ACC[x]+[NOP]*gap+ACC[y]+[0xc701, NOP, NOP]
def pairs():
    for nm, w in pair_words(): yield nm, timed(w+[NOP]*PAD.get(nm, 0))
def part_jumps():
    s = begin('Part 1: an access, then a jump'); s.programs = True; group(s, 'j.', list(jumps()), N//2); s.text('\r\n'); return s
def part_pairs():
    s = begin('Part 2: two accesses'); s.programs = True; group(s, 'p.', list(pairs()), N//2); s.text('\r\n'); return s

# ------------------------------------------------------------------ part 3
def odd():
    def c(nm, w, cond=5, base=SCRATCH, pads=(0, 1)):
        for pad in pads: yield '%s.c%d.%d' % (nm, cond, pad), late(w, 1, cond, pad, base=base)
    for o in (-32, -16, -12, -8, -7, -6, -5, -4, -3, -2, -1, 0, 1, 2, 3, 8, 12, 0x100, -0x100): yield from c('ld.%d' % o, [0x7cba, o & 0xffff])
    for o in (-4, -2): yield from c('ld.%d' % o, [0x7cba, o & 0xffff], 4)
    for b in (2, 4, 8, 0x100, 0x400):
        for o in (-4, 4): yield from c('ld.%d.b%x' % (o, b), [0x7cba, o & 0xffff], base=SCRATCH+b)
    for o in (-8, -4, -2): yield from c('ldl.%d' % o, [0x84ba, o & 0xffff, 0xffff])
    for nm, op in (('st', 0x7dba), ('ldh', 0x7aba), ('sth', 0x7bba), ('ldb', 0x78ba), ('stb', 0x79ba), ('ldsh', 0x7fba), ('ldsb', 0x7eba)):
        for o in (-4, -8): yield from c('%s.%d' % (nm, o), [op, o & 0xffff])
    for g in (-4, 4): yield from c('dst.%d' % g, [0x7c7a, g & 0xffff])                # into another register
    for d in (-4,): yield from c('pre.%d' % d, [NOP, 0x7cba, d & 0xffff])
    yield from c('lda.-4', [0x8cb0]+A(-4))
def part_odd():
    s = begin('Part 3: the load without it'); s.programs = True; group(s, 'o.', list(odd()), N//2); s.text('\r\n'); return s

# ------------------------------------------------------------------ part 4
STEP = {'-ld': 0x74ba, '-ldh': 0x72ba, '-ldb': 0x70ba, '-st': 0x75ba, '-sth': 0x73ba, '-stb': 0x71ba, 'ld+': 0x6cba, 'ldh+': 0x6aba, 'ldb+': 0x68ba, 'st+': 0x6dba, 'sth+': 0x6bba, 'stb+': 0x69ba, 'ld': 0x64ba, 'st': 0x65ba}
def steps():
    for nm, op in STEP.items():
        for f in (0, 1): yield 's.%s.%d' % (nm, f), timed([NOP]*(3+f)+[op]+[NOP]*4)
    hi = 0x80000000 | SCRATCH
    for nm, w in (('ldo', [0x7cba, 4]), ('ld', [0x64ba]), ('ldbo', [0x78ba, 4]), ('sto', [0x7dba, 4])):
        def t(w, n=N):
            def body(a):
                a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, SCRATCH).movi(7, 0x00778899).movi(9, BIG).movi(14, n-1).movi(11, 0x1234).movi(10, hi).movi(8, IN); top = len(a.w)
                a(0x6808, 0x2040, 127, 0).out(0xd, 0)(NOP, 0xbffe)(0x6808, 0x2040, 7, 0).out(0xd, 0)(0xbfff)(0x3521)(*w)(*[NOP]*6)(0x3164).inp(5, 9)(0x27f5, 0x2715, 0x6b59)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
            return program(body)
        yield 'hi.%s' % nm, t(w)
        for c in range(7): yield 'hi.%s.c%d' % (nm, c), late(w, 1, c, 0, base=hi)
    # jumps to an address in a register, and to a fixed address
    for nm in ('a4', 'a6', 'a270'):
        for f in (0, 1, 2):
            def body(a):
                a(0xc702); sub = 2*len(a.w); a(0xa272, NOP)
                a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, SCRATCH).movi(7, 0x00778899).movi(9, BIG).movi(14, N-1).movi(8, IN); top = len(a.w)
                a(0x6808, 0x2040, 127, 0).out(0xd, 0)(NOP, 0xbffe)(0x6808, 0x2040, 7, 0).out(0xd, 0)(0xbfff)
                if nm == 'a6': a.movi(11, sub)(0x3521)(NOP, 0xa67b)             # there is a return
                elif nm == 'a4': at = 2*(len(a.w)+3+4); a.movi(11, at)(0x3521)(NOP, 0xa47b, NOP); assert 2*len(a.w) == at
                else: at = 2*(len(a.w)+6); a(0x3521)(NOP, 0xa270, at >> 16, at & 0xffff, NOP); assert 2*len(a.w) == at
                a(*[NOP]*(3+f))(0x3164).inp(5, 9)(0x27f5, 0x2715, 0x6b59)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
            yield 'jump.%s.%d' % (nm, f), program(body)
def part_steps():
    s = begin('Part 4: stepping and jumps'); s.programs = True; group(s, 's.', list(steps()), N//2); s.text('\r\n'); return s

# ------------------------------------------------------------------ part 5
def series():
    """series 26 of the fifth test: what register 3 holds at the end, after the read of a product and a jump"""
    regs = {1: 4294967290, 2: 3464830436, 3: 4294951372, 4: 427271985, 5: 5, 10: 1257661023, 11: 575545583}
    ops = [[0x6b16], [0x5353], [0x3bba], [0x5f2a], [0x37d3], [0x21a3], [0x3b25], [0xc101, 0x15ea], [0x19b3], [0x3037, 0x80e, 0x2], [0x7956, 0x7], [0x5533], [0x2f31], [0x7916, 0xe], [0x23f2], [0x9091], [0x78a6, 0x16], [0x1cab], [0x7826, 0x4], [0x7db7, 0x10], [0x378a], [0x803], [0x3003, 0xe56d], [0x2bb2], [0x69a7], [0xf15], [0x41bb], [0x4fba], [0x7e57, 0x3], [0xe101, 0xfa4], [0x40ab], [0x4153], [0x9093], [0xc501, 0xe3]]
    def run(L):
        def body(a):
            for q in range(0, 0x40, 4): a.movi(0, 0x01234567*(q+1) & 0xffffffff).st(0, SCRATCH+q)
            a.movi(12, 0).movi(13, 1)
            for c in range(8):
                for r, v in regs.items(): a.movi(r, v)
                a.movi(6, SCRATCH).movi(7, SCRATCH+0x20).movi(0, 0).out(8, 0).out(9, 0)
                for w in L: a(*w)
                a(0xc000 | c << 8 | 4).st(12, BIG+4*c)(0xc703).st(13, BIG+4*c)
        return program(body)
    L = ops[:-1]                                     # up to the read; then all eight conditions
    yield 'all', run(L)
    for k in range(len(L)-1): yield 'without%d' % k, run([w if i != k else [NOP]*len(w) for i, w in enumerate(L)])
    for k in range(6, len(L)-1, 3): yield 'from%d' % k, run([w if i < 6 or i >= k else [NOP]*len(w) for i, w in enumerate(L)])
def part_series():
    s = begin('Part 5: one series'); s.programs = True; group(s, 'q.', list(series()), 8); s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_jumps(), part_pairs(), part_odd(), part_steps(), part_series()]
    last = gen10.start('Last part')
    rest = gen10.part_rest(); body = bytes(rest.b)
    last.b += P('<BHH', 39, len(GUARDS)+1, 0)+body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST16.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes', [len(list(x())) for x in (jumps, pairs, odd, steps, series)])
