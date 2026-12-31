"""Per-clause, append-only dictionary revisions shared by the project call engines."""
import json
import hashlib
import re
from fastapi import HTTPException

SCHEMA="""
CREATE TABLE IF NOT EXISTS dictionary_changes(
 id INTEGER PRIMARY KEY, project INTEGER NOT NULL, document INTEGER NOT NULL, line INTEGER NOT NULL,
 mode INTEGER NOT NULL, entry TEXT NOT NULL, prior TEXT, proposed TEXT,
 requester INTEGER NOT NULL, requested TEXT DEFAULT(datetime('now','+9 hours')),
 reviewer INTEGER, reviewed TEXT, state TEXT DEFAULT '승인 대기', reason TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS dict_project ON dictionary_changes(project,state,id);
CREATE UNIQUE INDEX IF NOT EXISTS dict_wait ON dictionary_changes(project,document,line,entry)
 WHERE state='승인 대기';
"""
LABELS=("개념","관계","동의어")

def pack(x):
    return json.dumps(x,ensure_ascii=False,separators=(",",":"))

def key(mode,value):
    return hashlib.sha256(pack([mode,value]).encode()).hexdigest()

def original(r):
    groups=[[[t] for t in r["words"]],r["relations"],[[t,a] for t,words in r["words"].items() for a in words]]
    return {key(m,v):dict(mode=m,value=v,custom=False) for m,items in enumerate(groups) for v in items}

def changes(db,pid):
    return db.execute("""SELECT * FROM dictionary_changes WHERE project=? AND state IN ('승인 완료','즉시 적용')
                         ORDER BY id""",(pid,))

def inventory(db,pid):
    from admin.policies import policy_terms
    rows=policy_terms.describe(db,pid)
    sources={(r["document"],r["line"]):r for r in rows}
    for r in rows:
        r["items"]=original(r)
    for item in changes(db,pid):
        r=sources.get((item["document"],item["line"]))
        if not r:
            continue
        if item["prior"]:
            r["items"].pop(item["entry"],None)
        if item["proposed"]:
            r["items"]["v"+str(item["id"])]=dict(mode=item["mode"],value=json.loads(item["proposed"]),custom=True)
    return sources

def unpack(r):
    item=dict(r)
    for k in ("prior","proposed"):
        if item[k]:
            item[k]=json.loads(item[k])
    item["action"]=LABELS[item["mode"]]+(" 추가" if not item["prior"] else " 삭제" if not item["proposed"] else " 수정")
    return item

def listing(pid:int):
    from admin.policies import policy_center as c
    with c.connection() as db:
        sources=inventory(db,pid)
        uid=c.access.identity(db)["id"]
        requests=[]
        for r in db.execute("""SELECT x.*,a.name actor,b.name manager FROM dictionary_changes x
                  JOIN accounts a ON a.id=x.requester LEFT JOIN accounts b ON b.id=x.reviewer
                  WHERE project=? ORDER BY x.id DESC""",(pid,)):
            requests.append(dict(unpack(r),own=r["requester"]==uid))
        facts=[]
        if c.project(db,pid)["category"]=="여행사":
            active=[r for r in sources.values() if r["state"]=="적용 중"]
            positions={(r["document"],r["line"]):i for i,r in enumerate(active)}
            refs=[dict(document=r["document"],place=r["place"],kind=r["kind"],name=r["name"],
                       version=r["version"],text=r["quote"]) for r in active]
            facts=list(c.policy_travel.compile_terms(refs,positions).facts.values())
        project=c.project(db,pid)
        index=c.active_index(db,project) if project["active"] else None
        speech=index.speech if index else {}
        learning=index.learning if index else {}
        return dict(sources=list(sources.values()),changes=requests,facts=facts,speech=speech,learning=learning,threshold=c.speech_learning.THRESHOLD,
                    category=project["category"],revision=project["revision"])

def validate(sources,item):
    r=sources.get((item["document"],item["line"]))
    if not r:
        raise HTTPException(409,"근거가 변경되었습니다. 현재 정책에서 다시 요청하세요.")
    old=r["items"].get(item["entry"])
    if item["prior"] and (not old or old["mode"]!=item["mode"] or old["value"]!=item["prior"]):
        raise HTTPException(409,"원래 항목이 변경되었습니다. 사전을 다시 여세요.")
    val=item["proposed"]
    if val:
        for e in r["items"].values():
            if e["mode"]==item["mode"] and normalized(e["value"])==normalized(val):
                raise HTTPException(409,"이 근거에 동일한 항목이 있습니다.")
    return r

def normalized(values):
    return [re.sub(r"\s+","",s.lower()) for s in values]

def propose(pid:int,body:dict):
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        c.access.require(db,pid,"editor")
        uid=c.access.identity(db)["id"]
        did,line,mode=[body.get(k) for k in ("document","line","mode")]
        if any(type(n)!=int for n in (did,line,mode)) or mode not in range(3):
            raise HTTPException(422,"근거와 분류를 확인하세요.")
        sources=inventory(db,pid)
        r=sources.get((did,line))
        entry=body.get("entry","")
        if not r or not isinstance(entry,str):
            raise HTTPException(409,"프로젝트의 근거 문구를 확인하세요.")
        old=r["items"].get(entry)
        if entry and (not old or old["mode"]!=mode):
            raise HTTPException(409,"사전 항목이 변경되었습니다.")
        prior=old["value"] if old else None
        val=body.get("value")
        if val is None:
            if not prior or body.get("delete") is not True:
                raise HTTPException(422,"삭제할 항목을 확인하세요.")
        else:
            if not isinstance(val,list) or len(val)!=(1,3,2)[mode]:
                raise HTTPException(422,"사전 항목을 확인하세요.")
            val=[c.field(s,500 if mode==1 and i==2 else 80) for i,s in enumerate(val)]
            if any(not c.compact(s) for s in val) or (mode==2 and c.compact(val[0])==c.compact(val[1])):
                raise HTTPException(422,"용어와 동의어를 확인하세요.")
        entry=entry or "new"+key(mode,val)
        validate(sources,dict(document=did,line=line,mode=mode,entry=entry,prior=prior,proposed=val))
        if c.access.immediate():
            rid=db.execute("""INSERT INTO dictionary_changes(project,document,line,mode,entry,prior,proposed,requester,state)
                VALUES(?,?,?,?,?,?,?,?,'즉시 적용')""",(pid,did,line,mode,entry,pack(prior) if prior else None,
                pack(val) if val else None,uid)).lastrowid
            db.execute("UPDATE projects SET revision=revision+1 WHERE id=?",(pid,))
            action="추가" if not prior else "삭제" if not val else "수정"
            c.access.log(db,pid,"사전 "+action,request=rid,before=prior,after=val,category=LABELS[mode]+" · "+r["name"])
            return dict(id=rid,applied=True)
        if db.execute("""SELECT 1 FROM dictionary_changes WHERE project=? AND document=? AND line=?
                   AND state='승인 대기' AND (entry=? OR (mode=? AND proposed=?))""",
                   (pid,did,line,entry,mode,pack(val))).fetchone():
            raise HTTPException(409,"이미 승인 대기 중인 항목입니다.")
        if not db.execute("""SELECT 1 FROM accounts a LEFT JOIN memberships m ON m.user=a.id AND m.project=?
                 WHERE a.id!=? AND a.enabled AND (a.admin OR m.role='approver')""",(pid,uid)).fetchone():
            raise HTTPException(409,"다른 계정을 승인 관리자로 먼저 지정하세요.")
        rid=db.execute("""INSERT INTO dictionary_changes(project,document,line,mode,entry,prior,proposed,requester)
             VALUES(?,?,?,?,?,?,?,?)""",(pid,did,line,mode,entry,pack(prior) if prior else None,
                                          pack(val) if val else None,uid)).lastrowid
        c.access.log(db,pid,"사전 승인 요청",request=rid,before=prior,after=val,category=LABELS[mode]+" · "+r["name"])
    return dict(id=rid)

def decide(pid:int,rid:int,body:dict):
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        c.access.require(db,pid,"approver")
        c.project(db,pid)
        uid=c.access.identity(db)["id"]
        r=db.execute("SELECT * FROM dictionary_changes WHERE project=? AND id=? AND state='승인 대기'",(pid,rid)).fetchone()
        if not r:
            raise HTTPException(409,"승인 대기 중인 요청이 아닙니다.")
        if uid==r["requester"]:
            raise HTTPException(403,"본인이 요청한 변경은 승인하거나 반려할 수 없습니다.")
        if type(body.get("approve"))!=bool:
            raise HTTPException(422,"처리 방법을 선택하세요.")
        item=unpack(r)
        if body["approve"]:
            validate(inventory(db,pid),item)
            state,reason="승인 완료",""
            db.execute("UPDATE projects SET revision=revision+1 WHERE id=?",(pid,))
        else:
            state,reason="반려",c.field(body.get("reason"),500)
        db.execute("""UPDATE dictionary_changes SET state=?,reason=?,reviewer=?,reviewed=datetime('now','+9 hours')
                      WHERE id=?""",(state,reason,uid,rid))
        c.access.log(db,pid,"사전 "+state,request=rid,before=item["prior"],after=item["proposed"],
                     category=item["action"],reason=reason)
    return {"ok":True}

def install(app,prefix):
    app.get(prefix+"/dictionary")(listing)
    app.post(prefix+"/dictionary/propose")(propose)
    app.post(prefix+"/dictionary/{rid}/decision")(decide)

def triggers(mode,v):
    from admin.policies import policy_center as c
    if not v:
        return set()
    words=[v[0]] if mode==0 else [v[1]] if mode==2 else [v[0],v[0]+v[1],v[0]+v[2]]
    return {c.compact(t) for t in words if c.compact(t)}

def attach(db,pid,index,positions):
    """Compile only current changes whose source is actually in this call snapshot."""
    live={}
    removed={}
    for x in changes(db,pid):
        i=positions.get((x["document"],x["line"]))
        if i is None:
            continue
        item=unpack(x)
        if item["prior"]:
            live.pop(item["entry"],None)
            removed.setdefault(i,set()).update(triggers(x["mode"],item["prior"]))
        if item["proposed"]:
            live["v"+str(x["id"])]=(i,item)
    index.dictionary=[]
    index.removed=removed
    for i,item in live.values():
        value=item["proposed"]
        keys=triggers(item["mode"],value)
        removed.get(i,set()).difference_update(keys)
        for word in keys:
            index.dictionary.append((word,i,value))
    compile_terms(index)
    return index

def matches(index,raw):
    from admin.policies import policy_center as c
    from admin.policies import policy_terms
    excluded={i for i,words in getattr(index,"removed",{}).items()
              if any(w in raw and w not in c.compact(index[i]["text"]) for w in words)}
    hits={}
    longest=0
    for word,i,value in getattr(index,"dictionary",()):
        if word not in raw or len(word)<longest:
            continue
        # Retain constraints outside the matched expression, e.g. weekend or vehicle type.
        available=set(index.entries[i]["tags"])|c.concepts(policy_terms.normalize(c.compact(" ".join(value))))
        remaining=c.concepts(policy_terms.normalize(raw.replace(word,"")))
        if not remaining<=available:
            continue
        if len(word)>longest:
            hits.clear()
            longest=len(word)
        hits[i]=value
    blocked={id(index[i]) for i in excluded}
    direct=[dict(index[i],dictionaryMatch=value) for i,value in hits.items()]
    return direct or automatic(index,raw,blocked),blocked

def notifications(db,u):
    return [dict(r,dictionary=True,name=LABELS[r["mode"]]+" 변경 · "+r["name"]) for r in db.execute("""
        SELECT -x.id id,x.project,p.company,p.site,d.name,d.version,x.mode,x.state status,
        x.reason,coalesce(x.reviewed,x.requested) stamp,a.name actor,n.user IS NULL unread
        FROM dictionary_changes x JOIN projects p ON p.id=x.project JOIN documents d ON d.id=x.document
        JOIN accounts a ON a.id=coalesce(x.reviewer,x.requester)
        LEFT JOIN memberships m ON m.user=:id AND m.project=x.project
        LEFT JOIN notice_reads n ON n.user=:id AND n.document=-x.id AND n.status=x.state
        WHERE x.state!='즉시 적용' AND p.id NOT IN (SELECT project FROM trash)
        AND ((x.state='승인 대기' AND x.requester!=:id AND (:admin OR m.role='approver'))
          OR (x.state!='승인 대기' AND x.requester=:id AND (:admin OR m.role IS NOT NULL)))
        """,u)]


def compile_terms(index):
    """Index literal subjects and their aliases, never infer rules from co-occurrence."""
    from admin.policies import policy_center as c
    index.auto={}
    index.subjects={}
    for i,e in enumerate(index.entries):
        for term in e.get("words",()):
            index.subjects.setdefault(c.compact(term),set()).add(i)
    for i,e in enumerate(index.entries):
        removed=index.removed.get(i,set())
        for subject,relation,target in e.get("relations",()):
            if relation!="문서 기재 내용":
                continue
            canonical=c.compact(subject)
            if canonical in removed or len(canonical)<2:
                continue
            for name in (subject,*e["words"].get(subject,())):
                word=c.compact(name)
                if len(word)<2 or word in removed or word in {"얼마","가격","금액","비용","요금","몇시"}:
                    continue
                index.auto.setdefault(word,[]).append((i,[subject,relation,target] if name==subject else [subject,name]))


def automatic(index,raw,excluded):
    from admin.policies import policy_center as c
    # Exact subject plus a neutral question ending. Specific conditions,
    # competing evidence and manual exclusions must still be respected.
    pattern=getattr(index,"auto",None)
    if not pattern:
        return []
    for end in range(min(40,len(raw)),1,-1):
        found=pattern.get(raw[:end])
        if not found or not re.fullmatch(r"(?:은|는|이|가|을|를)?(?:얼마|언제|어떻게|알려|궁금|안내|뭐|몇시)?(?:인가요|예요|에요|죠|나요|까지|해요|주세요|해주세요|되나요|입니다|요)?",raw[end:]):
            continue
        matched={i:v for i,v in found if id(index[i]) not in excluded}
        # A structured entry cannot hide a competing unstructured clause.
        for v in list(matched.values()):
            for i in index.subjects.get(c.compact(v[0]),()):
                if id(index[i]) not in excluded:
                    matched.setdefault(i,[v[0]])
        return [dict(index[i],dictionaryMatch=v) for i,v in matched.items()]
    return []
