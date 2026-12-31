"""S03 offline salon FAQ retrieval and independent policy checks."""
import json
import re
import sys
import threading
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException

from quality import store as quality_store
from quality.s01 import live as quality_live
from quality.s02 import stt as quality_stt

ROOT = Path(__file__).resolve().parents[2]
FAQ = json.loads((ROOT / 'home/voices.json').read_text('utf8'))[:3]
ENGINES = ('semantic','keyword','sllm','llm','other')
LOCK = threading.Lock()
# Test queries are separate from indexed FAQ questions. Labels never enter retrieval.
CASES = [
    ('커트 가격', '머리 자르는 가격이랑 샴푸 포함 가격을 알려주세요'),
    ('예약 시간 변경', '예약한 시간을 다른 시간으로 변경 가능한가요?'),
    ('당일 예약금 환불', '당일 예약을 취소하면 예약금 환불이 되나요?'),
]
RULES = [
    [('커트 20,000원', r'(?:커트|컷|기본|자르)\D{0,12}(?<!\d)20000원'),
     ('샴푸 포함 25,000원',r'샴푸\D{0,12}(?<!\d)25000원')],
    [('전날까지 변경 가능',r'(?:전날|하루전|1일전).{0,12}(?:바꾸|바꿀|가능|변경할수있)'),
     ('당일 디자이너 확인',r'(?:당일|오늘).{0,12}디자이너.{0,10}(?:확인|문의)')],
    [('당일 예약금 환불 제한',r'(?:당일|오늘).{0,14}예약금.{0,12}(?:어려|어렵|불가|안됩|안돼|수없)'),
     ('예외는 담당자에게 문의',r'(?:예외|사정|사유).{0,15}담당자.{0,10}(?:문의|말씀|확인|연락)')],
]
CONFLICTS = [
    r'무료|공짜|추가요금|별도요금|아니|제외|할인',
    r'확인(?:이|은|할)?(?:불필요|필요없|없이|안해)|당일.{0,8}(?:바로|무조건|가능|확정)|전날.{0,10}(?:불가|안돼|없|불가능)',
    r'환불(?:이|은|해|됩니다|가능)?(?:가능|돼|됩|드립니다|드려|해드)|돌려(?:드려|드립|받을수있)|어렵지않|전액|무조건',
]


@lru_cache(maxsize=1)
def index():
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    from labs.policy import Embedder
    encoder=Embedder(quality_stt.PACK/'policy-embed')
    return encoder,encoder([item['question'] for item in FAQ])


def lookup(engine, question):
    if engine=='semantic':
        with LOCK:
            encode,matrix=index()
            scores=matrix@encode([question])[0]
        threshold=.35
    else:
        def grams(q):
            s=quality_stt.clean(q)
            return set(zip(s,s[1:]))
        query=grams(question)
        scores=[len(query & grams(item['question']))/len(query | grams(item['question'])) for item in FAQ]
        threshold=.06
    order=sorted(range(len(scores)),key=lambda i:scores[i],reverse=True)
    best=order[0]
    matched=scores[best]>=threshold and scores[best]-scores[order[1]]>=.025
    return (FAQ[best]['reply'] if matched else '담당자 확인이 필요합니다.',
            FAQ[best]['question'] if matched else '근거 부족',round(float(scores[best]),3))


def grade(case,answer):
    text=quality_stt.normalize(answer)
    missing=[label for label,pattern in RULES[case] if not re.search(pattern,text)]
    alerts=[]
    if case==0 and re.findall(r'\d+원',text)!=['20000원','25000원']:
        alerts.append('가격 누락·순서 변경 또는 다른 금액')
    if re.search(CONFLICTS[case],text):
        alerts.append('정책과 충돌할 수 있는 표현')
    if case and re.search(r'\d+(?:원|시|분|%)',text):
        alerts.append('기준에 없는 금액 또는 시각')
    if missing:
        state='실패'
    elif alerts:
        state='보류'
    else:
        state='통과'
    return dict(answer=answer,missing=missing,alerts=alerts,state=state)


def run(data:dict):
    try:
        ref=str(UUID(data['ref']))
        case=data['case']
        engines=data['engines']
        variant=data['variant']
        if type(case)!=int or not 0<=case<len(CASES) or variant not in ('original','alternate'):
            raise ValueError
        if not isinstance(engines,list) or not 1<=len(engines)<=len(ENGINES) or len(set(engines))!=len(engines):
            raise ValueError
        inputs=data.get('answers',{})
        if not isinstance(inputs,dict):
            raise ValueError
        for key in engines:
            if key not in ENGINES or (key not in ENGINES[:2] and not 1<=len(inputs[key].strip())<=600):
                raise ValueError
    except (KeyError,ValueError,TypeError,AttributeError):
        raise HTTPException(422,'사례, 모델과 답변을 확인하세요.')
    topic,alt=CASES[case]
    question=alt if variant=='alternate' else FAQ[case]['question']
    rows=[]
    for key in engines:
        if key in ENGINES[:2]:
            try:
                answer,evidence,score=lookup(key,question)
            except (ImportError,OSError,RuntimeError,ValueError):
                rows.append(dict(engine=key,state='오류'))
                continue
        else:
            answer,evidence,score=inputs[key].strip(),'직접 입력',None
        rows.append(dict(engine=key,evidence=evidence,score=score,**grade(case,answer)))
    states={r['state'] for r in rows}
    result='보류' if '오류' in states else '실패' if '실패' in states else '보류' if '보류' in states else '통과'
    item=dict(sector="미용실",scenario='S03',source='answer',rule='salon-1',case=case,topic=topic,variant=variant,
              question=question,reference=FAQ[case]['original'],criteria=[t for t,_ in RULES[case]],
              rows=rows,result=result)
    return quality_store.insert(ref,item)


def install(app):
    @app.get('/quality/cases')
    def cases():
        return quality_live.options()+[dict(sector="미용실",live=False,topic=t,alternate=q,original=FAQ[i]['question'],reference=FAQ[i]['original'])
                for i,(t,q) in enumerate(CASES)]

    app.post('/quality/answers')(run)
