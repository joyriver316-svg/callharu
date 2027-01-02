"""Development TALK. The browser keeps an opaque, shop-specific summary, never a transcript."""
import base64
import hmac
import json
import os
import re

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from phone.inbound import demo_shops, talk_calls

DAY = 86400
TOPICS = {
    'hours': ('영업시간', '영업시간이 어떻게 돼요?', r'영업|몇 시|언제 열|언제 닫|hours|open|close'),
    'location': ('위치', '매장 위치가 어디예요?', r'위치|주소|어디|address|where'),
    'parking': ('주차', '주차 가능한가요?', r'주차|parking'),
    'price': ('가격', '가격을 알려주세요.', r'가격|요금|얼마|비용|price|cost'),
    'booking': ('예약 방법', '예약 가능한가요?', r'예약|book'),
}


def secret():
    return os.environ['CALLHARU_BOOKING_KEY'].encode()


def cipher():
    return Fernet(base64.urlsafe_b64encode(hmac.digest(secret(), b'talk-memory-v1', 'sha256')))


def marker(phone):
    return hmac.digest(secret(), ('memory:'+phone).encode(), 'sha256').hex()


def seal(record, now):
    return cipher().encrypt_at_time(json.dumps(record).encode(), now).decode()


def read(p, data, shop, code, now):
    try:
        raw = cipher().decrypt_at_time(p.field(data,'memory',1024).encode(), 180*DAY, now)
    except InvalidToken:
        return None
    record = json.loads(raw)
    if record['shop']!=[code,shop['project']] or now-record['last']>=180*DAY:
        return None
    return record


def summary(record, now):
    age = now-record['last']
    return dict(last=record['last'], masked='010-****-**'+record['suffix'],
                topics=[TOPICS[k][0] for k in record['topics']],
                questions=[TOPICS[k][1] for k in record['topics']],
                age=age//DAY, test=record.get('test',False))


def handle(p, data, send_code, check_code):
    op = p.field(data,'op',10,choices=['inspect','send','verify','simulate'])
    code = p.field(data,'code',4)
    shop = talk_calls.directory().get(code)
    if not shop or not shop.get('demo') or not any(
            s[:2]==(code,shop['name']) and s[2]!='병원' for s in demo_shops.STORES):
        raise HTTPException(403,'이 매장은 상담을 기억하지 않습니다.')
    now = p.now()
    record = read(p,data,shop,code,now) if data.get('memory') else None
    if op=='simulate':
        if not record or not record.get('test') or not p.members.testing() or now-record['last']>=30*DAY:
            raise HTTPException(403,'개발용 테스트 번호만 사용할 수 있습니다.')
        if not record['topics']:
            raise HTTPException(422,'영업시간이나 위치 등 매장에 궁금한 내용을 먼저 질문해 주세요.')
        record['verified']=record['last']=now-30*DAY
        return dict(memory=seal(record,now))
    if op=='inspect':
        if not record:
            return dict(expired=True)
        if now-record['last']>=30*DAY:
            return dict(locked=True)
        return summary(record,now)
    phone = talk_calls.mobile(data.get('phone'))
    if not phone:
        raise HTTPException(422,'휴대폰 번호를 확인해 주세요.')
    if op=='send':
        return send_code(phone,memory=True)
    key = 'memory:'+phone
    with talk_calls.transaction(p) as db:
        error = check_code(db,key,p.field(data,'otp',6))
        if not error:
            db.execute('DELETE FROM member_codes WHERE phone=?',(key,))
    if error:
        raise error
    if data.get('memory'):
        if not record or not hmac.compare_digest(record['phone'],marker(phone)):
            raise HTTPException(403,'이전 상담을 확인할 수 없습니다. 새 상담을 시작해 주세요.')
    else:
        topics = data.get('topics',[])
        if not isinstance(topics,list) or len(topics)>2 or any(type(k)!=str or k not in TOPICS for k in topics):
            raise HTTPException(422,'상담 주제를 확인해 주세요.')
        record = dict(shop=[code,shop['project']], phone=marker(phone), suffix=phone[-2:],
                      last=now, topics=topics, test=p.members.testing() and phone.startswith('0100000'))
    # A preview does not count as a visit. Only a completed new turn refreshes inactivity.
    record['verified']=now
    return dict(summary(record,now), memory=seal(record,now))


def turn(p, data, shop, code, question):
    now = p.now()
    record = read(p,data,shop,code,now) if data.get('memory') else None
    if record and now-record['last']>=30*DAY and now-record['verified']>=300:
        record = None
    if record and record['topics'] and re.fullmatch(
            r'(?:그거|그 내용|지난번|이전|아까)?\s*(?:다시|이어서)\s*(?:알려|설명해|말해)?\s*(?:줘|주세요|줘요)?[.!? ]*',question):
        question = TOPICS[record['topics'][-1]][1]
    topic = next((key for key,(_,_,pattern) in TOPICS.items() if re.search(pattern,question,re.I)),None)
    extra = dict(topic=topic)
    if record:
        if topic:
            record['topics'] = [k for k in record['topics'] if k!=topic][-1:]+[topic]
        record['last']=now
        extra['memory']=seal(record,now)
    return question,extra
