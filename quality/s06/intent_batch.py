"""Local S06 sweep. Fit thresholds on the original cases, test on unseen wording."""
import threading
import time
from contextlib import closing
from itertools import product
from uuid import uuid4
from fastapi import HTTPException
from quality.s06 import intents as s

# Held out from threshold tuning, one question per intent, in LABELS order.
EXTRA={
 '미용실':('남성 컷 요금이 궁금해요','전체 염색하면 몇 시간 걸리죠','토요일에 커트 자리 하나 잡아 주세요','내일 펌 예약 한 시간 당길게요','잡아 둔 염색 예약 취소해 주세요'),
 '네일아트':('페디큐어는 얼마죠','젤 제거에 시간이 얼마나 필요해요','금요일 손톱 관리 예약할게요','네일 예약을 다음 날로 바꿔 주세요','이번 젤 네일 예약 빼 주세요'),
 '병원':('독감 예방접종 가격 알려 주세요','검사 결과까지 며칠이나 걸리나요','오늘 진료 예약하려고요','진료 예약 날짜 변경 부탁해요','내일 검진 예약을 취소합니다'),
 '여행사':('부산 여행 상품 가격은요','관광 일정이 총 몇 시간인가요','단체 여행 신청하려고요','출발 날짜를 다음 달로 변경해 주세요','이번 여행 예약을 취소할게요'),
 '주차장':('한 시간 주차비 얼마인가요','공항까지 셔틀로 몇 분쯤 걸리죠','주말 주차 자리 예약할게요','예약한 입차 시간을 늦추고 싶어요','장기 주차 예약 취소 부탁합니다'),
 '숙박업':('객실 일박 요금은요','공항에서 숙소까지 얼마나 걸려요','토요일 방 하나 잡아 주세요','객실 예약을 다음 주로 바꿔 주세요','이번 숙박을 취소하고 싶어요'),
 '학원':('초등 과정 수업료가 궁금해요','첫 상담에 얼마나 걸리죠','레벨 테스트 예약할게요','상담 예약을 금요일로 늦춰 주세요','체험 수업 예약을 취소할게요'),
 '음식점':('어린이 메뉴 가격은요','주문부터 포장까지 얼마나 걸리나요','오늘 저녁 두 명 자리 잡아 주세요','네 명 예약을 다섯 명으로 바꿔 주세요','저녁 식사 예약 취소해 주세요'),
 'CS 콜센터':('방문 출장비가 얼마인가요','교환에 며칠이 걸릴까요','내일 콜백을 신청합니다','기사 방문 시간을 두 시로 바꾸고 싶어요','방문 수리 예약을 취소할게요')}
GRID=list(product((.3,.4,.45,.5,.55,.6,.65,.7,.75,.8,.9,1.0),(0,.02,.04,.06,.08,.1,.12,.15,.2,.3)))
DEFAULT=(.45,.12)
STATE={}
STOP=threading.Event()
GUARD=threading.Lock()


def validation(sector):
    texts=['상담원과 직접 이야기할 수 있을까요','몇 시에 문 닫아요','쉬는 날이 언제죠','위치가 어디예요','주차 되나요',*EXTRA[sector]]
    return [(q,k) for k,q in enumerate(texts)]


def check_stop():
    if STOP.is_set():
        raise InterruptedError


def timed(fn,*args):
    start=time.perf_counter()
    value=fn(*args)
    return value,round((time.perf_counter()-start)*1000,3)


def measure(sector,items,rows,phase,report):
    samples=[]
    prompt=s.classify_prompt(sector)
    for i,(question,label) in enumerate(items,1):
        check_stop()
        report(phase,i)
        hit,pms=timed(s.pattern,sector,rows,question)
        (idx,meta),ems=timed(s.semantic,question)
        (big,_,err),bms=timed(s.predict,'big',sector,prompt,question,None,rows)
        if err or big is None:
            raise ValueError('invalid output')
        samples.append(dict(q=question,label=label,pattern=hit,embed=idx,big=big,pms=pms,ems=ems,bms=bms,**meta))
    return samples


def replay(sample,limits):
    if limits is None:
        return 'big',sample['bms']
    if sample['pattern'] is not None:
        return 'pattern',sample['pms']
    ms=sample['pms']+sample['ems']
    if s.accept_embedding(sample,*limits):
        return 'embed',ms
    return 'big',ms+sample['bms']


def metrics(trials):
    n=len(trials)
    count=sum(t['route']=='big' for t in trials)
    return dict(n=n,hits=sum(t['correct'] for t in trials),calls=count,
                saved=round(100*(n-count)/n,1),avg=round(sum(t['ms'] for t in trials)/n,3))


def evaluate(samples,limits):
    trials=[]
    for x in samples:
        route,ms=replay(x,limits)
        trials.append(dict(route=route,ms=round(ms,3),pred=x[route],correct=x[route]==x['label']))
    return trials


def optimize(train):
    def rank(limits):
        score=metrics(evaluate(train,limits))
        distance=sum(abs(x-y) for x,y in zip(limits,DEFAULT))
        return (-score['hits'],score['calls'],score['avg'],round(distance,4),limits)
    return min(GRID,key=rank)


def sector_run(sector,report):
    with closing(s.fixed.database()) as db:
        rows=s.fixed.entries(db,sector)
    train=measure(sector,s.cases(sector),rows,'탐색',report)
    limits=optimize(train)
    test=measure(sector,validation(sector),rows,'검증',report)
    trials={name:evaluate(test,pair) for name,pair in [('big',None),('base',DEFAULT),('tuned',limits)]}
    scores={k:metrics(v) for k,v in trials.items()}
    return dict(sector=sector,limits=limits,train=train,test=test,trials=trials,scores=scores,
                trainScore=metrics(evaluate(train,limits)),
                accepted=scores['tuned']['hits']>=max(scores['big']['hits'],scores['base']['hits'])
                and scores['tuned']['calls']<=scores['base']['calls'])


def update(**fields):
    with GUARD:
        STATE.update(fields)


def execute(job):
    results=[]
    start=time.monotonic()
    try:
        update(phase='모델 준비')
        s.vectors()
        s.qwen('big',s.classify_prompt('미용실'),'모델 준비')
        warmup=round(time.monotonic()-start,2)
        for index,sector in enumerate(s.store.SECTORS):
            def report(phase,i):
                update(phase=phase,sector=sector,index=index+1,question=i,
                       done=index*20+(10 if phase=='검증' else 0)+i-1)
            results.append(sector_run(sector,report))
            update(done=len(results)*20,summary=[dict(sector=r['sector'],**r['scores']['tuned']) for r in results])
        check_stop()
        total={k:metrics([v for r in results for v in r['trials'][k]]) for k in ('big','base','tuned')}
        item=dict(scenario='S06',source='intent',sector='전체 업종',rule='sweep-v1',batch=True,
                  result='통과' if all(r['accepted'] for r in results) else '보류',
                  sectors=results,total=total,labels=s.LABELS,default=DEFAULT,grid=GRID,
                  warmup=warmup,seconds=round(time.monotonic()-start,1))
        saved=s.store.insert(job,item)
        update(state='done',run=saved['id'])
    except InterruptedError:
        update(state='cancelled')
    except Exception as exc:
        update(state='failed',error=type(exc).__name__)
    finally:
        s.LOCK.release()


def install(app):
    @app.get('/quality/intents/batch')
    def status():
        with GUARD:
            return STATE.copy()

    @app.post('/quality/intents/batch')
    def begin(data:dict):
        if not s.LOCK.acquire(False):
            raise HTTPException(409,'다른 S06 검사가 진행 중입니다.')
        try:
            job=str(uuid4())
            STOP.clear()
            with GUARD:
                STATE.clear()
                STATE.update(job=job,state='running',done=0,summary=[],phase='준비')
            threading.Thread(target=execute,args=(job,),daemon=True).start()
            return dict(job=job)
        except Exception:
            s.LOCK.release()
            raise

    @app.post('/quality/intents/batch/stop')
    def cancel(data:dict):
        with GUARD:
            if STATE.get('state')!='running' or not data.get('job') or STATE.get('job')!=data['job']:
                raise HTTPException(409,'실행 중인 검사를 확인하세요.')
            STOP.set()
        return dict(ok=True)

