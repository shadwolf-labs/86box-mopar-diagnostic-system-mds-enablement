"""Read the results.  items(dir, part) -> {name: bytes, or [(interval, value)...] for "watch"}"""
import json, struct, os
D = json.load(open('/home/claude/ia/hw7/GPIBTST2.json'))
def items(d, p):
    b = open('/home/claude/ia/hw7/%s/PART%d.OUT' % (d, p), 'rb').read(); o = 17; r = {'slot': b[8], 'pos': b[9:17]}
    for n, k in D[p-1]:
        if o >= len(b): break
        if k == 'watch':
            w = [(0, b[o])]; o += 1
            while o + 3 <= len(b):
                t, v = struct.unpack_from('<HB', b, o); o += 3
                if t == 0xffff: w.append(('end', v)); break
                w.append((t, v))
            r[n] = w; continue
        if n in r: n += '+%d' % o
        r[n] = b[o:o+k]; o += k
    r['left'] = len(b) - o
    return r
def kbd(x):
    f = struct.unpack('<BBHBBH', x[:8]); g = [(x[i], round((struct.unpack_from('<H', x, i+1)[0] | x[i+3] << 16)*0.01509)) for i in range(8, 24, 4) if x[i+3] != 0xff]
    return 'cmd byte %02x, ack %02x after %.2f ms, status %02x, self-test %02x after %.1f ms, then (byte, ms) %s' % (f[0], f[1], f[2]*.01509, f[3], f[4], f[5]*.01509, [('%02x' % a, b) for a, b in g])
