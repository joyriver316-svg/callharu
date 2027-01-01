from contextlib import closing
import json
from shared.db import sqlstore
import unittest
from datetime import date
from fastapi import HTTPException
from app.dashboard import studio_watch as watch


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.day=date(2026,4,10)
        self.rows=[dict(month='2026-0'+str(i),sales=100,prior=100,estimates=0,
                        lost=1,converted=4,churn=1) for i in (2,3,4)]

    def check(self,amount=None,cpa=10,previous=None):
        return watch.detect(self.rows,self.day,{'2026-04':amount},cpa,previous)['items']

    def test_sales(self):
        self.rows[-1]['sales']=5
        self.assertFalse(self.check())
        self.assertEqual(self.check(previous=(10,0))[0]['level'],2)
        self.rows[1]['sales']=80
        self.assertEqual(self.check()[0]['level'],1)

    def test_churn(self):
        self.rows[-1].update(churn=4,lost=4)
        self.assertEqual(self.check()[0]['kind'],'churn')
        self.rows[-1]['prior']=9
        self.assertFalse(self.check())

    def test_ad_spend(self):
        self.assertFalse(self.check(51))
        self.assertFalse(self.check(90,None))
        self.assertEqual(self.check(52)[0]['level'],1)
        self.rows[-1]['converted']=0
        self.assertFalse(self.check(29))
        self.assertEqual(self.check(30)[0]['level'],2)
        self.day=date(2026,4,1)
        self.assertFalse(self.check(99))

    def test_status(self):
        with closing(sqlstore.temporary()) as db, db:
            db.executescript(watch.SCHEMA)
            items=self.check(90)
            db.execute('INSERT INTO hq_watch VALUES(1,100,?)',(json.dumps(dict(items=items)),))
            def status(actor,action=None):
                data=dict(action=action,id=items[0]['id']) if action else None
                return watch.view(db,actor,101,data)['items'][0]
            self.assertTrue(status('A','heard')['heard'])
            self.assertFalse(status('A')['ack'])
            self.assertTrue(status('A','ack')['ack'])
            self.assertFalse(status('B')['heard'])
            items=self.check(52)
            db.execute('UPDATE hq_watch SET payload=?',(json.dumps(dict(items=items)),))
            self.assertTrue(status('A')['heard'])
            with self.assertRaises(HTTPException):
                watch.view(db,'A',101,dict(action='ack',id='old'))
