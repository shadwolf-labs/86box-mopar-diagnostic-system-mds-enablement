"""how many answers of the real card (real) the emulated one (argument) gives"""
import rd16,collections,sys
from ov import u
r,_=rd16.read('real'); a,_=rd16.read('sim'); b,_=rd16.read(sys.argv[1]); print(len(b))
C=collections.OrderedDict(); d=collections.Counter()
for n in r:
    k=n.split('.')[0]
    if n.endswith('.out') and k in('two','early','three','zero','latch','cond','load','seq','ex'):
        w={'early':16,'cond':4,'load':28,'seq':112,'ex':0x44}.get(k,8)
        for i in range(0,len(r[n]),w):
            x=C.setdefault(k,[0,0,0]); x[0]+=r[n][i:i+w]==a[n][i:i+w]; x[1]+=r[n][i:i+w]==b[n][i:i+w]; x[2]+=1
            if k=='two':
                p,q=n.split('.')[1:3]; d[('mul' if p[0]=='3' else 'div')+'>'+('mul' if q[0]=='3' else 'div'),r[n][i:i+w]==b[n][i:i+w]]+=1
    elif k in('draw','sum') and len(r[n])>2: x=C.setdefault(k,[0,0,0]); x[0]+=r[n]==a[n]; x[1]+=r[n]==b[n]; x[2]+=1
for k,v in C.items(): print(k,'before %d now %d of %d'%tuple(v))
print(dict(d))
print('sync',[(n[4:10],u(r[n])[5],u(b[n])[5]) for n in r if n.startswith('sig.bios') and n.endswith('.out') and 'old' not in n])
