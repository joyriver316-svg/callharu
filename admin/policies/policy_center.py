"""Project-scoped policy store and extractive Korean telephone responses."""
import asyncio
from shared.auth import policy_access as access
from admin.operations import comparison_history
from admin.policies import policy_workflow as flow
from core.policies import answer_design as design
from core.consultation.customer_memory import Memory
from admin.policies import policy_terms
from admin.policies import policy_designer
from admin.policies import policy_travel
from admin.policies import speech_learning
from admin.operations import supervisor
from admin.models import voice_trials
from voice.languages import voice_numbers
from admin.policies import policy_dictionary as dictionary
import io
import json
import re
from shared.db import sqlstore
import zipfile
from pathlib import Path
from contextlib import contextmanager
from urllib.request import Request as ModelRequest, urlopen

from fastapi import BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

ROOT=Path(__file__).resolve().parents[2]   # the repository: data/
DB=ROOT/"data"/"policy_center"
CATEGORIES=("주차장","미용실","병원","기타")
KINDS=("요금","할인","환불","민원 대응","예약","운영 안내")
MAX_SIZE=12*1024*1024

VOICES=("F1","F2","M1")
DEFAULT_PROFILE=dict(closing="",permissions=list(KINDS),warmth="보통",tone="격식체",strength="표준",voice="F1",speed=1.08)

def validate_profile(profile,choices_kinds=KINDS):
    if isinstance(profile,dict):
        profile=dict(profile)
        closing=profile.setdefault("closing","")
        if not isinstance(closing,str) or len(closing)>120:
            raise HTTPException(422,"종료 인사는 120자 이내로 입력하세요.")
        profile["closing"]=closing.strip()
    if not isinstance(profile,dict) or set(profile)!=set(DEFAULT_PROFILE):
        raise HTTPException(422,"상담 AI 설정 항목을 확인하세요.")
    for key,choices in (("warmth",("간결","보통","친절")),("tone",("격식체","해요체")),
                        ("strength",("유연","표준","단호")),("voice",VOICES)):
        if profile[key] not in choices:
            raise HTTPException(422,"상담 AI 설정값을 확인하세요.")
    speed=profile["speed"]
    if type(speed) not in (int,float) or not .8<=speed<=1.4:
        raise HTTPException(422,"발화 속도는 0.8~1.4배로 설정하세요.")
    allowed=profile["permissions"]
    if not isinstance(allowed,list) or any(k not in choices_kinds for k in allowed):
        raise HTTPException(422,"안내 권한을 확인하세요.")
    return dict(profile,permissions=[k for k in choices_kinds if k in allowed])

def unpack(row):
    p=dict(row)
    p["code"]="PRJ-%06d"%p["id"]
    p["profile"]=json.loads(p.pop("settings") or json.dumps(DEFAULT_PROFILE))
    p["profile"].setdefault("closing","")
    # Keep the legacy site's value as the optional project name.
    name=p.pop("site")
    p["projectName"]=name
    p["label"]=p["company"]+(" · "+name if name else "")
    return p

def categories(db):
    return [*CATEGORIES,*(r[0] for r in db.execute("SELECT name FROM industries ORDER BY name"))]

def add_category(body):
    name=" ".join(field(body.get("name"),30).split())
    with connection(True) as db:
        if name.casefold() in [v.casefold() for v in categories(db)]:
            raise HTTPException(409,"이미 등록된 업종입니다.")
        db.execute("INSERT INTO industries(name) VALUES(?)",(name,))
        return categories(db)

@contextmanager
def connection(write=False):
    from admin.monitoring import customer_calls; from admin.models import ai_gateway; from phone.inbound import service_codes
    DB.parent.mkdir(exist_ok=True)
    db=sqlstore.connect(DB, timeout=10)
    try:
        db.executescript(policy_designer.SCHEMA+ai_gateway.SCHEMA+comparison_history.SCHEMA+customer_calls.SCHEMA+voice_trials.SCHEMA+supervisor.SCHEMA+speech_learning.SCHEMA+access.SCHEMA+flow.SCHEMA+dictionary.SCHEMA+service_codes.SCHEMA+"""
        CREATE TABLE IF NOT EXISTS projects(
          id INTEGER PRIMARY KEY, company TEXT, site TEXT, category TEXT, greeting TEXT,
          active INTEGER DEFAULT 1, revision INTEGER DEFAULT 1, UNIQUE(company,site,category));
        CREATE TABLE IF NOT EXISTS industries(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS trash(project INTEGER PRIMARY KEY, was_active INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS policy_kinds(project INTEGER,name TEXT,PRIMARY KEY(project,name));
        CREATE TABLE IF NOT EXISTS answer_designs(project INTEGER PRIMARY KEY,settings TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS profiles(project INTEGER PRIMARY KEY, settings TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS policy_scans(
          document INTEGER PRIMARY KEY, signature TEXT NOT NULL, summary TEXT NOT NULL, report TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS policy_drafts(
          token TEXT PRIMARY KEY,project INTEGER,document INTEGER,stamp TEXT,pair TEXT,proposal TEXT);
        CREATE TABLE IF NOT EXISTS policy_approvals(
          document INTEGER PRIMARY KEY,project INTEGER,pair TEXT,proposal TEXT,decision TEXT,final TEXT,
          approved_at TEXT DEFAULT(datetime('now','localtime')));
        CREATE TABLE IF NOT EXISTS revisions(document INTEGER PRIMARY KEY,source INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS documents(
          id INTEGER PRIMARY KEY, project INTEGER, name TEXT, kind TEXT, version INTEGER,
          state TEXT DEFAULT '검토 중', created TEXT DEFAULT(datetime('now','localtime')),
          original BLOB, clauses TEXT, selected TEXT);
        CREATE INDEX IF NOT EXISTS doc_owner ON documents(project,state);
        """)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()

def field(value,limit):
    if not isinstance(value,str) or not 1<=len(value.strip())<=limit:
        raise HTTPException(422,f"필수 항목을 1~{limit}자로 입력하세요.")
    return value.strip()

def project(db,pid):
    access.require(db,pid,*access.ROLES)
    row=db.execute("SELECT p.*,a.settings FROM projects p LEFT JOIN profiles a ON p.id=a.project WHERE p.id=? AND p.id NOT IN (SELECT project FROM trash)",(pid,)).fetchone()
    if not row:
        raise HTTPException(404,"프로젝트를 찾을 수 없습니다.")
    return unpack(row)

def projects():
    with connection() as db:
        permitted=access.visible(db)
        return [unpack(x) for x in db.execute("""SELECT p.*,a.settings,
            (SELECT count(*) FROM documents WHERE project=p.id AND state='적용 중') AS published
            FROM projects p LEFT JOIN profiles a ON p.id=a.project WHERE p.id NOT IN (SELECT project FROM trash) ORDER BY active DESC,id DESC""") if permitted is None or x["id"] in permitted]

def save_project(body):
    cat=body.get("category")
    if type(body.get("active")) is not bool:
        raise HTTPException(422,"업종과 사용 상태를 확인하세요.")
    args=(field(body.get("company"),60),field(body.get("projectName",body.get("site")),60) if body.get("projectName",body.get("site")) else "",cat,
          field(body.get("greeting"),120),body["active"])
    pid=body.get("id")
    try:
        with connection(True) as db:
            access.require(db,0)
            if cat not in categories(db):
                raise HTTPException(422,"등록된 업종을 선택하세요.")
            if pid is None:
                pid=db.execute("INSERT INTO projects(company,site,category,greeting,active) VALUES(?,?,?,?,?)",args).lastrowid
            else:
                prev=project(db,pid)
                if design.blocked(design.read(db,pid),args[3]):
                    raise HTTPException(422,"첫 안내 발화에 답변 설계의 금지 표현이 포함되어 있습니다.")
                if prev["revision"]!=body.get("revision"):
                    raise HTTPException(409,"다른 화면에서 수정했습니다. 새로고침 후 확인하세요.")
                db.execute("UPDATE projects SET company=?,site=?,category=?,greeting=?,active=?,revision=revision+1 WHERE id=?",(*args,pid))
            profile=validate_profile(body.get("profile",project(db,pid)["profile"]),kinds(db,pid))
            if profile["closing"] and design.blocked(design.read(db,pid),profile["closing"]):
                raise HTTPException(422,"종료 인사에 금지 표현이 포함되어 있습니다.")
            removed=body.get("removeKinds",[])
            if not isinstance(removed,list):
                raise HTTPException(422,"삭제할 분류를 확인하세요.")
            for name in removed:
                if not isinstance(name,str) or name in KINDS or name in profile["permissions"]:
                    raise HTTPException(422,"사용자 추가 분류의 권한을 해제한 후 삭제하세요.")
                if db.execute("SELECT 1 FROM documents WHERE project=? AND kind=?",(pid,name)).fetchone():
                    raise HTTPException(409,"휴지통을 포함해 정책 문서에서 사용 중인 분류입니다. "+name)
                if not db.execute("DELETE FROM policy_kinds WHERE project=? AND name=?",(pid,name)).rowcount:
                    raise HTTPException(409,"등록된 사용자 분류를 확인하세요.")
                access.log(db,pid,"분류 삭제",category=name)
            db.execute("INSERT OR REPLACE INTO profiles VALUES(?,?)",(pid,json.dumps(profile,ensure_ascii=False)))
            access.log(db,pid,"프로젝트 수정" if body.get("id") else "프로젝트 등록",company=args[0],
                       category=cat,previousCategory=prev["category"] if body.get("id") else None)
            return project(db,pid)
    except sqlstore.IntegrityError:
        raise HTTPException(409,"같은 프로젝트가 있습니다. 목록과 휴지통을 확인하세요.")

def extract(name,data):
    ext=Path(name).suffix.lower()
    if ext not in (".pdf",".docx",".xlsx") or not data or len(data)>MAX_SIZE:
        raise ValueError("텍스트 PDF, XLSX, DOCX 파일만 등록할 수 있습니다. 최대 12MB입니다.")
    chunks=[]
    def add(place,text):
        text=" ".join(text.split())
        if not text:
            return
        if len(text)>500:
            raise ValueError(place+"에 500자가 넘는 항목이 있습니다. 문단 또는 행을 나눠 주세요.")
        chunks.append({"place":place,"text":text})
        if len(chunks)>2000:
            raise ValueError("한 파일에 최대 2,000개 항목까지 등록됩니다. 파일을 나눠 주세요.")
    def table(prefix,rows):
        heads=None
        for n,values in enumerate(rows,1):
            if n>5000 or len(values)>80:
                raise ValueError("표는 최대 5,000행, 80열까지 지원합니다.")
            vals=[str(x).strip() if x is not None else "" for x in values]
            if not any(vals):
                continue
            if heads is None:
                heads=vals if sum(bool(x) for x in vals)>1 and all(len(x)<32 and not re.search(r"\d",x) for x in vals) and any(re.fullmatch("구분|내용|대상|항목|분류|서비스|질문|답변|요금|금액|가격|정책|유형|조건|시간",x) for x in vals) else []
                if heads:
                    continue
            parts=[(heads[i]+" " if i<len(heads) and heads[i] else "")+x for i,x in enumerate(vals) if x]
            add(f"{prefix} · {n}행"," / ".join(parts))
    stream=io.BytesIO(data)
    if ext==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(stream)
        if reader.is_encrypted or len(reader.pages)>150:
            raise ValueError("암호 없는 PDF를 150쪽 이내로 등록하세요.")
        for n,page in enumerate(reader.pages,1):
            text=page.extract_text() or ""
            for line,part in enumerate(text.splitlines(),1):
                add(f"{n}쪽 · {line}줄",part)
    else:
        with zipfile.ZipFile(stream) as z:
            if len(z.infolist())>3000 or sum(i.file_size for i in z.infolist())>50*1024**2:
                raise ValueError("압축 해제 용량이 너무 큽니다.")
        stream.seek(0)
        if ext==".docx":
            from docx import Document
            from docx.text.paragraph import Paragraph
            doc=Document(stream)
            tab=0
            for n,block in enumerate(doc.iter_inner_content(),1):
                if isinstance(block,Paragraph):
                    add(f"본문 {n}번째 블록",block.text)
                else:
                    tab+=1
                    table(f"표 {tab}",([cell.text for cell in r.cells] for r in block.rows))
        else:
            from openpyxl import load_workbook
            book=load_workbook(stream,read_only=True,data_only=True,keep_links=False)
            try:
                for sheet in book.worksheets:
                    if sheet.sheet_state=="visible":
                        table(sheet.title,sheet.iter_rows(values_only=True))
            finally:
                book.close()
    if not chunks:
        raise ValueError("텍스트가 없습니다. 스캔 PDF는 문자 인식 후 다시 등록하세요.")
    return chunks

def register(pid,name,kind,data):
    name=field(name,180).replace("\\","/").split("/")[-1]
    with connection() as db:
        project(db,pid)
    try:
        clauses=extract(name,data)
    except ValueError as exc:
        raise HTTPException(422,str(exc))
    except Exception:
        raise HTTPException(422,"문서를 읽지 못했습니다. 파일 형식·암호·손상 여부를 확인하세요.")
    return store_doc(pid,name,kind,data,clauses)

def store_doc(pid,name,kind,data,clauses):
    with connection(True) as db:
        return store_in(db,pid,name,kind,data,clauses)

def store_in(db,pid,name,kind,data,clauses):
    project(db,pid)
    access.require(db,pid,"editor")
    if kind not in kinds(db,pid):
        raise HTTPException(422,"등록된 분류를 선택하세요.")
    version=db.execute("SELECT coalesce(max(version),0)+1 FROM documents WHERE project=? AND name=? AND kind=?",(pid,name,kind)).fetchone()[0]
    key=db.execute("INSERT INTO documents(project,name,kind,version,original,clauses) VALUES(?,?,?,?,?,?)",
              (pid,name,kind,version,data,json.dumps(clauses,ensure_ascii=False))).lastrowid
    policy_terms.build(db,key,clauses)
    access.authored(db,pid,key,"정책 등록",count=len(clauses))
    activate_new(db,pid,key,len(clauses))
    return {"id":key,"count":len(clauses)}

def docrow(db,pid,did):
    project(db,pid)
    row=db.execute("SELECT id,name,version,kind,clauses,state,selected FROM documents WHERE project=? AND id=? AND state!='삭제됨'",(pid,did)).fetchone()
    if not row:
        raise HTTPException(404,"이 프로젝트의 문서가 아닙니다.")
    return dict(row)

def publish(pid,did,body):
    with connection(True) as db:
        if access.immediate():
            access.require(db,pid,"editor","approver")
        else:
            access.distinct(db,pid,did)
        return apply_document(db,pid,did,body)

def activate_new(db,pid,did,count):
    if access.immediate():
        apply_document(db,pid,did,dict(active=True,selected=list(range(count))))

def apply_document(db,pid,did,body):
    d=docrow(db,pid,did)
    if body.get("active") is True:
        if not access.immediate():
            flow.decide(db,pid,did)
        selected=body.get("selected")
        total=len(json.loads(d["clauses"]))
        if not isinstance(selected,list) or not selected or len(selected)>total or any(type(i)!=int or not 0<=i<total for i in selected):
            raise HTTPException(422,"상담에 사용할 항목을 선택하세요.")
        # Retire the source and any previously published edit, even after a rename.
        root=db.execute("SELECT source FROM revisions WHERE document=?",(did,)).fetchone()
        source=root[0] if root else did
        db.execute("""UPDATE documents SET state='보관' WHERE project=? AND state='적용 중'
                      AND (id=? OR id IN (SELECT document FROM revisions WHERE source=?))""",
                   (pid,source,source))
        db.execute("""UPDATE documents SET state='보관' WHERE project=? AND name=? AND kind=? AND state='적용 중'""",
                   (pid,d["name"],d["kind"]))
        db.execute("UPDATE documents SET selected=?,state='적용 중' WHERE id=?",(json.dumps(sorted(set(selected))),did))
    elif body.get("active") is False:
        if access.session.get() is not None and d["state"]!="적용 중":
            raise HTTPException(409,"적용 중인 정책만 보관할 수 있습니다.")
        db.execute("UPDATE documents SET state='보관' WHERE id=?",(did,))
    else:
        raise HTTPException(422,"적용 여부를 확인하세요.")
    db.execute("UPDATE projects SET revision=revision+1 WHERE id=?",(pid,))
    access.log(db,pid,("정책 적용" if access.immediate() else "정책 승인") if body["active"] else "정책 보관",did,selected=body.get("selected",[]))
    return {"ok":True}

def snapshot(pid):
    with connection() as db:
        p=project(db,pid)
        if not p["active"]:
            raise HTTPException(409,"사용 중지된 프로젝트입니다.")
        p["design"]=design.read(db,pid)
        return p,active_index(db,p)


def active_index(db,p):
    from admin.policies.policy_speech import build
    pid=p["id"]
    refs=[]
    entries=[]
    positions={}
    for row in db.execute("SELECT id,name,version,kind,clauses,selected,(SELECT entries FROM search_terms WHERE document=documents.id) AS entries FROM documents WHERE project=? AND state='적용 중' ORDER BY id DESC",(pid,)):
        clauses=json.loads(row["clauses"])
        data=json.loads(row["entries"]) if row["entries"] else [policy_terms.features(line["text"]) for line in clauses]
        for i in json.loads(row["selected"]):
            positions[row['id'],i]=len(refs)
            entry=data[i]
            if re.search(r"\d[천만억]원",entry["text"]):
                entry["tags"]=sorted(set(entry["tags"])|concepts("요금"))
            if "words" not in entry:
                policy_terms.enrich(entry,clauses[i]["text"],row["kind"])
            entries.append(entry)
            refs.append(dict(document=row["id"],name=row["name"],version=row["version"],kind=row["kind"],**clauses[i]))
    index=dictionary.attach(db,pid,policy_terms.index(p,refs,entries),positions)
    if p["category"]=="여행사":
        index.travel=policy_travel.compile_terms(refs,positions)
    topics=dict(db.execute("""SELECT d.id,t.topic FROM documents d
        LEFT JOIN revisions r ON r.document=d.id JOIN designed_clauses t ON t.document=coalesce(r.source,d.id)
        WHERE d.project=? AND d.state='적용 중'""",(pid,)))
    index.designed=[(topics[r["document"]],r) for r in refs if r["document"] in topics]
    index.speech=build(p["category"],index)
    from admin.operations import coach_learning
    index.patterns=coach_learning.load(db,p)
    index.guides=supervisor.load(db,p)
    index.learning=speech_learning.counts(db,p,index.speech)
    return index

TERMS=("요금|[0-9]원|비용|얼마|가격|금액|이용료|주차비","할인|감면","환불|반환|결제취소",
       "예약","취소","변경","영업시간|운영시간|몇시|진료시간|문열|문닫",
       "민원|불만","차단기|출차불가","영수증","중복|이중|두번","커트|컷트|컷","염색","펌|파마",
       "주말","평일","공휴일","기본|최초","추가|초과","정기권|월주차","경차","장애인","무료",
       "접수","서류","토요일","일요일","야간","전기차","분실","주차권","노쇼","당일","어린이|소아","세차","발레|발렛","충전","성인","청소년","학생","남성|남자","여성|여자","회원","직원할인","쿠폰","카드","현금","시간당","일일|하루","무료회차|회차")
def compact(s):
    return re.sub(r"\W","",s.lower())

_concept_patterns=tuple((t,re.compile(t)) for t in TERMS)

def concepts(s):
    return {t for t,pattern in _concept_patterns if pattern.search(s)}

def pairs(s):
    return set(zip(s,s[1:]))

INTENTS={"요금":"요금|가격|얼마|비용|주차비","할인":"할인|감면|쿠폰","환불":"환불|반환|결제취소|돈돌려",
         "민원 대응":"민원|불만|항의|보상","예약":"예약|노쇼","운영 안내":"영업시간|운영시간|진료시간|몇시"}

def answer(p,refs,question,previous="",attempts=0,context=None):
    return design.design_answer(_answer,p,refs,question,previous,attempts,context)

def outside_admin_scope(p,q):
    return re.search("병원|의원|의료|치과|한의원",p["category"]) and (
        not re.search("예약|접수|서류|주차|진료시간|운영시간|몇시|영업시간|환불",q)
        or re.search("처방|복용|증상|진단|통증|치료|약물|아파|응급|수술|투약",q))


def _answer(p,refs,question,previous,attempts,context):
    profile=p.get("profile",DEFAULT_PROFILE)
    allowed=profile["permissions"]
    formal=profile["tone"]=="격식체"
    q=policy_terms.normalize(compact(question))
    pressure=bool(re.search("예외|무조건|무상으로|이번만|한번만|깎아|특별히|관리자|책임자|(처리|할인|환불|취소|변경|면제|예약)해(달라|줘|주세|줄)|다시요청",q))
    restricted=not allowed or any(k not in allowed and re.search(pattern,q) for k,pattern in INTENTS.items())
    if restricted:
        result=dict(reason="안내 권한 외",evidence=[])
    else:
        result=None if outside_admin_scope(p,q) else policy_designer.lookup(p,refs,question)
        if result is None:
            result=policy_travel.respond(getattr(refs,"travel",None),question,context)
        if result is None:
            result=lookup(p,refs,question,previous,q)
        if "permission" in result and result["permission"] not in allowed:
            result=dict(reason="안내 권한 외",evidence=[])
        if any(ref.get("kind") not in allowed or any(k not in allowed and re.search(pattern,compact(ref["text"]))
                for k,pattern in INTENTS.items()) for ref in result["evidence"]):
            result=dict(reason="안내 권한 외",evidence=[])
    cited=result["reason"]=="적용 정책 인용"
    result["policyText"]=result.get("text","") if cited else ""
    intro={"간결":"","보통":"네. ","친절":"말씀해 주셔서 감사합니다. " if formal else "말씀해 주셔서 감사해요. "}[profile["warmth"]]
    strength=profile["strength"]
    limit={"단호":1,"표준":2,"유연":3}[strength]
    stop=pressure and attempts+1>=limit
    if result["reason"]=="안내 권한 외":
        line="이 문의는 담당 직원만 안내할 수 있습니다." if formal else "이 문의는 담당 직원만 안내할 수 있어요."
    elif stop:
        line="예외 처리는 담당 직원의 확인이 필요합니다." if formal else "예외 처리는 담당 직원이 확인해야 해요."
        result.update(reason="협상 한도 · 직원 확인",evidence=[],policyText="")
    elif result["reason"]=="여행 조건 확인":
        line=result["text"]
    elif cited:
        line=("적용 기준을 안내드립니다. " if formal else "적용 기준을 알려 드릴게요. ")+result["policyText"]
        if result.get("designed"):
            line=result["policyText"]
        if pressure:
            line+=(" 예외 승인에는 직원 확인이 필요합니다." if formal else " 예외 승인은 직원 확인이 필요해요.")
    else:
        line="정확한 안내를 위해 담당 직원의 확인이 필요합니다." if formal else "정확한 안내를 위해 담당 직원의 확인이 필요해요."
    if pressure and not stop and strength=="유연" and result["reason"] not in ("안내 권한 외","행정 안내 범위 외"):
        line+=(" 다른 조건도 확인해 드릴까요?" if formal else " 다른 조건도 알아볼까요?")
    result.update(text=intro+line,pressure=pressure,stop=stop)
    return result

def lookup(p,refs,question,previous='',q=None):
    if q is None:
        q=policy_terms.normalize(compact(question))
    # Only carry forward a tariff topic from a previously cited policy.
    if (p["category"]=="주차장" and re.search("이후|그다음|지나면|지나서|넘으면|초과|지났을|추가요금",q)
            and (re.search("요금|금액|얼마|비용",q) or re.search("기본요금|최초",compact(previous)))
            and not re.search("환불|할인|예약|취소",q)):
        q="추가요금"+re.sub("기본|최초","",q)
    default=dict(text="정확한 안내를 위해 담당 직원의 확인이 필요합니다.",evidence=[],reason="근거 부족")
    if outside_admin_scope(p,q):
        return dict(default,reason="행정 안내 범위 외")
    if not q:
        return default
    direct,excluded=dictionary.matches(refs,compact(question))
    want=set() if direct else concepts(q)
    ranked=[(1,r) for r in direct]
    for ref,matched,overlap in (() if direct else policy_terms.candidates(refs,q,want)):
        if id(ref) in excluded:
            continue
        if want:
            if not want<=matched:
                continue
        elif overlap<3:
            continue
        ranked.append((overlap,ref))
    if not ranked:
        return default
    ranked.sort(key=lambda x:-x[0])
    refs=[r for _,r in ranked]
    if len({r["text"] for r in refs})>1:
        return dict(default,evidence=refs[:3],reason="복수 근거 · 조건 확인 필요",
                    text="적용 조건에 따라 안내가 달라질 수 있어요. 담당 직원의 확인이 필요합니다.")
    if len(refs[0]["text"])>180:
        return dict(default,evidence=refs[:1],reason="긴 조항 · 직원 검토 필요")
    spoken=refs[0]["text"]
    if refs[0].get("name","").lower().endswith(".pdf"):
        # A PDF line is not necessarily a complete sentence. Never speak a
        # list number, truncated clause or isolated table cell as an answer.
        spoken=re.sub(r"^\s*(?:\d{1,3}[.)](?=\s|[가-힣])|\(\d{1,3}\)|[①-⑳])\s*","",spoken)
        if not re.search(r"(?:습니다|입니다|합니다|됩니다|세요|해요|워요|예요|이에요|한다|된다|있다|없다)[.!?。]?$",spoken) or re.match(r"^(?:다[.]|니다|습니다|으로|정되는|하여야|제\d+조)",spoken):
            return dict(default,reason="PDF 문장 근거 확인 필요")
    if refs[0]["place"].endswith("행"):
        spoken=", ".join(re.sub(r"^(구분|내용|항목|답변|유형|분류) +","",x) for x in spoken.split(" / "))
    return dict(text=spoken,evidence=refs[:1],reason="적용 정책 인용")

class ProjectCall:
    def __init__(self,config):
        self.direct=config.get("mode")=="direct"
        self.p,self.refs=snapshot(config["projectId"])
        self.speech=getattr(self.refs,"speech",{})
        self.observer=speech_learning.Session()
        self.boosted=tuple(sorted(w for w,n in getattr(self.refs,"learning",{}).items() if n>=speech_learning.THRESHOLD))
        from core.consultation import quality_release
        quality_release.attach(self,quality_release.selected(self.p))
        self.limit=config.get("limit")
        if not self.refs or self.p["revision"]!=config.get("revision") or self.limit not in (0,1,2,3,4,5):
            raise HTTPException(409,"적용 문서와 통화 설정을 새로고침 후 확인하세요.")
        self.attempts=0
        self.asked=[]
        self.autonomous=config.get("autonomous") is True
        from admin.operations.advisor import Advisor
        self.advisor=Advisor()
        self.advisor.guides=getattr(self.refs,"guides",set())
        self.audit_id=supervisor.uuid.uuid4().hex
        self.audit=[]
        self.audit_turn=0
        self.submitted=False
        self.customer_line=""
        self.opening_goal=field(config["goal"],100) if config.get("goal") else ""
        self.memory=Memory(self.opening_goal)
        self.previous=""
        self.travel_context=None
        self.confirming=False
        self.numbers=voice_numbers.Guard()
        self.question=field(config.get("question"),120)
        self.count=self.index=0
        self.heard=self.result=self.plan=""
        self.evidence=[]
        self.judge=config.get("judgeOutcome") is True and not self.direct
        from core.consultation.customer_personas import LABELS
        self.persona=config.get("persona","rational")
        if not isinstance(self.persona,str) or self.persona not in LABELS:
            raise HTTPException(422,"고객 유형을 확인하세요.")
        self.persona_replies=[]
        self.practice=config.get("selection")=="practice" and not self.direct
        self.phase=config.get("phase","after") if self.practice else "after"
        if self.phase not in ("before","after"):raise HTTPException(422,"비교 단계를 확인하세요.")
        from admin.operations.practice_train import select
        self.drills=select(self.persona,config.get("drills")) if self.practice and self.phase=="after" else set()
        self.tried=set()
        self.applied=[]
        if self.phase=="before" or (self.practice and config.get("targeted") is True):self.refs.patterns=set()
        self.verdict=None
        self.ending=False
        self.resume=config.get("resume")
        if self.resume:
            comparison_history.restore(self,self.resume)

    def recognize(self,raw,pcm,rate):
        from admin.policies.policy_speech import refine
        return refine(self.p["category"],self.speech,raw,pcm,rate,self.boosted)

    def plan_opening(self,llm):
        # Only read the customer state. Greeting generation can run concurrently.
        import copy
        view=copy.copy(self)
        view.count=1
        from core.consultation.project_calls import opening_question
        topic=self.opening_goal
        if self.resume:
            topic=topic or "이전 답변에서 해결되지 않은 부분을 추가 문의"
            if "잔금" in self.memory.goal and not self.opening_goal and not any("연장" in q for q in self.asked):
                topic="잔금 납부 기한 연장 가능 여부"
            topic+=". 이전 고객 문의 "+self.memory.goal[:80]+" / 직전 안내 "+(self.memory.replies[-1][:120] if self.memory.replies else "")
        return opening_question(llm,view,topic or None)

    def accept_opening(self,text):
        from core.consultation.customer_personas import opening
        self.question=field(opening(self.persona,text),120)
        if not self.resume:
            self.memory.goal=self.question

    def generate(self,llm):
        self.evidence=[]
        if self.index==0:
            self.plan="프로젝트 첫 안내"
            return self.p["greeting"]
        if self.ending:
            from core.consultation.customer_outcome import finish
            return finish(self)
        if self.index%2:
            if self.judge and self.count and not self.confirming and not self.numbers.pending:
                from core.consultation.customer_outcome import evaluate
                decision=evaluate(self)
                if decision:return decision
            if self.count:
                self.memory.receive(self)
            if self.numbers.pending:
                self.plan="고객 숫자 재확인"
                return voice_numbers.repeat_question(self.asked[-1] if self.asked and self.count>1 else self.question,self.numbers.pending,self.heard)
            if not self.confirming:
                self.count+=1
            self.plan="고객 확인 답변" if self.confirming else "고객 문의"
            if self.count==1 and not self.confirming:
                if self.autonomous and self.question=="고객 AI 자동 질문":
                    self.accept_opening(self.plan_opening(llm))
                self.memory.goal=self.memory.goal or self.question
                if self.resume:
                    self.plan="이전 상담 재문의"
                    self.memory.current="재문의"
                else:self.memory.current="첫 요청"
                return self.question
            if not self.confirming:
                self.plan="고객 협상 · "+self.memory.current
                line=self.memory.negotiate(self)
                if line:
                    self.asked.append(line)
                    return line
            history=" ".join([self.question,*self.asked])[-240:]
            messages=[
                dict(role="system",content="당신은 "+self.p["category"]+"에 전화를 건 손님입니다. 한국어 존댓말로 궁금한 점 하나를 30자 이내로 물으세요. 정책 설명, 숫자 추정, 답변, 상대방 말 반복은 금지합니다."),
                dict(role="user",content="내가 이미 한 질문: "+history+"\n상담원이 한 말: "+self.heard[-160:]+"\n다른 조건이나 절차에 대해 내가 물어볼 새로운 질문 한 문장만 쓰세요.")]
            messages[1]["content"]=self.memory.prompt(self)
            grammar='root ::= [가-힣] [가-힣 ,]{4,46} ("요?" | "까?")' 
            if self.confirming:
                missing=(self.travel_context or {}).get("_collect",{}).get("missing",[])
                if self.p.get("design",{}).get("follow")=="한 번에 하나씩":
                    missing=missing[:1]
                messages[0]["content"]="당신은 예약한 일반 손님입니다. 상담원 질문에 내 상황을 정해 1인칭으로 한 문장만 대답하세요. 상담이나 정책 설명을 하지 마세요."
                messages[1]["content"]="내 목표: "+self.memory.goal+"\n내 상황: "+history+"\n상담원 질문: "+self.heard[-160:]+"\n답할 항목: "+", ".join(missing)
                grammar='root ::= [가-힣0-9] [가-힣0-9 ,%]{1,48} "."'
                if missing==["취소 사유"]:
                    messages[1]["content"]+=" 내가 취소하는 개인적인 이유를 대답하세요."
                    grammar='root ::= [가-힣 ]{0,10} ("개인 사정" | "여행사 사정") [가-힣 ]{1,12} "."'
                if missing==["여행 유형"]:
                    grammar='root ::= [가-힣 ]{0,6} ("숙박 여행" | "당일 여행") [가-힣 ]{1,10} "."'
                if missing==["취소 시점"]:
                    messages[1]["content"]+=" 출발까지 며칠 남았는지 숫자를 스스로 정해 일 단위로 간단히 답하세요."
                    grammar='root ::= [가-힣 ]{0,8} [1-9] "일" [가-힣 ]{2,18} "."'
                from core.consultation.customer_memory import detail
                known=detail(self.memory.goal+" "+history,missing)
                if known:
                    endings='("입니다." | "이에요.")'
                    if known.endswith("전") or known in ("전날","출발 당일"):
                        endings='("입니다." | "에 취소했어요.")'
                    elif known in ("폭설","태풍","개인 사정","여행사 사정"):
                        endings='(" 때문이에요." | " 때문입니다.")'
                    grammar='root ::= "'+known+'" '+endings
                    messages[1]["content"]+=" 반드시 "+known+" 조건을 유지하세요."
            for attempt in range(3):
                if not self.confirming and attempt:
                    anchor={"근거 요청":"약관","대안 협상":"다른 방법","예외 검토":"예외","절차 확인":"신청","증빙 확인":"증빙","담당자 연결":"담당자"}.get(self.memory.current,"마지막으로")
                    grammar='root ::= "'+anchor+'" [가-힣 ,]{4,40} ("요?" | "까?")'
                payload=dict(messages=messages,max_tokens=100,grammar=grammar,temperature=.48+attempt*.04,
                             repeat_penalty=1.12,chat_template_kwargs={"enable_thinking":False})
                req=ModelRequest(llm.url+"/v1/chat/completions",json.dumps(payload).encode(),
                         {"Authorization":"Bearer "+llm.token,"Content-Type":"application/json"})
                with urlopen(req,timeout=30) as resp:
                    line=json.load(resp)["choices"][0]["message"]["content"].strip()
                from core.consultation.customer_memory import polish
                line=polish(line)
                if not self.confirming and (not self.memory.aligned(line) or len(line)>42 or not line.endswith(("나요?","까요?","어요?","아요?","가요?","죠?","니까?","돼요?"))):
                    continue
                if self.confirming and not line.endswith(("요.","다.")):
                    continue
                if not self.confirming and (self.memory.duplicate(self,line) or re.search(r"습니다|됩니다|일반적으로|하시면|안내드|정해집|정책에따라|요청하신|하시겠|하시나요|합니다요|귀하",compact(line))):
                    continue
                if (1<len(line)<=120 and (self.confirming or line.endswith("?")) and not re.search(r"[.:：]|\n|안내드|도와드|고객님|원하시|필요하신|해드릴",line.rstrip("."))
                        and (self.confirming or line not in [self.question,*self.asked])):
                    self.asked.append(line)
                    return line
                messages[-1]["content"]+=" 상담원이 아닌 손님의 입장에서 다시 쓰세요."
            if not self.confirming:
                from core.consultation.project_calls import opening_question
                line=opening_question(llm,self,self.memory.goal+" · "+self.memory.current)
                self.asked.append(line)
                self.plan="고객 새 문의"
                return line
            self.plan="추가 질문 생성 실패"
            self.result="고객 추가 질문을 생성하지 못해 종료했습니다."
            return "감사합니다."
        used,prompt=self.numbers.resolve(self.heard)
        if prompt:
            if design.blocked(self.p.get("design"),prompt):
                self.numbers.pending=None
                prompt=design.fallback(self.p["design"])
            self.plan="숫자 재확인" if self.numbers.pending else "숫자 확인 불가"
            if not self.numbers.pending:
                self.result="직원 확인 필요"
            return prompt
        from core.consultation.floor_intent import corrected_request
        used=corrected_request(used)
        if not self.confirming and re.fullmatch(r"(?:아니요?|아뇨|잠깐만요?|잠시만요?|그게아니라요?|정정할게요)",compact(used)):
            self.plan="정정 내용 확인"
            self.confirming=True
            return "네, 말씀해 주세요."
        found=self.advisor.reply(answer,self.p,self.refs,used,self.previous,self.attempts,self.travel_context)
        self.travel_context=found.get("context")
        self.attempts+=int(found["pressure"])
        self.previous=found["policyText"]
        self.plan=found["reason"]
        from admin.operations import coach_learning
        found["text"]=coach_learning.adapt(getattr(self.refs,"patterns",()),used,found["text"],self.plan,self.p.get("design"))
        if self.judge:
            from core.consultation.customer_outcome import acknowledge_transfer
            acknowledged=acknowledge_transfer(used,found["text"])
            if not design.blocked(self.p.get("design"),acknowledged):
                found["text"]=acknowledged
        if getattr(self,"practice",False):
            from admin.operations.practice_train import adapt
            adapt(self,used,found)
        from core.consultation import quality_release
        quality_release.apply_answer(self,used,found)
        self.evidence=found["evidence"]
        self.confirming=bool(found.get("pending"))
        if found["stop"] or (not self.confirming and self.count>self.limit):
            if self.judge:
                self.limit=min(self.limit,self.count-1)
                self.confirming=False
                self.numbers.pending=None
                return found["text"]
            self.result="프로젝트 상담 종료 · "+self.plan
            closing=self.p["profile"].get("closing","")
            if closing and not getattr(self,"direct",False) and not design.blocked(self.p.get("design"),closing) and not found["text"].endswith(closing):
                return found["text"]+" "+closing
        return found["text"]

async def simulate(ws,engine,config):
    from admin.monitoring.compare_calls import LabError
    opening=None
    try:
        call=await asyncio.to_thread(ProjectCall,config)
        automatic=call.autonomous and call.question=="고객 AI 자동 질문"
        peer=automatic and config.get("parallelOpening") is True
        call.natural=peer and config.get("natural") is True
        if automatic and not peer:
            opening=asyncio.create_task(asyncio.to_thread(call.plan_opening,engine.llm))
        while not call.result:
            first=call.index==2
            raw=call.heard
            if first and not call.autonomous and config.get("fixedFirst") is True:
                call.heard=call.question
                call.numbers.alternate=None
            used=call.heard
            if config.get("earlyAudio") is True:
                loop=asyncio.get_running_loop()
                def preview(data):
                    asyncio.run_coroutine_threadsafe(ws.send_json(data),loop).result(timeout=10)
                event=await asyncio.to_thread(engine.turn,call,on_audio=preview)
            else:
                event=await asyncio.to_thread(engine.turn,call)
            if not event["role"]:
                event.update(input_asr=raw,input_used=used)
            event.update(outcome=call.verdict if event["role"] or call.ending else None,terminal=call.ending)
            if not call.ending:supervisor.capture(call,event)
            if call.result:
                supervisor.submit(call,"local",engine.llm)
            event.update(evidence=call.evidence,project=call.p,negotiation=call.memory.trace())
            await ws.send_json(event)
            if not call.result:
                if peer and call.index==1:
                    packet=await ws.receive_json()
                    call.accept_opening(packet.get("opening"))
                elif await ws.receive_text()!="next":
                    return
                elif opening and call.index==1:
                    call.accept_opening(await opening)
        await ws.close()
    except LabError as exc:
        await ws.send_json({"error":str(exc)})
    except HTTPException as exc:
        await ws.send_json({"error":exc.detail})
    finally:
        if opening:
            opening.cancel()
            await asyncio.gather(opening,return_exceptions=True)

def kinds(db,pid):
    return [*KINDS,*(r[0] for r in db.execute("SELECT name FROM policy_kinds WHERE project=? ORDER BY name",(pid,)))]

def add_kind(pid,body):
    name=" ".join(field(body.get("name"),24).split())
    with connection(True) as db:
        access.require(db,pid,"editor")
        p=project(db,pid)
        if body.get("revision")!=p["revision"]:
            raise HTTPException(409,"다른 화면에서 변경되었습니다. 새로고침하세요.")
        if name.casefold() in [x.casefold() for x in kinds(db,pid)]:
            raise HTTPException(409,"이미 등록된 분류입니다.")
        db.execute("INSERT INTO policy_kinds VALUES(?,?)",(pid,name))
        db.execute("UPDATE projects SET revision=revision+1 WHERE id=?",(pid,))
        access.log(db,pid,"분류 등록",category=name)
        return kinds(db,pid)

def trash_project(pid,body):
    restore=body.get("restore")
    with connection(True) as db:
        row=db.execute("""SELECT revision,active,t.project,t.was_active FROM projects p
                   LEFT JOIN trash t ON t.project=p.id WHERE p.id=?""",(pid,)).fetchone()
        if not row or row["revision"]!=body.get("revision") or restore is not (row["project"] is not None):
            raise HTTPException(409,"상태가 변경되었습니다. 목록을 새로고침하세요.")
        if restore:
            db.execute("DELETE FROM trash WHERE project=?",(pid,))
        else:
            db.execute("INSERT INTO trash VALUES(?,?)",(pid,row["active"]))
        db.execute("UPDATE projects SET active=?,revision=revision+1 WHERE id=?",
                   (row["was_active"] if restore else 0,pid))
        access.log(db,pid,"프로젝트 복원" if restore else "프로젝트 삭제")
        return {"restored":restore}

def directory(page=1,size=10,q="",category="",deleted=False):
    if size not in (5,10,20,50):
        raise HTTPException(422,"페이지 크기를 확인하세요.")
    with connection() as db:
        allowed=access.visible(db)
        seen="1" if allowed is None else "0" if not allowed else "{} IN ("+",".join(str(int(k)) for k in allowed)+")"
        can_see=seen.format
        stats=dict(db.execute(f"""SELECT count(*) total,coalesce(sum(active),0) active,
            (SELECT count(*) FROM documents WHERE state='적용 중' AND {can_see('project')} AND project NOT IN (SELECT project FROM trash)) published,
            (SELECT count(*) FROM documents WHERE state='검토 중' AND {can_see('project')} AND project NOT IN (SELECT project FROM trash)) pending,
            (SELECT count(*) FROM trash WHERE {can_see('project')}) deleted FROM projects WHERE {can_see('id')} AND id NOT IN (SELECT project FROM trash)""").fetchone())
        source=""" FROM projects p LEFT JOIN profiles a ON p.id=a.project
          WHERE """+can_see("p.id")+""" AND (p.id IN (SELECT project FROM trash))=? AND (?='' OR p.category=?)
          AND instr(lower(p.company||' '||p.site||' '||printf('PRJ-%06d',p.id)),lower(?))>0"""
        args=(deleted,category,category,q.strip())
        count=db.execute("SELECT count(*)"+source,args).fetchone()[0]
        page=max(1,min(page,(count+size-1)//size))
        rows=db.execute("""SELECT p.*,a.settings,
            (SELECT count(*) FROM documents WHERE project=p.id AND state='적용 중') published,
            (SELECT count(*) FROM documents WHERE project=p.id AND state='검토 중') pending"""+source+
            " ORDER BY p.id DESC LIMIT ? OFFSET ?",(*args,size,(page-1)*size))
        items=[dict(unpack(r),role=access.role(db,r["id"]),kinds=kinds(db,r["id"])) for r in rows]
        return dict(items=items,page=page,count=count,stats=stats)

def note(pid,body):
    kind=body.get("kind")
    title=body.get("title")
    if access.immediate() and (title is None or isinstance(title,str) and not title.strip()):
        from uuid import uuid4
        title=f"{kind} 입력 {uuid4().hex[:8]}"
    name=field(title,80)+".txt"
    text=field(body.get("text"),6000)
    lines=[part.strip() for part in text.splitlines() if part.strip()]
    if any(len(part)>180 for part in lines):
        raise HTTPException(422,"상담 문구는 한 줄당 180자 이내로 나눠 주세요.")
    clauses=[dict(place=f"입력 문구 · {i}행",text=part) for i,part in enumerate(lines,1)]
    return store_doc(pid,name,kind,text.encode("utf8"),clauses)

def transcribe_policy(data):
    from voice.streaming.adaptive_stream import decode
    if len(data)<12000 or len(data)%2:
        raise HTTPException(422,"조금 더 길게 말씀해 주세요.")
    text=decode(bytes(9600)+data+bytes(4800))
    if not text:
        raise HTTPException(422,"인식된 문장이 없습니다. 다시 말씀해 주세요.")
    return {"text":text}


def install(app,manager=False, *, page_path="/admin"):
    access.install(app,manager)
    if manager:
        from admin.operations import system_settings
        system_settings.install(app)
    @app.get("/project-options")
    def options():
        return [p for p in projects() if manager or p["active"]]
    if not manager:
        return

    supervisor.install(app)
    from admin.monitoring import customer_calls
    customer_calls.install(app)
    comparison_history.install(app)
    from admin.monitoring import trial_calls
    trial_calls.install(app)   # the public page's trial conversations, step by step

    @app.get("/project-industries")
    def industries():
        with connection() as db:
            return categories(db)

    @app.post("/project-industries")
    def industry(body:dict):
        return add_category(body)

    @app.get(page_path)
    def page():
        return FileResponse(Path(__file__).with_name("policy_center.html"))

    @app.post("/project-options")
    def save(body:dict):
        return save_project(body)

    prefix="/project-options/{pid}"
    @app.get("/project-options/directory")
    def listing(page:int=1,size:int=10,q:str="",category:str="",deleted:bool=False):
        return directory(page,size,q,category,deleted)

    @app.post(prefix+"/trash")
    def trash(pid:int,body:dict):
        return trash_project(pid,body)

    @app.post(prefix+"/kinds")
    def add(pid:int,body:dict):
        return add_kind(pid,body)

    from admin.policies import policy_review as audit

    from core.policies import policy_resolution as resolution

    async def reviewer():
        try:
            model=await asyncio.wait_for(asyncio.shield(app.state.reasoner),timeout=5)
        except Exception:
            model=None
        return model

    async def scan(pid,did):
        return await run_in_threadpool(audit.check,pid,did,await reviewer())

    from admin.policies import policy_autoscan as auto

    scanning={}
    async def background_scan(pid,retry=False):
        # Repeated status polls share a worker. Batch changes during a scan
        # trigger a final pass, without occupying another model or worker thread.
        if pid in scanning:
            scanning[pid]=bool(scanning[pid] or retry)
            return
        try:
            while True:
                scanning[pid]=None
                await run_in_threadpool(auto.analyze,pid,await reviewer(),retry)
                retry=scanning[pid]
                if retry is None:
                    break
        finally:
            scanning.pop(pid,None)

    from admin.operations import coach_learning
    coach_learning.install(app,background_scan)

    @app.get(prefix+"/checks")
    def checks(pid:int,tasks:BackgroundTasks):
        results=auto.status(pid)
        if any(r.get("pending") for r in results.values()):
            tasks.add_task(background_scan,pid)
        return results

    @app.post(prefix+"/checks")
    def retry_check(pid:int,tasks:BackgroundTasks):
        auto.status(pid)
        tasks.add_task(background_scan,pid,True)
        return {"ok":True}

    design.install(app,prefix)
    flow.install(app,prefix)
    dictionary.install(app,prefix)

    @app.get(prefix+"/docs/{did}/proposal/{token}")
    async def proposal(pid:int,did:int,token:str):
        return await run_in_threadpool(resolution.draft,pid,did,token,await reviewer())

    @app.post(prefix+"/docs/{did}/proposal/{token}")
    def approve(pid:int,did:int,token:str,body:dict,tasks:BackgroundTasks):
        result=resolution.approve(pid,did,token,body)
        tasks.add_task(background_scan,pid)
        return result

    async def analyzed(pid,tasks,result):
        if access.immediate():
            result["applied"]=True
            tasks.add_task(background_scan,pid)
        else:
            result["analysis"]=await scan(pid,result["id"])
        return result

    policy_designer.install(app,reviewer,analyzed)

    @app.post(prefix+"/notes")
    async def manual(pid:int,body:dict,tasks:BackgroundTasks):
        return await analyzed(pid,tasks,await run_in_threadpool(note,pid,body))

    @app.post(prefix+"/docs/{did}/edit")
    async def edit_doc(pid:int,did:int,body:dict,tasks:BackgroundTasks):
        return await analyzed(pid,tasks,await run_in_threadpool(audit.edit,pid,did,body))

    @app.post(prefix+"/docs/{did}/trash")
    def trash_doc(pid:int,did:int,body:dict,tasks:BackgroundTasks):
        result=audit.move(pid,did,body)
        tasks.add_task(background_scan,pid)
        return result

    @app.get(prefix+"/docs/{did}/analysis")
    async def analyze_doc(pid:int,did:int):
        if access.immediate():
            return await run_in_threadpool(auto.report,pid,did)
        return await scan(pid,did)

    @app.get("/policy-mic.js")
    def worklet():
        return FileResponse(Path(__file__).with_name("policy-mic.js"),media_type="text/javascript")

    @app.post(prefix+"/dictate")
    async def dictate(pid:int,request:Request):
        if request.headers.get("content-type")!="application/octet-stream":
            raise HTTPException(415,"오디오 형식을 확인하세요.")
        with connection() as db:
            project(db,pid)
        data=bytearray()
        async for part in request.stream():
            if len(data)+len(part)>31*48000:
                raise HTTPException(413,"30초 이내로 녹음하세요.")
            data.extend(part)
        return await run_in_threadpool(transcribe_policy,bytes(data))

    @app.get(prefix+"/docs")
    def documents(pid:int):
        return audit.listing(pid)

    @app.post(prefix+"/docs")
    async def upload(pid:int,name:str,kind:str,request:Request,tasks:BackgroundTasks):
        if request.headers.get("content-type")!="application/octet-stream":
            raise HTTPException(415,"파일 요청 형식을 확인하세요.")
        data=bytearray()
        async for part in request.stream():
            if len(data)+len(part)>MAX_SIZE:
                raise HTTPException(413,"파일당 12MB까지 등록할 수 있습니다.")
            data.extend(part)
        return await analyzed(pid,tasks,await run_in_threadpool(register,pid,name,kind,bytes(data)))

    @app.get(prefix+"/docs/{did}")
    def detail(pid:int,did:int):
        with connection() as db:
            d=docrow(db,pid,did)
            u=access.identity(db)
            flow.describe(db,d,u["id"])
            history=db.execute("SELECT pair,decision,approved_at FROM policy_approvals WHERE project=? AND document=?",(pid,did)).fetchone()
            if history:
                d["approval"]=dict(history,pair=json.loads(history["pair"]))
            d["clauses"]=json.loads(d["clauses"])
            d["selected"]=json.loads(d["selected"] or "[]")
            return d

    @app.post(prefix+"/docs/{did}")
    def apply(pid:int,did:int,body:dict,tasks:BackgroundTasks):
        result=publish(pid,did,body)
        tasks.add_task(background_scan,pid)
        return result

    @app.post(prefix+"/search")
    def search(pid:int,body:dict):
        p,refs=snapshot(pid)
        if "design" in body:
            p["design"]=design.validate(body["design"])
            design.fallback(p["design"])
        return answer(p,refs,field(body.get("question"),120))

