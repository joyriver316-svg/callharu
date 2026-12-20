import unittest
from unittest.mock import Mock
from fastapi import HTTPException
from portal import answerly_portal as portal
from portal import studio_gaps as gaps
from portal import studio_knowledge as knowledge


class GuideTests(unittest.TestCase):
    def setUp(self):
        self.profile=dict(sector='여행사',rules=[])
        self.docs=[dict(name='여행약관.pdf',facts=knowledge.build([
            dict(place='1쪽',text='잔금은 출발 전날까지 내셔야 합니다. 계약금은 별도 문의 바랍니다.')]))]

    def test_industry(self):
        self.assertEqual(set(gaps.SECTORS),set(portal.EXAMPLES))
        for sector,topics in gaps.SECTORS.items():
            p=dict(sector=sector,rules=[])
            self.assertEqual(len(gaps.inspect(p,[])['items']),len(topics))
            for topic in topics:
                fact=gaps.supplement(p,[],topic,'매장에서 별도 안내합니다.','텍스트')
                self.assertNotIn(topic,[x['topic'] for x in gaps.inspect(p,[dict(facts=[fact])])['items']])

    def test_partial_and_evidence(self):
        report=gaps.inspect(self.profile,self.docs)
        self.assertEqual(report['items'][0]['topic'],'계약금')
        self.assertTrue(report['items'][0]['partial'])
        self.assertNotIn('잔금',[x['topic'] for x in report['items']])
        fact=gaps.supplement(self.profile,self.docs,'계약금','요금의 10%입니다.','음성')
        self.docs.append(dict(name='계약금 보완',facts=[fact]))
        result=knowledge.lookup(self.docs,'선금은 얼마인가요?')
        self.assertEqual(result['answer'],'요금의 10%입니다.')
        self.assertIn('음성',result['source'])
        with self.assertRaises(HTTPException):
            gaps.supplement(self.profile,self.docs,'계약금','다른 금액입니다.','텍스트')
        self.docs.pop()
        self.assertEqual(gaps.inspect(self.profile,self.docs),report)

    def test_invalid_and_unavailable(self):
        for topic,answer in [('체크인','두 시부터'),('계약금','미정'),('잔금','열흘 전')]:
            with self.assertRaises(HTTPException):
                gaps.supplement(self.profile,self.docs,topic,answer,'텍스트')
        model=Mock()
        model.speech.pick.side_effect=OSError()
        self.assertFalse(gaps.prioritize(model,self.profile,self.docs)['model'])
        model.speech.pick.side_effect=lambda questions,*args:questions[-1]
        self.assertEqual(gaps.prioritize(model,self.profile,self.docs)['items'][0]['topic'],'주차')
