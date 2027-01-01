"""Fictional development fixtures only. Seed once, never replace existing phone codes."""
import json
import os

# code, name, category, street, hours, popular service, parking or access
STORES = (
 ('9801','하루헤어 강남점','미용실','강남대로 402','10:00','20:00','기본 커트는 22,000원, 염색은 65,000원부터입니다.','건물 지하 주차장을 1시간 무료로 이용할 수 있습니다.'),
 ('9802','소담 한식당','음식점','테헤란로 109','11:00','22:00','대표 메뉴는 제육정식 12,000원과 비빔밥 10,000원입니다.','식사 고객은 건물 주차장을 1시간 무료로 이용할 수 있습니다.'),
 ('9803','카페 오브','카페','강남대로 378','08:00','21:00','아메리카노는 4,000원, 카페라테는 4,800원입니다.','전용 주차장이 없습니다. 인근 공영 주차장을 이용해 주세요.'),
 ('9804','강남역 공영주차장','주차장','테헤란로 8길 12','00:00','24:00','주차 요금은 10분에 600원이고 하루 최대 30,000원입니다.','입구 높이 제한은 2.1미터이며 지하 1층에 전기차 충전기가 있습니다.'),
 ('9805','미소의원','병원','테헤란로 127','09:00','18:00','접수 마감은 오후 5시 30분입니다. 접수할 때 신분증을 준비해 주세요.','진료 방문 시 지하 주차장을 1시간 이용할 수 있습니다.'),
 ('9806','브릭 커피','카페','강남대로 438','09:00','22:00','아메리카노는 4,500원, 바닐라라테는 5,500원입니다.','주문 시 30분 주차권을 드립니다.'),
 ('9807','다온 살롱','미용실','테헤란로 138','10:00','19:00','기본 커트는 25,000원, 일반 펌은 80,000원부터입니다.','매장 뒤편에 주차 공간 두 대가 있습니다.'),
 ('9808','우드 키친','음식점','서초대로 73길 8','11:30','21:30','대표 메뉴는 토마토 파스타 15,000원과 버섯 리소토 17,000원입니다.','건물 주차장을 90분 무료로 이용할 수 있습니다.'),
 ('9809','오늘 커피 역삼','카페','테헤란로 149','08:00','20:00','아메리카노는 3,500원, 콜드브루는 4,500원입니다.','전용 주차장은 없고 매장 앞 자전거 거치대가 있습니다.'),
 ('9810','온유의원','병원','테헤란로 201','09:00','18:00','접수 마감은 오후 5시입니다. 처음 방문할 때는 신분증을 지참해 주세요.','진료 방문 시 30분 무료 주차가 가능합니다.'),
 ('9811','역삼 센터주차장','주차장','테헤란로 26길 8','00:00','24:00','주차 요금은 30분에 2,000원이고 하루 최대 25,000원입니다.','높이 제한은 2미터이며 전기차 충전기는 지상 1층에 있습니다.'),
 ('9812','코지 테이블','음식점','역삼로 205','11:00','22:00','대표 메뉴는 새우 파스타 16,000원과 치킨 샐러드 13,000원입니다.','매장 앞에 무료 주차 공간 세 대가 있습니다.'),
 ('9813','보니 헤어','미용실','논현로 521','10:00','20:00','기본 커트는 18,000원, 두피 관리는 35,000원입니다.','지하 2층에 주차하고 계산대에서 2시간 무료 등록을 받으세요.'),
)
PREFIX = 'TALK 가상 점포 · '
DOC = 'TALK 가상 상담 자료.txt'
ITEMS = {
    '미용실': ('커트 가격은 얼마예요?', '커트 컷트 컷 가격 요금 비용 얼마 염색 일반펌 두피관리'),
    '음식점': ('대표 메뉴가 뭐예요?', '메뉴 음식 가격 얼마 대표메뉴 추천메뉴 파스타'),
    '카페': ('아메리카노 가격은요?', '메뉴 아메리카노 커피 가격 얼마 라테 라떼 콜드브루'),
    '병원': ('접수 마감은 몇 시예요?', '접수마감 접수시간 신분증 준비물 접수는'),
    '주차장': ('주차 요금이 얼마예요?', '요금 주차비 주차료 얼마 일주차 가격 주차요금'),
}


def development():
    return os.getenv('CALLHARU_ENV') == 'dev' and os.getenv('CG_DB_NAME') == 'callharu_dev'


def questions(category):
    return ['영업시간이 어떻게 돼요?', '접수 위치가 어디예요?' if category == '병원' else '주소가 어디예요?',
            ITEMS[category][0], '전기차 충전기가 있나요?' if category == '주차장' else '주차 가능해요?',
            '예약 가능한가요?']


def facts(store):
    code, name, category, street, start, end, item, parking = store
    hours = '매일 24시간 운영합니다.' if end == '24:00' else f'운영 시간은 {start}부터 {end}까지입니다.'
    location = f'{name}의 주소는 서울시 {"서초구" if street.startswith("서초") else "강남구"} {street}입니다.'
    return [hours, location, item, parking, '가상 점포에서는 예약 방법만 안내하며 실제 예약은 접수되지 않습니다.']


def attach(call):
    """Aliases refer only to the active, published source lines in the selected fixture."""
    if not development():
        return
    store = next((s for s in STORES if call.p['projectName'] == PREFIX + s[0]
                  and call.p['company'] == s[1] and call.p['category'] == s[2]), None)
    if not store:
        return
    words = ['시간 영업시간 운영시간 진료시간 몇시 언제열 언제닫 오픈 마감시간 문열 문닫',
             '주소 위치 어디 찾아가 오시는길', ITEMS[store[2]][1],
             '충전 전기차 높이 차량제한' if store[2] == '주차장' else '주차 주차장 주차비',
             '예약 예약가능 예약하고 예약할']
    from admin.policies.policy_center import compact
    for i, ref in enumerate(call.refs):
        if ref['name'] != DOC or ref['text'] not in facts(store):
            continue
        idx = facts(store).index(ref['text'])
        keys = words[idx].split() + [questions(store[2])[idx]]
        for key in keys:
            call.refs.dictionary.append((compact(key), i, [key,ref['text']]))


def seed():
    """Offline development import. Fail on collisions, keep existing documents and edits."""
    if not development():
        raise RuntimeError('개발 DB 전용입니다.')
    from admin.policies import policy_center as c
    from phone.inbound import service_codes
    if not c.sqlstore.testing() and not c.sqlstore.shared():
        raise RuntimeError('개발용 MariaDB를 확인하세요.')
    with c.connection() as db:
        categories = set(c.categories(db))
    codes = {r['code']:r for r in service_codes.listing()}
    projects = {(p['company'],p['projectName']):p for p in c.projects()}
    for code, name, category, *_ in STORES:
        existing = projects.get((name,PREFIX+code))
        if existing and (not existing['active'] or existing['category'] != category):
            raise RuntimeError('가상 매장 정보가 다릅니다. ' + code)
        if code in codes and (not existing or codes[code]['project'] != existing['id']
                              or codes[code]['handler'] != 'local'):
            raise RuntimeError('사용 중인 서비스 코드입니다. ' + code)
    directory = {}
    for store in STORES:
        code,name,category = store[:3]
        if category not in categories:
            categories = set(c.add_category(dict(name=category)))
        project = projects.get((name,PREFIX+code)) or c.save_project(dict(
            company=name, projectName=PREFIX+code, active=True, category=category,
            greeting=f'안녕하세요. 콜하루 가상 매장 {name}입니다. 무엇을 도와드릴까요?'))
        pid = project['id']
        with c.connection(True) as db:
            doc = db.execute('SELECT state FROM documents WHERE project=? AND name=? ORDER BY id DESC LIMIT 1',
                             (pid,DOC)).fetchone()
            if not doc:
                lines = facts(store)
                inserted = c.store_in(db,pid,DOC,'운영 안내','\n'.join(lines).encode(),
                                      [dict(text=line,place=f'가상 안내 {i+1}행') for i,line in enumerate(lines)])
                c.apply_document(db,pid,inserted['id'],dict(active=True,selected=list(range(len(lines)))))
            elif doc[0] != '적용 중':
                raise RuntimeError('직접 수정한 가상 매장 문서를 확인하세요. ' + code)
            if code not in codes:
                db.execute("INSERT INTO service_codes(code,project,handler,note) VALUES(?,?,'local',?)",
                           (code,pid,PREFIX+code))
        directory[code] = dict(project=pid,name=name,demo=True)
    return directory


if __name__ == '__main__':
    print(json.dumps(seed(),ensure_ascii=False,separators=(',',':')))
