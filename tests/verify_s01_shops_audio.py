"""End-to-end local S01 with synthetic caller audio, real ASR and WebSocket."""
import json
import time
import numpy as np
import soxr
from websockets.sync.client import connect
from verify_fixed_admin import launch, BASE
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import shops as q
from quality.s01 import fixed as f


def check(page):
    page.goto(BASE+'/?mode=practice#s01')
    page.set_default_timeout(2000)
    for name,start,end,expected in [('A','10:00','20:00','영업시간은 오전 10시부터 오후 8시까지입니다.'),
                                    ('B','09:00','19:00','영업시간은 오전 9시부터 오후 7시까지입니다.')]:
        sid=q.save(dict(sector='미용실',name=name,facts={'시작':start,'종료':end,'휴무':'없음'}))['id']
        with connect(BASE.replace('http:','ws:')+'/quality/mic',origin=BASE) as ws:
            ws.send(json.dumps(dict(consent=True,target='practice',sector='미용실',shop=sid,
                                    engine='own',model='qwen8_live',intent=True,collectQuestions=False)))
            for question,want in [('영업시간 알려주세요.',expected),('정기 휴무일 알려주세요.','정기 휴무일은 없습니다.')]:
                while not json.loads(ws.recv(timeout=35)).get('listening'):
                    pass
                signal=np.frombuffer(f.render(question),'<i2')
                raw=soxr.resample(signal,8000,16000).tobytes()+bytes(32000)
                for i in range(0,len(raw),3200):
                    ws.send(raw[i:i+3200])
                while json.loads(ws.recv(timeout=10)).get('listening') is not False:
                    pass
                t=time.perf_counter()
                ws.send('paused')
                heard=reply=route=''
                while True:
                    event=json.loads(ws.recv(timeout=25))
                    for turn in event.get('turns',[]):
                        if turn['role']=='guest':
                            heard=turn['text']
                        else:
                            reply=turn['text']
                    if 'timing' in event:
                        route=event['timing'].get('route')
                    if 'audio' in event:
                        break
                print(name,heard,reply,route,round((time.perf_counter()-t)*1000),'ms',flush=True)
                assert reply==want and route=='fixed'
        time.sleep(3)


if __name__=='__main__':
    launch(check)
