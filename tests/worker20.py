from pathlib import Path
import json,sys,tempfile,time,collections,subprocess,psutil,base64,atexit
from types import SimpleNamespace
from contextlib import nullcontext
from fastapi import FastAPI,Request
root=Path(__file__).resolve().parents[1]
run=root/'.home/fresh20'
data=json.loads((root/'tests/fresh20.json').read_text('utf8'))
proc=psutil.Process()
now=lambda: time.perf_counter_ns()/1e6
def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False),'utf8')
    tmp.replace(path)
version=sys.argv[1]
sys.path[:0]=[str(run/version),str(root)]
from scripts import local_shop,local_learning,local_materials as m,local_voice,local_vectors,local_semantic
from scripts.local_learning import Shop
assert (run/version) in Path(local_shop.__file__).parents
local_vectors.ROOT=root/'.models/policy-embed'
def exchange(packet):
    print(json.dumps(packet),flush=True)
    return json.loads(sys.stdin.readline())
class Link:
    def ready(self):return True
    def complete(self,payload):return exchange(dict(op='complete',payload=payload))
def synth(text,voice,speed):return exchange(dict(op='audio',text=text,voice=voice,speed=speed))
router=local_semantic.Router(Link())
p=SimpleNamespace(app=FastAPI(),database=nullcontext,current=lambda *_:(uid,{'speed':1.0}),COOKIE='c',digest=str,
                  field=lambda data,key,*args,**kw:data[key])
local_shop.install_routes(p,lambda _:shop,router,synth)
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
            i=x['index']
            out=run/f'{version}-{i}.json'
            assert input()=='start'
            if out.exists():
                print('done',flush=True)
                continue
            a=json.loads((run/f'asr_{version}-{i}.json').read_text('utf8'))
            def call(action,**args):return endpoint(req,dict(account=uid,revision=shop.data['revision'],action=action,**args))
            calls,errors=router.calls,router.errors
            cpu=time.process_time()
            start=now()
            if a['alt'] and max(len(a['text']),len(a['alt']))<=160:
                r=call('ask',spoken=True,streamed=True,question=a['text'] or a['alt'],candidate=a['alt'])
            else:
                r=dict(answer='다시 말씀해 주세요.',clarify=True)
            resolved=now()
            clip=call('voice',voice='F1',text=local_voice.sentences(r['answer'])[0])
            ready=now()
            event=exchange(dict(op='play',audio=clip['audio']))
            elapsed=now()-start
            used=time.process_time()-cpu
            ans=r['answer']
            expected=[bank[i] for i in x['ids']]
            right=[v for v in expected if v in ans]
            wrong=[v for v in all_answers if v in ans and not any(v in e for e in expected)]
            if wrong:status='오답'
            elif len(right)==len(expected) and bool(r.get('review'))==x['missing'] and not r.get('clarify'):status='정확'
            elif right:status='부분'
            elif r.get('review') or r.get('clarify'):status='미답변'
            else:status='오답'
            write(out,dict(grade=status,expected=expected,answer=ans,heard=r.get('recognized',a['alt']),llm=router.calls-calls,errors=router.errors-errors,search=resolved-start,tts=ready-resolved,play=event,cache=clip['cached'],elapsed=elapsed,peak=proc.memory_info().peak_wset/1048576,cpu=used,clarify=bool(r.get('clarify'))))
            print('done',flush=True)
