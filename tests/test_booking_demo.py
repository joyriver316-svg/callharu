"""Local demo calendar regression tests. No access to real applications."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from app.bookings import booking_demo as demo
from app import callharu_portal as portal


class CalendarDemoTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher=patch.multiple(portal,ROOT=Path(tmp.name),DB=None,ADMIN=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        demo.setup()
        result=demo.signup(dict(shop='체험',sector='여행사',contact='테스트',phone='01000000000',
                                needs=[portal.NEEDS[0]],volume=portal.VOLUME[0],consent=True))
        self.token=dict(token=result['appointment'])
        book=next(r.endpoint for r in portal.app.routes if r.path=='/api/appointment')
        view=book(self.token)
        self.day=next(d for d in list(view['slots'])[1:] if '09:00' in view['slots'][d] and '18:45' in view['slots'][d])
        saved=book(dict(self.token,version=view['version'],action='book',day=self.day,clock='09:00'))
        self.item=dict(id=result['number'],version=saved['version'],owner='demo3',day=self.day,clock='18:45')

    def test_notice_only_and_access(self):
        for action in ('testChange','testCancel'):
            demo.admin_booking(dict(self.item,action=action))
        info=demo.inbox(self.token)
        self.assertEqual(info['version'],self.item['version'])
        self.assertEqual([x['test'] for x in info['notices']],[1,1])
        with self.assertRaises(HTTPException):demo.inbox(dict(token='invalid'))

    def test_move_cancel_and_races(self):
        with self.assertRaises(HTTPException):
            demo.admin_booking(dict(self.item,action='move',clock='13:00'))
        demo.admin_booking(dict(self.item,action='move'))
        self.assertEqual(demo.state()['rows'][0]['minutes'],60)
        with self.assertRaises(HTTPException):
            demo.admin_booking(dict(self.item,action='cancel'))
        demo.admin_booking(dict(self.item,action='cancel',version=self.item['version']+1))
        self.assertEqual(demo.state()['rows'][0]['clock'],'')
        self.assertEqual([x['title'] for x in demo.inbox(self.token)['notices']],['예약 취소','예약 변경'])
