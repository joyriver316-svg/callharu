"""Incremental automatic review of active clauses, once per unordered pair."""
import hashlib
import json
import logging
import threading

from fastapi import HTTPException
from admin.policies import policy_center as c
from admin.policies import policy_review as review
from core.policies import policy_resolution as resolution

_locks=[threading.Lock() for _ in range(16)]


def sources(db,pid):
    # Document content is immutable. Replacing an earlier version or changing
    # selected lines invalidates only it and the later comparisons against it.
    digest=hashlib.sha256(b"selected-v1")
    for r in db.execute("""SELECT d.id,d.selected,a.signature,a.summary
            FROM documents d LEFT JOIN policy_scans a ON d.id=a.document
            WHERE d.project=? AND d.state='적용 중' ORDER BY d.id""",(pid,)):
        digest.update(json.dumps([r["id"],r["selected"]]).encode())
        sig=digest.hexdigest()
        yield r["id"],sig,json.loads(r["summary"]) if sig==r["signature"] else None


def status(pid):
    with c.connection() as db:
        c.access.require(db,pid,"approver")
        c.project(db,pid)
        return {did:summary or {"pending":True} for did,_,summary in sources(db,pid)}


def report(pid,did):
    with c.connection() as db:
        c.access.require(db,pid,"approver")
        revision=resolution.stamp(db,pid)
        for key,sig,summary in sources(db,pid):
            if key==did and summary and summary.get("total"):
                raw=db.execute("SELECT report FROM policy_scans WHERE document=?",(did,)).fetchone()[0]
                break
        else:
            raise HTTPException(409,"현재 확인할 후보가 없습니다. 목록을 새로고침하세요.")
    return resolution.prepare(pid,did,json.loads(raw),revision)


def analyze(pid,model,retry=False):
    # Concurrent uploads can finish in any order. A waiting worker rechecks
    # signatures after the previous transaction; stale results never publish.
    with _locks[pid%len(_locks)]:
        with c.connection() as db:
            rows=list(sources(db,pid))
        if not retry and all(summary for _,_,summary in rows):
            return
        existing=[]
        for did,sig,summary in rows:
            with c.connection() as db:
                row=db.execute("""SELECT id,name,kind,version,state,clauses,selected FROM documents
                    WHERE project=? AND id=? AND state='적용 중'""",(pid,did)).fetchone()
                if not row:
                    return
                data=dict(row)
                clauses=json.loads(data.pop("clauses"))
                selected=json.loads(data.pop("selected"))
            lines=[dict(data,index=i,**clauses[i]) for i in selected]
            if not summary or retry and (summary.get("failed") or summary.get("unavailable")):
                try:
                    # Older imports carried only tags. Persist derived data once,
                    # without changing source documents, selections or edits.
                    with c.connection() as db:
                        saved=db.execute("SELECT entries FROM search_terms WHERE document=?",(did,)).fetchone()
                    if not saved or '"relations"' not in saved[0]:
                        with c.connection(True) as db:
                            c.policy_terms.build(db,did,clauses)
                    result=review.compare(model,lines,existing)
                    info={k:result[k] for k in ("total","limited","unavailable","checked")}
                except Exception:
                    logging.exception("Policy scan failed for document %d",did)
                    result={}
                    info={"failed":True}
                with c.connection(True) as db:
                    if not any(k==did and s==sig for k,s,_ in sources(db,pid)):
                        return
                    db.execute("INSERT OR REPLACE INTO policy_scans VALUES(?,?,?,?)",
                               (did,sig,json.dumps(info),json.dumps(result,ensure_ascii=False)))
            existing.extend(lines)
