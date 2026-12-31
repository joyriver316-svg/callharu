import base64
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import preview, sample, update
from scripts.start.local.local_dialogue import ask


class MaterialsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'shop-777.json'
        self.shop = Shop(self.path, 'before')
        self.values = dict(shop='가상 식당', sector='음식점', first='안녕하세요', last='감사합니다')
        self.rules = [['주차','1시간 무료입니다.','주차할 수 있나요?']]
        self.shop.save(self.values,self.rules,1)
        self.doc = dict(action='publish',title='분실물',kind='상담 시나리오',
                        entries=[dict(question='두고 온 물건이 있어요.',answer='방문 날짜를 알려주세요.',
                                      aliases=['분실물은 어디서 찾나요?'])])

    def test_templates(self):
        for name in ['가게 안내서','메뉴 및 가격표','상담 시나리오']:
            file = sample(name,'음식점')
            entries = preview(dict(name=file['filename'],content=file['content']))['entries']
            self.assertTrue(file['filename'].endswith('.xlsx'))
            self.assertEqual(len(entries),{'가게 안내서':24,'메뉴 및 가격표':14,'상담 시나리오':16}[name])
            self.assertTrue(all(e['question'] and e['answer'] for e in entries))

    def test_all_templates_publish(self):
        for name,kind in [('가게 안내서','문서'), ('메뉴 및 가격표','메뉴 및 가격표'), ('상담 시나리오','상담 시나리오')]:
            file=sample(name,'음식점')
            rows=preview(dict(name=file['filename'],content=file['content']))['entries']
            item=update(self.shop,dict(action='publish',kind=kind,title=name,entries=rows))['materials'][0]
            self.assertEqual(item['entries'][0]['answer'],rows[0]['answer'])
        self.assertIn('9,000',ask(self.shop,'김치찌개 얼마인가요?',1)['answer'])
        self.assertIn('11,000',ask(self.shop,'제육볶음 가격',1)['answer'])
        self.assertEqual(self.shop.data['materials'][0]['entries'][0]['category'],'단체 문의')

    def test_old_faq(self):
        data=dict(self.doc,kind='자주 묻는 질문')
        item=update(self.shop,data)['materials'][0]
        self.shop.save(self.values,self.rules,3)
        shop=Shop(self.path,'before')
        self.assertEqual(item,shop.data['materials'][0])
        self.assertIn('방문 날짜',ask(shop,'분실물은 어디서 찾나요?',1)['answer'])
        update(shop,dict(data,id=item['id'],kind='문서'))
        self.assertEqual(len(shop.data['materials']),1)
        self.assertEqual(shop.data['materials'][0]['entries'],item['entries'])

    def test_price_validation(self):
        for val in ['-1','10.5','9,0','무료','']:
            with self.assertRaises(HTTPException):
                update(self.shop,dict(self.doc,kind='메뉴 및 가격표',entries=[dict(product='빵',price=val)]))
        self.assertNotIn('materials',self.shop.data)

    def test_clinic_fees(self):
        file = sample('메뉴 및 가격표','병원')
        self.assertIn('진료 항목 및 비용', file['filename'])
        entries = preview(dict(name=file['filename'],content=file['content']))['entries']
        self.assertTrue(entries and all(e['price']=='' for e in entries))
        self.shop.save(dict(self.values,sector='병원'),[],2)
        data = dict(action='publish',kind='메뉴 및 가격표',title='서류',entries=entries[:1])
        with self.assertRaises(HTTPException):
            update(self.shop,data)
        entries[0]['price']='1234'
        update(self.shop,data)
        self.assertIn('1,234원',ask(self.shop,'일반 진단서 비용',1)['answer'])

    def test_txt(self):
        data = '질문: 유아 의자가 있나요?\n답변: 네, 있어요.'.encode()
        self.assertEqual(preview(dict(name='info.txt',content=base64.b64encode(data)))['entries'][0]['answer'],'네, 있어요.')
        with self.assertRaises(HTTPException):
            preview(dict(name='bad.docx',content='no'))

    def test_lifecycle(self):
        self.shop.record('처음 듣는 질문',dict(review=True,topic='확인',answer='확인 필요'))
        original = self.shop.data['inbox']
        item = update(self.shop,self.doc)['materials'][0]
        self.shop.save(self.values,self.rules,3)
        shop = Shop(self.path,'before')
        self.assertIn('방문 날짜',ask(shop,'분실물은 어디서 찾나요?',1)['answer'])
        self.doc['entries'][0]['answer']='데스크로 와 주세요.'
        update(shop,dict(self.doc,id=item['id']))
        self.assertIn('데스크',ask(shop,'두고 온 물건이 있어요.',1)['answer'])
        update(shop,dict(action='remove',id=item['id']))
        self.assertFalse(shop.matches)
        self.assertEqual(shop.data['inbox'],original)
        self.assertEqual(shop.data['rules'],self.rules)

    def test_guard(self):
        update(self.shop,self.doc)
        raw = self.path.read_bytes()
        for phrase in ['두고 온 물건이 있어요.', '예약해 주세요', '주차할 수 있나요?']:
            with self.assertRaises(HTTPException):
                update(self.shop,dict(self.doc, entries=[dict(question=phrase,answer='다른 답변')]))
        self.assertEqual(raw,self.path.read_bytes())
        self.shop.save(dict(self.values,shop='다른 식당'),self.rules,3)
        self.assertFalse(self.shop.matches)
        self.assertTrue(self.shop.data['materials'][0]['paused'])
