from pathlib import Path
import sys,base64,json,psutil,time,wave,audioop,numpy as np
root=Path(__file__).resolve().parents[1]
folder=root/'.home/fresh19'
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

data=json.loads((root/'tests/fresh19.json').read_text('utf8'))

import hashlib
for group in data.values():
 for x in group:
    i=x['index']
    while not (folder/f'q{i}.wav').exists():time.sleep(.5)
    for attempt in range(20):
        try:
            clip=pcm(x)
            break
        except (OSError,EOFError,wave.Error):
            time.sleep(.5)
    else:raise RuntimeError(i)
    x.update(seconds=len(clip)/32000,sha256=hashlib.sha256(clip).hexdigest())
assert len({x['sha256'] for group in data.values() for x in group})==512
(root/'tests/fresh19.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf8')
