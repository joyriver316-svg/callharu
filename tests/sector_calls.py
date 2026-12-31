"""Run against isolated stores. Use --guard to simulate a price intent check in this test process only."""
import sys,json,tempfile,contextlib,time,atexit,random
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts/start/local'),str(root)]
import local_shop,local_graph,local_materials as m,local_portal as lp
from fastapi import FastAPI,Request
p=lp.p
p.app=FastAPI()
p.database=contextlib.nullcontext
p.current=lambda db,req:(uid,dict(sector=sector,shop='테스트',rules=[]))
import re,local_vectors
guard='--guard' in sys.argv
if guard:
    original=local_vectors.Index.lookup
    def lookup(index,question):
        hit=original(index,question)
        if (hit and re.search(r'[0-9,]+원입니다',hit['answer'])
                and not re.search('얼마|가격|비용|요금|금액|수강료|시술비|몇 원',question)):
            return None
        return hit
    local_vectors.Index.lookup=lookup
req=Request(dict(type='http',headers=[(b'x-callharu',b'1')]))
out=root/'.home'/('guard16.json' if guard else 'sector16.json')
lines=Path(__file__).with_suffix('.txt').read_text('utf8').splitlines()
records=[]
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)
    local_shop.install(p,path)
    endpoint=p.app.routes[-1].endpoint
    for offset in range(0,len(lines),4):
        uid=780+offset
        sector,similar,combined,missing=lines[offset:offset+4]
        values=dict(shop='테스트',sector=sector,first='안녕하세요',last='감사합니다')
        (path/f'shop-{uid}.json').write_text(json.dumps(dict(values=values,rules=[],revision=1)),encoding='utf8')
        rev=1
        def call(action,**kw):
            return endpoint(req,dict(action=action,account=uid,revision=rev,**kw))
        bank=[]
        for i,t in enumerate(m.TYPES):
            f=call('sample',name=t)
            entries=call('preview',name=f['filename'],content=f['content'])['entries']
            if sector=='병원' and i==1:
                for j,e in enumerate(entries):
                    e['price']=str(1000*(j+1))
            saved=call('publish',kind=t if i else '문서',entries=entries,title=m.config(sector)['titles'][i])
            rev=saved['revision']
            bank+=saved['materials'][0]['entries'][:4 if i==0 else 2]
        q=[e['question'] for e in bank]
        a=[e['answer'] for e in bank]
        cases=[('원문',q[i],[i]) for i in range(8)]
        cases += [('유사',s,[i]) for s,i in zip(similar.split('|'),[0,0,1,2,4,5,6,7],strict=True)]
        pairs=[(0,1),(4,5),(2,0)]
        cases += [('복합 원문',q[i]+' '+q[j],[i,j]) for i,j in pairs]
        cases += [('복합 구어',s,list(pair)) for s,pair in zip(combined.split('|'),pairs,strict=True)]
        cases += [('미등록',s,[]) for s in missing.split('|')]
        cases += [('혼합',q[i]+' '+s,[i]) for i,s in zip([0,1],missing.split('|'))]
        random.Random(16).shuffle(cases)
        for rep in range(2):
            for kind,question,ids in cases:
                start=time.perf_counter_ns()
                r=call('ask',question=question,spoken=True)
                ms=(time.perf_counter_ns()-start)/1e6
                exp=[a[i] for i in ids]
                ans=r['answer']
                matches=[x for x in exp if x in ans]
                other=[x for x in a if x not in exp and x in ans]
                review=r.get('review',False)
                if other: grade='오답'
                elif len(matches)==len(exp) and review==(kind in ('미등록','혼합')):grade='정확'
                elif matches:grade='부분'
                elif review or r.get('clarify'):grade='미답변'
                else:grade='오답'
                if kind=='혼합' and '원산지' in question and '위치 관련' in ans and grade=='정확':
                    grade='부분'
                records.append(dict(sector=sector,kind=kind,rep=rep,question=question,expected=exp,answer=ans,grade=grade,review=review,ms=ms,source=r.get('source','')))
        out.write_text(json.dumps(records,ensure_ascii=False),encoding='utf8')
        print(sector,len(records),flush=True)
    if local_graph._graph:
        atexit.unregister(local_graph._graph.close)
        local_graph._graph.close()
