"""Benchmark isolated synthetic accounts, no real customer writes."""
import sys,json,tempfile,contextlib,time,atexit,random
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts/start/local'),str(root)]
import psutil,model_link
before='before' in sys.argv
if before:sys.path.insert(0,str(root/'.home/base16'))
import local_shop,local_graph,local_materials as m,local_portal as lp
from fastapi import FastAPI,Request
p=lp.p
p.app=FastAPI()
p.database=contextlib.nullcontext
p.current=lambda db,req:(uid,dict(sector=sector,shop='테스트',rules=[]))
import local_vectors,local_semantic
local_vectors.ROOT=root/'.models/policy-embed'
assert ('base16' in local_shop.__file__)==before
proc=psutil.Process()
calls=[]
if before:
    assert all('base16' in sys.modules[k].__file__ for k in ('local_semantic','local_dialogue','local_learning','local_vectors'))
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
    model_link.STATE=root/'.home/run16/worker.state'
    model_link.LOG=root/'.home/run16/worker.log'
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
folder=root/'.home'/'run16'
folder.mkdir(exist_ok=True)
out=folder/(('before' if before else 'after')+('' if live else '-offline')+'.json')
data=json.loads((root/'tests/calls16.json').read_text('utf8'))
if '--prior' in sys.argv:
    assert not live
    data=json.loads((root/'tests/calls15.json').read_text('utf8'))
    out=folder/('before-prior.json' if before else 'after-prior.json')
records=[]
audio=[]
prep=[]
resume='--resume-audio' in sys.argv
if resume:
    saved=json.loads(out.read_text('utf8'))
    records,audio,prep=(saved[k] for k in ('rows','audio','prep'))
    assert len(records)==8192 and len(audio)==4*len(prep)

def flush():
    out.write_text(json.dumps(dict(rows=records,audio=audio,prep=prep),ensure_ascii=False),encoding='utf8')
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

def waveform(i,j,question):
    name=folder/f'input-{i}-{j}.pcm'
    if not name.exists():
        raw=base64.b64decode(lp.link.audio(question,{0:'F2',1:'M1',2:'F1',24:'M1'}[j],1.03))
        with wave.open(io.BytesIO(raw)) as w:
            assert w.getnchannels()==1 and w.getsampwidth()==2
            pcm=audioop.ratecv(w.readframes(w.getnframes()),2,1,w.getframerate(),16000,None)[0]
        if j in (1,2,24):
            pcm=audioop.ratecv(pcm,2,1,16000,8000,None)[0]
            if j in (2,24):
                import numpy as np
                a=np.frombuffer(pcm,dtype='<i2').astype(float)
                noise=np.random.default_rng(i*30+j).normal(0,np.sqrt(np.mean(a*a))/10**((16 if j==2 else 22)/20),len(a))
                pcm=np.clip(a+noise,-32768,32767).astype('<i2').tobytes()
            pcm=audioop.ratecv(audioop.ulaw2lin(audioop.lin2ulaw(pcm,2),2),2,1,8000,16000,None)[0]
        assert len(pcm)<=384000
        name.write_bytes(pcm)
    return base64.b64encode(name.read_bytes()).decode()

def voice_case(x,pcm):
    start=now()
    stt=lp.recognize(dict(sector=sector,pcm=pcm,verify=True,dictating=True))
    recognized=now()
    nc=len(calls)
    r=call('ask',question=stt['text'],spoken=True,uncertain=bool(stt.get('reason')),alternate=stt.get('alternate',''),warning=stt.get('reason',''))
    resolved=now()
    v=call('voice',voice='F1',text=local_voice.sentences(r['answer'])[0])
    ready=now()
    player.stdin.write(v['audio']+'\n')
    player.stdin.flush()
    event=float(player.stdout.readline())
    played=now()
    return dict(**grade(x,r),raw=stt.get('raw',stt['text']),heard=r.get('recognized',stt['text']),warning=stt.get('reason'),stt=recognized-start,search=resolved-recognized,tts=ready-resolved,play=played-ready,ms=played-start,cache=v['cached'],calls=len(calls)-nc)

with tempfile.TemporaryDirectory() as temp:
    path=Path(temp)
    local_shop.install(p,path)
    endpoint=p.app.routes[-1].endpoint
    try:
        for i,(sector,items) in enumerate(data.items()):
            if resume:break
            uid=810+i
            call,bank,all_answers,frequent=setup(sector,uid)
            cases=items.copy()
            random.Random(813).shuffle(cases)
            for rep in range(2):
                for x in cases:
                    context=''
                    for turn in x['history']:
                        context=call('ask',question=turn,context=context,spoken=True).get('context','')
                    nc=len(calls)
                    cpu=time.process_time()
                    start=now()
                    r=call('ask',question=x['question'],spoken=True,context=context)
                    ms=now()-start
                    cpu=(time.process_time()-cpu)*1000
                    mem=proc.memory_info()
                    records.append(dict(**grade(x,r),rep=rep,ms=ms,cpu=cpu,rss=mem.rss/1048576,peak=mem.peak_wset/1048576,calls=len(calls)-nc,model_ms=sum(calls[nc:])))
            flush()
            print('text',sector,len(records),len(calls),flush=True)
        if live and '--no-voice' not in sys.argv:
            player=subprocess.Popen(['node',str(root/'tests/play13.cjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            assert player.stdout.readline().strip()=='ready'
            for i,(sector,items) in enumerate(data.items()):
                if i<len(prep):continue
                uid=910+i
                call,bank,all_answers,frequent=setup(sector,uid)
                samples=[(items[j],waveform(i,j,items[j]['question'])) for j in (0,1,2,24)]
                prep.append(dict(sector=sector,ms=0,bytes=0,total=0,ready=0))
                for x,pcm in samples:
                    for retry in range(2):
                        try:
                            audio.append(voice_case(x,pcm))
                            break
                        except Exception as e:
                            print('audio error',sector,str(e)[:100],flush=True)
                            if retry:audio.append(dict(sector=sector,question=x['question'],grade='실패',ms=None))
                flush()
                print('audio',sector,len(audio),flush=True)
            player.stdin.close()
            player.wait(timeout=15)
    finally:
        if local_graph._graph:
            atexit.unregister(local_graph._graph.close)
            local_graph._graph.close()
