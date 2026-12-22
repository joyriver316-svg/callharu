"""Separate challenge set. Run bench14.py --extra with and without before."""
from pathlib import Path
import re,csv,json
pairs="""아기 식탁 의자를 따로 빌릴 수 있나요|휴대폰 충전 좀 맡길 수 있을까요|휠체어 손님도 들어가실 수 있죠|화장실 가는 방향도 알려주시겠어요
머리는 집에서 감고 갈까요|담당 선생님 제가 고를 수 있어요|같이 간 사람이 앉아서 기다릴 곳 있나요|원하는 스타일 사진 가져가도 되겠죠
교재 구입처가 궁금해요|부모 상담실이 어딘가요|체험하는 날 뭘 들고 갈까요|학기 도중에도 등록을 받나요
출발 집합 장소를 어디서 찾죠|버스 자리 지정이 되나요|밥값까지 포함인지 어디서 보죠|비행기 짐 규정은 어디 나와요
도착해서 짐만 먼저 맡겨도 돼요|이불 추가로 부탁드릴 수 있어요|방 한 개당 차를 몇 대 댈 수 있어요|빨래하는 곳은 몇 층이에요
미리 계산하는 기계가 어디 있죠|결제한 뒤 몇 분 내로 나가야 하죠|주차 영수증은 어디에서 뽑죠|사람이 걸어서 나가는 길은 어디예요
송장 번호 어디에 떠요|주문 영수증은 어떻게 뽑아요|로그인 비번을 잊어버렸는데 어쩌죠|전에 문의한 답은 어디에 올라오죠
처음 가면 어디서 접수해요|휠체어 출입 경로가 궁금해요|보호자도 진료실에 같이 갈 수 있나요|계산한 영수증은 어디서 받아요"""
base=Path(__file__).parent
original=json.loads((base/'calls14.json').read_text('utf8'))
norm=lambda s:re.sub('[^가-힣0-9a-z]','',s.lower())
seen={norm(x['question']) for rows in original.values() for x in rows}
for f,k in [('sector12','질문'),('sector13','평가 문장')]:
    with (base.parent/'outputs'/f/'questions.csv').open(encoding='utf-8-sig') as h:
        seen.update(norm(r[k]) for r in csv.DictReader(h))
data={}
for s,line in zip(original,pairs.splitlines()):
    indices=[0,2,4,5]
    words=line.split('|')
    data[s]=[]
    for i in range(4):
        for double in (False,True):
            q=words[i]+'?'
            ids=[indices[i]]
            if double:
                q+=' 그리고 '+words[(i+1)%4]+'?'
                ids.append(indices[(i+1)%4])
            assert norm(q) not in seen
            seen.add(norm(q))
            data[s].append(dict(sector=s,question=q,ids=ids,kind='추가 복합' if double else '추가 단일',missing=False,history=[]))
(base/'extra14.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
