"""Review queue on the phone server. Only a signed approval can cross environments."""
import base64
import copy
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from cryptography.exceptions import InvalidSignature
from fastapi import HTTPException

from core.consultation import quality_release as engine

LOCK = threading.Lock()


def check(ok, detail, status=409):
    if not ok:
        raise HTTPException(status, detail)


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def write(path, value):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(engine.canonical(value))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def text(value, size):
    check(isinstance(value, str) and value.isprintable() and 0 < len(value.strip()) <= size,
          f'빈 값이나 줄바꿈 없이 {size}자 이내로 입력하세요.', 422)
    return value.strip()


def normalize(body):
    from admin.policies.policy_speech import clean
    rules = body.get('rules')
    cases = body.get('cases')
    check(isinstance(rules, dict) and isinstance(cases, list), '검증 항목을 확인하세요.', 422)
    terms, answers = rules.get('terms'), rules.get('answers')
    check(isinstance(terms, list) and isinstance(answers, list)
          and len(terms) <= 40 and len(answers) <= 20 and len(cases) <= 10
          and (terms or answers) and (cases or answers),
          '용어 40개, 답변 20개, 회귀 질문 10개까지 가능합니다. 용어만 변경할 때는 회귀 질문이 필요합니다.', 422)
    words, entries, tests = [], [], []
    for term in terms:
        word = clean(text(term, 14))
        check(word and word == term, '엔진에 등록 가능한 한글 전문용어만 선택하세요. (2~14자)', 422)
        if term not in words:
            words.append(term)
    seen = set()
    for item in answers + cases:
        check(isinstance(item, dict), '질문 형식을 확인하세요.', 422)
        question = text(item.get('question'), 120)
        key = engine.normalize(question)
        check(len(key) >= 2, '질문을 두 글자 이상 입력하세요.', 422)
        if len(entries) < len(answers):
            check(key not in seen, '중복된 질문을 제거하세요.', 422)
            seen.add(key)
            entries.append(dict(question=question, answer=text(item.get('answer'), 200)))
        else:
            tests.append(dict(question=question, expected=text(item.get('expected'), 200)))
    return dict(terms=words, answers=entries), tests


def targets():
    from admin.policies import policy_center
    from phone.inbound import service_codes
    projects = {p['id']: p for p in policy_center.projects() if p['active'] and p['published']}
    rows = []
    for item in service_codes.listing():
        p = projects.get(item['project'])
        if p and item['handler'] == 'local':
            rows.append(dict(service=item['code'], project=p['id'], revision=p['revision'],
                             sector=p['category'], binding=engine.binding(p)))
    return rows


def resolve(data):
    target = next((t for t in targets() if t['service'] == data.get('service')), None)
    check(target and target['sector'] == data.get('sector'), '서비스 코드와 적용 중인 매장·업종을 확인하세요.')
    return target


def simulate_turn(call, question, naver):
    from phone.inbound import inbound_phone as phone
    heard = re.sub(r'[^가-힣0-9%]', '', question) if naver else question
    turn = {}
    answer = phone.respond(call, b'', turn, heard=heard)
    reason = phone.handoff.decision(turn['text'], answer, call, 0 if heard else 1)
    if reason:
        return ('지금은 담당자와 바로 연결할 수 없습니다. 상담 내용을 확인 요청으로 남기겠습니다.',
                '담당자 확인 · ' + reason)
    return answer, call.plan


def evaluate(payload):
    """Use the actual inbound text turn, with no booking adapter, media or external call."""
    from phone.kat import kat_phone
    naver = kat_phone.cloud()
    template = kat_phone.project(payload['project'])
    check(template.p['revision'] == payload['revision'], '매장 정책이 변경되었습니다. 다시 검증하세요.')
    candidate = copy.deepcopy(template)
    engine.attach(candidate, payload)
    check(set(payload['rules']['terms']) <= set(candidate.boosted) & set(candidate.speech),
          '전문용어를 음성 인식기에 전달할 수 없습니다.')
    results = []
    for row in payload['rules']['answers'] + payload['cases']:
        q = row['question']
        before, _ = simulate_turn(copy.deepcopy(template), q, naver)
        after, plan = simulate_turn(copy.deepcopy(candidate), q, naver)
        if 'answer' in row:
            ok = after == row['answer'] and plan == '품질 고정 답변'
        else:
            ok = row['expected'] in after
        results.append(dict(question=q, expected=row.get('answer', row.get('expected')),
                            before=before, after=after, plan=plan, passed=ok))
    return results, template.quality_version


class Registry:
    def __init__(self, root, dev, signer=None, trust=None):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.dev, self.signer, self.trust = dev, signer, trust
        self.mode = 'dev' if dev else 'prod'

    @contextmanager
    def locked(self):
        with LOCK, (self.root / '.lock').open('a') as lock:
            if os.name == 'posix':
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def path(self, pid):
        return self.root / f'project-{int(pid)}.json'

    def ledger(self, pid):
        state = engine.read(self.path(pid), dict(mode=self.mode, current=None, previous=None, last=0, events=[]))
        check(state['mode'] == self.mode, '개발과 운영 데이터 경로를 분리하세요.')
        return state

    def active(self, pid):
        current = self.ledger(pid)['current']
        if current:
            return current['bundle']['payload'] if self.dev else self.verify(current['bundle'])

    def version_path(self, uid):
        check(self.dev and isinstance(uid, str) and uid.isascii() and uid.isdigit() and len(uid) == 19,
              '개발 버전을 찾을 수 없습니다.', 404)
        return self.root / f'version-{uid}.json'

    def version(self, uid):
        row = engine.read(self.version_path(uid))
        check(row is not None, '버전을 찾을 수 없습니다.', 404)
        return row

    def state(self):
        projects, rows = {}, []
        available = targets()
        for t in available:
            pid = t['project']
            active = self.active(pid)
            state = self.ledger(pid)
            projects[pid] = dict(active=active, events=state['events'][-20:][::-1],
                                 stale=bool(active and (state['current']['revision'] != t['revision']
                                                        or active['binding'] != t['binding'])))
        if self.dev:
            for path in sorted(self.root.glob('version-*.json'), reverse=True)[:30]:
                row = engine.read(path)
                row.pop('signature', None)
                rows.append(row)
        return dict(mode=self.mode, targets=available, projects=projects, versions=rows,
                    ready=bool(self.signer if self.dev else self.trust))

    def stage(self, body, actor):
        check(self.dev, '개발 환경에서만 검증할 수 있습니다.', 403)
        rules, cases = normalize(body)
        target = resolve(body)
        with self.locked():
            row = dict(target, id=str(time.time_ns()), schema=engine.SCHEMA, created=now(), author=actor,
                       note=text(body.get('note'), 100), rules=rules, cases=cases, status='pending')
            results, base = evaluate(row)
            check(resolve(row) == target, '대상 매장이 변경되었습니다.')
            row.update(results=results, base=base, passed=all(r['passed'] for r in results))
            if not row['passed']:
                row['status'] = 'failed'
            write(self.version_path(row['id']), row)
            return row

    def recheck(self, row):
        target = resolve(row)
        check(row['passed'] and row['status'] in ('pending', 'approved'), '검증 통과 버전만 가능합니다.')
        check(all(row[k] == v for k, v in target.items()), '대상 매장이나 정책이 변경되었습니다. 다시 검증하세요.')
        results, base = evaluate(row)
        check(base in (row['base'], row['id']) and all(r['passed'] for r in results),
              '적용 중인 버전이나 검증 결과가 변경되었습니다. 다시 검증하세요.')

    def review(self, uid, actor, approve):
        with self.locked():
            row = self.version(uid)
            check(row['status'] == 'pending', '승인 대기 버전만 심사할 수 있습니다.')
            if approve:
                self.recheck(row)
                check(self.signer, '개발 서명 키를 설정하세요.', 503)
            row.update(approved=approve, reviewer=actor, reviewed=now(),
                       status='approved' if approve else 'rejected')
            if approve:
                signature = self.signer.sign(engine.canonical(self.payload(row)))
                row['signature'] = base64.b64encode(signature).decode()
            elif (self.active(row['project']) or {}).get('id') == uid:
                self.restore(row['project'], uid, actor)
            write(self.version_path(uid), row)

    @staticmethod
    def payload(row):
        # Do not ship traces, draft history, or the validation engine's existing answers.
        return {k: row[k] for k in ('schema', 'id', 'service', 'binding', 'sector', 'note', 'rules',
                                    'cases', 'passed', 'approved', 'reviewer', 'reviewed')}

    def export(self, uid):
        row = self.version(uid)
        check(row['status'] == 'approved' and row.get('signature'), '승인된 버전만 내보낼 수 있습니다.')
        bundle = dict(payload=self.payload(row), signature=row['signature'])
        check(self.signer, '서명 키가 없습니다.', 503)
        self.verify(bundle)
        return bundle

    def verify(self, bundle):
        trust = self.signer.public_key() if self.dev else self.trust
        check(trust, '운영 서버의 신뢰 공개 키를 설정하세요.', 503)
        try:
            return engine.verified(bundle, trust)
        except (KeyError, ValueError, TypeError, InvalidSignature):
            raise HTTPException(403, '승인 서명이나 버전 형식이 올바르지 않습니다.') from None

    def record(self, pid, state, current, actor, action):
        uid = current['bundle']['payload']['id'] if current else ''
        old = state['current']
        state['events'].append(dict(at=now(), actor=actor, action=action, id=uid,
                                    previous=old['bundle']['payload']['id'] if old else ''))
        state.update(current=current, previous=old if action != 'rollback' else None)
        write(self.path(pid), state)

    def activate(self, uid, actor):
        with self.locked():
            row = self.version(uid)
            self.recheck(row)
            pid = row['project']
            check((self.active(pid) or {}).get('id') != uid, '이미 적용된 버전입니다.')
            current = dict(revision=row['revision'], bundle=dict(payload=row))
            self.record(pid, self.ledger(pid), current, actor, 'activate')

    def import_version(self, bundle, actor):
        check(not self.dev, '운영 환경에서만 가져올 수 있습니다.', 403)
        with self.locked():
            row = self.verify(bundle)
            target = resolve(row)
            pid = target['project']
            state = self.ledger(pid)
            check(target['binding'] == row['binding'], '승인 매장과 운영 매장이 다릅니다.')
            check(int(row['id']) > state['last'], '이미 적용했거나 이전 버전입니다.')
            results, _ = evaluate(dict(row, **target))
            check(all(r['passed'] for r in results) and resolve(row) == target, '운영 정책 재검증 실패')
            state['last'] = int(row['id'])
            current = dict(revision=target['revision'], bundle=bundle)
            self.record(pid, state, current, actor, 'import')

    def restore(self, pid, uid, actor):
        state = self.ledger(pid)
        check(uid and (self.active(pid) or {}).get('id') == uid, '현재 적용 버전을 다시 확인하세요.')
        previous = state['previous']
        if previous:
            bundle = previous['bundle']
            row = bundle['payload'] if self.dev else self.verify(bundle)
            if self.dev and self.version(row['id'])['status'] == 'rejected':
                previous = None
            elif not any(t['project'] == pid and t['binding'] == row['binding']
                         and t['revision'] == previous['revision'] and t['service'] == row['service']
                         for t in targets()):
                previous = None
        self.record(pid, state, previous, actor, 'rollback')

    def rollback(self, pid, uid, actor):
        with self.locked():
            self.restore(pid, uid, actor)
