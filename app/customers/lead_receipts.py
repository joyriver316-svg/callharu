"""Opt-in applicant confirmations. The campaign only queues jobs, never opens credentials."""
import re
import secrets
import smtplib
import time
from fastapi import HTTPException, Request
from admin.policies import policy_delivery as delivery

SCHEMA="""
CREATE TABLE IF NOT EXISTS receipt_settings(
 id INTEGER PRIMARY KEY CHECK(id=1),email INTEGER,kakao INTEGER,subject TEXT,body TEXT,
 template TEXT,notice TEXT,actor TEXT);
CREATE TABLE IF NOT EXISTS receipts(
 lead INTEGER,ticket TEXT PRIMARY KEY,channel TEXT,address TEXT,subject TEXT,body TEXT,
 template TEXT,state TEXT,attempts INTEGER,due INTEGER,stage TEXT DEFAULT '',version INTEGER,
 UNIQUE(lead,version));
CREATE TABLE IF NOT EXISTS stage_templates(
 stage TEXT PRIMARY KEY,email INTEGER,kakao INTEGER,subject TEXT,body TEXT,template TEXT,notice TEXT,actor TEXT);
CREATE TABLE IF NOT EXISTS receipt_history(
 ticket TEXT,at INTEGER,state TEXT,reason TEXT);
CREATE INDEX IF NOT EXISTS receipt_events ON receipt_history(ticket);
CREATE INDEX IF NOT EXISTS receipt_due ON receipts(state,due);
CREATE TRIGGER IF NOT EXISTS remove_receipts AFTER DELETE ON leads BEGIN
 DELETE FROM receipt_history WHERE ticket IN (SELECT ticket FROM receipts WHERE lead=OLD.id);
 DELETE FROM receipts WHERE lead=OLD.id;
END;
"""
DEFAULT=dict(email=0,kakao=0,subject='[Callharu] 무료 사전 신청이 접수되었습니다',
             body='안녕하세요. Callharu 무료 사전 신청이 접수되었습니다.\n\n접수번호 {접수번호}\n담당자가 입력하신 연락처로 도입 상담을 안내해 드리겠습니다.\n\n문의 {문의이메일}',
             template='',notice='무료 사전 신청이 접수되었습니다.',actor='')


def migrate(db):
    # Keep existing tickets, retry counts and original receipt history intact.
    if 'stage' in {r[1] for r in db.execute('PRAGMA table_info(receipts)')}:return
    db.executescript("""BEGIN IMMEDIATE;
        DROP TRIGGER IF EXISTS remove_receipts;
        DROP INDEX IF EXISTS receipt_due;
        ALTER TABLE receipts RENAME TO old_receipts;
    """+SCHEMA+"""
        INSERT INTO receipts SELECT *, '', 1 FROM old_receipts;
        DROP TABLE old_receipts;
        COMMIT;""")


def templates(db,stages):
    out={}
    for stage in stages:
        text={'신규 신청':'신청이 다시 접수되었습니다.','상담 예정':'상담이 예정되어 있습니다. 담당자가 연락드리겠습니다.',
              '상담 완료':'상담이 완료되었습니다. 추가 문의가 있으시면 연락해 주세요.',
              '무료 체험':'무료 체험 단계로 변경되었습니다.','서비스 도입 확정':'서비스 도입이 확정되었습니다. 다음 절차를 안내해 드리겠습니다.',
              '도입 완료':'서비스 도입이 완료되었습니다.','보류':'진행이 잠시 보류되었습니다.'}[stage]
        out[stage]=dict(email=0,kakao=0,template='',notice=text,subject='[Callharu] {진행상태} 안내',
                        body=text+'\n\n접수번호 {접수번호}\n문의 {문의이메일}')
    for row in db.execute('SELECT * FROM stage_templates'):
        if row['stage'] in out:out[row['stage']]=dict(row)
    return out


def queue_change(db,old,stage,follow):
    lid=old['id']
    if old['stage']==stage:return ''
    for r in db.execute("SELECT ticket FROM receipts WHERE lead=? AND stage!='' AND state IN ('대기','재시도')",(lid,)).fetchall():
        db.execute("UPDATE receipts SET state='취소' WHERE ticket=?",(r[0],))
        log(db,r[0],'취소','더 최근 진행 단계로 변경됨')
    if old['consent']!='beta-90d-v3-updates':return '진행 안내 미신청'
    dest=db.execute("SELECT channel,address FROM receipts WHERE lead=? AND stage=''",(lid,)).fetchone()
    cfg=db.execute('SELECT * FROM stage_templates WHERE stage=?',(stage,)).fetchone()
    if not dest or not cfg or not cfg[dest[0]] or not settings(db)[dest[0]]:return '해당 단계 또는 채널 발송 꺼짐'
    ch,address=dest
    contact=db.execute('SELECT contact FROM campaign_contacts WHERE id=1').fetchone()[0]
    def render(text):
        return (text.replace('{접수번호}',f'A-{lid:06d}').replace('{문의이메일}',contact)
                .replace('{진행상태}',stage).replace('{연락일}',follow or '별도 협의'))
    ticket=secrets.token_hex(16)
    subject,body,template=(render(cfg['subject']),render(cfg['body']),'') if ch=='email' else ('',render(cfg['notice']),cfg['template'])
    db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,'대기',0,0,?,?)",
               (lid,ticket,ch,address,subject,body,template,stage,old['version']+1))
    log(db,ticket,'대기')
    return ('이메일' if ch=='email' else '알림톡')+' 안내 대기'


def stage_enabled(db,row):
    if not row['stage']:return True
    cfg=db.execute("SELECT * FROM stage_templates WHERE stage=?",(row['stage'],)).fetchone()
    return bool(cfg and cfg[row['channel']])


def settings(db):
    row=db.execute('SELECT * FROM receipt_settings WHERE id=1').fetchone()
    return dict(row) if row else DEFAULT.copy()


def channels(db):
    cfg=settings(db)
    return [k for k in ('email','kakao') if cfg[k]]


def log(db,ticket,state,reason=''):
    db.execute('INSERT INTO receipt_history VALUES(?,?,?,?)',(ticket,int(time.time()),state,reason))


def enqueue(db,lid,data,phone):
    ch=data.get('receipt','')
    if ch=='':return
    if ch not in channels(db):
        raise HTTPException(422,'접수 안내 방법을 다시 선택해 주세요.')
    address=phone
    if ch=='email':
        address=data.get('receiptEmail')
        if not isinstance(address,str) or len(address)>254 or not re.fullmatch(
                r'[a-zA-Z0-9_.+%-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+',address):
            raise HTTPException(422,'접수 안내를 받을 이메일을 확인해 주세요.')
    elif not re.fullmatch('010[0-9]{8}',phone):
        raise HTTPException(422,'알림톡은 010 휴대폰 번호로만 받을 수 있습니다.')
    if db.execute("""SELECT count(*) FROM receipts r JOIN leads l ON l.id=r.lead
            WHERE r.stage='' AND r.address=? COLLATE NOCASE AND l.created>?""",(address,int(time.time())-86400)).fetchone()[0]>=3:
        raise HTTPException(429,'이 수신처의 하루 안내 한도에 도달했습니다. 안내 없이 신청할 수 있습니다.')
    cfg=settings(db)
    contact=db.execute('SELECT contact FROM campaign_contacts WHERE id=1').fetchone()[0]
    def render(text):
        return text.replace('{접수번호}',f'A-{lid:06d}').replace('{문의이메일}',contact)
    ticket=secrets.token_hex(16)
    subject,body,template=(render(cfg['subject']),render(cfg['body']),'') if ch=='email' else ('',cfg['notice'],cfg['template'])
    db.execute("INSERT INTO receipts VALUES(?,?,?,?,?,?,?,'대기',0,0,'',1)",
               (lid,ticket,ch,address,subject,body,template))
    log(db,ticket,'대기')


def connection(portal,db,cfg,ch,address):
    alerts=portal.lead_alerts
    pref=alerts.settings(db)
    pref.update(actor=cfg['actor'],template=cfg['template'],recipient=address,phone=address)
    return alerts.target(portal.ADMIN,pref,ch,db,True)


def run_one(portal):
    now=int(time.time())
    with portal.database(True) as db:
        for r in db.execute("SELECT ticket FROM receipts WHERE state='발송 중' AND due<=?",(now,)).fetchall():
            log(db,r[0],'결과 미확인','처리 시간 초과 · 발송 업체 내역 확인 필요')
        db.execute("UPDATE receipts SET state='결과 미확인' WHERE state='발송 중' AND due<=?",(now,))
        row=db.execute("SELECT * FROM receipts WHERE state IN ('대기','재시도') AND due<=? ORDER BY rowid LIMIT 1",(now,)).fetchone()
        if not row:return False
        ch,ticket=row['channel'],row['ticket']
        cfg=settings(db)
        cfg['template']=row['template']
        if cfg[ch] and stage_enabled(db,row):
            reason,address,provider=connection(portal,db,cfg,ch,row['address'])
        else:
            reason,address='신청자 안내가 꺼져 있습니다.',None
        if not address:
            log(db,ticket,'실패',reason)
            db.execute("UPDATE receipts SET state='실패' WHERE ticket=?",(ticket,))
            return True
        db.execute("UPDATE receipts SET state='발송 중',attempts=attempts+1,due=? WHERE ticket=?",(now+120,ticket))
        log(db,ticket,'발송 중')
    state,reason='발송 접수',''
    try:
        code=f"A-{row['lead']:06d}"
        if ch=='email':
            delivery.mail(address,code,'신청자 접수 안내',provider,receipt=(row['subject'],row['body']))
        else:
            delivery.kakao(address,code,row['body'],provider,receipt=True)
    except (delivery.Temporary,ConnectionRefusedError) as exc:
        state='재시도' if row['attempts']<2 else '실패'
        reason='발송 요청 한도 초과' if isinstance(exc,delivery.Temporary) else '발송 서버 연결 거부'
    except smtplib.SMTPAuthenticationError:
        state,reason='실패','SMTP 인증 실패 · 계정과 앱 비밀번호 확인'
    except smtplib.SMTPRecipientsRefused:
        state,reason='실패','수신 이메일 주소 거부'
    except smtplib.SMTPResponseException as exc:
        state,reason='실패',f'SMTP 요청 거부 ({exc.smtp_code})'
    except delivery.Rejected as exc:
        state,reason='실패',exc.reason
    except Exception:
        state,reason='결과 미확인','연결 또는 응답 오류 · 중복 발송 방지를 위해 업체 내역 확인 필요'
    with portal.database(True) as db:
        if db.execute("""UPDATE receipts SET state=?,due=? WHERE ticket=? AND state='발송 중'""",
                      (state,now+60*2**row['attempts'],ticket)).rowcount:
            log(db,ticket,state,reason)
    return True


def install(portal):
    @portal.app.post('/api/receipts')
    def save(data:dict,request:Request):
        actor=portal.admin(request)
        stage=portal.field(data,'stage',20,True)
        if stage and stage not in portal.STAGES:raise HTTPException(422,'진행 단계를 확인하세요.')
        cfg=dict(actor=actor,email=data.get('email') is True,kakao=data.get('kakao') is True)
        for k,n in [('subject',120),('body',1800),('template',100),('notice',90)]:
            cfg[k]=portal.field(data,k,n,k=='template')
            if k!='body' and any(c in cfg[k] for c in '\r\n'):
                raise HTTPException(422,'본문 외에는 줄바꿈을 사용할 수 없습니다.')
        if cfg['template'] and not re.fullmatch('[a-zA-Z0-9_-]+',cfg['template']):
            raise HTTPException(422,'알림톡 템플릿 ID를 확인하세요.')
        for k in ('subject','body','notice'):
            text=cfg[k]
            if stage:text=text.replace('{진행상태}','').replace('{연락일}','')
            if k!='notice' or stage:text=text.replace('{접수번호}','').replace('{문의이메일}','')
            if re.search('[{}]',text):raise HTTPException(422,'지원하지 않는 변수가 있습니다.')
        with portal.database(True) as db:
            if stage and any(cfg[k] and not settings(db)[k] for k in ('email','kakao')):
                raise HTTPException(422,'접수 안내에서 해당 발송 채널을 먼저 켜 주세요.')
            for ch in ('email','kakao'):
                if cfg[ch]:
                    state,address,_=connection(portal,db,cfg,ch,'check')
                    if not address:raise HTTPException(422,portal.lead_alerts.LABELS[ch]+' · '+state)
            if stage:
                db.execute("""REPLACE INTO stage_templates VALUES(:stage,:email,:kakao,:subject,:body,:template,:notice,:actor)""",dict(cfg,stage=stage))
                return {'ok':True}
            db.execute("""REPLACE INTO receipt_settings VALUES(1,:email,:kakao,:subject,:body,:template,:notice,:actor)""",cfg)
        return {'ok':True}

    @portal.app.get('/api/receipts')
    def history(request:Request):
        portal.admin(request)
        with portal.database() as db:
            events={}
            for r in db.execute('SELECT * FROM receipt_history ORDER BY rowid DESC'):
                events.setdefault(r['ticket'],[]).append(dict(at=r['at'],state=r['state'],reason=r['reason']))
            rows=[]
            for r in db.execute('SELECT * FROM receipts ORDER BY rowid DESC'):
                item=dict(r)
                item['events']=events[item['ticket']]
                address=item.pop('address')
                item['masked']=address[:1]+'***@'+address.split('@')[1] if r['channel']=='email' else '010-****-'+address[-4:]
                rows.append(item)
            return dict(settings=settings(db),templates=templates(db,portal.STAGES),rows=rows)

    @portal.app.post('/api/receipts/{lid}/retry')
    def retry(lid:int,request:Request,ticket:str=""):
        actor=portal.admin(request)
        with portal.database(True) as db:
            row=db.execute("SELECT * FROM receipts WHERE lead=? AND (ticket=? OR (?='' AND stage='')) AND state IN ('실패','결과 미확인')",(lid,ticket,ticket)).fetchone()
            if not row:raise HTTPException(409,'재발송할 수 없는 상태입니다.')
            if row['stage'] and db.execute('SELECT 1 FROM receipts WHERE lead=? AND version>?',(lid,row['version'])).fetchone():
                raise HTTPException(409,'이후 단계의 발송 기록이 있습니다.')
            if row['stage'] and db.execute('SELECT stage FROM leads WHERE id=?',(lid,)).fetchone()[0]!=row['stage']:
                raise HTTPException(409,'현재 단계와 다른 안내입니다.')
            if not stage_enabled(db,row) or not settings(db)[row['channel']]:raise HTTPException(409,'해당 채널을 먼저 켜 주세요.')
            db.execute("UPDATE receipts SET state='대기',attempts=0,due=0 WHERE ticket=?",(row["ticket"],))
            log(db,row['ticket'],'대기','재발송 요청 · '+actor)
        return {'ok':True}
