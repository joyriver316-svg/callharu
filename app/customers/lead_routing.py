"""Local assignment queue. Public signup only fires a MariaDB trigger."""
from datetime import datetime, timedelta
import json
import logging
import re
import secrets
import time
from fastapi import HTTPException, Request
from app.customers import lead_follow
from admin.policies import policy_delivery as delivery

SCHEMA="""
CREATE TABLE IF NOT EXISTS routing_config(id INTEGER PRIMARY KEY, body TEXT);
CREATE TABLE IF NOT EXISTS routing_queue(lead INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS routing_wait(lead INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS routing_previous(lead INTEGER,owner TEXT,PRIMARY KEY(lead,owner));
CREATE TRIGGER IF NOT EXISTS routing_clear_wait AFTER DELETE ON routing_queue BEGIN
 DELETE FROM routing_wait WHERE lead=OLD.lead;
END;
CREATE TRIGGER IF NOT EXISTS routing_clear_previous AFTER DELETE ON leads BEGIN
 DELETE FROM routing_previous WHERE lead=OLD.id;
END;
CREATE TABLE IF NOT EXISTS routing_clock(lead INTEGER PRIMARY KEY, since INTEGER, generation INTEGER);
CREATE TABLE IF NOT EXISTS routing_jobs(
 ticket TEXT PRIMARY KEY,lead INTEGER,generation INTEGER,kind TEXT,owner TEXT,channel TEXT,
 state TEXT,attempts INTEGER,due INTEGER,changed INTEGER,UNIQUE(lead,generation,kind,channel));
CREATE INDEX IF NOT EXISTS route_ready ON routing_jobs(state,due);
CREATE TRIGGER IF NOT EXISTS route_signup AFTER INSERT ON leads
 WHEN EXISTS(SELECT 1 FROM routing_config WHERE id=1 AND json_extract(body,'$.active')=1)
 BEGIN INSERT INTO routing_queue VALUES(NEW.id); END;
CREATE TRIGGER IF NOT EXISTS route_delete AFTER DELETE ON leads BEGIN
 DELETE FROM routing_queue WHERE lead=OLD.id;
 DELETE FROM routing_clock WHERE lead=OLD.id;
 DELETE FROM routing_jobs WHERE lead=OLD.id;
END;
"""
DEFAULT=dict(active=False,reassign=False,shifts={},hours=24,pool={},email=False,kakao=False,admin_email=False,
             admin_kakao=False,template='',actor='')
CHANNELS=('email','kakao')


def config(db):
    row=db.execute('SELECT body FROM routing_config WHERE id=1').fetchone()
    return dict(DEFAULT,**json.loads(row[0])) if row else dict(DEFAULT)


SHIFT=dict(days=list(range(7)),start='00:00',end='00:00',limit=0,off=[],duration=30,horizon=21,buffer=0)


def parse_blocks(items):
    if not isinstance(items,list) or len(items)>200:
        raise HTTPException(422,'예약 제외 시간은 담당자별로 200개까지 등록할 수 있습니다.')
    result=[]
    for b in items:
        if not isinstance(b,dict) or b.get('kind') not in ('점심','휴게','개인'):
            raise HTTPException(422,'제외 시간 유형을 확인하세요.')
        start,end,date=(b.get(k) for k in ('start','end','date'))
        if not all(isinstance(t,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t) for t in (start,end)) or start==end:
            raise HTTPException(422,'시작과 종료 시각을 다르게 지정하세요.')
        if b['kind']=='개인':
            try:
                if not isinstance(date,str) or datetime.fromisoformat(date).date().isoformat()!=date:raise ValueError
            except ValueError:raise HTTPException(422,'개인 일정 날짜를 선택하세요.') from None
        else:
            date=''
        entry=dict(kind=b['kind'],start=start,end=end,date=date)
        if entry not in result:result.append(entry)
    return result


def exclusions(shift,day):
    for block in shift.get('blocks',[]):
        if block['date'] and block['date']!=day.date().isoformat():continue
        first,last=(day.replace(hour=int(t[:2]),minute=int(t[3:]),second=0,microsecond=0)
                    for t in (block['start'],block['end']))
        if first>last:last+=timedelta(days=1)
        yield first,last,block['kind']


def parse_shifts(raw,users):
    if not isinstance(raw,dict):raise HTTPException(422,'근무 설정을 확인하세요.')
    result={}
    for name,s in raw.items():
        if name not in users or not isinstance(s,dict):raise HTTPException(422,'활성 계정을 확인하세요.')
        days,off,limit=s.get('days'),s.get('off'),s.get('limit')
        if (not isinstance(days,list) or not all(type(d)==int and 0<=d<=6 for d in days)
                or type(limit)!=int or not 0<=limit<=9999
                or not all(isinstance(s.get(k),str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',s[k]) for k in ('start','end'))):
            raise HTTPException(422,'근무 요일, 시간 및 일일 한도를 확인하세요.')
        if not isinstance(off,list) or len(off)>365:raise HTTPException(422,'휴무일은 최대 365개입니다.')
        for day in off:
            try:
                if not isinstance(day,str) or datetime.fromisoformat(day).date().isoformat()!=day:raise ValueError
            except ValueError:raise HTTPException(422,'휴무일은 YYYY-MM-DD 형식으로 입력하세요.') from None
        options={k:s.get(k,SHIFT[k]) for k in ('duration','horizon','buffer')}
        for k,lo,hi,step in [('duration',10,180,5),('horizon',1,90,1),('buffer',0,120,5)]:
            if type(options[k]) is not int or not lo<=options[k]<=hi or options[k]%step:
                raise HTTPException(422,'상담 10~180분, 준비 0~120분은 5분 단위로, 예약 기간은 1~90일로 입력하세요.')
        result[name]=dict(**options,blocks=parse_blocks(s.get('blocks',[])),days=sorted(set(days)),off=sorted(set(off)),limit=limit,start=s['start'],end=s['end'])
    return result


def daily(db,local):
    start=int(local.replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    return dict(db.execute("""WITH history AS (
        SELECT owner,at,lag(owner,1,'') OVER(PARTITION BY lead ORDER BY rowid) previous FROM changes)
        SELECT owner,count(*) FROM history WHERE owner!='' AND owner!=previous
        AND at>=? AND at<? GROUP BY owner""",(start,start+86400)))


def availability(cfg,name,local,counts):
    s=cfg.get('shifts',{}).get(name,SHIFT)
    hour=local.strftime('%H:%M')
    begin,end=s['start'],s['end']
    if local.date().isoformat() in s['off']:return '휴무'
    base=local-timedelta(days=1) if begin>end and hour<end else local
    if base.weekday() not in s['days'] or base.date().isoformat() in s['off']:return '휴무'
    if (begin<end and not begin<=hour<end) or (begin>end and end<=hour<begin):return '근무 외'
    for d in (local-timedelta(days=1),local):
        for a,b,kind in exclusions(s,d):
            if a<=local<b:return kind+' 시간'
    if s['limit'] and counts.get(name,0)>=s['limit']:return '한도 도달'
    return '배정 가능'


def workload(db):
    return {r[0]:(r[1],r[2]) for r in db.execute("""SELECT owner,
        sum(stage IN ('신규 신청','상담 예정','무료 체험') OR (stage='보류' AND follow!='')),max(id)
        FROM leads WHERE owner!='' GROUP BY owner""")}


def ranked(cfg,users,loads,sector,exclude=''):
    def key(name):
        active,last=loads.get(name,(0,0))
        return active,last,name
    return sorted((name for name,allowed in cfg['pool'].items()
                   if name in users and name!=exclude and sector in allowed),key=key)


def deadline(row,since,hours):
    if row['stage'] in lead_follow.CLOSED:return None
    if row['follow']:
        try:
            end=datetime.fromisoformat(row['follow']).replace(tzinfo=lead_follow.KST)+timedelta(days=1)
            since=max(since,int(end.timestamp()))
        except ValueError:pass
    elif row['stage'] not in ('신규 신청','상담 예정'):return None
    return since+hours*3600


def enqueue(db,cfg,lid,generation,owner,kind,now):
    for ch in CHANNELS:
        if not cfg[('admin_' if kind in ('미처리','관리자 재배정') else '')+ch]:continue
        db.execute("""INSERT OR IGNORE INTO routing_jobs VALUES(?,?,?,?,?,?,'대기',0,?,?)""",
                   (secrets.token_hex(16),lid,generation,kind,owner,ch,now,now))


def changed(db,old,owner,stage,follow,summary,now,automatic=False):
    moved=old['owner']!=owner
    if not (moved or summary or old['stage']!=stage or old['follow']!=follow):return
    lid=old['id']
    if not automatic:db.execute('DELETE FROM routing_previous WHERE lead=?',(lid,))
    generation=old['version']+1
    db.execute('DELETE FROM routing_queue WHERE lead=?',(lid,))
    db.execute('REPLACE INTO routing_clock VALUES(?,?,?)',(lid,now,generation))
    if moved and owner and stage not in lead_follow.CLOSED:
        enqueue(db,config(db),lid,generation,owner,'재배정' if old['owner'] else '신규 배정',now)


def assign(portal,db,row,owner,actor,now):
    lid=row['id']
    before=portal.lead_appointments.current(db,lid)
    portal.lead_desk.bind(db,portal.ADMIN,lid,owner)
    if not db.execute('SELECT uid FROM lead_assignment WHERE lead=?',(lid,)).fetchone()[0]:
        raise HTTPException(409,'활성 담당자 계정을 선택하세요.')
    db.execute('UPDATE leads SET owner=?,version=version+1 WHERE id=?',(owner,lid))
    db.execute('INSERT INTO changes VALUES(?,?,?,?,?)',(lid,actor,now,row['stage'],owner))
    portal.lead_appointments.sync(db,before,now)
    changed(db,row,owner,row['stage'],row['follow'],False,now,actor=='자동 재배정')


def scan(portal,now,check_late=True):
    with portal.database() as db:
        if not db.execute('SELECT 1 FROM routing_config').fetchone():return
        if not check_late and not db.execute('SELECT 1 FROM routing_queue WHERE lead NOT IN (SELECT lead FROM routing_wait)').fetchone():return
    local=datetime.fromtimestamp(now,lead_follow.KST)
    with portal.database(True) as db:
        cfg=config(db)
        users=lead_follow.accounts(portal)
        loads=workload(db)
        counts=daily(db,local)

        def choose(row,blocked):
            for name in ranked(cfg,users,loads,row['sector'],row['owner']):
                if name not in blocked and availability(cfg,name,local,counts)=='배정 가능':
                    return name

        def move(row,owner,actor):
            assign(portal,db,row,owner,actor,now)
            counts[owner]=counts.get(owner,0)+1
            loads[owner]=(loads.get(owner,(0,0))[0]+1,row['id'])
            old=row['owner']
            if old in loads:loads[old]=(max(0,loads[old][0]-1),loads[old][1])

        if check_late:
            db.execute("UPDATE routing_jobs SET state='결과 미확인' WHERE state='발송 중' AND due<=?",(now,))
            rows=db.execute("""SELECT l.*,coalesce(c.since,l.created) since,coalesce(c.generation,1) generation
                                FROM leads l LEFT JOIN routing_clock c ON c.lead=l.id ORDER BY since,l.id""").fetchall()
            for r in rows:
                due=deadline(r,r['since'],cfg['hours'])
                if not due or now<due:continue
                lid=r['id']
                if cfg['reassign'] and r['owner']:
                    blocked={v[0] for v in db.execute("SELECT owner FROM routing_previous WHERE lead=?",(lid,))}
                    owner=choose(r,blocked)
                    if owner:
                        move(r,owner,'자동 재배정')
                        db.execute('INSERT OR IGNORE INTO routing_previous VALUES(?,?)',(lid,r['owner']))
                        enqueue(db,cfg,lid,r['version']+1,owner,'관리자 재배정',now)
                        enqueue(db,cfg,lid,r['version']+1,r['owner'],'배정 해제',now)
                        continue
                enqueue(db,cfg,lid,r['generation'],r['owner'],'미처리',now)

        waiting=db.execute("""SELECT l.* FROM routing_queue q JOIN leads l ON l.id=q.lead
                            ORDER BY q.lead""").fetchall()
        for row in waiting:
            if row['owner'] or row['stage']!='신규 신청' or not cfg['active']:
                db.execute('DELETE FROM routing_queue WHERE lead=?',(row['id'],))
                continue
            owner=choose(row,set())
            if owner:move(row,owner,'자동 배정')
            else:db.execute('INSERT OR IGNORE INTO routing_wait VALUES(?)',(row['id'],))


def dispatch(portal,now):
    sql="SELECT * FROM routing_jobs WHERE state IN ('대기','재시도') AND due<=? ORDER BY rowid LIMIT 1"
    with portal.database() as db:
        if not db.execute(sql,(now,)).fetchone():return False
    with portal.database(True) as db:
        job=db.execute(sql,(now,)).fetchone()
        if not job:return False
        ch,kind,ticket=job['channel'],job['kind'],job['ticket']
        cfg=config(db)
        row=db.execute("""SELECT l.*,coalesce(c.since,l.created) since,coalesce(c.generation,1) generation
                          FROM leads l LEFT JOIN routing_clock c ON c.lead=l.id WHERE l.id=?""",(job['lead'],)).fetchone()
        admin=kind in ('미처리','관리자 재배정')
        valid=cfg[('admin_' if admin else '')+ch] and row['owner']==job['owner']
        if kind=='배정 해제':
            valid=cfg[ch] and row['owner']!=job['owner']
        elif kind=='관리자 재배정':
            valid=valid and row['stage'] not in lead_follow.CLOSED
        elif admin:
            due=deadline(row,row['since'],cfg['hours'])
            valid=valid and row['generation']==job['generation'] and due and now>=due
        else:
            valid=valid and row['stage'] not in lead_follow.CLOSED and not db.execute(
                """SELECT 1 FROM routing_jobs WHERE lead=? AND generation>? AND kind!='미처리'""",
                (job['lead'],job['generation'])).fetchone()
        if not valid:
            db.execute("UPDATE routing_jobs SET state='취소',changed=? WHERE ticket=?",(now,ticket))
            return True
        if admin:
            address=portal.lead_alerts.settings(db)['recipient' if ch=='email' else 'phone']
        else:
            address=lead_follow.accounts(portal).get(job['owner'],{}).get(ch)
        reason,address,provider=portal.lead_alerts.lead_receipts.connection(portal,db,cfg,ch,address)
        if not address:
            db.execute("UPDATE routing_jobs SET state=?,changed=? WHERE ticket=?",(reason,now,ticket))
            return True
        db.execute("UPDATE routing_jobs SET state='발송 중',attempts=attempts+1,due=?,changed=? WHERE ticket=?",
                   (now+180,now,ticket))
    code=f"A-{job['lead']:06d}"
    label=f"상담 미처리 {cfg['hours']}시간 경과" if kind=='미처리' else ('상담 자동 재배정' if admin else '상담 '+kind)
    try:
        if ch=='email':
            delivery.mail(address,code,label,provider,receipt=(
                f'[Callharu] {label} · {code}',f'{label}\n관리번호 {code}\n사전 신청 관리에서 확인해 주세요.'))
        else:delivery.kakao(address,code,label,provider)
        state='발송 접수'
    except (delivery.Temporary,ConnectionRefusedError):
        state='재시도' if job['attempts']<2 else '연결 실패'
    except delivery.smtplib.SMTPAuthenticationError:state='SMTP 인증 실패'
    except (delivery.Rejected,delivery.smtplib.SMTPResponseException,delivery.smtplib.SMTPRecipientsRefused):
        state='발송 거부'
    except Exception:state='결과 미확인'
    with portal.database(True) as db:
        db.execute("UPDATE routing_jobs SET state=?,due=?,changed=? WHERE ticket=? AND state='발송 중'",
                   (state,now+60*2**job['attempts'],now,ticket))
    return True


def worker(portal,stop):
    next_check=0
    while not stop.wait(3):
        try:
            now=portal.now()
            scan(portal,now,now>=next_check)
            if now>=next_check:next_check=now+30
            for _ in range(12):
                if stop.is_set() or not dispatch(portal,portal.now()):break
        except Exception:
            logging.exception('Assignment worker failed')
            stop.wait(10)


def dashboard(db,rows,staff,now):
    cfg=config(db)
    users={a['login'] for a in staff}
    loads=workload(db)
    local=datetime.fromtimestamp(now,lead_follow.KST)
    counts=daily(db,local)
    statuses={name:availability(cfg,name,local,counts) for name in users}
    clocks=dict(db.execute('SELECT lead,since FROM routing_clock'))
    for r in rows:
        due=deadline(r,clocks.get(r['id'],r['created']),cfg['hours'])
        r['late']=bool(due and now>=due)
        r['unassigned']=r['stage'] not in lead_follow.CLOSED and (not r['assigned'] or r['owner'] not in users)
        r['choices']=[n for n in ranked(cfg,users,loads,r['sector'],r['owner']) if statuses[n]=='배정 가능']
    jobs=[dict(r) for r in db.execute("SELECT * FROM routing_jobs ORDER BY changed DESC,rowid DESC LIMIT 100")]
    return dict(config=cfg,counts=counts,statuses=statuses,loads={k:v[0] for k,v in loads.items()},jobs=jobs)


def install(portal):
    @portal.app.post('/api/routing')
    def save(data:dict,request:Request):
        actor=portal.admin(request)
        cfg={k:data.get(k) is True for k in ('active','reassign','email','kakao','admin_email','admin_kakao')}
        hours=data.get('hours')
        if type(hours)!=int or not 1<=hours<=720:raise HTTPException(422,'기준은 1~720시간으로 입력하세요.')
        pool=data.get('pool')
        users=lead_follow.accounts(portal)
        if not isinstance(pool,dict) or ((cfg['active'] or cfg['reassign']) and not pool):
            raise HTTPException(422,'자동 배정할 담당자와 업종을 선택하세요.')
        for name,allowed in pool.items():
            if name not in users or not isinstance(allowed,list) or not allowed or not all(
                    isinstance(s,str) and s in portal.EXAMPLES for s in allowed):
                raise HTTPException(422,'활성 계정과 담당 업종을 확인하세요.')
        template=portal.field(data,'template',100,True)
        if template and not re.fullmatch('[A-Za-z0-9_-]+',template):raise HTTPException(422,'템플릿 ID를 확인하세요.')
        cfg['shifts']=parse_shifts(data.get('shifts',{}),users)
        cfg.update(hours=hours,pool=pool,actor=actor,template=template)
        with portal.database(True) as db:
            for ch in CHANNELS:
                if not cfg[ch] and not cfg['admin_'+ch]:continue
                dest=portal.lead_alerts.settings(db)['recipient' if ch=='email' else 'phone'] if cfg['admin_'+ch] else 'check'
                reason,address,_=portal.lead_alerts.lead_receipts.connection(portal,db,cfg,ch,dest)
                if not address:raise HTTPException(422,portal.lead_alerts.LABELS[ch]+' · '+reason)
            db.execute('REPLACE INTO routing_config VALUES(1,?)',(json.dumps(cfg),))
            portal.lead_appointments.lead_booking.publish(portal,db)
        return {'ok':True}

    @portal.app.post('/api/routing/{lid}')
    def transfer(lid:int,data:dict,request:Request):
        actor=portal.admin(request)
        owner=portal.field(data,'owner',64)
        with portal.database(True) as db:
            row=db.execute('SELECT * FROM leads WHERE id=?',(lid,)).fetchone()
            if not row or type(data.get('version'))!=int or row['version']!=data['version']:
                raise HTTPException(409,'상담이 변경되었습니다. 새로고침하세요.')
            if owner==row['owner'] or row['stage'] in lead_follow.CLOSED:
                raise HTTPException(409,'다른 담당자와 진행 중인 상담을 선택하세요.')
            assign(portal,db,row,owner,actor,portal.now())
        return {'ok':True}
