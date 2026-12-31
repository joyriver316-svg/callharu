"""Local S01 and S02 results. S02 can also retain the exact recognition input."""
import json
import math
import io
import wave
from fastapi.responses import Response
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException

DATABASE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Callharu" / "quality" / "runs.sqlite3"
SECTORS = tuple(dict.fromkeys(x["sector"] for x in json.loads((Path(__file__).resolve().parents[1]/"home/voices.json").read_text("utf8"))))
MODELS = ("sllm","llm")
ENGINES = ("api","own","llm")
ACTIONS = ("분석 중","수정 중","재검증 대기","로컬 검증 완료","재발")
INTENT_CHANGES = ('질문 패턴 보완','대표 문장 보완','의도 구분 기준 수정','분류 프롬프트 개선','모델 변경','동일 조건 재검증')
VOICE_CHANGES = ('발음 확인','억양·쉼 조정','음성 엔진 변경','문장 수정','동일 조건 재검증')
SPEED_CHANGES = ("응답 시간 점검","503 원인 확인","타임아웃 점검","재시도 조건 검토","비용 검토","동일 조건 재검증")
QA_CHANGES = ("질문 동의어 추가","검색 근거 검토","금액·조건 보완","답변 수정","판정 기준 검토","동일 조건 재검증")
STT_CHANGES = ("정답 문장 대조","금액·수량 표기 검토","업종 용어 검토","마이크 거리 조정","발화 구간 조정","모델 변경","동일 조건 재검증","추가 검토")
CHANGES = ("경계 잡음 확인","연속 버퍼 적용","장치 준비 후 재생","버퍼 설정 조정","헤드셋 비교","동일 조건 재검증","추가 검토")

def database():
    DATABASE.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DATABASE,timeout=5)
    db.row_factory=sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS runs(
      id INTEGER PRIMARY KEY, ref TEXT UNIQUE NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
      data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS synthesis(
      run_id INTEGER NOT NULL REFERENCES runs(id),engine TEXT NOT NULL,pcm BLOB NOT NULL,
      PRIMARY KEY(run_id,engine));
    CREATE TABLE IF NOT EXISTS recordings(
      run_id INTEGER PRIMARY KEY REFERENCES runs(id), pcm BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS mic_candidates(
      id INTEGER PRIMARY KEY AUTOINCREMENT, sector TEXT NOT NULL,word TEXT NOT NULL,
      hits INTEGER NOT NULL DEFAULT 1,zip_hits INTEGER NOT NULL,sense_hits INTEGER NOT NULL,
      first_seen TEXT DEFAULT CURRENT_TIMESTAMP,last_seen TEXT DEFAULT CURRENT_TIMESTAMP,
      state TEXT NOT NULL DEFAULT 'pending',term TEXT,version INTEGER NOT NULL DEFAULT 0,
      UNIQUE(sector,word),UNIQUE(sector,term));
    CREATE TABLE IF NOT EXISTS mic_defaults(
      sector TEXT NOT NULL, original TEXT NOT NULL, term TEXT,
      version INTEGER NOT NULL, PRIMARY KEY(sector,original));
    CREATE TABLE IF NOT EXISTS mic_manual(
      id INTEGER PRIMARY KEY AUTOINCREMENT, sector TEXT NOT NULL,term TEXT NOT NULL,
      version INTEGER NOT NULL DEFAULT 0, UNIQUE(sector,term));
    CREATE TABLE IF NOT EXISTS mic_edits(
      id INTEGER PRIMARY KEY, sector TEXT NOT NULL,word TEXT NOT NULL,action TEXT NOT NULL,
      term TEXT, reviewer TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS mic_reviews(
      id INTEGER PRIMARY KEY,candidate INTEGER NOT NULL REFERENCES mic_candidates(id),
      action TEXT NOT NULL,term TEXT,reviewer TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS improvements(
      id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
      created TEXT DEFAULT CURRENT_TIMESTAMP, stage TEXT NOT NULL, change TEXT NOT NULL);
    """)
    return db


def check(value):
    if not value:
        raise HTTPException(422,"잘못된 S01 기록입니다.")


def number(value,maximum,integer=False):
    check(type(value) in (int,float) and 0<=value<=maximum and math.isfinite(value))
    check(not integer or type(value) is int)
    return value


def metric(raw):
    return dict(relative=number(raw["relative"],1000),share=number(raw["share"],1.000001),
                affected=number(raw["affected"],12000,True))


def response_times(values):
    check(isinstance(values,list) and len(values)<=200)
    result=[]
    for row in values:
        check(isinstance(row,dict))
        clean={}
        for key in ('vad','stt','answer','first','play','elapsed','total','gap','parts'):
            value=row.get(key)
            if value is None and key in ('answer','total','gap'):
                clean[key]=None
            else:
                clean[key]=number(value,200000,True)
        if row.get('route') in ('fixed','hybrid','fallback'):
            clean['route']=row['route']
        clean['guide']=row.get('guide') is True
        clean['adaptive']=row.get('adaptive') is True
        for key in ('token','sentence','buffer','longest','pauses','silence','guideMs','guideGap','detail','loadMs','prefixMs','cachedTokens','waitMs','sendLag'):
            if key in row:
                clean[key]=number(row[key],200000,True)
        for key in ('fixed','retry'):
            check(type(row.get(key)) is bool)
            clean[key]=row[key]
        result.append(clean)
    return result


def summarize(data):
    sector=data.get("sector","미용실")
    check(sector in SECTORS)
    src=data["source"]
    check(src in ("mic","sample","import"))
    mic=src=="mic"
    if mic:
        check(data.get("target","local") in ("dev","local","practice"))
        check(type(data.get("enhanced",False)) is bool)
        if data.get("enhanced"):
            check(data["engine"]=="own")
        if data.get("target")=="practice":
            check(data.get("enhanced") and data["model"] in ("echo","qwen_live","qwen_wait","qwen8_live","qwen8_wait"))
        else:
            check(data["model"] in MODELS and data["engine"] in ENGINES)
    state=data["reason"]
    check(state in ("ok","connection","short","silent","render","device","interrupted"))
    measurements=data["metrics"]
    check(isinstance(measurements,list) and len(measurements) in (0,2))
    check((state=="ok")==bool(measurements) or state=="interrupted")
    metrics=[]
    for row,rate in zip(measurements,(44100,48000)):
        check(row["rate"]==rate)
        metrics.append(dict(rate=rate,before=metric(row["before"]),after=metric(row["after"])))
    drops=number(data.get("drops",0),12000,True)
    frames=number(data["frames"],12000,True)
    samples=number(data["samples"],1920000,True)
    check(not metrics or (frames>0 and samples>=4000))
    result="보류"
    if state in ("connection","device","render","interrupted") or drops:
        result="실패"
    elif metrics:
        def boundary(m):
            return m["relative"]>=.005 and m["share"]>=.8 and m["affected"]>=3
        if any(boundary(row["after"]) for row in metrics):
            result="실패"
        elif all(boundary(row["before"]) and row["after"]["relative"]<.005 for row in metrics):
            result="통과"
    return dict(source=src,enhanced=mic and data.get("enhanced",False),target=data.get("target","local") if mic else None,sector=sector,scenario="S01",rule="v2",model=data["model"] if mic else None,
                engine=data["engine"] if mic else None,reason=state,metrics=metrics,
                frames=frames,samples=samples,drops=drops,result=result,
                shop=data.get('shop') if mic and data.get('target')=='practice' and data.get('intent') is True
                and isinstance(data.get('shop'),str) and len(data['shop'])==32 and all(c in '0123456789abcdef' for c in data['shop']) else None,
                qwenMode=data.get('qwenMode') if mic and data.get('target')=='practice' and data.get('model')=='qwen8_live' and data.get('intent') is True and data.get('qwenMode') in ('base','fast') else None,
                intent=mic and data.get("intent") is True,
                guided=mic and data.get('guided') is True,
                adaptive=mic and data.get("adaptive") is True,
                streaming=mic and data.get("target")=="local" and data.get("streaming") is True,
                timings=response_times(data.get("timings",[])) if mic else [],
                turns=number(data.get("turns",0),1000,True),
                duration=number(data.get("duration",0),3600),deviceRate=number(data.get("deviceRate",0),384000,True))


def save(data:dict):
    try:
        ref=str(UUID(data["ref"]))
        item=summarize(data)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        raise HTTPException(422,"S01 형식이 아닙니다.")
    return insert(ref,item)


def insert(ref,item,pcm=None):
    with closing(database()) as db, db:
        written=db.execute("INSERT OR IGNORE INTO runs(ref,data) VALUES(?,?)",(ref,json.dumps(item)))
        row=db.execute("SELECT id FROM runs WHERE ref=?",(ref,)).fetchone()
        if written.rowcount and pcm is not None:
            db.execute("INSERT INTO recordings(run_id,pcm) VALUES(?,?)",(row[0],pcm))
        return {"id":row[0]}


def install(app):
    @app.get("/quality/audio/{run_id}")
    def audio(run_id:int):
        with closing(database()) as db:
            row=db.execute("SELECT pcm FROM recordings WHERE run_id=?",(run_id,)).fetchone()
        if not row:
            raise HTTPException(404)
        out=io.BytesIO()
        with wave.open(out,"wb") as wav:
            wav.setparams((1,2,16000,0,"NONE","NONE"))
            wav.writeframes(row["pcm"])
        return Response(out.getvalue(),media_type="audio/wav",
                        headers={"Cross-Origin-Resource-Policy":"same-origin"})

    @app.post("/quality/audio/{run_id}/remove")
    def remove_audio(run_id:int):
        with closing(database()) as db, db:
            db.execute("DELETE FROM recordings WHERE run_id=?",(run_id,))
        return {"ok":True}

    @app.get("/quality")
    def history():
        with closing(database()) as db:
            runs=[dict(id=r["id"],created=r["created"],audio=bool(r["available"]),**json.loads(r["data"]))
                  for r in db.execute("SELECT *,EXISTS(SELECT 1 FROM recordings WHERE run_id=runs.id) AS available FROM runs ORDER BY id DESC")]
            events=[dict(r) for r in db.execute("SELECT * FROM improvements ORDER BY id DESC")]
        return dict(runs=runs,events=events,stages=ACTIONS,changes=CHANGES,sttChanges=STT_CHANGES,qaChanges=QA_CHANGES,speedChanges=SPEED_CHANGES,voiceChanges=VOICE_CHANGES,intentChanges=INTENT_CHANGES)

    app.post("/quality/runs")(save)

    @app.post("/quality/changes")
    def update(data:dict):
        stage,change,run=data.get("stage"),data.get("change"),data.get("run")
        check(stage in ACTIONS and type(run) is int)
        with closing(database()) as db, db:
            row=db.execute("SELECT data FROM runs WHERE id=?",(run,)).fetchone()
            check(row)
            check(change in {"S01":CHANGES,"S02":STT_CHANGES,"S03":QA_CHANGES,"S04":SPEED_CHANGES,"S05":VOICE_CHANGES,"S06":INTENT_CHANGES}[json.loads(row[0])["scenario"]])
            if stage=="로컬 검증 완료":
                check(json.loads(row[0])["result"]=="통과" and json.loads(row[0])["source"]!="import")
            db.execute("INSERT INTO improvements(run_id,stage,change) VALUES(?,?,?)",(run,stage,change))
        return {"ok":True}
