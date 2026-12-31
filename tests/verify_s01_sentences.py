"""Offline S01 first-packet benchmark and ordered playback test."""
import asyncio
import base64
from pathlib import Path
from statistics import median
import sys
import time
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import mic_voice as voice


TEXT='네, 염색 예약을 도와드릴게요. 전체 염색은 50,000원이고, 머리 길이에 따라 추가 요금이 있을 수 있습니다. 원하시는 날짜와 시간을 알려 주세요.'


class Output:
    def __init__(self):
        self.start=time.monotonic()
        self.first=None
        self.frames=[]
        self.events=[]

    async def send_json(self,msg):
        if 'audio' in msg:
            if self.first is None:
                self.first=round((time.monotonic()-self.start)*1000)
            self.frames.append(base64.b64decode(msg['audio']))
        else:
            self.events.append(msg)


async def check():
    parts=voice.chunks(TEXT)
    assert len(parts)>=3 and ' '.join(parts)==TEXT and any('50,000원' in p for p in parts)
    assert voice.chunks('네, 알겠습니다.')==['네, 알겠습니다.']
    assert voice.chunks('3.5시간 정도 걸립니다.')==['3.5시간 정도 걸립니다.']
    assert len(voice.chunks('긴 문장을 읽을 때마다 자연스럽게 쉬어 가면서 정확한 내용을 고객에게 전달하도록 충분한 시간을 두겠습니다'))>1
    print('Parts:',parts,flush=True)
    def synth(engine,text):
        return bytes([parts.index(text)+1])*320*5
    with patch.object(voice.quality_direct,'synthesize',synth):
        ws=Output()
        await voice.speak(ws,TEXT,{})
        assert ws.frames==[bytes([i+1])*320 for i in range(len(parts)) for _ in range(5)]
    # Warm up local TTS and compare both paths with the same text and seed.
    voice.quality_direct.synthesize('own','안녕하세요. 반갑습니다.')
    for label,text in [('whole',TEXT),('first',parts[0]),('fixed',voice.RETRY)]:
        times=[]
        for seed in range(3):
            np.random.seed(2026+seed)
            start=time.monotonic()
            if label=='fixed':
                pcm=voice.clip_path(text).read_bytes()
            else:
                pcm=voice.quality_direct.synthesize('own',text)
            times.append(round((time.monotonic()-start)*1000,2))
            assert pcm
        print(label,times,'median ms',median(times),flush=True)
    ws=Output()
    await voice.speak(ws,TEXT,{})
    print('First audio ms',ws.first,'audio seconds',len(ws.frames)*.02,ws.events[-1],flush=True)
    assert ws.frames and ws.events[1]['timing']['parts']==len(parts)
    assert all(len(frame)==320 for frame in ws.frames)
    print('PASS: sentence splits, ordered packets and local TTS')


if __name__=='__main__':
    asyncio.run(check())
