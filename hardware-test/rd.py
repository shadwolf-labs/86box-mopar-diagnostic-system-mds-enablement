import json,collections
desc=json.load(open('/home/claude/ia/hw3/IATEST3.json'))
def items(p,dir='real'):
    b=open('/home/claude/ia/hw3/%s/PART%d.OUT'%(dir,p),'rb').read();o=17;d={}
    for n,k in desc[p-1]:
        if o+k>len(b):break
        d[n]=b[o:o+k];o+=k
    return b[:17],d,len(b)-o
