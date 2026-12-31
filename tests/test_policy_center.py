import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from openpyxl import Workbook
from admin.policies import policy_center as c


class Policies(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = patch.object(c, "DB", Path(temp.name)/"center.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.form = dict(company="예시", site="본점", category="미용실", active=True, greeting="본점입니다.")
        self.pid = c.save_project(self.form)["id"]
        self.other = c.save_project(dict(self.form, site="분점"))["id"]

    def upload(self, text):
        doc = Document()
        doc.add_paragraph(text)
        buf = io.BytesIO()
        doc.save(buf)
        return c.register(self.pid, "가격.docx", "요금", buf.getvalue())["id"]

    def test_revision_and_scope(self):
        first = self.upload("커트 가격은 만 원입니다.")
        self.assertFalse(c.snapshot(self.pid)[1])
        with self.assertRaises(c.HTTPException):
            c.publish(self.other, first, dict(active=True, selected=[0]))
        c.publish(self.pid, first, dict(active=True, selected=[0]))
        second = self.upload("커트 가격은 이만 원입니다.")
        p, refs = c.snapshot(self.pid)
        self.assertEqual(refs[0]["version"], 1)
        self.assertFalse(c.snapshot(self.other)[1])
        self.assertFalse(c.answer(p, refs, "염색 가격은 얼마인가요")["evidence"])
        self.assertIn("만 원", c.answer(p, refs, "커트 얼마죠")["text"])
        cfg = dict(projectId=self.pid, revision=p["revision"], limit=0, question="환불해 주세요")
        call = c.ProjectCall(cfg)
        self.assertEqual(call.generate(None), self.form["greeting"])
        c.publish(self.pid, second, dict(active=True, selected=[0]))
        self.assertEqual(c.snapshot(self.pid)[1][0]["version"], 2)
        with self.assertRaises(c.HTTPException):
            c.ProjectCall(cfg)
        call.index = 2
        call.heard = "커트 요금은 얼마죠"
        self.assertNotIn("이만", call.generate(None))
        self.assertEqual(call.evidence[0]["version"], 1)
        c.publish(self.pid, second, dict(active=False))
        self.assertFalse(c.snapshot(self.pid)[1])

    def test_close_and_delete_custom(self):
        c.add_kind(self.pid,dict(name="테스트",revision=1))
        p=next(x for x in c.projects() if x["id"]==self.pid)
        with self.assertRaises(c.HTTPException):
            c.save_project(dict(p,active=True,removeKinds=["요금"]))
        c.save_project(dict(p,active=True,removeKinds=["테스트"],profile=dict(p["profile"],closing="좋은 하루 보내세요.")))
        with c.connection() as db:
            self.assertNotIn("테스트",c.kinds(db,self.pid))
        did=self.upload("커트 가격은 만 원입니다.")
        c.publish(self.pid,did,dict(active=True,selected=[0]))
        p,_=c.snapshot(self.pid)
        call=c.ProjectCall(dict(projectId=self.pid,revision=p["revision"],question="커트 얼마죠",limit=0))
        call.index=2
        call.count=1
        call.heard=call.question
        self.assertTrue(call.generate(None).endswith("좋은 하루 보내세요."))

    def test_excel(self):
        book = Workbook()
        book.active.append(["서비스", "가격"])
        book.active.append(["염색", "30000원"])
        buf = io.BytesIO()
        book.save(buf)
        row, = c.extract("가격.xlsx", buf.getvalue())
        self.assertIn("2행", row["place"])
        self.assertIn("가격 30000원", row["text"])

    def test_pdf(self):
        rows = c.extract("테스트.pdf", (c.ROOT/"docs"/"CallGuard-AI.pdf").read_bytes())
        self.assertIn("쪽", rows[0]["place"])

    def test_ambiguous(self):
        rows = [{"kind":"요금","text":"커트 가격 만 원"}, {"kind":"요금","text":"커트 가격 이만 원"}]
        self.assertIn("직원", c.answer(self.form, rows, "커트 얼마죠")["text"])
        self.assertFalse(c.answer({"category":"병원"}, rows, "복용 방법과 예약")["evidence"])


    def test_followup(self):
        rows = [dict(kind="요금",text="기본 요금 30분 천 원", place="1행"), dict(kind="요금",text="추가 요금 10분 오백 원", place="2행")]
        for question in ["기본 요금이 이후로도 같은 금액인가요?", "그 다음에는요?"]:
            result = c.answer({"category":"주차장"}, rows, question, rows[0]["text"])
            self.assertIn("오백", result["text"])

    def test_custom_and_profile(self):
        self.assertIn("세탁소", c.add_category(dict(name="세탁소")))
        p=c.save_project(dict(company="한빛",category="세탁소",greeting="안녕하세요",active=True))
        self.assertEqual(p["label"],"한빛")
        self.assertEqual(p["profile"],c.DEFAULT_PROFILE)
        profile=dict(p["profile"],permissions=["예약"],tone="해요체",warmth="친절",voice="M1",speed=.9)
        updated=c.save_project(dict(p,profile=profile,active=True))
        self.assertEqual(c.snapshot(p["id"])[0]["profile"],profile)
        with self.assertRaises(c.HTTPException):
            c.save_project(dict(p,active=True))
        for bad in [dict(speed=0),dict(voice="M9"),dict(permissions=["무제한"]),dict(tone="x")]:
            with self.assertRaises(c.HTTPException):
                c.save_project(dict(updated,profile=dict(profile,**bad),active=True))
        denied=c.answer(updated,[dict(kind="요금",text="세탁 요금 만 원",place="1행")],"세탁 요금은?")
        self.assertFalse(denied["evidence"])
        self.assertIn("감사해요",denied["text"])
        self.assertNotIn("만 원",denied["text"])
        self.assertEqual(c.snapshot(self.pid)[0]["profile"],c.DEFAULT_PROFILE)

    def test_limit(self):
        for strength,n in [("단호",1),("표준",2),("유연",3)]:
            p=dict(self.form,profile=dict(c.DEFAULT_PROFILE,strength=strength))
            for i in range(n):
                self.assertEqual(c.answer(p,[],"이번만 예외로 해주세요",attempts=i)["stop"],i==n-1)
            self.assertFalse(c.answer(p,[],"가격이 얼마죠?",attempts=n)["stop"])

    def test_directory(self):
        for i in range(12):
            c.save_project(dict(self.form,site=f"테스트{i}"))
        d=c.directory(page=2,size=5,q="테스트")
        self.assertEqual((d["count"],len(d["items"]),d["stats"]["total"]),(12,5,14))
        self.assertEqual(c.directory(page=99,size=5)["page"],3)
        self.assertFalse(c.directory(category="병원")["items"])
        self.assertEqual(c.directory(q="prj-000001")["items"][0]["id"],self.pid)

    def test_trash(self):
        did=self.upload("커트 요금 만 원")
        c.publish(self.pid,did,dict(active=True,selected=[0]))
        p,refs=c.snapshot(self.pid)
        c.trash_project(self.pid,dict(revision=p["revision"],restore=False))
        self.assertEqual(c.directory()["stats"]["published"],0)
        self.assertEqual(len(c.projects()),1)
        for f in (lambda:c.snapshot(self.pid),lambda:c.publish(self.pid,did,dict(active=False)),
                  lambda:c.note(self.pid,dict(kind="예약",title="제목",text="내용"))):
            with self.assertRaises(c.HTTPException):
                f()
        old=c.directory(deleted=True)["items"][0]
        c.trash_project(self.pid,dict(revision=old["revision"],restore=True))
        current,rows=c.snapshot(self.pid)
        self.assertEqual((current["code"],rows),(p["code"],refs))

    def test_notes_and_permissions(self):
        name="시술 상담"
        c.add_kind(self.pid,dict(name=name,revision=1))
        body=dict(title="색상",kind=name,text="염색 가격은 이만 원입니다.\n커트 가격은 만 원입니다.")
        with self.assertRaises(c.HTTPException):
            c.note(self.other,body)
        r=c.note(self.pid,body)
        self.assertEqual(r["count"],2)
        self.assertEqual(c.directory()["stats"]["pending"],1)
        self.assertFalse(c.snapshot(self.pid)[1])
        c.publish(self.pid,r["id"],dict(active=True,selected=[0]))
        p,refs=c.snapshot(self.pid)
        with self.assertRaises(c.HTTPException):
            c.save_project(dict(p,active=True,removeKinds=[name]))
        self.assertEqual(c.answer(p,refs,"염색 가격")["reason"],"안내 권한 외")
        p["profile"]["permissions"].append(name)
        p=c.save_project(dict(p,active=True))
        self.assertIn("이만 원",c.answer(p,refs,"염색 가격")["text"])
        self.assertEqual(c.note(self.pid,body)["count"],2)
        self.assertEqual(c.snapshot(self.pid)[1][0]["version"],1)
