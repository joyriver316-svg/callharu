"""Disposable MariaDB for admin UI and restore/login tests. No shared DB writes."""
import asyncio
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import json
from contextlib import contextmanager
import pymysql
import verify_console

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'scripts/start/local'),str(ROOT)]
import local_portal as dev
import dev_maria
from scripts.diagnostics.check_dev_login import request

docker=['docker','--context','desktop-linux']


@contextmanager
def database():
    password=secrets.token_hex(32)
    env=dict(os.environ,MARIADB_PASSWORD=password,MARIADB_ROOT_PASSWORD=secrets.token_hex(32))
    cid=subprocess.check_output(docker+['run','-d','--rm','-p','127.0.0.1:33308:3306',
        '-e','MARIADB_USER=callharu_qa','-e','MARIADB_DATABASE=callharu_qa','-e','MARIADB_PASSWORD',
        '-e','MARIADB_ROOT_PASSWORD','mariadb:11.4','--character-set-server=utf8mb4','--collation-server=utf8mb4_bin'],env=env,text=True).strip()
    cfg=dict(host='127.0.0.1',port=33308,user='callharu_qa',database='callharu_qa',password=password)
    try:
        for _ in range(60):
            try:
                with pymysql.connect(**cfg,connect_timeout=2) as db:
                    cur=db.cursor()
                    cur.execute('SELECT @@hostname')
                    assert cid.startswith(cur.fetchone()[0])
                    break
            except pymysql.MySQLError:
                time.sleep(.5)
        else:
            raise RuntimeError('QA timeout')
        yield cfg,docker+['exec','-i',cid,'sh','-c']
    finally:
        subprocess.run(docker+['stop','-t','3',cid],check=True)


async def restore(cfg,cmd):
    import sqlite3
    import re
    from contextlib import closing
    folder=sorted((dev.directory/'backups').glob('*/callharu.sql'))[-1]
    raw=folder.read_bytes()
    assert not re.search(b'INSERT INTO .(?:admin|portal)_sessions.',raw)
    subprocess.run(cmd+['MYSQL_PWD=$MARIADB_ROOT_PASSWORD mariadb -uroot callharu_qa'],
                   input=raw.replace(b'DEFINER=`callharu`@',b'DEFINER=`callharu_qa`@'),check=True)
    dev_maria.enable(dev.directory,cfg)
    dev.prepare()
    p=dev.p
    with closing(sqlite3.connect(p.DB.as_uri()+'?mode=ro',uri=True)) as source:
        for login in ['joy1','joy2']:
            pw=secrets.token_urlsafe(24)
            query='SELECT salt,pw,profile FROM businesses WHERE login=?'
            original=source.execute(query,(login,)).fetchone()
            with p.database(True) as db:
                assert db.cfg['database']=='callharu_qa' and db.execute(query,(login,)).fetchone()==original
                db.execute('UPDATE businesses SET pw=? WHERE login=?',(p.password(pw,original[0]),login))
            headers,result=await request('/api/login',dict(login=login,password=pw))
            assert result['ok']
            cookie=headers[b'set-cookie'].split(b';')[0].decode()
            _,profile=await request('/api/me',cookie=cookie)
            assert profile['profile']==json.loads(original[2])
            await request('/api/logout',{},cookie)
            print(login,'original salt/hash/profile match, QA-only password login/me/logout passed')


if __name__=='__main__':
    with database() as (cfg,cmd):
        if '--restore' in sys.argv:
            asyncio.run(restore(cfg,cmd))
        else:
            def dump(path):
                with path.open('wb') as out:
                    subprocess.run(cmd+['MYSQL_PWD=$MARIADB_PASSWORD mariadb-dump -ucallharu_qa --single-transaction --ignore-table-data=callharu_qa.admin_sessions --ignore-table-data=callharu_qa.portal_sessions callharu_qa'],stdout=out,check=True)
            dev_maria.dump=dump
            verify_console.run(cfg)
