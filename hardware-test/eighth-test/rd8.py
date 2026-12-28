import struct,json,collections
desc=json.load(open('/home/claude/ia/hw8/v1/IATEST6.json'))
def items(p,dir='real'):
    b=open('/home/claude/ia/hw8/v1/%s/PART%d.OUT'%(dir,p),'rb').read();o=17;d={}
    for n,k in desc[p-1]:
        if k=='rle':
            r=[]
            while o+4<=len(b):
                v,c=struct.unpack_from('<HH',b,o);o+=4
                if not c:break
                r.append((v,c))
            d[n]=r;continue
        if o+k>len(b):break
        d[n]=b[o:o+k];o+=k
    return b[:17],d,len(b)-o
