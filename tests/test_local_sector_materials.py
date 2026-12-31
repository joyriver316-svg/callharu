import tempfile
import unittest
from pathlib import Path

from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import CATALOG, LAYOUTS, TYPES, preview, sample, update


class SectorMaterialsTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(set(CATALOG), set('음식점 병원 미용실 네일아트 학원 여행사 숙박업 주차장'.split()) | {'CS 콜센터'})
        for sector, spec in CATALOG.items():
            with self.subTest(sector=sector), tempfile.TemporaryDirectory() as folder:
                shop = Shop(Path(folder)/'shop-777.json', 'before')
                shop.save(dict(shop='테스트', sector=sector, first='안녕하세요', last='감사합니다'), [], 1)
                for i, name in enumerate(TYPES):
                    file = sample(name, sector)
                    title = spec['titles'][i]
                    self.assertEqual(file['filename'], '콜하루 '+title+'.xlsx')
                    result = preview(dict(name=file['filename'], content=file['content']))
                    self.assertEqual(result['layout'], LAYOUTS[i])
                    rows = result['entries']
                    if sector == '병원' and i == 1:
                        for row in rows:
                            self.assertFalse(row['price'])
                            row['price'] = '1000'
                    update(shop, dict(action='publish', kind=name if i else '문서', title=title, entries=rows))
                for item in shop.data['materials']:
                    for row in item['entries']:
                        q = row['question']
                        self.assertEqual(ask(shop, q, 1)['answer'], row['answer'], q)
