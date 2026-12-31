"""Read-only cross-check. A connection-scoped lock proves both clients see the same DB."""
from contextlib import closing
from pathlib import Path
import secrets
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/start/local'))
import local_portal as app
import dev_maria as m
import local_admin


def check():
    m.ensure_server()
    m.enable()
    with closing(m.sqlstore.reader(app.p.DB)) as db, closing(m.sqlstore.reader(app.p.ADMIN)) as admin:
        assert db.prefix=='portal_' and admin.prefix=='admin_'
        assert db.run('SELECT DATABASE()').fetchone()[0]=='callharu_dev'
        owner=db.run('SELECT CONNECTION_ID()').fetchone()[0]
        if m.PRIVATE:
            lock=sys.argv[1]
            assert db.run('SELECT IS_USED_LOCK(%s)',(lock,)).fetchone()[0]==int(sys.argv[2])
        else:
            lock='devcheck_'+secrets.token_hex(12)
            assert db.run('SELECT GET_LOCK(%s,0)',(lock,)).fetchone()[0]==1
            try:
                subprocess.run(m.SSH+[m.SERVER,f'docker exec callharu-dev-8030 python tests/verify_shared_dev.py {lock} {owner}'],check=True)
            finally:
                db.run('SELECT RELEASE_LOCK(%s)',(lock,))
        assert db.execute("SELECT COUNT(*) FROM businesses WHERE login IN ('joy1','joy2')").fetchone()[0]==2
        users=db.execute('SELECT id FROM businesses').fetchall()
        for uid, in users:
            profile=local_admin.customer(db,uid)
            saved=local_admin.saved(app.p,uid)
            local_admin.content(profile,saved)
            local_admin.line_status(app.p,uid,profile,saved)
        print('server' if m.PRIVATE else 'local','customers',len(users),'admins/staff',
              admin.execute('SELECT COUNT(*) FROM accounts').fetchone()[0],'same DB verified')


if __name__=='__main__':
    check()
