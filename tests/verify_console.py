"""Exercise the local admin console with disposable accounts and server MariaDB schemas."""
from pathlib import Path
import json, os, secrets, socket, subprocess, sys, tempfile, threading, time
ROOT=Path(__file__).resolve().parents[1]


def run(cfg):
    sys.path.insert(0,str(ROOT/'scripts/start/local'))
    import local_portal as dev
    import dev_desk, local_learning, uvicorn
    from admin.policies import policy_center
    from phone.kat import kat_phone
    p=dev.p
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        folder=Path(tmp)
        p.DB=folder/'callharu-beta'
        p.ADMIN=policy_center.DB=folder/'policy_center'
        from shared.db import sandbox
        if cfg!=sandbox.allocate('console'):
            raise RuntimeError('Dedicated console test schema required')
        dev.sqlstore.local_binding=(folder.resolve(),cfg)
        with p.database() as db:
            if cfg:
                db.execute('CREATE TABLE IF NOT EXISTS shop_data(uid INTEGER PRIMARY KEY CHECK(uid>0),payload TEXT NOT NULL,version INTEGER NOT NULL)')
            db.executescript(p.SCHEMA+p.lead_alerts.SCHEMA)
            p.studio_history.migrate(db)
            p.lead_alerts.lead_receipts.migrate(db)
            for uid in (1,2):
                v=dict(sector='음식점',shop='테스트 매장 '+str(uid),first='안녕하세요',last='감사합니다',voice='F1')
                db.execute('INSERT INTO businesses VALUES(?,?,?,?,?)',(uid,'sample'+str(uid),b'',b'',json.dumps(dict(v,rules=[]))))
                store=local_learning.get(folder/f'shop-{uid}.json')
                store.save(v,[['주차','1시간 무료입니다.','주차 요금은 얼마인가요?']],1)
                store.record('수저를 주나요?',dict(review=True,topic='기타',answer='확인이 필요합니다.'))
            dev_desk.manage_tasks(p,db,1,'add',dict(kind='직원 확인',label='검토',note='식기'))
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        # The desktop gateway sends staff sign-in to the shared development service.
        # Use the local authenticated service bound to our isolated test schema.
        console = dev.local_service(p, ROOT)
        p.lead_desk.AUTH_PORT=port
        async def app(scope,receive,send):
            scope['headers']=[(k,v.replace(str(port).encode(),b'8030') if k in (b'host',b'origin') else v) for k,v in scope['headers']]
            await console(scope,receive,send)
        server=uvicorn.Server(uvicorn.Config(app,lifespan='off',log_level='error'))
        t=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        t.start()
        try:
            for _ in range(100):
                if server.started:break
                time.sleep(.05)
            subprocess.run([os.getenv('BROWSER_PYTHON','python'),'-X','utf8',str(Path(__file__).resolve()),f'http://127.0.0.1:{port}'],check=True,timeout=100)
            backup_folder=next((folder/'backups').iterdir())
            if cfg:
                assert (backup_folder/'callharu.sql').stat().st_size>0
            assert not any(token in (backup_folder/'callharu.sql').read_bytes()
                           for token in (b'INSERT INTO `portal_sessions`',b'INSERT INTO `admin_sessions`'))
            assert kat_phone.service('4312')['project']==1
            import local_admin
            store=local_learning.get(folder/'shop-1.json')
            assert local_admin.line_status(p,1,{},store.data)=='적용 완료'
            store.save(store.data['values'],[['주차','유료입니다.','주차 요금은 얼마인가요?']],2)
            assert local_admin.line_status(p,1,{},store.data)=='변경 사항 미적용'
            test_call(p,port)
            print('KAT project and backup checks passed')
        finally:
            server.should_exit=True
            t.join(6)


def test_call(portal,port):
    from unittest.mock import patch
    from tests.test_kat_phone import Kat, TONE, SECRET, wav
    import base64, audioop
    from phone.kat import kat_gate
    fixture=Kat()
    fixture.url=f'http://127.0.0.1:{port}'
    audio=base64.b64encode(wav(TONE[:960])).decode()
    kat_gate.MEMORY.clear()
    with patch.dict(os.environ,CG_KAT_SECRET=SECRET), patch.object(portal.speech,'audio',return_value=audio) as synth, patch.object(portal.speech,'listen',return_value='주차 요금이 궁금합니다') as hear, fixture.dial() as ws:
        fixture.begin(ws)
        assert fixture.hear(ws,5)
        fixture.press(ws,'4312')
        assert fixture.hear(ws,5)
        for i in range(0,len(TONE),320):
            payload=base64.b64encode(audioop.lin2ulaw(TONE[i:i+320],2)).decode()
            ws.send(json.dumps(dict(event='media',media=dict(payload=payload))))
        for _ in range(48):
            ws.send(json.dumps(dict(event='media',media=dict(payload=base64.b64encode(bytes([255])*160).decode()))))
        assert fixture.hear(ws,8)
        assert hear.called and synth.call_count>=3
        assert '무료' in synth.call_args.args[0],synth.call_args.args[0]
        from websockets.exceptions import ConnectionClosedOK
        try:ws.send(json.dumps(dict(event='stop')))
        except ConnectionClosedOK:pass
        print('Mocked speech, service code, greeting and reply OK')


def browser(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        page=b.new_page(viewport={'width':1366,'height':850})
        page.set_default_timeout(15000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('dialog',lambda d:d.accept())
        page.on('response',lambda r:print(r.status,r.url) if r.status>=400 else None)
        api=page.request
        prefix=url+'/policy-auth/console/'
        headers={'Origin':url,'X-CG-Policy':'1'}
        assert api.get(prefix+'overview').status==401
        page.goto(url+'/admin')
        page.fill('[name=name]','테스트 관리자')
        page.fill('[name=login]','sampleadmin')
        page.fill('[name=password]',secrets.token_urlsafe(20))
        page.click('button[type=submit]')
        page.wait_for_selector('nav a')
        def tab(key):
            page.click('nav a[href="#'+key+'"]')
            page.wait_for_function("key=>document.title.startsWith(document.querySelector('nav [href=\"#'+key+'\"]').textContent)",arg=key)
        def get(path):
            r=api.get(prefix+path)
            assert r.ok,(r.status,r.text()[:150])
            return r.json()
        for key in ['shops','materials','answers','phone','tasks','reports','billing','sales','accounts','system','home']:
            tab(key)
            assert not page.locator('h2:has-text("화면을 열 수 없습니다")').count(),(key,page.locator('#page').inner_text())
        if os.getenv('CONSOLE_SHOT'):page.screenshot(path=str(ROOT/'.home/console-test.png'))
        page.set_viewport_size(dict(width=390,height=844))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.set_viewport_size(dict(width=1366,height=850))
        tab('answers')
        page.click('a[href="#answers/1"]')
        page.fill('textarea[name=answer]','요청하시면 드립니다.')
        page.click('[data-form=learn] button')
        page.wait_for_selector('summary:has-text("학습 완료")')
        first=get('shops/1')
        second=get('shops/2')
        assert first['inbox'][0]['state']=='learned' and second['inbox'][0]['state']=='pending'
        def post(path,body,status=200):
            r=api.post(prefix+path,data=body,headers=headers)
            assert r.status==status,(r.status,r.text()[:200])
            return r.json()
        assert post('shops/1',dict(action='test',question='수저를 주나요?'))['answer']=='요청하시면 드립니다.'
        def edit(action,answer=''):
            current=get('shops/1')
            r=current['inbox'][0]
            post('shops/1',dict(action=action,answer=answer,id=r['id'],version=r['version'],fingerprint=current['fingerprint']))
        edit('learn','새 답변')
        edit('restore')
        assert get('shops/1')['inbox'][0]['answer']=='요청하시면 드립니다.'
        post('shops/1',dict(action='connect',code='4312',fingerprint=first['fingerprint']))
        post('shops/2',dict(action='connect',code='4312',fingerprint=second['fingerprint']),409)
        post('shops/2',dict(action='approve',id=1,revision=1),404)
        post('shops/1',dict(action='approve',id=1,revision=1))
        post('shops/1',dict(action='cancel',id=1,revision=1),409)
        post('shops/1',dict(action='finish',id=1,revision=2))
        backup=post('backup',{})
        post('verify',backup)
        post('verify',{'name':'unknown'},404)
        assert get('overview')['backups']
        creds=dict(login='operator',password=secrets.token_urlsafe(16))
        assert api.post(url+'/policy-auth/accounts',data=dict(creds,name='담당자'),headers=headers).ok
        staff=api.get(url+'/policy-auth/accounts').json()
        staff_id=next(r['id'] for r in staff if r['login']=='operator')
        assert api.post(url+'/project-options/1/members',data=dict(user=staff_id,role='viewer'),headers=headers).ok
        assert any(r['action']=='담당자 계정 변경' for r in get('overview')['audit'])
        assert api.post(url+'/policy-auth/logout',data={},headers=headers).ok
        assert api.post(url+'/policy-auth/login',data=creds,headers=headers).ok
        assert api.get(prefix+'overview').status==403
        assert len(api.get(url+'/project-options').json())==1
        assert api.post(prefix+'backup',data={},headers=headers).status==403
        assert not errors,errors
        b.close()
        print('11 tabs, layout, staff permissions, training, phone mapping, tasks OK')


if __name__=='__main__':
    if len(sys.argv)==1:
        from verify_dev_maria import main
        main()
    else:
        browser(sys.argv[1])
