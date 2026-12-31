"""Local S06 regression with isolated DB. Never calls a paid API."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch,MagicMock
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import local_mic as server
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s06 import intents as s


def check_routing():
    examples=[('a',1),('b',4),('c',5),('d',2),('e',0)]
    policy=s.routing({'threshold':.5,'margin':.1,'perThousand':100})
    def search(q):
        score,gap={'b':(.5,.1),'c':(.49,.3),'d':(.8,.09),'e':(.6,.2)}[q]
        return (0 if q=='e' else 4),dict(similarity=score,margin=gap,runnerUp=3)
    with patch.object(s,'pattern',side_effect=lambda sector,rows,q:1 if q=='a' else None),patch.object(s,'semantic',side_effect=search),patch.object(s,'qwen',side_effect=['5','2']) as infer:
        row=s.run('미용실',examples,['hybrid'],None,policy)['rows'][0]
        assert [call.args[2] for call in infer.call_args_list]==['c','d']
        assert row['hits']==5 and row['bigCalls']==2 and row['bigKRW']==.2
        assert [x['reason'] for x in row['samples']]==['match','confident','low','close','confident']
    with patch.object(s,'pattern',side_effect=[None,1]),patch.object(s,'semantic',return_value=search('c')),patch.object(s,'qwen',side_effect=RuntimeError):
        row=s.run('미용실',[('c',5),('a',1)],['hybrid'],None,policy)['rows'][0]
        assert row['errors']==1 and row['hits']==1 and row['bigCalls']==1


def check():
    check_routing()
    for sector in s.store.SECTORS:
        cases=s.cases(sector)
        result=s.run(sector,cases,['pattern','embed'],None)
        assert all(not r['errors'] and len(r['samples'])==10 for r in result['rows']),result
        print(sector,[r['hits'] for r in result['rows']],flush=True)
    fake=MagicMock()
    reply=fake.getresponse.return_value
    reply.status=200
    reply.read.return_value=json.dumps(dict(choices=[dict(message=dict(content='4'))],
        usage=dict(prompt_tokens=120,completion_tokens=2,prompt_tokens_details=dict(cached_tokens=20)))).encode()
    with patch.object(s,'HTTPSConnection',return_value=fake):
        result=s.run('미용실',[('차를 가져가도 되나요?',4)],['gpt'],'mock')
        row=result['rows'][0]
        assert row['hits']==1 and abs(row['usd']-.0000177)<1e-10,row
        reply.status=429
        row=s.run('미용실',s.cases('미용실'),['gpt'],'mock')['rows'][0]
        assert row['errors']==10 and row['usd'] is None and fake.request.call_count==2


def browser():
    server.HOST='127.0.0.1:18046'
    web=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=18046,log_level='warning'))
    thread=threading.Thread(target=web.run,daemon=True)
    thread.start()
    try:
        for _ in range(150):
            if web.started:break
            time.sleep(.05)
        with sync_playwright() as pw,patch.object(s,'key',return_value=None),patch.object(s,'qwen',return_value='4'):
            b=pw.chromium.launch(channel='chrome')
            p=b.new_page()
            p.set_default_timeout(12000)
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            origin='http://'+server.HOST
            p.goto(origin+'/#s06',wait_until='networkidle')
            try:
                assert p.locator('#intentSector option').count()==9
                assert p.locator('#intentMethods [value=gpt]').is_disabled()
                assert p.request.post(origin+'/quality/intents',data=dict(sector='미용실',methods=['gpt'],ids=[0]),headers={'Origin':origin}).status==422
                p.select_option('#intentSector','병원')
                p.check('#intentMethods [value=hybrid]')
                p.check('#intentMethods [value=big]')
                p.fill('#intentThreshold','0.99')
                p.fill('#intentUnit','1000')
                p.uncheck('#intentAll')
                p.check('#intentCases input[value="0"]')
                p.fill('#intentText','<b>차</b> 가져가도 돼요?')
                p.select_option('#intentExpected','4')
                p.click('#intentStart')
                p.wait_for_selector('#intentResult .iReport')
                assert '8B 요청' in p.inner_text('#intentResult .iRoute')
                assert '단독 2원' in p.inner_text('#intentResult .iRoute')
                assert '<b>차</b>' in p.inner_text('#intentResult')
                p.click('#intentResult [data-json]')
                p.keyboard.press('Escape')
                p.click('#intentResult [data-repeat]')
                assert p.input_value('#intentSector')=='병원'
                assert p.input_value('#intentThreshold')=='0.99'
                assert p.input_value('#intentUnit')=='1000'
                p.click('#intentStart')
                p.wait_for_selector('#intentResult [data-fix="2"]')
                p.click('#intentResult [data-fix]')
                p.wait_for_selector('#fix6')
                p.click('#record')
                p.locator('#flash').filter(has_text='조치 기록을 저장').wait_for()
                p.goto(origin+'/#runs')
                p.select_option('#scenario','S06')
                p.wait_for_selector('#list input[value="2"]')
                for x in p.locator('#list input').all():x.check()
                assert p.locator('#list input:checked').count()==2
                p.click('#compare')
                p.wait_for_selector('#detail .iReport')
                assert p.locator('#detail .iReport').count()==2
                assert not errors,errors
                print('S06 browser PASS',flush=True)
            except Exception:
                print(errors,p.inner_text('#intentStatus'),p.inner_text('#flash'),p.url,flush=True)
                raise
            finally:b.close()
    finally:
        web.should_exit=True
        thread.join(5)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        s.store.DATABASE=Path(tmp)/'isolated.sqlite'
        check()
        browser()
