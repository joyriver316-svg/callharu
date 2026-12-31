"""Authenticated weekly review and owner corrections. Only comparison counts persist."""
import json
from datetime import datetime
from fastapi import HTTPException,Request
from app.dashboard import studio_growth as growth
from app.stores import studio_learning as learn
from app.stores import studio_questions as sq

SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_reviews(
 uid INTEGER, ref TEXT, source INTEGER, created INTEGER, method TEXT, summary TEXT,
 PRIMARY KEY(uid,ref));
"""


def review(db,uid,p,now,period=''):
    end=int(datetime.fromtimestamp(now,growth.KST).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())-1
    if period:
        try:chosen=int(datetime.strptime(period,'%Y-%m-%d').replace(tzinfo=growth.KST).timestamp())+86399
        except (TypeError,ValueError,OverflowError,OSError):raise HTTPException(422,'리포트 날짜를 확인하세요.') from None
        if not 0<=chosen<=end:raise HTTPException(422,'완료된 기간만 확인할 수 있습니다.')
        end=chosen
    from app.stores.studio_knowledge import sources
    docs=sources(db,uid)
    items=sq.load(db,uid)
    weekly=growth.summarize(db,uid,end,7,items)
    today=growth.summarize(db,uid,now,1,items)
    issues={}
    for data,label in ((weekly,'해당 기간'),(today,'오늘')):
        for err in data['errors']:
            if err['active']:
                issues.setdefault(err['ref'],[]).append(f"{label} · {err['reason']} {err['count']}회")
    actions=[]
    seen=set()
    for item in items:
        ref=item['ref']
        answer=sq.resolve(item,docs,p)
        if ref not in issues and (not answer['review'] or sq.key(item['question']) in seen):continue
        seen.add(sq.key(item['question']))
        actions.append(dict(ref=ref,question=item['question'],name=item['name'],aspect=item['aspect'],
                            errors=issues.get(ref,[]),current='' if answer['review'] else answer['answer']))
    recent=[]
    names={x['ref']:x['question'] for x in items}
    for r in db.execute("""SELECT r.* FROM studio_reviews r JOIN studio_sources s ON s.uid=r.uid AND s.id=r.source
                          WHERE r.uid=? ORDER BY r.created DESC LIMIT 10""",(uid,)):
        if r['ref'] in names:
            recent.append(dict(question=names[r['ref']],created=r['created'],method=r['method'],**json.loads(r['summary'])))
    return dict(revision=learn.version(p,docs),actions=actions,recent=recent,period=growth.local_day(end).isoformat())


def prepare(portal,db,uid,p,item,data):
    info=review(db,uid,p,portal.now(),data.get('period'))
    if info['revision']!=data.get('revision') or not any(a['ref']==item['ref'] for a in info['actions']):
        raise HTTPException(409,'리포트가 변경되었습니다. 다시 열어 주세요.')
    text=portal.field(data,'answer',250)
    method=portal.field(data,'method',8,choices=('음성','텍스트'))
    if len(sq.key(text))<2 or text.endswith('?') or sq.key(text) in ('몰라요','모름','미정','모르겠습니다'):
        raise HTTPException(422,'실제로 고객에게 안내할 답변을 입력하세요.')
    if sq.blocked(p['sector'],item['question']):raise HTTPException(422,'담당자 확인이 필요한 질문입니다.')
    fact=dict(expected=item['ref'],weekly=True,subject=item['topic'],predicate=item['aspect'],object=text,
              text=text,question=item['question'],aliases=[],place=method+' 답변')
    return dict(name='리포트 · '+item['topic']+' · '+item['aspect'],kind='보완',facts=[fact],method=method)


def metrics(turns):
    def count(rows):
        return dict(total=len(rows),correct=sum(t['correct'] for t in rows),
                    safe=sum(t['compliant'] is True for t in rows),checked=sum(t['compliant'] is not None for t in rows))
    return dict(before=count([t['before'] for t in turns]),after=count(turns))


def commit(db,uid,ref,doc,turns,now):
    source=db.execute('INSERT INTO studio_sources(uid,name,kind,created,facts) VALUES(?,?,?,?,?)',
              (uid,doc['name'],doc['kind'],now,json.dumps(doc['facts'],ensure_ascii=False))).lastrowid
    db.execute('INSERT OR REPLACE INTO studio_reviews VALUES(?,?,?,?,?,?)',
               (uid,ref,source,now,doc['method'],json.dumps(metrics(turns))))


def install(portal):
    @portal.app.get('/api/weekly')
    def weekly(request:Request,period:str=''):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,p=portal.current(db,request)
            result=review(db,uid,p,portal.now(),period)
            from app.dashboard.studio_automation import build
            end=int(datetime.strptime(result['period'],'%Y-%m-%d').replace(tzinfo=growth.KST).timestamp())+86399
            return dict(**result,preview=build(db,uid,end))

    @portal.app.post('/api/weekly/answer')
    def answer(request:Request,data:dict):
        from app.calls.studio_practice import run_pair
        ref=portal.field(data,'ref',40)
        with portal.database() as db:uid,_=portal.current(db,request)
        result=run_pair(portal,uid,ref,request,correction=data)
        return dict(**result,metrics=metrics(result['turns']))
