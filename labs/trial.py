from admin.monitoring.parking_live import *
logging.basicConfig(level=logging.INFO)
e=Engine()
try:
 for n,(scenario,limit) in enumerate([('refund',3),('gate',1),('discount',2),('refund',3)]):
    call=Call(scenario,limit)
    with wave.open(f'live-{scenario}-{n}.wav','wb') as w:
        while not call.result:
            d=e.turn(call)
            print(n,call.index,d['ms'],d['text'],'=>',d['heard'],d['result'],flush=True)
            with wave.open(io.BytesIO(base64.b64decode(d['audio']))) as a:
                if call.index==1:w.setparams(a.getparams())
                w.writeframes(a.readframes(a.getnframes())+bytes(a.getframerate()//2))
finally:
 e.llm.close()
