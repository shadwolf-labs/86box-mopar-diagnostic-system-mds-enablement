"""Compare the emulated card with the real one: cmp7.py DIR [-v] [part]"""
import sys; sys.path.insert(0,'/home/claude/ia/hw7')
from rd7 import *
h=lambda v: v.hex() if isinstance(v,bytes) else str(v)
d=sys.argv[1]; only=[int(x) for x in sys.argv[2:] if x.isdigit()]; T=G=0
for p in only or range(1,7):
    if p==5: continue
    a=items('real',p); e=items(d,p); bad=[]
    for k in a:
        if k in('slot','left') or k.startswith(('reset','rom','before')): continue
        T+=1
        if a[k]==e.get(k): G+=1
        else: bad.append(k)
    print('part',p,'different',len(bad),'left',a['left'],e['left'])
    if '-v' in sys.argv:
        for k in bad: print('  ',k,'real',h(a[k]),'emu',h(e.get(k)))
print(G,'of',T)
