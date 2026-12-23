"""Bounded, tenant-scoped vocabulary from active material. No caller text is cached."""
import re
import unicodedata

STOP=re.compile(r'어디|어떻게|되나요|인가요|있나요|가능|하나요|알려|어떤|되죠|주세요|얼마|무엇|언제|있어요|문의|방법|원해|싶어요|받을|필요|하려|없나요|할까요|할수|하세요')
SENSITIVE=re.compile('비밀|암호|비번|계좌|인증번호|주민|연락처|처방|투약|전화번호')
def vocabulary(shop,library):
    words={}
    def add(text,rank):
        if not text or SENSITIVE.search(text) or re.search(r'[\d@]',text):
            return
        for w in re.findall('[가-힣]+',text):
            w=re.sub(r'(?:에서는|에서|까지|하고|으로|이나|이랑|에도|은|는|를|을|가|이|에|도)$','',w) if len(w)>=4 else w
            if 3<=len(w)<=10 and not STOP.search(w):
                words[w]=max(rank,words.get(w,0))
    add(shop.data.get('values',{}).get('shop'),4)
    for p in library.products:add(p,3)
    for label,pair in library.entries.items():
        if pair:add(label,2)
    seen=set()
    for row in shop.matches.values():
        if id(row) in seen or row.get('state')!='learned':continue
        seen.add(id(row))
        add(row.get('question'),1)
    return tuple(sorted(words,key=lambda w:(-words[w],-len(w),w))[:40])

def near(a,b):
    if len(a)!=len(b) or len(a)<3 or a==b:return False
    diff=[(u,v) for u,v in zip(a,b) if u!=v]
    if len(diff)!=1:return False
    u,v=[unicodedata.normalize('NFD',c) for c in diff[0]]
    return len(u)>=2 and len(v)>=2 and (u[:2]==v[:2] or
            (len(u)==len(v) and sum(x!=y for x,y in zip(u,v))==1))

def alternatives(text,terms):
    # Edit only a single Hangul syllable. Keep punctuation and spacing intact.
    chars=[m for m in re.finditer('[가-힣]',text)]
    q=''.join(m[0] for m in chars)
    for word in terms:
        if word in q:continue
        for i in range(len(q)-len(word)+1):
            chunk=q[i:i+len(word)]
            if not near(chunk,word):continue
            span=text[chars[i].start():chars[i+len(word)-1].end()]
            if not re.fullmatch('[가-힣 ]+',span):continue
            j=next(k for k,c in enumerate(word) if c!=chunk[k])
            pos=chars[i+j].start()
            yield text[:pos]+word[j]+text[pos+1]
