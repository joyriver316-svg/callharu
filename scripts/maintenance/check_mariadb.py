"""Check the PC-to-server MariaDB route without writing application records."""
from contextlib import closing
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from shared.db import sqlstore


def main():
    with closing(sqlstore.temporary()) as db:
        version,user,name=db.run("SELECT VERSION(),CURRENT_USER(),DATABASE()").fetchone()
        if 'MariaDB' not in version or not name.startswith('chqa_') or not user.startswith('callharu_runner@'):
            raise RuntimeError('Expected the isolated development MariaDB account')
        db.execute('CREATE TABLE sample(id INTEGER PRIMARY KEY, label TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT INTO sample(label) VALUES(?)',('콜하루',))
        assert db.execute('SELECT label FROM sample').fetchone()[0]=='콜하루'
        db.rollback()
        assert db.execute('SELECT COUNT(*) FROM sample').fetchone()[0]==0
        print('MariaDB:',version,'| SSH / test DB / UTF-8 / rollback OK')


if __name__=='__main__':
    main()
