"""Audit the local run, without reading any customer profile."""
from pathlib import Path
from hashlib import sha256
import csv, re, json
root=Path(__file__).resolve().parents[1]
out=root/'outputs/sector15'
scratch=root/'.home/run15'
def digest(f):return sha256(f.read_bytes()).hexdigest()
def norm(s):return re.sub('[^가-힣0-9a-z]','',s.lower())
used=set()
for v,key in [('12/questions','질문'),('13/questions','평가 문장'),('14/questions','평가 문장'),('14/extra','질문')]:
    with (root/'outputs'/('sector'+v+'.csv')).open(encoding='utf-8-sig') as f:
        used.update(norm(r[key]) for r in csv.DictReader(f))
questions=json.loads((root/'tests/calls15.json').read_text('utf8'))
expected={(s,x['question']) for s,items in questions.items() for x in items}
assert len(questions)==8 and all(len(items)==512 for items in questions.values())
new={norm(q) for s,q in expected}
assert len(new)==4096 and not new.intersection(used)
for mode in ('before','after'):
    run=json.loads((scratch/(mode+'.json')).read_text('utf8'))
    assert len(run['rows'])==8192
    for i in (0,1):
        assert {(r['sector'],r['question']) for r in run['rows'] if r['rep']==i}==expected
    assert len(run['audio'])==24 and all(r.get('ms') and r['ms']>0 for r in run['audio'])
    assert len(run['prep'])==8 and all(r['ready']==r['total'] for r in run['prep'])
    assert all((r['sector'],r['question']) in expected for r in run['audio'])
files=list((root/'tests').glob('*15.py'))+[root/'tests'/n for n in ('calls15.json','calls15.txt','play13.cjs')]
files+=sorted(scratch.glob('input-*.pcm'))
assert len(list(scratch.glob('input-*.pcm')))==24
for f in (root/'.home/base15').glob('local_*.py'):
    files+=[f,root/'scripts/start/local'/f.name]
files+=[root/'.home/base15/local_shop.js',root/'app/stores/local_shop.js']
with (out/'manifest.csv').open('w',newline='',encoding='utf-8-sig') as stream:
    writer=csv.writer(stream)
    writer.writerow(['로컬 상대 경로','SHA-256'])
    writer.writerows((str(f.relative_to(root)),digest(f)) for f in sorted(files))
print('Verified 4096 unique questions in both rounds and 24 paired audio inputs.')
