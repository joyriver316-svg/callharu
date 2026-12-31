import json
import socket
import time
import struct
import unittest
import uuid
from unittest.mock import patch
from urllib.request import Request,urlopen
from tests import test_customer_calls as base
from core.calls import call_privacy as privacy
from admin.policies import policy_center as c

class Phone(unittest.TestCase):
    setUp=base.Operations.setUp
    req=base.Operations.req
    upload=base.Operations.upload

    def configure(self,port=0,days=30,status=200,confirm=True):
        path=self.root+'/settings'
        previous=self.req(path,cookie=self.owner)
        return self.req(path,dict(port=port,days=days,company=previous['company'],previousDays=previous['days'],
                                  previousPort=previous['port'],confirm=confirm),self.owner,status)

    def test_archive(self):
        cid=self.upload()
        self.configure(days=0,confirm=False,status=422)
        self.configure(days=1)
        path=self.root+'/'+str(cid)
        with c.connection(True) as db:db.execute("UPDATE recording_info SET received=received-86401")
        self.req(path+'/audio',cookie=self.owner,status=404)
        self.configure(days=0)
        self.assertFalse(self.req(path,cookie=self.owner)['recording']['available'])
        with c.connection() as db:self.assertEqual(db.execute('SELECT count(*) FROM customer_audio').fetchone()[0],0)

    def test_privacy(self):
        for text in ['제 이름은 김철수입니다','전화번호는 공일공 일이삼사 오육칠팔','900101-1234567','123가4567','abc12@test.kr','서울특별시 서초구 서초대로 12','010 1234 5678']:
            self.assertNotEqual(text,privacy.mask(text))
        for phrase in ['이 통화는 녹음되고 상담 기록으로 저장됩니다.', '고객님 안녕하세요.']:
            self.assertEqual(phrase,privacy.mask(phrase))
        self.assertEqual('출발 2일 전 30% 환불',privacy.mask('출발 2일 전 30% 환불'))
        safe,pcm,n=privacy.protect([dict(at=0,text="안녕하세요"),dict(at=1,text="010-1234-5678")],b'a'*96000)
        self.assertEqual(n,1)
        self.assertEqual(pcm[48000:],bytes(48000))
        self.assertEqual(pcm[:24000],b'a'*24000)

    def exchange(self,port,source,real=False):
        def frame(k,data):return struct.pack("!BH",k,len(data))+data
        with socket.create_connection(('127.0.0.1',port),timeout=60) as sock:
            sock.sendall(frame(1,uuid.uuid4().bytes))
            fp=sock.makefile('rb')
            def receive():
                kind,size=struct.unpack('!BH',fp.read(3))
                self.assertEqual(kind,16)
                return fp.read(size)
            first=receive()
            if real:
                sock.settimeout(.6)
                try:
                    while sock.recv(4096):pass
                except socket.timeout:pass
                sock.settimeout(80)
            else:time.sleep(.12)
            for i in range(0,len(source),320):
                sock.sendall(frame(16,source[i:i+320]))
            sock.sendall(frame(16,bytes(320))*48)
            self.assertTrue(receive())
            if real:time.sleep(.5)
            sock.sendall(frame(0,b''))
            fp.close()
        for _ in range(60):
            d=self.req(self.root,cookie=self.owner)
            if d['items']:return self.req(self.root+'/1',cookie=self.owner)
            time.sleep(.1)
        self.fail("no inbound call")

    def test_socket(self):
        import math
        with socket.socket() as sock:
            for port in range(26450,26500):
                try:sock.bind(('127.0.0.1',port));break
                except OSError:continue
        self.assertTrue(self.configure(port)['listening'])
        def answer(call,pcm,row):
            row['text']='제 연락처는 010-1234-5678입니다'
            return '확인하겠습니다.'
        tone=b''.join(struct.pack('<h',int(10000*math.sin(i*.31))) for i in range(9600))
        with patch('phone.inbound.inbound_phone.synth',return_value=tone[:960]),patch('phone.inbound.inbound_phone.respond',answer):
            d=self.exchange(port,tone)
        self.assertEqual(d['origin'],'수신 전화')
        self.assertNotIn('1234',json.dumps(d,ensure_ascii=False))
        self.assertEqual(d['recording']['muted'],1)
        self.assertTrue(d['recording']['available'])
        self.assertFalse(self.configure(0)['listening'])
        self.configure(200,status=422)

    def test_multi_and_transfer(self):
        import contextlib
        with socket.socket() as test:
            for port in range(27800,27900):
                try:test.bind(('127.0.0.1',port));break
                except OSError:continue
        path=self.root+'/settings'
        cfg=self.req(path,cookie=self.owner)
        data=dict(company=cfg["company"],days=30,previousDays=30,previousPort=0,port=port,
                  line=dict(cfg['line'],extension="7002",capacity=3,target="812"))
        self.req(path,dict(data,line=dict(data['line'],target="812&Local/9")),self.owner,422)
        self.req(path,data,self.owner)
        def agi(key,cmd):
            with socket.create_connection(("127.0.0.1",port),timeout=4) as sock:
                sock.sendall(f"agi_network: yes\nagi_network_script: transfer\nagi_arg_1: {key}\nagi_arg_2: {cmd}\n\n".encode())
                answer=sock.recv(512)
                if answer:
                    sock.sendall(b"200 result=1\n")
                    self.assertFalse(sock.recv(1))
                return answer
        def read(s):
            while True:
                kind,n=struct.unpack("!BH",s.read(3))
                if not kind:return
                self.assertEqual(kind,16)
                s.read(n)
        keys=[uuid.uuid4() for _ in range(4)]
        with patch("phone.inbound.inbound_phone.synth",return_value=bytes(640)),contextlib.ExitStack() as stack:
            streams=[]
            for i,key in enumerate(keys):
                sock=stack.enter_context(socket.create_connection(("127.0.0.1",port),timeout=8))
                sock.sendall(b"\x01\x00\x10"+key.bytes)
                fp=stack.enter_context(sock.makefile("rb"))
                if i==3:
                    read(fp)
                    break
                self.assertEqual(len(fp.read(646)),646)
                streams.append((sock,fp))
            self.assertEqual(self.req(path,cookie=self.owner)["activeCalls"],3)
            for sock,fp in streams:sock.sendall(b"\x03\x00\x010")
            for sock,fp in streams:read(fp)
        for key,result in zip(keys,['ANSWER','BUSY','NOANSWER','CANCEL']):
            self.assertEqual(agi(key,"route"),b"SET VARIABLE CG_STAFF PJSIP/812\n")
            self.assertFalse(agi(key,"route"))
            self.assertFalse(agi(key,result))
            self.assertFalse(agi(key,"CANCEL"))
        self.assertFalse(agi(uuid.uuid4(),'route'))
        calls=self.req(self.root+"?status=pending",cookie=self.owner)
        self.assertEqual(calls['total'],4)
        states=[self.req(self.root+"/"+str(r["id"]),cookie=self.owner)['transfer'] for r in calls['items']]
        self.assertEqual({d['status'] for d in states},{"담당자 응답","통화 중","무응답","연결 전 종료"})
        self.assertEqual(sum(d['reason']=="동시 상담 한도" for d in states),1)

    def test_decisions(self):
        from types import SimpleNamespace
        from phone.handoff.phone_handoff import decision
        call=SimpleNamespace(result="",plan="",confirming=False,numbers=SimpleNamespace(pending=False),evidence=[])
        self.assertTrue(decision("직원과 통화하고 싶어요","",call,0))
        self.assertFalse(decision("직원 연결하지 마세요","",call,0))
        self.assertTrue(decision("이건 어떻게 하나요","담당 직원의 확인이 필요합니다.",call,0))
        self.assertFalse(decision("[미인식]","",call,1))
        self.assertTrue(decision("[미인식]","",call,2))
        self.assertFalse(decision("폭설로 취소됐어요","출발일이 언제인가요?",call,0))
