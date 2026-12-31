import json
import secrets
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch, ANY
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import uvicorn
from fastapi import FastAPI
from admin.policies import policy_center as c


class Accounts(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db=patch.object(c,"DB",Path(folder.name)/"test.sqlite")
        db.start()
        self.addCleanup(db.stop)
        app=FastAPI()
        c.install(app,True)
        sock=socket.socket()
        sock.bind(("127.0.0.1",0))
        self.url="http://127.0.0.1:%d"%sock.getsockname()[1]
        self.server=uvicorn.Server(uvicorn.Config(app,log_level="error"))
        t=threading.Thread(target=self.server.run,kwargs=dict(sockets=[sock]),daemon=True)
        t.start()
        def stop():
            self.server.should_exit=True
            t.join(5)
            sock.close()
        self.addCleanup(stop)
        for _ in range(100):
            if self.server.started:
                break
            time.sleep(.03)

    def req(self,path,data=None,cookie="",status=200):
        req=Request(self.url+path,None if data is None else json.dumps(data).encode(),
                    {"Cookie":cookie,"Content-Type":"application/json","X-CG-Policy":"1","Origin":self.url})
        try:
            r=urlopen(req,timeout=12)
        except HTTPError as err:
            r=err
        with r:
            body=r.read()
            self.assertEqual(r.status,status,(path,body[:150]))
            if status==429 and path=='/policy-auth/login':
                self.assertEqual(int(r.headers["Retry-After"]),json.loads(body)["retryAfter"])
                return json.loads(body)
            if status!=200:
                return
            if r.headers.get("set-cookie"):
                return r.headers["set-cookie"].split(";")[0]
            return json.loads(body)

    def test_immediate_without_approver(self):
        import io
        from docx import Document
        auth="/policy-auth/"
        root="/project-options"
        user=dict(login="author",name="담당자",password=secrets.token_urlsafe(16))
        owner=self.req(auth+"setup",user)
        self.req(root,dict(company="테스트",active=True,greeting="안녕하세요",category="주차장"),owner)
        base=root+"/1/"
        def ask(q):
            return self.req(base+"search",dict(question=q),owner)["policyText"]
        legacy=c.note(1,dict(title="기존",kind="환불",text="환불은 불가합니다."))
        note=dict(title="기본",kind="요금",text="기본 요금은 1000원입니다.")
        first=self.req(base+"notes",note,owner)
        self.assertTrue(first["applied"])
        self.assertNotIn("analysis",first)
        self.assertIn("1000원",ask("기본 요금"))
        self.assertFalse(ask("환불"))
        self.assertEqual(self.req(auth+"inbox",cookie=owner),[])
        self.req(base+"docs/"+str(first["id"])+"/submit",{},owner,410)
        second=self.req(base+"notes",dict(note,text="기본 요금은 2000원입니다."),owner)
        self.assertIn("2000원",ask("기본 요금"))
        self.assertEqual(self.req(base+"docs/"+str(first["id"]),cookie=owner)["state"],"보관")
        self.req(base+"notes",dict(text="할인은 10%입니다.",kind="할인"),owner)
        self.assertIn("10%",ask("할인"))
        doc=Document()
        doc.add_paragraph("경차 추가 요금은 500원입니다.")
        buf=io.BytesIO()
        doc.save(buf)
        from urllib.parse import urlencode
        req=Request(self.url+base+"docs?"+urlencode(dict(name="추가.docx",kind="요금")),buf.getvalue(),
                    {"Cookie":owner,"Content-Type":"application/octet-stream","X-CG-Policy":"1","Origin":self.url})
        with urlopen(req,timeout=10) as response:
            self.assertTrue(json.load(response)["applied"])
        self.assertIn("500원",ask("경차 추가요금"))
        result=self.req(base+"dictionary/propose",dict(document=second["id"],line=0,mode=2,value=["기본요금","푸른별"]),owner)
        self.assertTrue(result["applied"])
        self.assertIn("2000원",ask("푸른별"))
        self.assertEqual(self.req(auth+"inbox",cookie=owner),[])
        newuser=dict(user,login="writer")
        self.req(auth+"accounts",newuser,owner)
        writer=self.req(auth+"login",newuser)
        self.req(base+"members",dict(user=2,role="editor"),owner)
        changed=self.req(base+"docs/"+str(second["id"])+"/edit",dict(name="기본.txt",kind="요금",lines=["기본 요금은 3000원입니다."]),writer)
        self.assertTrue(changed["applied"])
        self.assertIn("3000원",ask("기본 요금"))
        proj,refs=c.snapshot(1)
        call=c.ProjectCall(dict(projectId=1,revision=proj["revision"],limit=1,question="기본 요금"))
        call.index=2
        call.heard="기본 요금"
        self.assertIn("3000원",call.generate(None))
        self.req(base+"members",dict(user=2,role="viewer"),owner)
        self.req(base+"notes",note,writer,403)
        self.req(base+"docs/"+str(legacy["id"]),dict(active=True,selected=[0]),writer,403)
        with c.connection() as db:
            self.assertFalse(db.execute("SELECT 1 FROM policy_requests").fetchone())
            self.assertFalse(db.execute("SELECT 1 FROM delivery_jobs").fetchone())

    @patch.object(c.access,"immediate",new=lambda:False)
    def test_legacy_delivery(self):
        from admin.policies import policy_delivery as delivery
        auth="/policy-auth/"
        path=auth+"notifications"
        root="/project-options"
        base=root+"/1/"
        pw=secrets.token_urlsafe(18)
        def user(name):
            return dict(login=name,name=name,password=pw)
        self.req(path,status=401)
        owner=self.req(auth+"setup",user("owner"))
        self.req(root,dict(company="기업",active=True,greeting="안녕하세요",category="주차장"),owner)
        cookies={}
        for uid,role in enumerate(["editor","approver","viewer"],2):
            self.req(auth+"accounts",user(role),owner)
            cookies[role]=self.req(auth+"login",user(role))
            self.req(base+"members",dict(user=uid,role=role),owner)
        editor,approver,viewer=cookies.values()
        pref=dict(email="test@example.com",kakao="010-0000-0000",
                  choices={"email":["승인 대기","승인 완료"],"kakao":["반려"]})
        self.req(path,dict(pref,email="bad"),editor,422)
        self.req(path,dict(pref,kakao="123"),editor,422)
        self.req(path,dict(pref,user=1),editor)
        self.assertEqual(self.req(path,cookie=owner)["email"],"")
        self.req(path,pref,approver)
        self.req(path,pref,viewer)
        def submit(title):
            d=self.req(base+"notes",dict(title=title,kind="요금",text="기본 요금은 천 원입니다."),editor)
            doc=base+"docs/"+str(d["id"])
            self.req(doc+"/submit",{},editor)
            return doc
        def history(cookie):
            return self.req(path,cookie=cookie)["history"]
        with patch.object(delivery,"ready",return_value=True),patch.object(delivery,"mail") as mail,patch.object(delivery,"kakao") as kakao:
            doc=submit("요금")
            self.assertEqual(len(history(approver)),1)
            self.assertFalse(history(editor) or history(viewer) or history(owner))
            self.assertTrue(delivery.process())
            mail.assert_called_once_with(pref["email"],"PRJ-000001 / D-1","승인 요청",ANY)
            self.req(doc+"/reject",dict(reason="비공개 사유"),approver)
            delivery.process()
            kakao.assert_called_once_with("01000000000","PRJ-000001 / D-1","반려",ANY)
            self.assertEqual(history(editor)[0]["state"],"접수 완료")
            rev=self.req(doc+"/edit",dict(lines=["첫 요금 천 원"],kind="요금",name="요금.txt"),editor)
            doc=base+"docs/"+str(rev["id"])
            self.req(doc+"/submit",{},editor)
            self.req(base+"members",dict(user=3,role="viewer"),owner)
            delivery.process()
            self.assertEqual(history(approver)[0]["state"],"취소")
            self.req(doc,dict(active=True,selected=[]),owner,422)
            self.assertEqual(len(history(editor)),1)
            self.req(doc,dict(active=True,selected=[0]),owner)
            mail.side_effect=delivery.Temporary()
            delivery.process()
            self.assertEqual(history(editor)[0]["state"],"대기")
            self.req(path,dict(pref,email="new@example.com"),editor)
            self.assertEqual(history(editor)[0]["state"],"취소")
            self.assertFalse(delivery.process())
        with patch.object(delivery,"ready",return_value=False):
            self.req(base+"members",dict(user=3,role="approver"),owner)
            submit("기타 요금")
            self.assertEqual(history(approver)[0]["state"],"서버 미설정")

    def test_providers(self):
        from admin.policies import policy_delivery as d
        from admin.models.policy_providers import protect
        self.assertEqual(protect(protect(b"hello"),True),b"hello")
        auth="/policy-auth/"
        url=auth+"providers"
        self.req(url,status=401)
        user=dict(login="owner",name="관리자",password=secrets.token_urlsafe(18))
        owner=self.req(auth+"setup",user)
        staff=dict(user,login="basic")
        self.req(auth+"accounts",staff,owner)
        other=self.req(auth+"login",staff)
        self.req(url,cookie=other,status=403)
        for suffix in ("","/send","/confirm"):
            self.req(url+suffix,{},other,403)
        self.req(auth+"notifications",dict(email="to@example.invalid",kakao="01000000000",
                  choices=dict(email=[],kakao=[])),owner)
        secret=secrets.token_urlsafe(18)
        for channel,values,func in [
           ("email",dict(SMTP_HOST="smtp.example.invalid",SMTP_PORT="465",SMTP_USER="account",
                        SMTP_FROM="from@example.invalid",SMTP_PASSWORD=secret),"mail"),
           ("kakao",dict(SOLAPI_KEY="key123",SOLAPI_SECRET=secret,SOLAPI_PF_ID="pf",SOLAPI_TEMPLATE_ID="tpl"),"kakao")]:
            body=dict(channel=channel,values=values,enabled=True)
            self.req(url,body,owner)
            info=self.req(url,cookie=owner)[channel]
            self.assertTrue(info["ready"])
            self.assertNotIn(secret,json.dumps(info))
            self.assertNotIn("key123",json.dumps(info))
            with c.connection() as db:
                raw=db.execute("SELECT config FROM provider_settings WHERE channel=?",(channel,)).fetchone()[0]
                self.assertNotIn(secret.encode(),raw)
                self.assertTrue(d.ready(channel,db))
            self.req(url,dict(body,values=info["values"]),owner)
            if channel=="email":
                self.req(url,dict(body,values=dict(info["values"],SMTP_HOST="elsewhere.invalid")),owner,422)
            send=dict(channel=channel,address=info["address"])
            with patch.object(d,func) as mock:
                self.req(url+"/send",dict(send,address="other@example.invalid"),owner,422)
                res=self.req(url+"/send",send,owner)
                self.assertEqual(res,dict(state="접수 완료"))
                self.req(url+"/send",send,owner,429)
                mock.assert_called_once()
                self.assertEqual({k:v for k,v in mock.call_args.args[3].items() if v},values)
                code=mock.call_args.args[1].split("-")[1]
                self.req(url+"/confirm",dict(channel=channel,code="bad"),owner,422)
                self.req(url+"/confirm",dict(channel=channel,code=code),owner)
                self.req(url+"/confirm",dict(channel=channel,code=code),owner,409)
                self.assertEqual(self.req(url,cookie=owner)[channel]["latest"]["state"],"수신 확인 완료")
            with c.connection(True) as db:
                db.execute("UPDATE provider_tests SET sent=0 WHERE channel=?",(channel,))
            with patch.object(d,func,side_effect=OSError(secret)):
                failed=self.req(url+"/send",send,owner)
                self.assertIn("미확인",failed["state"])
                self.assertNotIn(secret,json.dumps(failed))
            self.req(url,dict(body,enabled=False),owner)
            self.assertFalse(self.req(url,cookie=owner)[channel]["ready"])
            self.req(url+"/send",send,owner,422)
            if channel=="kakao":
                self.req(url,dict(body,values=dict(values,SOLAPI_TEMPLATE_ID="",SOLAPI_RESET_ID="authOnly")),owner)
                self.assertIn("kakao",self.req(auth+"status")["recovery"])
                self.assertFalse(self.req(url,cookie=owner)[channel]["ready"])
            self.req(url,dict(channel=channel,reset=True),owner)
            self.assertEqual(self.req(url,cookie=owner)[channel]["source"],"환경 변수")

    def test_public_host(self):
        host="callharu.test"
        def call(path,data=None,origin="https://"+host,name=host):
            # urllib forces Connection: close. On Windows an early 403 can reset
            # the socket while the POST body is still being sent. Use HTTP/1.1
            # keep-alive and consume the full response before closing it.
            from http.client import HTTPConnection
            conn=HTTPConnection(self.url.removeprefix("http://"),timeout=12)
            try:
                conn.request("GET" if data is None else "POST",path,
                             body=None if data is None else json.dumps(data).encode(),
                             headers={"Host":name,"Content-Type":"application/json","X-CG-Policy":"1","Origin":origin})
                with conn.getresponse() as r:
                    r.read()
                    return r.status,r.headers.get("set-cookie") or ""
            finally:
                conn.close()
        who=dict(login="owner",name="Owner",password="correct horse battery")
        self.assertEqual(call("/policy-auth/status")[0],403)  # no public address unless configured
        with patch.dict("os.environ",{"CG_PUBLIC_HOST":host}):
            self.assertEqual(call("/policy-auth/status")[0],200)
            self.assertEqual(call("/policy-auth/status",name="other.test")[0],403)
            # The first administrator cannot be claimed from the internet.
            self.assertEqual(call("/policy-auth/setup",who)[0],403)
            self.req("/policy-auth/setup",who)
            self.assertEqual(call("/policy-auth/login",who,origin="http://"+host)[0],403)
            self.assertEqual(call("/policy-auth/login",who,origin=self.url)[0],403)
            status,cookie=call("/policy-auth/login",who)
            self.assertEqual(status,200)
            self.assertIn("Secure",cookie)
            self.assertIn("HttpOnly",cookie)
            # The tunnel address keeps working next to the public one.
            self.assertTrue(self.req("/policy-auth/login",who))
        # Several public addresses, separated by commas.
        with patch.dict("os.environ",{"CG_PUBLIC_HOST":"first.test, "+host.upper()}):
            self.assertEqual(call("/policy-auth/status")[0],200)
            self.assertEqual(call("/policy-auth/status",name="first.test",origin="https://first.test")[0],200)
            self.assertEqual(call("/policy-auth/status",name="other.test")[0],403)

    def test_login_wait(self):
        auth="/policy-auth/"
        user=dict(login="labadmin",name="관리자",password=secrets.token_hex(2))
        owner=self.req(auth+"setup",user)
        self.req(auth+"logout",{},owner)
        for _ in range(5):
            self.req(auth+"login",dict(user,password="wrong"),status=401)
        limit=self.req(auth+"login",dict(user,password="wrong"),status=429)
        self.assertTrue(0<limit["retryAfter"]<=300)
        with c.connection(True) as db:
            db.execute("UPDATE failed SET started=started-60")
        wait=self.req(auth+"login",user,status=429)
        self.assertTrue(0<wait["retryAfter"]<=240)
        with c.connection(True) as db:
            db.execute("UPDATE failed SET started=started-241")
        self.assertTrue(self.req(auth+"login",user))

    def test_password_recovery(self):
        from admin.policies import policy_delivery as d
        from admin.policies import policy_recovery as recovery
        import os
        auth="/policy-auth/"
        start=auth+"recovery/request"
        finish=auth+"recovery/reset"
        user=dict(login="resetuser",name="관리자",password=secrets.token_urlsafe(16))
        owner=self.req(auth+"setup",user)
        pref=dict(email="to@example.invalid",kakao="01000000000",choices=dict(email=[],kakao=[]))
        def wait():
            with c.connection() as db:
                for i in range(100):
                    if sent.called:
                        return
                    time.sleep(.03)
            self.fail("delivery not scheduled")
        def expire(seconds):
            with c.connection(True) as db:
                db.execute("UPDATE password_challenges SET issued=issued-?",(seconds,))
        with patch.dict(os.environ,dict(CG_SMTP_FROM="from@example.invalid",CG_SMTP_HOST="smtp.invalid",
                CG_SOLAPI_KEY="key",CG_SOLAPI_SECRET="secret",CG_SOLAPI_PF_ID="pf",CG_SOLAPI_RESET_ID="authTemplate"),clear=False):
            self.assertEqual(self.req(auth+"status")["recovery"],["email","kakao"])
            self.req(auth+"notifications",pref,owner)
            for ch,func in (("email","mail"),("kakao","kakao")):
                args=dict(login="resetuser",channel=ch,address="attacker@example.invalid")
                with patch.object(d,func) as sent:
                    self.assertEqual(self.req(start,dict(args,login="unknown")),{"ok":True})
                    self.assertEqual(self.req(start,args),{"ok":True})
                    wait()
                    self.assertEqual(sent.call_args.args[0],pref[ch])
                    if ch=="kakao":
                        self.assertEqual(sent.call_args.args[3]["SOLAPI_TEMPLATE_ID"],"authTemplate")
                    code=sent.call_args.args[1]
                    recovery.deliver("resetuser",ch)
                    sent.assert_called_once()
                    data=dict(args,code=code,password=secrets.token_urlsafe(18))
                    self.req(finish,dict(data,password="abcd"),status=422)
                    self.req(finish,dict(data,channel="kakao" if ch=="email" else "email"),status=400)
                    self.req(finish,dict(data,code=str((int(code)+1)%1000000).zfill(6)),status=400)
                    self.req(finish,data)
                    self.req(finish,data,status=400)
                    self.req(auth+"notifications",cookie=owner,status=401)
                    self.req(auth+"login",user,status=401)
                    user["password"]=data["password"]
                    owner=self.req(auth+"login",user)
            with patch.object(d,"kakao") as sent:
                recovery.deliver("resetuser","kakao")
                data["code"]=sent.call_args.args[1]
                expire(601)
                self.req(finish,data,status=400)
                recovery.deliver("resetuser","kakao")
                data["code"]=sent.call_args.args[1]
                wrong=str((int(data["code"])+1)%1000000).zfill(6)
                for _ in range(5):
                    self.req(finish,dict(data,code=wrong),status=400)
                self.req(finish,data,status=400)
                expire(61)
                recovery.deliver("resetuser","kakao")
                data["code"]=sent.call_args.args[1]
                self.req(auth+"notifications",dict(pref,kakao="01011112222"),owner)
                self.req(finish,data,status=400)

    def test_dictionary(self):
        from admin.policies import policy_terms as t
        concepts,relations=t.dictionary_entry("기본 요금은 30분에 1,000원입니다.",{"기본요금":["최초요금"]},"요금")
        self.assertEqual(concepts["기본요금"],["최초요금"])
        self.assertEqual(relations,[["기본요금","문서 기재 내용","30분에 1,000원입니다."]])
        _,relations=t.dictionary_entry("경차 할인",{"경차":[],"할인":["감면"]},"할인")
        self.assertEqual(relations[0][1],"같은 문구에 등장")

    @patch.object(c.access,"immediate",new=lambda:False)
    def test_legacy_dictionary_workflow(self):
        auth="/policy-auth/"
        root="/project-options"
        pw=secrets.token_urlsafe(18)
        def user(name):
            return dict(login=name,name=name,password=pw)
        owner=self.req(auth+"setup",user("boss"))
        for name in ["주차장A","주차장B"]:
            self.req(root,dict(company=name,active=True,greeting="안녕하세요",category="주차장"),owner)
        base=root+"/1/"
        path=base+"dictionary"
        users={}
        for uid,role in enumerate(["editor","approver","viewer"],2):
            self.req(auth+"accounts",user(role),owner)
            users[role]=self.req(auth+"login",user(role))
            self.req(base+"members",dict(user=uid,role=role),owner)
        editor,approver,viewer=users.values()
        for pid in [1,2]:
            prefix=root+f"/{pid}/"
            key=self.req(prefix+"notes",dict(title="가격표",kind="요금",text="기본 요금은 30분에 1000원입니다."),owner)["id"]
            if pid==1:
                did=key
                self.req(base+"docs/1/submit",{},owner)
                self.req(base+"docs/1",dict(active=True,selected=[0]),approver)
            else:
                c.publish(2,key,dict(active=True,selected=[0]))
        def find(q):
            return self.req(base+"search",dict(question=q),viewer)["policyText"]
        def source():
            return self.req(path,cookie=viewer)["sources"][0]
        def decide(rid,ok=True,who=approver,status=200):
            self.req(path+f"/{rid}/decision",dict(approve=ok,reason="다시 검토"),who,status)
        args=dict(mode=2,document=did,line=0,value=["기본요금","푸른별"])
        for actor in (viewer,approver):
            self.req(path+"/propose",args,actor,403)
        self.req(path+"/propose",dict(args,document=2),editor,409)
        rid=self.req(path+"/propose",args,editor)["id"]
        self.req(path+"/propose",args,editor,409)
        decide(rid,who=editor,status=403)
        self.assertFalse(find("푸른별"))
        self.assertTrue(any(x.get("dictionary") for x in self.req(auth+"inbox",cookie=approver)))
        decide(rid,False)
        self.assertFalse(find("푸른별"))
        rid=self.req(path+"/propose",args,owner)["id"]
        decide(rid,who=owner,status=403)
        initial=c.snapshot(1)
        decide(rid)
        decide(rid,status=409)
        self.assertFalse(c.answer(*initial,"푸른별")["policyText"])
        self.assertIn("1000원",find("푸른별"))
        self.assertFalse(c.answer(*c.snapshot(2),"푸른별")["policyText"])
        p,refs=c.snapshot(1)
        call=c.ProjectCall(dict(projectId=1,revision=p["revision"],limit=2,question="푸른별"))
        call.index=2
        call.heard="푸른별"
        self.assertIn("1000원",call.generate(None))
        p["profile"]=dict(p["profile"],permissions=["할인"])
        self.assertEqual(c.answer(p,refs,"푸른별")["reason"],"안내 권한 외")
        args.update(entry="v"+str(rid),value=["기본요금","은하수"])
        update=self.req(path+"/propose",args,editor)["id"]
        self.assertIn("1000원",find("푸른별"))
        decide(update)
        self.assertFalse(find("푸른별"))
        self.assertIn("1000원",find("은하수"))
        args.update(entry="v"+str(update),value=None,delete=True)
        remove=self.req(path+"/propose",args,editor)["id"]
        self.assertIn("1000원",find("은하수"))
        decide(remove)
        self.assertFalse(find("은하수"))
        for mode,value in enumerate([["별빛패스"],["새벽권","이용 조건","30분"]]):
            item=dict(mode=mode,document=did,line=0,value=value)
            rid=self.req(path+"/propose",item,editor)["id"]
            decide(rid)
            self.assertIn("1000원",find(value[0]))
        entry=next(k for k,v in source()["items"].items() if v["value"]==["기본요금","최초요금"])
        rid=self.req(path+"/propose",dict(mode=2,document=did,line=0,entry=entry,delete=True),editor)["id"]
        self.assertIn("1000원",find("최초요금"))
        decide(rid)
        self.assertFalse(find("최초요금"))
        self.assertIn("1000원",find("기본 요금"))
        self.assertNotIn(entry,source()["items"])
        rid=self.req(path+"/propose",dict(mode=0,document=did,line=0,value=["오전권"]),editor)["id"]
        self.req(base+"docs/1",dict(active=False),approver)
        decide(rid,status=409)
        self.assertFalse(find("별빛패스"))

    def test_short_setup(self):
        auth="/policy-auth/"
        user=dict(login="admin",name="관리자",password="123")
        self.req(auth+"setup",user,status=422)
        user["password"]="1234"
        owner=self.req(auth+"setup",user)
        self.req(auth+"logout",{},owner)
        owner=self.req(auth+"login",user)
        self.req(auth+"accounts",dict(user,login="staff"),owner,422)

    @patch.object(c.access,"immediate",new=lambda:False)
    def test_legacy_workflow(self):
        auth="/policy-auth/"
        root="/project-options"
        pw=secrets.token_urlsafe(20)
        def user(login):
            return dict(login=login,name=login,password=pw)
        self.req(root,status=401)
        owner=self.req(auth+"setup",user("admin"))
        self.req(auth+"setup",user("dup"),status=409)
        cookies={}
        for role in ("editor","approver","viewer"):
            u=self.req(auth+"accounts",user(role),owner)
            cookies[role]=self.req(auth+"login",user(role))
        for name in ("하나","둘"):
            self.req(root,dict(company=name,active=True,greeting="안녕하세요",category="주차장"),owner)
        one=root+"/1/"
        edit=cookies["editor"]
        approve=cookies["approver"]
        for uid,role in enumerate(cookies,2):
            self.req(one+"members",dict(user=uid,role=role),owner)
        self.req(root+"/2/docs",cookie=edit,status=403)
        self.req(one+"members",dict(user=2,role="approver"),edit,403)
        self.assertEqual(self.req(root+"/directory",cookie=edit)["stats"]["total"],1)
        note=dict(title="요금",kind="요금",text="기본 요금은 천 원입니다.")
        for who in [approve,cookies["viewer"]]:
            self.req(one+"notes",note,who,403)
        did=self.req(one+"notes",note,edit)["id"]
        doc=one+"docs/"+str(did)
        publish=dict(active=True,selected=[0])
        self.req(doc,publish,edit,403)
        self.req(doc,publish,approve,409)
        self.req(doc+"/submit",{},approve,403)
        self.req(doc+"/submit",{},edit)
        self.req(doc+"/submit",{},edit,409)
        inbox=auth+"inbox"
        self.assertEqual(self.req(inbox,cookie=cookies["viewer"]),[])
        alert=self.req(inbox,cookie=approve)[0]
        self.assertEqual(alert["status"],"승인 대기")
        self.req(auth+"seen",alert,approve)
        self.assertFalse(self.req(inbox,cookie=approve)[0]["unread"])
        self.assertTrue(self.req(inbox,cookie=owner)[0]["unread"])
        change=dict(lines=["최초 요금은 천 원입니다."],kind="요금",name="요금.txt")
        self.req(doc+"/edit",change,edit,409)
        self.req(one+"members",dict(user=3,role="viewer"),owner)
        self.assertEqual(self.req(inbox,cookie=approve),[])
        self.req(one+"members",dict(user=3,role="approver"),owner)
        self.req(doc+"/trash",dict(state="검토 중",restore=False),approve,409)
        self.req(doc+"/reject",dict(reason=" "),approve,422)
        self.req(doc+"/reject",dict(reason="조건 추가"),edit,403)
        self.req(doc+"/reject",dict(reason="조건 추가"),approve)
        self.assertEqual(self.req(inbox,cookie=approve),[])
        self.assertEqual(self.req(inbox,cookie=edit)[0]["reason"],"조건 추가")
        self.req(doc,publish,approve,409)
        self.req(doc+"/submit",{},edit,409)
        revised=self.req(doc+"/edit",change,edit)
        doc=one+"docs/"+str(revised["id"])
        self.assertEqual(self.req(doc,cookie=edit)["previous"],"조건 추가")
        self.req(doc+"/submit",{},edit)
        self.req(one+"members",dict(user=2,role="approver"),owner)
        self.req(doc,publish,edit,403)
        self.req(doc,dict(active=True,selected=[]),approve,422)
        self.assertEqual(self.req(inbox,cookie=approve)[0]["status"],"승인 대기")
        self.assertEqual(self.req(one+"docs",cookie=approve)[0]["request"]["status"],"승인 대기")
        self.req(doc,publish,approve)
        self.req(doc+"/reject",dict(reason="오래된 검토 창"),owner,409)
        self.req(doc,publish,owner,409)
        self.assertIn("승인 완료",[r["status"] for r in self.req(inbox,cookie=edit)])
        self.req(one+"members",dict(user=2,role="editor"),owner)
        self.req(doc+"/edit",dict(lines=["기본 요금은 이천 원입니다."],kind="요금",name="요금.txt"),edit)
        actions={e["action"]:e["actor"] for e in self.req(one+"history",cookie=edit)}
        self.assertIn("editor",actions["재승인 요청"])
        self.assertIn("approver",actions["정책 반려"])
        self.assertIn("editor",actions["정책 등록"])
        self.assertIn("editor",actions["정책 수정"])
        self.assertIn("approver",actions["정책 승인"])
        self.assertIn("천 원",self.req(one+"search",dict(question="최초 요금은 얼마입니까?"),edit)["text"])
        self.assertTrue(self.req(one+"lexicon",cookie=edit))
        self.req(auth+"accounts",dict(id=2,enabled=False),owner)
        self.req(one+"docs",cookie=edit,status=401)
        self.req(auth+"logout",{},approve)
        self.req(one+"docs",cookie=approve,status=401)

