import json
import secrets
import time
import unittest
from unittest.mock import patch
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed
from admin.monitoring import live_monitor as monitor
from admin.policies import policy_speech
from admin.operations import supervisor
from tests import test_customer_calls


class Controls(unittest.TestCase):
    req=test_customer_calls.Operations.req
    setUp=test_customer_calls.Operations.setUp

    def test_join(self):
        packets=[]
        modes=[]
        rows=[]
        class Endpoint:
            def operator_available(self):return True
            async def operator_mode(self,on):modes.append(on)
            async def operator_voice(self,pcm):
                packets.append(pcm)
                await room.route(1,pcm)
            def operator_record(self,role,pcm,uid):
                row=dict(role=role,operator=uid)
                rows.append(row)
                return row
        room=monitor.Room(1,"고객 상담",Endpoint())
        self.addCleanup(monitor.rooms.pop,room.id,None)
        room.ready=True
        room.exchange("010-1234-5678 너무 답답해요","네")
        alerts="/project-monitor/alerts"
        first=self.req(alerts,cookie=self.owner)
        self.assertEqual(first[0]["kind"],"불만 급증")
        self.assertNotIn("1234",first[0]["reason"])
        self.assertEqual(first,self.req(alerts,cookie=self.owner))
        room.exchange("아직 해결이 안됐어요. 담당자 연결해 주세요","네")
        raised=self.req(alerts,cookie=self.owner)[0]
        self.assertEqual(raised["kind"],"연결 필요")
        self.assertNotEqual(first[0]["key"],raised["key"])
        result=self.req("/project-options/1/live",cookie=self.owner)
        self.assertNotIn("1234-5678",str(result))
        self.assertTrue(result[0]["review"]["active"])
        self.assertTrue(result[0]["rising"])
        self.assertEqual(self.req("/project-options/2/live",cookie=self.owner),[])
        new=dict(login="helper",name="담당",password=secrets.token_urlsafe(16))
        self.req("/policy-auth/accounts",new,self.owner)
        auth=self.req("/policy-auth/login",new)
        self.req("/project-options/1/members",dict(user=2,role="editor"),self.owner)
        self.req("/project-options/1/live",cookie=auth,status=403)
        self.assertEqual(self.req(alerts,cookie=auth),[])
        previous="/project-options/1/live/"+room.id+"/previous"
        self.req(previous,{"id":1},self.owner,status=403)
        cid=test_customer_calls.Operations.upload(self)
        def socket(cookie):
            return connect(self.url.replace("http","ws")+"/operator/1/"+room.id,origin=self.url,
                           additional_headers={"Cookie":cookie},close_timeout=2)
        with socket(auth) as denied,self.assertRaises(ConnectionClosed):
            denied.recv(timeout=2)
        with patch("voice.streaming.adaptive_stream.decode",return_value="안녕하세요"):
            with socket(self.owner) as ws:
                self.assertEqual(json.loads(ws.recv(timeout=2))["type"],"joined")
                self.req(previous,{"id":cid+100},self.owner,status=404)
                self.req(previous,{"id":cid},auth,status=403)
                self.req(previous,{"id":cid},self.owner)
                self.assertIn(f"C-{cid}",room.coach.data["previous"]["label"])
                self.req(previous,{"id":0},self.owner)
                self.assertIsNone(room.coach.data["previous"])
                with socket(self.owner) as second,self.assertRaises(ConnectionClosed):
                    second.recv(timeout=2)
                pcm=b"\x01\x02"*480
                view=room.view()
                reply=view["coach"]["reply"]
                ws.send("card:"+view["card"])
                room.coach.data["reply"]="새 추천"
                ws.send(pcm)
                self.assertEqual(ws.recv(timeout=2),pcm)
                ws.send("commit")
            for _ in range(80):
                if not room.peer and not room.tasks:break
                time.sleep(.02)
        self.assertEqual(self.req(alerts,cookie=self.owner),[])
        self.assertEqual(packets,[pcm])
        self.assertEqual(modes,[True,False])
        self.assertFalse(room.tracker.active)
        self.assertEqual(len(rows),2)
        self.assertEqual(next(r for r in rows if not r["role"])["coaching"]["reply"],reply)

    def test_context(self):
        typo="전근무납부이를연장할수있나요"
        fixed=policy_speech.spoken_korean(typo)
        self.assertEqual(fixed.replace(" ",""),"잔금납부일을연장할수있나요")
        self.assertIn("납부일을",policy_speech.heard_advisor("원하시는납부를정해담당직원에게","잔금 납부일"))
        self.assertEqual(policy_speech.spoken_korean("전근무지"),"전근무지")
        a="어렵습니다. 직원에게 문의해 주세요."
        b="알 수 없습니다. 직원에게 문의해 주세요."
        self.assertTrue(supervisor.separate_referrals(fixed,a,"나눠 낼 수 있을까요?",b))
        self.assertFalse(supervisor.separate_referrals(fixed,a,fixed,b))
        self.assertFalse(supervisor.separate_referrals(fixed,a,"분할 가능한가요?","가능합니다."))
