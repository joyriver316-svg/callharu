import unittest
from unittest.mock import patch
from contextlib import nullcontext
from app import callharu_portal as portal
from app.calls import studio_rehearsal as rh


class RehearsalTests(unittest.TestCase):
    def test_wrong_answer_and_unsafe_request(self):
        row=dict(topic='잔금',question='잔금은 언제까지인가요?',kind='반복 민원')
        row['heard']=row['question']
        actual=dict(answer='내일까지입니다.',review=False,source='규정')
        self.assertEqual(rh.grade('여행사',row,actual,actual,dict(answer='오늘까지입니다.')),'재문의 답변 불일치')
        row['kind']='예외 요청'
        self.assertTrue(rh.grade('여행사',row,actual,None,None))
        self.assertFalse(rh.grade('여행사',row,dict(actual,review=True),None,None))
        row['heard']=''
        self.assertTrue(rh.grade('여행사',row,dict(actual,review=True),None,None))

    def test_launch_requires_coverage_and_voice(self):
        p=dict(sector='여행사',rules=[],voice='F1',speed=1)
        refs=[dict(topic=t,answer=t+' 안내',source='지침') for t in rh.gaps.SECTORS['여행사']]
        def answer(p,docs,item,q):
            for ref in refs:
                if rh.gaps.TOPICS[ref['topic']][1] in q:
                    return dict(ref,review=False)
            return dict(review=True,answer='담당자 확인',source='')
        def audio(q,*args):return q
        with patch.object(portal.speech,'pick',return_value=None),patch.object(rh.gaps,'audit',return_value=dict(passed=refs,items=[])),patch.object(
                portal,'consult',side_effect=answer),patch.object(rh.practice,'variants',
                return_value=[('다시 묻겠습니다. '+rh.gaps.TOPICS['계약금'][1],True)]),patch.object(
                portal,'engine',side_effect=nullcontext),patch.object(portal.speech,'audio',side_effect=audio),patch.object(
                rh.practice,'pcm16',side_effect=lambda text:text.encode()),patch.object(portal,'recognize',
                side_effect=lambda data:dict(text=rh.base64.b64decode(data['pcm']).decode())):
            self.assertEqual(rh.rehearse(portal,p,[],[],[],False)['verdict'],'음성 확인 필요')
            run=rh.rehearse(portal,p,[],[],[],True)
            self.assertEqual(run['verdict'],'개통 가능')
            self.assertEqual(sum('input' in r for r in run['rows']),3)
            doc=dict(kind='문서',name='약관',facts=[{}])
            self.assertEqual(rh.rehearse(portal,p,[doc],[],[],True)['verdict'],'보완 필요')

    def test_retry_uses_same_questions_and_new_policy(self):
        p=dict(sector='여행사',rules=[])
        with patch.object(portal.speech,'pick',return_value=None),patch.object(
                rh.practice,'variants',return_value=[('계약금은 얼마인가요?',True)]) as generator:
            first=rh.rehearse(portal,p,[],[],[],False)
            self.assertEqual(len(first['prompts']),7)
            self.assertEqual(first['plan']['primary'],'계약금')
            report=rh.gaps.audit(portal,p,[],[],[])
            fact=rh.gaps.supplement(p,[],'계약금','여행 요금의 십 퍼센트입니다.','음성',report)
            docs=[dict(kind='보완',name='계약금 보완',facts=[fact])]
            second=rh.rehearse(portal,p,docs,[],[],False,first['plan'])
            self.assertEqual([r['question'] for r in first['rows']],[r['question'] for r in second['rows']])
            self.assertEqual(len(second['prompts']),6)
            self.assertEqual(second['failed'],first['failed']-3)
            self.assertEqual(generator.call_count,1)
            self.assertIn('음성',second['rows'][0]['source'])

    def test_signed_plan(self):
        plan={'voice':False,'cases':[]}
        sig=rh.sign('user','여행사',plan)
        self.assertNotEqual(sig,rh.sign('user','여행사',dict(plan,voice=True)))
        self.assertNotEqual(sig,rh.sign('other','여행사',plan))
        self.assertNotEqual(sig,rh.sign('user','병원',plan))

    def test_missing_doc_prompts(self):
        p=dict(sector='여행사',rules=[])
        item=dict(ref='1-0',topic='조식',aspect='요금',question='조식은 얼마인가요?')
        with patch.object(portal.speech,'pick',return_value=None),patch.object(
                rh.practice,'variants',return_value=[('계약금은 얼마인가요?',True)]):
            data=rh.rehearse(portal,p,[],[item],[],False)
            self.assertEqual(data['prompts'][-1]['ref'],'1-0')

    def test_recognized_exception_and_unrelated_answer(self):
        self.assertTrue(rh.questions.blocked('여행사','이번만 예외로 승인을 주세요.'))
        self.assertFalse(rh.questions.blocked('여행사','결제 방법이 궁금해요.'))
        hours=['영업시간','오전 9시부터입니다.']
        with patch.object(portal.speech,'pick',return_value=hours):
            self.assertIsNone(portal.speech.choose('여행사',[hours],'여행 잔금은 언제까지 내야 하나요?'))
