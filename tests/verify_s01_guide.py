"""Compare warmed local S01 adaptive vs guided playback, without network."""
import asyncio
import json
import time
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
import wave
import numpy as np
from verify_s01_8b import CASES
from verify_llm_stream import OUT, quality, llm, voice, Output
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s02 import stt
import soxr
from quality.s02.stt import normalize

REPORT=OUT/'guide'


class TimedOutput(Output):
    last=None

    def __init__(self):
        super().__init__()
        self.playback=bytearray()

    async def send_json(self,msg):
        await super().send_json(msg)
        if 'audio' in msg:
            now=time.monotonic()
            if self.last and now-self.last>.06:
                self.playback.extend(bytes(2*round((now-self.last-.02)*8000)))
            self.playback.extend(self.frames[-1])
            self.last=now


async def policy_checks():
    delivered=threading.Event()
    class Probe(Output):
        async def send_json(self,msg):
            await super().send_json(msg)
            if 'audio' in msg:
                delivered.set()

    def slow():
        assert delivered.wait(2)
        yield '25,000원입니다.'
        yield '오후 8시까지입니다.'

    with tempfile.TemporaryDirectory() as tmp, patch.object(voice.quality_store,'DATABASE',Path(tmp)/'test.db'), \
         patch.object(voice,'generate',return_value=(bytes(320),0)) as synth:
        guide=voice.GUIDES[0]
        ws=Probe()
        await voice.generated(ws,iter(['안녕하세요.']),{},True,True,guide)
        assert len(ws.frames)==1 and not any('detailTiming' in m for m in ws.events)
        path=voice.clip_path(guide)
        path.parent.mkdir()
        path.write_bytes(bytes(320*8))
        delivered.clear()
        ws=Probe()
        answer=await voice.generated(ws,slow(),{},True,True,guide)
        assert answer=='25,000원입니다.오후 8시까지입니다.'
        assert len(ws.frames)==10 and any('detailTiming' in m for m in ws.events)
        assert [c.args[0] for c in synth.call_args_list[-2:]]==['이만 오천 원입니다.','오후 여덟 시까지입니다.']


async def compare():
    REPORT.mkdir(parents=True,exist_ok=True)
    voice.quality_direct.synthesize('own','안녕하세요. 무엇을 도와드릴까요?')
    rows=[]
    for brief in (False,True):
        mode='guide' if brief else 'adaptive'
        llm.prepare('미용실',True,brief)
        for i,(question,required) in enumerate(CASES,1):
            np.random.seed(2259+i)
            ws=TimedOutput()
            times={}
            text=await voice.generated(ws,llm.tokens('미용실',[],question,True,brief),
                                       times,True,True,voice.GUIDES[0] if brief else None)
            pcm=b''.join(ws.frames)
            stats=ws.events[-1]['synthesis']
            if brief:
                assert times['guide'] and times['detail']>=times['guideMs']-25
                assert pcm.startswith(voice.clip_path(voice.GUIDES[0]).read_bytes())
            body=pcm[times.get('guideMs',0)*16:]
            heard=stt.transcribe('sensevoice',soxr.resample(np.frombuffer(body,'<i2'),8000,16000))
            row=dict(heard=heard,mode=mode,question=question,text=text,first=ws.first,
                     core=ws.first+times.get('detail',0),times=times,stats=stats,
                     bodyGap=stats['gap']-times.get('guideGap',0),
                     missing=[f for f in required if f not in normalize(text)],
                     quality=quality(text,body))
            print(row,flush=True)
            rows.append(row)
            with wave.open(str(REPORT/f'{mode}-{i}.wav'),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(ws.playback)
    (REPORT/'metrics.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    asyncio.run(policy_checks())
    asyncio.run(compare())
