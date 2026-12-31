"""One approval decision per immutable policy version."""
from fastapi import HTTPException
from admin.policies import policy_center as c
from shared.auth import policy_access as access
from admin.policies import policy_delivery as delivery

SCHEMA=delivery.SCHEMA+"""
CREATE TABLE IF NOT EXISTS policy_requests(
 document INTEGER PRIMARY KEY, requester INTEGER NOT NULL,
 requested TEXT DEFAULT(strftime('%Y-%m-%d %H:%M:%S','now','+9 hours')),
 status TEXT DEFAULT '승인 대기', reviewer INTEGER, reviewed TEXT, reason TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS corrections(
 original INTEGER PRIMARY KEY, revised INTEGER UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS notice_reads(
 user INTEGER, document INTEGER, status TEXT, PRIMARY KEY(user,document,status));
"""

def describe(db,d,uid):
    did=d["id"]
    author=db.execute("SELECT user FROM authors WHERE document=?",(did,)).fetchone()
    r=db.execute("""SELECT r.*,a.name sender,b.name manager FROM policy_requests r
        JOIN accounts a ON a.id=r.requester LEFT JOIN accounts b ON b.id=r.reviewer
        WHERE document=?""",(did,)).fetchone()
    prior=db.execute("""SELECT reason FROM corrections JOIN policy_requests ON original=document
                        WHERE revised=?""",(did,)).fetchone()
    d.update(own=bool(author and author[0]==uid),request=dict(r) if r else None,
             previous=prior[0] if prior else "",
             submittable=d["state"]=="검토 중" and not r and (not author or author[0]==uid))
    return d

def unlocked(db,did):
    if db.execute("SELECT 1 FROM policy_requests WHERE document=? AND status='승인 대기'",(did,)).fetchone():
        raise HTTPException(409,"승인 대기 중에는 수정하거나 삭제할 수 없습니다.")

def revised(db,did,key):
    if db.execute("SELECT 1 FROM policy_requests WHERE document=? AND status='반려'",(did,)).fetchone():
        if db.execute("SELECT 1 FROM corrections WHERE original=?",(did,)).fetchone():
            raise HTTPException(409,"이미 수정한 정책입니다. 최신 수정본을 확인하세요.")
        db.execute("INSERT INTO corrections VALUES(?,?)",(did,key))
        db.execute("UPDATE documents SET state='보관' WHERE id=?",(did,))

def submit(pid:int,did:int):
    with c.connection(True) as db:
        access.require(db,pid,"editor")
        uid=access.identity(db)["id"]
        d=describe(db,c.docrow(db,pid,did),uid)
        if not d["submittable"]:
            raise HTTPException(409,"본인이 작성한 미요청 버전만 요청할 수 있습니다. 반려된 정책은 먼저 수정하세요.")
        if not db.execute("""SELECT 1 FROM accounts a LEFT JOIN memberships m ON m.user=a.id AND m.project=?
            WHERE a.enabled=1 AND a.id!=? AND (a.admin=1 OR m.role='approver')""",(pid,uid)).fetchone():
            raise HTTPException(409,"다른 계정에 이 프로젝트의 승인 관리자 권한을 먼저 지정하세요.")
        db.execute("INSERT OR IGNORE INTO authors VALUES(?,?)",(did,uid))
        db.execute("INSERT INTO policy_requests(document,requester) VALUES(?,?)",(did,uid))
        delivery.enqueue(db,did,"승인 대기")
        access.log(db,pid,"재승인 요청" if d["previous"] else "승인 요청",did)
    return {"ok":True}

def decide(db,pid,did,reason=""):
    if access.session.get() is None:
        return
    uid=access.identity(db)["id"]
    status="반려" if reason else "승인 완료"
    changed=db.execute("""UPDATE policy_requests SET reviewer=?,reviewed=strftime('%Y-%m-%d %H:%M:%S','now','+9 hours'),
        status=?,reason=? WHERE document=? AND status='승인 대기' AND requester!=?""",
        (uid,status,reason,did,uid)).rowcount
    if not changed:
        raise HTTPException(409,"승인 대기 중인 요청이 아닙니다. 목록을 새로고침하세요.")
    delivery.enqueue(db,did,status)
    access.log(db,pid,"정책 반려" if reason else "승인 요청 처리",did,reason=reason)

def reject(pid:int,did:int,body:dict):
    with c.connection(True) as db:
        access.distinct(db,pid,did)
        c.docrow(db,pid,did)
        reason=c.field(body.get("reason"),500)
        decide(db,pid,did,reason)
    return {"ok":True}

def notices(db):
    u=access.identity(db)
    docs=[dict(r) for r in db.execute("""
        SELECT d.project,p.company,p.site,d.name,d.version,d.id,d.state,r.status,r.reason,
               coalesce(r.reviewed,r.requested) stamp,a.name actor,n.user IS NULL unread,
               x.revised
        FROM policy_requests r JOIN documents d ON d.id=r.document
        JOIN projects p ON p.id=d.project JOIN accounts a ON a.id=coalesce(r.reviewer,r.requester)
        LEFT JOIN memberships m ON m.project=p.id AND m.user=:id
        LEFT JOIN notice_reads n ON n.document=d.id AND n.status=r.status AND n.user=:id
        LEFT JOIN corrections x ON x.original=d.id
        WHERE p.id NOT IN (SELECT project FROM trash) AND d.state!='삭제됨'
        AND ((r.status='승인 대기' AND r.requester!=:id AND (:admin OR m.role='approver'))
          OR (r.status!='승인 대기' AND r.requester=:id AND (:admin OR m.role IS NOT NULL)))
        ORDER BY unread DESC,stamp DESC,d.id DESC""",u)]

    return sorted(docs+c.dictionary.notifications(db,u),key=lambda n:(n["unread"],n["stamp"]),reverse=True)

def inbox():
    with c.connection() as db:
        return notices(db)

def seen(body:dict):
    with c.connection(True) as db:
        uid=access.identity(db)["id"]
        for r in notices(db):
            if r["id"]==body.get("id") and r["status"]==body.get("status"):
                db.execute("INSERT OR IGNORE INTO notice_reads VALUES(?,?,?)",(uid,r["id"],r["status"]))
                break
    return {"ok":True}

def install(app,prefix):
    delivery.install(app)
    app.get("/policy-auth/inbox")(inbox)
    app.post("/policy-auth/seen")(seen)
    app.post(prefix+"/docs/{did}/submit")(submit)
    app.post(prefix+"/docs/{did}/reject")(reject)

