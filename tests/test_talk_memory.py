import json
import os
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from phone.inbound import talk_calls, talk_memory
from tests import test_members


class Memory(unittest.TestCase):
    def setUp(self):
        test_members.Members.setUp(self)
        self.phone='01000008012'
        self.shops={'9801':dict(project=41,name='하루헤어 강남점',demo=True),
                    '9802':dict(project=42,name='소담 한식당',demo=True),
                    '9805':dict(project=45,name='미소의원',demo=True)}
        for mock in (patch.dict(os.environ,CALLHARU_ENV='dev',CG_DB_NAME='callharu_dev',
                                CALLHARU_CODE_TEST='1',CALLHARU_BOOKING_KEY=Fernet.generate_key().decode()),
                     patch.object(talk_calls,'directory',return_value=self.shops)):
            mock.start()
            self.addCleanup(mock.stop)

    def api(self,op,status=200,code='9801',**kw):
        result,body=self.web('POST','/api/talk/phone',dict(action='memory',op=op,code=code,**kw))
        self.assertEqual(result,status,body)
        return body

    def verify(self,phone=None,**kw):
        phone=phone or self.phone
        otp=self.api('send',phone=phone)['code']
        return self.api('verify',phone=phone,otp=otp,**kw)

    def turn(self,token,text):
        return talk_memory.turn(test_members.p,dict(memory=token),self.shops['9801'],'9801',text)

    def test_inactivity_resume_and_expiry(self):
        token=self.verify(topics=['price'])['memory']
        _,reply=self.turn(token,'김테스트 010-0000-8012 영업시간 문의')
        token=reply['memory']
        self.clock+=30*talk_memory.DAY-1
        recent=self.api('inspect',memory=token)
        self.assertEqual(recent['topics'],['가격','영업시간'])
        self.assertEqual(recent['masked'],'010-****-**12')
        self.assertNotIn('김테스트',json.dumps(recent,ensure_ascii=False))
        self.clock+=1
        self.assertEqual(self.api('inspect',memory=token),dict(locked=True))
        self.assertEqual(self.turn(token,'다시 알려줘')[0],'다시 알려줘')
        self.verify(phone='01000008013',memory=token,status=403)
        preview=self.verify(memory=token)
        self.assertEqual(preview['age'],30)
        self.assertEqual(self.api('inspect',memory=token),dict(locked=True))
        question,reply=self.turn(preview['memory'],'다시 알려줘')
        self.assertIn('영업시간',question)
        self.assertEqual(self.api('inspect',memory=reply['memory'])['age'],0)
        self.clock+=300
        self.assertNotIn('memory',self.turn(preview['memory'],'다시 알려줘')[1])
        self.clock+=60*talk_memory.DAY
        self.assertEqual(self.verify(memory=token)['age'],90)
        self.clock+=90*talk_memory.DAY
        self.assertEqual(self.api('inspect',memory=token),dict(expired=True))

    def test_scope_consent_and_codes(self):
        self.api('send',phone=self.phone,code='9805',status=403)
        self.verify(topics=['01000001234'],status=422)
        token=self.verify(topics=['booking'])['memory']
        aged=self.api('simulate',memory=token)['memory']
        self.assertEqual(self.api('inspect',memory=aged),{'locked':True})
        self.assertEqual(self.verify(memory=aged)['questions'],['예약 가능한가요?'])
        with patch.dict(os.environ,CALLHARU_CODE_TEST='0'):
            self.api('simulate',memory=token,status=403)
        self.assertEqual(self.api('inspect',memory=token,code='9802'),dict(expired=True))
        self.assertEqual(self.api('inspect',memory='invalid'),dict(expired=True))
        otp=self.web.member('code',phone=self.phone)[1]['code']
        self.api('verify',phone=self.phone,otp=otp,status=422)
        with patch.dict(os.environ,CALLHARU_ENV='prod'):
            self.api('inspect',memory=token,status=422)
