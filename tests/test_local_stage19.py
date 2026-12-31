from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
from scripts.start.local import local_evidence as ev, local_stream, local_candidates, local_graph, local_dialogue
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update

class Voice19(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shop=Shop(Path(tmp.name)/'shop.json','local')
        self.shop.save(dict(shop='테스트',sector='음식점',first='처음',last='끝'),[],1)
        update(self.shop,dict(action='publish',kind='문서',title='안내',entries=[
            dict(question='화장실은 어디죠?',answer='계단 옆입니다.'),
            dict(question='유아 의자도 있나요?',answer='두 개 있습니다.'),
            dict(question='가방을 놓고 왔어요',answer='방문 시각과 특징을 알려주세요.')]))

    def test_clean_silence(self):
        a=np.zeros(16000,np.float32)
        self.assertIs(a,local_stream.suppress_floor(a))

    def test_filter(self):
        a=np.random.default_rng(19).normal(0,.01,16000).astype('f')
        a[4000:12000]+=.15
        b=local_stream.suppress_floor(a)
        self.assertEqual(len(a),len(b))
        self.assertLess(b[:3000].std(),a[:3000].std())
        self.assertGreater(b[5000:10000].mean(),.11)

    def test_loss(self):
        self.assertTrue(ev.conflict('가방 깜박하고 나왔어요',dict(topic='짐 보관',answer='한 개 맡길 수 있어요')))
        r=local_dialogue.ask(self.shop,'가방 깜박하고 나왔어요','test')
        self.assertIn('방문 시각',r['answer'])

    def test_tracking(self):
        self.assertTrue(ev.conflict('송장은 며칠 동안 유효한지요',dict(topic='조회',answer='구매 내역을 보세요')))
        self.assertFalse(ev.conflict('송장 유효기간',dict(topic='조회',answer='발급 후 7일간 유효합니다.')))

    def test_graph(self):
        graph=local_graph.projection(self.shop)
        key=graph[local_graph.RELATIONS]['화장실 위치']
        self.assertEqual(graph[local_graph.OWNER][key],'계단 옆입니다.')

    def test_unknown_in_compound(self):
        r=local_dialogue.ask(self.shop,'화장실은 어디죠 그 다음 에 유아 의자 색상은 뭔가요','test')
        self.assertTrue(r['review'],r)
        self.assertIn('계단',r['answer'])
        self.assertNotIn('두 개',r['answer'])

    def test_choose_topic(self):
        msg=local_candidates.partial_prompt(self.shop,'화장실 위치','아기 의자 있나요','다시요')
        self.assertIn('화장실',msg)
        self.assertIn('의자',msg)

    def test_owner_only(self):
        q='아기 의자 관련해서요'
        for _ in range(2):self.shop.record_unclear(q,'재확인')
        row=self.shop.data['inbox'][0]
        self.assertEqual((row['category'],row['state'],row['count']),('음성 재확인','pending',2))
        self.assertNotIn(q,self.shop.matches)
        self.assertIsNone(self.shop.record_unclear('화장실 비밀번호 0000','다시'))

    def test_model_needs_evidence(self):
        self.assertFalse(ev.grounded(self.shop,'화장실 위치',dict(topic='화장실 위치',answer='존재하지 않는 답')))

    def test_inflected_storage(self):
        self.assertEqual(ev.parse('캐리어를 맡겨도 되나요?').action,'보관')
        self.assertEqual(ev.parse('가방을 두고 나왔는데 맡겨진 게 있나요?').action,'분실')
