import json
import unittest
from contextlib import closing
from unittest.mock import patch
from tests import test_lead_alerts
from app import callharu_portal as portal
from app.customers import lead_routing as routing
from shared.db import sqlstore


class RoutingTests(unittest.TestCase):
    def setUp(self):
        test_lead_alerts.AlertTests.setUp(self)
        path=portal.DB.with_name('accounts')
        p=patch.object(portal,'ADMIN',path)
        p.start()
        self.addCleanup(p.stop)
        with closing(sqlstore.connect(path)) as db, db:
            db.executescript("""
            CREATE TABLE accounts(id INTEGER,login TEXT,name TEXT,enabled INTEGER,admin INTEGER);
            INSERT INTO accounts VALUES(1,'a','A',1,0),(2,'b','B',1,0),(3,'c','C',0,0);
            CREATE TABLE delivery_preferences(user INTEGER,email TEXT,kakao TEXT,choices TEXT);
            INSERT INTO delivery_preferences VALUES(1,'a@example.org','01012340001','{}'),(2,'b@example.org','01012340002','{}');
            """)
        self.cfg=dict(routing.DEFAULT,active=True,hours=2,email=True,kakao=True,admin_email=True,admin_kakao=True,
                      actor='staff',template='tpl',pool={'a':['학원','여행사'],'b':['학원'],'c':['학원']})
        with portal.database(True) as db:
            db.execute('INSERT INTO routing_config VALUES(1,?)',(json.dumps(self.cfg),))
        self.now=portal.now()

    def add(self,shop,sector='학원'):
        portal.apply(dict(self.data,shop=shop,sector=sector))

    def test_workload_and_industry(self):
        for shop,sector in [('1','여행사'),('1','여행사'),('2','학원'),('3','학원'),('4','미용실')]:
            self.add(shop,sector)
        routing.scan(portal,self.now)
        with portal.database() as db:
            self.assertEqual([r[0] for r in db.execute('SELECT owner FROM leads ORDER BY id')],['a','b','a',''])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM lead_assignment').fetchone()[0],3)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM routing_jobs').fetchone()[0],6)
            self.assertEqual(routing.workload(db)['a'][0],2)

    def test_late_transfer(self):
        self.add('1')
        routing.scan(portal,self.now)
        with patch('app.customers.lead_receipts.connection',side_effect=lambda p,db,cfg,ch,address:('준비 완료',address,{})),patch.object(routing.delivery,'mail') as email,patch.object(routing.delivery,'kakao') as kakao:
            def flush(t):
                while routing.dispatch(portal,t):pass
            flush(self.now)
            self.assertEqual(email.call_args.args[0],'a@example.org')
            self.assertEqual(kakao.call_args.args[0],'01012340001')
            routing.scan(portal,self.now+7199)
            flush(self.now+7199)
            self.assertEqual(email.call_count,1)
            for _ in range(2):
                routing.scan(portal,self.now+7200)
                flush(self.now+7200)
            self.assertEqual(email.call_count,2)
            self.assertEqual(kakao.call_count,2)
            self.assertEqual(email.call_args.args[0],'notice@example.org')
            self.assertEqual(kakao.call_args.args[0],'01000000000')
            with portal.database(True) as db:
                row=db.execute('SELECT * FROM leads').fetchone()
                routing.assign(portal,db,row,'b','staff',self.now+7201)
                self.assertEqual(db.execute('SELECT uid FROM lead_assignment').fetchone()[0],2)
            flush(self.now+7201)
            self.assertEqual(email.call_args.args[0],'b@example.org')
            self.assertEqual(kakao.call_args.args[0],'01012340002')
            with portal.database(True) as db:db.execute("UPDATE leads SET stage='상담 완료'")
            routing.scan(portal,self.now+20000)
            flush(self.now+20000)
            self.assertEqual(email.call_count,3)
            with portal.database(True) as db:
                db.execute("DELETE FROM leads")
                self.assertFalse(db.execute("SELECT 1 FROM routing_jobs").fetchone())

    def test_cancel_stale(self):
        self.add('1')
        routing.scan(portal,self.now)
        with portal.database(True) as db:
            routing.assign(portal,db,db.execute('SELECT * FROM leads').fetchone(),'b','staff',self.now)
        with patch('app.customers.lead_receipts.connection',side_effect=lambda p,db,cfg,ch,address:('준비 완료',address,{})),patch.object(routing.delivery,'mail') as email,patch.object(routing.delivery,'kakao') as kakao:
            while routing.dispatch(portal,self.now):pass
            self.assertEqual(email.call_count,1)
            self.assertEqual(email.call_args.args[0],'b@example.org')
            self.assertEqual(kakao.call_count,1)

    def configure(self,**options):
        self.cfg.update(options)
        with portal.database(True) as db:
            db.execute("UPDATE routing_config SET body=?",(json.dumps(self.cfg),))

    def test_shift_capacity_queue_and_midnight(self):
        from datetime import datetime
        when=lambda x:int(datetime.fromisoformat(x).replace(tzinfo=routing.lead_follow.KST).timestamp())
        self.configure(shifts={'a':dict(routing.SHIFT,start='09:00',end='17:00',days=[0,1,2,3,4],limit=1,off=['2026-12-21'])})
        self.add('1','여행사')
        self.add('2','여행사')
        for day in ['2026-12-19T10:00','2026-12-21T10:00','2026-12-22T08:59']:
            routing.scan(portal,when(day))
            with portal.database() as db:self.assertEqual(db.execute("SELECT count(*) FROM routing_queue").fetchone()[0],2)
        routing.scan(portal,when('2026-12-22T09:00'))
        routing.scan(portal,when('2026-12-22T16:00'))
        with portal.database() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT owner FROM leads ORDER BY id")],['a',''])
        routing.scan(portal,when('2026-12-23T09:00'))
        with portal.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM leads WHERE owner='a'").fetchone()[0],2)

    def test_auto_transfer_and_no_loop(self):
        self.configure(reassign=True)
        self.add('1')
        routing.scan(portal,self.now)
        with patch('app.customers.lead_receipts.connection',side_effect=lambda p,db,cfg,ch,address:('준비 완료',address,{})),patch.object(routing.delivery,'mail') as email,patch.object(routing.delivery,'kakao') as kakao:
            routing.scan(portal,self.now+7199)
            with portal.database() as db:self.assertEqual(db.execute('SELECT owner FROM leads').fetchone()[0],'a')
            routing.scan(portal,self.now+7200)
            while routing.dispatch(portal,self.now+7200):pass
            self.assertEqual(sorted(c.args[0] for c in email.call_args_list),['a@example.org','b@example.org','notice@example.org'])
            self.assertEqual(kakao.call_count,3)
            routing.scan(portal,self.now+15000)
            with portal.database() as db:
                self.assertEqual(db.execute('SELECT owner FROM leads').fetchone()[0],'b')
                self.assertEqual(db.execute('SELECT uid FROM lead_assignment').fetchone()[0],2)
                self.assertEqual(db.execute("SELECT count(*) FROM changes").fetchone()[0],2)

    def test_shift_validation_and_night(self):
        from datetime import datetime
        shift=dict(routing.SHIFT,start='22:00',end='06:00',days=[0])
        self.cfg['shifts']=routing.parse_shifts({'a':shift},{'a'})
        self.assertEqual(routing.availability(self.cfg,'a',datetime(2026,12,22,2),{}),'배정 가능')
        self.assertNotEqual(routing.availability(self.cfg,'a',datetime(2026,12,22,6),{}),'배정 가능')
        for invalid in [dict(days=[7]),dict(off=['2026-02-30']),dict(limit=-1),dict(start='24:00')]:
            with self.assertRaises(routing.HTTPException):routing.parse_shifts({'a':dict(shift,**invalid)},{'a'})

    def test_calendar_slot_and_capacity(self):
        self.add('첫 상담')
        self.add('다음 상담')
        def book(lid,clock):
            portal.save_lead(lid,dict(owner='a',follow='2027-01-04',clock=clock,version=1),'staff',calendar=True)
        book(1,'10:30')
        with self.assertRaises(routing.HTTPException) as collision:book(2,'10:30')
        self.assertEqual(collision.exception.status_code,409)
        self.configure(shifts={'a':dict(routing.SHIFT,limit=1)})
        with self.assertRaises(routing.HTTPException) as capacity:book(2,'11:00')
        self.assertEqual(capacity.exception.status_code,409)
        with portal.database(True) as db:
            db.execute("DELETE FROM leads WHERE id=1")
            self.assertFalse(db.execute("SELECT 1 FROM lead_slots").fetchone())
        book(2,'11:00')

    def test_scheduled_messages(self):
        from app.customers import lead_appointments as ap
        with portal.database(True) as db:
            db.execute("INSERT INTO receipt_settings VALUES(1,1,1,'접수','신청','','tpl','staff')")
        s=portal.apply(dict(self.data,receipt='email',receiptEmail='guest@example.org',updates=True,both=True))
        self.assertTrue(s['appointment'])
        with portal.database(True) as db:
            db.execute("UPDATE campaign_contacts SET domain='example.org',live=1")
            db.execute("INSERT INTO appointment_config VALUES(1,?)",(json.dumps(dict(ap.DEFAULT,actor='staff',email=True,kakao=True,template='tpl')),))
        def book(ver,day):
            portal.save_lead(1,dict(owner='a',follow=day,clock='10:00',version=ver),'staff',calendar=True)
        book(1,'2027-01-03')
        book(2,'2027-01-04')
        due=ap.when('2027-01-04','09:00')
        with patch('app.customers.lead_receipts.connection',side_effect=lambda p,db,cfg,ch,address:('준비 완료',address,{})),patch.object(routing.delivery,'mail') as email,patch.object(routing.delivery,'kakao') as kakao:
            while ap.run_one(portal,due-1):pass
            self.assertEqual(email.call_count,2)
            self.assertEqual(kakao.call_count,2)
            self.assertTrue(any('https://example.org/#appointment=' in x.kwargs['receipt'][1] for x in email.call_args_list))
            while ap.run_one(portal,due):pass
            self.assertEqual(email.call_count,4)
            self.assertEqual(kakao.call_count,4)
            self.assertFalse(ap.run_one(portal,due+5))
            self.assertEqual(kakao.call_args.kwargs['schedule'][0],'2027-01-04 10:00')
        with portal.database(True) as db:
            db.execute('DELETE FROM leads')
            self.assertFalse(db.execute('SELECT 1 FROM appointment_links').fetchone())

    def test_private_link_and_decline(self):
        from datetime import datetime,timedelta
        from app.customers import lead_appointments as ap
        d=lambda n:(datetime.now(ap.KST)+timedelta(days=n)).date().isoformat()
        s=portal.apply(self.data)
        self.assertNotIn('appointment',portal.apply(self.data))
        endpoint=next(r.endpoint for r in portal.app.routes if r.path=='/api/appointment')
        decide=next(r.endpoint for r in portal.app.routes if r.path=='/api/appointment-review/{lid}')
        with self.assertRaises(routing.HTTPException):endpoint(dict(token='wrong'))
        portal.save_lead(1,dict(owner='a',follow=d(2),clock='10:00',version=1),'staff',calendar=True)
        request=dict(token=s['appointment'],version=2,day=d(3),clock='11:00',request=True)
        self.assertEqual(endpoint(request)['day'],d(2))
        with self.assertRaises(routing.HTTPException):endpoint(request)
        with patch.object(portal,'admin',return_value='staff'):
            decide(1,dict(id=1,approve=False),None)
        view=endpoint(dict(token=s['appointment']))
        self.assertEqual(view['day'],d(2))
        self.assertEqual(view['latest']['status'],'반려')
        self.assertNotIn('phone',view)
        with portal.database(True) as db:
            self.assertFalse(db.execute("SELECT 1 FROM appointment_jobs WHERE recipient='신청자'").fetchone())
            db.execute('DELETE FROM leads')
        with self.assertRaises(routing.HTTPException):endpoint(dict(token=s['appointment']))
