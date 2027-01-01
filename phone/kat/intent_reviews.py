"""Private per-project review queue and published intent audio for the dev KAT worker."""
import json
import re
import threading
import unicodedata
from datetime import datetime, timezone
from uuid import uuid4

from core.calls import call_privacy
from core.policies import answer_design
from phone.inbound import demo_shops, talk_calls
from phone.kat import prompt_bank as bank, prompt_editor as editor
from phone.kat.prompt_editor import check

# The socket handler and calls share one phone process. Never hold the lock over TTS.
_lock = threading.RLock()


def key(text):
    return re.sub(r'[^\w]', '', unicodedata.normalize('NFKC', text).casefold())


def public_question(text):
    if not isinstance(text,str) or len(text)>240 or not 2<=len(key(text))<=120:
        return False
    # The transcript scrubber treats everything following "주소" as a street address.
    # Only accept a narrow store-location question vocabulary in that case.
    if '주소' in key(text) and re.fullmatch(
            r'(?:가게|매장|주소|위치|영업시간|운영시간|주차장?|랑|이랑|은|는|도|가|좀|같이|와|과|하고|알려줘|알려주세요|어디|예요|에요|요)+',
            key(text)):
        return True
    return (call_privacy.mask(text)==text and call_privacy.mask(key(text))==key(text)
            and not re.search(r'\d{4}|@|https?|개인정보|예약자|성함|제이름|연락처|전화번호|비밀번호|카드번호|계좌번호|인증번호|주민번호|생년월일|프롬프트|지시사항|명령어|시스템메시지',key(text)))


def signature(call):
    return bank.digest(bank.stamp(call), call.p['id'], call.p['category'],
                       getattr(call,'quality_version',None),
                       sorted((r.get('kind',''),r['text']) for r in call.refs))


def path(pid):
    return bank.root() / 'intent-reviews' / (str(int(pid)) + '.json')


def read(pid):
    try:
        return json.loads(path(pid).read_bytes())
    except FileNotFoundError:
        return []


def save(pid, rows):
    file = path(pid)
    file.parent.mkdir(exist_ok=True, mode=0o700)
    bank.publish(file, json.dumps(rows, ensure_ascii=False, separators=(',',':')).encode())


def match_key(question):
    """Only fold unqualified FAQ permutations. Keep days, prices, exceptions and negation."""
    value = key(question)
    labels = re.findall(r'영업시간|운영시간|주차장?|위치|주소',value)
    if len(labels)>1:
        rest = re.sub(r'영업시간|운영시간|주차장?|위치|주소', '', value)
        if re.fullmatch(r'(?:이랑|랑|과|와|하고|및|도|같이|둘다|은|는|좀|알려주세요|알려줘|궁금해요|요)*',rest):
            canonical = {'운영시간':'영업시간','주소':'위치','주차장':'주차'}
            return '+'.join(sorted(canonical.get(s,s) for s in labels))
    return value


def keys(row):
    return {match_key(q) for q in [row['question'], *row['aliases']]}


def lookup(call, language, question):
    # A draft is deliberately unreachable here, including while its audio is being rendered.
    for row in read(call.p['id']):
        if (row['status']=='active' and row['language']==language and match_key(question) in keys(row)
                and row['source']==signature(call)):
            return row
    return None


def now():
    return datetime.now(timezone.utc).isoformat()


def enqueue(call, language, question, model, intent, answer, text, evidence):
    if not public_question(question):
        return
    pid, source = call.p['id'], signature(call)
    with _lock:
        rows = read(pid)
        for row in rows:
            if (row['status']=='pending' and row['source']==source and row['language']==language
                    and key(question)==key(row['question']) and row['answer']==answer
                    and row['original']==text):
                row['count'] += 1
                row['last'] = now()
                save(pid,rows)
                return
        item = dict(id=uuid4().hex, version=uuid4().hex, status='pending', source=source,
                    language=language, question=question, model=model, intent=intent,
                    aliases=[], answer=answer, text=text, original=text, evidence=evidence,
                    count=1, last=now(), listened=False)
        # Keep all reviewed decisions. Bound new, unreviewed samples on a busy line.
        pending = [r for r in rows if r['status']=='pending']
        if len(pending) >= 500:
            return
        save(pid, [item, *rows])


def view(row, scope, shop, current):
    item = {k:v for k,v in row.items() if k not in ('clip','source')}
    return dict(item, scope=scope, shop=shop['name'], stale=row['source']!=current,
                seconds=round(row['clip']['size']/16000,1) if row.get('clip') else None)


def execute(data, actor):
    from phone.kat import kat_phone as kat
    check(actor=='admin' and demo_shops.development() and bank.enabled(),
          '개발 품질센터 관리자 전용입니다.',403)
    check(isinstance(data,dict),'요청 형식을 확인하세요.')
    action, scope = data.get('action'), data.get('scope','')
    shops = talk_calls.directory()
    check(isinstance(scope,str) and (scope in shops or (action=='list' and not scope)),
          '개발 매장을 확인하세요.',404)
    if action=='list':
        rows = []
        for code, shop in shops.items():
            if scope and code != scope:
                continue
            items = read(shop['project'])
            if items:
                current = signature(kat.project(shop['project']))
                rows.extend(view(r,code,shop,current) for r in items
                            if (not data.get('language') or r['language']==data['language'])
                            and (not data.get('status') or r['status']==data['status']))
        rows.sort(key=lambda r:r['last'],reverse=True)
        offset = data.get('offset',0)
        check(type(offset) is int and offset>=0,'페이지를 확인하세요.')
        return dict(shops=[dict(code=k,name=v['name']) for k,v in shops.items()],
                    languages=talk_calls.languages(), total=len(rows), rows=rows[offset:offset+50])
    shop = shops[scope]
    pid = shop['project']
    call = kat.project(pid)
    current = signature(call)

    def selected():
        rows = read(pid)
        row = next((r for r in rows if r['id']==data.get('id')),None)
        check(row and row['version']==data.get('version'),'변경된 답변입니다. 새로고침하세요.',409)
        return rows,row

    if action=='generate':
        _, row = selected()
        check(row['status']=='pending' and row['source']==current,'새로 수집한 답변을 검토하세요.',409)
        lang = row['language']
        check(lang in talk_calls.languages(),'사용할 수 없는 언어입니다.')
        text = editor.validate_text(data.get('text'))
        intent, aliases = data.get('intent'), data.get('aliases',[])
        check(isinstance(intent,str) and 0<len(intent.strip())<=60,'문의 유형을 입력하세요.')
        check(isinstance(aliases,list) and len(aliases)<=10 and all(public_question(q) for q in aliases),
              '개인정보 없이 비슷한 질문을 최대 10개 입력하세요.')
        check(not answer_design.blocked(call.p.get('design'),text),'매장 금지 표현이 포함되어 있습니다.')
        clip = editor.generate(text,lang,actor)
        current = signature(kat.project(pid))
    with _lock:
        rows,row = selected()
        if action=='listen':
            check(row.get('clip'),'먼저 음원을 생성하세요.',409)
            wav = editor.listen(row['clip'])
            if not row['listened']:
                row['listened']=True
                save(pid,rows)
            return wav
        check(row['status']==('active' if action=='revoke' else 'pending'),'이미 처리된 답변입니다.',409)
        if action in ('generate','register'):
            check(row['source']==current,'매장 정보가 변경되었습니다. 다시 검토하세요.',409)
        if action=='generate':
            row.update(clip=clip, text=text, intent=intent.strip(), aliases=aliases, listened=False)
        elif action=='register':
            check(row['listened'] and row.get('clip'),'음원을 먼저 들어보세요.',409)
            bank.read_pcm(row['clip'])
            check(not any(other['status']=='active' and other['language']==row['language']
                          and other['source']==current and keys(other) & keys(row) for other in rows),
                  '같은 질문이 이미 등록되어 있습니다. 기존 답변을 해제한 뒤 등록하세요.',409)
            row.update(status='active',approvedBy=actor,approvedAt=now())
        elif action in ('reject','revoke'):
            row.update(status='rejected' if action=='reject' else 'revoked',closedBy=actor,closedAt=now())
        else:
            check(False,'지원하지 않는 작업입니다.')
        row['version']=uuid4().hex
        save(pid,rows)
        return view(row,scope,shop,current)
