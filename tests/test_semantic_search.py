import unittest
from unittest.mock import patch
from app import callharu_portal as portal
from app.calls import dialogue
from app.stores import studio_questions as sq, studio_knowledge as k
from core.search import semantic_search as sem


def document(*lines):
    return dict(name='시설.docx',kind='문서',facts=k.build([
        dict(text=line,place=str(i)) for i,line in enumerate(lines)]))


class RetrievalTests(unittest.TestCase):
    def test_context(self):
        ref='temporary'
        hit=dict(review=False,topic='공항 셔틀',source='공지')
        dialogue.remember(('A',3),ref,hit)
        self.assertEqual(dialogue.previous(('A',3),ref),'공항 셔틀')
        self.assertFalse(dialogue.previous(('B',3),ref))
        self.assertFalse(dialogue.previous(('A',4),ref))
        with patch.object(dialogue.time,'monotonic',return_value=10**12):
            self.assertFalse(dialogue.previous(('A',3),ref))
        self.assertEqual(dialogue.expand('그럼 가격은요?',hit['topic']),'공항 셔틀 그럼 가격은요?')
        self.assertEqual(dialogue.expand('수영장 요금은요?',hit['topic']),'수영장 요금은요?')

    def test_exact_named_before_hours(self):
        d=document('음향 장비: 오후 4시까지 대여료 9,000원','탁구대: 오후 5시까지 3,000원')
        r=portal.consult(dict(sector='숙박업',rules=[]),[d],None,'탁구대 얼마인가요?')
        self.assertEqual(r['topic'],'탁구대')
        self.assertIn('3,000원',r['answer'])

    def test_evidence_and_conflict(self):
        d=document('강의실: 2층에서 오전 10시부터 이용 가능')
        self.assertIsNone(sem.retrieve([d],'강의실 가격은요?',direct=True))
        conflict=document('강의실: 3층에서 오전 11시부터 이용 가능')
        self.assertTrue(sem.retrieve([d,conflict],'강의실 위치가 어디죠?',direct=True)['review'])

    def test_no_model(self):
        d=document('통학 차량: 매월 45,000원')
        with patch.object(sem,'encoder',return_value=None):
            self.assertIn('45,000원',sem.retrieve([d],'학원 버스 얼마죠?')['answer'])
            self.assertIsNone(sem.retrieve([d],'탁구장 어디 있죠?'))

    def test_coverage(self):
        d=document('S01 기본정보','조식: 오전 7시부터 이용 가능','탁구대: 한 시간 7,000원')
        items=sq.coverage(d)
        self.assertEqual({x['topic'] for x in items},{'조식','탁구대'})
        results=[sq.resolve(x,[d],dict(sector='숙박업',rules=[]))['review'] for x in items]
        self.assertIn(True,results)
        self.assertIn(False,results)


class WholeWordTests(unittest.TestCase):
    """A piece of a word shared by chance must not pick an item (docs/callharu-search/design.md)."""
    def setUp(self):
        import numpy as np
        # The model scores unrelated words high (0.9 here), as the real one does: only the shared letters decide.
        model=lambda texts:np.full((len(texts),1),.9**.5)
        sem.matrix.cache_clear(); sem._queries.clear()
        self.addCleanup(sem.matrix.cache_clear); self.addCleanup(sem._queries.clear)
        p=patch.object(sem,'encoder',return_value=model); p.start(); self.addCleanup(p.stop)
        self.prices=document('매직 스트레이트: 120,000원입니다.','드라이: 15,000원입니다.','헤드 스파: 40,000원입니다.','주차 안내: 건물 지하 2시간 무료입니다.')

    def test_shared_letters(self):
        self.assertEqual(sem.overlap('매직 스트레이트','[테스트] 발렛 서비스'),0)
        self.assertEqual(sem.overlap('매직 스트레이트','스트레스 받을 때 받는 관리'),0)
        self.assertEqual(sem.overlap('탁구대','탁구장'),0)
        self.assertEqual(sem.overlap('주차 안내','주차'),2)
        self.assertEqual(sem.overlap('주차 안내','주차는'),2)
        self.assertEqual(sem.overlap('매직 스트레이트','매직스트레이트'),4)
        self.assertEqual(sem.overlap('남성커트','커트는'),2)
        self.assertEqual(sem.overlap('헤드 스파','스파게티'),0)
        self.assertEqual(sem.overlap('뿌리 염색','염색약'),0)
        self.assertEqual(sem.overlap('음향 장비','음향 장비 대여'),4)
        self.assertEqual(sem.overlap('탁구대','탁구'),2)
        self.assertEqual(sem.overlap('드라이','드라이만 해도'),3)

    def test_piece_of_a_word_is_no_answer(self):
        for q in ('[테스트] 발렛 서비스 되나요?','테스트 발렛 서비스 되나요?','스트레스 받을 때 받는 관리 있나요?','스파게티 파나요?'):
            self.assertIsNone(sem.retrieve([self.prices],q),q)

    def test_whole_word_still_answers(self):
        self.assertIn('120,000원',sem.retrieve([self.prices],'매직스트레이트 얼마예요')['answer'])
        self.assertIn('120,000원',sem.retrieve([self.prices],'[테스트] 매직 스트레이트 얼마예요?')['answer'])
        self.assertIn('2시간 무료',sem.retrieve([self.prices],'주차 되나요?')['answer'])


if __name__=='__main__':
    unittest.main()

