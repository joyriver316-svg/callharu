"""Tenant-local, opt-out ASR vocabulary. Never substitute policy or customer text."""
import hashlib
import re
import secrets
import threading
import time
from fastapi import Request, HTTPException
from app.stores import studio_gaps as gaps

SCHEMA = """
CREATE TABLE IF NOT EXISTS studio_terms(
 uid INTEGER NOT NULL, sector TEXT NOT NULL, phrase TEXT NOT NULL,
 samples INTEGER NOT NULL, enabled INTEGER NOT NULL, touched INTEGER NOT NULL,
 PRIMARY KEY(uid,sector,phrase));
CREATE TABLE IF NOT EXISTS studio_term_samples(
 uid INTEGER NOT NULL, sector TEXT NOT NULL, phrase TEXT NOT NULL, sample TEXT NOT NULL,
 PRIMARY KEY(uid,sector,phrase,sample));
"""
# Bound the lifetime and size of unconfirmed recognition results. Only allowlisted
# vocabulary, counts and tenant-specific fingerprints are persisted.
_pending = {}
_lock = threading.Lock()
_CONTEXT = ('관련해서','관련','문의','금액','납부','가격','기준','조건','가능','방법','요금','시간','기간','절차')
_EXTRA = {'여행사':('위약금','여행자 보험','항공권','수하물','약관','여행 요금','폭설'),
          '미용실':('염색','커트','시술','펌 예약'), '병원':('진료','접수','진단서')}
_COMMON = ('예약','이용료','결제','담당자','상담원','영업시간','환불','주차','휴무일','할인')

def compact(text):
    return re.sub(r'\s','',text).rstrip('.?!')

def candidate(sector,heard,edited):
    a,b=compact(heard),compact(edited)
    if not a or a==b or len(b)>160:return None
    # One local change only. Dates, amounts, names and arbitrary user strings
    # cannot become decoder prompts.
    words=set(gaps.SECTORS.get(sector,()))|set(_EXTRA.get(sector,()))|set(_COMMON)
    for term in sorted(words,key=lambda w:(-len(compact(w)),w)):
        token=compact(term)
        for match in re.finditer(token,b):
            head,tail=b[:match.start()],b[match.end():]
            if not a.startswith(head) or not a.endswith(tail):continue
            old=a[len(head):len(a)-len(tail)]
            if not re.fullmatch('[가-힣]{1,12}',old):continue
            if re.search('아니|말고|제외|않|불가|없|취소해|승인|거절|[영일이삼사오육칠팔구십백천만]+[월일원시분]',old):continue
            context=next((x for x in _CONTEXT if tail.startswith(x)),None)
            if context:return term+' '+context
            if token in ('계약금','위약금','잔금') and old in ('계약금','위약금','잔금'):
                return None
            return term
    return None

def issue(uid,sector,scope,pcm,result):
    if not result.get('confirm') or not result['text']:return result
    ticket=secrets.token_urlsafe(24)
    now=time.monotonic()
    sample=hashlib.sha256((str(uid)+':'+pcm).encode()).hexdigest()
    with _lock:
        while _pending:
            first=next(iter(_pending))
            if len(_pending)<512 and _pending[first][0]>now:break
            del _pending[first]
        _pending[ticket]=(now+300,uid,sector,scope,sample,result['text'])
    return dict(result,reviewId=ticket)

def record(db,uid,sector,scope,ticket,edited,now):
    if not isinstance(ticket,str) or not ticket:return
    with _lock:
        item=_pending.get(ticket)
        if not item or item[1:4]!=(uid,sector,scope):return
        del _pending[ticket]
    if item[0]<time.monotonic():return
    phrase=candidate(sector,item[5],edited)
    if not phrase:return
    args=(uid,sector,phrase)
    row=db.execute('SELECT samples,enabled FROM studio_terms WHERE uid=? AND sector=? AND phrase=?',args).fetchone()
    if row and (not row[1] or row[0]>=20):return
    if not db.execute('INSERT OR IGNORE INTO studio_term_samples VALUES(?,?,?,?)',args+(item[4],)).rowcount:return
    db.execute("""INSERT INTO studio_terms VALUES(?,?,?,1,1,?)
        ON CONFLICT(uid,sector,phrase) DO UPDATE SET samples=studio_terms.samples+1,touched=excluded.touched""",args+(now,))

def rows(db,uid,sector):
    return [dict(phrase=r[0],samples=r[1],enabled=bool(r[2])) for r in db.execute(
        'SELECT phrase,samples,enabled FROM studio_terms WHERE uid=? AND sector=? ORDER BY samples DESC,touched DESC,phrase',(uid,sector))]

def active(db,uid,sector):
    return tuple(r['phrase'] for r in rows(db,uid,sector) if r['enabled'] and r['samples']>=2)[:24]

class StreamHints:
    """Only the new utterance sees these hints. Shared model weights stay unchanged."""
    def __init__(self,model,terms):
        self.model=model
        self.words='/'.join(t+(' :5.0' if ' ' in t else ' :2.5') for t in terms)
    def __getattr__(self,name):return getattr(self.model,name)
    def create_stream(self):return self.model.create_stream(self.words)

def install(portal):
    @portal.app.post('/api/voice-terms')
    def manage(request:Request,data:dict):
        with portal.database(True) as db:
            uid,p=portal.current(db,request)
            sector=p['sector']
            if 'phrase' in data:
                phrase=portal.field(data,'phrase',60)
                if type(data.get('enabled')) is not bool:raise HTTPException(422,'설정을 확인하세요.')
                db.execute('UPDATE studio_terms SET enabled=? WHERE uid=? AND sector=? AND phrase=?',
                           (int(data['enabled']),uid,sector,phrase))
            enabled=active(db,uid,sector)
            return dict(terms=[dict(r,active=r['phrase'] in enabled) for r in rows(db,uid,sector)])
