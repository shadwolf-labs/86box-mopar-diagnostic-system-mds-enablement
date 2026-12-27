import rd,collections
b=rd.items(2,'sim')[1];a=rd.items(2)[1]
print([(k,a[k].hex(),b[k].hex()) for k in a if len(a[k])<3 and a[k]!=b[k]])
for n in ('rect','rect2','line_a','line_b','line_c','line_d','poly','line_h','dots','rect_xor','copy','area_clear'):
    A=b''.join(a['ibm.%s.y%d'%(n,y)] for y in range(64));B=b''.join(b['ibm.%s.y%d'%(n,y)] for y in range(64)); print(n,sum(x!=y for x,y in zip(A,B)),end=' ')
a=rd.items(3)[1];b=rd.items(3,'sim')[1]; t=[k[:-4] for k in a if k.endswith('.run')]
ok=[k for k in t if all(a[k+x]==b[k+x] for x in('.regs','.vram') if k+x in a)]; print('\npixel',len(ok),'of',len(t))
