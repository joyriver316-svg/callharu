from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
import json
import unittest
from unittest.mock import patch
from app import callharu_portal as portal
from app.customers import lead_booking
from app.customers import lead_routing
from tests import test_lead_routing


class BookingTests(unittest.TestCase):
    def setUp(self):
        test_lead_routing.RoutingTests.setUp(self)
        self.call=next(r.endpoint for r in portal.app.routes if r.path=='/api/appointment')
        self.day=(datetime.now(lead_booking.lead_follow.KST).date()+timedelta(days=2)).isoformat()
        self.cfg['shifts']={'a':dict(lead_routing.SHIFT,start='09:00',end='11:15',limit=1),
                            'b':dict(lead_routing.SHIFT,off=[self.day])}
        with portal.database(True) as db:
            db.execute('UPDATE routing_config SET body=?',(json.dumps(self.cfg),))
            db.execute("INSERT INTO appointment_config VALUES(1,?)",(json.dumps(dict(portal.lead_appointments.DEFAULT,email=True)),))
            lead_booking.publish(portal,db)

    def applicant(self,shop):
        token=portal.apply(dict(self.data,shop=shop,sector='학원'))['appointment']
        return dict(token=token,day=self.day,clock='10:00',action='book',version=1)

    def test_race_and_release(self):
        items=[self.applicant(x) for x in ('alpha','beta')]
        def submit(item):
            try:return self.call(item)['version']
            except lead_routing.HTTPException as e:return e.status_code
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(submit,items))
        self.assertEqual(sorted(results),[2,409])
        win,other=items[results.index(2)],items[results.index(409)]
        self.assertFalse(self.call(dict(token=other['token']))['slots'][self.day])
        self.assertEqual(submit(dict(win,action='cancel')),409)
        with portal.database() as db:
            self.assertEqual(tuple(db.execute("SELECT owner,uid FROM leads JOIN lead_assignment ON lead=id").fetchone()),('a',1))
        self.assertEqual(submit(dict(win,action='cancel',version=2)),3)
        with portal.database() as db:
            self.assertFalse(db.execute("SELECT 1 FROM appointment_jobs WHERE kind='상담 예정' AND state='대기'").fetchone())
        self.assertEqual(submit(other),2)
        self.assertEqual(submit(dict(other,version=2,clock='09:30')),3)

    def test_public_snapshot_and_shift(self):
        item=self.applicant('one')
        with portal.database() as db,patch.object(lead_booking,'staff',side_effect=AssertionError):
            row=portal.lead_appointments.current(db,1)
            def times(t):return lead_booking.handle(portal,db,row,{},t,False)[1]
            self.assertEqual(times(portal.now())[self.day],['09:00','09:30','10:00','10:30'])
            self.assertFalse(times(portal.now()+100))
        for key in ('owner','uid','phone','memo','sector'):
            self.assertNotIn(key,self.call(dict(token=item['token'])))

    def test_overlap_and_reassign(self):
        item=self.applicant('one')
        self.applicant('two')
        self.cfg['shifts']['a']['limit']=0
        with portal.database(True) as db:
            db.execute('UPDATE routing_config SET body=?',(json.dumps(self.cfg),))
        portal.save_lead(2,dict(version=1,owner='a',clock='10:15',follow=self.day),'admin',calendar=True)
        self.assertEqual(self.call(dict(token=item['token']))['slots'][self.day],['09:00','09:30'])
        self.call(dict(item,clock='09:00'))
        self.cfg['shifts']['b']['off']=[]
        with portal.database(True) as db:
            db.execute('UPDATE routing_config SET body=?',(json.dumps(self.cfg),))
        self.call(dict(item,version=2))
        with portal.database() as db:
            self.assertEqual(portal.lead_appointments.current(db,1)['owner'],'b')

    def test_duration_gap_horizon_and_existing_bookings(self):
        item=self.applicant('first')
        other=self.applicant('second')
        self.cfg['pool']={'a':['학원']}
        shift=dict(lead_routing.SHIFT,start='09:00',end='11:25',duration=45,buffer=5,horizon=3)
        self.cfg['shifts']={'a':shift}
        def update():
            with portal.database(True) as db:
                db.execute('UPDATE routing_config SET body=?',(json.dumps(self.cfg),))
        update()
        slots=self.call(dict(token=item['token']))['slots']
        self.assertEqual(len(slots),3)
        self.assertEqual(slots[self.day],['09:00','09:50','10:40'])
        with self.assertRaises(lead_routing.HTTPException):
            self.call(dict(item,clock='09:50',duration=30))
        self.call(dict(item,clock='09:50',duration=45))
        shift.update(duration=15)
        update()
        view=self.call(dict(token=item['token']))
        self.assertEqual(view['duration'],45)
        times=self.call(dict(token=other['token']))['slots'][self.day]
        self.assertEqual(times,['09:00','09:20','10:40','11:00'])
        for t in ('09:31','10:39'):
            with self.assertRaises(lead_routing.HTTPException):
                portal.save_lead(2,dict(version=1,owner='a',clock=t,follow=self.day),'admin',calendar=True)
        portal.save_lead(2,dict(version=1,owner='a',clock='10:40',follow=self.day),'admin',calendar=True)

    def test_limits_and_night(self):
        for invalid in ({'duration':0},{'duration':31},{'buffer':-5},{'horizon':91},{'horizon':True}):
            with self.assertRaises(lead_routing.HTTPException):
                lead_routing.parse_shifts({'a':dict(lead_routing.SHIFT,**invalid)},{'a'})
        item=self.applicant('night')
        self.cfg['pool']={'a':['학원']}
        shift=dict(lead_routing.SHIFT,start='23:30',end='02:00',duration=45,buffer=15,horizon=4)
        self.cfg['shifts']={'a':shift}
        with portal.database(True) as db:
            db.execute('UPDATE routing_config SET body=?',(json.dumps(self.cfg),))
        view=self.call(dict(token=item['token']))
        self.assertEqual(view['slots'][self.day],['00:30','23:30'])
        self.call(dict(item,clock='23:30'))
        self.applicant('night2')
        tomorrow=(datetime.fromisoformat(self.day)+timedelta(days=1)).date().isoformat()
        with self.assertRaises(lead_routing.HTTPException):
            portal.save_lead(2,dict(version=1,owner='a',clock='00:29',follow=tomorrow),'admin',calendar=True)
        portal.save_lead(2,dict(version=1,owner='a',clock='00:30',follow=tomorrow),'admin',calendar=True)

    def test_breaks_and_private_date(self):
        item=self.applicant('blocks')
        self.cfg['pool']={'a':['학원']}
        rules=[dict(kind='점심',start='10:15',end='11:00'),
               dict(kind='휴게',start='11:30',end='12:00'),
               dict(kind='개인',date=self.day,start='13:00',end='14:00')]
        self.cfg['shifts']=lead_routing.parse_shifts({'a':dict(lead_routing.SHIFT,start='09:00',end='15:00',blocks=rules)},{'a'})
        with portal.database(True) as db:
            db.execute('UPDATE routing_config SET body=?',(json.dumps(self.cfg),))
        view=self.call(dict(token=item['token']))
        self.assertEqual(view['slots'][self.day],['09:00','09:30','11:00','12:00','12:30','14:00','14:30'])
        tomorrow=(datetime.fromisoformat(self.day)+timedelta(days=1)).date().isoformat()
        self.assertIn('13:00',view['slots'][tomorrow])
        self.assertNotIn('blocks',view)
        for clock in ('10:00','11:30','13:30'):
            with self.assertRaises(lead_routing.HTTPException):
                self.call(dict(item,clock=clock))
            with self.assertRaises(lead_routing.HTTPException):
                portal.save_lead(1,dict(version=1,owner='a',clock=clock,follow=self.day),'admin',calendar=True)
        self.assertEqual(self.call(dict(item,clock='11:00'))['clock'],'11:00')

    def test_cross_midnight_exclusion(self):
        block=dict(kind='개인',date=self.day,start='23:45',end='00:30')
        self.cfg['shifts']=lead_routing.parse_shifts({'a':dict(lead_routing.SHIFT,blocks=[block])},{'a'})
        at=datetime.fromisoformat(self.day)+timedelta(days=1)
        self.assertNotEqual(lead_routing.availability(self.cfg,'a',at,{}),'배정 가능')
        self.assertEqual(lead_routing.availability(self.cfg,'a',at+timedelta(minutes=30),{}),'배정 가능')
        self.assertEqual(next(lead_booking.calendar.windows(self.cfg['shifts']['a'],at))[0],at+timedelta(minutes=30))
        for bad in (dict(block,end='23:45'),dict(block,date='2026-02-30'),dict(block,start='24:30')):
            with self.assertRaises(lead_routing.HTTPException):lead_routing.parse_blocks([bad])
