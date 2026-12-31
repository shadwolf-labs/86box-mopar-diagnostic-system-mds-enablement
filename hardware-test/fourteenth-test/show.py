import rd15,struct,json,sys
for d in sys.argv[1:]:
    s,runs=rd15.read(d); print('=====',d,len(s),runs)
    for k in range(6): print('pc',('nothing','status port x64','ROM bytes x64','ROM words x64','RAM words x64','ROM call x16')[k],[struct.unpack('<IH',s['pc.%d.%d'%(k,n)]) for n in range(3) if 'pc.%d.%d'%(k,n) in s])
    for n in s:
        if n.startswith('card') and n.endswith('.n'): print(n,struct.unpack('>I',bytes(s[n][i^1] for i in range(4)))[0])
    log=json.load(open('aixcolors.json')); want=bytes(v for r,p,v in log if r)
    for k in (0,1):
        got=b''.join(s[n] for n in s if n.startswith('run%d.aix'%k)); df=[i for i in range(min(len(got),len(want))) if got[i]!=want[i]]; print('aix',k,len(got),len(want),'different',len(df),df[:12])
    print({n:s[n].hex() for n in s if n.startswith('self')}); print({n[4:]:s[n].hex() for n in s if n.startswith('run.r') and n[-1] in '01' and s[n]!=b'\0\0'})
