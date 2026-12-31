import sqlite3
import unittest
from app import callharu_portal as portal
from app.reports import studio_conversion as cv
from app.dashboard import studio_impact as impact
from tests import test_studio_activation as activation


class Impact(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(portal.SCHEMA)
        self.ts = 19000*impact.DAY + 3600

    def send(self, uid, offset=0, label='A', action='policy'):
        impact.record(self.db,uid,str(offset),self.ts+offset,dict(action=action),label)

    def stats(self, days=8):
        return impact.report(self.db,self.ts+days*impact.DAY,30)

    def test_attribution(self):
        self.send(1)
        self.send(1)
        cv.mark(self.db,1,'visit',self.ts+5)
        cv.mark(self.db,1,'visit',self.ts+10*impact.DAY)
        cv.mark(self.db,1,'open',self.ts+impact.WINDOW)
        cv.mark(self.db,1,'paid',self.ts+impact.WINDOW+1)
        self.assertEqual(self.stats(6)['pending'],1)
        self.assertEqual(self.stats(6)['size'],0)
        self.assertEqual(self.stats(11)['metrics'],[[1,1],[0,1],[1,1],[0,1]])
        self.assertEqual(self.stats(31)['size'],0)

    def test_latest_and_prior_milestones(self):
        self.send(1)
        cv.mark(self.db,1,'policy',self.ts+100)
        cv.mark(self.db,1,'open',self.ts+200)
        self.send(1,9*impact.DAY,'B','usage')
        cv.mark(self.db,1,'open',self.ts+10*impact.DAY)
        self.assertEqual(self.stats(10)['metrics'][1],[1,1])
        self.assertEqual(self.stats(17)['metrics'],[[0,1],[0,0],[0,0],[0,1]])
        self.assertEqual(self.stats(17)['total'],2)
        self.assertEqual(self.stats(17)['size'],1)

    def test_confidence_and_time(self):
        for n in range(20):
            self.send(n,0 if n<10 else 14400,'A' if n<10 else 'B')
            if n<10:cv.mark(self.db,n,'visit',self.ts+3600)
            if n==18:self.assertIsNone(self.stats()['groups'][0]['copy']['winners'][0])
        group=self.stats()['groups'][0]
        for key,label in [('copy','A'),('time','10–14시')]:
            data=group[key]
            self.assertEqual(data['options'][data['winners'][0]]['label'],label)
            self.assertIsNone(data['winners'][3])
        for n in range(10,20):cv.mark(self.db,n,'visit',self.ts+20000)
        self.assertIsNone(self.stats()['groups'][0]['copy']['winners'][0])


class Delivery(unittest.TestCase):
    setUp = activation.ActivationTests.setUp
    register = activation.ActivationTests.register
    save = activation.ActivationTests.save
    tick = activation.ActivationTests.tick
    def test_two_channels_single_result(self):
        self.register()
        self.ts+=7*impact.DAY
        self.tick()
        self.assertEqual(impact.report(self.db,self.ts,30)['total'],1)
        self.ts+=3600
        self.client.post('/api/activation')
        self.ts+=impact.WINDOW
        self.assertEqual(impact.report(self.db,self.ts,30)['metrics'][0],[1,1])

    def test_no_result_on_failure(self):
        self.register()
        self.ts+=7*impact.DAY
        self.delivery.mail.side_effect=RuntimeError()
        self.delivery.kakao.side_effect=RuntimeError()
        self.tick()
        self.assertEqual(impact.report(self.db,self.ts,30)['total'],0)

    def test_recovery_at_next_consent_cycle_only(self):
        self.register()
        self.ts += impact.WINDOW
        self.tick()
        self.ts += impact.WINDOW
        self.tick()
        self.delivery.mail.assert_called_once()
        home = self.client.post('/api/activation').json()
        title, hint = impact.RECOVERY['policy']
        self.assertEqual(home['guide']['title'], title)
        self.assertIn(hint, home['preview'])
        self.ts += impact.WINDOW
        self.tick()
        self.tick()
        self.assertEqual(self.delivery.mail.call_count, 2)
        self.assertIn(title, self.delivery.mail.call_args.kwargs['receipt'][1])
        self.assertIn(hint, self.delivery.kakao.call_args.args[2])
        self.ts += impact.WINDOW
        self.assertEqual(impact.strategy(self.db,self.ts)['policy']['recovery'], 1)
        self.assertFalse(impact.recovery(self.db,1,home['guide'],self.ts))

    def test_progress_cancels_recovery(self):
        self.register()
        self.ts += impact.WINDOW
        self.tick()
        cv.mark(self.db,1,'test',self.ts+100)
        self.ts += impact.WINDOW
        self.assertFalse(impact.recovery(self.db,1,dict(action='policy'),self.ts))

    def test_weighting_and_expiration(self):
        guide = dict(action='policy',title='첫 상담 정책을 등록하세요')
        start = self.ts - 10*impact.DAY
        alternate = impact.ALTERNATES['policy']
        for i in range(20):
            sent = start + (14400 if i>=10 else 0)
            impact.record(self.db,i+100,'p',sent,guide,alternate if i>=10 else guide['title'])
            if i>=10:
                cv.mark(self.db,i+100,'paid',sent+10)
        plans = impact.strategy(self.db,self.ts)
        self.assertEqual(plans['policy']['copy']['best'],'대안형')
        self.assertEqual(plans['policy']['time']['best'],impact.SLOTS[1])
        picks = [impact.choose(i,guide,plans) for i in range(5000)]
        for n in (sum(h==alternate for h,_ in picks),sum(s for _,s in picks)):
            self.assertTrue(3750<n<4250)
        self.assertFalse(impact.strategy(self.db,self.ts+91*impact.DAY))
        self.register()
        self.ts += impact.WINDOW
        self.tick()
        self.assertFalse(self.delivery.mock_calls)
        self.ts += 14400
        self.tick()
        self.delivery.mail.assert_called_once()
        # This owner remains in the copy holdout but moves to the later time.
        expected,slot=impact.choose(1,guide,plans)
        self.assertEqual(slot,1)
        self.assertIn(expected,self.delivery.mail.call_args.kwargs['receipt'][1])

    def test_no_optimization_from_visits_alone(self):
        for i in range(20):
            sent = self.ts - 10*impact.DAY + (14400 if i>=10 else 0)
            impact.record(self.db,i,'a',sent,dict(action='test'),impact.ALTERNATES['test'] if i>=10 else 'A')
            if i>=10:
                cv.mark(self.db,i,'visit',sent+1)
        plan = impact.strategy(self.db,self.ts)['test']
        self.assertIsNone(plan['copy']['best'])
        self.assertIsNone(plan['time']['best'])
