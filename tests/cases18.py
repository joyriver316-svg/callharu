"""Build new utterances by editing existing test recordings, not reusing recognition outputs."""
from pathlib import Path
import csv,json,random,re,wave,audioop,itertools,hashlib
import numpy as np
root=Path(__file__).resolve().parents[1]
run=root/'.home/run18'
old=root/'.home/run17'
def norm(q):return re.sub('[^가-힣0-9a-z]','',q.lower())
seen=set()
for v,key in [('12/questions','질문'),('13/questions','평가 문장'),('14/questions','평가 문장'),('14/extra','질문'),('15/questions','평가 문장'),('16/questions','평가 문장'),('17/questions','질문')]:
    with (root/'outputs'/('sector'+v+'.csv')).open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):seen.add(norm(r[key]))
for path in (root/'tests').glob('*.txt'):
    for line in path.read_text('utf8').splitlines():
        seen.update(norm(t) for t in line.split('|'))
inputs=json.loads((root/'tests/calls17.json').read_text('utf8'))
seen.update(norm(x['question']) for g in inputs.values() for x in g)
rng=random.Random(18517)
data={}
def raw(i):
    with wave.open(str(old/f'q{i}.wav')) as w:
        assert w.getsampwidth()==2 and w.getnchannels()==1
        frames=audioop.ratecv(w.readframes(w.getnframes()),2,1,w.getframerate(),16000,None)[0]
    active=np.where(np.abs(np.frombuffer(frames,dtype='<i2').astype(float))>100)[0]
    return frames[max(0,active[0]-750)*2:(active[-1]+1250)*2]
for k,(sector,items) in enumerate(inputs.items()):
    selected=[x for x in items if x['kind'] in ('1항목','미등록')]
    audio={x['index']:raw(x['index']) for x in selected}
    rows=data[sector]=[]
    for label,n in [('재표현',12),('2항목',26),('3항목',12),('혼합',14)]:
        count=0
        pool=list(itertools.permutations(selected,3 if label=='3항목' else 2))
        rng.shuffle(pool)
        for pair in pool:
            ids=[i for x in pair for i in x['ids']]
            missing=len(ids)<len(pair)
            if label=='재표현':
                if len(ids)!=2 or ids[0]!=ids[1]:continue
                ids=ids[:1]
            elif label=='혼합':
                if len(ids)!=1:continue
            elif missing or len(set(ids))!=len(ids):continue
            q=' '.join(x['question'] for x in pair)
            if norm(q) in seen:continue
            parts=[x['index'] for x in pair]
            clip=bytes(3200)+bytes(5400).join(audio[i] for i in parts)+bytes(4800)
            if len(clip)>384000:continue
            rows.append(dict(question=q,kind=label,ids=ids,missing=missing,parts=parts))
            seen.add(norm(q))
            count+=1
            if count==n:break
        assert count==n
    rng.shuffle(rows)
    for j,x in enumerate(rows):
        i=64*k+j
        quality=j%4
        clip=bytes(3200)+bytes(5400).join(audio[t] for t in x['parts'])+bytes(4800)
        if quality:
            clip=audioop.ratecv(clip,2,1,16000,8000,None)[0]
            if quality>1:
                a=np.frombuffer(clip,dtype='<i2').astype(float)
                noise=np.random.default_rng(i+1800).normal(0,np.sqrt(np.mean(a*a))/10**((20 if quality==2 else 12)/20),len(a))
                clip=np.clip(a+noise,-32768,32767).astype('<i2').tobytes()
            clip=audioop.ratecv(audioop.ulaw2lin(audioop.lin2ulaw(clip,2),2),2,1,8000,16000,None)[0]
        x.update(index=i,quality=quality,sha256=hashlib.sha256(clip).hexdigest(),seconds=len(clip)/32000)
        (run/f'input-{i}.pcm').write_bytes(clip)
assert len({x['sha256'] for g in data.values() for x in g})==512
(root/'tests/calls18.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf8')
