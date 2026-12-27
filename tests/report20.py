"""Paired evaluation audit. Read-only on the run folder."""
from pathlib import Path
from statistics import median
from collections import Counter
from html import escape
import csv,math,json,re,hashlib
root=Path(__file__).resolve().parents[1]
run=root/'.home/fresh20'
out=root/'outputs/sector20/voice'
out.mkdir(parents=True,exist_ok=True)
def read(t,i):return json.loads((run/f'{t}-{i}.json').read_text('utf8'))
def norm(t):return re.sub('[^가-힣0-9a-z]','',t.lower())
def edits(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=row
    return prev[-1]
def writecsv(file,items):
    with (out/(file+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(items)
def pct(n,d):return round(n*100/d,2)
def p95(nums):return sorted(nums)[math.ceil(.95*len(nums))-1]
def med(nums):return round(median(nums),2) if nums else None
data=json.loads((root/'tests/fresh20.json').read_text('utf8'))
version=['before','after']
quality=['일반','전화','전화 20dB','전화 12dB']
pairs=[]
for s,items in data.items():
    for x in items:
        i=x['index']

        assert i==len(pairs)
        assert hashlib.sha256((run/f'input-{i}.pcm').read_bytes()).hexdigest()==x['sha256']
        q=norm(x['question'])
        a,b=read('before',i),read('final',i)
        pilot=read('after',i)
        assert a['expected']==b['expected']
        for v,r in zip(version,[a,b]):
            raw=read('asr_'+v,i)
            repeat=run/f'retest_{v}-{i}.json'
            if repeat.exists():
                again=json.loads(repeat.read_text('utf8'))
                assert again['same']
                for k in ('ms','cpu','finish'):raw[k]=again[k]
            assert raw['ms']<60000 and r['elapsed']<60000
            r.update(raw=raw,rawEdits=edits(q,norm(raw['alt'])))
            r.update(edits=edits(q,norm(r['heard'])),first=raw['ms']+r['elapsed'],overlap=raw['finish']+r['elapsed'],cpuSum=raw['cpu']+r['cpu'])
        pairs.append(dict(**x,sector=s,condition=quality[x['quality']],ref=len(q),before=a,after=b,pilot=pilot))
assert len(pairs)==len({norm(p['question']) for p in pairs})==512 and len(data)==8
groups=[('전체',pairs),('복합 합계',[p for p in pairs if p['kind'] in ('2항목','3항목','혼합')])]
for k,values in [('sector',data),('kind',['1항목','미등록','2항목','3항목','혼합']),('condition',quality),('voice',['Heami','F1','F2','M1'])]:
    for val in values:groups.append((val,[p for p in pairs if p[k]==val]))
head=['구분','버전','건수','완전 정답','부분','미답변','오답','정답률 %','오답률 %','원 인식 글자 정확도 %','검색용 글자 정확도 %','검색용 문장 일치 %','첫 재생 ms','P95 ms','발화 중 인식 가정 ms','LLM 문항','LLM 비율 %','총 호출','모델 오류','재질문','캐시 적중','CPU 초','인식 최대 MiB','답변 최대 MiB','인식 ms','검색 ms','합성·조회 ms','캐시 미적중 첫 재생 ms','캐시 적중 첫 재생 ms','원 인식 문장 일치 %','원 인식 CER %','검색용 CER %','응답률 %']
def stats(label,g,v):
    rr=[p[v] for p in g]
    n=len(g)
    counts=Counter(r['grade'] for r in rr)
    total=sum(p['ref'] for p in g)
    raw=pct(sum(p[v]['rawEdits'] for p in g),total)
    cer=pct(sum(r['edits'] for r in rr),total)
    calls=sum(r['llm']>0 for r in rr)
    def col(k):return [r[k] for r in rr]
    return [label,'전' if v=='before' else '후',n,*[counts[t] for t in ('정확','부분','미답변','오답')],pct(counts['정확'],n),pct(counts['오답'],n),round(100-raw,2),round(100-cer,2),pct(col('edits').count(0),n),med(col('first')),round(p95(col('first')),2),med(col('overlap')),calls,pct(calls,n),sum(col('llm')),sum(col('errors')),sum(col('clarify')),sum(col('cache')),round(sum(col('cpuSum')),2),round(max(p[v]['raw']['peak'] for p in g),1),round(max(col('peak')),1),med([p[v]['raw']['ms'] for p in g]),med(col('search')),med(col('tts')),*[med([r['first'] for r in rr if r['cache']==hit]) for hit in (False,True)],pct(sum(p[v]['rawEdits']==0 for p in g),n),raw,cer,pct(n-counts['미답변'],n)]
results=[[stats(label,g,v) for v in version] for label,g in groups]
writecsv('metrics',[head]+[r for pair in results for r in pair])
print(results[0])
for a,b in results[1:]:
    print(a[0],a[7],b[7],a[6],b[6],a[12],b[12],a[15],b[15],a[9],b[9])
print(Counter((p['before']['grade'],p['after']['grade']) for p in pairs))
print('Slowest',max(p[v]['first'] for p in pairs for v in version))
detail=[['번호','업종','질문 유형','음질','질문','전 SenseVoice','후 SenseVoice','기대 답변','미등록 포함','초','목소리']+[prefix+' '+k for prefix in ('전','후') for k in ['보정 질문','판정','답변','첫 재생 ms','LLM 횟수','LLM 오류','캐시','재질문','CPU 초']]]
for p in pairs:
    detail.append([p['index'],p['sector'],p['kind'],p['condition'],p['question'],p['before']['raw']['alt'],p['after']['raw']['alt'],' '.join(p['before']['expected']),p['missing'],p['seconds'],p['voice']]+[p[v][k] for v in version for k in ['heard','grade','answer','first','llm','errors','cache','clarify','cpuSum']])
writecsv('questions',detail)
writecsv('wrong',[detail[0]]+[r for r in detail[1:] if '오답' in [r[12],r[21]]])
writecsv('regression',[detail[0]]+[r for r in detail[1:] if r[12]=='정확' and r[21]!='정확'])
def h(s):return escape(str(s))
def table(cols,lines):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+h(c)+'</th>' for c in cols)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+h(v if v!=None else '—')+'</td>' for v in line)+'</tr>' for line in lines)+'</tbody></table></div>'
def delta(a,b,k):return str(a[k])+' → '+str(b[k])
def view(groups):
    return table(['구분','건수','정답률 %','오답 건수','인식 글자 정확도 %','첫 재생 ms','LLM 문항'],[[a[0],a[2],*[delta(a,b,k) for k in (7,6,9,12,15)]] for a,b in groups])
a,b=results[0]
page="""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Callharu · 20단계 다화자 음성 비교</title>
<style>
*{box-sizing:border-box}body{color:#162945;background:#f4f7fc;font:15px/1.65 'Malgun Gothic',sans-serif;margin:0}main{width:min(1150px,95%);margin:24px auto}header{background:#132f5d;color:#fff;padding:24px;border-radius:20px}h1{font-size:clamp(23px,4vw,34px);margin:4px 0;letter-spacing:-1px}small{color:#99cef7;letter-spacing:1px}h2{font-size:20px;margin:0 0 12px}h3{font-size:16px}p{margin:8px 0;overflow-wrap:anywhere}article{background:white;padding:20px;border-radius:18px;border:1px solid #dce4f0;margin:15px 0}.cards{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));margin-top:20px}.cards div{background:#214479;border-radius:10px;padding:12px}.cards b{display:block;font-size:21px;color:#a1f2da}.scroll{overflow:auto}table{font-size:14px;border-collapse:collapse;width:100%;white-space:nowrap}td,th{text-align:right;padding:7px 12px;border-bottom:1px solid #dee6ee;font-variant-numeric:tabular-nums}th{background:#edf5ff}td:first-child,th:first-child{text-align:left}td:last-child{color:#174bac}tr:hover{background:#f3fcfc}select,input,button{font:inherit;max-width:100%;padding:6px 10px;background:white;border:1px solid #c8d6e8;border-radius:8px;margin:4px}button{background:#1e52be;color:white}details{border-top:1px solid #dde6f0;padding:10px 4px}summary,button{cursor:pointer}details p{padding-left:12px;color:#374e69}a{color:#1555b2;display:inline-block;margin:8px 15px 0 0}#n{font-weight:bold}summary{overflow-wrap:anywhere}
</style><main><header><small>CALLHARU　/　VOICE EVALUATION　20</small><h1>전화 상담 답변을 어떻게 바꿨을까?</h1>
<p>8개 업종에서 새로 녹음한 512건을 비교했습니다. 모든 수치는 적용 전 → 적용 후 순서입니다.</p><div class="cards">"""
for k,title,suffix in [(7,'완전 정답률','%'),(8,'오답률','%'),(9,'음성 인식 글자 정확도','%'),(12,'첫 음성 재생 중앙값',' ms')]:
    page+=f'<div>{title}<b>{a[k]}{suffix} → {b[k]}{suffix}</b></div>'
page+='</div></header><article><h2>업종별 결과</h2>'+view(results[2:10])+'</article><article><h2>유형과 음질별 결과</h2>'+view([results[1]]+results[10:-4])+'<p>혼합은 등록된 질문과 등록되지 않은 질문을 함께 물은 경우입니다. 음질별로 문항이 달라 그룹 사이 점수 차이를 잡음 효과로 단정할 수 없습니다.</p></article>'
registered=[p for p in pairs if not p['missing']]
page+='<article><h2>등록 여부에 따른 결과</h2>'+view([[stats(label,g,v) for v in version] for label,g in [('모두 등록',registered),('미등록 단독',[p for p in pairs if p['kind']=='미등록']),('일부 미등록',[p for p in pairs if p['kind']=='혼합'])]])+'<p>전체 정답률에는 등록되지 않은 정보를 지어내지 않고 담당자에게 확인하도록 안내한 경우도 포함됩니다.</p></article>'
page+='<article><h2>목소리별 결과</h2>'+view(results[-4:])+'<p>목소리마다 업종별 16건, 음질별 32건으로 구성했습니다. 같은 질문을 네 사람이 읽은 시험이 아니어서 점수 차이에는 문항 난이도도 반영됩니다.</p></article>'
pilotrows=[['구분','건수','적용 전 정답','20단계 최초 정답','보완 후 정답','적용 전 오답','20단계 최초 오답','보완 후 오답','최초 20단계 첫 재생 ms']]
for label,g in groups:
    pilotrows.append([label,len(g),*[sum(p[v]['grade']==grade for p in g) for grade in ('정확','오답') for v in ['before','pilot','after']],med([p['after']['raw']['ms']+p['pilot']['elapsed'] for p in g])])
print('pilot',pilotrows[1])
writecsv('pilot',pilotrows)
writecsv('adjustments',[['번호','업종','질문','최초 결과','보완 결과','최초 답변','보완 답변']]+[[p['index'],p['sector'],p['question'],p['pilot']['grade'],p['after']['grade'],p['pilot']['answer'],p['after']['answer']] for p in pairs if p['pilot']['answer']!=p['after']['answer']])
page+='<article><h2>최초 평가와 보완 후 재검사</h2>'+table(pilotrows[0],pilotrows[1:11])+'<p>음식점 결과에서 일부 표현을 놓친 것을 확인해 예약 시간 변경의 활용형과 분실물 어순을 보완했습니다. 보완 후에는 20단계에서 인식한 동일 후보로 전체 질문의 검색, 언어 모델과 합성을 다시 실행했습니다. 최종 수치는 같은 문항에서 조정한 결과여서 독립 평가와 구별해야 합니다. 최초 평가에서는 전후 순서를 번갈아 실행했고 보완 후 재검사는 별도로 실행했습니다.</p><a href="pilot.csv">최초 비교</a><a href="adjustments.csv">보완으로 변경된 답변</a></article>'
page+='<article><h2>음성 인식 모델 선택</h2><p>이전 19단계 녹음 중 업종·음질별 한 건씩 총 32건을 비교했습니다. 원문 대비 글자 정확도는 Zipformer 44.63%, SenseVoice 90.73%, Whisper Small 87.57%였습니다. Zipformer는 실시간 후보와 매장 사전, SenseVoice는 최종 입력에 사용했습니다. 이 32건은 신규 집계에서 제외했습니다.</p><a href="models.csv">모델별 인식 원문</a></article>'
grade_labels=['정확','부분','미답변','오답']
transitions=Counter((p['before']['grade'],p['after']['grade']) for p in pairs)
matrix=[[g]+[transitions[g,t] for t in grade_labels] for g in grade_labels]
writecsv('changes',[['전 / 후',*grade_labels]]+matrix)
page+='<article><h2>기존 답변은 어떻게 바뀌었나</h2>'+table(['적용 전 ↓　적용 후 →']+grade_labels,matrix)
gain=sum(p['before']['grade']!='정확' and p['after']['grade']=='정확' for p in pairs)
loss=sum(p['before']['grade']=='정확' and p['after']['grade']!='정확' for p in pairs)
page+=f'<p>기존에 틀리거나 보류·부분 답변했던 문항 중 {gain}건을 새로 맞혔습니다. 기존 정답 중 {loss}건은 완전 정답에서 제외됐습니다.</p>'
page+='<h3>어느 단계에서 확인이 필요한가</h3>'
diagnostics=[]
for label,pred in [('적용 후 원 인식 완전 일치',lambda p:p['after']['rawEdits']==0),('적용 후 원 인식 불일치',lambda p:p['after']['rawEdits']!=0),('언어 모델 호출 문항의 합집합',lambda p:p['before']['llm'] or p['after']['llm']),('후보 선택 후 질문이 달라진 문항',lambda p:norm(p['before']['heard'])!=norm(p['after']['heard']))]:
    group=[p for p in pairs if pred(p)]
    if group:
        diagnostics.append([label,len(group)]+[pct(sum(p[v]['grade']=='정확' for p in group),len(group)) for v in version])
page+=table(['문항 그룹','표본','정답률 전 %','정답률 후 %'],diagnostics)
print(diagnostics)
page+='<p>표본마다 질문 난이도가 다르므로 원 인식 일치 여부만으로 정답률 차이의 원인을 단정할 수 없습니다.</p></article>'
def breakdown():
    diagnostics=[]
    for v in version:
        for c in ['clean','voice','full']:
            if c=='full':
                labels=[p[v]['grade'] for p in pairs]
            else:
                file=run/f'diag-{v}-{c}.json'
                if not file.exists():return ''
                saved=json.loads(file.read_text('utf8'))
                assert len(saved)==len(pairs) and all(row[1]==p['question'] and row[6]==p[v]['expected'] for row,p in zip(saved,pairs))
                labels=[row[0] for row in saved]
                if c=='voice':
                    for p,row in zip(pairs,saved):
                        p[v]['without']=row[0]
                        p[v]['withoutAnswer']=row[4]
            counts=Counter(labels)
            diagnostics.append(['전' if v=='before' else '후',{'clean':'원문 · 모델 끔','voice':'인식 후보 · 모델 끔','full':'인식 후보 · 모델 켬'}[c],counts['정확'],pct(counts['정확'],len(pairs)),counts['부분'],counts['미답변'],counts['오답']])
    hh=['버전','입력과 언어 모델','정답','정답률 %','부분','미답변','오답']
    writecsv('diagnostic',[hh]+diagnostics)
    print('diagnostic',diagnostics)
    model_rows=[['번호','버전','업종','질문','최종 인식','호출 횟수','오류','모델 끔','모델 켬','모델 끔 답변','모델 켬 답변']]
    for v in version:
        for p in pairs:
            r=p[v]
            if r['llm'] or r['withoutAnswer']!=r['answer']:
                model_rows.append([p['index'],v,p['sector'],p['question'],r['heard'],r['llm'],r['errors'],r['without'],r['grade'],r['withoutAnswer'],r['answer']])
    writecsv('model',model_rows)
    return '<article><h2>원문과 음성 인식 결과를 따로 비교하면</h2>'+table(hh,diagnostics)+'<p>총 512건 모두 같은 샘플과 채점 기준으로 비교했습니다. 원문은 두 음성 후보에 원문을 넣은 진단이며, 인식 후보는 실제 음성을 인식한 결과입니다. 모델 켬은 검색만으로 해결하지 못한 질문에 한해 언어 모델을 사용하는 주 평가입니다. 모델 끔은 언어 모델 라우터를 제외한 별도 진단입니다. 적용 후 미용실 추가금 관련 6건은 실제 언어 모델 호출 없이도 라우터 유무에 따라 판정이 달라졌습니다. 두 결과의 차이를 모델 추론의 효과로 해석할 수 없습니다.</p><a href="diagnostic.csv">진단 지표</a><a href="model.csv">언어 모델 사용 여부와 답변 차이</a></article>'
page+=breakdown()
if all((run/f'diag-after-{mode}.json').exists() for mode in ['clean','voice']):
    clean,spoken=[json.loads((run/f'diag-after-{mode}.json').read_text('utf8')) for mode in ['clean','voice']]
    counts=[['업종','질문 수','원문 정답','인식 후 정답','원문 정답 중 인식 후 하락','원문에서도 미답변']]
    for name,g in groups[2:10]:
        ids=[p['index'] for p in g]
        counts.append([name,len(g),sum(clean[i][0]=='정확' for i in ids),sum(spoken[i][0]=='정확' for i in ids),sum(clean[i][0]=='정확' and spoken[i][0]!='정확' for i in ids),sum(clean[i][0]=='미답변' for i in ids)])
    writecsv('sector_diagnostic',counts)
    page+='<article><h2>업종별로 원문과 인식 결과 비교</h2>'+table(counts[0],counts[1:])+'<p>20단계에서 언어 모델을 끄고 비교했습니다. 주차장에서는 “출구 차단기가 올라가질 않네요”가 원문에서는 해결됐지만 인식 후에는 재질문으로 바뀌었습니다. “주차비 할인 적용이 빠졌어요”는 원문에서도 답하지 못해 표현과 등록 자료를 함께 점검해야 합니다.</p><a href="sector_diagnostic.csv">업종별 진단</a></article>'
for v in version:
    m=[p for p in pairs if p[v]['llm']]
    sub=Counter((p[v].get('without'),p[v]['grade']) for p in m)
    print(v,'calls by grade',sub)
if 'without' in pairs[0]['after']:
    mismatches=[p for p in pairs if p['after']['grade']=='오답']
    newwrong=[p for p in mismatches if p['after']['without']!='오답' and p['after']['llm']]
    page+=f'<article><h2>우선 검토할 오답</h2><p>적용 후 오답 {len(mismatches)}건 중 {len(newwrong)}건은 언어 모델을 호출한 문항이며, 모델을 껐을 때는 오답으로 분류되지 않았습니다.  같은 표현이 여러 복합 질문에 쓰이므로 서로 독립적인 오류 유형의 수와는 다릅니다.</p>'
    for p in mismatches:
        page+='<h3>'+str(p['index'])+' · '+h(p['sector'])+'　'+h(p['question'])+'</h3><p>인식　'+h(p['after']['heard'])+'</p><p>답변　'+h(p['after']['answer'])+'</p><p>기대　'+h(' '.join(p['after']['expected'])+(' (미등록 항목 확인 필요)' if p['missing'] else ''))+'</p>'
    page+='</article>'
def recognition():
    rows=[['버전','원 인식 일치','검색용 일치','연결어만 바뀐 건수','원 인식 CER %','검색용 CER %','인식 CPU 초','답변 CPU 초','최초 재생 1.5초 이내']]
    for v in version:
        def key(t):return re.sub('그다음에|그리고|또','+',norm(t))
        changed=sum(norm(p[v]['raw']['alt'])!=norm(p[v]['heard']) and key(p[v]['raw']['alt'])==key(p[v]['heard']) for p in pairs)
        total=sum(p['ref'] for p in pairs)
        rows.append(['전' if v=='before' else '후',sum(not p[v]['rawEdits'] for p in pairs),sum(not p[v]['edits'] for p in pairs),changed,pct(sum(p[v]['rawEdits'] for p in pairs),total),pct(sum(p[v]['edits'] for p in pairs),total),round(sum(p[v]['raw']['cpu'] for p in pairs),2),round(sum(p[v]['cpu'] for p in pairs),2),sum(p[v]['first']<=1500 for p in pairs)])
    print('recognition',rows)
    writecsv('recognition',rows)
    return '<article><h2>음성 인식과 검색용 문장</h2>'+table(rows[0],rows[1:])+'<p>원 인식은 SenseVoice가 받아쓴 문장입니다. 검색용 문장은 두 후보 중 하나를 선택하고 보정한 결과입니다. ‘또’나 ‘그 다음에’가 ‘그리고’로 바뀌어도 글자 오류로 집계했습니다. 연결어만 바뀐 건수는 원 인식과 검색용 문장을 공백 및 문장 부호를 제외하고 비교한 수입니다. 보완 후에는 같은 음성 인식 결과를 다시 사용했습니다.</p></article>'
page+=recognition()
serial=run/'serial.json'
if serial.exists():
    runs=json.loads(serial.read_text('utf8'))
    assert all(r['same'] for r in runs)
    ss=[]
    for v in version:
        rr=[r for r in runs if r['v']==v]
        ss.append(['전' if v=='before' else '후',len(rr),med([r['ms'] for r in rr]),round(sum(r['cpu'] for r in rr),2)])
    writecsv('serial',[['문항','버전','인식 ms','CPU 초','후보 일치']]+[[r['i'],r['v'],round(r['ms'],3),r['cpu'],r['same']] for r in runs])
    page+='<article><h2>인식기를 번갈아 실행한 추가 검사</h2>'+table(['버전','건수','인식 중앙값 ms','CPU 초'],ss)+'<p>업종과 음질별로 한 건씩, 모델을 미리 불러온 후 한 번에 한 버전만 실행했습니다. 두 후보는 각 버전의 본 평가 결과와 모두 일치했습니다. 이 32건은 전체 512건에 더하지 않았습니다. 순차 검사와 본 평가의 시간 차이를 고려해 속도 변화는 참고용으로 해석하세요.</p><a href="serial.csv">추가 검사 기록</a></article>'
previous=[run/f'previous-{v}-voice.json' for v in version]
if all(p.exists() for p in previous):
    prev=[json.loads(p.read_text('utf8')) for p in previous]
    assert len(prev[0])==len(prev[1])==512 and all(x[1]==y[1] for x,y in zip(*prev))
    rc=[[v,*[sum(x[0]==lbl for x in rows) for lbl in grade_labels]] for v,rows in zip(['전','후'],prev)]
    lost=sum(x[0]=='정확' and y[0]!='정확' for x,y in zip(*prev))
    page+='<article><h2>이전 평가 문항 재검사</h2>'+table(['버전',*grade_labels],rc)+f'<p>19단계의 음성 인식 후보 512건을 고정하고 언어 모델을 끈 상태로 비교했습니다. 기존 정답에서 하락한 문항은 {lost}건입니다. 신규 주 평가 점수와 분리했습니다.</p></article>'
page+='<article><h2>모든 지표</h2>'+table(['항목','적용 전','적용 후'],[[head[k],a[k],b[k]] for k in range(2,len(head))])
page+='<h3>같은 조건에서의 최초 재생 시간</h3>'
lat=[]
for title,pred in [('전체',lambda a,b:True),('양쪽 모두 완전 정답',lambda a,b:a['grade']==b['grade']=='정확'),('양쪽 모두 새로 합성',lambda a,b:not a['cache'] and not b['cache']),('양쪽 모두 캐시 사용',lambda a,b:a['cache'] and b['cache']),('양쪽 모두 같은 문구',lambda a,b:a['answer']==b['answer'])]:
    g=[p for p in pairs if pred(p['before'],p['after'])]
    lat.append([title,len(g),*[med([p[v]['first'] for p in g]) for v in version],med([p['after']['first']-p['before']['first'] for p in g])])
lh=['그룹','문항','전 ms','후 ms','개별 차이 중앙값 ms']
writecsv('timing',[lh]+lat)
print(lat)
page+=table(lh,lat)+'</article>'
page+="""
<article><h2>질문별 결과 확인</h2><p>질문을 누르면 실제 인식 문장과 두 답변을 볼 수 있습니다.</p>
<select aria-label="업종"></select><select aria-label="유형"></select><select aria-label="음질"></select><select aria-label="목소리"></select><select aria-label="변경 후 판정"></select>
<input placeholder="질문·답변 검색" type="search"><label><input type="checkbox" id="loss">기존 정답 중 하락</label><label><input type="checkbox" id="model">모델 호출</label>　<span id="n"></span>
<section></section><button>더 보기</button></article>
<article><h2>평가 조건과 해석</h2>
<p>Microsoft Heami Desktop과 Supertonic F1, F2, M1 합성 목소리로 128건씩 녹음했습니다. 이전 12~19단계 평가와 조합 평가를 대조해 공백·문장 부호를 제거한 전체 문장 기준으로 중복을 제외했습니다. 단일 176건과 복합 336건입니다. 복합 질문은 새 단일 질문의 표현을 조합했습니다.</p>
<p>16kHz 일반 음질과 8kHz μ-law 전화 음질, 전화 음질에 각각 20dB, 12dB 잡음을 더한 조건이 128건씩입니다. 같은 입력을 적용 전후에 각각 Zipformer와 SenseVoice로 인식했습니다. 두 버전 모두 19단계 잡음 필터를 사용합니다. 20단계에서는 활성 매장별 사전과 쉼 구간을 적용했습니다. PC 중단이 60초 이상 기록된 19번과 224번은 두 버전 모두 다시 인식해 후보 일치 후 시간을 교체했습니다. 두 인식 작업은 일부 동시에 실행되어 부하가 측정값에 영향을 줄 수 있습니다. 원 인식은 SenseVoice 결과, 검색용 문장은 답변 과정의 후보 선택 및 보정 결과입니다. 글자 정확도는 100%에서 합산 글자 오류율(CER)을 뺀 값입니다.</p>
<p>업종별 임시 매장에 엑셀 샘플 3종을 등록했습니다. 등록 답변의 문구가 모두 포함되고 미등록 항목만 보류하면 정답입니다. 근거와 다른 등록 답변이 섞이거나 근거 없이 답하면 오답입니다. 일부만 맞으면 부분 답변이며 재질문·보류만 있으면 미답변입니다. 미등록 단독 질문은 적절히 담당자에게 넘겨도 정답입니다. 문구 기반 채점이라 표현만 바뀌거나 추가 설명에 오류가 있으면 잘못 분류될 수 있습니다.</p>
<p>기존 검색에서 해결하지 못하고 후보가 있는 경우에만 Qwen을 호출했습니다. Supertonic과 Qwen은 SSH로 연결한 별도 모델 컨테이너에서 실행했습니다. 언어 모델 호출 비율은 한 번 이상 호출한 문항 수를 전체 문항 수로 나눈 값입니다.</p>
<p>첫 재생은 인식 처리 시간과 답변 검색·첫 구간 합성 또는 캐시 조회·Chromium 재생 시작 이벤트까지의 시간을 합산한 값입니다. 발화 중 인식 가정값은 발화 도중 처리되는 중간 인식을 제외했습니다. 실제 전화망·마이크 수집 시간은 제외했습니다. 버전별 캐시는 분리했고, 응답 음성은 동일한 F1 목소리로 통일했습니다. 응답이 짧거나 반복되면 빨라질 수 있습니다.</p>
<p>자원은 PC의 인식 및 답변 처리 프로세스별 CPU 누적 시간과 최대 작업 메모리입니다. 모델 로딩과 캐시, 동시 작업이 영향을 줄 수 있습니다. 브라우저와 SSH 전송 프로세스, 원격 컨테이너의 CPU와 메모리는 합계에서 제외했습니다. 실제 다화자 통화에 대한 성능은 별도 검증이 필요합니다.</p>
<a href="metrics.csv">전체 지표</a><a href="questions.csv">문항별 원문</a><a href="wrong.csv">오답</a><a href="regression.csv">기존 정답 하락</a><a href="timing.csv">재생 시간</a></article></main>
<script>
const data=INSERTDATA,selects=[...document.querySelectorAll('select')],area=document.querySelector('section'),more=document.querySelector('button'),search=document.querySelector('input'),loss=document.querySelector('#loss'),model=document.querySelector('#model')
const facets=[p=>p.sector,p=>p.kind,p=>p.condition,p=>p.voice,p=>p.after.grade]
let rows,start
function append(){
 for(const p of rows.slice(start,start+24)){
  const d=document.createElement('details')
  const add=(t,s)=>{let n=document.createElement(t);n.textContent=s;d.append(n)}
  add('summary',p.index+' · '+p.voice+' · '+p.sector+' · '+p.before.grade+' → '+p.after.grade+'　'+p.question)
  add('p',p.condition+' · '+p.kind+' · 기대 답변　'+p.before.expected.join(' ')+(p.missing?' (미등록 내용 확인 필요)':''))

  if(p.pilot.answer!==p.after.answer)add('p','보완 전 20단계　'+p.pilot.answer)
  for(const r of [p.before,p.after]){
    add('b',(r===p.before?'전':'후')+' · '+r.grade+' · '+Math.round(r.first)+' ms · LLM '+r.llm+'회 · '+(r.cache?'캐시':'신규 합성'))
    add('p','Zipformer　'+r.raw.text)
    add('p','SenseVoice　'+r.raw.alt)
    add('p','보정　'+r.heard)
    add('p','답변　'+r.answer)
    if(r.withoutAnswer && r.withoutAnswer!==r.answer)add('p','언어 모델을 끄면　'+r.withoutAnswer)
  }
  area.append(d)
 }
 start+=24;more.hidden=start>=rows.length
}
function update(){
 rows=data.filter(p=>selects.every((s,i)=>!s.value||facets[i](p)===s.value)&&(!loss.checked||p.before.grade==='정확'&&p.after.grade!=='정확')&&(!model.checked||p.before.llm+p.after.llm>0)&&[p.question,p.before.answer,p.after.answer,p.before.raw.alt,p.after.raw.alt,p.after.heard].some(x=>x.includes(search.value.trim())))
 document.querySelector('#n').textContent=rows.length+'건'
 area.replaceChildren();start=0;append()
}
selects.forEach((s,i)=>{s.add(new Option(['전체 업종','모든 질문','전체 음질','전체 목소리','모든 판정'][i],''));for(const x of new Set(data.map(facets[i])))s.add(new Option(x,x));s.onchange=update})
more.onclick=append;search.oninput=loss.onchange=model.onchange=update;update()
</script></html>""".replace('INSERTDATA',json.dumps(pairs,ensure_ascii=False).replace('<',r'\u003c'))
(out/'report.html').write_text(page,'utf8')
