import unittest
from fastapi import HTTPException
from app.stores.salon_photo import combine, recognize


def line(name, amount):
    return ([dict(t=t, x=i*120,y=10,h=20) for i,t in enumerate((name,amount,"30분"))],400)


class PhotoTests(unittest.TestCase):
    def test_cross_check(self):
        row, = combine([line("전체 염색","80,000원부터"),line("전제염색","80,000원부터")])
        self.assertEqual((row["name"],row["price"],row["minutes"]),("전체 염색",80000,30))
        self.assertTrue(row["minimum"] and row["warning"])

    def test_disagreement_keeps_price_blank(self):
        row, = combine([line("남성 커트","20,000원"),line("남성 커트","30,000원")])
        self.assertEqual(row["price"],"")
        self.assertTrue(row["warning"])

    def test_reject_invalid(self):
        with self.assertRaises(HTTPException):
            recognize(dict(width=2049,height=80,pixels=""))
        with self.assertRaises(HTTPException):
            combine([line("주차","20,000원")])
