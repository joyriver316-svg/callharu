import json,statistics as st,math,csv
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parents[1]
def read(tag):
    rows=json.loads((root/'.home'/f'{tag}17.json').read_text('utf8'))
    groups=[[x for x in rows if x['rep']==i] for i in (0,1)]
    for x,y in zip(*groups,strict=True):
        assert x['question']==y['question']
        x['repeat']=y['ms']
        x['again']=y['calls']
        x['cpu2']=y['cpu']
        x['peak']=max(x['peak'],y['peak'])
        x['changed']=x['answer']!=y['answer']
    return groups[0]
def stats(rows):
    n=len(rows)
    grades=Counter(x['grade'] for x in rows)
    times=sorted(x['ms'] for x in rows)
    return [n,*[grades[k] for k in ('정확','부분','미답변','오답')],round(100*grades['정확']/n,2),round(100*grades['오답']/n,2),round(st.median(times),3),round(st.mean(times),3),round(times[math.ceil(n*.95)-1],3),round(max(times),2),round(st.median(x['repeat'] for x in rows),3),sum(x['calls']>0 for x in rows),sum(x['calls'] for x in rows),sum(x['again'] for x in rows),round(sum(x['cpu'] for x in rows),1),round(sum(x['cpu2'] for x in rows),1),round(max(x['peak'] for x in rows),1),sum(x['changed'] for x in rows)]
a,b=read('pre'),read('post')
first=read('first')
folder=root/'outputs'/'sector12'
folder.mkdir(parents=True,exist_ok=True)
assert len(a)==len(b)==len(first)==304
for x,y,z in zip(a,b,first):
    for k in ('sector','kind','question','expected'):
        assert x[k]==y[k]==z[k]
groups=[('전체',lambda x:True),('추가 검증 32건',lambda x:x['kind'].startswith('검증')),('새 질문 96건',lambda x:x['kind'].startswith(('검증','신규'))),('자연어 복합',lambda x:x['kind'] in ('검증 복합','신규 복합','복합 구어'))]
for k in ('sector','kind'):
    for v in dict.fromkeys(x[k] for x in a):
        groups.append((v,lambda x,k=k,v=v:x[k]==v))
header=['대상','시점','문항','정확','부분','미답변','오답','정확률 %','오답률 %','중앙값 ms','평균 ms','P95 ms','최대 ms','반복 중앙값 ms','모델 사용 문항','호출 건수','반복 호출','첫 CPU ms','반복 CPU ms','프로세스 최고 MB','반복 답변 변화']
metrics=[header]
for label,pred in groups:
    for name,raw in [('적용 전',a),('1차',first),('최종',b)]:
        metrics.append([label,name,*stats([x for x in raw if pred(x)])])
detail=[['업종','구분','질문','기대 답변']+[label+' '+k for label in ['기존','1차','최종'] for k in ('판정','응답','출처','첫 ms','반복 ms','모델 호출','반복 호출','CPU ms','메모리 MiB')]]
for x,z,y in zip(a,first,b):
    expected=' '.join(x['expected']+(['미등록 항목 확인 필요'] if x['kind']=='혼합' or '미등록' in x['kind'] else []))
    detail.append([x['sector'],x['kind'],x['question'],expected]+[r[k] for r in (x,z,y) for k in ('grade','answer','source','ms','repeat','calls','again','cpu','rss')])
for name,rows in [('summary',metrics),('questions',detail)]:
    with (folder/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
        csv.writer(f).writerows(rows)
for row in metrics[1:13]:print(*row)
for x in b:
    if x['grade']!='정확' or x['calls']:print(x['grade'],x['question'],round(x['ms']),x['source'])

from html import escape as esc
def cells(values,tag='td'):
    return '<tr>'+''.join(f'<{tag}>{esc(str(v))}</{tag}>' for v in values)+'</tr>'
def select(label,idx):
    return '<select aria-label="'+label+'"><option value="">전체 '+label+'</option>'+''.join('<option>'+esc(k)+'</option>' for k in dict.fromkeys(r[idx] for r in detail[1:]))+'</select>'
page="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Answerly · 상담 품질 비교</title>
<style>body{margin:24px auto;padding:0 16px;max-width:1150px;background:#f3f6fc;color:#162e58;font:15px/1.65 'Malgun Gothic',sans-serif}h1,h2{letter-spacing:-.06em;margin:22px 0 8px}h2,b{color:#1d4dbb}p{margin:5px 0}section{overflow:auto}table{border-collapse:collapse;min-width:100%;white-space:nowrap;background:white;font-size:14px}td,th{padding:7px 10px;border-bottom:1px solid #e5edf8;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#153970;color:white}tr:hover{background:#edf5ff}article{background:white;padding:14px;border:1px solid #dce7fc;border-radius:12px;margin:10px 0;overflow-wrap:anywhere}small{color:#4b6591}select,input{border:1px solid #b4caef;padding:9px;border-radius:6px;margin:3px}summary{cursor:pointer}#filters{position:sticky;top:0;padding:8px;background:#e1ebff}</style>
<b>ANSWERLY　/　로컬 테스트 12</b>
<h1>8개 업종 · 전화 문의 304건 비교</h1>
<p>업종별로 엑셀 3종을 임시 계정에 등록한 뒤 음성 인식 결과를 가정한 문장을 상담 API 함수에 전달했습니다. 병원 금액은 시험용입니다. 기존 208건에 신규 64건, 별도 검증 32건을 더했습니다.</p>
<p>정확 판정에는 필요한 등록 답변이 모두 포함되어야 합니다. 미등록 질문은 확인이 필요하다고 안내하면 정확으로 인정합니다. 혼합 질문은 아는 부분을 안내하고 나머지는 확인이 필요하다고 알려야 합니다.</p>
<h2>전체 성능</h2><section><table>"""
for row in metrics[:4]:
    page+=cells(row[1:15], 'th' if row is metrics[0] else 'td')
page+='</table></section><section><table>'
for row in metrics[:4]:
    page+=cells([row[1],*row[15:]],'th' if row is metrics[0] else 'td')
page+="""</table></section>
<p>시간은 첫 회차와 동일 질문 반복 회차의 로컬 응답 시간입니다. 기존 SSH 언어 모델이 필요한 경우 대기 시간을 포함합니다. 녹음, 음성 인식, 음성 합성, 브라우저 재생은 제외했습니다. CPU는 질의 구간의 로컬 Python 프로세스 누적 시간이며 메모리는 해당 프로세스 전체의 최고 작업 집합(MiB)입니다. 별도 JVM 및 원격 서버 자원은 포함하지 않았습니다.</p>
<p>1차 검증 32건 중 27건이 정확했습니다. 이 결과로 분실물과 짐 보관의 혼동 등을 수정한 뒤 같은 문항으로 최종 측정했습니다. 최종 정확률은 이 표본의 회귀 테스트 결과입니다.</p>
<h2>업종 및 유형별 비교</h2><section><table>"""+cells(['구분','건수','기존 정확률','최종 정확률','기존 오답','최종 오답','기존 중앙값 ms','최종 중앙값 ms','최종 모델 사용 문항'],'th')
for i in range(1,len(metrics),3):
    old,mid,new=metrics[i:i+3]
    page+=cells([old[0],old[2],str(old[7])+'%',str(new[7])+'%',old[6],new[6],old[9],new[9],new[14]])
page+='</table></section><h2>문항별 대조</h2><div id="filters">'+select('업종',0)+select('유형',1)+select('기존 판정',4)+select('최종 판정',22)+'<input placeholder="질문 검색"><b id="count"></b></div>'
for r in sorted(detail[1:],key=lambda x:(x[22]=='정확',x[4]=='정확',-x[25])):
    page+=f'<article><small>{esc(r[0])} · {esc(r[1])}</small><p><b>{esc(r[2])}</b></p><p>기대　{esc(r[3])}</p>'
    for label,j in [('기존',4),('최종',22),('1차',13)]:
        line=f'<p>{label} · <strong>{r[j]}</strong>　{esc(r[j+1])}</p><small>{esc(r[j+2])}　첫 {r[j+3]:.2f} ms　반복 {r[j+4]:.2f} ms　모델 {r[j+5]}회</small>'
        page+=line if j!=13 else '<details><summary>보완 전 1차 결과</summary>'+line+'</details>'
    page+='</article>'
page+="""<script>const filters=[...document.querySelectorAll('select')];function filter(){let n=0;for(const el of document.querySelectorAll('article')){const a=el.querySelector('small').textContent.split(' · ').concat([...el.querySelectorAll('strong')].map(s=>s.textContent));el.hidden=filters.some((f,i)=>f.value&&f.value!==a[i])||!el.querySelector('b').textContent.includes(document.querySelector('input').value);if(!el.hidden)n++}document.querySelector('#count').textContent=n+'건'}document.oninput=filter;filter()</script></html>"""
(folder/'report.html').write_text(page,encoding='utf8')
