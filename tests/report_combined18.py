"""Paired evaluation audit. Read-only on the run folder."""
from pathlib import Path
from statistics import median
from collections import Counter
from html import escape
import csv,math,json,re,hashlib
root=Path(__file__).resolve().parents[1]
run=root/'.home/run18'
out=root/'outputs/sector18/combined'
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
data=json.loads((root/'tests/calls18.json').read_text('utf8'))
version=['before','after']
quality=['일반','전화','전화 20dB','전화 12dB']
pairs=[]
for s,items in data.items():
    for x in items:
        i=x['index']
        raw=read('asr',i)
        assert i==len(pairs)
        assert hashlib.sha256((run/f'input-{i}.pcm').read_bytes()).hexdigest()==x['sha256']
        q=norm(x['question'])
        a,b=[read(v,i) for v in version]
        assert a['expected']==b['expected']
        for r in [a,b]:
            r.update(edits=edits(q,norm(r['heard'])),first=raw['ms']+r['elapsed'],overlap=raw['finish']+r['elapsed'],cpuSum=raw['cpu']+r['cpu'])
        pairs.append(dict(**x,sector=s,condition=quality[x['quality']],ref=len(q),raw=raw,errors=edits(q,norm(raw['alt'])),before=a,after=b))
assert len(pairs)==len({norm(p['question']) for p in pairs})==512 and len(data)==8
groups=[('전체',pairs),('복합 합계',[p for p in pairs if p['kind']!='재표현'])]
for k,values in [('sector',data),('kind',['재표현','2항목','3항목','혼합']),('condition',quality)]:
    for val in values:groups.append((val,[p for p in pairs if p[k]==val]))
head=['구분','버전','건수','완전 정답','부분','미답변','오답','정답률 %','오답률 %','원 인식 글자 정확도 %','최종 글자 정확도 %','최종 문장 일치 %','첫 재생 ms','P95 ms','발화 중 인식 가정 ms','LLM 문항','LLM 비율 %','총 호출','모델 오류','재질문','캐시 적중','CPU 초','인식 최대 MiB','답변 최대 MiB','인식 ms','검색 ms','합성·조회 ms','캐시 미적중 첫 재생 ms','캐시 적중 첫 재생 ms','원 인식 문장 일치 %','원 인식 CER %','최종 CER %','오답 포함 응답률 %']
def stats(label,g,v):
    rr=[p[v] for p in g]
    n=len(g)
    counts=Counter(r['grade'] for r in rr)
    total=sum(p['ref'] for p in g)
    raw=pct(sum(p['errors'] for p in g),total)
    cer=pct(sum(r['edits'] for r in rr),total)
    calls=sum(r['llm']>0 for r in rr)
    def col(k):return [r[k] for r in rr]
    return [label,'전' if v=='before' else '후',n,*[counts[t] for t in ('정확','부분','미답변','오답')],pct(counts['정확'],n),pct(counts['오답'],n),round(100-raw,2),round(100-cer,2),pct(col('edits').count(0),n),med(col('first')),round(p95(col('first')),2),med(col('overlap')),calls,pct(calls,n),sum(col('llm')),sum(col('errors')),sum(col('clarify')),sum(col('cache')),round(sum(col('cpuSum')),2),round(max(p['raw']['peak'] for p in g),1),round(max(col('peak')),1),med([p['raw']['ms'] for p in g]),med(col('search')),med(col('tts')),*[med([r['first'] for r in rr if r['cache']==hit]) for hit in (False,True)],pct(sum(p['errors']==0 for p in g),n),raw,cer,pct(n-counts['미답변'],n)]
results=[[stats(label,g,v) for v in version] for label,g in groups]
writecsv('metrics',[head]+[r for pair in results for r in pair])
print(results[0])
for a,b in results[1:]:
    print(a[0],a[7],b[7],a[6],b[6],a[12],b[12],a[15],b[15],a[10],b[10])
print(Counter((p['before']['grade'],p['after']['grade']) for p in pairs))
print('Slowest',max(p[v]['first'] for p in pairs for v in version))
detail=[['번호','업종','질문 유형','음질','질문','원 인식','중간 인식','기대 답변','미등록 포함','초','음원 조각 번호']+[prefix+' '+k for prefix in ('전','후') for k in ['보정 질문','판정','답변','첫 재생 ms','LLM 횟수','LLM 오류','캐시','재질문','CPU 초']]]
for p in pairs:
    detail.append([p['index'],p['sector'],p['kind'],p['condition'],p['question'],p['raw']['alt'],p['raw']['text'],' '.join(p['before']['expected']),p['missing'],p['seconds'],str(p['parts'])]+[p[v][k] for v in version for k in ['heard','grade','answer','first','llm','errors','cache','clarify','cpuSum']])
writecsv('questions',detail)
writecsv('wrong',[detail[0]]+[r for r in detail[1:] if '오답' in [r[12],r[21]]])
writecsv('regression',[detail[0]]+[r for r in detail[1:] if r[12]=='정확' and r[21]!='정확'])
