"""Isolate input degradation on the same 512 records. No LLM in either diagnostic."""
import json,sys,tempfile,collections
from pathlib import Path
from types import SimpleNamespace
from contextlib import nullcontext
from fastapi import FastAPI,Request
root=Path(__file__).resolve().parents[1]
version,condition=sys.argv[1:]
assert version in ('before','after') and condition in ('clean','voice')
sys.path[:0]=[str(root/'.home/fresh20'/('final' if version=='after' else 'before')),str(root)]
from scripts import local_shop, local_learning, local_materials as m
from scripts.local_learning import Shop
from scripts import local_vectors
local_vectors.ROOT=root/'.models/policy-embed'
run=root/'.home/fresh20'
data=json.loads((root/'tests/fresh20.json').read_text('utf8'))
p=SimpleNamespace(app=FastAPI(),database=nullcontext,current=lambda *_:(uid,{}),COOKIE='c',digest=str,
                  field=lambda data,key,*args,**kw:data[key])
local_shop.install_routes(p,lambda _:shop,None,None)
endpoint=p.app.routes[-1].endpoint
req=Request(dict(type='http',headers=[(b'x-answerly',b'1')]))
rows=[]
with tempfile.TemporaryDirectory() as tmp:
    for uid,(sector,items) in enumerate(data.items(),1):
        shop=Shop(Path(tmp)/f'{uid}.json','local')
        shop.save(dict(shop='테스트',sector=sector,first='안녕하세요',last='감사합니다',voice='F1'),[],1)
        bank={}
        all_answers=set()
        for i,t in enumerate(m.TYPES):
            f=m.sample(t,sector)
            entries=m.preview(dict(name=f['filename'],content=f['content']))['entries']
            if sector=='병원' and i==1:
                for j,e in enumerate(entries):e['price']=str(1000*(j+1))
            saved=m.update(shop,dict(action='publish',kind=t if i else '문서',entries=entries,title=m.config(sector)['titles'][i]))
            entries=saved['materials'][0]['entries']
            all_answers.update(e['answer'] for e in entries)
            for j,e in enumerate(entries[:6 if not i else 3]):bank[[0,9,6][i]+j]=e['answer']
        for x in items:
            a=json.loads((run/f"asr_{version}-{x['index']}.json").read_text('utf8'))
            if condition=='clean':a=dict(text=x['question'],alt=x['question'])
            r=endpoint(req,dict(account=uid,revision=shop.data['revision'],action='ask',spoken=True,streamed=True,question=a['text'] or a['alt'],candidate=a['alt']))
            ans=r['answer']
            expected=[bank[i] for i in x['ids']]
            right=[v for v in expected if v in ans]
            wrong=[v for v in all_answers if v in ans and not any(v in e for e in expected)]
            if wrong:status='오답'
            elif len(right)==len(expected) and bool(r.get('review'))==x['missing'] and not r.get('clarify'):status='정확'
            elif right:status='부분'
            elif r.get('review') or r.get('clarify'):status='미답변'
            else:status='오답'
            rows.append([status,x['question'],a['text'],a['alt'],ans,x['kind'],expected])
print(collections.Counter(x[0] for x in rows))
print(collections.Counter(x[0] for x in rows if x[5] in ('2항목','3항목','혼합')))
(run/('diag-'+version+'-'+condition+'.json')).write_text(json.dumps(rows,ensure_ascii=False),'utf8')
