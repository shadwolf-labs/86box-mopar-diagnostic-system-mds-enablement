import rd,collections,struct,sys
sys.path[:0]=['/home/claude/ia/hw']
import gen
def w(b,o): return struct.unpack_from('<H',b,o)[0]<<16|struct.unpack_from('<H',b,o+2)[0]
def fields(b):
    f=dict(r1=w(b,0),r2=w(b,4),r3=w(b,8))
    for k,n in enumerate(('fl','rh','rl','lp','sc')): f[n]=w(b,0x10+4*k)
    f['m0'],f['m1'],f['m2']=(w(b,0x30+4*k) for k in range(3))
    c=[b[(0x40+i)^1] for i in range(16)]; f['cA']=''.join(str(i) if c[i] else '-' for i in range(8)); f['cB']=''.join(str(i) if c[i+8] else '-' for i in range(8))
    return f
def load(dir):
    r={}
    for p in (4,5):
        for k,v in rd.items(p,dir)[1].items():
            if k.endswith('.out'): r[k[4:-4]]=fields(v)
    return r
# inputs, recorded from the generator
inp={}
_o=gen.cpu_case
def rec(s,name,op,pairs,mem=False):
    for i,(x,y) in enumerate(pairs): inp[name[4:]+'.%d'%i]=(x,y,op,mem)
gen.cpu_case=rec
class S:
    def __getattr__(s,n): return lambda *a,**k:None
gen.part2(S()); gen.cpu_case=_o
if __name__=='__main__':
    a,b=load('real'),load('sim')
    g=collections.OrderedDict()
    for k in a:
        n=k.rsplit('.',1)[0]; mem=inp[k][3]
        ign={'sc'}|(set() if mem else {'m0','m1','m2'})
        bad=[f for f in a[k] if f not in ign and a[k][f]!=b[k][f]]
        q=g.setdefault(n,[0,0,collections.Counter()]); q[0]+=1; q[1]+=not bad; q[2].update(bad)
    print(sum(q[1] for q in g.values()),'of',sum(q[0] for q in g.values()))
    print('ok groups',[n for n,q in g.items() if q[0]==q[1]])
    for n,q in g.items():
        if q[0]!=q[1]: print(n,'%d/%d'%(q[1],q[0]),dict(q[2]),end=' ; ')
    print(); print(collections.Counter(a[k]['fl'] for k in a),collections.Counter(hex(a[k]['sc']) for k in a).most_common(8))
