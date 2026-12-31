import io
import unittest
from openpyxl import Workbook
from admin.policies.policy_center import extract
from app.stores.studio_knowledge import build, lookup


class KnowledgeTests(unittest.TestCase):
    def document(self,text):
        return dict(name='매장 규정',facts=build([dict(place='1줄',text=text)]))

    def test_multiple_intents(self):
        docs=[self.document('남자 커트는 2만 원이고 여자 커트는 2만 5천 원입니다. 매주 월요일은 쉬어요.')]
        reply=lookup(docs,'월요일에 남자 머리 자르러 가도 되나요?')
        self.assertIn('월요일',reply['answer'])
        self.assertIn('2만 원입니다',reply['answer'])
        self.assertNotIn('5천',reply['answer'])
        self.assertIsNone(lookup(docs,'주차는 어디서 해요?'))

    def test_table(self):
        file=io.BytesIO()
        book=Workbook()
        book.active.append(['서비스','금액'])
        book.active.append(['남성 커트','20,000원'])
        book.active.append(['여성 커트','25,000원'])
        book.save(file)
        docs=[dict(name='가격표.xlsx',facts=build(extract('가격표.xlsx',file.getvalue())))]
        result=lookup(docs,'여자 컷 비용은 얼마인가요?')
        self.assertIn('25,000원',result['answer'])
        self.assertNotIn('20,000원',result['answer'])
        self.assertIn('3행',result['source'])

    def test_conflict(self):
        docs=[self.document('남성 커트는 2만원입니다.'),self.document('남성 커트는 3만원입니다.')]
        self.assertTrue(lookup(docs,'남자 머리 가격')['review'])

    def test_travel(self):
        docs=[self.document('잔금은 출발 하루 전까지 납부하세요.')]
        result=lookup(docs,'남은 여행비 언제 내야 하나요?')
        self.assertIn('하루 전',result['answer'])
        self.assertEqual(docs[0]['facts'][0]['predicate'],'기한')

    def test_pdf(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
        writer=PdfWriter()
        page=writer.add_blank_page(width=300,height=200)
        font=DictionaryObject({NameObject('/'+k):NameObject('/'+v) for k,v in
                               [('Type','Font'),('Subtype','Type1'),('BaseFont','Helvetica')]})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject()
        stream.set_data(b'BT /F1 12 Tf 10 100 Td (Parking: Free) Tj ET')
        page[NameObject('/Contents')]=stream
        data=io.BytesIO()
        writer.write(data)
        facts=build(extract('terms.pdf',data.getvalue()))
        result=lookup([dict(name='terms.pdf',facts=facts)],'Parking?')
        self.assertIn('Free',result['answer'])
        self.assertIn('1쪽',result['source'])
