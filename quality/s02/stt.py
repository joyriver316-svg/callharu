"""S02: one in-memory 16 kHz utterance, two offline recognizers, one scoring policy."""
import base64
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from uuid import UUID

import numpy as np
from fastapi import HTTPException
from fastapi.responses import FileResponse

from scripts.start.local import local_stream
from quality import store as quality_store

BASE = Path(__file__).resolve().parents[2]
PACK = BASE / ".models"
if not (PACK / "zipformer-ko").is_dir():
    PACK = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Callharu/dev-64ec3c6/.models"
local_stream.ROOT = PACK
LOCK = threading.Lock()
NAMES = ("zipformer", "sensevoice")
EXAMPLES = json.loads((BASE / "home/voices.json").read_text("utf8"))
EXTRA = ("내일 오후 세 시에 두 명 예약할 수 있나요?", "예약을 취소하지 말고 시간만 변경해 주세요.",
         "커트와 샴푸까지 이만 오천 원 맞나요?")
DIGITS = dict(zip("영일이삼사오육칠팔구", "0123456789"))
UNITS = {"십":10,"백":100,"천":1000,"만":10000}
AMOUNT = re.compile(r"[0-9영일이삼사오육칠팔구십백천만]+(?=원)")
TERMS = re.compile(r"\d+(?:원|시|분|명|일|월)?|점|예약금|취소|변경|환불|어려워|불가|제외|말고|하지않|안돼|전날|당일|내일|오늘|오전|오후|커트|샴푸|염색|디자이너")


def money(m):
    token=m.group()
    if token in ("만","일","이","삼","사","오","육","칠","팔","구","영"):
        return "10000" if token=="만" else token
    if not any(c in UNITS for c in token):
        return token
    total=block=0
    num=""
    for c in token:
        if c not in UNITS:
            num+=DIGITS.get(c,c)
        elif c=="만":
            total+=(block+int(num or 0) or 1)*10000
            block=0
            num=""
        else:
            block+=int(num or 1)*UNITS[c]
            num=""
    return str(total+block+int(num or 0))


def clean(text):
    text=unicodedata.normalize("NFKC",text).lower()
    text=re.sub(r"(?<=\d)\.(?=\d)","점",text)
    return "".join(c for c in text if c.isalnum())


def normalize(text):
    # Keep negation, date and amount distinctions. Treat common spoken units consistently.
    text=re.sub(r"(가격이|금액이|비용이|요금이|총액이|합계가)\s*",r"\1_",text)
    text=clean(AMOUNT.sub(money,re.sub(r"[\s,]","",unicodedata.normalize("NFKC",text))))
    for word,n in (("열두",12),("열한",11),("한",1),("두",2),("세",3),("네",4),("다섯",5),
                   ("여섯",6),("일곱",7),("여덟",8),("아홉",9),("열",10)):
        text=re.sub(word+r"(?=시(?!간)|명)",str(n),text)
    return text


def align(a,b):
    """Deterministic minimum edits; report substitutions, deletions and insertions."""
    d=[list(range(len(b)+1))]
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(d[-1][j-1]+(x!=y),d[-1][j]+1,row[-1]+1))
        d.append(row)
    i,j=len(a),len(b)
    edits=[]
    while i or j:
        if i and j and d[i][j]==d[i-1][j-1]+(a[i-1]!=b[j-1]):
            if a[i-1]!=b[j-1]:
                edits.append(["대체",i,a[i-1],b[j-1]])
            i-=1
            j-=1
        elif i and d[i][j]==d[i-1][j]+1:
            edits.append(["누락",i,a[i-1],""])
            i-=1
        else:
            edits.append(["추가",i+1,"",b[j-1]])
            j-=1
    return list(reversed(edits))


def score(reference,text):
    a,b=normalize(reference),normalize(text)
    edits=align(a,b)
    terms,heard=TERMS.findall(a),TERMS.findall(b)
    critical=terms!=heard
    cer=len(edits)/len(a)
    state="실패" if critical or cer>.1 else "통과"
    return dict(text=text,normalized=b,edits=edits,originalTerms=terms,heardTerms=heard,
                counts={kind:sum(e[0]==kind for e in edits) for kind in ("대체","누락","추가")},
                rawCer=len(align(clean(reference),clean(text)))/len(clean(reference)),
                cer=cer,critical=critical,state=state)


def transcribe(name,audio):
    # No expected text, sector hints or corrections are sent to the recognizers.
    if name=="zipformer":
        return local_stream.Session("").feed(audio.tobytes(),True)
    model=local_stream.alternative()
    session=model.create_stream()
    session.accept_waveform(16000,audio.astype(np.float32)/32768)
    model.decode_stream(session)
    return re.sub(r"<\|[^|]*\|>","",session.result.text).strip()


def analyze(data: dict):
    try:
        ref=str(UUID(data["ref"]))
        source=data["source"]
        sector=data.get("sector","미용실")
        if sector not in quality_store.SECTORS:
            raise ValueError
        chosen=data["models"]
        example=data.get("example")
        if source=="sample" and type(example) is int and 0<=example<len(EXAMPLES):
            sector=EXAMPLES[example]["sector"]
            reference=EXAMPLES[example]["reply"]
        elif source=="mic" and isinstance(data["reference"],str):
            reference=data["reference"].strip()
            example=None
        else:
            raise ValueError
        if not 1<=len(reference)<=180 or not normalize(reference):
            raise ValueError
        if not isinstance(chosen,list) or not 1<=len(chosen)<=2 or len(set(chosen))!=len(chosen) or not all(k in NAMES for k in chosen):
            raise ValueError
        pcm=base64.b64decode(data["pcm"],validate=True)
        if not 16000<=len(pcm)<=384000 or len(pcm)%2:
            raise ValueError
    except (KeyError,ValueError,TypeError,AttributeError):
        raise HTTPException(422,"정답 문장과 0.5~12초 길이의 음성을 확인하세요.")
    if not LOCK.acquire(blocking=False):
        raise HTTPException(409,"다른 음성을 분석 중입니다. 잠시 후 다시 실행하세요.")
    try:
        signal=np.frombuffer(pcm,dtype="<i2")
        levels=np.abs(signal.astype(np.float64)/32768)
        db=round(float(10*np.log10(max(1e-12,np.mean(levels**2)))),1)
        clip=float(np.mean(levels>=.999))
        silent=bool(levels.max()<.003)
        rows=[]
        if not silent:
            for name in chosen:
                start=time.perf_counter()
                try:
                    text=transcribe(name,signal)
                    ms=round(1000*(time.perf_counter()-start))
                    rows.append(dict(model=name,ms=ms,**score(reference,text[:400])))
                except Exception:
                    rows.append(dict(model=name,state="오류"))
        valid=[r for r in rows if "cer" in r]
        result="보류" if len(valid)!=len(chosen) else ("실패" if any(r["state"]=="실패" for r in valid) else "통과")
        store_audio=source=="mic" and data.get("saveAudio") is True
        keep=source=="sample" or store_audio or data.get("keep") is True
        record=dict(sector=sector,scenario="S02",source=source,rule="ko-1",duration=round(len(pcm)/32000,2),
                    result=result,models=chosen,example=example,db=db,clip=clip,silent=silent,
                    length=len(normalize(reference)),retained=keep,rows=rows,reference=reference)
        if source=="sample":
            record["inputHash"]=hashlib.sha256(pcm).hexdigest()
        saved=record if keep else {**record,"reference":None,"rows":[
            {k:v for k,v in r.items() if k not in ("text","normalized","edits","originalTerms","heardTerms")} for r in rows]}
        ident=quality_store.insert(ref,saved,pcm if store_audio else None)["id"]
        return dict(id=ident,preview=record)
    finally:
        LOCK.release()


def install(app):
    @app.get("/stt/options")
    def options():
        return dict(sectors=[x["sector"] for x in EXAMPLES],questions=[x["question"] for x in EXAMPLES],prompts=[x["reply"] for x in EXAMPLES],extra=EXTRA,
                    installed=[k for k in NAMES if (PACK/(k+"-ko")/"tokens.txt").is_file()])

    @app.get("/stt/example/{index}")
    def example_file(index:int):
        if not 0<=index<len(EXAMPLES):
            raise HTTPException(404)
        return FileResponse(BASE / "home/audio" / EXAMPLES[index]["file"],media_type="audio/mpeg")

    app.post("/stt/compare")(analyze)
