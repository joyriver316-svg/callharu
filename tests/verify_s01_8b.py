"""Local Qwen3-8B Q4_K_M vs reference facts; no provider calls."""
import asyncio
from statistics import median
import time
import wave
import numpy as np
from verify_llm_stream import OUT,quality,llm,voice,Output
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s02.stt import normalize

CASES=[
    ('여성 컷은 얼마이고 시간이 얼마나 걸려요? 가격과 시간을 각각 한 문장으로 말해주세요.',('25000원','40분')),
    ('하루헤어 영업시간과 정기 휴무일을 각각 한 문장으로 알려주세요.',('오전10시','오후8시','화요일')),
    ('뿌리 염색은 얼마이고 시간이 얼마나 걸려요? 가격과 시간을 각각 한 문장으로 말해주세요.',('50000원부터','1시간30분'))
]


async def benchmark():
    OUT.mkdir(parents=True,exist_ok=True)
    voice.quality_direct.synthesize('own','안녕하세요. 무엇을 도와드릴까요?')
    start=time.monotonic()
    llm.prepare('미용실',True)
    print('prefill',time.monotonic()-start,flush=True)
    stats={'wait':[],'live':[]}
    for i,(question,required) in enumerate(CASES):
        pair=[]
        for mode in (['live','wait'] if i%2 else ['wait','live']):
            np.random.seed(2260+i)
            ws=Output()
            times={}
            text=await voice.generated(ws,llm.tokens('미용실',[],question,True),times,mode=='live')
            pcm=b''.join(ws.frames)
            pair.append(pcm)
            norm=normalize(text)
            print('8B',i,mode,'first',ws.first,times,ws.events[-1],text,norm,
                  'missing',[f for f in required if f not in norm],quality(text,pcm),flush=True)
            stats[mode].append(ws.first)
            with wave.open(str(OUT/f'8b-{i+1}-{mode}.wav'),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(pcm)
        print('PCM match',pair[0]==pair[1],flush=True)
    print('median first audio', {k:median(v) for k,v in stats.items()},flush=True)


if __name__=='__main__':
    asyncio.run(benchmark())
