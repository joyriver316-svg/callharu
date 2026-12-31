"""Remove detected identifiers before writing operational records."""
import re
import time
import unicodedata

SCHEMA="""
CREATE TABLE IF NOT EXISTS system_preferences(id INTEGER PRIMARY KEY,revision INTEGER,settings TEXT,actor TEXT,updated TEXT);
CREATE TABLE IF NOT EXISTS recording_rules(company TEXT PRIMARY KEY,days INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS recording_info(call_id INTEGER PRIMARY KEY,company TEXT NOT NULL,
    received INTEGER NOT NULL,muted INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS recording_company ON recording_info(company,received);
CREATE TABLE IF NOT EXISTS phone_routes(project INTEGER PRIMARY KEY,port INTEGER UNIQUE NOT NULL,company TEXT NOT NULL);
"""
DEFAULT_DAYS=30
# Korean ASR may emit continuous digits, spoken digits or punctuation between groups.
PATTERNS=[
    (re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}"),"[이메일]"),
    (re.compile(r"(?:[0-9공영일이삼사오육칠팔구][\s.·()\-]*){7,}[0-9공영일이삼사오육칠팔구]"),"[번호]"),
    (re.compile(r"(?:주민등록번호|주민번호|연락처|전화번호|휴대폰번호|계좌번호|카드번호|인증번호|비밀번호|여권번호|생년월일)(?:는|은|가|이)?\s*[:：]?\s*[A-Za-z0-9공영일이삼사오육칠팔구년월십백][A-Za-z0-9공영일이삼사오육칠팔구년월십백 .\-]{2,}"),"[번호]"),
    (re.compile(r"(?:제\s*이름|이름|성함|성명|예약자|예금주|본인|저는)(?:은|는|이|가|께서)?\s*[:：]?\s*[가-힣]{2,4}(?=입니다|이에요|예요|인데|이고|이라|라고|[.,\s]|$)"),"[이름]"),
    (re.compile(r"(?<![가-힣])(?!(?:고객|상담사|담당자|안내|직원|여행사|예약자|문의|확인|정책|기본|주차장|인공지능|환불|변경|가능|신청|할인|주차|요금|정보|운영|결제|약관|여행|장소|시간|금액|정상|취소|회원|손님|이상|정답|이용|한국어)(?:님|입니다|이에요|인데요))[김이박최정강조윤장임한오서신권황안송전홍고문손배백허유남심노하][가-힣]{1,3}(?=님|입니다|이에요|인데요)"),"[이름]"),
    (re.compile(r"(?:주소(?:는|가|지)?\s*[:：]?\s*|[가-힣]{2,8}(?:특별시|광역시|시|도)\s*[가-힣]{1,7}(?:구|군|시)\s*)[^.?!\n]{3,90}"),"[주소]"),
    (re.compile(r"[가-힣0-9]{2,15}(?:로|길|동)\s*\d{1,5}(?:-\d+)?(?:\s*\d+동)?(?:\s*\d+호)?"),"[주소]"),
    (re.compile(r"\d{2,3}\s*[가-힣]\s*\d{4}(?!\d)"),"[차량번호]"),
]
def mask(text):
    text=unicodedata.normalize("NFKC",text)
    for pattern,label in PATTERNS:
        text=pattern.sub(label,text)
    return text

def scrub(obj):
    if isinstance(obj,str):return mask(obj)
    if isinstance(obj,list):return [scrub(x) for x in obj]
    if isinstance(obj,dict):return {k:scrub(v) for k,v in obj.items()}
    return obj

def protect(turns,pcm):
    safe=scrub(turns)
    muted=0
    buf=bytearray(pcm)
    for i,t in enumerate(safe):
        if t["text"]==turns[i]["text"] and not re.search(r"\[(번호|이름|이메일|주소|차량번호|미인식)\]",t["text"]):
            continue
        muted+=1
        start=max(0,int(t["at"]*24000)-3600)*2
        end=min(len(buf),(int(safe[i+1]["at"]*24000)+3600)*2) if i+1<len(safe) else len(buf)
        if (i and safe[i-1]["at"]==t["at"]) or (i+1<len(safe) and safe[i+1]["at"]==t["at"]):
            start,end=0,len(buf)
        buf[start:end]=bytes(end-start)
    return safe,bytes(buf),muted

def default_days(db):
    from admin.operations.system_settings import read
    return read(db)["values"]["days"]

def days(db,company):
    row=db.execute("SELECT days FROM recording_rules WHERE company=?",(company,)).fetchone()
    return row[0] if row else default_days(db)

def purge(db,defaults_only=False):
    db.execute("""DELETE FROM customer_audio WHERE call_id IN (
        SELECT i.call_id FROM recording_info i LEFT JOIN recording_rules r ON r.company=i.company
        WHERE (?=0 OR r.company IS NULL) AND i.received+86400*coalesce(r.days,?)<=?)""",(defaults_only,default_days(db),int(time.time())))

def info(db,cid):
    row=db.execute("""SELECT i.received,i.muted,coalesce(r.days,?),a.call_id IS NOT NULL
        FROM recording_info i LEFT JOIN recording_rules r ON i.company=r.company
        LEFT JOIN customer_audio a ON a.call_id=i.call_id WHERE i.call_id=?""",(default_days(db),cid)).fetchone()
    if not row:return dict(available=False,muted=0,expires=None)
    expires=row[0]+86400*row[2]
    return dict(available=bool(row[3] and expires>time.time()),muted=row[1],expires=expires if row[2] else None)
