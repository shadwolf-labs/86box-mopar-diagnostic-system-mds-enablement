#!/usr/bin/env python3
"""Run IATEST.COM with a minimal DOS and the emulated card; writes SIM.OUT."""
import ctypes as C, struct, sys, time
sys.path.insert(0, '/home/claude/ia/re')
from boot import L
from unicorn import *
from unicorn.x86_const import *
L.ia_host_window_base.restype = L.ia_host_window_size.restype = C.c_uint32; L.ia_host_window_read.restype = L.ia_host_window_readb.restype = C.c_uint8; L.ia_host_io_read.restype = C.c_uint16; L.ia_host_pos_read.restype = C.c_uint8
RT = C.CFUNCTYPE(C.c_uint8, C.c_void_p, C.c_uint32); WT = C.CFUNCTYPE(None, C.c_void_p, C.c_uint32, C.c_uint8)
sys.path.insert(1,'/home/claude/ia/hw2')
import rd as rd2
REALROM = open('/home/claude/ia/hw2/real/rom.bin','rb').read()*8
ROM8 = open('/home/claude/ia/rom16k.bin','rb').read(); ROM2 = ROM8[4096:]
def main(needs=1, slot=6, free=0x9f00, words=True, dead=False, errs=(), rom=REALROM, out='sim', limit=600):
    import os; os.makedirs(out, exist_ok=True)
    files = {}; fh = {}; nh = [5]; nio = [0]
    ia = C.c_void_p(L.t_new(0x81)); L.t_mon(ia, 7); L.t_vga(ia, 1); L.t_rom(ia, ROM8)
    L.ia_host_pos_write(ia, 0x102, 0x1d); L.ia_host_pos_write(ia, 0x103, 0)
    mu = Uc(UC_ARCH_X86, UC_MODE_16); mu.mem_map(0, 0xc0000); mu.mem_map(0xe0000, 0x20000)
    SEG = 0x2000; com = open('IATEST8.COM', 'rb').read(); mu.mem_write(SEG*16+0x100, com)
    W0 = 0xc1000; st = dict(sel=0, tick=0, pos=0, mca=[], bad=[], runs=0, unk=[]); con = []; blocks = []; notes = []
    def mr(u, off, size, _):
        b, n = L.ia_host_window_base(ia)-0xc0000, L.ia_host_window_size(ia)
        if b <= off < b+n: return L.ia_host_window_readb(ia, off) if size == 1 else sum(L.ia_host_window_read(ia, off+i) << 8*i for i in range(size))
        if off < 0x1000: return int.from_bytes(ROM8[off:off+size], 'little')
        return (1 << 8*size)-1
    def mw(u, off, size, v, _):
        b, n = L.ia_host_window_base(ia)-0xc0000, L.ia_host_window_size(ia)
        if not b <= off < b+n: return
        if size == 1: L.ia_host_window_write(ia, off, v & 255)
        else:
            for i in range(0, size, 2): L.ia_host_window_writew(ia, off+i, v >> 8*i & 65535)
    mu.mmio_map(0xc0000, 0x20000, mr, None, mw, None)
    def rd(p, a): st['mca'].append(('r', a)); return mu.mem_read(a, 1)[0] if a < 0xc0000 else 255
    def wr(p, a, v):
        st['mca'].append(('w', a))
        if a < 0xc0000: mu.mem_write(a, bytes([v]))
    r, w = RT(rd), WT(wr); L.t_mca(ia, r, w)
    def tick():
        if not dead and L.ia_host_io_read(ia, 0xc) & 8: L.ia_host_run(ia, 3000)
        st['tick'] += 1; mu.mem_write(0x46c, struct.pack('<I', st['tick']))
    def inp(u, port, size, _):
        if 0x100 <= port < 0x108: return L.ia_host_pos_read(ia, port) if st['sel'] == slot else 255
        if 0x1d00 <= port < 0x1d80:
            v = L.ia_host_io_read(ia, port-0x1d00)
            if port == 0x1d28:
                L.ia_host_run(ia, 400); st['n28'] = st.get('n28', 0)+1
                if st['n28'] % 1200 == 0: tick()
            if port == 0x1d08 and not v & 1:
                if not dead: L.ia_host_run(ia, 125 if st.get("rf_t") else 400000)
                tick()
                if L.t_stop(ia) and L.t_pc(ia) != st.get('last'): st['last'] = L.t_pc(ia); st['unk'].append(L.t_pc(ia)//2)
            return v
        if 0x3c0 <= port < 0x3e0: return port & 255
        if port == 0x61: st['rf'] = st.get('rf', 0) ^ 0x10; return st['rf']
        st['bad'].append('in %x' % port); return 0xffff
    def outp(u, port, size, v, _):
        if 0x1d00 <= port < 0x1d80: L.ia_host_io_write(ia, port-0x1d00, v)
        elif 0x3c0 <= port < 0x3e0:
            st['vga'] = st.get('vga', 0)+1
            L.ia_host_watch(ia, port)
        elif port in (0x42, 0x43, 0x61):
            if port == 0x42: notes.append(v)
        else: st['bad'].append('out %x' % port)
    R = lambda x: mu.reg_read(x)
    def cf(v): 
        sp = R(UC_X86_REG_SS)*16+R(UC_X86_REG_SP); f = R(UC_X86_REG_EFLAGS); mu.reg_write(UC_X86_REG_EFLAGS, f & ~1 | v)
    def intr(u, no, _):
        ax, bx, cx, dx, ds = (R(x) for x in (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX, UC_X86_REG_DX, UC_X86_REG_DS)); ah = ax >> 8; cf(0)
        if no == 0x15 and ah == 0xc4:
            if ax & 255 == 0: mu.reg_write(UC_X86_REG_DX, 0x100)
            st['sel'] = bx & 255 if ax & 255 == 1 else 0
        elif no == 0x16 and ah == 1:
            f = mu.reg_read(UC_X86_REG_EFLAGS); mu.reg_write(UC_X86_REG_EFLAGS, f | 0x40)
        elif no == 0x16: st['keys'] = st.get('keys', 0)+1; mu.reg_write(UC_X86_REG_AX, 0x1c0d)
        elif no == 0x10 and ax >> 8: st['bios'] = st.get('bios', 0)+1
        elif no == 0x10: con.append('<video %x>' % (ax & 255))
        elif no == 0x21 and ah == 9: con.append(bytes(mu.mem_read(ds*16+dx, 400)).split(b'$')[0].decode('cp437'))
        elif no == 0x21 and ah == 2: con.append(chr(dx & 255))
        elif no == 0x21 and ah in (0x0d, 0x25, 0x2e, 0x68): pass
        elif no == 0x21 and ah in (0x3d, 0x3c):
            name = bytes(mu.mem_read(ds*16+dx, 16)).split(b'\0')[0].decode()
            if ah == 0x3d:
                if not os.path.exists(name): mu.reg_write(UC_X86_REG_AX, 2); cf(1); return
                fh[nh[0]] = [bytearray(open(name, 'rb').read()), 0, None]
            else: fh[nh[0]] = [bytearray(), 0, name]
            mu.reg_write(UC_X86_REG_AX, nh[0]); nh[0] += 1
        elif no == 0x21 and ah == 0x3e:
            f = fh.pop(bx, None)
            if f and f[2]: files[f[2]] = bytes(f[0])
        elif no == 0x21 and ah == 0x42: fh[bx][1] = cx << 16 | dx
        elif no == 0x21 and ah == 0x4a: st['par'] = bx; st['top'] = SEG+bx
        elif no == 0x21 and ah == 0x48:
            left = free-st['top']-1
            if bx > left: mu.reg_write(UC_X86_REG_BX, left); mu.reg_write(UC_X86_REG_AX, 8); cf(1)
            else: mu.reg_write(UC_X86_REG_AX, st['top']+1); blocks.append((st['top']+1, bx)); st['top'] += bx+1
        elif no == 0x21 and ah in (0x3f, 0x40):
            nio[0] += 1
            if nio[0] in errs: mu.reg_write(UC_X86_REG_AX, 0x1f); cf(1); return
            f = fh[bx]
            if ah == 0x3f: d = bytes(f[0][f[1]:f[1]+cx]); mu.mem_write(ds*16+dx, d); f[1] += len(d); mu.reg_write(UC_X86_REG_AX, len(d))
            else: f[0][f[1]:f[1]+cx] = mu.mem_read(ds*16+dx, cx); f[1] += cx; mu.reg_write(UC_X86_REG_AX, cx)
        elif no == 0x21 and ah == 0x4c: st['exit'] = ax & 255; mu.emu_stop()
        else: st['bad'].append('int %x ax %x' % (no, ax))
    mu.hook_add(UC_HOOK_INSN, inp, None, 1, 0, UC_X86_INS_IN); mu.hook_add(UC_HOOK_INSN, outp, None, 1, 0, UC_X86_INS_OUT); mu.hook_add(UC_HOOK_INTR, intr)
    mu.hook_add(UC_HOOK_CODE, lambda u, a, z, x: tick(), None, SEG*16+0x100+com.find(b'\x26\xa1\x6c\x04') if 0 else SEG*16+tickaddr(com), SEG*16+tickaddr(com))
    for x, v in ((UC_X86_REG_CS, SEG), (UC_X86_REG_DS, SEG), (UC_X86_REG_ES, SEG), (UC_X86_REG_SS, SEG), (UC_X86_REG_SP, 0xfffe)): mu.reg_write(x, v)
    t = time.time(); mu.emu_start(SEG*16+0x100, 0, timeout=limit*1000000, count=0); st['ip'] = mu.reg_read(UC_X86_REG_IP)
    for n, d in files.items(): open(os.path.join(out, n), 'wb').write(d)
    tone = [round(1193181/(notes[i] | notes[i+1] << 8)) for i in range(0, len(notes)-1, 2)]
    print(''.join(con)[-330:].strip()); print('exit', st.get('exit'), {n: len(d) for n, d in files.items()}); print('ip %x' % st['ip'], 'tones', tone[:60], 'keys', st.get('keys'), 'ticks', st['tick'])
    m = [a for _, a in st['mca']]; print('outside the card:', sorted(set(st['bad']))[:5], '| PC memory used by card', ('%x-%x' % (min(m), max(m))) if m else None, '%.0fs' % (time.time()-t)); return files, st
def tickaddr(com):
    # the "mov ax,[es:6ch]" inside the ticks routine is the last one in the file
    return 0x100+com.rfind(b'\x26\xa1\x6c\x00')
if __name__ == '__main__': main()
