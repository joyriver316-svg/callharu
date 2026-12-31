from pathlib import Path
import sys,base64,json,psutil,time,wave,audioop,numpy as np
root=Path(__file__).resolve().parents[1]
folder=root/'.home/run17'
sys.path[:0]=[str(root/'.home/voicebase17'),str(root/'scripts/start/local'),str(root)]
def pcm(x):
    i=x['index']
    f=folder/f'input-{i}.pcm'
    if not f.exists():
        with wave.open(str(folder/f'q{i}.wav')) as w:
            assert w.getsampwidth()==2 and w.getnchannels()==1
            raw=audioop.ratecv(w.readframes(w.getnframes()),2,1,w.getframerate(),16000,None)[0]
        quality=x['quality']
        if quality:
            raw=audioop.ratecv(raw,2,1,16000,8000,None)[0]
            if quality>1:
                a=np.frombuffer(raw,dtype='<i2').astype(float)
                noise=np.random.default_rng(i+1700).normal(0,np.sqrt(np.mean(a*a))/10**((20 if quality==2 else 12)/20),len(a))
                raw=np.clip(a+noise,-32768,32767).astype('<i2').tobytes()
            raw=audioop.ratecv(audioop.ulaw2lin(audioop.lin2ulaw(raw,2),2),2,1,8000,16000,None)[0]
        assert 6400<=len(raw)<=384000,(i,len(raw))
        f.write_bytes(raw)
    return f.read_bytes()

data=json.loads((root/'tests/calls17.json').read_text('utf8'))
def listen():
    import local_portal as lp
    import concurrent.futures as cf
    from fastapi import HTTPException
    def one(arg):
        sector,x=arg
        i=x['index']
        out=folder/f'stt-{i}.json'
        if out.exists():return
        audio=base64.b64encode(pcm(x)).decode()
        for attempt in range(3):
            start=time.perf_counter()
            try:
                response=lp.recognize(dict(sector=sector,pcm=audio,verify=True,dictating=True))
                break
            except HTTPException as err:
                if err.status_code==422:
                    response=dict(text='',reason='음성을 다시 확인해 주세요.')
                    break
                if attempt==2:raise
                time.sleep(2)
        response.update(ms=1000*(time.perf_counter()-start))
        out.write_text(json.dumps(response,ensure_ascii=False),encoding='utf8')
    with cf.ThreadPoolExecutor(max_workers=2) as pool:
        for i,_ in enumerate(pool.map(one,[(s,x) for s,rows in data.items() for x in rows])):
            if (i+1)%32==0:print(i+1,flush=True)
if __name__=='__main__':listen()
