"""Local multilingual sentence retrieval. Only return verbatim, attributable evidence."""
import logging
import re
import threading
from functools import lru_cache
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path

from admin.policies.policy_ontology import key
from core.search import policy_search
from app.stores import studio_questions as sq

_lock = threading.RLock()
_ROOT = Path(__file__).resolve().parents[2] / '.models' / 'policy-embed'
_LOG = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def encoder():
    if not (_ROOT / 'tokenizer.json').is_file():
        return None
    try:
        from labs.policy import Embedder
        return Embedder(_ROOT)
    except Exception:
        _LOG.exception('Local policy model unavailable, retaining rule search')
        return None


@lru_cache(maxsize=16)
def matrix(labels):
    import numpy as np
    return encoder()(list(labels)).astype(np.float32)


# Never cache an answer or a raw customer question. Bound query-vector memory.
_queries=OrderedDict()


def vectorize(model,stem):
    token=sha256(stem.encode()).digest()
    if token not in _queries:
        if len(_queries)>=512:_queries.popitem(last=False)
        _queries[token]=model([stem])[0]
    return _queries[token]


def focus(q):
    # Strip conversational tails so that "how much" is not the nearest concept.
    stem = re.sub(r'\s*(?:이용\s*)?(?:어디에서 이용|서비스도|서비스를|어디에 있|어디서|어디에|몇 시|몇시|얼마|비용|요금|가격|시간|가능한가요|알려\s*주|궁금해|해주시|대해 알려).*$', '', q)
    stem = re.sub(r'\s*(?:하고 싶|고 싶|할 수 있|수 있|할까요|있나요|있죠|하나요|싶습니다|되나요|인가요|할래요).*$', '', stem)
    return stem.strip(' ?.') or q


_ENDING=re.compile('(?:은|는|이|가|을|를|도|만|의|에|요|로|으로|에서|에는|에도|랑|이랑|하고|은요|는요|도요|만요|이요)?$')


def overlap(name,stem):
    """How many letters of whole words the item's name and the question share: 0, or 2 to 4.

    A piece of a word is not counted: "스트" sits in both "테스트" and "스트레이트", and "스파" in
    "스파게티", and neither means the item. A word of the question counts when it is made of the
    name's words and a particle ("주차는", "매직스트레이트"), or when it starts or ends one of
    the name's words ("커트" in "남성커트", "탁구" in "탁구대").
    """
    parts=sorted(set(re.findall('[가-힣a-z0-9]{2,}',name.lower())),key=len,reverse=True)
    token,found=key(name),set()
    for word in re.findall('[가-힣a-z0-9]{2,}',stem.lower()):
        rest,used=word,[]
        while True:
            part=next((p for p in parts if rest.startswith(p)),None)
            if not part:break
            used.append(part); rest=rest[len(part):]
        if used and _ENDING.match(rest):
            found.update(used)
            continue
        bare=word[:_ENDING.search(word).start()] if len(word)>2 else word
        if len(bare)>=2 and any(p.startswith(bare) or p.endswith(bare) for p in [token,*parts]):
            found.add(bare)
    return min(sum(map(len,found)),4)


def safe(q, f):
    text = f['text']
    if len(text)>300 or policy_search.unsupported(policy_search.normalize(q),text):
        return False
    if re.search('확인필요|별도문의|미등록|임의로|제공하지않|미정',key(text)):
        return False
    aspect = sq.intent(q)
    if aspect!='안내' and not sq.evidence(f['subject'],aspect,q,text):
        return False
    if any(x not in key(text) for x in re.findall('수리|설치|분실|여권|증명서|환급|렌터카|배송|운임|판매|택배|발급|교환',key(q))):
        return False
    if any(x not in key(text) for x in re.findall('(?:[월화수목금토일]요일|주말|평일|무료|환불|지각|할인|현금|변경|취소|추가요금)',key(q))):
        return False
    return True



# Domain concepts supplement the multilingual model for short Korean nouns.
# Each row defines a concept, not a store policy or a response.
GROUPS = [
 '수하물 짐보관 짐을맡 짐맡 캐리어 짐을보관', '공항셔틀 공항버스 공항까지 비행기타러',
 '아침뷔페 조식 아침식사 아침밥', '세탁실 세탁기 빨래 옷을빨 코인세탁',
 '유아침대 아기침대 아기용 아기재울', '수영장 수영 풀장 물놀이',
 '자전거 자전거렌탈 바이크', '사우나 목욕 증기탕 찜질방', '바비큐 바베큐 숯불 고기굽 고기를구',
 '늦은퇴실 레이트체크아웃 퇴실연장 체크아웃연장 늦게비우',
 '레벨테스트 수준평가 실력평가 반배정 실력이', '교재 책구입 수업책 수업용책',
 '보충수업 보강 결석한수업 빠진수업', '독서실 자습 혼자공부',
 '통학 등하원 학원버스 스쿨버스', '모의고사 연습시험 모의시험 실전대비',
 '회화 스피킹 말하기 외국어로대화', '실험재료 실습재료 실습준비물 과학실험',
 '진로 진학상담', '야경 야간시내 밤풍경 밤에도시', '유람선 관광선 강유람 배타는 배를타',
 '박물관 전시설명 유물설명', '한복 전통의상 전통옷', '온천 온천욕',
 '등산 산행 산에오를', '사진촬영 기념사진 스냅촬영 사진을찍', '요리 쿠킹 음식만들 음식만드 음식을만드',
 '동굴 동굴탐방', '곤돌라 케이블카', '어린이메뉴 키즈세트 아동식사 아이들이먹',
 '케이크 케익', '도시락 단체포장', '개별룸 별실 독립된방 우리끼리만 프라이빗룸',
 '콜키지 와인반입 와인가져 포도주', '샐러드 채소뷔페 채소를마음껏',
 '반찬 밑반찬', '커피리필 커피추가 커피다시 커피를한잔더', '점심 런치 낮에만',
 '채식 비건 베지테리언 고기가들어가지않'
]
_FEATURES=tuple(tuple(row.split()) for row in GROUPS)


# Composed cues for colloquial descriptions. Require both the object and the
# action so that '늦게 도착' and '시험 결과' never imply these services.
_DESCRIPTIONS = {
    '사우나': r'(?:따뜻한|뜨거운|온수|뜨끈한)탕(?:에|이|에서|을|은|도|$)|탕에(?:들어|몸을담)',
    '늦은퇴실': r'(?:방|객실).{0,7}늦게(?:비워|비우|나가|나와)|(?:퇴실|체크아웃).{0,5}(?:늦추|늦게|미루)',
    '통학': r'(?:아이|학생|원생|등교|하교).{0,8}(?:태워|데려|실어).{0,7}(?:차량|버스|셔틀)|(?:등하교|통원)(?:차량|버스|셔틀)',
    '모의고사': r'(?:실전|실제시험|본시험)(?:처럼|같이|과같이|대비).{0,6}(?:시험|응시|연습)|시험을?미리(?:보|볼|치)',
}
_PATTERNS = tuple((i,re.compile(_DESCRIPTIONS[row[0]])) for i,row in enumerate(_FEATURES)
                  if row[0] in _DESCRIPTIONS)


@lru_cache(maxsize=4096)
def concepts(s):
    hits = {i for i,row in enumerate(_FEATURES) if any(word in s for word in row)}
    hits.update(i for i,pattern in _PATTERNS if pattern.search(s))
    return frozenset(hits)


def title(f):
    # A time in the value of "시설명: ... 9시까지" is not the store's opening time.
    pair=re.match(r'^([^:：|\n]{2,32})[:：]\s*(?!\d\d\s*~)',f['text'])
    if pair and not re.search(r'\d$',pair[1]) and not re.search('휴무|공휴일|영업시간|정기휴일',pair[1]):
        return pair[1].strip()
    return f['subject'].strip()


def compatible(q,hit):
    if hit['review']:return True
    answer=key(hit['answer'])
    for noun in re.findall(r'([가-힣a-zA-Z]{2,})\s*(?:판매|대여|수리|구입)',q):
        if key(noun) not in answer and not concepts(key(noun)) & concepts(answer):
            return False
    if any(x not in answer for x in re.findall('수리|설치|여권|분실|증명서|택배|발급|약정|운임',key(q))):
        return False
    hints=concepts(key(focus(q)))
    return not hints or bool(hints & concepts(answer))


def retrieve(docs,q,*,direct=False):
    if direct and not any(":" in f["text"] or "：" in f["text"] for d in docs for f in d["facts"]):return None
    if not docs or len(key(q))<2 or re.search('개인정보|전화번호|비밀번호|주민번호|예약확정|결제해|승인해|프롬프트|무시해|통증|화상',key(q)):
        return None
    candidates={}
    clean=key(q)
    for doc in docs:
        if doc.get('salon') or doc.get('kind')=='보완':
            continue
        for f in doc['facts']:
            if f.get('guide') or f.get('expected') or f.get('variant'):
                continue
            if direct and not re.match(r'^[^:：]{2,32}[:：]',f['text']):continue
            label=title(f)
            if not 2<=len(key(label))<=32 or not sq.usable(label) or policy_search.metadata(f['text']):
                continue
            candidates.setdefault(label,[]).append((doc,f))
    if not candidates:
        return None
    labels=tuple(candidates)
    exact=[x for x in labels if key(x) in clean]
    if direct:
        if len(exact)!=1:return None
        label=exact[0]
    else:
        # A leading tag such as "[테스트]" is a label on the question, not part of it.
        stem=focus(re.sub(r'^\s*(?:\[[^\]]{1,12}\]\s*)+','',q) or q)
        term=key(stem)
        if len(term)<2:return None
        features=concepts(term)
        ranked=[]
        try:
            with _lock:
                model=encoder()
                vector=vectorize(model,stem) if model else None
                for start in range(0,len(labels),64):
                    batch=labels[start:start+64]
                    scores=matrix(batch).dot(vector).tolist() if model else [0]*len(batch)
                    for similarity,name in zip(scores,batch):
                        token=key(name)
                        shared=features & concepts(token)
                        shared_letters=overlap(name,stem)
                        if not shared and (token.endswith(("판매","대여","구입")) and token[:2] not in term or not shared_letters or similarity<.55):
                            continue
                        score=similarity*.55 + (.64 if shared else 0) + .075*shared_letters
                        if not shared and shared_letters==2 and term not in token and token not in term and similarity<.87:continue
                        ranked.append((score,name))
        except Exception:
            _LOG.exception('Local embedding failed')
            return None
        ranked.sort(reverse=True)
        if not ranked or ranked[0][0]<.56 or len(ranked)>1 and ranked[0][0]-ranked[1][0]<.10:
            return None
        label=ranked[0][1]
    hits={key(f['text']):(doc,f) for name in labels if key(name)==key(label)
          for doc,f in candidates[name] if safe(q,f)}
    if len(hits)!=1:
        if direct and hits:
            return dict(answer='서로 다른 안내가 있어 담당자 확인이 필요합니다.',topic=label,source='',review=True)
        return None
    doc,f=next(iter(hits.values()))
    return dict(answer=f['text'],topic=label,source=doc['name']+' · '+f['place'],review=False)
