"""Rank observed interventions within a single risk category, without causal claims."""
from collections import defaultdict
from statistics import median

METHODS={
    'sales':[
        '청구 누락과 환불·해지 내역부터 확인하세요.',
        '기존 고객의 결제액과 요금제 변경을 확인하세요.',
        '이탈한 고객의 미해결 문의와 해지 사유를 확인하세요.',
        '결제 실패 고객에게 결제 수단 갱신 방법을 안내하세요.'],
    'churn':[
        '이용량이 급감한 유료 고객부터 상담 오류와 미처리 문의를 점검하세요.',
        '반복 문의가 많은 고객의 미해결 상담을 우선 처리하세요.',
        '이용이 줄어든 고객에게 맞춤형 사용법을 안내하세요.'],
    'ads':[
        '채널별 전환과 지연 결제를 확인한 뒤 저효율 광고의 증액을 보류하세요.',
        '유입이 많은 광고의 신청 화면에서 이탈 구간을 점검하세요.']
}


def options(kind,default):
    return list(dict.fromkeys([default,*METHODS.get(kind,())]))


def learn(tasks):
    # One observation per category and execution date. Prefer mature checkpoints.
    groups=defaultdict(list)
    seen=set()
    for task in tasks:
        kind=task['kind']
        key=kind,task['done']
        if not task['done'] or key in seen or kind not in ('sales','churn'):
            continue
        if task['action'] not in METHODS[kind]:
            continue
        checks={c['days']:c['result'] for c in task['checks']}
        for n in (30,0,14,7):
            r=checks.get(n)
            if not r or r['sales'] is None or r['churn'] is None:
                continue
            if min(r[k].get('customers',0) for k in ('before','after'))<10:
                continue
            groups[kind,task['action'],n].append((r['sales'],r['churn']))
            seen.add(key)
            break
    winners={}
    for (kind,method,n),pairs in groups.items():
        count=len(pairs)
        if count<2:continue
        sales=median(s for s,c in pairs)
        churn=median(c for s,c in pairs)
        if sales<0 or churn>0:continue
        wins=sum(s>=0 and c<=0 and (s>0 if kind=='sales' else c<0) for s,c in pairs)
        if wins*2<=count:continue
        both=sum(s>0 and c<0 for s,c in pairs)
        # Discount small samples and reward simultaneous improvements.
        score=(2*wins-count+both)/(count+2)
        rank=(score,count,n or 29)
        if kind in winners and winners[kind][0]>=rank:continue
        window=f'{n}일' if n else '마감월'
        note=f'{window} 비교 {count}건 중 {wins}건 개선 · 중앙값 매출 {sales:+,.0f}원 · 이탈률 {churn:+.2f}%p'
        winners[kind]=(rank,dict(method=method,window=window,count=count,wins=wins,
                                 sales=sales,churn=churn,note=note))
    return {kind:value for kind,(_,value) in winners.items()}


def prioritize(tasks):
    winners=learn(tasks)
    for task in tasks:
        if task['done']:continue
        best=winners.get(task['kind'])
        choices=options(task['kind'],task['action'])
        if best:
            task['evidence']=best
            task['action']=best['method']
        task['methods']=list(dict.fromkeys([task['action'],*choices]))
    tasks.sort(key=lambda j:(bool(j['done']),0 if j['done'] else -j['level'],'evidence' not in j))
    return winners
