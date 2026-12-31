"""S06 threshold search and browser tests. No model downloads or external calls."""
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch
from playwright.sync_api import sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import local_mic as server
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s06 import intent_batch as batch
from quality.s06 import intents as s


def unit():
    assert len(batch.GRID)==len(set(batch.GRID))==120
    assert batch.DEFAULT in batch.GRID
    for sector in s.store.SECTORS:
        test=batch.validation(sector)
        assert {x[1] for x in test}==set(range(10))
        assert not {x[0] for x in test}.intersection(q for q,k in s.cases(sector))
    x=dict(label=1,pattern=None,embed=2,big=1,pms=1,ems=3,bms=10,similarity=.44,margin=.12)
    assert batch.replay(x,None)==('big',10)
    assert batch.replay(x,batch.DEFAULT)==('big',14)
    assert batch.replay(dict(x,similarity=.45),batch.DEFAULT)==('embed',4)
    assert batch.replay(dict(x,pattern=0),batch.DEFAULT)==('pattern',1)
    assert batch.replay(dict(x,margin=0),(0,0))==('big',14)
    assert batch.optimize([x])==batch.DEFAULT
    assert batch.optimize([dict(x,embed=1)])==(.4,.12)
    assert batch.optimize([dict(x,embed=1,big=2)])==(.4,.12)


def browser():
    server.HOST='127.0.0.1:18047'
    web=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=18047,log_level='warning'))
    thread=threading.Thread(target=web.run,daemon=True)
    thread.start()
    try:
        for _ in range(150):
            if web.started:break
            time.sleep(.05)
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='chrome')
            p=b.new_page()
            p.set_default_timeout(30000)
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            origin='http://'+server.HOST
            p.goto(origin+'/#s06',wait_until='networkidle',timeout=60000)
            try:
                with patch.object(s,'qwen',side_effect=lambda *a:(time.sleep(.12) or '1')):
                    p.click('#batchStart')
                    p.wait_for_selector('#batchProgress')
                    assert p.request.post(origin+'/quality/intents/batch',data={},headers={'Origin':origin}).status==409
                    p.reload()
                    p.wait_for_selector('#batchStop')
                    p.click('#batchStop')
                    p.locator('#batchStatus').filter(has_text='중지했습니다').wait_for()
                    assert not p.request.get(origin+'/quality').json()['runs']
                with patch.object(s,'qwen',return_value='1') as qwen:
                    p.click('#batchStart')
                    p.wait_for_selector('#batchResult .bReport')
                    assert qwen.call_count==181,qwen.call_count
                    row=p.request.get(origin+'/quality').json()['runs'][0]
                    assert row['total']['tuned']['n']==90 and row['total']['big']['calls']==90
                    assert p.locator('#batchResult .bReview').count()==9
                    p.click('#batchResult [data-json]')
                    p.keyboard.press('Escape')
                    p.locator('#batchResult .bReview summary').first.click()
                    p.locator('#batchResult [data-sweep]').first.click()
                    assert p.input_value('#intentSector')=='미용실'
                    assert float(p.input_value('#intentThreshold'))==row['sectors'][0]['limits'][0]
                    p.goto(origin+'/#runs')
                    p.click('#list [data-open="1"]')
                    p.wait_for_selector('#detail .bReport')
                    assert not errors,errors
                    print('PASS search, held-out inputs, lock, cancel, resume, save, JSON, reuse, history')
            except Exception:
                print(errors,p.url,p.inner_text('#batchStatus'),flush=True)
                raise
            finally:b.close()
    finally:
        web.should_exit=True
        thread.join(5)


if __name__=='__main__':
    unit()
    with tempfile.TemporaryDirectory() as d,patch.object(s,'vectors'),patch.object(s,'semantic',return_value=(1,dict(similarity=.6,margin=.09,runnerUp=3))),patch.object(s,'key',return_value=None):
        s.store.DATABASE=Path(d)/'batch.sqlite'
        browser()
