"""Isolated S01 review, real Chrome, local voice only."""
from unittest.mock import patch
from contextlib import closing
from verify_fixed_admin import launch, BASE, fixed, run_turn, Output, OUT, voice

HAIR='미용실'
Q='반려견 동반이 가능한가요?'
ALT='차를 세울 수 있나요?'
URL=BASE+'/quality/fixed'


def check(p):
    p.set_default_timeout(26000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(BASE+'/?mode=practice&model=qwen_live&buffer=intent#s01')
    p.wait_for_selector('#shopPick:enabled')
    p.click('#advanced summary')
    assert p.is_checked('#collectQuestions')
    p.select_option('#micBuffer','guide')
    assert not p.is_visible('#collectQuestions')
    p.select_option('#micBuffer','intent')
    assert p.is_visible('#collectQuestions')
    def lookup(text,collect=True,sector=HAIR):
        return fixed.resolve(sector,text,collect)
    def stats():
        return p.request.get(URL+'/stats?days=1').json()[0]
    with patch.object(voice,'generate',return_value=(bytes(320),1)):
        run_turn(fixed.reply(Output(),HAIR,Q,{},lambda q:iter(['확인해 드릴게요.']),None,collect=True))
    assert len(lookup('여성 커트 가격과 소요 시간 알려주세요'))==2
    assert lookup('영업시간')
    assert not lookup('반려견동반이 가능한가요.')
    for text in [ALT,'유모차 가져가도 되나요?','연락처 010-1234-5678','test@example.com','회원 번호 123456']:
        lookup(text)
    lookup('사물함 있나요',False)
    lookup('임시 질문',sector='병원')
    assert stats()==dict(sector=HAIR,total=10,fixed=2,hybrid=0,miss=8,unavailable=0,rate=20,pending=3),stats()
    assert p.request.get(URL+'/questions',params={'sector':HAIR}).status==403
    p.click('#tabs a[href="#coverage"]')
    p.locator('#fxRates tr').first.wait_for()
    assert p.locator('#fxRates tr').count()==9
    folder=OUT/'fixed-review'
    folder.mkdir(exist_ok=True,parents=True)
    p.locator('#fixedRoom').screenshot(path=str(folder/'stats.png'))
    p.locator('#fxRates tr').first.locator('button').click()
    p.fill('#fxKey',fixed.review.key_file().read_text('ascii'))
    p.click('#fxUnlock button')
    cards=p.locator('.fxQuestion')
    cards.first.wait_for()
    assert cards.count()==3 and '2회' in cards.first.inner_text()
    p.locator('#fixedRoom').screenshot(path=str(folder/'inbox.png'))
    cards.first.locator('button').first.click()
    p.wait_for_selector('#fxDecision')
    assert p.input_value('#fxAliases')==Q
    p.fill('#fxName','반려견 동반')
    p.fill('#fxText','매장에 미리 문의해 주세요.')
    p.locator('#fixedRoom').screenshot(path=str(folder/'review.png'))
    p.click('#fxSave')
    p.locator('#fxStatus').filter(has_text='승인했습니다').wait_for()
    assert lookup(Q)[0][0]['name']=='반려견 동반'
    assert not fixed.resolve('병원',Q)
    cards.filter(has_text=ALT).locator('button').first.click()
    p.wait_for_selector('#fxDecision')
    p.select_option('#fxLink','주차')
    with patch.object(fixed,'render',side_effect=AssertionError('old clip must be reused')):
        p.click('#fxSave')
        p.locator('#fxStatus').filter(has_text='승인했습니다').wait_for()
    assert lookup(ALT)[0][0]['id']=='주차'
    assert cards.count()==1
    cards.first.get_by_text('제외',exact=True).click()
    p.locator('#fxInfo').filter(has_text='없습니다').wait_for()
    lookup('유모차 가져가도 되나요?')
    assert stats()['pending']==0
    p.select_option('#fxState','excluded')
    cards.first.get_by_text('검토 복귀').click()
    p.locator('#fxInfo').filter(has_text='없습니다').wait_for()
    p.select_option('#fxState','approved')
    cards.first.wait_for()
    assert cards.count()==2 and stats()['fixed']==4
    # A past day must not change today's coverage. Verify pagination, admin
    # enforcement, stale reviews and rollback without using the user's DB.
    with closing(fixed.database()) as db,db:
        db.execute("INSERT INTO quality_fixed_daily VALUES(DATE(UTC_TIMESTAMP()+INTERVAL 9 HOUR)-INTERVAL 10 DAY,%s,'hybrid',3)",(HAIR,))
    assert stats()['hybrid']==0
    assert p.request.get(URL+'/stats?days=30').json()[0]['hybrid']==3
    with patch.object(voice,'clip_path',return_value=fixed.store.DATA_DIR/'missing'):
        assert not lookup('영업시간')
    assert stats()['unavailable']==1 and stats()['pending']==1
    for i in range(12):
        lookup('방문 문의 '+str(i))
    headers={'X-S01-Review':fixed.review.key_file().read_text('ascii'),'Origin':BASE,'Content-Type':'application/json'}
    path=URL+'/questions'
    rows=p.request.get(path,headers=headers,params=dict(sector=HAIR,page=2)).json()
    assert rows['total']==13 and len(rows['rows'])==3
    item=rows['rows'][0]
    payload=dict(id=item['id'],sector=HAIR,revision=item['revision'],action='exclude')
    assert p.request.post(path,headers={'Origin':BASE},data=payload).status==403
    assert p.request.post(path,headers=headers,data=payload).ok
    assert p.request.post(path,headers=headers,data=payload).status==409
    assert p.request.post(path,headers=headers,data=dict(payload,revision=1,action='remove')).ok
    item=rows['rows'][1]
    payload=dict(sector=HAIR,action='save',name='실패 테스트',aliases=[item['question']],text='테스트입니다.',review=item)
    with patch.object(fixed,'render',side_effect=fixed.HTTPException(422,'mock')):
        assert p.request.post(URL,headers=headers,data=payload).status==422
    assert not fixed.resolve(HAIR,item['question']) and stats()['pending']==12
    p.click('#tabs a[href="#coverage"]')
    p.click('a[href="#questions"]')
    p.wait_for_selector('#fxUnlock')
    assert not errors,errors
    print('PASS: review access, coverage, privacy, dedup, approval, alias, exclusion, recovery and isolation')


if __name__=='__main__':
    launch(check)
