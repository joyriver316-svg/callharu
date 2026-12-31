"""Loopback 8030-compatible routes. Provider HTTP is always mocked."""
import asyncio
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
from statistics import median
import sys
from types import SimpleNamespace
from unittest.mock import patch
import time
import threading
import wave

import numpy as np
import uvicorn
from fastapi import FastAPI,HTTPException

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify_s01_8b import CASES
from verify_llm_stream import voice,Output,OUT,quality
from quality.s01 import live as client
from quality import auth
from quality.s02.stt import normalize
from core.calls import callback as cb

ANSWERS=[
    '여성 컷은 25,000원입니다. 시간은 약 40분 정도 걸립니다.',
    '영업시간은 오전 10시부터 오후 8시까지입니다. 매주 화요일은 휴무입니다.',
    '뿌리 염색은 50,000원부터입니다. 약 1시간 30분 걸립니다.'
]
SESSION=auth.Session('127.0.0.1:18047','test','session')


class Provider:
    broken=False
    guided=False
    def __init__(self,host,timeout):
        self.host=host
    def request(self,method,path,body,headers):
        self.body=json.loads(body)
        assert path=='/v1/chat/completions' and headers['Authorization']=='Bearer fixture'
        assert (self.host,self.body['model']) in [(cb.OPENAI,'gpt-4o-mini'),(cb.HOST,'Qwen/Qwen3-8B')]
    def getresponse(self):
        Provider.guided='안내 인사는 이미' in self.body['messages'][0]['content']
        question=self.body['messages'][-1]['content']
        text=ANSWERS[next(i for i,r in enumerate(CASES) if r[0]==question)]
        if not self.body.get('stream'):
            time.sleep(1.5)
            res=BytesIO(json.dumps({'choices':[{'message':{'content':text}}]}).encode())
            res.status=200
            return res
        first,rest=text.split('. ',1)
        def events():
            for piece in ['<thi','nk>hidden','</think>',first[:6],first[6:]+'.',' '+rest]:
                if piece==first[:6]:time.sleep(.25)
                if piece==' '+rest:time.sleep(1.25)
                yield b'data: '+json.dumps({'choices':[{'delta':{'content':piece}}]}).encode()+b'\n'
            if not self.broken:
                yield b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n'
                yield b'data: [DONE]\n'
        class Response:
            status=200
            def __iter__(self):return events()
        return Response()
    def close(self):pass


async def bridge():
    from quality.s01 import mic_asr as asr
    import tempfile
    class Mic(Output):
        cookies={auth.COOKIE:'fixture'}
        async def receive_bytes(self):
            if hasattr(self,'sent'):
                raise asr.WebSocketDisconnect()
            self.sent=True
            return bytes(640)
        async def receive(self):
            return {'type':'websocket.receive','text':'paused'}
    with tempfile.TemporaryDirectory() as directory,patch.object(asr.quality_store,'DATABASE',Path(directory)/'runs.db'), \
         patch.object(asr,'Detector') as detector,patch.object(asr,'recognize',return_value=(CASES[0][0],'ok')), \
         patch.object(voice,'generate',return_value=(bytes(320),0)), \
         patch.dict(auth._sessions,fixture=('test',SESSION,time.monotonic()+60)):
        detector.return_value.push.return_value=(bytes(640),20)
        detector.return_value.tail_ms=560
        for model in ('sllm','llm'):
            ws=Mic()
            await asr.run(ws,dict(engine='own',sector='미용실',model=model,target='local',streaming=True))
            timing=next(event['timing'] for event in ws.events if 'timing' in event)
            assert timing['answer'] is None and timing['sentence']>=timing['token']
            assert any(event.get('generationDone') for event in ws.events)
            assert ws.events[-1]['listening'] and not Provider.guided
            baseline_frames=len(ws.frames)
            clip=voice.clip_path(voice.GUIDES[0])
            clip.parent.mkdir(exist_ok=True)
            clip.write_bytes(bytes(320*20))
            ws=Mic()
            await asr.run(ws,dict(engine='own',sector='미용실',model=model,target='local',streaming=True,guided=True))
            timing=next(event['timing'] for event in ws.events if 'timing' in event)
            detail=next(event['detailTiming'] for event in ws.events if 'detailTiming' in event)
            assert Provider.guided and timing['guide'] and timing['guideMs']==400
            assert detail['detail']>=380 and detail['token']<detail['detail']
            assert ws.events[-1]['listening'] and len(ws.frames)==baseline_frames+20
        print('PASS: both S01 model routes delivered audio before completion',flush=True)


async def check():
    OUT.mkdir(parents=True,exist_ok=True)
    assert client.availability(SESSION)['streaming']
    voice.quality_direct.synthesize('own','안녕하세요. 무엇을 도와드릴까요?')
    def trial(model):
        return client.call(SESSION,'start',dict(sector='미용실',model=model))['id']
    def stream(id,question,model):
        return client.stream_answer(SESSION,dict(id=id,text=question,model=model))
    for model in ['sllm','llm']:
        ident=trial(model)
        assert ''.join(stream(ident,CASES[0][0],model))==ANSWERS[0]
        talk=cb.find(ident)
        assert len(talk.messages)==4 and talk.messages[-1]['content']==ANSWERS[0]
        Provider.broken=True
        try:
            list(stream(ident,CASES[0][0],model))
            raise AssertionError('truncated reply accepted')
        except RuntimeError:pass
        finally:Provider.broken=False
        assert len(talk.messages)==4
    try:
        client.call(auth.Session(SESSION.host,'test','wrong'),'sectors')
        raise AssertionError('authentication required')
    except HTTPException as e:
        assert e.status_code==404
    times={'wait':[],'live':[]}
    for i,(question,required) in enumerate(CASES):
        pair=[]
        for mode in (['wait','live'] if i%2==0 else ['live','wait']):
            ident=trial('llm')
            np.random.seed(231+i)
            ws=Output()
            if mode=='live':
                text=await voice.generated(ws,stream(ident,question,'llm'),{},True)
            else:
                text=client.call(SESSION,'say',dict(id=ident,text=question))['answer']
                await voice.speak(ws,text,{})
            pcm=b''.join(ws.frames)
            pair.append(pcm)
            times[mode].append(ws.first)
            print('MOCK',i,mode,ws.first,ws.events[-1],quality(text,pcm),flush=True)
            assert text==ANSWERS[i] and all(f in normalize(text) for f in required)
            with wave.open(str(OUT/f'mock-{i+1}-{mode}.wav'),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(pcm)
        print('PCM match',pair[0]==pair[1],flush=True)
    print('PASS: authenticated stream, interrupted reply rollback, mocks', {m:median(v) for m,v in times.items()})


if __name__=='__main__':
    app=FastAPI()
    cb.install(SimpleNamespace(app=app,database=nullcontext,current=lambda db,req:(req.cookies.get('test'),None),
                               field=lambda data,key,n:data[key][:n]))
    web=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=18047,log_level='warning'))
    with patch.object(auth,'LOCAL',SESSION.host),patch.object(cb,'key',return_value='fixture'), \
         patch.object(cb.api_test,'allowed',side_effect=lambda db,uid:uid=='session'), \
         patch.object(cb.http.client,'HTTPSConnection',Provider):
        thread=threading.Thread(target=web.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if web.started:break
                time.sleep(.05)
            assert web.started
            asyncio.run(bridge())
            if '--bridge-only' not in sys.argv:
                asyncio.run(check())
        finally:
            web.should_exit=True
            thread.join(5)
