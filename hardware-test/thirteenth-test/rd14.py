import json,struct,glob,sys
H='/home/claude/ia/hw14/'
G=json.load(open(H+'IATST11.json')); SIG=b'IATST11\0'
def read(d):
    r={}; runs=[]
    for fn in sorted(glob.glob(H+d+'/RUN_*.OUT')):
        b=open(fn,'rb').read(); o=0; last=None
        while o<len(b):
            if b[o:o+8]==SIG: o+=17; continue
            if b[o:o+2]!=b'GG': print('??',fn,o,b[o:o+16].hex()); break
            k=struct.unpack_from('<H',b,o+2)[0]; o+=4; name,f=G[k-1]; last=(k,name); done=True
            for n,ln in f:
                if o+ln>len(b): done=False; break
                r[n]=b[o:o+ln]; o+=ln
            if not done: last=(k,name,'cut'); break
        runs.append((fn[-9:],len(b),last))
    return r,runs
if __name__=='__main__':
    r,runs=read(sys.argv[1]); print(len(r),'of',sum(len(f) for _,f in G),runs)
