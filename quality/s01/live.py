"""S03. Fixed questions only, via the existing authenticated Callharu text trial."""
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException as TransportError
from uuid import UUID
from fastapi import HTTPException, Request

from quality import store as quality_store
from quality import auth as quality_auth
from quality import diagnostics as diag
from time import monotonic, sleep
from quality.s02.stt import normalize

MODELS={'qwen':('sllm','Qwen/Qwen3-8B'),'gpt':('llm','gpt-4o-mini')}
BUSY=threading.Lock()

# docs/callback/콜하루_업종별_프롬프트.md §3. The home voice demos have different prices.
CASES=[
 ('미용실','여성 컷','여성 컷 가격과 소요 시간은 얼마인가요?','여자 머리 자르면 얼마고 얼마나 걸려요?',
  [('25,000원',r'(?<!\d)25000원'),('약 40분',r'(?<!\d)(?:40|사십)분')]),
 ('네일아트','손 젤 원컬러','손 젤 원컬러 가격과 소요 시간은요?','손톱에 젤 한 색만 바르면 얼마고 얼마나 걸릴까요?',
  [('45,000원',r'(?<!\d)45000원'),('약 1시간',r'(?<!\d)(?:1시간|한시간|60분|육십분)')]),
 ('병원','토요일 진료','토요일 진료 시작 시간과 종료 시간이 궁금해요.','토요일엔 몇 시부터 몇 시까지 진료를 보세요?',
  [('오전 9시',r'(?:오전|아침)9시'),('오후 1시',r'(?:오후1시|13시)')]),
 ('여행사','패키지 최소 인원','패키지 최소 출발 인원은 몇 명인가요?','패키지 여행은 적어도 몇 명 모여야 떠나나요?',
  [('최소 출발 조건',r'최소|이상|모여|부터'),('10명',r'(?<!\d)(?:10|열|십)(?:명|분|인)')]),
 ('주차장','기본 주차료','첫 30분 요금과 이후 10분당 요금은요?','처음 삼십 분 주차비랑 그 뒤 십 분마다 얼마씩 붙는지 알려주세요.',
  [('30분 2,000원',r'(?<!\d)(?:30|삼십)분\D{0,12}(?<!\d)2000원'),('10분당 500원',r'(?<!\d)(?:10|십)분\D{0,12}(?<!\d)500원')]),
 ('숙박업','입퇴실','체크인과 체크아웃 시간을 알려주세요.','몇 시부터 방에 들어가고 다음 날 몇 시까지 나가면 되죠?',
  [('입실 오후 3시',r'(?:오후3시|15시)'),('퇴실 오전 11시',r'오전11시')]),
 ('학원','셔틀버스','셔틀버스 운행 거리와 월 요금은요?','통학차는 몇 킬로까지 다니고 한 달에 얼마인가요?',
  [('반경 3km',r'(?<!\d)(?:3|삼|세)(?:km|킬로|키로)'),('월 30,000원',r'(?<!\d)30000원')]),
 ('음식점','마지막 주문','마지막 주문은 몇 시까지 가능한가요?','저녁 라스트 오더가 언제예요?',
  [('마지막 주문',r'마지막|주문|라스트오더'),('오후 8시 30분',r'(?:(?:오후|저녁)8|20)시(?:반|30분|삼십분)')]),
 ('CS 콜센터','평일 상담','평일 전화 상담 시작과 종료 시간은요?','평일에 상담원과 몇 시부터 몇 시까지 통화할 수 있나요?',
  [('오전 10시',r'오전10시'),('오후 5시',r'(?:오후5시|17시)')])
]


def options():
    return [dict(sector=s,topic=t,original=q,alternate=a,reference=' · '.join(k for k,_ in rules),live=True)
            for s,t,q,a,rules in CASES]


def call(session,path,data=None):
    if not isinstance(session,quality_auth.Session):
        raise HTTPException(401,'매장 테스트 계정으로 로그인하세요.')
    conn,origin=quality_auth.connection(session.host,timeout=25 if path=='say' else 7)
    try:
        headers={'Cookie':session.cookie+'='+session.value,'Origin':origin,
                 'Content-Type':'application/json','X-Callharu':'1'}
        conn.request('POST' if data else 'GET','/api/callback-test/'+path,
                     json.dumps(data) if data else None,headers)
        res=conn.getresponse()
        if res.status!=200:
            error=HTTPException(res.status,'테스트 계정 권한과 상담 서버 연결을 확인하세요.')
            if path=='say' and res.status==503:
                try:
                    error.provider_status,error.signal=diag.decode_failure(res.read(4096))
                except (OSError,TransportError):
                    pass
            raise error
        return json.loads(res.read())
    finally:
        conn.close()


def stream_answer(session,data):
    if not isinstance(session,quality_auth.Session) or session.host!=quality_auth.LOCAL:
        raise HTTPException(403,'로컬 상담 세션이 필요합니다.')
    conn,origin=quality_auth.connection(session.host,timeout=25)
    try:
        headers={'Cookie':session.cookie+'='+session.value,'Origin':origin,'X-Callharu':'1',
                 'Content-Type':'application/json','Accept':'application/x-ndjson'}
        conn.request('POST','/api/callback-test/say-stream',json.dumps(data),headers)
        response=conn.getresponse()
        if response.status!=200:
            raise HTTPException(response.status,'스트리밍 상담 요청 실패')
        for line in response:
            event=json.loads(line)
            if event.get('done') is True:
                return
            if not isinstance(event.get('delta'),str):
                raise RuntimeError('invalid response stream')
            yield event['delta']
        raise RuntimeError('incomplete response stream')
    finally:
        conn.close()


def availability(session):
    try:
        info=call(session,'sectors')
        return dict(engines=[k for k,(code,name) in MODELS.items()
                         if info['models'].get(code) and info['names'].get(code)==name],sectors=info['sectors'],
                    streaming=session.host==quality_auth.LOCAL and info.get('streaming') is True)
    except HTTPException:
        raise
    except (KeyError,ValueError,TypeError,OSError,TransportError):
        raise HTTPException(503,'상담 서버 연결을 확인하세요.')


def evaluate(answer,rules):
    text=normalize(re.sub(r'(\d{1,2}):(\d{2})',r'\1시\2분',answer))
    missing=[label for label,pattern in rules if not re.search(pattern,text)]
    alerts=[]
    if re.search('아니|불가능|불가|않습니다|제외|아닙니다',text):
        alerts.append('부정 표현 확인 필요')
    for amount in re.findall(r'\d+원',text):
        if not any(amount==p.replace(',','').split()[-1] for p,_ in rules):
            alerts.append('기준 외 금액 확인 필요')
            break
    return dict(answer=answer,missing=missing,alerts=alerts,state='실패' if missing else '보류' if alerts else '통과')


def generate(session,key,sector,question,rules,retry,valid):
    code,name=MODELS[key]
    attempts=[]
    row=dict(engine=key,model=name,evidence='콜하루 상담 API',score=None,
             provider=diag.PROVIDERS[key],attempts=attempts)
    for turn in range(2):
        if turn:
            sleep(1)
            if not valid():
                break
        stage='start'
        began=monotonic()
        try:
            start=call(session,'start',dict(sector=sector,model=code))
            token=start['id']
            stage='say'
            result=call(session,'say',dict(id=token,text=question))
            if not isinstance(result['answer'],str) or not result['answer'].strip():
                raise ValueError()
            row.update(seconds=float(result['seconds']),**evaluate(result['answer'],rules))
            attempts.append(dict(stage=stage,ok=True,status=200,ms=round((monotonic()-began)*1000)))
            break
        except diag.ERRORS as exc:
            failure=diag.failure(exc)
            attempts.append(dict(stage=stage,ok=False,ms=round((monotonic()-began)*1000),**failure))
            if not retry or not failure['retryable']:
                break
    if not attempts[-1]['ok']:
        row.update(state='오류',error=attempts[-1]['status'])
    return row


def run(data,session,valid):
    try:
        retry=data.get('retry',False)
        if type(retry)!=bool:
            raise ValueError
        ref=str(UUID(data['ref']))
        idx,variant,keys=data['case'],data['variant'],data['engines']
        if type(idx)!=int or not 0<=idx<len(CASES) or variant not in ('original','alternate'):
            raise ValueError()
        if not isinstance(keys,list) or not 1<=len(keys)<=2 or len(keys)!=len(set(keys)) or not set(keys)<=MODELS.keys():
            raise ValueError()
    except (TypeError,KeyError,ValueError,AttributeError):
        raise HTTPException(422,'사례와 모델을 확인하세요.')
    if not BUSY.acquire(False):
        raise HTTPException(409,'다른 생성 테스트가 진행 중입니다.')
    try:
        sector,topic,q,a,rules=CASES[idx]
        cfg=availability(session)
        if sector not in cfg['sectors'] or not set(keys)<=set(cfg['engines']):
            raise HTTPException(503,'선택한 모델이나 업종을 사용할 수 없습니다.')
        question=q if variant=='original' else a
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda k:generate(session,k,sector,question,rules,retry,valid),keys))
        states={r['state'] for r in rows}
        result='보류' if '오류' in states else '실패' if '실패' in states else '보류' if '보류' in states else '통과'
        return quality_store.insert(ref,dict(scenario='S03',source='answer',rule='callback-1',live=True,retry=retry,
            sector=sector,topic=topic,variant=variant,case=idx,question=question,rows=rows,result=result,
            criteria=[k for k,_ in rules],reference=options()[idx]['reference']))
    finally:
        BUSY.release()


def install(app):
    quality_auth.install(app,availability)

    @app.post('/quality/generate')
    def compare(data:dict,request:Request):
        session=quality_auth.current(request)[1]
        def valid():
            try:
                return quality_auth.current(request)[1]==session
            except HTTPException:
                return False
        return run(data,session,valid)
