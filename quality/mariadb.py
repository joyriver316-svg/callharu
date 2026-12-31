"""MariaDB connection and transaction handling for the quality center."""
import json
import os
from pathlib import Path

import pymysql
from pymysql.constants import FIELD_TYPE

from quality.environment import HOSTED


class Row(tuple):
    """Allow both column lookup and unpacking for existing reports."""

    def keys(self):
        return self.columns.keys()

    def __getitem__(self, key):
        return super().__getitem__(self.columns[key] if isinstance(key, str) else key)


class Result:
    def __init__(self, cursor):
        self.lastrowid = cursor.lastrowid
        self.rowcount = cursor.rowcount
        columns = {d[0]: i for i, d in enumerate(cursor.description or ())}
        self.rows = iter(cursor.fetchall() if cursor.description else ())
        self.columns = columns

    def __iter__(self):
        for values in self.rows:
            row = Row(values)
            row.columns = self.columns
            yield row

    def fetchone(self):
        return next(iter(self), None)


class Database:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, error, *_):
        if error is None:
            self.connection.commit()
        else:
            self.connection.rollback()

    def close(self):
        self.connection.close()

    def execute(self, query, args=None):
        with self.connection.cursor() as cursor:
            cursor.execute(query, args)
            return Result(cursor)

    def executemany(self, query, records):
        with self.connection.cursor() as cursor:
            cursor.executemany(query, list(records))
            return Result(cursor)

    def lock_write(self):
        # Serialize read/validate/publish transactions across all quality workers.
        if not self.execute("SELECT id FROM quality_writer WHERE id=1 FOR UPDATE").fetchone():
            raise pymysql.OperationalError("Missing quality writer lock")


def database():
    if HOSTED:
        config = Path('/run/secrets/mariadb.json')
    else:
        # A local test must never write into the shared development database.
        config = Path(os.environ.get('QUALITY_TEST_DB_CONFIG', ''))
    if not config.is_file():
        raise pymysql.OperationalError("Quality MariaDB configuration is required")
    settings = json.loads(config.read_text('utf-8-sig'))
    name = settings['database']
    if HOSTED:
        if name != 'callharu_quality_dev' or settings['host'] != 'callharu-dev-mariadb':
            raise pymysql.OperationalError("Unexpected quality database")
    elif not name.startswith('callharu_quality_test_'):
        raise pymysql.OperationalError("A separate MariaDB test database is required")
    options = {key: settings[key] for key in ('host', 'port', 'user', 'password', 'database')}
    options.update(charset='utf8mb4', binary_prefix=True, autocommit=False,
                   connect_timeout=5, read_timeout=15, write_timeout=15,
                   init_command="SET time_zone = '+00:00', innodb_lock_wait_timeout = 5",
                   conv={**pymysql.converters.conversions, FIELD_TYPE.DATETIME: str})
    return Database(pymysql.connect(**options))
