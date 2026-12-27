"""Call Adapter Interface functions through IBM's unmodified driver."""
import ctypes as C,struct,sys,io,contextlib
from unicorn import *
from unicorn.x86_const import *
from boot import L,W,W1,N,dcpdis
WW=W1
drv=open('/home/claude/work/drv.sys','rb').read()
L.ia_host_window_read.restype=C.c_uint8;L.ia_host_io_read.restype=C.c_uint16;L.ia_host_pos_read.restype=C.c_uint8
RT=C.CFUNCTYPE(C.c_uint8,C.c_void_p,C.c_uint32);WT=C.CFUNCTYPE(None,C.c_void_p,C.c_uint32,C.c_uint8)
class Stop(Exception):pass
SEG=0x1000
class PC:
    def __init__(s,banks=0x81,mon=0xa,typ=2,vga=0,rom=None):
        s.ia=C.c_void_p(L.t_new(banks));ia=s.ia;L.t_mon(ia,mon);L.t_vga(ia,vga)
        L.ia_host_pos_write(ia,0x102,0x1d);L.ia_host_pos_write(ia,0x103,0)
        img=bytearray(drv[0x600:]);n,tab=struct.unpack_from('<H',drv,6)[0],struct.unpack_from('<H',drv,0x18)[0]
        for k in range(n):
            o,sg=struct.unpack_from('<HH',drv,tab+4*k);a=sg*16+o
            struct.pack_into('<H',img,a,(struct.unpack_from('<H',img,a)[0]+SEG)&0xffff)
        mu=s.mu=Uc(UC_ARCH_X86,UC_MODE_16);mu.mem_map(0,0xc0000);mu.mem_map(0xe0000,0x20000);mu.mem_write(SEG*16,bytes(img))
        s.out=[];s.sel=0;s.err=None;W0=0xc1000
        def mr(u,off,size,_):
            if rom and off<0x1000:return int.from_bytes(rom[off:off+size],'little')
            return sum((L.ia_host_window_read(ia,0xc0000+off+i-W0) if W0<=0xc0000+off+i<W0+4096 else 255)<<8*i for i in range(size))
        def mw(u,off,size,v,_):
            a=0xc0000+off
            if not W0<=a<W0+4096:return
            if size==1:L.ia_host_window_write(ia,a-W0,v&255)
            else:
                for i in range(0,size,2):L.ia_host_window_writew(ia,a+i-W0,v>>8*i&65535)
        mu.mmio_map(0xc0000,0x20000,mr,None,mw,None)
        s.r=RT(lambda p,a:mu.mem_read(a,1)[0] if a<0xc0000 else 0xff)
        s.w=WT(lambda p,a,v:mu.mem_write(a,bytes([v])) if a<0xc0000 else None)
        L.t_mca(ia,s.r,s.w)
        s.polls=0
        def inp(u,port,size,_):
            if 0x100<=port<0x108:return L.ia_host_pos_read(ia,port) if s.sel==3 else 255
            if 0x1d00<=port<0x1d80:
                v=L.ia_host_io_read(ia,port-0x1d00)
                if port==0x1d08:
                    s.polls+=1
                    L.ia_host_run(ia,3000)
                    if L.t_stop(ia) or s.polls>30000:s.err='card stopped' if L.t_stop(ia) else 'timeout';u.emu_stop()
                return v
            return 0xffff
        def outp(u,port,size,v,_):
            if 0x1d00<=port<0x1d80:L.ia_host_io_write(ia,port-0x1d00,v)
        def intr(u,no,_):
            ax,bx,dx,ds=(u.reg_read(r) for r in(UC_X86_REG_AX,UC_X86_REG_BX,UC_X86_REG_DX,UC_X86_REG_DS))
            if no==0x15 and ax>>8==0xc4:
                if ax&255==0:u.reg_write(UC_X86_REG_DX,0x100)
                s.sel=bx&255 if ax&255==1 else 0
            elif no==0x15:L.ia_host_run(ia,8000000)
            elif no==0x21 and ax>>8==9:s.out.append(bytes(u.mem_read(ds*16+dx,200)).split(b'$')[0].decode('cp437'))
            elif no==0x21 and ax>>8==2:s.out.append(chr(dx&255))
        mu.hook_add(UC_HOOK_INSN,inp,None,1,0,UC_X86_INS_IN);mu.hook_add(UC_HOOK_INSN,outp,None,1,0,UC_X86_INS_OUT);mu.hook_add(UC_HOOK_INTR,intr)
        s.near(0x2eae,0);s.mu.mem_write(SEG*16+0x142+6,bytes([typ]));s.mu.mem_write(SEG*16+0x6d,b'\1\0')
        if rom:s.near(0x3076)
        s.near(0x2cb1,1);s.near(0x15c6,si=0x141a);L.ia_host_run(ia,8000000)
    def go(s,addr,sp,si=0):
        mu=s.mu
        for r,v in((UC_X86_REG_CS,SEG),(UC_X86_REG_DS,SEG),(UC_X86_REG_ES,SEG),(UC_X86_REG_SS,0x9000),(UC_X86_REG_SP,sp),(UC_X86_REG_SI,si)):mu.reg_write(r,v)
        s.err=None;s.polls=0
        mu.emu_start(SEG*16+addr,SEG*16+0xfff0,count=200000000)
    def near(s,addr,*a,si=0):
        sp=0xf000
        for x in a+(0xfff0,):sp-=2;s.mu.mem_write(0x90000+sp,struct.pack('<H',x))
        s.go(addr,sp,si)
    def ai(s,fn,params):
        """params: the function's data after the length word; returns the block afterwards"""
        blk=struct.pack('<H',len(params))+params;s.mu.mem_write(0x80000,blk)
        sp=0xf000
        for x in(0x8000,0,SEG,0xfff0):sp-=2;s.mu.mem_write(0x90000+sp,struct.pack('<H',x))
        s.mu.reg_write(UC_X86_REG_BX,fn)
        s.go(0x488,sp)
        if s.err:
            pc=L.t_pc(s.ia)//2;print('fn %d: %s at %05x %s %s'%(fn,s.err,pc,'%04x'%WW[pc] if pc<N else'-',dcpdis.decode(WW,pc)[1] if pc<N else''),[hex(L.t_reg(s.ia,n))for n in range(16)]);raise Stop
        return bytes(s.mu.mem_read(0x80002,len(params)))
