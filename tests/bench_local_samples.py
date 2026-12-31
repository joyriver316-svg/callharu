"""Run from repository root with python -m tests.bench_local_samples."""
from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_graph import Graph
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import preview, sample, update
from scripts.start.local.local_semantic import Router


# References point to items (starting at 1) in each workbook, excluding headers.
SIMILAR = [
 ('유아용 의자가 있어요?', 'G1'),
 ('아기 의자 있나요?', 'G1'),
 ('와이파이 비번 어디서 봐요?', 'G2'),
 ('휴대폰 충전이 가능할까요?', 'G3'),
 ('핸드폰 배터리가 없는데 충전할 수 있어요?', 'G3'),
 ('우산 대여 되나요?', 'G4'),
 ('휠체어 진입이 가능한가요?', 'G5'),
 ('화장실 위치 좀 알려 주세요.', 'G6'),
 ('현금영수증 발급이 가능해요?', 'G7'),
 ('카드 두 장으로 나눠서 계산해도 돼요?', 'G8'),
 ('자전거 거치대 어디예요?', 'G9'),
 ('차량 번호 어디서 등록해요?', 'G10'),
 ('엘리베이터가 있을까요?', 'G11'),
 ('아이용 숟가락도 있나요?', 'G13'),
 ('테이크아웃 준비 시간은 얼마나 돼요?', 'G15'),
 ('포장 용기 비용이 있습니까?', 'G16'),
 ('혼밥도 되나요?', 'G17'),
 ('룸에는 몇 명까지 들어가요?', 'G18'),
 ('김치찌개 얼마예요?', 'M1'),
 ('제육볶음 가격이 얼마인가요?', 'M2'),
 ('된장찌개 가격', 'M3'),
 ('순두부찌개 얼마죠?', 'M4'),
 ('돌솥비빔밥 한 그릇에 얼마 해요?', 'M5'),
 ('계란말이 얼마인가요?', 'M8'),
 ('해물파전 가격 좀 알려주세요.', 'M9'),
 ('보리차도 돈 받나요?', 'M14'),
 ('단체 방문은 어떻게 문의하나요', 'S1'),
 ('가게에 지갑을 놓고 왔어요.', 'S2'),
 ('약속한 예약 시간을 바꿀 수 있을까요?', 'S3'),
 ('예약보다 조금 늦게 도착할 것 같아요.', 'S4'),
 ('카드가 중복 결제됐어요.', 'S7'),
 ('상담 직원이랑 통화할 수 있을까요?', 'S9'),
]
COMPOUND = [
 ('유아용 의자가 있나요? 어린이 식기가 있나요?', 'G1 G13'),
 ('화장실은 어디에 있나요? 그리고 엘리베이터가 있나요?', 'G6 G11'),
 ('주차 등록은 어디서 하나요? 휠체어로 들어갈 수 있나요?', 'G10 G5'),
 ('포장하면 얼마나 걸리나요? 포장 용기 비용이 있나요?', 'G15 G16'),
 ('별실은 몇 명까지 이용할 수 있나요? 생일 케이크를 가져가도 되나요?', 'G18 G19'),
 ('김치찌개 얼마예요? 제육볶음 가격도 알려주세요.', 'M1 M2'),
 ('된장찌개 가격 그리고 계란말이 가격', 'M3 M8'),
 ('콜라 얼마죠? 식혜 얼마죠? 보리차 얼마죠?', 'M12 M13 M14'),
 ('김치찌개랑 제육볶음 각각 얼마예요?', 'M1 M2'),
 ('김치찌개는 얼마인가요? 포장하면 얼마나 걸리나요?', 'M1 G15'),
 ('포장 용기 비용이 있어요? 그리고 제육볶음 얼마예요?', 'G16 M2'),
 ('직원과 통화하고 싶어요. 두고 온 물건이 있어요.', 'S9 S2'),
 ('예약 인원이 늘었어요. 별실은 몇 명까지 이용할 수 있나요?', 'S5 G18'),
 ('현금영수증 발급이 가능한가요? 영수증을 다시 받을 수 있나요?', 'G7 S8'),
 ('유아용 의자 있나요? 어린이볶음밥 가격은요?', 'G1 M7'),
 ('휴대폰 충전이 가능할까요? 와이파이 비번도 알려주세요.', 'G3 G2'),
 ('아기 의자랑 어린이 식기 둘 다 있어요?', 'G1 G13'),
 ('김치찌개 얼마죠? 콜라 가격 그리고 포장 용기 비용이 있나요?', 'M1 M12 G16'),
 ('예약 시간보다 늦을 것 같아요. 건물 입구를 못 찾겠어요.', 'S4 S11'),
 ('혼밥 되나요? 그리고 김치찌개 한 그릇 얼마예요?', 'G17 M1'),
]
UNKNOWN = ['김치찌개 두 그릇 배달료가 얼마인가요?', '치즈돈까스는 얼마인가요?', '주차 세 시간 추가 요금은요?',
           '생일 케이크도 판매하나요?', '계란말이 할인되나요?', '오늘 저녁 7시 예약해 주세요.']


HOLDOUT = [
 ('유아용 의자가 있습니까?', 'G1'),
 ('충전기 좀 빌릴 수 있을까요?', 'G3'),
 ('비가 오는데 우산 좀 빌려주시나요?', 'G4'),
 ('화장실이 몇 층이죠?', 'G6'),
 ('현금영수증 발급이 가능합니까?', 'G7'),
 ('식사하는 동안 가방 보관 되나요?', 'G12'),
 ('혼자 가서 먹을 수 있을까요?', 'G17'),
 ('불고기덮밥 얼마예요?', 'M6'),
 ('해물파전은 얼마예요?', 'M9'),
 ('두부김치 얼마죠?', 'M10'),
 ('예약한 인원보다 한 명 더 갈 것 같아요.', 'S5'),
 ('입구가 어디인지 못 찾겠어요.', 'S11'),
]
HOLDOUT_MULTI = [
 ('우산을 빌릴 수 있나요? 그리고 짐을 맡길 수 있나요?', 'G4 G12'),
 ('김치찌개하고 된장찌개 가격 좀 알려 주세요.', 'M1 M3'),
 ('해물파전 가격 그리고 식혜 얼마예요?', 'M9 M13'),
 ('가방 맡길 수 있나요? 화장실은 어디에 있나요?', 'G12 G6'),
 ('아이 의자도 있고 유모차도 들어갈 수 있어요?', 'G1 G14'),
 ('순두부찌개 얼마인가요? 공깃밥은 얼마예요?', 'M4 M11'),
 ('지갑을 두고 왔는데 직원 연결될까요?', 'S2 S9'),
 ('예약 인원이 늘었어요. 휠체어로 들어갈 수 있나요?', 'S5 G5'),
]

def run(folder):
    shop=Shop(folder/'shop-777.json')
    shop.save(dict(shop='가상식당',sector='음식점',first='안녕하세요.',last='감사합니다.',
                   open='10:00',close='21:00',voice='F1'),
              [['영업시간','10:00부터 21:00까지 영업합니다.','몇 시에 문을 여나요?'],
               ['주차','1시간 무료 주차가 가능합니다.','주차할 수 있나요?'],
               ['포장','포장 가능합니다.','포장에 대해 알려주세요.']],1)
    expected={}
    cases=[]
    for code,name,kind in [('G','가게 안내서','문서'),('M','메뉴 및 가격표','메뉴 및 가격표'),('S','상담 시나리오','상담 시나리오')]:
        file=sample(name,'음식점')
        entries=preview(dict(name=file['filename'],content=file['content']))['entries']
        update(shop,dict(action='publish',kind=kind,title=name,entries=entries))
        for i,e in enumerate(entries,1):
            tag=code+str(i)
            expected[tag]=e['answer']
            cases.append(('등록 문구',e['question'],tag))
    cases.extend(('유사 표현',q,t) for q,t in SIMILAR)
    cases.extend(('복합 질문',q,t) for q,t in COMPOUND)
    cases.extend(('미등록·처리 요청',q,'') for q in UNKNOWN)
    cases.extend(('추가 유사 표현',q,t) for q,t in HOLDOUT)
    cases.extend(('추가 복합 질문',q,t) for q,t in HOLDOUT_MULTI)
    graph=Graph(folder/'db')
    try:
        graph.attach(shop)
        router=Router(SimpleNamespace(ready=lambda:False))
        for i,(group,q,tags) in enumerate(cases):
            r=ask(shop,q,i,router=router)
            a=r['answer']
            answers=[expected[t] for t in tags.split()]
            hits=sum(x in a for x in answers)
            if not tags:
                result='확인 안내' if r['review'] else '검토 필요'
            elif not r['review'] and a==' '.join(answers):
                result='정답'
            elif 0<hits<len(answers):
                result='부분 답변' if r['review'] and '담당자 확인' in a else '오답 포함'
            elif r['review']:
                result='주제 오류' if '포장 요금' in a and '준비 시간' in q else '확인 안내'
            else:
                result='검토 필요'
            yield [group,q,tags,' '.join(answers) or '직원 확인',a,result,r.get('source','')]
    finally:
        graph.close()


if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        rows=list(run(Path(tmp)))
    with Path('.home/Callharu-sample-check.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['유형','질문','항목','기대 답변','실제 답변','판정','근거'])
        w.writerows(rows)
    print(Counter((r[0],r[5]) for r in rows))
    for i,r in enumerate(rows):
        if r[5] not in ('정답','확인 안내') or r[0]=='등록 문구' and r[5]!='정답':
            print(i,r[1],r[4])
