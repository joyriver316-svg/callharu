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
v=sys.argv[1]
sys.path[:0]=[str(run/v),str(root)]
from scripts import local_stream as ls
assert (run/v) in Path(ls.__file__).parents
ls.ROOT=root/'.models'
def terms(sector):
    if v=='before':return ()
    from scripts import local_materials as m
    from scripts.local_learning import Shop
    with tempfile.TemporaryDirectory() as tmp:
        shop=Shop(Path(tmp)/'shop.json','local')
        shop.save(dict(shop='테스트',sector=sector,first='안녕하세요',last='감사합니다',voice='F1'),[],1)
        for i,t in enumerate(m.TYPES):
            f=m.sample(t,sector)
            entries=m.preview(dict(name=f['filename'],content=f['content']))['entries']
            if sector=='병원' and i==1:
                for j,e in enumerate(entries):e['price']=str(1000*(j+1))
            m.update(shop,dict(action='publish',kind=t if i else '문서',entries=entries,title=m.config(sector)['titles'][i]))
        return shop.library.vocabulary
for sector,items in data.items():
    words=terms(sector)
    for x in items:
        i=x['index']
        dest=run/f'asr_{v}-{i}.json'
        if dest.exists():continue
        path=run/f'input-{i}.pcm'
        while not path.exists():time.sleep(.3)
        raw=path.read_bytes()
        assert 6400<=len(raw)<=384000
        start=now()
        cpu=time.process_time()
        session=ls.Session(sector,words) if words else ls.Session(sector)
        for off in range(0,len(raw),8192):session.feed(raw[off:off+8192])
        final=now()
        text=session.feed(b'',True)
        alt=ls.second(raw)
        if v=="after":alt=ls.pause_boundaries(alt,raw)
        end=now()
        write(dest,dict(text=text,alt=alt,ms=end-start,finish=end-final,cpu=time.process_time()-cpu,peak=proc.memory_info().peak_wset/1048576))
        if i%16==15:print(sector,i+1,flush=True)
