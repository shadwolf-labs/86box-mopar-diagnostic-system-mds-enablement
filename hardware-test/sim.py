#!/usr/bin/env python3
"""Run IATEST.COM with a minimal DOS and the emulated card; writes SIM.OUT."""
import ctypes as C, struct, sys, time
sys.path.insert(0, '/home/claude/ia/re')
from boot import L
from unicorn import *
from unicorn.x86_const import *
L.ia_host_window_read.restype = C.c_uint8; L.ia_host_io_read.restype = C.c_uint16; L.ia_host_pos_read.restype = C.c_uint8
RT = C.CFUNCTYPE(C.c_uint8, C.c_void_p, C.c_uint32); WT = C.CFUNCTYPE(None, C.c_void_p, C.c_uint32, C.c_uint8)
def main(dat, outname, slot=6, free=0x9f00):
    ia = C.c_void_p(L.t_new(0x83)); L.t_mon(ia, 4)
    L.ia_host_pos_write(ia, 0x102, 0x1d); L.ia_host_pos_write(ia, 0x103, 0)
    mu = Uc(UC_ARCH_X86, UC_MODE_16); mu.mem_map(0, 0xc0000); mu.mem_map(0xe0000, 0x20000)
    SEG = 0x2000; com = open('IATEST.COM', 'rb').read(); mu.mem_write(SEG*16+0x100, com)
    W0 = 0xc1000; st = dict(sel=0, tick=0, pos=0, mca=[], bad=[], runs=0, unk=[]); data = open(dat, 'rb').read(); res = bytearray(); con = []
    def mr(u, off, size, _): return sum((L.ia_host_window_read(ia, 0xc0000+off+i-W0) if W0 <= 0xc0000+off+i < W0+4096 else 255) << 8*i for i in range(size))
    def mw(u, off, size, v, _):
        for i in range(size):
            a = 0xc0000+off+i
            if W0 <= a < W0+4096: L.ia_host_window_write(ia, a-W0, v >> 8*i & 255)
            else: st['bad'].append(hex(a))
    mu.mmio_map(0xc0000, 0x20000, mr, None, mw, None)
    def rd(p, a): st['mca'].append(('r', a)); return mu.mem_read(a, 1)[0] if a < 0xc0000 else 255
    def wr(p, a, v):
        st['mca'].append(('w', a))
        if a < 0xc0000: mu.mem_write(a, bytes([v]))
    r, w = RT(rd), WT(wr); L.t_mca(ia, r, w)
    def tick(): st['tick'] += 1; mu.mem_write(0x46c, struct.pack('<I', st['tick']))
    def inp(u, port, size, _):
        if 0x100 <= port < 0x108: return L.ia_host_pos_read(ia, port) if st['sel'] == slot else 255
        if 0x1d00 <= port < 0x1d80:
            v = L.ia_host_io_read(ia, port-0x1d00)
            if port == 0x1d08 and not v & 1:
                L.ia_host_run(ia, 400000); tick()
                if L.t_stop(ia) and L.t_pc(ia) != st.get('last'): st['last'] = L.t_pc(ia); st['unk'].append(L.t_pc(ia)//2)
            return v
        st['bad'].append('in %x' % port); return 0xffff
    def outp(u, port, size, v, _):
        if 0x1d00 <= port < 0x1d80: L.ia_host_io_write(ia, port-0x1d00, v)
        else: st['bad'].append('out %x' % port)
    R = lambda x: mu.reg_read(x)
    def cf(v): 
        sp = R(UC_X86_REG_SS)*16+R(UC_X86_REG_SP); f = R(UC_X86_REG_EFLAGS); mu.reg_write(UC_X86_REG_EFLAGS, f & ~1 | v)
    def intr(u, no, _):
        ax, bx, cx, dx, ds = (R(x) for x in (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX, UC_X86_REG_DS)); ah = ax >> 8; cf(0)
        if no == 0x15 and ah == 0xc4:
            if ax & 255 == 0: mu.reg_write(UC_X86_REG_DX, 0x100)
            st['sel'] = bx & 255 if ax & 255 == 1 else 0
        elif no == 0x16: mu.reg_write(UC_X86_REG_AX, 0x1c0d)
        elif no == 0x10: con.append('<beep>')
        elif no == 0x21 and ah == 9: con.append(bytes(mu.mem_read(ds*16+dx, 400)).split(b'$')[0].decode('cp437'))
        elif no == 0x21 and ah == 2: con.append(chr(dx & 255))
        elif no == 0x21 and ah == 0x3d: mu.reg_write(UC_X86_REG_AX, 5)
        elif no == 0x21 and ah == 0x3c: mu.reg_write(UC_X86_REG_AX, 6)
        elif no == 0x21 and ah in (0x3e, 0x68): pass
        elif no == 0x21 and ah == 0x4a: st['par'] = bx
        elif no == 0x21 and ah == 0x48:
            top = SEG+st['par']+1
            if bx == 0xffff: mu.reg_write(UC_X86_REG_BX, free-top); mu.reg_write(UC_X86_REG_AX, 8); cf(1)
            else: mu.reg_write(UC_X86_REG_AX, top)
        elif no == 0x21 and ah == 0x3f: d = data[st['pos']:st['pos']+cx]; st['pos'] += len(d); mu.mem_write(ds*16+dx, d); mu.reg_write(UC_X86_REG_AX, len(d))
        elif no == 0x21 and ah == 0x40: res.extend(mu.mem_read(ds*16+dx, cx)); mu.reg_write(UC_X86_REG_AX, cx)
        elif no == 0x21 and ah == 0x4c: st['exit'] = ax & 255; mu.emu_stop()
        else: st['bad'].append('int %x ax %x' % (no, ax))
    mu.hook_add(UC_HOOK_INSN, inp, None, 1, 0, UC_X86_INS_IN); mu.hook_add(UC_HOOK_INSN, outp, None, 1, 0, UC_X86_INS_OUT); mu.hook_add(UC_HOOK_INTR, intr)
    mu.hook_add(UC_HOOK_CODE, lambda u, a, z, x: tick(), None, SEG*16+0x100+com.find(b'\x26\xa1\x6c\x04') if 0 else SEG*16+tickaddr(com), SEG*16+tickaddr(com))
    for x, v in ((UC_X86_REG_CS, SEG), (UC_X86_REG_DS, SEG), (UC_X86_REG_ES, SEG), (UC_X86_REG_SS, SEG), (UC_X86_REG_SP, 0xfffe)): mu.reg_write(x, v)
    t = time.time(); mu.emu_start(SEG*16+0x100, 0, count=0)
    open(outname, 'wb').write(res); print(''.join(con)); print('exit', st.get('exit'), 'results', len(res), 'script used %d/%d' % (st['pos'], len(data)), 'accesses outside the card:', sorted(set(st['bad']))[:5], '| PC memory touched by card:', len(st['mca']), st['mca'][:2], '%.0fs' % (time.time()-t))
    print('unknown instructions met', len(st['unk'])); return res, st
def tickaddr(com):
    # the "mov ax,[es:6ch]" inside the ticks routine is the last one in the file
    return 0x100+com.rfind(b'\x26\xa1\x6c\x00')
if __name__ == '__main__': main(sys.argv[1] if len(sys.argv) > 1 else 'IATEST.DAT', 'SIM.OUT')
