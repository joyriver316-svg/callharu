"""Customer-owned, source-linked facts for the Callharu studio."""
import base64
from app.stores import studio_gaps
from core.search import policy_search
from app.stores import studio_questions, salon
import sys
import json
import re
from types import SimpleNamespace
from fastapi import HTTPException, Request
from admin.policies.policy_ontology import PolicyOntology, key

SCHEMA=salon.SCHEMA+"""
CREATE TABLE IF NOT EXISTS studio_sources(
 id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER NOT NULL,name TEXT,kind TEXT,created INTEGER,facts TEXT);
CREATE INDEX IF NOT EXISTS studio_owner ON studio_sources(uid,id);
"""
ALIASES={
 '영업시간':['운영시간','진료시간','영업 시간','몇 시','몇시','문 열','문 닫','오픈','마감','언제 열'],
 '휴무일':['쉬는 날','정기휴일','휴일','쉬나요','쉬어요','정기휴무','휴무','쉽니다','문 닫는 날'],
 '남성 커트':['남자 커트','남성 컷','남자 컷','남자 머리','남성컷트','남자컷트'],
 '여성 커트':['여자 커트','여성 컷','여자 컷','여자 머리','여성컷트','여자컷트'],
 '예약 취소':['예약을 취소','취소 기한','취소할','취소 가능','예약취소'],
 '예약 변경':['예약을 변경','시간 변경','예약을 바꾸','예약일 변경'],
 '환불':['환급','돌려받','돌려주','환불금'],
 '잔금':['남은 금액','남은 여행비','나머지 금액','잔액','장금'],
 '계약금':['계약 금액','선금'],'주차':['주차장','주차비'],'할인':['감면'],
 '배송':['택배','발송'],'교환':['교체'],'주소':['위치','찾아가는 길','어디에 있'],
 '반품':['반송'],'준비물':['가져가야','필요 서류'],'예약금':['예약 보증금'],
 '결제 수단':['결제 방법','카드 결제','현금 결제'],'체크인':['입실'],'체크아웃':['퇴실'],'조식':['아침 식사'],'위약금':['취소 수수료']
}
PRICE=r'(?:\d[\d,.]*|[일이삼사오육칠팔구십백천만]+)\s*(?:만|천|백)?\s*원'
DAY=r'[월화수목금토일]요일'


def split_rows(rows):
    for row in rows:
        text=re.sub(r'^\s*(?:[•●※-]|\d+[.)]\s+)','',row['text']).strip()
        for part in re.split(r'(?<=[.!?])\s+|(?<=고요)\s+|(?<=이고)\s+(?=여자|여성|남자|남성)|,\s+(?=(?:여자|여성|남자|남성|예약|영업시간|휴무일))',text):
            if key(part):yield dict(place=row['place'],text=part.strip())


def build(rows):
    parts=[r for r in split_rows(rows) if not policy_search.metadata(r["text"])]
    if not parts or len(parts)>2000:raise HTTPException(422,'내용을 확인하세요. 자료당 최대 2,000문장입니다.')
    chunks=[SimpleNamespace(id=i,text=r['text'],label=r['place'],page=None) for i,r in enumerate(parts)]
    graph=PolicyOntology(chunks,generic=True)
    facts=[]
    for i,r in enumerate(parts):
        t=r['text']
        k=key(t)
        subject=value=''
        pair=re.match(r'^(.{1,48}?)\s*(?:[:：](?!\d\d(?:\s|$))| / )\s*(.+)$',t)
        if not pair:pair=re.match(r'^(.{1,40}?)(?:은|는|이|가)\s+(.+)$',t)
        if pair:
            subject=re.sub(r'^(?:서비스|질문|항목|구분|대상)\s+','',pair[1]).strip()
            value=re.sub(r'^(?:가격|금액|요금|답변|내용)\s+','',pair[2]).strip()
        terms=[name for name,aliases in ALIASES.items() if any(key(x) in k for x in (name,*aliases))]
        price=re.search(PRICE,t)
        if price and not subject:subject=t[:price.start()].strip(' :-')
        if not terms and re.search('시부터|시까지|[0-9]:[0-9]',t):terms=['영업시간']
        if not terms and '쉬' in t and re.search(DAY,t):terms=['휴무일']
        if '영업시간' in terms and '휴무일' in terms:terms.remove('영업시간')
        if terms and (not subject or terms[0] in ('남성 커트','여성 커트','휴무일','영업시간')):
            subject=terms[0]
        if not subject:subject=' '.join(t.split()[:3])[:38]
        if not key(subject):subject=t[:38]
        predicate='안내'
        if subject=='휴무일':predicate='쉬는 날'
        elif subject=='영업시간':predicate='운영 시간'
        elif price:predicate='가격'
        elif '까지' in t:predicate='기한'
        elif '가능' in t:predicate='가능 조건'
        if not value or subject in ('휴무일','영업시간') and not pair:
            value=t
        if subject=='휴무일' and re.search(DAY,t):value=t
        if predicate=='가격' and price:
            if not t[price.end():].strip(' .') and not pair:value=price[0]
            value=re.sub(r'이고[.]?$','',value)
            t=re.sub(r'원이고[.]?$','원입니다.',t)
            r=dict(r,text=t)
        aliases=set(terms+list(graph.matches(t)))
        for term in list(aliases):
            aliases.update(ALIASES.get(term,[]))
            if term in graph.concepts:aliases.update(graph.concepts[term].aliases)
        aliases.discard(subject)
        facts.append(dict(subject=subject,predicate=predicate,object=value,aliases=sorted(aliases),**r))
    return facts


def sources(db,uid):
    result=[]
    for row in db.execute('SELECT id,name,kind,created,facts FROM studio_sources WHERE uid=? ORDER BY id DESC',(uid,)):
        result.append(dict(row,facts=json.loads(row['facts'])))
    policy=salon.active(db,uid)
    if policy:result.append(policy)
    return result


def display_sources(db,uid):
    docs=sources(db,uid)
    for doc in docs:
        if doc.get('salon') or doc['kind']=='보완':continue
        doc['facts']=[f for f in doc['facts'] if not policy_search.metadata(f['text'])]
        for f in doc['facts']:
            labels=policy_search.classify(f['text'])
            if labels:
                f['subject']=' · '.join(labels)
                f['predicate']='가격' if policy_search.MONEY.search(f['text']) else '안내'
                f['object']=f['text']
        doc['suggestions']=list(dict.fromkeys(label for f in doc['facts'] for label in policy_search.classify(f['text'])))
    return docs


def lookup(docs,question):
    match=policy_search.search(docs,question)
    if match:return match
    q=key(question)
    if not q:return None
    normalized=policy_search.normalize(q)
    groups={}
    for doc in docs:
        for f in doc['facts']:
            if f.get('variant') or policy_search.metadata(f['text']):continue
            if not f.get('expected') and not f.get('guide') and policy_search.weak_match(normalized,f['text']):continue
            if f.get('expected'):
                if key(f['question'])==q:return dict(review=False,answer=f['text'],source=doc['name'],topic=f['subject'])
                continue
            name=key(f['subject'])
            if f.get('guide'):
                terms=studio_gaps.phrases(f['guide'])
                if any(t in q for t in terms):
                    groups.setdefault((name,f['predicate']),[]).append((100,f,doc['name']+' · '+f['place']))
                    continue
            text=key(f['text'])
            score=max((len(key(term)) for term in [f['subject'],*f['aliases']] if len(key(term))>=2 and key(term) in q),default=0)
            if name in ('남성커트','여성커트') and re.search('커트|컷|머리',q) and not re.search('남자|남성|여자|여성',q):
                score=max(score,2)
            if name=='휴무일' and re.search(DAY,q) and re.search('영업|열|쉬|가능|하나요|되나요|갈수|가도|방문',q):
                score=max(score,3)
            if name=='영업시간' and re.search('쉬는날|휴무',q):continue
            if not score and len(name)>=2 and len(q)>=2 and any(
                    name.startswith(q[:n]) and q[n:] and re.match('은|는|이|가|얼마|어디|언제|가능',q[n:])
                    for n in range(min(len(name),len(q)-1),1,-1)):
                score=2
            if not score:
                score=max((len(w) for w in re.findall('[가-힣a-z0-9]{2,}',question.lower())
                           if w in name and w not in ('얼마','시간','언제','됩니다','가능','있나요','어떻게','문의','대해','알려','주세요','해요','하고','돼요','하는','하나요')),default=0)
            if not score:continue
            score+=sum(3 for d in re.findall(DAY,q) if d in text)
            group=groups.setdefault((name,f['predicate']),[])
            group.append((score,f,doc['name']+' · '+f['place']))
    if not groups:return None
    matches=[]
    for group in groups.values():
        best=max(t[0] for t in group)
        hits={key(f['object']):(score,f,src) for score,f,src in group if score==best}
        matches.append((best,len(hits),next(iter(hits.values()))))
    matches.sort(key=lambda x:-x[0])
    answers=[];refs=[];topics=[]
    for score,count,(_,f,src) in matches:
        if matches[0][0]>=100 and score<100 and any(key(t) in key(f['subject']) or key(t) in key(f['text']) for t in topics):continue
        if score<matches[0][0] and not (key(f['subject']) in q or
                any(key(a) in q for a in f['aliases']) or f['subject']=='휴무일' and re.search(DAY,q)):continue
        if count>1:
            return dict(answer='관련 안내가 여러 개여서 정확한 조건을 확인해야 합니다. 담당자에게 문의해 주세요.',topic='조건 확인',review=True,source=src)
        if len(answers)>=3:break
        sentence=f['text']
        if f.get('guide'):
            sentence=f['object']
        elif ' / ' in sentence or re.match(r'^[^:：]+[:：]',sentence) and not re.search(r'\d:\d',sentence):
            sentence=f['subject']+' 안내입니다. '+f['object']
        if len(sentence)>300:continue
        if sentence not in answers:
            answers.append(sentence.rstrip('. ') + '.')
            refs.append(src);topics.append(f['subject'])
    if '휴무일' in topics and re.search(DAY,q):
        pos=topics.index('휴무일')
        for items in (topics,answers,refs):items.insert(0,items.pop(pos))
    if answers:return dict(answer=' '.join(answers),topic=' · '.join(topics),review=False,source=' / '.join(refs))


def install(portal):
    studio_questions.install(portal,sys.modules[__name__])
    def audit(db,uid,profile,docs):
        from app.stores import studio_learning as learning
        learned=learning.read(db,uid,learning.version(profile,docs))
        from core.stores.store_guidance import bind
        return studio_gaps.audit(portal,bind(db,uid,profile),docs,studio_questions.load(db,uid),learned)

    @portal.app.post('/api/studio-guide')
    def guide(request:Request):
        with portal.database() as db:
            uid,profile=portal.current(db,request)
            docs=sources(db,uid)
            report=audit(db,uid,profile,docs)
        return studio_gaps.prioritize(portal,profile,docs,report)

    @portal.app.post('/api/studio-answer')
    def answer(request:Request,data:dict):
        topic=portal.field(data,'topic',32)
        text=portal.field(data,'answer',250)
        method=portal.field(data,'method',8,choices=('음성','텍스트'))
        with portal.database(True) as db:
            uid,profile=portal.current(db,request)
            docs=sources(db,uid)
            fact=studio_gaps.supplement(profile,docs,topic,text,method,audit(db,uid,profile,docs))
            db.execute('INSERT INTO studio_sources(uid,name,kind,created,facts) VALUES(?,?,?,?,?)',
                       (uid,'보완 · '+topic,'보완',portal.now(),json.dumps([fact],ensure_ascii=False)))
            portal.studio_conversion.mark(db,uid,'policy',portal.now())
            check=audit(db,uid,profile,sources(db,uid))
            if not any(x['topic']==topic and key(text) in key(x['answer']) for x in check['passed']):
                raise HTTPException(422,'다른 정책과 겹쳐 이 답변을 확인하지 못했습니다. 등록한 자료와 학습 이력을 확인하세요.')
        return dict(topic=topic,check=check)

    @portal.app.post('/api/knowledge')
    def save(request:Request,data:dict):
        with portal.database() as db:uid,_=portal.current(db,request)
        kind=portal.field(data,'kind',10,choices=('문서','텍스트','음성'))
        name=portal.field(data,'name',140)
        if kind=='문서':
            from admin.policies.policy_center import extract
            try:
                raw=base64.b64decode(data.get('file',''),validate=True)
                rows=extract(name,raw)
            except ValueError as exc:raise HTTPException(422,str(exc) if len(str(exc))<140 else '문서 형식을 확인하세요.') from None
            except Exception:raise HTTPException(422,'문서를 읽지 못했습니다. 파일 형식과 암호 설정을 확인하세요.') from None
        else:
            text=data.get('text')
            if not isinstance(text,str) or not text.strip() or len(text)>20000:raise HTTPException(422,'내용은 1~20,000자로 입력하세요.')
            if kind=='음성':
                text=re.sub(r'(?<=요)\s*(?=매주|남자|여자|남성|여성|예약|영업|주차|환불)|(?<=니다)\s*(?=[가-힣])','\n',text)
            rows=[dict(place=f'{i}줄',text=t) for i,t in enumerate(text.splitlines(),1)]
        facts=build(rows)
        with portal.database(True) as db:
            if portal.current(db,request)[0]!=uid:raise HTTPException(401)
            if db.execute("SELECT count(*) FROM studio_sources WHERE uid=? AND kind!='보완'",(uid,)).fetchone()[0]>=30:
                raise HTTPException(422,'자료는 계정당 최대 30개입니다.')
            db.execute('INSERT INTO studio_sources(uid,name,kind,created,facts) VALUES(?,?,?,?,?)',
                       (uid,name,kind,portal.now(),json.dumps(facts,ensure_ascii=False)))
            portal.studio_conversion.mark(db,uid,'policy',portal.now())
        return dict(count=len(facts))

    @portal.app.post('/api/knowledge/{sid}')
    def remove(sid:int,request:Request):
        with portal.database(True) as db:
            uid,_=portal.current(db,request)
            if not db.execute('DELETE FROM studio_sources WHERE id=? AND uid=?',(sid,uid)).rowcount:raise HTTPException(404)
        return dict(ok=True)
