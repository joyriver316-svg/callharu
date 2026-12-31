"""S06. One frozen set of questions per run. Never send labels to inference."""
import json
import re
import threading
import time
from contextlib import closing
from functools import lru_cache
from http.client import HTTPSConnection
from uuid import uuid4

from fastapi import HTTPException
from quality import direct
from quality.s01 import fixed
from quality.s01 import mic_llm as llm
from quality import store
from quality.s02 import stt

METHODS={'pattern':'Python · S01 패턴','embed':'임베딩 의미 검색','small':'Qwen3 0.6B','big':'Qwen3 8B','hybrid':'결합형 · Python → 임베딩 → 8B','gpt':'GPT-4o mini'}
LABELS=['기타','영업시간','휴무일','위치','주차','가격','소요시간','예약','예약 변경','예약 취소']
SEEDS=[
 '직원 연결 부탁드립니다','운영시간은 어떻게 되나요','정기 휴무가 언제인가요','매장 주소 알려주세요','주차할 수 있나요',
 '이용 요금은 얼마인가요','끝날 때까지 몇 분 걸리나요','새로 예약하고 싶어요','예약 날짜를 바꾸고 싶어요','잡아 둔 예약을 취소할게요']
SPECIAL={
 '미용실':('여성 커트 가격이 얼마예요?','뿌리 염색은 얼마나 걸려요?','펌을 다음 주로 미뤄 주세요.'),
 '네일아트':('손 젤 원컬러 얼마예요?','발 젤 원컬러 시간 알려주세요.','젤 네일 받는 날을 옮길 수 있나요?'),
 '병원':('초진 비용을 알고 싶어요.','건강검진은 몇 시간 잡아야 하나요?','내일 진료를 모레로 옮기고 싶어요.'),
 '여행사':('제주 패키지 일인당 비용이 궁금해요.','공항에서 호텔까지 이동 시간이 얼마나 되죠?','출발일을 하루 앞당길 수 있을까요?'),
 '주차장':('종일권은 얼마죠?','출차 정산에 얼마나 걸릴까요?','맡기기로 한 차를 하루 늦게 입고해도 될까요?'),
 '숙박업':('주말 더블룸 숙박비가 궁금해요.','체크인 절차는 몇 분 정도 걸리죠?','숙박 날짜를 이틀 늦추고 싶어요.'),
 '학원':('한 달 수강료가 어떻게 돼요?','한 수업은 몇 분인가요?','잡아 둔 상담 시간을 변경하고 싶습니다.'),
 '음식점':('점심 정식 얼마죠?','음식 나오는 데 몇 분 걸려요?','저녁 여섯 시 예약을 일곱 시로 미뤄 주세요.'),
 'CS 콜센터':('유상 수리 요금이 궁금합니다.','반품 처리에 며칠 걸리나요?','상담 전화 약속을 다른 날로 바꿔 주세요.')}
LOCK=threading.Lock()
PROGRESS={}


def cases(sector):
    a,b,c=SPECIAL[sector]
    return [('영업시간 알려주세요.',1),('차를 가져가도 되나요?',4),(a,5),(b,6),(c,8),
            ('예약한 건 없던 일로 해 주세요.',9),('어디로 찾아가야 하죠?',3),('사람이랑 통화하고 싶습니다.',0),
            ('정기 휴무일 알려주세요.',2),('내일 오후로 예약 부탁드려요.',7)]


def key():
    try:
        return (direct.credentials('llm') or {}).get('key')
    except Exception:
        return None


def pattern(sector,rows,q):
    keys=fixed.match(sector,rows,q)
    if len(keys)!=1:
        return None
    k=keys[0]
    if k in fixed.intent.HOURS:
        return 1
    if k in LABELS:
        return LABELS.index(k)
    if k.endswith('시간'):
        return 6
    if k in fixed.intent.SERVICES.get(sector,{}):
        return 5
    return None


@lru_cache(maxsize=1)
def vectors():
    from labs.policy import Embedder
    encode=Embedder(stt.PACK/'policy-embed')
    return encode,encode(SEEDS)


def classify_prompt(sector):
    return f'{sector} 상담. 고객의 주된 의도를 아래에서 하나 골라 숫자 한 자리만 출력하세요. 해당 없으면 0. /no_think\n'+' '.join(f'{i}={s}' for i,s in enumerate(LABELS))


def qwen(engine,prompt,q):
    text=('<|im_start|>system\n'+prompt+'<|im_end|>\n<|im_start|>user\n'+q+
          '<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')
    with llm.LOCK:
        model=llm.model(engine=='big')
        model.prepared_sector=None
        out=model.create_completion(text,max_tokens=4,temperature=0,stop=['<|im_end|>','\n'])
        return out['choices'][0]['text'].strip()


def gpt(token,prompt,q):
    body=dict(model='gpt-4o-mini',temperature=0,max_completion_tokens=6,store=False,
              messages=[dict(role='system',content=prompt),dict(role='user',content=q)])
    with closing(HTTPSConnection('api.openai.com',timeout=25)) as conn:
        conn.request('POST','/v1/chat/completions',json.dumps(body).encode(),
                     {'Content-Type':'application/json','Authorization':'Bearer '+token})
        res=conn.getresponse()
        if res.status!=200:
            return None,{},'HTTP '+str(res.status)
        data=json.loads(res.read(65536))
    usage=data.get('usage') or {}
    bill={}
    if 'prompt_tokens' in usage and 'completion_tokens' in usage:
        n,m=usage['prompt_tokens'],usage['completion_tokens']
        c=(usage.get('prompt_tokens_details') or {}).get('cached_tokens',0)
        bill=dict(input=n,output=m,cached=c,usd=round(((n-c)*.15+c*.075+m*.60)/1e6,10))
    return data['choices'][0]['message']['content'].strip(),bill,None


def semantic(q):
    encode,matrix=vectors()
    scores=matrix@encode([q])[0]
    idx=int(scores.argmax())
    second=int(scores.argsort()[-2])
    return idx,dict(similarity=round(float(scores[idx]),5),
                    margin=round(float(scores[idx]-scores[second]),5),runnerUp=second)


def routing(data):
    defaults={'threshold':.45,'margin':.12,'perThousand':None}
    for name in defaults:
        value=data.get(name,defaults[name])
        if name=='perThousand' and value is None:
            continue
        if type(value) not in (float,int) or not 0<=value<=(100000000 if name=='perThousand' else 1):
            raise HTTPException(422,'유사도·점수 차이·8B 단가를 확인하세요.')
        defaults[name]=value
    return defaults


def accept_embedding(scores,threshold,margin):
    return scores['similarity']>=threshold and scores['margin']>0 and scores['margin']>=margin


def hybrid(sector,prompt,q,rows,policy,trace):
    trace.update(route='pattern',reason='match')
    hit=pattern(sector,rows,q)
    if hit is not None:
        return hit,None
    trace.update(route='embed',reason='confident')
    idx,scores=semantic(q)
    trace.update(candidate=idx,**scores)
    if accept_embedding(scores,policy['threshold'],policy['margin']):
        return idx,None
    reason='low' if scores['similarity']<policy['threshold'] else 'close'
    trace.update(route='big',reason=reason)
    PROGRESS.update(stage='big')
    answer,_,error=predict('big',sector,prompt,q,None,rows)
    return answer,error


def predict(engine,sector,prompt,q,token,rows):
    if engine=='pattern':
        return pattern(sector,rows,q),{},None
    if engine=='embed':
        idx,meta=semantic(q)
        return idx,meta,None
    if engine=='gpt':
        text,bill,error=gpt(token,prompt,q)
        if error:
            return None,bill,error
    else:
        text,bill=qwen(engine,prompt,q),{}
    if not re.fullmatch('[0-9]',text):
        return None,bill,'출력 형식 오류'
    return int(text),bill,None


def run(sector,questions,methods,token,policy=None):
    policy=policy or routing({})
    prompt=classify_prompt(sector)
    with closing(fixed.database()) as db:
        rows=fixed.entries(db,sector)
    results=[]
    for method in methods:
        samples=[]
        blocked=None
        for i,(q,expected) in enumerate(questions):
            PROGRESS.update(method=method,index=i+1,stage=None)
            start=time.perf_counter()
            pred=error=None
            bill={}
            if blocked:
                error=blocked
            else:
                try:
                    if method=='hybrid':
                        pred,error=hybrid(sector,prompt,q,rows,policy,bill)
                    else:
                        pred,bill,error=predict(method,sector,prompt,q,token,rows)
                except TimeoutError:
                    error='시간 초과'
                except Exception:
                    error='연결 오류' if method=='gpt' else '로컬 모델 또는 자료 확인 필요'
                if method!='hybrid' and error and error!='출력 형식 오류':
                    blocked='앞선 오류로 미실행'
            ms=None if error=='앞선 오류로 미실행' else round((time.perf_counter()-start)*1000,3)
            samples.append(dict(pred=pred,correct=pred==expected,ms=ms,error=error,**bill))
        times=[x['ms'] for x in samples if not x['error']]
        cost=0 if method!='gpt' else (sum(x['usd'] for x in samples) if all('usd' in x for x in samples) else None)
        calls=sum(x['ms'] is not None and (method=='big' or x.get('route')=='big') for x in samples)
        krw=None if policy['perThousand'] is None or method not in ('big','hybrid') else calls*policy['perThousand']/1000
        results.append(dict(method=method,samples=samples,bigCalls=calls,bigKRW=krw,hits=sum(x['correct'] for x in samples),
                            errors=len(samples)-len(times),avg=round(sum(times)/len(times),3) if times else None,usd=cost))
    result='보류' if any(r['errors'] for r in results) else '통과' if all(r['hits']==len(questions) for r in results) else '실패'
    return dict(scenario='S06',source='intent',sector=sector,questions=questions,rows=results,result=result,
                labels=LABELS,routing=policy,rule='intent-v2',ratesUSDperMillion=dict(input=.15,cached=.075,output=.60))


def install(app):
    @app.get('/quality/intents')
    def config():
        return dict(methods=METHODS,labels=LABELS,cases={s:cases(s) for s in store.SECTORS},
                    available=dict(pattern=True,embed=(stt.PACK/'policy-embed').is_dir(),
                                   small=llm.available(),big=llm.available(True),gpt=bool(key()),
                                   hybrid=llm.available(True) and (stt.PACK/'policy-embed').is_dir()))

    @app.get('/quality/intents/status')
    def status():
        return PROGRESS.copy()

    @app.post('/quality/intents')
    def compare(data:dict):
        sector,methods=data.get('sector'),data.get('methods')
        ids=data.get('ids')
        if not isinstance(sector,str) or sector not in store.SECTORS or not isinstance(methods,list) or not methods or not all(isinstance(m,str) and m in METHODS for m in methods) or len(set(methods))!=len(methods):
            raise HTTPException(422,'업종과 비교 방식을 확인하세요.')
        if not isinstance(ids,list) or len(ids)>len(cases(sector)) or not all(type(i) is int and 0<=i<len(cases(sector)) for i in ids) or len(set(ids))!=len(ids):
            raise HTTPException(422,'질문 목록을 확인하세요.')
        questions=[cases(sector)[i] for i in ids]
        if 'custom' in data:
            q=data['custom']
            label=data.get('expected')
            if not isinstance(q,str) or not 1<=len(q.strip())<=120 or not q.isprintable() or '<|' in q or type(label) is not int or not 0<=label<len(LABELS):
                raise HTTPException(422,'직접 질문과 정답을 확인하세요.')
            questions.append((q.strip(),label))
        if not questions:
            raise HTTPException(422,'질문을 선택하세요.')
        token=None
        if 'gpt' in methods:
            if data.get('consent') is not True or not (token:=key()):
                raise HTTPException(422,'OpenAI 키와 전송 동의를 확인하세요.')
        if not LOCK.acquire(False):
            raise HTTPException(409,'S06 실행이 이미 진행 중입니다.')
        try:
            item=run(sector,questions,methods,token,routing(data))
            item.update(ids=ids,custom='custom' in data)
            return store.insert(str(uuid4()),item)
        finally:
            PROGRESS.clear()
            LOCK.release()
