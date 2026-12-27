#!/usr/bin/env python3
"""Run the self-test in the card's ROM against the emulated card.

usage: post.py rom8k.bin [monitor ID]"""
import ctypes as C, sys, time, collections
sys.path.insert(0, '/home/claude/ia/re')
from boot import L
from unicorn import *
from unicorn.x86_const import *
L.ia_host_window_read.restype = C.c_uint8; L.ia_host_io_read.restype = C.c_uint16; L.ia_host_pos_read.restype = C.c_uint8
ROM = open(sys.argv[1], 'rb').read(); MON = int(sys.argv[2]) if len(sys.argv) > 2 else 7
ia = C.c_void_p(L.t_new(0x81)); L.t_mon(ia, MON); L.t_vga(ia, 1); L.t_rom(ia, ROM)
L.ia_host_pos_write(ia, 0x102, 0x2b); L.ia_host_pos_write(ia, 0x103, 0x58)
BASE = 0xd6000; IO = 0x1d00
mu = Uc(UC_ARCH_X86, UC_MODE_16); mu.mem_map(0, 0xd6000); mu.mem_map(0xd8000, 0x28000)
st = dict(rf=0, sel=5, t0=0); con = []; tail = collections.deque(maxlen=30); irq = [0]
def run(n): L.ia_host_run(ia, n)
def mr(u, off, size, _):
    run(4)
    return sum((ROM[off+i] if off+i < 0x1000 else L.ia_host_window_read(ia, off+i-0x1000)) << 8*i for i in range(size))
def mw(u, off, size, v, _):
    if off < 0x1000: return
    if size == 1: L.ia_host_window_write(ia, off-0x1000, v & 255)
    else: L.ia_host_window_writew(ia, off-0x1000, v & 65535)
# Code runs from both halves, so they are ordinary memory here; data accesses
# to the window are exchanged with the card as they happen.
mu.mem_map(BASE, 0x2000); mu.mem_write(BASE, ROM); dirty = [False]
def rd(u, acc, a, size, v, _): mu.mem_write(a, mr(u, a-BASE, size, 0).to_bytes(size, 'little')); dirty[0] = True
def wt(u, acc, a, size, v, _): mw(u, a-BASE, size, v & ((1 << 8*size)-1), 0); dirty[0] = True
mu.hook_add(UC_HOOK_MEM_READ, rd, None, BASE+0x1000, BASE+0x1fff); mu.hook_add(UC_HOOK_MEM_WRITE, wt, None, BASE, BASE+0x1fff)
RT = C.CFUNCTYPE(C.c_uint8, C.c_void_p, C.c_uint32); WT = C.CFUNCTYPE(None, C.c_void_p, C.c_uint32, C.c_uint8)
r = RT(lambda p, a: mu.mem_read(a, 1)[0] if a < 0xd6000 else 255); w = WT(lambda p, a, v: mu.mem_write(a, bytes([v])) if a < 0xd6000 else None); L.t_mca(ia, r, w)
log = []
def inp(u, port, size, _):
    run(8)
    if port == 0x61: st['rf'] ^= 0x10; run(240)  # the loop runs from slow ROM and misses every other interval
    if port == 0x61: return st['rf']
    if 0x100 <= port < 0x108: return L.ia_host_pos_read(ia, port)
    if IO <= port < IO+0x80: v = L.ia_host_io_read(ia, port-IO); log.append(('r%02x' % (port-IO), v)); return v
    return 0xff
def restore(r, v):
    if r == 0 and not v & 0xc3 and dirty[0]: mu.mem_write(BASE+0x1000, ROM[0x1000:]); dirty[0] = False
def outp(u, port, size, v, _):
    run(8)
    if IO <= port < IO+0x80: L.ia_host_io_write(ia, port-IO, v); restore(port-IO, v); log.append(('w%02x' % (port-IO), v))
reg = lambda x: mu.reg_read(x)
def intr(u, no, _):
    ax = reg(UC_X86_REG_AX)
    if no == 0x10 and ax >> 8 == 0xe: con.append(chr(ax & 255))
    else: con.append('<int %x ax %x>' % (no, ax))
mu.hook_add(UC_HOOK_INSN, inp, None, 1, 0, UC_X86_INS_IN); mu.hook_add(UC_HOOK_INSN, outp, None, 1, 0, UC_X86_INS_OUT); mu.hook_add(UC_HOOK_INTR, intr)
seen = []
STEP = {0x4dc: '1 ROM checksum', 0x1576: '2', 0x53d: '3 instruction RAM', 0x1131: '4 memory', 0x1000: '6', 0x1466: '7', 0x161f: '8', 0x26f: 'FAILED', 0x1b3: 'start', 0x18c0: 'monitor?', 0x181a: '181a', 0x175b: '175b', 0x2cf: 'return'}
def code(u, a, size, _):
    p = a-BASE
    if p in STEP: print('  %-20s %s' % (STEP[p], ''.join(con)[-80:]), 'time %.0f ms' % (L.t_cyc(ia)*0.00012), flush=True); log.clear() if p != 0x26f else print('   last card accesses', log[-40:])
for p in STEP: mu.hook_add(UC_HOOK_CODE, code, None, BASE+p, BASE+p)
mu.mem_write(0x7000, b'\xf4')
for x, v in ((UC_X86_REG_CS, BASE >> 4), (UC_X86_REG_DS, 0x40), (UC_X86_REG_ES, 0x40), (UC_X86_REG_SS, 0x700), (UC_X86_REG_SP, 0x7f00)): mu.reg_write(x, v)
mu.mem_write(0x7000+0x7f00, bytes([0, 0, 0, 7]))          # return address 0700:0000
t = time.time()
try: mu.emu_start(BASE+3, 0x7000, timeout=int(float(sys.argv[3] if len(sys.argv) > 3 else 60)*1e6))
except UcError as e: print('stopped:', e)
print('at %05x' % (reg(UC_X86_REG_CS)*16+reg(UC_X86_REG_IP)-BASE), 'text', ''.join(con), 'processor at %x stop %d' % (L.t_pc(ia)//2, L.t_stop(ia)), '%.0f s' % (time.time()-t)); print(log[-24:])
