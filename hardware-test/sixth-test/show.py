import sys; sys.path.insert(0,'/home/claude/ia/hw6')
from rd6 import *
for d in sys.argv[1:]:
    r=items(d,6); print('=====',d,'slot',r['slot'],r['pos'].hex(),'left',[items(d,p)['left'] for p in range(1,7)])
    print('72h', r['bda'][0x72:0x74].hex(), 'serial', r['serial'].hex()); print({k:v.hex() for k,v in r.items() if k[:3] in('3c2','3cc','por','pos','fif') and isinstance(v,bytes)})
    print('sense: from level', next((i for i in range(64) if not r['sense'][2*i]&0x10),None), 'no reading has bit 4 set;', r['sense'].hex()[:80])
    for k in r:
        if k.startswith('kbd'): print(k,kbd(r[k]))
