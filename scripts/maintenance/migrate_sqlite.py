"""Copy the rows of an old SQLite file into the MariaDB database (see sqlstore.py).

    python scripts/maintenance/migrate_sqlite.py data/policy_center.sqlite

Nothing is copied unless every destination table is empty, so running it twice is harmless.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # the packages live next to this folder
from admin.policies import policy_center as c
from shared.db import sqlstore

def main(path):
    cfg=sqlstore.settings()
    if not cfg["password"]:
        sys.exit("CG_DB_PASSWORD is not set: put it in .env to reach the MariaDB database.")
    source=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)
    with c.connection():   # creates the tables
        pass
    prefix=sqlstore.PREFIXES.get(Path(c.DB).name,"")
    db=sqlstore.Maria(dict(cfg,prefix=prefix))
    try:
        db.execute("BEGIN IMMEDIATE")
        known={r[0] for r in db.run("SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE()")}
        work=[]
        for (name,) in source.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
            count=source.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            if not count:
                continue
            if prefix+name not in known:
                print(f"skipped {name}: {count} rows, no such table in MariaDB")
            elif db.run(f"SELECT 1 FROM `{prefix}{name}` LIMIT 1").fetchone():
                sys.exit(f"{name} already has rows in MariaDB. Nothing was copied.")
            else:
                work.append(name)
        for name in work:
            columns=[r[1] for r in source.execute(f'PRAGMA table_info("{name}")')]
            rows=source.execute(f'SELECT * FROM "{name}"').fetchall()
            marks=",".join(["%s"]*len(columns))
            db.run(f"INSERT INTO `{prefix}{name}`({','.join('`'+k+'`' for k in columns)}) VALUES({marks})",rows,True)
            print(f"copied {name}: {len(rows)} rows")
        db.commit()
    finally:
        db.close()

if __name__=="__main__":
    main(*sys.argv[1:])
