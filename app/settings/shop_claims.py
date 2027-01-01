"""Public shop listings and one-time proof of access to a listed representative line."""
import hmac
import http.client
import json
import os
import re
import secrets
import unicodedata
from urllib.parse import urlencode

from fastapi import HTTPException

from app.messages import store_sms
from app.tools import kat_test
from phone.outbound.kat import start_callback

SCHEMA = """
CREATE TABLE IF NOT EXISTS member_waiting(token TEXT PRIMARY KEY,phone TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS member_waiting_phone ON member_waiting(phone);
CREATE TABLE IF NOT EXISTS shop_listings(
 uid INTEGER PRIMARY KEY CHECK(uid>0),ref TEXT UNIQUE NOT NULL,shop TEXT NOT NULL,address TEXT NOT NULL,
 number TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS shop_places(ref TEXT PRIMARY KEY,uid INTEGER UNIQUE NOT NULL,verified INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS shop_challenges(
 ticket TEXT PRIMARY KEY,session_hash TEXT NOT NULL,source TEXT NOT NULL,fingerprint TEXT NOT NULL,
 recipient TEXT NOT NULL,applicant TEXT NOT NULL,created INTEGER NOT NULL,tries INTEGER NOT NULL,
 proof TEXT,voice_token TEXT,call_id TEXT);
CREATE INDEX IF NOT EXISTS shop_challenge_created ON shop_challenges(created);
CREATE INDEX IF NOT EXISTS shop_challenge_voice ON shop_challenges(voice_token);
"""
TTL, WAIT, DAY = 180, 60, 86400
ACTIONS = ('publish', 'withdraw', 'search', 'challenge', 'confirm')


def normalize(value):
    return ''.join(unicodedata.normalize('NFKC', value).casefold().split())


def channel(number):
    if re.fullmatch(r'010[0-9]{8}', number):
        return 'sms'
    if re.fullmatch(r'(?:02|03[1-3]|04[1-4]|05[1-5]|06[1-4])[0-9]{7,8}|070[0-9]{8}|1[568][0-9]{6}', number):
        return 'voice'
    return ''


def publish(p, db, request, data, withdraw):
    # Only an existing ID account can make its own workspace claimable. Personal
    # member numbers, leads, booking contacts and trial businesses are never listings.
    uid, profile = p.current(db, request)
    login, salt, pw = db.execute('SELECT login,salt,pw FROM businesses WHERE id=?', (uid,)).fetchone()
    if (':' in login or db.execute('SELECT 1 FROM member_shops WHERE uid=?', (uid,)).fetchone()
            or not hmac.compare_digest(p.password(p.field(data, 'password', 128), salt), pw)):
        raise HTTPException(403, '기존 매장 아이디의 비밀번호를 확인해 주세요.')
    db.execute('DELETE FROM shop_listings WHERE uid=?', (uid,))
    if not withdraw:
        address = p.field(data, 'address', 160)
        number = re.sub(r'[- ()]', '', p.field(data, 'number', 20))
        if not channel(number) or data.get('consent') is not True:
            raise HTTPException(422, '매장 대표번호와 공개·연결 동의를 확인해 주세요.')
        db.execute('INSERT INTO shop_listings VALUES(?,?,?,?,?,?)',
                   (uid, 'p-' + secrets.token_hex(16), profile['shop'], address, number, p.now()))
    return dict(listed=not withdraw)


def kakao(query):
    key = os.getenv('CALLHARU_KAKAO_LOCAL_KEY', '').strip()
    if not key:
        return []
    conn = http.client.HTTPSConnection('dapi.kakao.com', timeout=5)
    try:
        conn.request('GET', '/v2/local/search/keyword.json?' + urlencode({'query': query, 'size': 15}),
                     headers={'Authorization': 'KakaoAK ' + key})
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError
        items = json.loads(res.read(512000))['documents']
        if not isinstance(items, list):
            raise ValueError
        return items
    except (ValueError, TypeError, KeyError, OSError, http.client.HTTPException):
        raise HTTPException(503, '카카오 장소 검색에 연결할 수 없습니다. 잠시 후 다시 검색해 주세요.') from None
    finally:
        conn.close()


def external(query):
    places = {}
    for item in kakao(query):
        if not isinstance(item, dict) or not re.fullmatch('[0-9]{1,24}', str(item.get('id', ''))):
            continue
        ref = 'k-' + str(item['id'])
        name = str(item.get('place_name') or '').strip()
        address = str(item.get('road_address_name') or item.get('address_name') or '').strip()
        number = re.sub(r'[- ()]', '', str(item.get('phone') or ''))
        if 0 < len(name) <= 50 and 0 < len(address) <= 160:
            places[ref] = dict(ref=ref, shop=name, address=address, number=number, uid=None)
    return places


def present(place, taken):
    number = place['number']
    via = channel(number) if not taken else ''
    return dict(ref=place['ref'] if place['uid'] else versioned(place),
                shop=place['shop'], address=place['address'], taken=taken,
                channel=via, masked='•••• ' + number[-4:] if via else '',
                source='콜하루' if place['uid'] else '카카오맵')


def versioned(place):
    # Bind the selection to what was displayed, keeping the full number server-side.
    key = os.getenv('CALLHARU_KAKAO_LOCAL_KEY', '').encode()
    stamp = hmac.digest(key, b'place-version:' + json.dumps(place, sort_keys=True).encode(), 'sha256')
    return place['ref'] + '.' + stamp.hex()[:20]


def search(p, query):
    needle = normalize(query)
    warning = ''
    try:
        places = external(query)
    except HTTPException as exc:
        warning, places = exc.detail, {}
    with p.database() as db:
        results = []
        rows = db.execute("""SELECT l.*, m.uid AS assigned FROM shop_listings l
                             JOIN businesses b ON b.id=l.uid LEFT JOIN member_shops m ON m.uid=l.uid
                             WHERE REPLACE(l.shop,' ','') LIKE ? OR REPLACE(l.address,' ','') LIKE ?
                             ORDER BY l.uid DESC LIMIT 30""", ('%' + needle + '%',) * 2)
        for row in rows:
            if any(needle in normalize(row[k]) for k in ('shop', 'address')):
                results.append(present(row, bool(row['assigned'])))
        for ref, place in places.items():
            taken = db.execute('SELECT 1 FROM shop_places WHERE ref=?', (ref,)).fetchone()
            results.append(present(place, bool(taken)))
    return dict(results=results, warning=warning, maps=bool(os.getenv('CALLHARU_KAKAO_LOCAL_KEY')))


def target(db, selection, places):
    ref = selection.split('.')[0] if selection.startswith('k-') else selection
    if db.execute('SELECT 1 FROM shop_places WHERE ref=?', (ref,)).fetchone():
        raise HTTPException(409, '이미 연결된 매장입니다. 기존 관리자에게 문의해 주세요.')
    if ref.startswith('k-'):
        place = places.get(ref)
        if not place or selection != versioned(place):
            raise HTTPException(409, '검색한 매장 정보가 변경되었습니다. 다시 검색해 주세요.')
    else:
        place = db.execute("""SELECT l.*,b.profile FROM shop_listings l JOIN businesses b ON l.uid=b.id
                              WHERE l.ref=?""", (ref,)).fetchone()
        if place and (place['ref'] != ref or json.loads(place['profile'])['shop'] != place['shop']):
            place = None
        if place and db.execute('SELECT 1 FROM member_shops WHERE uid=?', (place['uid'],)).fetchone():
            raise HTTPException(409, '이미 연결된 매장입니다.')
    if not place or not channel(place['number']):
        raise HTTPException(422, '현재 인증할 수 없는 매장입니다. 다시 검색해 주세요.')
    return place


def fingerprint(p, place):
    return p.digest(json.dumps([place[k] for k in ('ref', 'shop', 'address', 'number')]))


def seal(p, ticket, code):
    return p.digest('shop-proof:' + ticket + ':' + code)


def reserve(p, db, session, phone, place):
    now, ticket = p.now(), secrets.token_urlsafe(32)
    recipient, applicant = p.digest(place['number']), p.digest(phone)
    db.execute('DELETE FROM shop_challenges WHERE created<=?', (now - DAY,))
    counts = db.execute("""SELECT COUNT(*),SUM(recipient=?),SUM(applicant=?),
                                  MAX(CASE WHEN recipient=? OR applicant=? THEN created ELSE 0 END)
                           FROM shop_challenges""", (recipient, applicant, recipient, applicant)).fetchone()
    limit = os.getenv('CALLHARU_CLAIM_DAILY_LIMIT', '30')
    if not limit.isdigit() or counts[0] >= int(limit) or (counts[1] or 0) >= 5 or (counts[2] or 0) >= 10:
        raise HTTPException(429, '오늘의 대표번호 인증 한도에 도달했습니다.')
    if counts[3] and now - counts[3] < WAIT:
        raise HTTPException(429, f'{WAIT - now + counts[3]}초 뒤에 다시 요청해 주세요.')
    db.execute("""UPDATE shop_challenges SET proof=NULL,voice_token=NULL
                  WHERE applicant=? AND source=?""", (applicant, place['ref']))
    db.execute("""INSERT INTO shop_challenges(ticket,session_hash,source,fingerprint,recipient,applicant,created,tries,proof)
                  VALUES(?,?,?,?,?,?,?,0,'pending')""", (p.digest(ticket), session, place['ref'], fingerprint(p, place),
                                               recipient, applicant, now))
    return ticket


def deliver(p, number, ticket, texter):
    via = channel(number)
    allow = store_sms.env('SMS_ALLOW' if via == 'sms' else 'CALL_ALLOW')
    if (via == 'voice' or allow) and allow != '*' and number not in [store_sms.digits(s) for s in allow.split(',')]:
        raise HTTPException(503, '현재 발송이 허용된 대표번호가 아닙니다. 운영자에게 문의해 주세요.')
    digest = p.digest(ticket)
    proof = voice_token = call_id = None
    try:
        if via == 'sms':
            send = texter()
            if not send:
                raise HTTPException(503, '대표번호 문자 인증이 설정되지 않았습니다.')
            code = f'{secrets.randbelow(1000000):06d}'
            send(number, f'[콜하루] 매장 관리 권한 연결 인증번호 {code} (3분). 타인에게 알려주지 마세요.')
            proof = seal(p, digest, code)
        else:
            sender, url = store_sms.digits(store_sms.env('KAT_SENDER')), store_sms.env('KAT_STREAM_URL')
            if not (store_sms.env('KAT_API_KEY') and re.fullmatch('[0-9]{8,12}', sender) and url.startswith('wss://')):
                raise HTTPException(503, '대표번호 음성 인증이 설정되지 않았습니다.')
            token = 'claim.' + secrets.token_urlsafe(32)
            voice_token = p.digest(token)
            call_id = start_callback(kat_test, sender, number, url, 45, token)
            if not call_id:
                raise HTTPException(502, '인증 전화를 연결하지 못했습니다.')
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, '인증번호 발송을 확인하지 못했습니다. 잠시 후 다시 요청해 주세요.') from None
    with p.database(True) as db:
        db.execute("""UPDATE shop_challenges SET proof=?,voice_token=?,call_id=?
                      WHERE ticket=? AND proof='pending'""", (proof, voice_token, call_id, digest))
    return dict(ticket=ticket, channel=via, wait=WAIT, valid=TTL)


def voice_code(p, token, call_id):
    """The signed KAT stream takes its proof once. No digits in call metadata or recordings."""
    if not call_id or not token.startswith('claim.'):
        return None
    with p.database(True) as db:
        row = db.execute("""SELECT ticket,call_id FROM shop_challenges
                            WHERE voice_token=? AND created>?""", (p.digest(token), p.now() - TTL)).fetchone()
        if not row or row[1] != call_id:
            return None
        code = f'{secrets.randbelow(1000000):06d}'
        db.execute('UPDATE shop_challenges SET voice_token=NULL,proof=? WHERE ticket=?',
                   (seal(p, row[0], code), row[0]))
        return code


def confirm(p, db, data, session, phone, place, register_shop):
    ticket = p.digest(p.field(data, 'ticket', 64))
    code = p.field(data, 'code', 6)
    row = db.execute('SELECT * FROM shop_challenges WHERE ticket=?', (ticket,)).fetchone()
    if (not row or row['session_hash'] != session or row['applicant'] != p.digest(phone)
            or row['fingerprint'] != fingerprint(p, place) or row['created'] <= p.now() - TTL
            or not row['proof'] or row['proof'] == 'pending'):
        raise HTTPException(422, '인증 요청이 만료되었거나 매장 정보가 변경되었습니다. 다시 요청해 주세요.')
    if row['tries'] >= 5:
        raise HTTPException(429, '인증번호를 5회 잘못 입력했습니다. 다시 요청해 주세요.')
    if not re.fullmatch('[0-9]{6}', code) or not hmac.compare_digest(row['proof'], seal(p, ticket, code)):
        db.execute('UPDATE shop_challenges SET tries=tries+1 WHERE ticket=?', (ticket,))
        return HTTPException(422, '인증번호가 맞지 않습니다. 다시 확인해 주세요.')
    uid = place['uid']
    if uid:
        # Retain the existing business and its data. No earlier session may inherit
        # access to the new owner's other shops, even on an already open tab.
        db.execute('DELETE FROM sessions WHERE uid=?', (uid,))
        db.execute('INSERT INTO member_shops VALUES(?,?)', (uid, phone))
    else:
        uid = register_shop(db, phone, dict(shop=place['shop'], address=place['address'],
                                            sector=p.sector(data), business=''))
    db.execute('INSERT INTO shop_places VALUES(?,?,?)', (place['ref'], uid, p.now()))
    db.execute('UPDATE shop_challenges SET proof=NULL,voice_token=NULL WHERE source=?', (place['ref'],))
    return uid


def handle(p, action, data, request, response, account, register_shop, enter, texter):
    if action in ('publish', 'withdraw'):
        with p.database(True) as db:
            return publish(p, db, request, data, action == 'withdraw')
    with p.database() as db:
        phone = account(db, request)
    query = p.field(data, 'query', 160)
    if len(normalize(query)) < 2:
        raise HTTPException(422, '매장명 또는 주소를 두 글자 이상 입력해 주세요.')
    if action == 'search':
        return search(p, query)
    if any(key in data for key in ('number', 'phone', 'uid', 'recipient')):
        raise HTTPException(422, '등록된 대표번호로만 인증할 수 있습니다.')
    session = p.digest(request.cookies.get(p.COOKIE, ''))
    ref = p.field(data, 'ref', 48)
    places = external(query) if ref.startswith('k-') else {}
    with p.database(True) as db:
        if phone != account(db, request):
            raise HTTPException(401, '로그인 상태가 변경되었습니다.')
        place = target(db, ref, places)
        if action == 'challenge':
            ticket = reserve(p, db, session, phone, place)
        else:
            uid = confirm(p, db, data, session, phone, place, register_shop)
            if not isinstance(uid, HTTPException):
                return enter(db, request, response, uid)
    if action == 'confirm':
        raise uid  # Commit the failed attempt before returning the error.
    return deliver(p, place['number'], ticket, texter)
