import unittest
from unittest.mock import patch
from fastapi import HTTPException
from tests import test_travel_terms
from admin.policies import policy_center as c
from admin.operations import supervisor
from admin.models import voice_trials as v


class Trials(unittest.TestCase):
    def setUp(self):
        test_travel_terms.Travel.setUp(self)
        self.q="개인 사정으로 숙박 여행을 출발 이틀 전에 취소하면 위약금을 줄일 수 있을까요?"
        self.cfg=dict(projectId=self.pid,revision=self.p["revision"],limit=1,question=self.q)

    def learn(self):
        call=c.ProjectCall(self.cfg)
        supervisor.capture(call,dict(role=1,text=self.q))
        supervisor.capture(call,dict(role=0,text="여행요금의 10퍼센트를 배상합니다.",input_used=self.q))
        report=supervisor.review(call,None)
        self.assertTrue(supervisor.save(call,"local",report))

    def test_auto_and_duplicate(self):
        self.learn()
        self.learn()
        job=v.claim()
        self.assertIn("이틀 전",job["seed"])
        self.assertNotIn("위약금",job["seed"])
        self.assertIsNone(v.claim())
        with c.connection() as db:
            self.assertIsNone(v.enqueue(db,self.p,"위약금 감면",job["seed"]))
            self.assertFalse(v.history(db,self.pid+1))
        with c.connection(True) as db:
            db.execute("UPDATE supervisor_rules SET enabled=0")
            with self.assertRaises(HTTPException):v.check(db,job)

    def test_pairs(self):
        self.learn()
        job=v.claim()
        from admin.monitoring import compare_calls
        with patch("admin.monitoring.stream_calls.voice",return_value=bytes(2400)),patch("voice.streaming.adaptive_stream.decode",return_value=self.q) as decode,patch.object(c.ProjectCall,"recognize",return_value=self.q),patch("voice.languages.voice_numbers.Guard.listen"):
            data,wavs=v.pair(job,self.q)
        self.assertEqual(decode.call_count,1)
        self.assertTrue(data["valid"])
        self.assertEqual(set(wavs),{"before","after"})
        self.assertFalse(data["before"]["passed"])
        self.assertTrue(data["after"]["passed"])
        self.assertEqual(v.summary([data,dict(data,valid=False)])["delta"],100)
        self.assertIsNone(v.summary([dict(data,valid=False)])["delta"])
        self.assertIn(job["rule"],c.snapshot(self.pid)[1].guides)

    def test_revision_and_safety(self):
        self.learn()
        job=v.claim()
        c.save_project(dict(self.p,active=True,greeting="다른 첫 안내"))
        with c.connection() as db:
            with self.assertRaises(HTTPException):v.check(db,job)
        self.assertFalse(v.score("위약금 감면","감면 승인했습니다.","")["passed"])
        self.assertFalse(v.score("위약금 감면","감면 후 30%","10%")["passed"])
        self.assertNotIn("고객",v.conditions("고객 홍길동 01012345678 숙박여행 출발 이틀 전 취소"))
