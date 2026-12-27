import rd,sys
a=rd.items(3)[1];b=rd.items(3,'sim')[1]
init=bytes((x*3+y*37)&255 for y in range(12) for x in range(64))
sw=lambda d:bytes(d[i^1] for i in range(len(d)))   # card's byte order
V0=sw(init)
import struct
def w(d,o): return struct.unpack_from('<H',d,o)[0]<<16|struct.unpack_from('<H',d,o+2)[0]
def diff(d):
    d=sw(d); out=[]
    i=0
    while i<len(d):
        if d[i]!=V0[i]:
            j=i
            while j<len(d) and j//64==i//64 and any(d[q]!=V0[q] for q in range(j,min(j+3,len(d)))): j+=1
            out.append('y%d.%d %s was %s'%(i//64,i%64,d[i:j].hex(),V0[i:j].hex())); i=j
        else: i+=1
    return out
def show(t):
    r,e=a[t+'.regs'],b[t+'.regs']
    print(t,'OK' if r==e and a.get(t+'.vram')==b.get(t+'.vram') else '',' '.join('%x'%w(r,4*k) for k in (1,4)),'extra',[hex(w(r,0x20+4*k)) for k in range(8) if w(r,0x20+4*k)!=0xeeeeeeee],'| emul',' '.join('%x'%w(e,4*k) for k in (1,4)))
    if t+'.vram' in a: print('   real',diff(a[t+'.vram'])); 
    if t+'.vram' in a and a[t+'.vram']!=b[t+'.vram']: print('   emul',diff(b[t+'.vram']))
if __name__=='__main__':
    T=[k[:-4] for k in a if k.endswith('.run')]
    for t in T:
        if any(t.startswith('pix.'+x) for x in sys.argv[1:]): show(t)
