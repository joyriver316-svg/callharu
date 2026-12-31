"""Business-local corrections learned only from server generated practice audio."""
import hashlib
import json
import re
from difflib import SequenceMatcher
from app.stores import studio_questions as sq
from admin.policies.policy_ontology import key

SCHEMA="""CREATE TABLE IF NOT EXISTS studio_learning(
 uid INTEGER NOT NULL, version TEXT NOT NULL, ref TEXT NOT NULL, phrase TEXT NOT NULL,
 rule TEXT NOT NULL, PRIMARY KEY(uid,version,ref,phrase));"""

# Candidate meanings are used by the examiner. Only validated pairs are activated.
LEXICON={
    '요금':{'값이':'가격이','값은':'가격은','이용료':'이용 요금','돈이얼마나':'비용이 얼마나'},
    '시간':{'시작시각':'시작 시간','오픈시각':'영업 시작 시간'},
    '신청 방법':{'예약이필수':'예약이 필요','예약필수':'예약 필요','예약을꼭해야':'예약을 해야'},
    '장소':{'어느곳':'어디','어느쪽':'어디'},
    '변경':{'조정할수':'변경할 수'},
}
RISK=re.compile(r'\d|[%₩+-]|만원|천원|퍼센트|아니|않|말고|없|안되|불가|제외|다른|취소|환불|미성년|할인|요일|성인|소아|아침만|저녁|저번|내일|오늘')
def version(p,docs):
    data=[p['sector'],p['rules'],docs]
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def read(db,uid,rev):
    return [json.loads(row[0]) for row in db.execute(
        'SELECT rule FROM studio_learning WHERE uid=? AND version=?',(uid,rev))]


def save(db,uid,rev,rules):
    for r in rules:
        db.execute('INSERT OR IGNORE INTO studio_learning VALUES(?,?,?,?,?)',
                   (uid,rev,r['ref'],key(r['heard']),json.dumps(r,ensure_ascii=False)))


def lexical(item,text):
    q=key(text)
    for phrase,word in LEXICON.get(item['aspect'],{}).items():
        if phrase in q and sq.intent(q.replace(phrase,word))==item['aspect']:
            return phrase,word
    return '',''


def meaning(item,text):
    phrase,word=lexical(item,text)
    return sq.intent(key(text).replace(phrase,word)) if phrase else sq.intent(text)


def eligible(item,text):
    s=key(text)
    return (len(s)>=5 and not RISK.search(text) and not RISK.search(s)
            and not any(w in s for w in sq.QUALIFIERS)
            and sq.relevant(item['topic'],s))


def propose(item,reference,text,heard,items,docs):
    if reference['review'] or not reference['source'] or not heard:return
    if any(not eligible(item,x) for x in (text,heard,item['question'])):return
    if any(f.get('variant') and key(f['variant'])==key(heard) for doc in docs for f in doc['facts']):return
    if any(i['ref']!=item['ref'] and key(i['question']) in (key(text),key(heard)) for i in items):return
    if meaning(item,text)!=item['aspect']:return
    raw,clean=key(heard),key(text)
    patch=''
    # Only learn a homophone when the rest of the synthetic prompt matches exactly.
    if raw!=clean and sq.intent(heard)=='안내' and any(
        wrong in raw and raw.replace(wrong,right,1)==clean
        for wrong,right in (('이야기필수','예약이필수'),('이용요가','이용료가'),('이용뇨가','이용료가'))):
        patch=text
    elif raw!=clean and meaning(item,heard)!=item['aspect']:
        # Don't infer absent policy conditions or change named subjects.
        if sq.intent(heard)!='안내' or len(raw)<7:return
        diff=SequenceMatcher(None,raw,clean,autojunk=False)
        if diff.ratio()<.88:return
        changes=[(raw[a:b],clean[c:d]) for tag,a,b,c,d in diff.get_opcodes() if tag!='equal']
        if len(changes)!=1:return
        old,new=changes[0]
        if len(old)>2 or len(new)>2 or not new or new in ('안','못','불','취소','무료'):return
        if not any(new in term for term in ('시간','시','요금','비용','가격','예약','장소','언제','어디','얼마','필수','이용료')):return
        patch=text
    phrase,word=lexical(item,patch or heard)
    if not patch and meaning(item,heard)!=item['aspect']:return
    return dict(ref=item['ref'],topic=item['topic'],aspect=item['aspect'],heard=heard,
                patch=patch,phrase=phrase,word=word)


def correct(text,rules):
    matches={r['patch'] for r in rules if not r.get('disabled') and r['patch'] and key(r['heard'])==key(text)}
    return next(iter(matches)) if len(matches)==1 and not RISK.search(text) else text


def route(q,items,rules):
    base=sq.match_expected(q,items)
    if base and base.get('ref'):return base
    by_ref={i['ref']:i for i in items}
    hits=set()
    for r in rules:
        if r.get('disabled'):continue
        item=by_ref.get(r['ref'])
        if not item or not eligible(item,q):continue
        exact=key(q)==key(r['patch'] or r['heard'])
        if not exact:
            if not r['phrase'] or r['phrase'] not in key(q) or sq.intent(q)!='안내':continue
            if any(sq.relevant(i['topic'],q) and i['topic']!=item['topic'] for i in items):continue
            if sq.intent(key(q).replace(r['phrase'],r['word']))!=item['aspect']:continue
        hits.add(r['ref'])
    return by_ref[hits.pop()] if len(hits)==1 else base
