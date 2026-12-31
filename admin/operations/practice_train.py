"""Bounded coaching moves for paired simulations. No generated policy facts."""
import re
from core.policies import answer_design

MOVES={"근거 위치":"proof","비용 공감":"benefit","불편 공감":"upset","연결 한계":"human","연장 절차":None,"분할 절차":None}


def select(persona,raw):
    if not isinstance(raw,list):return set()
    return {x for x in raw[:12] if isinstance(x,str) and x in MOVES and MOVES[x] in (None,persona)}


def adapt(call,q,r):
    """Keep the original reply and all restrictions. Only coach recognized cues."""
    call.applied=[]
    if not call.drills or r.get("pending") or r["stop"] or "권한 외" in r["reason"]:return
    q=re.sub(r"\s","",q)
    source=(r.get("evidence") or [{}])[0]
    page=re.match(r"\d+쪽",source.get("place",""))
    def add(key,phrase,first=False):
        if key not in call.drills or key in call.tried:return
        line=(phrase+" "+r["text"]) if first else (r["text"]+" "+phrase)
        if len(line)>180 or answer_design.blocked(call.p.get("design"),line):return
        r["text"]=line
        call.applied.append(key)
        call.tried.add(key)
    a=r["text"].replace(" ","")
    if page and r.get("policyText") and "쪽" not in a and re.search("기준|약관|근거|정확",q):
        label="국내여행약관" if "국내여행약관" in source.get("name","") else "등록된 정책 문서"
        add("근거 위치",f"{label} {page[0]}에서 확인하실 수 있습니다.")
    if re.search("부담|비싸|비용이걱정",q) and not re.search("걱정되셨|부담되셨|걱정이크시",a):
        add("비용 공감","비용이 부담되셨겠어요.",True)
    if re.search("걱정|답답|불편|화가나",q) and not re.search("걱정되셨|답답하셨|불편하셨|걱정이크시",a):
        add("불편 공감","많이 불편하셨겠어요.",True)
    if "통화를원하시는군요" in a and "연결" not in a:
        add("연결 한계","이 모의 통화에서는 직접 연결이 어렵습니다.")
        if "연결 한계" in call.applied:call.transfer_explained=True
    if "잔금" in q and re.search("담당|직원",a) and "희망" not in a and "원하시는" not in a:
        if re.search("연장|늦추|미룰",q):
            add("연장 절차","문의하실 때 희망 납부일과 사유를 함께 말씀해 주세요.")
        elif re.search("분할|나눠|나누어",q):
            add("분할 절차","희망하시는 납부 횟수도 함께 말씀해 주세요.")
