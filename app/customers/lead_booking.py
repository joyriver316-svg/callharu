"""Applicant self-service. Only the private process reads the account database."""
from app.customers import lead_calendar as calendar
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3
from shared.db import sqlstore
from fastapi import HTTPException
from app.customers import lead_follow
from app.customers import lead_routing as routing

SCHEMA = "CREATE TABLE IF NOT EXISTS booking_staff(login TEXT PRIMARY KEY,uid INTEGER,seen INTEGER);"



def staff(portal):
    try:
        with closing(sqlstore.reader(portal.ADMIN)) as users:
            return dict(users.execute('SELECT login,id FROM accounts WHERE enabled=1'))
    except sqlite3.Error:
        return {}


def publish(portal,db):
    pool = routing.config(db)['pool']
    db.execute('DELETE FROM booking_staff')
    if pool:
        now = portal.now()
        db.executemany('INSERT INTO booking_staff VALUES(?,?,?)',
                       [(n,i,now) for n,i in staff(portal).items() if n in pool])


def plan(db,row,now,users):
    cfg = routing.config(db)
    if not cfg['active'] or row['stage'] in lead_follow.CLOSED:
        return {}
    names = routing.ranked(cfg,users,routing.workload(db),row['sector'])
    if not names:
        return {}
    shifts={n:cfg['shifts'].get(n,routing.SHIFT) for n in names}
    start=datetime.fromtimestamp(now,lead_follow.KST).replace(tzinfo=None)
    midnight=start.replace(hour=0,minute=0,second=0,microsecond=0)
    days=max(s.get('horizon',21) for s in shifts.values())
    expiry=datetime.fromtimestamp(row['created']+90*86400,lead_follow.KST).replace(tzinfo=None)
    counts,busy=calendar.occupied(db,row['id'],start.date(),start.date()+timedelta(days=days))
    slots={}
    for i in range(days):
        day=midnight+timedelta(days=i)
        if day>=expiry:break
        date=day.date().isoformat()
        choices={}
        tomorrow=day+timedelta(days=1)
        for name in sorted(names,key=lambda n:(n!=row['owner'],counts[n,date])):
            shift=shifts[name]
            if i>=shift.get('horizon',21) or (shift['limit'] and counts[name,date]>=shift['limit']):
                continue
            minutes=shift.get('duration',30)
            length=timedelta(minutes=minutes)
            gap=timedelta(minutes=shift.get('buffer',0))
            intervals=busy[name,date]
            for begin,end in calendar.windows(shift,day):
                at=begin
                while at<tomorrow and at+length<=min(end,expiry):
                    if at>=day and at>start and not calendar.overlaps(at,length,gap,intervals):
                        clock=at.strftime('%H:%M')
                        if (date,clock)!=(row['follow'],row['clock']):
                            choices.setdefault(clock,(name,minutes))
                    at+=length+gap
        slots[date]=dict(sorted(choices.items()))
    return slots


def handle(portal,db,row,data,now,private,durations=None):
    users = staff(portal) if private else dict(db.execute(
        'SELECT login,uid FROM booking_staff WHERE seen BETWEEN ? AND ?',(now-90,now)))
    slots = plan(db,row,now,users)
    action = data.get('action')
    ap = portal.lead_appointments
    if action is not None:
        if action not in ('book','cancel') or data.get('request'):
            raise HTTPException(422,'예약 방법을 확인하세요.')
        if (type(data.get('version')) is not int or data['version']!=row['version']
                or row['stage'] in lead_follow.CLOSED):
            raise HTTPException(409,'상담 정보가 바뀌었습니다. 새로고침 후 다시 확인하세요.')
        lid = row['id']
        if action=='cancel':
            if not row['follow'] or ap.when(row['follow'],row['clock'] or '23:59')<=now:
                raise HTTPException(409,'취소 가능한 예약이 없습니다.')
            date,owner,stage,actor = '',row['owner'],'보류','신청자 예약 취소'
        else:
            date = portal.field(data,'day',10)
            clock = portal.field(data,'clock',5)
            choice = slots.get(date,{}).get(clock)
            if not choice or data.get('duration',choice[1])!=choice[1]:
                raise HTTPException(409,'예약할 수 없는 시간입니다. 새로고침 후 다른 시간을 선택하세요.')
            owner,minutes=choice
            stage = '상담 예정'
            actor = '신청자 예약 변경' if row['follow'] else '신청자 예약'
            db.execute('REPLACE INTO lead_assignment VALUES(?,?)',(lid,users[owner]))
        db.execute('UPDATE leads SET follow=?,owner=?,stage=?,version=version+1 WHERE id=?',
                   (date,owner,stage,lid))
        if date:
            calendar.save_slot(db,lid,clock,minutes)
        db.execute('INSERT INTO changes VALUES(?,?,?,?,?)',(lid,actor,now,stage,owner))
        routing.changed(db,row,owner,stage,date,True,now)
        ap.sync(db,row,now)
        row = ap.current(db,lid)
        slots = plan(db,row,now,users)
    if durations is not None:
        durations.update({d:{t:v[1] for t,v in times.items()} for d,times in slots.items()})
    return row,{d:list(times) for d,times in slots.items()}
