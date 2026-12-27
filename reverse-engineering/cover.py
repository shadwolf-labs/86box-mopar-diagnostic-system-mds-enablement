import sys,collections,struct,random

from load import *
import dcpdis
def trace(w,seeds,R=()):
    seen={};conf=[];own={};q=[(s,None) for s in seeds];bad=0
    while q:
        i,src=q.pop()
        while True:
            if not 0<=i<len(w): bad+=1;break
            if i in seen: break
            if i in own: conf.append((i,own[i],src));break
            ln,t,k,tg=dcpdis.decode(w,i); seen[i]=ln
            for j in range(i+1,i+ln):
                if j in seen: conf.append((j,i,src))
                own[j]=i
            if tg is not None: q.append((tg,i))
            if k in('jmp','ret'): break
            i+=ln
    return seen,own,conf,bad
if __name__=='__main__':
    # code pointers held in the data image: byte addresses, high word first or low first
    seeds=[0,3]
    s,o,c,b=trace(W,seeds); print('from vectors: instrs',len(s),'words',len(s)+len(o),'of',N,'conflicts',len(c),'out of range',b)
    print([(hex(x),hex(y),z and hex(z)) for x,y,z in c[:20]])
    ops=collections.Counter(W[i]>>8 for i in s)
    # relocations must sit exactly in the operand of a 3-word instruction
    good=sum(1 for r in R if r in o and o[r]==r-1 and s[o[r]]==3); inop=sum(1 for r in R if r in s); 
    print('relocs covered as 32-bit operand',good,'wrongly read as opcode',inop,'unreached',len(R)-good-inop)
    im=collections.defaultdict(collections.Counter)
    for i in s:
        if 0x20<=W[i]>>8<0x40 and (W[i]>>8)&3==0: im[W[i]>>4&15][W[i]>>8]+=1
    print({hex(k):{hex(a):b for a,b in v.items()} for k,v in sorted(im.items())})
    print('unknown ops',[(hex(k),v) for k,v in ops.most_common() if '.op' in dcpdis.decode([k<<8,0,0],0)[1]])
