import json,csv,statistics as st,math
from pathlib import Path
from html import escape as h
root=Path(__file__).resolve().parents[1]
out=root/'outputs'/'sector-calls'
out.mkdir(exist_ok=True,parents=True)
def load(f):
    d=json.loads((root/'.home'/f).read_text('utf8'))
    a,b=([x for x in d if x['rep']==n] for n in (0,1))
    assert len(a)==len(b)==208
    for x,y in zip(a,b):
        assert (x['sector'],x['question'],x['answer'])==(y['sector'],y['question'],y['answer'])
        x['repeat']=y['ms']
    return a
r,g=load('sector16.json'),load('guard16.json')
def expected(x):
    return ' '.join(x['expected']+(['미등록 사항은 확인 필요'] if x['kind'] in ('혼합','미등록') else []))
grades=['정확','부분','미답변','오답']
def summary(title,data):
    n=len(data)
    c=[sum(x['grade']==t for x in data) for t in grades]
    times=sorted(x['ms'] for x in data)
    row=[title,n,*c,f'{100*c[0]/n:.1f}%',*[f'{t:.2f}' for t in (st.median(times),times[math.ceil(.95*n)-1],st.median(x['repeat'] for x in data))]]
    print(*row)
    return row
def table(rows):
    return '<table>'+''.join('<tr>'+''.join('<td>'+h(str(y))+'</td>' for y in x)+'</tr>' for x in rows)+'</table>'
rows=[['구분','건수',*grades,'정확률','첫 중앙값','첫 P95','반복 중앙값']]
for key in ['sector','kind']:
    for t in dict.fromkeys(x[key] for x in r):
        rows.append(summary(t,[x for x in r if x[key]==t]))
rows.append(summary('전체',r))
rows.append(summary('가격 필터 실험',g))
details=[['업종','분류','판정','질문','기대 답변','실제 답변','출처','첫 ms','반복 ms','실험 판정','실험 답변','실험 첫 ms','실험 반복 ms']]
for x,y in zip(r,g):
    assert (x['sector'],x['question'])==(y['sector'],y['question'])
    if x['grade']!=y['grade']:print(x['grade'],y['grade'],x['question'])
    details.append([x['sector'],x['kind'],x['grade'],x['question'],expected(x),x['answer'],x['source'],round(x['ms'],3),round(x['repeat'],3),y['grade'],y['answer'],round(y['ms'],3),round(y['repeat'],3)])
with (out/'results.csv').open('w',newline='',encoding='utf-8-sig') as f:
    csv.writer(f).writerows(details)

html="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Answerly 상담 테스트</title>
<style>body{font:15px/1.65 'Malgun Gothic',sans-serif;background:#f4f7fc;color:#153052;margin:30px auto;padding:0 16px;max-width:1150px}b,h2{color:#244dcc}table{width:100%;border-collapse:collapse;background:white;font-size:14px}td{padding:8px;border-bottom:1px solid #dce5f3}tr:first-child{background:#183b78;color:white;font-weight:bold}tr:hover:not(:first-child){background:#eef5ff}section{overflow:auto}select,input{padding:9px;margin:4px;border:1px solid #a5b8d5;border-radius:6px}article{background:white;margin:10px 0;border-radius:10px;padding:15px}summary{cursor:pointer}em{font-style:normal;color:#b33916}small{color:#536787}p{margin:6px 0}</style>
<b>Answerly · 로컬 상담 품질 점검</b><h1>8개 업종의 전화 문의 208건</h1>
<p>업종별 엑셀 3종만 등록한 임시 계정에서 합성 질문 26개씩을 같은 순서로 두 번 실행했습니다. 병원 비용은 임의 시험값입니다. 실제 고객 기록은 사용하지 않았습니다.</p>
<p>시간은 음성 인식이 끝난 것으로 가정한 텍스트를 로컬 상담 함수에 넣어 답변이 반환될 때까지의 밀리초입니다. 네트워크, 원격 언어 모델, 음성 인식·합성은 제외했습니다. 첫 P95는 첫 회차의 95%가 응답한 시간입니다.</p>
<h2>업종과 유형별 결과</h2><section>"""+table(rows)+"""</section>
<p>등록 답변 전체를 포함해야 정확으로 채점했습니다. 미등록 사항은 확인이 필요하다고 안내해야 합니다. 혼합은 등록 질문과 미등록 질문을 함께 묻는 경우입니다. 원산지를 위치 문의로 처리한 경우는 부분으로 분류했습니다.</p>
<h2>무엇부터 고칠까요?</h2>
<p><b>1 · 잘못된 가격 안내 차단</b> 유사도 검색에서 금액을 묻지 않은 질문에 가격이 선택됐습니다. 실험에서는 가격 표현이 없을 때 해당 가격 답변을 제외했습니다. 오답 중 3건은 정확, 10건은 미답변으로 바뀌었습니다. 같은 문항에서 확인한 탐색적 결과이며 앱에는 반영하지 않았습니다.</p>
<p><b>2 · 한 문장에 담긴 여러 요청 분리</b> ‘A랑 B 각각 얼마죠’는 두 상품 모두에 가격 의도를 적용하고, 누락된 요청은 따로 확인해야 합니다.</p>
<p><b>3 · 업종별 표현 보강</b> 유아의자와 유아용 의자, 초진과 첫 방문처럼 같은 뜻을 연결하고 날짜 변경과 상품 가격 같은 다른 요청은 분리하세요.</p>
<h2>문항별 검토</h2><select id="sector"><option value="">전체 업종</option>"""+''.join('<option>'+h(k)+'</option>' for k in dict.fromkeys(x['sector'] for x in r))+"""</select><select id="grade"><option value="">전체 판정</option><option selected>오답</option><option>미답변</option><option>부분</option><option>정확</option></select><input placeholder="질문 검색" id="search"><b id="count"></b>"""
for row in details[1:]:
    s,k,t,q,e,a,src,ms,rep,u,b,*_=map(lambda v:h(str(v)),row)
    html+=f'<article data-s="{s}" data-g="{t}"><small>{s} · {k} · {t} · 첫 {ms} ms · 반복 {rep} ms</small><p><b>{q}</b></p><p>기대 │ {e}</p><p>실제 │ {a}</p><small>{src}</small><details><summary>가격 필터 실험 · {u}</summary>{b}</details></article>'
html+="""<script>const $=id=>document.getElementById(id);function filter(){let n=0;for(const el of document.querySelectorAll('article')){el.hidden=!!(($('sector').value&&el.dataset.s!==$('sector').value)||($('grade').value&&el.dataset.g!==$('grade').value)||!el.querySelector('b').textContent.includes($('search').value));if(!el.hidden)n++}$('count').textContent=n+'건'}document.oninput=filter;filter()</script></html>"""
(out/'report.html').write_text(html,encoding='utf8')
