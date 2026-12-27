"""Compare the results of test 4 on the real card with the emulated card's."""
import rd,struct
sw=lambda d:bytes(d[i^1] for i in range(len(d)))
W=lambda d:struct.unpack('<H',d)[0]
R=[rd.items(p)[1] for p in range(1,6)]; S=[rd.items(p,'sim')[1] for p in range(1,6)]
rom=[k for k in R[0] if len(R[0][k])>=64]; print('ROM and window',sum(R[0][k]==S[0][k] for k in rom),'of',len(rom),[k for k in rom if R[0][k]!=S[0][k]])
for n,i in (('drawing at 8 bits',1),('mixes, compare, other sizes',2)):
    t=[k[:-4] for k in R[i] if k.endswith('.run')]; bad=[k for k in t if any(R[i][k+x]!=S[i][k+x] for x in ('.regs','.vram'))]
    print(n,len(t)-len(bad),'of',len(t),bad)
a,b=R[3],S[3]
print('processor and window differ:',[k for k in a if a[k]!=b[k] and k[:4] not in ('time','sync','stat','dsre','iore')])
v=0;n=0
for k in a:
    # op29.1 and op2d.1 started while the multiplication before them was still running
    if k.startswith('op') and k.endswith('.out') and 'flags' not in k and k[:7] not in ('op29.1.','op2d.1.'):
        x,y=sw(a[k]),sw(b[k])
        for j in range(0,len(x),24):
            if x[j:j+24]==b'\xee'*24: continue
            n+=1; v+=x[j:j+24]==y[j:j+24]
print('multiply and divide',v,'of',n)
print('time (real/emulated, units of 15 us):',{k[5:]:(W(a[k]),W(b[k])) for k in a if k.startswith('time') and len(a[k])==2 and 'ds26' not in k})
if __name__=='__main__':
    L=lambda d:struct.unpack('>%dI'%(len(d)//4),sw(d))
    for c in (13,15): print(c,[L(q['sync%d.0.slow.out'%c])[:7] for q in (a,b)])
