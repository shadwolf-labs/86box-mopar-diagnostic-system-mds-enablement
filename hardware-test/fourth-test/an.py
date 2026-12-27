import rd,struct
sw=lambda d:bytes(d[i^1] for i in range(len(d)))
L=lambda d:struct.unpack('>%dI'%(len(d)//4),sw(d))
a=rd.items(3)[1]
D=[(x*4+(y&3))&255 for y in range(12) for x in range(64)]
def tab(name,cols=(0x5a,0xc3,0x10)):
    v=sw(a[name+'.vram']); return {(cols[i//256],D[i]):v[i] for i in range(768)}
