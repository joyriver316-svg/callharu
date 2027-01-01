"""Run with NODE_PATH pointing to Playwright. No live tenant or applicant is touched."""
import os
from pathlib import Path
import secrets
import socket
from shared.db import sqlstore
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI
from admin.policies import policy_center as center
from app import callharu_portal as portal


def run():
    with tempfile.TemporaryDirectory() as folder,socket.socket() as sock,socket.socket() as auth_sock:
        folder=Path(folder)
        from docx import Document
        document=Document()
        document.add_paragraph('조식은 오전 일곱 시부터 아홉 시까지 제공됩니다.')
        document.save(folder/'sample.docx')
        import base64
        for suffix,line in [('bookingAnswer','조식은 예약이 필요 없습니다.'),('bookingAsk','조식은 미리 예약해야 하나요?'),('breakfastQuestion','조식은 얼마인가요?'),('deposit','계약금은 여행 요금의 십 퍼센트입니다.'),('depositQuestion','여행 계약금은 얼마인가요?'),('policy','주차는 무료입니다.'),('question','주차 요금은 얼마인가요?')]:
            audio=portal.speech.audio(line,'F1',1.0)
            (folder/('sample.docx.'+suffix)).write_bytes(base64.b64decode(audio))
        token=secrets.token_urlsafe(32)
        admin=folder/'admin'
        pw=secrets.token_urlsafe(18)
        auth_app=FastAPI()
        center.access.install(auth_app,True)
        auth_sock.bind(('127.0.0.1',0))
        auth=uvicorn.Server(uvicorn.Config(auth_app,log_level='warning'))
        auth_thread=threading.Thread(target=auth.run,kwargs={'sockets':[auth_sock]},daemon=True)
        with sqlstore.connect(admin) as db:
            db.executescript(center.access.SCHEMA)
            for uid,key,login,name in [(1,token,'manager','운영팀'),(2,'reader','viewer','상담팀 테스트')]:
                db.execute('INSERT INTO accounts VALUES(?,?,?,?,?,1)',(uid,login,name,center.access.password(pw),uid==1))
                db.execute('INSERT INTO sessions VALUES(?,?,?)',(portal.digest(key),uid,time.time()+600))
        db.close()
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        with (patch.object(center,'DB',admin),patch.object(portal.lead_desk,'AUTH_PORT',auth_sock.getsockname()[1]),
              patch.object(portal,'DB',folder/'app'),patch.object(portal,'ADMIN',admin),
              patch.object(portal.lead_alerts.delivery,'mail') as mail,
              patch.object(portal.lead_alerts.delivery,'kakao') as kakao,
              patch('admin.models.policy_providers.secrets.randbelow',return_value=123456)):

            server=uvicorn.Server(uvicorn.Config(portal.app,log_level='warning'))
            thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
            auth_thread.start()
            thread.start()
            try:
                for _ in range(150):
                    if server.started and auth.started:break
                    time.sleep(.05)
                assert server.started
                subprocess.run(['node',str(Path(__file__).with_name('test_portal.cjs'))],env=dict(os.environ,PORTAL_FIXTURE=url,STUDIO_DOC=str(folder/'sample.docx'),
                       FIXTURE_PW=pw,PORTAL_FIXTURE_ADMIN=token),check=True,timeout=530)
                assert mail.call_count==3
                assert kakao.call_count==3
                assert mail.call_args.args[3]['SMTP_PASSWORD']=='private-test-password'
                assert kakao.call_args_list[0].args[3]['SOLAPI_TEMPLATE_ID']=='template01'
                assert kakao.call_args_list[1].args[3]['SOLAPI_TEMPLATE_ID']=='applicant01'
                assert kakao.call_args.args[3]['SOLAPI_TEMPLATE_ID']=='stage01'
                assert kakao.call_args.kwargs['receipt'] is True
                assert mail.call_args.args[0]=='guest@example.org'
                from app.dashboard.studio_automation import tick
                from app.dashboard.studio_growth import local_day
                now=portal.now()
                stop=threading.Event()
                with portal.database(True) as db:
                    uid=db.execute('SELECT uid FROM studio_growth LIMIT 1').fetchone()[0]
                    db.execute("REPLACE INTO owner_schedule VALUES(?,1,0,0,9,'','',?)",(uid,now))
                tick(portal,stop)
                tick(portal,stop)
                with portal.database(True) as db:
                    rows=db.execute("SELECT state,detail FROM owner_runs WHERE uid=? AND kind='voice'",(uid,)).fetchall()
                    print('Scheduled voice',list(map(tuple,rows)))
                    assert len(rows)==1 and rows[0][0]=='완료' and '6건' in rows[0][1]
                    tomorrow=portal.now()+86400
                    db.execute("UPDATE owner_schedule SET daily=0,weekday=?,sendhour=0,email='owner@example.org',kakao='01000000000' WHERE uid=?",(local_day(tomorrow).weekday(),uid))
                    db.execute("REPLACE INTO report_templates VALUES(1,'weekly01','verify01')")
                with patch.object(portal,'now',return_value=tomorrow):
                    tick(portal,stop)
                    tick(portal,stop)
                assert mail.call_count==4 and kakao.call_count==4
                report=mail.call_args.kwargs['receipt'][1]
                assert mail.call_args.args[0]=='owner@example.org'
                assert kakao.call_args.args[2]==report and kakao.call_args.args[3]['SOLAPI_TEMPLATE_ID']=='weekly01'
                print('Weekly mock report',report)
            finally:
                server.should_exit=True
                auth.should_exit=True
                auth_thread.join(10)
                thread.join(20)


if __name__=='__main__':
    run()
