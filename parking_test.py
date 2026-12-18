import json,base64,io,wave
from websockets.sync.client import connect

for scenario,limit in [('refund',2),('gate',1),('discount',2),('refund',3)]:
    with connect('ws://127.0.0.1:8015/call',origin='http://127.0.0.1:8015',max_size=5000000) as ws:
        ws.send(json.dumps(dict(scenario=scenario,limit=limit)))
        with wave.open(f'parking-{scenario}-{limit}.wav','wb') as out:
            for i in range(13):
                d=json.loads(ws.recv(timeout=60))
                print(scenario,i,d['ms'],d['text'],'=>',d['heard'],d['result'],flush=True)
                with wave.open(io.BytesIO(base64.b64decode(d['audio']))) as a:
                    if not i: out.setparams(a.getparams())
                    assert d['role']==i%2 and a.getnframes()>1000
                    out.writeframes(a.readframes(a.getnframes())+bytes(a.getframerate()//2))
                if d['result']: break
                ws.send('next')
            assert d['result']
