"""Local, reversible corrections derived from reviewed Korean transcripts."""
import json
import re
import threading
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
import asyncio

BASE=Path(__file__).resolve().parents[1]
WORDS=re.compile("차단기|출차|입차|주차장|주차요금|주차앱|주차권|주차비|영수증|정산기|사전정산|결제자|결제|환불|중복결제|이중결제|인증|비상호출|충전기|전기차|정기권|할인|출구|입구|주말|공휴일|운영시간|고객센터|인터폰|안전거리|차량|장애인|경차|무료주차|방문등록|무인정산")
SENSITIVE=re.compile(r"\d|[a-zA-Z@]|번호|비밀번호|전화|연락처|주민|주소|성함|이름|입니다만|계좌|생년|카드|개인정보|[공영일이삼사오육칠팔구]{5,}")
POLARITY=re.compile("환불|없이|아니|않|미인증|불가능|불가|가능|금지|면제|생략|승인|취소|안돼|안되|못|없|안열|불필요|필수|완료|무료|유료|취소|거절|거부|안(?!내)|금액|필요없|불필요|불허|제한|금지|면제|예외|동의|승낙")
def norm(s):
    return re.sub("[^가-힣0-9a-z]","",s.lower())

def evidence(raw,ref):
    """Align to word spans in the reference and retain only bounded Korean pairs."""
    if SENSITIVE.search(raw+ref):
        return set()
    a,b=norm(raw),norm(ref)
    if not a or not b or len(a)>200 or len(b)>200:
        return set()
    matcher=SequenceMatcher(None,a,b,autojunk=False)
    if matcher.ratio()<.48 or POLARITY.findall(a)!=POLARITY.findall(b):
        return set()
    out=set()
    if WORDS.search(b) and 4<=min(len(a),len(b)) and max(len(a),len(b))<=42:
        out.add(("sentence",a,b))
    spans={m.span() for m in WORDS.finditer(b)}
    pos=0
    for word in re.findall("[가-힣]+",ref):
        end=pos+len(word)
        if 3<=len(word)<=12 and WORDS.search(word):
            spans.add((pos,end))
        pos=end
    for start,end in spans:
        idx=[]
        for op,i,j,k,l in matcher.get_opcodes():
            if op=="equal":
                idx.extend(range(i+max(0,start-k),i+min(l-k,end-k)))
            elif k>=start and l<=end and (l>k or start<k<end):
                idx.extend(range(i,j))
        if not idx:continue
        source=a[min(idx):max(idx)+1]
        target=b[start:end]
        if (3<=len(source)<=12 and len(target)>=3 and
            SequenceMatcher(None,source,target).ratio()>=.55 and
            POLARITY.findall(source)==POLARITY.findall(target)):
            out.add(("word",source,target))
    return out

class Dictionary:
    def __init__(self,path):
        self.path=path
        self.guard=threading.RLock()
        self.state=json.loads(path.read_text(encoding="utf8")) if path.exists() else {"files":{},"muted":[],"on":True}
        self.compile()

    def compile(self):
        votes=defaultdict(lambda:defaultdict(set))
        for key,pairs in self.state["files"].items():
            for kind,src,dst in pairs:
                votes[kind,src][dst].add(key)
        self.rules=[]
        self.exact={}
        self.words={}
        self.blocked=set()
        for (kind,src),choices in votes.items():
            for dst,ids in choices.items():
                if src==dst:continue
                key=kind+"|"+src
                status=("conflict" if len(choices)>1 else "muted" if key in self.state["muted"]
                        else "pending" if len(ids)<2 else "active")
                self.rules.append(dict(key=key,kind=kind,src=src,dst=dst,count=len(ids),status=status))
                if kind=="sentence" and status in ("muted","conflict"):
                    self.blocked.add(src)
                if status=="active":
                    (self.exact if kind=="sentence" else self.words)[src]=dst
        self.rules.sort(key=lambda x:(-x["count"],x["key"]))
        self.pattern=re.compile("|".join(sorted(self.words,key=len,reverse=True))) if self.words else None

    def fix(self,text):
        with self.guard:
            if not self.state["on"] or not text:return text
            if text in self.blocked:return text
            if text in self.exact:return self.exact[text]
            if not self.pattern:return text
            # One pass, no recursive replacements.
            result=self.pattern.sub(lambda m:self.words[m.group()],text)
            if POLARITY.findall(result)!=POLARITY.findall(text):return text
            return result

    def update(self,action,payload):
        with self.guard:
            state={"files":dict(self.state["files"]),"muted":self.state["muted"][:],"on":self.state["on"]}
            if action=="learn":
                for group in payload["samples"]:
                    key=group["id"]
                    if not re.fullmatch("[a-f0-9]{64}",key):raise ValueError()
                    pairs=set()
                    for raw,ref in group["lines"]:
                        pairs.update(evidence(raw,ref))
                    if pairs:state["files"][key]=sorted(pairs)
                    else:state["files"].pop(key,None)
            elif action=="toggle":
                state["on"]=not state["on"]
            elif action=="mute":
                key=payload["key"]
                if not any(r["key"]==key for r in self.rules):raise ValueError()
                if key in state["muted"]:state["muted"].remove(key)
                else:state["muted"].append(key)
            elif action=="clear":
                state={"files":{},"muted":[],"on":True}
            elif action!="inspect":raise ValueError()
            if action!="inspect":
                self.path.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(state,ensure_ascii=False),encoding="utf8")
                tmp.replace(self.path)
                self.state=state
                self.compile()
            return dict(on=state["on"],rules=self.rules,
                        known=[g["id"] in state["files"] for g in payload.get("groups",[])],
                        fixed=[[self.fix(text) for text in g["texts"]] for g in payload.get("groups",[])])

dictionary=Dictionary(BASE/"data"/"parking-corrections.json")

def install(app):
    @app.post("/recordings/learning")
    async def learning(request:Request):
        if (not request.scope.get("answerly_admin") and request.headers.get("origin") not in ("http://127.0.0.1:8017","http://localhost:8017") or
            request.headers.get("content-type")!="application/json"):
            raise HTTPException(403)
        if int(request.headers.get("content-length",0))>16_000_000:raise HTTPException(413)
        try:
            payload=await request.json()
            result=await asyncio.to_thread(dictionary.update,payload["action"],payload)
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        except (KeyError,TypeError,ValueError,AttributeError):
            raise HTTPException(400,"학습 요청 형식을 확인하세요.")

