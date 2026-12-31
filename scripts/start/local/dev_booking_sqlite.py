"""Persistent contact encryption for the isolated development launcher."""
import os
import sqlite3

from cryptography.fernet import Fernet


def prepare_contacts(db, key_path):
    from shared.db import sqlstore
    if not isinstance(db, sqlite3.Connection) and not (sqlstore.local_binding and isinstance(db,sqlstore.Maria) and db.cfg==dict(sqlstore.local_binding[1],prefix="portal_")):
        raise RuntimeError('Booking development storage requires an isolated database')
    if not key_path.exists():
        if db.execute('SELECT 1 FROM store_contacts LIMIT 1').fetchone():
            raise RuntimeError('Restore the existing development booking key before starting')
        with key_path.open('xb') as output:
            output.write(Fernet.generate_key())
    key = key_path.read_bytes()
    Fernet(key)
    os.environ['CALLHARU_BOOKING_KEY'] = key.decode('ascii')
    os.environ['CALLHARU_BOOKING_RETENTION_DAYS'] = '30'
