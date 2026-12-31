"""Benchmark isolated synthetic accounts, no real customer writes."""
import sys,json,tempfile,contextlib,time,atexit,random
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts/start/local'),str(root)]
import psutil,model_link
before='before' in sys.argv
if before:sys.path.insert(0,str(root/'.home/voicebase17'))
import local_shop,local_graph,local_materials as m,local_portal as lp
from fastapi import FastAPI,Request
p=lp.p
p.app=FastAPI()
p.database=contextlib.nullcontext
p.current=lambda db,req:(uid,dict(sector=sector,shop='테스트',rules=[]))
import local_vectors,local_semantic
local_vectors.ROOT=root/'.models/policy-embed'
assert ('voicebase17' in local_shop.__file__)==before
proc=psutil.Process()
calls=[]
if before:
    assert all('voicebase17' in sys.modules[k].__file__ for k in ('local_semantic','local_dialogue','local_learning','local_vectors'))
if '--bridge' in sys.argv:
    import threading
    bridge_lock=threading.Lock()
    def forward(req):
        with bridge_lock:
            print('@'+json.dumps(req),flush=True)
            response=json.loads(sys.stdin.readline())
            if 'error' in response:raise RuntimeError('Model unavailable')
            return response['value']
    lp.link.ready=lambda:True
    lp.link.state='ready'
    lp.link.call=forward
elif '--live' in sys.argv:
    model_link.STATE=root/'.home/run17/worker.state'
    model_link.LOG=root/'.home/run17/worker.log'
    for attempt in range(3):
        lp.link.connect()
        if lp.link.ready(): break
        time.sleep(3)
    atexit.register(lp.link.close)
    assert lp.link.ready()
original=lp.link.complete
def complete(payload):
    calls.append(1)
    start=time.perf_counter()
    value=original(payload)
    calls[-1]=(time.perf_counter()-start)*1000
    return value
lp.link.complete=complete
req=Request(dict(type='http',headers=[(b'x-callharu',b'1')]))
import base64,subprocess,io,wave,audioop,local_voice
live='--live' in sys.argv
folder=root/'.home'/'run17'
folder.mkdir(exist_ok=True)
out=folder/(('before' if before else 'after')+('' if live else '-offline')+'.json')
data=json.loads((root/'tests/calls17.json').read_text('utf8'))
def now():
    return time.perf_counter_ns()/1e6
def setup(sector,uid):
    values=dict(shop='테스트',sector=sector,first='안녕하세요',last='감사합니다',voice='F1')
    (path/f'shop-{uid}.json').write_text(json.dumps(dict(values=values,rules=[],revision=1)),encoding='utf8')
    rev=1
    history=[]
    def call(action,**kw):
        return endpoint(req,dict(action=action,account=uid,revision=rev,**kw))
    all_answers=set()
    bank={}
    for i,t in enumerate(m.TYPES):
        f=call('sample',name=t)
        entries=call('preview',name=f['filename'],content=f['content'])['entries']
        if sector=='병원' and i==1:
            for j,e in enumerate(entries):
                e['price']=str(1000*(j+1))
        saved=call('publish',kind=t if i else '문서',entries=entries,title=m.config(sector)['titles'][i])
        rev=saved['revision']
        entries=saved['materials'][0]['entries']
        if i==0:history=[entries[k]['question'] for k in (1,2,4)]
        all_answers.update(e['answer'] for e in entries)
        for j,e in enumerate(entries[:6 if not i else 3]):
            bank[[0,9,6][i]+j]=e['answer']
    return call,bank,all_answers,history

def grade(x,r):
    ans=r['answer']
    expected=[bank[i] for i in x['ids']]
    right=[v for v in expected if v in ans]
    wrong=[v for v in all_answers if v in ans and not any(v in e for e in expected)]
    if wrong:status='오답'
    elif len(right)==len(expected) and bool(r.get('review'))==x['missing'] and not r.get('clarify'):status='정확'
    elif right:status='부분'
    elif r.get('review') or r.get('clarify'):status='미답변'
    else:status='오답'
    return dict(question=x['question'],history=x['history'],kind=x['kind'],sector=sector,grade=status,expected=expected,missing=x['missing'],answer=ans,source=r.get('source',''))

import local_learning,local_experience,local_clauses
def load_json(path):
    for _ in range(3600):
        if path.exists():
            try:return json.loads(path.read_text('utf8'))
            except ValueError:pass
        time.sleep(.5)
    raise TimeoutError(path)
def execute(x):
    i=x['index']
    stt=load_json(folder/(('ref-' if before else 'new-')+str(i)+'.json'))
    nc=len(calls)
    cpu=time.process_time()
    start=now()
    if before:
        heard=stt['text']
        uncertain=stt.get('reason','')
        kwargs=dict(warning=uncertain,uncertain=bool(uncertain),alternate=stt.get('alternate',''))
        effective=local_experience.transcript(heard,sector)
        effective=local_clauses.transcript(shop,effective,bool(uncertain))
    else:
        heard=stt['text'] or stt['alt']
        kwargs=dict(candidate=stt['alt'],streamed=True)
        effective=heard
    if heard and len(heard)<=160:
        r=call('ask',question=heard,spoken=True,**kwargs)
    else:
        r=dict(clarify=True,answer='다시 말씀해 주세요.',source='음성 재확인')
    resolved=now()
    first=local_voice.sentences(r['answer'])[0]
    v=call('voice',voice='F1',text=first)
    ready=now()
    player.stdin.write(v['audio']+'\n')
    player.stdin.flush()
    event=float(player.stdout.readline())
    end=now()
    mem=proc.memory_info()
    rec=grade(x,r)
    if r.get('topic')=='질문 확인' and rec['grade']=='오답':rec['grade']='미답변'
    return dict(**rec,index=i,quality=x['quality'],heard=r.get('recognized',effective),raw=stt['text'],alt=stt.get('alt',''),search=resolved-start,tts=ready-resolved,play=end-ready,cache=v['cached'],calls=len(calls)-nc,cpu=(time.process_time()-cpu)*1000,peak=mem.peak_wset/1048576,stt=stt['ms'],finish=stt.get('finish',stt['ms']),asr_cpu=stt['cpu'],asr_peak=stt['peak'],ms=stt['ms']+end-start,overlap=stt.get('finish',stt['ms'])+end-start)
with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)
    local_shop.install(p,path)
    endpoint=p.app.routes[-1].endpoint
    player=subprocess.Popen(['node',str(root/'tests/play13.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    assert player.stdout.readline().strip()=='ready'
    try:
        for i,(sector,items) in enumerate(data.items()):
            uid=910+i
            call,bank,all_answers,frequent=setup(sector,uid)
            shop=local_learning.get(path/f'shop-{uid}.json')
            for x in items:
                dest=folder/(('before-' if before else 'after-')+str(x['index'])+'.json')
                if dest.exists():continue
                for attempt in range(3):
                    try:
                        result=execute(x)
                        break
                    except Exception as e:
                        print(x['index'],type(e).__name__,str(e)[:80],flush=True)
                        if attempt==2:raise
                        time.sleep(2)
                dest.write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
                if (x['index']+1)%32==0:print(sector,x['index']+1,flush=True)
    finally:
        player.stdin.close()
        player.wait(timeout=15)
        if local_graph._graph:
            atexit.unregister(local_graph._graph.close)
            local_graph._graph.close()
