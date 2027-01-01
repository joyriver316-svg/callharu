"""Integrity checks for the database selection used by the PC and the test suite."""
import ast
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from shared.db import sqlstore, sandbox


class MariaOnly(unittest.TestCase):
    def test_no_embedded_database_driver(self):
        root=Path(__file__).resolve().parents[1]
        forbidden={'sqlite3','aiosqlite','_sqlite3','pysqlite3'}
        for directory in ('shared','quality','core','admin','app','scripts','service','phone','voice','labs','measure','tests'):
            for path in (root/directory).rglob('*.py'):
                for node in ast.walk(ast.parse(path.read_text('utf-8-sig'))):
                    if isinstance(node,ast.Import):
                        for alias in node.names:
                            self.assertNotIn(alias.name.split('.')[0],forbidden,str(path))
                    elif isinstance(node,ast.ImportFrom) and node.module:
                        self.assertNotIn(node.module.split('.')[0],forbidden,str(path))

    def test_unavailable_database_never_creates_files(self):
        with tempfile.TemporaryDirectory() as d, patch.object(sandbox,'allocate',side_effect=ConnectionError):
            logical=Path(d)/'portal'
            for action in (sqlstore.connect,sqlstore.reader):
                with self.assertRaises(ConnectionError):
                    action(logical)
            self.assertFalse(list(Path(d).iterdir()))

    def test_shared_key_and_test_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            one,two=Path(d)/'one',Path(d)/'two'
            with closing(sqlstore.connect(one)) as db:
                self.assertTrue(db.cfg['database'].startswith('chqa_'))
                db.execute('CREATE TABLE sample(id INTEGER PRIMARY KEY, label TEXT)')
                db.execute('INSERT INTO sample(label) VALUES(?)',('한글',))
            with closing(sqlstore.reader(one)) as db:
                self.assertEqual(db.execute('SELECT label FROM sample').fetchone()[0],'한글')
            with closing(sqlstore.connect(two)) as db:
                self.assertFalse(sqlstore.has(db,'sample'))
            self.assertFalse(list(Path(d).iterdir()))

    def test_followup_upgrade_preserves_existing_results(self):
        from app.customers import studio_followup
        with closing(sqlstore.temporary()) as db:
            db.executescript(studio_followup.SCHEMA.replace('VARCHAR(512)', 'VARCHAR(190)'))
            db.execute('INSERT INTO retention_checks(uid,shown,step,result) VALUES(1,10,7,?)', ('{}',))
            studio_followup.migrate(db)
            studio_followup.migrate(db)
            self.assertEqual(db.execute('SELECT result FROM retention_checks').fetchone()[0], '{}')
            db.execute('UPDATE retention_checks SET result=?', ('가'*300,))
            self.assertEqual(db.execute('SELECT result FROM retention_checks').fetchone()[0], '가'*300)

    def test_booking_rehearsal_is_connection_private(self):
        from core.bookings import store_booking
        with tempfile.TemporaryDirectory() as d:
            key=Path(d)/'portal'
            with closing(sqlstore.connect(key)) as real:
                real.execute('CREATE TABLE businesses(id INTEGER PRIMARY KEY, profile TEXT)')
                with closing(sqlstore.preview(key)) as preview:
                    preview.executescript(store_booking.SCHEMA)
                    preview.execute('CREATE TABLE businesses(id INTEGER PRIMARY KEY, profile TEXT)')
                    preview.execute('BEGIN')
                    preview.execute('INSERT INTO businesses VALUES(1,?)',('only temp',))
                    preview.execute('SAVEPOINT test_call')
                    preview.execute('DELETE FROM businesses WHERE id=1')
                    self.assertEqual(preview.execute('SELECT COUNT(*) FROM businesses').fetchone()[0],0)
                    preview.execute('ROLLBACK TO test_call')
                    preview.execute('RELEASE test_call')
                    self.assertEqual(preview.execute('SELECT COUNT(*) FROM businesses').fetchone()[0],1)
                self.assertEqual(real.execute('SELECT COUNT(*) FROM businesses').fetchone()[0],0)
                self.assertEqual(real.run("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()").fetchone()[0],1)
