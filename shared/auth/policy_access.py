"""Accounts, scoped sessions and transactional project history for the loopback lab."""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from contextvars import ContextVar
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from admin.policies import policy_center as c
from admin.policies import policy_recovery as recovery

COOKIE="cg_policy_session"

def hosts():
    # CG_PUBLIC_HOST names the HTTPS addresses a proxy may serve the pages on, separated by commas.
    return [h for h in (x.strip().lower() for x in os.getenv("CG_PUBLIC_HOST","").split(",")) if h]

def public(request):
    return request.headers.get("host","").lower() in hosts()
session=ContextVar("policy_session",default=None)
ROLES=("editor","approver","viewer")
SCHEMA="""
CREATE TABLE IF NOT EXISTS accounts(
 id INTEGER PRIMARY KEY, login TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
 secret TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS account_activity(
 user INTEGER PRIMARY KEY, joined TEXT, last_login TEXT);
CREATE TABLE IF NOT EXISTS memberships(
 project INTEGER, user INTEGER, role TEXT NOT NULL, PRIMARY KEY(project,user));
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user INTEGER,expires INTEGER);
CREATE TABLE IF NOT EXISTS failed(login TEXT PRIMARY KEY,hits INTEGER,started INTEGER);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY,project INTEGER,user INTEGER,actor TEXT,action TEXT,document INTEGER,
 detail TEXT,created TEXT DEFAULT(strftime('%Y-%m-%d %H:%M:%S','now','+9 hours')));
CREATE INDEX IF NOT EXISTS event_project ON events(project,id);
CREATE INDEX IF NOT EXISTS event_document ON events(document,id);
CREATE TABLE IF NOT EXISTS search_terms(document INTEGER PRIMARY KEY,entries TEXT);
CREATE TABLE IF NOT EXISTS authors(document INTEGER PRIMARY KEY,user INTEGER);
"""+recovery.SCHEMA

def immediate():
    # Web registrations go live atomically. Offline import tools stage their own batches.
    return session.get() is not None

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def password(value,salt=None,minimum=12):
    if salt is not None:
        minimum=4
    if not isinstance(value,str) or not minimum<=len(value)<=128 or not value.strip():
        raise HTTPException(422,f"비밀번호는 {minimum}~128자로 입력하세요.")
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.pbkdf2_hmac("sha256",value.encode(),bytes.fromhex(salt),600000).hex()

def identity(db,optional=False):
    row=db.execute("""SELECT a.id,a.login,a.name,a.admin FROM accounts a JOIN sessions s
         ON s.user=a.id WHERE a.enabled=1 AND s.token=? AND s.expires>?""",
         (session.get(),time.time())).fetchone()
    if not row:
        if optional:
            return None
        raise HTTPException(401,"로그인이 필요합니다.")
    return dict(row)

def role(db,pid):
    if session.get() is None:  # offline maintenance and isolated test database
        return "owner"
    u=identity(db)
    if u["admin"]:
        return "owner"
    r=db.execute("SELECT role FROM memberships WHERE user=? AND project=?",(u["id"],pid)).fetchone()
    return r[0] if r else None

def require(db,pid,*roles):
    r=role(db,pid)
    if r!="owner" and r not in roles:
        raise HTTPException(403,"이 작업에 필요한 권한이 없습니다.")
    return r

def visible(db):
    if session.get() is None:
        return None
    u=identity(db)
    if u["admin"]:
        return None
    return {r[0] for r in db.execute("SELECT project FROM memberships WHERE user=?",(u["id"],))}

def distinct(db,pid,*documents):
    require(db,pid,"approver")
    if session.get() is not None:
        uid=identity(db)["id"]
        if any(db.execute("SELECT 1 FROM authors WHERE document=? AND user=?",(d,uid)).fetchone()
               for d in documents):
            raise HTTPException(403,"본인이 등록하거나 수정한 정책은 다른 승인자가 검토해야 합니다.")

def log(db,pid,action,did=None,**detail):
    u=identity(db) if session.get() is not None else None
    if did:
        d=db.execute("SELECT name,kind,version,state FROM documents WHERE project=? AND id=?",(pid,did)).fetchone()
        if d:
            detail.update(dict(d))
    db.execute("INSERT INTO events(project,user,actor,action,document,detail) VALUES(?,?,?,?,?,?)",
        (pid,u["id"] if u else None,(u["name"]+" ("+u["login"]+")") if u else "시스템",
         action,did,json.dumps(detail,ensure_ascii=False)))

def authored(db,pid,did,action,**detail):
    if session.get() is not None:
        db.execute("INSERT INTO authors VALUES(?,?)",(did,identity(db)["id"]))
    log(db,pid,action,did,**detail)

def ws_access(ws,pid):
    session.set(digest(ws.cookies.get(COOKIE,"")))
    with c.connection() as db:
        require(db,pid,*ROLES)

def install(app,manager):
    @app.middleware("http")
    async def gate(request:Request,call_next):
        path=request.url.path
        if not path.startswith(("/project-","/policy-auth")):
            return await call_next(request)
        online=public(request)
        if not online and request.headers.get("host") not in ("localhost:8017","127.0.0.1:8017","localhost:8016","127.0.0.1:8016","testserver") and not request.headers.get("host","").startswith("127.0.0.1:"):
            return JSONResponse({"detail":"로컬 주소로 연결하세요."},status_code=403)
        if online and path=="/policy-auth/setup":
            # Otherwise whoever finds the address first becomes the administrator.
            return JSONResponse({"detail":"첫 관리자는 서버에 직접 연결해 등록하세요."},status_code=403)
        key=session.set(digest(request.cookies.get(COOKIE,"")))
        try:
            if request.method not in ("GET","HEAD"):
                if (request.headers.get("origin")!=("https://" if online else "http://")+request.headers["host"]
                        or request.headers.get("x-cg-policy")!="1"):
                    raise HTTPException(403,"정책 관리센터에서 다시 요청하세요.")
            if path not in (*recovery.PUBLIC,"/policy-auth/status","/policy-auth/login","/policy-auth/setup"):
                with c.connection() as db:
                    u=identity(db)
                    if path.startswith("/policy-auth/accounts") or request.method=="POST" and path.rstrip("/") in ("/project-options","/project-industries"):
                        require(db,0)
                    match=re.fullmatch(r"/(?:project-options|project-greeting)/([0-9]+)(/.*)?",path)
                    if not match and path.startswith(("/project-options/","/project-greeting/")) and path.rstrip("/")!="/project-options/directory":
                        raise HTTPException(403,"프로젝트 주소를 확인하세요.")
                    if match:
                        pid=int(match[1])
                        tail=(match[2] or "").rstrip("/")
                        require(db,pid,*ROLES)
                        if request.method=="POST" and tail!="/search":
                            if immediate() and (tail.endswith(("/submit","/reject","/decision"))):
                                raise HTTPException(410,"즉시 적용 방식입니다. 관리센터를 새로고침하세요.")
                            if tail=="/diagnosis":
                                require(db,pid,*ROLES)  # own completed comparison only
                            elif tail=="/customer-calls" or tail.startswith("/customer-calls/"):
                                require(db,pid,"editor","approver")
                            elif tail=="/trash" or tail=="/members":
                                require(db,pid)
                            elif tail in ("/notes","/docs","/kinds","/dictate","/designer/review","/designer/apply") or tail=="/dictionary/propose" or tail.endswith(("/edit","/submit")):
                                require(db,pid,"editor")
                            elif immediate() and re.fullmatch(r"/docs/[0-9]+(?:/proposal/[^/]+)?",tail):
                                require(db,pid,"editor","approver")
                            else:
                                require(db,pid,"approver")
            response=await call_next(request)
            response.headers["Cache-Control"]="no-store"
            return response
        except HTTPException as exc:
            return JSONResponse({"detail":exc.detail},status_code=exc.status_code)
        finally:
            session.reset(key)

    if not manager:
        return

    recovery.install(app)

    @app.get("/policy-auth/status")
    def status():
        with c.connection() as db:
            return dict(setup=not db.execute("SELECT 1 FROM accounts").fetchone(),user=identity(db,True),recovery=recovery.channels(db))

    def locked(started):
        seconds=max(1,started+300-int(time.time()))
        return JSONResponse({"detail":"로그인 시도 횟수를 초과했습니다.","retryAfter":seconds},
                            status_code=429,headers={"Retry-After":str(seconds)})

    @app.post("/policy-auth/setup")
    @app.post("/policy-auth/login")
    def sign(request:Request,body:dict):
        login=c.field(body.get("login"),48).lower()
        pw=body.get("password")
        if not re.fullmatch(r"[a-z0-9_.-]{3,48}",login):
            raise HTTPException(422,"아이디는 영문, 숫자, 점, 밑줄, 하이픈 3~48자입니다.")
        now=int(time.time())
        token=secrets.token_urlsafe(32)
        with c.connection(True) as db:
            if request.url.path=="/policy-auth/setup":
                if db.execute("SELECT 1 FROM accounts").fetchone():
                    raise HTTPException(409,"이미 관리자가 등록되어 있습니다.")
                uid=db.execute("INSERT INTO accounts(login,name,secret,admin) VALUES(?,?,?,1)",
                               (login,c.field(body.get("name"),50),password(pw,minimum=12 if os.getenv("CG_PUBLIC_HOST") else 4))).lastrowid
            else:
                failed=db.execute("SELECT * FROM failed WHERE login=?",(login,)).fetchone()
                if failed and now-failed["started"]<300 and failed["hits"]>=6:
                    return locked(failed["started"])
                user=db.execute("SELECT * FROM accounts WHERE login=? AND enabled=1",(login,)).fetchone()
                stored=user["secret"] if user else "00"*16+":"
                check=password(pw,stored.split(":")[0])
                uid=user["id"] if user and hmac.compare_digest(check,stored) else None
                if not uid:
                    if failed and now-failed["started"]<300:
                        db.execute("UPDATE failed SET hits=hits+1 WHERE login=?",(login,))
                        if failed["hits"]+1>=6:
                            return locked(failed["started"])
                    else:
                        db.execute("INSERT OR REPLACE INTO failed VALUES(?,1,?)",(login,now))
            if uid:
                db.execute("""INSERT INTO account_activity(user,last_login) VALUES(?,datetime('now','+9 hours'))
                              ON CONFLICT(user) DO UPDATE SET last_login=excluded.last_login""",(uid,))
                if request.url.path.endswith("/setup"):
                    db.execute("UPDATE account_activity SET joined=last_login WHERE user=?",(uid,))
                db.execute("DELETE FROM failed WHERE login=?",(login,))
                db.execute("DELETE FROM sessions WHERE expires<=? OR token=?",(now,session.get()))
                db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),uid,now+28800))
        if not uid:
            raise HTTPException(401,"아이디 또는 비밀번호를 확인하세요.")
        res=JSONResponse({"ok":True})
        res.set_cookie(COOKIE,token,max_age=28800,httponly=True,samesite="strict",
                       secure=public(request) or request.url.scheme=="https",path="/")
        return res

    @app.post("/policy-auth/logout")
    def logout():
        with c.connection(True) as db:
            db.execute("DELETE FROM sessions WHERE token=?",(session.get(),))
        res=JSONResponse({"ok":True})
        res.delete_cookie(COOKIE)
        return res

    @app.post("/policy-auth/password")
    def change(body:dict):
        with c.connection(True) as db:
            uid=identity(db)["id"]
            old=db.execute("SELECT secret FROM accounts WHERE id=?",(uid,)).fetchone()[0]
            if not hmac.compare_digest(password(body.get("old"),old.split(":")[0]),old):
                raise HTTPException(403,"현재 비밀번호를 확인하세요.")
            db.execute("UPDATE accounts SET secret=? WHERE id=?",(password(body.get("password")),uid))
            db.execute("DELETE FROM sessions WHERE user=?",(uid,))
            return {"ok":True}

    @app.get("/policy-auth/accounts")
    def accounts():
        with c.connection() as db:
            require(db,0)
            return [dict(r) for r in db.execute("""SELECT a.id,a.login,a.name,a.admin,a.enabled,t.joined,t.last_login,
                coalesce(f.hits,0) AS failures,CASE WHEN f.hits>=6 THEN datetime(f.started+300,'unixepoch','+9 hours') END AS `unlock`,
                (SELECT group_concat(DISTINCT m.role) FROM memberships m WHERE m.user=a.id AND m.project NOT IN (SELECT project FROM trash)) AS roles
                FROM accounts a LEFT JOIN account_activity t ON t.user=a.id
                LEFT JOIN failed f ON f.login=a.login AND f.started+300>unixepoch() ORDER BY a.id""")]

    @app.post("/policy-auth/accounts")
    def manage(body:dict):
        with c.connection(True) as db:
            require(db,0)
            uid=body.get("id")
            if uid is None:
                name=c.field(body.get("name"),50)
                login=c.field(body.get("login"),48).lower()
                if not re.fullmatch(r"[a-z0-9_.-]{3,48}",login):
                    raise HTTPException(422,"아이디는 영문, 숫자, 점, 밑줄, 하이픈 3~48자입니다.")
                if db.execute("SELECT 1 FROM accounts WHERE login=?",(login,)).fetchone():
                    raise HTTPException(409,"이미 사용 중인 아이디입니다.")
                uid=db.execute("INSERT INTO accounts(login,name,secret) VALUES(?,?,?)",
                               (login,name,password(body.get("password")))).lastrowid
                db.execute("INSERT INTO account_activity(user,joined) VALUES(?,datetime('now','+9 hours'))",(uid,))
            else:
                if type(uid)!=int or uid==identity(db)["id"] or type(body.get("enabled"))!=bool:
                    raise HTTPException(422,"계정 상태를 확인하세요.")
                if "name" in body:
                    db.execute("UPDATE accounts SET name=? WHERE id=?",(c.field(body["name"],50),uid))
                db.execute("UPDATE accounts SET enabled=? WHERE id=?",(body["enabled"],uid))
                if body.get("password"):
                    db.execute("UPDATE accounts SET secret=? WHERE id=?",(password(body["password"]),uid))
                db.execute("DELETE FROM sessions WHERE user=?",(uid,))
            return {"id":uid}

    @app.get("/project-options/{pid}/members")
    def members(pid:int):
        with c.connection() as db:
            require(db,pid)
            return [dict(r) for r in db.execute("""SELECT a.id,a.login,a.name,a.enabled,m.role FROM accounts a
                LEFT JOIN memberships m ON a.id=m.user AND m.project=? WHERE a.admin=0 ORDER BY a.id""",(pid,))]

    @app.post("/project-options/{pid}/members")
    def grant(pid:int,body:dict):
        with c.connection(True) as db:
            require(db,pid)
            c.project(db,pid)
            uid,r=body.get("user"),body.get("role")
            account=db.execute("SELECT login FROM accounts WHERE id=? AND admin=0",(uid,)).fetchone()
            if not account or r not in (*ROLES,""):
                raise HTTPException(422,"계정 또는 역할을 확인하세요.")
            db.execute("DELETE FROM memberships WHERE project=? AND user=?",(pid,uid))
            if r:
                db.execute("INSERT INTO memberships VALUES(?,?,?)",(pid,uid,r))
            log(db,pid,"권한 변경",account=account[0],role=r)
            return {"ok":True}

    @app.get("/project-options/{pid}/lexicon")
    def terms(pid:int):
        from admin.policies import policy_terms
        with c.connection() as db:
            require(db,pid,*ROLES)
            return policy_terms.describe(db,pid)

    @app.get("/project-options/{pid}/history/{eid}")
    def history_detail(pid:int,eid:int):
        with c.connection() as db:
            require(db,pid,*ROLES)
            event=db.execute("SELECT * FROM events WHERE project=? AND id=?",(pid,eid)).fetchone()
            if not event:
                raise HTTPException(404,"이력이 없습니다.")
            detail=json.loads(event["detail"])
            def lines(key):
                doc=db.execute("SELECT clauses FROM documents WHERE project=? AND id=?",(pid,key)).fetchone()
                return [x["text"] for x in json.loads(doc[0])] if doc else []
            old=lines(detail.get("source"))
            new=lines(event["document"])
            if event["action"]=="통합 승인":
                pair=db.execute("SELECT pair FROM policy_approvals WHERE project=? AND document=?",(pid,event["document"])).fetchone()
                if pair:
                    old=[ref["text"] for ref in json.loads(pair[0]).values() if isinstance(ref,dict) and "text" in ref]
            if detail.get("selected"):
                new=[new[i] for i in detail["selected"]]
            return {"before":old,"after":new}

    @app.get("/project-options/{pid}/history")
    def history(pid:int):
        with c.connection() as db:
            require(db,pid,*ROLES)
            c.project(db,pid)
            return [dict(r,detail=json.loads(r["detail"])) for r in db.execute(
                "SELECT * FROM events WHERE project=? ORDER BY id DESC",(pid,))]

