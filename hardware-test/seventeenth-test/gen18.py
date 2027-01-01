#!/usr/bin/env python3
"""Write PART1.DAT ... for iatst15.asm, and IATST15.json describing the results.

After a load or store with an address that is added up, the next conditional jump now
and then sees the sign and carry of that addition. It happens when the card's memory
pauses (3 of every 131 cycles) at a certain moment. This finds the moment.

 1  how long a few instructions take that were never timed: returns, calls, jumps, and
    the use of a value just loaded. Each is put between two multiplications, whose
    result tells the number of cycles between them (see the eighth card test)
 2  every kind of load and store, with 0 to 3 instructions before the jump. Every pass
    of the loop starts with such a probe, so the place of the pause is known
 3  the loops of tests 7 and 8 again, with one thing changed at a time
 4  puts the normal picture back
None of IBM's code is in parts 1 to 3."""
import sys, json, io, contextlib, random
sys.path[:0] = ['/home/claude/ia/hw18', '/home/claude/ia/hw17']
with contextlib.redirect_stdout(io.StringIO()): import gen17
import gen16, gen13, gen10, gen3
from gen17 import probe, strobe, shot, BIG
from gen13 import step, begin, GUARDS
from gen10 import case, program, P, LOCAL, OUT, IN, SCRATCH, NOP
del GUARDS[:]

# ------------------------------------------------------------------ part 1
SUBS = {'ret': [0xa272], 'nop.ret': [NOP, 0xa272], 'cmp.ret': [0x5975, 0xa272], 'ld.ret': [0x64b6, 0xa272], 'ldo.cmp.ret': [0x7c76, 4, 0x5975, 0xa272], 'noret.ret': [0xa202, 0xa272]}
COST = {                                        # what is timed, and a guess of its cycles
    'nop': ([NOP], 1), 'ld': ([0x64b6], 3), 'ld.nop': ([0x64b6, NOP], 4), 'ld.use': ([0x64b6, 0x59b7], 4), 'ld.dst': ([0x64b6, 0x597b], 4), 'ld.other': ([0x64b6, 0x5975], 4),
    'ldb.use': ([0x60b6, 0x59b7], 3), 'ldb.other': ([0x60b6, 0x5975], 3), 'ldo': ([0x7cb6, 4], 3), 'ldo.use': ([0x7cb6, 4, 0x59b7], 4), 'ldo.other': ([0x7cb6, 4, 0x5975], 4),
    'ldo2': ([0x7cb6, 4, 0x7cb6, 4], 6), 'ldo2.use': ([0x7c56, 4, 0x7c76, 4, 0x5975], 7), 'ldo2.other': ([0x7cb6, 4, 0x7cb6, 4, 0x5975], 7),
    'ld.st': ([0x64b6, 0x65b6], 4), 'ld.base': ([0x64b6, 0x607b], 5), 'ldl': ([0x84b6, 4, 0], 4), 'ldabs': ([0x8cb0, SCRATCH & 0xffff, SCRATCH >> 16], 4),
    'st.ld': ([0x65b6, 0x64b6], 6), 'sto.ldo': ([0x7db6, 4, 0x7cb6, 4], 6), 'in.use': ([0x914b, 0x59b7], 3),
    'jmp.c': ([0xc702, 0, 0], 2), 'never': ([0xe701, NOP], 2), 'over': ([0xc001, NOP], 3), 'nover': ([0xe001, NOP], 3), 'jmpw': ([0xc700, 1, 0], 3), 'movi': ([0x303b, 1, 2], 3),
    'ld.jmp': ([0x7cb6, 4, 0xc501, NOP], 6), 'ld.jno': ([0x7cb6, 4, 0xc601, NOP], 6), 'st.jmp': ([0x7db6, 4, 0xc501, NOP], 5), 'st.jno': ([0x7db6, 4, 0xc601, NOP], 5)}
def costs():
    for nm, (w, c) in COST.items():
        for f in ((0, 1) if nm != 'nop' else (0, 4, 8, 12)): yield nm+'.%d' % f, strobe(3, 64, inside=lambda a: a(*w)(*[NOP]*(max(0, 9-c)+f)))
    for nm, sub in SUBS.items():
        for f in (0, 1, 2):
            at = [0]
            def pre(a): a(0xc700, len(sub)+1); at[0] = len(a.w); a(*sub)(NOP)
            def ins(a): a(0xa274, (at[0]-len(a.w)-2) & 0xffff)(*[NOP]*(3+f))
            yield 'call.%s.%d' % (nm, f), strobe(3, 64, inside=ins, before=pre)
def part_costs():
    s = begin('Part 1: how long'); s.programs = True
    L = list(costs())
    for k in range(0, len(L), 12):
        def f():
            for nm, c in L[k:k+12]: shot(s, 'c.'+nm, c, 64)
        step(s, 'c.%d' % k, f)
    s.text('\r\n'); return s

# ------------------------------------------------------------------ part 2
FORMS = {                                       # r11 and [r10 + ...]
    'ld': [0x64ba], 'ld+': [0x6cba], '-ld': [0x74ba], 'ldo': [0x7cba, 4], 'ldo-': [0x7cba, 0xfffc], 'ldl': [0x84ba, 4, 0], 'lda': [0x8cb0, SCRATCH & 0xffff, SCRATCH >> 16],
    'ldho': [0x7aba, 4], 'ldbo': [0x78ba, 4], 'ldbo-': [0x78ba, 0xffff], 'ldbl': [0x80ba, 4, 0], 'ldbl-': [0x80ba, 0xffff, 0xffff], 'ldba': [0x88b0, SCRATCH & 0xffff, SCRATCH >> 16], 'ldso': [0x7eba, 4],
    'st': [0x65ba], 'sto': [0x7dba, 4], 'stho': [0x7bba, 4], 'stho-': [0x7bba, 0xfffe], 'stbo': [0x79ba, 4], 'sta': [0x8db0, SCRATCH & 0xffff, SCRATCH >> 16]}
N = 512
WAITS = bytes(random.Random(18).choices(range(128), k=2*N))
def late(words, gap, c, pad, n=N, base=SCRATCH):
    """per pass two bytes: the probe's result, and 1 if the condition held"""
    def body(a):
        a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, SCRATCH).movi(7, 0x00778899).movi(9, BIG).movi(14, n-1).movi(11, 0x1234).movi(12, 0).movi(13, 1).movi(8, IN)
        for o in (-4, 0, 4): a.st(11, SCRATCH+o)
        top = len(a.w)
        # a wait that is different in every pass, or the loop falls into step with the pauses
        a(0x6808, 0x2040, 127, 0).out(0xd, 0)(NOP, 0xbffe)(0x6808, 0x2040, 7, 0).out(0xd, 0)(0xbfff)
        a(0x3521)(*[NOP]*10)(0x3164).inp(5, 9)(0x27f5, 0x2795, 0x6959)   # the high byte
        a.movi(10, base)(*words)(*[NOP]*gap)(0xc000 | c << 8 | 2, 0x69c9, 0xc701, 0x69d9)
        a(*[NOP]*pad)(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
    return program(body)
PADS = (0, 1, 2)
def lates():
    for nm, w in FORMS.items():
        for gap in range(4):
            for c in [5]+([4] if nm in ('ldo', 'ldo-', 'ldbo-', 'stho', 'stho-', 'ldbl-') else [])+([0, 1, 2, 6] if gap == 1 and nm in ('ldo', 'sto') else []):
                for pad in PADS: yield '%s.%d.c%d.%d' % (nm, gap, c, pad), late(w, gap, c, pad)
    for gap in (0, 1):
        for c in (2, 5):
            for pad in PADS: yield 'neg.%d.c%d.%d' % (gap, c, pad), late([0x7cba, 4], gap, c, pad, base=0x80000000 | SCRATCH)
def part_late():
    s = begin('Part 2: loads and stores'); s.programs = True
    L = list(lates())
    for k in range(0, len(L), 12):
        def f():
            s.write(LOCAL, IN, WAITS)
            for nm, c in L[k:k+12]: shot(s, 'l.'+nm, c, N//2)
        step(s, 'l.%d' % k, f)
    s.text('\r\n'); return s

# ------------------------------------------------------------------ part 3
def loops():
    OLD = gen16.OLD
    for nm, op, row in (('mem.10', 2, 1), ('mem.11', 5, 5), ('mem.7', 5, 0)):
        words = OLD['ops'][nm][op][1]; data = OLD[nm][1]
        for gap in (0, 1, 2):
            for kind in ('call', 'inline', 'nocmp', 'plain'):
                n = 1024
                def body(a):
                    a(0xc700, 0); at = len(a.w); sub = gen10.loader(a, True); end = len(a.w); a.w[at-1] = end-at
                    L = a.w[sub:end-2]                         # without the return
                    a.movi(8, IN+24*row).movi(9, BIG).movi(14, n-1).movi(12, 0).movi(13, 1); top = len(a.w)
                    if kind in ('call', 'plain'): a(0xa274, (sub-len(a.w)-2) & 0xffff)
                    elif kind == 'inline': a(*L)
                    else: a(*L[:-1])
                    a(*words)(*[NOP]*gap)(0xe502, 0x6bd9, 0xc701, 0x6bc9)
                    if kind != 'plain': a.movi(1, 0x5a5a1234).movi(2, 0x3333cccc).movi(4, 0x12121212).movi(6, 1)(0x3521)(*[NOP]*10)(0x3164).inp(5, 9)(0x27f5, 0x2795, 0x6b59)
                    a(0x141e, 0xe200, 0); a.w[-1] = (top-len(a.w)) & 0xffff
                yield '%s.%d.%d.%s' % (nm, op, gap, kind), program(body), data, n
def part_loops():
    s = begin('Part 3: older loops'); s.programs = True
    for nm, c, data, n in loops():
        def f(): s.write(LOCAL, IN, data); shot(s, 'o.'+nm, c, n)
        step(s, 'o.'+nm, f)
    s.text('\r\n'); return s

if __name__ == '__main__':
    parts = [part_costs(), part_late(), part_loops()]
    last = gen10.start('Last part')
    rest = gen10.part_rest(); body = bytes(rest.b)
    last.b += P('<BHH', 39, len(GUARDS)+1, 0)+body; GUARDS.append(('rest', rest.res)); parts.append(last)
    for k, p in enumerate(parts): p.save(k+1)
    json.dump(GUARDS, open('IATST15.json', 'w')); print(len(GUARDS), 'steps,', sum(k for g in GUARDS for _, k in g[1]), 'bytes', len(list(costs())), len(list(lates())), len(list(loops())))
