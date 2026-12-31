import struct,sys
H='/home/claude/ia/hw13/'
def read(d):
    b=open(H+d+'/DRV.OUT','rb').read(); o=0; r=[]
    while b[o]!=0xff or b[o+2:o+6]!=b'\0\0\0\0':
        t,_,n,v=struct.unpack_from('<BBHH',b,o); r.append((t,n,v)); o+=6
    o+=6; rest=b[o:]
    return r,rest
if __name__=='__main__':
    r,x=read(sys.argv[1]); print(len(r),'records, rest',len(x))
    print('request',x[:25].hex()); 
    print(struct.unpack_from('<HBI',x,25))
