import unittest
from unittest.mock import patch
from portal import callharu_portal as portal, dialogue, studio_questions as sq, studio_knowledge as k
from portal import semantic_search as sem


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
