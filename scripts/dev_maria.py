"""Dedicated loopback database. Never read the server .env or fall back to it."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import time

from shared import sqlstore

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/development'
KEY = ROOT / '.home/remote-dev.key'
PRIVATE = os.getenv('ANSWERLY_PRIVATE_APP')=='1'


def config():
    return dict(host='127.0.0.1', port=33307 if PRIVATE else 33309, database='answerly_dev',
                user='answerly_dev', password=KEY.read_text('ascii').strip())


def enable(directory=DATA, cfg=None):
    cfg = cfg or config()
    if (cfg['host'],cfg['database'],cfg['user'],cfg['port']) not in (
        ('127.0.0.1','answerly_dev','answerly_dev',33307 if PRIVATE else 33309),
        ('127.0.0.1','answerly_qa','answerly_qa',33308)):
        raise RuntimeError('Only the dedicated local database is allowed')
    sqlstore.local_binding = (directory.resolve(), cfg.copy())


SSH = ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=8',
       '-o','UserKnownHostsFile='+str(ROOT/'.home/answerly_known_hosts'),
       '-o','StrictHostKeyChecking=yes','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3']
SERVER = 'knowlearn@175.126.146.186'
tunnel = None
LAB_PORT = 33311
VOICE_PORT = 33312



def ensure_server():
    global tunnel
    import pymysql
    cfg=config()
    for attempt in range(30):
        try:
            with pymysql.connect(**cfg,connect_timeout=2,read_timeout=5) as db:
                cur=db.cursor()
                cur.execute('SELECT DATABASE(),CURRENT_USER(),@@hostname')
                name,user,host=cur.fetchone()
                if (name,user.split('@')[0],host)!=('answerly_dev','answerly_dev','25662051cc49'):
                    raise RuntimeError('Unexpected development server')
            return
        except pymysql.err.OperationalError as err:
            if err.args[0] not in (2003,2013,2006) or attempt==29:
                raise
            if not PRIVATE and attempt==0 and (not tunnel or tunnel.poll() is not None):
                tunnel=subprocess.Popen(SSH+['-o','ExitOnForwardFailure=yes','-N','-L',
                    '127.0.0.1:33309:127.0.0.1:33307',
                    '-L',f'127.0.0.1:{LAB_PORT}:/home/knowlearn/answerly-dev-db/manager/ipc/admin.sock',
                    '-L',f'127.0.0.1:{VOICE_PORT}:/home/knowlearn/answerly-dev-db/app/.home/private-voice/api.sock',SERVER],stdin=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            time.sleep(.45)


def dump(path):
    command = ('docker exec answerly-dev-mariadb sh -c '
               "'MYSQL_PWD=$MARIADB_PASSWORD exec mariadb-dump -uanswerly_dev --single-transaction "
               '--quick --hex-blob --no-tablespaces --ignore-table-data=answerly_dev.portal_sessions '
               "--ignore-table-data=answerly_dev.admin_sessions answerly_dev'")
    with path.open('xb') as out:
        if PRIVATE:
            subprocess.run(['mariadb-dump','-h','127.0.0.1','-P33307','-uanswerly_dev','--single-transaction',
                            '--quick','--hex-blob','--no-tablespaces','--ignore-table-data=answerly_dev.portal_sessions',
                            '--ignore-table-data=answerly_dev.admin_sessions','answerly_dev'],
                           env=dict(os.environ,MYSQL_PWD=config()['password']),stdout=out,check=True,timeout=120)
        else:
            subprocess.run(SSH+[SERVER,command],stdout=out,check=True,timeout=120)
    if b'Dump completed' not in path.read_bytes()[-256:]:
        raise ValueError('Incomplete development dump')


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

