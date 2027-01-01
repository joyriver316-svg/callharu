"""Prepare language-specific drafts for one registered line, away from the call path."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
import re
import threading
from uuid import uuid4

from fastapi import HTTPException

from phone.inbound import demo_shops, talk_calls
from phone.kat import interpretation, prompt_bank as bank
from voice.providers import openai_voice

LANGUAGES = ('ko', *interpretation.LANGS)
_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix='prompt-translation')
_lock = threading.RLock()
_running = set()
log = logging.getLogger(__name__)


def job_path(project, source):
    slot = bank.digest(project['id'] if project else 'common', source)
    return bank.root() / 'edits' / ('batch-' + slot + '.json')


def read_job(project, source):
    try:
        return json.loads(job_path(project, source).read_text('utf8'))
    except FileNotFoundError:
        return None


def write_job(project, source, job):
    path = job_path(project, source)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    bank.publish(path, json.dumps(job, ensure_ascii=False).encode())


def slots(project, source):
    result = {}
    for lang in LANGUAGES:
        entry = bank.read_index(project, lang).get('lines', {}).get(source)
        if not entry:
            return {}
        key = entry['id']
        result[lang] = (key, bank.edits(project, key))
    return result


def revision(items):
    if not items:
        return None
    return bank.digest([(lang, key, state.get('version')) for lang, (key, state) in items.items()])


def overview(project, source, korean):
    with _lock:
        job = read_job(project, source)
        if not job and not korean:
            return dict(batch=None)
        items = slots(project, source)
        info = dict(groupVersion=revision(items), batch=None,
                    pendingLanguages=[l for l, (_, s) in items.items() if s.get('draft')])
        if not job or not items or job['keys'] != {l:k for l,(k,_) in items.items()}:
            return info
        states = {}
        for lang, (_, state) in items.items():
            if (state.get('draft') or {}).get('batch') == job['id']:
                states[lang] = 'ready'
            elif (state.get('active') or {}).get('batch') == job['id']:
                states[lang] = 'applied'
            elif job['states'][lang] == 'working' and job['id'] not in _running:
                states[lang] = 'failed'  # interrupted before writing the draft
            else:
                states[lang] = job['states'][lang]
        info['batch'] = dict(id=job['id'], text=job['text'], states=states,
                             running=job['id'] in _running, created=job['created'])
        return info


def snapshot(project, source, key, lang):
    with _lock:
        return bank.edits(project, key), overview(project, source, lang == 'ko')


def _translate(text, project, lang):
    company = (project or {}).get('company')
    names = next((interpretation.NAMES.get(row[0]) for row in demo_shops.STORES if row[1] == company), None)
    if company == '측정미용실':
        names = 'Cheukjeong Hair Salon|チュクチョン美容室|测定美发店|測定髮廊|tiệm tóc Cheukjeong|ร้านทำผมชึกจอง'
    target = talk_calls.LANGUAGES[lang]
    marker = '[[SHOP_NAME]]'
    if not names or marker in text:
        return openai_voice.interpret(text, 'Korean', target)
    pattern = r'\s*'.join(map(re.escape, ''.join(company.split())))
    masked, count = re.subn(pattern, marker, text)
    if not count:
        return openai_voice.interpret(text, 'Korean', target)
    localized = openai_voice.interpret(masked, 'Korean', target, keep_store=True)
    if localized.count(marker) != count:
        raise ValueError('Store name missing from translation')
    return localized.replace(marker, names.split('|')[interpretation.LANGS.index(lang)])


def translate(text, project, lang):
    localized = _translate(text, project, lang)
    if lang == 'th':
        # Match the existing Thai phone scripts. Reading both polite endings or
        # a digital clock verbatim can make the spoken response ambiguous.
        localized = re.sub(r'ครับ\s*/\s*(ค่?ะ)', r'\1', localized)
        localized = re.sub(r'(ค่?ะ)\s*/\s*ครับ', r'\1', localized)
        localized = localized.replace('ค่ะ?', 'คะ?')

        def number(n):
            words = ('ศูนย์','หนึ่ง','สอง','สาม','สี่','ห้า','หก','เจ็ด','แปด','เก้า')
            tens, units = divmod(n, 10)
            if not tens:
                return words[units]
            prefix = {1:'', 2:'ยี่'}.get(tens, words[tens]) + 'สิบ'
            return prefix + {0:'', 1:'เอ็ด'}.get(units, words[units])

        def clock(match):
            hour, minute = map(int, match.groups())
            return number(hour) + 'นาฬิกา' + (number(minute) + 'นาที' if minute else '')

        localized = re.sub(r'(?<![0-9:])([01]?[0-9]|2[0-3]):([0-5][0-9])(?![0-9:])(?:\s*น\.)?',
                           clock, localized)
        localized = re.sub(r'(?<!\d)([01]?[0-9]|2[0-3])\s*นาฬิกา',
                           lambda m: number(int(m[1])) + 'นาฬิกา', localized)
    return localized


def _render(project, source, job, lang, version, actor):
    from phone.kat import prompt_editor as editor
    preview = None
    try:
        text = job['text']
        if lang != 'ko':
            text = translate(text, project, lang)
        preview = editor.generate(text, lang, actor)
        preview['batch'] = job['id']
        with _lock:
            key = job['keys'][lang]
            state = bank.edits(project, key)
            if state.get('version') != version:
                raise ValueError('draft conflict')
            previous = state.get('draft')
            state['draft'] = preview
            editor.save(project, source, key, state, actor, 'generate', previous, lang)
            preview = None
            # Current or pending tracks carry the batch id until individually removed.
            job['states'][lang] = 'removed'
    except Exception as exc:
        log.warning('Prompt translation failed (%s, %s)', lang, type(exc).__name__)
        with _lock:
            job['states'][lang] = 'failed'
    finally:
        with _lock:
            if 'working' not in job['states'].values():
                _running.discard(job['id'])
            write_job(project, source, job)
        if preview:
            (bank.root() / (preview['id'] + '.pcm')).unlink(missing_ok=True)


def start(data, actor, project, source):
    from phone.kat import prompt_editor as editor
    enabled = talk_calls.languages()
    if not all(lang in enabled for lang in LANGUAGES):
        raise HTTPException(409, '7개 언어를 모두 사용하도록 설정해야 합니다.')
    with _lock:
        info = overview(project, source, True)
        job = info['batch']
        if job and job['running']:
            raise HTTPException(409, '이 멘트의 음원을 이미 생성하고 있습니다.')
        items = slots(project, source)
        if not items:
            raise HTTPException(409, '모든 언어의 기준 음원이 준비된 후 다시 시도하세요.')
        if data['action'] == 'retry':
            if not job or data.get('batchId') != job['id']:
                raise HTTPException(409, '새로고침한 후 재시도하세요.')
            targets = [l for l,s in job['states'].items() if s == 'failed']
            if not targets:
                raise HTTPException(409, '다시 생성할 언어가 없습니다.')
            job = read_job(project, source)
        else:
            if data['language'] != 'ko' or data.get('groupVersion') != revision(items):
                raise HTTPException(409, '다른 언어에 변경사항이 있습니다. 새로고침 후 다시 확인하세요.')
            text = editor.validate_text(data.get('text'))
            targets = LANGUAGES
            job = dict(id=uuid4().hex, text=text, created=datetime.now(timezone.utc).isoformat(),
                       keys={l:k for l,(k,_) in items.items()}, states={})
        if len(_running) >= 4:
            raise HTTPException(429, '다른 음원을 생성 중입니다. 잠시 후 다시 시도하세요.')
        job['states'].update({l:'working' for l in targets})
        write_job(project, source, job)
        _running.add(job['id'])
        for lang in targets:
            _pool.submit(_render, project, source, job, lang, items[lang][1].get('version'), actor)


def busy(project, source):
    with _lock:
        job = read_job(project, source)
        return bool(job and job['id'] in _running)
