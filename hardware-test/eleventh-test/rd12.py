import struct,json,sys
H='/home/claude/ia/hw12/'
desc=json.load(open(H+'IATST10.json'))
def items(p,d='real'):
    b=open('%s%s/PART%d.OUT'%(H,d,p),'rb').read(); o=17; r={}
    for n,k in desc[p-1]:
        if o+k>len(b): break
        r[n]=b[o:o+k]; o+=k
    return r
def w(b): return struct.unpack('<%dH'%(len(b)//2),b)
if __name__=='__main__':
    d=sys.argv[1]; r=items(1,d)
    for n,v in r.items():
        if n.startswith('trace'):
            x=w(v); print(n,[ '%d:st%x/%x/%x/irq%04x'%x[i:i+5] for i in range(0,len(x),5) if any(x[i:i+5])][:12])
        elif n.startswith('box'): print('   ',n,v.hex(' ',4))
        elif n.startswith('live') and len(v)>2: print('   ',n,v.hex(' ',4))
        else: print('   ',n,'%x'%w(v))
    for p in (2,3,4):
        r=items(p,d); hit=[]; dead=[]
        for n,v in r.items():
            if n.endswith('.watch'):
                o,a,i,c,e=w(v)
                if o&0xe or i: hit.append((n[:-6],hex(o),hex(a),hex(i),c))
            if n.endswith('.loops') and not any(v): dead.append(n[:-6])
            if n.startswith('pal'): print(n,w(v)[:20] if len(v)>2 else v.hex())
        print('PART',p,len(r),'hits',hit,'\n  not looping',dead)
    r=items(5,d)
    for n,v in r.items():
        if n.startswith('ring') and n.endswith('.out'): x=w(v); print(n,[x[i+1] for i in range(0,len(x),2)])
        if n.startswith('link') and n.endswith('.out'): print(n,v[:4].hex())
    for n,v in r.items():
        if n.startswith('cond') and n.endswith('.0.out'): print(n,[''.join(str(v[(i*8+j)^1]) for j in range(8)) for i in range(7)])
