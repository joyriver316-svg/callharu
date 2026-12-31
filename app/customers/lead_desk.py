"""Assigned consultations, using the existing local account service."""
from contextlib import closing
from http.client import HTTPConnection, HTTPException as HTTPError
import json
import os
import re
import sqlite3
from shared.db import sqlstore
from fastapi import HTTPException,Request
from fastapi.responses import JSONResponse

AUTH_PORT=8017
# The account service: this PC, or on the server the container that runs it (infra/compose.yaml).
AUTH_HOST=os.getenv('CG_PORTAL_AUTH_HOST','127.0.0.1')
SCHEMA="""
CREATE TABLE IF NOT EXISTS lead_assignment(lead INTEGER PRIMARY KEY,uid INTEGER);
CREATE TABLE IF NOT EXISTS lead_results(
 lead INTEGER,version INTEGER,actor TEXT,at INTEGER,stage TEXT,summary TEXT,follow TEXT,
 PRIMARY KEY(lead,version));
CREATE TRIGGER IF NOT EXISTS remove_consultation AFTER DELETE ON leads BEGIN
 DELETE FROM lead_assignment WHERE lead=OLD.id;
 DELETE FROM lead_results WHERE lead=OLD.id;
END;
"""


def bind(db,admin,lid,owner):
    uid=None
    if owner and sqlstore.present(admin):
        with closing(sqlstore.reader(admin)) as users:
            r=users.execute('SELECT id FROM accounts WHERE login COLLATE BINARY=? AND enabled=1',(owner,)).fetchone()
            if r:uid=r[0]
    db.execute('REPLACE INTO lead_assignment VALUES(?,?)',(lid,uid))


def backfill(db,admin):
    if not sqlstore.present(admin):return
    for lid,owner in db.execute("SELECT id,owner FROM leads WHERE owner!='' AND id NOT IN (SELECT lead FROM lead_assignment)").fetchall():
        bind(db,admin,lid,owner)


def account_request(portal,request,action,body):
    # The destination is fixed. Never forward other browser cookies or follow redirects.
    token=request.cookies.get('cg_policy_session','')
    # It takes sign-ins that do not come through its public address only under its local name.
    headers={'Host':f'127.0.0.1:{AUTH_PORT}','Origin':f'http://127.0.0.1:{AUTH_PORT}','X-CG-Policy':'1','Content-Type':'application/json'}
    if re.fullmatch(r'[a-zA-Z0-9_-]{1,128}',token):
        headers['Cookie']='cg_policy_session='+token
    conn=HTTPConnection(AUTH_HOST,AUTH_PORT,timeout=10)
    try:
        conn.request('POST','/policy-auth/'+action,json.dumps(body).encode(),headers)
        reply=conn.getresponse()
        cookie=reply.getheader('Set-Cookie','')
        status=reply.status
        reply.read()
    except (OSError,HTTPError):
        raise HTTPException(503,'계정 서버에 연결할 수 없습니다. 관리자에게 문의하세요.') from None
    finally:
        conn.close()
    if status==429:raise HTTPException(429,'로그인 시도가 많습니다. 5분 후 다시 시도하세요.')
    if status in (401,422):raise HTTPException(401,'아이디와 비밀번호를 확인하세요.')
    if status!=200:raise HTTPException(503,'계정 서버를 확인하세요.')
    res=JSONResponse({'ok':True})
    if action=='logout':
        res.delete_cookie('cg_policy_session')
    else:
        match=re.match(r'cg_policy_session=([a-zA-Z0-9_-]{32,128});',cookie)
        if not match:raise HTTPException(503,'로그인 정보를 확인하지 못했습니다.')
        res.set_cookie('cg_policy_session',match[1],max_age=28800,httponly=True,
                       secure=portal.online(request) or request.url.scheme=='https',samesite='strict')
    return res


def results(db,uid=None):
    rows={}
    for r in db.execute("""SELECT r.* FROM lead_results r JOIN leads l ON l.id=r.lead
             LEFT JOIN lead_assignment a ON a.lead=l.id WHERE ? IS NULL OR a.uid=?
             ORDER BY r.version DESC""",(uid,uid)):
        rows.setdefault(r['lead'],[]).append(dict(r))
    return rows


def install(portal):
    @portal.app.post('/api/desk/login')
    def login(request:Request,data:dict):
        return account_request(portal,request,'login',dict(login=portal.field(data,'login',48),password=data.get('password')))

    @portal.app.post('/api/desk/logout')
    def logout(request:Request):
        return account_request(portal,request,'logout',{})

    @portal.app.get('/api/desk')
    def desk(request:Request):
        user=portal.identity(request)
        info=dict(user=user['login'],name=user['name'],admin=bool(user['admin']))
        if user['admin']:return info
        today=portal.lead_follow.datetime.now(portal.lead_follow.KST).date().isoformat()
        with portal.database(True) as db:
            rows=[]
            for r in db.execute("""SELECT l.id,l.shop,l.contact,l.sector,l.volume,l.phone,l.needs,l.follow,l.memo,
                l.stage,l.version,l.created,coalesce((SELECT clock FROM lead_slots WHERE lead=l.id),'') clock,CASE WHEN l.consent='beta-90d-v3-updates' THEN coalesce(r.channel,'') ELSE '' END updates
                FROM leads l JOIN lead_assignment a ON l.id=a.lead
                LEFT JOIN receipts r ON r.lead=l.id AND r.stage=''
                WHERE a.uid=? AND l.owner=? ORDER BY l.id DESC""",(user['id'],user['login'])):
                rows.append(dict(r,**portal.lead_follow.flags(r,today)))
            shift=portal.lead_routing.config(db)['shifts'].get(user['login'],portal.lead_routing.SHIFT)
            return dict(**info,rows=rows,today=today,shift=shift,results=results(db,user['id']),
                        enabled=portal.enabled_notifications(db))

    @portal.app.post('/api/desk/results/{lid}')
    def record(lid:int,request:Request,data:dict):
        user=portal.identity(request)
        if user['admin'] or set(data)-{'version','stage','follow','summary'}:
            raise HTTPException(403,'담당 상담의 결과만 등록할 수 있습니다.')
        return portal.save_lead(lid,data,user['login'],user['id'])
