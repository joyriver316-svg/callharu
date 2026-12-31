"""Index normalized concepts at registration. Only approved lines enter call indexes."""
import json
import re
from collections import defaultdict,Counter
from admin.policies.policy_ontology import ALIASES

GROUPS={**ALIASES,"기본요금":("최초요금","첫요금","기본주차비"),"추가요금":("초과요금","추가비용"),
        "환불":("환급","돈돌려받기","결제취소"),"할인":("감면","할인혜택"),
        "예약":("방문예약","사전예약"),"정기권":("월주차","월정기권"),"커트":("컷트","헤어컷")}
GROUPS.pop("환급",None)

def normalize(s):
    for key,aliases in GROUPS.items():
        for alt in aliases:
            s=s.replace(alt.replace(" ",""),key.replace(" ",""))
    return s

def features(text):
    from admin.policies import policy_center as c
    s=normalize(c.compact(text))
    # Treat Korean scaled currency as a price without rewriting the source.
    tags=c.concepts(s)
    if re.search(r"\d[천만억]원",s):
        tags.update(c.concepts("요금"))
    return dict(tags=sorted(tags),text=s)

def build(db,did,clauses):
    kind=db.execute("SELECT kind FROM documents WHERE id=?",(did,)).fetchone()[0]
    data=[enrich(features(line["text"]),line["text"],kind) for line in clauses]
    db.execute("INSERT OR REPLACE INTO search_terms VALUES(?,?)",(did,json.dumps(data,ensure_ascii=False)))
    return data

class Index(list):
    def __init__(self,refs,entries):
        from admin.policies import policy_center as c
        super().__init__(refs)
        self.tags=defaultdict(set)
        self.grams=defaultdict(set)
        for i,e in enumerate(entries):
            for tag in e["tags"]:
                self.tags[tag].add(i)
            for gram in c.pairs(e["text"]):
                self.grams[gram].add(i)
        self.entries=entries

def index(p,refs,entries):
    return Index(refs,entries)

def candidates(refs,q,want):
    from admin.policies import policy_center as c
    if not isinstance(refs,Index):
        refs=Index(refs,[features(r["text"]) for r in refs])
    grams=c.pairs(q)
    if want:
        ids=set.intersection(*(refs.tags.get(t,set()) for t in want))
        for i in sorted(ids):
            yield refs[i],set(refs.entries[i]["tags"]),0
    else:
        hits=Counter(i for gram in grams for i in refs.grams.get(gram,()))
        for i,n in hits.items():
            if n>=3:
                yield refs[i],set(refs.entries[i]["tags"]),n

def describe(db,pid):
    from admin.policies import policy_center as c
    c.project(db,pid)
    result=[]
    for d in db.execute("""SELECT d.id,d.name,d.version,d.kind,d.state,d.selected,d.clauses,s.entries
           FROM documents d LEFT JOIN search_terms s ON s.document=d.id
           WHERE project=? AND state IN ('적용 중','검토 중') ORDER BY d.id DESC""",(pid,)):
        lines=json.loads(d["clauses"])
        entries=json.loads(d["entries"]) if d["entries"] else [features(r["text"]) for r in lines]
        for i,e in enumerate(entries):
            if d["state"]=="적용 중" and i not in json.loads(d["selected"]):
                continue
            if "words" not in e:
                enrich(e,lines[i]["text"],d["kind"])
            words,relations=e["words"],e["relations"]
            result.append(dict(document=d["id"],line=i,relations=relations,name=d["name"],version=d["version"],kind=d["kind"],state=d["state"],
                               place=lines[i]["place"],quote=lines[i]["text"],words=words))
    return result


def dictionary_entry(quote, words, kind):
    """Keep facts separate from co-occurrence and search-intent patterns."""
    from admin.policies.policy_ontology import DOMAIN_TERMS
    clean=re.sub(r"\s+", "", quote)
    concepts=dict(words)
    for term in DOMAIN_TERMS:
        if term in clean:
            concepts.setdefault(term,[])
    relations=[]
    quote=re.sub(r"\s*\(\s*(?:별칭|동의어|약칭|줄임말)\s*[:：]\s*[가-힣A-Za-z ]{2,24}\s*\)","",quote)
    for clause in re.split(r"(?<=[.!?])\s+|[;\n]",quote):
        pair=re.fullmatch(r"\s*([가-힣a-zA-Z][가-힣a-zA-Z0-9 ]{1,32}?)\s*(?:[:：]|은\s+|는\s+)\s*(.{1,160})",clause)
        if pair:
            subject,value=pair.groups()
            subject=subject.strip()
            canonical=normalize(subject.replace(" ",""))
            if canonical in concepts:
                subject=canonical
            concepts.setdefault(subject,[])
            relations.append([subject,"문서 기재 내용",value.strip()])
    if not concepts:
        concepts[kind]=[]
    # These are retrieval hints rather than interchangeable expressions.
    exclude={"얼마","몇시","문열","문닫","출차불가","돈돌려받기","할인혜택"}
    for term in concepts:
        concepts[term]=[a for a in concepts[term] if a not in exclude and a!=term]
    specific=[t for t in concepts if not any(t!=other and t in other for other in concepts)]
    if not relations and len(specific)>1:
        relations.append([specific[0],"같은 문구에 등장",", ".join(specific[1:])])
    if not relations:
        relations.append([specific[0] if specific else kind,"근거 문구",quote])
    return concepts,relations


def enrich(e,text,kind):
    from admin.policies import policy_center as c
    words={tag.split("|")[0]:[a for a in tag.split("|")[1:] if a.isalpha()] for tag in e["tags"]}
    for term,aliases in GROUPS.items():
        if c.compact(term) in e["text"]:
            words[term]=list(dict.fromkeys([*words.get(term,[]),*aliases]))
    # Only explicitly declared aliases. A bracketed restriction is not a synonym.
    for name,alias in re.findall(r"([가-힣A-Za-z]{2,24})\s*\(\s*(?:별칭|동의어|약칭|줄임말)\s*[:：]\s*([가-힣A-Za-z ]{2,24})\s*\)",text):
        alias=alias.strip()
        if len(alias)>1 and alias!=name and alias not in words.setdefault(name,[]):
            words[name].append(alias)
    from admin.policies.policy_speech import extract
    e["speech"]=extract(text)
    e["words"],e["relations"]=dictionary_entry(text,words,kind)
    return e
