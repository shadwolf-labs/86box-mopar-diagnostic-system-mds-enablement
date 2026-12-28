"""Speed of every timed program of tests 4 and 6: real card, emulated card."""
import sys,struct,json,ctypes as C
sys.path[:0]=['/home/claude/ia/hw3','/home/claude/ia/hw','/home/claude/ia/hw5','/home/claude/work','/home/claude/ia/hw8/v1','/home/claude/ia/hw8','/home/claude/ia/hw4','/home/claude/ia/re']
from boot import L
import gen3,gen4
L.t_new.restype=C.c_void_p; L.t_code.restype=C.POINTER(C.c_uint8); W=lambda d:struct.unpack('<H',d)[0]
def collect(run):
    out=[];last=[None];o,p=gen4.timed,gen3.prog
    def t(s,n): out.append((n,last[0])); o(s,n)
    def prog(s,c): last[0]=c; p(s,c)
    gen4.timed=t; gen3.prog=prog; run(); gen4.timed=o; gen3.prog=p; return out
def speed(c):
    ia=C.c_void_p(L.t_new(0x81)); C.memmove(L.t_code(ia),c,len(c)); L.ia_host_io_write(ia,0xc,8); k=0
    while not L.ia_host_io_read(ia,8)&1 and k<60000: L.ia_host_run(ia,125); k+=1
    L.t_free(ia); return k*125/125.8
import importlib.util
def load(n,f): s=importlib.util.spec_from_file_location(n,f); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
r4=load('r4','/home/claude/ia/hw4/rd.py'); r8=load('r8','/home/claude/ia/hw8/v1/rd8.py'); g8=load('g8','/home/claude/ia/hw8/gen8_v1.py')
import os; bad=0;n=0
for title,real,items in (('test 4',r4.items(4)[1],None),('test 6',r8.items(4,'real')[1],None)):
    os.chdir('/home/claude/ia/hw4'); P=collect(gen4.part_cpu if title=='test 4' else g8.part_program)
    for k,c in P:
        a,b=W(real[k]),speed(c); d=100*(b-a)/a; n+=1
        if abs(d)>2: bad+=1; print('%s %-16s %5d %5.0f  %+.0f%%'%(title,k[5:],a,b,d))
print(n,'timed,',bad,'more than 2% off')
