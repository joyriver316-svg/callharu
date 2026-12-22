"""Audit, grade and export the paired local synthetic speech evaluation."""
import csv,json,re,statistics as st,collections,math,hashlib,sys
from html import escape
from pathlib import Path
root=Path(__file__).resolve().parents[1]
run=root/'.home/run17'
out=root/'outputs/sector17'
out.mkdir(exist_ok=True,parents=True)
def read(p):return json.loads(p.read_text('utf8'))
def norm(s):return re.sub('[^가-힣a-z0-9]','',s.lower())
def distance(a,b):
    dp=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        prev=dp
        dp=[i]
        for j,y in enumerate(b,1):
            dp.append(min(prev[j]+1,dp[j-1]+1,prev[j-1]+(x!=y)))
    return dp[-1]
def csvout(name,rows):
    with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
def pct(n,d):return round(100*n/d,3) if d else None
def med(v):return round(st.median(v),2) if v else None
def display(v):return '—' if v==None else str(v)
def p95(v):return round(sorted(v)[math.ceil(.95*len(v))-1],2) if v else None
def row(mode,i):return read(run/f'{mode}-{i}.json')
def summarize_asr(rows,k):
    d=[distance(norm(x['question']),norm(x[k])) for x in rows]
    cer=pct(sum(d),sum(len(norm(x['question'])) for x in rows))
    return [d.count(0),pct(d.count(0),len(rows)),cer,round(100-cer,3)]
corpus=read(root/'tests/calls17.json')
q=[dict(x,sector=s) for s,g in corpus.items() for x in g]
keys={norm(x['question']) for x in q}
assert len(corpus)==8 and all(len(g)==64 for g in corpus.values()) and len(keys)==len(q)==512
for name,k in [('12/questions','질문'),('13/questions','평가 문장'),('14/questions','평가 문장'),('14/extra','질문'),('15/questions','평가 문장'),('16/questions','평가 문장')]:
    with (root/'outputs'/('sector'+name+'.csv')).open(encoding='utf-8-sig') as f:
        assert not keys.intersection(norm(r[k]) for r in csv.DictReader(f)),name
qualities=['일반 16kHz','전화 8kHz','전화 20dB','전화 12dB']
stages=['전','후']
pairs=[]
for i,x in enumerate(q):
    assert x['index']==i
    a,b=[row(v,i) for v in ['before','after']]
    assert all(a[k]==b[k]==x[k] for k in ('question','sector','kind','index','quality','missing'))
    assert a['expected']==b['expected']
    assert (run/f'input-{i}.pcm').stat().st_size<=384000
    new=row('new',i)
    b['sense']=new['sense']
    b['zip']=new['zip']
    assert b['alt']==new['alt'] and b['raw']==new['text']
    assert a['raw']==row('ref',i)['text']
    for r in [a,b]:
        r['rate']=x['rate']
        r['condition']=qualities[x['quality']]
        r['include']=max(a['ms'],b['ms'])<60000
        r['cpu_sum']=r['cpu']+r['asr_cpu']
        r['raw_edits']=distance(norm(x['question']),norm(r['raw']))
        r['edits']=distance(norm(x['question']),norm(r['heard']))
    pairs.append((a,b))
dropped=[a['index'] for a,b in pairs if not a['include']]
print('Timing exclusions',dropped)
sets=[('전체',pairs)]
for k,values in [('sector',corpus),('condition',qualities),('kind',['1항목','2항목','3항목','혼합','미등록'])]:
    for value in values:sets.append((value,[p for p in pairs if p[0][k]==value]))
sets.append(('복합 합계',[p for p in pairs if p[0]['kind'] in ('2항목','3항목','혼합')]))
head=['그룹','버전','표본','완전정답','부분','미답변','오답','정확도 %','오답률 %','보정 일치','보정 일치율 %','보정 CER %','보정 글자 정확도 %','인식 일치','인식 일치율 %','인식 CER %','인식 글자 정확도 %','LLM 사용','LLM 비율 %','총 호출','속도 표본','첫 재생 ms','P95 ms','발화 중 처리 가정 ms','인식 ms','검색 ms','합성·조회 ms','전달 ms','캐시 사용','CPU 초','인식 최대 MiB','답변 최대 MiB']
def metrics(label,group,idx):
    rows=[p[idx] for p in group]
    n=len(rows)
    g=collections.Counter(r['grade'] for r in rows)
    calls=sum(r['calls']>0 for r in rows)
    valid=[r for r in rows if r['include']]
    def vals(k):return [r[k] for r in valid]
    return [label,stages[idx],n,g['정확'],g['부분'],g['미답변'],g['오답'],pct(g['정확'],n),pct(g['오답'],n),*summarize_asr(rows,'heard'),*summarize_asr(rows,'raw'),calls,pct(calls,n),sum(r['calls'] for r in rows),len(valid),med(vals('ms')),p95(vals('ms')),*[med(vals(k)) for k in ['overlap','stt','search','tts','play']],sum(r['cache'] for r in rows),round(sum(r['cpu_sum'] for r in rows)/1000,2),round(max(r['asr_peak'] for r in rows),2),round(max(r['peak'] for r in rows),2)]
stats=[[metrics(l,g,i) for i in range(2)] for l,g in sets]
csvout('summary',[head]+[x for group in stats for x in group])
print('전체',stats[0])
for a,b in stats[1:9]:print(a[0],a[7],b[7],a[6],b[6],a[10],b[10],a[21],b[21])
print('복합',stats[-1][0][:10],stats[-1][1][:10])
fields=['raw','alt','heard','grade','answer','source','calls','stt','search','tts','play','ms','overlap','cache','cpu_sum','asr_peak','peak']
names=['인식 원문','대체 모델','보정 결과','판정','답변','근거','모델 호출','인식 ms','검색 ms','합성·조회 ms','전달 ms','첫 재생 ms','겹침 추정 ms','캐시','CPU ms','인식 최대 MiB','답변 최대 MiB']
detail=[['ID','업종','유형','음질','속도 조절','질문','기대 답변','미등록 포함','속도 포함']+[stage+' '+s for stage in stages for s in names]]
for a,b in pairs:
    detail.append([a['index'],a['sector'],a['kind'],a['condition'],a['rate'],a['question'],' '.join(a['expected']),a['missing'],a['include']]+[round(r[k],3) if type(r[k])==float else r[k] for r in (a,b) for k in fields])
csvout('questions',detail)
csvout('errors',[detail[0]]+[r for r,p in zip(detail[1:],pairs) if p[1]['grade']!='정확'])
csvout('regression',[detail[0]]+[r for r,p in zip(detail[1:],pairs) if p[0]['grade']=='정확' and p[1]['grade']!='정확'])
def diff(g):return sum(a['grade']=='정확' and b['grade']!='정확' for a,b in g)
print('악화',diff(pairs),'개선',sum(a['grade']!='정확' and b['grade']=='정확' for a,b in pairs))
asr=[['인식 방식','문장 일치','일치율 %','CER %','글자 정확도 %','인식 중앙값 ms']]
for name,i,key,k in [('기존 Zipformer 검증',0,'raw','stt'),('업종 용어 Zipformer',1,'raw','zip'),('SenseVoice',1,'alt','sense'),('기존 보정',0,'heard','stt'),('후보 선택 및 보정',1,'heard','stt')]:
    asr.append([name,*summarize_asr([p[i] for p in pairs],key),med([p[i][k] for p in pairs if p[i]['include']])])
csvout('recognition',asr)
print('ASR',asr)
latency=[['그룹','표본','전 ms','후 ms','전 P95','후 P95','전 1.5초 이내','후 1.5초 이내','후 겹침 추정 ms']]
valid=[p for p in pairs if p[0]['include']]
matched=[p for p in valid if all(r['grade']=='정확' for r in p)]
for label,g in [('전체',valid),('양쪽 정답',matched),('양쪽 정답·양쪽 즉시 합성',[p for p in matched if not any(r['cache'] for r in p)]),('양쪽 정답·양쪽 캐시',[p for p in matched if all(r['cache'] for r in p)])]:
    ts=[[p[i]['ms'] for p in g] for i in (0,1)]
    latency.append([label,len(g),*map(med,ts),*map(p95,ts),*[sum(v<=1500 for v in s) for s in ts],med([b['overlap'] for a,b in g])])
csvout('latency',latency)
print(latency)
def table(rows):
    def cells(row,tag):
        return '<tr>'+''.join(f'<{tag}>{escape(display(x))}</{tag}>' for x in row)+'</tr>'
    return '<div class="wrap"><table><thead>'+cells(rows[0],'th')+'</thead><tbody>'+''.join(cells(r,'td') for r in rows[1:])+'</tbody></table></div>'
def delta(a,b,unit=''):
    return f'{a}{unit} → {b}{unit}'
def panel(title,value):
    return f'<article><small>{title}</small><strong>{value}</strong></article>'
a,b=stats[0]
page="""<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Answerly · 17단계 음성 검증</title><style>
body{background:#f1f5fb;color:#162b49;font:14px/1.7 'Malgun Gothic',sans-serif;margin:auto;padding:3vw;max-width:1230px}
h1{font-size:clamp(23px,3vw,35px);margin:3px 0}h2{font-size:20px;margin:28px 0 8px}
b,a,strong{color:#224fc6}a{margin-right:14px}article,.wrap,details{background:white;border:1px solid #dce5f4;border-radius:13px}article,details{padding:15px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(237px,1fr));gap:10px}
small{color:#466087;font-size:13px}strong{display:block;font-size:20px}.wrap{overflow:auto}table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}th,td{padding:8px 12px;border-bottom:1px solid #edf1fb}th,tr:hover{background:#eaf0ff}td:first-child,th:first-child{text-align:left;padding-left:16px}td:nth-child(4){color:#1c52ca;font-weight:bold}button,input,select{font:inherit;background:white;border:1px solid #c8d6ec;border-radius:8px;color:inherit;padding:6px;margin:4px 3px}summary,button{cursor:pointer}details{margin-top:6px}p{color:#415879}summary{font-weight:bold}label{display:inline-block}
</style><b>ANSWERLY　/　LOCAL　17</b><h1>8개 업종 음성 상담 비교</h1>
<p>업종별 64건씩 합성 음성 512건을 두 버전에서 평가했습니다. 수치는 적용 전 → 적용 후 순서입니다.</p><main>"""
page+=panel('보정 후 문장 완전 일치율',delta(a[10],b[10],'%'))+panel('답변 정확도',delta(a[7],b[7],'%'))+panel('오답률',delta(a[8],b[8],'%'))+panel('첫 재생 중앙값 · 단계 합산',delta(round(a[21]),round(b[21]),'ms'))+'</main>'
page+='<h2>음성 인식기 비교</h2>'+table(asr)
page+='<p>문장 일치율은 공백과 문장부호를 제외한 문장이 완전히 같은 비율입니다. CER은 전체 글자 수에 대한 삽입·삭제·교체 수의 비율이며 작을수록 좋습니다. 글자 정확도는 100%에서 CER을 뺀 값입니다. 기존 인식 시간은 재확인을 포함합니다. 업종 용어를 적용한 Zipformer와 SenseVoice는 개별 인식 시간입니다.</p>'
def concise(groups):
    rows=[['그룹','건수','전 정답률 %','후 정답률 %','오답 건수','전 문장 일치 %','후 문장 일치 %','전 ms','후 ms','전후 LLM 건수']]
    for x,y in groups:
        rows.append([x[0],x[2],x[7],y[7],delta(x[6],y[6]),x[10],y[10],x[21],y[21],delta(x[17],y[17])])
    return table(rows)
page+='<h2>업종별 결과</h2>'+concise(stats[:9])+'<h2>음질과 질문 유형</h2>'+concise(stats[9:])
page+='<h2>답변 판정 변화</h2>'
grades=['정확','부분','미답변','오답']
page+=table([['전 ↓ / 후 →']+grades, *[[g]+[sum(x['grade']==g and y['grade']==h for x,y in pairs) for h in grades] for g in grades]])
page+='<p>등록된 기대 답변이 모두 있고 미등록 질문을 올바르게 보류하면 정답입니다. 일부만 답하면 부분 답변, 필요한 답을 보류하거나 재질문하면 미답변입니다. 무관한 등록 답을 포함하거나 근거 없이 단정하면 오답으로 계산했습니다. 문구 기반 자동 채점이므로 표현이 달라진 사례는 원문과 함께 검토하세요.</p>'
page+='<h2>최초 음성 재생 시간</h2>'+table(latency)
page+=f'<p>인식 시간과 답변 검색, 첫 음성 합성 또는 조회, Chromium 재생 시작까지의 시간을 단계별로 측정해 더했습니다. 마이크 입력 길이와 전화망 지연은 제외했습니다. 겹침 추정은 말하는 동안 중간 인식을 끝낸다고 가정해 마지막 처리 구간부터 계산했습니다. PC 중단으로 60초를 넘긴 문항은 양쪽 속도에서만 제외했습니다. 제외 ID는 {", ".join(map(str,dropped))}입니다.</p>'
inds=[1,3,4,5,6,18,19,20,24,25,26,27,28]
page+=table([[r[i] for i in inds] for r in [head,a,b]])
page+='<h2>자원 사용량</h2>'+table([[r[i] for i in (1,29,30,31)] for r in [head,a,b]])
page+='<p>CPU는 인식과 응답 처리 프로세스의 문항별 CPU 시간을 합산했습니다. 두 프로세스의 최고 메모리는 따로 표시했습니다. 브라우저와 원격 음성 합성 및 언어 모델 서버의 자원은 제외했습니다. LLM 비율은 한 번 이상 언어 모델을 호출한 문항의 비율입니다.</p>'
page+='''<h2>측정 조건과 한계</h2><article>직접 작성한 문장과 그 조합으로 업종마다 단일 18건, 미등록 4건, 두 항목 24건, 세 항목 10건, 등록·미등록 혼합 8건을 만들었습니다. 12~16단계 평가 문구와 중복을 제외했습니다. 실제 고객 데이터와 별개인 임시 가게에 업종별 샘플 3종을 등록했습니다. 병원 가격은 평가용 가상 금액입니다.<br>
모델별 인식 결과를 확인한 뒤 글자 오류율이 낮은 SenseVoice를 최종 후보로 우선 적용했습니다. 같은 512건으로 선택과 평가를 진행했기 때문에 독립된 일반화 성능으로 볼 수 없습니다.<br>Windows 한국어 Heami 음성을 네 가지 속도로 생성하고 일반 음질과 8kHz μ-law 전화 음질, 20dB 및 12dB 잡음 조건을 사용했습니다. 음질별로 문항이 다르므로 그룹 간 점수 차이를 잡음 효과로 단정할 수 없습니다. 실제 통화, 다양한 화자, 지역별 억양은 별도 검증이 필요합니다.<br>
서버가 일부 요청을 거절해 기존 Zipformer의 인식 설정과 검증 절차를 로컬에서 재현했습니다. 실제 서버의 응답 시간과 달라질 수 있습니다. 두 음성 인식 작업은 일부 동시에 실행했고 첫 재생은 별도 단계에서 재구성했습니다. 앱의 음성 합성은 기존 SSH 연결을 사용했습니다. 중단 후 완료된 문항은 유지하고 나머지를 이어서 측정했습니다. 캐시와 모델 재시작, PC 부하가 속도에 영향을 줍니다.</article>
<h2>오답 검토와 기존 기능 확인</h2>
<p>유아 의자 색상을 물었을 때 수량을 안내했고, 화장실 콘센트 유무를 물었을 때 위치를 안내한 사례가 있습니다. 인식 과정에서 핵심 단어가 사라지거나, 질문의 대상만 일치해도 다른 속성의 답변이 선택되는지 확인해야 합니다. 다음 검증에서는 색상·수량·위치·시설 유무를 구분하고, 등록 근거가 부족한 항목만 재질문하는 방식을 권합니다.</p>
<p>별도 회귀 검사에서 16단계 텍스트 질문 4,096건의 적용 전후 답변과 판정이 모두 동일했습니다. 이 검사는 음성 인식 과정을 포함하지 않습니다.</p><h2>다른 합성 음성 교차 확인</h2><p>신규 평가와 분리해 이전 3개 합성 목소리의 32건을 확인했습니다. 글자 오류율은 기존 서버 인식 9.57%, 업종 용어 Zipformer 10.00%, SenseVoice 3.70%였습니다. 문장 일치는 각각 11건, 13건, 19건입니다. <a href="crossvoice.csv">음성별 결과</a></p><h2>자료 내려받기</h2><a href="summary.csv">전체 지표</a><a href="questions.csv">512건 원문과 답변</a><a href="recognition.csv">음성 인식</a><a href="latency.csv">첫 재생</a><a href="errors.csv">검토 대상</a><a href="regression.csv">기존 정답 변화</a>
<h2>문항별 비교</h2>
<input id="query" placeholder="질문 또는 답변 검색" aria-label="검색"><select aria-label="업종"></select><select aria-label="음질"></select><select aria-label="적용 후 판정"></select><label><input id="loss" type="checkbox">기존 정답 중 악화</label>　<b id="n"></b><section></section><button>더 보기</button><script>
const pairs=DATA17, boxes=[...document.querySelectorAll('select')],field=document.querySelector('#query'),area=document.querySelector('section'),btn=document.querySelector('button'),loss=document.querySelector('#loss')
let filtered,index
function next(){
 for(const [x,y] of filtered.slice(index,index+30)){
 const el=document.createElement('details')
 const add=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;el.append(e)}
 add('summary',x.index+' · '+x.sector+' · '+x.condition+'　'+x.grade+' → '+y.grade+'　'+x.question)
 add('p','기대　'+x.expected.join(' ')+(x.missing?' (미등록 조건 확인 필요)':''))
 add('p','기존 인식　'+x.raw)
 add('p','업종 용어 인식　'+y.raw)
 add('p','SenseVoice　'+y.alt)
 for(const r of [x,y]){
 add('b',(r===x?'전':'후')+' · '+r.grade+' · '+(r.include?Math.round(r.ms)+'ms':'시간 제외')+'　'+r.heard)
 add('p',r.answer)
 }
 area.append(el)
 }
 index+=30;btn.hidden=index>=filtered.length
}
const keys=['sector','condition','grade']
function update(){
 filtered=pairs.filter(([x,y])=>(!loss.checked||(x.grade==='정확'&&y.grade!=='정확'))&&boxes.every((s,i)=>!s.value||s.value===y[keys[i]])&&[x.question,x.answer,y.answer,x.raw,y.raw,y.alt].some(k=>k.includes(field.value.trim())))
 document.querySelector('#n').textContent=filtered.length+'건'
 index=0;area.replaceChildren();next()
}
boxes.forEach((s,i)=>{s.add(new Option(['모든 업종','모든 음질','모든 판정'][i],''));for(const t of new Set(pairs.map(p=>p[1][keys[i]])))s.add(new Option(t,t));s.onchange=update})
loss.onchange=update;field.oninput=update;btn.onclick=next;update()
</script></html>'''.replace('DATA17',json.dumps(pairs,ensure_ascii=False).replace('<',r'\u003c'))
(out/'report.html').write_text(page,'utf8')
