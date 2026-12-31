"""Paired S04 trials. Only metrics and fixed public test questions are persisted."""
from concurrent.futures import ThreadPoolExecutor
from quality import diagnostics as diag
from math import ceil
from time import monotonic, sleep
from uuid import UUID

from fastapi import HTTPException, Request
from quality import auth as quality_auth
from quality.s01 import live
from quality import store as quality_store

# USD per million text tokens, uncached. Model pages linked in the UI.
PRICES={'qwen':(.06,.06),'gpt':(.15,.60)}


def estimate(text):
    return ceil(sum(1 if c.isascii() else 4 for c in text)/4)


def attempt(key,session,sector,question):
    stage='start'
    began=monotonic()
    row=dict(ok=False,timeout=False,status=None,retryable=False,inputs=0,outputs=0)
    try:
        start=live.call(session,'start',dict(sector=sector,model=live.MODELS[key][0]))
        token=start['id']
        inputs=estimate(start['prompt']+start['greeting']+question)
        stage='say'
        row['inputs']=inputs
        began=monotonic()
        data=live.call(session,'say',dict(id=token,text=question))
        answer=data['answer']
        if not isinstance(answer,str) or not answer.strip():
            raise ValueError()
        row.update(ok=True,status=200,outputs=estimate(answer))
    except diag.ERRORS as err:
        row.update(diag.failure(err))
    row.update(stage=stage,ms=round((monotonic()-began)*1000))
    a,b=PRICES[key]
    row['usd']=round((row['inputs']*a+row['outputs']*b)/1_000_000,10)
    return row


def summarize(key,rounds):
    all_calls=[attempt for pair in rounds for attempt in pair]
    durations=sorted(x['ms'] for x in all_calls if x['ok'])
    return dict(engine=key,provider=diag.PROVIDERS[key],model=live.MODELS[key][1],prices=PRICES[key],rounds=rounds,
                count=len(rounds),first=sum(r[0]['ok'] for r in rounds),
                final=sum(r[-1]['ok'] for r in rounds),
                retries=sum(len(r)>1 for r in rounds),
                recovered=sum(len(r)>1 and r[-1]['ok'] for r in rounds),
                errors503=sum(r['status']==503 for r in all_calls),
                timeouts=sum(r['timeout'] for r in all_calls),
                setupErrors=sum(r['stage']=='start' for r in all_calls),
                mean=round(sum(durations)/len(durations)) if durations else None,
                p95=durations[ceil(.95*len(durations))-1] if durations else None,
                usd=round(sum(r['usd'] for r in all_calls),10))


def run(data,session,valid):
    try:
        ref=str(UUID(data['ref']))
        index,n,retry,variant=data['case'],data['repeat'],data['retry'],data['variant']
        if (type(index)!=int or not 0<=index<len(live.CASES) or type(n)!=int or n not in (1,3,5)
                or type(retry)!=bool or variant not in ('original','alternate')):
            raise ValueError
    except (KeyError,TypeError,ValueError,AttributeError):
        raise HTTPException(422,'측정 조건을 확인하세요.')
    if not live.BUSY.acquire(False):
        raise HTTPException(409,'다른 모델 테스트가 실행 중입니다.')
    try:
        sector,topic,q,a,_=live.CASES[index]
        question=q if variant=='original' else a
        cfg=live.availability(session)
        if sector not in cfg['sectors'] or not all(k in cfg['engines'] for k in PRICES):
            raise HTTPException(503,'업종과 두 모델 연결을 확인하세요.')
        trials={k:[] for k in PRICES}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for i in range(n):
                if i:
                    sleep(1)
                if not valid():
                    break
                pending={k:pool.submit(attempt,k,session,sector,question) for k in trials}
                for k,f in pending.items():
                    trials[k].append([f.result()])
                retry_keys=[k for k in trials if trials[k][-1][0]['retryable']]
                if retry and retry_keys:
                    sleep(1)
                    if valid():
                        pending={k:pool.submit(attempt,k,session,sector,question) for k in retry_keys}
                        for k,f in pending.items():
                            trials[k][-1].append(f.result())
                if any(trials[k][-1][-1].get('stop') for k in trials):
                    break
        if not trials['qwen']:
            raise HTTPException(401,'로그인 상태를 확인하세요.')
        rows=[summarize(k,v) for k,v in trials.items()]
        result='보류' if any(r['count']<n for r in rows) else (
            '실패' if any(r['final']<n for r in rows) else
            '보류' if any(r['first']<n for r in rows) else '통과')
        return quality_store.insert(ref,dict(scenario='S04',source='speed',rule='speed-1',
            sector=sector,topic=topic,question=question,case=index,variant=variant,
            repeat=n,retry=retry,rows=rows,result=result))
    finally:
        live.BUSY.release()


def install(app):
    @app.post('/quality/speed')
    def measure(data:dict,request:Request):
        session=quality_auth.current(request)[1]
        def valid():
            try:
                return quality_auth.current(request)[1]==session
            except HTTPException:
                return False
        return run(data,session,valid)
