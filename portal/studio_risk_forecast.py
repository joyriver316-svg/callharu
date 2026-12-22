"""Outcome scenarios for corrective actions, using closed observations only."""
import json
from collections import defaultdict
from statistics import median, mean
from fastapi import HTTPException

SCHEMA="""
CREATE TABLE IF NOT EXISTS risk_plans(
 job TEXT PRIMARY KEY, method TEXT NOT NULL, day TEXT NOT NULL, payload TEXT NOT NULL);
"""
WINDOWS=(30,0,14,7)


def train(tasks,today):
    # Distinct execution dates, one comparison per window. Keep adverse outcomes.
    groups=defaultdict(dict)
    for task in tasks:
        if not task['done']:continue
        for c in task['checks']:
            r=c['result']
            if c['due']>=today or not r or None in (r['sales'],r['churn']):continue
            if min(r[s].get('customers',0) for s in ('before','after'))<10:continue
            key=task['kind'],task['action'],c['days']
            groups[key].setdefault(task['done'],(r,c.get('prediction')))
    scenarios=defaultdict(list)
    for (kind,method,n),dates in groups.items():
        rows=list(dates.values())
        if len(rows)<2:continue
        pairs=[(r,p) for r,p in rows if p]
        out=dict(days=n,count=len(rows),verified=len(pairs),base={},mae={},rawMae={})
        for k in ('sales','churn'):
            digits=0 if k=='sales' else 2
            raw=median(r[k] for r,_ in rows)
            out['base'][k]=round(raw,digits)
            value=raw
            if pairs:
                errors=[r[k]-p['base'][k] for r,p in pairs]
                out['mae'][k]=round(mean(abs(r[k]-p[k]) for r,p in pairs),digits)
                out['rawMae'][k]=round(mean(map(abs,errors)),digits)
                # Apply only a partial bias correction, bounded by observed changes.
                if len(errors)>=2 and out['mae'][k]<=out['rawMae'][k]:
                    value+=median(errors)*len(errors)/(len(errors)+3)
                    observed=[r[k] for r,_ in rows]
                    value=max(min(observed),min(max(observed),value))
            out[k]=round(value,digits)
        scenarios[kind,method].append(out)
    for options in scenarios.values():
        options.sort(key=lambda x:WINDOWS.index(x['days']))
    return scenarios


def attach(db,tasks,day):
    plans={job:dict(method=m,day=d,values=json.loads(raw))
           for job,m,d,raw in db.execute('SELECT job,method,day,payload FROM risk_plans')}
    for task in tasks:
        plan=plans.get(task['id'])
        if not plan:continue
        task['plan']=plan
        if task['done'] and plan['method']==task['action']:
            for check in task['checks']:
                p=next((x for x in plan['values'] if x['days']==check['days']),None)
                if p:
                    check['prediction']=p
                    if check['result']:
                        check['errors']={k:round(abs(check['result'][k]-p[k]),2)
                                         for k in ('sales','churn') if check['result'][k] is not None}
    model=train(tasks,day.isoformat())
    for task in tasks:
        if not task['done']:
            task['simulations']={m:model.get((task['kind'],m),[]) for m in task['methods']}


def freeze(db,tasks,day,key,method,preview,explicit=False):
    task=next((t for t in tasks if t['id']==key and not t['done']),None)
    if not task or not isinstance(method,str) or method not in task['methods']:
        raise HTTPException(409,'실행할 업무와 방법을 다시 확인하세요.')
    plan=task.get('plan')
    if plan and not explicit:
        if plan['method']!=method or (preview is not None and preview!=plan['values']):
            raise HTTPException(409,'저장한 예측과 다릅니다. 방법을 확인하고 다시 저장하세요.')
        return
    values=task['simulations'][method]
    if preview is not None and preview!=values:
        raise HTTPException(409,'예상치가 변경되었습니다. 새로고침 후 확인하세요.')
    if not values and explicit and not plan:
        raise HTTPException(409,'비교 가능한 실행 기록이 부족합니다.')
    db.execute('INSERT OR REPLACE INTO risk_plans VALUES(?,?,?,?)',
               (key,method,day.isoformat(),json.dumps(values)))


def explain(tasks,day,q):
    kind='churn' if '이탈' in q and '매출' not in q else 'sales'
    group=[t for t in tasks if t['kind']==kind]
    details=[]
    if '오차' in q or '정확' in q or '실제' in q:
        checked=[(t,c) for t in group for c in t['checks'] if c.get('errors') and len(c['errors'])==2 and c['due']<day.isoformat()]
        text='아직 예측과 비교할 확정 실적이 없습니다.'
        if checked:
            t,c=max(checked,key=lambda x:x[1]['due'])
            e=c['errors']
            text=f"최근 비교한 업무는 {t['title']} 대응입니다. 매출 예측 오차는 {e['sales']:,.0f}원, 이탈률 오차는 {e['churn']}퍼센트포인트입니다."
            details=[c['due']+' · '+t['action']]
    else:
        text='비교 가능한 같은 방법의 실행 기록이 두 건 이상 필요합니다.' if any(not t['done'] for t in group) else '해당 유형에 실행 대기 중인 업무가 없습니다.'
        for t in group:
            if t['done']:continue
            plan=t.get('plan')
            method=plan['method'] if plan else t['action']
            values=plan['values'] if plan else t['simulations'][method]
            if not values:continue
            p=values[0]
            window=str(p['days'])+'일' if p['days'] else '마감월'
            def change(v,unit):
                amount=f'{abs(v):,.2f}'.rstrip('0').rstrip('.')
                return amount+unit+' '+('늘어날' if v>0 else '줄어들') if v else '변화가 없을'
            text=f"{method} {window} 비교 {p['count']}건 기준으로 매출은 {change(p['sales'],'원')} 것으로 보입니다. 이탈률은 {change(p['churn'],'퍼센트포인트')} 것으로 예상합니다."
            details=['과거 실행 전후 변화 기반 추정 · 다른 요인의 영향 포함']
            break
    return dict(text=text,month=day.strftime('%Y-%m'),context={},details=details,
                follow=['매출 회복 예측 오차는?','고객 이탈률 감소 예상치는?'])
