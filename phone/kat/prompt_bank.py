"""Pre-register the finite KAT script, never customer utterances or ad-hoc answers.

Each index is published atomically after its clips are complete. Copies of the same
line share one immutable 8 kHz mono PCM file. The call path only reads these files.
"""
import hashlib
import json
import os
from functools import lru_cache
from tempfile import NamedTemporaryFile

from phone.inbound import demo_shops, inbound_phone as phone
from phone.kat import interpretation as tr, kat_gate


def enabled():
    return os.getenv('CALLHARU_PREPARED_AUDIO') == '1'


def root():
    return kat_gate.cache() / 'registered'


def digest(*args):
    return hashlib.sha256(json.dumps(args, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def voice(language):
    if language == 'ko':
        return ('naver', os.getenv('CG_KAT_SPEAKER', 'nara'))
    return (os.getenv('CG_OPENAI_TTS', 'gpt-4o-mini-tts'), os.getenv('CG_OPENAI_VOICE', 'coral'),
            os.getenv('CG_OPENAI_TRANSLATION_MODEL', 'gpt-4o-mini'))


def clip_id(language, text, project):
    # Include the exact curated translation for a localized greeting or system prompt.
    label = ''
    if language != 'ko':
        idx = tr.LANGS.index(language)
        if text in tr.NOTICES:
            label = tr.NOTICES[text][idx]
        elif override := tr.reviewed(text, language, project):
            label = override
        elif tr.source(text) != text:
            label = tr.source(text)
        elif project and text == project.get('greeting'):
            code = project.get('projectName', '').removeprefix(demo_shops.PREFIX)
            name = tr.NAMES.get(code)
            label = (tr.INTRO[idx], name, project.get('company'))
    return digest('pcm8-v1', language, voice(language), text, label)


def parts(text, project):
    greeting = (project or {}).get('greeting')
    for kind in (phone.RECORDED, phone.WRITTEN):
        if greeting is not None and text == f'{greeting} {kind} {phone.NOTICE}':
            return tuple(filter(None, (greeting, kind, phone.NOTICE)))
    return (text,)

def index_path(project, language):
    if language not in ('ko', *tr.LANGS):
        raise ValueError('Invalid language')
    scope = int(project['id']) if project else 'common'
    # Let a staged release prepare its new scripts before switching the running service.
    return root() / f'v2-{scope}-{language}.json'


def registered(pid):
    return enabled() and index_path({'id': pid}, 'ko').is_file()


def read_index(project, language):
    try:
        return json.loads(index_path(project, language).read_text('utf8'))
    except (OSError, ValueError):
        return {}


def fixed(project, text):
    if not enabled():
        return False
    return (text in common() or text == project.get('greeting') or
            text in read_index(project, 'ko').get('lines', {}))


def edit_path(project, key):
    # Identical base clips may be shared, edits are private to the owner and language.
    slot = digest(project['id'] if project else 'common', key)
    return root() / 'edits' / (slot + '.json')


def edits(project, key):
    try:
        return json.loads(edit_path(project, key).read_text('utf8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise tr.SpeechUnavailable('Cannot read prompt revision') from exc


def read_pcm(entry):
    try:
        data = (root() / (entry['id'] + '.pcm')).read_bytes()
    except OSError as exc:
        raise tr.SpeechUnavailable('Missing audio') from exc
    if len(data) != entry['size'] or not data or len(data) % 2:
        raise tr.SpeechUnavailable('Invalid audio')
    return data


def playback(text, language, project=None):
    if not enabled():
        return None
    segments = parts(text, project)
    pcm = []
    for line in segments:
        scope = None if line in common() else project
        entries = read_index(scope, language).get('lines', {})
        entry = entries.get(line)
        if not entry:
            if scope and entries and line != scope.get('greeting') and len(segments) == 1:
                return None  # free-form response
            raise tr.SpeechUnavailable('Missing registered line')
        key = clip_id(language, line, scope)
        if key != entry['id']:
            raise tr.SpeechUnavailable('Stale voice')
        pcm.append(read_pcm(edits(scope, key).get('active') or entry))
    return bytes(1600).join(pcm)


def stamp(call):
    p = call.p
    return digest(p['revision'], p['greeting'], p['profile'], p.get('company'), p.get('projectName'),
                  p.get('design'), getattr(call, 'quality_answers', {}))


def ready(call, language):
    for project in (None, call.p):
        index = read_index(project, language)
        lines = index.get('lines', {})
        expected = stamp(call) if project else digest(sorted(common()))
        if index.get('version') != expected or not lines:
            return False
        for text, entry in lines.items():
            key = clip_id(language, text, project)
            if entry['id'] != key:
                return False
            active = edits(project, key).get('active') or entry
            if size(active['id']) != active['size']:
                return False
    return True


def size(key):
    try:
        n = (root() / (key + '.pcm')).stat().st_size
        return n if n > 0 and n % 2 == 0 else 0
    except OSError:
        return 0


def publish(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


@lru_cache(maxsize=1)
def common():
    from phone.store_booking_bridge import PROMPTS
    from core.policies.answer_design import CHECKS
    from voice.languages.voice_numbers import RETRY_PROMPTS, RETRY_FAILED, RETRY_OTHER
    return set(kat_gate.TEXT.values()) | set(tr.NOTICES) | set(PROMPTS.values()) | {
        phone.TRANSFER, phone.PAYMENT_QUESTION, '네, 말씀해 주세요.',
        *RETRY_PROMPTS.values(), RETRY_OTHER, RETRY_FAILED,
        *(check[3] for check in CHECKS.values()),
    }


def store_lines(call):
    """Exercise the same approved policy and handoff logic as the phone, with no booking session."""
    from copy import deepcopy
    from service.quality_release import simulate_turn
    p = call.p
    lines = {p['greeting'], p['profile'].get('closing')}
    lines.update(call.quality_answers.values())
    if demo_shops.development() and any(p.get('projectName') == demo_shops.PREFIX + code
                                        and p['category'] == category and p['company'] == name
                                        for code, name, category, *_ in demo_shops.STORES):
        questions = demo_shops.questions(p['category'])
    else:
        questions = set()
        # A short published FAQ can produce both a clarification and a final
        # answer. Exercise both the heading and the policy wording. Do not
        # export arbitrary documents, transcripts or booking fields.
        for ref in call.refs:
            heading, sep, body = ref['text'].partition(' · ')
            if sep and body.strip() and len(heading) <= 30 and len(ref['text']) <= 180:
                questions.update((heading, body, heading + ' ' + body, heading + ' ' + body.split()[0]))
        if p['category'] == '미용실':
            questions.update(('펌 비용', '예약 취소', '카드 결제', '일요일 쉬나요', '주차장 위치', '오시는 길'))
    for question in sorted(questions):
        answer, _ = simulate_turn(deepcopy(call), question, True)
        lines.add(answer)
    return {s for s in lines if s and s.strip()} - common()


def catalog():
    from phone.inbound import talk_calls
    from phone.kat import kat_phone
    yield None, common(), digest(sorted(common()))
    for pid in sorted({s['project'] for s in talk_calls.directory().values()}):
        call = kat_phone.project(pid)
        yield call.p, store_lines(call), stamp(call)


def render(job):
    import time
    from phone.kat import kat_phone
    from voice.providers import openai_voice
    key, text, language, project = job
    path = root() / (key + '.pcm')
    meta = path.with_suffix('.txt')
    if size(key) and meta.is_file():
        return True
    for attempt in range(4):
        try:
            if language == 'ko':
                translated = text
                audio = kat_phone.announce(text)
            else:
                translated = tr.localized(text, language, project)[0]
                audio = openai_voice.speak(translated, language=language)
            if not audio or len(audio) % 2:
                raise ValueError('Invalid audio')
            publish(meta, translated.encode())
            publish(path, audio)
            return True
        except tr.PROVIDER_ERRORS as exc:
            if attempt == 3:
                print('Speech registration failed', language, key[:12], type(exc).__name__,
                      getattr(exc, 'code', ''), flush=True)
                return False
            time.sleep(2 ** (attempt + 1))


def prepare(build=False, verbose=False):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from phone.inbound import talk_calls
    locales = talk_calls.languages()
    jobs, indexes = {}, {}
    for project, lines, version in catalog():
        for lang in locales:
            entries = {}
            for text in sorted(lines):
                key = clip_id(lang, text, project)
                entries[text] = {'id': key}
                jobs[key] = (key, text, lang, project)
            indexes[index_path(project, lang)] = dict(lines=entries, version=version)
    pending = [job for key, job in jobs.items() if not size(key)]
    if verbose or pending:
        print('languages', locales, 'stores', len(indexes)//len(locales)-1, 'distinct clips',
              len(jobs), 'missing', len(pending), flush=True)
    if build and pending:
        root().mkdir(parents=True, exist_ok=True, mode=0o700)
        with ThreadPoolExecutor(max_workers=6) as pool:
            for i, future in enumerate(as_completed([pool.submit(render, job) for job in pending]), 1):
                future.result()
                if verbose and i % 50 == 0:
                    print('rendered', i, '/', len(pending), flush=True)
    complete = 0
    for path, index in indexes.items():
        for entry in index['lines'].values():
            entry['size'] = size(entry['id'])
        if not all(e['size'] for e in index['lines'].values()):
            continue
        payload = json.dumps(index, ensure_ascii=False).encode()
        if not path.exists() or path.read_bytes() != payload:
            if not build:
                continue
            publish(path, payload)
        complete += 1
    if verbose:
        print('indexes ready', complete, '/', len(indexes), flush=True)
    return complete == len(indexes)


def refresh(verbose=False):
    """Serialize builders sharing the same Linux phone volume."""
    import fcntl
    root().mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root() / 'build.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        return prepare(build=True, verbose=verbose)


def install(app):
    import asyncio
    from contextlib import suppress
    import logging
    log = logging.getLogger(__name__)

    async def watch():
        while True:
            try:
                if await asyncio.to_thread(refresh) is False:
                    log.warning('Some TALK prompts are not ready')
            except Exception as exc:
                log.error('TALK prompt refresh failed (%s)', type(exc).__name__)
            await asyncio.sleep(120)

    async def start():
        app.state.prompt_refresh = asyncio.create_task(watch())

    async def stop():
        app.state.prompt_refresh.cancel()
        with suppress(asyncio.CancelledError):
            await app.state.prompt_refresh

    app.router.add_event_handler('startup', start)
    app.router.add_event_handler('shutdown', stop)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--build', action='store_true')
    args = parser.parse_args()
    result = refresh(verbose=True) if args.build and os.name == 'posix' else prepare(args.build, verbose=True)
    raise SystemExit(0 if result else 1)
