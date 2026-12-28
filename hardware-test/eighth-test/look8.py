"""Print the results of test 8 in readable form.  usage: look8.py [real|sim]"""
import rd8, struct, sys
D = sys.argv[1] if len(sys.argv) > 1 else 'sim'
W = lambda d: [struct.unpack_from('<H', d, o)[0] << 16 | struct.unpack_from('<H', d, o+2)[0] for o in range(0, len(d)-3, 4)]
def colors():
    a = rd8.items(2, D)[1]
    for k in a:
        if len(a[k]) != 24 or k.endswith('.before'): continue
        n, count, t, f, fl, passes = W(a[k]); b = W(a[k+'.before'])
        print('%-20s changes %3d (before %d)  true %04x false %04x flags %06x  passes %d %d %s' % (k, count, b[1], t, f, fl, b[5], passes, a.get(k+'.in', b'').hex()))
def pictures():
    a = rd8.items(3, D)[1]; print({k[4:]: a[k].hex() for k in a if k.startswith('sig')}); print({k[6:]: ' '.join('%02x' % x for x in sorted(set(a[k][:16])))+'/%d' % a[k][16] for k in a if k.startswith('color')})
def program():
    a = rd8.items(4, D)[1]; print({k: a[k].hex() for k in a if k.endswith('.run') and a[k] != b'\0'})
    print({k[5:]: struct.unpack('<H', a[k])[0] for k in a if k.startswith('time') and len(a[k]) == 2 and 'ds26' not in k})
    print([k for k in a if k.startswith('op') and k.endswith('.out') and b'\xee\xee' in a[k]][:9]); print(a['op29.0.out'][:64].hex(), a['op29.0.flags.out'].hex())
if __name__ == '__main__':
    p1 = rd8.items(1, D)[1]; print({k: p1[k].hex() for k in p1 if len(p1[k]) < 3 or 'start' in k}); print({k: p1[k].hex() for k in p1 if k[-4:] in ('0d.w', '0d.b')})
    colors(); pictures(); program()
