import unittest
from unittest.mock import Mock
from fastapi import HTTPException
from app import callharu_portal as portal
from app.stores import studio_gaps as gaps
from app.stores import studio_knowledge as knowledge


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

    def test_launch_readiness(self):
        p=self.profile
        report=gaps.audit(portal,p,[],[],[])
        self.assertEqual(len(report['items']),7)
        self.assertFalse(report['passed'])
        for answer in ['답변 미정','나중에 알려드릴게요','계약금은 별도 문의하세요.','영업시간은 오전 9시입니다.']:
            with self.assertRaises(HTTPException):
                gaps.supplement(p,[],'계약금',answer,'텍스트',report)
        f=gaps.supplement(p,[],'계약금','여행 요금의 십 퍼센트입니다.','음성',report)
        docs=[dict(name='보완',facts=[f])]
        after=gaps.audit(portal,p,docs,[],[])
        self.assertEqual(len(after['passed']),1)
        self.assertIn('음성',after['passed'][0]['source'])
        with self.assertRaises(HTTPException):
            gaps.supplement(p,docs,'계약금','예약금은 20%입니다.','텍스트',after)
        f.update(text='미정',object='미정')
        degraded=gaps.audit(portal,p,docs,[],[])
        self.assertEqual(degraded['passed'],[])
        self.assertTrue(degraded['items'][0]['existing'])

    def test_launch_topics(self):
        for sector,topics in gaps.SECTORS.items():
            p=dict(sector=sector,rules=[])
            report=gaps.audit(portal,p,[],[],[])
            self.assertEqual([x['topic'] for x in report['items']],topics)
        p=dict(sector='여행사',rules=[['잔금','여행 잔금은 출발 전날까지입니다.']])
        self.assertEqual([x['topic'] for x in gaps.audit(portal,p,[],[],[])['passed']],['잔금'])
        self.assertTrue(gaps.sufficient('영업시간','오전 아홉 시부터 오후 여섯 시까지입니다.'))
        self.assertTrue(gaps.sufficient('계약금','여행 요금의 10%입니다.'))
        self.assertFalse(gaps.sufficient('영업시간','연중무휴입니다.'))
