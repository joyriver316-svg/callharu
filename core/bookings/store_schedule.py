"""Store schedules use Seoul wall time. Persisted intervals are half-open epoch seconds."""
import datetime as dt
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SEOUL = dt.timezone(dt.timedelta(hours=9))
Identifier = Annotated[str, Field(pattern=r'^[a-z0-9_-]{1,64}$')]
Clock = Annotated[str, Field(pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')]
Hours = dict[Annotated[str, Field(pattern='^[0-6]$')], list[Annotated[list[Clock], Field(min_length=2, max_length=2)]]]


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Resource(Strict):
    id: Identifier
    name: str = Field(min_length=1, max_length=100, pattern=r'\S')


class Service(Resource):
    price: int = Field(ge=0, le=10**9)
    durationMin: int = Field(ge=1, le=1440)
    cleanupMin: int = Field(default=0, ge=0, le=1440)


def check_hours(hours):
    for intervals in hours.values():
        previous = None
        for start, end in intervals:
            if start >= end or (previous and start < previous):
                raise ValueError('시간 범위와 순서를 확인하세요.')
            previous = end
    return hours


class Staff(Resource):
    seats: int = Field(default=1, ge=1, le=200)
    units: int = Field(default=1, ge=1, le=100)
    hours: Hours
    serviceIds: list[Identifier]
    validate_hours = field_validator('hours')(check_hours)


class Policy(Strict):
    template: Literal['일반','음식점','병원','미용실','네일아트'] = '일반'
    minParty: int = Field(default=1, ge=1, le=200)
    maxParty: int = Field(default=6, ge=1, le=200)
    extraMin: int = Field(default=0, ge=0, le=360)
    leadMin: int = Field(default=0, ge=0, le=10080)
    hours: Hours = {}
    closedDates: list[str] = []
    staff: list[Staff] = Field(default_factory=list, max_length=50)
    services: list[Service] = Field(default_factory=list, max_length=200)
    validate_hours = field_validator('hours')(check_hours)

    @model_validator(mode='after')
    def check_policy(self):
        if self.template=='음식점':
            if self.minParty>self.maxParty or (self.staff and max(s.seats for s in self.staff)<self.maxParty):
                raise ValueError('예약 인원과 가장 큰 테이블을 확인하세요.')
        elif self.template!='병원' and any(s.units!=1 for s in self.staff):
            raise ValueError('한 담당자는 동시에 한 건만 받을 수 있습니다.')
        for day in self.closedDates:
            parsed = dt.date.fromisoformat(day)
            if parsed.isoformat() != day or not 1971 <= parsed.year <= 2999:
                raise ValueError('날짜 형식을 확인하세요.')
        for resources in (self.staff, self.services):
            if len({item.id for item in resources}) != len(resources):
                raise ValueError('중복된 ID입니다.')
        ids = {service.id for service in self.services}
        if any(set(person.serviceIds) - ids for person in self.staff):
            raise ValueError('서비스 ID를 확인하세요.')
        return self


class ConfigCommand(Strict):
    commandKey: str = Field(pattern=r'^[a-zA-Z0-9_.:-]{1,128}$')
    expectedVersion: int = Field(ge=0)
    mode: Literal['owner', 'auto', 'off', 'naver_manual']
    slotMin: int = Field(default=15, ge=5, le=1440)
    timezone: Literal['Asia/Seoul'] = 'Asia/Seoul'
    naverUrl: str = Field(default='', max_length=2048)
    policy: Policy

    @model_validator(mode='after')
    def check_config(self):
        if self.naverUrl:
            url = urlsplit(self.naverUrl)
            if (url.scheme != 'https' or url.netloc not in ('booking.naver.com', 'm.place.naver.com', 'place.naver.com')
                    or not self.naverUrl.isprintable() or '\\' in self.naverUrl
                    or any(c.isspace() for c in self.naverUrl)):
                raise ValueError('네이버 예약 주소를 확인하세요.')
        if self.mode in ('owner', 'auto') and not (
                self.policy.hours and any(p.hours and p.serviceIds for p in self.policy.staff)):
            raise ValueError('영업시간, 담당자와 서비스를 설정하세요.')
        return self


def continuous_hours(intervals):
    merged = []
    for start, end in intervals:
        if merged and merged[-1][1] == start:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def windows(policy, day, service_id, staff_id):
    if day.isoformat() in policy['closedDates']:
        return
    weekday = str(day.weekday())

    def epoch(clock):
        return int(dt.datetime.combine(day, dt.time.fromisoformat(clock), SEOUL).timestamp())

    store_hours = continuous_hours(policy['hours'].get(weekday, []))
    for person in policy['staff']:
        if (staff_id and person['id'] != staff_id) or service_id not in person['serviceIds']:
            continue
        shifts = continuous_hours(person['hours'].get(weekday, []))
        for opening, closing in store_hours:
            for start, end in shifts:
                if max(opening, start) < min(closing, end):
                    yield person['id'], epoch(max(opening, start)), epoch(min(closing, end))


def conflicts(db, uid, current, command, now):
    current_mode = current['mode']
    switching = current.get('policy',{}).get('template','일반') != command.policy.template or current_mode != command.mode or (
        current_mode == 'naver_manual' and current['naverUrl'] != command.naverUrl)
    policy = command.policy.model_dump()
    blocked = set()
    for old in current['policy'].get('staff',[]):
        new = next((p for p in policy['staff'] if p['id']==old['id']),None)
        if new and (new['units']<old.get('units',1) or new['seats']<old.get('seats',1)):
            blocked.update(r[0] for r in db.execute("""SELECT id FROM store_bookings WHERE uid=? AND staff_id=?
                AND status IN ('requested','confirmed') AND busy_until>?""",(uid,old['id'],now)))
    if switching:
        blocked.update(row['booking_id'] for row in db.execute(
            "SELECT booking_id FROM store_booking_changes WHERE uid=? AND status IN ('pending','requested')", (uid,)))
    for row in db.execute("""SELECT id,status,staff_id,service_id,start_at,busy_until FROM store_bookings
                           WHERE uid=? AND status IN ('requested','confirmed')""", (uid,)):
        if switching:
            blocked.add(row['id'])
        elif row['status'] == 'confirmed' and row['busy_until'] > now:
            if current_mode == 'naver_manual':
                if not any(person['id'] == row['staff_id'] for person in policy['staff']):
                    blocked.add(row['id'])
                continue
            day = dt.datetime.fromtimestamp(row['start_at'], SEOUL).date()
            if not any(start <= row['start_at'] and row['busy_until'] <= end
                       for _, start, end in windows(policy, day, row['service_id'], row['staff_id'])):
                blocked.add(row['id'])
    return sorted(blocked)


def available(db, uid, day, service_id, staff_id, now, *, snapshot=None, exclude=None, party=None, option=None) -> list[dict]:
    from core.bookings.store_booking import config
    cfg = config(db, uid)
    if cfg['mode'] not in ('owner', 'auto'):
        return []
    policy = cfg['policy']
    service = next((s for s in policy['services'] if s['id'] == service_id), None)
    if not service:
        return []
    if snapshot is None:
        from core.stores.store_templates import details
        snapshot = dict(service, **details(policy,party,option,final=False))
    service = snapshot
    resources = {p['id']: p for p in policy['staff']}
    if isinstance(day, str):
        day = dt.date.fromisoformat(day)
    midnight = int(dt.datetime.combine(day, dt.time(), SEOUL).timestamp())
    params = (uid, midnight + 86400, midnight)
    busy = db.execute("""SELECT staff_id,start_at,busy_until,0 AS blocked FROM store_bookings
                         WHERE uid=? AND status='confirmed' AND id<>? AND start_at<? AND busy_until>?
                         UNION ALL SELECT staff_id,start_at,end_at,1 FROM store_blocks
                         WHERE uid=? AND start_at<? AND end_at>?""", (uid, exclude or 0, *params[1:], *params)).fetchall()
    duration = (service['durationMin'] + service.get('extraMin',0)) * 60
    total = duration + service['cleanupMin'] * 60
    slots = []
    for person, opening, closing in windows(policy, day, service_id, staff_id):
        resource = resources[person]
        if (service.get('partySize') or 1)>resource.get('seats',1):
            continue
        relevant = [b for b in busy if not b['staff_id'] or b['staff_id']==person]
        for start in range(opening, closing - total + 1, cfg['slotMin'] * 60):
            if start < now + (0 if exclude else policy.get('leadMin',0)*60):
                continue
            overlap = [b for b in relevant if b['start_at'] < start+total and b['busy_until']>start]
            if any(b['blocked'] for b in overlap):
                continue
            # Half-open intervals. A departing group releases its table before a simultaneous arrival.
            events = [(max(start,b['start_at']),1) for b in overlap]+[(b['busy_until'],-1) for b in overlap]
            used = peak = 0
            for _,delta in sorted(events):
                used += delta
                peak = max(peak,used)
            if peak>=resource.get('units',1):
                continue
            slots.append(dict(staffId=person, startAt=start, endAt=start + duration, busyUntil=start + total))
    return sorted(slots, key=lambda slot: (slot['startAt'], resources[slot['staffId']].get('seats',1), slot['staffId']))
