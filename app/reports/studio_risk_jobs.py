"""KST checkpoints for HQ corrective actions. No campaign or billing changes."""
import json
from datetime import date, timedelta
from fastapi import HTTPException
from app.reports import studio_risk_learning as learning

from app.reports import studio_risk_forecast as forecast

SCHEMA=forecast.SCHEMA+"""
CREATE TABLE IF NOT EXISTS risk_jobs(
 id TEXT PRIMARY KEY, created TEXT, notice TEXT, done TEXT, actor TEXT, baseline TEXT);
CREATE TABLE IF NOT EXISTS risk_daily(day TEXT PRIMARY KEY, snapshot TEXT);
CREATE TABLE IF NOT EXISTS risk_results(
 job TEXT, horizon INTEGER, payload TEXT, PRIMARY KEY(job,horizon));
"""
DAYS=(7,14,30)


def measure(start,end,rows):
    # Count only posted revenue. Bridge month resets with closed ledger totals.
    result={'sales':None,'churn':None}
    if start is None:
        return result
    customers=set(start['paid'])
    result['customers']=len(customers)
    if customers:
        result['churn']=round(100*len(customers-set(end['paid']))/len(customers),2)
    closed=[r for r in rows if start['month']<=r['month']<end['month']]
    if (start['complete'] and end['complete'] and all(r['complete'] for r in closed)
            and (start['month']==end['month'] or closed and closed[0]['month']==start['month'])):
        result['sales']=sum(r['enteredSales'] for r in closed)+end['sales']-start['sales']
    return result


def compare(before,after):
    result=dict(before=before,after=after)
    for key in ('sales','churn'):
        result[key]=None if None in (before[key],after[key]) else round(after[key]-before[key],2)
    return result


def track(db,day,items,rows,paid,completion=None):
    today=day.isoformat()
    for item in items:
        key=item['month']+'-'+item['kind']
        db.execute("""INSERT INTO risk_jobs(id,created,notice) VALUES(?,?,?)
                   ON CONFLICT(id) DO UPDATE SET notice=excluded.notice WHERE done IS NULL""",
                   (key,today,json.dumps(item)))
    current=rows[-1]
    snapshot=dict(month=current['month'],paid=paid,sales=current['enteredSales'],complete=current['complete'])
    db.execute('INSERT OR REPLACE INTO risk_daily VALUES(?,?)',(today,json.dumps(snapshot)))
    db.execute('DELETE FROM risk_daily WHERE day<?',((day-timedelta(days=30)).isoformat(),))
    if completion:
        key,actor,*selected=completion
        row=db.execute('SELECT notice,done FROM risk_jobs WHERE id=?',(key,)).fetchone() if isinstance(key,str) else None
        if not row:
            raise HTTPException(409,'개선 업무를 다시 확인하세요.')
        notice=json.loads(row[0])
        if not row[1] and selected and selected[0] is not None:
            if selected[0] not in learning.options(notice['kind'],notice['action']):
                raise HTTPException(422,'실행 방법을 다시 선택하세요.')
            notice['action']=selected[0]
            db.execute('UPDATE risk_jobs SET notice=? WHERE id=?',(json.dumps(notice),key))
        before={}
        for n in DAYS:
            old=db.execute('SELECT snapshot FROM risk_daily WHERE day=?',((day-timedelta(days=n)).isoformat(),)).fetchone()
            before[n]=measure(json.loads(old[0]) if old else None,snapshot,rows)
        baseline=dict(start=snapshot,before=before,closed=monthly(rows[-2]))
        db.execute('UPDATE risk_jobs SET done=?,actor=?,baseline=? WHERE id=? AND done IS NULL',
                   (today,actor,json.dumps(baseline),key))
    for key,done,raw in db.execute('SELECT id,done,baseline FROM risk_jobs WHERE done IS NOT NULL AND baseline IS NOT NULL').fetchall():
        base=json.loads(raw)
        age=(day-date.fromisoformat(done)).days
        if age in DAYS:
            after=measure(base['start'],snapshot,rows)
            save(db,key,age,compare(base['before'][str(age)],after))
        if age>30 and 'start' in base:
            del base['start']
            db.execute('UPDATE risk_jobs SET baseline=? WHERE id=?',(json.dumps(base),key))
        # Exclude the execution month. Compare full calendar months even on cold start.
        target=(date.fromisoformat(done).replace(day=28)+timedelta(days=4)).strftime('%Y-%m')
        if current['month']>target and age>30:
            row=next((r for r in rows if r['month']==target),None)
            if row:
                save(db,key,0,compare(base['closed'],monthly(row)))
            db.execute('UPDATE risk_jobs SET baseline=NULL WHERE id=?',(key,))


def save(db,key,n,result):
    db.execute('INSERT OR REPLACE INTO risk_results VALUES(?,?,?)',(key,n,json.dumps(result)))


def monthly(row):
    return dict(month=row['month'],sales=row['enteredSales'] if row['complete'] else None,
                churn=row['churn'],customers=row['prior'])


def listing(db,day):
    jobs=[]
    for key,created,raw,done,actor in db.execute('SELECT id,created,notice,done,actor FROM risk_jobs ORDER BY done IS NULL DESC,done DESC,created DESC,id'):
        info=json.loads(raw)
        job=dict(id=key,kind=info['kind'],level=info.get('level',1),title=info['title'],reason=info['reason'],action=info['action'],
                 month=info['month'],created=created,done=done,actor=actor,checks=[])
        jobs.append(job)
        if not done:continue
        results={n:json.loads(s) for n,s in db.execute('SELECT horizon,payload FROM risk_results WHERE job=?',(key,))}
        start=date.fromisoformat(done)
        following=(start.replace(day=28)+timedelta(days=4)).replace(day=1)
        for n in (*DAYS,0):
            due=start+timedelta(days=n) if n else (following.replace(day=28)+timedelta(days=4)).replace(day=1)
            job['checks'].append(dict(days=n,due=due.isoformat(),missed=day>due and n not in results,result=results.get(n)))
    learning.prioritize(jobs)
    forecast.attach(db,jobs,day)
    return jobs


def briefing(db,day,question):
    tasks=listing(db,day)
    if any(word in question for word in ('예상','예측','시뮬레이션','오차','얼마나줄','얼마나회복')):
        return forecast.explain(tasks,day,question)
    topics=[]
    if '매출' in question:topics.append('sales')
    if '이탈' in question:topics.append('churn')
    if any(w in question for w in ('효과','추천','우선','방법','좋았','먼저')):
        best=learning.learn(tasks)
        lines=[]
        details=[]
        for kind in topics or ['sales','churn']:
            title='매출 회복' if kind=='sales' else '이탈 방지'
            pick=best.get(kind)
            if pick:
                lines.append(f"{title} 우선 추천입니다. {pick['method']} {pick['window']} 기준 {pick['count']}건 중 {pick['wins']}건에서 개선이 관측됐습니다.")
                details.append(title+' · '+pick['note'])
            else:
                default=next((t['action'] for t in tasks if t['kind']==kind and not t['done']),learning.METHODS[kind][0])
                lines.append(f'{title}에 일관된 개선 근거가 부족해 기본 방법을 안내합니다. '+default)
        details.append('같은 유형과 비교 기간에서 실행일 2개 이상을 비교합니다. 다른 요인도 영향을 줍니다.')
        return dict(text=' '.join(lines),month=day.strftime('%Y-%m'),context={},details=details,follow=['개선 업무 성과는?'])
    for word,kind in [('광고','ads'),('이탈방지','churn'),('매출급감','sales'),('고객이탈','churn')]:
        if word in question:
            tasks=[t for t in tasks if t['id'].endswith('-'+kind)]
            break
    pending=[t for t in tasks if not t['done']]
    done=[t for t in tasks if t['done']]
    text=f'개선 업무 중 남은 일은 {len(pending)}건, 실행한 일은 {len(done)}건입니다.'
    details=[]
    if done:
        task=done[0]
        text+=f" 최근 실행한 업무는 {task['title']} 대응입니다."
        results=[c for c in task['checks'] if c['result']]
        if results:
            check=results[-1]
            r=check['result']
            window=f"실행 전후 {check['days']}일씩" if check['days'] else '실행 전월과 다음 달을'
            text+=f' {window} 비교했습니다.'
            for key,label,unit,up,down in [('sales','등록 매출','원','증가','감소'),('churn','이탈률','퍼센트포인트','상승','하락')]:
                value=r[key]
                if value is None:
                    text+=f' {label} 비교 자료가 부족합니다.'
                elif not value:
                    text+=f' {label} 변화가 없습니다.'
                else:
                    text+=f' {label} {abs(value):,}{unit} {up if value>0 else down}입니다.'
            details.append('실행일 '+task['done']+' · 관측일 '+check['due']+' · 업무 외의 요인도 영향을 줍니다.')
        else:
            due=next((c['due'] for c in task['checks'] if not c['missed']),None)
            text+=' 아직 측정 결과가 없습니다.'
            if due:details.append('다음 비교 예정일 '+due)
    if pending:text+=' 다음 업무입니다. '+pending[0]['action']
    return dict(text=text,month=day.strftime('%Y-%m'),context={},details=details,follow=['매출 회복 방법 추천해 줘','이탈 방지 방법 추천해 줘','매출 변화 원인은?'])
