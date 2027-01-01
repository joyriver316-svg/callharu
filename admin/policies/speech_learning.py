"""Count corroborated microphone errors. Never persist caller audio or transcripts."""
import logging
import re
from shared.db import sqlstore
from uuid import uuid4

THRESHOLD=3
SCHEMA="""
CREATE TABLE IF NOT EXISTS speech_hits(
 project INTEGER, category TEXT, term TEXT, session TEXT, seen INTEGER,
 PRIMARY KEY(project,category,term,session));
CREATE INDEX IF NOT EXISTS speech_expiry ON speech_hits(seen);
"""

def counts(db,p,hints):
    rows=db.execute("""SELECT term,count(*) FROM speech_hits WHERE project=? AND category=?
        AND seen>=strftime('%s','now','-90 days') GROUP BY term ORDER BY count(*) DESC,term""",
        (p["id"],p["category"]))
    return {word:n for word,n in rows if word in hints}

def candidates(raw,corrected,alternate,hints,waiting=None):
    from voice.languages import voice_numbers
    if not alternate or not raw or raw==corrected:
        return set()
    a,b,c=[re.sub(r"\W","",x) for x in (raw,corrected,alternate)]
    if len(a)<5 or len(a)!=len(b) or re.search(r"\d|아니|말고|정정|않|없|못|안돼",a+b+c):
        return set()
    if any(voice_numbers.parse(t) for t in (raw,corrected,alternate)):
        return set()
    delta=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]
    if not delta or len(delta)>3:
        return set()
    i=delta[0]
    if any(w in a and a.find(w)<=i<a.find(w)+len(w) for w in hints):
        return set()
    for word in sorted(hints,key=len,reverse=True):
        j=b.find(word)
        if j<0 or not j<=i<=delta[-1]<j+len(word) or word in a:
            continue
        if len(delta)>1 and len(word)<4:
            continue
        if waiting is not None:
            waiting.add(word)
        # Require the same word in context in a separate, non-project decode.
        if b[max(0,j-1):j+len(word)+1] in c:
            return {word}
    return set()

class Session:
    def __init__(self):
        self.key=uuid4().hex
        self.logged=set()
        self.waiting=set()

    def observe(self,call,raw,heard):
        from admin.policies import policy_center as center
        try:
            alt=call.numbers.alternate
            terms=set()
            # A later clean repetition can corroborate a disputed term.
            if raw==heard and alt and not re.search(r"아니|말고|정정|않|없|못|안돼|\d",raw+alt):
                terms={w for w in self.waiting if w in raw.replace(" ","") and w in alt.replace(" ","")}
            terms.update(candidates(raw,heard,alt,call.speech,self.waiting))
            terms-=self.logged
            if not terms:
                return
            p=call.p
            with center.connection(True) as db:
                if not db.execute("""SELECT 1 FROM projects WHERE id=? AND category=? AND revision=?
                    AND active=1 AND id NOT IN (SELECT project FROM trash)""",
                    (p["id"],p["category"],p["revision"])).fetchone():
                    return
                db.execute("DELETE FROM speech_hits WHERE seen<strftime('%s','now','-90 days')")
                db.executemany("INSERT OR IGNORE INTO speech_hits VALUES(?,?,?,?,strftime('%s','now'))",
                    [(p["id"],p["category"],w,self.key) for w in terms])
            self.logged.update(terms)
            self.waiting-=terms
        except (sqlstore.Error,OSError,ValueError):
            logging.getLogger(__name__).warning("Skipping speech observation")
