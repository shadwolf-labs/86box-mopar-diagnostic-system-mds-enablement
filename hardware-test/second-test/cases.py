import sim2, json, io, contextlib
desc=json.load(open('IATEST2.json'))
def go(title, **k):
    b=io.StringIO()
    with contextlib.redirect_stdout(b): f,st=sim2.main(limit=120, **k)
    print('==',title); print('\n'.join(x[:300] for x in b.getvalue().splitlines()[-4:])); return f,st
def items(f,p):
    o=17;d={}
    for n,k in desc[p-1]: d[n]=f['PART%d.OUT'%p][o:o+k]; o+=k
    return d
rom=bytes((i*7+(i>>8)) & 255 for i in range(32768))
f,_=go('normal', rom=rom); ref=f
print('ROM copied intact:', f['PART1.OUT'][17+14:17+14+32768]==rom)
d=items(f,2); print({n:d[n].hex() for n in d if n.endswith(('.answer','.romid'))}, 'probe bytes', d['probe.bytes.readw'][:8].hex(), 'words', d['probe.words.readw'][:8].hex())
f,_=go('card accepts single bytes too', words=False, rom=rom); d=items(f,2); print({n:d[n].hex() for n in d if n.endswith('.answer')})
f,_=go('dead card', dead=True, rom=rom)
f,st=go('10 scattered diskette errors', rom=rom, errs={3,9,14,15,16,40,41,60,70,75}); print('results identical to a clean run:', all(f.get(n)==ref[n] for n in ref))
f,st=go('7 errors in a row', rom=rom, errs=set(range(8,15))); print('identical:', all(f.get(n)==ref[n] for n in ref))
f,_=go('less PC memory', rom=rom, free=0x7080); print('IBM part skipped safely:', items(f,3).get('ibm.skipped') if len(f['PART3.OUT'])>1000 else len(f['PART3.OUT']))
