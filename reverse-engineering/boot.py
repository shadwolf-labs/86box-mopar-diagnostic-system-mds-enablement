import ctypes as C,sys

from load import *
import dcpdis
L=C.CDLL('/home/claude/ia/re/libia.so'); L.t_new.restype=C.c_void_p; L.t_local.restype=C.POINTER(C.c_uint8); L.t_code.restype=C.POINTER(C.c_uint8)
for f in('t_pc','t_reg','t_io'): getattr(L,f).restype=C.c_uint32
def boot(banks=1,n=400):
    i=C.c_void_p(L.t_new(banks)); C.memmove(L.t_code(i),C0,len(C0)); C.memmove(L.t_local(i),D0,len(D0))
    C.memmove(C.addressof(L.t_local(i).contents)+0xc,b'\x00\x20',2)
    L.ia_host_io_write(i,0xc,8)
    for k in range(n):
        L.ia_host_run(i,10000)
        if L.t_stop(i): break
    return i
def show(i):
    pc=L.t_pc(i)//2
    print('stop',L.t_stop(i),'pc %05x'%pc,'%04x'%W[pc] if pc<N else '',dcpdis.decode(W,pc)[1] if pc<N else '','| host status',L.ia_host_io_read(i,8)&1,'err byte',L.t_local(i)[0xb],[hex(L.t_reg(i,n)) for n in range(16)])
if __name__=='__main__': show(boot())
