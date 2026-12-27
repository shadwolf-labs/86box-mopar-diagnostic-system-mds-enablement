"""Speed test programs of test 4 on the emulated processor, in the same units."""
import json,struct,sys
sys.path[:0]=['/home/claude/ia/re']
from boot import L,C
import rd
W=lambda d:struct.unpack('<H',d)[0]
real=rd.items(4)[1]
import gen4,gen3
names=[];progs=[]
o=gen4.timed
def t(s,n): names.append(n); progs.append(last[0]); o(s,n)
gen4.timed=t; last=[None]
p=gen3.prog
def prog(s,c): last[0]=c; p(s,c)
gen3.prog=prog
gen4.part_cpu()
L.t_new.restype=C.c_void_p; L.t_code.restype=C.POINTER(C.c_uint8)
for n,c in zip(names,progs):
    ia=C.c_void_p(L.t_new(0x81)); C.memmove(L.t_code(ia),c,len(c)); L.ia_host_io_write(ia,0xc,8); k=0
    while not L.ia_host_io_read(ia,8)&1 and k<60000: L.ia_host_run(ia,125); k+=1
    r=W(real[n]); print('%-16s %5d %5d  %+.0f%%'%(n[5:],r,k,100*(k-r)/r)); L.t_free(ia)
