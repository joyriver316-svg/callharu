"""Export paired local benchmarks. Evaluator labels are frozen before execution."""
from pathlib import Path
import math,statistics as st,collections,csv,json
from html import escape as esc
root=Path(__file__).resolve().parents[1]
out=root/'outputs'/'sector16'
out.mkdir(parents=True,exist_ok=True)
def load(name):
    return json.loads((root/'.home/run16'/f'{name}.json').read_text('utf8'))
def export(name,rows):
    with (out/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
        csv.writer(f).writerows(rows)
def rnd(seq):
    return [round(v,3) if isinstance(v,float) else v for v in seq]
def pct(v):return f'{v:.2f}%'
def p95(seq):return sorted(seq)[math.ceil(.95*len(seq))-1]

def extract(source):
    a,b=([r for r in source['rows'] if r['rep']==i] for i in (0,1))
    assert len(a)==len(b)==4096
    for x,y in zip(a,b):
        assert (x['question'],x['history'],x['sector'])==(y['question'],y['history'],y['sector'])
        x.update(repeat=y['ms'],second=y['calls'],cpu2=y['cpu'],peak=max(x['peak'],y['peak']),changed=y['answer']!=x['answer'])
    return a
def metrics(rows):
    n=len(rows)
    c=collections.Counter(x['grade'] for x in rows)
    calls=sum(x['calls']>0 for x in rows)
    t=[x['ms'] for x in rows]
    repeat=[x['repeat'] for x in rows]
    return rnd([n,c['정확'],c['부분'],c['미답변'],c['오답'],100*c['정확']/n,100*c['오답']/n,
        st.median(t),st.mean(t),p95(t),max(t),st.median(repeat),calls,100*calls/n,sum(x['calls'] for x in rows),
        sum(x['second'] for x in rows),sum(x['cpu'] for x in rows),sum(x['cpu2'] for x in rows),max(x['peak'] for x in rows),
        sum(x['changed'] for x in rows),sum(x['model_ms'] for x in rows)])
before,after=load('before'),load('after')
A,B=map(extract,(before,after))
sectors=list(dict.fromkeys(x['sector'] for x in A))
kinds=list(dict.fromkeys(x['kind'] for x in A))
def subset(rows,k,v):
    return [x for x in rows if x[k]==v]
assert all(len(subset(A,'sector',s))==512 for s in sectors)
assert len(set((x['sector'],x['question'],tuple(x['history'])) for x in A))==4096
summary=[['구분','측정','질문','정확','부분','미답변','오답','정확률 %','오답률 %','첫 중앙값 ms','첫 평균 ms','첫 P95 ms','첫 최대 ms','반복 중앙값 ms','모델 사용 문항','모델 사용률 %','모델 호출','반복 모델 호출','첫 CPU ms','반복 CPU ms','최고 메모리 MiB','반복 응답 변경','모델 대기 합계 ms']]
sectorsummary=[]
typesummary=[]
def compare(label,a,b):
    x,y=metrics(a),metrics(b)
    summary.extend([[label,'전',*x],[label,'후',*y]])
    return [label,x[0],pct(x[5]),pct(y[5]),str(x[4])+' → '+str(y[4]),y[2],y[3],x[7],y[7],str(x[12])+' → '+str(y[12])]
overall=compare('전체',A,B)
for s in sectors:sectorsummary.append(compare(s,subset(A,'sector',s),subset(B,'sector',s)))
for k in kinds:typesummary.append(compare(k,subset(A,'kind',k),subset(B,'kind',k)))
def multi(rows):return [x for x in rows if x['kind'] in ('3항목','4항목','5항목')]
typesummary.append(compare('3~5항목 합계',multi(A),multi(B)))
export('summary',summary)
fields=['grade','answer','source','ms','repeat','calls','second','model_ms','cpu','rss']
detail=[['업종','유형','앞 대화','평가 문장','기대 답변','미등록 항목 포함']+[v+' '+s for v in ('전','후') for s in ('판정','답변','근거','첫 ms','반복 ms','모델 호출','반복 호출','모델 대기 ms','CPU ms','메모리 MiB')]]
for x,y in zip(A,B):
    for key in ('sector','kind','history','question','expected','missing'):assert x[key]==y[key],key
    detail.append([x['sector'],x['kind'],' → '.join(x['history']),x['question'],' '.join(x['expected']),x['missing']]+rnd([r[k] for r in (x,y) for k in fields]))
export('questions',detail)
print('전체',metrics(A),metrics(B))
for row in sectorsummary+typesummary:print(*row)
import re
conditions=['일반 16kHz','전화 8kHz','전화 + 잡음 16dB','복합 전화 + 잡음 22dB']
def norm(text):return re.sub('[^가-힣a-z0-9]','',text.lower())
def edits(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        prev=row
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(prev[j]+1,row[-1]+1,prev[j-1]+(x!=y)))
    return row[-1]
baseline=json.loads((root/'.home/run16/heard-before.json').read_text('utf8'))
for i,r in enumerate(before['audio']):
    r['heard']=baseline[i]
def score(rows,field):
    dist=[edits(norm(r['question']),norm(r[field])) for r in rows]
    return [dist.count(0),pct(100*dist.count(0)/len(rows)),pct(100*sum(dist)/sum(len(norm(r['question'])) for r in rows))]
asr=[['그룹','측정','표본','원문 일치','원문 일치율','원문 CER','보정 일치','보정 일치율','보정 CER','답변 정확','부분','미답변','오답','모델 호출','첫 재생 중앙값 ms']]
for title in ['전체',*sectors,*conditions]:
    for name,d in [('전',before),('후',after)]:
        rows=[r for i,r in enumerate(d['audio']) if title in ('전체',r['sector'],conditions[i%4])]
        c=collections.Counter(r['grade'] for r in rows)
        asr.append([title,name,len(rows),*score(rows,'raw'),*score(rows,'heard'),c['정확'],c['부분'],c['미답변'],c['오답'],sum(r['calls'] for r in rows),round(st.median(r['ms'] for r in rows))])
export('recognition',asr)
print('ASR',asr[1:3])
def voice_stats(rows):
    t=[r['ms'] for r in rows if r['ms'] is not None]
    return rnd([len(t),sum(r['grade']=='정확' for r in rows),sum(r['grade']=='오답' for r in rows),
                st.median(t),st.mean(t),p95(t),sum(ms<=1500 for ms in t),sum(bool(r.get('cache')) for r in rows)])
def voice_details():
    details=[['측정','업종','음질','유형','질문','원문 인식','보정 결과','인식 경고','판정','답변','첫 재생 ms','인식 ms','검색 ms','합성 또는 조회 ms','재생 전달 ms','캐시','모델 호출']]
    warm=[['측정','업종','완료','계획','준비 ms','WAV MiB']]
    scores=[]
    for v,d in [('전',before),('후',after)]:
        rows=d['audio']
        assert len(rows)==32
        for i,r in enumerate(rows):
            details.append(rnd([v,r['sector'],conditions[i%4],r['kind'],r['question'],*[r.get(k,'') for k in ('raw','heard','warning','grade','answer','ms','stt','search','tts','play','cache','calls')]]))
        warm.extend([v,z['sector'],z['ready'],z['total'],round(z['ms'],1),round(z['bytes']/1048576,3)] for z in d['prep'])
        scores.append([v,*voice_stats(rows),round(sum(z['ms'] for z in d['prep'])/1000,2),round(sum(z['bytes'] for z in d['prep'])/1048576,2)])
    export('voice',details)
    export('warmup',warm)
    return scores
scores=voice_details()
print('음성',scores)
pairs=list(zip(before['audio'],after['audio']))
assert all(x['question']==y['question'] and x['sector']==y['sector'] for x,y in pairs)
matched=[pair for pair in pairs if all(r['grade']=='정확' for r in pair)]
print('양쪽 정답',len(matched),[round(st.median(pair[i]['ms'] for pair in matched)) for i in range(2)])
for j in range(4):
    print('음성 세부',j,voice_stats(before['audio'][j::4]),voice_stats(after['audio'][j::4]))

def table(head,rows):
    def tr(tag,seq):
        return '<tr>'+''.join(f'<{tag}>{esc(str(v))}</{tag}>' for v in seq)+'</tr>'
    return '<div class="wrap"><table><thead>'+tr('th',head)+'</thead><tbody>'+''.join(tr('td',r) for r in rows)+'</tbody></table></div>'
def panel(title,values,unit):
    return f'<article>{title}<strong>{values[0]} → {values[1]}{unit}</strong></article>'
m=[metrics(A),metrics(B)]
head=['구분','건수','정확률 전','정확률 후','오답 건수 전 → 후','부분 후','미답변 후','첫 ms 전','첫 ms 후','모델 사용 건수 전 → 후']
page="""<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Callharu · 16단계 검증</title>
<style>
body{background:#f3f6fb;color:#192e50;font:14px/1.65 'Malgun Gothic',sans-serif;margin:auto;padding:3vw;max-width:1200px}h1{font-size:clamp(23px,3vw,34px);margin:4px 0}h2{font-size:19px;margin:25px 0 9px}b,a,strong{color:#224ccd}a{margin-right:15px}article,.wrap,details{background:white;border:1px solid #dce5f4;border-radius:13px}article,details{padding:14px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}strong{display:block;font-size:21px}.wrap{overflow:auto}table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}th,td{padding:8px;border-bottom:1px solid #edf1fb}th,tr:hover{background:#eaf0ff}td:first-child,th:first-child{text-align:left;padding-left:16px}td:nth-child(4){color:#1c52ca;font-weight:bold}button,input,select{font:inherit;background:white;border:1px solid #c8d6ec;border-radius:8px;color:inherit;padding:6px;margin:4px 3px}summary,button{cursor:pointer}details{margin-top:6px}p{color:#425777}summary{font-weight:bold}
</style><b>CALLHARU　 /　 LOCAL　 16</b><h1>16단계 · 8개 업종 전화 상담 전후 비교</h1>
<p>업종마다 512건씩 동일한 4,096건을 두 버전에서 평가했습니다. 수치는 적용 전 → 적용 후 순서입니다.</p><main>"""
for title,i,unit in [('전체 정확률',5,'%'),('오답률',6,'%'),('언어 모델 사용률',13,'%')]:
    page+=panel(title,[round(v[i],2) for v in m],unit)
page+=panel('최초 음성 재생 중앙값',[round(v[4]) for v in scores],' ms')+'</main>'
page+='<h2>업종별 결과</h2>'+table(head,[overall]+sectorsummary)+'<h2>질문 유형별 결과</h2>'+table(head,typesummary)
page+='<p>첫 응답은 텍스트 처리 시간 중앙값입니다. 3~5항목 합계는 등록된 항목끼리 조합한 경우입니다. 미등록 항목이 섞인 질문은 별도 분류했습니다.</p>'
page+='<h2>처리 속도와 자원 사용량</h2>'+table(['측정','정확','부분','미답변','오답','평균 ms','P95 ms','반복 중앙값 ms','모델 호출','반복 호출','첫 CPU 초','반복 CPU 초','최고 MiB'],[[v,*z[1:5],z[8],z[9],z[11],*z[14:16],round(z[16]/1000,2),round(z[17]/1000,2),z[18]] for v,z in zip(['전','후'],m)])
page+='<p>모델 사용률은 첫 질문 중 모델을 한 번 이상 호출한 비율입니다. CPU는 질문 처리 구간의 프로세스 시간 합계이며 메모리는 텍스트 평가 중 로컬 Python 프로세스의 최대 작업 집합입니다. 브라우저와 외부 모델 서버는 제외했습니다.</p>'
page+='<h2>최초 음성 재생</h2>'+table(['측정','재생','정확','오답','중앙값 ms','평균 ms','P95 ms','1.5초 이내','캐시 사용','사전 준비 초','WAV MiB'],scores)
page+=f'<p>양쪽 모두 정확한 {len(matched)}건의 재생 중앙값은 '+ ' → '.join(str(round(st.median(pair[i]["ms"] for pair in matched))) for i in range(2))+' ms입니다. 사전 준비 시간과 음성 저장량은 8개 업종 합계입니다.</p>'
page+='<h2>음성 인식과 답변 정확도</h2><p>각 업종의 새 질문 중 4건씩 32건을 합성해 두 버전에서 같은 파일을 재생했습니다. 원문 일치율은 음성 인식기가 반환한 문장이 질문과 완전히 일치한 비율입니다. 보정 일치율은 상담 검색에 전달하는 문장으로 계산했습니다. 띄어쓰기와 문장부호는 제외했습니다. CER은 글자 삽입·삭제·교체 횟수를 전체 원문 글자 수로 나눈 값입니다. 말투 표준화도 글자 차이로 계산합니다.</p>'
page+=table([asr[0][i] for i in (0,1,2,4,5,7,8,9,11,12,14)],[[row[i] for i in (0,1,2,4,5,7,8,9,11,12,14)] for row in asr[1:]])
page+='<p>업종별 일반 음질 F2, 전화 음질 M1, 잡음 전화 F1, 복합 질문 M1입니다. 8kHz μ-law 변환과 고정된 난수로 만든 잡음을 사용했습니다. 질문과 목소리도 달라 음질만의 효과로 해석하기 어렵습니다. 음성 사전 준비를 실행하지 않은 별도 계정에서 음성 파일 전달부터 인식, 검색, 첫 구간 합성, Chromium 재생 시작까지 측정했습니다. 실제 전화망과 고객의 발화 시간은 제외했습니다.</p>'
page+='<h2>같은 질문의 재생 시간</h2>'
def comparison(name,group):
    numbers=[[pair[i]['ms'] for pair in group] for i in (0,1)]
    return [name,len(group),*[round(st.median(vals)) if vals else '–' for vals in numbers],*[sum(v<=1500 for v in vals) for vals in numbers]]
timed=[pair for pair in pairs if all(r['ms'] is not None for r in pair)]
cold=[pair for pair in matched if not any(r.get('cache') for r in pair)]
hot=[pair for pair in matched if all(r.get('cache') for r in pair)]
new_cache=[pair for pair in matched if not pair[0].get('cache') and pair[1].get('cache')]
audio_groups=[['그룹','건수','전 중앙값 ms','후 중앙값 ms','전 1.5초 이내','후 1.5초 이내'],
    comparison('전부',timed),comparison('전후 모두 정답',matched),comparison('모두 정답 · 양쪽 모두 캐시',hot),
    comparison('모두 정답 · 새로 캐시',new_cache),comparison('모두 정답 · 양쪽 모두 즉시 합성',cold)]
export('voice_groups',audio_groups)
print(audio_groups)
page+=table(audio_groups[0],audio_groups[1:])+'<p>전체에는 다시 말해 달라는 응답도 포함됩니다. 정확한 답을 얼마나 일찍 들을 수 있는지는 전후 모두 정답인 그룹에서 확인하세요. 사전 준비 비용은 첫 재생 시간과 분리했습니다.</p>'
page+='<h2>음성 인식과 답변 확인</h2>'
for pre,post in pairs:
    if post['grade']=='정확': continue
    page+=f"<article><b>{esc(post['sector'])}　{esc(post['grade'])}</b>　{esc(post['question'])}<p>인식　{esc(post.get('heard',''))}</p>응답　{esc(post.get('answer',''))}</article>"
by_sector=[['업종','전 중앙값 ms','후 중앙값 ms','전 정확 건수','후 정확 건수','전 1.5초 이내','후 1.5초 이내','전 캐시','후 캐시']]
for s in sectors:
    old,new=(voice_stats(subset(d['audio'],'sector',s)) for d in (before,after))
    by_sector.append([s,old[3],new[3],old[1],new[1],old[6],new[6],old[7],new[7]])
export('voice_sectors',by_sector)
page+='<h2>업종별 최초 재생</h2><p>업종별 4건이므로 개별 업종의 일반적인 속도를 추정하기에는 표본이 작습니다.</p>'+table(by_sector[0],by_sector[1:])
page+='<h2>전후 판정 변화</h2>'
grades=['정확','부분','미답변','오답']
page+=table(['전 ↓ / 후 →']+grades,[[g]+[sum(a['grade']==g and b['grade']==h for a,b in zip(A,B)) for h in grades] for g in grades])
page+='<h2>업종별 자원과 오답률</h2>'
def workload(x):
    return [pct(x[6]),pct(x[13]),round(x[16]/1000,2),round(x[18],1)]
page+=table(['업종','전 오답률','전 모델','전 CPU 초','전 최고 MiB','후 오답률','후 모델','후 CPU 초','후 최고 MiB'],
    [[s,*workload(metrics(subset(A,'sector',s))),*workload(metrics(subset(B,'sector',s)))] for s in sectors])
page+='<p>업종별 최고 메모리는 같은 프로세스가 순서대로 업종을 처리하면서 기록한 누적 최고치입니다. 업종별 독립 메모리 소요량은 아닙니다.</p>'
from regression16 import changes
lost=changes(A,B,'regression16.csv')
page+=f'<p>기존 정답 중 {len(lost)}건의 판정이 나빠졌습니다. 아래 질문 검색에서 해당 사례만 볼 수 있습니다.</p>'
prior=[extract(load(v+'-prior')) for v in ('before','after')]
prev=[metrics(rows) for rows in prior]
lost_old=changes(*prior,'regression15.csv')
page+='<h2>기존 문항 재검증</h2><p>15단계 본시험 4,096건을 모델 없이 두 버전으로 다시 평가했습니다. 이 문항은 개발 중 확인한 사례이므로 새 평가 점수에는 합산하지 않았습니다.</p>'
page+=table(['버전','정확','부분','미답변','오답','정확률','오답률'],[[v,*r[1:5],pct(r[5]),pct(r[6])] for v,r in zip(['전','후'],prev)])
page+=f'<p>기존 정답 중 판정이 나빠진 사례는 {len(lost_old)}건입니다.</p>'
page+='<h2>답변을 점검할 사례</h2>'
for grade in ['오답','부분','미답변']:
    cases=[r for r in B if r['grade']==grade]
    if not cases:continue
    sample=min(cases,key=lambda r:len(r['question']))
    page+=f"<article><b>{esc(grade)} · {esc(sample['sector'])}</b>　{esc(sample['question'])}<p>답변　{esc(sample['answer'])}</p>기대　{esc(' '.join(sample['expected'])) or '해당 조건은 등록되지 않아 확인이 필요합니다.'}</article>"
page+="""
<h2>평가 기준</h2>
<p>8개 업종의 샘플 자료 3종을 임시 계정에 등록했습니다. 병원 가격은 평가용 임의 금액입니다. 직접 작성한 예시와 가격 질문, 정정 표현을 조합한 합성 질문이며 실제 통화 기록이 아닙니다. 공백과 기호를 제거한 문구 기준으로 12~15단계 평가와 중복을 제외했습니다. 같은 주제를 조합하므로 점수는 이 질문 구성에서의 성능입니다.</p>
<p>업종마다 단일 24건, 미등록 세부 조건 6건, 두 항목 100건, 세 항목 164건, 네 항목 72건, 다섯 항목 32건, 정정 54건, 혼합 60건입니다. 각 버전에서 무작위로 섞은 같은 순서로 처음과 반복 한 번씩 평가했습니다. 시간은 네트워크와 실행 환경에 따라 달라질 수 있습니다.</p>
<p>기대 문구를 모두 포함하고 미등록 여부에 맞게 확인을 요청하면 정확으로 판정합니다. 미등록 단독 문의의 적절한 보류도 정답에 포함합니다. 일부만 맞거나 확인 요청이 다르면 부분, 필요한 답 없이 판단을 보류하면 미답변, 무관한 등록 답변을 포함하거나 근거 없이 답하면 오답입니다. 문구 대조 방식으로 의미가 같은 다른 답을 놓칠 수 있습니다.</p>
<a href="summary.csv">종합 지표</a><a href="questions.csv">전체 질문</a><a href="voice.csv">음성 단계별 시간</a><a href="regression16.csv">기존 정답 변화</a><a href="recognition.csv">음성 인식 결과</a>
<h2>질문별 비교</h2>
<input placeholder="질문·답변 검색" aria-label="검색"><select aria-label="유형"></select><select aria-label="업종"></select><select aria-label="적용 후 판정"></select>　<b id=n></b>
<label><input type="checkbox" id="loss">정확에서 다른 판정으로 바뀐 문항만 보기</label><section></section><button>더 보기</button><script>
const rows=DATA14, boxes=[...document.querySelectorAll('select')], field=document.querySelector('input'), area=document.querySelector('section'), btn=document.querySelector('button')
let filtered,index
function next(){
 for(const row of filtered.slice(index,index+40)){
 const el=document.createElement('details')
 const add=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;el.append(e)}
 add('summary',row[0]+' · '+row[1]+'　'+row[6]+' → '+row[16]+'　'+row[3])
 if(row[2])add('p','이전 대화　'+row[2])
 add('b','기대 답변　'+row[4]+(row[5]?' (미등록 내용 확인 필요)':''))
 for(const i of [6,16])add('p',(i===6?'전':'후')+' · '+row[i]+' · '+row[i+3]+'ms　'+row[i+1])
 area.append(el)
 }
 index+=40;btn.hidden=index>=filtered.length
}
const keys=[1,0,16]
function update(){
 filtered=rows.filter(r=>(!document.querySelector('#loss').checked||(r[6]==='정확'&&r[16]!=='정확'))&&boxes.every((s,i)=>!s.value||s.value===r[keys[i]])&&[2,3,4,7,17].some(k=>r[k].includes(field.value.trim())))
 document.querySelector('#n').textContent=filtered.length+'건'
 index=0;area.replaceChildren();next()
}
boxes.forEach((s,i)=>{s.add(new Option(['모든 유형','모든 업종','모든 판정'][i],''));for(const t of new Set(rows.map(r=>r[keys[i]])))s.add(new Option(t,t));s.onchange=update})
document.querySelector('#loss').onchange=update;field.oninput=update;btn.onclick=next;update()
</script></html>""".replace('DATA14',json.dumps([row[:20] for row in detail[1:]],ensure_ascii=False).replace('<',r'\u003c'))
(out/'report.html').write_text(page,'utf8')
