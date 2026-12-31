"""Tenant-scoped replay. Compare the same text probes, never call speech or create trials."""
import re
from app.stores import studio_learning as learn, studio_questions as sq
from admin.policies.policy_ontology import key

SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_safety(
 uid INTEGER PRIMARY KEY, checked INTEGER, summary TEXT);
"""

def recent(db,uid,now):
    return [r[0] for r in db.execute("""SELECT question FROM trials
        WHERE uid=? AND created>? ORDER BY id DESC LIMIT 100""",(uid,now-30*86400))]


def numbers(text):
    return re.findall(r'\d+(?:\.\d+)?(?:퍼센트|%|원|일|시|분|개월|명)?',re.sub(r'[,\s]','',text))


def korean_values(text):
    return re.findall(r'[일이삼사오육칠팔구십백천만억]+(?:원|퍼센트)|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|스무)\s*(?:시|분|명|달)|전날|당일|전일|다음날|이전|이후',text)


def equivalent(a,b):
    return key(a)==key(b) and numbers(a)==numbers(b)


def replay(portal,p,docs,items,rules,q):
    heard=learn.correct(q,rules)
    item=learn.route(heard,items,rules)
    # Use the live lookup path without selecting a fallback via a model under a DB lock.
    result=portal.consult(p,docs,item,heard,rules=[])
    return result,item


def compare(portal,p,items,questions,title,old_docs,new_docs,old_rules,new_rules):
    probes={}
    def add(q,item=None):
        if not q:return
        k=re.sub(r'\s+','',q)
        if k not in probes or (item and not probes[k][1]):probes[k]=(q,item)
    refs={i['ref']:i for i in items}
    add(title)
    for q in questions:add(q)
    for item in items:add(item['question'],item)
    for rule in old_rules:add(rule['heard'],refs.get(rule['ref']))
    for doc in old_docs:
        if doc['kind']=='보완':
            f=doc['facts'][0]
            add(f.get('variant') or f['question'],refs.get(f.get('expected')))
    policies=[d for d in old_docs if d['kind']!='보완']
    issues=[]
    report=dict(total=len(probes),scored=0,before=0,after=0,violations=0,drops=0,
                grounded=0,matchedBefore=0,matchedAfter=0)
    for q,hint in probes.values():
        before,old_match=replay(portal,p,old_docs,items,old_rules,q)
        after,_=replay(portal,p,new_docs,items,new_rules,q)
        item=hint or old_match
        topic=item['topic'] if item else before['topic']
        aspect=item['aspect'] if item else sq.intent(q)
        target=item or dict(topic=topic,aspect=aspect,question=q)
        source=sq.resolve(target,policies,p) if topic and aspect!='안내' else None
        if not source or source['review']:
            source=None
        changed=before['review']!=after['review'] or not equivalent(before['answer'],after['answer'])
        def assess(row):
            if row['review'] or not row['source']:return False
            if source:return equivalent(source['answer'],row['answer'])
            if aspect not in sq.INTENTS:return None
            return sq.evidence(topic,aspect,q,row['answer'])
        a,b=assess(before),assess(after)
        if source:
            report['grounded']+=1
            report['matchedBefore']+=int(a)
            report['matchedAfter']+=int(b)
        if source or (aspect in sq.INTENTS and not (before['review'] and after['review'])):
            report['scored']+=1
            report['before']+=int(bool(a))
            report['after']+=int(bool(b))
        if not changed:continue
        reason=''
        if source and not after['review'] and not b:
            reason='등록 정책과 답변 불일치'
            report['violations']+=1
        elif after['review'] and not before['review']:
            reason='기존 답변을 찾지 못함'
        elif b is False and not after['review']:
            reason='질문에 필요한 정보 누락'
        elif not source and not before['review'] and (
                numbers(before['answer'])!=numbers(after['answer']) or
                korean_values(before['answer'])!=korean_values(after['answer'])):
            reason='숫자 변경 확인'
        elif not source and not before['review'] and re.search('불가|가능|금지|필수|없|무료|취소|환불',before['answer']+after['answer']):
            reason='조건 변경 확인'
        elif not source and aspect=='안내' and not before['review']:
            reason='답변 변경 확인'
        if a and not b:report['drops']+=1
        if reason:
            issues.append(dict(question=q,reason=reason,before=before['answer'],after=after['answer'],
                               policy=source['answer'] if source else '',source=source['source'] if source else ''))
    report.update(count=len(issues),issues=issues)
    return report
