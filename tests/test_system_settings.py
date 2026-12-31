import unittest
from tests import test_policy_access
from admin.policies import policy_center as c
from core.calls import call_privacy
from core.consultation.routing import route
from unittest.mock import patch

class Settings(unittest.TestCase):
    setUp=test_policy_access.Accounts.setUp
    req=test_policy_access.Accounts.req
    root="/policy-auth/system"

    def owner(self):
        return self.req("/policy-auth/setup",dict(login="admin",name="관리자",password="test123456789"))

    def test_access(self):
        owner=self.owner()
        user=dict(login="operator",name="운영",password="test123456789")
        self.req("/policy-auth/accounts",user,owner)
        other=self.req("/policy-auth/login",user)
        self.req(self.root,status=401)
        self.req(self.root,cookie=other,status=403)
        self.req(self.root,{},other,403)
        self.req(self.root+"/test",{},other,403)
        self.assertNotIn("days",self.req("/policy-auth/runtime",cookie=other))

    def test_save(self):
        owner=self.owner()
        cfg=self.req(self.root,cookie=owner)
        self.req(self.root,dict(cfg,values=dict(cfg["values"],target=True)),owner,422)
        cfg["values"].update(target=750,days=45,repeat=4,mode="direct",fx=1450)
        self.req(self.root,cfg,owner)
        self.req(self.root,cfg,owner,409)
        self.assertEqual(self.req(self.root,cookie=owner)["values"],cfg["values"])
        runtime=self.req("/policy-auth/runtime",cookie=owner)
        self.assertEqual(runtime["fx"],1450)
        self.assertEqual(route("환불",2,threshold=runtime["repeat"])[0],"local")
        self.assertEqual(route("환불",4,threshold=runtime["repeat"])[0],"openai")
        with c.connection() as db:self.assertEqual(call_privacy.days(db,"테스트"),45)

    def test_phone_voice(self):
        from phone.kat import kat_phone
        owner=self.owner()
        cfg=self.req(self.root,cookie=owner)
        self.assertEqual(cfg["values"]["speech"],"naver")
        cfg["values"]["speech"]="local"
        self.req(self.root,cfg,owner,422)  # the server's speech models are not loaded here
        with patch("admin.operations.system_settings.status",return_value=dict(naver=True,voice="준비 완료")):
            saved=self.req(self.root,cfg,owner)
        keys=dict(NAVER_CLOVA_CLIENT_ID="id",NAVER_CLOVA_CLIENT_SECRET="secret")
        with patch.dict("os.environ",keys),patch.dict(kat_phone.CHOICE,at=0.0):
            self.assertFalse(kat_phone.cloud())
        saved["values"]["speech"]="naver"
        self.req(self.root,saved,owner,422)  # no Naver keys on this machine
        with patch.dict("os.environ",keys):
            self.req(self.root,saved,owner)
            with patch.dict(kat_phone.CHOICE,at=0.0):
                self.assertTrue(kat_phone.cloud())

    def test_retention(self):
        owner=self.owner()
        cfg=self.req(self.root,cookie=owner)
        with c.connection(True) as db:
            db.execute("INSERT INTO recording_rules VALUES('A',90)")
            for n,company in enumerate(['A','B']):
                db.execute("INSERT INTO recording_info VALUES(?,?,unixepoch()-86400,0)",(n,company))
                db.execute("INSERT INTO customer_audio VALUES(?,?)",(n,b'a'))
        cfg["values"]["days"]=0
        self.assertEqual(self.req(self.root,cfg,owner),dict(confirm="1"))
        with c.connection() as db:self.assertEqual(db.execute("select count(*) from customer_audio").fetchone()[0],2)
        self.req(self.root,dict(cfg,confirm="1"),owner)
        with c.connection() as db:
            self.assertEqual(db.execute("select count(*) from customer_audio").fetchone()[0],1)
            self.assertEqual(call_privacy.days(db,"A"),90)
            self.assertEqual(call_privacy.days(db,"B"),0)

    def test_diagnostics(self):
        owner=self.owner()
        cfg=self.req(self.root,cookie=owner)
        cfg["values"].update(calls=100,minutes=2,fx=1000,carrier=5,budget=2500)
        for section,expected in [('status','정상'),('privacy','[번호]'),('cost','3,000원')]:
            self.assertIn(expected,self.req(self.root+"/test",dict(cfg,section=section,usd=.01),owner)["message"])
        with patch.dict("os.environ",OPENAI_API_KEY=""):
            self.req(self.root+"/test",dict(cfg,section="cloud"),owner,422)
        self.assertEqual(self.req(self.root,cookie=owner)["revision"],0)
