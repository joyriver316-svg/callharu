"""Shared Answerly database via loopback on the server or a pinned SSH tunnel."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import time

from shared import sqlstore

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/development'
KEY = ROOT / '.home/answerly.key'
PRIVATE = os.getenv('ANSWERLY_PRIVATE_APP')=='1'


def config():
    return dict(host='127.0.0.1', port=3306 if PRIVATE else 33310, database='answerly',
                user='answerly', password=KEY.read_text('utf8').strip() if PRIVATE else sqlstore.settings()['password'])


def enable(directory=DATA, cfg=None):
    cfg = cfg or config()
    if (cfg['host'],cfg['database'],cfg['user'],cfg['port']) not in (
        ('127.0.0.1','answerly','answerly',3306 if PRIVATE else 33310),
        ('127.0.0.1','answerly_qa','answerly_qa',33308)):
        raise RuntimeError('Expected answerly or the isolated QA database')
    sqlstore.local_binding = (directory.resolve(), cfg.copy())


SSH = ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=8',
       '-o','UserKnownHostsFile='+str(ROOT/'.home/answerly_known_hosts'),
       '-o','StrictHostKeyChecking=yes','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3']
SERVER = 'knowlearn@175.126.146.186'
tunnel = None


def ensure_server():
    global tunnel
    import pymysql
    cfg=config()
    if not cfg['password']:
        raise RuntimeError('CG_DB_PASSWORD is required')
    for attempt in range(30):
        try:
            with pymysql.connect(**cfg,connect_timeout=2,read_timeout=5) as db:
                cur=db.cursor()
                cur.execute('SELECT DATABASE(),CURRENT_USER(),@@port')
                name,user,port=cur.fetchone()
                if (name,user.split('@')[0],port)!=('answerly','answerly',3306):
                    raise RuntimeError('Unexpected Answerly database')
            return
        except pymysql.err.OperationalError as err:
            if err.args[0] not in (2003,2013,2006) or attempt==29:
                raise
            if not PRIVATE and attempt==0 and (not tunnel or tunnel.poll() is not None):
                tunnel=subprocess.Popen(SSH+['-o','ExitOnForwardFailure=yes','-N','-L',
                    '127.0.0.1:33310:127.0.0.1:3306',SERVER],stdin=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            time.sleep(.45)


def dump(path):
    args = ['--single-transaction','--quick','--hex-blob','--no-tablespaces',
            '--ignore-table-data=answerly.portal_sessions',
            '--ignore-table-data=answerly.admin_sessions','answerly']
    with path.open('xb') as out:
        if PRIVATE:
            subprocess.run(['mariadb-dump','-h','127.0.0.1','-P3306','-uanswerly',*args],
                           env=dict(os.environ,MYSQL_PWD=config()['password']),stdout=out,check=True,timeout=120)
        else:
            command = ("sed -n 's/^CG_DB_PASSWORD=//p' ~/answerly/secrets/env | "
                       "docker exec -i mariadb sh -c 'IFS= read -r MYSQL_PWD && export MYSQL_PWD && "
                       "exec mariadb-dump -uanswerly -h127.0.0.1 " + " ".join(args) + "'")
            subprocess.run(SSH+[SERVER,command],stdout=out,check=True,timeout=120)
    if b'Dump completed' not in path.read_bytes()[-256:]:
        raise ValueError('Incomplete Answerly dump')


def shop_db(path):
    if not sqlstore.local_binding or path.parent.resolve()!=sqlstore.local_binding[0]:
        return None
    return path.parent/'answerly-beta.sqlite'


def load_shop(path):
    uid=int(path.stem.split('-')[1])
    with closing(sqlstore.reader(shop_db(path))) as db:
        row=db.execute('SELECT payload,version FROM shop_data WHERE uid=?',(uid,)).fetchone()
    return (json.loads(row[0]),row[1]) if row else ({},None)


def save_shop(path,data,stamp):
    from fastapi import HTTPException
    uid=int(path.stem.split('-')[1])
    with closing(sqlstore.connect(shop_db(path))) as db, db:
        db.execute('BEGIN IMMEDIATE')
        raw=json.dumps(data,ensure_ascii=False)
        if stamp is None:
            result=db.execute('INSERT IGNORE INTO shop_data(uid,payload,version) VALUES(?,?,1)',(uid,raw))
        else:
            result=db.execute('UPDATE shop_data SET payload=?,version=version+1 WHERE uid=? AND version=?',
                              (raw,uid,stamp))
        if result.rowcount!=1:
            raise HTTPException(409,'자료가 변경되었습니다. 새로고침 후 다시 시도하세요.')
    return (stamp or 0)+1

