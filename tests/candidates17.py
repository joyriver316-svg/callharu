from listen17 import *
import local_stream as ls
proc=psutil.Process()
for sector,rows in data.items():
    for x in rows:
        i=x['index']
        dest=folder/f'new-{i}.json'
        if dest.exists():continue
        raw=pcm(x)
        start=time.perf_counter()
        cpu=time.process_time()
        session=ls.Session(sector)
        partial=''
        for off in range(0,len(raw),8192):
            part=session.feed(raw[off:off+8192])
            if part and not partial:partial=part
        final=time.perf_counter()
        text=session.feed(b'',True)
        other=time.perf_counter()
        alt=ls.second(raw)
        now=time.perf_counter()
        result=dict(text=text,alt=alt,partial=partial,ms=1000*(now-start),finish=1000*(now-final),zip=1000*(other-start),sense=1000*(now-other),cpu=(time.process_time()-cpu)*1000,peak=proc.memory_info().peak_wset/1048576)
        dest.write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
    print(sector,flush=True)