"""Exercise S03 against installed offline models and an isolated local database."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
START="""
import sys
sys.path.insert(0,'scripts')
import local_mic as m
import http.server, threading, json, secrets
from quality import auth as quality_auth
from fastapi import HTTPException
issued={}
class TestApp(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path=="/api/callback-test/sectors"
        name,token=self.headers["Cookie"].split("=")
        login,origin,cookie=issued[token]
        assert self.headers["Origin"]==origin and name==cookie
        if login not in ("demo-one","demo-two"):
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(dict(models={"sllm":True,"llm":True},names={"sllm":"Qwen/Qwen3-8B","llm":"gpt-4o-mini"},sectors=["미용실","주차장"])).encode())

    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path=="/api/login":
            if data["password"]!="fixture-only":
                self.send_error(401)
                return
            token=secrets.token_urlsafe(32)
            origin=self.headers["Origin"]
            assert origin in ("https://dev.callharu.kr","http://127.0.0.1:8030")
            cookie="callharu_beta" if origin.startswith("https:") else "callharu_dev_8030"
            issued[token]=(data["login"],origin,cookie)
            self.send_response(200)
            self.send_header("Set-Cookie",cookie+"="+token+"; Path=/; HttpOnly; Max-Age=28800; SameSite=strict")
        elif self.path=="/api/logout":
            key,token=self.headers["Cookie"].split("=")
            _,origin,cookie=issued.pop(token)
            assert self.headers["Origin"]==origin and key==cookie
            self.send_response(200)
        else:
            self.send_error(404)
            return
        self.end_headers()
    def log_message(self,*args): pass
upstream=http.server.HTTPServer(("127.0.0.1",0),TestApp)
threading.Thread(target=upstream.serve_forever,daemon=True).start()
import http.client
def stub(expected):
    def connect(host,timeout):
        assert host==expected
        return http.client.HTTPConnection("127.0.0.1",upstream.server_port,timeout=timeout)
    return connect
quality_auth.HTTPSConnection=stub(quality_auth.DEV)
quality_auth.HTTPConnection=stub(quality_auth.LOCAL)
real_call=m.quality_live.call
attempts=set()
from quality.diagnostics import decode_failure, failure
def wrapped(reason):
    exc=HTTPException(503)
    exc.provider_status,exc.signal=decode_failure(json.dumps(dict(detail='답변을 받지 못했습니다. ('+reason+')')).encode())
    return exc
assert failure(wrapped('HTTP 429'))['stop']
assert not failure(wrapped('HTTP 401'))['retryable']
assert failure(wrapped('TimeoutError'))['timeout']
assert failure(wrapped('unknown HTTP 429'))['providerStatus'] is None
assert failure(wrapped('HTTP 504'))['timeout']
def trial(session,path,data=None):
    if path=="sectors":
        return real_call(session,path,data)
    if issued[session.value][0] not in ("demo-one","demo-two"):
        raise HTTPException(404)
    if path=="start":
        return dict(id=data["model"],prompt="test-prompt",greeting="인사")
    if path=="say":
        if data["id"] not in attempts:
            attempts.add(data["id"])
            if data["id"]=="sllm":
                raise wrapped("HTTP 502")
            raise TimeoutError
        if "여성" in data["text"]:
            if data["id"]=="sllm":
                raise wrapped("HTTP 429")
            if "recovered" not in attempts:
                attempts.add("recovered")
                raise wrapped("HTTP 503")
        return dict(answer="답변",seconds=.01)
    return dict(models={"sllm":True,"llm":True},names={"sllm":"Qwen/Qwen3-8B","llm":"gpt-4o-mini"},sectors=["미용실","주차장"])
m.quality_live.call=trial

m.HOST='127.0.0.1:18035'
m.store.DATABASE=m.Path(sys.argv[1])
m.callback=lambda **kwargs: {'mic':False,'models':{},'engines':{}}
m.uvicorn.run(m.app,host='127.0.0.1',port=18035,access_log=False)
"""

if '--mock-embedding' in sys.argv:
    print('S03 UI only: using fixture retrieval for the semantic engine')
    START=START.replace("m.HOST=", """
from quality.s03 import answers as qa
original_lookup=qa.lookup
def fixture_lookup(engine, question):
    if engine!='semantic':
        return original_lookup(engine, question)
    return qa.FAQ[0]['reply'],qa.FAQ[0]['question'],0.9
qa.lookup=fixture_lookup
m.HOST=""")
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    proc=subprocess.Popen([sys.executable,'-B','-c',START,str(Path(tmp)/'test.sqlite')],cwd=ROOT)
    try:
        b=pw.chromium.launch(channel='chrome')
        p=b.new_page()
        p.set_default_timeout(18000)
        errors=[]
        p.on('pageerror',lambda e: errors.append(str(e)))
        url='http://127.0.0.1:18035/'
        for attempt in range(60):
            assert proc.poll() is None
            try:
                if p.request.get(url).ok:
                    break
            except Exception:
                time.sleep(.15)
        p.goto(url+'#tests')
        def submit(name,password='fixture-only'):
            p.fill('#accountId',name)
            p.fill('#accountPassword',password)
            p.click('#accountSubmit')
        assert p.input_value('#accountTarget')=='dev'
        assert p.request.post(url+'quality/login',headers={'Origin':url[:-1]},data=dict(target='external',login='demo-one',password='fixture-only')).status==422
        submit('demo-one','bad-input')
        p.get_by_text('아이디와 비밀번호를 확인하세요.',exact=True).wait_for()
        submit('demo-one')
        p.wait_for_selector('#accountDialog',state='hidden')
        assert p.inner_text('#authName')=='demo-one'
        p.reload()
        p.wait_for_selector('#authState[data-state=signedIn]')
        assert not p.is_visible('#accountDialog')
        p.click('#centerLogin')
        submit('no-access')
        p.locator('#accountError').filter(has_text='권한').wait_for()
        p.click('#accountCancel')
        assert p.inner_text('#authName')=='demo-one'
        p.click('#centerLogin')
        p.select_option('#accountTarget','local')
        submit('demo-two')
        p.wait_for_selector('#accountDialog',state='hidden')
        assert p.inner_text('#authName')=='demo-two'
        assert p.request.get(url+'quality/live-status').json()['target']=='local'
        p.click('#centerLogout')
        p.wait_for_selector('#authState[data-state=guest]')
        assert p.request.get(url+'quality/live-status').status==401
        assert p.url==url+'#tests'
        print('Login, invalid password, permissions, reload, switch, logout OK')
        # Simulate a session transition without using real credentials or calling providers.
        access=[401]
        def status(route):
            route.fulfill(status=access[0],json={'login':'demo-user','engines':['qwen','gpt']} if access[0]==200 else {})
        p.route('**/quality/live-status',status)
        p.reload()
        p.goto(url+'#tests')
        p.wait_for_selector('#centerLogin:visible')
        assert p.locator('#panel-s03 a[href*="8030"]').count()==0
        assert p.locator('#authState').inner_text()=='로그인 필요'
        p.click('#accountCancel')
        access[0]=200
        p.evaluate("window.dispatchEvent(new Event('focus'))")
        p.wait_for_selector('#authState[data-state=signedIn]')
        assert p.inner_text('#authName')=='demo-user'
        for tab in ('s01','s02','s03'):
            p.goto(url+'#'+tab)
            p.wait_for_selector('#panel-'+tab)
            assert p.inner_text('#authState').startswith('테스트 계정 연결됨')
        p.wait_for_selector('#qaRun:enabled')
        p.reload()
        p.wait_for_selector('#qaRun:enabled')
        access[0]=401
        p.click('#authRefresh')
        p.wait_for_selector('#authState[data-state=expired]')
        assert p.is_disabled('#qaRun')
        for code,state in [(403,'denied'),(503,'offline'),(401,'guest')]:
            access[0]=code
            p.click('#authRefresh')
            p.wait_for_selector('#authState[data-state='+state+']')
        p.set_viewport_size({'width':390,'height':844})
        assert p.evaluate('document.documentElement.scrollWidth')<=390
        p.set_viewport_size({'width':1200,'height':900})
        p.goto(url+'#tests')
        p.click('#catalog [href="#s03"]')
        assert p.locator('#qaSector option').count()==9
        sectors=p.locator('#qaSector option').all_text_contents()
        cases=set()
        for sector in sectors:
            p.select_option('#qaSector',sector)
            cases.add(p.inner_text('#qaQuestion'))
            assert p.is_disabled('#qaRun') # no account in this isolated browser
        assert len(cases)==9
        p.goto(url+'#s01')
        for sector in sectors:
            p.select_option('#sector',sector)
            assert p.locator('#lines blockquote').count()>=2
        p.goto(url+'#s02')
        for sector in sectors:
            p.select_option('#stSector',sector)
            assert p.locator('#stPrompt option').count()>=2
            assert p.input_value('#stAnswer')
        p.goto(url+'#s03')
        p.select_option('#qaSector','미용실')
        p.select_option('#qaCase',label='로컬 예시 · 커트 가격')
        assert p.locator('#tabs a').count()==5
        p.click('#qaRun')
        p.wait_for_selector('#qaResult section')
        assert p.locator('#qaResult .steps > div').count()==4
        assert '근거 부족' in p.inner_text('#qaResult')
        p.check('#qaModels [value=llm]')
        p.fill('#qa-llm','커트는 3만원 샴푸 포함은 5만원 <i>오답</i>')
        p.click('#qaRun')
        p.wait_for_selector('#qaResult section')
        assert p.locator('#qaResult article').count()==3
        assert p.locator('#qaResult i').count()==0
        assert '실패' in p.locator('#qaResult article').last.inner_text()
        p.click('#qaResult [data-fix]')
        p.wait_for_selector('#record')
        assert p.input_value('#issue')=='S03'
        p.click('#record')
        p.wait_for_selector('#events [data-open]')
        p.goto(url+'#tests')
        p.reload()
        p.click('#accountCancel')
        p.click('#catalog [data-open] .badge')
        p.click('#detail [data-repeat]')
        assert '오답' in p.input_value('#qa-llm')
        p.fill('#qa-llm','커트는 2만원, 샴푸 포함은 25,000원입니다.')
        p.uncheck('#qaModels [value=keyword]')
        p.click('#qaRun')
        p.wait_for_selector('#qaResult section')
        assert '2 / 2 답변 통과' in p.inner_text('#qaResult')
        p.click('#tabs [href="#tests"]')
        p.click('#catalog [data-history=S03]')
        assert p.locator('#list input').count()==3
        for i in range(2):
            p.locator('#list input').nth(i).check()
        p.click('#compare')
        assert 'LLM 입력 실패 → 통과' in p.inner_text('#detail')
        p.unroute('**/quality/live-status')
        p.click('#centerLogin')
        submit('demo-one')
        p.wait_for_selector('#accountDialog',state='hidden')
        p.click('#tabs [href="#tests"]')
        p.click('#catalog [href="#s04"]')
        assert p.locator('#speedSector option').count()==9
        p.click('#speedGuide summary')
        assert p.locator('#speedGuide tbody tr').count()==8
        p.select_option('#speedSector',label='주차장')
        p.click('#speedRun')
        p.wait_for_selector('#speedResult section')
        result=p.request.get(url+'quality').json()['runs'][0]
        assert result['sector']=='주차장' and result['result']=='보류'
        p.click('#speedResult [data-json]')
        import json
        assert json.loads(p.input_value('#jsonText'))==result
        p.click('#jsonClose')
        first,second=result['rows']
        assert '공급자 HTTP 502' in p.inner_text('#speedResult')
        assert '재시도 성공' in p.inner_text('#speedResult')
        assert first['errors503']==1 and first['first']==0 and first['recovered']==1
        assert second['timeouts']==1 and second['final']==1 and second['errors503']==0
        assert first['usd']>0 and second['usd']>0 and first['retries']==1
        assert 'test-prompt' not in str(result)
        p.click('#speedResult [data-fix]')
        p.wait_for_selector('#record')
        assert p.input_value('#issue')=='S04'
        p.click('#record')
        p.wait_for_selector('#events [data-open]')
        p.click('#events [data-open]')
        p.click('#detail [data-repeat]')
        p.select_option('#speedCount','3')
        p.uncheck('#speedRetry')
        p.click('#speedRun')
        p.wait_for_selector('#speedResult section')
        record=p.request.get(url+'quality').json()['runs'][0]
        assert record['result']=='통과' and record['rows'][0]['first']==3
        p.reload()
        p.wait_for_selector('#speedLatest button')
        assert '주차장' in p.inner_text('#speedLatest')
        p.click('#panel-s04 [data-history]')
        assert p.locator('#list input').count()==2
        for i in range(2):
            p.locator('#list input').nth(i).check()
        p.click('#compare')
        assert p.locator('#detail section').count()==2
        p.click('#tabs [href="#tests"]')
        p.click('#catalog [href="#s03"]')
        p.select_option('#qaSector',label='미용실')
        p.select_option('#qaVariant','original')
        p.check('#qaRetry')
        p.click('#qaRun')
        p.wait_for_selector('#qaResult section')
        text=p.inner_text('#qaResult')
        assert '공급자 HTTP 429' in text and '재시도 대상 아님' in text, text
        assert '공급자 HTTP 503' in text and '재시도 성공' in text, text
        p.click('#qaResult [data-json]')
        saved=p.request.get(url+'quality').json()['runs'][0]
        assert json.loads(p.input_value('#jsonText'))==saved
        p.click('#jsonClose')
        a,brow=saved['rows']
        assert len(a['attempts'])==1 and len(brow['attempts'])==2
        assert a['attempts'][0]['status']==503 and a['attempts'][0]['providerStatus']==429
        print('S04 paired timing, retry, timeout, 503, history, changes, cost OK')
        assert not errors,errors
        print('S03 automatic and manual runs, history, actions and comparison OK')
        b.close()
    finally:
        proc.terminate()
        proc.wait()
