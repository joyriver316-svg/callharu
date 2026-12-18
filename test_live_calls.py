import io, wave, json, base64,time
from websockets.sync.client import connect
from pathlib import Path
from urllib.request import urlopen

def run(scenario,limit,name,context=""):
    config=dict(scenario=scenario,limit=limit,context=context)
    turns=[]
    with connect('ws://127.0.0.1:8016/call',origin='http://127.0.0.1:8016',max_size=6000000) as ws:
        ws.send(json.dumps(config))
        with wave.open(name+'.wav','wb') as out:
            for i in range(2*limit+3):
                d=json.loads(ws.recv(timeout=180))
                if "error" in d: raise AssertionError(d["error"])
                print(name,i,d['ms'],d['text'],'=>',d['heard'],d['result'],flush=True)
                with wave.open(io.BytesIO(base64.b64decode(d.pop('audio')))) as a:
                    if not i: out.setparams(a.getparams())
                    assert d['role']==i%2 and a.getnframes()>1000
                    out.writeframes(a.readframes(a.getnframes())+bytes(a.getframerate()//2))
                turns.append(d)
                if d['result']: break
                ws.send('next')
    Path(name+'.json').write_text(json.dumps(dict(config=config,turns=turns),ensure_ascii=False,indent=2),encoding='utf8')
    assert d['result'] and not d['role']
    return turns

if __name__=='__main__':
    for _ in range(90):
        try:
            urlopen('http://127.0.0.1:8016/docs', timeout=2).close()
            break
        except OSError:time.sleep(2)
    assert "긴급" in run("gate",1,"exit-help")[-1]["result"]
    assert "할인" in run("discount",2,"discount-review")[-1]["result"]
    a=run("refund",2,"negotiation-a")
    b=run("refund",2,"negotiation-b")
    assert a[1]["text"] != b[1]["text"] or a[3]["text"] != b[3]["text"]
