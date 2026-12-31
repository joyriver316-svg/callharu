from pathlib import Path
import sys,hashlib,json,csv,time,statistics,re
from docx import Document
from app import callharu_portal as a
from app.stores import studio_knowledge as k
from admin.policies.policy_center import extract
folder=Path('.home/search-p2')
mode=sys.argv[1]
folder.mkdir(exist_ok=True)
corpus=(folder/'corpus.txt').read_text(encoding='utf8')
cases=[];docs={};files={}
for line in corpus.splitlines():
 parts=line.split('|')
 if len(parts)==2:
  sector,name=parts
  files[sector]=(folder/(name+'.docx'),Document())
  continue
 item,alias,free,short,answer,unknown=parts
 files[sector][1].add_paragraph(item+': '+answer)
 price=re.search(r'[0-9,]+원',answer)[0]
 for kind,q in [('원문',item+' 이용 안내 부탁드려요'),('가격',item+' 비용을 알려 주시겠어요?'),('동의어',alias+' 얼마인가요?'),('자연어',free),('표현변형',short+' 어디에서 이용하나요?'),('후속','그건 얼마죠?'),('미등록',unknown+' 서비스도 제공하나요?')]:
  cases.append((sector,kind,q,item if kind=='후속' else '',price if kind!='미등록' else '',item))
for sector,(path,doc) in files.items():
 if mode=='before':doc.save(path)
 facts=k.build(extract(path.name,path.read_bytes()))
 assert len(facts)==10,(sector,len(facts))
 docs[sector]=[dict(name=path.name,kind='문서',id=1,facts=facts)]
old={r[0] for r in csv.reader((folder.parent/'search-p1/paired302.csv').open(encoding='utf-8-sig'))}
assert not old.intersection(c[2] for c in cases)
signature=hashlib.sha256((json.dumps(cases)+corpus).encode()+b''.join(p.read_bytes() for p,d in files.values())).hexdigest()
if mode=='before':(folder/'hash').write_text(signature)
assert signature==(folder/'hash').read_text()
def ask(sector,q,prev):
 if prev and hasattr(a,'dialogue'):q=a.dialogue.expand(q,prev)
 return a.consult({'sector':sector,'rules':[]},docs[sector],None,q)
def run(case):
 sector,kind,q,prev,price,item=case
 if prev:
  first=ask(sector,prev+' 이용 안내 부탁드려요','')
  prev=first['topic'] if not first['review'] else ''
 start=time.perf_counter_ns()
 hit=ask(sector,q,prev)
 ms=(time.perf_counter_ns()-start)/1e6
 ok=hit['review'] if not price else not hit['review'] and price in hit['answer'] and files[sector][0].name in hit['source']
 return int(ok),hit['answer'],hit['source'],ms
runs=[[run(c) for c in cases] for i in range(4)]
rows=[]
for c,tests in zip(cases,zip(*runs)):
 assert len({x[:3] for x in tests})==1
 rows.append([*c,*tests[0][:3],tests[0][3],statistics.median([x[3] for x in tests[1:]])])
with (folder/(mode+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['업종','종류','질문','직전 주제','핵심 근거','항목','정답','답변','출처','첫 조회ms','반복 중앙값ms']);w.writerows(rows)
print(len(rows),len(set(c[2] for c in cases)),sum(r[6] for r in rows))
for kind in dict.fromkeys(r[1] for r in rows):print(kind,sum(r[6] for r in rows if r[1]==kind))
for ts in [[x[3] for x in runs[0]],[x[3] for seq in runs[1:] for x in seq]]:
 print(statistics.mean(ts),statistics.median(ts),statistics.quantiles(ts,n=100)[94],max(ts))
