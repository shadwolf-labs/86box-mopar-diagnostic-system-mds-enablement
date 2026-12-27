"""Split IMGAIDOS.SYS (named by the DCP_DRIVER variable) into its two card programs."""
import os, struct
d=open(os.environ['DCP_DRIVER'],'rb').read()
C0=d[0x4400:0x4400+0xdd46];D0=d[0x12146:0x12146+0x51e6];C1=d[0x1732c:0x1732c+0xdd46];D1=d[0x25072:0x25072+0x51e6]
W=struct.unpack('<%dH'%(len(C0)//2),C0);W1=struct.unpack('<%dH'%(len(C1)//2),C1);N=len(W)
diff=[i for i in range(N) if W[i]!=W1[i]]
# relocated 32-bit = low word +0x8000, high word +0x7d
R=set();i=0
while i<N-1:
    a=W[i]|W[i+1]<<16;b=W1[i]|W1[i+1]<<16
    if b-a==0x7d8000: R.add(i);i+=2;continue
    i+=1
