"""Paired local CPU Qwen3-8B measurements. No remote calls."""
import asyncio
import json
import time
import sys
import shutil
import tempfile
from pathlib import Path
import wave
import numpy as np
import soxr
from verify_s01_guide import TimedOutput, CASES, OUT, voice, llm, quality, stt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import fixed as quality_fixed
MANAGED='--fixed' in sys.argv
REPORT=OUT/('fixed' if MANAGED else 'intent')
QUESTIONS=CASES+[
    ('여성 커트 가격이 얼마예요?',('25000원',)),
    ('염색은 어떤 디자이너가 담당하나요?',('서연',)),
]
ROUTES=['hybrid','hybrid','hybrid','fixed','fallback']


class Recording(TimedOutput):
    def __init__(self):
        super().__init__()
        self.offsets=[]

    async def send_json(self,msg):
        if 'audio' in msg:
            self.offsets.append(round((time.monotonic()-self.start)*1000))
        await super().send_json(msg)


async def compare():
    REPORT.mkdir(parents=True,exist_ok=True)
    voice.quality_direct.synthesize('own','안녕하세요. 무엇을 도와드릴까요?')
    llm.prepare('미용실',True,True)
    rows=[]
    for i,(question,required) in enumerate(QUESTIONS):
        for mode in (['guide','intent'] if i%2==0 else ['intent','guide']):
            np.random.seed(2260+i)
            times={}
            calls=[]
            def source(q):
                calls.append(q)
                return llm.tokens('미용실',[],q,True,True)
            ws=Recording()
            if MANAGED:
                fn=quality_fixed.reply if mode=='intent' else voice.intent_reply
                text=await fn(ws,'미용실',question,times,source,voice.GUIDES[0])
                expected='fixed' if mode=='intent' and i<4 else ROUTES[i]
                assert times['route']==expected and len(calls)==int(expected!='fixed')
            elif mode=='guide':
                text=await voice.generated(ws,source(question),times,True,True,voice.GUIDES[0])
            else:
                text=await voice.intent_reply(ws,'미용실',question,times,source,voice.GUIDES[0])
                assert times['route']==ROUTES[i] and len(calls)==int(ROUTES[i]!='fixed')
            pcm=b''.join(ws.frames)
            skip=times.get('detail',0) if times.get('route')!='hybrid' else 0
            body=pcm[times['guideMs']*16:] if skip else pcm
            heard=stt.transcribe('sensevoice',soxr.resample(np.frombuffer(body,'<i2'),8000,16000))
            row=dict(mode=mode,i=i,question=question,requests=calls,text=text,heard=heard,
                     first=ws.first,core=ws.first+skip,times=times,stats=ws.events[-1]['synthesis'],
                     missing=[f for f in required if f not in stt.normalize(text)],quality=quality(text,body))
            print(row,flush=True)
            rows.append(row)
            base=REPORT/f'{mode}-{i+1}'
            base.with_suffix('.pcm').write_bytes(pcm)
            base.with_suffix('.json').write_text(json.dumps(ws.offsets))
            with wave.open(str(base.with_suffix('.wav')),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(ws.playback)
            (REPORT/'metrics.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(voice.quality_store.DATABASE.parent/'s01-fixed',Path(tmp)/'s01-fixed')
        voice.quality_store.DATABASE=Path(tmp)/'test.db'
        asyncio.run(compare())
