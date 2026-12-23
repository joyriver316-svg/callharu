"""Build held-out single and multi-intent questions for Windows speech synthesis."""
from pathlib import Path
import csv,json,random,re,wave,audioop,itertools,hashlib
import numpy as np
root=Path(__file__).resolve().parents[1]
run=root/'.home/fresh20'
old=root/'.home/run17'
def norm(q):return re.sub('[^가-힣0-9a-z]','',q.lower())
seen=set()
for v,key in [('12/questions','질문'),('13/questions','평가 문장'),('14/questions','평가 문장'),('14/extra','질문'),('15/questions','평가 문장'),('16/questions','평가 문장'),('17/questions','질문')]:
    with (root/'outputs'/('sector'+v+'.csv')).open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):seen.add(norm(r[key]))
for path in (root/'tests').glob('*.txt'):
    if path.name=='phrases20.txt':continue
    for line in path.read_text('utf8').splitlines():
        seen.update(norm(t) for t in line.split('|'))
inputs=json.loads((root/'tests/calls17.json').read_text('utf8'))
seen.update(norm(x['question']) for g in inputs.values() for x in g)
seen.update(norm(x["question"]) for file in (root/'tests').glob('calls*.json') if file.name!='fresh20.json' for g in json.loads(file.read_text('utf8')).values() for x in g)
seen.update(norm(x['question']) for g in json.loads((root/'tests/fresh18.json').read_text('utf8')).values() for x in g)
seen.update(norm(x['question']) for g in json.loads((root/'tests/fresh19.json').read_text('utf8')).values() for x in g)
rng=random.Random(2053)
inputs=(root/'tests/phrases20.txt').read_text('utf8').splitlines()
data={}
for k in range(8):
    sector=inputs[k*4]
    a,b,u=[x.split('|') for x in inputs[k*4+1:k*4+4]]
    assert len(a)==len(b)==9 and len(u)==4
    rows=data[sector]=[]
    def add(q,ids,missing=False):
        assert norm(q) not in seen,q
        seen.add(norm(q))
        rows.append(dict(question=q+'?',ids=ids,kind=('혼합' if ids else '미등록') if missing else str(len(ids))+'항목',missing=missing))
    for line in (a,b):
        for j,q in enumerate(line):add(q,[j])
    for q in u:add(q,[],True)
    def part(j):return rng.choice([a,b])[j]
    for n in [2,3]:
        combos=list(itertools.combinations(range(9),n))
        rng.shuffle(combos)
        for ids in combos[:24 if n==2 else 10]:
            ids=rng.sample(ids,n)
            add(rng.choice(['? 그리고 ','? 또 ','? 그 다음에 ']).join(map(part,ids)),ids)
    for j in range(8):
        phrases=[part(j),u[j%4]]
        rng.shuffle(phrases)
        add('? 그리고 '.join(phrases),[j],True)
    rng.shuffle(rows)
    for j,x in enumerate(rows):
        x.update(index=k*64+j,quality=j%4,voice=['Heami','F1','F2','M1'][(j//4+j+k)%4],rate=[0,1,2,0,-1,1,0,2][(j//4+k)%8] if x['kind']!='3항목' else 2)
assert sum(map(len,data.values()))==512
(root/'tests/fresh20.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf8')
