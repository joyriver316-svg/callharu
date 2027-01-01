"""Owner-managed browser service. Rehearsals and owner tests stay independent."""
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Request
from app.stores import studio_questions as sq, studio_learning as learn
from admin.policies.policy_ontology import key

SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_services(
 uid INTEGER PRIMARY KEY, verified TEXT DEFAULT '', checked INTEGER DEFAULT 0,
 config TEXT DEFAULT '', running INTEGER DEFAULT 0, access TEXT UNIQUE, revision INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS studio_requests(
 id INTEGER PRIMARY KEY, uid INTEGER, created INTEGER, receipt TEXT UNIQUE,
 reason TEXT, question TEXT, reply TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS studio_pending ON studio_requests(uid,created);
"""
KST=timezone(timedelta(hours=9))
DEFAULT=dict(days=[0,1,2,3,4],start='09:00',end='18:00',allDay=False,
             away='message',message='지금은 상담 시간이 아닙니다. 운영시간에 다시 문의해 주세요.',
             triggers=['request','unknown','approval'])


def fingerprint(p,docs,rules):
    return hashlib.sha256(json.dumps([p,docs,rules],sort_keys=True).encode()).hexdigest()


def state(portal,db,uid,p):
    docs=portal.studio_knowledge.sources(db,uid)
    rules=learn.read(db,uid,learn.version(p,docs))
    return docs,rules,fingerprint(p,docs,rules)


def record(db,uid,p,docs,rules,result,now):
    if not result['voice']:return
    version=fingerprint(p,docs,rules) if result['verdict']=='개통 가능' else ''
    # MariaDB applies assignments in order. Check the old signature before replacing it.
    db.execute("""INSERT INTO studio_services(uid,verified,checked) VALUES(?,?,?)
        ON DUPLICATE KEY UPDATE
        running=IF(verified=VALUES(verified) AND VALUES(verified)<>'',running,0),
        verified=VALUES(verified),checked=VALUES(checked),revision=revision+1""",(uid,version,now))


def validate(portal,data):
    days=data.get('days')
    if not isinstance(days,list) or not days or not all(type(i)==int and 0<=i<=6 for i in days):
        raise HTTPException(422,'운영 요일을 선택하세요.')
    times=[portal.field(data,k,5) for k in ('start','end')]
    full=data.get('allDay') is True
    if not all(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t) for t in times) or not full and times[0]==times[1]:
        raise HTTPException(422,'시작과 종료 시간을 확인하세요. 종일 운영은 24시간을 선택하세요.')
    triggers=data.get('triggers')
    if not isinstance(triggers,list) or not all(t in ('request','unknown','approval','complaint') for t in triggers):
        raise HTTPException(422,'담당자 연결 조건을 확인하세요.')
    return dict(days=sorted(set(days)),start=times[0],end=times[1],allDay=full,
                away=portal.field(data,'away',12,choices=('message','queue')),
                message=portal.field(data,'message',160),triggers=sorted(set(triggers)))


def is_open(c,now):
    local=datetime.fromtimestamp(now,KST)
    day=local.weekday()
    if c['allDay']:return day in c['days']
    t=local.strftime('%H:%M')
    if c['start']<c['end']:return day in c['days'] and c['start']<=t<c['end']
    return (day in c['days'] and t>=c['start']) or ((day-1)%7 in c['days'] and t<c['end'])


def handoff(c,sector,q,unknown):
    text=key(q)
    conditions=[('request',r'(상담원|담당자|사람|직원|상담사)(에게|와|과|을|를|한테|좀|하고|직접)*(연결|통화|상담|바꿔|부탁)','직접 연결 요청'),
                ('complaint',r'불만|항의|민원|화가나|너무화나|책임자|신고하','불만 접수')]
    for k,pattern,reason in conditions:
        if k in c['triggers'] and re.search(pattern,text):return reason
    if 'approval' in c['triggers'] and sq.blocked(sector,q):return '권한 외 요청'
    if 'unknown' in c['triggers'] and unknown:return '답변 확인 필요'
    return ''


def load(db,uid):
    return db.execute('SELECT * FROM studio_services WHERE uid=?',(uid,)).fetchone()


def describe(portal,db,uid,p):
    row=load(db,uid)
    cfg=json.loads(row['config']) if row and row['config'] else DEFAULT
    valid=bool(row and row['verified'] and row['verified']==state(portal,db,uid,p)[2])
    live=bool(valid and row['running'])
    requests=db.execute("""SELECT id,created,question,reason FROM studio_requests
        WHERE uid=? AND reply='' AND created>? ORDER BY id LIMIT 50""",(uid,portal.now()-30*86400))
    return dict(valid=valid,running=live,opened=live and is_open(cfg,portal.now()),
                checked=row['checked'] if row else 0,configured=bool(row and row['config']),
                config=cfg,revision=row['revision'] if row else 0,access=row['access'] if row else None,
                pending=[dict(r) for r in requests])


def serve(portal,data):
    token=portal.field(data,'access',64)
    with portal.database() as db:
        db.execute('BEGIN')
        row=db.execute("""SELECT s.*,b.profile FROM studio_services s JOIN businesses b ON s.uid=b.id
                          WHERE s.access=?""",(token,)).fetchone()
        if not row:raise HTTPException(404,'이 상담 주소는 유효하지 않습니다.')
        uid=row['uid']
        p=json.loads(row['profile'])
        cfg=json.loads(row['config'])
        docs,rules,version=state(portal,db,uid,p)
        from core.stores.store_guidance import bind
        p=bind(db,uid,p)
        items=sq.load(db,uid)
        terms=portal.studio_lexicon.active(db,uid,p["sector"]) if "pcm" in data else ()
    active=bool(row['running'] and row['verified']==version)
    opened=active and is_open(cfg,portal.now())
    if data.get('info') is True:return dict(shop=p['shop'],active=active,opened=opened)
    if not active:raise HTTPException(409,'현재 상담이 일시정지되었습니다.')
    if 'pcm' in data:
        heard=portal.voice_question(p,rules,data['pcm'],terms)
        if heard.get('confirm'):return portal.studio_lexicon.issue(uid,p['sector'],portal.digest(token),data['pcm'],heard)
        q=heard['text']
    else:q=portal.field(data,'question',160)
    safety=None
    if p['sector']=='미용실' and any(d.get('salon') for d in docs) and not (data.get('pcm') and not opened):
        from app.stores import salon
        safety=salon.respond(next(d for d in docs if d.get('salon')),q)
    from core.stores import store_intake
    if (opened and store_intake.intent(q) and not (safety and safety['topic']=='긴급 확인')
            and handoff(cfg,p['sector'],q,False) not in ('불만 접수','직접 연결 요청')):
        intake = store_intake.begin_public(portal, row, version, data, q)
        if intake:
            return intake
    from app.calls import dialogue
    scope=('service',uid,version)
    consulted=False
    reason=''
    if not opened:
        answer=cfg['message']
        if cfg['away']=='queue':reason='운영시간 외 문의'
    else:
        reason=handoff(cfg,p['sector'],q,False)
        answer=''
        if not reason:
            consulted=True
            query=dialogue.expand(q,dialogue.previous(scope,data.get('conversation')))
            hit=portal.consult(p,docs,learn.route(query,items,rules),query)
            answer=hit['answer']
            reason=handoff(cfg,p['sector'],q,hit['review'])
    if safety and safety['topic']=='긴급 확인':
        reason='긴급 확인'
        answer=safety['answer']
    if reason:answer=('' if opened and reason!='긴급 확인' else answer+' ')+'담당자에게 문의를 남겼습니다. 이 창에서 답변을 확인해 주세요.'
    audio=''
    if data.get('voice') is True:
        with portal.engine():audio=portal.speech.audio(answer,p['voice'],p['speed'])
    receipt=''
    with portal.database(True) as db:
        latest=load(db,uid)
        fresh=json.loads(db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()[0])
        if (latest['revision']!=row['revision'] or state(portal,db,uid,fresh)[2]!=version
                or opened!=is_open(cfg,portal.now())):
            raise HTTPException(409,'상담 상태가 변경됐습니다. 다시 문의해 주세요.')
        now=portal.now()
        if 'pcm' not in data:
            portal.studio_lexicon.record(db,uid,p['sector'],portal.digest(token),data.get('reviewId'),q,now)
        outcome='transfer' if reason else 'away' if not opened else 'review' if hit['review'] else 'ai'
        portal.studio_performance.record(db,uid,now,p['sector'],q,reason,outcome)
        previous=data.get('conversation')
        if isinstance(previous,str) and 0<len(previous)<=64 and not db.execute(
                """SELECT 1 FROM coach_sessions s JOIN studio_calls c ON c.id=s.call_id AND c.uid=s.uid
                   WHERE c.uid=? AND c.token=? AND s.version=?""",(uid,portal.digest(previous),version)).fetchone():
            data=dict(data,conversation=None)
        conversation,first=portal.studio_operations.track(portal,db,uid,data,now,outcome,with_status=True)
        portal.studio_conversion.mark(db,uid,'use',now)
        portal.studio_billing.meter(db,uid,now,first,data.get('pcm'),audio,consulted)
        gap=portal.studio_performance.classify(p['sector'],q) if reason=='답변 확인 필요' or outcome=='review' else ''
        portal.studio_coach.track(portal,db,uid,conversation,version,gap,now)
        if reason:
            receipt=secrets.token_urlsafe(32)
            db.execute('INSERT INTO studio_requests(uid,created,receipt,reason,question) VALUES(?,?,?,?,?)',
                       (uid,now,portal.digest(receipt),reason,q))
    if outcome=='ai':dialogue.remember(scope,conversation,hit)
    return dict(question=q,answer=answer,receipt=receipt,audio=audio,opened=opened,
                conversation=conversation,canResolve=outcome=='ai')


def install(portal):
    from core.stores import store_intake
    store_intake.install(portal)

    @portal.app.get('/api/service')
    def status(request:Request):
        with portal.database() as db:
            uid,p=portal.current(db,request)
            return describe(portal,db,uid,p)

    @portal.app.post('/api/service')
    def manage(request:Request,data:dict):
        action=portal.field(data,'action',10,choices=('save','start','pause','reply'))
        with portal.database(True) as db:
            uid,p=portal.current(db,request)
            row=load(db,uid)
            if action=='reply':
                text=portal.field(data,'reply',300)
                if type(data.get('id'))!=int or not db.execute("""UPDATE studio_requests SET reply=?
                        WHERE uid=? AND id=? AND reply='' AND created>?""",
                        (text,uid,data['id'],portal.now()-2592000)).rowcount:
                    raise HTTPException(409,'이미 답변했거나 만료된 문의입니다.')
            elif action=='pause':
                db.execute('UPDATE studio_services SET running=0,revision=revision+1 WHERE uid=?',(uid,))
            else:
                if not row or row['verified']!=state(portal,db,uid,p)[2]:
                    raise HTTPException(409,'현재 정책으로 음성 리허설을 통과해 주세요.')
                if data.get('revision')!=row['revision']:raise HTTPException(409,'설정이 변경됐습니다. 새로고침하세요.')
                if action=='save':
                    config=validate(portal,data)
                    db.execute('UPDATE studio_services SET config=?,revision=revision+1 WHERE uid=?',(json.dumps(config),uid))
                else:
                    if not row['config']:raise HTTPException(409,'운영 설정을 먼저 저장하세요.')
                    portal.studio_conversion.mark(db,uid,'open',portal.now())
                    db.execute('UPDATE studio_services SET running=1,access=COALESCE(access,?),revision=revision+1 WHERE uid=?',
                               (secrets.token_urlsafe(32),uid))
            return describe(portal,db,uid,p)

    @portal.app.post('/api/service/chat')
    def chat(data:dict):
        return serve(portal,data)

    @portal.app.post('/api/service/receipt')
    def receipt(data:dict):
        token=portal.field(data,'receipt',64)
        with portal.database() as db:
            row=db.execute('SELECT reply FROM studio_requests WHERE receipt=? AND created>?',
                           (portal.digest(token),portal.now()-2592000)).fetchone()
        if not row:raise HTTPException(404,'문의가 만료되었습니다.')
        return dict(reply=row[0])
