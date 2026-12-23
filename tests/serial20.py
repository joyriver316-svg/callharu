"""Interleaved wall/CPU check on a fixed stratified subset. No other ASR jobs."""
from pathlib import Path
import subprocess,sys,json,statistics,time,psutil
root=Path(__file__).resolve().parents[1]
run=root/'.home/fresh20'
if len(sys.argv)==1:
    versions=['before','after']
    workers={v:subprocess.Popen([sys.executable,'-X','utf8','-B',__file__,v],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf8') for v in versions}
    def test(version,i):
        w=workers[version]
        w.stdin.write(str(i)+'\n')
        w.stdin.flush()
        return json.loads(w.stdout.readline())
    try:
        for v in versions:test(v,511)
        interrupted={i for i in range(512) for v in versions if json.loads((run/f'asr_{v}-{i}.json').read_text('utf8'))['ms']>60000}
        rows=[]
        for i in sorted(interrupted):
            for v in versions:
                result=test(v,i)
                assert result['same']
                (run/f'retest_{v}-{i}.json').write_text(json.dumps(result),'utf8')
        print('remeasured',sorted(interrupted),flush=True)
        for k in range(8):
            for j in range(4):
                i=64*k+4*((k*5+j*3)%15)+j
                for v in versions[::(-1 if (k+j)%2 else 1)]:
                    rows.append(test(v,i))
        (run/'serial.json').write_text(json.dumps(rows),'utf8')
        for v in versions:
            group=[x for x in rows if x['v']==v]
            print(v,len(group),statistics.median(x['ms'] for x in group),sum(x['cpu'] for x in group),sum(not x['same'] for x in group))
    finally:
        for w in workers.values():
            w.stdin.close()
            w.wait(20)
else:
    v=sys.argv[1]
    sys.path[:0]=[str(run/v),str(root)]
    from scripts import local_stream as ls
    ls.ROOT=root/'.models'
    data=[s for s,g in json.loads((root/'tests/fresh20.json').read_text('utf8')).items() for _ in g]
    import tempfile
    from functools import lru_cache
    @lru_cache(maxsize=8)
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
    for line in sys.stdin:
        i=int(line)
        raw=(run/f'input-{i}.pcm').read_bytes()
        vocab=terms(data[i])
        start=time.perf_counter()
        cpu=time.process_time()
        stream=ls.Session(data[i],vocab) if vocab else ls.Session(data[i])
        for k in range(0,len(raw),8192):stream.feed(raw[k:k+8192])
        final=time.perf_counter()
        text=stream.feed(b'',True)
        alt=ls.second(raw)
        if v=='after':alt=ls.pause_boundaries(alt,raw)
        ms=(time.perf_counter()-start)*1000
        used=time.process_time()-cpu
        prev=json.loads((run/f'asr_{v}-{i}.json').read_text('utf8'))
        print(json.dumps(dict(i=i,v=v,ms=ms,finish=ms-(final-start)*1000,cpu=used,same=text==prev['text'] and alt==prev['alt'])),flush=True)
