from pathlib import Path
import csv,json,re,random,itertools
here=Path(__file__).resolve().parent
inputs=(here/'calls17.txt').read_text('utf8').splitlines()
def norm(q):return re.sub('[^가-힣0-9a-z]','',q.lower())
seen=set()
for v,key in [('12/questions','질문'),('13/questions','평가 문장'),('14/questions','평가 문장'),('14/extra','질문'),('15/questions','평가 문장'),('16/questions','평가 문장')]:
    with (here.parent/'outputs'/('sector'+v+'.csv')).open(encoding='utf-8-sig') as f:
        seen.update(norm(r[key]) for r in csv.DictReader(f))
rng=random.Random(1707)
data={}
for i in range(8):
    sector=inputs[i*4]
    a,b,u=[x.split('|') for x in inputs[i*4+1:i*4+4]]
    rows=data[sector]=[]
    def add(q,ids,missing=False):
        if norm(q) in seen:q='여보세요, '+q
        assert norm(q) not in seen,q
        seen.add(norm(q))
        rows.append(dict(question=q+'?',ids=ids,history=[],missing=missing,kind=('혼합' if ids else '미등록') if missing else str(len(ids))+'항목'))
    for line in (a,b):
        for j,q in enumerate(line):add(q,[j])
    for q in u:add(q,[],True)
    def part(j):return rng.choice([a,b])[j]
    for n in range(24):
        ids=rng.sample(range(9),2)
        add(part(ids[0])+rng.choice(['? 그리고 ','? 또 ','? 그다음에 '])+part(ids[1]),ids)
    for n in range(10):
        ids=rng.sample(range(9),3)
        add('? 그리고 '.join(part(j) for j in ids),ids)
    for j in range(8):add(part(j)+'? 그리고 '+u[j%4],[j],True)
    rng.shuffle(rows)
    for j,x in enumerate(rows):
        x.update(index=i*64+j,quality=j%4,rate=[0,1,2,0,-1,1,0,2][(j//4+i)%8] if x['kind']!='3항목' else 2)
assert sum(map(len,data.values()))==512
(here/'calls17.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
