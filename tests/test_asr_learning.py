import tempfile
import unittest
from pathlib import Path
from admin.operations.asr_learning import Dictionary, evidence

class LearningTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path=Path(root.name)/"local.json"
        self.d=Dictionary(self.path)
    def learn(self,i,raw="차단기가안열려요",correct="차단기가 안 열려요"):
        return self.d.update("learn",dict(samples=[dict(id=str(i)*64,lines=[[raw,correct]])]))
    def test_distinct_and_generalize(self):
        for i in (1,1):
            self.learn(i,"차당기가안열려요")
        self.assertEqual(self.d.fix("차당기"),"차당기")
        self.learn(2,"차당기고장","차단기 고장")
        self.assertEqual(self.d.fix("출구차당기확인"),"출구차단기확인")
        self.assertEqual(Dictionary(self.path).fix("차당기"),"차단기")
    def test_sentence_and_undo(self):
        for i in (1,2): self.learn(i,"주차장문이달혀요","주차장 문이 닫혀요")
        self.assertEqual(self.d.fix("주차장문이달혀요"),"주차장문이닫혀요")
        self.d.update("toggle",{})
        self.assertEqual(self.d.fix("주차장문이달혀요"),"주차장문이달혀요")
        self.d.update("clear",{})
        self.assertFalse(Dictionary(self.path).rules)
    def test_conflict(self):
        for i in (1,2): self.learn(i,"주차장문이달혀요","주차장 문이 닫혀요")
        self.learn(3,"주차장문이달혀요","주차장 문이 열려요")
        self.assertEqual(self.d.fix("주차장문이달혀요"),"주차장문이달혀요")
    def test_sensitive(self):
        for x,y in [("차량번호이름","차량번호성함"),("주차권120","주차권130"),("환불불가능","환불가능"),("인증없이환불","인증후환불")]:
            self.assertFalse(evidence(x,y))
    def test_replacement_and_disable(self):
        self.learn(1,"차당기고장","차단기 고장")
        self.learn(2,"차당기문제","차단기 문제")
        self.d.update("mute",{"key":"word|차당기"})
        self.assertEqual(self.d.fix("차당기"),"차당기")
        self.d.update("mute",{"key":"word|차당기"})
        self.assertEqual(self.d.fix("차당기"),"차단기")
        self.learn(2)
        self.assertEqual(self.d.fix("차당기"),"차당기")
