"""Project-specific quality releases. Read one complete version when a call starts."""
import base64
import json
import logging
import os
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path('/srv/callharu/data/quality-releases')
KEYS = Path('/run/callharu')
SCHEMA = 'callharu.quality.v1'


def mode():
    name = os.getenv('CALLHARU_RELEASE_MODE')
    db = os.getenv('CG_DB_NAME')
    if name == 'dev' and db == 'callharu_dev' and os.getenv('CALLHARU_ENV') == 'dev':
        return name
    if name == 'prod' and db in ('callharu', 'callharu_prod') and os.getenv('CALLHARU_ENV') != 'dev':
        return name
    return ''


def canonical(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()


def public_key():
    return serialization.load_pem_public_key((KEYS / 'quality-release.pub').read_bytes())


def verified(bundle, trust):
    if not isinstance(trust, Ed25519PublicKey):
        raise ValueError('No trusted release key')
    payload = bundle['payload']
    trust.verify(base64.b64decode(bundle['signature'], validate=True), canonical(payload))
    if payload['schema'] != SCHEMA or payload['approved'] is not True or payload['passed'] is not True:
        raise ValueError('Invalid release')
    return payload


def read(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return default


def binding(project):
    return [project[k] for k in ('company', 'projectName', 'category')]


def selected(project):
    environment = mode()
    if not environment:
        return None
    try:
        state = read(ROOT / f"project-{int(project['id'])}.json")
        if not state or not state['current'] or state['mode'] != environment:
            return None
        current = state['current']
        data = current['bundle']
        payload = verified(data, public_key()) if environment == 'prod' else data['payload']
        if (payload['passed'] is True and payload['binding'] == binding(project)
                and current['revision'] == project['revision']):
            return payload
    except (OSError, ValueError, TypeError, KeyError, InvalidSignature):
        logging.exception('Quality release unavailable, using project policy')
    return None


def normalize(text):
    return re.sub(r'[\s?？.!~,。]', '', text).casefold()


def attach(call, payload):
    # Keep the original project index intact, including when testing a replacement.
    if not hasattr(call, '_policy_hints'):
        call._policy_hints = (dict(call.speech), call.boosted)
    speech, boosts = call._policy_hints
    rules = payload['rules'] if payload else {}
    call.quality_version = payload['id'] if payload else ''
    call.quality_answers = {normalize(r['question']): r['answer'] for r in rules.get('answers', ())}
    words = rules.get('terms', ())
    call.speech = {**speech, **dict.fromkeys(words, '품질센터')}
    call.boosted = tuple(sorted(set(boosts).union(words)))
    call.p['speechCount'] = len(call.speech)


def apply_answer(call, question, result):
    from core.policies import answer_design
    if (call.plan != '근거 부족' or result.get('evidence') or result.get('pending')
            or result.get('stop') or result.get('pressure') or call.confirming):
        return
    key = normalize(question)
    answer = getattr(call, 'quality_answers', {}).get(key)
    # A failed policy lookup is not permission to make a financial commitment,
    # complete a booking, collect personal information, or bypass a transfer.
    if not answer or re.search(
        r'가격|비용|요금|금액|얼마|무료|공짜|결제|계좌|입금|납부|할인|위약금|환[불급]|취소|예약|'
        r'본인확인|인증번호|개인정보|비밀번호|주민등록|상담[원사]|직원연결|담당자연결|(?:\d|만|천|백)원',
        key + ' ' + normalize(answer)
    ):
        return
    if answer and not answer_design.blocked(call.p.get('design'), answer):
        result['text'] = answer
        call.plan = '품질 고정 답변'
