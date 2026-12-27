"""Compare the emulated card with the real one: cmp6.py DIR [-v]"""
import sys; sys.path.insert(0,'/home/claude/ia/hw6')
from rd6 import *
d=sys.argv[1]; T=G=0
def vals(v): return [x[1] for x in v] if isinstance(v,list) else v
for p in range(1,6):
    a=items('real',p); e=items(d,p); bad=[]
    for k in a:
        if k in('slot','left') : continue
        k2=k if k in e else next((x for x in e if x.split('+')[0]==k.split('+')[0] and x not in a),None)
        ok = k.split('+')[0]=='reset' or (k2 is not None and vals(a[k])==vals(e[k2])); T+=1; G+=ok
        if not ok: bad.append((k,a[k],e.get(k2)))
    print('part',p,len(a)-2,'compared,',len(bad),'different')
    if '-v' in sys.argv:
        h=lambda v: v.hex() if isinstance(v,bytes) else str([('%s:%02x'%x) for x in v or []])
        for k,x,y in bad[:60]: print('  ',k,'real',h(x)[:140],'emulated',h(y)[:140])
print(G,'of',T)
