"""Use an isolated MariaDB initialized with quality/schema.sql. Never use the development DB."""
import unittest
from contextlib import closing
from uuid import uuid4
from unittest.mock import patch, AsyncMock

import pymysql

from quality import direct, mariadb, store
from quality.s01 import fixed_review, terms
from quality.s05 import tts


class Configuration(unittest.TestCase):
    def test_missing_config_stops_writes(self):
        with patch.object(mariadb, 'HOSTED', True), patch.object(mariadb.Path, 'is_file', return_value=False):
            with self.assertRaises(pymysql.MySQLError):
                store.database()

    def test_unreachable_development_database_stops_writes(self):
        with patch.object(mariadb, 'HOSTED', False), patch.object(mariadb, 'isolated_test', return_value=False), \
             patch('scripts.start.local.dev_maria.ensure_server', side_effect=RuntimeError('Unexpected development server')):
            with self.assertRaises(pymysql.MySQLError):
                store.database()


class MicrophoneAccess(unittest.IsolatedAsyncioTestCase):
    async def test_only_authenticated_websockets_are_accepted(self):
        from quality import server
        with patch.object(server, 'HOSTED', True), patch.object(server, 'HOST', 'quality-dev.callharu.kr'):
            for signed_in in (False, True):
                ws = AsyncMock()
                ws.headers = {'host':server.HOST, 'origin':'https://' + server.HOST}
                ws.receive_json.return_value = {'consent':False}
                with patch.object(server, 'signed_in', return_value=signed_in):
                    await server.talk(ws)
                self.assertEqual(ws.accept.await_count, int(signed_in))
                ws.close.assert_awaited_once_with(1008)


@unittest.skipUnless(mariadb.isolated_test() and not mariadb.HOSTED,
                     'requires a private MariaDB test schema')
class QualityMariaDB(unittest.TestCase):
    def test_audio_and_duplicate_save(self):
        ref = str(uuid4())
        pcm = bytes(range(256))*1800
        ident = store.insert(ref, {'scenario':'S02'}, pcm)['id']
        self.assertEqual(store.insert(ref, {'scenario':'S02'}, b'other')['id'], ident)
        with closing(store.database()) as db:
            row = db.execute('SELECT * FROM quality_recordings WHERE run_id=%s', (ident,)).fetchone()
            self.assertEqual(row['pcm'], pcm)
            self.assertEqual(dict(row)['run_id'], ident)

    def test_synthesis_cache(self):
        text = '합성 확인 ' + str(uuid4())
        item = dict(mode='direct',text=text,rows=[dict(engine='own',profile=direct.PROFILES['own'])])
        pcm = bytes(range(256))*750
        ident = tts.save(str(uuid4()),item,{'own':pcm})['id']
        self.assertEqual(direct.cached(text,['own'],'direct',direct.PROFILES)['own'],(ident,pcm))
        self.assertFalse(direct.cached(text,['own'],'dev',direct.PROFILES))

    def test_dictionary_and_review(self):
        sector = uuid4().hex
        evidence = dict(zipformer='두피관리')
        self.assertFalse(terms.record(sector,evidence,[]))
        self.assertTrue(terms.record(sector,evidence,[]))
        with closing(store.database()) as db, db:
            db.lock_write()
            for _ in range(2):
                fixed_review.count(db,sector,'miss','시술 되나요','시술되나요',True)
            row = db.execute('SELECT hits,last_seen FROM quality_fixed_questions WHERE sector=%s',(sector,)).fetchone()
            self.assertEqual(row[0],2)
            self.assertIsInstance(row['last_seen'],str)
            db.execute("UPDATE quality_fixed_questions SET state='excluded' WHERE sector=%s",(sector,))
            fixed_review.count(db,sector,'miss','시술 되나요','시술되나요',True)
            row = db.execute('SELECT hits,state FROM quality_fixed_questions WHERE sector=%s',(sector,)).fetchone()
            self.assertEqual(tuple(row),(2,'excluded'))

    def test_rollback(self):
        ref = str(uuid4())
        with self.assertRaises(RuntimeError):
            with closing(store.database()) as db, db:
                db.lock_write()
                db.execute("INSERT INTO quality_runs(ref,data) VALUES(%s,'{}')",(ref,))
                raise RuntimeError('abort')
        with closing(store.database()) as db:
            self.assertIsNone(db.execute('SELECT id FROM quality_runs WHERE ref=%s',(ref,)).fetchone())


if __name__ == '__main__':
    unittest.main()
