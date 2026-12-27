#!/usr/bin/env python3
"""Disassembler for the IBM Image Adapter/A display processor (DCP).

The opcode numbers are not published.  They were derived from the program
IBM's DOS driver loads into the card; see docs/dcp-isa.md for the evidence
and for which entries are confirmed, probable or unknown.
Mnemonics are ours, not IBM's.
"""
COND = {0: 'c0', 1: 'eq', 2: 'c2', 3: 'c3', 4: 'c4', 5: 'lt', 6: 'gt', 7: 'al'}
RR = {0x40: 'and', 0x41: 'add', 0x44: 'or', 0x51: 'mov', 0x55: 'sub', 0x59: 'cmp', 0x43: 'shlr', 0x47: 'shrr', 0x58: 'xchg', 0x46: 'btstr', 0x4a: 'bsetr', 0x4e: 'bclrr', 0x4c: 'max', 0x50: 'min', 0x4b: 'sarr', 0x53: 'rolr', 0x57: 'rorr', 0x48: 'xor', 0x49: 'rsub'}
Q = {0: 'addq', 2: 'sarq', 4: 'movq', 5: 'subq', 6: 'cmpq'}
IMM = {0x20: 'andi', 0x24: 'ori', 0x28: 'xori', 0x30: 'movi', 0x34: 'subi', 0x38: 'cmpi'}
SZ = 'bhw?'
GRID = {(0, 0): 'and', (0, 1): 'or', (0, 2): 'xor', (1, 0): 'add', (1, 2): 'rsub', (1, 4): 'mov', (1, 5): 'sub', (1, 6): 'cmp',
        (2, 1): 'btst', (2, 2): 'bset', (2, 3): 'bclr', (2, 5): 'fset', (2, 6): 'fclr', (2, 7): 'ftog', (3, 0): 'shl', (3, 1): 'shr', (3, 2): 'sar', (3, 4): 'rol', (3, 5): 'ror'}


def imm_words(hi, mode):
    """Extra words after an immediate-group instruction (bits 7:4 = mode)."""
    if mode == 2: return 0
    if mode == 3: return 2
    if mode == 4: return 2
    return 1


def sx(v, bits):
    return v - ((v >> (bits - 1)) << bits)


def decode(w, i):
    """Return (length in words, text, kind, target) for word index i.

    kind: None, 'jmp', 'cond', 'call' or 'ret'.  target is a word index."""
    n = len(w)
    op = w[i]
    hi, a, r = op >> 8, op >> 4 & 15, op & 15
    x1 = w[i + 1] if i + 1 < n else 0
    x2 = w[i + 2] if i + 2 < n else 0
    lohi = x1 | x2 << 16
    hilo = x1 << 16 | x2
    if op == 0xa270: return 3, 'jmp   %05x' % (hilo >> 1), 'jmp', hilo >> 1
    if op == 0xa271: return 3, 'call  %05x' % (hilo >> 1), 'call', hilo >> 1
    if op == 0xa272: return 1, 'ret', 'ret', None
    if op == 0xa273: return 1, 'reti', 'ret', None
    if op == 0xa274: return 2, 'callr %05x' % (i + 2 + sx(x1, 16)), 'call', i + 2 + sx(x1, 16)
    if op & 0xf600 == 0xa200 and op & 15 in (0, 1, 2, 4, 5):
        c, inv, t = (op >> 4 & 15) | (hi & 1) << 4, 'n' if hi & 8 else '', op & 15
        nm = {0: 'jmp', 1: 'call', 2: 'ret', 4: 'callr', 5: 'reti'}[t] + ('' if c == 7 else '.%s%s' % (inv, COND.get(c, 'c%x' % c)))
        if t < 2: return 3, '%s %05x' % (nm, hilo >> 1), 'cond' if c != 7 or t else 'jmp', hilo >> 1
        if t == 4: return 2, '%s %05x' % (nm, i + 2 + sx(x1, 16)), 'cond', i + 2 + sx(x1, 16)
        return 1, nm, 'ret' if c == 7 else None, None
    if hi == 0xbf: return 1, 'loop  %05x' % (i + 1 + sx(op & 255, 8)), 'cond', i + 1 + sx(op & 255, 8)
    if hi >> 6 == 3:
        c, inv, d = (hi & 15) | (hi >> 4 & 1) << 4, hi >> 5 & 1, op & 255
        ln, t = (2, i + 2 + sx(x1, 16)) if d == 0 else (1, i + 1 + sx(d, 8))
        if c == 7: return (ln, 'nop', None, None) if inv else (ln, 'bra   %05x' % t, 'jmp', t)
        return ln, 'b%s%s %05x' % ('n' if inv else '', COND.get(c, 'c%x' % c), t), 'cond', t
    if hi < 0x20:
        if hi >> 2 == 2: return 1, 'sarq r%d,%d' % (r, op >> 4 & 63), None, None
        m = Q.get(hi >> 2, 'q%x' % (hi >> 2))
        return 1, '%s r%d,%d' % (m, r, sx(op >> 4 & 63, 6)), None, None
    if 0x20 <= hi < 0x40 and hi & 3 == 0:
        k = imm_words(hi, a)
        v = '' if k == 0 else ',%x' % (lohi if k == 2 else x1)
        g, row = {0: 1, 3: 1, 1: 0, 4: 0, 6: 2, 7: 3}.get(a, 9), hi >> 2 & 7
        nm = GRID.get((g, row), 'c%d.%d.%d' % (g, row, a))
        if a in (6, 7): v = ',%d' % (x1 >> 4)
        return 1 + k, '%-5s r%d%s' % (nm, r, v), None, None
    if hi == 0x23: return 1, 'shl   r%d,%d' % (r, a), None, None
    if hi == 0x33: return 1, 'rol   r%d,%d' % (r, a), None, None
    if hi == 0x37: return 1, 'ror   r%d,%d' % (r, a), None, None
    if hi == 0x27: return 1, 'shr   r%d,%d' % (r, a), None, None
    if hi in RR: return 1, '%s   r%d,r%d' % (RR[hi], r, a), None, None
    if hi == 0x25: return 1, 'divu  r%d,r%d' % (r, a), None, None
    if hi == 0x35: return 1, 'mul   r%d,r%d' % (r, a), None, None
    if 0x60 <= hi < 0x90:
        kind = hi >> 3 & 7 if hi >= 0x80 else (hi - 0x60) >> 3
        sz, w_ = hi >> 1 & 3, hi & 1
        nm = ('st.' if w_ else 'ld.') + SZ[sz] if sz < 3 else ('ld.sh' if w_ else 'ld.sb')
        if hi >= 0x88: return 3, '%s r%d,[%x]' % (nm, a, lohi), None, None
        if hi >= 0x80: return 3, '%s r%d,[r%d+%x]' % (nm, a, r, lohi), None, None
        if hi >= 0x78: return 2, '%s r%d,[r%d+%d]' % (nm, a, r, sx(x1, 16)), None, None
        return 1, '%s r%d,%s' % (nm, a, ('[r%d]', '[r%d]+', '-[r%d]')[(hi - 0x60) >> 3] % r), None, None
    if hi in (0x22, 0x26, 0x2a, 0x2e): return 1, '%s r%d,#%d' % ({0x22: 'b22', 0x26: 'btst', 0x2a: 'bset', 0x2e: 'bclr'}[hi], r, a), None, None
    if hi in (0x32, 0x36, 0x3a, 0x3e) and r == 0: return 1, '%-5s flag%d' % ({0x32: 'f32', 0x36: 'fset', 0x3a: 'fclr', 0x3e: 'ftog'}[hi], a), None, None
    if 0x80 <= hi < 0x88:
        return 3, '%s.%s r%d,[r%d+%x]' % ('st' if hi & 1 else 'ld', SZ[hi >> 1 & 3], a, r, lohi), None, None
    if 0x88 <= hi < 0x90:
        return 3, '%s.%s r%d,[%x]' % ('st' if hi & 1 else 'ld', SZ[hi >> 1 & 3], a, lohi), None, None
    if hi >> 3 == 0x12: return 1, 'in    r%d,io%02x' % (r, op >> 4 & 127), None, None
    if hi >> 3 == 0x13: return 1, 'out   io%02x,r%d' % (op >> 4 & 127, r), None, None
    return 1, '.op%02x  %x,%x' % (hi, a, r), None, None
