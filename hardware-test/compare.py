#!/usr/bin/env python3
"""Compare IATEST.OUT from a real card with SIM.OUT from the emulated card."""
import json, sys, collections
def load(path):
    b = open(path, 'rb').read(); assert b[:7] == b'IATEST1', 'not a result file'
    o, r = 17, collections.OrderedDict()
    for name, n in json.load(open('IATEST.json')):
        r[name] = b[o:o+n]; o += n
    return b[8], b[9:17], r, len(b)-o
if __name__ == '__main__':
    a, b = load(sys.argv[1]), load(sys.argv[2])
    print('slot %d POS %s | slot %d POS %s | left over %d %d' % (a[0], a[1].hex(), b[0], b[1].hex(), a[3], b[3]))
    t = collections.defaultdict(lambda: [0, 0, []])
    for k in a[2]:
        g = '.'.join(k.split('.')[:2]); t[g][0] += 1
        if a[2][k] != b[2][k]: t[g][1] += 1; t[g][2].append(k)
    bad = {g: v for g, v in t.items() if v[1]}
    print('%d of %d measurements agree, %d of %d groups fully' % (sum(v[0]-v[1] for v in t.values()), sum(v[0] for v in t.values()), len(t)-len(bad), len(t)))
    for g, v in bad.items(): print('  %-14s %d of %d differ: %s' % (g, v[1], v[0], ' '.join(v[2][:4])))
