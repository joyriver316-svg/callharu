"""Record reproducible *synthetic* local model timings and PCM for buffer tests."""
import asyncio
import json
import time
from unittest.mock import patch
import numpy as np
from verify_llm_stream import OUT,voice,llm,Output

PATH=OUT/'buffer'
QUESTIONS=['염색','여성 컷은 얼마이고 시간이 얼마나 걸려요? 가격과 시간을 각각 한 문장으로 말해주세요.',
           '염색 예약을 하고 싶어요. 시술 종류와 소요 시간도 알려주세요.']


async def capture():
    PATH.mkdir(parents=True,exist_ok=True)
    voice.quality_direct.synthesize('own','안녕하세요. 무엇을 도와드릴까요?')
    llm.prepare('미용실',True)
    for i,question in enumerate(QUESTIONS):
        np.random.seed(2041+i)
        pieces=[]
        tokens=[]
        generate=voice.generate
        def record(part):
            pcm,cost=generate(part)
            name=f'{i}-{len(pieces)}.pcm'
            (PATH/name).write_bytes(pcm)
            pieces.append(dict(part=part,ms=cost,file=name))
            return pcm,cost
        def source():
            for token in llm.tokens('미용실',[],question,True):
                tokens.append([time.monotonic()-start,token])
                yield token
        with patch.object(voice,'generate',record):
            ws=Output()
            start=time.monotonic()
            text=await voice.generated(ws,source(),{},True)
        result=dict(question=question,text=text,tokens=tokens,pieces=pieces,first=ws.first,stats=ws.events[-1]['synthesis'])
        (PATH/f'{i}.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
        print(i,question,ws.first,ws.events[-1],text,flush=True)


if __name__=='__main__':
    asyncio.run(capture())
