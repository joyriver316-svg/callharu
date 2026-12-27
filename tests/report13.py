"""Build local-only comparison outputs without reading user shop files."""
from pathlib import Path
import statistics as st,math,csv,json
from html import escape as h
root=Path(__file__).resolve().parents[1]
p=root/'.home/run13'
out=root/'outputs'/'sector13'
out.mkdir(exist_ok=True,parents=True)
def read(name):
    return json.loads((p/(name+'.json')).read_text('utf8'))
def extract(name,count):
    d=read(name)
    a,b=([x for x in d['rows'] if x['rep']==i] for i in (0,1))
    assert len(a)==len(b)==count
    for x,y in zip(a,b):
        assert x['question']==y['question'] and x['sector']==y['sector']
        x.update(repeat=y['ms'],cpu2=y['cpu'],calls2=y['calls'],changed=y['answer']!=x['answer'],peak=max(x['peak'],y['peak']))
    return a
def compare(left,right,n):
    a,b=extract(left,n),extract(right,n)
    assert all(all(x[k]==y[k] for k in ('sector','question','history','expected','missing')) for x,y in zip(a,b))
    return a,b
A,B=compare('before','after',560)
C,D=compare('validation-before-offline','validation-after-offline',512)
E=extract('sealed',512)
F=extract('first-offline',560)
G=extract('before-offline',560)
old,new=read('before'),read('after')
def p95(nums):
    return sorted(nums)[math.ceil(.95*len(nums))-1]
def rnd(values):
    return [round(v,3) if isinstance(v,float) else v for v in values]
def measure(rows):
    n=len(rows)
    good,partial,miss,wrong=[sum(x['grade']==g for x in rows) for g in ('정확','부분','미답변','오답')]
    times=[x['ms'] for x in rows]
    calls=sum(bool(x['calls']) for x in rows)
    return rnd([n,good,partial,miss,wrong,good*100/n,wrong*100/n,st.median(times),st.mean(times),p95(times),
        st.median(x['repeat'] for x in rows),calls,100*calls/n,sum(x['calls'] for x in rows),sum(x['calls2'] for x in rows),
        sum(x['cpu'] for x in rows),sum(x['cpu2'] for x in rows),max(x['peak'] for x in rows),sum(x['changed'] for x in rows)])
def csvout(name,rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as file:
        csv.writer(file).writerows(rows)
header=['구분','시점','대상','문항','정확','부분','미답변','오답','정확률 %','오답률 %','중앙값 ms','평균 ms','P95 ms','반복 중앙값 ms','모델 사용 문항','사용률 %','호출','반복 호출','CPU ms','반복 CPU ms','프로세스 최고 MiB','반복 시 답변 변화']
metrics=[header]
for group,version,raw in [('모델 연결','전',A),('모델 연결','후',B),('로컬 검색','전',C),('로컬 검색','최초 검증',E),('로컬 검색','보완 후',D),('초기 개발','전',G),('초기 개발','첫 구현',F)]:
    metrics.append([group,version,'전체',*measure(raw)])
    for key in ('sector','kind'):
        for label in dict.fromkeys(x[key] for x in raw):
            metrics.append([group,version,label,*measure([x for x in raw if x[key]==label])])
csvout('summary.csv',metrics)
for row in metrics[1:]:
    if row[2]=='전체':print(*row)
fields=['grade','answer','source','ms','repeat','calls','calls2','model_ms','cpu','rss']
detail=[['세트','업종','종류','앞 질문','평가 문장','기대 내용','미등록 포함','최초 독립 판정','최초 독립 답변']+
        [v+' '+s for v in ('전','후') for s in ('판정','답변','경로','첫 ms','반복 ms','모델 호출','반복 호출','모델 대기 ms','CPU ms','메모리 MiB')]]
for group,previous,current,first in [('560 · 모델 연결',A,B,F),('512 · 로컬 검색',C,D,E)]:
    for x,y,z in zip(previous,current,first):
        assert x['question']==z['question']
        detail.append([group,x['sector'],x['kind'],' → '.join(x['history']),x['question'],' '.join(x['expected']),x['missing'],z['grade'],z['answer']]+rnd([row[key] for row in (x,y) for key in fields]))
csvout('questions.csv',detail)
voice=[['시점','업종','입력 조건','문장','인식 문장','재확인 사유','판정','답변','재생 시작 ms','인식 ms','검색 ms','합성 또는 조회 ms','브라우저 ms','기존 음성 사용','모델 호출']]
performance=[]
for title,model in [('전',old),('후',new)]:
    entries=model['audio']
    assert len(entries)==16 and all(x['ms'] for x in entries)
    for i,x in enumerate(entries):
        voice.append(rnd([title,x['sector'],'8kHz μ-law' if i%2 else '16kHz',x['question'],x['heard'],x['warning'],x['grade'],x['answer'],x['ms'],x['stt'],x['search'],x['tts'],x['play'],x['cache'],x['calls']]))
    stats=rnd([title,sum(x['grade']=='정확' for x in entries),sum(x['grade']=='오답' for x in entries),st.median(x['ms'] for x in entries),st.mean(x['ms'] for x in entries),p95([x['ms'] for x in entries]),sum(x['cache'] for x in entries),sum(x['ms'] for x in model['prep'])/1000,sum(x['bytes'] for x in model['prep'])/1048576])
    print('voice',stats)
    performance.append(stats)
assert [(x['question'],x['sector']) for x in old['audio']]==[(x['question'],x['sector']) for x in new['audio']]
csvout('voice.csv',voice)
csvout('warmup.csv',[['시점','업종','준비 완료','계획','시간 ms','바이트']]+[[label,x['sector'],x['ready'],x['total'],x['ms'],x['bytes']] for label,r in [('전',old),('후',new)] for x in r['prep']])
probe=read('probe')
prows=[['주제','질문','기존 ms','변경 ms','기존 코드','변경 코드']]
for i in range(0,len(probe),2):
    x,y=sorted(probe[i:i+2],key=lambda r:not r['before'])
    prows.append(rnd([x['topic'],x['q'],x['ms'],y['ms'],x['output'],y['output']]))
csvout('classifier.csv',prows)
print('model',prows[1:])

def line(vals,head=False):
    t='th' if head else 'td'
    return '<tr>'+''.join(f'<{t}>'+h(str(v))+f'</{t}>' for v in vals)+'</tr>'
def table(headers,rows):
    return '<section><table>'+line(headers,True)+''.join(line(r) for r in rows)+'</table></section>'
def pct(n):
    return f'{n:.1f}%'
page="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Callharu 13 · 상담 품질 비교</title>
<style>body{font:15px/1.7 "Malgun Gothic",sans-serif;max-width:1180px;margin:30px auto;padding:0 16px;background:#f4f7fe;color:#162c52}h1,h2{letter-spacing:-.05em;margin:20px 0 6px}b,h2{color:#2455c6}small{color:#435f8c}section{overflow:auto}table{background:white;border-collapse:collapse;white-space:nowrap;min-width:100%;font-size:14px}td,th{text-align:right;padding:7px 10px;border-bottom:1px solid #dee8f8}td:first-child,th:first-child{text-align:left}th{background:#18386d;color:white}tr:hover{background:#e8f1ff}article{border:1px solid #d8e4ff;border-radius:12px;background:white;padding:14px;margin:10px 0;overflow-wrap:anywhere}p{margin:6px 0}select,input{border:1px solid #bbceef;border-radius:8px;padding:8px;margin:3px}#controls{background:#e0ebff;position:sticky;top:0;padding:6px}summary{cursor:pointer}</style>
<b>CALLHARU　/　13　·　로컬 측정</b><h1>8개 업종의 전화 상담 품질</h1>
<p>1,072건은 실제 고객 통화를 사용하지 않고 업종별 엑셀 3종으로 만든 평가 사례입니다. 개별 문장과 이를 조합한 복합 질문, 이전 질문을 포함한 후속 대화로 구성했습니다. 병원 비용은 시험값입니다.</p>
<h2>두 평가 세트의 해석</h2><p>560건은 문구 539종에 이전 대화가 다른 사례를 더한 개발 세트입니다. 512건은 그 뒤 별도 설계한 로컬 검색 검증 세트입니다. 최초 검증 결과를 보고 추가 조건과 대화 분리를 보완했으므로 보완 후 수치는 같은 질문을 다시 시험한 결과입니다.</p>
<p>정확은 등록된 답변을 모두 포함하고 미등록 사항은 확인이 필요하다고 안내한 경우입니다. 일부 누락은 부분, 전체 누락은 미답변, 무관한 답변은 오답으로 집계했습니다. 문구 대조 방식이어서 의미상 동등한 대체 답변은 낮게 채점될 수 있습니다.</p>"""
page+=table(['세트','시점','건수','정확','부분','미답변','오답','정확률','오답률','중앙값 ms','반복 ms','모델 호출'],[[r[0],r[1],*r[3:8],pct(r[8]),pct(r[9]),r[10],r[13],r[16] if r[0]=='모델 연결' else '비활성'] for r in metrics if r[2]=='전체'])
page+='<h2>업종별 512건 · 업종당 64건</h2>'
sectors=list(dict.fromkeys(x['sector'] for x in A))
sr=[]
for sector in sectors:
    x,y,z=[measure([r for r in raw if r['sector']==sector]) for raw in (C,E,D)]
    sr.append([sector,pct(x[5]),pct(y[5]),pct(z[5]),f'{x[4]} → {y[4]} → {z[4]}',z[2],z[3],x[7],z[7]])
page+=table(['업종','적용 전','최초 검증','보완 후','오답 건수','부분','미답변','전 ms','후 ms'],sr)
page+='<p>초기 검증에서는 시설 위치와 부대시설 유무, 체험 신청과 준비물 문의를 혼동했습니다. 보완 후에도 서로 다른 세 가지 요청, 조건이 생략된 문의, 긴 구어체는 일부 놓칩니다. 추천 표현은 현재 사업장 안에서 사장님 승인 후에만 학습됩니다.</p>'
page+='<h2>첫 음성 재생 · 업종당 2건</h2><p>동일한 합성 음성 16개를 사용했습니다. 절반은 8kHz 전화 음질로 변환했습니다. 녹음 완료에 해당하는 PCM 전달부터 실제 인식, 검색, 첫 문장 합성 또는 조회, Chromium의 playing 이벤트까지입니다. 전화망과 기기 스피커는 포함하지 않았습니다. 재확인 요청도 재생 시각에 포함합니다. 양쪽에서 모두 정답을 말한 10건의 중앙값은 3.98초에서 2.24초로 줄었습니다. 실제 마이크 녹음이나 실통화가 아닌 합성 음성입니다.</p>'
page+=table(['시점','정확','오답','중앙값 ms','평균 ms','P95 ms','캐시 적중','사전 준비 합계 초','저장 MiB'],performance)
page+=table(['업종','입력','기존 ms','최종 ms','전 → 후','최종 인식'],[[x['sector'], '전화 음질' if i%2 else '기본',round(x['ms']),round(y['ms']),x['grade']+' → '+y['grade'],y['heard']] for i,(x,y) in enumerate(zip(old['audio'],new['audio']))])
page+='<h2>자원과 언어 모델</h2><p>CPU는 첫 질의 처리 구간의 Python 프로세스 누적 시간입니다. 메모리는 로컬 프로세스의 최대 작업 집합이며 별도 브라우저와 원격 서버 사용량은 제외했습니다. 연결 세트에서는 언어 모델 대기 시간도 응답 시간에 포함했습니다.</p>'
page+=table(['세트','시점','CPU ms','메모리 MiB','평균 ms','P95 ms','모델 사용률'],[[r[0],r[1],r[18],r[20],r[11],r[12],pct(r[15]) if r[0]=='모델 연결' else '비활성'] for r in metrics if r[2]=='전체'])
page+='<p>아래 6쌍은 단일 후보를 지정한 별도 모델 시험입니다. 1은 후보 선택, 0은 해당 없음입니다. 앞 4건은 관련 질문, 마지막 2건은 무관한 질문입니다. 두 설정 모두 강제로 넣은 무관한 후보 2개를 선택했지만 상담 검색 단계에서는 해당 후보가 제외됐습니다. 같은 질의의 호출 순서를 번갈아 측정해 캐시와 초기화 영향이 있습니다. 일반 상담의 모델 지연 감소를 입증하는 수치는 아닙니다. 일반 질문의 호출률에는 포함하지 않았습니다.</p>'+table(prows[0],prows[1:])
page+='<h2>질문별 답변 비교</h2><div id="controls">'
for k,title in [(0,'세트'),(1,'업종'),(2,'유형'),(9,'기존 판정'),(19,'최종 판정')]:
    page+='<select aria-label="'+title+'"><option value="">전체 '+title+'</option>'+''.join('<option>'+h(v)+'</option>' for v in dict.fromkeys(r[k] for r in detail[1:]))+'</select>'
page+='<input placeholder="질문 검색"><b id="n"></b></div><div id="list"></div><button id="more">더 보기</button><script>const rows='+json.dumps(sorted(detail[1:],key=lambda r:(r[19]=='정확',r[9]=='정확')),ensure_ascii=False).replace('<',r'\u003c')
page+=""";const $=q=>document.querySelector(q),add=(p,t,v)=>{const el=document.createElement(t);el.textContent=v;p.append(el);return el}
let visible=[],limit=40;function show(){const box=$('#list');box.replaceChildren();for(const r of visible.slice(0,limit)){
 const el=add(box,'article','');add(el,'small',r.slice(0,3).join(' · '));if(r[3])add(el,'p','이전 질문　'+r[3]);add(el,'b',r[4]);add(el,'p','기대　'+r[5]+(r[6]?' [미등록 항목 확인 필요]':''))
 for(const j of [9,19]){add(el,'p',(j===9?'기존':'최종')+' · '+r[j]+'　'+r[j+1]);add(el,'small',r[j+2]+' · '+r[j+3]+' ms · 모델 '+r[j+5]+'회')}
 const d=add(el,'details','');add(d,'summary','최초 평가 · 모델 비활성');add(d,'p',r[7]+' · '+r[8])
}$('#more').hidden=visible.length<=limit;$('#n').textContent=visible.length+'건'}
function filter(){const f=[...document.querySelectorAll('select')];visible=rows.filter(r=>f.every((s,i)=>!s.value||r[[0,1,2,9,19][i]]===s.value)&&r[4].includes($('input').value));limit=40;show()}
document.oninput=filter;$('#more').onclick=()=>{limit+=40;show()};filter()</script></html>"""
(out/'report.html').write_text(page,encoding='utf8')
