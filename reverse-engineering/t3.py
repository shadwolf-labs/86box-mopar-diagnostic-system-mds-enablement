from ai import *
import numpy as np
from PIL import Image
L.t_unk.restype=C.c_uint32
P=struct.pack
if __name__=='__main__':
    p=PC(mon=4,typ=2)
    def go(n,fn,b):
        try: r=p.ai(fn,b); print('%-8s ok'%n,'unknown pixel cmds: %x'%L.t_unk(p.ia)); return r
        except Stop: return None
    go('HOPEN',8,P('<BBB',0,0,0)); go('HINIT',48,P('<H',0x7000))
    for i,(x,y,w,h) in enumerate([(100,100,300,200),(200,180,300,200),(600,50,200,400)]):
        go('HSCOL',7,P('<I',0x20+i*0x30)); go('HRECT',32,P('<HHHH',x,y,w,h))
    go('HSCOL',7,P('<I',0xff))
    for k in range(0,1024,64): go('HLINE',0,P('<HHHH',512,700,k,480)) if k in(0,64,448,512,960) else None
    go('HLINE',0,P('<HHHHHH',50,50,950,50,950,740))
    a=np.frombuffer(C.string_at(L.t_local(p.ia),1024*1024),np.uint8).reshape(1024,1024)
    b=a.reshape(1024,512,2)[:,:,::-1].reshape(1024,1024)[:768]
    print(np.unique(b,return_counts=True)); Image.fromarray(b).save('t3.png')
