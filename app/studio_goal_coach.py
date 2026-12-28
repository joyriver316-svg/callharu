"""Daily HQ decision support. Scenario comparisons never execute campaigns."""
import calendar
import json
import math

from fastapi import HTTPException

SCHEMA = """
CREATE TABLE IF NOT EXISTS goal_assumptions(goal INTEGER PRIMARY KEY, settings TEXT);
CREATE TABLE IF NOT EXISTS goal_tasks(
 goal INTEGER, day TEXT, task TEXT, PRIMARY KEY(goal,day,task));
"""
DEFAULTS = dict(lift=3, prevention=1, trialCost=500, paidCost=250)
TASKS = ('spend','budget','ads','convert','retain','review','check','reset','funnel','watch')


def update(db, goal, day, data):
    if data.get('id') != goal or data.get('day') != day:
        raise HTTPException(409,'목표 또는 날짜가 바뀌었습니다. 새로고침해 주세요.')
    if data['action']=='assumptions':
        v = data.get('settings')
        if not isinstance(v,dict) or set(v)!=set(DEFAULTS):
            raise HTTPException(422,'비교 조건을 확인하세요.')
        for key,n in v.items():
            if key.endswith('Cost'):
                valid = type(n) is int and 0<=n<=999999999
            else:
                valid = type(n) in (float,int) and 0<=n<=100 and round(n,2)==n
            if not valid:
                raise HTTPException(422,'개선 폭은 0~100, 비용은 0원 이상 정수로 입력하세요.')
        db.execute('INSERT OR REPLACE INTO goal_assumptions VALUES(?,?)',(goal,json.dumps(v)))
    else:
        if data.get('task') not in TASKS or type(data.get('done')) is not bool:
            raise HTTPException(422,'실행 항목을 확인하세요.')
        sql = ('INSERT OR IGNORE INTO goal_tasks VALUES(?,?,?)' if data['done']
               else 'DELETE FROM goal_tasks WHERE goal=? AND day=? AND task=?')
        db.execute(sql,(goal,day,data['task']))


def compare(g, r, row, date, settings, weights=None):
    # One incremental paying customer, measured over three billing cycles.
    keep = 1-g['churn']/100
    value = (g['price']-g['cost'])*(1+keep+keep**2)
    late = r['day']>g['deadline']
    missed = r['profit']<g['target'] and (len(r['eta'])!=10 or r['eta']>g['deadline'])
    margin = g['price']-g['cost']
    remaining_months = max(1,(int(g['deadline'][:4])-date.year)*12+int(g['deadline'][5:7])-date.month)
    gap = max(0,g['target']-r['profit'])
    pace = max(0,math.ceil(gap/margin/remaining_months-r['growth'])) if missed else 0
    needed = max(r['short'],pace)
    unused = max(0,g['budget']-r['spent']) if r['spent'] is not None else 0
    funded = min(needed,unused//g['cpa']) if g['cpa'] else 0
    need = needed-funded
    days = calendar.monthrange(date.year,date.month)[1]-date.day+1
    options = []

    def add(key, pool, points, cost):
        rate = points/100
        contacts = min(pool,math.ceil(need*10000/round(points*100))) if rate and need else 0
        effect = min(need,contacts*rate)
        expense = contacts*cost
        unit = expense/effect if effect else None
        options.append(dict(key=key, pool=pool, points=round(points,2), contacts=contacts,
                            daily=math.ceil(contacts/days), gain=round(effect,4), cost=expense,
                            unit=round(unit) if unit is not None else None,
                            net=round(effect*value-expense)))

    add('ads',need if g['cpa'] else 0,100,g['cpa'])
    add('convert',row.get('trial',0),min(settings['lift'],round(100-g['conversion'],2)),settings['trialCost'])
    add('retain',row['paid'],min(settings['prevention'],g['churn']),settings['paidCost'])
    profitable = [o for o in options if o['net']>0]
    best = min(profitable,key=lambda o:(o['unit']/(weights or {}).get(o['key'],1),-o['net'])) if profitable else None
    tasks = []
    if late:
        tasks.append('reset')
    if r['spent'] is None and g['budget']:
        tasks.append('spend')
    if funded:
        tasks.append('budget')
    if not late:
        if best:
            tasks.append(best['key'])
            if best['gain']<need:
                tasks.append('funnel')
        elif need:
            tasks.append('review')
        elif not needed:
            tasks.append('watch')
    tasks.append('check')
    return dict(needed=needed, funded=funded, need=need, options=options, value=round(value),
                best=best['key'] if best and not late else None, tasks=tasks, late=late,
                pace=pace, days=days, settings=settings)


def advise(db,key,g,r,row,date,weights=None):
    saved = db.execute('SELECT settings FROM goal_assumptions WHERE goal=?',(key,)).fetchone()
    result = compare(g,r,row,date,json.loads(saved[0]) if saved else DEFAULTS,weights)
    result['custom'] = bool(saved)
    result['done'] = [v[0] for v in db.execute(
        'SELECT task FROM goal_tasks WHERE goal=? AND day=?',(key,r['day']))]
    return result
