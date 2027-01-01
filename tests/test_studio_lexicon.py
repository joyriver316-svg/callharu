from shared.db import sqlstore
import unittest
from unittest.mock import patch
from app.stores import studio_lexicon as lex


class TermLearning(unittest.TestCase):
    sector = '여행사'
    heard = '위약금 관련해서 예외로 승인해 주세요.'
    edited = '계약금 관련해서 예외로 승인해 주세요.'

    def setUp(self):
        self.db = sqlstore.temporary()
        self.addCleanup(self.db.close)
        self.db.executescript(lex.SCHEMA)

    def issue(self, pcm):
        return lex.issue(1, self.sector, 'customer', pcm,
                         dict(text=self.heard, confirm=True))['reviewId']

    def record(self, ticket, uid=1, scope='customer'):
        lex.record(self.db, uid, self.sector, scope, ticket, self.edited, 100)

    def test_repeated_and_isolated(self):
        self.record(self.issue('audio1'))
        self.record(self.issue('audio1'))
        self.assertEqual(lex.active(self.db, 1, self.sector), ())
        self.record(self.issue('audio2'))
        self.assertEqual(lex.active(self.db, 1, self.sector), ('계약금 관련해서',))
        self.assertFalse(lex.active(self.db, 2, self.sector))
        self.assertFalse(lex.active(self.db, 1, '병원'))
        self.db.execute('UPDATE studio_terms SET enabled=0')
        self.assertFalse(lex.active(self.db, 1, self.sector))
        self.record(self.issue('audio3'))
        self.assertEqual(lex.rows(self.db, 1, self.sector)[0]['samples'], 2)

    def test_one_time_bound_ticket(self):
        t = self.issue('audio1')
        self.record(t, uid=2)
        self.record(t, scope='other')
        self.assertFalse(lex.rows(self.db, 1, self.sector))
        self.assertFalse(lex.rows(self.db, 2, self.sector))
        self.record(t)
        self.record(t)
        self.assertEqual(lex.rows(self.db, 1, self.sector)[0]['samples'], 1)

    def test_expiry(self):
        with patch.object(lex.time,'monotonic',return_value=1):
            t = self.issue('x')
        with patch.object(lex.time,'monotonic',return_value=302):
            self.record(t)
        self.assertFalse(lex.rows(self.db, 1, self.sector))

    def test_sensitive_edits(self):
        for a,b in [('5만원','10만원'),('3월1일','3월2일'),('홍길동','김고객'),
                    ('취소하지 말아 주세요','취소해 주세요'),('계약금','위약금'),
                    ('승인하지 마세요','승인해 주세요'),('10%','20%'),('예약','예약')]:
            self.assertIsNone(lex.candidate(self.sector,a,b))

    def test_other_sector(self):
        self.assertEqual(lex.candidate('미용실','컷트 가격','커트 가격'),'커트 가격')
        self.assertEqual(lex.candidate('병원','질료 시간','진료 시간'),'진료 시간')
