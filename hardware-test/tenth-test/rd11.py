import struct,json
H='/home/claude/ia/hw11/'
desc=json.load(open(H+'IATEST9.json')); OPS={}
for l in []:
    for n,o in l or []: OPS[n]=o
def items(p,d='real'):
    b=open('%s%s/PART%d.OUT'%(H,d,p),'rb').read(); o=17; r={}
    for n,k in desc[p-1]:
        if o+k>len(b): break
        r[n]=b[o:o+k]; o+=k
    return b[:17],r,len(b)-o
