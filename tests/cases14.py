"""Deterministic case matrix with source-row labels; no chatbot imports."""
import csv, itertools, random, json, re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
inputs=Path(__file__).with_name('calls14.txt').read_text('utf8').splitlines()
prior=set()
def norm(t):return re.sub('[^가-힣0-9a-z]','',t.lower())
for f,key in [('sector12/questions.csv','질문'),('sector13/questions.csv','평가 문장')]:
    prior.update(norm(x[key]) for x in csv.DictReader((root/'outputs'/f).open(encoding='utf-8-sig')))
prices=[['김치찌개','제육볶음','된장찌개'],['일반 커트','앞머리 커트','뿌리 염색'],['초등 수학','중등 수학','초등 영어'],['강릉 당일 여행','전주 한옥마을 투어','경주 역사 여행'],['스탠다드 더블','디럭스 트윈','패밀리룸'],['기본 주차','추가 주차','일일 최대 요금'],['기본 배송','제주 추가 배송','반품 배송'],['일반 진단서','통원 확인서','진료기록 사본']]
seen=set()
unique=set()
data={}
def gen(n,sector,a,b,unknown):
    rng=random.Random(n+1426)
    names=prices[n]
    a.extend([v+' 가격이 어떻게 되는지요' for v in names])
    b.extend([v+' 얼마인지 좀 알려 주세요' for v in names])
    items=[]
    def add(kind,q,ids,missing=False,history=None):
        key=norm(q)
        if key in prior:
            print('old',sector,q)
        full=norm(' '.join(history or []))+key
        if full in seen or len(q)>=160:print('duplicate',sector,q)
        seen.add(full);unique.add(key)
        items.append(dict(kind=kind,question=q+'?',ids=list(ids),missing=missing,history=history or []))
    for i in range(12):
        add('단일',a[i],[i])
        add('다른 표현',b[i],[i])
    for q in unknown:add('미등록',q,[],True)
    joiners=['? ','? 그리고 ','? 또 ','? 한 가지 더요, ','? 마지막으로 ', '? 추가로 ']
    def assemble(ids):
        parts=[rng.choice([a,b])[i] for i in ids]
        return parts[0]+''.join(rng.choice(joiners if i==len(parts)-2 else joiners[:4])+s for i,s in enumerate(parts[1:]))
    for k,num in [(2,72),(3,240),(4,40),(5,24)]:
        combos=list(itertools.combinations(range(12),k))
        rng.shuffle(combos)
        for i in range(num):
            ids=list(combos[i%len(combos)])
            rng.shuffle(ids)
            q=assemble(ids)
            if norm(q) in seen:q='저기요, '+q
            add(f'{k}항목',q,ids)
    for k in range(48):
        i=k%8
        ids=[k//8,(k//8+i+1)%12]
        q=assemble(ids)
        add('혼합',q+'? 그리고 '+unknown[i] if k%2 else unknown[i]+'? '+q,ids,True)
    for i in range(32):
        first,second=list(itertools.permutations(range(3),2))[i%6]
        x,y=names[first],names[second]
        question=[x+' 말고 '+y+' 금액 부탁합니다',x+' 아니고 '+y+' 가격이 궁금해요',x+' 빼고 '+y+' 얼마인가요',x+' 가격, 아니 '+y+' 가격을 알려주세요',x+' 가격은 됐고 '+y+' 얼마예요',x+' 말고요 '+y+' 비용이 어떻게 되죠'][i//6]
        add('정정·제외',question,[9+second])
    for i,order in enumerate(itertools.permutations(range(3))):
        intro='하고 '.join(names[k] for k in order)+' 각각 얼마입니까?'
        for k,q in enumerate(['첫 번째 금액 다시요','두 번째 가격 말해주세요','그럼 마지막 거 얼마였죠','앞에 거 가격 다시요']):
            history=[intro] if k==0 else [intro,'첫 번째 금액 다시요?']
            add('후속 대화',q,[9+order[k%3]],history=history)
    assert len(items)==512
    return items
for j in range(8):
    s=inputs[4*j]
    data[s]=gen(j,s,*[v.split('|') for v in inputs[4*j+1:4*j+4]])
print(len(seen),len(unique))
Path(__file__).with_name('calls14.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
