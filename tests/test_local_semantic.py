from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
import json

from scripts.start.local.local_learning import Shop
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_semantic import Router


class FallbackTest(TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.s=Shop(Path(d.name)/'shop.json','guards')
        self.values=dict(shop='별빛',sector='음식점',first='어서오세요',last='고맙습니다')
        self.save('동반은 어렵습니다.')
        self.link=Mock()
        self.link.ready.return_value=True
        self.link.complete.return_value='1'
        self.router=Router(self.link,.3)
        self.addCleanup(self.router.pool.shutdown)
        self.q='우리 집 댕댕이도 입장 돼요?'

    def save(self,answer):
        self.s.save(self.values,[['반려동물',answer,'강아지 동반'],['주차','주차가 어렵습니다.','주차']],1)

    def ask(self,q):
        return ask(self.s,q,1,router=self.router)

    def test_only_unresolved(self):
        self.assertFalse(self.ask('주차 가능한가요?')['review'])
        for q in ('예약해 주세요','댕댕이 전용 의자 있나요','강아지 동반 추가 요금은 얼마예요'):
            self.ask(q)
        self.link.complete.assert_not_called()

    def test_grounding_cache_and_change(self):
        for _ in range(2):
            r=self.ask(self.q)
            self.assertEqual(r['answer'],'동반은 어렵습니다.')
            self.assertNotIn('pending',r)
        self.link.complete.assert_called_once()
        sent=json.dumps(self.link.complete.call_args.args[0],ensure_ascii=False)
        self.assertNotIn('별빛',sent)
        self.assertNotIn('어렵습니다',sent)
        self.save('반려동물 환영합니다.')
        self.assertEqual(self.ask(self.q)['answer'],'반려동물 환영합니다.')
        self.assertEqual(self.router.calls,2)

    def test_untrusted_model(self):
        self.link.complete.return_value='A 무료로 입장하세요'
        r=self.ask(self.q)
        self.assertTrue(r['review'])
        self.assertTrue(r['pending'])
        self.assertNotIn('무료',r['answer'])
        self.link.complete.return_value='0'
        self.assertTrue(self.ask(self.q)['review'])

    def test_failure(self):
        self.link.ready.return_value=False
        self.assertTrue(self.ask(self.q)['review'])
        self.link.ready.return_value=True
        self.link.complete.side_effect=RuntimeError('offline')
        self.assertTrue(self.ask(self.q)['review'])
        self.assertEqual(self.router.errors,1)

    def test_model_is_not_a_source(self):
        for q in ('아이들 태우러 오시나요','주차 비밀번호 알려 주세요','우리 별빛 댕댕이 입장 가능?'):
            self.ask(q)
        self.link.complete.assert_not_called()

    def test_rejected_general_policy(self):
        result=self.ask('강아지 전용 의자도 갖춰져 있나요')
        self.assertTrue(result['review'])
        self.link.complete.assert_not_called()

    def test_slow_model(self):
        from time import sleep
        self.router.timeout=.005
        self.link.complete.side_effect=lambda payload: sleep(.08) or '1'
        self.assertTrue(self.ask(self.q)['review'])
        self.assertTrue(self.ask(self.q)['review'])
        self.assertEqual(self.router.calls,1)
