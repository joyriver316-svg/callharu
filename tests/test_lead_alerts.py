from contextlib import closing
from shared.db import sqlstore
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from app import callharu_portal as portal
from app.customers import lead_alerts as alerts


class AlertTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        dbfile=Path(directory.name)/'test'
        p=patch.object(portal,'DB',dbfile)
        p.start()
        self.addCleanup(p.stop)
        with portal.database() as db:
            db.executescript(portal.SCHEMA+alerts.SCHEMA)
            db.execute("INSERT INTO lead_settings VALUES(1,'staff',1,1,'template')")
            db.execute("INSERT INTO campaign_contacts VALUES(1,'테스트','info@example.org','notice@example.org','01000000000','',0)")
        self.data=dict(phone='01012345678',contact='테스트',sector='학원',shop='상호',volume=portal.VOLUME[0],
                       needs=[portal.NEEDS[0]],consent=True)

    def test_queue_and_privacy(self):
        portal.apply(self.data)
        portal.apply(self.data)
        with portal.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lead_outbox").fetchone()[0],2)
            self.assertEqual(set(alerts.public_info(db)),{'company','contact','domain','live'})
        with patch.object(alerts,'target',return_value=('준비 완료','fake',{})), \
             patch.object(alerts.delivery,'mail') as email,patch.object(alerts.delivery,'kakao') as kakao:
            self.assertTrue(alerts.run_one(portal))
            self.assertTrue(alerts.run_one(portal))
            self.assertFalse(alerts.run_one(portal))
            for send in (email,kakao):
                send.assert_called_once_with('fake','A-000001','사전 신청 접수',{})
        with portal.database(True) as db:
            db.execute("DELETE FROM leads")
            self.assertFalse(db.execute('SELECT 1 FROM lead_outbox').fetchone())

    def test_retry(self):
        portal.apply(self.data)
        with patch.object(alerts,'target',return_value=('준비 완료','fake',{})), \
             patch.object(alerts.delivery,'mail',side_effect=alerts.delivery.Temporary), \
             patch.object(alerts.delivery,'kakao',side_effect=ValueError):
            alerts.run_one(portal)
            alerts.run_one(portal)
        with portal.database() as db:
            self.assertEqual(dict(db.execute('SELECT channel,state FROM lead_outbox')),
                             {'email':'재시도','kakao':'발송 실패'})

    def test_receipt_failure_retry_and_privacy(self):
        from app.customers import lead_receipts as receipts
        with portal.database(True) as db:
            db.execute("INSERT INTO receipt_settings VALUES(1,1,0,'접수','신청 {접수번호}','','완료','staff')")
        data=dict(self.data,receipt='email',receiptEmail='guest@example.org')
        portal.apply(data)
        portal.apply(data)
        error=alerts.delivery.smtplib.SMTPAuthenticationError(535,b'private-test')
        with patch.object(receipts,'connection',return_value=('준비 완료','guest@example.org',{})),patch.object(alerts.delivery,'mail',side_effect=error):
            self.assertTrue(receipts.run_one(portal))
            self.assertFalse(receipts.run_one(portal))
        with portal.database() as db:
            rows=db.execute('SELECT * FROM receipts').fetchall()
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['state'],'실패')
            reason=db.execute('SELECT reason FROM receipt_history ORDER BY rowid DESC LIMIT 1').fetchone()[0]
            self.assertIn('인증 실패',reason)
            self.assertNotIn('private-test',reason)
        retry=next(r.endpoint for r in portal.app.routes if r.path=='/api/receipts/{lid}/retry')
        with patch.object(portal,'admin',return_value='staff'):
            retry(1,None)
            with self.assertRaises(alerts.HTTPException):retry(1,None)
        with patch.object(receipts,'connection',return_value=('준비 완료','guest@example.org',{})),patch.object(alerts.delivery,'mail') as sender:
            self.assertTrue(receipts.run_one(portal))
            self.assertEqual(sender.call_args.kwargs['receipt'],('접수','신청 A-000001'))
        with portal.database() as db:
            self.assertEqual(db.execute("SELECT state FROM receipts").fetchone()[0],'발송 접수')

    def test_receipt_opt_in(self):
        with self.assertRaises(alerts.HTTPException):portal.apply(dict(self.data,receipt='email'))
        with portal.database(True) as db:
            db.execute("INSERT INTO receipt_settings VALUES(1,1,1,'접수','신청 {접수번호}','tpl','완료','staff')")
        for extra in [dict(receipt='email',receiptEmail='a@example.org\\nother'),dict(receipt='kakao',phone='0212345678')]:
            with self.assertRaises(alerts.HTTPException):portal.apply(dict(self.data,**extra))
        portal.apply(self.data)
        with portal.database() as db:
            self.assertFalse(db.execute("SELECT * FROM receipts").fetchone())

    def test_receipt_upgrade(self):
        from app.customers import lead_receipts as receipts
        with closing(sqlstore.temporary()) as db, db:
            db.executescript(portal.SCHEMA+"""
              CREATE TABLE receipts(lead INTEGER PRIMARY KEY,ticket TEXT UNIQUE,channel TEXT,address TEXT,
                  subject TEXT,body TEXT,template TEXT,state TEXT,attempts INTEGER,due INTEGER);
              INSERT INTO leads(id) VALUES(1);
              INSERT INTO receipts VALUES(1,'old','email','guest@example.org','s','b','','발송 접수',1,0);
              """+alerts.SCHEMA)
            receipts.log(db,'old','발송 접수')
            db.commit()
            receipts.migrate(db)
            receipts.migrate(db)
            self.assertEqual(db.execute("SELECT state,ticket,version FROM receipts").fetchone(),('발송 접수','old',1))
            self.assertEqual(db.execute("SELECT ticket FROM receipt_history").fetchone(),('old',))
            db.execute('DELETE FROM leads')
            self.assertFalse(db.execute("SELECT 1 FROM receipt_history").fetchone())

    def test_consent_and_stale_messages(self):
        with portal.database(True) as db:
            db.execute("INSERT INTO receipt_settings VALUES(1,1,0,'접수','신청','','완료','staff')")
            for stage in ('상담 예정','상담 완료','서비스 도입 확정'):
                db.execute("INSERT INTO stage_templates VALUES(?,1,0,'{진행상태}','{접수번호}','','완료','staff')",(stage,))
        data=dict(self.data,receipt='email',receiptEmail='guest@example.org')
        portal.apply(data)
        portal.apply(dict(data,updates=True,shop='다른 상호'))
        with patch.object(portal,'admin',return_value='staff'):
            portal.update(1,None,dict(version=1,stage='상담 예정'))
            for i,stage in enumerate(('상담 예정','상담 완료','서비스 도입 확정'),1):
                portal.update(2,None,dict(version=i,stage=stage))
            with self.assertRaises(alerts.HTTPException):
                portal.update(2,None,dict(version=2,stage='상담 예정'))
        with portal.database() as db:
            self.assertEqual([tuple(r) for r in db.execute("SELECT lead,subject,state FROM receipts WHERE stage!='' ORDER BY version")],
                            [(2,'상담 예정','취소'),(2,'상담 완료','취소'),(2,'서비스 도입 확정','대기')])

    def test_due_reminders(self):
        from app.customers import lead_follow as follow
        from datetime import datetime
        now=int(datetime(2026,12,19,9,0,tzinfo=follow.KST).timestamp())
        portal.apply(self.data)
        with portal.database(True) as db:
            db.execute("INSERT INTO follow_settings VALUES(1,1,1,'09:00','tpl','staff')")
            db.execute("UPDATE leads SET stage='상담 예정',follow='2026-12-19',owner='a'")
        people={'a':dict(email='first@example.org',kakao='01012345678'),
                'b':dict(email='second@example.org',kakao='')}
        with (patch.object(follow,'accounts',return_value=people),
              patch('app.customers.lead_receipts.connection',side_effect=lambda portal,db,cfg,ch,address:('준비 완료',address,{})),
              patch.object(follow.delivery,'mail') as mail,patch.object(follow.delivery,'kakao') as kakao):
            self.assertFalse(follow.run_one(portal,now-1))
            self.assertTrue(follow.run_one(portal,now))
            self.assertTrue(follow.run_one(portal,now+1))
            self.assertFalse(follow.run_one(portal,now+2))
            self.assertEqual(mail.call_args.args[0],'first@example.org')
            kakao.assert_called_once_with('01012345678','A-000001','오늘 상담 예정',{})
            with portal.database(True) as db:
                db.execute("UPDATE leads SET owner='b',stage='상담 완료'")
            self.assertFalse(follow.run_one(portal,now+3))
            with portal.database(True) as db:
                db.execute("UPDATE leads SET stage='상담 예정'")
            self.assertTrue(follow.run_one(portal,now+4))
            self.assertEqual(mail.call_args.args[0],'second@example.org')
            self.assertFalse(follow.run_one(portal,now+5))
            self.assertFalse(follow.run_one(portal,now+86400))
            with portal.database(True) as db:
                self.assertEqual(db.execute("SELECT state FROM follow_jobs WHERE owner='b' AND channel='kakao'").fetchone()[0],'수신처 미등록')
                db.execute('DELETE FROM leads')
                self.assertFalse(db.execute('SELECT 1 FROM follow_jobs').fetchone())

    def test_dashboard_flags(self):
        from app.customers import lead_follow as follow
        check=lambda stage,day:follow.flags(dict(stage=stage,follow=day),'2026-12-19')
        self.assertTrue(check('신규 신청','')['pending'])
        self.assertTrue(check('상담 예정','2026-12-18')['overdue'])
        self.assertTrue(check('상담 예정','2026-12-19')['today'])
        self.assertFalse(check('상담 완료','2026-12-19')['today'])
        self.assertFalse(check('무료 체험','2026-12-20')['pending'])
        for stage in ['서비스 도입 확정','도입 완료']:
            self.assertTrue(check(stage,'')['converted'])
            self.assertFalse(check(stage,'2026-12-18')['overdue'])
