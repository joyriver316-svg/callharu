"""Monthly KRW expenses and net savings for one authenticated business."""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException, Request
from app.reports import studio_performance as perf

SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_costs(
 uid INTEGER NOT NULL,period TEXT NOT NULL,
 model INTEGER NOT NULL,voice INTEGER NOT NULL,line INTEGER NOT NULL,subscription INTEGER NOT NULL,
 labor INTEGER,wage INTEGER NOT NULL,minutes INTEGER NOT NULL,revision INTEGER NOT NULL,
 PRIMARY KEY(uid,period));
"""
FIELDS=('model','voice','line','subscription')


def snapshot(db,uid,period,metrics):
    row=db.execute('SELECT * FROM studio_costs WHERE uid=? AND period=?',(uid,period)).fetchone()
    if not row:return None
    costs={k:row[k] for k in FIELDS}
    total=sum(costs.values())
    labor=row['labor']
    if labor is None:
        labor=(metrics['solved']*row['minutes']*row['wage']+30)//60
    net=labor-total
    roi=float((Decimal(net)*100/total).quantize(Decimal('0.1'),rounding=ROUND_HALF_UP)) if total else None
    return dict(costs=costs,total=total,labor=labor,actual=row['labor'] is not None,
                net=net,roi=roi,wage=row['wage'],minutes=row['minutes'],revision=row['revision'])


def summary(data):
    if not data:return '수익성 · 월 비용 미입력'
    label='확인' if data['actual'] else '추정'
    roi=f"{data['roi']:,}%" if data['roi'] is not None else '산출 불가 (비용 0원)'
    return f"운영비 {data['total']:,}원 · {label} 인건비 절감 {data['labor']:,}원 · 순절감 {data['net']:,}원 · ROI {roi}"


def install(portal):
    @portal.app.post('/api/monthly/costs')
    def save(request:Request,data:dict):
        period=data.get('period')
        amounts=[data.get(k) for k in FIELDS]
        actual=data.get('labor')
        if any(type(x)!=int or not 0<=x<=999999999999 for x in amounts+([] if actual is None else [actual])):
            raise HTTPException(422,'금액은 0원 이상 12자리 이내의 정수로 입력하세요.')
        with portal.database(True) as db:
            uid,_=portal.current(db,request)
            now=portal.now()
            months=[datetime.fromtimestamp(b['start'],perf.KST).strftime('%Y-%m') for b in perf.buckets(now,'month')]
            if period not in months:raise HTTPException(422,'조회 가능한 월을 선택하세요.')
            row=db.execute('SELECT * FROM studio_costs WHERE uid=? AND period=?',(uid,period)).fetchone()
            rev=row['revision'] if row else 0
            if type(data.get('revision'))!=int or data['revision']!=rev:
                raise HTTPException(409,'다른 창에서 비용이 수정되었습니다. 리포트를 다시 열어 주세요.')
            if row:
                wage,minutes=row['wage'],row['minutes']
            else:
                cfg=db.execute('SELECT wage,minutes FROM studio_labor WHERE uid=?',(uid,)).fetchone()
                wage,minutes=cfg if cfg else (15000,5)
            db.execute("""INSERT INTO studio_costs(uid,period,model,voice,line,subscription,labor,wage,minutes,revision)
                VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(uid,period) DO UPDATE SET
                model=excluded.model,voice=excluded.voice,line=excluded.line,
                subscription=excluded.subscription,labor=excluded.labor,revision=excluded.revision""",
                (uid,period,*amounts,actual,wage,minutes,rev+1))
        return dict(ok=True)
