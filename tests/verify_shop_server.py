"""Run against temporary MariaDB only. No real models, accounts, calls or notifications."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app import callharu_portal as p, shop_service
from scripts.start.local import local_vectors
from shared.db import sqlstore


def verify(folder):
    p.DB = Path(folder) / 'callharu-beta'
    p.ADMIN = Path(folder) / 'policy_center'
    assert sqlstore.target(p.DB)['database'].startswith('chqa_')
    with p.database() as db:
        db.executescript(p.SCHEMA + p.lead_alerts.SCHEMA)
        p.studio_history.migrate(db)
    shop_service.install(p)
    headers = {'Origin':'https://testserver', 'X-Callharu':'1'}
    a, b = (TestClient(p.app,base_url='https://testserver',headers=headers) for _ in range(2))
    page = a.get('/app').text
    assert '개발 DB' not in page
    for name in ('local_shop.js','local_materials.js','dev_desk.js','dev_outbound.js'):
        assert page.count(name) == 1 and a.get('/portal/'+name).status_code == 200
    assert a.post('/api/shop',json={'action':'load'}).status_code == 401
    assert a.post('/api/local-shop',json={}).status_code == 404
    for client, name in [(a,'alpha'), (b,'bravo')]:
        resp = client.post('/api/join',json=dict(login=name,password=uuid4().hex,sector='음식점',shop=name))
        assert resp.status_code == 200, resp.text

    def post(action, endpoint='shop', client=a, status=200, **kw):
        r = client.post('/api/'+endpoint,json=dict(action=action,**kw))
        assert r.status_code == status, (action, r.status_code, r.text[:240])
        return r.json()

    uid = post('load')['account']
    scope = dict(account=uid, revision=0)
    values = dict(shop='별빛', sector='음식점', voice='F1', first='안녕하세요', last='감사합니다')
    rules = [dict(topic='위치',question='어디에 있나요?',answer='서울입니다.')]
    post('save',client=b,status=409,**scope,values=values,rules=rules)
    scope['revision'] = post('save',**scope,values=values,rules=rules)['revision']
    post('save',status=409,account=uid,revision=0,values=values,rules=rules)
    q = '아기 의자가 있나요?'
    result = post('publish',**scope,title='시설',kind='문서',entries=[dict(question=q,answer='두 개 있어요.')])
    scope['revision'] = result['revision']
    assert post('ask',**scope,question=q)['answer'] == '두 개 있어요.'
    assert post('load',client=b)['values'] is None
    assert post('materials',**scope)['materials'][0]['title'] == '시설'
    with p.database() as db:
        raw, version = db.execute('SELECT payload,version FROM shop_data WHERE uid=?',(uid,)).fetchone()
        saved = json.loads(raw)
        saved['values']['shop'] = '외부 변경'
        db.execute('UPDATE shop_data SET payload=?,version=? WHERE uid=?',(json.dumps(saved),version+1,uid))
    assert post('load')['values']['shop'] == '외부 변경'
    q = '색연필이 있나요?'
    assert post('ask',**scope,question=q)['review']
    row = post('review',**scope)['rows'][0]
    post('learn',**scope,id=row['id'],version=row['version'],answer='세 자루 있습니다.')
    assert post('ask',**scope,question=q)['answer'] == '세 자루 있습니다.'
    post('graph',**scope,status=404)
    assert post('sample',**scope,name='메뉴 및 가격표')['content']
    assert post('save','dev-style',voice='F2',speed=1.1,before=['F1',1,None],tone='친절',greeting='반갑습니다')['ok']
    assert post('ask',**scope,question=q)['answer'].startswith('문의해 주셔서 감사합니다.')
    post('remove',**scope,id=result['materials'][0]['id'])
    scope['revision'] += 1
    assert post('materials',**scope)['materials'] == []
    assert not post('list','dev-tasks')['items']
    items = post('add','dev-tasks',kind='직원 확인',label='예시 고객',note='확인 요청')['items']
    assert items[0]['state'] == '대기' and not post('list','dev-tasks',client=b)['items']
    assert not post('open','dev-outbound')['history']
    with p.database() as db:
        db.execute('''INSERT INTO store_bookings(id,uid,source,mode,status,start_at,version,created_at,updated_at)
                      VALUES(1,?,'demo','test','confirmed',?,3,1,1)''',(uid,p.now()+86400))
    attempt = dict(scenario='예약 확인',token=str(uuid4()),task='b1',revision=3,path=['pick','yes','change'])
    post('simulate','dev-outbound',client=b,status=409,**attempt)
    result = post('simulate','dev-outbound',**attempt)
    assert post('simulate','dev-outbound',**attempt)['job'] == result['job']
    assert result['result']
    assert len(post('open','dev-outbound')['history']) == 1
    assert not post('open','dev-outbound',client=b)['history']
    with p.database() as db:
        assert tuple(db.execute('SELECT status,version FROM store_bookings WHERE id=1').fetchone()) == ('confirmed',3)
    if '--browser' in sys.argv:
        browser_check(a)
    print('PASS: server assets, login, shop isolation, versions, materials, learning and simulated calls')


def browser_check(client):
    """Route every request to the temporary test app, never to a live site."""
    from playwright.sync_api import sync_playwright

    def handle(route):
        request = route.request
        if not request.url.startswith('https://testserver/'):
            return route.abort()
        headers = {k:v for k,v in request.headers.items() if k in ('content-type','x-booking-session')}
        response = client.request(request.method,request.url,headers=headers,content=request.post_data_buffer)
        if response.status_code >= 400:
            errors.append((request.url,response.status_code))
        route.fulfill(status=response.status_code,body=response.content,
                      content_type=response.headers.get('content-type','text/plain'))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome')
        page = browser.new_page()
        page.set_default_timeout(4500)
        errors = []
        page.on('pageerror',lambda error: errors.append(str(error)))
        page.route('**/*',handle)
        for route, selector in [('', '#lsForm'), ('materials','#lmRows'), ('prices','#lmRows'),
                                ('scenarios','#lmRows'), ('review','.lrBar'), ('tasks','#ddTask'),
                                ('outbound','#obStart'), ('models','.ob'), ('style','#ddStyle'),
                                ('test','#output'), ('bookings','.sb-sections')]:
            page.goto('https://testserver/app#'+route)
            try:
                page.locator(selector).first.wait_for(state='attached',timeout=4000)
            except Exception:
                print(route, errors, page.locator('body').inner_text()[:500])
                raise
            if not route:
                page.locator('#lsForm [name="shop"]').fill('햇살식당')
                page.locator('#lsSave').click()
                page.locator('#lsPreview').wait_for()
                page.reload()
                assert page.locator('#lsForm [name="shop"]').input_value() == '햇살식당'
            if route == 'outbound':
                page.set_viewport_size({'width':375,'height':812})
                page.locator('[data-case="2"]').click()
                page.locator('#obVoice').uncheck()
                page.locator('#obStart').click()
                for answer in ('pick','yes','good'):
                    page.locator('[data-reply="'+answer+'"]').click()
                page.locator('#obResult').get_by_text('만족',exact=False).first.wait_for()
                page.set_viewport_size({'width':1280,'height':800})
            assert '개발 DB' not in page.locator('body').inner_text()
            assert not errors, errors
        browser.close()
        print('PASS: owner browser routes')


if __name__ == '__main__':
    with TemporaryDirectory() as folder, patch.object(local_vectors, 'encoder', return_value=None), patch.object(p.speech, '_complete',return_value='0'):
        verify(folder)
