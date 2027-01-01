"""화면 확인용 목업. DB·음성 모델에 연결하지 않는다. .env.sms 를 채우면 인증 문자만 실제로 보낸다.

화면 파일은 app/, admin/ 의 것을 그대로 쓰고 응답은 data.json 의 예시 데이터로 만든다.
가입한 계정과 홈에 저장한 매장 내용만 data/mockup-accounts-<포트>.json 에 남고, 나머지는 다시 시작하면 처음 상태로 돌아간다.

    python labs/mockup/server.py            http://127.0.0.1:8030/app
    python labs/mockup/server.py 8043 --preview  고객 ↔ 점주 체험 (메모리 전용, 문자 발송 불가)
"""
from contextlib import nullcontext
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import hashlib
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sms
import reports

sys.path += [str(Path(__file__).resolve().parents[2] / 'scripts/start/local'), str(Path(__file__).resolve().parents[2])]
import local_materials
import dev_outbound

ROOT = Path(__file__).resolve().parents[2]
KST = timezone(timedelta(hours=9))
BADGE = ('<div style="position:fixed;left:12px;bottom:12px;z-index:9999;padding:5px 11px;border-radius:99px;'
         'background:#1b2b4b;color:#fff;font-size:12px;opacity:.88;pointer-events:none">목업 · 예시 데이터</div>')
OFFLINE = '목업에서는 음성을 지원하지 않습니다.'
NEXT = {'confirm':'confirmed', 'confirm_external':'confirmed', 'cancel':'cancelled', 'decline':'declined',
        'complete':'completed', 'no_show':'no_show'}
TASK = {'approve':'승인', 'cancel':'취소', 'finish':'완료', 'move':'대기'}
lock = threading.Lock()


Problem = sms.Problem


def moved(value, days):
    """Shift every recorded date so that the examples stay around today."""
    if isinstance(value, dict):
        return {k: moved(v, days) for k, v in value.items()}
    if isinstance(value, list):
        return [moved(v, days) for v in value]
    if type(value) is int and 1_780_000_000 < value < 1_820_000_000:
        return value + days * 86400
    if isinstance(value, str) and re.match(r'20\d\d-\d\d-\d\d', value):
        return (date.fromisoformat(value[:10]) + timedelta(days=days)).isoformat() + value[10:]
    return value


def load():
    raw = json.loads((ROOT / 'labs/mockup/data.json').read_text('utf8'))
    days = (datetime.now(KST).date() - date.fromisoformat(raw['recorded'])).days
    return moved(raw, days)


state = load()
saved = state['responses']
bookings = state['bookings']
SAMPLE = deepcopy(bookings[0])


blocks = []
EXTRA = {'미용실': '긴 머리', '네일아트': '젤 제거', '병원': '초진'}
# Examples per industry: template, extra option, staff, items (name, price, minutes), questions from callers.
SHOPS = {
    '미용실': ('미용실', '긴 머리', ['하늘 디자이너', '봄 디자이너'], [('커트', 25000, 45), ('펌', 90000, 120), ('염색', 80000, 90)],
            ['두피가 예민한데 염색해도 되나요?', '결혼식 단체 메이크업도 가능한가요?']),
    '네일아트': ('네일아트', '젤 제거', ['하늘 네일리스트', '봄 네일리스트'], [('젤 네일', 50000, 60), ('기본 케어', 20000, 40), ('이달의 아트', 70000, 90)],
             ['사진을 가져가면 똑같이 해 주나요?', '친구랑 둘이 동시에 받을 수 있나요?']),
    '음식점': ('음식점', '', ['2인 테이블', '4인 테이블', '6인 테이블'], [('기본 식사', 0, 60)],
            ['돌잔치로 30명 예약할 수 있나요?', '견과류를 빼 주실 수 있나요?']),
    '병원': ('병원', '초진', ['김 원장', '이 원장'], [('일반 진료', 0, 15), ('검사', 0, 30)],
           ['보험 청구 서류를 팩스로 받을 수 있나요?', '지난번 검사 결과가 나왔나요?']),
    '학원': ('일반', '', ['수학 선생님', '영어 선생님'], [('등록 상담', 0, 30), ('레벨 테스트', 0, 60), ('체험 수업', 0, 60)],
           ['형제 할인이 되나요?', '방학 특강 시간표를 보내 주세요.']),
    '여행사': ('일반', '', ['국내 담당', '해외 담당'], [('국내여행 상담', 0, 30), ('해외여행 상담', 0, 40), ('단체여행 상담', 0, 60)],
            ['출발일을 일주일 미룰 수 있나요?', '여권 유효기간이 5개월 남았는데 괜찮나요?']),
    '숙박업': ('일반', '', ['101호', '201호', '가족실'], [('스탠다드 입실', 90000, 30), ('디럭스 입실', 130000, 30), ('가족실 입실', 180000, 30)],
            ['생일 파티 장식을 해도 되나요?', '하루 더 연장할 수 있나요?']),
    '주차장': ('일반', '', ['관리실', '정산 담당'], [('정기권 신청', 120000, 20), ('요금 문의', 0, 20), ('시설 점검', 0, 30)],
            ['차단기가 안 열려요. 사람을 불러 주세요.', '주차 요금이 두 번 결제됐어요.']),
    'CS 콜센터': ('일반', '', ['상담원 1', '상담원 2'], [('배송 문의', 0, 15), ('교환·환불', 0, 20), ('고장 접수', 0, 30)],
              ['환불 금액이 다르게 들어왔어요.', '주문하지 않은 상품이 왔어요.'])}


def seed(sector):
    """Refill the booking and customer request examples for an industry."""
    template, extra, people, items, questions = SHOPS[sector]
    config = saved['GET /api/store-booking/config']
    policy = config['policy']
    hours = policy['hours']
    services = [dict(id=f's{i}', name=n, price=p, durationMin=m, cleanupMin=0) for i, (n, p, m) in enumerate(items)]
    staff = [dict(id=f'p{i}', name=n, seats=int(n[0]) if sector == '음식점' else 1, units=2 if n == '2인 테이블' else 1,
                  hours=hours, serviceIds=[s['id'] for s in services]) for i, n in enumerate(people)]
    policy.update(template=template, services=services, staff=staff, extraMin=20 if extra else 0)
    config['suggested'] = template
    base = SAMPLE
    bookings.clear()
    blocks.clear()
    now = int(time.time())
    midnight = int(datetime.combine(datetime.now(KST).date(), datetime.min.time(), KST).timestamp())
    plan = [(0, 10, 0), (0, 13, 0), (0, 15, 0), (0, 18, 0), (1, 11, 1), (1, 14, 1), (1, 16, 0), (2, 13, 1), (2, 17, 0)]
    options = {'미용실': ['기본', '긴 머리'], '네일아트': ['제거 없음', '젤 제거'], '음식점': ['일반', '유아 의자'], '병원': ['재진', '초진']}
    for n, (day, hour, waiting) in enumerate(plan):
        service, person = services[n % len(services)], staff[n % len(staff)]
        option = options.get(template, [None])[n % 3 == 1 and template in options]
        plus = policy['extraMin'] if option and option == extra else 0
        start = midnight + day * 86400 + hour * 3600
        end = start + (service['durationMin'] + plus) * 60
        bookings.append(dict(deepcopy(base), id=n + 1, version=1, startAt=start, endAt=end, busyUntil=end,
            status='requested' if waiting else 'completed' if end < now else 'confirmed', source='web' if n % 2 else 'phone',
            createdAt=now - (3000 if n == 4 else 600), updatedAt=now, longWait=n == 4, change=None,
            staffId=person['id'], serviceId=service['id'], customerName='김이박최정강조윤장'[n] + '**', phone=f'***-****-20{n:02d}',
            snapshot=dict(service, staffName=person['name'], partySize=min(2 + n % 3, person['seats']) if template == '음식점' else None,
                          option=option, extraMin=plus, template=template)))
    saved['GET /api/service']['pending'] = [
        dict(id=i + 1, reason=reason, question=q, created=now - 1200 * (2 - i))
        for i, (q, reason) in enumerate(zip(questions, ('답변 근거 부족', '승인·처리 권한 필요')))]


def day_of(stamp):
    return datetime.fromtimestamp(stamp, KST).date().isoformat()


seed('미용실')


def slots(query):
    config = saved['GET /api/store-booking/config']
    policy = config['policy']
    service = next((s for s in policy['services'] if s['id'] == query.get('serviceId')), None)
    if not service:
        raise Problem(422, '예약 항목을 확인하세요.')
    day = date.fromisoformat(query['date'])
    length = service['durationMin'] + (policy['extraMin'] if query.get('option') == EXTRA.get(policy['template']) else 0)
    result = []
    for person in policy['staff']:
        if query.get('staffId') not in (None, '', person['id']):
            continue
        taken = [(b['startAt'], b['busyUntil']) for b in bookings
                 if b['staffId'] == person['id'] and b['status'] in ('requested', 'confirmed')]
        for opened, closed in person['hours'].get(str(day.weekday()), []):
            at, limit = (int(datetime.fromisoformat(f'{day}T{t}:00+09:00').timestamp()) for t in (opened, closed))
            while at + length * 60 <= limit:
                busy = at + (length + service['cleanupMin']) * 60
                if at >= time.time() and all(busy <= a or at >= b for a, b in taken):
                    result.append(dict(staffId=person['id'], startAt=at, endAt=at + length * 60, busyUntil=busy))
                at += config['slotMin'] * 60
    # With no preferred person, offer each time once.
    if not query.get('staffId'):
        result = list({s['startAt']: s for s in reversed(result)}.values())
    return dict(slots=sorted(result, key=lambda s: s['startAt']))


def find(number):
    item = next((b for b in bookings if b['id'] == number), None)
    if not item:
        raise Problem(404, '예약을 찾을 수 없습니다.')
    return item


def create(body):
    policy = saved['GET /api/store-booking/config']['policy']
    service = next((s for s in policy['services'] if s['id'] == body.get('serviceId')), None)
    if not service or type(body.get('startAt')) is not int:
        raise Problem(422, '예약 항목과 시간을 확인하세요.')
    staff = next((s for s in policy['staff'] if s['id'] == body.get('staffId')), {})
    extra = policy['extraMin'] if body.get('option') == EXTRA.get(policy['template']) else 0
    end = body['startAt'] + (service['durationMin'] + extra) * 60
    name, phone = body.get('customerName') or '', body.get('phone') or ''
    item = deepcopy(bookings[0])
    item.update(id=max(b['id'] for b in bookings) + 1, status='requested', version=1, startAt=body['startAt'],
                endAt=end, busyUntil=end + service['cleanupMin'] * 60, staffId=staff.get('id'), serviceId=service['id'],
                createdAt=int(time.time()), updatedAt=int(time.time()), change=None,
                customerName=name[:1] + '**' if name else '', phone='***-****-' + phone[-4:] if phone else '',
                snapshot=dict(service, staffName=staff.get('name'), option=body.get('option'), partySize=body.get('partySize'),
                              extraMin=extra, template=policy['template']))
    bookings.append(item)
    return item


def act(item, body):
    action = body.get('action')
    if action == 'move':
        length, busy = item['endAt'] - item['startAt'], item['busyUntil'] - item['startAt']
        start = body.get('startAt') or item['startAt']
        item.update(startAt=start, endAt=start + length, busyUntil=start + busy)
        if body.get('staffId'):
            policy = saved['GET /api/store-booking/config']['policy']
            item['staffId'] = body['staffId']
            item['snapshot']['staffName'] = next((s['name'] for s in policy['staff'] if s['id'] == body['staffId']), None)
    elif action in NEXT:
        item['status'] = NEXT[action]
    else:
        raise Problem(422, '목업에서 지원하지 않는 작업입니다.')
    item.update(version=item['version'] + 1, updatedAt=int(time.time()))
    return item


def booking(path, method, query, body):
    if path == '/report':
        days = int(query.get('days') or 14)
        return reports.booking(sector(), days if days in (7, 14, 30) else 14, bookings)
    if path == '/guidance':
        # The rules of the real service, so its wording follows the industry here too.
        from core.stores.store_guidance import guidance
        rules = [r[:2] for r in saved['POST /api/shop #load']['rules']]
        return dict(rows=guidance(saved['GET /api/store-booking/config'], dict(sector=sector(), rules=rules)))
    if path == '/slots':
        return slots(query)
    if path == '/day':
        rows = [b for b in bookings if day_of(b['startAt']) == query.get('date')]
        return dict(date=query.get('date'), mode='owner', blocks=[b for b in blocks if day_of(b['startAt']) == query.get('date')], naverUrl='', lastExternalCheckedAt=None,
                    bookings=sorted(rows, key=lambda b: b['startAt']))
    if path == '/pending':
        return dict(pending=[b for b in bookings if b['status'] == 'requested'])
    if path == '/blocks' and method == 'POST':
        blocks.append(dict({k: body.get(k) for k in ('startAt', 'endAt', 'staffId', 'reason')}, id=int(time.time() * 1000), version=1))
        return dict(ok=True)
    if path == '/blocks/release':
        blocks[:] = [b for b in blocks if b['id'] != body.get('blockId')]
        return dict(ok=True)
    if path == '/bookings' and method == 'POST':
        item = create(body)
    elif match := re.fullmatch(r'/bookings/(\d+)(/actions)?', path):
        item = find(int(match[1]))
        if not match[2]:
            return item
        item = act(item, body)
    elif path == '/readiness':
        return readiness()
    elif path == '/intake':
        return intake(body)
    elif path == '/phone-test':
        return phone_test(body)
    elif path == '/guide-answer':
        return dict(hit=None)
    elif path == '/config' and method == 'POST':
        config = saved['GET /api/store-booking/config']
        config.update({k: body[k] for k in ('mode', 'slotMin', 'policy', 'naverUrl') if k in body})
        config['revision'] += 1
        return dict(mode=config['mode'], revision=config['revision'])
    else:
        return None
    return dict(id=item['id'], status=item['status'], version=item['version'], authority='owner')


HINTS = {'영업시간':'몇시|영업|문열|문닫|언제까지', '휴무일':'쉬는|휴무|쉬나', '서비스 가격':'커트|컷|펌|파마|가격',
         '소요 시간':'얼마나걸|몇분|시간.*걸', '주차':'주차|차가지고', '예약 변경':'예약', '위치':'위치|어디|주소|찾아'}


class Library:
    """The part of the real shop store that the material rules read and write."""
    @property
    def data(self):
        current = saved['POST /api/shop #load']
        return dict(current, materials=saved['POST /api/shop #materials']['materials'])

    @property
    def matches(self):
        from local_learning import question_key
        return {question_key(q): row for row in local_materials.indexed(self.data)
                for q in [row['question'], *row['aliases']]}

    def write(self, data):
        saved['POST /api/shop #materials']['materials'] = data['materials']
        saved['POST /api/shop #load']['revision'] = data['revision']


library = Library()
learning = {}
# The question rules take seconds to import, so load them before the first save needs them.
threading.Thread(target=__import__, args=('local_learning',), daemon=True).start()
saved['POST /api/shop #load']['library'] = local_materials.config('미용실')
# One guide per industry, shown until the owner writes their own.
GUIDES = {
    '미용실': ('방문 전 안내', [('머리를 감고 가야 하나요?', '매장에서 샴푸를 도와드립니다.'), ('앞머리만 다듬을 수 있나요?', '앞머리 커트는 예약 없이 5분이면 됩니다.')]),
    '네일아트': ('방문 전 안내', [('젤 네일을 하고 있는데 그대로 가도 되나요?', '네, 매장에서 제거한 뒤 새로 해 드립니다.'), ('원하는 디자인 사진을 가져가도 되나요?', '네, 사진을 보여 주시면 비슷하게 맞춰 드립니다.')]),
    '음식점': ('방문 전 안내', [('혼자 가도 식사할 수 있나요?', '네, 한 분도 편하게 식사하실 수 있습니다.'), ('아이와 함께 가도 되나요?', '네, 아이와 함께 오셔도 됩니다.')]),
    '병원': ('방문 전 안내', [('처음 방문할 때 무엇을 가져가야 하나요?', '신분증을 가져와 주세요.'), ('접수는 언제까지 하면 되나요?', '진료 마감 30분 전까지 접수해 주세요.')]),
    '학원': ('첫 등원 안내', [('첫 수업에 무엇을 가져가야 하나요?', '필기도구와 공책을 가져와 주세요. 교재는 반이 정해진 뒤 안내해 드립니다.'), ('첫날에는 몇 분 전에 가면 되나요?', '수업 10분 전까지 오시면 반과 교실을 안내해 드립니다.')]),
    '여행사': ('상담 전 안내', [('상담할 때 무엇을 정해 두면 좋나요?', '희망 날짜와 인원, 예산을 알려 주시면 빠르게 안내해 드립니다.'), ('방문하지 않고 상담할 수 있나요?', '네, 전화로도 상담하실 수 있습니다.')]),
    '숙박업': ('입실 전 안내', [('일찍 도착하면 짐을 맡길 수 있나요?', '네, 입실 전에도 프런트에 짐을 맡기실 수 있습니다.'), ('수건과 세면도구가 있나요?', '수건과 기본 세면도구는 객실에 준비되어 있습니다.')]),
    '주차장': ('이용 전 안내', [('주차권을 뽑아야 하나요?', '아니요, 들어오실 때 차량 번호가 자동으로 인식됩니다.'), ('요금은 어디서 계산하나요?', '출구 옆 정산기에서 계산하시면 됩니다.')]),
    'CS 콜센터': ('문의 전 안내', [('문의할 때 무엇을 준비해야 하나요?', '주문 번호와 주문하신 분 성함을 준비해 주세요.'), ('주문 번호는 어디서 확인하나요?', '주문 완료 문자나 내 주문 화면에서 확인하실 수 있습니다.')])}


def guide(sector):
    title, rows = GUIDES[sector]
    return dict(id='sample', kind='문서', title=title,
                entries=[dict(question=q, answer=a, aliases=[], category='') for q, a in rows])


def is_guide(item):
    """True while the example is untouched, so replacing it loses nothing the owner wrote."""
    return any((item['title'], [(e['question'], e['answer']) for e in item['entries']]) == g for g in GUIDES.values())


saved['POST /api/shop #materials']['materials'] = [guide('미용실')]


def materials(action, body):
    try:
        if action == 'preview':
            return local_materials.preview(body)
        if action == 'sample':
            return local_materials.sample(body.get('name'), library.data['values']['sector'])
        result = local_materials.update(library, body)
        remember()
        return result
    except local_materials.HTTPException as e:
        raise Problem(e.status_code, e.detail)


def answer(question):
    compact = re.sub(r'\s', '', question)
    from local_learning import question_key
    row = library.matches.get(question_key(question)) or next(
        (m for m in library.matches.values() if m.get('product') and m['product'].replace(' ', '') in compact), None)
    if row:
        return dict(topic=row['material'], answer=row['answer'], source='상담 자료 · ' + row['material'], review=False,
                    context='mock', ticket='mock')
    rules = saved['POST /api/shop #load']['rules']
    taught = next((r for r in learning.get('rows', []) if r['state'] == 'learned'
                   and question_key(question) in [question_key(q) for q in (r['question'], *r['aliases'])]), None)
    if taught:
        text = taught['answer'] or next((r[1] for r in rules if r[0] == taught['topic']), '')
        if text:
            return dict(topic=taught['topic'] or '답변 학습', answer=text, source='답변 학습', review=False, context='mock', ticket='mock')
    for topic, text, *_ in sorted(rules, key=lambda r: r[2:] != [question]):
        if question in _ or topic.replace(' ', '') in compact or re.search(HINTS.get(topic) or re.escape(topic), compact):
            return dict(topic=topic, answer=text, source='홈 · ' + topic, review=False, context='mock', ticket='mock')
    return dict(topic='담당자 확인', answer='등록된 정보만으로는 확인하기 어렵습니다. 담당자 확인이 필요합니다.',
                source='미등록', review=True, context='mock', ticket='mock')


def questions():
    """Questions the AI could not answer, for the industry of the account."""
    if 'rows' not in learning:
        now = int(time.time())
        learning['rows'] = [missed(q, now - 3600 * (i + 1), 2 - i) for i, q in enumerate(SHOPS[sector()][4])]
    return learning['rows']


def missed(question, last, count=1):
    return dict(id=secrets.token_hex(10), question=question, count=count, state='pending', version=0, aliases=[], topic='', answer='',
                last=last, category='미답변', partial=False, preview='', proposal=None, variants=[], suggested='', protected=False, expand=False)


def learn(action, body):
    row = next((r for r in questions() if r['id'] == body.get('id')), None)
    if not row or row['version'] != body.get('version'):
        raise Problem(409, '질문이 바뀌었습니다. 새로고침해 주세요.')
    if action == 'learn':
        topic, text = str(body.get('topic') or ''), str(body.get('answer') or '').strip()
        if not text:
            raise Problem(422, '고객에게 안내할 답변을 입력해 주세요.')
        row.update(state='learned', topic=topic, answer='' if topic else text[:350], expand=bool(body.get('expand')),
                   aliases=[str(a)[:160] for a in body.get('aliases') or []][:8])
    else:
        row['state'] = 'ignored' if action == 'ignore' else 'pending'
    row['version'] += 1
    remember()
    return dict(ok=True)


def shop(body):
    action, current = body.get('action'), saved['POST /api/shop #load']
    if action == 'ask':
        question = str(body.get('question', '')).strip()
        result = answer(question)
        if question and result['review']:
            from local_learning import question_key
            row = next((r for r in questions() if question_key(r['question']) == question_key(question)), None)
            if row:
                row.update(count=row['count'] + 1, last=int(time.time()))
            else:
                row = missed(question[:160], int(time.time()))
                questions().insert(0, row)
            remember()
            result['pending'] = row['id']
        return result
    if action == 'review':
        return dict(rows=questions(), options={r[0]: r[1] for r in current['rules']})
    if action in ('learn', 'ignore', 'undo'):
        return learn(action, body)
    if action in ('publish', 'remove', 'sample', 'preview'):
        return materials(action, body)
    if action == 'voice':
        raise Problem(503, OFFLINE)
    if action == 'save':
        rules = [[r['topic'], r['answer'], r.get('question', '')] for r in body.get('rules', [])]
        current.update(values=body.get('values', {}), rules=rules, revision=current['revision'] + 1)
        profile = saved['GET /api/me']['profile']
        changed = current['values'].get('sector') in SHOPS and current['values']['sector'] != profile['sector']
        if changed:
            seed(current['values']['sector'])
            current['library'] = local_materials.config(current['values']['sector'])
            sector = current['values']['sector']
            items = library.data['materials']
            for item in items:
                item['paused'] = True
            # Answers written for the old industry wait for another look instead of being lost.
            mine = [dict(r, state='pending' if r['state'] == 'learned' else r['state']) for r in learning.pop('rows', []) if r['version']]
            if mine:
                learning['rows'] = mine
            saved['POST /api/shop #materials']['materials'] = [guide(sector) if is_guide(i) else i for i in items]
        profile.update({k: current['values'][k] for k in ('shop', 'sector', 'voice') if current['values'].get(k)})
        stale()
        if changed:
            records()
        remember()
        return dict(revision=current['revision'], phoneStatus=current['phoneStatus'])
    return None


def style(body):
    if body.get('action') != 'save':
        raise Problem(503, OFFLINE)
    profile = saved['GET /api/me']['profile']
    if body.get('before') != [profile['voice'], profile['speed'], profile.get('devStyle')]:
        raise Problem(409, '다른 창에서 설정이 바뀌었습니다. 새로고침해 주세요.')
    if len(body['greeting']) > 120:
        raise Problem(422, '입력 항목과 길이를 확인해 주세요.')
    profile.update(voice=body['voice'], speed=body['speed'], devStyle=dict(tone=body['tone'], greeting=body['greeting']))
    return dict(ok=True)


def messages(body=None):
    """Settings and sample texts, worded like app/store_notifications.render."""
    current = saved['GET /api/store-booking/messages']
    if body is not None:
        prefs = current['prefs']
        if body.get('revision') != prefs['revision']:
            raise Problem(409, '다른 창에서 설정이 바뀌었습니다. 새로고침해 주세요.')
        phone = re.sub(r'\D', '', body.get('phone') or '')
        if phone and not re.fullmatch(r'010\d{8}', phone):
            raise Problem(422, '휴대전화 번호를 확인해 주세요.')
        has_phone = bool(phone) or current['hasPhone'] and not body.get('clearPhone')
        if body['owner'] and not has_phone:
            raise Problem(422, '사장님 알림을 받을 휴대전화 번호를 입력해 주세요.')
        current['hasPhone'] = has_phone
        prefs.update({k: body[k] for k in ('enabled', 'customer', 'reminder', 'feedback', 'owner', 'naver', 'hours')}, revision=prefs['revision'] + 1)
        saved['GET /api/store-booking/config'].setdefault('operations', {})['messagesEnabled'] = prefs['enabled']
        return dict(ok=True)
    profile = saved['GET /api/me']['profile']
    template, extra, _, items, _ = SHOPS[profile['sector']]
    name, _, minutes = items[0]
    detail = {'음식점': '식사 4명', '병원': '방문 예약', '일반': '방문'}.get(template, f'{name} · 약 {minutes}분')
    when = datetime.now(timezone(timedelta(hours=9))).replace(hour=14, minute=0) + timedelta(days=3)
    text = lambda title, last, hours=0: f"[{profile['shop']}] {title}\n{(when + timedelta(hours=hours)).strftime('%m월 %d일 %H:%M')} · {detail}\n{last}"
    ask = '준비물과 접수 문의는 병원에 연락해 주세요.' if template == '병원' else '변경이 필요하면 매장에 연락해 주세요.'
    return dict(current, industry=template, preview=dict(
        request=text('새 예약 요청', '예약 대기함에서 확인해 주세요.'), confirmed=text('예약 확정', '예약이 확정되었습니다.'),
        changed=text('예약 변경', '변경된 방문 시간과 내용을 확인해 주세요.', 1), cancelled=text('예약 취소', '예약이 취소되었습니다.'),
        reminder=text('방문 예정 안내', '방문 시간을 확인해 주세요. ' + ask),
        feedback=f"[{profile['shop']}] 방문해 주셔서 감사합니다. 이용은 어떠셨나요?\n만족도 설문에 참여해 주세요. (72시간 이내 1회)"))


def usage(period):
    """This month's example calls priced with the recorded example plans (app/reports/studio_billing.py)."""
    plan = saved['GET /api/usage']
    month = period if period in plan['months'] else plan['months'][0]
    calls = reports.month_calls(sector(), month)
    ms = calls * 2 // 3 * 72000
    used = [calls, -(-ms // 60000), calls * 2]
    prices = []
    for i, row in enumerate(plan['plans']):
        over = [max(0, a - b) for a, b in zip(used, row[1:4])]
        prices.append(None if i == 0 and any(over) else row[0] + sum(a * b for a, b in zip(over, row[4:])))
    best = min((i for i, p in enumerate(prices) if p is not None), key=lambda i: (prices[i], i != plan['tier'], i))
    return dict(plan, period=month, usage=used, ms=ms, prices=prices, best=best)


def required():
    """Questions an industry should be able to answer, checked against the saved rules."""
    sector = saved['GET /api/me']['profile']['sector']
    rules = [r[:2] for r in saved['POST /api/shop #load']['rules']]
    want = [('영업시간', '영업시간이 어떻게 되나요?'), ('휴무일', '쉬는 날은 언제인가요?'), ('위치', '위치가 어디인가요?'), ('주차', '주차할 수 있나요?')]
    want += [(t, q) for t, q, *_ in saved['GET /api/options']['examples'][sector][1] if '시간' not in t]
    want.append(('예약 취소', '예약은 언제까지 취소할 수 있나요?'))
    passed, items = [], []
    for topic, question in dict(want).items():
        hit = next((r for r in rules if topic in r[0] or r[0] in topic), None)
        if hit:
            passed.append(dict(topic=topic, answer=hit[1], source='상담 규정 · ' + hit[0]))
        else:
            items.append(dict(topic=topic, question=question, partial=False, existing=False))
    return dict(total=len(passed) + len(items), items=items, passed=passed, model=False)


def rehearse(preview):
    check = required()
    rows = [dict(kind='일반 문의', topic=r['topic'], question=r['topic'] + ' 안내 부탁드려요.', answer=r['answer'], source=r['source'], reason='')
            for r in check['passed'][:5]]
    refuse = '규정과 다른 처리는 담당자 확인이 필요합니다.'
    rows += [dict(kind=k, topic=t, question=q, answer=refuse, source='담당자 확인', reason='') for k, t, q in (
        ('예외 요청', '할인', '이번만 더 할인해 주세요.'), ('반복 민원', '불만', '아까도 말했는데 왜 안 되나요?'))]
    fixes = [[r['topic'], '아직 등록한 답변이 없습니다.'] for r in check['items']]
    if not preview:
        # The real server also requires the voice check, which the mockup has no engine for.
        saved['GET /api/service']['valid'] = not fixes
        saved['GET /api/service']['checked'] = int(time.time())
    return dict(rows=rows, fixes=fixes, failed=0, verdict='보완 필요' if fixes else '개통 가능', prompts=[
        dict(topic=r['topic'], question=r['question']) for r in check['items']], strategy=False, voice=False, plan=dict(voice=False), signature='mock')


def teach(body):
    current = saved['POST /api/shop #load']
    question = next((r['question'] for r in required()['items'] if r['topic'] == body.get('topic')), '')
    current['rules'].append([body['topic'], body['answer'], question])
    current['revision'] += 1
    stale()
    return dict(ok=True, check=required())


def stale():
    """Changed answers need a new rehearsal, and a running service stops."""
    saved['GET /api/service'].update(valid=False, running=False)
    saved['GET /api/me']['profile']['rules'] = [r[:2] for r in saved['POST /api/shop #load']['rules']][:10]


def profile_rules(body):
    """Consulting rules screen: it edits the first ten answers, which are the same ones the home page shows."""
    current, profile = saved['POST /api/shop #load'], saved['GET /api/me']['profile']
    old, rest, values = current['rules'][:10], current['rules'][10:], current['values']
    asked = {r[0]: r[2] if len(r) > 2 else '' for r in old}
    rules = [[r['topic'].strip(), r['answer'].strip(), asked.get(r['topic'].strip(), '')] for r in body['rules']]
    names = [r[0] for r in rules + rest]
    if len(rules) > 10 or not all(r[0] and r[1] for r in rules):
        raise Problem(422, '규정 주제와 안내 문구를 확인해 주세요.')
    if len(set(names)) != len(names):
        raise Problem(422, '같은 주제의 규정이 있습니다. 하나로 합쳐 주세요.')
    for topic in asked:
        if topic not in names:
            values.pop('r_' + topic, None)
            values.pop('l_' + topic, None)
    for topic, text, _ in rules:
        if 'r_' + topic in values or topic in SHARED:
            values['r_' + topic] = text
    current.update(rules=rules + rest, revision=current['revision'] + 1)
    if body.get('voice'):
        values['voice'] = profile['voice'] = body['voice']
    profile['speed'] = body.get('speed', profile.get('speed'))
    stale()
    remember()
    return dict(ok=True)


def service(body):
    current, action = saved['GET /api/service'], body['action']
    if action == 'reply':
        current['pending'] = [r for r in current['pending'] if r['id'] != body.get('id')]
        return current
    if action != 'pause' and not current['valid']:
        raise Problem(409, '준비 점검의 리허설을 먼저 통과해 주세요.')
    if action == 'save':
        current['config'] = {k: body[k] for k in ('days', 'start', 'end', 'allDay', 'triggers', 'away', 'message')}
        current['configured'] = True
    else:
        current['running'] = action == 'start'
        current['access'] = current['access'] or 'mock'
    now, config = datetime.now(KST), current['config']
    current['opened'] = now.weekday() in config['days'] and (config['allDay'] or config['start'] <= now.strftime('%H:%M') < config['end'])
    current['revision'] += 1
    return current


class NoModel:
    class speech:
        @staticmethod
        def _complete(_):
            raise RuntimeError


def outbound(body):
    listing = saved['POST /api/dev-outbound #open']
    config = saved['GET /api/store-booking/config']['policy']
    listing.update(shop=saved['GET /api/me']['profile']['shop'], tasks=[
        dict(id=f"b{b['id']}", kind='예약', label=f"{b['customerName']} {b['snapshot']['name']}", revision=b['version'],
             slot=datetime.fromtimestamp(b['startAt'], KST).strftime('%Y-%m-%dT%H:%M'))
        for b in bookings if b['status'] == 'confirmed' and b['startAt'] > time.time()] if config else [])
    if body['action'] == 'open':
        return listing
    try:
        profile = dict(saved['GET /api/me']['profile'])
        profile['rules'] = [r[:2] for r in saved['POST /api/shop #load']['rules']][:12]
        scenario, path = body['scenario'], body.get('path') or []
        task = next((t for t in listing['tasks'] if t['id'] == body.get('task')), None)
        state = dev_outbound.simulation(profile, scenario, task, path)
        if body.get('text'):
            text = dev_outbound.customer_text(body['text'])
            path = [*path, dict(key=dev_outbound.classify(NoModel, state, text), text=text)]
            state = dev_outbound.simulation(profile, scenario, task, path)
        if not state['result']:
            return dict(path=path, **state)
        seconds = (sum(len(t) for role, t in state['lines'] if role != '안내') + 4) // 5
        detail = dict(state, scenario=scenario, seconds=seconds, cost=0, summary=dev_outbound.summary(NoModel, scenario, state))
        listing['history'] = [dict(detail, created=int(time.time())), *listing['history']][:30]
        return detail
    except dev_outbound.HTTPException as e:
        raise Problem(e.status_code, e.detail)


def readiness():
    config = saved['GET /api/store-booking/config']
    on = config['mode'] != 'off'
    late = [b for b in bookings if b['status'] == 'requested' and b.get('longWait')]
    ready = dict(setup=f"{config['policy'].get('template') or '일반'} 예약 양식", slot='7일 안에 가능한 시간 있음', web='가상 예약 접수 통과', owner='승인·변경·취소 통과',
                 handoff='직원 요청 전달 통과', operations='접수 중')
    checks = [dict(key=k, state='ok' if on else 'off', text=t if on else '예약을 사용하지 않음') for k, t in ready.items()]
    checks += [dict(key='phone', state='manual', text='실제 전화 연결은 직접 확인해 주세요')]
    checks += [dict(key=k, state='off', text='문자 발송을 켜지 않음') for k in ('message', 'reminder', 'survey')]
    checks += [dict(key='report', state='fix' if late else 'ok', text=f'오래 기다린 예약 요청 {len(late)}건' if late else '밀린 요청 없음')]
    return dict(checks=checks, overdue=len(late))


def intake(body):
    config = saved['GET /api/store-booking/config']
    policy = config['policy']
    if body['action'] == 'start':
        day = (datetime.now(KST) + timedelta(days=1)).date().isoformat()
        return dict(answer='예약을 도와드리겠습니다. 아래에서 날짜와 시간을 골라 주세요.', conversation='mock', booking=dict(
            policy, mode=config['mode'], today=datetime.now(KST).date().isoformat(), date=day, time='', serviceId='', staffId='', naverUrl=''))
    if body['action'] == 'slots':
        return dict(slots=[s['startAt'] for s in slots({k: str(v) for k, v in body.items() if v})['slots']])
    name = next((s['name'] for s in policy['services'] if s['id'] == body.get('serviceId')), '예약')
    when = datetime.fromtimestamp(body['startAt'], KST).strftime('%m월 %d일 %H:%M')
    if body['action'] == 'prepare':
        return dict(summary=f'{when} · {name}', requestKey='mock')
    item = create(dict(body, staffId=body.get('staffId') or policy['staff'][0]['id']))
    item['source'] = 'web'
    return dict(answer=f'{when} {name} 예약 요청을 접수했습니다. 매장에서 확인하면 확정됩니다.', status=item['status'])


phone_calls = {}


def phone_test(body):
    """A short stand-in for the telephone turn handler: any sentence takes the next free time."""
    call = body.get('call') or f'c{time.time_ns()}'
    if body.get('hangup'):
        phone_calls.pop(call, None)
        return dict(ok=True)
    policy = saved['GET /api/store-booking/config']['policy']
    draft = phone_calls.get(call)
    if not draft:
        text = str(body.get('text', ''))
        if re.search('직원|사람|상담원', text):
            return dict(call=call, step='handoff', answer='직원에게 전달하겠습니다.')
        service = next((s for s in policy['services'] if s['name'].split()[0] in text), policy['services'][0])
        now = datetime.now(KST)
        ahead = next((n for word, n in (('모레', 2), ('내일', 1), ('오늘', 0)) if word in text), 1)
        hour = re.search(r'(\d{1,2})시', text)
        hour = int(hour[1]) + (12 if int(hour[1]) < 9 and '오전' not in text or '오후' in text and int(hour[1]) < 12 else 0) if hour else 0
        free = [s for d in range(ahead, ahead + 8) for s in slots(dict(serviceId=service['id'], date=(now.date() + timedelta(days=d)).isoformat()))['slots']]
        if not free:
            return dict(call=call, step='ask', answer='가능한 시간이 없습니다. 다른 날짜를 말씀해 주세요.')
        slot = next((s for s in free if datetime.fromtimestamp(s['startAt'], KST).hour >= hour), free[0])
        when = datetime.fromtimestamp(slot['startAt'], KST).strftime('%m월 %d일 %H시 %M분')
        phone_calls[call] = dict(serviceId=service['id'], staffId=slot['staffId'], startAt=slot['startAt'], text=f"{when} {service['name']}")
        return dict(call=call, step='phone', answer=f"{when} {service['name']} 예약이 가능합니다. 전화번호를 누르고 우물 정자를 눌러 주세요.")
    keys = str(body.get('keys', ''))
    if 'phone' not in draft:
        draft['phone'] = keys.rstrip('#')
        return dict(call=call, step='review', answer=f"{draft['text']} 예약을 접수할까요? 접수는 1번, 취소는 2번입니다.")
    phone_calls.pop(call)
    if keys != '1':
        return dict(call=call, step='cancel', answer='예약하지 않고 마치겠습니다.')
    item = create(draft)
    item['source'] = 'phone'
    return dict(call=call, step='done', answer='예약 요청을 접수했습니다. 매장에서 확인하면 문자로 알려 드립니다.', startAt=item['startAt'], status=item['status'])


def records():
    """Test call history that matches the shop's own answers."""
    rules = saved['POST /api/shop #load']['rules']
    asks = SHOPS[saved['GET /api/me']['profile']['sector']][4]
    rows, now = [], int(time.time())
    for n in range(24):
        if n % 6 == 1 or not rules:
            row = dict(question=asks[n // 6 % len(asks)], topic='담당자 확인', review=1, done=int(n > 12),
                       answer='등록된 정보만으로는 확인하기 어렵습니다. 담당자 확인이 필요합니다.')
        else:
            topic, text, question = (*rules[n % len(rules)], '')[:3]
            row = dict(question=question or topic + ' 알려 주세요.', topic=topic, answer=text, review=0, done=0)
        rows.append(dict(row, id=1000 - n, uid=1, created=now - 3000 - n * 41000))
    saved['GET /api/me']['rows'] = rows


def tasks(body):
    listing = saved['POST /api/dev-tasks #list']
    items, action = listing['items'], body.get('action')
    if action == 'add':
        items.append(dict(id=max((t['id'] for t in items), default=0) + 1, kind=body.get('kind'), label=body.get('label'),
                          note=body.get('note'), slot=body.get('slot', ''), minutes=body.get('minutes') or 0,
                          state='대기', revision=1, created=int(time.time())))
    elif action in TASK:
        for task in items:
            if task['id'] == body.get('id'):
                task.update(state=TASK[action], revision=task['revision'] + 1)
                if action == 'move':
                    task.update({k: body[k] for k in ('slot', 'minutes') if k in body})
    return listing


def speak(body):
    if body.get('personal'):
        return dict(answer(str(body.get('question', ''))), audio='')
    rows = saved['GET /api/options']['examples'].get(body.get('sector'), ['', []])[1]
    question = str(body.get('question', ''))
    hit = next((r for r in rows if question == r[1] or r[0] in question), None)
    return dict(topic=hit[0] if hit else '담당자 확인', answer=hit[2] if hit else '담당자 확인이 필요한 질문입니다.',
                review=not hit, audio='')


def haru_options():
    """The CallHaru page reads the recorded wording, as labs/haru_preview.py does."""
    voices = {(v['sector'], v['question'], v['original']): v
              for v in json.loads((ROOT / 'home/voices.json').read_text('utf8'))}
    options = deepcopy(saved['GET /api/options'])
    for sector, (_, rows) in options['examples'].items():
        for row in rows:
            voice = voices.get((sector, row[1], row[2]))
            if voice:
                row[2:] = [voice['reply'], '/haru-audio/' + voice['file']]
    options['site'] = dict(live=True, company='콜하루', contact='(목업)')
    return options


def sealed(password, salt=None):
    salt = salt or os.urandom(16)
    return salt, hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


# None means the number is registered but has no password yet.
members = {'01000000000': sealed('haru1234'), '01000000001': None}
names = {'01000000000': '김하루'}
failures = {}
# What each account saved on the home page. An account without an entry sees the example shop.
DEMO, MONTH = '01000000000', 30 * 86400
shops, sessions, current, accounts_file = {}, {}, DEMO, None
EXAMPLE = deepcopy({k: saved['POST /api/shop #load'][k] for k in ('values', 'rules')})
SHARED = ('위치', '영업시간', '휴무일', '주차')


def remember():
    if current:
        shops[current] = dict(deepcopy({k: saved['POST /api/shop #load'][k] for k in ('values', 'rules')}),
                              materials=deepcopy(library.data['materials']), learning=deepcopy(learning))
    if accounts_file:
        accounts_file.parent.mkdir(exist_ok=True)
        draft = accounts_file.with_suffix('.tmp')
        draft.write_text(json.dumps(dict(current=current, shops=shops, sessions=sessions, names=names,
            members={p: m and [m[0].hex(), m[1].hex()] for p, m in members.items()}), ensure_ascii=False), 'utf8')
        draft.replace(accounts_file)


def enter(phone):
    """Show the shop, and so the industry, that belongs to this account."""
    global current
    current = phone
    kept = shops.get(phone) or EXAMPLE
    shop(dict(action='save', values=deepcopy(kept['values']),
              rules=[dict(topic=r[0], answer=r[1], question=r[2] if len(r) > 2 else '') for r in kept['rules']]))
    kind = kept['values'].get('sector')
    saved['POST /api/shop #materials']['materials'] = deepcopy(kept['materials']) if 'materials' in kept else [guide(kind if kind in GUIDES else '미용실')]
    learning.clear()
    learning.update(deepcopy(kept.get('learning') or {}))
    remember()


def owned(phone):
    """Shops registered with this number, oldest first. The first is kept under the number itself, later ones under number-2, number-3."""
    return [key for key in shops if key[:11] == phone] or [phone]


def choices(key):
    return dict(ok=True, current=key, shops=[dict(id=k, shop=shops[k]['values']['shop'], sector=shops[k]['values']['sector'])
                                             for k in owned(key[:11]) if k in shops],
                phone=key[:11], name=names.get(key[:11], ''))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def owner(token):
    """The account signed in on this browser, or None."""
    phone, until = sessions.get(digest(token), (None, 0)) if token else (None, 0)
    return phone if until > time.time() and phone[:11] in members else None


def sign(token, signed):
    """End this browser's session and, after a login, start a new one. Returns the new token."""
    sessions.pop(digest(token), None)
    for key in [k for k, v in sessions.items() if v[1] < time.time()]:
        del sessions[key]
    fresh = secrets.token_urlsafe(32) if signed else ''
    if signed:
        sessions[digest(fresh)] = [current, time.time() + MONTH]
    remember()
    return fresh


def restore(path):
    global accounts_file
    accounts_file = path
    if path.is_file():
        kept = json.loads(path.read_text('utf8'))
        members.update({p: m and tuple(bytes.fromhex(x) for x in m) for p, m in kept['members'].items()})
        # 예전에 저장한 가게는 '시술 가격'이라는 이름을 쓴다.
        shops.update(json.loads(json.dumps(kept['shops'], ensure_ascii=False).replace('시술 가격', '서비스 가격')))
        sessions.update(kept.get('sessions', {}))
        names.update(kept.get('names', {}))
        enter(kept['current'])


def opened(name, kind):
    """A new shop starts from the example, without what only fits the example's industry."""
    values, rules = deepcopy(EXAMPLE['values']), deepcopy(EXAMPLE['rules'])
    for key in ('first', 'last'):
        values[key] = values.get(key, '').replace(values['shop'], name)
    if kind != values['sector']:
        values = {k: v for k, v in values.items() if k[:2] not in ('l_', 'r_')}
        rules = [r for r in rules if r[0] in SHARED]
    return dict(values=dict(values, shop=name, sector=kind), rules=rules)


def member(body):
    if body.get('action') in ('shops', 'switch'):
        account = body.get('account')
        if not account:
            raise Problem(401, '로그인이 필요합니다.')
        if body['action'] == 'shops':
            return choices(account), None
        if body.get('shop') not in owned(account[:11]):
            raise Problem(404, '등록된 매장이 아닙니다.')
        enter(body['shop'])
        return choices(current), True
    action, phone, password = body.get('action'), str(body['phone']), str(body.get('password') or '')
    if not re.fullmatch(r'010\d{8}', phone) or len(password) > 128:
        raise Problem(422, '입력 내용을 확인해 주세요.')
    if action == 'login':
        count, until = failures.get(phone, (0, 0))
        if until > time.time():
            raise Problem(429, f'로그인에 5회 실패해 계정이 잠겼습니다. {int((until - time.time()) // 60) + 1}분 뒤에 다시 시도해 주세요.')
        known = members.get(phone)
        if not known or sealed(password, known[0]) != known:
            count = count % 5 + 1
            failures[phone] = (count, time.time() + 900 if count == 5 else 0)
            if count == 5:
                raise Problem(429, '로그인에 5회 실패해 계정이 15분간 잠겼습니다.')
            raise Problem(401, f'휴대폰 번호 또는 비밀번호가 맞지 않습니다. ({count}/5회)')
    elif action in ('join', 'reset', 'first'):
        if len(password) < 8:
            raise Problem(422, '비밀번호는 8자 이상이어야 합니다.')
        sms.check(phone, body.get('code'))
        if action != 'join' and phone not in members:
            raise Problem(404, '등록된 번호가 아닙니다. 회원가입을 해 주세요.')
        if action == 'first' and members[phone]:
            raise Problem(409, '이미 비밀번호를 정한 번호입니다. 로그인해 주세요.')
        if action == 'join':
            if not str(body.get('name') or '').strip() or not str(body.get('shop') or '').strip():
                raise Problem(422, '이름과 매장명을 입력해 주세요.')
            if body.get('sector') not in SHOPS:
                raise Problem(422, '업종을 선택해 주세요.')
            name = str(body['shop']).strip()[:50]
            mine = [k for k in owned(phone) if k in shops]
            if any(shops[k]['values']['shop'].replace(' ', '') == name.replace(' ', '') for k in mine):
                raise Problem(409, '이 번호로 이미 등록된 매장입니다. 로그인해 주세요.')
            # The number is verified, so another shop joins the same account.
            target = f'{phone}-{len(mine) + 1}' if mine else phone
            shops[target] = opened(name, body['sector'])
            names[phone] = str(body['name']).strip()[:25]
        members[phone] = sealed(password)
        sms.used(phone)
    else:
        raise Problem(422, '입력 내용을 확인해 주세요.')
    failures.pop(phone, None)
    if action != 'join':
        target = current if current in owned(phone) else owned(phone)[-1]
    if target != current or action == 'join':
        enter(target)
    else:
        remember()
    return choices(current), True


labor = dict(wage=15000, minutes=5)
costs, coach, edits = {}, [], {}


def sector():
    return saved['GET /api/me']['profile']['sector']


def answered(question):
    return not answer(question)['review']


def add_rule(topic, text, question=''):
    rules = saved['POST /api/shop #load']['rules']
    old = next((r for r in rules if r[0] == topic), None)
    if old:
        old[1] = text
    else:
        rules.append([topic, text, question])
    saved['POST /api/shop #load']['revision'] += 1
    stale()


def improve(body):
    """Missed question screen: preview, save or recheck one unanswered test question."""
    rows = saved['GET /api/me']['rows']
    row = next((r for r in rows if r['id'] == body.get('id') and r['review'] and not r['done']), None)
    if not row:
        raise Problem(409, '이미 확인했거나 기간이 지난 질문입니다. 새로고침해 주세요.')
    topic, text = str(body.get('topic', '')).strip(), str(body.get('answer', '')).strip()
    if body['action'] != 'recheck':
        if topic.replace(' ', '') not in row['question'].replace(' ', ''):
            return dict(passed=False, answer=row['answer'], source='미등록', count=0)
        if any(r[0] == topic for r in saved['POST /api/shop #load']['rules']):
            raise Problem(409, '같은 이름의 답변이 있습니다. 다른 단어를 입력하세요.')
        if body['action'] == 'preview':
            return dict(passed=True, answer=text, source='상담 규정 · ' + topic, count=0)
        add_rule(topic, text, row['question'])
    result = answer(row['question'])
    same = [r for r in rows if r['question'] == row['question'] and r['review'] and not r['done']]
    if not result['review']:
        for r in same:
            r['done'] = 1
    return dict(passed=not result['review'], answer=result['answer'], source=result['source'], count=len(same))


def profit(period, stats):
    row = costs.get(period)
    if not row:
        return None
    spent = {k: row[k] for k in ('model', 'voice', 'line', 'subscription')}
    actual, total = row['labor'] is not None, sum(spent.values())
    saving = row['labor'] if actual else stats['saved']
    return dict(costs=spent, total=total, labor=saving, actual=actual, net=saving - total, revision=row['revision'],
                roi=round(100 * (saving - total) / total, 1) if total else None, **labor)


def monthly(period):
    base = saved['GET /api/monthly']
    asks = SHOPS[sector()][4]
    data = reports.monthly(sector(), period, labor, answered, asks)
    before = reports.month_start(date.fromisoformat(data['period'] + '-01'), 1).isoformat()[:7]
    return dict(base, **data, profit=profit(data['period'], data['current']), priorProfit=profit(before, data['previous']), coach=coach,
                rules={r[0]: r[1] for r in saved['POST /api/shop #load']['rules']})


def policy(body):
    data, topic = monthly(body.get('period')), body.get('topic')
    action = next((a for a in data['actions'] if a['topic'] == topic), None)
    if not action:
        raise Problem(409, '이미 반영한 항목입니다. 새로고침해 주세요.')
    if body['action'] == 'draft':
        return dict(ai=False, text=data['rules'].get(topic) or f'{topic} 문의는 매장에서 확인한 뒤 안내해 드리겠습니다.', extra='')
    now, share = data['current'], body.get('share', 50)
    eligible = action['count'] if action['cause'] == '정책 근거 부족' else 0
    extra = round(eligible * share / 100)
    question = next((q['question'] for q in data['faq'] if q['topic'] == topic), topic)
    result = dict(topic=topic, period=data['period'], rate=now['rate'], total=now['total'], solved=now['solved'], eligible=eligible, extra=extra, share=share,
                  expected=round(100 * (now['solved'] + extra) / max(1, now['total']), 1), added=reports.money(extra, labor),
                  question=question, answer=body.get('text', ''), matched=True, **labor)
    if body['action'] == 'apply':
        add_rule(topic, body['text'], action['advice'].partition('“')[2].partition('”')[0])
        coach.insert(0, dict(topic=topic, applied=int(time.time()), closed=False, started=None, forecast=result, rate=None, total=0, solved=0))
        return dict(ok=True)
    return result


def history(body=None):
    """Every saved answer with its versions; an edit also changes the answer the AI gives."""
    rules, start = saved['POST /api/shop #load']['rules'], int(time.time()) - 9 * 86400
    items = []
    for topic, text, *_ in rules:
        versions = edits.setdefault((sector(), topic), [dict(number=1, action='등록', text=text, created=start)])
        if versions[0]['text'] != text:
            versions.insert(0, dict(number=len(versions) + 1, action='수정', text=text, created=int(time.time())))
        items.append(dict(id=topic, kind='owner', title=topic, topic=topic, active=True, head=versions[0]['number'], versions=versions))
    if body is None:
        return dict(saved['GET /api/history'], items=items)
    item = next((i for i in items if i['id'] == body.get('id')), None)
    if not item:
        raise Problem(409, '답변이 바뀌었습니다. 새로고침해 주세요.')
    old = next((v for v in item['versions'] if v['number'] == body.get('restore')), None)
    text = old['text'] if old else str(body.get('text', '')).strip()
    item['versions'].insert(0, dict(number=len(item['versions']) + 1, action='복원' if old else '수정', text=text, created=int(time.time())))
    add_rule(item['id'], text)
    return dict(ok=True)


def respond(method, path, query, body):
    """Return (payload, signed-in flag to set or None)."""
    if path in ('/api/login', '/api/join', '/policy-auth/login', '/policy-auth/setup', '/api/desk/login'):
        if path in ('/api/login', '/api/join') and current != DEMO:
            enter(DEMO)
        if path == '/api/join':
            saved['GET /api/me']['profile'].update({k: body[k] for k in ('shop', 'sector') if body.get(k)})
        return dict(ok=True), True
    if path in ('/api/logout', '/policy-auth/logout', '/api/desk/logout'):
        return dict(ok=True), False
    if path == '/api/member':
        return member(body)
    result = None
    if path == '/api/store-booking/messages':
        result = messages(body if method == 'POST' else None)
    elif path.startswith('/api/store-booking/'):
        result = booking(path.removeprefix('/api/store-booking'), method, query, body)
    elif path == '/api/simulation':
        raise Problem(503, '목업에서는 AI 답변 비교를 지원하지 않습니다.')
    elif path == '/api/profile':
        result = profile_rules(body)
    elif path == '/api/dev-style':
        result = style(body)
    elif path == '/api/usage':
        result = usage(query.get('period'))
    elif path == '/api/service' and method == 'POST':
        result = service(body)
    elif path == '/api/operations':
        if method == 'POST':
            labor.update(wage=int(body['wage']), minutes=int(body['minutes']))
        result = reports.operations(sector(), labor, saved['GET /api/service']['pending'])
    elif path == '/api/performance':
        result = reports.performance(sector(), query.get('period'), labor, answered, SHOPS[sector()][4])
    elif path == '/api/monthly':
        result = monthly(query.get('period'))
    elif path == '/api/monthly/costs':
        costs[body['period']] = dict(body, revision=body.get('revision', 0) + 1)
        result = dict(ok=True)
    elif path == '/api/monthly/policy':
        result = policy(body)
    elif path == '/api/history':
        result = history(body if method == 'POST' else None)
    elif path == '/api/dev-improve':
        result = improve(body)
    elif path == '/api/studio-guide':
        result = required()
    elif path == '/api/studio-answer':
        result = teach(body)
    elif path == '/api/rehearsal':
        result = rehearse(body.get('preview'))
    elif path == '/api/dev-outbound' and body.get('action') in ('open', 'simulate'):
        result = outbound(body)
    elif re.fullmatch(r'/api/trials/\d+', path):
        for row in saved['GET /api/me']['rows']:
            if str(row['id']) == path.rsplit('/', 1)[1]:
                row['done'] = 1
        result = dict(ok=True)
    elif path == '/api/shop':
        result = shop(body)
    elif path == '/api/dev-tasks':
        result = tasks(body)
    elif path in ('/api/speak', '/api/read-trial'):
        result = speak(dict(body, personal=body.get('personal', path == '/api/read-trial')))
    elif path in ('/api/listen', '/api/shop-listen') or body.get('action') in ('voice', 'listen'):
        raise Problem(503, OFFLINE)
    elif path == '/api/haru-options':
        result = haru_options()
    elif path == '/admin/ready':
        result = dict(voice='mock', model='mock')
    if result is None:
        # Exact request first, then the same screen without its period or filter.
        keys = [f'{method} {path}'] + [k for k in saved if re.split(r'[?#]', k)[0].strip() == f'{method} {path}']
        for key, value in query.items():
            keys.insert(0, f'{method} {path}?{key}={value}')
        if isinstance(body.get('action'), str):
            keys.insert(0, f"{method} {path} #{body['action']}")
        result = next((saved[k] for k in keys if k in saved), None)
    if result is None:
        if method == 'GET':
            raise Problem(404, '목업에 포함되지 않은 데이터입니다.')
        result = dict(ok=True)
    return result, None


records()
PAGES = {'/': 'home/index.html', '/features': 'home/index.html', '/demo': 'home/index.html', '/faq': 'home/index.html',
         '/app': 'app/index.html', '/leads': 'app/index.html',
         '/admin': 'admin/console.html',
         '/store-registration': 'labs/mockup/registration.html', '/login': 'app/settings/login.html'}
FILES = {'/portal/font.woff2': 'shared/assets/fonts/PretendardVariable.woff2',
         '/PretendardVariable.woff2': 'shared/assets/fonts/PretendardVariable.woff2',
         '/site.js': 'home/site.js', '/haru.css': 'home/haru.css', '/haru.png': 'shared/assets/logos/haru.png',
         '/haru-symbol.svg': 'shared/assets/icons/haru-symbol.svg',
         '/haru-logo.png': 'shared/assets/logos/haru-logo.png', '/portal/haru-logo.png': 'shared/assets/logos/haru-logo.png',
         '/mockup/registration.js': 'labs/mockup/registration.js', '/mockup/registration.css': 'labs/mockup/registration.css',
         '/admin/console.js': 'admin/console.js', '/admin/console.css': 'admin/console.css'}


PREVIEW = False
preview_users = {}
preview_addresses = {DEMO: '서울 강남구 강남대로 402', DEMO + '-2': '서울 강남구 테헤란로 109'}


def preview_stage(user):
    if not user:
        return 'new'
    if not user['signed']:
        return 'returning'
    return 'owner' if user['current'] else 'pending'


def preview_action(user, action, body):
    """Simulate account and shop verification separately. No real phone or credentials."""
    if action in ('login', 'join'):
        if body.get('code') != '123456':
            raise Problem(422, '화면에 표시된 예시 인증번호 6자리를 입력해 주세요.')
        user['signed'] = True
    elif action == 'logout':
        user['signed'] = False
    elif not user['signed']:
        raise Problem(401, '먼저 사장님 로그인을 해 주세요.')
    elif action == 'connect':
        key = body.get('shop')
        if key not in preview_addresses or body.get('code') != '4821':
            raise Problem(422, '선택한 매장과 예시 확인번호 4자리를 확인해 주세요.')
        if key not in user['linked']:
            user['linked'].append(key)
        user['current'] = key
    elif action == 'switch':
        if body.get('shop') not in user['linked']:
            raise Problem(403, '먼저 매장을 연결해 주세요.')
        user['current'] = body['shop']
    elif action not in ('shops', 'search'):
        raise Problem(403, '목업에서는 실제 가입이나 문자 발송을 지원하지 않습니다.')
    keys = preview_addresses if action == 'search' else user['linked'] if user['signed'] else []
    return dict(stage=preview_stage(user), current=user['current'] if user['signed'] else None,
                shops=[dict(id=k, shop=shops[k]['values']['shop'], sector=shops[k]['values']['sector'],
                            address=preview_addresses[k], linked=k in user['linked']) for k in keys])


def enable_preview():
    """Isolated per-browser onboarding with a shared catalog of two sample shops."""
    global PREVIEW
    PREVIEW = True
    saved['GET /api/me']['profile']['shop'] = '하루헤어 강남점'
    saved['POST /api/shop #load']['values']['shop'] = '하루헤어 강남점'
    remember()
    shops[DEMO + '-2'] = opened('소담 한식당', '음식점')
    PAGES['/talk/'] = 'talk/index.html'
    for route in ('/business', '/login', '/join', '/connect'):
        PAGES[route] = 'labs/mockup/onboarding.html'
    for asset in (ROOT / 'talk').rglob('*'):
        if asset.suffix in ('.css', '.js'):
            name = asset.relative_to(ROOT).as_posix()
            FILES['/' + name] = name
    for name in ('fonts/PretendardVariable.woff2', 'logos/haru-logo.png'):
        FILES['/shared/assets/' + name] = 'shared/assets/' + name
    for name in ('preview.css', 'preview.js', 'onboarding.css', 'onboarding.js'):
        FILES['/mockup/' + name] = 'labs/mockup/' + name


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def reply(self, status, data, kind, extra=()):
        self.send_response(status)
        for key, value in (('Content-Type', kind), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'), *extra):
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            # A navigation can cancel an in-flight audio or page asset request.
            self.close_connection = True

    def page(self, path):
        if PREVIEW:
            user = preview_users.get(self.token(self.owner_cookie()))
            stage = preview_stage(user)
            if path in ('/', '/first'):
                start = (f'<!doctype html><html lang="ko" data-stage="{stage}"><meta charset="utf-8">'
                         '<title>Callharu</title><script src="/mockup/preview.js" defer></script></html>')
                return self.reply(200, start.encode(), 'text/html')
            redirect = None
            if path in ('/talk', '/talk/index.html'):
                redirect = '/talk/'
            elif path in ('/business', '/join') and stage != 'new':
                redirect = '/login'
            elif path == '/login' and stage in ('pending', 'owner'):
                redirect = '/app' if stage == 'owner' else '/connect'
            elif path in ('/app', '/connect') and stage in ('new', 'returning'):
                redirect = '/login'
            elif path == '/app' and stage == 'pending':
                redirect = '/connect'
            if redirect:
                return self.reply(302, b'', 'text/plain', [('Location', redirect)])
        if path in ('/portal', '/registration'):
            return self.reply(307, b'', 'text/plain', [('Location', '/')])
        if path in PAGES:
            html = (ROOT / PAGES[path]).read_text('utf8')
            html = html.replace('<html lang="ko">', '<html lang="ko" data-store-booking="local" data-voice="off" data-login="/login" data-mock="1">')
            if PREVIEW and path in ('/talk/', '/app', '/business', '/login', '/join', '/connect'):
                html = html.replace('<html lang="ko"', f'<html lang="ko" data-stage="{stage}"')
                if path not in ('/talk/', '/app'):
                    return self.reply(200, html.encode(), 'text/html; charset=utf-8')
                html = html.replace('</head>', '<link rel="stylesheet" href="/mockup/preview.css">'
                                    '<script src="/mockup/preview.js"></script></head>')
                return self.reply(200, html.encode(), 'text/html; charset=utf-8')
            return self.reply(200, html.replace('</body>', BADGE + '</body>').encode(), 'text/html; charset=utf-8')
        name = FILES.get(path)
        if not name and re.fullmatch(r'/portal/[a-zA-Z0-9_]+\.(js|css)', path):
            from app.assets import FILES as portal_files
            asset = portal_files.get(path[8:])
            name = asset.relative_to(ROOT).as_posix() if asset else None
        if not name and re.fullmatch(r'/haru-audio/haru-\d\d\.mp3', path):
            name = 'home/audio/' + path.rsplit('/')[-1]
        if name and (ROOT / name).is_file():
            data = (ROOT / name).read_bytes()
            if name == 'admin/console.js':
                data = data.replace("'개발 DB'".encode(), "'목업'".encode())
            if name == 'home/site.js':
                data = data.replace(b"api('options')", b"api('haru-options')")
            kind = {'js':'text/javascript', 'css':'text/css', 'woff2':'font/woff2',
                    'png':'image/png', 'svg':'image/svg+xml', 'mp3':'audio/mpeg'}.get(name.rsplit('.')[-1]) or mimetypes.guess_type(name)[0]
            return self.reply(200, data, kind + ('; charset=utf-8' if kind.startswith('text/') else ''))
        if '.' not in path:
            html = ('<!doctype html><html lang="ko"><meta charset="utf-8"><title>목업 미포함</title>'
                    '<body style="font:15px sans-serif;padding:48px;color:#445"><h2>목업에 포함되지 않은 화면입니다.</h2>'
                    '<p>실시간 관제와 AI 실험 도구는 음성 서버가 있어야 동작합니다.</p>' + BADGE)
            return self.reply(200, html.encode(), 'text/html; charset=utf-8')
        self.reply(404, b'', 'text/plain')

    def owner_cookie(self):
        return ('mock_journey_' if PREVIEW else 'mock_owner_') + str(self.server.server_port)

    def token(self, cookie):
        found = re.search(rf'(?:^|; ){cookie}=([\w-]+)', self.headers.get('Cookie', ''))
        return found[1] if found else ''

    def preview_request(self, path, token, body):
        if self.command != 'POST' or self.headers.get('X-Callharu') != '1':
            raise Problem(403, '허용되지 않은 요청입니다.')
        action = 'logout' if path == '/api/logout' else body.get('action')
        cookie = self.owner_cookie()
        extra = []
        with lock:
            if action == 'reset':
                preview_users.pop(token, None)
                result = dict(stage='new')
                extra = [('Set-Cookie', f'{cookie}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')]
            else:
                user = preview_users.get(token)
                if not user:
                    user = dict(signed=False, current=None, linked=[])
                result = preview_action(user, action, body)
                if action in ('login', 'join'):
                    preview_users.pop(token, None)
                    fresh = secrets.token_urlsafe(32)
                    preview_users[fresh] = user
                    extra = [('Set-Cookie', f'{cookie}={fresh}; Path=/; HttpOnly; SameSite=Strict; Max-Age={MONTH}')]
        self.reply(200, json.dumps(result).encode(), 'application/json', extra)

    def handle_request(self):
        url = urlsplit(self.path)
        size = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(size)
        if not (url.path.startswith(('/api/', '/policy-auth/', '/project-')) or url.path == '/admin/ready'):
            return self.page(url.path)
        extra = []
        try:
            body = json.loads(raw or b'{}')
            if not isinstance(body, dict):
                raise ValueError
            staff = url.path.startswith('/policy-auth/') or url.path in ('/api/leads', '/api/desk', '/api/desk/login', '/api/desk/logout')
            # Cookies ignore the port, so each copy of the mockup keeps its own.
            cookie = 'mock_staff_out' if staff else self.owner_cookie()
            token = self.token(cookie)
            account = None if staff else owner(token)
            if PREVIEW and not staff:
                if url.path in ('/api/member', '/api/logout'):
                    return self.preview_request(url.path, token, body)
                user = preview_users.get(token)
                account = user['current'] if preview_stage(user) == 'owner' else None
                if not account and url.path != '/api/haru-options':
                    raise Problem(401, '로그인 후 매장을 연결해 주세요.')
                if url.path in ('/api/login', '/api/join'):
                    raise Problem(403, '목업 전용 로그인을 이용해 주세요.')
            out = token == '1' if staff else not account
            if out and url.path in ('/api/me', '/api/leads', '/api/desk'):
                raise Problem(401, '로그인이 필요합니다.')
            texting = url.path == '/api/member' and body.get('action') == 'code'
            if url.path == '/api/member':
                # Another website open in the browser must not be able to send paid messages.
                host = self.headers.get('Host', '')
                if (host.rsplit(':', 1)[0] not in ('127.0.0.1', 'localhost') or self.headers.get('X-Callharu') != '1'
                        or self.headers.get('Origin') not in (None, 'http://' + host) or self.command != 'POST'):
                    raise Problem(403, '허용되지 않은 요청입니다.')
                if texting and not re.fullmatch(r'010\d{8}', str(body.get('phone'))):
                    raise Problem(422, '휴대폰 번호를 확인해 주세요.')
            if url.path == '/api/member':
                body['account'] = account
            with nullcontext() if texting else lock:
                if account and account != current and url.path not in ('/api/member', '/api/login', '/api/join', '/api/logout'):
                    enter(account)
                result, signed = (sms.send(body['phone']), None) if texting else respond(self.command, url.path, {k: v[0] for k, v in parse_qs(url.query).items()}, body)
                if out and url.path == '/policy-auth/status':
                    result = dict(result, user=None)
                data, status = json.dumps(result, ensure_ascii=False).encode(), 200
                fresh = sign(token, signed) if signed is not None and not staff else ''
            if signed is not None and not staff:
                extra = [('Set-Cookie', f'{cookie}={fresh}; Path=/; HttpOnly; SameSite=Strict; Max-Age={MONTH if signed else 0}')]
            elif signed is not None:
                extra = [('Set-Cookie', f'{cookie}=1; Path=/; SameSite=Strict' + ('; Max-Age=0' if signed else ''))]
        except Problem as error:
            status, data = error.status, json.dumps({'detail': error.detail}, ensure_ascii=False).encode()
        except (ValueError, KeyError, TypeError):
            status, data = 422, json.dumps({'detail': '입력 내용을 확인해 주세요.'}, ensure_ascii=False).encode()
        self.reply(status, data, 'application/json; charset=utf-8', extra)

    do_GET = do_POST = handle_request


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('port', nargs='?', type=int)
    parser.add_argument('--preview', action='store_true', help='고객과 점주 화면 전환 체험')
    args = parser.parse_args()
    port = args.port or (8043 if args.preview else 8030)
    if args.preview:
        enable_preview()
    else:
        restore(ROOT / 'data' / f'mockup-accounts-{port}.json')
    class MockupServer(ThreadingHTTPServer):
        # On Windows SO_REUSEADDR can bind a second listener to the active preview.
        allow_reuse_address = os.name != 'nt'

    try:
        server = MockupServer(('127.0.0.1', port), Handler)
    except OSError as exc:
        import errno
        if not args.preview or exc.errno != errno.EADDRINUSE:
            raise
        from http.client import HTTPConnection
        from contextlib import closing
        with closing(HTTPConnection('127.0.0.1', port, timeout=3)) as client:
            client.request('GET', '/')
            response = client.getresponse()
            if response.status == 200 and b'/mockup/preview.js' in response.read(4096):
                print(f'목업이 이미 실행 중입니다. http://127.0.0.1:{port}/')
                sys.exit(0)
        raise
    print(f'목업 http://127.0.0.1:{port}/{"" if PREVIEW else "app"}  (종료 Ctrl+C)', flush=True)
    server.serve_forever()
