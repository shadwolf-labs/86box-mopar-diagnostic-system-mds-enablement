import rd17,struct,numpy as np
r,_=rd17.read('real')
u=lambda d:struct.unpack('>%dI'%(len(d)//4),bytes(d[i^1] for i in range(len(d))))
MISS=0x4fa3f170
def hits(n): return np.array([x!=MISS for x in u(r[n])],float)
def alpha(h,N=1<<20):
    k=np.arange(len(h)); f=np.abs(np.fft.rfft(h-h.mean(),N)); return f
def best(h):
    """rotation a so that the hits cluster in one window"""
    idx=np.nonzero(h)[0]; c=np.linspace(0,.5,400001)[1:];
    z=np.zeros(len(c),complex)
    for i in range(0,len(c),20000): z[i:i+20000]=np.exp(2j*np.pi*np.outer(c[i:i+20000],idx)).sum(1)
    k=np.argmax(np.abs(z)); return c[k],abs(z[k])/len(idx)
if __name__=='__main__':
    for p in (0,1,2,3,4,5,10,37,60,95): h=hits('pad.%d.out'%p); a,q=best(h); print(p,int(h.sum()),'%.6f'%a,'%.3f'%q)
