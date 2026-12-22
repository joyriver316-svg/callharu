from pathlib import Path
import csv,json,re,random,itertools
here=Path(__file__).resolve().parent
inputs=(here/'calls16.txt').read_text('utf8').splitlines()
def norm(q):return re.sub('[^가-힣0-9a-z]','',q.lower())
seen=set()
for v,key in [('12/questions','질문'),('13/questions','평가 문장'),('14/questions','평가 문장'),('14/extra','질문'),('15/questions','평가 문장')]:
    with (here.parent/'outputs'/('sector'+v+'.csv')).open(encoding='utf-8-sig') as f:
        seen.update(norm(r[key]) for r in csv.DictReader(f))
prices=[['김치찌개','제육볶음','된장찌개'],['일반 커트','앞머리 커트','뿌리 염색'],['초등 수학','중등 수학','초등 영어'],['강릉 당일 여행','전주 한옥마을 투어','경주 역사 여행'],['스탠다드 더블','디럭스 트윈','패밀리룸'],['기본 주차','추가 주차','일일 최대 요금'],['기본 배송','제주 추가 배송','반품 배송'],['일반 진단서','통원 확인서','진료기록 사본']]
data={}
rng=random.Random(1629)
for n,names in enumerate(prices):
    sector=inputs[n*4]
    a,b,u=[v.split('|') for v in inputs[n*4+1:n*4+4]]
    a.extend(name+' 금액이 어떻게 되나요' for name in names)
    b.extend(name+' 가격을 좀 알려주실래요' for name in names)
    pool=[a,b]
    rows=data[sector]=[]
    def add(q,ids,kind,missing=False):
        assert len(q)<160,q
        if norm(q) in seen:return False
        seen.add(norm(q))
        rows.append(dict(question=q+'?',ids=ids,kind=kind,history=[],missing=missing))
        return True
    for line in pool:
        for i,q in enumerate(line):
            if not add(q,[i],'단일'):assert add('문의 좀 할게요, '+q,[i],'단일')
    assert add(a[1]+'? 그리고 '+a[0],[1,0],'2항목')
    for q in u:
        if not add(q,[],'세부 미등록',True):assert add('여보세요 '+q,[],'세부 미등록',True)
    def assemble(ids):
        return ''.join((rng.choice(['? 그리고 ','? 그다음에 ','? 어 또 ','? ','? 아 참 ','? 마지막으로 ']) if j else '')+rng.choice(pool)[i] for j,i in enumerate(ids))
    for k,count in [(2,99),(3,164),(4,72),(5,32)]:
        while count:
            ids=rng.sample(range(12),k)
            if add(assemble(ids),ids,str(k)+'항목'):count-=1
    for x,y in itertools.permutations(range(3),2):
        for pattern in ['{} 비용, 아니 {} 금액 부탁드려요','{} 말고 {} 가격 좀 알 수 있나요','{} 가격이 아니라 {} 가격은 얼마죠','{} 아니고 {} 비용만 알려주세요','{} 가격 말고요 {} 금액 궁금해요','{} 금액은 됐고 {} 가격 알려주시겠어요','{} 가격이요? 아니요, {} 금액 알려주세요','{} 빼고 {} 가격 좀 부탁합니다','{} 가격, 정정할게요 {} 얼마죠']:
            assert add('저기, '+pattern.format(names[x],names[y]),[9+y],'정정')
    while len(rows)<512:
        ids=rng.sample(range(12),2)
        parts=[assemble(ids),rng.choice(u)]
        rng.shuffle(parts)
        add('? 그리고 '.join(parts),ids,'혼합',True)
    assert len(rows)==512
assert len(data)==8
(here/'calls16.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
