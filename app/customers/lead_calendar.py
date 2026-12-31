"""Calendar edits share lead versions, assignment access and the notification transaction."""
from datetime import datetime, timedelta
import re
from fastapi import Request,HTTPException
from app.customers import lead_routing
from app.customers import lead_follow

SCHEMA="""
CREATE TABLE IF NOT EXISTS lead_slots(lead INTEGER PRIMARY KEY,clock TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS clear_lead_slot AFTER DELETE ON leads BEGIN
 DELETE FROM lead_slots WHERE lead=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS change_lead_date AFTER UPDATE OF follow,owner,stage ON leads
 WHEN OLD.follow!=NEW.follow OR OLD.owner!=NEW.owner OR NEW.stage IN ('상담 완료','서비스 도입 확정','도입 완료')
 BEGIN DELETE FROM lead_slots WHERE lead=OLD.id; END;
CREATE TABLE IF NOT EXISTS consultation_lengths(lead INTEGER PRIMARY KEY, minutes INTEGER NOT NULL);
CREATE TRIGGER IF NOT EXISTS clear_consultation_length AFTER DELETE ON lead_slots
 BEGIN DELETE FROM consultation_lengths WHERE lead=OLD.lead; END;
"""


def save_slot(db,lid,clock,duration):
    db.execute('REPLACE INTO lead_slots VALUES(?,?)',(lid,clock))
    db.execute('REPLACE INTO consultation_lengths VALUES(?,?)',(lid,duration))


def windows(shift,day):
    """Working intervals starting today or continuing from the previous night."""
    for base in (day-timedelta(days=1),day):
        if base.weekday() not in shift['days'] or base.date().isoformat() in shift['off']:
            continue
        start,end=shift['start'],shift['end']
        if start==end:
            start=end='00:00'
        begin,finish=(base+timedelta(hours=int(t[:2]),minutes=int(t[3:])) for t in (start,end))
        if finish<=begin:
            midnight=base+timedelta(days=1)
            finish=midnight if midnight.date().isoformat() in shift['off'] else finish+timedelta(days=1)
        if finish>day:
            cursor=begin
            blocked=sorted(pair for n in (-1,0,1)
                           for pair in lead_routing.exclusions(shift,base+timedelta(days=n)))
            for a,b,_ in blocked:
                if b<=cursor:continue
                if a>=finish:break
                if a>cursor and a>day:yield cursor,a
                cursor=max(cursor,b)
            if cursor<finish:yield cursor,finish


def occupied(db,lid,first,last):
    from collections import Counter,defaultdict
    counts=Counter()
    busy=defaultdict(list)
    for owner,date,clock,minutes in db.execute("""SELECT l.owner,l.follow,s.clock,coalesce(c.minutes,30)
        FROM leads l LEFT JOIN lead_slots s ON s.lead=l.id LEFT JOIN consultation_lengths c ON c.lead=l.id
        WHERE l.id!=? AND l.follow BETWEEN ? AND ? AND l.stage NOT IN (?,?,?)""",
        (lid,(first-timedelta(days=1)).isoformat(),(last+timedelta(days=1)).isoformat(),*lead_follow.CLOSED)):
        counts[owner,date]+=1
        if clock:
            at=datetime.fromisoformat(date+'T'+clock)
            for delta in (-1,0,1):
                busy[owner,(at.date()+timedelta(days=delta)).isoformat()].append((at,at+timedelta(minutes=minutes)))
    return counts,busy


def overlaps(at,length,gap,intervals):
    return any(at<end+gap and start<at+length+gap for start,end in intervals)


def validate(portal,db,lid,data):
    row=db.execute("SELECT * FROM leads WHERE id=?",(lid,)).fetchone()
    if not row or row['version']!=data['version']:
        raise HTTPException(409,'상담이 변경되었습니다. 캘린더를 새로고침하세요.')
    if row['stage'] in lead_follow.CLOSED:raise HTTPException(409,'종료된 상담입니다.')
    owner=portal.field(data,'owner',64)
    follow=portal.field(data,'follow',10)
    clock=portal.field(data,'clock',5,True)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',follow) or (clock and not re.fullmatch(r'[0-9]{2}:[0-9]{2}',clock)):
        raise HTTPException(422,'상담 날짜와 시간을 확인하세요.')
    try:day=datetime.fromisoformat(follow+'T'+(clock or '00:00'))
    except ValueError:raise HTTPException(422,'올바른 상담 일시를 입력하세요.') from None
    if owner not in lead_follow.accounts(portal):raise HTTPException(409,'활성 담당자를 선택하세요.')
    cfg=lead_routing.config(db)
    shift=cfg['shifts'].get(owner,lead_routing.SHIFT)
    duration=shift.get('duration',30)
    length=timedelta(minutes=duration)
    midnight=day.replace(hour=0,minute=0)
    today=datetime.fromtimestamp(portal.now(),lead_follow.KST).date()
    if (day.date()-today).days>=shift.get('horizon',21):
        raise HTTPException(409,'담당자의 예약 가능 기간을 벗어났습니다.')
    periods=list(windows(shift,midnight))
    if not periods or (clock and not any(a<=day and day+length<=b for a,b in periods)):
        raise HTTPException(409,'휴무·제외 시간과 겹치거나 근무시간을 벗어납니다.')
    counts,busy=occupied(db,lid,day.date(),day.date())
    if shift['limit'] and counts[owner,follow]>=shift['limit']:
        raise HTTPException(409,'해당 날짜의 상담 한도에 도달했습니다.')
    if clock and overlaps(day,length,timedelta(minutes=shift.get('buffer',0)),busy[owner,follow]):
        raise HTTPException(409,'상담 또는 준비 시간이 겹칩니다. 다른 시간을 선택하세요.')
    return dict(duration=duration,stage=row['stage'],owner=owner,follow=follow,clock=clock,version=row['version'],memo=row['memo'])


def install(portal):
    @portal.app.post('/api/calendar/{lid}')
    def move(lid:int,request:Request,data:dict):
        return portal.save_lead(lid,data,portal.admin(request),calendar=True)
