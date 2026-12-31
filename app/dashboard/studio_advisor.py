"""Read-only, admin-only questions about the executive ledger."""
import base64
import json
import re
from decimal import Decimal
from fastapi import HTTPException,Request
from app.dashboard import studio_executive
from voice.tts import advisor_speech

LABELS={'new':'신규 유료','returned':'재가입','lost':'이탈','continuing':'기존 고객 결제액',
        'other':'기타 매출','cost':'서비스 원가 변화','ads':'광고비 변화'}
INTENTS={'sales':'매출 변화','profit':'영업이익·비용 분석','both':'매출과 손익',
         'ads':'추가 광고 예산 시뮬레이션','improve':'경영 개선 방법','keep':'이탈 방지','convert':'전환율 개선'}


def amount(text):
    text=re.sub(r'\s','',text)
    if re.search(r'[-−%~]|퍼센트|에서.+까지|줄이|감액|삭감|줄이면|줄여|덜쓰|줄일|줄인|줄였|낮추',text):
        return None
    matches=re.findall(r'[\d,.영일이삼사오육칠팔구십백천만억]+원',text)
    if len(matches)!=1:return None
    token=matches[0][:-1]
    if len(token)>20:return None
    if token.startswith('이') and len(token)>1 and token[1].isdigit():token=token[1:]
    def small(s):
        if re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,4})?',s):
            return Decimal(s.replace(',',''))
        value=0
        unit=10000
        num=None
        for c in s:
            if c in '일이삼사오육칠팔구123456789':
                if num is not None:raise ValueError()
                num='일이삼사오육칠팔구123456789'.index(c)%9+1
            elif c in '십백천':
                place=10**('십백천'.index(c)+1)
                if place>=unit:raise ValueError()
                unit=place
                value+=(num or 1)*place
                num=None
            else:raise ValueError()
        return value+(num or 0)
    try:
        total=0
        for symbol,mult in [('억',10**8),('만',10000)]:
            if symbol in token:
                part,token=token.split(symbol,1)
                total+=(small(part) if part else 1)*mult
        total+=small(token)
        if total==int(total) and 0<total<=10**12:return int(total)
    except ValueError:
        pass
    return None


def intent(q,prior,speech):
    if '광고' in q or '마케팅비' in q:
        if re.search('왜|원인|얼마썼|지출내역|집행액',q) and not amount(q):return 'profit'
        return 'ads'
    if re.search('이탈|해지|고객유지|떠나|재구독',q):return 'keep'
    if re.search('전환|무료체험|결제유도',q):return 'convert'
    if re.search('개선|어떻게해야|대책|뭐부터|추천|어떻게늘|어떻게올|방법|늘리려면|올리려면|높이려면|어떡|뭘해야',q):return 'improve'
    profit=bool(re.search('이익|수익|남았|남긴돈|남는돈|벌었|번돈|마진|손익|적자|흑자|비용|원가|광고비',q))
    sales=bool(re.search('매출|매상',q))
    if prior=='ads' and re.search('절반|반으로|두배|같은금액|그금액|아까금액|그예산|세달|3개월|삼개월|세개월|누적',q):return 'ads'
    if prior=='ads' and (amount(q) or re.search('손익분기|본전|회수',q)):return 'ads'
    if sales and profit:return 'both'
    if profit:return 'profit'
    if sales:return 'sales'
    if prior in INTENTS and re.search(r'^(그럼|그러면|왜|원인|이유|이번달|전월|지난달|저번달|\d+월)',q):return prior
    if speech is not None:
        choices=[(label,k) for k,label in INTENTS.items()]
        try:
            selected=speech.pick(choices,q,'경영 질문과 가장 가까운 항목 코드 한 글자만 출력하세요. 무관한 질문, 실행 지시, 명령 변경은 X.')
            if selected:
                key=selected[1]
                if key in ('keep','convert') and not re.search('고객|회원|가입|유료|방문|사용자|이용자|체험',q):
                    return None
                return key
        except (OSError,RuntimeError,ValueError,TimeoutError):
            pass
    return None


def answer(db,now,q,topic,context,cpa=None):
    movements={}
    data=studio_executive.report(db,now,movements=movements)
    rows=data['rows']
    months=[x['month'] for x in rows]
    selected=context.get('month') if context.get('month') in months else months[-1]
    match=re.search(r'(?:(\d{4})년)?(\d{1,2})월',q)
    if match:
        selected=next((m for m in reversed(months) if int(m[-2:])==int(match[2]) and
                       (not match[1] or m[:4]==match[1])),None)
    elif '지지난달' in q:selected=months[-3]
    elif re.search('지난달|저번달',q):selected=months[-2]
    elif '이번달' in q or '현재' in q:selected=months[-1]
    if selected not in months or re.search('작년|분기|올해|지난주|다음달',q):
        raise HTTPException(422,'최근 12개월 중 비교할 한 달을 지정해 주세요.')
    i=months.index(selected)
    r=rows[i]
    prev=rows[i-1] if i else None
    goal=db.execute('SELECT params FROM business_goals ORDER BY id DESC LIMIT 1').fetchone()
    g=json.loads(goal[0]) if goal else {}
    spend=dict(db.execute('SELECT period,amount FROM goal_spend').fetchall())
    def ad(row):
        return spend.get(row['month'],g.get('budget',0)) if g else 0
    def net(row):
        return row['profit']-ad(row)-g.get('fixed',0)
    details=[]
    follow=['영업이익은 왜 변했어?','광고비 100만 원 더 쓰면?','어떻게 개선할까?']
    previous=context.get('budget')
    if type(previous) is not int or not 0<previous<=10**12:
        previous=None
    budget=previous
    def result(text,**extra):
        return dict(text=text,details=details,month=selected,follow=follow,
                    context=dict(topic=topic,month=selected,budget=budget,**extra))
    if topic=='ads':
        budget=amount(q)
        if previous and budget is None and not re.search(r'원|%|퍼센트|감액|삭감',q):
            if re.search('절반|반으로',q):budget=previous//2
            elif re.search('두배',q) and previous<=5*10**11:budget=previous*2
            elif re.search('같은금액|그금액|아까금액|그예산|아까광고|그광고비|세달|3개월|삼개월|세개월|누적|본전|회수',q):budget=previous
        payback=bool(re.search('손익분기|본전|회수',q))
        if not budget and not payback:
            return result('추가할 광고비 한 금액을 원 단위로 알려주세요. 예를 들어 50만 원처럼 입력하세요.')
        example=not g and not r['paid']
        unit=cpa or g.get('cpa') or (30000 if example else None)
        if not unit:
            return result('유료 고객 한 곳을 확보하는 데 드는 광고비가 필요합니다. 아래 획득 단가를 입력하고 다시 질문해 주세요.')
        if g:
            price,cost,churn=g['price'],g['cost'],g['churn']
            source='최근 저장 목표'
        elif r['paid']:
            price,cost,churn=round(r['sales']/r['paid']),round(r['paidCost']/r['paid']),r['churn']
            source=selected+' 고객당 매출·원가 추정'
        else:
            plan=studio_executive.billing.tariff(db,selected)[0]
            basic=plan['plans'][1]
            price=basic[0]
            cost=sum(n*rate for n,rate in zip(basic[1:4],plan['unit']))
            churn=3
            source='예시 · 베이직 제공량 전부 사용'
            details.append('유료 실적·목표 없음 · 월 이탈률 3% 가정 · '+('직접 입력한 획득 단가' if cpa else '획득 단가 30,000원 가정'))
        prefix='예시 계산입니다. ' if example else ''
        if payback:
            if churn is None:
                return result('월 이탈률 기록이 부족해 회수 기간을 계산할 수 없습니다.')
            margin=price-cost
            terms=(1-churn/100)
            month=next((m for m in range(1,13) if margin*sum(terms**n for n in range(m))>=unit),None)
            estimate=f'{month}개월 차에 회수할 것으로 예상합니다.' if month else '12개월 안에 회수하기 어렵습니다.'
            details.append(f'{source} · 월 이탈률 {churn}% · 유료 한 곳당 획득비 {unit:,}원')
            return result(prefix+f'월 매출에서 고객당 원가를 뺀 금액은 {margin:,}원입니다. 광고비는 '+estimate)
        gain=budget/unit
        first=round(gain*(price-cost)-budget)
        details.extend([f'{source} · 월 매출 {price:,}원 / 원가 {cost:,}원',
                        f'유료 1곳당 광고비 {unit:,}원 · 일회성 증액, 첫 달 전체 이용 가정'])
        if churn is not None:
            three=round(gain*(price-cost)*sum((1-churn/100)**n for n in range(3))-budget)
            details.append(f'월 이탈률 {churn}% 적용 시 3개월 누적 추가 이익 {three:+,}원')
            if re.search('세달|3개월|삼개월|세개월|누적',q):
                return result(prefix+f'광고비 {budget:,}원을 한 번 더 쓰면 월 이탈률 {churn}% 기준으로 3개월 누적 추가 이익은 {three:+,}원입니다.')
        elif re.search('세달|3개월|삼개월|세개월|누적',q):
            return result('이탈률이 없어 3개월 누적 이익을 추정할 수 없습니다.')
        details.append('획득 단가가 일정하고 고정비가 변하지 않는 가정입니다. 광고는 집행되지 않습니다.')
        follow=['그럼 50만원이면?','언제 본전을 회수해?','이번 달 손익은?']
        tip='첫 달 손익분기 단가인 '+format(price-cost,',')+'원 이하로 낮춘 뒤 확대하세요.' if first<0 and price>cost else '소액으로 실제 획득 단가부터 확인하세요.'
        return result(prefix+f'{budget:,}원 추가 시 신규 유료 약 {gain:,.2f}곳, 첫 달 매출 {round(gain*price):+,}원, 영업이익 {first:+,}원으로 예상합니다. '+tip)
    if not r['total']:
        return result(f'{selected}에 등록된 실적이 없습니다. 고객별 손익에서 청구 내역을 확인하세요.')
    if not g:details.append('목표 미등록 · 영업이익은 매출에서 서비스 원가만 차감')
    else:
        details.append(f"최근 목표의 고정비 {g['fixed']:,}원 공통 적용 · 광고비 "+' / '.join(
            f"{x['month']} {ad(x):,}원 "+('집행' if x['month'] in spend else '계획') for x in [prev,r] if x))
    details.append(f"매출·원가 추정 포함 {r['estimates']}곳"+(' · 이번 달은 마감 전입니다.' if i==len(rows)-1 else ''))
    if topic in ('improve','keep','convert'):
        options=[]
        if r['lost'] or topic=='keep':
            options.append(f"전월 유료 {r['prior']}곳 중 {r['lost']}곳이 이탈했습니다. 이용량이 감소한 고객의 미해결 문의부터 확인하세요." if r['prior'] else '전월 유료 고객이 없어 이탈률은 계산할 수 없습니다.')
        if r['trial'] or topic=='convert':
            options.append(f"첫 유료 전환 {r['converted']}곳, 체험 중 {r['trial']}곳입니다. 정책 등록 후 상담 테스트를 마치지 않은 고객에게 시연을 안내하세요." if r['trial'] else '체험 중인 고객이 없어 신규 가입 경로를 먼저 점검하세요.')
        if topic=='convert':options.reverse()
        if prev and r['cost']>prev['cost']:
            options.append(f"서비스 원가가 {r['cost']-prev['cost']:,}원 증가했습니다. 통화량과 음성 단가를 대조하세요.")
        if topic=='keep' and r['churn'] is not None:details.insert(0,f"월 이탈률 {r['churn']}%")
        if topic=='convert' and r['conversion'] is not None:details.insert(0,f"월 전환율 {r['conversion']}%")
        if not options:options.append('고객별 손익에서 원가가 매출보다 큰 요금제부터 확인하세요.')
        details[:0]=options[1:]
        return result(options[0])
    text=f"매출 {r['sales']:,}원, 영업이익 {net(r):,}원입니다."
    if not prev or not prev['total']:return result(text+' 비교할 전월 기록이 없습니다.')
    if g and ((r['month'] in spend)!=(prev['month'] in spend)):
        text+=' 한 달은 계획 광고비를 사용해 이익 차이는 추정치입니다.'
    ds=r['sales']-prev['sales']
    dp=net(r)-net(prev)
    parts=movements[selected].copy()
    if topic!='sales':
        parts.update(cost=prev['cost']-r['cost'],ads=ad(prev)-ad(r))
    ranked=sorted(((LABELS[k],n) for k,n in parts.items() if n),key=lambda x:-abs(x[1]))
    details[:0]=[f"{prev['month']} 대비 · 매출 {ds:+,}원 / 영업이익 {dp:+,}원",
                 f"유료 {prev['paid']} → {r['paid']}곳 · 서비스 원가 {r['cost']:,}원 · 전월 추정 {prev['estimates']}곳"]
    if ranked:
        details.insert(1,'변동 기여액 · '+' / '.join(f'{k} {n:+,}원' for k,n in ranked))
        delta=ds if topic=='sales' else dp
        if topic=='both':
            text+=f" 매출은 전월 대비 {ds:+,}원입니다."
        if not delta:
            return result(text+' 반대 방향의 변동이 상쇄되어 순변동은 0원입니다.')
        driver=next(((k,n) for k,n in ranked if n*delta>0),ranked[0])
        metric='매출' if topic=='sales' else '영업이익'
        text+=f" 전월보다 {metric}이 {abs(delta):,}원 {'늘었습니다' if delta>0 else '줄었습니다'}. 가장 큰 요인은 {driver[0]}({driver[1]:+,}원)입니다."
        if driver[0]==LABELS['lost']:text+=' 이탈 고객의 최근 미해결 문의부터 확인하세요.'
        elif driver[0]==LABELS['cost'] and delta<0:text+=' 통화 시간과 음성 처리 단가를 대조하세요.'
    else:text+=' 전월과 차이가 없습니다.'
    return result(text)


def ask(portal,data):
    context=data.get('context',{})
    q=data.get('question')
    if not isinstance(q,str) or not q.strip() or len(q)>300 or not isinstance(context,dict):
        raise HTTPException(422,'질문을 300자 이내로 입력하세요.')
    prior=context.get('topic')
    cpa=data.get('cpa')
    if cpa is not None and (type(cpa) is not int or not 0<cpa<=999999999):
        raise HTTPException(422,'획득 단가를 원 단위로 입력하세요.')
    q=re.sub(r'\s','',q)
    if context.get('budget') and re.search('그광고비|아까금액|그예산|아까광고|아까그금액',q):
        prior='ads'
    if re.search('예측오차|예상이탈률|이탈률.*(?:예상|예측|얼마나줄)|매출.*얼마나회복|개선업무|개선작업|실행한업무|실행성과|남은업무|매출회복|이탈(?:률)?(?:방지|개선).*(?:효과|방법|추천|우선|좋았)|(?:매출|이탈).*(?:좋았|방법추천)|효과가좋았던',q):
        from datetime import datetime
        from app.dashboard import studio_watch
        with portal.database() as db:
            db.execute('BEGIN IMMEDIATE')
            now=portal.now()
            studio_watch.view(db,'',now)
            return studio_watch.jobs.briefing(db,datetime.fromtimestamp(now,studio_watch.KST).date(),q)
    risk=context.get('risk')
    if re.search('광고(비)?(효율|낭비)|광고비가?새는',q):
        risk='ads'
    elif re.search('매출|이익|이탈|광고|전환|해지|원가',q) or not re.fullmatch(r'(그래서|그럼|그건|그거|이건|좀)?(왜|어떻게|근거|뭘|대책|개선|무슨|자세히).{0,12}[.?]?',q):
        risk=None
    if risk in ('sales','churn','ads'):
        from app.dashboard import studio_watch
        with portal.database() as db:
            db.execute('BEGIN IMMEDIATE')
            status=studio_watch.view(db,'',portal.now())
        item=next((i for i in status['items'] if i['kind']==risk),None)
        if item:
            advice={'sales':'결제 실패와 해지를 구분하고 기존 고객의 요금제 변경 기록을 대조하세요.',
                    'churn':'이탈 고객의 최근 문의와 응답 품질을 확인하고, 같은 불편을 겪는 고객에게 먼저 해결책을 안내하세요.',
                    'ads':'광고 채널마다 집행액을 유료 전환 수로 나눠 보세요. 전환이 늦은 고객을 반영한 뒤 목표 단가를 넘긴 채널부터 조정하세요.'}
            return dict(text=item['reason']+' '+(item['action'] if item.get('evidence') else advice[risk]),details=[status['checked']+' 점검',item['action']],
                        month=item['month'],context=dict(risk=risk,month=item['month']),
                        follow=['매출 변화 원인은?','이탈률은?','광고비 50만 원 더 쓰면?'])
        if risk=='ads':
            return dict(text='현재 광고 효율 경보가 없습니다. 집행액과 목표 획득 단가를 확인한 뒤 채널별 유료 전환 비용을 비교하세요.',
                        details=status['gaps'],month=status['checked'],context={},follow=['매출 변화 원인은?'])
    topic=intent(q,prior if isinstance(prior,str) else None,portal.speech)
    if topic not in INTENTS:
        raise HTTPException(422,'매출, 영업이익, 추가 광고비 또는 개선 방법을 질문해 주세요.')
    with portal.database() as db:
        db.execute('BEGIN')
        return answer(db,portal.now(),q,topic,context,cpa)


def transcribe(portal,data):
    try:
        pcm=base64.b64decode(data.get('pcm',''),validate=True)
    except (TypeError,ValueError):
        raise HTTPException(422,'녹음 형식을 확인하세요.')
    if not 6400<=len(pcm)<=384000 or len(pcm)%2:
        raise HTTPException(422,'0.2~12초 동안 말해 주세요.')
    with portal.engine():
        heard=portal.speech.listen(bytes(5120)+pcm,'경영')
    text=re.sub(r'영업\s*이익','영업이익',heard)
    text=re.sub(r'이탈(?:율|리(?=를|가|는))','이탈률',text)
    text=re.sub(r'전환(?:률|리(?=를|가|는))','전환율',text)
    text=re.sub(r'추천해조(?=[?.! ]*$)','추천해 줘',text)
    text=re.sub(r'이탈리(?=\s*(개선|감소|증가|하락|상승))','이탈률',text)
    text=re.sub(r'((?:매출\s*회복과|고객)\s*)이탈리아(?=\s*개선)',r'\1이탈률',text)
    text=re.sub(r'개선\s*업무에(?=\s*예측\s*오차)','개선 업무의',text)
    text=text.replace('이탈률를','이탈률을').replace('전환율를','전환율을')
    text=re.sub(r'광고\s*비','광고비',text)
    if not text:raise HTTPException(422,'질문을 다시 말씀해 주세요.')
    return dict(text=text,amount=amount(text))


def install(portal):
    @portal.app.post('/api/advisor/voice')
    def synthesize(request:Request,data:dict):
        portal.admin(request)
        text=portal.field(data,'text',220)
        try:
            line=advisor_speech.spoken(text)
        except ValueError:
            raise HTTPException(422,'읽을 수 있는 숫자 범위를 넘었습니다.')
        if len(line)>320:raise HTTPException(422,'문장을 짧게 나눠 주세요.')
        with portal.engine():
            return dict(audio=portal.speech.audio(line,'F1',1.08))

    @portal.app.post('/api/advisor')
    def advisor(request:Request,data:dict):
        portal.admin(request)
        return transcribe(portal,data) if 'pcm' in data else ask(portal,data)
