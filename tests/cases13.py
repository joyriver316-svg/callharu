"""Frozen 13-1 evaluation design. Atomic question IDs refer to the Excel rows."""
from pathlib import Path
import json,re
ROOT=Path(__file__).resolve().parents[1]
# g, p and s = guide, price, scenario. Extra variants are explicitly labelled.
MAP={
'음식점':'0123678',
'미용실':'0123458','학원':'0134568','여행사':'0123567','숙박업':'0134578',
'주차장':'0234568','CS 콜센터':'0123467','병원':'0123578'}
DIALECT=['0125','0124','0125','0123','0125','0137','0124','0124']
OLD=ROOT/'outputs/sector12/questions.csv'
def cases(i,sector,prices):
    lines=Path(__file__).with_name('calls13.txt').read_text('utf8').splitlines()
    j=i*5
    assert lines[j]==sector
    base,dialect,alt,unknown=[s.split('|') for s in lines[j+1:j+5]]
    result=[]
    def add(kind,text,ids,history=None,missing=False):
        result.append(dict(kind=kind,question=text.rstrip('?')+'?',ids=list(ids),history=history or [],missing=missing))
    for k,q in enumerate(base):add('일상어',q,[k])
    for k,q in zip(DIALECT[i],dialect,strict=True):add('지역 말투',q,[int(k)])
    for k,q in zip(MAP[sector],alt,strict=True):add('변형·인식 오류',q,[int(k)])
    for q in unknown:add('미등록',q,[],missing=True)
    for k,price in enumerate(prices):
        tail=[' 금액 좀 알려주시겠어요',' 얼마인지 알 수 있을까요',' 요금이 어떻게 됩니까'][k]
        add('가격',price+tail,[9+k])
    for n,(k,l) in enumerate([(0,2),(2,1),(1,0)]):
        add('복수 가격',prices[k]+['하고 ',' 및 ',' 그리고 '][n]+prices[l]+[' 각각 금액 좀 알려주세요',' 각각 얼마입니까',' 가격이 각각 어떻게 돼요'][n],[9+k,9+l])
    for n,(k,l) in enumerate([(0,1),(2,3),(4,5),(6,7),(8,0),(1,3),(2,4),(3,5),(4,6),(5,7),(6,8),(7,0),(8,1),(0,3),(1,4),(2,5),(3,6),(4,7),(5,8),(6,0)]):
        add('복합',base[k]+['? 그리고 ','? ','? 하나 더요, ','? 또 ','? 아, 그리고 '][n%5]+base[l],[k,l])
    for k,q in enumerate(unknown):add('혼합',base[k]+'? 그리고 '+q,[k],missing=True)
    for n in range(10):
        k=n%9
        p=(n//3+n)%3
        price=prices[p]+' 얼마예요'
        add('가격과 안내',(base[k]+'? '+price if n%2 else price+'? 그리고 '+base[k]),[k,9+p])
    for n,(k,l) in enumerate([(0,1),(1,2),(2,0)]):
        start=prices[k]+' 가격'
        pair=prices[k]+' 및 '+prices[l]+' 각각 얼마죠?'
        add('이어 묻기',('그럼 ','그러면 ','아까 ')[n]+prices[l]+('도요' if n==1 else ('은요' if (ord(prices[l][-1])-44032)%28 else '는요')),[9+l],[start])
        add('세 번째 발화',['첫 번째 다시요','그럼 마지막 거 가격이요','앞에 거 얼마였죠'][n],[9+(l if n==1 else k)],[start,pair])
    assert len(result)==70
    return result

def freeze():
    import sys,csv
    sys.path.insert(0,str(ROOT/'scripts/start/local'))
    import local_materials as m
    key=lambda s:re.sub('[^가-힣0-9]','',s)
    old={key(x['질문']) for x in csv.DictReader(OLD.open(encoding='utf-8-sig'))}
    data={}
    seen=set()
    for i,s in enumerate(MAP):
        f=m.sample(m.TYPES[1],s)
        prices=[r['product'] for r in m.preview(dict(name=f['filename'],content=f['content']))['entries'][:3]]
        data[s]=cases(i,s,prices)
        for x in data[s]:
            k=key(x['question'])
            assert k not in old and (x['history'] or k not in seen)
            seen.add(k)
    print(len(seen),len(seen-old))
    (ROOT/'tests/calls13.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
if __name__=='__main__':freeze()
