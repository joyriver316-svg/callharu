"""Sign-in by mobile number: sign-up with a texted code, password reset, several shops per number.

A shop stays an ordinary row in businesses; member_shops says whose it is. Such a row carries a
login no form accepts (it has a colon), so the older sign-in by ID keeps working beside this one.
Without the text message settings no code is made, so nobody can claim a number unverified.

Kakao, Naver and Google sign a member in too (app/settings/social.py). The member is still the number: an
account of theirs is tied to one by a texted code the first time (member_socials), and a number
nobody joined with opens its first shop there, without a password.
"""
import hmac
import json
import logging
import os
import re
import secrets
import unicodedata

from fastapi import HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.settings import shop_claims, social
from phone.inbound import talk_calls
from app.messages import store_sms
from app.reports import studio_conversion
from app.messages.store_notifications import Rejected, Temporary

log = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS members(phone TEXT PRIMARY KEY,name TEXT,salt BLOB,pw BLOB,agreed INTEGER,
 fails INTEGER DEFAULT 0,locked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS member_shops(uid INTEGER PRIMARY KEY CHECK(uid>0),phone TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS member_shops_phone ON member_shops(phone);
CREATE TABLE IF NOT EXISTS member_codes(phone TEXT PRIMARY KEY,code TEXT,expires INTEGER,tries INTEGER);
CREATE TABLE IF NOT EXISTS member_texts(id TEXT PRIMARY KEY,phone TEXT,at INTEGER);
CREATE TABLE IF NOT EXISTS member_business(uid INTEGER PRIMARY KEY CHECK(uid>0),number TEXT NOT NULL);
""" + social.SCHEMA + shop_claims.SCHEMA + talk_calls.SCHEMA
SOCIAL, STATE, PENDING = 'callharu_social', 600, 900   # the cookie of a sign-in under way, and its seconds
VALID, WAIT, TRIES = 180, 60, 5      # seconds, seconds, wrong answers
LOCK, MONTH, DAY = 900, 30 * 86400, 86400
PER_PHONE, TRIALS = 5, 50            # texts to one number, and trial shops, a day


def settings():
    """Names of their own: the booking and notice messages of this server must not start by them."""
    key, secret, sender = (os.getenv('CALLHARU_CODE_SOLAPI_' + n, '').strip() for n in ('KEY', 'SECRET', 'SENDER'))
    sender = re.sub(r'\D', '', sender)
    return (key, secret, sender) if key and secret and re.fullmatch(r'\d{8,12}', sender) else None


def texter():
    """How a code is texted: by the keys of its own, otherwise by the telephone company
    the codes of the trial call go by (core/calls/callback.py). None when the server has neither."""
    keys = settings()
    if keys:
        return lambda phone, body: store_sms.solapi_send(*keys, phone, body)
    if store_sms.env('KAT_API_KEY') and re.fullmatch(r'\d{8,12}', store_sms.digits(store_sms.env('KAT_SENDER'))):
        return store_sms.kat


def testing():
    """Development only (infra/compose.dev.yaml): numbers starting 010-0000 get their code on the screen.
    Nobody owns those numbers. A real number still needs a real text, so nobody can take one over."""
    return os.getenv('CALLHARU_CODE_TEST') == '1'


def limit():
    value = os.getenv('CALLHARU_CODE_DAILY_LIMIT', '').strip()
    return int(value) if value.isdigit() else 30


def access_role(p, request):
    """Return only the navigation state. Access to every shop remains session-checked."""
    token = request.cookies.get(p.COOKIE)
    if not token:
        return 'guest'
    args = (p.digest(token), p.now())
    with p.database() as db:
        row = db.execute("""SELECT b.login FROM sessions s JOIN businesses b ON s.uid=b.id
                            WHERE s.`key`=? AND s.expires>?""", args).fetchone()
        if row:
            return 'trial' if row[0].startswith('t:') else 'owner'
        if db.execute('SELECT 1 FROM member_waiting WHERE token=? AND expires>?', args).fetchone():
            return 'member'
    return 'guest'


def install(p):
    app = p.app

    def seal(phone, code):
        return p.digest(f'member-code:{phone}:{code}')

    def shops(db, phone):
        rows = db.execute("""SELECT b.id,b.profile,l.address FROM member_shops m JOIN businesses b ON b.id=m.uid
                             LEFT JOIN shop_listings l ON l.uid=b.id
                             WHERE m.phone=? ORDER BY b.id""", (phone,)).fetchall()
        result = []
        for uid, raw, published_address in rows:
            profile = json.loads(raw)
            address = next((r[1] for r in profile.get('rules', []) if r[0] == '위치'), '')
            result.append(dict(id=uid, shop=profile['shop'], sector=profile['sector'],
                               address=address or published_address or ''))
        return result

    def owner(db, uid):
        row = db.execute('SELECT phone FROM member_shops WHERE uid=?', (uid,)).fetchone()
        return row[0] if row else None

    def applicant(db, request):
        row = db.execute('SELECT phone FROM member_waiting WHERE token=? AND expires>?',
                         (p.digest(request.cookies.get(p.COOKIE, '')), p.now())).fetchone()
        return row[0] if row else None

    def member_phone(db, request):
        phone = applicant(db, request) or owner(db, p.current(db, request)[0])
        if not phone:
            raise HTTPException(403, '휴대폰으로 가입한 계정에서 매장을 연결해 주세요.')
        return phone

    def state(db, uid, phone=None):
        phone = phone or owner(db, uid)
        if phone:
            # Their own name and number, so forms on the same site need not ask again.
            name = db.execute('SELECT name FROM members WHERE phone=?', (phone,)).fetchone()
            number = db.execute('SELECT number FROM member_business WHERE uid=?', (uid,)).fetchone()
            return dict(current=uid, shops=shops(db, phone), phone=phone, name=name[0] if name else '',
                        business=number[0] if number else '')
        login, raw = db.execute('SELECT login,profile FROM businesses WHERE id=?', (uid,)).fetchone()
        profile = json.loads(raw)
        info = dict(current=uid, shops=[dict(id=uid, shop=profile['shop'], sector=profile['sector'])])
        if ':' not in login:
            listing = db.execute('SELECT address,number FROM shop_listings WHERE uid=?', (uid,)).fetchone()
            info['listing'] = dict(listing) if listing else {}
        return info

    def enter(db, request, response, uid, seconds=MONTH, phone=None):
        """A new session for this shop. The browser's earlier one ends."""
        previous = p.digest(request.cookies.get(p.COOKIE, ''))
        db.execute('DELETE FROM sessions WHERE `key`=?', (previous,))
        db.execute('DELETE FROM member_waiting WHERE token=? OR expires<=?', (previous, p.now()))
        token = secrets.token_urlsafe(32)
        if uid is None:
            # This session can only look up or connect a shop. No fictional business ID.
            db.execute('INSERT INTO member_waiting VALUES(?,?,?)', (p.digest(token), phone, p.now() + seconds))
        else:
            studio_conversion.mark(db, uid, 'visit', p.now())
            db.execute('INSERT INTO sessions VALUES(?,?,?)', (p.digest(token), uid, p.now() + seconds))
        response.set_cookie(p.COOKIE, token, max_age=seconds, httponly=True, samesite='strict',
                            secure=p.online(request) or request.url.scheme == 'https')
        return state(db, uid, phone)

    def open_shop(db, shop, sector, kind, address=''):
        rules = [['위치', address]] if address else []
        profile = dict(shop=shop, sector=sector, rules=rules, voice='F1', speed=1.0)
        uid = db.execute('INSERT INTO businesses(login,salt,pw,profile) VALUES(?,?,?,?)',
                         (f'{kind}:{secrets.token_hex(12)}', secrets.token_bytes(16), secrets.token_bytes(32),
                          json.dumps(profile))).lastrowid
        studio_conversion.mark(db, uid, 'join', p.now())
        return uid

    def shop_fields(data):
        return dict(shop=p.field(data, 'shop', 50), sector=p.sector(data),
                    address=p.field(data, 'address', 160, optional=True), business=p.business_number(data))

    def register_shop(db, phone, details):
        # Only allocate a fresh workspace. A name or business number never grants access
        # to an existing workspace. The caller holds the write lock until enter() commits.
        def key(name):
            return ''.join(unicodedata.normalize('NFKC', name).casefold().split())
        if any(key(s['shop']) == key(details['shop']) for s in shops(db, phone)):
            raise HTTPException(409, '이 계정에 이미 등록된 매장입니다. 다른 지점이라면 지점명을 함께 입력해 주세요.')
        uid = open_shop(db, details['shop'], details['sector'], 'm', details['address'])
        db.execute('INSERT INTO member_shops VALUES(?,?)', (uid, phone))
        if details['business']:
            db.execute('INSERT INTO member_business VALUES(?,?)', (uid, details['business']))
        return uid

    def send_code(phone, *, talk=False, otp_host=None, booking=False, memory=False, language='ko'):
        # Share the SMS budget, never the verification proof, with account recovery.
        email = booking and '@' in phone
        target = p.digest(phone) if email else phone
        key = ('memory:' if memory else 'booking:' if booking else 'talk:' if talk else '') + target
        if testing() and (phone.endswith('@example.test') if email else phone.startswith('0100000')):
            code = f'{secrets.randbelow(1_000_000):06d}'
            with p.database(True) as db:
                db.execute('DELETE FROM member_codes WHERE phone=? OR expires<=?', (key, p.now()))
                db.execute('INSERT INTO member_codes VALUES(?,?,?,0)', (key, seal(key, code), p.now() + VALID))
            return dict(code=code, valid=VALID, wait=0)
        if email:
            from app.tools import resend_test
            permitted = [a.strip().lower() for a in store_sms.env('MAIL_ALLOW').split(',') if a.strip()]
            if permitted and phone not in permitted:
                raise HTTPException(403, '허용되지 않은 이메일 주소입니다.')
            def text(address,body):
                resend_test.ask('POST','/emails',{'from':store_sms.env('RESEND_FROM') or resend_test.SENDER,
                    'to':[address],'subject':'Callharu · '+title,'text':body})
        else:
            text = texter()
        if not text and testing():
            raise HTTPException(503, '지금은 테스트 번호만 사용할 수 있습니다. 010-0000-0001처럼 010-0000으로 시작하는 번호를 입력해 주세요.')
        if not text:
            raise HTTPException(503, '문자 인증을 준비하고 있습니다. 지금은 가입 없이 둘러보기나 아이디 로그인을 이용해 주세요.')
        ident, code, now = secrets.token_hex(12), f'{secrets.randbelow(1_000_000):06d}', p.now()
        with p.database(True) as db:
            db.execute('DELETE FROM member_texts WHERE at<=?', (now - DAY,))
            db.execute('DELETE FROM member_codes WHERE expires<=?', (now,))
            mine = [r[0] for r in db.execute('SELECT at FROM member_texts WHERE phone=? ORDER BY at', (target,))]
            if mine and now - mine[-1] < WAIT:
                raise HTTPException(429, f'{WAIT - now + mine[-1]}초 뒤에 다시 받을 수 있습니다.')
            if len(mine) >= PER_PHONE:
                raise HTTPException(429, '이 번호로는 오늘 더 보낼 수 없습니다. 내일 다시 시도해 주세요.')
            if db.execute('SELECT COUNT(*) FROM member_texts').fetchone()[0] >= limit():
                raise HTTPException(429, '오늘 보낼 수 있는 문자를 모두 사용했습니다.')
            db.execute('INSERT INTO member_texts VALUES(?,?,?)', (ident, target, now))
            db.execute('DELETE FROM member_codes WHERE phone=?', (key,))
            db.execute('INSERT INTO member_codes VALUES(?,?,?,0)', (key, seal(key, code), now + VALID))
        try:
            prefix = '상담 기억 ' if memory else '예약 조회 ' if booking else 'AI 전화 ' if talk else ''
            body = f'[콜하루] {prefix}인증번호 {code}\n3분 안에 입력해 주세요.'
            if talk and otp_host in ('dev.callharu.kr', 'talk-dev.callharu.kr', 'callharu.kr', 'talk.callharu.kr'):
                body = f'[콜하루] AI 전화 인증번호 (3분)\n\n@{otp_host} #{code}'
            if booking:
                titles = {'ko':'예약 조회 인증번호 (3분)','en':'Booking code (3 min)','ja':'予約確認コード（3分）',
                    'zh-Hans':'预约验证码（3分钟）','zh-Hant':'預約驗證碼（3分鐘）','vi':'Mã đặt lịch (3 phút)',
                    'th':'รหัสการจอง (3 นาที)','ru':'Код брони (3 мин)','id':'Kode reservasi (3 menit)',
                    'mn':'Захиалгын код (3 мин)','ne':'बुकिङ कोड (३ मिनेट)'}
                title = titles.get(language,titles['en']) if isinstance(language,str) else titles['en']
                body = f'[Callharu] {title} {code}'
            text(phone, body)
        except HTTPException:
            with p.database(True) as db:
                db.execute('DELETE FROM member_codes WHERE phone=? AND code=?', (key,seal(key,code)))
            raise HTTPException(502,'인증번호를 보내지 못했습니다.') from None
        except (Rejected, Temporary):
            # Nothing was sent, so it does not count.
            with p.database(True) as db:
                db.execute('DELETE FROM member_texts WHERE id=?', (ident,))
                db.execute('DELETE FROM member_codes WHERE phone=? AND code=?', (key, seal(key, code)))
            raise HTTPException(502, '문자를 보내지 못했습니다. 잠시 뒤 다시 시도해 주세요.') from None
        except Exception as error:
            log.warning('Verification text: result unknown (%s)', type(error).__name__)
            raise HTTPException(502, '문자 발송 결과를 확인하지 못했습니다. 문자가 오면 그 번호를 입력해 주세요.') from None
        return dict(sent=True, valid=VALID, wait=WAIT)

    def check_code(db, phone, code):
        """None when right, otherwise the answer to give. The count must be saved, so nothing is raised."""
        row = db.execute('SELECT code,expires,tries FROM member_codes WHERE phone=?', (phone,)).fetchone()
        if not row or row[1] < p.now():
            return HTTPException(422, '인증번호가 없거나 시간이 지났습니다. 다시 받아 주세요.')
        if row[2] >= TRIES:
            return HTTPException(429, '인증번호를 5회 잘못 입력했습니다. 새 번호를 받아 주세요.')
        if not hmac.compare_digest(row[0], seal(phone, code)):
            db.execute('UPDATE member_codes SET tries=tries+1 WHERE phone=?', (phone,))
            return HTTPException(422, f'인증번호가 맞지 않습니다. ({row[2] + 1}/{TRIES}회)')

    talk_calls.install(p, member_phone, send_code, check_code)

    def sign_in(db, request, response, phone, pw):
        row = db.execute('SELECT salt,pw,fails,locked FROM members WHERE phone=?', (phone,)).fetchone()
        if row and row[3] > p.now():
            return HTTPException(429, f'로그인에 5회 실패해 계정이 잠겼습니다. {(row[3] - p.now()) // 60 + 1}분 뒤에 다시 시도해 주세요.')
        key = p.password(pw, row[0] if row else bytes(16))
        if not row or not hmac.compare_digest(key, row[1]):
            if row:
                fails = row[2] % 5 + 1
                db.execute('UPDATE members SET fails=?,locked=? WHERE phone=?', (fails, p.now() + LOCK if fails == 5 else 0, phone))
                if fails == 5:
                    return HTTPException(429, '로그인에 5회 실패해 계정이 15분간 잠겼습니다.')
            return HTTPException(401, '휴대폰 번호 또는 비밀번호가 맞지 않습니다.')
        db.execute('UPDATE members SET fails=0,locked=0 WHERE phone=?', (phone,))
        mine = shops(db, phone)
        return enter(db, request, response, mine[-1]['id'] if mine else None, phone=phone)

    def verified(db, request, response, action, phone, pw, data):
        problem = check_code(db, phone, data['code'])
        if problem:
            return problem
        mine = shops(db, phone)
        exists = db.execute('SELECT 1 FROM members WHERE phone=?', (phone,)).fetchone()
        if action in ('register', 'enroll') and exists:
            db.execute('DELETE FROM member_codes WHERE phone=?', (phone,))
            return HTTPException(409, '이미 가입된 번호입니다. 로그인 후 내 매장 찾기에서 신규 매장을 등록해 주세요.')
        if action == 'reset' and not exists:
            return HTTPException(404, '등록된 번호가 아닙니다. 회원가입을 해 주세요.')
        salt = secrets.token_bytes(16)
        key = p.password(pw, salt)
        if exists:
            db.execute('UPDATE members SET salt=?,pw=?,fails=0,locked=0 WHERE phone=?', (salt, key, phone))
            if action == 'join':
                db.execute('UPDATE members SET name=? WHERE phone=?', (data['name'], phone))
        else:
            db.execute('INSERT INTO members(phone,name,salt,pw,agreed) VALUES(?,?,?,?,?)', (phone, data['name'], salt, key, p.now()))
        # A new password signs every other browser out.
        db.execute('DELETE FROM member_waiting WHERE phone=?', (phone,))
        db.execute('DELETE FROM sessions WHERE uid IN (SELECT uid FROM member_shops WHERE phone=?)', (phone,))
        db.execute('DELETE FROM member_codes WHERE phone=?', (phone,))
        if action in ('join', 'register'):
            uid = register_shop(db, phone, data)
        else:
            uid = mine[-1]['id'] if mine else None
        return enter(db, request, response, uid, phone=phone)

    # ---- sign-in with Kakao, Naver or Google (app/settings/social.py) ----

    def secure(request):
        return p.online(request) or request.url.scheme == 'https'

    def callback(request, service):
        site = 'https://' + request.headers['host'].lower() if p.online(request) else str(request.base_url).rstrip('/')
        return f'{site}/api/social/{service}/callback'

    def waiting(db, request):
        """(account, name) of the sign-in this browser has not tied to a number yet."""
        row = db.execute('SELECT account,name FROM member_social_waits WHERE token=? AND expires>?',
                         (p.digest(request.cookies.get(SOCIAL, '')), p.now())).fetchone()
        if not row:
            raise HTTPException(422, '간편 로그인 시간이 지났습니다. 로그인 화면에서 다시 시작해 주세요.')
        return row[0], row[1]

    def linked(db, request, response, phone, code, new):
        """Ties the waiting account to this number once its code is right. new: the first shop of a new member."""
        account, _ = waiting(db, request)
        problem = check_code(db, phone, code)
        if problem:
            return problem
        mine = shops(db, phone)
        exists = db.execute('SELECT 1 FROM members WHERE phone=?', (phone,)).fetchone()
        if not exists and not new:
            return dict(need='join')   # the code stays good for the form that asks the shop
        if exists:
            uid = mine[-1]['id'] if mine else None
        else:
            db.execute('INSERT INTO members(phone,name,salt,pw,agreed) VALUES(?,?,?,?,?)',
                       (phone, new['name'], secrets.token_bytes(16), secrets.token_bytes(32), p.now()))
            uid = register_shop(db, phone, new) if 'shop' in new else None
        db.execute('DELETE FROM member_codes WHERE phone=?', (phone,))
        db.execute('DELETE FROM member_socials WHERE account=?', (account,))
        db.execute('INSERT INTO member_socials VALUES(?,?,?)', (account, phone, p.now()))
        db.execute('DELETE FROM member_social_waits WHERE account=?', (account,))
        response.delete_cookie(SOCIAL)
        return enter(db, request, response, uid, phone=phone)

    @app.get('/api/social/{service}/start')
    def social_start(service: str, request: Request):
        if not social.keys(service):
            raise HTTPException(404)
        state = secrets.token_urlsafe(24)
        res = RedirectResponse(social.authorize(service, callback(request, service), state), 303)
        # Lax: the service sends the browser back from its own site, and a Strict cookie would stay behind.
        res.set_cookie(SOCIAL, state, max_age=STATE, httponly=True, samesite='lax', secure=secure(request))
        return res

    @app.get('/api/social/{service}/callback')
    def social_back(service: str, request: Request, code: str = '', state: str = ''):
        failed = RedirectResponse('/login#social-fail', 303)
        failed.delete_cookie(SOCIAL)
        kept = request.cookies.get(SOCIAL, '')
        if (not social.keys(service) or not code or len(code) > 2000 or not kept
                or not hmac.compare_digest(kept.encode(), state.encode())):
            return failed
        try:
            subject, name = social.identify(service, code, callback(request, service), state)
        except (OSError, ValueError, TypeError, AttributeError) as error:
            log.warning('Sign-in with %s failed (%s)', service, type(error).__name__)
            return failed
        account = f'{service}:{subject}'
        with p.database(True) as db:
            row = db.execute('SELECT phone FROM member_socials WHERE account=?', (account,)).fetchone()
            mine = shops(db, row[0]) if row else []
            if row:
                # The page opens the shop: the session cookie is Strict, so only a request of our own page carries it.
                res = RedirectResponse('/login#social', 303)
                res.delete_cookie(SOCIAL)
                enter(db, request, res, mine[-1]['id'] if mine else None, phone=row[0])
                return res
            token = secrets.token_urlsafe(32)
            db.execute('DELETE FROM member_social_waits WHERE expires<=?', (p.now(),))
            db.execute('INSERT INTO member_social_waits VALUES(?,?,?,?)', (p.digest(token), account, name, p.now() + PENDING))
        res = RedirectResponse('/login#link', 303)
        res.set_cookie(SOCIAL, token, max_age=PENDING, httponly=True, samesite='lax', secure=secure(request))
        return res

    @app.get('/connect')
    @app.get('/login')
    def login_page():
        html = (p.WEB / 'settings/login.html').read_text(encoding='utf8')
        offered = social.ready()
        marks = (' data-test="1"' if testing() else '') + (f' data-social="{",".join(offered)}"' if offered else '')
        html = html.replace('<html lang="ko">', f'<html lang="ko"{marks}>')
        return HTMLResponse(html, headers={'X-Robots-Tag': 'noindex'})

    @app.post('/api/member')
    def member(request: Request, response: Response, data: dict):
        action = p.field(data, 'action', 10, choices=['shops', 'switch', 'trial', 'code', 'login', 'join',
                                                     'register', 'reset', 'social', 'link', 'add', 'enroll',
                                                     'access', *shop_claims.ACTIONS])
        if action == 'access':
            return dict(role=access_role(p, request))
        if action in shop_claims.ACTIONS:
            return shop_claims.handle(p, action, data, request, response, member_phone, register_shop, enter, texter)
        if action == 'social':
            with p.database() as db:
                account, name = waiting(db, request)
            return dict(service=social.SERVICES[account.split(':')[0]]['label'], name=name)
        if action == 'shops':
            with p.database() as db:
                phone = applicant(db, request)
                if phone:
                    return state(db, None, phone)
                return state(db, p.current(db, request)[0])
        if action == 'switch':
            with p.database(True) as db:
                phone = applicant(db, request)
                uid = None if phone else p.current(db, request)[0]
                target, phone = data.get('shop'), phone or owner(db, uid)
                if type(target) is not int or target != uid and (not phone or owner(db, target) != phone):
                    raise HTTPException(404, '등록된 매장이 아닙니다.')
                return state(db, uid) if target == uid else enter(db, request, response, target, MONTH)
        if action == 'add':
            # One more shop for the member who is signed in: their session stands for the number.
            new = shop_fields(data)
            with p.database(True) as db:
                phone = member_phone(db, request)
                uid = register_shop(db, phone, new)
                return enter(db, request, response, uid, MONTH)
        if action == 'trial':
            with p.database(True) as db:
                made = db.execute("""SELECT COUNT(*) FROM businesses b JOIN trial_events e ON e.uid=b.id
                                     WHERE b.login LIKE 't:%' AND e.kind='join' AND e.first_at>?""", (p.now() - DAY,)).fetchone()[0]
                if made >= TRIALS:
                    raise HTTPException(429, '오늘은 체험 매장을 더 열 수 없습니다. 회원가입을 이용해 주세요.')
                return enter(db, request, response, open_shop(db, '체험 매장', '미용실', 't'), 28800)
        phone = re.sub('[ -]', '', p.field(data, 'phone', 18))
        if not re.fullmatch(r'010\d{8}', phone):
            raise HTTPException(422, '010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.')
        if action == 'code':
            return send_code(phone)
        if action == 'link':
            code, new = p.field(data, 'code', 6), None
            if 'shop' in data or data.get('enroll') is True:
                new = dict(name=p.field(data, 'name', 25))
                if 'shop' in data:
                    new.update(shop_fields(data))
                if data.get('terms') is not True or data.get('privacy') is not True:
                    raise HTTPException(422, '필수 약관에 동의해 주세요.')
            with p.database(True) as db:
                result = linked(db, request, response, phone, code, new)
            if isinstance(result, HTTPException):
                raise result
            return result
        pw = data.get('password')
        if not isinstance(pw, str) or not pw or len(pw) > 128:
            raise HTTPException(422, '비밀번호를 확인해 주세요.')
        if action != 'login':
            if len(pw) < 8:
                raise HTTPException(422, '비밀번호는 8자 이상이어야 합니다.')
            fields = dict(code=p.field(data, 'code', 6))
            if action in ('join', 'register', 'enroll'):
                fields.update(name=p.field(data, 'name', 25))
                if action != 'enroll':
                    fields.update(shop_fields(data))
                if data.get('terms') is not True or data.get('privacy') is not True:
                    raise HTTPException(422, '필수 약관에 동의해 주세요.')
        with p.database(True) as db:
            result = (sign_in(db, request, response, phone, pw) if action == 'login'
                      else verified(db, request, response, action, phone, pw, fields))
        # Raised only after the count of wrong answers is saved.
        if isinstance(result, HTTPException):
            raise result
        return result
