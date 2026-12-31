"""History is tenant-local. Restore always writes a new revision."""
import hashlib
import copy
from app.settings import studio_safety as safety
import json
from fastapi import HTTPException,Request
from app.stores import studio_learning as learn
from app.stores import studio_questions as sq
from admin.policies.policy_ontology import key

SCHEMA=safety.SCHEMA+"""
CREATE TABLE IF NOT EXISTS answer_archive(
 id INTEGER PRIMARY KEY,uid INTEGER,source INTEGER,created INTEGER,action TEXT,content TEXT);
CREATE INDEX IF NOT EXISTS archive_owner ON answer_archive(uid,source,id);
CREATE TABLE IF NOT EXISTS rule_archive(
 id INTEGER PRIMARY KEY,uid INTEGER,ref TEXT,phrase TEXT,created INTEGER,action TEXT,content TEXT);
CREATE INDEX IF NOT EXISTS archive_rule ON rule_archive(uid,ref,phrase,id);
CREATE TRIGGER IF NOT EXISTS archive_new_rule AFTER INSERT ON studio_learning
WHEN NEW.rule <> COALESCE((SELECT content FROM rule_archive WHERE uid=NEW.uid AND ref=NEW.ref
 AND phrase=NEW.phrase ORDER BY id DESC LIMIT 1),'')
BEGIN
 INSERT INTO rule_archive(uid,ref,phrase,created,action,content)
 VALUES(NEW.uid,NEW.ref,NEW.phrase,unixepoch(),'자동 학습',NEW.rule);
END;
"""


def migrate(db):
    # Older rules have no timestamp. A copied rule is not a new learning event.
    db.execute("""INSERT INTO rule_archive(uid,ref,phrase,created,action,content)
        SELECT uid,ref,phrase,NULL,'기존 학습',rule FROM studio_learning AS l
        WHERE NOT EXISTS(SELECT 1 FROM rule_archive AS a WHERE a.uid=l.uid
        AND a.ref=l.ref AND a.phrase=l.phrase)
        GROUP BY uid,ref,phrase,rule ORDER BY MIN(l.rowid)""")


def token(*values):
    return hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()


def collect(portal,db,uid,p):
    docs=portal.studio_knowledge.sources(db,uid)
    rev=learn.version(p,docs)
    groups={}
    for doc in docs:
        if doc['kind']!='보완':continue
        f=doc['facts'][0]
        ident=token(uid,'owner',f.get('guide'),f.get('expected'),key(f.get('variant','')))
        g=groups.setdefault(ident,dict(kind='owner',source=doc['id'],title=f.get('variant') or f['question'],
            topic=f['subject'],active=True,versions=[]))
        g['versions'].append(dict(created=doc['created'],action=f.get('historyAction',f['place']),text=f['text']))
        for r in db.execute('SELECT * FROM answer_archive WHERE uid=? AND source=? ORDER BY id DESC',(uid,doc['id'])):
            g['versions'].append(dict(created=r['created'],action=r['action'],text=r['content']))
    active={(r['ref'],key(r['heard'])):r for r in learn.read(db,uid,rev)}
    for row in db.execute('SELECT * FROM rule_archive WHERE uid=? ORDER BY id DESC',(uid,)):
        pair=(row['ref'],row['phrase'])
        rule=json.loads(row['content'])
        ident=token(uid,'ai',*pair)
        g=groups.setdefault(ident,dict(kind='ai',title=rule['heard'],topic=rule['topic'],active=pair in active,versions=[]))
        g['versions'].append(dict(created=row['created'],action=row['action'],rule=rule))
    for ident,g in groups.items():
        g['id']=ident
        versions=g['versions']
        for n,v in enumerate(reversed(versions),1):v['number']=n
        g['head']=versions[0]['number']
        if g['kind']=='ai' and g['active']:
            r=versions[0]['rule']
            actual=active[r['ref'],key(r['heard'])]
            g['head']=next((v['number'] for v in versions if v['rule']==actual),None)
            if not g['head']:g['active']=False
    revision=token(rev,active_values(active),groups)
    return docs,rev,revision,groups


def active_values(active):
    return [active[k] for k in sorted(active)]


def edit_rule(portal,data,old):
    r=old.copy()
    if data.get('disabled') is True:
        r['disabled']=True
        return r
    r.pop('disabled',None)
    for name in ('patch','phrase','word'):
        r[name]=portal.field(data,name,160 if name=='patch' else 40,True)
    r['phrase']=key(r['phrase'])
    if r['patch'] and (not learn.eligible(r,r['patch']) or learn.meaning(r,r['patch'])!=r['aspect']):
        raise HTTPException(422,'교정 문장은 같은 주제와 문의 유형을 유지해 주세요.')
    if r['phrase'] or r['word']:
        if (len(r['phrase'])<2 or r['phrase'] not in key(r['patch'] or r['heard'])
                or learn.RISK.search(key(r['word'])) or sq.intent(r['word'])!=r['aspect']):
            raise HTTPException(422,'인식한 질문에 포함된 표현과 같은 분류의 표준 용어를 입력하세요.')
    return r


def prepare(portal,db,uid,data,docs,rev,revision,groups):
    ident=portal.field(data,'id',64)
    g=groups.get(ident)
    if not g:raise HTTPException(404,'항목을 찾을 수 없습니다.')
    if data.get('revision')!=revision or not g['active']:
        raise HTTPException(409,'정책 또는 이력이 변경됐습니다. 이력을 다시 열어 주세요.')
    versions={v['number']:v for v in g['versions']}
    old=versions[g['head']]
    restore=data.get('restore')
    if restore is not None and (type(restore)!=int or restore not in versions or restore==g['head']):
        raise HTTPException(422,'복원할 버전을 확인하세요.')
    action=f'v{restore} 복원' if restore else '직접 수정'
    previous=copy.deepcopy(docs)
    rules=learn.read(db,uid,rev)
    candidate=rules
    if g['kind']=='owner':
        text=versions[restore]['text'] if restore else portal.field(data,'text',250)
        if len(key(text))<2 or text.endswith('?') or key(text) in ('몰라요','모름','미정','모르겠습니다'):
            raise HTTPException(422,'고객에게 안내할 답변을 입력하세요.')
        if text==old['text']:raise HTTPException(422,'현재 답변과 같습니다.')
        doc=next(d for d in docs if d['id']==g['source'])
        doc['facts'][0].update(text=text,object=text,place=action)
        proposal=text
    else:
        rule=versions[restore]['rule'] if restore else edit_rule(portal,data,old['rule'])
        if rule==old['rule']:raise HTTPException(422,'현재 규칙과 같습니다.')
        candidate=[rule if r==old['rule'] else r for r in rules]
        proposal=rule
    return g,action,proposal,previous,rules,candidate


def install(portal):
    @portal.app.get('/api/history')
    def history(request:Request):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,p=portal.current(db,request)
            _,_,revision,groups=collect(portal,db,uid,p)
            row=db.execute('SELECT checked,summary FROM studio_safety WHERE uid=?',(uid,)).fetchone()
            check=dict(json.loads(row['summary']),checked=row['checked']) if row else None
        return dict(revision=revision,safety=check,items=sorted(groups.values(),key=lambda g:g['versions'][0]['created'] or 0,reverse=True))

    @portal.app.post('/api/history')
    def change(request:Request,data:dict):
        ident=portal.field(data,'id',64)
        with portal.database(True) as db:
            uid,p=portal.current(db,request)
            docs,rev,revision,groups=collect(portal,db,uid,p)
            g,action,proposal,previous,rules,candidate=prepare(portal,db,uid,data,docs,rev,revision,groups)
            versions=g['versions']
            old=next(v for v in versions if v['number']==g['head'])
            now=portal.now()
            report=safety.compare(portal,p,sq.load(db,uid),safety.recent(db,uid,now),
                                  g['title'],previous,docs,rules,candidate)
            ticket=token(uid,ident,revision,action,proposal,report)
            if report['count'] and data.get('confirmation')!=ticket:
                return dict(ok=False,confirmation=ticket,safety=report)
            if g['kind']=='owner':
                doc=next(d for d in docs if d['id']==g['source'])
                archive=db.execute('INSERT INTO answer_archive(uid,source,created,action,content) VALUES(?,?,?,?,?)',
                   (uid,g['source'],old['created'],old['action'],old['text'])).lastrowid
                doc['facts'][0].update(historyAction=action,historyId=archive)
                doc['created']=now
                db.execute('UPDATE studio_sources SET facts=?,created=? WHERE uid=? AND id=?',
                   (json.dumps(doc['facts'],ensure_ascii=False),now,uid,g['source']))
                learn.save(db,uid,learn.version(p,docs),rules)
            else:
                rule=proposal
                payload=json.dumps(rule,ensure_ascii=False)
                ref,phrase=rule['ref'],key(rule['heard'])
                db.execute('UPDATE studio_learning SET rule=? WHERE uid=? AND version=? AND ref=? AND phrase=?',
                           (payload,uid,rev,ref,phrase))
                db.execute('INSERT INTO rule_archive(uid,ref,phrase,created,action,content) VALUES(?,?,?,?,?,?)',
                           (uid,ref,phrase,now,action,payload))
            summary={k:v for k,v in report.items() if k!='issues'}
            summary.update(entry=ident,action=action,version=len(versions)+1)
            db.execute('REPLACE INTO studio_safety(uid,checked,summary) VALUES(?,?,?)',
                       (uid,now,json.dumps(summary,ensure_ascii=False)))
        return dict(ok=True,safety=report)
