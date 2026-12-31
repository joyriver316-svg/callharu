"""Callharu operations console. Reuses staff sessions, customer data and KAT policies."""
from contextlib import closing
from datetime import datetime
import hashlib
import json
import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from admin.policies import policy_center as center
from shared.auth import policy_access as access
from admin import masters
from phone.inbound import service_codes
from phone.kat import kat_phone
from shared.db import sqlstore
if __package__:
    from . import dev_desk, local_learning, local_shop
else:
    import dev_desk, local_learning, local_shop

PREFIX = '/policy-auth/console'
backup_lock = threading.Lock()


def authorized():
    with center.connection() as db:
        access.require(db, 0)
        return access.identity(db)['login']


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS shop_lines(
        uid INTEGER PRIMARY KEY, project INTEGER UNIQUE, code TEXT UNIQUE, fingerprint TEXT,
        updated INTEGER, active INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS phone_snapshots(
        project INTEGER, revision INTEGER, data TEXT, PRIMARY KEY(project,revision))""")
    db.execute("""CREATE TABLE IF NOT EXISTS console_log(
        id INTEGER PRIMARY KEY, at INTEGER, actor TEXT, action TEXT, uid INTEGER, detail TEXT)""")


def log(db, actor, action, uid=None, detail=''):
    tables(db)
    db.execute("INSERT INTO console_log(at,actor,action,uid,detail) VALUES(unixepoch(),?,?,?,?)",
               (actor,action,uid,detail))


def rows(db, sql, *params):
    return [dict(r) for r in db.execute(sql,params)]


def shop_path(p, uid):
    return p.DB.parent / f'shop-{int(uid)}.json'


def saved(p, uid):
    import dev_maria
    path = shop_path(p, uid)
    if dev_maria.shop_db(path):
        return dev_maria.load_shop(path)[0]
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text('utf8'))
    except (ValueError,OSError):
        raise HTTPException(409, f'매장 {uid}의 저장 파일을 확인하세요.')


def customer(db, uid):
    row = db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()
    if not row:
        raise HTTPException(404,'매장을 찾지 못했습니다.')
    return json.loads(row[0])


def content(profile, data):
    values = data.get('values',{})
    shop = values.get('shop') or profile['shop']
    sector = values.get('sector') or profile['sector']
    rules = [(r[0],r[1]) for r in data.get('rules',profile.get('rules',[]))]
    for item in data.get('materials',[]):
        if not item.get('paused'):
            rules.extend((r['question'],r['answer']) for r in item['entries'])
    for row in data.get('inbox',[]):
        if row['state']=='learned' and row.get('answer'):
            rules.append((row['question'],row['answer']))
    snapshot=dict(values=values or dict(shop=shop,sector=sector),
                  rules=data.get('rules',[[q,a,q] for q,a in profile.get('rules',[])]),
                  materials=[m for m in data.get('materials',[]) if not m.get('paused')],
                  inbox=[{k:r[k] for k in ('id','state','question','topic','answer','aliases','expand') if k in r} for r in data.get('inbox',[]) if r['state']=='learned'])
    return dict(shop=shop,sector=sector,rules=rules,snapshot=snapshot,
                greeting=values.get('first') or f'안녕하세요. {shop}입니다.',
                closing=values.get('last',''),voice=values.get('voice','F1'))


def fingerprint(record):
    return hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()


def line_status(p, uid, profile, data):
    if not sqlstore.present(p.ADMIN):
        return '미연결'
    with closing(sqlstore.reader(p.ADMIN)) as db:
        if not sqlstore.has(db,'shop_lines'):
            return '미연결'
        row=db.execute("""SELECT l.fingerprint FROM shop_lines l JOIN service_codes c ON c.code=l.code
            AND l.project=c.project JOIN projects t ON t.id=l.project WHERE l.uid=? AND l.active=1
            AND t.active=1 AND t.id NOT IN (SELECT project FROM trash)""",(uid,)).fetchone()
    if not row:
        return '미연결'
    return '적용 완료' if row[0]==fingerprint(content(profile,data)) else '변경 사항 미적용'


def update_line(db, uid, record, body, actor):
    tables(db)
    line=db.execute('SELECT * FROM shop_lines WHERE uid=?',(uid,)).fetchone()
    if (line['fingerprint'] if line else None)!=body.get('previous') or fingerprint(record)!=body.get('fingerprint'):
        raise HTTPException(409,'자료가 변경되었습니다. 새로고침 후 다시 확인하세요.')
    if body.get('action')=='disconnect':
        if not line or not line['active']:
            raise HTTPException(409,'연결된 코드가 없습니다.')
        db.execute('DELETE FROM service_codes WHERE code=? AND project=?',(line['code'],line['project']))
        db.execute('UPDATE shop_lines SET active=0,updated=unixepoch() WHERE uid=?',(uid,))
        log(db,actor,'전화 연결 해제',uid,line['code'])
        return
    code=body.get('code')
    if not service_codes.valid(code) or not record['rules']:
        raise HTTPException(422,'서비스 코드 4자리와 저장된 상담 규정이 필요합니다.')
    if db.execute('SELECT 1 FROM shop_lines WHERE code=? AND uid<>? AND active=1',(code,uid)).fetchone():
        raise HTTPException(409,'이미 사용 중인 서비스 코드입니다.')
    assigned=db.execute('SELECT project FROM service_codes WHERE code=?',(code,)).fetchone()
    if assigned and (not line or assigned[0]!=line['project']):
        raise HTTPException(409,'다른 프로젝트가 사용 중인 코드입니다.')
    args=(record['shop'],f'매장 {uid}',record['sector'],record['greeting'])
    if line:
        pid=line['project']
        center.project(db,pid)
        db.execute('UPDATE projects SET company=?,site=?,category=?,greeting=? WHERE id=?',(*args,pid))
        db.execute('DELETE FROM service_codes WHERE code=? AND project=?',(line['code'],pid))
    else:
        pid=db.execute('INSERT INTO projects(company,site,category,greeting) VALUES(?,?,?,?)',args).lastrowid
    profile=dict(center.DEFAULT_PROFILE,closing=record['closing'],voice=record['voice'])
    db.execute('INSERT OR REPLACE INTO profiles VALUES(?,?)',(pid,json.dumps(center.validate_profile(profile))))
    clauses=[dict(place=f'가게 안내 {i}',text=f'{q} · {a}') for i,(q,a) in enumerate(record['rules'],1)]
    raw=json.dumps(clauses,ensure_ascii=False).encode()
    center.store_in(db,pid,'매장 상담 자료','운영 안내',raw,clauses)
    revision=center.project(db,pid)['revision']
    db.execute('INSERT INTO phone_snapshots VALUES(?,?,?)',(pid,revision,json.dumps(record['snapshot'],ensure_ascii=False)))
    db.execute("INSERT INTO service_codes VALUES(?,?,'local',?)",(code,pid,f'매장 {uid}'))
    db.execute('UPDATE shop_lines SET code=NULL WHERE active=0 AND code=?',(code,))
    db.execute('INSERT OR REPLACE INTO shop_lines VALUES(?,?,?,?,unixepoch(),1)',(uid,pid,code,fingerprint(record)))
    log(db,actor,'전화 정책 적용',uid,code)


def backups(p):
    base=p.DB.parent/'backups'
    return sorted([d.name for d in base.glob('20*') if (d/'manifest.json').is_file()],reverse=True)


def backup(p, dump=None):
    base=p.DB.parent/'backups'
    base.mkdir(exist_ok=True)
    name=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    with backup_lock, local_shop.lock:
        tmp=Path(tempfile.mkdtemp(dir=base))
        try:
            if dump is None:
                import dev_maria
            if dump:
                dump(tmp/'callharu.sql')
            elif dev_maria.shop_db(p.DB):
                dev_maria.dump(tmp/'callharu.sql')
            else:
                for path in [p.DB,p.ADMIN]:
                    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(tmp/path.name)) as dst:
                        src.backup(dst)
                        dst.execute('DELETE FROM sessions')
                        dst.commit()
                        dst.execute('VACUUM')
                        if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                            raise HTTPException(500,'백업 검증 실패')
                for path in p.DB.parent.glob('shop-*.json'):
                    raw=path.read_bytes()
                    json.loads(raw)
                    (tmp/path.name).write_bytes(raw)
            manifest={}
            for f in tmp.iterdir():
                with f.open('rb') as stream:
                    manifest[f.name]=hashlib.file_digest(stream,'sha256').hexdigest()
            (tmp/'manifest.json').write_text(json.dumps(manifest),'utf8')
            tmp.rename(base/name)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
    return name


def install(app,p,root, *, get_shop=None, dump=None, model_status=None):
    if model_status is None:
        from model_link import link
        model_status = lambda: (link.ready(), link.state)
    def store_for(uid):
        return get_shop(uid) if get_shop else local_learning.get(shop_path(p,uid))

    assets=root/'admin'
    p.local_line_status=line_status
    @app.middleware('http')
    async def record_admin_action(request, call_next):
        path=request.url.path
        events={'/policy-auth/accounts':'담당자 계정 변경','/policy-auth/password':'비밀번호 변경',
                '/api/billing':'요금·비용 변경','/api/goals':'영업 목표 변경',
                '/api/conversion':'전환 정보 변경'}
        if path.startswith('/project-options/') and path.endswith('/members'):
            events[path]='프로젝트 권한 변경'
        if request.method!='POST' or path not in events:
            return await call_next(request)
        try:
            actor=p.identity(request)['login']
        except HTTPException:
            actor=None
        response=await call_next(request)
        if actor and 200<=response.status_code<300:
            with center.connection(True) as db:
                log(db,actor,events[path])
        return response

    @app.get('/admin')
    def console(request:Request):
        if 'project' in request.query_params:
            return RedirectResponse('/admin/policies?'+str(request.query_params))
        return FileResponse(assets/'console.html',headers={'Cache-Control':'no-store',
            'Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"})

    @app.get('/admin/console.js')
    def script():
        return FileResponse(assets/'console.js',media_type='text/javascript')

    @app.get('/admin/console.css')
    def style():
        return FileResponse(assets/'console.css',media_type='text/css')

    @app.get(PREFIX+'/masters')
    def master_values(actor=Depends(authorized)):
        return dict(items=masters.catalog(p))

    @app.get(PREFIX+'/overview')
    def overview(actor=Depends(authorized)):
        with center.connection(True) as db:
            tables(db)
            lines={r['uid']:r for r in rows(db,"""SELECT l.*, (SELECT count(*) FROM customer_calls WHERE project=l.project) calls,
                EXISTS(SELECT 1 FROM service_codes s JOIN projects t ON t.id=s.project
                 WHERE s.project=l.project AND s.code=l.code AND t.active=1 AND t.id NOT IN (SELECT project FROM trash)) linked FROM shop_lines l""")}
            audit=rows(db,'SELECT * FROM console_log ORDER BY id DESC LIMIT 100')
        with p.database() as db:
            phone='(SELECT phone FROM member_shops WHERE uid=b.id)' if sqlstore.has(db,'member_shops') else 'NULL'
            shops=rows(db,f"""SELECT b.id uid,b.login,b.profile,{phone} phone,
                (SELECT first_at FROM trial_events WHERE uid=b.id AND kind='join') joined,
                (SELECT last_at FROM trial_events WHERE uid=b.id AND kind='visit') visited,
                (SELECT count(*) FROM studio_sources WHERE uid=b.id) sources,
                (SELECT count(*) FROM trials WHERE uid=b.id) tests,
                (SELECT count(*) FROM trials WHERE uid=b.id AND review AND NOT done) unresolved
                FROM businesses b ORDER BY b.id DESC""")
            tasks=rows(db,'SELECT * FROM dev_tasks ORDER BY id DESC') if sqlstore.has(db,'dev_tasks') else []
            requests=rows(db,"SELECT uid,created,reason,question,reply FROM studio_requests ORDER BY id DESC LIMIT 200")
            leads=rows(db,'SELECT stage,count(*) total FROM leads GROUP BY stage')
            if get_shop:
                payloads={uid:json.loads(raw) for uid,raw in db.execute('SELECT uid,payload FROM shop_data')}
            billing=p.studio_billing.report(db,None,p.now(),admin=True)
        for s in shops:
            if get_shop:
                data=payloads.get(s['uid'], {})
            else:
                data=saved(p,s['uid'])
            record=content(json.loads(s.pop('profile')),data)
            line=lines.get(s['uid'])
            stamp=fingerprint(record)
            s.update(shop=record['shop'],sector=record['sector'],revision=data.get('revision',0),
                     rules=len(record['rules']),materials=len(data.get('materials',[])),
                     pending=sum(r['state']=='pending' for r in data.get('inbox',[])),
                     learned=sum(r['state']=='learned' for r in data.get('inbox',[])),
                     line=line,stale=bool(line and line['fingerprint']!=stamp))
        models,transport=model_status()
        return dict(shops=shops,tasks=tasks,requests=requests,leads=leads,billing=billing,audit=audit,
                    backups=backups(p),models=models,transport=transport,kat=bool(kat_phone.secret()),
                    free=shutil.disk_usage(p.DB.parent).free,now=p.now())

    @app.get(PREFIX+'/shops/{uid}')
    def details(uid:int,actor=Depends(authorized)):
        with p.database() as db:
            profile=customer(db,uid)
            sources=rows(db,'SELECT name,kind,created,facts FROM studio_sources WHERE uid=? ORDER BY id DESC',uid)
            history=rows(db,'SELECT created,question,answer,review,done FROM trials WHERE uid=? ORDER BY id DESC LIMIT 50',uid)
        with local_shop.lock:
            store=store_for(uid)
            data=store.data
            record=content(profile,data)
            stamp=fingerprint(record)
            record.pop('snapshot')
            inbox=store.review()['rows'] if data else []
        with center.connection(True) as db:
            log(db,actor,'매장 상세 조회',uid)
        return dict(**record,fingerprint=stamp,materials=data.get('materials',[]),
                    sources=sources,inbox=inbox,history=history,values=data.get('values',{}))

    @app.post(PREFIX+'/shops/{uid}')
    def change(uid:int,body:dict,actor=Depends(authorized)):
        action=p.field(body,'action',16)
        with p.database() as db:
            profile=customer(db,uid)
        if action in ('approve','cancel','finish'):
            with p.database() as db:
                db.execute('BEGIN IMMEDIATE')
                dev_desk.manage_tasks(p,db,uid,action,body)
            with center.connection(True) as db:
                log(db,actor,{'approve':'일정 승인','cancel':'일정 취소','finish':'업무 완료'}[action],uid,str(body['id']))
        elif action in ('connect','disconnect','learn','restore','undo','ignore','test'):
            with local_shop.lock:
                store=store_for(uid)
                record=content(profile,store.data)
                if action in ('connect','disconnect'):
                    with center.connection(True) as db:
                        update_line(db,uid,record,body,actor)
                else:
                    if not store.data:
                        raise HTTPException(409,'고객 앱에서 가게 정보를 먼저 저장하세요.')
                    if action=='test':
                        return store.resolve(p.field(body,'question',160))
                    if body.get('fingerprint')!=fingerprint(record):
                        raise HTTPException(409,'저장 내용이 바뀌었습니다. 다시 확인하세요.')
                    if action=='restore' and not any(r['id']==body.get('id') and r.get('previous') for r in store.data.get('inbox',[])):
                        raise HTTPException(409,'복원할 이전 답변이 없습니다.')
                    store.edit(body)
                    with center.connection(True) as db:
                        log(db,actor,{'learn':'답변 학습','restore':'이전 답변 복원','undo':'검토로 복귀','ignore':'질문 제외'}[action],uid,str(body['id']))
        else:
            raise HTTPException(422,'지원하지 않는 작업입니다.')
        return {'ok':True}

    @app.post(PREFIX+'/verify')
    def verify_backup(body:dict,actor=Depends(authorized)):
        name=body.get('name')
        if name not in backups(p):
            raise HTTPException(404,'백업을 찾을 수 없습니다.')
        folder=p.DB.parent/'backups'/name
        try:
            manifest=json.loads((folder/'manifest.json').read_text('utf8'))
            if 'callharu.sql' not in manifest and not {p.DB.name,p.ADMIN.name}.issubset(manifest):
                raise ValueError()
            for filename,digest in manifest.items():
                path=folder/filename
                if path.resolve().parent!=folder.resolve():
                    raise ValueError()
                with path.open('rb') as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:
                        raise ValueError()
        except (ValueError,TypeError,OSError,AttributeError):
            raise HTTPException(409,'파일이 손상되었거나 누락되었습니다.')
        with center.connection(True) as db:
            log(db,actor,'백업 검증',detail=name)
        return dict(ok=True)

    @app.post(PREFIX+'/backup')
    def create_backup(actor=Depends(authorized)):
        name=backup(p,dump)
        with center.connection(True) as db:
            log(db,actor,'백업 생성',detail=name)
        return dict(name=name)
