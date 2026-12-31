from pathlib import Path
import json,sys,tempfile,time,collections,subprocess,psutil,base64,atexit
from types import SimpleNamespace
from contextlib import nullcontext
from fastapi import FastAPI,Request
root=Path(__file__).resolve().parents[1]
run=root/'.home/fresh18'
data=json.loads((root/'tests/fresh18.json').read_text('utf8'))
proc=psutil.Process()
now=lambda: time.perf_counter_ns()/1e6
def write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False),'utf8')
    tmp.replace(path)
sys.path.insert(0,str(root))
from scripts.start.local import local_stream as ls
assert (run/'before/scripts/local_stream.py').read_text('utf8')==(run/'after/scripts/local_stream.py').read_text('utf8')
for sector,items in data.items():
    for x in items:
        i=x['index']
        dest=run/f'asr-{i}.json'
        if dest.exists():continue
        raw=(run/f'input-{i}.pcm').read_bytes()
        assert 6400<=len(raw)<=384000
        start=now()
        cpu=time.process_time()
        session=ls.Session(sector)
        for off in range(0,len(raw),8192):session.feed(raw[off:off+8192])
        final=now()
        text=session.feed(b'',True)
        alt=ls.second(raw)
        end=now()
        write(dest,dict(text=text,alt=alt,ms=end-start,finish=end-final,cpu=time.process_time()-cpu,peak=proc.memory_info().peak_wset/1048576))
        if i%16==15:print(sector,i+1,flush=True)
