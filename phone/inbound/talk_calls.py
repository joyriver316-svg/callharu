"""Short-lived TALK dial requests and the public-number menu. No phone numbers in call logs."""
import hmac
import json
import logging
import os
import re
import secrets
from contextlib import closing, contextmanager

from fastapi import HTTPException, Request

from shared.config import hosts

log = logging.getLogger(__name__)
TTL = 120
LANGUAGES = {'ko': 'Korean', 'ja': 'Japanese', 'en': 'English', 'zh-Hans': 'Simplified Chinese',
             'zh-Hant': 'Traditional Chinese', 'vi': 'Vietnamese', 'th': 'Thai'}
SCHEMA = """
CREATE TABLE IF NOT EXISTS talk_dials(
 pair_key TEXT PRIMARY KEY, ticket TEXT UNIQUE NOT NULL, code TEXT NOT NULL,
 project INTEGER NOT NULL, locale TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS talk_dials_expiry ON talk_dials(expires);
CREATE TABLE IF NOT EXISTS talk_inbound(
 call_key TEXT PRIMARY KEY, pair_key TEXT NOT NULL, arrived INTEGER NOT NULL, sms_at INTEGER, outcome TEXT);
CREATE INDEX IF NOT EXISTS talk_inbound_pair ON talk_inbound(pair_key,sms_at);
CREATE INDEX IF NOT EXISTS talk_inbound_time ON talk_inbound(arrived);
"""


def normalize(raw):
    number = re.sub(r'[- ()]', '', raw) if isinstance(raw, str) else ''
    if number.startswith('+82'):
        number = '0' + number[3:]
    return number if re.fullmatch(r'0[0-9]{8,10}|1[568][0-9]{6}', number) else ''


def mobile(raw):
    number = normalize(raw)
    return number if re.fullmatch('010[0-9]{8}', number) else ''


def public_number():
    return normalize(os.getenv('CALLHARU_TALK_NUMBER'))


def marker(value):
    from phone.kat.kat_phone import secret
    key = secret()
    if not key:
        raise HTTPException(503, 'AI 전화 연결이 설정되지 않았습니다.')
    return hmac.digest(key.encode(), ('talk:' + value).encode(), 'sha256').hex()


def languages():
    from voice.providers import openai_voice
    enabled = ['ko']
    if openai_voice.configured():
        for lang in os.getenv('CALLHARU_TALK_LANGUAGES', '').split(','):
            if lang.strip() in LANGUAGES and lang.strip() not in enabled:
                enabled.append(lang.strip())
    return enabled


CHAT_ONLY = {'ru':'Russian','id':'Indonesian','mn':'Mongolian','ne':'Nepali'}
CHAT_LANGUAGES = {**LANGUAGES, **CHAT_ONLY}
WON_UNITS = {'en':' won', 'ja':'ウォン', 'zh-Hans':'韩元', 'zh-Hant':'韓元', 'vi':' won', 'th':' วอน',
             'ru':' вон','id':' won','mn':' вон','ne':' वोन'}


def translate_reply(answer, language):
    from voice.providers import openai_voice

    prices = {}
    def protect(match):
        token = f'[[PRICE_{len(prices)}]]'
        prices[token] = match[1] + WON_UNITS[language]
        return token

    masked = re.sub(r'([0-9]+(?:,[0-9]{3})*)\s*원(?!주민|장|인)', protect, answer)
    options = {'keep_prices': True} if prices else {}
    translated = openai_voice.interpret(masked, 'Korean', CHAT_LANGUAGES[language], **options)
    if sorted(re.findall(r'\[\[PRICE_\d+\]\]', translated)) != sorted(prices):
        raise ValueError('Incomplete price translation')
    for token, value in prices.items():
        translated = translated.replace(token, value)
    return translated


def consultation(call, question, language):
    """Only the Korean policy engine answers. Translation wraps its input and output."""
    from phone.kat import kat_phone
    from service.quality_release import simulate_turn
    from voice.providers import openai_voice

    def translate(text, *, reply=False):
        try:
            if reply:
                return translate_reply(text, language)
            return openai_voice.interpret(text, CHAT_LANGUAGES[language], 'Korean')
        except Exception as exc:
            log.warning('TALK translation failed: %s reply=%s (%s)', language, reply, type(exc).__name__)
            raise HTTPException(503, '번역을 완료하지 못했습니다. 다시 시도해 주세요.') from None

    if language != 'ko':
        question = translate(question)
    answer, plan = simulate_turn(call, question, kat_phone.cloud())
    if language != 'ko':
        answer = translate(answer, reply=True)
    return answer, plan


def active_projects():
    from admin.policies import policy_center
    from shared.db import sqlstore
    if not sqlstore.present(policy_center.DB):
        return {}
    with closing(sqlstore.reader(policy_center.DB)) as db:
        if not sqlstore.has(db, 'service_codes'):
            return {}
        return dict(db.execute("""SELECT c.code,c.project FROM service_codes c JOIN projects p ON p.id=c.project
                    WHERE c.handler='local' AND p.active=1 AND NOT EXISTS
                    (SELECT 1 FROM trash t WHERE t.project=c.project)""").fetchall())


def directory():
    # Never expose internal project labels or map sample store indexes to a real line.
    config = os.getenv('CALLHARU_TALK_SHOPS', '').strip()
    if not config or not public_number():
        return {}
    from phone.kat.kat_phone import secret
    if not secret():
        return {}
    try:
        shops = json.loads(config)
        if not isinstance(shops, dict):
            raise ValueError
    except ValueError:
        log.error('Invalid CALLHARU_TALK_SHOPS configuration')
        return {}
    projects = active_projects()
    return {code: item for code, item in shops.items()
            if re.fullmatch('[0-9]{4}', code) and isinstance(item, dict)
            and type(item.get('project')) is int and item['project'] == projects.get(code)
            and isinstance(item.get('name'), str) and 0 < len(item['name'].strip()) <= 80}


@contextmanager
def transaction(p):
    # Serialize request consumption across workers without doing the portal's unrelated
    # business-data cleanup on the critical path of each ringing phone.
    with p.database() as db:
        db.execute('BEGIN IMMEDIATE')
        yield db


def install(p, member_phone, send_code, check_code):
    from phone.inbound import demo_shops

    def fixture(code, shop):
        if demo_shops.development() and shop.get('demo') is True:
            return next((s for s in demo_shops.STORES if s[:2] == (code,shop['name'])), None)

    def listing(code, shop):
        item = dict(code=code,name=shop['name'])
        store = fixture(code,shop)
        if store:
            item.update(demo=True,questions=demo_shops.questions(store[2]))
        return item

    def signed_phone(db, request):
        try:
            return mobile(member_phone(db, request))
        except HTTPException as exc:
            if exc.status_code not in (401, 403):
                raise
            return ''

    @p.app.post('/api/talk/phone')
    def talk_phone(request: Request, data: dict):
        if data.get('action') == 'memory' and demo_shops.development():
            from phone.inbound import talk_memory
            return talk_memory.handle(p, data, send_code, check_code)
        if data.get('action') == 'booking' and demo_shops.development():
            from core.bookings import guest
            return guest.handle(p, data, send_code, check_code)
        action = p.field(data, 'action', 10, choices=['list', 'verify', 'prepare', 'cancel', 'status','preview'])
        if action == 'status':
            ticket = p.field(data, 'ticket', 96)
            with p.database() as db:
                row = db.execute('SELECT expires,code,locale,project FROM talk_dials WHERE ticket=?',
                                 (p.digest(ticket),)).fetchone()
            ttl = max(0, row[0] - p.now()) if row else 0
            if not ttl or directory().get(row[1], {}).get('project') != row[3] or row[2] not in languages():
                return dict(active=False, ttl=0)
            return dict(active=True, ttl=ttl, code=row[1], language=row[2], number=public_number())
        if action == 'cancel':
            ticket = p.field(data, 'ticket', 96)
            with transaction(p) as db:
                db.execute('DELETE FROM talk_dials WHERE ticket=?', (p.digest(ticket),))
            return {'ok': True}

        shops = directory()
        if action == 'list':
            with p.database() as db:
                suffix = signed_phone(db, request)[-4:] if shops else ''
                items = [listing(k,v) for k, v in shops.items()]
                if demo_shops.development():
                    from core.bookings import guest
                    guest.mark_available(db, items, shops)
            return dict(shops=items,
                        languages=languages(), suffix=suffix, ttl=TTL)

        code = p.field(data, 'code', 4)
        shop = shops.get(code)
        if not shop:
            raise HTTPException(404, 'AI 전화가 개통된 매장을 다시 선택해 주세요.')
        if action == 'preview':
            store = fixture(code,shop)
            if not store:
                raise HTTPException(404,'가상 매장에서만 테스트할 수 있습니다.')
            from phone.kat import kat_phone
            question = p.field(data,'question',120)
            allowed = languages()
            if demo_shops.development():
                allowed.extend(CHAT_ONLY)
            language = p.field(data, 'language', 12, choices=allowed) if 'language' in data else 'ko'
            call = kat_phone.project(shop['project'])
            if call.p['projectName'] != demo_shops.PREFIX + code or call.p['company'] != store[1]:
                raise HTTPException(409,'가상 매장 구성이 변경되었습니다.')
            extra = {}
            if demo_shops.development() and store[2]!='병원' and data.get('remember') is True:
                from phone.inbound import talk_memory
                question, extra = talk_memory.turn(p, data, shop, code, question)
            answer, plan = consultation(call, question, language)
            return dict(code=code,language=language,answer=answer,plan=plan,**extra)
        language = p.field(data, 'language', 12, choices=languages())
        from phone.kat import prompt_bank
        if prompt_bank.enabled():
            from phone.kat import kat_phone
            if not prompt_bank.ready(kat_phone.project(shop['project']), language):
                raise HTTPException(503, '선택한 언어의 매장 안내 음원을 준비 중입니다. 잠시 후 다시 시도해 주세요.')
        if action == 'verify':
            phone = mobile(data.get('phone'))
            if not phone:
                raise HTTPException(422, '전화를 걸 휴대전화 번호를 확인해 주세요.')
            return send_code(phone, talk=True, otp_host=request.url.hostname)

        ticket = secrets.token_urlsafe(24)
        number = public_number()
        with transaction(p) as db:
            verified = signed_phone(db, request)
            if verified and 'phone' in data and mobile(data['phone']) != verified:
                raise HTTPException(403, '로그인한 휴대전화 번호와 일치하지 않습니다.')
            phone = verified or mobile(data.get('phone'))
            if not phone:
                raise HTTPException(422, '전화를 걸 휴대전화 번호를 확인해 주세요.')
            error = None
            if not verified:
                proof = p.field(data, 'otp', 6)
                error = check_code(db, 'talk:' + phone, proof)
            if not error:
                now = p.now()
                pair = marker(number + ':' + phone)
                db.execute('DELETE FROM talk_dials WHERE expires<=?', (now,))
                if db.execute('SELECT 1 FROM talk_dials WHERE pair_key=?', (pair,)).fetchone():
                    raise HTTPException(409, '이미 준비한 전화가 있습니다. 기존 요청을 취소하거나 2분 뒤 다시 시도해 주세요.')
                if not verified:
                    db.execute('DELETE FROM member_codes WHERE phone=?', ('talk:' + phone,))
                db.execute('INSERT INTO talk_dials VALUES(?,?,?,?,?,?)',
                           (pair, p.digest(ticket), code, shop['project'], language, now + TTL))
        if error:  # commit failed verification attempts before returning the error
            raise error
        # The transaction has committed. A browser must see this acknowledgement before opening tel:.
        return dict(ready=True, number=number, ticket=ticket, ttl=TTL, code=code, language=language, suffix=phone[-4:])


def receive(p, caller, destination, call_id):
    """Claim at most one dial in the same transaction as the replay guard."""
    number, phone = normalize(destination), mobile(caller)
    if not number or number != public_number() or not call_id:
        return dict(kind='code')
    pair = marker(number + ':' + phone)
    ident = marker('call:' + call_id)
    with transaction(p) as db:
        now = p.now()
        db.execute('DELETE FROM talk_inbound WHERE arrived<=?', (now - 86400,))
        db.execute('DELETE FROM talk_dials WHERE expires<=?', (now,))
        if db.execute('SELECT 1 FROM talk_inbound WHERE call_key=?', (ident,)).fetchone():
            return dict(kind='duplicate')
        db.execute('INSERT INTO talk_inbound(call_key,pair_key,arrived) VALUES(?,?,?)', (ident, pair, now))
        if not phone:
            return dict(kind='code')
        row = db.execute('SELECT code,project,locale FROM talk_dials WHERE pair_key=?', (pair,)).fetchone()
        if not row:
            return dict(kind='direct', phone=phone, ident=ident, pair=pair)
        db.execute('DELETE FROM talk_dials WHERE pair_key=?', (pair,))
    code, project, language = row
    if directory().get(code, {}).get('project') != project or language not in languages():
        return dict(kind='code')
    return dict(kind='match', code=code, project=project, language=language)


def sms_enabled():
    from app.messages import store_notifications
    return (store_notifications.live_mode('CALLHARU_TALK_SMS_LIVE')
            and hosts.address(hosts.HOME) in ('dev.callharu.kr', 'callharu.kr'))


def send_link(p, route):
    """Only called on explicit keypad consent. Never re-send an uncertain dispatch."""
    from app.messages import store_sms
    from app.messages.store_notifications import Temporary, Rejected
    if route['kind'] != 'direct' or not sms_enabled():
        return 'unavailable'
    host = hosts.address(hosts.TALK) or hosts.address(hosts.HOME)
    if host not in ('talk-dev.callharu.kr','talk.callharu.kr','dev.callharu.kr','callharu.kr'):
        return 'unavailable'
    with transaction(p) as db:
        now = p.now()
        row = db.execute("""SELECT 1 FROM talk_inbound WHERE call_key=? AND pair_key=? AND sms_at IS NULL
                          AND arrived>?""", (route['ident'], route['pair'], now - TTL)).fetchone()
        if not row:
            return 'limited'
        last, count = db.execute("""SELECT MAX(sms_at),COUNT(*) FROM talk_inbound
                                    WHERE pair_key=? AND sms_at>?""", (route['pair'], now - 86400)).fetchone()
        if (last and now - last < 300) or count >= 3:
            return 'limited'
        limit = store_sms.env('SMS_DAILY_LIMIT') or '200'
        if not limit.isdigit() or store_sms.count_today(db, now) >= int(limit):
            return 'limited'
        db.execute("UPDATE talk_inbound SET sms_at=?,outcome='pending' WHERE call_key=?", (now, route['ident']))
    try:
        store_sms.send(route['phone'], f'[콜하루] 매장 선택 및 AI 상담 https://{host}/', reserved=route['ident'])
        outcome = 'sent'
    except (Rejected, Temporary):
        outcome = 'failed'
    except Exception:
        outcome = 'unknown'
    with transaction(p) as db:
        db.execute('UPDATE talk_inbound SET outcome=? WHERE call_key=?', (outcome, route['ident']))
    return outcome
