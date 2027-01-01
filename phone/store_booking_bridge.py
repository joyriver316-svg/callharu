"""In-process phone adapter. Only trusted server routes can supply a project."""
import datetime as dt
import re
import secrets
import threading
import time

from fastapi import HTTPException, Request

from core.stores import store_templates, store_commands, store_intake
from core.bookings import store_booking, store_schedule


def local_owner(project, revision):
    from admin.policies import policy_center as center
    from shared.db import sqlstore
    with center.connection() as db:
        if not sqlstore.has(db,'shop_lines'):
            return None
        row = db.execute("""SELECT l.uid FROM shop_lines l
            JOIN service_codes s ON s.project=l.project AND s.code=l.code
            JOIN projects t ON t.id=l.project
            JOIN phone_snapshots a ON a.project=l.project AND a.revision=?
            WHERE l.active=1 AND l.project=? AND t.active=1
            AND NOT EXISTS (SELECT 1 FROM trash WHERE project=l.project)""", (revision, project)).fetchone()
        if row and center.project(db, project)['revision']==revision:
            return row[0]


PROMPTS = {
    'handoff': '예약 내용을 직원에게 확인해 주세요.',
    'cancel': '이번 예약 요청을 중단했습니다.',
    'paused': '현재 신규 예약 접수를 잠시 중단했습니다. 기존 예약은 직원에게 문의해 주세요.',
    'review': '접수하려면 1번, 중단하려면 2번, 직원 연결은 0번을 눌러 주세요.',
    'confirmed': '예약이 확정되었습니다.',
    'manual': '희망 시간을 접수했습니다. 매장에서 네이버 일정을 확인합니다.',
    'pending': '예약 요청을 접수했습니다. 매장 승인 후 예약이 확정됩니다.',
    'retry_phone': '연락처를 말하지 말고 키패드로 지역번호부터 입력한 뒤 우물 정자를 눌러 주세요.',
    'period': '오전인가요, 오후인가요?',
    'date': '방문하실 날짜를 말씀해 주세요. 예를 들어 내일이라고 하시면 됩니다.',
    'time': '오전 또는 오후와 함께 시간을 말씀해 주세요.',
    'hospital': '초진인가요, 재진인가요?',
    'nails': '기존 젤 제거가 필요하세요?',
    'hair': '모발 길이는 기본인가요, 긴 머리인가요?',
    'unavailable': '해당 시간은 어렵습니다. 다른 날짜와 시간을 말씀해 주세요.',
    'phone': '예약 관리용 연락처를 키패드로 입력하고 우물 정자를 눌러 주세요. 직원 연결은 별표입니다. 연락처는 말하지 마세요.',
    'end': '통화를 종료했습니다.',
}


def output(step, answer, **extra):
    return dict(step=step, answer=answer, **extra)


def handoff():
    return output('handoff', PROMPTS['handoff'])


class BookingCall:
    """One conversation per accepted connection. DTMF is never sent to ASR or written to transcripts."""
    def __init__(self, portal, project, key, revision=None, *, test_owner=None):
        self.portal, self.project, self.key = portal, project, key
        self.revision, self.test_owner = revision, test_owner
        self.binding = self.previous = self.last = None
        self.step = ''
        self.fields = {}
        self.misses = 0
        self.deadline = time.monotonic()+600

    def owner(self, db):
        if self.test_owner is not None:
            return self.test_owner if getattr(self.portal, 'LOCAL_BOOKING_TEST', False) else None
        if getattr(self.portal, 'LOCAL_BOOKING_TEST', False):
            return local_owner(self.project, self.revision)
        row = db.execute("""SELECT uid FROM store_booking_channels WHERE project_id=?
                         AND enabled=1 AND verified_at>0""", (str(self.project),)).fetchone()
        return row[0] if row else None

    def turn(self, number, text='', *, keys=''):
        if self.last and self.last[0]==number:
            return self.last[1]
        if self.step in ('done','cancel','handoff'):
            return self.last[1]
        if not self.step and (not store_intake.intent(text) or re.search('연결|불만|통증|화상|응급|따갑', text)):
            return None
        p = self.portal
        if getattr(p,'STORE_BOOKING_DISABLED',False):
            return None
        if time.monotonic()>=self.deadline or (self.step and re.search('직원 연결|상담원|직접 연결|응급|화상|통증', text)):
            reply = handoff()
        elif keys=='0':
            reply = handoff()
        elif self.step and (keys=='2' or re.search('취소|그만|하지 마|안 할', text)):
            reply = output('cancel',PROMPTS['cancel'])
        else:
            with p.database(self.step=='review' and keys=='1') as db:
                uid = self.owner(db)
                cfg = store_booking.config(db,uid) if uid else None
                if not cfg or cfg['mode']=='off':
                    if not self.step:
                        return None
                    reply = handoff()
                elif cfg.get('intakePaused'):
                    reply = output('handoff', PROMPTS['paused'])
                elif self.binding and self.binding!=(uid,cfg['revision']):
                    reply = handoff()
                else:
                    self.binding = (uid,cfg['revision'])
                    reply = self.advance(db,uid,cfg,text,keys,p.now())
        self.misses = self.misses+1 if self.step==reply['step'] and self.previous==self.fields else 0
        if self.misses>=2:
            reply = handoff()
        self.previous = self.fields.copy()
        self.step = reply['step']
        if self.step in ('done','cancel','handoff'):
            self.fields.clear()
            self.previous = None
        self.last = (number,reply)
        return reply

    def advance(self,db,uid,cfg,text,keys,now):
        fields = self.fields
        manual = cfg['mode']=='naver_manual'
        if self.step=='review':
            if keys!='1':
                return output('review',PROMPTS['review'])
            key = self.portal.digest(f'{self.project}:{self.key}')
            command = dict(action='create', commandKey='phone.'+key, startAt=fields['startAt'],
                           serviceId=fields.get('serviceId'), staffId=fields.get('staffId'),
                           customerName='전화예약', phone=fields['phone'],
                           partySize=fields.get('partySize'),option=fields.get('option'))
            result = store_commands.apply(db,uid,'phone',command,now)
            answer = (PROMPTS['confirmed'] if result['status']=='confirmed' else
                      PROMPTS['manual'] if manual else
                      PROMPTS['pending'])
            return output('done',answer,status=result['status'],startAt=fields['startAt'])
        if self.step=='phone':
            if not re.fullmatch(r'0[0-9]{8,10}#',keys):
                return output('phone',PROMPTS['retry_phone'])
            fields['phone'] = keys[:-1]
            self.deadline = min(self.deadline,time.monotonic()+120)
            when = dt.datetime.fromtimestamp(fields['startAt'],store_schedule.SEOUL).strftime('%m월 %d일 %H시 %M분')
            suffix = ' '.join(fields['phone'][-4:])
            action = '바로 확정' if cfg['mode']=='auto' else '네이버 확인 요청' if manual else '승인 요청'
            return output('review',f"{when}, {fields['description']}, 연락처 끝자리 {suffix}. "
                          f"{action}하시려면 안내가 끝난 후 1번, 중단은 2번, 직원 연결은 0번을 눌러 주세요.")
        if not text or re.search('아니라|말고|또는|아니면|혹은|취소|변경',text):
            return handoff()
        if self.step=='period' and text.strip(' .요이') in ('오전','오후'):
            text = text.strip(' .요이')+' '+fields['ambiguous']
        hints = store_intake.hints(text,cfg,now)['booking']
        kind = hints['template']
        dining = kind=='음식점'
        for name in ('partySize','option','serviceId','staffId','date','time'):
            if hints.get(name):
                fields[name] = hints[name]
        clocks = list(store_intake.CLOCK.finditer(text))
        if len(clocks)>1 or len(re.findall('오늘|내일|모레',text))>1:
            return handoff()
        if clocks and not hints['time']:
            fields.pop('time',None)
            fields['ambiguous'] = clocks[0][0].strip()
            return output('period',PROMPTS['period'])
        if not fields.get('date'):
            return output('date',PROMPTS['date'])
        if not fields.get('time'):
            return output('time',PROMPTS['time'])
        service_title,resource,label,choices = store_templates.TEMPLATES[kind]
        if dining:
            if not hints['minParty']<=fields.get('partySize',0)<=hints['maxParty']:
                return output('party',f"몇 명이 방문하시나요? {hints['minParty']}명부터 {hints['maxParty']}명까지 가능합니다.")
            fields.setdefault('option','일반')
        if choices and not fields.get('option'):
            return output('option',{'병원':PROMPTS['hospital'], '네일아트':PROMPTS['nails'],
                          '미용실':PROMPTS['hair']}[kind])
        services = hints['services']
        if services and not fields.get('serviceId'):
            return output('service',service_title+' 항목을 선택해 주세요. '+', '.join(s['name'] for s in services[:5]))
        people = [s for s in hints['staff'] if manual or fields.get('serviceId') in s['serviceIds']]
        if dining:
            fields.pop('staffId',None)
        elif len(people)==1:
            fields['staffId']=people[0]['id']
        if not dining and people and not fields.get('staffId'):
            return output('staff',resource+' 이름을 말씀해 주세요. '+', '.join(s['name'] for s in people[:5]))
        start = int(dt.datetime.fromisoformat(fields['date']+'T'+fields['time']+'+09:00').timestamp())
        if not manual and not dining and not any(s['id']==fields.get('staffId') for s in people):
            return handoff()
        try:
            store_commands.schedule(db,uid,cfg,fields.get('serviceId'),fields.get('staffId'),start,now,party=fields.get('partySize'),option=fields.get('option'))
        except HTTPException:
            fields.pop('time',None)
            return output('time',PROMPTS['unavailable'])
        fields['startAt']=start
        selected = [s['name'] for s in services if s['id']==fields.get('serviceId')]
        selected.extend(s['name'] for s in people if s['id']==fields.get('staffId'))
        if fields.get('option'):
            selected.append(store_templates.summary(fields))
        fields['description']=', '.join(selected) or '희망 시간'
        return output('phone',PROMPTS['phone'])


def install_test(portal):
    """Owner-only, short-lived test calls. No caller-supplied tenant or live project IDs."""
    calls = {}
    lock = threading.Lock()

    @portal.app.post('/api/store-booking/phone-test')
    def test(request:Request, data:dict):
        session = portal.booking_session(request)
        if not getattr(portal,'LOCAL_BOOKING_TEST',False) or request.headers.get('x-booking-session')!=session:
            raise HTTPException(403,'개발 전화 테스트 전용입니다.')
        with portal.database() as db:
            uid,_ = portal.current(db,request)
        number = data.get('turn')
        if type(number)!=int or not 1<=number<=24:
            raise HTTPException(422,'통화 순서를 확인하세요.')
        text = portal.field(data,'text',160,optional=True)
        keys = portal.field(data,'keys',16,optional=True)
        with lock:
            for ident,old in list(calls.items()):
                if old.deadline<=time.monotonic():
                    del calls[ident]
            if number==1 and not data.get('call'):
                if len(calls)>=128:
                    raise HTTPException(429,'잠시 후 다시 시도하세요.')
                token=secrets.token_urlsafe(24)
                call=BookingCall(portal,None,token,test_owner=uid)
                calls[session,token]=call
            else:
                token=portal.field(data,'call',64)
                call=calls.get((session,token))
                if call and call.test_owner==uid and data.get('hangup') is True:
                    calls.pop((session,token))
                    return output('cancel',PROMPTS['end'])
                if not call or not call.last or call.test_owner!=uid or number not in (call.last[0],call.last[0]+1):
                    raise HTTPException(409,'통화가 종료되었습니다. 다시 시작해 주세요.')
            try:
                result=call.turn(number,text,keys=keys)
            except HTTPException:
                result=handoff()
            if not result or result['step'] in ('cancel','handoff'):
                calls.pop((session,token),None)
            if not result:
                raise HTTPException(422,'예약 방식을 켜고 예약 요청을 말씀해 주세요.')
            return dict(result,call=token)
