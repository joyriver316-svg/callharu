"""Build a clean portal snapshot in memory. Never open a destination by URL."""
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
TABLES = ('businesses', 'trials', 'studio_sources', 'trial_events',
          'salon_drafts', 'studio_services')


def snapshot():
    path = ROOT / 'data/answerly-beta.sqlite'
    if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-journal')):
        raise RuntimeError('Close the SQLite writer before importing.')
    src = sqlite3.connect(':memory:')
    raw = path.read_bytes()
    # The immutable backup uses WAL mode. Only change the in-memory header.
    src.deserialize(raw[:18] + bytes([1, 1]) + raw[20:])
    if src.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise RuntimeError('Invalid source')
    db = sqlite3.connect(':memory:')
    with db:
        for sql, in src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            db.execute(sql)
        for table in TABLES:
            cols = [row[1] for row in src.execute(f'PRAGMA table_info({table})')
                    if row[1] not in ('access', 'running')]
            names = ','.join(cols)
            marks = ','.join('?' for _ in cols)
            rows = src.execute(f'SELECT {names} FROM {table}')
            db.executemany(f'INSERT INTO {table} ({names}) VALUES ({marks})', rows)
            if table != 'businesses' and db.execute(
                    f'SELECT 1 FROM {table} WHERE uid NOT IN (SELECT id FROM businesses)').fetchone():
                raise RuntimeError('Missing owner in ' + table)
        for sql, in src.execute("SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"):
            db.execute(sql)
    for login in ('joy1', 'joy2'):
        query = 'SELECT id, salt, pw, profile FROM businesses WHERE login=?'
        original = src.execute(query, (login,)).fetchone()
        if not original or original != db.execute(query, (login,)).fetchone():
            raise RuntimeError('Account mismatch')
    src.close()
    if (db.execute('SELECT 1 FROM sessions').fetchone()
            or db.execute('SELECT 1 FROM studio_services WHERE running OR access IS NOT NULL').fetchone()
            or db.execute('PRAGMA foreign_key_check').fetchone()
            or db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]):
        raise RuntimeError('Unsafe or inconsistent snapshot')
    return db


if __name__ == '__main__':
    db = snapshot()
    for table in TABLES:
        print(table, db.execute(f'SELECT count(*) FROM {table}').fetchone()[0])
    print('joy1 and joy2 matched. No sessions or service access tokens.')
    db.close()
