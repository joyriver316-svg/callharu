"""Local S01 intent policy, multi-turn history, and missing audio regression."""
import asyncio
from pathlib import Path
import tempfile
from unittest.mock import patch
from verify_s01_guide import voice, Output
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import mic_asr as asr


async def check():
    route=voice.intent.route
    for sector,services in voice.intent.SERVICES.items():
        for service in services:
            for suffix in [' 가격과 소요 시간이 어떻게 되나요?', ' 얼마고 얼마나 걸려요?', ' 가격이랑 시간 알려주세요']:
                assert asr.quality_fixed.builtin(sector,service+suffix)==[service,service+'시간']
            assert asr.quality_fixed.builtin(sector,service+' 시간과 가격 알려주세요')==[service+'시간',service]
    assert asr.quality_fixed.match('미용실',{},'위치와 주차 알려주세요')==['위치','주차']
    assert not asr.quality_fixed.match('미용실',{},'여성 커트 가격 말고 시간 변경하고 싶어요')
    for sector in voice.quality_store.SECTORS:
        items=voice.intent.catalog()[sector]
        for key,answer in items.items():
            question=key+(' 가격이 얼마예요?' if key in voice.intent.SERVICES.get(sector,{}) else ' 알려주세요')
            assert route(sector,question)==(answer,''),(sector,question)
            assert voice.clip_path(answer).stat().st_size>0
    for question in ('염색','커트','펌','컷 가격'):
        reply,remaining=route('미용실',question)
        assert reply.endswith('?') and '원입니다' not in reply and not remaining
    for question in ('남자 말고 여성 컷 가격이요',
                     '여성 커트 할인 가격이 얼마예요','영업시간 변경됐나요','내일 영업시간',
                     '주차 말고 위치 알려주세요','오늘 예약 가능한가요','여성 컷 가격 말고 예약할게요'):
        assert not route('미용실',question),question
    assert not route('네일아트','여성 커트 얼마예요?')
    assert route('미용실','여성 커트 가격이랑 소요 시간 알려주세요')[1]
    assert route('미용실','영업시간이랑 휴무일 알려주세요')[1]
    assert route('네일아트','영업시간')[0]!=route('미용실','영업시간')[0]
    with tempfile.TemporaryDirectory() as tmp,patch.object(voice.quality_store,'DATABASE',Path(tmp)/'db'), \
         patch.object(asr,'Detector') as detector,patch.object(asr,'recognize') as recognize, \
         patch.object(asr,'prepare_recognition'),patch.object(asr.llm,'prepare'), patch.object(asr.llm,'available',return_value=True), \
         patch.object(voice,'generate',return_value=(bytes(320),1)):
        q='여성 컷 가격이 얼마예요?'
        t={}
        await voice.intent_reply(Output(),'미용실',q,t,lambda x:iter(['일반 답변입니다.']),voice.GUIDES[0])
        assert t['route']=='fallback'
        answer=route('미용실',q)[0]
        path=voice.clip_path(answer)
        path.parent.mkdir()
        path.write_bytes(bytes(320*4))
        voice.clip_path(voice.intent.durations()['미용실','여성컷']).write_bytes(bytes(640))
        detector.return_value.push.return_value=(bytes(640),20)
        detector.return_value.tail_ms=560
        recognize.side_effect=[(q,'ok'),('여성 컷 가격과 소요시간 알려주세요','ok'),('예약하고 싶어요','ok')]
        calls=[]
        def tokens(sector,history,heard,big,guided):
            calls.append((list(history),heard))
            return iter(['약 40분입니다.'])
        class Mic(Output):
            count=0
            async def receive_bytes(self):
                if self.count==3:raise asr.WebSocketDisconnect()
                self.count+=1
                return bytes(640)
            async def receive(self):
                return {'type':'websocket.receive','text':'paused'}
        ws=Mic()
        with patch.object(asr.llm,'tokens',tokens):
            await asr.run(ws,dict(model='qwen_live',engine='own',target='practice',intent=True,sector='미용실'))
        timings=[m['timing'] for m in ws.events if 'timing' in m]
        assert [t['route'] for t in timings]==['fixed','fixed','fallback'],timings
        assert len(calls)==1 and calls[0][0][0]==(q,answer) and calls[0][1]=='예약하고 싶어요'
        assert calls[0][0][-1][1]==answer+' 약 40분입니다.'
        stored=voice.quality_store.response_times([dict(t,play=80,elapsed=640) for t in timings])
        assert [t['route'] for t in stored]==['fixed','fixed','fallback']
    print('PASS: all selectable sectors, exclusions, cache miss, history and timing routes')


if __name__=='__main__':
    asyncio.run(check())
