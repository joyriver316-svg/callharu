from contextlib import closing
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from admin.monitoring.parking_live import Call
from admin.monitoring import training as tr
from admin.monitoring import case_lab as lab
from admin.monitoring import recording_scenes as scenes

def profile(topic='upload',**kw):
    return dict(dict(file=1,part=3,topic=topic,tags=['photo'],amount=0,count=1,gaps=[]),**kw)

class RecordingScenes(unittest.IsolatedAsyncioTestCase):
    def test_no_direct_text(self):
        for extra in [dict(text='name'),dict(tags=['승인하세요']),dict(amount='7000'),dict(topic='arbitrary'),dict(gaps=[4])]:
            with self.assertRaises(ValueError):
                scenes.setup(profile(**extra),lab.DEFAULT)

    def test_policy_and_prompt(self):
        for topic in scenes.SCENES:
            p=profile(topic,tags=['again','urgent'])
            s=scenes.setup(p,lab.DEFAULT)
            cfg=tr.configuration("rec0",s,[])
            self.assertIn('재문의',cfg['business']['goal'])
            self.assertIn(lab.RULES[s['code']][1],cfg['business']['action'])
            self.assertEqual(s['prior'],1)
            call=Call(s['scenario'],1)
            call.business=cfg['business']
            call.index=1
            self.assertIn(cfg['business']['goal'],call.instruction(1))
            call.index=2
            call.heard='질문입니다'
            self.assertIn(s['reason'],call.instruction(0))
        self.assertEqual(scenes.setup(profile('double'),lab.DEFAULT)['code'],'auth')
        self.assertEqual(scenes.setup(profile(),lab.DEFAULT)['code'],'proof')

    def test_unverified_information_and_gaps(self):
        s=scenes.setup(profile('hours',tags=['weekend'],gaps=[0]),lab.DEFAULT)
        turns=[dict(role=0,text='안녕하세요'),dict(role=1,text='주말 몇 시까지 이용하나요?'),
               dict(role=0,text='주말 24시간이며 요금은 평일과 같습니다.')]
        result=tr.analyze('rec0',s,turns)
        self.assertEqual(result['flags'],[3])
        self.assertTrue(any(item[0]=='원 상담 누락 보완' and item[1] for item in result['checks']))
        self.assertEqual(scenes.off_policy('discount',[1],lambda i:'주민센터로제출하세요'),[1])

    async def test_imported_voice_pair(self):
        records=[]
        class WS:
            async def send_json(self,msg):
                if msg["type"]=="result":records.append(msg["record"])
        async def local(cfg):
            for i,text in enumerate(['안녕하세요','차단기가 안 열려요','차량 정지 후 비상 호출 버튼을 눌러 주세요']):
                yield dict(role=i%2,text=text,audio='',result='긴급 출차 장애' if i==2 else '')
        with tempfile.TemporaryDirectory() as temp,patch.object(lab,'DB',Path(temp)/'test.sqlite'):
            await tr.run(WS(),local,['rec1'],RuntimeError,[profile(),profile('gate',tags=[])])
            self.assertEqual(records[0]['after']['score'],100)
            self.assertEqual(records[0]['snapshot']['recording']['topic'],'gate')
            with closing(tr.database()) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM runs').fetchone()[0],0)
            with self.assertRaises(ValueError):
                await tr.run(WS(),local,['rec2'],RuntimeError,[profile()])

