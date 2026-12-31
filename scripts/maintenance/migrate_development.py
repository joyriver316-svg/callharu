"""One-time copy from stopped local development files. No production settings."""
import hashlib
import json
import re
import shutil
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root), str(root / 'scripts/start/local')]
import dev_maria as dev
from shared.db import sqlstore

FILES = ('callharu-beta.sqlite','policy_center.sqlite')


def snapshot():
    base=dev.ROOT/'.home'/datetime.now().strftime('pre-maria-%Y%m%d-%H%M%S')
    base.mkdir()
    shutil.copytree(dev.DATA,base/'development')
    shutil.copy2(dev.ROOT/'.home/booking-sqlite.key',base)
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    hashes={str(p.relative_to(base)):digest(p) for p in base.rglob('*') if p.is_file()}
    for name,h in hashes.items():
        src=dev.ROOT/('.home' if name=='booking-sqlite.key' else 'data')/name
        if digest(src)!=h:
            raise RuntimeError('Source changed during backup')
    (base/'manifest.json').write_text(json.dumps(hashes),'utf8')
    print('Snapshot',base,len(hashes))
    return base/'development'


def transfer(action):
    if dev.config()['database'] != 'callharu_qa':
        raise RuntimeError('Legacy SQLite import disabled for the shared Callharu database')
    dev.ensure_server()
    dev.enable()
    directory=snapshot() if action=='copy' else dev.DATA
    with closing(sqlstore.connect(dev.DATA/FILES[0])) as db:
        if action!='verify':
            for name, in db.run('SHOW TABLES'):
                if not name.startswith(('portal_','admin_')) or db.run(f'SELECT 1 FROM `{name}` LIMIT 1').fetchone():
                    raise RuntimeError('Refusing nonempty database')
        batches=[]
        triggers=[]
        for file in FILES:
            with closing(sqlite3.connect((directory/file).as_uri()+'?mode=ro',uri=True)) as src, closing(sqlstore.connect(dev.DATA/file)) as target:
                if src.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                    raise ValueError(file)
                schema=[]
                for kind,name,sql in src.execute("SELECT type,name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY type='index',rowid"):
                    sql=re.sub(r'^CREATE (UNIQUE )?(TABLE|INDEX|TRIGGER) ',r'CREATE \1\2 IF NOT EXISTS ',sql,flags=re.I)
                    if kind=='trigger':
                        triggers.append((file,sql))
                    else:
                        schema.append(sql)
                if file==FILES[0]:
                    schema.append('CREATE TABLE IF NOT EXISTS shop_data(uid INTEGER PRIMARY KEY CHECK(uid>0),payload TEXT NOT NULL,version INTEGER NOT NULL)')
                if action!='verify':
                    target.executescript(';\n'.join(schema)+';')
                for name, in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
                    tbl=target.prefix+name
                    columns=[r[1] for r in src.execute(f'PRAGMA table_info(`{name}`)')]
                    extra=db.run("SELECT extra FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=%s AND column_name='rowid'",(tbl,)).fetchone()
                    if 'VIRTUAL' not in extra[0]:
                        columns.append('rowid')
                    cols=','.join(f'`{c}`' for c in columns)
                    rows=src.execute(f'SELECT {cols} FROM `{name}`').fetchall()
                    mapped=[target.prefix+c if c.lower() in target.named() else c for c in columns]
                    batches.append((tbl,','.join(f'`{c}`' for c in mapped),rows))
                if action=='copy':
                    for name,seq in src.execute('SELECT name,seq FROM sqlite_sequence'):
                        db.run(f'ALTER TABLE `{target.prefix}{name}` AUTO_INCREMENT={seq+1}')
        shops=[]
        for path in directory.glob('shop-*.json'):
            payload=path.read_text('utf8')
            json.loads(payload)
            shops.append((int(path.stem.split('-')[1]),payload,1))
        batches.append(('portal_shop_data','uid,payload,version',shops))
        print('tables',len(batches),'rows',sum(len(b[2]) for b in batches),'triggers',len(triggers))
        if action=='schema':
            return
        with db:
            db.execute('BEGIN IMMEDIATE')
            for tbl,cols,rows in batches:
                if action=='copy' and rows:
                    params=','.join(['%s']*len(rows[0]))
                    db.run(f'INSERT INTO `{tbl}`({cols}) VALUES({params})',rows,True)
                if Counter(rows)!=Counter(db.run(f'SELECT {cols} FROM `{tbl}`').fetchall()):
                    raise ValueError('Data mismatch '+tbl)
            if db.run("SELECT count(*) FROM portal_businesses WHERE login IN ('joy1','joy2') AND length(pw)>0 AND length(salt)>0").fetchone()[0]!=2:
                raise ValueError('Missing credentials')
        for file,sql in triggers:
            if action=='copy':
                with closing(sqlstore.connect(dev.DATA/file)) as target:
                    target.executescript(sql+';')
        if db.run('SELECT count(*) FROM information_schema.triggers WHERE trigger_schema=DATABASE()').fetchone()[0]!=len(triggers):
            raise ValueError('Trigger mismatch')
        print('All rows verified including joy1/joy2, admin credentials and shops')


if __name__=='__main__':
    if sys.argv[1:] not in (['schema'],['copy'],['verify']):
        sys.exit('Expected schema, copy or verify')
    transfer(sys.argv[1])
