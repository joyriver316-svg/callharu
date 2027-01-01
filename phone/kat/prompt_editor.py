"""Dev-only editing of an existing, scoped phone prompt via the private quality socket."""
import base64
from datetime import datetime, timezone
import io
import json
from uuid import uuid4
import wave

from fastapi import HTTPException

from phone.inbound import demo_shops, inbound_phone as phone, talk_calls
from phone.kat import interpretation, kat_gate, prompt_bank as bank, prompt_batch
from phone.store_booking_bridge import PROMPTS


def check(ok, message, status=422):
    if not ok:
        raise HTTPException(status, message)


def category(source, project):
    if project:
        if source == project.get('greeting'):
            return '매장 인사말'
        if source == project.get('profile', {}).get('closing'):
            return '마무리 인사'
        if source in project.get('answers', ()):
            return '품질 고정 답변'
        return '매장 안내'
    if source in (phone.NOTICE, phone.RECORDED, phone.WRITTEN):
        return '통화 고지'
    if source in kat_gate.TEXT.values():
        return '전화 연결'
    if source in PROMPTS.values():
        return '예약 안내'
    if source in (phone.DEFER, phone.TRANSFER):
        return '직원 연결'
    if source == interpretation.UNAVAILABLE:
        return '장애 안내'
    return '질문·재확인'


def describe(project, source, entry, lang):
    state, batch = prompt_batch.snapshot(project, source, entry['id'], lang)
    active, draft = state.get('active'), state.get('draft')
    original = (bank.root() / (entry['id'] + '.txt')).read_text('utf8')
    return dict(line=bank.digest(project['id'] if project else 'common', entry['id']),
                version=state.get('version', entry['id']), category=category(source, project),
                source=source, original=original, text=active['text'] if active else original,
                seconds=round((active or entry)['size']/16000, 1), custom=bool(active),
                applied=active and active['created'],
                draft=draft and dict(text=draft['text'], seconds=round(draft['size']/16000, 1),
                                     created=draft['created'], batch=draft.get('batch')), **batch)


def listen(track):
    out = io.BytesIO()
    with wave.open(out, 'wb') as wav:
        wav.setparams((1, 2, 8000, 0, 'NONE', 'NONE'))
        wav.writeframes(bank.read_pcm(track))
    return {'wav': base64.b64encode(out.getvalue()).decode('ascii')}


def validate_text(text):
    check(isinstance(text, str) and 0 < len(text.strip()) <= 500 and '\x00' not in text,
          '해당 언어의 문구를 1자 이상 500자 이내로 입력하세요.')
    return text.strip()


def generate(text, lang, actor):
    from phone.kat import kat_phone
    from voice.providers import openai_voice
    text = validate_text(text)
    try:
        pcm = kat_phone.announce(text) if lang == 'ko' else openai_voice.speak(text, language=lang)
    except interpretation.PROVIDER_ERRORS:
        raise HTTPException(502, '음원 생성에 실패했습니다. 기존 음원은 그대로 유지됩니다.') from None
    check(pcm and not len(pcm) % 2 and len(pcm) <= 16000 * 180,
          '생성된 음원이 비어 있거나 3분을 초과합니다. 문구를 확인하세요.', 502)
    key = 'edit-' + uuid4().hex
    bank.publish(bank.root() / (key + '.pcm'), pcm)
    return dict(id=key, text=text, size=len(pcm), actor=actor, created=datetime.now(timezone.utc).isoformat())


def execute(data, actor):
    check(demo_shops.development() and bank.enabled() and actor == 'admin',
          '개발 품질센터 관리자만 고정 멘트를 관리할 수 있습니다.', 403)
    check(isinstance(data, dict), '요청 형식이 잘못되었습니다.')
    action, scope, lang = data.get('action'), data.get('scope'), data.get('language')
    shops = talk_calls.directory()
    languages = talk_calls.languages()
    check(isinstance(scope, str) and (scope == 'common' or scope in shops), '매장을 다시 선택하세요.')
    check(lang in languages, '지원하는 언어를 선택하세요.')
    project = None
    if scope != 'common':
        project = dict(id=shops[scope]['project'])
        from phone.kat import kat_phone
        call = kat_phone.project(project['id'])
        project.update(greeting=call.p['greeting'], profile=call.p['profile'], company=call.p.get('company'),
                       answers=tuple(call.quality_answers.values()))
    entries = bank.read_index(project, lang).get('lines', {})
    check(entries, '이 언어의 음원을 준비 중입니다. 잠시 후 새로고침하세요.', 503)
    if action == 'list':
        rows = [describe(project, s, e, lang) for s, e in entries.items()]
        rows.sort(key=lambda r: (r['category'] not in ('매장 인사말', '통화 고지'), r['category'], r['source']))
        return dict(rows=rows, languages=languages,
                    shops=[dict(code=c, name=v['name']) for c,v in sorted(shops.items())])

    # No client-supplied file names, arbitrary projects or new phone triggers.
    match = next(((s, e) for s, e in entries.items()
                  if bank.digest(project['id'] if project else 'common', e['id']) == data.get('line')), None)
    check(match, '원문이 변경되었거나 존재하지 않습니다. 목록을 새로고침하세요.', 409)
    source, entry = match
    key = entry['id']
    if action == 'progress':
        return describe(project, source, entry, lang)
    if action != 'listen':
        check(not prompt_batch.busy(project, source), '일괄 생성을 마친 뒤 다시 시도하세요.', 409)
    state = bank.edits(project, key)
    check(state.get('version', key) == data.get('version'), '다른 수정이 있습니다. 목록을 새로고침하세요.', 409)
    active, draft = state.get('active'), state.get('draft')
    if action == 'listen':
        tracks = {'current': active or entry, 'original': entry, 'draft': draft}
        track = data.get('track')
        check(isinstance(track, str) and tracks.get(track), '들을 음원을 선택하세요.')
        return listen(tracks[track])
    if action in ('batch', 'retry'):
        prompt_batch.start(data, actor, project, source)
        return describe(project, source, entry, lang)
    batch = prompt_batch.overview(project, source, False)['batch']
    if action == 'generate':
        if lang == 'ko' and all(l in languages for l in prompt_batch.LANGUAGES):
            current = (draft or active or {}).get('text', source)
            check(validate_text(data.get('text')) == current,
                  '한국어 문구를 변경한 경우 7개 언어 음원 생성을 선택하세요.')
        state['draft'] = generate(data.get('text'), lang, actor)
        if batch and (lang != 'ko' or batch['text'] == state['draft']['text']):
            state['draft']['batch'] = batch['id']
    elif action == 'apply':
        check(draft, '먼저 음원을 생성하세요.', 409)
        if batch or draft.get('batch'):
            check(batch and draft.get('batch') == batch['id'], '최신 한국어 문구로 다시 생성하세요.', 409)
            check(data.get('reviewed') == state['version'], '선택한 언어의 문구와 음원을 확인하세요.', 409)
        bank.read_pcm(draft)
        state.update(active=dict(draft, created=datetime.now(timezone.utc).isoformat()), draft=None)
    elif action == 'discard':
        check(draft, '삭제할 수정본이 없습니다.', 409)
        state['draft'] = None
    elif action == 'restore':
        check(active and not draft, '수정본을 먼저 정리하고 기본 음원을 복원하세요.', 409)
        bank.read_pcm(entry)
        state['active'] = None
    else:
        raise HTTPException(422, '지원하지 않는 작업입니다.')
    save(project, source, key, state, actor, action, draft, lang)
    return describe(project, source, entry, lang)


def save(project, source, key, state, actor, action, draft, lang):
    check(bank.read_index(project, lang).get('lines', {}).get(source, {}).get('id') == key,
          '생성 중 원문이 바뀌었습니다. 목록을 새로고침하세요.', 409)
    state.update(version=uuid4().hex, actor=actor, action=action, updated=datetime.now(timezone.utc).isoformat())
    path = bank.edit_path(project, key)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    bank.publish(path, json.dumps(state, ensure_ascii=False).encode())
    if draft and action in ('generate', 'discard'):
        # An unused old preview must not invalidate the newly committed audio.
        from contextlib import suppress
        with suppress(OSError):
            (bank.root() / (draft['id'] + '.pcm')).unlink(missing_ok=True)
