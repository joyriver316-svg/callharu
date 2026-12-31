"""The trial call by industry: docs/callback/design.md.

A visitor of the public page picks an industry and gives a number. A number the server lists
(CG_CALL_ALLOW) is called through KAT Cloud, and Haru answers as that industry's shop
(phone/callback_call.py). The answers come from SiliconFlow's Qwen3-8B with one prompt per
conversation: the common part, the industry's part and its bookings of the day, all read from
docs/callback/콜하루_업종별_프롬프트.md so that the document stays the only copy.

The same conversation runs as text on /callback-test for the development account.
The recording and the words of a call are kept (data/callback, table callback_calls).
"""
import hmac
import http.client
import json
import logging
import os
import re
import secrets
import threading
import time
import uuid
import wave
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, StreamingResponse

from app import api_test, kat_test, store_sms
from app.store_notifications import Rejected, Temporary
from shared import naver_voice

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs' / 'callback' / '콜하루_업종별_프롬프트.md'
AUDIO = ROOT / 'data' / 'callback'
SCHEMA = """
CREATE TABLE IF NOT EXISTS callback_calls(id INTEGER PRIMARY KEY,sector TEXT NOT NULL,phone TEXT NOT NULL,
 started INTEGER NOT NULL,seconds REAL NOT NULL,transcript TEXT NOT NULL,audio TEXT);
CREATE TABLE IF NOT EXISTS callback_logs(call_id INTEGER PRIMARY KEY,data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS callback_codes(id INTEGER PRIMARY KEY,phone TEXT NOT NULL,sent INTEGER NOT NULL);
"""
# The industries of the public page and their codes in the document. The four further ones
# (fitness, realty, garage, pet) have their prompts there already: add a line here to open one.
SECTORS = {'미용실': 'hair', '네일아트': 'nail', '병원': 'clinic', '여행사': 'travel', '주차장': 'parking',
           '숙박업': 'stay', '학원': 'academy', '음식점': 'food', 'CS 콜센터': 'cs'}
HOST, MODEL = 'api.siliconflow.com', 'Qwen/Qwen3-8B'
# The values of SiliconFlow's own chat page, thinking off. max_tokens keeps an answer to the
# three sentences the prompt asks for.
SETTINGS = dict(temperature=0.6, top_p=0.95, top_k=20, min_p=0, frequency_penalty=0, enable_thinking=False,
                max_tokens=160, stream=False)
SEOUL = ZoneInfo('Asia/Seoul')
CALL_SECONDS = 180     # KAT hangs up this long after the answer
KEEP = 3600            # seconds a conversation stays in memory for the page that started it
TURNS = 40             # exchanges one conversation may have
CALLS = True           # False on a developer's PC (scripts/local_portal.py): the call would reach another server
MIC = 'mic'            # a conversation through the page's microphone and speaker: no number is called
OWN = True             # whether this server's own speech models can be asked (a developer's PC asks the server's)
REFUSED = '지금은 등록된 번호만 체험 전화를 받을 수 있습니다.'
# A call goes only to a number whose holder typed the code texted to it, so nobody has Haru ring
# somebody else's phone. The texts are limited too: they cost money and can be a nuisance themselves.
CODE_SECONDS, CODE_TRIES, CODE_AGAIN, CODE_DAILY = 180, 5, 30, 5
PASS_SECONDS = 1800    # a number that was proved is not asked again for this long, by the same page
codes, passes = {}, {}  # number -> the code texted to it; pass -> the number it proves
ENDED = ('busy', 'no-answer', 'rejected', 'canceled', 'failed', 'completed')
lock = threading.Lock()
talks = {}


class Unavailable(Exception):
    """No answer came from the language model: no key, no connection, too slow, or an empty answer."""


def block(text, start):
    """The first ```text block at or after start."""
    found = re.compile(r'```text\n(.*?)\n```', re.S).search(text, start)
    if not found:
        raise ValueError('The prompt document has no text block where one is expected')
    return found[1].strip()


def read(path=SOURCE):
    """The document as its parts: the common prompt, each industry's, the rules of the day's bookings
    and each industry's bookings."""
    text = path.read_text('utf-8')
    common = block(text, text.index('\n## 2. 공통 프롬프트'))
    sectors = {found[1]: block(text, found.end()) for found in re.finditer(r'^### [34]\.\d+ .+\(`([a-z]+)`\)$', text, re.M)}
    frame = block(text, text.index('\n### 5.1 '))
    rules = frame[frame.index('# 변동 정보 사용 규칙'):]
    today = {name: lines.strip() for name, lines in
             re.findall(r'^\[([^\]\n]+)\]\n((?:- .+\n?)+)', block(text, text.index('\n### 5.2 ')), re.M)}
    return dict(common=common, sectors=sectors, rules=rules, today=today)


def line(prompt, title):
    """The one line an industry's prompt keeps under [title]: what Haru says first, or into a silence."""
    found = re.search(r'^\[' + re.escape(title) + r'\]\n(.+)$', prompt, re.M)
    if not found:
        raise ValueError(f'The industry prompt has no [{title}]')
    return found[1].strip()


def clock(at):
    """2026년 12월 28일 월요일 오후 5시 50분"""
    hour = at.hour % 12 or 12
    minute = f' {at.minute}분' if at.minute else ''
    return f"{at.year}년 {at.month}월 {at.day}일 {'월화수목금토일'[at.weekday()]}요일 {'오전' if at.hour < 12 else '오후'} {hour}시{minute}"


def compose(sector, last4, at=None, path=SOURCE):
    """(the prompt of one conversation, Haru's first words, her words into a silence)."""
    code = SECTORS.get(sector)
    if not code:
        raise HTTPException(422, '체험할 수 있는 업종이 아닙니다.')
    parts = read(path)
    if code not in parts['sectors'] or sector not in parts['today']:
        raise HTTPException(503, '이 업종의 상담 프롬프트를 읽지 못했습니다.')
    when = clock(at or datetime.now(SEOUL))
    own = parts['sectors'][code]
    today = f"# 변동 정보 (기준 시각: {when})\n{parts['today'][sector]}\n\n{parts['rules']}"
    prompt = '\n\n'.join((parts['common'], own, today))
    for name, value in (('{업종명}', sector), ('{현재일시}', when), ('{고객번호_뒤4자리}', last4)):
        prompt = prompt.replace(name, value)
    return prompt, line(own, '첫 인사말'), line(own, '무응답 안내')


# Who answers: the small model (sLLM, SiliconFlow's Qwen3-8B) or the large one (LLM, OpenAI's
# gpt-4o-mini). The same prompt and the same conversation go to either.
OPENAI = 'api.openai.com'
MODELS = dict(
    sllm=dict(host=HOST, name=MODEL, env='SILICONFLOW_API_KEY', settings=SETTINGS),
    llm=dict(host=OPENAI, name='gpt-4o-mini', env='OPENAI_API_KEY', settings=dict(temperature=0.6, max_tokens=160)))


def key(model='sllm'):
    return os.getenv(MODELS[model]['env'], '').strip()


def models():
    """Which models this server holds a key for."""
    return {name: bool(key(name)) for name in MODELS}


def model(wanted=None):
    """The asked model when this server has its key, else the one it has (the small one first)."""
    have = models()
    if wanted in have and have[wanted]:
        return wanted
    return 'llm' if have['llm'] and not have['sllm'] else 'sllm'


def reply(messages, timeout=5, by='sllm', trace=None):
    """Haru's next words for the conversation so far. Raises Unavailable.

    trace, when given, is told what was asked of whom and what came back (never the key)."""
    chosen = MODELS[by]
    trace = {} if trace is None else trace
    trace.update(host=chosen['host'], model=chosen['name'], settings=dict(chosen['settings']))
    if not key(by):
        raise Unavailable(chosen['env'] + ' is not set')
    conn = http.client.HTTPSConnection(chosen['host'], timeout=timeout)
    try:
        conn.request('POST', '/v1/chat/completions', json.dumps(dict(chosen['settings'], model=chosen['name'], messages=messages)).encode(),
                     {'Authorization': 'Bearer ' + key(by), 'Content-Type': 'application/json'})
        response = conn.getresponse()
        status, raw = response.status, response.read()
    except OSError as error:      # no connection, or slower than the caller can wait
        raise Unavailable(type(error).__name__) from None
    finally:
        conn.close()
    trace['status'] = status
    if status != 200:
        log.warning('%s answered HTTP %s', 'SiliconFlow' if by == 'sllm' else 'OpenAI', status)   # never the body: it may repeat the conversation
        raise Unavailable(f'HTTP {status}')
    try:
        answered = json.loads(raw)
        text = answered['choices'][0]['message']['content'] or ''
        if isinstance(answered.get('usage'), dict):
            trace['usage'] = {k: v for k, v in answered['usage'].items() if isinstance(v, int)}
    except (ValueError, LookupError, TypeError):
        raise Unavailable('unreadable answer') from None
    # It is read aloud: no thinking left over, no marks, one line.
    text = re.sub(r'<think>.*?(</think>|$)', '', text, flags=re.S)
    text = ' '.join(re.sub(r'[*#`]', '', text).split())
    if not text:
        raise Unavailable('empty answer')
    return text


def stream_reply(messages,by,timeout=20):
    """OpenAI-compatible text deltas. Only completed, non-truncated streams succeed."""
    chosen=MODELS[by]
    if not key(by):
        raise Unavailable('model not configured')
    body=dict(chosen['settings'],model=chosen['name'],messages=messages,stream=True)
    conn=http.client.HTTPSConnection(chosen['host'],timeout=timeout)
    try:
        conn.request('POST','/v1/chat/completions',json.dumps(body).encode(),
                     {'Authorization':'Bearer '+key(by),'Content-Type':'application/json','Accept':'text/event-stream'})
        res=conn.getresponse()
        if res.status!=200:
            raise Unavailable(f'HTTP {res.status}')
        raw=sent=''
        finished=False
        for line in res:
            if not line.startswith(b'data:'):
                continue
            payload=line[5:].strip()
            if payload==b'[DONE]':
                if not finished or not sent:
                    raise Unavailable('incomplete answer')
                return
            event=json.loads(payload)
            if 'error' in event:
                raise Unavailable('provider error')
            if not event.get('choices'):
                continue
            item=event['choices'][0]
            if item.get('finish_reason') not in (None,'stop'):
                raise Unavailable('incomplete answer')
            finished=finished or item.get('finish_reason')=='stop'
            raw+=item.get('delta',{}).get('content') or ''
            # A thinking tag can straddle SSE chunks. Never speak an unfinished tag.
            visible=re.sub(r'<think>.*?(</think>|$)','',raw,flags=re.S)
            visible=re.sub(r'<[^>]*$','',visible)
            visible=' '.join(re.sub(r'[*#\x60]','',visible).split())
            if not visible.startswith(sent):
                raise Unavailable('invalid stream')
            if visible!=sent:
                yield visible[len(sent):]
                sent=visible
        raise Unavailable('stream disconnected')
    except (OSError,http.client.HTTPException,ValueError,LookupError,TypeError,AttributeError) as exc:
        raise Unavailable('unreadable stream') from exc
    finally:
        conn.close()


class Talk:
    """One conversation: on the test page, or on the phone."""

    def __init__(self, sector, last4, at=None):
        self.sector, self.last4 = sector, last4
        at = at or datetime.now(SEOUL)
        self.prompt, self.greeting, self.silence = compose(sector, last4, at)
        # What happened, step by step, for whoever tunes this (admin/trial_calls.py): every model
        # that was asked, with what, and how long it took. Kept with the call (store).
        self.variables = {'업종명': sector, '현재일시': clock(at), '고객번호_뒤4자리': last4}
        self.log = []
        self.messages = [dict(role='system', content=self.prompt), dict(role='assistant', content=self.greeting)]
        self.turns = [dict(role='haru', text=self.greeting)]
        self.token = secrets.token_urlsafe(24)
        self.created = time.time()
        self.state, self.phone, self.call, self.checked, self.claimed = 'talking', '', None, 0, False
        self.engine, self.model = engine(), model()
        self.reply_lock=threading.Lock()

    def heard(self, text, timeout=5):
        """The customer said this. Returns Haru's answer. On Unavailable the language model is not
        told these words again, but they stay in what was said."""
        if len(self.messages) > 2 * TURNS:
            raise HTTPException(409, '대화가 길어졌습니다. 새 대화를 시작해 주세요.')
        self.messages.append(dict(role='user', content=text))
        self.turns.append(dict(role='guest', text=text))   # shown at once, before the answer comes
        trace, began = {}, time.monotonic()
        sent = [dict(m) for m in self.messages[1:]]      # the prompt is kept once, not with every turn
        try:
            answer = reply(self.messages, timeout, self.model, trace)
        except Unavailable as error:
            self.messages.pop()
            self.event('llm', ok=False, error=str(error), seconds=round(time.monotonic() - began, 3), timeout=timeout, sent=sent, **trace)
            raise
        self.event('llm', ok=True, answer=answer, seconds=round(time.monotonic() - began, 3), timeout=timeout, sent=sent, **trace)
        self.messages.append(dict(role='assistant', content=answer))
        self.turns.append(dict(role='haru', text=answer))
        return answer

    def streamed(self,text,brief=False):
        if not self.reply_lock.acquire(blocking=False):
            yield {'error':'busy'}
            return
        try:
            if len(self.messages)>2*TURNS:
                yield {'error':'turn_limit'}
                return
            began=time.monotonic()
            messages=[*self.messages,dict(role='user',content=text)]
            if brief:
                instruction='안내 인사는 이미 재생했습니다. 질문에 나온 주어를 반복하지 말고 첫 문장은 10자 안팎으로 핵심 사실 한 가지를 말하세요. 나머지 질문도 빠짐없이 짧게 답하고 가격과 시간, 단위는 자료대로 말하세요.'
                messages[0]={**messages[0],'content':messages[0]['content']+'\n'+instruction}
            answer=''
            try:
                for delta in stream_reply(messages,self.model):
                    answer+=delta
                    yield {'delta':delta}
            except Unavailable:
                yield {'error':'generation_failed'}
                return
            self.messages.extend([messages[-1],dict(role='assistant',content=answer)])
            self.turns.extend([dict(role='guest',text=text),dict(role='haru',text=answer)])
            elapsed=round(time.monotonic()-began,3)
            self.event('llm',ok=True,stream=True,model=MODELS[self.model]['name'],seconds=elapsed,answer=answer)
            yield dict(done=True,seconds=elapsed)
        finally:
            self.reply_lock.release()

    def event(self, kind, **info):
        """One step of the conversation, at its time since the conversation was made."""
        self.log.append(dict(at=round(time.time() - self.created, 3), kind=kind, **info))

    def record(self):
        """Everything kept about how the conversation ran."""
        return dict(way=self.phone == MIC and 'mic' or self.phone and 'phone' or 'text', sector=self.sector, model=self.model,
                    modelName=MODELS[self.model]['name'], engine=self.engine, variables=self.variables, prompt=self.prompt,
                    greeting=self.greeting, events=self.log)

    def note(self, role, text):
        """Words that were spoken without the language model: a request to repeat, the closing."""
        self.turns.append(dict(role=role, text=text))


def engines():
    """Which speech a conversation may choose: Naver's API, or this server's own models."""
    return dict(api=naver_voice.configured(), own=bool(OWN), llm=bool(key('llm')))   # llm: OpenAI's speech (openai_voice)


def engine(wanted=None):
    """The asked engine when this server has it, else the one it has."""
    have = engines()
    if wanted in have and have[wanted]:
        return wanted
    return 'api' if have['api'] else 'own'


def keep(talk):
    with lock:
        for token in [t for t, old in talks.items() if old.created < time.time() - KEEP]:
            del talks[token]
        talks[talk.token] = talk
    return talk


def find(token):
    with lock:
        return talks.get(token) if isinstance(token, str) else None


def claim(token):
    """The conversation a call KAT has just connected belongs to, once. None for any other call."""
    with lock:
        talk = talks.get(token) if isinstance(token, str) else None
        if not talk or talk.claimed or talk.state != 'calling':
            return None
        talk.claimed, talk.state = True, 'talking'
        return talk


def receives(number):
    """CG_CALL_ALLOW names who may be called: a list of numbers, or * for any mobile number.
    Nothing set calls nobody, so a server that lost its settings does not start calling strangers."""
    return store_sms.env('CALL_ALLOW').strip() == '*' or number in kat_test.allow_list()


def mark(number):
    """A number as the count of texts keeps it: not readable without the server's key."""
    return hmac.digest((os.getenv('CALLHARU_BOOKING_KEY') or 'callback').encode(), number.encode(), 'sha256').hex()


def text_code(portal, number):
    """Text a new code to the number. Refused while the last one is fresh or the day's texts are used up."""
    now = time.time()
    with lock:
        last = codes.get(number)
        if last and now - last['sent'] < CODE_AGAIN:
            raise HTTPException(429, f'{CODE_AGAIN}초 뒤에 다시 받을 수 있습니다.')
    total = store_sms.env('CALLBACK_SMS_DAILY') or '300'
    with portal.database(True) as db:
        count = lambda where, *values: db.execute('SELECT COUNT(*) FROM callback_codes WHERE sent>=?' + where, (int(now) - 86400, *values)).fetchone()[0]
        if count(' AND phone=?', mark(number)) >= CODE_DAILY:
            raise HTTPException(429, '이 번호로는 오늘 인증번호를 더 보낼 수 없습니다.')
        if not total.isdigit() or count('') >= int(total):
            raise HTTPException(503, '오늘은 인증번호를 더 보낼 수 없습니다. 내일 다시 시도해 주세요.')
        db.execute('INSERT INTO callback_codes(phone,sent) VALUES(?,?)', (mark(number), int(now)))
    code = f'{secrets.randbelow(10 ** 6):06d}'
    with lock:
        codes[number] = dict(code=code, until=now + CODE_SECONDS, tries=0, sent=now)
    try:
        provider = store_sms.PROVIDERS.get(store_sms.env('SMS_PROVIDER').lower() or 'kat') or store_sms.kat
        provider(number, f'[콜하루] 체험 전화 인증번호 {code}')
    except (Rejected, Temporary, OSError, ValueError, LookupError) as error:
        log.warning('Trial call: the code was not texted (%s)', type(error).__name__)   # never the number or the code
        with lock:
            codes.pop(number, None)
        raise HTTPException(502, '인증번호 문자를 보내지 못했습니다. 잠시 뒤 다시 시도해 주세요.') from None


def prove(number, code):
    """The pass for a number whose code was typed right. A code is good for a few tries."""
    now = time.time()
    with lock:
        held = codes.get(number)
        if not held or held['until'] < now or held['tries'] >= CODE_TRIES:
            codes.pop(number, None)
            raise HTTPException(422, '인증번호를 다시 받아 주세요.')
        held['tries'] += 1
        if not hmac.compare_digest(held['code'], code):
            raise HTTPException(422, '인증번호가 맞지 않습니다.')
        del codes[number]
        for old in [k for k, (_, until) in passes.items() if until < now]:
            del passes[old]
        token = secrets.token_urlsafe(24)
        passes[token] = (number, now + PASS_SECONDS)
        return token


def proved(number, token):
    with lock:
        held = passes.get(token) if isinstance(token, str) else None
        return bool(held and held[0] == number and held[1] > time.time())


def busy(number):
    """True while a trial call to this number is being placed or held."""
    with lock:
        return any(t.phone == number and t.state in ('calling', 'talking') and t.created > time.time() - CALL_SECONDS - 90
                   for t in talks.values())


def ready():
    """Whether this server can place a trial call at all."""
    caller, stream = store_sms.digits(store_sms.env('KAT_SENDER')), store_sms.env('KAT_STREAM_URL')
    return bool(CALLS and any(models().values()) and store_sms.env('KAT_API_KEY') and re.fullmatch(r'\d{8,12}', caller) and stream.startswith('wss://'))


def place(talk, number):
    """Ask KAT to ring the number. What was asked travels to the stream's start message (customParameters)."""
    caller, stream = store_sms.digits(store_sms.env('KAT_SENDER')), store_sms.env('KAT_STREAM_URL')
    answer = kat_test.ask('POST', f'/group/{kat_test.group()}/media-stream/calls',
                          {'from': caller, 'to': number, 'streamUrl': stream, 'timeLimit': CALL_SECONDS,
                           'metadata': {'purpose': 'callback', 'cb': talk.token}}, {'Idempotency-Key': uuid.uuid4().hex}) or {}
    return answer.get('callId')


def progress(talk):
    """Before the call is answered, ask KAT now and then whether it ended unanswered."""
    if talk.state != 'calling' or not talk.call or time.time() - talk.checked < 3:
        return
    talk.checked = time.time()
    try:
        status = (kat_test.ask('GET', f'/group/{kat_test.group()}/media-stream/calls/{talk.call}') or {}).get('status')
    except HTTPException:
        return
    if status in ENDED and talk.state == 'calling':
        # Answered and over, yet the stream never reached this server: the call could not be connected.
        talk.state = 'failed' if status in ('completed', 'failed') else 'missed'


def store(portal, talk, started, pcm, rate=24000):
    """Keep a finished call: its words in the database, its recording as a WAV file under data/callback."""
    seconds = len(pcm) / (2 * rate)
    with portal.database(True) as db:
        cid = db.execute('INSERT INTO callback_calls(sector,phone,started,seconds,transcript) VALUES(?,?,?,?,?)',
                         (talk.sector, talk.last4, int(started), seconds, json.dumps(talk.turns, ensure_ascii=False))).lastrowid
    if pcm:
        AUDIO.mkdir(parents=True, exist_ok=True)
        name = f'{cid}.wav'
        with wave.open(str(AUDIO / name), 'wb') as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(bytes(pcm))
        with portal.database(True) as db:
            db.execute('UPDATE callback_calls SET audio=? WHERE id=?', (name, cid))
    with portal.database(True) as db:
        db.execute('INSERT INTO callback_logs(call_id,data) VALUES(?,?)', (cid, json.dumps(talk.record(), ensure_ascii=False)))
    return cid


def install(portal):
    app = portal.app

    def tester(request):
        with portal.database() as db:
            uid, _ = portal.current(db, request)
            if not api_test.allowed(db, uid):
                raise HTTPException(404)

    def view(talk):
        return dict(state=talk.state, sector=talk.sector, turns=talk.turns)

    @app.post('/api/callback')
    def call(data: dict):
        """The public page's "전화 받기": a real call to a listed number."""
        sector = portal.field(data, 'sector', 20)
        if data.get('consent') is not True:
            raise HTTPException(422, '체험 전화 받기에 동의해 주세요.')
        wanted = data.get('engine')
        if wanted is not None and not engines().get(wanted):
            raise HTTPException(422, '이 서버에서 쓸 수 없는 음성 방식입니다.')
        by = data.get('model')
        if by is not None and not models().get(by):
            raise HTTPException(422, '이 서버에서 쓸 수 없는 답변 모델입니다.')
        if data.get('via') == MIC:
            # The page's own microphone and speaker (phone/callback_call.py, mic): nothing is called.
            if sector not in SECTORS:
                raise HTTPException(422, '체험할 수 있는 업종이 아닙니다.')
            if not any(models().values()):
                raise HTTPException(503, '체험 대화를 준비하고 있습니다. 잠시 뒤 다시 시도해 주세요.')
            talk = Talk(sector, '0000')
            talk.state, talk.phone, talk.engine, talk.model = 'calling', MIC, engine(wanted), model(by)
            keep(talk)
            return dict(id=talk.token, seconds=CALL_SECONDS)
        number = store_sms.digits(portal.field(data, 'phone', 18))
        if not re.fullmatch(r'010\d{8}', number):
            raise HTTPException(422, '010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.')
        if sector not in SECTORS:
            raise HTTPException(422, '체험할 수 있는 업종이 아닙니다.')
        if not receives(number):
            raise HTTPException(403, REFUSED)
        if not ready():
            raise HTTPException(503, '체험 전화를 준비하고 있습니다. 잠시 뒤 다시 시도해 주세요.')
        if busy(number):
            raise HTTPException(409, '이 번호로 체험 전화가 이미 진행 중입니다.')
        proof, code = data.get('pass'), data.get('code')
        if not proved(number, proof):
            if not isinstance(code, str) or not code:
                raise HTTPException(401, '휴대폰 인증이 필요합니다.')
            proof = prove(number, code)
        talk = Talk(sector, number[-4:])
        talk.state, talk.phone, talk.engine, talk.model = 'calling', number, engine(wanted), model(by)
        keep(talk)
        try:
            talk.call = place(talk, number)
        except HTTPException:
            talk.state = 'failed'
            raise
        return {'id': talk.token, 'seconds': CALL_SECONDS, 'pass': proof}

    @app.post('/api/callback/code')
    def code(data: dict):
        """Text the code that proves the number is the visitor's own. Nothing is called yet."""
        if data.get('consent') is not True:
            raise HTTPException(422, '체험 전화 받기에 동의해 주세요.')
        number = store_sms.digits(portal.field(data, 'phone', 18))
        if not re.fullmatch(r'010\d{8}', number):
            raise HTTPException(422, '010으로 시작하는 휴대폰 번호 11자리를 입력해 주세요.')
        if not receives(number):
            raise HTTPException(403, REFUSED)
        if not ready():
            raise HTTPException(503, '체험 전화를 준비하고 있습니다. 잠시 뒤 다시 시도해 주세요.')
        text_code(portal, number)
        return dict(seconds=CODE_SECONDS, again=CODE_AGAIN)

    @app.get('/api/callback')
    def ways():
        """What the public page may offer: a call, the microphone, and which speech."""
        return dict(phone=ready(), mic=any(models().values()), engines=engines(), models=models())

    async def mic(ws: WebSocket):
        from phone import callback_call
        await callback_call.mic(ws)

    app.add_api_websocket_route('/phone/talk/{token}', mic)

    @app.get('/api/callback/{token}')
    def follow(token: str):
        """What has been said so far, for the page that asked for the call. The token is its only key."""
        talk = find(token)
        if not talk or not talk.phone:
            raise HTTPException(404, '통화를 찾지 못했습니다.')
        progress(talk)
        return view(talk)

    @app.get('/callback-test')
    def page():
        if not api_test.enabled():
            raise HTTPException(404)
        return FileResponse(portal.WEB / 'callback_test.html', headers={'X-Robots-Tag': 'noindex', 'Cache-Control': 'no-store'})

    @app.get('/api/callback-test/sectors')
    def sectors(request: Request):
        tester(request)
        return dict(streaming=True,sectors=list(SECTORS), model=MODEL, key=any(models().values()), calls=ready(), models=models(),
                    names={name: m['name'] for name, m in MODELS.items()})

    @app.post('/api/callback-test/start')
    def start(request: Request, data: dict):
        tester(request)
        talk = keep(Talk(portal.field(data, 'sector', 20), '0001'))
        talk.model = model(data.get('model'))
        return dict(id=talk.token, greeting=talk.greeting, prompt=talk.prompt, characters=len(talk.prompt))

    @app.post('/api/callback-test/say')
    def say(request: Request, data: dict):
        tester(request)
        talk = find(data.get('id'))
        if not talk or talk.phone:
            raise HTTPException(404, '대화를 찾지 못했습니다. 새 대화를 시작해 주세요.')
        text = portal.field(data, 'text', 300)
        began = time.monotonic()
        try:
            if not talk.reply_lock.acquire(blocking=False):
                raise HTTPException(409,'답변이 생성 중입니다.')
            try:
                answer = talk.heard(text, timeout=20)
            finally:
                talk.reply_lock.release()
        except Unavailable as error:
            raise HTTPException(503, f'답변을 받지 못했습니다. ({error})') from None
        return dict(answer=answer, seconds=round(time.monotonic() - began, 2))

    @app.post('/api/callback-test/say-stream')
    def say_stream(request: Request, data: dict):
        tester(request)
        talk=find(data.get('id'))
        if not talk or talk.phone:
            raise HTTPException(404,'대화를 찾지 못했습니다.')
        if data.get('model')!=talk.model:
            raise HTTPException(409,'상담 모델이 변경됐습니다. 다시 시작하세요.')
        text=portal.field(data,'text',300)
        def lines():
            for item in talk.streamed(text,brief=data.get('brief') is True):
                yield json.dumps(item,ensure_ascii=False)+'\n'
        return StreamingResponse(lines(),media_type='application/x-ndjson',
                                 headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})

    @app.get('/api/callback-test/calls')
    def calls(request: Request):
        tester(request)
        with portal.database() as db:
            rows = db.execute('SELECT id,sector,phone,started,seconds,transcript,audio FROM callback_calls ORDER BY id DESC LIMIT 20').fetchall()
        return dict(calls=[dict(id=r[0], sector=r[1], phone=r[2], started=r[3], seconds=round(r[4]), turns=json.loads(r[5]),
                                audio=bool(r[6])) for r in rows])

    @app.get('/api/callback-test/calls/{cid}/audio')
    def audio(cid: int, request: Request):
        tester(request)
        with portal.database() as db:
            row = db.execute('SELECT audio FROM callback_calls WHERE id=?', (cid,)).fetchone()
        if not row or not row[0] or not re.fullmatch(r'\d+\.wav', row[0]) or not (AUDIO / row[0]).is_file():
            raise HTTPException(404)
        return FileResponse(AUDIO / row[0], media_type='audio/wav')
