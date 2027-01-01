import rd16,struct,collections
r,_=rd16.read('real')
sw=lambda d:bytes(d[i^1] for i in range(len(d)))
def u(b): return struct.unpack('>%dI'%(len(b)//4),sw(b))
O=(0x21,0x25,0x29,0x2d,0x31,0x35); M=0xffffffff
A=(0x00012345,0x00001234,0x89abcdef); B=(0x07654321,0x01020304,0xa5a5c3c3)
ROWS=[A+B,A+(3,1,5),B+A,(1,1,1)+(0x10000,)*3,(0x10000,0x10,0x3039)+(3,2,9),(0xfffffff9,5,0x12345678)+(0xffff1235,M,0x80000001),(0x5a5a1234,0x3333cccc,0x0f0f5555)+(0x12121212,0x00778899,1),(0x7fffffff,0x3fffffff,M)+(0x55555555,0x2aaaaaaa,0xaaaaaaaa)]
def udiv(hi,lo,d):
    m=(1<<33)-1; S=1<<32; rem=(hi-d)&m
    for i in range(32):
        neg=rem&S; rem=((rem<<1)|(lo>>31))&m; rem=(rem+d if neg else rem-d)&m; lo=((lo<<1)&M)|(0 if rem&S else 1)
    if rem&S: rem+=d
    return rem&M,lo
def sdiv(hi,lo,d):
    neg=hi>>31; un=neg^(d>>31); v=hi<<32|lo
    if neg: v=-v&(1<<64)-1
    if d>>31: d=-d&M
    lo=v&M; rem=((v>>32)-d)&M
    for i in range(32):
        b=rem>>31; rem=((rem<<1)|(lo>>31))&M; rem=(rem+d if b else rem-d)&M; lo=((lo<<1)&M)|(1-(rem>>31))
    if rem>>31:
        if (rem+d)>>32: rem=(rem+d)&M
    elif rem>=d: rem-=d
    return (-rem&M if neg else rem),(-lo&M if un else lo)
sx=lambda v:v-(1<<32) if v>>31 else v
def alone(op,d,hi,lo):
    if op==0x21: return sdiv(M if hi>>31 else 0,hi,d)
    if op==0x25: return udiv(0,hi,d)
    if op==0x29: return sdiv(hi,lo,d)
    if op==0x2d: return udiv(hi,lo,d)
    p=(sx(d)*sx(hi) if op==0x31 else d*hi)&(1<<64)-1
    return p>>32,p&M
def table(a,b,k): 
    x=u(r['two.%02x.%02x.%d.out'%(a,b,k)]); return {(row,n):x[(row*20+n)*2:(row*20+n)*2+2] for row in range(8) for n in range(20)}
