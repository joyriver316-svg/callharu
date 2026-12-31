"""Compare local Qwen buffered vs incremental S01 with real PCM, no network."""
import asyncio
from pathlib import Path
from statistics import median
import sys
import time
from unittest.mock import patch
import wave

import numpy as np
import soxr
from verify_s01_sentences import Output,voice
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import mic_llm as llm
from quality.s02 import stt

OUT=Path(__file__).resolve().parents[1]/'docs/local-reports/s01-stream'


def quality(text,pcm):
    audio=np.frombuffer(pcm,'<i2')
    x=audio.astype(float)/32768
    heard=stt.transcribe('sensevoice',soxr.resample(audio,8000,16000))
    truth=stt.normalize(text)
    errors=len(stt.align(truth,stt.normalize(heard)))
    return dict(cer=round(errors/len(truth)*100,2),clipped=int((abs(x)>=.99996).sum()),
                rms=round(10*np.log10(np.mean(x*x)),2),seconds=len(x)/8000)


async def check():
    assert voice.boundary('염색 가격은 50,000원에 3.5시간')==0
    assert voice.boundary('네, 도와드릴게요.')>0
    assert voice.boundary('예약을 취소하고 싶다면,')>0
    assert not voice.boundary('오늘은 3.')
    # Prove audio can reach the client before the generator yields its last token.
    import threading
    delivered=threading.Event()
    class Early(Output):
        async def send_json(self,msg):
            await super().send_json(msg)
            if 'audio' in msg:delivered.set()
    def slow():
        yield '네, 도와'
        yield '드릴게요.'
        assert delivered.wait(3)
        yield ' 다음 문장입니다.'
    with patch.object(voice,'generate',return_value=(bytes(320),1)):
        ws=Early()
        await voice.generated(ws,slow(),{},True)
        assert len(ws.frames)==2 and 'answer' not in ws.events[1]['timing']
    OUT.mkdir(parents=True,exist_ok=True)
    voice.quality_direct.synthesize('own','안녕하세요. 무엇을 도와드릴까요?')
    llm.model()
    list(llm.tokens('미용실',[],'안녕하세요'))
    measurements={'wait':[],'live':[]}
    for i,question in enumerate(['염색 예약을 하고 싶어요.','예약을 취소하고 싶어요. 어떻게 해야 하나요?','영업 시간이 궁금해요. 일요일에도 영업하나요?']):
        pair=[]
        for mode in (['wait','live'] if i%2==0 else ['live','wait']):
            llm.prepare('미용실')
            np.random.seed(2050+i)
            ws=Output()
            times={}
            text=await voice.generated(ws,llm.tokens('미용실',[],question),times,mode=='live')
            pair.append(text)
            pcm=b''.join(ws.frames)
            t=ws.events[-1]['synthesis']
            result=quality(text,pcm)
            assert ws.first and t['parts'] and times['token']<=times['sentence']<=times['answer']
            print(i,mode,'first',ws.first,times,t,result,text,flush=True)
            measurements[mode].append(ws.first)
            with wave.open(str(OUT/f'{i+1}-{mode}.wav'),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(pcm)
        assert pair[0]==pair[1],pair
        print('identical WAV', (OUT/f'{i+1}-wait.wav').read_bytes()==(OUT/f'{i+1}-live.wav').read_bytes(),flush=True)
    print('median first audio ms', {k:median(v) for k,v in measurements.items()},flush=True)


if __name__=='__main__':
    asyncio.run(check())
