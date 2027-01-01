"""Console and restore tests on isolated development-server MariaDB schemas."""
import asyncio
import json
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'scripts/start/local'), str(ROOT), str(ROOT/'tests')]
from shared.db import sandbox, sqlstore
import dev_maria
import verify_console
from scripts.diagnostics.check_dev_login import request


def client(cfg, restore=False):
    # Only a newly allocated synthetic test schema can be dumped or restored.
    if cfg != sandbox.allocate('restore' if restore else 'console'):
        raise ValueError('Expected the current test schema')
    name=cfg['database']
    args=['mariadb' if restore else 'mariadb-dump','-hcallharu-dev-mariadb','-ucallharu_runner']
    if not restore:
        args += ['--single-transaction','--no-tablespaces','--hex-blob',
                 '--ignore-table-data='+name+'.admin_sessions','--ignore-table-data='+name+'.portal_sessions']
    shell='MYSQL_PWD="$(cat /run/secrets/runner)" exec '+shlex.join(args+[name])
    command=('docker run --rm -i --user "$(id -u):$(id -g)" --network callharu-dev-private --read-only --cap-drop ALL '
             '-v "$HOME/callharu-dev/secrets/test-maria-password:/run/secrets/runner:ro" '
             '--entrypoint sh mariadb:11.4 -c '+shlex.quote(shell))
    return [*dev_maria.SSH,dev_maria.SERVER,command]


def dump(cfg,path):
    with path.open('xb') as out:
        subprocess.run(client(cfg),stdin=subprocess.DEVNULL,stdout=out,timeout=120,check=True)


async def restore():
    import local_portal as dev
    p=dev.p
    with TemporaryDirectory() as temp:
        directory=Path(temp)
        source=sandbox.allocate('console')
        dest=sandbox.allocate('restore')
        login='maria_test'
        password=secrets.token_urlsafe(24)
        salt=secrets.token_bytes(16)
        profile=dict(shop='QA',sector='미용실',rules=[])
        with patch.object(p,'DB',directory/'callharu-beta'),patch.object(p,'ADMIN',directory/'policy_center'), \
             patch.object(sqlstore,'local_binding',(directory.resolve(),source)):
            with p.database() as db:
                db.executescript(p.SCHEMA+p.lead_alerts.SCHEMA)
                db.execute('INSERT INTO businesses(login,salt,pw,profile) VALUES(?,?,?,?)',
                           (login,salt,p.password(password,salt),json.dumps(profile)))
            path=directory/'test.sql'
            dump(source,path)
            with path.open('rb') as content:
                subprocess.run(client(dest,True),stdin=content,timeout=120,check=True)
            sqlstore.local_binding=(directory.resolve(),dest)
            with p.database() as db:
                assert db.cfg['database']==dest['database']
                row=db.execute('SELECT salt,pw,profile FROM businesses WHERE login=?',(login,)).fetchone()
                assert row==(salt,p.password(password,salt),json.dumps(profile))
            headers,result=await request('/api/login',dict(login=login,password=password))
            assert result['ok']
            cookie=headers[b'set-cookie'].split(b';')[0].decode()
            _,info=await request('/api/me',cookie=cookie)
            assert info['profile']==profile
            await request('/api/logout',{},cookie)
            print('MariaDB isolated backup, restore, login and logout OK')


def main():
    if '--restore' in sys.argv:
        asyncio.run(restore())
    else:
        cfg=sandbox.allocate('console')
        with patch.object(dev_maria,'dump',lambda path:dump(cfg,path)):
            verify_console.run(cfg)


if __name__=='__main__':
    main()
