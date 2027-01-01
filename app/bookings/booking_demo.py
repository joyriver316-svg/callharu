"""Persistent loopback booking sandbox. Run only as its own Python process."""
import json
import hashlib
from fastapi import FastAPI,HTTPException

NAMES={'demo':'김하늘','demo2':'이서준','demo3':'박지우'}

from shared.db import sqlstore
from contextlib import closing, asynccontextmanager
from datetime import datetime,timedelta
import uvicorn
from fastapi.responses import FileResponse,JSONResponse
from app import callharu_portal as portal


def setup():
    folder=portal.ROOT/'data'/'booking-demo'
    folder.mkdir(exist_ok=True,parents=True)
    portal.DB=folder/'app'
    portal.ADMIN=folder/'staff'
    with closing(sqlstore.connect(portal.ADMIN)) as staff,staff:
        staff.execute('CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY,login TEXT,name TEXT,enabled INTEGER)')
        staff.executemany('REPLACE INTO accounts VALUES(?,?,?,1)',[(i,k,v) for i,(k,v) in enumerate(NAMES.items(),1)])
    with portal.database() as db:
        db.executescript(portal.SCHEMA+portal.lead_alerts.SCHEMA+"""
        CREATE TABLE IF NOT EXISTS demo_notices(
          id INTEGER PRIMARY KEY AUTOINCREMENT,lead INTEGER,at INTEGER,title TEXT,message TEXT,test INTEGER);
        CREATE INDEX IF NOT EXISTS demo_notice_lead ON demo_notices(lead,id);
        CREATE TRIGGER IF NOT EXISTS demo_notice_purge AFTER DELETE ON leads BEGIN
          DELETE FROM demo_notices WHERE lead=OLD.id;
        END;
        CREATE TABLE IF NOT EXISTS demo_events(
          seq INTEGER PRIMARY KEY AUTOINCREMENT,lead INTEGER,at INTEGER,action TEXT,
          owner TEXT,day TEXT,clock TEXT,minutes INTEGER);
        CREATE TRIGGER IF NOT EXISTS demo_event AFTER INSERT ON changes BEGIN
          INSERT INTO demo_events(lead,at,action,owner,day,clock,minutes)
          SELECT NEW.lead,NEW.at,NEW.actor,l.owner,l.follow,coalesce(s.clock,''),coalesce(c.minutes,30)
          FROM leads l LEFT JOIN lead_slots s ON l.id=s.lead
          LEFT JOIN consultation_lengths c ON l.id=c.lead WHERE l.id=NEW.lead;
        END;
        CREATE TRIGGER IF NOT EXISTS demo_purge AFTER DELETE ON leads BEGIN
          DELETE FROM demo_events WHERE lead=OLD.id;
        END;
        """)
        portal.lead_alerts.lead_receipts.migrate(db)
        old=portal.lead_routing.config(db)['shifts'].get('demo',{})
        personal=[b for b in old.get('blocks',[]) if b['kind']=='개인']
        if not personal:
            tomorrow=datetime.now(portal.lead_follow.KST).date()+timedelta(days=1)
            personal=[dict(kind='개인',date=tomorrow.isoformat(),start='16:30',end='17:30')]
        def shift(begin,end,minutes,gap,days,lunch,rest):
            return dict(portal.lead_routing.SHIFT,start=begin,end=end,duration=minutes,buffer=gap,
                        days=days,horizon=14,blocks=[dict(kind=k,date='',start=a,end=b) for k,(a,b) in
                        [('점심',lunch),('휴게',rest)]])
        shifts={
            'demo':shift('09:00','18:00',45,10,[0,1,2,3,4],('12:00','13:00'),('15:00','15:30')),
            'demo2':shift('08:00','16:00',30,10,[1,2,3,4,5],('11:30','12:30'),('14:30','14:50')),
            'demo3':shift('12:00','21:00',60,15,[0,3,4,5,6],('13:00','14:00'),('17:00','17:30'))}
        shifts['demo']['blocks']+=personal
        rule=dict(portal.lead_routing.DEFAULT,active=True,pool={n:list(portal.EXAMPLES) for n in NAMES},shifts=shifts)
        db.execute('REPLACE INTO routing_config VALUES(1,?)',(json.dumps(rule),))


@asynccontextmanager
async def sandbox(app):
    setup()
    yield


def current(db,token):
    digest=hashlib.sha256(token.encode()).hexdigest()
    ref=db.execute('SELECT lead FROM appointment_links WHERE digest=?',(digest,)).fetchone()
    if not ref:raise HTTPException(404,'체험 링크가 만료되었습니다.')
    return portal.lead_appointments.current(db,ref[0])


def signup(data:dict):
    result=portal.apply(data)
    if not result.get('appointment'):raise HTTPException(409,'새 신청을 시작해 주세요.')
    with portal.database(True) as db:
        row=current(db,result['appointment'])
        routing=portal.lead_routing
        cfg=routing.config(db)
        names=routing.ranked(cfg,NAMES,routing.workload(db),row['sector'])
        now=portal.now()
        local=datetime.fromtimestamp(now,portal.lead_follow.KST)
        # Prefer on-duty staff. Outside opening hours reserve a provisional contact.
        free=[n for n in names if routing.availability(cfg,n,local,{})=='배정 가능']
        owner=(free or names)[0]
        routing.assign(portal,db,row,owner,'자동 배정',now)
        return dict(result,advisor=NAMES[owner],number=row['id'])


def state():
    with portal.database() as db:
        db.execute('BEGIN')
        shifts=portal.lead_routing.config(db)['shifts']
        rows=[dict(r) for r in db.execute("""SELECT l.id,l.version,l.sector,l.owner,l.follow,coalesce(s.clock,'') clock,
            coalesce(c.minutes,30) minutes,l.stage FROM leads l LEFT JOIN lead_slots s ON s.lead=l.id
            LEFT JOIN consultation_lengths c ON c.lead=l.id WHERE l.created>? ORDER BY l.id DESC""",
            (portal.now()-90*86400,))]
        events=[dict(r) for r in db.execute("""SELECT e.* FROM demo_events e JOIN leads l ON l.id=e.lead
            WHERE l.created>? ORDER BY e.seq DESC LIMIT 100""",(portal.now()-90*86400,))]
        for event in events:
            if event['action']=='자동 배정':continue
            previous=db.execute('SELECT day,clock,owner FROM demo_events WHERE lead=? AND seq<? ORDER BY seq DESC LIMIT 1',
                                (event['lead'],event['seq'])).fetchone()
            if previous:event['before']=dict(previous)
        return dict(today=datetime.now(portal.lead_follow.KST).date().isoformat(),names=NAMES,
                    shifts=shifts,rows=rows,events=events)


def schedule_text(row):
    return f"{row['follow']} {row['clock']} · {NAMES[row['owner']]} · {row['duration']}분"


def admin_booking(data:dict):
    lid=data.get('id')
    action=data.get('action')
    if type(lid)!=int or type(data.get('version'))!=int or action not in ('options','move','cancel','testChange','testCancel'):
        raise HTTPException(422,'예약과 작업을 선택하세요.')
    with portal.database(action!='options') as db:
        if action=='options':db.execute('BEGIN')
        old=portal.lead_appointments.current(db,lid)
        now=portal.now()
        if not old or old['version']!=data['version'] or not old['follow'] or not old['clock']:
            raise HTTPException(409,'이미 변경된 예약입니다. 창을 닫고 다시 선택하세요.')
        if portal.lead_appointments.when(old['follow'],old['clock'])<=now:
            raise HTTPException(409,'상담 시작 시간이 지났습니다.')
        if action in ('options','move'):
            owner=portal.field(data,'owner',64)
            if owner not in NAMES:raise HTTPException(422,'담당자를 확인하세요.')
            # Keep the original time selectable when moving between staff.
            candidate=dict(old)
            if owner!=old['owner']:candidate['clock']=''
            plan=portal.lead_appointments.lead_booking.plan(db,candidate,now,{owner})
            if action=='options':
                return dict(slots={d:list(times) for d,times in plan.items()})
            day=portal.field(data,'day',10)
            clock=portal.field(data,'clock',5)
            if clock not in plan.get(day,{}):
                raise HTTPException(409,'이 시간은 예약할 수 없습니다. 다른 시간을 선택하세요.')
            choice=portal.lead_calendar.validate(portal,db,lid,dict(owner=owner,follow=day,clock=clock,version=old['version']))
        cancel=action in ('cancel','testCancel')
        test=action.startswith('test')
        title='예약 취소' if cancel else '예약 변경'
        previous=schedule_text(old)
        if not test:
            if cancel:
                owner,day=old['owner'],''
            stage='보류' if cancel else '상담 예정'
            db.execute("UPDATE leads SET owner=?,follow=?,stage=?,version=version+1 WHERE id=?",
                       (owner,day,stage,lid))
            if not cancel:
                portal.lead_desk.bind(db,portal.ADMIN,lid,owner)
                portal.lead_calendar.save_slot(db,lid,clock,choice['duration'])
            db.execute('INSERT INTO changes VALUES(?,?,?,?,?)',(lid,'관리자 '+title,now,stage,owner))
            portal.lead_routing.changed(db,old,owner,stage,day,True,now)
            portal.lead_appointments.sync(db,old,now)
        if test:
            message=previous+' · '+title+' 안내 예시입니다. 실제 예약은 유지됩니다.'
        elif cancel:
            message=previous+' 상담이 취소되었습니다. 다른 시간으로 다시 예약할 수 있습니다.'
        else:
            message=previous+' → '+schedule_text(portal.lead_appointments.current(db,lid))
        db.execute('INSERT INTO demo_notices(lead,at,title,message,test) VALUES(?,?,?,?,?)',
                   (lid,now,title,message,test))
        return dict(ok=True,message=message)


def inbox(data:dict):
    token=portal.field(data,'token',64)
    with portal.database() as db:
        db.execute('BEGIN')
        row=current(db,token)
        if row['created']+90*86400<=portal.now():raise HTTPException(404,'체험 링크가 만료되었습니다.')
        notices=[dict(n) for n in db.execute("""SELECT id,at,title,message,test FROM demo_notices
            WHERE lead=? ORDER BY id DESC LIMIT 10""",(row['id'],))]
        return dict(version=row['version'],notices=notices)


def run():
    app=FastAPI(lifespan=sandbox,docs_url=None,redoc_url=None,openapi_url=None,redirect_slashes=False)
    app.middleware('http')(portal.private)
    @app.middleware('http')
    async def restrict(req,call_next):
        if req.headers.get('host') not in ('127.0.0.1:8022','localhost:8022'):
            return JSONResponse({},404)
        return await call_next(req)
    app.get('/')(portal.home)
    app.get('/calendar')(portal.home)
    app.get('/api/options')(portal.options)
    app.post('/api/apply')(signup)
    app.get('/api/demo-state')(state)
    app.post('/api/demo-booking')(admin_booking)
    app.post('/api/demo-inbox')(inbox)
    appointment=next(r.endpoint for r in portal.app.routes if r.path=='/api/appointment')
    @app.post('/api/appointment')
    def reserve(data:dict):
        if data.get('request'):raise HTTPException(422,'체험에서는 빈 시간을 직접 선택하세요.')
        result=appointment(data)
        with portal.database() as db:
            row=current(db,data['token'].strip())
            return dict(result,advisor=NAMES.get(row['owner'],''),number=row['id'])
    @app.get('/portal/{file}')
    def asset(file:str):
        if file in ('work.js','booking_demo.css'):
            return FileResponse(portal.WEB/'bookings'/('booking_demo.js' if file=='work.js' else file))
        return portal.asset(file)
    uvicorn.run(app,host='127.0.0.1',port=8022,access_log=False)


if __name__=='__main__':
    run()
