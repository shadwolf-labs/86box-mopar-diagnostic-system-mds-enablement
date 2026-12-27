from cover import *
tab=[]
for o in range(0x50,0x1c0,4):
    h,l=struct.unpack_from('<HH',D0,o); v=h<<16|l; tab.append(v)
print('table entries',len(tab),[hex(x) for x in tab])
seeds=[0,3]+[v//2 for v in tab if 0<v<len(C0) and v%2==0]
s,o,c,b=trace(W,seeds)
def rep(name,s,o,c,b):
    good=sum(1 for r in R if r in o and o[r]==r-1 and s[o[r]]==3); inop=sum(1 for r in R if r in s)
    other=sum(1 for r in R if r in o and not(o[r]==r-1 and s[o[r]]==3))
    print(name,'instrs',len(s),'words',len(set(s)|set(o)),'/',N,'conflicts',len(c),'oob',b,'relocs ok',good,'bad',inop+other,'of',len(R))
rep('seeds',s,o,c,b)
print([(hex(x),'%04x'%W[y],hex(y),z and hex(z)) for x,y,z in c[:40]])
for x,y,z in c[:6]: print(' '.join('%05x:%s'%(k,dcpdis.decode(W,k)[1]) for k in range(y-2,y+4)), '| from',z and dcpdis.decode(W,z)[1], [('%04x'%W[k]) for k in range(y-3,y+4)])
import random; random.seed(1); rs=random.sample(range(N),len(seeds)); rep('control: random starts',*trace(W,rs))
sh=list(W); random.shuffle(sh); rep('control: shuffled program',*trace(sh,seeds))

un=collections.Counter(W[i]>>8 for i in s if '.op' in dcpdis.decode([W[i],0,0],0)[1] or ' q' in dcpdis.decode([W[i],0,0],0)[1])
print('undecoded: %d of %d instrs'%(sum(un.values()),len(s)),[(hex(k),v) for k,v in un.most_common()])
im=collections.Counter((W[i]>>8,W[i]>>4&15) for i in s if 0x20<=W[i]>>8<0x40 and (W[i]>>8)&3==0)
print('imm modes',sorted((hex(a),b,n) for (a,b),n in im.items()))
io=collections.Counter(((W[i]>>11==0x13) and 'out' or 'in',W[i]>>4&127) for i in s if W[i]>>11 in(0x12,0x13))
print('io',sorted((a,hex(b),n) for (a,b),n in io.items()))
