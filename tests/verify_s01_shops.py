"""Offline real TTS, isolated SQLite. Run with the local S05 environment."""
import asyncio
import base64
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from statistics import median
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality.s01 import fixed as f
from quality.s01 import shops as q
from fastapi import HTTPException

SECTOR='미용실'


def snap():
    with q.closing(f.database()) as db:
        return {(s,k):(t,b) for s,k,t,b in db.execute('SELECT shop,item,text,pcm FROM s01_clips')}


def expect_error(fn):
    try:
        fn()
    except HTTPException:
        return
    raise AssertionError('expected rejection')


class FirstPacket(Exception):
    pass


class Capture:
    def __init__(self,full):
        self.full=full
        self.first=None
        self.audio=b''
        self.start=time.perf_counter()

    async def send_json(self,msg):
        if 'audio' in msg:
            if self.first is None:
                self.first=round((time.perf_counter()-self.start)*1000,2)
            self.audio+=base64.b64decode(msg['audio'])
            if not self.full:
                raise FirstPacket


async def bench(cases):
    times=[]
    for n in range(6):
        for sid,question,expected in cases:
            ws=Capture(n==0)
            try:
                answer=await f.reply(ws,SECTOR,question,{},None,None,shop=sid)
                assert answer==expected,answer
            except FirstPacket:
                pass
            assert ws.audio and ws.first is not None
            times.append(ws.first)
    print('first PCM ms',len(times),'median',median(times),'p95',sorted(times)[int(.95*len(times))],'max',max(times),flush=True)


def main():
    today=q.datetime.now(q.KST).date().isoformat()
    stores=[]
    cases=[]
    for name,start,end,day,price,minute,closed in [
        ('A','10:00','20:00','월','30000','30','매주 월요일 휴무입니다.'),
        ('B','09:00','19:00','일','35000','40','매주 일요일 휴무입니다.'),
        ('C','11:00','21:00','없음','40000','50','정기 휴무일은 없습니다.')]:
        facts={'시작':start,'종료':end,'휴무':day,'여성컷가격':price,'여성컷분':minute}
        if name=='A':
            facts['임시휴무']=today
        data=dict(sector=SECTOR,name=name,facts=facts)
        t=time.perf_counter()
        r=q.save(data)
        print(name,r['updated'],round(time.perf_counter()-t,2),'s',flush=True)
        sid=r['id']
        stores.append(dict(data,id=sid,version=r['version']))
        hours=f'영업시간은 오전 {int(start[:2])}시부터 오후 {int(end[:2])-12}시까지입니다.'
        cost=f'여성 컷 가격은 {int(price):,}원입니다.'
        duration=f'여성 컷 소요 시간은 약 {minute}분입니다.'
        cases.extend([(sid,'영업시간 알려주세요',hours),(sid,'정기 휴무일',closed),
                      (sid,'여성 커트 얼마예요',cost),(sid,'여성 컷 소요 시간',duration),
                      (sid,'여성 커트 가격과 소요 시간 알려주세요',cost+' '+duration),
                      (sid,'영업시간과 휴무일',hours+' '+closed),(sid,'남성 컷 가격',q.UNKNOWN)])
    a,b,c=stores
    cases.extend([(a['id'],'오늘 영업하나요','해당 날짜는 임시 휴무일입니다.'),(c['id'],'오늘 몇 시까지 해요',cases[14][2])])
    for sid,question,want in cases:
        parts=f.resolve(SECTOR,question,shop=sid)
        got=' '.join(r['text'] for r,_ in parts)
        assert got==want,(question,want,got)
        assert all(len(pcm)>3200 and any(pcm) for _,pcm in parts)
    print('correct',len(cases),flush=True)
    expect_error(lambda:f.resolve('네일아트','영업시간',shop=a['id']))
    before=snap()
    updated=dict(a,facts=dict(a['facts'],종료='18:30'))
    t=time.perf_counter()
    r=q.save(updated)
    print('update ms',round((time.perf_counter()-t)*1000),r['updated'],flush=True)
    after=snap()
    assert [k for k in before if before[k]!=after[k]]==[(a['id'],'영업시간')]
    assert before[a['id'],'영업시간'][1]!=after[a['id'],'영업시간'][1]
    expect_error(lambda:q.save(updated))
    updated['version']=r['version']
    with patch.object(f,'render',side_effect=HTTPException(422,'failure')):
        expect_error(lambda:q.save(dict(updated,facts=dict(updated['facts'],종료='15:00'))))
        assert q.save(updated)['updated']==[]
    assert snap()==after
    cases[0]=(a['id'],'영업시간','영업시간은 오전 10시부터 오후 6시 30분까지입니다.')
    with patch.object(f,'render',side_effect=AssertionError('unexpected TTS')):
        asyncio.run(bench([cases[i] for i in (0,7,14,2,9,16)]))
        asyncio.run(bench([(None,'영업시간',f.defaults(SECTOR)['영업시간']['text']),
                           (None,'여성 커트 가격',f.defaults(SECTOR)['여성컷']['text'])]*3))
    with q.closing(f.database()) as db:
        version,templates=q.config(db,SECTOR)
    templates['휴무일']='안내드립니다. {휴무안내}'
    r=q.save(dict(sector=SECTOR,templates=templates,version=version))
    assert r['updated']==['휴무일']*3
    assert {k for k,v in snap().items() if v!=after[k]}=={(s['id'],'휴무일') for s in stores}
    print('PASS selective regeneration, template fanout, rollback, stale edit, sector isolation')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(f.store.DATABASE.parent/'s01-fixed',Path(tmp)/'s01-fixed')
        f.store.DATABASE=Path(tmp)/'test.db'
        main()
