"""Dedicated loopback database. Never read the server .env or fall back to it."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import subprocess
import time

from shared.db import sqlstore

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / 'data/development'
KEY = ROOT / '.home/remote-dev.key'
PRIVATE = os.getenv('CALLHARU_PRIVATE_APP')=='1'


def config():
    return dict(host='127.0.0.1', port=33317 if PRIVATE else 33309, database='callharu_dev',
                user='callharu_dev', password=KEY.read_text('ascii').strip())


def enable(directory=DATA, cfg=None):
    cfg = cfg or config()
    if (cfg['host'],cfg['database'],cfg['user'],cfg['port']) not in (
        ('127.0.0.1','callharu_dev','callharu_dev',33317 if PRIVATE else 33309),
        ('127.0.0.1','callharu_qa','callharu_qa',33308)):
        raise RuntimeError('Only the dedicated local database is allowed')
    sqlstore.local_binding = (directory.resolve(), cfg.copy())


SSH = ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=8',
       '-o','UserKnownHostsFile='+str(ROOT/'.home/callharu_known_hosts'),
       '-o','StrictHostKeyChecking=yes','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3']
SERVER = 'knowlearn@175.126.146.186'
tunnel = None
LAB_PORT = 33311
# The development server's models (admin/models/dev_engine.py). 33312 led to the retired private-voice
# container; a tunnel started before this change may still hold that port, so it is not reused.
VOICE_PORT = 33313
ENGINE = '/home/knowlearn/callharu-dev/data/dev-engine'
voice = None


def voice_tunnel():
    """This PC's 127.0.0.1 only -> the development server's engine socket. No server port."""
    global voice
    with closing(socket.socket()) as probe:
        probe.settimeout(1)
        if probe.connect_ex(('127.0.0.1',VOICE_PORT))==0:
            return
    if voice is None or voice.poll() is not None:
        voice=subprocess.Popen(SSH+['-o','ExitOnForwardFailure=yes','-N','-L',
            f'127.0.0.1:{VOICE_PORT}:{ENGINE}/api.sock',SERVER],stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def voice_key(path):
    """Copy the engine's request key over SSH. It is never printed. True when the file changed."""
    done=subprocess.run(SSH+[SERVER,'cat '+ENGINE+'/access.key'],stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=25,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if done.returncode or len(done.stdout)!=32:
        return False
    if path.is_file() and path.read_bytes()==done.stdout:
        return False
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(done.stdout)
    return True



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
                if (name,user.split('@')[0],host)!=('callharu_dev','callharu_dev','deaf0ef3b947'):
                    raise RuntimeError('Unexpected development server')
            return
        except pymysql.err.OperationalError as err:
            if err.args[0] not in (2003,2013,2006) or attempt==29:
                raise
            if not PRIVATE and attempt==0 and (not tunnel or tunnel.poll() is not None):
                tunnel=subprocess.Popen(SSH+['-o','ExitOnForwardFailure=yes','-N','-L',
                    '127.0.0.1:33309:127.0.0.1:33317',
                    '-L',f'127.0.0.1:{LAB_PORT}:/home/knowlearn/callharu-dev-db/manager/ipc/admin.sock',SERVER],stdin=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            time.sleep(.45)


def dump(path):
    command = ('docker exec callharu-dev-mariadb sh -c '
               "'MYSQL_PWD=$MARIADB_PASSWORD exec mariadb-dump -ucallharu_dev --single-transaction "
               '--quick --hex-blob --no-tablespaces --ignore-table-data=callharu_dev.portal_sessions '
               "--ignore-table-data=callharu_dev.admin_sessions callharu_dev'")
    with path.open('xb') as out:
        if PRIVATE:
            subprocess.run(['mariadb-dump','-h','127.0.0.1','-P33317','-ucallharu_dev','--single-transaction',
                            '--quick','--hex-blob','--no-tablespaces','--ignore-table-data=callharu_dev.portal_sessions',
                            '--ignore-table-data=callharu_dev.admin_sessions','callharu_dev'],
                           env=dict(os.environ,MYSQL_PWD=config()['password']),stdout=out,check=True,timeout=120)
        else:
            subprocess.run(SSH+[SERVER,command],stdout=out,check=True,timeout=120)
    if b'Dump completed' not in path.read_bytes()[-256:]:
        raise ValueError('Incomplete development dump')


def shop_db(path):
    if not sqlstore.local_binding or path.parent.resolve()!=sqlstore.local_binding[0]:
        return None
    return path.parent/'callharu-beta.sqlite'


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

