"""The master screen of the console: the reference values the service runs on, read from the code that uses them.

Nothing is stored here. Each item is built from the module that owns the values, so the screen
cannot drift from what customers get. The voices are the one list the server does not hold
(the customer app names them), so their labels are repeated below.
"""
from core.calls import callback
from app.customers import lead_receipts
from core.stores import store_guidance, store_templates
from app.reports import studio_billing, studio_conversion
from app.stores import studio_gaps

VOICES = [['F1', '여성 1'], ['F2', '여성 2'], ['M1', '남성 1']]   # app/settings/settings_desk.js


def won(n):
    return f'{n:,}원' if n else '—'


def catalog(p):
    with p.database() as db:
        stages = lead_receipts.templates(db, p.STAGES)
    names = list(callback.SECTORS)
    plans = studio_billing.DEFAULT['plans']
    numbered = lambda values: [[i + 1, v] for i, v in enumerate(values)]
    return [
        dict(key='sectors', title='업종', kind='공통 코드',
             note='가입, 매장 설정, 체험 통화에서 고르는 업종입니다.',
             tables=[dict(title=f'업종 {len(names)}개', head=['순서', '업종', '코드', '예약 방식', '예약 용어'],
                          rows=[[i + 1, n, callback.SECTORS[n], store_guidance.METHODS.get(n, '—'),
                                 '전용' if n in store_templates.TEMPLATES else '일반'] for i, n in enumerate(names)])]),
        dict(key='voices', title='목소리', kind='공통 코드',
             note='매장이 상담 목소리로 고르는 값입니다. 새 매장은 첫 번째 목소리로 시작합니다.',
             tables=[dict(title=f'목소리 {len(VOICES)}개', head=['순서', '코드', '이름'],
                          rows=[[i + 1, *v] for i, v in enumerate(VOICES)])]),
        dict(key='leads', title='사전 신청 선택지', kind='공통 코드',
             note='사전 신청 양식과 영업 관리에서 고르는 값입니다.',
             tables=[dict(title='진행 단계', head=['순서', '단계'], rows=numbered(p.STAGES)),
                     dict(title='월 통화량', head=['순서', '구간'], rows=numbered(p.VOLUME)),
                     dict(title='필요한 기능', head=['순서', '기능'], rows=numbered(p.NEEDS)),
                     dict(title='미전환 사유', head=['순서', '사유'],
                          rows=numbered([r for r in studio_conversion.REASONS if r]))]),
        dict(key='templates', title='업종별 기본값', kind='업종별 설정',
             note='새 매장이 업종을 고르면 처음에 받는 값입니다. 매장이 고친 내용은 매장별 상담 정책에 따로 저장됩니다.',
             tables=[dict(title='예약 용어', head=['업종', '예약 항목', '담당', '추가 선택', '선택지'],
                          rows=[[n, a, b, c or '—', ', '.join(d) or '—']
                                for n, (a, b, c, d) in store_templates.TEMPLATES.items()]),
                     dict(title='자주 묻는 주제', head=['업종', '주제'],
                          rows=[[n, ', '.join(t)] for n, t in studio_gaps.SECTORS.items()]),
                     dict(title='예시 문답', head=['업종', '예시 매장', '주제', '질문', '답변'],
                          rows=[[n, shop, *qa] for n, (shop, items) in p.EXAMPLES.items() for qa in items])]),
        dict(key='plans', title='요금제', kind='요금·상품',
             note='요금제의 기본값입니다. 달마다 적용한 단가는 요금·비용 메뉴에 따로 있습니다.',
             tables=[dict(title=f'요금제 {len(plans)}종',
                          head=['요금제', '월 기본료', '포함 상담', '포함 통화(분)', '포함 AI 답변', '초과 상담', '초과 통화(분)', '초과 AI 답변'],
                          rows=[[name, won(base), f'{a:,}건', f'{b:,}분', f'{c:,}건', won(x), won(y), won(z)]
                                for name, (base, a, b, c, x, y, z) in zip(studio_billing.NAMES, plans)])]),
        dict(key='messages', title='발송 문구', kind='메시지',
             note='사전 신청의 진행 단계가 바뀔 때 신청자에게 보내는 안내입니다.',
             tables=[dict(title='진행 단계별 안내', head=['단계', '이메일', '알림톡', '이메일 제목', '안내 문구'],
                          rows=[[s, '사용' if t['email'] else '사용 안 함', '사용' if t['kakao'] else '사용 안 함',
                                 t['subject'], t['notice']] for s, t in stages.items()])]),
    ]
