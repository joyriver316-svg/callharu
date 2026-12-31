"""Isolated local S01 WebSocket and browser test with simulated ASR and admin."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from websockets.sync.client import connect

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import local_mic as server
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import mic_asr as asr
from quality import auth
from quality.s01 import terms

HOST='127.0.0.1:18038'
URL='http://'+HOST
SECTOR='미용실'


def turn(collect=True,first='메직',second='매직'):
    with patch.object(asr,'Detector') as detector, patch.object(asr.local_stream,'Session') as decoder, \
         patch.object(asr.quality_stt,'transcribe',return_value=second), \
         patch.object(asr.quality_direct,'synthesize',return_value=bytes(320)):
        detector.return_value.tail_ms=560
        detector.return_value.push.return_value=(b'\x01\x10'*16000,25)
        decoder.return_value.feed.return_value=first
        with connect('ws://'+HOST+'/quality/mic',origin=URL,proxy=None) as ws:
            ws.send(json.dumps(dict(target='practice',sector=SECTOR,engine='own',model='echo',consent=True,collect=collect)))
            def listen():
                while True:
                    msg=ws.recv(timeout=5)
                    if isinstance(msg,bytes):
                        continue
                    event=json.loads(msg)
                    if event.get('listening') is False:
                        ws.send('paused')
                    if event.get('listening'):
                        return
            listen()
            ws.send(bytes(640))
            listen()
            return decoder.call_args.kwargs['keywords']


def check(browser):
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    api=page.request
    path=URL+'/quality/terms'
    assert api.get(path).status==401
    assert api.get(path+'.xlsx').status==401
    assert api.post(path+'/excel',headers={'Origin':URL},data={}).status==401
    session=auth.Session(auth.DEV,'callharu_beta','fixture')
    page.context.add_cookies([dict(name=auth.COOKIE,value='fixture',url=URL+'/quality/',httpOnly=True)])
    def login(name):
        auth._sessions['fixture']=(name,session,time.monotonic()+300)
    login('guest')
    assert api.get(path).status==403
    assert api.post(path,data={},headers={'Origin':URL}).status==403
    login('admin')
    def rows():
        return api.get(path+'?view=pending&sector=').json()['rows']
    turn(False)
    turn(True,'테스트','테스트')
    turn()
    assert not rows()
    assert not terms.record('네일아트',dict(zipformer='메직',sensevoice='메직'),[])
    assert not terms.record(SECTOR,dict(zipformer='예약 123',sensevoice=''),[])
    with server.store.database() as db:
        assert db.execute('SELECT COUNT(*) FROM mic_candidates').fetchone()[0]==3
    db.close()
    turn()
    assert len(rows())==2 and all(r['hits']==2 and r['sector']==SECTOR for r in rows())
    row=next(r for r in rows() if r['word']=='메직')
    def approve(term):
        return api.post(path,headers={'Origin':URL},data=dict(id=row['id'],sector=SECTOR,version=0,term=term,action='approve')).status
    assert approve('염색')==409 and approve('123')==422
    page.goto(URL+'/#terms')
    cards=page.locator('#termsRows section')
    sector=page.locator('#termsSector')
    sector.select_option(SECTOR)
    expect(page.locator('#termsFilter')).to_have_value('dictionary')
    expect(cards).to_have_count(len(asr.DEFAULTS[SECTOR]))
    sector.select_option('')
    expect(cards).to_have_count(20)
    pages=page.locator('#termsPages')
    pages.get_by_text('끝',exact=True).click()
    expect(cards).to_have_count(sum(map(len,asr.DEFAULTS.values()))%20)
    expect(page.locator('#termsCount')).to_contain_text('6/6쪽')
    pages.get_by_text('처음',exact=True).click()
    expect(cards).to_have_count(20)
    expect(page.locator('#termsNew')).to_be_disabled()
    sector.select_option(SECTOR)
    page.locator('#termsFilter').select_option('pending')
    expect(cards).to_have_count(2)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    card=cards.filter(has_text='메직')
    card.locator('input').fill('매직')
    card.get_by_text('사전 등록').click()
    expect(cards).to_have_count(1)
    assert approve('매직')==409
    assert terms.approved(SECTOR)==['매직'] and not terms.approved('네일아트')
    assert '매직' in turn()
    cards.get_by_text('제외').click()
    expect(cards).to_have_count(0)
    select=page.locator('#termsFilter')
    select.select_option('rejected')
    cards.get_by_text('다시 검토').click()
    expect(cards).to_have_count(0)
    select.select_option('history')
    expect(cards).to_have_count(3)
    page.goto(URL+'/?mode=practice#s01')
    page.locator('#sector').select_option(label=SECTOR)
    expect(page.locator('#approvedWords')).to_contain_text('매직')
    page.click('#advanced summary')
    page.locator('#collectTerms').uncheck()
    page.reload()
    expect(page.locator('#collectTerms')).not_to_be_checked()
    page.goto(URL+'/#terms')
    sector.select_option(SECTOR)
    page.locator('#termsFilter').select_option('dictionary')
    expect(cards).to_have_count(len(asr.DEFAULTS[SECTOR])+1)
    cards.get_by_text('등록 취소 후 재검토').click()
    expect(cards).to_have_count(len(asr.DEFAULTS[SECTOR]))
    assert not terms.approved(SECTOR)
    page.locator('#termsFilter').select_option('pending')
    card=cards.filter(has_text='메직')
    card.locator('input').fill('볼륨펌')
    card.get_by_text('사전 등록').click()
    expect(cards).to_have_count(1)
    page.locator('#termsFilter').select_option('dictionary')
    page.locator('#termsNew').fill('두피관리')
    page.get_by_role('button',name='직접 등록',exact=True).click()
    expect(cards).to_have_count(len(asr.DEFAULTS[SECTOR])+2)
    expect(cards.get_by_text('기본 용어',exact=True)).to_have_count(len(asr.DEFAULTS[SECTOR]))
    expect(cards.get_by_text('직접 등록',exact=True)).to_have_count(1)
    expect(cards.get_by_text('자동 수집 승인',exact=True)).to_have_count(1)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    search=page.get_by_role('searchbox',name='전문용어 검색')
    origin=page.locator('#termsOrigin')
    total=len(asr.DEFAULTS[SECTOR])+2
    origin.select_option('default')
    expect(cards).to_have_count(total-2)
    search.fill('염색')
    expect(cards).to_have_count(3)
    expect(page.locator('#termsCount')).to_have_text(f'3 / {total}건')
    origin.select_option('manual')
    expect(cards).to_have_count(0)
    expect(page.locator('#termsRows')).to_contain_text('검색 결과가 없습니다')
    search.fill(' 두 피 ')
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text('두피관리')
    origin.select_option('candidate')
    search.fill('펌')
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text('볼륨펌')
    sector.select_option('병원')
    expect(cards).to_have_count(0)
    sector.select_option('')
    expect(cards).to_have_count(1)
    sector.select_option(SECTOR)
    page.locator('#termsFilter').select_option('pending')
    expect(search).to_be_hidden()
    expect(origin).to_be_hidden()
    expect(cards).to_have_count(1)
    page.locator('#termsFilter').select_option('dictionary')
    expect(cards).to_have_count(1)
    page.locator('#termsReset').click()
    expect(cards).to_have_count(total)
    expect(sector).to_have_value(SECTOR)
    expect(search).to_have_value('')
    expect(origin).to_have_value('')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    print('PASS: live search, three origins, combined filters, all sectors, empty state and reset')
    manual=cards.filter(has_text='직접 등록')
    manual.get_by_text('삭제').click()
    manual.get_by_text('삭제 확인').click()
    expect(manual).to_have_count(0)
    candidate=cards.filter(has_text='자동 수집 승인')
    from openpyxl import load_workbook
    from io import BytesIO
    exported=api.get(URL+'/quality/terms.xlsx?origin=candidate')
    assert list(load_workbook(BytesIO(exported.body())).active.values)[1:]==[(SECTOR,'볼륨펌','자동 수집 승인')]
    candidate.get_by_text('수정').click()
    candidate.locator('input').fill('볼륨매직')
    candidate.get_by_text('저장').click()
    expect(candidate).to_contain_text('볼륨매직')
    assert '볼륨매직' in turn()
    candidate.get_by_text('삭제',exact=True).click()
    candidate.get_by_text('삭제 확인').click()
    expect(candidate).to_have_count(0)
    assert '볼륨매직' not in turn()
    sector.select_option('병원')
    expect(cards).to_have_count(len(asr.DEFAULTS['병원']))
    page.locator('#termsNew').fill('임플란트')
    page.get_by_role('button',name='직접 등록').click()
    expect(manual).to_have_count(1)
    expect(manual).to_contain_text('임플란트')
    assert terms.approved('병원')==['임플란트'] and not terms.approved(SECTOR)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.locator('#termsNew').fill('임플란트')
    page.get_by_role('button',name='직접 등록').click()
    expect(page.locator('#termsStatus')).to_contain_text('이미')
    manual.get_by_text('수정').click()
    manual.locator('input').fill('보철치료')
    manual.get_by_text('저장').click()
    expect(manual).to_contain_text('보철치료')
    assert terms.approved('병원')==['보철치료']
    page.set_viewport_size(dict(width=1280,height=800))
    print('Desktop row height',manual.bounding_box()['height'])
    assert manual.bounding_box()['height']<=48
    manual.get_by_text('삭제').click()
    manual.get_by_text('취소').click()
    assert terms.approved('병원')==['보철치료']
    manual.get_by_text('삭제').click()
    manual.get_by_text('삭제 확인').click()
    expect(manual).to_have_count(0)
    assert not terms.approved('병원')
    page.locator('#termsFilter').select_option('history')
    expect(cards).to_have_count(3)
    select=page.locator('#termsFilter')
    select.select_option('dictionary')
    page.locator('#termsSector').select_option(SECTOR)
    original=asr.DEFAULTS[SECTOR]
    expect(cards).to_have_count(len(original))
    assert api.get(URL+'/quality/mic-terms').json()==asr.DEFAULTS
    target=cards.filter(has=page.get_by_text('샴푸',exact=True))
    target.get_by_text('수정').click()
    target.locator('input').fill('커트')
    target.get_by_text('저장').click()
    expect(page.locator('#termsStatus')).to_contain_text('이미')
    target.locator('input').fill('두피샴푸')
    target.get_by_text('저장').click()
    changed=cards.filter(has=page.get_by_text('두피샴푸',exact=True))
    expect(changed).to_have_count(1)
    assert changed.bounding_box()['height']<=48
    current=api.get(URL+'/quality/mic-terms').json()
    assert current=={**asr.DEFAULTS,SECTOR:['두피샴푸' if w=='샴푸' else w for w in original]}
    assert turn()==current[SECTOR]
    assert terms.recognition_words(asr.DEFAULTS,SECTOR,['개인'])==['개인']
    stale=dict(action='delete',source='default',id='샴푸',sector=SECTOR,version=0)
    assert api.post(path,headers={'Origin':URL},data=stale).status==409
    changed.get_by_text('삭제').click()
    changed.get_by_text('삭제 확인').click()
    expect(cards).to_have_count(len(original)-1)
    assert turn()==[w for w in original if w!='샴푸']
    page.reload()
    page.locator('#termsSector').select_option(SECTOR)
    select.select_option('removed')
    expect(cards).to_have_count(1)
    cards.get_by_text('기본 복원').click()
    expect(cards).to_have_count(0)
    assert turn()==original
    assert all(asr.validated(v) for v in asr.DEFAULTS.values())
    retry=asr.Retry([])
    assert all(retry.prompt('') for _ in range(3))
    for word in original:
        payload=dict(stale,id=word,version=3 if word=='샴푸' else 0)
        assert api.post(path,headers={'Origin':URL},data=payload).status==200
    assert turn()==[]
    check_excel(page)
    print('PASS: base dictionary',len(asr.DEFAULTS),'sectors',sum(map(len,asr.DEFAULTS.values())),'words, edit, delete, restore, isolation and session refresh')
    assert not errors,errors
    print('PASS: permissions, collection, deduplication, sector isolation, correction, next session, rejection, undo, history and mobile UI')


def check_excel(page):
    from base64 import b64encode
    from io import BytesIO
    from openpyxl import load_workbook
    def download(button):
        with page.expect_download(timeout=5000) as event:
            page.locator('#terms'+button).click()
        return event.value.path().read_bytes()
    def make(items):
        book=load_workbook(BytesIO(template))
        for item in items:
            book.active.append(item)
        output=BytesIO()
        book.save(output)
        return output.getvalue()
    def upload(content):
        page.locator('#termsFile').set_input_files(dict(name='terms.xlsx',mimeType='application/octet-stream',buffer=content))
    page.locator('#termsFilter').select_option('dictionary')
    page.locator('#termsSector').select_option('병원')
    page.locator('#termsImport').click()
    template=download('Template')
    assert list(load_workbook(BytesIO(template)).active.values)==[('업종','전문용어','출처')]
    summary=page.locator('#termsSummary')
    save=page.locator('#termsCommit')
    upload(b'corrupt')
    expect(summary).to_contain_text('읽지 못했습니다')
    upload(make([('미용실','두피마사지'),(None,'=1+1'),(None,'예방접종')]))
    expect(summary).to_contain_text('오류 2건')
    expect(save).to_be_disabled()
    assert not terms.approved('병원')
    upload(make([(None,'시술'+chr(44032+i)) for i in range(25)]))
    expect(summary).to_contain_text('신규 25건')
    expect(save).to_be_enabled()
    upload(make([(None,'예방접종'),('병원','예방접종'),('병원','진료'),('병원','건강검진','기본 용어')]))
    expect(summary).to_contain_text('신규 2건 · 중복 제외 2건 · 오류 0건')
    assert not terms.approved('병원')
    save.click()
    expect(page.locator('#termsStatus')).to_contain_text('2건')
    assert set(terms.approved('병원'))=={'예방접종','건강검진'}
    page.locator('#termsSearch').fill('검진')
    page.locator('#termsOrigin').select_option('manual')
    filtered=download('Download')
    assert list(load_workbook(BytesIO(filtered)).active.values)[1:]==[('병원','건강검진','직접 등록')]
    page.locator('#termsReset').click()
    page.locator('#termsSector').select_option('')
    page.locator('#termsImport').click()
    upload(make([('미용실','두피마사지'),('병원','보건검사')]))
    expect(summary).to_contain_text('신규 2건')
    save.click()
    expect(page.locator('#termsDialog')).to_be_hidden()
    assert turn()==['두피마사지']
    full=download('Download')
    values=list(load_workbook(BytesIO(full)).active.values)
    assert ('병원','진료','기본 용어') in values and ('미용실','두피마사지','직접 등록') in values
    page.locator('#termsImport').click()
    upload(full)
    expect(summary).to_contain_text('신규 0건 · 중복 제외 '+str(len(values)-1)+'건 · 오류 0건')
    expect(save).to_be_disabled()
    page.locator('#termsClose').click()
    url=URL+'/quality/terms/excel'
    def commit(items,expected):
        return page.request.post(url,headers={'Origin':URL},data=dict(
            file=b64encode(make(items)).decode(),expected=expected,commit=True))
    assert commit([('병원','건강검진')],[2]).status==409
    assert commit([('병원','척추검진'),('병원','123')],[2]).status==422
    assert '척추검진' not in terms.approved('병원')
    items=[('병원','시술'+chr(44032+i)) for i in range(125)]
    assert commit(items,list(range(2,127))).status==200
    assert len(terms.approved('병원'))==128
    page.locator('#termsSector').select_option('병원')
    page.locator('#termsOrigin').select_option('manual')
    page.locator('#termsSearch').fill('시술')
    page.locator('#termsSize').select_option('50')
    count=page.locator('#termsCount')
    expect(count).to_contain_text('125 / 140건 · 1/3쪽')
    page.locator('#termsPages').get_by_text('다음',exact=True).click()
    expect(count).to_contain_text('2/3쪽')
    expect(page.locator('#termsRows section')).to_have_count(50)
    assert len(list(load_workbook(BytesIO(download('Download'))).active.values))==126
    page.locator('#termsPages').get_by_text('끝',exact=True).click()
    expect(page.locator('#termsRows section')).to_have_count(25)
    page.locator('#termsSearch').fill('시술가')
    expect(page.locator('#termsRows section')).to_have_count(1)
    page.locator('#termsNew').fill('진료상담')
    page.locator('#termsAdd button').click()
    expect(page.locator('#termsStatus')).to_contain_text('진료상담')
    assert '진료상담' in terms.approved('병원')
    for _ in range(2):
        terms.record('병원',{'zipformer':'심전도'},[])
    api=page.request
    path=URL+'/quality/terms'
    row=api.get(path,params=dict(view='pending',sector='병원')).json()['rows'][0]
    assert api.post(path,headers={'Origin':URL},data=dict(id=row['id'],sector='병원',version=0,
                    action='approve',term='심전도')).status==200
    assert '심전도' in terms.approved('병원')
    summary=api.get(URL+'/quality/mic-approved').json()['병원']
    assert summary['count']==130 and len(summary['examples'])==12
    page.locator('#termsFilter').select_option('history')
    expect(count).to_contain_text('3쪽')
    pool=['신규'+chr(44032+i) for i in range(1000)]+['후순위전문용어']
    lex=asr.Lexicon(pool)
    assert len(lex.initial)==500 and pool[-1] not in lex.initial
    assert asr.term(pool[-1]+'이요',lex.all)==pool[-1]
    assert pool[-1] in lex.retry('후순위','')
    print('PASS: 125+ terms, paging, history, full export, search, exact lookup and retry')
    print('PASS: XLSX template, filtered export, preview, limits, duplicates, multiple sectors, replay and atomic errors')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw, \
         patch.object(asr.quality_live,'call',return_value=dict(models={'sllm':True,'llm':True},
            names={'sllm':'Qwen/Qwen3-8B','llm':'gpt-4o-mini'},sectors=[SECTOR])):
        server.HOST=HOST
        server.store.DATABASE=Path(tmp)/'test.sqlite'
        web=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=18038,log_level='warning'))
        thread=threading.Thread(target=web.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if web.started:break
                time.sleep(.05)
            assert web.started
            browser=pw.chromium.launch(channel='chrome',args=['--mute-audio'])
            try:
                check(browser)
            finally:
                browser.close()
        finally:
            web.should_exit=True
            thread.join(5)
