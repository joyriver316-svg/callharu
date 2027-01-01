"""Daily voice checks and weekly, verified, opt-in owner reports (KST)."""
import json
import logging
import re
import secrets
from datetime import datetime,timedelta
from fastapi import HTTPException,Request
from shared.config import hosts
from app.dashboard import studio_growth as growth
from app.stores import studio_questions as questions
from app.calls import studio_practice as practice

SCHEMA="""
CREATE TABLE IF NOT EXISTS owner_schedule(
 uid INTEGER PRIMARY KEY, daily INTEGER, hour INTEGER, weekday INTEGER, sendhour INTEGER,
 email TEXT,kakao TEXT,changed INTEGER);
CREATE TABLE IF NOT EXISTS owner_codes(
 uid INTEGER,ch TEXT,addr TEXT,issued INTEGER,token TEXT,tries INTEGER,PRIMARY KEY(uid,ch));
CREATE TABLE IF NOT EXISTS owner_runs(
 uid INTEGER,kind TEXT,period TEXT,started INTEGER,state TEXT,detail TEXT,
 PRIMARY KEY(uid,kind,period));
"""
DEFAULT=dict(daily=0,hour=3,weekday=0,sendhour=9,email='',kakao='',changed=0)
CHANNELS=('email','kakao')


def settings(db,uid):
    r=db.execute('SELECT * FROM owner_schedule WHERE uid=?',(uid,)).fetchone()
    return dict(r) if r else dict(DEFAULT)


def owner(db,uid):
    return json.loads(db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()[0])


def address(portal,data,ch):
    v=portal.field(data,ch,254,True)
    if ch=='kakao':v=re.sub('[ -]','',v)
    pattern=r'010[0-9]{8}' if ch=='kakao' else r'[A-Za-z0-9_.+%-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+'
    if v and not re.fullmatch(pattern,v):raise HTTPException(422,'수신 주소나 휴대폰 번호를 확인하세요.')
    return v


def sender(portal,db,ch,addr,verify=False,monthly=False,activation=False):
    prefs=portal.lead_alerts.settings(db)
    prefs.update(recipient=addr,phone=addr)
    if ch=='kakao':
        ids=db.execute('SELECT weekly,verify FROM report_templates').fetchone()
        if activation and not verify:
            row=db.execute('SELECT template FROM activation_template WHERE id=1').fetchone()
            if not row or not row[0]:raise HTTPException(409,'관리자에게 체험 진행 안내 알림톡 템플릿 등록을 요청하세요.')
            ids=(row[0],)
        if monthly and not verify:
            row=db.execute("SELECT template FROM monthly_template WHERE id=1").fetchone()
            ids=(row[0],) if row else None
        if not ids or not ids[int(verify)]:raise HTTPException(409,'관리자에게 리포트와 인증용 알림톡 템플릿 등록을 요청하세요.')
        prefs['template']=ids[int(verify)]
    try:
        state,_,cfg=portal.lead_alerts.target(portal.ADMIN,prefs,ch,db,True)
    except (OSError,portal.sqlstore.Error):
        cfg=None
    if not cfg:raise HTTPException(409,'관리자에게 발송 서버 설정을 요청하세요.')
    return cfg


def build(db,uid,end):
    # Seven complete calendar days, plus the knowledge gaps as of report generation.
    snapshot=growth.snapshot(db,uid,owner(db,uid),end,7)
    days=snapshot['daily']
    total=sum(d['trials'] for d in days)
    def rate(k):
        hits=sum(d[k] for d in days)
        return f'{hits/total:.0%} ({hits}/{total})' if total else '기록 없음'
    gaps=snapshot['gaps']
    lines=[days[-1]['day']+' ~ '+days[0]['day']+' · 한국 시간',
           f'음성 검증 {total}건',f"개선 전 {rate('initial')} → 개선 후 {rate('correct')}" if total else '완료된 음성 검증이 없습니다.',
           f"자동 학습 {sum(d['learned'] for d in days)}건 · 반복 오류 {len(snapshot['errors'])}개",
           f'현재 보완할 정책 {len(gaps)}개']
    lines.extend('· '+x['question'] for x in gaps[:3])
    for err in snapshot['errors'][:3]:
        lines.append(f"반복 · {err['question']} · {err['reason']} {err['count']}회")
    if snapshot['pending']:lines.append(f"분석 대기 문서 {snapshot['pending']}건")
    if not snapshot['total']:lines.append('상담 홈에서 정책 문서를 등록하고 예상 질문을 확인해 주세요.')
    elif gaps:lines.append('상담 성장에서 답변을 추가해 주세요.')
    elif snapshot['errors']:lines.append('상담 성장에서 반복 오류를 재검증해 주세요.')
    return '\n'.join(lines)


def claim(db,uid,kind,period,ts):
    return db.execute("INSERT OR IGNORE INTO owner_runs VALUES(?,?,?,?,'진행 중','')",
                      (uid,kind,period,ts)).rowcount==1


def check(portal,uid,day,stop):
    with portal.database() as db:
        docs=portal.studio_knowledge.sources(db,uid)
        sector=owner(db,uid)['sector']
    for doc in docs:
        if stop.is_set():raise InterruptedError()
        if doc['kind']=='문서' and 'expectedQuestions' not in doc['facts'][0]:
            questions.ensure(portal,uid,sector,doc)
    with portal.database() as db:
        items=questions.load(db,uid)
    refs=[]
    seen=set()
    for item in items:
        k=questions.key(item['question'])
        if k not in seen:refs.append(item['ref'])
        seen.add(k)
    if not refs:return '점검 대기','정책 문서를 등록해 주세요.'
    n=min(3,len(refs))
    start=day.toordinal()*n%len(refs)
    before=after=learned=total=0
    for i in range(n):
        if stop.is_set():raise InterruptedError()
        result=practice.run_pair(portal,uid,refs[(start+i)%len(refs)])
        for t in result['turns']:
            total+=1
            before+=int(t['before']['correct'])
            after+=int(t['correct'])
            learned+=int(bool(t['changes']))
    return '완료',f'{total}건 · {before/total:.0%} → {after/total:.0%} · 학습 {learned}건'


def due(cfg,now):
    if cfg['daily'] and now.hour>=cfg['hour']:
        yield 'voice',now.date().isoformat(),now.date()
    start=now.replace(hour=cfg['sendhour'],minute=0,second=0,microsecond=0)
    start-=timedelta(days=(now.weekday()-cfg['weekday'])%7)
    if start>now or start.date()<now.date()-timedelta(days=now.weekday()):return
    if start.timestamp()<cfg['changed']:return
    monday=start.date()-timedelta(days=start.weekday())
    for ch in CHANNELS:
        if cfg[ch]:yield ch,monday.isoformat(),int(start.replace(hour=0).timestamp())-1


def tick(portal,stop):
    ts=portal.now()
    now=datetime.fromtimestamp(ts,growth.KST)
    with portal.database(True) as db:
        db.execute('DELETE FROM owner_codes WHERE issued<?',(ts-600,))
        db.execute("UPDATE owner_runs SET state='확인 필요',detail='작업 중단 또는 시간 초과' WHERE state='진행 중' AND started<?",(ts-3600,))
        configs=[dict(r) for r in db.execute("SELECT * FROM owner_schedule WHERE daily OR email!='' OR kakao!=''")]
    for cfg in configs:
        uid=cfg['uid']
        for kind,period,at in due(cfg,now):
            if stop.is_set():return
            with portal.database(True) as db:
                if settings(db,uid)!=cfg:break
                if not claim(db,uid,kind,period,portal.now()):continue
            try:
                if kind=='voice':
                    state,detail=check(portal,uid,at,stop)
                else:
                    addr=cfg[kind]
                    with portal.database() as db:
                        provider=sender(portal,db,kind,addr)
                        body=build(db,uid,at)
                        site=portal.lead_alerts.public_info(db)
                        if site['live'] and site['domain']:
                            body+='\n답변 보완 및 재검증 https://'+hosts.address(hosts.APP,site['domain'])+'/app#weekly/'+growth.local_day(at).isoformat()
                        if settings(db,uid)!=cfg:raise InterruptedError()
                    code='W'+period.replace('-','')
                    delivery=portal.lead_alerts.delivery
                    if kind=='email':delivery.mail(addr,code,'주간 성장',provider,receipt=('[Callharu] 주간 상담 성장 리포트',body))
                    else:delivery.kakao(addr,code,body,provider,receipt=True)
                    state,detail='발송 접수','수신함에서 확인해 주세요.'
            except HTTPException as e:
                state,detail='실패',str(e.detail)[:100]
            except InterruptedError:
                state,detail='중단','서버 또는 설정 변경'
            except Exception:
                state,detail='확인 필요','음성 엔진과 정책 자료를 확인하세요.' if kind=='voice' else '발송 설정과 수신 여부를 확인하세요.'
            with portal.database(True) as db:
                db.execute('UPDATE owner_runs SET state=?,detail=? WHERE uid=? AND kind=? AND period=?',(state,detail,uid,kind,period))


def worker(portal,stop):
    while not stop.wait(30):
        try:
            from app.reports import studio_monthly
            studio_monthly.tick(portal,stop)
        except Exception:logging.exception('Monthly report check failed')
        try:
            from app.dashboard import studio_activation
            studio_activation.tick(portal,stop)
        except Exception:logging.exception('Trial reminder check failed')
        try:tick(portal,stop)
        except Exception:logging.exception('Growth schedule check failed')


def install(portal):
    @portal.app.get('/api/automation')
    def status(request:Request):
        with portal.database() as db:
            uid,_=portal.current(db,request)
            now=datetime.fromtimestamp(portal.now(),growth.KST)
            end=int(now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp())-1
            runs=[dict(r) for r in db.execute("SELECT kind,started,state,detail FROM owner_runs WHERE uid=? AND kind IN ('voice','email','kakao') ORDER BY started DESC LIMIT 9",(uid,))]
            return dict(settings=settings(db,uid),preview=build(db,uid,end),runs=runs)

    @portal.app.post('/api/automation/code')
    def issue(request:Request,data:dict):
        if data.get('activation') and getattr(portal,'MONTHLY_OFFLINE',False):
            raise HTTPException(409,'로컬 환경에서는 외부 인증이 중지됩니다.')
        ch=portal.field(data,'channel',8,choices=CHANNELS)
        addr=address(portal,data,ch)
        if not addr:raise HTTPException(422,'수신처를 입력하세요.')
        with portal.database(True) as db:
            uid,_=portal.current(db,request)
            cfg=sender(portal,db,ch,addr,True)
            ts=portal.now()
            if db.execute('SELECT 1 FROM owner_codes WHERE ch=? AND (uid=? OR addr=?) AND issued>?',(ch,uid,addr,ts-60)).fetchone():
                raise HTTPException(429,'인증번호는 60초 후에 다시 요청하세요.')
            code=f'{secrets.randbelow(1000000):06d}'
            db.execute('REPLACE INTO owner_codes VALUES(?,?,?,?,?,0)',(uid,ch,addr,ts,portal.digest(code)))
        delivery=portal.lead_alerts.delivery
        try:
            if ch=='email':delivery.mail(addr,code,'리포트 수신 인증',cfg,receipt=('[Callharu] 체험 안내 수신 인증' if data.get('activation') else '[Callharu] 리포트 수신 인증',f'인증번호 {code} · 10분 안에 입력하세요.'))
            else:delivery.kakao(addr,code,'리포트 수신 인증',cfg)
        except Exception:
            with portal.database(True) as db:
                db.execute("UPDATE owner_codes SET token='' WHERE uid=? AND ch=? AND issued=?",(uid,ch,ts))
            raise HTTPException(502,'인증 발송에 실패했습니다. 발송 설정을 확인하세요.') from None
        return dict(ok=True)

    @portal.app.post('/api/automation')
    def save(request:Request,data:dict):
        from app.reports import studio_monthly
        from app.dashboard import studio_activation
        activation=data.get('activation') is True
        monthly=data.get('monthly') is True
        if activation and (monthly or type(data.get('days'))!=int or data['days'] not in (7,14,30)):
            raise HTTPException(422,'미접속 기간을 선택하세요.')
        cfg=dict(daily=int(data.get('daily') is True))
        for k,limit in [('hour',23),('weekday',6),('sendhour',23)]:
            v=0 if monthly or activation else data.get(k)
            if type(v)!=int or not 0<=v<=limit:raise HTTPException(422,'요일과 시간을 확인하세요.')
            cfg[k]=v
        for ch in CHANNELS:cfg[ch]=address(portal,data,ch)
        error=None
        with portal.database(True) as db:
            uid,_=portal.current(db,request)
            if activation and any(cfg[k] for k in CHANNELS) and data.get('consent') is not True:
                raise HTTPException(422,'체험 진행 안내 수신에 동의해 주세요.')
            old=studio_activation.settings(db,uid) if activation else studio_monthly.settings(db,uid) if monthly else settings(db,uid)
            for ch in CHANNELS:
                if cfg[ch] and cfg[ch]!=old[ch]:
                    code=portal.field(data,ch+'Code',6,True)
                    r=db.execute('SELECT * FROM owner_codes WHERE uid=? AND ch=?',(uid,ch)).fetchone()
                    if not code.isascii() or not code.isdigit() or not r or r['addr']!=cfg[ch] or r['issued']<=portal.now()-600 or r['tries']>=5 or not secrets.compare_digest(r['token'],portal.digest(code)):
                        db.execute('UPDATE owner_codes SET tries=tries+1 WHERE uid=? AND ch=?',(uid,ch))
                        error=('이메일' if ch=='email' else '카카오톡')+' 인증번호를 확인하세요.'
                        break
            if not error and activation:
                if cfg['email'] or cfg['kakao']:
                    db.execute('REPLACE INTO trial_reminders VALUES(?,?,?,?,?)',(uid,cfg['email'],cfg['kakao'],data['days'],portal.now()))
                else:db.execute('DELETE FROM trial_reminders WHERE uid=?',(uid,))
                db.execute('DELETE FROM owner_codes WHERE uid=?',(uid,))
            elif not error and monthly:
                changed=any(old[k]!=cfg[k] for k in CHANNELS)
                db.execute('REPLACE INTO owner_monthly VALUES(?,?,?,?)',(uid,cfg['email'],cfg['kakao'],portal.now() if changed else old['changed']))
                db.execute('DELETE FROM owner_codes WHERE uid=?',(uid,))
            elif not error:
                changed=any(old[k]!=cfg[k] for k in ('email','kakao','weekday','sendhour'))
                cfg.update(uid=uid,changed=portal.now() if changed else old['changed'])
                db.execute('REPLACE INTO owner_schedule VALUES(:uid,:daily,:hour,:weekday,:sendhour,:email,:kakao,:changed)',cfg)
                db.execute('DELETE FROM owner_codes WHERE uid=?',(uid,))
        if error:raise HTTPException(422,error)
        return dict(ok=True)
