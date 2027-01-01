"""Isolated development and production stores; no external requests or credentials."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException

from admin.policies import policy_center as c
from core.consultation import quality_release as runtime
from phone.inbound import service_codes
from service.quality_release import Registry

QUESTION = '칭찬은 어디에 남길까요'
REPLY = '이용 후기는 홈페이지에서 남겨 주세요.'


def candidate():
    return dict(service='0701', sector='미용실', note='후기 안내 개선',
                rules=dict(terms=['클리닉'], answers=[dict(question=QUESTION, answer=REPLY)]),
                cases=[dict(question=QUESTION, expected='홈페이지')])


class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for m in (patch.object(c,'DB',self.root/'center'),patch.dict('os.environ',CALLHARU_RELEASE_MODE='')):
            m.start()
            self.addCleanup(m.stop)
        self.pid = c.save_project(dict(company='테스트',site='강남',category='미용실',active=True,greeting='반갑습니다'))['id']
        doc = self.upload('커트 가격은 만 원입니다.')
        c.publish(self.pid,doc,dict(active=True,selected=[0]))
        service_codes.add('0701',self.pid,'테스트')
        signer = Ed25519PrivateKey.generate()
        self.dev = Registry(self.root/'dev',True,signer=signer)
        self.prod = Registry(self.root/'prod',False,trust=signer.public_key())

    def upload(self,text):
        from docx import Document
        from io import BytesIO
        doc=Document()
        doc.add_paragraph(text)
        buf=BytesIO()
        doc.save(buf)
        return c.register(self.pid,'미용실.docx','요금',buf.getvalue())['id']

    def test_real_engine_approval_and_rollback(self):
        row = self.dev.stage(candidate(),'qa')
        self.assertTrue(row['passed'],row)
        self.assertTrue(any(r['after']==REPLY and r['before']!=REPLY for r in row['results']))
        with self.assertRaises(HTTPException):
            self.dev.export(row['id'])
        with self.assertRaises(HTTPException):
            self.prod.import_version(row,'ops')
        self.dev.activate(row['id'],'operator')
        self.assertEqual(self.dev.active(self.pid)['id'],row['id'])
        self.assertIsNone(self.prod.active(self.pid))
        self.dev.review(row['id'],'owner',True)
        signed=self.dev.export(row['id'])
        changed=copy.deepcopy(signed)
        changed['payload']['rules']['answers'][0]['answer']='변조'
        with self.assertRaises(HTTPException):
            self.prod.import_version(changed,'ops')
        self.prod.import_version(signed,'ops')
        self.assertEqual(self.prod.active(self.pid)['id'],row['id'])
        with self.assertRaises(HTTPException):
            self.prod.import_version(signed,'ops')
        self.prod.rollback(self.pid,row['id'],'ops')
        self.assertIsNone(self.prod.active(self.pid))
        with self.assertRaises(HTTPException):
            self.prod.import_version(signed,'ops')

    def test_new_calls_use_signed_version_and_only_for_current_policy(self):
        from phone.kat import kat_phone
        from phone.inbound.inbound_phone import respond
        row=self.dev.stage(candidate(),'qa')
        self.dev.review(row['id'],'owner',True)
        bundle=self.dev.export(row['id'])
        self.prod.import_version(bundle,'ops')
        with patch.object(runtime,'ROOT',self.prod.root), patch.object(runtime,'mode',return_value='prod'), \
                patch.object(runtime,'public_key',return_value=self.prod.trust):
            call=kat_phone.project(self.pid)
            self.assertEqual(call.quality_version,row['id'])
            self.assertIn('클리닉',call.boosted)
            self.assertIsNone(runtime.selected(dict(call.p,revision=call.p['revision']+1)))
            self.assertIsNone(runtime.selected(dict(call.p,company='다른 회사')))
            self.prod.rollback(self.pid,row['id'],'ops')
            self.assertEqual(respond(call,b'',{},heard=QUESTION),REPLY)
            self.assertNotEqual(respond(kat_phone.project(self.pid),b'',{},heard=QUESTION),REPLY)

    def test_policy_priority_and_stale_candidate(self):
        row=self.dev.stage(candidate(),'qa')
        doc=self.upload('드라이 가격은 이만 원입니다.')
        c.publish(self.pid,doc,dict(active=True,selected=[0]))
        with self.assertRaises(HTTPException):
            self.dev.review(row['id'],'owner',True)
        body=candidate()
        body['cases']=[]
        body['rules']['answers']=[dict(question='커트 가격',answer='무료입니다.')]
        row=self.dev.stage(body,'qa')
        self.assertFalse(row['passed'])
        self.assertNotEqual(row['results'][0]['after'],'무료입니다.')

    def test_rollback_and_rejection_restore_previous_active_version(self):
        first=self.dev.stage(candidate(),'qa')
        self.dev.activate(first['id'],'owner')
        second=self.dev.stage(candidate(),'qa')
        self.dev.activate(second['id'],'owner')
        self.dev.review(second['id'],'owner',False)
        self.assertEqual(self.dev.active(self.pid)['id'],first['id'])
        self.assertEqual(self.dev.ledger(self.pid)['events'][-1]['action'],'rollback')

    def test_validation_failures(self):
        request=dict(question='직원 연결해 주세요', expected='확인 요청으로 남기겠습니다')
        row=self.dev.stage(dict(candidate(),cases=[request]),'qa')
        self.assertEqual(row['results'][-1]['plan'],'담당자 확인 · 고객 요청')
        self.assertTrue(row['passed'])
        row = self.dev.stage(dict(candidate(),cases=[dict(question=QUESTION,expected='없어야 할 문장')]),'qa')
        self.assertFalse(row['passed'])
        with self.assertRaises(HTTPException):
            self.dev.review(row['id'],'owner',True)
        with self.assertRaises(HTTPException):
            self.dev.activate(row['id'],'ops')
        with self.assertRaises(HTTPException):
            self.prod.stage(candidate(),'ops')
        with self.assertRaises(HTTPException):
            self.dev.stage(dict(candidate(),sector='식당'),'qa')
        row = self.dev.stage(candidate(),'qa')
        self.dev.review(row['id'],'owner',False)
        with self.assertRaises(HTTPException):
            self.dev.review(row['id'],'owner',True)
        with self.assertRaises(HTTPException):
            self.dev.export(row['id'])
