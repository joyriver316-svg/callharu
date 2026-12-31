"""Benchmark isolated synthetic accounts, no real customer writes."""
import sys,json,tempfile,contextlib,time,atexit,random
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts/start/local'),str(root)]
import psutil,model_link
before='before' in sys.argv
if before:sys.path.insert(0,str(root/'.home/base17'))
import local_shop,local_graph,local_materials as m,local_portal as lp
from fastapi import FastAPI,Request
p=lp.p
p.app=FastAPI()
p.database=contextlib.nullcontext
p.current=lambda db,req:(uid,dict(sector=sector,shop='테스트',rules=[]))
import local_vectors,local_semantic
local_vectors.ROOT=root/'.models/policy-embed'
assert ('base17' in local_shop.__file__)==before
extra={s:q for s,*q in (line.split('|') for line in Path(__file__).with_name('sector_extra.txt').read_text('utf8').splitlines())}
blind={s:q for s,*q in (line.split('|') for line in Path(__file__).with_name('sector_holdout.txt').read_text('utf8').splitlines())}
proc=psutil.Process()
calls=[]
if before:
    assert all('base17' in sys.modules[k].__file__ for k in ('local_semantic','local_dialogue','local_learning','local_vectors'))
if '--live' in sys.argv:
    for attempt in range(3):
        lp.link.connect()
        if lp.link.ready(): break
        time.sleep(3)
    atexit.register(lp.link.close)
    assert lp.link.ready()
original=lp.link.complete
def complete(payload):
    calls.append(1)
    value=original(payload)
    return value
lp.link.complete=complete
req=Request(dict(type='http',headers=[(b'x-callharu',b'1')]))
out=root/'.home'/('pre17.json' if before else 'post17.json')
if '--live' not in sys.argv:
    out=out.with_name('offline-'+out.name)
lines=Path(__file__).with_name('sector_calls.txt').read_text('utf8').splitlines()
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
        all_answers=set()
        bank=[]
        more=[]
        for i,t in enumerate(m.TYPES):
            f=call('sample',name=t)
            entries=call('preview',name=f['filename'],content=f['content'])['entries']
            if sector=='병원' and i==1:
                for j,e in enumerate(entries):
                    e['price']=str(1000*(j+1))
            saved=call('publish',kind=t if i else '문서',entries=entries,title=m.config(sector)['titles'][i])
            rev=saved['revision']
            all_answers.update(e['answer'] for e in saved['materials'][0]['entries'])
            more+=saved['materials'][0]['entries'][4:6] if not i else [saved['materials'][0]['entries'][2]]
            bank+=saved['materials'][0]['entries'][:4 if i==0 else 2]
        bank+=more
        q=[e['question'] for e in bank]
        a=[e['answer'] for e in bank]
        cases=[('원문',q[i],[i]) for i in range(8)]
        cases += [('유사',s,[i]) for s,i in zip(similar.split('|'),[0,0,1,2,4,5,6,7],strict=True)]
        pairs=[(0,1),(4,5),(2,0)]
        cases += [('복합 원문',q[i]+' '+q[j],[i,j]) for i,j in pairs]
        cases += [('복합 구어',s,list(pair)) for s,pair in zip(combined.split('|'),pairs,strict=True)]
        cases += [('미등록',s,[]) for s in missing.split('|')]
        cases += [('혼합',q[i]+' '+s,[i]) for i,s in zip([0,1],missing.split('|'))]
        tags=[[8],[9],[11],[10],[10,5 if sector in ('음식점','학원','숙박업') else 4],
              {'음식점':[9,1],'미용실':[8,2],'학원':[8,0],'여행사':[8,0],'숙박업':[9,3],'주차장':[0,8],'CS 콜센터':[8,1],'병원':[0,8]}[sector],
              {'음식점':[0,8],'미용실':[1,9],'학원':[9,1],'여행사':[9,1],'숙박업':[0,8],'주차장':[1,9],'CS 콜센터':[0,9],'병원':[9,3]}[sector],[]]
        for i,(s,ids) in enumerate(zip(extra[sector],tags,strict=True)):
            cases.append(('신규 단일' if i<4 else '신규 복합' if ids else '신규 미등록',s,ids))
        for test in blind[sector]:
            key,text=test.split(' ',1)
            cases.append(('검증 미등록' if key=='X' else '검증 복합' if ',' in key else '검증 단일', text, [] if key=='X' else list(map(int,key.split(',')))))
        random.Random(16).shuffle(cases)
        for rep in range(2):
            for kind,question,ids in cases:
                nc=len(calls)
                cpu=time.process_time()
                start=time.perf_counter_ns()
                r=call('ask',question=question,spoken=True)
                ms=(time.perf_counter_ns()-start)/1e6
                cpu=(time.process_time()-cpu)*1000
                mem=proc.memory_info()
                exp=[a[i] for i in ids]
                ans=r['answer']
                matches=[x for x in exp if x in ans]
                other=[x for x in all_answers if x not in exp and x in ans and not any(x in y for y in exp)]
                review=r.get('review',False)
                if other: grade='오답'
                elif len(matches)==len(exp) and review==(kind in ('미등록','혼합','신규 미등록','검증 미등록')):grade='정확'
                elif matches:grade='부분'
                elif review or r.get('clarify'):grade='미답변'
                else:grade='오답'
                if kind=='혼합' and '원산지' in question and '위치 관련' in ans and grade=='정확':
                    grade='부분'
                records.append(dict(calls=len(calls)-nc,cpu=cpu,rss=mem.rss/1048576,peak=mem.peak_wset/1048576,sector=sector,kind=kind,rep=rep,question=question,expected=exp,answer=ans,grade=grade,review=review,ms=ms,source=r.get('source','')))
        out.write_text(json.dumps(records,ensure_ascii=False),encoding='utf8')
        print(sector,len(records),flush=True)
    if local_graph._graph:
        atexit.unregister(local_graph._graph.close)
        local_graph._graph.close()

if not before:
    # Offline runs may defer the questions requiring an SSH classifier.
    assert len(records)==608
    for row in records:
        if row['grade']=='오답' or (row['kind'] in ('원문','복합 원문','복합 구어','신규 복합','검증 복합') and row['grade']!='정확'):
            raise AssertionError((row['sector'],row['question'],row['answer']))
    for sector in extra:
        results=[r for r in records if r['sector']==sector and not r['rep']]
        assert len(results)==38 and sum(r['grade']=='정확' for r in results)>=36, sector
